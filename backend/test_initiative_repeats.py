"""test_initiative_repeats.py - the heartbeat says a lasting problem once,
not every half hour (the noticing-gaps review, 2026-12-12).

    python3 -B backend/test_initiative_repeats.py

Before: a check that kept finding the same thing (the event stream is down)
filed the same finding on every 30-minute beat, and the inbox grew for ever.

What this proves, with the real Engine and a hand-driven beat (no thread,
no model, no network):
  1. the same words from the same check are not filed again while the first
     copy is unread, nor within REPEAT_AFTER_S once it is read;
  2. after that time, or when the words change, it IS filed - a repeat filter
     that swallowed news would be worse than the nag;
  3. a different check saying the same words is its own finding;
  4. a direct file() call (a report of something that just happened) is never
     held back - only the heartbeat's own loop is;
  5. the inbox keeps at most MAX_KEPT rows, dropping the oldest READ ones and
     never an unread one;
  6. status() counts what it held back.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_initiative.py")

import jarvis_initiative as IN  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


DOWN = {"level": "alert", "check": "event stream", "message": "the event stream is not running"}


def t_repeats():
    e = IN.Engine(heartbeat_minutes=30)
    say = {"now": DOWN}
    e.register("watch", lambda: say["now"])
    first = e.beat()
    check("the first beat files the finding", len(first) == 1, str(first))
    check("the next beat, still unread, files nothing", e.beat() == [])
    check("... and status counts the repeat it held", e.status()["repeats_held"] == 1,
          str(e.status()))
    e.drain()
    check("read, and inside the quiet time: still nothing", e.beat() == [])
    for row in e.findings:
        row["at"] -= IN.REPEAT_AFTER_S + 1
    again = e.beat()
    check("read and older than the quiet time: filed again (it still matters)",
          len(again) == 1, str(again))
    say["now"] = dict(DOWN, message="the event stream stopped again after a restart")
    check("new words are news and are filed at once", len(e.beat()) == 1)

    other = IN.Engine(heartbeat_minutes=30)
    other.register("a", lambda: DOWN)
    other.register("b", lambda: DOWN)
    check("two checks saying the same words are two findings", len(other.beat()) == 2)

    direct = IN.Engine(heartbeat_minutes=30)
    direct.file("s", "x")
    direct.file("s", "x")
    check("a direct file() is never held back", len(direct.findings) == 2)

    plain = IN.Engine(heartbeat_minutes=30)
    plain.register("strings", lambda: "a plain string finding")
    plain.beat()
    check("a plain-string finding is held back the same way", plain.beat() == [])


def t_cap():
    e = IN.Engine(heartbeat_minutes=30)
    for i in range(IN.MAX_KEPT):
        e.file("s", f"old {i}")
    e.drain()                          # all read
    e.file("s", "fresh, unread")
    check("the inbox never holds more than MAX_KEPT", len(e.findings) == IN.MAX_KEPT,
          str(len(e.findings)))
    check("the oldest READ one went first", e.findings[0]["finding"] == "old 1",
          str(e.findings[0]))
    check("the new unread one is kept", e.findings[-1]["finding"] == "fresh, unread")

    u = IN.Engine(heartbeat_minutes=30)
    for i in range(IN.MAX_KEPT + 5):
        u.file("s", f"unread {i}")
    check("an unread finding is never dropped to make room",
          len(u.findings) == IN.MAX_KEPT + 5 and not any(r["seen"] for r in u.findings))


def main():
    for t in (t_repeats, t_cap):
        try:
            t()
        except Exception as exc:  # a crash is a failure, never a skip
            check(f"{t.__name__} ran", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
