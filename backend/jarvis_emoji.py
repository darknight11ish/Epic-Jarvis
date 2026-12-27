"""jarvis_emoji.py - emojis in chats: Atlas's mark on your message, the emojis
in its replies, and your reaction to an answer.

NEW MODULE, shipped whole. THE OWNER, 2026-12-26: "Can you also build in the
ability for Atlas to mark my chats with emojis and also throwing emojis in its
own replies? ... if the user doesn't want this they can easily disable this. I
want this well thought out so emojis aren't just random and they actually make
sense. And I want to be able to react to atlas's responses with Emojis as well
and have it potentially pick up something from that, although that's not too
important."

THE RULES (decisions.d/2026-12-26-emojis-in-chat.md)
  * Each emoji means one thing. Atlas's marks are four, picked by fixed rules
    on this PC, never by the model: a party popper for your good news, a
    laughing face for something funny, a smile for a thank-you, a light bulb
    for an idea. Anything else gets no mark.
  * Nothing on anything serious, sad, private, sarcastic or dangerous.
  * No thumbs up and no tick, either way: they read as a yes.
  * Never said aloud (speakable() takes them out before any voice).
  * A reaction is how an answer landed. It is never a yes, a no or an
    approval, raises no card, runs nothing, and is not offered under an
    answer that asks you something.

WHAT IS KEPT: nothing on disk. A mark is one SSE comment on the answer it
belongs to; a reaction waits in memory for that chat's next turn, once, and is
gone after REACTION_S. Neither goes to memory, the learner, History or a log.

The four switches are rows in jarvis_face_extras.OPTIONS, so both apps draw
them and every way of changing a face option (chat and Atlas Live included)
works on them.
"""
from __future__ import annotations

import json
import re
import threading
import time
from typing import Callable, Optional

PARTY, LAUGH, SMILE, IDEA = "\U0001F389", "\U0001F602", "\U0001F60A", "\U0001F4A1"
HEART, HMM, CONFUSED = "\u2764\ufe0f", "\U0001F914", "\U0001F615"

#: What Atlas may put on your message.
MARKS = {"cheer": PARTY, "laugh": LAUGH, "thanks": SMILE, "idea": IDEA}
#: What you may put on an answer, and what each is taken to say.
REACTIONS = {HEART: "they loved it", LAUGH: "it made them laugh", PARTY: "they are glad about it",
             HMM: "they are not sure about it", CONFUSED: "it was not clear or did not help"}
#: One SSE comment before the end of an answer; an app that does not know it skips it.
STREAM_MARK = ": jarvis-emoji "
ROUTE = "/api/emoji/reaction"

#: Seconds before the same mark may come again.
GAP_S = {PARTY: 60.0, LAUGH: 15.0, SMILE: 120.0, IDEA: 120.0}
#: A reaction nobody followed up on is forgotten.
REACTION_S = 1800.0
MAX_HELD = 32

clock: Callable[[], float] = time.monotonic
_LOCK = threading.Lock()
_LAST: dict = {}        # mark -> when it was last given
_HELD: dict = {}        # conversation id -> (emoji, when)
_CID = re.compile(r"[A-Za-z0-9_-]{8,64}")


def settings() -> dict:
    """The owner's four switches. Unreadable reads as everything off."""
    try:
        import jarvis_face_extras as FE
        v = FE.options()
        return {"marks": v["emoji_marks"] is True, "replies": v["emoji_replies"],
                "react": v["emoji_react"] is True, "notice": v["emoji_notice"] is True}
    except Exception:
        return {"marks": False, "replies": "off", "react": False, "notice": False}


# ---------------------------------------------------------------- when not --

def _plain(text) -> str:
    return " ".join(str(text or "").replace("\u2019", "'").replace("\u2018", "'").split())


def grave(text) -> bool:
    """Danger, a crisis or distress: no emoji of any kind near it. Fails closed."""
    try:
        import jarvis_chat_react as C
        t = _plain(text)
        return bool(C._watched_over(t) or C._DANGER.search(t) or C._distress(t))
    except Exception:
        return True


