"""jarvis_modes.py - "study mode": one sentence, several changes, a preview first, one undo.

THE OWNER'S ASK (2026-12-08): "greater flexibility to atlas across everything" -
and, from the review that followed (`reviews/flexibility-review-2026-12-08.md`),
the biggest gap: every setting changes one at a time, so "I am studying now" means
four separate sentences. A MODE is a named bundle of the settings chat can already
change at once, with no card:

    style      how a long answer is laid out   (`jarvis_answer_style`: auto / bullets / prose)
    words      plain everyday words, or not    (`jarvis_answer_style`: normal / simple)
    brevity    how much it says                (`jarvis_manner` dial: concise / balanced / thorough)
    formality  how it addresses you            (`jarvis_manner` dial: casual / warm_peer / ...)
    humor      how much it jokes               (`jarvis_manner` dial: 0 - 3)
    layout     the desktop's whole screen      (`jarvis_ui_layout`: simple / cockpit / ...)

THE GUARDRAIL, WHICH IS THE POINT. A mode may only hold keys from that list. Every
one is a setting that already changes at once, wording or look only, and never
raises a card because it never loosens anything: not what asks first, not a tool
switch, not an approval, not memory, not a key, not a spending limit, not a
network or account setting. There is no way to write one of those into a mode:
`clean()` drops any other key, and the suite fails if the list grows without a
decision. Each value is set through the SAME function the Settings control calls,
so each setting keeps its own checks.

THE SHAPE (nothing is guessed, nothing is applied by a question)
    "study mode" / "what would study mode change?"
         -> PREVIEW only: each setting, what it is now, what it would become.
            Nothing changes. It ends with the exact words that apply it.
    "start study mode" / "switch to study mode" / "apply study mode"
         -> applies it, remembers what each setting was a moment before, and
            says what changed and how to put it back.
    "undo that mode" / "turn off study mode" / "back to normal"
         -> puts every setting it changed back to what it was, and asks the
            desktop to undo its layout change when the mode made one.
    "save this as my reading mode"   -> keeps today's wording settings as a mode.
    "what modes do I have" / "which mode am I in" / "forget my reading mode".

Standard library only. `jarvis_quick` calls `handle()`; state is one small file,
`modes.json`, beside the other settings. Never any network call, never a model.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional

try:                                                  # beside the framework, in use
    import jarvis_framework as fw
except Exception:                                     # pragma: no cover - tests, bare checkout
    fw = None

#: The ONLY keys a mode may hold, in the order they are said. Adding one is an
#: owner decision (it must be a no-card, instant, non-loosening setting).
KEYS = ("style", "words", "brevity", "formality", "humor", "layout")

#: Names chat must leave to the features that already own them ("focus mode" is
#: the focus session, "power mode" is the power settings, and so on).
RESERVED = frozenset({
    "focus", "power", "private", "temporary", "incognito", "dark", "light", "night", "safe",
    "developer", "debug", "demo", "creator", "coder", "big", "quiet", "silent", "sleep",
    "airplane", "do not disturb", "handoff", "default", "normal", "auto", "voice", "live",
    "game", "gaming", "sandbox", "lock", "app lock", "mode",
})

#: Built-in modes. Wording and look only (see the guardrail above).
BUILTIN = {
    "study": {
        "about": "slow, plain and thorough, with bullets for long answers",
        "values": {"style": "bullets", "words": "simple", "brevity": "thorough"},
    },
    "travel": {
        "about": "short answers in everyday words on a simple screen",
        "values": {"style": "auto", "words": "simple", "brevity": "concise", "layout": "simple"},
    },
    "evening": {
        "about": "relaxed and brief, with a lighter tone",
        "values": {"brevity": "concise", "formality": "casual", "humor": 1},
    },
    "brief": {
        "about": "the shortest answers, bullets when there are several things",
        "values": {"style": "bullets", "brevity": "concise"},
    },
}

MAX_CUSTOM = 12
NAME_MAX = 24
LAYOUT_NAMES = {"simple": "Simple", "onebox": "One box", "cockpit": "Just Talk",
                "studio": "Custom Grid", "ambient": "Face Only"}
LIFETIME_NOTE_S = 0          # a mode has no timer: it stays until undone or replaced

_LABEL = {"style": "long answers", "words": "words", "brevity": "answer length",
          "formality": "tone", "humor": "humour", "layout": "desktop screen"}
_VALUE_WORDS = {
    "style": {"auto": "bullets when long", "bullets": "bullets", "prose": "no bullets"},
    "words": {"normal": "normal", "simple": "simple, everyday"},
    "brevity": {"concise": "short", "balanced": "medium", "thorough": "thorough"},
    "formality": {"casual": "casual", "warm_peer": "warm", "formal_butler": "formal",
                  "tactical": "plain and direct"},
    "humor": {0: "none", 1: "a little", 2: "dry", 3: "playful"},
}

_LOCK = threading.RLock()
_clock: Callable[[], float] = time.time


# --------------------------------------------------------------------------
#   Where it lives, and the settings it reads and writes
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
    return _config_dir() / "modes.json"


def _load() -> dict:
    try:
        raw = json.loads(state_path().read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            custom = raw.get("custom") if isinstance(raw.get("custom"), dict) else {}
            active = raw.get("active") if isinstance(raw.get("active"), dict) else None
            return {"custom": custom, "active": active}
    except Exception:
        pass
    return {"custom": {}, "active": None}


def _save(data: dict) -> None:
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _style_mod():
    import jarvis_answer_style as A
    return A


def _manner_mod():
    import jarvis_manner as M
    return M


def read_now() -> dict:
    """The current value of every setting a mode can hold, except `layout`
    (the desktop owns that and the backend cannot read it)."""
    out = {}
    try:
        A = _style_mod()
        out["style"], out["words"] = A.current(), A.current_words()
    except Exception:
        pass
    try:
        dials = _manner_mod().dials()
        for key in ("brevity", "formality", "humor"):
            if key in dials:
                out[key] = dials[key]
    except Exception:
        pass
    return out


def _write_one(key: str, value) -> tuple:
    """Set ONE setting through the function its own control calls. (ok, why)."""
    try:
        if key == "style":
            _style_mod().set_style(value)
        elif key == "words":
            _style_mod().set_words(value)
        elif key in ("brevity", "formality", "humor"):
            ok, why = _manner_mod().set_dial(key, value)
            if not ok:
                return False, why
        else:
            return False, "not a setting a mode may hold"
        return True, ""
    except Exception as exc:                          # noqa: BLE001 - said, not hidden
        return False, str(exc) or "that setting would not take it"


# --------------------------------------------------------------------------
#   Checking what a mode holds
# --------------------------------------------------------------------------

def _valid(key: str, value) -> bool:
    if key == "style":
        return value in ("auto", "bullets", "prose")
    if key == "words":
        return value in ("normal", "simple")
    if key == "brevity":
        return value in ("concise", "balanced", "thorough")
    if key == "formality":
        return value in ("casual", "warm_peer", "formal_butler", "tactical")
    if key == "humor":
        return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 3
    if key == "layout":
        return value in LAYOUT_NAMES
    return False


def clean(values) -> dict:
    """Only the keys a mode may hold, each with a valid value. Anything else -
    a tool switch, an approval, a key, an unknown value - is DROPPED, not kept."""
    out = {}
    if isinstance(values, dict):
        for key in KEYS:
            if key in values and _valid(key, values[key]):
                out[key] = values[key]
    return out


def _slug(name: str) -> str:
    n = re.sub(r"[^a-z0-9 ]+", " ", str(name or "").lower())
    n = re.sub(r"^(?:my|the|a)\s+", "", " ".join(n.split()))
    return re.sub(r"\s+mode$", "", n).strip()


def valid_name(name: str) -> bool:
    n = _slug(name)
    return bool(n) and len(n) <= NAME_MAX and n not in RESERVED and not re.search(r"\d{4,}", n)


def all_modes(data: Optional[dict] = None) -> dict:
    """name -> {"about", "values", "builtin"}; the owner's own never replace a built-in."""
    data = data or _load()
    out = {n: {"about": m["about"], "values": dict(m["values"]), "builtin": True}
           for n, m in BUILTIN.items()}
    for n, vals in (data.get("custom") or {}).items():
        if n in out or not valid_name(n):
            continue
        v = clean(vals)
        if v:
            out[n] = {"about": "your own", "values": v, "builtin": False}
    return out


