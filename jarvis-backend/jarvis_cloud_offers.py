"""jarvis_cloud_offers.py - when Atlas offers cloud help, and telling the
owner what it can't do, what changed and what it was used for.

THE OWNER'S PICK (2026-12-27, "All of the above"): learn when to offer, and
tell him the limits and changes. It NEVER sends anything by itself; it only
decides whether a "send this to the cloud?" button is shown.

THE RULES, in plain words
  * At most `a_day` offers a day (3 unless changed). 0 means none.
  * A kind the owner has passed over STOP_AFTER times in a row is not offered
    again until a tap, or until they ask for it back.
  * The owner asking ("send this to the cloud"), and the card that asks first
    because of something private, are never limited.
  * The apps say when an offer was really shown (they show one only when this
    PC's answer failed its check, or the PC gave a reason); a tap is counted
    by the router.

Kept in `cloud-offers.json`: counts and dates only, never a word of a message.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

OFFERS_FILE = "cloud-offers.json"
DEFAULT_A_DAY = 3
MAX_A_DAY = 20
#: Offers of one kind shown in a row without a tap before it stops.
STOP_AFTER = 5

#: Bumped with a new line whenever what cloud help may send, or when, changes.
#: The owner is told once, in the morning briefing and on the settings card.
NEWS = (
    (1, "Cloud help is one setting now: Off, Ask every time, or Ask once per chat."),
    (2, "Atlas asks first when your words hold a name or contact details, and keeps "
        "a never-send list."),
    (3, "Cloud help offers are quieter: 3 a day at most, and they stop for a kind "
        "you keep passing over."),
)
RULES_VERSION = NEWS[-1][0]

LIMITS = (
    "Only your newest question goes: never your files, email, notes, memory or screen.",
    "Once a chat has read a web page, an email or a file, it stays on this PC.",
    "The name check is simple and can miss an unusual name, so read the words "
    "before you send.",
    "The cloud only answers. It can't use Atlas's tools or act on anything.",
    "It costs money from the service you chose, up to your monthly limit.",
    "The cloud company's own rules and refusals apply there.",
)

KIND_WORDS = {
    "question": "hard questions", "second_try": "second tries",
    "code_review": "code reviews", "debugging": "debugging",
    "planning": "code planning", "research": "research", "writing": "long writing",
}

#: "that's wrong", "not what I asked": the answer before it was not right.
_COMPLAINT = re.compile(
    r"^\s*(?:(?:no|nope|hmm+|sorry)[,.!]?\s+)?(?:but\s+)?"
    r"(?:(?:that(?:'s|\s+is|\s+was)|this\s+is|it(?:'s|\s+is))\s+(?:still\s+)?"
    r"(?:wrong|incorrect|not\s+(?:right|correct|true|it))"
    r"|that\s+(?:did\s*n[o']?t|didn't)\s+work"
    r"|(?:that(?:'s|\s+is)\s+)?not\s+what\s+i\s+(?:asked|meant|wanted)"
    r"|you(?:'re|\s+are|\s+got\s+(?:it|that))\s+wrong"
    r"|wrong\s+answer|that's\s+not\s+how)\b[^?]{0,60}$", re.I)

_LOCK = threading.RLock()


def is_complaint(text) -> bool:
    return bool(_COMPLAINT.match(str(text or "").strip()))


def _path() -> Path:
    try:
        import jarvis_cloud_kinds as CK
        return CK._config_dir() / OFFERS_FILE
    except Exception:                                       # noqa: BLE001
        return Path.home() / ".openjarvis" / OFFERS_FILE


def _day(now) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(now))


def _load() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:                                       # noqa: BLE001
        return {}


def _save(data: dict) -> bool:
    try:
        path = _path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        tmp.replace(path)
        return True
    except Exception:                                       # noqa: BLE001
        return False


def _int(value, default=0) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else default


def a_day(data: dict | None = None) -> int:
    data = _load() if data is None else data
    return max(0, min(MAX_A_DAY, _int(data.get("a_day"), DEFAULT_A_DAY)))


def _shown_today(data: dict, now) -> int:
    return _int(data.get("shown")) if data.get("day") == _day(now) else 0


def _streaks(data: dict) -> dict:
    got = data.get("passed")
    return got if isinstance(got, dict) else {}


def may_offer(kind: str, now=None) -> tuple:
    """(True, "") or (False, why not, in words). Never raises."""
    try:
        now = time.time() if now is None else now
        with _LOCK:
            data = _load()
        limit = a_day(data)
        if limit == 0:
            return False, "cloud help offers are turned off"
        if _shown_today(data, now) >= limit:
            return False, f"you have had {limit} cloud help offers today"
        if _int(_streaks(data).get(kind)) >= STOP_AFTER:
            return False, (f"you passed over the last {STOP_AFTER} offers for "
                           f"{KIND_WORDS.get(kind, 'this')}")
        return True, ""
    except Exception:                                       # noqa: BLE001
        return True, ""           # an offer is only a button: nothing is sent


def note(kind: str, event: str, now=None) -> None:
    """"shown" (an offer was on screen) or "taken" (the owner tapped it)."""
    if kind not in KIND_WORDS or event not in ("shown", "taken"):
        return
    now = time.time() if now is None else now
    with _LOCK:
        data = _load()
        shown = _shown_today(data, now)
        streak = dict(_streaks(data))
        month = time.strftime("%Y-%m", time.localtime(now))
        months = data.get("months") if isinstance(data.get("months"), dict) else {}
        row = dict(months.get(month) or {})
        if event == "shown":
            data["day"], data["shown"] = _day(now), shown + 1
            streak[kind] = _int(streak.get(kind)) + 1
            row["offered"] = _int(row.get("offered")) + 1
        else:
            streak[kind] = 0
            row["sent"] = _int(row.get("sent")) + 1
        months[month] = row
        data["months"] = {m: months[m] for m in sorted(months)[-3:]}
        data["passed"] = streak
        _save(data)


def set_a_day(n) -> tuple:
    """(ok, words). Offers send nothing, so both directions are instant."""
    try:
        n = int(str(n).strip())
    except ValueError:
        return False, "Say how many offers a day, from 0 to 20."
    if not 0 <= n <= MAX_A_DAY:
        return False, "Say how many offers a day, from 0 to 20."
    with _LOCK:
        data = _load()
        data["a_day"] = n
        if not _save(data):
            return False, "That could not be saved on this PC."
    if n == 0:
        return True, "Atlas won't offer cloud help. You can still ask for it."
    return True, f"Atlas offers cloud help at most {n} time{'s' if n != 1 else ''} a day."


def resume(kind: str = "all") -> tuple:
    with _LOCK:
        data = _load()
        streak = dict(_streaks(data))
        if kind == "all":
            streak = {}
        else:
            streak.pop(kind, None)
        data["passed"] = streak
        if not _save(data):
            return False, "That could not be saved on this PC."
    words = "everything" if kind == "all" else KIND_WORDS.get(kind, "that")
    return True, f"Atlas will offer cloud help for {words} again."


def news(data: dict | None = None) -> list:
    """What changed since the owner last pressed "Got it"."""
    data = _load() if data is None else data
    seen = _int(data.get("seen"))
    return [line for version, line in NEWS if version > seen]


def seen_news() -> tuple:
    with _LOCK:
        data = _load()
        data["seen"] = data["briefed"] = RULES_VERSION
        _save(data)
    return True, "Got it."


def month_line(month: str, data: dict | None = None) -> str:
    """"Cloud help in November: offered 6 times, you sent 2." or ""."""
    data = _load() if data is None else data
    row = (data.get("months") or {}).get(month)
    if not isinstance(row, dict):
        return ""
    offered, sent = _int(row.get("offered")), _int(row.get("sent"))
    if not offered and not sent:
        return ""
    name = time.strftime("%B", time.strptime(month, "%Y-%m"))
    return (f"Cloud help in {name}: offered {offered} time{'s' if offered != 1 else ''}, "
            f"you sent {sent}.")


def _last_month(now) -> str:
    t = time.localtime(now)
    y, m = (t.tm_year, t.tm_mon - 1) if t.tm_mon > 1 else (t.tm_year - 1, 12)
    return f"{y:04d}-{m:02d}"


def brief_lines(now=None) -> list:
    """For the morning briefing, each said once: what changed, and last
    month's use in the first briefing of a new month."""
    now = time.time() if now is None else now
    with _LOCK:
        data = _load()
        out = []
        told = max(_int(data.get("seen")), _int(data.get("briefed")))
        out += [line for version, line in NEWS if version > told]
        last = _last_month(now)
        if data.get("summed") != last:
            line = month_line(last, data)
            if line:
                out.append(line)
                data["summed"] = last
        if not out:
            return []
        data["briefed"] = RULES_VERSION
        _save(data)
    return out


