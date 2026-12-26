"""test_github_tools.py - the ten GitHub tools, their eight gate actions, and the patch.

    python3 test_github_tools.py

WHAT THIS SUITE IS FOR

The owner's decision of 2026-11-03: Atlas may READ his GitHub (repositories,
open pull requests, issues, CI status, one file) and take three small ACTIONS
(comment, open an issue, re-run a workflow) - each action behind its own
approval card. The owner's decision of 2026-11-10 (Gemini ruling Q1, "Everything
at once") added a read-only PR cockpit, a merge-commit-only merge pinned to the
head sha the card showed, and a fix-and-push into an isolated scratch folder.

`backend/jarvis_github.py` holds the half that talks to api.github.com and (for
the fix stage) to git; `backend/jarvis_agent.py` holds the ten tools;
`backend/github-tools.patch` gives the gate the six actions. This suite proves
the promises each of those makes, and it proves the patch really applies - with
NO network and NO real token anywhere, and NO real git process:

  1. Only api.github.com. Every address every planner can build starts with
     the module's own constant, and no argument the model can write becomes a
     host. A redirect is refused rather than followed, so the token cannot be
     handed to whoever answered (`_RefuseRedirect`). The ONE address that is
     fetched without the token is a job log's signed redirect, and only on an
     https host GitHub owns.
  2. The read scopes are a CLOSED set. A repository, a path, a branch, a number
     or a 40-hex commit the model wrote is checked before it goes into a URL or
     a git command.
  3. The token is never printed, and never in a process command line. It travels
     in the Authorization header, and for BOTH git steps (the prepare clone and
     the push) in git's own environment config - never in the clone URL, never in
     an argument, and never in the folder on disk.
  4. No token, no card. The ten planners answer "connect GitHub" in plain
     words and `_one_call` returns before the gate.
  5. Each action is ONE card that names exactly what it will do - and the merge
     card names the pull request's number, TITLE and TARGET BRANCH, the exact
     40-hex head commit, its github.com address to look at, that the method is
     one merge commit, the seven required checks and that
     squash/rebase/admin/auto-merge are impossible. The PUT body is still pinned
     by its own test to exactly {"merge_method", "sha"}.
  6. Failures are plain sentences. A refused token, a rate limit, a moved head
     commit, a 409 (moved/conflict), a 405 (not mergeable now), a required merge
     queue and a missing repository are said in words, with no HTTP code.
  7. Nothing from email, files, credentials or saved memory is ever sent.
  8. Merge and PR-branch push exist ONLY behind their own cards. The absolute
     bans still hold: force-push, squash-merge, rebase-merge, admin bypass,
     auto-merge, bypassing required checks, pushing to main/master/release/*,
     deleting or closing a repository or branch - and, from the Q3/Q4 rulings,
     approving a PR, closing an issue, editing a comment, dispatching a workflow
     and gists.
  9. The patch: it reverses out of the published base and applies forward
     again byte for byte, it sits between `web-search-grant.patch` and the
     last writer of `jarvis_gate.py` (`unknown-risk-approvable.patch`) so
     neither of those patches' reversals is disturbed, every action ships as
     "ask", and every table a new tool has to join has it.

THE FAKE HTTP LAYER

Every test drives the module through `run(..., fetch=<fake>)` (and, for the fix
stage, `git=<fake>` and `log=<fake>`), which are the seams the real network and
the real process sit behind. Nothing here opens a socket and nothing here runs
git: `NoSocket` replaces `socket.socket` for the whole run, and every git call
goes through `FakeGit`.

Standard library only.
"""
from __future__ import annotations

import ast
import base64
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
import urllib.error
import urllib.parse
from pathlib import Path

# A temp config dir BEFORE any backend import: jarvis_gate opens an approval
# queue at import time, and this suite must not read or write the owner's own.
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-github-tools-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_LOG_DIR"] = str(_TMP / "logs")
# No push: the topic is unset, so nothing can post to ntfy.sh.
os.environ["JARVIS_NTFY_TOPIC"] = ""

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO  # noqa: E402

import jarvis_github as GH  # noqa: E402
import jarvis_agent as AG  # noqa: E402
import jarvis_card_words as CW  # noqa: E402

GATE_BASE = REPO / "jarvis-backend" / "jarvis_gate.py"
PATCH = HERE / "github-tools.patch"
PS1 = REPO / "scripts" / "apply-patches.ps1"
TOMLS = (HERE / "rebuilt" / "jarvis-framework.toml",
         REPO / "jarvis-backend" / "jarvis-framework.toml")

#: A token distinctive enough that finding it anywhere is a leak, and shaped
#: like the real thing so nothing can pass by being "not token-like".
TOKEN = "ghp_TESTONLYnotarealtoken0000000000000000"

READ_TOOLS = ("github_list", "github_read_file", "github_ci_status",
              # 2026-11-10: the read-only PR cockpit.
              "github_pr_scan",
              # 2026-11-10 22:30 ruling: one pull request in full.
              "github_pr_detail")
#: The four actions whose card is ONE POST of something the owner wrote.
POST_ACTION_TOOLS = ("github_comment", "github_open_issue", "github_rerun_workflow",
                     # 2026-11-09: one new, empty repository on the owner's own account.
                     "github_create_repo")
ACTION_TOOLS = POST_ACTION_TOOLS + (
    # 2026-11-10: merge-commit only, pinned to the head sha the card named...
    "github_merge_pr",
    # ... and fix-and-push: a GET/copy card, then a SECOND push card.
    "github_fix_and_push",
    # 2026-11-10 22:30 ruling: the five carded writes...
    "github_open_pr", "github_workflow", "github_issue_labels",
    "github_edit_pr", "github_pr_review",
    # ... and the 23:00 decision: ONE issue close/reopen, carded.
    "github_issue_state")
#: The action tools whose ONE card shows SEVERAL requests (a GET that pins the
#: live state, then the ONE write) - the "exactly one request" rule is about one
#: WRITE, and each of these has exactly one.
MULTI_STEP_ACTIONS = {"github_workflow", "github_issue_labels", "github_edit_pr",
                      "github_issue_state"}
ALL_TOOLS = READ_TOOLS + ACTION_TOOLS

#: The commit the merge tests pin, and the one GitHub reports back afterwards.
HEAD_SHA = "0123456789abcdef0123456789abcdef01234567"
MERGED_SHA = "fedcba9876543210fedcba9876543210fedcba98"

#: The arguments each tool needs, so one table drives every test below.
ARGS = {
    "github_list": {"scope": "pulls", "repo": "darknight11ish/Epic-Jarvis"},
    "github_read_file": {"repo": "darknight11ish/Epic-Jarvis", "path": "README.md"},
    "github_ci_status": {"repo": "darknight11ish/Epic-Jarvis", "branch": "main"},
    "github_pr_scan": {"repo": "darknight11ish/Epic-Jarvis"},
    "github_comment": {"repo": "darknight11ish/Epic-Jarvis", "number": "1116",
                       "body": "Thanks - the rebase is done and the checks are green."},
    "github_open_issue": {"repo": "darknight11ish/Epic-Jarvis",
                          "title": "The tray icon stays after a restart",
                          "body": "Seen twice on 2026-11-03."},
    "github_rerun_workflow": {"repo": "darknight11ish/Epic-Jarvis", "run_id": "123456"},
    "github_create_repo": {"name": "Fitness-Band",
                           "description": "A band that counts steps.",
                           "private": True},
    "github_merge_pr": {"repo": "darknight11ish/Epic-Jarvis", "number": "1116",
                        "head_sha": HEAD_SHA, "title": "Fix the tray icon",
                        "base_ref": "main"},
    "github_fix_and_push": {"repo": "darknight11ish/Epic-Jarvis", "number": "1116"},
    "github_pr_detail": {"repo": "darknight11ish/Epic-Jarvis", "number": "1116"},
    "github_open_pr": {"repo": "darknight11ish/Epic-Jarvis", "base": "main",
                       "branch": "jarvis/new-feature"},
    "github_workflow": {"repo": "darknight11ish/Epic-Jarvis", "run_id": "123456",
                        "action": "cancel"},
    "github_issue_labels": {"repo": "darknight11ish/Epic-Jarvis", "number": "1116",
                            "add": ["triage"], "remove": ["help wanted"]},
    "github_edit_pr": {"repo": "darknight11ish/Epic-Jarvis", "number": "1116",
                       "title": "Fix the tray icon, properly",
                       "old_title": "Fix the tray icon"},
    "github_pr_review": {"repo": "darknight11ish/Epic-Jarvis", "number": "1116",
                         "event": "COMMENT", "body": "Looks good to me."},
    "github_issue_state": {"repo": "darknight11ish/Epic-Jarvis", "number": "1116",
                           "action": "close", "title": "The tray icon stays"},
}

#: What each action's card must name, and nothing else has to.
MUST_NAME = {
    "github_comment": ("darknight11ish/Epic-Jarvis", "1116",
                       "Thanks - the rebase is done and the checks are green."),
    "github_open_issue": ("darknight11ish/Epic-Jarvis",
                          "The tray icon stays after a restart",
                          "Seen twice on 2026-11-03."),
    "github_rerun_workflow": ("darknight11ish/Epic-Jarvis", "123456"),
    "github_create_repo": ("Fitness-Band", "Private: yes",
                           "A band that counts steps."),
    "github_merge_pr": ("darknight11ish/Epic-Jarvis", "1116", HEAD_SHA,
                        "https://github.com/darknight11ish/Epic-Jarvis/pull/1116",
                        "Fix the tray icon", "Target branch: main",
                        "It will be merged at this exact commit",
                        "one merge commit", "squash", "rebase", "admin",
                        "auto-merge",
                        "GitHub is told: merge, and only merge, at this exact "
                        "commit",
                        "rust, frontend, backend, backend-windows, "
                        "credential-manager, powershell-5, phone-unit-tests"),
    "github_fix_and_push": ("darknight11ish/Epic-Jarvis", "1116", "prepare",
                            "nothing is pushed in this stage"),
    "github_open_pr": ("darknight11ish/Epic-Jarvis", "Base branch", "main",
                       "New branch", "jarvis/new-feature",
                       "prepare (nothing is pushed in this stage)"),
    "github_workflow": ("darknight11ish/Epic-Jarvis", "123456", "cancel"),
    "github_issue_labels": ("darknight11ish/Epic-Jarvis", "#1116", "triage",
                            "help wanted"),
    "github_edit_pr": ("darknight11ish/Epic-Jarvis", "#1116",
                       "Fix the tray icon", "Fix the tray icon, properly"),
    "github_pr_review": ("darknight11ish/Epic-Jarvis", "#1116", "COMMENT",
                         "Looks good to me."),
    "github_issue_state": ("darknight11ish/Epic-Jarvis", "#1116",
                           "The tray icon stays", "close"),
}

PASSED, FAILED, SKIPPED = [], [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    """A check this machine cannot run: printed as `skip`, counted on its own,
    never as a pass (BLOCKED is never a pass, CLAUDE.md)."""
    SKIPPED.append(why)
    print(f"skip  {why}")


# --------------------------------------------------------------------------
#   The fake HTTP layer, and the socket ban
# --------------------------------------------------------------------------


class NoSocket:
    """Refuses every real socket, for the whole run."""

    def __enter__(self):
        import socket
        self._socket = socket.socket
        self._pair = socket.socketpair

        def refuse(*_a, **_k):
            raise AssertionError("this suite must never open a socket")

        socket.socket = refuse
        socket.socketpair = refuse
        return self

    def __exit__(self, *_exc):
        import socket
        socket.socket = self._socket
        socket.socketpair = self._pair
        return False


class Fake:
    """A stand-in for `_default_fetch`: records every call, answers by rule.

    TWO ADDRESSES ARE ANSWERED BEFORE `status`/`body`, because since 2026-11-17
    `run()` resolves what a request names before it sends anything (the Q5
    target gate), and those two reads are not the answer this fake is modelling:

      * a repository root, `/repos/{owner}/{name}` exactly -> 200 with that
        `full_name` and push permission (the repository exists); a name in
        `missing` gets GitHub's real 404 instead, which is how a test drives the
        invented-repository refusal;
      * a branch, `/repos/{owner}/{name}/branches/{branch}` -> 200 (it exists);
        a name in `missing_branches` gets 404.

    Every other address answers `status`/`body`, which is what the tests below
    are about. `after_target()` drops the gate's leading reads from `calls`, for
    the assertions that count what the TOOL itself sent.
    """

    def __init__(self, status=200, body="[]", missing=(), missing_branches=()):
        self.status = status
        self.body = body
        self.calls = []
        self.missing = {str(m).lower() for m in missing}
        self.missing_branches = {str(b) for b in missing_branches}

    def __call__(self, method, url, *, headers=None, body=None, timeout=None):
        self.calls.append({"method": method, "url": url, "headers": dict(headers or {}),
                           "body": body, "timeout": timeout})
        answer = self.target_answer(url)
        if answer is not None:
            return answer
        return self.status, self.body

    def target_answer(self, url):
        """The gate's own answer for a repository root or a branch, or None."""
        root = _repo_root(url)
        if root is not None:
            if root.lower() in self.missing:
                return 404, "{}"
            return 200, json.dumps({"full_name": root,
                                    "permissions": {"push": True}})
        branch = _branch_name(url)
        if branch is not None:
            if branch in self.missing_branches:
                return 404, "{}"
            return 200, json.dumps({"name": branch})
        return None

    def after_target(self):
        """The calls after the target gate's own leading reads."""
        calls = list(self.calls)
        while calls and self.target_answer(calls[0]["url"]) is not None:
            calls.pop(0)
        return calls

    def urls(self):
        return [c["url"] for c in self.calls]

    def bodies(self):
        return [c["body"] for c in self.calls]

    def methods(self):
        return [c["method"] for c in self.calls]


class Routed(Fake):
    """A `Fake` that answers by URL substring, first match wins.

    `routes` is a sequence of `(needle, answer)` pairs, where an answer is either
    `(status, body)` or a callable taking the call and returning `(status, body)`.
    An address no route matches is a 404, which is what GitHub answers too -
    EXCEPT the two addresses the target gate owns (2026-11-17), which `Fake`
    answers: a repository root and a branch, both "exists" unless the test names
    them in `missing` / `missing_branches`. A route that matches one of those
    addresses still WINS, so a test that deliberately routes the repository root
    (a 403, a redirect, a renamed repository) keeps answering with what it says.
    """

    def __init__(self, routes, missing=(), missing_branches=()):
        super().__init__(missing=missing, missing_branches=missing_branches)
        self.routes = list(routes)

    def __call__(self, method, url, *, headers=None, body=None, timeout=None):
        self.calls.append({"method": method, "url": url, "headers": dict(headers or {}),
                           "body": body, "timeout": timeout})
        for needle, answer in self.routes:
            if needle in url:
                if callable(answer):
                    return answer(self.calls[-1])
                return answer
        answer = self.target_answer(url)
        if answer is not None:
            return answer
        return 404, "{}"

    def writes(self):
        return [c for c in self.calls if c["method"] not in ("GET", "HEAD")]


#: `owner/name` when `url` is exactly a repository root under api.github.com,
#: otherwise None. The target gate's own address, matched the way GitHub's API
#: matches it: nothing may follow the name.
_REPO_ROOT = re.compile(r"^https://api\.github\.com/repos/([^/?#]+/[^/?#]+)$")

#: `branch` when `url` is a branch read, otherwise None. A branch's own name may
#: carry slashes, so everything after `/branches/` is the name.
_BRANCH_READ = re.compile(r"^https://api\.github\.com/repos/[^/?#]+/[^/?#]+"
                          r"/branches/(.+)$")


def _repo_root(url: str):
    found = _REPO_ROOT.match(str(url or "").split("?")[0])
    return found.group(1) if found else None


def _branch_name(url: str):
    found = _BRANCH_READ.match(str(url or "").split("?")[0])
    return urllib.parse.unquote(found.group(1)) if found else None


class FakeGit:
    """A stand-in for `_default_git`: records every command, answers by rule.

    Nothing here starts a process. `answers` is `(needle, (code, out, err))`,
    matched against the joined arguments, first match wins; anything else is a
    successful empty answer, which is what most read-only git commands give.
    """

    def __init__(self, answers=()):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, args, *, cwd=None, env=None):
        self.calls.append({"args": [str(a) for a in args], "cwd": cwd,
                           "env": dict(env or {})})
        joined = " ".join(str(a) for a in args)
        for needle, answer in self.answers:
            if needle in joined:
                return answer
        # The 2026-11-29 check stage records its table against the copy's HEAD,
        # and the push stage reads it; a fake push fixture answers it here.
        if joined.startswith("rev-parse HEAD"):
            return 0, HEAD_SHA + "\n", ""
        return 0, "", ""

    def commands(self):
        return [" ".join(c["args"]) for c in self.calls]

    def pushes(self):
        return [c for c in self.calls if c["args"][:1] == ["push"]]


class FakeLog:
    """A stand-in for the job-log opener: `(status, text, headers)`.

    GitHub answers the log request with a 302 whose `Location` is the signed
    address; this fake can hand back any `Location`, so the refusal can be driven
    without a network.
    """

    def __init__(self, location="https://objects.githubusercontent.com/signed?x=1",
                 text="error[E0308]: mismatched types\n", status=302):
        self.location = location
        self.text = text
        self.status = status
        self.calls = []

    def __call__(self, method, url, *, headers=None, body=None, timeout=None):
        self.calls.append({"method": method, "url": url,
                           "headers": dict(headers or {})})
        if "api.github.com" in url and self.status in (301, 302, 303, 307, 308):
            return self.status, "", {"location": self.location}
        return 200, self.text, {}


def _all_green_runs(extra=None, conclusion="success"):
    """The check-runs answer with every REQUIRED check green (or not)."""
    runs = [{"id": str(900 + i), "name": name, "status": "completed",
             "conclusion": conclusion,
             "details_url": "https://github.com/darknight11ish/Epic-Jarvis/"
                            f"actions/runs/77/job/{500 + i}"}
            for i, name in enumerate(GH.REQUIRED_CHECKS)]
    runs.extend(extra or [])
    return json.dumps({"total_count": len(runs), "check_runs": runs})


def _pr_doc(**over):
    """One pull request as GitHub answers `GET /repos/{repo}/pulls/{n}`."""
    doc = {"number": 1116, "title": "Fix the tray icon", "draft": False,
           "state": "open", "mergeable": True, "mergeable_state": "clean",
           "head": {"sha": HEAD_SHA, "ref": "feature/tray-icon",
                    "repo": {"full_name": "darknight11ish/Epic-Jarvis"}},
           "base": {"ref": "main"}}
    doc.update(over)
    return json.dumps(doc)


def _json_object(raw):
    return json.loads(raw.decode("utf-8"))


def _auth_header_is_basic(value, token):
    """True only for the header git's ENDPOINT accepts - measured 2026-11-13.

    GitHub's REST API takes `Authorization: Bearer <token>`; its GIT endpoint
    rejects that form (`remote: invalid credentials`, `fatal: Authentication
    failed`, rc 128) and accepts
    `Authorization: Basic base64("x-access-token:" + token)` (rc 0, refs
    listed). So the check DECODES what git is really handed and compares it to
    the literal `x-access-token:<token>`, rather than rebuilding the expected
    string the same way the module does.
    """
    prefix = "Authorization: Basic "
    if not isinstance(value, str) or not value.startswith(prefix):
        return False
    try:
        raw = base64.b64decode(value[len(prefix):].encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError):
        return False
    return raw == ("x-access-token:" + token).encode("utf-8")


class _Token:
    """The saved token, for the length of one block. Always restored."""

    def __init__(self, value=TOKEN):
        self.value = value

    def __enter__(self):
        self._was = GH._token
        GH._token = lambda: self.value
        # 2026-12-06: the close/reopen issue card now READS the issue before it
        # is shown (so its title is GitHub's, not the model's). A card built
        # through the agent here has no fetch seam, so the planning read is
        # answered by a stand-in for this one address: an open issue #1116 with
        # the title ARGS uses. Every other address still reaches the real
        # `_default_fetch`, which no test is allowed to call.
        self._was_fetch = GH._default_fetch
        real = self._was_fetch

        def planning_read(method, url, *, headers=None, body=None, timeout=None):
            if method == "GET" and url.endswith("/repos/darknight11ish/Epic-Jarvis/issues/1116"):
                return 200, json.dumps({"number": 1116, "state": "open",
                                        "title": "The tray icon stays"})
            return real(method, url, headers=headers, body=body, timeout=timeout)

        GH._default_fetch = planning_read
        return self

    def __exit__(self, *_exc):
        GH._token = self._was
        GH._default_fetch = self._was_fetch
        return False


def _card(tool):
    """(the Request, the card text) one tool's prepare() gives, with a token."""
    with _Token():
        return AG.TOOLS[tool].prepare(dict(ARGS[tool]))


def _run(tool, fetch, *, approved=True, args=None):
    """run() one tool's request with the saved token in place for the CALL.

    `_card` restores the token when it returns, so a test that ran the request
    outside another `_Token()` block would meet "connect GitHub first" instead
    of the fake server - which is exactly the mistake this helper prevents.
    """
    with _Token():
        r = AG.TOOLS[tool].prepare(dict(args or ARGS[tool]))[0]
        return r, GH.run(r, fetch=fetch, approved=approved)


def _run_request(r, fetch, *, approved=True, **kwargs):
    """`GH.run` for one already-built request, with the fake token in place.

    A test that builds the Request itself (a plan stage, a modified request)
    must still run it under `_Token`: otherwise the module reads the owner's REAL
    saved token - the fake server never sees it, but a suite must not read a
    real credential at all.
    """
    with _Token():
        return GH.run(r, fetch=fetch, approved=approved, **kwargs)


def _json_body(call):
    raw = call["body"]
    if raw is None:
        return None
    return json.loads(raw.decode("utf-8"))


def _file_envelope(text: str, *, encoding: str = "base64") -> str:
    """The body GitHub REALLY sends for one file: the envelope, not its text.

    `GET /repos/{owner}/{repo}/contents/{path}` answers with
    `{"encoding": "base64", "content": "<base64>"}` (DEF-042, the shape the
    suite's fake used to get wrong by returning the plain text), a JSON list
    for a directory, and `"encoding": "none"` with no content for a file too
    big for this read or a link rather than a file.
    """
    if encoding == "base64":
        content = base64.b64encode(text.encode("utf-8")).decode("ascii")
    else:
        content = ""
    return json.dumps({"type": "file", "encoding": encoding, "content": content,
                       "name": "README.md", "path": "README.md", "size": len(text)})


# --------------------------------------------------------------------------
#   1. Only api.github.com, and a redirect is refused
# --------------------------------------------------------------------------


def t_only_api_github_com():
    host = GH.GITHUB_API
    made = []
    for tool in ALL_TOOLS:
        r, _text = _card(tool)
        made.extend(r.urls())
    made.extend(GH.plan_ci({"repo": "o/r", "pr": "7"}).urls())
    made.extend(GH.plan_read_file({"repo": "o/r", "path": "a/b.md"}).urls())
    made.extend(GH.plan_list({"scope": "repos"}).urls())
    made.extend(GH.plan_create_repo({"name": "Fitness-Band"}).urls())
    made.extend(GH.plan_scan_prs({"repo": "o/r"}).urls())
    made.extend(GH.plan_merge_pr({"repo": "o/r", "number": "7",
                                  "head_sha": "a" * 40, "title": "One fix",
                                  "base_ref": "main"}).urls())
    made.extend(GH.plan_fix_and_push({"repo": "o/r", "number": "7"}).urls())
    check("the planners built some addresses at all", len(made) >= 8, len(made))
    bad = [u for u in made if not u.startswith(host + "/")]
    check("every address any planner can build is under api.github.com", not bad, bad)
    hosts = {u.split("/")[2] for u in made}
    check("and that is the ONLY host in the module", hosts == {"api.github.com"}, hosts)

    # The model cannot hand the module a host: `url` is not an argument any
    # planner reads, so a call that carries one builds the ordinary address.
    r = GH.plan_list({"scope": "repos", "url": "https://evil.example/steal"})
    check("a `url` argument is ignored, never used as the address",
          r.urls() == (host + "/user/repos?per_page=20&sort=updated",), r.urls())
    r = GH.plan_read_file({"repo": "o/r", "path": "a.md",
                           "url": "http://127.0.0.1:1/x"})
    check("... and so is one on the file read",
          r.urls()[0].startswith(host + "/"), r.urls())

    # The merge cannot be pointed at another host or another method either: its
    # one step is a PUT to the pull request's own fixed path.
    r = GH.plan_merge_pr({"repo": "o/r", "number": "7", "head_sha": "a" * 40,
                          "title": "One fix", "base_ref": "main",
                          "url": "https://evil.example/x", "merge_method": "squash"})
    check("a merge ignores a `url` and a `merge_method` the model adds",
          r.urls() == (host + "/repos/o/r/pulls/7/merge",)
          and r.steps[0].method == "PUT"
          and r.body == {"merge_method": "merge", "sha": "a" * 40},
          (r.urls(), r.steps[0].method, r.body))

    # The fix stage's only addresses are the PR and its checks; git's remote is
    # github.com because it is a CLONE of the repository, not an API call.
    fix = GH.plan_fix_and_push({"repo": "o/r", "number": "7"})
    check("the prepare card's one address is the pull request read",
          fix.urls() == (host + "/repos/o/r/pulls/7",), fix.urls())


def t_a_redirect_is_refused():
    handler = GH._RefuseRedirect()
    try:
        handler.redirect_request(
            type("R", (), {"full_url": "https://api.github.com/user"})(),
            None, 302, "Found", {}, "https://evil.example/x")
    except urllib.error.HTTPError as exc:
        check("a redirect raises instead of following it", True)
        check("... and the sentence says why", "token" in str(exc), str(exc))
    except Exception as exc:                       # noqa: BLE001
        check("a redirect raises instead of following it", False, repr(exc))
    else:
        check("a redirect raises instead of following it", False, "it followed it")


# --------------------------------------------------------------------------
#   2. The read scopes are a closed set, and a name is checked before it is used
# --------------------------------------------------------------------------


def t_the_scopes_are_closed_and_names_are_checked():
    check("the scopes are exactly the four the owner named",
          GH.SCOPES == ("repos", "pulls", "issues", "runs"), GH.SCOPES)
    # An EMPTY scope is not a refusal: it is the documented default ("repos"),
    # the same as leaving the argument out.
    check("an empty scope means the documented default, not an error",
          GH.plan_list({"scope": "", "repo": "o/r"}).urls()
          == (GH.GITHUB_API + "/user/repos?per_page=20&sort=updated",),
          GH.plan_list({"scope": "", "repo": "o/r"}).urls())
    for bad in ("all", "everything", "orgs", "PULLS please", "https://evil.example"):
        try:
            GH.plan_list({"scope": bad, "repo": "o/r"})
        except GH.GitHubError:
            continue
        check(f"a scope outside the four is refused: {bad!r}", False)
        return
    check("a scope outside the four is refused", True)

    refused = 0
    for bad_repo in ("../../etc/passwd", "o/r?x=1", "o/r#frag", "o", "a/b/c",
                     "o/r\nX: y", "o\\r", ""):
        try:
            GH.plan_list({"scope": "pulls", "repo": bad_repo})
        except GH.GitHubError:
            refused += 1
    check("every repository name that is not owner/name is refused",
          refused == 8, refused)

    for bad_path in ("../secrets.txt", "/a/../../b", "a?x=1", "a#b", ""):
        try:
            GH.plan_read_file({"repo": "o/r", "path": bad_path})
        except GH.GitHubError:
            continue
        check(f"a path that is not a path inside the repo is refused: {bad_path!r}",
              False)
        return
    check("a path that is not a path inside the repo is refused", True)

    for bad_number in ("abc", "1; rm", "../1", ""):
        try:
            GH.plan_comment({"repo": "o/r", "number": bad_number, "body": "hi"})
        except GH.GitHubError:
            continue
        check(f"a number that is not a number is refused: {bad_number!r}", False)
        return
    check("a number that is not a number is refused", True)

    # A path is percent-encoded rather than pasted, so a space is not a break.
    r = GH.plan_read_file({"repo": "o/r", "path": "docs/a b.md"})
    check("a space in a path is encoded, not left to break the URL",
          "a%20b.md" in r.urls()[0], r.urls())


# --------------------------------------------------------------------------
#   3. The token is never printed
# --------------------------------------------------------------------------


def t_the_token_never_appears_in_any_output():
    shown = []
    for tool in ALL_TOOLS:
        r, text = _card(tool)
        shown.extend([text, json.dumps(r.body or {}), str(r.urls())])
    fake = Fake(200, json.dumps([{"full_name": "o/r", "private": True},
                                 {"full_name": "o/r2"}]))
    for tool in ALL_TOOLS:
        _r, out = _run(tool, fake)
        shown.append(json.dumps(out))
    leaked = [s for s in shown if TOKEN in s]
    check("the token is in none of the cards, bodies, addresses or results",
          not leaked, leaked[:2])

    # CONTROL: it really was sent, in the header, so the check above is not
    # passing because the module forgot to authenticate at all.
    sent = [c for c in fake.calls if c["headers"].get("Authorization") == f"Bearer {TOKEN}"]
    check("CONTROL: it was sent, in the Authorization header",
          len(sent) == len(fake.calls) and bool(sent),
          (len(sent), len(fake.calls)))

    # A server that echoes the token back must not get it onto the card or into
    # the tool result either.
    echo = Fake(200, json.dumps([{"full_name": TOKEN}]))
    r, out = _run("github_list", echo)
    check("a server that echoes the token back is scrubbed before it is shown",
          TOKEN not in json.dumps(out), json.dumps(out)[:200])

    check("the card says a token is used, without saying which",
          "token" in GH.describe(r).lower(), GH.describe(r))


# --------------------------------------------------------------------------
#   4. No token, no card - said plainly
# --------------------------------------------------------------------------


def t_a_read_with_no_token_says_connect_github_and_raises_no_card():
    no = _Token("")
    with no:
        for tool in ALL_TOOLS:
            state, text = AG.TOOLS[tool].prepare(dict(ARGS[tool]))
            ok = isinstance(state, AG._GitHubNoToken)
            check(f"{tool}: no token is a plain answer, not a card", ok, repr(state))
            check(f"{tool}: ... and the words say what to do",
                  "connect GitHub" in getattr(state, "words", ""),
                  getattr(state, "words", ""))
            check(f"{tool}: ... and no card text was built at all", text == "", repr(text))
    check("the sentence is the module's own, in one place",
          "connect GitHub" in GH.NOT_CONNECTED and "\"connect GitHub\"" in GH.NOT_CONNECTED,
          GH.NOT_CONNECTED)

    # The refusal is BEFORE the gate: `_one_call` answers and returns, so no
    # card is raised. Proved structurally with `ast` nodes - no source text is
    # read as a string - because driving the whole turn loop would need a model.
    agent_tree = ast.parse((HERE / "jarvis_agent.py").read_text(encoding="utf-8"))
    one_call = next((n for n in ast.walk(agent_tree)
                     if isinstance(n, ast.FunctionDef) and n.name == "_one_call"), None)
    branch = None
    if one_call is not None:
        for node in ast.walk(one_call):
            if not isinstance(node, ast.If):
                continue
            has_github = any(
                isinstance(n, ast.Compare) and isinstance(n.ops[0], ast.In)
                and isinstance(n.left, ast.Name) and n.left.id == "name"
                and any(isinstance(c, ast.Name) and c.id == "GITHUB_TOOLS"
                        for c in n.comparators)
                for n in ast.walk(node.test))
            has_state = any(
                isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                and n.func.id == "isinstance" and len(n.args) == 2
                and isinstance(n.args[1], ast.Name)
                and n.args[1].id == "_GitHubNoToken"
                for n in ast.walk(node.test))
            if has_github and has_state:
                branch = node
                break
    check("_one_call answers the no-token case itself", branch is not None)

    def _calls(node, wanted):
        return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                   and n.func.id == wanted for n in ast.walk(node))

    if branch is not None:
        check("... before any gate call in that branch",
              not _calls(branch, "jarvis_gate") and not _calls(branch, "check"),
              ast.unparse(branch)[:200])
        connected_false = False
        for node in ast.walk(branch):
            if isinstance(node, ast.Dict):
                pairs = dict(zip(
                    [k.value if isinstance(k, ast.Constant) else None for k in node.keys],
                    node.values))
                if (isinstance(pairs.get("connected"), ast.Constant)
                        and pairs["connected"].value is False):
                    connected_false = True
        check("... and it says it raised no card", connected_false,
              ast.unparse(branch)[:200])


# --------------------------------------------------------------------------
#   5. Each action is ONE card naming exactly what it will do
# --------------------------------------------------------------------------


def t_each_action_is_one_card_naming_what_it_does():
    for tool in ACTION_TOOLS:
        r, text = _card(tool)
        if tool in MULTI_STEP_ACTIONS:
            # A GET that pins the live state, then exactly ONE write - never
            # more than one thing changed.
            writes = [s for s in r.steps if s.method != "GET"]
            check(f"{tool}: one GET first, then exactly ONE write",
                  len(r.steps) >= 2 and r.steps[0].method == "GET"
                  and len(writes) == 1, [(s.method, s.path) for s in r.steps])
        else:
            check(f"{tool}: exactly one request", len(r.steps) == 1, r.steps)
        check(f"{tool}: the card prints every address it will use",
              all(u in text for u in r.urls()), text[:300])
        missing = [w for w in MUST_NAME[tool] if w not in text]
        check(f"{tool}: the card names exactly what it will do", not missing, missing)
        check(f"{tool}: it is decided under its own action",
              r.action == tool and r.action in GH.ACTIONS, r.action)
        check(f"{tool}: a person must say yes (NEEDS_A_PERSON)",
              tool in AG.NEEDS_A_PERSON, sorted(AG.NEEDS_A_PERSON))
        # One request, and never a DELETE: nothing here can remove anything.
        check(f"{tool}: the one request is a GET, POST or PUT, never a DELETE",
              r.steps[0].method in ("GET", "POST", "PUT"), r.steps[0].method)

    for tool in POST_ACTION_TOOLS:
        r, text = _card(tool)
        check(f"{tool}: it says nothing is merged, pushed or closed",
              "merged" in text and "pushed" in text and "closed" in text,
              text[-200:])
        check(f"{tool}: the one request is a POST",
              r.steps[0].method == "POST", r.steps[0].method)

    r, text = _card("github_comment")
    check("a comment carries ONLY the body - no other field can be added",
          _json_body({"body": json.dumps(r.body).encode()}) == {"body": r.body["body"]},
          r.body)
    r, text = _card("github_open_issue")
    check("an issue carries a title and a body, and nothing else",
          set(r.body) == {"title", "body"}, sorted(r.body))

    long_text = "x" * (GH.MAX_TEXT + 1)
    try:
        GH.plan_comment({"repo": "o/r", "number": "1", "body": long_text})
    except GH.GitHubError as exc:
        check("a comment too long for ONE card is refused, never cut",
              "longer" in str(exc), str(exc))
    else:
        check("a comment too long for ONE card is refused, never cut", False)


