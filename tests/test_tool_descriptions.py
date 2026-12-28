"""Guard tests for the descriptions FastMCP actually exposes for every tool.

Two FastMCP quirks make it easy to ship a tool whose return/error contract
never reaches the calling LLM:

1. Only the docstring text BEFORE the first section header (``Args:`` etc.)
   becomes the exposed description; the ``Returns:``/``Raises:`` sections are
   dropped. Put the return/error contract in the body ABOVE ``Args:``.
2. A tool declared with ``@mcp.tool(description=...)`` ignores its docstring
   entirely — the decorator string IS the description. And an f-string is not a
   valid docstring at all (``__doc__`` is ``None``), so any dynamic content must
   live in the decorator/Field, never a "docstring".

These tests assemble the real server (root tools + mounted sub-servers) and
assert what FastMCP exposes, so a regression in either quirk fails loudly
instead of silently degrading the tool for agents.
"""

import asyncio

import pytest

from togo_mcp.main import mcp, setup

# Substrings that signal a tool tells the caller what it returns or how it
# fails. Deliberately permissive — the point is to catch an EMPTY or
# contentless description (e.g. an f-string mistaken for a docstring, or a
# return contract buried in a dropped ``Returns:`` section), not to police
# wording.
_RETURN_CUES = (
    "return", "->", "json", "csv", "yaml", "dict", "list", "array",
    "error", "result", "string", "pair", "map", "graph", "file", "id",
)


@pytest.fixture(scope="module")
def assembled_tools():
    """All tools on the fully-assembled server, including mounted sub-servers."""
    async def _collect():
        await setup()  # mounts togoid / ncbi / togovar
        return await mcp._list_tools()

    return asyncio.run(_collect())


def test_server_exposes_all_tools(assembled_tools) -> None:
    """The assembled server exposes the full tool catalog (sanity check that the
    fixture actually mounted the sub-servers)."""
    # Dropped from 32 to 29 when the discovery trio (find_databases /
    # list_databases / list_categories) was retired — the catalog moved into the
    # Usage Guide (DATABASE CATALOG section) as a static, generated resource.
    assert len(assembled_tools) >= 29


def test_every_tool_has_a_nonempty_description(assembled_tools) -> None:
    """No tool ships with a missing/stub description. Catches the f-string-as-
    docstring trap (which yields ``__doc__ is None`` → empty description) and a
    decorator with no ``description=`` and no docstring."""
    thin = [
        t.name for t in assembled_tools if not (t.description or "").strip()
        or len((t.description or "").strip()) < 20
    ]
    assert not thin, f"Tools with missing/stub descriptions: {thin}"


def test_every_tool_description_states_what_it_returns(assembled_tools) -> None:
    """Every exposed description carries a return/error cue. A tool whose return
    contract lives only in a dropped ``Returns:`` section (or a decorator string
    that omits it) fails here — promote the contract into the body above
    ``Args:`` (docstring tools) or into the ``description=`` string (decorator
    tools)."""
    missing = [
        t.name
        for t in assembled_tools
        if not any(cue in (t.description or "").lower() for cue in _RETURN_CUES)
    ]
    assert not missing, (
        "These tools' exposed descriptions state nothing about what they "
        f"return: {missing}. FastMCP drops the docstring `Returns:` section — "
        "move the return/error contract into the body above `Args:`, or into "
        "the decorator `description=` for decorator-driven tools."
    )


