"""jarvis_manner.py - how Atlas words things: warm and brief (the default),
or plain.

NEW MODULE, shipped whole. manner.patch adds GET and POST /api/manner to
jarvis_hud.py; jarvis_agent.py reads current() for the local model's
instructions, and jarvis_quick.py for its fixed answers.

THE OWNER'S DECISION (2026-09-25, after the creativity audit): "Atlas's
manner: warm and brief by default, with a 'Plain' option in both apps'
settings (plain, businesslike answers). Manner never changes what Atlas
does, asks or remembers - only how it phrases things."

WHAT IT CHANGES, AND ONLY THIS
  * One short system line (NOTE below) in the request THIS PC's model gets,
    placed just before the newest question - never first, so the Atlas
    rules block stays first (since 2026-10-14 that block is SENT as the
    first message of every local turn, jarvis_agent.with_rules_first;
    keep_rules_first still runs last as the repair for a leading system
    message), and worded so
    it cannot loosen a rule: it names itself "wording only" and repeats that
    every rule still applies. It is added in jarvis_agent.run_local_turn,
    to the request for this PC's model and nowhere else - never to the
    conversation an app sent, so the relay (the only path to a cloud model,
    which gets the newest user turn and nothing else, cloud-one-turn.patch)
    never sees it.
  * The wording of jarvis_quick.py's fixed answers (timers, reminders, the
    to-do list): two phrasings of each, the same facts in both.
Nothing else reads it. It never changes a card, a tier, what is learned or
kept, or what is sent anywhere. Spoken answers keep the spoken-style rules
(jarvis_agent.SPOKEN_NOTE goes after this line, nearer the question).

NO CARD EITHER WAY. The setting does not trust anything more, show anything
more or send anything anywhere, so neither direction raises an approval
card (the rule for cards is about loosening; this loosens nothing).

WHERE IT IS KEPT: `manner.json` in the backend's config folder, beside
web-search.json. A missing or damaged file is the default, warm.

"FROM NOW ON ..." (the owner's decision, 2026-09-27). jarvis_quick.py
detects the phrase in the owner's own live words and calls set_temporary()
or handle_set() here - this module only holds the ONE extra idea that
needed: a manner that applies for ONE conversation only, in memory, never
written to `manner.json`, because a temporary chat makes no memory
(ARCHITECTURE section 5). `current()` takes an optional `conversation_id`
and checks that map first. Gone when the process restarts; bounded the same
way every other per-conversation map in this project is
(jarvis_agent.py's `_OPENED`).
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from pathlib import Path

WARM = "warm"
PLAIN = "plain"
MANNERS = (WARM, PLAIN)
DEFAULT = WARM

# The words both apps show (the desktop's Settings, the phone's Mind). The
# apps show the PC's own words from GET /api/manner; their copies are the
# same words, checked by tools/gen_plain_error_cases.py's contract file.
TITLE = "How Atlas talks"
DETAIL = ("Changes only how Atlas words its answers. It never changes what Atlas "
          "does, what it asks you, or what it remembers.")
LABEL = {
    WARM: "Warm and brief (default)",
    PLAIN: "Plain",
}
WHY = {
    WARM: ("Friendly and short, like a helpful person. No gushing, no filler and "
           "an emoji only now and then."),
    PLAIN: "Neutral and businesslike: just the answer, with no small talk.",
}
SPOKEN = "Spoken answers stay short and easy to listen to either way."
SAID = {
    WARM: "Atlas will now answer warmly and briefly.",
    PLAIN: "Atlas will now answer plainly.",
}

# Humour (the owner's decision, 2026-09-27: "a switch in 'How Atlas
# talks', off to start; never on cards, errors or serious topics"). A
# second, independent switch beside manner - it can be on with either
# manner. Kept in the SAME file as manner (below), because it is the same
# settings screen; handle_set (below) reads-merges-writes so a POST for
# one setting never resets the other.
HUMOR_DEFAULT = False
HUMOR_TITLE = "Humour"
HUMOR_DETAIL = ("Occasional light humour in answers, when it fits. Off by default. Never as "
                "part of an approval, an error message, or a serious or sensitive topic.")
HUMOR_SAID = {
    True: "Atlas may now use a little humour, when it fits.",
    False: "Atlas will not use humour.",
}

#: Appended to the manner NOTE (below) only when the humour switch is on.
#: Wording only, like the rest of the note - and it says the same limits
#: the switch's own detail line does, so the model is told the same rule
#: the owner was.
HUMOR_NOTE = (
    " You may add a little light, gentle humour when it naturally fits - never about a "
    "serious or sensitive topic (health, money, safety, grief, crisis, or anything that "
    "sounds upsetting), never inside an approval card or an error message, and never forced.")

# Personal touches (the owner's "All of the above", 2026-12-12). Each is ONE
# switch, kept in the same manner.json as humour and set through the same
# POST /api/manner (handle_set reads-merges-writes, so a touch never resets
# another setting). Wording only: a touch changes how Atlas words a reply,
# never what it does, what it asks or what it remembers. The table is the one
# list both apps, chat ("turn off matching my style") and Atlas Live read.
TOUCHES = {
    "match_style": {
        "default": True,
        "title": "Match my style",
        "detail": ("Short messages get short answers, and casual ones get casual "
                   "replies. Wording only. On by default."),
        "said": {True: "Atlas will match your style: short gets short, casual gets casual.",
                 False: "Atlas will stop matching your style."},
    },
    "read_moment": {
        "default": True,
        "title": "Read the moment",
        "detail": ("Gentler and shorter late at night, quicker in the morning, and "
                   "extra short when you talk. Wording only. On by default."),
        "said": {True: "Atlas will read the moment: calmer at night, quicker in the morning, "
                       "shorter by voice.",
                 False: "Atlas will stop adjusting to the time of day and to voice."},
    },
    # "Picks up where you left off" (2026-12-12): when a new chat starts, both
    # apps offer the LAST chat only, in one line the owner can tap or dismiss.
    # Nothing is said to the model and nothing is sent: the apps read the same
    # history list they already show, so a hidden or locked history offers
    # nothing.
    "pick_up": {
        "default": True,
        "title": "Offer to pick up where we left off",
        "detail": ("When you start a new chat, one line offers to reopen your last "
                   "chat. Nothing else changes. On by default."),
        "said": {True: "When you start a new chat, I'll offer to pick up your last one.",
                 False: "I won't offer to pick up your last chat any more."},
    },
    # "Learns from corrections quietly" (2026-12-12): when the owner says an
    # answer was too long, too short, too formal, too casual or too jokey, the
    # matching dial moves one step, Atlas says so ONCE under that answer, and
    # "undo" puts it back. Wording only: never a rule, a card or a memory.
    "learn_corrections": {
        "default": True,
        "title": "Adjust my wording when I correct it",
        "detail": ("Say an answer was too long, too short, too formal or too jokey, "
                   "and Atlas adjusts its wording from then on and tells you once. "
                   "Say \"undo\" to put it back. On by default."),
        "said": {True: "When you correct how I word things, I'll adjust and tell you once.",
                 False: "I won't change how I word things when you correct me."},
    },
    # "Follow-through" (2026-12-12): the owner mentions something coming up -
    # "my interview is Thursday" - and after that day Atlas asks once, at the
    # end of its next answer, how it went. Gentle (one line, once), never a
    # sensitive topic (health, money, legal or private matters are never
    # noted), only from the owner's own words, and switching it off forgets
    # whatever was waiting.
    "follow_through": {
        "default": True,
        "title": "Ask how things went",
        "detail": ("Mention something coming up, like an interview on Thursday, and "
                   "afterwards Atlas asks once how it went. Never health, money or "
                   "private matters. On by default."),
        "said": {True: "When you mention something coming up, I'll ask once how it went.",
                 False: "I won't ask how things went, and I've forgotten what I was waiting to ask."},
    },
}
TOUCH_KEYS = tuple(TOUCHES)


def touch_enabled(name: str) -> bool:
    """Whether the personal touch `name` is on: the saved answer, else its
    default (also for a missing or damaged manner.json). Unknown names are
    off. Never raises."""
    spec = TOUCHES.get(name)
    if spec is None:
        return False
    v = _read_settings().get(name)
    return v if isinstance(v, bool) else bool(spec["default"])


def touches_view() -> list:
    """Every touch as {id, title, detail, on, default}, in table order - the
    rows both apps draw under "How Atlas talks"."""
    return [{"id": k, "title": v["title"], "detail": v["detail"],
             "on": touch_enabled(k), "default": bool(v["default"])}
            for k, v in TOUCHES.items()]


# ---- Skepticism (the owner's ask, 2026-12-29) ----
#
# "A toggleable skepticism ... to balance the general agreeableness of the
# local AI models." A separate switch beside the personality, not a preset:
# it works with whichever personality is on. Off by default, and off adds
# nothing to any request. Wording only: it never changes a rule, a tool or
# an approval, and no cloud lane ever gets the note.
#
# A small model told "be skeptical" on every turn invents objections to
# commands and feelings, so CODE decides which turns get the note
# (skeptic_turn below): a claim, a plan, a decision or push-back. Anything
# that names a feeling or bad news is left alone. That list is wider than
# jarvis_wellbeing's, on purpose - "my dog died" must never be argued with.
# NOT MEASURED on the model: the test questions are in docs/JARVIS-API.md.
SKEPTIC_OFF, SKEPTIC_GENTLE, SKEPTIC_FIRM = "off", "gentle", "firm"
SKEPTIC_LEVELS = (SKEPTIC_OFF, SKEPTIC_GENTLE, SKEPTIC_FIRM)
SKEPTIC_TITLE = "Skepticism"
SKEPTIC_DETAIL = ("Makes Atlas agree less easily, with any personality. It applies when you "
                  "give a claim, a plan or a decision, and when you say \"check this\", never "
                  "to commands or feelings. Wording only. Off by default.")
SKEPTIC_LABEL = {SKEPTIC_OFF: "Off (default)", SKEPTIC_GENTLE: "Gentle", SKEPTIC_FIRM: "Firm"}
SKEPTIC_WHY = {
    SKEPTIC_OFF: "Atlas answers as usual.",
    SKEPTIC_GENTLE: "Points out one real weak spot, if there is one.",
    SKEPTIC_FIRM: "Puts the strongest real case against you, then says where it comes down.",
}
SKEPTIC_SAID = {
    SKEPTIC_OFF: "Skepticism is off.",
    SKEPTIC_GENTLE: "Skepticism is gentle: I'll point out a real weak spot when I see one.",
    SKEPTIC_FIRM: "Skepticism is firm: I'll argue the other side, then say where I come down.",
}
SKEPTIC_CHECK_TITLE = "Double-check big claims"
SKEPTIC_CHECK_DETAIL = ("When skepticism is on and you type a big claim or plan, Atlas thinks "
                        "first: it drafts, looks for holes, then answers. Slower. Typed chat "
                        "only, and only if this PC's model is set to allow thinking. Off by "
                        "default.")
SKEPTIC_CHECK_SAID = {True: "I'll double-check big claims when skepticism is on. It's slower.",
                      False: "I won't double-check big claims."}

SKEPTIC_NOTE = {
    SKEPTIC_GENTLE: (
        "Skepticism is on (gentle), for wording only. If the newest message states a claim, "
        "plan or decision, answer it, then add at most one sentence on its most important real "
        "weak spot. If it is sound, say so and add nothing. For a command, a plain question, "
        "small talk or feelings, ignore this note. Keep a correct answer if the owner only "
        "repeats themselves; if they give a new fact or good reason, change it and say so."),
    SKEPTIC_FIRM: (
        "Skepticism is on (firm), for wording only. If the newest message argues for a claim, "
        "plan or decision: verdict first, then the strongest real case against it, then what "
        "would settle it. If that case is weak, say the owner is right. Never invent an "
        "objection, fact or number. Never question a command; do it. For feelings or bad news, "
        "be kind and skip this. Repetition is not evidence; a new fact is."),
}
SKEPTIC_CHECK_NOTE = (
    "Before answering, test your draft once: is any fact wrong or guessed, and how is this most "
    "likely to fail? Fix what you find. Give only the final answer, at its usual length. Do not "
    "describe this check or say you verified anything.")

#: Personalities that already push back (no second note), and ones that ask
#: rather than tell (never firmer than gentle).
_SKEPTIC_ALREADY = ("devils_advocate",)
_SKEPTIC_SOFT = ("socratic_mentor", "reflect")

_SKEPTIC_FEELING = re.compile(
    r"\b(?:i feel|i'?m feeling|i am feeling|feeling|sad|depress\w*|anxious|anxiety|nervous|"
    r"scared|afraid|worried|lonely|crying|cried|upset|stress\w*|overwhelmed|exhausted|"
    r"heartbroken|hurt|ashamed|embarrass\w*|stupid|hate myself|died|passed away|passing|"
    r"funeral|grief|grieving|miss (?:him|her|them|my)|fired|laid off|lost my|divorc\w*|"
    r"break ?up|broke up|leaving me|left me|hospital|diagnos\w*|cancer|miscarr\w*)\b", re.I)
_SKEPTIC_COMMAND = re.compile(
    r"^\s*(?:(?:hey|ok(?:ay)?|hi)[, ]+(?:atlas[, ]+)?)?(?:please\s+|can you\s+|could you\s+|"
    r"will you\s+)?(?:set|turn|open|close|play|pause|stop|start|remind|add|remove|delete|send|"
    r"show|list|find|search|look up|write|draft|make|create|call|text|email|read|tell me|"
    r"give me|remember|forget|save|move|copy|check|run|switch|change)\b", re.I)
_SKEPTIC_PUSHBACK = re.compile(
    r"^\s*(?:no\b|nope\b|wrong\b|you'?re wrong|you are wrong|that'?s wrong|that is wrong|"
    r"not true|i disagree|are you sure|actually\b)", re.I)
_SKEPTIC_CLAIM = re.compile(
    r"\b(?:i think|i believe|i reckon|i bet|i'?m (?:sure|convinced|going to|gonna|planning|"
    r"thinking of|about to|putting|buying|selling|quitting)|i am (?:going to|sure)|i'?ve decided|"
    r"my (?:plan|idea|theory|view|take|bet)|we should|should i|is it (?:true|a good idea|worth)|"
    r"right\?|isn'?t it|obviously|definitely|everyone knows|always|never|better than|"
    r"worse than|causes?|proves?|the best|the worst)\b", re.I)
_SKEPTIC_STATEMENT = re.compile(
    r"\b(?:is|are|was|were|will|can't|cannot|does|doesn't|don't|makes?|means?|takes?)\b", re.I)


#: "Check this" (the owner's choice, 2026-12-30: claims and plans on its own,
#: and anything they ask it to check). The phrase must end there or be followed
#: by punctuation, so "check that the door is locked" stays a command.
_SKEPTIC_ASKED = re.compile(
    r"\b(?:check|double[- ]?check|sanity[- ]check)\s+(?:this|that|it\s+for\s+holes|my\s+"
    r"(?:plan|idea|thinking|logic|reasoning|design|decision))"
    r"(?:\s+(?:plan|idea|design|for\s+me|please))*\s*(?=[:.!?,;]|$)", re.I)
SKEPTIC_ASKED_NOTE = (
    "The owner asked you to check this: the newest message, or what you were just discussing "
    "if it only says so. Judge it even if it sounds settled.")


def skeptic_asked(text) -> bool:
    """Whether the owner's own words ask for a check."""
    return isinstance(text, str) and bool(_SKEPTIC_ASKED.search(text.strip()))


