"""`run_sparql` must not hand a client a result big enough to end its session.

2026-12-29: a query for two PDB entries returned 1,000,000 rows (162 MB) with no error,
because Virtuoso ignored its VALUES block. The client's session expired.
"""

from __future__ import annotations

import asyncio
import csv
import io

import pytest

from togo_mcp import rdf_portal
from togo_mcp.rdf_portal import _LARGE_RESULT_CHARS, _MAX_RESULT_CHARS, _limit_result
from togo_mcp.server import _sparql_extra_var

HEAD = '"s","l"\n'
ROW = '"http://ex.org/1","label"\n'
QUERY = "SELECT ?s ?l FROM <http://ex.org/g> WHERE { ?s ?p ?l }"


def _table(chars: int, row: str = ROW) -> str:
    return HEAD + row * (chars // len(row) + 1)


def _rows(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO("".join(x for x in text.splitlines(True) if not x.startswith("#")))))


def _run(monkeypatch, body: str) -> tuple[str, dict]:
    extra: dict = {}

    async def fake(*_a, **_k):
        return body

    async def call():
        _sparql_extra_var.set(extra)
        return await rdf_portal.run_sparql(sparql_query=QUERY, database="uniprot")

    monkeypatch.setattr(rdf_portal, "execute_sparql", fake)
    return asyncio.run(call()), extra


def test_ordinary_result_is_untouched(monkeypatch):
    body = _table(_LARGE_RESULT_CHARS // 2)
    out, extra = _run(monkeypatch, body)
    assert out == body and "large_result" not in extra


def test_large_result_is_whole_with_a_note(monkeypatch):
    body = _table(_LARGE_RESULT_CHARS)
    out, extra = _run(monkeypatch, body)
    assert out.startswith("# LARGE RESULT") and out.endswith(body)
    assert extra["large_result"] == "noted"


def test_oversized_result_is_a_small_sample_with_the_total(monkeypatch):
    body = _table(_MAX_RESULT_CHARS)
    out, extra = _run(monkeypatch, body)
    assert out.startswith("# TRUNCATED") and len(out) < 25_000
    assert f"{body.count(chr(10)) - 1:,} rows" in out
    assert "first 100 rows" in out and len(_rows(out)) == 101
    assert extra["large_result"] == "truncated"


@pytest.mark.parametrize("size", [_LARGE_RESULT_CHARS, _MAX_RESULT_CHARS])
def test_limits_are_inclusive(size):
    body = (HEAD + "x" * size)[: size - 1] + "\n"
    assert len(body) == size
    text, note = _limit_result(body)
    assert text == body and (note is None or note.startswith("# LARGE"))


def test_never_cuts_inside_a_quoted_value():
    row = '"a","line one\nline ""two""\nline three"\n'
    text, _ = _limit_result(_table(_MAX_RESULT_CHARS, row))
    rows = list(csv.reader(io.StringIO(text)))
    assert len(rows) == 101 and all(r == ["a", 'line one\nline "two"\nline three'] for r in rows[1:])


def test_one_giant_row():
    text, note = _limit_result(HEAD + '"a","' + "x" * _MAX_RESULT_CHARS + '"\n')
    assert text == HEAD and "first 0 rows" in note


def test_says_when_the_endpoint_cut_the_result_too():
    _, note = _limit_result(HEAD + '"a","label"\n' * 1_000_000)
    assert "stops at 1,000,000 rows" in note
    _, note = _limit_result(_table(_LARGE_RESULT_CHARS))
    assert "stops at" not in note
