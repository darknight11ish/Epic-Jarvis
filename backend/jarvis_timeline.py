"""jarvis_timeline.py - "what was I doing on Tuesday?", answered from what Atlas
already keeps, and from nothing else (the owner's 2026-12-08 choice, narrow v1).

NEW MODULE, shipped whole. It has no route and no patch: the chat sentences
reach it through jarvis_schedule's seam (`timeline_phrase_*`), the way the habit
and mood phrases do, so the chat module that can learn facts never names it.

WHAT IT IS, IN PLAIN WORDS
A day's recap put together WHEN YOU ASK, from three places that already exist
on this PC, each with its OWN switch, all off until you turn them on:
  * chats    - the titles and start times of that day's chats in the chat
               history (jarvis_chat_log.overlapping; only if chat history is on).
  * habits   - the habits you ticked that day (names only, never the words you
               typed on a tick).
  * mood     - the 1-5 number you logged that day (never the words).

WHAT IT DELIBERATELY DOES NOT DO
  * It keeps NOTHING of its own. There is no timeline file or database to seal
    or to forget: the recap is read from those three stores when you ask and
    shown once. The only thing saved is which of the three switches are on
    (timeline.json). So "forget" is the three stores' own forgetting - delete a
    chat, untick a habit, clear a mood entry - and the recap follows at once.
  * It does NOT watch files, pages, the screen or the microphone. Reminders and
    timers are not included either: the scheduler keeps a fired one for a day.
  * It never scores a day, compares two days or gives advice.
  * The recap is private (never learned as a fact, never sent to a model), and
    this module is not a learner and is not a jarvis_agent tool.
  * Turning a source ON raises ONE `change_own_config` approval card; turning it
    OFF is at once.
"""
from __future__ import annotations

import datetime as _dt
import importlib
import json
import os
import re
import threading
import time
import uuid
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

SOURCES = {"chats": "chats", "habits": "habits", "mood": "mood"}
ACTION = "change_own_config"
SHOWN_MAX = 12
MAX_BACK_DAYS = 365

CARD_FMT = "\n".join([
    "Let Atlas include your {what} when you ask what you did on a day?",
    "",
    "When you ask, for example, \"what was I doing on Tuesday?\", Atlas would read {where} "
    "on this PC and list that day's {what}. Atlas keeps no copy: nothing new is saved, "
    "nothing leaves this PC and nothing goes to the AI model.",
    "",
    "If you did not just do this, say no.",
    "",
    "If you say no: nothing changes.",
])
WHERE = {"chats": "your chat history", "habits": "your habit ticks", "mood": "your mood log"}
WHAT = {"chats": "chats' titles", "habits": "ticked habits", "mood": "mood number"}
LAST_WORDS = {
    "enabled": "You approved the card, so Atlas includes it.",
    "denied": "The card was turned down, so nothing changed.",
    "timed_out": "Nobody answered the card in time, so nothing changed.",
    "refused": "Your PC's settings do not let this be approved, so nothing changed.",
    "withdrawn": "You turned it off while the card waited, so approving it changed nothing.",
    "failed": "It was approved, but the setting could not be saved, so nothing changed.",
}


def _config_dir():
    from pathlib import Path
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def settings_path():
    return _config_dir() / "timeline.json"


_FILE_LOCK = threading.Lock()


def switches() -> dict:
    """{"chats": bool, "habits": bool, "mood": bool}. Off unless the file says
    true; a damaged or unreadable file is everything off."""
    out = {k: False for k in SOURCES}
    try:
        doc = json.loads(settings_path().read_text(encoding="utf-8"))
    except Exception:
        return out
    if isinstance(doc, dict):
        for k in SOURCES:
            out[k] = doc.get(k) is True
    return out


def _write(source: str, on: bool) -> dict:
    with _FILE_LOCK:
        cur = switches()
        cur[source] = bool(on)
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(cur), encoding="utf-8")
        os.replace(tmp, p)
    return {"ok": True, "on": bool(on)}


def _audit(event: str, detail: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


# --------------------------------------------------------------------------
#   Which day
# --------------------------------------------------------------------------

_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}


