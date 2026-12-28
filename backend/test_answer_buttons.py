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
      got == {"kind": "choices", "options": ["Tuesday", "Thursday"], "question": "Which day works for you?",
              "descriptions": ["the quiet one", "busier"], "other": "Type your answer"}, got)
got = B.buttons_for("I found two flights.\n1. The 7:15\n2. The 9:40\nWhich one should I hold?")
check("a numbered list then a question makes choice buttons",
      got == {"kind": "choices", "options": ["The 7:15", "The 9:40"],
              "question": "Which one should I hold?", "other": "Type your answer"}, got)
check("a list with no question gets nothing", kind("Here they are:\n- a\n- b") is None)
check("one item is not a choice", kind("Which one?\n- only this") is None)
check("seven items is too many", kind("Which?\n- a\n- b\n- c\n- d\n- e\n- f\n- g") is None)
check("five items is fine since 2026-12-14 (the owner may ask for 5)",
      kind("Which?\n- a\n- b\n- c\n- d\n- e") == "choices")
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
      got == {"kind": "number", "min": 0, "max": 100, "step": 1, "value": 50,
              "question": "How loud should the alarm be, from 0 to 100?"}, got)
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

# -- the owner's choices (2026-12-14) ------------------------------------------
import os
import tempfile
_tmp = tempfile.mkdtemp()
os.environ["JARVIS_CONFIG_DIR"] = _tmp
check("a fresh install reads the defaults", B.current() == B.DEFAULTS, B.current())
check("the defaults tell the model nothing at all (same request bytes as before)",
      B.note_text() == "")
Q = "Which day?\n- **Tuesday (recommended)**: quiet\n- **Thursday**: busy"
got = B.buttons_for(Q)
check("a (recommended) mark is not part of the button's words, and is the pick",
      got and got["options"] == ["Tuesday", "Thursday"] and got.get("pick") == 0, got)
check("a mark on two items is no pick at all",
      "pick" not in (B.buttons_for("Which?\n- a (recommended)\n- b (recommended)") or {}))
check("'show off' means no buttons at all",
      B.buttons_for(Q, prefs={**B.DEFAULTS, "show": "off"}) is None)
check("'only lists of choices' drops yes/no and sliders",
      B.buttons_for("Should I send it?", prefs={**B.DEFAULTS, "kinds": "choices"}) is None
      and B.buttons_for("From 1 to 5?", prefs={**B.DEFAULTS, "kinds": "choices"}) is None
      and kind(Q, prefs={**B.DEFAULTS, "kinds": "choices"}) == "choices")
check("'no pick' hides the pick", "pick" not in B.buttons_for(Q, prefs={**B.DEFAULTS, "pick": "none"}))
check("'Something else' can be turned off",
      "other" not in B.buttons_for(Q, prefs={**B.DEFAULTS, "other": "off"}))
check("a yes or no never gets 'Something else'", "other" not in B.buttons_for("Should I send it?"))
check("the layout is passed on only when chosen",
      B.buttons_for(Q, prefs={**B.DEFAULTS, "layout": "list"}).get("layout") == "list"
      and "layout" not in B.buttons_for(Q))
saved = B.save({"count": "three", "detail": "pros and cons", "pick": "mark"})
check("chat words are saved as the real ids", saved["count"] == "3" and saved["detail"] == "full"
      and saved["pick"] == "mark", saved)
note = B.note_text()
check("a changed count, detail and pick reach the model as one note",
      "give 3 options" in note and "Pros and Cons" in note and "(recommended)" in note
      and note.endswith(B._LIST_SHAPE), note)
check("turning the buttons off also stops the note", B.note_text({**B.current(), "show": "off"}) == "")
try:
    B.save({"count": "9"})
    refused = False
except ValueError:
    refused = True
check("a made-up value is refused in words, never quietly defaulted", refused and B.current()["count"] == "3")
code, out = B.handle_post(B.STATE_PATH, {"layout": "row"})
check("POST /api/answer-buttons saves one key and says so in words",
      code == 200 and out["layout"] == "row" and out["count"] == "3" and out["said"].startswith("Done"), out)
code, out = B.handle_post(B.STATE_PATH, {"colour": "red"})
check("an unknown key is a 400 with words", code == 400 and "colour" in out["message"], out)
code, out = B.handle_get(B.STATE_PATH)
check("GET lists all eight choices with their words, in order",
      code == 200 and [x["key"] for x in out["settings"]] == list(B.KEYS)
      and all(x["choices"] and x["value"] for x in out["settings"]), out)
check("a damaged file reads as the defaults",
      (Path(_tmp) / B.FILE_NAME).write_text("{oops", encoding="utf-8") and B.current() == B.DEFAULTS)
check("the base copy is the same file",
      (HERE / "jarvis_answer_buttons.py").read_bytes()
      == (HERE.parent / "jarvis-backend" / "jarvis_answer_buttons.py").read_bytes())

