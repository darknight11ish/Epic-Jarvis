"""test_fix_loop.py - the careful loop around Atlas's own fix jobs (2026-12-30).

Syntax check before a write, no whole-file rewrite of a long file, three failed
check runs and then stop, the trial record, the project notebook, and the files
that never merge by themselves.

No network and no Docker: the GitHub fixtures are test_github_authoring's (real
git in a temp folder, a fake check runner), and the merge check gets a fake
GitHub.

Run:  python -B backend/test_fix_loop.py
"""
import json
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_fix_loop.py", "jarvis_github.py", "jarvis_pr_worker.py",
                "jarvis_self_improve.py", "jarvis_quick.py")

import test_github_authoring as T  # noqa: E402  (its fixtures; it runs nothing on import)
import jarvis_fix_loop as FL  # noqa: E402
import jarvis_github as GH  # noqa: E402
import jarvis_pr_worker as W  # noqa: E402
import jarvis_self_improve as SI  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-fix-loop-"))
FL.record_path = lambda: _TMP / "fix-trials.json"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok    " if cond else "FAIL  ") + name)
    if not cond and detail != "":
        print("        " + str(detail)[:600])


def refused(call) -> str:
    try:
        call()
    except GH.GitHubError as exc:
        return str(exc)
    return ""


def fresh():
    (_TMP / "fix-trials.json").unlink(missing_ok=True)


def t_the_syntax_check_and_small_edits():
    good, bad = "def a():\n    return 1\n", "def a(:\n    return 1\n"
    said = FL.edit_problem("backend/x.py", good, bad, exists=True, whole_file=False)
    check("broken Python is not written, and the line is named",
          "line 1" in said and "def a(:" in said, said)
    check("a file that was already broken may be fixed a piece at a time",
          not FL.edit_problem("x.py", bad, bad + "y = 1\n", exists=True,
                              whole_file=False))
    check("a new broken file is refused",
          bool(FL.edit_problem("x.py", "", bad, exists=False, whole_file=True)))
    check("broken JSON is refused",
          bool(FL.edit_problem("a.json", "{}", "{,}", exists=True, whole_file=False)))
    long = "x = 1\n" * (FL.WHOLE_FILE_LINES + 1)
    check("a long file is not rewritten whole",
          "edits" in FL.edit_problem("x.py", long, long + "y = 2\n", exists=True,
                                     whole_file=True))
    check("... but may be changed with exact edits",
          not FL.edit_problem("x.py", long, long + "y = 2\n", exists=True,
                              whole_file=False))
    copy = T._fix_copy()
    said = refused(lambda: GH.plan_fix_and_push(
        {"repo": copy.repo, "number": copy.number, "worktree": copy.path,
         "stage": "write", "path": "backend/app.py", "content": "def (\n",
         "message": "break it"}, git=T._git))
    check("the write stage refuses it before any card",
          "unreadable" in said and "Nothing was written" in said, said)


def t_three_tries_then_stop():
    fresh()
    copy = T._fix_copy()
    saved = GH.OWN_REPO
    answers = []
    for _ in range(FL.MAX_FAILS):
        r = GH.plan_fix_and_push(T._check_args(copy), git=T._git)
        out = GH.run(r, approved=True, git=T._git, runner=T.FakeRunner(
            {"compile(": (1, "", "SyntaxError: the exact words of it")}))
        answers.append(str(out.get("text")))
    check("each failure is counted", "Failed check run 1 of 3" in answers[0],
          answers[0][-900:])
    check("the exact error is fed back",
          "the exact words of it" in answers[0].split("The exact error from")[-1])
    check("the third failure says stop", "stops here" in answers[-1], answers[-1][-900:])
    check("... with nothing for the cloud outside Atlas's own project",
          "Nothing from this job can go to the cloud" in answers[-1])
    said = refused(lambda: GH.plan_fix_and_push(T._check_args(copy), git=T._git))
    check("a fourth check is refused", "stops here" in said, said)
    said = refused(lambda: GH.plan_fix_and_push(
        {"repo": copy.repo, "number": copy.number, "worktree": copy.path,
         "stage": "edit", "path": "backend/app.py",
         "edits": [{"old_text": "def", "new_text": "def"}], "message": "m"},
        git=T._git))
    check("and so is another change", bool(said), said)
    import jarvis_cloud_review as CR
    real = CR.own_repo_route_on
    try:
        CR.own_repo_route_on = lambda: ""
        offer = FL.stop_words(saved, "12")
        check("Atlas's own pull request: the only cloud help is the review asked "
              "for by number", "have DeepSeek review PR 12" in offer, offer)
        check("a new branch has nothing to send",
              "can go to the cloud" in FL.stop_words(saved, ""))
        CR.own_repo_route_on = lambda: "Code review is not set to DeepSeek."
        check("with the setting off it is not offered",
              "not available" in FL.stop_words(saved, "12"))
    finally:
        CR.own_repo_route_on = real


def t_the_trial_record():
    fresh()
    key = FL.job_key("o/r", "7", "a" * 40)
    FL.record_check(key, "o/r", "#7", "not-run")
    check("a check that did not run is not a try", not FL.job(key))
    FL.record_check(key, "o/r", "#7", "fail")
    FL.record_check(key, "o/r", "#7", "pass")
    row = FL.job(key)
    check("tries and the result are kept",
          row.get("tries") == 2 and row.get("result") == "passed", row)
    other = FL.job_key("o/r", "8", "b" * 40)
    for _ in range(3):
        FL.record_check(other, "o/r", "#8", "fail")
    said = FL.summary()
    check("the summary counts passed and given up",
          "1 passed their checks, 1 gave up" in said, said)
    got = Q.match("how are your fixes going?")
    check("'how are your fixes going' is answered from the record",
          got is not None and got.name == "fix_record", got)
    got = Q.match("how are my fixes going?")
    check("... and the owner's own fixes are left alone",
          got is None or got.name != "fix_record", got)


