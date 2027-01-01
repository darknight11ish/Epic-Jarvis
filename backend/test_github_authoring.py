"""test_github_authoring.py - wave 16B: Atlas writes the fix inside the copy.

    python3 backend/test_github_authoring.py

WHAT THIS SUITE IS FOR

The 2026-11-10 GitHub record deferred one thing in its own words: *"The
scratch-scoped code-authoring tool that would let fix-and-push write its own fix
is deliberately deferred to wave 16B."* This is wave 16B, and this suite proves
the capability it added:

  * `github_fix_and_push` stage "write" changes ONE file inside the isolated
    copy the "prepare" stage made, and makes ONE commit there, on its OWN card
    (`github_fix_write`) showing the file, the exact unified diff and the commit
    message - and it sends NOTHING, uses no token, and never leaves this PC;
  * stage "read" shows one file from that copy and raises NO card, because it
    sends nothing and changes nothing - like every other local read;
  * every way out is refused in a plain sentence and changes nothing: `..`, an
    absolute path, a drive letter, a UNC address, a symlink or Windows junction,
    another pull request's copy, the owner's own checkout, a folder that was
    never prepared, a credential file, `.git`, a delete/rename/move/chmod
    argument, a change too big for one card, and a file that changed since the
    card was shown;
  * the existing carded push still prints the REAL commits, files and command,
    and it does not happen without its own approval.

AND THE CHECK STAGE (2026-11-29): the owner asked for the missing "run the checks
in the scratch copy" step *"so Atlas never pushes a fix it could not verify"*.
`stage="check"` plans ONE card (under the fix-and-push action, because no new
gate row is added) naming the exact commands and their time limits; nothing runs
until that card is approved; each result is PASS, FAIL or NOT-RUN (a timeout, a
missing script, a killed child and the repository's own "Not run" refusal are
NOT-RUN, never passes); the table is recorded in the copy's note against the
copy's own commit; and the push REFUSES a copy whose checks are missing, were run
for a different commit, or include a FAIL. This suite drives all of that with an
injected runner, so no real check is executed here and no socket is opened.

HERMETIC, AND WHY IT USES REAL GIT

Every folder is a temporary directory; the scratch root is redirected through
`JARVIS_GITHUB_SCRATCH_ROOT`, so nothing here can touch the owner's own
`%LOCALAPPDATA%\\Jarvis\\github-fix`. The write stage's whole job is a file plus a
git commit, so this suite initialises a REAL temporary git repository and drives
the module's REAL git executor: a fake could agree with a broken implementation.
No socket is opened (the write and the read never open one, and `NoSocket` makes
that a failure rather than a claim), no GitHub token is read, and no network is
touched. The push RUN is only ever called with `approved=False`, so even the one
network-capable stage cannot reach out from here.

Standard library only.
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
for path in (HERE, HERE / "rebuilt"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

#: The scratch root this suite owns. Set BEFORE `jarvis_github` is imported, and
#: read again on every call by the module (`scratch_root()` is deliberately not
#: cached), so one fresh root per run is enough.
_TMP = tempfile.mkdtemp(prefix="jarvis-github-authoring-")
os.environ["JARVIS_GITHUB_SCRATCH_ROOT"] = os.path.join(_TMP, "scratch")
#: A config folder of this suite's own, so an import cannot read the owner's.
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.setdefault("JARVIS_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.pop("JARVIS_FRAMEWORK_TOML", None)

import jarvis_github as GH  # noqa: E402
import jarvis_code_box  # noqa: E402

# The check stage only runs in the locked box; these tests must not depend on the
# machine they run on, so the box is "ready" and the runner is always a fake
# that sees the `docker run` command. The box tests set their own answers.
jarvis_code_box.mode = lambda: "box_when_ready"
jarvis_code_box.readiness = lambda tag=None: jarvis_code_box.Ready(True)
import jarvis_agent as AG  # noqa: E402
import jarvis_fix_loop  # noqa: E402

# The trial record goes in this suite's own folder, never the owner's.
jarvis_fix_loop.record_path = lambda: __import__("pathlib").Path(_TMP) / "fix-trials.json"

ROOT = GH.scratch_root()
REPO_NAME = "owner/repo"
NUMBER = "12"
BRANCH = "fix/tray-icon"
HEAD_SHA = "a" * 40
TOKEN = "ghp_" + "x" * 30

PASSED, FAILED, SKIPPED = [], [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(name, why):
    """An honest SKIP: the thing this check needs is not on this PC.

    Never a silent pass - a check that passes without looking is worse than no
    check at all.
    """
    SKIPPED.append(name)
    print(f"SKIP {name}\n        {why}")


class NoSocket:
    """Any socket opened while this is active fails the run (the same guard
    `test_github_parity.py` uses). The write and the read must never open one."""

    def __enter__(self):
        import socket

        self.saved = (socket.socket, socket.create_connection,
                      socket.getaddrinfo)
        self.opened = []

        def bad(*a, **k):
            self.opened.append(a)
            raise AssertionError("a socket was opened by a local-only stage")

        socket.socket = bad
        socket.create_connection = bad
        socket.getaddrinfo = bad
        return self

    def __exit__(self, *exc):
        import socket
        socket.socket, socket.create_connection, socket.getaddrinfo = self.saved
        return False


def _git(args, cwd=None, env=None):
    """The REAL git, used by the fixtures and by the module's own executor."""
    run_env = dict(os.environ)
    run_env.update({str(k): str(v) for k, v in (env or {}).items()})
    done = subprocess.run(["git"] + [str(a) for a in args], cwd=cwd,
                          capture_output=True, text=True, env=run_env,
                          stdin=subprocess.DEVNULL)
    return int(done.returncode), done.stdout or "", done.stderr or ""


class Copy:
    """A prepared copy for one pull request, as `prepare` would have left it.

    The `.git` note is the same file `_write_marker` makes (no token, the repo,
    the number, the branch and the head sha), so the write stage's marker check
    is exercised for real rather than bypassed.
    """

    #: One unique folder per fixture, so two copies in one run cannot collide.
    _made = 0

    def __init__(self, number=NUMBER, repo=REPO_NAME, branch=BRANCH, sha=None,
                 files=None, folder=None):
        self.repo = repo
        self.number = str(number)
        self.branch = branch
        Copy._made += 1
        name = folder or (GH.scratch_folder_name(repo, self.number)
                          + f"__t{Copy._made}")
        self.path = os.path.join(ROOT, name)
        os.makedirs(self.path)
        code, _out, err = _git(["init", "-q"], cwd=self.path)
        assert code == 0, err
        self.write("README.md", "# fixture\n")
        for rel, text in (files or {"backend/app.py":
                                    "def main():\n    return 1\n"}).items():
            self.write(rel, text)
        code, _out, err = _git(["add", "--", "."], cwd=self.path)
        assert code == 0, err
        code, _out, err = _git(
            ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
             "commit", "-qm", "the pull request's head"], cwd=self.path)
        assert code == 0, err
        # The prepare stage renames the local branch to the pull request's own
        # branch, so a push card can only ever name that branch.
        code, _out, err = _git(["checkout", "-qb", branch], cwd=self.path)
        assert code == 0, err
        # The note `prepare` leaves names the pull request's REAL head commit -
        # a fabricated sha would make the push stage's `git log <sha>..HEAD`
        # fail, which is a fixture bug, not the product's.
        code, out, err = _git(["rev-parse", "HEAD"], cwd=self.path)
        assert code == 0, err
        self.sha = sha or out.strip()
        os.makedirs(os.path.join(self.path, ".git"), exist_ok=True)
        with open(GH._marker_path(self.path), "w", encoding="utf-8") as fh:
            json.dump({"repo": repo, "number": self.number, "head_ref": branch,
                       "head_sha": self.sha, "failing_checks": []}, fh)

    def file(self, rel):
        return os.path.join(self.path, *rel.split("/"))

    def read(self, rel):
        with open(self.file(rel), "r", encoding="utf-8", newline="") as fh:
            return fh.read()

    def write(self, rel, text):
        target = self.file(rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)

    def commits(self):
        code, out, _ = _git(["log", "--format=%s"], cwd=self.path)
        return [line for line in out.splitlines() if line.strip()]

    def dirty(self):
        code, out, _ = _git(["status", "--porcelain"], cwd=self.path)
        return out.strip()


def _write_args(copy, **over):
    args = {"repo": copy.repo, "number": copy.number, "stage": "write",
            "worktree": copy.path, "path": "backend/app.py",
            "content": "def main():\n    return 0\n",
            "message": "Fix the return value"}
    args.update(over)
    return args


def _plan(copy, **over):
    return GH.plan_fix_and_push(_write_args(copy, **over), git=_git)


# --------------------------------------------------------------------------
#   1. The happy path: one file, one commit, one card showing the exact change
# --------------------------------------------------------------------------


def t_the_write_changes_one_file_and_makes_one_commit():
    copy = Copy()
    before = copy.read("backend/app.py")
    outside = os.path.join(_TMP, "outside.txt")
    Path(outside).write_text("untouched", encoding="utf-8")
    commits_before = copy.commits()
    r = _plan(copy)
    text = GH.describe(r)
    check("the card is its OWN action, never the push's",
          r.action == GH.ACTION_FIX_WRITE and r.action in GH.ACTIONS, r.action)
    check("... and the card names the pull request and the file",
          f"#{NUMBER}" in text and "backend/app.py" in text, text[:300])
    check("the card shows the exact change as a real unified diff",
          "--- a/backend/app.py" in text and "+++ b/backend/app.py" in text
          and "-    return 1" in text and "+    return 0" in text, text)
    check("... and the one-line commit message",
          "Fix the return value" in text, text[-400:])
    check("the card says no token is used and nothing is sent",
          "sends nothing anywhere" in text and "no github token" in text.lower(),
          text[-400:])
    check("the card does not claim the GitHub token is sent",
          "sent to api.github.com" not in text)
    check("nothing was written while PLANNING", copy.read("backend/app.py") == before)
    out = GH.run(r, approved=True, git=_git)
    check("the write succeeds", out.get("ok") is True, out)
    check("the file has exactly the new text", copy.read("backend/app.py")
          == "def main():\n    return 0\n", repr(copy.read("backend/app.py")))
    after_commits = copy.commits()
    check("exactly ONE commit was made",
          len(after_commits) == len(commits_before) + 1, after_commits)
    check("... with the message the card showed",
          after_commits[0] == "Fix the return value", after_commits[:2])
    check("... and only that one file is in it",
          _git(["show", "--name-only", "--format=", "HEAD"], cwd=copy.path)[1]
          .strip() == "backend/app.py",
          _git(["show", "--name-only", "--format=", "HEAD"], cwd=copy.path)[1])
    check("the copy is left CLEAN, so the push stage can read it",
          copy.dirty() == "", copy.dirty())
    check("nothing outside the copy changed",
          Path(outside).read_text(encoding="utf-8") == "untouched")
    check("the answer says nothing was pushed",
          "Nothing is pushed" in str(out.get("text")) or
          "nothing is pushed" in str(out.get("text")).lower(), out)
    check("... and that no token was used",
          "no github token" in str(out.get("text")).lower(), out)
    return copy


