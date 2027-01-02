"""test_do_the_right_thing.py - timers, reminders and the calendar do what was
asked, and "done" means done.

    python -B backend/test_do_the_right_thing.py

The faults of the 2027-01-01 bug and tool audits (group 5 of the fix plan):

1. "remind me in 3 months" was set for 3 minutes; "in 2 1/2 hours" for 2.
2. "make that 15 minutes" could not change a timer.
3. "move my alarm to 7" could move a pill reminder.
4. "what's on my calendar next week / on Friday" read the wrong days, and left
   Google Calendar out.
5. Two identical tool calls in one step both ran, and a Deny did not stop the
   calls after it.
6. "Your 8 minute timer is running" stood with nothing set.
"""
from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
TMP = Path(tempfile.mkdtemp(prefix="rightthing_"))
os.environ["JARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_CALENDAR_DB"] = str(TMP / "cal.db")
os.environ["JARVIS_CALENDAR_SETTINGS"] = str(TMP / "cal.json")
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py")

import test_agent as TA  # noqa: E402  (its stubs and scripted model)
import jarvis_claims as C  # noqa: E402
import jarvis_google_calendar as G  # noqa: E402
import jarvis_local_calendar as LC  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

AG = TA.AG
G.mode = lambda: "off"

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


# Saturday 2 January 2027, 08:00.
NOW = S.wall_to_epoch(2027, 1, 2, 8, 0)


def scheduler(name):
    return S.Scheduler(TMP / f"{name}.db", clock=lambda: NOW, publish=lambda k, d: None,
                       spawn=lambda fn: None)


def t_months_years_and_fractions():
    for said, when in (("remind me in 3 months to change the filter", (2027, 4, 2, 8, 0)),
                       ("remind me to change the filter in 3 months", (2027, 4, 2, 8, 0)),
                       ("remind me in 2 years to renew my passport", (2029, 1, 2, 8, 0)),
                       ("remind me in a month to call Sam", (2027, 2, 2, 8, 0)),
                       ("remind me in 2 1/2 hours to stretch", (2027, 1, 2, 10, 30))):
        i = Q.match(said, now=NOW) if "now" in Q.match.__code__.co_varnames else Q._reminder(
            said.lower(), NOW)
        got = i.f["when"].at if i is not None and i.name == "reminder_set" else None
        check(f"{said!r} is set for the right moment",
              got is not None and abs(got - S.wall_to_epoch(*when)) < 61, repr(i))
    w = Q.parse_when("in 1 month", S.wall_to_epoch(2027, 1, 31, 9, 0), "reminder")
    check("the 31st plus a month is the month's last day",
          w is not None and abs(w.at - S.wall_to_epoch(2027, 2, 28, 9, 0)) < 1, repr(w))
    for said in ("remind me in a month and a half to call",
                 "remind me in 3 fortnights to call"):
        i = Q._reminder(said, NOW)
        check(f"{said!r} is not half read", i is None, repr(i))
    i = Q._reminder("remind me to add 1/2 cup of milk at 5pm", NOW)
    check("a fraction in the reminder's words is left alone",
          i is not None and i.f["text"] == "add 1/2 cup of milk", repr(i))
    check("half an hour, written 1/2", Q.parse_duration("1/2 an hour") == 1800)


def t_make_that_15_minutes():
    s = scheduler("timer")
    history = []

    def say(text):
        history.append({"role": "user", "content": text})
        got = Q.answer(text, sched=s, now=NOW, messages=list(history),
                       conversation="c1")
        history.append({"role": "assistant", "content": got.reply if got else ""})
        return got.reply if got else None

    say("set a 10 minute timer")
    got = say("make that 15 minutes")
    timers = s.timers()
    check("the timer is changed, not doubled",
          len(timers) == 1 and abs((timers[0].get("left") or 0) - 900) < 2, repr(timers))
    check("and the answer says so", got is not None and "changed to 15 minutes" in got, repr(got))
    check("the same words after anything else are not ours",
          Q._timer_follow_up("make that 15 minutes", "It is sunny today.") is None)
    s.act(s.timers()[0]["id"], "delete")
    got = Q.answer("make that 20 minutes", sched=s, now=NOW, conversation="c1",
                   messages=[{"role": "assistant", "content": "Timer set for 10 minutes."},
                             {"role": "user", "content": "make that 20 minutes"}])
    check("with no timer left, nothing is claimed",
          got is not None and "nothing was changed" in got.reply, repr(got))