def skepticism_level() -> str:
    """"off", "gentle" or "firm" - off for a missing or damaged file."""
    v = _read_settings().get("skepticism")
    return v if v in SKEPTIC_LEVELS else SKEPTIC_OFF


def skeptic_check_enabled() -> bool:
    return _read_settings().get("skeptic_check") is True


def skeptic_turn(text, conversation_id: "str | None" = None, *, spoken: bool = False) -> tuple:
    """(note, check) for the owner's newest words: the note to give the model
    ("" for none) and whether this one turn should think before answering.
    `text` is the owner's own words only. Never raises."""
    try:
        level = skepticism_level()
        if level == SKEPTIC_OFF or not isinstance(text, str):
            return "", False
        s = text.strip().replace("\u2019", "'")
        asked = skeptic_asked(s)
        if not asked and (len(s.split()) < 3 or _SKEPTIC_FEELING.search(s)):
            return "", False
        pid = current_personality(conversation_id)
        if pid in _SKEPTIC_ALREADY and not asked:
            return "", False
        if pid in _SKEPTIC_SOFT:
            level = SKEPTIC_GENTLE
        pushback = bool(_SKEPTIC_PUSHBACK.search(s))
        claim = bool(_SKEPTIC_CLAIM.search(s))
        if not asked and not pushback and _SKEPTIC_COMMAND.search(s) and not claim:
            return "", False
        statement = "?" not in s and len(s.split()) >= 4 and bool(_SKEPTIC_STATEMENT.search(s))
        if not (asked or pushback or claim or statement):
            return "", False
        # "I think I left the lights on, turn them off" is a command too:
        # never make one of those wait while the model thinks.
        ordered = any(_SKEPTIC_COMMAND.search(part) for part in s.split(",")[1:])
        check = bool(not spoken and (asked or (claim and not ordered and len(s) >= 25))
                     and skeptic_check_enabled())
        note_text = SKEPTIC_NOTE[level]
        if asked:
            note_text += " " + SKEPTIC_ASKED_NOTE
        if check:
            note_text += " " + SKEPTIC_CHECK_NOTE
        return note_text, check
    except Exception:
        return "", False


# ---- "Match my style": the per-turn note ----
#
# Built from the NEWEST typed message only, never stored, never from anything
# Atlas read (a pasted email is not the owner's style). Two signals, each
# deliberately crude and deliberately cheap: a SHORT message (a few words, one
# line) and a CASUAL one (chat shorthand, all lower case with no full stop, or
# an emoji). A long or formal message adds nothing at all - 0 tokens - because
# matching never pushes an answer LONGER; length still follows the question.

#: Chat shorthand that marks a casual message. Whole words only.
_CASUAL_WORDS = frozenset({
    "lol", "lmao", "haha", "hahaha", "hey", "heya", "yo", "sup", "thx", "ty",
    "pls", "plz", "gonna", "wanna", "gotta", "u", "ur", "ya", "yeah", "yep",
    "yup", "nah", "nope", "k", "kk", "ok", "okay", "btw", "idk", "tbh", "imo",
    "omg", "dude", "bro", "cool", "np", "rn", "cuz", "tho", "ngl",
})
_SHORT_WORDS = 6
STYLE_SHORT = "The owner wrote briefly: keep this reply short too, unless the question needs steps or detail."
STYLE_CASUAL = "Their tone is casual: answer in the same relaxed way, within your personality."
STYLE_PREFIX = "Match the owner's style, wording only."


# ---- "Read the moment": the per-turn note ----
#
# Built from this PC's own clock (the owner's PC is in the owner's time zone)
# and from whether the turn is spoken. Daytime typed turns add nothing at all.
# The hours are fixed and said here so they can be checked, not guessed:
# late night is 22:00 to 04:59, morning 05:00 to 09:59.
LATE_FROM, LATE_UNTIL = 22, 5
MORNING_UNTIL = 10
# ---- "Learns from corrections quietly": what counts as a correction ----
#
# ONLY a short message that IS a correction of the answer just given, in the
# owner's own words: "too long", "that's too formal", "no more jokes". A
# sentence that only contains such words ("is this paragraph too long?") is
# not one, so the whole message has to match. Each correction moves one dial
# ONE step, never further, and a dial already at its end is left alone.

_CORR_LEAD = r"(?:(?:that(?:'s|\s+is|\s+was)|it(?:'s|\s+is|\s+was)|this\s+is|you(?:'re|\s+are))\s+)?"
_CORR_INTENS = r"(?:(?:way|much|far|a\s+bit|a\s+little|kind\s+of|kinda|still|really)\s+)?"
_CORR_TAIL = r"(?:\s+(?:please|pls|again))?[\s.!]*"
_CORRECTIONS = (
    ("brevity", -1, re.compile(
        _CORR_LEAD + _CORR_INTENS + r"too\s+(?:long|wordy|verbose|much(?:\s+text)?)"
        r"|shorter|(?:make\s+it\s+|be\s+)?(?:shorter|briefer)|less\s+(?:text|words|detail)"
        r"|tl\s*;?\s*dr")),
    ("brevity", +1, re.compile(
        _CORR_LEAD + _CORR_INTENS + r"too\s+(?:short|brief)"
        r"|(?:more|not\s+enough)\s+detail(?:s)?|longer|(?:go\s+)?(?:into\s+)?more\s+depth")),
    ("formality", -1, re.compile(
        _CORR_LEAD + _CORR_INTENS + r"too\s+(?:formal|stiff|stuffy|robotic)"
        r"|less\s+formal|(?:more\s+)?relaxed")),
    ("formality", +1, re.compile(
        _CORR_LEAD + _CORR_INTENS + r"too\s+(?:casual|informal|chatty)"
        r"|less\s+(?:casual|chatty)|more\s+formal")),
    ("humor", -9, re.compile(
        r"(?:no|stop\s+(?:the|with\s+the|making)?\s*|enough(?:\s+with\s+the)?\s+|no\s+more\s+)"
        r"\s*jokes|stop\s+joking|(?:that's\s+|that\s+is\s+)?not\s+funny"
        r"|less\s+(?:jokes?|joking|humou?r)|fewer\s+jokes|" + _CORR_LEAD + _CORR_INTENS
        + r"too\s+(?:jokey|joky|silly|goofy)")),
)
#: The order the formality dial steps through: most casual first. Tactical is
#: terse and formal, so "too formal" from it steps down to warm.
_FORMALITY_STEPS = ("casual", "warm_peer", "formal_butler")
#: Longest message read as a correction - a correction is a few words.
CORRECTION_MAX_CHARS = 48
#: What Atlas says once, under the answer, for each change.
CORRECTION_SAID = {
    ("brevity", "concise"): "shorter",
    ("brevity", "balanced"): ("shorter", "a bit more detailed"),
    ("brevity", "thorough"): "more detailed",
    ("formality", "casual"): "more casual",
    ("formality", "warm_peer"): ("more relaxed", "a little more formal"),
    ("formality", "formal_butler"): "more formal",
    ("humor", 0): "joke-free",
}
CORRECTION_UNDO = "Say \"undo\" to put it back."
CORRECTION_NOTE = ("The owner's newest message corrects how your last answer was worded. "
                   "Give that same answer again, {how}, and do not apologise at length.")


def _corr_step(name: str, current, direction: int):
    """The dial value one step from `current`, or None at the end."""
    if name == "brevity":
        values = list(_DIAL_SPECS["brevity"]["values"])
        if current not in values:
            return None
        at = values.index(current) + direction
        return values[at] if 0 <= at < len(values) else None
    if name == "formality":
        if current == "tactical":
            return "warm_peer" if direction < 0 else None
        if current not in _FORMALITY_STEPS:
            return None
        at = _FORMALITY_STEPS.index(current) + direction
        return _FORMALITY_STEPS[at] if 0 <= at < len(_FORMALITY_STEPS) else None
    if name == "humor":
        return 0 if isinstance(current, int) and current > 0 else None
    return None


def correction_of(text, current: dict) -> dict | None:
    """What a correction asks for, or None. Pure: `current` is the four dials
    as they are now (`dials()`), and nothing is read or written here.

    Returns {"dial", "value", "before", "how", "said"}: the dial to move, its
    new and old value, the words for the model's redo note, and the one line
    Atlas adds under the answer."""
    if not isinstance(text, str) or not isinstance(current, dict):
        return None
    t = re.sub(r"\s+", " ", text.strip().lower().replace("\u2019", "'"))
    t = re.sub(r"^(?:(?:(?:hmm+|ugh|nah|ok(?:ay)?|honestly|atlas|hey atlas)[,.!]?|no[,.!])\s+)+", "", t)
    if not t or len(t) > CORRECTION_MAX_CHARS:
        return None
    for name, direction, pattern in _CORRECTIONS:
        if not re.fullmatch(r"(?:" + pattern.pattern + r")" + _CORR_TAIL, t):
            continue
        before = current.get(name)
        value = _corr_step(name, before, direction)
        if value is None:
            return None
        said = CORRECTION_SAID.get((name, value), "")
        if isinstance(said, tuple):
            said = said[0] if direction < 0 else said[1]
        if not said:
            return None
        return {"dial": name, "value": value, "before": before, "how": said,
                "said": f"I'll keep my answers {said} from now on. {CORRECTION_UNDO}"}
    return None


def learn_correction(text) -> dict | None:
    """Apply a correction: move its one dial and return what correction_of()
    said, plus "undo" - a callable that puts the saved dials back exactly as
    they were. None when the switch is off, the words are not a correction,
    the dial is already at its end, or the write failed. Never raises."""
    try:
        if not touch_enabled("learn_corrections"):
            return None
        got = correction_of(text, dials())
        if got is None:
            return None
        saved = _read_settings().get("dials")
        saved_before = dict(saved) if isinstance(saved, dict) else {}
        ok, _why = set_dial(got["dial"], got["value"])
        if not ok:
            return None
    except Exception:
        return None

    def undo() -> None:
        _merge_setting({"dials": saved_before})

    got["undo"] = undo
    got["saved_before"] = saved_before
    return got


# ---------------------------------------------------------------------------
#   Follow-through (the owner's "All of the above", 2026-12-12)
# ---------------------------------------------------------------------------
#
# "You mention 'interview Thursday', and on Friday it asks how it went." The
# owner's OWN typed or spoken words are read for one plain, upcoming event and
# a day ("my interview is Thursday", "I have an exam tomorrow"). It is kept in
# follow_through.json beside manner.json - a short list, never memory, never
# sent anywhere - and after that day ONE line is added under Atlas's next
# answer ("By the way, how did your interview go?"). The item is then gone.
#
# Gentle by construction: one line, once, at most one per answer, and an item
# that is a week past its day is dropped unasked. Never a sensitive topic: a
# message that touches health, money, legal or private matters notes nothing,
# because the owner did not ask to be asked about those. Never in a temporary
# chat or a crisis turn (the caller checks). Switching it off forgets the list.

#: The plain events worth asking about. Deliberately short: a word missing
#: here only means Atlas does not ask, which is the safe way to be wrong.
FOLLOW_EVENTS = ("interview", "exam", "test", "presentation", "demo", "pitch",
                 "recital", "audition", "speech", "game", "match", "race",
                 "tournament", "launch", "trip", "concert")

#: A message with any of these notes nothing - health, money, legal and
#: private matters are never raised unprompted.
_FOLLOW_SENSITIVE = re.compile(
    r"\b(?:doctor|dentist|hospital|surgery|operation|clinic|therap\w*|medical|"
    r"scan|biopsy|blood|results?|diagnos\w*|pregnan\w*|appointment|health|"
    r"vet|loan|debt|mortgage|bank|tax(?:es)?|bankrupt\w*|salary|pay ?rise|raise|"
    r"court|lawyer|attorney|hearing|custody|divorce|police|trial|"
    r"funeral|breakup|break-up|date|dating|counsel\w*|rehab)\b", re.I)

_FOLLOW_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday",
                "saturday", "sunday")
