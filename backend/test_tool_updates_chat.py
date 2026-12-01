"""test_tool_updates_chat.py - "check for tool updates" works from chat.

    python -B backend/test_tool_updates_chat.py

The owner (2026-12-01): the tool updater must work in Settings AND by asking
Atlas in chat. Until now the sentence only described the Settings button. Now:

1. the sentence runs the SAME `jarvis_tool_updates.request_check` the button
   runs - so the first time ever it raises the same one card, and it never
   installs anything;
2. while a check runs, chat says so; a fresh report is read back instead of
   starting another check, with the newer versions named;
3. a refusal (tier, Lockdown) is said plainly, never dressed up as a check.

A fake `jarvis_tool_updates` is used throughout: nothing goes online.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py")
os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="toolupchat_")

import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []
FAKE = types.ModuleType("jarvis_tool_updates")
STATE = {"view": {}, "answer": (202, {"ok": True, "waiting": True}), "calls": 0}


def _request_check(body=None):
    STATE["calls"] += 1
    return STATE["answer"]


FAKE.view = lambda: dict(STATE["view"])
FAKE.request_check = _request_check
sys.modules["jarvis_tool_updates"] = FAKE


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def reply(text):
    i = Q.match(text)
    r = Q.run(i, None, time.time()) if i is not None else None
    return i, (getattr(r, "reply", "") if r is not None else "")


def t_the_sentence_runs_the_check():
    for said in ("check for tool updates", "are my tools up to date",
                 "can you check for tool updates", "update my tools"):
        i = Q.match(said)
        check(f"{said!r} is the run, not the description",
              i is not None and i.name == "tool_updates_run", repr(i))
    check("'check for updates' is still the app's own update question",
          getattr(Q.match("check for updates"), "name", "") != "tool_updates_run")
    check("the run is not filed as a read-only answer",
          "tool_updates_run" not in Q.READ_ONLY_INTENTS)


def t_first_time_raises_the_one_card():
    STATE.update(view={}, answer=(202, {"ok": True, "waiting": True}), calls=0)
    _, words = reply("check for tool updates")
    check("the same request_check the button uses was called once", STATE["calls"] == 1)
    check("it says a card was raised, and that nothing is installed",
          "approval card" in words and "Nothing is ever installed" in words, words)


def t_approved_starts_and_running_says_so():
    STATE.update(view={}, answer=(202, {"ok": True, "checking": True}), calls=0)
    _, words = reply("check for tool updates")
    check("an approved check starts", STATE["calls"] == 1 and "now" in words, words)
    STATE.update(view={"checking": True}, calls=0)
    _, words = reply("check for tool updates")
    check("a running check is not started twice", STATE["calls"] == 0 and "running" in words,
          words)


def t_a_fresh_report_is_read_back():
    report = {"checked_at": time.time() - 30,
              "summary": "2 of your 40 tools have a newer version.",
              "groups": [{"items": [
                  {"name": "fakepkg", "current": "1.0", "latest": "1.2", "outdated": True},
                  {"name": "steadypkg", "current": "3.0", "latest": "3.0", "outdated": False},
              ]}, {"items": [
                  {"name": "fakecrate", "current": "0.4.0", "latest": "0.5.0",
                   "outdated": True}]}]}
    STATE.update(view={"report": report}, calls=0)
    _, words = reply("are my tools up to date")
    check("a fresh report is read, not re-checked", STATE["calls"] == 0, words)
    check("... with its summary and the newer versions named",
          "2 of your 40" in words and "fakepkg 1.0 to 1.2" in words
          and "fakecrate 0.4.0 to 0.5.0" in words and "steadypkg" not in words, words)
    report["checked_at"] = time.time() - 7200
    STATE.update(view={"report": report}, answer=(202, {"ok": True, "checking": True}))
    reply("check for tool updates")
    check("an old report starts a new check", STATE["calls"] == 1)


def t_a_refusal_is_said_plainly():
    STATE.update(view={}, answer=(503, {"ok": False, "error": "it needs a person's yes"}))
    _, words = reply("check for tool updates")
    check("the refusal is said, not dressed up", "did not start" in words
          and "person's yes" in words, words)


if __name__ == "__main__":
    for fn in (t_the_sentence_runs_the_check, t_first_time_raises_the_one_card,
               t_approved_starts_and_running_says_so, t_a_fresh_report_is_read_back,
               t_a_refusal_is_said_plainly):
        print(f"\n--- {fn.__name__} ---")
        fn()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
    sys.exit(1 if FAILED else 0)
