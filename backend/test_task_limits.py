#!/usr/bin/env python3
"""Coding-task limits, copy search, ranged reads and named tests (2026-12-21)."""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _where  # noqa: E402

_where.require_shipped("jarvis_task_limits.py", "jarvis_github.py")
_WORK = Path(tempfile.mkdtemp(prefix="jarvis-task-limits-"))
os.environ["JARVIS_TASK_RECORDS_DIR"] = str(_WORK / "records")
import jarvis_github as GH  # noqa: E402
import jarvis_task_limits as TL  # noqa: E402

FAILED = []


def check(label, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + label + ("" if ok else f"  {detail}"))
    if not ok:
        FAILED.append(label)


def refused(fn):
    try:
        fn()
    except GH.GitHubError as exc:
        return str(exc)
    return ""


# -- expectations -------------------------------------------------------------
small = TL.expect(["backend"], 2, 40)
check("a small backend failure is expected to be managed", small["level"] == "likely")
check("with no record it says it is a guess", "guess" in small["words"])
check("... and does not push the cloud for routine work", "cloud" not in small["words"])
rust = TL.expect(["rust"], 2, 40)
check("a check that cannot run here is 'unsure', said plainly",
      rust["level"] == "unsure" and "cannot run rust" in rust["words"], rust)
check("... still with no cloud suggestion", "cloud" not in rust["words"])
big = TL.expect(["backend", "rust", "frontend"], 30, 3000)
check("a large gap is 'unlikely' and offers a carded cloud review",
      big["level"] == "unlikely" and "cloud review" in big["words"]
      and "card" in big["words"], big)

# -- records ------------------------------------------------------------------
for n in (1, 2, 3):
    TL.record(number=n, failing=["backend"], files=1, lines=5,
              outcome="pushed" if n < 3 else "timeout",
              pushed_sha="a" * 40 if n < 3 else "")
TL.note_ci(1, "a" * 40, "ready")
TL.note_ci(2, "b" * 40, "failing")      # a different commit: not this record's
words = TL.history_words(["backend"])
check("three records give a measured sentence",
      "3 tries, 2 ended with a pushed change" in words and "passed on 1 " in words,
      words)

# -- the verdict --------------------------------------------------------------
good = TL.verified_report([{"name": "test_a", "status": "pass"}], ["backend"])
check("local passes are 'medium', never 'fixed'",
      "medium: the local checks passed" in good and "full GitHub run" in good, good)
partly = TL.verified_report([{"name": "test_a", "status": "pass"}], ["rust"])
check("an unrunnable check lowers it and is named",
      "low to medium" in partly and "rust (GitHub only)" in partly, partly)
bad = TL.verified_report([{"name": "test_a", "status": "fail"}], ["backend"])
check("a failure is no confidence", "none. This is not a working fix" in bad)
none = TL.verified_report([{"name": "test_a", "status": "not-run"}], [])
check("nothing run is nothing proved", "Verified here: nothing" in none
      and "Nothing was proved" in none)

# -- the prepared copy --------------------------------------------------------
os.environ[GH.SCRATCH_ENV] = str(_WORK / "scratch")
wt = _WORK / "scratch" / GH.scratch_folder_name(GH.OWN_REPO, "7")
(wt / ".git").mkdir(parents=True)
(wt / "backend").mkdir()
(wt / ".git" / GH.MARKER_NAME).write_text(json.dumps({
    "repo": GH.OWN_REPO, "number": "7", "head_ref": "feature/x",
    "head_sha": "a" * 40}), encoding="utf-8")
big_text = "".join(f"line {i} filler filler filler\n" for i in range(1, 60001))
(wt / "backend" / "big.py").write_text(big_text + "def needle():\n",
                                       encoding="utf-8")
(wt / "backend" / ".env").write_text("needle=1\n", encoding="utf-8")
base = {"repo": GH.OWN_REPO, "number": "7", "worktree": str(wt)}

found = GH.search_copy(dict(base, query="NEEDLE"))
check("search finds the line in a file over 1 MB",
      "backend/big.py:60001: def needle():" in found, found[:300])
check("search skips a credential file", ".env" not in found)
check("search says so when there is nothing",
      "No line" in GH.search_copy(dict(base, query="zzzzqq")))
check("search needs a query", refused(lambda: GH.search_copy(base)))
check("search cannot leave the copy",
      refused(lambda: GH.search_copy(dict(base, query="aa", path="../.."))))

long = GH.read_copy_file(dict(base, path="backend/big.py"))
check("a long file is read in pieces, not cut off",
      "Lines 1 to 400 of 60001" in long and "start_line=401" in long, long[:300])
tail = GH.read_copy_file(dict(base, path="backend/big.py",
                              start_line=60000, end_line=60001))
check("any range can be read, numbered", "60001| def needle():" in tail, tail[-300:])
check("a range past the end says so", "nothing at line" in GH.read_copy_file(
    dict(base, path="backend/big.py", start_line=70000)))

parts = GH._write_arguments(dict(base, path="backend/big.py", message="rename",
                                 edits=[{"old_text": "def needle():",
                                         "new_text": "def found():"}]))
check("a file over 1 MB can be edited with a small diff",
      "+def found():" in parts["diff"] and len(parts["diff"]) < 600)

# -- named tests --------------------------------------------------------------
check("only test files may be named",
      refused(lambda: GH._named_tests(["backend/jarvis_hud.py"]))
      and refused(lambda: GH._named_tests(["backend/test_a.py -x"]))
      and refused(lambda: GH._named_tests(["backend/test_%d.py" % i for i in range(5)])))
(wt / "backend" / "test_one.py").write_text("print('ok')\n", encoding="utf-8")
cmds = GH._check_commands(str(wt), [], "a" * 40, ("backend/test_one.py",))
check("a named test is added after the automatic checks",
      cmds[0][0] == "git diff --check"
      and cmds[-1][0] == "backend/test_one.py"
      and cmds[-1][2] == "a test that was asked for", cmds)
check("a named test that is not there is refused", refused(
    lambda: GH._check_commands(str(wt), [], "a" * 40, ("backend/test_no.py",))))

print(f"\n{len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
