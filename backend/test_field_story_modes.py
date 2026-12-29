"""The words from the 2026-12-28 field test: a mode that holds a tool back is
named, and "write Rosa's story for me" gets the Story desk's own answer.

Run: python -B backend/test_field_story_modes.py
"""
import os
import sys
import tempfile

os.environ["OPENJARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="field-story-")
import _where  # noqa: E402,F401

import jarvis_agent as A  # noqa: E402
import jarvis_story_desk as D  # noqa: E402
import jarvis_story_people as P  # noqa: E402

PASSED = FAILED = 0


def check(name, cond, detail=""):
    global PASSED, FAILED
    PASSED, FAILED = PASSED + bool(cond), FAILED + (not cond)
    print(("ok    " if cond else "FAIL  ") + name + ("" if cond else f"   got: {detail}"))


A._mode_holding = lambda tool: "Study"
lines = A._off_tool_lines("send an email to Sam saying hi", [], enabled=set())
check("the line names the mode, not a Settings switch",
      lines and "Study mode" in lines[0] and "Settings" not in lines[0], lines)
check("and is not said twice", A._already_said_off("Study mode is holding email back.", lines[0]), lines)
hint = A._off_tool_hint("send an email to Sam saying hi", enabled=set(), raw=set())
check("the model is told the same", "Study mode" in hint and "What asks first" not in hint, hint)

D.root = lambda must=True: "desk"
P._named = lambda who: "Rosa" if who.lower() == "rosa" else None
check("a named person's story", P.hear("write Rosa's story for me") == {"desk_help": "write"},
      P.hear("write Rosa's story for me"))
check("a made-up character is left to the model", P.hear("write Smaug's story for me") is None,
      P.hear("write Smaug's story for me"))

D._CARD.update(busy=False, said="Started turning 1 recording(s) into transcripts.")
check("the started message stays while it works", D._card_said([{"transcript": "working"}]))
check("and goes once it is done", D._card_said([{"transcript": "ready"}]) == "")

print(f"{PASSED} passed, {FAILED} failed")
sys.exit(1 if FAILED else 0)
