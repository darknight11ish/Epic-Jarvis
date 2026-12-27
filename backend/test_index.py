"""The search copy of email, calendar and texts (jarvis_index.py, 2026-12-27).

No mailbox, phone or calendar: a pretend one stands in for each.
"""
import tempfile
import time
from pathlib import Path

import _where  # noqa: F401

import jarvis_index as I
import jarvis_reading_log as RL
import jarvis_texts as TX

PASSED = FAILED = 0


def check(name, ok, got=None):
    global PASSED, FAILED
    if ok:
        PASSED += 1
        print(f"ok    {name}")
    else:
        FAILED += 1
        print(f"FAIL  {name}" + (f"  [{got}]" if got is not None else ""))


NOW = time.time()
tmp = Path(tempfile.mkdtemp())
SET = tmp / "search-index.json"
LOG = RL.Log(tmp / "reading-log.db", key_provider=lambda: b"k" * 32)
RL.load = (lambda real: lambda path=None: real(path or tmp / "reading.json"))(RL.load)
TX.load = lambda *a, **k: {"skip": ["Alex"], "note": ""}


class Verdict:
    allowed, tier, outcome = True, "ask", "approved"


def on(source):
    I.set_enabled(source, True, gate=lambda *a: Verdict(), tier_of=lambda a: "ask", path=SET,
                  spawn=False)


# -- the switch ------------------------------------------------------------------
check("off to start", not any(I.enabled(s, SET) for s in (I.MAIL, I.CALENDAR, I.TEXTS)))


class No:
    allowed, tier, outcome = False, "ask", "denied"


I.set_enabled(I.MAIL, True, gate=lambda *a: No(), tier_of=lambda a: "ask", path=SET, spawn=False)
check("a no leaves it off", not I.enabled(I.MAIL, SET))
got = I.set_enabled(I.MAIL, True, gate=lambda *a: Verdict(), tier_of=lambda a: "auto", path=SET,
                    spawn=False)
check("it is never turned on unless the setting is ask", not got["ok"] and not I.enabled(I.MAIL, SET))
on(I.MAIL)
check("a yes turns it on", I.enabled(I.MAIL, SET))
I.set_enabled(I.MAIL, False, path=SET)
check("off is at once", not I.enabled(I.MAIL, SET))
on(I.MAIL)


# -- cleaning ----------------------------------------------------------------------
got = I.clean("Your code is 482193. Card 4111 1111 1111 1111. See the dentist Monday.", "your code")
check("codes and card numbers are hidden, the rest kept",
      "482193" not in got and "4111 1111" not in got and "dentist" in got, got)
html = ("From: Dr <d@x.com>\r\nSubject: Visit\r\nDate: Mon, 6 Dec 2026 09:00:00 +0000\r\n"
        "Content-Type: text/html; charset=utf-8\r\n\r\n"
        "<style>p{}</style><p>Your <b>dentist</b> visit is moved</p><script>x()</script>")
m = I.read_message(html.encode())
check("an HTML-only email keeps its words, not its tags or scripts",
      "dentist visit is moved" in m["text"] and "<" not in m["text"] and "x()" not in m["text"], m)


# -- email: only what is new, deleted ones leave ------------------------------------
class Box:
    validity = "1"

    def __init__(self, mail):
        self.mail, self.fetched = mail, []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def uids(self, since=""):
        return list(self.mail)

    def fetch_full(self, uid, limit):
        self.fetched.append(uid)
        sender, subject, body = self.mail[uid]
        return (f"From: {sender}\r\nSubject: {subject}\r\nDate: Mon, 6 Dec 2026 09:00:00 +0000\r\n"
                f"\r\n{body}").encode()


mail = {"1": ("Dentist <d@x.com>", "Your visit", "The appointment moved to Friday."),
        "2": ("Shop <news@shop.com>", "Sale", "Shoes are cheap."),
        "3": ("Mum <m@x.com>", "Dinner", "Dinner on Sunday?")}


def look(box):
    return I.run_mail(log=LOG, box=lambda: box, path=SET, tier_of=lambda a: "auto",
                      gate=lambda *a: Verdict(), now=NOW)


b = Box(mail)
got = look(b)
check("the first look copies every message", got["read"] == 3 and sorted(b.fetched) == ["1", "2", "3"], got)
b = Box(mail)
look(b)
check("a second look reads nothing again", b.fetched == [], b.fetched)
mail["4"] = ("Lease <l@x.com>", "Lease", "Please sign the lease.")
del mail["2"]
b = Box(mail)
got = look(b)
check("only the new one is read, and the deleted one leaves",
      b.fetched == ["4"] and got["removed"] == 1 and LOG.count(I.MAIL) == 3, (b.fetched, got))
