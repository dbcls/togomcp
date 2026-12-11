import asyncio
import contextlib
import csv
import hashlib
import ipaddress
import json
import logging
import os
import re
import secrets
import time
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from fastmcp import FastMCP
from fastmcp.server.dependencies import get_http_request
from mcp_types.version import MODERN_PROTOCOL_VERSIONS
import httpx
from starlette.requests import Request
from starlette.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    StreamingResponse,
)

from togo_mcp import registry as _registry_mod

# Set up logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# Per-call SPARQL extras: execute_sparql writes a dict here; the middleware reads
# it in its finally block and merges it into the JSONL line. Set to None when no
# SPARQL call is in flight.
_sparql_extra_var: ContextVar[dict[str, Any] | None] = ContextVar(
    "togomcp_sparql_extra", default=None
)


# The MIE files are used to define the shape expressions for SPARQL queries.
_PACKAGE_DATA_DIR = Path(__file__).parent.joinpath("data")
CWD = Path(os.getenv("TOGOMCP_DIR", str(_PACKAGE_DATA_DIR)))
# TOGOMCP_MIE_DIR lets a caller point get_MIE_file at an alternative MIE corpus
# (e.g. a section-stripped variant for the ablation harness) without touching
# TOGOMCP_DIR. Unset → the bundled data/mie directory, so default behavior is
# unchanged.
MIE_DIR = os.getenv("TOGOMCP_MIE_DIR", str(CWD.joinpath("mie")))
# Directory of usage-guide part files, split by change-cadence and assembled
# (sorted top-level *.md, joined by the section separator) at serve time into the
# CORE guide. Its `references/` subdirectory holds the on-demand sections, served
# through get_workflow(name="usage-guide", path="references/<file>"); `local_only/`
# holds parts gated on tools that are not on every transport. The "_v7" in
# the dir name is what _detect_usage_guide_version() reads — bumping the guide
# means renaming this directory, not editing a version string.
TOGOMCP_USAGE_GUIDE = str(CWD.joinpath("resources", "usage_guide_v7"))
ENDPOINTS_CSV = str(CWD.joinpath("resources", "endpoints.csv"))
INDEX_HTML = str(CWD.joinpath("docs", "togomcp-intro.html"))
TUTORIAL_DIR = CWD.joinpath("docs", "tutorial")

# Shared httpx client for SPARQL queries.
#
# 90s, not 60s: RDF Portal endpoints charge a large COLD-CACHE penalty on the
# first touch of an entity's index pages. Measured on the SIB endpoint
# 2026-07-30 across five never-queried UniProt accessions, a MINIMAL
# single-protein lookup (one IRI, LIMIT 5) took 53.9-62.1s cold and 0.2s warm.
# A 60s ceiling sat INSIDE that band, so whether a perfectly good query
# succeeded was a coin flip — two such lookups timed out in production
# 2026-07-27. 90s clears the observed cold maximum with headroom while still
# cutting off genuinely runaway queries.
#
# Raising it does NOT make retries free: an ABORTED query does not warm the
# cache (verified — abort at 20s, retry still 55.3s), so only a query allowed
# to COMPLETE pays the cost once for everyone after it. That is the whole point
# of the higher ceiling.
# The 90s ceiling assumes the CLIENT is willing to wait 90s. An MCP connector
# usually is not: measured 2026-08-12 against production during a total RDF
# Portal outage, TCP+TLS to the endpoint completed in 25ms and then not one byte
# arrived, so every query burned the full 90s and the caller's connector gave up
# first — the user saw "no response", never the diagnostic below. Hence the
# liveness watchdog further down: a DEAD endpoint must fail fast (~13s), while a
# slow-but-alive one keeps the whole 90s.
_SPARQL_TIMEOUT_SECONDS = 90.0

# Connecting is not querying. 15s is ~600x the observed healthy connect time and
# still far inside any connector's patience, so a connect that misses it means
# the host is unreachable — a fact worth reporting as itself rather than as a
# generic timeout.
_SPARQL_CONNECT_TIMEOUT_SECONDS = 15.0

# How long a caller may wait for a free connection from the pool. Kept SHORT and
# separate from the read budget on purpose: waiting here is our own saturation,
# not the endpoint's fault, and it must never masquerade as "your query is slow".
_SPARQL_POOL_TIMEOUT_SECONDS = 5.0

# httpx's default Limits(max_connections=100) is GLOBAL, not per-host. Measured:
# 110 queries parked on one dead endpoint occupied all 100 slots, and a query to
# a DIFFERENT, healthy endpoint could then not get a connection at all. Making
# the ceiling explicit does not by itself prevent that — the short pool timeout
# above and the circuit breaker below do — but it documents the shared resource
# the two of them protect.
_SPARQL_MAX_CONNECTIONS = 100

_sparql_client = httpx.AsyncClient(
    timeout=httpx.Timeout(
        _SPARQL_TIMEOUT_SECONDS,
        connect=_SPARQL_CONNECT_TIMEOUT_SECONDS,
        pool=_SPARQL_POOL_TIMEOUT_SECONDS,
    ),
    limits=httpx.Limits(
        max_connections=_SPARQL_MAX_CONNECTIONS,
        max_keepalive_connections=20,
    ),
)

# --- Endpoint liveness ------------------------------------------------------
#
# A SPARQL read timeout has three possible causes, and until 2026-08-12 the error
# message offered only two (heavy query / cold cache). The third — the endpoint
# is simply not answering anything — is invisible at the socket layer: the
# connection opens, the TLS handshake completes, and then nothing. Only a
# *read-level* probe can tell it apart, so that is what this does: when a query
# is still running after _PROBE_AFTER_SECONDS, send `ASK {}` (a query with no
# work to do) and see whether the endpoint answers at all.
#
# Cost on the fast path is zero: a query that finishes inside the delay never
# triggers a probe.
_PROBE_AFTER_SECONDS = 8.0
_PROBE_TIMEOUT_SECONDS = 5.0

# The probe MUST NOT share _sparql_client. During the outage this exists for,
# that pool is exactly what fills up, so a probe sent through it would queue
# behind the very failures it is meant to diagnose — and a probe that fails
# because it never got a connection cannot distinguish "endpoint is down" from
# "our pool is full". Its own small pool keeps the answer meaningful.
_probe_client = httpx.AsyncClient(
    timeout=_PROBE_TIMEOUT_SECONDS,
    limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
)

# Circuit breaker. Once an endpoint has been observed unresponsive, further
# queries to it are refused instantly for this long instead of parking another
# connection on it for 90s. This is what keeps one dead endpoint from eating the
# shared pool and starving the healthy ones.
_ENDPOINT_DOWN_TTL_SECONDS = 60.0
_endpoint_down_until: dict[str, float] = {}

# Statuses a reverse proxy emits when it cannot get an answer from the backend.
# Virtuoso itself never returns these, so they mean "infrastructure", not "your
# query" — see the gateway branch in execute_sparql.
_GATEWAY_STATUS = frozenset({502, 503, 504})


class _EndpointUnresponsive(Exception):
    """The endpoint failed a liveness probe: it is not answering anything."""


def _mark_endpoint_down(url: str) -> None:
    _endpoint_down_until[url] = time.monotonic() + _ENDPOINT_DOWN_TTL_SECONDS


def _clear_endpoint_down(url: str) -> None:
    _endpoint_down_until.pop(url, None)


def _endpoint_down_remaining(url: str) -> float | None:
    """Seconds left on the breaker for ``url``, or None if it is closed."""
    deadline = _endpoint_down_until.get(url)
    if deadline is None:
        return None
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        _endpoint_down_until.pop(url, None)
        return None
    return remaining


async def _probe_endpoint(url: str) -> bool:
    """True if ``url`` answers a trivial ASK within the probe budget.

    ANY HTTP response counts as alive, including 4xx/5xx: the question is
    whether the server is answering at all, not whether it liked the query.
    """
    try:
        await _probe_client.post(
            url, data={"query": "ASK {}"}, headers={"Accept": "text/csv"}
        )
    except httpx.HTTPError:
        return False
    return True


