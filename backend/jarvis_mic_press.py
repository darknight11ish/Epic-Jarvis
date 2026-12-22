"""jarvis_mic_press.py - what a press of the mic button does while Atlas is busy.

THE OWNER'S ASK (2026-12-21). A queue for spoken messages: while Atlas is
thinking, checking or speaking, a press records a new message without stopping
the turn in progress, and the words wait with the typed follow-ups. Interrupting
stays possible, so this is a choice of three:

  queue - record it and send it after the current answer (the default)
  stop  - stop speaking and listen (what "Stop speaking when I press the mic"
          did before)
  wait  - do nothing until the answer is finished

ONE VALUE for both apps, on this PC (`mic_press.json`), so the chat sentence and
both Settings screens mean the same thing. It changes what a BUTTON does and
nothing else: no check moves, a queued clip goes through the same voice check,
transcription and wake rules as any other, and nothing is approved by voice.

CARDS. A Settings tap is the owner's own and changes it at once. A change asked
for in CHAT raises one approval card in BOTH directions (the owner's ruling),
so words the model or a web page slipped in cannot move it. Nothing changes
until a person says yes.

THE ROUTE. GET/POST `/api/mic-press`, installed by this module's own
`install()` (plugins/ready/mic-press/plugin.json), so it needs no patch.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path

#: The three choices, and the shipped default.
MODES = ("queue", "stop", "wait")
DEFAULT = "queue"

#: The words both apps and the chat answer use. Byte-for-byte the same as the
#: apps' own (MicPress.kt, mic-press.js).
LABEL = {
    "queue": "Queue my message",
    "stop": "Stop speaking and listen",
    "wait": "Do nothing until finished",
}
NAME = "Mic button while Atlas is busy"

STATE_NAME = "mic_press.json"
STATE_PATH = "/api/mic-press"

#: The gate action: already `ask`, so the card needs no new gate row.
CARD_ACTION = "change_own_config"

_LOCK = threading.Lock()
_STATE: dict = {"pending": ""}

WAITING = ("Waiting for your approval. Nothing has changed yet. Approve the card "
           "and the microphone button will do that.")
ONE_CARD = ("A card to change the microphone button is already waiting. Answer "
            "that one first. Nothing was changed.")
NO_CARD = ("Jarvis could not raise the approval card, so nothing was changed.")


def _config_dir() -> Path:
    try:
        import jarvis_framework
        return Path(jarvis_framework.CONFIG_DIR)
    except Exception:
        pass
    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
        raw = os.environ.get(name)
        if raw:
            return Path(raw)
    return Path.home() / ".openjarvis"


def state_path() -> Path:
    return _config_dir() / STATE_NAME


def mode() -> str:
    """The choice now. A missing or damaged file is the default: queueing only
    records and waits, so it is the safest thing to fall back to."""
    try:
        doc = json.loads(state_path().read_text(encoding="utf-8"))
        got = doc.get("mode")
    except Exception:
        return DEFAULT
    return got if got in MODES else DEFAULT


def state() -> dict:
    now = mode()
    return {"ok": True, "mode": now, "default": DEFAULT, "label": LABEL[now],
            "choices": [{"id": m, "label": LABEL[m]} for m in MODES]}


def _publish(now: str) -> None:
    try:
        import jarvis_events
        jarvis_events.BUS.publish("mic_press", {"mode": now})
    except Exception:
        pass


def set_mode(new: str) -> dict:
    """Write the choice. The Settings tap, and the yes on the chat card."""
    if new not in MODES:
        raise ValueError("the microphone button takes queue, stop or wait")
    before = mode()
    path = state_path()
    with _LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps({"mode": new, "updated_at": time.time()}),
                       encoding="utf-8")
        os.replace(tmp, path)
    _publish(new)
    return {"ok": True, "mode": new, "before": before, "changed": before != new,
            "label": LABEL[new]}


# --------------------------------------------------------------------------
#   The chat change: one card, either direction
# --------------------------------------------------------------------------

def _gate(action, detail, prompt):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _spawn(fn) -> None:
    threading.Thread(target=fn, name="jarvis-mic-press-card", daemon=True).start()


def _said_yes(v) -> bool:
    if getattr(v, "allowed", False) is not True:
        return False
    outcome = getattr(v, "outcome", None)
    if outcome is not None:
        return outcome == "approved" and getattr(v, "tier", "ask") == "ask"
    return getattr(v, "tier", None) == "ask"


def request_from_chat(new: str) -> tuple:
    """(ok, waiting, words). Raises a card for a real change; never writes."""
    if new not in MODES:
        return False, False, "The microphone button takes queue, stop or wait."
    if new == mode():
        return True, False, (f"{NAME} is already set to \"{LABEL[new]}\". "
                             "Nothing was changed.")
    with _LOCK:
        if _STATE["pending"]:
            return False, False, ONE_CARD
        pid = uuid.uuid4().hex
        _STATE["pending"] = pid
    try:
        _spawn(lambda: _decide(pid, new))
    except Exception:
        with _LOCK:
            _STATE["pending"] = ""
        return False, False, NO_CARD
    return True, True, WAITING


def _decide(pid: str, new: str) -> None:
    words = f"Change what the microphone button does while Atlas is busy to \"{LABEL[new]}\""
    detail = {"text": words, "what": words, "setting": "mic_press", "to": new,
              "leaves_this_pc": False}
    try:
        if _said_yes(_gate(CARD_ACTION, detail, words)):
            set_mode(new)
    except Exception:
        pass
    finally:
        with _LOCK:
            if _STATE["pending"] == pid:
                _STATE["pending"] = ""


# --------------------------------------------------------------------------
#   The route
# --------------------------------------------------------------------------

def handle_get(route: str, query: str = "") -> tuple:
    if route != STATE_PATH:
        return 404, {"ok": False, "error": "not_found"}
    return 200, state()


def handle_post(route: str, body: object) -> tuple:
    """POST /api/mic-press {"mode": "queue"|"stop"|"wait"} - a Settings tap."""
    if route != STATE_PATH:
        return 404, {"ok": False, "error": "not_found"}
    if not isinstance(body, dict) or set(body) != {"mode"}:
        return 400, {"ok": False, "error": "bad_body",
                     "message": "send just {\"mode\": \"queue\", \"stop\" or \"wait\"}"}
    try:
        out = set_mode(body.get("mode"))
    except ValueError as exc:
        return 400, {"ok": False, "error": "bad_value", "message": str(exc)}
    except Exception as exc:                      # noqa: BLE001 - said, not swallowed
        return 503, {"ok": False, "error": type(exc).__name__,
                     "message": "the microphone button setting could not be saved"}
    return 200, out


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET`/`do_POST` so this module answers its own route."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_mic_press", False):
        return "mic-press    what the mic button does while Atlas is busy (already on)"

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
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        route = parts.path.rstrip("/")
        if route != STATE_PATH:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get(route, parts.query)
        except Exception as exc:                  # noqa: BLE001 - never a traceback page
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        route = parts.path.rstrip("/")
        if route != STATE_PATH:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:
            body = None
        try:
            code, out = handle_post(route, body)
        except Exception as exc:                  # noqa: BLE001 - never a traceback page
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_mic_press = True
    do_POST._jarvis_mic_press = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "mic-press    what the mic button does while Atlas is busy (GET/POST /api/mic-press)"
