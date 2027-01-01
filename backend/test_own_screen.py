"""Voice and chat control of Atlas's own screens (jarvis_own_screen.py)."""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("JARVIS_HOME", tempfile.mkdtemp())

import jarvis_answer_buttons as AB
import jarvis_own_screen as OS
import jarvis_quick as Q

FAILS = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        FAILS.append(name)


def turn(text, provenance="typed", private=False, **extra):
    body = {"messages": [{"role": "user", "content": text, "provenance": provenance, **extra}]}
    if private:
        body["private"] = True
    return Q.answer_turn(body, private=private)


def acts(res):
    return [] if res is None else list(res.screen_control)


for said, want in [
    ("close that", {"action": "close"}),
    ("Hey Atlas, close this window.", {"action": "close"}),
    ("close settings", {"action": "close", "name": "settings"}),
    ("go back", {"action": "back"}),
    ("can you go back a page please", {"action": "back"}),
    ("scroll down", {"action": "scroll", "dir": "down"}),
    ("scroll up a bit", {"action": "scroll", "dir": "up"}),
    ("scroll to the top", {"action": "scroll", "dir": "top"}),
    ("page down", {"action": "scroll", "dir": "down"}),
    ("press History", {"action": "press", "name": "history"}),
    ("click the refresh button", {"action": "press", "name": "refresh"}),
    ("switch to the memory tab", {"action": "press", "name": "memory"}),
    ("Type Hello There.", {"action": "type", "text": "Hello There"}),
    ("type in buy oat milk into the box", {"action": "type", "text": "buy oat milk"}),
    ("type remind me to call Mum at 6", {"action": "type", "text": "remind me to call Mum at 6"}),
    ("type this: casting in python?", {"action": "type", "text": "casting in python?"}),
    ("press the release notes button", {"action": "press", "name": "release notes"}),
    ("type this: of mice and men", {"action": "type", "text": "of mice and men"}),
    ("type hello and then goodbye", {"action": "type", "text": "hello and then goodbye"}),
]:
    res = turn(said)
    got = [{k: (v.lower() if k == "name" else v) for k, v in a.items()} for a in acts(res)]
    check(f"{said!r}", got == [want], f"{getattr(res, 'intent', None)} {acts(res)}")

# Both ways of saying it: typed and spoken, never anything else.
check("spoken works", acts(turn("scroll down", "voice")) == [{"action": "scroll", "dir": "down"}])
for tag in ("paste", "shared", "clipboard", "picture_caption", "voice_unverified"):
    check(f"never from {tag}", not acts(turn("press History", tag)))
    check(f"never from {tag} (type)", not acts(turn("type hello", tag)))
check("never untagged", not acts(Q.answer_turn(
    {"messages": [{"role": "user", "content": "close that"}]})))

# Not screen commands.
for said in ("type of dog is a corgi?", "type up my notes", "tap water is bad",
             "what does scroll mean", "how do I go back to school",
             "Type error on line 3, how do I fix it?", "type casting in python",
             "type hints in python", "type safety", "type 2 diabetes diet",
             "type are you free tonight?", "press release about our project",
             "press release", "press conference today", "click and collect near me"):
    check(f"not ours: {said!r}", OS.parse(said) is None, OS.parse(said))
check("'press play' is not a button", OS.parse("press play") is None)

# Words never pressed.
for name in ("approve", "the approve button", "deny", "send", "delete", "forget", "pay",
             "install", "pair", "yes", "turn off app lock", "save"):
    res = turn(f"press {name}")
    check(f"never press {name!r}", not acts(res), acts(res))
res = turn("press approve")
check("says why", res is not None and "Nothing was pressed" in res.reply,
      getattr(res, "reply", None))

# The words to type are not put in the reply.
res = turn("type the secret garden story")
check("no echo", res is not None and "garden" not in res.reply, getattr(res, "reply", ""))
res = turn("type " + "x" * 400)
check("too long refused", res is not None and not acts(res))

# A private chat: close, back, scroll only.
for said, ok in [("close that", True), ("go back", True), ("scroll down", True),
                 ("type hello", False), ("press history", False)]:
    res = turn(said, private=True)
    check(f"private {said!r}", res is not None and bool(acts(res)) == ok,
          getattr(res, "reply", None))

# One request in a message that holds two: nothing is lost.
res = turn("set a timer for 5 minutes and type hello")
check("type is never split", acts(res) in ([], [{"action": "type", "text": "hello"}]), acts(res))

check("route field", Q.route_fields(turn("go back")).get("screen_control") == [{"action": "back"}])
check("no route field otherwise", "screen_control" not in Q.route_fields(turn("what time is it")))
check("learner skips it", Q.is_command("type my name is Sam"))

# A model-written option never becomes a button that drives the screen.
check("no button drives the screen", AB.buttons_for(
    "Which one?\n- press History\n- Leave it", prefs=dict(AB.DEFAULTS)) is None)
check("ordinary buttons still drawn", AB.buttons_for(
    "Which day?\n- Tuesday\n- Thursday", prefs=dict(AB.DEFAULTS)) is not None)

print(f"\n{len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