async def _post_with_liveness_watchdog(
    url: str, sparql_query: str, extra: dict[str, Any]
) -> httpx.Response:
    """POST the query, aborting early if the endpoint turns out to be dead.

    Records the probe verdict in ``extra["liveness_probe"]`` so the log — and the
    timeout message — can say whether the endpoint was confirmed up.
    """
    main = asyncio.ensure_future(
        _sparql_client.post(url, data={"query": sparql_query}, headers={"Accept": "text/csv"})
    )
    done, _pending = await asyncio.wait({main}, timeout=_PROBE_AFTER_SECONDS)
    if done:
        return main.result()  # re-raises the original httpx error, if any

    if await _probe_endpoint(url):
        # Endpoint confirmed answering. Give the query its full budget — this is
        # the cold-cache case the 90s ceiling exists for.
        extra["liveness_probe"] = "passed"
        return await main
    extra["liveness_probe"] = "failed"
    main.cancel()
    with contextlib.suppress(BaseException):
        await main
    raise _EndpointUnresponsive(url)


def _endpoint_down_message(url: str, *, cached_for: float | None = None) -> str:
    """Caller-facing text for cause 3: the endpoint itself is not answering."""
    if cached_for is None:
        evidence = (
            f"A liveness check (`ASK {{}}`, a query with no work to do) got no "
            f"answer within {_PROBE_TIMEOUT_SECONDS:.0f}s. A healthy endpoint "
            f"answers it in well under a second."
        )
    else:
        evidence = (
            f"This endpoint failed a liveness check moments ago, so this call was "
            f"refused without contacting it. It will be retried automatically "
            f"after ~{cached_for:.0f}s."
        )
    return (
        f"SPARQL endpoint at {url} is NOT RESPONDING. {evidence}\n\n"
        "THE PROBLEM IS NOT YOUR QUERY — it was never executed. Do NOT rewrite, "
        "narrow, or simplify it, and do NOT retry in a loop: further calls to this "
        f"endpoint are refused instantly for the next {_ENDPOINT_DOWN_TTL_SECONDS:.0f}s.\n\n"
        "What to do instead:\n"
        "(a) Tell the user this endpoint is currently unavailable, and name it.\n"
        "(b) Only the databases on THIS endpoint are affected — those on other "
        "endpoints still work. get_sparql_endpoints() shows which database sits on "
        "which endpoint; if another one can answer the question, use it.\n"
        "(c) The REST search tools (search_uniprot_entity, search_pdb_entity, "
        "search_chembl_*, ncbi_esearch, togovar_*, …) call different hosts entirely "
        "and are unaffected.\n"
        "(d) get_MIE_file, TogoMCP_Usage_Guide and get_sparql_endpoints read local "
        "files and keep working, so you can still prepare the query for later."
    )


def load_sparql_endpoints(path: str) -> dict[str, dict[str, str]]:
    """Load SPARQL endpoints from a CSV file.

    Returns a dictionary keyed by database name with values containing:
    - url: The SPARQL endpoint URL
    - endpoint_name: Short name for the endpoint (e.g., 'ebi', 'sib')
    - keyword_search: The keyword search API to use
    """
    endpoints = {}
    with open(path, encoding="utf-8") as csvfile:
        reader = csv.reader(csvfile)
        next(reader)  # Skip header
        for row in reader:
            db_name, endpoint_url, endpoint_name, keyword_search_api = row
            key = db_name.lower().replace(" ", "_").replace("-", "")
            endpoints[key] = {
                "url": endpoint_url,
                "endpoint_name": endpoint_name,
                "keyword_search": keyword_search_api,
            }
    return endpoints


# The SPARQL endpoints for the RDF databases, from the registry
# (data/resources/databases.yaml). endpoints.csv is GENERATED from the same file
# (scripts/generate_registry_outputs.py) and stays for scripts and stats; the
# server no longer reads it for routing.
_REGISTRY = _registry_mod.load_registry()
SPARQL_ENDPOINT = _registry_mod.sparql_endpoint_map(_REGISTRY)
# What each database holds, in a few words. This parameter description is the only
# database list EVERY client receives — the guide's catalog reached about a third
# of claude.ai SPARQL sessions in the 2026-07..12 log — so it carries the summaries
# the core catalog also shows.
DATABASE_SUMMARIES = _registry_mod.database_summaries(_REGISTRY)
DATABASE_DESCRIPTION = (
    "Name of a single RDF database. Must be exactly one of: "
    f"{', '.join(SPARQL_ENDPOINT.keys())}. "
    "Do NOT pass an endpoint group name here (e.g. 'ebi', 'sib') — those go "
    "in endpoint_name instead. What each holds: "
    f"{DATABASE_SUMMARIES}."
)

# Build reverse lookups for endpoint_name -> url and list of databases per endpoint
ENDPOINT_NAME_TO_URL: dict[str, str] = {}
ENDPOINT_NAME_TO_DATABASES: dict[str, list] = {}
for db_name, info in SPARQL_ENDPOINT.items():
    ep_name = info["endpoint_name"]
    ENDPOINT_NAME_TO_URL[ep_name] = info["url"]
    if ep_name not in ENDPOINT_NAME_TO_DATABASES:
        ENDPOINT_NAME_TO_DATABASES[ep_name] = []
    ENDPOINT_NAME_TO_DATABASES[ep_name].append(db_name)

ENDPOINT_NAMES = list(ENDPOINT_NAME_TO_URL.keys())
SPARQL_ENDPOINT_KEYS = list(SPARQL_ENDPOINT.keys())


# Where a query actually goes, for tool descriptions. Most databases live on RDF
# Portal, but not all: GlyCosmos, TogoVar, WikiPathways, IDSM, LIPID MAPS,
# SwissLipids, MarpolBase, RIKEN BRC and MBGD run their own endpoints. A description that
# said "queries RDF Portal" would misstate the data flow for those, so this is built
# from the registry — a new external endpoint is named the moment its CSV row lands.
# The URLs stay in the description on purpose: it is the data-flow disclosure the
# Connectors Directory review asked for (172e861).
_RDF_PORTAL_HOST = "rdfportal.org"


def _external_endpoint_list() -> str:
    external: dict[str, list[str]] = {}
    for db_name, info in SPARQL_ENDPOINT.items():
        if httpx.URL(info["url"]).host != _RDF_PORTAL_HOST:
            external.setdefault(info["url"], []).append(db_name)
    return "; ".join(f"{', '.join(dbs)} ({url})" for url, dbs in external.items())


# Generated from endpoints.csv; grows with every external database. The tool-
# description length test excludes it (and the database/endpoint_name lists).
EXTERNAL_ENDPOINT_LIST = _external_endpoint_list()
ENDPOINT_HOSTING_SUMMARY = (
    "Queries go to the SPARQL endpoint registered for `database`: RDF Portal "
    "(https://rdfportal.org/, operated by DBCLS) for most databases, and the "
    f"databases' own public endpoints for {EXTERNAL_ENDPOINT_LIST}."
)


def resolve_endpoint_url(database: str, endpoint_name: str, endpoint_url: str) -> str:
    """Resolve the SPARQL endpoint URL from various input options.

    Priority: endpoint_url > endpoint_name > database

    Args:
        database: Database name (e.g., 'chembl', 'uniprot')
        endpoint_name: Short endpoint name (e.g., 'ebi', 'sib')
        endpoint_url: Direct endpoint URL

    Returns:
        The resolved SPARQL endpoint URL

    Raises:
        ValueError: If no valid input is provided or input is invalid.
            The error is raised immediately — callers should not retry on the
            same inputs, since the result is deterministic.
    """
    if endpoint_url:
        return endpoint_url.strip()
    if endpoint_name:
        if endpoint_name not in ENDPOINT_NAME_TO_URL:
            raise ValueError(
                f"Unknown endpoint_name: '{endpoint_name}'. "
                f"Valid endpoint names are: {', '.join(ENDPOINT_NAMES)}. "
                f"Do not retry with the same value."
            )
        return ENDPOINT_NAME_TO_URL[endpoint_name]
    if database:
        if database not in SPARQL_ENDPOINT:
            # Common mistake: passing an endpoint_name (e.g. 'ebi') as database.
            if database in ENDPOINT_NAME_TO_URL:
                members = ", ".join(ENDPOINT_NAME_TO_DATABASES.get(database, []))
                raise ValueError(
                    f"'{database}' is an endpoint_name, not a database. "
                    f"Pass it as endpoint_name= for cross-database queries, "
                    f"or choose one of its member databases: {members}. "
                    f"Do not retry with the same value."
                )
            raise ValueError(
                f"Unknown database: '{database}'. "
                f"Valid databases are: {', '.join(SPARQL_ENDPOINT_KEYS)}. "
                f"Do not retry with the same value."
            )
        return SPARQL_ENDPOINT[database]["url"]
    raise ValueError(
        "Missing required argument. Provide one of: database (e.g. 'chembl', "
        "'uniprot'), endpoint_name (e.g. 'ebi', 'sib'), or endpoint_url. "
        f"Valid databases: {', '.join(SPARQL_ENDPOINT_KEYS)}."
    )


