"""jarvis_ui_layout.py - ask Atlas, in chat, to rearrange the screens.

THE OWNER'S ASK (2026-12-06): "I want to be able to talk to atlas through chat
to reorganize the UI on the desktop and Android app actively", then "the
ultimate UI flexibility and convenience". Their clicked choices, recorded in
`decisions.d/2026-12-06-screens-by-chat-queue.md`:

  * Live changes with a one-tap Undo, no approval card.
  * The four protected cards (approvals, the emergency stop, the voice
    controls and the Atlas bar launcher) may be moved and resized by chat but
    are NEVER hidden by chat.

WHAT THIS MODULE IS, AND IS NOT. It is a small QUEUE of layout commands. It
never writes a layout: the layout lives in each app's own store
(`hud_layout.rs` on the desktop, `HudLayout.kt` on the phone), and each app
applies a command through its OWN `normalizeLayout`, so the protected-card rule
is enforced on the device and never trusted from here. The backend only

  1. understands the sentence (`parse`) and checks it against the card
     catalogue (`CARDS`, kept equal to `jarvis-desktop/src/hud-layout.js` by
     `test_ui_layout.py`),
  2. writes ONE pending command with an id and a short life (`submit`),
  3. rings a doorbell on the event stream (`publish("ui", {"changed": True})`
     - the same shape `jarvis_sky` uses: no data in it, the app reads again),
  4. lets each app fetch what is waiting for it and report back whether it
     applied the command or refused it, with a reason (`pending_for`,
     `answer`), and
  5. says the result in plain words (`handle`), waiting a few seconds for the
     app so the chat never claims a change that did not happen.

A command is data, never an action: nothing here moves a file, opens a socket
to anything but the apps' own routes, or calls a model. The stale-event-stream
rule is the apps' (they apply nothing while their link is stale).

Standard library only, and no patch: `plugins/ready/ui-layout` calls
`install()`, and `jarvis_quick` calls `handle()`.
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

# --------------------------------------------------------------------------
#   The catalogue: what a card is called, in the owner's words
# --------------------------------------------------------------------------

#: card id -> (label, other ways to say it). Labels are the ones
#: `hud-layout.js` draws (`CARD_REGISTRY[].label`); `test_ui_layout.py` fails
#: when the two files disagree, so a renamed card cannot leave chat pointing at
#: nothing.
CARDS = {
    "emergency_stop": ("Stop everything", ("stop everything", "emergency stop", "stop button")),
    "nav": ("Navigation", ("navigation", "nav", "menu")),
    "lanes": ("Focus presets", ("focus presets", "presets", "focus")),
    "systems": ("Systems", ("systems",)),
    "bar_launcher": ("Open the Atlas bar", ("open the atlas bar", "atlas bar", "bar launcher",
                                            "launcher")),
    "approvals": ("Waiting for you", ("waiting for you", "approvals", "approval cards")),
    "voice_controls": ("Voice controls", ("voice controls", "voice buttons", "microphone")),
    "conversation": ("Conversation", ("conversation", "chat", "chat window")),
    "composer": ("Ask Jarvis", ("ask atlas", "ask jarvis", "message box", "composer",
                                "where i type")),
    "galaxy": ("Galaxy", ("galaxy",)),
    "reminders": ("Reminders", ("reminders",)),
    "memory": ("Memory", ("memory",)),
    "calendar": ("Calendar", ("calendar",)),
    "waiting": ("Cards waiting", ("cards waiting",)),
    "telemetry": ("Last Answer Speed", ("last answer speed", "answer speed", "speed", "telemetry")),
    "tools": ("Abilities used", ("abilities used", "abilities", "tools used")),
    "brain_stats": ("Second brain & vault", ("second brain and vault", "second brain",
                                             "second brain & vault", "vault")),
    "budget": ("Daily Cloud Limit", ("daily cloud limit", "cloud limit", "budget")),
    "voice_stats": ("Voice", ("voice stats", "voice numbers")),
}

#: The four cards chat may never hide (ruling 25; `PROTECTED_IDS` in the JS).
PROTECTED = ("approvals", "emergency_stop", "voice_controls", "bar_launcher")

#: region id -> the ways the owner says it, written without a leading "the".
#: Matched whole (never as a part of a longer phrase), so "top of the middle"
#: and "top" cannot be mistaken for each other.
REGIONS = {
    "header": ("top bar", "header", "top", "top of the screen", "top of the window"),
    "left_rail": ("left", "left side", "left column", "left rail", "left sidebar",
                  "left of the screen"),
    "stage_top": ("top of the middle", "above the chat", "top of the chat"),
    "stage_main": ("middle", "center", "centre", "main area", "middle of the screen",
                   "center of the screen"),
    "right_rail": ("right", "right side", "right column", "right rail", "right sidebar",
                   "right of the screen"),
}

#: Spoken words for a region, for the sentences chat says back.
REGION_WORDS = {
    "header": "the top bar",
    "left_rail": "the left side",
    "stage_top": "the top of the middle",
    "stage_main": "the middle",
    "right_rail": "the right side",
}

#: THE PHONE'S OWN CARDS (the owner's choice, 2026-12-06: "use the phone's own
#: groups"). The phone's Home has no left or right and no sizes: it has four
#: groups of cards (`HudLayout.kt`: top strip, hero, body, composer), so chat
#: speaks THOSE words for it. id -> (title, other ways to say it); the ids and
#: titles are kept equal to `HudLayout.CARDS` by `test_ui_layout.py`.
PHONE_CARDS = {
    "approvals": ("Waiting for your yes", ("approvals", "approval cards", "waiting for you")),
    "live": ("Live and Stop", ("live", "stop button")),
    "emergency_stop": ("Emergency stop", ("stop everything", "emergency stop button")),
    "entry.voice-check": ("Voice check", ()),
    "brain.now.right-now": ("Right now", ()),
    "brain.now.budget": ("Attention budget", ("budget",)),
    "brain.now.trace": ("What Jarvis is doing", ("what atlas is doing",)),
    "brain.work.today": ("Today", ()),
    "brain.work.coming-up": ("Coming up", ()),
    "brain.work.jobs": ("Background jobs", ("jobs",)),
    "brain.work.undo": ("Undo shelf", ("undo",)),
    "brain.work.focus": ("Focus session", ()),
    "brain.work.quiz": ("Quiz me on a text", ("quiz",)),
    "brain.work.decks": ("My study decks", ("study decks", "decks")),
    "brain.work.briefing": ("Morning briefing", ("briefing",)),
    "brain.work.retirement": ("Retirement what-if", ("retirement",)),
    "brain.memory.learning": ("Learning", ()),
    "brain.memory.topics": ("Topics", ()),
    "brain.memory.profile": ("Always keep in mind", ()),
    "brain.memory.wiki": ("Wiki", ()),
    "brain.model.models": ("Models", ()),
    "brain.model.compute": ("Compute", ()),
    "brain.model.skills": ("Skills", ()),
    "brain.trust.ledger": ("Audit chain", ()),
    "brain.watch.watchlist": ("GitHub watchlist", ("watchlist",)),
    "brain.projects.progress": ("Progress", ()),
    "settings.spending": ("Spending", ()),
    "settings.hardware": ("Hardware and models", ("hardware",)),
    "settings.voice": ("Voice", ("voice settings",)),
    "settings.security": ("Security", ()),
}

#: The phone's three safety cards (`safety = true` in `HudLayout.CARDS`): moved
#: freely, never hidden, and the phone puts a missing one back itself.
PHONE_PROTECTED = ("approvals", "live", "emergency_stop")

#: group id -> the owner's words for it. Matched whole, like `REGIONS`.
PHONE_REGIONS = {
    "hero": ("top", "top of the screen", "the top group", "hero", "first"),
    "body": ("middle", "middle of the screen", "body", "main part"),
    "composer": ("bottom", "bottom of the screen", "next to the chat box", "composer"),
    "top_strip": ("more menu", "the more menu", "more", "top strip"),
}

PHONE_REGION_WORDS = {
    "hero": "the top",
    "body": "the middle",
    "composer": "the bottom",
    "top_strip": "the More menu",
}

DEVICES = ("desktop", "phone")

#: Which devices have an applier TODAY. Both do since the phone's half landed
#: (screens-by-chat step 3); a device with no applier is told so in chat rather
#: than given a command no one will read.
APPLIERS = {"desktop": True, "phone": True}

#: A pending command is dropped after this long, so a PC that was closed for a
#: day does not rearrange itself when it wakes.
LIFETIME_S = 900
#: The most commands kept (answered ones included), oldest dropped first.
MAX_KEPT = 40
#: How long chat waits for the app to say what it did.
WAIT_S = 4.0

#: THE DESKTOP'S WHOLE LAYOUTS (`LAYOUT_CHOICES` in `hud-presets.js`; the ids are
#: the contract in `contract/hud-presets.json`, kept equal by `test_ui_layout.py`).
#: "Switch to the Simple layout" changes the whole screen at once through the
#: Edit HUD's own `usePreset`, so chat never writes a layout here either.
#: id -> (name the owner sees, other ways to say it). The phone has no layouts.
LAYOUTS = {
    "simple": ("Simple", ("simple", "simple layout")),
    "onebox": ("One box", ("one box", "onebox", "one box layout")),
    "cockpit": ("Just Talk", ("just talk", "cockpit", "everyday", "the everyday")),
    "studio": ("Custom Grid", ("custom grid", "studio", "grid")),
    "ambient": ("Face Only", ("face only", "ambient", "just the face")),
}

#: Panels the desktop draws in a fixed place that the layout editor cannot move
#: or hide (`FIXED_RAIL_PANELS` in `hud-layout.js`, and the main screen's own
#: Today / Coming up / Right now / Settings cards). Found in the 0.2.682 field
#: test (D2): "hide the Today card" was answered "your desktop has no card
#: called Today" although the desktop shows one. It has one; chat just cannot
#: move it, and the sentence now says THAT, and what does work.
DESKTOP_FIXED = {
    "today": "Today", "today and reminders": "Today & Reminders",
    "today & reminders": "Today & Reminders", "coming up": "Coming up",
    "right now": "Right now", "settings": "Settings",
}

VERBS = ("move", "size", "hide", "show", "undo", "redo", "layout", "save")

#: THE OWNER'S OWN SAVED LAYOUTS BY NAME (2026-12-12, the owner's "saved
#: morning/focus/evening layouts"). "Save this layout as Morning" keeps the
#: desktop's current arrangement under that name in Edit HUD's own Layouts list
#: (`hud-edit.js` `saveLayoutAs`), and "use my morning layout" switches back to
#: it. The backend never sees the layouts themselves: it passes the NAME, and
#: the desktop finds it in its own list or says it has none by that name. These
#: three names are understood even without "my"; any other name needs "my", so
#: "switch to the dark layout" is still not ours to guess.
SAVED_HINTS = ("morning", "focus", "evening")
#: The longest name a saved layout may have, in chat (Edit HUD keeps more).
SAVED_NAME_MAX = 30
_SAVED_NAME = re.compile(r"^[a-z0-9][a-z0-9 ']{0,29}$")
SIZES = ("wider", "narrower", "taller", "shorter", "bigger", "smaller", "full", "half")


# --------------------------------------------------------------------------
#   Replaceable seams: the clock, the doorbell, the settings folder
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
    return _config_dir() / "ui-commands.json"


def _default_publish(kind: str, data: dict) -> None:
    try:
        import jarvis_events
        jarvis_events.BUS.publish(kind, data)
    except Exception:
        pass


#: A doorbell for both apps: `{"changed": true}` and nothing else. An app that
#: is open reads `GET /api/ui/commands` again on it. Replaceable for tests.
publish: Callable[[str, dict], None] = _default_publish

_clock: Callable[[], float] = time.time
_sleep: Callable[[float], None] = time.sleep
_LOCK = threading.RLock()


# --------------------------------------------------------------------------
#   The sentence
# --------------------------------------------------------------------------

def _norm(text: str) -> str:
    t = " ".join(str(text or "").lower().replace("’", "'").split())
    return t.strip(" .!?")


def _alias_table(cards=None) -> list:
    """`(alias, card id)`, longest alias first, so "second brain" never loses to
    "brain" and "voice controls" never loses to "voice"."""
    rows = []
    for cid, (label, aliases) in (CARDS if cards is None else cards).items():
        for a in {label.lower(), *aliases}:
            rows.append((a, cid))
    rows.sort(key=lambda r: -len(r[0]))
    return rows


def _clean_phrase(phrase: str) -> str:
    p = _norm(phrase)
    p = re.sub(r"^(?:the|my|your)\s+", "", p)
    return re.sub(r"\s+(?:card|panel|box|section|widget)$", "", p)


def find_card(phrase: str) -> tuple:
    """`(card id, "")`, `(None, "ambiguous")` for a bare "voice", or `(None, "")`."""
    p = _clean_phrase(phrase)
    if p == "voice":
        return None, "ambiguous"
    for alias, cid in _alias_table():
        if p == alias or p == re.sub(r"^the\s+", "", alias):
            return cid, ""
    return None, ""


def find_phone_card(phrase: str) -> Optional[str]:
    """The phone's card id for the owner's words, or None. A bare "voice" is
    left to `find_card`'s question; it never picks a phone card by itself."""
    p = _clean_phrase(phrase)
    if p == "voice":
        return None
    for alias, cid in _alias_table(PHONE_CARDS):
        if p == alias or p == re.sub(r"^the\s+", "", alias):
            return cid
    return None


