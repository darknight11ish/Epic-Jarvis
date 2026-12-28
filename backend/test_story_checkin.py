"""Check-ins on a person's story: asked by chat or voice, and offered when due.

    python3 backend/test_story_checkin.py
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="story-checkin-"))
os.environ["JARVIS_OFFERS_FILE"] = str(TMP / "offers.json")
os.environ["OPENJARVIS_CONFIG_DIR"] = os.environ["JARVIS_CONFIG_DIR"] = str(TMP / "config")
(TMP / "config").mkdir()

import jarvis_backoff as BO          # noqa: E402
import jarvis_offers as OF           # noqa: E402
import jarvis_quick as Q             # noqa: E402
import jarvis_story_desk as D        # noqa: E402
import jarvis_story_people as SP     # noqa: E402

FAILS: list = []


def check(what, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else f"  -> {detail!r}"))
    if not ok:
        FAILS.append(what)


shelf = TMP / "shelf"
shelf.mkdir()
D.fw = None
D._config_dir = lambda: TMP / "config"
D.configure(folders=lambda: [str(shelf)], allowed=lambda p: (str(p), "shelf"))
D.setup(0)


def person(name, called="", relation=""):
    pid = D.person_add({"name": name})
    pid = D._id("p", name)
    folder = D._person(pid)
    notes = D._notes(folder)
    notes["profile"].update(called=called, relation=relation)
    D._save_notes(folder, notes)
    return pid, folder


nana_id, nana = person("Nana")
person("Margaret Smith", called="Mum", relation="my mum")
person("Sam Jones")
person("Sam Brown")


def said(text):
    res = Q.answer_turn({"messages": [{"role": "user", "content": text, "provenance": "typed"}],
                         "conversation_id": "c1"})
    return res


def kept(folder):
    return SP.checkin_row(folder, D._notes(folder))


# --- reading the sentence ---------------------------------------------------
for text in ("how is Nana's story coming along", "How's Nana's story going?", "check in on Nana's story",
             "Hey Atlas, can we check on Nana's story please", "how far along is Nana's story"):
    got = SP.hear(text)
    check(f"heard: {text}", bool(got) and got["found"][0][0] == nana_id and not got["every"], got)
for text, every in (("check in with me every week about Nana's story", "week"),
                    ("check in with me about Nana's story every two weeks", "two"),
                    ("ask me about Nana's story every month", "month"),
                    ("stop checking in about Nana's story", "off")):
    got = SP.hear(text)
    check(f"heard: {text}", bool(got) and got["every"] == every, got)
check("Mom means Mum", len(SP.hear("check in on my mom's story")["found"]) == 1)
check("two Sams: both found", len(SP.hear("check in on Sam's story")["found"]) == 2)
check("a full name picks one", len(SP.hear("check in on Sam Brown's story")["found"]) == 1)
for text in ("how is Harry Potter's story going", "tell me a story about Nana", "how is my story coming along",
             "check in on Nana's story and then email it to Bob", "what is Nana's favourite story"):
    check(f"left alone: {text}", SP.hear(text) is None, SP.hear(text))

person("Me", relation="myself")
for text, every in (("check in every week about my story", "week"), ("stop asking about Nana's story", "off"),
                    ("how is my story coming along", "")):
    got = SP.hear(text)
    check(f"heard: {text}", bool(got) and got["every"] == every and len(got["found"]) == 1, got)

# --- the answer, through the fast path --------------------------------------
notes = D._notes(nana)
notes["care"] = [{"id": "k1", "kind": "avoid", "words": "SECRETCARE"}]
notes["board"] = [{"id": "c1", "text": "SECRETCARD", "col": "idea"}]
D._save_notes(nana, notes)
res = said("how is Nana's story coming along?")
check("answered by code, kept private", res is not None and res.intent == "story_checkin" and res.private, res)
check("says the story, a step and a question",
      "Nana's story is" in res.reply and "Next small step:" in res.reply and "A question for you:" in res.reply, res)
check("no care note or card in the answer", "SECRET" not in res.reply, res.reply)
check("asking counts as checked in today", kept(nana)["last"] == dt.date.today().isoformat(), kept(nana))
res = said("check in on Sam's story")
check("two matches: asks which", "Sam Brown or Sam Jones" in res.reply, res.reply)
res = said("check in with me every week about Dad's story")
check("no such person is said", "don't have anyone called Dad" in res.reply, res.reply)
res = said("check in with me every week about Nana's story")
check("every week is saved", kept(nana)["every"] == "week" and "every week" in res.reply, res.reply)

check("open the story desk is Atlas's own window",
      Q.match("open the story desk").f["opened"].target == "stories", Q.match("open the story desk"))

# --- Atlas asks ---------------------------------------------------------------
MODE = {"cap": 1}
WATCH: list = []


def new_watch():
    WATCH[:] = [BO.Backoff(path=TMP / "backoff.json", cap=lambda: MODE["cap"], mode=lambda: "normal",
                           quiet=lambda now: False)]


new_watch()
BO.get = lambda: WATCH[0]
BO.daily_cap = lambda: MODE["cap"]


def age(folder, days):
    notes = D._notes(folder)
    notes["checkin"] = {"every": "week", "last": (dt.date.today() - dt.timedelta(days=days)).isoformat()}
    D._save_notes(folder, notes)


def pause(words="what a nice day", now=None, live=False, **turn):
    now = now or time.time()
    OF._reset_for_tests()
    OF.new_turn("c1", words, now=now - 1)
    OF.note_turn("c1", answer="Indeed.", now=now, **turn)
    return OF.pause({"conversation_id": "c1", "live": live}, now=now)


def fresh():
    for name in ("offers.json", "backoff.json"):
        (TMP / name).unlink(missing_ok=True)
    new_watch()


check("not due: nothing", pause()["offer"] is None)
age(nana, 15)
offer = pause()["offer"]
check("due: asked, with the name on screen",
      bool(offer) and offer["text"] == "It's been two weeks since we checked on Nana's story. "
      "Want to look at it together?", offer)
check("the spoken words name nobody", bool(offer) and "Nana" not in offer["say"], offer)
took = OF.answer("yes please", "c1")
check("yes runs the check-in sentence", took and took.get("run") == "check in on Nana's story", took)
res = said(took["run"])
check("...which the fast path answers", res.intent == "story_checkin", res)

fresh()
age(nana, 8)
check("asked", pause()["offer"] is not None)
took = OF.answer("not now", "c1")
check("not now: okay", took == {"say": "Okay."}, took)
check("...and settled for the period", kept(nana)["due"] is False, kept(nana))

fresh()
age(nana, 8)
check("asked", pause()["offer"] is not None)
(TMP / "backoff.json").unlink(missing_ok=True)
new_watch()
check("ignored: not asked again the next day", pause(now=time.time() + 86400 * 1.5)["offer"] is None)

fresh()
for label, kw in (("crisis", {"crisis": True}), ("private", {"private": True})):
    check(f"never in a {label} turn", pause(**kw)["offer"] is None)
    fresh()
check("never after bad news", pause(words="my aunt died yesterday")["offer"] is None)
fresh()
MODE["cap"] = 0
check("'no suggestions' stops it", pause()["offer"] is None)
res = said("check in with me every week about Nana's story")
check("...and saving a check-in says so", "Suggestions are switched off" in res.reply, res.reply)

import jarvis_story_people as _SP  # noqa: E402

for q in ("Can you help me write my family stories?", "I want to record Nana's life story",
          "Help me put together the memories of my grandparents", "how can i write a memoir"):
    got = _SP.hear(q)
    check(f"points to the desk: {q}", got == {"desk_help": True} and "Story desk" in _SP.answer(got), got)
# Through the whole chat path too: hear() alone missed a crash there (2026-12-26).
res = Q.answer("help me write my family stories")
check("...and the chat itself answers it", res is not None and res.reply == SP.ABOUT_DESK,
      None if res is None else res.reply)
for q in ("tell me a story", "help me write an email to my mum", "write my family a note about the story",
          "can you help me write a short story about a dragon"):
    check(f"left to the model: {q}", _SP.hear(q) != {"desk_help": True})

for q, want in (("write my story for me", SP.NOT_FOR_YOU), ("Can you write my grandma's life story for me?", SP.NOT_FOR_YOU),
                ("write me my life story", SP.NOT_FOR_YOU), ("start a new story project", SP.ABOUT_DESK),
                ("let's start a family story project", SP.ABOUT_DESK)):
    res = Q.answer(q)
    check(f"chat answers it: {q}", res is not None and res.reply == want, None if res is None else res.reply)
for q in ("write me a story about a dragon", "write a story for me", "write my sister a birthday message",
          "start a new project"):
    check(f"not the desk's: {q}", SP.hear(q) is None, SP.hear(q))

# Spoken wordings that used to fall through (the field test of 2026-12-26).
for q in ("hows Nana's story coming along", "how is nanas story going", "check in on Nana's story every week",
          "stop nagging me about Nana's story"):
    check(f"heard without tidy wording: {q}", bool(_SP.hear(q) and _SP.hear(q).get("found")), _SP.hear(q))
for q in ("start a story about my dad", "start a story about Grandpa Joe", "start a story about a dragon"):
    res = Q.answer(q)
    check(f"never opens a program: {q}", res is None or res.intent != "open_app",
          None if res is None else res.reply)

# Relatives by any of their usual words, names typed without their accent, and the two
# questions that have no "story" in them.
gran = person("Ines Peña", relation="grandmother")
for q in ("how is grandma's story coming along", "how is my grandmas story", "how is Ines Pena's story going"):
    got = SP.hear(q)
    check(f"finds her: {q}", bool(got) and len(got["found"]) == 1 and got["found"][0][1] == "Ines Peña", got)
for q in ("how do I record my grandpa", "help me interview my dad"):
    check(f"points to the desk: {q}", SP.hear(q) == {"desk_help": True}, SP.hear(q))
res = Q.answer("where are my story files?")
check("says where the files are", res is not None and res.private and str(D.root()) in res.reply,
      None if res is None else res.reply)
for q in ("record my screen", "where are my files", "interview me for a job"):
    check(f"not the desk's: {q}", SP.hear(q) is None, SP.hear(q))

# What is still missing: one fixed question at a time, never filled in.
for q in ("what's missing from Nana's story", "what do you still need to know about Nana's story"):
    res = Q.answer(q)
    check(f"asks the next question: {q}",
          res is not None and res.intent == "story_checkin" and "I won't guess" in res.reply or
          res is not None and "Nothing is waiting" in res.reply, None if res is None else res.reply)
check("a story about nobody on the desk is left to the model", _SP.hear("what's missing from Harry Potter's story") is None)

print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
