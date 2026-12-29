import asyncio
import atexit
import difflib
import json
import re
from urllib.parse import quote

import httpx

from .server import *


def _ids_to_tokens(ids: str | list[str]) -> list[str]:
    """Normalize an `ids` argument (list or separated string) to a token list."""
    if isinstance(ids, str):
        return [s.strip() for s in re.split(r"[,\s]+", ids) if s.strip()]
    return [str(i).strip() for i in ids if str(i).strip()]


def _ids_to_csv(ids: str | list[str]) -> str:
    """Normalize an `ids` argument (list or separated string) to a CSV string."""
    return ",".join(_ids_to_tokens(ids))

_client = httpx.AsyncClient(base_url="https://api.togoid.dbcls.jp")


def _close_client():
    """Close the shared httpx client on interpreter shutdown."""
    import asyncio

    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_client.aclose())
    except RuntimeError:
        # No running loop: the interpreter is shutting down and the loop that
        # OWNS these sockets is already closed. Opening a fresh one to close
        # them reaches into the dead loop and raises "Event loop is closed",
        # which atexit prints as a 38-line traceback after a clean exit. The OS
        # reclaims the sockets either way, so leave them.
        pass


atexit.register(_close_client)

togoid_mcp = FastMCP("TogoID API server")


# ============================================================================
# DATASET-CONFIG HELPERS
#
# TogoID publishes each dataset's ID pattern with .NET/JavaScript-style named
# groups — `(?<id>...)`. Python's `re` rejects that syntax outright
# (`error: unknown extension ?<i`), and all 119 datasets are affected, so the
# `regex` field is unusable from Python as served. Worse, a consumer who wraps
# the compile in a bare try/except silently turns "this ID matches nothing"
# into a wrong answer (dbcls/togomcp#213).
#
# We keep `regex` byte-identical to upstream and ADD a `regex_python` twin plus
# a `regex_flavor` label, so a caller knows which dialect it holds instead of
# having to discover the incompatibility at runtime.
# ============================================================================

# Only rewrites a group OPENER: the lookahead requires a name character, which
# is what keeps lookbehind (`(?<=`, `(?<!`) intact. No TogoID pattern uses
# lookbehind today, but the guard costs nothing and the corpus is not ours.
_NAMED_GROUP_OPEN_RE = re.compile(r"\(\?<(?=[A-Za-z_])")

# Dataset keys an LLM reaches for that TogoID does not define. Values are the
# real keys, most likely first. difflib alone is not enough here: the observed
# failure `ncbi_protein` is lexically closest to `ensembl_protein`, and no
# edit-distance metric can know that a GenBank protein accession is filed
# under `insdc_cds`.
_DATASET_ALIAS_HINTS: dict[str, tuple[str, ...]] = {
    "ncbi_protein": ("insdc_cds", "refseq_protein"),
    "ncbiprotein": ("insdc_cds", "refseq_protein"),
    "genbank": ("insdc_cds", "insdc"),
    "genbank_protein": ("insdc_cds",),
    "ena": ("insdc", "insdc_cds"),
    "ddbj": ("insdc", "insdc_cds"),
    "embl": ("insdc", "insdc_cds"),
    "ncbi_nucleotide": ("insdc", "refseq_rna", "refseq_genomic"),
    "nucleotide": ("insdc", "refseq_rna", "refseq_genomic"),
    "protein": ("uniprot", "insdc_cds", "refseq_protein"),
    "refseq": ("refseq_protein", "refseq_rna", "refseq_genomic"),
    "ncbi_gene": ("ncbigene",),
    "entrez_gene": ("ncbigene",),
    "entrez": ("ncbigene",),
    "gene": ("ncbigene", "hgnc", "ensembl_gene"),
    "gene_symbol": ("hgnc_symbol",),
    "symbol": ("hgnc_symbol",),
    "uniprotkb": ("uniprot",),
    "swissprot": ("uniprot",),
    "trembl": ("uniprot",),
    "kegg": (),  # KEGG is genuinely absent from TogoID — say so, suggest nothing
    "chembl": ("chembl_compound", "chembl_target"),
    "pubchem": ("pubchem_compound", "pubchem_substance"),
    "cid": ("pubchem_compound",),
    "reactome": ("reactome_pathway", "reactome_reaction"),
    "ncbi_taxonomy": ("taxonomy",),
    "taxid": ("taxonomy",),
    "rsid": ("dbsnp",),
    "rs": ("dbsnp",),
    "omim": ("omim_gene", "omim_phenotype"),
    "hpo": ("hp_phenotype", "hp_inheritance"),
    "pdb_id": ("pdb",),
    "pdbj": ("pdb",),
    "sra": ("sra_run", "sra_experiment", "sra_sample", "sra_project"),
    "mgi": ("mgi_gene", "mgi_allele", "mgi_genotype"),
    "ensembl": ("ensembl_gene", "ensembl_transcript", "ensembl_protein"),
    "oma": ("oma_protein", "oma_group"),
    "mbgd": ("mbgd_gene", "mbgd_organism"),
    # `database=` names whose main identifier TogoID files under another key
    "glycosmos": ("glytoucan",),
    "brenda": ("ec",),
    # `ontology` spans many vocabularies; suggestions are capped at 4, so this is a
    # selection of those with a TogoID key and no `database=` of their own.
    "ontology": ("uberon", "cl", "hp_phenotype", "efo_disease"),
}


def _to_python_regex(pattern: str) -> str:
    """Rewrite `(?<name>...)` named groups to Python's `(?P<name>...)`."""
    return _NAMED_GROUP_OPEN_RE.sub("(?P<", pattern)