def find_phone_region(phrase: str) -> Optional[str]:
    p = re.sub(r"^(?:the|my)\s+", "", _norm(phrase))
    for rid, names in PHONE_REGIONS.items():
        if p in names:
            return rid
    return None


def find_layout(phrase: str) -> Optional[str]:
    """The layout id for the owner's words ("just talk", "the simple one"), or None."""
    p = _norm(phrase)
    p = re.sub(r"^(?:the|my)\s+", "", p)
    p = re.sub(r"\s+(?:layout|one|screen|view)$", "", p).strip()
    for lid, (name, aliases) in LAYOUTS.items():
        if p == lid or p == _norm(name) or p in aliases:
            return lid
    return None


def saved_name(phrase: str) -> str:
    """The owner's own layout name, tidied ("my morning" -> "Morning"), or ""
    when it is not a short plain name. A built-in layout's name is not one: it
    already has a place, and saving over it would hide which is which."""
    p = _norm(phrase or "")
    p = re.sub(r"^(?:the|my|a)\s+", "", p)
    p = re.sub(r"\s+(?:layout|one|screen|setup|view)$", "", p).strip()
    if not p or not _SAVED_NAME.match(p) or find_layout(p) is not None:
        return ""
    return " ".join(w[:1].upper() + w[1:] for w in p.split(" "))


