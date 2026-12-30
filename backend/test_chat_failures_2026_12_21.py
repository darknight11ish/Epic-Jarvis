"""test_chat_failures_2026_12_21.py - the owner's failed phone chat.

    python -B backend/test_chat_failures_2026_12_21.py

No network, no model, no pytest. Proves:
  * "never mind, ignore this" and friends are dropped, not handed to the model;
  * "allow me to take screenshots in app" reaches the app's own setting;
  * "are PRs ready" / a misheard "poll requests" / "fix failing tests" reach the
    pull request worker, which lists EVERY open pull request (more than 20) with
    its age and check status, and never asks which repository;
  * "which repo is yours" is answered from its own code map.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py", "jarvis_pr_worker.py", "jarvis_agent.py")

import jarvis_github as GH  # noqa: E402
import jarvis_pr_worker as W  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []


def check(label, ok, detail=""):
    (PASSED if ok else FAILED).append(label)
    print(f"  ok   {label}" if ok else f"  FAIL {label} {detail}")


def name_of(text):
    got = Q.match(text)
    return got.name if got else None


print("never mind / ignore / cancel")
for said in ("never mind, ignore this", "Ignore this.", "nevermind ignore that",
             "cancel", "never mind, cancel", "forget I asked"):
    got = Q.match(said)
    check(f"{said!r} is a dismissal", got is not None and got.name == "undo"
          and got.f.get("soft") is True, str(got))
    check(f"{said!r} with nothing to take back is dropped, not sent to the model",
          Q.run(got, None, 0.0, conversation=None).reply == Q.DISMISSED)
check("'forget that' is still memory's word", name_of("forget that") != "undo")

print("screenshots")
for said in ("allow me to take screenshots in app", "allow screenshots in the app",
             "can you allow screenshots in app"):
    got = Q.match(said)
    check(f"{said!r} works the app's own setting", got is not None
          and got.name == "screenshot_set" and got.f.get("allow") is True, str(got))
reply = Q.run(Q.match("allow me to take screenshots in app"), None, 0.0)
check("... naming the setting, asking for its fingerprint, and no Android steps",
      "Allow screenshots while locked" in reply.reply and "fingerprint" in reply.reply
      and "no Android settings" in reply.reply and reply.screenshots == "allow", reply.reply)
check("'don't allow screenshots' is not read as allow", name_of("don't allow screenshots") is None)

print("pull requests")
_real = (GH.connected, Q._github_reads_are_free, W.overview, W.enabled, W._start_sweep)
GH.connected = lambda: True
Q._github_reads_are_free = lambda: True
for said in ("are PRs ready", "are the PRs ready?", "check the poll requests",
             "are there any active poll requests", "show me open pull requests"):
    got = Q.match(said)
    check(f"{said!r} reads the whole list", got is not None and got.name == "github_own_read"
          and got.f.get("shape") == "pulls", str(got))
check("'fix failing tests' is the worker's job", name_of("fix failing tests") == "pr_fix")
check("'how do I merge a pull request' is still the model's",
      name_of("how do I merge a pull request") != "github_own_read")

NOW = time.mktime(time.strptime("2026-12-21 12:00", "%Y-%m-%d %H:%M"))
prs = [{"number": n, "title": f"thing {n}", "created_at": "2026-12-19T10:00:00Z",
        "head": {"sha": f"{n:040x}", "repo": {"full_name": "darknight11ish/Epic-Jarvis"}},
        "base": {"ref": "main", "repo": {"full_name": "darknight11ish/Epic-Jarvis"}}} for n in range(1, 56)]
green = {"check_runs": [{"name": c, "status": "completed", "conclusion": "success"}
                        for c in GH.REQUIRED_CHECKS]}


def fetch(method, url, **_):
    if "/pulls?" in url:
        return 200, json.dumps(prs if "page=1" in url else [])
    if "/check-runs" in url:
        return 200, json.dumps(green)
    if "/status" in url:
        return 200, json.dumps({"statuses": []})
    number = int(url.rstrip("/").rsplit("/", 1)[-1])
    return 200, json.dumps(dict(prs[number - 1], mergeable_state="clean"))


got = W.overview(fetch=fetch, token="ghp_fake_token_for_tests", repo=GH.OWN_REPO, now=lambda: NOW)
text = got.get("text", "")
check("every open pull request is listed (55, not 20)",
      got.get("ok") and all(f"#{n} " in text for n in range(1, 56)), text[:300])
check("... with its age and check status",
      "55 open" in text and "55 ready" in text and "days old" in text, text[:300])
check("no token is said plainly",
      W.overview(token="", repo=GH.OWN_REPO)["ok"] is False)

started = []
W.enabled = lambda: False
W.overview = lambda **_: {"ok": True, "text": "LIST"}
W._start_sweep = lambda *a, **k: started.append(1)
off = Q.run(Q.match("fix failing tests"), None, 0.0).reply
check("with the worker off, nothing starts and it says how to turn it on",
      not started and "turn on the pull request worker" in off and "LIST" in off, off)
W.enabled = lambda: True
on = Q.run(Q.match("fix failing tests"), None, 0.0).reply
check("with it on, one look starts", started == [1] and "Starting a look" in on, on)
GH.connected, Q._github_reads_are_free, W.overview, W.enabled, W._start_sweep = _real

print("its own repository")
for said in ("which repo is yours", "where is your code", "what github repo do you live in"):
    check(f"{said!r} is answered from its own map", name_of(said) == "self_code_repo",
          str(name_of(said)))

import jarvis_agent as AG  # noqa: E402

check("a misheard 'poll requests' still shows the pull request tools",
      "github_pr_scan" in AG.named_action_floor("check the poll requests",
                                                 ["github_pr_scan", "calculator"]))

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
