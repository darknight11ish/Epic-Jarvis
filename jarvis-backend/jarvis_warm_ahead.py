"""jarvis_warm_ahead.py - "Warm up while I type" (2026-12-21).

WHAT IT IS, IN PLAIN WORDS
After a pause the graphics card drops to a low speed, so a short reply is
written about half as fast. When the owner starts typing in a chat, the app
tells the PC the chat SO FAR - never the words being typed - and the PC sends
it to the model on this PC with a one-token answer, which is thrown away. The
card wakes up and the earlier messages are already read when the owner presses
send.

The sending itself is jarvis_agent.warm_prefix, which builds the request with
the same functions a real turn uses (jarvis_agent.history_body), only ever to a
model on this PC that is ALREADY loaded, never while a question or a task is
running or on standby, and is cut off the moment a real question arrives.

OFF until the owner turns it on. It costs some extra power.

Routes (installed by the ready plug-in plugins/ready/warm-ahead):
    GET  /api/warm-ahead          the switch
    POST /api/warm-ahead          {"on": true|false}
    POST /api/warm-ahead/typing   {"messages": [...], "conversation_id": "...",
                                   "temporary": false, "private": false}
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

FILE_NAME = "warm-ahead.json"
STATE_PATH = "/api/warm-ahead"
TYPING_PATH = "/api/warm-ahead/typing"

TITLE = "Warm up while I type"
DETAIL = (
    "When you start typing, Atlas reads the chat so far into the model on your "
    "PC, so the graphics card is already awake when you send. Nothing you are "
    "typing is sent until you press send. The card works a little more often, "
    "so it uses a bit more power.")

#: One warm-up per pause: a second one sooner than this is ignored.
MIN_GAP_SECONDS = 10.0
#: The most earlier messages a request may carry, and their total letters.
MAX_MESSAGES = 200
MAX_CHARS = 400_000

_LOCK = threading.Lock()
_STATE = {"last": 0.0}


def _config_dir() -> Path:
    override = str(os.environ.get("JARVIS_CONFIG_DIR", "") or "").strip()
    if override:
        return Path(override)
    try:
        import jarvis_answer_style
        return jarvis_answer_style._config_dir()
    except Exception:  # noqa: BLE001
        return Path.home() / ".openjarvis"


def path() -> Path:
    return _config_dir() / FILE_NAME


def is_on() -> bool:
    """Off unless the file says a real `true`."""
    try:
        return json.loads(path().read_text(encoding="utf-8")).get("on") is True
    except Exception:  # noqa: BLE001 - missing or damaged is off
        return False


def set_on(on: bool) -> bool:
    target = path()
    with _LOCK:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"on": bool(on)}) + "\n", encoding="utf-8")
        os.replace(tmp, target)
    return bool(on)


def said(on: bool) -> str:
    if on:
        return ("I will warm up the model while you type. It uses a little more "
                "power.")
    return "I will not warm up while you type."


def state() -> dict:
    return {"ok": True, "on": is_on(), "title": TITLE, "detail": DETAIL}


def _history(messages) -> list:
    """The request's earlier words: only user and assistant text."""
    if not isinstance(messages, list) or len(messages) > MAX_MESSAGES:
        raise ValueError("messages must be a list of at most 200")
    out, total = [], 0
    for m in messages:
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant"):
            continue
        content = m.get("content")
        if not isinstance(content, str):
            continue
        total += len(content)
        if total > MAX_CHARS:
            raise ValueError("the chat is too long to warm up")
        out.append({"role": m["role"], "content": content})
    return out


def warm(history: list, *, conversation_id=None, private: bool = False,
         temporary: bool = False, agent=None) -> dict:
    """Do the warm-up now, on this thread. Returns jarvis_agent's own record."""
    if agent is None:
        import jarvis_agent as agent
    url, model = agent.warm_target(conversation_id)
    return agent.warm_prefix(
        model, ollama_url=url, enabled_tools=agent.enabled_tools_for_turn(),
        why="typing", history=history, conversation_id=conversation_id,
        private=private, temporary=temporary)


def _spawn(fn) -> None:
    threading.Thread(target=fn, name="jarvis-warm-ahead", daemon=True).start()


def typing(body: dict, *, spawn=None, agent=None, now=None) -> dict:
    """The owner started typing: warm up, unless switched off or too soon.
    Returns at once; the work is on its own thread. Never raises except
    ValueError for a body that is not a chat."""
    if not is_on():
        return {"ok": True, "state": "off"}
    history = _history(body.get("messages") or [])
    cid = body.get("conversation_id")
    cid = cid if isinstance(cid, str) and len(cid) <= 64 else None
    private = body.get("private") is True
    temporary = private or body.get("temporary") is True
    t = time.monotonic() if now is None else now
    with _LOCK:
        if t - _STATE["last"] < MIN_GAP_SECONDS:
            return {"ok": True, "state": "skipped", "why": "warmed a moment ago"}
        _STATE["last"] = t

    def run() -> None:
        try:
            warm(history, conversation_id=cid, private=private,
                 temporary=temporary, agent=agent)
        except Exception:  # noqa: BLE001 - a warm-up is only ever a bonus
            pass

    (spawn or _spawn)(run)
    return {"ok": True, "state": "started"}


def handle_get(route: str, query: str = "") -> tuple:
    if route != STATE_PATH:
        return 404, {"ok": False, "error": "not_found"}
    return 200, state()


def handle_post(route: str, body: object, *, spawn=None, agent=None) -> tuple:
    if route not in (STATE_PATH, TYPING_PATH):
        return 404, {"ok": False, "error": "not_found"}
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "bad_body",
                     "message": "the request body must be a JSON object"}
    if route == TYPING_PATH:
        try:
            return 200, typing(body, spawn=spawn, agent=agent)
        except ValueError as exc:
            return 400, {"ok": False, "error": "bad_value", "message": str(exc)}
    if set(body) - {"on"} or not isinstance(body.get("on"), bool):
        return 400, {"ok": False, "error": "bad_value",
                     "message": 'send {"on": true} or {"on": false}'}
    try:
        set_on(body["on"])
    except OSError as exc:
        return 503, {"ok": False, "error": "not_saved",
                     "message": f"I could not save that: {exc}"}
    out = state()
    out["said"] = said(body["on"])
    return 200, out


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET`/`do_POST` so this module answers its own
    routes; everything else goes to the original (jarvis_answer_style's shape)."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_warm_ahead", False):
        return "warm-ahead     warm up while I type (already on)"

    from urllib.parse import urlsplit

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != STATE_PATH:
            return get0(self)
        if not _allowed(self):
            return None
        code, out = handle_get(route)
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route not in (STATE_PATH, TYPING_PATH):
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:
            body = None
        try:
            code, out = handle_post(route, body)
        except Exception as exc:  # noqa: BLE001 - never a traceback page
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_warm_ahead = True
    do_POST._jarvis_warm_ahead = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "warm-ahead     warm up while I type (GET/POST /api/warm-ahead)"
