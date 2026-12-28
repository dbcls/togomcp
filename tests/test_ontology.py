"""expand_ontology_term: ID parsing, graph walk, paging and the errors a caller sees.

SPARQL is faked at `ontology.execute_sparql`, so nothing here needs the network except
the `live` class, which runs only with TOGOMCP_LIVE_TESTS=1.
"""

from __future__ import annotations

import asyncio
import json
import os
import re

import pytest

from togo_mcp import ontology as ont

OBO = "http://purl.obolibrary.org/obo/"
run = asyncio.run


def _csv(cols: list[str], rows: list[tuple]) -> str:
    return "\n".join([",".join(f'"{c}"' for c in cols)] + [",".join(f'"{v}"' for v in r) for r in rows]) + "\n"


class FakeEndpoint:
    """Answers the module's queries from a small in-memory ontology."""

    def __init__(self, is_a=(), part_of=(), labels=None, obsolete=None, short_list=False):
        self.is_a, self.part_of = list(is_a), list(part_of)
        self.labels, self.obsolete = labels or {}, obsolete or {}
        self.short_list = short_list
        self.queries: list[tuple[str, str]] = []

    async def __call__(self, query, database="", **_):
        self.queries.append((query, database))
        assert re.search(r"FROM <http", query), "every query must pin its graph"
        if "?replacement" in query:
            iri = re.search(r"<([^>]+)> a \?type", query)[1]
            if iri in self.obsolete:
                return _csv(["type", "label", "deprecated", "replacement"],
                            [("owl:Class", self.labels.get(iri, ""), "1", self.obsolete[iri])])
            rows = [("owl:Class", self.labels[iri], "", "")] if iri in self.labels else []
            return _csv(["type", "label", "deprecated", "replacement"], rows)
        if "owl:Ontology" in query:
            return _csv(["info", "iri"], [("", OBO + "uberon/releases/2026-11-05/uberon.owl")])
        if "VALUES ?d" in query:
            asked = re.findall(r"<([^>]+)>", query.split("VALUES", 1)[1])
            return _csv(["d", "label"], [(i, self.labels[i]) for i in asked if i in self.labels])
        if "subClassOf+" in query:
            root = re.search(r"subClassOf\+ <([^>]+)>", query)[1]
            children: dict[str, list[str]] = {}
            for d, p in self.is_a:
                children.setdefault(p, []).append(d)
            found = sorted(ont._descendants(children, root))
            if "COUNT" in query:
                return _csv(["n"], [(len(found),)])
            return _csv(["d"], [(i,) for i in (found[:-1] if self.short_list else found)])
        if "COUNT" in query:
            root = re.search(r"someValuesFrom <([^>]+)>", query)[1]
            return _csv(["n"], [(sum(p == root for _, p in self.part_of),)])
        return _csv(["d", "p"], self.part_of if "onProperty" in query else self.is_a)


def U(n: int) -> str:
    return f"{OBO}UBERON_{n:07d}"


@pytest.fixture(autouse=True)
def _fresh_caches():
    ont._expansion_cache.clear()
    ont._edge_cache.clear()


@pytest.fixture
def brain(monkeypatch):
    """1 brain; 2 is_a 1; 3 part_of 1; 4 is_a 3; 5 part_of 4; CL cell part_of 3."""
    cell = OBO + "CL_0000001"
    fake = FakeEndpoint(
        is_a=[(U(2), U(1)), (U(4), U(3))],
        part_of=[(U(3), U(1)), (U(5), U(4)), (cell, U(3))],
        labels={U(i): f"term {i}" for i in range(1, 6)} | {cell: "a cell"},
    )
    monkeypatch.setattr(ont, "execute_sparql", fake)
    return fake


