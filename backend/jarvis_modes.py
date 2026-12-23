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
    coach      coach on school work, not write (`jarvis_answer_style`: on / off)
    layout     the desktop's whole screen      (`jarvis_ui_layout`: simple / cockpit / ...)
    motion     how much moves on screen        (each app's own Motion setting)
    theme      the colours                     (each app's own theme)

EACH MODE HAS A DEFAULT LOOK, AND THE OWNER CHANGES IT (2026-12-23). `motion`
and `theme` are kept by each app, so this module only NAMES them: the answer
carries `mode_look` in X-Jarvis-Route and the app that asked applies it,
remembers what it had, and puts it back on "undo that mode". The app never
overrides still movement or the high contrast theme the owner chose. "use still
movement in study mode" changes a mode's own default; "reset study mode" puts
it back.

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

RULES BY SITUATION (2026-12-08, the same ask). A rule says "use THIS mode in THAT
situation": "when I am on my phone use brief mode", "from 11pm to 7am use evening
mode". The situation is the device the chat is on or a daily time window - nothing
else, so a rule never reads a screen, a file or an app. A rule can only turn on a
MODE, and a mode can only hold the six wording and look keys above, so a rule can
never loosen anything either. Three promises keep it from acting behind the
owner's back:

  * it is never silent: when a rule changes the mode, the reply that turn carries
    one line saying which rule did it and how to undo it, and a rule is only
    checked on a turn the quick path answers (so that line has somewhere to be);
  * the owner always wins: "undo that mode" while a rule's mode is on switches the
    rule off for the rest of that situation, and a mode the owner started
    themselves is never replaced by a rule;
  * it is a short, visible list: six rules at most, "what rules do I have" lists
    them, "remove the rule for evening mode" or "remove all my mode rules" ends them.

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
KEYS = ("style", "words", "brevity", "formality", "humor", "coach", "layout", "motion", "theme")
#: The keys an app keeps, not this PC: named in `mode_look`, never written here.
LOOK_KEYS = ("motion", "theme")
#: The keys the owner may change on any mode, built-in or their own.
OWN_LOOK = ("layout", "motion", "theme")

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
        "values": {"style": "bullets", "words": "simple", "brevity": "thorough", "coach": "on",
                   "layout": "studio", "motion": "calm"},
    },
    "travel": {
        "about": "short answers in everyday words on a simple screen",
        "values": {"style": "auto", "words": "simple", "brevity": "concise", "layout": "simple",
                   "motion": "calm"},
    },
    "evening": {
        "about": "relaxed and brief, with a lighter tone",
        "values": {"brevity": "concise", "formality": "casual", "humor": 1,
                   "layout": "cockpit", "motion": "calm", "theme": "reactor"},
    },
    "brief": {
        "about": "the shortest answers, bullets when there are several things",
        "values": {"style": "bullets", "brevity": "concise", "layout": "onebox",
                   "motion": "standard"},
    },
}

MAX_CUSTOM = 12
NAME_MAX = 24
LAYOUT_NAMES = {"simple": "Simple", "onebox": "One box", "cockpit": "Just Talk",
                "studio": "Custom Grid", "ambient": "Face Only"}
LIFETIME_NOTE_S = 0          # a mode has no timer: it stays until undone or replaced

_LABEL = {"style": "long answers", "words": "words", "brevity": "answer length",
          "formality": "tone", "humor": "humour", "layout": "desktop screen",
          "motion": "movement", "theme": "colours",
          "coach": "coaching on school work"}
