"""test_tool_updates_apply.py - updating tools, one card each (2026-12-11).

    python -B backend/test_tool_updates_apply.py

The owner: update every applicable tool, "but ask with a card first". Proves:
1. only what the last check listed as outdated can be updated, and a Python
   package under the seven-day wait is held back;
2. every update raises its OWN card (modify_own_code / download_model) and a
   no (or a non-ask tier) runs nothing and ends the run;
3. the runner is only reached after a yes; a failed runner is said, not hidden;
4. the model check has its own one-time card, then folds into the report;
5. chat: "update my tools" reaches request_apply, nothing is updated without a
   check, and the phrases do not steal "update jarvis".
No network, no pip, no Ollama is touched: every fetch and runner is a fake.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace as NS

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="toolupapply_")
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_tool_updates.py")
import jarvis_tool_updates as TU  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def yes(a, d, p):
    return NS(allowed=True, outcome="approved", tier="ask")


def no(a, d, p):
    return NS(allowed=False, outcome="denied", tier="ask")


def report(py_age=30, model_outdated=True):
    return {"checked_at": time.time(), "summary": "x", "groups": [
        {"ecosystem": "Python packages", "items": [
            {"name": "filelock", "current": "3.0.0", "latest": "3.1.0", "outdated": True,
             "target": "3.1.0", "released": "2026-11-01", "age_days": py_age,
             "eligible_after_7_days": py_age >= 7, "bump": "minor", "advisories": []},
            {"name": "idna", "current": "3.0", "latest": "3.0", "outdated": False}],
         "unreachable": []},
        {"ecosystem": "Ollama models", "items": [
            {"name": "qwen3:8b", "current": "aaa", "latest": "bbb",
             "outdated": model_outdated, "target": "qwen3:8b"}], "unreachable": []},
        {"ecosystem": "Rust crates", "items": [
            {"name": "serde", "current": "1.0.1", "latest": "1.0.2", "outdated": True,
             "target": "1.0.2"}], "unreachable": []}]}


def run(body, gate, tier="ask", runner=None, rep=None):
    TU._reset_for_tests()
    TU._R_STATE["report"] = rep if rep is not None else report()
    ran, seen = [], []

    def g(a, d, p):
        seen.append((a, d, p))
        return gate(a, d, p)

    def r(item):
        ran.append(item["name"])
        return {"ok": True}
    out = TU.request_apply(body, gate=g, tier_of=lambda a: tier, spawn=lambda fn: fn(),
                           runner=runner or r)
    return out, ran, seen


# 1. scope
out, ran, seen = run({"kind": "all"}, yes)
check("one card per update, python then model, never the Rust crate",
      ran == ["filelock", "qwen3:8b"] and [s[0] for s in seen] ==
      ["modify_own_code", "download_model"], f"{ran} {seen}")
check("the python card names the package, both versions and the advisory line",
      "filelock" in seen[0][2] and "3.0.0" in seen[0][2] and "3.1.0" in seen[0][2]
      and "no advisory" in seen[0][2])
check("the reply says what is never updated", "Rust" in out[1]["not_updated"])
out, ran, _ = run({"kind": "python", "name": "idna"}, yes)
check("an up-to-date package cannot be updated", out[0] == 409 and ran == [])
out, ran, _ = run({"kind": "python", "name": "evil; rm -rf"}, yes)
check("a name the check never listed cannot be updated", out[0] == 409 and ran == [])
out, ran, _ = run({"kind": "python"}, yes, rep=report(py_age=3))
check("a package under the seven-day wait is held back, no card",
      out[0] == 409 and ran == [] and "seven-day" in out[1]["skipped"][0]["why"])
out, ran, _ = run({"kind": "all"}, yes, rep=report(py_age=3))
check("the model still updates when only the package is held back",
      ran == ["qwen3:8b"] and out[1]["skipped"][0]["name"] == "filelock")
out, ran, _ = run({"kind": "bogus"}, yes)
check("a bad kind is refused", out[0] == 400)
TU._reset_for_tests()
out = TU.request_apply({"kind": "all"}, gate=yes, spawn=lambda fn: fn())
check("no check yet -> nothing to update", out[0] == 409)

# 2. a no
out, ran, seen = run({"kind": "all"}, no)
check("a no runs nothing and ends the run (second card never raised)",
      ran == [] and len(seen) == 1 and TU.apply_view()["results"][0]["outcome"] == "denied"
      and not TU.apply_view()["running"])
out, ran, seen = run({"kind": "all"}, yes, tier="notify")
check("a non-ask tier runs nothing", ran == [] and not seen
      and TU.apply_view()["results"][0]["outcome"] == "refused")
out, ran, seen = run({"kind": "all"}, lambda a, d, p: NS(allowed=True, tier="auto"))
check("an auto-allowed verdict is not a person's yes", ran == [])

# 3. runner
out, ran, _ = run({"kind": "python"}, yes, runner=lambda i: {"ok": False, "why": "boom"})
check("a failed install is reported as failed with its reason",
      TU.apply_view()["results"][0]["outcome"] == "failed"
      and TU.apply_view()["results"][0]["why"] == "boom")
def raiser(i):
    raise RuntimeError("x")
out, ran, _ = run({"kind": "all"}, yes, runner=raiser)
check("a crashing runner never wedges the worker",
      not TU.apply_view()["running"] and len(TU.apply_view()["results"]) == 2)
check("the view carries the apply state", "apply" in TU.view())

import subprocess  # noqa: E402
_calls = []
_real = subprocess.run
subprocess.run = lambda cmd, **kw: (_calls.append((cmd, kw)) or NS(returncode=0, stdout="", stderr=""))
_iv = TU._installed_version
TU._installed_version = lambda n: "3.1.0"
try:
    res = TU._default_runner({"kind": "python", "name": "filelock", "target": "3.1.0"})
finally:
    subprocess.run, TU._installed_version = _real, _iv
check("the runner pins the exact version, as a list, with no shell",
      res["ok"] and _calls[0][0][-1] == "filelock==3.1.0" and _calls[0][0][1:4] == ["-m", "pip", "install"]
      and _calls[0][1].get("shell") is False)

# 4. model check
TU._reset_for_tests()
loc = lambda: [{"name": "a:1", "digest": "d1" * 32}, {"name": "hf.co/x/y", "digest": "z"},
               {"name": "b:2", "digest": "e" * 64}]
reg = lambda ref: {"a:1": "d1" * 32, "b:2": "f" * 64}[ref]
code, o = TU.request_models_check(gate=no, tier_of=lambda a: "ask", local_models=loc,
                                  registry_digest=reg)
check("a no to the model check checks nothing", o.get("declined") and not TU.models_approved())
code, o = TU.request_models_check(gate=yes, tier_of=lambda a: "ask", local_models=loc,
                                  registry_digest=reg)
g = o["group"]
check("the model check flags only the changed digest and skips non-library models",
      [(i["name"], i["outdated"]) for i in g["items"]] == [("a:1", False), ("b:2", True)]
      and g["unreachable"][0]["name"] == "hf.co/x/y")
check("the yes is remembered, and the report now holds the group",
      TU.models_approved() and any(x["ecosystem"] == "Ollama models"
                                   for x in TU.last_report()["groups"]))
cards = []
TU.request_models_check(gate=lambda a, d, p: cards.append(1) or yes(a, d, p),
                        tier_of=lambda a: "ask", local_models=loc, registry_digest=reg)
check("it never asks again once approved", cards == [])
check("approving the models check does not approve the main check", not TU.approved())
TU._set_approved()
check("the main flag survives alongside", TU.approved() and TU.models_approved())
code, o = TU.request_models_check(gate=yes, tier_of=lambda a: "ask",
                                  local_models=lambda: 1 / 0, registry_digest=reg)
check("Ollama down is said, not a crash", o["group"]["available"] is False)

# 5. chat
import jarvis_quick as Q  # noqa: E402
for text, kind in (("update my tools", "all"), ("can you update your tools?", "all"),
                   ("update my models", "model"), ("update all my python packages", "python")):
    i = Q.match(text)
    check(f"chat: {text!r} -> tool_updates_apply/{kind}",
          i is not None and i.name == "tool_updates_apply" and i.f["kind"] == kind)
check("chat: 'update jarvis' keeps its own path", Q.match("update jarvis").name == "update_start")
check("chat: 'check for tool updates' keeps its own path",
      Q.match("check for tool updates").name == "tool_updates_run")
TU._reset_for_tests()
r = Q.run(Q.match("update my tools"), None, time.time())
check("chat without a check says to check first", "check for tool updates" in r.reply)

# the finished report survives a restart (kept on disk, read once)
TU._reset_for_tests()
rep0 = report()
TU._save_report(rep0)
check("a saved report is written to the settings folder", TU.report_path().is_file())
TU._R_STATE["report"] = None
TU._R_STATE["loaded"] = False          # what a fresh start looks like
back = TU.last_report()
check("after a restart the last report is still there", back == rep0, str(back)[:120])
TU._reset_for_tests()
check("a reset test never reads the old file", TU.last_report() is None)
TU.report_path().write_text("not json", encoding="utf-8")
TU._R_STATE["loaded"] = False
check("a damaged report file reads as no report", TU.last_report() is None)

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
if FAILED:
    print("failed: " + "; ".join(FAILED))
    sys.exit(1)
