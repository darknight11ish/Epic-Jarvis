"""test_gap_watch.py - the checks between briefings (2026-12-13).

    python3 -B backend/test_gap_watch.py

The morning briefing is the one time Atlas looked for gaps, so a dated to-do
that slipped during the day waited until tomorrow. The heartbeat's `gap-watch`
tick (backend/rebuilt/jarvis_initiative.py) looks a few times a day for that
one gap and puts ONE quiet line in the daily list.

What this proves, with the real arbiter on a temporary database, a hand-made
to-do list and a fixed clock (no thread, no model, no network):
  1. which to-dos count as late: a timed one that went off 2 hours ago or more
     and is still open; a dated one whose day has passed, or is today after
     17:00. A to-do that went off less than 2 hours ago, one due later today,
     an undated one, a finished one and an empty one never count;
  2. a late to-do reaches the daily list (the digest), queued, and spends
     nothing from today's interruption budget - no sound, no pop-up;
  3. each one is said once: the next beat does not hand it over again;
  4. at most GAP_MAX_PER_DAY lines a day, however many are late;
  5. a line whose to-do was ticked off is taken back before anyone reads it;
  6. with `[initiative] gap_watch = false` nothing is read or handed over;
  7. the tick returns None, so the owner's to-do words are never published as
     a heartbeat finding.
"""
from __future__ import annotations

import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_initiative.py")
require_shipped("jarvis_arbiter.py")

import jarvis_arbiter as AB  # noqa: E402
import jarvis_initiative as IN  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def at(hour, minute=0, day_offset=0):
    """A local time on a fixed day, so the test does not depend on today."""
    base = time.mktime((2026, 12, 9 + day_offset, hour, minute, 0, 0, 0, -1))
    return float(base)


class Sched:
    def __init__(self, todos):
        self.rows = list(todos)

    def todos(self):
        return list(self.rows)


_TMP = tempfile.TemporaryDirectory()


def fresh_arbiter(name):
    d = Path(_TMP.name) / name
    d.mkdir(parents=True, exist_ok=True)
    AB.DB_PATH = d / "arbiter.db"
    AB._CFG_DIR = d
    AB._inited = False
    AB._last_published.clear()
    # The arbiter deletes finished rows older than keep_delivered_days by the
    # REAL clock. These rows are stamped on the fixed day in `at()`, so without
    # this the suite starts failing 14 days after that day.
    AB._cfg = lambda key, default=None: 36500 if key == "keep_delivered_days" else default


def rows():
    AB._init()
    with closing(AB._connect()) as c:
        return [dict(r) for r in c.execute(
            "SELECT ref, channel, state, title FROM intents WHERE source=? ORDER BY created, rowid",
            (IN.GAP_TICK,)).fetchall()]


def switch(value):
    IN._cfg = (lambda key, default=None, _v=value: _v if key == "gap_watch" else default)


_REAL_CFG = IN._cfg


def t_which_todos_are_late():
    now = at(18, 30)
    todos = [
        {"id": "a", "text": "call the bank", "state": "active", "due": None, "fired_at": now - 3 * 3600},
        {"id": "b", "text": "water plants", "state": "active", "due": None, "fired_at": now - 1800},
        {"id": "c", "text": "pay rent", "state": "active", "due": None, "due_date": "2026-12-08"},
        {"id": "d", "text": "post the parcel", "state": "active", "due": None, "due_date": "2026-12-09"},
        {"id": "e", "text": "book dentist", "state": "active", "due": None, "due_date": "2026-12-10"},
        {"id": "f", "text": "someday", "state": "active", "due": None},
        {"id": "g", "text": "already done", "state": "done", "due": None, "due_date": "2026-12-01"},
        {"id": "h", "text": "   ", "state": "active", "due": None, "due_date": "2026-12-01"},
    ]
    late = IN.late_todos(todos, now)
    refs = [ref for ref, _, _ in late]
    check("a timed to-do that went off 3 hours ago and is still open is late",
          any(r.startswith("todo-time:a:") for r in refs), str(refs))
    check("one that went off half an hour ago is not late yet",
          not any(":b:" in r for r in refs), str(refs))
    check("a to-do dated yesterday is late", "todo-date:c:2026-12-08" in refs, str(refs))
    check("a to-do dated today is late after 17:00", "todo-date:d:2026-12-09" in refs, str(refs))
    check("a to-do dated tomorrow is not late", not any(":e:" in r for r in refs), str(refs))
    check("an undated to-do is never a gap here (the briefing has its own line)",
          not any(":f:" in r for r in refs), str(refs))
    check("a finished to-do and an empty one are never listed",
          not any(":g:" in r or ":h:" in r for r in refs), str(refs))
    early = IN.late_todos([todos[3]], at(12, 0))
    check("the same to-do dated today is not late at noon", early == [], str(early))
    words = dict((ref, (title, body)) for ref, title, body in late)
    check("the line quotes the owner's own to-do and says when it was due",
          words["todo-date:c:2026-12-08"][0] == '"pay rent" is still open'
          and "Tue 08 Dec" in words["todo-date:c:2026-12-08"][1], str(words))


