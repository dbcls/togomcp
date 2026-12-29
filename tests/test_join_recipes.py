"""get_MIE_file(join_with=...) and the recipe files behind it (togo_mcp/data/joins)."""

import asyncio
import re
from pathlib import Path

import pytest
import yaml

from togo_mcp import rdf_portal, stats
from togo_mcp.server import CWD, JOINS_DIR, SPARQL_ENDPOINT

RECIPES = sorted(Path(JOINS_DIR).glob("*.yaml"))
GUIDE = CWD / "resources" / "usage_guide_v7" / "02_budgets_and_discovery.md"
# The point of a recipe is to be much shorter than two MIE files.
MAX_CHARS = 3_000
SPEC = CWD / "docs" / "join_recipe_spec.md"
REQUIRED = {"join", "date", "meaning", "route", "drops", "examples"}
OPTIONAL = {"transform", "other_routes"}


def _get(**kwargs) -> str:
    fn = getattr(rdf_portal.get_MIE_file, "fn", rdf_portal.get_MIE_file)
    return asyncio.run(fn(**kwargs))


def test_there_are_recipes():
    assert RECIPES


def test_spec_lists_the_same_keys_and_limit():
    text = SPEC.read_text(encoding="utf-8")
    rows = dict(re.findall(r"^\| `(\w+)` \| (yes|no) \|", text, re.M))
    assert rows == {k: "yes" for k in REQUIRED} | {k: "no" for k in OPTIONAL}
    assert f"at most {MAX_CHARS:,} characters" in text


@pytest.mark.parametrize("path", RECIPES, ids=lambda p: p.stem)
def test_recipe_is_well_formed(path):
    a, b = path.stem.split("--")
    assert a < b, "file name must be in alphabetical order, or the lookup misses it"
    assert {a, b} <= set(SPARQL_ENDPOINT)
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert doc["join"] == [a, b]
    for key in REQUIRED:
        assert doc.get(key), f"{key} is required"
    assert set(doc) <= REQUIRED | OPTIONAL, "see togo_mcp/data/docs/join_recipe_spec.md"
    # YAML turns an unquoted "x: y" list item into a mapping, which reads as garbage.
    for key in ("drops", "other_routes"):
        assert all(isinstance(item, str) for item in doc.get(key, [])), key
    for ex in doc["examples"]:
        assert ex["database"] in (a, b)
        assert ex["verified"]["date"]
        assert re.search(r"\b(FROM|GRAPH) <", ex["sparql"]), "pin the graph"


@pytest.mark.parametrize("path", RECIPES, ids=lambda p: p.stem)
def test_recipe_is_served_in_either_order_and_stays_short(path):
    a, b = path.stem.split("--")
    out = _get(database=a, join_with=b)
    assert out == _get(database=b, join_with=a)
    assert out.startswith(f"# VERIFIED JOIN RECIPE: {a} + {b} ")
    assert yaml.safe_load(out)["join"] == [a, b]
    assert len(out) <= MAX_CHARS


@pytest.mark.parametrize("path", RECIPES, ids=lambda p: p.stem)
def test_guide_and_parameter_name_every_pair(path):
    a, b = path.stem.split("--")
    assert f"`{a}`+`{b}`" in GUIDE.read_text(encoding="utf-8")
    assert f"{a}+{b}" in rdf_portal._join_pairs_text()


def test_unregistered_pair_says_so_without_claiming_an_error():
    out = _get(database="rhea", join_with="go")
    assert out.startswith("# NO VERIFIED JOIN RECIPE: go + rhea")
    assert "chembl+uniprot" in out


@pytest.mark.parametrize("bad", ["nope", "../mie/uniprot", "togoid"])
def test_unknown_database_is_a_readable_error(bad):
    for kwargs in ({"database": "uniprot", "join_with": bad}, {"database": bad, "join_with": "uniprot"}):
        out = _get(**kwargs)
        assert out.startswith("Error: Unknown database name") and bad in out


def test_same_database_twice_is_an_error():
    assert _get(database="uniprot", join_with="uniprot").startswith("Error: `database` and `join_with`")


def test_omitting_join_with_still_returns_the_mie():
    assert _get(database="uniprot").startswith("Content-type: application/yaml")


def test_stats_do_not_count_a_recipe_as_an_mie_read():
    rec = {"tool": "get_MIE_file", "args": {"database": "chembl", "join_with": "uniprot"}}
    assert stats.call_kind(rec) == "other"