def _augment_dataset(config: dict) -> dict:
    """Return `config` with a Python-compilable twin of its `regex` field.

    `regex` is left exactly as TogoID served it; `regex_python` and
    `regex_flavor` are added beside it.
    """
    if not isinstance(config, dict) or "regex" not in config:
        return config
    pattern = config["regex"]
    if not isinstance(pattern, str):
        return config
    augmented = dict(config)
    # If TogoID starts publishing its own `regex_flavor` — which is what we asked
    # for in togoid/togoid-config#396 — believe it rather than asserting
    # "ecmascript" over the top. Should they ever switch the published form to
    # `(?P<...)` and label it "python", overwriting that would make us the
    # source of a false claim about someone else's data. The rewrite below is a
    # no-op on an already-Python pattern, so `regex_python` stays correct either
    # way.
    augmented.setdefault("regex_flavor", "ecmascript")
    augmented["regex_python"] = _to_python_regex(pattern)
    return augmented


def _orient_relations(payload, *, registered: bool = False):
    """Label a relation payload with the direction TogoID registered it in.

    When `registered` is False the payload came from the SWAPPED pair, so its
    `forward`/`reverse` labels are back-to-front relative to what the caller
    asked; swap them so both fields always read in the caller's orientation.
    """
    if not isinstance(payload, list):
        return payload
    direction = "source-target" if registered else "target-source"
    oriented = []
    for relation in payload:
        if not isinstance(relation, dict):
            oriented.append(relation)
            continue
        entry = dict(relation)
        if not registered and ("forward" in entry or "reverse" in entry):
            entry["forward"], entry["reverse"] = (
                entry.get("reverse"),
                entry.get("forward"),
            )
        entry["registered_direction"] = direction
        oriented.append(entry)
    return oriented


_dataset_config_cache: dict | None = None


async def _dataset_config(*, refresh: bool = False) -> dict:
    """Fetch (and memoise) TogoID's full dataset config.

    Used to validate dataset keys BEFORE spending a request on a route that
    cannot exist. A fetch failure returns `{}`, which disables validation
    rather than blocking the call the caller actually asked for.

    `refresh=True` discards the memo. The cache has no TTL, and this server
    runs for weeks — so a dataset TogoID registers after startup would be
    rejected as nonexistent until a redeploy. Rather than expire the cache on a
    timer, `_validate_dataset_keys` re-fetches once on the error path only: a
    key we are about to reject is exactly the case where staleness matters, and
    nothing else pays for it.
    """
    global _dataset_config_cache, _collision_cache, _shape_cache
    if refresh:
        _dataset_config_cache = None
        _collision_cache = None
        _shape_cache = None
    if _dataset_config_cache is not None:
        return _dataset_config_cache
    try:
        response = await _client.get("/config/dataset")
        response.raise_for_status()
        payload = response.json()
    except Exception:
        return {}
    if not isinstance(payload, dict):
        return {}
    _dataset_config_cache = payload
    return payload


def _suggest_datasets(unknown: str, known: list[str]) -> list[str]:
    """Best guesses at what `unknown` was meant to be, curated hints first."""
    hinted = _DATASET_ALIAS_HINTS.get(unknown.strip().lower(), ())
    suggestions = [k for k in hinted if k in known]
    for candidate in difflib.get_close_matches(unknown, known, n=3, cutoff=0.6):
        if candidate not in suggestions:
            suggestions.append(candidate)
    return suggestions[:4]


async def _validate_dataset_keys(keys: list[str], *, context: str) -> None:
    """Raise a deterministic ValueError if any key is not a TogoID dataset.

    Without this the caller gets TogoID's `no route: ncbi_protein <> uniprot`,
    which is true but does not say that `ncbi_protein` is the part that does
    not exist, nor what to use instead.
    """
    config = await _dataset_config()
    if not config:
        return
    unknown = [k for k in keys if k and k not in config]
    if unknown:
        # Before rejecting, make sure we are not judging against a config
        # memoised before TogoID registered the key.
        config = await _dataset_config(refresh=True) or config
        unknown = [k for k in keys if k and k not in config]
    if not unknown:
        return
    known = sorted(config)
    parts = []
    for key in unknown:
        suggestions = _suggest_datasets(key, known)
        if suggestions:
            parts.append(f"{key!r} (did you mean: {', '.join(suggestions)}?)")
        else:
            parts.append(f"{key!r} (no close match — TogoID may not carry it)")
    raise ValueError(
        f"{context}: not a TogoID dataset key: {'; '.join(parts)}. "
        "Do not retry the same key. Call getAllDataset() for the full list of "
        "119 keys, or identifyId() to resolve a bare accession to its dataset."
    )


# ============================================================================
# ROUTE SUGGESTIONS
#
# TogoID's `/route/{src}/{dst}?max_hops=N` enumerates the dataset paths
# `/convert` can walk (upstream pointed us at it in togoid/togoid-config#396,
# rather than making `/config/relation` bidirectional). We only consult it when
# a direct pair is missing, to turn "no route" into "these routes work".
#
# Two properties of the live endpoint shape the helper below (probed
# 2026-09-16): the path ORDER changes from call to call, so we sort; and an
# unknown dataset key yielded a silent `[]` (a 400 since 2026-10-21), so
# callers validate keys first.
# ============================================================================

# Categories whose IDs name one molecular entity. A hop through any OTHER
# category — Organism, Function, Pathway, Literature, Phenotype, Domain, ... —
# links every member of a group: `ncbigene,taxonomy,uniprot` maps a gene to
# every protein of its species. `/route` offers such paths alongside the real
# bridges (it proposes exactly that one for ncbigene→uniprot), so we rank them
# last and name the grouping hop.
_NO_ROUTE_RE = re.compile(r"^no route: (\S+) <> (\S+)$")
_ENTITY_CATEGORIES = frozenset({"Gene", "Protein", "Transcript", "Compound", "Lipid"})
_ROUTE_SUGGESTION_HOPS = 2
_ROUTE_SUGGESTION_LIMIT = 5


