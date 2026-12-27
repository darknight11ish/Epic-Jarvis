"""jarvis_cloud_log.py - what went to a cloud AI, and what was stopped.

THE OWNER'S PICK (2026-12-27, "A log screen"): "PC and phone, each send or
block with time, company, why and cost, no words stored."

A send is written when its money is counted (every paid service goes through
`jarvis_chatbot_api.record_spend`), or when Atlas Live uses its free cloud. A
block is written when the owner asked for the cloud and was told no. Only
fixed phrases are kept: never a word of a message, a name or a key.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Optional

LOG_FILE = "cloud-log.json"
KEEP = 300
KEEP_DAYS = 90

#: Why a turn was stopped, by the router's gate. A gate not listed is "kept
#: on this PC". Fixed words only: a reason can quote the owner.
BLOCK_WHY = {
    "kept_local": "you asked to keep it on this PC",
    "private": "it touched a private topic",
    "secret": "it looked like a password or key",
    "never_send": "your never-send list",
    "leave_out": "you asked to leave something out",
    "cloud_off": "Cloud help is Off",
    "kind_never": "set to never for this kind of help",
    "budget": "the money limit",
    "taint": "the chat had read a web page, email or file",
    "image": "it had a picture",
    "file": "it had an attached file",
    "screen": "it had words from the screen",
    "lockdown": "lockdown",
}

#: What a send was for. Anything else becomes "cloud help".
PURPOSES = ("a chat question", "Atlas Live", "a tool's answer", "quiz grading",
            "a mini agent", "code review", "a chatbot conversation")

_LOCK = threading.RLock()
_PURPOSE = threading.local()


class purpose:
    """`with jarvis_cloud_log.purpose("quiz grading"): ...` names the send."""

    def __init__(self, name: str):
        self.name = name

    def __enter__(self):
        self.before = getattr(_PURPOSE, "name", "")
        _PURPOSE.name = self.name
        return self

    def __exit__(self, *exc):
        _PURPOSE.name = self.before
        return False


def current(default: str = "cloud help") -> str:
    return getattr(_PURPOSE, "name", "") or default


def _path() -> Path:
    try:
        import jarvis_cloud_kinds as CK
        return CK._config_dir() / LOG_FILE
    except Exception:                                       # noqa: BLE001
        return Path.home() / ".openjarvis" / LOG_FILE


def _read() -> list:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return [e for e in data["entries"] if isinstance(e, dict)]
    except Exception:                                       # noqa: BLE001
        return []


def record(did: str, why: str, company: str = "", cost: Optional[float] = None,
           now: Optional[float] = None) -> None:
    """One line. `did` is "sent" or "blocked". Never raises."""
    try:
        if did not in ("sent", "blocked"):
            return
        if why not in PURPOSES and why not in BLOCK_WHY.values():
            why = "cloud help" if did == "sent" else "kept on this PC"
        now = time.time() if now is None else now
        row = {"at": int(now), "did": did, "why": why, "company": str(company or "")[:60]}
        if isinstance(cost, (int, float)) and not isinstance(cost, bool):
            row["cost"] = round(float(cost), 6)
        with _LOCK:
            rows = [e for e in _read() if e.get("at", 0) > now - KEEP_DAYS * 86400]
            rows = (rows + [row])[-KEEP:]
            path = _path()
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"entries": rows}), encoding="utf-8")
            tmp.replace(path)
    except Exception:                                       # noqa: BLE001
        pass


def _when(at: float, now: float) -> str:
    t, today = time.localtime(at), time.localtime(now)
    clock = time.strftime("%H:%M", t)
    if t[:3] == today[:3]:
        return f"Today {clock}"
    if t[:3] == time.localtime(now - 86400)[:3]:
        return f"Yesterday {clock}"
    return f"{t.tm_mday} {time.strftime('%b', t)} {clock}"


def money_words(cost) -> str:
    if not isinstance(cost, (int, float)):
        return ""
    if cost <= 0:
        return "free"
    return "under $0.01" if cost < 0.01 else f"about ${cost:,.2f}"


def line(row: dict, now: Optional[float] = None) -> str:
    """"Today 14:05 - sent to DeepSeek for a chat question, under $0.01"."""
    now = time.time() if now is None else now
    when = _when(float(row.get("at") or 0), now)
    who = row.get("company") or "a cloud AI"
    if row.get("did") == "sent":
        cost = money_words(row.get("cost"))
        return f"{when} - sent to {who} for {row.get('why')}" + (f", {cost}" if cost else "")
    return f"{when} - stopped: {row.get('why')}"


def state(count: int = 30, now: Optional[float] = None) -> dict:
    """What the log screens show: newest first."""
    now = time.time() if now is None else now
    with _LOCK:
        rows = _read()
    rows = list(reversed(rows))[:count]
    return {"lines": [line(r, now) for r in rows]}


def words(count: int = 10) -> str:
    """The chat answer to "what did you send to the cloud?"."""
    got = state(count)["lines"]
    if not got:
        return "Nothing has been sent to a cloud AI or stopped, as far as this PC has logged."
    return "Cloud log, newest first (no words are kept):\n" + "\n".join(f"- {x}" for x in got)