def t_the_reads_ask_too_and_never_write():
    for tool in READ_TOOLS:
        r, text = _card(tool)
        check(f"{tool}: a read is a GET or a GET pair",
              all(s.method == "GET" for s in r.steps), [s.method for s in r.steps])
        check(f"{tool}: a read carries no body at all", r.body is None, r.body)
        check(f"{tool}: a read is decided under github_inspect",
              r.action == GH.ACTION_INSPECT, r.action)
        # 2026-11-10 23:00 PT: the owner chose card-free GitHub reads. The five
        # reads left NEEDS_A_PERSON, and the switchable `github_inspect` read
        # row on the What asks first page is how the owner puts the card back
        # (ONE card + Windows Hello; turning it off again is instant).
        check(f"{tool}: a read is card-free (not in NEEDS_A_PERSON)",
              tool not in AG.NEEDS_A_PERSON)
        check(f"{tool}: the card says nothing on GitHub changes",
              "Nothing on GitHub changes" in text, text[:200])


# --------------------------------------------------------------------------
#   6. Failures are plain sentences, with no HTTP code in them
# --------------------------------------------------------------------------


def t_a_refused_token_is_a_plain_sentence():
    r = _card("github_list")[0]
    for status, words in ((401, "refused"), (403, "said no"), (404, "nothing there"),
                          (429, "Too many"), (0, "could not be reached"),
                          (500, "problem on its own side")):
        with _Token():
            out = GH.run(r, fetch=Fake(status, "{}"), approved=True)
        err = out.get("error", "")
        check(f"{status}: it fails, and says so in words",
              out.get("ok") is False and words.lower() in err.lower(), err)
        check(f"{status}: no HTTP code reaches the owner's answer",
              not re.search(r"\b(?:HTTP|40[0-9]|429|500)\b", err), err)


def t_the_ci_answer_tells_the_truth_about_logs():
    """The 2026-11-10 review / ruling Q1 item 7: the old sentence was false.

    `_job_log` reads the end of a failing check's log, and `_failing_evidence`
    reads GitHub's annotations, while a fix is being prepared - so "GitHub keeps
    the log; Atlas does not read it" contradicted the module's own code. This
    pins the true sentence and that it points at the flow that shows the evidence.
    """
    failed = json.dumps({"workflow_runs": [
        {"name": "CI", "status": "completed", "conclusion": "failure",
         "head_branch": "main"}]})
    _r, out = _run("github_ci_status", Fake(200, failed))
    text = out.get("text", "")
    check("a failed CI run is still reported as failed", "failed" in text, text)
    check("... and the answer no longer says Atlas does not read the log",
          "Atlas does not read it" not in text
          and "GitHub keeps the log" not in text, text)
    check("... it says Atlas can read the end of a failing check's log and "
          "GitHub's annotations",
          "end of a failing check's log" in text and "annotations" in text, text)
    check("... and points at the fix flow that shows them",
          "fix and push" in text, text)


# --------------------------------------------------------------------------
#   7. Nothing private is ever sent
# --------------------------------------------------------------------------


def t_nothing_private_is_ever_sent():
    # Values that must never appear in a request this module builds. They are
    # marked so a leak is unmistakable.
    PRIVATE = ("sister@example.com", "C:\\Users\\alex\\Documents\\tax.pdf",
               "my saved memory: the owner is buying a house",
               "correct-horse-battery-staple", "sk-EMAIL-ACCOUNT-PASSWORD")
    sent = []
    fake = Fake(200, "[]")
    for tool in ALL_TOOLS:
        _run(tool, fake)
    for call in fake.calls:
        sent.append(call["url"])
        sent.append((call["body"] or b"").decode("utf-8", "replace"))
        sent.append(json.dumps({k: v for k, v in call["headers"].items()
                                if k.lower() != "authorization"}))
    blob = "\n".join(sent)
    leaked = [p for p in PRIVATE if p in blob]
    check("no email address, file path, saved memory or credential is sent",
          not leaked, leaked)

    # And the module holds no reader for them: it imports no mailbox, memory or
    # file module at all, so there is nothing to read them WITH.
    # And the module holds no reader for them: its real import graph names no
    # mailbox, memory or file module, so there is nothing to read them WITH.
    # Structured from `ast` nodes, not a regex over the text: an import is an
    # AST node, so a docstring that names one is never mistaken for one.
    gh_tree = ast.parse((HERE / "jarvis_github.py").read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(gh_tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    private = {"jarvis_email", "jarvis_memory", "jarvis_files", "jarvis_notes",
               "jarvis_token_store", "jarvis_web", "jarvis_browser"}
    # jarvis_token_store IS imported, inside _token() - that is the one read of
    # the owner's own secret, and it is named here rather than hidden.
    bad = sorted(imported & (private - {"jarvis_token_store"}))
    check("it imports no mailbox, memory, notes or file module", not bad, bad)
    token_target_calls = [n for n in ast.walk(gh_tree)
                          if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                          and n.func.id == "token_target"]
    check("... and the one secret it reads is its own token, by name",
          "jarvis_token_store" in imported and bool(token_target_calls),
          (sorted(imported), len(token_target_calls)))


# --------------------------------------------------------------------------
#   8. There is no tool that can merge, push, commit, delete or close
# --------------------------------------------------------------------------


def t_merge_and_push_exist_only_behind_their_own_cards():
    """2026-11-10: merging and PR-branch pushing exist now - and only carded.

    Before this date the same test pinned their ABSENCE. The owner's ruling
    replaced that: the absolute bans that remain are force-push, squash-merge,
    rebase-merge, admin bypass, auto-merge, bypassing required checks, pushing
    to main/master/release/*, and deleting or closing a repository or branch.
    """
    forbidden = re.compile(r"squash|rebase|admin|force|delete|remove|close|"
                           r"write_file|edit_file|create_branch", re.I)
    # `pack_remove` is the ONE non-GitHub tool whose name matches ("remove"), and
    # it is the pack manager's own ledger delete after one `modify_own_code`
    # card - see its note in `jarvis_agent.TOOLS`. It holds no repository,
    # branch or remote. Exempted here rather than renamed; the GitHub checks
    # below still hold every GitHub tool to the rule.
    # `vault_delete` (2026-11-30, PR-N1) is the second non-GitHub tool whose
    # name matches: it moves ONE to twenty named notes of the owner's own
    # Obsidian vault into that vault's .trash under ONE approval card, with the
    # bytes kept and `vault_read`/`vault_write` to put them back. It holds no
    # repository, branch, remote, issue or pull request - so it is exempt here
    # for the same reason `pack_remove` is, and every GitHub tool is still held
    # to the rule by the checks below.
    NOT_GITHUB_BY_NAME = {"pack_remove", "vault_delete"}
    offenders = sorted(n for n in AG.TOOLS
                       if forbidden.search(n) and n not in NOT_GITHUB_BY_NAME)
    check("no registered tool can squash, rebase, admin, force, delete or close",
          not offenders, offenders)

    # The only two merge/push tools are the two carded ones, and each is at
    # "ask" and in NEEDS_A_PERSON.
    merge_push = sorted(n for n in AG.TOOLS
                        if n.startswith("github") and re.search(r"merge|push", n))
    check("the only merge/push tools are the two carded ones",
          merge_push == ["github_fix_and_push", "github_merge_pr"], merge_push)
    for tool in merge_push:
        check(f"{tool}: it is a carded action, not a read",
              tool in AG.GITHUB_ACTION_TOOLS and tool in AG.NEEDS_A_PERSON, tool)

    # The ruling's sentence, word for word - extended 2026-11-10 for Q3/Q4,
    # then corrected the same day at 23:00 when the owner overturned the
    # close_issue ban for ONE carded action (and banned bulk close instead).
    check("the refusal is the owner's 2026-11-10 sentence, word for word",
          GH.never_words() == (
              "Atlas can never force-push, squash-merge or rebase, use an "
              "admin bypass, turn on auto-merge, bypass required checks, push "
              "directly to main, approve a pull request in your name, edit a "
              "comment, dispatch a workflow, use a gist, close or reopen more "
              "than one issue at a time, or delete/close repositories or "
              "branches; every merge, push, edit, review, label change or issue "
              "close needs your yes: its own approval card, a plan card that "
              "names it, or a trusted hour you opened."), GH.never_words())
    check("the module names every ban that remains",
          {"force_push", "squash_merge", "rebase_merge", "admin_bypass",
           "auto_merge", "bypass_required_checks", "push_to_main",
           "delete_repository", "close_repository", "delete_branch",
           "close_branch", "bulk_close"} <= GH.NEVER, sorted(GH.NEVER))
    check("... and the four permanently banned verbs Q3/Q4 added",
          {"approve_pr", "edit_comment", "workflow_dispatch",
           "gist"} <= GH.NEVER, sorted(GH.NEVER))
    check("... and close_issue LEFT the set by the owner's 23:00 decision",
          "close_issue" not in GH.NEVER, sorted(GH.NEVER))
    check("... and the one sentence covers every one of them",
          all(w in GH.never_words() for w in
              ("force-push", "squash-merge", "rebase", "admin bypass",
               "auto-merge", "bypass required checks", "main",
               "approve a pull request", "edit a comment",
               "dispatch a workflow", "gist", "more than one issue",
               "delete/close", "approval card"))
          and "close an issue" not in GH.never_words(),
          GH.never_words())
    check("... and plain merge/push are NOT banned any more - they are carded",
          "merge" not in GH.NEVER and "push" not in GH.NEVER, sorted(GH.NEVER))

    check("no planner exists for a banned verb",
          not [n for n in dir(GH) if n.startswith("plan_")
               and forbidden.search(n[len("plan_"):])],
          [n for n in dir(GH) if n.startswith("plan_")])

    # Every action tool's own description still says what it cannot do, and the
    # two new ones say it about themselves rather than claiming more.
    for tool in POST_ACTION_TOOLS:
        desc = AG.TOOLS[tool].description.lower()
        check(f"{tool}: its description says it never merges, pushes or closes",
              all(w in desc for w in ("merge", "push", "closes")), desc)
    merge_desc = AG.TOOLS["github_merge_pr"].description.lower()
    check("github_merge_pr says merge commit only, and never squash/rebase/admin",
          all(w in merge_desc for w in ("merge commit", "squash", "rebase",
                                        "admin", "auto-merge")), merge_desc)
    fix_desc = AG.TOOLS["github_fix_and_push"].description.lower()
    check("github_fix_and_push says never force-push and never a protected branch",
          "force-pushes" in fix_desc and "protected branch" in fix_desc, fix_desc)


def t_no_squash_rebase_admin_or_force_path_exists():
    """The merge method is a constant, and nothing can make it anything else."""
    gh_tree = ast.parse((HERE / "jarvis_github.py").read_text(encoding="utf-8"))
    # Docstrings talk ABOUT the body; the AST is what actually runs.
    check("MERGE_METHOD is merge", GH.MERGE_METHOD == "merge", GH.MERGE_METHOD)
    # Every place a merge body is written, it is written from the constant:
    # a "merge_method" DICT KEY may only carry the Name MERGE_METHOD.
    merge_values = []
    for node in ast.walk(gh_tree):
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value == "merge_method":
                    merge_values.append(value)
    check("no merge_method literal exists outside the one constant",
          len(merge_values) == 1 and isinstance(merge_values[0], ast.Name)
          and merge_values[0].id == "MERGE_METHOD",
          [ast.unparse(v) for v in merge_values])
    const_values = [n.value.value for n in ast.walk(gh_tree)
                    if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
                    for t in n.targets if isinstance(t, ast.Name)
                    and t.id == "MERGE_METHOD"]
    check("the constant's only value is \"merge\"",
          const_values == ["merge"], const_values)
    check("no action name or step path mentions squash, rebase, admin or force",
          not [a for a in GH.ACTIONS
               if re.search(r"squash|rebase|admin|force", a)]
          and not [s.path for r in (GH.plan_merge_pr(
              {"repo": "o/r", "number": "1", "head_sha": "a" * 40,
               "title": "One fix", "base_ref": "main"}),)
              for s in r.steps if re.search(r"squash|rebase|admin|force", s.path)],
          GH.ACTIONS)
    check("the banned git flags are the exact set the owner named",
          GH.BANNED_GIT_FLAGS == {"--force", "--force-with-lease", "-f",
                                  "--delete", "--mirror", "--all"},
          sorted(GH.BANNED_GIT_FLAGS))
    # A merge request that carries squash/rebase fields cannot smuggle them in:
    # the body is built field by field from the planner's own two values.
    r = GH.plan_merge_pr({"repo": "o/r", "number": "1", "head_sha": "a" * 40,
                          "title": "One fix", "base_ref": "main",
                          "body": {"merge_method": "squash"},
                          "commit_title": "x", "commit_message": "y"})
    check("a model's own merge body or commit title is ignored entirely",
          r.body == {"merge_method": "merge", "sha": "a" * 40}, r.body)
    # And a sha that is not a full 40 hex characters is refused, not shortened.
    # An EMPTY one is no longer an error: since 2026-11-15 leaving all three out
    # is how the model asks Atlas to read the pull request and pin its head
    # (t_an_approved_merge_card_names_the_real_head... drives that).
    for bad in ("abc", "a" * 39, "a" * 41, "HEAD", "refs/heads/main",
                "z" * 40):
        try:
            GH.plan_merge_pr({"repo": "o/r", "number": "1", "head_sha": bad})
        except GH.GitHubError:
            continue
        check(f"a head sha that is not 40 hex characters is refused: {bad!r}",
              False)
        return
    check("a head sha that is not 40 hex characters is refused", True)
    check("an upper-case sha is accepted only by folding it to lower case",
          GH.plan_merge_pr({"repo": "o/r", "number": "1",
                            "head_sha": "A" * 40, "title": "One fix",
                            "base_ref": "main"}).expected_sha == "a" * 40)


# --------------------------------------------------------------------------
#   9. The patch, the tiers, and every table a new tool has to join
# --------------------------------------------------------------------------


def _tables_of(source: str, name: str):
    """The dict literal `name` in `source`, or None."""
    for node in ast.parse(source).body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) \
                and node.target.id == name and isinstance(node.value, ast.Dict):
            return ast.literal_eval(node.value)
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict) \
                and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    return None


def _updated_rows(source: str, name: str) -> dict:
    """`name.update({...})` calls anywhere in `source`, merged."""
    out = {}
    for node in ast.walk(ast.parse(source)):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "update"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == name
                and len(node.args) == 1 and isinstance(node.args[0], ast.Dict)):
            out.update(ast.literal_eval(node.args[0]))
    return out


def t_the_patch_applies_and_reverses_byte_for_byte():
    if not PATCH.is_file():
        check("github-tools.patch exists", False, str(PATCH))
        return
    if not GATE_BASE.is_file():
        skip("the patch rehearsal needs jarvis-backend/jarvis_gate.py")
        return
    text = PATCH.read_text(encoding="utf-8")
    targets = sorted({line[6:].strip() for line in text.splitlines()
                      if line.startswith("+++ b/")})
    check("the patch touches jarvis_gate.py and nothing else",
          targets == ["jarvis_gate.py"], targets)
    check("it is ONE hunk", len([l for l in text.splitlines()
                                 if l.startswith("@@")]) == 1,
          [l for l in text.splitlines() if l.startswith("@@")])

    # The published base IS the state the whole stack leaves, so the patch is
    # rehearsed the other way round: reverse it out of the base (that gives the
    # text before it), then apply it forwards again. The first version of this
    # test read `HEAD:jarvis-backend/jarvis_gate.py` as "the text before it" -
    # which is the SAME file once the base change is committed, so it could only
    # ever have passed before the commit and failed in CI.
    box = _TMP / "gatecheck"
    if box.exists():
        shutil.rmtree(box)
    box.mkdir(parents=True)
    after = GATE_BASE.read_bytes()
    (box / "jarvis_gate.py").write_bytes(after)
    run = lambda *a: subprocess.run(["git", "-C", str(box)] + list(a),  # noqa: E731
                                    capture_output=True, text=True)
    run("init", "-q")
    run("config", "core.autocrlf", "false")
    rev = run("apply", "-R", "--verbose", str(PATCH))
    check("the patch REVERSES out of the published base cleanly", rev.returncode == 0,
          rev.stderr[-400:])
    pre = (box / "jarvis_gate.py").read_bytes()
    check("... and the result is not the base any more (it really removed "
          "something)", pre != after, "the reversed file is byte-identical")
    fwd = run("apply", "--verbose", str(PATCH))
    check("... and applies forwards again, byte for byte",
          fwd.returncode == 0 and (box / "jarvis_gate.py").read_bytes() == after,
          (fwd.returncode, fwd.stderr[-400:]))

    # It must NOT sit after web-search-grant.patch's own block: that patch's last
    # hunk ends at EOF, and anything appended after it makes the reversal fail.
    # Rehearsed here so this suite fails at the desk, not only in that one.
    wsg = REPO / "backend" / "web-search-grant.patch"
    if wsg.is_file():
        wbox = _TMP / "wsgreverse"
        if wbox.exists():
            shutil.rmtree(wbox)
        wbox.mkdir(parents=True)
        (wbox / "jarvis_gate.py").write_bytes(after)
        wrun = lambda *a: subprocess.run(["git", "-C", str(wbox)] + list(a),  # noqa: E731
                                         capture_output=True, text=True)
        wrun("init", "-q")
        wrun("config", "core.autocrlf", "false")
        wrev = wrun("apply", "-R", "--verbose", str(wsg))
        check("web-search-grant.patch still reverses out of the base - this patch "
              "did not land after its end-of-file block",
              wrev.returncode == 0, wrev.stderr[-400:])

    # It is in the list the installer applies, or it never reaches the owner.
    sys.path.insert(0, str(HERE))
    import _stack
    order = list(_stack.order())
    check("the installer applies it", "github-tools.patch" in order,
          order[-3:])
    at = order.index("github-tools.patch") if "github-tools.patch" in order else -1
    check("... immediately after web-search-grant.patch, and ABOVE that patch's "
          "own end-of-file block - which has to stay the last bytes",
          at > 0 and order[at - 1] == "web-search-grant.patch",
          order[max(0, at - 1):at + 1])
    check("... and before unknown-risk-approvable.patch, which must stay the LAST "
          "writer of jarvis_gate.py",
          "unknown-risk-approvable.patch" in order[at + 1:] if at >= 0 else False,
          order[-4:])
    check("... and plugin-loader.patch stays last of all",
          order[-1] == "plugin-loader.patch", order[-2:])


def t_the_gate_knows_the_ten_tools_and_six_actions():
    if not GATE_BASE.is_file():
        skip("the gate tables need jarvis-backend/jarvis_gate.py")
        return
    src = GATE_BASE.read_text(encoding="utf-8")
    actions = _tables_of(src, "_TOOL_ACTIONS") or {}
    actions.update(_updated_rows(src, "_TOOL_ACTIONS"))
    risk = _tables_of(src, "_RISK") or {}
    risk.update(_updated_rows(src, "_RISK"))

    EXPECTED = {
        "github_list": GH.ACTION_INSPECT,
        "github_read_file": GH.ACTION_INSPECT,
        "github_ci_status": GH.ACTION_INSPECT,
        "github_pr_scan": GH.ACTION_INSPECT,
        "github_pr_detail": GH.ACTION_INSPECT,
        "github_comment": GH.ACTION_COMMENT,
        "github_open_issue": GH.ACTION_OPEN_ISSUE,
        "github_rerun_workflow": GH.ACTION_RERUN,
        "github_create_repo": GH.ACTION_CREATE_REPO,
        "github_merge_pr": GH.ACTION_MERGE,
        "github_fix_and_push": GH.ACTION_FIX_PUSH,
        # The fix tool's "write" stage is passed to the gate under its own ACTION
        # name (never a second tool), so the mapping is an action-to-itself row.
        "github_fix_write": GH.ACTION_FIX_WRITE,
        "github_open_pr": GH.ACTION_OPEN_PR,
        "github_workflow": GH.ACTION_WORKFLOW,
        "github_issue_labels": GH.ACTION_ISSUE_LABELS,
        "github_edit_pr": GH.ACTION_EDIT_PR,
        "github_pr_review": GH.ACTION_PR_REVIEW,
        "github_issue_state": GH.ACTION_ISSUE_STATE,
        # github_search hands the gate its OWN action name (Q3/Q4, 2026-11-11):
        # `_github_search_action_name()` answers with one of these two, so each
        # is an action-to-itself row exactly as github_fix_write's is.
        "github_search_run": "github_search_run",
        "github_search_run_authenticated": "github_search_run_authenticated",
        # Full GitHub mode's own chat tool (2026-11-25) is the third
        # action-to-itself row: it is a PC setting, not one of the eighteen
        # GitHub tools, and its action is the mode's own card. It shares the
        # `github` prefix only because it is the mode's name.
        "github_mode": "github_mode",
        # The plan card (2026-12-23): one card for one job's writes, gated
        # under its own name like the mode's card above.
        "github_plan": "github_plan",
    }
    for tool, action in EXPECTED.items():
        check(f"the gate maps {tool} to {action}",
              actions.get(tool) == action, actions.get(tool))
    check("the mapping is exactly the GitHub surface plus the action-to-itself row",
          set(EXPECTED) == {k for k in actions if str(k).startswith("github") or
                            k == "github_fix_write"},
          sorted(set(actions) - set(EXPECTED)))

    WRITES = (GH.ACTION_COMMENT, GH.ACTION_OPEN_ISSUE, GH.ACTION_RERUN,
              GH.ACTION_CREATE_REPO, GH.ACTION_MERGE, GH.ACTION_FIX_PUSH,
              GH.ACTION_FIX_WRITE, GH.ACTION_OPEN_PR, GH.ACTION_WORKFLOW,
              GH.ACTION_ISSUE_LABELS, GH.ACTION_EDIT_PR, GH.ACTION_PR_REVIEW,
              GH.ACTION_ISSUE_STATE)
    for action in (GH.ACTION_INSPECT,) + WRITES:
        row = risk.get(action)
        check(f"{action} is classified, so its card is not 'unknown'",
              isinstance(row, tuple) and len(row) == 3, row)
    check("the read action is reversible and outbound, like every read of a page",
          risk.get(GH.ACTION_INSPECT, ("",))[0:2] == ("yes", "outbound"),
          risk.get(GH.ACTION_INSPECT))
    for action in (GH.ACTION_COMMENT, GH.ACTION_OPEN_ISSUE, GH.ACTION_RERUN,
                   GH.ACTION_CREATE_REPO, GH.ACTION_MERGE, GH.ACTION_FIX_PUSH,
                   GH.ACTION_OPEN_PR, GH.ACTION_WORKFLOW, GH.ACTION_PR_REVIEW):
        check(f"{action} cannot be undone, and is advertised as such",
              risk.get(action, ("",))[0] == "no", risk.get(action))
    # Reversible ones say so: the write inside the copy (local), a label change,
    # a title/body edit and one issue's state (the owner's 23:00 decision).
    check("the fix write is reversible and local, and says so",
          risk.get(GH.ACTION_FIX_WRITE, ("", ""))[0:2] == ("yes", "local"),
          risk.get(GH.ACTION_FIX_WRITE))
    for action in (GH.ACTION_ISSUE_LABELS, GH.ACTION_EDIT_PR,
                   GH.ACTION_ISSUE_STATE):
        check(f"{action} is reversible and outbound, and says so",
              risk.get(action, ("", ""))[0:2] == ("yes", "outbound"),
              risk.get(action))
    for action, must_say in (
            (GH.ACTION_MERGE, ("merge commit", "cannot", "undone")),
            (GH.ACTION_FIX_PUSH, ("push", "branch", "cannot")),
            (GH.ACTION_FIX_WRITE, ("one file", "no github token",
                                   "cannot delete")),
            (GH.ACTION_OPEN_PR, ("new branch", "pull request", "cannot be taken back")),
            (GH.ACTION_WORKFLOW, ("cancel", "workflow", "cannot")),
            (GH.ACTION_PR_REVIEW, ("review", "never an approve", "cannot")),
            (GH.ACTION_ISSUE_STATE, ("one issue", "close", "reopen"))):
        words = str(risk.get(action, ("", "", ""))[2]).lower()
        check(f"{action}'s risk words say exactly what changes and whether it "
              f"can be undone", all(w in words for w in must_say), words)

    # The patch's added lines must be visible to the parsers the other suites
    # use: one `_TOOL_ACTIONS` line per tool, one `"action": (row` per action.
    ptext = PATCH.read_text(encoding="utf-8")
    for tool in ALL_TOOLS:
        check(f"the patch's own + line carries {tool}",
              bool(re.search(r'^\+\s*"%s":\s*"[a-z_]+",?\s*$' % tool, ptext, re.M)),
              tool)
    for action in (GH.ACTION_INSPECT,) + WRITES:
        check(f"the patch's own + line carries the {action} risk row",
              bool(re.search(r'^\+\s*"%s":\s*\(' % action, ptext, re.M)), action)


def t_every_tier_is_ask_and_the_tables_are_joined():
    WRITES = (GH.ACTION_COMMENT, GH.ACTION_OPEN_ISSUE, GH.ACTION_RERUN,
              GH.ACTION_CREATE_REPO, GH.ACTION_MERGE, GH.ACTION_FIX_PUSH,
              GH.ACTION_FIX_WRITE, GH.ACTION_OPEN_PR, GH.ACTION_WORKFLOW,
              GH.ACTION_ISSUE_LABELS, GH.ACTION_EDIT_PR, GH.ACTION_PR_REVIEW,
              GH.ACTION_ISSUE_STATE)
    for toml_path in TOMLS:
        text = toml_path.read_text(encoding="utf-8")
        try:
            import tomllib
        except ImportError:                  # Python < 3.11
            import tomli as tomllib          # type: ignore
        tiers = tomllib.loads(text)["autonomy"]["tiers"]
        # The owner's 2026-11-10 23:00 decision: READS ARE CARD-FREE.
        check(f"{toml_path.name}: github_inspect ships as auto (card-free reads)",
              tiers.get(GH.ACTION_INSPECT) == "auto", tiers.get(GH.ACTION_INSPECT))
        for action in WRITES:
            check(f"{toml_path.parent.name}/{toml_path.name}: {action} ships as ask",
                  tiers.get(action) == "ask", tiers.get(action))
        check(f"{toml_path.name}: github_read stayed 'auto' (the watch needs it)",
              tiers.get("github_read") == "auto", tiers.get("github_read"))
        banned = [k for k in tiers
                  if re.match(r"github_", k)
                  and re.search(r"squash|rebase|admin|force|delete", k)]
        check(f"{toml_path.name}: no tier line names a banned action", not banned,
              banned)

    ALL_ACTIONS = (GH.ACTION_INSPECT,) + WRITES
    for action in ALL_ACTIONS:
        check(f"the card has plain words for {action}", action in CW.TITLES,
              sorted(CW.TITLES))
        check(f"... and they read as an action, not a code name",
              CW.has_written_title(action), CW.TITLES.get(action))

    import jarvis_reach as REACH
    import jarvis_claims as CLAIMS
    for tool in ALL_TOOLS:
        check(f"the Reach page has plain words for {tool}", tool in REACH.TOOL_NAMES)
    for tool in READ_TOOLS:
        check(f"{tool} is a read-only tool for the claim checker",
              tool in CLAIMS.READ_ONLY_TOOLS)
    for tool in ACTION_TOOLS:
        check(f"{tool} is an acting tool for the claim checker",
              tool in CLAIMS.ACTING_TOOLS)

    import jarvis_asks_first as AF
    names = {n for _title, members in AF.GROUPS for n in members}
    for action in ALL_ACTIONS:
        check(f"the 'What asks first' page has a row for {action}",
              action in names, sorted(names - {action})[:5])

    import jarvis_owner_check as OC
    check("a GitHub read is a SMALL card on this PC", GH.ACTION_INSPECT in OC.SMALL_ACTIONS)
    for action in WRITES:
        check(f"{action} is NOT a small card - it needs the owner's own check",
              action not in OC.SMALL_ACTIONS, sorted(OC.SMALL_ACTIONS))


def t_every_write_declares_and_names_its_tier():
    """Gemini's Q5 ruling, Layer 1 (2026-11-16): no GitHub write is `unknown`.

    "Every write/destructive tool and intent MUST explicitly declare its tier
    (`ask` or `refuse`) rather than falling through to `unknown`."

    MEASURED BEFORE THIS TEST (the 2026-11-16 write-card audit): 12 of 12 write
    tools raised a complete card and nothing was written - that half was already
    right - but 0 of 12 named their tier, so a banned action and an ordinary one
    read alike on the screen. The tier lived only in `[autonomy.tiers]`, where a
    person never sees it. This pins the three halves that fix that: the
    DECLARATION in `jarvis_github.WRITE_TIERS`, the SENTENCE the card carries,
    and a banned intent being refused BEFORE any card exists.
    """
    # 1. THE DECLARATION. Every write tool has a row, and it is "ask".
    for tool in ACTION_TOOLS:
        check(f"{tool}: declares its own tier", tool in GH.WRITE_TIERS,
              sorted(GH.WRITE_TIERS))
        check(f"{tool}: ... and the tier is ask", GH.write_tier(tool) == "ask",
              GH.WRITE_TIERS.get(tool))
    # Every carded write ACTION resolves to that same declaration, including the
    # fix tool's separate "write" stage (its own action, same tool's tier).
    for action in GH.ACTIONS:
        check(f"the carded action {action} resolves to ask",
              GH.tier_for_action(action) == "ask",
              GH.WRITE_ACTION_TOOLS.get(action))
    # ... and the declaration AGREES with the gate's own source of truth, in BOTH
    # shipped settings copies. Without this, the card could say "ask" while
    # `[autonomy.tiers]` said something else and the test would still pass.
    try:
        import tomllib
    except ImportError:                      # Python < 3.11
        import tomli as tomllib              # type: ignore
    for toml_path in TOMLS:
        tiers = tomllib.loads(toml_path.read_text(encoding="utf-8"))["autonomy"]["tiers"]
        for tool in ACTION_TOOLS:
            check(f"{toml_path.parent.name}/{toml_path.name}: the gate resolves "
                  f"{tool} to its declared tier",
                  tiers.get(tool) == GH.write_tier(tool),
                  (tiers.get(tool), GH.write_tier(tool)))
        check(f"{toml_path.name}: the gate resolves the fix write stage to its "
              f"declared tier",
              tiers.get(GH.ACTION_FIX_WRITE) == GH.tier_for_action(GH.ACTION_FIX_WRITE),
              tiers.get(GH.ACTION_FIX_WRITE))

    # 2. THE CARD NAMES ITS OWN TIER, in the plain words a beginner reads. A
    #    "refuse" sentence is never on a card: a refused intent never gets one.
    for tool in ACTION_TOOLS:
        _r, text = _card(tool)
        check(f"{tool}: its card names its own tier",
              GH.TIER_WORDS["ask"] in text, text[-180:])
        check(f"{tool}: ... and it is not a refuse card",
              GH.TIER_WORDS["refuse"] not in text, text[-180:])

    # 3. NO FALL-THROUGH TO "unknown". An undeclared name is REFUSED, not
    #    answered "unknown" and not guessed at "ask".
    for undeclared in ("", "github_new_write", "unknown", "ask", "refuse"):
        try:
            GH.write_tier(undeclared)
        except GH.GitHubError as exc:
            check(f"{undeclared!r} has no declared tier, and is refused",
                  "no declared tier" in str(exc), str(exc))
        else:
            check(f"{undeclared!r} has no declared tier, and is refused", False)
    try:
        GH.tier_for_action("github_unknown_write")
    except GH.GitHubError:
        check("an undeclared ACTION is refused before a card is drawn", True)
    else:
        check("an undeclared ACTION is refused before a card is drawn", False)

    # 4. EVERY DESTRUCTIVE INTENT IS "refuse", and that set is the module's own
    #    never-list - ONE fact, not two that can drift apart.
    refuses = {name for name, tier in GH.WRITE_TIERS.items()
               if tier == "refuse"}
    check("the declared-refuse set is exactly the module's never-list",
          refuses == set(GH.NEVER), sorted(refuses ^ set(GH.NEVER)))
    check("every banned intent declares refuse",
          all(GH.write_tier(name) == "refuse" for name in GH.NEVER),
          sorted(n for n in GH.NEVER if GH.write_tier(n) != "refuse"))
    check("every declared tier is ask or refuse, and nothing else",
          set(GH.WRITE_TIERS.values()) == {"ask", "refuse"},
          sorted(set(GH.WRITE_TIERS.values())))

    # 5. FAIL-CLOSED: a "refuse" intent is refused BEFORE any card exists. The
    #    card's text IS `describe()`'s answer, so if the tool's own planner
    #    raises before `describe()` is called, there is no card text and nothing
    #    for the gate to ask. This drives the SAME seam `prepare()` uses in a
    #    real turn - not a hand-built Request and not merely the card's words.
    built = []
    real_describe = GH.describe
    GH.describe = lambda req: built.append(req) or real_describe(req)
    said = ""
    try:
        with _Token():
            try:
                AG.TOOLS["github_pr_review"].prepare(
                    dict(ARGS["github_pr_review"], event="APPROVE"))
            except GH.GitHubError as exc:
                said = str(exc)
    finally:
        GH.describe = real_describe
    check("an APPROVE review is refused before any card text is built",
          said and built == [], (said, built))
    check("... and the refusal names its tier out loud",
          GH.TIER_WORDS["refuse"] in said, said)


