#!/usr/bin/env python3
"""test_ability_check.py - chat and Live know about, and can change, everything.

    python -B backend/test_ability_check.py

A NEW TOOL, SETTING OR FEATURE FAILS HERE until it has
  * a sentence about it that chat answers without guessing,
  * a sentence that changes it, or a written reason why not
    (jarvis_ability_check.WHY, or the feature list's own reason),
  * the same answer as Live hears it, or a written reason (LIVE_WHY).

Also proves: the self-check runs no action and opens no connection, keeps one
result per version, names what is new, and its chat sentences are answered.
"""
from __future__ import annotations

import os
import socket
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="jarvis-ability-check-")
for _k in ("JARVIS_CONFIG_DIR", "OPENJARVIS_CONFIG_DIR", "JARVIS_DATA_DIR",
           "JARVIS_HOME", "OPENJARVIS_HOME", "JARVIS_LOG_DIR"):
    os.environ[_k] = _TMP

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))
import _where                                                    # noqa: E402

_where.require_shipped("jarvis_ability_check.py", "jarvis_quick.py",
                       "jarvis_agent.py", "jarvis_settings_registry.py",
                       "jarvis_feature_guide.py")

import jarvis_ability_check as C                                 # noqa: E402
import jarvis_agent as A                                         # noqa: E402
import jarvis_quick as Q                                         # noqa: E402


def _no_network(*_a, **_k):
    raise AssertionError("the self-check must not open a connection")


def _no_run(*_a, **_k):
    raise AssertionError("the self-check must not run anything")


socket.socket.connect = _no_network


def _appearance_faces():
    """What the running server would list. The suite runner copies backend/
    alone, with no visual spec beside it, so no face could be named."""
    return [{"id": "arc", "name": "Arc"}, {"id": "orbit", "name": "Orbit"}]


_answer, Q.answer = Q.answer, _no_run

FAILED = []


def check(name: str, ok, detail="") -> None:
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        FAILED.append(name)


rows = C.items()
keys = {i.key for i in rows}
check("every tool is in the check", {f"tool:{t}" for t in A.TOOLS} <= keys)
result = C.check()
check(f"chat and Live understand all {result['tried']} items", not result["gaps"],
      "add words for it, or a reason in jarvis_ability_check.WHY: "
      + repr(result["gaps"][:20]))
stale = sorted((set(C.WHY) | set(C.SENTENCES) | set(C.LIVE_WHY)) - keys)
check("no written reason or sentence names a thing that is gone", not stale, stale)

# A new tool with no words and no reason is caught.
A.TOOLS["shiny_new_thing"] = A.TOOLS["send_email"]
new = C.check({"tool:shiny_new_thing"})
check("a new tool with no way to switch it is a gap",
      [w for _n, w, _s in new["gaps"]] == ["change"], new)
del A.TOOLS["shiny_new_thing"]

# After an update: the first run calls nothing new, the next one names it.
matcher = Q.match
C.check = lambda keys=None, matcher=None: {"tried": 1, "gaps": [], "by_design": []}
first = C.after_update("1.0", matcher)
check("the first run has nothing to call new", first and first["new"] == [], first)
check("the same version is checked once", C.after_update("1.0") is None)
A.TOOLS["shiny_new_thing"] = A.TOOLS["send_email"]
second = C.after_update("1.1")
check("the next version names what is new",
      second and second["new"] == ["shiny new thing"], second and second["new"])
del A.TOOLS["shiny_new_thing"]
check("'what's new?' gets one line about it",
      C.news_line() == "New in me since the last update: shiny new thing.", C.news_line())
check("and stops after two weeks", C.news_line(now=second["at"] + 15 * 86400) == "")

for said, want in (("what can't you do yet?", "ability_check"),
                   ("hey atlas what can you not do yet", "ability_check"),
                   ("what is motion set to?", "setting_about"),
                   ("set the font to atlas", "app_setting"),
                   ("what's new?", "missed")):
    got = Q.match(said)
    check(f"{said!r} is answered here", got is not None and got.name == want, got)
check("'what is love?' is left to the model", C.match("what is love?") is None)

C._version = lambda: "1.1"
Q.answer = _answer
C._load_real, C.start = C._load, lambda delay=0: None
reply = Q.answer("what can't you do yet?")
check("the reply is short and offers to change nothing",
      reply is not None and "I changed nothing" in reply.reply
      and len(reply.reply) < 700, reply and reply.reply)

# The two replies that add the news line (a NameError hid here until it was
# non-empty).
for said in ("what's new?", "what did i miss", "what's new in you"):
    try:
        got = Q.answer(said)
        ok, detail = bool(got) and "New in me since" in got.reply, got and got.reply
    except Exception as exc:                                  # noqa: BLE001
        ok, detail = False, repr(exc)
    check(f"{said!r} replies with the news line", ok, detail)

print(f"\n{len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
