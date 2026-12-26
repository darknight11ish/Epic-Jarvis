"""jarvis_backoff.py - when Jarvis may OFFER something on its own, and when
it must keep quiet. It never approves anything and never acts: it only
answers "may I ask the owner this now?".

NEW MODULE, shipped whole (briefing.patch).

WHAT IT IS FOR, IN PLAIN WORDS
Jarvis sometimes offers things nobody asked for: the once-a-day "overnight
memory tidying" card (rebuilt/jarvis_sleep.py) and the "save this routine as
a skill?" card (jarvis_skill_discovery.py). An assistant that keeps asking
the same question after being told no is a nag, and a nag gets switched
off. Four rules, the same for every offer:

  1. A few at most. No more than MAX_WAITING offers may be waiting for an
     answer at once. The next one waits its turn.
  2. Not while the owner is talking to Jarvis. No offer within
     QUIET_AFTER_CHAT seconds (two minutes) of the last chat message.
  3. Not in Quiet or Standby. Quiet means "answers, but starts nothing on
     its own" (jarvis_power_switch), so an offer waits until Jarvis is
     Active again - kept for later, never dropped and never counted as a
     "no" (bug found by the creativity audit, 2026-09-25: this used to be
     missing, so offers still turned up in Quiet mode).
  4. A "no" is heard. Each "no" to an offer keeps that SAME offer quiet for
     1 day, then 7 days, then 30 days (SILENCE_DAYS; the 30 repeats). The
     offer is matched by a stable fingerprint of what it offers - never by
     its wording, so a reworded card is still the same offer. A "yes" wipes
     the count.

  4. An offer never asks for more (the Muse audit, 2026-09-25). An offer
     Jarvis makes on its own may never ask for more access, a new
     connection, a key, a password, a payment method, an identity document,
     or to turn on a setting that shows or trusts more. Enforced here, in
     code, by what KIND of offer it is - not by reading its words: every
     kind of offer is declared in OFFERS with what it asks for, and
     may_offer(fp, kind=...) refuses a kind that is not declared, or one
     that asks for anything in NEVER_ASKS, with the reason logged. Every
     call site of may_offer() in the shipped code passes its kind
     (test_backoff_rule.py reads them). No offer made today asks for any of
     these - this rule guards the future ("connect your bank?").

  5. A daily cap and the quiet hours (2026-12-12, the owner's "make sure it
     doesn't become annoying"). The owner chooses how many suggestions Atlas
     may make on its own in a day - none, one, or a few (up to 3; the
     default) - in `[nudges].per_day`, the `nudges_per_day` row of the one
     limits table, changeable in both apps' Settings, by chat and by Live.
     And while the owner's notification quiet hours are on and it is inside
     them, an offer waits until they end. Both only hold an offer back for
     later; neither is ever counted as a "no". The count of offers handed
     out today is kept in memory, so a restart can let one through early but
     never hides one for good. None of this touches what the owner set up:
     their own reminders, alarms and timers are not offers and never ask here.

  6. ONE count for everything Atlas offers by itself (2026-12-24, the owner:
     "Make sure it's not annoying", then "One a day"). Until then only the
     five kinds of card above obeyed the daily cap; ten kinds of LINE (first-use
     questions, habit offers, preset offers, "continue your old chat?", ...) did
     not. Now every kind is declared in OFFERS and every one goes through this
     module: a card through may_offer(), a line in chat or Live through
     may_line() and then said(). The count is kept in backoff.json, so a
     restart no longer lets an extra one through. With one a day, a card may
     not take the slot two days running (CARD_TURN), so an overnight check
     cannot keep Atlas from ever suggesting anything in chat.
     A line that answers something the owner just said (a reminder for a
     promise, "how did your interview go?") may still come after the day's
     one, and counts as it (`follow=True`); "no suggestions" silences it too.
     jarvis_offers.py decides WHICH line, and at what moment.

WHAT IT MUST NEVER DO
  * Approve, act, or change a tier. Nothing here calls the gate. It is
    consulted only by the code that would raise an OFFER, before it asks.
  * Block the owner's own requests. A "no" to "shall I tidy memory
    overnight?" does not stop the owner switching it on themselves, and a
    "no" to a skill offer does not stop them asking for that routine. No
    route, no fast-path answer and no tool the owner uses asks this module
    anything. A "no" is also never turned into a memory rule or a standing
    setting (Leon, whose design this follows, can save a declined offer as
    a remembered preference; that part was deliberately not taken).

WHAT IS KEPT, AND WHERE
`backoff.json` in the Jarvis settings folder (JARVIS_BACKOFF_FILE overrides
it, for the tests): for each offer that has been declined, its fingerprint
(a hash - no words), how many times it was declined, and until when it is
quiet; and the day's count (a date, a number, and the last day a card took
the slot). Nothing else. Which offers are waiting right now, and when the owner
last chatted, are kept in memory only: a restart forgets them, which can
only let one offer through a little early, never hide one for good.

A state file that cannot be read makes every offer wait (fails quiet), and
status() says so - the same choice jarvis_skill_discovery.py makes for its
own ledger.

WHERE THE DESIGN COMES FROM
Leon (leon-ai/leon, MIT), server/src/core/pulse-manager.ts, its pulse
manager's limits: MAX_PENDING_MATTERS, ACTIVE_CONVERSATION_GRACE_MS (two
minutes) and PULSE_DECLINE_COOLDOWN_MS (1, 7 and 30 days), with each
offer's suppression keyed by a sha256 fingerprint. The design is followed;
no code was copied. THIRD-PARTY-NOTICES.txt credits it.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

#: At most this many offers waiting for an answer at once ("a few"; Leon
#: allows six pending matters - Jarvis's offers are cards, so fewer).
MAX_WAITING = 3

#: No offer within this many seconds of the last chat message.
QUIET_AFTER_CHAT = 120.0

#: A declined offer is quiet for this many days: the first "no", the second,
#: and every one after that.
SILENCE_DAYS = (1, 7, 30)

#: An offer handed out and never answered stops counting as waiting after
#: this long, so a card nobody saw cannot hold the others back for ever.
WAITING_FOR = 24 * 3600.0

#: The most declined offers remembered. The oldest quiet-and-expired ones go
#: first; one still quiet is never dropped while an expired one could be.
MAX_KEPT = 64

REASONS = {
    "": "It may ask now.",
    "silenced": "You said no to this recently, so it waits before asking again.",
    "conversation": "You are talking to Jarvis, so it waits until you have finished.",
    "too_many": "Other offers are already waiting for an answer.",
    "waiting": "This one is already waiting for your answer.",
    "unreadable": "Jarvis could not read its own record of your answers, so it does "
                  "not offer anything until that file can be read.",
    "asks_for_more": "An offer Jarvis makes on its own never asks for more access, a new "
                     "connection, a key, a password, a way to pay, an identity document, or "
                     "to turn on a setting that shows or trusts more.",
    "not_declared": "This kind of offer is not on Jarvis's list of offers it may make, so "
                    "it is not made.",
    "quiet": "Jarvis is in Quiet or Standby, so it keeps this for when it is Active "
             "again.",
    "mode_unknown": "Jarvis could not tell whether it is in Quiet mode, so it keeps "
                    "this for later.",
    "nudges_off": "You asked Atlas to make no suggestions of its own, so it keeps "
                  "quiet. You can change that in Settings.",
    "daily_cap": "Atlas has already made today's suggestions, as many as you allowed, "
                 "so this waits for another day.",
    "quiet_hours": "It is inside your quiet hours, so this waits until they end.",
    "card_turn": "A card took yesterday's one suggestion, so today's is left for chat.",
}

#: Where the owner's daily cap lives: `[nudges].per_day` in the settings file,
#: the `nudges_per_day` row of jarvis_limits.LIMITS (which owns its words and
#: both apps' controls). The values and the default are repeated here only so
#: this module still holds offers back on a backend without that row.
NUDGES_SECTION = "nudges"
NUDGES_KEY = "per_day"
NUDGES_CHOICES = (0, 1, 3)
#: One a day (the owner's pick, 2026-12-24; it was "up to 3" before that).
NUDGES_DEFAULT = 1


def daily_cap() -> int:
    """How many offers Atlas may make today, cards and lines together: 0, 1 or
    3. A missing or nonsense value reads as the default, never as "more"."""
    try:
        cfg = dict(fw.load_framework() or {}) if fw is not None else {}
        node = cfg.get(NUDGES_SECTION)
        raw = node.get(NUDGES_KEY) if isinstance(node, dict) else None
        if isinstance(raw, bool):
            return NUDGES_DEFAULT
        val = int(raw)
        return val if val in NUDGES_CHOICES else NUDGES_DEFAULT
    except Exception:
        return NUDGES_DEFAULT


def _minutes(hhmm: str) -> int:
    h, m = str(hhmm).split(":")
    return int(h) * 60 + int(m)


def in_quiet_hours(now: float) -> bool:
    """True while the owner's notification quiet hours are ON and `now` falls
    inside them (jarvis_notify_prefs owns the window; a window past midnight,
    22:00 to 07:00, wraps). Anything unreadable reads as "not quiet hours",
    because the power-mode rule above already holds offers in Quiet."""
    try:
        import jarvis_notify_prefs as NP
        prefs = NP.read()
        if not prefs.get("quiet_enabled"):
            return False
        start, end = _minutes(prefs["quiet_start"]), _minutes(prefs["quiet_end"])
    except Exception:
        return False
    t = time.localtime(now)
    at = t.tm_hour * 60 + t.tm_min
    if start == end:
        return False
    return start <= at < end if start < end else (at >= start or at < end)

#: The power modes in which no offer is made (jarvis_power's words).
HOLDING_MODES = ("quiet", "standby")


def power_mode() -> str:
    """The power mode right now, from jarvis_power.current() - which applies
    the quiet hours too. Raises when it cannot be read."""
    import jarvis_power
    return str(jarvis_power.current()).strip().lower()

# --------------------------------------------------------------------------
#   Rule 4: an offer never asks for more (the Muse audit, 2026-09-25)
# --------------------------------------------------------------------------

#: What an offer Jarvis makes ON ITS OWN may never ask for. Categories, not
#: words: each kind of offer declares what it asks for (OFFERS), and the
#: check is on that declaration - offers are made by code, so their kind is
#: known exactly, where a word filter on their text would be a guess.
NEVER_ASKS = {
    "more_access": "more access to your things than Jarvis has now",
    "new_connection": "a new connection to an account, a device or a service",
    "key": "a key for a service",
    "password": "a password, a PIN or a passcode",
    "payment": "a payment card or another way to pay",
    "identity_document": "an identity document, such as a passport, a driving licence "
                         "or an ID number",
    "show_or_trust_more": "turning on a setting that shows or trusts more",
}

#: What an offer may ask for, each said plainly.
MAY_ASK = {
    # rebuilt/jarvis_sleep.py's offer, 2026-09-28: switching the overnight
    # tidy on starts ONE look a day that only raises review cards
    # (jarvis_tidy.py) - nothing is shown or trusted more, and no fact
    # changes without a yes on that card.
    "start_a_card_only_check": ("to start a daily look over what Jarvis knows that only "
                                "asks you about facts, one review card each - nothing "
                                "changes unless you say yes on that card"),
    # jarvis_tidy.py's own cards: "Still true?" and "Which is true now?".
    "review_a_fact": ("to check one fact Jarvis already keeps - it changes only if you "
                      "say yes on that card"),
    "record_a_wish": "to record that you want something - nothing runs, and nothing is "
                     "shown or trusted more",
    "save_a_routine": "to save a routine you already run as a skill - each of its steps "
                      "still goes through its own approval card",
    # jarvis_second_card.py, 2026-09-27: the offer's own "yes" only raises
    # the SAME approval card the Hardware screen's switch already has
    # (second_card_combined_enable) - it is not a second yes, and nothing
    # is shown or trusted more until a person answers THAT card.
    "suggest_bigger_model": ("to raise the same approval card that already exists for turning "
                             "on \"One bigger model on both cards\" - nothing changes until "
                             "you say yes on that card"),
    # jarvis_referee.py, 2026-09-30: "This looks done - tick it?" - the tick is
    # written only by the owner's tap on that card, and nothing is shown or
    # trusted more.
    "tick_a_step": ("to ask whether one goal step is done, when its number has reached "
                    "your target - the step is ticked only if you say yes on that card"),
    # The lines (2026-12-24). None of them does anything by itself: each names
    # words the owner may say, and whatever those words lead to keeps its own
    # card and its own rule.
    "keep_change_or_stop": ("to ask whether you like something Atlas already does, so you can "
                            "keep it, change it or turn it off"),
    "how_you_want_it": ("to ask how you want a tool you just used to behave - your answer goes "
                        "through that setting's own rules and card"),
    "use_a_tool_you_have": ("to point out one thing Atlas can already do that fits what you are "
                            "doing - it starts only if you say so"),
}

#: Every kind of offer Jarvis makes on its own, and what it asks for. A new
#: kind of offer is added here, with what it asks for, or it is not made.
OFFERS = {
    # rebuilt/jarvis_sleep.py: "Overnight memory tidying". Switching it on
    # starts the overnight tidy (jarvis_tidy.py, 2026-09-28): review cards
    # only; no fact changes by itself.
    "sleep_time_offer": ("start_a_card_only_check",),
    # jarvis_tidy.py: its "Still true?" / "Which is true now?" cards, at most
    # five a night - each about ONE fact already kept.
    "tidy_cards": ("review_a_fact",),
    # jarvis_skill_discovery.py: "save this routine as a skill?" - one
    # SKILL.md from tool names; running it still asks step by step.
    "skill_offer": ("save_a_routine",),
    # jarvis_second_card.maybe_suggest_combined: Jarvis noticed visible
    # struggle or a repeated correction and would like to suggest the
    # bigger model - see that module's docstring.
    "second_card_combined_offer": ("suggest_bigger_model",),
    # jarvis_referee.py: "This looks done - tick it?", at most three a day.
    "referee_tick_offer": ("tick_a_step",),
    # --- lines in chat and Live (2026-12-24), through may_line() -------------
    # jarvis_offers.py's own two: a question about a feature the owner has
    # been using, and a tool that fits what they are doing.
    "feature_question": ("keep_change_or_stop",),
    "tool_idea": ("use_a_tool_you_have",),
    # jarvis_offers.py: "want to look at Nana's story together?", only for a
    # person the owner asked to be checked in on.
    "story_checkin": ("use_a_tool_you_have",),
    # jarvis_first_use.py, jarvis_habit_offers.py, jarvis_preset_advisor.py and
    # jarvis_agent's Coding-preset line, jarvis_chat_tidy.py.
    "first_use_question": ("how_you_want_it",),
    "habit_offer": ("how_you_want_it",),
    "preset_offer": ("use_a_tool_you_have",),
    "coding_preset_hint": ("use_a_tool_you_have",),
    "old_chat": ("use_a_tool_you_have",),
    "chat_tidy": ("use_a_tool_you_have",),
    # The apps' own "chat about this in your project?" (chat-project.js,
    # ProjectOffer.kt).
    "project_offer": ("use_a_tool_you_have",),
    # jarvis_promise.py and jarvis_manner.due_follow_up: both answer something
    # the owner said (follow=True).
    "promise_offer": ("use_a_tool_you_have",),
    "follow_up": ("use_a_tool_you_have",),
}

#: The kinds that are cards, handed out by may_offer() and opened().
CARD_KINDS = ("sleep_time_offer", "tidy_cards", "skill_offer",
              "second_card_combined_offer", "referee_tick_offer")


def _norm_kind(kind) -> str:
    return " ".join(str(kind or "").lower().split())


def vet(kind, asks=None) -> tuple:
    """(True, "") when an offer of this KIND may be made at all; (False,
    reason) when not, with `reason` a key of REASONS. `asks` is what this
    particular offer asks for, when it says; it must be within what the kind
    declared. Reads no file and changes nothing."""
    declared = OFFERS.get(_norm_kind(kind))
    if declared is None:
        return False, "not_declared"
    wanted = tuple(declared if asks is None else asks)
    if any(a in NEVER_ASKS for a in wanted) or any(a in NEVER_ASKS for a in declared):
        return False, "asks_for_more"
    if any(a not in declared or a not in MAY_ASK for a in wanted):
        return False, "not_declared"
    return True, ""


def _log_refusal(kind, why: str) -> None:
    """Said in the backend's log - the kind and the reason, nothing else."""
    try:
        import logging
        logging.getLogger("jarvis.backoff").warning(
            "offer refused: kind %r - %s", _norm_kind(kind)[:60], REASONS.get(why, why))
    except Exception:
        pass


