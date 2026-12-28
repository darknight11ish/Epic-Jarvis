"""test_preapproval.py - a yes given when a task is scheduled (2026-12-27).

    python3 backend/test_preapproval.py

The owner: "Tasks that require my yes, or approval with a finger print or
windows hello that are being scheduled will have atlas get that permission
before actually scheduling the task. And if there are deviations prior to the
task being started or while the task is running, it will pause. I also want
the user to be able to set up acceptable deviations."

Proved here with a moved clock, a recording gate and stand-ins for the program
opener and the updater: one card at scheduling; nothing without a yes; no card
when it comes up unchanged; it stops and asks when something differs; allowed
differences run; loosening asks and tightening does not; an approval ends.
Nothing is opened or updated.
"""
from __future__ import annotations

import json
import sys
import time
import types

import test_schedule_any_job as T   # a throwaway settings folder, check, Clock

S = T.S
# test_schedule_any_job saves rows the old way; this suite is the new way.
S._prepare_ahead = T.PREPARE_AHEAD

import jarvis_preapproval as PA  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_update as U  # noqa: E402

NOW = 1_800_000_000.0
check = T.check

#: What the stand-in program opener and updater say right now.
WORLD = {"target": "notepad.exe", "problem": "", "installed": "0.2.1",
         "published": "0.2.5", "started": []}


def _app_target(name):
    if WORLD["problem"]:
        return None, WORLD["problem"]
    return types.SimpleNamespace(target=WORLD["target"], built=True, kind="app"), ""


S._app_target = _app_target
U.installed = lambda: {"version": WORLD["installed"], "why": ""}
U.published = lambda: {"version": WORLD["published"], "why": ""}
U.backend_folder = lambda: "backend"
U.script_path = lambda: "update-jarvis.ps1"
U._tier_of = lambda a: "ask"
U.start_scheduled = lambda pin: (WORLD["started"].append(dict(pin)) or "Updating.")


def reset():
    WORLD.update(target="notepad.exe", problem="", installed="0.2.1",
                 published="0.2.5", started=[])


def W(**kw):
    reset()
    return T.World(NOW, **kw)


def app(w, text="open notepad", at=10.0, **kw):
    return w.s.add_at("reminder", w.clock.t + at, text,
                      action={"kind": "open-app", "app": "notepad"}, **kw)


def update(w, at=10.0, **kw):
    return w.s.add_at("reminder", w.clock.t + at, "update Atlas",
                      action={"kind": "run-task", "task": "update"}, **kw)


def run_until(w, seconds=20.0):
    w.clock.t += seconds
    del w.events[:]
    w.s.tick()


def offered(w):
    return any(d.get("state") == "open_app" for _k, d in w.events)


def state(w, jid):
    job = w.s.job(jid)
    return None if job is None else job["state"]


def notices(w):
    with w.s._lock, w.s._db() as c:
        return [r[0] for r in c.execute("SELECT text FROM jobs WHERE kind = ?",
                                        (S.NOTICE_KIND,))]


def t_one_card_when_scheduled_and_none_at_its_time():
    w = W(name="pre-ok")
    job = app(w)
    check("scheduling raises one approve-ahead card",
          len(w.cards) == 1 and w.cards[0]["action"] == S.ACTION_SCHEDULE
          and w.cards[0]["detail"].get("ahead") is True, w.cards)
    prompt = w.cards[0]["prompt"]
    for words in ("open the program \u201cnotepad\u201d", "it will not ask again",
                  "stops and asks you first if", "15 minutes late",
                  "If you say no, nothing is scheduled"):
        check(f"the card says {words!r}", words in prompt, prompt)
    check("the card's detail has no words of his", "notepad" not in str(w.cards[0]["detail"]))
    check("approved: it is scheduled and shows what was approved",
          state(w, job["id"]) == "active"
          and w.s.job(job["id"])["approval"]["status"] == "approved", w.s.job(job["id"]))
    run_until(w)
    check("at its time it runs with no new card", offered(w) and len(w.cards) == 1,
          (w.cards, w.events))


def t_no_yes_means_nothing_is_scheduled():
    for answer, tier in (("denied", "ask"), ("timed_out", "ask"), ("approved", "auto")):
        w = W(answer=answer, tier=tier, name=f"pre-{answer}-{tier}")
        job = app(w)
        check(f"{answer}/{tier}: nothing is scheduled", state(w, job["id"]) is None,
              w.s.job(job["id"]))
        run_until(w)
        check(f"{answer}/{tier}: nothing is opened", not offered(w), w.events)


def t_a_different_program_stops_and_asks():
    w = W(name="pre-moved")
    job = app(w)
    WORLD["target"] = "other.exe"
    w.answer = "denied"
    run_until(w)
    check("it did not open", not offered(w), w.events)
    check("it asked, saying why", len(w.cards) == 2
          and "now opens something different" in w.cards[1]["prompt"], w.cards)
    check("refused: it stays, stopped, under Coming up", state(w, job["id"]) == "paused"
          and any("Stopped:" in line for line in w.s.job(job["id"])["approval"]["lines"]),
          w.s.job(job["id"]))
    check("he is told", any("did not run" in t for t in notices(w)), notices(w))
    w.answer = "approved"
    code, out = w.s.act(job["id"], "resume")
    check("Resume asks again rather than running", code == 202 and len(w.cards) == 3,
          (code, out, len(w.cards)))
    check("a yes runs it once, now", offered(w) and state(w, job["id"]) != "paused",
          (w.events, w.s.job(job["id"])))