# -- the note reaches the model (jarvis_agent.with_style_note) ------------------
import jarvis_agent as AG  # noqa: E402
(Path(_tmp) / B.FILE_NAME).unlink()
first = [{"role": "system", "content": "rules"}, {"role": "user", "content": "hi"}]
later = first + [{"role": "assistant", "content": "hello"}, {"role": "user", "content": "plan my day"}]
check("on the defaults a first question is sent exactly as before",
      AG.with_style_note(first) == first, AG.with_style_note(first))
B.save({"count": "2"})
got = AG.with_style_note(first)
check("a chosen count reaches even a first question, just before it",
      len(got) == 3 and "give 2 options" in got[1]["content"] and got[2] == first[1], got)
got = AG.with_style_note(later)
check("from the second question on it rides with the layout note, before the question",
      any("give 2 options" in str(m.get("content")) for m in got[:-1]) and got[-1] == later[-1], got)
B.save({"show": "off"})
check("buttons off: nothing reaches the model", AG.with_style_note(first) == first)
(Path(_tmp) / B.FILE_NAME).unlink()

# -- chat: every choice can be changed by typing (2026-12-14) ------------------
import time  # noqa: E402
import jarvis_quick as QK  # noqa: E402
import jarvis_settings_registry as SR  # noqa: E402
# A change asked for in chat shows a card first, both ways (the owner,
# 2026-12-15; test_chat_change_card.py proves the card). The sentences below
# check the wiring only, so the card is let through for them.
SR.CHAT_CARD_GATE = lambda action, detail, prompt: None
for key in B.KEYS:
    row = next((c for c in SR.CHOICE_SETTINGS if c.key == "answer_buttons_" + key), None)
    check(f"the {key} choice has its own chat row, saying the module's own labels",
          row is not None and set(row.options().values()) == set(B.CHOICES[key]), row)
# A setting changed by asking now shows a card first (the owner's decision,
# decisions.d/2026-12-15-setting-change-cards.md). This suite checks what
# happens once that card is approved, so the card answers yes here;
# test_chat_change_card.py proves the card itself.
SR.CHAT_CARD_GATE = lambda action, detail, prompt: None
for sentence, key, value in (
        ("turn off the answer buttons", "show", "off"),
        ("turn the answer buttons back on", "show", "on"),
        ("from now on, give me three options", "count", "3"),
        ("always offer me 5 choices", "count", "5"),
        ("include pros and cons in the options from now on", "detail", "full"),
        ("always mark your pick", "pick", "mark"),
        ("give me choices more often from now on", "often", "more"),
        ("set the answer choice detail to just the names", "detail", "names"),
        ("set the something else button to off", "other", "off"),
        ("set which questions get answer buttons to only lists of choices", "kinds", "choices"),
        ("set the answer button arrangement to stacked", "layout", "list"),
        ("always just the option names", "detail", "names"),
        ("short options from now on", "detail", "short"),
        ("from now on give pros and cons for each option", "detail", "full"),
        ("always recommend an option", "pick", "mark"),
        ("don't recommend an option from now on", "pick", "none"),
        ("options less often from now on", "often", "less")):
    intent = QK.match(sentence)
    ok = intent is not None and intent.name == "settings_choice" \
        and intent.f.get("key") == "answer_buttons_" + key
    if ok:
        QK.run(intent, None, time.time())
    check(f"chat: {sentence!r} sets {key} to {value}", ok and B.current()[key] == value,
          (intent, B.current()))
for question in ("give me 3 options", "give me 3 options for dinner",
                 "what options do I have for a loan?", "include pros and cons in the options"):
    intent = QK.match(question)
    check(f"chat: {question!r} is a request for this answer, not a setting",
          intent is None or intent.f.get("key", "").startswith("answer_buttons_") is False, intent)
check("the chat row reads the value back in the Settings words",
      "one under another" in str(SR.current_value(
          next(c for c in SR.CHOICE_SETTINGS if c.key == "answer_buttons_layout"))).lower())
# And with the card itself in the way: refused, so nothing changes, both ways.
_asked = []


class _No:
    outcome = "denied"


SR.CHAT_CARD_GATE = lambda action, detail, prompt: (_asked.append(action), _No())[1]
for sentence, before in (("turn off the answer buttons", "on"),
                         ("turn the answer buttons back on", "off")):
    B.handle_set({"show": before})
    said = QK.run(QK.match(sentence), None, time.time())
    check(f"chat: {sentence!r} asks on a card, and a no changes nothing",
          B.current()["show"] == before and "nothing was changed" in str(said),
          (said, B.current()))
check("both directions raised the chat change card",
      _asked == [SR.CHAT_CHANGE_ACTION] * 2, _asked)
SR.CHAT_CARD_GATE = None
(Path(_tmp) / B.FILE_NAME).unlink()

# -- the hook -------------------------------------------------------------------
# Read as `ast` nodes, not as text, so a renamed comment cannot turn this red
# and a moved call cannot keep it green.
import ast
tree = ast.parse((HERE / "jarvis_agent.py").read_text(encoding="utf-8"))


def _imports_jab(node):
    return isinstance(node, ast.Import) and any(
        a.name == "jarvis_answer_buttons" and a.asname == "_JAB" for a in node.names)