def t_move_my_alarm():
    s = scheduler("alarm")
    pill = s.add("reminder", "take my pill", {"at": S.wall_to_epoch(2027, 1, 2, 21, 0)}) \
        if hasattr(s, "add") else None
    if pill is None:
        Q.answer("remind me to take my pill at 9pm", sched=s, now=NOW)
    due = [j["due"] for j in s.listed()]
    got = Q.answer("move my alarm to 7", sched=s, now=NOW)
    check("with no alarm, the pill reminder stays where it was",
          [j["due"] for j in s.listed()] == due, repr(s.listed()))
    check("and it says there is no alarm",
          got is not None and "no alarm" in got.reply, repr(got))
    Q.answer("set an alarm for 6am", sched=s, now=NOW)
    Q.answer("move my alarm to 7am", sched=s, now=NOW)
    times = {j["kind"]: time.localtime(j["due"]).tm_hour for j in s.listed()}
    check("with both, only the alarm moves",
          times == {"alarm": 7, "reminder": 21}, repr(times))


def t_calendar_days():
    LC.set_on(True)
    real = LC._today
    LC._today = lambda: datetime.date(2027, 1, 2)
    try:
        for title, date in (("Dinner", "2027-01-08"), ("Dentist", "2027-01-05"),
                            ("Today thing", "2027-01-02")):
            LC.handle_add({"title": title, "date": date, "time": "19:00"})

        def say(text):
            got = Q.answer(text, sched=None, now=NOW)
            return got.reply if got else ""

        got = say("what's on my calendar next week")
        check("next week is Monday the 4th to Sunday the 10th",
              "next week" in got and "Dinner" in got and "Dentist" in got
              and "Today thing" not in got, got)
        got = say("what's on my calendar on friday")
        check("on Friday reads Atlas's own calendar",
              "on Friday 8 January" in got and "Dinner" in got and "Dentist" not in got, got)
        got = say("do i have anything on monday")
        check("an empty named day says which day",
              "Nothing on your calendar on Monday 4 January" in got, got)

        old = G.mode, G.list_events
        G.mode = lambda: "google"
        G.list_events = lambda days, now=None: {"ok": True, "events": [
            {"summary": "Flight", "start": "2027-01-08T06:00:00",
             "end": "2027-01-08T08:00:00"}]}
        try:
            got = Q.answer("what's on my calendar next week", sched=None, now=NOW)
            check("Google Calendar is in the answer",
                  got is not None and "Flight" in got.reply and "Dinner" in got.reply,
                  repr(got))
            check("... and the chat is marked as having read it",
                  got is not None and "calendar_read" in (got.read or []), repr(got))
            G.list_events = lambda days, now=None: {"ok": False, "events": []}
            got = say("what's on my calendar on monday")
            check("Google failing is said, not shown as nothing",
                  "could not check Google Calendar" in got, got)
        finally:
            G.mode, G.list_events = old
    finally:
        LC._today = real


def _turn(calls, outcomes):
    """One model step asking for `calls` [(tool, args)], with a fake runner.
    Returns (the names that ran, what the model was told)."""
    ran = []
    queue = list(outcomes)

    def fake(call, names, convo, steps, *a, **k):
        name = call["function"]["name"]
        outcome = queue.pop(0) if queue else "auto"
        if outcome != "denied":
            ran.append(name)
        steps.append({"tool": name, "ran": outcome != "denied",
                      "ok": outcome != "denied", "outcome": outcome})
        convo.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": "{}"})

    responses = [
        {"choices": [{"message": {"role": "assistant", "tool_calls": [
            {"id": str(n), "function": {"name": t, "arguments": json.dumps(a)}}
            for n, (t, a) in enumerate(calls)]}}]},
        {"choices": [{"message": {"role": "assistant", "content": "ok"}}]},
    ]
    post, seen = TA.scripted_post(responses)
    real = AG._one_call
    AG._one_call = fake
    try:
        with TA.NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": "go"}], "m", ollama_url="http://127.0.0.1:11434",
                stream_out=lambda b: None, post=post, gate_check=TA.allow,
                open_stream=lambda u, p: TA.FakeStream([b""]),
                record_chain=lambda s: None,
                request={"messages": [{"role": "user", "content": "go",
                                       "provenance": "typed"}]})
    finally:
        AG._one_call = real
    told = [m["content"] for m in seen[1]["messages"] if m.get("role") == "tool"]
    return ran, told


