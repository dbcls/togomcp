"""Ontology term expansion: one term in, the complete set of its descendants out.

WHY A TOOL, WHEN `run_sparql` CAN WALK `rdfs:subClassOf+`
--------------------------------------------------------
`is_a` alone would not justify one. `part_of` does: it is asserted as an
owl:Restriction on a blank node, and a property path that mixes it with
`rdfs:subClassOf` exceeds Virtuoso's transitive temp memory (HTTP 500, measured on
UBERON:0000955 "brain", 2026-12-28). Expanding "brain" by `is_a` returns 4 taxon
variants and no brain part, with no error, so the relation matters and the caller is
told when the other one would have found something (`note`).

HOW EACH RELATION IS COMPUTED
-----------------------------
* `is_a`: one graph-pinned `subClassOf+` query.
* `is_a_part_of`: every `is_a` and `part_of` edge of the ontology is fetched once
  (two queries, 1-3 s; the largest, EFO, is ~123,000 edges), cached, and walked in
  memory. This replaced a level-by-level walk over `VALUES` blocks (6 s for "brain"):
  it needs no depth or time cut-off, so the result is never partial.

RDF Portal does not cap result rows (217,253 returned = COUNT for CHEBI:24431,
2026-12-28); a cap would truncate silently, so `tests/test_ontology.py` has a live
check comparing the tool with a COUNT.

`part_of` IS NOT ONE PROPERTY. SO and CMO use their own (`so#part_of`, `cmo#part_of`),
FMA splits it into regional/constitutional parts, and HP, ChEBI, ECO and others assert
none. `Ontology.part_of` records which; asking for it where there is none is an error,
because the plain `is_a` set returned under that name would look like an answer.

Errors: `ValueError` on bad parameters and on endpoint failure (from `execute_sparql`).
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import re
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import Field

from .pubcasefinder import _TTLCache
from .server import *

_OBO = "http://purl.obolibrary.org/obo/"
_BFO_PART_OF = _OBO + "BFO_0000050"
_PREFIXES = (
    "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
    "PREFIX owl: <http://www.w3.org/2002/07/owl#>\n"
    f"PREFIX obo: <{_OBO}>\n"
)


@dataclass(frozen=True)
class Ontology:
    """Where one ontology lives and how its terms are written."""

    prefix: str                    # CURIE prefix, e.g. "GO"
    graph: str                     # the graph that owns the terms
    database: str = "ontology"     # `database=` key for a follow-up run_sparql
    base: str = ""                 # IRI up to the local ID; default is the OBO form
    part_of: str | None = None     # its part_of property; None = none usable

    @property
    def iri_base(self) -> str:
        return self.base or f"{_OBO}{self.prefix}_"


def _portal(name: str) -> str:
    return f"http://rdfportal.org/ontology/{name}"


# Verified against the live graphs 2026-12-28 (IRI form, part_of property in use).
_ONTOLOGIES: dict[str, Ontology] = {
    o.prefix: o
    for o in (
        Ontology("GO", _portal("go"), "go", part_of=_BFO_PART_OF),
        Ontology("MONDO", _portal("mondo"), "mondo", part_of=_BFO_PART_OF),
        Ontology("CHEBI", "http://rdf.ebi.ac.uk/dataset/chebi", "chebi"),
        Ontology("HP", _portal("hp")),
        Ontology("UBERON", _portal("uberon"), part_of=_BFO_PART_OF),
        Ontology("CL", _portal("cl"), part_of=_BFO_PART_OF),
        Ontology("PO", _portal("po"), part_of=_BFO_PART_OF),
        Ontology("SO", _portal("so"), part_of=_OBO + "so#part_of"),
        Ontology("CMO", _portal("cmo"), part_of=_OBO + "cmo#part_of"),
        Ontology("XCO", _portal("xco"), part_of=_BFO_PART_OF),
        Ontology("ECO", _portal("eco")),
        Ontology("CLO", _portal("clo")),
        Ontology("MMO", _portal("mmo")),
        Ontology("UO", _portal("uo")),
        Ontology("PR", _portal("pro")),
        Ontology("EFO", _portal("efo"), base="http://www.ebi.ac.uk/efo/EFO_",
                 part_of=_BFO_PART_OF),
        Ontology("FMA", _portal("fma"), base="http://purl.org/sig/ont/fma/fma"),
        Ontology("SIO", _portal("sio"), base="http://semanticscience.org/resource/SIO_"),
        Ontology("MEO", _portal("meo"), base="https://mdatahub.org/data/meo/MEO_"),
        Ontology("NANDO", "http://nanbyodata.jp/ontology/nando", "nando",
                 base="http://nanbyodata.jp/ontology/NANDO_"),
        # EDAM local IDs carry their branch: EDAM:data_0006 -> .../data_0006
        Ontology("EDAM", _portal("edam"), base="http://edamontology.org/"),
    )
}

# Namespaces used to shorten returned IRIs. Anything else stays a full <IRI>.
_NAMESPACES = {
    "obo": _OBO,
    "efo": "http://www.ebi.ac.uk/efo/",
    "fma": "http://purl.org/sig/ont/fma/",
    "sio": "http://semanticscience.org/resource/",
    "meo": "https://mdatahub.org/data/meo/",
    "edam": "http://edamontology.org/",
    "nando": "http://nanbyodata.jp/ontology/",
}

MAX_IDS = 1500
MAX_LABELLED = 500
# Claude Code saves a tool result past 50,000 characters to a file instead of showing
# it; a page is cut to stay under this and the rest is reached with `offset`.
_MAX_PAGE_CHARS = 40_000
_LABEL_CHUNK = 150
# Past this a list is of no use to a caller and expensive to hold (CHEBI:24431 has
# 217,253 descendants): count it and hand over the SPARQL pattern instead.
_MAX_LISTED = 50_000

_expansion_cache = _TTLCache(64)   # (iri, relation) -> _Expansion
_edge_cache = _TTLCache(4)         # graph -> {parent: [children]}; ~20 MB for EFO


@dataclass(frozen=True)
class _Expansion:
    label: str
    version: str
    total: int               # descendants, root excluded
    ids: tuple[str, ...]     # sorted; empty when total > _MAX_LISTED
    direct_parts: int


# --------------------------------------------------------------------------- #
# Identifiers (pure)
# --------------------------------------------------------------------------- #
_LOCAL_RE = re.compile(r"[A-Za-z0-9]+(?:[_-][A-Za-z0-9]+)*")
_EDAM_BRANCHES = ("data", "operation", "format", "topic")


def _resolve_term(term: str) -> tuple[str, Ontology]:
    """`GO:0016301`, `GO_0016301`, `obo:GO_0016301` or a full IRI -> (IRI, ontology)."""
    raw = (term or "").strip().strip("<>").strip()
    supported = ", ".join(_ONTOLOGIES)
    if not raw:
        raise ValueError("term is empty. Give one ontology term ID, e.g. 'GO:0016301'.")

    # The form this server returns ("efo:EFO_0000400", "nando:NANDO_1200010").
    name, _, rest = raw.partition(":")
    if name in _NAMESPACES and rest[:1].isalpha():
        raw = _NAMESPACES[name] + rest

    if "://" in raw:
        # Longest base first, so no namespace shadows a more specific one.
        for o in sorted(_ONTOLOGIES.values(), key=lambda o: -len(o.iri_base)):
            local = raw[len(o.iri_base):]
            if raw.startswith(o.iri_base) and _LOCAL_RE.fullmatch(local):
                return raw, o
        raise ValueError(
            f"'{raw}' is not a term IRI of a supported ontology ({supported}). "
            "Do not retry the same IRI."
        )

    m = re.fullmatch(r"([A-Za-z]+)[:_](.+)", raw) or re.fullmatch(r"(fma)(\d+)", raw, re.I)
    if not m:
        raise ValueError(
            f"'{raw}' is not an ontology term ID. Expected a CURIE such as 'GO:0016301' or "
            "a full IRI. This tool does not look terms up by name."
        )
    prefix, local = m.group(1), m.group(2)
    if prefix.lower() in _EDAM_BRANCHES:
        prefix, local = "EDAM", f"{prefix.lower()}_{local}"
    ontology = _ONTOLOGIES.get(prefix.upper())
    if ontology is None:
        raise ValueError(
            f"Ontology prefix '{prefix}' is not supported. Supported: {supported}. "
            "Do not retry the same term."
        )
    if not _LOCAL_RE.fullmatch(local):
        raise ValueError(f"'{raw}' has a malformed local ID ('{local}').")
    return ontology.iri_base + local, ontology


def _shorten(iri: str) -> str:
    """IRI -> a token that is valid in a SPARQL VALUES block."""
    for name, base in _NAMESPACES.items():
        local = iri[len(base):]
        if iri.startswith(base) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", local):
            return f"{name}:{local}"
    return f"<{iri}>"


def _prefix_lines(ids: list[str]) -> str:
    used = {i.split(":", 1)[0] for i in ids if not i.startswith("<")}
    return "\n".join(f"PREFIX {n}: <{b}>" for n, b in _NAMESPACES.items() if n in used)


def _version_from(info: str, version_iri: str) -> str:
    if info:
        return info
    # .../uberon/releases/2026-11-05/uberon.owl -> 2026-11-05
    parts = version_iri.rstrip("/").split("/")
    return parts[-2] if len(parts) > 4 else ""


def _descendants(children: dict[str, list[str]], root: str) -> set[str]:
    """Everything below `root`, root excluded even if the graph has a cycle."""
    seen, stack = {root}, [root]
    while stack:
        for child in children.get(stack.pop(), ()):
            if child not in seen:
                seen.add(child)
                stack.append(child)
    seen.discard(root)
    return seen


# --------------------------------------------------------------------------- #
# Queries. Every one pins the owning graph with FROM.
# --------------------------------------------------------------------------- #
_ACTIVE = "FILTER NOT EXISTS { ?d owl:deprecated true }"


async def _rows(ontology: Ontology, body: str) -> list[dict[str, str]]:
    text = await execute_sparql(_PREFIXES + body, database=ontology.database)
    return list(csv.DictReader(io.StringIO(text)))


def _part_of_pattern(ontology: Ontology, parent: str) -> str:
    return (
        f"?d rdfs:subClassOf ?r . ?r owl:onProperty <{ontology.part_of}> ; "
        f"owl:someValuesFrom {parent} ."
    )


async def _root_label(iri: str, ontology: Ontology) -> str:
    """The root's label. Raises if the term is unknown or obsolete."""
    rows = await _rows(ontology, f"""SELECT ?type ?label ?deprecated ?replacement
FROM <{ontology.graph}>
WHERE {{
  <{iri}> a ?type .
  OPTIONAL {{ <{iri}> rdfs:label ?label . FILTER(LANG(?label) IN ("", "en")) }}
  OPTIONAL {{ <{iri}> owl:deprecated ?deprecated }}
  OPTIONAL {{ <{iri}> obo:IAO_0100001 ?replacement }}
}} LIMIT 50""")
    if not rows:
        raise ValueError(
            f"{iri} does not exist in {ontology.graph}. Check the ID; do not retry it unchanged."
        )
    label = next((r["label"] for r in rows if r["label"]), "")
    if any(r["deprecated"].lower() in ("1", "true") for r in rows):
        new = sorted({r["replacement"] for r in rows if r["replacement"]})
        hint = f" It is replaced by {', '.join(new)}." if new else (
            " The ontology names no replacement; look for a current term by name."
        )
        named = f" ('{label}')" if label else ""
        raise ValueError(f"{iri}{named} is obsolete, so it is not expanded.{hint}")
    return label


