"""The weekly MIE sweep must finish, and must say so when it does not.

2026-12-21 and -28: with one host down, every query to it waited out its full timeout, the job
hit GitHub's six-hour limit, and the step that files the issue never ran.
"""

import importlib.util
import os
import re
import shutil
import socket
import subprocess
import threading
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "mie-drift.yml"


@pytest.fixture(params=["check_mie_examples", "check_mie_gotchas"])
def checker(request):
    spec = importlib.util.spec_from_file_location(
        f"sweep_{request.param}", ROOT / "scripts" / f"{request.param}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # a fresh module, so _UNREACHABLE starts empty
    return mod


def _failure(result):
    """(is it a network failure, text) for either checker's return type."""
    if isinstance(result, tuple):
        return result[1].startswith("net"), result[1]
    return result.net_fail, result.detail


def test_dead_host_is_asked_once(checker, monkeypatch):
    with socket.socket() as s:  # a port nobody listens on
        s.bind(("127.0.0.1", 0))
        endpoint = f"http://127.0.0.1:{s.getsockname()[1]}/sparql"
    assert _failure(checker.run(endpoint, "ASK {}", 5))[0]

    def never(*_a, **_k):
        raise AssertionError("asked a host already known to be down")

    monkeypatch.setattr(checker.urllib.request, "urlopen", never)
    net, text = _failure(checker.run(endpoint, "ASK {}", 5))
    assert net and "skipped, host unreachable" in text


def test_connection_timeout_is_not_a_query_timeout(checker, monkeypatch):
    def cannot_connect(*_a, **_k):
        raise checker.urllib.error.URLError(TimeoutError("timed out"))

    monkeypatch.setattr(checker.urllib.request, "urlopen", cannot_connect)
    monkeypatch.setattr(checker, "_mark_if_unreachable", lambda *_a: None)
    assert _failure(checker.run("http://example.invalid/sparql", "ASK {}", 5))[0]


def test_slow_answer_does_not_mark_the_host_as_down(checker):
    with socket.create_server(("127.0.0.1", 0)) as server:
        conns = []
        threading.Thread(target=lambda: conns.append(server.accept()), daemon=True).start()
        result = checker.run(f"http://127.0.0.1:{server.getsockname()[1]}/sparql", "ASK {}", 0.5)
    assert not checker._UNREACHABLE
    if not isinstance(result, tuple):  # the gotcha checker: this is what `kind: error` claims
        assert result.query_error and not result.net_fail


# --- the workflow's sweep step, run with a stand-in for the checkers --------------------

STUB = r"""#!/bin/bash
echo "  ✓  one ok"
case "$MODE:$*" in
  hang:*gotchas*) echo "  ✗  two DRIFT: found before the hang"; exec sleep 30 ;;
  crash:*gotchas*) echo "Traceback: boom"; exit 1 ;;
esac
case "$*" in *gotchas*) h="MIE GOTCHA CHECK" ;; *) h="MIE EXAMPLE CHECK" ;; esac
echo "$h — summary of $*"
echo "UN-CHECKED FALSIFIABLE CLAIMS (heuristic)"; echo "  noise"
[ "$MODE" = drift ] && case "$*" in *joins*) exit 2 ;; *) exit 3 ;; esac
exit 0
"""


def _sweep(tmp_path, mode):
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["weekly-corpus"]["steps"]
    script = next(s["run"] for s in steps if s.get("id") == "sweep")
    script = script.replace('timeout "${minutes}m"', "timeout 1s" if mode == "hang" else "timeout 20s")
    (tmp_path / "python").write_text(STUB, encoding="utf-8")
    (tmp_path / "python").chmod(0o755)
    out = tmp_path / "out"
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "MODE": mode, "GITHUB_OUTPUT": str(out)}
    subprocess.run(["bash", "-e", "-c", script], cwd=tmp_path, env=env, check=True,
                   capture_output=True, timeout=60)
    return dict(line.split("=") for line in out.read_text().split()), (tmp_path / "report.md").read_text()


@pytest.mark.skipif(not (shutil.which("timeout") and shutil.which("bash")), reason="needs bash and timeout")
@pytest.mark.parametrize("mode, drift, incomplete", [
    ("clean", "0", "0"), ("drift", "8", "0"), ("hang", "0", "1"), ("crash", "0", "1")])
def test_sweep_step_reports_every_outcome(tmp_path, mode, drift, incomplete):
    out, report = _sweep(tmp_path, mode)
    assert out == {"drift": drift, "incomplete": incomplete}
    assert "noise" not in report and report.count("```") == 6
    assert report.count("CHECK — summary") == (2 if incomplete == "1" else 3)
    assert ("DID NOT FINISH" in report) == (incomplete == "1")
    if mode == "hang":
        assert "found before the hang" in report


def test_time_limits_leave_room_for_the_issue_step():
    text = WORKFLOW.read_text(encoding="utf-8")
    minutes = [int(m) for m in re.findall(r'^\s+check "[^"]+" (\d+) ', text, re.M)]
    assert len(minutes) == 3 and sum(minutes) <= 330  # the job is cancelled at 360
