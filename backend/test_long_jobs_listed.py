#!/usr/bin/env python3
"""Long jobs on their own threads show in the progress list (2026-12-21).

A model test, a model comparison, deep research and recording transcripts ran
out of sight: "what are you working on" said nothing was running.
"""
import sys
import time

import _where

_where.require_shipped("jarvis_task_control.py", "jarvis_model_test.py",
                       "jarvis_model_compare.py", "jarvis_deep_research.py",
                       "jarvis_transcripts.py")

import jarvis_task_control as TC          # noqa: E402
import jarvis_model_test as MT            # noqa: E402
import jarvis_model_compare as MC         # noqa: E402
import jarvis_deep_research as DR         # noqa: E402
import jarvis_transcripts as TR           # noqa: E402

FAILED = []
PASSED = 0


def check(name, ok, got=None):
    global PASSED
    if ok:
        PASSED += 1
        print("ok   ", name)
    else:
        FAILED.append(name)
        print("FAIL ", name, "-> got", repr(got))


def rows(later=40):
    return TC._busy_items(time.time() + later)


def _listing(plan, state):
    seen = []

    def runner(_plan):
        MT._STATE["run"] = dict(state, state="running")
        seen.extend(rows())
        MT._STATE["run"] = None

    with MT._listed(plan):
        runner(plan)
    return seen[0]


def t_model_test():
    r = _listing({"models": ["m"], "tests": ["speed"]}, {"done": 2, "of": 4})
    check("a window-size test is listed with its size count",
          (r["title"], r["step"], r["of"], r["percent"]) == ("Testing a model", 3, 4, 50), r)
    check("and a time left, marked as a guess",
          r["seconds_left"] and r["estimated"] is True, r)
    r = _listing({"models": ["a", "b"], "tests": ["speed", "quiz"]}, {"model": "b", "done": 1, "of": 4})
    check("several models say which one, with no time left",
          (r["step"], r["of"], r["seconds_left"]) == (2, 2, None), r)
    r = _listing({"models": ["a"], "tests": ["speed", "quiz"]}, {"done": 4, "of": 4})
    check("a mixed test claims no count", (r["step"], r["seconds_left"]) == (None, None), r)
    check("and it leaves the list when it ends", rows() == [], rows())


def t_compare():
    MC._STATE["run"] = {"state": "running", "done": 0, "of": 8}
    with MC._listed():
        r = rows()[0]
        check("a comparison is listed", (r["step"], r["of"]) == (1, 8), r)
        check("with no time left before anything has finished",
              r["seconds_left"] is None, r)
    MC._STATE["run"] = None


def t_deep_research():
    seen = {}

    def work(_q, _deps):
        for state in ("planning", "asking", "reading"):
            DR._CHAT["state"] = state
            seen[state] = rows()

    real, DR._work = DR._work, work
    try:
        DR._listed_work("q", {})
    finally:
        DR._work = real
        DR._CHAT["state"] = "idle"
    r = seen["reading"][0]
    check("deep research says which stretch it is on",
          (r["title"], r["step"], r["of"]) == ("Deep research: reading pages", 3, 4), r)
    check("and guesses no time, the stretches being unlike", r["seconds_left"] is None, r)
    check("while it waits for a card only the card's row speaks",
          seen["asking"] == [], seen["asking"])
    check("the question is never in a title", "q" not in seen["planning"][0], seen["planning"])


def t_transcripts():
    queue = [{"id": "a"}, {"id": "b"}]
    seen = []
    real = (TR._next_job, TR._load_jobs, TR.transcribe_job)
    TR._next_job = lambda: queue.pop(0) if queue else None
    TR._load_jobs = lambda: [{"state": "waiting"} for _ in queue]
    TR.transcribe_job = lambda job, **_s: seen.append(rows()[0])
    try:
        check("both recordings ran", TR.work_queue() == 2)
    finally:
        TR._next_job, TR._load_jobs, TR.transcribe_job = real
    check("each says which recording of how many",
          [(r["step"], r["of"]) for r in seen] == [(1, 2), (2, 2)], seen)


def t_broken_reader():
    def read():
        raise RuntimeError("no")

    with TC.busy("x", "Doing a thing", read=read):
        r = rows()
    check("a broken count costs the count, not the row",
          [(i["title"], i["step"]) for i in r] == [("Doing a thing", None)], r)


def t_tells():
    told = []
    real = TC._tell
    broke = []
    TC._tell = lambda title, failed=False: (broke if failed else told).append(title)
    try:
        with TC.busy("x", "Short job", tell=True):
            pass
        for kwargs in ({"tell": True}, {}):
            run = TC.busy("x", "Long job" if kwargs else "Quiet job", **kwargs)
            with run:
                TC._busy_runs[run._key]["started"] -= TC.TELL_AFTER + 1
        try:
            run = TC.busy("x", "Broken job", tell=True)
            with run:
                TC._busy_runs[run._key]["started"] -= TC.TELL_AFTER + 1
                raise RuntimeError("no")
        except RuntimeError:
            pass
    finally:
        TC._tell = real
    check("only a long job that asked is announced", told == ["Long job"], told)
    check("one that broke is said as not finished", broke == ["Broken job"], broke)


for test in (t_tells, t_model_test, t_compare, t_deep_research, t_transcripts, t_broken_reader):
    test()
print(f"\n{PASSED} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
