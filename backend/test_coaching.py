#!/usr/bin/env python3
"""test_coaching.py - the coaching dial and pause (jarvis_coaching.py).

What this suite has to prove, and why each row exists:

* the dial has three positions and the default is `gentle`, which is exactly
  what Atlas did before the module existed - a missing or damaged file is the
  default, never a crash and never a quieter or louder Atlas;
* Off and the pause quiet ONLY the three coaching kinds (habit check-in, goal
  check-in, week in review). An alarm, a timer or a reminder is never hushed,
  whatever the dial says - that is the owner's promise in the module's words;
* a pause ends by itself on the day it said, and resuming leaves the dial as it
  was;
* the scheduler sends `"notify": false` for a hushed coaching firing, and the
  goals briefing's "no movement" note follows the dial (14 gentle, 7 firm,
  never when quiet);
* chat and Atlas Live sentences, the settings registry rows and the route all
  reach the same functions; a made-up value is a refusal in words;
* both apps have a Settings control that reads and writes the PC's one route.

Run: py -3 -B backend/test_coaching.py   (with JARVIS_BACKEND cleared)
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

_CFG = tempfile.mkdtemp(prefix="coaching-cfg-")
os.environ["JARVIS_CONFIG_DIR"] = _CFG
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", _CFG)

import jarvis_settings_registry as _chat_card_R  # noqa: E402
# 2026-12-15: a setting change asked for in chat shows a card first (the
# owner's decision, decisions.d/2026-12-15-setting-change-cards.md). This suite
# checks what happens once that card is approved, so the card answers yes
# here; test_chat_change_card.py proves the card itself.
_chat_card_R.CHAT_CARD_GATE = lambda action, detail, prompt: None

PASSED, FAILED = [], []
DAY = 86400.0


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print(f"ok   {name}")
    else:
        FAILED.append(name)
        print(f"FAIL {name}  {detail}")


def fresh():
    folder = tempfile.mkdtemp(prefix="coaching-")
    os.environ["JARVIS_CONFIG_DIR"] = folder
    return Path(folder)


def t_positions_and_default():
    fresh()
    check("three positions", CO.PUSHES == ("off", "gentle", "firm"), repr(CO.PUSHES))
    check("the default is gentle", CO.push() == "gentle", CO.push())
    check("gentle keeps the goals module's own two weeks",
          CO.STALL["gentle"] == G.STALL_DAYS == 14)
    check("nothing is quiet by default", CO.quiet() is False)
    check("not paused by default", CO.pause_state() == {"paused": False, "until": None})


def t_damaged_file_is_the_default():
    folder = fresh()
    (folder / CO.FILE_NAME).write_text("{not json", encoding="utf-8")
    check("a damaged file reads as gentle", CO.push() == "gentle")
    check("a damaged file is not a pause", CO.paused() is False)
    (folder / CO.FILE_NAME).write_text(json.dumps({"push": "loud", "pause": {"until": "x"}}),
                                       encoding="utf-8")
    check("an unknown position reads as gentle", CO.push() == "gentle")
    check("a bad pause day is not a pause", CO.paused() is False)


def t_setting_the_dial():
    fresh()
    check("firm saves", CO.set_push("firm") == "firm" and CO.push() == "firm")
    check("a label is understood", CO.normalize_push("Off - no coaching nudges") == "off")
    check("everyday words are understood",
          CO.normalize_push("strict") == "firm" and CO.normalize_push("normal") == "gentle")
    try:
        CO.set_push("very loud")
        refused = False
    except ValueError:
        refused = True
    check("a made-up position is refused, not defaulted", refused and CO.push() == "firm")
    ok, now, said = CO.handle_set("nonsense")
    check("handle_set refuses in words", not ok and now == "firm" and "off, gentle or firm" in said)


def t_only_coaching_kinds_are_hushed():
    fresh()
    CO.set_push("off")
    for kind in ("habit_checkin", "goal_checkin", "week_review"):
        check(f"off hushes {kind}", CO.hushes(kind) is True)
    for kind in ("alarm", "timer", "reminder", "briefing", "today", "", "habit"):
        check(f"off never hushes {kind or 'an empty kind'}", CO.hushes(kind) is False)
    CO.set_push("gentle")
    check("gentle hushes nothing", not any(CO.hushes(k) for k in CO.HUSHED_KINDS))
    CO.set_push("firm")
    check("firm hushes nothing", not any(CO.hushes(k) for k in CO.HUSHED_KINDS))


def t_pause_and_resume():
    fresh()
    CO.set_push("firm")
    today = dt.date(2026, 12, 14)          # a Monday
    st = CO.pause(7, today=today)
    check("a week's pause ends on the Sunday", st == {"paused": True, "until": "2026-12-20"}, str(st))
    check("paused on its last day", CO.paused(today=dt.date(2026, 12, 20)))
    check("not paused the day after", not CO.paused(today=dt.date(2026, 12, 21)))
    check("a pause hushes the coaching kinds", CO.hushes("habit_checkin", today=today))
    check("a pause never hushes an alarm", not CO.hushes("alarm", today=today))
    check("the dial is kept under a pause", CO.push() == "firm")
    check("no briefing note while paused", CO.stall_days(today=today) == 0)
    check("firm's week is back after the pause", CO.stall_days(today=dt.date(2026, 12, 21)) == 7)
    CO.pause(None)
    check("a pause with no days lasts until resumed",
          CO.pause_state() == {"paused": True, "until": None})
    ok, said = CO.handle_resume()
    check("resume ends it", ok and not CO.paused() and said == "Coaching is back on.", said)
    check("resume leaves the dial", CO.push() == "firm")
    for bad in (0, 91, -1, True, 2.5, "7"):
        try:
            CO.pause(bad)
            refused = False
        except ValueError:
            refused = True
        check(f"a pause of {bad!r} days is refused", refused)
    ok, said = CO.handle_pause(91)
    check("handle_pause refuses in words", not ok and "1 to 90" in said, said)


def t_stall_days_follow_the_dial():
    fresh()
    check("gentle: 14", CO.stall_days() == 14)
    CO.set_push("firm")
    check("firm: 7", CO.stall_days() == 7)
    CO.set_push("off")
    check("off: never", CO.stall_days() == 0)


def t_the_goals_briefing_follows_the_dial():
    import test_goals as TG

    class Clock:
        def __init__(self, t):
            self.t = float(t)

        def __call__(self):
            return self.t

    def stalled_for(push, days):
        fresh()
        CO.set_push(push)
        clock = Clock(1_000_000.0)
        w = TG.World(clock.t)
        w.clock = clock
        w.g.now = clock
        w.sched.now = clock
        g = w.g
        a = g.create("Insulate the garage", [{"step": "Get quotes", "by": ""}], start=False)
        g.accept(a["id"])
        clock.t += days * DAY
        return g.brief_lines(clock())[0]

    row = stalled_for("gentle", 10)
    check("gentle: 10 quiet days is not yet a stall", row["stalled_days"] == 0, str(row))
    row = stalled_for("gentle", 20)
    check("gentle: 20 days is a stall, as before", row["stalled_days"] == 20
          and "No movement for 20 days" in row["line"], str(row))
    row = stalled_for("firm", 10)
    check("firm: 10 days is a stall", row["stalled_days"] == 10, str(row))
    row = stalled_for("off", 40)
    check("off: never a stall note", row["stalled_days"] == 0
          and "No movement" not in row["line"], str(row))
    check("off: the goal and its next step are still listed",
          'next step "Get quotes"' in row["line"], row["line"])


def t_the_scheduler_reads_the_dial():
    import jarvis_schedule as S
    fresh()
    check("gentle: a habit check-in still notifies", S._coaching_hushed("habit_checkin") is False)
    CO.set_push("off")
    check("off: a habit check-in is hushed", S._coaching_hushed("habit_checkin") is True)
    check("off: a reminder is not", S._coaching_hushed("reminder") is False)
    folder = fresh()
    (folder / CO.FILE_NAME).write_text("garbage", encoding="utf-8")
    check("a damaged file never hushes", S._coaching_hushed("habit_checkin") is False)


def t_chat_and_live_sentences():
    import jarvis_quick as Q
    fresh()
    now = time.time()

    def run(text):
        m = Q.match(text, now)
        if m is None or not m.name.startswith(("coaching", "settings_", "feature_state")):
            return None, None
        return m.name, Q.run(m, None, now).reply

    name, said = run("pause coaching for a week")
    check("'pause coaching for a week' pauses for 7 days",
          name == "coaching_pause" and CO.paused()
          and CO.pause_state()["until"] == (dt.date.today() + dt.timedelta(days=6)).isoformat(),
          f"{name} {said}")
    name, said = run("resume coaching")
    check("'resume coaching' resumes", name == "coaching_resume" and not CO.paused(), said)
    name, said = run("pause my nudges until I say so")
    check("'until I say so' has no end day",
          name == "coaching_pause" and CO.pause_state() == {"paused": True, "until": None}, said)
    run("turn coaching back on")
    check("'turn coaching back on' resumes", not CO.paused())
    name, said = run("set coaching to firm")
    check("'set coaching to firm' sets firm", name == "coaching_set" and CO.push() == "firm", said)
    name, said = run("stop nudging me")
    check("'stop nudging me' turns it off", CO.push() == "off", said)
    name, said = run("how hard are you pushing me?")
    check("the status question answers from the file",
          name == "coaching_status" and said.startswith("Coaching is off."), said)
    for text in ("how do I pause a video", "pause the music", "be gentler",
                 "what is coaching", "can you coach me on my resume"):
        m = Q.match(text, now)
        check(f"'{text}' is not a coaching command",
              m is None or not m.name.startswith("coaching"), m and m.name)


def t_the_settings_registry():
    import jarvis_quick as Q
    import jarvis_settings_registry as R
    fresh()
    now = time.time()
    choice = [c for c in R.CHOICE_SETTINGS if c.key == "coaching_push"]
    switch = [b for b in R.BOOL_SETTINGS if b.key == "coaching_paused"]
    check("one choice row for the dial", len(choice) == 1)
    check("one switch row for the pause", len(switch) == 1)
    check("both live in the coaching section",
          choice and switch and choice[0].where == "coaching" and switch[0].section == "coaching")
    check("the section exists", any(s.id == "coaching" for s in R.SECTIONS))
    m = Q.match("set the push dial to firm", now)
    check("the registry's own sentence reaches the dial",
          m is not None and m.name == "settings_choice", m and m.name)
    Q.run(m, None, now)
    check("... and really moves it", CO.push() == "firm")
    check("the row reads the real value", choice[0].now() and "firm" in choice[0].now().lower(),
          str(choice[0].now()))
    m = Q.match("turn on the coaching pause", now)
    Q.run(m, None, now)
    check("turning the pause switch on pauses", CO.paused())
    m = Q.match("turn off the coaching pause", now)
    Q.run(m, None, now)
    check("turning it off resumes", not CO.paused())
    import jarvis_feature_guide as FG
    check("the feature guide reads the pause", FG.read_state("coaching_paused") is False)
    check("the pause is listed as cardless", "coaching_paused" in FG.CARD_FREE_SWITCHES)


def t_the_route():
    fresh()
    code, out = CO.handle_get(CO.STATE_PATH)
    check("GET answers the three choices",
          code == 200 and [c["id"] for c in out["choices"]] == ["off", "gentle", "firm"]
          and out["push"] == "gentle" and out["paused"] is False, str(out)[:200])
    code, out = CO.handle_post(CO.STATE_PATH, {"push": "firm"})
    check("POST push sets it and says so", code == 200 and out["push"] == "firm" and out["said"])
    code, out = CO.handle_post(CO.STATE_PATH, {"pause": True, "days": 3})
    check("POST pause with days", code == 200 and out["paused"] and out["paused_until"])
    code, out = CO.handle_post(CO.STATE_PATH, {"pause": False})
    check("POST pause false resumes", code == 200 and not out["paused"])
    for bad in ({"push": "loud"}, {"volume": 3}, {"push": "off", "pause": True},
                {"days": 3}, {"pause": True, "days": 400}, [], {}):
        code, out = CO.handle_post(CO.STATE_PATH, bad)
        check(f"POST {bad!r} is refused", code == 400, str(code))
    check("the dial is unchanged by the refusals", CO.push() == "firm")
    code, _ = CO.handle_get("/api/coaching/other")
    check("another path is not this route", code == 404)


def t_shipped_and_installed():
    manifest = json.loads((ROOT / "plugins/ready/coaching/plugin.json").read_text(encoding="utf-8"))
    check("the ready folder names this module", manifest.get("module") == "jarvis_coaching"
          and manifest.get("install") == "handler")
    import _where
    check("the module is shipped", "jarvis_coaching.py" in _where.SHIPPED)
    ps = (ROOT / "scripts/apply-patches.ps1").read_text(encoding="utf-8")
    check("apply-patches.ps1 copies it", "'jarvis_coaching.py'" in ps)


def t_both_apps_have_the_control():
    html = (ROOT / "jarvis-desktop/src/settings.html").read_text(encoding="utf-8")
    check("the desktop Settings has a coaching card", 'id="coaching"' in html)
    js = (ROOT / "jarvis-desktop/src/coaching-settings.js").read_text(encoding="utf-8")
    check("the desktop control calls the two commands",
          "get_coaching" in js and "set_coaching" in js)
    rs = (ROOT / "jarvis-desktop/src-tauri/src/coaching.rs").read_text(encoding="utf-8")
    check("the desktop command posts the PC's one route", '"/api/coaching"' in rs)
    kt_dir = ROOT / "jarvis-client/app/src/main/java/com/jarvis/client"
    net = (kt_dir / "net/Coaching.kt").read_text(encoding="utf-8")
    check("the phone reads the same route", '"/api/coaching"' in net)
    screen = (kt_dir / "ui/screens/SettingsScreen.kt").read_text(encoding="utf-8")
    check("the phone Settings draws the coaching control", "CoachingSection(canAct = canAct)" in screen)


def main():
    for fn in (t_positions_and_default,
               t_damaged_file_is_the_default,
               t_setting_the_dial,
               t_only_coaching_kinds_are_hushed,
               t_pause_and_resume,
               t_stall_days_follow_the_dial,
               t_the_goals_briefing_follows_the_dial,
               t_the_scheduler_reads_the_dial,
               t_chat_and_live_sentences,
               t_the_settings_registry,
               t_the_route,
               t_shipped_and_installed,
               t_both_apps_have_the_control,
               ):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - one broken case is one failure
            check(f"{fn.__name__} ran", False, f"{type(exc).__name__}: {exc}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


try:
    import jarvis_coaching as CO
    import jarvis_goals as G
except Exception as exc:  # noqa: BLE001
    print(f"FAIL the module could not be imported: {type(exc).__name__}: {exc}")
    sys.exit(1)

if __name__ == "__main__":
    sys.exit(main())