def test_run_sparql_mandates_the_mie_file_in_what_clients_receive(assembled_tools) -> None:
    """`run_sparql` must tell the agent its results depend on the MIE file — in the
    SERVED description, not the docstring.

    This is asserted on the assembled tool list rather than on `__doc__` for a
    reason: `run_sparql` carries an explicit `description=` on its decorator, and
    FastMCP uses that INSTEAD of the docstring. The instruction lived only in the
    docstring until 2026-08-26 ("Use `get_MIE_file()` to understand the RDF graph
    structure"), which meant no client ever received it — a silent, green-suite
    failure of exactly the kind CLAUDE.md's Deployment section describes. Check
    what the client gets, not what the source says.

    The wording is deliberately NOT asserted, only the two load-bearing facts:
    that the MIE file must be read first, and that skipping it yields a wrong
    answer rather than an error. An agent told to expect a failure will read a
    clean result as success, which is the precise mechanism these MIEs exist to
    prevent (measured inflation on unpinned queries: x2.84, x6.29, x45,848 — all
    returned in seconds, none of them an error).
    """
    tool = next(t for t in assembled_tools if t.name == "run_sparql")
    desc = (tool.description or "")

    assert "get_MIE_file" in desc, (
        "run_sparql's SERVED description must name get_MIE_file. If you put it in "
        "the docstring, clients never see it — the decorator's description= wins."
    )
    lowered = desc.lower()
    assert "depend on get_mie_file" in lowered, (
        "the description must say correct results DEPEND on the MIE file — stated as a "
        "fact (directory review rejects 'CALL ... FIRST' imperatives), but still stated"
    )
    assert lowered.index("depend on get_mie_file") < 200, (
        "the MIE dependency must lead the description, ahead of the endpoint list — "
        "buried after it, the rule went unread (21% MIE reads without the guide)"
    )
    assert "wrong answer" in lowered, (
        "the description must say skipping the MIE yields a WRONG ANSWER, not a "
        "failure — an agent watching for an error will trust a clean wrong result"
    )


def test_usage_guide_description_endpoint_counts_match_the_registry(assembled_tools) -> None:
    """The guide tool's description quotes how many databases each shared endpoint hosts.

    It is hand-written prose over a registry that grows: it said "primary: 18" for a
    release after `jogo` and `tismed` made it 20. Every client reads this description
    on every session, so a wrong figure here outlives the catalog that corrects it.
    """
    import csv
    import re
    from collections import Counter
    from pathlib import Path

    registry = Path(__file__).resolve().parents[1] / "togo_mcp/data/resources/endpoints.csv"
    with registry.open(encoding="utf-8") as fh:
        hosted = Counter(row["endpoint_name"] for row in csv.DictReader(fh))

    tool = next(t for t in assembled_tools if t.name == "TogoMCP_Usage_Guide")
    quoted = re.search(r"host MANY databases \(([^)]*)\)", tool.description or "", re.S)
    assert quoted, "the description no longer quotes per-endpoint database counts"
    counts = {name: int(n) for name, n in re.findall(r"(\w+):\s*(\d+)", quoted.group(1))}
    assert counts, "no `endpoint: N` pairs found in the quoted list"
    assert counts == {name: hosted[name] for name in counts}


def test_every_parameter_has_a_served_description(assembled_tools) -> None:
    """Every parameter of every tool ships a description the CLIENT can read.

    Checked at the top level of each property, which is where clients look. Two
    ways a description silently fails to arrive, both of which really happened
    and were fixed on 2026-08-26:

    1. It was written in the docstring under an INDENTED sub-heading (PDBj's
       "Structured filters for db=..." group) or as a COMBINED entry ("start,
       stop:"). FastMCP's ``Args:`` parser maps neither onto a parameter, so
       seven PDB filters and four TogoVar filters shipped blank.
    2. It was written as ``Annotated[T, Field(description=...)] | None``, which
       buries it inside ``anyOf[0]`` instead of the property. Write
       ``Annotated[T | None, Field(...)]`` — the union goes INSIDE.

    A ``Field(description=...)`` always beats the docstring, so it is the robust
    place to put anything that must reach an agent.
    """
    blank = [
        f"{tool.name}.{pname}"
        for tool in assembled_tools
        for pname, prop in (
            (getattr(tool, "parameters", None) or {}).get("properties", {}) or {}
        ).items()
        if not (prop.get("description") or "").strip()
    ]
    assert not blank, (
        f"{len(blank)} parameter(s) ship with no description a client can read: {blank}. "
        "Put it in Field(description=...); if the type is Optional, write "
        "Annotated[T | None, Field(...)] so it lands on the property, not in anyOf[0]."
    )