class TestResolveTerm:
    @pytest.mark.parametrize("given, iri, prefix", [
        ("GO:0016301", OBO + "GO_0016301", "GO"),
        ("go_0016301", OBO + "GO_0016301", "GO"),
        ("obo:GO_0016301", OBO + "GO_0016301", "GO"),
        (f"<{OBO}CHEBI_35366>", OBO + "CHEBI_35366", "CHEBI"),
        ("CL:0000738", OBO + "CL_0000738", "CL"),
        (OBO + "CLO_0000001", OBO + "CLO_0000001", "CLO"),
        ("EFO:0000400", "http://www.ebi.ac.uk/efo/EFO_0000400", "EFO"),
        ("FMA:7088", "http://purl.org/sig/ont/fma/fma7088", "FMA"),
        ("fma7088", "http://purl.org/sig/ont/fma/fma7088", "FMA"),
        ("EDAM:data_0006", "http://edamontology.org/data_0006", "EDAM"),
        ("operation_0004", "http://edamontology.org/operation_0004", "EDAM"),
        ("efo:EFO_0000400", "http://www.ebi.ac.uk/efo/EFO_0000400", "EFO"),
        ("fma:fma7088", "http://purl.org/sig/ont/fma/fma7088", "FMA"),
        ("edam:data_0006", "http://edamontology.org/data_0006", "EDAM"),
        ("nando:NANDO_1200010", "http://nanbyodata.jp/ontology/NANDO_1200010", "NANDO"),
        ("PR:P0DN86-1", OBO + "PR_P0DN86-1", "PR"),
    ])
    def test_forms(self, given, iri, prefix):
        got, o = ont._resolve_term(given)
        assert (got, o.prefix) == (iri, prefix)

    @pytest.mark.parametrize("bad, message", [
        ("", "empty"),
        ("kinase activity", "by name"),
        ("DOID:4", "not supported"),
        ("http://example.org/GO_1", "not a term IRI"),
        # Anything that could close the <IRI> or start another clause is refused.
        ("GO:1> . ?s ?p ?o", "malformed"),
        (OBO + "GO_1> . ?s ?p ?o . <x", "not a term IRI"),
    ])
    def test_rejected(self, bad, message):
        with pytest.raises(ValueError, match=message):
            ont._resolve_term(bad)


@pytest.mark.parametrize("prefix", sorted(ont._ONTOLOGIES))
def test_returned_ids_are_accepted_back(prefix):
    o = ont._ONTOLOGIES[prefix]
    iri = o.iri_base + ("data_0006" if prefix == "EDAM" else "0000001")
    assert ont._resolve_term(ont._shorten(iri)) == (iri, o)


def test_shorten_leaves_unsafe_names_as_full_iris():
    assert ont._shorten(OBO + "GO_0000001") == "obo:GO_0000001"
    assert ont._shorten("http://identifiers.org/hgnc/10001") == "<http://identifiers.org/hgnc/10001>"
    assert ont._shorten(OBO + "so#part_of") == f"<{OBO}so#part_of>"


def test_descendants_survive_cycles_and_multiple_parents():
    children = {"a": ["b", "c"], "b": ["d"], "c": ["d"], "d": ["a"]}
    assert ont._descendants(children, "a") == {"b", "c", "d"}


