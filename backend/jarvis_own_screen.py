"""jarvis_own_screen.py - "close that", "go back", "scroll down", "type hello",
"press History": the owner drives Atlas's OWN screens by voice or chat.

NEW MODULE, shipped whole (no patch of its own). jarvis_quick.py (already
SHIPPED) is the only reader of these sentences; this file says which one was
said. The apps do the doing (desktop: screen-control.js; phone: ScreenControl.kt).

THE OWNER'S REQUEST (2026-12-30): using Atlas Live, have Atlas open or close
menus, type things in and move around the screen inside Atlas itself. He chose
"All of it": close and go back, scroll, type into the box he is on, and press
ordinary buttons. Approval cards stay tap-only.

THE SAFETY SHAPE
  * Only the owner's own typed or spoken words reach this (the fast path). No
    model tool, no route of its own, nothing a web page, email, note or model
    answer can call (jarvis_answer_buttons drops an option that reads as one).
  * Only Atlas's own windows. The answer names an action; the app that heard
    the words performs it on its own screens and nowhere else.
  * THE ALLOW-LIST IS IN THE APPS: tabs, fold-out headings and a handful of
    controls marked as ordinary; and only marked text boxes. An approval card,
    a fingerprint prompt, a setting and a password box are not marked, so
    there is nothing to press or type into. PRESS_NEVER below is a second
    fence that also gives a plain reason.
  * Typing puts words in the box. Nothing is ever submitted.
  * A private chat gets close, back and scroll only.
  * The apps refuse all of it while the live link to the PC is stale.
"""

from __future__ import annotations

import re
from typing import Optional

#: The actions a private chat may use.
QUIET = ("close", "back", "scroll")

#: The longest text "type ..." puts in a box. It rides in a header.
MAX_TEXT = 300

#: The longest name "press ..." may carry.
MAX_NAME = 40

_LEAD = re.compile(
    r"^\s*(?:(?:hey|ok|okay)\s+)?(?:atlas[,:!]?\s+)?(?:please[,]?\s+)?"
    r"(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?", re.I)
_TAIL = re.compile(r"(?:[,]?\s+please)?\s*[.!?]*\s*$", re.I)

_THING = r"(?:menu|window|panel|popup|pop-up|drawer|dialog|screen|page|list|box)"
_CLOSE = re.compile(
    r"(?:close|dismiss)\s+(?:that|this|it|(?:that|this|the|the current)\s+" + _THING
    + r"|(?:the\s+)?(?P<name>settings|brain|story desk)(?:\s+(?:window|screen))?)")
_BACK = re.compile(
    r"(?:go|take me)\s+back(?:\s+(?:a|one)\s+(?:page|screen|step|tab))?"
    r"|back\s+(?:a|one)\s+(?:page|screen|step)"
    r"|(?:go\s+to\s+)?(?:the\s+)?previous\s+(?:page|screen|tab)")
_SCROLL = re.compile(
    r"(?:scroll(?:\s+back)?|page)\s+(?P<dir>up|down)(?:\s+(?:a\s+(?:bit|little|lot)|more|again))?"
    r"|(?:scroll|go|jump)\s+(?:back\s+)?to\s+the\s+(?P<end>top|bottom)"
    r"(?:\s+of\s+(?:the|this)\s+(?:page|screen|list|window))?")
_PRESS = re.compile(
    r"(?P<verb>press|click|tap)(?:\s+on)?\s+(?P<the>the\s+)?(?P<name>.+?)"
    r"(?P<noun>\s+(?:button|tab|key))?"
    r"|(?:switch|go)\s+to\s+the\s+(?P<tab>.+?)\s+tab")

#: Words that are never pressed for the owner, whatever an app might mark.
PRESS_NEVER = re.compile(
    r"\b(?:approve|approval|approvals? card|deny|allow|accept|reject|decline|confirm|yes|no|ok|okay|"
    r"send|submit|post|publish|delete|remove|erase|clear|forget|wipe|pay|buy|purchase|order|"
    r"spend|install|uninstall|update|pair|unpair|sign|log ?in|log ?out|password|passcode|key|"
    r"token|secret|pin|turn (?:on|off)|enable|disable|unlock|fingerprint|windows hello|save|"
    r"restart|shut ?down|revoke|reset|grant|trust)\b", re.I)

_TYPE = re.compile(
    r"type(?:\s+(?P<mode>in|out|this|the words?))?(?P<colon>\s*[:,])?\s+(?P<text>.+)",
    re.I | re.S)
#: "type of dog is that?", "type up my notes" are not orders to type.
_NOT_TEXT = re.compile(
    r"(?:of|a|an|me|up|something|some|it|that|this|for|in the)\b|(?:1|2|one|two)\s+diabetes\b", re.I)
