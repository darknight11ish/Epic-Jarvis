"""test_chat_find_by_day.py - "which chats did I have on Tuesday?" for conversation_find.

    python3 -B test_chat_find_by_day.py

Before 2026-12-06 the tool gave the model only `updated`, seconds since 1970, and no
way to ask for a day. Now each row has a readable `when`, and `day`, `since` and
`until` keep only chats last touched in that window. The store is stubbed; no chat
database is touched.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

import jarvis_agent as A  # noqa: E402
import jarvis_chat_log as CL  # noqa: E402
import jarvis_self_portrait as SP  # noqa: E402

PASSED, FAILS = [], []


def check(label, ok):
    print(("ok    " if ok else "      FAIL ") + label)
    (PASSED if ok else FAILS).append(label)


def noon(y, m, d):
    return int(time.mktime((y, m, d, 12, 0, 0, 0, 0, -1)))


ROWS = [
    {"id": "c-new", "title": "Rebase talk", "updated": noon(2026, 12, 6), "turns": 4},
    {"id": "c-mid", "title": "Boiler", "updated": noon(2026, 12, 3), "turns": 9},
    {"id": "c-old", "title": "Holiday", "updated": noon(2026, 11, 20), "turns": 2},
]
had_list, had_search = SP.conversation_list, CL.search
SP.conversation_list = lambda q="": (200, {"conversations": list(ROWS)})
CL.search = lambda query, limit=20, kind=None: {"query_ok": True,
                                               "conversations": list(ROWS)}
try:
    got = A._run_conversation_find({})
    check("no filter lists everything, as before", got["ok"] and got["count"] == 3)
    check("each row has a readable date",
          got["conversations"][0]["when"].endswith("PM")
          and "Dec 2026" in got["conversations"][0]["when"])
    got = A._run_conversation_find({"day": "2026-12-03"})
    check("a day keeps only that day's chats",
          got["ok"] and [c["id"] for c in got["conversations"]] == ["c-mid"])
    got = A._run_conversation_find({"since": "2026-12-01"})
    check("since keeps this day and newer",
          [c["id"] for c in got["conversations"]] == ["c-new", "c-mid"])
    got = A._run_conversation_find({"until": "2026-12-03"})
    check("until includes the whole last day",
          [c["id"] for c in got["conversations"]] == ["c-mid", "c-old"])
    got = A._run_conversation_find({"since": "2026-11-25", "until": "2026-12-04"})
    check("since and until together make a window",
          [c["id"] for c in got["conversations"]] == ["c-mid"])
    got = A._run_conversation_find({"query": "boiler", "day": "2026-12-06"})
    check("a topic word and a day combine",
          [c["id"] for c in got["conversations"]] == ["c-new"])
    got = A._run_conversation_find({"day": "last tuesday"})
    check("a day it cannot read is said, not guessed",
          got["ok"] is False and "YYYY-MM-DD" in got["error"])
    got = A._run_conversation_find({"day": "2026-01-01"})
    check("an empty day is an empty list, not an error",
          got["ok"] and got["count"] == 0)
    check("today and yesterday are understood",
          A._chat_day_start("today", time.time()) is not None
          and A._chat_day_start("yesterday", time.time()) is not None)
    check("yesterday is a day before today (local midnight)",
          A._chat_day_start("today", time.time()) - A._chat_day_start("yesterday", time.time())
          in (82800, 86400, 90000))
    got = A._run_conversation_find({"day": "2026-12-03"})
    check("still titles and dates only", "snippet" not in str(got) and "text" not in got["conversations"][0])
    # An ongoing chat used last on a LATER day still had messages on the day asked about.
    had_over = CL.overlapping
    CL.overlapping = lambda start, end, limit=201, only=None, pinned=None: {
        "items": [{"id": "c-long", "title": "The ongoing chat", "started": noon(2026, 12, 2),
                   "updated": noon(2026, 12, 6), "in_frame": 5}], "total": 1, "why_not": ""}
    try:
        got = A._run_conversation_find({"day": "2026-12-03"})
        check("a chat that went on after the day still counts for that day (2026-12-10)",
              [c["id"] for c in got["conversations"]] == ["c-mid", "c-long"]
              and "later" in got["conversations"][1].get("note", ""))
    finally:
        CL.overlapping = had_over
finally:
    SP.conversation_list, CL.search = had_list, had_search

src = Path(A.__file__).read_text(encoding="utf-8")
check("the tool schema names day, since and until",
      all(f'"{k}": {{"type": "string"' in src for k in ("day", "since", "until")))

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