def parse_day(text: str, today: Optional[_dt.date] = None) -> Optional[_dt.date]:
    """"yesterday", "today", "tuesday", "last tuesday", "3 days ago",
    "2026-12-03" -> a date in the past or today, else None."""
    today = today or _dt.date.today()
    s = str(text or "").strip().lower()
    if s == "today":
        return today
    if s == "yesterday":
        return today - _dt.timedelta(days=1)
    m = re.fullmatch(r"(?:last\s+|on\s+)?(" + "|".join(_WEEKDAYS) + r")", s)
    if m:
        want = _WEEKDAYS.index(m.group(1))
        back = (today.weekday() - want) % 7
        if back == 0 and s.startswith("last"):
            back = 7
        return today - _dt.timedelta(days=back)
    m = re.fullmatch(r"(\d{1,3}|" + "|".join(_NUM) + r")\s+days?\s+ago", s)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else _NUM[m.group(1)]
        return today - _dt.timedelta(days=n) if 0 < n <= MAX_BACK_DAYS else None
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try:
            d = _dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
        if d > today or (today - d).days > MAX_BACK_DAYS:
            return None
        return d
    return None


# --------------------------------------------------------------------------
#   The recap
# --------------------------------------------------------------------------

def _mod(name: str):
    try:
        return importlib.import_module(name)
    except Exception:
        return None


def _day_bounds(d: _dt.date) -> tuple:
    start = time.mktime((d.year, d.month, d.day, 0, 0, 0, 0, 0, -1))
    nxt = d + _dt.timedelta(days=1)
    end = time.mktime((nxt.year, nxt.month, nxt.day, 0, 0, 0, 0, 0, -1))
    return start, end


def _clean(s, cap: int = 80) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", str(s or ""))).strip()[:cap]


def _chat_lines(d: _dt.date, reader: Optional[Callable] = None) -> list:
    start, end = _day_bounds(d)
    if reader is None:
        log = _mod("jarvis_chat_log")
        reader = getattr(log, "overlapping", None)
    if not callable(reader):
        return ["Chats: not available on this PC."]
    out = reader(start, end, SHOWN_MAX + 1)
    if out.get("why_not"):
        return [f"Chats: not readable ({_clean(out['why_not'], 120).rstrip('.')})."]
    items = [i for i in out.get("items") or [] if isinstance(i, dict)]
    rows = []
    for i in items:
        t = float(i.get("started") or 0)
        when = time.strftime("%H:%M", time.localtime(t)) if start <= t < end else "earlier"
        rows.append(f"Chat: {_clean(i.get('title')) or '(no title)'} ({when})")
    total = int(out.get("total") or len(items))
    rows = rows[:SHOWN_MAX]
    if total > len(rows):
        rows.append(f"... and {total - len(rows)} more chats")
    return rows


def _habit_lines(d: _dt.date, reader: Optional[Callable] = None) -> list:
    if reader is None:
        habits = _mod("jarvis_habits")
        reader = getattr(habits, "list_habits", None)
    if not callable(reader):
        return ["Habits: not available on this PC."]
    days = max(1, min((_dt.date.today() - d).days + 1, 366))
    iso = d.isoformat()
    rows = []
    for h in reader(days) or []:
        for t in h.get("history") or []:
            if t.get("day") == iso and t.get("status", "done") == "done":
                rows.append(f"Habit: {_clean(h.get('text') or 'a habit')}")
                break
    return rows[:SHOWN_MAX]


def _mood_lines(d: _dt.date, reader: Optional[Callable] = None) -> list:
    if reader is None:
        mood = _mod("jarvis_mood")
        reader = getattr(mood, "get", None)
    if not callable(reader):
        return ["Mood: not available on this PC."]
    row = reader(d.isoformat())
    if not row:
        return []
    return [f"Mood: {int(row['value'])} of 5"]


