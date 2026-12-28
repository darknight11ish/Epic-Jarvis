"""Ask before a big task when a wrong guess would cost (2026-12-16).

The owner asked whether Atlas asks clarifying questions on tasks it should ask
about, and whether that is tested, and picked "Atlas asks before big tasks when
a wrong guess would cost you, with about 20 new tests". This suite proves, with
no model and nothing run:

1. Each big-task shape with its key detail missing gets ONE question with 2 to
   4 numbered choices, the safest first.
2. The same tasks with the detail given, a plain question about a task, a small
   request, or "just do it" are NOT asked about - a clear request just starts.
3. It never asks twice: Atlas's own newest words being one of these questions
   means the owner is answering it.
4. The fast path asks it only for what nothing else claimed, carries the
   choices for both apps' buttons, and leaves the turn to the model otherwise.

    python3 test_big_ask.py
"""
from __future__ import annotations

import os
import tempfile

os.environ.setdefault("JARVIS_CONFIG_DIR", tempfile.mkdtemp(prefix="big-ask-"))
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", tempfile.mkdtemp(prefix="big-ask-oj-"))

import _where  # noqa: F401,E402

import jarvis_big_ask as BA  # noqa: E402
import jarvis_quick as Q  # noqa: E402

passed = failed = 0


def check(name, ok):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print(("ok    " if ok else "FAIL  ") + name)


# 1. Big tasks missing the detail that matters: asked, once, with choices.
SHOULD_ASK = (
    ("delete all my old files", "cleanup"),
    ("clean up my downloads", "cleanup"),
    ("clear out my inbox", "cleanup"),
    ("get rid of my screenshots", "cleanup"),
    ("can you delete my reminders", "cleanup"),
    ("organize my photos", "organise"),
    ("sort out my documents into folders", "organise"),
    ("rename my photos", "organise"),
    ("email everyone about the party on saturday", "group_send"),
    ("text the team that I'm running late", "group_send"),
    ("send a message to my family", "group_send"),
    ("research electric cars and write me a report", "report"),
    ("look into heat pumps and put together a summary", "report"),
    ("write me a report on solar panels", "report"),
)
# "it" with nothing before it: asked at the start of a chat only.
for said in ("send it to Sam", "save this", "add that to the list", "delete it"):
    ask = BA.question(said)
    check(f"{said!r} in a new chat asks what", ask is not None and ask.kind == "which_it")
    check(f"{said!r} after an answer goes to the model", BA.question(said, "Here is the draft.") is None)
for said in ("send it to me and tell me why", "save this: milk is 2 pounds", "is that right"):
    check(f"{said!r} is left alone", BA.question(said) is None)

for said, kind in SHOULD_ASK:
    ask = BA.question(said)
    check(f"{said!r} asks first ({kind})", ask is not None and ask.kind == kind)
    if ask is not None:
        check(f"{said!r}: one question, 2 to 4 numbered choices",
              2 <= len(ask.options) <= 4 and ask.question.startswith(BA.LEAD)
              and ask.reply().count("?") == 1
              and all(f"{i}. " in ask.reply() for i in range(1, len(ask.options) + 1)))

ask = BA.question("clean up my downloads")
check("removing things offers 'show me first' as the first, safest choice",
      ask is not None and ask.options[0][0] == "Show me the list first"
      and "can't be undone" in ask.question)
ask = BA.question("delete my reminders")
check("a list of reminders gets choices that fit reminders, not file ages",
      ask is not None and all("older than" not in label for label, _d in ask.options))
ask = BA.question("email everyone about the party")
check("a group message says it goes out in your name, and nothing is sent first",
      ask is not None and "your name" in ask.question
      and "Nothing is sent" in ask.options[0][1])
ask = BA.question("research electric cars and write me a report")
check("a report offers short, one page and detailed, quickest first",
      ask is not None and [o[0] for o in ask.options]
      == ["A short summary", "About one page", "A detailed report"])

# 2. Clear requests, questions about a task, and small things just start.
SHOULD_NOT_ASK = (
    "delete screenshots older than 30 days",
    "clean up my downloads folder by removing files from before 2025",
    "delete all my emails from sam",
    "delete all my alarms",
    "delete the reminder about the dentist",
    "organize my photos by date",
    "move my documents to the archive folder",
    "email sam@example.com about the party",
    "tell me about the team",
    "research electric cars and write me a short summary",
    "write a one page report on solar panels",
    "how do I clean up my downloads?",
    "what's the weather tomorrow",
    "set a timer for ten minutes",
    "clean up my downloads, just do it",
    "organize my photos, your call",
)
for said in SHOULD_NOT_ASK:
    check(f"{said!r} just starts", BA.question(said) is None)

# 3. Never twice.
first = BA.question("clean up my downloads")
check("the owner's answer to the question is never asked about again",
      first is not None and BA.question("clean up my downloads", first.reply()) is None
      and BA.question("2", first.reply()) is None)
check("an unrelated earlier answer does not stop the question",
      BA.question("clean up my downloads", "It's sunny and 18 degrees.") is not None)

# 4. The fast path.
res = Q.answer("clean up my downloads", conversation="big-ask-1")
check("the fast path asks it, with buttons for both apps",
      res is not None and res.intent == "big_task_ask" and res.choices
      and [c["id"] for c in res.choices] == ["1", "2", "3"]
      and Q.route_fields(res).get("choices") == res.choices)
history = {"messages": [{"role": "user", "content": "clean up my downloads"},
                        {"role": "assistant", "content": res.reply if res else ""}]}
check("the answer to it goes to the model, with the question in the history",
      Q.answer("1", conversation="big-ask-1", messages=history) is None
      and Q.answer("only the ones from 2023", conversation="big-ask-1",
                   messages=history) is None)
check("a clear big task goes straight to the model",
      Q.answer("research electric cars and write me a short summary",
               conversation="big-ask-2") is None)
check("what the fast path already answers is unchanged",
      (Q.answer("set a timer for ten minutes", conversation="big-ask-3") or
       Q.Result("", "")).intent != "big_task_ask")

print(f"{passed} passed, 0 skipped, {failed} failed")
raise SystemExit(1 if failed else 0)