def find_mode(phrase: str) -> Optional[str]:
    n = _slug(phrase)
    return n if n in all_modes() else None


# --------------------------------------------------------------------------
#   The words
# --------------------------------------------------------------------------

def _say_value(key: str, value) -> str:
    if key == "layout":
        return f"the {LAYOUT_NAMES.get(value, value)} layout"
    return _VALUE_WORDS.get(key, {}).get(value, str(value))


def preview_words(name: str) -> str:
    modes = all_modes()
    mode = modes[name]
    now = read_now()
    lines = []
    for key in KEYS:
        if key not in mode["values"]:
            continue
        want = mode["values"][key]
        if key == "layout":
            lines.append(f"- {_LABEL[key]}: switch to {_say_value(key, want)}")
        elif now.get(key) == want:
            lines.append(f"- {_LABEL[key]}: {_say_value(key, want)} (already)")
        else:
            was = _say_value(key, now[key]) if key in now else "as it is"
            lines.append(f"- {_LABEL[key]}: {was} -> {_say_value(key, want)}")
    return (f"{name.title()} mode is {mode['about']}. It would change:\n" + "\n".join(lines)
            + f"\nNothing has changed yet. Say \"start {name} mode\" to turn it on, and "
              "\"undo that mode\" to put everything back.")


