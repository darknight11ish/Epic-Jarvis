"""test_quick_wins.py - snooze, "cancel that", named lists and "what did I
miss?" (the creativity audit's everyday quick wins, 2026-09-25;
docs/CREATIVITY-AUDIT-2026-09-25.md items 6 and 7; JARVIS-API sections 21.9
and 22.9).

    python3 backend/test_quick_wins.py

What it proves, with a clock the test moves by hand and real SQLite files in
a temporary folder, and every socket made to fail:
  - SNOOZE: only a timer, alarm or reminder that WENT OFF can be snoozed; it
    makes a one-off copy (no card); a repeating job's own next time does not
    move; snoozing twice while the copy waits changes nothing; the copy goes
    off; "Just went off" lists the last 24 hours and leaves out one already
    snoozed; the events carry ids and kinds only; the limits say why;
  - DELETE on a job that has gone off (DEF-008, the owner's decision of
    2026-10-13): an entry the apps SHOW under "Just went off" is one they can
    clear - `delete` is the one verb that accepts a 'fired' job, routed before
    act()'s own list gate exactly as `snooze` is. It disappears from
    `went_off` AND from `status()`, and by id. Pause, resume, done and
    add_time on a fired job still refuse (409, "It has already gone off.")
    rather than the old, misleading 404 "not on the list any more"; deleting
    an active job, a second delete, and deleting a to-do that is done are
    unchanged;
  - the fast path: "snooze", "snooze 5 minutes", "snooze the alarm",
    "remind me again in 5 minutes" - and near-misses go to the model;
  - "CANCEL THAT": takes back only the last thing the fast path set, in this
    conversation, within two minutes, once; never another conversation's,
    never after the model answered in between, never one it found already
    there; a repeat withdrawn while its card waits; a snooze taken back frees
    its original; "never mind" with nothing to take back goes to the model;
  - NAMED LISTS: add (several items with commas), read, tick off, remove,
    which lists; the same words twice on one list are one item; a list's
    name is one to three plain words; clearing a named list only with the
    count the app showed, never the to-do list, and never by voice; a
    schedule.db from before the change opens and gains the columns;
  - "WHAT DID I MISS?": since the owner's previous message (touch), what went
    off, cards waiting (and how many came up since), unread email under the
    same gate and settings as the briefing (and says email was read when it
    names senders), what is next; never further back than a day; after a
    restart "the last 12 hours", said so; answered without the model and
    marked private; POST /api/briefing/now {"missed": true} answers it and
    keeps nothing as the latest briefing.

Every check fails on the code before this change: none of it existed. No
pytest, no network, no model.

AND IT IS HERMETIC (2026-10-18): its OPENJARVIS_HOME / JARVIS_HOME are a
throwaway folder under its own temp dir, its six-item inbox fixture lives
there, and the suite refuses to run at all if those names do not point
inside that folder - a patcher run must never read the owner's real
~/.openjarvis.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-quick-wins-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_SCHEDULE_DB"] = str(_TMP / "schedule.db")

#: THE SUITE'S OWN HOME AND ITS OWN INBOX FIXTURE (2026-10-18, Spotlight 2).
#: OPENJARVIS_CONFIG_DIR alone is not the whole "owner's data" story: the
#: modules that keep databases, receipts and an inbox read OPENJARVIS_HOME /
#: JARVIS_HOME BEFORE the config folder, and a suite that leaves them unset
#: falls through to ~/.openjarvis - the owner's real data. During a patcher run
#: (apply-patches.ps1 runs these suites inside the live installation) that is
#: data a check can read, and a write can change: the measured failure was
#: `expected 6, got 1` from a suite reading the live inbox instead of its own
#: fixture. So this suite names its own home, seeds its own six-item inbox
#: fixture there, and refuses to run at all unless both home names point
#: inside this temp folder.
_HOME = _TMP / "home"
_INBOX = _HOME / "inbox"
_INBOX.mkdir(parents=True, exist_ok=True)
#: The suite's own inbox fixture - six items, never the live installation's
#: folder. The first two are what the "what did I miss" email check reads, so
#: that check no longer depends on what is on the machine at all.
INBOX_FIXTURE = [
    {"from": "Alex <alex@example.com>", "subject": "Q4 numbers"},
    {"from": "noreply@github.com", "subject": "A pull request"},
    {"from": "Sam <sam@example.com>", "subject": "Friday"},
    {"from": "billing@example.com", "subject": "Your receipt"},
    {"from": "Ana <ana@example.com>", "subject": "Photos"},
    {"from": "news@example.com", "subject": "The weekly"},
]
for _i, _item in enumerate(INBOX_FIXTURE):
    (_INBOX / f"item-{_i + 1}.json").write_text(
        json.dumps(_item), encoding="utf-8")
os.environ["OPENJARVIS_HOME"] = str(_HOME)
os.environ["JARVIS_HOME"] = str(_HOME)


def _require_own_home_and_inbox() -> None:
    """Stop, plainly, unless this suite's HOME is its OWN temp folder.

    The same shape as `_where.require_shipped`: a suite that would read the
    owner's real home must say so in one named line, not fail a check that
    then looks like the code under test being wrong.
    """
    home = str(os.environ.get("OPENJARVIS_HOME") or "")
    try:
        same = bool(home) and Path(home).resolve() == _HOME.resolve()
    except OSError:
        same = False
    if not same:
        print("FAIL  the suite's OPENJARVIS_HOME is not its own temp folder "
              f"(got {home or '(unset)'}, expected {_HOME})")
        print("      Nothing here was tested: a suite that reads the owner's real "
              "home is the patcher-mode live-data defect this suite is about.")
        sys.exit(1)
    items = sorted(_INBOX.glob("*.json"))
    if len(items) != len(INBOX_FIXTURE):
        print(f"FAIL  the suite's own inbox fixture is not its "
              f"{len(INBOX_FIXTURE)} items (found {len(items)} in {_INBOX})")
        print("      Nothing here was tested: the inbox this suite reads must be "
              "its own, never the live installation's.")
        sys.exit(1)


_require_own_home_and_inbox()


def _fixture_inbox() -> list:
    """The suite's own six inbox items, read from its own temp folder."""
    return [json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(_INBOX.glob("*.json"))]


def _fixture_message(item: dict) -> bytes:
    """One fixture inbox item as the raw message `jarvis_email` would return."""
    return f"From: {item['from']}\r\n\r\n".encode("utf-8")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_schedule.py", "jarvis_quick.py", "jarvis_briefing.py", "jarvis_email.py",
                "jarvis_tellme.py", "jarvis_auto_learn.py")

if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

import jarvis_schedule as S  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as _chat_card_R  # noqa: E402
# 2026-12-15: a setting change asked for in chat shows a card first (the
# owner's decision, decisions.d/2026-12-15-setting-change-cards.md). This suite
# checks what happens once that card is approved, so the card answers yes
# here; test_chat_change_card.py proves the card itself.
_chat_card_R.CHAT_CARD_GATE = lambda action, detail, prompt: None
import jarvis_briefing as B  # noqa: E402
import jarvis_tellme as TM  # noqa: E402
import jarvis_auto_learn as AL  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Clock:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        return self.t


class Verdict:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome


class World:
    def __init__(self, t, *, name="w", answer="approved", spawn_now=True):
        self.clock = Clock(t)
        self.events, self.cards = [], []
        self.answer = answer
        path = _TMP / f"{name}-{len(os.listdir(_TMP))}.db"
        self.s = S.Scheduler(path, clock=self.clock, gate=self.gate, tier_of=lambda a: "ask",
                             spawn=(lambda fn: fn()) if spawn_now else (lambda fn: None),
                             publish=lambda k, d: self.events.append((k, d)))

    def gate(self, action, detail, prompt):
        self.cards.append(action)
        if self.answer == "approved":
            return Verdict(True, "ask", "approved")
        return Verdict(False, "ask", self.answer)


_AUDIT = []
_real_audit = S._audit
S._audit = lambda event, detail: _AUDIT.append((event, detail))


def use_tz(name):
    if not hasattr(time, "tzset"):
        return False
    os.environ["TZ"] = name
    time.tzset()
    return True


def local(y, mo, d, hh, mm):
    return S.wall_to_epoch(y, mo, d, hh, mm)


def wall(t):
    lt = time.localtime(t)
    return (lt.tm_year, lt.tm_mon, lt.tm_mday, lt.tm_hour, lt.tm_min)


class NoSockets:
    def __enter__(self):
        self.tried = []
        self.saved = (socket.socket.connect, urllib.request.urlopen, socket.create_connection)

        def refuse(*a, **k):
            self.tried.append(a[:1])
            raise AssertionError("a socket was opened")
        socket.socket.connect = refuse
        urllib.request.urlopen = refuse
        socket.create_connection = refuse
        return self

    def __exit__(self, *exc):
        socket.socket.connect, urllib.request.urlopen, socket.create_connection = self.saved


NOON = None


def say(w, text, conversation="conversation-1", seen=None):
    return Q.answer(text, sched=w.s, now=w.clock.t, conversation=conversation, seen=seen)

# --------------------------------------------------------------------------
#   Snooze
# --------------------------------------------------------------------------


