"""Ontology term search: a name in, current term IDs out.

ORDER OF LOOKUPS, AND WHY
-------------------------
1. SPARQL on the ontology's own graph: the name must equal a label or synonym, ignoring
   case. `bif:contains` narrows by word index first and an LCASE filter then decides, which
   takes 0.1-0.6 s on every ontology here, against 0.4-4.8 s for the filter alone
   (2026-12-28). Always current, and says which kind of synonym matched.
2. Only if that finds nothing: PubDictionaries (https://pubdictionaries.org, DBCLS), which
   also matches inflected and slightly different forms ("seizures" -> "Seizure"). Its
   dictionaries are older than the graphs, so every hit is looked up in the graph again and
   dropped if obsolete or absent.

A dictionary is ALWAYS named in the request: an unnamed search runs over all ~180 public
dictionaries, many of them outdated and with other ID forms.

Japanese input is translated first with the `LifeScienceDictionaries_J2E` dictionary,
except for NANDO, whose terms carry Japanese names.

Errors follow the REST-wrapper convention of api_tools.py: ValueError for a bad parameter,
an `error` key (never an exception) when the upstream services fail.
"""

from __future__ import annotations

import asyncio
import re
from typing import Annotated, Any

import httpx
from pydantic import Field

from .api_tools import _resolve_query_alias, _rest_get, _RestError
from .ontology import _ONTOLOGIES, Ontology, _rows, _shorten
from .pubcasefinder import _TTLCache, _user_agent
from .server import *

_pubdict_client = httpx.AsyncClient(
    base_url="https://pubdictionaries.org",
    timeout=10.0,
    headers={"Accept": "application/json", "User-Agent": _user_agent()},
)

# Exact names, fixed here on purpose: anyone can create a dictionary, so "the newest one
# with this prefix" is not a safe rule. The togoid_* sets beat the older MONDO / CHEBI
# dictionaries on 300 sampled current names (295 vs 277, 278 vs 178; 2026-12-28).
_DICTIONARIES: dict[str, tuple[str, ...]] = {
    "MONDO": ("togoid_mondo_label_20251126", "togoid_mondo_exact_synonym_20251126",
              "togoid_mondo_related_synonym_20251126", "togoid_mondo_broad_synonym_20251126"),
    "CHEBI": ("togoid_chebi_label", "togoid_chebi_exact_synonym", "togoid_chebi_related_synonym"),
    "HP": ("HPO",),
    "GO": ("GO-BP", "GO-MF", "GO-CC"),
    "UBERON": ("UBERON",),
    "CL": ("UBERON",),   # no CL dictionary; UBERON's also holds some CL terms
    "FMA": ("FMA",),
}
_J2E = "LifeScienceDictionaries_J2E"
_JAPANESE_RE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]")
_MAX_TRANSLATIONS = 5
_ALIASES = {"HPO": "HP", "PRO": "PR"}

_OIO = "http://www.geneontology.org/formats/oboInOwl#"
_FMA = "http://purl.org/sig/ont/fma/"
# predicate -> match type. Order of _RANK is the order of results.
_NAME_PREDICATES = {
    "http://www.w3.org/2000/01/rdf-schema#label": "label",
    "http://www.w3.org/2004/02/skos/core#prefLabel": "label",
    _FMA + "preferred_name": "label",
    _OIO + "hasExactSynonym": "exact_synonym",
    "http://www.w3.org/2004/02/skos/core#altLabel": "synonym",
    _FMA + "synonym": "synonym",
    _OIO + "hasRelatedSynonym": "related_synonym",
    _OIO + "hasNarrowSynonym": "narrow_synonym",
    _OIO + "hasBroadSynonym": "broad_synonym",
}
_RANK = {t: i for i, t in enumerate(
    ("label", "exact_synonym", "synonym", "related_synonym", "narrow_synonym",
     "broad_synonym", "approximate"))}
_DEFINITIONS = (
    "http://purl.obolibrary.org/obo/IAO_0000115", _FMA + "definition",
    _OIO + "hasDefinition", "http://purl.org/dc/terms/description",
)
_DEPRECATED = "http://www.w3.org/2002/07/owl#deprecated"
_REPLACED_BY = "http://purl.obolibrary.org/obo/IAO_0100001"

MAX_RESULTS = 50
_MAX_CANDIDATES = 200
_MAX_QUERY_CHARS = 200
_search_cache = _TTLCache(512)