def t_one_quiet_line_said_once():
    fresh_arbiter("once")
    switch(True)
    now = at(18, 30)
    sched = Sched([{"id": "c", "text": "pay rent", "state": "active", "due": None,
                    "due_date": "2026-12-08"}])
    before = AB.budget(now)["spent"]
    got = IN.gap_watch(now=now, sched=sched)
    check("the tick returns None (the to-do words are never a published finding)", got is None)
    r = rows()
    check("one line reaches the daily list, queued", len(r) == 1 and r[0]["channel"] == AB.DIGEST
          and r[0]["state"] == "queued", str(r))
    check("... and it spends nothing from today's interruptions",
          AB.budget(now)["spent"] == before, str(AB.budget(now)))
    IN.gap_watch(now=now + 1800, sched=sched)
    check("the next beat does not hand the same gap over again", len(rows()) == 1, str(rows()))


def t_at_most_three_a_day():
    fresh_arbiter("cap")
    switch(True)
    now = at(18, 30)
    sched = Sched([{"id": f"t{i}", "text": f"thing {i}", "state": "active", "due": None,
                    "due_date": "2026-12-08"} for i in range(5)])
    IN.gap_watch(now=now, sched=sched)
    IN.gap_watch(now=now + 1800, sched=sched)
    n = len(rows())
    check(f"five late to-dos, two beats: at most {IN.GAP_MAX_PER_DAY} lines today",
          n == IN.GAP_MAX_PER_DAY, str(rows()))


def t_ticked_off_is_taken_back():
    fresh_arbiter("withdraw")
    switch(True)
    now = at(18, 30)
    rent = {"id": "c", "text": "pay rent", "state": "active", "due": None, "due_date": "2026-12-08"}
    sched = Sched([rent])
    IN.gap_watch(now=now, sched=sched)
    sched.rows = []
    IN.gap_watch(now=now + 1800, sched=sched)
    r = rows()
    check("a line whose to-do was ticked off is taken back before it is read",
          len(r) == 1 and r[0]["state"] == "expired", str(r))
    sched.rows = [rent]
    IN.gap_watch(now=now + 3600, sched=sched)
    check("... and it is not said a second time if the to-do comes back",
          len(rows()) == 1, str(rows()))


def t_switch_off():
    fresh_arbiter("off")
    switch(False)
    calls = []

    class Spy(Sched):
        def todos(self):
            calls.append(1)
            return super().todos()

    IN.gap_watch(now=at(18, 30), sched=Spy([{"id": "c", "text": "pay rent", "state": "active",
                                              "due": None, "due_date": "2026-12-08"}]))
    check("with gap_watch = false nothing is handed over", rows() == [], str(rows()))
    check("... and the to-do list is not even read", calls == [], str(calls))
    switch(True)
    check("the switch is on unless it is explicitly false", IN.gap_watch_on() is True)


def main():
    old = (AB.DB_PATH, AB._CFG_DIR)
    try:
        for t in (t_which_todos_are_late, t_one_quiet_line_said_once, t_at_most_three_a_day,
                  t_ticked_off_is_taken_back, t_switch_off):
            print(f"--- {t.__name__} ---")
            t()
    finally:
        IN._cfg = _REAL_CFG
        AB.DB_PATH, AB._CFG_DIR = old
        AB._inited = False
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
        sys.exit(1)


if __name__ == "__main__":
    main()