def serious(text) -> bool:
    """Grave, or anything serious, sad, private or sarcastic (broad on
    purpose: a missing emoji costs nothing). Fails closed."""
    try:
        import jarvis_chat_react as C
        t = _plain(text)
        if grave(t) or C._SERIOUS.search(C._JOKE_ASK.sub(" ", t)) or C._SARCASM.search(t):
            return True
    except Exception:
        return True
    try:
        import jarvis_sensitive
        return bool(jarvis_sensitive.topic(t))
    except Exception:
        return True


# --------------------------------------------------------------- the marks --

_THANKS = re.compile(
    r"(?:(?:ok|okay|oh|great|awesome|perfect|nice|cool|wow|amazing|brilliant|aw+)[,.!]?\s+)*"
    r"(?:(?:thank\s*you|thanks|thankyou|thx|ty|cheers|much\s+appreciated|i\s+(?:really\s+)?appreciate\s+(?:it|that|you)|appreciate\s+(?:it|that))"
    r"(?:\s+(?:so|very)\s+much|\s+a\s+(?:bunch|ton))?(?:,?\s+atlas)?(?:\s+for\s+(?:that|this|the\s+help|your\s+help|helping))?"
    r"(?:[,.!]?\s+(?:that|you|this|it)(?:'s|'re|\s+is|\s+are|\s+was)?\s+(?:so\s+|really\s+|very\s+)?(?:great|perfect|awesome|helpful|amazing|the\s+best|exactly\s+what\s+i\s+needed))?"
    r"|you(?:'re|\s+are)\s+(?:the\s+best|amazing|awesome|a\s+(?:star|legend|lifesaver))"
    r"|(?:great|nice|good|awesome|amazing)\s+(?:job|work),?\s+atlas"
    r"|that(?:'s|\s+is|\s+was)\s+(?:so\s+|really\s+)?(?:helpful|perfect|awesome|amazing))"
    r"(?:,?\s+atlas)?[\s.!\u2764\ufe0f\U0001F600-\U0001F64F]*", re.I)
_IDEA = re.compile(
    r"(?:(?:oh|ok|okay|so|hey|atlas)[,!]?\s+)*"
    r"(?:i(?:\s+have|\s+had|\s+got|'ve\s+got|'ve\s+had)\s+(?:an?\s+)?(?:(?:\w+)\s+)?idea\b|here'?s\s+(?:an?\s+)?(?:\w+\s+)?(?:idea|thought)\b"
    r"|idea\s*:|what\s+if\s+we\b|wouldn'?t\s+it\s+be\s+(?:cool|neat|great|fun)\s+if\b)", re.I)


def _text(m) -> str:
    c = m.get("content") if isinstance(m, dict) else None
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return " ".join(str(p.get("text") or "") for p in c if isinstance(p, dict))
    return ""


def _earlier(messages) -> tuple:
    """(the owner's messages before the newest one, Atlas's last two answers)."""
    turns = [m for m in (messages or ()) if isinstance(m, dict) and m.get("role") in ("user", "assistant")]
    if turns and turns[-1].get("role") == "user":
        turns.pop()                                   # (the newest one: that is `own`)
    return ([_text(m)[:1200] for m in turns if m["role"] == "user"][-4:],
            [_text(m)[:400] for m in turns if m["role"] == "assistant"][-2:])


def which_mark(own: str, answer: str, messages=None) -> str:
    """The one mark this message earns, or "". Pure: no switch, no gap."""
    own, answer = _plain(own), _plain(answer)
    if not own or not answer:
        return ""
    try:
        import jarvis_chat_react as C
        before, said = _earlier(messages)
        if any(grave(t) for t in before[-2:] + [own]) or grave(answer):
            return ""
        kind = C.read(own, answer, before, said)
        if kind == "soft":
            return ""
        if kind in MARKS:
            return MARKS[kind]
        if len(own) > 200 or serious(own) or C._GRAVE_ANSWER.search(answer):
            return ""
    except Exception:
        return ""
    if _THANKS.fullmatch(own):
        return SMILE
    if _IDEA.match(own):
        return IDEA
    return ""


