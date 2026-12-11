"""The database registry (`data/resources/databases.yaml`) and what derives from it.

The registry is the one hand-edited source for database registration. This module
loads and validates it; `scripts/generate_registry_outputs.py` writes the files that
used to be kept in step by hand (endpoints.csv, the guide's endpoint table and its
per-endpoint counts), and its `--check` mode fails the build when any of them is
stale. Kept free of server imports so scripts and tests can use it cheaply.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import yaml

REGISTRY_PATH = Path(__file__).resolve().parent / "data" / "resources" / "databases.yaml"

_ENDPOINT_FIELDS = {"url", "note"}
_DATABASE_FIELDS = {"endpoint", "search", "summary", "intro_page", "highlight"}
# The summary is repeated in two tool schemas and the core guide; a long one costs
# every client on every session. Validated, not just documented.
SUMMARY_MAX_CHARS = 70


class RegistryError(ValueError):
    """The registry is malformed. Raised at import, so a bad edit fails the boot."""


def load_registry(path: Path | str = REGISTRY_PATH) -> dict[str, Any]:
    """Load and validate the registry.

    Returns {"endpoints": {name: {url, note}}, "databases": {key: {endpoint, url,
    search, summary, intro_page, highlight}}}, both in file order. Each database
    entry carries its endpoint's `url` resolved, so callers need not join.
    """
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    endpoints_raw = data.get("endpoints") or {}
    databases_raw = data.get("databases") or {}
    errors: list[str] = []

    endpoints: dict[str, dict[str, Any]] = {}
    for name, ep in endpoints_raw.items():
        ep = ep or {}
        if extra := set(ep) - _ENDPOINT_FIELDS:
            errors.append(f"endpoint {name!r}: unknown field(s) {sorted(extra)}")
        if not ep.get("url"):
            errors.append(f"endpoint {name!r}: missing url")
        endpoints[str(name)] = {"url": ep.get("url", ""), "note": (ep.get("note") or "").strip()}

    databases: dict[str, dict[str, Any]] = {}
    for key, db in databases_raw.items():
        db = db or {}
        key = str(key)
        if key != key.lower() or " " in key or "-" in key:
            # server.load_sparql_endpoints normalized keys this way; the registry
            # stores them already normalized so the key IS what clients send.
            errors.append(f"database {key!r}: keys are lowercase, no spaces or hyphens")
        if extra := set(db) - _DATABASE_FIELDS:
            errors.append(f"database {key!r}: unknown field(s) {sorted(extra)}")
        ep_name = db.get("endpoint")
        if ep_name not in endpoints:
            errors.append(f"database {key!r}: endpoint {ep_name!r} is not under `endpoints:`")
        summary = " ".join(str(db.get("summary") or "").split())
        if not summary:
            errors.append(f"database {key!r}: missing summary")
        elif len(summary) > SUMMARY_MAX_CHARS:
            errors.append(f"database {key!r}: summary is {len(summary)} chars (max {SUMMARY_MAX_CHARS})")
        databases[key] = {
            "endpoint": ep_name,
            "url": endpoints.get(ep_name, {}).get("url", ""),
            "search": db.get("search") or "sparql",
            "summary": summary,
            "intro_page": bool(db.get("intro_page", True)),
            "highlight": bool(db.get("highlight", False)),
        }

    used = {d["endpoint"] for d in databases.values()}
    for name in endpoints:
        if name not in used:
            errors.append(f"endpoint {name!r} hosts no database")
    if errors:
        raise RegistryError(f"{path}:\n  " + "\n  ".join(errors))
    return {"endpoints": endpoints, "databases": databases}


def endpoint_counts(registry: dict[str, Any]) -> Counter:
    return Counter(d["endpoint"] for d in registry["databases"].values())


def sparql_endpoint_map(registry: dict[str, Any]) -> dict[str, dict[str, str]]:
    """The shape server.SPARQL_ENDPOINT has always had (and get_sparql_endpoints
    returns): {database: {url, endpoint_name, keyword_search}}."""
    return {
        key: {"url": d["url"], "endpoint_name": d["endpoint"], "keyword_search": d["search"]}
        for key, d in registry["databases"].items()
    }


def database_summaries(registry: dict[str, Any]) -> str:
    """`key = summary; key = summary; ...` for the `database` parameter description."""
    return "; ".join(f"{key} = {d['summary']}" for key, d in registry["databases"].items())


def render_endpoints_csv(registry: dict[str, Any]) -> str:
    """endpoints.csv, byte-compatible with the hand-kept file: CRLF, no quoting
    (no field contains a comma)."""
    rows = ["database,endpoint_url,endpoint_name,keyword_search_api"]
    for key, d in registry["databases"].items():
        fields = [key, d["url"], d["endpoint"], d["search"]]
        if any("," in f or '"' in f for f in fields):
            raise RegistryError(f"database {key!r}: a field contains a comma or quote")
        rows.append(",".join(fields))
    return "\r\n".join(rows) + "\r\n"


def render_endpoint_table(registry: dict[str, Any]) -> str:
    """The guide's endpoint table (02_budgets_and_discovery.md), no trailing newline."""
    members: dict[str, list[str]] = {name: [] for name in registry["endpoints"]}
    for key, d in registry["databases"].items():
        members[d["endpoint"]].append(f"**`{key}`**" if d["highlight"] else f"`{key}`")
    lines = ["| Endpoint | n | `database` keys |", "|---|---:|---|"]
    for name, ep in registry["endpoints"].items():
        keys = members[name]
        notes = []
        if len(keys) == 1 and keys[0].strip("*`") != name:
            notes.append("key ≠ endpoint name")
        if ep["note"]:
            notes.append(ep["note"])
        cell = " ".join(keys) + (" ← " + "; ".join(notes) if notes else "")
        lines.append(f"| **{name}** | {len(keys)} | {cell} |")
    return "\n".join(lines)