_VALUE_WORDS = {
    "style": {"auto": "bullets when long", "bullets": "bullets", "prose": "no bullets"},
    "words": {"normal": "normal", "simple": "simple, everyday"},
    "brevity": {"concise": "short", "balanced": "medium", "thorough": "thorough"},
    "formality": {"casual": "casual", "warm_peer": "warm", "formal_butler": "formal",
                  "tactical": "plain and direct"},
    "humor": {0: "none", 1: "a little", 2: "dry", 3: "playful"},
    "coach": {"on": "coach, do not write it", "off": "off"},
    "motion": {"still": "still", "calm": "calm", "standard": "standard", "lively": "lively",
               "liquid": "liquid", "scifi": "sci-fi"},
    "theme": {"reactor": "dark", "daylight": "light", "contrast": "high contrast"},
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
            rules = [r for r in (raw.get("rules") or []) if _rule_ok(r)]
            dismissed = raw.get("dismissed") if isinstance(raw.get("dismissed"), dict) else {}
            looks = raw.get("looks") if isinstance(raw.get("looks"), dict) else {}
            return {"custom": custom, "active": active, "rules": rules, "dismissed": dismissed,
                    "looks": looks}
    except Exception:
        pass
    return {"custom": {}, "active": None, "rules": [], "dismissed": {}, "looks": {}}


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
        out["coach"] = A.current_coach()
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
        elif key == "coach":
            _style_mod().set_coach(value)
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
    if key == "coach":
        return value in ("on", "off")
    if key in LOOK_KEYS:
        return isinstance(value, str) and value in _VALUE_WORDS[key]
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
    n = re.sub(r"\s+mode$", "", n).strip()
    return "study" if n == "school" else n              # "school mode" is Study mode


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
    for n, changes in (data.get("looks") or {}).items():
        if n not in out or not isinstance(changes, dict):
            continue
        for k in OWN_LOOK:
            if k not in changes:
                continue
            if changes[k] == "":                    # "keep my own": the mode leaves it alone
                out[n]["values"].pop(k, None)
            elif _valid(k, changes[k]):
                out[n]["values"][k] = changes[k]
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
        if key == "layout" or key in LOOK_KEYS:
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

_PENDING = threading.local()


def _set_look(look: Optional[dict]) -> None:
    _PENDING.look = look


def take_look() -> Optional[dict]:
    """The `mode_look` the last apply or undo on this turn asks the app for."""
    look = getattr(_PENDING, "look", None)
    _PENDING.look = None
    return look


def _layout_handle(text: str) -> Optional[str]:
    try:
        import jarvis_ui_layout as UI
        return UI.handle(text)
    except Exception:                                 # noqa: BLE001 - said, not hidden
        return None


def apply(name: str, *, layout_handler: Optional[Callable[[str], Optional[str]]] = None,
          by_rule: str = "") -> str:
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
        if key not in values or key == "layout" or key in LOOK_KEYS:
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
    look = {k: values[k] for k in LOOK_KEYS if k in values}
    # Always named, even when empty: the app puts back what the last mode set.
    _set_look({"apply": look})
    layout_said = ""
    if "layout" in values:
        layout_said = layout_handler(f"switch to the {LAYOUT_NAMES[values['layout']]} layout") or ""
        layout_changed = layout_changed or layout_said.startswith("Done")
    with _LOCK:
        data = _load()
        data["active"] = {"name": name, "snapshot": snapshot, "layout_changed": layout_changed,
                          "at": _clock(), "by_rule": by_rule}
        _save(data)
    parts = [f"{name.title()} mode is on."]
    if changed:
        parts.append("Changed: " + ", ".join(
            f"{_LABEL[k]} to {_say_value(k, values[k])}" for k in changed) + ".")
    else:
        parts.append("Your wording settings were already that way.")
    if layout_said:
        parts.append(layout_said.replace(" Say \"undo that layout change\" to put it back.", ""))
    if look:
        parts.append("On this device: " + ", ".join(
            f"{_LABEL[k]} to {_say_value(k, look[k])}" for k in look)
            + " (still movement and high contrast, if you chose them, stay).")
    if failed:
        parts.append("I could not set: " + "; ".join(failed) + ". The rest is done.")
    parts.append("Say \"undo that mode\" to put everything back.")
    return " ".join(parts)


def undo(*, layout_handler: Optional[Callable[[str], Optional[str]]] = None,
         by_owner: bool = True) -> str:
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
        if key == "layout" or key in LOOK_KEYS or key not in snapshot:
            continue
        ok, why = _write_one(key, snapshot[key])
        (back if ok else failed).append(_LABEL[key] if ok else f"{_LABEL[key]} ({why})")
    _set_look({"undo": True})
    layout_said = ""
    if active.get("layout_changed"):
        layout_said = layout_handler("undo that layout change") or ""
    with _LOCK:
        data = _load()
        data["active"] = None
        if by_owner and active.get("by_rule"):
            # The owner turned off a mode a RULE turned on: that rule stays off for
            # the rest of this situation (the owner always wins).
            data.setdefault("dismissed", {})[str(active["by_rule"])] = _dismiss_until(
                data, str(active["by_rule"]))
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


def set_own_look(name: str, key: str, value: str) -> str:
    """The owner changes one mode's default look. `value` "" means "leave mine"."""
    slug = _slug(name)
    if slug not in all_modes():
        return f"I do not have a mode called {slug}. Say \"what modes do I have\"."
    if key not in OWN_LOOK or (value and not _valid(key, value)):
        return "A mode cannot hold that."
    with _LOCK:
        data = _load()
        data.setdefault("looks", {}).setdefault(slug, {})[key] = value
        _save(data)
    what = f"uses {_say_value(key, value)} for {_LABEL[key]}" if value \
        else f"leaves your {_LABEL[key]} as it is"
    return (f"{slug.title()} mode now {what}. It takes effect the next time you start it. "
            f"Say \"reset {slug} mode\" for the original.")


def reset_look(name: str) -> str:
    slug = _slug(name)
    with _LOCK:
        data = _load()
        if slug not in all_modes(data):
            return f"I do not have a mode called {slug}."
        had = data.get("looks", {}).pop(slug, None)
        _save(data)
    if had is None:
        return f"{slug.title()} mode already has its original look."
    return f"{slug.title()} mode has its original look again."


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


# --------------------------------------------------------------------------
#   Rules by situation
# --------------------------------------------------------------------------

MAX_RULES = 6
SURFACES = ("phone", "desktop")
_HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _rule_ok(rule) -> bool:
    """A stored rule is well-formed: a known kind, a plain mode name, valid times."""
    if not isinstance(rule, dict) or not isinstance(rule.get("id"), str):
        return False
    if not isinstance(rule.get("mode"), str) or not valid_name(rule["mode"]):
        return False
    if rule.get("kind") == "surface":
        return rule.get("surface") in SURFACES
    if rule.get("kind") == "time":
        return bool(_HHMM.match(str(rule.get("from") or "")) and _HHMM.match(str(rule.get("to") or ""))
                    and rule["from"] != rule["to"])
    return False


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def _clock_words(hhmm: str) -> str:
    h, m = (int(x) for x in hhmm.split(":"))
    suffix = "am" if h < 12 else "pm"
    h12 = h % 12 or 12
    return f"{h12}{suffix}" if m == 0 else f"{h12}:{m:02d}{suffix}"


def rule_words(rule: dict) -> str:
    when = (f"when you are on your {rule['surface']}" if rule["kind"] == "surface"
            else f"from {_clock_words(rule['from'])} to {_clock_words(rule['to'])}")
    return f"{when}, use {rule['mode'].title()} mode"


def rule_matches(rule: dict, now: float, surface: str) -> bool:
    if rule["kind"] == "surface":
        return surface == rule["surface"]
    lt = time.localtime(now)
    cur = lt.tm_hour * 60 + lt.tm_min
    a, b = _minutes(rule["from"]), _minutes(rule["to"])
    return a <= cur < b if a < b else (cur >= a or cur < b)      # a window may cross midnight


def _window_end(rule: dict, now: float) -> float:
    """When this situation ends, for a time rule; a few hours on for a device rule
    (the chat may simply move back to that device a minute later)."""
    if rule["kind"] != "time":
        return now + 4 * 3600
    lt = time.localtime(now)
    cur = lt.tm_hour * 60 + lt.tm_min
    end = _minutes(rule["to"])
    delta = (end - cur) % (24 * 60) or 24 * 60
    return now + delta * 60


def _dismiss_until(data: dict, rule_id: str) -> float:
    for r in data.get("rules") or []:
        if r["id"] == rule_id:
            return _window_end(r, _clock())
    return _clock() + 4 * 3600


def tick(now: Optional[float] = None, surface: str = "unknown", *,
         layout_handler: Optional[Callable[[str], Optional[str]]] = None) -> str:
    """Check the rules ONCE for this turn. Returns the one line to put in front of
    the reply when a rule changed the mode, or "" (the usual case, and always when
    there are no rules). Never raises. The owner's own mode is never replaced."""
    try:
        now = _clock() if now is None else now
        data = _load()
        rules = data.get("rules") or []
        if not rules:
            return ""
        active = data.get("active")
        if active and not active.get("by_rule"):
            return ""                       # a mode the owner chose stays until they say
        dismissed = {k: v for k, v in (data.get("dismissed") or {}).items()
                     if isinstance(v, (int, float)) and v > now}
        if dismissed != (data.get("dismissed") or {}):
            with _LOCK:
                d = _load()
                d["dismissed"] = dismissed
                _save(d)
        wanted = next((r for r in rules if rule_matches(r, now, surface)
                       and r["id"] not in dismissed and r["mode"] in all_modes(data)), None)
        if active and active.get("by_rule"):
            if wanted and wanted["mode"] == active.get("name") and wanted["id"] == active["by_rule"]:
                return ""
            undo(layout_handler=layout_handler, by_owner=False)
            if not wanted:
                return f"{str(active['name']).title()} mode turned itself off: that situation is over."
        if not wanted:
            return ""
        apply(wanted["mode"], layout_handler=layout_handler, by_rule=wanted["id"])
        return (f"{wanted['mode'].title()} mode is on because of your rule ({rule_words(wanted)}). "
                "Say \"undo that mode\" to turn it off for now.")
    except Exception:                       # noqa: BLE001 - a rule never breaks a reply
        return ""


def add_rule(rule: dict) -> str:
    if not _rule_ok({**rule, "id": "x"}):
        return "I could not make sense of that rule."
    name = _slug(rule["mode"])
    if name not in all_modes():
        return f"I do not have a mode called {name}. Say \"what modes do I have\"."
    with _LOCK:
        data = _load()
        rules = data["rules"]
        if len(rules) >= MAX_RULES:
            return f"You already have {MAX_RULES} rules. Remove one first."
        same = [r for r in rules if r["kind"] == rule["kind"] and all(
            r.get(k) == rule.get(k) for k in ("surface", "from", "to"))]
        for r in same:
            rules.remove(r)
        nid = f"r{int(_clock() * 1000) % 10_000_000}"
        rules.append({**rule, "mode": name, "id": nid})
        _save(data)
    return (f"Rule saved: {rule_words({**rule, 'mode': name})}. It only turns a mode on, and a mode "
            "only changes wording and the desktop screen. I tell you each time it does, and "
            "\"undo that mode\" switches it off for that situation. Say \"remove the rule for "
            f"{name} mode\" to end it.")


def remove_rules(name: str = "") -> str:
    slug = _slug(name)
    with _LOCK:
        data = _load()
        keep = [r for r in data["rules"] if slug and r["mode"] != slug]
        gone = len(data["rules"]) - len(keep)
        data["rules"] = keep
        if data.get("active") and data["active"].get("by_rule") and gone:
            data["active"]["by_rule"] = ""           # it stays on, but is now the owner's to undo
        _save(data)
    if not gone:
        return "You have no rule like that."
    return f"Removed {gone} rule{'s' if gone != 1 else ''}."


def rules_words() -> str:
    rules = _load().get("rules") or []
    if not rules:
        return ("You have no mode rules. Say, for example, \"when I am on my phone use brief "
                "mode\" or \"from 11pm to 7am use evening mode\".")
    return "Your mode rules:\n" + "\n".join(f"- {rule_words(r)}" for r in rules)


_TIME = r"(?P<{n}>\d{{1,2}}(?::\d{{2}})?\s*(?:am|pm)?)"


def parse_time(text: str) -> Optional[str]:
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", str(text or "").strip().lower())
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ap:
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if ap == "pm" else 0)
    elif not m.group(2) and h <= 12:
        return None                     # a bare "7" is not a time: it could be morning or evening
    if h > 23 or mi > 59:
        return None
    return f"{h:02d}:{mi:02d}"


