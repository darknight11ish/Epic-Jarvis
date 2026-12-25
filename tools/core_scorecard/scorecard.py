#!/usr/bin/env python3
"""The core scorecard: made-up pass/fail cases for Atlas's basics. REPORT ONLY.

    py -3 tools/core_scorecard/scorecard.py                  # one page, on screen
    py -3 tools/core_scorecard/scorecard.py --out page.txt   # and in a file
    py -3 tools/core_scorecard/scorecard.py --case history-quick
    py -3 tools/core_scorecard/scorecard.py --write-baseline # record today's results

No model, no network, no graphics card, and it never touches the owner's
Atlas: every case runs in its own process, with its own empty settings folder
and JARVIS_BACKEND cleared, against the code in THIS checkout (not the
installed server - tools/check_installed_matches.py is for that).

The exit code is 0 whatever the scores are: a failing case blocks nothing.
It is 1 only when the scorecard itself could not run.

`baseline.json` beside this file is the first scores. The page says which
cases changed since.

NOT HERE YET: a run with the real model. The owner allowed one (at night,
with temporary settings, after being told first); it is not built.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASELINE = HERE / "baseline.json"
MARK = "SCORECARD-RESULT "
FOLDERS = ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR", "OPENJARVIS_HOME", "JARVIS_HOME",
           "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA")
WORDS = {"pass": "PASS", "fail": "FAIL", "not_run": "NOT RUN"}


def sandbox_env(folder: Path, base=None, compiled: Path = None) -> dict:
    """The environment one case runs in: every place Atlas keeps things is
    the empty `folder`. `compiled`: where Python may keep compiled code, shared
    by one run's cases so each does not compile Atlas again."""
    env = dict(os.environ if base is None else base)
    # So installed Python packages are still found with APPDATA moved.
    if not env.get("PYTHONUSERBASE"):
        import site
        env["PYTHONUSERBASE"] = site.getuserbase()
    for name in ("JARVIS_BACKEND", "JARVIS_FRAMEWORK_TOML", "HUD_TOKEN",
                 "OPENJARVIS_API_KEY", "OLLAMA_URL", "OLLAMA_HOST"):
        env.pop(name, None)
    for name in FOLDERS:
        env[name] = str(folder)
    env.update(JARVIS_SCORECARD_SANDBOX=str(folder), JARVIS_LOG_DIR=str(folder / "logs"),
               HF_HUB_OFFLINE="1", GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never",
               PYTHONIOENCODING="utf-8", PYTHONPYCACHEPREFIX=str(compiled or folder / "pyc"))
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    return env


def run_phase(case_id: str, phase: int) -> None:
    """In the child process."""
    sys.path.insert(0, str(HERE))
    import cases
    import world
    case = next(c for c in cases.CASES if c["id"] == case_id)
    try:
        got = case["phases"][phase](world.World())
        if got is None:
            out = {"status": "next", "detail": ""}
        else:
            out = {"status": "pass" if got[0] else "fail", "detail": str(got[1])}
    except world.NotRun as exc:
        out = {"status": "not_run", "detail": str(exc)}
    except Exception as exc:                                   # noqa: BLE001
        out = {"status": "not_run", "detail": f"the case broke: {type(exc).__name__}: {exc}"}
    print(MARK + json.dumps(out), flush=True)


def run_case(case: dict, compiled: Path = None, timeout: float = 180.0) -> dict:
    with tempfile.TemporaryDirectory(prefix="atlas-scorecard-",
                                     ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp).resolve()
        got = {"status": "not_run", "detail": "no phase ran"}
        for phase in range(len(case["phases"])):
            try:
                proc = subprocess.run(
                    [sys.executable, str(HERE / "scorecard.py"), "--child", case["id"], str(phase)],
                    cwd=str(folder), env=sandbox_env(folder, compiled=compiled), timeout=timeout,
                    capture_output=True, encoding="utf-8", errors="replace",
                    stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                return {"status": "not_run", "detail": f"took over {timeout:.0f} s"}
            line = next((x for x in reversed(proc.stdout.splitlines())
                         if x.startswith(MARK)), None)
            if line is None:
                tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:]
                return {"status": "not_run", "detail": f"no result: {tail}"}
            got = json.loads(line[len(MARK):])
            if got["status"] != "next":
                break
    if got["status"] == "next":
        got = {"status": "not_run", "detail": "the last phase judged nothing"}
    return got


