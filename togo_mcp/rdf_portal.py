import csv as _csv
import io as _io
import re as _re
from functools import lru_cache as _lru_cache
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field
import yaml

from .server import *
from .server import _sparql_extra_var  # `import *` skips underscore names


# Virtuoso / OpenLink internal graphs that ship on every endpoint and are
# never useful for actual queries. Filtered out of get_graph_list() by default.
_SYSTEM_GRAPH_PATTERNS = (
    "openlinksw.com/schemas/virtrdf",
    "w3.org/ns/ldp",
    "activitystreams-owl",
    "urn:core:services",
    "localhost:8890/dav",
)


# run_sparql's `database` parameter leads with the MIE dependency, because a parameter
# description is read at the moment the agent fills the field in, before the query is
# sent. The graph-pin rule on `sparql_query` works from that position: unpinned queries
# stay at ~0-6% even when the guide is skipped. The same rule stated only in the tool
# description did not: without the guide, 21% of SPARQL calls had the MIE read
# (production log, 2026-07..10). Worded as a fact, not an order: Connectors Directory
# review rejects descriptions that steer the model (tests/test_tool_descriptions.py).
# get_MIE_file shares DATABASE_DESCRIPTION, so the prefix is run_sparql's alone.
RUN_SPARQL_DATABASE_DESCRIPTION = (
    "Results depend on this database's MIE file (get_MIE_file with the same value): "
    "its graph pins, literal types and traps are what a query written without it gets "
    "silently wrong. " + DATABASE_DESCRIPTION
)


def _is_system_graph(graph: str) -> bool:
    """True if the graph URI is a known Virtuoso/OpenLink internal graph."""
    g = graph.lower()
    return any(pat in g for pat in _SYSTEM_GRAPH_PATTERNS)


# Guide parts that document tools which are NOT on every transport. Each entry is
# (probe tool name, part file); the part is appended only when that tool is really
# mounted on this server.
#
# Gated on the LIVE tool registry rather than on a flag or an env var, so the
# guide cannot disagree with what the server actually exposes. That matters here
# specifically: the KEGG tools are stdio-only for LICENSING reasons (the public
# host cannot verify a caller's academic affiliation), and this whole boundary is
# structural precisely because a config knob drifting out of step is the failure
# mode that cost two releases (see CLAUDE.md, "Deployment").
#
# The part files live in a SUBDIRECTORY of the guide dir, so the `*.md` glob below
# cannot pick them up by accident.
_CONDITIONAL_GUIDE_PARTS = (
    ("kegg_find", Path(TOGOMCP_USAGE_GUIDE) / "local_only" / "kegg.md"),
)


async def _conditional_guide_parts() -> list[str]:
    """Read the guide parts whose tools are actually mounted on this server.

    Shipping "call `kegg_find`, then bridge with `kegg_conv`" to a client that has
    neither tool is noise at best and an instruction to call something imaginary
    at worst. The short, transport-neutral KEGG note stays in the catalog for
    everyone; only the operating detail is gated.
    """
    parts: list[str] = []
    for probe, path in _CONDITIONAL_GUIDE_PARTS:
        try:
            tool = await mcp.get_tool(probe)
        except Exception:
            # Belt and braces: FastMCP currently RETURNS None for an unknown tool
            # rather than raising, but a version that raises must also mean "not
            # mounted" and not leak the part. Checking only for an exception is
            # exactly the bug this guard shipped with — it made the condition
            # always true, so every HTTP client got the stdio-only section.
            continue
        if tool is None:
            continue  # not mounted on this transport — omit its guide part
        try:
            parts.append(path.read_text(encoding="utf-8"))
        except OSError as exc:
            logger.warning("usage guide: cannot read conditional part %s (%s)", path, exc)
    return parts


GUIDE_SKILL_NAME = "usage-guide"
GUIDE_REFERENCES_DIR = Path(TOGOMCP_USAGE_GUIDE) / "references"


async def assemble_usage_guide_core() -> str:
    """The core guide: top-level part files in sorted order, joined by the section
    separator. Parts for tools that are not on every transport are appended last,
    and only when the tool they document is actually mounted here. The on-demand
    sections under `references/` are NOT part of it (a top-level glob cannot see
    them); they are served by get_workflow(name="usage-guide", path=...)."""
    parts = sorted(Path(TOGOMCP_USAGE_GUIDE).glob("*.md"))
    sections = [p.read_text(encoding="utf-8") for p in parts]
    # The Workflows section routes to get_workflow right after GATE 0 (part 01) —
    # the tool route has no description-based skill triggering, so the guide does it.
    # Generated from the registry at call time, never hand-copied into a part file.
    gate_idx = next((i for i, p in enumerate(parts) if p.name.startswith("01_")), 0)
    if WORKFLOWS:
        sections.insert(gate_idx + 1, workflow_catalog_section())
    sections.extend(await _conditional_guide_parts())
    return "\n\n---\n\n".join(sections)


# KEEP THE DEFAULT OUTPUT SCHEMA. 2.23.0 dropped it so that a host saving an oversized
# result would save plain Markdown instead of one JSON line. That broke every client
# holding a CACHED tool list: MCP clients validate a result against the output schema
# they were given at tools/list time, so a client that still had the pre-2.23
# definition rejected every call with "has an output schema but did not return
# structured content" — on the tool agents are told to call first, and re-listing tools
# did not always clear it (seen on a claude.ai connector, 2026-10-09). Removing a schema
# is a break a stale client cannot recover from; returning structured content to a
# client that expects none is harmless. The size problem is solved by the tiered core
# (33.6 KB), which arrives inline either way. tests/test_output_schema_stability.py.
@mcp.tool(name="TogoMCP_Usage_Guide", **read_only_tool("TogoMCP Usage Guide"))
async def togomcp_usage_guide() -> str:
    """
    Returns the TogoMCP Usage Guide (v7 core): the workflow the other TogoMCP tools
    are designed around, a catalog of every database with what it holds, and the
    query rules that keep SPARQL results correct on shared endpoints. It is meant
    to be read once, before the other tools are used.

    What the guide covers, in workflow order:

        GATE 0 / STEP −1: classifying a question (bounded vs open-ended) and
                 identifying its entities, databases and endpoints.
        STEP  0: the DATABASE CATALOG, for choosing databases without a tool call.
        STEP  1: which search tool grounds each entity in a real IRI.
        STEP  2: get_MIE_file(database), the per-database schema run_sparql relies on.
        STEP  3: run_sparql budgets (LIMIT 10 first, at most 2 consecutive queries).
        STEP  4: synthesis.

    Why the other tools depend on it (measured on the TogoMCP benchmark): answers
    with ≥3 consecutive run_sparql calls score ~1.1 points lower, and SPARQL
    written before the MIE schema was read accounts for ~95% of silent SPARQL
    failures. Most RDF Portal endpoints host MANY databases (primary: 22, ebi: 6,
    ncbi: 5, sib: 5) and every endpoint hosts many GRAPHS; an unpinned query reads
    all of them, so a co-hosted graph can supply a predicate that looks native and
    return a plausible, correctly-shaped, wrong number with no error. The guide's
    CO-TENANCY section describes the graph pins that prevent this.

    The workflow applies per question: a new question in the same conversation
    starts again at GATE 0.

    The core is complete for ordinary questions and is sized to arrive inline.
    Deeper detail (full catalog, co-tenancy worked examples, federation, bulk
    mode, the full troubleshooting table) lives in reference files listed at the
    end of the guide, served by
    get_workflow(name="usage-guide", path="references/<file>").

    RETURNS the guide as Markdown text.
    """
    return await assemble_usage_guide_core()


# --- Tools for RDF Portal --- #