# --------------------------------------------------------------------------- #
# Pure helpers
# --------------------------------------------------------------------------- #
def _resolve_ontology(name: str) -> Ontology:
    key = (name or "").strip().upper()
    ontology = _ONTOLOGIES.get(_ALIASES.get(key, key))
    if ontology is None:
        raise ValueError(
            f"ontology '{name}' is not supported. Use one of: {', '.join(_ONTOLOGIES)}."
        )
    return ontology


def _literal(text: str) -> str:
    """A SPARQL string literal; control characters were removed with the whitespace."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _word_index_clause(name: str) -> str:
    """`bif:contains` over the words of `name`, or "" where the word index cannot help."""
    if not name.isascii():
        return ""
    # Letters only, and not touching a digit or a period: Virtuoso splits "Vgamma1.1" and
    # "tetramethylspiro[5" its own way, and one word it does not have loses the match.
    words = re.findall(r"(?<![A-Za-z0-9.'])[A-Za-z]{3,}(?![A-Za-z0-9.'])", name)
    words = sorted(set(words), key=lambda w: (-len(w), w))[:4]
    if not words:
        return ""
    return "?name bif:contains " + _literal(" AND ".join(f"'{w}'" for w in words)) + " . "


def _local_id(identifier: str, ontology: Ontology) -> str | None:
    """Any ID form the dictionaries use -> term IRI, or None for another ontology's term."""
    ident = identifier.strip()
    if ident.startswith("http"):
        return ident if ident.startswith(ontology.iri_base) else None
    m = re.fullmatch(r"(?:([A-Za-z]+)[:_])?(\d+)", ident)
    if not m or (m[1] and m[1].upper() != ontology.prefix):
        return None
    return ontology.iri_base + m[2]


def _in_scope(iri: str, ontology: Ontology) -> bool:
    # EFO is built from imported MONDO/HP/OBA terms, and data annotated "with EFO" (the GWAS
    # Catalog) uses those IRIs. Elsewhere an imported term belongs to its own ontology.
    return iri.startswith("http" if ontology.prefix == "EFO" else ontology.iri_base)


# --------------------------------------------------------------------------- #
# Lookups
# --------------------------------------------------------------------------- #
async def _sparql_matches(name: str, ontology: Ontology) -> dict[str, str]:
    """IRI -> the name it was found by."""
    predicates = " ".join(f"<{p}>" for p in _NAME_PREDICATES)

    async def ask(index_clause: str) -> list[dict[str, str]]:
        return await _rows(ontology, f"""SELECT DISTINCT ?d
FROM <{ontology.graph}>
WHERE {{ VALUES ?p {{ {predicates} }} ?d ?p ?name . {index_clause}
  FILTER(LCASE(STR(?name)) = {_literal(name.lower())}) }} LIMIT {_MAX_CANDIDATES}""")

    clause = _word_index_clause(name)
    try:
        rows = await ask(clause)
    except ValueError:
        if not clause:
            raise
        rows = await ask("")   # the word index refuses some words; the plain filter does not
    return {r["d"]: name for r in rows if _in_scope(r["d"], ontology)}


async def _pubdict(names: list[str], dictionaries: tuple[str, ...]) -> list[dict] | _RestError:
    # `|`, tab and newline separate names in this API.
    labels = "\n".join(re.sub(r"[|\t\r\n]+", " ", n) for n in names)
    response = await _rest_get(
        _pubdict_client, "/find_ids.json",
        params={"labels": labels, "dictionaries": "|".join(dictionaries), "verbose": "true"},
        context="PubDictionaries lookup",
    )
    if isinstance(response, _RestError):
        return response
    try:
        return [hit for hits in response.json().values() for hit in hits]
    except (ValueError, AttributeError, TypeError):
        return _RestError("PubDictionaries returned an unexpected reply", None, None)


