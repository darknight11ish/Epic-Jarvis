"""jarvis_fix_loop.py - the careful loop around Atlas's own fix jobs.

THE OWNER'S ASK (2026-12-30): Atlas should do most of its own fixes, with only
occasional cloud help. The plan borrows from Aider and little-coder: small
exact edits, a syntax check before anything is written, the repository's
checks, the exact error fed back, and a stop after three tries.

What lives here, all of it local (no network, no model, no card):

  * `edit_problem`    why a change may not be written: a whole-file rewrite of
                      a long file, or Python/JSON that no longer parses.
  * `NOTEBOOK`        what Atlas reads at the start of every job in its own
                      repository: how to test, and the known traps. It is text
                      in this installed file on purpose - a pull request's copy
                      cannot rewrite what Atlas is told.
  * the trial record  one row per job (`fix-trials.json`): how many times the
                      checks ran, and whether they passed or Atlas gave up.
                      `python jarvis_fix_loop.py` prints it; "how are your
                      fixes going" answers from it in both apps.

A "job" is one pull request (or one new branch) starting from one commit, so a
new commit from anyone starts a new job with three fresh tries.

Standard library only.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

#: Failed check runs one job may have before Atlas stops.
MAX_FAILS = 3
#: An existing file longer than this is changed with exact edits only.
WHOLE_FILE_LINES = 150
#: Rows the record keeps (the oldest fall off).
KEEP = 500

RECORD_NAME = "fix-trials.json"
_LOCK = threading.Lock()

NOTEBOOK = """ATLAS PROJECT NOTEBOOK (read this before you change anything)
How to work:
1. "search" for the place, then "read" only those lines. Never read a whole long file.
2. Change with "edit" (exact old_text to new_text), one small step at a time.
3. Run "check" after your change. Read the exact error and fix that, not a guess.
4. After three failed checks, stop and tell the owner.
How to test:
- Backend tests are backend/test_<module>.py, run as: python -B backend/test_x.py
- Add a NEW test file or new cases for your fix; name it in check's "tests".
- Desktop (JavaScript, Rust) and phone (Kotlin) tests do NOT run in the box:
  say so plainly when a change touches them.
Known traps:
- A file under backend/ has a twin under jarvis-backend/. Change both the same way.
- A user-visible change needs ONE new file changelog.d/YYYY-MM-DD-name.md with one
  bullet. Never edit CHANGELOG.md or docs/DECISIONS.md.
- A new module must be added to SHIPPED in backend/_where.py (which you may not
  edit): ask the owner instead of adding a module.
- jarvis_quick.py is very long and the order of its patterns matters: a new
  sentence must not steal one another lane already answers.