def t_late_within_and_past_what_he_allowed():
    w = W(name="pre-late-ok")
    app(w)
    run_until(w, 10 * 60)
    check("10 minutes late is fine by default", offered(w) and len(w.cards) == 1, w.cards)
    w = W(name="pre-late")
    app(w)
    w.answer = "denied"
    run_until(w, 3 * 3600)
    check("3 hours late stops and asks", not offered(w) and "late" in w.cards[-1]["prompt"],
          w.cards)
    w = W(name="pre-late-allowed")
    app(w, allow={"late_minutes": PA.ANY_TIME})
    check("the card shows the allowance", "at any later time" in w.cards[0]["prompt"],
          w.cards[0]["prompt"])
    run_until(w, 3 * 3600)
    check("allowed any time: 3 hours late just runs", offered(w) and len(w.cards) == 1,
          w.cards)


def t_looser_asks_and_tighter_does_not():
    w = W(name="pre-allow")
    job = app(w, at=3600.0)
    code, out = w.s.act(job["id"], "allow", fields={"key": "late_minutes", "value": 360})
    check("allowing more lateness raises a card", code == 202 and len(w.cards) == 2,
          (code, out))
    check("... and applies after the yes",
          w.s.approval(job["id"])["allow"]["late_minutes"] == 360, w.s.approval(job["id"]))
    code, out = w.s.act(job["id"], "allow", fields={"key": "late_minutes", "value": 15})
    check("less lateness is at once", code == 200 and len(w.cards) == 2
          and w.s.approval(job["id"])["allow"]["late_minutes"] == 15, (code, out))
    w.answer = "denied"
    w.s.act(job["id"], "allow", fields={"key": "late_minutes", "value": PA.ANY_TIME})
    check("a no leaves it as it was",
          w.s.approval(job["id"])["allow"]["late_minutes"] == 15)
    code, out = w.s.act(job["id"], "allow", fields={"key": "newer_version", "value": True})
    check("an allowance this task does not have is refused", code == 400, (code, out))


def t_an_edit_asks_again():
    w = W(name="pre-edit")
    job = app(w, at=3600.0)
    w.answer = "denied"
    code, _out = w.s.act(job["id"], "edit", fields={"when": w.clock.t + 120})
    check("moving it asks at once", code == 200 and len(w.cards) == 2, w.cards)
    run_until(w, 130)
    check("an unapproved move does not run",
          not offered(w) and "changed after you approved" in w.cards[-1]["prompt"],
          w.cards)


def t_taking_the_action_away_drops_the_approval():
    w = W(name="pre-strip")
    job = app(w, at=3600.0)
    cards = len(w.cards)
    code, out = w.s.act(job["id"], "edit", fields={"action": None})
    check("removing what needed a yes raises no card", code == 200 and len(w.cards) == cards,
          (code, out, w.cards[cards:]))
    check("and leaves no approval behind", not w.s.approval(job["id"]),
          w.s.approval(job["id"]))


def t_repeating_one_skips_on_no_and_ends_after_30_days():
    w = W(name="pre-repeat")
    job = w.s.add_repeat("reminder", {"every": "day", "at": "09:00"}, "open notepad",
                         action={"kind": "open-app", "app": "notepad"})
    check("a repeat asks once when set up", len(w.cards) == 1
          and "30 days" in w.cards[0]["prompt"], w.cards)
    w.clock.t = w.s.job(job["id"])["due"] + 1
    w.s.tick()
    check("first time: no card", len(w.cards) == 1, w.cards)
    WORLD["target"] = "other.exe"
    w.answer = "denied"
    w.clock.t = w.s.job(job["id"])["due"] + 1
    w.s.tick()
    check("a change asks about that time and keeps the schedule",
          len(w.cards) == 2 and state(w, job["id"]) == "active", w.s.job(job["id"]))
    w.answer = "approved"
    w.clock.t = w.s.job(job["id"])["due"] + 1
    w.s.tick()
    w.clock.t = w.s.job(job["id"])["due"] + 1
    w.s.tick()
    check("a yes to the change makes it the approved one (no more cards)",
          len(w.cards) == 3 and w.s.approval(job["id"])["pin"]["target"] == "other.exe",
          w.cards)
    w.answer = "denied"
    w.clock.t += 31 * 86400
    w.s.tick()
    check("after 30 days it stops until he says yes again",
          state(w, job["id"]) == "paused" and "run out" in w.cards[-1]["prompt"],
          w.s.job(job["id"]))


def t_lockdown_stops_it():
    w = W(name="pre-lock")
    app(w)
    w.answer = "denied"
    real = S._lockdown
    S._lockdown = lambda: True
    try:
        run_until(w)
    finally:
        S._lockdown = real
    check("Lockdown on: nothing opens", not offered(w)
          and "Lockdown is on" in w.cards[-1]["prompt"], w.cards)