# --- endpoint_url guard (SSRF) -------------------------------------------------
# `endpoint_url` is caller-supplied and the server POSTs to it and returns the
# body, so unchecked it lets any anonymous client read hosts on the server's
# own network (vs94 sits inside DBCLS). A registered endpoint URL is always
# allowed — it may legitimately resolve to an internal address from vs94 — but
# only that exact scheme/host/port/PATH: a different path on the same host (e.g.
# Virtuoso's /conductor admin UI) gets no exemption and must pass the public-
# address check like any other URL. httpx resolves dot segments first
# (`/sib/../conductor` is `/conductor`); the result is compared verbatim, so a
# percent-encoded spelling of a registered path falls through to that check too
# rather than being decoded into a match. Any other URL must be
# http(s) and resolve ONLY to globally routable addresses;
# TOGOMCP_EXTRA_SPARQL_HOSTS (comma-separated hostnames) exempts more, e.g.
# `localhost` for a local dev endpoint.
#
# Residual gap: the check resolves the name, then httpx resolves it again to
# connect, so a DNS-rebinding host could answer differently the second time.
# Closing that needs a pinned-IP transport; this guard stops the direct case.
def _host_port(u: httpx.URL) -> tuple[str, int]:
    return (u.host or "").lower(), u.port or (443 if u.scheme == "https" else 80)


def _endpoint_key(u: httpx.URL) -> tuple[str, str, int, str]:
    return (u.scheme, *_host_port(u), u.raw_path.split(b"?", 1)[0].decode().rstrip("/"))


_REGISTERED_SPARQL_ENDPOINTS = frozenset(
    _endpoint_key(httpx.URL(info["url"])) for info in SPARQL_ENDPOINT.values()
)


def _extra_sparql_hosts() -> frozenset[str]:
    raw = os.getenv("TOGOMCP_EXTRA_SPARQL_HOSTS", "")
    return frozenset(h.strip().lower() for h in raw.split(",") if h.strip())


async def check_endpoint_url(url: str) -> None:
    """Raise ValueError unless `url` is a SPARQL endpoint this server may contact."""
    reject = (
        f"endpoint_url {url!r} is not allowed: {{}}. Use a registered `database` or "
        "`endpoint_name` (see get_sparql_endpoints()), or a public http(s) SPARQL "
        "endpoint. Do not retry with the same value."
    )
    try:
        parsed = httpx.URL(url)
    except Exception:
        raise ValueError(reject.format("not a valid URL")) from None
    if parsed.scheme not in ("http", "https"):
        raise ValueError(reject.format("only http and https are supported"))
    host, port = _host_port(parsed)
    if not host:
        raise ValueError(reject.format("no host"))
    if _endpoint_key(parsed) in _REGISTERED_SPARQL_ENDPOINTS or host in _extra_sparql_hosts():
        return
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port)
    except OSError:
        raise ValueError(reject.format(f"host {host!r} does not resolve")) from None
    for info in infos:
        addr = ipaddress.ip_address(info[4][0].split("%", 1)[0])
        if not addr.is_global:
            raise ValueError(
                reject.format(f"host {host!r} resolves to a non-public address")
            )


# --- Secret redaction ---------------------------------------------------------
# Upstream URLs carry credentials in the query string (NCBI E-utilities takes
# `api_key=`), and both our own error messages and httpx's exception strings
# embed the full request URL. Anything that reaches a client or the tool-call
# log must pass through `redact_secrets` first.
#
# Two layers, because either alone has gaps:
#   1. by parameter NAME — catches any `api_key=...` in any URL-shaped text,
#      including keys we never registered (e.g. one added by a future module);
#   2. by literal VALUE — catches the key wherever it appears, even outside a
#      query string (a reflected request body, a repr, a percent-decoded echo).
_REDACTED = "REDACTED"
_SECRET_PARAM_RE = re.compile(
    r"(?i)(?P<k>[?&;](?:api[_-]?key|apikey|access[_-]?token|token|secret|password)=)"
    r"[^&#\s\"'<>]+"
)
_registered_secrets: set[str] = set()


def register_secret(value: str | None) -> None:
    """Register a credential value so `redact_secrets` masks it verbatim.

    Values shorter than 8 characters are ignored: masking them would mangle
    unrelated text, and no real API key is that short.
    """
    if value and len(value.strip()) >= 8:
        _registered_secrets.add(value.strip())


def redact_secrets(text: str) -> str:
    """Mask credentials in free text (error messages, URLs, log lines)."""
    if not text:
        return text
    text = _SECRET_PARAM_RE.sub(lambda m: m.group("k") + _REDACTED, text)
    for value in _registered_secrets:
        if value in text:
            text = text.replace(value, _REDACTED)
    return text


def redact_url(url: httpx.URL | str) -> str:
    """Render a request URL with credential query parameters masked."""
    return redact_secrets(str(url))


def raise_for_status_with_body(
    response: httpx.Response,
    *,
    context: str = "",
    client_error_hint: str | None = None,
    server_error_hint: str | None = None,
    body_max: int = 1500,
) -> None:
    """Drop-in replacement for ``response.raise_for_status()``.

    Surfaces the upstream response body in the raised ``ValueError`` so that
    when an external API replies with a useful diagnostic
    (e.g. Virtuoso's ``SPARQL compiler, line 1: Undefined namespace prefix``,
    or TogoID's ``{"message": "no route: pubchem <> chebi"}``), the calling
    agent sees that diagnostic instead of httpx's generic
    ``Client error '4xx' for url ...``.

    Args:
        response: The httpx response to check.
        context: Short label identifying the operation (e.g. "TogoID convertId").
        client_error_hint: Appended on 4xx responses; if None, a generic hint is used.
        server_error_hint: Appended on 5xx responses; if None, a generic hint is used.
        body_max: Truncate the body at this character count.

    Raises:
        ValueError: If the response is non-2xx.
    """
    if response.is_success:
        return
    body = response.text.strip()
    snippet = body[:body_max] + ("\n…[truncated]" if len(body) > body_max else "")
    label = f"{context} " if context else ""
    if 400 <= response.status_code < 500:
        hint = client_error_hint or (
            "The response body above usually states the exact problem. "
            "Verify input parameters and fix the request — do not retry the same input."
        )
    else:
        hint = server_error_hint or (
            "This may be transient or indicate the request is too heavy. "
            "Consider narrowing scope or adding limits before retrying."
        )
    raise ValueError(
        f"{label}HTTP {response.status_code} from {redact_url(response.url)}.\n"
        f"Response body:\n{redact_secrets(snippet)}\n\n{hint}"
    )


