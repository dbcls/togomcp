"""Public skills may point at MIE examples as `mie:<database>/<example id>`.

The skill then carries no SPARQL of its own, so the weekly MIE check covers its queries.
That only holds while the names resolve: renaming an example would otherwise leave the
skill sending agents to nothing, with no error anywhere.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

DATA = Path(__file__).resolve().parent.parent / "togo_mcp" / "data"
PUBLIC = DATA / "skills" / "public"
SKILL = PUBLIC / "research-article-analysis"
_REF = re.compile(r"`mie:([^`/]+)/([^`]+)`")


def _refs() -> list[tuple[str, str, str]]:
    found = {
        (str(p.relative_to(PUBLIC)), db, ex)
        for p in PUBLIC.rglob("*.md")
        for db, ex in _REF.findall(p.read_text(encoding="utf-8"))
        if not db.startswith("<")  # the notation's own definition
    }
    return sorted(found)


def _example_ids(db: str) -> set[str]:
    path = DATA / "mie" / f"{db}.yaml"
    assert path.is_file(), f"no MIE file for {db!r}"
    return {e["id"] for e in yaml.safe_load(path.read_text(encoding="utf-8"))["examples"]}


def test_there_are_references() -> None:
    # Guards the regex: a notation change would make the next test pass on nothing.
    assert len([r for r in _refs() if r[0].startswith(SKILL.name)]) >= 20


@pytest.mark.parametrize(("file", "db", "example"), _refs())
def test_reference_resolves(file: str, db: str, example: str) -> None:
    ids = _example_ids(db)
    assert example in ids, f"{file}: {db} has no example {example!r}; it has {sorted(ids)}"


def test_databases_in_tables_are_registered() -> None:
    # First-cell-free: every backticked lowercase name in a table's database column.
    text = (SKILL / "references" / "claim-types.md").read_text(encoding="utf-8")
    cells = [r.split("|")[2] for r in text.splitlines() if r.lstrip().startswith("| ")]
    named = {n for c in cells for n in re.findall(r"`([a-z0-9_]+)`", c)}
    mie = {p.stem for p in (DATA / "mie").glob("*.yaml")}
    assert {"chebi", "clinvar", "chembl", "bgee"} <= named
    assert named <= mie, named - mie


def test_skill_embeds_no_sparql() -> None:
    for p in SKILL.rglob("*.md"):
        text = p.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(PREFIX|SELECT|ASK|CONSTRUCT)\b", text, re.M), p.name
