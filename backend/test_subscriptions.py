"""test_subscriptions.py - the owner's subscription list (2026-12-26;
backend/jarvis_subscriptions.py).

    python3 backend/test_subscriptions.py

What it proves, with a REAL scheduler (its own SQLite file, a still clock, no
thread, no real gate) and a REAL list file in a temporary folder:

  - the sentences go through the chat fast path (`jarvis_quick`) with no model,
    and the answers are marked private;
  - adding one keeps its name, price, period, date, website and cancel note,
    and makes ONE ordinary repeating reminder with NO card, days ahead;
  - the reminder says the name and the day and NEVER the price;
  - the rule lands before the renewal for weekly, monthly, every-N-months,
    yearly and far-ahead first renewals, and a plan that ends gets one one-off
    reminder;
  - changing, cancelling and removing move or drop that reminder;
  - a failed sign-in is filed as one of a fixed set of reasons, so nothing the
    sentence says can be written down;
  - a sentence about something not on the list is left for whoever had it
    before, and an empty list leaves "what subscriptions do I have" to the
    bank-file finder.
"""
from __future__ import annotations

import datetime as _dt
import os
import sqlite3
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_subscriptions.py", "jarvis_schedule.py", "jarvis_quick.py",
                "jarvis_backup.py")

import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402
import jarvis_subscriptions as B  # noqa: E402

PASSED, FAILED = [], []
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-subscriptions-"))

#: A Saturday, at noon, on this PC's own clock.
NOW = _dt.datetime(2026, 12, 26, 12, 0).timestamp()
TODAY = _dt.date(2026, 12, 26)


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class World:
    """One empty list and one real scheduler."""

    def __init__(self):
        n = len(os.listdir(_TMP))
        self.cards = []
        os.environ["JARVIS_SUBSCRIPTIONS_DB"] = str(_TMP / f"subs-{n}.db")
        self.path = _TMP / f"sched-{n}.db"
        self.sched = S.Scheduler(self.path, clock=lambda: NOW,
                                 gate=lambda *a, **k: self.cards.append(a),
                                 tier_of=lambda a: "ask", spawn=lambda fn: fn(),
                                 publish=lambda k, d: None)

    def say(self, text):
        """(intent name or None, reply, private)."""
        got = Q.match(text, now=NOW)
        if got is None or got.name != "subscriptions":
            return (got.name if got else None), "", False
        res = Q.run(got, self.sched, NOW)
        return got.name, res.reply, res.private

    def jobs(self):
        c = sqlite3.connect(self.path)
        try:
            rows = c.execute("SELECT kind, text, due, state, rule FROM jobs").fetchall()
        finally:
            c.close()
        return [{"kind": r[0], "text": r[1], "day": _dt.date.fromtimestamp(r[2]),
                 "state": r[3], "rule": r[4]} for r in rows if r[3] == "active"]


def t_add_keeps_everything_and_reminds():
    w = World()
    name, reply, private = w.say("Add my Gym subscription, £30 monthly, renews 12 January, "
                                 "website https://www.gym.example/login, to cancel: ring "
                                 "the front desk before 5")
    check("the add sentence is answered by the list, not the reminder-sound phrase",
          name == "subscriptions", f"{name!r}")
    check("...and marked private", private)
    sub = B.find("gym")
    check("name, price, currency, period and date are kept",
          sub and (sub["name"], sub["cents"], sub["currency"], sub["every"], sub["anchor"])
          == ("Gym", 3000, "GBP", "month", "2027-01-12"), repr(sub))
    check("the website is kept as a bare host and the note as said",
          sub and sub["website"] == "gym.example"
          and sub["cancel"] == "ring the front desk before 5", repr(sub))
    jobs = w.jobs()
    check("one repeating reminder, three days ahead, and no card",
          len(jobs) == 1 and jobs[0]["kind"] == "reminder" and jobs[0]["rule"]
          and jobs[0]["day"] == _dt.date(2027, 1, 9) and not w.cards, repr(jobs))
    check("the reminder names it and the day, never the price",
          jobs[0]["text"].startswith("Gym renews on the 12th.") and "30" not in jobs[0]["text"],
          jobs[0]["text"])
    check("the answer says when", "9 January 2027, 3 days before it renews" in reply, reply)
    _, again, _ = w.say("add a subscription: Gym £10 a month")
    check("the same name is not added twice", "already on your list" in again
          and len(B.list_all()) == 1, again)


