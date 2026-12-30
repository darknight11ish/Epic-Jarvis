#!/usr/bin/env python3
"""The totals behind the trends pages (jarvis_speed.trends)."""
from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import _where  # noqa: F401  (puts the module under test on the path)
import jarvis_brain_reads as BR
import jarvis_speed as SP

FAILS: list = []
PASSED = 0


def check(name, ok, detail=""):
    global PASSED
    if ok:
        PASSED += 1
        print("ok   ", name)
    else:
        FAILS.append(name)
        print("FAIL ", name, detail)


NOW = time.mktime((2026, 12, 30, 15, 0, 0, 0, 0, -1))
DAY = 86400


def row(ago, first=1000, total=5000, model="a", tools=False, **more):
    return dict({"kind": "answer", "at": NOW - ago * DAY, "model": model, "tools": tools,
                 "first_word_ms": first, "total_ms": total}, **more)


def main() -> int:
    empty = SP.trends([], NOW)
    check("no records: seven empty days and no comparison",
          len(empty["days"]) == 7 and empty["records_start"] is None
          and empty["days"][-1]["first_word_ms"] is None and "Not enough" in empty["sentence"])

    rows = [row(1, first=1000) for _ in range(12)] + [row(8, first=2000) for _ in range(12)]
    # A tool answer that waited ten minutes for a yes must not move any speed.
    rows.append(row(1, first=600000, total=600000, tools=True, tools_used=["web_search"]))
    out = SP.trends(rows, NOW)
    check("this week counts every answer", out["this_week"]["answers"] == 13)
    check("speeds leave out tool answers",
          out["this_week"]["first_word_ms"] == 1000 and out["this_week"]["total_ms"] == 5000)
    check("sooner is said in plain words", "sooner than last week" in out["sentence"])
    check("tools are counted per answer",
          out["tools"] == [{"tool": "web_search", "answers": 1, "total_ms": 600000}])
    check("totals only: no row, chat id or time of day comes back",
          "conversation" not in repr(out) and "'at'" not in repr(out))

    few = SP.trends([row(1) for _ in range(9)] + [row(8) for _ in range(12)], NOW)
    check("under ten answers a week is not compared", "Not enough" in few["sentence"])
    changed = SP.trends([row(1, model="b") for _ in range(10)] + [row(8) for _ in range(10)], NOW)
    check("a changed model is said", "different model" in changed["sentence"])
    check("the slow tail needs twenty answers", changed["this_week"]["slow_first_word_ms"] is None)

    mixed = [row(1, model="a"), row(1, model="b", tools=True), row(20, model="b"), row(-1)]
    month = SP.trends(mixed, NOW, days=30, model="b")
    check("the range and model filters apply",
          sum(d["answers"] for d in month["days"]) == 2 and month["model_names"] == ["a", "b"])
    check("the tools filter applies",
          sum(d["answers"] for d in SP.trends(mixed, NOW, days=30, tools=False)["days"]) == 2)
    check("a row from the future is ignored", SP.trends(mixed, NOW)["this_week"]["answers"] == 2)
    check("records start on the first day kept", month["records_start"] == "2026-12-10",
          month["records_start"])

    year = SP.trends([row(0), row(100), row(100.0)], NOW, days=364)
    check("past 90 days the bars are weeks",
          year["step_days"] == 7 and len(year["days"]) == 52
          and sum(d["answers"] for d in year["days"]) == 3
          and year["days"][-1]["answers"] == 1)
    check("90 days stays by day", len(SP.trends(mixed, NOW, days=90)["days"]) == 90)
    check("the whole range has its own figures", month["shown"]["answers"] == 2)

    with tempfile.TemporaryDirectory() as tmp:
        log = SP.SpeedLog(Path(tmp) / "speed.jsonl")
        for i in range(700):
            log.append(row(1, tools=i < 3, tools_used=["web_search"] if i < 3 else [],
                           conversation="secretchat"))
        got = SP.trends_reply({"days": "30", "tools": "nonsense"}, log=log, now=NOW,
                              label=lambda n: n.replace("_", " ").title())
        check("the route reads the whole record, not the last 500 rows",
              got["shown"]["answers"] == 700 and got["ok"])
        check("tools have readable names", got["tools"][0]["label"] == "Web Search")
        check("no chat id comes back", "secretchat" not in repr(got))
        check("what is counted is said", "not recorded" in got["counted"])
        check("a bad range falls back to a week",
              len(SP.trends_reply({"days": "x"}, log=log, now=NOW)["days"]) == 7)
        code, reply = BR.speed_trends_view({"days": ["7"], "hide_memory_lists": ["1"]}, log=log)
        check("hidden lists leave the tool table out",
              code == 200 and reply["tools"] == [] and reply["tools_hidden"])
        check("the route is one of the module's own", BR.SPEED_TRENDS_PATH in BR.PATHS)

    print(f"\n{PASSED} passed, {len(FAILS)} failed")
    if FAILS:
        print("failed: " + ", ".join(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