async def _describe(matches: dict[str, tuple[str, float]], ontology: Ontology) -> tuple[list[dict], list[str]]:
    """Current terms among `matches`, ranked; and replacements named by obsolete ones."""
    if not matches:
        return [], []
    iris = " ".join(f"<{i}>" for i in matches)
    wanted = " ".join(f"<{p}>" for p in (*_NAME_PREDICATES, *_DEFINITIONS, _DEPRECATED, _REPLACED_BY))
    rows = await _rows(ontology, f"""SELECT DISTINCT ?d ?p ?v (LANG(?v) AS ?lang)
FROM <{ontology.graph}>
WHERE {{ VALUES ?d {{ {iris} }} VALUES ?p {{ {wanted} }} ?d ?p ?v }}""")
    facts: dict[str, dict[str, list[tuple[str, str]]]] = {}
    for r in rows:
        facts.setdefault(r["d"], {}).setdefault(r["p"], []).append((r["v"], r["lang"]))

    results, replacements = [], []
    for iri, (matched, score) in matches.items():
        have = facts.get(iri)
        if have is None:
            continue   # in the dictionary, no longer in the ontology
        if any(v.lower() in ("1", "true") for v, _ in have.get(_DEPRECATED, ())):
            replacements += [v for v, _ in have.get(_REPLACED_BY, ())]
            continue
        kinds = [
            kind for p, kind in _NAME_PREDICATES.items()
            if any(v.lower() == matched.lower() for v, _ in have.get(p, ()))
        ]
        labels = have.get("http://www.w3.org/2000/01/rdf-schema#label", [])
        label = next((v for v, lang in labels if lang in ("", "en")), labels[0][0] if labels else "")
        entry: dict[str, Any] = {
            "id": _shorten(iri), "iri": iri, "label": label, "matched_name": matched,
            "match_type": min(kinds, key=_RANK.__getitem__) if kinds else "approximate",
        }
        if japanese := next((v for v, lang in labels if lang == "ja"), ""):
            entry["label_ja"] = japanese
        if score < 1:
            entry["score"] = round(score, 2)
        definition = next((v for p in _DEFINITIONS for v, _ in have.get(p, ())), "")
        if definition:
            entry["definition"] = definition if len(definition) <= 200 else definition[:199] + "…"
        results.append((-score, _RANK[entry["match_type"]], iri, entry))
    results.sort(key=lambda r: r[:3])
    return [r[3] for r in results], sorted(set(replacements))


async def _search(query: str, ontology: Ontology) -> dict[str, Any]:
    notes: list[str] = []
    out: dict[str, Any] = {}
    names = [query]
    if _JAPANESE_RE.search(query) and ontology.prefix != "NANDO":
        hits = await _pubdict([query], (_J2E,))
        if isinstance(hits, _RestError):
            return {"error": (
                f"Translating the Japanese name failed ({hits.message}). Search again with an "
                "English name."
            )}
        hits.sort(key=lambda h: -float(h.get("score", 0)))
        names = list(dict.fromkeys(h["identifier"] for h in hits))
        # An abbreviation among the translations names other things too: 関節リウマチ gives
        # "RA", an exact synonym of a myelodysplastic syndrome. Use one only if it is all there is.
        spelled_out = [n for n in names if not (n.isupper() and len(n) <= 5)]
        names = (spelled_out or names)[:_MAX_TRANSLATIONS]
        out["translated_to"] = names
        if not names:
            notes.append("No English translation was found for this Japanese name; an English name may match.")

    results: list[dict] = []
    replacements: list[str] = []
    sparql_error = ""
    if names:
        out["source"] = "sparql"
        try:
            found: dict[str, tuple[str, float]] = {}
            for part in await asyncio.gather(*(_sparql_matches(n, ontology) for n in names)):
                for iri, matched in part.items():
                    found.setdefault(iri, (matched, 1.0))
            results, replacements = await _describe(found, ontology)
        except ValueError as exc:
            sparql_error = str(exc).split("\n", 1)[0]

    dictionaries = _DICTIONARIES.get(ontology.prefix, ())
    if names and not results and dictionaries:
        hits = await _pubdict(names, dictionaries)
        if isinstance(hits, _RestError):
            if sparql_error:
                return {"error": (
                    f"Both lookups failed (SPARQL: {sparql_error}; PubDictionaries: "
                    f"{hits.message}). Try again later."
                )}
            notes.append("PubDictionaries could not be reached, so only exact names were tried.")
        else:
            candidates: dict[str, tuple[str, float]] = {}
            for h in sorted(hits, key=lambda h: -float(h.get("score", 0))):
                iri = _local_id(str(h.get("identifier", "")), ontology)
                if iri and len(candidates) < _MAX_CANDIDATES:
                    candidates.setdefault(iri, (str(h.get("label", "")), float(h.get("score", 0))))
            if candidates:
                out["source"] = "pubdictionaries"
            try:
                if sparql_error:
                    raise ValueError(sparql_error)
                results, more = await _describe(candidates, ontology)
                replacements += more
            except ValueError as exc:
                sparql_error = str(exc).split("\n", 1)[0]
                results = [
                    {"id": _shorten(i), "iri": i, "label": "", "matched_name": m,
                     "match_type": "approximate", "score": round(s, 2)}
                    for i, (m, s) in candidates.items()
                ]
                notes.append(
                    "The SPARQL endpoint failed, so these come from a dictionary that may be "
                    "out of date: they are not confirmed as current terms."
                )
    elif sparql_error:
        return {"error": f"The lookup failed ({sparql_error}). Try again later."}

    if replacements and not results:
        notes.append(f"Only obsolete terms match. Replaced by: {', '.join(replacements[:5])}.")
    best = [r for r in results
            if (r["match_type"], r.get("score")) == (results[0]["match_type"], results[0].get("score"))]
    if len(best) > 1:
        notes.append(f"{len(best)} terms match equally well; the definitions tell them apart.")
    if not results and not notes:
        notes.append("No label or synonym equals this name. The singular or a more standard name may match.")
    out["_degraded"] = bool(sparql_error) or any("could not be reached" in n for n in notes)
    if not results:
        out.pop("source", None)
    out["results"], out["notes"] = results, notes
    return out