# --------------------------------------------------------------------------
#   Apply, undo, save, forget
# --------------------------------------------------------------------------

def _layout_handle(text: str) -> Optional[str]:
    try:
        import jarvis_ui_layout as UI
        return UI.handle(text)
    except Exception:                                 # noqa: BLE001 - said, not hidden
        return None


def apply(name: str, *, layout_handler: Optional[Callable[[str], Optional[str]]] = None) -> str:
    """Turn a mode on. Remembers what each setting was, so `undo()` can put it back."""
    modes = all_modes()
    if name not in modes:
        return f"I do not have a mode called {name}. Say \"what modes do I have\"."
    layout_handler = layout_handler or _layout_handle
    values = modes[name]["values"]
    before = read_now()
    with _LOCK:
        data = _load()
        prior = data.get("active")
        # Switching from one mode to another keeps the ORIGINAL settings, so "undo"
        # always goes back to how it was before any mode, not to the previous mode.
        snapshot = dict(prior["snapshot"]) if prior and isinstance(prior.get("snapshot"), dict) else {}
        layout_changed = bool(prior and prior.get("layout_changed"))
    changed, failed = [], []
    for key in KEYS:
        if key not in values or key == "layout":
            continue
        want = values[key]
        if before.get(key) == want:
            continue
        ok, why = _write_one(key, want)
        if ok:
            snapshot.setdefault(key, before.get(key))
            changed.append(key)
        else:
            failed.append(f"{_LABEL[key]} ({why})")
    layout_said = ""
    if "layout" in values:
        layout_said = layout_handler(f"switch to the {LAYOUT_NAMES[values['layout']]} layout") or ""
        layout_changed = layout_changed or layout_said.startswith("Done")
    with _LOCK:
        data = _load()
        data["active"] = {"name": name, "snapshot": snapshot, "layout_changed": layout_changed,
                          "at": _clock()}
        _save(data)
    parts = [f"{name.title()} mode is on."]
    if changed:
        parts.append("Changed: " + ", ".join(
            f"{_LABEL[k]} to {_say_value(k, values[k])}" for k in changed) + ".")
    else:
        parts.append("Your wording settings were already that way.")
    if layout_said:
        parts.append(layout_said.replace(" Say \"undo that layout change\" to put it back.", ""))
    if failed:
        parts.append("I could not set: " + "; ".join(failed) + ". The rest is done.")
    parts.append("Say \"undo that mode\" to put everything back.")
    return " ".join(parts)