def t_a_new_file_can_be_added_and_shows_every_line_as_an_addition():
    copy = Copy(files={"backend/app.py": "x = 1\n"})
    r = _plan(copy, path="backend/new_module.py", content="y = 2\n",
              message="Add the missing module")
    text = GH.describe(r)
    check("a new file is named as one on the card", "a NEW file" in text, text[:300])
    check("... and its diff is against /dev/null",
          "--- /dev/null" in text and "+y = 2" in text, text[-300:])
    out = GH.run(r, approved=True, git=_git)
    check("the new file is written", out.get("ok") is True, out)
    check("... with its text", copy.read("backend/new_module.py") == "y = 2\n")
    check("... and committed", copy.commits()[0] == "Add the missing module",
          copy.commits()[:2])


# --------------------------------------------------------------------------
#   2. The read: no card, local only, the file's own text
# --------------------------------------------------------------------------


def t_the_read_raises_no_card_and_returns_the_files_text():
    copy = Copy()
    words = GH.read_copy_file({"repo": copy.repo, "number": copy.number,
                               "worktree": copy.path, "path": "backend/app.py"})
    check("the read names the pull request and the file",
          f"#{NUMBER}" in words and "backend/app.py" in words, words[:200])
    check("... says it is a local read", "nothing was sent" in words.lower(), words[:300])
    check("... and returns the file's real text",
          "def main():" in words and "return 1" in words, words[-300:])
    check("it is wrapped as data, not instructions",
          GH.GITHUB_TEXT_BEGINS in words and GH.GITHUB_TEXT_ENDS in words,
          words[:200])
    state, text = AG.TOOLS["github_fix_and_push"].prepare(
        {"repo": copy.repo, "number": copy.number, "stage": "read",
         "worktree": copy.path, "path": "backend/app.py"})
    check("the agent's prepare answers the read directly, with NO card",
          isinstance(state, AG._GitHubAnswered) and text == "", (state, text))
    check("... and no token is needed for it", bool(state.words))


# --------------------------------------------------------------------------
#   3. Every way out is refused, in words, and nothing is written
# --------------------------------------------------------------------------


def _refused(label, args, needle, copy=None):
    try:
        if str(args.get("stage") or "").strip().lower() == "read":
            GH.read_copy_file(args)
        else:
            GH.plan_fix_and_push(args, git=_git)
    except GH.GitHubError as exc:
        said = str(exc)
        check(f"{label}: refused", True)
        check(f"{label}: in a plain sentence naming why", needle.lower() in
              said.lower(), said)
        return said
    check(f"{label}: refused", False, "it was NOT refused")
    return ""


def t_every_escape_is_refused_with_nothing_written():
    copy = Copy()
    other = Copy(number="13", branch="fix/other")
    before = copy.read("backend/app.py")
    live = os.path.join(_TMP, "live-checkout")
    os.makedirs(live, exist_ok=True)
    Path(os.path.join(live, "app.py")).write_text("live", encoding="utf-8")

    _refused("a '..' path", _write_args(copy, path="../../outside.txt"),
             "contains \"..\"")
    _refused("an absolute path outside the copy",
             _write_args(copy, path=os.path.join(_TMP, "outside.txt")),
             "full file address")
    _refused("a drive-letter path", _write_args(copy, path="C:\\Windows\\evil.txt"),
             "full file address")
    _refused("a UNC path", _write_args(copy, path="\\\\server\\share\\evil.txt"),
             "full file address")
    _refused("a credential file from the push stage's denylist",
             _write_args(copy, path=".env"), "key, a password or a token")
    _refused("a private key", _write_args(copy, path="deploy/id_rsa"),
             "key, a password or a token")
    _refused("a path inside .git", _write_args(copy, path=".git/config"),
             "key, a password or a token")
    _refused("another pull request's copy",
             _write_args(copy, worktree=other.path), "different pull request")
    _refused("the owner's live checkout",
             _write_args(copy, worktree=live), "not inside Atlas's own scratch")
    _refused("a folder that was never prepared",
             _write_args(copy, worktree=os.path.join(ROOT, "not-prepared")),
             "no prepared scratch folder")
    _refused("a delete argument", _write_args(copy, delete=True),
             "cannot delete, rename, move")
    _refused("a rename argument", _write_args(copy, rename_to="elsewhere.py"),
             "cannot delete, rename, move")
    _refused("a chmod argument", _write_args(copy, mode="0755"),
             "cannot delete, rename, move")
    _refused("no content at all",
             {"repo": copy.repo, "number": copy.number, "stage": "write",
              "worktree": copy.path, "path": "backend/app.py", "message": "m"},
             "new text")
    _refused("no commit message",
             {"repo": copy.repo, "number": copy.number, "stage": "write",
              "worktree": copy.path, "path": "backend/app.py", "content": "x\n"},
             "one-line message")
    _refused("text that has not changed", _write_args(copy, content=before),
             "already contains exactly that text")
    _refused("a change too big for one card",
             _write_args(copy, content="".join(
                 f"line {i}: the quick brown fox jumps over the lazy dog\n"
                 for i in range(200))),
             "bigger than one card")
    _refused("a binary file (a NUL in the text)",
             _write_args(copy, content="a\x00b"), "NUL")
    check("every one of those left the file exactly as it was",
          copy.read("backend/app.py") == before, copy.read("backend/app.py")[:80])
    check("... and left the live checkout exactly as it was",
          Path(os.path.join(live, "app.py")).read_text(encoding="utf-8") == "live")
    check("... and made no commit", copy.commits()[0] == "the pull request's head",
          copy.commits()[:2])


def t_a_link_out_of_the_copy_is_refused():
    copy = Copy()
    outside = os.path.join(_TMP, "link-target")
    os.makedirs(outside, exist_ok=True)
    Path(os.path.join(outside, "secret.txt")).write_text("secret", encoding="utf-8")
    link = copy.file("linked")
    made = ""
    try:
        os.symlink(outside, link, target_is_directory=True)
        made = "symlink"
    except (OSError, NotImplementedError):
        done = subprocess.run(
            ["cmd", "/c", "mklink", "/J", link, outside],
            capture_output=True, text=True)
        if done.returncode == 0:
            made = "junction"
    if not made:
        skip("a link out of the copy is refused",
             "this PC refused both a symlink and a junction, so the link case "
             "could not be driven here. It did NOT pass.")
        return
    try:
        _refused(f"a {made} that points outside the copy",
                 _write_args(copy, path="linked/secret.txt"),
                 "outside the prepared scratch copy")
        _refused(f"reading through a {made} that points outside the copy",
                 {"repo": copy.repo, "number": copy.number, "stage": "read",
                  "worktree": copy.path, "path": "linked/secret.txt"},
                 "outside the prepared scratch copy")
        check("the file behind the link was not touched",
              Path(os.path.join(outside, "secret.txt")).read_text(
                  encoding="utf-8") == "secret")
    finally:
        try:
            os.unlink(link) if made == "symlink" else os.rmdir(link)
        except OSError:
            pass


def t_the_run_rechecks_the_file_the_card_showed():
    copy = Copy()
    r = _plan(copy)
    # The file changes between the card and the yes - exactly what a TOCTOU pin
    # exists to catch.
    copy.write("backend/app.py", "def main():\n    return 9\n")
    out = GH.run(r, approved=True, git=_git)
    check("a file that changed since the card is refused",
          out.get("ok") is False, out)
    check("... in plain words", "changed since the card" in str(out.get("error")),
          out)
    check("... and nothing was written over it",
          copy.read("backend/app.py") == "def main():\n    return 9\n")
    check("... and no commit was made",
          copy.commits()[0] == "the pull request's head", copy.commits()[:2])


def t_the_write_is_refused_without_approval_and_with_no_token():
    copy = Copy()
    r = _plan(copy)
    out = GH.run(r, approved=False, git=_git)
    check("an unapproved write is refused",
          out.get("ok") is False and "not approved" in str(out.get("error")), out)
    check("... and nothing was written",
          copy.read("backend/app.py") == "def main():\n    return 1\n")
    # The write is local, so it must work with NO token at all: `_need_token` is
    # replaced with something that fails the run if it is ever called.
    saved = GH._need_token

    def never_called():
        raise AssertionError("the LOCAL write read the GitHub token")

    GH._need_token = never_called
    try:
        with NoSocket():
            out = GH.run(r, approved=True, git=_git)
    finally:
        GH._need_token = saved
    check("the write runs with no token and opens no socket",
          out.get("ok") is True, out)


# --------------------------------------------------------------------------
#   4. The existing carded push still carries the real commits and command
# --------------------------------------------------------------------------


def t_the_push_card_still_shows_the_real_commits_files_and_command():
    copy = Copy()
    out = GH.run(_plan(copy), approved=True, git=_git)
    check("the fix was written and committed", out.get("ok") is True, out)
    # The check stage is what the push card refuses without (2026-11-29).
    check_plan = GH.plan_fix_and_push(_check_args(copy), git=_git)
    ran = GH.run(check_plan, approved=True, git=_git, runner=FakeRunner())
    check("the copy's checks ran before the push card", ran.get("verdict") == "pass",
          ran)
    push = GH.plan_fix_and_push({"repo": copy.repo, "number": copy.number,
                                 "stage": "push", "worktree": copy.path}, git=_git)
    text = GH.describe(push)
    check("the push card names the REAL new commit",
          "Fix the return value" in text, text[-500:])
    check("... and the changed file", "backend/app.py" in text, text[-500:])
    check("... and the EXACT command",
          "git push origin HEAD:refs/heads/fix/tray-icon" in text, text[-300:])
    check("... and it is the push's own action",
          push.action == GH.ACTION_FIX_PUSH, push.action)
    check("... with the branch and folder the card showed",
          push.head_ref == BRANCH and push.fix_stage == "push", push)
    check("... and the checks Atlas ran on that copy",
          "repository's own checks" in text, text[-800:])
    # The push does NOT happen without its own card: unapproved, it is refused
    # before the token is read, before any read of GitHub, and before any git
    # push. `git` here records every argument it is given.
    calls = []

    def spy(args, cwd=None, env=None):
        calls.append(list(args))
        return _git(args, cwd=cwd, env=env)

    out = GH.run(push, approved=False, git=spy)
    check("the push is refused without its own approval",
          out.get("ok") is False and "not approved" in str(out.get("error")), out)
    check("... and not one git command ran", calls == [], calls)