def recap(d: _dt.date, *, chats=None, habits=None, mood=None) -> str:
    """The day as plain lines, only from sources whose switch is on. The
    readers are injectable for the tests."""
    on = switches()
    if not any(on.values()):
        return ("The timeline is off, so I read nothing. Say \"turn on chats in my "
                "timeline\" (or habits, or mood) to let me answer this - each asks you to "
                "approve a card first, and I keep no copy of anything.")
    lines = []
    if on["chats"]:
        lines += _chat_lines(d, chats)
    if on["habits"]:
        lines += _habit_lines(d, habits)
    if on["mood"]:
        lines += _mood_lines(d, mood)
    head = f"{d.strftime('%A')} {d.isoformat()}"
    if not lines:
        return (f"{head}: nothing found in the sources you turned on. (I only read "
                f"{', '.join(k for k, v in on.items() if v)}.)")
    return head + ":\n" + "\n".join(lines)


# --------------------------------------------------------------------------
#   Turning a source on (one card) or off (at once)
# --------------------------------------------------------------------------

_LOCK = threading.Lock()
_SWITCH = threading.Lock()
_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}}


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _tier(action: str) -> str:
    try:
        return str(fw.action_tier(action)) if fw is not None else "unreadable"
    except Exception as exc:
        return f"unreadable ({type(exc).__name__})"


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-timeline-card", daemon=True).start()


def status() -> dict:
    with _LOCK:
        waiting = bool(_STATE["pending"])
        last = dict(_STATE["last"]) or None
    return {"sources": switches(), "waiting": waiting, "last": last}


def _finish(pid: str, source: str, outcome: str, why: str = "") -> None:
    s = _STATE
    with _LOCK:
        if s["pending"].get("id") == pid:
            s["pending"].clear()
        s["withdrawn"].discard(pid)
        if s["latest"].get("id") not in (None, pid):
            return
        s["last"].clear()
        s["last"].update(source=source, outcome=outcome, why=why, at=time.time(),
                         message=LAST_WORDS.get(outcome, ""))
    _audit("timeline.card", {"source": source, "outcome": outcome})


