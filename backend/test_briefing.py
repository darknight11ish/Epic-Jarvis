"""test_briefing.py - the morning briefing, and the back-off for offers.

    python3 backend/test_briefing.py

The owner's decisions of 2026-09-25 (CLAUDE.md; docs/JARVIS-API.md section
22): ONE scheduler, reused for the briefing; anything that repeats asks once
with the scheduler's card, a one-off needs none; each run only READS; rule
1 - email, files and memory stay on this PC, so the briefing is put
together in code, never by a model.

What it proves, with a hand-moved clock, real SQLite files in a temporary
folder, and every socket made to fail:
  - the briefing is a kind of job on the one scheduler: a repeat raises ONE
    schedule_repeat card that lists the next three times and says what each
    run reads; the same repeat twice is refused; a one-off raises none;
  - when it goes off it is put together WITHOUT any model, kept in memory
    only, and rung "ready" after "fired" - the events carry ids and the kind
    only, and no briefing line reaches any file;
  - what is in it: today's calendar (only when set up, and only when the
    gate lets the read run without a person - tier "ask" leaves it out and
    raises no card), today's alarms, reminders and timers, the to-do list,
    the approval count, and the unread-email COUNT only (only when email is
    set up); weather and news say they are not available;
  - a slow calendar is left out at the deadline; a missed run says it is
    late;
  - "brief me now", "brief me every weekday at 7", "stop my briefing" and
    near misses, answered without the model, only for the owner's own words;
    a briefing answer is private and marks the calendar as read;
  - the back-off: at most three offers waiting, none within two minutes of a
    chat message, each "no" quiet for 1, then 7, then 30 days by a stable
    fingerprint, a "yes" wipes it; it approves and acts on nothing, and the
    owner's own requests never consult it;
  - it is applied to the overnight-tidy card ("not now" is a real answer
    now) and to the skill offer (it waits for the owner to stop chatting);
  - briefing.patch applies to what the earlier patches wrote, reverses, and
    its blocks run.

Every check fails on the code before this change: jarvis_briefing.py,
jarvis_backoff.py and briefing.patch did not exist. No pytest, no network,
no model.
"""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-briefing-"))
# Before anything imports jarvis_framework: its CONFIG_DIR is read once.
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_SCHEDULE_DB"] = str(_TMP / "schedule.db")
os.environ["JARVIS_BACKOFF_FILE"] = str(_TMP / "config" / "backoff.json")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_briefing.py", "jarvis_backoff.py", "jarvis_schedule.py",
                "jarvis_quick.py", "jarvis_email.py", "jarvis_calendar.py",
                "jarvis_skill_discovery.py", "rebuilt/jarvis_sleep.py", "jarvis_news.py")

if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

import jarvis_schedule as S  # noqa: E402
import jarvis_briefing as B  # noqa: E402
import jarvis_backoff as BO  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_news as NW  # noqa: E402
import _stack  # noqa: E402

PASSED, FAILED = [], []
SKIPPED = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    """A check this machine cannot run: printed as `skip`, counted on its own,
    never as a pass. (It used to be check("SKIP - ...", True) - a condition of
    the constant True, so it printed as a pass and was counted as one.)"""
    SKIPPED.append(why)
    print(f"skip  {why}")


class Clock:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        return self.t


class Verdict:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome


def use_tz(name):
    if not hasattr(time, "tzset"):
        return False
    os.environ["TZ"] = name
    time.tzset()
    return True


def local(y, mo, d, hh, mm):
    return S.wall_to_epoch(y, mo, d, hh, mm)


class World:
    """A scheduler with a hand-moved clock, a gate that records, the bus
    captured - and briefing deps that open no socket."""

    def __init__(self, t, *, answer="approved", tier="ask", name="w"):
        self.clock = Clock(t)
        self.events, self.cards, self.reads = [], [], []
        self.answer, self.tier = answer, tier
        path = _TMP / f"{name}-{len(os.listdir(_TMP))}.db"
        self.s = S.Scheduler(path, clock=self.clock, gate=self.gate, tier_of=lambda a: self.tier,
                             spawn=lambda fn: fn(), publish=lambda k, d: self.events.append((k, d)))

    def gate(self, action, detail, prompt):
        self.cards.append((action, detail, prompt))
        if self.answer == "approved":
            return Verdict(True, "ask", "approved")
        return Verdict(False, "ask", self.answer)


ICS = """<?xml version="1.0" encoding="utf-8"?>
<D:multistatus xmlns:D="DAV:" xmlns:C="urn:ietf:params:xml:ns:caldav">
{blocks}
</D:multistatus>"""
BLOCK = """  <D:response><D:propstat><D:prop><C:calendar-data>BEGIN:VCALENDAR
BEGIN:VEVENT
UID:{uid}
SUMMARY:{summary}
DTSTART{param}:{start}
{extra}END:VEVENT
END:VCALENDAR</C:calendar-data></D:prop></D:propstat></D:response>"""


def calendar_xml(*events):
    return ICS.format(blocks="\n".join(
        BLOCK.format(uid=f"e{i}", summary=e[0], param=e[1], start=e[2], extra=e[3] if len(e) > 3
                     else "") for i, e in enumerate(events)))


#: The calendar and the mail server "set up" - the same variables
#: jarvis_calendar.py and jarvis_email.py read. Nothing is ever dialled: the
#: reads are injected, and NoSockets below makes any socket fail.
os.environ["JARVIS_CALDAV_URL"] = "https://cal.example.com/dav/"
os.environ["JARVIS_IMAP_HOST"] = "imap.example.com"
_DEPS = B.Deps


def _unreachable(*a, **k):
    raise ConnectionRefusedError("no network in the tests")


def deps(w=None, *, cal_tier="auto", mail_tier="auto", tools=("calendar_read", "email_check"),
         cal=None, count=None, pending=0, gate=None, deadline=5.0, senders=None,
         senders_on=None, people=None):
    """`senders`: jarvis_email.senders's injected fetch, (p, newest) -> (count,
    [raw From headers]). `senders_on`: the setting; by default on exactly
    when `senders` is given, so the tests written for the count stay about
    the count. `people`: Pillar 16's People line, (events, now) -> section or
    None; by default OFF, so a briefing test never opens the memory store."""
    seen = [] if w is None else w.reads

    def g(action, detail, prompt):
        seen.append(action)
        if gate is not None:
            return gate(action, detail, prompt)
        return Verdict(True, "auto", "auto")
    tiers = {"calendar_read": cal_tier, "email_read": mail_tier}
    # A read a test did not give is made to FAIL, never left to dial the real
    # calendar or mail server (it used to try imap.example.com and
    # cal.example.com in the tests that did not care about them).
    cal = cal if cal is not None else _unreachable
    count = count if count is not None else _unreachable
    return _DEPS(tier_of=lambda a: tiers.get(a, "ask"), gate=g,
                 tools_enabled=lambda: set(tools), pending_count=lambda: pending,
                 calendar_fetch=cal, email_search=count, email_senders=senders,
                 # The People line is Pillar 16's own suite
                 # (test_people_crm.py); a briefing test must never open the
                 # memory store, so it is off here unless a test injects one.
                 people_section=(people if people is not None
                                 else (lambda events, now: None)),
                 senders_on=(senders_on if senders_on is not None
                             else (lambda: senders is not None)),
                 publish=(lambda k, d: w.events.append((k, d))) if w is not None
                 else (lambda k, d: None),
                 deadline=deadline)


class NoSockets:
    """Every way out of this process made to fail, and counted."""

    def __enter__(self):
        self.tried = []
        self.saved = (socket.socket.connect, urllib.request.urlopen,
                      socket.create_connection)

        def refuse(*a, **k):
            self.tried.append(a[:1])
            raise AssertionError("a socket was opened")
        socket.socket.connect = refuse
        urllib.request.urlopen = refuse
        socket.create_connection = refuse
        return self

    def __exit__(self, *exc):
        socket.socket.connect, urllib.request.urlopen, socket.create_connection = self.saved


# --------------------------------------------------------------------------
#   The back-off
# --------------------------------------------------------------------------


def fresh_backoff(t=1_000_000.0, name="bo", mode=lambda: "active"):
    c = Clock(t)
    # The daily cap and the quiet hours (2026-12-12) are proved on their own in
    # test_nudge_limit.py; these checks are about the waiting and "no" rules,
    # so neither may stand in their way here.
    return BO.Backoff(_TMP / f"{name}-{time.monotonic_ns()}.json", clock=c, mode=mode,
                      cap=lambda: 99, quiet=lambda now: False), c


def t_fingerprints_are_stable():
    a = BO.fingerprint("sleep_time_offer")
    check("a fingerprint is the same every time, whatever the case and spacing",
          a == BO.fingerprint("  Sleep_Time_Offer ") and len(a) == 24)
    check("... and differs for a different subject",
          BO.fingerprint("skill_offer", "a>b") != BO.fingerprint("skill_offer", "a>c"))


def t_the_three_rules():
    bo, c = fresh_backoff()
    fp = BO.fingerprint("x")
    check("nothing recorded: it may ask", bo.may_offer(fp) == (True, ""))
    bo.note_conversation()
    c.t += 60
    check("a chat message a minute ago: it waits", bo.may_offer(fp) == (False, "conversation"))
    check("... and says how long", 59 <= bo.quiet_for() <= 61)
    c.t += 61
    check("two minutes after the last message: it may ask", bo.may_offer(fp)[0] is True)
    fps = [BO.fingerprint("x", str(i)) for i in range(4)]
    for f in fps[:BO.MAX_WAITING]:
        bo.opened(f)
    check(f"{BO.MAX_WAITING} offers waiting: a fourth waits its turn",
          bo.may_offer(fps[3]) == (False, "too_many"))
    check("an offer already waiting is not handed out twice",
          bo.may_offer(fps[0]) == (False, "waiting"))
    bo.closed(fps[0])
    check("one answered: the next may be offered", bo.may_offer(fps[3])[0] is True)
    c.t += BO.WAITING_FOR + 1
    check("an offer nobody answered stops holding the others back after a day",
          bo.status()["waiting"] == 0)