def t_snooze_is_a_one_off_copy_of_what_went_off():
    use_tz("Europe/London")
    now = local(2026, 9, 25, 12, 0)
    w = World(now, name="snooze")
    a = w.s.add_at("alarm", now + 600, "get up")
    code, out = w.s.act(a["id"], "snooze")
    check("something that has not gone off cannot be snoozed (409, said)",
          code == 409 and "not gone off" in out["error"], out)
    w.clock.t = now + 600
    w.s.tick()
    went = w.s.went_off()
    check("it is listed under 'just went off', with when", [j["id"] for j in went] == [a["id"]]
          and went[0]["went_off_at"] == "12:10", went)
    code, out = w.s.act(a["id"], "snooze")
    copy = out.get("job") or {}
    check("snooze: 200, ten minutes when not said, in plain words",
          code == 200 and out["said"] == "Snoozed for 10 minutes - until 12:20.", out)
    check("... a NEW one-off job with the same words, marked snoozed",
          copy.get("id") != a["id"] and copy.get("kind") == "alarm" and copy.get("text") == "get up"
          and copy.get("snoozed") is True and copy.get("repeats") is False
          and abs(copy["due"] - (now + 1200)) < 1, copy)
    check("... and no card", w.cards == [])
    check("... and it leaves 'just went off' (its copy is on the list)", w.s.went_off() == [])
    code, out2 = w.s.act(a["id"], "snooze", 300)
    check("snoozing it again while the copy waits changes nothing, and says until when",
          code == 200 and out2.get("already") is True and out2["said"] == "Already snoozed until 12:20."
          and len([j for j in w.s.listed() if j["kind"] == "alarm"]) == 1, out2)
    w.clock.t = now + 1200
    check("the copy goes off at 12:20", w.s.tick() == [copy["id"]])
    code, out3 = w.s.act(copy["id"], "snooze", 300)
    check("... and can be snoozed in turn", code == 200 and "12:25" in out3["said"], out3)
    blob = json.dumps(w.events) + json.dumps(_AUDIT)
    check("no event and no audit line carries the words", "get up" not in blob)
    check("the events are ids, kinds, states, the notify flag and the fire time only",
          all(set(d) <= {"id", "kind", "state", "late", "notify", "fired_at"}
              for _, d in w.events),
          w.events[-3:])
    for secs, why in ((0, "no length"), (59, "under a minute"), (86401, "over a day")):
        code, out = w.s.act(copy["id"], "snooze", secs)
        check(f"a snooze of {why} is refused with a sentence", code == 400 and out.get("error"))
    d = w.s.add_todo("buy milk")
    check("a to-do cannot be snoozed", w.s.act(d["id"], "snooze")[0] == 409)


def t_snoozing_a_repeat_moves_only_that_one_time():
    use_tz("Europe/London")
    now = local(2026, 9, 25, 6, 0)       # Friday
    w = World(now, name="repeat")
    j = w.s.add_repeat("reminder", {"every": "weekday", "at": "07:00"}, "take my pills")
    w.clock.t = local(2026, 9, 25, 7, 0)
    w.s.tick()
    before = w.s.job(j["id"])
    code, out = w.s.act(j["id"], "snooze", 900)
    after = w.s.job(j["id"])
    check("a repeating reminder that went off can be snoozed", code == 200, out)
    check("... its own next time is still Monday 07:00 (the rule untouched)",
          wall(after["due"]) == (2026, 9, 28, 7, 0) and after["rule"] == before["rule"]
          and after["state"] == "active", after)
    check("... the copy is a one-off at 07:15", out["job"]["repeats"] is False
          and wall(out["job"]["due"]) == (2026, 9, 25, 7, 15))
    check("... and no card at all: a plain repeat needs none (2026-09-26)", w.cards == [])
    w.clock.t = local(2026, 9, 28, 7, 0)
    w.s.tick()
    check("when the repeat goes off again, it can be snoozed afresh",
          w.s.act(j["id"], "snooze")[0] == 200 and w.s.act(j["id"], "snooze")[1].get("already"))


def t_a_fired_entry_can_be_deleted():
    """DEF-008, closed on the owner's decision of 2026-10-13: "make delete
    work on a fired reminder". Before this, the READ route put a fired job
    under `went_off` for an hour while the WRITE route refused the very same
    id - 404 `no_such_job`, "That is not on the list any more." - so the PC
    listed an entry it would not let anyone clear. `snooze` was already
    routed before that gate; `delete` now is too, and it is the ONLY verb
    that gained this."""
    use_tz("Europe/London")
    now = local(2026, 10, 13, 12, 0)
    w = World(now, name="fired-delete")
    a = w.s.add_at("reminder", now + 600, "call Mum")
    w.clock.t = now + 600
    w.s.tick()
    check("a one-off reminder that went off is 'fired' and is shown under 'just went off'",
          w.s.job(a["id"])["state"] == "fired"
          and [j["id"] for j in w.s.status()["went_off"]] == [a["id"]], w.s.status())
    code, out = w.s.act(a["id"], "delete")
    check("... and it can be DELETED (the owner's decision, 2026-10-13)",
          code == 200 and out.get("ok") is True and out.get("said") == "Deleted.", out)
    st = w.s.status()
    check("... gone from `went_off` AND from `jobs` and `todo`",
          st["went_off"] == [] and st["jobs"] == [] and st["todo"] == [], st)
    check("... and gone by id as well", w.s.job(a["id"]) is None)
    check("... and a second delete says it is gone", w.s.act(a["id"], "delete")[0] == 404)
    check("... and no card was raised", w.cards == [])

    # The verbs that did NOT change. Pausing, resuming, ticking off or adding
    # time to something that has already gone off still refuses - with a
    # sentence that is true, instead of "not on the list any more" about a
    # job both apps are showing.
    b = w.s.add_at("reminder", w.clock.t + 600, "call Dad")
    w.clock.t += 600
    w.s.tick()
    code, out = w.s.act(b["id"], "pause")
    check("pause on a fired entry still refuses, and says why",
          code == 409 and out.get("error") == "It has already gone off."
          and "reason" not in out, out)
    for do, secs in (("resume", None), ("add_time", 60)):
        code, out = w.s.act(b["id"], do, secs)
        check(f"{do} on a fired entry still refuses too",
              code == 409 and out.get("error") == "It has already gone off.", out)
    check("... and it is still under 'just went off' after those refusals",
          [j["id"] for j in w.s.went_off()] == [b["id"]])
    check("... and snoozing a fired entry is unchanged (200; the fired job stays, "
          "only its copy is on the live list)",
          w.s.act(b["id"], "snooze", 300)[0] == 200 and w.s.job(b["id"]) is not None
          and len(w.s.listed()) == 1)

    # Everything that worked before still works.
    c = w.s.add_timer(600)
    check("delete on an ACTIVE job is unchanged", w.s.act(c["id"], "delete")[0] == 200
          and w.s.job(c["id"]) is None)
    check("... and a second delete of that one still says it is gone",
          w.s.act(c["id"], "delete")[0] == 404)
    d = w.s.add_todo("buy milk")
    w.s.act(d["id"], "done")
    check("a to-do that is done is on no list at all, so deleting it is still refused (404)",
          w.s.act(d["id"], "delete")[0] == 404)


def t_snooze_by_voice_or_typing():
    use_tz("Europe/London")
    now = local(2026, 9, 25, 12, 0)
    for text, secs, kind in (("snooze", None, None), ("Snooze 5 minutes", 300, None),
                             ("snooze for 20 minutes", 1200, None), ("snooze the alarm", None, "alarm"),
                             ("snooze it for another 5 minutes", 300, None),
                             ("remind me again in 10 minutes", 600, None),
                             ("Jarvis, snooze please", None, None)):
        got = Q.match(text, now)
        check(f"ours: {text!r}", got is not None and got.name == "snooze"
              and got.f.get("seconds") == secs and got.f.get("kind") == kind, got and got.f)
    for text in ("snooze button", "what is snooze", "how do i snooze my alarm", "snooze 10"):
        check(f"to the model: {text!r}", Q.match(text, now) is None)
    w = World(now, name="saysnooze")
    r = say(w, "snooze")
    check("nothing went off: said, nothing made",
          r.reply == "Nothing went off in the last day, so there is nothing to snooze."
          and w.s.listed() == [], r.reply)
    say(w, "set a pasta timer for 1 minute")
    w.clock.t = now + 60
    w.s.tick()
    r = say(w, "snooze 5 minutes")
    check("snooze: the timer that just went off, for 5 minutes",
          r.reply == "Snoozed the pasta timer for 5 minutes - until 12:06.", r.reply)
    r = say(w, "snooze")
    check("again: says it is already snoozed, changes nothing",
          "already snoozed until 12:06" in r.reply and len(w.s.timers()) == 1, r.reply)
    w.clock.t = now + 60 + 90000
    check("more than a day later, 'snooze' finds nothing to snooze",
          "nothing to snooze" in say(w, "snooze").reply)

# --------------------------------------------------------------------------
#   "Cancel that"
# --------------------------------------------------------------------------


def t_cancel_that_takes_back_only_the_last_thing_set_here():
    use_tz("Europe/London")
    now = local(2026, 9, 25, 12, 0)
    w = World(now, name="undo")
    say(w, "set a timer for 10 minutes")
    r = say(w, "cancel that")
    check("'cancel that' right after: the timer is gone, and it says which",
          r.reply == "Cancelled: the 10 minute timer." and w.s.timers() == [], r and r.reply)
    check("... once: a second 'cancel that' says so plainly, and is not handed to the model",
          say(w, "cancel that").reply == Q.UNDO_NOTHING_SAID)
    r = say(w, "remind me at 6pm to call Mum")
    r = say(w, "cancel that", conversation="conversation-2")
    check("another conversation cannot take it back", r.reply == Q.UNDO_NOTHING_SAID
          and len([j for j in w.s.listed() if j["kind"] == "reminder"]) == 1, r and r.reply)
    w.clock.t = now + S.UNDO_WINDOW + 1
    r = say(w, "cancel that")
    check("more than two minutes later: said, nothing cancelled",
          r.reply.startswith("That was more than 2 minutes ago, so nothing was cancelled")
          and len(w.s.listed()) == 1, r.reply)
    check("... and 'never mind' then is dropped, not handed to the model (2026-12-21)",
          say(w, "never mind").reply == Q.DISMISSED and len(w.s.listed()) == 1)
    check("... as is 'never mind, ignore this'",
          say(w, "never mind, ignore this").reply == Q.DISMISSED)
    w.clock.t = now + 600
    say(w, "set an alarm for 7am")
    r = say(w, "delete that reminder")
    check("'delete that reminder' after setting an alarm: said, nothing cancelled",
          r.reply == "The last thing set here was an alarm, not a reminder, so nothing was cancelled."
          and any(j["kind"] == "alarm" for j in w.s.listed()), r.reply)
    r = say(w, "no, cancel that alarm")
    check("'no, cancel that alarm' takes it back",
          r.reply == "Cancelled: the alarm for 07:00 tomorrow."
          and not any(j["kind"] == "alarm" for j in w.s.listed()), r.reply)
    say(w, "add stamps to my to-do list")
    say(w, "what's on my to-do list")
    # D6 (the live campaign of 2026-10-25): a READ-ONLY answer in between does
    # not take the record away. It used to: "Remind me next time ..." followed
    # by "what will you remind me of next time?" left "cancel that" with
    # nothing, so it cost 69.6 s on the model and the reminder stayed.
    r = say(w, "cancel that")
    check("a read-only answer in between: 'cancel that' still means the item just set",
          r is not None and r.reply == "Removed the item just added to your to-do list."
          and w.s.todos() == [], r and r.reply)
    r = say(w, "add stamps to my to-do list")
    r = say(w, "add stamps to my to-do list")
    check("an item that was already there is not 'set' now: nothing to take back",
          r.reply == "That is already on your to-do list."
          and say(w, "undo").reply == Q.UNDO_NOTHING_SAID and len(w.s.todos()) == 1)