def _decide(pid: str, source: str, apply: Callable, gate: Callable,
            tier_of: Callable[[str], str]) -> None:
    card = CARD_FMT.format(what=WHAT[source], where=WHERE[source])
    detail = {"text": card, "what": f"include {WHAT[source]} in the what-was-I-doing timeline",
              "setting": "timeline " + source, "to": True}
    try:
        v = gate(ACTION, detail, card)
    except Exception as exc:
        return _finish(pid, source, "refused", f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    allowed = getattr(v, "allowed", False) is True
    outcome = getattr(v, "outcome", None)
    if outcome is None:
        outcome = "approved" if (allowed and vtier == "ask") else "refused"
    if vtier != "ask" or tier_of(ACTION) != "ask":
        return _finish(pid, source, "refused",
                       f"the gate answered at tier {vtier!r}, not a person saying yes")
    if not (allowed and outcome == "approved"):
        if outcome in ("denied", "timed_out"):
            return _finish(pid, source, outcome)
        return _finish(pid, source, "refused", str(getattr(v, "reason", "refused"))[:200])
    with _SWITCH:
        with _LOCK:
            withdrawn = pid in _STATE["withdrawn"]
        if withdrawn:
            return _finish(pid, source, "withdrawn")
        try:
            out = apply(source, True) or {}
        except Exception as exc:
            return _finish(pid, source, "failed", type(exc).__name__)
        if out.get("ok") is False or out.get("on") is not True:
            return _finish(pid, source, "failed")
        _finish(pid, source, "enabled")


def request(source, enabled, *, gate: Optional[Callable] = None,
            tier_of: Optional[Callable[[str], str]] = None,
            spawn: Optional[Callable] = None, apply: Optional[Callable] = None) -> tuple:
    """Returns (code, body)."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    apply = apply or _write
    s = _STATE
    if source not in SOURCES or not isinstance(enabled, bool):
        return 400, {"ok": False, "error": 'need a source ("chats", "habits" or "mood") and '
                                           '{"enabled": true|false}'}
    if not enabled:
        with _SWITCH:
            with _LOCK:
                if s["pending"]:
                    s["withdrawn"].add(s["pending"]["id"])
                    s["pending"].clear()
            try:
                apply(source, False)
            except Exception as exc:
                return 500, {"ok": False, "error": f"could not save the setting "
                                                   f"({type(exc).__name__})"}
        _audit("timeline.off", {"source": source})
        return 200, dict(ok=True, timeline=status(), waiting=False,
                         message=f"Done - your {source} are no longer in the timeline. "
                                 f"Atlas kept no copy, so there is nothing to delete.")
    if switches()[source]:
        return 200, dict(ok=True, timeline=status(), waiting=False,
                         message=f"Your {source} are already in the timeline.")
    tier = tier_of(ACTION)
    if tier != "ask":
        return 503, {"ok": False, "error": (
            f"{ACTION} is tier {tier!r} in jarvis-framework.toml; this needs a person to say "
            f"yes, so it must be 'ask'")}
    with _LOCK:
        pid = None if s["pending"] else uuid.uuid4().hex
        if pid is not None:
            s["pending"].update(id=pid, since=time.time())
            s["latest"]["id"] = pid
    if pid is None:
        return 202, dict(ok=True, timeline=status(), waiting=True,
                         message="A card to turn this on is already waiting for your approval.")
    try:
        spawn(lambda: _decide(pid, source, apply, gate, tier_of))
    except Exception:
        with _LOCK:
            s["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, dict(ok=True, timeline=status(), waiting=True,
                     message="Waiting for your approval on a card, on your PC or phone.")


def _reset_for_tests() -> None:
    with _LOCK:
        for v in _STATE.values():
            v.clear()


# --------------------------------------------------------------------------
#   Chat sentences (whole-match; reached through the scheduler's seam)
# --------------------------------------------------------------------------

_DAY = (r"(?P<day>today|yesterday|(?:(?:last|on)\s+)?(?:" + "|".join(_WEEKDAYS)
        + r")|(?:\d{1,3}|" + "|".join(_NUM) + r")\s+days?\s+ago|\d{4}-\d{2}-\d{2})")
_P_ASK = re.compile(r"(?:what\s+(?:was\s+i\s+doing|did\s+i\s+do|had\s+i\s+been\s+doing)"
                    r"|show\s+me\s+my\s+day|recap\s+my\s+day)\s*(?:on\s+|for\s+)?" + _DAY)
_SRC = r"(?P<src>chats|habits|mood)"
_P_ON = re.compile(r"(?:turn|switch)\s+on\s+(?:my\s+)?" + _SRC + r"\s+in\s+(?:my\s+)?timeline")
_P_OFF = re.compile(r"(?:turn|switch)\s+off\s+(?:my\s+)?" + _SRC + r"\s+in\s+(?:my\s+)?timeline")
_P_STATUS = re.compile(r"is\s+(?:my\s+)?timeline\s+on")
_P_FORGET = re.compile(r"(?:forget|delete|clear|erase)\s+(?:my\s+)?timeline")


def parse_phrase(sentence: str):
    s = str(sentence or "").strip().lower().rstrip(".!?")
    if not s or len(s) > 80:
        return None
    m = _P_ASK.fullmatch(s)
    if m:
        d = parse_day(m.group("day"))
        return ("recap", {"date": d.isoformat()}) if d else None
    for rx, kind in ((_P_ON, "on"), (_P_OFF, "off")):
        m = rx.fullmatch(s)
        if m:
            return kind, {"source": m.group("src")}
    if _P_STATUS.fullmatch(s):
        return "status", {}
    if _P_FORGET.fullmatch(s):
        return "forget", {}
    return None


def run_phrase(kind: str, fields: dict) -> str:
    if kind == "recap":
        return recap(_dt.date.fromisoformat(str(fields["date"])))
    if kind == "status":
        on = [k for k, v in switches().items() if v]
        return ("The timeline reads: " + ", ".join(on) + "." if on else
                "The timeline is off. Say \"turn on chats in my timeline\" to start "
                "(it asks you to approve a card).")
    if kind == "forget":
        return ("The timeline keeps no copy of anything, so there is nothing of its own to "
                "forget. Each answer is read from your chat history, habits and mood log "
                "when you ask - delete a chat, untick a habit or clear a mood entry and "
                "the next answer follows. \"Turn off chats in my timeline\" stops it "
                "reading a source.")
    code, body = request(str(fields.get("source") or ""), kind == "on")
    return str(body.get("message") or body.get("error") or "That did not work.")
