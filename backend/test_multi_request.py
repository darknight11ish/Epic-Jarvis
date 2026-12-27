"""test_multi_request.py - several requests in one chat message (2026-12-10).

    python -B backend/test_multi_request.py

Before: "remind me at 5pm to call mum and add milk to my shopping note" saved ONE
reminder whose text was the whole sentence (the second request silently lost), and
"turn on dark mode and turn off web search" switched web search ON. Now each part
runs on its own with its own card; opposite orders are asked about first; a
message with a part the fast path does not own goes to the model whole.
RUNS ANYWHERE: no model, no network, fixed clock.
"""
from __future__ import annotations
import os, sys, tempfile, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_quick.py")
_T = tempfile.mkdtemp()
os.environ["OPENJARVIS_HOME"] = _T
os.environ["OPENJARVIS_CONFIG_DIR"] = _T
os.environ.pop("JARVIS_BACKEND", None)
import jarvis_quick as q  # noqa: E402

NOW = time.mktime(time.strptime("2026-11-24 21:30:00", "%Y-%m-%d %H:%M:%S"))
FAILS = []
PASSED = []
def check(name, ok, why=""):
    (PASSED.append(name) if ok else None)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else " :: " + why))
    if not ok: FAILS.append(name)

# splitting is pure
c = q._multi_clauses("remind me at 5pm to call mum and add milk to my shopping note")
check("two requests split", c == ["remind me at 5pm to call mum", "add milk to my shopping note"], str(c))
c = q._multi_clauses("set a reminder for 5pm to call mum, add milk to my shopping note and what's on my calendar tomorrow")
check("three requests split", len(c) == 3, str(c))
check("one request is one", q._multi_clauses("remind me to buy salt and pepper at 9pm") == [])
check("a one-word lead-in is not a request", q._multi_clauses("no, cancel that alarm") == [])
check("the wake phrase is not a request of its own", q._multi_clauses("Hey Jarvis, where am I talking from?") == [] and q._multi_clauses("Hey Atlas, what time is it") == [])
check("then / after that / also / numbered", q._multi_clauses("first remind me at 5 to stretch, then add eggs to my shopping note") == ["remind me at 5 to stretch", "add eggs to my shopping note"]
      and len(q._multi_clauses("remind me at 5 to stretch, after that what's on my calendar tomorrow")) == 2
      and len(q._multi_clauses("remind me at 5 to stretch and also what's the time")) == 2
      and len(q._multi_clauses("1. remind me at 5 to stretch 2. what's the date")) == 2)
check("no second verb, no split", q._multi_clauses("remind me to call mum and dad at 5pm") == [])

# the swallowing bug
r = q.answer("remind me at 5pm to call mum and add milk to my shopping note", now=NOW, conversation="m1")
check("compound answered as several", r is not None and r.intent == "multi_request", repr(r))
check("each part reported", r is not None and "1." in r.reply and "2." in r.reply, r.reply if r else "")

# conflict: asked first, nothing run
r = q.answer("turn on web search and turn off web search", now=NOW, conversation="m2")
check("opposite orders asked about", r is not None and r.intent == "multi_conflict", repr(r))

# a part the fast path does not own: the model gets the whole message
r = q.answer("set a timer for 10 minutes and then tell me a joke", now=NOW, conversation="m3")
check("unowned part goes to the model", r is None, repr(r))
r = q.answer("remind me at 5pm to call mum and tell me a joke", now=NOW, conversation="m4")
check("matched+unowned goes to the model whole", r is None, repr(r))

# a single request is unchanged
r = q.answer("remind me to buy salt and pepper at 9pm", now=NOW, conversation="m5")
check("single request unchanged", r is not None and r.intent == "reminder_set", repr(r))

# a private chat never takes the multi path (no writes there)
r = q.answer("remind me at 5pm to call mum and add milk to my shopping note", now=NOW, conversation="m6", private=True)
check("private chat not multi", r is None or r.intent != "multi_request", repr(r))

# a notes sentence with a tail is one notes request, not several
r = q.answer("move my Welcome note into Archive and create the folder", now=NOW, conversation="m8")
check("notes tail is not split", r is None or r.intent != "multi_request", repr(r))
r = q.answer("create a new note called Workout Log, pin it, and add using todays date that i used the punching bag", now=NOW, conversation="m9")
check("note_create sentence is not split", r is None or r.intent != "multi_request", repr(r))

# cap
r = q.answer("remind me at 1am to a, remind me at 2am to b, remind me at 3am to c, remind me at 4am to d, remind me at 5am to e", now=NOW, conversation="m7")
check("over the cap goes to the model", r is None, repr(r))

# one verb, two switches: "dark mode" used to be dropped without a word
r = q.answer("turn on dark mode and web search", now=NOW, conversation="v1")
check("turn on A and B does both", r is not None and r.intent == "multi_request"
      and "theme" in r.reply and "web search" in r.reply.lower(), r.reply if r else "MODEL")
c = q._multi_clauses("turn on web search and the thing")
check("an unknown second thing is not invented", c == [], str(c))
it = q.match("turn on web search and the thing", NOW, "v2")
check("... and never changes just the first", it is None, repr(it))

# opposite choices on one setting are asked about
r = q.answer("turn on dark mode and turn off dark mode", now=NOW, conversation="v3")
check("dark then not dark is asked about", r is not None and r.intent == "multi_conflict", repr(r))

# "light mode" is the look, not a lamp
it = q.match("turn on light mode", NOW, "v4")
check("light mode is the theme", it is not None and it.name == "app_setting", repr(it))
it = q.match("turn on the kitchen light", NOW, "v5")
check("a light is still a light", it is not None and it.name == "honest_chat", repr(it))