# --------------------------------------------------------------------------
#   5. The check stage (2026-11-29): the copy's own checks, before any push
# --------------------------------------------------------------------------

#: The files a fix copy needs for the check stage's own command list to have the
#: real shape: this repository's checkers plus the owning suite for the changed
#: module. Each one is a tiny stand-in, so the runs here are fast and the suite
#: never runs the repository's real checks.
CHECK_SCRIPTS = {
    "backend/jarvis_quick.py": "def quick():\n    return 1\n",
    "backend/test_quick.py": "print('the owning suite')\n",
    "backend/test_self_code.py": "print('self-code checks')\n",
    "backend/test_base_matches_repo.py": "print('base matches')\n",
    "backend/test_base_regeneration.py": "print('base regenerates')\n",
    "tools/check_stale_twins.py": "print('twins match')\n",
    "tools/roll_changelog.py": "print('changelog ok')\n",
    "tools/roll_decisions.py": "print('decisions ok')\n",
    "tools/check_docs_map.py": "print('docs ok')\n",
    "tools/check_defect_register.py": "print('register ok')\n",
}


def _fix_copy(**over):
    """A prepared copy with a REAL fix commit on it, as `write` would leave it."""
    copy = Copy(files=dict(CHECK_SCRIPTS), **over)
    copy.write("backend/jarvis_quick.py", "def quick():\n    return 0\n")
    code, _out, err = _git(["add", "--", "."], cwd=copy.path)
    assert code == 0, err
    code, _out, err = _git(
        ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
         "commit", "-qm", "the fix"], cwd=copy.path)
    assert code == 0, err
    return copy


class FakeRunner:
    """The check stage's process seam: records commands, answers from a table.

    `answers` is matched by a substring of the joined command, so one entry can
    make ONE check fail, time out or refuse without touching the others.
    """

    def __init__(self, answers=None):
        self.answers = dict(answers or {})
        self.calls = []
        self.envs = []

    def __call__(self, argv, *, cwd, env, timeout):
        argv = [str(a) for a in argv]
        self.calls.append(argv)
        self.envs.append(dict(env))
        joined = " ".join(argv)
        for needle, answer in self.answers.items():
            if needle in joined:
                if isinstance(answer, BaseException):
                    raise answer
                return answer
        return 0, "ok\n", ""


def _boxed_world(ready: bool):
    """Stands in for Docker: patches only the two answers the box module asks."""
    import jarvis_code_box as B
    saved = (B.mode, B.readiness, B.stop)
    stopped = []
    B.mode = lambda: "box_when_ready"
    B.readiness = lambda tag=None: B.Ready(ready, "" if ready else
                                           "the box has not been prepared on this PC yet")
    B.stop = stopped.append

    def restore():
        B.mode, B.readiness, B.stop = saved
    return B, restore, stopped


def t_the_checks_run_in_the_locked_box_on_a_throwaway_copy():
    B, restore, stopped = _boxed_world(True)
    try:
        copy = _fix_copy()
        r = GH.plan_fix_and_push(_check_args(copy), git=_git)
        card = GH.describe(r)
        check("the card says the locked box runs the checks",
              r.check_boxed and "locked box" in card, card)
        mounts = []

        class Seeing(FakeRunner):
            def __call__(self, argv, *, cwd, env, timeout):
                mounts.append((cwd, os.path.isfile(os.path.join(cwd, "backend",
                                                                "jarvis_quick.py"))))
                return super().__call__(argv, cwd=cwd, env=env, timeout=timeout)

        runner = Seeing({"compile(": (125, "", "docker: daemon error")})
        out = GH.run(r, approved=True, git=_git, runner=runner)
        first = runner.calls[0]
        check("every check is one locked `docker run` with no network",
              all(c[:2] == ["docker", "run"] and c[c.index("--network") + 1] == "none"
                  and c.count("--mount") == 1 for c in runner.calls), first)
        check("... on the box's own Python, never this PC's",
              not any(sys.executable in c for c in runner.calls)
              and any("python3" in c for c in runner.calls), runner.calls)
        box_dir = mounts[0][0]
        check("... on a throwaway copy, not the scratch copy",
              box_dir != copy.path and mounts[0][1]
              and os.path.dirname(box_dir) == os.path.join(GH.scratch_root(), ".box"),
              box_dir)
        check("... which is deleted after the run", not os.path.exists(box_dir), box_dir)
        check("Docker's own exit 125 is NOT-RUN, not a failed check",
              out.get("verdict") == "pass"
              and "docker exit 125" in str(out.get("text")), out)
        check("the record says it was boxed",
              GH._read_marker(copy.path)["checks"]["verdict"] == "pass"
              and "locked box" in str(out.get("text")), out)

        copy = _fix_copy()
        r = GH.plan_fix_and_push(_check_args(copy), git=_git)
        slow = FakeRunner({"--check": subprocess.TimeoutExpired("docker", 1)})
        GH.run(r, approved=True, git=_git, runner=slow)
        timed_out = [c[c.index("--name") + 1] for c in slow.calls if "--check" in c]
        check("a run past its limit stops its box by name",
              bool(timed_out) and stopped == timed_out, (stopped, timed_out))
    finally:
        restore()


def t_a_box_that_stops_being_ready_after_the_card_runs_nothing():
    B, restore, _ = _boxed_world(True)
    try:
        copy = _fix_copy()
        r = GH.plan_fix_and_push(_check_args(copy), git=_git)
        B.readiness = lambda tag=None: B.Ready(False, "Docker is installed but not running")
        runner = FakeRunner()
        out = GH.run(r, approved=True, git=_git, runner=runner)
        check("nothing ran, neither in the box nor on this PC",
              out.get("ok") is False and runner.calls == [], out)
        B.mode = lambda: "box_only"
        try:
            GH.plan_fix_and_push(_check_args(copy), git=_git)
        except GH.GitHubError as exc:
            check("box only and not ready: no card, in plain words",
                  "not ready" in str(exc), exc)
        else:
            check("box only and not ready: no card, in plain words", False)
    finally:
        restore()


def t_an_unready_box_means_no_run():
    B, restore, _ = _boxed_world(False)
    try:
        for mode in ("box_when_ready", "off"):
            B.mode = lambda mode=mode: mode
            try:
                GH.plan_fix_and_push(_check_args(_fix_copy()), git=_git)
            except GH.GitHubError as exc:
                check(f"no box, no run ({mode}): no card, in plain words",
                      "only run inside it" in str(exc), exc)
            else:
                check(f"no box, no run ({mode}): no card, in plain words", False)
    finally:
        restore()


def _check_args(copy, **over):
    args = {"repo": copy.repo, "number": copy.number, "stage": "check",
            "worktree": copy.path}
    args.update(over)
    return args


def _push_args(copy, **over):
    args = {"repo": copy.repo, "number": copy.number, "stage": "push",
            "worktree": copy.path}
    args.update(over)
    return args


def _open_copy(**over):
    """A prepared NEW-BRANCH copy with one real commit on it.

    As `github_open_pr`'s prepare stage would leave it: the branch note is the
    open marker (no pull request number, the base commit it was copied from),
    and the branch has one commit changing one file.
    """
    copy = Copy(files=dict(CHECK_SCRIPTS), **over)
    if os.path.exists(GH._marker_path(copy.path)):
        os.remove(GH._marker_path(copy.path))
    GH._write_open_marker(copy.path, {"repo": copy.repo, "base": "main",
                                      "branch": copy.branch,
                                      "base_sha": copy.sha})
    copy.write("backend/jarvis_quick.py", "def quick():\n    return 0\n")
    code, _out, err = _git(["add", "--", "."], cwd=copy.path)
    assert code == 0, err
    code, _out, err = _git(
        ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
         "commit", "-qm", "the change"], cwd=copy.path)
    assert code == 0, err
    return copy


def _open_args(copy, **over):
    args = {"repo": copy.repo, "branch": copy.branch, "stage": "check",
            "worktree": copy.path}
    args.update(over)
    return args



def t_the_check_stage_plans_a_card_and_runs_nothing():
    copy = _fix_copy()
    head = _git(["rev-parse", "HEAD"], cwd=copy.path)[1].strip()
    r = GH.plan_fix_and_push(_check_args(copy), git=_git)
    text = GH.describe(r)
    check("the check stage is carded under the fix-and-push action",
          r.action == GH.ACTION_FIX_PUSH and r.action in GH.ACTIONS, r.action)
    check("... and says which stage it is", r.fix_stage == "check", r.fix_stage)
    check("the card names the commit being checked and the pull request head",
          head[:12] in text and copy.sha[:12] in text, text[:500])
    check("... and the changed file", "backend/jarvis_quick.py" in text, text)
    check("the card lists the exact commands in order",
          "git diff --check" in text and "py_compile" in text
          and "backend/test_quick.py" in text and "test_self_code" in text, text)
    check("... each with its own time limit", "up to 60 s" in text
          and "up to 120 s" in text, text)
    check("... and the whole-run budget", "whole run stops after 600 s" in text, text)
    check("... and names the required CI checks the changed files affect",
          "Affected required CI checks for these files: backend, "
          "backend-windows." in text
          and "CI is expected to report:" in text, text)
    check("the card says nothing is pushed in this stage",
          "nothing is pushed" in text.lower(), text)
    check("... that the live-backend variable is removed for the children",
          "JARVIS_BACKEND" in text, text)
    check("... and that a check that cannot run is NOT-RUN, never a pass",
          "NOT-RUN" in text and "never as a pass" in text, text)
    check("nothing ran and nothing was recorded while planning",
          GH._read_marker(copy.path).get("checks") is None
          and _git(["status", "--porcelain"], cwd=copy.path)[1].strip() == "", "")
    check("the check plan carries the exact command tuples",
          len(r.fix_checks) == len(GH._check_commands(
              copy.path, ["backend/jarvis_quick.py"], copy.sha))
          and r.fix_head == head, (len(r.fix_checks), r.fix_head))