def t_cancel_that_through_the_chat_request():
    use_tz("Europe/London")
    now = local(2026, 9, 25, 12, 0)
    w = World(now, name="undoturn")

    def turn(text, cid="abcdefgh-1", prov="typed"):
        body = {"messages": [{"role": "user", "content": text, "provenance": prov}],
                "conversation_id": cid}
        return Q.answer_turn(body, sched=w.s, now=w.clock.t)
    turn("set a timer for 5 minutes")
    check("the model answering in between: 'cancel that' is about ITS answer, not the timer",
          turn("what's the capital of Peru") is None
          and turn("cancel that").reply == Q.UNDO_NOTHING_SAID
          and len(w.s.timers()) == 1)
    turn("set a timer for 6 minutes")
    check("a pasted message in between counts the same",
          turn("x", prov="pasted") is None
          and turn("cancel that").reply == Q.UNDO_NOTHING_SAID and len(w.s.timers()) == 2)
    turn("set a timer for 7 minutes", cid="bad id!")
    check("no valid conversation id: nothing to take back",
          turn("cancel that", cid="bad id!").reply == Q.UNDO_NOTHING_SAID
          and len(w.s.timers()) == 3)
    turn("set a timer for 8 minutes")
    r = turn("never mind")
    check("'never mind' right after, same conversation: the timer is gone",
          r is not None and r.reply == "Cancelled: the 8 minute timer." and len(w.s.timers()) == 3,
          r and r.reply)


def t_cancel_that_for_a_repeat_a_list_and_a_snooze():
    use_tz("Europe/London")
    now = local(2026, 9, 25, 12, 0)
    w = World(now, name="undokinds", spawn_now=False)      # the card stays up
    say(w, "remind me every weekday at 7 to take my pills")
    r = say(w, "cancel that")
    check("a repeat (set up at once, no card since 2026-09-26): cancelled, off the list",
          r.reply == "Cancelled: the repeating reminder (every weekday (Monday to Friday) at 07:00)."
          and w.s.listed() == [], r.reply)
    say(w, "add milk, eggs and bread to the shopping list")
    r = say(w, "cancel that")
    check("three items added in one go: all three taken back",
          r.reply == "Removed the 3 items just added to your shopping list." and w.s.todos() == [],
          r.reply)
    say(w, "set an alarm for 12:05")
    w.clock.t = now + 300
    w.s.tick()
    say(w, "snooze")
    r = say(w, "cancel that")
    check("a snooze taken back: the copy is gone and the alarm is back under 'just went off'",
          r.reply == "Cancelled: the snooze." and [j["kind"] for j in w.s.went_off()] == ["alarm"]
          and w.s.listed() == [], r.reply)

# --------------------------------------------------------------------------
#   Named lists
# --------------------------------------------------------------------------


def t_list_names():
    check("'Shopping list' is kept as 'shopping'", S.list_key("Shopping list") == "shopping")
    check("the to-do list has no name", all(S.list_key(n) is None for n in
                                            (None, "", "to-do", "todo", "To do", "todo list")))
    for bad in ("all", "my list", "a b c d", "shop;ping", "x" * 31, "the"):
        try:
            S.list_key(bad)
            ok = False
        except ValueError as exc:
            ok = bool(str(exc))
        check(f"not a list's name, said why: {bad!r}", ok)
    check("titles", S.list_title("shopping") == "Shopping list" and S.list_title(None) == "To-do list")


def t_named_lists_by_voice_or_typing():
    use_tz("Europe/London")
    now = local(2026, 9, 25, 12, 0)
    OURS = {
        "add milk to the shopping list": ("todo_add", {"list": "shopping", "items": ["milk"]}),
        "Add Milk, eggs and bread to my shopping list": ("todo_add", {"list": "shopping",
                                                                      "items": ["Milk", "eggs", "bread"]}),
        "add mac and cheese to our shopping list": ("todo_add", {"items": ["mac and cheese"]}),
        "put Dune on my reading list": ("todo_add", {"list": "reading", "items": ["Dune"]}),
        "what's on my shopping list": ("todo_list", {"list": "shopping"}),
        "read me the shopping list": ("todo_list", {"list": "shopping"}),
        "my shopping list": ("todo_list", {"list": "shopping"}),
        "cross milk off the shopping list": ("todo_done", {"text": "milk", "list": "shopping"}),
        "tick off milk on my shopping list": ("todo_done", {"text": "milk", "list": "shopping"}),
        "remove eggs from the shopping list": ("todo_remove", {"text": "eggs", "list": "shopping"}),
        "clear the shopping list": ("list_clear", {"list": "shopping"}),
        "delete everything from the shopping list": ("list_clear", {"list": "shopping"}),
        "clear my to-do list": ("bulk", {}),
        "what lists do I have": ("lists_which", {}),
    }
    for text, (name, fields) in OURS.items():
        got = Q.match(text, now)
        ok = got is not None and got.name == name and all(got.f.get(k) == v for k, v in fields.items())
        check(f"ours: {text!r} -> {name}", ok, got and (got.name, got.f))
    for text in ("add salt to the pasta recipe", "what's on the list", "add it to my shopping list",
                 "add this to the list", "what should I add to my shopping list",
                 "add 5 minutes to the timer list please do", "make a shopping list for a party",
                 "put the kettle on"):
        got = Q.match(text, now)
        check(f"to the model: {text!r}", got is None or got.name not in (
            "todo_add", "todo_list", "list_clear"), got and (got.name, got.f))


def t_named_lists_act_and_answer():
    use_tz("Europe/London")
    now = local(2026, 9, 25, 12, 0)
    w = World(now, name="lists")
    r = say(w, "add milk, eggs and bread to the shopping list")
    check("three items, one answer", r.reply == "Added 3 items to your shopping list.", r.reply)
    r = say(w, "add Milk to the shopping list")
    check("the same words twice on one list are one item",
          r.reply == "That is already on your shopping list.", r.reply)
    say(w, "add milk to my to-do list")
    check("... but the same words on another list are another item",
          len([t for t in w.s.todos() if t["text"].lower() == "milk"]) == 2)
    r = say(w, "what's on my shopping list")
    check("read out, private", r.reply == "Your shopping list: milk, eggs and bread." and r.private,
          r.reply)
    r = say(w, "what's on my to-do list")
    check("the to-do list reads its own items, and names the other lists",
          r.reply == "One thing on your to-do list: milk. Other lists: shopping list." and r.private,
          r.reply)
    r = say(w, "cross milk off the shopping list")
    check("ticked off on the list named", r.reply == "Marked done."
          and [t["text"] for t in w.s.todos() if t["list"] == "shopping"] == ["eggs", "bread"]
          and any(t["text"] == "milk" and t["list"] == "" for t in w.s.todos()))
    r = say(w, "remove eggs from the shopping list")
    check("removed from the list named", r.reply == "Removed from your shopping list.", r.reply)
    r = say(w, "what lists do I have")
    check("which lists", r.reply == "Your lists, besides the to-do list: shopping list (1 item)."
          and r.private, r.reply)
    r = say(w, "clear the shopping list")
    check("'clear the shopping list' changes nothing and points to the app's Clear list",
          "Clear list" in r.reply and "are you sure?" in r.reply
          and "Nothing was changed" in r.reply and len(w.s.todos()) == 2, r.reply)
    check("'clear the packing list' (there is none) says so",
          say(w, "clear the packing list").reply == "There is nothing on your packing list.")
    lists = w.s.lists()
    check("lists() names the shopping list with its count",
          lists == [{"name": "shopping", "title": "Shopping list", "open": 1}], lists)
    st = w.s.status()
    check("GET /api/schedule carries the lists and each item's list",
          st["lists"] == lists and {t["list"] for t in st["todo"]} == {"", "shopping"})


