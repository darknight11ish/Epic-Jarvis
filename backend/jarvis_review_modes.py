"""jarvis_review_modes.py - WHEN the self-review may start by itself (2026-12-21).

Three ways to have it, and the owner may combine them:

  * "Only when I ask" - always on, and the default. "Run now" and "run a
    self-review" work in every setup.
  * "In quiet hours, when the PC is idle" - inside the quiet-hours window and
    with nobody at the keyboard.
  * "Whenever the PC is idle" - at any hour, with nobody at the keyboard.

Choose both automatic ones and it runs whenever the PC is idle (that already
includes quiet hours). Choose neither and it only runs when asked.

THREE TRAPS, each checked rather than assumed:

  1. STANDBY UNLOADS THE MODELS. An automatic run never wakes Atlas: it does
     not start in Quiet or Standby, and the runner skips a model step on
     standby, so a review never loads a model behind the owner's back.
  2. `[power] schedule_enabled` IS OFF BY DEFAULT, so `jarvis_power`'s quiet
     hours never fire on a fresh install. This module reads the window's two
     times (`[notifications] quiet_start`/`quiet_end`, 22:00 to 07:00 unless
     changed) and applies them whether or not that notifications switch is on.
  3. `jarvis_power.idle_seconds()` ONLY COUNTS CHATTING (it resets when Atlas
     is spoken to, never on a key), so it would say "idle" while the owner
     types in another program. This module asks Windows itself
     (GetLastInputInfo: the last keyboard or mouse input in this login
     session). If Windows cannot answer, the keyboard is "not seen" and an
     automatic run does not start - never guessed idle. `view()` says so.

PAUSING WHILE TYPING. A run stops between steps (and inside a long step) when
any keyboard or mouse input arrives, when the owner chats with Atlas, or when
Atlas leaves Active. The steps it had not reached wait for the next look.

WHAT IT DOES NOT DO. It starts nothing but the review, and the review only
suggests. The look is hourly (the scheduler's own floor for a repeating job).
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import jarvis_review_runner as R

KIND = "self_review"

#: Nobody at the keyboard or mouse for this long before an automatic run starts.
IDLE_TO_START_S = 5 * 60
#: Input this recent means somebody is there: the run stops.
PAUSE_IF_INPUT_WITHIN_S = 10

MODES = ("quiet_idle", "any_idle")

WORDS = {
    "title": "Atlas reviews itself",
    "detail": ("Atlas looks over its own tools and features and lists suggestions. It never "
               "changes anything by itself. \"Run now\" always works."),
    "asked": "Only when I ask",
    "asked_detail": "Always on. Say \"run a self-review\" or press Run now.",
    "quiet_idle": "In quiet hours, when the PC is idle",
    "quiet_idle_detail": ("Starts by itself during your quiet hours when nobody is using the "
                          "keyboard or mouse. Stops as soon as you touch them."),
    "any_idle": "Whenever the PC is idle",
    "any_idle_detail": ("Starts by itself at any hour once the keyboard and mouse have been "
                        "still for 5 minutes. Stops as soon as you touch them."),
    "keyboard_unseen": ("Windows would not say when the keyboard was last used, so automatic "
                        "runs wait. Run now still works."),
}


# --------------------------------------------------------------------------
#   The choice
# --------------------------------------------------------------------------

_LOCK = threading.Lock()


def _file() -> Path:
    return R._config_dir() / "self-review-modes.json"


def modes() -> dict:
    """{"quiet_idle": bool, "any_idle": bool}. Missing or damaged: both off,
    so a bad file can only mean "only when I ask"."""
    out = {m: False for m in MODES}
    try:
        doc = json.loads(_file().read_text(encoding="utf-8"))
        for m in MODES:
            out[m] = doc.get(m) is True
    except Exception:                                   # noqa: BLE001
        pass
    return out


def set_mode(name: str, on: bool) -> dict:
    """ONE mode on or off. Cardless either way: a mode only lets a review that
    suggests things start by itself."""
    if name not in MODES:
        raise ValueError("mode must be one of: " + ", ".join(MODES))
    with _LOCK:
        cur = modes()
        cur[name] = bool(on)
        p = _file()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(cur), encoding="utf-8")
        os.replace(tmp, p)
    ensure_job()
    return modes()


def set_only_when_asked() -> dict:
    for m in MODES:
        set_mode(m, False)
    return modes()


# --------------------------------------------------------------------------
#   The signals
# --------------------------------------------------------------------------

def keyboard_idle_seconds() -> Optional[float]:
    """Seconds since the last keyboard or mouse input in this Windows login
    session, or None when Windows cannot say (not Windows, no desktop session,
    a refused call). Never `jarvis_power.idle_seconds`, which counts chats."""
    try:
        import ctypes
        from ctypes import wintypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        now_ms = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
        return max(0.0, ((now_ms - info.dwTime) & 0xFFFFFFFF) / 1000.0)
    except Exception:                                   # noqa: BLE001
        return None


def quiet_window() -> tuple:
    """("22:00", "07:00") - the quiet-hours times, whether or not the
    notifications quiet-hours switch is on."""
    try:
        import jarvis_notify_prefs as NP
        got = NP.read()
        return got["quiet_start"], got["quiet_end"]
    except Exception:                                   # noqa: BLE001
        return "22:00", "07:00"


def in_quiet_hours(now: Optional[datetime] = None, window: Optional[tuple] = None) -> bool:
    start, end = window or quiet_window()
    try:
        sh, sm = (int(x) for x in start.split(":"))
        eh, em = (int(x) for x in end.split(":"))
    except Exception:                                   # noqa: BLE001
        return False
    t = (now or datetime.now()).time()
    a, b = t.replace(hour=sh, minute=sm, second=0, microsecond=0), \
        t.replace(hour=eh, minute=em, second=0, microsecond=0)
    if a <= b:
        return a <= t < b
    return t >= a or t < b                              # crosses midnight


def _power_mode() -> str:
    try:
        import jarvis_power
        return str(jarvis_power.current())
    except Exception:                                   # noqa: BLE001
        return "active"


def _chatting() -> bool:
    try:
        import jarvis_backoff
        return jarvis_backoff.get().quiet_for() > 0
    except Exception:                                   # noqa: BLE001
        return False


def _other_work() -> str:
    """Something else is being done: a task, a Live call, a card on screen."""
    try:
        import jarvis_power
        return str(jarvis_power.in_flight() or "")
    except Exception:                                   # noqa: BLE001
        return ""


# --------------------------------------------------------------------------
#   The decisions
# --------------------------------------------------------------------------

def may_start(*, chosen: Optional[dict] = None, idle: Optional[Callable] = None,
              now: Optional[datetime] = None, power: Callable = _power_mode,
              chatting: Callable = _chatting, busy: Callable = _other_work,
              quiet: Optional[Callable] = None) -> tuple:
    """(True, "") when an automatic run may begin now, else (False, why)."""
    chosen = modes() if chosen is None else chosen
    if not any(chosen.values()):
        return False, "only when asked"
    mode = power()
    if mode != "active":
        return False, f"Atlas is on {mode}"
    if chatting():
        return False, "you are chatting"
    other = busy()
    if other:
        return False, other
    secs = (idle or keyboard_idle_seconds)()
    if secs is None:
        return False, "the keyboard cannot be seen"
    if secs < IDLE_TO_START_S:
        return False, "the PC is in use"
    inside = (quiet or in_quiet_hours)(now)
    if not chosen["any_idle"] and not inside:
        return False, "it is not quiet hours"
    return True, ""


def stop_reason(*, idle: Optional[Callable] = None, power: Callable = _power_mode,
                chatting: Callable = _chatting) -> str:
    """Why a run that has started must stop now ("" = carry on)."""
    secs = (idle or keyboard_idle_seconds)()
    if secs is not None and secs < PAUSE_IF_INPUT_WITHIN_S:
        return "you started using the PC"
    if chatting():
        return "you started chatting"
    mode = power()
    if mode != "active":
        return f"Atlas went on {mode}"
    return ""


# --------------------------------------------------------------------------
#   The memory tidy's gates (2026-12-21)
# --------------------------------------------------------------------------
# The overnight memory tidy (jarvis_tidy.py) has its own switch and its own
# once-a-day look; it only ever raises cards. These two functions add the same
# idle rules to it. They are registered on jarvis_tidy.HOLDS / STOPS and only
# ever make the tidy WAIT:
#   hold  - Windows says there was keyboard or mouse input in the last 5
#           minutes: try again next hour. If Windows cannot say, the tidy is NOT
#           held (it ran before this existed, and it only raises cards - the
#           review itself fails the other way because it is new).
#   stop  - input in the last 10 seconds ends the look between its parts; what
#           was done is kept and the day is not counted, so it carries on later.

def tidy_hold() -> str:
    secs = keyboard_idle_seconds()
    if secs is not None and secs < IDLE_TO_START_S:
        return "the PC is in use"
    return ""


def tidy_stop() -> str:
    secs = keyboard_idle_seconds()
    if secs is not None and secs < PAUSE_IF_INPUT_WITHIN_S:
        return "you started using the PC"
    return ""


def register_tidy_gates() -> bool:
    try:
        import jarvis_tidy as T
    except Exception:                                   # noqa: BLE001 - not on this PC
        return False
    if tidy_hold not in T.HOLDS:
        T.HOLDS.append(tidy_hold)
    if tidy_stop not in T.STOPS:
        T.STOPS.append(tidy_stop)
    return True


register_tidy_gates()


# --------------------------------------------------------------------------
#   The scheduler job (one hourly look, only while a mode is on)
# --------------------------------------------------------------------------

def look(*, spawn: Optional[Callable] = None, **signals) -> str:
    """One hourly look. Returns what it did, in a word."""
    if R.running():
        return "already running"
    ok, why = may_start(**signals)
    if not ok:
        return why
    R.run_in_background("auto", gate=stop_reason, spawn=spawn)
    return "started"


def ensure_job(sched=None) -> str:
    """ON: one hourly look. OFF: none. "added", "kept", "removed" or ""."""
    try:
        if sched is None:
            import jarvis_schedule
            sched = jarvis_schedule.get()
        have = sched.jobs_of(KIND)
        if not any(modes().values()):
            for jid in have:
                sched.act(jid, "delete")
            return "removed" if have else ""
        if have:
            for jid in have[1:]:
                sched.act(jid, "delete")
            return "kept"
        start = time.time() + 3600.0
        sched.add_repeat(KIND, {"every": "hours", "hours": 1, "start": start}, source="self_review")
        return "added"
    except Exception:                                   # noqa: BLE001
        return ""


def _on_fire(job_id: str) -> None:
    if not any(modes().values()):
        ensure_job()
        return
    look()


try:
    import jarvis_schedule as _S
    _S.register_kind(KIND, "self-review", "Atlas: self-review.", has_text=False,
                     on_fire=_on_fire, owner_listed=False, notify=False, silent=True,
                     single=True, repeatable=True, plain_repeat=True)
    _S.after_start(lambda: ensure_job())
except Exception:                                       # pragma: no cover
    _S = None


def view() -> dict:
    """What both apps draw: the owner's choice, every word, and what is true now."""
    ok, why = may_start()
    chosen = modes()
    return {"modes": chosen, "words": dict(WORDS),
            "switches": [{"id": m, "title": WORDS[m], "detail": WORDS[m + "_detail"],
                          "on": chosen[m]} for m in MODES],
            "keyboard_seen": keyboard_idle_seconds() is not None,
            "quiet_window": list(quiet_window()),
            "would_start_now": ok, "why_not": why}


