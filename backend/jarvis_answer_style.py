"""jarvis_answer_style.py - how a TYPED answer is laid out: bullets when it is long.

THE OWNER'S ASK, 2026-11-25: "if atlas has a long response can it be put with
bullet points" - and, in the same breath, "make sure I can adjust it in the
settings and adjust it through chat if i want to". So this is a real dial, kept
in a file, changed from either app or from chat, exactly like jarvis_manner.

THE THREE STYLES
    auto     (the default) - one plain sentence first, then one bullet per item
             once an answer has three or more separate items, or would run past
             about four sentences. A short answer stays a sentence.
    bullets  - the same, but any answer with more than one item is bulleted even
             when it is short.
    prose    - never bullets and never lists: how it has always been.

SIMPLE WORDS (2026-12-05, the owner's ask: "can I specify ... how I want the
results to be presented in terms of length or directness or simplicity")
    A second, independent switch kept in the same file: `words` is `normal`
    (the default; adds nothing) or `simple` (a short note asking for everyday
    words, short sentences, the answer first, and every technical term explained
    in a few words right where it is used). Length already has its own dial
    ("keep your answers short", jarvis_manner's brevity). Unlike the layout
    note, the simple-words note also goes on a conversation's FIRST question,
    because someone who asked for it expects it at once; with the switch off
    that first request is the same bytes as before.

WHAT IT IS NOT
    It is not a Markdown engine. The reply stays plain text, and the chat pane
    already keeps line breaks (`white-space: pre-wrap`), so a line that starts
    with "- " is drawn as a bulleted line with no renderer change at all.
    It never touches a SPOKEN answer: the voice lane keeps
    `jarvis_agent.SPOKEN_NOTE`, which forbids lists and symbols because
    everything it writes is read aloud. This note is added only to a typed turn.

WHERE IT IS KEPT
    `answer-style.json` in the backend's config folder, beside `manner.json`
    and `web-search.json`, so a change made in the desktop, on the phone or
    through chat is the same change. A missing or damaged file is `auto`.

WHY A SEPARATE MODULE
    `jarvis_agent` already carries four notes that say how to answer (spoken,
    Live, cut-off, crisis). Each one is a module's own business; this one is
    this module's, so the words that go to the model live beside the setting
    that chooses them and can be tested without a model.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

AUTO = "auto"
BULLETS = "bullets"
PROSE = "prose"
STYLES = (AUTO, BULLETS, PROSE)
DEFAULT = AUTO

FILE_NAME = "answer-style.json"

NORMAL = "normal"
SIMPLE = "simple"
WORDS = (NORMAL, SIMPLE)
WORDS_DEFAULT = NORMAL
WORDS_TITLE = "Simple words"
WORDS_DETAIL = (
    "Atlas can answer in everyday words, with each technical term explained "
    "where it is used. It changes only the wording, never what Atlas does, "
    "asks or remembers.")
WORDS_LABEL = {
    NORMAL: "Everyday wording (default)",
    SIMPLE: "Simple words, explain technical terms",
}
WORDS_WHY = {
    NORMAL: "Atlas words answers as it normally does.",
    SIMPLE: ("Short sentences and plain words, the answer first, and a few "
             "words of explanation beside any technical term."),
}
WORDS_NOTE = (
    "Answer in simple, everyday words for a smart reader who is new to the "
    "subject. Put the answer first, use short sentences, and when a technical "
    "term is unavoidable, explain it in a few words right where you use it. "
    "Keep every fact, number and caveat; only the wording changes.")

TITLE = "Long answers"
DETAIL = (
    "When an answer has several parts, Atlas can lay them out as bullet "
    "points instead of one long paragraph. Spoken answers are never bulleted - "
    "they are read aloud.")

LABEL = {
    AUTO: "Bullet points when it helps (default)",
    BULLETS: "Always bullet points for a list",
    PROSE: "Plain paragraphs, never bullets",
}

WHY = {
    AUTO: "A one-line answer stays a sentence; a list of three or more gets bullets.",
    BULLETS: "Any answer with more than one part is broken into bullets, however short.",
    PROSE: "Every answer is written as ordinary sentences and paragraphs.",
}

#: The line each style adds to a TYPED turn's system messages. `prose` adds
#: nothing at all - 0 tokens, and the same bytes the model got before this
#: module existed - which is also what makes turning it off fully reversible.
_COMMON = (
    "This answer will be READ, not spoken, so light layout is allowed. "
    "Never use headings, tables, code blocks, nested bullets, emojis, or any "
    "HTML. Write a bullet as a line that begins \"- \" and keep each bullet to "
    "one line. Never let a bullet carry more than one idea."
)

NOTE = {
    AUTO: (
        "When the answer has three or more separate parts, or would run past "
        "about four sentences, open with one short plain sentence and then put "
        "each part on its own bullet. Otherwise answer in ordinary sentences. "
        + _COMMON),
    BULLETS: (
        "When the answer has more than one part, open with one short plain "
        "sentence and then put each part on its own bullet, even if the answer "
        "is short. A single-part answer stays one sentence. "
        + _COMMON),
    PROSE: "",
}

_LOCK = threading.Lock()


def _config_dir() -> Path:
    """The folder the rest of the backend uses, found the same way.

    `JARVIS_CONFIG_DIR` wins when it is set: it is the documented way a test
    points this module at a throwaway folder, and a module that ignored it
    would write into the owner's real config folder during a suite run.
    """
    override = str(os.environ.get("JARVIS_CONFIG_DIR", "") or "").strip()
    if override:
        return Path(override)
    try:
        import jarvis_manner

        return jarvis_manner._config_dir()
    except Exception:  # noqa: BLE001 - a backend without manner still works
        pass
    try:
        import jarvis_search

        return jarvis_search._config_dir()
    except Exception:  # noqa: BLE001
        pass
    return Path.home() / ".openjarvis"


def path() -> Path:
    """Where the setting lives. Computed, never cached, so a test can point
    JARVIS_CONFIG_DIR at a temp folder."""
    return _config_dir() / FILE_NAME


def normalize_style(value) -> str:
    """A style id from anything an owner or an app might send, or "" if it is
    not one of the three. Aliases are what people actually type."""
    text = str(value or "").strip().casefold()
    if not text:
        return ""
    if text in STYLES:
        return text
    if text in ("auto", "automatic", "sometimes", "when it helps", "default",
                "bullet points when it helps",
                "bullet points when it helps (default)"):
        return AUTO
    if text in ("bullet", "bulleted", "bullets", "bullet points", "list",
                "lists", "always", "always bullet points",
                "points", "bulleted list", "always bullet points for a list"):
        return BULLETS
    if text in ("prose", "paragraph", "paragraphs", "plain", "plain text",
                "never", "no bullets", "sentences", "plain paragraphs, never bullets"):
        return PROSE
    return ""


def normalize_words(value) -> str:
    """`normal` or `simple` from anything an owner or an app might send, or ""."""
    text = str(value or "").strip().casefold()
    if text in WORDS:
        return text
    if text in ("simple words", "simple", "simply", "plain words", "easy",
                "everyday words", "beginner", "on", "yes", "true",
                "simple words, explain technical terms"):
        return SIMPLE
    if text in ("normal words", "normal wording", "standard", "default", "off",
                "no", "false", "everyday wording", "everyday wording (default)"):
        return NORMAL
    return ""


def _read() -> dict:
    try:
        raw = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def current() -> str:
    """The style in force. Unreadable or damaged file means the default."""
    return normalize_style(_read().get("style")) or DEFAULT


def current_words() -> str:
    """`normal` or `simple`. Unreadable or damaged file means `normal`."""
    return normalize_words(_read().get("words")) or WORDS_DEFAULT


def _write(patch: dict) -> None:
    """Merge `patch` into the file (so one setting never resets the other)."""
    target = path()
    with _LOCK:
        try:
            doc = _read()
            doc.update(patch)
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, target)
        except OSError as exc:
            raise OSError(f"the answer style could not be saved: {exc}") from exc


def _note_hand(key: str) -> None:
    """A mode rule must leave what the owner chose (jarvis_modes, 2026-12-30)."""
    try:
        import jarvis_modes
        jarvis_modes.note_hand(key)
    except Exception:  # noqa: BLE001 - a backend without modes still works
        pass


def set_style(value) -> str:
    """Save one of the three styles and return it. Raises ValueError on
    anything else - a made-up value is a refusal, never a silent default."""
    style = normalize_style(value)
    if not style:
        raise ValueError(f"not one of {STYLES}: {value!r}")
    _write({"style": style})
    _note_hand("style")
    return style


def set_words(value) -> str:
    """Save `normal` or `simple` and return it. Raises ValueError otherwise."""
    words = normalize_words(value)
    if not words:
        raise ValueError(f"not one of {WORDS}: {value!r}")
    _write({"words": words})
    _note_hand("words")
    return words


def note_message(style: str = "") -> dict | None:
    """The system message for a TYPED turn, or None when there is nothing to say.

    `prose` returns None on purpose: no note means the model gets exactly the
    bytes it got before this module existed.
    """
    chosen = normalize_style(style) or current()
    text = NOTE.get(chosen, "")
    if current_words() == SIMPLE:
        text = (text + " " + WORDS_NOTE).strip()
    if not text:
        return None
    return {"role": "system", "content": text}


def words_message() -> dict | None:
    """Only the simple-words note, or None when the switch is off. The agent
    puts this on a conversation's FIRST typed question (the layout note waits
    for the first follow-up, whose request is pinned byte for byte)."""
    if current_words() != SIMPLE:
        return None
    return {"role": "system", "content": WORDS_NOTE}


def said(style: str) -> str:
    """What the owner is told when the style changes. Plain words, one line."""
    chosen = normalize_style(style) or DEFAULT
    return {
        AUTO: ("Long answers now come as bullet points, and short ones stay "
               "sentences."),
        BULLETS: ("Answers with more than one part now come as bullet points, "
                  "however short."),
        PROSE: "Answers are now written as plain paragraphs, with no bullets.",
    }[chosen]


WORDS_SAID = {
    NORMAL: "Answers are back to my usual wording.",
    SIMPLE: ("Answers will now use simple words, with each technical term "
             "explained where it appears."),
}


def handle_set_words(value) -> tuple[bool, str, str]:
    """Change the simple-words switch from a chat sentence or a route. Cardless."""
    try:
        words = set_words(value)
    except ValueError:
        return False, current_words(), (
            "I can answer in simple words or in my usual wording. Which one?")
    except OSError as exc:
        return False, current_words(), f"I could not save that: {exc}"
    return True, words, WORDS_SAID[words]


def handle_set(payload) -> tuple[bool, str, str]:
    """Change the style from a chat sentence's payload.

    Accepts the payload a quick lane builds (`{"style": ...}`) or a bare value,
    and returns `(ok, style_now, sentence_to_say)`. It raises no card: this
    dial changes wording only, exactly like `jarvis_manner`'s, and the owner
    asked to be able to change it through chat.
    """
    value = payload
    if isinstance(payload, dict):
        if payload.get("words") and not payload.get("style"):
            ok, _w, msg = handle_set_words(payload.get("words"))
            return ok, current(), msg
        value = (payload.get("style") or payload.get("value")
                 or payload.get("answer_style") or "")
    try:
        style = set_style(value)
    except ValueError:
        return False, current(), (
            "I can lay answers out three ways: bullet points when it helps, "
            "always bullet points for a list, or plain paragraphs. Which one?")
    except OSError as exc:
        return False, current(), f"I could not save that: {exc}"
    return True, style, said(style)


# --------------------------------------------------------------------------
#   The route (GET the three choices, POST one change) - installed by the
#   loader, exactly like jarvis_read_aloud.py's own route
# --------------------------------------------------------------------------

STATE_PATH = "/api/answer-style"

#: The "how sure is Atlas" line (jarvis_confidence.py): its own setting, set
#: from both apps through this route since 2026-12-23. Chat changes the same one.
CONFIDENCE_TITLE = "How sure Atlas is"
CONFIDENCE_DETAIL = ("A short line after an answer, saying how sure Atlas is and "
                     "why.")
CONFIDENCE_CHOICES = (
    ("auto", "When unsure, or when it matters",
     "Shown when Atlas is unsure, or the question is about health, money or code."),
    ("unsure", "Only when unsure", "Shown only when Atlas is not sure."),
    ("matters", "Only when it matters",
     "Shown on health, money or code answers Atlas is not certain of."),
    ("asked", "Only when I ask", "Say \"how sure are you?\" to see it."),
    ("never", "Never", "No line, even when asked."),
)


def confidence_state() -> dict | None:
    """The line's setting with its choices, or None on a PC without it."""
    try:
        import jarvis_confidence
        mode = jarvis_confidence.settings()["show"]
    except Exception:                                   # noqa: BLE001
        return None
    return {"mode": mode, "title": CONFIDENCE_TITLE, "detail": CONFIDENCE_DETAIL,
            "choices": [{"id": i, "label": label, "why": why}
                        for i, label, why in CONFIDENCE_CHOICES]}