def test_no_parameter_is_documented_twice(assembled_tools) -> None:
    """One source per parameter: a ``Field(description=...)`` OR a docstring ``Args:``
    line, never both.

    A ``Field`` always wins, so an ``Args:`` line for the same parameter is dead text —
    and dead text drifts, because nothing that reads it can tell it is wrong. When this
    was first measured (2026-08-26) the corpus was already 92% single-source, but **7 of
    the 11 duplicated parameters had diverged**: ``run_sparql.sparql_query``'s dead
    ``Args:`` line still described it as just "the SPARQL query to execute", omitting the
    entire graph-pinning warning the served ``Field`` carries, and
    ``run_sparql.endpoint_url``'s omitted the priority rule. A maintainer reading the
    docstring would have been misinformed by the half nobody ships.

    Detection is by provenance, not by guessing: if the served description text is NOT
    found in the docstring, it came from a ``Field`` — and any ``Args:`` entry for that
    same parameter is therefore dead.
    """
    import inspect
    import re

    dupes = []
    for tool in assembled_tools:
        fn = getattr(tool, "fn", None)
        if fn is None:
            continue
        doc = inspect.getdoc(fn) or ""
        flat = re.sub(r"\s+", " ", doc)
        props = (getattr(tool, "parameters", None) or {}).get("properties", {}) or {}
        for pname, prop in props.items():
            served = re.sub(r"\s+", " ", prop.get("description") or "").strip()
            if not served or served in flat:
                continue  # docstring-sourced: its Args: line is the live one
            if re.search(rf"^\s{{4,8}}{re.escape(pname)}\s*\(", doc, re.M):
                dupes.append(f"{tool.name}.{pname}")

    assert not dupes, (
        f"{len(dupes)} parameter(s) documented in BOTH a Field and a docstring Args: "
        f"line, where only the Field is served: {dupes}. Delete the Args: entry — the "
        "Field is right there in the signature for anyone reading the source."
    )


class TestReadOnlyAnnotations:
    """Every TogoMCP tool is a query/search/ID conversion — nothing writes. That
    has to be stated in the protocol, not just in prose: MCP's default for an
    unannotated tool is the UNSAFE one. OpenAI's ChatGPT developer-mode docs say
    "tools without this hint are treated as write actions", so an unannotated
    read-only server draws a confirmation prompt on every call and can be refused
    outright by a plan that only permits read/search connectors."""

    def test_every_tool_declares_read_only(self) -> None:
        tools = asyncio.run(self._tools())
        missing = [
            t.name
            for t in tools
            if getattr(getattr(t, "annotations", None), "read_only_hint", None) is not True
        ]
        assert not missing, (
            f"tools missing readOnlyHint=True: {missing}. Add "
            "`**read_only_tool(\"<title>\")` to the @mcp.tool decorator — without it "
            "clients treat the tool as a writer."
        )

    def test_every_tool_declares_open_world(self) -> None:
        """Each tool reaches an external endpoint (RDF Portal, NCBI, TogoID, …),
        not a closed local dataset."""
        tools = asyncio.run(self._tools())
        missing = [
            t.name
            for t in tools
            if getattr(getattr(t, "annotations", None), "open_world_hint", None) is not True
        ]
        assert not missing, f"tools missing openWorldHint=True: {missing}"

    def test_every_tool_declares_non_destructive(self) -> None:
        """OpenAI plugin review requires an explicit false for read-only tools."""
        tools = asyncio.run(self._tools())
        wrong = [
            t.name
            for t in tools
            if getattr(getattr(t, "annotations", None), "destructive_hint", None) is not False
        ]
        assert not wrong, f"tools missing destructiveHint=False: {wrong}"

    def test_idempotent_hint_stays_unset(self) -> None:
        tools = asyncio.run(self._tools())
        wrong = [
            t.name
            for t in tools
            if getattr(getattr(t, "annotations", None), "idempotent_hint", None) is not None
        ]
        assert not wrong, f"tools with an unexpected idempotentHint: {wrong}"

    def test_every_tool_has_a_human_title_in_both_places(self) -> None:
        """Connectors Directory review requires a human-readable title on every
        tool. Without one FastMCP derives it from the function name ("Get Mie
        File"), so the check is that `Tool.title` and `annotations.title` are both
        set, equal, and NOT that derived form — which is what all 33 tools shipped
        with through 2.26."""
        tools = asyncio.run(self._tools())
        bad = []
        for t in tools:
            ann_title = getattr(getattr(t, "annotations", None), "title", None)
            derived = t.name.replace("_", " ").title()
            if not t.title or t.title != ann_title or t.title == derived:
                bad.append(f"{t.name} (title={t.title!r}, annotations.title={ann_title!r})")
        assert not bad, (
            f"tools without a human title in both Tool.title and annotations.title: {bad}. "
            "Use `**read_only_tool(\"<title>\")` on the @mcp.tool decorator."
        )

    def test_titles_are_unique(self) -> None:
        # By name: each _tools() call re-runs setup(), which re-mounts the
        # sub-servers, so the same tool can be listed more than once.
        titles = list({t.name: t.title for t in asyncio.run(self._tools())}.values())
        assert len(titles) == len(set(titles)), sorted(x for x in titles if titles.count(x) > 1)

    @staticmethod
    async def _tools():
        await setup()
        return await mcp.list_tools()


