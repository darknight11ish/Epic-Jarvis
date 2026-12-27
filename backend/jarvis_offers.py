"""jarvis_offers.py - the one place that decides whether Atlas says something
nobody asked for: a short question about a new feature ("The face has been
following the weather. Do you like it?") or a tool that fits what the owner is
doing ("Want me to tell you when that email arrives?").

NEW MODULE, shipped whole. No patch: the ready plug-in plugins/ready/offers
names it and install() wraps the handler the way jarvis_promise.install does.
docs/JARVIS-API.md, "When Atlas speaks up".

THE OWNER'S ASK (2026-12-23): features beyond the core start on "especially the
visual, with atlas occasionally asking when a new feature is used if the user
likes it and wants to adjust it", and "Make sure it's not annoying and that a
lot of thought is put into this. Also, look at intelligent tool suggestions
too." Shown a design, they picked "One a day".

WHAT WAS WRONG BEFORE. Fifteen kinds of offer existed and only the five that
are cards obeyed the daily number in Settings. The rest were lines glued to the
end of an answer, each with its own memory, so three could land in one evening.
The phone's and desktop's "tips" matched one bare word ("remember", "price").

HOW IT WORKS NOW
  * Nothing is glued to an answer any more. A module that has something to offer
    hands it to hold(); the feature questions and the tool ideas live here.
  * The app asks POST /api/offers {"pause": true} once, a few seconds after an
    answer has finished and only while the owner is not typing or talking. This
    module answers with ONE offer or null, and the app draws a small card (or
    says it, in Atlas Live).
  * jarvis_backoff counts it: one a day for everything together (0, 1 or 3 in
    Settings, by chat or in Live), never in Quiet, Standby or quiet hours.
  * A button only types ordinary words into the chat for the owner. So does
    saying them: "yeah keep it", "a bit calmer", "turn that off". The words go
    through jarvis_quick and that setting's own rules; this module changes no
    setting itself and calls no gate.

STORY CHECK-INS (2026-12-25). Only for people jarvis_story_people.due() gives
back: the owner chose how often. Asked once in each period; "not now" notes it
as looked at, so it waits a whole period. Same daily number, same quiet rules.
What is spoken names nobody.

WHEN IT STAYS QUIET, EVEN WITH SOMETHING TO SAY
  private or temporary chats; for a day after a crisis turn; after words about
  a loss, an illness or money trouble; when the answer itself ended on a
  question; in the middle of a back-and-forth; while a video, a lesson, a quiz
  or a focus session is running; while an approval card waits; for 30 days
  after three offers in a row were ignored or turned down.

FEATURE QUESTIONS. Any backend module lists its features in CHECK_INS (the
shape is with FEATURES below). One is asked about after it was used on three
different days, never twice once answered, once more after two weeks if it was
ignored, and one per family every two weeks. Changing its setting by hand
counts as an answer: they have clearly found it.

TOOL IDEAS rest only on what the owner just typed or said to Atlas, matched by
whole phrases (IDEAS). They read no screen, no other app, and no chat history.
A phrase that fits is used at that pause or never. "No" keeps an idea quiet for
1 day, then 7, then 30 (jarvis_backoff's own rule); using the tool, or saying
yes once, ends it for good.

WHAT IS KEPT: offers.json in the Jarvis settings folder (JARVIS_OFFERS_FILE
overrides it): feature ids with day dates, idea ids with times, three switches
and the quiet-until time. Repeated reminders are counted by a hash. Never a
word the owner said. What is waiting right now is in memory only. A damaged
file means no offers.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Optional

try:
    import jarvis_framework as fw  # type: ignore
except Exception:  # noqa: BLE001
    fw = None

ROUTE = "/api/offers"
FILE_NAME = "offers.json"

#: A feature is asked about after use on this many different days.
DAYS_OF_USE = 3
#: ...and only while it is this new: a question about something they have lived
#: with for months tells nobody anything.
NEW_FOR_DAYS = 120
#: One question per family in this many days, and an ignored one may come back
#: once after as many.
FAMILY_DAYS = 14
ASK_AT_MOST = 2
#: Three ignored or refused in a row: nothing for this long.
SKIPS = 3
QUIET_DAYS = 30
#: An idea they let pass may come back once, this much later.
IDEA_AGAIN_DAYS = 30
#: The same reminder on this many different days is a habit.
REPEAT_DAYS = 3

#: How long after an answer the app's question still belongs to it, and how
#: long an offer waits for its short answer.
PAUSE_SECONDS = 180
OPEN_SECONDS = 15 * 60
#: Another message less than this before the newest one: mid-conversation.
BUSY_SECONDS = 90
#: An offer that fits only THIS moment (a phrase, a first use, trouble with the
#: model) may come in mid-conversation; the others wait for a real pause.
TIMELY = 75

DAY = 86400.0
_LOCK = threading.RLock()

# --------------------------------------------------------------------------
#   The features Atlas may ask about
# --------------------------------------------------------------------------


def _chooses(key):
    """A "let Atlas choose" rule only shows while something is left to Atlas."""
    def on() -> bool:
        import jarvis_face_extras as FX
        v = FX.options()
        return bool(v[key]) and "atlas" in (v["item"], v["place"])
    return on


def _movement_full() -> bool:
    import jarvis_animal as A
    import jarvis_face_extras as FX
    return FX.options()["movement"] == "full" and not A.values()["still"]


def _seasonal() -> bool:
    import jarvis_animal as A
    return A.values()["seasonal"] is True and not A.values()["still"]


#: The features that were there before a module could list its own. Every row,
#: here or in another module's CHECK_INS, has the same shape:
#:   id, family, since (the day it was added), ask (at most 14 words),
#:   keys (settings it owns), words (what they may call it), keep (said when they
#:   keeps it), off (a real sentence that turns it off),
#:   tweaks ((button, words they may say as a|b, a real sentence), ...) up to two,
#:   in_use (looks that are just there: () -> True while on and showing). What
#:   is used on purpose calls note_use(id) instead; what only a device knows
#:   (glass, tab dots, job card) is reported by the app at the pause,
#:   and so is "face": a face row counts only where a face that can do it shows.
#:   days (1 to 3, 3 if left out): how many days of use come first; a holiday
#:   look shows on one.
FEATURES = (
    {"id": "movement", "family": "face", "since": "2026-12-23",
     "ask": "The face moves more freely now. Do you like it?",
     "keys": ("movement",), "words": ("movement", "way the face moves", "moving"),
     "keep": "Great, it keeps moving like this.", "off": "keep the animal still",
     "tweaks": (("Gentler", "gentler|gentle|calmer|slower|softer|subtler|smaller|less", "move gently"),),
     "in_use": _movement_full},
    {"id": "holiday-looks", "family": "face", "since": "2026-12-19",
     "ask": "The face dresses up on holidays. Do you like it?",
     "keys": ("holidays",), "words": ("holiday look", "holiday looks", "holiday outfits", "dressing up"),
     "days": 1, "keep": "Great, the holiday looks stay.", "off": "turn off holiday looks", "tweaks": (),
     "in_use": lambda: _holiday_today()},
    {"id": "by-weather", "family": "face", "since": "2026-12-19",
     "ask": "The face has been dressing for the weather. Do you like it?",
     "keys": ("by_weather",), "words": ("weather look", "weather outfits"),
     "keep": "Great, it keeps following the weather.", "off": "turn off choosing by weather",
     "tweaks": (), "in_use": _chooses("by_weather")},
    {"id": "by-work", "family": "face", "since": "2026-12-19",
     "ask": "The face changes its look with the task. Do you like it?",
     "keys": ("by_work",), "words": ("task look", "outfits by task"),
     "keep": "Great, it keeps following what I'm doing.", "off": "turn off choosing by work",
     "tweaks": (), "in_use": _chooses("by_work")},
    {"id": "seasonal", "family": "face", "since": "2026-12-24",
     "ask": "The face has small seasonal touches, like snow. Do you like them?",
     "keys": ("seasonal",), "words": ("seasonal touches", "season"),
     "keep": "Great, the seasonal touches stay.", "off": "turn off seasonal touches",
     "tweaks": (), "in_use": _seasonal},
    {"id": "glass", "family": "app-look", "since": "2026-12-24", "device": True,
     "ask": "The app has a glass look now. Do you like it?",
     "keys": ("glass",), "words": ("glass", "glass look", "glass widgets"),
     "keep": "Great, the glass look stays.", "off": "turn off glass widgets", "tweaks": ()},
    {"id": "tab_dots", "family": "app-look", "since": "2026-12-24", "device": True,
     "ask": "Small dots show which tabs have something new. Are they useful?",
     "keys": ("tab_dots",), "words": ("dots", "tab dots"),
     "keep": "Great, the dots stay.", "off": "turn off tab dots", "tweaks": ()},
    {"id": "job_card", "family": "app-look", "since": "2026-12-24", "device": True,
     "ask": "A small card shows what I'm working on. Is it useful?",
     "keys": ("job_card",), "words": ("job card", "job cards"),
     "keep": "Great, the card stays.", "off": "turn off job cards", "tweaks": ()},
)


def _holiday_today() -> bool:
    import jarvis_face_extras as FX
    return bool(FX.options()["holidays"]) and bool(FX.now(FX.options()).get("holiday"))


def features() -> dict:
    """{id: row} - the ones above and every loaded jarvis_*.py module's own
    CHECK_INS. A row that is missing something is left out, never half-used."""
    out, rows = {}, []
    for name, mod in sorted(list(sys.modules.items())):
        if name.startswith("jarvis_") and name != __name__ and mod is not None:
            got = getattr(mod, "CHECK_INS", None)
            if isinstance(got, (tuple, list)):
                rows += got
    mine: set = set()
    for r in rows + list(FEATURES):
        try:
            # A module's own row wins over one here for the same setting.
            if check_row(r) == "" and r["id"] not in out and not (r in FEATURES and mine & set(r["keys"])):
                out[r["id"]] = r
                mine |= set(r.get("keys") or ())
        except Exception:  # noqa: BLE001 - a bad row costs itself only
            continue
    return out


def check_row(r) -> str:
    """"" for a usable row, else what is wrong with it. The tests hold every
    registered row to this; at run time a bad one is skipped."""
    for k in ("id", "family", "since", "ask", "keep", "off"):
        if not isinstance(r.get(k), str) or not r[k].strip():
            return f"{k} is missing"
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,39}", r["id"]):
        return "id is not lower case letters, digits and dashes"
    _dt.date.fromisoformat(r["since"])
    if len(r["ask"].split()) > 14 or not r["ask"].endswith("?"):
        return "ask is longer than 14 words or is not a question"
    if len(r.get("tweaks") or ()) > 2 or any(len(t) != 3 for t in r.get("tweaks") or ()):
        return "tweaks is up to two of (button, words, sentence)"
    if r.get("days", 3) not in (1, 2, 3):
        return "days is 1, 2 or 3"
    return ""


# --------------------------------------------------------------------------
#   The tools Atlas may point out
# --------------------------------------------------------------------------

_WHO = r"(?P<x>(?:the |my )?[a-z][\w'&.-]*(?: [a-z][\w'&.-]*){0,2}?)"
_NOBODY = {"him", "her", "them", "it", "you", "anyone", "anybody", "someone", "somebody", "me", "us",
           "that", "this", "work", "everyone", "the", "my", "a", "today", "yesterday", "atlas"}
_THING = r"(?P<x>(?:the |a |an |my |that |this |some )?[a-z0-9][\w'&.+-]*(?: [\w'&.+-]+){0,5}?)"
_MAIL = r"(?:e-?mails?|mails?|messages? by email)"


def _rx(*alts) -> "re.Pattern":
    return re.compile(r"(?:" + "|".join(alts) + r")", re.IGNORECASE)


def _email_ready() -> bool:
    import jarvis_email
    return bool(jarvis_email._configured())


def _no_jobs(kind):
    def can() -> bool:
        import jarvis_schedule as S
        return not S.get().jobs_of(kind)
    return can


#: id -> (whole-message patterns, the offer, the button, the sentence a yes
#:        runs, the chat intents that show they know the tool, may it be offered)
#: {x} is what the pattern caught, in the owner's own words and capitals.
IDEAS = {
    "email-watch": (
        _rx(r"(?:has |did |have )" + _WHO + r" (?:e-?mail(?:ed)?|repl(?:y|ied)|written|write)(?: to)?(?: me)?(?: back)?(?: yet)",
            r"(?:is there |are there |do i have |did i get |have i got )?any(?:thing)?(?: new)? (?:" + _MAIL + r"|reply) from (?P<x2>"
            + _WHO[6:-1] + r")(?: yet)",
            r"(?:i'?m |i am )?(?:still )?waiting (?:for|on) (?:an |the |that )?(?:" + _MAIL + r"|reply|answer) from (?P<x3>"
            + _WHO[6:-1] + r")(?: by email)?"),
        "Want me to tell you when an email from {x} arrives?", "Yes, tell me",
        "tell me when an email from {x} arrives", ("tellme_email",), _email_ready),
    "price-watch": (
        _rx(r"(?:i'?m |i am |i'?ll )?(?:still )?(?:wait(?:ing)?|hoping) (?:for|until|till) (?:the price of )?" + _THING
            + r" (?:to )?(?:goes|go|drops?|comes?|is|gets?|be) (?:on sale|down in price|down|cheaper)",
            r"(?:i'?d |i would |i'?ll |i will |might |i might )?buy (?P<x2>" + _THING[6:-1]
            + r") (?:if|when|once) (?:it|the price) (?:goes on sale|drops|goes down|gets cheaper|comes down)"),
        "Want me to watch the price of {x} and tell you when it drops?", "Yes, watch it",
        "track the price of {x}", ("price_watch",), None),
    "focus-session": (
        _rx(r"i (?:really |just )?(?:can'?t|cannot|can not) (?:focus|concentrate)(?: (?:today|right now|at all))?",
            r"i (?:keep getting|get|am|'?m)(?: so| too)? distracted(?: (?:today|right now|easily))?",
            r"(?:help me |i need to |i have to |i want to )(?:focus|concentrate)(?: (?:now|today|for a bit|for a while))?"),
        "Want a 25 minute focus session? I'll keep quiet and tell you when it's over.", "Yes, start it",
        "start a focus session for 25 minutes", ("focus_start",), None),
    "watch-video": (
        _rx(r"(?:i'?m |i am )?(?:about to |going to |gonna |let'?s )?watch(?:ing)? (?:this|this video|this one)?:? ?"
            r"(?P<x>https://(?:www\.)?(?:youtube\.com/watch\?v=[\w-]{11}|youtu\.be/[\w-]{11}))(?: (?:now|tonight|later))?"),
        "Want to watch it with me? You can stop and ask about any part.", "Yes, together",
        "watch this video with me {x}", ("watch_video",), None),
    # The two that rest on something done on three different days, not a phrase.
    "daily-briefing": (
        None, "You often check your day in the morning. Want it all in one briefing at 8?", "Yes, at 8",
        "give me my morning briefing every day at 8", ("briefing_set",), _no_jobs("briefing")),
    "repeat-reminder": (
        None, "You've set this reminder on three different days. Want it every day?", "Yes, every day",
        "", (), None),
}

#: What counts as checking the day, for daily-briefing (chat intents).
_MORNING = ("weather_now", "local_calendar_read", "next_up", "briefing_now")

# --------------------------------------------------------------------------
#   Hints (2026-12-27): the "?" button on a screen, and at most one tip a day
# --------------------------------------------------------------------------
#: "off" (no "?" and no tips), "ask" (the "?" only), "daily" (both).
HINT_MODES = ("off", "ask", "daily")

#: In the order the daily tip tries them. "screens" says which screen's "?"
#: shows it (both apps use the same names), "try" is a sentence the owner can
#: send, and "intents" are the chat intents that show they know it already.
#: The apps carry a copy (hints.json); test_offers.py holds it equal.
HINTS = (
    {"id": "make", "screens": ["features", "make"],
     "text": "Describe an idea in your own words, and Atlas shows how to build it.",
     "try": "what can I build with you?", "intents": ["make_own"]},
    {"id": "memory", "screens": ["brain"],
     "text": "Atlas remembers facts you tell it about yourself. You can see them and forget any of them.",
     "try": "what do you remember about me", "intents": ["memory_talk"]},
    {"id": "reminders", "screens": ["reminders", "calendar"],
     "text": "Say what and when, like \"remind me to stretch in 1 hour\". When one goes off, you can snooze it.",
     "try": "what reminders do I have", "intents": ["reminder_list", "reminder_set"]},
    {"id": "face", "screens": ["faces", "appearance"],
     "text": "You can change the face just by asking: calmer, livelier or smaller.",
     "try": "make the face calmer", "intents": ["animal_device"]},
    {"id": "routines", "screens": [],
     "text": "Say \"when I say study time, focus for 30 minutes\" to make your own routine.",
     "try": "what routines do I have", "intents": ["routine_list"]},
    {"id": "timeline", "screens": ["history"],
     "text": "Ask what you were doing on a day, and Atlas puts it together from what's on your PC.",
     "try": "what was I doing yesterday", "intents": ["timeline_phrase"]},
    {"id": "settings", "screens": ["settings"],
     "text": "You can change most settings just by asking, like \"keep your answers short\".",
     "try": "keep your answers short", "intents": ["personality_dial"]},
)

#: A repeating reminder pushed back on this many different days in 14 offers a new time.
SNOOZED_DAYS = 3

#: "Notice when I'm busy or stressed" (off until turned on): only when they say
#: so about themselves, in their own words. Nothing about it is kept: the flag
#: lives as long as that one turn, and it is never put in a prompt or sent on.
_BUSY_WORDS = re.compile(
    r"\b(?:(?:i'?m|i am|i'?ve been|i have been) (?:so |really |very |super |a bit |a little |kind of |pretty )?"
    r"(?:busy|swamped|slammed|stressed(?: out)?|overwhelmed|in a (?:rush|hurry)|rushing|running late)"
    r"|(?:crazy|hectic|busy|stressful) (?:day|week|morning|afternoon|evening))\b", re.I)
#: After one "you sound busy" suggestion, not again for this long.
BUSY_AGAIN_DAYS = 7

# --------------------------------------------------------------------------
#   What is kept
# --------------------------------------------------------------------------


class Unreadable(Exception):
    pass


def path() -> Path:
    env = os.environ.get("JARVIS_OFFERS_FILE")
    if env:
        return Path(env)
    base = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if base:
        return Path(os.path.expanduser(base)) / FILE_NAME
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR) / FILE_NAME
        except Exception:  # noqa: BLE001
            pass
    return Path(os.path.expanduser("~")) / ".openjarvis" / FILE_NAME


def _blank() -> dict:
    return {"version": 1, "questions": True, "ideas": True, "one_a_day": False,
            "uses": {}, "settled": {}, "asked": {}, "family": {}, "idea": {}, "known": {},
            "repeat": {}, "skips": 0, "quiet_until": 0.0,
            "hints": "daily", "snoozes": {}, "notice_busy": False}


def _read() -> dict:
    try:
        raw = path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return _blank()
    except OSError as exc:
        raise Unreadable(str(exc)) from exc
    out = _blank()
    try:
        doc = json.loads(raw)
        for k, d in out.items():
            v = doc.get(k, d)
            if isinstance(d, float):
                v = float(v)
            if type(v) is not type(d):
                raise ValueError(k)
            out[k] = v
    except Exception as exc:  # noqa: BLE001
        raise Unreadable(str(exc)) from exc
    return out


def _write(st: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(st, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _day(now: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(now))


def _now(now) -> float:
    return float(time.time() if now is None else now)


# --------------------------------------------------------------------------
#   Being told what happened
# --------------------------------------------------------------------------


def _used(st: dict, fid: str, now: float) -> bool:
    if fid in st["settled"]:
        return False
    days, today = st["uses"].setdefault(fid, []), _day(now)
    if today in days or len(days) >= 7:
        return False
    days.append(today)
    return True


def note_use(fid: str, now: Optional[float] = None) -> None:
    """A feature was really used. Counts once a day, keeps no words. For any
    module; never raises."""
    try:
        with _LOCK:
            st = _read()
            if _used(st, str(fid), _now(now)):
                _write(st)
    except Exception:  # noqa: BLE001
        pass


def _settle(st: dict, fid: str, how: str, now: float) -> None:
    st["settled"][fid] = f"{how} {_day(now)}"
    st["uses"].pop(fid, None)


def changed(keys, now: Optional[float] = None) -> None:
    """The owner changed these settings themselves, so the features they belong to
    are never asked about. Never raises."""
    try:
        keys = set(keys)
        hit = [i for i, r in features().items() if keys & set(r.get("keys") or ())]
        if not hit:
            return
        with _LOCK:
            st = _read()
            fresh = [i for i in hit if i not in st["settled"]]
            for i in fresh:
                _settle(st, i, "changed", _now(now))
            if fresh:
                _write(st)
    except Exception:  # noqa: BLE001
        pass


# --------------------------------------------------------------------------
#   The turn (in memory only)
# --------------------------------------------------------------------------

#: conversation -> {"at", "before", "done", "live", "why_not", "held": [...]}
_TURNS: dict = {}
_LAST: dict = {"conversation": None, "times": []}
#: conversation -> the offer waiting for a short answer.
_OPEN: dict = {}
#: What the last offer was, for "why did you suggest that?".
_WHY: dict = {"why": "", "at": 0.0}

_HARD = _rx(r"\b(?:died|passed away|funeral|grie(?:f|ving)|cancer|diagnos\w+|miscarr\w+|chemo\w*|hospice|"
            r"divorc\w+|broke up|break-?up|laid off|got fired|lost my job|evict\w+|bankrupt\w*|overdue|"
            r"in debt|panic attack|depress\w+|anxiety|can'?t cope|crying|emergency|hospital)\b")


def _norm(text) -> str:
    t = " ".join(str(text or "").replace("’", "'").split()).strip(" .!?,")
    return re.sub(r"^(?:(?:hey |ok |okay )?atlas|hey|ok|okay|um|uh|well|so)[, ]+(?=\S)", "", t, flags=re.I).strip(" .!?,")


def new_turn(conversation, words, *, now: Optional[float] = None) -> None:
    """A message has arrived (jarvis_quick.answer_turn, before anything answers
    it). `words` None or "": private, temporary, or not the owner's own words -
    then the turn is known, and quiet. Never raises."""
    try:
        now, conv = _now(now), str(conversation or "")
        with _LOCK:
            old = _TURNS.pop(conv, None)
            if len(_TURNS) > 50:
                _TURNS.clear()
            t = {"at": now, "before": old["at"] if old else 0.0, "done": 0.0, "live": False,
                 "why_not": "" if words else "not_yours", "held": []}
            _TURNS[conv] = t
            _LAST["conversation"] = conv
            _LAST["times"] = [x for x in _LAST["times"] if now - x < 600] + [now]
            o = _OPEN.get(conv)
            if o and now - o["at"] > OPEN_SECONDS:
                _OPEN.pop(conv, None)
            if words:
                if _HARD.search(words):
                    t["why_not"] = "hard_moment"
                else:
                    _find_ideas(t, words)
                    if _BUSY_WORDS.search(str(words).replace("\u2019", "'")):
                        t["busy_words"] = True
    except Exception:  # noqa: BLE001
        pass


def _find_ideas(t: dict, words: str) -> None:
    said = _norm(words)
    said = re.sub(r"[, ]+(?:please|thanks|thank you)$", "", said, flags=re.I)
    if not said or len(said) > 160:
        return
    for iid, (rx, *_rest) in IDEAS.items():
        m = rx.fullmatch(said) if rx is not None else None
        if not m:
            continue
        got = next((v for k, v in m.groupdict().items() if v), "")
        if iid != "watch-video" and got.lower() in _NOBODY:
            continue
        t["idea"] = (iid, got.strip())
        return


def hold(conversation, kind: str, make: Callable, *, score: int, buttons=(), why: str = "",
         fp: str = "") -> None:
    """Another module has something to offer after this answer. `make(live)` is
    called only if it is the one chosen, and returns the words or "" (so its own
    "said once" marks are made only when it is really said). Never raises."""
    try:
        with _LOCK:
            t = _TURNS.get(str(conversation or ""))
            if t is not None:
                t["held"].append({"kind": kind, "make": make, "score": int(score),
                                  "buttons": list(buttons), "why": why, "fp": fp})
    except Exception:  # noqa: BLE001
        pass


def note_turn(conversation, *, live: bool = False, private: bool = False, crisis: bool = False,
              answer: str = "", intent: str = "", fields: Optional[dict] = None,
              app_setting: Optional[dict] = None, now: Optional[float] = None) -> None:
    """The answer to this conversation's newest message is finished. `answer` is
    read only for whether it ends on a question; `intent` and `fields` are what
    the fast path understood, so a tool they already use is never pointed out.
    Never raises."""
    try:
        now, conv = _now(now), str(conversation or "")
        with _LOCK:
            t = _TURNS.get(conv)
            if t is None:
                return
            t["done"], t["live"] = now, bool(live)
            if private or crisis:
                t["why_not"] = "crisis" if crisis else "not_yours"
                t["held"], t["idea"] = [], None
            elif str(answer or "").rstrip(" \n\"')*").endswith("?"):
                t["why_not"] = t["why_not"] or "answer_asks"
            if app_setting and app_setting.get("key"):
                key = app_setting["key"]
                changed(EXTRAS if key == "visual_extras" else (key,), now)
            st, dirty = _read(), False
            if crisis:
                st["quiet_until"], dirty = max(st["quiet_until"], now + DAY), True
            if t["why_not"] in ("not_yours", "crisis"):
                if dirty:
                    _write(st)
                return
            for iid, row in IDEAS.items():
                if intent and intent in row[4] and iid not in st["known"]:
                    st["known"][iid], dirty = _day(now), True
            for h in HINTS:
                iid = "hint:" + h["id"]
                if intent and intent in h["intents"] and iid not in st["known"]:
                    st["known"][iid], dirty = _day(now), True
            dirty = _note_repeats(st, t, intent, fields or {}, now) or dirty
            if dirty:
                _write(st)
    except Exception:  # noqa: BLE001
        pass


def _note_repeats(st: dict, t: dict, intent: str, f: dict, now: float) -> bool:
    key, idea = "", None
    if intent in _MORNING and 4 <= time.localtime(now).tm_hour < 11:
        key, idea = "morning", ("daily-briefing", "")
    elif intent == "reminder_set" and getattr(f.get("when"), "at", None) and not getattr(f.get("when"), "rule", None):
        text = " ".join(str(f.get("text") or "").split())
        if text and len(text) <= 80:
            key = "r:" + hashlib.sha256(text.lower().encode("utf-8")).hexdigest()[:16]
            at = time.localtime(f["when"].at)
            idea = ("repeat-reminder", f"remind me every day at {at.tm_hour:02d}:{at.tm_min:02d} to {text}")
    if not key:
        return False
    days, today = st["repeat"].get(key, []), _day(now)
    if today not in days:
        days = [d for d in days if (_dt.date.fromisoformat(today) - _dt.date.fromisoformat(d)).days <= 14] + [today]
        st["repeat"][key] = days[-REPEAT_DAYS:]
        for k in list(st["repeat"])[:-60]:
            st["repeat"].pop(k)
    if len(days) >= REPEAT_DAYS and not t.get("idea"):
        t["idea"] = idea
    return True


# --------------------------------------------------------------------------
#   The pause
# --------------------------------------------------------------------------


def _true(fn) -> bool:
    try:
        return bool(fn())
    except Exception:  # noqa: BLE001
        return False


def _in_the_middle() -> str:
    """What is going on that an offer would interrupt, or "". Only modules that
    are already loaded are asked: a module nobody has loaded is not running."""
    M = sys.modules
    if "jarvis_watch_along" in M and _true(lambda: M["jarvis_watch_along"].active()):
        return "video"
    if "jarvis_tutor" in M and _true(lambda: M["jarvis_tutor"].status()["open"]):
        return "lesson"
    if "jarvis_quiz_tool" in M and _true(lambda: M["jarvis_quiz_tool"]._STATE["qid"]):
        return "quiz"
    if "jarvis_focus" in M and _true(lambda: M["jarvis_focus"].is_on()):
        return "focus"
    if "jarvis_gate" in M:
        try:
            if M["jarvis_gate"].pending():
                return "card_waiting"
        except Exception:  # noqa: BLE001 - cannot tell: stay quiet
            return "card_waiting"
    return ""


def _parts(words: str) -> tuple:
    """(text, buttons) from words that end in a numbered list ("1. Yes"): the
    list becomes buttons that say the choice, and the "answer with" help goes."""
    head, buttons = [], []
    for line in str(words or "").splitlines():
        m = re.match(r"^\s*\d\. (.+)$", line)
        if m:
            full = m.group(1).strip()
            buttons.append({"label": full, "send": re.split(r" - asks you | \(how it is now\)", full)[0].strip()})
        elif not buttons and line.strip():
            head.append(line.strip())
    return " ".join(head), buttons


def _feature(st: dict, now: float, device_on) -> Optional[dict]:
    """The feature question that is due, or None. Marks today's use of the looks
    that are simply there."""
    rows, today, dirty = features(), _dt.date.fromisoformat(_day(now)), False
    for i, r in rows.items():
        if r["family"] == "face" and "face" not in device_on:
            continue
        if r.get("in_use") and i not in st["settled"] and _true(r["in_use"]):
            dirty = _used(st, i, now) or dirty
        elif r.get("device") and r["id"] in device_on:
            dirty = _used(st, i, now) or dirty
    if dirty:
        _write(st)
    if not st["questions"]:
        return None
    due = []
    for i, r in rows.items():
        asked = st["asked"].get(i, [0, 0.0])
        if (i in st["settled"] or r["family"] == "face" and "face" not in device_on or len(st["uses"].get(i, ())) < r.get("days", DAYS_OF_USE) or asked[0] >= ASK_AT_MOST
                or asked[0] and now - asked[1] < FAMILY_DAYS * DAY
                or now - float(st["family"].get(r["family"], 0)) < FAMILY_DAYS * DAY
                or (today - _dt.date.fromisoformat(r["since"])).days > NEW_FOR_DAYS):
            continue
        # The one in use most recently, then the one not asked before.
        due.append((st["uses"][i][-1], -asked[0], i))
    if not due:
        return None
    r = rows[max(due)[2]]
    names = [t[0].lower() for t in r.get("tweaks") or ()]
    hint = "Say keep it, " + "".join(n + ", " for n in names) + "or turn it off."
    return {"kind": "feature_question", "score": 50, "id": r["id"], "text": r["ask"],
            "say": r["ask"] + " " + hint, "row": r,
            "buttons": [{"label": "Keep it", "send": "Keep it"}]
            + [{"label": t[0], "send": t[2][:1].upper() + t[2][1:]} for t in r.get("tweaks") or ()]
            + [{"label": "Turn it off", "send": r["off"][:1].upper() + r["off"][1:]}],
            "why": "I asked because it's fairly new, you've been using it, and I hadn't asked yet."}


#: The visual extras an app keeps for itself, all on for a new install.
EXTRAS = ("glass", "tab_dots", "job_card")


def _extras(st: dict, off, now: float) -> Optional[dict]:
    """Once, for an app whose look was saved before the extras started on: it
    keeps what it had, and is asked instead of changed."""
    if len(set(EXTRAS) & set(off)) < 2 or "visual-extras" in st["known"] or st["idea"].get("visual-extras") \
            or any(k in st["settled"] for k in EXTRAS):
        return None
    text = "I have a few small visual extras now: a glass look, dots on tabs and job cards. Want them on?"
    return {"kind": "tool_idea", "score": 45, "id": "visual-extras", "text": text, "say": text,
            "run": "turn on the visual extras", "fp": "tool_idea:visual-extras",
            "buttons": [{"label": "Turn them on", "send": "Turn on the visual extras"},
                        {"label": "No thanks", "send": "No thanks"}],
            "why": "I asked because they're new and this app had saved its look before they came."}


def _idea(st: dict, t: dict, now: float) -> Optional[dict]:
    if not st["ideas"] or not t.get("idea"):
        return None
    iid, got = t["idea"]
    _rx0, text, button, sentence, _known, can = IDEAS[iid]
    seen = st["idea"].get(iid, [0, 0.0])
    if iid in st["known"] or seen[0] >= ASK_AT_MOST or seen[0] and now - seen[1] < IDEA_AGAIN_DAYS * DAY:
        return None
    if can is not None and not _true(can):
        return None
    run = got if iid == "repeat-reminder" else sentence.format(x=got)
    text = text.format(x=got)
    return {"kind": "tool_idea", "score": 65 if _rx0 is None else 75, "id": iid, "text": text, "say": text,
            "run": run, "fp": "tool_idea:" + iid,
            "buttons": [{"label": button, "send": button}, {"label": "No thanks", "send": "No thanks"}],
            "why": ("I suggested it because of what you had just said to me. I don't look at your screen "
                    "or other apps for this.") if _rx0 is not None else
                   "I suggested it because you've done the same thing on three different days."}


def _tip(iid: str, text: str, label: str, send: str, score: int, why: str, **extra) -> dict:
    """An offer answered like a tool idea: the button sends `send`; "no" is kept."""
    return dict({"kind": "tool_idea", "score": score, "id": iid, "text": text, "say": text, "run": send,
                 "fp": "tool_idea:" + iid, "why": why,
                 "buttons": [{"label": label, "send": send}, {"label": "No thanks", "send": "No thanks"}]}, **extra)


def _hint(st: dict) -> Optional[dict]:
    """The next tip not seen yet, and not about something they already use."""
    if st["hints"] != "daily":
        return None
    for h in HINTS:
        iid = "hint:" + h["id"]
        if iid in st["known"] or st["idea"].get(iid):
            continue
        out = _tip(iid, "Tip: " + h["text"], "Try it", h["try"], 30,
                   "Hints are on. Say \"turn off hints\" to hide them.")
        out["buttons"][1] = {"label": "No more hints", "send": "No more hints"}
        return out
    return None


def _quieter(st: dict) -> Optional[dict]:
    """Two suggestions in a row went unused, and they are set to more than one a day."""
    import jarvis_backoff as BO
    if st["skips"] < 2 or st["idea"].get("quieter") or BO.daily_cap() <= 1:
        return None
    return _tip("quieter", "You haven't used my last two suggestions. Want at most one a day?",
                "Yes, fewer", "Fewer suggestions", 80,
                "I asked because the last two went unused.", say_back=True)


def _hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def note_snooze(jid: str, fired: float, due: float) -> None:
    """A daily reminder that went off at `fired` was pushed back to `due`
    (jarvis_schedule.snooze). Only the job's number and the times are kept,
    never its words. Never raises."""
    try:
        late = int(round((float(due) - float(fired)) / 60.0))
        if not 0 < late < 12 * 60:
            return
        at, day = time.localtime(float(fired)), _day(float(fired))
        with _LOCK:
            st = _read()
            row = st["snoozes"].pop(str(jid), None) or {"days": {}}
            row["at"] = _hhmm(at.tm_hour * 60 + at.tm_min)
            row["days"][day] = late                     # the last push of that day counts
            row["days"] = dict(sorted(row["days"].items())[-14:])
            st["snoozes"][str(jid)] = row
            for k in list(st["snoozes"])[:-30]:
                st["snoozes"].pop(k)
            _write(st)
    except Exception:  # noqa: BLE001
        pass


def _busy(st: dict, t: dict, now: float) -> Optional[dict]:
    """They said they are busy or stressed, and asked to have that noticed."""
    seen = st["idea"].get("busy", [0, 0.0])
    if not st["notice_busy"] or not t.get("busy_words") or (seen[0] and now - seen[1] < BUSY_AGAIN_DAYS * DAY):
        return None
    out = _tip("busy", "Sounds like a busy one. Want me to hold my suggestions until tomorrow?",
               "Hold until tomorrow", "Hold suggestions until tomorrow", TIMELY + 1,
               "You asked me to notice when you're busy or stressed, and you said so just now.",
               say_back=True)
    out["buttons"].insert(1, {"label": "Keep answers short", "send": "Keep your answers short"})
    return out


def _timing(st: dict, now: float) -> Optional[dict]:
    """A daily reminder keeps being pushed back by about the same time: offer to
    move it there. Only a suggestion - moving it is their own sentence, with the
    ordinary card."""
    today = _dt.date.fromisoformat(_day(now))
    for jid, row in st["snoozes"].items():
        late = sorted(v for d, v in row.get("days", {}).items()
                      if (today - _dt.date.fromisoformat(d)).days <= 14)
        if len(late) < SNOOZED_DAYS:
            continue
        usual = late[len(late) // 2]
        if usual < 10 or sum(1 for v in late if abs(v - usual) <= 15) < SNOOZED_DAYS:
            continue
        import jarvis_schedule as S
        job = next((j for j in S.get().listed() if j.get("id") == jid), None)
        rule = (job or {}).get("rule") or {}
        if not job or job.get("kind") != "reminder" or job.get("state") != "active" \
                or rule.get("every") != "day" or rule.get("until") or rule.get("at") != row.get("at"):
            continue
        h, m = rule["at"].split(":")
        new = int(h) * 60 + int(m) + 5 * round(usual / 5)
        text = " ".join(str(job.get("text") or "").split())
        iid = f"timing:{jid}:{_hhmm(new % 1440)}"
        if new >= 1440 or not text or len(text) > 60 or iid in st["known"] or st["idea"].get(iid):
            continue
        return _tip(iid, f"You've pushed your \"{text}\" reminder back about {5 * round(usual / 5)} minutes "
                         f"on {len(late)} days. Move it to {_hhmm(new)}?",
                    "Move it", f"Change my {text} reminder to every day at {_hhmm(new)}", 70,
                    "I suggested it because you've snoozed it by about that long on different days.",
                    say_back=True)
    return None


_SINCE = ((60, "a while"), (28, "a month"), (14, "two weeks"), (0, "a week"))


def _story(st: dict, now: float) -> Optional[dict]:
    """A check-in on a person's story, only when the owner chose how often and it
    is time. Asked once in each period, whatever comes back. The spoken words carry
    no name, so people nearby learn nothing."""
    try:
        import jarvis_story_desk as SD
        import jarvis_story_people as SP
        best = None
        for row in SP.due():
            folder = SD._person(row["id"])
            kept = SP.checkin_row(folder, SD._notes(folder))
            asked = st["idea"].get("story:" + row["id"], [0, 0.0])
            if asked[0] and now - asked[1] < SP.EVERY[kept["every"]][1] * DAY:
                continue
            if best is None or (kept["days"] or 0) > best[0]:
                best = (kept["days"] or 0, row)
    except Exception:  # noqa: BLE001 - no Story desk, or it cannot be read: say nothing
        return None
    if best is None:
        return None
    days, row = best
    since = next(words for least, words in _SINCE if days >= least)
    name = row["name"]
    return {"kind": "story_checkin", "score": 40, "id": "story:" + row["id"], "person": row["id"],
            "text": f"It's been {since} since we checked on {name}'s story. Want to look at it together?",
            "say": "One of your family stories is due a check-in. Want to look at it? Say yes or not now.",
            "run": f"check in on {name}'s story",
            "buttons": [{"label": "Yes, let's look", "send": "Yes, let's look"},
                        {"label": "Not now", "send": "Not now"}],
            "why": "I asked because you told me how often to check in about that story."}


def hints_mode() -> str:
    try:
        mode = _read()["hints"]
    except Unreadable:
        return "off"
    return mode if mode in HINT_MODES else "daily"


def pause(body: dict, now: Optional[float] = None) -> dict:
    """{"ok": true, "offer": {...} or null, "why"}: the answer to an app that
    says the owner has paused. At most one offer, and it is counted here."""
    now = _now(now)

    def no(why):
        return {"ok": True, "offer": None, "why": why, "hints": hints_mode()}

    conv = str(body.get("conversation_id") or "")
    with _LOCK:
        t = _TURNS.get(conv)
        if t is None or _LAST["conversation"] != conv or not t["done"] or now - t["done"] > PAUSE_SECONDS:
            return no("no_turn")
        if t.get("looked"):
            return no("asked_already")
        t["looked"] = True                      # one look per answer, whichever app asks
        if body.get("tips_off") is True:
            return no("off_here")
        if t["why_not"]:
            return no(t["why_not"])
        try:
            st = _read()
        except Unreadable:
            return no("unreadable")
        if st["quiet_until"] > now:
            return no("resting")
        middle = _in_the_middle()
        if middle:
            return no(middle)
        live = bool(body.get("live")) or t["live"]
        device_on = [x for x in body.get("on") or () if isinstance(x, str)][:20]
        cands = list(t["held"])
        off = [x for x in body.get("off") or () if isinstance(x, str)][:20]
        def safe(fn):
            try:
                return fn()
            except Exception:  # noqa: BLE001 - one broken suggestion never hides the rest
                return None

        for got in (_idea(st, t, now), _feature(st, now, device_on), _extras(st, off, now), _story(st, now),
                    safe(lambda: _quieter(st)), safe(lambda: _busy(st, t, now)),
                    safe(lambda: _timing(st, now)), _hint(st)):
            if got:
                cands.append(got)
        if live:
            busy = len([x for x in _LAST["times"] if t["at"] - x < BUSY_SECONDS]) >= 3
        else:
            busy = bool(t["before"]) and t["at"] - t["before"] < BUSY_SECONDS
        if busy:
            cands = [c for c in cands if c["score"] >= TIMELY]
        if not cands:
            return no("busy" if busy else "nothing")
        import jarvis_backoff as BO
        why = "busy" if busy else "nothing"
        for c in sorted(cands, key=lambda c: -c["score"]):
            ok, reason = BO.get().may_line(c["kind"], now, fp=_fp(c))
            if not ok:
                why = reason
                continue
            if "make" in c:
                try:
                    words = str(c["make"](live) or "").strip()
                except Exception:  # noqa: BLE001 - an offer that cannot be worded is not made
                    words = ""
                if not words:
                    continue
                text, listed = _parts(words)
                c.update(id=c["kind"], text=text or words, say=words if live else text,
                         buttons=listed or c["buttons"])
                if not c["buttons"]:
                    c["buttons"] = [{"label": "Not now", "send": "Not now"}]
            BO.said(c["kind"], now)
            c["at"] = now
            _OPEN[conv] = c
            _WHY.update(why=c.get("why") or "", at=now)
            st["skips"] += 1                    # taken back by any answer that is not a no
            if st["skips"] >= SKIPS:
                st["quiet_until"], st["skips"] = max(st["quiet_until"], now + QUIET_DAYS * DAY), 0
            if c["kind"] == "feature_question":
                n = st["asked"].get(c["id"], [0, 0.0])[0]
                st["asked"][c["id"]] = [n + 1, now]
                st["family"][c["row"]["family"]] = now
            elif c["kind"] in ("tool_idea", "story_checkin"):
                st["idea"][c["id"]] = [st["idea"].get(c["id"], [0, 0.0])[0] + 1, now]
            _write(st)
            return {"ok": True, "why": "", "hints": hints_mode(),
                    "offer": {"id": c["id"], "kind": c["kind"], "text": c["text"],
                              "say": c["say"], "buttons": c["buttons"]}}
        return no(why)


def _fp(c: dict) -> str:
    if not c.get("fp"):
        return ""
    import jarvis_backoff as BO
    return BO.fingerprint(c["kind"], c["fp"])


# --------------------------------------------------------------------------
#   What the owner says back
# --------------------------------------------------------------------------

_FILL = r"(?:(?:yes|yeah|yep|sure|ok|okay|but|and|maybe|please|can you|could you|just|make|keep|i'?d like|i want|it|them|that|be|" \
        r"to be|a bit|a little|a little bit|slightly|much|way|more|something|the)[, ]+)*"
_KEEP = _rx(r"(?:(?:yes|yeah|yep|yup|sure|ok|okay|absolutely|definitely|please|oh)[, ]+)*(?:(?:i )?(?:do |really |quite )*(?:like|love|enjoy) "
            r"(?:it|them|that)(?: a lot)?|love it|like it|(?:please )?(?:keep|leave) (?:it|them|that)(?: (?:on|as it is|as is|like that|like this|this way))?"
            r"|(?:it'?s|they'?re|that'?s|it is|they are) (?:really |pretty |very )?(?:good|great|nice|fine|cool|fun|cute|useful|perfect|lovely|helpful)"
            r"|looks (?:good|great|nice|cool)|it can stay|they can stay)(?:[, ]+(?:please|thanks|thank you|keep it|yeah|yes))*",
            r"(?:yes|yeah|yep|yup|sure|absolutely|definitely|of course|i do|yes i do|yeah i do)(?:[, ]+(?:please|thanks|thank you|i do))*")
_OFF = _rx(r"(?:(?:no|nope|nah|yeah|yes|please|actually|can you|could you)[, ]+)*(?:(?:turn|switch) (?:it|them|that|this)(?: thing)? off|(?:turn|switch) off (?:it|that|them)"
           r"|off|get rid of (?:it|them|that)|stop (?:it|that|doing that)|remove (?:it|them|that)|take (?:it|them|that) (?:off|away)"
           r"|(?:i )?(?:don'?t|do not) want (?:it|them|that))(?:[, ]+(?:please|thanks|thank you|now))*")
_NO = _rx(r"(?:no|nope|nah|not really|no i don'?t|not a fan|not much|(?:no[, ]+)?i (?:really )?(?:don'?t|do not) (?:really )?(?:like|love) (?:it|them|that)(?: much)?"
          r"|(?:no[, ]+)?i hate (?:it|them|that)|hate it|it'?s annoying|they'?re annoying|it'?s distracting|they'?re distracting)")
_ADJUST = _rx(r"(?:(?:yes|yeah|yep|sure|ok|okay|but|can i|can you|i'?d like to|i want to|let'?s|let me)[, ]+)*"
              r"(?:change|adjust|tweak|customi[sz]e)(?: (?:it|them|that))?(?: a (?:bit|little))?(?: please)?")
_LATER = _rx(r"(?:not now|not right now|later|maybe later|ask me later|another time|skip(?: it)?|dismiss|never ?mind|pass|no thanks?|no thank you)")
_YES = _rx(r"(?:(?:yes|yeah|yep|yup|sure|ok|okay|absolutely|definitely|please)[, ]+)*(?:yes|yeah|yep|yup|sure|ok|okay|absolutely|definitely|of course|please|do it|please do"
           r"|go ahead|sounds good|good idea|great idea|set it up|let'?s do it|do that|i'?d like that|that would be (?:great|good|nice))(?:[, ]+(?:please|thanks|thank you|do it|do that))*")

SAID = {
    "later": "Okay.",
    "no_idea": "Okay, I won't suggest that for a while.",
    "calmer_or_off": "Okay. Would you like it {tweaks}, or off?",
    "off_or_keep": "Okay. Should I turn it off, or leave it as it is?",
    "adjust": "Sure. You can say {tweaks}, or turn it off.",
    "adjust_none": "There isn't a softer setting for this one. I can turn it off, or leave it on.",
    "failed": "I couldn't change that just now, so it's still the way it was.",
    "fewer_1": "I already offer at most one thing a day. Say \"no suggestions\" if you'd like none.",
    "fewer_0": "I'm not suggesting anything on my own right now.",
    "why_none": "I haven't suggested anything lately.",
    "why_tail": " Say \"no suggestions\" if you'd like me to stop.",
}

#: "Turn off tool ideas" is not here: the two switches are ordinary settings rows (jarvis_settings_registry).
_GRAMMAR = {
    "none": _rx(r"no (?:more )?suggestions|stop (?:making )?suggest(?:ions|ing (?:things|stuff|anything))|(?:turn|switch) off (?:the |your |all )?suggestions"
                r"|(?:don'?t|do not) suggest (?:anything|things)(?: anymore| any more)?|stop offering (?:me )?(?:things|stuff)"),
    "fewer": _rx(r"(?:make )?(?:fewer|less) suggestions|suggest (?:things )?less(?: often)?|too many suggestions"),
    "more": _rx(r"(?:make |give me )?more suggestions|suggest (?:things )?more(?: often)?"),
    "questions_off": _rx(r"stop asking (?:me )?(?:about|if i like) (?:the )?(?:new )?(?:features|things)|(?:turn|switch) off (?:the )?(?:new )?feature questions"
                         r"|(?:don'?t|do not) ask (?:me )?(?:about|if i like) (?:the )?new features"),
    "questions_on": _rx(r"(?:start|keep) asking (?:me )?(?:about|if i like) (?:the )?new features(?: again)?|(?:turn|switch) on (?:the )?(?:new )?feature questions"),
    "ideas_off": _rx(r"stop suggesting (?:your )?tools|(?:don'?t|do not) suggest (?:your )?tools"),
    "ideas_on": _rx(r"(?:start|keep) suggesting (?:your )?tools(?: again)?"),
    "hints_ask": _rx(r"no more hints|stop (?:the |giving me )?(?:daily )?hints|(?:only )?(?:give me )?hints (?:only )?when i ask"),
    "hints_off": _rx(r"(?:turn|switch) off (?:the |all |your )?hints|(?:turn|switch) (?:the )?hints off|hide (?:the )?hints"),
    "hints_daily": _rx(r"(?:turn|switch) on (?:the |your )?(?:daily )?hints|(?:turn|switch) (?:the )?hints on"),
    "hold_today": _rx(r"(?:hold|pause) (?:your |the )?suggestions (?:until tomorrow|for (?:today|the rest of the day))"),
    "busy_on": _rx(r"notice when i(?:'?m| am) (?:busy|stressed)(?: or (?:busy|stressed))?"),
    "busy_off": _rx(r"(?:stop noticing|(?:don'?t|do not) notice) when i(?:'?m| am) (?:busy|stressed)(?: or (?:busy|stressed))?"),
    "why": _rx(r"why (?:did|are) you (?:just )?(?:suggest(?:ing)?|offer(?:ing)?|ask(?:ing)?)(?: me)? (?:that|this|it)(?: just now)?"),
}

ON_WORDS = {
    "notice_busy": ("I'll notice when you say you're busy or stressed, and offer to quieten down. "
                    "I won't keep any of it, and nothing changes unless you tap.",
                    "I won't notice when you're busy or stressed."),
    "questions": ("I'll ask now and then whether you like a new feature, at most one thing a day.",
                  "I won't ask about new features any more. Say \"start asking about new features\" to bring it back."),
    "ideas": ("I'll point out a tool when it clearly fits, at most one thing a day.",
              "I won't suggest tools any more. Say \"start suggesting tools\" to bring it back."),
}


def set_on(which: str, on: bool) -> str:
    """The two switches: "questions" and "ideas". Returns the words to say."""
    with _LOCK:
        try:
            st = _read()
        except Unreadable:
            st = _blank()                       # replaced by one that works
        st[which] = bool(on)
        if on:
            st["quiet_until"], st["skips"] = 0.0, 0
        _write(st)
    return ON_WORDS[which][0 if on else 1]


HINT_WORDS = {
    "off": "Hints are off. Say \"turn on hints\" to bring them back.",
    "ask": "No more daily tips. The ? button still has them.",
    "daily": "Hints are on: a ? button on screens, and at most one tip a day.",
}


def hold_today(now: Optional[float] = None) -> str:
    """No suggestions or tips until 7 tomorrow morning."""
    now = _now(now)
    day = _dt.date.fromisoformat(_day(now)) + _dt.timedelta(days=1)
    morning = time.mktime((day.year, day.month, day.day, 7, 0, 0, 0, 0, -1))
    with _LOCK:
        try:
            st = _read()
        except Unreadable:
            st = _blank()
        st["quiet_until"] = max(st["quiet_until"], morning)
        _write(st)
    return "Okay, no suggestions until tomorrow morning."


def set_hints(mode: str) -> str:
    with _LOCK:
        try:
            st = _read()
        except Unreadable:
            st = _blank()
        st["hints"] = mode
        _write(st)
    return HINT_WORDS[mode]


def is_on(which: str) -> bool:
    try:
        return bool(_read()[which])
    except Unreadable:
        return False


def _how_many(n: int, peer, local) -> str:
    import jarvis_settings_registry as R
    out = R.set_nudges_per_day(n, peer=peer, local=local)
    if out.ok and n:
        with _LOCK:
            st = _read()
            st["quiet_until"], st["skips"] = 0.0, 0
            _write(st)
    return out.said


def command(words, *, peer=None, local=None, now: Optional[float] = None) -> Optional[str]:
    """"No suggestions", "stop asking about new features", "why did you suggest
    that?" - whole sentences only. The words to say, or None."""
    said = re.sub(r"[, ]+(?:please|thanks|thank you|atlas)$", "", _norm(words), flags=re.I)
    act = next((k for k, rx in _GRAMMAR.items() if rx.fullmatch(said)), None)
    if act is None:
        return None
    import jarvis_backoff as BO
    if act == "none":
        return _how_many(0, peer, local)
    if act == "more":
        return _how_many(1 if BO.daily_cap() == 0 else 3, peer, local)
    if act == "fewer":
        cap = BO.daily_cap()
        return _how_many(1, peer, local) if cap > 1 else SAID["fewer_1" if cap else "fewer_0"]
    if act == "why":
        if not _WHY["why"] or _now(now) - _WHY["at"] > DAY:
            return SAID["why_none"]
        return _WHY["why"] + SAID["why_tail"]
    if act == "hold_today":
        return hold_today(now)
    which, on = act.split("_")
    if which == "busy":
        return set_on("notice_busy", on == "on")
    if which == "hints":
        return set_hints(on)
    return set_on(which, on == "on")