def handle_set_confidence(value) -> tuple[bool, str]:
    """(saved, the sentence to say). Cardless: it only shows or hides a line."""
    wanted = str(value or "").strip().lower()
    if wanted not in [c[0] for c in CONFIDENCE_CHOICES]:
        return False, "I do not know that choice for how sure I am."
    try:
        import jarvis_confidence
        out = jarvis_confidence.set_show(wanted)
    except Exception as exc:                            # noqa: BLE001
        return False, f"I could not save that: {type(exc).__name__}"
    return bool(out.get("ok")), str(out.get("say") or "")


def state() -> dict:
    """The setting as both apps draw it: the three choices, their labels and
    their one-line reasons, and the one in force. Read fresh every time."""
    chosen = current()
    return {
        "ok": True,
        "style": chosen,
        "title": TITLE,
        "detail": DETAIL,
        "default": DEFAULT,
        "choices": [{"id": s, "label": LABEL[s], "why": WHY[s]} for s in STYLES],
        "words": current_words(),
        "words_title": WORDS_TITLE,
        "words_detail": WORDS_DETAIL,
        "words_choices": [{"id": w, "label": WORDS_LABEL[w], "why": WORDS_WHY[w]}
                          for w in WORDS],
        "confidence": confidence_state(),
    }


def handle_get(route: str, query: str = "") -> tuple:
    """GET /api/answer-style -> (200, the state). A read; nothing is written."""
    if route != STATE_PATH:
        return 404, {"ok": False, "error": "not_found"}
    return 200, state()


