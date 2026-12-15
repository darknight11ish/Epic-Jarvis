"""test_device_control_words.py - the owner's own words for switching PC and
phone control, found while measuring both for Atlas Live (2026-12-13).

    python3 backend/test_device_control_words.py

The owner chose to measure the PC and phone control that is already built and
ships OFF, so he can switch it on from Atlas Live. Two sentences he would say
out loud went to the wrong place, and every check below states behaviour that
was WRONG before the fix:

  1. "turn on computer control" was answered by the feature lane: "Click and
     type in another program is a Command-Only ability (runs when you ask, no
     switch needed)". Not true: `control_computer` ships OFF in
     `[tools].enabled`. Only the registry's own "turn on control computer"
     reached the switch. It now reaches the SAME tool-switch lane and card as
     "turn on phone control" (`request_tool_enable`, tier ask, Windows Hello),
     and OFF is the route's instant half.
  2. "add Spotify to my phone apps" was answered by the account-connect lane
     ("Spotify can't be connected yet"), because `spotify` is a later account.
     It is a row in `[phone_apps]`, which the `phone_apps` tool adds with ONE
     card per app, so the quick grammar now leaves it to that tool. "connect
     spotify" still gets the honest account answer.

Nothing here raises a real card: the route is stubbed to one answer.
"""
from __future__ import annotations

import contextlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import jarvis_asks_first as AF  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


WAITING_SAID = ("Waiting for your approval. Approve the card on this PC (Windows "
                "Hello) or on your phone (its fingerprint or PIN), and the AI "
                "model will be offered this tool.")


@contextlib.contextmanager
def switch_route(code=202, out=None, on=False):
    """`tools_status` and `request_tool_enable` stubbed; the lane runs for real."""
    real_status, real_request = AF.tools_status, AF.request_tool_enable
    seen = []
    AF.tools_status = lambda here=False: {"items": [
        {"id": "control_computer", "title": "Control computer", "group": "This PC",
         "on": bool(on), "waiting": False, "last": None}]}
    answer = ((code, out) if out is not None
              else (202, {"ok": True, "waiting": True, "message": WAITING_SAID}))

    def stub(body, **kw):
        seen.append((dict(body or {}), dict(kw)))
        return answer

    AF.request_tool_enable = stub
    Q._TOOL_SWITCH_REPORTED.clear()
    try:
        yield seen
    finally:
        AF.tools_status, AF.request_tool_enable = real_status, real_request
        Q._TOOL_SWITCH_REPORTED.clear()


def say(text, **kw):
    intent = Q.match(text)
    if intent is None:
        return None, None
    return intent, Q.run(intent, None, 0.0, **kw)


print("--- 1. computer control in the owner's words ---")

ON_PHRASES = (
    "turn on computer control",
    "switch on computer control",
    "turn on pc control",
    "enable computer control",
    "activate the computer control tool",
    "let atlas control my computer",
    "let you control my pc",
    "give atlas control of my computer",
    "raise a card for computer control",
    # the registry's own alias still works
    "turn on control computer",
)
for phrase in ON_PHRASES:
    with switch_route() as seen:
        intent, res = say(phrase, peer="127.0.0.1", local=True)
    check(f"'{phrase}' reaches the tool-switch lane",
          intent is not None and intent.name == "tool_switch_offer",
          intent if intent is not None else "nothing (the model)")
    check(f"... for control_computer, ON ({phrase})",
          intent is not None and intent.f.get("tool") == "control_computer"
          and intent.f.get("on") is True, intent.f if intent is not None else None)
    check(f"... and asks the route for exactly that tool ({phrase})",
          seen and seen[0][0] == {"tool": "control_computer", "enabled": True}, seen)

for phrase in ("turn off computer control", "disable pc control",
               "switch off the computer control tool"):
    intent = Q.match(phrase)
    check(f"'{phrase}' is the same lane, OFF",
          intent is not None and intent.name == "tool_switch_offer"
          and intent.f == {"tool": "control_computer", "on": False},
          intent)

with switch_route() as seen:
    intent, res = say("turn on computer control", peer="127.0.0.1", local=True)
check("a raised card answers with the route's own waiting sentence",
      res is not None and "Waiting for your approval" in res.reply,
      res.reply if res is not None else None)
check("... and says nothing is written until a person approves",
      res is not None and "nothing is written until you approve it" in res.reply,
      res.reply if res is not None else None)
check("... and never repeats the false 'no switch needed' sentence",
      res is not None and "no switch needed" not in res.reply.lower(),
      res.reply if res is not None else None)

# Not this lane's: other sentences keep their owners.
for phrase in ("turn on the computer", "turn on phone control",
               "click the save button in notepad"):
    intent = Q.match(phrase)
    tool = intent.f.get("tool") if intent is not None else None
    check(f"'{phrase}' is not claimed as computer control",
          tool != "control_computer", intent)
intent = Q.match("turn on phone control")
check("phone control keeps its own lane",
      intent is not None and intent.f == {"tool": "control_phone", "on": True}, intent)

print()
print("--- 2. adding an app to the phone's list is not an account ---")

for phrase in ("add Spotify to my phone apps",
               "add spotify to the apps on my phone",
               "add youtube music to my phone apps",
               "add maps to my phone"):
    intent = Q.match(phrase)
    check(f"'{phrase}' is not the account-connect lane",
          intent is None or intent.name != "connect_account", intent)

for phrase, want in (("connect spotify", "later"),
                     ("connect my calendar", "card")):
    intent = Q.match(phrase)
    check(f"'{phrase}' still gets the account answer",
          intent is not None and intent.name == "connect_account"
          and intent.f.get("ask") == want, intent)

print()
print("--- 3. the base twin ---")
twin = HERE.parent / "jarvis-backend" / "jarvis_quick.py"
check("jarvis-backend/jarvis_quick.py matches backend/jarvis_quick.py",
      twin.read_bytes() == (HERE / "jarvis_quick.py").read_bytes())

print()
print(f"PASS {len(PASSED)}   FAIL {len(FAILED)}")
if FAILED:
    print()
    for name in FAILED:
        print(f"FAILED: {name}")
sys.exit(1 if FAILED else 0)