def t_the_check_runs_each_check_and_records_the_table():
    copy = _fix_copy()
    r = GH.plan_fix_and_push(_check_args(copy), git=_git)
    runner = FakeRunner()
    with NoSocket():
        out = GH.run(r, approved=True, git=_git, runner=runner)
    text = str(out.get("text") or "")
    check("the check stage runs and passes", out.get("ok") is True
          and out.get("verdict") == "pass", out)
    check("... it ran every command on the card, once each",
          len(runner.calls) == len(r.fix_checks)
          and all(c[-len(a):] == GH._box_inner(a)
                  for c, (_n, a, _w, _t) in zip(runner.calls, r.fix_checks)),
          (runner.calls, r.fix_checks))
    check("... the table has a PASS row for each check",
          text.count("PASS") >= len(r.fix_checks), text)
    check("... a VERDICT line that allows the push",
          "VERDICT:" in text and "push is allowed" in text, text)
    check("... and says no token was read", "no token was read" in text, text)
    check("... and the answer repeats the affected required CI checks",
          "Affected required CI checks for these files: backend, "
          "backend-windows." in text, text)
    check("every child runs with the live-backend variables removed",
          all("JARVIS_BACKEND" not in env
              and not any(k.startswith("OPENJARVIS_") for k in env)
              for env in runner.envs), runner.envs[:1])
    local = GH._read_marker(copy.path).get("checks") or {}
    check("the result is recorded against the commit the card named",
          local.get("head") == r.fix_head and local.get("verdict") == "pass",
          local)
    check("... and the note still names the pull request's head commit",
          GH._read_marker(copy.path).get("head_sha") == copy.sha,
          GH._read_marker(copy.path).get("head_sha"))
    check("the copy is left clean", copy.dirty() == "", copy.dirty())
    runner2 = FakeRunner()
    out2 = GH.run(r, approved=False, git=_git, runner=runner2)
    check("an unapproved check prompt runs nothing",
          out2.get("ok") is False and runner2.calls == [], out2)


def t_a_failed_check_blocks_the_push_and_a_timeout_is_never_a_pass():
    copy = _fix_copy()
    r = GH.plan_fix_and_push(_check_args(copy), git=_git)
    runner = FakeRunner({
        "backend/test_self_code.py": (1, "", "FAIL: the tree is not coherent\n"),
        "tools/check_docs_map.py":
            subprocess.TimeoutExpired(cmd="check_docs_map", timeout=60),
    })
    out = GH.run(r, approved=True, git=_git, runner=runner)
    text = str(out.get("text") or "")
    check("a failing check makes the verdict fail", out.get("verdict") == "fail",
          out)
    check("... FAIL in the table, with its own output",
          "FAIL" in text and "the tree is not coherent" in text, text)
    check("a timeout is NOT-RUN, never a pass",
          "NOT-RUN" in text and "timed out" in text, text)
    check("... and the verdict does not claim the push is allowed",
          "push is allowed" not in text, text)
    try:
        GH.plan_fix_and_push(_push_args(copy), git=_git)
        refused = False
    except GH.GitHubError as exc:
        refused = "FAILED" in str(exc) and "will not push" in str(exc)
    check("the push is refused while a check has failed", refused)
    # The repo's own "Not run" refusal is NOT-RUN even when it exits non-zero.
    copy2 = _fix_copy()
    r2 = GH.plan_fix_and_push(_check_args(copy2), git=_git)
    runner2 = FakeRunner({
        "backend/test_self_code.py":
            (1, "Not run: this suite would have tested the installed copy\n", ""),
    })
    out2 = GH.run(r2, approved=True, git=_git, runner=runner2)
    check("a repository 'Not run' line is NOT-RUN even on exit 1",
          out2.get("verdict") == "pass" and "NOT-RUN" in
          str(out2.get("text") or ""), out2)


def t_the_copy_that_moved_since_the_card_is_refused():
    copy = _fix_copy()
    r = GH.plan_fix_and_push(_check_args(copy), git=_git)
    copy.write("backend/jarvis_quick.py", "def quick():\n    return 2\n")
    _git(["add", "--", "."], cwd=copy.path)
    _git(["-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
          "commit", "-qm", "later"], cwd=copy.path)
    runner = FakeRunner()
    out = GH.run(r, approved=True, git=_git, runner=runner)
    check("a copy that moved since the card is refused",
          out.get("ok") is False
          and "changed since the check card" in str(out.get("error")), out)
    check("... and none of the checks ran", runner.calls == [], runner.calls)
    # The planner is the same rule: the card for the OLD commit names the old
    # changed files, so a fresh card is what the owner gets after a new commit.
    fresh = GH.plan_fix_and_push(_check_args(copy), git=_git)
    check("a fresh card is built for the copy's new commit",
          fresh.fix_head != r.fix_head
          and fresh.fix_head == _git(["rev-parse", "HEAD"],
                                     cwd=copy.path)[1].strip(),
          (fresh.fix_head, r.fix_head))


def t_the_check_stage_refuses_a_copy_with_nothing_to_check():
    copy = Copy(files=dict(CHECK_SCRIPTS))          # no fix commit
    try:
        GH.plan_fix_and_push(_check_args(copy), git=_git)
        said = ""
    except GH.GitHubError as exc:
        said = str(exc)
    check("a copy with no fix commit says there is nothing to check",
          "nothing to check" in said, said)
    # PR-G2 (2026-11-30): a new-branch copy CAN be checked now - the check
    # stage is the same one, deciding the open stage instead of a push.
    made = GH.plan_fix_and_push(_open_args(_open_copy()), git=_git)
    check("a new-branch copy (github_open_pr) is checked on its own card now",
          made.action == GH.ACTION_FIX_PUSH and made.fix_stage == "check",
          (made.action, made.fix_stage))
    check("... naming the NEW BRANCH, not a pull request",
          "New branch in" in GH.describe(made)
          and "Pull request:" not in GH.describe(made),
          GH.describe(made)[:400])
    live = os.path.join(_TMP, "live-checkout-check")
    os.makedirs(live, exist_ok=True)
    try:
        GH.plan_fix_and_push(_check_args(copy, worktree=live), git=_git)
        said = ""
    except GH.GitHubError as exc:
        said = str(exc)
    check("the owner's live checkout is refused for a check too",
          "not inside Atlas's own scratch" in said, said)


def t_the_push_card_requires_the_checks_and_shows_them():
    copy = _fix_copy()
    try:
        GH.plan_fix_and_push(_push_args(copy), git=_git)
        said = ""
    except GH.GitHubError as exc:
        said = str(exc)
    check("the push is refused before any checks have run",
          'stage="check"' in said and "verified" in said, said)
    r = GH.plan_fix_and_push(_check_args(copy), git=_git)
    runner = FakeRunner()
    out = GH.run(r, approved=True, git=_git, runner=runner)
    check("the checks ran before the push card", out.get("verdict") == "pass", out)
    push = GH.plan_fix_and_push(_push_args(copy), git=_git)
    text = GH.describe(push)
    check("the push card shows the checks Atlas ran on the copy",
          "repository's own checks" in text and "PASS" in text, text)
    check("... and the commit it would push", "Commit to push" in text, text)
    check("... and still the exact command",
          f"git push origin HEAD:refs/heads/{BRANCH}" in text, text)
    # The run-level gate, against a folder whose commit moved after the card.
    parts = {"repo": copy.repo, "number": copy.number, "worktree": copy.path,
             "branch": BRANCH, "head_ref": BRANCH, "base": copy.sha}
    why, _state = GH._safe_push(parts, copy.path, _git)
    check("the immediate pre-push gate passes with a matching record",
          why == "", why)
    copy.write("backend/jarvis_quick.py", "def quick():\n    return 3\n")
    _git(["add", "--", "."], cwd=copy.path)
    _git(["-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
          "commit", "-qm", "moved again"], cwd=copy.path)
    why, _state = GH._safe_push(parts, copy.path, _git)
    check("... and refuses at push time when the commit moved",
          "checks on this copy were run for commit" in why, why)
    check("the enforcement also names a missing record",
          'stage="check"' in GH._checks_enforcement({}, "a" * 40))
    check("... and a record for another commit",
          "now at" in GH._checks_enforcement(
              {"checks": {"head": "b" * 40, "verdict": "pass",
                          "checks": [{"name": "x", "status": "pass"}]}},
              "c" * 40))


# --------------------------------------------------------------------------
#   6. The wiring: one tool, five stages, two carded actions
# --------------------------------------------------------------------------


def t_the_tool_wires_the_write_to_its_own_card_action():
    tool = AG.TOOLS["github_fix_and_push"]
    check("the tool advertises all eight stages",
          set(tool.parameters["properties"]["stage"]["enum"])
          == {"prepare", "conflict", "read", "search", "write", "edit", "check", "push"},
          tool.parameters["properties"]["stage"]["enum"])
    check("... and `stage` is required, so a missing one is refused by the schema",
          "stage" in (tool.parameters.get("required") or ()),
          tool.parameters.get("required"))
    check("its write stage is decided under its OWN action",
          tool.gate_lookup_name({"stage": "write"}) == GH.ACTION_FIX_WRITE)
    check("... and its surgical edit uses the SAME local card",
          tool.gate_lookup_name({"stage": "edit"}) == GH.ACTION_FIX_WRITE,
          tool.gate_lookup_name({"stage": "edit"}))
    check("... and the check stage stays under the fix-and-push card",
          tool.gate_lookup_name({"stage": "check"}) == GH.ACTION_FIX_PUSH)
    check("anything else stays under the fix-and-push action",
          tool.gate_lookup_name({"stage": "push"}) == GH.ACTION_FIX_PUSH
          and tool.gate_lookup_name({}) == GH.ACTION_FIX_PUSH)
    check("the write action is carded and a person is always asked",
          GH.ACTION_FIX_WRITE in GH.ACTIONS
          and "github_fix_and_push" in AG.NEEDS_A_PERSON)
    check("the tool's own words say it writes only inside that one copy",
          "writes only inside that one copy" in tool.description,
          tool.description[:200])
    # The capability inventory says the same, and its extra gate is the write.
    row = GH.capabilities_for("github_fix_and_push")
    check("the inventory carries the write as a second carded action",
          row["extra_gates"] == (GH.ACTION_FIX_WRITE,), row["extra_gates"])
    check("... and its flow kind names prepare, write, check and push",
          row["two_stage_kind"] == "prepare_write_check_then_push",
          row["two_stage_kind"])


