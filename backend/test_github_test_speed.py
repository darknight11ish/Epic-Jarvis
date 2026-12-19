"""test_github_test_speed.py - the local repository cache and the checks map.

    python -B backend/test_github_test_speed.py

WHAT THIS SUITE IS FOR (2026-12-18)

Two measured gaps from the 2026-12-18 live trial:

  1. Conflict preparation cloned the whole repository from github.com every
     time, and the clone stalled/early-EOF'd (#2180) or took minutes. Now both
     copy stages (`conflict` and normal `prepare`) use ONE persistent bare cache
     under Atlas's scratch/cache area, update it incrementally, clone locally
     from it, and fetch the pull request's head and base from GitHub with the
     existing auth-environment helper. A cache that is foreign, dirty, shallow,
     hooked, locked or not bare is refused and the old remote clone is used,
     with the reason stated in the answer.
  2. The worker/chat had no changed-files -> affected-checks/local-tests map.
     `jarvis_github.affected_checks` is tested here for all seven required CI
     checks, docs-only changes, the twin, the token store, and the rule that
     the local check stage still does NOT start Gradle or Cargo by itself.

HERMETIC. Every folder is a temporary directory; the token is monkeypatched;
HTTP is a fake; the real `git` runs only against local temporary repositories.
A shim redirects the few network git commands to a local bare upstream so the
real cache/clone/fetch/merge code is exercised without opening a socket.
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
for path in (HERE, HERE / "rebuilt"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

_TMP = tempfile.mkdtemp(prefix="jarvis-github-test-speed-")
os.environ["JARVIS_GITHUB_SCRATCH_ROOT"] = os.path.join(_TMP, "scratch")
os.environ.pop("JARVIS_GITHUB_MIRROR_ROOT", None)
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.setdefault("JARVIS_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.pop("JARVIS_FRAMEWORK_TOML", None)
# Linux CI runners have NO global git identity (and the owner's Windows global
# config has core.autocrlf=true). Remove both here so this suite sees the same
# git defaults wherever it runs: the #2193 CI failure was a merge that assumed
# a global committer identity and passed only on a PC that had one.
_EMPTY_GITCONFIG = os.path.join(_TMP, "empty.gitconfig")
with open(_EMPTY_GITCONFIG, "w", encoding="utf-8") as _fh:
    _fh.write("")
os.environ["GIT_CONFIG_GLOBAL"] = _EMPTY_GITCONFIG
os.environ["GIT_CONFIG_NOSYSTEM"] = "1"

import jarvis_github as GH  # noqa: E402

REPO = "owner/repo"
NUMBER = "12"
TOKEN = "ghp_" + "z" * 30
PASSED, FAILED, SKIPPED = [], [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class NoSocket:
    """Any socket opened while this is active fails the run."""

    def __enter__(self):
        import socket
        self.saved = (socket.socket, socket.create_connection,
                      socket.getaddrinfo)

        def bad(*a, **k):
            raise AssertionError("a socket was opened by this local suite test")

        socket.socket = bad
        socket.create_connection = bad
        socket.getaddrinfo = bad
        return self

    def __exit__(self, *exc):
        import socket
        socket.socket, socket.create_connection, socket.getaddrinfo = self.saved
        return False


class _Token:
    def __init__(self, value=TOKEN):
        self.value = value

    def __enter__(self):
        self._was = GH._token
        GH._token = lambda: self.value
        return self

    def __exit__(self, *_exc):
        GH._token = self._was
        return False


def _scratch(root):
    """Use `root` as this case's scratch root; restore after the case."""
    class Box:
        def __enter__(self):
            self.saved = (os.environ.get(GH.SCRATCH_ENV),
                          os.environ.get(GH.MIRROR_ENV))
            os.environ[GH.SCRATCH_ENV] = root
            os.environ.pop(GH.MIRROR_ENV, None)
            return self

        def __exit__(self, *_exc):
            for key, value in zip((GH.SCRATCH_ENV, GH.MIRROR_ENV), self.saved):
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            return False
    return Box()


def _mirror_only(root):
    """Use `root` as the mirror root only; scratch stays the suite root."""
    class Box:
        def __enter__(self):
            self.saved = os.environ.get(GH.MIRROR_ENV)
            os.environ[GH.MIRROR_ENV] = root
            return self

        def __exit__(self, *_exc):
            if self.saved is None:
                os.environ.pop(GH.MIRROR_ENV, None)
            else:
                os.environ[GH.MIRROR_ENV] = self.saved
            return False
    return Box()


def _git(args, cwd=None, env=None):
    """The REAL git against local temporary repositories, never the network."""
    run_env = dict(os.environ)
    run_env.update({str(k): str(v) for k, v in (env or {}).items()})
    done = subprocess.run(["git"] + [str(a) for a in args], cwd=cwd,
                          capture_output=True, text=True, env=run_env,
                          stdin=subprocess.DEVNULL)
    return int(done.returncode), done.stdout or "", done.stderr or ""


