"""test_clear_answered_cards.py - the daily clean-up of answered approval cards.

Proves, on a temporary approvals.db and a temporary Loose ends file:
* a card answered or timed out longer ago than "Delete after" goes, and one
  inside that time stays, in both Loose ends and the Activity list;
* a waiting card never goes, however old; nor does one in a state not known;
* nothing at all goes before the owner's one yes, or while Loose ends is off;
* a PC clock that jumps far ahead does not make a newer card go;
* cards that cannot be counted still bring the question, never a silent save;
* a card kept in Loose ends stays; "Keep until I clear them" deletes nothing;
* an unreadable settings file, or an older gate, deletes nothing;
* reading the lists never deletes; the pump does it once a day;
* a busy file is given up on within about two seconds, and a card can be
  raised between the small writes;
* a shorter "Delete after" says how many cards go and waits for a yes;
* the repair tool carries the gate's new function exactly.

Run: python -B backend/test_clear_answered_cards.py
"""

from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
TMP = Path(tempfile.mkdtemp(prefix="clear-answered-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_LOG_DIR"] = str(TMP / "logs")
os.environ["JARVIS_APPROVALS_DB"] = str(TMP / "approvals.db")
os.environ["JARVIS_LOOSE_ENDS_FILE"] = str(TMP / "loose_ends.json")
sys.path[:0] = [str(HERE), str(HERE / "rebuilt"), str(REPO / "jarvis-backend")]

import jarvis_events as EV  # noqa: E402
import jarvis_gate as G  # noqa: E402
import jarvis_loose_ends as L  # noqa: E402

PASSED: list = []
FAILED: list = []
DAY = 86400.0
SET = TMP / "loose_ends.json"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def settings(**kw):
    """Loose ends' file, with the owner's yes to deleting cards unless told otherwise."""
    at = int(time.time())
    SET.write_text(json.dumps({"cards": True, "cards_at": at, "cards_seen": at, **kw}),
                   encoding="utf-8")


def card(cid, state, days, decided=True):
    at = time.time() - days * DAY
    with sqlite3.connect(G.DB_PATH) as c:
        c.execute("INSERT OR REPLACE INTO approvals (id,action,tier,state,created,decided)"
                  " VALUES (?,?,?,?,?,?)", (cid, "send_email", "ask", state, at - 60,
                                            at if decided else None))
    c.close()


def left():
    c = sqlite3.connect(G.DB_PATH)
    got = {r[0] for r in c.execute("SELECT id FROM approvals")}
    c.close()
    return got


def fresh():
    G._init()
    c = sqlite3.connect(G.DB_PATH)
    c.execute("DELETE FROM approvals")
    c.commit()
    c.close()
    SET.unlink(missing_ok=True)


def t_nothing_before_the_yes():
    fresh()
    card("a", "approved", 200)
    card("b", "expired", 100)
    check("before the owner's yes, nothing goes", L.clear_old_cards() == 0 and len(left()) == 2, left())
    settings(cards=False)
    check("...nor with the switch off", L.clear_old_cards() == 0 and len(left()) == 2, left())
    SET.write_text(json.dumps({"delete_days": 90}), encoding="utf-8")
    check("...nor with a settings file from before this", L.clear_old_cards() == 0 and len(left()) == 2)
    check("the apps are told it is off", L.status().get("cards") is False)
    code, out = L.set_settings({"cards": True})
    check("turning it on asks first, with how many and this PC's date",
          code == 409 and out.get("needs_confirm") is True and "(2 now)" in out["message"]
          and time.strftime("%Y") in out["message"], out)
    check("...and saves nothing", L.status().get("cards") is False and L.clear_old_cards() == 0)
    code, out = L.set_settings({"cards": True}, confirm=True)
    check("after the yes, the daily clean-up clears them",
          code == 200 and L.status()["cards"] is True and len(left()) == 2
          and L.clear_old_cards() == 2 and not left(), out)
    code, out = L.set_settings({"cards": False})
    card("c", "approved", 200)
    check("turning it off needs no question and stops it",
          code == 200 and L.clear_old_cards() == 0 and left() == {"c"}, out)
    SET.unlink()
    L.set_settings({"delete_days": 0})
    check("with nothing set to delete, it cannot be turned on",
          L.set_settings({"cards": True}, confirm=True)[0] == 400 and L.clear_old_cards() == 0)


def t_loose_ends_off():
    fresh()
    card("a", "approved", 200)
    settings(on=False)
    check("Loose ends off: nothing goes", L.clear_old_cards() == 0 and left() == {"a"})
    code, out = L.set_settings({"delete_days": 30})
    check("...but a shorter time still says how many would go later",
          code == 409 and "(1 now)" in out["message"], out)


def t_a_clock_that_jumped():
    fresh()
    now = time.time()
    card("new", "approved", 1)
    card("old", "approved", 89.5)
    settings()
    check("a clock two years ahead deletes no newer card, run after run",
          [L.clear_old_cards(now + 730 * DAY) for _ in range(5)] == [0] * 5
          and left() == {"new", "old"}, left())
    card("made-then", "approved", -729)            # one answered under the wrong clock
    check("...nor with a card answered under that clock",
          L.clear_old_cards(now + 730 * DAY) == 0 and {"new", "made-then"} <= left(), left())
    check("the clock put right again: still nothing newer goes",
          L.clear_old_cards(now + DAY) == 0 and "new" in left(), left())
    fresh()
    card("new", "approved", 1)
    settings()
    gone_on = next((d for d in range(1, 120) if L.clear_old_cards(now + d * DAY)), None)
    check("with an ordinary clock it goes the day after its 90 days", gone_on in (89, 90), gone_on)
    settings()
    card("old", "approved", 200)
    check("a clock that fell behind deletes nothing it would not call old",
          L.clear_old_cards(now - 150 * DAY) == 0 and left() == {"old"}, left())
    check("...and put right again, the clean-up carries on",
          L.clear_old_cards() == 1 and not left(), left())


def t_cards_that_cannot_be_counted():
    fresh()
    settings()
    real = G.clear_answered

    def broken(*a, **k):
        raise sqlite3.OperationalError("database is locked")
    G.clear_answered = broken
    try:
        code, out = L.set_settings({"delete_days": 30})
        check("cards that cannot be counted: it still asks, and says so",
              code == 409 and out["needs_confirm"] and "could not count" in out["message"], out)
        check("...and nothing was saved", L.status()["delete_days"] == 90)
        settings(cards=False)
        code, out = L.set_settings({"cards": True})
        check("...the same when turning it on", code == 409 and "could not count" in out["message"], out)
    finally:
        G.clear_answered = real


def t_the_window():
    fresh()
    settings()
    for cid, state, days in (("yes-91", "approved", 91), ("no-91", "denied", 91),
                             ("lapsed-91", "expired", 91), ("yes-89", "approved", 89),
                             ("lapsed-89", "expired", 89), ("lapsed-2", "expired", 2)):
        card(cid, state, days)
    card("old-style", "approved", 200, decided=False)
    card("waiting", "pending", 400, decided=False)
    card("strange", "archived", 400)
    before_list = {i["key"] for i in L.status()["items"]}
    before_rows = {r["id"] for r in G.history(200)}
    check("reading both lists deletes nothing", len(left()) == 9, left())
    check("the clean-up takes the four past 90 days", L.clear_old_cards() == 4, left())
    check("...and leaves exactly the rest",
          left() == {"yes-89", "lapsed-89", "lapsed-2", "waiting", "strange"}, left())
    check("Loose ends shows the same cards as before",
          {i["key"] for i in L.status()["items"]} == before_list
          and "cards:lapsed-89" in before_list, before_list)
    check("the Activity list keeps every card inside 90 days",
          {"yes-89", "lapsed-89", "lapsed-2"} <= {r["id"] for r in G.history(200)} <= before_rows)
    check("a second run finds nothing", L.clear_old_cards() == 0)


def t_the_setting():
    fresh()
    card("a", "approved", 100)
    card("b", "expired", 100)
    settings(delete_days=0)
    check("'Keep until I clear them' deletes nothing", L.clear_old_cards() == 0 and len(left()) == 2)
    settings(delete_days=365)
    check("'1 year' keeps a 100-day card", L.clear_old_cards() == 0 and len(left()) == 2)
    SET.write_text("{broken", encoding="utf-8")
    try:
        L.clear_old_cards()
        raised = False
    except L.Unreadable:
        raised = True
    check("an unreadable settings file deletes nothing", raised and len(left()) == 2)
    settings(delete_days=90, items={"cards:b": {"seen": 1, "keep": True}})
    check("a card kept in Loose ends stays", L.clear_old_cards() == 1 and left() == {"b"}, left())
    real = G.clear_answered
    del G.clear_answered
    try:
        settings()
        check("an older gate: nothing happens", L.clear_old_cards() == 0 and left() == {"b"})
    finally:
        G.clear_answered = real
    for bad in (0, -5, time.time() + 9999, None, "x"):
        check(f"a senseless moment ({bad!r}) deletes nothing",
              G.clear_answered(bad) == 0 and left() == {"b"})


def t_shorter_asks_first():
    fresh()
    settings()
    card("a", "approved", 40)
    code, out = L.set_settings({"delete_days": 30})
    check("a shorter time says how many cards go, and waits",
          code == 409 and out["needs_confirm"] and "(1 now)" in out["message"] and len(left()) == 1, out)
    check("...and nothing was saved", L.status()["delete_days"] == 90)
    code, _ = L.set_settings({"delete_days": 30}, confirm=True)
    check("after the yes it is saved, and the card goes at the daily clean-up",
          code == 200 and left() == {"a"} and L.clear_old_cards() == 1 and not left())


def t_once_a_day_and_not_in_the_way():
    fresh()
    settings()
    card("a", "approved", 100)
    EV._RETENTION_SEEN.clear()
    EV._poll_log_retention(None)
    check("the pump's daily tidy clears it", EV._RETENTION_SEEN.get("cards") == 1 and not left())
    card("b", "approved", 100)
    EV._poll_log_retention(None)
    check("...and runs once a day", left() == {"b"})
    other = sqlite3.connect(G.DB_PATH, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    EV._RETENTION_SEEN.clear()
    t0 = time.monotonic()
    EV._poll_log_retention(None)
    took = time.monotonic() - t0
    other.execute("ROLLBACK")
    check("a busy file is given up on quickly, and quietly",
          took < 3 and EV._RETENTION_SEEN.get("cards") is None and left() == {"b"}, took)
    # Many rows: each write is its own small one.
    for i in range(250):
        other.execute("INSERT INTO approvals (id,action,tier,state,created,decided) VALUES"
                      " (?,?,?,?,?,?)", (f"n{i}", "x", "ask", "denied", 1000.0, 1000.0))
    other.close()
    sizes = []
    real = G._connect

    class Spy:
        def __init__(self, c):
            self.c = c

        def execute(self, sql, args=()):
            if sql.startswith("DELETE"):
                sizes.append(sql.split("state IN")[0].count("?"))
            return self.c.execute(sql, args)

        def close(self):
            self.c.close()

    G._connect = lambda: Spy(real())
    try:
        gone = G.clear_answered(time.time() - 90 * DAY)
    finally:
        G._connect = real
    check("250 old cards go in writes of at most 100", gone == 251 and sizes == [100, 100, 51],
          (gone, sizes))


def t_the_repair_carries_it():
    spec = importlib.util.spec_from_file_location("rlbg", REPO / "tools" / "repair_live_backend_gaps.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["rlbg"] = mod
    spec.loader.exec_module(mod)
    rep = mod.REPAIRS["clear-answered-cards"]
    check("the repair is one of the ones an update runs", rep in mod.TODAYS_PIECES)
    base = (REPO / "jarvis-backend" / "jarvis_gate.py").read_text(encoding="utf-8")
    pre = base.replace(rep.replace_with, rep.anchor)
    check("a gate without it has none of its probes",
          pre != base and not any(p in pre for p in rep.probes))
    live = Path(tempfile.mkdtemp(prefix="clear-live-"))
    (live / "jarvis_gate.py").write_text(pre, encoding="utf-8", newline="\n")
    check("...is reported missing", mod.check_one(live, rep) == "missing")
    check("...is repaired", mod.apply_one(live, rep, stamp="t") == "applied")
    check("...to exactly the published gate",
          (live / "jarvis_gate.py").read_text(encoding="utf-8") == base)
    check("...and a second run changes nothing", mod.apply_one(live, rep, stamp="t2") == "already")


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_"):
            fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