def t_the_notebook():
    book = FL.notebook(GH.OWN_REPO)
    check("Atlas's own project has a notebook", "How to test" in book
          and len(book) < 3000, len(book))
    check("another project gets none", FL.notebook("someone/else") == "")
    check("a prepare answer carries it",
          "PROJECT NOTEBOOK" in GH._with_notebook(GH.OWN_REPO, ["copied"]))


def t_what_never_merges_by_itself():
    for path in ("jarvis-backend/jarvis_gate.py", "backend/jarvis_rules.py",
                 "backend/jarvis_code_box.py", "backend/jarvis_cloud_review.py",
                 "backend/jarvis_github.py", "backend/jarvis_pr_worker.py",
                 "backend/jarvis_fix_loop.py", "CLAUDE.md", "backend/run_suites.py",
                 "backend/_where.py", ".github/workflows/ci.yml",
                 ".github/actions/x/action.yml", "backend/web-search-grant.patch",
                 "jarvis-desktop/package.json", "tools/check_parity.py"):
        check(f"{path} waits for the owner", SI.protected_file(path))
    for path in ("backend/jarvis_quick.py", "backend/test_new.py", "README.md"):
        check(f"{path} does not", not SI.protected_file(path))
    check("an existing desktop or phone test is a test too",
          bool(SI.self_code_refusal("jarvis-desktop/tests/wake-copy.mjs", "M"))
          and bool(SI.self_code_refusal(
              "jarvis-client/app/src/test/java/XTest.kt", "D")))

    def github(files, status=200, marker=404):
        def fetch(method, url, *, headers=None, body=None, timeout=None):
            if "/contents/" in url:
                return marker, "{}", {}
            page = int(url.rsplit("page=", 1)[-1])
            chunk = files[(page - 1) * 30:page * 30]
            return status, json.dumps(chunk), {}
        return fetch

    real = GH._token, GH._read
    GH._token = lambda: "t"
    GH._read = lambda fetch, path, headers, token: (
        (lambda s, b, _h: (json.loads(b), "") if s == 200 else (None, "no"))(
            *fetch("GET", "https://x" + path)))
    try:
        def why(files, status=200, repo=GH.OWN_REPO, marker=404, doc=None):
            return W.protected_merge_refusal(repo, dict({"number": 5}, **(doc or {})),
                                             fetch=github(files, status, marker))
        ok = [{"filename": f"changelog.d/2027-01-01-a{i}.md", "status": "added"}
              for i in range(40)]
        check("harmless notes and pictures may merge",
              why(ok + [{"filename": "docs/roadmap/now.md", "status": "modified"},
                        {"filename": "docs/images/card.png", "status": "added"}]) == "",
              why(ok))
        for path in ("tools/update_backend.py", "backend/jarvis_update.py",
                     "backend/jarvis_devices.py", "jarvis-desktop/src-tauri/src/update.rs",
                     "backend/jarvis_quick.py", "backend/test_new.py", "README.md",
                     "docs/DECISIONS.md", "docs/INSTALL.md", "changelog.d/README.md",
                     "docs/roadmap/x.py", "docs/images/x.svg"):
            check(f"{path} is not on the harmless list",
                  path in why([{"filename": path, "status": "modified"}]))
        check("deleting even a note is not harmless", bool(why(
            [{"filename": "changelog.d/a.md", "status": "removed"}])))
        check("a protected file on a later page is still seen",
              "jarvis_gate.py" in why(ok + [{"filename": "jarvis-backend/jarvis_gate.py",
                                              "status": "modified"}]))
        check("so is a rename away from a protected name", "CLAUDE.md" in why(
            [{"filename": "changelog.d/a.md", "previous_filename": "CLAUDE.md",
              "status": "renamed"}]))
        check("a list that cannot be read is not a pass", bool(why(ok, 500)))
        check("an empty list is not a pass", bool(why([])))
        code = [{"filename": "backend/jarvis_update.py", "status": "modified"}]
        check("the new name is held back too",
              bool(why(code, repo="darknight11ish/Atlas")))
        check("so is any later name: the repository holds Atlas's own code",
              bool(why(code, repo="someone/renamed", marker=200)))
        check("... or GitHub says the pull request is really into Atlas", bool(why(
            code, repo="someone/renamed",
            doc={"base": {"repo": {"full_name": GH.OWN_REPO}}})))
        check("not knowing whose code it is is not a pass",
              bool(why(code, repo="someone/else", marker=500)))
        check("another project is not held back",
              why([{"filename": "CLAUDE.md"}], repo="someone/else") == "")
    finally:
        GH._token, GH._read = real


if __name__ == "__main__":
    with T.NoSocket():
        for fn in (t_the_syntax_check_and_small_edits, t_three_tries_then_stop,
                   t_the_trial_record, t_the_notebook, t_what_never_merges_by_itself):
            print(f"\n--- {fn.__name__} ---")
            try:
                fn()
            except Exception:
                FAILED.append(fn.__name__)
                traceback.print_exc()
    shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