async def _version(ontology: Ontology) -> str:
    rows = await _rows(ontology, f"""SELECT ?info ?iri
FROM <{ontology.graph}>
WHERE {{
  ?o a owl:Ontology .
  OPTIONAL {{ ?o owl:versionInfo ?info }}
  OPTIONAL {{ ?o owl:versionIRI ?iri }}
}} LIMIT 1""")
    return _version_from(rows[0]["info"], rows[0]["iri"]) if rows else ""


async def _direct_parts(iri: str, ontology: Ontology) -> int:
    if ontology.part_of is None:
        return 0
    rows = await _rows(ontology, f"""SELECT (COUNT(DISTINCT ?d) AS ?n)
FROM <{ontology.graph}>
WHERE {{ {_part_of_pattern(ontology, f"<{iri}>")} FILTER(isIRI(?d)) {_ACTIVE} }}""")
    return int(rows[0]["n"])


async def _expand_is_a(iri: str, ontology: Ontology) -> tuple[int, tuple[str, ...]]:
    # `?d a owl:Class` is not decoration: without it Virtuoso can reject the path
    # with "transitive start not given".
    where = (
        f"FROM <{ontology.graph}>\n"
        f"WHERE {{ ?d a owl:Class ; rdfs:subClassOf+ <{iri}> . "
        f"FILTER(isIRI(?d) && ?d != <{iri}>) {_ACTIVE} }}"
    )
    total = int((await _rows(ontology, f"SELECT (COUNT(DISTINCT ?d) AS ?n)\n{where}"))[0]["n"])
    if total == 0 or total > _MAX_LISTED:
        return total, ()
    ids = {r["d"] for r in await _rows(ontology, f"SELECT DISTINCT ?d\n{where}")}
    if len(ids) != total:
        raise ValueError(
            f"The endpoint counted {total} descendants of {iri} but listed {len(ids)}, so the "
            "list would be incomplete. Retry once; if it recurs, report it."
        )
    return total, tuple(sorted(ids))


