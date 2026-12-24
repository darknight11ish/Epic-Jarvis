"""test_setting_needs_asking.py - a setting changes only when the owner's own
words this turn ask for it (field test of 2026-12-23: a question about a
project turned web search on, then off).

    python3 backend/test_setting_needs_asking.py

No network, no model, temp settings only.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_agent.py")

tmp = tempfile.mkdtemp()
for name in ("OPENJARVIS_HOME", "JARVIS_HOME", "OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[name] = tmp
import jarvis_agent as A  # noqa: E402

passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"ok    {name}")
    else:
        failed += 1
        print(f"FAIL  {name}\n        {detail}")


def asked(words, value, setting="web_search", before=""):
    msgs = ([{"role": "assistant", "content": before}] if before else []) + [
        {"role": "user", "content": words}]
    w = A._TurnWatch(msgs, None, tainted=False)
    return A._asked_for_change(w, setting, value)


THE_SENTENCE = "what is on the Field Test Budget Tracker project?"
for value in ("on", "off"):
    check(f"the field-test question turns nothing {value}", not asked(THE_SENTENCE, value))
for words in ("is web search on?", "how do I turn off web search", "why did you turn web search off",
              "find me a charger on amazon", "set a timer for 5 minutes", "make me a list"):
    check(f"not a request: {words!r}", not asked(words, "off"))
check("on is not asked by an off request", not asked("turn off web search", "on"))
for words, value, setting in (
        ("turn off web search", "off", "web_search"),
        ("Can you turn web search on?", "on", "web_search"),
        ("web search off please", "off", "web_search"),
        ("stop searching the web", "off", "web_search"),
        ("talk slower", "slower", "voice_speed"),
        ("use a female voice", "female", "voice"),
        ("I want the wake word off", "off", "wake_word"),
        ("what's up? turn off web search.", "off", "web_search")):
    check(f"a request: {words!r}", asked(words, value, setting))
check("yes to Atlas's own offer", asked("yes please", "on", before=
      "Web search is off. Want me to turn web search on?"))
check("yes to nothing offered", not asked("yes please", "on", before="Here is your list."))
check("turn it back on, after it was named", asked("turn it back on", "on", before=
      "I turned web search off."))

# Through the tool itself: the question changes nothing.
convo, steps = [], []
typed = [{"role": "user", "content": THE_SENTENCE, "provenance": "typed"}]
watch = A._TurnWatch(typed, {"messages": typed}, tainted=False)
A._settings_call({"setting": "web search", "value": "off"}, {"id": "c"}, convo, steps,
                 lambda *a, **k: None, watch=watch)
check("the tool refuses it", '"changed": false' in convo[-1]["content"]
      and "did not ask" in convo[-1]["content"], convo[-1]["content"])
check("... and says nothing was changed to the owner", watch.changed == [], watch.changed)

check("a changed setting is said with an undo",
      "undo" in A._changed_line([("Web search is off.", True)])
      and "Web search is off." in A._changed_line([("Web search is off.", True)]))
check("no change, no line", A._changed_line([]) == "")

import jarvis_search  # noqa: E402
jarvis_search.request_enabled(False)
hint = A._off_tool_hint("what is the latest version of Android?", enabled={"web_search"})
check("web search off: the model is told to say so first and offer it",
      "switched off" in hint and "turn on web search" in hint, hint)
check("an ordinary question gets no such line",
      A._off_tool_hint("what is 2 plus 2", enabled={"web_search"}) == "")

print(f"{passed} passed, {failed} failed")
raise SystemExit(1 if failed else 0)
