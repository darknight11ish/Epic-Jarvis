#!/usr/bin/env python3
"""The core scorecard (tools/core_scorecard/) runs, and judges in its own
empty folder. REPORT ONLY: a failing CASE never fails this suite.

What is checked here is the ruler: the list of cases is well formed, a case's
process is walled into an empty settings folder, a restart case really is two
processes, and a broken case is "not run", never a pass. Then every case is
run once and its result is printed, so each CI run shows the scores.

    python3 backend/test_core_scorecard.py
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "tools" / "core_scorecard"
sys.path.insert(0, str(TOOL))
import cases  # noqa: E402
import scorecard  # noqa: E402

PASSED: list = []
FAILED: list = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def main() -> int:
    ids = [c["id"] for c in cases.CASES]
    check("about 30 cases, each with its own id", len(ids) >= 30 and len(set(ids)) == len(ids))
    check("every case is on a line of the plan's table, and every line has a case",
          {c["line"] for c in cases.CASES} == set(cases.LINES))

    env = scorecard.sandbox_env(Path("made-up-empty"),
                                base={"JARVIS_BACKEND": "a live folder", "HUD_TOKEN": "x",
                                      "HOME": "the real home", "PYTHONUSERBASE": "u"})
    check("a case's process never gets JARVIS_BACKEND or a token",
          "JARVIS_BACKEND" not in env and "HUD_TOKEN" not in env)
    check("every settings place is the empty folder",
          all(env[n] == "made-up-empty" for n in scorecard.FOLDERS))

    rows = [{"id": "x", "line": 1, "title": "t", "seen": "", "status": "not_run",
             "detail": "d"}]
    text = scorecard.page(rows, {"x": "pass"})
    check("the page says NOT RUN is not a pass, and what changed",
          "NOT RUN is not a pass" in text and "x: PASS -> NOT RUN" in text, text)

    broken = {"id": "no-such-case", "phases": [None]}
    check("a case that cannot run is not run, never passed",
          scorecard.run_case(broken)["status"] == "not_run")

    rows = scorecard.run_all()
    check("every case gave a result", [r["id"] for r in rows] == ids)
    judged = {r["id"]: r for r in rows if r["status"] != "not_run"}
    check("the machinery judges cases here (a two-process restart case among them)",
          {"thought-tags", "restart-lists"} <= set(judged),
          "; ".join(f"{r['id']}: {r['detail']}" for r in rows if r["status"] == "not_run")[:600])

    print("\nThe scores (report only - a FAIL here is a fault in Atlas, not in this suite):")
    for line in scorecard.page(rows, scorecard.read_baseline()).splitlines():
        print("  | " + line)

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