#: A bare "type X" that reads as a question or a programming term is a
#: question for the model, not words to type. "type this: ..." always types.
_ASKS = re.compile(
    r"\?\s*$|,\s*(?:how|what|why|can|could|does|is)\b"
    r"|^(?:error|errors|casting|cast|hints?|checking|checker|safety|system|annotations?|"
    r"inference|conversion|coercion|mismatch|definitions?|guards?|parameters?|aliases|"
    r"script|[abo]|ab|[12])\b", re.I)
#: A bare "press X" (no "the", "button" or "tab") is at most three plain words,
#: so "press release about our project" is not an order.
_PHRASE = re.compile(
    r"\b(?:about|on|for|of|in|to|from|with|and|or|is|are|was)\b"
    r"|^(?:release|releases|conference|coverage|kit|office|secretary|freedom|through|"
    r"bait|rate|farm)\b")
_INTO = re.compile(
    r"\s+(?:in|into)\s+(?:the|this|that)\s+(?:box|field|search box|chat box|text box|message box)$",
    re.I)


def _core(text) -> str:
    s = str(text or "")
    s = s.replace("’", "'")
    return _LEAD.sub("", s, count=1).strip()


def parse_type(text) -> Optional[str]:
    """The words of "type ..." exactly as given, or None."""
    m = _TYPE.fullmatch(_core(text))
    if not m:
        return None
    words = m.group("text").strip()
    if not (m.group("mode") or m.group("colon")) and (
            _NOT_TEXT.match(words) or _ASKS.search(words)):
        return None
    if words.endswith(".") and not words.endswith(".."):
        words = words[:-1].rstrip()          # speech-to-text adds the full stop
    words = _INTO.sub("", words).strip()
    if len(words) > 1 and words[0] == words[-1] and words[0] in "\"'":
        words = words[1:-1].strip()
    words = "".join(c for c in " ".join(words.split()) if c.isprintable())
    return words or None


def parse(text) -> Optional[dict]:
    """{"action": ...} for a whole sentence that drives the screen, else None."""
    words = parse_type(text)
    if words is not None:
        return {"action": "type", "text": words}
    s = _TAIL.sub("", _core(text)).lower()
    s = " ".join(s.split())
    if not s or len(s) > 80:
        return None
    m = _CLOSE.fullmatch(s)
    if m:
        out = {"action": "close"}
        if m.group("name"):
            out["name"] = m.group("name")
        return out
    if _BACK.fullmatch(s):
        return {"action": "back"}
    m = _SCROLL.fullmatch(s)
    if m:
        return {"action": "scroll", "dir": m.group("dir") or m.group("end")}
    m = _PRESS.fullmatch(s)
    if m:
        name = (m.group("tab") or m.group("name") or "").strip(" \"'")
        if m.group("tab") is None:
            # "tap water" is not an order: "tap" needs "the" or a noun.
            if m.group("verb") == "tap" and not (m.group("the") or m.group("noun")):
                return None
            if not (m.group("the") or m.group("noun")) and (
                    len(name.split()) > 3 or _PHRASE.search(name)):
                return None
        if (not name or len(name) > MAX_NAME or len(name.split()) > 5
                or name in ("play", "pause", "skip")     # music words, not buttons
                or name.split()[0] in ("me", "it", "that", "this")):
            return None
        return {"action": "press", "name": name}
    return None


def answer(found: dict, *, private: bool = False) -> tuple:
    """(what to say, the actions for the app). No actions means refused."""
    action = found.get("action")
    if private and action not in QUIET:
        return ("In a private chat I only close, go back and scroll. Nothing was "
                "typed or pressed.", [])
    if action == "close":
        name = found.get("name")
        return (f"Closing {name}." if name else "Closing that.", [dict(found)])
    if action == "back":
        return ("Going back.", [dict(found)])
    if action == "scroll":
        where = found.get("dir")
        said = f"Scrolling {where}." if where in ("up", "down") else f"Going to the {where}."
        return (said, [dict(found)])
    if action == "type":
        words = found.get("text") or ""
        if len(words) > MAX_TEXT:
            return (f"That is too long to type for you (over {MAX_TEXT} letters). "
                    "Nothing was typed.", [])
        return ("Typing that into the box you're on. I won't send it.", [dict(found)])
    if action == "press":
        name = found.get("name") or ""
        if PRESS_NEVER.search(name):
            return ("I never press that one for you: approving, sending, deleting, "
                    "paying, installing, pairing and safety switches are yours to tap. "
                    "Nothing was pressed.", [])
        return (f"Pressing \"{name}\", if it is an ordinary button on this screen.",
                [dict(found)])
    return ("I did not understand that screen command. Nothing was changed.", [])