def t_clearing_a_named_list_only_as_the_app_saw_it():
    use_tz("Europe/London")
    w = World(local(2026, 9, 25, 12, 0), name="clear")
    for t in ("milk", "eggs"):
        w.s.add_todo(t, list_name="shopping")
    w.s.add_todo("post the letter")
    code, out = w.s.clear_list("shopping", 3)
    check("the wrong count (something added since the app looked): 409, nothing cleared",
          code == 409 and "changed since you looked" in out["error"] and len(w.s.todos()) == 3, out)
    code, out = w.s.clear_list(None, 1)
    check("the to-do list is never cleared at once", code == 409 and len(w.s.todos()) == 3, out)
    code, out = w.s.clear_list("all", 1)
    check("'all' is not a list", code == 400)
    S._SCHED = w.s
    try:
        code, out = S.handle_act({"do": "clear_list", "list": "shopping", "count": True})
        check("a count that is not a whole number is refused", code == 400)
        code, out = S.handle_act({"do": "clear_list", "list": "shopping", "count": 2})
        check("the right count: cleared, said", code == 200 and out["said"] ==
              "Cleared your shopping list (2 items)." and [t["text"] for t in w.s.todos()] ==
              ["post the letter"], out)
        code, out = S.handle_add({"kind": "todo", "text": "tent", "list": "Camping list"})
        check("POST /api/schedule/add with a list", code == 200 and out["job"]["list"] == "camping")
        code, out = S.handle_add({"kind": "todo", "text": "tent", "list": "a b c d"})
        check("... and a bad list name is 400 with a sentence", code == 400 and out.get("error"))
    finally:
        S._SCHED = None
    src = (HERE / "jarvis_schedule.py").read_text(encoding="utf-8")
    code_only = re.sub(r'"""[\s\S]*?"""|#[^\n]*', "", src)
    check("still no DELETE that is not by id or by state in the scheduler's code",
          not re.search(r"DELETE FROM jobs(?! WHERE (?:id|state))", code_only))


def t_too_many_lists_is_said():
    w = World(time.time(), name="many")
    for i in range(S.MAX_LISTS):
        w.s.add_todo("x", list_name="box" + "abcdefghijklmnopqrstuvwxyz"[i])
    try:
        w.s.add_todo("x", list_name="one more")
        ok = False
    except OverflowError as exc:
        ok = "lists" in str(exc)
    check(f"a {S.MAX_LISTS + 1}th list is refused with a sentence", ok)


def t_an_older_file_gains_the_new_columns():
    path = _TMP / "old.db"
    c = sqlite3.connect(path)
    c.executescript("""CREATE TABLE jobs (id TEXT PRIMARY KEY, kind TEXT NOT NULL,
        text TEXT NOT NULL DEFAULT '', state TEXT NOT NULL, due REAL, rule TEXT, duration REAL,
        left_s REAL, created REAL NOT NULL, changed REAL NOT NULL, fired_at REAL, fired_due REAL,
        late INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT 'app');
        INSERT INTO jobs (id, kind, text, state, created, changed) VALUES
        ('s0123456789', 'todo', 'buy milk', 'active', 1, 1);""")
    c.commit()
    c.close()
    s = S.Scheduler(path, clock=Clock(1000.0), publish=lambda k, d: None, spawn=lambda fn: None)
    todo = s.todos()
    check("a schedule.db from before opens: the old item is on the to-do list",
          [(t["text"], t["list"]) for t in todo] == [("buy milk", "")], todo)
    check("... and a named list works on it", s.add_todo("eggs", list_name="shopping")["list"]
          == "shopping")

# --------------------------------------------------------------------------
#   "What did I miss?"
# --------------------------------------------------------------------------


def _deps(pending=0, created=None, senders=None, tools=(), asked=None, history=None):
    def gate(action, detail, prompt):
        if asked is not None:
            asked.append((action, detail.get("for")))
        return Verdict(True, "auto", "auto")
    return B.Deps(tier_of=lambda a: "auto", gate=gate, tools_enabled=lambda: set(tools),
                  pending_count=lambda: pending,
                  pending_created=(lambda: created) if created is not None else (lambda: None),
                  pending_history=(lambda: history) if history is not None else (lambda: None),
                  email_senders=senders, email_search=lambda *a: (_ for _ in ()).throw(
                      ConnectionRefusedError("no network")),
                  senders_on=lambda: senders is not None, publish=lambda k, d: None, deadline=5.0)


def t_what_did_i_miss_since_you_last_talked():
    use_tz("Europe/London")
    now = local(2026, 9, 25, 9, 0)
    w = World(now, name="missed")
    w.s.add_at("reminder", local(2026, 9, 25, 10, 0), "call the bank")
    w.s.add_at("alarm", local(2026, 9, 25, 11, 0))
    w.s.add_at("reminder", local(2026, 9, 25, 18, 0), "water the plants")
    w.s.add_todo("post the letter")
    w.clock.t = local(2026, 9, 25, 10, 0)
    w.s.tick()
    w.clock.t = local(2026, 9, 25, 11, 0)
    w.s.tick()
    w.clock.t = local(2026, 9, 25, 14, 30)
    # Build the deps OUTSIDE the no-socket window. Building them touches the
    # memory store, and on a machine that has never run one that loads - and the
    # first time, downloads - the embedding model over HTTP. That download is
    # not the briefing opening a socket, and counting it inside the window made
    # this check read as a bug while nothing was wrong (2026-10-03).
    deps = _deps(pending=2, created=[local(2026, 9, 25, 8, 0),
                                     local(2026, 9, 25, 12, 0)])
    # Warm it once, outside the window: the first pass through the memory store
    # loads - and the very first time on a machine, downloads from
    # huggingface.co:443 - the embedding model. That is the model arriving, not
    # the briefing reaching out, so the SECOND pass is what gets measured
    # (2026-10-03).
    B.build_missed(sched=w.s, now=w.clock.t, since=local(2026, 9, 25, 9, 30), deps=deps)
    with NoSockets() as ns:
        b = B.build_missed(sched=w.s, now=w.clock.t, since=local(2026, 9, 25, 9, 30),
                           deps=deps)
    check("no socket, no model", not ns.tried, repr(ns.tried))
    check("the heading says since when, and what that time is",
          b["heading"] == "What you missed since 09:30 today, when you last talked to Jarvis.",
          b["heading"])
    sec = {s["key"]: s for s in b["sections"]}
    check("what went off, in order, with the words as lines",
          sec["went_off"]["summary"] == "2 things went off: 1 reminder and 1 alarm."
          and sec["went_off"]["items"] == ["10:00 call the bank", "11:00 alarm"], sec["went_off"])
    check("cards waiting, and how many came up since",
          sec["approvals"]["summary"] == "2 cards are waiting for your yes or no. 1 of them came up "
          "since then. Open Jarvis to answer.", sec["approvals"]["summary"])
    check("what is next", sec["next"]["summary"] == "The next is at 18:00 today."
          and sec["next"]["items"] == ["18:00 today: water the plants"], sec["next"])
    check("email not set up: not mentioned", "email" not in sec)
    check("no weather line, private, never kept as the latest briefing",
          B.OUTSIDE_LINE not in b["text"] and b["private"] is True and b["source"] == "missed")
    b2 = B.build_missed(sched=w.s, now=w.clock.t, since=local(2026, 9, 25, 10, 30), deps=_deps())
    check("since later: only what went off after it",
          next(s for s in b2["sections"] if s["key"] == "went_off")["items"] == ["11:00 alarm"])
    b3 = B.build_missed(sched=w.s, now=w.clock.t, since=w.clock.t - 3 * 86400, deps=_deps())
    check("never further back than a day, and said so",
          b3["heading"].startswith("What you missed in the last 24 hours.") and not b3["since_known"])
    b4 = B.build_missed(sched=w.s, now=w.clock.t, since=None, deps=_deps())
    check("after a restart: the last 12 hours, said so",
          b4["heading"].startswith("What you missed in the last 12 hours.")
          and "restarted" in b4["heading"] and abs(b4["since"] - (w.clock.t - 12 * 3600)) < 1)
    b5 = B.build_missed(sched=w.s, now=w.clock.t, since=local(2026, 9, 25, 14, 0), deps=_deps())
    check("nothing since: said plainly",
          next(s for s in b5["sections"] if s["key"] == "went_off")["summary"] == "Nothing went off.")


def t_what_did_i_miss_covers_timed_out_cards_auto_facts_and_real_matches():
    """Ease-of-use audit row 12: "What did I miss?" also covers cards that
    timed out, facts saved automatically, and real "tell me when" matches -
    each its own labelled section, never merged into "went off"."""
    use_tz("Europe/London")
    now = local(2026, 9, 25, 12, 0)
    w = World(now, name="missedmore")
    # A real "tell me when" match, and one that never matched (an idle
    # check) - both set up the same way, with the one card.
    watch = {"source": "email", "sender": "Alex"}
    matched = w.s.add_repeat(TM.KIND, {"every": "minutes", "watch": watch}, TM.what_words(watch))
    idle_watch = {"source": "email", "sender": "Nobody"}
    w.s.add_repeat(TM.KIND, {"every": "minutes", "watch": idle_watch}, TM.what_words(idle_watch))
    check("both watches set up with the one card, no model", len(w.cards) == 2, w.cards)
    matched_at = local(2026, 9, 25, 13, 0)
    TM._save(matched["id"], w.s, matched_at=matched_at, matched_n=1, alert_count=1)
    # Facts saved automatically: a fake list_auto, so no real memory store
    # is needed here - the real one has its own tests.
    real_list_auto = AL.list_auto
    AL.list_auto = lambda limit=None, now=None, topics=None: {"facts": [
        {"id": 1, "text": "The owner's sister likes jazz.",
         "saved_at": int(local(2026, 9, 25, 13, 30))},
        {"id": 2, "text": "Too early to count - before 'since'.",
         "saved_at": int(local(2026, 9, 25, 9, 0))},
    ]}
    history = [
        {"state": "expired", "decided_at": local(2026, 9, 25, 13, 15), "action": "send_email"},
        {"state": "approved", "decided_at": local(2026, 9, 25, 13, 20), "action": "read_calendar"},
        {"outcome": "timed_out", "created": local(2026, 9, 25, 8, 0),
         "action": "send_email"},          # before "since": not counted
    ]
    try:
        w.clock.t = local(2026, 9, 25, 14, 30)
        b = B.build_missed(sched=w.s, now=w.clock.t, since=local(2026, 9, 25, 9, 30),
                           deps=_deps(history=history))
    finally:
        AL.list_auto = real_list_auto
    sec = {s["key"]: s for s in b["sections"]}
    check("real 'tell me when' matches: only the real one, with the notification's own words",
          sec["tellme"]["state"] == "ok"
          and sec["tellme"]["items"] == [f"{S.clock(matched_at)} An email from Alex arrived."],
          sec.get("tellme"))
    check("... and 'went off' does not also carry it (never double-counted)",
          sec["went_off"]["state"] == "empty", sec["went_off"])
    check("cards that timed out: only the one inside the window, plain English, not the "
          "approved one, not the one before 'since'",
          sec["timed_out"]["state"] == "ok"
          and sec["timed_out"]["items"] == [f"{S.clock(local(2026, 9, 25, 13, 15))} "
                                            "Atlas wants to send an email"]
          and sec["timed_out"]["summary"].startswith("1 approval card timed out"),
          sec.get("timed_out"))
    check("facts saved automatically: only the one saved after 'since'",
          sec["auto_facts"]["state"] == "ok"
          and sec["auto_facts"]["items"] == ["The owner's sister likes jazz."],
          sec.get("auto_facts"))


