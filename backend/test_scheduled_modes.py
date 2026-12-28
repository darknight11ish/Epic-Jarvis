"""Scheduled modes (jarvis_scheduled_modes.py): one card at set-up, then the
listed steps run; Internet steps are covered until something differs;
nothing else is allowed.

Run: python test_scheduled_modes.py
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _where  # noqa: E402

_where.require_shipped("jarvis_scheduled_modes.py", "jarvis_schedule.py", "jarvis_quick.py")

TMP = tempfile.mkdtemp(prefix="modes-")
os.environ["OPENJARVIS_CONFIG_DIR"] = os.environ["JARVIS_CONFIG_DIR"] = TMP
os.environ["JARVIS_SCHEDULE_DB"] = os.path.join(TMP, "schedule.db")
os.environ["JARVIS_SCHEDULED_MODES_FILE"] = os.path.join(TMP, "modes.json")

import jarvis_presets  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402
import jarvis_scheduled_modes as M  # noqa: E402

FAILED = []


def check(name, ok, why=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {why}"))
    if not ok:
        FAILED.append(name)


class World:
    def __init__(self):
        self.t = time.mktime((2026, 12, 22, 8, 0, 0, 0, 0, -1))
        self.answer = "approved"
        self.cards, self.events, self.ran, self.presets = [], [], [], []
        self.spawned = []
        self.sched = S.Scheduler(path=Path(TMP) / f"s{id(self)}.db", clock=lambda: self.t,
                                 gate=self.gate, tier_of=lambda a: "ask",
                                 spawn=self.spawned.append, publish=self.publish)
        M.S._SCHED = self.sched
        S.get = lambda: self.sched

    def gate(self, action, detail, prompt):
        self.cards.append((action, prompt))
        ok = self.answer == "approved"
        return SimpleNamespace(allowed=ok, tier="ask", outcome=self.answer)

    def publish(self, kind, data):
        self.events.append(data)

    def drain(self):
        while self.spawned:
            self.spawned.pop(0)()

    def say(self, text):
        intent = Q.match(text, self.t)
        return Q.run(intent, self.sched, self.t) if intent else None


def fake_preset(body, *, owner_ui, keep_alive=None):
    W.presets.append((body["preset"], owner_ui))
    return 200, {"ok": True}


jarvis_presets._apply_body = fake_preset
_real_run = Q.run


def fake_run(intent, sched, now, conversation=None, **kw):
    if conversation == M.CONVERSATION:
        W.ran.append((intent.name, intent.f.get("key"), intent.f.get("on")))
        return Q.Result("Done.", intent.name)
    return _real_run(intent, sched, now, conversation=conversation, **kw)


Q.run = fake_run

# --- set up: one card, listing every step; nothing runs before the yes -----
W = World()
r = W.say("every day at 9am switch to the coding preset and turn off web search")
check("chat sets it up", r is not None and r.intent == "mode_set", r and r.reply)
jobs = M.setups(W.sched)
check("it waits for its card", [j["state"] for j in jobs] == ["waiting"], jobs)
W.t += 2 * 3600
W.sched.tick()
check("nothing runs while it waits", not W.presets and not W.ran)
W.t -= 2 * 3600
W.drain()
check("exactly one card", [a for a, _ in W.cards] == [S.ACTION], W.cards)
card = W.cards[0][1]
for bit in ("1. switch to the coding preset", "2. turn off web search",
            "turns web search OFF", "standing approval", "fingerprint"):
    check(f"the card says {bit!r}", bit in card, card)
job = M.setups(W.sched)[0]
check("approved: active", job["state"] == "active", job)

# --- it goes off: covered steps run, with no further card -------------------
W.t = job["due"] + 1
W.sched.tick()
W.drain()
check("the preset is applied on the owner's own road",
      W.presets == [("coding", True)], W.presets)
check("the setting step runs", W.ran == [("settings_bool", "web_search", False)], W.ran)
check("no second card", len(W.cards) == 1, W.cards)
jid = M.setups(W.sched)[0]["id"]
before = list(W.presets)
for preset, job_id, why in (("general", jid, "a preset the mode does not name"),
                            ("cloud", jid, "the cloud"),
                            ("coding", "no-such-job", "a job that does not exist")):
    code, out = jarvis_presets.apply_for_scheduled_mode(preset, job_id)
    check(f"no uncarded switch for {why}", code == 409 and W.presets == before, out)
told = [e for e in W.events if e.get("notify") is True]
check("the owner is told what ran", told and "coding" in told[-1]["text"], W.events)

# --- a time missed while the PC was off is skipped --------------------------
W.t = M.setups(W.sched)[0]["due"] + 3600
W.sched.tick()
W.drain()
check("late: nothing runs", len(W.presets) == 1, W.presets)

# --- pause, by chat ---------------------------------------------------------
r = W.say("pause the coding scheduled mode")
check("paused by chat", M.setups(W.sched)[0]["state"] == "paused", r.reply)
W.t += 3 * 86400
W.sched.tick()
W.drain()
check("paused: nothing runs", len(W.presets) == 1)
W.say("resume the coding scheduled mode")
check("resume needs no new card", M.setups(W.sched)[0]["state"] == "active"
      and len(W.cards) == 1)

# --- editing is refused -----------------------------------------------------
jid = M.setups(W.sched)[0]["id"]
code, out = W.sched.act(jid, "edit", fields={"text": "turn on web search"})
check("it cannot be edited", code == 409, out)
r = W.say("delete the coding scheduled mode")
check("deleted by chat", M.setups(W.sched) == [], r.reply)

# --- denied: nothing is set up ----------------------------------------------
W = World()
W.answer = "denied"
W.say("every day at 11pm turn off web search")
W.drain()
check("denied: gone", M.setups(W.sched) == [])

# --- an Internet step is covered by the set-up card (2026-12-27) ------------
PINS = {"news": "feeds-1", "weather": "home"}
M.pin_now = lambda: dict(PINS)
W = World()
W.say("every day at 9am turn on quiet hours then tell me the weather")
W.drain()
job = M.setups(W.sched)[0]
check("the card says it covers the Internet step", "This card covers it" in W.cards[0][1],
      W.cards[0][1])
check("the job shows what was approved",
      job.get("approval", {}).get("status") == "approved", job)


def fire():
    W.t = M.setups(W.sched)[0]["due"] + 1
    W.sched.tick()
    W.drain()


def ran(name="weather_now"):
    return [n for n, _, _ in W.ran].count(name)


fire()
check("it runs with no second card", len(W.cards) == 1 and ran() == 1, (W.cards, W.ran))
PINS["news"] = "feeds-2"
W.answer = "denied"
fire()
check("a changed news list asks with its own card",
      [a for a, _ in W.cards] == [S.ACTION, S.ACTION_SCHEDULE]
      and "news feeds changed" in W.cards[-1][1], W.cards)
check("denied: the weather did not run, the rest did",
      ran() == 1 and ran("settings_bool") == 2, W.ran)
W.answer = "approved"
fire()
check("approved: it runs once", ran() == 2 and len(W.cards) == 3, (W.cards, W.ran))
fire()
check("and the yes covers it from then on", ran() == 3 and len(W.cards) == 3, W.cards)
W.t += 31 * 86400
jid = M.setups(W.sched)[0]["id"]
check("30 days later the Internet step asks again", "run out" in " ".join(M._covered(W.sched, jid)),
      M._covered(W.sched, jid))

# --- a step that does not work stops the rest -------------------------------
W = World()
W.say("every day at 9am switch to the coding preset and turn off web search")
W.drain()
good = jarvis_presets._apply_body
jarvis_presets._apply_body = lambda body, **kw: (409, {"ok": False, "error": "No."})
W.answer = "denied"
fire()
check("the steps after it wait for you",
      W.ran == [] and "step 1 did not work" in W.cards[-1][1], (W.ran, W.cards))
jid = M.setups(W.sched)[0]["id"]
code, out = W.sched.act(jid, "allow", fields={"key": "keep_going", "value": True})
check("letting it carry on is looser, so it asks", code == 202, (code, out))
W.answer = "approved"
W.drain()
check("... and is kept after a yes",
      W.sched.approval(jid)["allow"]["keep_going"] is True, W.sched.approval(jid))
cards = len(W.cards)
fire()
check("now it carries on, with no card",
      [n for n, _, _ in W.ran] == ["settings_bool"] and len(W.cards) == cards,
      (W.ran, W.cards))
code, out = W.sched.act(jid, "allow", fields={"key": "keep_going", "value": False})
check("turning it off again is at once", code == 200
      and W.sched.approval(jid)["allow"]["keep_going"] is False, (code, out))
jarvis_presets._apply_body = good

# --- a mode set up before 2026-12-27 asks every time ------------------------
W = World()
W.say("every day at 9am turn on quiet hours then tell me the weather")
W.drain()
jid = M.setups(W.sched)[0]["id"]
W.sched._keep_approval(jid, None)
fire()
check("older mode: its own card",
      [a for a, _ in W.cards] == [S.ACTION, S.ACTION_SCHEDULE] and ran() == 1, W.cards)


def slow(action, detail, prompt):
    W.t += 2 * 3600
    return SimpleNamespace(allowed=True, tier="ask", outcome="approved")


W.sched._gate = slow
W.ran.clear()
fire()
check("a late yes runs nothing", ran() == 0, W.ran)

# --- what is refused --------------------------------------------------------
W = World()
for text in ("every day at 9am turn off web search then delete my files",
             "every day at 9am turn off web search and send an email to Sam",
             "every day at 9am turn off web search then send an email to Sam",
             "every day at 9am turn off web search then turn on lights without a card",
             "every day at 9am switch to the cloud preset"):
    r = W.say(text)
    check(f"not set up: {text}", M.setups(W.sched) == [] and not W.cards,
          r and r.reply)

I = Q.Intent
for intent in (I("settings_bool", {"key": "lights_without_card", "on": True}),
               I("settings_bool", {"key": "ask_before_every_search", "on": False}),
               I("settings_bool", {"key": "learn_sensitive_topics", "on": True}),
               I("settings_tool", {"tool": "email_read", "on": True}),
               I("lockdown_off", {}), I("forget_range", {}), I("backup_now", {}),
               I("routine_run", {"name": "x"}), I("mode_set", {})):
    check(f"never: {intent.name} {intent.f}", M.classify(intent) is None)

# --- the apps' route, and no one-off without a card -------------------------
code, out = S.handle_add({"kind": "mode", "text": "turn off web search"})
check("the app route needs a repeat", code == 400, out)
code, out = S.handle_add({"kind": "mode", "text": "turn off web search",
                          "repeat": {"every": "day", "at": "23:00"}})
check("the app route waits for the card", code == 202 and out.get("waiting"), out)
one = W.sched.add_at("mode", W.t + 60, "turn off web search")
W.t += 61
W.sched.tick()
del W.spawned[:-1]
W.ran.clear()
W.drain()
check("a one-off of this kind runs nothing", W.ran == [], W.ran)

# --- chat words that keep their old meaning ---------------------------------
for text, name in (("every monday at 8 summarize my week", "ai_job_set"),
                   ("remind me every day at 9am to stretch", "reminder_set"),
                   ("turn off web search", "settings_bool")):
    got = Q.match(text, W.t)
    check(f"unchanged: {text}", got is not None and got.name == name, got)

shutil.rmtree(TMP, ignore_errors=True)
print("FAILED: " + ", ".join(FAILED) if FAILED else "all passed")
sys.exit(1 if FAILED else 0)