_RULE_TIME = re.compile(
    _LEAD + r"(?:every day\s+|each day\s+|daily\s+|every night\s+)?(?:from|between)\s+" + _TIME.format(n="a")
    + r"\s+(?:to|until|till|and)\s+" + _TIME.format(n="b")
    + r"\s+(?:use|start|switch to|turn on|put me in)\s+(?:my\s+|the\s+)?(?P<name>[a-z][a-z0-9 ]{0,30}?)\s+mode$")
_RULE_SURFACE = re.compile(
    _LEAD + r"(?:when(?:ever)?\s+i(?:'m| am)\s+(?:on|using)|on|when i use)\s+my\s+(?P<s>phone|desktop|computer|pc)\s*,?\s+"
    r"(?:use|start|switch to|turn on|put me in)\s+(?:my\s+|the\s+)?(?P<name>[a-z][a-z0-9 ]{0,30}?)\s+mode$"
    r"|" + _LEAD + r"(?:use|start|switch to|turn on)\s+(?:my\s+|the\s+)?(?P<name2>[a-z][a-z0-9 ]{0,30}?)\s+mode\s+"
    r"(?:when(?:ever)?\s+i(?:'m| am)\s+(?:on|using)|on)\s+my\s+(?P<s2>phone|desktop|computer|pc)$")