class TestExpansion:
    def test_is_a_reports_the_parts_it_leaves_out(self, brain):
        r = run(ont.expand_ontology_term("UBERON:0000001"))
        assert r["ids"] == ["obo:UBERON_0000001", "obo:UBERON_0000002"]
        assert r["total_count"] == 2 and r["has_more"] is False and r["next_offset"] is None
        assert r["version"] == "2026-11-05"
        assert "Direct parts (part_of) of this term: 1." in r["note"] and "is_a_part_of" in r["note"]
        assert "subClassOf>* <" in r["sparql_pattern"]

    def test_part_of_mixes_both_relations_at_any_depth(self, brain):
        r = run(ont.expand_ontology_term("UBERON:0000001", relation="is_a_part_of"))
        assert r["ids"] == [
            "obo:UBERON_0000001", "obo:CL_0000001", "obo:UBERON_0000002",
            "obo:UBERON_0000003", "obo:UBERON_0000004", "obo:UBERON_0000005",
        ]
        assert "sparql_pattern" not in r
        assert "other ontologies imported into this graph: 1 of 6" in r["note"]

    def test_exclude_self(self, brain):
        r = run(ont.expand_ontology_term("UBERON:0000001", include_self=False))
        assert r["ids"] == ["obo:UBERON_0000002"] and r["total_count"] == 1
        assert "subClassOf>+ <" in r["sparql_pattern"]

    def test_leaf_is_an_answer_not_an_error(self, brain):
        r = run(ont.expand_ontology_term("UBERON:0000005"))
        assert r["total_count"] == 1 and "note" not in r

    def test_labels_replace_ids(self, brain):
        r = run(ont.expand_ontology_term("UBERON:0000001", include_labels=True))
        assert "ids" not in r
        assert r["labels"] == {"obo:UBERON_0000001": "term 1", "obo:UBERON_0000002": "term 2"}

    def test_pages_cover_the_set_once_without_requerying(self, brain):
        seen, offset = [], 0
        while offset is not None:
            r = run(ont.expand_ontology_term(
                "UBERON:0000001", relation="is_a_part_of", limit=4, offset=offset))
            assert r["total_count"] == 6
            seen += r["ids"]
            offset = r["next_offset"]
            if len(seen) == 4:
                n = len(brain.queries)
        assert len(seen) == len(set(seen)) == 6
        assert len(brain.queries) == n, "a later page must come from the cache"

    def test_part_of_uses_the_ontologys_own_property(self, monkeypatch):
        fake = FakeEndpoint(labels={OBO + "SO_0000704": "gene"})
        monkeypatch.setattr(ont, "execute_sparql", fake)
        run(ont.expand_ontology_term("SO:0000704", relation="is_a_part_of"))
        asked = [q for q, _ in fake.queries if "onProperty" in q]
        assert asked and all("obo/so#part_of>" in q for q in asked)

    def test_chebi_goes_to_its_own_database(self, monkeypatch):
        fake = FakeEndpoint(labels={OBO + "CHEBI_35366": "fatty acid"})
        monkeypatch.setattr(ont, "execute_sparql", fake)
        r = run(ont.expand_ontology_term("CHEBI:35366"))
        assert {db for _, db in fake.queries} == {"chebi"} and r["database"] == "chebi"

    def test_too_broad_is_counted_and_said(self, brain, monkeypatch):
        monkeypatch.setattr(ont, "_MAX_LISTED", 3)
        r = run(ont.expand_ontology_term("UBERON:0000001", relation="is_a_part_of"))
        assert r["total_count"] == 6 and r["ids"] == [] and r["has_more"] is False
        assert "counted but not listed" in r["note"]


class TestErrors:
    def test_unknown_term(self, brain):
        with pytest.raises(ValueError, match="does not exist"):
            run(ont.expand_ontology_term("UBERON:9999999"))

    def test_obsolete_term_names_its_replacement(self, monkeypatch):
        fake = FakeEndpoint(obsolete={U(9): U(1)})
        monkeypatch.setattr(ont, "execute_sparql", fake)
        with pytest.raises(ValueError, match="obsolete.*replaced by .*UBERON_0000001"):
            run(ont.expand_ontology_term("UBERON:0000009"))

    @pytest.mark.parametrize("term", ["HP:0001626", "CHEBI:35366", "FMA:7088"])
    def test_no_part_of_is_an_error_not_an_is_a_answer(self, brain, term):
        with pytest.raises(ValueError, match="no usable part_of"):
            run(ont.expand_ontology_term(term, relation="is_a_part_of"))
        assert not brain.queries

    @pytest.mark.parametrize("kw", [{"limit": 0}, {"limit": ont.MAX_IDS + 1}, {"offset": -1}])
    def test_bad_paging(self, brain, kw):
        with pytest.raises(ValueError):
            run(ont.expand_ontology_term("UBERON:0000001", **kw))

    def test_a_short_list_is_never_returned_as_complete(self, monkeypatch):
        fake = FakeEndpoint(is_a=[(U(2), U(1)), (U(3), U(1))], labels={U(1): "x"}, short_list=True)
        monkeypatch.setattr(ont, "execute_sparql", fake)
        with pytest.raises(ValueError, match="incomplete"):
            run(ont.expand_ontology_term("UBERON:0000001"))