# --------------------------------------------------------------------------
#   Chat
# --------------------------------------------------------------------------

import re  # noqa: E402

_ASK = r"(?:(?:can|could|will|would)\s+you\s+)?(?:please\s+)?"
_SR = r"(?:the\s+)?self[ -]?review"
_ON = re.compile(_ASK + r"(?:turn\s+on|enable|start)\s+" + _SR
                 + r"\s+(?:in\s+(?:my\s+)?quiet\s+hours|(?P<any>(?:whenever|when|while)\s+"
                 r"(?:the\s+pc\s+is|i(?:'m|\s+am)|i'm|im)\s+idle|when\s+idle))(?:\s+please)?")
_ONLY = re.compile(_ASK + r"(?:(?:only\s+run|run)\s+" + _SR + r"\s+(?:only\s+)?when\s+i\s+ask"
                   r"|(?:turn\s+off|stop|disable)\s+(?:the\s+)?automatic\s+self[ -]?review"
                   r"|(?:turn\s+off|disable)\s+" + _SR + r"\s+(?:when\s+idle|in\s+quiet\s+hours))"
                   r"(?:\s+please)?")
_STATE = re.compile(_ASK + r"(?:when|how)\s+does\s+" + _SR + r"\s+run\??")


def parse(s: str) -> Optional[dict]:
    m = _ON.fullmatch(s)
    if m:
        return {"act": "any_idle" if m.group("any") else "quiet_idle"}
    if _ONLY.fullmatch(s):
        return {"act": "asked"}
    if _STATE.fullmatch(s):
        return {"act": "state"}
    return None


def describe() -> str:
    chosen = modes()
    if not any(chosen.values()):
        return "The self-review only runs when you ask."
    parts = [WORDS[m].lower() for m in MODES if chosen[m]]
    return "The self-review runs when you ask, and also: " + "; ".join(parts) + "."


def handle(act: str) -> str:
    if act == "asked":
        set_only_when_asked()
        return "Done. The self-review now only runs when you ask."
    if act in MODES:
        set_mode(act, True)
        return ("Done. " + describe() + " It stops as soon as you use the PC, and it "
                "never changes anything by itself.")
    return describe()
