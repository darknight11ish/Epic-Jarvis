"""jarvis_tutor_prefs.py - the three "teach me" switches the owner can set once
(2026-12-09; Settings -> "Teaching", GET/POST /api/tutor-settings).

IN PLAIN WORDS
When Atlas teaches you something it cuts the text into pieces, gives hints when
you are stuck, and pitches the explanation at a level. This file remembers the
three choices you make in Settings, so you do not say them every lesson:

  chunk   how big each piece is        short (2 sentences) | normal (4) | long (6)
  hints   hints before it tells you    0, 1 or 2
  depth   how it pitches the lesson    beginner | normal | challenge
  length  how much a quiz, lesson or   quick | normal | deep
          set of study notes covers    (3 / 5 / 10 questions; 5 / 12 / 20 parts;
                                       brief / standard / detailed notes)

One small JSON file (`tutor-prefs.json`) beside the other settings. `jarvis_tutor.py`
reads it through `load()` and never writes a file itself. A lesson can still
override any of them for itself (a "slower" command, or `chunk`/`hints`/`depth` on
the start), and an override is never saved here.

WHAT IT DOES NOT DO
  * It is not the on/off switch: teaching is `quiz_me` with `mode: "teach"`, which
    has its own Tools-page switch, off until the owner turns it on.
  * It changes nothing about marking. Marking is as strict at every setting; "hints"
    only says how many hints come before Atlas tells you the answer.
  * Cardless either way: these are the owner's own lesson style, not data leaving
    the PC. A made-up value is refused in words, never quietly replaced.

Standard library only.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

FILE_NAME = "tutor-prefs.json"
STATE_PATH = "/api/tutor-settings"

CHUNKS = ("short", "normal", "long")
DEPTHS = ("beginner", "normal", "challenge")
LENGTHS = ("quick", "normal", "deep")
HINTS = (0, 1, 2)
DEFAULTS = {"chunk": "short", "hints": 2, "depth": "normal", "length": "normal"}

TITLE = "Teaching"
DETAIL = ("How Atlas teaches when you say \"teach me\": how big each piece is, how many "
          "hints you get before it tells you the answer, and how deep it goes.")
LABELS = {
    "chunk": {"title": "Piece size",
              "short": "Short pieces (2 sentences) - best by voice",
              "normal": "Normal pieces (4 sentences)",
              "long": "Long pieces (6 sentences)"},
    "hints": {"title": "Hints before the answer",
              "0": "No hints - tell me the answer if I miss",
              "1": "One hint",
              "2": "Two hints (default)"},
    "depth": {"title": "Depth",
              "beginner": "Beginner - plain words, small steps",
              "normal": "Normal",
              "challenge": "Challenge - assume I know the basics"},
    "length": {"title": "How much to cover",
               "quick": "Quick - 3 questions, a short lesson, brief notes",
               "normal": "Normal - 5 questions, a medium lesson, standard notes (default)",
               "deep": "Deep - 10 questions, a long lesson, detailed notes"},
}

_LOCK = threading.Lock()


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
    """Computed every time, so a test can point JARVIS_CONFIG_DIR at a temp folder."""
    return _config_dir() / FILE_NAME


def normalize(key: str, value):
    """The clean value for `key`, or None when it is not one of the allowed ones."""
    if key == "hints":
        if isinstance(value, bool):
            return None
        try:
            n = int(str(value).strip())
        except (TypeError, ValueError):
            return None
        return n if n in HINTS else None
    text = str(value or "").strip().casefold()
    return text if text in {"chunk": CHUNKS, "depth": DEPTHS, "length": LENGTHS}.get(key, ()) else None


def _read() -> dict:
    try:
        raw = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def load() -> dict:
    """Only the choices the owner has actually saved (valid ones). {} means "use the
    defaults", so a fresh install and a damaged file both read as no preference."""
    raw = _read()
    out = {}
    for key in DEFAULTS:
        if key in raw and normalize(key, raw[key]) is not None:
            out[key] = normalize(key, raw[key])
    return out


def current() -> dict:
    """Every choice in force: the saved ones over the defaults."""
    return {**DEFAULTS, **load()}


def save(changes: dict) -> dict:
    """Validate and save `changes` (any of chunk, hints, depth, length); return `current()`.
    Raises ValueError for an unknown key or a value that is not allowed."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError("nothing to change")
    clean = {}
    for key, value in changes.items():
        if key not in DEFAULTS:
            raise ValueError(f"Teaching has no setting called {key}")
        got = normalize(key, value)
        if got is None:
            raise ValueError(f"{key}: not one of "
                             f"{', '.join(str(x) for x in {'chunk': CHUNKS, 'hints': HINTS, 'depth': DEPTHS, 'length': LENGTHS}[key])}")
        clean[key] = got
    target = path()
    with _LOCK:
        try:
            doc = _read()
            doc.update(clean)
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, target)
        except OSError as exc:
            raise ValueError(f"the teaching settings could not be saved: {exc}") from exc
    return current()


def state() -> dict:
    """What both apps draw: each setting's title, its choices with plain labels, and the
    one in force."""
    cur = current()
    def choices(key, values):
        return [{"id": str(v), "label": LABELS[key][str(v)]} for v in values]
    return {"ok": True, "title": TITLE, "detail": DETAIL, "defaults": dict(DEFAULTS),
            "settings": [
                {"key": "chunk", "title": LABELS["chunk"]["title"], "value": cur["chunk"],
                 "choices": choices("chunk", CHUNKS)},
                {"key": "hints", "title": LABELS["hints"]["title"], "value": str(cur["hints"]),
                 "choices": choices("hints", HINTS)},
                {"key": "depth", "title": LABELS["depth"]["title"], "value": cur["depth"],
                 "choices": choices("depth", DEPTHS)},
                {"key": "length", "title": LABELS["length"]["title"], "value": cur["length"],
                 "choices": choices("length", LENGTHS)},
            ], **cur}


def handle_get(route: str, query: str = "") -> tuple:
    if route != STATE_PATH:
        return 404, {"ok": False, "error": "not_found"}
    return 200, state()


def handle_post(route: str, body: object) -> tuple:
    """POST /api/tutor-settings {"chunk"?, "hints"?, "depth"?} -> (200, state)."""
    if route != STATE_PATH:
        return 404, {"ok": False, "error": "not_found"}
    if not isinstance(body, dict) or not body:
        return 400, {"ok": False, "error": "bad_body",
                     "message": "send a JSON object with chunk, hints, depth or length"}
    try:
        save(body)
    except ValueError as exc:
        return 400, {"ok": False, "error": "bad_value", "message": str(exc)}
    out = state()
    out["said"] = "Saved. Your next lesson will use these."
    return 200, out


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap do_GET/do_POST so this module answers its own route; everything else goes
    straight to the original (the shape jarvis_answer_style.install uses; the ready
    plug-in plugins/ready/tutor-settings names this module, so no patch is needed)."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_tutor_prefs", False):
        return "tutor-settings   the teaching choices (already on)"

    from urllib.parse import urlsplit

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:                                # noqa: BLE001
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
        except Exception as exc:                         # noqa: BLE001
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
        except Exception:                                # noqa: BLE001
            body = None
        try:
            code, out = handle_post(route, body)
        except Exception as exc:                         # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_tutor_prefs = True
    do_POST._jarvis_tutor_prefs = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "tutor-settings   the teaching choices (GET/POST /api/tutor-settings)"