# --------------------------------------------------------------------------- #
# Tool
# --------------------------------------------------------------------------- #
_ALIAS_DOC = "Alias for `query`."


@mcp.tool(**read_only_tool("Search ontology terms by name"))
async def search_ontology_term(
    ontology: Annotated[str, Field(description=(
        "Which ontology to search: GO, MONDO (diseases), HP (phenotypes), CHEBI (chemicals), "
        "UBERON (anatomy), CL (cell types), NANDO (Japanese intractable diseases), EFO, PO, "
        "SO, CMO, XCO, ECO, CLO, MMO, UO, PR, FMA, SIO, MEO or EDAM."
    ))],
    query: Annotated[str, Field(description=(
        "One name, e.g. 'heart attack' or '心臓発作'. Matched against whole labels and "
        "synonyms, not against parts of them. Aliases: search, term, keyword, keywords, "
        "search_term, name."
    ))] = "",
    limit: Annotated[int, Field(description=f"Results to return, 1-{MAX_RESULTS}.")] = 10,
    search: Annotated[str, Field(description=_ALIAS_DOC)] = "",
    term: Annotated[str, Field(description=_ALIAS_DOC)] = "",
    keyword: Annotated[str, Field(description=_ALIAS_DOC)] = "",
    keywords: Annotated[str, Field(description=_ALIAS_DOC)] = "",
    search_term: Annotated[str, Field(description=_ALIAS_DOC)] = "",
    name: Annotated[str, Field(description=_ALIAS_DOC)] = "",
) -> dict[str, Any]:
    """Find ontology terms by name: a label or synonym in, current term IDs out.

    Looks in the ontology's graph on RDF Portal (https://rdfportal.org/), then, when no
    name is equal, in PubDictionaries (https://pubdictionaries.org), which tolerates
    inflected forms. Obsolete terms are left out. Japanese names are translated to English
    first, except for NANDO.

    Returns a dict: `ontology`, `database`, `graph`, `total_count`, `has_more`, `source`,
    `results`, and where they apply `translated_to` and `note`. Each result has `id`, `iri`,
    `label`, `matched_name`, `match_type` (label, exact_synonym, synonym, related_synonym,
    narrow_synonym, broad_synonym or approximate) and usually `definition`; best matches
    come first. One name can belong to several terms, and `note` says when they tie. `id`
    is accepted by expand_ontology_term; `database` is the key for run_sparql.

    An unsupported ontology or empty query raises an error. When the upstream services
    fail, the dict carries an `error` key instead of `results`.
    """
    text = _resolve_query_alias(
        query, search=search, term=term, keyword=keyword,
        keywords=keywords, search_term=search_term, name=name,
    )
    text = " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", text).split())
    target = _resolve_ontology(ontology)
    if not text:
        raise ValueError("Missing search string. Pass one name as `query`.")
    if len(text) > _MAX_QUERY_CHARS:
        raise ValueError(f"query is longer than {_MAX_QUERY_CHARS} characters. Pass one name.")
    if not 1 <= limit <= MAX_RESULTS:
        raise ValueError(f"limit must be between 1 and {MAX_RESULTS}, not {limit}.")

    key = (target.prefix, text.lower())
    found = _search_cache.get(key)
    if found is None:
        found = await _search(text, target)
        if "error" not in found and not found["_degraded"]:
            _search_cache.put(key, found)
    head = {"ontology": target.prefix, "database": target.database, "graph": target.graph}
    if "error" in found:
        return {**head, "error": found["error"]}
    results = found["results"]
    out = {**head, "total_count": len(results), "has_more": len(results) > limit}
    for k in ("source", "translated_to"):
        if k in found:
            out[k] = found[k]
    out["results"] = results[:limit]
    if found["notes"]:
        out["note"] = " ".join(found["notes"])
    return out
