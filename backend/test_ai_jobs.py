"""test_ai_jobs.py - scheduled AI jobs by chat and Atlas Live.

    python3 -B backend/test_ai_jobs.py

THE FINDING (the tasks and scheduling review, 2026-12-12): "every Monday at 8
summarize my week" went to the model, which has no tool to schedule anything,
and the reminder action "run a job" refuses anything that needs the model. Now
plain code reads the sentence, a repeating job waits for the scheduler's one
schedule_repeat card, and when it goes off jarvis_ai_jobs reads the owner's
Atlas calendar, reminders and to-do list, asks the local model with no tools,
keeps the answer and sends it as one notification to both apps.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_schedule.py", "jarvis_quick.py", "jarvis_ai_jobs.py",
                "jarvis_local_calendar.py")
_CFG = tempfile.TemporaryDirectory(prefix="jarvis-aijobs-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name
os.environ["JARVIS_CALENDAR_NO_REMINDERS"] = "1"
os.environ["TZ"] = "America/Los_Angeles"
if hasattr(time, "tzset"):
    time.tzset()

import jarvis_ai_jobs as A  # noqa: E402
import jarvis_local_calendar as LC  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-aijobs-"))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome


def world(name, approve=True):
    """A scheduler, an empty Atlas calendar and an answers file of their own;
    Saturday 12 December 2026, 10:41 in the morning."""
    os.environ["JARVIS_CALENDAR_DB"] = str(TMP / f"{name}-calendar.db")
    os.environ["JARVIS_CALENDAR_SETTINGS"] = str(TMP / f"{name}-settings.json")
    os.environ["JARVIS_AI_JOBS_FILE"] = str(TMP / f"{name}-answers.json")
    clock = {"now": S.wall_to_epoch(2026, 12, 12, 10, 41)}
    cards, events = [], []

    def gate(action, detail, prompt):
        cards.append(action)
        return Verdict(approve, "ask", "approved" if approve else "denied")
    s = S.Scheduler(TMP / f"{name}.db", clock=lambda: clock["now"], gate=gate,
                    tier_of=lambda a: "ask", spawn=lambda fn: fn(),
                    publish=lambda k, d: events.append((k, d)))
    return s, clock, cards, events


def say(text, s, clock, **kw):
    return Q.answer(text, sched=s, now=clock["now"], **kw)


def jobs(s):
    return [j for j in s.listed() if j.get("kind") == A.KIND]


def t_sets():
    s, clock, cards, _ = world("set")
    cases = (
        ("every Monday at 8 summarize my week", "summarize my week",
         {"every": "week", "at": "08:00", "days": [0]}),
        ("recap my week every Friday at 5", "recap my week",
         {"every": "week", "at": "17:00", "days": [4]}),
        ("each morning at 7 give me a summary of my day", "give me a summary of my day",
         {"every": "day", "at": "07:00"}),
        ("at 9 every Sunday tell me what's coming up next week",
         "tell me what's coming up next week", {"every": "week", "at": "09:00", "days": [6]}),
        ("schedule a job to list my overdue to-dos every weekday at 8",
         "list my overdue to-dos", {"every": "weekday", "at": "08:00"}),
    )
    for text, ask, rule in cases:
        r = say(text, s, clock)
        got = [j for j in jobs(s) if j.get("text") == ask]
        check(f"{text!r} sets up the job {ask!r}",
              r is not None and r.intent == "ai_job_set" and len(got) == 1
              and got[0].get("rule") == rule, (r and r.reply, [(j.get('text'), j.get('rule')) for j in jobs(s)]))
    check("each repeating job raised the one schedule_repeat card",
          cards == ["schedule_repeat"] * len(cases), cards)
    r = say("summarize my week every monday at 8am", s, clock)
    check("the same job again is not added twice",
          r.intent == "ai_job_set" and "already have" in r.reply
          and len([j for j in jobs(s) if j.get("text") == "summarize my week"]) == 1, r.reply)
    r = say("tomorrow at 8 summarize my day", s, clock)
    one = [j for j in jobs(s) if j.get("text") == "summarize my day"]
    check("a one-off job with a clock needs no card",
          r.intent == "ai_job_set" and len(one) == 1 and not one[0].get("repeats")
          and len(cards) == len(cases), (r.reply, cards))


def t_not_jobs():
    s, clock, _, _ = world("not")
    for text in ("tell me what's on my calendar tomorrow", "what's on my calendar tomorrow",
                 "summarize my week", "set up my morning briefing for 7am",
                 "search once a week for pixel 11 updates", "tell me when an email from sam arrives"):
        r = say(text, s, clock)
        check(f"{text!r} is not an AI job", r is None or not r.intent.startswith("ai_job"),
              r and r.intent)
    check("none of them saved a job", jobs(s) == [])
    r = say("every Monday at 8 remind me to take out the trash", s, clock)
    check("the time said first still makes a reminder",
          r is not None and r.intent == "reminder_set"
          and any(j.get("kind") == "reminder" and j.get("text") == "take out the trash"
                  for j in s.listed()), r and r.reply)


def t_refusals():
    s, clock, cards, _ = world("refuse")
    for text, word in (("check the weather every hour", "weather"),
                       ("every day at 9 check my email", "email"),
                       ("every hour check the news", "news")):
        r = say(text, s, clock)
        check(f"{text!r} is refused, naming what it cannot read",
              r is not None and r.intent == "ai_job_set" and word in r.reply.lower()
              and ", not " in r.reply, r and r.reply)
    r = say("schedule a job to clean my downloads every sunday", s, clock)
    check("a job that would act is refused in plain words",
          r is not None and r.intent == "ai_job_refuse" and "cannot do things" in r.reply,
          r and r.reply)
    r = say("schedule a job to summarize my week", s, clock)
    check("a job with no time asks when", r is not None and "When should" in r.reply,
          r and r.reply)
    check("nothing was saved and no card was raised", jobs(s) == [] and cards == [])
    r = say("every Monday at 8 summarize my week", s, clock, private=True)
    check("a private chat sets nothing up", jobs(s) == [], r and r.reply)


def t_runs_and_delivers():
    s, clock, _, events = world("run")
    LC.handle_add({"title": "Dentist", "date": "2026-12-14", "time": "15:00"})
    s.add_at("reminder", clock["now"] + 3600, "call the bank")
    s.add_todo("buy milk")
    say("every Monday at 8 summarize my week", s, clock)
    jid = jobs(s)[0]["id"]
    asked = []
    A.ASK_FACTORY = lambda: ((lambda p: asked.append(p) or "**Busy week.** Dentist Monday."), None)
    try:
        out = A.run(jid, s)
    finally:
        A.ASK_FACTORY = A.default_ask
    prompt = asked[0] if asked else ""
    check("the model is given the calendar, the reminders and the to-do list",
          "Dentist" in prompt and "call the bank" in prompt and "buy milk" in prompt
          and "summarize my week" in prompt,
          prompt[:400])
    check("the model is told to use only that information and make nothing up",
          "ONLY the information below" in prompt and "Never make up" in prompt)
    check("the answer loses its markdown marks", out["answer"] == "Busy week. Dentist Monday.",
          out)
    fired = [d for k, d in events if k == "schedule" and d.get("id") == jid
             and d.get("state") == "fired"]
    check("one notifying event carries the answer to both apps",
          len(fired) == 1 and fired[0].get("notify") is True
          and fired[0].get("text") == out["answer"], fired)
    check("the answer is kept and read back", (A.last_answer(jid) or {}).get("answer")
          == out["answer"])
    import jarvis_task_control as TC
    runs = [h for h in TC.history(100) if h.get("kind") == "scheduled" and h.get("job") == jid]
    check("the run is on the Recent list, without the owner's words",
          len(runs) == 1 and runs[0]["outcome"] == "done"
          and "week" not in str(runs[0]), runs)
    view = s.job(jid)
    check("Coming up shows the newest answer under the job",
          "Busy week" in str(view.get("note") or ""), view.get("note"))
    r = say("what did the summarize job say", s, clock)
    check("chat reads the last answer back, kept private",
          r.intent == "ai_job_last" and "Busy week" in r.reply and r.private, r.reply)


def t_fires_on_time():
    s, clock, _, events = world("fire")
    say("every Monday at 8 summarize my week", s, clock)
    jid = jobs(s)[0]["id"]
    A.ASK_FACTORY = lambda: ((lambda p: "All clear."), None)
    real_get = S.get
    S.get = lambda: s
    try:
        clock["now"] = S.wall_to_epoch(2026, 12, 14, 8, 0) + 5
        s.tick() if hasattr(s, "tick") else s._tick()
    finally:
        A.ASK_FACTORY = A.default_ask
        S.get = real_get
    fired = [d for k, d in events if k == "schedule" and d.get("id") == jid
             and d.get("state") == "fired"]
    check("going off sends a silent event, then the answer",
          len(fired) == 2 and fired[0].get("notify") is False
          and fired[1].get("notify") is True and fired[1].get("text") == "All clear.", fired)


def t_no_model():
    s, clock, _, events = world("nomodel")
    LC.handle_add({"title": "Dentist", "date": "2026-12-14", "time": "15:00"})
    say("tomorrow at 8 summarize my day", s, clock)
    jid = jobs(s)[0]["id"]
    A.ASK_FACTORY = lambda: (None, "no AI model is set up on this PC")
    try:
        out = A.run(jid, s)
    finally:
        A.ASK_FACTORY = A.default_ask
    check("with no model the owner still hears, with the reason and the plain list",
          not out["ok"] and "no AI model is set up" in out["answer"]
          and "Dentist" in out["answer"], out)


def t_manage():
    s, clock, _, _ = world("manage")
    say("every Monday at 8 summarize my week", s, clock)
    say("every day at 9 list my overdue to-dos", s, clock)
    r = say("what AI jobs do I have", s, clock)
    check("the list names both jobs",
          r.intent == "ai_job_list" and "summarize my week" in r.reply
          and "overdue" in r.reply and r.private, r.reply)
    r = say("pause the summarize my week job", s, clock)
    j = [x for x in jobs(s) if x["text"] == "summarize my week"][0]
    check("pause pauses that one job", r.intent == "ai_job_act" and j["state"] == "paused",
          r.reply)
    r = say("resume the summarize job", s, clock)
    j = [x for x in jobs(s) if x["text"] == "summarize my week"][0]
    check("resume turns it back on", j["state"] == "active", r.reply)
    asked = []
    A.ASK_FACTORY = lambda: ((lambda p: asked.append(p) or "Nothing overdue."), None)
    try:
        r = say("run the overdue job now", s, clock)
    finally:
        A.ASK_FACTORY = A.default_ask
    check("run now runs it once", r.intent == "ai_job_act" and len(asked) == 1, r.reply)
    r = say("delete all my ai jobs", s, clock)
    check("a bulk delete is refused", r is not None and r.intent == "bulk" and len(jobs(s)) == 2,
          r and r.reply)
    r = say("delete the summarize my week job", s, clock)
    check("delete removes exactly one", r.intent == "ai_job_act" and len(jobs(s)) == 1, r.reply)
    r = say("cancel the gardening job", s, clock)
    check("a job that is not there says so", "No AI job matches" in r.reply, r.reply)


def t_live():
    s, clock, cards, _ = world("live")
    r = say("every Monday at 8 summarize my week", s, clock, live=True)
    check("Atlas Live sets a job up through the same path",
          r is not None and r.intent == "ai_job_set" and len(jobs(s)) == 1, r and r.reply)


def t_card_note():
    k = S.KINDS.get(A.KIND)
    check("the kind is registered, repeatable, and silent until the answer",
          k is not None and k.repeatable and not k.notify and k.owner_listed)
    check("the card says it reads locally and cannot act",
          any("no tools" in line for line in A.CARD_NOTE)
          and any("this PC" in line for line in A.CARD_NOTE))
    check("Atlas, not the old name, in what a person reads",
          "Jarvis" not in A.LOCK_SCREEN + " ".join(A.CARD_NOTE) + A.NOUN)


def main():
    for fn in (t_sets, t_not_jobs, t_refusals, t_runs_and_delivers, t_fires_on_time,
               t_no_model, t_manage, t_live, t_card_note):
        try:
            fn()
        except Exception:                                       # noqa: BLE001
            FAILED.append(fn.__name__)
            print("FAIL", fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
