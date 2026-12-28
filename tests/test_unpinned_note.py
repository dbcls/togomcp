"""`run_sparql` must warn when a query that returned rows named no graph.

Why this exists: RDF Portal endpoints answer an unpinned pattern from every graph they
host, so rows come back inflated (GO labels x2.84, MONDO x2.40, measured 2026-12-28) with
no error. The note goes on the result only: the query is not rewritten or refused.

The corpus test is the important one. An MIE example is what agents copy; one that
triggers the note would teach them to ignore it.
"""

from __future__ import annotations

import asyncio
import importlib.util
import sys
from pathlib import Path

import pytest
import yaml

from togo_mcp import rdf_portal
from togo_mcp.rdf_portal import _is_unpinned, _mie_graphs, _unpinned_note
from togo_mcp.server import MIE_DIR, SPARQL_ENDPOINT, _sparql_extra_var

G = "http://rdfportal.org/ontology/mondo"
BARE = "SELECT ?s ?l WHERE { ?s <http://www.w3.org/2000/01/rdf-schema#label> ?l }"
BODY = '"s","l"\n"a","b"\n'
MIES = {p.stem: yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted(Path(MIE_DIR).glob("*.yaml"))}


@pytest.mark.parametrize(
    "query",
    [
        BARE,
        f"# FROM <{G}>\n{BARE}",
        'SELECT ?s WHERE { ?s ?p "from <b> graph <c>" }',
        "SELECT ?s WHERE { ?s <http://ex.org/graph/from> ?o }",
        # a variable or local name that spells the keyword
        "SELECT ?s WHERE { ?graph rdfs:label ?s . ?from ex:p ?s }",
        "SELECT ?s WHERE { ?s ex:graph ex:o ; ex:from <http://ex.org/x> }",
        "SELECT ?s WHERE { ?s <http://ex.org/service/a> ?o }",
        "SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }",
    ],
)
def test_unpinned(query: str) -> None:
    assert _is_unpinned(query, "mondo")


@pytest.mark.parametrize(
    "query",
    [
        f"SELECT ?s WHERE {{ GRAPH <{G}> {{ ?s ?p ?o }} }}",
        "SELECT ?g WHERE { GRAPH ?g { ?s ?p ?o } }",
        "SELECT ?s WHERE { graph g:a { ?s ?p ?o } }",
        f"SELECT ?s FROM <{G}> WHERE {{ ?s ?p ?o }}",
        f"SELECT ?s from<{G}> WHERE {{ ?s ?p ?o }}",
        "PREFIX g: <http://x/> SELECT ?s FROM g:a WHERE { ?s ?p ?o }",
        f"SELECT ?s FROM NAMED <{G}> WHERE {{ ?s ?p ?o }}",
        f"define input:default-graph-uri <{G}> SELECT ?s WHERE {{ ?s ?p ?o }}",
        "SELECT ?s WHERE { SERVICE <https://ex.org/sparql> { ?s ?p ?o } }",
        "SELECT ?s WHERE { SERVICE SILENT ex:sparql { ?s ?p ?o } }",
        # the empty-result note prescribes exactly this probe
        "ASK { <http://ex.org/a> ?p ?o }",
    ],
)
def test_not_flagged(query: str) -> None:
    assert not _is_unpinned(query, "mondo")


def test_exemptions() -> None:
    assert not _is_unpinned(BARE, "lipidmaps")
    assert not _is_unpinned(BARE, "supercon")
    # idsm: the search functions only, not an attribute walk
    assert _is_unpinned(BARE, "idsm")
    assert not _is_unpinned('SELECT ?c WHERE { ?c sachem:exactSearch [ sachem:query "C" ] }', "idsm")


@pytest.mark.parametrize("db", MIES)
def test_no_mie_example_triggers_the_note(db: str) -> None:
    flagged = [
        e["id"]
        for e in MIES[db]["examples"]
        if _unpinned_note(e["sparql"], db, e.get("endpoint_name", ""))
    ]
    assert flagged == [], "pin these examples: agents copy them"


@pytest.mark.parametrize("db", SPARQL_ENDPOINT)
def test_note_for_every_database(db: str) -> None:
    note = _unpinned_note(BARE, db)
    if db in rdf_portal._NO_PIN_NEEDED:
        assert note is None
        return
    assert note is not None
    assert all(line.startswith("# ") for line in note.splitlines())
    assert len(note) < 600
    graphs = MIES[db]["graphs"]
    # The block-only parse must agree with a full parse.
    assert _mie_graphs(db) == (graphs["primary"], bool(graphs.get("supporting")))
    if graphs.get("supporting"):
        # Pinning the primary alone breaks these (uniprot, pubchem), so never suggest it.
        assert "FROM <" not in note and f'get_MIE_file("{db}")' in note
    else:
        assert f"FROM <{graphs['primary']}>" in note


def test_cross_database_call_names_no_single_graph() -> None:
    note = _unpinned_note(BARE, "chembl", endpoint_name="ebi")
    assert note is not None and "GRAPH <its database's graph>" in note and "FROM <" not in note


def test_exemption_follows_the_endpoint_not_the_label() -> None:
    assert _unpinned_note(BARE, "lipidmaps", endpoint_name="primary") is not None
    assert _unpinned_note(BARE, "mondo", endpoint_name="lipidmaps") is None


def test_unregistered_endpoint_is_silent() -> None:
    assert _unpinned_note(BARE, "mondo", endpoint_url="https://example.org/sparql") is None


def _run(monkeypatch, body: str, query: str) -> tuple[str, dict]:
    extra: dict = {}

    async def fake_execute(*_args, **_kwargs):
        _sparql_extra_var.set(extra)
        return body

    monkeypatch.setattr(rdf_portal, "execute_sparql", fake_execute)
    fn = getattr(rdf_portal.run_sparql, "fn", rdf_portal.run_sparql)
    return asyncio.run(fn(sparql_query=query, database="mondo")), extra


def test_run_sparql_prepends_note_and_logs_it(monkeypatch) -> None:
    out, extra = _run(monkeypatch, BODY, BARE)
    assert out.startswith("# NOTE: NO GRAPH PIN")
    assert "".join(ln for ln in out.splitlines(True) if not ln.startswith("#")) == BODY
    assert extra == {"unpinned_note": True}


def test_run_sparql_unchanged_when_pinned(monkeypatch) -> None:
    out, extra = _run(monkeypatch, BODY, f"SELECT ?s ?l FROM <{G}> WHERE {{ ?s ?p ?l }}")
    assert out == BODY and extra == {}


@pytest.mark.parametrize(
    ("body", "query"),
    [('"s","l"\n', BARE), ('"n"\n0\n', "SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")],
)
def test_empty_result_gets_only_the_empty_diagnosis(monkeypatch, body: str, query: str) -> None:
    out, extra = _run(monkeypatch, body, query)
    assert "NO GRAPH PIN" not in out and "EXECUTED SUCCESSFULLY" in out.upper()
    assert extra == {}


def test_reproduce_script_skips_the_note() -> None:
    """The provenance re-run compares results, so the note must not count as one."""
    script = Path(__file__).parents[1] / "scripts" / "togomcp_reproduce.py"
    spec = importlib.util.spec_from_file_location("togomcp_reproduce_unpinned", script)
    rp = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = rp  # dataclasses look the module up by name
    spec.loader.exec_module(rp)
    note = _unpinned_note(BARE, "mondo")
    assert rp.summarize_sparql(note + BODY) == rp.summarize_sparql(BODY)
