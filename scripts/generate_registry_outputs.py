#!/usr/bin/env python3
"""Write (or check) every file derived from the database registry.

The registry `togo_mcp/data/resources/databases.yaml` is the one hand-edited source
for database registration. Adding a database used to mean editing seven places by
hand, and a forgotten one broke silently (memory: endpoints.csv drives everything).
This script owns the mechanical ones:

  endpoints.csv                      whole file (CRLF)
  02_budgets_and_discovery.md        the endpoint table (the block of `|` lines
                                     that starts with the `| Endpoint | n |` header)
  01_gates_and_rules.md              every "`<endpoint>` hosts N" count
  rdf_portal.py                      the "(primary: N, ebi: N, ...)" counts in the
                                     TogoMCP_Usage_Guide description
  02b_database_catalog.md and the    via generate_usage_guide_catalog.py, which
  full reference catalog             reads summaries from the registry

Not generated, and why: the intro pages' db-cards carry hand-written EN/JA prose,
so tests/test_registry_in_sync.py checks their COUNT against `intro_page` instead;
stats._AMBIGUOUS_PREFIX_QNAMES derives from MIE prefixes, not from the registry,
and tests/test_stats.py already guards it.

Usage:
    uv run python scripts/generate_registry_outputs.py          # write
    uv run python scripts/generate_registry_outputs.py --check  # exit 1 if stale
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from togo_mcp import registry as reg  # noqa: E402

RESOURCES = REPO_ROOT / "togo_mcp" / "data" / "resources"
GUIDE_DIR = RESOURCES / "usage_guide_v7"
ENDPOINTS_CSV = RESOURCES / "endpoints.csv"
ENDPOINT_TABLE_FILE = GUIDE_DIR / "02_budgets_and_discovery.md"
GATES_FILE = GUIDE_DIR / "01_gates_and_rules.md"
RDF_PORTAL_PY = REPO_ROOT / "togo_mcp" / "rdf_portal.py"

_TABLE_RE = re.compile(r"^\| Endpoint \| n \| `database` keys \|\n(?:\|.*\n?)*", re.M)
_HOSTS_RE = re.compile(r"`(\w+)` hosts (\d+)")
_GUIDE_COUNTS_RE = re.compile(r"(host MANY databases \()([^)]*)(\))")
_COUNT_PAIR_RE = re.compile(r"(\w+):(\s*)(\d+)")


class AnchorMissing(RuntimeError):
    pass


def _replace_table(text: str, registry: dict) -> str:
    m = _TABLE_RE.search(text)
    if not m:
        raise AnchorMissing(f"{ENDPOINT_TABLE_FILE.name}: endpoint table header not found")
    trailing_nl = "\n" if m.group(0).endswith("\n") else ""
    return text[: m.start()] + reg.render_endpoint_table(registry) + trailing_nl + text[m.end():]


def _replace_hosts(text: str, registry: dict) -> str:
    counts = reg.endpoint_counts(registry)
    if not _HOSTS_RE.search(text):
        raise AnchorMissing(f"{GATES_FILE.name}: no \"`<endpoint>` hosts N\" phrase found")

    def sub(m: re.Match) -> str:
        name = m.group(1)
        if name not in counts:
            raise AnchorMissing(f"{GATES_FILE.name}: `{name}` is not a registry endpoint")
        return f"`{name}` hosts {counts[name]}"

    return _HOSTS_RE.sub(sub, text)


def _replace_guide_counts(text: str, registry: dict) -> str:
    counts = reg.endpoint_counts(registry)
    m = _GUIDE_COUNTS_RE.search(text)
    if not m:
        raise AnchorMissing(f"{RDF_PORTAL_PY.name}: \"host MANY databases (...)\" not found")

    def pair(p: re.Match) -> str:
        name = p.group(1)
        if name not in counts:
            raise AnchorMissing(f"{RDF_PORTAL_PY.name}: `{name}` is not a registry endpoint")
        return f"{name}:{p.group(2)}{counts[name]}"

    inner = _COUNT_PAIR_RE.sub(pair, m.group(2))
    return text[: m.start(2)] + inner + text[m.end(2):]


def outputs(registry: dict) -> list[tuple[Path, str]]:
    """(path, expected content) for every file this script owns."""
    import generate_usage_guide_catalog as catalog

    return [
        (ENDPOINTS_CSV, reg.render_endpoints_csv(registry)),
        (ENDPOINT_TABLE_FILE, _replace_table(ENDPOINT_TABLE_FILE.read_text(encoding="utf-8"), registry)),
        (GATES_FILE, _replace_hosts(GATES_FILE.read_text(encoding="utf-8"), registry)),
        (RDF_PORTAL_PY, _replace_guide_counts(RDF_PORTAL_PY.read_text(encoding="utf-8"), registry)),
        *[(p, c + "\n") for p, c in catalog.generated_files()],
    ]


def _rel(path: Path) -> str:
    return str(path.relative_to(REPO_ROOT)) if path.is_relative_to(REPO_ROOT) else str(path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="exit 1 if any derived file is stale")
    args = ap.parse_args(argv)

    try:
        registry = reg.load_registry()
        expected = outputs(registry)
    except (reg.RegistryError, AnchorMissing) as exc:
        print(f"registry: {exc}", file=sys.stderr)
        return 1

    # Registry and MIE corpus must name the same databases: a key without an MIE
    # leaks a "file not found" path to agents; an MIE without a key is unreachable.
    mie_keys = {p.stem for p in (REPO_ROOT / "togo_mcp" / "data" / "mie").glob("*.yaml")}
    reg_keys = set(registry["databases"])
    # Write mode still writes: onboarding adds the registry entry first (Phase 0 of
    # the mie-generator skill) and the MIE last, and the MIE checkers read
    # endpoints.csv in between. Only --check (the test suite) fails on it.
    mie_mismatch = mie_keys != reg_keys
    if mie_mismatch:
        print(
            f"registry: databases.yaml and data/mie/ disagree — no MIE: "
            f"{sorted(reg_keys - mie_keys)}; not in registry: {sorted(mie_keys - reg_keys)}",
            file=sys.stderr,
        )

    def current(path: Path) -> str:
        # newline="" keeps CRLF visible, so a CSV that lost its CRLF is stale.
        if not path.exists():
            return ""
        with open(path, encoding="utf-8", newline="") as fh:
            return fh.read()

    stale = [p for p, content in expected if current(p) != content]
    if args.check:
        if stale:
            names = ", ".join(_rel(p) for p in stale)
            print(
                f"registry OUT OF SYNC: {names}. "
                "Run: uv run python scripts/generate_registry_outputs.py",
                file=sys.stderr,
            )
            return 1
        if mie_mismatch:
            return 1
        print("registry outputs in sync.")
        return 0

    for path, content in expected:
        if path in stale:
            with open(path, "w", encoding="utf-8", newline="") as fh:
                fh.write(content)
            print(f"wrote {_rel(path)}")
    if not stale:
        print("nothing to do; all derived files in sync.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