async def _suggest_routes(source: str, target: str) -> list[dict]:
    """Shortest TogoID routes from `source` to `target`, best-first.

    Each entry is `{"route": "a,b,c", "via_grouping": [...]}`. Any failure
    returns `[]` — this only ever enriches an error that is raised anyway.
    """
    try:
        response = await _client.get(
            f"/route/{source}/{target}",
            params={"max_hops": _ROUTE_SUGGESTION_HOPS},
        )
        response.raise_for_status()
        paths = response.json()
    except Exception:
        return []
    if not isinstance(paths, list):
        return []
    config = await _dataset_config()

    def _grouping(path: list[str]) -> list[str]:
        return [
            hop for hop in path[1:-1]
            if config.get(hop, {}).get("category") not in _ENTITY_CATEGORIES
        ]

    routes = [
        [str(hop) for hop in path]
        for path in paths
        if isinstance(path, list) and len(path) >= 2
    ]
    routes.sort(key=lambda path: (len(path), len(_grouping(path)), path))
    return [
        {"route": ",".join(path), "via_grouping": _grouping(path)}
        for path in routes[:_ROUTE_SUGGESTION_LIMIT]
    ]


def _format_route_suggestions(routes: list[dict]) -> str:
    """Render `_suggest_routes` output as one hint sentence."""
    if not routes:
        return (
            f"TogoID has no route within {_ROUTE_SUGGESTION_HOPS} hops either — "
            "these datasets are not convertible via TogoID."
        )
    rendered = []
    for entry in routes:
        text = f"'{entry['route']}'"
        if entry["via_grouping"]:
            text += (
                f" (via {', '.join(entry['via_grouping'])}: links a whole group, "
                "not equivalent IDs — check with countId)"
            )
        rendered.append(text)
    return (
        "Multi-hop routes TogoID can walk — pass one to convertId as route=: "
        + "; ".join(rendered)
        + "."
    )


# ============================================================================
# DISCOVERY TOOLS — Use these EARLY in multi-database workflows
# ============================================================================


@togoid_mcp.tool(**read_only_tool("List all ID conversion routes (TogoID)"))
async def getAllRelation() -> dict:
    """Discover all available ID conversion routes between databases.

    A planning tool for questions that involve 2+ databases on DIFFERENT SPARQL
    endpoints, where IDs have to be mapped between them.

    Returns a map of all source→target database pairs that TogoID can convert,
    so a cross-database route can be checked before writing SPARQL joins or
    looking IDs up by hand.

    Common conversion routes include:
        - ncbigene ↔ uniprot (Gene IDs to/from protein accessions)
        - uniprot ↔ pdb (Protein accessions to/from 3D structure IDs)
        - ncbigene ↔ ensembl_gene (NCBI Gene to/from Ensembl gene IDs)
        - chembl_target ↔ uniprot (Drug targets to/from protein accessions)
        - ncbigene ↔ hgnc (Gene IDs to/from HGNC symbols)
        - pubchem_compound ↔ chembl_compound (Compound IDs across databases)

    When to use:
        - Question references 2+ databases on different SPARQL endpoints
        - You need to bridge identifiers (e.g., "find UniProt proteins for
          these NCBI Gene IDs")
        - Before writing complex multi-step SPARQL to join databases manually

    When NOT to use:
        - Both databases share a SPARQL endpoint (use a single SPARQL query)
        - You only need data from one database
        - NCBI esearch can already cross-reference what you need

    Returns:
        Dictionary mapping database pairs to their relationship metadata.
        Each entry shows source, target, and the nature of the link.
    """
    response = await _client.get("/config/relation")
    raise_for_status_with_body(response, context="TogoID getAllRelation")
    return response.json()


@togoid_mcp.tool(**read_only_tool("Check an ID conversion route (TogoID)"))
async def getRelation(source: str, target: str) -> str:
    """Check if a specific ID conversion route exists and get its details.

    Use this to verify that a particular source→target conversion is available
    before calling convertId. Also reveals the nature of the relationship
    (e.g., "encoded by", "has structure", "is target of").

    This is a single-hop, pairwise check: pass `source` and `target` as two
    separate args (unlike convertId, which takes one comma-joined `route`).

    RETURNS a JSON string of a bare array of relationship objects, each with
    `forward` (label from source to target), `reverse` (label from target to
    source), and `description` (explanation of the link). An empty array means
    no direct route exists. Several objects mean several relations; convertId and
    countId use only the first.

    DIRECTION IS NOT A CONSTRAINT ON TRAVERSAL. TogoID registers each pair in
    one direction only (274 of 308 pairs have no reverse entry), but convertId
    and countId traverse a pair BOTH ways. So this tool falls back to the
    swapped pair when the requested orientation is unregistered: the labels are
    swapped into YOUR orientation and the object carries
    `"registered_direction": "target-source"` to say so. A non-empty result
    means the conversion works in the direction you asked for.

    NO DIRECT PAIR is an error, not an empty array. The error names an unknown
    dataset key if there is one; otherwise it lists up to 5 multi-hop routes
    (at most 2 hops) that convertId can walk, e.g. `chebi,hmdb,pdb_ccd`. A route
    through a grouping dataset (taxonomy, go, a pathway) is flagged: it links
    every member of the group, not equivalent IDs.

    TogoID KEYS ARE NOT THE run_sparql/get_MIE_file `database` NAMES. Ten
    differ, and passing the database name fails: pubchem → `pubchem_compound`
    (CID) / `pubchem_substance` / `pubchem_pathway`; chembl → `chembl_compound`
    (molecule) / `chembl_target`; reactome → `reactome_pathway` /
    `reactome_reaction`; ensembl → `ensembl_gene` / `ensembl_protein` /
    `ensembl_transcript`; oma → `oma_protein` / `oma_group`; mbgd → `mbgd_gene`
    / `mbgd_organism`; glycosmos → `glytoucan`; brenda → `ec`; ddbj → `insdc` /
    `insdc_cds`; ontology → the vocabulary's own key (`uberon`, `cl`,
    `hp_phenotype`, `efo_disease`). chebi, uniprot, pdb, mesh, ncbigene, hgnc,
    go and others are the same in both; some databases have no TogoID key.

    Args:
        source: Source TogoID dataset key (e.g., 'uniprot', 'ncbigene',
            'chembl_target', 'pubchem_compound')
        target: Target TogoID dataset key (e.g., 'pdb', 'ensembl_gene', 'hgnc',
            'chembl_compound')

    Returns:
        JSON string: a bare array of relationship objects with:
        - forward: relationship label from source to target
        - reverse: relationship label from target to source
        - description: explanation of the link
        - registered_direction: "source-target" if TogoID registers the pair in
          the orientation you asked for, "target-source" if it registers only
          the reverse (the conversion still works either way)

    Example:
        >>> getRelation('ncbigene', 'uniprot')
        # Shows: ncbigene → uniprot via "encoded by" relationship

        >>> getRelation('uniprot', 'pdb')
        # Shows: uniprot → pdb via "has structure" relationship

        >>> getRelation('insdc_cds', 'uniprot')
        # TogoID registers only uniprot-insdc_cds; the route is still returned,
        # oriented insdc_cds → uniprot, with registered_direction target-source
    """
    response = await _client.get(f"/config/relation/{source}-{target}")
    if response.status_code == 404:
        # TogoID's relation config is authored one directory per DIRECTED pair,
        # so a perfectly traversable route 404s here whenever the pair happens
        # to be registered the other way round. /count/ and /convert accept
        # both orientations, which made this tool the only surface that denied
        # a route the rest of the API happily walks (dbcls/togomcp#213).
        reverse = await _client.get(f"/config/relation/{target}-{source}")
        if reverse.status_code == 200:
            return json.dumps(_orient_relations(reverse.json()))
        # A 404 here conflates "no such dataset" with "no such pair"; name the
        # bad key if there is one, before suggesting routes /route would
        # silently return nothing for.
        await _validate_dataset_keys([source, target], context="TogoID getRelation")
        routes = _format_route_suggestions(await _suggest_routes(source, target))
    else:
        routes = ""
    raise_for_status_with_body(
        response,
        context="TogoID getRelation",
        client_error_hint=(
            "Neither orientation of this pair is registered, so no DIRECT route "
            f"exists. {routes}"
        ).strip(),
    )
    return json.dumps(_orient_relations(response.json(), registered=True))