hook = next((n for n in ast.walk(tree) if isinstance(n, ast.Try)
             and any(_imports_jab(b) for b in n.body)), None)


def _is_done_send(node):
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "send" and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "out" and node.args
            and isinstance(node.args[0], ast.Call) and isinstance(node.args[0].func, ast.Name)
            and node.args[0].func.id == "_sse" and node.args[0].args
            and isinstance(node.args[0].args[0], ast.Constant)
            and node.args[0].args[0].value == "[DONE]")


done_lines = [n.lineno for n in ast.walk(tree) if _is_done_send(n)]
check("jarvis_agent asks for buttons before the stream's last chunk",
      hook is not None and any(d > hook.lineno for d in done_lines), (hook, done_lines))


def _clears_buttons(handler):
    return any(isinstance(st, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "buttons"
                                                  for t in st.targets)
               and isinstance(st.value, ast.Constant) and st.value.value is None
               for st in handler.body)


check("a failure in the buttons never costs the answer",
      hook is not None and any(isinstance(h.type, ast.Name) and h.type.id == "Exception"
                               and _clears_buttons(h) for h in hook.handlers))


def _sets_body_buttons(node):
    return (isinstance(node, ast.Assign) and isinstance(node.value, ast.Name)
            and node.value.id == "buttons" and any(
                isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name)
                and t.value.id == "body_out" and isinstance(t.slice, ast.Constant)
                and t.slice.value == "jarvis_buttons" for t in node.targets))


check("a stream:false body carries the same buttons", any(_sets_body_buttons(n) for n in ast.walk(tree)))
check("the module never imports the gate or runs anything",
      not any(w in (HERE / "jarvis_answer_buttons.py").read_text(encoding="utf-8")
              for w in ("jarvis_gate", "subprocess", "urllib", "socket")))

# -- question cards (2026-12-21) -----------------------------------------------
got = B.buttons_for("Which toppings do you want (pick any)?\n- **Cheese**: melted\n- **Ham**\n- **Olives**: salty")
check("a 'pick any' question is multi, and only named options have a description",
      got and got.get("multi") is True and got["descriptions"] == ["melted", "", "salty"], got)
check("a one-answer question is not multi", "multi" not in B.buttons_for(Q))
check("a yes or no carries its question for the card heading",
      B.buttons_for("Should I send it?")["question"] == "Should I send it?")
check("Skip is plain words", B.SKIP_WORDS == "Skip that question.")
rows = [{"id": "c1", "title": "Plan", "at": 5, "text": "Which day?\n- **Tue**: quiet\n- **Thu**: busy"},
        {"id": "c2", "title": "Done", "at": 4, "text": "All done."}]
got = B.needs_input(rows, prefs=B.DEFAULTS)
check("Needs input lists only the chats that end on a question",
      got["count"] == 1 and got["items"][0]["id"] == "c1" and got["items"][0]["buttons"]["kind"] == "choices"
      and got["items"][0]["question"] == "Which day?", got)
check("Needs input is empty, in words, when cards are off",
      B.needs_input(rows, prefs={**B.DEFAULTS, "show": "off"})["count"] == 0)
code, out = B.handle_get(B.NEEDS_PATH)
check("GET /api/needs-input answers with a list, never an error", code == 200 and "items" in out, out)

# -- the quiet chat tools (2026-12-26) ----------------------------------------
def t_chat_tools():
    import os
    import tempfile
    os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp()
    import jarvis_quick as Q
    now = B.current()
    check("asking again, replying and side chats start on; the row under the answer starts off",
          [now[k] for k in ("again", "follow", "reply", "side")] == ["on", "off", "on", "on"], now)
    for said, key, value in (
            ("turn on the follow up buttons", "follow", "on"),
            ("turn off the try again buttons", "again", "off"),
            ("hide the edit and reply buttons", "reply", "off"),
            ("turn side chats off", "side", "off")):
        got = Q.match(said)
        check(f"{said!r} is the {key} switch",
              got is not None and got.name == "settings_choice"
              and got.f == {"key": "answer_buttons_" + key, "value": value}, got)
        ok, words = B.handle_set({key: value})
        check(f"the {key} switch is saved", ok and B.current()[key] == value, words)
    check("\"reply buttons\" alone still means the question cards",
          Q.match("turn off the reply buttons").f["key"] == "answer_buttons_show")
    state = B.state()
    check("the apps are told what each follow-up sends",
          [f["id"] for f in state["follow_ups"]] == ["again", "shorter", "simpler", "longer"], state["follow_ups"])
    for f in state["follow_ups"]:
        check(f"{f['label']} says not to act again, and no fast path takes its words",
              "do not" in f["send"].lower() and Q.match(f["send"]) is None, f["send"])


t_chat_tools()
check("an email's fields are not choices",
      B.buttons_for("Here is the newest one:\n- From: Sam\n- Subject: Lunch\n- Content: Friday at noon\nWould that help?") is None
      or B.buttons_for("Here is the newest one:\n- From: Sam\n- Subject: Lunch\n- Content: Friday at noon\nWould that help?")["kind"] != "choices")

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