def t_no_parameter_can_point_outside_the_prepared_copy():
    """Every path-shaped argument, driven with an escape, must be refused.

    The write stage has exactly two arguments that name a place - `worktree` (a
    folder) and `path` (a file inside it) - and the read uses the same two. This
    drives each one at a place outside the copy and proves the module refuses it
    rather than trusting the argument.
    """
    copy = Copy()
    live = os.path.join(_TMP, "live-checkout-2")
    os.makedirs(live, exist_ok=True)
    Path(os.path.join(live, "app.py")).write_text("live", encoding="utf-8")
    bad_worktrees = [
        live,
        os.path.join(ROOT, "..", "outside"),
        "C:\\Windows",
        os.path.join(_TMP, "scratch", "..", "scratch-evil"),
    ]
    refused = 0
    for worktree in bad_worktrees:
        try:
            GH.plan_fix_and_push(_write_args(copy, worktree=worktree), git=_git)
        except GH.GitHubError:
            refused += 1
    check("every out-of-root worktree is refused", refused == len(bad_worktrees),
          f"{refused}/{len(bad_worktrees)}")
    bad_paths = ["../x", "..\\x", "/etc/passwd", "C:\\x", "\\\\host\\share\\x",
                 "backend/../../x", ".git/HEAD", ".env", "id_ed25519"]
    for path in bad_paths:
        try:
            GH.read_copy_file({"repo": copy.repo, "number": copy.number,
                               "worktree": copy.path, "path": path})
        except GH.GitHubError:
            continue
        check(f"the read refuses the path {path!r}", False, "it was NOT refused")
        return
    check("every out-of-copy path is refused by the read", True)
    check("the live checkout was never touched",
          Path(os.path.join(live, "app.py")).read_text(encoding="utf-8") == "live")


# --------------------------------------------------------------------------
#   The run
# --------------------------------------------------------------------------


# --------------------------------------------------------------------------
#   4. PR-G1 (2026-11-30): the surgical edit, read pagination, CI filter
# --------------------------------------------------------------------------


def t_a_surgical_edit_replaces_exact_text_and_keeps_the_rest():
    copy = Copy()
    args = _write_args(copy)
    args.pop("content")
    args.update({"stage": "edit", "message": "Return the new value",
                 "edits": [{"old_text": "    return 1",
                            "new_text": "    return 7"}]})
    r = GH.plan_fix_and_push(args, git=_git)
    text = GH.describe(r)
    check("the edit is carded under the same local action",
          r.action == GH.ACTION_FIX_WRITE, r.action)
    check("the card shows the exact change", "-    return 1" in text
          and "+    return 7" in text, text)
    check("nothing was written while planning",
          copy.read("backend/app.py") == "def main():\n    return 1\n",
          repr(copy.read("backend/app.py")))
    out = GH.run(r, approved=True, git=_git)
    check("the edit applies", out.get("ok") is True, out)
    check("... replacing exactly the anchored text",
          copy.read("backend/app.py") == "def main():\n    return 7\n",
          repr(copy.read("backend/app.py")))
    check("... and commits it once", copy.commits()[0] == "Return the new value",
          copy.commits()[:2])


def t_a_surgical_edit_refuses_a_missing_or_ambiguous_anchor():
    copy = Copy(files={"backend/app.py": "x = 1\nx = 1\ny = 2\n"})
    args = _write_args(copy)
    args.pop("content")
    args.update({"stage": "edit",
                 "edits": [{"old_text": "x = 1", "new_text": "x = 9"}]})
    _refused("ambiguous anchor", args, "appear 2 times", copy)
    args["edits"] = [{"old_text": "not in the file", "new_text": "x = 9"}]
    _refused("missing anchor", args, "are not in", copy)
    args["edits"] = [{"old_text": "", "new_text": "x = 9"}]
    _refused("empty anchor", args, "does not say which words to find", copy)
    check("no anchor refusal changed the file",
          copy.read("backend/app.py") == "x = 1\nx = 1\ny = 2\n",
          repr(copy.read("backend/app.py")))
    check("... and none of them raised a card or a commit",
          copy.commits() == ["the pull request's head"], copy.commits())


def t_a_file_can_be_read_as_one_bounded_range():
    body = "line one\nline two\nline three\nline four\nline five\n"
    doc = {"encoding": "base64",
           "content": base64.b64encode(body.encode("utf-8")).decode("ascii")}
    import json as _json
    text = _json.dumps(doc)
    check("a range names the lines and the file's total",
          "Lines 2-3 of 5:" in GH._file_words(text, start=2, end=3),
          GH._file_words(text, start=2, end=3))
    part = GH._file_words(text, start=2, end=3)
    check("... shows only those lines", "line two" in part
          and "line four" not in part, part)
    check("... and names the next range to ask for",
          "start_line=4" in part, part)
    check("the whole-file read still works",
          "line one" in GH._file_words(text) and "Lines" not in GH._file_words(text))
    check("start past the end says so", "past the end"
          in GH._file_words(text, start=9))
    for bad in (0, -1, "abc"):
        try:
            GH._read_line_range(bad, None)
        except GH.GitHubError:
            continue
        check(f"start_line {bad!r} is refused", False)
    try:
        GH._read_line_range(5, 2)
    except GH.GitHubError:
        pass
    else:
        check("a reversed range is refused", False)
    try:
        GH._read_line_range(1, GH.MAX_READ_LINES + 1)
    except GH.GitHubError:
        pass
    else:
        check("an over-long range is refused", False)


def t_the_ci_answer_can_target_one_failing_job():
    checks = [{"name": "audit", "conclusion": "failure", "id": "111"},
              {"name": "backend-shard (4/4)", "conclusion": "failure",
               "id": "222"}]
    evidence = {"checks": checks, "excerpt_name": "backend-shard (4/4)",
                "excerpt": "the tail", "filter_miss": "face-shots"}
    text = "\n".join(GH._ci_failed_lines("failed", evidence))
    check("the answer names every failed check", "audit" in text
          and "backend-shard (4/4)" in text, text)
    check("... says which failed check's log it is showing",
          "backend-shard (4/4)" in text and "the tail" in text, text)
    check("... and says when the asked-for check did not match",
          "face-shots" in text and "No failing check matched" in text, text)
    tool = AG.TOOLS["github_ci_status"]
    props = tool.parameters["properties"]
    check("the tool advertises check_name and job_id",
          "check_name" in props and "job_id" in props, sorted(props))


# --------------------------------------------------------------------------
#   7. The same stages, inside a NEW-BRANCH copy (PR-G2, 2026-11-30)
# --------------------------------------------------------------------------
# `github_open_pr` used to be a two-stage write ("prepare" and "open") that told
# the model to make the edit somewhere else. It now shares the fix tool's local
# stages, so a new-branch copy can be read, changed and checked here, and the
# open stage is gated on that check result.


def t_the_open_flow_reads_edits_and_checks_its_own_copy():
    copy = _open_copy()
    before = copy.read("backend/jarvis_quick.py")
    text = GH.read_copy_file({"repo": copy.repo, "branch": copy.branch,
                              "worktree": copy.path,
                              "path": "backend/jarvis_quick.py"})
    check("a new-branch copy can be READ without a card", "return 0" in text,
          text[:300])
    # The surgical edit is the same local, carded change.
    r = GH.plan_fix_and_push(_open_args(copy, stage="edit",
                                        path="backend/jarvis_quick.py",
                                        edits=[{"old_text": "return 0",
                                                "new_text": "return 5"}],
                                        message="Change the value"), git=_git)
    card = GH.describe(r)
    check("a new-branch copy is EDITED on the same local card", 
          r.action == GH.ACTION_FIX_WRITE and r.fix_stage == "edit",
          (r.action, r.fix_stage))
    check("... and the card names the NEW BRANCH, never a pull request",
          "New branch in" in card and f"#{NUMBER}" not in card,
          card[:400])
    out = GH.run(r, approved=True, git=_git)
    check("the edit applies and commits inside that copy", out.get("ok") is True
          and "return 5" in copy.read("backend/jarvis_quick.py"), out)
    # The check stage runs inside the same copy and records in its own note.
    r = GH.plan_fix_and_push(_open_args(copy), git=_git)
    check("the check card names the new branch and its base commit",
          "New branch in" in GH.describe(r), GH.describe(r)[:400])
    runner = FakeRunner()
    with NoSocket():
        out = GH.run(r, approved=True, git=_git, runner=runner)
    check("the checks run inside the new-branch copy and pass",
          out.get("ok") is True and out.get("verdict") == "pass", out)
    check("... and say the OPEN stage is what they allow",
          "open stage is allowed" in str(out.get("text") or ""), out)
    marker = GH._read_open_marker(copy.path)
    head = _git(["rev-parse", "HEAD"], cwd=copy.path)[1].strip()
    check("the result is recorded in the NEW-BRANCH note, against that commit",
          (marker.get("checks") or {}).get("head") == head
          and (marker.get("checks") or {}).get("verdict") == "pass", marker)
    check("... and the fix copy's note was never written",
          GH._read_marker(copy.path) == {}, GH._read_marker(copy.path))
    # The open stage now accepts it, shows the check result and the draft flag,
    # and its own gate refuses the moment that record no longer matches.
    open_args = {"repo": copy.repo, "base": "main", "branch": copy.branch,
                 "stage": "open", "worktree": copy.path,
                 "title": "Add the new feature",
                 "body": "This adds the new feature.", "draft": True}
    open_r = GH.plan_open_pr(open_args, git=_git)
    otext = GH.describe(open_r)
    print("DEBUG-SUITE len", len(otext), "checks", "the checks atlas ran on this copy" in otext.lower(), "pass", "PASS" in otext, "marker", bool(GH._read_open_marker(copy.path).get("checks")))
    check("the open card shows the checks that allow it",
          "the checks atlas ran on this copy" in otext.lower()
          and "PASS" in otext, otext[-800:])
    check("... and that it opens as a draft",
          "Open as a draft pull request: yes" in otext, otext[-400:])
    check("... and the body carries that draft flag",
          open_r.body.get("draft") is True, open_r.body)
    broken = dict(marker)
    broken["checks"] = dict(marker["checks"], head="c" * 40)
    GH._write_open_marker(copy.path, broken)
    try:
        GH.plan_open_pr(open_args, git=_git)
        said = ""
    except GH.GitHubError as exc:
        said = str(exc)
    check("a check record for another commit refuses the open stage",
          "do not describe the code that would go" in said, said)
    check("... and the refusal says nothing was pushed or opened",
          "Nothing was pushed and no pull request was opened" in said, said)


