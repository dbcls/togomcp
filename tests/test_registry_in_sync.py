"""The database registry (data/resources/databases.yaml) and the files derived from it.

Adding a database used to mean editing seven places by hand, and a forgotten place
broke silently. The registry is now the one hand-edited source; these tests fail
the build when a derived file was not regenerated, or when a place that cannot be
generated (the intro pages' hand-written db-cards) falls out of step with it.
"""

from __future__ import annotations

import csv
import importlib.util
import re
from pathlib import Path

import pytest

from togo_mcp import registry as reg

REPO = Path(__file__).resolve().parents[1]
GENERATOR = REPO / "scripts" / "generate_registry_outputs.py"


def _generator():
    spec = importlib.util.spec_from_file_location("gen_registry", GENERATOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_every_derived_file_is_in_sync() -> None:
    assert _generator().main(["--check"]) == 0, (
        "a file derived from databases.yaml is stale. "
        "Run: uv run python scripts/generate_registry_outputs.py"
    )


def test_endpoints_csv_is_crlf_and_matches_the_registry() -> None:
    raw = (REPO / "togo_mcp/data/resources/endpoints.csv").read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n"), "endpoints.csv must be CRLF throughout"
    with open(REPO / "togo_mcp/data/resources/endpoints.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    registry = reg.load_registry()
    assert [r["database"] for r in rows] == list(registry["databases"])


def test_server_routes_from_the_registry() -> None:
    from togo_mcp import server

    registry = reg.load_registry()
    assert server.SPARQL_ENDPOINT == reg.sparql_endpoint_map(registry)
    assert list(server.ENDPOINT_NAMES) == list(dict.fromkeys(
        d["endpoint"] for d in registry["databases"].values()
    ))


def test_database_parameter_carries_every_summary() -> None:
    """The `database` description is the only database list every client receives."""
    from togo_mcp.server import DATABASE_DESCRIPTION

    for key, d in reg.load_registry()["databases"].items():
        assert f"{key} = {d['summary']}" in DATABASE_DESCRIPTION


def test_registry_and_mie_corpus_name_the_same_databases() -> None:
    mie = {p.stem for p in (REPO / "togo_mcp/data/mie").glob("*.yaml")}
    assert mie == set(reg.load_registry()["databases"])


@pytest.mark.parametrize("page", ["togomcp-intro.html", "togomcp-intro-ja.html"])
def test_intro_page_card_count_matches_the_registry(page: str) -> None:
    """The db-cards are hand-written EN/JA prose and are not generated. Their count is
    checked instead: a database added to the registry with intro_page left at its
    default (true) must get a card on BOTH pages, and the hidden ones must not."""
    html = (REPO / "togo_mcp/data/docs" / page).read_text(encoding="utf-8")
    cards = len(re.findall(r'class="db-card"', html))
    expected = sum(d["intro_page"] for d in reg.load_registry()["databases"].values())
    assert cards == expected, (
        f"{page} has {cards} db-cards but databases.yaml lists {expected} databases with "
        "intro_page: true. Add the card (EN and JA), or set intro_page: false."
    )


@pytest.mark.parametrize(
    ("body", "fragment"),
    [
        ("endpoints: {a: {url: u}}\ndatabases: {x: {endpoint: b, summary: s}}", "endpoint 'b'"),
        ("endpoints: {a: {url: u}}\ndatabases: {x: {endpoint: a}}", "missing summary"),
        ("endpoints: {a: {url: u}}\ndatabases: {x: {endpoint: a, summary: s, colour: red}}", "unknown field"),
        ("endpoints: {a: {url: u}, b: {url: v}}\ndatabases: {x: {endpoint: a, summary: s}}", "hosts no database"),
        ("endpoints: {a: {url: u}}\ndatabases: {X-y: {endpoint: a, summary: s}}", "lowercase"),
        ("endpoints: {a: {url: u}}\ndatabases: {foo.bar: {endpoint: a, summary: s}}", "lowercase"),
        ("endpoints: {a: {url: u}}\ndatabases: [x, y]", "`databases:` must be a mapping"),
        ("endpoints: [a]\ndatabases: {x: {endpoint: a, summary: s}}", "`endpoints:` must be a mapping"),
        ("- just a list", "top level must be a mapping"),
        ("endpoints: {a: {url: u}}\ndatabases: {x: {endpoint: a, summary: " + "w" * 80 + "}}", "chars"),
    ],
)
def test_malformed_registry_fails_loudly(tmp_path: Path, body: str, fragment: str) -> None:
    path = tmp_path / "databases.yaml"
    path.write_text(body, encoding="utf-8")
    with pytest.raises(reg.RegistryError, match=re.escape(fragment)):
        reg.load_registry(path)


def test_endpoint_table_notes_key_name_mismatch_automatically() -> None:
    table = reg.render_endpoint_table(reg.load_registry())
    assert "| **nims** | 1 | `supercon` ← key ≠ endpoint name |" in table
    assert "**`oma`**" in table


def test_generator_writes_before_the_mie_exists_but_check_fails(tmp_path: Path, monkeypatch, capsys) -> None:
    """Onboarding adds the registry entry first and the MIE last (mie-generator
    Phase 0), and the MIE checker scripts read endpoints.csv in between. So a plain
    run must still write endpoints.csv for a key with no MIE yet; only --check fails."""
    gen = _generator()
    registry = reg.load_registry()
    registry["databases"]["zzz_onboarding"] = dict(registry["databases"]["uniprot"], summary="test")
    csv_out = tmp_path / "endpoints.csv"
    monkeypatch.setattr(gen.reg, "load_registry", lambda: registry)
    monkeypatch.setattr(gen, "outputs", lambda r: [(csv_out, reg.render_endpoints_csv(r))])
    assert gen.main([]) == 0
    assert "zzz_onboarding" in csv_out.read_text(encoding="utf-8")
    assert "no MIE: ['zzz_onboarding']" in capsys.readouterr().err
    assert gen.main(["--check"]) == 1