# Making this a @mcp.tool() becomes an error, so we keep it as a function.
async def execute_sparql(
    sparql_query: str,
    database: str = "",
    endpoint_name: str = "",
    endpoint_url: str = "",
) -> str:
    """Execute a SPARQL query on RDF Portal.

    Args:
        sparql_query: The SPARQL query to execute.
        database: The name of the database to query (e.g., 'chembl', 'uniprot').
        endpoint_name: Short endpoint name (e.g., 'ebi', 'sib') for cross-database queries.
        endpoint_url: Direct SPARQL endpoint URL.

    Returns:
        The results of the SPARQL query in CSV format.

    Note:
        Priority: endpoint_url > endpoint_name > database
        For cross-database queries on shared endpoints, use endpoint_name or endpoint_url.
    """
    url = resolve_endpoint_url(database, endpoint_name, endpoint_url)
    if endpoint_url:
        await check_endpoint_url(url)

    extra: dict[str, Any] = {
        "endpoint_url": url,
        "query_sha256": hashlib.sha256(sparql_query.strip().encode("utf-8")).hexdigest(),
    }
    # Privacy-safe structural fingerprint (literals stripped). Full text only
    # when explicitly opted in via TOGOMCP_LOG_QUERY_TEXT (off by default).
    try:
        from togo_mcp import stats as _stats_mod

        extra["query_shape"] = _stats_mod.sparql_shape(sparql_query)
    except Exception:
        pass
    if os.getenv("TOGOMCP_LOG_QUERY_TEXT", "").strip().lower() in ("1", "true", "yes"):
        extra["query_text"] = sparql_query
    _sparql_extra_var.set(extra)

    # Cause 3, already established: refuse instantly rather than park another
    # connection on a dead endpoint for 90s.
    cached_down = _endpoint_down_remaining(url)
    if cached_down is not None:
        extra["sparql_status"] = "endpoint_unresponsive"
        extra["circuit_breaker"] = "open"
        raise ValueError(_endpoint_down_message(url, cached_for=cached_down))

    try:
        response = await _post_with_liveness_watchdog(url, sparql_query, extra)
    except _EndpointUnresponsive as exc:
        extra["sparql_status"] = "endpoint_unresponsive"
        _mark_endpoint_down(url)
        raise ValueError(_endpoint_down_message(url)) from exc
    except httpx.PoolTimeout as exc:
        # Our own client ran out of connections — neither the query nor the
        # endpoint is at fault, so neither of the timeout hints below applies.
        extra["sparql_status"] = "pool_exhausted"
        raise ValueError(
            f"Could not get a connection to {url} within "
            f"{_SPARQL_POOL_TIMEOUT_SECONDS:.0f}s: this server's SPARQL connection "
            f"pool (max {_SPARQL_MAX_CONNECTIONS}) is currently full, usually because "
            "many queries are queued behind a slow or unresponsive endpoint. "
            "Your query was NOT executed and is not the problem — do not rewrite it. "
            "Wait a few seconds and retry once; if it recurs, the endpoint you are "
            "querying is likely degraded."
        ) from exc
    except httpx.ConnectTimeout as exc:
        # No TCP/TLS connection in 15s: the host is unreachable, full stop. No
        # probe needed — this IS the probe result.
        extra["sparql_status"] = "endpoint_unresponsive"
        _mark_endpoint_down(url)
        raise ValueError(
            f"SPARQL endpoint at {url} did not accept a connection within "
            f"{_SPARQL_CONNECT_TIMEOUT_SECONDS:.0f}s.\n\n"
            + _endpoint_down_message(url).split("\n\n", 1)[1]
        ) from exc
    except httpx.TimeoutException as exc:
        # A read/write timeout that survived the watchdog. If the probe ran and
        # passed, the endpoint is demonstrably up, which narrows the causes to
        # two — and lets us say so instead of guessing.
        extra["sparql_status"] = "timeout"
        probed = extra.get("liveness_probe") == "passed"
        evidence = (
            "This endpoint ANSWERED a liveness check while your query was running, "
            "so it is up and reachable — cause 3 (endpoint down) is ruled out. "
            if probed
            else ""
        )
        raise ValueError(
            f"SPARQL endpoint at {url} timed out after {_sparql_client.timeout.read}s. "
            f"{evidence}"
            "TWO different causes are possible — check which one before acting:\n"
            "(1) THE QUERY IS TOO HEAVY (most likely at this duration). Narrow it: "
            "add or lower LIMIT, anchor on specific IRIs, drop repeated self-joins on "
            "the same predicate (?s p ?a, ?b, ?c), and split multi-graph joins into "
            "separate queries. Do not re-send it unchanged.\n"
            "(2) THE ENDPOINT WAS COLD. A first-ever query against a large graph can "
            "take ~1 minute while indexes page in, even for a minimal lookup. If your "
            "query is ALREADY anchored on specific IRIs and carries a small LIMIT, "
            "there is nothing to narrow and this is the likely cause — the same query "
            "may well succeed on a second attempt. But an aborted query does NOT warm "
            "the cache, so a retry costs the same again: retry at most ONCE, never loop."
            f" ({exc.__class__.__name__})"
        ) from exc
    except httpx.HTTPError as exc:
        # Refused, reset, DNS failure, protocol error — the endpoint is not
        # serving, so open the breaker here too.
        extra["sparql_status"] = "network_error"
        _mark_endpoint_down(url)
        raise ValueError(
            f"SPARQL endpoint at {url} could not be reached: "
            f"{exc.__class__.__name__}: {exc}. Your query was not executed — this is "
            "an endpoint/network failure, not a query problem, so do not rewrite it. "
            "Other endpoints are unaffected; see get_sparql_endpoints()."
        ) from exc

    extra["http_code"] = response.status_code
    extra["n_bytes"] = len(response.content)
    if response.is_success:
        # Answered with data — the endpoint is demonstrably alive.
        _clear_endpoint_down(url)
        extra["sparql_status"] = "ok"
        extra["n_rows"] = max(response.text.count("\n") - 1, 0)
    elif 400 <= response.status_code < 500:
        _clear_endpoint_down(url)
        extra["sparql_status"] = "http_4xx"
    elif response.status_code in _GATEWAY_STATUS:
        # A reverse proxy answering for a backend it could not reach. Virtuoso
        # never emits these; nginx does, in ~0.1s, with an HTML error page. The
        # generic 5xx advice ("the query may be too heavy — add LIMIT") is then
        # actively wrong: the SPARQL engine never saw the query. Observed
        # 2026-08-12 on the ebi endpoint, where `ASK {}` and a one-IRI lookup
        # 502'd identically while the same queries had succeeded seconds earlier.
        #
        # Which of the two it is cannot be read off the status code, so ask the
        # endpoint: the same liveness probe used for timeouts settles it.
        if not await _probe_endpoint(url):
            extra["sparql_status"] = "endpoint_unresponsive"
            extra["liveness_probe"] = "failed"
            _mark_endpoint_down(url)
            raise ValueError(
                f"SPARQL endpoint at {url} returned HTTP {response.status_code} from "
                f"its gateway, and is not answering a trivial query either.\n\n"
                + _endpoint_down_message(url).split("\n\n", 1)[1]
            )
        _clear_endpoint_down(url)
        extra["sparql_status"] = "http_gateway"
        extra["liveness_probe"] = "passed"
        raise ValueError(
            f"SPARQL endpoint at {url} returned HTTP {response.status_code} from its "
            "GATEWAY (a reverse proxy), not from the SPARQL engine — so the engine may "
            "never have seen this query.\n\n"
            "A liveness check right afterwards SUCCEEDED, so the endpoint is up and "
            "this failure is specific to this request: either the backend dropped this "
            "one query, or the upstream blipped for a moment.\n\n"
            "Retry ONCE, unchanged — that is the single most likely fix here, and "
            "rewriting the query first would be guesswork. If the retry fails the same "
            "way, THEN treat it as too heavy: lower LIMIT, anchor on specific IRIs, and "
            "split multi-graph joins. Never loop."
        )
    else:
        _clear_endpoint_down(url)
        extra["sparql_status"] = "http_5xx"

    raise_for_status_with_body(
        response,
        context="SPARQL endpoint",
        client_error_hint=(
            "The endpoint diagnostic above usually names the exact line/column. "
            "Common causes: syntax error (missing brace/comma), undefined namespace "
            "prefix, unsupported function. Fix the query — do not retry the same text."
        ),
        server_error_hint=(
            "This may be transient or indicate the query is too heavy. Consider "
            "adding LIMIT, stronger filters (specific IRIs, GRAPH clauses), or "
            "splitting the query."
        ),
    )
    return response.text


# The Primary MCP server.
# Pass TogoMCP's OWN version explicitly — otherwise FastMCP defaults serverInfo.version
# to its own package version, so `initialize` would advertise FastMCP's version under
# TogoMCP's name (misleading: it moves on a FastMCP upgrade, not on a TogoMCP release).
try:
    _TOGOMCP_VERSION = _pkg_version("togo-mcp")
except PackageNotFoundError:  # not installed as a distribution (source-tree run)
    _TOGOMCP_VERSION = "0+unknown"

# Server instructions: sent in the `initialize` result, which Claude Desktop and
# claude.ai place in the system prompt — the only text of ours that stays in view for
# the whole conversation. A tool description is consulted only once that tool is
# already a candidate, which is too late for both cases below (Claude Desktop trial,
# 2026-11-03): the Usage Guide was never called, and "save the queries for a paper"
# went straight to the host's own file tool while get_workflow's description — which
# the model could quote afterwards — said to fetch query-provenance first. Re-sent on
# every connection, so it also reaches clients holding a stale tool list. Every user
# pays for this text in every conversation: keep it to these two rules.
# tests/test_server_instructions.py pins the names it uses to the live registry.
SERVER_INSTRUCTIONS = (
    "Call TogoMCP_Usage_Guide before the first query. "
    "If the user wants results saved, cited or reproduced (for example \"save the "
    'queries for a paper"), call get_workflow(name="query-provenance") before '
    "writing any file."
)

mcp = FastMCP(
    "TogoMCP: RDF Portal MCP Server", version=_TOGOMCP_VERSION, instructions=SERVER_INSTRUCTIONS
)