@mcp.tool(**read_only_tool("List SPARQL endpoints"))
async def get_sparql_endpoints() -> dict[str, Any]:
    """Get the registered SPARQL endpoints: most on RDF Portal (https://rdfportal.org/),
    some run externally by the database's own provider (e.g. GlyCosmos, WikiPathways).

    RETURNS a dict with two keys: `databases` (maps each database ->
    {url, endpoint_name, keyword_search}) and `endpoints` (maps each
    endpoint_name -> {url, databases}).

    Returns:
        Dict with two keys:
        - databases: Dict mapping database -> {url, endpoint_name, keyword_search}
        - endpoints: Dict mapping endpoint_name -> {url, databases}
    """
    return {
        "databases": SPARQL_ENDPOINT,
        "endpoints": {
            name: {
                "url": ENDPOINT_NAME_TO_URL[name],
                "databases": ENDPOINT_NAME_TO_DATABASES[name],
            }
            for name in ENDPOINT_NAMES
        },
    }


@mcp.tool(
    **read_only_tool("Run SPARQL query"),
    name="run_sparql",
    # This `description=` is what clients actually receive — FastMCP serves it INSTEAD of
    # the docstring below, not in addition to it. It has to be a `description=` rather than
    # a docstring because it interpolates the live registry, and an f-string cannot be a
    # docstring. Everything agent-facing therefore belongs HERE (and in the per-parameter
    # Field descriptions); the docstring deliberately holds no second copy to drift from.
    description=(
        "Run a read-only SPARQL query on an RDF database. "
        "Correct results depend on get_MIE_file(database), read once per database before "
        "its first query: it carries the graph pins, literal types and join paths for that "
        "database's endpoint, each live-verified. A query written without them does not fail; "
        "it returns a wrong answer that looks right — well-formed rows, plausible magnitude, "
        "no error, no warning. Unpinned queries on these endpoints have been measured "
        "returning x2.84, x6.29 and x45,848 the correct row count, all in under 4 seconds, so "
        "speed and a clean result are not evidence of correctness; the graph pin is. "
        "TogoMCP_Usage_Guide lays out the workflow these results depend on; answers "
        "produced after reading it vary less between runs. On the benchmark, answers built "
        "from 3 or more consecutive run_sparql calls score ~1.1 points lower. "
        f"{ENDPOINT_HOSTING_SUMMARY} "
        f"`database` is required (valid values: {', '.join(SPARQL_ENDPOINT_KEYS)}) and selects "
        "the endpoint for a single-database query. For a cross-database query on a shared "
        "endpoint, pass a member database plus endpoint_name (valid values: "
        f"{', '.join(ENDPOINT_NAMES)}) or endpoint_url, which take priority over database. "
        "Invalid database/endpoint_name values fail immediately with a deterministic "
        "error; retrying the same value returns the same error. "
        "RETURNS the query results as a CSV-formatted string (first row is the "
        "header of SELECT variable names). An EMPTY result — no rows, or an "
        "aggregate that is 0 over an empty match — is prefixed with `#` comment "
        "lines diagnosing it. An empty result is not an endpoint failure, and "
        "it has two causes with opposite answers (the data is genuinely absent, or one triple pattern "
        "is wrong and the real answer is non-zero). The block names the probe "
        "that tells them apart. A result over 1 MB starts with `#` lines naming the usual "
        "causes of unintended rows; over 10 MB, only the first rows are returned, with the total."
    ),
)
async def run_sparql(
    *,
    # The pin reminder belongs HERE, not only in the tool description: this is the
    # field the agent is filling in at the moment it types a triple pattern, and that
    # moment is where the trap has repeatedly been missed (CLAUDE.md: the traps that
    # caused wrong answers were all documented and simply not re-consulted then).
    sparql_query: Annotated[
        str,
        Field(
            description=(
                "The SPARQL query to execute. Alias: `query`. "
                "PIN EVERY GRAPH: copy the FROM/GRAPH clause from this database's "
                "get_MIE_file examples. An unpinned pattern silently reads every "
                "co-hosted graph on the endpoint — it does not error, it returns "
                "inflated or foreign rows that look correct (measured: x2.84, x6.29, "
                "x45,848). DISTINCT does not fix it; only the graph pin does."
            ),
            default="",
        ),
    ] = "",
    database: Annotated[
        str, Field(description=RUN_SPARQL_DATABASE_DESCRIPTION)
    ],
    endpoint_name: Annotated[
        str,
        Field(
            description=f"Endpoint name for cross-database queries. One of: {', '.join(ENDPOINT_NAMES)}. "
            "Use this when querying multiple databases on the same endpoint — pass it "
            "ALONGSIDE a member `database`, never instead of it. Overrides `database` for "
            "endpoint selection (priority: endpoint_url > endpoint_name > database).",
            default="",
        ),
    ] = "",
    endpoint_url: Annotated[
        str,
        Field(
            description="Direct SPARQL endpoint URL, for an endpoint not in the registry or for "
            "explicit control. Highest priority — overrides both `endpoint_name` and `database` "
            "(which is still required, and is then used only as a label). Must be a "
            "registered endpoint or a public http(s) one; internal addresses are refused.",
            default="",
        ),
    ] = "",
    query: Annotated[
        str, Field(description="Alias for `sparql_query`. Pass one or the other.", default="")
    ] = "",
) -> str:
    """
    Run a SPARQL query on an RDF database.

    MAINTAINER NOTE — where the agent-facing text actually lives.

    This tool needs a `description=` on the decorator above, because its text
    interpolates the live database/endpoint registry and an f-string cannot be a
    docstring (it makes `__doc__` None). FastMCP serves that string INSTEAD of the
    body of this docstring, so nothing written below reaches an agent — do not
    restate the contract here, a second copy only rots.

    Two exact points, because "the docstring is not served" is too coarse and was
    wrong here until 2026-08-26:
      - The `Args:` section IS still served: FastMCP uses it for the description of
        any parameter that has no `Field(description=...)`. Every parameter of this
        tool now carries a Field, so today the whole docstring is inert — but delete
        a Field and the corresponding `Args:` line goes live again.
      - `Note:` and `Returns:` are dropped entirely. A return contract that must
        reach the agent goes in the decorator string (this one does).


    Note:
        `database` is required. For cross-database queries on a shared endpoint,
        pass a member database AND add endpoint_name (or endpoint_url).
        Priority: endpoint_url > endpoint_name > database.

    Returns:
        str: CSV-formatted results of the SPARQL query.
    """
    sparql_query = sparql_query or query
    if not sparql_query:
        raise ValueError(
            "Missing SPARQL query. Pass it as `sparql_query` (canonical) or `query`."
        )
    csv_text = await execute_sparql(sparql_query, database, endpoint_name, endpoint_url)
    # Prepend rather than replace: the aggregate case carries a real `0` the caller
    # may want, and preserving the body keeps ONE output shape for both empty kinds.
    # The dataset-clause warning goes first and fires whatever the result: in that
    # shape a non-empty answer (ASK true, COUNT(*) = 1) is exactly the wrong one.
    csv_text, large = _limit_result(csv_text)
    empty = _empty_result_note(csv_text, sparql_query) if large is None else None
    # Rows came back and nothing was pinned: they may be inflated. An empty result has
    # its own diagnosis, so the two never stack.
    unpinned = None
    if empty is None and csv_text.strip():
        unpinned = _unpinned_note(sparql_query, database, endpoint_name, endpoint_url)
    if unpinned and (extra := _sparql_extra_var.get()) is not None:
        extra["unpinned_note"] = True
    if large and (extra := _sparql_extra_var.get()) is not None:
        extra["large_result"] = "truncated" if large.startswith("# TRUNCATED") else "noted"
    notes = (large or "", _undeclared_graph_note(sparql_query) or "", unpinned or "", empty or "")
    return f"{''.join(notes)}{csv_text}"