async def _children(ontology: Ontology) -> dict[str, list[str]]:
    """parent -> children over is_a and part_of, for the whole ontology graph."""
    cached = _edge_cache.get(ontology.graph)
    if cached is not None:
        return cached
    head = f"SELECT DISTINCT ?d ?p\nFROM <{ontology.graph}>\nWHERE {{ "
    tail = f" FILTER(isIRI(?d) && isIRI(?p)) {_ACTIVE} }}"
    edge_sets = await asyncio.gather(
        _rows(ontology, head + "?d rdfs:subClassOf ?p ." + tail),
        _rows(ontology, head + _part_of_pattern(ontology, "?p") + tail),
    )
    names: dict[str, str] = {}   # one string object per IRI: edges repeat them heavily
    children: dict[str, list[str]] = {}
    for rows in edge_sets:
        for r in rows:
            d, p = names.setdefault(r["d"], r["d"]), names.setdefault(r["p"], r["p"])
            children.setdefault(p, []).append(d)
    _edge_cache.put(ontology.graph, children)
    return children


async def _expand(iri: str, ontology: Ontology, relation: str) -> _Expansion:
    cached = _expansion_cache.get((iri, relation))
    if cached is not None:
        return cached
    label = await _root_label(iri, ontology)   # first: raises on an unusable term

    async def members() -> tuple[int, tuple[str, ...]]:
        if relation == "is_a":
            return await _expand_is_a(iri, ontology)
        found = _descendants(await _children(ontology), iri)
        return len(found), tuple(sorted(found)) if len(found) <= _MAX_LISTED else ()

    (total, ids), version, parts = await asyncio.gather(
        members(), _version(ontology), _direct_parts(iri, ontology)
    )
    result = _Expansion(label, version, total, ids, parts)
    _expansion_cache.put((iri, relation), result)
    return result


