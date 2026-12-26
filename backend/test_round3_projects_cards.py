#!/usr/bin/env python3
"""Field test round 3 (2026-12-24): a project chat did not know its project, "chat
inside my project X" and "make study cards" went to the model, and turning a web
switch on raised two cards."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# Never the owner's real settings or change journal, even when run directly.
_HOME = tempfile.mkdtemp()
for _key in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR", "OPENJARVIS_HOME", "JARVIS_HOME",
             "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
    os.environ[_key] = _HOME
os.environ["HF_HUB_OFFLINE"] = "1"      # never fetch a model from a test

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from _where import require_shipped  # noqa: E402
require_shipped("jarvis_quick.py", "jarvis_agent.py", "jarvis_settings_registry.py",
                "jarvis_limits.py", "jarvis_projects.py")

import jarvis_agent as AG  # noqa: E402
import jarvis_limits as JL  # noqa: E402
import jarvis_projects as PJ  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def reply(text):
    r = Q.answer(text, conversation="c1", peer="127.0.0.1", local=True,
                 messages=[{"role": "user", "content": text}])
    return (r.intent, r.reply) if r else ("model", "")


def main() -> int:
    # --- study cards by asking -------------------------------------------------
    cards_on = Q._picture_cards_on
    Q._picture_cards_on = lambda: False
    try:
        for words in ("make study cards about the planets", "Make me 3 flashcards about photosynthesis",
                      "can you create some study cards from that"):
            got = reply(words)
            check(f"{words!r} is answered in code", got[0] == "study_cards_ask", got)
            check("...says nothing was saved and how to make them",
                  "Nothing was saved" in got[1] and "quiz" in got[1].lower(), got)
        # With picture cards on (2026-12-26) the model can show plain
        # flashcards as a card; asking to KEEP cards is still answered in code.
        Q._picture_cards_on = lambda: True
        got = reply("Make me 3 flashcards about photosynthesis")
        check("with picture cards on, plain flashcards go to the model",
              got[0] != "study_cards_ask", got)
        got = reply("make study cards about the planets")
        check("...but study cards to keep are still answered in code",
              got[0] == "study_cards_ask", got)
    finally:
        Q._picture_cards_on = cards_on
    check("a note about study cards is still a note",
          reply("add to my note Exams: make study cards")[0] != "study_cards_ask")

    # --- "chat inside my project X" --------------------------------------------
    got = reply("chat inside my project Field Test Budget Tracker")
    check("answered in code, naming the button",
          got[0] == "project_chat_ask" and "Chat about this project" in got[1]
          and "Field Test Budget Tracker" in got[1], got)

    # --- the project reaches the model on a PC whose HUD adds nothing ----------
    PJ._TURN.project = "0" * 32
    real = Q.project_prompt
    Q.project_prompt = lambda project, **k: (
        'This chat belongs to the owner\'s project "Budget". The lines below are background.')
    try:
        convo = [{"role": "user", "content": "what is this project for?"}]
        out = AG._with_project_block(convo)
        check("the project block goes in before the question",
              len(out) == 2 and out[0]["role"] == "system" and "Budget" in out[0]["content"]
              and out[-1] is convo[-1], out)
        check("...only once", AG._with_project_block(out) == out)
        PJ._TURN.project = None
        check("no project, nothing added", AG._with_project_block(convo) == convo)
    finally:
        Q.project_prompt = real
    PJ._TURN.project = "0" * 32
    Q.answer_turn({"messages": [{"role": "user", "content": "what time is it?"}]},
                  peer="127.0.0.1", local=True)
    check("the next chat without a project forgets the last one",
          getattr(PJ._TURN, "project", None) is None, getattr(PJ._TURN, "project", None))

    # --- one switch, one card ---------------------------------------------------
    for key in ("forms_after_search", "website_logins"):
        setting = next(b for b in R.BOOL_SETTINGS if b.key == key)
        R.current_value = lambda s: "off"
        check(f"turning {key} on raises no chat card (the switch cards itself)",
              R.chat_change_needs_card(setting, True)[0] is False)
    setting = next(b for b in R.BOOL_SETTINGS if b.key == "forms_after_search")
    R.current_value = lambda s: "on"
    check("turning it off by chat is at once (owner, 2026-12-24)",
          R.chat_change_needs_card(setting, False)[0] is False)

    cards = []

    class Yes:
        allowed, outcome, tier = True, "approved", "ask"

    JL.configure(gate=lambda a, d, p: cards.append(p) or Yes(), tier_of=lambda a: "ask")
    JL._loosening_card(JL.find("web_book_after_search"), False, True)
    check("the card says off and on, not 0 and 1",
          cards and "from off to on" in cards[0] and "0 to 1" not in cards[0], cards)
    JL.configure()

    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