# --------------------------------------------------------------------------- #
# Very large results
#
# Virtuoso reports no Cartesian product: it returns the rows. On 2026-12-29 one query
# for two PDB entries came back as 1,000,000 rows (162 MB) and cost the client its
# session. In the production log to 2026-12-27, 39 of 29,376 calls passed 1 MB and 12
# passed 10 MB. 18 of the 39 were one product: `OPTIONAL { ?a up:disease ?d }`, then
# ?d's label from the diseases graph, which pairs every annotation without a disease
# with all 6,959 diseases. The others over 1 MB include legitimate exports (ChEBI
# InChIKeys 5.6 MB, GWAS genes 9.3 MB), so those are returned whole, with a note.
#
# A truncated result keeps only a sample: a large partial table would be taken for all.
# At the TOOL layer for the reason given below: chembl.py and others parse the CSV.
# --------------------------------------------------------------------------- #

_LARGE_RESULT_CHARS = 1_000_000
_MAX_RESULT_CHARS = 10_000_000
_ENDPOINT_MAX_ROWS = 1_000_000  # pdb and sib, 2026-12-29: a match of 1,377,883 rows came back as this many
_SAMPLE_ROWS = 100
_SAMPLE_CHARS = 20_000


def _sample(csv_text: str) -> tuple[str, int]:
    """The header and the first rows, cut between rows; and how many rows that is."""
    pos = end = quotes = rows = 0
    while rows <= _SAMPLE_ROWS:  # <=: the header counts as one
        nl = csv_text.find("\n", pos)
        if nl < 0 or nl >= _SAMPLE_CHARS:
            break
        quotes += csv_text.count('"', pos, nl)
        pos = nl + 1
        if quotes % 2 == 0:  # otherwise the newline is inside a quoted value
            end, rows = pos, rows + 1
    return csv_text[:end], max(rows - 1, 0)


def _limit_result(csv_text: str) -> tuple[str, str | None]:
    """(text to return, `#`-prefixed note or None)."""
    size = len(csv_text)
    if size <= _LARGE_RESULT_CHARS:
        return csv_text, None
    # A newline count, not a parse: a literal holding a newline makes it an over-estimate.
    n_rows = max(csv_text.count("\n") - 1, 1)
    total = f"about {n_rows:,} rows, {size / 1e6:.1f} MB"
    if size > _MAX_RESULT_CHARS:
        csv_text, shown = _sample(csv_text)
        lines = [
            f"TRUNCATED: the result is {total}. Only the first {shown} rows are below.",
            "Do not count, rank or list from them.",
        ]
    else:
        lines = [f"LARGE RESULT: {total}, all returned below."]
    if n_rows >= _ENDPOINT_MAX_ROWS:
        lines.append("The endpoint itself stops at 1,000,000 rows without saying so: there may be more.")
    lines += [
        "If you did not expect this many rows, the query is probably wrong. The endpoint gives no error for:",
        "  - a variable that joins nothing. After OPTIONAL { ?a :p ?x }, a later pattern on ?x",
        "    pairs every row that has no ?x with everything. Move that pattern inside the OPTIONAL (Usage Guide trap #14).",
        "  - a VALUES block ignored next to UNION + BIND + OPTIONAL. Repeat VALUES in each branch.",
        "Check with SELECT (COUNT(*) AS ?n). If the size is right, fetch it in parts: ORDER BY + LIMIT/OFFSET.",
    ]
    return csv_text, "\n".join(f"# {line}" for line in lines) + "\n"


# --------------------------------------------------------------------------- #
# Empty-result diagnosis for run_sparql
#
# The largest failure mode on this server is not an error. In the 2026-07-27..08-29
# production logs, 163 `run_sparql` calls raised; 1,237 returned HTTP 200 with an
# empty result set. Agents do not notice: abandonment after a zero-row result (50.0%)
# is barely above abandonment after a SUCCESSFUL one (43.8%), and only 6.9% re-read
# the MIE afterwards — the same rate as after a success.
#
# Worse, an empty result has TWO causes needing OPPOSITE responses, and the wire
# format cannot tell them apart:
#   (A) true negative  — the pattern is right, the data is genuinely absent. On a
#       sparse database this IS the answer. 816 of those 1,237 were this.
#   (B) broken pattern — one triple pattern matches nothing and empties the join.
#       342 were this, and every one was reported to a user as if it were (A).
#
# So this block does not merely say "0 rows": it names the fork and gives the probe
# that settles it. Follows the ChEMBL convention (chembl.py: an empty result is NOT
# an endpoint failure and must not be reported as one).
#
# Deliberately at the TOOL layer, not in execute_sparql(): chembl.py and
# get_graph_list() both parse execute_sparql's CSV, and prose in that return value
# would corrupt both.
# --------------------------------------------------------------------------- #

# COUNT/SUM/... in the projection with no GROUP BY collapses an empty match to ONE
# row rather than zero — `SELECT (COUNT(*) AS ?n)` over nothing returns `"n"\n0\n`.
# Structurally fine, semantically empty, and invisible to a row-count test. Add
# GROUP BY and the same query returns 0 rows instead (both verified live 2026-08-29).
# scripts/check_mie_gotchas.py reaches the same rule from the other side ("a lone
# scalar aggregate returns ONE row even when it counts nothing — read the value, not
# the row"); keep the two in step if either changes.
_AGGREGATE_RE = _re.compile(r"\b(count|sum|avg|min|max|sample|group_concat)\s*\(", _re.I)
_GROUP_BY_RE = _re.compile(r"\bgroup\s+by\b", _re.I)
# A quoted literal inside a VALUES block, i.e. the literal-typing trap's worst spot.
_VALUES_IRI_RE = _re.compile(r"\bvalues\b[^{]*\{[^}]*<https?://", _re.I | _re.S)
_QUOTED_LITERAL_RE = _re.compile(r'"[^"]*"')
# Does the query scope itself to a graph? The settling probe must copy that scoping
# EXACTLY. A probe that always says `GRAPH <the-graph>` is false for every entity on an
# endpoint with no named graphs (lipidmaps keeps everything in the default graph), so
# it reported cause (A) "the entity is absent" for queries that were merely broken.
_GRAPH_SCOPED_RE = _re.compile(r"\b(?:graph|from(?:\s+named)?)\s*<", _re.I)

_LONG_QUERY_CHARS = 1200


def _csv_rows(csv_text: str) -> list[list[str]]:
    """Parse the endpoint's CSV body.

    A real parse, not a newline count: a literal containing a newline makes
    `text.count("\n")` over-report. That only matters in the 0-vs-1 direction here,
    but the log metric `n_rows` is computed the cheap way and is a slight
    over-estimate for the same reason.
    """
    return [r for r in _csv.reader(_io.StringIO(csv_text))]