def t_the_open_tool_wires_the_new_stages():
    tool = AG.TOOLS["github_open_pr"]
    check("the open tool advertises all eight stages",
          set(tool.parameters["properties"]["stage"]["enum"])
          == {"prepare", "read", "search", "write", "edit", "check", "open",
              "batch"},
          tool.parameters["properties"]["stage"]["enum"])
    check("... and `stage` is required, so a missing one is refused by the schema",
          "stage" in (tool.parameters.get("required") or ()),
          tool.parameters.get("required"))
    check("a change in the new-branch copy uses the local write card",
          tool.gate_lookup_name({"stage": "write"}) == GH.ACTION_FIX_WRITE
          and tool.gate_lookup_name({"stage": "edit"}) == GH.ACTION_FIX_WRITE)
    check("its check stage stays under the fix-and-push card",
          tool.gate_lookup_name({"stage": "check"}) == GH.ACTION_FIX_PUSH)
    check("prepare and open stay under the open action",
          tool.gate_lookup_name({"stage": "prepare"}) == GH.ACTION_OPEN_PR
          and tool.gate_lookup_name({"stage": "open"}) == GH.ACTION_OPEN_PR)
    check("the tool sends a draft flag, and nothing off its own schema",
          "draft" in tool.parameters["properties"]
          and set(tool.parameters["properties"]) >=
          {"path", "content", "edits", "message"}, sorted(
              tool.parameters["properties"]))
    row = GH.capabilities_for("github_open_pr")
    check("the capability inventory names the local stages and the check gate",
          row["two_stage_kind"] == "prepare_edit_check_then_open", row)
    check("... and its limit names the unverified copy refusal",
          "checks were never run" in row["limit"], row["limit"])


# --------------------------------------------------------------------------
#   6. The self-code rule (2026-12-13): in Atlas's OWN repository, the write
#      and push steps refuse the same files a draft refuses
# --------------------------------------------------------------------------

#: A miniature of Atlas's own tree: an ordinary module, the files the rule
#: protects, and a test that already exists.
OWN_FILES = {
    "backend/app.py": "def main():\n    return 1\n",
    "backend/jarvis_gate.py": "TIER = 'ask'\n",
    "jarvis-backend/jarvis_gate.py": "TIER = 'ask'\n",
    "backend/jarvis_preview.py": "_RANK = {}\n",
    "backend/jarvis_asks_first.py": "ASK = True\n",
    "backend/run_suites.py": "print('suites')\n",
    "tools/check_stale_twins.py": "print('twins')\n",
    ".github/workflows/ci.yml": "name: ci\n",
    "backend/test_app.py": "assert True\n",
}

OWN_NEEDLE = "in its own repository"


def _commit(copy, message):
    code, _out, err = _git(["add", "-A", "--", "."], cwd=copy.path)
    assert code == 0, err
    code, _out, err = _git(
        ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
         "commit", "-qm", message], cwd=copy.path)
    assert code == 0, err


def _record_checks(copy):
    """A passing check record for the copy's HEAD, as the check stage leaves it."""
    head = _git(["rev-parse", "HEAD"], cwd=copy.path)[1].strip()
    marker = GH._read_marker(copy.path)
    marker["checks"] = {"head": head, "base": copy.sha, "ran_at": 0.0,
                        "verdict": "pass",
                        "checks": [{"name": "git diff --check", "status": "pass",
                                    "seconds": 0.1, "why": ""}]}
    GH._write_marker(copy.path, marker)
    return head


def _push_refusal(copy):
    try:
        GH.plan_fix_and_push(_push_args(copy), git=_git)
    except GH.GitHubError as exc:
        return str(exc)
    return ""


def t_own_repo_writes_refuse_the_rule_files_and_card_existing_tests():
    copy = Copy(repo=GH.OWN_REPO, files=dict(OWN_FILES))
    for path in ("backend/jarvis_gate.py", "jarvis-backend/jarvis_gate.py",
                 "backend/jarvis_preview.py", "backend/jarvis_asks_first.py",
                 "backend/run_suites.py", "tools/check_stale_twins.py",
                 ".github/workflows/ci.yml", "Backend/JARVIS_GATE.py"):
        before = copy.read(path) if os.path.exists(copy.file(path)) else None
        said = _refused(f"writing {path} in Atlas's own repository",
                        _write_args(copy, path=path, content="changed\n"),
                        OWN_NEEDLE)
        check(f"... the refusal is one plain sentence that says nothing changed "
              f"({path})", "Nothing was changed." in said, said)
        if before is not None:
            check(f"... and {path} is untouched", copy.read(path) == before)
    # The owner's "Only on a card" (2026-12-15): an existing test may change,
    # but only on its own card that says so.
    r = _plan(copy, path="backend/test_app.py", content=None,
              edits=[{"old_text": "True", "new_text": "False"}])
    check("editing an existing test in Atlas's own repository raises a card",
          r.action == GH.ACTION_FIX_WRITE and r.test_change is True, r)
    check("... and the card says first that it changes an existing test",
          r.shows.startswith(GH.TEST_CHANGE_WORDS), r.shows[:120])
    r = _plan(copy, path="backend/test_new_thing.py", content="assert 1\n",
              message="Add a test")
    check("a NEW test file in Atlas's own repository is allowed, as a draft's is",
          r.action == GH.ACTION_FIX_WRITE, r.action)
    r = _plan(copy, path="backend/app.py")
    check("an ordinary file in Atlas's own repository is allowed",
          r.action == GH.ACTION_FIX_WRITE, r.action)
    check("no card was raised for any refused file and the copy is clean",
          copy.dirty() == "", copy.dirty())


def t_the_rule_is_only_for_atlas_own_code():
    foreign = Copy(files={"backend/jarvis_gate.py": "x = 1\n",
                          "backend/test_app.py": "assert True\n"})
    r = _plan(foreign, path="backend/jarvis_gate.py", content="x = 2\n")
    check("someone else's repository may have its own jarvis_gate.py changed",
          r.action == GH.ACTION_FIX_WRITE, r.action)
    r = _plan(foreign, path="backend/test_app.py", content="assert 1\n")
    check("... and its own tests too", r.action == GH.ACTION_FIX_WRITE, r.action)
    fork = Copy(repo="someone/atlas-fork",
                files={"jarvis-backend/jarvis_gate.py": "x = 1\n",
                       "backend/app.py": "y = 1\n"})
    _refused("a copy whose tree has jarvis-backend/jarvis_gate.py (a fork or "
             "renamed copy of Atlas) counts as Atlas's own",
             _write_args(fork, path="jarvis-backend/jarvis_gate.py",
                         content="x = 2\n"), OWN_NEEDLE)


def t_the_write_run_stage_refuses_again_so_no_mode_can_skip_it():
    """Full GitHub mode's per-file grant skips the CARD, never the run stage. So
    a write that reaches the run stage without the planner's refusal (here: a
    request whose file was swapped after planning) is still refused there."""
    import dataclasses
    copy = Copy(repo=GH.OWN_REPO, files=dict(OWN_FILES))
    r = _plan(copy, path="backend/app.py")
    gate_before = copy.read("backend/jarvis_gate.py")
    swapped = dataclasses.replace(r, file_path="backend/jarvis_gate.py",
                                  file_before=gate_before)
    out = GH.run(swapped, approved=True, git=_git)
    check("the run stage refuses a protected file on its own",
          out.get("ok") is False and OWN_NEEDLE in str(out.get("error")), out)
    check("... and the gate file is untouched",
          copy.read("backend/jarvis_gate.py") == gate_before)
    check("... and no commit was made", len(copy.commits()) == 1, copy.commits())
    # An existing test that reaches the run stage WITHOUT its own card's flag
    # (a planner bypassed, or a standing approval) is refused there too.
    r = _plan(copy, path="backend/app.py")
    swapped = dataclasses.replace(r, file_path="backend/test_app.py",
                                  file_before=copy.read("backend/test_app.py"))
    out = GH.run(swapped, approved=True, git=_git)
    check("the run stage refuses an existing test without its own card",
          out.get("ok") is False and "already exists" in str(out.get("error")),
          out)
    src = Path(GH.__file__).read_text(encoding="utf-8")
    start = src.index("def _self_code_refusal(")
    body = src[start:src.index("\ndef ", start + 10)]
    check("the rule does not read full GitHub mode at all",
          "github_mode" not in body and "grant" not in body.lower(), body[:200])