- "Not run" or NOT-RUN is never a pass. Do not claim a test ran if it did not.
- Some files you may never change (the gate, rules, approvals, locked box, cloud
  review, checks, CI, CLAUDE.md). If a fix needs one, stop and say so."""


def notebook(repo: str) -> str:
    """The notebook for Atlas's own repository, or "" for anyone else's."""
    try:
        import jarvis_github as GH
        own = str(GH.OWN_REPO).casefold()
    except Exception:                                    # noqa: BLE001
        return ""
    return NOTEBOOK if str(repo or "").casefold() == own else ""


def edit_problem(rel: str, before: str, after: str, *, exists: bool,
                 whole_file: bool) -> str:
    """Why this change is not written, or "". Nothing is ever executed."""
    if whole_file and exists and len(before.splitlines()) > WHOLE_FILE_LINES:
        return (f"{rel} is longer than {WHOLE_FILE_LINES} lines, so Atlas does "
                "not rewrite the whole file. Send `edits` instead: the exact "
                "words to replace and the words to put there.")
    low = str(rel).lower()
    if low.endswith(".py"):
        check = _python_error
    elif low.endswith(".json"):
        check = _json_error
    else:
        return ""
    why = check(after)
    # A file that was already broken may be changed a piece at a time.
    if why and (not exists or not check(before)):
        return (f"That change would leave {rel} unreadable ({why}). Fix the "
                "change and send it again.")
    return ""


def _python_error(text: str) -> str:
    try:
        compile(text, "<file>", "exec", dont_inherit=True)
    except SyntaxError as exc:
        line = (exc.text or "").strip()[:120]
        return f"line {exc.lineno}: {exc.msg}" + (f": {line}" if line else "")
    except (ValueError, RecursionError, MemoryError) as exc:
        return type(exc).__name__
    return ""


def _json_error(text: str) -> str:
    try:
        json.loads(text)
    except ValueError as exc:
        return str(exc)[:160]
    except RecursionError:
        return "nested too deeply"
    return ""


# --------------------------------------------------------------------------
#   The trial record
# --------------------------------------------------------------------------

def record_path() -> Path:
    try:
        import jarvis_framework
        base = getattr(jarvis_framework, "CONFIG_DIR", None)
    except Exception:                                    # noqa: BLE001
        base = None
    base = base or os.environ.get("OPENJARVIS_CONFIG_DIR") \
        or os.environ.get("JARVIS_CONFIG_DIR") or os.path.expanduser("~/.openjarvis")
    return Path(base) / RECORD_NAME


def job_key(repo: str, what: str, start: str) -> str:
    return f"{str(repo).casefold()}#{what}@{str(start)[:12].lower()}"


def _load() -> dict:
    try:
        data = json.loads(record_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(data: dict) -> None:
    path = record_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=".fix-trials-", dir=str(path.parent))
    with os.fdopen(handle, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)
    os.replace(name, path)


def job(key: str) -> dict:
    with _LOCK:
        row = _load().get(key)
    return dict(row) if isinstance(row, dict) else {}


def out_of_tries(key: str) -> bool:
    row = job(key)
    return int(row.get("fails") or 0) >= MAX_FAILS and row.get("result") != "passed"


def record_check(key: str, repo: str, what: str, verdict: str) -> dict:
    """One check run's outcome. "not-run" proves nothing, so it is not a try.
    A record that cannot be written never stops the checks' own answer."""
    if verdict not in ("pass", "fail"):
        return job(key)
    with _LOCK:
        data = _load()
        row = data.pop(key, None)
        row = dict(row) if isinstance(row, dict) else {
            "repo": str(repo), "job": str(what), "tries": 0, "fails": 0,
            "started": time.time()}
        row["tries"] = int(row.get("tries") or 0) + 1
        row["fails"] = int(row.get("fails") or 0) + (verdict == "fail")
        row["result"] = ("passed" if verdict == "pass" else
                         "failed" if row["fails"] >= MAX_FAILS else "open")
        row["at"] = time.time()
        data[key] = row
        while len(data) > KEEP:
            data.pop(next(iter(data)))
        try:
            _save(data)
        except OSError:
            pass
    return dict(row)


def stop_words(repo: str, number: str) -> str:
    """What the model is told when a job is out of tries, with the only cloud
    help the owner's rules already allow: a DeepSeek review of one of this
    project's pull requests, asked for by number, on its own card."""
    said = (f"The checks have failed {MAX_FAILS} times on this job, so Atlas "
            "stops here. Do not write or check again; tell the owner plainly "
            "what failed.")
    try:
        import jarvis_github as GH
        import jarvis_cloud_review as CR
        own = str(repo or "").casefold() == str(GH.OWN_REPO).casefold()
        if not (own and str(number or "").strip()):
            return said + " Nothing from this job can go to the cloud."
        off = CR.own_repo_route_on()
    except Exception:                                    # noqa: BLE001
        return said
    if off:
        return said + f" Cloud help is not available: {off}"
    return said + (f' Offer cloud help: the owner can say "have DeepSeek review PR '
                   f'{number}". A card shows every word first. It reads the pull '
                   "request as it is on GitHub, not this PC's copy, so these "
                   "unsent tries are not in it.")


def summary(limit: int = 8) -> str:
    with _LOCK:
        rows = [r for r in _load().values() if isinstance(r, dict)]
    if not rows:
        return "No fix job has run its checks yet, so there is nothing to count."
    passed = sum(1 for r in rows if r.get("result") == "passed")
    failed = sum(1 for r in rows if r.get("result") == "failed")
    rows.sort(key=lambda r: r.get("at") or 0, reverse=True)
    words = {"passed": "checks passed", "failed": "gave up",
             "open": "still being worked on"}
    lines = [f"{len(rows)} fix job(s): {passed} passed their checks, {failed} gave "
             f"up after {MAX_FAILS} failures, {len(rows) - passed - failed} not "
             "finished. Passing the checks on this PC is not the same as merged."]
    for r in rows[:limit]:
        day = time.strftime("%d %b", time.localtime(r.get("at") or 0))
        lines.append(f"- {day}, {r.get('repo')} {r.get('job')}: "
                     f"{words.get(r.get('result'), '?')}, {r.get('tries')} "
                     "check run(s)")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.stdout.write(summary(limit=KEEP) + "\n")