def find_region(phrase: str) -> Optional[str]:
    p = re.sub(r"^(?:the|my)\s+", "", _norm(phrase))
    for rid, names in REGIONS.items():
        if p in names:
            return rid
    return None


#: Words that say "this is about the screen". "show the calendar" alone is a
#: question about the owner's calendar, not about the layout, and must reach
#: the calendar answer instead of this module.
_LAYOUT_CUE = re.compile(r"\b(?:card|panel|screen|dashboard|layout|hud|sidebar|column|widget)\b")
_SCREEN_TAIL = re.compile(
    r"\s+(?:from|on|off|in|to)\s+(?:my\s+|the\s+)?(?:home\s+)?(?:screen|desktop|dashboard|hud)$")


_DEVICE_TAIL = re.compile(
    r"\s+(?:on|in)\s+(?:my\s+|the\s+)?(?:(?P<phone>phone|android|pixel)|"
    r"(?P<desk>desktop|computer|pc|laptop))(?:\s+(?:app|screen|version))?$")

_VERBS = (
    ("hide", re.compile(r"^(?:hide|remove|get rid of|turn off|take away)\s+(?P<card>.+)$")),
    ("show", re.compile(r"^(?:show|bring back|turn on|add|unhide|restore)\s+(?P<card>.+)$")),
    ("move", re.compile(
        r"^(?:move|put|shift|send|drag)\s+(?P<card>.+?)\s+(?:to|onto|into|in|on|over to)\s+"
        r"(?P<where>.+)$")),
    ("size", re.compile(
        r"^(?:make|set)\s+(?P<card>.+?)\s+(?P<how>wider|narrower|bigger|smaller|taller|shorter|"
        r"full width|half width|full size|half size)$")),
)

