"""The Permissions page's data (the owner, 2026-12-28): recent activity, and
what may run unasked but has not been used.

Run: python -B backend/test_permissions_page.py
"""
import json
import os
import pathlib
import sys
import tempfile

_tmp = tempfile.mkdtemp(prefix="perm-page-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _tmp
os.environ["JARVIS_LOG_DIR"] = _tmp
import _where  # noqa: E402,F401

import jarvis_asks_first as A  # noqa: E402
import jarvis_framework as fw  # noqa: E402

PASSED = FAILED = 0


def check(name, cond, detail=""):
    global PASSED, FAILED
    PASSED, FAILED = PASSED + bool(cond), FAILED + (not cond)
    print(("ok    " if cond else "FAIL  ") + name + ("" if cond else f"   got: {detail}"))


NOW = 1_800_000_000.0
one, two = sorted(A.SWITCHABLE)[:2]
rows = [{"action": one, "title": "One", "tier": "auto"}, {"action": two, "title": "Two", "tier": "auto"}]


def log(*events):
    for t, event, action in events:
        with (pathlib.Path(fw.log_dir()) / fw.log_name(t)).open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": t, "event": event, "detail": {"action": action, "secret": "x"}}) + "\n")


def read():
    A._PERM_CACHE["at"] = 0.0
    return A.permissions([{"rows": rows}], now=NOW)


log((NOW - 100, "gate.auto", one), (NOW - 90, "gate.auto", one), (NOW - 50, "gate.asked", two))
got = read()
check("a young log says nothing is unused", got["unused"] == [], got)
check("the same thing twice is one line", got["recent"][0]["times"] == 2 and len(got["recent"]) == 1, got)
check("nothing from the request is passed on", "secret" not in json.dumps(got), got)
log((NOW - 10 * 86400, "gate.denied", two))
got = read()
check("a week of log: only the unused one is listed", [u["action"] for u in got["unused"]] == [two], got)
rows[1]["tier"] = "ask"
check("one that already asks is not listed", read()["unused"] == [])

print(f"{PASSED} passed, {FAILED} failed")
sys.exit(1 if FAILED else 0)