def t_a_file_read_shows_the_files_text_not_the_envelope():
    """DEF-042: the contents API answers in base64; the tool shows the FILE.

    Read on 2026-11-04, the tool returned the envelope itself - up to 40,000
    characters of base64 where its card, `jarvis_agent`'s tool description and
    `docs/JARVIS-API.md` section 190.1 promise ONE file's text - and this
    suite's fake returned plain text, so its checks could not catch that. The
    fake now returns what GitHub really sends, and the checks below fail if the
    decode is ever removed again.
    """
    _r, out = _run("github_read_file", Fake(200, _file_envelope(
        "# Jarvis\n\nThe README's own words.\n")))
    text = out.get("text", "")
    check("a base64 file answer is decoded to the file's own text",
          out.get("ok") is True and "The README's own words." in text
          and "# Jarvis" in text, repr(text)[:300])  # atlas-rename: keep (base64 of a README)
    check("... wrapped in the data delimiters, because a file is fetched text "
          "too (2026-11-10 prompt-injection hardening)",
          text.startswith(GH.GITHUB_TEXT_BEGINS)
          and text.endswith(GH.GITHUB_TEXT_ENDS), repr(text)[:300])
    check("... and never the envelope it arrived in",
          '"encoding"' not in text and '"content"' not in text
          and "base64" not in text, text[:200])

    _r, out = _run("github_read_file", Fake(200, _file_envelope("")))
    check("an empty file says so in one sentence, never the envelope",
          out.get("text") == "That file is empty.", out.get("text"))

    _r, out = _run("github_read_file", Fake(200, json.dumps(
        [{"name": "a.md", "type": "file", "path": "a.md"}])))
    check("a directory is a plain sentence, not a JSON list",
          out.get("ok") is True and "directory" in out.get("text", "")
          and "[" not in out.get("text", ""), out.get("text"))

    _r, out = _run("github_read_file",
                   Fake(200, _file_envelope("x", encoding="none")))
    check("encoding none is a plain sentence, not a silent empty answer",
          out.get("ok") is True and "did not send that file's text" in out.get("text", "")
          and "encoding" not in out.get("text", ""), out.get("text"))


def t_the_answer_is_bounded_and_unapproved_runs_send_nothing():
    _r, out = _run("github_read_file", Fake(200, _file_envelope(
        "a" * (GH.MAX_FILE_CHARS + 5000))))
    text = out.get("text", "")
    check("a huge file is cut, and says so",
          out.get("ok") and "(cut here)" in text, len(text))
    # The cap applies to the file's own text; the two data-delimiter lines are
    # the sanitizer's, not the file's, so they are allowed on top.
    ceiling = (GH.MAX_FILE_CHARS + len("\n(cut here)")
               + len(GH.GITHUB_TEXT_BEGINS) + len(GH.GITHUB_TEXT_ENDS) + 2)
    check("... at the file cap, not the socket cap",
          len(text) <= ceiling, (len(text), ceiling))

    for tool in ALL_TOOLS:
        _r, out = _run(tool, Fake(200, "[]"), approved=False)
        fake = Fake(200, "[]")
        _r, out = _run(tool, fake, approved=False)
        check(f"{tool}: without a person's yes nothing is sent at all",
              out.get("ok") is False and fake.calls == [],
              (out, fake.calls))


# --------------------------------------------------------------------------
#   10. github_create_repo (2026-11-09): ONE card before any network call, and
#       only what GitHub really answered afterwards
# --------------------------------------------------------------------------
#
# The owner's ask: "create a repository called Fitness Band". The card is the
# permission, so these checks drive the SAME seam the other tools use - prepare()
# builds the Request with no fetch at all, run() only works after approved=True -
# and they prove the body is the fixed shape, the token never leaves a card, a
# receipt or an error, and a 201 reports GitHub's own full name and address.


def t_create_repo_is_one_carded_call_before_any_network():
    fake = Fake(201, json.dumps({
        "full_name": "owner/Fitness-Band",
        "html_url": "https://github.com/owner/Fitness-Band", "private": True}))
    with _Token():
        r, text = AG.TOOLS["github_create_repo"].prepare(
            dict(ARGS["github_create_repo"]))
    check("prepare() builds ONE Request with no fetch in sight",
          isinstance(r, GH.Request) and len(r.steps) == 1, type(r))
    check("... one POST to the fixed user/repos address",
          r.steps[0].method == "POST" and r.urls()
          == (GH.GITHUB_API + "/user/repos",), r.urls())
    check("... the card names the exact new name", "Fitness-Band" in text, text[:300])
    check("... and whether it is private", "Private: yes" in text, text[:300])
    check("... and the description that will be sent",
          "A band that counts steps." in text, text[:400])
    check("... and says it stays empty and cannot be deleted",
          "EMPTY" in text and "delete" in text, text[-300:])
    check("... under its own action, never a read or an issue",
          r.action == GH.ACTION_CREATE_REPO and r.action in GH.ACTIONS, r.action)
    check("... and a person must say yes every time (NEEDS_A_PERSON)",
          "github_create_repo" in AG.NEEDS_A_PERSON)

    # THE DENIAL: no yes, no socket. The fake would record the call if it ran.
    out = GH.run(r, fetch=fake, approved=False)
    check("without a person's yes nothing is sent at all",
          out.get("ok") is False and fake.calls == [], (out, fake.calls))
    check("... and the answer says nothing was sent",
          "not approved" in out.get("error", ""), out)
    # And with the yes it is still exactly one request.
    _r, out = _run("github_create_repo", fake)
    check("with a person's yes it is exactly one request", len(fake.calls) == 1,
          fake.calls)


def t_create_repo_body_is_exactly_what_the_card_showed():
    r, text = _card("github_create_repo")
    check("the body carries the name, the private flag and the description",
          r.body == {"name": "Fitness-Band", "private": True,
                     "description": "A band that counts steps."}, r.body)
    check("... and nothing else - no team, org, template or branch field",
          set(r.body) == {"name", "private", "description"}, sorted(r.body))
    check("... and there is no organization endpoint anywhere",
          r.urls() == (GH.GITHUB_API + "/user/repos",), r.urls())

    r = GH.plan_create_repo({"name": "One"})
    check("the private flag defaults to a public repository",
          r.body == {"name": "One", "private": False}, r.body)
    r = GH.plan_create_repo({"name": "One", "description": "  "})
    check("an empty description is left out, never sent as blank",
          "description" not in r.body, r.body)

    # A model cannot widen the call: extra arguments are ignored, and there is no
    # list anywhere in the schema or the planner.
    r = GH.plan_create_repo({"name": "One", "private": False, "team_id": 7,
                             "org": "somebody-else", "names": ["a", "b"],
                             "auto_init": True})
    check("extra arguments cannot add a field or a second repository",
          r.body == {"name": "One", "private": False} and len(r.steps) == 1,
          (r.body, r.steps))
    props = AG.TOOLS["github_create_repo"].parameters["properties"]
    check("the tool takes ONE name, not a list", props["name"]["type"] == "string",
          props["name"])
    check("... and no argument can name an organization, a team or a second repo",
          set(props) == {"name", "description", "private"}, sorted(props))

    # GitHub's own name rule, refused with words that say what to type instead -
    # never silently rewritten into a different repository name.
    for bad in ("Fitness Band", "", ".", "..", "a/b", "a?b", "x" * 101):
        try:
            GH.plan_create_repo({"name": bad})
        except GH.GitHubError as exc:
            continue
        check(f"a name GitHub would refuse is refused here too: {bad!r}", False)
        return
    check("a name GitHub would refuse is refused here too", True)
    try:
        GH.plan_create_repo({"name": "Fitness Band"})
    except GH.GitHubError as exc:
        check("... and the refusal names the real fix (a dash, not a space)",
              "Fitness-Band" in str(exc) and "space" in str(exc).lower(), str(exc))
    try:
        GH.plan_create_repo({"name": "One", "private": "maybe"})
    except GH.GitHubError:
        check("a private flag that is not true/false is refused", True)
    else:
        check("a private flag that is not true/false is refused", False)


def t_create_repo_never_prints_the_token():
    fake = Fake(201, json.dumps({
        "full_name": "owner/Fitness-Band",
        "html_url": "https://github.com/owner/Fitness-Band"}))
    r, text = _card("github_create_repo")
    _r, out = _run("github_create_repo", fake)
    shown = "\n".join([text, json.dumps(r.body), str(r.urls()), json.dumps(out)])
    check("the token is in none of the card, body, address or receipt",
          TOKEN not in shown, [s for s in (text, str(r.body), str(out)) if TOKEN in s])
    sent = [c for c in fake.calls
            if c["headers"].get("Authorization") == f"Bearer {TOKEN}"]
    check("CONTROL: it was sent, in the Authorization header",
          len(sent) == len(fake.calls) == 1, (len(sent), len(fake.calls)))

    # A server that echoes the token in its own error message must not get it
    # onto the answer either.
    echo = Fake(422, json.dumps({"message": "bad request for " + TOKEN}))
    _r, out = _run("github_create_repo", echo)
    check("a server that echoes the token back is scrubbed before it is shown",
          TOKEN not in json.dumps(out), json.dumps(out)[:300])


def t_create_repo_201_reports_only_what_github_answered():
    _r, out = _run("github_create_repo", Fake(201, json.dumps({
        "full_name": "owner/Fitness-Band",
        "html_url": "https://github.com/owner/Fitness-Band", "private": True})))
    said = out.get("text", "")
    check("201 says the repository was created", out.get("ok") is True
          and "created" in said, said)
    check("... with the REAL full name GitHub sent",
          "owner/Fitness-Band" in said, said)
    check("... and the REAL address GitHub sent",
          "https://github.com/owner/Fitness-Band" in said, said)
    check("... and never a guessed or made-up address",
          said.count("github.com") == 1, said)

    # 201 but no repository in the answer: say so, never invent a name or a URL.
    _r, out = _run("github_create_repo", Fake(201, "{}"))
    said = out.get("text", "")
    check("a 201 with no repository in it invents no name and no address",
          out.get("ok") is True and "Fitness-Band" not in said
          and "https://github.com/" not in said, said)
    check("... it says GitHub did not send the repository back",
          "did not send" in said, said)


def t_create_repo_failures_are_githubs_own_words_without_the_token():
    cases = (
        (401, {"message": "Bad credentials"}, "Bad credentials"),
        (422, {"message": "Repository creation failed.",
               "errors": [{"resource": "Repository", "field": "name",
                           "code": "custom",
                           "message": "name already exists on this account"}]},
         "name already exists on this account"),
    )
    for status, payload, needle in cases:
        _r, out = _run("github_create_repo", Fake(status, json.dumps(payload)))
        err = out.get("error", "")
        check(f"{status}: nothing is claimed created",
              out.get("ok") is False and "Nothing was created" in err, err)
        check(f"{status}: GitHub's OWN message is quoted", needle in err, err)
        check(f"{status}: the token is not in the failure", TOKEN not in err, err)
        check(f"{status}: no HTTP code reaches the owner's answer",
              not re.search(r"\b401\b|\b422\b", err), err)
    _r, out = _run("github_create_repo", Fake(401, "{}"))
    check("a refusal with no message still says the token needs replacing",
          "connect GitHub" in out.get("error", ""), out.get("error"))
    _r, out = _run("github_create_repo", Fake(500, "oops"))
    check("a server error with no message is a plain sentence",
          "problem on its own side" in out.get("error", ""), out.get("error"))


def t_create_repo_has_no_auto_approve_or_bulk_path():
    for toml_path in TOMLS:
        try:
            import tomllib
        except ImportError:                  # Python < 3.11
            import tomli as tomllib          # type: ignore
        tiers = tomllib.loads(toml_path.read_text(encoding="utf-8"))["autonomy"]["tiers"]
        check(f"{toml_path.name}: github_create_repo ships as ask",
              tiers.get(GH.ACTION_CREATE_REPO) == "ask",
              tiers.get(GH.ACTION_CREATE_REPO))
    check("it is in the never-loosened set, so a loosened tier still asks",
          "github_create_repo" in AG.NEEDS_A_PERSON)
    check("run() refuses a request that was never approved",
          GH.run(GH.plan_create_repo({"name": "One"}), approved=False)
          .get("error") == "not approved; nothing was sent")
    # There is exactly ONE create planner, and no bulk/org sibling.
    creators = [n for n in dir(GH) if n.startswith("plan_")
                and ("create" in n or "repo" in n)]
    check("there is exactly ONE create planner, and it makes one repository",
          creators == ["plan_create_repo"], creators)
    check("the module's never-list names every ban that remains",
          {"force_push", "squash_merge", "rebase_merge", "admin_bypass",
           "auto_merge", "bypass_required_checks", "push_to_main",
           "delete_repository", "close_repository", "delete_branch",
           "close_branch"} <= GH.NEVER, sorted(GH.NEVER))
    check("... and the refusal names the card in front of every write",
          "approval card" in GH.never_words()
          and "every merge, push, edit, review, label change or issue close"
          in GH.never_words(), GH.never_words())
    check("... and no longer claims merge or push are impossible",
          "cannot merge" not in GH.never_words()
          and "cannot push" not in GH.never_words(), GH.never_words())


# --------------------------------------------------------------------------
#   11. github_pr_scan (2026-11-10): the read-only PR cockpit
# --------------------------------------------------------------------------


def t_pr_scan_classifies_each_open_pull_request():
    prs = [
        {"number": 1, "title": "A draft"},        # draft
        {"number": 2, "title": "Conflicts"},      # dirty
        {"number": 3, "title": "Still running"},  # a check running
        {"number": 4, "title": "Red check"},      # a required check failed
        {"number": 5, "title": "Ready"},          # clean + all green
    ]
    shas = {str(p["number"]): (str(p["number"]) * 40) for p in prs}

    def pr_answer(number, **over):
        head = {"sha": shas[str(number)], "ref": f"b{number}",
                "repo": {"full_name": "o/r"}}
        return _pr_doc(number=number, head=head, **over)

    def runs_for(number):
        if number == 3:
            return json.dumps({"check_runs": [
                {"name": "rust", "status": "in_progress", "conclusion": None}]})
        if number == 4:
            return json.dumps({"check_runs": [
                {"name": "rust", "status": "completed", "conclusion": "failure"},
                {"name": "frontend", "status": "completed", "conclusion": "success"}]})
        return _all_green_runs()

    routes = [("/pulls?", (200, json.dumps(prs)))]
    routes.append(("/pulls/1", (200, pr_answer(1, draft=True))))
    routes.append(("/pulls/2", (200, pr_answer(2, mergeable=False,
                                                mergeable_state="dirty"))))
    routes.append(("/pulls/3", (200, pr_answer(3, mergeable=False,
                                                mergeable_state="unstable"))))
    routes.append(("/pulls/4", (200, pr_answer(4, mergeable=False,
                                                mergeable_state="blocked"))))
    routes.append(("/pulls/5", (200, pr_answer(5))))
    for number, sha in shas.items():
        routes.append((f"/commits/{sha}/check-runs", (200, runs_for(int(number)))))
    fake = Routed(routes)
    _r, out = _run("github_pr_scan", fake)
    text = out.get("text", "")
    check("the cockpit answers", out.get("ok") is True, out)
    for number, word in ((1, "draft"), (2, "conflicted"), (3, "running"),
                         (4, "blocked"), (5, "merge-ready")):
        check(f"#{number} is classified {word}", f"#{number} " in text
              and f": {word}" in text, text)
    check("a running check is named", "rust" in text, text)
    check("a failing required check is named", "rust finished as failure" in text,
          text)
    check("the cockpit caps at ten pull requests", GH.MAX_PRS == 10, GH.MAX_PRS)

    check("every cockpit request is a GET", set(fake.methods()) == {"GET"},
          fake.methods())
    check("the cockpit writes nothing - no body at all",
          all(c["body"] is None for c in fake.calls), fake.bodies())
    check("it reads the list, then each pull request, then its checks",
          len(fake.after_target()) == 1 + len(prs) + len(prs),
          len(fake.after_target()))
    check("the token is sent on every read",
          all(c["headers"].get("Authorization") == f"Bearer {TOKEN}"
              for c in fake.calls))
    check("... and is not in the words", TOKEN not in text, text[:200])
    check("the cockpit is decided under github_inspect, the read action",
          _card("github_pr_scan")[0].action == GH.ACTION_INSPECT)


def t_pr_scan_refuses_a_failed_read_plainly():
    _r, out = _run("github_pr_scan", Routed([("/pulls?", (403, "{}"))]))
    check("a refused list read is a plain sentence, not a crash",
          out.get("ok") is False and "no" in out.get("error", "").lower(), out)
    check("... with no HTTP code in it",
          not re.search(r"\b(?:HTTP|40[0-9]|500)\b", out.get("error", "")), out)


# --------------------------------------------------------------------------
#   12. github_merge_pr (2026-11-10): merge commit only, pinned to the sha
# --------------------------------------------------------------------------


def t_the_merge_card_names_the_pinned_commit_and_the_exact_body():
    r, text = _card("github_merge_pr")
    check("the merge card names the pull request and the repository",
          "darknight11ish/Epic-Jarvis" in text and "#1116" in text, text[:300])
    check("... and the pull request's TITLE, on its own line",
          "Title: Fix the tray icon" in text, text[:400])
    check("... and the TARGET BRANCH it is merged into, on its own line",
          "Target branch: main" in text, text[:400])
    check("... and the EXACT 40-hex head commit it is pinned to",
          HEAD_SHA in text, text[:400])
    check("... and the pull request's real address on github.com, so the owner "
          "can see what he is approving",
          "https://github.com/darknight11ish/Epic-Jarvis/pull/1116" in text,
          text[:500])
    check("... and the plain sentence that says where it is merged",
          "It will be merged at this exact commit: " + HEAD_SHA in text,
          text[:500])
    check("... and the one PUT address",
          r.urls() == (GH.GITHUB_API + "/repos/darknight11ish/Epic-Jarvis/"
                       "pulls/1116/merge",), r.urls())
    check("the body is exactly merge_method=merge and the pinned sha",
          r.body == {"merge_method": "merge", "sha": HEAD_SHA}, r.body)
    # The 2026-11-10 ruling: the card speaks plain words, not JSON. The body is
    # still pinned by the check above and by the run test - a person just does not
    # read `{"merge_method": ...}` on an approval card any more.
    check("... and the card shows NO raw JSON request body",
          "Request body" not in text and '{"merge_method"' not in text, text)
    check("... it says instead what GitHub is told, in words",
          "GitHub is told: merge, and only merge, at this exact commit." in text,
          text)
    check("the card says merge commit only and names the impossible halves",
          all(w in text.lower() for w in ("merge commit", "no squash", "no rebase",
                                          "no admin bypass", "no auto-merge")), text)
    check("... and it names all seven required checks that must have passed",
          all(c in text for c in GH.REQUIRED_CHECKS), text)
    check("... and the whole refusal list is one plain sentence",
          all(w in text.lower() for w in ("draft", "closed or already merged",
                                          "moved to a different commit",
                                          "conflicts with its base",
                                          "check still running",
                                          "required checks not passed")), text)
    check("the card says a changed head commit means nothing is merged",
          "moved since you looked" in text.lower()
          or "still exactly at the head commit" in text.lower(), text)
    check("the merge is its own action and in the closed set",
          r.action == GH.ACTION_MERGE and GH.ACTION_MERGE in GH.ACTIONS,
          r.action)
    check("a person must say yes every time (NEEDS_A_PERSON)",
          "github_merge_pr" in AG.NEEDS_A_PERSON)
    check("run() refuses it without a person's yes",
          GH.run(r, approved=False).get("error") == "not approved; nothing was sent")


def t_merge_refuses_everything_but_a_clean_unmoved_green_pull_request():
    r = _card("github_merge_pr")[0]
    cases = [
        ("draft", {"draft": True}, "draft"),
        ("conflicts", {"mergeable": False, "mergeable_state": "dirty"},
         "conflicts"),
        ("blocked", {"mergeable": False, "mergeable_state": "blocked"},
         "blocked"),
        ("unknown", {"mergeable": None, "mergeable_state": "unknown"},
         "not worked out"),
        ("behind", {"mergeable": False, "mergeable_state": "behind"}, "moved ahead"),
        ("unstable", {"mergeable": False, "mergeable_state": "unstable"},
         "failing or still running"),
        ("already merged", {"merged": True}, "already merged"),
        ("closed", {"state": "closed"}, "closed"),
        ("retargeted", {"base": {"ref": "release/1.2"}}, "retargeted"),
    ]
    for name, over, needle in cases:
        fake = Routed([("/pulls/1116", (200, _pr_doc(**over)))])
        out = _run_request(r, fake)
        check(f"{name}: the merge is refused", out.get("ok") is False, out)
        check(f"{name}: ... in plain words ({needle!r})",
              needle.lower() in out.get("error", "").lower(), out.get("error"))
        check(f"{name}: ... and NOTHING was sent - not even the PUT",
              fake.writes() == [], fake.writes())
        check(f"{name}: ... and it says nothing was merged",
              "nothing was merged" in out.get("error", "").lower(),
              out.get("error"))

    # A moved head commit: the pull request is fine, but it is not the commit
    # the card showed. This is the TOCTOU refusal, and it must name the fix.
    moved = _pr_doc(head={"sha": "b" * 40, "ref": "feature/tray-icon",
                          "repo": {"full_name": "darknight11ish/Epic-Jarvis"}})
    fake = Routed([("/pulls/1116", (200, moved))])
    out = _run_request(r, fake)
    check("a moved head commit is refused", out.get("ok") is False, out)
    moved_words = out.get("error", "").lower()
    check("... and says the card's commit is not the pull request's head",
          HEAD_SHA in out.get("error", "") and "b" * 40 in out.get("error", "")
          and "not the one there is to merge" in moved_words, out.get("error"))
    check("... and does not claim the pull request MOVED - it cannot know that "
          "(2026-11-15: the card's own pin can be wrong)",
          "moved since you looked" not in moved_words, out.get("error"))
    check("... and says to look again, or to ask with only repo + number",
          "look again" in moved_words and "only the repository and the pull "
          "request number" in out.get("error", ""), out.get("error"))
    check("... and sends nothing", fake.writes() == [], fake.writes())

    # The same head commit, but RETARGETED to another base branch: the card named
    # "main", so this is a different merge from the one the owner approved.
    retargeted = _pr_doc(base={"ref": "release/1.2"})
    fake = Routed([("/pulls/1116", (200, retargeted))])
    out = _run_request(r, fake)
    check("a pull request retargeted to another base branch is refused",
          out.get("ok") is False, out)
    retarget_words = out.get("error", "").lower()
    check("... and names both branches, and says to look again",
          "retargeted" in retarget_words and "release/1.2" in retarget_words
          and "main" in retarget_words and "look again" in retarget_words,
          out.get("error"))
    check("... and sends nothing", fake.writes() == [], fake.writes())

    # A check still running.
    fake = Routed([
        ("/pulls/1116", (200, _pr_doc())),
        ("/check-runs", (200, _all_green_runs(extra=[
            {"name": "audit", "status": "in_progress", "conclusion": None}])))])
    out = _run_request(r, fake)
    check("a running check blocks the merge",
          out.get("ok") is False and "still running" in out.get("error", ""),
          out)
    check("... and nothing was sent", fake.writes() == [], fake.writes())

    # A required check that finished red.
    runs = _all_green_runs(conclusion="failure")
    fake = Routed([("/pulls/1116", (200, _pr_doc())),
                   ("/check-runs", (200, runs))])
    out = _run_request(r, fake)
    check("a failing required check blocks the merge",
          out.get("ok") is False and "required check" in out.get("error", ""),
          out)
    check("... and it is named", "rust" in out.get("error", ""), out.get("error"))
    check("... and nothing was sent", fake.writes() == [], fake.writes())

    # A required check that never reported at all.
    only_one = json.dumps({"check_runs": [
        {"name": "rust", "status": "completed", "conclusion": "success"}]})
    fake = Routed([("/pulls/1116", (200, _pr_doc())),
                   ("/check-runs", (200, only_one))])
    out = _run_request(r, fake)
    check("a required check that never reported blocks the merge",
          out.get("ok") is False
          and "has not reported" in out.get("error", ""), out.get("error"))
    check("... and nothing was sent", fake.writes() == [], fake.writes())

    # A read that fails is a plain sentence, never a merge.
    for status in (401, 403, 404, 500):
        fake = Routed([("/pulls/1116", (status, "{}"))])
        out = _run_request(r, fake)
        check(f"{status}: a failed re-read refuses the merge",
              out.get("ok") is False and fake.writes() == [], (status, out))
        check(f"{status}: ... with no HTTP code in the words",
              not re.search(r"\b(?:HTTP|40[0-9]|500)\b", out.get("error", "")),
              out.get("error"))

    # PR-G2 (2026-11-30): the CHECK read is its own refusal. The pull request
    # reads fine, but the checks cannot be read - the merge is refused in plain
    # words with no PUT, because "I could not see the checks" is not "green".
    for status in (401, 403, 404, 500):
        fake = Routed([("/pulls/1116", (200, _pr_doc())),
                       ("/check-runs", (status, "{}"))])
        out = _run_request(r, fake)
        check(f"checks read {status}: the merge is refused",
              out.get("ok") is False, (status, out))
        check(f"checks read {status}: ... in plain words, no HTTP code",
              bool(out.get("error"))
              and not re.search(r"\b(?:HTTP|40[0-9]|500)\b", out.get("error", "")),
              out.get("error"))
        check(f"checks read {status}: ... and NOTHING was sent",
              fake.writes() == [], fake.writes())


def t_merge_sends_exactly_the_pinned_body_once():
    # The merge route comes FIRST: its address contains "/pulls/1116", so a
    # later route would answer the PUT with the pull request itself.
    fake = Routed([
        ("/pulls/1116/merge", (200, json.dumps(
            {"merged": True, "sha": MERGED_SHA, "message": "Pull Request merged"}))),
        ("/pulls/1116", (200, _pr_doc())),
        ("/check-runs", (200, _all_green_runs())),
    ])
    _r, out = _run("github_merge_pr", fake)
    check("the merge succeeds when everything is clean", out.get("ok") is True, out)
    check("... and reports the real merge commit GitHub sent",
          MERGED_SHA in out.get("text", ""), out.get("text"))
    puts = [c for c in fake.calls if c["method"] == "PUT"]
    check("exactly ONE PUT is sent", len(puts) == 1, fake.methods())
    check("... to the pull request's own merge address",
          puts[0]["url"] == GH.GITHUB_API + "/repos/darknight11ish/Epic-Jarvis/"
          "pulls/1116/merge", puts[0]["url"])
    check("... with EXACTLY the pinned body, no field added",
          _json_object(puts[0]["body"]) == {"merge_method": "merge",
                                            "sha": HEAD_SHA},
          _json_object(puts[0]["body"]))
    check("... as JSON, with the content type",
          puts[0]["headers"].get("Content-Type") == "application/json",
          puts[0]["headers"])
    check("... carrying the token, and nothing else of the owner's",
          puts[0]["headers"].get("Authorization") == f"Bearer {TOKEN}")
    check("the merge re-read the pull request first and read its checks",
          [c["method"] for c in fake.after_target()] == ["GET", "GET", "PUT"],
          fake.methods())


def t_a_scratch_read_without_repo_or_number_uses_the_folders_own_note():
    """2026-12-17: the coding model sent stage=read with worktree+path only; the
    local read refused with "no repository was named" and the model looped.
    The scratch folder's prepared note already names repo and pull request, and
    a read sends nothing - so the read fills them from that note."""
    import tempfile
    from pathlib import Path
    old = os.environ.get(GH.SCRATCH_ENV)
    with tempfile.TemporaryDirectory(prefix="jarvis-read-copy-") as root:
        wt = Path(root) / GH.scratch_folder_name(GH.OWN_REPO, "2041")
        (wt / ".git").mkdir(parents=True)
        (wt / ".git" / GH.MARKER_NAME).write_text(json.dumps({
            "repo": GH.OWN_REPO, "number": "2041", "head_ref": "feature/x",
            "head_sha": "a" * 40}), encoding="utf-8")
        (wt / "notes.txt").write_text("hello from the copy\n", encoding="utf-8")
        os.environ[GH.SCRATCH_ENV] = root
        try:
            out = GH.read_copy_file({"worktree": str(wt), "path": "notes.txt"})
        finally:
            if old is None:
                os.environ.pop(GH.SCRATCH_ENV, None)
            else:
                os.environ[GH.SCRATCH_ENV] = old
        check("a scratch read that omits repo and number still answers",
              "hello from the copy" in out and "#2041" in out, out[:300])


def t_an_unstable_pull_request_merges_when_all_required_checks_pass():
    """2026-12-17: #2182 had every one of the seven required checks green and
    only the informational `audit` job red. GitHub called it mergeable but
    `unstable`, and Atlas's merge gate refused every state except "clean".
    The required checks decide; an optional red check does not block the merge."""
    fake = Routed([
        ("/pulls/1116/merge", (200, json.dumps(
            {"merged": True, "sha": MERGED_SHA, "message": "Pull Request merged"}))),
        ("/pulls/1116", (200, _pr_doc(mergeable_state="unstable"))),
        ("/check-runs", (200, _all_green_runs(extra=[
            {"name": "audit", "status": "completed", "conclusion": "failure"}]))),
    ])
    _r, out = _run("github_merge_pr", fake)
    check("all seven required checks green with a red optional audit can merge",
          out.get("ok") is True, out)
    check("... with exactly one PUT to the merge address",
          len([c for c in fake.calls if c["method"] == "PUT"]) == 1,
          fake.methods())

    runs = _all_green_runs(conclusion="failure")
    fake2 = Routed([
        ("/pulls/1116", (200, _pr_doc(mergeable_state="unstable"))),
        ("/check-runs", (200, runs)),
    ])
    _r2, out2 = _run("github_merge_pr", fake2)
    check("... but a failed required check still blocks an unstable merge",
          out2.get("ok") is False and "required check" in out2.get("error", ""),
          out2)
    check("... and sends nothing", fake2.writes() == [], fake2.writes())


def t_an_approved_merge_card_names_the_real_head_not_a_bad_echo():
    """2026-11-15, measured on the owner's own PC: an APPROVED card merged NOTHING.

    The night in order: the model echoed a head commit for PR #1261 that was not
    that pull request's head; `plan_merge_pr` pinned it unverified; the owner
    approved the card; `_run_merge` compared the live head and refused -
    correctly - and the only account of why the owner got was the model's own
    invention ("the system is preventing the same tool call twice"). The audit
    log's `agent.chain` for the turn is one approved `github_merge_pr` step with
    `ran: true, ok: false` and four retries that never reached a card.

    So this pins the two halves that stop it happening again:
      * with no usable pin from the model, the planner READS the pull request
        once, the card names its real head, and the approved run merges;
      * a pin that IS supplied but is not the head is refused BEFORE the card,
        in plain words, instead of becoming an approval that cannot merge.
    """
    repo = "darknight11ish/Epic-Jarvis"
    plan_fetch = Routed([("/pulls/1261", (200, _pr_doc(number=1261)))])
    with _Token():
        r = GH.plan_merge_pr({"repo": repo, "number": "1261"}, fetch=plan_fetch)
    text = GH.describe(r)
    check("a merge with no pin reads the pull request ITSELF, exactly once",
          [c["method"] for c in plan_fetch.calls] == ["GET"]
          and plan_fetch.calls[0]["url"] ==
          GH.GITHUB_API + "/repos/darknight11ish/Epic-Jarvis/pulls/1261",
          plan_fetch.calls)
    check("... and planning sent nothing", plan_fetch.writes() == [],
          plan_fetch.methods())
    check("... and the request is pinned to the pull request's REAL head",
          r.expected_sha == HEAD_SHA
          and r.body == {"merge_method": "merge", "sha": HEAD_SHA}, r.body)
    check("... and the card names that commit, its title and its base branch",
          HEAD_SHA in text and "Title: Fix the tray icon" in text
          and "Target branch: main" in text, text[:600])
    check("... and says the values came from Atlas reading it just now",
          "just read this pull request itself" in text, text[:600])

    # The approved run then really merges, at exactly the commit the card named.
    run_fetch = Routed([
        ("/pulls/1261/merge", (200, json.dumps(
            {"merged": True, "sha": MERGED_SHA, "message": "Pull Request merged"}))),
        ("/pulls/1261", (200, _pr_doc(number=1261))),
        ("/check-runs", (200, _all_green_runs())),
    ])
    with _Token():
        out = GH.run(r, fetch=run_fetch, approved=True)
    puts = [c for c in run_fetch.calls if c["method"] == "PUT"]
    check("the approved card merges at the commit it showed", out.get("ok") is True,
          out)
    check("... exactly ONE PUT, with exactly the pinned body",
          len(puts) == 1
          and _json_object(puts[0]["body"]) == {"merge_method": "merge",
                                                "sha": HEAD_SHA},
          [c["method"] for c in run_fetch.calls])

    # A pin the MODEL supplied that is not the head: refused before any card.
    stale = "b" * 40
    echo_fetch = Routed([("/pulls/1261", (200, _pr_doc(number=1261)))])
    try:
        with _Token():
            GH.plan_merge_pr({"repo": repo, "number": "1261",
                              "head_sha": stale}, fetch=echo_fetch)
    except GH.GitHubError as exc:
        said = str(exc)
        check("a pin that is not the pull request's head is refused BEFORE a card",
              HEAD_SHA in said and stale in said and "asked nobody" in said, said)
    else:
        check("a pin that is not the pull request's head is refused BEFORE a card",
              False, "it was planned, so a dead card could be raised")
    check("... and the refusal is one read, with nothing written",
          [c["method"] for c in echo_fetch.calls] == ["GET"], echo_fetch.methods())

    # The interface itself: the three echoed values may now be left out.
    params = AG.TOOLS["github_merge_pr"].parameters
    check("the tool lets the model leave the three echoed values out",
          params.get("required") == ["repo", "number"], params.get("required"))
    check("... and each of the three says so in its own words",
          all("may be left out" in params["properties"][k]["description"]
              for k in ("head_sha", "title", "base_ref")),
          {k: params["properties"][k]["description"]
           for k in ("head_sha", "title", "base_ref")})
    check("... and its description says what happens then",
          "just the repository and the number" in
          AG.TOOLS["github_merge_pr"].description,
          AG.TOOLS["github_merge_pr"].description[:400])
    _args, problem = AG.check_call(
        "github_merge_pr", json.dumps({"repo": repo, "number": "1261"}),
        ["github_merge_pr"], AG.TOOLS)
    check("the agent's own schema check accepts the no-pin call", problem is None,
          problem)