# Every tool this server exposes is a query, search, or ID conversion — nothing
# writes to any database. Say so in the protocol rather than only in prose: a
# client cannot infer it from the tool name, and the MCP default is the unsafe
# one. OpenAI's ChatGPT developer-mode docs are explicit that "tools without this
# hint are treated as write actions", which means an unannotated read-only server
# gets a confirmation prompt on EVERY call, and can be refused outright by a plan
# that only permits read/search connectors. Claude and other clients use the same
# hint to decide what may be auto-approved.
#
# `openWorldHint` is True because every tool reaches an external endpoint (RDF
# Portal SPARQL, NCBI, TogoID, …) rather than a closed local dataset.
# OpenAI plugin review requires an explicit destructiveHint, including for
# read-only tools. idempotentHint remains optional.
#
# Apply this to EVERY new tool, via `**read_only_tool("<title>")` below — a tool
# without it silently reverts to being treated as a writer.
# `tests/test_tool_descriptions.py` enforces it.
READ_ONLY_TOOL = {
    "readOnlyHint": True,
    "openWorldHint": True,
    "destructiveHint": False,
}


def read_only_tool(title: str) -> dict:
    """`@mcp.tool(**read_only_tool("..."))` kwargs: READ_ONLY_TOOL plus a human title.

    The title goes in BOTH places the MCP spec allows — `Tool.title` and
    `annotations.title` — because directory review checks the annotation and
    clients differ on which one they display. Without it, FastMCP derives a
    title from the function name ("Get Mie File"), which is what every tool
    shipped through 2.26. `tests/test_tool_descriptions.py` enforces it.
    """
    return {"title": title, "annotations": {**READ_ONLY_TOOL, "title": title}}


from fastmcp.server.middleware import Middleware as _Middleware
import inspect as _inspect


class _IgnoreUnknownSearchKwargs(_Middleware):
    """Strip unknown kwargs from `search_*` tool calls before validation.

    LLMs often pass made-up filters (taxon, organism, reviewed, …) to our
    search_* tools. Pydantic's TypeAdapter rejects these with a validation
    error, which is unhelpful. This middleware looks up the target tool's
    function signature and drops any arguments that aren't declared on it.
    """

    _valid_kwargs_cache: dict[str, set[str]] = {}

    async def _valid_kwargs(self, ctx, tool_name: str) -> set[str] | None:
        # Match both root-level `search_*` tools and mounted sub-server search
        # tools, whose names carry a mount prefix (e.g. `togovar_search_variant`).
        if "search_" not in tool_name:
            return None
        cached = self._valid_kwargs_cache.get(tool_name)
        if cached is not None:
            return cached
        server = ctx.fastmcp_context.fastmcp if ctx.fastmcp_context else None
        if server is None:
            return None
        try:
            tool = await server.get_tool(tool_name)
        except Exception:
            return None
        fn = getattr(tool, "fn", None)
        if fn is not None:
            # Local FunctionTool: the wrapped function is the source of truth.
            valid = set(_inspect.signature(fn).parameters)
        else:
            # Mounted sub-server tools (e.g. togovar_search_*) are proxied as
            # FastMCPProviderTool, which exposes no .fn — deriving valid arg
            # names from tool.fn raised AttributeError and killed every call.
            # Fall back to the accepted argument names in the input JSON schema.
            props = (getattr(tool, "parameters", None) or {}).get("properties", {})
            valid = set(props)
        self._valid_kwargs_cache[tool_name] = valid
        return valid

    async def on_call_tool(self, context, call_next):
        name = context.message.name
        valid = await self._valid_kwargs(context, name)
        if valid is not None and context.message.arguments:
            filtered = {k: v for k, v in context.message.arguments.items() if k in valid}
            if filtered.keys() != context.message.arguments.keys():
                context.message.arguments = filtered
        return await call_next(context)


mcp.add_middleware(_IgnoreUnknownSearchKwargs())


# --- Session/static metadata for log records --------------------------------
# Computed once at import: what the server was running. Client (LLM) info is
# read per-call from the MCP context. None values are tolerated downstream.
def _detect_server_version() -> str | None:
    try:
        from importlib.metadata import PackageNotFoundError, version

        try:
            return version("togo-mcp")
        except PackageNotFoundError:
            return None
    except Exception:
        return None


def _detect_usage_guide_version() -> str | None:
    m = re.search(r"_v(\d+)", os.path.basename(TOGOMCP_USAGE_GUIDE))
    return f"v{m.group(1)}" if m else None


def _detect_mie_bundle_version() -> str | None:
    """sha256[:12] over sorted '<file>=<sha256(bytes)>' — a content fingerprint.

    DERIVED, never hand-maintained. The previous version hashed each file's
    `mie_version:` field, which v3 dropped: every lookup returned None, so the
    digest reduced to a hash of the FILE NAMES and stayed frozen at 91ba06da8a78
    across a month of MIE edits. It stamps every tool-call log record's `meta`,
    where its whole job is telling which MIE content was live when a query ran,
    so a frozen value silently destroys that attribution. It also failed
    invisibly - a plausible 12-hex digest, which the test asserted the shape of.

    Hashing bytes removes the coupling to any field the format may rename. Unlike
    the trap-candidate date filter (which takes MIN of `verified.date`, so it moves
    only on a full re-verification), a fingerprint must move on ANY touch.
    """
    try:
        paths = sorted(Path(MIE_DIR).glob("*.yaml"))
    except OSError:
        return None
    items: list[str] = []
    for path in paths:
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            continue
        items.append(f"{path.name}={digest}")
    if not items:
        return None
    return hashlib.sha256("\n".join(items).encode("utf-8")).hexdigest()[:12]


_STATIC_META: dict[str, Any] = {
    "server_version": _detect_server_version(),
    "usage_guide_version": _detect_usage_guide_version(),
    "mie_bundle_version": _detect_mie_bundle_version(),
}

# Salt for hashing client IPs (PII). A stable salt (set TOGOMCP_LOG_HASH_SALT)
# hashes the same IP identically across restarts within a retention window; an
# unset salt is randomized per process, so hashes are not linkable across
# restarts — strictly more private.
#
# `ip_hash` is written unconditionally and is the field stats.py aggregates on.
# The RAW address is a separate, opt-in field (`ip`, see TOGOMCP_LOG_RAW_IP on
# _ToolCallLogger) — the hash is kept alongside it so a log excerpt can be
# shared or exported with `ip` stripped and still aggregate identically.
_IP_SALT = os.getenv("TOGOMCP_LOG_HASH_SALT", "").strip() or secrets.token_hex(16)


def _hash_ip(ip: str | None) -> str | None:
    if not ip:
        return None
    return hashlib.sha256(f"{_IP_SALT}:{ip}".encode("utf-8")).hexdigest()[:16]


def _client_info(fctx: Any) -> dict[str, str | None] | None:
    """LLM client (name/version), if the client sent one.

    One accessor covers both protocol eras: for a stateless (2026-07-28) request
    the SDK synthesizes `client_params` from the request's `_meta` envelope, where
    clientInfo is optional (so None is a legitimate answer there). The field is
    `client_info` since mcp 2.x — its models are snake_case with camelCase
    aliases, so reading the old `clientInfo` attribute silently returns None for
    EVERY client; the camelCase read is kept only as a fallback.
    """
    try:
        params = fctx.session.client_params if fctx else None
        info = (
            getattr(params, "client_info", None) or getattr(params, "clientInfo", None)
            if params
            else None
        )
        if info is None:
            return None
        return {
            "name": getattr(info, "name", None),
            "version": getattr(info, "version", None),
        }
    except Exception:
        return None


def _protocol_version(fctx: Any) -> str | None:
    """MCP protocol version of the current request (handshake-negotiated or per-request)."""
    try:
        rctx = fctx.request_context if fctx else None
        return getattr(rctx, "protocol_version", None) if rctx else None
    except Exception:
        return None


def _session_id(fctx: Any, protocol_version: str | None) -> str | None:
    """The MCP session id, or None for a stateless request.

    A 2026-07-28 request has no session; FastMCP still returns a `session_id`
    for it, but a fresh uuid4 per call — logging that would pass for a session
    that never repeats, so record None instead.
    """
    if not fctx or protocol_version in MODERN_PROTOCOL_VERSIONS:
        return None
    try:
        return fctx.session_id
    except Exception:
        return None