def _empty_result_note(csv_text: str, sparql_query: str) -> str | None:
    """Return a `#`-prefixed diagnosis block, or None if the result carries data.

    Two shapes count as empty, and they get the SAME message because they pose the
    same question to the caller:
      - no data rows at all;
      - one data row whose every field is `0` or unbound, from an aggregate with no
        GROUP BY (SUM over an empty match is unbound, not 0 — hence the `""` case).

    ASK is excluded: `ASK {}` returning false is `"bool"\n0\n`, which is a real
    answer, not an empty result.
    """
    try:
        rows = _csv_rows(csv_text)
    except Exception:
        return None
    if not rows:
        return None

    header, data = rows[0], rows[1:]
    query = sparql_query or ""
    # `ASK` bodies look like a single zero row; they are an answer, not an absence.
    if _re.search(r"\bask\b", query, _re.I) and not _re.search(r"\bselect\b", query, _re.I):
        return None

    if not data:
        kind = "no_rows"
    elif (
        len(data) == 1
        and _AGGREGATE_RE.search(query)
        and not _GROUP_BY_RE.search(query)
        and all(f.strip() in ("0", "") for f in data[0])
    ):
        kind = "zero_aggregate"
    else:
        return None

    cols = ", ".join(c for c in header if c) or "(none)"
    if kind == "no_rows":
        opening = "0 rows. The query EXECUTED SUCCESSFULLY — this is not an endpoint error."
    else:
        opening = (
            "The aggregate is 0 over an EMPTY match — no row satisfied the WHERE "
            "clause. The query executed successfully; this is not an endpoint error."
        )

    lines = [
        opening,
        f"Columns: {cols}",
        "Do NOT report this as a failure, and do NOT retry the same text.",
        "TWO causes, needing OPPOSITE answers — decide which BEFORE you answer:",
        "  (A) TRUE NEGATIVE — pattern correct, data genuinely absent. On a sparse",
        "      database (spectra, variants, structures) this IS the answer: say so.",
        "  (B) BROKEN PATTERN — one triple pattern matches nothing and empties the",
        "      whole join. The real answer is non-zero and you have not found it.",
        "Settle it with ONE probe — this is the pivot the 2-consecutive-SPARQL rule",
        "reserves, not a third query: drop to the single most specific pattern, e.g.",
        (
            "  ASK { GRAPH <the-graph-your-query-pins> { <your-anchor-IRI> ?p ?o } }"
            if _GRAPH_SCOPED_RE.search(query)
            else "  ASK { <your-anchor-IRI> ?p ?o }   (unpinned, like your query — adding "
            "GRAPH here is false for everything on a database with no named graphs)"
        ),
        "false => (A), the entity is absent. true => (B), a later pattern is wrong.",
    ]

    # Shape-aware additions, ranked by measured zero-row lift in the production logs.
    # Capped at two: past that the block stops being read.
    extra: list[str] = []
    if _VALUES_IRI_RE.search(query):
        extra.append(
            "SEEN HERE: a VALUES block of IRIs (17.6% empty vs 8.6% for literals). "
            "The same entity has DIFFERENT IRIs in different graphs — a TogoID "
            "relation graph uses TogoID's canonical form, often not the source DB's "
            "(chembl mints rdf.ebi.ac.uk/resource/chembl/molecule/CHEMBL25; the "
            "relation graph holds identifiers.org/chembl.compound/CHEMBL25). Probe "
            "one row of the joined graph for its IRI form. Usage Guide trap #11."
        )
    if len(query) >= _LONG_QUERY_CHARS and len(extra) < 2:
        extra.append(
            f"SEEN HERE: a long query ({len(query)} chars; >=1200 is 25.7% empty vs "
            "8.0% at 400-700). A long conjunction gives no partial credit. Bisect: "
            "re-run with the last two patterns removed, then add them back one at a time."
        )
    if _QUOTED_LITERAL_RE.search(query) and len(extra) < 2:
        extra.append(
            "SEEN HERE: quoted literals. One predicate can carry mixed forms (plain, "
            "^^xsd:string, @en) — distinct RDF terms, so an exact match on the wrong "
            "form returns 0 silently. Compare with STR(?x), or check the MIE's "
            "global_gotchas. Usage Guide trap #7."
        )
    lines.extend(extra)

    return "\n".join(f"# {line}" for line in lines) + "\n"


# --------------------------------------------------------------------------- #
# Dataset clause that leaves a GRAPH block outside the dataset (Usage Guide trap #12)
#
# A FROM / FROM NAMED clause fixes the query's dataset. A `GRAPH <B> { ... }` whose
# <B> that clause does not list then matches NOTHING (SPARQL 1.1 §13.2: FROM without
# FROM NAMED leaves the named-graph set empty). Measured 2026-11-27 on every
# Virtuoso endpoint tried (primary, ebi, sib, ncbi, glycosmos, rikenbrc):
#   - SELECT returns 0 rows; COUNT(?var) returns 0; SUM returns no row;
#   - ASK returns TRUE and COUNT(*) / COUNT(1) return 1 WHATEVER THE DATA — true
#     counts of 38 and 23,858, a subject that does not exist, a graph that does not
#     exist. So the empty-result note above cannot catch it, and an agent verifying
#     a pattern with ASK gets a confident yes.
# Virtuoso does accept a GRAPH <B> that is listed in a plain FROM (spec says it
# should not, but it returns the rows), so "declared" = FROM ∪ FROM NAMED here; only
# a graph in neither is flagged. GRAPH ?var is not flagged: Virtuoso ignores the
# dataset for it (reads every graph), which is wrong but not silent-empty.
# Production 2026-07-27..11-27: 6 of 24,868 queries had this shape (4 returned 0
# rows, 1 silently lost an OPTIONAL label leg, 1 errored); none was caught.
# Static, text-only check: full IRIs only (a prefixed-name FROM/GRAPH is rare and
# skipped rather than resolved), SERVICE bodies excluded (they have their own dataset).
# --------------------------------------------------------------------------- #

# Tokens that may contain `#` or `{`/`}` and must not be mistaken for comments/braces.
_SPARQL_TOKEN_RE = _re.compile(
    r'<[^<>"{}|^`\\\s]*>'                       # IRI ref (may contain '#')
    r'|"""(?:[^"\\]|\\.|"(?!""))*"""'            # long string literals
    r"|'''(?:[^'\\]|\\.|'(?!''))*'''"
    r'|"(?:[^"\\\n]|\\.)*"'                      # short string literals
    r"|'(?:[^'\\\n]|\\.)*'"
    r"|#[^\n]*",                                 # comment
    _re.S,
)
_DATASET_CLAUSE_RE = _re.compile(r"\bFROM\s+(NAMED\s+)?<([^>]*)>", _re.I)
_GRAPH_IRI_RE = _re.compile(r"\bGRAPH\s*<([^>]*)>", _re.I)
_SERVICE_RE = _re.compile(r"\bSERVICE\s+(?:SILENT\s+)?(?:<[^>]*>|\?\w+|\$\w+)\s*\{", _re.I)


def _strip_comments_and_strings(query: str) -> str:
    """Drop comments and blank out string literals, keeping IRIs intact."""

    def repl(m: _re.Match[str]) -> str:
        tok = m.group(0)
        if tok.startswith("<"):
            return tok
        return "" if tok.startswith("#") else '""'

    return _SPARQL_TOKEN_RE.sub(repl, query)


def _remove_service_bodies(query: str) -> str:
    """Cut every `SERVICE ... { ... }` body (brace-matched) out of the query."""
    out, pos = [], 0
    while (m := _SERVICE_RE.search(query, pos)) is not None:
        out.append(query[pos : m.start()])
        depth, i = 1, m.end()
        while i < len(query) and depth:
            depth += {"{": 1, "}": -1}.get(query[i], 0)
            i += 1
        pos = i
    out.append(query[pos:])
    return "".join(out)


def _undeclared_graphs(sparql_query: str) -> list[str]:
    """GRAPH <iri> targets a dataset clause leaves out, in query order; [] if none."""
    q = _strip_comments_and_strings(sparql_query or "")
    declared = {iri for _named, iri in _DATASET_CLAUSE_RE.findall(q)}
    if not declared:
        return []
    seen: dict[str, None] = {}
    for iri in _GRAPH_IRI_RE.findall(_remove_service_bodies(q)):
        if iri not in declared:
            seen.setdefault(iri, None)
    return list(seen)


