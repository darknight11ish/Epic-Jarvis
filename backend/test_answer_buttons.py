"""Buttons inside answers (jarvis_answer_buttons) and its one hook in jarvis_agent.

    python3 test_answer_buttons.py
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_answer_buttons.py")
import jarvis_answer_buttons as B  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def kind(text, **kw):
    got = B.buttons_for(text, **kw)
    return got and got["kind"]


# -- choices ----------------------------------------------------------------
got = B.buttons_for("Which day works for you?\n- **Tuesday**: the quiet one\n- **Thursday** - busier")
check("a question then a bold list makes choice buttons, named by the bold words",
      got == {"kind": "choices", "options": ["Tuesday", "Thursday"]}, got)
got = B.buttons_for("I found two flights.\n1. The 7:15\n2. The 9:40\nWhich one should I hold?")
check("a numbered list then a question makes choice buttons",
      got == {"kind": "choices", "options": ["The 7:15", "The 9:40"]}, got)
check("a list with no question gets nothing", kind("Here they are:\n- a\n- b") is None)
check("one item is not a choice", kind("Which one?\n- only this") is None)
check("five items is too many", kind("Which?\n- a\n- b\n- c\n- d\n- e") is None)
check("a link is never an option",
      kind("Which page?\n- https://a.example\n- https://b.example") is None)
check("a long item is a paragraph, not a button",
      kind("Which?\n- " + "word " * 20 + "\n- short") is None)
check("two items that read the same are not a choice", kind("Which?\n- Rome\n- rome") is None)
check("a list in the middle of an answer, followed by more text, gets nothing",
      kind("Which?\n- a\n- b\nAnyway, the weather is nice.") is None)

# -- number -----------------------------------------------------------------
got = B.buttons_for("How loud should the alarm be, from 0 to 100?")
check("a range question makes a slider in the middle",
      got == {"kind": "number", "min": 0, "max": 100, "step": 1, "value": 50}, got)
got = B.buttons_for("On a scale of 1 to 5, how was it?")
check("a scale question makes a slider", got and got["kind"] == "number" and got["max"] == 5, got)
check("a range too wide for a slider gets nothing",
      kind("Pick a year between 1 and 5000?") is None)
check("a backwards range gets nothing", kind("From 10 to 2?") is None)
got = B.buttons_for("How many minutes, between 0 and 600?")
check("a wide range steps by more than one", got and got["step"] == 10, got)

# -- confirm ----------------------------------------------------------------
for q in ("Should I set it for 7?", "I found it. Want me to add it to your list?",
          "Would you like me to read it out?", "Okay to send it now?"):
    got = B.buttons_for(q)
    check(f"'{q}' makes Do it / Not now", got and got["kind"] == "confirm"
          and got["yes"] == "Do it" and got["send_yes"] == "Yes, go ahead."
          and got["send_no"] == "No, not now.", got)
check("a question that is not asking to act gets nothing", kind("How are you today?") is None)
check("a plain statement gets nothing", kind("Done. The alarm is set for 7.") is None)
check("an answer that does not END on the question gets nothing",
      kind("Should I set it? I set it anyway.") is None)

# -- never ------------------------------------------------------------------
check("a spoken answer gets no buttons", kind("Should I set it?", spoken=True) is None)
check("a crisis answer gets no buttons", kind("Should I set it?", crisis=True) is None)
check("no text gets nothing", kind("") is None and B.buttons_for(None) is None)

# -- the stream line ----------------------------------------------------------
line = B.stream_line("Should I set it?")
check("the stream line is an SSE comment with JSON and a blank line after it",
      line.startswith(b": jarvis-buttons ") and line.endswith(b"\n\n")
      and json.loads(line[len(b": jarvis-buttons "):].decode())["kind"] == "confirm", line)
check("no buttons writes no bytes at all", B.stream_line("The sky is blue.") == b"")

# -- the hook -------------------------------------------------------------------
src = (HERE / "jarvis_agent.py").read_text(encoding="utf-8")
at = src.find("import jarvis_answer_buttons as _JAB")
done = src.find('out.send(_sse("[DONE]"))', at)
check("jarvis_agent asks for buttons before the stream's last chunk", 0 < at < done)
check("a failure in the buttons never costs the answer",
      "no buttons costs the buttons, never the answer" in src)
check("a stream:false body carries the same buttons", 'body_out["jarvis_buttons"] = buttons' in src)
check("the module never imports the gate or runs anything",
      not any(w in (HERE / "jarvis_answer_buttons.py").read_text(encoding="utf-8")
              for w in ("jarvis_gate", "subprocess", "urllib", "socket")))

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