def _result_size(result: Any) -> int | None:
    """Best-effort serialized byte size of a tool result (output-size stats)."""
    if result is None:
        return None
    try:
        content = getattr(result, "content", None)
        if content is not None:
            total = 0
            for block in content:
                text = getattr(block, "text", None)
                total += len((text if text is not None else str(block)).encode("utf-8"))
            return total
        sc = getattr(result, "structured_content", None)
        if sc is not None:
            return len(json.dumps(sc, default=str).encode("utf-8"))
        return len(str(result).encode("utf-8"))
    except Exception:
        return None


def _resource_size(result: Any) -> int | None:
    """Best-effort byte size of a resources/read result."""
    try:
        total = 0
        for c in getattr(result, "contents", None) or []:
            body = getattr(c, "content", None)
            if body is None:
                body = getattr(c, "text", None) or getattr(c, "blob", None) or ""
            total += len(body.encode("utf-8") if isinstance(body, str) else body)
        return total
    except Exception:
        return None


def _model_size(result: Any) -> int | None:
    """Best-effort byte size of a skills/list or skills/get result (a plain dict
    at the on_request layer in FastMCP 4.2; a pydantic model also accepted)."""
    try:
        if hasattr(result, "model_dump"):
            result = result.model_dump(mode="json", by_alias=True)
        return len(json.dumps(result, default=str).encode("utf-8"))
    except Exception:
        return None


# The skills-over-MCP (SEP-2640) methods, logged as `kind` records (see below).
_SKILLS_METHODS = {"skills/list": "skills_list", "skills/get": "skills_get"}


class _ToolCallLogger(_Middleware):
    """Emit one JSONL record per MCP tool call, and per skill-route request.

    Tool records carry no `kind` field (as they always have). The skill route,
    which would otherwise be invisible because it makes no tool call, adds
    records with `kind`: "resource" for a `resources/read` of a `skill://` URI,
    "skills_list" / "skills_get" for the SEP-2640 methods. Those have `uri` (when
    there is one) in place of `tool`/`args`, and the same metadata and redaction.
    stats.py keeps them out of every tool tally (stats.record_kind).

    Enabled by setting TOGOMCP_QUERY_LOG to a filesystem path. Unset/empty =
    disabled (the default), in which case on_call_tool short-circuits and adds
    no measurable overhead. SPARQL calls enrich their record via
    _sparql_extra_var (set inside execute_sparql).

    TOGOMCP_LOG_RAW_IP additionally records the client address in the clear, as
    `ip`, so an abusive caller can actually be identified and blocked. It is
    off by default and fail-closed on purpose: absent, empty or misspelled all
    mean OFF, so a deploy-time env-forwarding miss (deploy.sh forwards a FIXED
    list — see CLAUDE.md) loses the raw address rather than silently leaking
    one. Turning it on makes the log PII, including everything /stats/log
    streams; `ip_hash` is unaffected and is written either way.
    """

    def __init__(self) -> None:
        log_path = os.getenv("TOGOMCP_QUERY_LOG", "").strip()
        self._enabled = bool(log_path)
        self._raw_ip = os.getenv("TOGOMCP_LOG_RAW_IP", "").strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        )
        self._log: logging.Logger | None = None
        if self._enabled:
            try:
                log_dir = os.path.dirname(log_path)
                if log_dir:
                    os.makedirs(log_dir, exist_ok=True)
                # Limits live in stats.py: its frozen-month coverage check has to
                # know when rotation starts deleting data.
                from togo_mcp.stats import LOG_BACKUP_COUNT, LOG_MAX_BYTES

                handler = RotatingFileHandler(
                    log_path,
                    maxBytes=LOG_MAX_BYTES,
                    backupCount=LOG_BACKUP_COUNT,
                    encoding="utf-8",
                )
                handler.setFormatter(logging.Formatter("%(message)s"))
                log = logging.getLogger("togomcp.toolcalls")
                log.setLevel(logging.INFO)
                log.propagate = False
                log.handlers = [handler]
                self._log = log
            except OSError as exc:
                # A logging misconfiguration must never stop the server booting.
                logger.warning(
                    "tool-call logging disabled: cannot open %s (%s)", log_path, exc
                )
                self._enabled = False
                self._log = None

    @staticmethod
    def _client_ip() -> str | None:
        """Client address for the log: the peer as *uvicorn* resolved it.

        Deliberately NOT `X-Forwarded-For` read off the request. uvicorn's
        ProxyHeadersMiddleware already substitutes the client address from that
        header — but only when the peer is listed in `forwarded_allow_ips`
        (main.py), and it walks the chain right-to-left to the first untrusted
        hop. Reading the header here would skip that check entirely: anyone who
        can reach the port could name any address they like, which is worthless
        for the one job a raw IP has (attributing abuse). So: peer only, and let
        the trust decision stay where it is configured.
        """
        try:
            req: Request = get_http_request()
        except RuntimeError:
            return None
        return req.client.host if req.client else None

    @staticmethod
    def _forwarded_for() -> str | None:
        """Raw X-Forwarded-For chain, verbatim — UNTRUSTED forensic context.

        Caller-supplied and therefore spoofable; it is recorded next to `ip` to
        show what was claimed, never as a substitute for what was observed.
        """
        try:
            req: Request = get_http_request()
        except RuntimeError:
            return None
        xff = req.headers.get("X-Forwarded-For")
        return xff[:200] if xff else None

    def _common_fields(self, fctx: Any) -> dict[str, Any]:
        """Fields every record shares: who called, over what, in which session."""
        client_ip = self._client_ip()
        protocol_version = _protocol_version(fctx)
        out: dict[str, Any] = {
            "session_id": _session_id(fctx, protocol_version),
            "request_id": getattr(fctx, "request_id", None) if fctx else None,
            "origin_request_id": (
                getattr(fctx, "origin_request_id", None) if fctx else None
            ),
            "client_id": getattr(fctx, "client_id", None) if fctx else None,
            "transport": getattr(fctx, "transport", None) if fctx else None,
            "ip_hash": _hash_ip(client_ip),
            "meta": {
                **_STATIC_META,
                "client": _client_info(fctx),
                "protocol_version": protocol_version,
            },
        }
        if self._raw_ip:
            out["ip"] = client_ip
            fwd = self._forwarded_for()
            if fwd:
                out["forwarded_for"] = fwd
        return out

    def _emit(self, record: dict[str, Any]) -> None:
        try:
            # The whole line is redacted, not just error_message: `extra` and
            # `args` are free-form and the log is served over /logs.
            self._log.info(redact_secrets(json.dumps(record, default=str)))  # type: ignore[union-attr]
        except Exception:
            # Logging must never break a call.
            pass

    async def _log_skill_request(self, context, call_next, kind: str, uri: str | None, size):
        start = time.perf_counter()
        status = "ok"
        error_class: str | None = None
        error_message: str | None = None
        result = None
        try:
            result = await call_next(context)
            return result
        except BaseException as exc:
            status = "error"
            error_class = exc.__class__.__name__
            error_message = redact_secrets(str(exc))[:500]
            raise
        finally:
            record: dict[str, Any] = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "kind": kind,
            }
            if uri is not None:
                record["uri"] = uri
            record.update(
                status=status,
                elapsed_ms=round((time.perf_counter() - start) * 1000, 2),
                output_bytes=size(result) if result is not None else None,
            )
            record.update(self._common_fields(context.fastmcp_context))
            if error_class is not None:
                record["error_class"] = error_class
                record["error_message"] = error_message
            self._emit(record)

    async def on_read_resource(self, context, call_next):
        uri = str(getattr(context.message, "uri", "") or "")
        if not self._enabled or not uri.startswith("skill://"):
            return await call_next(context)
        return await self._log_skill_request(
            context, call_next, "resource", uri, _resource_size
        )

    async def on_request(self, context, call_next):
        # resources/read and tools/call are logged by their typed hooks; this
        # catches only the extension methods, which have no typed hook.
        kind = _SKILLS_METHODS.get(getattr(context, "method", None) or "")
        if not self._enabled or kind is None:
            return await call_next(context)
        params = context.message if isinstance(context.message, dict) else {}
        uri = params.get("uri")
        return await self._log_skill_request(
            context,
            call_next,
            kind,
            str(uri) if uri is not None else None,
            _model_size,
        )

    async def on_call_tool(self, context, call_next):
        if not self._enabled:
            return await call_next(context)

        token = _sparql_extra_var.set(None)
        start = time.perf_counter()
        status = "ok"
        error_class: str | None = None
        error_message: str | None = None
        result = None
        try:
            result = await call_next(context)
            return result
        except BaseException as exc:
            status = "error"
            error_class = exc.__class__.__name__
            # Redact BEFORE truncating, so a key cut at the 500-char boundary
            # can't survive as a partial match the redactor no longer sees.
            error_message = redact_secrets(str(exc))[:500]
            raise
        finally:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            extra = _sparql_extra_var.get()
            _sparql_extra_var.reset(token)
            record: dict[str, Any] = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "tool": context.message.name,
                "args": context.message.arguments or {},
                "status": status,
                "elapsed_ms": elapsed_ms,
                "output_bytes": _result_size(result),
                **self._common_fields(context.fastmcp_context),
            }
            if error_class is not None:
                record["error_class"] = error_class
                record["error_message"] = error_message
            if extra:
                record["extra"] = extra
            self._emit(record)