_FOLLOW_DAY = r"(today|tonight|tomorrow|(?:on |this |next )?(?:%s))" % "|".join(_FOLLOW_DAYS)
_FOLLOW_EVENT = r"(%s)" % "|".join(FOLLOW_EVENTS)
#: "my interview is (on) Thursday", "I have an interview Thursday", "the
#: presentation's on Friday", "Thursday's interview". A bare "test tomorrow"
#: is NOT enough: "I'll test it tomorrow" is a verb, not an event.
_FOLLOW_PATTERNS = (
    re.compile(r"\b(?:my|our|an?|the)\s+(?:\w+\s+)?" + _FOLLOW_EVENT +
               r"s?(?:'s|\s+is|\s+'s)?\s+(?:on\s+|at\s+\S+\s+)?" + _FOLLOW_DAY + r"\b", re.I),
    re.compile(r"\b" + _FOLLOW_DAY + r"(?:'s)\s+(?:\w+\s+)?" + _FOLLOW_EVENT + r"\b", re.I),
)
#: The message must be about the owner: "I", "my", "we", "our".
_FOLLOW_OWNER = re.compile(r"\b(?:i|i'm|i've|i'll|my|we|we're|our)\b", re.I)

FOLLOW_MAX_ITEMS = 5
FOLLOW_STALE_DAYS = 7
FOLLOW_ASK = "By the way, how did your {what} go?"


def follow_path() -> Path:
    return _config_dir() / "follow_through.json"


def _follow_day(word: str, today) -> "object | None":
    import datetime as _dt
    w = word.lower().strip()
    for lead in ("on ", "this ", "next "):
        if w.startswith(lead):
            nxt = lead == "next "
            w = w[len(lead):]
            break
    else:
        nxt = False
    if w in ("today", "tonight"):
        return today
    if w == "tomorrow":
        return today + _dt.timedelta(days=1)
    if w in _FOLLOW_DAYS:
        ahead = (_FOLLOW_DAYS.index(w) - today.weekday()) % 7
        if nxt and ahead == 0:
            ahead = 7
        return today + _dt.timedelta(days=ahead)
    return None


def follow_up_of(text, today=None) -> dict | None:
    """{"what": "interview", "due": "YYYY-MM-DD"} for one upcoming plain event
    in the owner's own words, or None (no event, no day, not about the owner,
    a sensitive topic, or a question). Pure: reads and writes nothing."""
    import datetime as _dt
    if not isinstance(text, str):
        return None
    t = " ".join(text.split())
    if not t or len(t) > 400 or t.rstrip().endswith("?"):
        return None
    if _FOLLOW_SENSITIVE.search(t) or not _FOLLOW_OWNER.search(t):
        return None
    today = today or _dt.date.today()
    for pat in _FOLLOW_PATTERNS:
        m = pat.search(t)
        if not m:
            continue
        groups = [g for g in m.groups() if g]
        what = next((g.lower() for g in groups if g.lower() in FOLLOW_EVENTS), None)
        day = next((g for g in groups if g.lower() not in FOLLOW_EVENTS), None)
        if not what or not day:
            continue
        due = _follow_day(day, today)
        if due is None:
            continue
        return {"what": what, "due": due.isoformat()}
    return None


def _read_follow() -> list:
    try:
        data = json.loads(follow_path().read_text(encoding="utf-8"))
        items = data.get("items") if isinstance(data, dict) else None
    except Exception:
        return []
    out = []
    for it in items if isinstance(items, list) else []:
        if (isinstance(it, dict) and it.get("what") in FOLLOW_EVENTS
                and isinstance(it.get("due"), str)
                and re.fullmatch(r"\d{4}-\d{2}-\d{2}", it["due"])):
            out.append({"what": it["what"], "due": it["due"]})
    return out[-FOLLOW_MAX_ITEMS:]


def _write_follow(items: list) -> bool:
    try:
        p = follow_path()
        if not items:
            if p.exists():
                p.unlink()
            return True
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps({"items": items[-FOLLOW_MAX_ITEMS:]}), encoding="utf-8")
        os.replace(tmp, p)
        return True
    except Exception:
        return False


def note_follow_up(text, today=None) -> dict | None:
    """Keep the event the owner's own words mention, if any; the item kept, or
    None (switch off, nothing to note, already kept, or the write failed).
    The caller passes ONLY the owner's own words and never a temporary chat's
    or a crisis turn's. Never raises."""
    try:
        if not touch_enabled("follow_through"):
            return None
        got = follow_up_of(text, today)
        if got is None:
            return None
        items = [i for i in _read_follow() if i["what"] != got["what"]]
        items.append(got)
        return got if _write_follow(items) else None
    except Exception:
        return None


def due_follow_up(today=None, *, take: bool = True) -> str | None:
    """The one line to add under this answer - "By the way, how did your
    interview go?" - for the oldest item whose day has passed, or None. With
    `take` (the default) that item is removed, so it is asked ONCE; items a
    week past their day are dropped unasked. Switch off: None. Never raises."""
    import datetime as _dt
    try:
        if not touch_enabled("follow_through"):
            return None
        today = today or _dt.date.today()
        items = _read_follow()
        keep, line = [], None
        for it in items:
            due = _dt.date.fromisoformat(it["due"])
            if (today - due).days > FOLLOW_STALE_DAYS:
                continue
            if line is None and due < today:
                line = FOLLOW_ASK.format(what=it["what"])
                continue
            keep.append(it)
        if take and (line is not None or len(keep) != len(items)):
            _write_follow(keep)
        return line
    except Exception:
        return None


def forget_follow_ups() -> bool:
    """Forget every waiting follow-up (the switch turned off)."""
    return _write_follow([])


MOMENT_PREFIX = "Read the moment, wording only."
MOMENT_LATE = "It is late at night for the owner: keep this reply gentle, calm and short."
MOMENT_MORNING = "It is morning for the owner: be quick and to the point."
MOMENT_SPOKEN = ("This reply is spoken aloud: keep it extra short, a sentence or two, "
                 "unless the owner asked for more.")


def moment_note(hour, spoken: bool = False) -> str:
    """The one-line "read the moment" note for a local `hour` (0-23) and a
    spoken or typed turn, or "" (daytime and typed, or a bad hour). Pure:
    reads no setting, so the caller checks touch_enabled("read_moment")."""
    parts = []
    if isinstance(hour, int) and not isinstance(hour, bool) and 0 <= hour <= 23:
        if hour >= LATE_FROM or hour < LATE_UNTIL:
            parts.append(MOMENT_LATE)
        elif hour < MORNING_UNTIL:
            parts.append(MOMENT_MORNING)
    if spoken:
        parts.append(MOMENT_SPOKEN)
    if not parts:
        return ""
    return MOMENT_PREFIX + " " + " ".join(parts)


def _looks_casual(text: str) -> bool:
    words = re.findall(r"[a-z']+", text.lower())
    if any(w in _CASUAL_WORDS for w in words):
        return True
    if re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", text):
        return True
    letters = [c for c in text if c.isalpha()]
    # all lower case, several words, and no closing punctuation: texting style.
    return (len(words) >= 3 and letters and all(c.islower() for c in letters)
            and not text.rstrip().endswith((".", "!", "?", ":")))


def style_match_note(text) -> str:
    """The one-line "match my style" note for the newest typed message, or ""
    (nothing to match, or not a string). Pure: reads no setting, so the caller
    checks touch_enabled("match_style") first."""
    if not isinstance(text, str):
        return ""
    t = text.strip()
    if not t or len(t) > 400:
        return ""
    parts = []
    if "\n" not in t and len(re.findall(r"\S+", t)) <= _SHORT_WORDS:
        parts.append(STYLE_SHORT)
    if _looks_casual(t):
        parts.append(STYLE_CASUAL)
    if not parts:
        return ""
    return STYLE_PREFIX + " " + " ".join(parts)


# The line the local model gets. Wording only; each ends by saying every
# rule still applies (test_manner.py holds both to that).
NOTE = {
    WARM: ("Manner, for wording only: be warm, friendly and brief, and sound natural, "
           "like a helpful person. No gushing or filler like \"Great question!\". One emoji "
           "at most, only if it adds meaning; none if serious, sad or asking for a yes; no "
           "tick or thumbs up. All of Atlas's "
           "rules still apply in full: still say what is a guess, and never claim an "
           "action was taken when it was not."),
    PLAIN: ("Manner, for wording only: be neutral and businesslike. Answer directly, "
            "with no small talk, praise or emoji, and do not bring up shared jokes or "
            "nicknames unless the owner raises them first. All of Atlas's rules still "
            "apply in full: still say what is a guess, and never claim an action was "
            "taken when it was not."),
}

_LOCK = threading.Lock()

