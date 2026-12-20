"""test_trackers.py - the owner's own trackers by chat (2026-12-15;
backend/jarvis_trackers.py, reached through jarvis_schedule's
tracker_phrase_parse/tracker_phrase_run seam and jarvis_quick's
`tracker_phrase` intent).

    python3 backend/test_trackers.py

Proves, on a real schedule.db in a temporary folder:
  - "keep track of how much I spend on gas" starts a money tracker, "log 40
    dollars of gas" and "I spent $35.50 on gas because road trip" add entries
    (the second with its note), and "how much did I spend on gas this month"
    answers with the plain total;
  - "I slept 7 hours" starts and fills a sleep tracker in hours, minutes are
    turned into hours, and an entry in a unit that does not convert is refused;
  - "show my gas tracker" lists entries newest first with their notes, "what
    trackers do I have" lists them, "remove the last gas entry" removes ONE,
    "rename my gas tracker to car fuel" renames, and a tracker with entries is
    never deleted by chat;
  - a read or an "I spent" about a tracker that does not exist is left to the
    rest of the turn ("how much did I spend on food last month" is the bank
    export's), unless the sentence says "tracker", which is answered plainly;
    the mood log, lists, packages and plain chat are not taken over;
  - the tables live in schedule.db (so they are backed up and locked with the
    lists), every answer is private, the audit log gets no name, number or
    note, and no learner or model tool names the module;
  - the apps' routes (GET/POST /api/trackers): the view carries each
    tracker's newest entries and this month's plain total, an app can start,
    log, remove ONE chosen entry, rename, and delete a whole tracker with its
    entries (chat never can), a bad body is refused with a sentence, and
    install() wraps the handler once.
"""
from __future__ import annotations

import ast
import os
import sqlite3
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_trackers.py", "jarvis_quick.py", "jarvis_schedule.py")

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-trackers-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP)

import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402
import jarvis_trackers as T  # noqa: E402

NOW = 1_790_000_000.0
AUDIT = []
T._audit = lambda event, detail: AUDIT.append((event, repr(detail)))
S._audit = lambda event, detail: None

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def fresh():
    folder = Path(tempfile.mkdtemp(dir=_TMP))
    return S.Scheduler(folder / "schedule.db", clock=lambda: NOW, gate=lambda *a: None,
                       tier_of=lambda a: "ask", spawn=lambda fn: fn(),
                       publish=lambda k, d: None)


def say(sched, text):
    return Q.answer(text, sched=sched, now=NOW, conversation="c1")


def reply(sched, text):
    r = say(sched, text)
    return r.reply if r is not None else None


def t_money_tracker():
    s = fresh()
    r = say(s, "keep track of how much I spend on gas")
    check("'keep track of how much I spend on gas' starts a tracker",
          r is not None and r.intent == "tracker_phrase" and "Started your gas tracker" in r.reply,
          r and r.reply)
    check("it is a money tracker", T.all_trackers(s._db)[0]["unit"] == "$", T.all_trackers(s._db))
    check("'log 40 dollars of gas' logs $40",
          reply(s, "log 40 dollars of gas") == "Logged $40 on your gas tracker.",
          reply(s, "show my gas tracker"))
    r = say(s, "I spent $35.50 on gas because road trip")
    check("'I spent ... because ...' logs with a note",
          r is not None and "$35.50" in r.reply and "with your note" in r.reply, r and r.reply)
    total = reply(s, "how much did I spend on gas this month?")
    check("the month's total is the plain sum",
          total == "You logged $75.50 on your gas tracker this month, over 2 entries.", total)
    shown = reply(s, "show my gas tracker")
    check("show lists entries newest first, with the note",
          shown and shown.index("$35.50 - road trip") < shown.index("$40"), shown)


def t_sleep_tracker():
    s = fresh()
    check("'I slept 7 hours' starts a sleep tracker",
          "7 hours" in (reply(s, "I slept 7 hours") or "")
          and T.all_trackers(s._db)[0]["key"] == "sleep")
    check("minutes are kept as hours",
          "0.5 hours" in (reply(s, "log 30 minutes of sleep") or ""))
    refused = reply(s, "log 2 miles of sleep")
    check("a unit that does not convert is refused", refused and "counts hours" in refused,
          refused)
    check("the refused entry was not saved", len(T.entries(s._db, "sleep")) == 2)
    total = reply(s, "how much did I sleep this week")
    check("'how much did I sleep this week' totals the hours",
          total and "7.5 hours" in total, total)


