"""test_goals_when.py - a goal's real due day and its time frame (goals plan
step 1, the owner's choice of 2026-12-12).

    python3 backend/test_goals_when.py

Proves, with a real SQLite file in a temporary folder and a hand-held clock:
a goal can carry a due day (YYYY-MM-DD) and a time frame; a bad day is
refused in plain words; the words ("Due in 6 days", "Was due 2 days ago") are
worked out by code; set_when changes only what it is given and clears with "";
a finished goal keeps its dates; an old database without the new columns still
opens; and the route answers the same shapes. No card, no scheduler.
"""
from __future__ import annotations

import datetime as _dt
import os
import shutil
import sqlite3
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_goals.py")

import jarvis_goals as G  # noqa: E402

PASSED, FAILED = [], []
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-goals-when-"))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def raises(fn, kind=ValueError):
    try:
        fn()
    except kind as exc:
        return str(exc)
    except Exception:
        return None
    return None


NOON = _dt.datetime(2026, 12, 12, 12, 0).timestamp()


def main() -> int:
    try:
        g = G.Goals(_TMP / "g.db", clock=lambda: NOON)
        a = g.create("Run a 5k", start=True, due="2026-12-18", horizon="weekly")
        check("a goal keeps its due day and time frame", a["due"] == "2026-12-18" and a["horizon"] == "weekly", str(a))
        check("the words are worked out by code", a["due_words"] == "Due in 6 days" and a["due_in_days"] == 6, a["due_words"])
        none = g.create("No date", start=True)
        check("no date means empty fields", none["due"] == "" and none["due_in_days"] is None and none["due_words"] == "")
        for d, words in (("2026-12-12", "Due today"), ("2026-12-13", "Due tomorrow"),
                         ("2026-12-11", "Was due yesterday"), ("2026-12-10", "Was due 2 days ago")):
            check(f"words for {d}", g.set_when(a["id"], d)["due_words"] == words)
        check("a day not on the calendar is refused", "calendar" in (raises(lambda: g.set_when(a["id"], "2026-02-31")) or ""))
        check("a badly written day is refused", raises(lambda: g.set_when(a["id"], "next week")) is not None)
        check("an unknown time frame is refused", raises(lambda: g.set_when(a["id"], None, "fortnightly")) is not None)
        check("the refused edits changed nothing", g.get(a["id"])["due"] == "2026-12-10")
        h = g.set_when(a["id"], None, "yearly")
        check("only the field given changes", h["horizon"] == "yearly" and h["due"] == "2026-12-10")
        c = g.set_when(a["id"], "", "")
        check("empty strings clear both", c["due"] == "" and c["horizon"] == "")
        check("a create with a bad day makes no goal",
              raises(lambda: g.create("x", start=True, due="soon")) is not None and len(g.list()) == 2)
        g.set_when(a["id"], "2027-01-01", "monthly")
        g.mark_done(a["id"])
        check("a finished goal keeps its dates", raises(lambda: g.set_when(a["id"], "2027-02-02")) is not None
              and g.get(a["id"])["due"] == "2027-01-01")
        check("an unknown goal is a KeyError", raises(lambda: g.set_when("gnope", "2027-01-01"), KeyError) is not None)

        # an old database made before the columns existed still opens and reads
        old = _TMP / "old.db"
        c2 = sqlite3.connect(old)
        c2.executescript("CREATE TABLE goals (id TEXT PRIMARY KEY, text TEXT NOT NULL, plan TEXT NOT NULL,"
                         " status TEXT NOT NULL, created REAL NOT NULL, changed REAL NOT NULL, checkin_job TEXT);"
                         "INSERT INTO goals VALUES ('g0123456789','Old goal','[{\"step\":\"x\"}]','active',1,1,NULL);")
        c2.commit(); c2.close()
        og = G.Goals(old, clock=lambda: NOON)
        v = og.get("g0123456789")
        check("an old database gets the new columns and reads empty", v and v["due"] == "" and v["horizon"] == "")

        # the routes
        os.environ["JARVIS_GOALS_DB"] = str(_TMP / "r.db")
        G._reset_for_tests()
        code, body = G.handle_post(G.PATH, {"text": "Save money", "start": True, "due": "2027-06-30", "horizon": "yearly"})
        gid = body["goal"]["id"]
        check("POST /api/goals takes due and horizon", code == 200 and body["goal"]["due"] == "2027-06-30")
        code, body = G.handle_post(f"{G.PATH}/{gid}/when", {"due": "2027-07-01"})
        check("POST .../when sets the day", code == 200 and body["goal"]["due"] == "2027-07-01" and body["goal"]["horizon"] == "yearly")
        code, body = G.handle_post(f"{G.PATH}/{gid}/when", {"due": "x"})
        check("POST .../when refuses a bad day in plain words", code == 400 and "2027-03-31" in body["error"])
        code, body = G.handle_post(f"{G.PATH}/gnope/when", {"due": "2027-07-01"})
        check("POST .../when on an unknown goal is a 404", code == 404)
        code, body = G.handle_get(G.PATH)
        check("GET /api/goals lists the time frames", body["horizons"] == list(G.HORIZONS))
    except Exception:
        traceback.print_exc()
        FAILED.append("crashed")
    finally:
        os.environ.pop("JARVIS_GOALS_DB", None)
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