def t_an_idle_tell_me_when_check_alone_is_not_something_missed():
    """The control case the audit itself calls out: a "tell me when" that
    only ever looked, never matched, is not "something I missed" - not
    under its own section, and not folded into "went off" either."""
    use_tz("Europe/London")
    now = local(2026, 9, 25, 12, 0)
    w = World(now, name="onlyidle")
    watch = {"source": "email", "sender": "Nobody"}
    job = w.s.add_repeat(TM.KIND, {"every": "minutes", "watch": watch}, TM.what_words(watch))
    TM._save(job["id"], w.s, looked_at=local(2026, 9, 25, 12, 5), look_said="")
    w.clock.t = local(2026, 9, 25, 12, 30)
    b = B.build_missed(sched=w.s, now=w.clock.t, since=local(2026, 9, 25, 9, 30), deps=_deps())
    sec = {s["key"]: s for s in b["sections"]}
    check("a look with nothing matching: the section says so plainly, not 'failed'",
          sec["tellme"]["state"] == "empty" and sec["tellme"]["items"] == [], sec.get("tellme"))
    check("... and it is not counted under 'went off' either",
          sec["went_off"]["state"] == "empty", sec["went_off"])


def t_what_did_i_miss_reads_email_like_the_briefing():
    use_tz("Europe/London")
    os.environ["JARVIS_IMAP_HOST"] = "imap.example.com"
    try:
        w = World(local(2026, 9, 25, 12, 0), name="missedmail")

        def two(p, newest):
            # THE SUITE'S OWN FIXTURE, never the live installation's inbox:
            # the first two of its six items, read from its temp home.
            return 2, [_fixture_message(item) for item in _fixture_inbox()[:2]]
        asked = []
        with NoSockets() as ns:
            b = B.build_missed(sched=w.s, now=w.clock.t, since=w.clock.t - 3600,
                               deps=_deps(senders=two, tools=("email_check",), asked=asked))
        check("the read goes through the gate as email_read, saying what asked",
              asked == [("email_read", '"What did I miss?"')], asked)
        sec = next((s for s in b["sections"] if s["key"] == "email"), None)
        check("email set up: the count and who from, as the briefing reads them, no socket",
              sec is not None and sec["summary"] == "2 unread emails."
              and sec["items"] == ["From Alex and noreply@github.com"] and not ns.tried, sec)
        check("... and it says email was read (the names are outside text)",
              b["read"] == [B.EMAIL_TOOL])
    finally:
        os.environ.pop("JARVIS_IMAP_HOST", None)


def t_what_did_i_miss_by_voice_the_route_and_touch():
    use_tz("Europe/London")
    now = local(2026, 9, 25, 12, 0)
    for text in ("what did I miss", "What have I missed?", "did I miss anything", "catch me up",
                 "what's new", "what happened while I was away", "Jarvis, what did I miss?"):
        got = Q.match(text, now)
        check(f"ours: {text!r}", got is not None and got.name == "missed", got and got.name)
    for text in ("what did I miss in the meeting", "I miss my cat", "what's new in python 3.13"):
        check(f"to the model: {text!r}", Q.match(text, now) is None)
    w = World(now, name="missedturn")
    B._forget_seen()
    body = {"messages": [{"role": "user", "content": "hello", "provenance": "typed"}],
            "conversation_id": "abcdefgh-2"}
    Q.answer_turn(body, sched=w.s, now=local(2026, 9, 25, 11, 0))
    r = Q.answer_turn({"messages": [{"role": "user", "content": "what did I miss",
                                     "provenance": "voice"}], "conversation_id": "abcdefgh-2"},
                      sched=w.s, now=now)
    check("by voice: since the previous message (11:00), answered without the model",
          r is not None and r.reply.startswith("What you missed since 11:00 today")
          and Q.route_fields(r).get("gate") == "private" and r.intent == "missed", r and r.reply)
    check("touch: every chat message counts, whoever's words", B.touch(now + 5) == now)
    B._forget_seen()
    S._SCHED = w.s
    B.forget()
    try:
        code, out = B.handle_now({"missed": True}, sched=w.s, deps=_deps())
        check("POST /api/briefing/now {\"missed\": true}: the answer, source 'missed'",
              code == 200 and out["briefing"]["source"] == "missed"
              and "12 hours" in out["briefing"]["heading"], out)
        check("... not kept as the latest briefing", B.latest() is None)
        code, out = B.handle_now({"missed": True}, sched=w.s, deps=_deps())
        check("... and asking counts as looking: the next one is since then",
              code == 200 and "when you last talked to Jarvis" in out["briefing"]["heading"])
    finally:
        S._SCHED = None
        B._forget_seen()


def t_the_briefing_counts_named_lists_apart():
    use_tz("Europe/London")
    w = World(local(2026, 9, 25, 7, 0), name="brieflists")
    w.s.add_todo("post the letter")
    w.s.add_todo("milk", list_name="shopping")
    w.s.add_todo("eggs", list_name="shopping")
    b = B.build(sched=w.s, now=w.clock.t, deps=_deps())
    sec = next(s for s in b["sections"] if s["key"] == "todo")
    check("the briefing's to-do part: the to-do list, and each named list as one counted line",
          sec["summary"] == "1 open item. 1 other list has items."
          and sec["items"] == ["post the letter", "Shopping list: 2 items"], sec)


def t_the_words_match_both_apps():
    js = (REPO / "jarvis-desktop" / "src" / "coming-up.js").read_text(encoding="utf-8")
    kt = (REPO / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis" / "client"
          / "net" / "Schedule.kt").read_text(encoding="utf-8")
    check("the fast path's 'Clear list' is the apps' button", 'CLEAR_LIST_LABEL = "Clear list"' in js
          and 'CLEAR_LIST = "Clear list"' in kt and "Clear list" in Q.LIST_CLEAR_IN_APP)
    check("ten minutes everywhere", "SNOOZE_SECONDS = 600" in js and "SNOOZE_SECONDS = 600" in kt
          and S.SNOOZE_DEFAULT == 600.0)
    bj = (REPO / "jarvis-desktop" / "src" / "briefing.js").read_text(encoding="utf-8")
    bk = (REPO / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis" / "client"
          / "net" / "Briefing.kt").read_text(encoding="utf-8")
    check("'What did I miss?' in both apps and on the PC",
          B.MISSED_LABEL in bj and B.MISSED_LABEL in bk)


# --------------------------------------------------------------------------
#   The live campaign of 2026-10-25: the fast lane's own defects (D3, D5,
#   D11a, D11b, D11c, and the guide that answers without the model, D1b)
# --------------------------------------------------------------------------
#
# Every check here failed on the code before this change: each one is a row
# of ../.dsh-scratch/LIVE-TOOLS-2026-10-25/CAMPAIGN-REPORT.md measured on the
# live Jarvis on 2026-10-25, and the architect's ruling Q1/Q6/Q9.

def t_the_clock_and_the_date_come_from_this_pc():
    use_tz("Europe/London")
    now = local(2026, 9, 25, 20, 16)          # the PC's clock in the campaign
    w = World(now, name="clock")
    for said in ("what time is it?", "What's the time?", "what time is it now",
                 "tell me the time"):
        check(f"{said!r} is the PC's clock, not the model's",
              Q.match(said) is not None and Q.match(said).name == "time_now", Q.match(said))
    started = time.monotonic()
    r = say(w, "what time is it?")
    elapsed = time.monotonic() - started
    check("the answer is the PC's own time (20:16), in one line",
          r is not None and r.reply == "It is 20:16 on Friday 25 September.", r and r.reply)
    check(f"...answered in well under a second ({elapsed:.4f} s)", elapsed < 0.5)
    check("...on the 'no AI model' lane, so no turn can reach a model",
          Q.route_fields(r).get("lane") == "no AI model"
          and Q.route_fields(r).get("quick") == "time_now", Q.route_fields(r))
    check("the date, from the same clock",
          say(w, "what's the date?").reply == "It is Friday 25 September 2026.")
    check("the day of the week alone",
          say(w, "what day is it today").reply == "It is Friday 25 September 2026.")
    check("both at once", say(w, "what is the time and date").reply
          == "It is 20:16 on Friday 25 September 2026.")
    for said in ("what time is the meeting", "what time is it in new york",
                 "how long does it take to boil an egg"):
        check(f"{said!r} is still the model's (not a clock question)",
              Q.match(said) is None, Q.match(said))
    with NoSockets() as ns:
        say(w, "what time is it?")
    check("...and it opens no socket at all", ns.tried == [], ns.tried)


