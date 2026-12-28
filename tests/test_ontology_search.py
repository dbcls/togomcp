"""search_ontology_term: which source answers, what is filtered out, how failures read.

SPARQL is faked at `ontology_search._rows` and PubDictionaries with respx.
"""

from __future__ import annotations

import asyncio
import os
import re

import httpx
import pytest
import respx

from togo_mcp import api_tools
from togo_mcp import ontology_search as s

OBO = "http://purl.obolibrary.org/obo/"
LABEL = "http://www.w3.org/2000/01/rdf-schema#label"
EXACT = s._OIO + "hasExactSynonym"
BROAD = s._OIO + "hasBroadSynonym"
URL = "https://pubdictionaries.org/find_ids.json"
run = asyncio.run


def M(n: int) -> str:
    return f"{OBO}MONDO_{n:07d}"


def hit(identifier, label, score=1.0):
    return {"label": label, "identifier": identifier, "score": score, "dictionary": "d"}


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    s._search_cache.clear()
    monkeypatch.setattr(api_tools, "_REST_BACKOFF_BASE", 0)
    # A fresh client: the shared one keeps sockets of the event loop that opened them.
    monkeypatch.setattr(s, "_pubdict_client", httpx.AsyncClient(base_url="https://pubdictionaries.org"))


@pytest.fixture
def graph(monkeypatch):
    """A small graph: {iri: [(predicate, value, lang)]}. `down` makes SPARQL fail."""
    class Graph(dict):
        down = False
        refuse_index = False
        queries: list[str] = []

    g = Graph({
        M(1): [(LABEL, "myocardial infarction", ""), (EXACT, "heart attack", ""),
               (s._DEFINITIONS[0], "x" * 500, "")],
        M(2): [(LABEL, "cardiac arrest", ""), (BROAD, "heart attack", "")],
        M(3): [(LABEL, "obsolete old name", ""), (EXACT, "old name", ""),
               (s._DEPRECATED, "1", ""), (s._REPLACED_BY, M(1), "")],
        OBO + "HP_0000001": [(LABEL, "heart attack", "")],
    })
    g.queries = []

    async def rows(ontology, body):
        g.queries.append(body)
        if g.down:
            raise ValueError("SPARQL endpoint down\nlong body")
        if "LCASE" in body:
            if g.refuse_index and "bif:contains" in body:
                raise ValueError("HTTP 500: noise word")
            name = re.search(r'LCASE\(STR\(\?name\)\) = "((?:[^"\\]|\\.)*)"', body)[1]
            return [{"d": i} for i, f in g.items()
                    if any(p in s._NAME_PREDICATES and v.lower() == name for p, v, _ in f)]
        asked = re.findall(r"<([^>]+)>", re.search(r"VALUES \?d \{([^}]*)\}", body)[1])
        return [{"d": i, "p": p, "v": v, "lang": lang} for i in asked for p, v, lang in g.get(i, ())]

    monkeypatch.setattr(s, "_rows", rows)
    return g