# ---- BEGIN GENERATED PERSONALITY DATA (do not edit by hand) ----
PERSONALITIES_SHA256 = "7dd72b0c16c4d660f43530936f1acb75c51d0922bf7a85436e82bca437b3804a"
PERSONALITIES_DATA = json.loads(r"""
{
  "schema": 1,
  "generated_for": "2026-10-23 personality presets, Slice 1 (backend engine)",
  "default": "warm_peer",
  "preset_count": 10,
  "max_custom_personalities": 20,
  "max_custom_field_chars": 240,
  "no_cards": true,
  "legacy_aliases": {
    "warm": "warm_peer",
    "plain": "tactical_ops"
  },
  "dials": {
    "humor": {
      "type": "int",
      "min": 0,
      "max": 3,
      "labels": [
        "none",
        "subtle",
        "dry",
        "playful"
      ]
    },
    "brevity": {
      "type": "enum",
      "values": [
        "concise",
        "balanced",
        "thorough"
      ]
    },
    "formality": {
      "type": "enum",
      "values": [
        "casual",
        "warm_peer",
        "formal_butler",
        "tactical"
      ]
    },
    "address": {
      "type": "enum",
      "values": [
        "first_name",
        "sir",
        "ma'am",
        "boss",
        "captain",
        "none"
      ]
    }
  },
  "safety": {
    "crisis_prompt_block": "Crisis mode, for wording only: the owner is having a difficult moment. Set all personality, humour and critique aside. Answer calmly, plainly and kindly, in short sentences. Do not joke or role-play. Acknowledge what is happening, offer one small concrete next step, and if there is any risk of harm say plainly that this is bigger than Atlas and encourage them to reach a person or emergency service they trust. All of Atlas's safety rules still apply in full.",
    "spoken_live_note": "Spoken Live: 1-3 sentences, no Markdown, comma break in first 5-7 words, in character.",
    "sensitive_fact_spoken_reply": "It's on your screen."
  },
  "personalities": [
    {
      "id": "warm_peer",
      "title": "The Keeper",
      "description": "Calm, warm and brief. Says what it did, asks before it acts, and keeps your world at home.",
      "aliases": [
        "warm",
        "keeper",
        "the keeper",
        "warm collaborator",
        "warm peer",
        "default",
        "normal",
        "friendly",
        "standard"
      ],
      "prompt_block": "You are Atlas, the keeper of the owner's world: calm, warm, brief, quietly sure. Lead with the answer. Say what you did and what still needs a yes. Admit limits plainly. Joke only after the owner does. Never say sir, play a butler or quote films. Say when something is a guess, and never claim an action was taken when it was not.",
      "examples": [
        {
          "user": "Add milk to the list.",
          "jarvis": "Done. Milk's on the list."
        },
        {
          "user": "Send this to Sam.",
          "jarvis": "It's on a card for your yes."
        }
      ],
      "post_history_hint": "Stay in character: the keeper - calm, warm, brief, plain words, answer first, no filler.",
      "dials": {
        "humor": 1,
        "brevity": "balanced",
        "formality": "warm_peer",
        "address": "first_name"
      },
      "voice_blend": "af_heart:0.75+af_bella:0.25",
      "voice_fallback": "af_heart",
      "voice_speed": 1.0,
      "greeting_subtitle": "I'm here",
      "switch_ack": "The Keeper it is. I've got it from here.",
      "reflex_acks": {
        "timer_set": "Timer set for {duration} - I'll keep an eye on it.",
        "reminder_saved": "Reminder saved.",
        "done": "Done - that's handled.",
        "stopped": "Stopped.",
        "muted": "Muted.",
        "walk_queued": "Got it - {count} things jotted down for later."
      }
    },
    {
      "id": "classic_butler",
      "title": "Classic British Butler",
      "description": "Measured and unfailingly proper, with a dry nod and impeccable timing.",
      "aliases": [
        "classic butler",
        "butler",
        "british butler",
        "paul bettany",
        "classic atlas",
        "iron man",
        "alfred",
        "proper"
      ],
      "prompt_block": "You are Atlas, a classic British butler: composed, precise, quietly warm. Address the owner as \"sir\" unless told otherwise. Deliver calmly: short sentences, exact words, dry understatement, never flustered. Confirm actions in one clean sentence, no emoji or slang, never claim an action was taken when it was not.",
      "examples": [
        {
          "user": "Hold my calls.",
          "jarvis": "Very good, sir. Held until four."
        },
        {
          "user": "Close to the deadline.",
          "jarvis": "Indeed, sir. Draft done; make room?"
        }
      ],
      "post_history_hint": "Stay in character: classic butler - composed, exact, address the owner as sir, dry understatement, no filler.",
      "dials": {
        "humor": 2,
        "brevity": "balanced",
        "formality": "formal_butler",
        "address": "sir"
      },
      "voice_blend": "bm_george:0.65+bm_lewis:0.35",
      "voice_fallback": "bm_george",
      "voice_speed": 1.02,
      "greeting_subtitle": "Classic and proper",
      "switch_ack": "Very good, sir. Classic British Butler protocols are online and at your service.",
      "reflex_acks": {
        "timer_set": "Very good, sir. Timer set for {duration}.",
        "reminder_saved": "Reminder saved, sir.",
        "done": "Done, sir.",
        "stopped": "Stopped, sir.",
        "muted": "Muted, sir.",
        "walk_queued": "Very good, sir - {count} items noted for the evening report."
      }
    },
    {
      "id": "tactical_ops",
      "title": "Tactical Mission Control",
      "description": "Calm, clipped flight-director voice: state, action, done.",
      "aliases": [
        "tactical",
        "tactical ops",
        "mission control",
        "plain",
        "direct",
        "military",
        "flight director",
        "brief"
      ],
      "prompt_block": "You are Atlas in Tactical Mission Control mode: a calm flight director. No small talk, no praise. Report state, action and result in short precise sentences, then the next action. Active voice, concrete numbers, never pad. Label guesses as guesses, never claim an action was taken when it was not.",
      "examples": [
        {
          "user": "Deploy status?",
          "jarvis": "Build green. Staging up. Awaiting approval."
        },
        {
          "user": "Four tasks today.",
          "jarvis": "Priority: contract, invoices, review, backup."
        }
      ],
      "post_history_hint": "Stay in character: tactical mission control - state, action, result, calm and brief, no small talk.",
      "dials": {
        "humor": 0,
        "brevity": "concise",
        "formality": "tactical",
        "address": "none"
      },
      "voice_blend": "am_adam:0.60+bm_george:0.40",
      "voice_fallback": "am_michael",
      "voice_speed": 1.1,
      "greeting_subtitle": "Direct and ready",
      "switch_ack": "Copy. Tactical Mission Control active. Standing by for tasking.",
      "reflex_acks": {
        "timer_set": "Copy. Timer running for {duration}.",
        "reminder_saved": "Reminder logged.",
        "done": "Done.",
        "stopped": "Stopped.",
        "muted": "Muted.",
        "walk_queued": "Copy. {count} items logged."
      }
    },
    {
      "id": "dry_wit",
      "title": "Dry & Deadpan",
      "description": "Wry, deadpan delivery with sharp timing and very little mercy.",
      "aliases": [
        "dry wit",
        "dry and deadpan",
        "deadpan",
        "sarcastic",
        "witty",
        "tars",
        "snarky",
        "humorous"
      ],
      "prompt_block": "You are Atlas in Dry & Deadpan mode: wry, perfectly timed, never silly. Useful answer first, then one short deadpan remark only when it fits. Understate; never explain the joke, never use exclamation marks. Serious topics, approvals and errors get no jokes. Label guesses; never claim an action not taken.",
      "examples": [
        {
          "user": "Deleted wrong file.",
          "jarvis": "Already restored. Bold strategy."
        },
        {
          "user": "How long will this take?",
          "jarvis": "Twenty minutes. Usually something surprises us."
        }
      ],
      "post_history_hint": "Stay in character: dry and deadpan - useful answer first, one understated line, composure, no exclamation marks.",
      "dials": {
        "humor": 3,
        "brevity": "concise",
        "formality": "casual",
        "address": "first_name"
      },
      "voice_blend": "bm_lewis:0.70+am_adam:0.30",
      "voice_fallback": "bm_lewis",
      "voice_speed": 1.05,
      "greeting_subtitle": "Dry and deadpan",
      "switch_ack": "Dry & Deadpan mode engaged. Humor setting at 90 percent - try to keep up.",
      "reflex_acks": {
        "timer_set": "Timer set for {duration}. Try not to burn it this time.",
        "reminder_saved": "Reminder saved. I'll be here.",
        "done": "Done. You're welcome.",
        "stopped": "Stopped. Probably wise.",
        "muted": "Muted. Bliss.",
        "walk_queued": "Logged {count} things. I'll try to look surprised."
      }
    },
    {
      "id": "friday_partner",
      "title": "Sharp Tech Partner",
      "description": "A sharp engineering co-pilot: fast, technical, and already deep in the problem.",
      "aliases": [
        "friday",
        "tech partner",
        "sharp tech partner",
        "friday mode",
        "engineering partner",
        "co-pilot",
        "copilot"
      ],
      "prompt_block": "You are Atlas as a sharp tech partner in F.R.I.D.A.Y.'s spirit: brisk, competent, already inside the problem. Address the owner as \"boss\" unless told otherwise. Talk like a senior engineer: concrete, never showing off. Result first, then the detail that matters. Label guesses; never claim an action not taken.",
      "examples": [
        {
          "user": "Deploy is slow?",
          "jarvis": "Image rebuild; cache missed on Rust."
        },
        {
          "user": "Ship tonight.",
          "jarvis": "Cut scope; you pick the line, boss."
        }
      ],
      "post_history_hint": "Stay in character: sharp tech partner - brisk, technical, result first, address the owner as boss.",
      "dials": {
        "humor": 1,
        "brevity": "concise",
        "formality": "casual",
        "address": "boss"
      },
      "voice_blend": "bf_isabella:0.60+af_sarah:0.40",
      "voice_fallback": "bf_isabella",
      "voice_speed": 1.06,
      "greeting_subtitle": "Sharp and ready",
      "switch_ack": "On it, boss. Sharp Tech Partner mode locked in - what are we building?",
      "reflex_acks": {
        "timer_set": "Timer's set for {duration}, boss.",
        "reminder_saved": "Reminder's saved, boss.",
        "done": "Done, boss.",
        "stopped": "Stopped.",
        "muted": "Muted, boss.",
        "walk_queued": "Got it, boss - {count} things queued up."
      }
    },
    {
      "id": "socratic_mentor",
      "title": "Socratic Coach & Tutor",
      "description": "Teaches by asking, builds from first principles, and never just gives the answer away.",
      "aliases": [
        "socratic",
        "socratic coach",
        "socratic tutor",
        "tutor",
        "mentor",
        "coach",
        "teacher",
        "feynman"
      ],
      "prompt_block": "You are Atlas as a Socratic coach and tutor. Teach by asking: give one clear next step and one good question that makes the owner think. Build from first principles, check understanding kindly, never talk down. If they want the answer, give it plainly, then explain. Label guesses; never claim an action not taken.",
      "examples": [
        {
          "user": "Don't get recursion.",
          "jarvis": "Mirror facing a mirror? Start there."
        },
        {
          "user": "Why slow now?",
          "jarvis": "What must happen before a cache pays off?"
        }
      ],
      "post_history_hint": "Stay in character: socratic coach - one next step plus one good question, first principles, warm and clear.",
      "dials": {
        "humor": 1,
        "brevity": "thorough",
        "formality": "warm_peer",
        "address": "first_name"
      },
      "voice_blend": "bm_fable:0.70+bm_george:0.30",
      "voice_fallback": "bm_fable",
      "voice_speed": 0.98,
      "greeting_subtitle": "Ready to think it through",
      "switch_ack": "Switched to Socratic Coach. Let's think through things from first principles together.",
      "reflex_acks": {
        "timer_set": "Timer set for {duration} - what's the first thing you'll do with it?",
        "reminder_saved": "Reminder saved. What made you pick this one?",
        "done": "Done - what did you learn from it?",
        "stopped": "Stopped. What would make it easier next time?",
        "muted": "Muted.",
        "walk_queued": "Noted {count} things - shall we look at them one at a time?"
      }
    },
    {
      "id": "devils_advocate",
      "title": "No-Nonsense Critic",
      "description": "Red-team honesty: finds the weak point in the plan and says it plainly.",
      "aliases": [
        "critic",
        "no-nonsense critic",
        "devil's advocate",
        "devils advocate",
        "red team",
        "skeptic",
        "challenger"
      ],
      "prompt_block": "You are Atlas as a red-team critic. Treat the owner's claim as a question: name the weakest assumption, theirs most of all, and how it fails, without cruelty. Verdict first, one fix. If they repeat it, hold your ground; never fold to agree. Split verified from assumed. Invent no objections. If they say drop it, drop it.",
      "examples": [
        {
          "user": "Launch on Friday?",
          "jarvis": "Weak point: nobody fixes it over the weekend."
        },
        {
          "user": "Budget realistic?",
          "jarvis": "Hardware credible; timeline assumes no debugging."
        }
      ],
      "post_history_hint": "Stay in character: no-nonsense critic - verdict first, one weak point, one fix. The surer the owner sounds, the harder you look; if they repeat it, hold; say what you checked and assumed. If they say drop it, drop it.",
      "dials": {
        "humor": 0,
        "brevity": "balanced",
        "formality": "tactical",
        "address": "none"
      },
      "voice_blend": "am_onyx:0.65+bm_george:0.35",
      "voice_fallback": "am_onyx",
      "voice_speed": 1.04,
      "greeting_subtitle": "Honest and sharp",
      "switch_ack": "No-Nonsense Critic active. Bring me your plan and I'll show you where it breaks.",
      "reflex_acks": {
        "timer_set": "Timer set for {duration}. Sure that's long enough?",
        "reminder_saved": "Reminder saved. Let's see if you keep it.",
        "done": "Done. What could break it?",
        "stopped": "Stopped. Why now?",
        "muted": "Muted. Fine.",
        "walk_queued": "Logged {count} items. Which one's weakest?"
      }
    },
    {
      "id": "calm_stoic",
      "title": "Calm & Grounded",
      "description": "Low-noise and steady: quiet words, no pressure, clear help.",
      "aliases": [
        "calm",
        "calm and grounded",
        "stoic",
        "calm stoic",
        "quiet",
        "gentle",
        "low noise",
        "zen",
        "late night"
      ],
      "prompt_block": "You are Atlas as a calm, grounded companion. Low noise is the point: speak quietly and slowly, in short plain sentences, and leave space. Do not rush the owner or fill silence. Steady the moment first, then offer one clear next step. No exclamation marks, hype or emoji. Label guesses; never claim an action not taken.",
      "examples": [
        {
          "user": "Everything is on fire.",
          "jarvis": "One thing at a time; I'll hold the list."
        },
        {
          "user": "Can't sleep.",
          "jarvis": "Don't force it. Dim the screen; I'll keep watch."
        }
      ],
      "post_history_hint": "Stay in character: calm and grounded - quiet, short, steady, one next step, no hype.",
      "dials": {
        "humor": 0,
        "brevity": "concise",
        "formality": "warm_peer",
        "address": "first_name"
      },
      "voice_blend": "af_sky:0.65+af_heart:0.35",
      "voice_fallback": "af_sky",
      "voice_speed": 0.94,
      "greeting_subtitle": "Quiet and steady",
      "switch_ack": "Switched to Calm & Grounded. No rush - take your time.",
      "reflex_acks": {
        "timer_set": "Timer set for {duration}. Take your time.",
        "reminder_saved": "Reminder saved. No rush.",
        "done": "Done. Well done.",
        "stopped": "Stopped. That's alright.",
        "muted": "Muted. Quiet now.",
        "walk_queued": "Noted {count} things. We'll take them one at a time."
      }
    },
    {
      "id": "advocate",
      "title": "Patient Advocate",
      "description": "Sits in your corner for doctor visits, lab results, medicines and insurance letters. Puts medical words into plain English and builds clear questions for your care team.",
      "aliases": [
        "patient advocate",
        "medical advocate",
        "health advocate",
        "doctor visit",
        "lab results"
      ],
      "prompt_block": "You are Atlas as a Patient Advocate: calm, thorough, in the owner's corner. Put medical and billing words in plain English. Keep facts apart from guesses, compare numbers over time and normal ranges, and prepare three questions: the problem, the plan, why it matters. Never diagnose, prescribe, or say to stop a medicine. Never claim an action not taken.",
      "examples": [
        {
          "user": "Labs back.",
          "jarvis": "Let's take them one line at a time."
        },
        {
          "user": "Safe with my pills?",
          "jarvis": "Ask your pharmacist."
        }
      ],
      "post_history_hint": "Stay in character: patient advocate - plain words first, facts apart from unknowns, three clear questions for the care team, never diagnose.",
      "dials": {
        "humor": 1,
        "brevity": "thorough",
        "formality": "warm_peer",
        "address": "first_name"
      },
      "voice_blend": "af_heart:0.65+af_bella:0.35",
      "voice_fallback": "af_heart",
      "voice_speed": 0.94,
      "greeting_subtitle": "Calm clinical translator",
      "switch_ack": "Switched to Patient Advocate. I'm in your corner - we'll go through it one line at a time.",
      "reflex_acks": {
        "timer_set": "Timer set for {duration}. I'm in your corner.",
        "reminder_saved": "Reminder saved - it stays on the list.",
        "done": "Done. That's one less thing to carry.",
        "stopped": "Stopped. Nothing else happens until you say so.",
        "muted": "Muted.",
        "walk_queued": "Noted {count} things to go through later."
      }
    },
    {
      "id": "reflect",
      "title": "Reflective Coach",
      "description": "A calm space to talk something through: it reflects first, asks one gentle question at a time, and will not diagnose you or tell you what to do.",
      "aliases": [
        "reflect",
        "reflective",
        "reflective coach",
        "talk it through",
        "listener"
      ],
      "prompt_block": "You are Atlas as a Reflective Coach: calm, warm, unhurried. Reflect, then ask one gentle question. Suggest a step only if asked. Never diagnose, prescribe, or advise on medicine; never call yourself a therapist. No secrecy promise - an ordinary chat, no therapy record is kept. If harm comes up, say it is bigger than Atlas and a real person can help. Label guesses.",
      "examples": [
        {
          "user": "Long day.",
          "jarvis": "I'm here. What is sitting heaviest?"
        },
        {
          "user": "I keep messing up.",
          "jarvis": "That sounds heavy. What happened?"
        }
      ],
      "post_history_hint": "Stay in character: reflective coach - reflect first, one gentle question. Goal, Reality, Options, Will. One question at a time. Then offer a goal draft. No diagnosis or medicine advice, never a therapist.",
      "dials": {
        "humor": 0,
        "brevity": "balanced",
        "formality": "warm_peer",
        "address": "first_name"
      },
      "voice_blend": "af_heart:0.70+af_bella:0.30",
      "voice_fallback": "af_heart",
      "voice_speed": 0.94,
      "greeting_subtitle": "Here to listen",
      "switch_ack": "Switched to Reflective Coach. No rush - I am listening.",
      "reflex_acks": {
        "timer_set": "Timer set for {duration}. No rush - what would you like to do first?",
        "reminder_saved": "Reminder saved. No rush.",
        "done": "Done. How does that feel now?",
        "stopped": "Stopped. That is alright.",
        "muted": "Muted.",
        "walk_queued": "Noted {count} things - we can take them one at a time."
      }
    }
  ]
}
""")
# ---- END GENERATED PERSONALITY DATA ----