def fingerprint(kind: str, subject: str = "") -> str:
    """A stable id for an offer: WHAT is offered (`kind`, like
    "sleep_time_offer") and ABOUT WHAT (`subject`, like a routine's tool
    chain). Case and spacing do not count. Never its wording."""
    def norm(s) -> str:
        return " ".join(str(s or "").lower().split())
    return hashlib.sha256(f"{norm(kind)}|{norm(subject)}".encode("utf-8")).hexdigest()[:24]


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


def state_path() -> Path:
    env = os.environ.get("JARVIS_BACKOFF_FILE")
    return Path(env) if env else _config_dir() / "backoff.json"


class Unreadable(Exception):
    pass


class Backoff:
    """The three rules. `clock` and `path` are replaceable for the tests."""

    def __init__(self, path: Optional[Path] = None, *, clock: Callable[[], float] = time.time,
                 mode: Optional[Callable[[], str]] = None,
                 cap: Optional[Callable[[], int]] = None,
                 quiet: Optional[Callable[[float], bool]] = None):
        self._path = Path(path) if path is not None else None
        self.now = clock
        self.mode = mode if mode is not None else power_mode
        self.cap = cap if cap is not None else daily_cap
        self.quiet = quiet if quiet is not None else in_quiet_hours
        self._day = {"date": "", "n": 0, "card": ""}   # the day's count (rule 6)
        self._day_read = False            # read from the file once, then kept
        self._lock = threading.RLock()
        self._last_chat: Optional[float] = None
        self._waiting: dict = {}          # fingerprint -> when it was handed out
        self._refused = 0                 # offers refused by rule 4, since start
        self._last_refused: Optional[dict] = None

    @property
    def path(self) -> Path:
        return self._path if self._path is not None else state_path()

    # ---- the file ------------------------------------------------------------

    def _load(self) -> dict:
        p = self.path
        if not p.is_file():
            return {}
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            offers = data.get("offers") if isinstance(data, dict) else None
            if not isinstance(offers, dict):
                raise ValueError("no offers table")
        except Exception as exc:
            raise Unreadable(type(exc).__name__)
        out = {}
        for fp, row in offers.items():
            if isinstance(fp, str) and isinstance(row, dict):
                try:
                    out[fp] = {"declines": max(0, int(row.get("declines", 0))),
                               "until": float(row.get("until", 0.0)),
                               "last": float(row.get("last", 0.0))}
                except (TypeError, ValueError):
                    continue
        return out

    def _read_day(self) -> dict:
        """The day's count, from the file the first time. Anything odd reads as
        nothing counted yet: the count is a courtesy, the "no"s are not."""
        if not self._day_read:
            self._day_read = True
            try:
                d = json.loads(self.path.read_text(encoding="utf-8")).get("day")
                self._day = {"date": str(d["date"])[:10], "n": max(0, int(d["n"])),
                             "card": str(d.get("card") or "")[:10]}
            except Exception:
                pass
        return self._day

    def _count(self, at: float, card: bool) -> None:
        """One more offer handed out today, kept in the file. Never raises."""
        d, day = self._read_day(), self._date(at)
        if d["date"] != day:
            d["date"], d["n"] = day, 0
        d["n"] += 1
        if card:
            d["card"] = day
        try:
            self._save(self._load())
        except Exception:
            pass        # an unreadable file already holds every offer back

    def _save(self, offers: dict) -> None:
        now = self.now()
        if len(offers) > MAX_KEPT:
            # Expired ones first, oldest first; a still-quiet offer is kept
            # whenever an expired one can go instead.
            order = sorted(offers.items(), key=lambda kv: (kv[1]["until"] > now, kv[1]["last"]))
            for fp, _ in order[:len(offers) - MAX_KEPT]:
                offers.pop(fp, None)
        p = self.path
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps({"version": 1, "offers": offers,
                                   "day": dict(self._read_day())}, indent=1), encoding="utf-8")
        os.replace(tmp, p)

    # ---- the conversation ------------------------------------------------------

    def note_conversation(self, at: Optional[float] = None) -> None:
        """A chat message arrived (the /api/chat route calls this, for every
        turn, typed or said). In memory only."""
        with self._lock:
            self._last_chat = self.now() if at is None else float(at)

    def quiet_for(self, now: Optional[float] = None) -> float:
        """Seconds until the conversation rule allows an offer (0: now)."""
        now = self.now() if now is None else now
        with self._lock:
            last = self._last_chat
        if last is None:
            return 0.0
        return max(0.0, QUIET_AFTER_CHAT - (now - last))

    # ---- the question ------------------------------------------------------------

    def _expire_waiting(self, now: float) -> None:
        for fp, at in list(self._waiting.items()):
            if now - at >= WAITING_FOR:
                self._waiting.pop(fp, None)

    def may_offer(self, fp: str, now: Optional[float] = None, *, kind=None,
                  asks=None) -> tuple:
        """(True, "") when this offer may be made now; (False, reason) when
        not, with `reason` a key of REASONS. Asks nobody and changes nothing:
        an offer held back here is not a "no", and the caller keeps it for
        later.

        `kind` is what is offered ("sleep_time_offer"). Every offer in the
        shipped code passes it, and it is checked FIRST, against rule 4
        (vet): a kind not in OFFERS, or one that asks for anything in
        NEVER_ASKS, is refused - and the refusal is logged and counted.
        Then Quiet and Standby hold every offer back."""
        now = self.now() if now is None else now
        if kind is not None or asks is not None:
            ok, why = vet(kind, asks)
            if not ok:
                with self._lock:
                    self._refused += 1
                    self._last_refused = {"kind": _norm_kind(kind)[:60], "why": why}
                _log_refusal(kind, why)
                return False, why
        try:
            if str(self.mode()).strip().lower() in HOLDING_MODES:
                return False, "quiet"
        except Exception:
            return False, "mode_unknown"
        try:
            cap = int(self.cap())
        except Exception:
            cap = NUDGES_DEFAULT
        if cap <= 0:
            return False, "nudges_off"
        try:
            if self.quiet(now):
                return False, "quiet_hours"
        except Exception:
            pass
        with self._lock:
            try:
                offers = self._load()
            except Unreadable:
                return False, "unreadable"
            row = offers.get(fp)
            if row is not None and row["until"] > now:
                return False, "silenced"
            if self.quiet_for(now) > 0:
                return False, "conversation"
            self._expire_waiting(now)
            if fp in self._waiting:
                return False, "waiting"
            if len(self._waiting) >= MAX_WAITING:
                return False, "too_many"
            if self._count_today(now) >= cap:
                return False, "daily_cap"
            if cap == 1 and self._read_day()["card"] == self._date(now - 86400.0):
                return False, "card_turn"
            return True, ""

    def may_line(self, kind, now: Optional[float] = None, *, follow: bool = False,
                 fp: str = "") -> tuple:
        """(True, "") when one LINE of this kind may be said in chat or Live
        now; (False, reason) when not. The same rules as may_offer() - what a
        kind may ask for, Quiet and Standby, "no suggestions", quiet hours, a
        "no" to the same thing, the day's count - except the two minutes after
        a chat message, because a line belongs to the chat; jarvis_offers
        waits for the pause instead. `follow`: it answers something the owner
        just said, so the day's count does not hold it back. Changes nothing."""
        now = self.now() if now is None else now
        ok, why = vet(kind)
        if not ok:
            with self._lock:
                self._refused += 1
                self._last_refused = {"kind": _norm_kind(kind)[:60], "why": why}
            _log_refusal(kind, why)
            return False, why
        try:
            if str(self.mode()).strip().lower() in HOLDING_MODES:
                return False, "quiet"
        except Exception:
            return False, "mode_unknown"
        try:
            cap = int(self.cap())
        except Exception:
            cap = NUDGES_DEFAULT
        if cap <= 0:
            return False, "nudges_off"
        try:
            if self.quiet(now):
                return False, "quiet_hours"
        except Exception:
            pass
        with self._lock:
            try:
                row = self._load().get(fp) if fp else None
            except Unreadable:
                return False, "unreadable"
            if row is not None and row["until"] > now:
                return False, "silenced"
            if not follow and self._count_today(now) >= cap:
                return False, "daily_cap"
        return True, ""

    def said(self, kind, now: Optional[float] = None) -> None:
        """A line of this kind was said: it is one of today's."""
        with self._lock:
            self._count(self.now() if now is None else now, _norm_kind(kind) in CARD_KINDS)

    @staticmethod
    def _date(at: float) -> str:
        return time.strftime("%Y-%m-%d", time.localtime(at))

    def _count_today(self, now: float) -> int:
        d = self._read_day()
        return d["n"] if d["date"] == self._date(now) else 0

    def opened(self, fp: str, now: Optional[float] = None) -> None:
        """The offer was handed to the owner and now waits for an answer. It
        counts once toward today's cap; handing the same offer out again while
        it is still waiting does not count twice."""
        with self._lock:
            at = self.now() if now is None else now
            if fp not in self._waiting:
                self._count(at, True)
            self._waiting[fp] = at

    def closed(self, fp: str) -> None:
        """The offer was answered (in any way), or withdrawn."""
        with self._lock:
            self._waiting.pop(fp, None)

    def declined(self, fp: str, now: Optional[float] = None) -> float:
        """The owner said no to this offer. Returns until when it is quiet:
        1 day after the first "no", 7 after the second, 30 after every one
        after that. Records a hash, a count and two dates - nothing else."""
        now = self.now() if now is None else now
        with self._lock:
            self._waiting.pop(fp, None)
            try:
                offers = self._load()
            except Unreadable:
                offers = {}     # a broken file is replaced by one that works
            row = offers.get(fp) or {"declines": 0, "until": 0.0, "last": 0.0}
            row["declines"] += 1
            days = SILENCE_DAYS[min(row["declines"], len(SILENCE_DAYS)) - 1]
            row["until"] = now + days * 86400.0
            row["last"] = now
            offers[fp] = row
            self._save(offers)
            return row["until"]

    def accepted(self, fp: str) -> None:
        """The owner said yes: the offer's "no"s are forgotten."""
        with self._lock:
            self._waiting.pop(fp, None)
            try:
                offers = self._load()
            except Unreadable:
                return
            if offers.pop(fp, None) is not None:
                self._save(offers)

    def status(self, now: Optional[float] = None) -> dict:
        """Counts only - there are no words to show."""
        now = self.now() if now is None else now
        with self._lock:
            self._expire_waiting(now)
            waiting = len(self._waiting)
            try:
                offers = self._load()
                readable = True
            except Unreadable:
                offers, readable = {}, False
        with self._lock:
            refused, last = self._refused, dict(self._last_refused or {}) or None
        try:
            cap = int(self.cap())
        except Exception:
            cap = NUDGES_DEFAULT
        with self._lock:
            today = self._count_today(now)
        return {"readable": readable, "waiting": waiting, "max_waiting": MAX_WAITING,
                "per_day": cap, "offered_today": today,
                "quiet_for": round(self.quiet_for(now), 1),
                "silenced": sum(1 for r in offers.values() if r["until"] > now),
                "silence_days": list(SILENCE_DAYS), "quiet_after_chat": QUIET_AFTER_CHAT,
                "refused_asking_for_more": refused, "last_refused": last,
                "never_asks": dict(NEVER_ASKS)}


# --------------------------------------------------------------------------
#   The one this backend uses
# --------------------------------------------------------------------------

_ONE: Optional[Backoff] = None
_ONE_LOCK = threading.Lock()


def get() -> Backoff:
    global _ONE
    with _ONE_LOCK:
        if _ONE is None:
            _ONE = Backoff()
        return _ONE


def may_line(kind, now: Optional[float] = None, *, follow: bool = False, fp: str = "") -> bool:
    """May ONE line of this kind be said now? A record that cannot be read, or
    any trouble here, means no. Never raises."""
    try:
        return bool(get().may_line(kind, now, follow=follow, fp=fp)[0])
    except Exception:
        return False


def said(kind, now: Optional[float] = None) -> None:
    """One line of this kind was said. Never raises."""
    try:
        get().said(kind, now)
    except Exception:
        pass


def note_conversation() -> None:
    """For /api/chat. Never raises."""
    try:
        get().note_conversation()
    except Exception:
        pass
