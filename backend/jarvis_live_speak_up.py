#!/usr/bin/env python3
"""jarvis_live_speak_up.py - Atlas speaking up on its own during Live.

THE OWNER'S PICK (2026-12-19): like Gemini's newest Live voice, Atlas may chime
in with feedback instead of only answering when the owner finishes - as a
setting, `jarvis_live_cloud`'s `speak_up`:

  never   Atlas only answers when you finish (the default).
  pauses  At a pause in the middle of a thought (Smart Turn says "only
          paused", not "finished"), Atlas may say ONE short, useful thing:
          a plain fact put right, a missed step, the answer to a question you
          just asked yourself. Anything urgent from the PC waits for that
          pause too.
  urgent  The same at pauses, and Atlas may also cut in mid-sentence, but
          ONLY for the PC's own urgent things (a timer or alarm going off, a
          reminder due now, a card you are waiting on about to run out) -
          never for its own opinions.

REALISTIC FOR THIS PC. The "should I say something?" judge is ONE short call
to the model this PC already has loaded (`jarvis_sensitive.learner_model()`,
the learner's lane: the second card's model when that lane is working, else
the main one) - no second model is loaded for it, by the owner's roadmap
answer of 2026-12-18. It reads only the last `TAIL_CHARS` characters of what
was said, answers JSON with at most `MAX_WORDS` words, and is asked at most
once per pause with something new in it, never inside `COOLDOWN_S` of the last
time Atlas spoke up, and at most `MAX_PER_WINDOW` times in `WINDOW_S`. A slow
answer is thrown away: by the time it comes the owner has moved on.

PRIVATE. The judge is always this PC's own model, whatever the cloud
settings; nothing here sends anything anywhere. When Live's voice is Gemini's,
Gemini's own proactive audio does this job (jarvis_live_gemini asks for it)
and this module stays silent so the two never talk over each other.

WHY NOT THE DAILY ATTENTION BUDGET. `jarvis_arbiter` governs interruptions
that arrive when nobody asked; inside a Live conversation the owner is here,
talking, and turned this on. So a speak-up spends no daily token - its own
cooldown and per-window cap are its budget - but the arbiter's "not now"
states (Quiet, Standby, a locked session) still silence it.

NOT WIRED YET, SAID PLAINLY. Nothing calls `SpeakUp` during a Live turn yet:
the Live stream gets it with the Live turn wiring.
"""

from __future__ import annotations

import json
import re
import threading
import time
from typing import Callable, Optional

PAUSE_MS = 700
COOLDOWN_S = 45.0
WINDOW_S = 600.0
MAX_PER_WINDOW = 4
MIN_NEW_WORDS = 12
TAIL_CHARS = 1200
MAX_WORDS = 25
JUDGE_DEADLINE_S = 2.5
URGENT_MAX_CHARS = 120

#: The PC's own urgent things, by the event kind its producers already use.
URGENT_KINDS = frozenset({"timer", "alarm", "reminder_due", "card_expiring"})

JUDGE_PROMPT = (
    "You are Atlas, listening to the person you help think out loud. They "
    "have paused but have not finished. Decide whether ONE short remark from "
    "you right now would clearly help: putting a plain fact right, pointing "
    "out a step they missed, or answering a question they just asked "
    "themselves. If not, stay quiet - staying quiet is usually right. Never "
    "repeat them, never praise, never start a new topic. Answer only JSON: "
    "{\"say\": \"\"} to stay quiet, or {\"say\": \"<one sentence, at most "
    f"{MAX_WORDS} words>\"}}.\n\nWhat they said so far:\n")

WORDS = {
    "never": "Atlas only answers when you finish.",
    "pauses": ("Atlas may say one short thing at a pause in the middle of a "
               "thought, at most once every 45 seconds."),
    "urgent": ("Atlas may say one short thing at a pause, and cut in "
               "mid-sentence only for your timers, alarms, reminders and "
               "cards that are about to run out."),
    "gemini": ("Live's voice is Gemini's, so Gemini's own speaking up is used "
               "and Atlas's stays quiet."),
    "not_wired": ("Live turns don't use this yet: it comes with the Live turn "
                  "wiring in the next Atlas update."),
}


def _lc():
    import jarvis_live_cloud as LC                              # noqa: PLC0415
    return LC


def local_judge() -> Optional[Callable]:
    """ask(prompt) -> text for this PC's own loaded model, or None."""
    try:
        import jarvis_auto_learn as A                           # noqa: PLC0415
        import jarvis_sensitive as S                            # noqa: PLC0415
        url, mdl = S.learner_model()
        if A.check_local_model(url, mdl):
            return None
        return S.ollama_caller(url, mdl, timeout=JUDGE_DEADLINE_S)
    except Exception:                                           # noqa: BLE001
        return None