_LAYOUT_SWITCH = re.compile(
    r"^(?:switch|change|go|swap|flip)(?:\s+(?:over\s+)?(?:to|back\s+to))\s+(?P<name>.+?)\s+layout$"
    r"|^(?:use|load|open|apply|set)\s+(?:the\s+|my\s+)?(?P<name2>.+?)\s+layout$"
    r"|^go\s+back\s+to\s+(?P<name3>just talk|simple|one box|custom grid|face only)$")

_SAVE_AS = re.compile(
    r"^(?:save|keep|store)\s+(?:this|the current|my current|the|my)\s+(?:layout|screen|setup)\s+as\s+"
    r"(?:my\s+|the\s+|a\s+)?(?P<name>.+?)(?:\s+(?:layout|one|screen|setup))?$")

_UNDO = re.compile(
    r"^(?:undo|take back|reverse)\s+(?:that|the last|my last)\s+(?:layout|screen|card)\s+change$"
    r"|^(?:put|set)\s+(?:the|my)\s+(?:layout|screen)\s+back$"
    r"|^undo\s+(?:the|my)\s+(?:layout|screen)\s+change$")
_REDO = re.compile(r"^redo\s+(?:that|the)\s+(?:layout|screen|card)\s+change$"
                   r"|^(?:put|bring)\s+(?:that|the)\s+(?:layout|screen)\s+change\s+back$")

_SIZE_WORDS = {"full width": "full", "full size": "full", "half width": "half",
               "half size": "half"}