def t_periods_and_reminder_days():
    cases = (
        ("Netflix, £10.99 a month, renews on the 5th", ("month", 1, "2027-01-05"),
         _dt.date(2027, 1, 2)),
        ("Spotify, 11.99 per month, renews 2 January", ("month", 1, "2027-01-02"),
         _dt.date(2026, 12, 27)),
        ("Paper $4 a week renews Friday", ("week", 1, "2027-01-01"), _dt.date(2026, 12, 29)),
        ("Box £12 every 2 weeks renews 15 January", ("week", 2, "2027-01-15"),
         _dt.date(2027, 1, 12)),
        ("Water £60 quarterly renews 10 February", ("month", 3, "2027-02-10"),
         _dt.date(2027, 2, 7)),
        ("Domain €15 a year renews 14 March", ("year", 1, "2027-03-14"),
         _dt.date(2027, 3, 11)),
        ("Vpn £79 every 2 years renews 14 March 2027", ("year", 2, "2027-03-14"),
         _dt.date(2027, 3, 11)),
        ("Trial £8 a month renews 20 March", ("month", 1, "2027-03-20"),
         _dt.date(2027, 3, 17)),
    )
    for said, want, first in cases:
        w = World()
        w.say("add a subscription: " + said)
        subs = B.list_all()
        got = subs and (subs[0]["every"], subs[0]["n"], subs[0]["anchor"])
        jobs = w.jobs()
        check(f"period and date: {said}", got == want, f"{got!r}")
        check(f"first reminder is before the first renewal: {said}",
              len(jobs) == 1 and jobs[0]["day"] == first,
              repr([j["day"] for j in jobs]))
    w = World()
    _, reply, _ = w.say("track a subscription to Adobe, 239.88 dollars a year, renews on "
                        "1 January and remind me 7 days before")
    jobs = w.jobs()
    check("a renewal closer than the lead is said, not silently skipped",
          "1 January 2027 is too soon for a reminder" in reply
          and jobs and jobs[0]["day"] == _dt.date(2027, 12, 25), reply)


def t_a_plan_that_ends():
    w = World()
    w.say("add a subscription: Disney+ £4.99/month, ends 3 February")
    sub = B.find("Disney+")
    jobs = w.jobs()
    check("an end date keeps the price's period and reminds once before it",
          sub and (sub["every"], sub["ends"], sub["anchor"]) == ("month", "2027-02-03", "")
          and len(jobs) == 1 and jobs[0]["rule"] is None
          and jobs[0]["day"] == _dt.date(2027, 1, 31), f"{sub!r} {jobs!r}")
    check("...saying it ends", jobs[0]["text"] == "Disney+ ends on 3 February.", jobs[0]["text"])


def t_month_ends_keep_their_day():
    sub = {"anchor": "2027-01-31", "every": "month", "n": 1}
    check("31 January's next is 28 February",
          B.next_renewal(sub, _dt.date(2027, 2, 1)) == _dt.date(2027, 2, 28))
    check("...and then 31 March, not 28 March",
          B.next_renewal(sub, _dt.date(2027, 3, 1)) == _dt.date(2027, 3, 31))


def t_list_totals_and_questions():
    w = World()
    name, _, _ = w.say("what subscriptions do I have")
    check("an empty list leaves the question to the bank-file finder",
          name != "subscriptions", repr(name))
    w.say("add a subscription: Netflix £10.99 a month renews on the 5th")
    w.say("add a subscription: Domain £24 a year renews 14 March")
    _, reply, private = w.say("what do my subscriptions cost")
    check("both are listed, with exact totals",
          "Domain: £24.00 a year, renews 14 March 2027" in reply
          and "About £12.99 a month, £155.88 a year." in reply and private, reply)
    _, when, _ = w.say("what's my netflix renewal date")
    check("when it renews", when.startswith("Netflix renews on 5 January 2027"), when)


def t_change_cancel_remove():
    w = World()
    w.say("add a subscription: Netflix £10.99 a month renews on the 5th")
    before = w.jobs()
    w.say("Netflix is now £12.99")
    check("a new price keeps the same reminder",
          B.find("netflix")["cents"] == 1299 and w.jobs() == before)
    w.say("my Netflix subscription renews on 20 January")
    jobs = w.jobs()
    check("a new date moves the reminder",
          len(jobs) == 1 and jobs[0]["day"] == _dt.date(2027, 1, 17), repr(jobs))
    w.say("remind me 7 days before Netflix renews")
    check("a new lead moves it too", w.jobs()[0]["day"] == _dt.date(2027, 1, 13),
          repr(w.jobs()))
    _, bad, _ = w.say("my Netflix subscription renews on 31 February")
    check("a date that is not a day changes nothing",
          "could not read" in bad and B.find("netflix")["anchor"] == "2027-01-20", bad)
    _, reply, _ = w.say("I cancelled Netflix")
    check("cancelled: kept on the list, reminder gone, and nothing claimed about the company",
          B.find("netflix", cancelled=True)["status"] == "cancelled" and not w.jobs()
          and "did not contact the company" in reply, reply)
    w.say("remove the Netflix subscription")
    check("removed", B.list_all(cancelled=True) == [])


def t_other_sentences_are_left_alone():
    w = World()
    w.say("add a subscription: Netflix £10.99 a month")
    for said in ("I cancelled the dentist", "cancel my netflix subscription",
                 "how do I cancel Netflix", "remove the milk from my shopping list",
                 "I couldn't sign in to the bank", "remind me to call mum at 5",
                 "add dentist to my calendar friday at 3", "Spotify is now £12"):
        name, _, _ = w.say(said)
        check(f"left alone: {said}", name != "subscriptions", repr(name))