def t_quiet_and_standby_hold_offers_for_later():
    """Quiet means "answers, but starts nothing on its own" - the creativity
    audit found offers still turned up in it (2026-09-25)."""
    now = {"mode": "quiet"}
    bo, c = fresh_backoff(name="quiet", mode=lambda: now["mode"])
    fp = BO.fingerprint("sleep_time_offer")
    check("Quiet: no offer, and it says why", bo.may_offer(fp) == (False, "quiet"))
    check("... in plain words", "Quiet or Standby" in BO.REASONS["quiet"])
    now["mode"] = "standby"
    check("Standby: no offer either", bo.may_offer(fp) == (False, "quiet"))
    check("held back is NOT a no: nothing is written, nothing waits",
          not bo.path.exists() and bo.status()["waiting"] == 0 and bo.status()["silenced"] == 0)
    now["mode"] = "active"
    check("back to Active: the same offer may be made", bo.may_offer(fp) == (True, ""))
    def broken():
        raise RuntimeError("jarvis_power could not be read")
    bo2, _ = fresh_backoff(name="unknown", mode=broken)
    check("the mode cannot be read: the offer waits (fails quiet), and says why",
          bo2.may_offer(fp) == (False, "mode_unknown"))
    # The real reading: jarvis_power.current(), which applies quiet hours too.
    import jarvis_power
    saved = jarvis_power.current
    try:
        jarvis_power.current = lambda: "quiet"
        bo3 = BO.Backoff(_TMP / f"real-{time.monotonic_ns()}.json", clock=c)
        check("by default it reads jarvis_power.current()", bo3.may_offer(fp) == (False, "quiet"))
    finally:
        jarvis_power.current = saved
    # The overnight-tidy card waits too, and is offered later the same day.
    import jarvis_sleep as SL
    # The shipped file has the tidy ON since 2026-12-11; these checks are about
    # the OFFER, which only exists while it is off, as on an existing PC.
    import jarvis_framework as _FW
    _keep_fw = _FW.load_framework
    _FW.load_framework = lambda *a, **k: {"memory": {"sleep_time": {"enabled": False}}}
    now["mode"] = "quiet"
    bo4, c4 = fresh_backoff(t=time.time(), name="sleepq", mode=lambda: now["mode"])
    saved_one = BO._ONE
    BO._ONE = bo4
    SL._seen.clear()
    try:
        check("the overnight card in Quiet: not offered", SL.reminder_card() is None)
        check("... and the day is NOT used up by that", SL._seen.get("day") is None)
        now["mode"] = "active"
        card = SL.reminder_card()
        check("Active again: offered the same day",
              card is not None and card["kind"] == "sleep_time_offer")
    finally:
        BO._ONE = saved_one
        SL._seen.clear()
        _FW.load_framework = _keep_fw


def t_a_no_is_heard_for_1_then_7_then_30_days():
    bo, c = fresh_backoff(name="no")
    fp = BO.fingerprint("sleep_time_offer")
    days = []
    for _ in range(4):
        until = bo.declined(fp)
        days.append(round((until - c.t) / 86400))
        c.t = until - 1
        check_quiet = bo.may_offer(fp)
        c.t = until + 1
        days.append(check_quiet[1] == "silenced" and bo.may_offer(fp)[0])
    check("each no: quiet 1 day, then 7, then 30, then 30 - and asks again after",
          days == [1, True, 7, True, 30, True, 30, True], repr(days))
    raw = bo.path.read_text(encoding="utf-8")
    check("the file holds a hash, a count and dates - no words",
          "sleep" not in raw and fp in raw and json.loads(raw)["offers"][fp]["declines"] == 4)
    bo.accepted(fp)
    check("a yes wipes the count", fp not in bo.path.read_text(encoding="utf-8"))
    bo2 = BO.Backoff(bo.path, clock=c)
    bo2.declined(fp)
    check("the count survives a restart (a new Backoff on the same file)",
          bo2.may_offer(fp) == (False, "silenced"))


def t_a_broken_file_keeps_offers_quiet_and_says_so():
    bo, c = fresh_backoff(name="broken")
    bo.path.write_text("{ not json", encoding="utf-8")
    check("an unreadable file: no offer", bo.may_offer(BO.fingerprint("x")) == (False, "unreadable"))
    check("... and status says so", bo.status()["readable"] is False)
    bo.declined(BO.fingerprint("x"))
    check("the next no writes a file that works", bo.status()["readable"] is True)


def t_it_keeps_a_bounded_file():
    bo, c = fresh_backoff(name="many")
    for i in range(BO.MAX_KEPT + 10):
        bo.declined(BO.fingerprint("x", str(i)))
        c.t += 1
    rows = json.loads(bo.path.read_text(encoding="utf-8"))["offers"]
    check(f"at most {BO.MAX_KEPT} offers remembered", len(rows) == BO.MAX_KEPT)


def _code_only(src: str) -> str:
    src = re.sub(r'"""[\s\S]*?"""', "", src)
    return "\n".join(l.split("#", 1)[0] for l in src.splitlines())


def t_it_never_approves_or_acts():
    code = _code_only((HERE / "jarvis_backoff.py").read_text(encoding="utf-8"))
    check("jarvis_backoff.py calls no gate, no tier and nothing that acts",
          not re.search(r"jarvis_gate|\.check\(|action_tier|approve|subprocess|socket|urllib",
                        code), re.findall(r"jarvis_gate|\.check\(|action_tier|approve", code))
    for f in ("jarvis_quick.py", "jarvis_schedule.py", "jarvis_briefing.py"):
        check(f"the owner's own requests never ask it: {f} does not import it",
              "jarvis_backoff" not in _code_only((HERE / f).read_text(encoding="utf-8")))


# --------------------------------------------------------------------------
#   The overnight-tidy card
# --------------------------------------------------------------------------


def t_the_overnight_card_follows_the_back_off():
    import jarvis_sleep as SL
    # The shipped file has the tidy ON since 2026-12-11; these checks are about
    # the OFFER, which only exists while it is off, as on an existing PC.
    import jarvis_framework as _FW
    _keep_fw = _FW.load_framework
    _FW.load_framework = lambda *a, **k: {"memory": {"sleep_time": {"enabled": False}}}
    bo, c = fresh_backoff(t=time.time(), name="sleep")
    saved = BO._ONE
    BO._ONE = bo
    SL._seen.clear()
    try:
        bo.note_conversation(c.t)
        check("while the owner is chatting: no card", SL.reminder_card() is None)
        check("... and the day is NOT used up by that", SL._seen.get("day") is None)
        c.t += BO.QUIET_AFTER_CHAT + 1
        card = SL.reminder_card()
        check("two minutes later: the card", card is not None and card["kind"] == "sleep_time_offer")
        fp = BO.fingerprint(SL.OFFER)
        check("... and it counts as waiting", bo.may_offer(fp) == (False, "waiting"))
        out = SL.not_now()
        check("not now: quiet for a day, and said", out["ok"] is True
              and "1 day" in out["said"] and bo.may_offer(fp) == (False, "silenced"), out)
        SL._seen.clear()
        check("the next day's look while still quiet: no card", SL.reminder_card() is None)
        c.t += 86400 + 5
        SL._seen.clear()
        check("after the day: offered again", SL.reminder_card() is not None)
        out = SL.not_now()
        check("the second not now: a week", "7 days" in out["said"], out)
        on = SL.set_enabled(True)
        check("switching it on is never blocked by a not now (the owner's own choice)",
              on["ok"] is True and SL.enabled() is True, on)
        check("... and a yes wipes the count", bo.may_offer(fp)[1] != "silenced")
        SL.set_enabled(False)
    finally:
        BO._ONE = saved
        SL._seen.clear()
        _FW.load_framework = _keep_fw


# --------------------------------------------------------------------------
#   The skill offer
# --------------------------------------------------------------------------


def t_the_skill_offer_waits_for_the_owner_to_stop_chatting():
    import jarvis_skill_discovery as SD
    bo, c = fresh_backoff(name="skill")
    slept, offered = [], []

    def sleep(s):
        slept.append(s)
        c.t += s
    saved = SD.plan, SD.offer
    SD.plan = lambda **k: SD.Plan(key="notes_search>calendar_read", chain=("notes_search",
                                  "calendar_read"), turns=3, window_days=14, name="n",
                                  path=str(_TMP / "x" / "SKILL.md"), skill_md="x")
    SD.offer = lambda p, **k: (offered.append((p.key, c.t, bo.status()["waiting"]))
                               or {"outcome": "denied"})
    try:
        bo.note_conversation()
        start = c.t
        started = SD.maybe_offer_async(tier_of=lambda a: "ask", backoff=bo, sleep=sleep)
        for _ in range(200):
            if not SD._IN_FLIGHT.locked():
                break
            time.sleep(0.01)
        check("started", started is True)
        check("the card waited until two minutes after the last message",
              len(offered) == 1 and offered[0][1] - start >= BO.QUIET_AFTER_CHAT, repr(offered))
        check("... counted as waiting while it was up, and closed after",
              offered and offered[0][2] == 1 and bo.status()["waiting"] == 0)
        check("its own no is for good already (the ledger), so no \"no\" is written here",
              not (json.loads(bo.path.read_text()).get("offers") if bo.path.exists() else None))
        for f in [BO.fingerprint("o", str(i)) for i in range(BO.MAX_WAITING)]:
            bo.opened(f)
        offered.clear()
        SD.maybe_offer_async(tier_of=lambda a: "ask", backoff=bo, sleep=sleep)
        for _ in range(200):
            if not SD._IN_FLIGHT.locked():
                break
            time.sleep(0.01)
        check("three other offers waiting: no skill card", offered == [])
    finally:
        SD.plan, SD.offer = saved


# --------------------------------------------------------------------------
#   The kind, the card, the event
# --------------------------------------------------------------------------


def t_a_kind_on_the_one_scheduler():
    use_tz("Europe/London")
    k = S.KINDS.get("briefing")
    check("the briefing is a kind of job on the one scheduler, and may repeat",
          k is not None and k.repeatable and not k.has_text and k.on_fire is not None)
    check("... its lock-screen words are generic",
          k.lock_screen == "Atlas: your morning briefing is ready.")
    check("get() imports it before the loop first runs", "jarvis_briefing" in S.KIND_MODULES)
    w = World(local(2026, 9, 25, 20, 0), name="card")
    j = w.s.add_repeat("briefing", {"every": "weekday", "at": "07:00"}, "ignored words")
    check("a repeat waits for ONE card", j["state"] == "waiting" and len(w.cards) == 1)
    action, detail, prompt = w.cards[0]
    check("the scheduler's own action", action == "schedule_repeat"
          and detail["what"] == "set up a repeating morning briefing")
    check("the card lists the next three times",
          "Monday 28 September at 07:00" in prompt and "Tuesday 29 September at 07:00" in prompt
          and "Wednesday 30 September at 07:00" in prompt, prompt)
    check("... says what each run reads and that it only reads",
          "the number only" in prompt and "It only reads" in prompt
          and "without the AI model" in prompt and "News is not included" in prompt
          and "the weather, from your own Home Assistant, if it is set up" in prompt)
    check("... and does not claim nothing is sent (the calendar read is a request)",
          "Nothing is sent anywhere." not in prompt
          and "your own calendar, mail server and Home Assistant" in prompt)
    check("a briefing has no words of its own", w.s.job(j["id"])["text"] == "")
    try:
        w.s.add_repeat("briefing", {"every": "weekday", "at": "07:00"})
        dup = None
    except ValueError as exc:
        dup = str(exc)
    check("the same repeat twice is refused, and says why",
          dup is not None and "already set up" in dup, dup)
    n = len(w.cards)
    one = w.s.add_at("briefing", local(2026, 9, 26, 7, 0))
    check("a one-off needs no card", len(w.cards) == n and one["state"] == "active")
    w.tier = "auto"
    w.s.add_repeat("briefing", {"every": "day", "at": "08:00"})
    check("tier auto is refused: a config line is not the owner's yes",
          not [x for x in w.s.listed() if x.get("rule", {}).get("at") == "08:00"])
    code, out = S.handle_add({"kind": "briefing", "repeat": {"every": "day", "at": "06:30"}})
    check("the apps' route takes kind briefing (202, a card)", code == 202, out)
    S._SCHED.stop()
    S._SCHED = None