def parse(text: str) -> Optional[dict]:
    """The sentence as a command, or None when it is not a layout request.

    Returns `{"verb", "card", "phone_card", "region", "phone_region", "size",
    "devices", "notes", "problem"}`. The desktop and the phone have different
    cards and different places, so each device gets its OWN words
    (`card`/`region` for the desktop, `phone_card`/`phone_region` for the
    phone), and `devices` lists only those that understood the sentence;
    `notes` says in plain words what the others could not do. A request it
    understood but cannot do carries `problem` instead of being dropped, so
    chat answers it rather than handing it to a model that might say it did it.
    """
    t = _norm(text)
    if not t:
        return None
    t = re.sub(r"^(?:please|atlas|hey atlas|can you|could you|will you|i want you to|i'd like you to)\s+",
               "", t)
    t = re.sub(r"\s+please$", "", t)
    wanted = list(DEVICES)
    m = _DEVICE_TAIL.search(t)
    if m:
        wanted = ["phone"] if m.group("phone") else ["desktop"]
        t = t[:m.start()]
    out = {"verb": "", "card": "", "phone_card": "", "region": "", "phone_region": "",
           "size": "", "devices": list(wanted), "notes": [], "problem": ""}
    if _UNDO.match(t):
        out["verb"] = "undo"
        return out
    if _REDO.match(t):
        out["verb"] = "redo"
        return out
    sm = _SAVE_AS.match(t)
    if sm:
        name = saved_name(sm.group("name"))
        builtin = find_layout(sm.group("name"))
        if builtin is not None:
            out.update(verb="save", devices=[], problem=(
                f"{LAYOUTS[builtin][0]} is one of the built-in layouts, so it keeps its own "
                "arrangement. Pick another name, like Morning, Focus or Evening."))
            return out
        if not name:
            return None
        out["verb"] = "save"
        out["name"] = name
        out["devices"] = ["desktop"]
        if "phone" in wanted and "desktop" not in wanted:
            out["devices"] = []
            out["problem"] = ("The phone has one Home with four groups of cards, not saved "
                              "layouts. Layouts are on the desktop - say it again without "
                              "\"on my phone\".")
        return out
    lm = _LAYOUT_SWITCH.match(t)
    if lm:
        raw = lm.group("name") or lm.group("name2") or lm.group("name3")
        got = find_layout(raw)
        if got is None:
            name = saved_name(raw)
            mine = re.search(r"\bmy\b", t) is not None
            if not name or not (mine or name.lower() in SAVED_HINTS):
                return None             # "switch to the dark layout" is not ours to guess
            out["verb"] = "layout"
            out["layout"] = ""
            out["name"] = name
            out["devices"] = ["desktop"]
            if "phone" in wanted and "desktop" not in wanted:
                out["devices"] = []
                out["problem"] = ("The phone has one Home with four groups of cards, not saved "
                                  "layouts. Layouts are on the desktop - say it again without "
                                  "\"on my phone\".")
            return out
        out["verb"] = "layout"
        out["layout"] = got
        out["devices"] = ["desktop"]
        if "phone" in wanted and "desktop" not in wanted:
            out["devices"] = []
            out["problem"] = ("The phone has one Home with four groups of cards, not whole "
                              "layouts. Layouts are on the desktop - say it again without "
                              "\"on my phone\".")
        return out
    for verb, rx in _VERBS:
        m = rx.match(t)
        if not m:
            continue
        if verb in ("hide", "show") and not _LAYOUT_CUE.search(t):
            return None
        phrase = _SCREEN_TAIL.sub("", m.group("card"))
        cid, why = find_card(phrase) if "desktop" in wanted else (None, "")
        pid = find_phone_card(phrase) if "phone" in wanted else None
        fixed = DESKTOP_FIXED.get(_clean_phrase(phrase)) if "desktop" in wanted else None
        say = ""
        if cid is None and fixed:
            # A panel the desktop really has but chat cannot move (field test D2).
            say = (f"On the desktop, {fixed} is a fixed panel, so I can't move, resize or hide "
                   "it by chat. The Simple layout leaves it out - say \"use the Simple "
                   "layout\" - or open Edit HUD to change the others.")
            if pid is None:
                out.update(verb=verb, problem=say)
                return out
            out["notes"].append(say.split(" - ")[0] + ".")
        if cid is None and pid is None:
            if why == "ambiguous":
                out.update(verb=verb, problem="Which one - the Voice controls or the Voice numbers?")
                return out
            return None                     # not one of our cards: not ours to answer
        out["verb"] = verb
        devices = [d for d, ok in (("desktop", cid is not None), ("phone", pid is not None)) if ok]
        out["card"], out["phone_card"] = cid or "", pid or ""
        label = (CARDS[cid][0] if cid else PHONE_CARDS[pid][0])
        for d, found in (("desktop", cid), ("phone", pid)):
            if d == "desktop" and fixed:
                continue                      # already said, more exactly
            if d in wanted and found is None:
                out["notes"].append(f"Your {d} has no card called {label}, so I left it alone.")
        if verb == "move":
            where = m.group("where")
            rd, rp = find_region(where), find_phone_region(where)
            if "desktop" in devices and rd is None:
                devices.remove("desktop")
                out["notes"].append("The desktop has no place called that, so I left it alone.")
            if "phone" in devices and rp is None:
                devices.remove("phone")
                out["notes"].append("The phone has no place called that, so I left it alone.")
            out["region"], out["phone_region"] = rd or "", rp or ""
            if not devices and say and not (pid and rp):
                out["notes"] = []
                out["problem"] = say
            elif not devices:
                out["notes"] = []
                out["problem"] = (
                    "On the phone I can move it to the top, the middle, the bottom or the "
                    "More menu. Which one?" if wanted == ["phone"] else
                    "I can move it to the top bar, the left side, the middle or the right "
                    "side. Which one?")
        elif verb == "size":
            if (cid or "") == "approvals" and how_is_shorter(m.group("how")):
                # "make the approval cards shorter" is the card-brevity setting
                # (shorter WORDS on a card), not a request to shrink the panel.
                return None
            if "phone" in devices:
                devices.remove("phone")
                out["notes"].append("The phone has no card sizes, only four groups of cards, "
                                    "so I only changed the desktop.")
            out["size"] = _SIZE_WORDS.get(m.group("how"), m.group("how"))
            if not devices:
                out["notes"] = []
                out["problem"] = ("The phone has no card sizes - its Home has four groups of cards. "
                                  "I can move a card to the top, the middle, the bottom or the "
                                  "More menu instead.")
        elif verb == "hide":
            if "desktop" in devices and cid in PROTECTED:
                devices.remove("desktop")
                out["notes"].append(f"{CARDS[cid][0]} always stays on the desktop screen, so I "
                                    "only hid it where I can.")
            if "phone" in devices and pid in PHONE_PROTECTED:
                devices.remove("phone")
                out["notes"].append(f"{PHONE_CARDS[pid][0]} always stays on the phone, so I "
                                    "only hid it where I can.")
            if not devices:
                out["notes"] = []
                out["problem"] = (f"I can't hide {label} - it is one of the cards that always "
                                  "stay on screen. I can move it instead.")
        out["devices"] = devices
        return out
    return None