def t_list_undo_rename_delete():
    s = fresh()
    say(s, "log 40 dollars of gas")
    say(s, "log 20 dollars of gas")
    say(s, "log 3 cups of coffee")
    listed = reply(s, "what trackers do I have")
    check("the trackers are listed with their counts",
          listed == "Your trackers: coffee (1 entry), gas (2 entries).", listed)
    undone = reply(s, "remove the last gas entry")
    check("'remove the last gas entry' removes the newest one only",
          undone and "$20" in undone and len(T.entries(s._db, "gas")) == 1, undone)
    renamed = reply(s, "rename my gas tracker to car fuel")
    check("a tracker can be renamed, entries and all",
          renamed and "car fuel" in renamed and len(T.entries(s._db, "car fuel")) == 1, renamed)
    kept = reply(s, "delete my coffee tracker")
    check("a tracker with entries is not deleted by chat",
          kept and "left it" in kept and len(T.entries(s._db, "coffee")) == 1, kept)
    say(s, "keep track of my reading")
    gone = reply(s, "delete my reading tracker")
    check("an empty tracker can be deleted",
          gone and "Deleted" in gone and "reading" not in {t["key"] for t in T.all_trackers(s._db)},
          gone)


def t_other_sentences_are_left_alone():
    s = fresh()
    for text in ("how much did I spend on food last month", "I spent 40 dollars on lunch",
                 "what's in my mood log", "log my mood as 4", "keep track of my packages",
                 "log 3 of the reports", "put the kettle on"):
        r = say(s, text)
        check(f"{text!r} is not a tracker answer",
              r is None or r.intent != "tracker_phrase", r and (r.intent, r.reply))
    none = reply(s, "show my gas tracker")
    check("naming a tracker that does not exist says so plainly",
          none == "You have no gas tracker.", none)
    r = say(s, "add 2 apples to my shopping list")
    check("a list add is still a list add", r is not None and r.intent == "todo_add",
          r and r.intent)
    check("nothing was tracked by them", T.all_trackers(s._db) == [], T.all_trackers(s._db))


def t_store_privacy_and_no_learning():
    AUDIT.clear()
    s = fresh()
    r = say(s, "log 40 dollars of gas because secret trip")
    check("a tracker answer is private", r is not None and r.private is True)
    con = sqlite3.connect(str(s.path))
    tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    con.close()
    check("the entries live in schedule.db beside the lists",
          {"trackers", "tracker_entries", "jobs"} <= tables, tables)
    check("no other database file was made",
          sorted(p.name for p in s.path.parent.glob("*.db")) == ["schedule.db"],
          list(s.path.parent.iterdir()))
    text = " ".join(d for _, d in AUDIT)
    check("something was audited", bool(AUDIT))
    check("the audit log has no name, number or note",
          "gas" not in text and "40" not in text and "secret" not in text, text)

    def imports(path):
        tree = ast.parse((HERE / path).read_text(encoding="utf-8"))
        out = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                out |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                out.add(node.module)
        return out

    learners = ("jarvis_intake", "jarvis_auto_learn", "jarvis_memory", "jarvis_extract",
                "jarvis_recall", "jarvis_entities")
    check("the tracker module imports no learner",
          not (imports("jarvis_trackers.py") & set(learners)), imports("jarvis_trackers.py"))
    check("the chat module reaches trackers only through the scheduler seam",
          "jarvis_trackers" not in imports("jarvis_quick.py"))
    check("no model tool names the tracker module",
          "jarvis_trackers" not in (HERE / "jarvis_agent.py").read_text(encoding="utf-8"))