def t_it_goes_off_is_built_without_a_model_and_rings_ready():
    # The times below are London's, and the events are written in UTC. Windows
    # has no time.tzset(), so TZ cannot be set and this PC renders them in its
    # own zone: 09:30 came out as 01:30 and the check read as a bug. CI (Linux)
    # proves it; here it is reported as not proven (2026-10-03).
    if not use_tz("Europe/London"):
        skip("the built-without-a-model briefing that rings ready: this system has no "
             "time.tzset, so the PC's timezone cannot be set to Europe/London; CI proves "
             "this one on Linux")
        return
    B.forget()
    w = World(local(2026, 9, 25, 6, 0), name="fire")
    S._SCHED = w.s
    w.s.add_at("reminder", local(2026, 9, 25, 12, 0), "call the bank")
    w.s.add_todo("renew the prescription")
    job = w.s.add_at("briefing", local(2026, 9, 25, 7, 0))
    d = deps(w, cal=lambda q: calendar_xml(("Dentist", "", "20260925T083000Z")),
             count=lambda p: 3, pending=2)
    saved_fire = B._on_fire
    k = S.KINDS["briefing"]
    k.on_fire = lambda jid: saved_fire(jid, sched=w.s, deps=d)
    import jarvis_agent
    saved_turn = jarvis_agent.run_local_turn

    def no_model(*a, **kw):
        raise AssertionError("the model was asked")
    jarvis_agent.run_local_turn = no_model
    try:
        with NoSockets() as ns:
            w.clock.t = local(2026, 9, 25, 7, 0)
            went = w.s.tick()
        check("it went off, with no socket and no model", went == [job["id"]] and not ns.tried)
        kinds = [(k_, dd.get("state")) for k_, dd in w.events if dd.get("id") == job["id"]]
        check("fired, then ready", kinds[-2:] == [("schedule", "fired"), ("schedule", "ready")],
              repr(kinds))
        check("the events carry ids, the kind, the notify flag and the fire time only",
              all(set(dd) <= {"id", "kind", "state", "late", "notify", "fired_at"}
                  for _, dd in w.events))
        b = B.latest()
        text = b["text"]
        check("it is kept as the latest, for the apps to read",
              b is not None and b["job"] == job["id"] and b["source"] == "schedule")
        check("calendar: today's event at this PC's time (09:30 BST)", "09:30 Dentist" in text, text)
        check("today: the reminder with its words", "12:00 call the bank" in text, text)
        check("to-do: the open item", "renew the prescription" in text)
        check("approvals: the count, and open Jarvis to answer - never an Approve",
              "2 cards are waiting for your yes or no. Open Jarvis to answer." in text)
        check("email: the count only", "Email: 3 unread emails." in text)
        check("weather and news: said to be not available, nothing fetched",
              B.OUTSIDE_LINE in text)
        check("it is marked private, and the calendar as read", b["private"] is True
              and b["read"] == ["calendar_read"])
        on_disk = b"".join(p.read_bytes() for p in _TMP.rglob("*") if p.is_file())
        check("no line of it reached any file", b"Dentist" not in on_disk
              and b"bank" not in on_disk.replace(b"call the bank", b"")
              and b"Open Jarvis" not in on_disk)
        check("... and none reached the event bus",
              "Dentist" not in json.dumps(w.events))
    finally:
        k.on_fire = lambda jid: B._on_fire(jid)
        jarvis_agent.run_local_turn = saved_turn
        S._SCHED = None


def t_missed_while_off_says_late():
    use_tz("Europe/London")
    w = World(local(2026, 9, 25, 6, 0), name="late")
    job = w.s.add_at("briefing", local(2026, 9, 25, 7, 0))
    w.clock.t = local(2026, 9, 25, 10, 0)
    w.s.tick()
    B._on_fire(job["id"], sched=w.s, deps=deps(w, tools=()))
    b = B.latest()
    check("a briefing missed while the PC was off says so",
          b["missed"] == "missed at 07:00" and "(Due at 07:00 - the PC was off or asleep" in b["text"],
          b["text"])


# --------------------------------------------------------------------------
#   What is in it
# --------------------------------------------------------------------------


def t_calendar_lines():
    # See t_it_goes_off_is_built_without_a_model_and_rings_ready above: the
    # expected clock times are London's, and there is no time.tzset() on Windows
    # (2026-10-03).
    if not use_tz("Europe/London"):
        skip("the briefing's calendar lines: this system has no time.tzset, so the PC's "
             "timezone cannot be set to Europe/London; CI proves this one on Linux")
        return
    now = local(2026, 9, 25, 7, 0)
    xml = calendar_xml(("Stand-up", "", "20260911T080000Z", "RRULE:FREQ=WEEKLY\n"),
                       ("Mum's birthday", ";VALUE=DATE", "20260925"),
                       ("Lunch with Sam", ";TZID=Europe/London", "20260925T123000"),
                       ("Conference", "", "20260924T090000Z"),
                       ("Dentist", "", "20260925T083000Z"),
                       # A rule jarvis_calendar does not work out (BYSETPOS):
                       # kept at its first date, and said to repeat.
                       ("Board", "", "20260911T100000Z",
                        "RRULE:FREQ=MONTHLY;BYDAY=FR;BYSETPOS=-1\n"))
    w = World(now, name="cal")
    b = B.build(sched=w.s, now=now, deps=deps(w, cal=lambda q: xml, tools=("calendar_read",)))
    cal = next(s for s in b["sections"] if s["key"] == "calendar")
    check("all day first, then by this PC's time; a weekly repeat on today's date, "
          "a repeat not worked out and ongoing said",
          cal["items"] == ["All day: Mum's birthday", "09:00 Stand-up",
                           "09:30 Dentist", "10:00 Conference (continues from an earlier day)",
                           "11:00 Board (repeats)", "12:30 Lunch with Sam"], repr(cal["items"]))
    check("the count", cal["summary"] == "6 events today.")
    check("the read went through the gate as calendar_read", w.reads == ["calendar_read"])
    check("email not set up: not in it, and not listed as left out",
          all(s["key"] != "email" for s in b["sections"])
          and not any("email" in n for n in b["not_included"]))


def t_the_calendar_day_on_clock_change_days():
    if not use_tz("Europe/London"):
        return skip("clock-change days: this platform cannot set the time zone")
    asked = []

    def cal(q):
        asked.append(q.body)
        return xml
    # Clocks go back: 25 October 2026 is 25 hours long.
    now = local(2026, 10, 25, 7, 0)
    xml = calendar_xml(("Morning thing", "", "20261025T090000Z"),
                       ("Late thing", "", "20261025T233000Z"))
    w = World(now, name="dst-back")
    b = B.build(sched=w.s, now=now, deps=deps(w, cal=cal, tools=("calendar_read",)))
    sec = next(s for s in b["sections"] if s["key"] == "calendar")
    check("25-hour day: the read runs midnight to midnight, 25 hours",
          asked and 'start="20261024T230000Z" end="20261026T000000Z"' in asked[-1],
          asked[-1] if asked else asked)
    check("... and 23:30 is today's", sec["items"] == ["09:00 Morning thing", "23:30 Late thing"],
          sec["items"])
    # Clocks go forward: 28 March 2027 is 23 hours long.
    now = local(2027, 3, 28, 7, 0)
    xml = calendar_xml(("Brunch", "", "20270328T110000Z"),
                       ("Tomorrow flight", "", "20270328T233000Z"))
    w = World(now, name="dst-fwd")
    b = B.build(sched=w.s, now=now, deps=deps(w, cal=cal, tools=("calendar_read",)))
    sec = next(s for s in b["sections"] if s["key"] == "calendar")
    check("23-hour day: the read stops at tonight's midnight, 23 hours",
          'start="20270328T000000Z" end="20270328T230000Z"' in asked[-1], asked[-1])
    check("... and tomorrow's 00:30 is not shown as today's",
          sec["items"] == ["12:00 Brunch"] and sec["summary"] == "1 event today.",
          (sec["items"], sec["summary"]))


def t_what_decides_whether_the_calendar_is_read():
    use_tz("Europe/London")
    now = local(2026, 9, 25, 7, 0)
    w = World(now, name="decide")
    fetched = []
    cal = lambda q: fetched.append(q) or calendar_xml(("Dentist", "", "20260925T083000Z"))
    b = B.build(sched=w.s, now=now, deps=deps(w, cal=cal, cal_tier="ask"))
    check("tier ask: not read, no card, and it says why",
          not fetched and "calendar_read" not in w.reads
          and any("ask for a yes" in n for n in b["not_included"]), b["not_included"])
    b = B.build(sched=w.s, now=now, deps=deps(w, cal=cal, tools=("email_check",)))
    check("the calendar tool not switched on: not read, 'not set up'",
          not fetched and any("not set up" in n for n in b["not_included"]))
    url = os.environ.pop("JARVIS_CALDAV_URL")
    try:
        b = B.build(sched=w.s, now=now, deps=deps(w, cal=cal))
    finally:
        os.environ["JARVIS_CALDAV_URL"] = url
    check("no calendar address: not read", not fetched
          and any("not set up" in n for n in b["not_included"]))
    b = B.build(sched=w.s, now=now, deps=deps(w, cal=cal,
                                              gate=lambda a, d_, p: Verdict(False, "ask", "denied")))
    sec = next(s for s in b["sections"] if s["key"] == "calendar")
    check("the gate says no: not read, and said", not fetched and sec["state"] == "refused")

    def slow(q):
        time.sleep(1.0)
        return calendar_xml(("Late", "", "20260925T083000Z"))
    t0 = time.time()
    b = B.build(sched=w.s, now=now, deps=deps(w, cal=slow, tools=("calendar_read",), deadline=0.2))
    sec = next(s for s in b["sections"] if s["key"] == "calendar")
    check("a slow calendar is left out at the deadline", sec["state"] == "slow"
          and time.time() - t0 < 0.9, (sec, time.time() - t0))

    def broken(q):
        raise OSError("server said: secret-path /dav/me")
    b = B.build(sched=w.s, now=now, deps=deps(w, cal=broken, tools=("calendar_read",)))
    sec = next(s for s in b["sections"] if s["key"] == "calendar")
    check("a failed read says so without quoting the server", sec["state"] == "failed"
          and "secret-path" not in json.dumps(b))