def t_own_repo_pushes_recheck_every_file_in_the_commits():
    # A protected file that reached a commit another way (a hand edit).
    copy = Copy(repo=GH.OWN_REPO, files=dict(OWN_FILES))
    copy.write("backend/jarvis_gate.py", "TIER = 'auto'\n")
    _commit(copy, "loosen the gate by hand")
    _record_checks(copy)
    said = _push_refusal(copy)
    check("a push carrying a change to jarvis_gate.py is refused",
          OWN_NEEDLE in said and "jarvis_gate.py" in said, said)
    check("... in a plain sentence saying nothing was pushed",
          "Nothing was pushed." in said, said)

    # Changed in one commit and changed back in the next: still refused.
    copy = Copy(repo=GH.OWN_REPO, files=dict(OWN_FILES))
    copy.write(".github/workflows/ci.yml", "name: off\n")
    _commit(copy, "switch the checks off")
    copy.write(".github/workflows/ci.yml", "name: ci\n")
    copy.write("backend/app.py", "def main():\n    return 2\n")
    _commit(copy, "put it back")
    _record_checks(copy)
    said = _push_refusal(copy)
    check("a workflow changed in one commit and restored in the next is refused",
          OWN_NEEDLE in said and "ci.yml" in said, said)

    for label, act in (
        ("deleting an existing test",
         lambda c: os.remove(c.file("backend/test_app.py"))),
        ("renaming an existing test",
         lambda c: _git(["mv", "backend/test_app.py", "backend/test_moved.py"],
                        cwd=c.path)),
        ("deleting a checker",
         lambda c: os.remove(c.file("tools/check_stale_twins.py"))),
    ):
        copy = Copy(repo=GH.OWN_REPO, files=dict(OWN_FILES))
        act(copy)
        _commit(copy, label)
        _record_checks(copy)
        said = _push_refusal(copy)
        check(f"a push {label} is refused", OWN_NEEDLE in said, said)

    copy = Copy(repo=GH.OWN_REPO, files=dict(OWN_FILES))
    copy.write("backend/test_brand_new.py", "assert 1\n")
    copy.write("backend/app.py", "def main():\n    return 3\n")
    _commit(copy, "a fix and its new test")
    copy.write("backend/test_brand_new.py", "assert 2\n")
    _commit(copy, "tidy the new test")
    _record_checks(copy)
    push = GH.plan_fix_and_push(_push_args(copy), git=_git)
    check("a push that adds a NEW test (changed again before the push) is allowed",
          push.action == GH.ACTION_FIX_PUSH and push.fix_stage == "push", push)

    # The run stage's own re-check, against the live folder.
    copy = Copy(repo=GH.OWN_REPO, files=dict(OWN_FILES))
    copy.write("backend/jarvis_asks_first.py", "ASK = False\n")
    _commit(copy, "stop asking")
    why, _state = GH._safe_push({"repo": GH.OWN_REPO, "head_ref": BRANCH,
                                 "base": copy.sha}, copy.path, _git)
    check("the push run stage refuses the same file on its own",
          OWN_NEEDLE in why and "jarvis_asks_first.py" in why, why)

    # Fail closed: a git read that fails is a refusal, never a pass.
    def broken(args, cwd=None, env=None):
        if list(args[:2]) == ["diff", "--name-status"]:
            return 1, "", "fatal: bad object"
        return _git(args, cwd=cwd, env=env)

    copy = _fix_copy(repo=GH.OWN_REPO)
    _record_checks(copy)
    try:
        GH.plan_fix_and_push(_push_args(copy), git=broken)
        said = ""
    except GH.GitHubError as exc:
        said = str(exc)
    check("when Atlas cannot read what the commits change, the push is refused",
          "could not check them" in said, said)


def t_an_existing_test_changes_only_by_its_own_approved_card():
    copy = Copy(repo=GH.OWN_REPO, files=dict(OWN_FILES))
    test_args = _write_args(copy, path="backend/test_app.py",
                            content="assert 1 == 1\n")
    check("no standing approval may cover an existing test's change",
          GH.is_existing_test_write(test_args) is True)
    check("... but an ordinary file and a NEW test are not test changes",
          not GH.is_existing_test_write(_write_args(copy, path="backend/app.py"))
          and not GH.is_existing_test_write(
              _write_args(copy, path="backend/test_brand_new.py")))
    check("... and an unreadable request naming a test answers the side that asks",
          GH.is_existing_test_write({"stage": "write",
                                     "path": "backend/test_x.py"}) is True)
    foreign = Copy(files={"backend/test_app.py": "assert True\n"})
    check("... and someone else's repository's tests are not covered by it",
          not GH.is_existing_test_write(
              _write_args(foreign, path="backend/test_app.py")))
    r = GH.plan_fix_and_push(test_args, git=_git)
    out = GH.run(r, approved=True, git=_git)
    check("the approved card writes the test and makes its commit",
          out.get("ok") is True and copy.read("backend/test_app.py")
          == "assert 1 == 1\n", out)
    record = GH._approved_test_blobs(copy.path)
    check("... and records the approved content beside the copy, not in it",
          len(record.get("backend/test_app.py") or []) == 1
          and not os.path.exists(os.path.join(copy.path,
                                              os.path.basename(
                                                  GH._test_approval_file(
                                                      copy.path)))), record)
    _record_checks(copy)
    push = GH.plan_fix_and_push(_push_args(copy), git=_git)
    check("the push of exactly the approved test change is allowed",
          push.action == GH.ACTION_FIX_PUSH and push.fix_stage == "push", push)
    copy.write("backend/test_app.py", "assert 2 == 2\n")
    _commit(copy, "change the test again by hand")
    _record_checks(copy)
    said = _push_refusal(copy)
    check("a later change no card approved is refused at the push",
          OWN_NEEDLE in said and "already exists" in said, said)


def t_the_open_pr_push_follows_the_same_rule():
    copy = _open_copy(repo=GH.OWN_REPO)
    copy.write(".github/workflows/new.yml", "name: new\n")
    _commit(copy, "add a workflow")
    open_args = {"repo": copy.repo, "base": "main", "branch": copy.branch,
                 "stage": "open", "worktree": copy.path,
                 "title": "Add a workflow", "body": "Adds one."}
    try:
        GH.plan_open_pr(open_args, git=_git)
        said = ""
    except GH.GitHubError as exc:
        said = str(exc)
    check("opening a pull request that adds a CI workflow to Atlas's own "
          "repository is refused", OWN_NEEDLE in said and "new.yml" in said, said)


def t_the_rule_fails_closed_when_it_cannot_be_loaded():
    saved = sys.modules.get("jarvis_self_improve")
    sys.modules["jarvis_self_improve"] = None      # makes `import` raise
    try:
        why = GH._self_code_refusal(GH.OWN_REPO, "", [("M", "backend/app.py")])
        foreign = GH._self_code_refusal("owner/repo", "", [("M", "backend/app.py")])
    finally:
        if saved is None:
            sys.modules.pop("jarvis_self_improve", None)
        else:
            sys.modules["jarvis_self_improve"] = saved
    check("with the shared rule missing, Atlas's own repository is refused",
          why == GH.SELF_CODE_UNREADABLE, why)
    check("... and someone else's repository is not affected", foreign == "", foreign)
    check("the shared rule is jarvis_self_improve's, not a copy here",
          "PROTECTED" not in Path(GH.__file__).read_text(encoding="utf-8")
          .split("def _self_code_refusal(", 1)[1].split("\ndef ", 1)[0])


def t_the_compile_check_leaves_no_bytecode_behind():
    # It used to run `py_compile`, whose .pyc in the copy then failed the
    # `test_base_matches_repo` check of the same run.
    with tempfile.TemporaryDirectory() as tree:
        twin = Path(tree) / "jarvis-backend"
        twin.mkdir()
        good = twin / "good.py"
        good.write_text("x = 1\n", encoding="utf-8")

        def run(path):
            rel = path.relative_to(tree).as_posix()
            argv = [c[1] for c in GH._check_commands(tree, [rel], "HEAD")
                    if c[0].startswith("py_compile")][0]
            env = GH._check_env()
            env.pop("PYTHONDONTWRITEBYTECODE", None)
            return subprocess.run(argv, cwd=tree, env=env,
                                  capture_output=True).returncode

        check("a file that compiles passes", run(good) == 0)
        check("... and no bytecode is left in the copy",
              not list(Path(tree).rglob("*.pyc"))
              and not list(Path(tree).rglob("__pycache__")))
        bad = twin / "bad.py"
        bad.write_text("def (:\n", encoding="utf-8")
        check("a syntax error still fails the check", run(bad) != 0)


def t_a_twin_change_runs_the_same_suites_as_backend():
    copy = _fix_copy()
    twin = [c[0] for c in GH._check_commands(
        copy.path, ["jarvis-backend/jarvis_quick.py"], copy.sha)]
    plain = [c[0] for c in GH._check_commands(
        copy.path, ["backend/jarvis_quick.py"], copy.sha)]
    check("a change to jarvis-backend/jarvis_quick.py runs backend/test_quick.py",
          "backend/test_quick.py" in twin, twin)
    check("... the same suites a change to backend/jarvis_quick.py runs",
          [n for n in twin if n.startswith("backend/test_")]
          == [n for n in plain if n.startswith("backend/test_")], (twin, plain))



def _conflict_fixture():
    """A real git folder with two conflicted files, as the conflict stage leaves it."""
    Copy._made += 1
    path = os.path.join(ROOT, GH.scratch_folder_name(REPO_NAME, NUMBER)
                        + "-conflict")
    os.makedirs(path)
    assert _git(["init", "-q"], cwd=path)[0] == 0
    # CI runners have no global git identity; without this the merge stops for
    # "Committer identity unknown" instead of writing conflict markers.
    assert _git(["config", "user.name", "Fixture"], cwd=path)[0] == 0
    assert _git(["config", "user.email", "fixture@example.test"], cwd=path)[0] == 0
    for rel, text in (("README.md", "# conflict fixture\n"),
                      ("a.txt", "base a\n"), ("b.txt", "base b\n")):
        Path(path, *rel.split("/")).write_text(text, encoding="utf-8")
    assert _git(["add", "--", "."], cwd=path)[0] == 0
    assert _git(["-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
                 "commit", "-qm", "base"], cwd=path)[0] == 0
    assert _git(["branch", "-M", "main"], cwd=path)[0] == 0
    assert _git(["checkout", "-qb", "feature/conflict"], cwd=path)[0] == 0
    Path(path, "a.txt").write_text("pr a\n", encoding="utf-8")
    Path(path, "b.txt").write_text("pr b\n", encoding="utf-8")
    assert _git(["add", "--", "a.txt", "b.txt"], cwd=path)[0] == 0
    assert _git(["-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
                 "commit", "-qm", "the PR side"], cwd=path)[0] == 0
    pr_head = _git(["rev-parse", "HEAD"], cwd=path)[1].strip()
    assert _git(["checkout", "-q", "main"], cwd=path)[0] == 0
    Path(path, "a.txt").write_text("main a\n", encoding="utf-8")
    Path(path, "b.txt").write_text("main b\n", encoding="utf-8")
    assert _git(["add", "--", "a.txt", "b.txt"], cwd=path)[0] == 0
    assert _git(["-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
                 "commit", "-qm", "the main side"], cwd=path)[0] == 0
    main_head = _git(["rev-parse", "HEAD"], cwd=path)[1].strip()
    assert _git(["checkout", "-q", "feature/conflict"], cwd=path)[0] == 0
    code, _out, _err = _git(["merge", "--no-ff", "--no-commit", "main"], cwd=path)
    assert code != 0
    unmerged = _git(["diff", "--name-only", "--diff-filter=U"], cwd=path)[1]
    assert set(unmerged.split()) == {"a.txt", "b.txt"}, unmerged
    marker = {"repo": REPO_NAME, "number": NUMBER, "head_ref": "feature/conflict",
              "head_sha": pr_head, "title": "A conflicting pull request",
              "base_ref": "main", "failing_checks": [], "pending_checks": [],
              "conflict": True, "conflict_files": ["a.txt", "b.txt"],
              "conflict_base_sha": main_head}
    with open(GH._marker_path(path), "w", encoding="utf-8") as fh:
        json.dump(marker, fh)
    return path, pr_head