def not_now() -> str:
    """The arbiter's own "not now" (Quiet, Standby, a locked session), or ""."""
    try:
        import jarvis_arbiter as AR                             # noqa: PLC0415
        return AR._blocked_reason() or ""
    except Exception:                                           # noqa: BLE001
        return ""


def parse_judge(text) -> str:
    """The one sentence to say, or "" for quiet. Anything unexpected is quiet."""
    if not isinstance(text, str) or not text.strip():
        return ""
    try:
        doc = json.loads(text)
    except ValueError:
        return ""
    say = doc.get("say") if isinstance(doc, dict) else None
    if not isinstance(say, str):
        return ""
    say = " ".join(say.split()).strip().strip("\"'")
    if not say or say.upper() in ("NONE", "NOTHING", "QUIET"):
        return ""
    if len(say.split()) > MAX_WORDS or len(re.findall(r"[.!?](?:\s|$)", say)) > 1:
        return ""
    if re.search(r"https?://|`|\n", say):
        return ""
    return say


def urgent_line(event) -> str:
    """The PC's own words for one urgent thing, bounded, or ""."""
    if not isinstance(event, dict) or event.get("kind") not in URGENT_KINDS:
        return ""
    title = " ".join(str(event.get("title") or "").split())
    if not title:
        return ""
    return title[:URGENT_MAX_CHARS]


class SpeakUp:
    """One Live session's speak-up. Call `on_pause` at each pause and
    `on_urgent` when the PC has something urgent; each answers None, or
    {"say", "kind", "interrupt"} for Live to speak."""

    def __init__(self, *, setting: Optional[Callable] = None,
                 judge: Optional[Callable] = None,
                 quiet_reason: Callable = not_now,
                 clock: Callable = time.monotonic):
        self._setting = setting or (lambda name: _lc().setting(name))
        self._judge = judge
        self._quiet = quiet_reason
        self._clock = clock
        self._spoke = []                    # monotonic times Atlas spoke up
        self._judged_words = 0
        self._waiting = []                  # urgent lines held for a pause
        self._lock = threading.Lock()

    # -- the rules ---------------------------------------------------------
    def mode(self) -> str:
        if self._setting("voice") == "gemini_free":
            return "gemini"
        choice = self._setting("speak_up")
        return choice if choice in ("never", "pauses", "urgent") else "never"

    def _room(self, now: float) -> bool:
        self._spoke = [t for t in self._spoke if now - t < WINDOW_S]
        if self._spoke and now - self._spoke[-1] < COOLDOWN_S:
            return False
        return len(self._spoke) < MAX_PER_WINDOW

    def _said(self, now: float, line: str, kind: str, interrupt: bool) -> dict:
        self._spoke.append(now)
        return {"say": line, "kind": kind, "interrupt": interrupt}

    # -- the two moments ---------------------------------------------------
    def on_pause(self, heard: str, *, paused_ms: int, finished: bool) -> Optional[dict]:
        """A pause. `finished` is Smart Turn's "they are done": then the
        ordinary answer follows and this says nothing."""
        mode = self.mode()
        if mode in ("never", "gemini") or finished or paused_ms < PAUSE_MS:
            return None
        if self._quiet():
            return None
        now = self._clock()
        with self._lock:
            if self._waiting:
                line = self._waiting.pop(0)
                return self._said(now, line, "urgent", False)
            if not self._room(now):
                return None
            words = len(str(heard or "").split())
            if words - self._judged_words < MIN_NEW_WORDS:
                return None
            self._judged_words = words
        ask = self._judge if self._judge is not None else local_judge()
        if ask is None:
            return None
        started = self._clock()
        try:
            text = ask(JUDGE_PROMPT + str(heard)[-TAIL_CHARS:])
        except Exception:                                       # noqa: BLE001
            return None
        if self._clock() - started > JUDGE_DEADLINE_S:
            return None
        line = parse_judge(text)
        if not line:
            return None
        with self._lock:
            now = self._clock()
            if not self._room(now):
                return None
            return self._said(now, line, "feedback", False)

    def on_urgent(self, event) -> Optional[dict]:
        """One of the PC's own urgent things. "urgent" says it now, cutting
        in; "pauses" holds it for the next pause; otherwise nothing."""
        mode = self.mode()
        line = urgent_line(event)
        if not line or mode in ("never", "gemini") or self._quiet():
            return None
        with self._lock:
            if mode == "pauses":
                if line not in self._waiting:
                    self._waiting.append(line)
                return None
            return self._said(self._clock(), line, "urgent", True)


def status(setting: Optional[Callable] = None) -> dict:
    """For jarvis_live_cloud.speak_up_status(): the choice, in plain words."""
    s = SpeakUp(setting=setting)
    mode = s.mode()
    choice = (setting or (lambda n: _lc().setting(n)))("speak_up")
    if choice == "never":
        return {"choice": choice, "ready": True, "wired": True, "why": WORDS["never"]}
    return {"choice": choice, "ready": True, "wired": False,
            "why": WORDS[mode] + " " + WORDS["not_wired"]}
