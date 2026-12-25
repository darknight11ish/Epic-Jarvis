#!/usr/bin/env python3
"""The owner's choice of 2026-12-24: chat may make study cards, after ONE approval card."""
from __future__ import annotations

import os
import sys
import tempfile
import types
from pathlib import Path

_HOME = tempfile.mkdtemp()
for _key in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR", "OPENJARVIS_HOME", "JARVIS_HOME",
             "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
    os.environ[_key] = _HOME
os.environ["HF_HUB_OFFLINE"] = "1"

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from _where import require_shipped  # noqa: E402
require_shipped("jarvis_quiz_tool.py", "jarvis_agent.py", "jarvis_quick.py")

import jarvis_agent as A  # noqa: E402
import jarvis_decks as D  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_quiz_tool as QT  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Decks:
    def __init__(self):
        self.kept = []

    def list_decks(self):
        return {"decks": []}

    def keep(self, spec, cards):
        self.kept.append((spec, cards))
        return len(cards)


CARDS = [{"front": "Red planet?", "back": "Mars"}, {"front": "Biggest planet?", "back": "Jupiter"}]


def ask(outcome="approved", tier="ask", **over):
    seen, decks = [], Decks()
    saved = (QT.CARD_GATE, QT.CARD_TIER, D.get)

    def gate(action, detail, prompt):
        seen.append((action, detail, prompt))
        return types.SimpleNamespace(outcome=outcome, allowed=outcome == "approved", tier=tier)

    QT.CARD_GATE, QT.CARD_TIER, D.get = gate, lambda _a: tier, lambda: decks
    try:
        args = {"op": "cards", "cards": CARDS, "owner_asked": True}
        args.update(over)
        out = QT.run(args)
        QT.wait_for_cards(5)
    finally:
        QT.CARD_GATE, QT.CARD_TIER, D.get = saved
    return out, seen, decks


def main() -> int:
    out, seen, decks = ask()
    check("one approval card is raised", len(seen) == 1, (out, seen))
    prompt = seen[0][2] if seen else ""
    check("it shows every card in full",
          all(c["front"] in prompt and c["back"] in prompt for c in CARDS), prompt)
    check("the answer says nothing is saved yet", "until you approve" in out.get("say", ""), out)
    check("a yes saves both", len(decks.kept) == 1 and len(decks.kept[0][1]) == 2, decks.kept)
    check("marked as the model's own answer key",
          decks.kept and decks.kept[0][1][0]["key_source"] == "model", decks.kept)
    for outcome in ("denied", "timed_out"):
        out, seen, decks = ask(outcome)
        check(f"{outcome}: nothing is saved", decks.kept == [], decks.kept)
    out, seen, decks = ask(tier="auto")
    check("a looser tier saves nothing and raises nothing",
          seen == [] and decks.kept == [] and not out.get("ok"), out)
    out, seen, decks = ask(owner_asked=False)
    check("not asked for by the owner: nothing", seen == [] and not out.get("ok"), out)
    for bad in ([], [{"front": "", "back": "x"}], [{"front": "q", "back": "a"}] * 21, "cards"):
        out, seen, decks = ask(cards=bad)
        check(f"bad cards refused ({str(bad)[:30]})", seen == [] and not out.get("ok"), out)

    # --- the agent: only the owner's own words open it ----------------------
    state, _ = A._prepare_quiz_me({"op": "cards", "cards": CARDS, "owner_asked": True})
    check("a model cannot say the owner asked", state and "owner_asked" not in state["args"], state)
    for words, want in (("make study cards about the planets", True),
                        ("turn that into flashcards", True),
                        ("what is on this page?", False), (None, False)):
        watch = types.SimpleNamespace(newest_own_words=words)
        check(f"owner asked? {words!r}", A._asked_for_study_cards(watch) is want)

    # --- the quick path ------------------------------------------------------
    real = Q._quiz_me_on
    Q._quiz_me_on = lambda: True
    check("with Quiz me on, the sentence goes to the model",
          Q.match("make study cards about the planets") is None)
    Q._quiz_me_on = lambda: False
    got = Q.answer("make study cards about the planets")
    check("with Quiz me off, it says which switch",
          got is not None and "Quiz me" in got.reply and "Nothing was saved" in got.reply, got)
    Q._quiz_me_on = real

    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