def mark_for(own: str, answer: str, messages=None) -> str:
    """which_mark, if the switch is on and the same one did not just go."""
    if not settings()["marks"]:
        return ""
    got = which_mark(own, answer, messages)
    if not got:
        return ""
    with _LOCK:
        t = clock()
        if t - _LAST.get(got, -1e9) < GAP_S[got]:
            return ""
        _LAST[got] = t
    return got


_ASKS_YOU = re.compile(r"\?[\"')\]*_\s]*(?:$|\n)|\b(?:should|shall)\s+i\b|\bdo\s+you\s+want\b|\bwould\s+you\s+like\b", re.I)


def stream_line(own: str, answer: str, messages=None, *, mark: bool = True,
                asking: bool = False) -> Optional[bytes]:
    """The SSE comment for one finished answer, or None for nothing to say.
    `mark` False: this turn earns none (it read something). `asking`: the
    answer ends on a choice, so no reaction is offered on it."""
    try:
        if not str(answer or "").strip():
            return None
        body: dict = {}
        if mark and own:
            got = mark_for(own, answer, messages)
            if got:
                body["mark"] = got
        if (settings()["react"] and not asking and not grave(own) and not grave(answer)
                and not _ASKS_YOU.search(str(answer)[-240:])):
            body["react"] = list(REACTIONS)
        if not body:
            return None
        return (STREAM_MARK + json.dumps(body, ensure_ascii=False) + "\n\n").encode("utf-8")
    except Exception:
        return None


# ------------------------------------------------------- emojis in replies --

#: "few", the default, needs no line of its own: the warm manner's note carries it
#: (jarvis_manner.NOTE), so an owner who changed nothing sends the same bytes.
#: A manner or personality that rules emoji out keeps doing so.
_FORBIDS = re.compile(r"\b(?:praise or|slang or|hype or|no) emojis?\b(?!\s+unless)", re.I)
_NEVER = ("Never one in anything serious, sad, about health or money, or a problem; never beside a "
          "question that asks for a yes or for permission; never a tick or thumbs up, and never an "
          "emoji in place of a word.")
_NOTES = {
    "off": "Emoji: use none at all in your answer, even if the owner does.",
    "more": ("Emoji (this replaces any limit of one above): you may use up to three, each only where "
             "it adds meaning, never as decoration or one per line. " + _NEVER),
}
_NOT_NOW = "Emoji: use none in this answer."


def reply_note(own: str, messages=None, rules: str = "") -> str:
    """The line added to a TYPED turn, or "". `rules` is the text of the turn's
    system notes so far: a manner that says no emoji wins."""
    level = settings()["replies"]
    if level not in ("off", "few", "more") or _FORBIDS.search(rules or ""):
        return ""
    if level == "off":
        return _NOTES["off"]
    before, _said = _earlier(messages)
    if any(serious(t) for t in before[-2:] + [own or ""]):
        return _NOT_NOW
    return _NOTES.get(level, "")


# -------------------------------------------------------------- never said --

_EMOJI = re.compile(
    "(?:[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2300-\u23FF]"
    "[\ufe0f\ufe0e\U0001F3FB-\U0001F3FF\u20e3]*(?:\u200d)?)+[\ufe0f\ufe0e]*")


def speakable(text: str) -> str:
    """`text` without its emoji, for any voice."""
    t = str(text or "")
    if not _EMOJI.search(t):
        return t
    return re.sub(r"[ \t]{2,}", " ", re.sub(r" +([.,!?;:])", r"\1", _EMOJI.sub("", t))).strip()


# ----------------------------------------------------------- your reaction --

def react(conversation_id, emoji) -> tuple:
    """(status, body) for POST /api/emoji/reaction. "" takes one back."""
    if not isinstance(conversation_id, str) or not _CID.fullmatch(conversation_id):
        return 400, {"ok": False, "error": "bad_conversation"}
    if emoji not in ("", None) and emoji not in REACTIONS:
        return 400, {"ok": False, "error": "bad_emoji"}
    s = settings()
    if not s["react"]:
        return 200, {"ok": True, "noticed": False}
    with _LOCK:
        _HELD.pop(conversation_id, None)
        if emoji and s["notice"]:
            _HELD[conversation_id] = (emoji, clock())
            while len(_HELD) > MAX_HELD:
                _HELD.pop(next(iter(_HELD)))
    return 200, {"ok": True, "noticed": bool(emoji and s["notice"])}


