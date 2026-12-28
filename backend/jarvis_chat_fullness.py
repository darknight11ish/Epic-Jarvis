"""jarvis_chat_fullness.py - how full is this chat (2026-12-13).

The owner asked for the competitor ideas without bloat; Hermes shows how much
room is left and Letta shows a context meter. Atlas's own limit is not the
model's window (196,608 tokens on the everyday lane) but the history each app
re-sends with a question: at most MAX_EXCHANGES pairs and MAX_CHARS characters
(jarvis-desktop/src/chat-history.js and jarvis-client/.../net/ChatHistory.kt,
the same numbers in both). Past either, the oldest pairs are dropped without a
word, so a long chat quietly forgets how it began. This module is the one place
that says how full a chat is, in the same words in both apps:

  * a line under the chat, drawn by each app from its OWN window - only once
    the chat is half full, so a short chat shows nothing - with a "Start fresh
    with a summary" button once it is nearly full;
  * "how full is this chat?" in chat or Atlas Live, answered here from the
    `messages` the request carries (nothing is read from disk);
  * one switch, "Show how full the chat is": ON by default, at once both
    ways, no card, because it only shows or hides a line. OFF hides the line
    and the button; the question is still answered.

Nothing is stored but the switch. Nothing is counted from what the model was
sent (that is the window-check PRs' job): only the history the app re-sends.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Iterable, Optional

try:
    import jarvis_framework as fw
except Exception:                                           # noqa: BLE001 - tests
    fw = None

_LOCK = threading.Lock()

PATH = "/api/chat-fullness"
FILE_NAME = "chat_fullness.json"

#: The two ceilings both apps keep (chat-history.js MAX_EXCHANGES / MAX_CHARS,
#: ChatHistory.kt the same). test_chat_fullness.py reads both files and fails
#: if either moves without this.
MAX_EXCHANGES = 60
MAX_CHARS = 180000

#: "Full" is counted against the owner's own "Earlier questions Atlas re-reads"
#: (jarvis_limits' `chat_history_exchanges`, 30 unless changed) - the number the
#: PC really re-reads - never the apps' ceiling above (the owner's pick of
#: 2026-12-20). DEFAULT_EXCHANGES is that row's own default, used only when the
#: row cannot be read; both apps keep the same number for an older PC.
LIMIT_KEY = "chat_history_exchanges"
DEFAULT_EXCHANGES = 30

#: The line shows from here (percent), and the button from NEAR_AT.
SHOW_AT = 50
NEAR_AT = 80

# The words, byte for byte in chat-history.js and ChatHistory.kt
# (test_chat_fullness.py holds all three to each other).
SWITCH = "Show how full the chat is"
DETAIL = ("A short line under the chat once it is half full. Atlas re-reads only as "
          "many earlier questions as Earlier questions Atlas re-reads says, so near "
          "the end it offers to start fresh and carry a summary.")
LINE = "This chat is about {pct}% full."
LINE_NEAR = "This chat is about {pct}% full. Soon Atlas starts forgetting how it began."
BUTTON = "Start fresh with a summary"
SUMMARY_ASK = ("Sum up our chat so far in a few short lines, so I can carry it into a "
               "new chat. Only what we said, nothing new.")
SEED_QUESTION = "What did we talk about in the last chat?"
CARRIED = "New chat started. Atlas carried a short summary of the last one."

ON_WORDS = "Atlas shows how full the chat is again, once it's half full."
OFF_WORDS = ("Atlas no longer shows how full the chat is. You can still ask "
             "\"how full is this chat?\"")


def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:                                   # noqa: BLE001
            pass
    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
        raw = os.environ.get(name)
        if raw:
            return Path(os.path.expanduser(raw))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def file_path() -> Path:
    return _config_dir() / FILE_NAME


def enabled() -> bool:
    """ON unless the file says exactly false. A missing or damaged file reads
    as ON, the default."""
    try:
        data = json.loads(file_path().read_text(encoding="utf-8"))
    except Exception:                                       # noqa: BLE001
        return True
    return not (isinstance(data, dict) and data.get("enabled") is False)


def set_enabled(on: bool) -> dict:
    p = file_path()
    with _LOCK:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps({"enabled": bool(on)}), encoding="utf-8")
        os.replace(tmp, p)
    out = view()
    out["said"] = ON_WORDS if on else OFF_WORDS
    return out


def exchanges_limit() -> int:
    """The owner's "Earlier questions Atlas re-reads", read through
    jarvis_limits (the row both apps' Limits screens and chat change), kept
    between 1 and MAX_EXCHANGES. DEFAULT_EXCHANGES when it cannot be read."""
    try:
        import jarvis_limits as JL
        row = JL.find(LIMIT_KEY)
        n = int(JL.value_of(row)) if row is not None else DEFAULT_EXCHANGES
    except Exception:                                       # noqa: BLE001
        n = DEFAULT_EXCHANGES
    return max(1, min(MAX_EXCHANGES, n))


def view() -> dict:
    return {"ok": True, "enabled": enabled(), "max_exchanges": exchanges_limit(),
            "max_chars": MAX_CHARS, "show_at": SHOW_AT, "near_at": NEAR_AT}


# --- measuring ---------------------------------------------------------------

def percent(exchanges: int, chars: int, limit: Optional[int] = None) -> int:
    """How full, 0-100: whichever limit is nearer, rounded. `limit` is the
    owner's own number of earlier questions (exchanges_limit() when None)."""
    n = max(0, int(exchanges or 0))
    c = max(0, int(chars or 0))
    lim = exchanges_limit() if limit is None else max(1, min(MAX_EXCHANGES, int(limit)))
    raw = max(n / lim, c / MAX_CHARS)
    return max(0, min(100, int(raw * 100 + 0.5)))


def line(pct: int) -> Optional[str]:
    """The words under the chat, or None while it is under half full."""
    if pct < SHOW_AT:
        return None
    return (LINE_NEAR if pct >= NEAR_AT else LINE).format(pct=pct)


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(str(p.get("text") or "") for p in content
                       if isinstance(p, dict) and p.get("type") == "text")
    return ""


def measure(messages: Optional[Iterable]) -> tuple:
    """(earlier exchanges, their characters) from a request's `messages`: the
    user and assistant turns before the newest question, the history the app
    re-sent. System turns and the newest question are not history."""
    rows = [m for m in (messages or ()) if isinstance(m, dict)
            and m.get("role") in ("user", "assistant")]
    if rows and rows[-1].get("role") == "user":
        rows = rows[:-1]
    pairs = sum(1 for m in rows if m.get("role") == "assistant")
    chars = sum(len(_text(m.get("content"))) for m in rows)
    return pairs, chars


def answer(messages: Optional[Iterable]) -> str:
    """"How full is this chat?" in the owner's own words."""
    pairs, chars = measure(messages)
    if pairs == 0:
        return "This chat has only just started, so there's plenty of room."
    pct = percent(pairs, chars)
    which = ("the one earlier question and answer" if pairs == 1
             else f"the last {pairs} questions and answers")
    out = (f"This chat is about {pct}% full. Atlas still re-reads {which} with each "
           "new question. When it's full, the oldest ones drop off to make room.")
    if pct >= NEAR_AT:
        out += (f" The {BUTTON} button under the chat starts a new one and carries a "
                "short summary across.")
    return out


# --- routes ------------------------------------------------------------------

def handle_get() -> tuple:
    return 200, view()


def handle_post(body) -> tuple:
    if not isinstance(body, dict) or set(body) != {"enabled"} or not isinstance(
            body.get("enabled"), bool):
        return 400, {"ok": False, "why": 'Send {"enabled": true} or {"enabled": false}.'}
    try:
        return 200, set_enabled(body["enabled"])
    except OSError as exc:
        return 500, {"ok": False, "why": "The setting could not be saved (%s)."
                                         % type(exc).__name__}


def install(handler_cls, *, origin_ok, token_ok, read_body=None) -> str:
    """GET and POST /api/chat-fullness after the server's own origin and token
    checks, the way jarvis_show_where.install is; every other request goes to
    the original handler."""
    if handler_cls.__dict__.get("_jarvis_chat_fullness_on"):
        return "  chatfull   How full is this chat (already on)"
    get0 = handler_cls.do_GET
    post0 = getattr(handler_cls, "do_POST", None)

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:                                   # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def _route(self) -> str:
        from urllib.parse import urlsplit
        return urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")

    def do_GET(self):
        if _route(self) != PATH:
            return get0(self)
        if not _allowed(self):
            return None
        code, out = handle_get()
        return self._send(code, out)

    def do_POST(self):
        if _route(self) != PATH:
            if post0 is None:
                return self._send(404, {"error": "that address is not an Atlas route"})
            return post0(self)
        if not _allowed(self):
            return None
        if read_body is None:
            return self._send(501, {"ok": False, "why": "This PC cannot read the change."})
        try:
            raw = read_body(self) or b"{}"
            if len(raw) > 1024:
                return self._send(413, {"ok": False, "why": "That request is too big."})
            body = json.loads(raw)
        except Exception:                                   # noqa: BLE001
            body = None
        code, out = handle_post(body)
        return self._send(code, out)

    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    handler_cls._jarvis_chat_fullness_on = True
    return "  chatfull   How full is this chat: on"