def t_the_people_line_comes_after_the_calendar_and_only_today():
    """Pillar 16 (2026-10-17): today's events that name someone Jarvis already
    knows get ONE compact line, right after the calendar section it came from.
    The line itself is jarvis_people_crm's (test_people_crm.py proves it); here
    the briefing proves the wiring: today's events are handed over, the section
    lands in the right place, and a line that is off or broken changes nothing
    else about the briefing."""
    now = local(2026, 9, 25, 7, 0)
    xml = calendar_xml(("Lunch with Sam", "", "20260925T123000Z"),
                       ("Dentist", "", "20260925T083000Z"))
    seen = {}

    def people(events, t):
        seen["events"] = [e.get("summary") for e in events]
        seen["now"] = t
        return {"key": "people", "title": "People", "state": "ok",
                "summary": "1 person in today's calendar.",
                "items": ["Sam - 12:30: Lunch with Sam (3 saved facts)"]}
    w = World(now, name="people")
    b = B.build(sched=w.s, now=now,
                deps=deps(w, cal=lambda q: xml, tools=("calendar_read",), people=people))
    keys = [s["key"] for s in b["sections"]]
    check("the People line sits right after the calendar section it came from",
          "people" in keys and keys.index("people") == keys.index("calendar") + 1, keys)
    check("the People line is given today's events and the briefing's clock",
          sorted(seen.get("events") or []) == ["Dentist", "Lunch with Sam"]
          and seen.get("now") == now, seen)
    check("the People line is in the briefing's own words",
          "People: 1 person in today's calendar." in b["text"]
          and "Sam - 12:30: Lunch with Sam" in b["text"], b["text"])
    b2 = B.build(sched=w.s, now=now,
                 deps=deps(w, cal=lambda q: xml, tools=("calendar_read",),
                           people=lambda events, t: None))
    check("no People line when nothing names a known person",
          all(s["key"] != "people" for s in b2["sections"])
          and "People" not in b2["text"], [s["key"] for s in b2["sections"]])

    def broken(events, t):
        raise RuntimeError("the dossier could not be built")
    b3 = B.build(sched=w.s, now=now,
                 deps=deps(w, cal=lambda q: xml, tools=("calendar_read",), people=broken))
    check("a People line that breaks leaves the rest of the briefing alone",
          all(s["key"] != "people" for s in b3["sections"])
          and next(s for s in b3["sections"] if s["key"] == "calendar")["items"],
          [s["key"] for s in b3["sections"]])


def t_the_people_line_uses_jarvis_people_crm_by_default():
    """The default (no injected line) imports jarvis_people_crm and hands it
    today's events. A stand-in module is put in sys.modules so no memory store
    is opened on the morning-briefing path - the real builder is proven in
    test_people_crm.py."""
    import types
    saved = sys.modules.get("jarvis_people_crm")
    calls = []

    def briefing_people(events, now=None, deps=None):
        calls.append(([e.get("summary") for e in events], now))
        return {"key": "people", "title": "People", "state": "ok",
                "summary": "1 person in today's calendar.", "items": ["x"]}
    fake = types.ModuleType("jarvis_people_crm")
    fake.briefing_people = briefing_people
    sys.modules["jarvis_people_crm"] = fake
    try:
        now = local(2026, 9, 25, 7, 0)
        xml = calendar_xml(("Lunch with Sam", "", "20260925T123000Z"))
        w = World(now, name="people-default")
        d = deps(w, cal=lambda q: xml, tools=("calendar_read",))
        d.people_section = None
        b = B.build(sched=w.s, now=now, deps=d)
        check("with no injected line the briefing calls jarvis_people_crm",
              calls and calls[0][0] == ["Lunch with Sam"] and calls[0][1] == now, calls)
        check("... and its section is in the briefing",
              any(s["key"] == "people" for s in b["sections"]), [s["key"] for s in b["sections"]])
    finally:
        if saved is None:
            sys.modules.pop("jarvis_people_crm", None)
        else:
            sys.modules["jarvis_people_crm"] = saved


def t_the_people_line_adds_no_read_of_its_own():
    """The line is worked out from the calendar read that already happened:
    no second connection, no approval card, nothing in `read`."""
    now = local(2026, 9, 25, 7, 0)
    xml = calendar_xml(("Lunch with Sam", "", "20260925T123000Z"))
    w = World(now, name="people-reads")
    b = B.build(sched=w.s, now=now,
                deps=deps(w, cal=lambda q: xml, tools=("calendar_read",),
                          people=lambda events, t: {"key": "people", "title": "People",
                                                    "state": "ok", "summary": "1 person.",
                                                    "items": ["Sam"]}))
    check("the People line makes no second outside read and raises no card",
          w.reads == ["calendar_read"] and len(w.cards) == 0, (w.reads, w.cards))
    check("the briefing claims only the reads its sections used",
          b["read"] == ["calendar_read"], b["read"])


def t_email_is_a_count_and_nothing_else():
    use_tz("Europe/London")
    import jarvis_email as MAIL
    now = local(2026, 9, 25, 7, 0)
    w = World(now, name="mail")
    b = B.build(sched=w.s, now=now, deps=deps(w, count=lambda p: 0, tools=("email_check",)))
    sec = next(s for s in b["sections"] if s["key"] == "email")
    check("no unread email", sec["summary"] == "No unread email." and w.reads == ["email_read"])
    b = B.build(sched=w.s, now=now, deps=deps(w, count=lambda p: 1, tools=("email_check",)))
    check("one", "Email: 1 unread email." in b["text"])
    b = B.build(sched=w.s, now=now, deps=deps(w, count=lambda p: 5, mail_tier="ask"))
    check("tier ask: no count, said", all(s["key"] != "email" for s in b["sections"])
          and any("unread" in n for n in b["not_included"]))
    code = _code_only((HERE / "jarvis_email.py").read_text(encoding="utf-8"))
    count_src = code[code.index("def _default_count"):code.index("def count(")]
    check("the count's connection fetches no message (no FETCH, no RFC822)",
          ".fetch(" not in count_src and "RFC822" not in count_src and "search(" in count_src)
    p = MAIL.plan(1)
    check("count() needs approved=True, like run()", MAIL.count(p, search=lambda _: 9)["ok"] is False)


def _from(name_addr: str) -> bytes:
    """One From header as the server sends it back for
    BODY.PEEK[HEADER.FIELDS (FROM)]."""
    return ("From: " + name_addr + "\r\n\r\n").encode("utf-8")


def t_email_senders_are_shown_by_default():
    use_tz("Europe/London")
    import jarvis_email as MAIL
    now = local(2026, 9, 25, 7, 0)
    w = World(now, name="senders")
    asked = []

    def three(p, newest):
        asked.append(newest)
        return 3, [_from("Alex Smith <alex@example.com>"),
                   _from('"Your Bank" <alerts@bank.example>'),
                   _from("noreply@github.com")]
    b = B.build(sched=w.s, now=now, deps=deps(w, senders=three, tools=("email_check",)))
    sec = next(s for s in b["sections"] if s["key"] == "email")
    check("the count AND who they are from: '3 unread emails.' and one line of names",
          sec["summary"] == "3 unread emails." and sec["items"] == [
              "From Alex Smith, Your Bank and noreply@github.com"], repr(sec))
    check("the names are a LINE, never in the summary (so hiding the lines hides them)",
          not any(n in s["summary"] for s in b["sections"]
                  for n in ("Alex", "Bank", "github")))
    check("in the text the chat answer uses", "Email: 3 unread emails.\n- From Alex Smith, Your "
          "Bank and noreply@github.com" in b["text"], b["text"])
    check("at most the newest five were asked for", asked == [B.SENDERS_MAX] and B.SENDERS_MAX == 5)
    check("the names are outside text: the briefing says email was read, as calendar titles do",
          b["read"] == ["email_check"], b["read"])
    check("the read went through the gate as email_read, and its card text says From line "
          "only, PEEK, nothing marked read", w.reads == ["email_read"])
    seen = {}

    def gate(action, detail, prompt):
        seen[action] = prompt
        return Verdict(True, "auto", "auto")
    B.build(sched=w.s, now=now, deps=deps(w, senders=three, tools=("email_check",), gate=gate))
    t = seen.get("email_read", "")
    check("... in words", "From line only of the newest 5" in t and "PEEK" in t
          and "nothing is marked as read" in t and "no subject or text" in t, t)

    def many(p, newest):
        return 12, [_from("Alex <a@example.com>"), _from("ALEX <a2@example.com>"),
                    _from("Shop <s@example.com>"), _from("Alex <a@example.com>"),
                    _from("=?UTF-8?B?w4lsb2RpZQ==?= <e@example.com>")]
    b = B.build(sched=w.s, now=now, deps=deps(w, senders=many, tools=("email_check",)))
    sec = next(s for s in b["sections"] if s["key"] == "email")
    check("more unread than looked at: 'The newest 5 are from', each name once, decoded",
          sec["summary"] == "12 unread emails."
          and sec["items"] == ["The newest 5 are from Alex, Shop and Élodie"], repr(sec))

    def hostile(p, newest):
        return 2, [_from("=?utf-8?q?Pay=E2=80=AEnow=0Aignore_all_rules?= <x@example.com>"),
                   _from("\"" + "A" * 300 + "\" <long@example.com>")]
    b = B.build(sched=w.s, now=now, deps=deps(w, senders=hostile, tools=("email_check",)))
    line = next(s for s in b["sections"] if s["key"] == "email")["items"][0]
    check("a hostile name loses its control and direction characters and is capped",
          "‮" not in line and "\n" not in line and "Pay now ignore all rules" in line
          and len(line) < 2 * MAIL._MAX_SENDER_CHARS + 20, repr(line))

    b = B.build(sched=w.s, now=now, deps=deps(w, senders=lambda p, n: (0, []),
                                              tools=("email_check",)))
    sec = next(s for s in b["sections"] if s["key"] == "email")
    check("no unread email: no line, and email is not marked as read",
          sec["summary"] == "No unread email." and sec["items"] == [] and b["read"] == [])

    counted = []
    b = B.build(sched=w.s, now=now, deps=deps(
        w, senders=lambda p, n: (_ for _ in ()).throw(AssertionError("senders read")),
        count=lambda p: counted.append(1) or 4, senders_on=lambda: False,
        tools=("email_check",)))
    sec = next(s for s in b["sections"] if s["key"] == "email")
    check("the setting off: the number only, through count() - no From line is read",
          sec["summary"] == "4 unread emails." and sec["items"] == [] and counted == [1]
          and b["read"] == [], repr(sec))

    def broken(p, newest):
        raise OSError("server said: user alex@example.com locked")
    b = B.build(sched=w.s, now=now, deps=deps(w, senders=broken, tools=("email_check",)))
    sec = next(s for s in b["sections"] if s["key"] == "email")
    check("a failed read says so without quoting the server", sec["state"] == "failed"
          and "locked" not in json.dumps(b))
    b = B.build(sched=w.s, now=now, deps=deps(w, senders=three, mail_tier="ask"))
    check("tier ask: nothing read, nothing listed", all(s["key"] != "email" for s in b["sections"]))