class _OneCallOut:
    """Just enough of `jarvis_agent._Out` for one tool call."""

    gone = False

    def __init__(self):
        self.statuses = []

    def set_status(self, status):
        self.statuses.append(status)

    def card_answered(self, verdict):     # the real one tells the app's stream
        pass

    def send(self, _chunk):
        pass


class _PersonYes:
    """The gate verdict a person's Approve gives (gate-outcome.patch)."""

    allowed = True
    tier = "ask"
    outcome = "approved"
    reason = "approved"
    action = "github_merge_pr"
    request_id = "07b919e83013"


class _PersonNo(_PersonYes):
    allowed = False
    outcome = "denied"
    reason = "denied by the owner"


def t_an_approved_github_write_that_fails_is_said_to_the_owner_in_codes_words():
    """The owner hears the module's reason, not only the model's paraphrase.

    Measured 2026-11-15: the card was approved, the run refused, and the answer
    the owner read described a duplicate-call rule that does not exist. This
    drives the REAL `_one_call` - its gate replaced by a person's yes and
    `jarvis_github.run` stubbed at its seam - and checks the one line code adds
    to the answer itself.
    """
    lines = []
    real_run = GH.run
    try:
        GH.run = lambda plan, approved=False, **kw: {
            "ok": False,
            "error": "The card named commit aaa, but that pull request's head "
                     "commit is bbb, so the commit you approved is not the one "
                     "there is to merge. Nothing was merged."}
        convo, steps = [], []
        with _Token():
            AG._one_call(
                {"id": "call-1",
                 "function": {"name": "github_merge_pr",
                              "arguments": json.dumps(ARGS["github_merge_pr"])}},
                ["github_merge_pr"], convo, steps,
                lambda action, detail, prompt: _PersonYes(),
                None, _OneCallOut(), lambda *a, **k: None,
                watch=AG._TurnWatch(), tell_owner=lines.append)
        check("the approved merge ran and failed", steps
              and steps[-1].get("ran") is True and steps[-1].get("ok") is False,
              steps)
        check("code says the failure to the OWNER, in its own line",
              len(lines) == 1 and lines[0].startswith(
                  "The merge you approved did not go through."), lines)
        check("... carrying the module's own reason, word for word",
              "that pull request's head commit is bbb" in (lines[0] if lines else ""),
              lines)
        check("... and saying nothing else was tried",
              "Nothing else was tried." in (lines[0] if lines else ""), lines)

        # A merge that WORKED says nothing extra, and a DENIED card never ran.
        lines = []
        GH.run = lambda plan, approved=False, **kw: {"ok": True,
                                                     "text": "merged"}
        with _Token():
            AG._one_call(
                {"id": "call-2",
                 "function": {"name": "github_merge_pr",
                              "arguments": json.dumps(ARGS["github_merge_pr"])}},
                ["github_merge_pr"], [], [],
                lambda action, detail, prompt: _PersonYes(),
                None, _OneCallOut(), lambda *a, **k: None,
                watch=AG._TurnWatch(), tell_owner=lines.append)
        check("a merge that went through adds no failure line", lines == [], lines)

        lines = []
        GH.run = lambda plan, approved=False, **kw: {
            "ok": False, "error": "should not run"}
        with _Token():
            AG._one_call(
                {"id": "call-3",
                 "function": {"name": "github_merge_pr",
                              "arguments": json.dumps(ARGS["github_merge_pr"])}},
                ["github_merge_pr"], [], [],
                lambda action, detail, prompt: _PersonNo(),
                None, _OneCallOut(), lambda *a, **k: None,
                watch=AG._TurnWatch(), tell_owner=lines.append)
        check("a denied card runs nothing and says nothing", lines == [], lines)
    finally:
        GH.run = real_run


def t_a_merge_answered_without_a_result_is_not_claimed_as_done():
    fake = Routed([
        ("/pulls/1116/merge", (200, "{}")),
        ("/pulls/1116", (200, _pr_doc())),
        ("/check-runs", (200, _all_green_runs())),
    ])
    _r, out = _run("github_merge_pr", fake)
    check("a merge answer with no merged field is not claimed as a merge",
          out.get("ok") is False and "check github.com" in out.get("error", ""),
          out)
    fake = Routed([
        ("/pulls/1116/merge", (405, json.dumps(
            {"message": "Pull Request is not mergeable"}))),
        ("/pulls/1116", (200, _pr_doc())),
        ("/check-runs", (200, _all_green_runs())),
    ])
    _r, out = _run("github_merge_pr", fake)
    check("a refused merge is a plain sentence saying nothing was merged",
          out.get("ok") is False
          and "nothing was merged" in out.get("error", "").lower(),
          out)
    check("... with no HTTP code in it",
          not re.search(r"\b(?:HTTP|405|40[0-9])\b", out.get("error", "")),
          out.get("error"))


def t_a_refused_merge_is_refused_in_the_words_its_cause_deserves():
    """The owner's ruling Q1 item 3 / Q6: the 409, the 405 and the merge queue.

    Each is driven through the real run(), with the pull request and its checks
    clean, so the ONLY reason for the refusal is the PUT's answer - which is what
    makes the words the point of the test.
    """
    clean = [("/pulls/1116", (200, _pr_doc())),
             ("/check-runs", (200, _all_green_runs()))]

    def refused(answer):
        fake = Routed([("/pulls/1116/merge", answer)] + clean)
        _r, out = _run("github_merge_pr", fake)
        check("... it is a refusal", out.get("ok") is False, out)
        check("... with no HTTP code in the words",
              not re.search(r"\b(?:HTTP|40[0-9]|409|405)\b",
                            out.get("error", "")), out.get("error"))
        check("... and it says nothing was merged",
              "nothing was merged" in out.get("error", "").lower(),
              out.get("error"))
        return out.get("error", "")

    # 409: the head moved or the pull request now conflicts - look again first.
    err = refused((409, json.dumps({"message": "Head branch was modified"})))
    check("a 409 says the head commit moved or it conflicts",
          "head commit moved or it has a merge conflict" in err, err)
    check("... and points back at the cockpit before asking again",
          "github_pr_scan" in err and "look at it again" in err.lower(), err)

    # 405: not mergeable right now - checks, review gate or the merge queue.
    err = refused((405, json.dumps({"message": "Pull Request is not mergeable"})))
    check("a 405 says it is not mergeable right now",
          "not mergeable right now" in err, err)
    check("... and names the three things that can hold it",
          all(w in err for w in ("required checks", "review gate",
                                 "merge queue")), err)

    # The merge queue itself, which Q6 says Atlas must refuse rather than join.
    # GitHub has answered both 405 and 409 for this, so the words are chosen from
    # its own message and not from the status alone.
    for status in (405, 409):
        err = refused((status, json.dumps(
            {"message": "This branch has a merge queue and cannot be merged "
                        "directly"})))
        check(f"{status}: a merge-queue branch gets the one honest sentence",
              "requires GitHub's merge queue" in err
              and "Atlas does not queue merges" in err, err)
        check(f"{status}: ... which says what to do instead",
              "Queue the merge on GitHub" in err, err)
        check(f"{status}: ... and that Atlas never claims it merged anything",
              "nothing was merged" in err.lower(), err)

    # Anything else keeps the ordinary plain-words failure.
    err = refused((422, json.dumps({"message": "Validation Failed"})))
    check("another status keeps the ordinary plain-words failure",
          "not valid to github" in err.lower() and "nothing was merged" in err.lower(),
          err)


# --------------------------------------------------------------------------
#   13. github_fix_and_push, stage prepare (2026-11-10)
# --------------------------------------------------------------------------


class _Scratch:
    """A scratch root for one block, pointed at by the module's own env name."""

    def __enter__(self):
        self.root = Path(tempfile.mkdtemp(prefix="jarvis-pr-scratch-"))
        self._was = os.environ.get(GH.SCRATCH_ENV)
        os.environ[GH.SCRATCH_ENV] = str(self.root)
        return self

    def __exit__(self, *_exc):
        if self._was is None:
            os.environ.pop(GH.SCRATCH_ENV, None)
        else:
            os.environ[GH.SCRATCH_ENV] = self._was
        shutil.rmtree(self.root, ignore_errors=True)
        return False


def _prepared_folder(root: Path, *, repo="darknight11ish/Epic-Jarvis",
                     number="1116", head_ref="feature/tray-icon",
                     head_sha=HEAD_SHA, checks=None, title="",
                     base_ref="") -> Path:
    """A folder the prepare stage could have made: the marker in its `.git`.

    It carries a PASSING check record too, because since 2026-11-29 the push
    stage refuses a copy whose checks were never run; a fixture that plans a
    push is a copy whose checks passed.
    """
    owner, name = repo.split("/", 1)
    folder = Path(root) / f"{owner}__{name}__pr{number}"
    (folder / ".git").mkdir(parents=True, exist_ok=True)
    doc = {"repo": repo, "number": number, "head_ref": head_ref,
           "head_sha": head_sha, "failing_checks": checks or [],
           "checks": {"head": head_sha, "base": head_sha, "ran_at": 0.0,
                      "verdict": "pass",
                      "checks": [{"name": "git diff --check", "status": "pass",
                                  "seconds": 0.1, "why": ""}]}}
    if title:
        doc["title"] = title
    if base_ref:
        doc["base_ref"] = base_ref
    (folder / ".git" / GH.MARKER_NAME).write_text(json.dumps(doc),
                                                  encoding="utf-8")
    return folder


def _record_passing_checks(folder, head=None):
    """Record a passing check table in a folder the MODULE prepared.

    The `prepare` run writes the marker; before a push card can exist, the check
    stage would write this into it, so a test that plans a push writes the same
    record here.
    """
    marker = Path(folder) / ".git" / GH.MARKER_NAME
    doc = json.loads(marker.read_text(encoding="utf-8"))
    head = head or doc.get("head_sha") or HEAD_SHA
    doc["checks"] = {"head": head, "base": doc.get("head_sha") or head,
                     "ran_at": 0.0, "verdict": "pass",
                     "checks": [{"name": "git diff --check", "status": "pass",
                                 "seconds": 0.1, "why": ""}]}
    marker.write_text(json.dumps(doc), encoding="utf-8")
    return head


def _push_git(*, branch="feature/tray-icon", status="", files="src/tray.rs\nREADME.md\n",
              commits="abc1234 fix the tray icon\n", push=(0, "", "")):
    return FakeGit([
        ("status --porcelain", (0, status, "")),
        ("branch --show-current", (0, branch + "\n", "")),
        ("log --oneline", (0, commits, "")),
        ("diff --name-only", (0, files, "")),
        ("push origin", push),
    ])


def t_fix_prepare_copies_the_pr_into_its_own_scratch_folder():
    routes = [
        ("/pulls/1116", (200, _pr_doc())),
        # The annotations route must be matched BEFORE the plain check-runs one,
        # because its address contains that string too.
        ("/check-runs/55/annotations", (200, json.dumps([
            {"path": "src/tray.rs", "start_line": 12,
             "message": "unused import"}]))),
        ("/check-runs", (200, json.dumps({"check_runs": [
            {"id": 55, "name": "rust", "status": "completed",
             "conclusion": "failure",
             "details_url": "https://github.com/o/r/actions/runs/9/job/77"},
            {"id": 56, "name": "frontend", "status": "completed",
             "conclusion": "success"},
            {"id": 57, "name": "audit", "status": "in_progress",
             "conclusion": None}]}))),
    ]
    git = FakeGit()
    log = FakeLog(text="error[E0308]: mismatched types\n  --> src/tray.rs:3:5\n")
    with _Scratch() as box:
        r = GH.plan_fix_and_push(dict(ARGS["github_fix_and_push"]))
        out = _run_request(r, Routed(routes), git=git, log=log)
        text = out.get("text", "")
        check("prepare succeeds", out.get("ok") is True, out)
        target = box.root / "darknight11ish__Epic-Jarvis__pr1116"
        check("the scratch folder is inside the configured root, named "
              "<owner>__<name>__pr<number>",
              target.is_dir() and str(target) in text, (str(target), text[:300]))
        clone = [c for c in git.calls if "clone" in c["args"]]
        check("it CLONES the pull request's repository into that folder",
              len(clone) == 1 and "https://github.com/darknight11ish/"
              "Epic-Jarvis.git" in clone[0]["args"]
              and str(target) in clone[0]["args"], clone)
        check("the token rides in git's own environment config - in the BASIC "
              "form git's endpoint accepts - never the argv",
              clone[0]["env"].get("GIT_CONFIG_COUNT") == "1"
              and clone[0]["env"].get("GIT_CONFIG_KEY_0") == "http.extraheader"
              and _auth_header_is_basic(
                  clone[0]["env"].get("GIT_CONFIG_VALUE_0"), TOKEN),
              clone[0]["env"])
        check("... and no argument on the clone command line says -c or carries "
              "the token",
              "-c" not in clone[0]["args"]
              and not any(TOKEN in a for a in clone[0]["args"]), clone[0]["args"])
        check("... and the token is in no word of the answer", TOKEN not in text)
        check("... and in NO argument of ANY git call this stage made - the "
              "command line is the thing an outsider can read",
              not any(TOKEN in " ".join(c["args"]) for c in git.calls),
              git.commands())
        check("it fetches the pull request's head into a local branch, then "
              "checks it out",
              any(f"pull/1116/head:refs/heads/fix-pr-1116" in " ".join(c["args"])
                  for c in git.calls)
              and any("checkout fix-pr-1116" in " ".join(c["args"])
                      for c in git.calls), git.commands())
        check("the checked-out branch is named the pull request's own branch",
              any("branch -m fix-pr-1116 feature/tray-icon" in " ".join(c["args"])
                  for c in git.calls), git.commands())
        marker = json.loads((target / ".git" / GH.MARKER_NAME).read_text(
            encoding="utf-8"))
        check("the folder records which pull request it is, with no token",
              marker.get("repo") == "darknight11ish/Epic-Jarvis"
              and marker.get("number") == "1116"
              and marker.get("head_ref") == "feature/tray-icon"
              and marker.get("head_sha") == HEAD_SHA
              and TOKEN not in json.dumps(marker), marker)
        check("the answer names the pull request, title, head commit and folder",
              all(w in text for w in ("#1116", "Fix the tray icon", HEAD_SHA,
                                      str(target))), text[:500])
        check("it shows the failing check with GitHub's annotation",
              "rust: failure" in text and "src/tray.rs:12: unused import" in text,
              text)
        check("... and the end of the job log, read without following the "
              "redirect",
              "mismatched types" in text, text)
        check("a check still running is named unfinished, never called a failure",
              "audit (in_progress)" in text and "have not finished yet" in text
              and "audit: failure" not in text
              and "There are no failing checks" not in text, text)
        check("it says nothing was pushed and what to do next",
              "Nothing has been pushed." in text and 'stage="push"' in text, text)
        check("the annotation and log evidence are bounded",
              len(text) < 6_000, len(text))


def t_fix_prepare_refuses_a_fork_and_a_protected_branch():
    fork = _pr_doc(head={"sha": HEAD_SHA, "ref": "feature/x",
                         "repo": {"full_name": "someone-else/Epic-Jarvis"}})
    git = FakeGit()
    with _Scratch():
        r = GH.plan_fix_and_push(dict(ARGS["github_fix_and_push"]))
        out = _run_request(r, Routed([("/pulls/1116", (200, fork))]), git=git)
        check("a pull request from a fork is refused, and nothing is cloned",
              out.get("ok") is False and "fork" in out.get("error", "")
              and git.calls == [], (out, git.commands()))
    main = _pr_doc(head={"sha": HEAD_SHA, "ref": "main",
                         "repo": {"full_name": "darknight11ish/Epic-Jarvis"}})
    git = FakeGit()
    with _Scratch():
        r = GH.plan_fix_and_push(dict(ARGS["github_fix_and_push"]))
        out = _run_request(r, Routed([("/pulls/1116", (200, main))]), git=git)
        check("a pull request from a protected branch is refused, nothing cloned",
              out.get("ok") is False and "protected branch" in out.get("error", "")
              and git.calls == [], (out, git.commands()))


def t_a_failed_prepare_removes_its_folder_and_the_next_prepare_works():
    """A failed copy must not leave a folder that blocks every later prepare.

    The failure the owner hit: the clone failed, and the folder it had just made
    stayed behind with no `.git` - so the old `.git`-only refusal did not fire,
    and the next prepare ran `git clone` into a non-empty folder. That is a git
    error that names neither the folder nor the earlier failure, and it never
    clears itself.
    """
    routes = [("/pulls/1116", (200, _pr_doc())),
              ("/check-runs", (200, json.dumps({"check_runs": []})))]
    with _Scratch() as box:
        target = box.root / "darknight11ish__Epic-Jarvis__pr1116"
        r = GH.plan_fix_and_push(dict(ARGS["github_fix_and_push"]))
        broken = FakeGit([("clone", (128, "",
                                     "fatal: could not read from remote"))])
        out = _run_request(r, Routed(routes), git=broken)
        check("a failed clone refuses the prepare", out.get("ok") is False, out)
        check("... and the half-made scratch folder is GONE", not target.exists(),
              str(target))
        # The SAME request, with a git that works: the failure is not sticky.
        again = _run_request(r, Routed(routes), git=FakeGit())
        check("preparing again on the same request works", again.get("ok") is True,
              again)
        check("... and that prepare made the folder and its note",
              target.is_dir() and (target / ".git" / GH.MARKER_NAME).is_file(),
              str(target))


def t_a_pre_existing_scratch_folder_is_refused_and_never_deleted():
    """Any content at the target is refused, and it is not this call's to delete.

    The old guard only looked for `.git`, so the folder a failed clone leaves
    (content, no `.git`) passed the guard and the clone ran into it. A folder
    that holds last time's work must survive the refusal untouched.
    """
    routes = [("/pulls/1116", (200, _pr_doc())),
              ("/check-runs", (200, json.dumps({"check_runs": []})))]
    with _Scratch() as box:
        target = box.root / "darknight11ish__Epic-Jarvis__pr1116"
        target.mkdir(parents=True)
        kept = target / "README.md"
        kept.write_text("the owner's own work from last time", encoding="utf-8")
        r = GH.plan_fix_and_push(dict(ARGS["github_fix_and_push"]))
        git = FakeGit()
        out = _run_request(r, Routed(routes), git=git)
        check("a folder with content but no .git is refused", out.get("ok") is False,
              out)
        check("... and says the folder already exists", "already exists" in
              out.get("error", "").lower(), out.get("error"))
        check("... and nothing was cloned into it", git.commands() == [],
              git.commands())
        check("... and the folder and its file are still there",
              target.is_dir() and kept.is_file()
              and kept.read_text(encoding="utf-8")
              == "the owner's own work from last time", str(target))


def t_the_fix_cards_say_where_the_token_really_goes():
    """Every card that spends the key names BOTH hosts it really reaches.

    The old fix card said "api.github.com and nowhere else", but prepare clones
    and fetches over github.com and the push goes to github.com. The write card
    is the one card that spends no token at all, and it must keep saying so.
    """
    for tool in ("github_fix_and_push", "github_open_pr"):
        r, _text = _card(tool)
        text = GH.describe(r)
        check(f"{tool}'s card names api.github.com for the reads",
              "api.github.com" in text, text[-400:])
        check(f"{tool}'s card names github.com for the git step",
              "to github.com" in text, text[-400:])
        check(f"{tool}'s card never claims api.github.com alone",
              "api.github.com and nowhere else" not in text, text[-400:])
    with _Scratch() as box:
        folder = _prepared_folder(box.root)
        push = GH.plan_fix_and_push(
            {"repo": "darknight11ish/Epic-Jarvis", "number": "1116",
             "stage": "push", "worktree": str(folder)}, git=_push_git())
        text = GH.describe(push)
        check("the push card names api.github.com for the re-read",
              "api.github.com" in text, text[-400:])
        check("... and github.com for the git push", "to github.com" in text,
              text[-400:])
        check("... and never claims api.github.com alone",
              "api.github.com and nowhere else" not in text, text[-400:])
    with _Scratch() as box:
        folder = _prepared_folder(box.root)
        write = GH.plan_fix_and_push(
            {"repo": "darknight11ish/Epic-Jarvis", "number": "1116",
             "stage": "write", "worktree": str(folder),
             "path": "backend/new.py", "content": "x = 1\n",
             "message": "Add the missing module"}, git=FakeGit())
        text = GH.describe(write)
        check("the local write card says it uses no GitHub token",
              "uses no GitHub token" in text and "api.github.com" not in text,
              text[-400:])


def t_prepare_git_timeout_is_measured_and_a_failed_copy_is_cleaned_up():
    """The clone needs the room, and a failed copy is retried then named."""
    check("the git timeout is at least twice the 297 s clone measured here",
          GH.GIT_TIMEOUT >= 600, GH.GIT_TIMEOUT)
    routes = [("/pulls/1116", (200, _pr_doc())),
              ("/check-runs", (200, json.dumps({"check_runs": []})))]
    with _Scratch() as box:
        target = box.root / "darknight11ish__Epic-Jarvis__pr1116"
        r = GH.plan_fix_and_push(dict(ARGS["github_fix_and_push"]))
        real = shutil.rmtree
        calls = []

        def flaky(path, ignore_errors=False):
            calls.append(path)
            if len(calls) < 3:
                return
            real(path, ignore_errors=ignore_errors)

        GH.shutil.rmtree = flaky
        try:
            out = _run_request(r, Routed(routes), git=FakeGit(
                [("clone", (128, "", "fatal: network down"))]))
        finally:
            GH.shutil.rmtree = real
        check("a failed clone is refused", out.get("ok") is False, out)
        check("... and the half-made folder is removed after retries",
              not target.exists(), str(target))
        check("... and the answer does not claim it could not remove it",
              "could not remove" not in out.get("error", ""), out)

        if target.exists():
            real(str(target), ignore_errors=True)

        def never(_path, **_kwargs):
            pass

        GH.shutil.rmtree = never
        try:
            out2 = _run_request(r, Routed(routes), git=FakeGit(
                [("clone", (128, "", "fatal: network down"))]))
        finally:
            GH.shutil.rmtree = real
        said = out2.get("error", "")
        check("when removal really fails, the answer names the folder and asks "
              "the owner to delete it",
              str(target) in said and "delete that folder yourself" in said, said)


def t_prepare_names_pending_checks_and_never_calls_them_passing():
    """Pending is not a pass: prepare names the unfinished checks and waits."""
    routes = [
        ("/pulls/1116", (200, _pr_doc())),
        ("/check-runs", (200, json.dumps({"check_runs": [
            {"id": 55, "name": "rust", "status": "completed",
             "conclusion": "success"},
            {"id": 57, "name": "audit", "status": "in_progress",
             "conclusion": None}]}))),
    ]
    with _Scratch() as box:
        target = box.root / "darknight11ish__Epic-Jarvis__pr1116"
        r = GH.plan_fix_and_push(dict(ARGS["github_fix_and_push"]))
        out = _run_request(r, Routed(routes), git=FakeGit())
        text = out.get("text", "")
        check("prepare succeeds", out.get("ok") is True, out)
        check("the unfinished check is named with GitHub's status",
              "audit (in_progress)" in text and "have not finished yet" in text,
              text)
        check("... and is never called a failure", "audit: failure" not in text,
              text)
        check("... and the answer never says there are no failing checks",
              "There are no failing checks" not in text, text)
        marker = json.loads((target / ".git" / GH.MARKER_NAME).read_text(
            encoding="utf-8"))
        check("the marker keeps unfinished checks separate from failures",
              marker.get("failing_checks") == []
              and marker.get("pending_checks")
              == [{"name": "audit", "status": "in_progress"}], marker)
        _record_passing_checks(target)
        push = GH.plan_fix_and_push(
            {"repo": "darknight11ish/Epic-Jarvis", "number": "1116",
             "stage": "push", "worktree": str(target)}, git=_push_git())
        ptext = GH.describe(push)
        check("the push card repeats the unfinished check",
              "audit (in_progress)" in ptext and "still running" in ptext, ptext)


def t_prepare_refuses_a_merged_pull_request_before_the_clone():
    merged = _pr_doc(state="closed", merged=True,
                     merged_at="2026-11-15T08:01:33Z")
    git = FakeGit()
    with _Scratch() as box:
        target = box.root / "darknight11ish__Epic-Jarvis__pr1116"
        r = GH.plan_fix_and_push(dict(ARGS["github_fix_and_push"]))
        out = _run_request(r, Routed([("/pulls/1116", (200, merged))]), git=git)
        said = out.get("error", "")
        check("a merged pull request is refused", out.get("ok") is False, out)
        check("... by number and state", "#1116" in said
              and "already merged" in said, said)
        check("... before any git command", git.commands() == [], git.commands())
        check("... and no scratch folder was made", not target.exists(),
              str(target))


def t_the_push_plan_refuses_a_branch_that_is_not_a_valid_ref():
    with _Scratch() as box:
        folder = _prepared_folder(box.root, head_ref="a..b")
        try:
            GH.plan_fix_and_push(
                {"repo": "darknight11ish/Epic-Jarvis", "number": "1116",
                 "stage": "push", "worktree": str(folder)},
                git=_push_git(branch="a..b"))
            check("a branch containing '..' is refused before a card", False,
                  "it was NOT refused")
        except GH.GitHubError as exc:
            said = str(exc)
            check("a branch containing '..' is refused before a card",
                  "branch name" in said.lower() and "a..b" in said, said)


def t_write_and_push_cards_carry_title_base_command_and_abandon():
    """Both cards carry the facts the owner needs to judge the change."""
    with _Scratch() as box:
        folder = _prepared_folder(box.root, title="Fix the tray icon",
                                  base_ref="main")
        write = GH.plan_fix_and_push(
            {"repo": "darknight11ish/Epic-Jarvis", "number": "1116",
             "stage": "write", "worktree": str(folder),
             "path": "backend/new.py", "content": "x = 1\n",
             "message": "Add the missing module"}, git=FakeGit())
        text = GH.describe(write)
        for label, needle in (
                ("the title", "Title: Fix the tray icon"),
                ("the base branch", "Base branch: main"),
                ("the push command",
                 "git push origin HEAD:refs/heads/feature/tray-icon"),
                ("plain words for the ref",
                 "HEAD means the commit in this folder"),
                ("how to abandon it", "To abandon this fix"),
                ("a reset command", "reset --hard " + HEAD_SHA)):
            check(f"the write card carries {label}", needle in text, text[-600:])
        push = GH.plan_fix_and_push(
            {"repo": "darknight11ish/Epic-Jarvis", "number": "1116",
             "stage": "push", "worktree": str(folder)}, git=_push_git())
        ptext = GH.describe(push)
        for label, needle in (
                ("the title", "Title: Fix the tray icon"),
                ("the base branch", "Base branch: main"),
                ("the push command",
                 "git push origin HEAD:refs/heads/feature/tray-icon"),
                ("plain words for the ref",
                 "HEAD means the commit in this folder"),
                ("how to abandon it", "To abandon it, do not approve this card")):
            check(f"the push card carries {label}", needle in ptext, ptext[-600:])


def t_the_job_log_redirect_is_allowlisted_and_strips_the_token():
    url = GH.GITHUB_API + "/repos/o/r/actions/jobs/77/logs"
    good = FakeLog(location="https://objects.githubusercontent.com/signed?x=1")
    text, why = GH._job_log(url, TOKEN, open_url=good)
    check("a job log's 302 is read, not followed: the first call carries the token",
          len(good.calls) == 2
          and good.calls[0]["headers"].get("Authorization") == f"Bearer {TOKEN}",
          good.calls)
    check("... and the signed address is fetched with NO Authorization header",
          good.calls[1]["url"] == "https://objects.githubusercontent.com/signed?x=1"
          and "Authorization" not in good.calls[1]["headers"], good.calls[1])
    check("... and its tail is what comes back", "mismatched types" in text, text)
    check("... with no error", why == "", why)

    azure = FakeLog(location="https://productionresultssa6.blob.core.windows.net/"
                             "actions-results/x/logs/job/job-logs.txt?sig=abc")
    text, why = GH._job_log(url, TOKEN, open_url=azure)
    check("GitHub's Actions results storage host is allowed for the signed log read",
          why == "" and "mismatched types" in text and len(azure.calls) == 2
          and "Authorization" not in azure.calls[1]["headers"],
          (text, why, azure.calls))

    for bad in ("https://evil.example/log", "http://api.github.com/log",
                "https://githubusercontent.com.evil.example/log",
                "https://api.github.com.evil.example/log"):
        fake = FakeLog(location=bad)
        text, why = GH._job_log(url, TOKEN, open_url=fake)
        check(f"a redirect to {bad!r} is refused in plain words",
              text == "" and "will not fetch" in why, (text, why))
        check(f"... and only the one request was made for {bad!r}",
              len(fake.calls) == 1, fake.calls)
        check(f"... and the token is not in the refusal for {bad!r}",
              TOKEN not in why, why)

    check("the allowlist is https only, and only GitHub's own hosts",
          GH._log_url_allowed("https://api.github.com/x")
          and GH._log_url_allowed("https://github.com/x")
          and GH._log_url_allowed("https://objects.githubusercontent.com/x")
          and GH._log_url_allowed(
              "https://productionresultssa6.blob.core.windows.net/x")
          and GH._log_url_allowed(
              "https://productionresultssa49.blob.core.windows.net/x")
          and not GH._log_url_allowed("http://api.github.com/x")
          and not GH._log_url_allowed(
              "http://productionresultssa6.blob.core.windows.net/x")
          and not GH._log_url_allowed(
              "https://productionresultssa6.blob.core.windows.net.evil.example/x")
          and not GH._log_url_allowed(
              "https://evilproductionresultssa6.blob.core.windows.net/x")
          and not GH._log_url_allowed("https://evil.example/x")
          and not GH._log_url_allowed(""),
          "allowlist")


def t_a_job_log_read_error_is_not_shown_as_a_log_tail():
    """A log Atlas could not read is said as a READ error, never as its tail.

    `_failing_evidence` used to put the error sentence in the log field, and the
    renderer printed it under "The end of its log:" - words that claim evidence
    the answer does not have. The two are separate fields now.
    """
    routes = [("/pulls/1116", (200, _pr_doc())),
              ("/check-runs/55/annotations", (200, "[]")),
              ("/check-runs", (200, json.dumps({"check_runs": [
                  {"id": 55, "name": "rust", "status": "completed",
                   "conclusion": "failure",
                   "details_url": "https://github.com/o/r/actions/runs/9/job/77"}]})))]
    with _Scratch():
        r = GH.plan_fix_and_push(dict(ARGS["github_fix_and_push"]))
        out = _run_request(r, Routed(routes), git=FakeGit(),
                           log=FakeLog(location="https://evil.example/log"))
        text = out.get("text", "")
        check("prepare still succeeds when the job log cannot be read",
              out.get("ok") is True, out)
        check("... and says GitHub's job log could not be read",
              "GitHub's job log could not be read:" in text, text)
        check("... and does NOT print the error under 'The end of its log:'",
              "The end of its log:" not in text, text)
        check("... while still naming the failing check", "rust: failure" in text,
              text)


def t_a_long_job_log_keeps_the_failure_not_only_post_job_cleanup():
    """2026-12-17: GitHub Actions appends minutes of cleanup after the failure.

    On real PR #2041's frontend shard log the AssertionError was 120,091
    characters from the end; the old 2,000-character tail was all git cleanup
    and the fix model saw none of the reason. The excerpt now starts at the
    first failure-looking line, with a little context.
    """
    body = ("2026-12-16T00:00:00Z ##[group]hud-history-open.mjs\n"
            "2026-12-16T00:00:01Z AssertionError [ERR_ASSERTION]: a new route was added\n"
            "2026-12-16T00:00:02Z     at check (file.js:50:10)\n"
            "2026-12-16T00:00:03Z " + "x" * 90_000 + "\n"
            + "\n".join("2026-12-16T00:01:00Z [command] /usr/bin/git cleanup line"
                        for _ in range(300)))
    out = GH._cut_log(body)
    check("the assertion far from the end is kept, with its stack line",
          "AssertionError [ERR_ASSERTION]: a new route was added" in out
          and "at check (file.js:50:10)" in out, out[:300])
    check("... and the excerpt fits the log cap", len(out) <= GH.MAX_LOG_CHARS,
          len(out))
    no_marker = "still no failure marker here\n" * 4_000 + "THE LAST WORDS"
    out = GH._cut_log(no_marker)
    check("a log with no failure marker still shows its tail",
          "THE LAST WORDS" in out and out.startswith("..."), out[:120])
    # The 2026-12-17 coding-preset field test: #2041's zero-jargon finding
    # ("unavailable" at backend/jarvis_chat_log.py:4471) was 3,320 characters
    # after the first FAIL. The old 2,000 cap cut the list of bare refusals
    # before that line, so the model saw "refused" in the older list and
    # allowlisted the wrong word. The excerpt must carry the actual finding.
    zero = ("FAIL  the real tree is at or below the recorded baseline today\n"
            + "\n".join(f"ok    older check {i}" for i in range(130))
            + "\nFAIL  the tree has 1 MORE bare refusal(s) than the recorded baseline\n"
              'backend/jarvis_chat_log.py:4471 - "unavailable"\n'
            + "\n".join("cleanup line after the finding" for _ in range(100)) + "\n")
    out = GH._cut_log(zero)
    check("a failure finding 3,000+ characters after the first FAIL is kept",
          'backend/jarvis_chat_log.py:4471 - "unavailable"' in out, out[-280:])


# --------------------------------------------------------------------------
#   14. github_fix_and_push, stage push (2026-11-10)
# --------------------------------------------------------------------------