def how_is_shorter(how: str) -> bool:
    return how == "shorter"


# --------------------------------------------------------------------------
#   The queue
# --------------------------------------------------------------------------

def _load() -> dict:
    try:
        raw = json.loads(state_path().read_text(encoding="utf-8"))
        if isinstance(raw, dict) and isinstance(raw.get("commands"), list):
            return {"next": int(raw.get("next") or 1), "commands": raw["commands"]}
    except Exception:
        pass
    return {"next": 1, "commands": []}


def _save(data: dict) -> None:
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _live_devices(devices) -> list:
    return [d for d in devices if d in DEVICES and APPLIERS.get(d)]


def submit(cmd: dict, *, now: Optional[float] = None) -> dict:
    """Write ONE pending command for the devices that can apply it. Returns the
    stored command (`id`, `devices`, `created`, `expires`, `results`)."""
    now = _clock() if now is None else now
    verb = str(cmd.get("verb") or "")
    if verb not in VERBS:
        raise ValueError("unknown layout command")
    devices = _live_devices(cmd.get("devices") or DEVICES)
    if not devices:
        raise ValueError("no screen can apply this yet")
    card = str(cmd.get("card") or "")
    pcard = str(cmd.get("phone_card") or "")
    region = str(cmd.get("region") or "")
    pregion = str(cmd.get("phone_region") or "")
    size = str(cmd.get("size") or "")
    layout = str(cmd.get("layout") or "")
    name = str(cmd.get("name") or "")
    if verb in ("layout", "save") and not layout:
        if not name or saved_name(name) != name:
            raise ValueError("that is not a layout name I can use")
    if verb == "layout" and layout and layout not in LAYOUTS:
        raise ValueError("unknown layout")
    if verb in ("layout", "save") and "phone" in devices:
        raise ValueError("the phone has no whole layouts")
    if verb in ("move", "size", "hide", "show"):
        if "desktop" in devices:
            if card not in CARDS:
                raise ValueError("unknown card")
            if verb == "hide" and card in PROTECTED:
                raise ValueError("a protected card is never hidden by chat")
        if "phone" in devices:
            if pcard not in PHONE_CARDS:
                raise ValueError("unknown card")
            if verb == "hide" and pcard in PHONE_PROTECTED:
                raise ValueError("a protected card is never hidden by chat")
            if verb == "size":
                raise ValueError("the phone has no card sizes")
    if verb == "move":
        if "desktop" in devices and region not in REGIONS:
            raise ValueError("unknown region")
        if "phone" in devices and pregion not in PHONE_REGIONS:
            raise ValueError("unknown region")
    if verb == "size" and size not in SIZES:
        raise ValueError("unknown size")
    with _LOCK:
        data = _load()
        row = {"id": f"uc-{data['next']}", "verb": verb, "card": card, "phone_card": pcard,
               "region": region, "phone_region": pregion,
               "size": size, "layout": layout, "name": name, "devices": devices, "created": now, "expires": now + LIFETIME_S,
               "results": {}}
        data["next"] += 1
        data["commands"] = (data["commands"] + [row])[-MAX_KEPT:]
        _save(data)
    try:
        publish("ui", {"changed": True})
    except Exception:
        pass
    return row


