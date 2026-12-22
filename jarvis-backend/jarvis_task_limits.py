"""jarvis_task_limits.py - what Atlas expects of a coding task, and what it proved.

THE OWNER'S ASK (2026-12-21). Atlas should know and SAY its limits: before a fix,
what it expects to manage and what is beyond the local model; after it, what a
check really verified, what nothing verified, and how sure it is. It never claims
success without a passing check.

Plain arithmetic, no model call, no network. A model's own opinion of its work is
never used: the words come from the size of the task, this PC's own record of past
fix tries, and the check table the fix copy produced.

THE RECORD (`task-records.jsonl`) holds one line per fix try: the failing check
names, the task's size, how the try ended ("pushed", "no-push", "timeout",
"error"), how long it took and, once GitHub has answered, whether CI passed on the
pushed commit. No code, no titles, no file names.

THE THRESHOLDS below are rules of thumb, not measurements, and every statement
that rests on them says it is a guess.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Iterable, Optional

RECORDS_NAME = "task-records.jsonl"
KEEP = 500
#: Fewer past tries of the same kind than this is too few to judge from.
ENOUGH = 3
#: Above either of these, one local try is not expected to be enough.
BIG_FILES = 8
BIG_LINES = 800
#: The required CI checks the fix copy's check stage cannot run here at all.
NOT_RUNNABLE_HERE = ("rust", "frontend", "backend-windows", "credential-manager",
                     "powershell-5", "phone-unit-tests")

CLOUD_WORDS = ("If it matters, ask me for a cloud review: it shows you a card "
               "first, and nothing goes to the cloud unless you approve it.")

_LOCK = threading.Lock()


def records_path() -> Path:
    env = os.environ.get("JARVIS_TASK_RECORDS_DIR") or os.environ.get(
        "JARVIS_PR_WORKER_DIR")
    if env:
        return Path(env) / RECORDS_NAME
    try:
        import jarvis_framework
        if getattr(jarvis_framework, "CONFIG_DIR", None):
            return Path(jarvis_framework.CONFIG_DIR) / RECORDS_NAME
    except Exception:                                    # noqa: BLE001
        pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    base = Path(env) if env else Path(os.path.expanduser("~/.openjarvis"))
    return base / RECORDS_NAME


def load() -> list:
    try:
        lines = records_path().read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError):
        return []
    out = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def _save(rows: list) -> None:
    path = records_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text("".join(json.dumps(r) + "\n" for r in rows[-KEEP:]),
                       encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass                      # a lost record only makes the next guess a guess


def record(*, number, failing: Iterable, files: int, lines: int, outcome: str,
           seconds: float = 0.0, pushed_sha: str = "") -> None:
    with _LOCK:
        rows = load()
        rows.append({"at": time.time(), "number": int(number or 0),
                     "failing": sorted(str(n) for n in (failing or ())),
                     "files": int(files or 0), "lines": int(lines or 0),
                     "outcome": str(outcome), "seconds": round(float(seconds), 1),
                     "pushed_sha": str(pushed_sha or ""), "ci": ""})
        _save(rows)


def note_ci(number, sha: str, word: str) -> None:
    """GitHub's answer for a commit Atlas pushed: "ready"/"merged" or "failing"."""
    said = {"ready": "passed", "merged": "passed", "failing": "failed"}.get(word)
    if not said or not sha:
        return
    with _LOCK:
        rows = load()
        changed = False
        for row in rows:
            if (row.get("number") == int(number or 0) and not row.get("ci")
                    and row.get("pushed_sha")
                    and str(sha).startswith(str(row["pushed_sha"]))):
                row["ci"] = said
                changed = True
        if changed:
            _save(rows)


def size_of(doc: Optional[dict]) -> tuple:
    """(changed files, added + removed lines) from a pull request's own answer."""
    def number(key: str) -> int:
        try:
            return max(0, int((doc or {}).get(key) or 0))
        except (TypeError, ValueError):
            return 0
    return number("changed_files"), number("additions") + number("deletions")


def history_words(failing: Iterable) -> str:
    """What this PC's past fix tries at the same failing checks really did."""
    wanted = set(str(n) for n in (failing or ()))
    same = [r for r in load() if wanted & set(r.get("failing") or ())]
    if len(same) < ENOUGH:
        have = f"only {len(same)}" if same else "no"
        return (f"I have {have} past fix tries at this kind of failure on record, "
                "so what follows is a guess.")
    pushed = sum(1 for r in same if r.get("outcome") == "pushed")
    passed = sum(1 for r in same if r.get("ci") == "passed")
    return (f"My record for this kind of failure: {len(same)} tries, {pushed} "
            f"ended with a pushed change, and GitHub's checks then passed on "
            f"{passed} of those.")


def expect(failing: Iterable, files: int = 0, lines: int = 0) -> dict:
    """{"level": "likely" | "unsure" | "unlikely", "words": plain sentences}."""
    failing = [str(n) for n in (failing or ())]
    beyond = [n for n in failing if n in NOT_RUNNABLE_HERE]
    big = files > BIG_FILES or lines > BIG_LINES
    several = len(failing) > 2
    if big or several:
        level, say = "unlikely", ("I do not expect to fix this in one local try")
    elif beyond:
        level, say = "unsure", ("I may be able to find a fix, but I cannot prove "
                                "it here")
    else:
        level, say = "likely", ("A small fix like this is something I expect to "
                                "manage")
    reasons = []
    if big:
        reasons.append(f"the change is large ({files} files, {lines} lines) for "
                       "the local model's window and time limit")
    if several:
        reasons.append(f"{len(failing)} checks are failing")
    if beyond:
        reasons.append("I cannot run " + ", ".join(beyond) + " on this PC's fix "
                       "copy, so only GitHub can confirm it")
    words = say + (": " + "; ".join(reasons) if reasons else "") + ". "
    words += history_words(failing)
    if level == "unlikely":
        # The owner's direction: the cloud is for a LARGE gap only. Routine work,
        # and work that merely cannot be proved here, stays local and unprompted.
        words += " " + CLOUD_WORDS
    return {"level": level, "words": words}


def verified_report(checks: Iterable, affected: Iterable) -> str:
    """What the check table proved, what nothing checked, and how sure that makes
    Atlas. `checks` are the table's rows ({"name", "status"}); `affected` is the
    required CI checks the changed files can touch."""
    rows = list(checks or ())
    ran = [str(r.get("name")) for r in rows if r.get("status") == "pass"]
    failed = [str(r.get("name")) for r in rows if r.get("status") == "fail"]
    skipped = [str(r.get("name")) for r in rows if r.get("status") == "not-run"]
    unchecked = [n for n in (affected or ()) if n in NOT_RUNNABLE_HERE]
    lines = ["What this proves:"]
    lines.append("  Verified here: " + (", ".join(ran) if ran else "nothing") + ".")
    if failed:
        lines.append("  FAILED here: " + ", ".join(failed) + ".")
    not_checked = skipped + [f"{n} (GitHub only)" for n in unchecked]
    not_checked.append("the full GitHub run")
    lines.append("  Not verified: " + ", ".join(not_checked) + ".")
    if failed or not ran:
        sure = ("none. This is not a working fix" if failed
                else "none. Nothing was proved")
    elif unchecked or skipped:
        sure = ("low to medium: part of what this changes was not run. Do not "
                "call it fixed until GitHub's checks pass")
    else:
        sure = ("medium: the local checks passed. Do not call it fixed until "
                "GitHub's checks pass")
    lines.append("  Confidence: " + sure + ".")
    return "\n".join(lines)