def run_all(only=None, say=None) -> list:
    sys.path.insert(0, str(HERE))
    import cases
    wanted = [c for c in cases.CASES if not only or c["id"] in only]

    def one(case):
        started = time.time()
        got = run_case(case, compiled)
        row = {"id": case["id"], "line": case["line"], "title": case["title"],
               "seen": case["seen"], "status": got["status"], "detail": got["detail"],
               "seconds": round(time.time() - started, 1)}
        if say:
            say(f"  {WORDS[row['status']]:<8}{row['id']}  ({row['seconds']} s)")
        return row

    with tempfile.TemporaryDirectory(prefix="atlas-scorecard-pyc-",
                                     ignore_cleanup_errors=True) as tmp:
        compiled = Path(tmp).resolve()
        workers = max(1, min(6, (os.cpu_count() or 2) // 2))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(one, wanted))


def page(rows: list, baseline: dict) -> str:
    sys.path.insert(0, str(HERE))
    import cases
    count = lambda rs, s: sum(1 for r in rs if r["status"] == s)     # noqa: E731
    out = ["ATLAS CORE SCORECARD (pretend model, report only)", "",
           f"Cases: {len(rows)}. Passed: {count(rows, 'pass')}. Failed: {count(rows, 'fail')}. "
           f"Not run: {count(rows, 'not_run')}. NOT RUN is not a pass.", "", "By line"]
    for number, name in cases.LINES.items():
        mine = [r for r in rows if r["line"] == number]
        if mine:
            extra = f", not run: {count(mine, 'not_run')}" if count(mine, "not_run") else ""
            out.append(f"  {number:>2}. {name:<34} passed {count(mine, 'pass')} of "
                       f"{len(mine)}{extra}")
    for number, name in cases.LINES.items():
        mine = [r for r in rows if r["line"] == number]
        if not mine:
            continue
        out += ["", f"{number}. {name}"]
        for r in mine:
            out.append(f"  {WORDS[r['status']]:<8}{r['title']}  [{r['id']}]")
            if r["status"] != "pass":
                out.append(f"          happened: {' '.join(r['detail'].split())[:300]}")
                if r["seen"]:
                    out.append(f"          field test: {r['seen']}")
    changed = [f"  {r['id']}: {WORDS.get(baseline[r['id']], baseline[r['id']])} -> "
               f"{WORDS[r['status']]}" for r in rows
               if r["id"] in baseline and baseline[r["id"]] != r["status"]]
    new = [r["id"] for r in rows if r["id"] not in baseline]
    out += ["", "Changed since the first scores"]
    out += changed or ["  nothing"]
    if new:
        out.append("  new cases, no first score: " + ", ".join(new))
    return "\n".join(out) + "\n"


def read_baseline() -> dict:
    try:
        return json.loads(BASELINE.read_text(encoding="utf-8"))["results"]
    except (OSError, ValueError, KeyError):
        return {}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--child"]:
        run_phase(argv[1], int(argv[2]))
        return 0
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--case", action="append", help="only this case (may be repeated)")
    ap.add_argument("--out", help="also write the page to this file")
    ap.add_argument("--write-baseline", action="store_true",
                    help="record these results as the first scores")
    args = ap.parse_args(argv)
    if args.write_baseline and args.case:
        ap.error("--write-baseline records every case; leave --case out")
    rows = run_all(args.case, say=lambda s: print(s, file=sys.stderr, flush=True))
    if not rows:
        print("No such case.")
        return 1
    text = page(rows, read_baseline())
    if args.write_baseline:
        BASELINE.write_text(json.dumps(
            {"results": {r["id"]: r["status"] for r in rows}}, indent=1) + "\n",
            encoding="utf-8", newline="\n")
    sys.stdout.reconfigure(errors="replace")
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
    return 0 if any(r["status"] != "not_run" for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