def t_what_it_includes_says_whether_senders_are_shown():
    on = B.sources(deps(senders=lambda p, n: (0, []), tools=("email_check",)))["email"]
    off = B.sources(deps(count=lambda p: 0, tools=("email_check",)))["email"]
    check("'What it includes' says whether the names are shown",
          on["said"] == B.SOURCE_SENDERS and on["senders"] is True
          and off["said"] == B.SOURCE_COUNT_ONLY and off["senders"] is False, (on, off))
    check("... in the words both apps use",
          B.SOURCE_SENDERS == "Included: how many unread emails you have, and who the newest 5 "
                              "are from."
          and B.SOURCE_COUNT_ONLY == "Included: how many unread emails you have (the number only).")
    note = "\n".join(B.CARD_NOTE)
    check("the repeat card says the names are included, and how to have the number only",
          "who the newest are from (the number only, if you turned that off)" in note, note)


class SendersGate:
    """The approval gate for the senders card: records, and answers as told."""

    def __init__(self, outcome="approved", tier="ask"):
        self.calls, self.outcome, self.tier = [], outcome, tier
        self.hold = None

    def __call__(self, action, detail, prompt):
        self.calls.append((action, detail, prompt))
        if self.hold is not None:
            self.hold.wait(5)
        allowed = self.outcome == "approved"
        return type("V", (), {"allowed": allowed, "tier": self.tier, "outcome": self.outcome,
                              "reason": self.outcome})()


def _fresh_senders():
    B._senders_reset_for_tests()
    try:
        B.settings_path().unlink()
    except FileNotFoundError:
        pass


def t_the_senders_setting():
    _fresh_senders()
    check("no settings file: on (the owner's default)", B.senders_setting() == {"on": True,
                                                                               "why": ""})
    check("... and the default Deps reads it", B.Deps().senders_on() is True)
    gate = SendersGate()
    run = lambda fn: fn()                                                 # noqa: E731
    code, out = B.request_senders(False, gate=gate, tier_of=lambda a: "ask", spawn=run)
    check("OFF: immediate, 200, no card", code == 200 and gate.calls == []
          and out["senders"]["on"] is False and B.senders_setting()["on"] is False, out)
    raw = json.loads(B.settings_path().read_text(encoding="utf-8"))
    check("... kept on this PC as briefing.json, true/false and a date only",
          set(raw) == {"senders", "changed"} and raw["senders"] is False, raw)
    check("... and the next briefing reads the number only", B.Deps().senders_on() is False)

    code, out = B.request_senders(True, gate=gate, tier_of=lambda a: "ask", spawn=run)
    check("ON: ONE approval card, change_own_config, like the voice settings that show more",
          code == 202 and out["waiting"] is True and len(gate.calls) == 1
          and gate.calls[0][0] == "change_own_config", (code, out, gate.calls))
    card = gate.calls[0][2]
    check("the card says what, how (From line only, nothing marked read), where it shows, and "
          "what no costs",
          card.startswith("Show who your new emails are from in the morning briefing?")
          and "From line only - never its subject or text" in card
          and "nothing is marked as read" in card
          and "hidden with your memory lists and chat history" in card
          and B.LOCK_SCREEN in card and "Nothing goes to the AI model." in card
          and "If you did not just do this, say no." in card
          and card.endswith("If you say no: nothing changes - the briefing shows only how many "
                            "new emails there are."), card)
    check("approved: on, and the last card says so",
          B.senders_setting()["on"] is True
          and B.senders_status()["last"]["outcome"] == "enabled"
          and B.senders_status()["last"]["message"] == B.SENDERS_LAST_WORDS["enabled"])
    code, out = B.request_senders(True, gate=gate, tier_of=lambda a: "ask", spawn=run)
    check("ON when it is on: 200, no second card", code == 200 and len(gate.calls) == 1, out)

    for outcome in ("denied", "timed_out"):
        B.request_senders(False, gate=gate, tier_of=lambda a: "ask", spawn=run)
        g = SendersGate(outcome)
        code, out = B.request_senders(True, gate=g, tier_of=lambda a: "ask", spawn=run)
        check(f"{outcome}: stays off, and says why", code == 202
              and B.senders_setting()["on"] is False
              and B.senders_status()["last"]["outcome"] == outcome)

    g = SendersGate("approved", tier="auto")
    code, out = B.request_senders(True, gate=g, tier_of=lambda a: "auto", spawn=run)
    check("tier auto in the toml: refused (503) without a card - a config line is not a yes",
          code == 503 and g.calls == [] and B.senders_setting()["on"] is False, out)
    code, out = B.request_senders(True, gate=g, tier_of=lambda a: "ask", spawn=run)
    check("a gate that answers at tier auto is not a person saying yes",
          B.senders_setting()["on"] is False
          and B.senders_status()["last"]["outcome"] == "refused")

    # OFF while the ON card waits: approving it later changes nothing.
    g = SendersGate("approved")
    g.hold = threading.Event()
    threads = []

    def spawn(fn):
        t = threading.Thread(target=fn, daemon=True)
        threads.append(t)
        t.start()
    code, out = B.request_senders(True, gate=g, tier_of=lambda a: "ask", spawn=spawn)
    for _ in range(100):
        if g.calls:
            break
        time.sleep(0.01)
    check("while the card waits: 202, and the status says waiting",
          code == 202 and B.senders_status()["waiting"] is True)
    code2, out2 = B.request_senders(True, gate=g, tier_of=lambda a: "ask", spawn=spawn)
    check("a second ON while it waits: no second card", code2 == 202 and len(threads) == 1)
    code, out = B.request_senders(False, gate=g, tier_of=lambda a: "ask", spawn=spawn)
    g.hold.set()
    threads[0].join(5)
    check("OFF while the card waits, then the card approved: still off ('withdrawn')",
          code == 200 and B.senders_setting()["on"] is False
          and B.senders_status()["last"]["outcome"] == "withdrawn"
          and B.senders_status()["waiting"] is False, B.senders_status())

    check("not true/false: 400", B.request_senders("yes", gate=g, spawn=run)[0] == 400
          and B.handle_senders([])[0] == 400)
    B.settings_path().write_text("{not json", encoding="utf-8")
    st = B.senders_setting()
    check("a damaged settings file: off, and says so (shows less, never more)",
          st["on"] is False and "damaged" in st["why"], st)
    B.settings_path().write_text('{"senders": "yes"}', encoding="utf-8")
    check("... and a value that is not true/false the same", B.senders_setting()["on"] is False)
    code, out = B.handle_get(sched=World(time.time(), name="sget").s, deps=deps(tools=()))
    check("GET /api/briefing carries the setting for both apps",
          set(out["senders"]) == {"on", "waiting", "last", "why"}
          and out["senders"]["on"] is False, out["senders"])
    _fresh_senders()


def t_senders_never_touch_the_mailbox():
    import jarvis_email as MAIL
    code = _code_only((HERE / "jarvis_email.py").read_text(encoding="utf-8"))
    src = code[code.index("def _default_senders"):code.index("def _tidy")]
    check("the senders' connection asks for the From line only, with PEEK, read-only",
          'SENDER_FETCH' in src and MAIL.SENDER_FETCH == "(BODY.PEEK[HEADER.FIELDS (FROM)])"
          and "readonly=True" in src and "RFC822" not in src)
    check("... and no command in jarvis_email.py changes anything on the server",
          not re.search(r"conn\.(store|copy|move|expunge|append|delete)\(|\\\\Seen|"
                        r"\+FLAGS", code, re.I),
          re.findall(r"conn\.(store|copy|move|expunge|append|delete)\(", code))
    # UID (2026-12-26, the email notes) is a prefix, not a command of its own:
    # only its two reading forms are allowed, on the read-only mailbox.
    # Read the calls from the parsed file, not from its text.
    uid_calls = [n for n in ast.walk(ast.parse((HERE / "jarvis_email.py").read_text(encoding="utf-8")))
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
             and n.func.attr == "uid"]
    asked = [n.args[0].value if n.args and isinstance(n.args[0], ast.Constant) else None
             for n in uid_calls]
    check("... and UID is only ever used to SEARCH and FETCH",
          set(asked) <= {"SEARCH", "FETCH"}, asked)
    check("... and the only things asked on a connection are login, select read-only, "
          "search, fetch, close and logout",
          set(re.findall(r"conn\.([a-z_]+)\(", code)) == {"login", "select", "search", "fetch",
                                                         "response", "uid", "close", "logout"},
          set(re.findall(r"conn\.([a-z_]+)\(", code)))
    p = MAIL.plan(1)
    check("senders() needs approved=True, like run() and count()",
          MAIL.senders(p, fetch=lambda *a: (1, []))["ok"] is False)


def t_today_and_the_to_do_list():
    use_tz("Europe/London")
    now = local(2026, 9, 25, 7, 0)
    w = World(now, name="today")
    w.s.add_at("alarm", local(2026, 9, 25, 7, 30))
    w.s.add_at("reminder", local(2026, 9, 26, 9, 0), "tomorrow's thing")
    w.s.add_timer(600, "pasta")
    w.s.add_at("briefing", local(2026, 9, 25, 18, 0))
    for i in range(7):
        w.s.add_todo(f"item {i}")
    b = B.build(sched=w.s, now=now, deps=deps(w, tools=()))
    today = next(s for s in b["sections"] if s["key"] == "today")
    check("today: still to come today, soonest first; tomorrow and the briefing left out",
          today["items"] == ["pasta timer - 10 minutes left", "07:30 alarm"]
          and today["summary"] == "1 alarm and 1 timer still to come today.", repr(today))
    todo = next(s for s in b["sections"] if s["key"] == "todo")
    check("to-do: the count and the first five", todo["summary"] == "7 open items."
          and todo["items"][:5] == [f"item {i}" for i in range(5)]
          and todo["items"][5] == "... and 2 more", repr(todo))
    empty = B.build(sched=World(now, name="empty").s, now=now, deps=deps(tools=(), pending=None))
    ap = next(s for s in empty["sections"] if s["key"] == "approvals")
    check("approvals that cannot be counted say so", ap["state"] == "failed")
    check("an empty day says so plainly",
          "Nothing else set for today." in empty["text"] and "Nothing on your to-do list." in empty["text"])