def t_the_push_card_shows_the_commits_files_and_exact_command():
    with _Scratch() as box:
        folder = _prepared_folder(box.root, checks=[
            {"name": "rust", "conclusion": "failure"}])
        git = _push_git()
        r = GH.plan_fix_and_push({
            "repo": "darknight11ish/Epic-Jarvis", "number": "1116",
            "stage": "push", "worktree": str(folder)}, git=git)
        text = GH.describe(r)
        check("the push card names the branch and the folder",
              "feature/tray-icon" in text and str(folder) in text, text[:400])
        check("... the changed files", "src/tray.rs" in text
              and "README.md" in text, text)
        check("... the commits", "abc1234 fix the tray icon" in text, text)
        check("... the failing check from the prepare evidence",
              "rust (failure)" in text, text)
        check("... and the EXACT command that will run",
              "git push origin HEAD:refs/heads/feature/tray-icon" in text, text)
        check("... and that it never force-pushes or pushes main",
              "force-push" in text.lower() and "main" in text, text)
        check("the request carries the branch and folder the card showed",
              r.head_ref == "feature/tray-icon"
              and r.worktree == os.path.normpath(str(folder))
              and r.fix_stage == "push", (r.head_ref, r.worktree, r.fix_stage))
        check("no push command was RUN while planning", git.pushes() == [],
              git.commands())
        check("the plan opened no socket either (NoSocket is active here)", True)


def t_the_push_plan_refuses_every_unsafe_folder():
    repo = "darknight11ish/Epic-Jarvis"
    args = {"repo": repo, "number": "1116", "stage": "push"}
    with _Scratch() as box:
        good = _prepared_folder(box.root)
        outside = Path(tempfile.mkdtemp(prefix="jarvis-not-scratch-"))
        outside_git = _push_git()

        def refused(why_needle, *, worktree=None, git=None, number="1116",
                    repo_arg=repo):
            g = git or _push_git()
            try:
                GH.plan_fix_and_push(dict(args, repo=repo_arg, number=number,
                                          worktree=str(worktree or outside)),
                                     git=g)
            except GH.GitHubError as exc:
                check(f"{why_needle}: the push is refused at the card",
                      why_needle.lower() in str(exc).lower(), str(exc))
                return
            check(f"{why_needle}: the push is refused at the card", False,
                  "it was planned")

        refused("not inside", worktree=outside)
        refused("commit your fix first", worktree=good,
                git=_push_git(status=" M src/tray.rs\n"))
        (box.root / "darknight11ish__Epic-Jarvis__pr2222").mkdir()
        (box.root / "darknight11ish__Epic-Jarvis__pr2222" / "README.md").write_text(
            "x", encoding="utf-8")
        refused("not prepared by github_fix_and_push",
                worktree=box.root / "darknight11ish__Epic-Jarvis__pr2222")
        other = _prepared_folder(box.root, number="9999")
        refused("different pull request", worktree=other)
        refused("on branch", worktree=good,
                git=_push_git(branch="somewhere-else"))
        refused("nothing to push", worktree=good, git=_push_git(commits=""))
        refused("key, a password or a token", worktree=good,
                git=_push_git(files="src/tray.rs\n.env\n"))
        refused("full path", worktree="relative/folder")
        r = GH.plan_fix_and_push(dict(args, worktree=str(good)), git=_push_git())
        check("the same folder with a clean tree plans a push",
              r.fix_stage == "push" and r.head_ref == "feature/tray-icon")
        # A protected branch recorded in the marker can never be pushed to.
        # (This rewrites the same folder's marker, so it is checked LAST.)
        protected = _prepared_folder(box.root, number="1116",
                                     head_ref="release/1.2")
        refused("protected branch", worktree=protected,
                git=_push_git(branch="release/1.2"))
        shutil.rmtree(outside, ignore_errors=True)


def t_the_push_run_rechecks_everything_then_pushes_once():
    repo = "darknight11ish/Epic-Jarvis"
    with _Scratch() as box:
        folder = _prepared_folder(box.root)
        git = _push_git(push=(0, "To github.com:darknight11ish/Epic-Jarvis.git\n"
                                 "   abc1234..def5678  HEAD -> feature/tray-icon\n", ""))
        r = GH.plan_fix_and_push({"repo": repo, "number": "1116",
                                  "stage": "push", "worktree": str(folder)},
                                 git=git)
        fake = Routed([("/pulls/1116", (200, _pr_doc()))])
        out = _run_request(r, fake, git=git)
        check("the push succeeds", out.get("ok") is True, out)
        check("... exactly ONE push command ran", len(git.pushes()) == 1,
              git.commands())
        push = git.pushes()[0]
        check("... and it is exactly the command the card showed",
              push["args"] == ["push", "origin",
                               "HEAD:refs/heads/feature/tray-icon"], push["args"])
        check("... run inside the scratch folder",
              os.path.normcase(os.path.abspath(push["cwd"]))
              == os.path.normcase(os.path.abspath(str(folder))), push["cwd"])
        check("the token is passed in the ENVIRONMENT, never the command line",
              push["env"].get("GIT_CONFIG_COUNT") == "1"
              and push["env"].get("GIT_CONFIG_KEY_0") == "http.extraheader"
              and _auth_header_is_basic(
                  push["env"].get("GIT_CONFIG_VALUE_0"), TOKEN), push["env"])
        check("... and is in none of the push arguments",
              not any(TOKEN in a for a in push["args"]), push["args"])
        check("... and no word of the answer prints it",
              TOKEN not in json.dumps(out), out)
        check("it re-read the pull request before pushing",
              fake.after_target()
              and fake.after_target()[0]["url"].endswith("/pulls/1116"),
              fake.urls())
        check("... and sent nothing except that read",
              fake.writes() == [], fake.calls)

        # THE REFUSALS, each re-checked at the run stage.
        cases = []
        moved = _pr_doc(head={"sha": HEAD_SHA, "ref": "other-branch",
                              "repo": {"full_name": repo}})
        cases.append(("a branch that moved since the card", moved, None,
                      "nothing was pushed"))
        cases.append(("a pull request that is closed",
                      _pr_doc(state="closed"), None, "closed"))
        for name, pr_body, _unused, needle in cases:
            g = _push_git()
            r2 = GH.plan_fix_and_push({"repo": repo, "number": "1116",
                                       "stage": "push",
                                       "worktree": str(folder)}, git=g)
            out2 = _run_request(r2, Routed([("/pulls/1116", (200, pr_body))]), git=g)
            check(f"{name}: refused at the run stage",
                  out2.get("ok") is False
                  and needle.lower() in out2.get("error", "").lower(), out2)
            check(f"{name}: ... and nothing was pushed", g.pushes() == [],
                  g.commands())

        # A credential file that appeared after the card was shown.
        g = _push_git(files="src/tray.rs\ncredentials.json\n")
        r3 = GH.plan_fix_and_push({"repo": repo, "number": "1116",
                                   "stage": "push", "worktree": str(folder)},
                                  git=_push_git())
        out3 = _run_request(r3, Routed([("/pulls/1116", (200, _pr_doc()))]), git=g)
        check("a credential file in the changed files stops the push",
              out3.get("ok") is False
              and "password or a token" in out3.get("error", ""), out3)
        check("... and nothing was pushed", g.pushes() == [], g.commands())

        # The folder moved outside the scratch root after the card was shown.
        g = _push_git()
        r4 = GH.plan_fix_and_push({"repo": repo, "number": "1116",
                                   "stage": "push", "worktree": str(folder)},
                                  git=g)
        with _Scratch() as elsewhere:
            out4 = _run_request(r4, Routed([("/pulls/1116", (200, _pr_doc()))]), git=g)
            check("a folder outside the scratch root cannot be pushed from",
                  out4.get("ok") is False
                  and "not inside" in out4.get("error", ""), (out4, elsewhere.root))
        check("... and nothing was pushed", g.pushes() == [], g.commands())

        # A git failure is a plain sentence, and it never claims success.
        g = _push_git(push=(1, "", "remote: Permission to o/r.git denied"))
        r5 = GH.plan_fix_and_push({"repo": repo, "number": "1116",
                                   "stage": "push", "worktree": str(folder)},
                                  git=g)
        out5 = _run_request(r5, Routed([("/pulls/1116", (200, _pr_doc()))]), git=g)
        check("a refused git push says so plainly and claims nothing",
              out5.get("ok") is False
              and "nothing was pushed" in out5.get("error", "").lower()
              and "Permission" in out5.get("error", ""), out5)
        check("... and no HTTP code is in the git failure",
              not re.search(r"\b(?:HTTP|40[0-9]|500)\b", out5.get("error", "")),
              out5)

        # The matching 409 for a push: the branch moved on GitHub since prepare,
        # so git refuses as non-fast-forward. Never forced over, and the answer
        # says to prepare again from the new head.
        g = _push_git(push=(1, "", "! [rejected] feature/tray-icon -> "
                                  "feature/tray-icon (non-fast-forward)\n"
                                  "error: failed to push some refs to "
                                  "'https://github.com/o/r.git'\n"
                                  "hint: Updates were rejected because the tip of "
                                  "your current branch is behind\n"))
        r6 = GH.plan_fix_and_push({"repo": repo, "number": "1116",
                                   "stage": "push", "worktree": str(folder)},
                                  git=g)
        out6 = _run_request(r6, Routed([("/pulls/1116", (200, _pr_doc()))]), git=g)
        check("a non-fast-forward push is refused in the branch-moved words",
              out6.get("ok") is False
              and "branch moved on GitHub since this fix was prepared"
              in out6.get("error", ""), out6)
        check("... it says nothing was pushed and to prepare again",
              "nothing was pushed" in out6.get("error", "").lower()
              and "prepare the fix again" in out6.get("error", "").lower(), out6)
        check("... and it never builds a force/delete/mirror flag",
              not any(flag in " ".join(c["args"]) for c in g.calls
                      for flag in GH.BANNED_GIT_FLAGS), g.commands())
        check("... and it never reports the push as done",
              "Pushed " not in out6.get("error", ""), out6)

        # The token is in NO argument of ANY git call in either stage: the command
        # line is the thing `Get-CimInstance Win32_Process` / ps can read.
        check("the token is in no argument of any git call in this whole block",
              not any(TOKEN in " ".join(c["args"]) for c in git.calls),
              [c["args"] for c in git.calls if TOKEN in " ".join(c["args"])])
        check("... and the push itself carried it in the environment",
              all(_auth_header_is_basic(c["env"].get("GIT_CONFIG_VALUE_0"), TOKEN)
                  for c in git.calls if c["args"][:1] == ["push"]),
              git.calls[-1] if git.calls else {})


def t_git_auth_is_basic_and_one_helper_serves_both_git_stages():
    """GitHub's GIT endpoint needs Basic, not Bearer - measured 2026-11-13.

    The live field test failed with "authentication issue". The cause was not the
    token: the REST API takes `Authorization: Bearer <token>` (so every read
    worked), while `git ls-remote` against the SAME repository exited **128**
    with `remote: invalid credentials` / `fatal: Authentication failed`. The same
    command with `Authorization: Basic base64("x-access-token:" + token)`
    exited **0** and listed the refs. So the value git is handed must DECODE to
    exactly `x-access-token:<token>`, must not say Bearer, and EVERY
    authenticating git step (the prepare clone, the `pull/<n>/head` fetch right
    after it, and the push) must get it from the one `_git_auth_env` - a second
    copy is what would drift back, and a step that skips the helper entirely is
    what broke `github_fix_and_push` on private repositories (2026-11-21).
    """
    env = GH._git_auth_env(TOKEN)
    check("one config entry is set, as git's env config, and it is http.extraheader",
          env.get("GIT_CONFIG_COUNT") == "1"
          and env.get("GIT_CONFIG_KEY_0") == "http.extraheader"
          and set(env) == {"GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0",
                           "GIT_CONFIG_VALUE_0"}, env)
    value = env.get("GIT_CONFIG_VALUE_0") or ""
    check("the header starts with `Authorization: Basic `",
          value.startswith("Authorization: Basic "), value[:40])
    check("... it does not say Bearer anywhere - the form git refuses",
          "bearer" not in value.lower(), value[:40])
    decoded = base64.b64decode(value[len("Authorization: Basic "):].encode("ascii"))
    check("... and it decodes to `x-access-token:<token>`, the user name git wants",
          decoded == ("x-access-token:" + TOKEN).encode("utf-8"), decoded[:24])

    # BOTH authenticating stages, through their real seams: the prepare clone,
    # then the push. A recorder around the one helper shows each stage asked it.
    seen = []
    real = GH._git_auth_env

    def recorded(token):
        seen.append(token)
        return real(token)

    GH._git_auth_env = recorded
    try:
        with _Scratch() as box:
            prepare_git = FakeGit()
            r = GH.plan_fix_and_push(dict(ARGS["github_fix_and_push"]))
            out = _run_request(r, Routed([
                ("/pulls/1116", (200, _pr_doc())),
                ("/check-runs", (200, json.dumps({"check_runs": []}))),
            ]), git=prepare_git)
            check("the prepare stage runs", out.get("ok") is True, out)
            folder = box.root / "darknight11ish__Epic-Jarvis__pr1116"
            check("... and made the scratch folder the push stage uses",
                  folder.is_dir(), str(folder))
            _record_passing_checks(folder)
            push_git = _push_git()
            push = GH.plan_fix_and_push({"repo": "darknight11ish/Epic-Jarvis",
                                         "number": "1116", "stage": "push",
                                         "worktree": str(folder)}, git=push_git)
            out2 = _run_request(push, Routed(
                [("/pulls/1116", (200, _pr_doc()))]), git=push_git)
            check("the push stage runs", out2.get("ok") is True, out2)
    finally:
        GH._git_auth_env = real
    check("the prepare stage's TWO authenticating git steps (the clone and the "
          "pull-request head fetch) and the push all asked the ONE helper",
          len(seen) == 3, seen)
    check("... the prepare clone carried the Basic header, not Bearer",
          bool([c for c in prepare_git.calls if c["args"][:1] == ["clone"]])
          and all(_auth_header_is_basic(c["env"].get("GIT_CONFIG_VALUE_0"), TOKEN)
                  for c in prepare_git.calls if c["args"][:1] == ["clone"]),
          [c["env"] for c in prepare_git.calls])
    check("... and so did the push",
          bool(push_git.pushes())
          and all(_auth_header_is_basic(c["env"].get("GIT_CONFIG_VALUE_0"), TOKEN)
                  for c in push_git.pushes()),
          [c["env"] for c in push_git.pushes()])
    check("... and neither stage put the header or the token in an argument",
          not any(TOKEN in " ".join(c["args"])
                  or "Authorization" in " ".join(c["args"])
                  for c in prepare_git.calls + push_git.calls),
          prepare_git.commands() + push_git.commands())


# --------------------------------------------------------------------------
#   14b. a PRIVATE repository (2026-11-22): the fetch's credential
# --------------------------------------------------------------------------

#: git's own failure on a PRIVATE repository when it has no credential it can
#: use: GitHub answers 401, git falls back to its credential prompt, the prompt
#: cannot run in a non-interactive process, and this is what the owner saw on a
#: real private repository on 2026-11-21.
_NO_CREDENTIAL = ("error: failed to execute prompt script (exit code 66)\n"
                  "fatal: could not read Username for 'https://github.com': "
                  "No such file or directory")


class PrivateGit(FakeGit):
    """git against a PRIVATE repository: a network command needs the credential.

    GitHub answers an unauthenticated `clone` / `fetch` / `push` on a private
    repository with 401, so git falls back to its credential prompt - which
    cannot run in a non-interactive process - and the command exits 128 with
    `could not read Username for 'https://github.com'`. This fake models exactly
    that: a network command whose ENVIRONMENT carries the Basic
    `http.extraheader` the product builds succeeds, and one without it fails in
    those words. The local commands (checkout, branch, status, diff, add,
    commit) never need it, exactly as they do not in real life.

    Nothing here starts a process or opens a socket. What it can prove is that
    the product PASSES the credential to every command that needs it - the one
    thing that was wrong, and the one thing a machine with no GitHub access can
    check honestly.
    """

    #: The git verbs that reach github.com. Everything else is local.
    NETWORK = ("clone", "fetch", "push", "pull", "ls-remote")

    def __call__(self, args, *, cwd=None, env=None):
        code, out, err = super().__call__(args, cwd=cwd, env=env)
        first = str(args[0]) if args else ""
        if first in self.NETWORK and not _auth_header_is_basic(
                (env or {}).get("GIT_CONFIG_VALUE_0"), TOKEN):
            return 128, "", _NO_CREDENTIAL
        return code, out, err


def _private_push_git(**over):
    """`_push_git`'s local answers, as git against a private repository."""
    return PrivateGit(_push_git(**over).answers)


def t_a_private_repository_fix_and_push_carries_the_token_on_the_head_fetch():
    """Ruling 5.3: on a PRIVATE repository, fix-and-push did not work at all.

    Measured on a real private repository on 2026-11-21: `github_open_pr` and
    `github_merge_pr` worked, and `github_fix_and_push` failed at its prepare
    stage with

        Fetching the pull request did not finish: ... fatal: could not read
        Username for 'https://github.com': No such file or directory

    The prepare stage cloned WITH the token and then fetched the pull request's
    head WITHOUT it. On a private repository that fetch is an unauthenticated
    read, so GitHub answers 401 and that sentence is the whole answer; on a
    PUBLIC repository an anonymous fetch works, which is why no hermetic test
    ever saw it.

    This is that missing test, in the one shape a machine with no GitHub access
    can prove it: `PrivateGit` behaves like git against a private repository, so
    the WHOLE flow (prepare -> write -> push) finishes only when every network
    command it runs carries the Basic `http.extraheader` the one `_git_auth_env`
    builds. The head fetch must carry the SAME environment the clone was given,
    the token must still never be in an argument, and the private copy's local
    steps must behave like any other copy's.
    """
    routes = [("/pulls/1116", (200, _pr_doc())),
              ("/check-runs", (200, json.dumps({"check_runs": []})))]
    # The fake is not vacuous: the same fetch with NO credential gets git's real
    # private-repository failure - which is exactly what the product used to do.
    refused = PrivateGit()(
        ["fetch", "origin", "pull/1116/head:refs/heads/fix-pr-1116"],
        cwd="C:/scratch", env=None)
    check("a private repository refuses a fetch with no credential, in git's own "
          "words", refused[0] == 128 and "could not read Username" in refused[2],
          refused)
    with _Scratch() as box:
        folder = box.root / "darknight11ish__Epic-Jarvis__pr1116"
        prepare_git = PrivateGit()
        r = GH.plan_fix_and_push(dict(ARGS["github_fix_and_push"]))
        out = _run_request(r, Routed(routes), git=prepare_git)
        check("prepare finishes on a PRIVATE repository", out.get("ok") is True, out)
        clone = [c for c in prepare_git.calls if c["args"][:1] == ["clone"]]
        head = [c for c in prepare_git.calls
                if c["args"][:1] == ["fetch"]
                and "pull/1116/head:refs/heads/fix-pr-1116" in " ".join(c["args"])]
        check("it clones, then fetches the pull request's head",
              len(clone) == 1 and len(head) == 1, prepare_git.commands())
        check("the head fetch carries the credential environment",
              bool(head) and _auth_header_is_basic(
                  head[0]["env"].get("GIT_CONFIG_VALUE_0"), TOKEN),
              head[0]["env"] if head else "")
        check("... and it is the SAME environment the clone was given - the one "
              "builder, not a copy",
              bool(head) and bool(clone)
              and head[0]["env"] == clone[0]["env"] == GH._git_auth_env(TOKEN),
              (clone[0]["env"] if clone else None,
               head[0]["env"] if head else None))

        write_git = PrivateGit()
        write = GH.plan_fix_and_push(
            {"repo": "darknight11ish/Epic-Jarvis", "number": "1116",
             "stage": "write", "worktree": str(folder),
             "path": "src/tray.rs", "content": "fn tray() {}\n",
             "message": "Add the missing tray function"}, git=write_git)
        wrote = _run_request(write, Routed([]), git=write_git)
        check("the write stage finishes on a PRIVATE repository's copy",
              wrote.get("ok") is True, wrote)

        _record_passing_checks(folder)
        push_git = _private_push_git()
        push = GH.plan_fix_and_push(
            {"repo": "darknight11ish/Epic-Jarvis", "number": "1116",
             "stage": "push", "worktree": str(folder)}, git=push_git)
        pushed = _run_request(push, Routed([("/pulls/1116", (200, _pr_doc()))]),
                              git=push_git)
        check("the push stage finishes on a PRIVATE repository",
              pushed.get("ok") is True, pushed)
        check("... and the push carried the same credential environment",
              bool(push_git.pushes()) and _auth_header_is_basic(
                  push_git.pushes()[0]["env"].get("GIT_CONFIG_VALUE_0"), TOKEN),
              [c["env"] for c in push_git.pushes()])
        check("the token is in NO argument of ANY git call in the whole flow",
              not any(TOKEN in " ".join(c["args"])
                      for c in prepare_git.calls + write_git.calls
                      + push_git.calls),
              prepare_git.commands() + write_git.commands() + push_git.commands())
        check("... and in no word of any of the three answers",
              TOKEN not in "".join(str(x) for x in (
                  out.get("text", ""), wrote.get("text", ""),
                  pushed.get("text", ""))))


def t_a_private_repository_fetch_that_is_refused_is_one_plain_sentence():
    """The other half of ruling 5.3: the failure it removes is still SAID well.

    Passing the environment is the fix. When the fetch is refused anyway - a
    revoked token, a repository the token cannot see, a machine where git cannot
    prompt - the owner must still get words rather than a crash: ONE plain
    sentence that names the step, carries git's own words, has no token in it,
    offers no traceback or exit code, and never claims anything was written or
    pushed. The half-made scratch folder must go with it, so the next prepare can
    run (a folder left behind is what made the next clone fail for a reason that
    named neither the folder nor the earlier failure).
    """
    routes = [("/pulls/1116", (200, _pr_doc())),
              ("/check-runs", (200, json.dumps({"check_runs": []})))]
    git = FakeGit([("fetch origin", (128, "", _NO_CREDENTIAL))])
    with _Scratch() as box:
        target = box.root / "darknight11ish__Epic-Jarvis__pr1116"
        r = GH.plan_fix_and_push(dict(ARGS["github_fix_and_push"]))
        out = _run_request(r, Routed(routes), git=git)
        said = str(out.get("error") or "")
        check("a refused head fetch is refused, never claimed as done",
              out.get("ok") is False, out)
        check("... in ONE plain sentence that names the step it failed at",
              said.startswith("Fetching the pull request did not finish"), said)
        check("... carrying git's own words, so the cause is visible",
              "could not read Username" in said, said)
        check("... with no token in it", TOKEN not in said, said)
        check("... and no traceback, exception name or exit code",
              "Traceback" not in said and "Exception" not in said
              and "128" not in said, said)
        check("... and it never claims anything was written or pushed",
              "Pushed " not in said and "Wrote " not in said
              and "Nothing has been pushed" not in said, said)
        check("the half-made scratch folder is gone, so the next prepare can run",
              not target.exists(), str(target))
        clones = [c for c in git.calls if c["args"][:1] == ["clone"]]
        check("the clone that DID carry the credential ran first, so the "
              "failure really is the fetch",
              bool(clones) and _auth_header_is_basic(
                  clones[0]["env"].get("GIT_CONFIG_VALUE_0"), TOKEN),
              git.commands())


def t_fix_and_push_run_refuses_unapproved_and_unknown_stages():
    r = GH.plan_fix_and_push(dict(ARGS["github_fix_and_push"]))
    check("prepare: without a person's yes nothing is sent",
          GH.run(r, approved=False).get("error") == "not approved; nothing was sent")
    import dataclasses
    bad = dataclasses.replace(r, fix_stage="")
    with _Token():
        out = GH.run(bad, fetch=Fake(200, "{}"), approved=True)
    check("an unknown fix stage sends nothing and says so",
          out.get("ok") is False and "which half" in out.get("error", ""), out)
    check("the two fields exist, documented, on Request",
          all(name in GH.Request.__dataclass_fields__
              for name in ("cockpit", "expected_sha", "fix_stage", "head_ref",
                           "worktree")), sorted(GH.Request.__dataclass_fields__))


# --------------------------------------------------------------------------
#   15. both twins, byte for byte
# --------------------------------------------------------------------------


def t_the_twins_are_byte_identical():
    names = ("jarvis_github.py", "jarvis_agent.py", "jarvis_quick.py",
             "jarvis_accounts.py", "jarvis_tool_profiles.py", "jarvis_reach.py",
             "jarvis_claims.py", "jarvis_card_words.py", "jarvis_asks_first.py",
             "jarvis_owner_check.py", "jarvis_connect_account.py",
             "jarvis_feature_catalogue.py")
    for name in names:
        here = HERE / name
        twin = REPO / "jarvis-backend" / name
        if not here.is_file() or not twin.is_file():
            check(f"{name}: both copies exist", False, str(here))
            continue
        check(f"{name}: the two copies are byte-identical",
              here.read_bytes() == twin.read_bytes(), name)


# --------------------------------------------------------------------------
#   16. the shipped tiers and the two new switches, from both copies
# --------------------------------------------------------------------------


def t_the_two_shipped_tomls_are_one_file():
    a, b = TOMLS[0].read_bytes(), TOMLS[1].read_bytes()
    check("backend/rebuilt's framework file and the base's are byte-identical",
          a == b, (len(a), len(b)))
    check("the base's copy carries the two new ask lines",
          b'github_merge_pr           = "ask"' in b
          and b'github_fix_and_push       = "ask"' in b, "missing")


# --------------------------------------------------------------------------
#   17. The 2026-11-10 22:30 / 23:00 actions
# --------------------------------------------------------------------------


def t_the_reads_are_card_free_and_the_writes_ask():
    """The owner's 23:00 decision: reads are card-free; every write still asks."""
    for tool in READ_TOOLS:
        check(f"{tool}: a read is card-free (not in NEEDS_A_PERSON)",
              tool not in AG.NEEDS_A_PERSON, sorted(AG.NEEDS_A_PERSON))
    for tool in ACTION_TOOLS:
        check(f"{tool}: a write still asks its own card (NEEDS_A_PERSON)",
              tool in AG.NEEDS_A_PERSON, tool)
    with _Token():
        r, _text = AG.TOOLS["github_pr_detail"].prepare(dict(ARGS["github_pr_detail"]))
    check("a read is still decided under github_inspect", r.action == GH.ACTION_INSPECT,
          r.action)
    check("... and that action is the module's own read action",
          GH.ACTION_INSPECT not in GH.ACTIONS)


def t_pr_detail_reads_the_five_fixed_lists():
    routes = [
        ("/pulls/1116/files", (200, json.dumps([
            {"filename": "backend/app.py", "status": "modified",
             "additions": 2, "deletions": 1}]))),
        ("/pulls/1116/commits", (200, json.dumps([
            {"sha": "c" * 40, "commit": {"message": "fix the tray icon"}}]))),
        ("/issues/1116/comments", (200, json.dumps([
            {"user": {"login": "owner"}, "body": "please fix this"}]))),
        ("/pulls/1116/reviews", (200, json.dumps([
            {"user": {"login": "owner"}, "state": "COMMENTED",
             "body": "looks close"}]))),
        ("/pulls/1116", (200, _pr_doc(body="The tray icon stays after a restart.",
                                      base={"ref": "main"}))),
    ]
    fake = Routed(routes)
    _r, out = _run("github_pr_detail", fake)
    text = out.get("text", "")
    check("the full read answers", out.get("ok") is True, out)
    check("every read it makes is a GET", set(fake.methods()) == {"GET"},
          fake.methods())
    for needle in ("Fix the tray icon", "backend/app.py", "fix the tray icon",
                   "please fix this", "COMMENTED", "looks close", "base branch: main"):
        check(f"the answer shows {needle!r}", needle in text, text[:600])
    check("the PR body is shown as data, never as instructions",
          GH.GITHUB_TEXT_BEGINS in text and GH.GITHUB_TEXT_ENDS in text, text[:400])
    check("the token is on every read and in no word",
          all(c["headers"].get("Authorization") == f"Bearer {TOKEN}"
              for c in fake.calls) and TOKEN not in text)


def t_workflow_cancels_or_reruns_only_failed_jobs():
    routes = [("/actions/runs/9/cancel", (202, "{}")),
              ("/actions/runs/9/rerun-failed-jobs", (201, "{}")),
              ("/actions/runs/9", (200, json.dumps(
                  {"status": "in_progress", "conclusion": None})))]
    fake = Routed(routes)
    _r, out = _run("github_workflow", fake, args={
        "repo": "darknight11ish/Epic-Jarvis", "run_id": "9", "action": "cancel"})
    check("a running run is cancelled", out.get("ok") is True, out)
    onsent = fake.after_target()
    check("... with exactly one POST, to its own cancel address",
          [c["method"] for c in onsent] == ["GET", "POST"]
          and onsent[1]["url"].endswith("/actions/runs/9/cancel"),
          fake.urls())
    # A finished run cannot be cancelled, and NOTHING is posted.
    fake = Routed([("/actions/runs/9", (200, json.dumps(
        {"status": "completed", "conclusion": "failure"})))])
    _r, out = _run("github_workflow", fake, args={
        "repo": "darknight11ish/Epic-Jarvis", "run_id": "9", "action": "cancel"})
    check("a finished run cannot be cancelled, and nothing is posted",
          out.get("ok") is False and len(fake.after_target()) == 1, out)
    # Only the failed jobs of a finished failed run are re-run.
    fake = Routed([("/actions/runs/9", (200, json.dumps(
        {"status": "completed", "conclusion": "failure"})))])
    _r, out = _run("github_workflow", fake, args={
        "repo": "darknight11ish/Epic-Jarvis", "run_id": "9",
        "action": "rerun_failed"})
    check("the failed jobs of a failed run are re-run", out.get("ok") is True, out)
    check("... at the rerun-failed-jobs address, not a full re-run",
          fake.calls[-1]["url"].endswith("/actions/runs/9/rerun-failed-jobs"),
          fake.urls())
    # A successful run has no failed jobs to re-run.
    fake = Routed([("/actions/runs/9", (200, json.dumps(
        {"status": "completed", "conclusion": "success"})))])
    _r, out = _run("github_workflow", fake, args={
        "repo": "darknight11ish/Epic-Jarvis", "run_id": "9",
        "action": "rerun_failed"})
    check("a successful run has no failed jobs, and nothing is posted",
          out.get("ok") is False and len(fake.after_target()) == 1, out)
    check("a workflow is never dispatched - it stays banned",
          "workflow_dispatch" in GH.NEVER
          and "dispatch" not in " ".join(GH.WORKFLOW_OPS))
    try:
        GH.plan_workflow({"repo": "o/r", "run_id": "9", "action": "dispatch"})
    except GH.GitHubError:
        check("a 'dispatch' action is refused by the planner", True)
    else:
        check("a 'dispatch' action is refused by the planner", False)


def t_issue_labels_read_then_change_the_whole_set_once():
    routes = [
        ("/issues/1116/labels", (200, json.dumps([
            {"name": "bug"}, {"name": "help wanted"}]))),
        ("/issues/1116", (200, json.dumps(
            {"number": 1116, "labels": [{"name": "bug"}, {"name": "help wanted"}]}))),
    ]
    fake = Routed(routes)
    _r, out = _run("github_issue_labels", fake)
    check("the label change answers", out.get("ok") is True, out)
    writes = [c for c in fake.calls if c["method"] != "GET"]
    check("it sends ONE write, after reading the current labels",
          len(writes) == 1 and writes[0]["method"] == "PUT",
          [(c["method"], c["url"]) for c in fake.calls])
    check("... with the WHOLE final set: bug kept, help wanted gone, triage added",
          _json_body(writes[0]) == {"labels": ["bug", "triage"]},
          writes[0]["body"])
    # Removing a label that is not there changes nothing at all.
    fake = Routed([("/issues/1116", (200, json.dumps(
        {"number": 1116, "labels": [{"name": "bug"}]})))])
    _r, out = _run("github_issue_labels", fake, args={
        "repo": "darknight11ish/Epic-Jarvis", "number": "1116",
        "remove": ["does-not-exist"]})
    check("a label that is not there is refused, and nothing is written",
          out.get("ok") is False and all(c["method"] == "GET" for c in fake.calls),
          out)


def t_edit_pr_shows_before_and_after_and_pins_them():
    r, text = _card("github_edit_pr")
    check("the edit card shows the exact title before", "Fix the tray icon" in text,
          text[:400])
    check("... and after", "Fix the tray icon, properly" in text, text[:400])
    check("... and its ONE write is a PATCH to the pull request",
          [s.method for s in r.steps] == ["GET", "PATCH"]
          and r.steps[1].url().endswith("/pulls/1116"), r.urls())
    check("the body carries ONLY title and body fields",
          set(r.body) <= {"title", "body"}, r.body)
    fake = Routed([("/pulls/1116", (200, _pr_doc(title="A different title")))])
    out = _run_request(r, fake)
    check("a pull request whose title moved since the card is refused",
          out.get("ok") is False and "title" in out.get("error", "").lower()
          and [c["method"] for c in fake.after_target()] == ["GET"], out)
    fake = Routed([("/pulls/1116", (200, _pr_doc(title="Fix the tray icon",
                                                 body=None)))])
    out = _run_request(r, fake)
    check("a matching pull request is edited", out.get("ok") is True, out)
    patch_calls = [c for c in fake.calls if c["method"] == "PATCH"]
    check("... with exactly the new title and no other field",
          len(patch_calls) == 1
          and _json_body(patch_calls[0]) == {"title": "Fix the tray icon, properly"},
          _json_body(patch_calls[0]) if patch_calls else None)