def test_run_sparql_names_every_endpoint_it_can_send_a_query_to(assembled_tools) -> None:
    """Directory review asks a query-building tool to name the API it targets, and
    "RDF Portal" alone is not true: some registered databases run their own
    endpoints. Every registered endpoint URL off rdfportal.org must appear in the
    served description, and RDF Portal itself must be named with its URL."""
    import httpx

    from togo_mcp.server import SPARQL_ENDPOINT

    desc = next(t for t in assembled_tools if t.name == "run_sparql").description or ""
    assert "https://rdfportal.org/" in desc
    external = {
        info["url"] for info in SPARQL_ENDPOINT.values()
        if httpx.URL(info["url"]).host != "rdfportal.org"
    }
    assert external, "registry has no external endpoint — this test's premise changed"
    missing = sorted(u for u in external if u not in desc)
    assert not missing, f"run_sparql's description omits external endpoints: {missing}"


# Directory review rejects tool descriptions that steer the model rather than
# describe the tool ("CALL THIS TOOL FIRST every turn" read as prompt injection).
# State what a tool returns and what it depends on; leave the procedure to the
# Usage Guide. Lower-case usage notes ("check for 'error' before reading") are fine.
_DIRECTIVE_PATTERNS = (
    r"\bCALL\b[^.]*\bFIRST\b", r"\bALWAYS\b", r"\bMANDATORY\b", r"\bMUST\b",
    r"\bDO NOT\b", r"\bNEVER\b", r"\bCHECK FOR\b", r"\bREAD THEM\b", r"every turn",
    r"must not be reported",
    # 2.29.0 shipped "...call it with name=\"query-provenance\" BEFORE writing anything
    # out" in get_workflow's description: an order routing user requests to the tool,
    # which none of the patterns above caught.
    r"\bBEFORE\b", r"\bcall it with\b",
)
# Longest served description allowed, counting only the written text. run_sparql
# embeds three lists generated from endpoints.csv (the `database` keys, the
# endpoint_name keys and the external endpoints with their URLs); they grow by
# design with every database and are excluded before measuring, so the ceiling
# guards the prose rather than the registry. The rest were trimmed to fit in 2.27.
_MAX_DESCRIPTION_CHARS = 2800


def _written_text(description: str) -> str:
    from togo_mcp.server import (
        ENDPOINT_NAMES,
        EXTERNAL_ENDPOINT_LIST,
        SPARQL_ENDPOINT_KEYS,
    )

    for generated in (
        ", ".join(SPARQL_ENDPOINT_KEYS),
        ", ".join(ENDPOINT_NAMES),
        EXTERNAL_ENDPOINT_LIST,
    ):
        description = description.replace(generated, "")
    return description


def test_no_tool_description_issues_directives(assembled_tools) -> None:
    import re as _re

    hits = {
        t.name: found
        for t in assembled_tools
        if (found := [p for p in _DIRECTIVE_PATTERNS if _re.search(p, t.description or "")])
    }
    assert not hits, (
        f"directive wording in tool descriptions: {hits}. Rewrite it as what the tool "
        "returns or depends on (see the run_sparql description)."
    )


def test_tool_descriptions_stay_under_the_length_ceiling(assembled_tools) -> None:
    long = {
        t.name: n
        for t in assembled_tools
        if (n := len(_written_text(t.description or ""))) > _MAX_DESCRIPTION_CHARS
    }
    assert not long, (
        f"descriptions over {_MAX_DESCRIPTION_CHARS} characters: {long}. Move history "
        "and implementation notes into code comments."
    )