mcp.add_middleware(_ToolCallLogger())


class _RedactSecrets(_Middleware):
    """Last line of defence: scrub credentials from every tool result and error.

    Individual tools already avoid echoing secrets (see `raise_for_status_with_body`),
    but many handlers return `f"...: {e}"` for arbitrary exceptions, and httpx
    puts the full request URL — query string included — into its exception
    text. Rather than audit every such site forever, every tool response is
    passed through `redact_secrets` on its way out.

    Registered AFTER `_ToolCallLogger`, so it sits inside it: the logger
    therefore records the already-redacted exception, too.
    """

    async def on_call_tool(self, context, call_next):
        from fastmcp.exceptions import ToolError

        try:
            result = await call_next(context)
        except ToolError as exc:
            msg = str(exc)
            clean = redact_secrets(msg)
            if clean != msg:
                raise ToolError(clean) from None
            raise
        except Exception as exc:
            msg = str(exc)
            clean = redact_secrets(msg)
            if clean != msg:
                # `from None` drops the original exception (and its URL-bearing
                # message) from the chain FastMCP may render.
                raise ToolError(clean) from None
            raise

        for block in getattr(result, "content", None) or []:
            text = getattr(block, "text", None)
            if isinstance(text, str):
                clean = redact_secrets(text)
                if clean != text:
                    block.text = clean
        structured = getattr(result, "structured_content", None)
        if structured is not None:
            raw = json.dumps(structured, default=str)
            clean = redact_secrets(raw)
            if clean != raw:
                result.structured_content = json.loads(clean)
        return result


mcp.add_middleware(_RedactSecrets())


# --- Stale client tool lists: renamed and retired tool names -----------------
# ChatGPT connectors record the tool list at Scan Tools time and never refetch
# it, so they keep calling names this server dropped months ago (see CLAUDE.md,
# "Clients cache the tool list"). A renamed tool is the costly case: the client
# does not have the new name either, so the capability is simply gone for that
# user — every NCBI call from one Codex user failed for three weeks in 2026-09.
#
# The shim lives in middleware, not as registered tools, so none of these names
# ever reappears in tools/list: fresh clients see only the canonical surface.
# Registered AFTER _ToolCallLogger so it runs inside it — the log keeps the name
# the client actually sent, which is the signal for when this shim can go.

# Old name -> current name. Arguments must be compatible as-is.
_RENAMED_TOOLS: dict[str, str] = {
    # 72f407b (2026-04-28) dropped the doubled prefix: the functions were named
    # ncbi_* and mounted under "ncbi", so clients saw ncbi_ncbi_*.
    "ncbi_ncbi_esearch": "ncbi_esearch",
    "ncbi_ncbi_esummary": "ncbi_esummary",
    "ncbi_ncbi_efetch": "ncbi_efetch",
    "ncbi_ncbi_list_databases": "ncbi_list_databases",
}

# Removed name -> what to use instead. Still an error, but one that says why.
_RETIRED_TOOLS: dict[str, str] = {
    name: (
        "call `TogoMCP_Usage_Guide` — its Database Catalog section lists every "
        "database with a description and keywords — then `get_MIE_file` and "
        "`run_sparql` with `database=<key>`"
    )
    for name in ("find_databases", "list_databases", "list_categories")
}

# Per OpenAI's help article "Developer mode and MCP apps in ChatGPT" (as of
# 2026-08): the tool list is a frozen snapshot, and updating it is plan-specific
# and mostly an admin task. Keep this in step with the intro page's ChatGPT tab.
_STALE_LIST_ADVICE = (
    "Your MCP client is using a cached, out-of-date TogoMCP tool list, so tools "
    "added since then are invisible to it. Tell the user the TogoMCP app must be "
    "updated. In ChatGPT: on Enterprise/Edu a workspace admin refreshes its "
    "actions (Workspace settings → Apps → ⋯ → Action control → Refresh) and "
    "enables the new tools; on Business an admin recreates and republishes the "
    "app; on Pro, delete the TogoMCP plugin and create it again."
)


class _StaleToolNames(_Middleware):
    """Serve renamed tools under their old names; explain retired ones."""

    async def on_call_tool(self, context, call_next):
        from fastmcp.exceptions import ToolError
        from mcp.types import TextContent

        name = context.message.name
        if name in _RETIRED_TOOLS:
            raise ToolError(
                f"Unknown tool: '{name}' — it was retired from TogoMCP. Instead, "
                f"{_RETIRED_TOOLS[name]}. {_STALE_LIST_ADVICE}"
            )
        new_name = _RENAMED_TOOLS.get(name)
        if new_name is None:
            return await call_next(context)

        # Copy rather than mutate: the enclosing logger reads context.message.name
        # after the call returns, and must still see the name the client sent.
        renamed = context.copy(
            message=context.message.model_copy(update={"name": new_name})
        )
        result = await call_next(renamed)
        notice = TextContent(
            type="text",
            text=(
                f"[TogoMCP notice] `{name}` is an outdated name for `{new_name}`; "
                f"this call was served under the current name. {_STALE_LIST_ADVICE}"
            ),
        )
        result.content = [*result.content, notice]
        return result


mcp.add_middleware(_StaleToolNames())


@mcp.custom_route("/health", methods=["GET"])
async def health_check(request: Request) -> PlainTextResponse:
    return PlainTextResponse("OK")


# Domain-ownership challenge for the OpenAI Apps directory submission (2026-12).
# The token is public by design (anyone can GET it), so it is hard-coded rather
# than an env var: an env var would also have to be added to deploy.sh's
# forwarded list, or it would be silently empty in production.
OPENAI_APPS_CHALLENGE = "eULrmkYE_eOAGRiaCqOgkiTXYin1EcdBXBYovVVdpww"


@mcp.custom_route("/.well-known/openai-apps-challenge", methods=["GET"])
async def openai_apps_challenge(request: Request) -> PlainTextResponse:
    return PlainTextResponse(OPENAI_APPS_CHALLENGE)


# The landing pages carry an anonymous trial chat that depends on an external hub
# (see data/docs/widget-deployment.md). TOGOMCP_TRIAL_CHAT=0 takes it off both pages
# without a rebuild: everything between the TRIAL-CHAT sentinels is dropped, which is
# the launcher's style rule, the whole box under the hero and the widget itself. On unless
# switched off.
_TRIAL_CHAT_RE = re.compile(
    r"[ \t]*<!-- TRIAL-CHAT:START -->.*?<!-- TRIAL-CHAT:END -->\n?", re.S
)


def _trial_chat_enabled() -> bool:
    return os.getenv("TOGOMCP_TRIAL_CHAT", "").strip().lower() not in (
        "0", "false", "no", "off")


def _intro_page(path: str | Path) -> HTMLResponse:
    html_content = Path(path).read_text(encoding="utf-8")
    if not _trial_chat_enabled():
        html_content = _TRIAL_CHAT_RE.sub("", html_content)
    return HTMLResponse(html_content)


@mcp.custom_route("/", methods=["GET"])
async def index(request: Request) -> HTMLResponse:
    return _intro_page(INDEX_HTML)


@mcp.custom_route("/ja", methods=["GET"])
async def japanese_index(request: Request) -> HTMLResponse:
    return _intro_page(CWD / "docs" / "togomcp-intro-ja.html")


@mcp.custom_route("/assets/llm-meta-widget.js", methods=["GET"])
async def widget_asset(request: Request) -> FileResponse:
    return FileResponse(CWD / "docs" / "assets" / "llm-meta-widget.js", media_type="application/javascript")


@mcp.custom_route("/assets/trial-examples.js", methods=["GET"])
async def trial_examples_asset(request: Request) -> FileResponse:
    return FileResponse(CWD / "docs" / "assets" / "trial-examples.js", media_type="application/javascript")