def _any(words) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " or " + words[-1]


def answer(words, conversation, now: Optional[float] = None) -> Optional[dict]:
    """The owner's short answer to the offer that is waiting in this chat:
    {"say": words} or {"run": a sentence for the ordinary fast path, "ok": call
    when it worked}, or None (not an answer: the turn goes on as usual, and the
    offer is dropped). Never raises."""
    try:
        now, conv, said = _now(now), str(conversation or ""), _norm(words)
        with _LOCK:
            o = _OPEN.get(conv)
            if o is None or not said:
                return None
            if now - o["at"] > OPEN_SECONDS:
                _OPEN.pop(conv, None)
                return None
            _OPEN.pop(conv, None)
            if o["kind"] == "feature_question":
                return _answer_feature(o, said, conv, now)
            if o["kind"] == "tool_idea":
                return _answer_idea(o, said, now)
            if o["kind"] == "story_checkin":
                return _answer_story(o, said, now)
            # Another module's offer: its own words are answered where they
            # always were. Here it only counts as ignored or not.
            if any(said.lower() == str(b["send"]).lower() for b in o["buttons"]) and not (
                    _LATER.fullmatch(said) or re.match(r"(?:no|don'?t|stop|skip)\b", said, re.I)):
                _engaged(now)
            elif _LATER.fullmatch(said) and o["kind"] in ("old_chat", "chat_tidy", "coding_preset_hint"):
                return {"say": SAID["later"]}
            return None
    except Exception:  # noqa: BLE001
        return None


