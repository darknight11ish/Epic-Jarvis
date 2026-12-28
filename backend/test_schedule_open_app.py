"""test_schedule_open_app.py - opening a program at a set time (2026-12-26).

    python3 backend/test_schedule_open_app.py

The owner's choice: Atlas really opens a PC program at the set time, after his
yes. Proved here, with a moved clock and a recording gate: the chat phrases,
ONE card each time it comes up, nothing without a yes, the desktop window takes
an approved opening ONCE, and no shell, script or path is ever accepted.
Nothing is opened: the opening itself is the desktop app's (open_app.rs).
"""
from __future__ import annotations

import sys
import time

import test_schedule_any_job as T   # a throwaway settings folder, World, check

S = T.S
import jarvis_quick as Q  # noqa: E402

NOW = 1_800_000_000.0
PASSED, FAILED = T.PASSED, T.FAILED
check = T.check


def _set(w, app="notepad", **kw):
    return T.add(w, {"kind": "open-app", "app": app}, f"open {app}", **kw)


def _fire(w, jid_seconds=20.0):
    w.clock.t += jid_seconds
    del w.events[:]
    w.s.tick()


def _offers(w):
    return [d for k, d in w.events if d.get("state") == "open_app"]


def t_a_yes_opens_once():
    w = T.World(NOW, name="open-yes")
    job = _set(w)
    check("saving it asks no card", w.cards == [], w.cards)
    _fire(w)
    check("when it comes up there is ONE card naming the program",
          len(w.cards) == 1 and "open the program \u201cnotepad\u201d on this PC"
          in w.card()["prompt"], w.card())
    check("the card's detail carries no words of the owner's",
          "notepad" not in str(w.card()["detail"]), w.card()["detail"])
    check("a yes tells the desktop window, by id only",
          _offers(w) == [{"id": job["id"], "kind": "job", "state": "open_app"}], w.events)
    check("nothing is said to have run until the window takes it",
          not any(d.get("state") == "ran" for _k, d in w.events), w.events)
    code, out = w.s.take_open(job["id"])
    check("the window gets the program", code == 200 and out["target"] == "notepad.exe"
          and out["built"] is True and out["name"] == "notepad", (code, out))
    check("... once", w.s.take_open(job["id"])[0] == 409)


def t_without_a_yes_nothing_is_offered():
    for answer in ("denied", "timed_out"):
        w = T.World(NOW, answer=answer, name=f"open-{answer}")
        job = _set(w)
        _fire(w)
        check(f"{answer}: nothing is offered", _offers(w) == []
              and w.s.take_open(job["id"])[0] == 409, w.events)
    w = T.World(NOW, tier="auto", name="open-auto")
    job = _set(w)
    _fire(w)
    check("a config line is never the owner's yes", w.cards == [] and _offers(w) == [],
          (w.cards, w.events))


def t_an_offer_nobody_takes_is_said():
    w = T.World(NOW, name="open-late")
    job = _set(w)
    _fire(w)
    w.clock.t += S.OPEN_CLAIM_SECONDS + 1
    check("too late to take", w.s.take_open(job["id"])[0] == 409)
    w = T.World(NOW, name="open-untaken")
    _set(w)
    _fire(w)
    _fire(w, S.OPEN_CLAIM_SECONDS + 1)
    _fire(w, 5.0)
    said = [d for _k, d in w.events if d.get("kind") == S.NOTICE_KIND]
    check("an opening the window never took is told to the owner", said != [], w.events)


def _say(w, text, conv="c"):
    m = Q.match(text, w.clock.t)
    return None if m is None else Q.run(m, w.s, w.clock.t, conversation=conv)


def t_more_ways_to_say_it():
    for phrase, app in (("schedule spotify to open at 5pm", "spotify"),
                        ("have spotify open every day at 9am", "spotify"),
                        ("open spotify at 5pm on weekdays", "spotify"),
                        ("start spotify every monday at 8am", "spotify")):
        m = Q.match(phrase, NOW)
        check(f"{phrase!r} sets an opening",
              m is not None and m.name == "reminder_set" and m.f.get("open_app") == app, m)
    for phrase in ("have the shop open at 9", "have doors open at 7pm",
                   "schedule the store to open at 5pm", "start the car at 8am",
                   "move the gallery opening to 6pm", "cancel the grand opening",
                   "pause spotify", "stop the music"):
        m = Q.match(phrase, NOW)
        check(f"{phrase!r} is left alone",
              m is None or not (m.name.startswith("opening_") or m.f.get("open_app")), m)