def t_app_routes():
    s = fresh()
    db = s._db
    code, out = T.act(db, {"do": "create", "name": "Gas", "unit": "dollars"}, now=NOW)
    check("an app starts a tracker", code == 200 and out["said"] == "Started your gas tracker.", out)
    code, out = T.act(db, {"do": "log", "name": "gas", "value": 40, "note": " road  trip "},
                      now=NOW)
    check("an app logs an entry with a note", code == 200 and "Logged $40" in out["said"], out)
    T.act(db, {"do": "log", "name": "gas", "value": 10.5}, now=NOW)
    gas = out = T.view(db, now=NOW)["trackers"][0]
    check("the view carries the month's plain total and the newest entries",
          gas["month_total"] == 50.5 and gas["month_count"] == 2 and gas["month_said"] == "$50.50"
          and gas["recent"][1]["note"] == "road trip"
          and [r["said"] for r in gas["recent"]] == ["$10.50", "$40"], gas)
    code, out = T.act(db, {"do": "log", "name": "gas", "value": "40"}, now=NOW)
    check("a number sent as words is refused", code == 400 and out["ok"] is False, out)
    code, out = T.act(db, {"do": "log", "name": "gas", "value": True}, now=NOW)
    check("true is not a number", code == 400, out)
    first = gas["recent"][1]["id"]
    code, out = T.act(db, {"do": "remove", "id": first}, now=NOW)
    left = out["trackers"][0]["recent"]
    check("an app removes ONE chosen entry", code == 200 and [r["value"] for r in left] == [10.5],
          out)
    code, out = T.act(db, {"do": "remove", "id": first}, now=NOW)
    check("a removed entry is gone, said plainly", code == 404, out)
    code, out = T.act(db, {"do": "rename", "name": "gas", "to": "car fuel"}, now=NOW)
    check("an app renames a tracker", code == 200 and out["trackers"][0]["key"] == "car fuel", out)
    code, out = T.act(db, {"do": "delete", "name": "car fuel"}, now=NOW)
    check("an app deletes a tracker WITH its entries",
          code == 200 and out["trackers"] == [] and "and its 1 entry" in out["said"], out)
    with sqlite3.connect(str(s.path)) as c:
        n = c.execute("SELECT COUNT(*) FROM tracker_entries").fetchone()[0]
    check("its entries went with it", n == 0, n)
    code, out = T.act(db, {"do": "delete", "name": "car fuel"}, now=NOW)
    check("deleting a tracker that is not there says so", code == 404, out)
    for bad in ([], {"do": "wipe_all"}, {"do": "create", "name": ""},
                {"do": "create", "name": "one two three four"}):
        code, out = T.act(db, bad, now=NOW)
        check(f"a bad body is refused with a sentence: {bad!r}",
              code == 400 and out["ok"] is False and out["error"], out)

    class Handler:
        def do_GET(self):
            return "core get"

        def do_POST(self):
            return "core post"

    line = T.install(Handler, origin_ok=lambda h: True, token_ok=lambda h: True,
                     read_body=lambda h: b"{}")
    again = T.install(Handler, origin_ok=lambda h: True, token_ok=lambda h: True,
                      read_body=lambda h: b"{}")
    h = Handler()
    h.path = "/api/schedule"
    check("install wraps the handler once and passes other routes on",
          "/api/trackers" in line and "already on" in again and h.do_GET() == "core get"
          and h.do_POST() == "core post", (line, again))
    h.path = "/api/trackers"
    sent = []
    h._send = lambda code, out: sent.append((code, out))
    old = T._db
    T._db = lambda: db
    try:
        h.do_GET()
    finally:
        T._db = old
    check("GET /api/trackers answers through the handler",
          sent and sent[0][0] == 200 and sent[0][1]["ok"] is True, sent)
    check("the audit log of the app routes has no name, number or note",
          not any(w in d for _e, d in AUDIT for w in ("gas", "fuel", "road", "40", "10.5")),
          AUDIT)


def main():
    for fn in (t_money_tracker, t_sleep_tracker, t_list_undo_rename_delete,
               t_other_sentences_are_left_alone, t_store_privacy_and_no_learning,
               t_app_routes):
        print("\n-- " + fn.__name__ + " " + "-" * 40)
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            check(fn.__name__ + " ran", False, traceback.format_exc()[-900:])
    print("\n" + "=" * 74)
    print(f"PASS {len(PASSED)}  FAIL {len(FAILED)}  SKIP 0")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