def handle_post(route: str, body: object) -> tuple:
    """POST /api/answer-style {"style": "auto"|"bullets"|"prose"} -> (200, state).

    Cardless either way: it changes only how a typed answer is laid out.
    A made-up value is refused in words, never silently defaulted.
    """
    if route != STATE_PATH:
        return 404, {"ok": False, "error": "not_found"}
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "bad_body",
                     "message": "the request body must be a JSON object"}
    unknown = sorted(set(body) - {"style", "words", "confidence"})
    if unknown:
        return 400, {"ok": False, "error": "unknown_setting",
                     "message": f"the answer layout has no setting called "
                                f"{unknown[0]}"}
    if "confidence" in body and set(body) == {"confidence"}:
        ok, message = handle_set_confidence(body.get("confidence"))
        if not ok:
            return 400, {"ok": False, "error": "bad_value", "message": message}
        out = state()
        out["said"] = message
        return 200, out
    if "confidence" in body:
        return 400, {"ok": False, "error": "bad_body",
                     "message": "change one thing at a time"}
    if "words" in body and "style" not in body:
        ok, words, message = handle_set_words(body.get("words"))
        if not ok:
            return 400, {"ok": False, "error": "bad_value", "message": message,
                         "words": words}
        out = state()
        out["said"] = message
        return 200, out
    ok, style, message = handle_set(body.get("style"))
    if not ok:
        return 400, {"ok": False, "error": "bad_value", "message": message,
                     "style": style}
    if "words" in body:
        ok, words, message = handle_set_words(body.get("words"))
        if not ok:
            return 400, {"ok": False, "error": "bad_value", "message": message,
                         "words": words}
    out = state()
    out["said"] = message
    return 200, out


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET`/`do_POST` so this module answers its own route.

    Every other request goes straight to the original, untouched - the same
    shape `jarvis_read_aloud.install()` and `jarvis_antislop.install()` use,
    and the reason this feature needs no patch: `plugins/ready/answer-style/
    plugin.json` names this module and `jarvis_plugins.py` makes the call the
    patch would have made.
    """
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_answer_style", False):
        return "answer-style   the typed answer layout (already on)"

    from urllib.parse import urlsplit

    # The answer-button choices (jarvis_answer_buttons.py, 2026-12-14) ride on
    # this same drop-in: GET/POST /api/answer-buttons, same token and origin
    # checks, so they need no patch and no plug-in folder of their own.
    def _buttons_route(route: str):
        try:                                      # your emoji reaction (jarvis_emoji.py)
            import jarvis_emoji
            if route == jarvis_emoji.ROUTE:
                return jarvis_emoji
        except Exception:                         # noqa: BLE001 - an older backend
            pass
        try:
            import jarvis_answer_buttons as JAB
        except Exception:                         # noqa: BLE001 - an older backend
            return None
        return JAB if route in (JAB.STATE_PATH, getattr(JAB, "NEEDS_PATH", None)) else None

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
        owner = _buttons_route(route)
        if route != STATE_PATH and owner is None:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = (owner.handle_get if owner else handle_get)(route, parts.query)
        except Exception as exc:                  # noqa: BLE001 - never a traceback page
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        route = parts.path.rstrip("/")
        owner = _buttons_route(route)
        if route != STATE_PATH and owner is None:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:
            body = None
        try:
            code, out = (owner.handle_post if owner else handle_post)(route, body)
        except Exception as exc:                  # noqa: BLE001 - never a traceback page
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_answer_style = True
    do_POST._jarvis_answer_style = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    # Tap-to-fix for dictation (jarvis_voice_fixes.py, 2026-12-22): GET/POST
    # /api/voice/fixes, with the same token and origin checks.
    try:
        import jarvis_voice_fixes
        jarvis_voice_fixes.install(handler_cls, origin_ok=origin_ok, token_ok=token_ok,
                                   read_body=read_body)
    except Exception:                             # noqa: BLE001 - never costs the drop-in
        pass
    # "Tidy up" for Atlas's own text boxes (jarvis_polish.py, 2026-12-27):
    # POST /api/tidy, with the same token and origin checks.
    try:
        import jarvis_polish
        jarvis_polish.install(handler_cls, origin_ok=origin_ok, token_ok=token_ok,
                              read_body=read_body)
    except Exception:                             # noqa: BLE001 - never costs the drop-in
        pass
    # "What left this PC" (jarvis_outside_log.py, 2026-12-21) rides on this same
    # drop-in: its socket hook starts here, so it watches from the first
    # connection this process makes, and it adds one read-only route.
    try:
        import jarvis_outside_log
        jarvis_outside_log.install(handler_cls, origin_ok=origin_ok, token_ok=token_ok,
                                   read_body=read_body)
    except Exception:                             # noqa: BLE001 - never costs the drop-in
        pass
    # The device's default apps and directions (jarvis_default_apps.py,
    # 2026-12-31): GET/POST /api/default-apps, same token and origin checks.
    try:
        import jarvis_default_apps
        jarvis_default_apps.install(handler_cls, origin_ok=origin_ok, token_ok=token_ok,
                                    read_body=read_body)
    except Exception:                             # noqa: BLE001 - never costs the drop-in
        pass
    return ("answer-style   the typed answer layout (GET/POST /api/answer-style) and the "
            "answer-button choices (GET/POST /api/answer-buttons)")