def state(now=None) -> dict:
    """What the settings cards draw."""
    now = time.time() if now is None else now
    with _LOCK:
        data = _load()
    this_month = time.strftime("%Y-%m", time.localtime(now))
    return {
        "a_day": a_day(data),
        "choices": [0, 1, 3, 5, 10],
        "shown_today": _shown_today(data, now),
        "paused": [{"kind": k, "words": KIND_WORDS[k]} for k in KIND_WORDS
                   if _int(_streaks(data).get(k)) >= STOP_AFTER],
        "limits": list(LIMITS),
        "news": news(data),
        "month": month_line(this_month, data),
    }


def change(kind: str, value: str) -> tuple:
    """The settings cards and chat: (http status, body)."""
    if kind == "offers_shown":
        note(value, "shown")
        return 200, {"ok": True, "changed": False, "card": False, "message": ""}
    if kind == "offers_a_day":
        ok, words = set_a_day(value)
    elif kind == "offers_resume":
        if value != "all" and value not in KIND_WORDS:
            return 400, {"ok": False, "error": "That is not a kind of cloud help."}
        ok, words = resume(value)
    elif kind == "offers_news":
        ok, words = seen_news()
    else:
        return 400, {"ok": False, "error": "That is not a setting this app can change."}
    return (200 if ok else 400), {"ok": ok, "changed": ok, "card": False,
                                  "message": words, "error": "" if ok else words}