def _engaged(now: float, **settle) -> None:
    """An answer that was not a no: the run of ignored offers is over."""
    st = _read()
    st["skips"] = 0
    if st["quiet_until"] > now + 2 * DAY:       # the 30 days, never the day after a crisis
        st["quiet_until"] = 0.0
    for fid, how in settle.get("features", {}).items():
        _settle(st, fid, how, now)
    for iid in settle.get("ideas", ()):
        st["known"][iid] = _day(now)
    _write(st)


def _answer_feature(o: dict, said: str, conv: str, now: float) -> Optional[dict]:
    r, low = o["row"], said.lower()
    tweaks = r.get("tweaks") or ()

    def run(sentence, how):
        return {"run": sentence, "ok": lambda: _engaged(now, features={r["id"]: how})}

    def ask(text):
        o["at"], o["again"] = now, True
        _OPEN[conv] = o
        _engaged(now)
        return {"say": text}

    if low == r["off"].lower() or _OFF.fullmatch(said):
        return run(r["off"], "off")
    for _label, alts, sentence in tweaks:
        if low == sentence.lower() or re.fullmatch(_FILL + r"(?:" + alts + r")(?: (?:please|one|then|version|of it|of that|of them))*", low):
            return run(sentence, "tweaked")
    if _KEEP.fullmatch(said) or o.get("again") and _LATER.fullmatch(said):
        _engaged(now, features={r["id"]: "kept"})
        return {"say": r["keep"]}
    names = _any([t[0].lower() for t in tweaks]) if tweaks else ""
    if _NO.fullmatch(said):
        if o.get("again"):                      # "calmer, or off?" "no": leave it alone
            _engaged(now, features={r["id"]: "kept"})
            return {"say": "Okay, I left it as it is."}
        return ask(SAID["calmer_or_off"].format(tweaks=names) if tweaks else SAID["off_or_keep"])
    if _ADJUST.fullmatch(said):
        return ask(SAID["adjust"].format(tweaks=names) if tweaks else SAID["adjust_none"])
    if _LATER.fullmatch(said):
        return {"say": SAID["later"]}
    return None


