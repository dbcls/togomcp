"""Drift guard: the committed Database Catalog guide part must match the generator.

The catalog (`usage_guide_v7/02b_database_catalog.md`) is generated from every
MIE `discovery:` block by `scripts/generate_usage_guide_catalog.py`. If a
database is added, removed, or re-described and the catalog is not regenerated,
the served Usage Guide silently goes stale. This test fails on that drift.

Fix on failure: `python scripts/generate_usage_guide_catalog.py`
"""
import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
GEN_PATH = REPO_ROOT / "scripts" / "generate_usage_guide_catalog.py"


def _load_generator():
    spec = importlib.util.spec_from_file_location("gen_catalog", GEN_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_catalog_matches_generator():
    gen = _load_generator()
    expected = gen.build() + "\n"
    committed = gen.OUT_FILE.read_text(encoding="utf-8")
    assert committed == expected, (
        "Database Catalog is out of sync with the MIE discovery blocks. "
        "Run: python scripts/generate_usage_guide_catalog.py"
    )


def test_full_catalog_reference_matches_generator():
    """The on-demand full catalog is generated from the same records as the compact
    one in the core; a stale reference file is served to fewer clients, not to none."""
    gen = _load_generator()
    expected = gen.build_full() + "\n"
    committed = gen.FULL_CATALOG.read_text(encoding="utf-8")
    assert committed == expected, (
        "references/database-catalog.md is out of sync with the generator. "
        "Run: python scripts/generate_usage_guide_catalog.py"
    )


def test_full_catalog_is_hidden_from_the_core_glob():
    gen = _load_generator()
    assert gen.FULL_CATALOG.parent.name == "references"
    assert gen.FULL_CATALOG.name not in {p.name for p in gen.OUT_FILE.parent.glob("*.md")}


def test_compact_rows_are_one_short_line_per_database():
    """One line per database — key and registry summary — is what keeps the core
    under its budget as databases are added (~50 chars a row; the pre-2.37 rows
    with description and keywords were ~230 and filled the core at 58 databases).
    Descriptions and keywords live in the MIE and the full reference catalog."""
    gen = _load_generator()
    records = gen.load_records()
    # Only the rows under "What each holds": the category index above it uses the
    # same `- **name** — ` shape, and `taxonomy` is both a category and a database.
    text = gen.build()
    assert "**What each holds**" in text
    db_part = text.split("**What each holds**", 1)[1]
    rows = [line for line in db_part.splitlines() if line.startswith("- **") and " — " in line]
    by_key = {r.split("**")[1]: r for r in rows}
    assert set(by_key) >= {r["database"] for r in records}
    for r in records:
        assert by_key[r["database"]] == f"- **{r['database']}** — {r['summary']}"
    assert max(len(by_key[r["database"]]) for r in records) < 100


def test_local_only_parts_match_generator():
    """The conditionally-served parts drift exactly as easily as the catalog.

    `local_only/kegg.md` is served only where the `kegg_*` tools are mounted, so a
    stale copy is invisible on the HTTP server and would be caught by nobody.
    """
    gen = _load_generator()
    expected = gen.build_local_only() + "\n"
    committed = gen.LOCAL_ONLY_KEGG.read_text(encoding="utf-8")
    assert committed == expected, (
        "local_only/kegg.md is out of sync. "
        "Run: python scripts/generate_usage_guide_catalog.py"
    )


def test_local_only_parts_are_hidden_from_the_top_level_guide_glob():
    """The guide assembles `sorted(glob("*.md"))` over the guide dir's TOP level.

    Keeping the conditional parts in a subdirectory is what makes it impossible to
    serve them by accident to a client that lacks the tools — if one ever moved up
    a level, every HTTP client would silently start receiving it.
    """
    gen = _load_generator()
    top_level = {p.name for p in gen.OUT_FILE.parent.glob("*.md")}
    assert gen.LOCAL_ONLY_KEGG.name not in top_level
    assert gen.LOCAL_ONLY_KEGG.parent.name == "local_only"


def test_catalog_covers_every_served_database():
    """Every served MIE must appear as a catalog row — the retired discovery
    trio's list_databases contract."""
    gen = _load_generator()
    dbs = {r["database"] for r in gen.load_records()}
    catalog = gen.OUT_FILE.read_text(encoding="utf-8")
    missing = [db for db in dbs if f"**{db}**" not in catalog]
    assert not missing, f"databases absent from the catalog: {missing}"