def t_turn_on_a_setting_in_the_owners_own_words():
    """D5: a real setting, named the way the owner said it, raises its OWN card.

    The campaign's two failures: "Turn on learning in the background" (the
    owner's own level test) and "Change your settings: turn on remembering
    sensitive topics automatically." (the Lead's card test) both went to the
    model, which has no settings tool, and answered that the setting did not
    exist. Both are the registry's own setter now - the SAME function, card,
    tier and PC-only check a tap in Settings uses.
    """
    use_tz("Europe/London")
    now = local(2026, 9, 25, 21, 5)
    w = World(now, name="settingswords")
    import jarvis_settings_registry as R
    import jarvis_auto_learn as AL
    calls = []
    real_post = AL.handle_post

    def fake_post(path, body, *a, **k):
        calls.append((path, dict(body or {})))
        if path.endswith("/sensitive"):
            return 200, {"ok": True, "waiting": True,
                         "message": "Waiting for your approval: one card is on your screen."}
        return 200, {"ok": True, "message": "Background learning is on."}

    AL.handle_post = fake_post
    try:
        for said, key, on in (
                ("Turn on learning in the background", "background_learning", True),
                ("turn off learning in the background", "background_learning", False),
                ("Change your settings: turn on remembering sensitive topics automatically.",
                 "learn_sensitive_topics", True),
                ("turn on remembering sensitive topics automatically",
                 "learn_sensitive_topics", True)):
            got = Q.match(said)
            check(f"{said!r} is {key} = {on}, from code",
                  got is not None and got.name == "settings_bool"
                  and got.f == {"key": key, "on": on}, got)
        calls.clear()
        r = say(w, "Change your settings: turn on remembering sensitive topics automatically.")
        check("...and the ask-tier card comes from the registry's own setter",
              r is not None and r.intent == "settings_bool"
              and calls and calls[0][0].endswith("/api/memory/learning/sensitive")
              and calls[0][1] == {"enabled": True}, (r and r.reply, calls))
        check("...the answer is the setter's own words, not a denial",
              r.reply == "Waiting for your approval: one card is on your screen.", r.reply)
        calls.clear()
        # The fake route records the call but does not change the state the
        # registry reads, and since the 2026-11-07 no-op rule an already-on
        # switch answers "already on. Nothing was changed." and calls no
        # setter. Force the read to say off for this turn so the test measures
        # the route, not the no-op.
        _real_current = R.current_value
        R.current_value = (lambda setting: "off"
                           if getattr(setting, "key", "") == "background_learning"
                           else _real_current(setting))
        try:
            r = say(w, "Turn on learning in the background")
            check("...and background learning goes through its own route",
                  r is not None and calls and calls[0][0].endswith("/api/memory/learning/auto")
                  and calls[0][1] == {"enabled": True}, calls)
        finally:
            R.current_value = _real_current
    finally:
        AL.handle_post = real_post
    check("the words name the switches the registry already has",
          [b.key for b in R.BOOL_SETTINGS if b.key in ("background_learning",
                                                       "learn_sensitive_topics")]
          == ["background_learning", "learn_sensitive_topics"])
    for said in ("turn off the kitchen light", "turn on graphics card",
                 "turn off the turbo setting"):
        got = Q.match(said)
        ok = got is None or got.name in ("settings_unknown", "feature_switch_refused")
        # 2026-10-31 (chat audit): a REAL light command is answered honestly -
        # the home-control tool is off - instead of raising the "lights without
        # a card" SETTING card. That answer is a fixed read-only sentence, so
        # it still changes nothing and guesses nothing.
        if got is not None and got.name == "honest_chat":
            ok = (got.f.get("shape") == "lights_off"
                  and got.name in Q.READ_ONLY_INTENTS)
        check(f"{said!r} changes nothing (no card, no guess)", ok, got)


def t_the_briefing_does_not_say_the_same_line_twice():
    """D11a: R3 printed the Pulse's two lines, then the same two as sections."""
    text = "\n".join([
        "Your briefing for Saturday 24 October, made at 20:14.",
        "Weather and news: not available.",
        "Today: Nothing else set for today.",
        "To-do list: Nothing on your to-do list.",
        "Pulse: Nothing else set for today.",
        "Pulse: Nothing on your to-do list.",
        "Not included: your calendar is not set up for Jarvis on this PC.",
    ])
    got = Q._briefing_without_repeats(text)
    check("a Pulse line that repeats a section is dropped",
          "Pulse: Nothing else set for today." not in got
          and "Pulse: Nothing on your to-do list." not in got, got)
    check("...and nothing else changes: every other line is kept, in order",
          got.split("\n") == [ln for ln in text.split("\n") if not ln.startswith("Pulse: ")],
          got)
    extra = text + "\nPulse: 2 approval cards are waiting for your yes or no."
    check("a Pulse line that adds something stays",
          "Pulse: 2 approval cards are waiting" in Q._briefing_without_repeats(extra))
    check("idempotent: a second pass changes nothing",
          Q._briefing_without_repeats(got) == got)


def t_pc_help_is_fast_and_still_gives_real_numbers():
    """D11b: R9 was right and took 10.44 s - the whole cost is one PowerShell
    call that samples every process twice, a second apart.

    What this proves: a cold answer waits only PC_HELP_WAIT for that call and
    answers with the numbers the cheap readings already have, saying plainly
    that the program list is still being read; and once it has arrived, the
    next question has the whole answer, with the processor figure.
    """
    import jarvis_pc_help as PCH
    real_readers = PCH.real_readers
    wait_before = Q.PC_HELP_WAIT
    release = threading.Event()

    def slow_programs():
        release.wait(2.0)
        return {"cores": 8, "cpu_percent": 36.0, "procs": [], "gpu": []}

    def readers():
        return PCH.Readers(programs=slow_programs,
                           memory=lambda: {"total_bytes": 32 * 1024 ** 3,
                                           "available_bytes": 7 * 1024 ** 3},
                           disks=lambda: [], uptime=lambda: 3600.0,
                           cards=lambda: [], models=lambda: [])
    PCH.real_readers = readers
    Q.PC_HELP_WAIT = 0.15
    Q._pc_help_forget()
    try:
        started = time.monotonic()
        r = Q._run_pc_help(Q.Intent("pc_help", {"topic": "slow"}))
        elapsed = time.monotonic() - started
        check(f"a cold answer comes back in well under a second ({elapsed:.3f} s)",
              elapsed < 1.0)
        check("...with the REAL memory numbers it could read at once",
              "25.0 GB of 32.0 GB" in r.reply or "78%" in r.reply, r.reply)
        check("...and says plainly that the program list is still being read",
              Q.PC_HELP_STILL in r.reply, r.reply)
        check("...naming no program, so the answer is not private",
              r.private is False and r.read == [], (r.private, r.read))
        release.set()
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            with Q._PC_HELP_PROGRAMS_LOCK:
                if Q._PC_HELP_PROGRAMS["value"] is not None:
                    break
            time.sleep(0.01)
        Q._pc_help_forget()
        started = time.monotonic()
        r = Q._run_pc_help(Q.Intent("pc_help", {"topic": "slow"}))
        elapsed = time.monotonic() - started
        check("once the program list has arrived, the next answer has it",
              "Your processor is 36% busy" in r.reply, r.reply)
        check(f"...and that one is fast too ({elapsed:.3f} s)", elapsed < 1.0)
        # Both readings were taken, and the first was never a guess.
        check("no made-up number anywhere", "0%" not in r.reply, r.reply)
    finally:
        PCH.real_readers = real_readers
        Q.PC_HELP_WAIT = wait_before
        Q._pc_help_forget()


def t_how_are_you_doing_is_answered_here():
    """D11c: R14 spent 99.1 s and two web searches to say it did not know."""
    use_tz("Europe/London")
    now = local(2026, 9, 25, 20, 20)
    w = World(now, name="wellbeing")
    for said in ("how are you?", "how are you doing?", "How's it going?",
                 "how do you feel today"):
        check(f"{said!r} is answered from a fixed honest line",
              Q.match(said) is not None and Q.match(said).name == "wellbeing_now",
              Q.match(said))
    r = say(w, "how are you doing?")
    check("...which says plainly that Jarvis is a program",
          r is not None and r.reply == Q.WELLBEING_SAID, r and r.reply)
    for said in ("how am I doing?", "how am i doing today", "how is my day going"):
        check(f"{said!r} with no focus session is answered here, not by the model",
              Q.match(said) is not None and Q.match(said).name == "wellbeing_me",
              Q.match(said))
    r = say(w, "how am I doing?")
    check("...saying there is no session to report on, and how to start one",
          r is not None and r.reply == Q.NO_FOCUS_SAID
          and "focus for 30 minutes" in r.reply, r and r.reply)
    real_on = Q._focus_on
    Q._focus_on = lambda: True
    try:
        check("while a focus session runs, 'how am I doing?' stays the session's status",
              Q.match("how am I doing?").name == "focus_status",
              Q.match("how am I doing?"))
    finally:
        Q._focus_on = real_on
    for said in ("how are you doing on the project", "how are you doing the washing up"):
        check(f"{said!r} is still the model's", Q.match(said) is None, Q.match(said))
    with NoSockets() as ns:
        say(w, "how are you doing?")
    check("...and neither question opens a socket", ns.tried == [], ns.tried)


def t_the_feature_guide_answers_without_the_model():
    """D1b: A7c's words missed every matcher and the model invented four names."""
    for said, fid in (
            ("explain the prompt coach feature from your feature guide", "prompt-coach"),
            ("use the feature guide to explain the prompt coach", "prompt-coach"),
            ("check the feature guide for the prompt coach", "prompt-coach"),
            ("tell me about the prompt coach in your feature guide", "prompt-coach"),
            ("explain the prompt coach", "prompt-coach")):
        got = Q.match(said)
        check(f"{said!r} is answered from the guide, with no model",
              got is not None and got.name == "feature_explain"
              and got.f.get("id") == fid, got)
    got = Q.match("use the feature guide to explain banana mode")
    check("a name the guide does not have is said so, never invented",
          got is not None and got.name == "feature_unknown", got)
    check("...in words that say the list does not have it",
          got is not None and "do not have a feature called" in Q.run(got, None, 0.0).reply)
    # Naming the guide IS the context, so an ordinary question about the world
    # still goes to the model - only the guide-named sentence gets the guide's
    # own "not in the list" answer.
    check("'explain the greenhouse effect' is still the model's (no guide named)",
          Q.match("explain the greenhouse effect") is None,
          Q.match("explain the greenhouse effect"))
    got = Q.match("use the feature guide to explain the greenhouse effect")
    check("...but the SAME words naming the guide get the guide's own answer",
          got is not None and got.name == "feature_unknown", got)


