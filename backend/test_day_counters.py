"""Day counters (2026-12-12): count up from a day, count down to one, several
at once, from Settings or chat, with a quiet milestone note now and then.

The owner, 2026-12-12: "And can atlas keep track of days with a day counter?"

What this proves, in order:

  - a count-up counter is 0 days on its start day and counts whole days after;
    a countdown counts down, says "today" on the day and "ago" after it;
  - names are unique (case ignored), the list is capped, and a countdown needs
    its day;
  - Reset starts a count-up counter again and keeps the run that ended; a
    countdown cannot be reset;
  - a counter is found by id, by name, or by a name start that fits only one;
  - milestone notes go out once a day, after 10:00, outside quiet hours, only
    for counters that keep them, and never late;
  - a broken file is never overwritten with a blank one;
  - the chat sentences are read, a month and day with no year means the next
    one for a countdown and the last one for a count-up start, and unrelated
    sentences are left alone;
  - the routes answer and refuse as documented;
  - no counter says a judging word.
"""
from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="atlas-day-counters-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_SCHEDULE_DB"] = str(_TMP / "schedule.db")
os.environ["JARVIS_DAY_COUNTERS"] = str(_TMP / "day_counters.json")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_day_counters.py", "jarvis_quick.py")

if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

import jarvis_day_counters as D  # noqa: E402

PASSED, FAILED = [], []
T = datetime.date(2026, 12, 12)


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def fresh():
    p = Path(os.environ["JARVIS_DAY_COUNTERS"])
    if p.exists():
        p.unlink()
    D._reset_for_tests()


EVENTS = []
D._publish = lambda data: EVENTS.append(data)
QUIET = [None]
D._quiet = lambda: QUIET[0]


def at(day: datetime.date, hh: int, mm: int = 0) -> float:
    return datetime.datetime(day.year, day.month, day.day, hh, mm).timestamp()


def t_counting():
    fresh()
    a = D.create("No soda", "since", "2026-12-12", today=T)
    check("a count-up counter is 0 days on its start day", a["days"] == 0 and "0 days" in a["said"], a)
    b = D.create("Gym", "since", "2026-12-11", today=T)
    check("one day later it says 1 day, not 1 days", "Gym: 1 day." in b["said"], b["said"])
    c = D.create("Trip", "until", "2027-01-11", today=T)
    check("a countdown counts down", c["days"] == 30 and "30 days to go" in c["said"], c)
    d = D.create("Party", "until", "2026-12-12", today=T)
    check("a countdown on its day says today", d["said"].endswith("Party: today."), d["said"])
    st = D.status(T + datetime.timedelta(days=3))
    party = [x for x in st["counters"] if x["name"] == "Party"][0]
    check("after the day it says how long ago", party["said"] == "Party: 3 days ago.", party)
    e = D.create("Later", "since", "2026-12-20", today=T)
    check("a start day still to come says when it starts", "starts in 8 days" in e["said"], e["said"])
    check("several counters at once", len(D.status(T)["counters"]) == 5)


def t_checks():
    fresh()
    D.create("No soda", "since", today=T)
    for bad, why in ((lambda: D.create("NO SODA", "since", today=T), "a repeated name"),
                     (lambda: D.create("", "since", today=T), "an empty name"),
                     (lambda: D.create("Trip", "until", today=T), "a countdown with no day"),
                     (lambda: D.create("X", "sideways", today=T), "an unknown kind"),
                     (lambda: D.create("Y", "since", "12th of never", today=T), "a day that is not a day")):
        try:
            bad()
            check(f"{why} is refused", False)
        except ValueError:
            check(f"{why} is refused", True)
    D.MAX_COUNTERS, keep = 2, D.MAX_COUNTERS
    try:
        D.create("Two", "since", today=T)
        try:
            D.create("Three", "since", today=T)
            check("the list is capped", False)
        except ValueError as exc:
            check("the list is capped", "most" in str(exc), str(exc))
    finally:
        D.MAX_COUNTERS = keep


def t_reset_keeps_the_run():
    fresh()
    D.create("No soda", "since", "2026-12-01", today=T)
    r = D.reset("no soda", today=T)
    check("reset starts it again today", r["days"] == 0 and r["date"] == T.isoformat(), r)
    check("the run that ended is kept as a number", r["ended"] == 11 and r["runs"] == [11], r)
    check("the reset says the last run plainly", "The last run was 11 days." in r["said"], r["said"])
    D.create("Trip", "until", "2027-01-01", today=T)
    try:
        D.reset("trip", today=T)
        check("a countdown cannot be reset", False)
    except ValueError:
        check("a countdown cannot be reset", True)