def t_the_same_call_twice_runs_once():
    timer = ("set_timer", {"minutes": 5})
    ran, told = _turn([timer, timer], [])
    check("two identical timers in one step: one runs", ran == ["set_timer"], repr(ran))
    check("... and both calls got an answer", len(told) == 2, repr(told))
    ran, _ = _turn([timer, ("set_timer", {"minutes": 10})], [])
    check("two different timers both run", len(ran) == 2, repr(ran))
    read = ("coming_up", {})
    ran, _ = _turn([read, timer, read], [])
    check("reading again after a change is allowed", len(ran) == 3, repr(ran))


def t_keys_may_be_pressed_twice():
    press = ("control_computer", {"action": "press", "key": "down"})
    ran, _ = _turn([press, press], [])
    check("the same key press twice runs twice", len(ran) == 2, repr(ran))


def t_a_deny_stops_the_step():
    calls = [("set_timer", {"minutes": 1}), ("todo_add", {"text": "a"}),
             ("todo_add", {"text": "b"})]
    ran, told = _turn(calls, ["denied"])
    check("nothing after the denied call runs", ran == [], repr(ran))
    check("... and the model is told why",
          len(told) == 3 and "said no" in told[1] and "said no" in told[2], repr(told))


def t_done_means_done():
    for said in ("Your 8 minute timer is running.",
                 "The reminder for your pills is set.",
                 "Your reminder to call Mum has been added.",
                 "Milk is now on your to-do list.",
                 "You now have a reminder at 6pm.",
                 "I changed your timer to 15 minutes."):
        check(f"nothing ran, so {said!r} is a false claim", C.unbacked_claim(said, []))
    light = [{"tool": "home_control", "ran": True, "ok": True}]
    timer = [{"tool": "set_timer", "ran": True, "ok": True}]
    said = "Your timer is set. I've turned off the light."
    check("another action does not excuse a timer claim", C.unbacked_claim(said, light))
    kept, dropped = C.strip_false_completion(said, light)
    check("... only the timer sentence is taken out",
          dropped == 1 and "turned off the light" in kept and "timer" not in kept, kept)
    check("a timer that was set is fine", not C.unbacked_claim("Your timer is set.", timer))
    look = [{"tool": "coming_up", "ran": True, "ok": True}]
    check("after looking, 'your timer is running' is true",
          not C.unbacked_claim("Your 8 minute timer is running.", look))
    plugin = [{"tool": "mcp__todoist__add", "ran": True, "ok": True}]
    check("a plug-in's list counts",
          not C.unbacked_claim("I've added milk to your shopping list.", plugin))
    house = [{"tool": "home_control", "ran": True, "ok": True}]
    check("a house alarm that was set is not corrected",
          not C.unbacked_claim("The alarm is set.", house))
    setting = [{"tool": "change_setting", "ran": True, "ok": True}]
    check("a reminder's sound is a setting, not a reminder",
          not C.unbacked_claim("I've updated your reminder sound.", setting))
    for said in ("If you like, your timer is set the moment you say how long.",
                 "Is your timer running?",
                 "Eggs are on your shopping list.",
                 "You can set a reminder by saying when."):
        check(f"not a claim: {said!r}", not C.unbacked_claim(said, []))


if __name__ == "__main__":
    for fn in (t_months_years_and_fractions, t_make_that_15_minutes, t_move_my_alarm,
               t_calendar_days, t_the_same_call_twice_runs_once, t_keys_may_be_pressed_twice,
               t_a_deny_stops_the_step,
               t_done_means_done):
        print(f"\n--- {fn.__name__} ---")
        fn()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
        sys.exit(1)