found = I.matches(I.MAIL, "appointment", log=LOG)
check("a topic is found", [e.extra["subject"] for e in found] == ["Your visit"], found)
check("a deleted one is not found", I.matches(I.MAIL, "shoes", log=LOG) == [])
check("by sender too", [e.extra["subject"] for e in I.matches(I.MAIL, "dinner", "Mum", log=LOG)] == ["Dinner"])
said = I.answer("find emails about the lease", log=LOG, path=SET, now=NOW)
check("asking answers from the copy and marks it as outside text",
      said is not None and said[1] is True and "Please sign the lease" in said[0]
      and "Copy last updated" in said[0], said)
I.set_enabled(I.MAIL, False, path=SET)
check("with it off the sentence is left to the live tools",
      I.answer("find emails about the lease", log=LOG, path=SET) is None)


# -- calendar ------------------------------------------------------------------------
on(I.CALENDAR)
events = [{"key": "atlas:1:2027-01-02", "title": "Dentist", "start": "2027-01-02 10:00", "where": "Main St",
           "notes": ""},
          {"key": "atlas:2:2027-01-05", "title": "Swim", "start": "2027-01-05", "where": "", "notes": ""}]


def cal(complete=True):
    return I.run_calendar(log=LOG, events=lambda: (events, complete), path=SET, now=NOW)


check("first look copies the events", cal()["read"] == 2)
check("nothing changed, nothing read", cal()["read"] == 0)
events[0]["start"] = "2027-01-03 09:00"
got = cal()
check("a changed event is read again, alone", got["read"] == 1, got)
del events[1]
got = cal(complete=False)
check("a calendar that could not be read removes nothing", got["removed"] == 0 and LOG.count(I.CALENDAR) == 2)
got = cal()
check("a deleted event leaves the copy", got["removed"] == 1 and LOG.count(I.CALENDAR) == 1, got)
said = I.answer("search my calendar for dentist", log=LOG, path=SET, now=NOW)
check("the calendar answers", said is not None and "2027-01-03" in said[0], said)


# -- texts -----------------------------------------------------------------------------
on(I.TEXTS)
phone = [{"from": "Mum", "number": "+15550001", "body": "Bring the lease papers", "at": 100.0 + i, "out": False}
         for i in range(1)]
phone += [{"from": "Alex", "number": "+15550002", "body": "secret lease", "at": 101.0, "out": False}]
phone += [{"from": "Sam", "number": "+15550003", "body": f"note {i}", "at": 200.0 + i, "out": False}
          for i in range(40)]
asked = []


def fetcher(*, since=0.0, oldest=False, **_):
    asked.append(since)
    rows = sorted((r for r in phone if r["at"] > since), key=lambda r: r["at"])[:TX.MAX_MESSAGES]
    return {"ok": True, "messages": rows, "oldest": oldest}


def texts():
    return I.run_texts(log=LOG, fetcher=fetcher, path=SET, now=NOW)


got = texts()
check("every text comes, in batches, skipped people left out", got["read"] == 41 and LOG.count(I.TEXTS) == 41,
      (got, asked))
asked.clear()
check("a second look asks only for newer ones", texts()["read"] == 0 and asked == [239.0], asked)
phone.append({"from": "Sam", "number": "+15550003", "body": "lease is signed", "at": 500.0, "out": False})
check("a new text is added", texts()["read"] == 1)
said = I.answer("find texts about the lease", log=LOG, path=SET, now=NOW)
check("texts answer from the copy, skipped people left out",
      said is not None and "lease papers" in said[0] and "secret" not in said[0] and said[1] is True, said)
old = I.run_texts(log=LOG, fetcher=lambda **k: {"ok": True, "messages": [], "oldest": False}, path=SET)
check("an older phone app is said plainly", "Update Atlas" in old["note"], old)
I.set_enabled(I.TEXTS, False, path=SET)
check("with texts off, the phone search is used as before",
      I.answer("find texts about the lease", log=LOG, path=SET) is None)


# -- what you can say ------------------------------------------------------------------
for s, want in (("turn on email search", ("set", (I.MAIL, True))),
                ("turn off the calendar index", ("set", (I.CALENDAR, False))),
                ("search my emails for dinner", ("find", (I.MAIL, "dinner", ""))),
                ("any emails from Mum about the party?", ("find", (I.MAIL, "the party", "Mum")))):
    check(f"understood: {s}", I.parse(s) == want, I.parse(s))
for s in ("read my emails", "find emails about the", "turn on the lights"):
    check(f"not for the copy: {s}", I.parse(s) is None, I.parse(s))
check("the reading log knows all three, off", all(s in RL.SOURCES for s in (I.MAIL, I.CALENDAR, I.TEXTS)))

print(f"\n{PASSED} passed, {FAILED} failed")
raise SystemExit(1 if FAILED else 0)
