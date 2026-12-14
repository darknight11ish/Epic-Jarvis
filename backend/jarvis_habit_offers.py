"""jarvis_habit_offers.py - Atlas notices a request the owner keeps repeating and
OFFERS to make it a default. Nothing changes without his yes.

THE OWNER'S ASK (2026-12-14): "Is there anyway to make atlas more adaptive to my
needs and preferences overall?" He chose to build all five options; this is
option 2: "Atlas notices things you repeat and offers to make one a default.
Nothing changes without your yes."

WHAT IS COUNTED, AND WHAT IS KEPT
Only a short follow-up the owner says himself (typed or voice, his own words as
`jarvis_quick.newest_own_words` reads them) that matches one of a few fixed
kinds below: "shorter please", "in bullet points", "explain it simpler", "more
detail", "in Celsius", "in miles", "what's your source". The WHOLE message has
to be that ask, so "what is a shorter word for big" counts as nothing. What is
kept is the KIND and the time, never the words, in `habit_offers.json` beside
the other settings. A private or temporary chat is never counted.

WHEN AN OFFER IS MADE
The same kind 3 times in 14 days, on at least 2 different days. Then:
  * the next reply the fast path gives (not in a private chat) ends with ONE
    line that names the habit and the two sentences to answer with - once;
  * the morning briefing shows the open offers until he answers, for 7 days;
  * "any habit offers?" lists them, numbered.
An offer not answered in 7 days lapses quietly. "No" is kept: that kind is not
offered again for 60 days. "Yes" runs the offer's own "from now on, ..."
sentence through the normal chat path - the same dial or standing rule he
could have set himself - and that kind is never offered again.

THE SWITCH
"turn off habit offers" stops counting and forgets the counts (immediate, no
card - it only removes a suggestion); "turn on habit offers" starts again.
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

TIMES = 3
WINDOW = 14 * 86400
OFFER_DAYS = 7 * 86400
NO_DAYS = 60 * 86400
LAPSED_DAYS = 30 * 86400
MAX_WORDS = 10

_LOCK = threading.RLock()

#: kind -> (what he keeps asking for, the "from now on" sentence a yes runs,
#:          the whole-message pattern). Order is the order offers are listed.
KINDS = {
    "short": ("shorter answers", "from now on, keep answers short",
              r"(?:make\s+(?:it|that|this|them)\s+)?(?:shorter|briefer|more\s+(?:brief|concise))"
              r"|too\s+long|tl;?dr|(?:the\s+)?short\s+version|keep\s+it\s+short|be\s+(?:brief|concise)"
              r"|summari[sz]e\s+(?:it|that|this)|(?:a\s+)?shorter\s+(?:answer|version)"),
    "bullets": ("bullet points", "from now on, use bullet points",
                r"(?:(?:put\s+(?:it|that|this)|write\s+(?:it|that|this)|make\s+(?:it|that|this)|give\s+(?:it|that)\s+to\s+me)\s+)?"
                r"(?:as|in|into|with|use)\s+(?:a\s+)?(?:bullet\s+points?|bullets|bulleted\s+list|list\s+form)"
                r"|bullet\s+points?|(?:a\s+)?bullet(?:ed)?\s+list"),
    "plain": ("plainer words", "from now on, be more plain",
              r"(?:(?:explain|say|put)\s+(?:it|that|this)\s+)?(?:simpler|more\s+simply"
              r"|in\s+simpler?\s+(?:terms|words)|in\s+plain\s+(?:english|words|language))"
              r"|like\s+i'?m\s+(?:5|five)|eli5|dumb\s+it\s+down|(?:that'?s\s+)?too\s+technical|less\s+technical"),
    "detail": ("more detail", "from now on, give more detail in your answers",
               r"more\s+details?|go\s+deeper|elaborate|explain\s+more|tell\s+me\s+more"
               r"|expand\s+on\s+(?:it|that|this)|in\s+more\s+(?:depth|detail)|(?:a\s+)?longer\s+(?:answer|version)"),
    "metric": ("metric units", "from now on, use metric units",
               r"(?:(?:in|use|convert\s+(?:it|that|this)\s+(?:to|into)|give\s+(?:it|that)\s+to\s+me\s+in)\s+)"
               r"(?:metric|celsius|centigrade|kilometers|kilometres|km|kilograms|kilos|kg|meters|metres|litres|liters)"),
    "imperial": ("imperial units", "from now on, use imperial units",
                 r"(?:(?:in|use|convert\s+(?:it|that|this)\s+(?:to|into)|give\s+(?:it|that)\s+to\s+me\s+in)\s+)"
                 r"(?:imperial|fahrenheit|miles|pounds|lbs|feet|inches|gallons|ounces)"),
    "sources": ("your sources", "from now on, name your sources",
                r"what(?:'s|\s+is|\s+are)\s+your\s+sources?|(?:give|show|send)\s+(?:me\s+)?(?:the\s+|your\s+)?sources?"
                r"|cite\s+(?:your\s+)?sources?|where\s+did\s+you\s+(?:get|find|read)\s+(?:that|this)|source\s*\?"),
}
_PATTERNS = {k: re.compile(v[2]) for k, v in KINDS.items()}
_LEAD = re.compile(r"^(?:(?:ok|okay|hey\s+atlas|atlas|please|pls|can\s+you|could\s+you|would\s+you"
                   r"|now|and|but|so|again|hmm|um|no|nah|actually)[\s,]+)+")
_TAIL = re.compile(r"(?:[\s,]+(?:please|pls|thanks|thank\s+you|again|next\s+time|for\s+me|this\s+time))+$")


# --------------------------------------------------------------------------
#   State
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


def state_path() -> Path:
    return _config_dir() / "habit_offers.json"


def _times(v) -> list:
    return sorted(float(t) for t in (v or []) if isinstance(t, (int, float))
                  and not isinstance(t, bool))[-50:]


def _stamp_map(v) -> dict:
    if not isinstance(v, dict):
        return {}
    return {k: float(t) for k, t in v.items() if k in KINDS and isinstance(t, (int, float))
            and not isinstance(t, bool)}


def _load() -> dict:
    try:
        raw = json.loads(state_path().read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            seen = raw.get("seen") if isinstance(raw.get("seen"), dict) else {}
            return {"on": raw.get("on") is not False,
                    "seen": {k: _times(seen.get(k)) for k in KINDS if seen.get(k)},
                    "offered": _stamp_map(raw.get("offered")),
                    "announced": _stamp_map(raw.get("announced")),
                    "declined": _stamp_map(raw.get("declined")),
                    "lapsed": _stamp_map(raw.get("lapsed")),
                    "accepted": _stamp_map(raw.get("accepted"))}
    except Exception:
        pass
    return {"on": True, "seen": {}, "offered": {}, "announced": {}, "declined": {},
            "lapsed": {}, "accepted": {}}


def _save(data: dict) -> None:
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


# --------------------------------------------------------------------------
#   Counting
# --------------------------------------------------------------------------

def kind_of(words: str) -> Optional[str]:
    """The kind of repeated ask the WHOLE message is, or None."""
    t = " ".join(str(words or "").lower().replace("’", "'").split()).strip(" .!?")
    if not t or len(t.split()) > MAX_WORDS:
        return None
    t = _TAIL.sub("", _LEAD.sub("", t)).strip(" .!?,")
    for k, rx in _PATTERNS.items():
        if rx.fullmatch(t):
            return k
    return None


def _blocked(data: dict, kind: str, now: float) -> bool:
    if kind in data["accepted"]:
        return True
    if now - data["declined"].get(kind, -1e18) < NO_DAYS:
        return True
    if now - data["lapsed"].get(kind, -1e18) < LAPSED_DAYS:
        return True
    return False


def _expire(data: dict, now: float) -> bool:
    changed = False
    for k, at in list(data["offered"].items()):
        if now - at > OFFER_DAYS:
            data["offered"].pop(k)
            data["announced"].pop(k, None)
            data["lapsed"][k] = now
            data["seen"].pop(k, None)
            changed = True
    return changed


def note(words: str, now: Optional[float] = None) -> Optional[str]:
    """Count the owner's own message. Returns the kind that has JUST become an
    offer, or None. Never raises."""
    try:
        kind = kind_of(words)
        if kind is None:
            return None
        now = float(time.time() if now is None else now)
        with _LOCK:
            data = _load()
            if not data["on"] or _blocked(data, kind, now) or kind in data["offered"]:
                return None
            since = max(now - WINDOW, data["declined"].get(kind, 0), data["lapsed"].get(kind, 0))
            seen = [t for t in data["seen"].get(kind, []) if t > since] + [now]
            data["seen"][kind] = seen[-50:]
            days = {datetime.fromtimestamp(t).date() for t in seen}
            made = None
            if len(seen) >= TIMES and len(days) >= 2:
                data["offered"][kind] = now
                made = kind
            _save(data)
            return made
    except Exception:
        return None


# --------------------------------------------------------------------------
#   Offers
# --------------------------------------------------------------------------

def open_offers(now: Optional[float] = None) -> list:
    """[{"kind", "label", "sentence", "times"}], oldest offer first."""
    now = float(time.time() if now is None else now)
    with _LOCK:
        data = _load()
        if _expire(data, now):
            _save(data)
    if not data["on"]:
        return []
    out = []
    for k, at in sorted(data["offered"].items(), key=lambda kv: kv[1]):
        label, sentence, _rx = KINDS[k]
        out.append({"kind": k, "label": label, "sentence": sentence,
                    "times": len(data["seen"].get(k, []))})
    return out


def offer_words(o: dict) -> str:
    return (f"You've asked for {o['label']} {o['times']} times lately. I can make that a "
            f"default (\"{o['sentence']}\").")


def answer_words(n_open: int) -> str:
    if n_open <= 1:
        return "Say \"yes to the habit offer\" or \"no to the habit offer\"."
    return "Say \"yes to habit offer 1\" or \"no to habit offer 1\", with its number."


def announce(now: Optional[float] = None) -> str:
    """ONE line for the end of the next fast-path reply about an offer not yet
    announced, or "". Marks it announced."""
    try:
        now = float(time.time() if now is None else now)
        offers = open_offers(now)
        with _LOCK:
            data = _load()
            fresh = [o for o in offers if o["kind"] not in data["announced"]]
            if not fresh:
                return ""
            for o in fresh:
                data["announced"][o["kind"]] = now
            _save(data)
        o = fresh[0]
        n = len(offers)
        tail = answer_words(n) if n == 1 else (
            f"Say \"yes to habit offer {[x['kind'] for x in offers].index(o['kind']) + 1}\" "
            "to make it one, or \"any habit offers?\" to see them all.")
        return "By the way: " + offer_words(o) + " " + tail
    except Exception:
        return ""


def list_words(now: Optional[float] = None) -> str:
    offers = open_offers(now)
    if not _load()["on"]:
        return "Habit offers are off. Say \"turn on habit offers\" to start them again."
    if not offers:
        return ("No habit offers right now. When you ask for the same thing a few times, "
                "like shorter answers, I'll offer to make it a default.")
    if len(offers) == 1:
        return offer_words(offers[0]) + " " + answer_words(1)
    lines = [f"{i}. {offer_words(o)}" for i, o in enumerate(offers, 1)]
    return "\n".join(["Your habit offers:"] + lines + [answer_words(len(offers))])


def pick(n: Optional[int], now: Optional[float] = None) -> tuple:
    """(offer or None, words to say when there is none)."""
    offers = open_offers(now)
    if not offers:
        return None, "There's no habit offer open right now."
    if n is None:
        if len(offers) > 1:
            return None, ("There are " + str(len(offers)) + " habit offers. "
                          + answer_words(len(offers)))
        return offers[0], ""
    if not 1 <= n <= len(offers):
        return None, f"There's no habit offer {n}. Say \"any habit offers?\" to see them."
    return offers[n - 1], ""


def mark(kind: str, yes: bool, now: Optional[float] = None) -> None:
    now = float(time.time() if now is None else now)
    with _LOCK:
        data = _load()
        data["offered"].pop(kind, None)
        data["announced"].pop(kind, None)
        data["seen"].pop(kind, None)
        (data["accepted"] if yes else data["declined"])[kind] = now
        _save(data)


def declined_words(o: dict) -> str:
    return (f"Okay, nothing changed. I won't offer {o['label']} again for 60 days.")


def set_on(on: bool) -> str:
    with _LOCK:
        data = _load()
        if data["on"] == bool(on):
            return "Habit offers are already on." if on else "Habit offers are already off."
        data["on"] = bool(on)
        if not on:
            data["seen"], data["offered"], data["announced"] = {}, {}, {}
        _save(data)
    if on:
        return ("Habit offers are on. When you ask for the same thing a few times, I'll offer "
                "to make it a default, and nothing changes without your yes.")
    return "Habit offers are off, and I've forgotten what I'd counted so far."


def briefing_section(now: Optional[float] = None) -> Optional[dict]:
    offers = open_offers(now)
    if not offers:
        return None
    if len(offers) == 1:
        summary = offer_words(offers[0]) + " " + answer_words(1)
        items = []
    else:
        summary = (f"{len(offers)} ideas from things you keep asking for. "
                   + answer_words(len(offers)))
        items = [f"{i}. {offer_words(o)}" for i, o in enumerate(offers, 1)]
    return {"key": "habit_offers", "title": "Ideas from your habits", "state": "ok",
            "summary": summary, "items": items}


# --------------------------------------------------------------------------
#   The chat sentences
# --------------------------------------------------------------------------

_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
_N = r"(?:\s+(?:number\s+)?(?P<n>\d|one|two|three|four|five|six|seven))?"
_N2 = _N.replace("?P<n>", "?P<n2>")
_HO = r"(?:the\s+|that\s+|my\s+)?habit\s+offer"
_RX = {
    "list": re.compile(r"^(?:atlas\s+)?(?:(?:do\s+you\s+have\s+|are\s+there\s+)?any\s+habit\s+offers"
                       r"|(?:show|list)\s+(?:me\s+)?(?:my\s+)?habit\s+offers|what\s+(?:are\s+)?(?:my\s+)?habit\s+offers"
                       r"|what\s+habit\s+offers\s+(?:do\s+you\s+have|are\s+there))$"),
    "yes": re.compile(r"^(?:atlas\s+)?(?:yes|yeah|yep|sure|ok|okay)(?:\s+(?:to|for))?\s+" + _HO + _N + r"$"
                      r"|^(?:accept|take)\s+" + _HO + _N2 + r"$"),
    "no": re.compile(r"^(?:atlas\s+)?(?:no|nope|nah)(?:\s+thanks)?(?:\s+(?:to|for))?\s+" + _HO + _N + r"$"
                     r"|^(?:decline|refuse|skip)\s+" + _HO + _N2 + r"$"),
    "off": re.compile(r"^(?:atlas\s+)?(?:turn\s+off|switch\s+off|stop|pause|disable)\s+(?:the\s+|my\s+)?habit\s+offers$"),
    "on": re.compile(r"^(?:atlas\s+)?(?:turn\s+on|switch\s+on|start|resume|enable)\s+(?:the\s+|my\s+)?habit\s+offers$"),
}


def parse(text: str) -> Optional[dict]:
    t = " ".join(str(text or "").lower().replace("’", "'").split()).strip(" .!?")
    if "habit offer" not in t:
        return None
    for act, rx in _RX.items():
        m = rx.match(t)
        if m:
            n = m.groupdict().get("n") or m.groupdict().get("n2")
            num = None if not n else (int(n) if n.isdigit() else _NUM[n])
            return {"act": act, "n": num}
    return None