@togoid_mcp.tool(**read_only_tool("List ID datasets (TogoID)"))
async def getAllDataset() -> dict:
    """List all databases registered in TogoID with their ID formats.

    Returns configuration for every dataset TogoID knows about, including:
    - label: Human-readable database name
    - regex: Pattern for validating IDs, AS SERVED BY TogoID
    - regex_flavor: dialect of `regex` — currently always "ecmascript"
    - regex_python: the same pattern rewritten for Python's `re` (ADDED HERE)
    - prefix: URI prefix for linked data
    - examples: Sample IDs you can use to test conversions

    ⚠️ `regex` IS NOT PYTHON-COMPATIBLE. TogoID publishes .NET/JavaScript named
    groups — `(?<id>...)` — which `re.compile` rejects outright for all 119
    datasets. **Use `regex_python`**, which this tool adds beside the original.
    Never wrap the compile of `regex` in a bare try/except: that converts
    "cannot compile" into "matches nothing", i.e. a silently wrong answer.

    Useful for:
        - Discovering which databases are available for ID conversion
        - Checking the expected ID format (e.g., UniProt accession vs entry name)
        - Finding example IDs to test with countId before bulk conversion

    To go the other way — bare accession → dataset key — use identifyId().

    Returns:
        Dictionary mapping dataset keys (e.g., 'uniprot', 'ncbigene', 'pdb')
        to their configuration objects.
    """
    response = await _client.get("/config/dataset")
    raise_for_status_with_body(response, context="TogoID getAllDataset")
    payload = response.json()
    if not isinstance(payload, dict):
        return payload
    return {key: _augment_dataset(cfg) for key, cfg in payload.items()}


@togoid_mcp.tool(**read_only_tool("Get ID dataset details (TogoID)"))
async def getDataset(dataset: str) -> dict:
    """Get configuration for a specific database in TogoID.

    Retrieves detailed metadata about a single dataset, including its ID format,
    URI prefix, example IDs, and available annotations.

    RETURNS a dict with `label` (human-readable name), `regex` (the ID-validation
    pattern exactly as TogoID serves it), `regex_flavor` ("ecmascript"),
    `regex_python` (the same pattern rewritten for Python's `re` — ADDED HERE),
    `prefix` (URI prefixes for linking), `examples` (sample IDs — test with
    countId before bulk conversion), and `annotations` (available annotation
    types).

    ⚠️ `regex` uses .NET/JavaScript named groups `(?<id>...)`, which Python's
    `re.compile` rejects. **Use `regex_python`.** A bare try/except around the
    compile silently degrades to "matches nothing" — a wrong answer, not an error.

    Args:
        dataset: Dataset key (e.g., 'uniprot', 'ncbigene', 'pdb', 'chembl_target',
                 'ensembl_gene', 'hgnc', 'pubchem_compound')

    Returns:
        Dictionary with:
        - label: Human-readable name
        - regex: ID validation pattern as served (ECMAScript named groups)
        - regex_flavor: "ecmascript"
        - regex_python: the same pattern, compilable by Python's `re`
        - prefix: URI prefixes for linking
        - examples: Sample IDs (use with countId to test before bulk conversion)
        - annotations: Available annotation types for this dataset
    """
    response = await _client.get(f"/config/dataset/{dataset}")
    raise_for_status_with_body(
        response,
        context="TogoID getDataset",
        client_error_hint=(
            "Verify the dataset name. Use getAllDataset() to list valid datasets."
        ),
    )
    return _augment_dataset(response.json())


_collision_cache: dict[str, int] | None = None