def t_sentences_that_belong_elsewhere_and_long_ones():
    w = World()
    for said in ("add a subscription box to my shopping list",
                 "add my gym subscription renewal to my calendar on Friday",
                 "add a reminder about my subscription"):
        name, _, _ = w.say(said)
        check(f"not taken as adding one: {said}", name != "subscriptions", repr(name))
    res = Q.answer("add a subscription: Netflix, £10.99 a month, renews on 5 January and "
                   "remind me 7 days before", sched=w.sched, now=NOW)
    check("one long sentence with 'and remind me' is not split in two",
          res is not None and res.intent == "subscriptions" and B.find("netflix")["lead"] == 7,
          repr(res and (res.intent, res.reply)))
    w.say("add a subscription: Hosting £1,200 a year, renews 3 May")
    check("a price with a thousands comma is read whole",
          B.find("hosting")["cents"] == 120000, repr(B.find("hosting")))
    w.say("add a subscription: Cloud 1,250.50 dollars a year")
    check("...with pence too", B.find("cloud")["cents"] == 125050, repr(B.find("cloud")))


def t_cancel_note():
    w = World()
    w.say("add a subscription: Netflix £10.99 a month")
    w.say("note on my Netflix subscription: cancel from the account page")
    _, reply, _ = w.say("how do I cancel Netflix")
    check("the owner's own note answers how to cancel",
          reply == "Your note on cancelling Netflix: cancel from the account page.", reply)


def t_sign_in_notes_hold_no_words():
    w = World()
    w.say("add a subscription: Netflix £10.99 a month, website netflix.com")
    _, reply, _ = w.say("I couldn't sign in to Netflix because the password Hunter2!x was wrong")
    check("a failed sign-in is noted with a fixed reason",
          "the password was refused" in reply and "Hunter2" not in reply, reply)
    raw = Path(os.environ["JARVIS_SUBSCRIPTIONS_DB"]).read_bytes()
    check("...and nothing from the sentence reaches the file", b"Hunter2" not in raw)
    _, asked, _ = w.say("did the Netflix sign-in work")
    check("...and it is remembered", asked.startswith("Sign-in failed on 26 December"), asked)
    got = B.record_signin("https://www.netflix.com/login", True, now=NOW)
    check("another part of Atlas can file a success by website",
          got and got["signin_ok"] == 1 and got["signin_why"] == "")
    got = B.record_signin("netflix", False, "password is abc123", now=NOW)
    check("...and cannot write its own words as a reason", got["signin_why"] == "other")
    check("an unknown site files nothing", B.record_signin("nowhere.example", True) is None)


def t_backed_up():
    import jarvis_backup
    check("the list is in the encrypted backup", "subscriptions.db" in jarvis_backup.SOURCE_DBS)


def t_spoken_words_as_live_hears_them():
    w = World()
    w.say("add a subscription to Netflix 10 pounds 99 a month renewing on the third")
    sub = B.find("Netflix")
    check("pounds and pence said as two numbers", sub and sub["cents"] == 1099, sub)
    check("a day of the month said as a word", sub and sub["anchor"] == "2027-01-03", sub)


def t_things_that_can_be_changed_by_saying():
    w = World()
    w.say("add a subscription: Netflix, £10.99 a month, renews on the 20th")
    w.say("change the price of Netflix to 12")
    check("the price changes with a bare number", B.find("Netflix")["cents"] == 1200, B.find("Netflix"))
    w.say("change the Netflix renewal date to 3 May")
    check("the renewal date changes", B.find("Netflix")["anchor"] == "2027-05-03", B.find("Netflix"))
    _n, said, _p = w.say("stop reminding me about Netflix")
    check("its reminder can be turned off", not w.jobs() and "Turned off" in said, (said, w.jobs()))
    _n, said, _p = w.say("show my Netflix subscription")
    check("and it says so", "reminder for it is off" in said, said)
    w.say("remind me about Netflix renewal again")
    check("and on again", len(w.jobs()) == 1 and B.find("Netflix")["lead"] == 3, w.jobs())
    _n, said, _p = w.say("remind me 5 days before subscriptions renew")
    check("one setting moves every reminder", B.find("Netflix")["lead"] == 5 and "5 days" in said, said)
    w.say("add a subscription: Gym, £30 a month, renews on the 9th")
    check("and new ones use it", B.find("Gym")["lead"] == 5, B.find("Gym"))
    w.say("rename my Netflix subscription to Netflix Premium")
    check("a name can be changed, and its reminder says the new one",
          B.find("Netflix Premium") is not None
          and any("Netflix Premium" in j["text"] for j in w.jobs()), w.jobs())
    w.say("add a cancel note on Gym saying ring the desk")
    check("a note needs no punctuation", B.find("Gym")["cancel"] == "ring the desk", B.find("Gym"))
    for other in ("remind me about Gym tomorrow", "rename my holiday photos to Spain",
                  "stop reminding me about the dentist"):
        name, _said, _p = w.say(other)
        check(f"left alone: {other}", name != "subscriptions", name)


def main() -> int:
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            try:
                fn()
            except Exception:                                   # noqa: BLE001
                FAILED.append(name)
                print(f"FAIL  {name} raised\n{traceback.format_exc()}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