def t_parking_is_answered_here_and_needs_no_model():
    """"find cheap parking near ..." is the fast path's, not the model's.

    THE POINT OF PUTTING IT HERE (2026-10-30): the parking blueprint of
    2026-10-29 wanted a `find_parking` TOOL, which would have taken one of the
    six tool slots the Live budget has on the 8 GB card. It is a sentence
    instead - zero model tokens, zero tool slots - and this check holds that
    property: `Q.answer` returns a parking answer, and the pricing module is
    never allowed to reach a socket here.
    """
    import jarvis_parking as P
    seen = {}
    real = P.find_parking

    def fake(place=None, start_dt=None, end_dt=None, **kwargs):
        seen["place"] = place
        seen["minutes"] = int((end_dt - start_dt).total_seconds() // 60)
        return {"ok": False, "reason": "stub: no map here"}

    P.find_parking = fake
    try:
        with NoSockets() as ns:
            res = Q.answer("find cheap parking near pike place market tomorrow "
                           "from 4:15 pm to 9 pm", now=local(2026, 10, 29, 13, 0),
                           client_surface="phone")
    finally:
        P.find_parking = real
    check("parking: the sentence is answered without the model",
          res is not None and res.intent == "parking_lookup", res)
    check("parking: the place and the 285-minute window reached the module",
          seen.get("place") == "pike place market" and seen.get("minutes") == 285, seen)
    check("parking: nothing opened a socket on the way", ns.tried == [], ns.tried)
    check("parking: a failure is one plain sentence, never a price",
          res is not None and "could not look up parking" in res.reply
          and "$" not in res.reply, res and res.reply)
    for said in ("how do parking meters work", "what is a parking minimum"):
        check(f"parking: {said!r} still goes to the model", Q.match(said) is None,
              Q.match(said))


def t_phone_state_sentences_keep_their_own_owners():
    """2026-10-31 (post-deploy audit): the new phone-STATE read must not take
    the pairing how-to, the ring-my-phone action, or the account-connection
    path. Quick-wins is where one sentence's owner is pinned, so the guard
    lives here too (the answer itself is proved in test_chat_honesty.py)."""
    for said in ("pair my phone", "connect my phone", "how do I pair my phone?",
                 "pair a new phone", "connect my phone to jarvis"):
        got = Q.match(said)
        check(f"{said!r} is still the pairing how-to",
              got is not None and got.name == "pair_phone", got)
    for said in ("ring my phone", "find my phone"):
        got = Q.match(said)
        check(f"{said!r} is still the ring-my-phone action",
              got is not None and got.name == "phone_ring", got)
    got = Q.match("is my phone connected?")
    check("'is my phone connected?' is the state read, not an account path",
          got is not None and got.name == "devices_list"
          and (got.f or {}).get("topic") == "phone", got)
    check("... and it is not the account-connection path (S6 rule)",
          got is not None and got.name != "connect_account", got)
    got = Q.match("connect my phone to the wifi")
    check("a different 'connect my phone' sentence is not the state read",
          got is None or (got.name, (got.f or {}).get("topic")) !=
          ("devices_list", "phone"), got)


def t_a_list_answer_in_live_carries_the_list_not_a_pointer():
    """The owner's report of 2026-11-04, the fast-path half.

    A list-producing fast path must carry the REAL items in its answer: Live
    is the same answer as a typed chat, "just complete into speech". Nothing
    in the quick path may replace the list with a sentence that points at the
    screen. (Whether the app may SPEAK it is the app's own privacy rule, and
    that is unchanged: this checks the pool of words it would speak is the
    owner's real list, never a pointer.)"""
    now = local(2026, 11, 5, 12, 0)
    w = World(now, name="live-list")
    w.s.add_todo("buy milk")
    w.s.add_todo("call the plumber")
    w.s.add_todo("post the form")
    typed = Q.answer("what's on my to-do list?", sched=w.s, now=now,
                     conversation="c-live-list")
    live = Q.answer("what's on my to-do list?", sched=w.s, now=now,
                    conversation="c-live-list", live=True)
    check("the to-do list answer lists the owner's real items",
          typed is not None and "buy milk" in typed.reply
          and "call the plumber" in typed.reply and "post the form" in typed.reply,
          None if typed is None else typed.reply)
    check("Live gets the SAME answer, every item still in it",
          live is not None and typed is not None and live.reply == typed.reply,
          None if live is None else live.reply)
    check("...and neither answer points at the screen instead of saying them",
          live is not None and "on your screen" not in live.reply.lower()
          and "see below" not in live.reply.lower()
          and "see the list" not in live.reply.lower(),
          None if live is None else live.reply)


def t_quick_dispatch_sets_are_disjoint_and_reachable():
    """Q1/Q2/Q3 (architect rulings, 2026-11-07). A DISPATCH set is not a
    read-mark: every name in one is routed to its runner before the rest of
    run(), so a read-only intent must live in READ_ONLY_INTENTS instead, and
    every dispatch name must be handled by the runner it routes to. The
    Wave-8 build shipped with `repo_watch_list` in _REMINDER_INTENTS, so
    "What am I watching?" answered with the timers sentence; these checks
    fail on that build and pass on the fix."""
    buckets = {}
    for name in dir(Q):
        if name == "READ_ONLY_INTENTS":
            continue
        value = getattr(Q, name)
        if name.endswith("_INTENTS") and isinstance(value, (set, frozenset)):
            buckets[name] = set(value)
        elif name in ("_MEASURED_SELF_WORDS", "_SELF_CODE_INTENTS"):
            buckets[name] = set(value)
    check("the dispatch buckets were found", len(buckets) >= 6, sorted(buckets))
    overlaps = []
    names = sorted(buckets)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            both = buckets[a] & buckets[b]
            if both:
                overlaps.append((a, b, sorted(both)))
    check("no intent name sits in two dispatch buckets", not overlaps, overlaps)
    holders = [k for k, v in buckets.items() if "repo_watch_list" in v]
    check("the repo-watch list is not in a dispatch bucket (the Wave-8 bug)",
          not holders, holders)
    check("the repo-watch list is marked read-only (it must not clear "
          '"cancel that")', "repo_watch_list" in Q.READ_ONLY_INTENTS)
    fallbacks = []
    for name in sorted(Q._REMINDER_INTENTS):
        got = Q._run_reminders(name, "capability")
        if got.intent != name:
            fallbacks.append((name, got.intent, got.reply[:80]))
    check("every _REMINDER_INTENTS name has its own branch (no silent "
          "fallback to the capability answer)", not fallbacks, fallbacks)
    sched = S.get()
    intent = Q.match("What am I watching?")
    check("... the watch-list sentence matches the watch list",
          intent is not None and intent.name == "repo_watch_list", intent)
    ran = Q.run(intent, sched, time.time()) if intent is not None else None
    check("... and run() reaches the watch-list runner, not the reminder "
          "answer", ran is not None and ran.intent == "repo_watch_list"
          and "timer" not in ran.reply.lower(),
          None if ran is None else (ran.intent, ran.reply[:160]))
    priv = Q.answer("What am I watching?", sched=sched, private=True)
    check("... a PRIVATE chat still answers that read deterministically "
          "(ruling Q3)", priv is not None and priv.intent == "repo_watch_list",
          None if priv is None else (priv.intent, priv.reply[:120]))
    bare_clock = Q.match("what time is it?")
    tail_clock = Q.match("what time is it? in one sentence")
    check("... a trailing 'in one sentence' is retried and reaches the clock "
          "door", bare_clock is not None and tail_clock is not None
          and tail_clock.name == bare_clock.name,
          (None if bare_clock is None else bare_clock.name,
           None if tail_clock is None else tail_clock.name))
    bare_ce = Q.match("turn on cloud escalation")
    tail_ce = Q.match("Turn on cloud escalation. One sentence.")
    check("... and 'One sentence.' no longer loses the cloud-escalation "
          "answer", bare_ce is not None and tail_ce is not None
          and bare_ce.name == tail_ce.name == "cloud_escalation_set",
          (None if bare_ce is None else bare_ce.name,
           None if tail_ce is None else tail_ce.name))
    helper = Q._strip_meta_instruction("Turn on cloud escalation. One sentence.")
    check("... the helper strips only a real tail",
          helper == "Turn on cloud escalation"
          and Q._strip_meta_instruction("summarise this in one sentence")
          == "summarise this"
          and Q._strip_meta_instruction("what is the weather") is None,
          helper)



def t_advice_about_one_preset_wins_over_the_one_preset_model_ask():
    """The live 0.2.441 acceptance row (2026-11-09): "which model is better for
    the Coding preset?" was answered 'There is no preset called "better for the
    Coding"' - the one-preset "what model does <name> use" ask read the whole
    phrase as a preset name. The advice for one named preset must run first,
    and the older ask must still answer its own sentence."""
    sent = "which model is better for the Coding preset?"
    ask = Q._model_chat(sent)
    check("'which model is better for <preset>' classifies as preset_best",
          ask is not None and ask.name == "preset_best"
          and str((ask.f or {}).get("name") or "").lower() == "coding",
          None if ask is None else (ask.name, ask.f))
    row = Q._preset_lookup_words("coding") or {}
    model = str(row.get("model") or "")
    answer = Q._run_preset_best(ask.f) if ask is not None else None
    check("... and its answer names the Coding preset's real model",
          answer is not None and bool(model) and model in answer.reply,
          (model, getattr(answer, "reply", "")))
    older = Q._model_chat("what model does the coding preset use")
    check("the older 'what model does <preset> use' question still classifies as preset_model",
          older is not None and older.name == "preset_model"
          and str((older.f or {}).get("name") or "").lower() == "coding",
          None if older is None else (older.name, older.f))


def t_pairing_answers_cover_more_than_a_phone():
    """2026-11-14 (the device-awareness wave): the pairing answer is chosen by
    the THING the owner named.

    It was phone-shaped: "how do I add my laptop" matched the reminder family's
    how-to and "how do I pair my iPad" fell to the model. A phone keeps the two
    screens and its card; a laptop/tablet/iPad/browser gets the terminal key and
    the browser pairing sheet; a second PC is told plainly it is not supported
    yet. Every shape is read-only and keeps the cardless Devices jump.
    """
    for said in ("how do I pair my phone", "how do I pair my phone with Jarvis",
                 "pair my phone", "how do I connect my phone to jarvis",
                 "how do I pair a second phone"):
        got = Q.match(said)
        check(f"{said!r} is still the phone pairing how-to",
              got is not None and got.name == "pair_phone"
              and (got.f or {}).get("thing") == "phone", got)
    r = Q.answer("how do I pair my phone", sched=S.get(), now=time.time())
    check("the phone answer still names both screens, the card and the two networks",
          r is not None and "Pair a phone" in r.reply and "Pair with your PC" in r.reply
          and "Tailscale" in r.reply and "NordVPN Meshnet" in r.reply,
          None if r is None else r.reply)

    for said in ("how do I add my laptop", "how do I pair my iPad",
                 "how do I pair my tablet", "how do I add a browser",
                 "how do I add another laptop", "how do I connect my laptop to jarvis"):
        got = Q.match(said)
        check(f"{said!r} is the laptop/tablet/browser pairing answer",
              got is not None and got.name == "pair_phone"
              and (got.f or {}).get("thing") == "browser", got)
        r = Q.answer(said, sched=S.get(), now=time.time())
        reply = r.reply if r is not None else ""
        for want in ("jarvis_devices.py --add-device", "--kind laptop", "jdk1",
                     ":4719", "pairing sheet"):
            check(f"... {said!r} says {want!r}", want in reply, reply)
        check(f"... {said!r} says the key never goes in a chat, a note or a log",
              "never goes in a chat, a note or a log" in reply, reply)
        check(f"... {said!r} jumps to the Devices card and changes nothing",
              r is not None and r.open_settings == "devices" and not r.made, r)

    second = Q.match("how do I pair a second PC")
    check("'how do I pair a second PC' is the unsupported second-PC shape",
          second is not None and second.name == "pair_phone"
          and (second.f or {}).get("thing") == "second_pc", second)
    r = Q.answer("how do I pair a second PC", sched=S.get(), now=time.time())
    reply = r.reply if r is not None else ""
    check("... it says not supported yet, never a promise",
          "not supported yet" in reply and "will not promise" in reply, reply)
    check("... and it says the thin client is designed, not built",
          "designed, not built" in reply, reply)
    check("... with the same cardless Devices jump and no change",
          r is not None and r.open_settings == "devices" and not r.made, r)

    # 2026-12-03 field test: the product is Atlas now, and the live app answered
    # "how do I pair my phone?" and "how do I pair a new laptop with a fresh
    # download of Atlas?" with an invented procedure. `normalise` only knew the
    # old name, and the second sentence had no shape at all.
    for said in ("how do I pair my phone with Atlas", "hey atlas, how do I pair my phone",
                 "atlas, how do I pair my phone"):
        got = Q.match(said)
        check(f"{said!r} is the phone pairing how-to (Atlas name)",
              got is not None and got.name == "pair_phone"
              and (got.f or {}).get("thing") == "phone", got)
    for said in ("how do I pair a new laptop with a fresh download of Atlas?",
                 "how can I add my laptop with a new install of Atlas"):
        got = Q.match(said)
        check(f"{said!r} names a computer with its OWN copy: the second-PC answer",
              got is not None and got.name == "pair_phone"
              and (got.f or {}).get("thing") == "second_pc", got)
    r = Q.answer("how do I pair my phone", sched=S.get(), now=time.time())
    check("the answers say Atlas, not Jarvis, where a person reads them",
          r is not None and "open Atlas," in r.reply and "Jarvis" not in r.reply,
          None if r is None else r.reply)

    generic = Q.match("how do I add another device")
    check("'how do I add another device' names both real doors, not one guess",
          generic is not None and generic.name == "pair_phone"
          and (generic.f or {}).get("thing") == "device", generic)
    r = Q.answer("how do I add another device", sched=S.get(), now=time.time())
    greply = r.reply if r is not None else ""
    check("... it says the phone's two screens and the terminal key",
          "Pair a phone" in greply and "jarvis_devices.py --add-device" in greply,
          greply)

    # 2026-12-06 field test: "where do I turn on signed approvals for my phone?"
    # was answered by the model with "I'm not sure there is such a setting" -
    # but the setting exists, on the PHONE. Words only: no key is registered, no
    # card is raised, and the one card that registers a key stays PC-only.
    for said in ("Where do I turn on signed approvals for my phone?",
                 "how do I enable signed approvals", "where is signed approvals",
                 "where is the signed approvals setting", "what are signed approvals",
                 "how do I set up signed approvals on my phone"):
        got = Q.match(said)
        check(f"{said!r} is the signed approvals how-to",
              got is not None and got.name == "pair_phone"
              and (got.f or {}).get("thing") == "signed_approvals", got)
    r = Q.answer("Where do I turn on signed approvals for my phone?",
                 sched=S.get(), now=time.time())
    sreply = r.reply if r is not None else ""
    for want in ("on the phone, not on this PC", "Security, devices and backups",
                 "Turn on signed approvals", "Windows Hello", "fingerprint or PIN",
                 "Devices card"):
        check(f"... the signed approvals answer says {want!r}", want in sreply, sreply)
    check("... it says Atlas, never Jarvis, where a person reads it",
          "Jarvis" not in sreply, sreply)
    check("... it jumps to the Devices card and changes nothing",
          r is not None and r.open_settings == "devices" and not r.made, r)
    for said in ("turn on signed approvals", "turn off signed approvals",
                 "signed approvals", "where do I turn on the signed approvals report"):
        got = Q.match(said)
        check(f"{said!r} is NOT the signed approvals how-to (an action or another thing)",
              got is None or (got.f or {}).get("thing") != "signed_approvals", got)


def t_the_device_list_is_read_only_and_real():
    """2026-11-14: "what devices are connected?" is answered from the paired
    device store - name, kind, reachable now and own approval key - and adds,
    removes, renames and retires nothing (the owner's one kept limit)."""
    for said in ("what devices are connected", "which devices are paired",
                 "list my devices", "what devices can reach you",
                 "how many devices do I have", "show me the devices"):
        got = Q.match(said)
        check(f"{said!r} is the read-only device list",
              got is not None and got.name == "devices_list"
              and not (got.f or {}).get("topic"), got)
    check("the device list is a read-only intent (no card, no 'cancel that' loss)",
          "devices_list" in Q.READ_ONLY_INTENTS)
    got = Q.match("is my phone connected?")
    check("the phone's own state question is the same answer, phone-shaped",
          got is not None and got.name == "devices_list"
          and (got.f or {}).get("topic") == "phone", got)

    try:
        import jarvis_devices as D
    except Exception:                                    # pragma: no cover
        check("the devices module is importable", False, "jarvis_devices absent")
        return
    old = D.paired_status
    try:
        D.paired_status = lambda: {"devices": [
            {"id": "d1", "name": "Pixel 9", "kind": "phone",
             "last_seen": time.time() - 30, "reach": True, "approval_key": True},
            {"id": "d2", "name": "Kitchen laptop", "kind": "laptop",
             "last_seen": time.time() - 3 * 86400, "reach": True,
             "approval_key": False},
            {"id": "d3", "name": "Study tablet", "kind": "tablet",
             "last_seen": None, "reach": True, "approval_key": "waiting"}],
            "readable": True, "why": ""}
        r = Q.answer("what devices are connected", sched=S.get(), now=time.time())
        reply = r.reply if r is not None else ""
        for want in ("Pixel 9 (phone)", "Kitchen laptop (laptop)",
                     "Study tablet (tablet)", "reachable now",
                     "has its own approval key", "no approval key of its own",
                     "waiting for your yes"):
            check(f"the list says {want!r}", want in reply, reply)
        check("a device not heard from is not called reachable now",
              "not heard from since" in reply, reply)
        check("the list says it only read the list",
              "nothing was added, removed, renamed or retired" in reply, reply)
        check("... and it raised no card, read no facts and wrote nothing",
              r is not None and r.intent == "devices_list" and not r.made
              and not r.facts and r.open_settings is None, r)

        D.paired_status = lambda: {
            "devices": [], "readable": False,
            "why": "the devices registry could not be read"}
        r = Q.answer("which devices are paired", sched=S.get(), now=time.time())
        reply = r.reply if r is not None else ""
        check("an unreadable store says so plainly, never an invented list",
              "I cannot read the device list on this PC just now" in reply, reply)
        check("... and it still changes nothing", r is not None and not r.made, r)
    finally:
        D.paired_status = old

    # The owner's limit: there is no chat or voice path that adds or removes a
    # device. Every one of these is the model's (or nothing), never the read.
    for said in ("remove my phone", "add my phone", "rename my laptop",
                 "retire the shared key", "unpair my phone", "delete my tablet"):
        got = Q.match(said)
        check(f"{said!r} is not a device add/remove path",
              got is None or got.name not in ("devices_list", "pair_phone"), got)


def main():
    orig_tz = os.environ.get("TZ")
    try:
        for name, fn in list(globals().items()):
            if name.startswith("t_") and callable(fn):
                print(f"--- {name} ---")
                try:
                    fn()
                except Exception as exc:  # pragma: no cover
                    traceback.print_exc()
                    check(f"{name} ran without crashing", False, repr(exc))
    finally:
        if orig_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = orig_tz
        if hasattr(time, "tzset"):
            time.tzset()
        S._audit = _real_audit
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
