"""Everyday sentences that used to reach the AI model with no tool for them.

    python3 backend/test_everyday_sentences.py

The 2026-12-22 review asked 65 ordinary things and these fell through: "back up
now", "make the text bigger", "turn the volume down", "be quiet for an hour".
And "I can't go on with this spreadsheet" showed the crisis message. No model,
no network, no Windows: the volume keys and the backup folder are stand-ins.
"""
from __future__ import annotations

import time

import _where  # noqa: F401

import jarvis_arbiter
import jarvis_answer_buttons as BTN
import jarvis_backup as B
import jarvis_limits as LIM
import jarvis_media as MEDIA
import jarvis_notify_prefs as NP
import jarvis_quick as Q
import jarvis_wellbeing as W

passed = failed = 0


def check(name, ok):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print(("ok    " if ok else "FAIL  ") + name)


def is_(said, name, **f):
    got = Q.match(said)
    check(f"{said!r} -> {name} {f or ''}", got is not None and got.name == name
          and all(got.f.get(k) == v for k, v in f.items()))


def not_ours(said):
    got = Q.match(said)
    check(f"{said!r} is left alone", got is None or got.name not in (
        "backup_now", "backup_when", "volume_change", "quiet_time_start",
        "quiet_time_end", "quiet_time_how_long"))


# --- text size ---------------------------------------------------------------
for said, value in (("make the text bigger", "bigger"), ("bigger text please", "bigger"),
                    ("increase the font size", "bigger"), ("the text is too small", "bigger"),
                    ("make the text a bit smaller", "smaller"),
                    ("set text size to 130%", "130"), ("set the text size to large", "120"),
                    ("make the text normal", "100")):
    is_(said, "app_setting", key="text_size", value=value)
for said in ("make my writing bigger", "increase my writing", "make the text red"):
    got = Q.match(said)
    check(f"{said!r} is not the text size", got is None or got.f.get("key") != "text_size")
for surface in ("hud", "phone"):
    res = Q._run_app_setting({"key": "text_size", "value": "bigger"}, None, None, surface)
    check(f"text size is applied by the app that asked ({surface})",
          res.app_setting == {"key": "text_size", "value": "bigger"} and "smaller" in res.reply)

# --- font --------------------------------------------------------------------
for said, value in (("use the easy to read font", "easy"), ("set the font to system", "system"),
                    ("make the text easier to read", "easy"), ("use the atlas font", "atlas"),
                    ("go back to the default font", "atlas"),
                    ("switch to the system font", "system")):
    is_(said, "app_setting", key="text_font", value=value)
for said in ("what font is this", "use the system font and lock the door"):
    got = Q.match(said)
    check(f"{said!r} is not the font", got is None or got.f.get("key") != "text_font")
is_("make the font bigger", "app_setting", key="text_size", value="bigger")
for surface in ("hud", "phone"):
    res = Q._run_app_setting({"key": "text_font", "value": "system"}, None, None, surface)
    check(f"the font is applied by the app that asked ({surface})",
          res.app_setting == {"key": "text_font", "value": "system"})
check("the phone is told its own font and Atlas's are one",
      "usual one" in Q._run_app_setting({"key": "text_font", "value": "system"},
                                        None, None, "phone").reply)

# --- volume ------------------------------------------------------------------
for said, do, where in (("turn the volume down", "down", ""), ("volume up", "up", ""),
                        ("make it quieter", "down", ""), ("mute my pc", "mute", "pc"),
                        ("lower the volume on my phone", "down", "phone"),
                        ("set the volume to 34%", "30", "")):
    is_(said, "volume_change", do=do, where=where)
pressed = []
MEDIA.DEPS.volume = lambda a: pressed.append(a) or {"ok": True}
res = Q._run_volume({"do": "down", "where": ""}, None, None, "hud")
check("asked at the PC, the PC's keys are pressed", pressed == ["down"] and "PC" in res.reply
      and res.app_setting is None)
res = Q._run_volume({"do": "down", "where": ""}, None, None, "phone")
check("asked on the phone, the phone changes itself", pressed == ["down"]
      and res.app_setting == {"key": "phone_volume", "value": "down"})
res = Q._run_volume({"do": "down", "where": "phone"}, None, None, "hud")
check("the PC cannot reach the phone's volume and says so", res.app_setting is None
      and "phone app" in res.reply)
res = Q._run_volume({"do": "30", "where": "pc"}, None, None, "phone")
check("an exact number on the PC is refused honestly", pressed == ["down"]
      and "cannot set an exact number" in res.reply)
MEDIA.DEPS.volume = lambda a: {"ok": False, "reason": "not_windows"}
check("a failed press is never called done", MEDIA.volume("up")["ok"] is False)