class TestInlineSize:
    """A page past 50,000 characters is saved to a file by Claude Code, not read."""

    @pytest.mark.parametrize("label_len, labelled", [(0, False), (400, True)])
    def test_largest_page_stays_inline(self, monkeypatch, label_len, labelled):
        ids = [U(i) for i in range(2, 3000)]
        fake = FakeEndpoint(is_a=[(i, U(1)) for i in ids],
                            labels={i: "é" * label_len for i in [U(1), *ids]})
        monkeypatch.setattr(ont, "execute_sparql", fake)
        r = run(ont.expand_ontology_term("UBERON:0000001", limit=ont.MAX_IDS, include_labels=labelled))
        assert len(json.dumps(r, ensure_ascii=False)) < 50_000
        assert r["returned"] > 0 and r["next_offset"] == r["returned"] and r["has_more"]


@pytest.mark.skipif(os.getenv("TOGOMCP_LIVE_TESTS") != "1", reason="set TOGOMCP_LIVE_TESTS=1")
class TestLive:
    """Compared with the endpoint itself, not with fixed counts: releases move them."""

    @pytest.mark.parametrize("term", ["GO:0016301", "MONDO:0004995", "HP:0001626", "CHEBI:35366"])
    def test_sparql_pattern_binds_the_same_set(self, live, term):
        async def go():
            r = await ont.expand_ontology_term(term, limit=1)
            csv = await ont.execute_sparql(
                f"SELECT (COUNT(DISTINCT ?term) AS ?n) WHERE {{ {r['sparql_pattern']} }}",
                database=r["database"])
            return r["total_count"], int(csv.split()[-1].strip('"'))
        listed, counted = live(go())
        assert listed == counted > 1

    @pytest.mark.parametrize("term", [
        "UBERON:0000955", "GO:0005634", "CL:0000738", "SO:0000704", "PO:0009011"])
    def test_part_of_equals_a_level_by_level_walk(self, live, term):
        async def go():
            iri, o = ont._resolve_term(term)
            r = await ont.expand_ontology_term(term, relation="is_a_part_of", limit=1)
            seen, frontier = {iri}, [iri]
            while frontier:
                nxt: set[str] = set()
                for i in range(0, len(frontier), 150):
                    values = " ".join(f"<{x}>" for x in frontier[i:i + 150])
                    rows = await ont._rows(o, f"""SELECT DISTINCT ?d FROM <{o.graph}> WHERE {{
                        VALUES ?p {{ {values} }}
                        {{ ?d rdfs:subClassOf ?p }} UNION {{ {ont._part_of_pattern(o, '?p')} }}
                        FILTER(isIRI(?d)) {ont._ACTIVE} }}""")
                    nxt |= {x["d"] for x in rows}
                frontier = sorted(nxt - seen)
                seen |= nxt
            return r["total_count"], len(seen)
        tool, walk = live(go())
        assert tool == walk > 1

    def test_ids_paste_into_values(self, live):
        async def go():
            r = await ont.expand_ontology_term("UBERON:0000955", relation="is_a_part_of", limit=1500)
            csv = await ont.execute_sparql(
                f"{r['prefixes']}\nSELECT (COUNT(DISTINCT ?t) AS ?n) FROM <{r['graph']}> "
                f"WHERE {{ VALUES ?t {{ {' '.join(r['ids'][:200])} }} ?t a ?c }}",
                database=r["database"])
            return int(csv.split()[-1].strip('"'))
        assert live(go()) == 200
