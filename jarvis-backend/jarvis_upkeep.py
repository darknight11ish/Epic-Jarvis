"""jarvis_upkeep.py - Atlas tidies its own project records, in plain code.

THE OWNER'S PICK (2026-12-27): "what can Atlas do for itself that it relies on
Claude for" - the upkeep chores, without an AI model. "Tidy the project
records" does the records chore (CLAUDE.md: roll the changelog and decision
fragments, refresh the recent-changes module and the two maps) and, after ONE
card, opens ONE pull request with the result.

WHAT IT DOES, IN ORDER
  1. copies the repository from GitHub into Atlas's own scratch folder (the
     owner's checkouts are not touched), on a new branch off `main`;
  2. runs `tools/tidy_records.py` there - the repository's own tools from
     `main`, never from a pull request;
  3. shows one card: the commits, the changed files and the push;
  4. on a yes: one ordinary push of that new branch and one pull request. Never
     a push to main, never a force-push, never a merge. GitHub's checks run on
     it like on any other pull request.
No model is called. The only thing sent anywhere is that branch and that pull
request, to GitHub, after the card.

The card is the existing "open a pull request" action (`github_open_pr`, tier
ask), so there is no new gate row and no standing permission.

Standard library only (and jarvis_github's helpers). No I/O at import.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from typing import Callable, Optional

REPO = "darknight11ish/Epic-Jarvis"
BRANCH = "chore/records-and-generated-refresh-"
SCRIPT = os.path.join("tools", "tidy_records.py")
SCRIPT_TIMEOUT = 900
TITLE = "Records: tidy the changelog, decisions and generated files"

_LOCK = threading.Lock()
_STATE = {"running": False, "last": ""}


def _run_script(folder: str, env: dict) -> tuple:
    """(exit code, what it printed)."""
    done = subprocess.run([sys.executable, "-B", SCRIPT], cwd=folder, env=env,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=SCRIPT_TIMEOUT)
    return done.returncode, (done.stdout or done.stderr or "").strip()


def card_words(branch: str, commits: list, files: list) -> str:
    shown = "\n".join("  " + f for f in files[:20])
    if len(files) > 20:
        shown += "\n  ... and {0} more".format(len(files) - 20)
    return ("Open one pull request on {0} that tidies the project records?\n\n"
            "It pushes the NEW branch {1} and opens the pull request. It does not "
            "change main and does not merge anything.\n\nCommits:\n{2}\n\n"
            "Files ({3}):\n{4}".format(
                REPO, branch, "\n".join("  " + c for c in commits), len(files), shown))


def tidy(*, git: Optional[Callable] = None, fetch: Optional[Callable] = None,
         script: Callable = _run_script, gate_check: Optional[Callable] = None,
         token: Optional[str] = None, now: Optional[float] = None) -> str:
    """Do the chore and return one plain sentence about what happened."""
    import jarvis_github as GH
    git = git or GH._default_git
    fetch = fetch or GH._default_fetch
    if token is None:
        try:
            token = GH._token()
        except Exception:                                   # noqa: BLE001
            token = ""
    if not token:
        return ("GitHub is not connected, so nothing was done. Say \"connect GitHub\" "
                "first.")
    stamp = time.localtime(now if now is not None else time.time())
    branch = BRANCH + time.strftime("%Y-%m-%d-%H%M", stamp)
    folder = os.path.join(GH.scratch_root(), "records-" + time.strftime("%Y%m%d-%H%M%S", stamp))
    if os.path.lexists(folder):
        return "A scratch folder for this already exists, so nothing was done."

    def cleanup() -> None:
        def writable(func, path, _exc):        # git marks its files read-only on Windows
            try:
                os.chmod(path, 0o700)
                func(path)
            except OSError:
                pass
        shutil.rmtree(folder, onerror=writable)

    def run(args: list, what: str, auth: bool = False) -> str:
        code, out, err = git(args, cwd=None if args[0] == "clone" else folder,
                             env=GH._git_auth_env(token) if auth else None)
        if code != 0:
            raise RuntimeError("{0} did not work: {1}".format(
                what, GH._scrub(str(err or out).strip(), token)[-300:]))
        return str(out or "")

    try:
        os.makedirs(GH.scratch_root(), exist_ok=True)
        run(["clone", "https://github.com/{0}.git".format(REPO), folder],
            "copying the repository", auth=True)
        run(["checkout", "-b", branch, "origin/main"], "making the new branch")
        base = run(["rev-parse", "HEAD"], "reading main").strip()
        env = dict(os.environ, **GH._batch_identity())
        code, said = script(folder, env)
        if code != 0:
            return "The records were not tidied. " + said[-400:]
        commits = [c for c in run(["log", "--format=%s", base + "..HEAD"],
                                  "reading the commits").splitlines() if c]
        if not commits:
            return "The project records are already tidy, so there is nothing to do."
        commits.reverse()
        files = run(["diff", "--name-only", base + "..HEAD"], "listing the files").split()

        import jarvis_presets
        check = gate_check or jarvis_presets._gate
        verdict = check(GH.ACTION_OPEN_PR, {"text": card_words(branch, commits, files)},
                        "open a pull request that tidies the project records")
        if not getattr(verdict, "allowed", False):
            return "The card was not approved, so nothing was pushed."

        run(["push", "origin", "HEAD:refs/heads/" + branch], "pushing the branch", auth=True)
        body = {"title": TITLE, "head": branch, "base": "main",
                "body": "Atlas did the records chore with plain code (tools/tidy_records.py); "
                        "no AI model was used.\n\n" + "\n".join("- " + c for c in commits)}
        import json
        status, text = fetch("POST", GH.GITHUB_API + "/repos/{0}/pulls".format(REPO),
                             headers=dict(GH._headers(token),
                                          **{"Content-Type": "application/json"}),
                             body=json.dumps(body).encode("utf-8"), timeout=GH.TIMEOUT)[:2]
        if status < 200 or status >= 300:
            return ("The branch {0} was pushed, but GitHub did not open the pull request "
                    "(status {1}).".format(branch, status))
        try:
            number = str(json.loads(text).get("number") or "")
        except Exception:                                   # noqa: BLE001
            number = ""
        return "I opened pull request{0} with the tidied records. GitHub is checking it now.".format(
            " #" + number if number else "")
    except Exception as exc:                                # noqa: BLE001
        return "The records were not tidied: {0}".format(
            GH._scrub(str(exc), token or "-")[:400])
    finally:
        if os.path.isdir(folder):
            cleanup()


def start(work: Callable = tidy) -> str:
    """Start the chore in the background; the card appears when it is ready."""
    with _LOCK:
        if _STATE["running"]:
            return "I am already tidying the project records."
        _STATE.update(running=True, last="")

    def job() -> None:
        try:
            result = work()
        except Exception as exc:                            # noqa: BLE001
            result = "The records were not tidied ({0}).".format(type(exc).__name__)
        with _LOCK:
            _STATE.update(running=False, last=result)

    threading.Thread(target=job, name="upkeep-records", daemon=True).start()
    return ("I am tidying the project records on a copy. A card will ask you before "
            "anything goes to GitHub. Ask \"how did the records tidy go?\" for the result.")


def status() -> str:
    with _LOCK:
        if _STATE["running"]:
            return "Still tidying the project records, or waiting for your answer on the card."
        return _STATE["last"] or "I have not tidied the project records since Atlas last started."
