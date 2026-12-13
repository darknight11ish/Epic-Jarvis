"""test_check_pr_records.py - the pull-request records rule is read from the diff.

    python3 backend/test_check_pr_records.py

WHY THIS EXISTS. `tools/check_pr_records.py` is the check that a pull request
writes fragments, not the records: it fails when the pull request edits
`CHANGELOG.md` or `docs/DECISIONS.md` by hand, or adds more than one
`changelog.d/` fragment - and lets the two rolls and the combined
`chore/records-and-generated-refresh` chore through, because writing the
records is their job. A checker nothing proves is green whether it works or
not, so every case here is a real git repository made in a temp folder, with a
real branch whose diff the real command line reads:

  1. a feature PR with ONE fragment passes, and so does a PR with NO fragment
     (the README says a PR with no changelog-worthy change owes none);
  2. a hand edit to CHANGELOG.md FAILS, and so does one to docs/DECISIONS.md;
  3. two added changelog fragments FAIL, naming both; editing or renaming an
     existing fragment is not adding one;
  4. a changelog roll (CHANGELOG.md edited, fragments removed) passes, a
     decisions roll passes, and the combined chore branch passes - but a
     changelog roll does NOT excuse a hand edit to docs/DECISIONS.md;
  5. a base that does not exist, or a folder that is not a work tree, is
     "not checked", exit 3 - never a pass;
  6. CI's `audit` job runs it, on pull_request events only.

Nothing in the real repository is written; every fixture is removed.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
TOOL = REPO / "tools" / "check_pr_records.py"
CI_YML = REPO / ".github" / "workflows" / "ci.yml"
GIT = shutil.which("git")

PASSED, FAILED, SKIPPED = [], [], []
BASE = Path(tempfile.mkdtemp(prefix="jarvis-pr-records-"))

#: A repository-independent git identity and config, so the runner's (or the
#: owner's) global settings cannot decide a case.
GIT_ENV = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")

FRAG = "- **A thing (2026-12-13).** What it does.\n"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    SKIPPED.append(why)
    print(f"skip  {why}")


def git(root: Path, *args: str) -> None:
    res = subprocess.run(["git", "-C", str(root), *args], env=GIT_ENV,
                         capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {res.stderr.strip()}")


def write(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def fixture() -> Path:
    """A repo whose `main` already has both records and one fragment of each."""
    root = Path(tempfile.mkdtemp(dir=BASE, prefix="repo-"))
    git(root, "init", "-q", "-b", "main")
    write(root, "CHANGELOG.md", "# What changed\n\n## Not in a numbered version yet\n")
    write(root, "docs/DECISIONS.md", "# Decisions\n\n- **2026-01-01 — Old:** x\n")
    write(root, "changelog.d/README.md", "# how\n")
    write(root, "changelog.d/2026-12-01-old.md", FRAG)
    write(root, "decisions.d/README.md", "# how\n")
    write(root, "decisions.d/2026-12-01-old.md", "- **2026-12-01 — Old:** x\n")
    write(root, "src/app.py", "print('hi')\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    return root


def pr(root: Path, branch: str, edit) -> None:
    """A branch off main with `edit(root)` committed on it."""
    git(root, "checkout", "-q", "-b", branch, "main")
    edit(root)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", branch, "--allow-empty")


def run(root: Path, *args: str):
    done = subprocess.run([sys.executable, "-B", str(TOOL), "--root", str(root), *args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120)
    return done.returncode, done.stdout + done.stderr


def case(name, edit, *, branch="feature/x", expect, must_say=()):
    root = fixture()
    pr(root, branch, edit)
    code, out = run(root, "--base", "main", "--head-branch", branch)
    check(f"{name}: exit {expect}", code == expect, out[-1500:])
    for words in must_say:
        check(f"{name}: says {words!r}", words in out, out[-1500:])


# ---------------------------------------------------------------- cases ----

def t_a_pr_with_one_fragment_or_none_passes():
    case("one new changelog fragment",
         lambda r: (write(r, "changelog.d/2026-12-13-new.md", FRAG),
                    write(r, "src/app.py", "print('new')\n")),
         expect=0, must_say=("ok    ",))
    case("no changelog fragment at all",
         lambda r: write(r, "src/app.py", "print('new')\n"), expect=0)
    case("one changelog fragment and one decisions fragment",
         lambda r: (write(r, "changelog.d/2026-12-13-new.md", FRAG),
                    write(r, "decisions.d/2026-12-13-new.md", "- **2026-12-13 — N:** y\n")),
         expect=0)


def t_a_hand_edit_to_either_record_fails():
    case("a hand edit to CHANGELOG.md",
         lambda r: write(r, "CHANGELOG.md", "# What changed\n\n## Not in a numbered "
                         "version yet\n\n- **Hand typed.** no\n"),
         expect=1, must_say=("CHANGELOG.md was edited",))
    case("a hand edit to docs/DECISIONS.md",
         lambda r: write(r, "docs/DECISIONS.md", "# Decisions\n\n- **2026-01-01 — "
                         "Old:** x\n- **2026-12-13 — Hand:** no\n"),
         expect=1, must_say=("docs/DECISIONS.md was edited",))


def t_more_than_one_added_fragment_fails_and_edits_do_not_count():
    case("two new changelog fragments",
         lambda r: (write(r, "changelog.d/2026-12-13-a.md", FRAG),
                    write(r, "changelog.d/2026-12-13-b.md", FRAG)),
         expect=1, must_say=("adds 2 changelog fragments",
                             "changelog.d/2026-12-13-a.md", "changelog.d/2026-12-13-b.md"))
    case("one new fragment plus an edit to an existing one",
         lambda r: (write(r, "changelog.d/2026-12-13-a.md", FRAG),
                    write(r, "changelog.d/2026-12-01-old.md",
                          "- **An old thing, reworded (2026-12-01).** x\n")),
         expect=0)

    def rename(r):
        git(r, "mv", "changelog.d/2026-12-01-old.md", "changelog.d/2026-12-02-old.md")
        write(r, "changelog.d/2026-12-13-a.md", FRAG)
    case("one new fragment plus a renamed old one", rename, expect=0)
    case("a README edit under changelog.d is not a fragment",
         lambda r: (write(r, "changelog.d/README.md", "# how, reworded\n"),
                    write(r, "changelog.d/2026-12-13-a.md", FRAG)),
         expect=0)


def t_the_rolls_and_the_combined_chore_pass():
    def changelog_roll(r):
        write(r, "CHANGELOG.md", "# What changed\n\n## Not in a numbered version "
              "yet\n\n" + FRAG)
        (r / "changelog.d" / "2026-12-01-old.md").unlink()
    case("a changelog roll", changelog_roll, branch="chore/roll-changelog", expect=0)

    def decisions_roll(r):
        write(r, "docs/DECISIONS.md", "# Decisions\n\n- **2026-01-01 — Old:** x\n"
              "- **2026-12-01 — Old:** x\n")
        (r / "decisions.d" / "2026-12-01-old.md").unlink()
    case("a decisions roll", decisions_roll, branch="chore/roll-decisions", expect=0)

    def both(r):
        changelog_roll(r)
        decisions_roll(r)
    case("the combined chore", both,
         branch="chore/records-and-generated-refresh", expect=0)
    case("the combined chore branch with no fragment removed",
         lambda r: write(r, "CHANGELOG.md", "# What changed\n\n## Not in a "
                         "numbered version yet\n\n" + FRAG),
         branch="chore/records-and-generated-refresh", expect=0)

    def roll_plus_hand_decision(r):
        changelog_roll(r)
        write(r, "docs/DECISIONS.md", "# Decisions\n\n- **2026-12-13 — Hand:** no\n")
    case("a changelog roll does not excuse a hand edit to DECISIONS",
         roll_plus_hand_decision, branch="chore/roll-changelog", expect=1,
         must_say=("docs/DECISIONS.md was edited",))


def t_what_cannot_be_read_is_not_checked_never_a_pass():
    root = fixture()
    code, out = run(root, "--base", "no-such-branch")
    check("a base that does not exist is NOT CHECKED, exit 3", code == 3, out)
    check("... and says so in words", "not checked:" in out and "NOT a pass" in out, out)
    plain = Path(tempfile.mkdtemp(dir=BASE, prefix="nogit-"))
    code, out = run(plain, "--base", "main")
    check("a folder that is not a git work tree is NOT CHECKED, exit 3", code == 3, out)


def t_the_audit_job_runs_it_on_pull_requests_only():
    text = CI_YML.read_text(encoding="utf-8")
    m = re.search(r"(?ms)^  audit:\n(.*?)(?=^  [A-Za-z0-9_-]+:\n)", text)
    check("ci.yml has the informational `audit` job", m is not None)
    if m is None:
        return
    # The job's steps with their comment lines dropped, so a comment that
    # merely NAMES the tool cannot stand in for the step that runs it.
    code = "\n".join(l for l in m.group(1).splitlines()
                     if not l.lstrip().startswith("#"))
    steps = re.split(r"(?m)^      - ", code)
    runs = [s for s in steps if "tools/check_pr_records.py" in s]
    check("the audit job runs tools/check_pr_records.py, in one step",
          len(runs) == 1, f"{len(runs)} step(s)")
    if len(runs) == 1:
        body = runs[0]
        check("... only on pull_request events",
              "github.event_name == 'pull_request'" in body, body)
        check("... against the pull request's base branch",
              "--base" in body and "github.base_ref" in body, body)


# ---------------------------------------------------------------------------

if __name__ == "__main__":
    try:
        if GIT is None:
            skip("git is not installed, so no fixture repository can be made here")
        else:
            for name, fn in list(globals().items()):
                if name.startswith("t_") and callable(fn) and fn.__module__ == "__main__":
                    print(f"\n--- {name} ---")
                    try:
                        fn()
                    except Exception:
                        FAILED.append(name)
                        traceback.print_exc()
    finally:
        shutil.rmtree(BASE, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