def test_run_sparql_database_parameter_states_the_mie_dependency(assembled_tools) -> None:
    # The field the agent fills in first carries the rule, as `sparql_query` carries
    # the pin rule. get_MIE_file shares the base text and must NOT get the prefix
    # (it would tell the MIE tool that its results depend on itself).
    import re as _re

    by = {t.name: t for t in assembled_tools}
    run = by["run_sparql"].parameters["properties"]["database"]["description"]
    mie = by["get_MIE_file"].parameters["properties"]["database"]["description"]
    assert run.startswith("Results depend on this database's MIE file (get_MIE_file"), run[:80]
    assert "get_MIE_file" not in mie, mie[:80]
    assert not [p for p in _DIRECTIVE_PATTERNS if _re.search(p, run)], "directive wording"


def test_length_ceiling_strips_the_generated_registry_lists(assembled_tools) -> None:
    """Guard the exclusion itself: if a list stops matching the served text (say,
    a separator changes), nothing is stripped and the ceiling silently goes back
    to counting the registry. Each list must actually be present in run_sparql."""
    from togo_mcp.server import ENDPOINT_NAMES, EXTERNAL_ENDPOINT_LIST, SPARQL_ENDPOINT_KEYS

    desc = next(t.description for t in assembled_tools if t.name == "run_sparql")
    for generated in (", ".join(SPARQL_ENDPOINT_KEYS), ", ".join(ENDPOINT_NAMES), EXTERNAL_ENDPOINT_LIST):
        assert generated and generated in desc
    assert len(_written_text(desc)) < len(desc) - 500


# RDF Portal `database=` names that are NOT TogoID dataset keys, and the TogoID
# keys an agent must use instead. gpt-oss-120b on the trial chat passed
# `pubchem`/`chembl` straight from get_MIE_file to togoid_getRelation (2026-11-29,
# 2026-12-08) and ended the conversation on the error, so the mapping has to be
# in the tool description itself, not only in the Usage Guide it skipped.
_RDF_TO_TOGOID_KEYS = {
    "pubchem": ("pubchem_compound", "pubchem_substance"),
    "chembl": ("chembl_compound", "chembl_target"),
    "reactome": ("reactome_pathway", "reactome_reaction"),
    "ensembl": ("ensembl_gene", "ensembl_protein", "ensembl_transcript"),
    "oma": ("oma_protein", "oma_group"),
    "mbgd": ("mbgd_gene", "mbgd_organism"),
    "glycosmos": ("glytoucan",),
    "brenda": ("ec",),
    "ddbj": ("insdc", "insdc_cds"),
    "ontology": ("uberon", "cl", "hp_phenotype", "efo_disease"),
}


@pytest.mark.parametrize(
    "tool_name", ["togoid_getRelation", "togoid_convertId", "togoid_countId"]
)
def test_togoid_key_tools_name_the_database_key_mismatch(assembled_tools, tool_name):
    tool = next(t for t in assembled_tools if t.name == tool_name)
    desc = tool.description or ""
    missing = [
        key for keys in _RDF_TO_TOGOID_KEYS.values() for key in keys if key not in desc
    ]
    assert "NOT THE run_sparql" in desc and not missing, (
        f"{tool_name} description must spell out the database=/TogoID key "
        f"mismatch; missing: {missing}"
    )


def test_togoid_convert_says_only_the_first_relation_is_used(assembled_tools):
    # `chembl_target,uniprot` returns nothing for families and complexes, silently.
    tool = next(t for t in assembled_tools if t.name == "togoid_convertId")
    desc = " ".join((tool.description or "").split())
    assert "ONLY THE FIRST IS USED" in desc
    assert "single-protein targets only" in desc


def test_togoid_alias_hints_cover_every_mismatched_database_name():
    from togo_mcp.togoid import _DATASET_ALIAS_HINTS

    for db, keys in _RDF_TO_TOGOID_KEYS.items():
        assert set(keys) <= set(_DATASET_ALIAS_HINTS.get(db, ())), db