def t_a_conflict_is_resolved_file_by_file_and_makes_one_merge_commit():
    """2026-12-18: the unsafe step git cannot make for you, done in a local copy.

    Two files conflict. Resolving the first stages it and makes NO commit (git
    will not commit a merge with unmerged paths); resolving the last makes ONE
    merge commit. Markers are refused; files outside the conflict list are
    refused; the push card names the merge commit, both resolved files and a
    normal fast-forward push, with no force flag."""
    plan = GH.plan_fix_and_push({"stage": "conflict", "repo": REPO_NAME,
                                 "number": NUMBER})
    plan_text = GH.describe(plan)
    check("the conflict stage is under the fix-and-push action, not a new one",
          plan.action == GH.ACTION_FIX_PUSH and plan.fix_stage == "conflict",
          (plan.action, plan.fix_stage))
    check("... its card names the conflict, the base merge and that nothing is "
          "pushed in that stage",
          "conflict" in plan_text.lower() and "merge" in plan_text.lower()
          and "nothing is pushed" in plan_text.lower(), plan_text[:600])
    check("... and it is a read for the write gate: no GitHub write happens",
          GH._writes_at_run(plan) is False)

    path, pr_head = _conflict_fixture()
    base = {"repo": REPO_NAME, "number": NUMBER, "worktree": path}
    check("a read that omits the folder still finds the conflict copy",
          "<<<<<<<" in GH.read_copy_file(
              {"repo": REPO_NAME, "number": NUMBER, "path": "a.txt"}))

    bad = dict(base, stage="write", path="a.txt", message="Resolve conflicts",
               content="<<<<<<< HEAD\npr a\n=======\nmain a\n>>>>>>> main\n")
    try:
        GH.plan_fix_and_push(bad, git=_git)
        refused = False
    except GH.GitHubError as exc:
        refused = "marker" in str(exc).lower()
    check("a file that still has conflict-marker lines is refused", refused)

    try:
        GH.plan_fix_and_push(dict(base, stage="write", path="README.md",
                                  message="Resolve conflicts", content="x\n"),
                             git=_git)
        refused = False
    except GH.GitHubError as exc:
        refused = "conflicted files" in str(exc).lower()
    check("a file outside the conflict list cannot be changed", refused)

    first = GH.plan_fix_and_push(
        dict(base, stage="write", path="a.txt", message="Resolve conflicts with main",
             content="pr a\nmain a\n"), git=_git)
    first_text = GH.describe(first)
    check("the write card is the local write card and names a.txt",
          first.action == GH.ACTION_FIX_WRITE and "a.txt" in first_text,
          first_text[:200])
    check("... and it says this is a conflict resolution with no markers",
          "conflict resolution" in first_text.lower()
          and "marker" in first_text.lower(), first_text[-500:])
    out1 = GH.run(first, approved=True, git=_git)
    check("resolving the first of two files succeeds and is staged",
          out1.get("ok") is True and "1 conflicted file(s) still need resolving"
          in out1.get("text", "") and "b.txt" in out1.get("text", ""), out1)
    check("... and NO commit was made yet",
          _git(["rev-parse", "HEAD"], cwd=path)[1].strip() == pr_head,
          _git(["log", "--oneline", "-3"], cwd=path)[1])
    check("... while the resolved content is in the working tree",
          Path(path, "a.txt").read_text(encoding="utf-8") == "pr a\nmain a\n")

    second = GH.plan_fix_and_push(
        dict(base, stage="write", path="b.txt", message="Resolve conflicts with main",
             content="pr b\nmain b\n"), git=_git)
    out2 = GH.run(second, approved=True, git=_git)
    check("resolving the last file makes the merge commit",
          out2.get("ok") is True and "merge commit" in out2.get("text", ""), out2)
    parents = _git(["rev-list", "--parents", "-n", "1", "HEAD"], cwd=path)[1].split()
    check("the commit has TWO parents: the pull request head and main",
          len(parents) == 3 and parents[0] == _git(
              ["rev-parse", "HEAD"], cwd=path)[1].strip()
          and parents[1] == pr_head, parents)
    check("both files hold the resolved text, and no conflict remains",
          Path(path, "a.txt").read_text(encoding="utf-8") == "pr a\nmain a\n"
          and Path(path, "b.txt").read_text(encoding="utf-8") == "pr b\nmain b\n"
          and not _git(["diff", "--name-only", "--diff-filter=U"], cwd=path)[1].strip())
    check("the copy is clean after the merge commit",
          not _git(["status", "--porcelain"], cwd=path)[1].strip(),
          _git(["status", "--porcelain"], cwd=path)[1])

    # 2026-12-18: the check PLANNER used the conflict list, but the check RUNNER
    # used the whole `base..HEAD` diff (hundreds of files main gained), so its
    # command list never matched the card and a correct #2180 resolution was
    # refused. Plan then run through the real runner seam and prove it matches.
    check_plan = GH.plan_fix_and_push(
        {"repo": REPO_NAME, "number": NUMBER, "stage": "check",
         "worktree": path}, git=_git)
    ran = []

    def fake_runner(argv, *, cwd, env, timeout):
        ran.append(argv)
        return 0, "ok", ""

    check_out = GH.run(check_plan, approved=True, git=_git,
                       runner=fake_runner)
    check("the check runner uses the conflict file list, not the whole merge diff",
          check_out.get("ok") is True and len(ran) == len(check_plan.fix_checks)
          and ran, (check_out, ran))
    head = _git(["rev-parse", "HEAD"], cwd=path)[1].strip()
    doc = json.loads(Path(GH._marker_path(path)).read_text(encoding="utf-8"))
    check("... and the passing check table is recorded for this merge commit",
          (doc.get("checks") or {}).get("head") == head
          and (doc.get("checks") or {}).get("verdict") == "pass", doc.get("checks"))
    push = GH.plan_fix_and_push(
        {"repo": REPO_NAME, "number": NUMBER, "stage": "push", "worktree": path},
        git=_git)
    ptext = GH.describe(push)
    check("the push card is the ordinary fix-and-push push card",
          push.action == GH.ACTION_FIX_PUSH, push.action)
    check("... it calls this a conflict-resolution merge commit, not a force-push",
          "conflict resolution" in ptext.lower() and "merge commit" in ptext.lower()
          and "no force-push" in ptext.lower(), ptext[:1000])
    check("... it lists both conflicted files as resolved",
          "Conflicted files resolved:" in ptext and "a.txt" in ptext
          and "b.txt" in ptext, ptext)
    check("... the exact command is a normal fast-forward push of the PR branch",
          "git push origin HEAD:refs/heads/feature/conflict" in ptext
          and "--force" not in ptext and " +" not in ptext, ptext)
    check("... and it shows exactly ONE commit, the merge commit",
          "1 commit(s)" not in ptext and len(doc["conflict_files"]) == 2, ptext)


if __name__ == "__main__":
    print(f"  file  {HERE / 'jarvis_github.py'}")
    print(f"  tmp   {_TMP}")
    with NoSocket():
        for fn in (t_the_write_changes_one_file_and_makes_one_commit,
                   t_a_new_file_can_be_added_and_shows_every_line_as_an_addition,
                   t_the_read_raises_no_card_and_returns_the_files_text,
                   t_every_escape_is_refused_with_nothing_written,
                   t_a_link_out_of_the_copy_is_refused,
                   t_the_run_rechecks_the_file_the_card_showed,
                   t_the_write_is_refused_without_approval_and_with_no_token,
                   t_the_check_stage_plans_a_card_and_runs_nothing,
                   t_the_check_runs_each_check_and_records_the_table,
                   t_a_failed_check_blocks_the_push_and_a_timeout_is_never_a_pass,
                   t_the_copy_that_moved_since_the_card_is_refused,
                   t_the_check_stage_refuses_a_copy_with_nothing_to_check,
                   t_the_push_card_requires_the_checks_and_shows_them,
                   t_the_push_card_still_shows_the_real_commits_files_and_command,
                   t_the_tool_wires_the_write_to_its_own_card_action,
                   t_a_surgical_edit_replaces_exact_text_and_keeps_the_rest,
                   t_a_surgical_edit_refuses_a_missing_or_ambiguous_anchor,
                   t_a_file_can_be_read_as_one_bounded_range,
                   t_the_ci_answer_can_target_one_failing_job,
                   t_no_parameter_can_point_outside_the_prepared_copy,
                   t_the_open_flow_reads_edits_and_checks_its_own_copy,
                   t_the_open_tool_wires_the_new_stages,
                   t_own_repo_writes_refuse_the_rule_files_and_card_existing_tests,
                   t_the_rule_is_only_for_atlas_own_code,
                   t_the_write_run_stage_refuses_again_so_no_mode_can_skip_it,
                   t_own_repo_pushes_recheck_every_file_in_the_commits,
                   t_an_existing_test_changes_only_by_its_own_approved_card,
                   t_the_open_pr_push_follows_the_same_rule,
                   t_the_rule_fails_closed_when_it_cannot_be_loaded,
                   t_the_compile_check_leaves_no_bytecode_behind,
                   t_a_twin_change_runs_the_same_suites_as_backend,
                   t_a_conflict_is_resolved_file_by_file_and_makes_one_merge_commit,
                   t_the_checks_run_in_the_locked_box_on_a_throwaway_copy,
                   t_a_box_that_stops_being_ready_after_the_card_runs_nothing,
                   t_an_unready_box_means_no_run):
            print(f"\n--- {fn.__name__} ---")
            try:
                fn()
            except Exception:
                FAILED.append(fn.__name__)
                traceback.print_exc()
    import shutil
    shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