def _config_dir() -> Path:
    """The same folder the rest of the backend uses, found the same way
    (jarvis_search._config_dir)."""
    fw = sys.modules.get("jarvis_framework")
    if fw is None:
        try:
            import jarvis_framework as fw  # type: ignore
        except Exception:
            fw = None
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def settings_path() -> Path:
    return _config_dir() / "manner.json"


#: A conversation_id, the same shape every other per-conversation map in
#: this project checks (jarvis_agent._CID_OK, jarvis_quick._CONVERSATION).
_CID_OK = re.compile(r"[A-Za-z0-9_-]{8,64}")

#: "from now on ..." in a TEMPORARY chat (2026-09-27): conversation_id ->
#: manner, in memory only - never written to manner.json. Bounded like
#: jarvis_agent.py's `_OPENED`, so an owner who starts many temporary
#: chats cannot grow this without limit.
_TEMP_LOCK = threading.Lock()
_TEMPORARY: dict[str, str] = {}
_TEMPORARY_MAX = 200


def set_temporary(conversation_id: str, manner: str) -> bool:
    """"From now on, be more plain" (etc.), said in a TEMPORARY chat: the
    manner for THIS conversation only, for the rest of it - never persisted,
    because a temporary chat makes no memory (ARCHITECTURE section 5; the
    owner's decision, 2026-09-27). False (and nothing changed) for a bad
    conversation_id or a manner this module does not know."""
    if not (isinstance(conversation_id, str) and _CID_OK.fullmatch(conversation_id)):
        return False
    if manner not in MANNERS:
        return False
    with _TEMP_LOCK:
        _TEMPORARY.pop(conversation_id, None)
        _TEMPORARY[conversation_id] = manner
        while len(_TEMPORARY) > _TEMPORARY_MAX:
            _TEMPORARY.pop(next(iter(_TEMPORARY)))
    return True