def undo(*, layout_handler: Optional[Callable[[str], Optional[str]]] = None) -> str:
    """Put back everything the active mode changed. Says what it could not."""
    layout_handler = layout_handler or _layout_handle
    with _LOCK:
        data = _load()
        active = data.get("active")
    if not active:
        return "No mode is on, so there is nothing to put back."
    snapshot = active.get("snapshot") if isinstance(active.get("snapshot"), dict) else {}
    back, failed = [], []
    for key in KEYS:
        if key == "layout" or key not in snapshot:
            continue
        ok, why = _write_one(key, snapshot[key])
        (back if ok else failed).append(_LABEL[key] if ok else f"{_LABEL[key]} ({why})")
    layout_said = ""
    if active.get("layout_changed"):
        layout_said = layout_handler("undo that layout change") or ""
    with _LOCK:
        data = _load()
        data["active"] = None
        _save(data)
    name = str(active.get("name") or "the")
    parts = [f"{name.title()} mode is off."]
    if back:
        parts.append("Put back: " + ", ".join(back) + ".")
    if layout_said:
        parts.append(layout_said)
    if failed:
        parts.append("I could not put back: " + "; ".join(failed) + ".")
    return " ".join(parts)


def save_current(name: str) -> str:
    """Keep today's wording settings (never the layout, which the PC cannot read)."""
    if not valid_name(name):
        return ("Pick a plain name for it, one or two words, and not one that already means "
                "something else, like focus or power.")
    slug = _slug(name)
    if slug in BUILTIN:
        return f"{slug.title()} mode is one of mine and stays as it is. Pick another name."
    with _LOCK:
        data = _load()
        if slug not in data["custom"] and len(data["custom"]) >= MAX_CUSTOM:
            return f"You already have {MAX_CUSTOM} modes of your own. Forget one first."
        values = clean(read_now())
        data["custom"][slug] = values
        _save(data)
    return (f"Saved {slug.title()} mode with your settings as they are now (answer length, "
            "tone, words and long-answer style). Say \"start " + slug + " mode\" any time.")


def forget(name: str) -> str:
    slug = _slug(name)
    with _LOCK:
        data = _load()
        if slug in BUILTIN:
            return f"{slug.title()} mode is one of mine, so I keep it."
        if slug not in data["custom"]:
            return f"You have no mode called {slug}."
        del data["custom"][slug]
        if data.get("active") and data["active"].get("name") == slug:
            data["active"] = None
        _save(data)
    return f"Forgot {slug.title()} mode."


def list_words() -> str:
    data = _load()
    modes = all_modes(data)
    lines = [f"- {n.title()}: {m['about']}" for n, m in modes.items()]
    active = data.get("active")
    tail = (f" {str(active['name']).title()} mode is on." if active else " No mode is on.")
    return "Modes you can use:\n" + "\n".join(lines) + "\n" + tail.strip() + \
        " Say a mode's name to see what it changes before it does."


# --------------------------------------------------------------------------
#   The sentence
# --------------------------------------------------------------------------

def _norm(text: str) -> str:
    t = " ".join(str(text or "").lower().replace("’", "'").split())
    return t.strip(" .!?")


_NAME = r"(?P<name>[a-z][a-z0-9 ]{0,30}?)"
_LEAD = r"^(?:please\s+|atlas\s+|hey atlas\s+|can you\s+|could you\s+)?"
_APPLY = re.compile(_LEAD + r"(?:start|begin|turn on|switch to|go into|go to|enter|apply|use|activate|put me in)\s+(?:my\s+|the\s+)?"
                    + _NAME + r"\s+mode$")
