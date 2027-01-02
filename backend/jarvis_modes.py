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

SINCE 2026-12-27 A MODE IS MORE THAN WORDING (the owner: modes are "a core part
of Atlas", the same in both apps, easy to make and change). It may also hold:

    colour     the colour both apps mark the mode with (look only)
    face       the face both apps draw (the same write as picking a face)
    preset     the model to load with it (the model switch's own card asks first)
    tools_off  groups of tools the AI model is NOT offered while the mode is on
    security   "moderate" or "maximum": raises the security level when stricter

THE GUARDRAIL, WHICH IS THE POINT. A mode can never make Atlas ask less or do
more. Wording, look and face change at once because they loosen nothing.
`tools_off` only takes tools away, and lays over the owner's switches without
rewriting them, so ending the mode gives back exactly what the owner had set and
nothing more. A model switch raises its own card. `security` only ever goes UP:
lowering it is the owner's own card, in What asks first. There is no way to
write a tool switch ON, an approval, memory, a key, a spending limit or a network
or account setting into a mode: `clean()` drops any other key, and the suite
fails if the list grows without a decision. Each setting is set through the SAME
function its own control calls, so each keeps its own checks.

THE TWO APPS share one mode. This PC keeps it (`modes.json`); both apps read
`GET /api/modes`, change it with `POST /api/modes`, and a `modes` event on the
stream tells the other one to read again.

THE SHAPE (nothing is guessed, nothing is applied by a question)
    "study mode" / "what would study mode change?"
         -> PREVIEW only: each setting, what it is now, what it would become.
            Nothing changes. It ends with the exact words that apply it.
    "start study mode" / "switch to study mode" / "apply study mode"
         -> applies it, remembers what each setting was a moment before, and
            says what changed and how to put it back.
    "undo that mode" / "turn off study mode" / "back to normal"
         -> puts every setting it changed back to what it was, and asks the
            desktop to undo the mode's own layout change (never one of yours).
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
  * what the owner set by hand stays (the owner, 2026-12-30): a rule changes the
    other things and says what it left (`note_hand`, `_set_by_hand`);
  * a rule never raises the security level: only a mode the owner starts by hand
    does (the owner, 2026-12-30);
  * the owner always wins: "undo that mode" while a rule's mode is on switches the
    rule off for the rest of that situation, and a mode the owner started
    themselves is never replaced by a rule;
  * it is a short, visible list: six rules at most, "what rules do I have" lists
    them, "remove the rule for evening mode" or "remove all my mode rules" ends them.

Standard library only. `jarvis_quick` calls `handle()`; the `modes` ready plug-in
calls `install()` for the two routes; state is one small file, `modes.json`,
beside the other settings. Never any network call, never a model.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import jarvis_safe_file as SF

try:                                                  # beside the framework, in use
    import jarvis_framework as fw
except Exception:                                     # pragma: no cover - tests, bare checkout
    fw = None

#: The settings a mode changes and puts back. `preset` is NOT in this list: a
#: model switch raises its own card and is never switched back by itself.
SETTING_KEYS = ("style", "words", "brevity", "formality", "humor", "face", "layout")

#: The ONLY keys a mode may hold, in the order they are said. Adding one is an
#: owner decision: it must never let Atlas ask less or do more.
KEYS = ("style", "words", "brevity", "formality", "humor", "layout",
        "colour", "face", "preset", "tools_off", "security")

#: The colours both apps can draw a mode in (each app keeps its own shades).
COLOURS = ("blue", "teal", "green", "amber", "orange", "rose", "purple", "grey")

#: Model presets a mode may ask for: the ones on this PC. Never "cloud".
PRESET_NAMES = {"general": "General", "general_uncensored": "General Uncensored",
                "coding": "Coding", "tasks_documents": "Tasks & Documents",
                "pictures": "Pictures & Screens", "medical": "Medical Expert"}

#: Groups of the AI model's tools a mode may hold back, in the order said.
TOOL_GROUPS = {
    "web": ("Web", ("web_search", "web_archive", "read_web", "read_web_page", "read_web_pages",
                    "browser_control", "approve_web_search_for_conversation")),
    "email": ("Email", ("email_check", "draft_email", "send_email", "tidy_inbox")),
    "messages": ("Messages", ("send_message", "send_text_message")),
    "calendar": ("Calendar", ("calendar_read", "calendar_write")),
    "home": ("Home devices", ("home_read", "home_control")),
    "files": ("Files and notes", ("file_read", "my_files", "vault_read", "vault_write",
                                  "vault_delete", "send_file_to_phone", "notes_search")),
    "computer": ("Control of the PC and phone", ("control_computer", "control_phone",
                                                 "shell_exec", "android_app", "run_data_script")),
    "github": ("GitHub", ("github_ci_status", "github_comment", "github_create_repo",
                          "github_edit_pr", "github_fix_and_push", "github_issue_edit",
                          "github_issue_labels", "github_issue_state", "github_list",
                          "github_merge_pr", "github_mode", "github_open_issue", "github_open_pr",
                          "github_plan", "github_pr_detail", "github_pr_read", "github_pr_review",
                          "github_pr_scan", "github_read_file", "github_rerun_workflow",
                          "github_search", "github_workflow")),
}

#: Security levels a mode may ask for, weakest first. "minimal" is never asked
#: for: it could only loosen.
SECURITY_ORDER = ("minimal", "moderate", "maximum")
SECURITY_CHOICES = ("moderate", "maximum")

#: Names chat must leave to the features that already own them ("focus mode" is
#: the focus session, "power mode" is the power settings, and so on).
RESERVED = frozenset({
    "focus", "power", "private", "temporary", "incognito", "dark", "light", "night", "safe",
    "developer", "debug", "demo", "creator", "coder", "big", "quiet", "silent", "sleep",
    "airplane", "do not disturb", "handoff", "default", "normal", "auto", "voice", "live",
    "game", "gaming", "sandbox", "lock", "app lock", "mode",
    # Safety switches: a mode by one of these names would look like the switch
    # is on when nothing about what may leave this PC had changed.
    "cloud", "cloud driven", "offline", "lockdown", "lock down", "trusted",
    "standby", "stand by", "github",
})

#: Built-in modes. Wording and look only (see the guardrail above).
BUILTIN = {
    "study": {
        "about": "slow, plain and thorough, with bullets for long answers",
        "values": {"colour": "blue", "style": "bullets", "words": "simple", "brevity": "thorough"},
    },
    "travel": {
        "about": "short answers in everyday words on a simple screen",
        "values": {"colour": "teal", "style": "auto", "words": "simple", "brevity": "concise", "layout": "simple"},
    },
    "evening": {
        "about": "relaxed and brief, with a lighter tone",
        "values": {"colour": "purple", "brevity": "concise", "formality": "casual", "humor": 1},
    },
    "brief": {
        "about": "the shortest answers, bullets when there are several things",
        "values": {"colour": "grey", "style": "bullets", "brevity": "concise"},
    },
    # The four below (the owner, 2026-12-23): their own chat screens are a later step.
    "coding": {
        "about": "direct and matter-of-fact, no jokes",
        "values": {"colour": "green", "words": "normal", "brevity": "balanced", "formality": "tactical", "humor": 0},
    },
    "writing": {
        "about": "fuller answers in paragraphs, no jokes",
        "values": {"colour": "amber", "style": "prose", "words": "normal", "brevity": "thorough", "humor": 0},
    },
    "research": {
        "about": "thorough answers with bullets, no jokes",
        "values": {"colour": "rose", "style": "bullets", "brevity": "thorough", "humor": 0},
    },
    "meeting": {
        "about": "short bullet points, straight to it",
        "values": {"colour": "orange", "style": "bullets", "brevity": "concise", "formality": "tactical", "humor": 0},
    },
}

#: How long a removed mode of the owner's can be brought back.
KEEP_REMOVED_S = 30 * 24 * 3600

MAX_CUSTOM = 12
NAME_MAX = 24
LAYOUT_NAMES = {"simple": "Simple", "onebox": "Calm", "dashboard": "Tidy dashboard",
                "cockpit": "Just Talk",
                "studio": "Custom Grid", "ambient": "Face Only"}
LIFETIME_NOTE_S = 0          # a mode has no timer: it stays until undone or replaced

_LABEL = {"style": "long answers", "words": "words", "brevity": "answer length",
          "formality": "tone", "humor": "humour", "layout": "desktop screen",
          "colour": "colour", "face": "face", "preset": "model", "tools_off": "tools held back",
          "security": "security"}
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
        raw = SF.read_json(state_path())
        if isinstance(raw, dict):
            custom = raw.get("custom") if isinstance(raw.get("custom"), dict) else {}
            active = raw.get("active") if isinstance(raw.get("active"), dict) else None
            rules = [r for r in (raw.get("rules") or []) if _rule_ok(r)]
            dismissed = raw.get("dismissed") if isinstance(raw.get("dismissed"), dict) else {}
            removed = {k: v for k, v in (raw.get("removed") or {}).items()
                       if isinstance(v, dict) and isinstance(v.get("at"), (int, float))
                       and v["at"] > _clock() - KEEP_REMOVED_S}
            hidden = [n for n in (raw.get("hidden") or []) if n in BUILTIN or n in custom]
            return {"custom": custom, "active": active, "rules": rules, "dismissed": dismissed,
                    "removed": removed, "hidden": hidden}
    except Exception:
        pass
    return {"custom": {}, "active": None, "rules": [], "dismissed": {}, "removed": {},
            "hidden": []}


def _save(data: dict) -> None:
    SF.write_json(state_path(), data, indent=1)
    _publish()


def _publish() -> None:
    """Tell both apps to read the modes again. No data in the event."""
    try:
        import jarvis_events
        jarvis_events.BUS.publish("modes", {"changed": True})
    except Exception:
        pass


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
    face = _current_face()
    if face is not _UNKNOWN:
        out["face"] = face
    return out


_UNKNOWN = object()


def _settings_mod():
    import jarvis_settings_registry as R
    return R


def _current_face():
    """The face both apps draw now: an id, None when none was picked (each app's
    own default), or `_UNKNOWN` when this PC cannot say."""
    try:
        view = _settings_mod()._hud_function("_appearance_view")
        if view is None:
            return _UNKNOWN
        doc = view()
        if not isinstance(doc, dict) or doc.get("error") or doc.get("available") is False:
            return _UNKNOWN
        return doc.get("face") or None
    except Exception:
        return _UNKNOWN


def face_choices() -> list:
    """[{"id", "name"}] of the faces on this PC, or [] when the list cannot be read."""
    try:
        return [{"id": str(r["id"]), "name": str(r.get("name") or r["id"])}
                for r in _settings_mod()._face_rows()]
    except Exception:
        return []


def _set_face(value) -> tuple:
    R = _settings_mod()
    if value is None:                       # back to "no face picked"
        save = R._hud_function("_appearance_save")
        if save is None:
            return False, "this PC cannot change the face"
        code, out = save({"face": None})
        return code < 400, "" if code < 400 else "the face would not change"
    outcome = R.set_face(str(value))
    return bool(outcome.ok), "" if outcome.ok else outcome.said


# --------------------------------------------------------------------------
#   What the owner set by hand (2026-12-30): a rule leaves those alone
# --------------------------------------------------------------------------

#: The settings whose own setters report here. The face has no setter of its
#: own here: a face that was picked at all is one somebody picked.
_HAND_KEYS = ("style", "words", "brevity", "formality", "humor")
HAND_FILE = "hand-settings.json"

#: Set while a mode itself is writing, so its writes are not taken for the owner's.
_WRITING = threading.local()


def _hand_path(key: str) -> Path:
    """Beside the setting's own file, so it follows that module's folder."""
    if key in ("style", "words"):
        return _style_mod().path().parent / HAND_FILE
    return _manner_mod().settings_path().parent / HAND_FILE


def _hand_keys(path: Path) -> set:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return {k for k in raw.get("keys", []) if k in _HAND_KEYS}
    except Exception:
        return set()


def note_hand(key: str) -> None:
    """A setting's own setter calls this: the owner (not a mode) chose it."""
    if key not in _HAND_KEYS or getattr(_WRITING, "on", False):
        return
    try:
        path = _hand_path(key)
        with _LOCK:
            _let_go(key)
            keys = _hand_keys(path)
            if key in keys:
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps({"keys": sorted(keys | {key})}), encoding="utf-8")
            os.replace(tmp, path)
    except Exception:                                 # noqa: BLE001 - never breaks a setter
        pass


def _let_go(key: str) -> None:
    """The owner chose the very value the mode that is on had set: it is theirs
    now, so ending the mode leaves it. (A different value is seen by `_by_hand`.)"""
    data = _load()
    active = data.get("active") or {}
    wrote = active.get("wrote") or {}
    if key in wrote and read_now().get(key) == wrote[key]:
        wrote.pop(key)
        (active.get("snapshot") or {}).pop(key, None)
        _save(data)


def _set_by_hand(key: str, now: dict) -> bool:
    """True when `key` is the owner's own choice: their setter reported it, or it
    is not the shipped default (which covers choices made before this existed)."""
    if key not in now:
        return False
    if key == "face":
        return now[key] is not None
    try:
        if key in _HAND_KEYS and key in _hand_keys(_hand_path(key)):
            return True
        if key in ("style", "words"):
            return now[key] != {"style": "auto", "words": "normal"}[key]
        M = _manner_mod()
        return now[key] != M._BY_ID[M._DEFAULT_PERSONALITY]["dials"].get(key, now[key])
    except Exception:                                 # noqa: BLE001 - unsure: leave it alone
        return True


def _write_one(key: str, value) -> tuple:
    """Set ONE setting through the function its own control calls. (ok, why)."""
    _WRITING.on = True
    try:
        if key == "style":
            _style_mod().set_style(value)
        elif key == "words":
            _style_mod().set_words(value)
        elif key in ("brevity", "formality", "humor"):
            ok, why = _manner_mod().set_dial(key, value)
            if not ok:
                return False, why
        elif key == "face":
            return _set_face(value)
        else:
            return False, "not a setting a mode may hold"
        return True, ""
    except Exception as exc:                          # noqa: BLE001 - said, not hidden
        return False, str(exc) or "that setting would not take it"
    finally:
        _WRITING.on = False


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
    if key == "colour":
        return value in COLOURS
    if key == "face":
        if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", value):
            return False
        ids = {f["id"] for f in face_choices()}
        return not ids or value in ids
    if key == "preset":
        return value in PRESET_NAMES
    if key == "tools_off":
        return isinstance(value, list) and bool(value) and all(v in TOOL_GROUPS for v in value)
    if key == "security":
        return value in SECURITY_CHOICES
    return False


def clean(values) -> dict:
    """Only the keys a mode may hold, each with a valid value. Anything else -
    a tool switch, an approval, a key, an unknown value - is DROPPED, not kept."""
    out = {}
    if isinstance(values, dict):
        for key in KEYS:
            if key not in values:
                continue
            value = values[key]
            if key == "tools_off" and isinstance(value, list):
                value = [g for g in TOOL_GROUPS if g in value]
            try:
                if _valid(key, value):
                    out[key] = value
            except Exception:               # noqa: BLE001 - an odd value is dropped
                continue
    return out


def _slug(name: str) -> str:
    n = re.sub(r"[^a-z0-9 ]+", " ", str(name or "").lower())
    n = re.sub(r"^(?:my|the|a)\s+", "", " ".join(n.split()))
    return re.sub(r"\s+mode$", "", n).strip()


def valid_name(name: str) -> bool:
    n = _slug(name)
    return bool(n) and len(n) <= NAME_MAX and n not in RESERVED and not re.search(r"\d{4,}", n)


def all_modes(data: Optional[dict] = None, with_hidden: bool = False) -> dict:
    """name -> {"about", "values", "builtin"}. The owner's own settings for a built-in
    name take its place until "reset <name> mode"; hidden built-ins are left out."""
    data = data or _load()
    hidden = set() if with_hidden else set(data.get("hidden") or ())
    out = {n: {"about": m["about"], "values": dict(m["values"]), "builtin": True}
           for n, m in BUILTIN.items() if n not in hidden}
    for n, vals in (data.get("custom") or {}).items():
        if n in hidden or (n not in BUILTIN and not valid_name(n)):
            continue
        v = clean(vals)
        if v:
            out[n] = {"about": "one of mine, with your changes" if n in BUILTIN else "your own",
                      "values": v, "builtin": n in BUILTIN}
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
    if key == "colour":
        return str(value)
    if key == "face":
        if value is None:
            return "each app's usual face"
        return next((f["name"] for f in face_choices() if f["id"] == value), str(value))
    if key == "preset":
        return f"the {PRESET_NAMES.get(value, value)} model"
    if key == "tools_off":
        return ", ".join(TOOL_GROUPS[g][0].lower() for g in value if g in TOOL_GROUPS)
    if key == "security":
        return str(value).title()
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
        elif key == "preset":
            lines.append(f"- {_LABEL[key]}: load {_say_value(key, want)} (a card asks first)")
        elif key == "tools_off":
            lines.append(f"- held back while it is on: {_say_value(key, want)}")
        elif key == "security":
            lines.append(f"- {_LABEL[key]}: {_say_value(key, want)} if that is stricter than now")
        elif key == "colour":
            lines.append(f"- {_LABEL[key]}: {_say_value(key, want)}")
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

#: Always says which device: without it the sentence goes to the phone too, and
#: takes back a Home change there that no mode made.
_LAYOUT_UNDO = "undo that layout change on my desktop"


def _by_hand(key: str, wrote: dict, now: dict) -> bool:
    """True when the owner changed `key` themselves since a mode set it."""
    return key in wrote and key in now and now[key] != wrote[key]

def _layout_handle(text: str, *, made: Optional[list] = None,
                   targets: Optional[list] = None) -> Optional[str]:
    """`made` collects the id of the command sent; `targets` turns "undo" into
    "undo only these commands" (a mode never takes back a change of the owner's)."""
    try:
        import jarvis_ui_layout as UI
        return UI.handle(text, made=made, targets=targets)
    except Exception:                                 # noqa: BLE001 - said, not hidden
        return None


def _load_preset(preset: str) -> str:
    """Ask for the mode's model through the ONE carded road, without waiting.
    Returns what to say. A model switch always asks first here."""
    try:
        import jarvis_presets as P
        if P.choice() == preset:
            return ""
    except Exception:
        return "I could not load its model on this PC."

    def run() -> None:
        try:
            P.apply_from_body({"preset": preset})
        except Exception:                       # noqa: BLE001 - the card path says its own why
            pass

    _spawn(run)
    return (f"To load {_say_value('preset', preset)}, approve the card. Its model stays loaded "
            "after the mode ends, until you pick another.")


def _spawn(run: Callable[[], None]) -> None:
    threading.Thread(target=run, name="jarvis-mode-preset", daemon=True).start()


def _would_raise(level: str) -> bool:
    try:
        import jarvis_security_level as SL
        return SECURITY_ORDER.index(level) > SECURITY_ORDER.index(SL.level())
    except Exception:                           # noqa: BLE001
        return False


def _kept_words(keys: list) -> str:
    names = [_LABEL[k] for k in keys]
    listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return f"I left your {listed} as you set {'it' if len(names) == 1 else 'them'}."


def _raise_security(level: str) -> str:
    """Raise the security level when the mode's is stricter. NEVER lowers it.
    "" when nothing changed, or when this PC has no security levels."""
    try:
        import jarvis_security_level as SL
    except ImportError:
        return ""
    try:
        now = SL.level()
        if SECURITY_ORDER.index(level) <= SECURITY_ORDER.index(now):
            return ""
        SL.raise_to(level)
        if SL.level() != level:
            return "I could not raise the security level."
        return (f"Security is now {level.title()}. It stays there after the mode: lowering it "
                "takes your yes in What asks first.")
    except Exception:                           # noqa: BLE001
        return "I could not raise the security level."


def tools_off() -> set:
    """The tool names the mode that is on holds back from the AI model. Read each
    turn by jarvis_agent.offered_tools. Empty when no mode is on or on any error
    reading it: that is the owner's own switches, nothing looser."""
    try:
        data = _load()
        active = data.get("active")
        if not active:
            return set()
        mode = all_modes(data, with_hidden=True).get(str(active.get("name")))
        out = set()
        for group in (mode or {}).get("values", {}).get("tools_off", []):
            out.update(TOOL_GROUPS[group][1])
        return out
    except Exception:                           # noqa: BLE001
        return set()


def apply(name: str, *, layout_handler: Optional[Callable[[str], Optional[str]]] = None,
          by_rule: str = "", notes: Optional[list] = None) -> str:
    """Turn a mode on. Remembers what each setting was, so `undo()` can put it back.

    `by_rule` means nobody asked just now: what the owner set by hand stays, and
    security is not raised. Both are said, and added to `notes`."""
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
        layout_ids = list(prior.get("layout_ids") or []) if prior else []
        # Turned on before the ids were kept: only "undo the last one" is left.
        old_layout = bool(prior and prior.get("layout_changed"))
        wrote = dict(prior.get("wrote") or {}) if prior else {}
    changed, failed, kept = [], [], []
    # What the last mode set and this one does not goes back first, unless the
    # owner has changed it by hand since: then it is theirs.
    for key in [k for k in snapshot if k not in values]:
        if not _by_hand(key, wrote, before):
            ok, why = _write_one(key, snapshot[key])
            if not ok:
                failed.append(f"{_LABEL[key]} ({why})")
                continue
        snapshot.pop(key)
        wrote.pop(key, None)
    for key in SETTING_KEYS:
        if key not in values or key == "layout":
            continue
        want = values[key]
        if key == "face" and "face" not in before:
            failed.append("face (this PC cannot read the current one)")
            continue
        if before.get(key) == want:
            continue
        mine = key in wrote and before.get(key) == wrote[key]   # the mode's, not the owner's
        if by_rule and not mine and _set_by_hand(key, before):
            kept.append(key)
            continue
        ok, why = _write_one(key, want)
        if ok:
            if _by_hand(key, wrote, before):
                snapshot[key] = before.get(key)     # undo returns to the hand change
            snapshot.setdefault(key, before.get(key))
            wrote[key] = want
            changed.append(key)
        else:
            failed.append(f"{_LABEL[key]} ({why})")
    layout_said = ""
    if "layout" in values:
        made = []
        layout_said = layout_handler(f"switch to the {LAYOUT_NAMES[values['layout']]} layout",
                                     made=made) or ""
        layout_ids += made
    elif layout_ids or old_layout:
        layout_said = layout_handler(_LAYOUT_UNDO, targets=layout_ids or None) or ""
        if layout_said.startswith("Done"):
            layout_ids, old_layout = [], False
    with _LOCK:
        data = _load()
        data["active"] = {"name": name, "snapshot": snapshot, "layout_ids": layout_ids,
                          "wrote": wrote, "at": _clock(), "by_rule": by_rule}
        if old_layout:
            data["active"]["layout_changed"] = True
        _save(data)
    # After the mode is saved: its tools are held back from this moment on.
    preset_said = ""
    if "preset" in values:
        preset_said = (f"Say \"start {name} mode\" to also load its model." if by_rule
                       else _load_preset(values["preset"]))
    security_said = ""
    if "security" in values and not by_rule:
        security_said = _raise_security(values["security"])
    elif "security" in values and _would_raise(values["security"]):
        security_said = ("I did not raise the security level: only a mode you start yourself "
                         "does that.")
    left = [p for p in (_kept_words(kept) if kept else "",
                        security_said if by_rule else "") if p]
    if notes is not None:
        notes.extend(left)
    parts = [f"{name.title()} mode is on."]
    if changed:
        parts.append("Changed: " + ", ".join(
            f"{_LABEL[k]} to {_say_value(k, values[k])}" for k in changed) + ".")
    elif not (kept or preset_said or security_said or values.get("tools_off")):
        parts.append("Your settings were already that way.")
    if values.get("tools_off"):
        parts.append(f"Held back while it is on: {_say_value('tools_off', values['tools_off'])}.")
    if kept:
        parts.append(_kept_words(kept))
    parts += [p for p in (preset_said, security_said) if p]
    if layout_said:
        parts.append(layout_said.replace(" Say \"undo that layout change\" to put it back.", ""))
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
    wrote = active.get("wrote") if isinstance(active.get("wrote"), dict) else {}
    now = read_now()
    back, failed, kept = [], [], []
    for key in SETTING_KEYS:
        if key == "layout" or key not in snapshot:
            continue
        if _by_hand(key, wrote, now):
            kept.append(_LABEL[key])
            continue
        ok, why = _write_one(key, snapshot[key])
        (back if ok else failed).append(_LABEL[key] if ok else f"{_LABEL[key]} ({why})")
    layout_said = ""
    ids = list(active.get("layout_ids") or [])
    if ids or active.get("layout_changed"):
        layout_said = layout_handler(_LAYOUT_UNDO, targets=ids or None) or ""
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
    if kept:
        parts.append("Left as you changed it: " + ", ".join(kept) + ".")
    if layout_said:
        parts.append(layout_said)
    if failed:
        parts.append("I could not put back: " + "; ".join(failed) + ".")
    held = (all_modes(data, with_hidden=True).get(name) or {}).get("values", {}).get("tools_off")
    if held:
        parts.append("The held-back tools are offered again as your settings have them.")
    return " ".join(parts)


def save_current(name: str) -> str:
    """Keep today's wording settings (never the layout, which the PC cannot read)."""
    slug = _slug(name)
    if not valid_name(name):
        return _BAD_NAME
    if slug in BUILTIN:
        return f"{slug.title()} mode is one of mine and stays as it is. Pick another name."
    now = {k: v for k, v in read_now().items() if v is not None}
    return _store(slug, clean(now),
                  f"Saved {slug.title()} mode with your settings as they are now (answer length, "
                  "tone, words, long-answer style and face). Say \"start " + slug + " mode\" any time.")


_BAD_NAME = ("Pick a plain name for it, one or two words, and not one that already means "
             "something else, like focus or power.")


def _store(slug: str, values: dict, said: str) -> str:
    """Write one of the owner's modes, within the limit. Returns `said`, or why not."""
    with _LOCK:
        data = _load()
        if slug not in BUILTIN and slug not in data["custom"] \
                and len([n for n in data["custom"] if n not in BUILTIN]) >= MAX_CUSTOM:
            return f"You already have {MAX_CUSTOM} modes of your own. Forget one first."
        data["custom"][slug] = values
        data["removed"].pop(slug, None)
        _save(data)
    return said


# --------------------------------------------------------------------------
#   Describing a mode in words (only the six wording and look settings)
# --------------------------------------------------------------------------

_PHRASES = (
    ("brevity", "concise", r"(?:very )?(?:short(?:er)?|brief(?:er)?|concise)(?: answers?| replies)?"),
    ("brevity", "balanced", r"medium(?:[- ]length)?(?: answers?| replies)?"),
    ("brevity", "thorough", r"(?:long(?:er)?|detailed|thorough|in[- ]depth)(?: answers?| replies)?"),
    ("style", "prose", r"(?:no bullet(?:s| points)?|prose|(?:in )?paragraphs)"),
    ("style", "bullets", r"bullet(?:s| points| lists?)?"),
    ("style", "auto", r"bullets when (?:it is |it's )?long"),
    ("words", "simple", r"(?:plain|simple|everyday|easy)(?: words| language| english)?"),
    ("words", "normal", r"normal words"),
    ("humor", 0, r"(?:no (?:jokes|humou?r)|(?:be )?serious)"),
    ("humor", 1, r"a (?:little|bit of) humou?r"),
    ("humor", 2, r"dry (?:humou?r|jokes)"),
    ("humor", 3, r"(?:playful|funny|(?:lots of )?jokes|humou?r)"),
    ("formality", "casual", r"(?:casual|relaxed|informal)(?: tone)?"),
    ("formality", "warm_peer", r"(?:warm|friendly)(?: tone)?"),
    ("formality", "formal_butler", r"(?:formal|polite|butler)(?: tone)?"),
    ("formality", "tactical", r"(?:(?:plain and )?direct|to the point|matter[- ]of[- ]fact)(?: tone)?"),
    ("layout", "simple", r"(?:a |the )?simple (?:screen|layout)"),
    ("layout", "onebox", r"(?:a |the )?(?:calm|one box)(?: screen| layout)?"),
    ("layout", "dashboard", r"(?:a |the )?tidy dashboard(?: screen| layout)?"),
    ("layout", "cockpit", r"(?:a |the )?just talk(?: screen| layout)?"),
    ("layout", "studio", r"(?:a |the )?custom grid(?: screen| layout)?"),
    ("layout", "ambient", r"(?:a |the )?face only(?: screen| layout)?"),
    ("colour", "blue", r"(?:a |the )?blue(?: colou?r)?"),
    ("colour", "teal", r"(?:a |the )?teal(?: colou?r)?"),
    ("colour", "green", r"(?:a |the )?green(?: colou?r)?"),
    ("colour", "amber", r"(?:a |the )?(?:amber|yellow)(?: colou?r)?"),
    ("colour", "orange", r"(?:a |the )?orange(?: colou?r)?"),
    ("colour", "rose", r"(?:a |the )?(?:rose|pink)(?: colou?r)?"),
    ("colour", "purple", r"(?:a |the )?purple(?: colou?r)?"),
    ("colour", "grey", r"(?:a |the )?gr[ae]y(?: colou?r)?"),
    ("preset", "general", r"(?:the )?general (?:model|preset)"),
    ("preset", "coding", r"(?:the )?coding (?:model|preset)"),
    ("preset", "tasks_documents", r"(?:the )?(?:tasks|documents) (?:model|preset)"),
    ("preset", "pictures", r"(?:the )?pictures (?:model|preset)"),
    ("preset", "medical", r"(?:the )?medical (?:model|preset)"),
    ("security", "maximum", r"(?:max(?:imum)?|the highest) security"),
    ("security", "moderate", r"moderate security"),
)

#: "no web", "no email and no GitHub": groups to hold back, added up.
_TOOL_WORDS = {"web": r"(?:web|internet)(?: search(?:es|ing)?)?", "email": r"e-?mails?",
               "messages": r"(?:messages|messaging|texts|texting)", "calendar": r"calendar",
               "home": r"(?:home|smart home)(?: devices| control)?",
               "files": r"(?:files|notes|files and notes)",
               "computer": r"(?:computer|pc|phone|computer and phone) control",
               "github": r"github"}


def describe(words: str) -> tuple:
    """(values, the parts that were not understood). Every part must match a whole
    phrase above, so a part about anything else is left out and said, never guessed."""
    values, left = {}, []
    parts = re.split(r"\s*(?:,|;|\band\b(?! direct)|\bplus\b|\balso\b)\s*", _norm(words))
    for part in parts:
        part = re.sub(r"^(?:with|use|using|to use|to have|have|that (?:has|uses)|give(?:s)?|answers? (?:that are|in))\s+",
                      "", part.strip())
        if not part:
            continue
        off = re.fullmatch(r"(?:no|without|hold back|turn off)\s+(.+?)(?: tools?)?", part)
        group = next((g for g, pat in _TOOL_WORDS.items()
                      if off and re.fullmatch(pat, off.group(1))), None)
        if group:
            values.setdefault("tools_off", []).append(group)
            continue
        for key, value, pattern in _PHRASES:
            if re.fullmatch(pattern, part):
                values[key] = value
                break
        else:
            left.append(part)
    return values, left


def _listed(values: dict) -> str:
    return "; ".join(f"{_LABEL[k]}: {_say_value(k, values[k])}" for k in KEYS if k in values)


def _left_words(left: list) -> str:
    if not left:
        return ""
    quoted = ", ".join(f"\"{p}\"" for p in left)
    return (f" I left out {quoted}: a mode changes how I talk and look and which tools I hold "
            "back, and never lets me do more.")


def create(name: str, words: str) -> str:
    """A new mode from a description. Saved, not started: nothing else changes."""
    slug = _slug(name)
    if not valid_name(name):
        return _BAD_NAME
    if slug in _load()["hidden"]:
        return (f"{slug.title()} mode is one of mine and is hidden. Say \"bring back {slug} "
                "mode\" first, or pick another name.")
    if slug in all_modes():
        return f"You already have {slug.title()} mode. Say \"change {slug} mode to ...\" to edit it."
    values, left = describe(words)
    values = clean(values)
    if not values:
        return ("Tell me how it should answer, for example \"make a mode called " + slug
                + " with short answers, bullets and no jokes\"." + _left_words(left))
    said = (f"Made {slug.title()} mode: {_listed(values)}.{_left_words(left)} Nothing changed "
            f"yet. Say \"start {slug} mode\" to try it, \"change {slug} mode to ...\" to adjust "
            f"it, or \"remove {slug} mode\".")
    return _store(slug, values, said)


def change(name: str, words: str) -> str:
    slug = _slug(name)
    modes = all_modes()
    if slug not in modes:
        return f"You have no mode called {slug}."
    values, left = describe(words)
    if not values:
        return ("I could not tell what to change. Try \"short answers\", \"bullets\" or "
                "\"no jokes\"." + _left_words(left))
    merged = {**modes[slug]["values"], **values}
    if "tools_off" in values:
        merged["tools_off"] = [g for g in TOOL_GROUPS
                               if g in values["tools_off"]
                               or g in modes[slug]["values"].get("tools_off", [])]
    back = f" Say \"reset {slug} mode\" for the original." if slug in BUILTIN else ""
    again = " Start it again to use the change." if (_load().get("active") or {}).get("name") == slug else ""
    return _store(slug, merged, f"Changed {slug.title()} mode: {_listed(merged)}."
                  + _left_words(left) + again + back)


def reset(name: str) -> str:
    slug = _slug(name)
    with _LOCK:
        data = _load()
        if slug not in BUILTIN:
            return f"{slug.title()} mode is your own, so there is no original to go back to."
        changed = data["custom"].pop(slug, None) is not None
        hidden = slug in data["hidden"]
        data["hidden"] = [n for n in data["hidden"] if n != slug]
        _save(data)
    if not changed and not hidden:
        return f"{slug.title()} mode is already as it came."
    return f"{slug.title()} mode is back to how it came."


def copy(name: str, new: str) -> str:
    slug, to = _slug(name), _slug(new)
    modes = all_modes()
    if slug not in modes:
        return f"You have no mode called {slug}."
    if not valid_name(new):
        return _BAD_NAME
    if to in modes or to in BUILTIN:
        return f"You already have {to.title()} mode. Pick another name."
    return _store(to, dict(modes[slug]["values"]),
                  f"Copied {slug.title()} mode as {to.title()} mode. Say \"change {to} mode to ...\".")


def rename(name: str, new: str) -> str:
    slug, to = _slug(name), _slug(new)
    if slug in BUILTIN:
        return f"{slug.title()} mode is one of mine. You can copy it: \"copy {slug} mode as ...\"."
    if not valid_name(new):
        return _BAD_NAME
    with _LOCK:
        data = _load()
        if slug not in data["custom"]:
            return f"You have no mode called {slug}."
        if to in data["custom"] or to in BUILTIN:
            return f"You already have {to.title()} mode. Pick another name."
        data["custom"][to] = data["custom"].pop(slug)
        data["hidden"] = [to if n == slug else n for n in data["hidden"]]
        if (data.get("active") or {}).get("name") == slug:
            data["active"]["name"] = to
        for rule in data["rules"]:
            if rule["mode"] == slug:
                rule["mode"] = to
        _save(data)
    return f"Renamed {slug.title()} mode to {to.title()} mode."


def forget(name: str) -> str:
    """Remove a mode. The owner's own stay recoverable for 30 days; a built-in is
    only hidden. A mode that is on is turned off first, putting settings back."""
    slug = _slug(name)
    data = _load()
    # A mode saved under a name that has since been reserved can still be removed.
    if slug not in all_modes(data) and slug not in data["custom"]:
        return f"You have no mode called {slug}."
    if (data.get("active") or {}).get("name") == slug:
        undo()
    with _LOCK:
        data = _load()
        data["rules"] = [r for r in data["rules"] if r["mode"] != slug]
        if slug not in BUILTIN:
            data["hidden"] = [n for n in data["hidden"] if n != slug]
        if slug in BUILTIN:
            data["hidden"] = sorted(set(data["hidden"]) | {slug})
            said = (f"Hid {slug.title()} mode. Say \"bring back {slug} mode\" any time.")
        else:
            data["removed"][slug] = {"values": data["custom"].pop(slug), "at": _clock()}
            said = (f"Removed {slug.title()} mode. Say \"bring back {slug} mode\" within 30 days "
                    "to get it back.")
        _save(data)
    return said


def restore(name: str) -> str:
    slug = _slug(name)
    with _LOCK:
        data = _load()
        if slug in data["hidden"]:
            data["hidden"].remove(slug)
            _save(data)
            return f"{slug.title()} mode is back."
        gone = data["removed"].get(slug)
    if not gone:
        return f"I have no removed mode called {slug}."
    return _store(slug, clean(gone.get("values")), f"{slug.title()} mode is back.")


def hide(name: str) -> str:
    """Take a mode off the lists without removing it. Turned off first if on."""
    slug = _slug(name)
    data = _load()
    if slug not in BUILTIN and slug not in data["custom"]:
        return f"You have no mode called {slug}."
    if (data.get("active") or {}).get("name") == slug:
        undo()
    with _LOCK:
        data = _load()
        data["hidden"] = sorted(set(data["hidden"]) | {slug})
        _save(data)
    return f"Hid {slug.title()} mode. Say \"bring back {slug} mode\" any time."


def save_mode(name: str, values, new_name: str = "") -> str:
    """The editor's Save: the mode is exactly `values` from now on. A new name
    creates the mode; `new_name` renames one of the owner's own."""
    slug = _slug(name)
    data = _load()
    exists = slug in BUILTIN or slug in data["custom"]
    if not exists and not valid_name(name):
        return _BAD_NAME
    cleaned = clean(values)
    if not cleaned:
        return "Pick at least one thing for the mode to change."
    target = _slug(new_name) if new_name else slug
    if target != slug:
        if not exists:
            return f"You have no mode called {slug}."
        said = rename(slug, new_name)
        if not said.startswith("Renamed"):
            return said
        slug = target
    if slug in BUILTIN and cleaned == clean(BUILTIN[slug]["values"]):
        with _LOCK:
            data = _load()
            data["custom"].pop(slug, None)
            _save(data)
        said = f"Saved {slug.title()} mode."
    else:
        said = _store(slug, cleaned, f"Saved {slug.title()} mode.")
        if not said.startswith("Saved"):
            return said
    active = _load().get("active") or {}
    if active.get("name") == slug:
        # Editing a mode is not starting it: a rule's mode stays the rule's.
        said += " " + apply(slug, by_rule=str(active.get("by_rule") or ""))
    return said


# --------------------------------------------------------------------------
#   What the two apps draw, and the two routes
# --------------------------------------------------------------------------

PATH = "/api/modes"


def _lines(values: dict) -> list:
    """A mode in plain words, one short line per thing it does."""
    out = []
    for key in KEYS:
        if key in values and key != "colour":
            said = _say_value(key, values[key])
            label = "held back" if key == "tools_off" else _LABEL[key]
            out.append(f"{label}: {said}")
    return out


def _security_available() -> bool:
    try:
        import jarvis_security_level  # noqa: F401
        return True
    except ImportError:
        return False


def view() -> dict:
    """GET /api/modes: every mode (hidden ones marked), the one that is on, the
    rules, and the choices an editor may offer. Words and names only."""
    data = _load()
    modes = all_modes(data, with_hidden=True)
    hidden = set(data.get("hidden") or ())
    active = data.get("active") if isinstance(data.get("active"), dict) else None
    rows = []
    for name, mode in modes.items():
        builtin = mode["builtin"]
        rows.append({"name": name, "title": name.title(), "about": mode["about"],
                     "builtin": builtin, "changed": builtin and name in data["custom"],
                     "hidden": name in hidden, "values": mode["values"],
                     "colour": mode["values"].get("colour", "grey"),
                     "lines": _lines(mode["values"])})
    on = None
    if active:
        name = str(active.get("name"))
        values = (modes.get(name) or {}).get("values", {})
        on = {"name": name, "title": name.title(), "colour": values.get("colour", "grey"),
              "at": active.get("at"),
              "layout": values.get("layout", ""), "by_rule": bool(active.get("by_rule"))}
    choices = {
        "style": [{"id": k, "name": v} for k, v in _VALUE_WORDS["style"].items()],
        "words": [{"id": k, "name": v} for k, v in _VALUE_WORDS["words"].items()],
        "brevity": [{"id": k, "name": v} for k, v in _VALUE_WORDS["brevity"].items()],
        "formality": [{"id": k, "name": v} for k, v in _VALUE_WORDS["formality"].items()],
        "humor": [{"id": k, "name": v} for k, v in _VALUE_WORDS["humor"].items()],
        "layout": [{"id": k, "name": v} for k, v in LAYOUT_NAMES.items()],
        "colour": [{"id": c, "name": c.title()} for c in COLOURS],
        "face": face_choices(),
        "preset": [{"id": k, "name": v} for k, v in PRESET_NAMES.items()],
        "tools_off": [{"id": k, "name": v[0]} for k, v in TOOL_GROUPS.items()],
        "security": ([{"id": s, "name": s.title()} for s in SECURITY_CHOICES]
                     if _security_available() else []),
    }
    removed = [{"name": n, "title": n.title()} for n in data.get("removed") or {}]
    rules = [{"mode": r["mode"], "words": rule_words(r)} for r in data.get("rules") or []]
    return {"ok": True, "modes": rows, "active": on, "removed": removed, "rules": rules,
            "choices": choices, "labels": dict(_LABEL)}


def handle_post(body) -> tuple:
    """POST /api/modes {"action", "name", ...}: (status, payload). The app's own
    click is the owner's yes; a model switch still raises its own card."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "expected a JSON object"}
    bad = SF.problem(state_path())
    if bad:                                 # before a mode changes any setting
        return 503, {"ok": False, "error": bad}
    action = str(body.get("action") or "")
    name = str(body.get("name") or "")[:40]
    if action == "start":
        said = apply(_slug(name)) if _slug(name) in all_modes() else ""
        ok = said.startswith(_slug(name).title() + " mode is on")
    elif action == "off":
        said = undo()
        ok = True
    elif action == "save":
        said = save_mode(name, body.get("values"), str(body.get("new_name") or "")[:40])
        ok = said.startswith("Saved")
    elif action in ("hide", "show", "remove", "reset", "copy", "unrule"):
        if action == "hide":
            said, ok = hide(name), None
        elif action == "show":
            said, ok = restore(name), None
        elif action == "remove":
            said, ok = forget(name), None
        elif action == "reset":
            said, ok = reset(name), None
        elif action == "copy":
            said, ok = copy(name, str(body.get("new_name") or "")[:40]), None
        else:
            said, ok = remove_rules(name) if _slug(name) else "Which rule?", None
        ok = said.startswith(("Hid ", "Removed ", "Copied ")) or " is back" in said \
            or "already as it came" in said
    else:
        return 400, {"ok": False, "error": "unknown action"}
    if not said:
        return 404, {"ok": False, "error": f"there is no mode called {_slug(name)}"}
    return 200, {"ok": ok, "said": said, **{k: v for k, v in view().items() if k != "ok"}}


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap the server's GET/POST so /api/modes is answered here. Origin and
    token are checked first, exactly like every other route."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_modes", False):
        return "  modes      one mode for both apps (already on)"

    def _allowed(self) -> bool:
        try:
            return bool(origin_ok(self)) and bool(token_ok(self))
        except Exception:
            return False

    def do_GET(self):
        route = str(getattr(self, "path", "")).split("?")[0]
        if route != PATH:
            return get0(self)
        if not _allowed(self):
            return _send(self, 403, {"ok": False, "error": "not allowed"})
        try:
            return _send(self, 200, view())
        except Exception as exc:                  # noqa: BLE001 - said, not hidden
            return _send(self, 503, {"ok": False, "error": type(exc).__name__})

    def do_POST(self):
        route = str(getattr(self, "path", "")).split("?")[0]
        if route != PATH:
            return post0(self)
        if not _allowed(self):
            return _send(self, 403, {"ok": False, "error": "not allowed"})
        try:
            body = read_body(self)
            if isinstance(body, bytes):
                body = json.loads(body.decode("utf-8") or "{}")
        except Exception:
            return _send(self, 400, {"ok": False, "error": "expected a JSON object"})
        try:
            return _send(self, *handle_post(body))
        except SF.DamagedFile as exc:
            return _send(self, 503, {"ok": False, "error": str(exc)})
        except Exception as exc:                  # noqa: BLE001 - said, not hidden
            return _send(self, 503, {"ok": False, "error": type(exc).__name__})

    do_GET._jarvis_modes = True                   # type: ignore[attr-defined]
    do_POST._jarvis_modes = True                  # type: ignore[attr-defined]
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "  modes      one mode for both apps"


def _send(self, code: int, payload: dict):
    raw = json.dumps(payload).encode("utf-8")
    try:
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    except Exception:
        pass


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
    _LEAD + r"(?:forget|delete|remove|hide)\s+(?:my\s+|the\s+)?" + _NAME + r"\s+mode$")
_N = r"(?P<{n}>[a-z][a-z0-9 ]{{0,30}}?)"
_CREATE = re.compile(
    _LEAD + r"(?:make|create|build|add|set up)\s+(?:me\s+)?(?:a\s+|an\s+)?(?:new\s+)?"
    r"(?:mode\s+(?:called|named)\s+(?P<name>[a-z][a-z0-9 ]{0,30}?)"
    r"|(?P<name2>[a-z][a-z0-9]{0,23})\s+mode)"
    r"(?:\s*(?::|,|\bwith\b|\bthat (?:has|uses|gives)\b|\bfor\b)\s*(?P<desc>.+))?$")
_ADD_TO = re.compile(
    _LEAD + r"add\s+(?P<desc>.+?)\s+to\s+(?:my\s+|the\s+)?" + _N.format(n="name") + r"\s+mode$")
_CHANGE = re.compile(
    _LEAD + r"(?:change|edit|update)\s+(?:my\s+|the\s+)?" + _N.format(n="name")
    + r"\s+mode\s+to\s+(?P<desc>.+)$")
_RENAME = re.compile(
    _LEAD + r"rename\s+(?:my\s+|the\s+)?" + _N.format(n="name") + r"\s+mode\s+to\s+"
    + _N.format(n="to") + r"(?:\s+mode)?$")
_COPY = re.compile(
    _LEAD + r"(?:copy|duplicate)\s+(?:my\s+|the\s+)?" + _N.format(n="name")
    + r"\s+mode\s+(?:as|to|called)\s+" + _N.format(n="to") + r"(?:\s+mode)?$")
_RESET = re.compile(_LEAD + r"reset\s+(?:my\s+|the\s+)?" + _N.format(n="name") + r"\s+mode$")
_RESTORE = re.compile(
    _LEAD + r"(?:bring back|restore|unhide)\s+(?:my\s+|the\s+)?" + _N.format(n="name") + r"\s+mode$")


def _known(name: str) -> str:
    """The name, when it is a mode that exists, is hidden or was removed. Else ""."""
    slug = _slug(name)
    data = _load()
    return slug if slug in BUILTIN or slug in data["custom"] or slug in data["removed"] else ""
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
        notes: list = []
        apply(wanted["mode"], layout_handler=layout_handler, by_rule=wanted["id"], notes=notes)
        return (f"{wanted['mode'].title()} mode is on because of your rule ({rule_words(wanted)}). "
                + "".join(n + " " for n in notes) +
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
    return (f"Rule saved: {rule_words({**rule, 'mode': name})}. It only turns a mode on. It leaves your "
            "answer length, tone, words, long-answer style, humour and face where you set them, "
            "and never raises security or loads a model. I tell you each time it does, and "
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



def parse(text: str) -> Optional[dict]:
    """The sentence as `{"act": ..., "name": ...}`, or None when it is not about a
    mode. Whole sentences only; a name that is not a known mode is not ours."""
    t = _norm(text)
    if not t or "mode" not in t and not re.search(r"back to normal|put (?:everything|it all) back", t) \
            and not _RULE_LIST.match(t):
        return None
    rule = parse_rule(t)
    if rule is not None:
        return rule
    if _LIST.match(t):
        return {"act": "list", "name": ""}
    m = _OFF.match(t)
    if m:
        # "turn off dark mode" and "stop focus mode" belong to other features: a
        # NAMED mode must be one of ours, an unnamed "that mode" always is.
        named = _slug(m.group("off") or "")
        if named in ("that", "this", "current", "last"):
            named = ""
        if named and named not in all_modes():
            return None
        if "mode" not in t and not _load().get("active"):
            return None             # a bare "back to normal" is ours only while a mode is on
        return {"act": "off", "name": named}
    m = _SAVE.match(t)
    if m and "mode" in t:
        name = _slug(m.group("name"))
        return {"act": "save", "name": name} if name else None
    for act, pattern in (("rename", _RENAME), ("copy", _COPY), ("change", _CHANGE),
                         ("change", _ADD_TO), ("reset", _RESET), ("restore", _RESTORE),
                         ("forget", _FORGET)):
        m = pattern.match(t)
        if m and _known(m.group("name")):
            got = {"act": act, "name": _slug(m.group("name"))}
            if "to" in pattern.groupindex:
                got["to"] = _slug(m.group("to"))
            if "desc" in pattern.groupindex:
                got["desc"] = m.group("desc")
            return got
    m = _CREATE.match(t)
    if m:
        name = _slug(m.group("name") or m.group("name2") or "")
        # "make a dark mode" belongs to another feature; only a free name is ours.
        if valid_name(name):
            return {"act": "create", "name": name, "desc": m.group("desc") or ""}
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
        on = str((_load().get("active") or {}).get("name") or "")
        if name and on and name != on:
            return (f"{name.title()} mode is not on; {on.title()} mode is. Say \"stop {on} mode\" "
                    "to turn that one off.")
        return undo()
    if act == "create":
        return create(name, got["desc"])
    if act == "change":
        return change(name, got["desc"])
    if act == "rename":
        return rename(name, got["to"])
    if act == "copy":
        return copy(name, got["to"])
    if act == "reset":
        return reset(name)
    if act == "restore":
        return restore(name)
    if act == "save":
        return save_current(name)
    if act == "forget":
        return hide(name) if re.search(r"\bhide\b", _norm(text)) else forget(name)
    return None