def _answer_idea(o: dict, said: str, now: float) -> Optional[dict]:
    if o.get("say_back"):
        # The fast path cannot run these itself: the button's words go on as an
        # ordinary message (so any card is raised as usual).
        if any(said.lower() == _norm(b["send"]).lower() for b in o["buttons"]
               if not _NO.fullmatch(_norm(b["send"]))):
            _engaged(now, ideas=(o["id"],) if o["id"].startswith("timing:") else ())
            return None
        if _YES.fullmatch(said):
            return {"say": f"Say \"{o['run']}\" and I'll do it."}
    if said.lower() == _norm(o["buttons"][0]["send"]).lower() or _YES.fullmatch(said) or said.lower() == o["run"].lower():
        return {"run": o["run"], "ok": lambda: _engaged(now, ideas=(o["id"],))}
    if _LATER.fullmatch(said) or _NO.fullmatch(said):
        try:
            import jarvis_backoff as BO
            BO.get().declined(_fp(o), now)
        except Exception:  # noqa: BLE001
            pass
        return {"say": SAID["no_idea"]}
    return None


def _answer_story(o: dict, said: str, now: float) -> Optional[dict]:
    if said.lower() == _norm(o["buttons"][0]["send"]).lower() or _YES.fullmatch(said):
        return {"run": o["run"], "ok": lambda: _engaged(now)}
    if _LATER.fullmatch(said) or _NO.fullmatch(said):
        try:                                    # settled for this period
            import jarvis_story_people as SP
            SP.checkin({"person": o["person"], "done": True})
        except Exception:  # noqa: BLE001
            pass
        return {"say": SAID["later"]}
    return None


