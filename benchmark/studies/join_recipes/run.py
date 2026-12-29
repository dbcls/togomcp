#!/usr/bin/env python3
"""Does get_MIE_file(join_with=...) help? Two arms, same questions, same time.

    base  commit 0201515 without the recipes, the join_with parameter and the guide text on it
    join  commit 0201515

Both have the corrected chembl, uniprot and pdb MIEs, so the difference is join_with alone.

    python run.py --dry-run                      build and boot both arms, check them; free
    python run.py --arms base --traps --reps 2   the pilot; needs ANTHROPIC_API_KEY, costs money
    python run.py --reps 3                       the full comparison
    python run.py --score results/<run>          re-score a run; free

Answers are scored by exact match (questions.yaml), so no judge model is used. Read the
answers scored as wrong before reporting: the match cannot see a correct answer worded oddly.
"""
import argparse, asyncio, csv, datetime, io, json, os, re, shutil, subprocess, sys, tarfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SCRIPTS = REPO / "benchmark" / "scripts"
sys.path.insert(0, str(REPO / ".claude" / "skills" / "benchmark-runner" / "scripts"))
from run_benchmark import DEFAULT_BASE_CONFIG, PRICING, SERVE, tool_counts, wait_ready  # noqa: E402

COMMIT, BEFORE = "0201515", "b5f5f2b"
PORTS = {"base": 8131, "join": 8132}
GUIDE = "togo_mcp/data/resources/usage_guide_v7/02_budgets_and_discovery.md"
RECIPE_CALL = 'get_MIE_file(database=\\"pdb\\", join_with=\\"uniprot\\")'
PDB_EDITS = [
    (f"Start from UniProt instead: {RECIPE_CALL} has the verified queries.", "Start from UniProt instead."),
    (f"to join with UniProt records use {RECIPE_CALL}", "to join with UniProt records start from UniProt"),
]


def git(*a) -> bytes:
    return subprocess.check_output(["git", "-C", str(REPO), *a])


def build(arm: str, dest: Path) -> None:
    dest.mkdir(parents=True)
    tarfile.open(fileobj=io.BytesIO(git("archive", COMMIT, "togo_mcp"))).extractall(dest, filter="data")
    if arm == "join":
        return
    shutil.rmtree(dest / "togo_mcp/data/joins")
    for f in ("togo_mcp/rdf_portal.py", "togo_mcp/server.py", "togo_mcp/stats.py", GUIDE):
        (dest / f).write_bytes(git("show", f"{BEFORE}:{f}"))
    # The pdb MIE keeps its warning and loses only the pointer to the recipe.
    pdb = dest / "togo_mcp/data/mie/pdb.yaml"
    text = pdb.read_text(encoding="utf-8")
    for old, new in PDB_EDITS:
        if text.count(old) != 1:
            raise SystemExit(f"pdb.yaml: expected one match for {old!r}")
        text = text.replace(old, new)
    yaml.safe_load(text)
    pdb.write_text(text, encoding="utf-8")
    left = [str(p) for p in (dest / "togo_mcp").rglob("*")
            if p.is_file() and b"join_with" in p.read_bytes()]
    if left:
        raise SystemExit(f"base arm still mentions join_with: {left}")


def serve(arm: str, src: Path, out: Path) -> subprocess.Popen:
    env = {k: v for k, v in os.environ.items() if k not in ("TOGOMCP_DIR", "TOGOMCP_MIE_DIR")}
    env.update(PYTHONPATH=str(src), ABLATION_PORT=str(PORTS[arm]),
               TOGOMCP_QUERY_LOG=str(out / "toolcalls.jsonl"))
    p = subprocess.Popen([sys.executable, str(SERVE)], env=env, cwd=str(src),
                         stdout=(out / "server.log").open("w"), stderr=subprocess.STDOUT)
    if not wait_ready(PORTS[arm], p):
        p.kill()
        raise SystemExit(f"{arm}: server did not start; see {out / 'server.log'}")
    return p


async def check(arm: str) -> None:
    """The arm serves what it should, seen through a real client."""
    from fastmcp import Client
    async with Client(f"http://127.0.0.1:{PORTS[arm]}/mcp") as c:
        tool = next(t for t in await c.list_tools() if t.name == "get_MIE_file")
        schema = tool.input_schema
        has_param = "join_with" in schema["properties"]
        guide = "join_with" in str((await c.call_tool("TogoMCP_Usage_Guide", {})).content)
        pdb = str((await c.call_tool("get_MIE_file", {"database": "pdb"})).content)
        recipe = has_param and "VERIFIED JOIN RECIPE" in str((await c.call_tool(
            "get_MIE_file", {"database": "uniprot", "join_with": "pdb"})).content)
    want = arm == "join"
    if (has_param, guide, "join_with" in pdb, recipe) != (want,) * 4 or "P61626" not in pdb:
        raise SystemExit(f"{arm}: wrong server content: param={has_param} guide={guide} "
                         f"pdb={'join_with' in pdb} recipe={recipe} fixed_pdb={'P61626' in pdb}")
    print(f"{arm}: OK (join_with in schema, guide, pdb MIE, recipe served: {want}; corrected pdb MIE: True)")