class TestExactNames:
    def test_ranked_by_kind_of_name_without_asking_pubdictionaries(self, graph):
        with respx.mock(assert_all_called=False) as mock:
            route = mock.get(URL)
            r = run(s.search_ontology_term("MONDO", "Heart Attack"))
        assert not route.called
        assert [(x["id"], x["match_type"]) for x in r["results"]] == [
            ("obo:MONDO_0000001", "exact_synonym"), ("obo:MONDO_0000002", "broad_synonym")]
        assert r["source"] == "sparql" and r["total_count"] == 2 and "note" not in r
        assert len(r["results"][0]["definition"]) == 200

    def test_imported_terms_are_left_to_their_own_ontology_except_in_efo(self, graph):
        ids = lambda o: {x["id"] for x in run(s.search_ontology_term(o, "heart attack"))["results"]}
        assert "obo:HP_0000001" not in ids("MONDO")
        assert ids("EFO") == {"obo:HP_0000001", "obo:MONDO_0000001", "obo:MONDO_0000002"}

    def test_ties_are_announced(self, graph):
        graph[M(4)] = [(LABEL, "another", ""), (EXACT, "heart attack", "")]
        assert "2 terms match equally" in run(s.search_ontology_term("MONDO", "heart attack"))["note"]

    def test_limit(self, graph):
        r = run(s.search_ontology_term("MONDO", "heart attack", limit=1))
        assert len(r["results"]) == 1 and r["total_count"] == 2 and r["has_more"]

    def test_words_the_index_refuses_fall_back_to_the_plain_filter(self, graph):
        graph.refuse_index = True
        assert run(s.search_ontology_term("MONDO", "heart attack"))["total_count"] == 2

    def test_query_text_cannot_leave_its_literal(self, graph):
        with respx.mock as mock:
            mock.get(URL).respond(json={})
            run(s.search_ontology_term("MONDO", 'a\\"} . ?s ?p "x\n'))
        assert '= "a\\\\\\"} . ?s ?p \\"x")' in graph.queries[0]

    def test_second_call_is_cached(self, graph):
        run(s.search_ontology_term("MONDO", "heart attack"))
        n = len(graph.queries)
        run(s.search_ontology_term("mondo", "HEART  attack"))
        assert len(graph.queries) == n


@pytest.mark.parametrize("name, clause", [
    ("heart attack", "'attack' AND 'heart'"),
    ("Alzheimer's disease", "'disease'"),
    ("mature Vgamma1.1-positive thymocyte", "'thymocyte' AND 'positive' AND 'mature'"),
    ("p53", ""), ("T", ""), ("膵臓", ""),
])
def test_only_plain_words_go_to_the_word_index(name, clause):
    got = s._word_index_clause(name)
    assert got == (f'?name bif:contains "{clause}" . ' if clause else "")


class TestPubDictionaries:
    def test_every_hit_is_checked_against_the_graph(self, graph):
        with respx.mock as mock:
            route = mock.get(URL).respond(json={"infarctions": [
                hit("0000001", "myocardial infarction", 0.95),   # current
                hit("0000003", "old name", 0.9),                 # obsolete
                hit("9999999", "gone", 0.9),                     # not in the graph
                hit("HP:0000001", "heart attack", 0.9),          # another ontology
            ]})
            r = run(s.search_ontology_term("MONDO", "infarctions"))
        assert [x["id"] for x in r["results"]] == ["obo:MONDO_0000001"]
        assert r["source"] == "pubdictionaries" and r["results"][0]["score"] == 0.95
        assert route.calls[0].request.url.params["dictionaries"].startswith("togoid_mondo_label")

    def test_separators_do_not_split_one_name(self, graph):
        with respx.mock as mock:
            route = mock.get(URL).respond(json={})
            run(s.search_ontology_term("MONDO", "a|b\tc"))
        assert route.calls[0].request.url.params["labels"] == "a b c"

    def test_only_obsolete_matches_name_the_replacement(self, graph):
        with respx.mock as mock:
            mock.get(URL).respond(json={})
            r = run(s.search_ontology_term("MONDO", "old name"))
        assert r["results"] == [] and "obsolete" in r["note"] and "MONDO_0000001" in r["note"]

    def test_no_dictionary_means_no_request(self, graph):
        with respx.mock(assert_all_called=False) as mock:
            route = mock.get(URL)
            r = run(s.search_ontology_term("SO", "nothing"))
        assert not route.called and r["results"] == [] and r["note"]


