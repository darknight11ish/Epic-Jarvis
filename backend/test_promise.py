"""test_promise.py - Atlas OFFERS a reminder when the owner promises to do
something on a day (jarvis_promise.py, GET/POST /api/promise).

Proves, with a temporary file and a hand-set clock (Monday 14 December 2026,
10:00 on this machine's own clock, so the weekdays are the same everywhere):
* a first-person promise with a day or time is found, with the owner's own
  words as the title and jarvis_quick's own reading of the day;
* a question, a "won't", a command ("remind me ..."), a vague one ("I'll
  see tomorrow"), one with no day, a time that has passed, one too soon or
  too far away, and a repeat are never offered;
* "in 2 days" lands at the usual hour of that day, not the typed minute;
* "Not now" keeps every promise offer quiet for 1, 7, then 30 days, and a
  "yes" wipes the count; the switch turns offers off and on at once;
* a damaged file offers nothing and says why;
* the route answers behind the token and leaves every other path alone.

Run: python -B backend/test_promise.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_promise.py", "jarvis_quick.py", "jarvis_schedule.py")

PASSED: list = []
FAILED: list = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


TMP = tempfile.mkdtemp(prefix="promise-")
FILE = Path(TMP) / "promise-offers.json"
os.environ["JARVIS_PROMISE_FILE"] = str(FILE)
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", TMP)

import jarvis_promise as P  # noqa: E402

NOW = time.mktime((2026, 12, 14, 10, 0, 0, 0, 0, -1))    # Monday, 10:00 local
DAY = 86400.0


def _local(t):
    lt = time.localtime(t)
    return (lt.tm_year, lt.tm_mon, lt.tm_mday, lt.tm_hour, lt.tm_min)


def _reset():
    if FILE.exists():
        FILE.unlink()


def test_found():
    f = P.find("I'll send Sam the file Friday", NOW)
    check("a promise with a day is found", f is not None)
    if f:
        check("its title is the owner's own words", f["title"] == "send Sam the file", f["title"])
        check("Friday with no time is that Friday at 09:00", _local(f["at"]) == (2026, 12, 18, 9, 0),
              str(_local(f["at"])))
        check("date and time are in the form /api/schedule/add takes",
              f["date"] == "2026-12-18" and f["time"] == "09:00", f"{f['date']} {f['time']}")
        check("the question names the time and the action",
              f["question"] == "Want a reminder at 09:00 on Friday to send Sam the file?", f["question"])
        check("a day said with no time is marked so", f["default_time"] is True)
    f = P.find("ok thanks. I will email Dana the slides by Monday at 3pm.", NOW)
    check("'by Monday at 3pm' after a first sentence is found",
          bool(f) and f["title"] == "email Dana the slides" and _local(f["at"]) == (2026, 12, 21, 15, 0),
          str(f))
    f = P.find("I need to call the bank tomorrow", NOW)
    check("'I need to ... tomorrow'", bool(f) and f["title"] == "call the bank"
          and _local(f["at"])[:3] == (2026, 12, 15), str(f))
    f = P.find("I have to pick up the dry cleaning tonight", NOW)
    check("'tonight' is 20:00 today", bool(f) and _local(f["at"]) == (2026, 12, 14, 20, 0), str(f))
    f = P.find("I’m going to pay the gas bill on Friday morning", NOW)
    check("a curly apostrophe and 'on Friday morning'", bool(f) and f["title"] == "pay the gas bill", str(f))
    f = P.find("I promised to text Leo in 2 days", NOW)
    check("'in 2 days' is that day at 09:00, not the typed minute",
          bool(f) and _local(f["at"]) == (2026, 12, 16, 9, 0), str(f and _local(f["at"])))


def test_never_offered():
    cases = {
        "a question": "should I call her tomorrow?",
        "a promise not to": "I won't call Sam tomorrow",
        "'I will not'": "I will not email Dana on Friday",
        "a command that already sets one": "remind me friday to call mum",
        "a vague one": "I'll see tomorrow",
        "one word of action": "I'll call tomorrow",
        "no day or time": "I'll send Sam the file",
        "not first person": "we should meet Sam friday",
        "someone else's promise": "Sam will send the file Friday",
        "a few hours away": "I'll ring mum in 3 hours",
        "too soon": "I'll ring mum at 10:10",
        "too far away": "I'll renew the passport in 90 days",
        "a repeat": "I'll water the plants every day at 8",
        "empty": "",
    }
    for name, text in cases.items():
        f = P.find(text, NOW)
        check(f"never offered: {name}", f is None, str(f))
    check("not words: never offered", P.find(None, NOW) is None)


def test_backoff_and_switch():
    _reset()
    out = P.offer("I'll send Sam the file Friday", NOW)
    check("an offer comes with both buttons",
          out["offer"] and out["offer"]["yes"] == "Remind me" and out["offer"]["no"] == "Not now", str(out))
    a = P.answer(False, NOW)
    check("'Not now' keeps quiet for 1 day", abs(a["quiet_until"] - (NOW + DAY)) < 1, str(a))
    check("'Not now' says until when and where to turn them off",
          "Tuesday 15 December" in a["said"] and "Coming up" in a["said"] and a["said"] == a["message"],
          a["said"])
    out = P.offer("I'll send Sam the file Friday", NOW + 60)
    check("while quiet: no offer, and why", out["offer"] is None and out["why"] == "quiet", str(out))
    st = P.status(NOW + 60)
    check("GET says it is quiet and until when", st["on"] is True and st["quiet_until"]
          and st["quiet_words"] == "Tuesday 15 December", str(st))
    out = P.offer("I'll send Sam the file Friday", NOW + DAY + 1)
    check("after a day: offered again", out["offer"] is not None)
    a = P.answer(False, NOW + DAY + 1)
    check("the second 'no' keeps quiet for 7 days", abs(a["quiet_until"] - (NOW + 8 * DAY + 1)) < 1)
    a = P.answer(False, NOW + 9 * DAY)
    check("the third for 30", abs(a["quiet_until"] - (NOW + 39 * DAY)) < 1)
    a = P.answer(False, NOW + 40 * DAY)
    check("and every one after that for 30", abs(a["quiet_until"] - (NOW + 70 * DAY)) < 1)
    P.answer(True, NOW + 71 * DAY)
    a = P.answer(False, NOW + 71 * DAY)
    check("a 'yes' wipes the count", abs(a["quiet_until"] - (NOW + 72 * DAY)) < 1)
    s = P.switch(False)
    check("off: said plainly", s["on"] is False and s["said"] == P.SAID_OFF)
    out = P.offer("I'll send Sam the file Friday", NOW + 100 * DAY)
    check("off: no offer, and why", out["offer"] is None and out["why"] == "off", str(out))
    s = P.switch(True)
    check("on again: said plainly, and the quiet is cleared",
          s["on"] is True and P.status(NOW + 72 * DAY - 10)["quiet_until"] is None)
    _reset()
    check("no file: on, and nothing quiet", P.status(NOW)["on"] is True and P.status(NOW)["quiet_until"] is None)


def test_damaged_file():
    _reset()
    FILE.write_text("{not json", encoding="utf-8")
    out = P.offer("I'll send Sam the file Friday", NOW)
    check("damaged: no offer", out["offer"] is None and out["why"] == "damaged", str(out))
    st = P.status(NOW)
    check("damaged: GET says why, and reads as off", st["on"] is False and st["why"] == P.SAID_DAMAGED)
    FILE.write_text(json.dumps({"on": "yes", "declines": 0, "until": 0}), encoding="utf-8")
    check("a field of the wrong kind counts as damaged", P.offer("I'll call Sam on Friday", NOW)["why"] == "damaged")
    P.answer(False, NOW)
    check("an answer replaces a damaged file with one that works", P.status(NOW)["on"] is True)
    _reset()


def test_handle_post_shapes():
    _reset()
    code, out = P.handle_post({"text": "I'll send Sam the file Friday"}, NOW)
    check("text: 200 and an offer", code == 200 and out["offer"]["title"] == "send Sam the file", str(out))
    for body, name in (([], "not an object"), ({"text": 3}, "text not words"),
                       ({"answer": "maybe"}, "a bad answer"), ({"on": "yes"}, "on not true or false"),
                       ({}, "nothing to do")):
        code, out = P.handle_post(body, NOW)
        check(f"400: {name}", code == 400 and out["ok"] is False and out["error"], str(out))
    code, out = P.handle_post({"answer": "no"}, NOW)
    check("answer no: 200", code == 200 and out["quiet_until"])
    code, out = P.handle_post({"on": False}, NOW)
    check("switch: 200", code == 200 and out["on"] is False)
    _reset()


class _FakeHandler:
    def __init__(self, path, body=b"{}"):
        self.path = path
        self.body = body
        self.sent = None

    def do_GET(self):
        self.sent = ("base-get", None)

    def do_POST(self):
        self.sent = ("base-post", None)

    def _send(self, code, out):
        self.sent = (code, out)


def test_install_routes():
    _reset()
    cls = type("H", (_FakeHandler,), {})
    said = P.install(cls, origin_ok=lambda h: True, token_ok=lambda h: h.path != "/api/promise?bad",
                     read_body=lambda h: h.body)
    check("install says what it added", "/api/promise" in said, said)
    check("installing twice is a no-op",
          "already on" in P.install(cls, origin_ok=lambda h: True, token_ok=lambda h: True,
                                    read_body=lambda h: b""))
    h = cls("/api/promises")
    h.do_GET()
    check("another path goes to the old handler", h.sent == ("base-get", None))
    h = cls("/api/promise")
    h.do_GET()
    check("GET answers the switch", h.sent[0] == 200 and h.sent[1]["on"] is True, str(h.sent))
    h = cls("/api/promise", json.dumps({"text": "hello"}).encode())
    h.do_POST()
    check("POST with no promise: no offer", h.sent[0] == 200 and h.sent[1]["offer"] is None, str(h.sent))
    h = cls("/api/promise", b"{not json")
    h.do_POST()
    check("a body that is not JSON: 400", h.sent[0] == 400, str(h.sent))
    h = cls("/api/promise?bad")
    h.do_GET()
    check("no token: 401", h.sent[0] == 401, str(h.sent))
    _reset()


def main() -> int:
    for fn in (test_found, test_never_offered, test_backoff_and_switch, test_damaged_file,
               test_handle_post_shapes, test_install_routes):
        fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