_RULE_AFTER = re.compile(
    _LEAD + r"(?:after|from|before)\s+" + _TIME.format(n="a") + r"\s+(?:use|start|switch to|turn on)\s+"
    r"(?:my\s+|the\s+)?(?P<name>[a-z][a-z0-9 ]{0,30}?)\s+mode$")
_RULE_LIST = re.compile(r"^(?:what|which)\s+(?:mode\s+)?rules\s+(?:do i have|are there)$"
                        r"|^(?:list|show)\s+(?:my\s+)?mode\s+rules$")
_RULE_REMOVE = re.compile(
    _LEAD + r"(?:remove|delete|forget|end|stop)\s+(?:the\s+|my\s+)?rule\s+for\s+(?:the\s+)?"
    r"(?P<name>[a-z][a-z0-9 ]{0,30}?)\s+mode$"
    r"|" + _LEAD + r"(?:remove|delete|forget|end|stop)\s+(?:all\s+)?(?:of\s+)?my\s+mode\s+rules$")


def parse_rule(t: str) -> Optional[dict]:
    """A sentence about RULES, or None. `t` is already normalised."""
    if _RULE_LIST.match(t):
        return {"act": "rules", "name": ""}
    m = _RULE_REMOVE.match(t)
    if m:
        name = _slug(m.group("name") or "")
        return {"act": "unrule", "name": name}
    m = _RULE_TIME.match(t)
    if m:
        a, b = parse_time(m.group("a")), parse_time(m.group("b"))
        name = find_mode(m.group("name"))
        if a and b and a != b and name:
            return {"act": "rule", "name": name, "rule": {"kind": "time", "mode": name, "from": a, "to": b}}
        if name:
            return {"act": "rule_problem", "name": name}
        return None
    m = _RULE_SURFACE.match(t)
    if m:
        name = find_mode(m.group("name") or m.group("name2") or "")
        s = m.group("s") or m.group("s2")
        s = "phone" if s == "phone" else "desktop"
        if name:
            return {"act": "rule", "name": name, "rule": {"kind": "surface", "mode": name, "surface": s}}
        return None
    m = _RULE_AFTER.match(t)
    if m and find_mode(m.group("name")):
        return {"act": "rule_problem", "name": find_mode(m.group("name"))}
    return None



