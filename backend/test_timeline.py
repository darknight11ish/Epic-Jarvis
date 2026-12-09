"""test_timeline.py - "what was I doing on Tuesday?" (2026-12-08, narrow v1).

    python3 backend/test_timeline.py

Proves: everything is off by default and an ask says how to turn it on; each of
the three sources (chats, habits, mood) has its own switch and its own ONE
change_own_config card (a denied card leaves it off, off is at once); the recap
reads only the sources that are on, shows names and times only (no habit words,
no mood words), keeps NOTHING of its own (the only file is the three switches);
the day words parse (yesterday, a weekday, N days ago, an ISO date; a future or
too-old date does not); the chat sentences are whole-match; and the module is not
a learner and not a model tool.
"""
from __future__ import annotations

import ast
import datetime as dt
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-timeline-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_timeline.py", "jarvis_quick.py", "jarvis_schedule.py")

import jarvis_timeline as T  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []
DAY = dt.date(2026, 12, 8)          # a Tuesday
TODAY = dt.date(2026, 12, 9)


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def v(allowed=True, tier="ask", outcome=None):
    return SimpleNamespace(allowed=allowed, tier=tier, outcome=outcome)


def reset():
    T._reset_for_tests()
    try:
        T.settings_path().unlink()
    except FileNotFoundError:
        pass


def on(source):
    T.request(source, True, gate=lambda a, d, p: v(True, "ask", "approved"),
              tier_of=lambda a: "ask", spawn=lambda f: f())


def chats(start, end, limit=0):
    t = time.mktime((2026, 12, 8, 9, 30, 0, 0, 0, -1))
    return {"items": [{"title": "Plan the trip", "started": t}], "total": 1, "why_not": ""}


def habits(days):
    return [{"text": "Walk", "history": [{"day": "2026-12-08", "status": "done",
                                          "words": "SECRETWORDS"}]},
            {"text": "Stretch", "history": [{"day": "2026-12-07", "status": "done"}]}]


def mood(day):
    return {"value": 4, "words": "SECRETMOOD"} if day == "2026-12-08" else None


def t_off_by_default():
    reset()
    check("all off", not any(T.switches().values()))
    out = T.recap(DAY, chats=chats, habits=habits, mood=mood)
    check("an ask says it read nothing and how to turn it on",
          "read nothing" in out and "turn on chats in my timeline" in out, out)
    check("no file written", not T.settings_path().exists())


def t_switches_and_cards():
    reset()
    seen = []
    code, _ = T.request("chats", True,
                        gate=lambda a, d, p: (seen.append((a, d)) or v(False, "ask", "denied")),
                        tier_of=lambda a: "ask", spawn=lambda f: f())
    check("one change_own_config card names what it reads",
          code == 202 and seen[0][0] == "change_own_config"
          and "chat history" in seen[0][1]["text"] and "keeps no copy" in seen[0][1]["text"])
    check("a denied card leaves it off", not T.switches()["chats"])
    T._reset_for_tests()
    on("chats")
    T._reset_for_tests()
    on("mood")
    s = T.switches()
    check("each source has its own switch", s == {"chats": True, "habits": False, "mood": True}, str(s))
    code, body = T.request("chats", False)
    check("off is at once", code == 200 and not T.switches()["chats"] and T.switches()["mood"])
    check("a tier that is not ask refuses",
          T.request("habits", True, tier_of=lambda a: "auto")[0] == 503)
    check("an unknown source is refused", T.request("mail", True)[0] == 400)
    T._reset_for_tests()
    T.request("habits", True, gate=lambda a, d, p: v(True, "auto", "approved"),
              tier_of=lambda a: "ask", spawn=lambda f: f())
    check("an answer that is not a person saying yes does not turn it on",
          not T.switches()["habits"])