_PREVIEW = re.compile(
    _LEAD + r"(?:what\s+(?:would|does|do)\s+(?:the\s+|my\s+)?" + _NAME + r"\s+mode\s+(?:change|do)"
    r"|what(?:'s|\s+is)\s+in\s+(?:the\s+|my\s+)?" + r"(?P<name2>[a-z][a-z0-9 ]{0,30}?)\s+mode"
    r"|(?:tell me about|explain|show me|preview)\s+(?:the\s+|my\s+)?(?P<name3>[a-z][a-z0-9 ]{0,30}?)\s+mode"
    r"|(?:the\s+|my\s+)?(?P<name4>[a-z][a-z0-9 ]{0,30}?)\s+mode)$")
_OFF = re.compile(
    r"^(?:please\s+|atlas\s+)?(?:undo\s+(?:that|the|my)\s+(?:last\s+)?mode(?:\s+change)?"
    r"|(?:turn off|stop|end|leave|exit)\s+(?:the\s+|my\s+)?(?:(?P<off>[a-z][a-z0-9 ]{0,30}?)\s+)?mode"
    r"|back to normal|go back to normal|put (?:everything|it all) back)$")
_SAVE = re.compile(
    _LEAD + r"(?:save|keep|remember)\s+(?:this|these|my settings|how you(?:'re| are) set up|the current settings)"
    r"(?:\s+as)?\s+(?:a\s+|my\s+)?(?:mode\s+(?:called|named)\s+)?(?P<name>[a-z][a-z0-9 ]{0,30}?)(?:\s+mode)?$")
_FORGET = re.compile(
    _LEAD + r"(?:forget|delete|remove)\s+(?:my\s+|the\s+)?" + _NAME + r"\s+mode$")
_LIST = re.compile(
    r"^(?:what|which)\s+modes\s+(?:do i have|are there|can i use|do you have)$"
    r"|^(?:list|show)\s+(?:my\s+|the\s+)?modes$"
    r"|^(?:what|which)\s+mode\s+(?:am i in|is on|are you in)$")


def parse(text: str) -> Optional[dict]:
    """The sentence as `{"act": ..., "name": ...}`, or None when it is not about a
    mode. Whole sentences only; a name that is not a known mode is not ours."""
    t = _norm(text)
    if not t or "mode" not in t and not re.search(r"back to normal|put (?:everything|it all) back", t):
        return None
    if _LIST.match(t):
        return {"act": "list", "name": ""}
    m = _OFF.match(t)
    if m:
        # "turn off dark mode" and "stop focus mode" belong to other features: a
        # NAMED mode must be one of ours, an unnamed "that mode" always is.
        named = m.group("off")
        if named and _slug(named) not in all_modes() and _slug(named) not in ("that", "this", "current", "last"):
            return None
        if "mode" not in t and not _load().get("active"):
            return None             # a bare "back to normal" is ours only while a mode is on
        return {"act": "off", "name": ""}
    m = _SAVE.match(t)
    if m and "mode" in t:
        name = _slug(m.group("name"))
        return {"act": "save", "name": name} if name else None
    m = _FORGET.match(t)
    if m:
        name = _slug(m.group("name"))
        return {"act": "forget", "name": name} if name in all_modes() else None
    m = _APPLY.match(t)
    if m:
        name = find_mode(m.group("name"))
        return {"act": "apply", "name": name} if name else None
    m = _PREVIEW.match(t)
    if m:
        name = find_mode(m.group("name") or m.group("name2") or m.group("name3")
                         or m.group("name4") or "")
        return {"act": "preview", "name": name} if name else None
    return None


def handle(text: str) -> Optional[str]:
    """The chat path: a sentence in, plain words out, None when it is not ours."""
    got = parse(text)
    if got is None:
        return None
    act, name = got["act"], got["name"]
    if act == "list":
        return list_words()
    if act == "preview":
        return preview_words(name)
    if act == "apply":
        return apply(name)
    if act == "off":
        return undo()
    if act == "save":
        return save_current(name)
    if act == "forget":
        return forget(name)
    return None