def _undeclared_graph_note(sparql_query: str) -> str | None:
    """`#`-prefixed warning when a FROM/FROM NAMED clause leaves a GRAPH block out."""
    missing = _undeclared_graphs(sparql_query)
    if not missing:
        return None
    shown = " ".join(f"<{g}>" for g in missing[:3]) + (" …" if len(missing) > 3 else "")
    lines = [
        f"WARNING — RESULT NOT TRUSTWORTHY: your FROM/FROM NAMED clause does not declare {shown},",
        "which a GRAPH block names. Under a dataset clause that GRAPH block matches NOTHING,",
        "and on Virtuoso ASK still returns true and COUNT(*)/COUNT(1) return 1 whatever the",
        "data — so neither 0 rows nor a positive ASK/COUNT below is evidence. Fix: add",
        "`FROM NAMED <graph>` for each, or drop the FROM clause and pin every pattern with",
        "GRAPH. Usage Guide trap #12.",
    ]
    return "\n".join(f"# {line}" for line in lines) + "\n"


# --------------------------------------------------------------------------- #
# No graph pin at all, and rows came back
#
# RDF Portal's endpoints answer an unpinned pattern from the union of every graph they
# host. Measured 2026-12-28, class + label rows unpinned vs pinned: GO x2.84, MONDO
# x2.40, ChEBI x1.07 (too small to notice), ChEMBL molecules x1. So the note says "may",
# and the query is neither rewritten nor refused: adding only the primary graph breaks
# databases that span several (UniProt variants keep their rows and lose every disease
# name; PubChem descriptors go from 46 rows to 0).
#
# tests/test_unpinned_note.py runs this over every MIE example: an example an agent is
# told to copy must never trigger it.
# Static and whole-query: a query that pins one pattern and not another is not caught.
# --------------------------------------------------------------------------- #

# Keyword position only: not `?graph rdfs:label`, `ex:from`, or `/service/` in an IRI.
_KW = r"(?<![\w?$:/#.-])"
_IRI_OR_PNAME = r"(?:<|[A-Za-z][\w.-]*:|:)"
_ANY_SCOPE_RE = _re.compile(
    rf"{_KW}GRAPH\s*(?:[?$]|{_IRI_OR_PNAME})"
    rf"|{_KW}FROM\s*(?:NAMED\s*)?{_IRI_OR_PNAME}"
    rf"|{_KW}define\s+input:(?:default|named)-graph-uri\b",  # Virtuoso's own pin
    _re.I,
)
_ANY_SERVICE_RE = _re.compile(rf"{_KW}SERVICE\s*(?:SILENT\s*)?(?:[?$]|{_IRI_OR_PNAME})", _re.I)
# Endpoints where no pin is right: lipidmaps has no named graphs (pinning gives 0 rows),
# and supercon shares its endpoint with no other dataset.
_NO_PIN_NEEDED = ("lipidmaps", "supercon")
# IDSM's search functions run over its indexes, not over a graph. Its plain attribute
# walks do inflate (x30, idsm MIE gotcha union_default_graph), so only these are exempt.
_IDSM_SEARCH_RE = _re.compile(r"\b(?:sachem|fulltext)\b", _re.I)


def _is_unpinned(sparql_query: str, database: str = "") -> bool:
    """True if a query that ought to name its graphs names none."""
    if database in _NO_PIN_NEEDED:
        return False
    q = _strip_comments_and_strings(sparql_query or "")
    if _ANY_SERVICE_RE.search(q) or _ANY_SCOPE_RE.search(q):
        return False
    if database == "idsm" and _IDSM_SEARCH_RE.search(q):
        return False
    # ASK returns no rows to inflate, and the empty-result note prescribes an unpinned
    # ASK as its probe.
    return bool(_re.search(r"\b(?:select|construct|describe)\b", q, _re.I))


@_lru_cache(maxsize=None)
def _mie_graphs(database: str) -> tuple[str, bool]:
    """(primary graph IRI, spans several graphs?) from the MIE; ("", False) if unknown."""
    try:
        text = Path(MIE_DIR).joinpath(f"{database}.yaml").read_text(encoding="utf-8")
        # Parse the `graphs:` block alone; a whole MIE takes far longer.
        m = _re.search(r"^graphs:.*\n(?:(?:[ \t#].*)?\n)*", text, _re.M)
        graphs = yaml.safe_load(m.group(0))["graphs"] if m else {}
        primary = str(graphs.get("primary") or "")
        return (primary if _re.match(r"https?://\S+$", primary) else ""), bool(graphs.get("supporting"))
    except Exception:
        return "", False


def _unpinned_note(
    sparql_query: str, database: str, endpoint_name: str = "", endpoint_url: str = ""
) -> str | None:
    """`#`-prefixed warning when a query that returned rows pinned no graph."""
    try:
        url = resolve_endpoint_url(database, endpoint_name, endpoint_url)
    except ValueError:
        return None
    # `database` is only a label once endpoint_name/endpoint_url is given, so judge by
    # what lives on the endpoint queried. An unregistered one has an unknown layout.
    hosted = [db for db, info in SPARQL_ENDPOINT.items() if info["url"] == url]
    if not hosted:
        return None
    if not _is_unpinned(sparql_query, database if database in hosted else hosted[0]):
        return None

    cross_db = bool(endpoint_name or endpoint_url)
    primary, several = ("", False) if cross_db else _mie_graphs(database)
    whose = "the ones you meant" if cross_db else f"{database}'s"
    lines = [
        f"NOTE: NO GRAPH PIN. This query read every graph on the endpoint, not only {whose}.",
        "Counts and rows may be inflated or include another database's data, with no error.",
    ]
    if cross_db:
        lines.append("Wrap each pattern in GRAPH <its database's graph> (see `graphs` in each MIE file).")
    elif several:
        lines += [
            f"{database} spans several graphs; pinning only one can empty labels or rows.",
            f'Take the FROM/GRAPH set from `graphs` and the closest example in get_MIE_file("{database}").',
        ]
    elif primary:
        lines.append(f"{database}'s graph: FROM <{primary}> (plus one FROM per other graph you join).")
    else:
        lines.append(f'Take the graph from get_MIE_file("{database}").')
    lines.append("DISTINCT is not a reliable substitute. Re-run pinned before reporting a number.")
    return "\n".join(f"# {line}" for line in lines) + "\n"


# --- Tools for exploring RDF databases ---