def _write(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8", newline="")


def _commit(repo, message):
    _git(["add", "--", "."], cwd=repo)
    code, _out, err = _git(["commit", "-qm", message], cwd=repo)
    assert code == 0, err
    return _git(["rev-parse", "HEAD"], cwd=repo)[1].strip()


def _make_upstream(name):
    """A real local repository: main + feature/conflict, with a real conflict."""
    path = os.path.join(_TMP, name)
    os.makedirs(path)
    assert _git(["init", "-q"], cwd=path)[0] == 0
    assert _git(["config", "user.name", "Fixture"], cwd=path)[0] == 0
    assert _git(["config", "user.email", "fixture@example.test"], cwd=path)[0] == 0
    _write(os.path.join(path, "README.md"), "# fixture\n")
    _write(os.path.join(path, "a.txt"), "base a\n")
    _write(os.path.join(path, "b.txt"), "base b\n")
    assert _git(["branch", "-M", "main"], cwd=path)[0] == 0
    base = _commit(path, "base")
    assert _git(["checkout", "-qb", "feature/conflict"], cwd=path)[0] == 0
    _write(os.path.join(path, "a.txt"), "pr a\n")
    _write(os.path.join(path, "b.txt"), "pr b\n")
    pr_head = _commit(path, "the PR side")
    assert _git(["checkout", "-q", "main"], cwd=path)[0] == 0
    _write(os.path.join(path, "a.txt"), "main a\n")
    _write(os.path.join(path, "b.txt"), "main b\n")
    main_head = _commit(path, "the main side")
    return {"path": path, "base": base, "pr_head": pr_head,
            "main_head": main_head, "main": main_head}


def _advance_main(up):
    _write(os.path.join(up["path"], "newer.txt"), "a newer main commit\n")
    up["main"] = _commit(up["path"], "advance main")
    return up["main"]


def _pr_doc(up, *, head_ref="feature/conflict", head_repo=REPO,
            base_ref="main"):
    return {"number": 12, "title": "A conflicting pull request", "state": "open",
            "merged": False,
            "head": {"sha": up["pr_head"], "ref": head_ref,
                     "repo": {"full_name": head_repo}},
            "base": {"ref": base_ref}}


class FakeGitHub:
    """The HTTP side: one pull request and an empty check list."""

    def __init__(self, pr_doc):
        self.pr_doc = pr_doc
        self.calls = []

    def __call__(self, method, url, *, headers=None, body=None, timeout=None):
        self.calls.append({"method": method, "url": url,
                           "headers": dict(headers or {})})
        if re.match(r"^https://api\.github\.com/repos/owner/repo$", url):
            return 200, json.dumps({"full_name": REPO,
                                    "permissions": {"push": True}})
        if "/pulls/12" in url:
            return 200, json.dumps(self.pr_doc)
        if "/check-runs" in url:
            return 200, json.dumps({"check_runs": []})
        if "/branches/" in url:
            return 200, json.dumps({"name": "a branch"})
        return 404, "{}"


class GitShim:
    """Real git for local work; the few GitHub git commands go to a local
    bare upstream, so the SHIPPED cache/clone/fetch/merge code runs for real
    without a socket. It records every call's argv and environment."""

    def __init__(self, upstream):
        self.upstream = upstream
        self.calls = []

    def __call__(self, args, *, cwd=None, env=None):
        args = [str(a) for a in args]
        self.calls.append({"args": args, "cwd": cwd,
                           "env": dict(env or {})})
        if args[:3] == ["fetch", "--prune", "origin"]:
            # The mirror's incremental update: fetch the same refspecs from the
            # local upstream instead of github.com.
            return _git(["fetch", "--prune", self.upstream] + args[3:],
                        cwd=cwd, env=env)
        if args[:2] == ["fetch", "origin"] and len(args) >= 3:
            spec = args[2]
            if spec.startswith("pull/") and ":" in spec:
                dst = spec.split(":", 1)[1]
                return _git(["fetch", self.upstream,
                             f"refs/heads/feature/conflict:{dst}"],
                            cwd=cwd, env=env)
            return _git(["fetch", self.upstream, spec], cwd=cwd, env=env)
        if args[:1] == ["clone"] and any("github.com" in a for a in args):
            # The fallback direct clone: clone the local upstream, then point
            # origin at the GitHub URL exactly as the real clone would.
            target = args[-1]
            code, out, err = _git(["clone", "--no-checkout", self.upstream,
                                   target], env=env)
            if code == 0:
                _git(["remote", "set-url", "origin",
                      f"https://github.com/{REPO}.git"], cwd=target)
            return code, out, err
        return _git(args, cwd=cwd, env=env)

    def args(self):
        return [c["args"] for c in self.calls]

    def find(self, *prefix):
        return [c for c in self.calls if c["args"][:len(prefix)] == list(prefix)]


def _auth_header_is_basic(env, token=TOKEN):
    value = str(env.get("GIT_CONFIG_VALUE_0") or "")
    prefix = "Authorization: Basic "
    if not value.startswith(prefix):
        return False
    try:
        raw = base64.b64decode(value[len(prefix):].encode("ascii"),
                               validate=True)
    except (ValueError, UnicodeEncodeError):
        return False
    return raw == ("x-access-token:" + token).encode("utf-8")


def _cache_has_token(cache):
    for folder, _dirs, files in os.walk(cache):
        for name in files:
            try:
                data = Path(folder, name).read_bytes()
            except OSError:
                continue
            if TOKEN.encode("utf-8") in data:
                return True
    return False


# --------------------------------------------------------------------------
#   1. Conflict + prepare use ONE cache; the second run only updates it
# --------------------------------------------------------------------------

def t_conflict_uses_the_cache_and_prepare_updates_it_incrementally():
    root = os.path.join(_TMP, "success-scratch")
    with _scratch(root):
        up = _make_upstream("success-upstream")
        shim = GitShim(up["path"])
        plan = GH.plan_fix_and_push({"repo": REPO, "number": NUMBER,
                                     "stage": "conflict"})
        with NoSocket(), _Token():
            out = GH.run(plan, fetch=FakeGitHub(_pr_doc(up)), approved=True,
                         git=shim)
        check("conflict: the stage succeeds with the local cache",
              out.get("ok") is True, out)
        text = str(out.get("text") or "")
        cache = GH.mirror_path(REPO)
        target = os.path.join(root,
                              GH.scratch_folder_name(REPO, NUMBER) + "-conflict")
        check("conflict: one persistent bare cache was created at the expected path",
              os.path.isdir(cache) and
              _git(["rev-parse", "--is-bare-repository"], cwd=cache)[1].strip() == "true",
              cache)
        check("conflict: the answer says the local cache was used",
              "local repository cache at" in text and cache in text, text[:600])
        check("conflict: the cache's origin is the plain GitHub URL, no token",
              _git(["remote", "get-url", "origin"], cwd=cache)[1].strip()
              == f"https://github.com/{REPO}.git")
        check("conflict: the token is in NO git argument",
              not any(TOKEN in " ".join(c["args"]) for c in shim.calls),
              [c["args"] for c in shim.calls if TOKEN in " ".join(c["args"])])
        network = [c for c in shim.calls
                   if c["args"][:2] in (["fetch", "--prune"],
                                        ["fetch", "origin"])
                   or (c["args"][:1] == ["clone"]
                       and any("github.com" in a for a in c["args"]))]
        check("conflict: every network git call carries the token only in "
              "the BASIC environment config",
              network and all(_auth_header_is_basic(c["env"]) for c in network),
              [(c["args"], c["env"]) for c in network])
        check("conflict: the token is nowhere in the cache's files",
              not _cache_has_token(cache), cache)
        check("conflict: the token is in no answer word",
              TOKEN not in text)
        local_clone = [c for c in shim.calls
                       if c["args"][:3] == ["clone", "--no-checkout", cache]]
        check("conflict: the scratch copy was cloned LOCALLY from the cache",
              len(local_clone) == 1 and local_clone[0]["cwd"] is None,
              shim.args())
        check("conflict: no whole-repository clone from github.com happened",
              not [c for c in shim.calls
                   if c["args"][:1] == ["clone"]
                   and any("github.com" in a for a in c["args"])],
              shim.args())
        check("conflict: the copy's origin was pointed back at GitHub",
              _git(["remote", "get-url", "origin"], cwd=target)[1].strip()
              == f"https://github.com/{REPO}.git")
        pr_fetch = [c for c in shim.calls
                    if c["args"][:2] == ["fetch", "origin"]
                    and any("pull/12/head" in a for a in c["args"])]
        base_fetch = [c for c in shim.calls
                      if c["args"][:2] == ["fetch", "origin"]
                      and c["args"][2:] == ["main"]]
        check("conflict: the PR head and the base are fetched from GitHub, "
              "not taken from the cache",
              len(pr_fetch) == 1 and len(base_fetch) == 1,
              shim.args())
        check("conflict: the real conflict markers exist in the local copy",
              "<<<<<<<" in Path(target, "a.txt").read_text(encoding="utf-8")
              and ">>>>>>>" in Path(target, "a.txt").read_text(encoding="utf-8"))
        marker = GH._read_marker(target)
        check("conflict: the note records the conflict and both files",
              marker.get("conflict") is True
              and set(marker.get("conflict_files") or []) == {"a.txt", "b.txt"},
              marker)
        check("conflict: the note carries no token",
              TOKEN not in json.dumps(marker))

        # Move main forward, then run the NORMAL prepare for the same PR. The
        # cache must be UPDATED in place (no second init, no remote clone).
        new_main = _advance_main(up)
        shim2 = GitShim(up["path"])
        prepare = GH.plan_fix_and_push({"repo": REPO, "number": NUMBER})
        with NoSocket(), _Token():
            out2 = GH.run(prepare, fetch=FakeGitHub(_pr_doc(up)),
                          approved=True, git=shim2)
        check("prepare: the second stage succeeds from the SAME cache",
              out2.get("ok") is True, out2)
        text2 = str(out2.get("text") or "")
        check("prepare: it reports the local cache was used",
              "local repository cache at" in text2 and cache in text2,
              text2[:700])
        check("prepare: no second cache init happened",
              not [c for c in shim2.calls if c["args"][:2] == ["init", "--bare"]],
              shim2.args())
        updates = shim2.find("fetch", "--prune", "origin")
        check("prepare: the existing cache was updated incrementally",
              len(updates) == 1 and updates[0]["cwd"] == cache,
              [(c["args"], c["cwd"]) for c in shim2.calls])
        check("prepare: the cache now has the newer main commit",
              _git(["rev-parse", "refs/heads/main"], cwd=cache)[1].strip()
              == new_main)
        check("prepare: its copy came from the cache, not from GitHub",
              any(c["args"][:3] == ["clone", "--no-checkout", cache]
                  for c in shim2.calls)
              and not any(c["args"][:1] == ["clone"]
                          and any("github.com" in a for a in c["args"])
                          for c in shim2.calls),
              shim2.args())
        normal = os.path.join(root, GH.scratch_folder_name(REPO, NUMBER))
        prepare_marker = GH._read_marker(normal)
        check("prepare: the normal scratch copy and its note were made",
              os.path.isdir(normal) and
              prepare_marker.get("head_sha") == up["pr_head"]
              and prepare_marker.get("head_ref") == "feature/conflict",
              prepare_marker)
        check("prepare: the token stays in no argument and no answer",
              not any(TOKEN in " ".join(c["args"]) for c in shim2.calls)
              and TOKEN not in text2)
        check("prepare: the token is still nowhere in the cache",
              not _cache_has_token(cache))


# --------------------------------------------------------------------------
#   2. A foreign cache is refused, with a reason, and the remote clone is used
# --------------------------------------------------------------------------

def t_a_foreign_cache_is_refused_and_the_remote_clone_falls_back():
    root = os.path.join(_TMP, "foreign-scratch")
    with _scratch(root):
        up = _make_upstream("foreign-upstream")
        cache = GH.mirror_path(REPO)
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        assert _git(["init", "--bare", "-q", cache])[0] == 0
        assert _git(["remote", "add", "origin",
                     "https://github.com/someone/else.git"], cwd=cache)[0] == 0
        shim = GitShim(up["path"])
        plan = GH.plan_fix_and_push({"repo": REPO, "number": NUMBER,
                                     "stage": "conflict"})
        with NoSocket(), _Token():
            out = GH.run(plan, fetch=FakeGitHub(_pr_doc(up)), approved=True,
                         git=shim)
        text = str(out.get("text") or "")
        check("foreign cache: the conflict stage still succeeds",
              out.get("ok") is True, out)
        check("foreign cache: the answer gives the fallback reason clearly",
              "could not use its local repository cache" in text
              and "belongs to a different repository" in text, text[:800])
        check("foreign cache: the old direct GitHub clone was used as fallback",
              any(c["args"][:1] == ["clone"]
                  and any("github.com" in a for a in c["args"])
                  for c in shim.calls), shim.args())
        check("foreign cache: the foreign cache was NOT modified or deleted",
              os.path.isdir(cache)
              and _git(["remote", "get-url", "origin"], cwd=cache)[1].strip()
              == "https://github.com/someone/else.git")
        target = os.path.join(root,
                              GH.scratch_folder_name(REPO, NUMBER) + "-conflict")
        check("foreign cache: the conflict copy is still correct",
              GH._read_marker(target).get("conflict") is True
              and "<<<<<<<" in Path(target, "a.txt").read_text(encoding="utf-8"))
        remote = [c for c in shim.calls
                  if c["args"][:1] == ["clone"]
                  and any("github.com" in a for a in c["args"])]
        check("foreign cache: the fallback clone still carries the BASIC env "
              "auth header, never an argv token",
              remote and _auth_header_is_basic(remote[0]["env"])
              and not any(TOKEN in " ".join(c["args"]) for c in shim.calls))


# --------------------------------------------------------------------------
#   3. Dirty / foreign cache shapes are refused read-only by `_mirror_problem`
# --------------------------------------------------------------------------

def _bare_cache_for(root, repo=REPO):
    os.makedirs(root, exist_ok=True)
    cache = os.path.join(root, repo.replace("/", "__") + ".git")
    assert _git(["init", "--bare", "-q", cache])[0] == 0
    assert _git(["remote", "add", "origin",
                 f"https://github.com/{repo}.git"], cwd=cache)[0] == 0
    return cache


def t_dirty_and_foreign_cache_shapes_are_refused():
    base = os.path.join(_TMP, "shapes")
    cases = [
        ("valid", lambda c: None, ""),
        ("foreign", lambda c: _git(["remote", "set-url", "origin",
                                    "https://github.com/another/repo.git"],
                                   cwd=c),
         "different repository"),
        ("merge", lambda c: _write(os.path.join(c, "MERGE_HEAD"), "0" * 40 + "\n"),
         "unfinished merge or rebase"),
        ("lock", lambda c: _write(os.path.join(c, "refs", "heads", "main.lock"),
                                  "x\n"),
         "locked by another git process"),
        ("shallow", lambda c: _write(os.path.join(c, "shallow"), "0" * 40 + "\n"),
         "shallow copy"),
        ("hook", lambda c: _write(os.path.join(c, "hooks", "pre-fetch"), "#!/bin/sh\n"),
         "own git hooks"),
        ("hooks_path", lambda c: _git(["config", "core.hooksPath", "elsewhere"],
                                      cwd=c),
         "hooks folder of its own"),
        ("no_origin", lambda c: _git(["remote", "remove", "origin"], cwd=c),
         "no origin remote"),
        ("credential_url", lambda c: _git(["remote", "set-url", "origin",
                                           "https://x:secret@github.com/owner/repo.git"],
                                          cwd=c),
         "different repository"),
    ]
    for name, mutate, needle in cases:
        root = os.path.join(base, name, ".mirrors")
        with _mirror_only(root):
            cache = _bare_cache_for(root)
            mutate(cache)
            problem = GH._mirror_problem(_git, cache, REPO)
            if needle:
                check(f"cache shape '{name}' is refused with a clear reason",
                      needle in problem, problem)
            else:
                check("a clean bare cache of this repository is accepted",
                      problem == "", problem)
    # A plain working copy and a plain file are refused too.
    root = os.path.join(base, "nonbare", ".mirrors")
    with _mirror_only(root):
        cache = os.path.join(root, "owner__repo.git")
        os.makedirs(cache)
        assert _git(["init", "-q"], cwd=cache)[0] == 0
        assert _git(["remote", "add", "origin",
                     f"https://github.com/{REPO}.git"], cwd=cache)[0] == 0
        problem = GH._mirror_problem(_git, cache, REPO)
        check("a plain non-bare working copy at the cache path is refused",
              "not a bare git repository" in problem, problem)
    root = os.path.join(base, "file", ".mirrors")
    with _mirror_only(root):
        cache = os.path.join(root, "owner__repo.git")
        _write(cache, "not a directory\n")
        problem = GH._mirror_problem(_git, cache, REPO)
        check("a plain file at the cache path is refused", "not a folder" in problem,
              problem)
    # A valid cache with one dirty state is not repaired or deleted by the check.
    root = os.path.join(base, "readonly", ".mirrors")
    with _mirror_only(root):
        cache = _bare_cache_for(root)
        _write(os.path.join(cache, "MERGE_HEAD"), "0" * 40 + "\n")
        before = sorted(os.listdir(cache))
        GH._mirror_problem(_git, cache, REPO)
        check("a refused cache is left exactly as it was (read-only refusal)",
              sorted(os.listdir(cache)) == before
              and os.path.isfile(os.path.join(cache, "MERGE_HEAD")))


# --------------------------------------------------------------------------
#   4. Safety checks still happen BEFORE any cache or git work
# --------------------------------------------------------------------------

def t_fork_protected_and_bad_base_are_refused_before_any_cache_work():
    root = os.path.join(_TMP, "safety-scratch")
    with _scratch(root):
        up = _make_upstream("safety-upstream")
        for label, doc, words in (
                ("a fork", _pr_doc(up, head_repo="someone/else"),
                 ("fork",)),
                ("a protected head branch",
                 _pr_doc(up, head_ref="main"),
                 ("protected", "main")),
                ("an invalid base branch",
                 _pr_doc(up, base_ref="bad..ref"),
                 ("base branch",))):
            shim = GitShim(up["path"])
            plan = GH.plan_fix_and_push({"repo": REPO, "number": NUMBER,
                                         "stage": "conflict"})
            with _Token():
                out = GH.run(plan, fetch=FakeGitHub(doc), approved=True,
                             git=shim)
            err = str(out.get("error") or "").lower()
            check(f"conflict: {label} is refused before any git or cache work",
                  out.get("ok") is False and all(w in err for w in words)
                  and shim.calls == []
                  and not os.path.lexists(GH.mirror_path(REPO)), (out, shim.args()))
        # The normal prepare path is covered by test_github_parity/tools too;
        # check the same order for the conflict copy's own base validation.
        plan = GH.plan_fix_and_push({"repo": REPO, "number": NUMBER,
                                     "stage": "conflict"})
        check("conflict: the card stage is unchanged (same action, same stage)",
              plan.action == GH.ACTION_FIX_PUSH and plan.fix_stage == "conflict"
              and "conflict" in GH.describe(plan).lower())


# --------------------------------------------------------------------------
#   5. The checks map: all seven checks, local tests, docs-only, twin, audit
# --------------------------------------------------------------------------

def _by_check(plan):
    return plan["local_tests"]


def t_the_map_covers_all_seven_required_checks_and_local_targets():
    plan = GH.affected_checks(["backend/jarvis_github.py"])
    check("backend: affected includes backend and backend-windows",
          plan["affected"] == ["backend", "backend-windows"], plan["affected"])
    check("backend: the seven required checks are all keys of local_tests",
          all(c in plan["local_tests"] for c in GH.REQUIRED_CHECKS),
          sorted(plan["local_tests"]))
    check("audit is an informational key, never a required/affected check",
          "audit" in plan["local_tests"]
          and "audit" not in plan["affected"]
          and "audit" in plan["informational"], plan["informational"])
    backend_cmds = _by_check(plan)["backend"]
    flat = [" ".join(e["argv"]) for e in backend_cmds]
    check("backend: the owning suites for jarvis_github are suggested locally",
          any("backend/test_github_authoring.py" in s for s in flat)
          and any("backend/test_github_parity.py" in s for s in flat)
          and any("backend/test_github_tools.py" in s for s in flat), flat)
    check("backend: base/twin/self-code checkers are suggested too",
          any("backend/test_base_matches_repo.py" in s for s in flat)
          and any("tools/check_stale_twins.py" in s for s in flat)
          and any("backend/test_self_code.py" in s for s in flat), flat)
    check("backend-windows: base_matches_repo is the Windows by-name check",
          any("backend/test_base_matches_repo.py" in " ".join(e["argv"])
              for e in _by_check(plan)["backend-windows"]), _by_check(plan))
    check("backend: CI is expected to run the broad fail-open gates too",
          plan["ci_reports"] == ["frontend", "backend", "backend-windows",
                                 "credential-manager", "powershell-5",
                                 "phone-unit-tests"], plan["ci_reports"])
    check("backend: audit is informational and never blocks a merge",
          "audit" in plan["informational"]
          and "audit" not in plan["affected"]
          and "never block a merge" in GH.affected_checks_text(plan))

    twin = GH.affected_checks(["jarvis-backend/jarvis_github.py"])
    check("twin: the jarvis-backend twin is affected by the same checks",
          twin["affected"] == plan["affected"], twin["affected"])
    check("twin: its local suites are the same owning backend suites",
          [" ".join(e["argv"]) for e in _by_check(twin)["backend"]
           if "backend/test_" in " ".join(e["argv"])]
          == [" ".join(e["argv"]) for e in backend_cmds
              if "backend/test_" in " ".join(e["argv"])],
          (_by_check(twin)["backend"], backend_cmds))

    token = GH.affected_checks(["backend/jarvis_token_store.py"])
    check("token store: credential-manager is affected",
          "credential-manager" in token["affected"], token["affected"])
    token_cmds = [" ".join(e["argv"]) for e in _by_check(token)["credential-manager"]]
    check("token store: the two suites the Windows job runs are suggested",
          any("backend/test_token_store.py" in s for s in token_cmds)
          and any("backend/test_account_secrets.py" in s for s in token_cmds),
          token_cmds)

    rust = GH.affected_checks(["jarvis-desktop/src-tauri/src/lib.rs"])
    check("rust: a Tauri source change affects rust (and desktop parity)",
          "rust" in rust["affected"] and "frontend" in rust["affected"],
          rust["affected"])
    rust_cmds = [" ".join(e["argv"]) for e in _by_check(rust)["rust"]]
    check("rust: fmt, clippy and test are the local targets",
          any("cargo fmt --check" in s for s in rust_cmds)
          and any("cargo clippy" in s and "x86_64-pc-windows-msvc" in s
                  for s in rust_cmds)
          and any("cargo test" in s for s in rust_cmds), rust_cmds)
    check("rust: the local commands run in jarvis-desktop/src-tauri",
          all(e["cwd"] == "jarvis-desktop/src-tauri"
              for e in _by_check(rust)["rust"]), _by_check(rust)["rust"])

    front = GH.affected_checks(["jarvis-desktop/src/main.js"])
    check("frontend: a desktop page change affects frontend and rust",
          "frontend" in front["affected"] and "rust" in front["affected"],
          front["affected"])
    theme = GH.affected_checks(["tools/tokens/themes.tokens.json"])
    theme_cmds = [" ".join(e["argv"]) for e in _by_check(theme)["frontend"]]
    check("frontend: a tokens change gets the token build/check locally",
          any("tools/tokens/build.mjs --check" in s for s in theme_cmds)
          and any("scripts/check-tokens.py" in s for s in theme_cmds),
          theme_cmds)

    phone = GH.affected_checks(
        ["jarvis-client/app/src/main/java/com/jarvis/client/net/BenchChoices.kt"])
    check("phone: a jarvis-client change affects phone-unit-tests",
          "phone-unit-tests" in phone["affected"], phone["affected"])
    gradle = _by_check(phone)["phone-unit-tests"]
    check("phone: the local target is the offline Gradle JVM test task",
          len(gradle) == 1
          and gradle[0]["argv"] == ["gradlew.bat", "testDebugUnitTest", "--offline"]
          and gradle[0]["cwd"] == "jarvis-client", gradle)
    check("phone: the notes say Gradle needs the shared cache and is ~2 min",
          any("GRADLE_USER_HOME" in n and "two" in n for n in phone["notes"]),
          phone["notes"])

    ps = GH.affected_checks(["scripts/get-export.ps1",
                             "scripts/rotate-android-signing-key.ps1"])
    check("powershell: .ps1 changes affect powershell-5 and backend",
          "powershell-5" in ps["affected"] and "backend" in ps["affected"],
          ps["affected"])
    ps_cmds = [" ".join(e["argv"]) for e in _by_check(ps)["powershell-5"]]
    check("powershell: the 5.1 parser and both self-tests are suggested",
          any("Parser]::ParseInput" in s for s in ps_cmds)
          and any("get-export.ps1 -SelfTest" in s for s in ps_cmds)
          and any("rotate-android-signing-key.ps1 -SelfTest" in s
                  for s in ps_cmds), ps_cmds)

    cm = GH.affected_checks(["contract/bench-choices.json"])
    check("contract: shared fixtures affect all four readers",
          set(cm["affected"]) == {"rust", "frontend", "backend",
                                  "phone-unit-tests"}, cm["affected"])


def t_docs_only_and_empty_maps_are_honest():
    docs = GH.affected_checks(["docs/README.md",
                               "changelog.d/2026-12-18-a-note.md",
                               "decisions.d/2026-12-18-a-choice.md"])
    check("docs-only: recognised as documentation-only", docs["docs_only"] is True)
    check("docs-only: no required check is claimed as affected",
          docs["affected"] == [], docs["affected"])
    check("docs-only: audit is the informational check",
          docs["informational"] == ["audit"], docs["informational"])
    check("docs-only: CI still reports the unconditional frontend and backend",
          docs["ci_reports"] == ["frontend", "backend"], docs["ci_reports"])
    audit_cmds = [" ".join(e["argv"]) for e in _by_check(docs)["audit"]]
    check("docs-only: docs map / changelog / decisions checks are local targets",
          any("tools/check_docs_map.py" in s for s in audit_cmds)
          and any("tools/roll_changelog.py --check" in s for s in audit_cmds)
          and any("tools/roll_decisions.py --check" in s for s in audit_cmds),
          audit_cmds)
    check("docs-only: the note says CI still runs frontend and backend",
          any("Documentation-only" in n and "frontend and backend" in n
              for n in docs["notes"]), docs["notes"])
    check("docs-only: the text says none affected, docs-only",
          "none (documentation-only change)" in GH.affected_checks_text(docs))

    empty = GH.affected_checks([])
    check("no changed files: the map is empty, not guessed",
          empty["changed"] == [] and empty["affected"] == []
          and empty["docs_only"] is False)
    check("no changed files: CI fails open, so all seven are expected",
          empty["ci_reports"] == list(GH.REQUIRED_CHECKS), empty["ci_reports"])
    check("no changed files: the note says the list was empty",
          any("No changed files" in n for n in empty["notes"]), empty["notes"])

    huge = GH.affected_checks([f"docs/page-{i}.md" for i in range(3000)])
    check("3000+ changed files: CI fails open and all seven are expected",
          huge["ci_reports"] == list(GH.REQUIRED_CHECKS), huge["ci_reports"])
    check("3000+ changed files: the note says so",
          any("3000 or more" in n for n in huge["notes"]), huge["notes"])

    mixed = GH.affected_checks(["backend/jarvis_github.py", "docs/README.md"])
    check("a mixed change is not docs-only",
          mixed["docs_only"] is False and "backend" in mixed["affected"])
    check("the map never puts audit or python-advisories in affected",
          all(not ({"audit", "python-advisories"} & set(
              GH.affected_checks([p])["affected"]))
              for p in ("backend/jarvis_github.py", "tools/check_claims.py",
                        "docs/README.md", "scripts/apply-patches.ps1",
                        "jarvis-desktop/src/main.js", ".github/workflows/ci.yml")))

    norm = GH.affected_checks("backend\\jarvis_github.py\n./docs/README.md\n")
    check("paths are normalized from a text block and backslashes",
          norm["changed"] == ["backend/jarvis_github.py", "docs/README.md"],
          norm["changed"])


def t_the_check_stage_reports_the_map_without_starting_slow_tools():
    plan = GH.affected_checks(["jarvis-client/app/src/main/java/X.kt",
                               "jarvis-desktop/src-tauri/src/lib.rs"])
    check("a phone + Rust change maps to phone-unit-tests and rust",
          "phone-unit-tests" in plan["affected"] and "rust" in plan["affected"],
          plan["affected"])
    check("the map suggests Gradle and Cargo as LOCAL targets",
          any("gradlew.bat" in " ".join(e["argv"])
              for e in _by_check(plan)["phone-unit-tests"])
          and any("cargo" in " ".join(e["argv"]) for e in _by_check(plan)["rust"]))
    commands = GH._check_commands(_TMP, ["jarvis-client/app/src/main/java/X.kt",
                                         "jarvis-desktop/src-tauri/src/lib.rs"],
                                  "0" * 40)
    joined = " ".join(" ".join(c[1]) for c in commands).lower()
    check("the check stage itself does NOT start Gradle or Cargo by default",
          "gradle" not in joined and "cargo" not in joined,
          [c[0] for c in commands])
    check("the check stage still has its fast default checks",
          [c[0] for c in commands][:1] == ["git diff --check"],
          [c[0] for c in commands])
    text = GH.affected_checks_text(["jarvis-client/app/src/main/java/X.kt"])
    check("the plain text names the affected check and the expected CI reports",
          "Affected required CI checks for these files: phone-unit-tests." in text
          and "CI is expected to report:" in text, text)


def t_the_helper_is_pure_and_never_opens_a_socket():
    with NoSocket():
        plan = GH.affected_checks(["backend/jarvis_github.py",
                                   "docs/README.md"])
        text = GH.affected_checks_text(plan)
    check("the map and its text run with no socket and without running anything",
          "backend-windows" in plan["affected"]
          and "Affected required CI checks" in text)
    check("the map carries no verdict/approval fields (it is information only)",
          not ({"ok", "verdict", "approved", "gate"} & set(plan)))


def t_failed_only_is_opt_in_and_uses_githubs_narrow_rerun_endpoint():
    # The default is exactly what it always was: the whole-workflow /rerun.
    default = GH.plan_rerun({"repo": REPO, "run_id": "123456"})
    check("rerun: the default endpoint is still /rerun (unchanged)",
          default.urls() == (
              GH.GITHUB_API + f"/repos/{REPO}/actions/runs/123456/rerun",),
          default.urls())
    check("rerun: the default card still says nothing changes and no code",
          "no code" in GH.describe(default), GH.describe(default)[:500])
    for off in (False, None, "false", "no", ""):
        args = {"repo": REPO, "run_id": "123456"}
        if off is not None:
            args["failed_only"] = off
        r = GH.plan_rerun(args)
        check(f"rerun: failed_only={off!r} leaves the whole-workflow endpoint",
              r.urls() == (
                  GH.GITHUB_API + f"/repos/{REPO}/actions/runs/123456/rerun",),
              r.urls())
    narrow = GH.plan_rerun({"repo": REPO, "run_id": "123456",
                            "failed_only": True})
    card = GH.describe(narrow)
    check("rerun: failed_only=True uses /rerun-failed-jobs, not /rerun",
          narrow.urls() == (
              GH.GITHUB_API
              + f"/repos/{REPO}/actions/runs/123456/rerun-failed-jobs",),
          narrow.urls())
    check("rerun: the narrow card says only the FAILED jobs will run",
          "FAILED jobs" in card and "rerun-failed-jobs" in card, card[:900])
    check("rerun: the narrow card warns CANCELLED jobs are not covered",
          "CANCELLED" in card and "failed_only" in card, card)
    check("rerun: the card notes a superseded run should be cancelled",
          "superseded" in card and "cancel" in card.lower()
          and "newer commit" in card, card)
    check("rerun: the narrow run is still the same action and ask tier",
          narrow.action == GH.ACTION_RERUN
          and GH.tier_for_action(narrow.action) == "ask")
    check("rerun: the narrow form still makes exactly ONE POST and no GET",
          len(narrow.steps) == 1 and narrow.steps[0].method == "POST")
    for bad in ("maybe", "sometimes", 2):
        try:
            GH.plan_rerun({"repo": REPO, "run_id": "123456",
                           "failed_only": bad})
        except GH.GitHubError as exc:
            said = str(exc)
        else:
            said = ""
        check(f"rerun: failed_only={bad!r} is refused, never guessed",
              "failed_only" in said and "Nothing was sent" in said, said)

    # The (pr, check) form uses the same opt-in endpoint. `_resolve_rerun_target`
    # does three GETs against the fake; then the card carries the narrow POST.
    class RerunFake(FakeGitHub):
        def __call__(self, method, url, **kwargs):
            self.calls.append({"method": method, "url": url})
            if "/pulls/12" in url:
                return 200, json.dumps(_pr_doc(self.up))
            if "/check-runs" in url:
                return 200, json.dumps({"check_runs": [{
                    "id": "5", "name": "rust", "status": "completed",
                    "conclusion": "failure",
                    "details_url": "https://github.com/owner/repo/actions/"
                                   "runs/77/job/505"}]})
            if "/actions/runs" in url:
                return 200, json.dumps({"workflow_runs": [{
                    "id": 77, "name": "CI", "run_attempt": 2,
                    "conclusion": "failure"}]})
            return 404, "{}"

    up = _make_upstream("rerun-upstream")
    fake = RerunFake(_pr_doc(up))
    fake.up = up
    with NoSocket(), _Token():
        by_check = GH.plan_rerun({"repo": REPO, "pr": "12", "check": "rust",
                                  "failed_only": "yes"}, fetch=fake)
    check("rerun(pr, check): failed_only=yes narrows the resolved POST too",
          by_check.urls() == (
              GH.GITHUB_API
              + f"/repos/{REPO}/actions/runs/77/rerun-failed-jobs",),
          by_check.urls())
    check("rerun(pr, check): the card shows the narrow mode and the run id",
          "only the failed jobs (rerun-failed-jobs)" in GH.describe(by_check)
          and "Workflow run: 77" in GH.describe(by_check),
          GH.describe(by_check))
    check("rerun(pr, check): planning sent only GETs, nothing written",
          all(c["method"] == "GET" for c in fake.calls), fake.calls)


def main():
    with NoSocket():
        for fn in (t_conflict_uses_the_cache_and_prepare_updates_it_incrementally,
                   t_a_foreign_cache_is_refused_and_the_remote_clone_falls_back,
                   t_dirty_and_foreign_cache_shapes_are_refused,
                   t_fork_protected_and_bad_base_are_refused_before_any_cache_work,
                   t_the_map_covers_all_seven_required_checks_and_local_targets,
                   t_docs_only_and_empty_maps_are_honest,
                   t_the_check_stage_reports_the_map_without_starting_slow_tools,
                   t_the_helper_is_pure_and_never_opens_a_socket,
                   t_failed_only_is_opt_in_and_uses_githubs_narrow_rerun_endpoint):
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


if __name__ == "__main__":
    main()
