"""Atlas's own questions, as buttons (jarvis_agent.answer_choices, 2026-12-13).

The owner: "Give me multiple choice for anything that requires my opinion that
I can click on." A question the model writes - a short list under "Which
one?", or "Want me to...?" - now ends its stream with ONE
`: jarvis-choices {...}` comment (`jarvis_choices` in a `stream: false` body),
which both apps draw as buttons; a tap sends `say` as typed words.

    py -3 -B backend/test_answer_choices.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import _where  # noqa: E402

_where.require_shipped("jarvis_agent.py")
sys.path.insert(0, str(_where.BACKEND))

import jarvis_agent as AG  # noqa: E402
import _ollama_wire as W  # noqa: E402

AG._record_chain = lambda steps: None
AG._publish_step = lambda step: None

PASSED, FAILED = [], []


def check(ok, what):
    (PASSED if ok else FAILED).append(what)
    print(("ok    " if ok else "FAIL  ") + what)


def labels(text):
    return [c["label"] for c in AG.answer_choices(text)]


# -- what counts as a question with choices ---------------------------------
check(labels("I can store it smaller.\n\nWhich do you want?\n"
             "- **Do it, and check it worked** (recommended)\n- **Leave it alone**")
      == ["Do it, and check it worked", "Leave it alone"],
      "a question, then a short list: the list lines are the buttons")
got = AG.answer_choices("Which do you want?\n- **Do it** (recommended)\n- **Leave it**")
check(got[0]["description"] == "(recommended)" and got[0]["say"] == "Do it"
      and [c["id"] for c in got] == ["1", "2"],
      "a bold name is the label, the rest its description; ids count from 1")
check(labels("Do you mean:\n1. The Home note\n2. The Work note")
      == ["The Home note", "The Work note"], '"Do you mean:" then a numbered list')
check(labels("Options:\n1. Red - bright\n2. Blue - calm\n\nWhich one should I go with?")
      == ["Red", "Blue"], 'a list, then "Which one...?" as the last line')
check(labels("The file is ready. Want me to send it to Sam?") == ["Yes", "No"],
      'a plain "Want me to...?" offer is Yes and No')
check(labels("Should I go ahead?") == ["Yes", "No"], '"Should I...?" is Yes and No')

# -- what does not ----------------------------------------------------------
check(labels("Here are the steps:\n1. Open it\n2. Click it") == [],
      "a list of steps is not a question")
check(labels("Should I use the red one or the blue one?") == [],
      'a question with "or" in it is not Yes and No')
check(labels("That is all.") == [] and labels("") == [] and labels(None) == [],
      "an answer with no question has no buttons")
check(labels("Which?\n1. a\n2. b\n3. c\n4. d\n5. e") == [],
      "five options is not a short choice")
check(labels("Which?\n1. a") == [], "one option is not a choice")
check(labels("Which?\n- " + "x" * 90 + "\n- y") == [], "an option longer than a line is not one")
check(labels("Which?\n- same\n- Same") == [], "two options with the same words are not a choice")
check(labels("What do you think?\n```\ncode\n```") == [], "an answer with code has no buttons")
check(labels("Here is a list:\n- one\n- two\n\nWant me to save it?") == ["Yes", "No"],
      "a list of facts then an offer is Yes and No, not the facts")


# -- the wire ---------------------------------------------------------------
def turn(words, *, stream=True, finish="stop"):
    def opener(url, payload):
        return W.FakeResponse(W.stream([("content", words), ("done", finish)]))
    out = []
    AG.run_local_turn([{"role": "user", "content": "hi"}], "jarvis-primary",
                      ollama_url="http://127.0.0.1:11434", stream_out=out.append,
                      open_stream=opener, stream=stream, enabled_tools=set(),
                      context_length=16384, keepalive_seconds=1000.0, status_delay=1000.0)
    return b"".join(out).decode("utf-8")


body = turn("The draft is ready. Want me to read it out?")
lines = [ln for ln in body.split("\n") if ln.startswith(AG.CHOICES_PREFIX)]
check(len(lines) == 1, "a streamed answer that offers carries ONE choices line")
said = json.loads(lines[0][len(AG.CHOICES_PREFIX):]) if lines else {}
check([c["say"] for c in said.get("choices", [])] == ["Yes", "No"], "the line names the choices")
check(lines and body.index(lines[0]) < body.index("data: [DONE]"), "it comes before the end")
check(AG.CHOICES_PREFIX not in turn("The draft is ready."), "an answer with no question has none")
check(AG.CHOICES_PREFIX not in turn("The draft is ready. Want me to read it out?", finish="length"),
      "an answer cut short has none")
whole = json.loads(turn("The draft is ready. Want me to read it out?", stream=False).strip().splitlines()[-1])
check([c["say"] for c in whole.get("jarvis_choices", [])] == ["Yes", "No"],
      "a stream:false body carries them as jarvis_choices")
check("jarvis_choices" not in json.loads(turn("The draft is ready.", stream=False).strip().splitlines()[-1]),
      "and leaves the key out when there are none")

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