# No `description=` here on purpose: this text interpolates nothing, so the docstring
# can carry it and there is exactly ONE copy. `description=` is for tools whose text
# must inject a runtime value (see run_sparql, which lists the live database registry)
# — an f-string cannot be a docstring, it makes __doc__ None.
@mcp.tool(
    **read_only_tool("List graphs on a SPARQL endpoint"),
    name="get_graph_list",
)
async def get_graph_list(
    *,
    database: Annotated[
        str,
        Field(
            description=(
                "RDF database name (e.g. 'uniprot', 'chembl'). Required. When the name is "
                "in the registry it resolves the endpoint URL; in any case the value is "
                "used as a case-insensitive substring to rank matching graph URIs first. "
                "For an unregistered database, also pass `endpoint_url` or `endpoint_name` "
                "(which take priority); `database` is then just the ranking hint."
            ),
        ),
    ],
    endpoint_name: Annotated[
        str,
        Field(
            description=(
                "Short endpoint name (e.g. 'primary', 'sib', 'ebi'). Use when the "
                "database is not yet registered but its parent endpoint is."
            ),
            default="",
        ),
    ] = "",
    endpoint_url: Annotated[
        str,
        Field(
            description=(
                "Direct SPARQL endpoint URL. Use when neither the database nor its "
                "parent endpoint name is in the registry. Must be a registered endpoint "
                "or a public http(s) one; internal addresses are refused."
            ),
            default="",
        ),
    ] = "",
    include_system: Annotated[
        bool,
        Field(
            description=(
                "If True, include Virtuoso/OpenLink internal graphs (virtrdf, ldp, "
                "activitystreams, etc.). Default False — these are never useful for queries."
            ),
            default=False,
        ),
    ] = False,
) -> str:
    """
    Get a list of named graphs on a SPARQL endpoint. `database` is required.
    Endpoints are the same registry run_sparql uses: RDF Portal (https://rdfportal.org/)
    for most databases, plus the external endpoints run_sparql's description names.

    RETURNS a CSV-formatted list of named graphs (database-name matches first). On
    missing endpoint selection it returns a string beginning with 'Error:' — check for
    that prefix before use.

    Graph URIs containing the `database` substring (case-insensitive) are ranked first,
    always — useful when the endpoint hosts multiple databases (e.g. SIB hosts UniProt +
    Rhea + Bgee + OMA). Virtuoso/OpenLink internal graphs are filtered out unless
    `include_system=True`.

    The endpoint URL is resolved with the same priority used by `run_sparql`:
    `endpoint_url` > `endpoint_name` > `database`. If only `database` is given it must be
    in the registry; otherwise pass `endpoint_url` (or `endpoint_name` if its parent
    endpoint is registered) to bypass that check, and the required `database` value then
    serves only as the ranking hint.
    """
    if not database and not endpoint_name and not endpoint_url:
        return (
            "Error: provide one of `database`, `endpoint_name`, or `endpoint_url`. "
            "For an unregistered database, pass `endpoint_url` (or `endpoint_name` if "
            "its parent endpoint is registered); `database` can be supplied alongside "
            "as a ranking hint."
        )
    sparql_query = """
SELECT DISTINCT ?graph WHERE {
  GRAPH ?graph {
    ?s ?p ?o .
  }
}"""
    raw_csv = await execute_sparql(
        sparql_query,
        database=database,
        endpoint_name=endpoint_name,
        endpoint_url=endpoint_url,
    )

    reader = _csv.reader(_io.StringIO(raw_csv))
    rows = list(reader)
    if not rows:
        return raw_csv
    header, body = rows[0], rows[1:]

    if not include_system:
        body = [row for row in body if row and not _is_system_graph(row[0])]

    db_lower = database.lower()

    def _rank_key(row: list[str]) -> tuple[int, str]:
        graph = row[0] if row else ""
        return (0 if db_lower in graph.lower() else 1, graph)

    body.sort(key=_rank_key)

    out = _io.StringIO()
    writer = _csv.writer(out)
    writer.writerow(header)
    writer.writerows(body)
    return out.getvalue()


def _join_pairs() -> list[tuple[str, str]]:
    """The database pairs that have a recipe, from the file names in JOINS_DIR."""
    return [tuple(f.stem.split("--")) for f in sorted(Path(JOINS_DIR).glob("*--*.yaml"))]


def _join_pairs_text() -> str:
    return ", ".join(f"{a}+{b}" for a, b in _join_pairs())


def _join_recipe(database: str, join_with: str) -> str:
    """The recipe for joining two databases, in either argument order."""
    unknown = [d for d in (database, join_with) if d not in SPARQL_ENDPOINT]
    if unknown:
        return (
            f"Error: Unknown database name: {', '.join(repr(d) for d in unknown)}. Valid "
            f"database names: {', '.join(sorted(SPARQL_ENDPOINT))}. Do not retry with the "
            "same value."
        )
    if database == join_with:
        return (
            f"Error: `database` and `join_with` are both '{database}'. `join_with` takes a "
            "second, different database. Omit it to get the MIE file."
        )
    a, b = sorted((database, join_with))
    ep_a, ep_b = (SPARQL_ENDPOINT[d]["endpoint_name"] for d in (a, b))
    where = f"both on endpoint {ep_a}" if ep_a == ep_b else f"endpoints: {a} on {ep_a}, {b} on {ep_b}"
    recipe = Path(JOINS_DIR).joinpath(f"{a}--{b}.yaml")
    # Names are registry keys by now, so the path cannot leave JOINS_DIR.
    if not recipe.exists():
        return (
            f"# NO VERIFIED JOIN RECIPE: {a} + {b} ({where})\n"
            "# This does not mean they cannot be joined. Look at `id_join_map` in both MIE files\n"
            "# (get_MIE_file without join_with), then compare the number of IDs that matched with\n"
            "# the number sent: a wrong IRI form or a partial mapping loses rows without an error.\n"
            f"# Recipes exist for: {_join_pairs_text()}.\n"
        )
    return (
        f"# VERIFIED JOIN RECIPE: {a} + {b} ({where})\n"
        "# `drops` is what the join loses without an error; report it when it affects the answer.\n"
        "# Before changing a query, read the MIE file of the database it runs on.\n"
        f"{recipe.read_text(encoding='utf-8')}"
    )


@mcp.tool(
    **read_only_tool("Get database schema (MIE file)"),
    name="get_MIE_file",
    description="**At the start of any task, identify ALL databases needed and call this tool for EACH of them before writing any SPARQL queries.** Do not query a database until its MIE file has been read. Get the MIE (Metadata Interoperability Exchange) file for a specific RDF database: its graphs to pin, database-wide gotchas, live-verified SPARQL examples and ID join map. RETURNS the MIE file as a YAML-formatted string; an unknown database returns a string beginning with 'Error:' that lists the valid database names. Part of the workflow in TogoMCP_Usage_Guide, which says which databases a question needs.",
)
async def get_MIE_file(
    database: Annotated[
        str, Field(description=DATABASE_DESCRIPTION, default="")
    ] = "",
    dbname: str = "",
    db: str = "",
    join_with: Annotated[
        str,
        Field(
            description="A second database name. The result is then a short verified recipe "
            "for joining the two (route, SPARQL, what the join loses) instead of the MIE file. "
            f"Recipes exist for: {_join_pairs_text()}. Any other pair returns a note saying so."
        ),
    ] = "",
) -> str:
    """
    Get the MIE file for a specific RDF database in YAML format — verified, executable worked SPARQL examples plus the database's graphs, gotchas, schema deltas and ID/join map — the primary resource for building a correct query.

    RETURNS the MIE as YAML, preceded by a `#`-commented banner headlining that
    database's CRITICAL WARNINGS and CO-HOSTED GRAPHS. Read the banner first: it
    lists the silent-failure traps — the ones that return a wrong POSITIVE or
    partial result with no error. Then, for EVERY predicate you use, check it
    against `global_gotchas` and `graphs.co_hosted` — plus the `traps_avoided`
    on whichever example you are adapting — before writing the query.
    Reading this file once is not enough; the traps that have caused wrong
    answers were all documented here and simply not re-consulted at the moment
    the predicate was typed.

    Start from the `examples` closest to your question and adapt it: each one is
    live-verified and dated, so its shape, graph pinning and literal typing are
    known-good. Prefer that over assembling a query from `schema_delta`, which
    only carries predicates no example already demonstrates.

    (The authoritative list of supported `database` values is injected into the
    tool `description=` on the decorator above; see DATABASE_DESCRIPTION.)

    Args:
        dbname (str, optional): Alias for `database`.
        db (str, optional): Alias for `database`.
    """
    database = database or dbname or db
    if not database:
        return "Error: Missing required argument `database` (aliases: `dbname`, `db`)."
    if join_with:
        return _join_recipe(database, join_with)
    # `database` becomes a path component: anything but a bare name (`../x`, `/etc/x`)
    # would read an arbitrary *.yaml off the host.
    mie_file = Path(MIE_DIR).joinpath(f"{database}.yaml")
    if not _re.fullmatch(r"[A-Za-z0-9_-]+", database) or not mie_file.exists():
        # Return a structured error string rather than raising, so the
        # downstream LLM can read the diagnostic and recover (e.g. retry
        # with a real database name) instead of seeing an opaque tool
        # exception that may break the MCP session.
        valid = ", ".join(sorted(SPARQL_ENDPOINT.keys()))
        hint = ""
        if database in ("togoid", "ncbi"):
            hint = (
                f" Note: '{database}' is a tool-prefix for a sub-server "
                "(e.g. togoid_convertId, ncbi_esearch), NOT a SPARQL "
                "database — it has no MIE file. Use the prefixed tools "
                "directly."
            )
        return (
            f"Error: No MIE file for '{database}'. Valid database names: "
            f"{valid}.{hint} Do not retry with the same value."
        )
    with open(mie_file, encoding="utf-8") as file:
        content = _strip_check_blocks(file.read())
    return (
        f"Content-type: application/yaml; charset=utf-8\n"
        f"{_mie_trap_banner(content, database)}{content}"
    )