def t_the_recap_reads_only_what_is_on():
    reset()
    on("chats")
    out = T.recap(DAY, chats=chats, habits=habits, mood=mood)
    check("chats only", "Chat: Plan the trip (09:30)" in out and "Habit" not in out
          and "Mood" not in out, out)
    T._reset_for_tests()
    on("habits")
    T._reset_for_tests()
    on("mood")
    out = T.recap(DAY, chats=chats, habits=habits, mood=mood)
    check("all three, for that day only", "Habit: Walk" in out and "Habit: Stretch" not in out
          and "Mood: 4 of 5" in out and out.startswith("Tuesday 2026-12-08"), out)
    check("never a habit's words or a mood's words",
          "SECRETWORDS" not in out and "SECRETMOOD" not in out)
    check("no score or advice words", not any(w in out.lower() for w in
                                              ("streak", "average", "good day", "should", "better")))
    empty = T.recap(dt.date(2026, 12, 1), chats=lambda *a: {"items": [], "total": 0, "why_not": ""},
                    habits=habits, mood=mood)
    check("a quiet day says nothing was found in the sources that are on",
          "nothing found" in empty, empty)
    sealed = T.recap(DAY, chats=lambda *a: {"items": [], "total": 0, "why_not": "the key is missing"},
                     habits=habits, mood=mood)
    check("a chat history that cannot be opened says why", "not readable" in sealed, sealed)
    files = sorted(p.name for p in (_TMP / "config").glob("*"))
    check("the only thing saved is the switches", files == ["timeline.json"], str(files))


def t_days():
    for text, want in (("yesterday", dt.date(2026, 12, 8)), ("today", TODAY),
                       ("tuesday", dt.date(2026, 12, 8)), ("last wednesday", dt.date(2026, 12, 2)),
                       ("last tuesday", dt.date(2026, 12, 8)), ("3 days ago", dt.date(2026, 12, 6)),
                       ("2026-12-03", dt.date(2026, 12, 3))):
        check(f"day {text!r}", T.parse_day(text, TODAY) == want, str(T.parse_day(text, TODAY)))
    for text in ("tomorrow", "2027-01-01", "2020-01-01", "someday", "0 days ago"):
        check(f"not a past day: {text!r}", T.parse_day(text, TODAY) is None)


def t_phrases():
    for text, kind in (("what was i doing on tuesday", "recap"), ("What did I do yesterday?", "recap"),
                       ("what was i doing 3 days ago", "recap"),
                       ("turn on chats in my timeline", "on"), ("turn off mood in my timeline", "off"),
                       ("is my timeline on", "status"), ("forget my timeline", "forget")):
        got = T.parse_phrase(text)
        check(f"parses {text!r}", got is not None and got[0] == kind, str(got))
    for text in ("what was i doing", "what did i do tomorrow", "what was i doing on tuesday and email it",
                 "turn on email in my timeline", "what was i doing in the movie"):
        check(f"does not match {text!r}", T.parse_phrase(text) is None)
    reset()
    r = Q.answer("what was i doing yesterday", sched=None)
    check("chat answers privately on the fast path",
          r is not None and r.intent == "timeline_phrase" and r.private is True
          and "read nothing" in r.reply, str(r and (r.intent, r.reply)))
    r = Q.answer("forget my timeline", sched=None)
    check("forget explains that nothing is kept", r is not None and "no copy" in r.reply)


def _imports(path, wanted):
    tree = ast.parse((HERE / path).read_text(encoding="utf-8", errors="replace"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name == wanted for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and node.module == wanted:
            return True
    return False


def t_not_a_tool_and_not_a_learner():
    check("jarvis_agent does not import the timeline", not _imports("jarvis_agent.py", "jarvis_timeline"))
    check("jarvis_quick reaches it only through the scheduler seam",
          not _imports("jarvis_quick.py", "jarvis_timeline"))
    check("it imports no learner", not any(_imports("jarvis_timeline.py", m) for m in
                                           ("jarvis_intake", "jarvis_auto_learn", "jarvis_memory")))
    check("it opens no socket", not any(_imports("jarvis_timeline.py", m) for m in
                                        ("socket", "urllib", "urllib.request", "requests", "http.client")))


def main():
    for fn in (t_off_by_default, t_switches_and_cards, t_the_recap_reads_only_what_is_on,
               t_days, t_phrases, t_not_a_tool_and_not_a_learner):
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