def _collision_scores(config: dict) -> dict[str, int]:
    """How many OTHER datasets' example IDs each dataset's pattern also matches.

    A data-derived specificity measure, and a far better one than anything
    syntactic: nearly every TogoID pattern contains a `+` or `*` somewhere (the
    optional `(?:\\.\\d+)?` version suffix alone), so counting quantifiers ranks
    everything as loose. Every dataset publishes ~10 real `examples`, giving
    1,840 probe IDs; running all 119 patterns over all of them takes ~0.03s and
    is memoised for the process.

    The result separates the genuinely specific from the catch-all: as of
    2026-09-01, `uniprot` collides with 10, `insdc_cds` with 73, and
    `hgnc_symbol` with 1,474. Bare-numeric datasets (ncbigene, pubmed, chebi,
    ...) all score 170 because they genuinely cannot be told apart by shape —
    the tie is the honest answer, not a ranking failure.

    Scores are derived from whatever the live config says, so they move when
    TogoID revises a pattern; treat any figure here as illustrative. The
    `hgnc_symbol` number is a case in point. It was 1,474 because upstream had
    authored the pattern as `^(?<id>[A-Z0-9_(?:orf)\\-]+\\@?)$`, where the
    `(?:orf)` was meant as an alternation but sat INSIDE the character class,
    making `(`, `?`, `:`, `o`, `r`, `f`, `)` literal members — so it matched
    almost any token, `CHEBI:15377` included. We reported that
    (togoid/togoid-config#396) and it is fixed in the config repo as of
    2026-09-01, not yet on api.togoid.dbcls.jp. When the fix lands the score
    drops to ~1,115 and the spurious CURIE matches disappear: still a catch-all
    for bare uppercase alphanumeric tokens, so this measure keeps earning its
    place. Nothing here needs changing when that happens — the numbers are read,
    not written.
    """
    global _collision_cache
    if _collision_cache is not None:
        return _collision_cache

    probes: list[tuple[str, str]] = []
    for key, cfg in config.items():
        for group in cfg.get("examples") or []:
            for example in group if isinstance(group, list) else [group]:
                probes.append((key, str(example)))

    scores: dict[str, int] = {}
    for key, cfg in config.items():
        pattern = cfg.get("regex")
        if not isinstance(pattern, str):
            continue
        try:
            matcher = re.compile(_to_python_regex(pattern))
        except re.error:
            continue
        scores[key] = sum(
            1 for owner, probe in probes if owner != key and matcher.fullmatch(probe)
        )
    _collision_cache = scores
    return scores


_shape_cache: dict[str, set[str]] | None = None


def _shape_signature(identifier: str) -> str:
    """Collapse an ID to its character-class shape: `AEK21611` -> `L3D5`.

    Letters become `L`, digits `D`, everything else stays literal (so
    `NP_009225` -> `L2_1D6`), then runs are counted.
    """
    classified = "".join(
        "L" if c.isalpha() else ("D" if c.isdigit() else c) for c in identifier
    )
    runs: list[list] = []
    for char in classified:
        if runs and runs[-1][0] == char:
            runs[-1][1] += 1
        else:
            runs.append([char, 1])
    return "".join(f"{char}{count}" for char, count in runs)


def _example_shapes(config: dict) -> dict[str, set[str]]:
    """The set of shapes each dataset's own published example IDs take."""
    global _shape_cache
    if _shape_cache is not None:
        return _shape_cache
    shapes: dict[str, set[str]] = {}
    for key, cfg in config.items():
        seen = set()
        for group in cfg.get("examples") or []:
            for example in group if isinstance(group, list) else [group]:
                seen.add(_shape_signature(str(example)))
        shapes[key] = seen
    _shape_cache = shapes
    return shapes


# `/lookup/id/{id}` lists the relation tables an ID actually occurs in —
# evidence the pattern match cannot give, since `672` is well-formed for a dozen
# datasets but only present in some. Upstream built it for us
# (togoid/togoid-config#396) and reworked it on 2026-10-21; live probes since:
#
# - Each entry is `{"dataset", "table"}`: the dataset names the side of the
#   table that holds the ID (it was a bare table name before, which could not
#   say which side, so `P04637` in uniprot-insdc_cds half-attested insdc_cds).
# - It resolves prefixes itself and wants the ID as written: `GO:0005515`,
#   `hgnc:11998` and `insdc.cds:AEK21611.1` all hit, while the bare `0005515`
#   is now `[]` — so send the token, not the captured local ID. (A full IRI
#   404s, but no dataset pattern matches one, so it never gets this far.)
# - It is fast now (0.2–0.6 s, `672` included; it took 14 s in 2026-09). The
#   timeout stays generous because one slow answer should read "unknown".
_LOOKUP_TIMEOUT = 45.0
_LOOKUP_MAX_IDS = 10
_LOOKUP_CONCURRENCY = 4
_ATTESTED_RANK = {"yes": 0, "unknown": 1, "no": 2}


async def _lookup_tables(lookup_id: str) -> list[tuple[str, str]] | None:
    """`(dataset, table)` pairs holding `lookup_id`, or None if TogoID timed out."""
    try:
        response = await _client.get(
            f"/lookup/id/{quote(lookup_id, safe='')}", timeout=_LOOKUP_TIMEOUT
        )
    except httpx.TimeoutException:
        return None
    if response.status_code == 404:
        # "not found" — what an unresolvable form (an IRI) gets, where a
        # well-formed absent ID gets `[]`. Either way no table holds it.
        return []
    raise_for_status_with_body(response, context="TogoID identifyId (verify)")
    payload = response.json()
    if not isinstance(payload, list):
        return None
    return [
        (entry["dataset"], entry["table"])
        for entry in payload
        if isinstance(entry, dict)
        and isinstance(entry.get("dataset"), str)
        and isinstance(entry.get("table"), str)
    ]