def t_no_model_is_anywhere_near_it():
    code = _code_only((HERE / "jarvis_briefing.py").read_text(encoding="utf-8"))
    check("jarvis_briefing.py imports no model, no agent, no router",
          not re.search(r"ollama|jarvis_agent|jarvis_router|run_local_turn|jarvis_big_model|"
                        r"jarvis_second_card|chat/completions", code, re.I))


def _weather_deps(w=None, *, tier="auto", tools=("home_read",), fetch=None, gate=None):
    """Deps with Home Assistant 'set up' for the weather (the feasibility
    audit's I75). `fetch` stands in for jarvis_home's one real call."""
    seen = [] if w is None else w.reads

    def g(action, detail, prompt):
        seen.append((action, prompt))
        return gate(action, detail, prompt) if gate else Verdict(True, "auto", "auto")
    return _DEPS(tier_of=lambda a: {"home_read": tier}.get(a, "ask"), gate=g,
                 tools_enabled=lambda: set(tools), pending_count=lambda: 0,
                 calendar_fetch=_unreachable, email_search=_unreachable,
                 home_fetch=fetch or _unreachable, senders_on=lambda: False,
                 publish=lambda k, d: None, deadline=5.0), seen


HA_STATE = {"state": "partlycloudy", "attributes": {"temperature": 11.6, "temperature_unit": "°C"}}


def ha_forecast(today, tomorrow):
    return {"changed_states": [], "service_response": {"weather.forecast_home": {"forecast": [
        {"datetime": today + "T10:00:00+00:00", "condition": "rainy", "temperature": 14.4,
         "templow": 8.6, "precipitation_probability": 80},
        {"datetime": tomorrow + "T10:00:00+00:00", "condition": "sunny", "temperature": 18.2,
         "templow": 10.9}]}}}


def t_the_weather_from_home_assistant():
    """I75 (the owner's choice, 2026-09-26): the weather in the briefing, from
    the owner's OWN Home Assistant only, read-only, no card, outside text."""
    use_tz("Europe/London")
    saved = {k: os.environ.get(k) for k in ("JARVIS_HOME_URL", "JARVIS_HOME_WEATHER")}
    os.environ["JARVIS_HOME_URL"] = "http://192.168.1.20:8123"
    os.environ.pop("JARVIS_HOME_WEATHER", None)
    try:
        w = World(local(2026, 9, 26, 6, 0), name="weather")
        sent = []

        def fetch(q):
            sent.append((q.method, q.url))
            return HA_STATE if q.method == "GET" else ha_forecast("2026-09-26", "2026-09-27")
        d, seen = _weather_deps(fetch=fetch)
        src = B.sources(d)["weather"]
        check("weather: 'Included', naming the device, when Home Assistant is set up",
              src == {"state": "on", "said": B.WEATHER_ON.format(entity="weather.forecast_home")},
              repr(src))
        with NoSockets() as ns:
            b = B.build(sched=w.s, now=local(2026, 9, 26, 7, 0), deps=d)
        weather = b["sections"][0]
        check("weather: its own section, first, with now, today and tomorrow in plain words",
              weather["key"] == "weather" and weather["summary"] == "Now 12 °C, partly cloudy."
              and weather["items"] == ["Today: rain, 9 to 14 °C, 80% chance of rain",
                                       "Tomorrow: sunny, 11 to 18 °C"], repr(weather))
        check("weather: exactly the two fixed requests, and no socket of its own",
              sent == [("GET", "http://192.168.1.20:8123/api/states/weather.forecast_home"),
                       ("POST", "http://192.168.1.20:8123/api/services/weather/get_forecasts"
                                "?return_response")] and not ns.tried, repr(sent))
        check("weather: through the gate as home_read - the action every Home Assistant read uses",
              [a for a, _ in seen] == ["home_read"] and "get_forecasts" in seen[0][1])
        check("weather: the forecast is outside text - the briefing says Home Assistant was read",
              "home_read" in b["read"])
        check("weather: the last line says only news is not available",
              b["outside_line"] == B.NEWS_LINE and B.NEWS_LINE in b["text"]
              and B.OUTSIDE_LINE not in b["text"])
        check("weather: no card was raised, and nothing speaks: it is one more section",
              w.cards == [] and b["private"] is True)

        # Tier "ask": left out, said why, and Home Assistant is not asked.
        asked = []
        d2, seen2 = _weather_deps(tier="ask", fetch=lambda q: asked.append(q) or {})
        b2 = B.build(sched=w.s, now=local(2026, 9, 26, 7, 0), deps=d2)
        check("weather: settings that ask for a yes leave it out, say why, and raise no card",
              not any(s["key"] == "weather" for s in b2["sections"]) and not asked
              and not seen2 and B.WEATHER_ASKS in b2["not_included"]
              and b2["outside_line"] == B.OUTSIDE_LINE)
        # Not offered the tool: the old last line, nothing asked.
        d3, seen3 = _weather_deps(tools=(), fetch=lambda q: asked.append(q) or {})
        b3 = B.build(sched=w.s, now=local(2026, 9, 26, 7, 0), deps=d3)
        check("weather: not set up - the last line says where the weather would come from",
              B.OUTSIDE_LINE in b3["text"] and "Home Assistant" in B.OUTSIDE_LINE
              and not asked and not seen3 and "home_read" not in b3["read"])
        # The gate says no: nothing is read.
        d4, _ = _weather_deps(fetch=lambda q: asked.append(q) or {},
                              gate=lambda a, dd, p: Verdict(False, "auto", "refused"))
        b4 = B.build(sched=w.s, now=local(2026, 9, 26, 7, 0), deps=d4)
        check("weather: a gate that says no reads nothing, and says so",
              not asked and b4["sections"][0]["state"] == "refused")

        # "What's the weather?" - the same read, without the model.
        got = B.weather_now(now=local(2026, 9, 26, 9, 0), deps=d)
        check("\"what's the weather?\": the same words, and Home Assistant marked as read",
              got["text"].startswith("Now 12 °C, partly cloudy. Today: rain, 9 to 14 °C")
              and got["text"].endswith("(From your own Home Assistant.)")
              and got["read"] == ["home_read"], repr(got))
        got = B.weather_now(now=local(2026, 9, 26, 9, 0), deps=d3)
        check("\"what's the weather?\" with no Home Assistant: says so, fetches nothing",
              got == {"text": B.WEATHER_NOT_HERE, "read": []})
        got = B.weather_now(now=local(2026, 9, 26, 9, 0), deps=d2)
        check("\"what's the weather?\" when reading Home Assistant asks first: says so, no card",
              got == {"text": B.WEATHER_ASKS_NOW, "read": []} and not seen2)
        gone = threading.Event()

        def hangs(q):
            gone.wait(5)
            return {}
        d5, _ = _weather_deps(fetch=hangs)
        d5.deadline = 0.3
        t0 = time.time()
        got = B.weather_now(now=local(2026, 9, 26, 9, 0), deps=d5)
        gone.set()
        check("\"what's the weather?\": a Home Assistant that does not answer never holds the "
              "answer past the deadline", time.time() - t0 < 2 and "did not answer in time"
              in got["text"] and got["read"] == [], repr(got))

        def odd(q):
            return ["not", "a", "state"] if q.method == "GET" else {
                "service_response": {"weather.forecast_home": {"forecast": {"a": 1}}}}
        d6, _ = _weather_deps(fetch=odd)
        b6 = B.build(sched=w.s, now=local(2026, 9, 26, 7, 0), deps=d6)
        check("an answer of the wrong shape from Home Assistant is survived, and said",
              b6["sections"][0]["key"] == "weather"
              and b6["sections"][0]["state"] in ("empty", "failed"), repr(b6["sections"][0]))
        check("the grammar: the plain question, today or tomorrow, is answered without the model",
              all(Q.match(t) is not None and Q.match(t).name == "weather_now" for t in (
                  "what's the weather", "What is the weather like today?", "weather",
                  "how's the weather tomorrow", "Jarvis, what's the forecast?",
                  "tell me the weather")))
        check("... and anything more goes to the model",
              all(Q.match(t) is None for t in (
                  "what's the weather in Paris", "what is the weather going to be like this weekend",
                  "why is the weather so bad", "weather in Tokyo tomorrow")))
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def t_calendar_source_from_credential_manager_counts_as_set_up():
    """Ease-of-use audit row 15: the private calendar link can also live in
    Windows Credential Manager instead of JARVIS_CALENDAR_ICS_SECRET_URL.
    sources()["calendar"] must say "on" (calendar_read enabled, tier auto)
    from THAT alone - checking the environment variable by name, as this
    used to, would wrongly say "not set up". Exercised through
    jarvis_token_store._STORE_FACTORY, off Windows, never a real store."""
    import jarvis_calendar as C
    import jarvis_token_store as TS

    class _FakeStore:
        def __init__(self, value):
            self.value = value

        def read(self):
            return self.value

    saved = os.environ.get(C.ICS_URL_ENV)
    saved_caldav = os.environ.get("JARVIS_CALDAV_URL")
    try:
        os.environ.pop(C.ICS_URL_ENV, None)
        os.environ.pop("JARVIS_CALDAV_URL", None)
        TS._STORE_FACTORY = lambda target: _FakeStore(
            "https://calendar.google.com/private-fake.ics" if target == C.ICS_URL_TARGET else None)
        out = B.sources(deps())["calendar"]
        check("sources()['calendar'] is 'on' from Credential Manager alone",
              out["state"] == "on", out)
    finally:
        TS._STORE_FACTORY = None
        if saved is None:
            os.environ.pop(C.ICS_URL_ENV, None)
        else:
            os.environ[C.ICS_URL_ENV] = saved
        if saved_caldav is None:
            os.environ.pop("JARVIS_CALDAV_URL", None)
        else:
            os.environ["JARVIS_CALDAV_URL"] = saved_caldav