def is_right(q: dict, answer: str) -> bool:
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", answer).upper()
    has = lambda s: re.search(rf"(?<![A-Z0-9]){re.escape(str(s).upper())}(?![A-Z0-9])", text)
    return all(has(s) for s in q["expect"])


def score(run: Path, questions: list[dict]) -> None:
    by_id, rows = {q["id"]: q for q in questions}, []
    for f in sorted(run.glob("*/answers-v*.csv")):
        for r in csv.DictReader(f.open(encoding="utf-8")):
            q, tools = by_id[r["question_id"]], [t for t in r["tools_used"].split(", ") if t]
            ok = r["togomcp_success"] == "True"
            rows.append({"arm": f.parent.name, "file": f.stem, "id": q["id"], "trap": q["trap"],
                         "right": is_right(q, r["togomcp_answer"]) if ok else None,
                         "calls": len(tools), "tokens": int(r["togomcp_total_input_tokens"]),
                         "usd": float(r["total_cost_usd"]), "answer": r["togomcp_answer"]})
    lines = ["| arm | questions | right | failed runs | calls | input tokens | join_with calls |",
             "|---|---|---:|---:|---:|---:|---:|"]
    for arm in sorted({r["arm"] for r in rows}):
        log = run / arm / "toolcalls.jsonl"
        joins = sum('"join_with"' in ln for ln in log.read_text().splitlines()) if log.exists() else 0
        for trap in (True, False):
            s = [r for r in rows if r["arm"] == arm and r["trap"] is trap]
            done = [r for r in s if r["right"] is not None]
            if done:
                mean = lambda k: sum(r[k] for r in done) / len(done)
                lines.append(f"| {arm} | {'trap' if trap else 'plain'} | {sum(r['right'] for r in done)}/{len(done)} "
                             f"| {len(s) - len(done)} | {mean('calls'):.1f} | {mean('tokens'):,.0f} | {joins} (arm) |")
    lines += ["", f"Cost: ${sum(r['usd'] for r in rows):.2f}", "", "## Scored as wrong", ""]
    lines += [f"- **{r['arm']} {r['file']} {r['id']}**: {' '.join(r['answer'].split())[:600]}"
              for r in rows if r["right"] is False]
    (run / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arms", default="base,join")
    ap.add_argument("--traps", action="store_true", help="trap questions only")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--score", type=Path)
    a = ap.parse_args()
    questions = yaml.safe_load((HERE / "questions.yaml").read_text(encoding="utf-8"))
    if a.score:
        return score(a.score, questions)
    if not a.dry_run and not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("ANTHROPIC_API_KEY is required")
    arms = a.arms.split(",")
    chosen = [q for q in questions if q["trap"] or not a.traps]
    run = HERE / "results" / datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S")
    run.mkdir(parents=True)
    qfile = run / "questions.yaml"
    qfile.write_text(yaml.safe_dump(chosen, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(f"{len(chosen)} questions x {a.reps} x {arms} = {len(chosen) * a.reps * len(arms)} cells -> {run}")
    servers = []
    try:
        for arm in arms:
            out = run / arm
            out.mkdir()
            build(arm, out / "src")
            servers.append(serve(arm, out / "src", out))
            asyncio.run(check(arm))
            os.truncate(out / "toolcalls.jsonl", 0)  # drop the check's own calls
        if a.dry_run:
            print("DRY-RUN OK")
            return
        for r in range(1, a.reps + 1):       # arms run side by side, so upstream drift hits both
            procs = []
            for arm in arms:
                out = run / arm
                cfg = yaml.safe_load(Path(DEFAULT_BASE_CONFIG).read_text(encoding="utf-8"))
                price = PRICING[a.model]
                cfg.update(model=a.model, strict_isolation=True, claude_config_dir=str(out / "claude-config"),
                           pricing={"input_per_million": price[0], "output_per_million": price[1]})
                cfg["mcp_servers"]["togomcp"] = {"type": "http", "url": f"http://127.0.0.1:{PORTS[arm]}/mcp"}
                (out / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))
                procs.append(subprocess.Popen(
                    [sys.executable, str(SCRIPTS / "automated_test_runner.py"), str(qfile), "-c",
                     str(out / "config.yaml"), "--model", a.model, "-o", str(out / f"answers-v{r}.csv")],
                    cwd=str(out), stdout=(out / f"runner-v{r}.log").open("w"), stderr=subprocess.STDOUT))
            if any([p.wait() for p in procs]):
                raise SystemExit(f"a runner failed in replicate {r}; see runner-v{r}.log")
    finally:
        for p in servers:
            p.terminate()
            p.wait(timeout=15)
        if a.dry_run and sys.exc_info()[0] is None:
            shutil.rmtree(run)
    for arm in arms:
        if not tool_counts(run / arm / "toolcalls.jsonl")[0].get("get_MIE_file"):
            raise SystemExit(f"{arm}: get_MIE_file never ran; do not use this run")
        for d in (run / arm / "claude-config" / "projects").glob("*"):
            subprocess.run([sys.executable, str(SCRIPTS / "audit_transcripts.py"), "--dir", str(d),
                            "--out", str(run / arm / "transcript_audit.md")], check=True)
    score(run, questions)


if __name__ == "__main__":
    main()