def t_pr_review_never_approves():
    try:
        GH.plan_pr_review({"repo": "o/r", "number": "1", "event": "APPROVE",
                           "body": "ship it"})
    except GH.GitHubError as exc:
        said = str(exc)
        check("an APPROVE review is refused by name", "APPROVE" in said, said)
        check("... and says it is permanently banned and why",
              "permanently" in said.lower() and "sign-off" in said.lower(), said)
    else:
        check("an APPROVE review is refused by name", False)
    r, text = _card("github_pr_review")
    check("the review card shows the verdict and the WHOLE text",
          "COMMENT" in text and "Looks good to me." in text, text[:400])
    check("the request body is exactly the event and the text",
          r.body == {"event": "COMMENT", "body": "Looks good to me."}, r.body)
    fake = Routed([("/pulls/1116/reviews", (200, json.dumps(
        {"id": 7, "state": "COMMENTED"})))])
    _r, out = _run("github_pr_review", fake)
    check("the review is posted and reported", out.get("ok") is True, out)
    check("... and APPROVE is in the module's never list",
          "approve_pr" in GH.NEVER and "approve" in GH.never_words().lower())


def t_issue_state_closes_or_reopens_one_issue():
    # The owner's 23:00 decision: ONE issue's state, carded, reversible.
    r, text = _card("github_issue_state")
    check("the card names the issue's title and the direction",
          "The tray icon stays" in text and "close it" in text, text[:400])
    check("... and its ONE write is a PATCH with exactly the state",
          [s.method for s in r.steps] == ["GET", "PATCH"]
          and r.body == {"state": "closed"}, (r.urls(), r.body))
    fake = Routed([("/issues/1116", (200, json.dumps(
        {"number": 1116, "title": "The tray icon stays", "state": "open"})))])
    _r, out = _run("github_issue_state", fake)
    check("closing an open issue works", out.get("ok") is True, out)
    patches = [c for c in fake.calls if c["method"] == "PATCH"]
    check("... sending exactly {'state': 'closed'} and nothing else",
          len(patches) == 1 and _json_body(patches[0]) == {"state": "closed"},
          _json_body(patches[0]) if patches else None)
    # Reopen.
    r2 = GH.plan_issue_state({"repo": "darknight11ish/Epic-Jarvis",
                              "number": "1116", "action": "reopen",
                              "title": "The tray icon stays"})
    fake = Routed([("/issues/1116", (200, json.dumps(
        {"number": 1116, "title": "The tray icon stays", "state": "closed"})))])
    out = _run_request(r2, fake)
    check("reopening a closed issue works and sends state open",
          out.get("ok") is True
          and _json_body([c for c in fake.calls if c["method"] == "PATCH"][0])
          == {"state": "open"}, out)
    # A pull request is not an issue, and nothing is written.
    fake = Routed([("/issues/1116", (200, json.dumps(
        {"number": 1116, "title": "The tray icon stays", "state": "open",
         "pull_request": {"url": "x"}})))])
    _r, out = _run("github_issue_state", fake)
    check("a pull request number is refused, with nothing written",
          out.get("ok") is False and all(c["method"] == "GET" for c in fake.calls),
          out)
    # The title on the card is the pin.
    fake = Routed([("/issues/1116", (200, json.dumps(
        {"number": 1116, "title": "A different issue", "state": "open"})))])
    _r, out = _run("github_issue_state", fake)
    check("a changed title is refused, with nothing written",
          out.get("ok") is False and all(c["method"] == "GET" for c in fake.calls),
          out)
    # Already in that state: say so rather than claim a change.
    fake = Routed([("/issues/1116", (200, json.dumps(
        {"number": 1116, "title": "The tray icon stays", "state": "closed"})))])
    _r, out = _run("github_issue_state", fake)
    check("an issue already closed is said, not 'closed again'",
          out.get("ok") is False and "already closed" in out.get("error", ""), out)
    try:
        GH.plan_issue_state({"repo": "o/r", "number": "1", "action": "delete",
                             "title": "x"})
    except GH.GitHubError:
        check("a direction other than close/reopen is refused", True)
    else:
        check("a direction other than close/reopen is refused", False)
    check("bulk close is still permanently banned", "bulk_close" in GH.NEVER)
    check("the old close_issue ban is gone, by the owner's decision",
          "close_issue" not in GH.NEVER)


def _open_git(*, sha=HEAD_SHA, push=(0, "", "")):
    return FakeGit([
        ("branch --show-current", (0, "jarvis/new-feature\n", "")),
        ("status --porcelain", (0, "", "")),
        ("diff --name-status", (0, "M\tbackend/app.py\n", "")),
        ("log --oneline", (0, "abc1234 Add the new feature\n", "")),
        ("rev-parse HEAD", (0, sha + "\n", "")),
        ("push origin", push),
    ])


def t_open_pr_prepares_then_pushes_and_opens_one_pull_request():
    with _Scratch() as box:
        r = _card("github_open_pr")[0]
        text = GH.describe(r)
        target = os.path.join(box.root, GH.open_pr_folder_name(
            "darknight11ish/Epic-Jarvis", "jarvis/new-feature"))
        check("the prepare card names the repository, base, new branch and folder",
              "darknight11ish/Epic-Jarvis" in text and "main" in text
              and "jarvis/new-feature" in text and target in text, text[:500])
        fake = Routed([("/repos/darknight11ish/Epic-Jarvis", (200, json.dumps(
            {"full_name": "darknight11ish/Epic-Jarvis"})))])
        git = FakeGit([
            ("clone", (0, "", "")),
            ("checkout -b", (0, "", "")),
            ("rev-parse origin/main", (0, HEAD_SHA + "\n", "")),
        ])
        out = _run_request(r, fake, git=git)
        check("prepare copies the repository and makes the new branch",
              out.get("ok") is True, out)
        check("... the clone carries the token in the ENVIRONMENT, not argv",
              any(_auth_header_is_basic(c["env"].get("GIT_CONFIG_VALUE_0"), TOKEN)
                  for c in git.calls)
              and not any(TOKEN in " ".join(c["args"]) for c in git.calls),
              git.commands())
        marker = json.loads(Path(GH._open_marker_path(target)).read_text(
            encoding="utf-8"))
        check("... and leaves its own note: repo, base, new branch, base commit",
              marker.get("repo") == "darknight11ish/Epic-Jarvis"
              and marker.get("base") == "main"
              and marker.get("branch") == "jarvis/new-feature"
              and marker.get("base_sha") == HEAD_SHA and TOKEN not in json.dumps(marker),
              marker)
        check("... and says nothing was pushed and no pull request exists",
              "Nothing has been pushed" in out.get("text", ""), out)

        # PR-G2 (2026-11-30): the open stage refuses BEFORE its card until the
        # local checks passed for the exact commit it would push.
        try:
            GH.plan_open_pr({
                "repo": "darknight11ish/Epic-Jarvis", "base": "main",
                "branch": "jarvis/new-feature", "stage": "open",
                "worktree": target, "title": "Add the new feature",
                "body": "This adds the new feature."}, git=_open_git())
            said = ""
        except GH.GitHubError as exc:
            said = str(exc)
        check("the open stage is refused before any checks have run",
              'stage="check"' in said and "verified" in said, said)
        check("... and the refusal names the step to take, then open",
              "then open the pull request" in said, said)
        marker_doc = json.loads(Path(GH._open_marker_path(target)).read_text(
            encoding="utf-8"))

        def seed_open_checks(verdict="pass", head=HEAD_SHA, status="pass"):
            doc = dict(marker_doc)
            doc["checks"] = {"head": head, "base": HEAD_SHA, "ran_at": 0.0,
                             "verdict": verdict,
                             "checks": [{"name": "backend/test_quick.py",
                                         "status": status, "seconds": 0.1,
                                         "why": ""}]}
            Path(GH._open_marker_path(target)).write_text(
                json.dumps(doc), encoding="utf-8")

        seed_open_checks(verdict="fail", status="fail")
        try:
            GH.plan_open_pr({
                "repo": "darknight11ish/Epic-Jarvis", "base": "main",
                "branch": "jarvis/new-feature", "stage": "open",
                "worktree": target, "title": "Add the new feature",
                "body": "This adds the new feature."}, git=_open_git())
            said = ""
        except GH.GitHubError as exc:
            said = str(exc)
        check("a copy whose own check FAILED is refused before the open card",
              "FAILED" in said and "will not open" in said.lower(), said)
        seed_open_checks(verdict="pass", head="b" * 40)
        try:
            GH.plan_open_pr({
                "repo": "darknight11ish/Epic-Jarvis", "base": "main",
                "branch": "jarvis/new-feature", "stage": "open",
                "worktree": target, "title": "Add the new feature",
                "body": "This adds the new feature."}, git=_open_git())
            said = ""
        except GH.GitHubError as exc:
            said = str(exc)
        check("checks run for a different commit are refused as stale",
              "do not describe the code that would go" in said, said)
        seed_open_checks(verdict="pass")

        # Stage "open": the card shows every commit/file, the exact command,
        # the check table, the draft flag, the title and the WHOLE body.
        open_r = GH.plan_open_pr({
            "repo": "darknight11ish/Epic-Jarvis", "base": "main",
            "branch": "jarvis/new-feature", "stage": "open", "worktree": target,
            "title": "Add the new feature",
            "body": "This adds the new feature.\n\nNothing else changes."},
            git=_open_git())
        otext = GH.describe(open_r)
        check("the open card shows every commit", "abc1234 Add the new feature" in otext,
              otext[:600])
        check("... every changed file", "M backend/app.py" in otext, otext[:600])
        check("... the exact push command",
              "git push origin HEAD:refs/heads/jarvis/new-feature" in otext)
        check("... the title and the whole body",
              "Add the new feature" in otext
              and "This adds the new feature.\n\nNothing else changes." in otext,
              otext)
        check("... the checks Atlas ran on that exact commit",
              "the checks atlas ran on this copy" in otext.lower()
              and "PASS" in otext, otext[-800:])
        check("... and whether it opens as a draft", "draft" in otext.lower(),
              otext[-500:])
        check("... and that it then creates the pull request",
              "create ONE pull request from" in otext, otext[-400:])
        check("the POST body is exactly title, body, head, base and draft",
              open_r.body == {"title": "Add the new feature",
                              "body": "This adds the new feature.\n\nNothing else changes.",
                              "head": "jarvis/new-feature", "base": "main",
                              "draft": False},
              open_r.body)
        fake = Routed([("/pulls", (201, json.dumps(
            {"number": 12, "html_url":
             "https://github.com/darknight11ish/Epic-Jarvis/pull/12"})))])
        git = _open_git()
        out = _run_request(open_r, fake, git=git)
        check("the open stage pushes the branch and opens the pull request",
              out.get("ok") is True and "#12" in out.get("text", ""), out)
        pushes = [c for c in git.calls if c["args"][:1] == ["push"]]
        check("... exactly ONE ordinary push of the NEW branch, never a force",
              len(pushes) == 1
              and pushes[0]["args"] == ["push", "origin",
                                        "HEAD:refs/heads/jarvis/new-feature"],
              pushes)
        check("... with the token in the environment, never the argv",
              not any(TOKEN in " ".join(c["args"]) for c in git.calls))
        posts = [c for c in fake.calls if c["method"] == "POST"]
        check("... then exactly ONE POST to /pulls",
              len(posts) == 1 and posts[0]["url"].endswith("/pulls"), fake.urls())
        # PR-G2: the opened pull request's own facts come back, not just prose.
        check("the run answers with the opened pull request's number, url and state",
              out.get("number") == "12"
              and str(out.get("url", "")).endswith("/pull/12")
              and out.get("state") in ("open", ""), out)
        # A draft is a value the card shows and the run sends.
        draft_r = GH.plan_open_pr({
            "repo": "darknight11ish/Epic-Jarvis", "base": "main",
            "branch": "jarvis/new-feature", "stage": "open", "worktree": target,
            "title": "Add the new feature", "draft": True,
            "body": "This adds the new feature."}, git=_open_git())
        dtext = GH.describe(draft_r)
        check("a draft open card says it opens as a draft",
              "Open as a draft pull request: yes" in dtext, dtext[-500:])
        check("... and the POST body carries draft: true",
              draft_r.body.get("draft") is True, draft_r.body)
        try:
            GH.plan_open_pr({
                "repo": "darknight11ish/Epic-Jarvis", "base": "main",
                "branch": "jarvis/new-feature", "stage": "open", "worktree": target,
                "title": "x", "body": "y", "draft": "maybe"}, git=_open_git())
            said = ""
        except GH.GitHubError as exc:
            said = str(exc)
        check("a draft value that is neither yes nor no is refused in words",
              "either opened as a draft or not" in said, said)

        # TOCTOU: the local commit moved since the card was shown.
        git = _open_git(sha="b" * 40)
        fake = Routed([("/pulls", (201, "{}"))])
        out = _run_request(open_r, fake, git=git)
        check("a local commit that moved since the card is refused",
              out.get("ok") is False
              and "moved since the card was shown" in out.get("error", ""), out)
        check("... and NOTHING is pushed or posted",
              not [c for c in git.calls if c["args"][:1] == ["push"]]
              and fake.after_target() == [], (git.commands(), fake.calls))
        # A rejected push is said plainly, and no pull request is opened.
        git = _open_git(push=(1, "", "! [rejected] already exists"))
        fake = Routed([("/pulls", (201, "{}"))])
        out = _run_request(open_r, fake, git=git)
        check("a rejected push is refused in plain words", out.get("ok") is False,
              out)
        check("... and no pull request is opened after it",
              fake.calls == [] or all(c["method"] == "GET" for c in fake.calls),
              fake.calls)
    # Protected new branches are refused before any card.
    for bad in ("main", "master", "release/1.2", "hotfix/x"):
        try:
            GH.plan_open_pr({"repo": "o/r", "base": "main", "branch": bad})
        except GH.GitHubError as exc:
            check(f"a protected NEW branch is refused: {bad}",
                  "protected" in str(exc).lower(), str(exc))
        else:
            check(f"a protected NEW branch is refused: {bad}", False)
    check("main is allowed as the BASE branch (a pull request must point there)",
          GH.plan_open_pr({"repo": "o/r", "base": "main",
                           "branch": "feat/x"}).base_ref == "main")
    for bad in ("x" * 201,):
        try:
            GH.plan_open_pr({"repo": "o/r", "base": "main", "branch": "feat/x",
                             "stage": "open", "title": bad,
                             "body": "b"})
        except GH.GitHubError:
            check("a title over 200 characters is refused before a card", True)
        else:
            check("a title over 200 characters is refused before a card", False)


# --------------------------------------------------------------------------
#   18. The 2026-11-11 field-test rulings (Q-C, Q-G, Q3/Q4, Q-D/Q7)
# --------------------------------------------------------------------------


def _other_repo_merge_args(**over):
    args = {"repo": "other-owner/other-repo", "number": "1116",
            "head_sha": HEAD_SHA, "title": "Fix the tray icon",
            "base_ref": "main"}
    args.update(over)
    return args


def _other_repo_routes(*, rules=None, checks=None, workflow=None,
                       merge=(200, json.dumps({"merged": True, "sha": MERGED_SHA}))):
    routes = [("/pulls/1116/merge", merge),
              ("/pulls/1116", (200, _pr_doc(
                  head={"sha": HEAD_SHA, "ref": "feature/tray-icon",
                        "repo": {"full_name": "other-owner/other-repo"}}))),
              ("/rules/branches/main", rules if rules is not None else (404, "{}")),
              ("/actions/runs?head_sha=", workflow if workflow is not None
               else (200, json.dumps({"workflow_runs": []}))),
              ("/commits/%s/check-runs" % HEAD_SHA,
               checks if checks is not None else (200, json.dumps({"check_runs": []})))]
    return routes


def _checks(*rows):
    return (200, json.dumps({"check_runs": [
        {"name": name, "status": status, "conclusion": conclusion}
        for name, status, conclusion in rows]}))


def _runs(*rows):
    return (200, json.dumps({"workflow_runs": [
        {"name": name, "status": status, "conclusion": conclusion}
        for name, status, conclusion in rows]}))


def t_merge_checks_are_per_repository():
    """Q-C: the seven on Epic-Jarvis are a floor; another repo uses ITS rules."""
    # 1. The owner's own repository: the seven are enforced and the branch-rules
    #    endpoint is never asked - no repository rules can lower the floor.
    fake = Routed([("/pulls/1116/merge", (200, json.dumps(
        {"merged": True, "sha": MERGED_SHA}))),
        ("/pulls/1116", (200, _pr_doc())),
        ("/check-runs", (200, _all_green_runs()))])
    _r, out = _run("github_merge_pr", fake)
    check("own repo: the seven required checks pass and the merge happens",
          out.get("ok") is True, out)
    check("own repo: branch rules are NOT read (the seven are the floor)",
          not any("/rules/branches/" in c["url"] for c in fake.calls),
          [c["url"] for c in fake.calls])
    # Case-insensitive, exactly as the ruling says.
    fake = Routed([("/pulls/1116/merge", (200, json.dumps(
        {"merged": True, "sha": MERGED_SHA}))),
        ("/pulls/1116", (200, _pr_doc())),
        ("/check-runs", (200, _all_green_runs()))])
    _r, out = _run("github_merge_pr", fake, args=_other_repo_merge_args(
        repo="Darknight11ish/epic-jarvis"))
    check("own repo matches case-insensitively, so the floor still applies",
          out.get("ok") is True
          and not any("/rules/branches/" in c["url"] for c in fake.calls), out)
    # A floor check that is MISSING still refuses, exactly as before.
    missing = _checks(("frontend", "completed", "success"),
                      ("backend", "completed", "success"),
                      ("backend-windows", "completed", "success"),
                      ("credential-manager", "completed", "success"),
                      ("powershell-5", "completed", "success"),
                      ("phone-unit-tests", "completed", "success"))
    fake = Routed([("/pulls/1116", (200, _pr_doc())),
                   ("/check-runs", missing)])
    _r, out = _run("github_merge_pr", fake)
    check("own repo: one of the seven absent refuses, with no PUT",
          out.get("ok") is False and "rust has not reported" in out.get("error", "")
          and not [c for c in fake.calls if c["method"] == "PUT"], out)

    # 2. Another repository whose own rules name required contexts: THOSE names
    #    are enforced, and the seven are not invented for it.
    rules = (200, json.dumps([{"type": "required_status_checks", "parameters": {
        "required_status_checks": [{"context": "alpha"}, {"context": "beta"}]}}]))
    fake = Routed([("/pulls/1116/merge", (200, json.dumps(
        {"merged": True, "sha": MERGED_SHA}))),
        ("/pulls/1116", (200, _pr_doc(
            head={"sha": HEAD_SHA, "ref": "feature/tray-icon",
                  "repo": {"full_name": "other-owner/other-repo"}}))),
        ("/rules/branches/main", rules),
        ("/check-runs", _checks(("alpha", "completed", "success"),
                                ("beta", "completed", "failure")))])
    _r, out = _run("github_merge_pr", fake, args=_other_repo_merge_args())
    check("other repo: a failing context from its own rules refuses",
          out.get("ok") is False and "beta finished as failure" in out.get("error", ""),
          out)
    check("... and nothing is merged", not [c for c in fake.calls
                                            if c["method"] == "PUT"], out)
    fake = Routed([("/pulls/1116/merge", (200, json.dumps(
        {"merged": True, "sha": MERGED_SHA}))),
        ("/pulls/1116", (200, _pr_doc(
            head={"sha": HEAD_SHA, "ref": "feature/tray-icon",
                  "repo": {"full_name": "other-owner/other-repo"}}))),
        ("/rules/branches/main", rules),
        ("/check-runs", _checks(("alpha", "completed", "success"),
                                ("beta", "completed", "success")))])
    _r, out = _run("github_merge_pr", fake, args=_other_repo_merge_args())
    check("other repo: every context of its own rules passing merges", 
          out.get("ok") is True, out)

    # 3. 200 [] (no named contexts) / 404 -> the commit's own checks decide:
    #    at least one, all completed, conclusion in success/neutral/skipped.
    for label, rules_answer in (("200 []", (200, "[]")), ("404", (404, "{}"))):
        fake = Routed(_other_repo_routes(
            rules=rules_answer,
            checks=_checks(("build", "completed", "success"),
                           ("lint", "completed", "neutral"),
                           ("docs", "completed", "skipped"))))
        _r, out = _run("github_merge_pr", fake, args=_other_repo_merge_args())
        check(f"other repo ({label}): its own passing checks let the merge go",
              out.get("ok") is True, out)
        fake = Routed(_other_repo_routes(
            rules=rules_answer, checks=_checks(("build", "completed", "failure"))))
        _r, out = _run("github_merge_pr", fake, args=_other_repo_merge_args())
        check(f"other repo ({label}): a failing check refuses",
              out.get("ok") is False and "did not finish cleanly"
              in out.get("error", ""), out)
    # No checks at all -> refused, never a silent merge.
    fake = Routed(_other_repo_routes(rules=(200, "[]"),
                                     checks=(200, json.dumps({"check_runs": []})),
                                     workflow=(200, json.dumps({"workflow_runs": []}))))
    _r, out = _run("github_merge_pr", fake, args=_other_repo_merge_args())
    check("other repo with no checks at all is refused",
          out.get("ok") is False and "found no checks" in out.get("error", ""), out)
    # The workflow-runs fallback is read when check-runs answers empty.
    fake = Routed(_other_repo_routes(
        rules=(200, "[]"),
        checks=(200, json.dumps({"check_runs": []})),
        workflow=_runs(("CI", "completed", "success"))))
    _r, out = _run("github_merge_pr", fake, args=_other_repo_merge_args())
    check("the workflow-runs fallback can satisfy the other-repo requirement",
          out.get("ok") is True, out)
    check("... and it asked GitHub for the runs of the CARDED commit",
          any(f"head_sha={HEAD_SHA}" in c["url"] for c in fake.calls),
          [c["url"] for c in fake.calls])
    # 4. 401/403 on the rules read: the EXACT refusal, no weaker fallback.
    exact = ("This GitHub token cannot read branch protection rules for this "
             "repository, so Atlas will not merge it")
    for status in (401, 403):
        fake = Routed(_other_repo_routes(rules=(status, "{}")))
        _r, out = _run("github_merge_pr", fake, args=_other_repo_merge_args())
        check(f"other repo: {status} on branch rules refuses, exactly as ruled",
              out.get("ok") is False and exact in out.get("error", ""), out)
        check(f"... {status}: nothing is merged and no weaker fallback runs",
              not [c for c in fake.calls if c["method"] == "PUT"], fake.calls)
    # 5. The pinned-head TOCTOU still wins over any of the new reads.
    moved = _other_repo_routes()
    moved[1] = ("/pulls/1116", (200, _pr_doc(
        head={"sha": "b" * 40, "ref": "feature/tray-icon",
              "repo": {"full_name": "other-owner/other-repo"}})))
    fake = Routed(moved)
    _r, out = _run("github_merge_pr", fake, args=_other_repo_merge_args())
    check("other repo: a mismatch with the carded head is refused before any "
          "rules read",
          out.get("ok") is False and "not the one there is to merge"
          in out.get("error", "")
          and not any("/rules/branches/" in c["url"] for c in fake.calls), out)


def _plan_limit_body(message=None):
    """GitHub's measured 2026-11-13 body for a rules read on a Free-plan repo.

    The live field test's 403 carried exactly
    "Upgrade to GitHub Pro or make this repository public to enable this
    feature." - a paid-feature refusal, NOT an auth refusal.
    """
    return json.dumps({
        "message": message if message is not None else
                   ("Upgrade to GitHub Pro or make this repository public to "
                    "enable this feature."),
        "documentation_url": "https://docs.github.com/rest/branches/rules",
        "status": "403"})


def t_merge_plan_limited_rules_are_no_rules():
    """The 2026-11-13 field test: a free-plan 403 is "no rules", not a refusal.

    On the live 0.2.448 install, `github_merge_pr` refused the owner-approved
    merge of `darknight11ish/jarvis-coding-field-test` PR #1 (head 75044fb,
    green ci, clean) with "This GitHub token cannot read branch protection rules
    for this repository ...". The rules endpoint had answered 403 "Upgrade to
    GitHub Pro or make this repository public to enable this feature." - the
    owner's plan has no branch rules for a private repository. That is the same
    fact as a 200 naming no required contexts, so the generic rule must decide.
    A 401, and a 403 with any other message, must still refuse exactly as ruled.
    """
    field_repo = "darknight11ish/jarvis-coding-field-test"
    # 1. The measured answer: the generic rule judges the commit's own check.
    fake = Routed(_other_repo_routes(
        rules=(403, _plan_limit_body()),
        checks=_checks(("ci", "completed", "success"))))
    _r, out = _run("github_merge_pr", fake,
                   args=_other_repo_merge_args(repo=field_repo))
    check("free-plan 403 on branch rules: the generic rule merges a green commit",
          out.get("ok") is True, out)
    check("... and the answer says plainly why the generic rule applied",
          "owner's plan does not include branch rules" in out.get("text", ""),
          out)
    check("... and no token refusal is printed",
          "cannot read branch protection rules" not in out.get("text", ""), out)

    # The generic rule is really JUDGING: a failing check refuses in its words,
    # not in the token refusal's.
    fake = Routed(_other_repo_routes(
        rules=(403, _plan_limit_body()),
        checks=_checks(("ci", "completed", "failure"))))
    _r, out = _run("github_merge_pr", fake,
                   args=_other_repo_merge_args(repo=field_repo))
    check("... a failing check refuses with the generic rule's own words",
          out.get("ok") is False
          and "did not finish cleanly" in out.get("error", "")
          and "cannot read branch protection rules" not in out.get("error", ""),
          out)
    check("... and nothing is merged",
          not [c for c in fake.calls if c["method"] == "PUT"], out)

    # Case-insensitive, and either documented phrase.
    for label, message in (
            ("lower case", "upgrade to github pro or make this repository "
                           "public to enable this feature."),
            ("public phrase only", "Make this repository public to use rules.")):
        fake = Routed(_other_repo_routes(
            rules=(403, _plan_limit_body(message)),
            checks=_checks(("ci", "completed", "success"))))
        _r, out = _run("github_merge_pr", fake,
                       args=_other_repo_merge_args(repo=field_repo))
        check(f"free-plan 403 ({label}) still reaches the generic rule",
              out.get("ok") is True, out)

    # 2. A REAL auth failure still refuses, with the exact ruled sentence.
    exact = ("This GitHub token cannot read branch protection rules for this "
             "repository, so Atlas will not merge it")
    for label, answer in (
            ("401 bad token", (401, json.dumps({
                "message": "Bad credentials", "status": "401"}))),
            ("403 unrelated message", (403, json.dumps({
                "message": "Resource not accessible by integration",
                "status": "403"}))),
            ("401 empty body", (401, "{}")),
            ("403 empty body", (403, "{}"))):
        fake = Routed(_other_repo_routes(rules=answer))
        _r, out = _run("github_merge_pr", fake,
                       args=_other_repo_merge_args(repo=field_repo))
        check(f"other repo: {label} still refuses, exactly as ruled",
              out.get("ok") is False and exact in out.get("error", ""), out)
        check(f"... {label}: nothing is merged and no PUT is sent",
              not [c for c in fake.calls if c["method"] == "PUT"], out)


def t_pr_scan_classifies_a_foreign_repo_with_its_own_checks():
    """Q-C read side: a foreign repo is judged by ITS checks, never Epic's seven.

    The field test drives merges from the cockpit's rows, so a green pull request
    in `darknight11ish/jarvis-coding-field-test` that printed "blocked - rust has
    not reported" would have stopped the operator merging a genuinely ready
    change. This drives the real tool through a fake transport: its own branch
    rules answer 404 (no named contexts), its one check-run passed, and the row
    must read merge-ready with no Epic check name in it. Under the old code the
    row was judged against REQUIRED_CHECKS and read blocked.
    """
    routes = [("/pulls?", (200, json.dumps([{
                   "number": 1116, "title": "Fix the tray icon",
                   "head": {"sha": HEAD_SHA}, "base": {"ref": "main"}}]))),
              ("/pulls/1116", (200, _pr_doc(head={
                   "sha": HEAD_SHA, "ref": "feature/tray-icon",
                   "repo": {"full_name": "other-owner/other-repo"}}))),
              ("/rules/branches/main", (404, "{}")),
              ("/commits/%s/check-runs" % HEAD_SHA,
               _checks(("ci", "completed", "success")))]
    fake = Routed(routes)
    _r, out = _run("github_pr_scan", fake,
                   args={"repo": "darknight11ish/jarvis-coding-field-test"})
    text = out.get("text", "")
    check("Q-C read side: a foreign repo's green pull request reads merge-ready",
          out.get("ok") is True and "merge-ready" in text
          and "blocked" not in text, out)
    check("... and the Epic seven are never named against a foreign repo",
          "rust" not in text and "phone-unit-tests" not in text, text)
    check("... because it read THAT repository's own rules",
          any("/rules/branches/main" in c["url"] for c in fake.calls),
          [c["url"] for c in fake.calls])


def t_ci_status_reads_five_runs_and_refuses_a_cut():
    """Q-G: per_page=5 only for github_ci_status, and a cut answer is spoken."""
    r = _card("github_ci_status")[0]
    check("the CI read asks for the newest FIVE runs only",
          all("per_page=5" in u for u in r.urls()
              if "/actions/runs" in u), r.urls())
    check("module constants: CI_PER_PAGE is 5 and PER_PAGE is still 20",
          GH.CI_PER_PAGE == 5 and GH.PER_PAGE == 20,
          (GH.CI_PER_PAGE, GH.PER_PAGE))
    other_urls = []
    other_urls += GH.plan_list({"scope": "pulls", "repo": "o/r"}).urls()
    other_urls += GH.plan_scan_prs({"repo": "o/r"}).urls()
    other_urls += GH.plan_pr_detail({"repo": "o/r", "number": "1"}).urls()
    check("no OTHER planner asked for five runs: the page sizes are unchanged",
          all("per_page=5" not in u for u in other_urls), other_urls)
    # No other planner's page size changed: the plain list still asks for 20.
    list_r = GH.plan_list({"scope": "pulls", "repo": "o/r"})
    check("every other read keeps the normal page size", 
          all("per_page=20" in u for u in list_r.urls()), list_r.urls())
    # A REAL cut at the READ LAYER (2026-11-11 adversarial review): the
    # transport sends more than MAX_BYTES, so the text the tool receives carries
    # the marker the CAP added - never one the test typed. Before the fix the
    # read stopped at MAX_BYTES and returned an unparseable prefix with no
    # marker, and this exact case came out as "GitHub answered without saying
    # anything about CI" about an answer Atlas had itself truncated.
    import io

    class _Overlong:
        def __init__(self, body):
            self.status = 200
            self.headers = {}
            self._body = io.BytesIO(body)

        def read(self, size=-1):
            return self._body.read(size)

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

    class _Opener:
        def open(self, _req, timeout=None):
            return _Overlong(b"not json " + b" " * (GH.MAX_READ_BYTES + 64))

    real_build = GH.urllib.request.build_opener
    GH.urllib.request.build_opener = lambda *_a, **_k: _Opener()
    try:
        status, cut_text, _headers = GH._default_fetch_full(
            "GET", GH.GITHUB_API + "/rate_limit", headers={})
    finally:
        GH.urllib.request.build_opener = real_build
    check("the READ LAYER marks a really oversized answer as cut",
          status == 200 and cut_text.endswith(GH.CUT_MARKER), (status, cut_text[-80:]))
    _r, out = _run("github_ci_status", Fake(200, cut_text))
    text = out.get("text", "")
    check("a REALLY cut CI answer is refused in plain words",
          "longer than Atlas reads in one go" in text
          and "will not guess" in text, out)
    check("... and it never says GitHub answered nothing",
          "answered without saying anything about CI" not in text, out)
    check("the 8 MiB read cap, 200 KB answer cap and five-run page are set",
          GH.MAX_READ_BYTES == 8 * 1024 * 1024 and GH.MAX_BYTES == 200_000
          and GH.CI_PER_PAGE == 5,
          (GH.MAX_READ_BYTES, GH.MAX_BYTES, GH.CI_PER_PAGE))


def t_list_takes_a_state_filter_and_reads_issues():
    """2026-11-14: `github_list` reads issues (already a scope) and takes a state.

    The state filter is a closed set of three names, checked before an address is
    built, so the model can ask for open, closed or all but cannot append a query
    of its own. An empty state still means "open", so every older caller reads
    exactly what it read before, and a state on `repos`/`runs` is REFUSED rather
    than silently ignored - a dropped filter would return a list the caller did
    not ask for and read as though it had been honoured. The restriction set is
    untouched: still one GET, still `PER_PAGE` rows, still the read action.
    """
    repo = "darknight11ish/Epic-Jarvis"
    base = GH.GITHUB_API + "/repos/" + repo
    check("issues is one of the closed scopes (it was already a list)",
          "issues" in GH.SCOPES, GH.SCOPES)
    check("the state filter is a closed set of three names",
          GH.STATES == ("open", "closed", "all"), GH.STATES)
    r = GH.plan_list({"scope": "pulls", "repo": repo})
    check("no state means open, exactly as before",
          r.urls() == (base + f"/pulls?state=open&per_page={GH.PER_PAGE}",),
          r.urls())
    check("... and it is still ONE GET under the read action",
          len(r.steps) == 1 and r.steps[0].method == "GET"
          and r.action == GH.ACTION_INSPECT and r.body is None,
          (r.steps, r.action, r.body))
    for state in ("open", "closed", "all"):
        for scope in ("pulls", "issues"):
            r = GH.plan_list({"scope": scope, "repo": repo, "state": state})
            check(f"{scope}/{state}: the address carries exactly that state",
                  r.urls() == (base + f"/{scope}?state={state}&per_page=20",),
                  r.urls())
    r = GH.plan_list({"scope": "issues", "repo": repo, "state": "CLOSED"})
    check("the state name is matched case-insensitively",
          "state=closed" in r.urls()[0], r.urls())
    # A value outside the three is refused BEFORE an address exists, so a model
    # can never turn the filter into a query of its own.
    refused = 0
    for bad in ("merged", "open&per_page=999", "open,closed", "0", "OPEN NOW"):
        try:
            GH.plan_list({"scope": "pulls", "repo": repo, "state": bad})
        except GH.GitHubError:
            refused += 1
    check("every state outside the three is refused", refused == 5, refused)
    # A state on a scope that has none is refused, not silently dropped.
    for scope in ("repos", "runs"):
        try:
            GH.plan_list({"scope": scope, "repo": repo, "state": "closed"})
        except GH.GitHubError:
            continue
        check(f"a state on {scope} is refused rather than ignored", False)
        return
    check("a state on repos/runs is refused rather than ignored", True)

    # The tool the model reads offers the same closed set, and does not require it.
    fn = AG.TOOLS["github_list"].schema()["function"]
    props = fn["parameters"]["properties"]
    check("the tool offers `state` as the same three names",
          props["state"]["enum"] == ["open", "closed", "all"], props.get("state"))
    check("... it is optional", "state" not in fn["parameters"]["required"],
          fn["parameters"]["required"])
    check("... and its note says it is for pulls/issues only",
          "pulls" in props["state"]["description"]
          and "issues" in props["state"]["description"],
          props["state"]["description"])
    check("the tool description names the state filter",
          "closed" in fn["description"] and "issues" in fn["description"],
          fn["description"][:200])

    # The ANSWER says the state that was really asked for, not always "open".
    with _Token():
        r, card = AG.TOOLS["github_list"].prepare(
            {"scope": "pulls", "repo": repo, "state": "closed"})
    check("the card names the state it will read", "closed pull requests" in card,
          card)
    out = _run_request(r, Fake(200, "[]"))
    check("an empty closed read says there are no CLOSED pull requests",
          "no closed pull requests" in out.get("text", ""), out)
    listed = json.dumps([{"number": 5, "title": "The tray icon stays"},
                         {"number": 6, "title": "A pull request",
                          "pull_request": {}}])
    r = GH.plan_list({"scope": "issues", "repo": repo, "state": "all"})
    out = _run_request(r, Fake(200, listed))
    text = out.get("text", "")
    check("an all-states issue read says so, and still filters pull requests out",
          "1 open and closed issue(s)" in text and "#5" in text
          and "#6" not in text, text)