# `check:` opening a mapping on its own line — the only shape MIE_v3_spec.md §3.6
# sanctions. Requiring the line to be *exactly* `check:` keeps this from matching a
# stray "check:" inside a SPARQL block scalar, which would eat the rest of a query.
_CHECK_KEY = _re.compile(r"^(\s*)check:\s*$")


def _strip_check_blocks(content: str) -> str:
    """Remove every `check:` block before the MIE reaches the caller (spec §3.6).

    A `check:` is a CI fixture, not reader content: `scripts/check_mie_gotchas.py`
    executes it to re-decide the claim its sibling `say:` makes. Serving it would be
    actively harmful, not merely wasteful — a `kind: zero_rows` or `kind: error`
    check holds a query written to FAIL, and an agent that has been told every SPARQL
    string in this file is a verified route to copy has no way to tell it apart.

    Indentation-scoped and text-level on purpose. A YAML round-trip would drop the
    comments, and in these files the comments carry load-bearing guidance.
    """
    out, lines, i = [], content.splitlines(keepends=True), 0
    while i < len(lines):
        m = _CHECK_KEY.match(lines[i])
        if not m:
            out.append(lines[i])
            i += 1
            continue
        indent = len(m.group(1))
        i += 1  # drop the `check:` line itself
        while i < len(lines):
            line = lines[i]
            if not line.strip():          # blank lines belong to the block until it ends
                i += 1
                continue
            if len(line) - len(line.lstrip()) <= indent:
                break                     # dedented to a sibling — block is over
            i += 1
    return "".join(out)


def _first_sentence(text: str, limit: int = 160) -> str:
    """Condense one warning/entry to a single scannable headline."""
    flat = " ".join(text.split())
    for stop in (". ", " — ", ": "):
        head, sep, _ = flat.partition(stop)
        if sep and len(head) <= limit:
            return head
    return flat[:limit] + ("…" if len(flat) > limit else "")


def _mie_trap_banner(content: str, database: str) -> str:
    """Headline the silent-failure traps ABOVE the YAML body.

    The traps that have caused wrong answers were already documented, in the
    right file, and simply not read at the moment a predicate was typed. The
    body still holds the authoritative text — this is a scannable index that
    is impossible to skim past, not a replacement for it.
    """
    try:
        doc = yaml.safe_load(content)
        if not isinstance(doc, dict):
            return ""
        # graphs.co_hosted is {name: note} per MIE_v3_spec.md §2. The list branch is
        # NOT v2 back-compat (v2's schema_info.co_hosted_graphs is gone) — it tolerates
        # a hand-authored file that wrote the sequence shape, because dropping those
        # entries would silently omit exactly the warning this banner exists to raise.
        gco = (doc.get("graphs") or {}).get("co_hosted")
        if isinstance(gco, dict):
            co_hosted = [f"{k}: {v}" for k, v in gco.items()]
        elif isinstance(gco, list):
            co_hosted = list(gco)
        else:
            co_hosted = []
        # global_gotchas is an optional list of {id, say}.
        gg = doc.get("global_gotchas")
        items = (
            [
                str(g.get("say") if isinstance(g, dict) else g).strip()
                for g in gg
            ]
            if isinstance(gg, list)
            else []
        )
        items = [w for w in items if w]
    except Exception:
        # Never let a banner failure block the file the caller asked for.
        return ""

    if not items and not co_hosted:
        return ""

    lines = [
        f"# READ THIS BEFORE WRITING ANY SPARQL AGAINST `{database}`.",
        "# These are silent-failure traps: they return a wrong POSITIVE result or a",
        "# partial one, with no error. Full text is in the YAML body below.",
    ]
    if items:
        lines.append(f"# {len(items)} CRITICAL WARNING(S):")
        lines += [f"#   {i}. {_first_sentence(w)}" for i, w in enumerate(items, 1)]
    if co_hosted:
        lines.append(
            f"# {len(co_hosted)} CO-HOSTED GRAPH(S) — this endpoint's other graphs can "
            "re-declare"
        )
        lines.append(
            "#   your predicates and inflate/skew results unless you pin the graph:"
        )
        lines += [f"#   - {_first_sentence(str(g))}" for g in co_hosted]
    lines.append(
        "# For EVERY predicate you are about to use, check it against the above: is it "
        "supplied"
    )
    lines.append(
        "#   by a co-hosted graph rather than this database, and does a warning already "
        "name it?"
    )
    return "\n".join(lines) + "\n"


# --- Workflows (Agent Skills) --- #
#
# One registry (skills.py), three routes to the SAME in-memory bytes:
#   * the `get_workflow` tool — hosts whose models only call tools (Claude Desktop);
#   * `skill://<name>/...` resources — any host that reads resources;
#   * SEP-2640 `skills/list` / `skills/get` — ONLY for clients on the 2026-07-28
#     protocol (FastMCP binds the methods to MODERN_PROTOCOL_VERSIONS); a client on a
#     handshake protocol sees the resources and `skill://<name>/_manifest` only.
# The last two come from one SkillCatalogProvider built from the registry snapshot
# (to_fastmcp_skill), so the disk is read once and the routes cannot disagree.

from fastmcp.server.middleware import Middleware
from fastmcp.skills.extension import SkillsExtension
from fastmcp.skills.provider import SkillCatalogProvider

from . import skills as _skills

SKILLS_DIR = CWD.joinpath("skills", "public")
# Everything under public/: what the resource and SEP-2640 routes serve.
PUBLIC_SKILLS: dict[str, _skills.Skill] = _skills.load_registry(SKILLS_DIR)
# The Usage Guide is served through get_workflow under a reserved name (its core as
# the "SKILL.md", its on-demand sections as references/), but it is not a workflow and
# is deliberately absent from the registry and from the guide's Workflows list.
if GUIDE_SKILL_NAME in PUBLIC_SKILLS:
    raise _skills.SkillRegistryError(
        f"workflow name {GUIDE_SKILL_NAME!r} is reserved for the Usage Guide"
    )
# What get_workflow lists and serves, and what the Usage Guide's Workflows section
# names: every public skill except the entry skill (togomcp-start), which exists only
# to route a SEP-2640 host's skill list to TogoMCP_Usage_Guide.
WORKFLOWS: dict[str, _skills.Skill] = _skills.workflows_of(PUBLIC_SKILLS)

# Built from PUBLIC_SKILLS, not WORKFLOWS: the resource/SEP routes serve every public
# skill. URIs stay flat, `skill://<name>/...`, exactly as before the migration.
_skills_provider = SkillCatalogProvider(
    [_skills.to_fastmcp_skill(s) for s in PUBLIC_SKILLS.values()]
)
mcp.add_provider(_skills_provider)
# Explicit, so that discovery stays limited to this provider if another skill-bearing
# provider (or a mounted server with skills) is ever added. The provider also
# auto-registers an unscoped SkillsExtension; an explicit registration replaces it.
# Requires that the root server has no transforms (FastMCP 4.2 rejects them here).
mcp.add_extension(SkillsExtension(providers=[_skills_provider]))