def pending_for(device: str, *, now: Optional[float] = None) -> list:
    """What `device` has not answered yet and that has not expired. The command
    carries no free text: only the verb and catalogue names, and for a saved
    layout its short plain name (`saved_name`: letters, digits, spaces)."""
    now = _clock() if now is None else now
    if device not in DEVICES:
        return []
    out = []
    with _LOCK:
        for c in _load()["commands"]:
            if (isinstance(c, dict) and device in (c.get("devices") or [])
                    and device not in (c.get("results") or {})
                    and float(c.get("expires") or 0) > now):
                row = {k: c.get(k) for k in
                       ("id", "verb", "card", "region", "size", "layout", "name", "created", "expires")}
                if device == "phone":
                    # The phone reads the same keys; they hold ITS words.
                    row["card"] = c.get("phone_card") or ""
                    row["region"] = c.get("phone_region") or ""
                out.append(row)
    return out


def answer(command_id: str, device: str, ok: bool, said: str = "", *,
           now: Optional[float] = None) -> bool:
    """A device reports applied (`ok`) or refused, with its own short reason.
    False when the id or device is unknown or this device already answered."""
    now = _clock() if now is None else now
    if device not in DEVICES:
        return False
    with _LOCK:
        data = _load()
        for c in data["commands"]:
            if isinstance(c, dict) and c.get("id") == command_id:
                if device not in (c.get("devices") or []) or device in (c.get("results") or {}):
                    return False
                c.setdefault("results", {})[device] = {
                    "ok": bool(ok), "said": str(said or "")[:200], "at": now}
                _save(data)
                return True
    return False


def get(command_id: str) -> Optional[dict]:
    with _LOCK:
        for c in _load()["commands"]:
            if isinstance(c, dict) and c.get("id") == command_id:
                return dict(c)
    return None


# --------------------------------------------------------------------------
#   The words
# --------------------------------------------------------------------------

def _what(cmd: dict, device: str = "desktop") -> str:
    phone = device == "phone"
    table = PHONE_CARDS if phone else CARDS
    label = table.get(cmd.get("phone_card" if phone else "card"), ("", ()))[0]
    verb = cmd.get("verb")
    if verb == "move":
        words = PHONE_REGION_WORDS if phone else REGION_WORDS
        place = words.get(cmd.get("phone_region" if phone else "region"), "that place")
        return f"moved {label} to {place}"
    if verb == "hide":
        return f"hidden {label}"
    if verb == "show":
        return f"shown {label}"
    if verb == "size":
        return {"wider": f"made {label} wider", "narrower": f"made {label} narrower",
                "taller": f"made {label} taller", "shorter": f"made {label} shorter",
                "bigger": f"made {label} bigger", "smaller": f"made {label} smaller",
                "full": f"made {label} full width",
                "half": f"made {label} half width"}.get(cmd.get("size"), f"resized {label}")
    if verb == "save":
        return f"saved this layout as {cmd.get('name') or 'that name'}"
    if verb == "layout" and not cmd.get("layout"):
        return f"switched to your {cmd.get('name') or 'saved'} layout"
    if verb == "layout":
        return f"switched to the {LAYOUTS.get(cmd.get('layout'), ('that',))[0]} layout"
    if verb == "undo":
        return "put the last layout change back"
    return "redone the layout change"


def _hint_for(cmd: dict, done: list) -> str:
    """The one line that says how to take the change back, naming the device(s)."""
    where = " and ".join(done)
    if cmd.get("verb") == "undo":
        return f"Say \"redo that layout change\" to do it again on your {where}."
    if cmd.get("verb") == "redo":
        return f"Say \"undo that layout change\" to take it back on your {where}."
    return f"Say \"undo that layout change\" to put it back on your {where}."


def words_for(cmd: dict, *, waited: bool = True, hint: bool = True) -> str:
    """What chat says, from the devices' own answers - never from the request."""
    results = cmd.get("results") or {}
    done = sorted(d for d, r in results.items() if r.get("ok"))
    refused = [(d, r.get("said") or "it said no") for d, r in results.items() if not r.get("ok")]
    waiting = [d for d in cmd.get("devices") or [] if d not in results]
    parts = []
    if done:
        said = {_what(cmd, d) for d in done}
        if len(said) == 1:
            parts.append(f"Done - I've {said.pop()} on your {' and '.join(done)}.")
        else:
            parts.append("Done - " + "; ".join(f"I've {_what(cmd, d)} on your {d}" for d in done)
                         + ".")
        if hint:
            parts.append(_hint_for(cmd, done))
    for d, why in refused:
        if cmd.get("verb") in ("undo", "redo") and "no layout change" in str(why):
            parts.append(f"Your {d} had no change of mine to "
                         f"{'put back' if cmd.get('verb') == 'undo' else 'do again'}, so it stayed as it is.")
            continue
        parts.append(f"Your {d} said no: {why}")
    if waiting:
        names = " and ".join(waiting)
        parts.append(f"Your {names} did not answer yet. It will apply if it opens in the next "
                     f"{LIFETIME_S // 60} minutes; after that I drop the request.")
    return " ".join(parts) or "Nothing changed."