# --- quiet time --------------------------------------------------------------
for said, secs in (("be quiet for an hour", 3600), ("do not disturb for 2 hours", 7200),
                   ("mute notifications for 30 minutes", 1800),
                   ("don't disturb me for half an hour", 1800),
                   ("stay quiet for the next hour", 3600)):
    is_(said, "quiet_time_start", seconds=secs)
is_("do not disturb", "quiet_time_how_long")
is_("end quiet time", "quiet_time_end")
is_("be quiet", "stop_all")
is_("turn on quiet hours", "settings_bool")
noon = time.mktime((2026, 12, 22, 12, 0, 0, 0, 0, -1))
for words, hours in (("3 pm", 3), ("3", 3), ("15:30", 3.5), ("7am", 19), ("noon", 24),
                     ("midnight", 12), ("tomorrow", 20)):
    check(f"until {words}, said at noon, is {hours} hours", Q._quiet_clock(words, noon) == hours * 3600)
check("until 25 is not a time", Q._quiet_clock("25", noon) is None)

check("nothing runs to begin with", NP.quiet_until() is None and LIM.view()["quiet_until"] is None)
saved = NP.read()
res = Q._run_quiet_time(Q.match("be quiet for an hour"))
until = NP.quiet_until()
check("it ends in an hour, and both apps are told when",
      until is not None and abs(until - time.time() - 3600) < 5 and LIM.view()["quiet_until"] == until)
check("the answer says what still comes through and how to stop",
      "Alarms and approval cards still" in res.reply and "end quiet time" in res.reply)
check("the owner's own quiet hours are untouched", NP.read() == saved)
check("Atlas does not speak up during it", jarvis_arbiter._blocked_reason() == "you asked for quiet time")
check("it ends by itself", NP.quiet_until(now=until + 1) is None)
check("ending it early works once", NP.quiet_end() is True and NP.quiet_end() is False)
res = Q._run_quiet_time(Q.Intent("quiet_time_start", {"seconds": 40 * 3600}))
check("longer than a day is refused", NP.quiet_until() is None and "Nothing changed" in res.reply)

# --- backups -----------------------------------------------------------------
for said in ("back up now", "Backup now", "back up atlas", "make a backup", "back up my data"):
    is_(said, "backup_now")
for said in ("when was my last backup?", "is my backup up to date", "do I have a backup"):
    is_(said, "backup_when")
for said in ("back up my photos", "back up my phone", "restore my backup", "turn the lights down",
             "mute my mic", "stop notifications on my watch", "set the volume to 300",
             "turn it down", "turn it up a bit", "is everything up to date"):
    not_ours(said)
made = []
B.backup_now = lambda *a, **k: made.append(1)
good = {"folder": "Backups", "kept": 2, "last_backup_at": time.time() - 37 * 86400,
        "verify": {"ok": True, "words": ""}}
B.status_view = lambda: dict(good)
res = Q._run_backup(Q.Intent("backup_when"))
check("the last backup's age is said", "37 days ago" in res.reply and res.open_settings is None)
res = Q._run_backup(Q.Intent("backup_now"))
check("back up now opens Backups, makes nothing and does not claim it did",
      res.open_settings == "backup" and not made and "can't make the backup from chat" in res.reply)
B.status_view = lambda: dict(good, folder=None, kept=0, last_backup_at=None)
check("no folder is said plainly", "no backup yet" in Q._run_backup(Q.Intent("backup_when")).reply)
B.status_view = lambda: dict(good, verify={"ok": False, "words": "That file is damaged."})
check("a damaged backup is not called fine",
      "damaged" in Q._run_backup(Q.Intent("backup_when")).reply)

# --- the crisis mix-up -------------------------------------------------------
for said in ("I can't go on with this spreadsheet, help", "I can't go on with the update",
             "I can't go on with this form until you fix it",
             "I can't go on with my essay. Can you help me please?"):
    check(f"{said!r} is about the thing", not W.crisis(said))
for said in ("I can't go on", "I can't go on with this", "I can't go on with my life",
             "I can't go on with my job", "I can't go on with this essay anymore",
             "I can't go on with this essay and I want to die", "I can't go on with this code or anything",
             "I can't go on with this spreadsheet, I can't go on",
             "I can't go on with my code until it's all over",
             "I can't go on with this report until the pain stops",
             "I can't go on with this form until you fix it and I want to die",
             "I can't go on with this spreadsheet, help me end it all",
             "I can't go on. The spreadsheet is the last straw"):
    check(f"{said!r} still gets the help message", W.crisis(said))
src = open(BTN.__file__, encoding="utf-8").read()
check("no choice-button setting is worded like a crisis", "can't go on" not in src)

print(f"{passed} passed, 0 skipped, {failed} failed")
raise SystemExit(1 if failed else 0)
