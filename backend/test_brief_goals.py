"""test_brief_goals.py - the morning briefing carries the owner's active goals
(2026-12-08, owner's "All of them", item 4).

    python3 backend/test_brief_goals.py

What it proves, with a real Goals store in a temporary folder and a hand-moved
clock (no model, no network, no card):
  - an active goal shows on a briefing line with its own next open step;
  - a goal untouched for 14 days says so, in plain words, and sorts first;
  - a goal that moved lately does not say so, and a draft, paused or stopped
    goal is left out;
  - no active goals means no Goals section at all;
  - the briefing's own section reads goals.db only and never raises: a broken
    goals module leaves the section out rather than failing the briefing.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_goals.py", "jarvis_schedule.py", "jarvis_briefing.py")

import jarvis_goals as G  # noqa: E402
import jarvis_briefing as B  # noqa: E402
import test_goals as TG  # noqa: E402  (its World: a real scheduler plus a real Goals store)

PASSED, FAILED = [], []
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-brief-goals-"))
DAY = 86400.0


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Clock:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        return self.t


def store(clock):
    w = TG.World(clock.t)
    w.clock = clock
    w.g.now = clock
    w.sched.now = clock
    return w.g


def t_next_step_and_stall():
    clock = Clock(1_000_000.0)
    g = store(clock)
    a = g.create("Insulate the garage", [{"step": "Get quotes", "by": "Friday"},
                                         {"step": "Book installer", "by": ""}], start=False)
    g.accept(a["id"])
    clock.t += 20 * DAY
    b = g.create("Learn to swim", [{"step": "Book lesson", "by": ""}])
    g.accept(b["id"])
    rows = g.brief_lines(clock())
    check("both active goals are listed", len(rows) == 2, str(rows))
    check("the one with no movement for 20 days is first and says so",
          rows[0]["id"] == a["id"] and rows[0]["stalled_days"] == 20
          and "No movement for 20 days" in rows[0]["line"], str(rows[0]))
    check("the line names the owner's own next step and its date",
          'next step "Get quotes" (Friday)' in rows[0]["line"], rows[0]["line"])
    check("a goal that moved today does not say it stalled",
          rows[1]["stalled_days"] == 0 and "No movement" not in rows[1]["line"], str(rows[1]))
    g.mark_step(a["id"], 0, True)
    r2 = [r for r in g.brief_lines(clock()) if r["id"] == a["id"]][0]
    check("ticking a step moves the line on and clears the stall",
          'next step "Book installer"' in r2["line"] and r2["stalled_days"] == 0, r2["line"])


def t_only_active_goals():
    clock = Clock(2_000_000.0)
    g = store(clock)
    d = g.create("Just a draft", [{"step": "x", "by": ""}])
    p = g.create("Paused one", [{"step": "x", "by": ""}])
    g.accept(p["id"])
    g.pause(p["id"])
    check("a draft and a paused goal are left out", g.brief_lines(clock()) == [],
          str(g.brief_lines(clock())))
    check("limit is honoured", len(g.brief_lines(clock(), 1)) <= 1)
    del d


def t_section():
    clock = Clock(3_000_000.0)
    g = store(clock)
    real_get = G.get
    try:
        G.get = lambda: g
        check("no active goals: no section", B._goals_section(clock()) is None)
        a = g.create("Save for a laptop", [{"step": "Open a pot", "by": ""}])
        g.accept(a["id"])
        s = B._goals_section(clock() + 30 * DAY)
        check("one active goal: a Goals section with its line",
              s is not None and s["key"] == "goals" and s["title"] == "Goals"
              and len(s["items"]) == 1 and "Open a pot" in s["items"][0], str(s))
        check("the summary counts the stalled ones",
              "1 with no movement lately" in s["summary"], s["summary"])
        for i in range(4):
            x = g.create(f"Goal {i}", [{"step": "s", "by": ""}])
            g.accept(x["id"])
        s2 = B._goals_section(clock())
        check("more than three goals: three lines and a pointer to the Goals screen",
              len(s2["items"]) == 4 and s2["items"][-1].startswith("... and more"), str(s2["items"]))

        def boom():
            raise RuntimeError("goals.db gone")
        G.get = boom
        check("a broken goals read leaves the section out, never raises",
              B._goals_section(clock()) is None)
    finally:
        G.get = real_get


def main() -> int:
    try:
        for name, fn in list(globals().items()):
            if name.startswith("t_") and callable(fn):
                print(f"--- {name} ---")
                try:
                    fn()
                except Exception as exc:  # pragma: no cover
                    import traceback
                    traceback.print_exc()
                    check(f"{name} ran without crashing", False, repr(exc))
    finally:
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