async def _labels(ontology: Ontology, iris: list[str]) -> dict[str, str]:
    async def chunk(part: list[str]) -> list[dict[str, str]]:
        values = " ".join(f"<{i}>" for i in part)
        return await _rows(ontology, f"""SELECT ?d ?label
FROM <{ontology.graph}>
WHERE {{ VALUES ?d {{ {values} }} ?d rdfs:label ?label . FILTER(LANG(?label) IN ("", "en")) }}""")

    chunks = [iris[i:i + _LABEL_CHUNK] for i in range(0, len(iris), _LABEL_CHUNK)]
    out: dict[str, str] = {}
    for rows in await asyncio.gather(*(chunk(c) for c in chunks)):
        for r in rows:
            out.setdefault(r["d"], r["label"])
    return out


def _fit(entries: list[tuple[str, str | None]]) -> int:
    """How many (id, label) entries fit in one inline page."""
    used = 0
    for n, (term_id, label) in enumerate(entries):
        used += len(term_id) + 4
        if label is not None:
            used += len(json.dumps(label, ensure_ascii=False)) + 2
        if used > _MAX_PAGE_CHARS:
            return n
    return len(entries)


def _sparql_pattern(iri: str, ontology: Ontology, include_self: bool) -> str:
    path = "*" if include_self else "+"
    return (
        f"GRAPH <{ontology.graph}> {{ "
        "?term a <http://www.w3.org/2002/07/owl#Class> ; "
        f"<http://www.w3.org/2000/01/rdf-schema#subClassOf>{path} <{iri}> . "
        "FILTER NOT EXISTS { ?term <http://www.w3.org/2002/07/owl#deprecated> true } }"
    )