_WHICH = r"(?:my\s+|the\s+)?(?P<name>[a-z][a-z0-9 ]{0,30}?)\s+mode"
_IN = r"\s+(?:in|for|during)\s+" + _WHICH + "$"
_SET_MOTION = re.compile(
    _LEAD + r"(?:use|set|make it)\s+(?P<v>still|calm|standard|normal|lively|liquid|sci-?fi)\s+"
    r"(?:movement|motion|animations?)" + _IN)
_SET_THEME = re.compile(
    _LEAD + r"(?:use|set)\s+(?:the\s+|a\s+)?(?P<v>dark|light|high contrast)\s+(?:theme|colou?rs)" + _IN)
_SET_LAYOUT = re.compile(
    _LEAD + r"(?:use|set)\s+(?:the\s+)?(?P<v>simple|one box|just talk|custom grid|face only)\s+"
    r"(?:layout|screen)" + _IN)
_KEEP = re.compile(
    _LEAD + r"(?:keep my own|don't change (?:my\s+|the\s+)?|do not change (?:my\s+|the\s+)?|"
    r"leave (?:my\s+|the\s+)?)\s*(?P<v>movement|motion|animations?|theme|colou?rs|screen|layout)"
    r"(?:\s+alone|\s+as it is)?" + _IN)