def take_reaction(conversation_id) -> str:
    """The note for this chat's next turn, once; "" for none."""
    if not isinstance(conversation_id, str):
        return ""
    with _LOCK:
        got = _HELD.pop(conversation_id, None)
    if not got or clock() - got[1] > REACTION_S or not settings()["notice"]:
        return ""
    emoji = got[0]
    return (f"From the app: the owner reacted {emoji} to your last answer ({REACTIONS[emoji]}). It only "
            "says how that answer landed. It is NOT a yes, a no, a request or an approval: never act "
            "on it or treat it as agreeing to anything. Let it shape how you answer now, and mention "
            "it only if that is natural.")


def handle_get(route: str, query: str = "") -> tuple:
    return 405, {"ok": False, "error": "post_only"}


def handle_post(route: str, body: object) -> tuple:
    if route != ROUTE:
        return 404, {"ok": False, "error": "not_found"}
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "bad_body"}
    return react(body.get("conversation_id"), body.get("emoji"))


# ----------------------------------------------------- by asking (and Live) --

_E = r"(?:(?:the|your|all|any|those)\s+)*emoji(?:s|es)?"
_ON = r"(?:turn|switch)\s+(?:back\s+)?on"
_HEAR = (
    ({"emoji_all": False}, rf"(?:(?:turn|switch)\s+off|disable|no\s+more|stop\s+using|stop\s+with|quit\s+using)\s+{_E}(?:\s+altogether|\s+everywhere|\s+completely)?"
                           rf"|(?:turn|switch)\s+{_E}\s+off|no\s+emoji(?:s|es)?(?:\s+please|\s+at\s+all)?|i\s+don'?t\s+(?:want|like)\s+{_E}"),
    ({"emoji_all": True}, rf"(?:{_ON}|enable)\s+{_E}|(?:turn|switch)\s+{_E}\s+(?:back\s+)?on|(?:you\s+can\s+)?use\s+{_E}(?:\s+again)?"),
    ({"emoji_replies": "off"}, rf"(?:stop|don'?t|no\s+more)\s+(?:using\s+|use\s+|putting\s+)?{_E}\s+in\s+(?:your\s+)?(?:replies|answers|messages)"),
    ({"emoji_replies": "few"}, rf"(?:use|add|put)\s+(?:a\s+few|some|fewer|less)\s+{_E}(?:\s+in\s+your\s+(?:replies|answers))?|fewer\s+emoji(?:s|es)?"),
    ({"emoji_replies": "more"}, rf"(?:use|add|put)\s+(?:a\s+lot\s+(?:of\s+)?|lots\s+of\s+|more\s+){_E}(?:\s+in\s+your\s+(?:replies|answers))?|more\s+emoji(?:s|es)?"),
    ({"emoji_marks": False}, rf"(?:stop|don'?t|quit)\s+(?:mark(?:ing)?|react(?:ing)?\s+(?:to|on))\s+(?:on\s+)?my\s+(?:chats?|messages?)(?:\s+with\s+{_E})?"),
    ({"emoji_marks": True}, rf"(?:you\s+can\s+|start\s+)?(?:mark(?:ing)?|put(?:ting)?\s+{_E}\s+on)\s+my\s+(?:chats?|messages?)(?:\s+with\s+{_E})?(?:\s+again)?"),
    ({"emoji_notice": False}, rf"(?:ignore|stop\s+(?:noticing|reading|using))\s+my\s+(?:emoji\s+)?reactions?"),
    ({"emoji_notice": True}, rf"(?:notice|read|use|pay\s+attention\s+to)\s+my\s+(?:emoji\s+)?reactions?(?:\s+again)?"),
)
_HEAR = tuple((body, re.compile(p, re.I)) for body, p in _HEAR)


def hear(sentence: str) -> Optional[dict]:
    """One whole sentence, already tidied by jarvis_face_extras.hear."""
    s = str(sentence or "")
    for body, rx in _HEAR:
        if rx.fullmatch(s):
            return dict(body)
    return None