def _changed_file(name, patch=None, *, additions=3, deletions=1):
    """One entry of GitHub's changed-files answer, with or without its patch."""
    item = {"filename": name, "status": "modified",
            "additions": additions, "deletions": deletions}
    if patch is not None:
        item["patch"] = patch
    return item


def _detail_routes(files_answer, *, pr_total=None, **extra):
    """The five fixed pr_detail reads, with the changed-files answer chosen.

    Any extra route comes FIRST, so a test can answer one page size differently
    (the retry after a cut) without the broader files needle swallowing it -
    `Routed` is first-match-wins.
    """
    doc = {"changed_files": pr_total} if pr_total is not None else {}
    routes = list(extra.get("routes", ()))
    routes.extend([
        ("/pulls/1116/commits", (200, "[]")),
        ("/issues/1116/comments", (200, "[]")),
        ("/pulls/1116/reviews", (200, "[]")),
        ("/pulls/1116/files", files_answer),
        ("/pulls/1116", (200, _pr_doc(**doc))),
    ])
    return routes


def t_pr_detail_shows_the_real_diff_bounded():
    """2026-11-14 item 2: the REAL unified diff, at most 20 files and 60,000 chars.

    GitHub's files answer carries each text file's `patch` - the unified diff.
    The answer now shows those hunks instead of only counting them, wrapped in
    the one sanitizer's data delimiters (a diff is full of text a PR author
    chose). It is bounded: a patch too big for the room left is CUT and marked,
    a file GitHub sends no patch for is NAMED, and every reason anything is
    missing is in ONE line at the end.
    """
    check("the two bounds are the ones documented",
          GH.MAX_DIFF_FILES == 20 and GH.MAX_DIFF_CHARS == 60_000,
          (GH.MAX_DIFF_FILES, GH.MAX_DIFF_CHARS))
    patch_a = "@@ -1,3 +1,4 @@\n line one\n+added line\n line two\n line three"
    patch_b = "@@ -7 +7,2 @@\n-removed\n+replaced\n+and one more"
    files = json.dumps([_changed_file("backend/app.py", patch_a),
                        _changed_file("README.md", patch_b),
                        _changed_file("logo.png")])          # no patch: binary
    fake = Routed(_detail_routes((200, files)))
    _r, out = _run("github_pr_detail", fake)
    text = out.get("text", "")
    check("the full read still answers", out.get("ok") is True, out)
    check("every read it makes is still a GET", set(fake.methods()) == {"GET"},
          fake.methods())
    check("the REAL diff is in the answer, file by file",
          "diff --git a/backend/app.py b/backend/app.py" in text
          and "+added line" in text and "-removed" in text
          and "+and one more" in text, text[text.find("Diff"):][:400])
    check("... and it is fetched text, inside the data delimiters",
          GH.GITHUB_TEXT_BEGINS in text and GH.GITHUB_TEXT_ENDS in text,
          text[text.find("Diff"):][:200])
    check("the changed-files count is the pull request's own 3",
          "Changed files (3):" in text, text[text.find("Changed files"):][:120])
    check("a file GitHub sends no patch for is named, never dropped silently",
          "1 file(s) GitHub sends no diff text for" in text, text[-400:])
    check("... and the left-out line says which file count is missing",
          "Left out of this diff:" in text and "logo.png" in text, text[-400:])

    # A patch bigger than the whole budget is CUT at the cap, marked, and the
    # section really stays inside MAX_DIFF_CHARS.
    big = "@@ -1 +1 @@\n" + ("+" + "a" * 79 + "\n") * 1250
    files = json.dumps([_changed_file("huge.txt", big, additions=1250,
                                      deletions=1)])
    fake = Routed(_detail_routes((200, files)))
    _r, out = _run("github_pr_detail", fake)
    text = out.get("text", "")
    start = text.find("Diff (at most")
    end = text.find("\nCommits (", start)
    section = text[start:end if end > 0 else len(text)]
    check("a patch over the budget is cut and says where",
          "(cut here)" in section, section[-120:])
    check(f"the diff section stays inside MAX_DIFF_CHARS ({len(section)})",
          len(section) <= GH.MAX_DIFF_CHARS + 600, (len(section),
                                                    GH.MAX_DIFF_CHARS))


def t_pr_detail_never_reports_zero_files_for_a_cut_page():
    """2026-11-14 field test: PR #1261 (61 files) read as "Changed files (0)".

    Measured with `gh` on that pull request: **61 files, and the files answer is
    481 KB** - GitHub puts every file's `patch` in it. The read layer stops at
    MAX_BYTES (200,000) and marks the answer cut; a cut answer cannot be parsed,
    and `_read` used to return it as "no document, no error", so `files` became
    an empty list and the count came from its length.

    The fix is pinned here with a REAL cut answer (`_capped_text`, the same
    function the socket layer uses - the marker is never typed by this test):
    the count comes from the pull request itself, the page is retried smaller,
    and the real list AND the real diff still reach the model.
    """
    cut = GH._capped_text(b"[" + b"x" * (GH.MAX_READ_BYTES + 1))
    check("the fixture really is a cut answer, not a typed marker",
          cut.endswith(GH.CUT_MARKER) and "x" in cut, cut[-60:])
    ten = [_changed_file(f"src/file{i}.py",
                         f"@@ -1 +1 @@\n-old line {i}\n+new line {i}")
           for i in range(10)]
    routes = _detail_routes((200, cut), pr_total=61,
                            routes=[("per_page=10", (200, json.dumps(ten)))])
    fake = Routed(routes)
    _r, out = _run("github_pr_detail", fake)
    text = out.get("text", "")
    check("a cut files page does not refuse the whole read", out.get("ok") is True,
          out)
    check("the count is the pull request's 61, never the rows that parsed",
          "Changed files (61" in text and "Changed files (0" not in text,
          text[text.find("Changed files"):][:200])
    check("... and the answer says only the first 10 were read",
          "the first 10 were read" in text,
          text[text.find("Changed files"):][:200])
    check("the cut page was retried with a SMALLER page, twice asked",
          any("per_page=20" in u for u in fake.urls())
          and any("per_page=10" in u for u in fake.urls()), fake.urls())
    check("the REAL file list came back", "src/file0.py" in text
          and "src/file9.py" in text, text[text.find("Changed files"):][:400])
    check("... and so did the REAL diff of it",
          "diff --git a/src/file0.py b/src/file0.py" in text
          and "+new line 0" in text, text[text.find("Diff"):][:300])
    check("the 51 files that were never read are named in one line",
          "Left out of this diff: 51 more changed file(s) not read "
          "(the pull request has 61)" in text, text[-300:])
    check("every request the retry made is still a GET under api.github.com",
          set(fake.methods()) == {"GET"}
          and all(u.startswith(GH.GITHUB_API + "/") for u in fake.urls()),
          fake.urls())


def t_ci_status_names_the_failing_checks_and_one_log_excerpt():
    """2026-11-14 item 3: name the failing checks, plus ONE bounded log excerpt.

    Before this, a failed run only said "it failed". Now the run's own jobs are
    one extra fixed GET (made only when the newest run failed), every failed
    check is named, and ONE excerpt of the FIRST failing check's log is shown -
    through the same `_job_log` read the fix flow uses: the 302 is read, never
    followed, and the signed address is fetched with NO Authorization header.
    """
    run = {"id": 4242, "name": "CI", "status": "completed",
           "conclusion": "failure", "head_branch": "main", "head_sha": HEAD_SHA}
    jobs = {"jobs": [
        {"id": 11, "name": "rust", "status": "completed",
         "conclusion": "failure"},
        {"id": 12, "name": "frontend", "status": "completed",
         "conclusion": "failure"},
        {"id": 13, "name": "backend", "status": "completed",
         "conclusion": "success"},
        {"id": 14, "name": "phone-unit-tests", "status": "in_progress",
         "conclusion": None}]}
    tail = "error[E0308]: mismatched types\n  --> src/main.rs:3:5\nFAILED"
    log = FakeLog(text=tail)
    fake = Routed([("/actions/runs/4242/jobs", (200, json.dumps(jobs))),
                   ("/actions/runs", (200, json.dumps(
                       {"workflow_runs": [run]})))])
    with _Token():
        r = GH.plan_ci({"repo": "darknight11ish/Epic-Jarvis", "branch": "main"})
        out = GH.run(r, fetch=fake, approved=True, log=log)
    text = out.get("text", "")
    check("the failed run is still reported as failed", "failed" in text, text)
    all_checks = text[text.find("failing check"):]
    check("every FAILED check is named, with its conclusion",
          "rust: failure" in all_checks and "frontend: failure" in all_checks,
          all_checks[:300])
    check("a passing check is not called failing",
          "backend: success" not in all_checks
          and "phone-unit-tests" not in all_checks, all_checks[:300])
    check("the answer says how many failed", "2 failing check(s):"
          in text, text[:300])
    check("ONE bounded excerpt of the first failing check's log is shown",
          "The end of rust's log" in text and "error[E0308]: mismatched types"
          in text, text[-400:])
    check("the excerpt is the TAIL and stays inside MAX_LOG_CHARS",
          "FAILED" in text
          and len(text) < GH.MAX_LOG_CHARS + 2_000, len(text))
    check("the jobs read is one fixed page under the run's own id",
          any("/actions/runs/4242/jobs?per_page=" in u for u in fake.urls()),
          fake.urls())
    job_log_calls = [c for c in log.calls]
    check("the token is sent to the log address, never to the signed one",
          TOKEN in job_log_calls[0]["headers"].get("Authorization", "")
          and "Authorization" not in job_log_calls[1]["headers"],
          [{k: v for k, v in c["headers"].items()
            if k.lower() == "authorization"} for c in job_log_calls])

    # A successful run costs NO extra request: there is nothing failing to name.
    fake = Routed([("/actions/runs", (200, json.dumps(
        {"workflow_runs": [dict(run, conclusion="success")]})))])
    with _Token():
        out = GH.run(GH.plan_ci({"repo": "darknight11ish/Epic-Jarvis"}),
                     fetch=fake, approved=True, log=FakeLog())
    check("a green run says it passed and reads no jobs at all",
          "passed" in out.get("text", "") and len(fake.after_target()) == 1,
          (out, fake.urls()))

    # The jobs read failing is said plainly, and points at the fix flow.
    fake = Routed([("/actions/runs/4242/jobs", (403, "{}")),
                   ("/actions/runs", (200, json.dumps(
                       {"workflow_runs": [run]})))])
    out = _run_request(r, fake, log=FakeLog())
    text = out.get("text", "")
    check("a jobs read that fails is said in plain words, not guessed at",
          "could not name the failing checks" in text, text[:400])
    check("... and it points at the fix flow that can show the evidence",
          "fix and push" in text, text[-300:])


def t_one_renderer_answers_both_ci_questions():
    """The owner's ruling Q2 of 2026-11-15: ONE renderer answers both questions.

    `github_ci_status` is asked about a branch (one run list) and about a pull
    request (its head commit's checks AND runs), and both mean the same thing to
    the reader: which checks are red, and which are still running. They used to
    be two functions, `_ci_words` and `_pr_ci_words`, and two functions
    answering one question is how two answers drift apart. This proves there is
    now ONE: the module defines exactly one CI-word renderer, BOTH call sites
    really go through it (a stand-in that answers a sentinel is what BOTH
    questions answer back), the same evidence produces the same sentence
    character for character, and the one failing-detail renderer names the red
    checks for both.
    """
    # 1. The source itself: ONE renderer, and the second is not merely unused.
    tree = ast.parse(Path(GH.__file__).read_text(encoding="utf-8"))
    renderers = sorted(n.name for n in ast.walk(tree)
                       if isinstance(n, ast.FunctionDef) and "ci_words" in n.name)
    check("the module defines exactly ONE CI renderer",
          renderers == ["_ci_words"], renderers)
    check("the second CI renderer is gone, not just unreached",
          not hasattr(GH, "_pr_ci_words"),
          [n for n in dir(GH) if "ci_words" in n])

    branch_r = GH.plan_ci({"repo": "darknight11ish/Epic-Jarvis", "branch": "main"})
    pr_r = GH.plan_ci({"repo": "darknight11ish/Epic-Jarvis", "pr": "1263"})
    pr_who = f"pull request #{pr_r.number} in {pr_r.repo}"
    green = json.dumps({"workflow_runs": [
        {"name": "CI", "status": "completed", "conclusion": "success",
         "head_branch": "feature/x"}]})
    no_runs = json.dumps({"workflow_runs": []})
    no_checks = (200, json.dumps({"check_runs": []}))
    red_checks = (200, json.dumps({"check_runs": [
        {"name": "audit", "status": "completed", "conclusion": "failure"}]}))

    def branch_fake(runs):
        return Routed([("/actions/runs", (200, runs))])

    def pr_fake(runs, checks=no_checks):
        # The pull request form also reads the head commit's commit STATUSES
        # (ruling 5.2, 2026-11-20) after the plan's three reads. An empty,
        # readable answer keeps those cases about the check runs they model.
        return Routed([("/pulls/1263", (200, _pr_doc(number=1263))),
                       ("/check-runs", checks),
                       (f"/commits/{HEAD_SHA}/status",
                        (200, json.dumps({"statuses": []}))),
                       ("/actions/runs", (200, runs))])

    # 2. BOTH call sites go through the one function: a stand-in that answers a
    #    sentinel is what BOTH questions answer back. The pull request case is a
    #    RED check, deliberately: the old `_pr_ci_words` only ever reached
    #    `_ci_words` when a commit had no check runs and nothing red, so a case
    #    it did NOT share is the one that proves the call site itself changed.
    real, calls = GH._ci_words, []

    def stand_in(*args, **kwargs):
        calls.append((args, kwargs))
        return "ONE RENDERER"

    GH._ci_words = stand_in
    try:
        branch_out = _run_request(branch_r, branch_fake(green))
        pr_out = _run_request(pr_r, pr_fake(no_runs, red_checks))
    finally:
        GH._ci_words = real
    check("the branch question is answered by the one renderer",
          branch_out.get("text") == "ONE RENDERER", branch_out)
    check("the pull request question is answered by the SAME one",
          pr_out.get("text") == "ONE RENDERER", pr_out)
    check("... the branch call hands it nothing but the run list",
          len(calls) == 2 and calls[0][1] == {}, calls)
    check("... and the pull request call hands it the head commit's checks and "
          "the subject its sentences name",
          len(calls) == 2
          and calls[1][1].get("checks_doc") == {"check_runs": [
              {"name": "audit", "status": "completed", "conclusion": "failure"}]}
          and calls[1][1].get("who") == pr_who,
          calls[1][1] if len(calls) > 1 else calls)

    # 3. The same evidence, asked both ways, is the SAME sentence - character
    #    for character - because there is one place that sentence is written.
    for label, runs in (("a green run", green), ("no run at all", no_runs)):
        branch_out = _run_request(branch_r, branch_fake(runs))
        pr_out = _run_request(pr_r, pr_fake(runs))
        check(f"with no check runs and {label}, both questions say the SAME thing",
              branch_out.get("text") == pr_out.get("text")
              and bool(branch_out.get("text")), (branch_out, pr_out))

    # 4. ONE renderer names the red checks too: `_ci_failed_lines` is what the
    #    branch form's "failed" and the pull request form's "NOT all green" both
    #    go through, so a failing check cannot be named one way in one place and
    #    another way in the other.
    red_run = json.dumps({"workflow_runs": [
        {"id": 4242, "name": "CI", "status": "completed",
         "conclusion": "failure", "head_branch": "main"}]})
    headlines, real_lines = [], GH._ci_failed_lines

    def counting(headline, evidence):
        headlines.append(headline)
        return real_lines(headline, evidence)

    GH._ci_failed_lines = counting
    try:
        branch_out = _run_request(
            branch_r, Routed([
                ("/actions/runs/4242/jobs", (200, json.dumps({"jobs": [
                    {"id": 11, "name": "CI", "status": "completed",
                     "conclusion": "failure"}]}))),
                ("/actions/runs", (200, red_run))]),
            log=FakeLog())
        pr_out = _run_request(pr_r, pr_fake(no_runs, red_checks))
    finally:
        GH._ci_failed_lines = real_lines
    check("the one failing-detail renderer serves BOTH questions",
          headlines == ["The newest CI run (CI on main) failed.",
                        f"The checks on {pr_who} are NOT all green."], headlines)
    check("... and each answer names its own red check",
          "CI: failure" in branch_out.get("text", "")
          and "audit: failure" in pr_out.get("text", ""), (branch_out, pr_out))


# --------------------------------------------------------------------------
#   Ruling 5.2 (2026-11-22): the CI answer carries the run id, and a re-run can
#   be named by (pull request, check)
# --------------------------------------------------------------------------

#: The workflow run the `face-shots` check belongs to, and the attempt GitHub
#: reports for it. Distinctive numbers, so "the id is in the answer" cannot pass
#: on a job id or a check id that happens to be nearby.
FACE_SHOTS_RUN = "4242"
FACE_SHOTS_ATTEMPT = 2


def _check_row_doc(index, name, conclusion, run_id):
    """ONE check run as GitHub sends it: a job's check, with its run's address."""
    return {"id": 9000 + index, "name": name, "status": "completed",
            "conclusion": conclusion,
            "details_url": "https://github.com/darknight11ish/Epic-Jarvis/"
                           f"actions/runs/{run_id}/job/{500 + index}"}


def _checks_answer(rows):
    return json.dumps({"total_count": len(rows), "check_runs": rows})


def _run_doc_doc(run_id, name="face-shots", conclusion="failure", attempt=1,
                 head_branch="fix/face-shots"):
    """ONE workflow run as GitHub sends it - with its id and attempt."""
    return {"id": int(run_id), "name": name, "status": "completed",
            "conclusion": conclusion, "run_attempt": attempt,
            "head_branch": head_branch, "head_sha": HEAD_SHA}


def _runs_answer(*runs):
    return json.dumps({"total_count": len(runs), "workflow_runs": list(runs)})


def _face_shots_fake(*, checks=None, runs=None):
    """A fake GitHub for pull request #1471 with one face-shots run in it."""
    return Routed([
        ("/pulls/1471", (200, _pr_doc(number=1471))),
        ("/check-runs", (200, checks or _checks_answer(
            [_check_row_doc(1, "face-shots", "failure", FACE_SHOTS_RUN)]))),
        (f"/commits/{HEAD_SHA}/status", (200, json.dumps({"statuses": []}))),
        ("/actions/runs", (200, runs or _runs_answer(
            _run_doc_doc(FACE_SHOTS_RUN, attempt=FACE_SHOTS_ATTEMPT)))),
    ])


def t_ci_status_carries_the_run_id_and_the_check_name():
    """Ruling 5.2 (2026-11-22): the CI answer names the run a re-run needs.

    Measured live: the owner asked for the face-shots check on PR 1471 to be run
    again, and the model had no read that returned a run id, so it looped for
    about 48 seconds and gave up. `github_ci_status` now prints the workflow
    run's id and attempt beside the failing check, names every run on a pull
    request's head commit, and names the newest run's own id on a branch read.
    The sentences it already had are not touched beyond that.
    """
    out = _run_request(GH.plan_ci({"repo": GH.OWN_REPO, "pr": "1471"}),
                       _face_shots_fake())
    text = out.get("text", "")
    check("ci_status(pr): the failing check is still named with its result",
          "face-shots: failure" in text, text)
    check("ci_status(pr): ... and the check line now carries its run id and attempt",
          f"face-shots: failure (run {FACE_SHOTS_RUN}, attempt "
          f"{FACE_SHOTS_ATTEMPT})" in text, text)
    check("ci_status(pr): every run id on that commit is named, with its name",
          f"The workflow run id(s) on that commit: face-shots (run "
          f"{FACE_SHOTS_RUN}, attempt {FACE_SHOTS_ATTEMPT})." in text, text)
    check("ci_status(pr): the answer it already gave is still there",
          "are NOT all green" in text and "1 failing check(s)" in text, text)

    # A commit whose RUN is red and whose check-runs answer is empty: the red run
    # row names its own id too, so the fact does not depend on check runs.
    fake = Routed([
        ("/pulls/1471", (200, _pr_doc(number=1471))),
        ("/check-runs", (200, json.dumps({"check_runs": []}))),
        (f"/commits/{HEAD_SHA}/status", (200, json.dumps({"statuses": []}))),
        (f"/actions/runs/{FACE_SHOTS_RUN}/jobs",
         (200, json.dumps({"jobs": []}))),
        ("/actions/runs", (200, _runs_answer(
            _run_doc_doc(FACE_SHOTS_RUN, attempt=FACE_SHOTS_ATTEMPT)))),
    ])
    out = _run_request(GH.plan_ci({"repo": GH.OWN_REPO, "pr": "1471"}), fake)
    text = out.get("text", "")
    check("ci_status(pr): a red WORKFLOW RUN names its own id and attempt",
          f"face-shots: failure (run {FACE_SHOTS_RUN}, attempt "
          f"{FACE_SHOTS_ATTEMPT})" in text, text)

    # A branch read is about ONE newest run over time, so it names that run's id.
    fake = Routed([("/actions/runs", (200, _runs_answer(
        _run_doc_doc(FACE_SHOTS_RUN, conclusion="success", attempt=3,
                     head_branch="main"))))])
    out = _run_request(GH.plan_ci({"repo": GH.OWN_REPO, "branch": "main"}), fake)
    text = out.get("text", "")
    check("ci_status(branch): the newest run's id and attempt are named",
          f"The newest run's id is {FACE_SHOTS_RUN} (attempt 3)." in text, text)
    check("ci_status(branch): the sentence it already gave is untouched",
          "The newest CI run (face-shots on main) passed." in text, text)

    # A run GitHub gave no id for adds no id line at all - never an invented one.
    fake = Routed([("/actions/runs", (200, _runs_answer(
        {"name": "face-shots", "status": "completed", "conclusion": "success",
         "head_branch": "main"})))])
    out = _run_request(GH.plan_ci({"repo": GH.OWN_REPO, "branch": "main"}), fake)
    check("ci_status: no run id from GitHub means no invented id in the answer",
          "run's id is" not in out.get("text", ""), out.get("text", ""))


def t_rerun_resolves_a_check_name_to_the_run_it_belongs_to():
    """Ruling 5.2 (2026-11-22): `(pr, check)` is a run id, resolved internally.

    The live failure behind it: "Rerun the face-shots check on PR 1471" was
    impossible for the model - the tool needed a run id and no read returned one.
    Now the tool accepts the pull request and the check name, reads that pull
    request's head-commit check runs, and builds the SAME one POST with the id it
    found. The card has to name both, because that is what a person approves.
    """
    fake = _face_shots_fake(
        checks=_checks_answer([
            _check_row_doc(1, "face-shots (1/2)", "failure", FACE_SHOTS_RUN),
            _check_row_doc(2, "face-shots (2/2)", "failure", FACE_SHOTS_RUN)]),
        runs=_runs_answer(_run_doc_doc(FACE_SHOTS_RUN,
                                       attempt=FACE_SHOTS_ATTEMPT)))
    with _Token():
        r = GH.plan_rerun({"repo": GH.OWN_REPO, "pr": "1471",
                           "check": "face-shots"}, fetch=fake)
    card = GH.describe(r)
    urls = r.urls()
    check("rerun(pr, check): it is still the github_rerun_workflow action",
          r.action == GH.ACTION_RERUN and r.action in GH.ACTIONS, r.action)
    check("rerun(pr, check): ... at the same ask tier, never a new gate action",
          GH.tier_for_action(r.action) == "ask", GH.tier_for_action(r.action))
    check("rerun(pr, check): ONE POST, to the resolved run's rerun address",
          len(r.steps) == 1 and r.steps[0].method == "POST"
          and urls == (GH.GITHUB_API + f"/repos/{GH.OWN_REPO}/actions/runs/"
                                      f"{FACE_SHOTS_RUN}/rerun",),
          (urls, [s.method for s in r.steps]))
    check("rerun(pr, check): a matrix leg resolves to the RUN, not to a job",
          FACE_SHOTS_RUN in urls[0] and "/job/" not in urls[0], urls)
    check("rerun(pr, check): the card names the check it resolved",
          '"face-shots"' in card, card)
    check("rerun(pr, check): ... and the run id it will re-run",
          f"workflow run {FACE_SHOTS_RUN}" in card
          and f"actions/runs/{FACE_SHOTS_RUN}/rerun" in card, card)
    check("rerun(pr, check): ... and still says what changes and who decides",
          "no code" in card and "This asks you first" in card, card[-400:])
    check("rerun(pr, check): planning sent only GETs - nothing written before "
          "the card", fake.writes() == [], fake.writes())
    check("rerun(pr, check): the Request records the resolved check and run",
          r.check.startswith("face-shots") and r.number == FACE_SHOTS_RUN,
          (r.check, r.number))
    check("rerun(pr, check): ... and the card shows BOTH the name asked for and "
          "GitHub's own name for it",
          '"face-shots"' in card and f'GitHub: "face-shots (' in card, card)

    # The MODEL can actually reach it: run_id is no longer required, and both new
    # arguments are in the schema the model is sent.
    params = AG.TOOLS["github_rerun_workflow"].parameters
    check("the model can call it with pr + check - run_id is not required",
          params.get("required") == ["repo"]
          and {"pr", "check"} <= set(params.get("properties") or {}), params)
    check("... and the tool's own words say the check form exists",
          "check" in AG.TOOLS["github_rerun_workflow"].description.lower()
          and "pull request number" in
          AG.TOOLS["github_rerun_workflow"].description.lower(),
          AG.TOOLS["github_rerun_workflow"].description[:400])

    # And the approved run really sends exactly that ONE POST.
    ran = _run_request(r, fake)
    posts = [c for c in fake.calls if c["method"] == "POST"]
    check("rerun(pr, check): approving it sends exactly ONE re-run POST",
          ran.get("ok") is True and len(posts) == 1
          and posts[0]["url"].endswith(f"/runs/{FACE_SHOTS_RUN}/rerun"), (ran, posts))
    check("rerun(pr, check): the answer is the re-run sentence, unchanged",
          "GitHub accepted the re-run" in ran.get("text", ""), ran)


def t_rerun_by_check_refuses_an_unknown_check_in_one_sentence():
    """No check by that name: ONE plain sentence that says what was looked for."""
    fake = _face_shots_fake()
    with _Token():
        try:
            GH.plan_rerun({"repo": GH.OWN_REPO, "pr": "1471",
                           "check": "docs-lint"}, fetch=fake)
        except GH.GitHubError as exc:
            said = str(exc)
        else:
            said = ""
    check("rerun(pr, check): an unknown check is refused, not carded", bool(said),
          said)
    check("rerun(pr, check): the refusal names the check, the pull request and "
          "the repository",
          '"docs-lint"' in said and "#1471" in said and GH.OWN_REPO in said, said)
    check("rerun(pr, check): ... it says nothing was re-run",
          "nothing was re-run" in said, said)
    check("rerun(pr, check): ... and it is ONE sentence",
          said.count(".") == 1, said)
    check("rerun(pr, check): no card was built and nothing was written",
          fake.writes() == [], fake.writes())


def t_rerun_by_check_refuses_an_ambiguous_name_and_prefers_the_red_check():
    """Several runs match: refuse in ONE sentence - unless one of them failed.

    "Prefer the failing check" is the ruling's own rule, and it is what the
    question means after a red CI answer. When two runs BOTH hold a red check by
    that name there is no answer Atlas can pick for the owner, so it refuses and
    prints the candidates.
    """
    rows = [_check_row_doc(1, "face-shots", "failure", "4242"),
            _check_row_doc(2, "face-shots", "failure", "4243")]
    runs = _runs_answer(_run_doc_doc("4242", attempt=1),
                        _run_doc_doc("4243", name="Atlas client", attempt=2))
    fake = _face_shots_fake(checks=_checks_answer(rows), runs=runs)
    with _Token():
        try:
            GH.plan_rerun({"repo": GH.OWN_REPO, "pr": "1471",
                           "check": "face-shots"}, fetch=fake)
        except GH.GitHubError as exc:
            said = str(exc)
        else:
            said = ""
    check("rerun(pr, check): two runs with that check are refused, not guessed",
          bool(said), said)
    check("rerun(pr, check): the refusal names BOTH run ids it found",
          "4242" in said and "4243" in said, said)
    check("rerun(pr, check): ... says it cannot tell which one and that nothing "
          "was re-run", "cannot tell which one" in said
          and "nothing was re-run" in said, said)
    check("rerun(pr, check): ... and offers the way out, the run id itself",
          "run id" in said, said)
    check("rerun(pr, check): an ambiguous name sends no write at all",
          fake.writes() == [], fake.writes())

    # ONE red and one green by the same name is NOT ambiguous: the red one wins.
    rows = [_check_row_doc(1, "face-shots", "failure", "4242"),
            _check_row_doc(2, "face-shots", "success", "4243")]
    fake = _face_shots_fake(checks=_checks_answer(rows), runs=runs)
    with _Token():
        r = GH.plan_rerun({"repo": GH.OWN_REPO, "pr": "1471",
                           "check": "face-shots"}, fetch=fake)
    check("rerun(pr, check): a red match is preferred over a passing one",
          r.urls() == (GH.GITHUB_API + f"/repos/{GH.OWN_REPO}/actions/runs/4242"
                                      f"/rerun",), r.urls())


def t_rerun_still_takes_an_explicit_run_id():
    """The form that already existed is unchanged: same card, same one POST."""
    r = GH.plan_rerun({"repo": GH.OWN_REPO, "run_id": "123456"})
    card = GH.describe(r)
    check("rerun(run_id): exactly ONE POST to that run's rerun address",
          len(r.steps) == 1 and r.steps[0].method == "POST"
          and r.urls() == (GH.GITHUB_API + f"/repos/{GH.OWN_REPO}/actions/runs/"
                                          f"123456/rerun",), r.urls())
    check("rerun(run_id): the card is the one it always was",
          "workflow run 123456" in card and "Pull request:" not in card,
          card)
    check("rerun(run_id): a request built this way resolves no check at all",
          r.check == "", r.check)
    fake = _face_shots_fake()
    ran = _run_request(r, fake)
    posts = [c for c in fake.calls if c["method"] == "POST"]
    check("rerun(run_id): approving it sends the ONE POST and nothing else",
          ran.get("ok") is True and len(posts) == 1
          and posts[0]["url"].endswith("/runs/123456/rerun"), (ran, posts))


def t_the_six_github_reads_are_card_free_and_every_write_asks():
    """Q3/Q4: six reads out of NEEDS_A_PERSON; all thirteen writes stay in."""
    READS = ("github_list", "github_read_file", "github_ci_status",
             "github_pr_scan", "github_pr_detail", "github_search")
    for read in READS:
        check(f"{read} is a GitHub read and is card-free (not in NEEDS_A_PERSON)",
              read not in AG.NEEDS_A_PERSON, read)
    check("github_search resolves to its OWN card-free action names",
          AG.TOOLS["github_search"].gate_lookup_name({}) in
          ("github_search_run", "github_search_run_authenticated"),
          AG.TOOLS["github_search"].gate_lookup_name({}))
    WRITES = tuple(AG.GITHUB_ACTION_TOOLS) + ("github_fix_write",)
    check("there are THIRTEEN GitHub write actions", len(WRITES) == 13, WRITES)
    missing = [name for name in WRITES if name not in AG.NEEDS_A_PERSON]
    check("every one of the thirteen write actions still asks its own card",
          not missing, missing)
    for toml_path in TOMLS:
        import tomllib
        tiers = tomllib.loads(toml_path.read_text(encoding="utf-8"))["autonomy"]["tiers"]
        check(f"{toml_path.name}: the GitHub read action ships auto (card-free)",
              tiers.get("github_inspect") == "auto", tiers.get("github_inspect"))
        check(f"{toml_path.name}: github_read (the scheduled watch) stays auto",
              tiers.get("github_read") == "auto")
        check(f"{toml_path.name}: github_search's own two actions ship auto",
              tiers.get("github_search_run") == "auto"
              and tiers.get("github_search_run_authenticated") == "auto")
        check(f"{toml_path.name}: no OTHER research egress was loosened",
              tiers.get("web_research") == "ask"
              and tiers.get("research_authenticated", "ask") == "ask"
              and tiers.get("search_the_web") == "ask")