def opinion(words, now: Optional[float] = None) -> None:
    """"I love the holiday looks", said unasked, answers the question before it
    is put. Never raises."""
    try:
        m = re.fullmatch(r"i (?:really |just |do )*(?:love|like|hate|don'?t like|do not like|can'?t stand) (?:the |your |this |those |these )?(?P<x>.+)",
                         _norm(words).lower())
        if not m:
            return
        x = re.sub(r" (?:on|of) (?:the |your )?(?:face|app)$", "", m.group("x"))
        hit = [i for i, r in features().items() if x in r.get("words", ())]
        if hit:
            with _LOCK:
                st = _read()
                for i in hit:
                    _settle(st, i, "said", _now(now))
                _write(st)
    except Exception:  # noqa: BLE001
        pass


# --------------------------------------------------------------------------
#   The route
# --------------------------------------------------------------------------


def status() -> dict:
    """GET /api/offers: the switches and how many a day. Read-only."""
    import jarvis_backoff as BO
    try:
        st, damaged = _read(), False
    except Unreadable:
        st, damaged = dict(_blank(), questions=False, ideas=False), True
    return {"ok": True, "per_day": BO.daily_cap(), "questions": st["questions"], "ideas": st["ideas"],
            "hints": "off" if damaged else st["hints"], "notice_busy": False if damaged else st["notice_busy"],
            "resting_until": st["quiet_until"] if st["quiet_until"] > time.time() else None, "damaged": damaged}