@togoid_mcp.tool(**read_only_tool("Identify ID type (TogoID)"))
async def identifyId(
    ids: str | list[str],
    category: str | None = None,
    verify: bool = False,
) -> str:
    """Resolve a bare accession to the TogoID dataset key(s) it could belong to.

    The inverse of getDataset: given an identifier like `AEK21611` or `P38398`,
    it returns the `route` key convertId expects. Plausible-sounding keys such as
    `ncbi_protein`, `entrez_gene` and `uniprotkb` are not TogoID datasets, and
    any call using one fails.

    RETURNS a JSON string of a bare array, one object per input ID, each with
    `id` and `candidates` (possibly empty). Each candidate carries `dataset`
    (the key to put in a route), `label`, `category`, `shape_matches_examples`,
    and `pattern_collisions`.

    Candidates are ordered best-first on two pieces of evidence:

    - `shape_matches_examples` — whether the ID's character-class shape
      (`AEK21611` → `L3D5`) is one the dataset's own example IDs take. This is
      the main per-ID signal: `insdc_cds`'s examples are all `L3D5`, `insdc`'s
      `L1D5`/`L2D6`, so a protein accession sorts above the gene-level dataset.
    - `pattern_collisions` — how many other datasets' example IDs this
      dataset's pattern also matches, used to break ties. Low means a
      distinctive format (`uniprot`: ~10), high a catch-all (`hgnc_symbol`:
      over a thousand).

    The order is evidence, not an answer: it puts the right dataset first for
    about 82% of TogoID's published example IDs, and the rest cannot be told
    apart by shape — a bare `672` is a well-formed ncbigene, pubmed, chebi and
    homologene ID. `category=`, `verify=True`, or knowing where the ID came from
    settles it. An empty `candidates` list means no registered dataset's pattern
    matches, so TogoID cannot convert that ID.

    VERIFY (`verify=True`) asks TogoID which of its conversion tables actually
    contain the ID. Each candidate then also carries:

    - `attested` — "yes": TogoID holds the ID as this dataset in at least one
      table. "no": it holds it under no table for this dataset, so TogoID
      cannot convert it from this dataset. "unknown": TogoID did not answer in
      time (see `verify_note`).
    - `pairs_with` — datasets this ID shares a direct table with on this
      dataset's side (null when unknown); for a "yes" candidate these are
      single-hop convertId targets.

    Candidates then sort yes, unknown, no. Verification rules out datasets
    better than it picks one (a short number like `672` is present in a dozen),
    and costs one lookup per ID, so it is off by default and limited to 10 IDs
    per call. Pass the ID as written (`GO:0005515`, not `0005515`): TogoID
    resolves the prefix, and a bare ontology number is found nowhere.

    A CURIE disambiguates far better than a bare accession:
    `insdc.cds:AEK21611` rather than `AEK21611`. A full IRI matches no
    dataset's pattern; pass its accession or CURIE instead.

    Args:
        ids: Identifiers to resolve. A list of strings, or a comma/whitespace
            separated string (e.g. "AEK21611,P38398").
        category: Optional filter on the dataset's category, matched
            case-insensitively — e.g. 'Gene', 'Protein', 'Compound',
            'Transcript', 'Variant', 'Pathway', 'Phenotype'. Use it to break
            ties when you know what kind of thing the ID names.
        verify: Check each candidate against TogoID's conversion tables and
            add `attested`/`pairs_with` (default False; at most 10 IDs).

    Example:
        >>> identifyId("AEK21611")
        # insdc_cds first (shape L3D5 matches its examples), then insdc,
        # then hgnc_symbol
        >>> identifyId("672")
        # a true tie by shape: several bare-numeric datasets
        >>> identifyId("672", verify=True)
        # chebi, meddra, pubchem_substance, ... drop to attested="no"
    """
    tokens = _ids_to_tokens(ids)
    if not tokens:
        raise ValueError("TogoID identifyId: no identifiers supplied.")

    config = await _dataset_config()
    if not config:
        raise ValueError(
            "TogoID identifyId: could not fetch the dataset config from "
            "api.togoid.dbcls.jp. Retry, or call getAllDataset() directly."
        )

    wanted = category.strip().lower() if category else None
    if wanted and not any(
        str(cfg.get("category", "")).lower() == wanted for cfg in config.values()
    ):
        known = sorted({str(c.get("category")) for c in config.values() if c.get("category")})
        raise ValueError(
            f"TogoID identifyId: unknown category {category!r}. "
            f"Valid categories: {', '.join(known)}."
        )

    if verify and len(tokens) > _LOOKUP_MAX_IDS:
        raise ValueError(
            f"TogoID identifyId: verify=True accepts at most {_LOOKUP_MAX_IDS} "
            f"IDs per call, got {len(tokens)}. Each ID costs a lookup that can "
            "take over 10 s. Split the list, or verify only the ambiguous IDs."
        )

    collisions = _collision_scores(config)
    shapes = _example_shapes(config)
    compiled: list[tuple[str, re.Pattern, dict]] = []
    for key, cfg in config.items():
        pattern = cfg.get("regex")
        if not isinstance(pattern, str):
            continue
        if wanted and str(cfg.get("category", "")).lower() != wanted:
            continue
        try:
            matcher = re.compile(_to_python_regex(pattern))
        except re.error:
            # A pattern we cannot compile even after rewriting is upstream's to
            # fix; skip it rather than failing every lookup.
            continue
        compiled.append((key, matcher, {
            "dataset": key,
            "label": cfg.get("label"),
            "category": cfg.get("category"),
            "pattern_collisions": collisions.get(key, 0),
        }))

    def _matches(token: str) -> list[dict]:
        # Ranking is PER TOKEN: `pattern_collisions` is a property of the
        # pattern alone and cannot know anything about the ID in hand, which is
        # how the gene-level `insdc` (63) came to outrank `insdc_cds` (73) for a
        # protein accession. Whether the token's shape appears among a dataset's
        # OWN examples is a per-ID signal, and a strong one: as first sort key
        # it lifts leave-one-out top-1 accuracy over the 1,840 published example
        # IDs from 73.3% to 82.1%. It only ever re-orders — no candidate that
        # matched is dropped — so a shape absent from a dataset's ~10 examples
        # costs a rank, never a result.
        signature = _shape_signature(token)
        matched = []
        for key, matcher, meta in compiled:
            if not matcher.fullmatch(token):
                continue
            shape_match = signature in shapes.get(key, ())
            matched.append(dict(meta, shape_matches_examples=shape_match))
        return matched

    rows = [(token, _matches(token)) for token in tokens]

    tables: dict[str, list[tuple[str, str]] | None] = {}
    if verify:
        keys = sorted({token for token, matched in rows if matched})
        semaphore = asyncio.Semaphore(_LOOKUP_CONCURRENCY)

        async def _bounded(key: str) -> list[tuple[str, str]] | None:
            async with semaphore:
                return await _lookup_tables(key)

        results = await asyncio.gather(*(_bounded(key) for key in keys))
        tables = dict(zip(keys, results))

    def _verified(candidate: dict, key: str) -> dict:
        found = tables.get(key)
        if found is None:
            return dict(candidate, attested="unknown", pairs_with=None)
        partners = set()
        for dataset, table in found:
            if dataset != candidate["dataset"]:
                continue
            left, _, right = table.partition("-")
            partners.add(right if left == dataset else left)
        return dict(
            candidate,
            attested="yes" if partners else "no",
            pairs_with=sorted(partners),
        )

    output = []
    for token, matched in rows:
        candidates = [
            _verified(candidate, token) if verify else candidate
            for candidate in matched
        ]
        candidates.sort(key=lambda c: (
            _ATTESTED_RANK[c["attested"]] if verify else 0,
            0 if c["shape_matches_examples"] else 1,
            c["pattern_collisions"],
            c["dataset"],
        ))
        row = {"id": token, "candidates": candidates}
        if verify and matched and tables.get(token) is None:
            row["verify_note"] = (
                f"TogoID's /lookup/id did not answer within {_LOOKUP_TIMEOUT:.0f} s "
                "for this ID; `attested` is \"unknown\", not \"no\"."
            )
        output.append(row)
    return json.dumps(output)


