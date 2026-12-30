"""jarvis_send_record.py - what Atlas sent to an AI service or a web search,
and what allowed it.

NEW MODULE, shipped whole (2026-12-30, the owner's "send record", step 1 of the
design in docs/SEND-RECORD.md). "What left this PC" (jarvis_outside_log.py)
lists connections; it cannot say WHY one was made. This list is written by the
code that sends, at the moment it sends.

WHAT ONE ENTRY HOLDS, and nothing else: the time, the feature, the site's host
name, what kind of thing went (your question, search words, sound), how many
bytes were handed over, what allowed it, and how it ended (sent, failed, or
stopped before sending). NEVER a word of what was sent, never a full address
(a search address carries the words), never a key.

WHAT IT IS NOT: it does not check that the send matched what was approved
(that is the next step), and so it keeps no words at all. It is kept in
`send-record.jsonl` beside the other settings, 30 days, on this PC only.

Never raises into a caller: a failure here costs an entry, never a send.
Standard library only.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

FILE_NAME = "send-record.jsonl"
KEEP_DAYS = 30
MAX_ROWS = 5000
MAX_ITEMS = 200
#: A refusal asked again and again (Live asks for every piece of sound) is one
#: entry per this many seconds.
SAME_REFUSAL_SECONDS = 60

SENT, FAILED, STOPPED = "sent", "failed", "stopped"

TITLE = "Sent to AI services and web search"
NOTE = ("Each question or search Atlas sent out, and what allowed it. Never the words "
        "themselves. This list stays on this PC.")
NONE = "Nothing was sent to an AI service or a web search in this time."
LIMITS = ("This list is written by the parts of Atlas that send. It does not yet check "
          "that a send matched what you approved, and it does not include what your "
          "phone sends by itself while the PC is off. A question from the main chat is "
          "noted as it goes, so a failure after that is not marked.")

KINDS = {
    "question": "your question",
    "search": "search words",
    "voice": "your voice",
    "sign_in": "signing in",
}
ALLOWED = {
    "cloud_rules": "the cloud rules (your tap, a yes for this session, or the cloud switch)",
    "card": "your approval card",
    "search_rules": "the web search rules (a card when they ask for one)",
    "chatbot": "the chatbot you chose, under the cloud rules",
    "plan": "your ChatGPT plan sign-in, under the cloud rules",
    "live": "your Atlas Live cloud setting",
    "": "",
}
RESULTS = {SENT: "Sent", FAILED: "Failed", STOPPED: "Stopped before sending"}
#: Why a send was stopped: the egress gate's reason codes in plain words.
REASONS = {
    "local_only": "it has to stay on this PC", "lockdown": "Lockdown was on",
    "offline": "offline mode was on", "escalate_off": "the cloud switch was off",
    "no_router_decision": "this question was not allowed to use the cloud",
    "money_limit": "the money limit", "unknown_service": "an unknown service",
    "bad_target": "a bad address", "config_unreadable": "a setting could not be read",
    "screenshot": "it held words from your screenshots",
}

_LOCK = threading.RLock()
_LAST_STOP: dict = {}
_WRITES = [0]


def _config_dir() -> Path:
    override = str(os.environ.get("JARVIS_CONFIG_DIR", "") or "").strip()
    if override:
        return Path(override)
    for name in ("jarvis_manner", "jarvis_search"):
        try:
            return __import__(name)._config_dir()
        except Exception:                                # noqa: BLE001
            continue
    return Path.home() / ".openjarvis"


def path() -> Path:
    return _config_dir() / FILE_NAME


def host_of(url: str) -> str:
    """The host name only: never a path or a query."""
    try:
        return (urlsplit(str(url or "")).hostname or "").lower()[:200]
    except ValueError:
        return ""


def _is_this_pc(host: str) -> bool:
    return host == "localhost" or host.startswith("127.") or host == "::1"


def record(feature: str, url: str, kind: str, size: int, allowed: str, result: str,
           reason: str = "", now: Optional[float] = None) -> None:
    """Add one entry. A send to this PC itself is not an entry. Never raises."""
    try:
        host = host_of(url)
        if not host or _is_this_pc(host):
            return
        now = now if now is not None else time.time()
        row = {"t": int(now), "feature": str(feature or "Atlas")[:40], "host": host,
               "kind": kind if kind in KINDS else "question",
               "bytes": max(0, int(size or 0)),
               "allowed": allowed if allowed in ALLOWED else "",
               "result": result if result in RESULTS else FAILED,
               "reason": str(reason or "")[:40]}
        with _LOCK:
            if row["result"] == STOPPED:
                key = (row["feature"], host, row["reason"])
                if now - _LAST_STOP.get(key, -1e12) < SAME_REFUSAL_SECONDS:
                    return
                if len(_LAST_STOP) > 200:
                    _LAST_STOP.clear()
                _LAST_STOP[key] = now
            target = path()
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, separators=(",", ":")) + "\n")
            _WRITES[0] += 1
            if _WRITES[0] % 200 == 0:
                prune(now)
    except Exception:                                    # noqa: BLE001
        pass


def _read_rows() -> list:
    try:
        text = path().read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return []
    rows = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and isinstance(row.get("t"), int):
            rows.append(row)
    return rows


def prune(now: Optional[float] = None) -> int:
    """Drop entries older than KEEP_DAYS and beyond MAX_ROWS. Returns entries kept."""
    now = now if now is not None else time.time()
    with _LOCK:
        rows = _read_rows()
        keep = [r for r in rows if r["t"] >= now - KEEP_DAYS * 86400][-MAX_ROWS:]
        if len(keep) != len(rows):
            try:
                tmp = path().with_suffix(".jsonl.tmp")
                tmp.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n"
                                       for r in keep), encoding="utf-8")
                os.replace(tmp, path())
            except OSError:
                pass
    return len(keep)


def view(days: int = 7, now: Optional[float] = None) -> dict:
    """The list as words, newest first, for both apps."""
    try:
        days = max(1, min(KEEP_DAYS, int(days)))
    except (TypeError, ValueError):
        days = 7
    now = now if now is not None else time.time()
    rows = [r for r in _read_rows() if r["t"] >= now - days * 86400]
    rows.sort(key=lambda r: r["t"], reverse=True)
    items = []
    for r in rows[:MAX_ITEMS]:
        result = str(r.get("result", ""))
        line = RESULTS.get(result, "")
        why = REASONS.get(str(r.get("reason", "")), "")
        if why:
            line += f": {why}"
        items.append({
            "at": r["t"],
            "feature": str(r.get("feature", "Atlas")),
            "host": str(r.get("host", "")),
            "kind": KINDS.get(str(r.get("kind", "")), ""),
            "bytes": int(r.get("bytes", 0) or 0),
            "allowed": "" if result == STOPPED else ALLOWED.get(str(r.get("allowed", "")), ""),
            "status": line,
        })
    return {"title": TITLE, "note": NOTE, "none": NONE if not items else "",
            "limits": LIMITS, "total": len(rows), "items": items}
