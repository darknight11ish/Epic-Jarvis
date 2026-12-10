"""test_brief_goal_links.py - "goals and your day" in the morning briefing
(2026-12-10, owner's "All of them").

    python3 backend/test_brief_goal_links.py

Proves, with a real Goals store in a temporary folder and no model or network:
  - OFF by default: the Goals lines are exactly what they were;
  - a card (change_own_config, tier ask) is needed to turn it on, a refusal or
    a non-"ask" answer leaves it off, and off is at once;
  - on: a goal whose next step is on today's calendar or to-do list says so,
    and one that is on neither says "Nothing on today's calendar or to-do list";
  - it only reads: a broken to-do read leaves the goal lines as they were;
  - the chat sentences reach it.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-brief-goal-links-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_goals.py", "jarvis_schedule.py", "jarvis_briefing.py")

import jarvis_goals as G  # noqa: E402
import jarvis_briefing as B  # noqa: E402
import test_goals as TG  # noqa: E402

PASSED, FAILED = [], []
DAY = 86400.0


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def v(allowed=True, tier="ask", outcome=None):
    return SimpleNamespace(allowed=allowed, tier=tier, outcome=outcome)


class Clock:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        return self.t


def t_switch():
    B._goal_links_reset_for_tests()
    check("off by default", B.goal_links_on() is False)
    seen = []
    code, _ = B.request_goal_links(True, gate=lambda a, d, p: (seen.append(a) or v(False, "ask", "denied")),
                                   tier_of=lambda a: "ask", spawn=lambda f: f())
    check("a card for change_own_config is raised, a denial leaves it off",
          code == 202 and seen == ["change_own_config"] and not B.goal_links_on())
    B._goal_links_reset_for_tests()
    B.request_goal_links(True, gate=lambda a, d, p: v(True, "auto", "approved"),
                         tier_of=lambda a: "ask", spawn=lambda f: f())
    check("an answer that is not a person saying yes does not turn it on", not B.goal_links_on())
    B._goal_links_reset_for_tests()
    B.request_goal_links(True, gate=lambda a, d, p: v(True, "ask", "approved"),
                         tier_of=lambda a: "ask", spawn=lambda f: f())
    check("an approved card turns it on", B.goal_links_on())
    code, _ = B.request_goal_links(False)
    check("off is at once", code == 200 and not B.goal_links_on())
    B._write_goal_links_setting(False)
    B._goal_links_reset_for_tests()
    check("a tier that is not ask refuses",
          B.request_goal_links(True, tier_of=lambda a: "auto", spawn=lambda f: f())[0] == 503)
    check("a bad body is refused", B.request_goal_links("yes")[0] == 400)


def t_note_and_section():
    clock = Clock(5_000_000.0)
    w = TG.World(clock.t)
    w.clock = clock
    w.g.now = clock
    w.sched.now = clock
    g = w.g
    a = g.create("Get fit", [{"step": "Book swimming lesson", "by": ""}])
    g.accept(a["id"])
    b = g.create("Insulate the garage", [{"step": "Get quotes", "by": ""}])
    g.accept(b["id"])
    real = G.get
    G.get = lambda: g
    try:
        cal = ["09:00 Standup", "15:00 Swimming lesson at the pool"]
        todo = ["buy milk"]
        B._write_goal_links_setting(False)
        off = B._goals_section(clock(), cal, todo)
        check("off: no link notes", all("calendar" not in i for i in off["items"]), str(off["items"]))
        B._write_goal_links_setting(True)
        on = B._goals_section(clock(), cal, todo)
        text = " ".join(on["items"])
        check("the swimming step is found on today's calendar",
              "On today's calendar: 15:00 Swimming lesson" in text, text)
        check("the garage step is on neither",
              "Nothing on today's calendar or to-do list for this yet." in text, text)
        td = B._goals_section(clock(), [], ["Get quotes for garage"])
        check("a to-do line is found too", "On your to-do list: Get quotes for garage." in " ".join(td["items"]),
              str(td["items"]))
        nolink = B._goals_section(clock(), None, None)
        check("calendar or to-do unread: lines left as they were",
              all("calendar" not in i for i in nolink["items"]), str(nolink["items"]))
    finally:
        G.get = real
        B._write_goal_links_setting(False)


def t_phrases():
    B._goal_links_reset_for_tests()
    check("on phrase parses", B.parse_changes_phrase("turn on goals and my day in my briefing") == ("goals_on", {}))
    check("off phrase parses", B.parse_changes_phrase("turn off goals and my day in my briefing") == ("goals_off", {}))
    check("status phrase parses", B.parse_changes_phrase("is goals and my day on in my briefing") == ("goals_status", {}))
    check("status when off says so", "off" in B.run_changes_phrase("goals_status", {}))
    check("the old phrases still parse", B.parse_changes_phrase("turn on what changed in my briefing") == ("on", {}))


def main() -> int:
    try:
        for name, fn in list(globals().items()):
            if name.startswith("t_") and callable(fn):
                print(f"--- {name} ---")
                try:
                    fn()
                except Exception as exc:
                    import traceback
                    traceback.print_exc()
                    check(f"{name} ran without crashing", False, repr(exc))
    finally:
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