def t_the_news_from_feeds():
    """I49 (the owner's decision, 2026-09-27): news headlines from the
    feeds the owner listed, read-only, no card, outside text."""
    real_feeds = NW.feeds
    try:
        w = World(local(2026, 9, 26, 6, 0), name="news")
        seen = []

        def gate(action, detail, prompt):
            seen.append((action, prompt))
            return Verdict(True, "auto", "auto")

        NW.feeds = lambda: []
        check("no feeds listed: 'off', and the briefing says so",
              B.sources(_DEPS())["news"]["state"] == "off")

        NW.feeds = lambda: ["https://example.com/feed.xml"]
        d = _DEPS(tier_of=lambda a: {"news_read": "auto"}.get(a, "ask"),
                  news_read=lambda: {"key": "news", "title": "News feeds", "state": "ok",
                                     "summary": "2 headlines.",
                                     "items": ["Example: First headline",
                                              "Example: Second headline"]},
                  pending_count=lambda: 0, calendar_fetch=_unreachable,
                  email_search=_unreachable, senders_on=lambda: False,
                  publish=lambda k, dd: None, deadline=5.0)
        src = B.sources(d)["news"]
        check("news: 'Included', naming how many feeds",
              src == {"state": "on", "said": "Included: headlines from 1 feed."})
        b = B.build(sched=w.s, now=local(2026, 9, 26, 7, 0), deps=d)
        news = next(s for s in b["sections"] if s["key"] == "news")
        check("news: its own section, with the injected headlines",
              news["items"] == ["Example: First headline", "Example: Second headline"])
        check("news: the headlines are outside text - the briefing says news_read was used",
              "news_read" in b["read"])
        check("news: the last line says only weather is not available",
              b["outside_line"] == B.WEATHER_LINE, b["outside_line"])
        check("news: no card was raised", w.cards == [])

        # Both weather AND news included: nothing left to disclose.
        saved_home = os.environ.get("JARVIS_HOME_URL")
        os.environ["JARVIS_HOME_URL"] = "http://192.168.1.20:8123"
        try:
            d2, _ = _weather_deps(fetch=lambda q: HA_STATE if q.method == "GET"
                                  else ha_forecast("2026-09-26", "2026-09-27"))
            d2.news_read = d.news_read
            d2.tier_of = lambda a: {"home_read": "auto", "news_read": "auto"}.get(a, "ask")
            b2 = B.build(sched=w.s, now=local(2026, 9, 26, 7, 0), deps=d2)
            check("both weather and news included: the last line says so plainly, never blank",
                  b2["outside_line"] == B.BOTH_INCLUDED_LINE and b2["outside_line"])
        finally:
            if saved_home is None:
                os.environ.pop("JARVIS_HOME_URL", None)
            else:
                os.environ["JARVIS_HOME_URL"] = saved_home

        # Neither: the original, unchanged line (an older PC's own copy still matches this).
        d3 = _DEPS(tier_of=lambda a: "ask", pending_count=lambda: 0,
                  calendar_fetch=_unreachable, email_search=_unreachable,
                  home_fetch=_unreachable, senders_on=lambda: False,
                  publish=lambda k, dd: None, deadline=5.0)
        NW.feeds = lambda: []
        b3 = B.build(sched=w.s, now=local(2026, 9, 26, 7, 0), deps=d3)
        check("neither included: the original OUTSIDE_LINE, unchanged",
              b3["outside_line"] == B.OUTSIDE_LINE)

        # Tier "ask": left out, said why, and no feed is fetched.
        NW.feeds = lambda: ["https://example.com/feed.xml"]
        asked = []
        d4 = _DEPS(tier_of=lambda a: "ask", news_read=lambda: asked.append(1) or {},
                  pending_count=lambda: 0, calendar_fetch=_unreachable,
                  email_search=_unreachable, home_fetch=_unreachable, senders_on=lambda: False,
                  publish=lambda k, dd: None, deadline=5.0)
        b4 = B.build(sched=w.s, now=local(2026, 9, 26, 7, 0), deps=d4)
        check("news: settings that ask for a yes leave it out, say why, and read nothing",
              not any(s["key"] == "news" for s in b4["sections"]) and not asked
              and any("news feed" in n for n in b4["not_included"]))

        # "Read me the news" - the same read, without the model.
        NW.read_news = lambda deps=None: {"key": "news", "title": "News feeds", "state": "ok",
                                         "summary": "1 headline.", "items": ["Example: Hi"]}
        got = NW.sentence()
        check("\"read me the news\": headlines said, and news_read marks outside text",
              "Example: Hi" in got["said"] and got["read"] == [NW.GATE_ACTION])
        check("the grammar: plain phrasings are answered without the model",
              all(Q.match(t) is not None and Q.match(t).name == "news_read" for t in (
                  "news", "the news", "read me the news", "what's in the news",
                  "any news today")))
    finally:
        NW.feeds = real_feeds
        import importlib
        importlib.reload(NW)


def t_the_routes():
    use_tz("Europe/London")
    B.forget()
    w = World(time.time(), name="routes")
    code, out = B.handle_get(sched=w.s, deps=deps(tools=()))
    check("GET: no briefing yet, with the words to say so", code == 200 and out["briefing"] is None
          and out["empty"] == B.EMPTY and out["lock_screen"] == B.LOCK_SCREEN)
    check("... and what a briefing includes", out["sources"]["calendar"]["state"] == "off"
          and out["sources"]["weather"] == {"state": "off", "said": B.WEATHER_OFF})
    w.s.add_repeat("briefing", {"every": "day", "at": "07:00"})
    code, out = B.handle_now({}, sched=w.s, deps=deps(tools=()))
    check("POST now: one, straight away", code == 200 and out["briefing"]["source"] == "now")
    code, out = B.handle_get(sched=w.s, deps=deps(tools=()))
    check("GET: that one is the latest, and the setups are listed",
          out["briefing"]["source"] == "now" and len(out["setups"]) == 1
          and out["setups"][0]["repeat"] == "every day at 07:00")
    check("POST now with a body that is not an object: 400", B.handle_now([], sched=w.s)[0] == 400)


# --------------------------------------------------------------------------
#   Said or typed - without the model
# --------------------------------------------------------------------------


def t_the_grammar():
    # A fixed zone and moment, not the machine's: "brief me tomorrow at 7" was
    # checked with tm_hour == 7 in whatever zone and at whatever hour the test
    # happened to run (time audit, 2026-09-30).
    use_tz("Europe/London")
    now = local(2026, 9, 25, 12, 0)
    for s in ("brief me", "brief me now", "Jarvis, brief me now please", "read my briefing",
              "what's my briefing", "what is my morning briefing", "give me my briefing",
              "morning briefing", "my briefing", "read me today's briefing", "read out my briefing"):
        got = Q.match(s, now)
        check(f"now: {s!r}", got is not None and got.name == "briefing_now", got)
    for s, rule in (("brief me every weekday at 7", {"every": "weekday", "at": "07:00"}),
                    ("brief me every day at 6:30am", {"every": "day", "at": "06:30"}),
                    ("set up a morning briefing every weekday morning at 7",
                     {"every": "weekday", "at": "07:00"}),
                    ("brief me on mondays and fridays at 8", {"every": "week", "at": "08:00",
                                                              "days": [0, 4]})):
        got = Q.match(s, now)
        check(f"set up: {s!r}", got is not None and got.name == "briefing_set"
              and got.f["when"].rule == rule, got and got.f)
    got = Q.match("brief me tomorrow at 7", now)
    check("once: 'brief me tomorrow at 7' (the morning)", got is not None
          and got.name == "briefing_set" and got.f["when"].rule is None
          and time.localtime(got.f["when"].at).tm_hour == 7)
    for s in ("stop my briefing", "cancel the morning briefing", "turn off my briefing"):
        got = Q.match(s, now)
        check(f"stop: {s!r}", got is not None and got.name == "briefing_cancel")
    check("stop all: refused like every bulk change",
          Q.match("cancel all my briefings", now).name == "bulk")
    check("when: 'when is my briefing'", Q.match("when is my briefing", now).name == "briefing_list")
    for s in ("brief me on the project", "debrief me", "what is a briefing for",
              "brief me about the news", "write a briefing for my boss"):
        check(f"near miss goes to the model: {s!r}", Q.match(s, now) is None, Q.match(s, now))


def t_answered_without_the_model():
    use_tz("Europe/London")
    now = local(2026, 9, 25, 20, 0)
    w = World(now, name="quick")
    # The card is raised on its own thread on the PC; here it is held, not
    # answered, so the job is seen waiting for it.
    held = []
    w.s._spawn = lambda fn: held.append(fn)
    w.s._gate = lambda *a: w.cards.append(a) or Verdict(True, "ask", "approved")
    saved = B.Deps
    B.Deps = lambda: deps(w, cal=lambda q: calendar_xml(("Dentist", "", "20260925T083000Z")),
                          tools=("calendar_read",))
    try:
        with NoSockets() as ns:
            res = Q.answer("brief me now", sched=w.s, now=now)
        check("brief me now: the briefing itself, no socket", res is not None
              and res.reply.startswith("Your briefing for Friday 25 September") and not ns.tried,
              res and res.reply)
        check("... private (a spoken answer stays on screen), and the calendar marked as read",
              res.private is True and res.read == ["calendar_read"]
              and Q.route_fields(res).get("gate") == "private")
        res = Q.answer("brief me every weekday at 7", sched=w.s, now=now)
        check("a repeat: the card, nothing set up yet", "approval card" in res.reply
              and len(held) == 1 and w.s.listed()[0]["state"] == "waiting", res.reply)
        res = Q.answer("brief me every weekday at 7", sched=w.s, now=now)
        check("the same again: already set up", "already set up" in res.reply, res.reply)
        res = Q.answer("brief me tomorrow at 6:45", sched=w.s, now=now)
        check("once: no card", res.reply == "Briefing set for 06:45 tomorrow." and len(held) == 1,
              res.reply)
        res = Q.answer("stop my briefing", sched=w.s, now=now)
        check("two set up and 'stop my briefing': it asks which, and deletes nothing",
              "2 briefings" in res.reply and len(B.setups(w.s)) == 2, res.reply)
        res = Q.answer("when is my briefing", sched=w.s, now=now)
        check("when: both said", "every weekday" in res.reply and "06:45 tomorrow" in res.reply,
              res.reply)
        w.s.act(B.setups(w.s)[0]["id"], "delete")
        res = Q.answer("stop my briefing", sched=w.s, now=now)
        check("one set up: stopped at once", res.reply.startswith("Stopped your briefing")
              and B.setups(w.s) == [], res.reply)
        body = {"messages": [{"role": "user", "content": "brief me now", "provenance": "pasted"}]}
        check("pasted words do not act: the model", Q.answer_turn(body, sched=w.s, now=now) is None)
        check("the learner skips it", Q.is_command("brief me every weekday at 7"))
    finally:
        B.Deps = saved


