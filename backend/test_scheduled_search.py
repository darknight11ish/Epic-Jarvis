"""Scheduled searches, first part: ask how long, and keep results (2026-12-03).

    py -3 -B backend/test_scheduled_search.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import _where  # noqa: E402

_where.require_shipped("jarvis_quick.py", "jarvis_tellme.py", "jarvis_schedule.py")
sys.path.insert(0, str(_where.BACKEND))

import jarvis_quick as Q  # noqa: E402
import jarvis_tellme as TM  # noqa: E402

PASSED, FAILED = [], []


def check(ok, what):
    (PASSED if ok else FAILED).append(what)
    print(("ok    " if ok else "FAIL  ") + what)


for said, minutes in (("search once a week for pixel 11 updates", 10080),
                      ("search for pixel 11 updates daily", 1440)):
    got = Q.match(said)
    check(got is not None and got.name == "tellme_search" and got.f["minutes"] == minutes
          and got.f["once"] is False and got.f["words"] == "pixel 11 updates", said)
check(getattr(Q.match("search for pixel 11 updates"), "name", "") != "tellme_search",
      "a plain search is not scheduled")

asked = Q._ask_how_long(Q.match("search once a week for pixel 11 updates"), "c1", 1000.0)
check(asked.intent == "search_how_long"
      and [c["label"] for c in asked.choices] == ["30 days", "90 days", "Until I stop it"],
      "it asks how long")
pick = Q._take_choice("c1", "3", 1001.0)
check(pick.f.get("forever") is True, "until I stop it is picked")

rule = {"watch": {"source": "search", "words": "pixel", "once": False, "urgent": False},
        "minutes": 10080, "start": 1000.0, "forever": True}
out = TM.check_rule(rule, 1000.0)
check(out.get("forever") is True and out["ends"] > 1000.0 + 3600 * 86400, "no 90 day limit")
check("forever" not in TM.check_rule(dict(rule, watch=dict(rule["watch"], once=True)), 1000.0),
      "a tell-me-once search cannot run for ever")


class Sched:
    def __init__(self, path):
        self.path, self.at = path, 1_000_000.0

    def now(self):
        return self.at


with tempfile.TemporaryDirectory() as tmp:
    s = Sched(str(Path(tmp) / "s.db"))
    import sqlite3
    c = sqlite3.connect(s.path)
    c.execute("CREATE TABLE jobs (id TEXT)")
    c.execute("INSERT INTO jobs VALUES ('j1')")
    c.commit()
    c.close()
    TM._keep_results("j1", [("a", "Old", "https://x/a")], s)
    TM._keep_results("j1", [("a", "Again", "https://x/a"), ("b", "New", "https://x/b")], s)
    got = TM.results("j1", s)
    check(sorted(r["title"] for r in got) == ["New", "Old"], "each result is kept once")
    import jarvis_schedule as S
    shown = S._with_past_results({"jobs": [{"id": "j1", "kind": "tellme"},
                                           {"id": "j1", "kind": "reminder"}]}, s)["jobs"]
    check(len(shown[0].get("results") or []) == 2 and "results" not in shown[1],
          "the Coming up list carries a search's past results, and only a watch's")
    s.at += 91 * 86400
    check(TM.results("j1", s) == [], "results go after 90 days")

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