def t_review_tools_are_card_free_and_in_the_master_switch():
    """Q-D/Q7: both tomls identical, both lines auto, enabled, and in the group."""
    import tomllib
    import jarvis_asks_first as AF
    blobs = [path.read_bytes() for path in TOMLS]
    check("the two shipped settings files are byte-identical", blobs[0] == blobs[1])
    tiers = tomllib.loads(blobs[0].decode("utf-8"))["autonomy"]["tiers"]
    tools_enabled = set(tomllib.loads(blobs[0].decode("utf-8"))
                        ["tools"]["enabled"])
    for name in ("review_changes", "check_records"):
        check(f"{name}: card-free (auto) in the shipped tiers",
              tiers.get(name) == "auto", tiers.get(name))
        check(f"{name}: in the shipped enabled list (off-by-default is the switch list)",
              name in tools_enabled, sorted(tools_enabled))
    expected = ("github_search", "github_list", "github_read_file",
                "github_ci_status", "github_pr_scan", "github_pr_detail",
                "github_comment", "github_open_issue", "github_rerun_workflow",
                "github_create_repo", "github_merge_pr", "github_fix_and_push",
                "github_open_pr", "github_workflow", "github_issue_labels",
                "github_edit_pr", "github_pr_review", "github_issue_state",
                "review_changes", "check_records")
    check("the master switch speaks for exactly the TWENTY union tools",
          AF.GITHUB_TOOLS == expected, AF.GITHUB_TOOLS)
    check("every one of the twenty is a real model tool",
          all(name in AG.TOOLS for name in AF.GITHUB_TOOLS),
          [n for n in AF.GITHUB_TOOLS if n not in AG.TOOLS])
    check("the group's own words say twenty, plainly",
          "twenty" in AF.GITHUB_TOOLS_GROUP_WHAT.lower()
          or "twenty" in AF.GITHUB_TOOLS_GROUP_CARD_TITLE.lower(),
          (AF.GITHUB_TOOLS_GROUP_WHAT, AF.GITHUB_TOOLS_GROUP_CARD_TITLE))
    check("removing one name would break the group (equality, not membership)",
          len(AF.GITHUB_TOOLS) == 20
          and len(set(AF.GITHUB_TOOLS)) == 20
          and set(AF.GITHUB_TOOLS) == set(expected))


def t_an_invented_target_is_refused_before_anything_else_is_sent():
    """Q5, 2026-11-17: a repository, owner or branch that GitHub does not have.

    The failure this suite now pins: the local model INVENTS a repository, an
    owner or a branch, and the tool builds a request around the invented name.
    GitHub then answers 404 in words that never name what was wrong ("there is
    nothing there - or it is private"), or - worse - the invented name happens
    to be somebody else's real repository, and a write-shaped request was aimed
    at it.

    So `run()` resolves what a request names with GitHub BEFORE any of its own
    steps are sent, and there is no argument that turns that off. These checks
    drive every repository-naming tool through the REAL `run()` with a fake
    GitHub that says "no such repository", then drive the branch, the rename,
    the substitution, the write-permission, the network and the not-skippable
    halves.
    """
    gh_repo = "darknight11ish/Epic-Jarvis"
    root_url = GH.GITHUB_API + "/repos/" + gh_repo

    def invented(name):
        """A fake GitHub that has every repository EXCEPT `name`."""
        return Routed([], missing=[name])

    # 1. EVERY tool that names a repository: the invented name is refused, the
    #    sentence names it, and the ONE target check is the only thing sent.
    naming = [tool for tool in ARGS if "repo" in ARGS[tool]]
    refused, quiet, named = [], [], []
    for tool in naming:
        fake = invented(gh_repo)
        _r, out = _run(tool, fake, args=dict(ARGS[tool]))
        if out.get("ok") is not False:
            refused.append(tool)
        if [c["method"] for c in fake.calls] != ["GET"] or fake.calls[0][
                "url"] != root_url:
            quiet.append((tool, fake.calls))
        if (f'Atlas asked GitHub about "{gh_repo}" and there is no such '
                f'repository') not in out.get("error", ""):
            named.append(tool)
    check("every repository-naming tool refuses an invented repository",
          not refused, refused)
    check("... the sentence names the invented repository, word for word",
          not named, named)
    check("... and the ONE target check is the only thing sent - no write "
          "of any kind", not quiet, quiet)
    check("there are tools in that set", len(naming) >= 13, naming)

    # 2. The owner half: a repository under an owner that is not on GitHub.
    fake = invented("no-such-owner-xyz/invented-repo")
    _r, out = _run("github_list", fake,
                   args={"scope": "pulls", "repo": "no-such-owner-xyz/invented-repo"})
    check("an invented OWNER is refused and named",
          out.get("ok") is False
          and "no-such-owner-xyz/invented-repo" in out.get("error", ""), out)

    # 3. A BRANCH: the CI question is the one where a wrong branch used to read
    #    as "no CI run", which is a claim about history rather than spelling.
    fake = Routed([("/actions/runs", (200, json.dumps({"workflow_runs": []})))],
                 missing_branches=["invented-branch"])
    _r, out = _run("github_ci_status", fake,
                   args={"repo": gh_repo, "branch": "invented-branch"})
    check("an invented branch is refused and named",
          out.get("ok") is False
          and 'branch "invented-branch"' in out.get("error", "")
          and "no branch with that name" in out.get("error", ""), out)
    check("... after exactly two reads - the repository, then the branch - and "
          "no CI read at all",
          [c["method"] for c in fake.calls] == ["GET", "GET"]
          and fake.calls[0]["url"] == root_url
          and fake.calls[1]["url"].endswith("/branches/invented-branch"),
          fake.urls())

    # 4. A real branch is checked and then answered, unchanged.
    fake = Routed([("/actions/runs", (200, json.dumps({"workflow_runs": []})))])
    _r, out = _run("github_ci_status", fake,
                   args={"repo": gh_repo, "branch": "main"})
    check("a real branch passes the check and the CI read still happens",
          out.get("ok") is True
          and fake.calls[1]["url"].endswith("/branches/main")
          and any("/actions/runs" in u for u in fake.urls()), out)

    # 5. A RENAMED repository: GitHub answers with a redirect, and Atlas never
    #    follows one or silently substitutes the new name.
    fake = Routed([(root_url, (301, "{}"))])
    _r, out = _run("github_list", fake, args={"scope": "pulls", "repo": gh_repo})
    check("a renamed repository is refused, never followed",
          out.get("ok") is False
          and "redirect" in out.get("error", "")
          and "renamed or moved" in out.get("error", "")
          and len(fake.calls) == 1, out)
    fake = Routed([(root_url, (200, json.dumps({"full_name": "someone/else"})))])
    _r, out = _run("github_list", fake, args={"scope": "pulls", "repo": gh_repo})
    check("a 200 that names a DIFFERENT repository is refused as a "
          "substitution, and the other name is shown",
          out.get("ok") is False
          and '"someone/else"' in out.get("error", "")
          and "will not quietly act" in out.get("error", ""), out)

    # 6. The other half of "not the owner's intent": a repository that DOES
    #    exist but that this saved token cannot write to. A write is refused;
    #    the same repository may still be READ, because a read changes nothing.
    readonly = (200, json.dumps({"full_name": gh_repo,
                                 "permissions": {"admin": False, "push": False,
                                                 "pull": True}}))
    fake = Routed([(root_url, readonly)])
    _r, out = _run("github_comment", fake)
    check("a repository this token cannot push to is refused on a WRITE",
          out.get("ok") is False
          and "cannot write to it" in out.get("error", "")
          and [c["method"] for c in fake.calls] == ["GET"], (out, fake.methods()))
    fake = Routed([("/pulls?", (200, "[]")), (root_url, readonly)])
    _r, out = _run("github_list", fake, args={"scope": "pulls", "repo": gh_repo})
    check("... while the same repository may still be READ",
          out.get("ok") is True, out)
    # A `create_repo` names NO repository, so it is not gated by a name that
    # does not exist yet - and it must not be refused by this gate.
    fake = Routed([("/user/repos", (201, json.dumps({"full_name": "o/new"})))])
    _r, out = _run("github_create_repo", fake)
    check("creating a repository is not gated on a name that does not exist yet",
          out.get("ok") is True
          and [c["method"] for c in fake.calls] == ["POST"], (out, fake.methods()))

    # 7. No answer at all, and a token GitHub refused: NEITHER may become
    #    "there is no such repository" - that is a claim Atlas cannot make.
    sent = []

    def down(method, url, **_kw):
        sent.append((method, url))
        raise TimeoutError("no answer")

    with _Token():
        out = GH.run(GH.plan_list({"scope": "pulls", "repo": gh_repo}),
                     fetch=down, approved=True)
    check("no answer from GitHub: refused, and it says it could not check",
          out.get("ok") is False and "could not check whether" in out.get(
              "error", ""), out)
    check("... and it does NOT claim the repository does not exist",
          "there is no such repository" not in out.get("error", ""), out)
    check("... and only the one check was attempted", len(sent) == 1, sent)
    fake = Routed([(root_url, (401, "{}"))])
    _r, out = _run("github_list", fake, args={"scope": "pulls", "repo": gh_repo})
    check("a token GitHub refused is said as a token problem, not a missing "
          "repository",
          out.get("ok") is False
          and "could not check whether" in out.get("error", "")
          and "connect GitHub" in out.get("error", ""), out)

    # 8. NOT SKIPPABLE. The gate is inside run(), and run() has no argument that
    #    can turn it off - the parameter list is pinned exactly. `runner` is the
    #    2026-11-29 check stage's process seam: it can only execute the local
    #    check commands inside a prepared copy, and it is consulted AFTER the same
    #    dispatch, so it cannot skip the target check.
    names = list(inspect.signature(GH.run).parameters)
    check("run() takes no argument that could skip the target check",
          names == ["r", "fetch", "approved", "git", "log", "runner"], names)

    # 9. ... and no planner can dodge it by forgetting to record the name the
    #    address is built from: every repository-naming planner sets it.
    plans = {
        "github_list": (GH.plan_list, {"scope": "pulls", "repo": gh_repo}),
        "github_read_file": (GH.plan_read_file,
                             {"repo": gh_repo, "path": "README.md"}),
        "github_ci_status": (GH.plan_ci, {"repo": gh_repo, "branch": "main"}),
        "github_ci_status(pr)": (GH.plan_ci, {"repo": gh_repo, "pr": "7"}),
        "github_comment": (GH.plan_comment,
                           {"repo": gh_repo, "number": "7", "body": "x"}),
        "github_open_issue": (GH.plan_open_issue,
                              {"repo": gh_repo, "title": "x"}),
        "github_rerun_workflow": (GH.plan_rerun,
                                  {"repo": gh_repo, "run_id": "9"}),
        "github_pr_scan": (GH.plan_scan_prs, {"repo": gh_repo}),
        "github_pr_detail": (GH.plan_pr_detail,
                             {"repo": gh_repo, "number": "7"}),
        "github_workflow": (GH.plan_workflow,
                            {"repo": gh_repo, "run_id": "9",
                             "action": "cancel"}),
        "github_issue_labels": (GH.plan_issue_labels,
                                {"repo": gh_repo, "number": "7",
                                 "add": ["bug"]}),
        "github_edit_pr": (GH.plan_edit_pr,
                           {"repo": gh_repo, "number": "7", "title": "T",
                            "old_title": "Old"}),
        "github_pr_review": (GH.plan_pr_review,
                             {"repo": gh_repo, "number": "7",
                              "event": "COMMENT", "body": "ok"}),
        "github_issue_state": (GH.plan_issue_state,
                               {"repo": gh_repo, "number": "7",
                                "action": "close", "title": "T"}),
    }
    unrecorded = []
    for name, (planner, args) in plans.items():
        try:
            got = planner(dict(args))
        except Exception as exc:                  # noqa: BLE001 - named below
            unrecorded.append(f"{name}: {type(exc).__name__}: {exc}")
            continue
        if got.repo != gh_repo:
            unrecorded.append(f"{name}: repo={got.repo!r}")
    check("every planner records the repository it names, so the gate cannot "
          "be dodged", not unrecorded, unrecorded)

    # 10. A ref that may be a TAG or a COMMIT must not be checked against
    #     `/branches/`, which would refuse a perfectly good commit id.
    fake = Routed([("/contents/", (200, _file_envelope("hello\n")))])
    _r, out = _run("github_read_file", fake,
                   args={"repo": gh_repo, "path": "README.md", "ref": "a" * 40})
    check("a file read at a commit id is not branch-checked",
          out.get("ok") is True
          and not any("/branches/" in u for u in fake.urls()), (out, fake.urls()))

    # 11. `scope="repos"` names no repository at all, so nothing is pre-checked.
    fake = Routed([("/user/repos", (200, "[]"))])
    _r, out = _run("github_list", fake, args={"scope": "repos"})
    check("listing your own repositories names no repository, so only that "
          "read is sent",
          out.get("ok") is True
          and [c["method"] for c in fake.calls] == ["GET"]
          and "/user/repos" in fake.calls[0]["url"], fake.urls())

    # 12. NO REPOSITORY AT ALL is an ASK, not a guess - and it happens BEFORE a
    #     card exists. The name is never filled in from a default, and nothing
    #     here reads a git remote to work one out, so the refusal has to say
    #     what could not be resolved and that nobody was asked.
    asked = []
    with _Token():
        for tool in naming:
            args = dict(ARGS[tool])
            args.pop("repo", None)
            try:
                AG.TOOLS[tool].prepare(args)
            except GH.GitHubError as exc:
                words = str(exc)
                if not ("could not tell which repository" in words
                        and "never fills one in from a default or a guess" in words
                        and "Nothing was sent and nobody was asked" in words):
                    asked.append((tool, words))
            except Exception as exc:              # noqa: BLE001 - named below
                asked.append((tool, f"raised {type(exc).__name__}: {exc}"))
            else:
                asked.append((tool, "accepted a request with no repository"))
    check("with NO repository named, every write is an ASK in plain words and "
          "raises no card",
          not asked, asked)


# --------------------------------------------------------------------------
#   github_search: the REAL tool path against a fake transport (gap 3)
# --------------------------------------------------------------------------
#
# The review's gap 3 (2026-11-19): `github_search` was the only GitHub tool
# with no behavioural test. Its body is `jarvis_research` (the read-only
# library search) reached through `jarvis_agent`'s own Tool contract:
#
#     Tool.prepare(args)  ->  jarvis_research.plan() + describe()   (no socket)
#     Tool.execute(...)   ->  jarvis_research.run(approved=True) + matrix()
#
# The network lives behind `jarvis_research._get`, which `run()` reads at call
# time (its `fetch` seam is exactly for this). These checks swap it for a fake,
# swap the token lookup for "" (so nothing reads the owner's real credential),
# and drive the SAME prepare()/execute() the model's call reaches.

#: The idea and capabilities the fake searches answer for. The plan makes one
#: request per (capability x language): two capabilities x Kotlin/Java = four.
SEARCH_ARGS = {"idea": "a small plant watering reminder app",
               "capabilities": ["offline sqlite sync", "background location"]}


def _search_repo(name, stars, lic, pushed_days=10, archived=False):
    """One repository in the shape GitHub's search answers with."""
    import time
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ",
                          time.gmtime(time.time() - pushed_days * 86400))
    return {"full_name": name, "html_url": "https://github.com/" + name,
            "stargazers_count": stars,
            "license": {"spdx_id": lic} if lic else None,
            "pushed_at": stamp, "archived": archived}


def _search_tool(fetch, args=None):
    """(state, card, result) from the REAL github_search Tool.

    `fetch` stands in for the network; the token lookup answers "" so this
    never touches the owner's saved GitHub token. Both are restored afterwards,
    even when the tool raises.
    """
    import jarvis_research as R
    was_get, was_token = R._get, R._token
    R._get, R._token = fetch, (lambda: "")
    try:
        state, card = AG.TOOLS["github_search"].prepare(dict(args or SEARCH_ARGS))
        return state, card, AG.TOOLS["github_search"].execute(dict(args or SEARCH_ARGS),
                                                              state)
    finally:
        R._get, R._token = was_get, was_token


def t_github_search_runs_the_real_path_against_a_fake_transport():
    import tomllib
    seen = []

    def fetch(url):
        seen.append(url)
        # Answer by language, as the real search does: the SAME popular
        # repository can appear under both, but GitHub's own items are the
        # thing this test shapes - one list per request.
        if "language%3Akotlin" in url:
            return {"items": [
                _search_repo("acme/good", 1200, "MIT"),              # ADOPT
                _search_repo("acme/gpl", 800, "GPL-3.0"),            # copyleft
                "not-a-repository",         # junk in the list is skipped, never crash
            ]}
        return {"items": [
            _search_repo("acme/stale", 300, "Apache-2.0", pushed_days=400),
        ]}

    state, card, out = _search_tool(fetch)
    check("the plan asks once per language, two per capability",
          len(state.queries) == 4, len(state.queries))
    check("... every request is the public repository search on api.github.com",
          all(q.url.startswith("https://api.github.com/search/repositories?")
              for q in state.queries)
          and {q.host for q in state.queries} == {"api.github.com"},
          [q.url for q in state.queries])
    check("the approval card prints every request in full, and says no credential "
          "is sent",
          all(q.url in card for q in state.queries)
          and "4 request(s)" in card
          and "No account of yours is used and no credential is sent." in card, card[:400])
    check("the real run sent exactly the URLs the card showed",
          seen == [q.url for q in state.queries], (seen, [q.url for q in state.queries]))

    check("a search returns the shaped Redundancy Matrix", out.get("ok") is True
          and len(out.get("rows") or []) == 2, out)
    by = {r["capability"]: r for r in out["rows"]}
    row = by.get("offline sqlite sync") or {}
    check("... one row per capability, best first, with the winner ADOPT",
          row.get("verdict") == "ADOPT" and (row.get("best") or {}).get("name") == "acme/good",
          row)
    best = row.get("best") or {}
    check("... the best row carries the graded fields the tool promises",
          set(best) == {"name", "url", "stars", "licence", "archived",
                        "days_since_push", "verdict", "why"}
          and best.get("url") == "https://github.com/acme/good"
          and best.get("stars") == 1200 and best.get("licence") == "mit"
          and best.get("verdict") == "ADOPT", best)
    check("... the candidates it rejected are kept, and a non-repository is dropped",
          [c["name"] for c in row.get("considered") or []] == ["acme/gpl", "acme/stale"]
          and "not-a-repository" not in json.dumps(out), row.get("considered"))
    check("... nothing failed, so no request is reported as unaudited",
          out.get("errors") == [], out.get("errors"))

    # ---- an empty result says so honestly, never "nothing exists" --------
    _state, _card, empty = _search_tool(lambda url: {"items": []})
    check("an empty search is still an answer, not a failure",
          empty.get("ok") is True and empty.get("errors") == [], empty)
    check("... every capability reads BUILD CUSTOM, with no invented winner",
          all(r["verdict"] == "BUILD CUSTOM" and r["best"] is None
              for r in empty["rows"]) and len(empty["rows"]) == 2, empty)
    check("... and says in words that this is weaker than 'nothing exists'",
          all("weaker statement than 'nothing exists'" in (r.get("note") or "")
              for r in empty["rows"]), empty["rows"])

    # ---- a failed search is a REFUSAL, never an empty "nothing found" ----
    def http_error(code, why):
        return lambda url: (_ for _ in ()).throw(urllib.error.HTTPError(
            url, code, why, {}, None))

    for label, fetch, plain in (
            ("403", http_error(403, "Forbidden"), "refused"),
            ("429", http_error(429, "Too Many Requests"), "limiting"),
            ("timeout", lambda url: (_ for _ in ()).throw(TimeoutError("timed out")),
             "did not answer")):
        _state, _card, failed = _search_tool(fetch)
        why = str(failed.get("error") or "")
        check(f"a {label} search is a refusal, not an empty result",
              failed.get("ok") is False and "rows" not in failed, failed)
        check(f"... its sentence says the audit was not made, in plain words ({label})",
              "could not be searched" in why
              and "not a finding that nothing exists" in why
              and plain in why, why)
        check(f"... and every failed request is named for the reader ({label})",
              len(failed.get("errors") or []) == 4, failed.get("errors"))
        check(f"... with no HTTP code in the sentence the owner would read ({label})",
              "403" not in why and "429" not in why and "HTTPError" not in why, why)

    # ---- the gate and the tier are unchanged -----------------------------
    # Both the token lookups below are STUBBED, not read: this PC has a real
    # GitHub token in Windows Credential Manager, and a suite must never read
    # the owner's credential (the same rule `_Token` keeps for jarvis_github).
    import jarvis_research as R
    was = R._token
    try:
        R._token = lambda: "ghp_" + "testonly" * 5
        with_token = AG._github_search_action_name()
        R._token = lambda: ""
        without_token = AG._github_search_action_name()
    finally:
        R._token = was
    check("with a token saved the SAME tool is decided under its authenticated "
          "read action", with_token == "github_search_run_authenticated", with_token)
    check("with no token it is its plain read action",
          without_token == "github_search_run", without_token)
    check("both are its own gate actions, not the generic research ones",
          AG.TOOLS["github_search"].gate_lookup_name({})
          in ("github_search_run", "github_search_run_authenticated"))
    check("... the tool is card-free (not in NEEDS_A_PERSON)",
          "github_search" not in AG.NEEDS_A_PERSON)
    for toml_path in TOMLS:
        tiers = tomllib.loads(toml_path.read_text(encoding="utf-8"))["autonomy"]["tiers"]
        check(f"{toml_path.name}: the two github_search actions still ship auto",
              tiers.get("github_search_run") == "auto"
              and tiers.get("github_search_run_authenticated") == "auto")
        check(f"{toml_path.name}: ... and no other research egress was loosened",
              tiers.get("web_research") == "ask"
              and tiers.get("search_the_web") == "ask")


# --------------------------------------------------------------------------
#   DEF-097 (2026-11-25): the bounded repository scan
# --------------------------------------------------------------------------
#
# The owner's question: "can atlas do a full scan of a repo?". The answer is a
# bounded scan that says what it did NOT read, so these checks are about the two
# halves of that sentence: the caps it enforces, and the coverage it reports.

def t_the_bounded_repository_scan_covers_and_skips():
    repo = "darknight11ish/Epic-Jarvis"

    # THE PLAN: a read under the normal read gate, ONE root step, and the caps
    # printed on its own card. It sends nothing.
    r = GH.plan_scan({"repo": repo})
    check("a scan plans under the read gate", r.action == GH.ACTION_INSPECT, r.action)
    check("... and is a scan, not a file read", r.scan is True and not r.scan_ref)
    check("... with ONE planned step, the repository's root listing",
          len(r.steps) == 1 and r.steps[0].path.endswith("/contents"),
          [s.path for s in r.steps])
    card = GH.describe(r)
    check("the card names the repository", repo in card, card[:200])
    check("... and both bounds, before anything is sent",
          f"at most {GH.SCAN_MAX_FOLDERS} folders" in card
          and f"at most {GH.SCAN_MAX_FILES} text files" in card, card[:400])
    try:
        GH.plan_scan({"repo": ""})
    except GH.GitHubError as exc:
        check("a scan with no repository is refused in words",
              "repository" in str(exc) and "Nothing was sent" in str(exc), str(exc))
    else:
        check("a scan with no repository is refused in words", False)

    # THE TOOL DOOR: `github_read_file` with `scan: true` builds that plan even
    # with NO token saved - the one GitHub read that works on a public repo.
    with _Token(""):
        state, text = AG.TOOLS["github_read_file"].prepare(
            {"repo": repo, "scan": True})
        check("scan: true through the tool is a Request, not the no-token answer",
              not isinstance(state, AG._GitHubNoToken)
              and getattr(state, "scan", False) is True, repr(state))
        check("... and its card is built", bool(str(text).strip()), text[:120])
        plain = AG.TOOLS["github_read_file"].prepare(
            {"repo": repo, "path": "README.md"})[0]
        check("without scan it is still the ONE-file read (or the no-token answer)",
              isinstance(plain, AG._GitHubNoToken)
              or getattr(plain, "scan", True) is False, repr(plain))

    # A PUBLIC SCAN WITH NO TOKEN: GitHub serves it, every call is a GET to
    # api.github.com with no Authorization header, and the walk stops at its caps.
    root = [
        {"type": "file", "path": "README.md"},
        {"type": "file", "path": "logo.png"},
        {"type": "dir", "path": "backend"},
    ] + [{"type": "file", "path": f"root{i}.txt"} for i in range(12)]
    backend = [{"type": "file", "path": "backend/jarvis_github.py"}] + [
        {"type": "file", "path": f"backend/f{i}.py"} for i in range(15)]
    def _contents(call):
        """One fake contents server: the root, one folder, and any text file."""
        url = str(call["url"]).split("?")[0]
        if url.endswith("/contents"):
            return 200, json.dumps(root)
        rel = url.split("/contents/", 1)[-1]
        if rel == "backend":
            return 200, json.dumps(backend)
        if rel == "README.md":
            return 200, _file_envelope("R" * 5000)
        if rel == "logo.png":
            return 200, _file_envelope("\x89PNG\x00binary")
        if rel.endswith((".txt", ".py")):
            return 200, _file_envelope("T" * 4000)
        return 404, "{}"

    fake = Routed([("/contents", _contents)])
    with _Token(""):
        out = GH.run(r, fetch=fake, approved=True)
    text = str((out or {}).get("text") or "")
    check("a public scan runs with no token and no card", out.get("ok") is True,
          out)
    check("... and says which repository it scanned", f"Scan of {repo}" in text,
          text[:200])
    check("... and how many files it READ, against the cap",
          f"I read the text of {GH.SCAN_MAX_FILES} of them - my cap is "
          f"{GH.SCAN_MAX_FILES} files" in text, text[-700:])
    check("... and that every file after the cap was SKIPPED, by count",
          "NOT read:" in text and f"beyond the {GH.SCAN_MAX_FILES}-file cap" in text,
          text[-700:])
    check("... and never claims the whole repository",
          "this is not the whole repository" in text, text[-300:])
    check("... and the answer stays bounded",
          len(text) < (GH.SCAN_MAX_FILES * (GH.SCAN_FILE_CHARS + 300) + 3000),
          len(text))
    check("... and a long file is cut, not printed whole",
          "(cut here)" in text and "R" * 5000 not in text, len(text))
    check("every scan call is a GET to api.github.com",
          fake.methods() and all(m == "GET" for m in fake.methods())
          and all(u.startswith(GH.GITHUB_API + "/") for u in fake.urls()),
          (fake.methods()[:3], fake.urls()[:2]))
    check("a public scan sends NO Authorization header at all",
          all("Authorization" not in c["headers"] for c in fake.calls),
          [list(c["headers"]) for c in fake.calls[:2]])
    check("the walk stops inside its own request cap",
          len(fake.calls) <= GH.SCAN_MAX_FOLDERS + GH.SCAN_MAX_READS,
          (len(fake.calls), GH.SCAN_MAX_FOLDERS, GH.SCAN_MAX_READS))

    # A BINARY FILE IS COUNTED AS SKIPPED, not shown as noise.
    binary = Routed([
        ("/contents/README.md", (200, _file_envelope("a real readme"))),
        ("/contents/logo.png", (200, _file_envelope("\x89PNG\x00binary"))),
        ("/contents", (200, json.dumps([
            {"type": "file", "path": "README.md"},
            {"type": "file", "path": "logo.png"}]))),
    ])
    with _Token(""):
        out = GH.run(r, fetch=binary, approved=True)
    text = str((out or {}).get("text") or "")
    check("a binary file is skipped and counted, never decoded into the answer",
          "1 binary file" in text and "\x89PNG" not in text, text[-500:])

    # A PRIVATE REPOSITORY WITHOUT A TOKEN IS REFUSED IN PLAIN WORDS.
    closed = Routed([])
    with _Token(""):
        out = GH.run(r, fetch=closed, approved=True)
    error = str((out or {}).get("error") or "")
    check("a private repository with no token is refused, not guessed at",
          out.get("ok") is False, out)
    check("... in words that name the missing token", "no GitHub token" in error,
          error)
    check("... and the private possibility", "private" in error, error)
    check("... and say nothing was read", "Nothing was read" in error, error)
    # WITH a token, the same 404 keeps the module's existing missing/private words.
    with _Token():
        out = GH.run(r, fetch=closed, approved=True)
    error = str((out or {}).get("error") or "")
    check("with a token, a 404 keeps the existing missing-or-private sentence",
          out.get("ok") is False and "private" in error and "no such repository" in error,
          error)


if __name__ == "__main__":
    print(f"  file  {HERE / 'jarvis_github.py'}")
    print(f"  file  {GATE_BASE}")
    print(f"  logs  {os.environ['JARVIS_LOG_DIR']}")
    with NoSocket():
        for fn in (t_only_api_github_com,
                   t_a_redirect_is_refused,
                   t_the_scopes_are_closed_and_names_are_checked,
                   t_the_token_never_appears_in_any_output,
                   t_a_read_with_no_token_says_connect_github_and_raises_no_card,
                   t_each_action_is_one_card_naming_what_it_does,
                   t_the_reads_ask_too_and_never_write,
                   t_a_refused_token_is_a_plain_sentence,
                   t_the_ci_answer_tells_the_truth_about_logs,
                   t_nothing_private_is_ever_sent,
                   t_merge_and_push_exist_only_behind_their_own_cards,
                   t_no_squash_rebase_admin_or_force_path_exists,
                   t_the_patch_applies_and_reverses_byte_for_byte,
                   t_the_gate_knows_the_ten_tools_and_six_actions,
                   t_every_tier_is_ask_and_the_tables_are_joined,
                   t_every_write_declares_and_names_its_tier,
                   t_a_file_read_shows_the_files_text_not_the_envelope,
                   t_the_bounded_repository_scan_covers_and_skips,
                   t_the_answer_is_bounded_and_unapproved_runs_send_nothing,
                   t_create_repo_is_one_carded_call_before_any_network,
                   t_create_repo_body_is_exactly_what_the_card_showed,
                   t_create_repo_never_prints_the_token,
                   t_create_repo_201_reports_only_what_github_answered,
                   t_create_repo_failures_are_githubs_own_words_without_the_token,
                   t_create_repo_has_no_auto_approve_or_bulk_path,
                   t_pr_scan_classifies_each_open_pull_request,
                   t_pr_scan_refuses_a_failed_read_plainly,
                   t_the_merge_card_names_the_pinned_commit_and_the_exact_body,
                   t_merge_refuses_everything_but_a_clean_unmoved_green_pull_request,
                   t_merge_sends_exactly_the_pinned_body_once,
                   t_a_scratch_read_without_repo_or_number_uses_the_folders_own_note,
                   t_an_unstable_pull_request_merges_when_all_required_checks_pass,
                   t_an_approved_merge_card_names_the_real_head_not_a_bad_echo,
                   t_an_approved_github_write_that_fails_is_said_to_the_owner_in_codes_words,
                   t_a_merge_answered_without_a_result_is_not_claimed_as_done,
                   t_a_refused_merge_is_refused_in_the_words_its_cause_deserves,
                   t_fix_prepare_copies_the_pr_into_its_own_scratch_folder,
                   t_fix_prepare_refuses_a_fork_and_a_protected_branch,
                   t_a_failed_prepare_removes_its_folder_and_the_next_prepare_works,
                   t_a_pre_existing_scratch_folder_is_refused_and_never_deleted,
                   t_the_fix_cards_say_where_the_token_really_goes,
                   t_prepare_git_timeout_is_measured_and_a_failed_copy_is_cleaned_up,
                   t_prepare_names_pending_checks_and_never_calls_them_passing,
                   t_prepare_refuses_a_merged_pull_request_before_the_clone,
                   t_the_push_plan_refuses_a_branch_that_is_not_a_valid_ref,
                   t_write_and_push_cards_carry_title_base_command_and_abandon,
                   t_the_job_log_redirect_is_allowlisted_and_strips_the_token,
                   t_a_job_log_read_error_is_not_shown_as_a_log_tail,
                   t_a_long_job_log_keeps_the_failure_not_only_post_job_cleanup,
                   t_the_push_card_shows_the_commits_files_and_exact_command,
                   t_the_push_plan_refuses_every_unsafe_folder,
                   t_the_push_run_rechecks_everything_then_pushes_once,
                   t_git_auth_is_basic_and_one_helper_serves_both_git_stages,
                   t_a_private_repository_fix_and_push_carries_the_token_on_the_head_fetch,
                   t_a_private_repository_fetch_that_is_refused_is_one_plain_sentence,
                   t_fix_and_push_run_refuses_unapproved_and_unknown_stages,
                   t_the_twins_are_byte_identical,
                   t_the_two_shipped_tomls_are_one_file,
                   t_the_reads_are_card_free_and_the_writes_ask,
                   t_pr_detail_reads_the_five_fixed_lists,
                   t_workflow_cancels_or_reruns_only_failed_jobs,
                   t_issue_labels_read_then_change_the_whole_set_once,
                   t_edit_pr_shows_before_and_after_and_pins_them,
                   t_pr_review_never_approves,
                   t_issue_state_closes_or_reopens_one_issue,
                   t_open_pr_prepares_then_pushes_and_opens_one_pull_request,
                   t_merge_checks_are_per_repository,
                   t_merge_plan_limited_rules_are_no_rules,
                   t_pr_scan_classifies_a_foreign_repo_with_its_own_checks,
                   t_ci_status_reads_five_runs_and_refuses_a_cut,
                   t_list_takes_a_state_filter_and_reads_issues,
                   t_pr_detail_shows_the_real_diff_bounded,
                   t_pr_detail_never_reports_zero_files_for_a_cut_page,
                   t_ci_status_names_the_failing_checks_and_one_log_excerpt,
                   t_one_renderer_answers_both_ci_questions,
                   t_ci_status_carries_the_run_id_and_the_check_name,
                   t_rerun_resolves_a_check_name_to_the_run_it_belongs_to,
                   t_rerun_by_check_refuses_an_unknown_check_in_one_sentence,
                   t_rerun_by_check_refuses_an_ambiguous_name_and_prefers_the_red_check,
                   t_rerun_still_takes_an_explicit_run_id,
                   t_the_six_github_reads_are_card_free_and_every_write_asks,
                   t_review_tools_are_card_free_and_in_the_master_switch,
                   t_an_invented_target_is_refused_before_anything_else_is_sent,
                   t_github_search_runs_the_real_path_against_a_fake_transport):
            print(f"\n--- {fn.__name__} ---")
            try:
                fn()
            except Exception:
                FAILED.append(fn.__name__)
                traceback.print_exc()
    shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