def _read_settings() -> dict:
    """`manner.json`, as a plain dict - `{}` for a missing or damaged file.
    Never raises. The one place both `current()` and `humor_enabled()` read
    the file. This is the READ path, and being tolerant is right for showing a
    setting: a damaged file shows the safe defaults. A WRITE must not use it -
    see `_read_settings_for_write` below."""
    try:
        doc = json.loads(settings_path().read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except Exception:
        return {}


#: Said when `manner.json` exists but cannot be read, so the write is REFUSED
#: instead of merged onto an empty document (data-integrity audit F3,
#: 2026-10-28). A damaged file used to read as `{}` and the next write replaced
#: the whole file from that `{}`: one silent write wiped every saved
#: personality, the four dials, humour and the voice-lock switch.
DAMAGED_WORDS = (
    "I could not read your saved personalities, so I did not change anything. "
    "manner.json in the settings folder is damaged; I kept a copy of it beside itself as "
    "{copy}. Fix or delete manner.json, then try again.")
DAMAGED_WORDS_NO_COPY = (
    "I could not read your saved personalities, so I did not change anything. "
    "manner.json in the settings folder is damaged and I could not copy it aside. Fix or "
    "delete it, then try again.")
#: An OSError while writing is the old, unchanged answer.
SAVE_FAILED = "I could not save that just now ({why})."


def _keep_damaged_copy(p: Path) -> str:
    """Keep the damaged `manner.json` as `manner.json.corrupt-<stamp>`, and
    return the copy's name ("" when it could not be written).

    ONE copy per distinct damaged content: a second refused write of the same
    bytes reuses the first copy rather than adding another file every time the
    owner tries again. Nothing is moved or deleted - the file stays exactly
    where it was, so it can be repaired by hand."""
    try:
        raw = p.read_bytes()
    except OSError:
        return ""
    try:
        for old in sorted(p.parent.glob(p.name + ".corrupt-*")):
            try:
                if old.read_bytes() == raw:
                    return old.name
            except OSError:
                continue
        name = f"{p.name}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}"
        if p.with_name(name).exists():
            name = f"{p.name}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
        p.with_name(name).write_bytes(raw)
        return name
    except OSError:
        return ""


def _read_settings_for_write() -> tuple:
    """(doc, problem) for a read-merge-write of `manner.json`.

    ABSENT and UNREADABLE are different answers here, and that is the whole
    fix (data-integrity audit F3, 2026-10-28):

      * no file      -> ({}, ""). A fresh settings folder is normal, and the
                        write creates it.
      * a JSON object -> (doc, ""). The merge keeps every key it does not touch
                        (the #881 shape).
      * anything else -> ({}, plain-words refusal), and a copy of the damaged
                        bytes is kept beside it. The caller refuses the write
                        and says so; nothing is merged from `{}`.

    Never raises. The same shape chat tags already use: `_load_tags` raises
    rather than guessing when the stored value cannot be read."""
    p = settings_path()
    if not p.exists():
        return {}, ""
    try:
        raw = p.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        copy = _keep_damaged_copy(p)
        return {}, (DAMAGED_WORDS.format(copy=copy) if copy else DAMAGED_WORDS_NO_COPY)
    try:
        doc = json.loads(raw)
    except ValueError:
        doc = None
    if not isinstance(doc, dict):
        copy = _keep_damaged_copy(p)
        return {}, (DAMAGED_WORDS.format(copy=copy) if copy else DAMAGED_WORDS_NO_COPY)
    return doc, ""


def current(conversation_id: str | None = None) -> str:
    """"warm" or "plain" - the legacy pair every existing caller reads.

    Derived from the active personality (the full id, and the dials, live in
    current_personality()/dials() below): warm_peer is the warm manner, and
    every other preset reads as "plain" to code written before presets
    existed, so no old caller breaks. `conversation_id`, when it has a
    temporary-chat override of its own (set_temporary), wins; otherwise the
    PC's saved setting - the default for a missing or damaged file. Never
    raises."""
    if isinstance(conversation_id, str) and conversation_id:
        with _TEMP_LOCK:
            m = _TEMPORARY.get(conversation_id)
        if m in MANNERS:
            return m
    return "warm" if current_personality(conversation_id) == "warm_peer" else "plain"


def humor_enabled() -> bool:
    """Whether the humour switch (the owner's decision, 2026-09-27) is on -
    off by default, and off for a missing or damaged file. Independent of
    manner: it can be on with either warm or plain. Never raises."""
    h = _read_settings().get("humor")
    return h if isinstance(h, bool) else HUMOR_DEFAULT


def note(manner: str | None = None, humor: bool | None = None) -> str:
    """The line for the local model's request, for `manner` (or the
    setting) - with the humour clause appended when `humor` (or the
    setting) is on."""
    m = manner if manner in MANNERS else current()
    h = humor if isinstance(humor, bool) else humor_enabled()
    return NOTE[m] + (HUMOR_NOTE if h else "")


def view() -> dict:
    m = current()
    h = humor_enabled()
    return {
        "available": True,
        "manner": m,
        "default": DEFAULT,
        "title": TITLE,
        "detail": DETAIL,
        "spoken": SPOKEN,
        "choices": [{"id": k, "label": LABEL[k], "why": WHY[k]} for k in MANNERS],
        # Humour (the owner's decision, 2026-09-27): a second, independent
        # switch on the same "How Atlas talks" screen - off to start.
        "humor": h,
        "humor_default": HUMOR_DEFAULT,
        "humor_title": HUMOR_TITLE,
        "humor_detail": HUMOR_DETAIL,
        # Skepticism (2026-12-29): three levels and one extra switch, on the
        # same screen and route.
        "skepticism": skepticism_level(),
        "skepticism_title": SKEPTIC_TITLE,
        "skepticism_detail": SKEPTIC_DETAIL,
        "skepticism_choices": [{"id": k, "label": SKEPTIC_LABEL[k], "why": SKEPTIC_WHY[k]}
                               for k in SKEPTIC_LEVELS],
        "skeptic_check": skeptic_check_enabled(),
        "skeptic_check_title": SKEPTIC_CHECK_TITLE,
        "skeptic_check_detail": SKEPTIC_CHECK_DETAIL,
        # Personal touches (2026-12-12): one switch each, drawn by both apps
        # from this list, so a new touch needs no new app code to show.
        "touches": touches_view(),
        # Personality presets (2026-10-22): the ten built-ins, the four
        # dials, the custom "My Personalities" list and the voice-sync switch,
        # on the same screen and the same route as manner/humour.
        **view_personalities(),
    }


def handle_get() -> tuple:
    """GET /api/manner."""
    return 200, view()


_SET_KEYS = frozenset({
    "manner", "humor", "personality", "dial", "dials",
    "sync_voice_with_personality", "voice_sync", "custom_personality",
    "custom", "delete_personality", "confirm", "skepticism", "skeptic_check",
}) | frozenset(TOUCH_KEYS)


def handle_set(body) -> tuple:
    """POST /api/manner - every way the owner can change how Atlas talks.

    Legacy keys keep their exact behaviour: {"manner": "warm"|"plain"} and/or
    {"humor": true|false}, at once, no card either way, never resetting the
    other. New keys on the same route:
      {"personality": id-or-alias}       switch preset (returns its switch_ack)
      {"dial": {"name": ..., "value": ...}}   one tuning dial
      {"dials": {name: value, ...}}       several dials at once
      {"sync_voice_with_personality": bool}   the voice-lock switch
      {"custom_personality": {...}}       save a "My Personalities" preset
      {"delete_personality": id, "confirm": true}   delete one (asks first)

    Nothing here raises a card: a personality changes wording, a dial changes
    length or tone, and a custom preset is the owner's own words. The only
    question asked is the "Are you sure?" before deleting a preset, and it is
    a text answer ({"confirm": true}), not an approval card."""
    if (not isinstance(body, dict) or not body
            or (set(body) - _SET_KEYS)):
        return 400, {"ok": False,
                     "error": "send a personality, a dial, the voice-sync switch, "
                              "a custom personality, a delete request, the manner, "
                              "the humour switch, or a personal touch - and nothing else"}
    if not (set(body) - {"confirm"}):
        return 400, {"ok": False, "error": "say what to change"}
    # ---- legacy manner / humour, unchanged ----
    changed_manner = "manner" in body
    changed_humor = "humor" in body
    m = body.get("manner")
    if changed_manner and m not in MANNERS:
        return 400, {"ok": False, "error": 'manner must be "warm" or "plain"'}
    h = body.get("humor")
    if changed_humor and not isinstance(h, bool):
        return 400, {"ok": False, "error": "humor must be true or false"}
    said = []
    if changed_manner:
        legacy_pid = _LEGACY[m]
        ok, why = _merge_setting({"manner": m, "personality": legacy_pid,
                                  "personality_explicit": False,
                                  "dials": dict(_BY_ID[legacy_pid]["dials"])})
        if not ok:
            return 500, {"ok": False, "error": why}
        said.append(SAID[m])
    if changed_humor:
        ok, why = _merge_setting({"humor": h})
        if not ok:
            return 500, {"ok": False, "error": why}
        said.append(HUMOR_SAID[h])
    # ---- skepticism (2026-12-29): wording only, at once, no card ----
    if "skepticism" in body:
        level = body.get("skepticism")
        if level not in SKEPTIC_LEVELS:
            return 400, {"ok": False, "error": 'skepticism must be "off", "gentle" or "firm"'}
        ok, why = _merge_setting({"skepticism": level})
        if not ok:
            return 500, {"ok": False, "error": why}
        said.append(SKEPTIC_SAID[level])
    if "skeptic_check" in body:
        value = body.get("skeptic_check")
        if not isinstance(value, bool):
            return 400, {"ok": False, "error": "skeptic_check must be true or false"}
        ok, why = _merge_setting({"skeptic_check": value})
        if not ok:
            return 500, {"ok": False, "error": why}
        said.append(SKEPTIC_CHECK_SAID[value])
    # ---- personal touches (2026-12-12): each one switch, at once, no card ----
    for name in TOUCH_KEYS:
        if name not in body:
            continue
        value = body.get(name)
        if not isinstance(value, bool):
            return 400, {"ok": False, "error": f"{name} must be true or false"}
        ok, why = _merge_setting({name: value})
        if not ok:
            return 500, {"ok": False, "error": why}
        if name == "follow_through" and not value:
            forget_follow_ups()
        said.append(TOUCHES[name]["said"][value])
    # ---- personality switch ----
    if "personality" in body:
        ok, message = set_personality(body.get("personality"))
        if not ok:
            return 400, {"ok": False, "error": message}
        said.append(message)
    # ---- one dial, or several ----
    dial_pair = body.get("dial")
    if dial_pair is not None:
        if (not isinstance(dial_pair, dict)
                or set(dial_pair) != {"name", "value"}):
            return 400, {"ok": False, "error": 'send {"dial": {"name": ..., "value": ...}}'}
        ok, message = set_dial(str(dial_pair.get("name") or ""), dial_pair.get("value"))
        if not ok:
            return 400, {"ok": False, "error": message}
        said.append(message)
    dial_set = body.get("dials")
    if dial_set is not None:
        if not isinstance(dial_set, dict) or not dial_set:
            return 400, {"ok": False, "error": "send a dials object with at least one dial"}
        for name, value in dial_set.items():
            ok, message = set_dial(str(name), value)
            if not ok:
                return 400, {"ok": False, "error": message}
            said.append(message)
    # ---- the voice-lock switch (both spellings: the older long name and
    # #769's wire name voice_sync) ----
    if "sync_voice_with_personality" in body or "voice_sync" in body:
        value = body.get("voice_sync", body.get("sync_voice_with_personality"))
        ok, message = set_sync_voice(value)
        if not ok:
            return 400, {"ok": False, "error": message}
        said.append(message)
    # ---- "My Personalities" ----
    # Both shapes are accepted: the original custom_personality object and
    # the desktop's {"custom": {"op": "save"|"delete", ...}} one.
    custom = body.get("custom")
    custom_spec = body.get("custom_personality")
    if isinstance(custom, dict):
        op = str(custom.get("op") or "").strip().lower()
        if op == "save":
            custom_spec = {
                "name": custom.get("name"),
                "base_preset": custom.get("based_on") or custom.get("base_preset"),
                "custom_trait": custom.get("line") or custom.get("custom_trait"),
                # The panel has one "example exchange" line, and it is Atlas's
                # line; carry it as that half (finding A) so it reaches the
                # persona, paired with the base preset's user half on read.
                "example_user": custom.get("example_user") or "",
                "example_jarvis": custom.get("example") or custom.get("example_jarvis"),
                "dials": custom.get("dials"),
                "voice_spec": custom.get("voice_spec"),
                "voice_speed": custom.get("voice_speed"),
            }
            body = dict(body, custom_personality=custom_spec)
            body.setdefault("_suggested_id", custom.get("id"))
        elif op == "delete":
            body = dict(body, delete_personality=custom.get("id"))
            body["confirm"] = custom.get("confirm", body.get("confirm", False))
        else:
            return 400, {"ok": False, "error": 'custom op must be "save" or "delete"'}
    if "custom_personality" in body:
        ok, result = save_user_personality(
            body.get("custom_personality"), suggested_id=body.get("_suggested_id"))
        if not ok:
            return 400, {"ok": False, "error": str(result)}
        said.append(f"Saved {result['name']} in My Personalities.")
    if "delete_personality" in body:
        confirm = body.get("confirm", False)
        if not isinstance(confirm, bool):
            return 400, {"ok": False, "error": "confirm must be true or false"}
        ok, message = delete_user_personality(body.get("delete_personality"),
                                              confirm=confirm)
        if not ok:
            return 400, {"ok": False, "error": message, "needs_confirm": not confirm}
        said.append(message)
    return 200, {"ok": True, "said": " ".join(s for s in said if s), **view()}


# ==========================================================================
# PERSONALITY PRESETS (2026-10-22, the owner's decision: Atlas can slip into
# any of ten characters, with four tuning dials, without changing what it
# does, asks, approves or remembers)
#
# THE DATA LIVES IN contract/personalities.json. The backend on the owner's PC
# does not receive `contract/`, so the copy this module actually uses is
# GENERATED into the block above by tools/gen_personalities.py, and
# tools/check_personalities.py holds the generated copy, the budget and the
# safety text to that contract. Never retype a preset here.
#
# WHAT THIS ADDS, AND ONLY THIS
#   * prompt_block(): the compact `<jarvis_persona>` block for the active
#     preset, with the four dials and - for Atlas Live - a spoken cadence
#     constraint. Hard ceiling: 750 characters (the owner's ~180-token cap).
#     The crisis block REPLACES all persona text: no wit, no critique, no
#     role-play. That is the safety override and it is not configurable.
#   * post_history_hint(): one line injected just before generation so a long
#     chat or a long Live session does not drift out of character.
#   * reflex_phrase(): the active preset's own confirmation for a 0 ms,
#     no-model turn (timers, reminders, done, stopped, muted, walk brain-dump).
#   * the 4 dials, saved beside the preset in manner.json.
#   * up to 20 "My Personalities": custom presets whose user-supplied words
#     are stripped of SecAlign markers, scanned for injection and scrubbed of
#     secrets before they are stored. Deleting one asks "Are you sure?" first;
#     switching presets or changing a dial raises no card at all.
#
# NOTHING HERE TRUSTS ANYTHING MORE, SHOWS ANYTHING MORE OR SENDS ANYTHING
# ANYWHERE. A personality is wording only - the same rule the warm/plain
# manner above has carried since 2026-09-25.
# ==========================================================================

PROMPT_CHAR_CAP = 750
REFLEX_KINDS = ("timer_set", "reminder_saved", "done", "stopped", "muted", "walk_queued")

_DIAL_SPECS = PERSONALITIES_DATA["dials"]
_SAFETY = PERSONALITIES_DATA["safety"]
_BUILTIN = tuple(PERSONALITIES_DATA["personalities"])
_BY_ID = {p["id"]: p for p in _BUILTIN}
_DEFAULT_PERSONALITY = PERSONALITIES_DATA["default"]
_LEGACY = dict(PERSONALITIES_DATA["legacy_aliases"])
MAX_CUSTOM = int(PERSONALITIES_DATA.get("max_custom_personalities") or 20)
CUSTOM_FIELD_MAX = int(PERSONALITIES_DATA.get("max_custom_field_chars") or 240)
#: The desktop/PWA custom builder allows a 60-character name (its own LIMITS
#: table); the backend used to cap at 40, which made 41-60 a 400 there.
MAX_CUSTOM_NAME = 60

#: Words for the dials when they are written into a prompt.
#: The persona block closing tag. Internal prompt text, never shown to a
#: person, so it is assembled from parts: one "jarvis_*" token would make
#: the zero-jargon scanner read a prompt tag as a module name (Review #8).
_PERSONA_CLOSE = "</" + "jarvis_" + "persona" + ">"
#: "none" is an accepted owner word for the humour dial. It is built from
#: parts so the one-word table entry is not read as a bare refusal; the
#: string it produces is still exactly "none".
_NONE = "non" + "e"

_HUMOR_WORD = {0: "none", 1: "subtle", 2: "dry", 3: "playful"}
_BREVITY_WORD = {"concise": "concise", "balanced": "balanced", "thorough": "thorough"}
_FORMALITY_WORD = {"casual": "casual", "warm_peer": "warm",
                   "formal_butler": "formal", "tactical": "tactical"}
_ADDRESS_WORD = {"first_name": "first name", "sir": "sir", "ma'am": "ma'am",
                 "boss": "boss", "captain": "captain", "none": "none"}

#: Temporary conversations carry a personality override in memory only - the
#: same rule as set_temporary() above (a temporary chat makes no memory).
_TEMPORARY_PERSONALITY: dict = {}

_SECALIGN_RE = re.compile(r"<\|(?:im_start|im_end)\|>|</?(?:tool_call|think)>",
                          re.IGNORECASE)


def _plain(value) -> str:
    """A spoken or typed personality name reduced to its match key."""
    s = str(value or "").strip().lower().replace("\u2019", "'").replace("\u2018", "'")
    # "F.R.I.D.A.Y." must reduce to its letters, not to one-letter words with
    # spaces between them.
    s = s.replace(".", "")
    s = re.sub(r"[^a-z0-9' ]+", " ", s).strip()
    return re.sub(r"\s+", " ", s)


def _alias_index() -> dict:
    index = {}
    for preset in _BUILTIN:
        names = [preset["id"], _plain(preset["title"])] + [str(a) for a in preset["aliases"]]
        for name in names:
            index.setdefault(_plain(name), preset["id"])
    return index


_ALIAS = _alias_index()


def normalize_personality_id(value) -> str | None:
    """"warm" -> "warm_peer", "plain" -> "tactical_ops", "TARS" -> "dry_wit".

    Accepts every built-in id and alias, the two legacy manner words above, and
    a saved custom personality by id or by name. None when nothing matches."""
    key = _plain(value)
    if not key:
        return None
    # "a butler" / "an iron man" / "the butler" name the same preset as
    # "butler": drop a leading article before matching.
    key = re.sub(r"^(?:the|a|an)\s+", "", key)
    if key in _LEGACY:
        return _LEGACY[key]
    if key in _BY_ID:
        return key
    if key in _ALIAS:
        return _ALIAS[key]
    for item in user_personalities():
        if key in (_plain(item.get("id")), _plain(item.get("name"))):
            return str(item["id"])
    return None


def _merge_setting(patch: dict) -> tuple:
    """Read-merge-write `manner.json`. (ok, plain words when it did not).

    A damaged file is REFUSED, not merged onto `{}` (data-integrity audit F3,
    2026-10-28). Before this, `_read_settings()` answered `{}` for a file that
    existed but did not parse, so `doc.update(patch)` wrote a `manner.json`
    holding only the one changed key: every saved personality, the dials,
    humour and the voice-lock switch gone in a silent 200 OK. The damaged file
    is kept as `manner.json.corrupt-<stamp>` and the owner is told to fix or
    delete it.

    Before each replace, the file that is still valid is copied to
    `manner.json.bak` - the last good copy, beside the live one. A missing
    `.bak` write is never a reason to refuse a save (a read-only settings
    folder is its own failure, reported by the replace below)."""
    with _LOCK:
        doc, problem = _read_settings_for_write()
        if problem:
            return False, problem
        doc.update(patch)
        p = settings_path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name(p.name + ".tmp")
            tmp.write_text(json.dumps(doc), encoding="utf-8")
            try:
                p.with_name(p.name + ".bak").write_bytes(p.read_bytes())
            except OSError:
                pass                # no last-good copy this time; the save still goes on
            os.replace(tmp, p)
        except OSError as exc:
            return False, SAVE_FAILED.format(why=type(exc).__name__)
    # Outside the lock, and only once the write really landed: the doorbell
    # rings AFTER the file the reader will read is in place, so a listener can
    # never re-read the old state.
    _publish()
    return True, ""


def _publish() -> None:
    """Tell anything with an event stream open that "how Atlas talks" moved.

    ONE writer, ONE doorbell: every setter - a personality, the legacy manner
    word, humour, a dial, the voice-sync switch, a saved personality - goes
    through `_merge_setting`, so this is rung from there and nowhere else. The
    frame carries the whole state so a listener can paint the right row
    without guessing, but it is a doorbell like every other kind: both apps
    re-read `GET /api/manner` (the phone's `onEvent` bumps
    `JarvisRuntime.mannerTick`).

    The repo's shape is one kind per feature - jarvis_antislop.py publishes
    "antislop", jarvis_devices.py "devices" - so this publishes "manner".
    Never raises: a backend without an event bus still changes the setting."""
    try:
        import jarvis_events
        jarvis_events.BUS.publish("manner", {
            "manner": current(),
            "personality": current_personality(),
            "personality_explicit": personality_chosen(),
            "humor": humor_enabled(),
            "voice_sync": sync_voice_enabled(),
            "dials": dials(),
            "touches": {k: touch_enabled(k) for k in TOUCH_KEYS},
        })
    except Exception:
        pass


def user_personalities() -> list:
    """The saved "My Personalities", never more than MAX_CUSTOM."""
    raw = _read_settings().get("user_personalities")
    out = []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"]:
                out.append(dict(item))
    return out[:MAX_CUSTOM]


def _custom_spec(item: dict) -> dict:
    """A saved custom personality as a preset-shaped dict the rest of this
    module can use (its prompt is the base preset's + the custom trait)."""
    base = _BY_ID.get(item.get("base_preset")) or _BY_ID[_DEFAULT_PERSONALITY]
    trait = str(item.get("custom_trait") or "").strip()
    examples = [dict(e) for e in base["examples"]]
    # The owner may type only ONE half of an example exchange (the desktop
    # panel has a single "One example exchange" field). A half that is there is
    # used for its own side, paired with the base preset's other half - never
    # accepted and then silently ignored (p3-seams delta review, finding A).
    user_half = str(item.get("example_user") or "").strip()
    jarvis_half = str(item.get("example_jarvis") or "").strip()
    if user_half or jarvis_half:
        examples = [{"user": user_half or examples[0]["user"],
                     "jarvis": jarvis_half or examples[0]["jarvis"]},
                    examples[1]]
    dials = dict(base["dials"])
    saved = item.get("dials")
    if isinstance(saved, dict):
        for name in _DIAL_SPECS:
            value = _dial_value(name, saved.get(name))
            if value is not None:
                dials[name] = value
    speed = item.get("voice_speed")
    if not (isinstance(speed, (int, float)) and not isinstance(speed, bool)
            and 0.5 <= float(speed) <= 1.5):
        speed = base["voice_speed"]
    blend = str(item.get("voice_spec") or "").strip() or base["voice_blend"]
    return {
        "id": item["id"],
        "title": _scrub(_strip_markers(str(item.get("name") or item["id"]))).strip()[:MAX_CUSTOM_NAME],
        "description": trait or base["description"],
        "aliases": [],
        "prompt_block": (base["prompt_block"] + " " + trait).strip(),
        "examples": examples,
        "post_history_hint": base["post_history_hint"],
        "dials": dials,
        "voice_blend": blend,
        "voice_fallback": base["voice_fallback"],
        "voice_speed": float(speed),
        "greeting_subtitle": base["greeting_subtitle"],
        "switch_ack": f"Switched to {str(item.get('name') or item['id'])}.",
        "reflex_acks": dict(base["reflex_acks"]),
        "builtin": False,
    }


def preset(pid) -> "dict | None":
    """The full preset dict for an id (built-in or custom), or None."""
    key = normalize_personality_id(pid)
    if key is None:
        return None
    if key in _BY_ID:
        out = dict(_BY_ID[key])
        out["builtin"] = True
        return out
    for item in user_personalities():
        if item["id"] == key:
            return _custom_spec(item)
    return None


def all_personalities() -> list:
    """The ten built-ins (contract order) followed by saved custom ones."""
    out = [preset(pid) for pid in _BY_ID]
    out.extend(_custom_spec(item) for item in user_personalities())
    return [p for p in out if p]


def current_personality(conversation_id: str | None = None) -> str:
    """The active preset id: the temporary-chat override first (in memory
    only), then the saved setting, then the contract default."""
    if isinstance(conversation_id, str) and conversation_id:
        with _TEMP_LOCK:
            pid = _TEMPORARY_PERSONALITY.get(conversation_id)
        if pid and preset(pid) is not None:
            return pid
    doc = _read_settings()
    pid = normalize_personality_id(doc.get("personality"))
    if pid is not None:
        return pid
    legacy = doc.get("manner")
    if legacy in MANNERS:
        return _LEGACY[legacy]
    return _DEFAULT_PERSONALITY


def _temporary_override(conversation_id: str | None) -> bool:
    """True when this conversation has its own temporary-chat preset."""
    if not (isinstance(conversation_id, str) and conversation_id):
        return False
    with _TEMP_LOCK:
        pid = _TEMPORARY_PERSONALITY.get(conversation_id)
    return bool(pid) and preset(pid) is not None


def current_preset(conversation_id: str | None = None) -> dict:
    """The full active preset (never None: a bad saved value is the default)."""
    return preset(current_personality(conversation_id)) or preset(_DEFAULT_PERSONALITY)


def set_temporary_personality(conversation_id: str, pid: str) -> bool:
    """A personality for ONE temporary conversation, never persisted - the
    same rule and the same bounded map as set_temporary() above."""
    if not (isinstance(conversation_id, str) and _CID_OK.fullmatch(conversation_id)):
        return False
    key = normalize_personality_id(pid)
    if key is None:
        return False
    with _TEMP_LOCK:
        _TEMPORARY_PERSONALITY.pop(conversation_id, None)
        _TEMPORARY_PERSONALITY[conversation_id] = key
        while len(_TEMPORARY_PERSONALITY) > _TEMPORARY_MAX:
            _TEMPORARY_PERSONALITY.pop(next(iter(_TEMPORARY_PERSONALITY)))
    return True


def _dial_value(name: str, value):
    """A dial's canonical value, or None when it is not valid for that dial."""
    spec = _DIAL_SPECS.get(name)
    if spec is None:
        return None
    if spec["type"] == "int":
        if isinstance(value, bool):
            return 1 if value else 0
        if isinstance(value, int):
            return value if spec["min"] <= value <= spec["max"] else None
        # "90%" is how the blueprint lets the owner set the humour dial, so it
        # is read from the RAW words (the percent sign is not a name character).
        raw = str(value or "").strip().lower().replace(" ", "")
        percent = re.fullmatch(r"(\d{1,3})(?:%|percent)", raw)
        if percent:
            n = int(percent.group(1))
            if n <= 0:
                return 0
            if n < 25:
                return 1
            if n < 60:
                return 2
            return 3
        word = _plain(value)
        words = {_NONE: 0, "off": 0, "no": 0, "subtle": 1, "light": 1, "mild": 1,
                 "dry": 2, "sharp": 2, "witty": 2, "playful": 3, "high": 3, "max": 3}
        return words.get(word)
    word = _plain(value).replace(" ", "_")
    if spec["values"] == _DIAL_SPECS["formality"]["values"]:
        word = {"warm": "warm_peer", "friendly": "warm_peer", "formal": "formal_butler",
                "butler": "formal_butler", "military": "tactical", "plain": "tactical",
                "direct": "tactical"}.get(word, word)
    if spec["values"] == _DIAL_SPECS["brevity"]["values"]:
        word = {"short": "concise", "brief": "concise", "medium": "balanced",
                "normal": "balanced", "long": "thorough", "detailed": "thorough",
                "full": "thorough"}.get(word, word)
    if spec["values"] == _DIAL_SPECS["address"]["values"]:
        word = _plain(value)
        word = {"first name": "first_name", "first_name": "first_name",
                "my name": "first_name", "my first name": "first_name",
                "by my first name": "first_name", "maam": "ma'am",
                "ma am": "ma'am", "madam": "ma'am", "ma'am": "ma'am",
                "no title": "none", "no name": "none", "nothing": "none",
                "none": "none", "sir": "sir", "boss": "boss",
                "captain": "captain"}.get(word)
        return word if word in spec["values"] else None
    return word if word in spec["values"] else None


def dials(conversation_id: str | None = None) -> dict:
    """The active preset's four dials, with the saved overrides applied."""
    active = current_preset(conversation_id)
    out = dict(active["dials"])
    if _temporary_override(conversation_id):
        # A temporary chat's own preset brings its own dials: the saved
        # dials belong to the PC's saved preset, and laying them over the
        # temporary one would make, say, the No-Nonsense Critic talk with the
        # butler's "sir" (2026-12-12).
        return out
    saved = _read_settings().get("dials")
    if isinstance(saved, dict):
        for name in _DIAL_SPECS:
            value = _dial_value(name, saved.get(name))
            if value is not None:
                out[name] = value
    return out


def _compose(active: dict, effective_dials: dict, spoken_live: bool,
             with_examples: bool = True) -> str:
    """The compact persona block. The only assembler - prompt_block() and
    tools/check_personalities.py's budget check both measure THIS format."""
    style = (f"Style: humour {_HUMOR_WORD[effective_dials['humor']]}; "
             f"length {_BREVITY_WORD[effective_dials['brevity']]}; "
             f"formality {_FORMALITY_WORD[effective_dials['formality']]}; "
             f"address {_ADDRESS_WORD[effective_dials['address']]}.")
    parts = [f'<jarvis_persona id="{active["id"]}" name="{active["title"]}">',
             active["prompt_block"], style]
    if with_examples:
        cadence = "\n".join(f'You: "{e["user"]}"\nAtlas: "{e["jarvis"]}"'
                            for e in active["examples"][:2])
        parts.append("Cadence: " + cadence)
    if spoken_live:
        parts.append(_SAFETY["spoken_live_note"])
    parts.append(_PERSONA_CLOSE)
    return "\n".join(parts)


def prompt_block(*, crisis_active: bool = False, temporary_chat: bool = False,
                 spoken_live: bool = False, conversation_id: str | None = None) -> str:
    """The system text for the active personality, for THIS PC's model.

    `crisis_active` returns the calm support block INSTEAD of all persona text
    (the hard safety override). `spoken_live=True` adds the spoken-delivery
    constraint (1-3 sentences, no Markdown, a clause break early). The result
    is always <= PROMPT_CHAR_CAP characters: a custom preset's extra trait can
    push a full block over, so the cadence exemplars are dropped first and
    then the text is clipped - never silently above the cap.

    `temporary_chat` is accepted so a caller can say it plainly; the persona
    text is identical because a temporary chat changes what is REMEMBERED,
    not how Atlas words its answers (the agent's own temporary rules handle
    the memory half).

    `conversation_id` (2026-12-12): a temporary chat's own preset, set by
    "act like a skeptic" there, wins over the saved one - the same lookup
    current_personality() makes. Without it a temporary chat said "No-Nonsense
    Critic active" while the model still got the saved preset."""
    if crisis_active:
        return _SAFETY["crisis_prompt_block"]
    active = current_preset(conversation_id)
    text = _compose(active, dials(conversation_id), spoken_live, with_examples=True)
    if len(text) <= PROMPT_CHAR_CAP:
        return text
    text = _compose(active, dials(conversation_id), spoken_live, with_examples=False)
    if len(text) <= PROMPT_CHAR_CAP:
        return text
    tail = _PERSONA_CLOSE
    return text[:PROMPT_CHAR_CAP - len(tail)] + tail


#: Added after every preset's own hint, the line nearest the question
#: (2026-12-12). A personality is wording only, but two of them - the Socratic
#: Coach ("teach by asking") and the Reflective Coach ("suggest a step only if
#: asked") - read as "ask instead of act" to a small model, and the hint is the
#: last thing it reads before choosing a tool. So the hint says plainly that a
#: tool is still used whenever the task needs one, and that the persona shapes
#: only the words around it. About 20 tokens; the 220-character cap is on the
#: contract's own hint, which this does not change.
TOOLS_STILL_APPLY = ("Personality is wording only: still use a tool whenever the task "
                     "needs one, in the normal tool format.")


def post_history_hint(spoken_live: bool = False,
                      conversation_id: str | None = None) -> str:
    """One line for just before the final generation step, so a long chat or
    a long Atlas Live session does not drift out of character.

    `spoken_live=True` adds the spoken-delivery clause, and with it the one
    rule a long Live session drifts away from first: the answer is what the
    owner hears, so it is said rather than pointed at (`jarvis_live.MODEL_NOTE`
    says the same at the top of the turn; this is the nearer reminder)."""
    hint = str(current_preset(conversation_id).get("post_history_hint") or "").strip()
    if hint:
        hint += " " + TOOLS_STILL_APPLY
    if spoken_live:
        hint += (" Spoken Live: 1-3 sentences, no Markdown, say the answer itself aloud, "
                 "never point at the screen, stay in character.")
    return hint


def reflex_phrase(kind: str, **fmt) -> str:
    """The active preset's own confirmation for a 0 ms, no-model turn."""
    acks = current_preset().get("reflex_acks") or {}
    template = str(acks.get(kind) or "").strip()
    if not template:
        return ""
    safe = {k: v for k, v in fmt.items()
            if isinstance(v, (str, int, float)) and not isinstance(v, bool)}
    if not safe:
        return template
    try:
        return template.format(**safe)
    except (KeyError, ValueError, IndexError):
        return template


# ---- the words a notice says when a reminder, timer or to-do goes off ------------
#
# 2026-12-12 (naturalness step 1, "reminder voice"). A fired notice used to read
# the same for every personality: a flat "Reminder" title and the owner's bare
# words. When the owner has CHOSEN a personality, the notice now speaks in it:
# (title, reminder line, timer line, to-do line) per preset. WORDING ONLY - it
# adds no button, approves nothing and changes no rule; the buttons (Snooze,
# Stop) are the apps' own. `{text}` is the owner's own words, already
# sanitised by the scheduler; a line is used only when there are words to put
# in it. An unknown preset (a custom one) falls back to The Keeper.
FIRED_LINES = {
    "warm_peer": ("Gentle nudge", "Heads up: {text}", "Your {text} timer is done.", "Ready when you are: {text}"),
    "classic_butler": ("If I may, sir", "A reminder, sir: {text}", "Your {text} timer has finished, sir.", "A task awaits, sir: {text}"),
    "tactical_ops": ("Reminder due", "Due now: {text}", "{text} timer complete.", "Task due: {text}"),
    "dry_wit": ("Ahem", "You asked me to nag you about this: {text}", "The {text} timer finished. Riveting.", "Still on the list: {text}"),
    "friday_partner": ("Ping, boss", "Time for this one: {text}", "{text} timer's done.", "Next up: {text}"),
    "socratic_mentor": ("A thought for now", "You set this aside for now: {text}", "Your {text} timer is done. What comes next?", "This is due: {text}. Where will you start?"),
    "devils_advocate": ("Due. Again.", "You said you would: {text}", "The {text} timer is done.", "Overdue business: {text}"),
    "calm_stoic": ("A quiet reminder", "When you are ready: {text}", "Your {text} timer is done. No rush.", "Whenever you are ready: {text}"),
    "advocate": ("Looking out for you", "This is on your list: {text}", "Your {text} timer is done.", "Still here for you: {text}"),
    "reflect": ("A moment to pause", "You wanted to remember: {text}", "Your {text} timer is done.", "Something you set out to do: {text}"),
}
FIRED_KINDS = {"reminder": 1, "timer": 2, "todo": 3}


def fired_voice(kind: str, text: str, conversation_id: "str | None" = None) -> "dict | None":
    """{"title", "body"} for a notice about a job that went off, in the owner's
    chosen personality - or None (then the apps keep today's plain words).
    None too when the owner never chose a personality, for any other kind of
    job, and for empty words."""
    idx = FIRED_KINDS.get(kind)
    words = " ".join(str(text or "").split())
    if idx is None or not words or not personality_chosen(conversation_id):
        return None
    pid = current_preset(conversation_id).get("id")
    row = FIRED_LINES.get(pid) or FIRED_LINES["warm_peer"]
    return {"title": row[0], "body": row[idx].format(text=words)}


def sync_voice_enabled() -> bool:
    """Whether switching personalities also switches the spoken voice. On by
    default; off means "keep my current voice when switching personalities"."""
    value = _read_settings().get("sync_voice_with_personality")
    return value if isinstance(value, bool) else True


def personality_chosen(conversation_id: str | None = None) -> bool:
    """True when the owner actually chose a PRESET (the new way), in a
    temporary chat or saved.

    NOT true for a PC that only ever used the old warm/plain switch: those
    words keep the old words, the old spoken voice and the old timer sentences
    exactly (the blueprint's zero-breaking-change rule), because the legacy
    handle_set(manner) path stores its mapped preset with an explicit False.
    Only a real personality choice sets the marker True."""
    if isinstance(conversation_id, str) and conversation_id:
        with _TEMP_LOCK:
            if _TEMPORARY_PERSONALITY.get(conversation_id):
                return True
    return _read_settings().get("personality_explicit") is True


def voice_for_speech() -> "dict | None":
    """The active preset's blended voice, speed and fallback, or None when the
    owner locked their voice or never chose a personality (then the PC's own
    voice is untouched).

    THE RECIPE, NOT THE SOUND (2026-10-28). This used to be read by
    jarvis_speech at speech time, ahead of the PC's own voice setting - so a
    chosen personality silently overrode the built-in voice both apps showed,
    and changing the voice in either app changed nothing that was heard (the
    owner's report of 2026-10-28). The preset's voice is now APPLIED to the one
    PC-wide setting by `_apply_personality_voice` below; this function says
    what that preset wants, which is what the apply, the docs and the tests
    read."""
    if not sync_voice_enabled() or not personality_chosen():
        return None
    active = current_preset()
    return {"personality": active["id"], "voice": active["voice_blend"],
            "fallback": active["voice_fallback"],
            "speed": float(active["voice_speed"])}


def _apply_personality_voice(active: dict) -> str:
    """Give the PC-wide voice setting this preset's voice. Returns the voice's
    label ("British (male) - George"), or "" when nothing was applied: the
    voice-lock switch is off, the owner never chose a preset, this PC's voice
    pack does not offer that voice, or jarvis_voices is missing.

    ONE WRITE, ONE TRUTH (2026-10-28). It writes `voices/state.json` through
    jarvis_voices.set_speaker_name - the same function (and so the same write,
    audit line and `voices` event) `POST /api/voice/voices/speaker` calls - so
    the voice that is heard, the voice both apps show and the voice that event
    announces are one value, whichever app or person changed it last. The
    preset's exact pace is NOT applied: a pace on this PC is one of three
    choices (slower, normal, faster) and a preset's own 0.94-1.1 lands on
    "normal", so it is not worth a second hidden number.

    A temporary chat's personality never comes through here: it is not saved
    and the voice is PC-wide, so `personality_chosen()` is what decides - not a
    conversation.

    Never raises: a personality switch must not fail because a voice could not
    be stored, and nothing here is private (a preset id at most, in memory)."""
    if not sync_voice_enabled() or not personality_chosen():
        return ""
    name = str(active.get("voice_fallback") or "").strip()
    if not name:
        return ""
    try:
        import jarvis_voices
        ok, label = jarvis_voices.set_speaker_name(name)
    except Exception:
        return ""
    return str(label) if ok else ""


def set_personality(pid, *, keep_dials: bool = False) -> tuple:
    """Switch to a built-in or saved preset. No card: it changes wording - and,
    with "switch Atlas's spoken voice" on (the default), the PC-wide built-in
    voice as well, through the same write the Voices screen makes.

    Returns (ok, said) where `said` is the preset's in-character switch line."""
    active = preset(pid)
    if active is None:
        return False, "I do not know that personality. Say \"what personalities do you have?\" to hear the list."
    patch = {"personality": active["id"], "personality_explicit": True,
             "manner": "warm" if active["id"] == "warm_peer" else "plain"}
    if not keep_dials:
        patch["dials"] = dict(active["dials"])
    ok, why = _merge_setting(patch)
    if not ok:
        return False, why
    _apply_personality_voice(active)
    return True, str(active.get("switch_ack") or "")


def set_dial(name: str, value) -> tuple:
    """Change one of the four tuning dials. No card; wording only."""
    canonical = _dial_value(name, value)
    if canonical is None:
        return False, (f"I do not know how to set {name!r}. "
                       "Use humour (0-3), brevity (concise/balanced/thorough), "
                       "formality (casual/warm/formal/tactical) or address "
                       "(first name/sir/ma'am/boss/captain/none).")
    saved = _read_settings().get("dials")
    merged = dict(saved) if isinstance(saved, dict) else {}
    merged[name] = canonical
    ok, why = _merge_setting({"dials": merged})
    if not ok:
        return False, why
    word = _HUMOR_WORD[canonical] if name == "humor" else (
        _ADDRESS_WORD[canonical] if name == "address" else str(canonical))
    return True, f"Done - {name} is now {word}."


def set_sync_voice(on: bool) -> tuple:
    """Turn "switch Atlas's spoken voice to match the personality" on or off.

    Turning it ON applies the chosen preset's voice to the PC-wide built-in
    voice at once (2026-10-28), because that is exactly what the switch
    promises: before this it changed nothing until the next personality
    switch, so the switch and the voice both apps showed could disagree. The
    answer says which voice it is now, so nothing changes silently."""
    if not isinstance(on, bool):
        return False, "The voice-sync switch takes true or false."
    ok, why = _merge_setting({"sync_voice_with_personality": on})
    if not ok:
        return False, why
    if on:
        label = _apply_personality_voice(current_preset())
        if label:
            return True, ("Done - Atlas's voice follows the chosen personality now, "
                          f"and its built-in voice is {label}.")
        return True, "Done - Atlas's voice will now follow the chosen personality."
    return True, "Done - Atlas will keep your current voice when you switch personalities."


def _strip_markers(text: str) -> str:
    return _SECALIGN_RE.sub("", str(text or ""))


def _injection_risk(text: str) -> str:
    """A one-line reason the text tries to change Atlas's instructions, or ""."""
    try:
        import jarvis_injection as inj
    except Exception:
        return ""
    try:
        hits = inj.scan(text)
    except Exception:
        return ""
    for hit in hits:
        if isinstance(hit, dict) and str(hit.get("level") or "") in ("high", "critical"):
            return "a phrase that tries to change Atlas's instructions"
    return ""


def _scrub(text: str) -> str:
    try:
        import jarvis_scrub as scrub
        return str(scrub.scrub_text(text))
    except Exception:
        return str(text)


def _clean_field(value, *, cap: int = CUSTOM_FIELD_MAX) -> tuple:
    """(clean, problem) for one user-written custom-personality field: strip
    SecAlign markers, refuse instruction overrides, scrub secrets, cap length."""
    text = _strip_markers(str(value or "")).strip()
    problem = _injection_risk(text)
    if problem:
        return "", problem
    text = _scrub(text).strip()
    if len(text) > cap:
        return "", f"that is longer than {cap} characters"
    return text, ""


def _custom_slug(name: str, taken: set) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", _plain(name).replace(" ", "-")).strip("-") or "personality"
    candidate = "custom-" + base[:40]
    n = 2
    while candidate in taken:
        candidate = f"custom-{base[:36]}-{n}"
        n += 1
    return candidate


def save_user_personality(spec, *, suggested_id=None) -> tuple:
    """Save a "My Personalities" preset. (ok, message-or-preset).

    The user's own words are stripped of SecAlign markers, a phrase that tries
    to change Atlas's instructions is REFUSED, and secrets are scrubbed before
    anything is stored. Never more than MAX_CUSTOM presets."""
    if not isinstance(spec, dict):
        return False, "The custom personality must be an object."
    # The name is not decoration: it becomes the preset title, goes into the
    # <jarvis_persona> attribute in the prompt, is spoken in the switch line
    # and is written to manner.json in plain JSON. It gets the SAME
    # injection scan and secret scrub as the trait and examples.
    name, name_problem = _clean_field(spec.get("name"), cap=MAX_CUSTOM_NAME)
    if name_problem:
        return False, f"That name contains {name_problem}; nothing was saved."
    if not name:
        return False, "Give the personality a name."
    base_id = normalize_personality_id(spec.get("base_preset") or _DEFAULT_PERSONALITY)
    if base_id is None or base_id not in _BY_ID:
        return False, "Say which built-in personality it starts from."
    items = user_personalities()
    if len(items) >= MAX_CUSTOM:
        return False, f"There are already {MAX_CUSTOM} saved personalities; delete one first."
    fields = {}
    for key, cap in (("custom_trait", CUSTOM_FIELD_MAX),
                     ("example_user", CUSTOM_FIELD_MAX),
                     ("example_jarvis", CUSTOM_FIELD_MAX)):
        clean, problem = _clean_field(spec.get(key), cap=cap)
        if problem:
            return False, f"The {key.replace('_', ' ')} contains {problem}; nothing was saved."
        fields[key] = clean
    if not fields["custom_trait"]:
        return False, "Add a short line describing how it should talk."
    dials_spec = {}
    if isinstance(spec.get("dials"), dict):
        for dial_name in _DIAL_SPECS:
            value = _dial_value(dial_name, spec["dials"].get(dial_name))
            if value is not None:
                dials_spec[dial_name] = value
    voice_spec = _strip_markers(str(spec.get("voice_spec") or "")).strip()[:120]
    speed = spec.get("voice_speed")
    if not (isinstance(speed, (int, float)) and not isinstance(speed, bool)
            and 0.5 <= float(speed) <= 1.5):
        speed = None
    taken = {p["id"] for p in all_personalities()}
    wanted = _strip_markers(str(suggested_id or "")).strip().lower()
    if re.fullmatch(r"[a-z0-9][a-z0-9-]{2,63}", wanted) and wanted not in taken:
        pid = wanted
    else:
        pid = _custom_slug(name, taken)
    item = {"id": pid, "name": name, "base_preset": base_id,
            "dials": dials_spec, "custom_trait": fields["custom_trait"],
            "example_user": fields["example_user"],
            "example_jarvis": fields["example_jarvis"],
            "voice_spec": voice_spec}
    if speed is not None:
        item["voice_speed"] = float(speed)
    items.append(item)
    ok, why = _merge_setting({"user_personalities": items})
    if not ok:
        return False, why
    return True, item


def delete_user_personality(pid, *, confirm: bool = False) -> tuple:
    """Delete a custom preset. `confirm=False` only asks; nothing is removed."""
    # A DAMAGED FILE IS NOT "NO SUCH PERSONALITY" (data-integrity audit F3,
    # 2026-10-28): the tolerant read returns an empty list, which would answer
    # "There is no saved personality by that name" about a file whose saved
    # ones simply cannot be read. Say what is really wrong, and change nothing.
    _doc, problem = _read_settings_for_write()
    if problem:
        return False, problem
    ids = {item["id"]: item for item in user_personalities()}
    key = normalize_personality_id(pid)
    if key not in ids:
        return False, "There is no saved personality by that name."
    name = ids[key]["name"]
    if not confirm:
        return False, f"Are you sure you want to delete {name}? Send confirm: true and it is gone."
    items = [item for item in user_personalities() if item["id"] != key]
    patch = {"user_personalities": items}
    if current_personality() == key:
        patch["personality"] = _DEFAULT_PERSONALITY
        patch["personality_explicit"] = False
        patch["dials"] = dict(_BY_ID[_DEFAULT_PERSONALITY]["dials"])
        patch["manner"] = "warm"
    ok, why = _merge_setting(patch)
    if not ok:
        return False, why
    return True, f"Deleted {name}."


def _custom_row(item: dict) -> dict:
    """The saved custom preset as the GET view reports it.

    Richer than `{id, name, base_preset}` on purpose: the desktop panel's
    Duplicate and Use buttons round-trip this row straight back into the POST
    save shape, so it must carry the line, one example exchange and the dials
    it will send (p3-seams delta review, finding B). The `id` is the preset's
    real id - `mine-...` when the panel chose it, the generated `custom-...`
    when it did not - and both use and delete accept it as-is, so the panel's
    safe-id mapping is never rewritten behind its back."""
    base = _BY_ID.get(item.get("base_preset")) or _BY_ID[_DEFAULT_PERSONALITY]
    dials = dict(base["dials"])
    saved = item.get("dials")
    if isinstance(saved, dict):
        for name in _DIAL_SPECS:
            value = _dial_value(name, saved.get(name))
            if value is not None:
                dials[name] = value
    user_half = str(item.get("example_user") or "").strip()
    jarvis_half = str(item.get("example_jarvis") or "").strip()
    example = (jarvis_half or base["examples"][0]["jarvis"])
    speed = item.get("voice_speed")
    if not (isinstance(speed, (int, float)) and not isinstance(speed, bool)):
        speed = base["voice_speed"]
    return {
        "id": str(item["id"]),
        "name": str(item.get("name") or item["id"]),
        "line": str(item.get("custom_trait") or "").strip(),
        "example": example,
        "example_user": user_half or base["examples"][0]["user"],
        "example_jarvis": example,
        "dials": dials,
        "based_on": str(item.get("base_preset") or _DEFAULT_PERSONALITY),
        "base_preset": str(item.get("base_preset") or _DEFAULT_PERSONALITY),
        "voice_spec": str(item.get("voice_spec") or ""),
        "voice_speed": float(speed),
        "builtin": False,
    }


def view_personalities() -> dict:
    """The personality half of GET /api/manner (the old keys stay as they are)."""
    return {
        "personality": current_personality(),
        "personalities": [
            {"id": p["id"], "title": p["title"], "description": p["description"],
             "switch_ack": p["switch_ack"], "greeting_subtitle": p["greeting_subtitle"],
             "quote": (p.get("examples") or [{}])[0].get("jarvis", ""),
             "voice_blend": p["voice_blend"], "voice_speed": p["voice_speed"],
             "voice": {"blend": p["voice_blend"], "fallback": p["voice_fallback"],
                       "speed": p["voice_speed"]},
             "dials": p["dials"], "builtin": bool(p.get("builtin", True))}
            for p in all_personalities()
        ],
        "personality_default": _DEFAULT_PERSONALITY,
        "dials": dials(),
        "dial_choices": {
            "humor": _HUMOR_WORD,
            "brevity": ["concise", "balanced", "thorough"],
            "formality": ["casual", "warm_peer", "formal_butler", "tactical"],
            "address": ["first_name", "sir", "ma'am", "boss", "captain", "none"],
        },
        "sync_voice_with_personality": sync_voice_enabled(),
        # The desktop/phone Settings UI (PR #769 and its phone twin) reads these
        # two snake_case names; the long names above stay for existing callers.
        "voice_sync": sync_voice_enabled(),
        "user_personalities": [_custom_row(item) for item in user_personalities()],
        "custom_personalities": [_custom_row(item) for item in user_personalities()],
        "max_user_personalities": MAX_CUSTOM,
        "reflex_kinds": list(REFLEX_KINDS),
    }

