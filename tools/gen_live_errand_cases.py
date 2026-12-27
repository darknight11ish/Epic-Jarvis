#!/usr/bin/env python3
"""Writes the Live errands' shared table for both apps, and checks it.

    python3 tools/gen_live_errand_cases.py            # write both copies
    python3 tools/gen_live_errand_cases.py --check    # compare only

Live errands (2026-12-19, backend/jarvis_live_errands.py): a job asked for in
Atlas Live ("in the background, ...") keeps running on the PC after the owner
stops talking. The errand itself is the PC's; what each app decides for itself
is small and must be the SAME on both:

  work     the status line: "Listening", "Listening - working on 1 errand",
           "Waiting for you: an errand needs your tap on its card", "Your
           errand is done - the answer is in the chat", and after Live has
           ended "Atlas is still working on 1 errand from Live" - with
           whether a Stop errand button belongs beside it
  reply    a Live reply that carries `live_errand` is an ERRAND, not an
           answer: the app starts it and listens again
  words    the fixed lines the apps say and show (the PC's own SAY, SEEN,
           NOTICE and STOP_BUTTON), so neither app can drift from them
  slow     slow Live answers (2026-12-26): when an app asks "Should I keep
           working on it in the background?" or moves the answer itself
           (slow_step), and how it reads the owner's answer (slow_reply)

The desktop reads jarvis-desktop/tests/fixtures/live-errand-cases.json
(tests/live-errands.mjs); the phone reads the same bytes from
app/src/test/resources/contract/ (LiveErrandsTest.kt). backend/
test_live_errands.py fails when either copy is stale.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import jarvis_live_errands as E  # noqa: E402

DESKTOP = ROOT / "jarvis-desktop" / "tests" / "fixtures" / "live-errand-cases.json"
PHONE = (ROOT / "jarvis-client" / "app" / "src" / "test" / "resources" / "contract"
         / "live-errand-cases.json")
COPIES = (DESKTOP, PHONE)


def _errands(working=0, waiting=0, ready=0) -> dict:
    return {"working": working, "waiting": waiting, "ready": ready, "items": []}


def statuses() -> dict:
    on_desk = {"state": "on", "on": True, "device": "desktop"}
    on_phone = {"state": "on", "on": True, "device": "phone"}
    off = {"state": "off", "on": False, "device": None}
    ended_desk = {"state": "ended", "on": False, "device": None, "ended_device": "desktop"}
    return {
        "on the PC, nothing running": {**on_desk, "errands": _errands()},
        "on the PC, an older PC (no errands key)": dict(on_desk),
        "on the PC, one working": {**on_desk, "errands": _errands(working=1)},
        "on the PC, two working": {**on_desk, "errands": _errands(working=2)},
        "on the PC, one waiting on a card": {**on_desk, "errands": _errands(waiting=1)},
        "on the PC, one done and not heard": {**on_desk, "errands": _errands(ready=1)},
        "on the PC, one working and one done": {**on_desk,
                                                "errands": _errands(working=1, ready=1)},
        "on the phone, one working": {**on_phone, "errands": _errands(working=1)},
        "on the phone, nothing running": {**on_phone, "errands": _errands()},
        "off, one working": {**off, "errands": _errands(working=1)},
        "off, two working": {**off, "errands": _errands(working=2)},
        "off, one waiting on a card": {**off, "errands": _errands(waiting=1)},
        "off, one done": {**off, "errands": _errands(ready=1)},
        "off, nothing": {**off, "errands": _errands()},
        "ended here, one working": {**ended_desk, "errands": _errands(working=1)},
        "junk counts": {**on_desk, "errands": {"working": "2", "waiting": True,
                                               "ready": -1}},
        "junk errands": {**on_desk, "errands": ["working"]},
        "no status at all": None,
    }


def build() -> dict:
    S = statuses()
    work = []
    for name, st in S.items():
        for me in ("desktop", "phone"):
            work.append({"name": f"{name}, on the {me}", "status": name, "me": me,
                         "thinking": False, "card_shown": False,
                         "want": E.work(st, me)})
    for name in ("on the PC, nothing running", "on the PC, one working"):
        work.append({"name": f"{name}, on the desktop, thinking", "status": name,
                     "me": "desktop", "thinking": True, "card_shown": False,
                     "want": E.work(S[name], "desktop", thinking=True)})
        work.append({"name": f"{name}, on the desktop, a card on screen", "status": name,
                     "me": "desktop", "thinking": False, "card_shown": True,
                     "want": E.work(S[name], "desktop", card_shown=True)})
    reply = [
        {"name": "an errand", "heard": {"ok": True, "owner": True, "available": True,
                                         "text": "Research budget 4K monitors",
                                         "live": "on", "live_errand": True},
         "want": "errand"},
        {"name": "an ordinary question", "heard": {"ok": True, "owner": True,
                                                    "available": True, "text": "What time is it",
                                                    "live": "on", "live_errand": False},
         "want": "answer"},
        {"name": "an errand with no words is not one",
         "heard": {"ok": True, "owner": True, "available": True, "text": "  ",
                   "live": "on", "live_errand": True},
         "want": "listen"},
        {"name": "an errand that ended Live is the end",
         "heard": {"ok": True, "owner": True, "available": True, "text": "x y z",
                   "live": "ended", "live_errand": True, "live_say": "Okay. Live ended."},
         "want": "end"},
    ]
    return {
        "_": ("Written by tools/gen_live_errand_cases.py from backend/jarvis_live_errands.py "
              "- do not edit by hand. Live errands (2026-12-19): the status line both apps "
              "show and the fixed words they say."),
        "say": dict(E.SAY),
        "seen": dict(E.SEEN),
        "notice": dict(E.NOTICE),
        "stop_button": E.STOP_BUTTON,
        "event": E.EVENT,
        "dos": list(E.DOS),
        "statuses": S,
        "work": work,
        "reply": reply,
        "slow": slow(),
    }


def slow() -> dict:
    """Slow Live answers (2026-12-26): when each app asks or moves an answer
    on its own, and how it reads the owner's answer to "Should I keep working
    on it in the background?"."""
    steps = []
    for choice in ("said", "ask", "hand_off", "bogus", None):
        for waited in (5, 9.9, 10, 25):
            steps.append({"choice": choice, "waited_s": waited, "words_came": False,
                          "offered": False, "card_shown": False, "working": 0})
    for choice in ("ask", "hand_off"):
        for flag in ("words_came", "offered", "card_shown"):
            steps.append({"choice": choice, "waited_s": 15, "words_came": flag == "words_came",
                          "offered": flag == "offered", "card_shown": flag == "card_shown",
                          "working": 0})
        for working in (1, 2, 3):
            steps.append({"choice": choice, "waited_s": 15, "words_came": False,
                          "offered": False, "card_shown": False, "working": working})
    for c in steps:
        c["want"] = E.slow_step(c["choice"], c["waited_s"], words_came=c["words_came"],
                                offered=c["offered"], card_shown=c["card_shown"],
                                working=c["working"])
    replies = ["Yes.", "yeah", "Okay", "ok go ahead", "Sure, thanks", "Um, yes please",
               "Atlas, keep going please", "In the background.", "Yes, in the background",
               "Hand it off", "Do it in the background", "carry on", "Yes \u2019 go ahead",
               "No.", "Nope", "No thanks, Atlas", "I'll wait", "I\u2019ll wait", "Wait here",
               "so um no", "Not now", "", "   ", "please", "What's the weather in Paris?",
               "Tell me about Rome instead", "yes but also check my calendar for tomorrow please",
               "no I meant the other one", "background music please"]
    return {
        "seconds": E.SLOW_SECONDS,
        "choices": list(E.SLOW_CHOICES),
        "default": E.SLOW_DEFAULT,
        "step": steps,
        "reply": [{"text": t, "want": E.slow_reply(t)} for t in replies],
    }


def document() -> str:
    return json.dumps(build(), indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    doc = document()
    if "--check" in sys.argv:
        bad = [p for p in COPIES
               if not p.exists() or p.read_text(encoding="utf-8") != doc]
        for p in bad:
            print(f"STALE {p.relative_to(ROOT)} - run python3 tools/gen_live_errand_cases.py")
        if not bad:
            print("live-errand-cases.json: both copies match")
        return 1 if bad else 0
    for p in COPIES:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(doc, encoding="utf-8", newline="\n")
        print(f"wrote {p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