class TestJapanese:
    def test_translated_and_shown(self, graph):
        with respx.mock as mock:
            route = mock.get(URL).respond(json={"心臓発作": [hit("heart attack", "心臓発作")]})
            r = run(s.search_ontology_term("MONDO", "心臓発作"))
        assert r["translated_to"] == ["heart attack"] and r["total_count"] == 2
        assert route.calls[0].request.url.params["dictionaries"] == s._J2E

    def test_abbreviations_are_dropped_when_a_full_translation_exists(self, graph):
        with respx.mock as mock:
            mock.get(URL).respond(json={"x": [hit("RA", "関節リウマチ"), hit("heart attack", "関節リウマチ")]})
            assert run(s.search_ontology_term("MONDO", "関節リウマチ"))["translated_to"] == ["heart attack"]

    def test_nando_is_searched_in_japanese(self, graph):
        iri = "http://nanbyodata.jp/ontology/NANDO_1200010"
        graph[iri] = [(LABEL, "Parkinson's disease", "en"), (LABEL, "パーキンソン病", "ja")]
        r = run(s.search_ontology_term("NANDO", "パーキンソン病"))
        assert r["results"][0]["label"] == "Parkinson's disease"
        assert r["results"][0]["label_ja"] == "パーキンソン病"
        assert r["results"][0]["match_type"] == "label" and "translated_to" not in r
        assert "bif:contains" not in graph.queries[0]

    def test_no_translation(self, graph):
        with respx.mock as mock:
            mock.get(URL).respond(json={"謎": []})
            r = run(s.search_ontology_term("MONDO", "謎"))
        assert r["results"] == [] and "No English translation" in r["note"] and not graph.queries


class TestFailures:
    def test_pubdictionaries_down_is_not_reported_as_no_such_term(self, graph):
        with respx.mock as mock:
            mock.get(URL).respond(503)
            r = run(s.search_ontology_term("MONDO", "infarctions"))
        assert "error" not in r and "could not be reached" in r["note"]
        assert not s._search_cache._data, "a degraded answer must not be cached"

    def test_sparql_down_returns_unconfirmed_hits_and_says_so(self, graph):
        graph.down = True
        with respx.mock as mock:
            mock.get(URL).respond(json={"x": [hit("0000001", "heart attack")]})
            r = run(s.search_ontology_term("MONDO", "heart attack"))
        assert r["results"][0]["id"] == "obo:MONDO_0000001" and "not confirmed" in r["note"]
        assert not s._search_cache._data

    def test_both_down_is_an_error_payload(self, graph):
        graph.down = True
        with respx.mock as mock:
            mock.get(URL).respond(503)
            r = run(s.search_ontology_term("MONDO", "heart attack"))
        assert "Both lookups failed" in r["error"] and "results" not in r

    def test_sparql_down_without_a_dictionary(self, graph):
        graph.down = True
        assert "failed" in run(s.search_ontology_term("SO", "gene"))["error"]

    def test_translation_down(self, graph):
        with respx.mock as mock:
            mock.get(URL).respond(503)
            assert "Translating" in run(s.search_ontology_term("MONDO", "心臓発作"))["error"]

    @pytest.mark.parametrize("kw", [
        {"ontology": "DOID", "query": "x"}, {"ontology": "GO"}, {"ontology": "GO", "query": " \n"},
        {"ontology": "GO", "query": "x", "limit": 0}, {"ontology": "GO", "query": "x" * 201},
        {"ontology": "GO", "query": "x", "name": "y"}])
    def test_bad_parameters_raise(self, kw):
        with pytest.raises(ValueError):
            run(s.search_ontology_term(**kw))


@pytest.mark.skipif(os.getenv("TOGOMCP_LIVE_TESTS") != "1", reason="set TOGOMCP_LIVE_TESTS=1")
class TestLive:
    @pytest.mark.parametrize("ontology, name, label", [
        ("MONDO", "heart attack", "myocardial infarction"),        # synonym
        ("MONDO", "Alzheimer's disease", "Alzheimer disease"),     # apostrophe
        ("CHEBI", "beta-D-glucose", "beta-D-glucose"),             # punctuation, other endpoint
        ("UBERON", "kidneys", "kidney"),                           # PubDictionaries
        ("MONDO", "心臓発作", "myocardial infarction"),             # translation
        ("NANDO", "パーキンソン病", "Parkinson's disease"),
        ("EFO", "body mass index", "body mass index"),
    ])
    def test_name_is_found(self, live, ontology, name, label):
        r = live(s.search_ontology_term(ontology, name))
        assert label in [x["label"] for x in r["results"]], r
