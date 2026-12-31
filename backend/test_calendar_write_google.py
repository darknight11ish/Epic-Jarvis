#!/usr/bin/env python3
"""The calendar chat tool on Google Calendar (2026-12-26).

    python3 backend/test_calendar_write_google.py

Google is a stand-in: nothing leaves this machine. The write itself goes
through jarvis_google_calendar's own functions, so their refusals are real.
"""
from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
_CFG = tempfile.TemporaryDirectory(prefix="jarvis-gtool-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name
os.environ["JARVIS_CALENDAR_NO_REMINDERS"] = "1"
os.environ["TZ"] = "America/Los_Angeles"
if hasattr(time, "tzset"):
    time.tzset()

import jarvis_agent as AG  # noqa: E402
import jarvis_google_calendar as G  # noqa: E402
import jarvis_local_calendar as LC  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-gtool-"))
SENT: list = []
EVENTS: list = []

YES = types.SimpleNamespace(allowed=True, tier="ask", outcome="approved")
NO = types.SimpleNamespace(allowed=False, tier="ask", outcome="denied")


def _transport(method, url, body, headers):
    if method == "GET":
        return 200, {"items": list(EVENTS)}
    SENT.append((method, url.rsplit("/", 1)[-1], body))
    return 200, dict(body, id="new1")


G.mode = lambda: "google"
G.refresh_token_present = lambda: True
G.access_token = lambda **_: "token"
G._TRANSPORT = _transport
G._tier_of = lambda action: "ask"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def world(name, preferred=None):
    os.environ["JARVIS_CALENDAR_DB"] = str(TMP / f"{name}.db")
    os.environ["JARVIS_CALENDAR_SETTINGS"] = str(TMP / f"{name}.json")
    SENT.clear()
    EVENTS[:] = [{"id": "g1", "summary": "Dentist",
                  "start": {"dateTime": "2026-12-17T15:00:00-08:00"},
                  "end": {"dateTime": "2026-12-17T16:00:00-08:00"}}]
    if preferred:
        LC.set_preferred(preferred)
    return S.wall_to_epoch(2026, 12, 12, 10, 41)


def plan(now, **args):
    return Q.calendar_write_plan(args, now=now)


def t_add():
    now = world("add")
    state, card = plan(now, do="add", calendar="google", title="Haircut",
                       date="2026-12-18", time="14:00")
    check("a Google add is planned, and the card says it goes to Google",
          state.get("calendar") == "google" and "sent to Google" in card
          and "Haircut" in card and "14:00 to 15:00" in card, (state, card))
    check("... and nothing is sent yet", SENT == [] and LC._all_rows() == [], SENT)
    out = Q.calendar_write_run(state, now=now, verdict=YES)
    check("after the yes it is sent once", out.get("ok") is True and len(SENT) == 1
          and SENT[0][0] == "POST", (out, SENT))
    check("... with that day's own offset",
          SENT[0][2]["start"] == {"dateTime": "2026-12-18T14:00:00-08:00"}, SENT)
    SENT.clear()
    out = Q.calendar_write_run(state, now=now, verdict=NO)
    check("a no sends nothing", out.get("ok") is False and SENT == [], (out, SENT))
    state, _ = plan(now, do="add", calendar="google", title="Trip", date="2026-12-18",
                    end_date="2026-12-19")
    check("an all-day Google event ends the day after its last",
          state["fields"]["start"] == "2026-12-18" and state["fields"]["end"] == "2026-12-20",
          state)


def t_change_and_remove():
    now = world("change")
    state, card = plan(now, do="change", calendar="google", title="dentist", time="16:30")
    check("a change shows before and after",
          "15:00 to 16:00" in card and "16:30 to 17:30" in card, card)
    out = Q.calendar_write_run(state, now=now, verdict=YES)
    check("... and patches that one event", out.get("ok") is True and SENT[0][:2] == ("PATCH", "g1"),
          (out, SENT))
    check("... and leaves the title and place alone, however long they are",
          "summary" not in SENT[0][2] and "location" not in SENT[0][2], SENT)
    SENT.clear()
    state, card = plan(now, do="remove", calendar="google", title="dentist")
    check("a removal is asked first", state.get("do") == "remove"
          and "Remove this event from your Google Calendar?" in card and SENT == [], card)
    EVENTS[0]["start"] = {"dateTime": "2026-12-17T09:00:00-08:00"}
    out = Q.calendar_write_run(state, now=now, verdict=YES)
    check("an event that changed while the card waited is left alone",
          out.get("ok") is False and SENT == [], (out, SENT))


def t_lockdown():
    """Lockdown stops the read; an add still asks on its card (2026-12-30)."""
    now = world("lockdown")
    real, gets = G.lockdown_on, []
    was = G._TRANSPORT

    def counting(method, url, body, headers):
        if method == "GET":
            gets.append(url)
        return was(method, url, body, headers)

    G.lockdown_on, G._TRANSPORT = (lambda: True), counting
    try:
        state, card = plan(now, do="change", calendar="google", title="dentist", time="16:30")
        check("Lockdown: a change cannot read the event, and says why",
              "Lockdown is on" in state.get("problem", "") and gets == [] and SENT == [],
              (state, gets))
        state, card = plan(now, do="add", calendar="google", title="Haircut",
                           date="2026-12-18", time="14:00")
        check("... an add is still put on a card, with nothing read",
              state.get("calendar") == "google" and "sent to Google" in card
              and gets == [] and SENT == [], (state, card, gets))
        out = Q.calendar_write_run(state, now=now, verdict=NO)
        check("... and without a yes nothing is sent", not out.get("ok") and SENT == [], out)
    finally:
        G.lockdown_on, G._TRANSPORT = real, was


def t_which_calendar():
    now = world("which")
    state, _ = plan(now, do="add", title="Walk", date="2026-12-18", time="09:00")
    check("unsaid, with no preference: the Atlas calendar", state.get("calendar") is None, state)
    state, _ = plan(now, do="remove", title="dentist")
    check("... and an event only Google has is found there",
          state.get("calendar") == "google", state)
    now = world("pref", preferred="google")
    state, _ = plan(now, do="add", title="Walk", date="2026-12-18", time="09:00")
    check("unsaid, preferring Google: Google", state.get("calendar") == "google", state)
    LC.handle_add({"title": "Yoga", "date": "2026-12-18", "time": "08:00"})
    state, _ = plan(now, do="remove", title="yoga")
    check("... and one only Atlas has is still found",
          state.get("do") == "remove" and state.get("calendar") is None, state)


def t_refusals():
    now = world("refuse")
    for name, args in (("a repeat", dict(do="add", calendar="google", title="x",
                                         date="2026-12-18", repeat="weekly")),
                       ("an unknown event", dict(do="remove", calendar="google", title="nothing")),
                       ("a past time", dict(do="add", calendar="google", title="x",
                                            date="2026-12-01", time="09:00"))):
        state, _ = plan(now, **args)
        check(f"{name}: no card", bool(state.get("problem")), state)
    real = G.refresh_token_present
    G.refresh_token_present = lambda: False
    try:
        state, _ = plan(now, do="add", calendar="google", title="x", date="2026-12-18")
        check("not signed in: said, no card", "sign-in" in state.get("problem", ""), state)
    finally:
        G.refresh_token_present = real


class Verdict:
    def __init__(self, allowed=True, tier="ask", outcome="approved"):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome
        self.reason, self.seconds_waited = "", 0.0


class Out:
    gone = False

    def set_status(self, status):
        pass

    def card_answered(self, verdict):
        return None


def drive(args, verdict):
    asked, convo, steps = [], [], []

    def gate(action, detail, prompt):
        asked.append((action, (detail or {}).get("text", "")))
        return verdict

    AG._one_call({"id": "1", "function": {"name": "calendar_write",
                                          "arguments": json.dumps(args)}},
                 ["calendar_write"], convo, steps, gate, None, Out(),
                 lambda *a, **k: None, watch=AG._TurnWatch())
    return asked, json.loads(convo[0]["content"]) if convo else {}


def t_through_the_agent_one_card():
    world("agent")
    later = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
    args = {"do": "add", "calendar": "google", "title": "Haircut", "date": later,
            "time": "14:00"}
    asked, sent = drive(args, Verdict())
    check("one card only, under Google's own action name",
          [a for a, _t in asked] == ["google_calendar_write"], asked)
    check("... showing the Google words", asked and "Google Calendar" in asked[0][1], asked)
    check("... and after the yes it went to Google once",
          sent.get("ok") is True and [s[0] for s in SENT] == ["POST"], (sent, SENT))
    SENT.clear()
    asked, sent = drive(args, Verdict(False, "ask", "denied"))
    check("a no sends nothing", SENT == [] and not sent.get("ok"), (sent, SENT))
    asked, sent = drive(args, Verdict(True, "auto", "auto"))
    check("a yes that no person gave sends nothing", SENT == [] and not sent.get("ok"),
          (sent, SENT))


def main() -> int:
    for t in (t_add, t_change_and_remove, t_lockdown, t_which_calendar, t_refusals,
              t_through_the_agent_one_card):
        try:
            t()
        except Exception as exc:                            # noqa: BLE001
            check(f"{t.__name__} ran", False, f"{type(exc).__name__}: {exc}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