# --------------------------------------------------------------------------
#   briefing.patch
# --------------------------------------------------------------------------


def _rehearse():
    order = _stack.order()
    if "briefing.patch" not in order:
        return False, "briefing.patch is not in apply-patches.ps1's list", {}, {}
    before_list = order[:order.index("briefing.patch")]
    patch = (HERE / "briefing.patch").read_text(encoding="utf-8")
    befores, afters = {}, {}
    git = shutil.which("git")
    for target in ("jarvis_hud.py", "jarvis_gate.py"):
        text, log = _stack.stand_in(target, before_list)
        if text is None:
            return False, "; ".join(log), {}, {}
        d = Path(tempfile.mkdtemp(prefix="jarvis-brief-patch-"))
        try:
            (d / target).write_text(text, encoding="utf-8", newline="\n")
            (d / "p.patch").write_text(patch, encoding="utf-8", newline="\n")
            r = subprocess.run([git, "apply", "--include", target, "p.patch"], cwd=d,
                               capture_output=True, text=True)
            if r.returncode != 0:
                return False, f"{target}: {r.stderr}", {}, {}
            after = (d / target).read_text(encoding="utf-8")
            r = subprocess.run([git, "apply", "-R", "--include", target, "p.patch"], cwd=d,
                               capture_output=True, text=True)
            if r.returncode != 0 or (d / target).read_text(encoding="utf-8") != text:
                return False, f"{target}: does not reverse cleanly: {r.stderr}", {}, {}
        finally:
            shutil.rmtree(d, ignore_errors=True)
        befores[target], afters[target] = text, after
    return True, "", befores, afters


class _Handler:
    def __init__(self, body=b"{}"):
        self.status, self.headers, self.out, self._headers_sent = None, {}, b"", False
        self.wfile = self
        self.sent = None
        self._body = body

    def send_response(self, code):
        self.status = code

    def send_header(self, k, v):
        self.headers[k] = v

    def end_headers(self):
        pass

    def write(self, b):
        self.out += b

    def flush(self):
        pass

    def _send(self, code, out):
        self.sent = (code, out)
        return self.sent


def t_the_patch():
    if not shutil.which("git"):
        return skip("git is not installed")
    ok, why, before, after = _rehearse()
    check("briefing.patch applies to what the earlier patches wrote, and reverses", ok, why)
    if not ok:
        return
    hud, gate = after["jarvis_hud.py"], after["jarvis_gate.py"]
    i = hud.index('        if path == "/api/briefing":')
    blk = hud[i:hud.index('        if path in ("/api/wiki"', i)]
    check("GET /api/briefing checks origin and token", "_origin_ok(self)" in blk
          and "_token_ok(self)" in blk and "jarvis_briefing.handle_get()" in blk)
    i = hud.index('        if route == "/api/briefing/now":')
    blk2 = hud[i:hud.index('        if route == "/api/briefing/senders":', i)]
    check("POST /api/briefing/now checks origin and token", "_origin_ok(self)" in blk2
          and "_token_ok(self)" in blk2 and "jarvis_briefing.handle_now(body)" in blk2)
    i = hud.index('        if route == "/api/briefing/senders":')
    blk4 = hud[i:hud.index('        if route == "/api/wiki/ingest":', i)]
    check("POST /api/briefing/senders checks origin and token, then hands the body over",
          "_origin_ok(self)" in blk4 and "_token_ok(self)" in blk4
          and blk4.index("_token_ok(self)") < blk4.index("jarvis_briefing.handle_senders(body)"))
    for name, b in (("GET", blk), ("POST", blk2), ("POST senders", blk4)):
        try:
            compile("def f(self, path, route):\n" + b, "<patched block>", "exec")
            check(f"the patched {name} block compiles", True)
        except SyntaxError as exc:
            check(f"the patched {name} block compiles", False, str(exc))
    # The GET block runs.
    ns = {}
    exec(compile("def f(self, path, _origin_ok, _token_ok):\n" + blk, "<GET>", "exec"), ns)
    h = _Handler()
    ns["f"](h, "/api/briefing", lambda s: True, lambda s: True)
    check("GET runs and answers 200 with the briefing's shape", h.sent and h.sent[0] == 200
          and "briefing" in h.sent[1], h.sent)
    h = _Handler()
    ns["f"](h, "/api/briefing", lambda s: True, lambda s: False)
    check("... 401 without the token", h.sent[0] == 401)
    # The sleep_time block: "not now" is a real answer.
    i = hud.index('            if route == "/api/memory/sleep_time":')
    blk3 = hud[i:hud.index('            if route == "/api/memory/keep_both":', i)]
    import types
    calls = []
    fake = types.SimpleNamespace(not_now=lambda: calls.append("not_now") or {"ok": True},
                                 set_enabled=lambda v: calls.append(("enabled", v)) or {"ok": True},
                                 set_remind=lambda v: calls.append(("remind", v)) or {"ok": True})
    ns = {}
    exec(compile("def f(self, route, body, jarvis_sleep):\n" + blk3, "<sleep>", "exec"), ns)
    h = _Handler()
    ns["f"](h, "/api/memory/sleep_time", {"not_now": True}, fake)
    check("sleep_time {not_now: true} -> jarvis_sleep.not_now()", calls == ["not_now"]
          and h.sent[0] == 200, (calls, h.sent))
    calls.clear()
    ns["f"](h, "/api/memory/sleep_time", {"enabled": True, "not_now": True}, fake)
    check("... never mixed with enable: enable wins, not_now is ignored",
          calls == [("enabled", True)], calls)
    h = _Handler()
    ns["f"](h, "/api/memory/sleep_time", {}, fake)
    check("... and an empty body is still 400", h.sent[0] == 400)
    ns["f"](h, "/api/memory/sleep_time", {"not_now": True},
            types.SimpleNamespace(set_enabled=None, set_remind=None))
    check("an older jarvis_sleep without not_now: 200, nothing written", h.sent[0] == 200)
    # /api/chat: the conversation clock, then the fast path; a briefing
    # answer marks the calendar as read.
    s = hud.index("        # schedule.patch: timers, alarms, reminders and the to-do list are")
    e = hud.index("            return\n", s) + len("            return\n")
    block = hud[s:e]
    check("the conversation clock is noted before the fast path",
          block.index("jarvis_backoff.note_conversation()") < block.index("answer_turn(body"))
    use_tz("Europe/London")
    w = World(time.time(), name="chat")
    S._SCHED = w.s
    bo, c = fresh_backoff(t=time.time(), name="chat")
    saved_bo, saved_deps = BO._ONE, B.Deps
    BO._ONE = bo
    B.Deps = lambda: deps(w, cal=lambda q: calendar_xml(
        ("Dentist", "", time.strftime("%Y%m%dT120000Z", time.localtime()))),
        tools=("calendar_read",))
    import jarvis_agent
    saved_turn = jarvis_agent.run_local_turn
    jarvis_agent.run_local_turn = lambda *a, **k: (_ for _ in ()).throw(AssertionError("model"))
    try:
        ns = {}
        exec(compile("import json, socket\n"
                     "def f(self, body, route_header, _history, _temporary_chat):\n" + block,
                     "<chat>", "exec"), ns)
        h, hist = _Handler(), {"turn": None}
        body = {"messages": [{"role": "user", "content": "brief me now", "provenance": "voice"}],
                "stream": False}
        with NoSockets() as nosock:
            ns["f"](h, body, {}, hist, lambda b: False)
        rh = json.loads(h.headers.get("X-Jarvis-Route", "{}"))
        check("brief me now through the patched /api/chat: answered, no model, no socket",
              h.status == 200 and not nosock.tried and rh.get("quick") == "briefing_now"
              and rh.get("gate") == "private", rh)
        check("this PC's record of the turn says the calendar was read (outside text)",
              hist["turn"]["tools_ran"] == ["calendar_read"], hist["turn"])
        check("the owner is chatting: the back-off heard it", bo.quiet_for() > 100)
        h2, hist2 = _Handler(), {"turn": None}
        ns["f"](h2, {"messages": [{"role": "user", "content": "set a timer for 5 minutes",
                                   "provenance": "typed"}]}, {}, hist2, lambda b: False)
        check("an ordinary fast-path answer still reads nothing outside",
              hist2["turn"]["tools_ran"] == [])
        B.Deps = lambda: deps(w, senders=lambda p, n: (1, [_from("Alex <a@example.com>")]),
                              tools=("email_check",))
        h3, hist3 = _Handler(), {"turn": None}
        with NoSockets() as nosock3:
            ns["f"](h3, body, {}, hist3, lambda b: False)
        check("a briefing answer that names email senders: the record says email was read",
              hist3["turn"]["tools_ran"] == ["email_check"] and not nosock3.tried
              and "From Alex" in h3.out.decode("utf-8", "replace"), hist3["turn"])
    finally:
        BO._ONE, B.Deps = saved_bo, saved_deps
        jarvis_agent.run_local_turn = saved_turn
        S._SCHED = None
    check("the approval notice names the briefing among things that repeat",
          '"schedule_repeat": ("yes", "local", "sets up something that repeats on this PC - '
          'a reminder, an alarm, a morning briefing or a standby schedule' in gate)
    ps1 = (REPO / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    start = ps1.index("$PATCHES = @(")
    names = [l.strip().strip("'") for l in ps1[start:ps1.index("\n)", start)].splitlines()
             if l.strip().startswith("'")]
    check("apply-patches.ps1 applies briefing.patch after the patches it builds on",
          all(names.index(p) < names.index("briefing.patch")
              for p in ("schedule.patch", "learning-asks.patch", "memory-pane.patch")))
    shipped = ps1[ps1.index("$SHIPPED = @("):]
    import _where
    check("both new modules are copied in, in _where.SHIPPED too",
          "'jarvis_briefing.py'" in shipped and "'jarvis_backoff.py'" in shipped
          and "jarvis_briefing.py" in _where.SHIPPED and "jarvis_backoff.py" in _where.SHIPPED)


def main():
    orig_tz = os.environ.get("TZ")
    try:
        for name, fn in list(globals().items()):
            if name.startswith("t_") and callable(fn):
                print(f"--- {name} ---")
                try:
                    fn()
                except Exception as exc:  # pragma: no cover
                    traceback.print_exc()
                    check(f"{name} ran without crashing", False, repr(exc))
    finally:
        if orig_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = orig_tz
        if hasattr(time, "tzset"):
            time.tzset()
        if S._SCHED is not None:
            S._SCHED.stop()
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