def t_finding_and_editing():
    fresh()
    a = D.create("No soda", "since", today=T)
    D.create("No sugar", "since", today=T)
    D.create("Trip to Japan", "until", "2027-06-05", today=T)
    st = D._read()
    check("found by id", D._find(st, a["id"])["name"] == "No soda")
    check("found by name, case ignored", D._find(st, "NO SODA")["id"] == a["id"])
    check("found by a part that fits one", D._find(st, "japan")["name"] == "Trip to Japan")
    check("a part that fits two finds none", D._find(st, "no s") is None)
    e = D.edit("japan", name="Japan trip", date="2027-06-06", milestones=False, today=T)
    check("edit changes the name, day and notes", e["name"] == "Japan trip" and e["date"] == "2027-06-06"
          and e["milestones"] is False, e)
    r = D.remove("japan trip")
    check("remove takes it away", r["ok"] and len(D.status(T)["counters"]) == 2)
    try:
        D.remove("nothing like this")
        check("removing a counter that is not there is refused", False)
    except ValueError as exc:
        check("removing a counter that is not there is refused", str(exc) == D.NO_SUCH)


def t_milestone_notes():
    fresh()
    EVENTS.clear()
    QUIET[0] = None
    D.create("No soda", "since", "2026-12-05", today=T)          # 7 days on the 12th
    D.create("Trip", "until", "2027-01-11", today=T)             # 30 to go on the 12th
    D.create("Quiet one", "since", "2026-12-05", milestones=False, today=T)
    D.create("Plain day", "since", "2026-12-04", today=T)        # 8 days: no mark
    check("no note before 10:00", D.tick(at(T, 9, 59)) == 0 and not EVENTS)
    check("two notes at 10:00", D.tick(at(T, 10, 0)) == 2, EVENTS)
    texts = sorted(e["text"] for e in EVENTS)
    check("the notes say the mark plainly", texts == ["No soda: 7 days today.", "Trip: 30 days to go."], texts)
    check("every note is a milestone event", all(e["state"] == "milestone" for e in EVENTS))
    check("never twice the same day", D.tick(at(T, 15, 0)) == 0)
    check("a passed mark is never noted late", D.tick(at(T + datetime.timedelta(days=1), 12)) == 0)
    fresh()
    EVENTS.clear()
    D.create("No soda", "since", "2026-12-05", today=T)
    QUIET[0] = (9 * 60, 13 * 60)
    check("nothing during quiet hours", D.tick(at(T, 11, 0)) == 0)
    check("the note waits until quiet hours end", D.tick(at(T, 13, 5)) == 1)
    QUIET[0] = None
    c = {"mode": "since", "date": "2024-12-12", "name": "X"}
    check("a whole year after the first is a mark", D.milestone(c, T) == 730
          and D.milestone_words(c, 730) == "X: 2 years today.")
    c = {"mode": "until", "date": "2026-12-12", "name": "Y"}
    check("the countdown's own day is a mark", D.milestone(c, T) == 0 and D.milestone_words(c, 0) == "Y: it's today.")


def t_a_broken_file_is_never_replaced():
    fresh()
    p = Path(os.environ["JARVIS_DAY_COUNTERS"])
    p.write_text("{not json", encoding="utf-8")
    st = D.status(T)
    check("a broken file is reported", st["file_unreadable"] is True)
    try:
        D.create("No soda", "since", today=T)
        check("a broken file refuses a change", False)
    except ValueError as exc:
        check("a broken file refuses a change", "could not be read" in str(exc))
    check("the broken file is left as it was", p.read_text(encoding="utf-8") == "{not json")
    check("the ticker writes nothing over it", D.tick(at(T, 12)) == 0 and p.read_text(encoding="utf-8") == "{not json")


def t_chat_words():
    fresh()
    cases = {
        "start a day counter for no soda": ("start", "no soda", "2026-12-12"),
        "Start a day counter for no soda from March 3": ("start", "no soda", "2026-03-03"),
        "start a day counter for no soda from december 20": ("start", "no soda", "2025-12-20"),
        "start a counter called sober": ("start", "sober", "2026-12-12"),
        "count down to my trip to Japan on June 5": ("countdown", "trip to japan", "2027-06-05"),
        "count down to christmas on december 25": ("countdown", "christmas", "2026-12-25"),
        "count down to the wedding in 3 weeks": ("countdown", "wedding", "2027-01-02"),
        "start a countdown to graduation on 2027-05-20": ("countdown", "graduation", "2027-05-20"),
        "reset my no soda counter": ("reset", "no soda", "2026-12-12"),
    }
    for words, (kind, name, day) in cases.items():
        k = D.parse_phrase(words, T)
        check(f"{words!r} is read", k is not None and k[0] == kind and k[1]["name"] == name
              and k[1].get("date") == day, k)
    for words, kind in (("how many days since no soda", "ask"), ("how many days until my trip", "ask"),
                        ("remove my no soda counter", "remove"), ("delete the countdown to christmas", "remove"),
                        ("show my day counters", "list"), ("my day counters", "list")):
        k = D.parse_phrase(words, T)
        check(f"{words!r} is a {kind}", k is not None and k[0] == kind, k)
    for words in ("hello there", "reset the router", "remove the counter top from my list",
                  "count to ten", "how many days are in march"):
        check(f"{words!r} is left alone", D.parse_phrase(words, T) is None, D.parse_phrase(words, T))
    said = D.run_phrase("start", {"name": "no soda", "date": "2026-12-01"}, T)
    check("starting from chat answers with the count", said == "Started. no soda: 11 days.", said)
    said = D.run_phrase("list", {}, T)
    check("the list reads every counter", "no soda: 11 days." in said, said)
    said = D.run_phrase("ask", {"name": "nothing like this"}, T)
    check("asking about a missing counter says how to make one", "start a day counter" in said, said)


