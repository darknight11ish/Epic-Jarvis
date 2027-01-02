"""jarvis_animal.py - every animal-face option in one place, shared by both apps.

NEW MODULE, shipped whole. animal.patch adds two small hunks to jarvis_hud.py:
one call at start-up, `install(Handler, ...)` (the same shape as
jarvis_sky.py), which answers GET /api/animal and POST /api/animal; and a few
lines in appearance.patch's `_appearance_view`, so GET /api/appearance - the
document both apps already re-read on every `appearance` event - carries the
same values as `"animal"`. docs/JARVIS-API.md section 60; backend/README.md
"Animal options".

THE OWNER'S DECISIONS (CLAUDE.md, 2026-09-28)
  * "Every animal option lives in one place in both apps' settings (Still,
    sun and moon, weather and its source, resolution, frame rate, and every
    new one), and Atlas can change any of them when asked ... cosmetic
    options change at once; anything that opens a way out of the PC (online
    weather) still raises its approval card. Look-and-behaviour options are
    shared between the PC and the phone (one request changes both);
    sharpness and frame rate stay per device."
  * "New animal behaviours, all four chosen": listening nods, a focus buddy
    and small acknowledgements, petting, seasonal touches (off by default);
    and "Two cute idle moments per face ... with a switch in the animal
    options" (on by default).
  * Five faces share these options: the four animals and the robot (a
    fifth face, 2026-09-28). Nothing here names a face: each option applies
    to every character face the apps draw, so a new face needs no change.
    "Each is an option in the one animal options place and changeable by
    asking Atlas. Still and serious moments switch every one off; calm
    makes them smaller."

WHAT LIVES WHERE (one home per option - nothing is kept twice)
  * HERE, on the PC, shared by both apps: "Keep the animal still" and the
    behaviour switches (SWITCHES below). Stored in `animal.json` in the
    Atlas settings folder, beside appearance.json (the face and the state
    colours) - its own file, so the Faces window's save (appearance.patch's
    `_appearance_save`, which writes only the face and the colours) can never
    overwrite them, and a change here can never overwrite the face.
  * jarvis_sky.py, on the PC, shared by both apps already: the sun and moon
    (on/off), the town and the weather source. Not copied here: its card
    for Open-Meteo, its town rules and its words stay the one version. Both
    apps show it inside their Animal options section.
  * Each device, never sent anywhere: sharpness (the quality level) and the
    frame rate - what one graphics chip can draw says nothing about another's
    (jarvis-desktop/src/face-tuning.js, the phone's data/FaceTuning.kt).
    Atlas changes those through the answer's X-Jarvis-Route header
    (`face_tuning`, the same road "open web search" uses), so the device the
    request came from changes itself - see DEVICE_CHANGES and step_device().

ADDING A BEHAVIOUR (the pattern the next ones follow)
One `Switch(...)` entry in SWITCHES: its id, its words, its default, whether
the animal already does it (`built`), and what the owner might call it. That
is all: the route, both apps' sections (they draw whatever the PC lists, and
fall back to their own copy of this list, held equal by
tools/gen_animal_cases.py's fixture) and the spoken on/off
(jarvis_settings_registry.find_animal_switch, jarvis_quick._animal) follow
from it. The six behaviours (the owner added "Cute idle moments" the same day) are
stored and shared, each with the owner's chosen default, and all six are built
(2026-09-28): both apps feed them to the face. A behaviour added later and not
yet built says so plainly under its row (COMING) until it is.

NOTHING HERE IS PRIVILEGED
Every switch here is cosmetic: it changes how the animal moves, approves
nothing, starts nothing, reads nothing and sends nothing anywhere - so no
card, either way, from either app or by asking (the same rule as the face and
the colours, docs/APPEARANCE-API.md). Anything that would open a way out of
the PC does not belong in SWITCHES: the one animal option that does (online
weather) is jarvis_sky.py's, with its card.

    python3 test_animal.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlsplit

import jarvis_safe_file as SF

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

PATH = "/api/animal"
#: jarvis_face_extras.PATH, answered by the same install() (no patch of its own).
EXTRAS_PATH = "/api/face-extras"

# --------------------------------------------------------------------------
#   Words both apps show (jarvis-desktop/src/animal-shared.js and the phone's
#   net/AnimalOptions.kt fall back to the same words when the PC sends none)
# --------------------------------------------------------------------------

TITLE = "Animal options"
INTRO = ("Everything about the animal and robot faces, in one place. You can also ask Atlas, "
         "like \"keep the animal still\" or \"turn off the weather\".")
SHARED_TITLE = "Shared with your phone"
SHARED_NOTE = ("Kept on your PC: a change here, on your phone or by asking Atlas changes both. "
               "No approval card - these only change how the animal moves.")
SERIOUS_NOTE = ("\"Keep the animal still\" and serious moments (an approval, an error, a crisis "
                "answer) switch the behaviours off; calm motion makes them smaller.")
COMING = "Coming in the next update: saved now, and the animal starts doing it then."
MISSING = ("Your PC's Atlas cannot share the animal options yet - run apply-patches.ps1 on "
           "the PC.")


@dataclass(frozen=True)
class Switch:
    """One shared on/off animal option. Everything about it is here."""
    id: str
    label: str
    detail: str
    default: bool
    #: False: stored and shared now; the animal starts doing it in a coming
    #: update, and both apps say so under the switch (COMING), as does
    #: `on_said`. When the behaviour is built: True, and `on_said` loses its
    #: "in the next update".
    built: bool
    #: What the owner might call it, for "turn on/off <name>" - lower case,
    #: whole phrases only (a leading "the"/"my"/"a" is ignored).
    names: tuple
    on_said: str
    off_said: str


SWITCHES: tuple = (
    Switch(
        "still", "Keep the animal still",
        "It only breathes and blinks - no looking around, gestures or little idle events. "
        "For the animal and robot faces; the others are not changed.",
        False, True,
        ("keep the animal still", "keeping the animal still", "the animal still", "still mode",
         "the still option", "still"),
        "the animal keeps still now, on your PC and phone; say \"start moving\" to undo",
        "the animal moves as usual again, on your PC and phone; say \"stop moving\" to undo"),
    Switch(
        "nods", "Listening nods",
        "Small nods in your pauses while you talk, and gestures that land at the ends of "
        "Atlas's sentences.",
        True, True,
        ("listening nods", "nods", "nodding", "the animal's nods", "the animal's nodding",
         "the animal nodding", "animal nods"),
        "listening nods are on for your PC and phone",
        "listening nods are off, on your PC and phone"),
    Switch(
        "focus_buddy", "Focus buddy",
        "In a focus session the animal works quietly beside you and stretches at the end. It "
        "never sees your screen and never scolds.",
        True, True,
        ("focus buddy", "the animal's focus buddy", "focus buddy mode"),
        "focus buddy is on for your PC and phone",
        "focus buddy is off, on your PC and phone"),
    Switch(
        "acks", "Small acknowledgements",
        "A small nod when Atlas saves a fact (not while App lock or \"Hide memory lists\" is "
        "on), and a glow when a long answer is ready.",
        True, True,
        ("small acknowledgements", "small acknowledgments", "acknowledgements",
         "acknowledgments", "the animal's acknowledgements", "the animal's acknowledgments"),
        "small acknowledgements are on for your PC and phone",
        "small acknowledgements are off, on your PC and phone"),
    Switch(
        "petting", "Petting",
        "Stroke the animal and it leans in. On the PC: on the Widget's face, or press and hold, "
        "then stroke, in the Faces window (the floating face and the HUD let clicks through). On "
        "the phone it is a long press on the face, which does not open the Brain.",
        True, True,
        ("petting", "the animal's petting", "petting the animal", "pet mode"),
        "petting is on for your PC and phone",
        "petting is off, on your PC and phone"),
    Switch(
        "cute_moments", "Cute idle moments",
        "Now and then, after the face has rested a while, one of its two short cute moments "
        "plays, then it settles back. Never during an approval or an error.",
        True, True,
        ("cute idle moments", "cute moments", "idle moments",
         "the animal's cute moments", "cute animations"),
        "cute idle moments are on for your PC and phone",
        "cute idle moments are off, on your PC and phone"),
    Switch(
        "sleepy", "Doze in quiet hours",
        "While your quiet hours are on and Atlas has nothing to do, the face dozes: the animals "
        "fall asleep and the other faces dim to standby. It wakes the moment you talk to it or "
        "something needs you. Quiet hours are set under Notifications.",
        True, True,
        ("doze in quiet hours", "dozing in quiet hours", "dozing", "doze", "sleepy",
         "sleepy in quiet hours", "the sleepy face", "sleep in quiet hours",
         "the face dozing", "the animal dozing"),
        "the face dozes in quiet hours now, on your PC and phone",
        "the face stays awake in quiet hours now, on your PC and phone"),
    Switch(
        "seasonal", "Seasonal touches",
        "Small touches for the time of year, from the date on your device.",
        True, True,
        ("seasonal touches", "the animal's seasonal touches", "seasonal decorations",
         "seasonal things"),
        "seasonal touches are on for your PC and phone",
        "seasonal touches are off, on your PC and phone"),
)

_BY_ID = {s.id: s for s in SWITCHES}

#: Not a switch: whether the face is dozing RIGHT NOW (the owner's pick of
#: 2026-12-12, "sleepy in quiet hours") - "Doze in quiet hours" on, quiet hours
#: on (jarvis_notify_prefs, the [notifications] table), and this PC's clock
#: inside that window. Worked out here, on the PC, from the PC's own clock and
#: the PC's own quiet hours, so both apps show the same thing without either
#: keeping a copy of the window. It rides in values() - and so in the
#: appearance document every face already follows - read only: nothing stores
#: it and no request can set it. The doze watcher (start_doze_watch) rings the
#: same `appearance` doorbell when it flips, so every face re-reads it.
DOZING = "dozing"
#: Not a switch either: jarvis_face_extras.public(), when that module is here.
EXTRAS = "extras"

DEFAULTS = {**{s.id: s.default for s in SWITCHES}, DOZING: False}

# --------------------------------------------------------------------------
#   Per device: sharpness and frame rate (never stored here)
# --------------------------------------------------------------------------

DEVICE_TITLE = "Sharpness and frame rate"
DEVICE_NOTE = ("Each device keeps its own: what one graphics chip can draw says nothing about "
               "another's. They apply to every face, not only the animals.")

#: The same ids and words as face-tuning.js QUALITIES / FRAME_RATES and the
#: phone's QualityTier / FrameRateTarget (tests/continuity.mjs, the phone's
#: FaceBudgetTest hold those two together; the fixture holds these to them).
SHARPNESS = (("low", "Lower"), ("medium", "Balanced"), ("high", "High"), ("max", "Maximum"))
FRAME_RATES = (("auto", "Auto"), ("30", "30"), ("60", "60"), ("90", "90"), ("120", "120"),
               ("max", "Max"))
_SHARP_ORDER = [i for i, _ in SHARPNESS]
#: Stepping walks the numbered rates; "Auto" and "Max" are ends, not steps.
_RATE_STEPS = ["30", "60", "90", "120", "max"]

#: The PC's own level above Maximum, for the fifteen characters, three to five times the work (2026-12-24).
#: Only by its name: "sharper" stops at Maximum and Auto adjust never picks it.
ULTRA = "sharpness:ultra"
ULTRA_PC_ONLY = ("Ultra is only on the PC, where the graphics card can carry it. On this phone the sharpest is Maximum: "
                 "say \"make the face as sharp as it can be\".")

#: The `face_tuning` values X-Jarvis-Route may carry, and nothing else.
DEVICE_CHANGES = (
    "sharper", "softer", "smoother", "less_smooth", "auto", "auto:off",
    *(f"sharpness:{i}" for i, _ in SHARPNESS),
    ULTRA,
    *(f"frame_rate:{i}" for i, _ in FRAME_RATES if i != "auto"),
)

#: What Atlas says for each - the device the request came from makes the
#: change, so the answer says "on this device only", never which one.
DEVICE_SAID = {
    "sharper": "Done - one step sharper, on this device only.",
    "softer": "Done - one step softer, on this device only.",
    "smoother": "Done - one step smoother (a higher frame rate), on this device only.",
    "less_smooth": "Done - a lower frame rate, on this device only.",
    "auto": "Done - sharpness and frame rate are picked automatically again, on this device "
            "only.",
    "auto:off": "Done - sharpness and frame rate stay where they are now, on this device only.",
}
for _i, _w in SHARPNESS:
    DEVICE_SAID[f"sharpness:{_i}"] = f"Done - sharpness {_w}, on this device only."
DEVICE_SAID[ULTRA] = ("Done - sharpness Ultra, on this device only. It draws the fifteen characters with three to five times the work "
                      "of Maximum, and steps down by itself while the graphics card can't keep up.")
for _i, _w in FRAME_RATES:
    if _i != "auto":
        DEVICE_SAID[f"frame_rate:{_i}"] = f"Done - frame rate {_w}, on this device only."


def _label(pairs, i) -> str:
    return next((w for k, w in pairs if k == i), i)


def step_device(tuning: dict, change: str) -> dict:
    """The one rule both apps apply for a `face_tuning` change (the
    reference; animal-shared.js stepTuning and AnimalOptions.step are held to
    it by the fixture). `tuning` is {quality, frameRate, autoAdjust}.

    Returns {"tuning": {...}, "changed": bool, "line": "..."} - the line
    uses "{device}" ("this computer" / "this phone"), filled in by the app.
    A step picks a value, so Auto adjust goes off, exactly as a tap on a
    level in either app's Settings does; "auto" turns it back on. While
    Auto adjust is on, a step starts from High and from 60 - what Auto
    starts from."""
    q = tuning.get("quality") if tuning.get("quality") in _SHARP_ORDER else "high"
    f = str(tuning.get("frameRate")) if str(tuning.get("frameRate")) in dict(FRAME_RATES) \
        else "auto"
    auto = tuning.get("autoAdjust") is not False
    out = {"quality": q, "frameRate": f, "autoAdjust": auto}
    base_q = "high" if auto else q
    base_f = "60" if auto or f == "auto" else f

    def done(new: dict, line: str) -> dict:
        return {"tuning": new, "changed": new != out, "line": line}

    if change in ("sharper", "softer"):
        i = _SHARP_ORDER.index(base_q) + (1 if change == "sharper" else -1)
        if i < 0 or i >= len(_SHARP_ORDER):
            end = _label(SHARPNESS, base_q)
            if not auto:
                return done(dict(out), f"Sharpness is already {end} on {{device}}.")
            new = dict(out, quality=base_q, autoAdjust=False)
            return done(new, f"Sharpness on {{device}}: {end}.")
        new = dict(out, quality=_SHARP_ORDER[i], autoAdjust=False)
        return done(new, f"Sharpness on {{device}}: {_label(SHARPNESS, _SHARP_ORDER[i])}.")
    if change in ("smoother", "less_smooth"):
        j = _RATE_STEPS.index(base_f) if base_f in _RATE_STEPS else 1
        j += 1 if change == "smoother" else -1
        if j < 0 or j >= len(_RATE_STEPS):
            end = _label(FRAME_RATES, base_f)
            if not auto and f != "auto":
                return done(dict(out), f"Frame rate is already {end} on {{device}}.")
            new = dict(out, frameRate=base_f, autoAdjust=False)
            return done(new, f"Frame rate on {{device}}: {end}.")
        new = dict(out, frameRate=_RATE_STEPS[j], autoAdjust=False)
        return done(new, f"Frame rate on {{device}}: {_label(FRAME_RATES, _RATE_STEPS[j])}.")
    if change == "auto":
        return done(dict(out, autoAdjust=True),
                    "Auto adjust is on for {device}: it picks sharpness and frame rate.")
    if change == "auto:off":
        return done(dict(out, autoAdjust=False),
                    f"Auto adjust is off for {{device}}: sharpness {_label(SHARPNESS, q)}, "
                    f"frame rate {_label(FRAME_RATES, f)}.")
    if change.startswith("sharpness:") and change[10:] in _SHARP_ORDER:
        v = change[10:]
        return done(dict(out, quality=v, autoAdjust=False),
                    f"Sharpness on {{device}}: {_label(SHARPNESS, v)}.")
    if change == ULTRA:
        return done(dict(out, quality="ultra", autoAdjust=False), "Sharpness on {device}: Ultra.")
    if change.startswith("frame_rate:") and change[11:] in dict(FRAME_RATES):
        v = change[11:]
        return done(dict(out, frameRate=v, autoAdjust=False),
                    f"Frame rate on {{device}}: {_label(FRAME_RATES, v)}.")
    return done(dict(out), "")


# --------------------------------------------------------------------------
#   Per device: the face's size and speed, by asking (owner, 2026-12-12)
# --------------------------------------------------------------------------
#
# "Make the face smaller", "slow the face down": the size and the speed are
# kept per device too (the desktop HUD's Small/Medium/Large, the phone's
# Appearance sizes, and both apps' "All speeds"), so they ride the same
# X-Jarvis-Route `face_tuning` value as sharpness and frame rate and the app
# that asked changes itself, with step_look. Each app has its OWN ladder of
# sizes, so the ladder is an argument; the speeds are shared
# (face-tuning.js SPEEDS, the phone's FaceTuning MIN_SPEED..MAX_SPEED). The
# speed never goes above 1x: motion settings only ever slow the face.

#: The `face_tuning` values for size and speed, and nothing else.
#: `size:<id>` is one size by its name; an app without that size takes its
#: nearest end (the PC has no Extra large, the phone no Small).
SIZE_IDS = ("small", "medium", "large", "extra_large")
LOOK_CHANGES = ("bigger", "smaller", "slower", "faster", "speed:normal", "size:max", "size:min",
                *(f"size:{i}" for i in SIZE_IDS))

#: Settings only the phone's face has - its battery saver, how strongly it
#: glows, hidden or full screen - so neither step rule knows them. The phone
#: sets them (AnimalOptions.PHONE_CHANGES); asked of the PC, the answer is
#: words (jarvis_face_ask).
PHONE_CHANGES = ("battery_saver:on", "battery_saver:off", "lively:on", "lively:off", "glow:less", "glow:more", "size:hidden", "size:full")

#: The speeds both apps offer, slowest first, with their words.
SPEEDS = ((0.25, "0.25\u00d7"), (0.5, "0.5\u00d7"), (0.75, "0.75\u00d7"), (1.0, "1\u00d7"))

#: Each app's own sizes, smallest first: (id, words), and the default.
DESKTOP_SIZES = (("small", "Small"), ("medium", "Medium"), ("large", "Large"))
DESKTOP_SIZE_DEFAULT = "medium"
PHONE_SIZES = (("medium", "Medium"), ("large", "Large"), ("extra_large", "Extra large"))
PHONE_SIZE_DEFAULT = "extra_large"

DEVICE_SAID.update({
    "bigger": "Done - the face is one size bigger, on this device only.",
    "smaller": "Done - the face is one size smaller, on this device only.",
    "slower": "Done - the face moves one step slower, on this device only.",
    "faster": "Done - the face moves one step faster, on this device only.",
    "speed:normal": "Done - the face moves at its normal speed again, on this device only.",
    "size:max": "Done - the face is as big as it goes, on this device only.",
    "size:min": "Done - the face is as small as it goes, on this device only.",
    "size:small": "Done - face size Small, on this device only.",
    "size:medium": "Done - face size Medium, on this device only.",
    "size:large": "Done - face size Large, on this device only.",
    "size:extra_large": "Done - face size Extra large, on this device only.",
    "battery_saver:on": "Done - the face's battery saver is on, on this device only.",
    "battery_saver:off": "Done - the face's battery saver is off, on this device only.",
    "lively:on": ("Done - the face keeps its full movement now, even when the battery is low, on this device only. "
                  "Say \"let the face rest\" to have it save battery again."),
    "lively:off": ("Done - the face rests again when you leave it alone, when the battery is low or the phone is warm, "
                   "on this device only."),
    "glow:less": "Done - the face glows a step less, on this device only.",
    "glow:more": "Done - the face glows a step more, on this device only.",
    "size:hidden": "Done - the face is hidden, on this device only. Say \"make the face bigger\" to bring it back.",
    "size:full": "Done - the face fills the screen, on this device only. Say \"make the face smaller\" to go back.",
})


def _snap_speed(v) -> float:
    try:
        n = float(v)
    except (TypeError, ValueError):
        return 1.0
    if n != n:
        return 1.0
    return min((sp for sp, _ in SPEEDS), key=lambda sp: abs(sp - n))


def nearest_size(want: str, sizes) -> str:
    """`want` on this ladder of sizes, or the end of the ladder nearest to it."""
    order = [i for i, _ in sizes]
    if want in order:
        return want
    return order[0] if SIZE_IDS.index(want) < SIZE_IDS.index(order[0]) else order[-1]


def step_look(look: dict, change: str, sizes=DESKTOP_SIZES, default=DESKTOP_SIZE_DEFAULT) -> dict:
    """The one rule both apps apply for a size or speed `face_tuning` change
    (the reference; animal-shared.js stepLook and AnimalOptions.stepLook are
    held to it by the fixture). `look` is {size, speed}; a size not on
    `sizes` counts as `default`, a speed snaps to the nearest of SPEEDS.

    Returns {"look": {...}, "changed": bool, "line": "..."} with "{device}"
    in the line, filled in by the app."""
    order = [i for i, _ in sizes]
    size = look.get("size") if look.get("size") in order else default
    speed = _snap_speed(look.get("speed", 1.0))
    out = {"size": size, "speed": speed}

    def done(new: dict, line: str) -> dict:
        return {"look": new, "changed": new != out, "line": line}

    if change in ("bigger", "smaller"):
        i = order.index(size) + (1 if change == "bigger" else -1)
        if i < 0:
            return done(dict(out), "The face is already as small as it goes on {device}.")
        if i >= len(order):
            return done(dict(out), "The face is already as big as it goes on {device}.")
        return done(dict(out, size=order[i]), f"Face size on {{device}}: {_label(sizes, order[i])}.")
    if change in ("size:max", "size:min"):
        end = order[-1 if change == "size:max" else 0]
        if size == end:
            return done(dict(out), f"The face is already as {'big' if change == 'size:max' else 'small'} as it goes on {{device}}.")
        return done(dict(out, size=end), f"Face size on {{device}}: {_label(sizes, end)}.")
    if change.startswith("size:") and change[5:] in SIZE_IDS:
        want = nearest_size(change[5:], sizes)
        if size == want:
            return done(dict(out), f"The face is already {_label(sizes, want)} on {{device}}.")
        return done(dict(out, size=want), f"Face size on {{device}}: {_label(sizes, want)}.")
    speeds = [sp for sp, _ in SPEEDS]
    if change in ("slower", "faster"):
        j = speeds.index(speed) + (1 if change == "faster" else -1)
        if j < 0:
            return done(dict(out), "The face already moves as slowly as it goes on {device}.")
        if j >= len(speeds):
            return done(dict(out), "The face already moves at its normal speed on {device}; "
                                   "it never goes faster.")
        return done(dict(out, speed=speeds[j]), f"Face speed on {{device}}: {_label(SPEEDS, speeds[j])}.")
    if change == "speed:normal":
        if speed == 1.0:
            return done(dict(out), "The face already moves at its normal speed on {device}.")
        return done(dict(out, speed=1.0), "Face speed on {device}: 1\u00d7, normal.")
    return done(dict(out), "")


# --------------------------------------------------------------------------
#   The settings file
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def settings_path() -> Path:
    return _config_dir() / "animal.json"


def _audit(event: str, detail: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


def _default_publish(kind: str, data: dict) -> None:
    try:
        import jarvis_events
        jarvis_events.BUS.publish(kind, data)
    except Exception:
        pass


#: Replaceable, so the tests see what would be published.
publish: Callable[[str, dict], None] = _default_publish

_LOCK = threading.RLock()


def _stored_values() -> dict:
    """Every switch's stored value, else its default. A damaged or missing
    file is the defaults - every one of them cosmetic, so a default is never
    a risk. The switches only: never DOZING."""
    out = {s.id: s.default for s in SWITCHES}
    try:
        doc = SF.read_json(settings_path())
    except Exception:
        return out
    if isinstance(doc, dict):
        stored = doc.get("switches") if isinstance(doc.get("switches"), dict) else {}
        when = doc.get("when")
        for k in out:
            if isinstance(stored.get(k), bool):
                out[k] = stored[k]
        # Saving one switch writes them all, so an "off" the owner never chose
        # sits in the file as if they had. Seasonal touches start on since
        # 2026-12-24 (their ask: visual extras on by default); only a choice of
        # its own, which `when` records, keeps them off.
        if isinstance(when, dict) and "seasonal" not in when:
            out["seasonal"] = _BY_ID["seasonal"].default
    return out


def _minutes(hhmm) -> Optional[int]:
    m = re.match(r"^([01]?\d|2[0-3]):([0-5]\d)$", str(hhmm or ""))
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def in_quiet_hours(prefs: Optional[dict] = None, now: Optional[float] = None) -> bool:
    """Whether this PC's clock is inside the owner's quiet hours. The same
    rule as the desktop's toast gate (notifications.rs `quiet_now`): off, or
    a window that starts where it ends, is never quiet; a window that wraps
    midnight (22:00 to 07:00) is the two stretches either side of it; the
    end minute itself is no longer quiet."""
    if prefs is None:
        try:
            import jarvis_notify_prefs
            prefs = jarvis_notify_prefs.read()
        except Exception:
            return False
    if not isinstance(prefs, dict) or prefs.get("quiet_enabled") is not True:
        return False
    start, end = _minutes(prefs.get("quiet_start")), _minutes(prefs.get("quiet_end"))
    if start is None or end is None or start == end:
        return False
    t = time.localtime(time.time() if now is None else now)
    minute = t.tm_hour * 60 + t.tm_min
    return start <= minute < end if start < end else (minute >= start or minute < end)


def dozing(switches: Optional[dict] = None, now: Optional[float] = None,
           prefs: Optional[dict] = None) -> bool:
    """DOZING: "Doze in quiet hours" on, and inside the quiet hours now."""
    v = _stored_values() if switches is None else switches
    return v.get("sleepy") is True and in_quiet_hours(prefs, now)


def values() -> dict:
    """Every switch's value (what is stored, else its default), and DOZING -
    the one read-only entry, worked out now."""
    out = _stored_values()
    out[DOZING] = dozing(out)
    try:
        # What it wears, where it is and how free it is to move (2026-12-22):
        # jarvis_face_extras' own table, carried in the same document.
        import jarvis_face_extras
        out[EXTRAS] = jarvis_face_extras.public()
    except Exception:
        pass
    return out


def _stored_meta() -> dict:
    try:
        doc = SF.read_json(settings_path())
        return doc if isinstance(doc, dict) else {}
    except Exception:
        return {}


def _still_changed() -> float:
    """When Still was last chosen here, or 0.0 if never."""
    when = _stored_meta().get("when")
    try:
        return float(when.get("still") or 0.0) if isinstance(when, dict) else 0.0
    except (TypeError, ValueError):
        return 0.0


def _save(key: str, on: bool) -> dict:
    with _LOCK:
        cur = _stored_values()
        cur[key] = bool(on)
        p = settings_path()
        now = time.time()
        # When each switch was last chosen: the old "Keep the animal still"
        # carry-over needs to know about Still ONLY, not any other switch.
        when = _stored_meta().get("when")
        when = dict(when) if isinstance(when, dict) else {}
        when[key] = now
        SF.write_json(p, {"switches": cur, "changed": now, "when": when}, indent=1)
        return values()


def view() -> dict:
    """GET /api/animal: the values with the words both apps show."""
    v = values()
    return {
        "available": True, "title": TITLE, "intro": INTRO,
        "shared_title": SHARED_TITLE, "shared_note": SHARED_NOTE,
        "serious_note": SERIOUS_NOTE, "coming": COMING,
        "switches": [{"id": s.id, "label": s.label, "detail": s.detail, "default": s.default,
                      "built": s.built, "on": v[s.id]} for s in SWITCHES],
        "values": v,
        "changed": float(_stored_meta().get("changed") or 0.0),
        "still_changed": _still_changed(),
        "device": {"title": DEVICE_TITLE, "note": DEVICE_NOTE,
                   "sharpness": [{"id": i, "label": w} for i, w in SHARPNESS],
                   "frame_rates": [{"id": i, "label": w} for i, w in FRAME_RATES]},
    }


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:] + "."


def set_switch(key: str, on) -> tuple:
    """ONE switch, at once, from either app or by asking - the function
    POST /api/animal and the spoken "turn off listening nods" both call.
    Returns (http code, {"ok", "said", "view"?, "error"?})."""
    s = _BY_ID.get(key)
    if s is None:
        return 400, {"ok": False, "error": f"{key!r} is not an animal option."}
    if not isinstance(on, bool):
        return 400, {"ok": False, "error": f"{key} is true or false."}
    before = values()
    bad = SF.doubt(settings_path())         # never "already on" from a failed read
    if bad:
        return 500, {"ok": False, "error": bad}
    if before[key] == on:
        word = "on" if on else "off"
        return 200, {"ok": True, "said": f"{s.label}: already {word}.", "changed": False,
                     "view": view()}
    try:
        now = _save(key, on)
    except Exception as exc:
        return 500, {"ok": False, "error": SF.why(exc)}
    _audit("animal.switch", {"key": key, "on": on})
    try:                                    # they found it: jarvis_offers need not ask
        import jarvis_offers
        jarvis_offers.changed((key, "movement") if key == "still" else (key,))
    except Exception:
        pass
    # A doorbell both apps already answer: they re-read GET /api/appearance,
    # which carries these values (animal.patch), and repaint every face.
    try:
        publish("appearance", {"part": "animal", "animal": now})
    except Exception:
        pass
    said = "Done - " + (s.on_said if on else s.off_said) + "."
    return 200, {"ok": True, "said": said, "changed": True, "view": view()}


def handle_post(body) -> tuple:
    """POST /api/animal with ONE change: {"<switch id>": true|false}."""
    if not isinstance(body, dict) or len(body) != 1:
        return 400, {"ok": False, "error": "Send one change at a time."}
    (k, v), = body.items()
    return set_switch(k, v)


def handle_get() -> tuple:
    return 200, view()


# --------------------------------------------------------------------------
#   Spoken names (jarvis_settings_registry.find_animal_switch reads these)
# --------------------------------------------------------------------------

_ARTICLE = re.compile(r"^(?:the|my|a|an)\s+")


def _bare(words: str) -> str:
    return _ARTICLE.sub("", " ".join(str(words or "").lower().split()))


def find_switch(words: str) -> Optional[str]:
    """The one switch `words` names exactly, or None - never a guess."""
    bare = _bare(words)
    if not bare:
        return None
    for s in SWITCHES:
        if bare == _bare(s.id.replace("_", " ")) or any(bare == _bare(n) for n in s.names):
            return s.id
    return None


def switch(key: str) -> Optional[Switch]:
    return _BY_ID.get(key)


# --------------------------------------------------------------------------
#   The route both apps call
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
#   The doze watcher: rings the appearance doorbell when DOZING flips
# --------------------------------------------------------------------------

#: How often the watcher looks. Quiet hours are set to the minute, so a face
#: dozes off (or wakes) within half a minute of the window's edge.
DOZE_CHECK_S = 30.0

_WATCH: dict = {"thread": None, "last": None}


def doze_tick(now: Optional[float] = None) -> bool:
    """One look. The first only remembers; after that, a flip of DOZING (the
    window's edge passed, quiet hours were switched, "Doze in quiet hours"
    changed) publishes the same `appearance` doorbell a switch change rings,
    so every face re-reads the document. Returns whether it rang."""
    with _LOCK:
        cur = dozing(now=now)
        last = _WATCH["last"]
        _WATCH["last"] = cur
    if last is None or last == cur:
        return False
    try:
        publish("appearance", {"part": "animal", "animal": values()})
    except Exception:
        pass
    return True


def start_doze_watch(interval: float = DOZE_CHECK_S) -> bool:
    """Start the one watcher (a daemon thread; once per process)."""
    with _LOCK:
        if _WATCH["thread"] is not None:
            return False

        def loop() -> None:
            while True:
                try:
                    doze_tick()
                except Exception:
                    pass
                time.sleep(interval)

        t = threading.Thread(target=loop, name="jarvis-animal-doze", daemon=True)
        _WATCH["thread"] = t
    t.start()
    return True


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET` and `do_POST` so /api/animal is answered
    here, after the server's own origin and token checks. Every other
    request goes straight to the original."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_animal", False):
        return "  animal     Animal options (already on)"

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
        if route not in (PATH, EXTRAS_PATH):
            return get0(self)
        if not _allowed(self):
            return None
        try:
            if route == EXTRAS_PATH:
                import jarvis_face_extras
                code, out = jarvis_face_extras.handle_get()
            else:
                code, out = handle_get()
        except Exception as exc:
            code, out = 503, {"available": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route not in (PATH, EXTRAS_PATH):
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception as exc:
            return self._send(400, {"error": type(exc).__name__})
        try:
            if route == EXTRAS_PATH:
                import jarvis_face_extras
                code, out = jarvis_face_extras.handle_post(body)
            else:
                code, out = handle_post(body)
        except Exception as exc:
            code, out = 503, {"available": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_animal = True
    do_POST._jarvis_animal = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    # "Doze in quiet hours": the faces hear the window's edges as they pass.
    start_doze_watch()
    try:
        import jarvis_face_extras
        jarvis_face_extras.start_watch()
        # Each face keeps its own colors: swapped in when the face changes.
        if not any(jarvis_face_extras.wrap_appearance(sys.modules.get(m)) for m in (handler_cls.__module__, "__main__", "jarvis_hud")):
            print("  animal     faces share one set of colors: this server's appearance save was not found")
    except Exception:
        pass
    v = values()
    on = [s.label for s in SWITCHES if v[s.id]]
    return "  animal     Animal options: " + (", ".join(on) if on else "all off")