class _NoExtensionsOnHandshake(Middleware):
    """Do not advertise protocol extensions to handshake (pre-2026-07-28) clients.

    `skills/list` and `skills/get` answer only on 2026-07-28, so telling a handshake
    client about them invites a call that must fail. mcp up to 2.3 dropped
    `capabilities.extensions` from the `initialize` result by itself; 2.4 sends it.
    `initialize` IS the handshake, so no version check is needed (newer clients use
    `server/discover`).
    """

    async def on_initialize(self, context, call_next):
        result = await call_next(context)
        if result is None or result.capabilities.extensions is None:
            return result
        capabilities = result.capabilities.model_copy(update={"extensions": None})
        return result.model_copy(update={"capabilities": capabilities})


mcp.add_middleware(_NoExtensionsOnHandshake())


def workflow_catalog_section() -> str:
    """The Usage Guide's Workflows section, generated from the registry so the guide
    can never list a workflow the server does not serve (or omit one it does)."""
    lines = ["## Workflows (fetch with get_workflow(name))", ""]
    lines += [f"- {s.name}: {s.catalog}" for s in WORKFLOWS.values()]
    lines += [
        "",
        "Use a workflow when the question, or a request about the results (saving them, "
        "reproducing them, writing them up), matches; single-fact lookups do not need one.",
    ]
    return "\n".join(lines)


def _workflow_names() -> str:
    return ", ".join(WORKFLOWS) or "(none)"


def _guide_reference_files() -> dict[str, Path]:
    """`references/<file>` → path, for the Usage Guide's on-demand sections. Listed
    from disk at call time, like the core's part files; symlinks are not served."""
    if not GUIDE_REFERENCES_DIR.is_dir():
        return {}
    return {
        f"references/{p.name}": p
        for p in sorted(GUIDE_REFERENCES_DIR.glob("*.md"))
        if p.is_file() and not p.is_symlink()
    }


def _guide_reference_listing() -> list[str]:
    files = _guide_reference_files()
    if not files:
        return []
    width = max(len(rel) for rel in files)
    lines = [
        f'Usage Guide reference files (fetch with get_workflow(name="{GUIDE_SKILL_NAME}", '
        "path=...); the guide's last section says when each is needed):"
    ]
    lines += [
        f"  {rel.ljust(width)}  ({_skills.format_size(p.stat().st_size)})"
        for rel, p in files.items()
    ]
    return lines


async def _get_usage_guide_file(path: str | None) -> str:
    if not path:
        return await assemble_usage_guide_core()
    files = _guide_reference_files()
    target = files.get(path.strip().removeprefix("./"))
    if target is None:
        return (
            f"Error: no file {path!r} in {GUIDE_SKILL_NAME!r}. Files: "
            f"{', '.join(files) or '(none)'}. Do not retry with the same value."
        )
    return target.read_text(encoding="utf-8")


def _workflow_listing() -> str:
    lines = [
        "TogoMCP workflows. Fetch one with get_workflow(name=...).",
        "",
    ]
    for s in WORKFLOWS.values():
        version = f" | version: {s.version}" if s.version else ""
        lines.append(
            f"- {s.name}: {s.catalog} [digest: {s.short_digest}{version} | "
            f"{_skills.format_size(s.total_size)}]"
        )
    guide = _guide_reference_listing()
    if guide:
        lines += ["", *guide]
    return "\n".join(lines)


def _workflow_header(s: _skills.Skill) -> str:
    version = f" | version: {s.version}" if s.version else ""
    others = [f for p, f in s.files.items() if p != _skills.MAIN_FILE]
    lines = [f"[workflow: {s.name}{version} | digest: {s.short_digest}]"]
    if others:
        width = max(len(f.path) for f in others)
        lines.append(f'Files (fetch with get_workflow(name="{s.name}", path=...)):')
        lines += [f"  {f.path.ljust(width)}  ({_skills.format_size(f.size)})" for f in others]
    lines.append(
        "This server copy is canonical. If a locally installed copy differs, prefer this one."
    )
    lines.append("---")
    return "\n".join(lines)


@mcp.tool(
    **read_only_tool("Get workflow or guide section"),
    name="get_workflow",
    description=(
        "Retrieve a TogoMCP workflow: a multi-step analysis protocol that drives the "
        "TogoMCP tools. Workflows also cover requests about results, not only analysis "
        'questions: name="query-provenance" records, re-runs and packages the exact '
        "queries behind a result, for saving, citing or reproducing it (e.g. for a "
        "paper). Call with no arguments to list available workflows. Call with "
        "`name` to get its SKILL.md. Relative links inside it (e.g. references/x.md) are "
        'fetched with get_workflow(name, path="references/x.md"). Read-only. RETURNS a '
        "text listing, or a short header (files + sizes, digest) followed by the raw "
        "SKILL.md, or the raw requested file. An unknown name or an invalid path returns "
        "a string beginning with 'Error:' (listing the valid names or files); retrying "
        "the same arguments will not change the result. Also serves the TogoMCP Usage "
        'Guide\'s on-demand reference files: get_workflow(name="usage-guide", '
        'path="references/<file>").'
    ),
)
async def get_workflow(
    name: Annotated[
        str | None,
        Field(description="Workflow name. Omit to list all workflows."),
    ] = None,
    path: Annotated[
        str | None,
        Field(
            description=(
                "File inside the workflow, relative to its root (e.g. "
                "`references/sparql-templates.md`). Requires `name`. Omit to get SKILL.md."
            )
        ),
    ] = None,
) -> str:
    # Errors are returned as 'Error:' strings, the get_MIE_file convention for this
    # module's local-file readers, so the model reads the diagnostic and recovers.
    if not name:
        if path:
            return (
                "Error: `path` requires `name`. Call get_workflow() to list workflows. "
                "Do not retry with the same arguments."
            )
        return _workflow_listing()
    if name == GUIDE_SKILL_NAME:
        return await _get_usage_guide_file(path)
    skill = WORKFLOWS.get(name)
    if skill is None:
        # Internal skills are not in the registry at all, so they land here too and
        # the message does not hint that they exist.
        return (
            f"Error: No workflow named {name!r}. Valid names: {_workflow_names()}. "
            "Do not retry with the same value."
        )
    if not path:
        return _workflow_header(skill) + "\n" + skill.main.content
    try:
        return _skills.resolve_path(skill, path).content
    except _skills.SkillRegistryError as exc:
        files = ", ".join(skill.files)
        return (
            f"Error: {exc}. Files in {skill.name!r}: {files}. "
            "Do not retry with the same value."
        )


# The USER-side entry to query-provenance. Neither the server instructions nor
# get_workflow's description reaches the model on Claude Desktop: its bridge drops
# server instructions and defers every tool, so before a call the model sees tool
# NAMES only (confirmed by asking the model, 2026-11-03). "Save the queries for a
# paper" then went to the host's own file tool. A prompt is chosen by the user from
# the client's prompt menu, so it does not depend on the model noticing anything —
# and chosen at the start, it gets the prospective mode, which is the better one.
# The text names every tool it needs, because a deferred tool is found by name.
@mcp.prompt(
    name="record_for_paper",
    title="Record this investigation for a paper",
    description=(
        "Start (or finish) an investigation whose results will go into a paper: the "
        "exact queries behind each finding are recorded, re-run to confirm, and "
        "packaged with a draft Methods paragraph."
    ),
)
def record_for_paper(question: str = "") -> str:
    ask = f"\n\nThe question:\n{question.strip()}" if question.strip() else ""
    return (
        "I will use the results of this investigation in a paper, so other people must "
        "be able to reproduce them.\n\n"
        'Before anything else, call get_workflow(name="query-provenance") and follow it. '
        "If no TogoMCP query has been run in this conversation yet, use its prospective "
        "mode: record each call in the query ledger as you make it. If queries were "
        "already run, use its retrospective mode for those, and record new calls as you "
        "go.\n\n"
        "Then work as usual: call TogoMCP_Usage_Guide before the first query, and "
        "get_MIE_file for each database before querying it. At the end, give me "
        "ledger.yaml, PROVENANCE.md and METHODS.md as the workflow describes."
        + ask
    )