@togoid_mcp.tool(**read_only_tool("Get dataset descriptions (TogoID)"))
async def getDescription() -> dict:
    """Get human-readable descriptions for all databases in TogoID
    (https://togoid.dbcls.jp/, DBCLS's ID-conversion service; API at
    https://api.togoid.dbcls.jp/config/descriptions).

    RETURNS a dict keyed by TogoID dataset key (the names convertId's `route`
    uses). Each value has `name`, `description_en`, `description_ja`,
    `organization_en` and `organization_ja`; about a third of the keys map to an
    empty dict (no description recorded). Use it to see what a dataset key stands
    for when planning cross-database conversions; for prefixes and example IDs use
    getDataset instead. Raises on an HTTP error.

    Returns:
        Dictionary keyed by dataset name with description metadata.
    """
    response = await _client.get("/config/descriptions")
    raise_for_status_with_body(response, context="TogoID getDescription")
    return response.json()


# ============================================================================
# CONVERSION TOOLS — Use these AFTER planning with discovery tools above
# ============================================================================


@togoid_mcp.tool(**read_only_tool("Convert IDs (TogoID)"))
async def convertId(
    ids: str | list[str],
    route: str,
    limit: int = 10000,
    offset: int = 0,
) -> str:
    """Convert identifiers from one database to another.

    Maps IDs between biological databases — e.g., NCBI Gene IDs to UniProt
    accessions, or UniProt accessions to PDB structure IDs.

    RETURNS a JSON string of a bare array of [source_id, target_id] pairs,
    e.g. '[["672", "P38398"], ["675", "O15129"]]'. An empty array means none
    of the input IDs converted along the route. Ontology-style datasets (go,
    mondo, doid, hp_*, orphanet_*, mgi_*, uberon, …) come back as CURIEs on
    both sides (`GO:0005515`), even for bare input; SPARQL needs the IRI form
    (`obo:GO_0005515`).

    A PAIR CAN CARRY SEVERAL RELATIONS, AND ONLY THE FIRST IS USED; the others
    (listed by getRelation) are dropped without an error. `chembl_target,uniprot`
    covers single-protein targets only: families and complexes come back empty, so
    use ChEMBL SPARQL (chembl MIE). Also affected: chembl_compound–chembl_target,
    nando–mondo, glytoucan–uniprot, cellosaurus–uberon.

    getRelation() reports whether a single pair exists (and, when it does not,
    lists multi-hop routes); countId() reports how many IDs would convert.

    An unknown route key is an error with suggestions. NCBI/GenBank/ENA/DDBJ
    **protein** accessions (e.g. AEK21611) are `insdc_cds`, not `ncbi_protein`;
    NCBI Gene IDs are `ncbigene`; UniProt is `uniprot`. identifyId() maps a bare
    accession to candidate dataset keys.

    TogoID KEYS ARE NOT THE run_sparql/get_MIE_file `database` NAMES. Ten
    differ, and passing the database name fails: pubchem → `pubchem_compound`
    (CID) / `pubchem_substance` / `pubchem_pathway`; chembl → `chembl_compound`
    (molecule) / `chembl_target`; reactome → `reactome_pathway` /
    `reactome_reaction`; ensembl → `ensembl_gene` / `ensembl_protein` /
    `ensembl_transcript`; oma → `oma_protein` / `oma_group`; mbgd → `mbgd_gene`
    / `mbgd_organism`; glycosmos → `glytoucan`; brenda → `ec`; ddbj → `insdc` /
    `insdc_cds`; ontology → the vocabulary's own key (`uberon`, `cl`,
    `hp_phenotype`, `efo_disease`). chebi, uniprot, pdb, mesh, ncbigene, hgnc,
    go and others are the same in both; some databases have no TogoID key.

    Args:
        ids: Source IDs. Accepts either a list of strings
            (e.g., ["672", "675", "7157"]) or a comma-separated string
            ("672,675,7157").
            Examples: "672,675,7157" (NCBI Gene IDs), "P38398,P04637" (UniProt)
        route: Comma-separated pair of dataset keys: 'source,target'. NOTE: this
            is a single joined string, NOT separate `source`/`target` args (as in
            countId/getRelation) — because a route may be multi-hop (3+ datasets).
            Examples:
                - 'ncbigene,uniprot' (Gene → Protein)
                - 'uniprot,pdb' (Protein → 3D Structure)
                - 'ncbigene,ensembl_gene' (NCBI Gene → Ensembl Gene)
                - 'chembl_target,uniprot' (Single-protein Drug Target → Protein)
                - 'uniprot,chembl_target' (Protein → Drug Target)
                - 'ncbigene,hgnc' (Gene → HGNC symbol)
                - 'chebi,pubchem_compound' (ChEBI → PubChem CID)
                - 'pubchem_compound,chembl_compound' (CID → ChEMBL molecule)
            Multi-hop routes are also supported:
                - 'ncbigene,uniprot,pdb' (Gene → Protein → Structure)
        limit: Maximum number of results (default 10000)
        offset: Pagination offset for large result sets

    Returns:
        JSON string: a bare array of [source_id, target_id] pairs.
        Example: '[["672", "P38398"], ["675", "O15129"]]'

    Common use cases:
        - Bridging databases on different SPARQL endpoints
        - Mapping gene IDs to protein accessions for UniProt SPARQL queries
        - Finding PDB structures for a set of proteins
        - Identifying ChEMBL drug targets for a list of genes
    """
    route_keys = [k.strip() for k in route.split(",") if k.strip()]
    if len(route_keys) < 2:
        raise ValueError(
            f"TogoID convertId: route must name at least two datasets "
            f"('source,target'), got {route!r}."
        )
    await _validate_dataset_keys(route_keys, context="TogoID convertId")

    params = {
        "ids": _ids_to_csv(ids),
        "route": ",".join(route_keys),
        "report": "pair",
        "format": "json",
        "limit": limit,
        "offset": offset,
        "noheader": "0",
    }

    response = await _client.get("/convert", params=params)
    routes = ""
    if response.status_code == 400:
        # `{"message": "no route: uniprot <> pdb_ccd"}` names the failing HOP,
        # which for a multi-hop route is not the caller's source/target.
        try:
            message = str(response.json().get("message", ""))
        except (ValueError, AttributeError):
            message = ""
        broken = _NO_ROUTE_RE.match(message.strip())
        if broken:
            routes = _format_route_suggestions(
                await _suggest_routes(broken.group(1), broken.group(2))
            )
    raise_for_status_with_body(
        response,
        context="TogoID convertId",
        client_error_hint=(
            routes
            or "Verify the route exists (getRelation checks a pair) and that "
            "the IDs match the source dataset's expected format (getDataset shows "
            "the format pattern)."
        ),
    )
    # `results` is absent (not []) when nothing converts — coalesce so the
    # return stays a bare array, never null.
    return json.dumps(response.json().get("results") or [])