def wait_for(command_id: str, *, timeout: float = WAIT_S, step: float = 0.25) -> Optional[dict]:
    """Poll until every device answered or `timeout` passes. Returns the command."""
    end = _clock() + timeout
    while True:
        cmd = get(command_id)
        if cmd is None:
            return None
        if all(d in (cmd.get("results") or {}) for d in cmd.get("devices") or []):
            return cmd
        if _clock() >= end:
            return cmd
        _sleep(step)


def handle(text: str, *, wait: float = WAIT_S) -> Optional[str]:
    """The chat path: a layout sentence in, plain words out, None when the
    sentence is not about the layout (so the rest of chat answers it)."""
    cmd = parse(text)
    if cmd is None:
        return None
    if cmd["problem"]:
        return cmd["problem"]
    asked = list(cmd["devices"])
    live = _live_devices(asked)
    notes = []
    if not live:
        return ("I can rearrange the desktop screen now; the phone screen comes in a later "
                "update. Say it again without \"on my phone\" to change the desktop.")
    notes.extend(cmd.get("notes") or [])
    if len(live) < len(asked):
        notes.append("The phone screen can't be changed by chat yet, so I only did the desktop.")
    try:
        row = submit({**cmd, "devices": live})
    except ValueError as exc:
        return f"I can't do that: {exc}."
    done = wait_for(row["id"], timeout=wait) if wait else row
    final = done or row
    said = words_for(final, hint=False)
    hint = ""
    ok_on = sorted(d for d, r in (final.get("results") or {}).items() if r.get("ok"))
    if ok_on:
        hint = _hint_for(final, ok_on)
    # What was left alone comes BEFORE how to take it back, so the last line is
    # always the undo (2026-12-10 field test: the reply read as a jumble).
    return " ".join(x for x in [said] + notes + [hint] if x)


# --------------------------------------------------------------------------
#   The routes (the apps read the queue and report back)
# --------------------------------------------------------------------------

PATHS = ("/api/ui/commands", "/api/ui/commands/result")


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap the server's GET/POST so the two routes above are answered here.

    `GET /api/ui/commands?device=desktop|phone` lists what that device has not
    answered; `POST /api/ui/commands/result {id, device, ok, said}` is its
    answer. Both need the same origin and token pair as every app route. The
    `device` word is a label, not a credential: the commands carry only
    catalogue names, so a mistaken label can at worst answer a cosmetic request.
    """
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_ui_layout", False):
        return "  ui layout  chat can rearrange the screens (already on)"

    def _allowed(self) -> bool:
        try:
            return bool(origin_ok(self)) and bool(token_ok(self))
        except Exception:
            return False

    def _body(self) -> dict:
        try:
            body = read_body(self)
            if isinstance(body, bytes):
                body = json.loads(body.decode("utf-8") or "{}")
            return body if isinstance(body, dict) else {}
        except Exception:
            return {}

    def do_GET(self):
        raw = str(getattr(self, "path", ""))
        route = raw.split("?")[0]
        if route != PATHS[0]:
            return get0(self)
        if not _allowed(self):
            return _send(self, 403, {"ok": False, "reason": "not allowed"})
        m = re.search(r"[?&]device=([a-z]+)", raw)
        device = m.group(1) if m else ""
        if device not in DEVICES:
            return _send(self, 400, {"ok": False, "reason": "device must be desktop or phone"})
        return _send(self, 200, {"ok": True, "device": device, "commands": pending_for(device)})

    def do_POST(self):
        route = str(getattr(self, "path", "")).split("?")[0]
        if route != PATHS[1]:
            return post0(self)
        if not _allowed(self):
            return _send(self, 403, {"ok": False, "reason": "not allowed"})
        body = _body(self)
        saved = answer(str(body.get("id") or ""), str(body.get("device") or ""),
                       body.get("ok") is True, str(body.get("said") or ""))
        return _send(self, 200, {"ok": saved})

    do_GET._jarvis_ui_layout = True       # type: ignore[attr-defined]
    do_POST._jarvis_ui_layout = True      # type: ignore[attr-defined]
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "  ui layout  chat can rearrange the screens"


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


if __name__ == "__main__":
    print("  Rearrange the screens by chat")
    print(f"  {state_path()}")