def t_the_fast_path_routes_them():
    import jarvis_quick as K
    fresh()
    i = K.match("start a day counter for no soda")
    check("the fast path hands a counter sentence to the module",
          i is not None and i.name == "day_counter" and i.f["kind"] == "start", i)
    i = K.match("how many days until christmas")
    check("a days-until question with no such counter is left to the rest of Atlas",
          i is None or i.name != "day_counter", i)
    D.create("Christmas", "until", "2026-12-25")
    i = K.match("how many days until christmas")
    check("with a counter by that name the question is the counter's",
          i is not None and i.name == "day_counter" and i.f["kind"] == "ask", i)
    i = K.match("send me a quote")
    check("an unrelated sentence keeps its own meaning", i is None or i.name != "day_counter", i)


class _Handler:
    def __init__(self, path, body=b"{}"):
        self.path, self.body, self.sent = path, body, None

    def _send(self, code, out):
        self.sent = (code, out)

    def do_GET(self):
        self.sent = ("core", None)

    def do_POST(self):
        self.sent = ("core", None)


def t_the_routes():
    fresh()
    code, out = D.handle_post("/api/counters", {"name": "No soda", "mode": "since"})
    check("a new counter is made", code == 200 and out["ok"], out)
    cid = out["id"]
    code, out = D.handle_get("/api/counters")
    check("the list answers", code == 200 and len(out["counters"]) == 1 and out["counters"][0]["id"] == cid)
    code, out = D.handle_post("/api/counters", {"name": "Trip", "mode": "until"})
    check("a countdown with no day is a 400", code == 400, out)
    code, out = D.handle_post("/api/counters", {"name": "X", "milestones": "yes"})
    check("milestones must be true or false", code == 400, out)
    code, out = D.handle_post("/api/counters/reset", {"id": cid})
    check("reset answers", code == 200 and out["days"] == 0, out)
    code, out = D.handle_post("/api/counters/edit", {"id": cid, "milestones": False})
    check("edit answers", code == 200 and out["milestones"] is False, out)
    code, out = D.handle_post("/api/counters/remove", {"id": "d999"})
    check("an unknown id is a 404", code == 404, out)
    code, out = D.handle_post("/api/counters/remove", {"id": cid})
    check("remove answers", code == 200, out)
    code, out = D.handle_post("/api/counters/elsewhere", {})
    check("an unknown route is a 404", code == 404)
    code, out = D.handle_post("/api/counters", [1, 2])
    check("a body that is not an object is a 400", code == 400)
    # The install wrapper: the server's checks first, unrelated paths to the core.
    D.start_ticker = lambda: False
    D.install(_Handler, origin_ok=lambda h: True, token_ok=lambda h: h.path != "/api/counters?bad",
              read_body=lambda h: h.body)
    h = _Handler("/api/counters")
    h.do_GET()
    check("the wrapper answers its own route", h.sent and h.sent[0] == 200, h.sent)
    h = _Handler("/api/other")
    h.do_GET()
    check("other routes go to the core", h.sent == ("core", None))
    h = _Handler("/api/counters?bad")
    h.do_GET()
    check("a bad token is refused before anything", h.sent and h.sent[0] == 401, h.sent)
    h = _Handler("/api/counters", b'{"name": "Walks", "mode": "since"}')
    h.do_POST()
    check("a POST through the wrapper makes a counter", h.sent and h.sent[0] == 200, h.sent)


def t_no_judging_words():
    src = (HERE / "jarvis_day_counters.py").read_text(encoding="utf-8")
    words = []
    for line in src.splitlines():
        s = line.strip()
        if s.startswith(("#", '"""')) or not ('"' in s or "'" in s):
            continue
        for bad in ("streak", "great job", "well done", "failed", "broke your", "keep it up", "congrat"):
            if bad in s.lower() and "no score" not in s.lower() and "no streak" not in s.lower():
                words.append((bad, s))
    check("no counter sentence says a judging word", not words, words)


def t_the_two_files_and_the_plugin():
    for leaf in ("jarvis_day_counters.py", "jarvis_quick.py"):
        check(f"{leaf} is the same in backend/ and jarvis-backend/",
              (REPO / "backend" / leaf).read_bytes() == (REPO / "jarvis-backend" / leaf).read_bytes())
    man = json.loads((REPO / "plugins" / "ready" / "day-counters" / "plugin.json").read_text(encoding="utf-8"))
    check("the drop-in folder names this module and its handler",
          man["module"] == "jarvis_day_counters" and man["install"] == "handler", man)


def main():
    tests = [v for k, v in sorted(globals().items(), key=lambda kv: 0) if k.startswith("t_")]
    for fn in tests:
        print(f"\n-- {fn.__name__} " + "-" * 40)
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
