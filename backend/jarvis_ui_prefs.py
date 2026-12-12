"""jarvis_ui_prefs.py - the chat helpers' switches, changed by asking.

THE OWNER'S ASK (2026-12-12): "I also want everything throughout atlas
adjustable in settings and through the chat or atlas live." The chat helpers
added that day (buttons inside answers, the plan preview, and the ones after
them) are drawn by each app, so each one's on/off switch lives IN THAT APP:
the desktop keeps it in this PC's app storage (`jarvis-desktop/src/ui-prefs.js`)
and the phone in its own settings (`UiPrefs.kt`). Both apps show the same
switches, in the same words, in Settings -> "Chat helpers".

WHAT THIS MODULE DOES. It only understands the sentence. "Turn off the plan
preview" becomes `{"key": "plan_preview", "on": False}` in the answer's
`X-Jarvis-Route` (`ui_pref`), and the app that asked applies it to its own
switch - the same road `face_tuning` and `menu_visibility` already use. The PC
writes nothing, raises no card and calls no model: every switch here changes
only what an app DRAWS, never what Atlas may do.

The table is the one list of these switches. Both apps keep their own copy of
the keys and words, and `test_ui_prefs.py` fails when a key is missing from
either of them, so a new helper cannot arrive with a switch on one app only.

Standard library only; no route, no patch. `jarvis_quick` calls `parse()`.
"""

from __future__ import annotations

import re
from typing import Optional

#: key -> (title, what it does, default, other names a person may use).
#: Titles and details are the words both apps' Settings rows show.
PREFS = {
    "answer_buttons": (
        "Buttons inside answers",
        "When an answer asks you to pick, shows the choices as buttons under it.",
        True,
        ("buttons inside answers", "answer buttons", "buttons in answers",
         "buttons under answers", "the buttons under answers", "choice buttons"),
    ),
    "plan_preview": (
        "Plan preview",
        "When you ask for several things in one message, shows the steps "
        "first so you can change, reorder or remove them before Atlas starts.",
        True,
        ("plan preview", "plan previews", "the step preview", "step preview",
         "showing the steps first", "showing steps first", "the steps first",
         "steps first"),
    ),
}

#: The order both apps list the switches in.
ORDER = tuple(PREFS)


def title(key: str) -> str:
    return PREFS[key][0]


def default(key: str) -> bool:
    return bool(PREFS[key][2])


def _names() -> list:
    """(name, key) pairs, longest name first so "the step preview" wins over
    "step preview"."""
    out = []
    for key, row in PREFS.items():
        for n in (row[0].lower(),) + tuple(row[3]):
            out.append((n, key))
    out.sort(key=lambda p: -len(p[0]))
    return out


_ON = r"(?:turn on|switch on|enable|show|bring back|start showing)"
_OFF = r"(?:turn off|switch off|disable|hide|stop showing|get rid of|no more)"


def parse(s: str) -> Optional[dict]:
    """The words, already lower-cased by the caller, or None.

    Accepts "turn off the plan preview", "plan preview off", "disable answer
    buttons please", "turn the plan preview back on", "show buttons inside
    answers again". Matched WHOLE: a longer sentence that only mentions a
    helper ("why did the plan preview show up?") is not a switch."""
    t = re.sub(r"[.!?]+$", "", (s or "").strip().lower())
    t = re.sub(r"\s+(?:please|thanks|thank you)$", "", t)
    t = re.sub(r"^(?:please|can you|could you|atlas,?|jarvis,?)\s+", "", t)
    for name, key in _names():
        n = re.escape(name)
        the = r"(?:the |my )?"
        if re.fullmatch(_ON + r" " + the + n + r"(?: again| back on)?", t) \
                or re.fullmatch(r"(?:turn|switch) " + the + n + r" (?:back )?on", t) \
                or re.fullmatch(the + n + r" (?:back )?on", t):
            return {"key": key, "on": True}
        if re.fullmatch(_OFF + r" " + the + n, t) \
                or re.fullmatch(r"(?:turn|switch) " + the + n + r" off", t) \
                or re.fullmatch(the + n + r" off", t):
            return {"key": key, "on": False}
    return None


def said(key: str, on: bool) -> str:
    """The reply. Per device, so it says where the change lands and how to
    undo it - never that every app changed."""
    name = title(key)
    if on:
        return (f"{name} is on in the app you asked from. Say \"turn off "
                f"{name.lower()}\" to hide it again. It's also in Settings, "
                "Chat helpers.")
    return (f"{name} is off in the app you asked from. Say \"turn on "
            f"{name.lower()}\" to bring it back. It's also in Settings, "
            "Chat helpers.")


# -- panels shown by asking ---------------------------------------------------
#
# "What did you do today?" (2026-12-12, the owner's "What Atlas did" timeline):
# a panel each app draws from two reads it already makes - the cards the owner
# approved (`/api/pending`'s `history`) and the undo shelf (`/api/undo`). The
# sentence only names the panel, in X-Jarvis-Route `ui_show`; the PC reads,
# writes and decides nothing for it. Matched WHOLE, so "what did you do with my
# file?" is still a question for the model.

SHOWS = {
    "did": (
        "What Atlas did",
        "Here's what I did in the last day, newest first. Anything I can undo has an Undo button.",
    ),
}

_DID = re.compile(
    r"(?:(?:so |and )?what (?:did|have) (?:you|atlas|jarvis) (?:do|done)"
    r"(?: (?:today|so far|lately|recently|in the last day|for me today|for me))?"
    r"|what (?:atlas|jarvis) did(?: today)?"
    r"|(?:show|open|show me|open up) (?:me )?(?:what (?:you|atlas|jarvis) did|what atlas did"
    r"|the what atlas did (?:list|panel)|your activity|what you(?:'ve| have) done)(?: today)?"
    r"|(?:show me |show |open )?the (?:what atlas did|activity) (?:list|panel|timeline)"
    r"|what (?:atlas|jarvis) did timeline)"
)


def parse_show(s: str) -> Optional[str]:
    """The panel a sentence asks to see, or None. Already lower-cased words."""
    t = re.sub(r"[.!?]+$", "", (s or "").strip().lower())
    t = re.sub(r"\s+(?:please|thanks|thank you)$", "", t)
    t = re.sub(r"^(?:please|can you|could you|atlas,?|jarvis,?|hey atlas,?)\s+", "", t)
    t = t.replace("\u2019", "'")
    if _DID.fullmatch(t):
        return "did"
    return None


def said_show(name: str) -> str:
    return SHOWS[name][1]