def handle_post(body, now: Optional[float] = None) -> tuple:
    """(code, answer). {"pause": true, "conversation_id", "device", "live",
    "on" / "off": [looks this app has on, or still has off from before],
    "tips_off"} asks for an offer. {"questions": bool} or {"ideas": bool} is
    either switch.
    {"claim": "project_offer"} asks whether the app's own question may be shown,
    and counts it."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "Send a JSON object."}
    if body.get("pause") is True:
        return 200, pause(body, now)
    if "claim" in body:
        if body["claim"] != "project_offer":
            return 400, {"ok": False, "error": "That is not an offer an app makes."}
        import jarvis_backoff as BO
        ok = BO.may_line("project_offer", now)
        if ok:
            BO.said("project_offer", now)
        return 200, {"ok": True, "may": ok}
    if "hints" in body:
        if body["hints"] not in HINT_MODES:
            return 400, {"ok": False, "error": "\"hints\" must be off, ask or daily."}
        said = set_hints(body["hints"])
        return 200, dict(status(), said=said, message=said)
    for which in ("questions", "ideas", "notice_busy"):
        if which in body:
            if not isinstance(body[which], bool):
                return 400, {"ok": False, "error": f"\"{which}\" must be true or false."}
            said = set_on(which, body[which])
            return 200, dict(status(), said=said, message=said)
    return 400, {"ok": False, "error": "Send \"pause\", \"claim\", \"questions\", \"ideas\", \"notice_busy\" or \"hints\"."}


def one_a_day() -> bool:
    """Once per PC: an owner who still has the old shipped "up to three a day"
    gets the one a day they picked on 2026-12-24. Whatever they set after that is
    theirs. True when it changed something. Never raises."""
    try:
        with _LOCK:
            st = _read()
            if st["one_a_day"]:
                return False
            import jarvis_backoff as BO
            import jarvis_limits as JL
            did = False
            if BO.daily_cap() == 3:
                code, _out = JL.change({"key": "nudges_per_day", "value": 1})
                if code != 200:
                    return False                # tried again at the next start
                did = True
            st["one_a_day"] = True
            _write(st)
            return did
    except Exception:  # noqa: BLE001
        return False


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap do_GET/do_POST so this module answers /api/offers. The shape
    jarvis_promise.install uses; the ready plug-in `offers` names this module."""
    from urllib.parse import urlsplit
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_offers", False):
        return "offers         one quiet offer a day (already on)"

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:  # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def _mine(self) -> bool:
        return urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/") == ROUTE

    def do_GET(self):
        if not _mine(self):
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = 200, status()
        except Exception as exc:  # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        if not _mine(self):
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:  # noqa: BLE001
            body = None
        try:
            code, out = handle_post(body)
        except Exception as exc:  # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_offers = True   # type: ignore[attr-defined]
    do_POST._jarvis_offers = True  # type: ignore[attr-defined]
    handler_cls.do_GET, handler_cls.do_POST = do_GET, do_POST
    one_a_day()
    return "offers         one quiet offer a day: feature questions and tools that fit (GET/POST /api/offers)"


def _reset_for_tests() -> None:
    with _LOCK:
        _TURNS.clear()
        _OPEN.clear()
        _LAST.update(conversation=None, times=[])
        _WHY.update(why="", at=0.0)