# --------------------------------------------------------------------------- #
# Tool
# --------------------------------------------------------------------------- #
@mcp.tool(**read_only_tool("Expand an ontology term to its descendants"))
async def expand_ontology_term(
    term: Annotated[str, Field(description=(
        "One ontology term ID: a CURIE ('GO:0016301', 'UBERON:0000955', 'EFO:0000400', "
        "'EDAM:data_0006') or its full IRI. Not a name."
    ))],
    relation: Annotated[Literal["is_a", "is_a_part_of"], Field(description=(
        "'is_a' = kinds of the term (subclasses). 'is_a_part_of' = kinds AND parts, at "
        "any depth; for anatomy, cell components and processes 'is_a' alone omits every "
        "part. Available for GO, MONDO, UBERON, CL, PO, SO, CMO, XCO, EFO."
    ))] = "is_a",
    include_self: Annotated[bool, Field(description=(
        "Include the term itself as the first ID and in total_count."
    ))] = True,
    include_labels: Annotated[bool, Field(description=(
        f"Return names too, as `labels` {{id: name}} in place of `ids` (at most {MAX_LABELLED} per call)."
    ))] = False,
    limit: Annotated[int, Field(description=(
        f"IDs per call, 1-{MAX_IDS}. total_count is the full count whatever the limit."
    ))] = 500,
    offset: Annotated[int, Field(description=(
        "Number of IDs to skip; pass the previous call's next_offset."
    ))] = 0,
) -> dict[str, Any]:
    """List every term below an ontology term: the complete set, not a search sample.

    Covers GO, MONDO, ChEBI, HP, UBERON, CL, PO, SO, CMO, XCO, ECO, CLO, MMO, UO, PR, EFO,
    FMA, SIO, MEO, EDAM and NANDO, from the copies on RDF Portal (https://rdfportal.org/).
    Obsolete terms are left out and each term is counted once.

    Returns a dict: `root` {id, iri, label}, `relation`, `total_count`, `returned`,
    `offset`, `has_more`, `next_offset`, `database`, `graph`, `version`, `prefixes`, `ids`,
    `sparql_pattern`, `note`. `ids` are written for a SPARQL VALUES block and `prefixes`
    holds the PREFIX lines they need. `sparql_pattern` (is_a only) is a GRAPH clause
    binding ?term to the same set; in a query on the endpoint of `database` it replaces
    the ID list. `note` reports parts that 'is_a' left out and terms from other ontologies.

    Raises an error for an unknown or obsolete term (naming its replacement when there is
    one), an unsupported ontology, or a failing endpoint.
    """
    iri, ontology = _resolve_term(term)
    if relation not in ("is_a", "is_a_part_of"):
        raise ValueError(f"relation must be 'is_a' or 'is_a_part_of', not '{relation}'.")
    if relation == "is_a_part_of" and ontology.part_of is None:
        extra = (
            " FMA uses regional_part_of / constitutional_part_of instead; see "
            "get_MIE_file('ontology')." if ontology.prefix == "FMA" else ""
        )
        raise ValueError(
            f"{ontology.prefix} has no usable part_of relation on RDF Portal, so only "
            f"relation='is_a' is available for it.{extra}"
        )
    cap = MAX_LABELLED if include_labels else MAX_IDS
    if not 1 <= limit <= MAX_IDS:
        raise ValueError(f"limit must be between 1 and {MAX_IDS}, not {limit}.")
    if offset < 0:
        raise ValueError(f"offset must be 0 or more, not {offset}.")

    exp = await _expand(iri, ontology, relation)
    total = exp.total + int(include_self)
    listed = exp.total <= _MAX_LISTED
    members = (((iri,) if include_self else ()) + exp.ids) if listed else ()
    page = list(members[offset:offset + min(limit, cap)])
    names = await _labels(ontology, page) if include_labels and page else {}
    entries = [(_shorten(i), names.get(i, "") if include_labels else None) for i in page]
    entries = entries[:_fit(entries)]
    ids = [i for i, _ in entries]
    end = offset + len(ids)
    has_more = listed and end < len(members)

    notes = []
    if not listed:
        notes.append(
            f"More than {_MAX_LISTED:,} terms: counted but not listed. Choose a narrower term"
            + (" or use sparql_pattern." if relation == "is_a" else ".")
        )
    if relation == "is_a" and exp.direct_parts:
        notes.append(
            f"Direct parts (part_of) of this term: {exp.direct_parts}. 'is_a' does not "
            "include them; relation='is_a_part_of' does."
        )
    foreign = sum(not i.startswith(ontology.iri_base) for i in members)
    if foreign:
        notes.append(
            f"Terms from other ontologies imported into this graph: {foreign} of {total}."
        )

    result: dict[str, Any] = {
        "root": {"id": _shorten(iri), "iri": iri, "label": exp.label},
        "relation": relation,
        "total_count": total,
        "returned": len(ids),
        "offset": offset,
        "has_more": has_more,
        "next_offset": end if has_more else None,
        "database": ontology.database,
        "graph": ontology.graph,
        "version": exp.version,
        "prefixes": _prefix_lines(ids),
    }
    if include_labels:
        result["labels"] = dict(entries)
    else:
        result["ids"] = ids
    if relation == "is_a":
        result["sparql_pattern"] = _sparql_pattern(iri, ontology, include_self)
    if notes:
        result["note"] = " ".join(notes)
    return result