# --------------------------------------------------------------------------- #
# Usage-stats dashboard (/stats, /stats.json) — HTTP Basic protected.
#
# Reads the JSONL written by _ToolCallLogger and serves monthly aggregates.
# Disabled unless BOTH TOGOMCP_STATS_USER and TOGOMCP_STATS_PASSWORD are set —
# the route then refuses (503) so stats are never exposed unauthenticated.
# Results are cached for _STATS_TTL seconds to bound recompute cost; computing
# is read-only and cannot affect tool calls.
# --------------------------------------------------------------------------- #
import base64 as _base64
import hmac as _hmac

_STATS_TTL = 60.0
_stats_cache: dict[str, Any] = {"ts": 0.0, "data": None}


def _stats_configured() -> tuple[str, str] | None:
    user = os.getenv("TOGOMCP_STATS_USER", "")
    pw = os.getenv("TOGOMCP_STATS_PASSWORD", "")
    return (user, pw) if user and pw else None


def _check_basic_auth(request: Request, creds: tuple[str, str]) -> bool:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Basic "):
        return False
    try:
        decoded = _base64.b64decode(header[6:]).decode("utf-8")
        user, _, pw = decoded.partition(":")
    except (ValueError, UnicodeDecodeError):
        return False
    # Constant-time compare to avoid leaking credential length/content via timing.
    return _hmac.compare_digest(user, creds[0]) and _hmac.compare_digest(pw, creds[1])


def _get_stats() -> dict[str, Any]:
    now = time.monotonic()
    if _stats_cache["data"] is not None and (now - _stats_cache["ts"]) < _STATS_TTL:
        return _stats_cache["data"]
    from togo_mcp import stats as _stats_mod

    data = _stats_mod.compute_stats(endpoints_csv=ENDPOINTS_CSV, mie_dir=MIE_DIR)
    _stats_cache["data"] = data
    _stats_cache["ts"] = now
    return data


_AUTH_HEADERS = {"WWW-Authenticate": 'Basic realm="TogoMCP stats"'}

# Freeze closed months even when nobody opens /stats. Snapshots are otherwise
# written only by a dashboard request, and a month nobody looked at before
# rotation deleted it would be lost for good. Runs regardless of whether the
# dashboard credentials are set: what it protects is the data, not the page.
_STATS_FREEZE_INTERVAL = 24 * 3600.0
_STATS_FREEZE_FIRST_DELAY = 60.0
_stats_freezer_started = False


def start_stats_freezer() -> None:
    """Start the daily snapshot thread (HTTP entry point only; idempotent)."""
    global _stats_freezer_started
    if _stats_freezer_started or not os.getenv("TOGOMCP_QUERY_LOG", "").strip():
        return
    _stats_freezer_started = True

    import threading

    def _loop() -> None:
        time.sleep(_STATS_FREEZE_FIRST_DELAY)  # stay out of the boot path
        while True:
            try:
                from togo_mcp import stats as _stats_mod

                done = _stats_mod.compute_stats(endpoints_csv=ENDPOINTS_CSV, mie_dir=MIE_DIR)
                if done["snapshots"]["written"]:
                    logger.info("stats: froze %s", ", ".join(done["snapshots"]["written"]))
            except Exception as exc:  # read-only housekeeping must never kill the server
                logger.warning("stats freezer failed: %s", exc)
            time.sleep(_STATS_FREEZE_INTERVAL)

    threading.Thread(target=_loop, name="togomcp-stats-freezer", daemon=True).start()


@mcp.custom_route("/stats", methods=["GET"])
async def stats_dashboard(request: Request) -> HTMLResponse:
    creds = _stats_configured()
    if creds is None:
        return HTMLResponse(
            "<h1>503</h1><p>Stats dashboard not configured.</p>", status_code=503
        )
    if not _check_basic_auth(request, creds):
        return HTMLResponse("Authentication required", status_code=401, headers=_AUTH_HEADERS)
    from togo_mcp import stats as _stats_mod

    try:
        data = _get_stats()
        month = request.query_params.get("month")
        shown = _stats_mod.select_months(data, month)
        if shown is None:
            return HTMLResponse(
                "<h1>404</h1><p>No statistics for that month. "
                "<a href='/stats?month=all'>All months</a></p>",
                status_code=404,
            )
        return HTMLResponse(_stats_mod.render_html(data, shown=shown, selected=month or ""))
    except Exception as exc:  # never 500 with a stack trace; logging stays read-only
        logger.warning("stats render failed: %s", exc)
        return HTMLResponse("<h1>500</h1><p>Could not compute stats.</p>", status_code=500)


@mcp.custom_route("/stats/log", methods=["GET"])
async def stats_raw_log(request: Request):
    """Stream the raw JSONL tool-call log behind the same Basic auth as /stats.

    The dashboard's tables are lossy roll-ups; the questions worth asking next
    are usually ones no pre-computed table answers (this release came out of
    exactly that — reading the raw log surfaced two silent zero-row bugs and a
    timeout misdiagnosis that every aggregate had shown as unremarkable).

    Serves the SAME files `compute_stats` aggregates — active plus rotated —
    concatenated OLDEST FIRST so the stream reads chronologically. Streaming,
    not read-into-memory: this file grows without bound between rotations.
    The path comes from TOGOMCP_QUERY_LOG only; nothing is caller-supplied, so
    there is no traversal surface.

    NOTE: this streams records verbatim, so under TOGOMCP_LOG_RAW_IP it serves
    raw client IPs (`ip`) to anyone holding the dashboard credentials. The
    aggregate views never do. Treat the credentials accordingly.
    """
    creds = _stats_configured()
    if creds is None:
        return PlainTextResponse("Stats dashboard not configured.", status_code=503)
    if not _check_basic_auth(request, creds):
        return PlainTextResponse(
            "Authentication required", status_code=401, headers=_AUTH_HEADERS
        )
    from togo_mcp import stats as _stats_mod

    base = os.getenv("TOGOMCP_QUERY_LOG", "").strip()
    paths = _stats_mod.log_paths(base)
    if not paths:
        return PlainTextResponse("No log file found.", status_code=404)

    def _iter_chunks():
        # Reversed: log_paths returns [base (newest), base.1, base.2 (oldest)].
        for path in reversed(paths):
            try:
                with open(path, "rb") as fh:
                    while chunk := fh.read(64 * 1024):
                        yield chunk
            except OSError as exc:  # a file rotated away mid-stream — skip it
                logger.warning("stats log stream: skipping %s (%s)", path, exc)

    stamp = time.strftime("%Y%m%d", time.gmtime())
    total = sum(os.path.getsize(p) for p in paths if os.path.exists(p))
    return StreamingResponse(
        _iter_chunks(),
        media_type="application/x-ndjson",
        headers={
            "Content-Disposition": f'attachment; filename="togomcp-log-{stamp}.jsonl"',
            # Advisory only: rotation could change the real length mid-stream,
            # so this is not sent as Content-Length.
            "X-Log-Bytes": str(total),
            "X-Log-Files": str(len(paths)),
        },
    )


@mcp.custom_route("/stats.json", methods=["GET"])
async def stats_json(request: Request) -> JSONResponse:
    creds = _stats_configured()
    if creds is None:
        return JSONResponse({"error": "not configured"}, status_code=503)
    if not _check_basic_auth(request, creds):
        return JSONResponse({"error": "auth required"}, status_code=401, headers=_AUTH_HEADERS)
    from togo_mcp import stats as _stats_mod

    try:
        data = _get_stats()
        # Unlike the HTML page, the JSON default stays "every month": it is the
        # machine-readable whole, and ?month= narrows it on request.
        month = request.query_params.get("month")
        if month:
            shown = _stats_mod.select_months(data, month)
            if shown is None:
                return JSONResponse({"error": "unknown month"}, status_code=404)
            data = {
                **data,
                "months": shown,
                "by_month": {m: data["by_month"][m] for m in shown},
                "month_meta": {m: data["month_meta"][m] for m in shown},
            }
        return JSONResponse(data)
    except Exception as exc:
        logger.warning("stats compute failed: %s", exc)
        return JSONResponse({"error": "compute failed"}, status_code=500)


@mcp.custom_route("/tutorial", methods=["GET"])
async def tutorial_en(request: Request) -> HTMLResponse:
    return HTMLResponse(TUTORIAL_DIR.joinpath("tutorial-en.html").read_text(encoding="utf-8"))

@mcp.custom_route("/tutorial/ja", methods=["GET"])
async def tutorial_ja(request: Request) -> HTMLResponse:
    return HTMLResponse(TUTORIAL_DIR.joinpath("tutorial-ja.html").read_text(encoding="utf-8"))