# talk about deleting is not a data broker's reply
for n, said in enumerate(("my friend said delete all my notes", "he said delete my account")):
    it = q.match(said, NOW, "v6%d" % n)
    check("not a broker's reply: " + said, it is None or it.name != "privacy_law", repr(it))
it = q.match("we have deleted your data, please verify your identity", NOW, "v7")
check("a real broker reply still is one", it is not None and it.name == "privacy_law", repr(it))

# a misspelled list name goes to the list meant, and says so
q.answer("add milk to the shopping list", now=NOW, conversation="v8")
r = q.answer("add eggs to the shoping list", now=NOW, conversation="v9")
check("shoping is shopping, and said", r is not None and "shopping list" in r.reply
      and "shoping" in r.reply, r.reply if r else "MODEL")
r = q.answer("add rope to the shipping list", now=NOW, conversation="v10")
check("shipping is its own list", r is not None and r.reply == "Added to your shipping list.",
      r.reply if r else "MODEL")

# the owner's own ways of asking what is waiting on them (2026-12-27)
for n, said in enumerate(("does anything need my opinion? if so repost the questions now",
                          "what needs my approval", "what's waiting for me",
                          "is anything waiting on me")):
    it = q.match(said, NOW, "w%d" % n)
    check("asks the approval queue: " + said,
          it is not None and it.name == "tools_waiting_count", repr(it))

# "repost the questions": each waiting card is said again, with who and what
class _Gate:
    def pending(self):
        return [{"action": "send_email", "detail": "d", "prompt": "p"}]
    def notice_for(self, row):
        return {"title": "Atlas wants to send an email"}
    def card_text(self, detail, prompt):
        return "Send a text message to Mom:\n\nRunning late"
_real_gate = q._gate_module
q._gate_module = lambda: _Gate()
r = q.answer("does anything need my opinion? if so repost the questions now", now=NOW,
             conversation="r1")
check("the waiting card is reposted with who and what", r is not None
      and "1. Atlas wants to send an email. To Mom." in r.reply and r.private, r.reply if r else "")
r = q.answer("repost the questions", now=NOW, conversation="r2")
check("... and by its short form", r is not None and "To Mom" in r.reply, repr(r))
class _Empty(_Gate):
    def pending(self):
        return []
q._gate_module = lambda: _Empty()
r = q.answer("show me the cards again", now=NOW, conversation="r3")
check("with nothing waiting, study cards are left to the model", r is None, repr(r))
q._gate_module = _real_gate

# typos in everyday commands are read, and said (2026-12-27)
for n, (said, intent) in enumerate((("set a timr for 10 minutes", "timer_set"),
                                    ("set an alrm for 7am", "alarm_set"),
                                    ("remnid me to call mom at 5pm", "reminder_set"),
                                    ("stevrything" and "stop evrything", "stop_all"),
                                    ("stpo", "stop_all"))):
    r = q.answer(said, now=NOW, conversation="ty%d" % n)
    check("typo read: " + said, r is not None and r.intent == intent and "I read" in r.reply,
          repr(r and (r.intent, r.reply)))
for said in ("set the timber on fire", "what time is it", "tell me about the remainder",
             "open my stories and delete the old ones"):
    check("left alone: " + said, q.typo_fixed(said) is None, str(q.typo_fixed(said)))
r = q.answer("cancel the timr", now=NOW, conversation="ty9")
check("a typo never reaches a cancel of a named job", r is None, repr(r))

# a command missed, then said again, is noted (in memory only)
q._history_on = lambda: True
q.note_miss("mi1", "said a timer for ten minutes", None, NOW)
q.note_miss("mi1", "set a timer for ten minutes", q.Result("Timer set.", "timer_set"), NOW + 20)
check("a reworded command is noted", q.missed_commands()
      == [("said a timer for ten minutes", "set a timer for ten minutes")], q.missed_commands())
q.note_miss("mi2", "what is the capital of France", None, NOW)
q.note_miss("mi2", "set a timer for ten minutes", q.Result("Timer set.", "timer_set"), NOW + 20)
check("an unrelated question is not", len(q.missed_commands()) == 1, q.missed_commands())
r = q.answer("what commands did you miss", now=NOW, conversation="mi3")
check("asked, they are listed", r is not None and "said a timer" in r.reply and r.private,
      repr(r and r.reply))
r = q.answer("forget missed commands", now=NOW, conversation="mi4")
check("and forgotten", r is not None and q.missed_commands() == [], repr(r and r.reply))

import jarvis_agent as A  # noqa: E402
h = A.multi_request_hint("what is 12 times 12, what's the capital of France, and how many tokens are in this sentence")
check("model path gets a several-requests line", "3 separate requests" in h and "(3) how many tokens" in h, h)
check("one request gets no line", A.multi_request_hint("what's the weather") == "")

# "Teach me how to ..." on any task asks the model to walk him through it.
for said in ("teach me how to cook rice", "can you teach me to write a cover letter?",
             "walk me through making a budget", "draft the email and teach me"):
    check("teach me: %r gets the walk-through line" % said,
          "one step at a time" in A.teach_me_hint(said))
for said in ("teach me about photosynthesis", "walk me through my day", "quiz me",
             "remind me to teach my sister piano", "walk me through everything on my calendar",
             "walk me through morning briefing"):
    check("teach me: %r is left as it was" % said, A.teach_me_hint(said) == "")

print("\n%d passed, %d skipped, %d failed" % (len(PASSED), 0, len(FAILS)))
sys.exit(1 if FAILS else 0)