@togoid_mcp.tool(**read_only_tool("Count convertible IDs (TogoID)"))
async def countId(source: str, target: str, ids: str | list[str]) -> dict:
    """Check how many of your IDs can be converted before doing bulk conversion.

    A lightweight pre-check: tells you how many source IDs have mappings in the
    target database WITHOUT actually returning the mapped IDs. Use this to:
        - Verify your IDs are in the correct format
        - Estimate result size before a large convertId call
        - Check if a conversion route works for your specific IDs

    This is a single-hop, pairwise check: pass `source` and `target` as two
    separate args (unlike convertId, which takes one comma-joined `route`).

    TogoID KEYS ARE NOT THE run_sparql/get_MIE_file `database` NAMES. Ten
    differ, and passing the database name fails: pubchem → `pubchem_compound`
    (CID) / `pubchem_substance` / `pubchem_pathway`; chembl → `chembl_compound`
    (molecule) / `chembl_target`; reactome → `reactome_pathway` /
    `reactome_reaction`; ensembl → `ensembl_gene` / `ensembl_protein` /
    `ensembl_transcript`; oma → `oma_protein` / `oma_group`; mbgd → `mbgd_gene`
    / `mbgd_organism`; glycosmos → `glytoucan`; brenda → `ec`; ddbj → `insdc` /
    `insdc_cds`; ontology → the vocabulary's own key (`uberon`, `cl`,
    `hp_phenotype`, `efo_disease`). chebi, uniprot, pdb, mesh, ncbigene, hgnc,
    go and others are the same in both; some databases have no TogoID key.

    Args:
        source: Source TogoID dataset key (e.g., 'ncbigene', 'uniprot',
            'pubchem_compound')
        target: Target TogoID dataset key (e.g., 'uniprot', 'pdb',
            'chembl_compound')
        ids: Source IDs to check. Accepts either a list of strings or a
            comma-separated string (e.g., ["672", "675"] or "672,675").

    Returns:
        Dictionary with:
        - source count: number of input IDs recognized
        - target count: number of target IDs found

    Example:
        >>> countId('ncbigene', 'uniprot', '672,675,7157')
        # Returns: {"source": 3, "target": 5}
        # (3 genes map to 5 UniProt entries — some genes have multiple proteins)
    """
    await _validate_dataset_keys([source, target], context="TogoID countId")
    response = await _client.get(
        f"/count/{source}-{target}", params={"ids": _ids_to_csv(ids)}
    )
    routes = ""
    if response.status_code == 400:
        # `/count` answers an unregistered pair with `{"message": "no table"}`.
        # It is single-hop only, so point at the multi-hop routes convertId can
        # walk instead.
        routes = _format_route_suggestions(await _suggest_routes(source, target))
    raise_for_status_with_body(
        response,
        context="TogoID countId",
        client_error_hint=(
            f"countId is single-hop and this pair has no direct table. {routes}"
            if routes
            else "Verify the route exists (getRelation) and IDs match the source "
            "dataset's format (getDataset)."
        ),
    )
    return response.json()
