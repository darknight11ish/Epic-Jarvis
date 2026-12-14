"""jarvis_learned_week.py - "what did you learn about me this week": one list of
everything new Atlas learned about the owner in the last seven days, each with
a Keep or Forget.

THE OWNER'S ASK (2026-12-14): "Is there anyway to make atlas more adaptive to my
needs and preferences overall?" He chose to build all five options; this is
option 4, the weekly "what I learned" card: everything new it learned that
week, each with Keep or Forget. Atlas already learned facts, kept corrections
and took standing rules, but each lived in its own screen, so nothing showed
him in one place what had changed about how Atlas sees him.

WHAT IS ON THE LIST (read only, from this PC's own stores)
  * Facts SAVED in the last 7 days (jarvis_memory.saved_between: by when Atlas
    learned them, never by a "true from" date; only facts still in use).
  * Standing rules added in the last 7 days (jarvis_standing_rules, when that
    module is on this PC).
  * How many answers he corrected in the last 7 days (jarvis_corrections), as
    a count only: a correction is the question and both answers, which is
    Brain's to show.

KEEP OR FORGET
Everything is kept unless he says otherwise; nothing is removed by this module.
In chat the list is a numbered choice (jarvis_quick._ask_choice): picking a fact
starts the SAME one-fact Forget as "forget that I like jazz" - one approval
card, and the fact stays in Memory's history, marked forgotten. The last
choice is "Keep all of them", which changes nothing and says so. A rule is
removed with its own "remove rule N".

ONCE A WEEK
On the day he chose (Sunday unless he picks another) the morning briefing gets
ONE section, "Learned this week", when there is something on the list: a count
as its summary, and the facts as its lines (so App lock and "Hide memory lists"
hide them with the briefing's other lines and keep only the count), plus the
sentence to say to keep or forget each. No new notification, no card, no model.

THE SETTING (learned_week.json beside the other settings)
    "turn off the weekly learned review"  -> no briefing section (chat still works)
    "turn on the weekly learned review"
    "do my weekly learned review on Mondays" -> another day
Turning it off or on needs no card: it only decides whether a read-only line
shows up.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

try:                                                  # beside the framework, in use
    import jarvis_framework as fw
except Exception:                                     # pragma: no cover - tests, bare checkout
    fw = None

DAYS = 7
WEEK = DAYS * 86400
#: Facts listed in chat or in the briefing. More than this are counted, not listed.
MOST = 8
DAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
DEFAULT_DAY = 6                                       # Sunday
TITLE = "Learned this week"
REVIEW_SAY = "what did you learn about me this week"

_LOCK = threading.RLock()


# --------------------------------------------------------------------------
#   The setting
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    return Path(os.path.expanduser("~")) / ".openjarvis"


def settings_path() -> Path:
    return _config_dir() / "learned_week.json"


def settings() -> dict:
    try:
        raw = json.loads(settings_path().read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            day = raw.get("day")
            day = day if isinstance(day, int) and not isinstance(day, bool) and 0 <= day <= 6 \
                else DEFAULT_DAY
            return {"on": raw.get("on") is not False, "day": day}
    except Exception:
        pass
    return {"on": True, "day": DEFAULT_DAY}


def _save(**changes) -> dict:
    with _LOCK:
        data = settings()
        data.update(changes)
        path = settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(tmp, path)
        return data


def set_on(on: bool) -> str:
    before = settings()
    if before["on"] == bool(on):
        return ("The weekly learned review is already on." if on
                else "The weekly learned review is already off.")
    _save(on=bool(on))
    if on:
        return (f"The weekly learned review is back on: your {DAY_NAMES[before['day']].title()} "
                "morning briefing will list what I learned about you that week.")
    return ("Turned off: your morning briefing won't list what I learned each week. You can "
            f"still ask \"{REVIEW_SAY}\" any time.")


def set_day(day: int) -> str:
    _save(day=int(day), on=True)
    return (f"Done: your {DAY_NAMES[int(day)].title()} morning briefing will list what I "
            "learned about you that week.")


# --------------------------------------------------------------------------
#   What was learned
# --------------------------------------------------------------------------

def _facts(start: float, end: float, kind: str = "visible") -> tuple:
    """(facts in use saved in [start, end), how many) - or ([], None) when the
    memory cannot be read.

    Topic controls (docs/TOPIC-CONTROLS-DESIGN.md 4.4): `kind` "visible" (the
    owner's own "what did you learn about me" list) leaves out facts in an Off
    topic, as every memory list does; "use" (the morning briefing, which can be
    read aloud) also leaves out "Learn but don't use" topics. If the topic ids
    cannot be read, no fact is shown rather than a blocked one."""
    try:
        import jarvis_memory as JM
        st = JM.store()
        _, total = st.saved_between(start, end, 0)
        rows, total = st.saved_between(start, end, max(int(total), 0))
        blocked = st.topic_blocked("use" if kind == "use" else "visible")
    except Exception:
        return [], None
    out = []
    for r in rows or []:
        if not isinstance(r, dict) or r.get("id") is None or r.get("retired_at") is not None:
            continue
        if int(r["id"]) in blocked:
            continue
        text = " ".join(str(r.get("text") or "").split())
        if text:
            out.append({"id": int(r["id"]), "text": text, "saved": float(r.get("created") or 0)})
    out.sort(key=lambda f: f["saved"], reverse=True)
    return out, len(out)


def _rules(start: float, end: float) -> list:
    try:
        # By name, not an import statement: standing rules ship in their own
        # change, and a PC without them simply has no new rules to list.
        import importlib
        SR = importlib.import_module("jarvis_standing_rules")
        all_rules = SR.rules()
    except Exception:
        return []
    out = []
    for i, r in enumerate(all_rules, 1):
        at = r.get("added")
        if isinstance(at, (int, float)) and not isinstance(at, bool) and start <= at < end:
            out.append({"n": i, "words": str(r.get("words") or "")})
    return out


def _corrections(start: float, end: float) -> int:
    try:
        import jarvis_corrections as C
        rows = C.examples(limit=C.MAX_ROWS)
    except Exception:
        return 0
    n = 0
    for r in rows or []:
        at = r.get("created") if isinstance(r, dict) else None
        if isinstance(at, (int, float)) and start <= at < end:
            n += 1
    return n


def collect(now: Optional[float] = None, kind: str = "visible") -> dict:
    """Everything new in the last seven days, read only. `kind` is the topic
    rule for the facts: "visible" for the owner's list, "use" for the briefing."""
    end = float(time.time() if now is None else now) + 1
    start = end - 1 - WEEK
    facts, total = _facts(start, end, kind)
    return {"since": start, "facts": facts, "facts_read": total is not None,
            "rules": _rules(start, end), "corrections": _corrections(start, end)}


def _plural(n: int, one: str, many: Optional[str] = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _join(parts: list) -> str:
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def summary(c: dict) -> str:
    """One sentence: what was learned in the last seven days, or ""."""
    parts = []
    if c["facts"]:
        parts.append(_plural(len(c["facts"]), "new fact"))
    if c["rules"]:
        parts.append(_plural(len(c["rules"]), "new standing rule"))
    if c["corrections"]:
        parts.append(_plural(c["corrections"], "answer you corrected",
                             "answers you corrected"))
    if not parts:
        return ""
    return "In the last 7 days I learned " + _join(parts) + "."


def nothing_words(c: dict) -> str:
    if not c["facts_read"]:
        return ("I couldn't read your saved facts just now, and I found nothing else new "
                "from the last 7 days.")
    return ("I didn't learn anything new about you in the last 7 days. Tell me something, "
            "or say \"from now on, ...\" to give me a standing rule.")


def rule_lines(c: dict) -> list:
    return [f"New rule {r['n']}: {r['words']} (say \"remove rule {r['n']}\" to drop it)"
            for r in c["rules"]]


# --------------------------------------------------------------------------
#   Once a week, in the morning briefing
# --------------------------------------------------------------------------

def briefing_section(now: Optional[float] = None) -> Optional[dict]:
    """The briefing's "Learned this week" section, or None: switched off, not
    the chosen day, or nothing new. The facts are its lines (hidden by App lock
    and "Hide memory lists" with the briefing's other lines), the count is its
    summary."""
    now = float(time.time() if now is None else now)
    s = settings()
    if not s["on"] or datetime.fromtimestamp(now).weekday() != s["day"]:
        return None
    c = collect(now, "use")
    said = summary(c)
    if not said:
        return None
    items = [f["text"][:160] for f in c["facts"][:MOST]]
    if len(c["facts"]) > MOST:
        items.append(f"... and {len(c['facts']) - MOST} more")
    items += [f"New rule: {r['words']}" for r in c["rules"]]
    return {"key": "learned_week", "title": TITLE, "state": "ok",
            "summary": said + f" Say \"{REVIEW_SAY}\" to keep or forget each one.",
            "items": items}


# --------------------------------------------------------------------------
#   The chat sentences
# --------------------------------------------------------------------------

_LEAD = r"^(?:please\s+|atlas\s+|hey atlas\s+|so\s+|ok\s+|okay\s+)?"
_ABOUT = r"(?:about\s+me|about\s+my\s+(?:likes|preferences|needs))"
_WHEN = r"(?:this\s+week|in\s+the\s+last\s+(?:7|seven)\s+days|lately|recently|this\s+past\s+week|last\s+week)"
_REVIEW = re.compile(
    _LEAD + r"(?:(?:can\s+you\s+|could\s+you\s+)?(?:tell\s+me\s+|show\s+me\s+)?"
    r"what\s+(?:did|have)\s+you\s+(?:learn|learned|learnt)\s+" + _ABOUT + r"(?:\s+" + _WHEN + r")?"
    r"|what\s+(?:did|have)\s+you\s+(?:learn|learned|learnt)\s+" + _WHEN
    + r"|what(?:'s|\s+is)\s+new\s+(?:that\s+)?you(?:'ve)?\s+(?:learned|learnt)\s+" + _ABOUT
    + r"|(?:show|open|give\s+me)\s+(?:me\s+)?(?:my\s+|the\s+)?(?:weekly\s+)?(?:learned|learnt)\s+(?:review|card|list)"
    r"|(?:my\s+)?weekly\s+(?:learned|learnt)\s+(?:review|card|list))$")
_SETTING = r"(?:(?:my|the)\s+)?weekly\s+(?:learned|learnt|what\s+i\s+learned|what\s+you\s+learned)\s+(?:review|card|list)"
_OFF = re.compile(_LEAD + r"(?:turn\s+off|switch\s+off|stop|pause)\s+" + _SETTING + r"$")
_ON = re.compile(_LEAD + r"(?:turn\s+on|switch\s+on|start|resume)\s+" + _SETTING + r"$")
_DAY = re.compile(_LEAD + r"(?:do|give\s+me|put|move|show)\s+" + _SETTING
                  + r"\s+(?:to\s+|on\s+)?(?:a\s+)?(?P<d>" + "|".join(DAY_NAMES) + r")s?$")


def _norm(text: str) -> str:
    t = " ".join(str(text or "").lower().replace("’", "'").split())
    return t.strip(" .!?")


def parse(text: str) -> Optional[dict]:
    t = _norm(text)
    if not t or ("learn" not in t and "weekly" not in t):
        return None
    if _REVIEW.match(t):
        return {"act": "review"}
    if _OFF.match(t):
        return {"act": "off"}
    if _ON.match(t):
        return {"act": "on"}
    m = _DAY.match(t)
    if m:
        return {"act": "day", "day": DAY_NAMES.index(m.group("d"))}
    return None