_RESET = re.compile(_LEAD + r"(?:reset|restore)\s+" + _WHICH + r"(?:'s\s+look)?$")
_MOTION_VALUES = {"normal": "standard", "sci-fi": "scifi"}
_THEME_VALUES = {"dark": "reactor", "light": "daylight", "high contrast": "contrast"}


def parse_look(t: str) -> Optional[dict]:
    """A sentence that changes ONE mode's own look, or None."""
    m = _RESET.match(t)
    if m and find_mode(m.group("name")):
        return {"act": "reset", "name": find_mode(m.group("name"))}
    for rx, key in ((_SET_MOTION, "motion"), (_SET_THEME, "theme"), (_SET_LAYOUT, "layout"),
                    (_KEEP, "")):
        m = rx.match(t)
        if not m:
            continue
        name = find_mode(m.group("name"))
        if not name:
            return None
        v = m.group("v")
        if key == "motion":
            value = _MOTION_VALUES.get(v, v.replace("sci fi", "scifi"))
        elif key == "theme":
            value = _THEME_VALUES[v]
        elif key == "layout":
            value = {n.lower(): k for k, n in LAYOUT_NAMES.items()}[v]
        else:
            value = ""
            key = ("motion" if v.startswith(("mov", "mot", "anim"))
                   else "theme" if v.startswith(("theme", "colo")) else "layout")
        return {"act": "look", "name": name, "key": key, "value": value}
    return None


def parse(text: str) -> Optional[dict]:
    """The sentence as `{"act": ..., "name": ...}`, or None when it is not about a
    mode. Whole sentences only; a name that is not a known mode is not ours."""
    t = _norm(text)
    if not t or "mode" not in t and not re.search(r"back to normal|put (?:everything|it all) back", t) \
            and not _RULE_LIST.match(t):
        return None
    look = parse_look(t)
    if look is not None:
        return look
    rule = parse_rule(t)
    if rule is not None:
        return rule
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
    _set_look(None)
    if act == "look":
        return set_own_look(name, got["key"], got["value"])
    if act == "reset":
        return reset_look(name)
    if act == "rules":
        return rules_words()
    if act == "rule":
        return add_rule(got["rule"])
    if act == "rule_problem":
        return ("A rule needs both ends of the time, like \"from 11pm to 7am use "
                f"{name} mode\" (use am or pm, or 24-hour like 23:00), or a device, like "
                f"\"when I am on my phone use {name} mode\".")
    if act == "unrule":
        return remove_rules(name)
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