def t_an_update_is_pinned_to_the_version_shown():
    w = W(name="pre-up")
    update(w)
    card = w.cards[0]
    check("the card names both versions", "from 0.2.1 to 0.2.5" in card["prompt"], card)
    check("it stands in for the update card",
          card["detail"]["for_action"] == "desktop_update"
          and card["detail"]["leaves_this_pc"] is True, card["detail"])
    run_until(w)
    check("unchanged: it updates with no new card",
          WORLD["started"] == [{"what": "update", "from": "0.2.1", "to": "0.2.5"}]
          and len(w.cards) == 1, (WORLD["started"], w.cards))

    w = W(name="pre-up-newer")
    update(w)
    WORLD["published"] = "0.2.9"
    w.answer = "denied"
    run_until(w)
    check("a newer release than shown stops and asks",
          WORLD["started"] == [] and "newer version (0.2.9)" in w.cards[-1]["prompt"],
          w.cards)

    w = W(name="pre-up-newer-ok")
    update(w, allow={"newer_version": True})
    WORLD["published"] = "0.2.9"
    run_until(w)
    check("allowed: the newer one installs with no card",
          len(WORLD["started"]) == 1 and len(w.cards) == 1, w.cards)

    w = W(name="pre-up-older")
    update(w, allow={"newer_version": True})
    WORLD["published"] = "0.2.4"
    w.answer = "denied"
    run_until(w)
    check("an older release than shown never installs by itself",
          WORLD["started"] == [] and "older than" in w.cards[-1]["prompt"], w.cards)


def t_an_update_with_nothing_newer_yet():
    reset()
    WORLD["published"] = "0.2.1"
    w = T.World(NOW, name="pre-up-none")
    update(w)
    check("the card says it waits for the next release",
          "whatever newer signed release" in w.cards[0]["prompt"], w.cards)
    WORLD["published"] = "0.2.2"
    run_until(w)
    check("the release that came out installs", len(WORLD["started"]) == 1, w.cards)


def t_an_update_that_cannot_be_checked_is_not_scheduled():
    w = W(name="pre-up-fail")
    U.published = lambda: {"version": None, "why": "no"}
    try:
        ok, why = T.refused(lambda: update(w), "release page")
    finally:
        U.published = lambda: {"version": WORLD["published"], "why": ""}
    check("it is refused in words, with no card", ok and w.cards == [], (why, w.cards))


def t_routine_parts_are_one_card():
    w = W(name="pre-steps")
    job = w.s.add_at("reminder", w.clock.t + 10, "morning", steps=[
        {"label": "brief me", "offset_min": 0, "ask": {"task": "briefing"}},
        {"label": "again", "offset_min": 5, "ask": {"task": "briefing"}}])
    check("one card names both parts",
          len(w.cards) == 1 and "Part 1" in w.cards[0]["prompt"]
          and "Part 2" in w.cards[0]["prompt"], w.cards)
    check("and it is scheduled", state(w, job["id"]) == "active")


def t_chat_sets_an_update_and_changes_what_may_differ():
    w = W(name="pre-chat")
    def say(text):
        m = Q.match(text, w.clock.t)
        return Q.run(m, w.s, w.clock.t) if m is not None else None
    r = say("update yourself in 4 hours")
    jobs = [j for j in w.s.listed() if (j.get("action") or {}).get("task") == "update"]
    check("chat schedules an update", r is not None and len(jobs) == 1
          and "card on your screen" in r.reply, r and r.reply)
    r = say("let the update run up to 2 hours late")
    check("loosening by chat asks on a card", len(w.cards) == 2 and "card" in r.reply,
          r and r.reply)
    check("... and applies", w.s.approval(jobs[0]["id"])["allow"]["late_minutes"] == 120)
    say("cancel the scheduled update")
    check("cancelled by chat", [j for j in w.s.listed()
                                if (j.get("action") or {}).get("task") == "update"] == [])


def t_the_phone_must_sign_only_for_an_update():
    import jarvis_owner_check as O
    def row(for_action):
        return {"action": "schedule_action",
                "detail": {"ahead": True, "for_action": for_action}}
    check("an update approved ahead stands in for the update card",
          O.stands_in_for(row("desktop_update")) == "desktop_update")
    check("others stand in for nothing stricter", O.stands_in_for(row("schedule_action")) == "")
    check("another card cannot claim it",
          O.stands_in_for({"action": "send_email",
                           "detail": {"ahead": True, "for_action": "desktop_update"}}) == "")


def t_a_damaged_record_runs_nothing():
    w = W(name="pre-damaged")
    job = app(w)
    with w.s._lock, w.s._db() as c:
        c.execute("UPDATE jobs SET approval = ? WHERE id = ?", ("{nonsense", job["id"]))
    run_until(w)
    check("nothing opens on a damaged record", not offered(w), w.events)


def main() -> int:
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"--- {name} ---")
            fn()
    print(f"{len(T.PASSED)} passed, {len(T.FAILED)} failed")
    return 1 if T.FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
