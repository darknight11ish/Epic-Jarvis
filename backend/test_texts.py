"""Reading the phone's texts when asked and on a schedule (jarvis_texts.py).

    python3 backend/test_texts.py

The owner's decision of 2026-12-26: read them when asked and reread them on a
schedule he sets. The texts stay on the phone; this PC only asks. No phone, no
network and no model here: the phone is a function that answers the event.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _where  # noqa: E402

_where.require_shipped("jarvis_texts.py", "jarvis_schedule.py", "jarvis_quick.py",
                       "jarvis_brain_reads.py")

TMP = tempfile.mkdtemp(prefix="texts-")
os.environ["OPENJARVIS_CONFIG_DIR"] = os.environ["JARVIS_CONFIG_DIR"] = TMP
os.environ["JARVIS_SCHEDULE_DB"] = os.path.join(TMP, "schedule.db")

import jarvis_brain_reads as B  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402
import jarvis_texts as T  # noqa: E402

FAILED = []


def check(name, ok, why=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {why}"))
    if not ok:
        FAILED.append(name)


def fresh():
    try:
        T.state_path().unlink()
    except FileNotFoundError:
        pass


NOW = time.mktime((2026, 12, 26, 15, 0, 0, 0, 0, -1))


def phone(messages, *, ok=True, why="", seen=None):
    """A publish() that answers like the phone would, on its own thread."""
    def publish(kind, data):
        if seen is not None:
            seen.append((kind, data))
        body = {"id": data["id"], "ok": ok, "why": why, "messages": messages}
        threading.Thread(target=lambda: T.phone_answer(body)).start()
    return publish


def fetch_with(messages, **kw):
    def fetcher(**a):
        return T.fetch(publish=phone(messages, **kw), ready=lambda: (True, ""), wait=5.0, **a)
    return fetcher


MSGS = [
    {"from": "Mom", "number": "+1 555 010 2000", "body": "Dinner at 6?", "at": NOW - 600},
    {"from": "Dr Smith", "number": "+15550103000", "body": "See you Monday", "at": NOW - 500},
    {"from": "Sam", "number": "+15550104000", "body": "Running late", "at": NOW - 300},
    {"from": "Mom", "number": "+1 555 010 2000", "body": "Ok", "at": NOW - 100, "out": True},
]

# -- the words ---------------------------------------------------------------
READ = {"read my texts": "", "any new texts?": "", "who texted me today": "",
        "Atlas, what did Mom text me": "Mom", "did Sam text me back": "Sam",
        "summarize my text messages": "", "read my texts from Mom": "Mom",
        "can you check my texts please": ""}
for said, who in READ.items():
    check(f"reading: {said!r}", T.parse(said) == ("read", who), T.parse(said))
OTHER = {"don't read texts from Dr. Smith": ("skip", "Dr. Smith"),
         "skip Sam's texts": ("skip", "Sam"),
         "read texts from Mom again": ("unskip", "Mom"),
         "stop skipping Mom": None,
         "whose texts do you skip": ("list", ""),
         "stop reading my texts": ("pause", ""),
         "you can read my texts again": ("resume", ""),
         "check my texts every 3 hours": ("schedule", {"every": "hours", "hours": 3}),
         "check my texts every evening": ("schedule", {"every": "day", "at": "18:00"}),
         "check my texts every day at 6:30pm": ("schedule", {"every": "day", "at": "18:30"}),
         "stop checking my texts": ("unschedule", ""),
         "stop checking my texts every hour": ("unschedule", "")}
for said, want in OTHER.items():
    check(f"words: {said!r}", T.parse(said) == want, T.parse(said))
for said in ("text Sam I'm late", "send a text to Mom", "remind me to text Sam",
             "what's the text size", "show me the text file", "read my email"):
    check(f"not about reading texts: {said!r}", T.parse(said) is None, T.parse(said))

# -- the skip list -----------------------------------------------------------
check("a name matches all its words", T.skipped("Dr Smith", "", ["Dr. Smith"]))
check("a first name skips the full name", T.skipped("Sam Jones", "", ["sam"]))
check("another name is kept", not T.skipped("Samantha", "", ["sam"]))
check("a number matches its last seven digits",
      T.skipped("Unknown", "+1 (555) 010-3000", ["555 010 3000"]))
check("another number is kept", not T.skipped("Mom", "+15550102000", ["555 010 3000"]))

# -- asking the phone ----------------------------------------------------------
fresh()
seen = []
T._save(skip=["Dr. Smith"])
got = T.fetch(publish=phone(MSGS, seen=seen), ready=lambda: (True, ""), wait=5.0)
check("the phone's texts arrive", got["ok"] and len(got["messages"]) == 3, got)
check("the skip list is sent to the phone", seen[0][0] == "texts_request"
      and seen[0][1]["skip"] == ["Dr. Smith"], seen)
check("and applied again on the PC", all(m["from"] != "Dr Smith" for m in got["messages"]))
got = T.fetch(publish=phone([], ok=False, why="permission"), ready=lambda: (True, ""), wait=5.0)
check("a phone with reading off says how to turn it on", got == {"ok": False,
      "why": T.OFF_ON_PHONE}, got)
got = T.fetch(publish=lambda k, d: None, ready=lambda: (True, ""), wait=0.1)
check("a silent phone is said in words", got["why"] == T.NO_ANSWER, got)
code, out = T.phone_answer({"id": "nope", "ok": True, "messages": MSGS})
check("an answer nobody asked for is refused", code == 404 and not out["ok"], (code, out))
code, out = B.handle_post(B.PHONE_TEXTS_PATH, {"id": "nope", "ok": True})
check("the route answers it too", code == 404, (code, out))

codes = [{"from": "Bank", "number": "1", "at": NOW,
          "body": "Your verification code is 482913"}]
got = T.fetch(publish=phone(codes), ready=lambda: (True, ""), wait=5.0)
check("a one-time code is hidden on the PC too", "482913" not in got["messages"][0]["body"],
      got)

# -- the answers -------------------------------------------------------------
fresh()
said, outside = T.answer("read my texts", fetcher=fetch_with(MSGS))
check("the answer quotes the texts", '"Dinner at 6?"' in said and "You to Mom" in said, said)
check("and says it read outside text", outside)
said, outside = T.answer("what did Sam text me", fetcher=fetch_with(MSGS))
check("one person's texts only", "Running late" in said and "Dinner" not in said, said)

r = Q.answer_turn({"messages": [{"role": "user", "content": "don't read texts from Mom",
                                 "provenance": "typed"}]})
check("chat can add to the skip list", r is not None and T.load()["skip"] == ["Mom"],
      (r, T.load()))
r = Q.answer_turn({"messages": [{"role": "user", "content": "read texts from Mom again",
                                 "provenance": "shared"}]})
check("shared words change nothing", T.load()["skip"] == ["Mom"], (r, T.load()))
said, _ = T.answer("whose texts do you skip")
check("and list it", "Mom" in said, said)
said, _ = T.answer("read texts from Mom again")
check("and take someone off", T.load()["skip"] == [], (said, T.load()))
said, _ = T.answer("don't read texts from Mom", private=True)
check("a private chat changes nothing", said == T.PRIVATE_SAID and not T.load()["skip"])

said, _ = T.answer("stop reading my texts")
check("stop reading pauses it", T.load()["paused"], said)
got = T.fetch(publish=lambda k, d: check("nothing is asked while paused", False),
              ready=lambda: (True, ""), wait=0.1)
check("and says so", got["why"] == T.PAUSED_SAID, got)
T.answer("you can read my texts again")
check("and it can be allowed again", not T.load()["paused"])


# -- the schedule --------------------------------------------------------------
class World:
    def __init__(self):
        self.answer = "approved"
        self.cards, self.spawned = [], []
        self.sched = S.Scheduler(path=Path(TMP) / "s.db", clock=lambda: NOW, gate=self.gate,
                                 tier_of=lambda a: "ask", spawn=self.spawned.append,
                                 publish=lambda k, d: None)
        S.get = lambda: self.sched

    def gate(self, action, detail, prompt):
        self.cards.append((action, prompt))
        ok = self.answer == "approved"
        return SimpleNamespace(allowed=ok, tier="ask", outcome=self.answer)

    def drain(self):
        while self.spawned:
            self.spawned.pop(0)()


fresh()
W = World()
said, _ = T.answer("check my texts every 3 hours", sched=W.sched)
W.drain()
check("the schedule asks on one card", len(W.cards) == 1 and "3 hours" in W.cards[0][1],
      (said, W.cards))
check("the card says only who is named", "never what they wrote" in W.cards[0][1], W.cards)
check("then it is on the list", len(W.sched.jobs_of(T.KIND)) == 1)
check("GET shows it and no message", "3 hours" in T.view(W.sched)["schedule"], T.view(W.sched))
T.answer("check my texts every day at 6pm", sched=W.sched)
W.drain()
check("a new schedule replaces the old one", len(W.sched.jobs_of(T.KIND)) == 1)
said, _ = T.answer("stop checking my texts", sched=W.sched)
check("and it stops at once", not W.sched.jobs_of(T.KIND), said)

# -- a scheduled run -----------------------------------------------------------
fresh()
told = []
T.check(fetcher=fetch_with(MSGS), tell=told.append, now=NOW)
check("a run says who and how many", told and "1 from Mom" in told[0]
      and "1 from Sam" in told[0], told)
check("never the words", "Dinner" not in told[0] and "late" not in told[0], told)
told.clear()
T.check(fetcher=fetch_with(MSGS), tell=told.append, now=NOW + 3600)
check("and says nothing when nothing is new", not told, told)
T.check(fetcher=lambda **a: {"ok": False, "why": T.NO_ANSWER}, tell=told.append, now=NOW)
check("a silent phone is noted under the job", T.NO_ANSWER in T.load()["note"], T.load())


# -- searching by topic --------------------------------------------------------
fresh()
for said, want in (("find texts about the dentist", ("the dentist", "")),
                   ("search my texts for dinner", ("dinner", "")),
                   ("any texts from Mom about the party?", ("the party", "Mom")),
                   ("did anyone text me about parking", ("parking", "")),
                   ("what did Mom text me about dinner", ("dinner", "Mom")),
                   ("which texts mention the appointment", ("the appointment", ""))):
    check(f"understood: {said}", T.parse(said) == ("search", want), T.parse(said))
for said in ("read my texts", "what did Mom text me", "find texts about the"):
    check(f"not a topic search: {said}", (T.parse(said) or ("",))[0] != "search", T.parse(said))
for said in ("check my texts for anything new", "search my texts for today"):
    check(f"a vague ask just reads them: {said}", T.parse(said) == ("read", ""), T.parse(said))
check("a longer word is found by its start, a short one only whole",
      T.mentions("Your appointments moved", "appointment") and not T.mentions("I ate", "at dawn")
      and not T.mentions("caterpillar", "cat"))


def search_phone(rows, searched):
    seen = {}

    def run(**asked):
        seen.update(asked)
        return {"ok": True, "messages": rows, "searched": searched}
    return run, seen


ROWS = [{"from": "Mom", "number": "555-0100", "body": "Dentist is Tuesday", "at": NOW - 90, "out": False},
        {"from": "Sam", "number": "555-0101", "body": "running late", "at": NOW - 30, "out": False}]
run, seen = search_phone(ROWS, True)
said, outside = T.answer("find texts about the dentist", fetcher=run)
check("the phone is asked for the topic", seen == {"contact": "", "about": "the dentist"}, seen)
check("only the matching texts are shown, as outside words",
      "Dentist is Tuesday" in said and "running late" not in said and outside is True, said)
run, _ = search_phone(ROWS[1:], False)
said, _ = T.answer("find texts about the dentist", fetcher=run)
check("nothing found, and an older phone app is said plainly",
      "found no texts" in said and T.OLD_PHONE in said, said)

# -- a damaged file ----------------------------------------------------------
T.state_path().write_text("{not json", encoding="utf-8")
check("a damaged file reads as paused", T.load()["paused"])
fresh()

print()
print("FAILED:" if FAILED else "all passed", FAILED if FAILED else "")
sys.exit(1 if FAILED else 0)