def t_changed_by_chat_and_voice():
    w = T.World(NOW, name="open-change")
    _say(w, "every day at 9am open spotify")
    _say(w, "at 5pm open steam")
    r = _say(w, "what programs are set to open")
    check("the list names both, with their times",
          "spotify" in r.reply and "steam" in r.reply and "every day" in r.reply, r.reply)
    _say(w, "pause opening spotify")
    states = {j["action"]["app"]: j["state"] for j in w.s.listed()}
    check("one is paused, the other is not", states == {"spotify": "paused", "steam": "active"},
          states)
    _say(w, "resume the spotify opening")
    check("and resumed", all(j["state"] == "active" for j in w.s.listed()), w.s.listed())
    r = _say(w, "change the steam opening to notepad")
    apps = sorted(j["action"]["app"] for j in w.s.listed())
    check("the program is swapped, words and all",
          apps == ["notepad", "spotify"]
          and sorted(j["text"] for j in w.s.listed()) == ["open notepad", "open spotify"],
          w.s.listed())
    check("none of that raised a card", w.cards == [], w.cards)
    r = _say(w, "move the spotify opening to 10am")
    spotify = [j for j in w.s.listed() if j["action"]["app"] == "spotify"][0]
    check("moving a repeating one asks a card and keeps its days",
          len(w.cards) == 1 and "card" in r.reply and spotify["rule"]["every"] == "day"
          and spotify["rule"]["at"] == "10:00", (r.reply, spotify["rule"]))
    r = _say(w, "change the notepad opening to powershell")
    check("a shell is refused here too",
          r.reply.startswith(S.APP_NO_SHELL) and len(w.s.listed()) == 2, r.reply)
    _say(w, "stop opening spotify")
    _say(w, "cancel the scheduled opening")
    check("both are cancelled, one at a time", w.s.listed() == [], w.s.listed())
    r = _say(w, "pause opening spotify")
    check("nothing to change is said", "nothing was changed" in r.reply, r.reply)


def t_two_that_fit_are_asked_about():
    w = T.World(NOW, name="open-two")
    _say(w, "every day at 9am open spotify")
    _say(w, "at 5pm open spotify")
    r = _say(w, "stop opening spotify")
    check("it asks which, and cancels neither",
          "Which one?" in r.reply and len(w.s.listed()) == 2, r.reply)
    m = Q._take_choice("c", "1", w.clock.t)
    Q.run(m, w.s, w.clock.t, conversation="c")
    check("the pick cancels just that one", len(w.s.listed()) == 1, w.s.listed())


def t_shells_scripts_and_paths_are_refused():
    w = T.World(NOW, name="open-refused")
    for bad in ("cmd", "powershell", "terminal", "command prompt", "registry editor",
                "regedit", "setup.exe", "C:\\x\\a.bat", "a script", "python", "git bash",
                "settings", "task manager", "", "x" * 81, "Ubuntu 22.04 LTS",
                "Cmder", "Anaconda Prompt", "Python 3.12 (64-bit)", "Node.js"):
        got, words = T.refused(lambda: _set(w, bad))
        check(f"refused when saved: {bad[:30]!r}", got, words)
    check("nothing was saved", w.s.listed() == [], w.s.listed())


def t_the_chat_phrases():
    for phrase, app in (("open spotify at 5pm", "spotify"),
                        ("every day at 9am open spotify", "spotify"),
                        ("open spotify every weekday at 8:30", "spotify"),
                        ("tomorrow at 9 open notepad", "notepad"),
                        ("launch notepad in 10 minutes", "notepad"),
                        ("open the calculator at 5pm", "calculator")):
        m = Q.match(phrase, time.time())
        check(f"{phrase!r} is a timed opening of {app}",
              m is not None and m.name == "reminder_set" and m.f.get("open_app") == app,
              m)
    for phrase in ("open spotify", "open the door at 5", "open the blinds at 8am",
                   "open it at 5", "what time does the store open tomorrow",
                   "remind me at 5pm to open spotify"):
        m = Q.match(phrase, time.time())
        check(f"{phrase!r} is not one", m is None or not m.f.get("open_app"), m)


def t_chat_sets_it_up():
    w = T.World(NOW, name="open-chat")
    m = Q.match("every day at 9am open spotify", w.clock.t)
    r = Q.run(m, w.s, w.clock.t)
    rows = w.s.listed()
    check("chat saves a repeating reminder that carries the program",
          len(rows) == 1 and rows[0]["action"] == {"kind": "open-app", "app": "spotify"}
          and rows[0]["repeats"], rows)
    check("and says to approve it on the card now", "card on your screen" in r.reply, r.reply)
    m = Q.match("open powershell at 5pm", w.clock.t)
    r = Q.run(m, w.s, w.clock.t)
    check("a shell asked for in chat is refused in words",
          r.reply == S.APP_NO_SHELL and len(w.s.listed()) == 1, r.reply)


def t_a_job_that_would_do_nothing_is_refused():
    """It used to be accepted, carded and reported "ran" with nothing done."""
    w = T.World(NOW, name="open-job")
    for phrase in ("open notepad", "open spotify on my phone", "turn off the lights"):
        got, words = T.refused(
            lambda: T.add(w, {"kind": "run-task", "job": phrase}))
        check(f"the job {phrase!r} is refused when saved", got, words)
    check("... and says where to go for a program",
          S.resolve_job("open notepad")[1] == S.JOB_USE_OPEN_APP)


def main() -> int:
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"--- {name} ---")
            fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
