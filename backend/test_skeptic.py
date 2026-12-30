"""test_skeptic.py - the skepticism switch (the owner's ask, 2026-12-29).

    python3 -B backend/test_skeptic.py   (with JARVIS_BACKEND cleared)

Off by default and then nothing is added; on, code decides which turns get the
note: claims, plans, decisions and "check this", never commands or feelings.
What the model does with the note is NOT tested here (tools/skeptic_eval.py).
"""
from __future__ import annotations

import os
import tempfile

os.environ["OPENJARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="skeptic-")

import _where  # noqa: E402,F401
import jarvis_agent as A  # noqa: E402
import jarvis_manner as M  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  [{detail}]"))


def note(text, **kw):
    return M.skeptic_turn(text, **kw)[0]


check("off by default", M.skepticism_level() == "off")
check("...and then even 'check this' adds nothing", note("check this") == "")
check("...and no message is built", A.skeptic_for_turn("I think the earth is flat") == (None, False))

code, out = M.handle_set({"skepticism": "gentle"})
check("gentle is saved", code == 200 and M.skepticism_level() == "gentle", out)
check("a level it does not know is refused", M.handle_set({"skepticism": "max"})[0] == 400)
check("...and nothing changed", M.skepticism_level() == "gentle")
check("the view carries the level and three choices",
      M.view()["skepticism"] == "gentle" and len(M.view()["skepticism_choices"]) == 3)

for text in ("Vaccines cause autism.", "I'm going to put all my savings into one stock",
             "should I update Windows without a backup?", "no, you're wrong about that",
             "check this", "Check this: I will sell my car to a dealer",
             "can you check my plan?"):
    check(f"judged: {text}", note(text).startswith("Skepticism is on (gentle)"), note(text))
for text in ("set a timer for 10 minutes", "what time is it?", "thanks so much",
             "my dog died yesterday", "I got fired and I think I deserved it",
             "check that the door is locked", "check my email"):
    check(f"left alone: {text}", note(text) == "", note(text))
check("'check this' says what to check", M.SKEPTIC_ASKED_NOTE in note("check this"))

check("a distress turn gets nothing", A.skeptic_for_turn("I think my life is falling apart, "
                                                         "I can't cope")[0] is None)
check("a crisis turn gets nothing", A.skeptic_for_turn("I think this is true", crisis=True)
      == (None, False))

M.handle_set({"skepticism": "firm"})
M.set_personality("devils_advocate")
check("the Critic already pushes back: no second note", note("I think this plan is great") == "")
check("...but 'check this' is still answered", note("check this") != "")
M.set_personality("socratic_mentor")
check("a personality that asks is never firmer than gentle",
      note("I think this plan is great").startswith("Skepticism is on (gentle)"))
M.set_personality("warm_peer")
check("firm is firm", note("I think this plan is great").startswith("Skepticism is on (firm)"))

check("no thinking first until it is switched on",
      M.skeptic_turn("I think my plan is really very good")[1] is False)
M.handle_set({"skeptic_check": True})
check("thinks first about a big claim",
      M.skeptic_turn("I think my plan is really very good")[1] is True)
check("...never on a spoken turn",
      M.skeptic_turn("I think my plan is really very good", spoken=True)[1] is False)
check("...never for a command with a preamble",
      M.skeptic_turn("I think I left the lights on, turn them off")[1] is False)

msgs = [{"role": "system", "content": "rules"}, {"role": "user", "content": "I think so"}]
placed = A.with_skeptic_note(msgs, {"role": "system", "content": "S"})
check("the note sits just before the question", [m["content"] for m in placed]
      == ["rules", "S", "I think so"], placed)
check("...and the caller's list is untouched", len(msgs) == 2)

for said, value in (("turn on skepticism", "gentle"), ("skepticism firm", "firm"),
                    ("set skepticism to firm", "firm"), ("turn off skepticism", "off"),
                    ("stop being skeptical", "off")):
    got = Q.match(said)
    check(f"chat: {said}", got is not None and got.name == "settings_choice"
          and got.f == {"key": "skepticism", "value": value}, got)
got = Q.match("be a skeptic")
check("'be a skeptic' is still the Critic personality",
      got is not None and got.name == "personality_set", got)

M.handle_set({"skepticism": "off", "skeptic_check": False})
check("off again adds nothing", note("I think this is true") == "")

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
raise SystemExit(1 if FAILED else 0)
