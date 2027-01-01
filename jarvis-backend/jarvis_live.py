"""jarvis_live.py - Atlas Live: a back-and-forth voice conversation the owner
starts and stops, with no "hey Atlas" between turns.

NEW MODULE, shipped whole (apply-patches.ps1 copies it beside jarvis_hud.py;
live.patch installs its one route, /api/voice/live, the way chatbot-routes
installs its own). docs/LIVE-DESIGN.md build steps 1 and 2 (the session, the
`live` clip source, the route, the words) and step 8 (the camera's readiness,
switched off). The desktop's and the phone's halves are steps 3 and 4.

THE OWNER'S DECISION (2026-09-28, CLAUDE.md "Atlas Live"): "a back-and-forth
voice conversation the owner starts and stops, with no wake word between turns
and interrupting at any time, plus showing Atlas the phone's camera. The
voice check still runs on every clip, cards are still decided by tapping
(never by voice), and everything stays on the owner's own devices. Not
full-duplex." And the owner's answers (2026-09-28):
  (Amended 2026-11-02: the PHONE'S MIC PRESS - a `push_to_talk` clip from
  `mic=phone` - is not voice-checked any more, by the owner's request ("dont
  have it confirm my voice through the voice id"). That clips only the
  ordinary quick message: every `source=live` clip below still runs the
  owner check, Start still needs a real one (`_default_voice_ready`), and
  "let's talk" from that press is an ORDINARY MESSAGE rather than a way in -
  so nothing skips the "NO LIVE WITHOUT A REAL VOICE CHECK" rule. See
  `jarvis_speech.py`'s module docstring and `_QuickMessage`.)
  (Amended 2026-11-03, the owner's own words: "my voice should only need to
  be confirmed if i say hi jarvis when the phone is locked ... when i start
  jarvis live on my unlocked phone i dont want it to need to confirm my
  voice. make this a setting i can change". ONE rule now decides, and it is
  `voice_check_needed()` below - (a) the mic press never checks, (b) "hi
  Atlas" on a LOCKED phone checks (the only check left), (c) Live started
  from an UNLOCKED phone does not check - and it is ONE setting the owner
  can change (`VOICE_CHECK_SETTING`, ON by default; ON is one approval card,
  OFF is at once). OFF is the OLD, FULL CHECKS, never "no checks": it
  withdraws the exemption, so the phone's "I am unlocked" is ignored and
  every trigger left checks. A check that is skipped says so in the audit
  trail once per session (`Live.start`). This SUPERSEDES the 2026-11-01
  "once per Live session" rule for the PHONE: a phone Live session started on
  an unlocked phone runs no voice-print check at all, and its answers are
  accordingly never read aloud from a check it did not earn. The DESKTOP is
  unchanged - a PC has no locked phone, so it keeps the once-per-session rule
  below.)
  1. under "Only trust the talk button", a Live turn is trusted like the talk
     button by default HOWEVER Live was started; the voice setting
     `hands_free_live` (jarvis_voice.py) has two stricter choices - "Only
     when I start it with the button" and "Be as careful as with Hey Atlas"
     (trust_source below says how a session started);
  2. answers about what the camera sees are read aloud like screen answers
     (CAMERA_TOOL below is on the apps' read-aloud list, and is governed by
     the same `screen_aloud` as the screen);
  3. the camera stays OFF until the 12 GB card is in and a photo test passes
     (camera_status() below: false until a passing result for the Pictures
     lane's model is on file - no words-only camera on one card);
  4. Live keeps the 2-second voice check - no "Balanced" for Live; the tap
     buttons cover quick answers;
  5. side talk is ignored: a Live clip clearly said to someone else gets no
     answer spoken, and nothing is learned or counted from it (MODEL_NOTE,
     SIDE_TALK_MARK, note_side_talk);
  6. Live pauses itself during a phone or video call and carries on after
     (mute with why "call" / "mic_in_use", reported by the apps).

IN PLAIN WORDS, WHAT HAPPENS
  * The owner presses Live (or says "Hey Atlas, let's talk"). No card: it is
    the owner's own act, like the talk button or "Watch with me". ONE session
    at a time, on ONE device ("phone" or "desktop"): starting on one ends the
    other's. Pressing Live warms the everyday model so the first answer is not
    slow - but never on Standby: then Atlas says "Waking up, a few seconds."
    and the first question wakes it, as any question would.
  * While it is on, that device sends every sentence it hears as a clip with
    `source=live`. jarvis_speech.hear() takes such a clip exactly as it takes
    any other - speech found first, long enough, THE OWNER CHECK, and only
    then speech-to-text - with one difference: no "hey Atlas" is needed. A
    `live` clip from a device with no session on is refused before anything
    looks at it, never checked, never transcribed.
  * MUTE: the microphone closes (nothing captured, nothing sent), the session
    and its time limit carry on, the sign says "Muted", Unmute listens again.
    A phone or video call does the same by itself ("Paused: you're on a
    call") and carries on after. While muted the quiet clock stands still:
    it exists so an OPEN microphone is not forgotten, and a muted one is
    closed.
  * It pauses (nothing heard, nothing sent) while an approval card RAISED
    SINCE LIVE STARTED waits - "Waiting for your tap on the card" - so a
    spoken "yes" is not even heard; cards are decided by tapping only. A card
    that was already waiting before Live started does not pause it. If the
    queue cannot be read, Live pauses too ("Paused: can't check for cards") -
    fail closed. Memory's review list ("remember this?") does not pause it:
    those rows wait in Brain as long as the owner likes, nothing Atlas is
    doing waits on them, and nothing can answer them by voice.
  * OTHER VOICES: after 3 clips in a row that were not the owner's voice the
    sign says "Hearing other voices - only yours counts"; after 10, or two
    minutes of nothing but refusals, Live pauses - and keeps CHECKING (never
    transcribing) so the owner's own voice carries on without a tap. When
    most of those refusals were near misses, it is probably the owner's own
    voice failing, and the sign says "I'm having trouble recognising your
    voice - move closer or retrain" instead.
  * It ENDS when the owner presses End / Stop, says "that's all for now" (the
    owner check first, like any command), on Stop everything, after 90
    seconds of quiet since Atlas last spoke (QUIET_S; a warning shows 15
    seconds before), at the time limit (30 minutes; "give me twenty more
    minutes" extends it, never more than 2 hours ahead of now), on Standby,
    when Windows locks or the PC sleeps (a desktop session), or when App lock
    comes on (reported by the app). It never restarts by itself.
    The 90 seconds is the owner's to change, in Settings on either app or by
    asking in chat or in Live ("make Atlas Live wait three minutes") - it is
    `[live].quiet_s`, bounded 30 s..10 min, and `quiet_seconds()` is the one
    reader (2026-11-01, the owner's ask).

THE RULES ADDED BY THE RULES REVIEW (2026-09-28, before anything shipped):
  * NO LIVE WITHOUT A REAL VOICE CHECK - except with NO voice trained at all
    AND the owner's switch "Use Atlas Live without voice training" on (off by
    default; ON is one approval card, OFF is at once; the owner's picks of
    2026-12-30). Then an UNTRAINED session may start from a button (never
    "Hey Atlas"; the phone only while unlocked, and it keeps saying it is
    unlocked; the PC only while Windows is unlocked). Anyone near the
    microphone, a TV included, may be speaking, so every clip of it is
    UNVERIFIED (`mark_unverified`):
      - the turn is temporary (no saved memories, nothing learned or kept,
        no cloud) and carries no history but the other unverified questions;
      - nothing may act but timers, reminders and to-dos (added; only a
        TIMER may be cancelled), a web search on its card and lights, plugs
        and fans on their card (jarvis_agent.UNCHECKED_TOOLS,
        jarvis_quick.UNCHECKED_INTENTS);
      - no spoken answer to an approval card, no errand, no "more time" or
        "hold on" by voice, no audio stream to another service.
    Every other case - voice check off, "anyone" mode, a print whose voice-ID
    model is missing, the switch off - still refuses, in NEEDS_VOICE's words.
    A trained device's sessions are exactly as before.
  * A CRISIS TURN (note_crisis, from jarvis_agent.note_crisis_turn) turns the
    quiet timeout and the "minutes left" warning off for the rest of the
    session, and Live does not end at its time limit until at least
    CRISIS_MORE_S (30 minutes) after the last crisis turn (the owner's
    answer of 2026-09-28). Live's own numbers (turns, refusals) feed no
    other counter. (Ordinary Live turns DO feed "suggest the bigger model",
    like any turn; crisis and side-talk turns do not.)
  * "WATCH WITH ME" + LIVE: a screen picture may go with a Live question
    asked AT THE PC only (screen_picture_allowed).
  * Quiet and a focus session do not end Live - it is a conversation the
    owner started - and each keeps its own rules. Standby does.

WHAT THE APPS SEE is status(): on/off, which device, the time left, a pause,
a hint and an end reason from FIXED lists of plain words, and counts. Never a
word anyone said, never a sound. The `live` event carries status() and
nothing else; the audit log carries counts and fixed words.

NOTHING IS KEPT HERE beyond numbers - and, for side talk, a one-way hash of
the owner's words for a day, so the learner can skip them (never the words).
The clips are jarvis_speech's (in memory, checked, dropped); the words become
an ordinary spoken chat turn, kept in chat history like any chat.

WHAT IT CANNOT DO, SAID PLAINLY
  * A very short reply - "yes", "no", even a bare "bye" - is refused as too
    short to check (jarvis_voice.MIN_COMMAND_SECONDS: 2 seconds OUT OF THE
    BOX, because Very strict is the default, and the owner chose to keep it
    for Live; 1.5 seconds at Balanced - measured with 0.3 s of quiet either
    side, so about 1.4 or 0.9 seconds of words). A short clip is checked
    (never turned into words) only to decide whether it was probably the
    owner - then Atlas asks for a bit more, at most once a minute, and the
    sign says "Didn't catch that - say a bit more" - or someone else (counted
    as another voice, nothing said). Both apps offer tap buttons ("Yes",
    "No") after a spoken question instead, sent as the owner's typed words.
  * The voice check cannot tell a recording of the owner from the owner. The
    `hands_free_live` setting gives Live the "Hey Atlas" caution for that.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlsplit
import urllib.request

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

# --------------------------------------------------------------------------
#   Knobs (docs/LIVE-DESIGN.md section 2 and 3)
# --------------------------------------------------------------------------

#: A conversation id, as the chat route takes one (JARVIS-API section 18.1).
_CID = re.compile(r"[A-Za-z0-9_-]{8,64}")

#: The devices a session can be on - jarvis_speech's `mic` names.
DEVICES = ("phone", "desktop")
#: How long, by default and at most ahead of now, in minutes (the same
#: numbers as "Watch with me", jarvis_screen.py). It can be extended, but
#: never to more than MAX_MINUTES from now.
DEFAULT_MINUTES = 30
MIN_MINUTES = 1
MAX_MINUTES = 120
#: "give me twenty more minutes" / "more time" with no number.
EXTEND_DEFAULT_MIN = 20
#: The warning before the end, in seconds.
WARN_BEFORE_S = 120
#: Quiet this long after Atlas last spoke (or the owner last spoke, or Live
#: started) ends Live (the design: long enough to think, short enough that an
#: open microphone is not forgotten). This is the DEFAULT: the owner's own
#: number lives in `[live].quiet_s` (the row `jarvis_limits.LIMITS` calls
#: live_idle_seconds, 2026-11-01) and `quiet_seconds()` is the one reader, so
#: the engine, the PC's Settings card and the phone's Limits plate all act on
#: one value. A PC that never touched it reads 90 and behaves exactly as before.
QUIET_S = 90
#: The shortest and longest the owner may make that window, in SECONDS, and the
#: same bounds the limits row carries. Below 30 s Live would end in the pause
#: between two thoughts; above 10 minutes an open microphone has been forgotten,
#: which is the very risk the window exists to bound. These two are the
#: FALLBACK a backend with no jarvis_limits.py still gets - `quiet_seconds()`
#: asks the row itself when it can, so the table stays the one source.
QUIET_MIN_S = 30
QUIET_MAX_S = 600
#: The visible "Live ends soon - it's quiet" this long before that.
QUIET_WARN_S = 15
#: After Live ended on its own, both apps offer "Resume Live" this long; it
#: carries on the SAME chat (the apps keep the conversation).
RESUME_S = 600
#: Clips in a row that were not the owner's voice before the sign says so...
HINT_AFTER = 3
#: ...and before Live pauses.
PAUSE_AFTER = 10
#: Or: nothing but refusals for this long.
PAUSE_AFTER_S = 120
#: A refusal this close to the voice check's bar (as a share of it) is a
#: near miss: probably the owner, recognised badly (a far microphone, a cold).
NEAR_MISS = 0.85
#: "Say a bit more, so I can tell it's you." - not more often than this.
SHORT_LINE_EVERY_S = 60
#: The session's own check.
TICK_S = 1.0
#: A gap this long between two checks means the PC slept: the session ends.
SLEEP_GAP_S = 30.0
#: How long a just-started session may say "Starting microphone & voice..."
#: (START_WORDS) while the PC warms STT, the VAD and CAM++ and the apps open
#: their microphone. The warm report normally lands in a few seconds; this is
#: the honest ceiling, so a warm that never reports cannot leave the sign on
#: "Starting" for ever (the same rule as the turn watchdog: never stuck).
START_MAX_S = 8.0
#: A card raised this long before Live started still counts as new (clocks).
CARD_SLACK_S = 2.0
#: After a crisis turn (the owner's answer of 2026-09-28): Live does not end
#: at its time limit until at least this long after the LAST crisis turn, and
#: says no "minutes left" warning for the rest of that session. The quiet end
#: is off for the rest of the session too. The owner can still end it at any
#: time (End Live, "that's all", Stop everything), and App lock, Windows'
#: lock, the PC sleeping and Standby still end it.
CRISIS_MORE_S = 30 * 60
#: How long the apps show "Atlas Live ended" (and why) after an end that
#: cannot be resumed. A resumable end shows "Resume Live" for RESUME_S.
ENDED_SHOW_S = 15
#: How long a side-talk sentence's hash is kept for the learner to skip.
SIDE_TALK_KEEP_S = 24 * 3600
SIDE_TALK_MAX = 500

#: The name a Live camera turn records as read, like a reading tool's (the
#: owner's answer of 2026-09-28: camera answers are read aloud like screen
#: answers, jarvis_screen.SCREEN_TOOL). On the apps' read-aloud list
#: (tools/gen_private_aloud_cases.py) and in jarvis_agent.STEP_READS. The
#: camera is switched off (camera_status), so nothing records it yet.
CAMERA_TOOL = "read_camera"

#: Stop everything's name for this feature.
STOP_ALL_NAME = "live"
#: The event kind the status goes out under.
EVENT_KIND = "live"
#: How a session may start. "voice" is jarvis_speech's own (the owner's
#: words, checked); an app says one of the other three.
STARTED_BY = ("button", "tray", "hotkey", "voice")
APP_STARTS = ("button", "tray", "hotkey")
#: The trust source hear() asks jarvis_voice.hands_free_trusted about for a
#: Live clip: "live" when the session was started with a button (the Live
#: button, the tray, a key), "live_voice" when it was started by voice. The
#: owner's `hands_free_live` setting decides what each is trusted as.
TRUST_LIVE = "live"
TRUST_VOICE_STARTED = "live_voice"

#: Session verification (the owner's request of 2026-11-01, replacing the
#: 2026-10-18 window): "once I actively verify my voice in a single Atlas
#: Live session, Atlas shouldn't need to re-verify my voice".
#:
#: ONE successful check verifies the whole session. The first clip must be a
#: full sentence (>= TRUST_FIRST_S) and gets the real strict check; from then
#: on NOTHING in this session asks the owner to verify again - a 1.5-2.0 s clip
#: runs on the session's own trust with no speaker model, and the old
#: TRUST_WINDOW_S / TRUST_MAX_SHORT expiry is gone, replaced by
#: TRUST_SESSION_S. That expiry was what put "Say a full sentence so I can
#: re-check your voice" back on the screen two minutes after the owner had
#: already verified: it counted a window instead of the session.
#:
#: The strict check itself STILL RUNS, silently, on a >= TRUST_SPOT_S clip.
#: That is not the owner being asked to verify again, and it is kept on
#: purpose: it is what stops another voice in the room from being taken for
#: the owner (the same rule as before - a failed one refuses that clip and
#: ends the session's trust), and it is the real check a private answer needs
#: before it may be read aloud (`_really_checked`). Session trust ends with
#: the session, a failed or erroring check, a different device, or the
#: enrolled print changing - see `_trust_print_changed`.
TRUST_SPOT_S = 2.0
TRUST_STEADY_S = 1.5
TRUST_FIRST_S = 2.0
#: The whole session, in seconds - the value status reports as "window_s" now
#: that the session (not a 120 s window) is the unit. A Live session is capped
#: by MAX_MINUTES (opts.py's own limit), far below this.
TRUST_SESSION_S = 2 * 3600.0
SAY_RECHECK = "Say a full sentence so I can re-check your voice."

#: THE RADIO/TV IMPOSTOR GUARD (the owner's report of 2026-11-05, the
#: regression of #1104 / DEF-028). A session latch is a convenience, not a
#: claim that everything the microphone hears is the owner: with the latch on,
#: a radio, a television or a video call in the room was transcribed and
#: answered as if the owner had said it.
#:
#: What the latch may NOT skip is the cheap half of the owner check. Every
#: clip of RADIO_GUARD_S of speech or more, in a latched session, is put to
#: the in-RAM CAM++ embedding and compared with the enrolled owner print
#: (~15 ms - one `embed_with` and one `cosine`, no strict check, no retraining,
#: nothing written). Below the bar it is BACKGROUND AUDIO: dropped in silence,
#: never transcribed, never sent to the model, and nothing is said about it.
#:
#: SHORT UTTERANCES ARE STILL WELCOME. "yes", "do it", "stop" are under 1.2 s
#: and skip the guard entirely - a speaker model has almost nothing to go on
#: in one second, and asking the owner to repeat himself to confirm a card is
#: exactly the behaviour the 2026-11-01 ruling removed. The guard is about the
#: room, not about the length of a sentence.
#:
#: TWO BARS, because a wake word is proof on its own. A clip that said "hey
#: Atlas" (or arrived inside the follow-up window) gets RADIO_MIN_COSINE;
#: one with no wake-word prefix must clear RADIO_MIN_COSINE_NO_WAKE, since
#: nothing else in the clip claims to be addressed to Atlas.
RADIO_GUARD_S = 1.2
RADIO_MIN_COSINE = 0.25
RADIO_MIN_COSINE_NO_WAKE = 0.32
#: What a dropped clip answers, and the whole of what an app is told: `ok`
#: True because nothing failed, `ignored_unmatched_speaker` True because that
#: is what happened, and a reason a person can read. No words of the clip, no
#: score, no name - a background voice gets nothing back.
IGNORED_BACKGROUND = {"ok": True, "ignored_unmatched_speaker": True,
                      "reason": "background_media_rejected"}


def print_identity(device, label: str = "") -> str:
    """The enrolled voice print a Live clip from `device` is checked against,
    as one cheap identity: its label, the file's size and its write time.

    It exists so a session's verification belongs to ONE print. A re-enrol (or
    a re-train, or a different speaker model) rewrites that file, so a session
    verified against the old print is not trusted against the new one - the
    next clip is checked again rather than the session carrying on as if
    nothing changed.

    It never reads the print, keeps nothing and logs nothing. "" means it
    could not be worked out at all - a jarvis_voice.py without `lookup_order`,
    or a print that is not on disk. An empty identity is never treated as a
    change: the guard simply has nothing to compare, and the check itself
    stays the only thing that ever marks a session verified.
    """
    dev = _norm_device(device)
    try:
        import jarvis_voice as V
        order = [(str(n), p) for n, p in (V.lookup_order(dev) or [])]
    except Exception:
        return ""
    want = str(label or "").strip()
    for name, path in order:
        if want and name != want:
            continue
        try:
            st = Path(path).stat()
        except Exception:
            continue
        return f"{name}|{int(st.st_size)}|{int(st.st_mtime_ns)}"
    return ""


#: The ONE injected Live lane URL. The preset-lane patch will set this (or
#: JARVIS_LIVE_OLLAMA_URL) to the 2080 SUPER's :11435; nothing else here names
#: a lane, and jarvis_model_lanes.py is deliberately NOT edited by this slice.
LIVE_LANE_URL = (os.environ.get("JARVIS_LIVE_OLLAMA_URL")
                 or "http://127.0.0.1:11434").rstrip("/")


def lane_url() -> str:
    """The Live lane URL (a single injected value - see LIVE_LANE_URL)."""
    return LIVE_LANE_URL


def _live_cfg(key: str, default=None):
    """Read `[live]` from jarvis-framework.toml, for the Live-only knobs."""
    if fw is None:
        return default
    try:
        return fw.load_framework().get("live", {}).get(key, default)
    except Exception:
        return default


def _live_int(key: str, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(_live_cfg(key, default))))
    except Exception:
        return default


def _installed_models(url: Optional[str] = None) -> set:
    """Names Ollama reports, or an empty set when it cannot be asked."""
    try:
        import jarvis_local_http                                # noqa: PLC0415
        with jarvis_local_http.urlopen((url or lane_url()) + "/api/tags", 2.0) as resp:
            doc = json.loads(resp.read().decode("utf-8"))
        return {str(m.get("name") or "") for m in (doc.get("models") or [])
                if isinstance(m, dict)} | {str(m.get("model") or "") for m in (doc.get("models") or [])}
    except Exception:
        return set()


def own_model_on() -> bool:
    """`[live] own_model` - OFF unless it really says true (2026-12-05).

    OFF, the default and what a settings file without the key means: Live asks
    the same model, on the same server, at the same memory size as typed chat -
    the loaded preset's. Only one preset's model is loaded at a time, and the
    old Live-only model was a second one. ON: the 2026-10-18 setup, where Live
    uses `[live] model` on `lane_url()` with `[live] context_tokens`."""
    return _live_cfg("own_model", False) is True


def chat_lane_url() -> Optional[str]:
    """The server typed chat's preset chose, or None for the usual one."""
    try:
        import jarvis_presets                                   # noqa: PLC0415
        return str(jarvis_presets._persisted_lane_url() or "").rstrip("/") or None
    except Exception:
        return None


def live_model_choice(url: Optional[str] = None) -> dict:
    """The model Live will use. With `own_model` off: the chat's own model.

    With it on: the `[live] model` (default qwen3:8b), or the 9B fallback in
    words.

    Returns {"model", "fallback", "line", "available"}. Missing/unreadable
    config keeps the shipped default; the model is only changed when Ollama
    positively says the primary is absent AND the fallback is present. An
    Ollama that cannot be asked changes nothing (fail closed on the setting).
    """
    if not own_model_on():
        return {"model": _chat_model() or "", "fallback": False, "line": "",
                "available": True}
    primary = str(_live_cfg("model", "qwen3:8b") or "qwen3:8b").strip() or "qwen3:8b"
    fallback = str(_live_cfg("fallback_model", "qwen3.5:9b") or "qwen3.5:9b").strip()
    models = _installed_models(url)
    if not models or primary in models:
        return {"model": primary, "fallback": False, "line": "", "available": bool(models or primary)}
    if fallback and fallback in models:
        return {"model": fallback, "fallback": True, "available": True,
                "line": f"{primary} is not installed, so Live is using {fallback}."}
    return {"model": primary, "fallback": False, "available": False,
            "line": f"{primary} is not installed, so Live cannot use the fast model."}


def current_live_model() -> str:
    """The model Live should use now: the prewarm's choice, else `[live] model`.

    The fallback is decided in live_model_choice at warm time (a missing
    primary is a once-a-session check, not a network call on every turn);
    this keeps the turn's choice in step with what was actually warmed.
    """
    try:
        eng = globals().get("ENGINE")
        warm = getattr(eng, "_warm", None) or {}
        got = str(warm.get("model") or "").strip()
        if got:
            return got
    except Exception:
        pass
    return str(_live_cfg("model", "qwen3:8b") or "qwen3:8b").strip() or "qwen3:8b"


def turn_overrides(model: str, ollama_url: str, context_length=None) -> Optional[dict]:
    """The Live-only turn settings, as one testable value - or None.

    None (`own_model` off, the default): a Live turn keeps typed chat's model,
    server and memory size, so nothing second is loaded and nothing reloads.

    With `own_model` on, `model` and `ollama_url` are the typed-chat call's arguments; this replaces
    them for a Live turn with `[live]` model and the one injected lane URL.
    Context is capped at `[live] context_tokens` (16K). The tool limit is a
    floor, never a cut: it is at least typed chat's own diet size, so a spoken
    turn is never shown a narrower tool list than a typed one (2026-11-01).
    Typed chat never calls this.
    """
    if not own_model_on():
        return None
    limits = live_limits()
    cap = int(limits["context_tokens"])
    ctx = cap if context_length is None else min(int(context_length), cap)
    return {"model": current_live_model(), "ollama_url": lane_url(),
            "context_length": ctx, "tool_limit": live_tool_limit(),
            "lane_url": lane_url()}


#: Typed chat's own diet size (jarvis_agent.TOOL_DIET_LIMIT). A Live turn may
#: be shown MORE tools than this, never fewer: a spoken request must be able
#: to reach every tool a typed one can reach (the parity fix of 2026-11-01,
#: docs/LIVE-DESIGN.md 4.1). test_live_parity.py pins the two numbers equal, so
#: they cannot drift apart.
LIVE_TOOL_FLOOR = 8


def live_tool_limit() -> int:
    """How many tools Live shows the model - never fewer than typed chat.

    The measured warm saving is mostly prompt/context, so the top-K diet was
    cut to `[live] tool_limit` names on 2026-10-18. That cut also applied to
    the diet's full-list fallback, which meant a spoken question that matched
    no tool's hints was shown six arbitrary tools while the same typed words
    were shown every tool - a spoken request could not reach most of what
    Atlas can do. Since 2026-11-01 the value is a FLOOR: at least
    LIVE_TOOL_FLOOR (typed chat's own limit), and more if the owner raises
    `[live] tool_limit`. It still changes what is SHOWN, never what is
    allowed or what asks.
    """
    return max(LIVE_TOOL_FLOOR, _live_int("tool_limit", LIVE_TOOL_FLOOR, 3, 12))


def _tutor_hold() -> bool:
    """True while a lesson is paused by the learner ("take your time"). Any
    trouble reading it means no hold: the quiet rule then runs as it always did."""
    try:
        import jarvis_tutor
        return jarvis_tutor.hold_remaining() > 0
    except Exception:  # noqa: BLE001
        return False


#: "Hold on" in plain Live (2026-12-09, switched OFF): the owner says "hold on" /
#: "give me five minutes" and the quiet clock waits, so thinking is not "quiet".
#: `[live] hold_words = "on"` turns the phrases on; `[live] think_hold_s` (0 = off,
#: at most THINK_HOLD_MAX_S) keeps the quiet clock from ending a session while
#: Atlas is still working on the owner's last question. Both are capped, so a
#: forgotten hold cannot keep a microphone open.
HOLD_DEFAULT_S = 120
HOLD_MAX_S = 300
HOLD_MIN_S = 30
THINK_HOLD_MAX_S = 300
#: While Atlas is still answering a Live question the quiet clock waits (field
#: test 2026-12-22: Live ended "it was quiet" with a request still running).
#: Capped, so a turn that hangs cannot keep a microphone open.
WORKING_MAX_S = 300
SAY_HOLD = "Okay, I'll wait."
HOLD_PHRASES = frozenset({
    "hold on", "hang on", "wait", "one moment", "just a moment", "one second",
    "just a second", "one sec", "just a sec", "give me a minute", "give me a moment",
    "give me a second", "let me think", "hold on a second", "hold on a minute",
    "hold on a moment",
})


def hold_words_enabled() -> bool:
    return str(_live_cfg("hold_words", "off")).strip().lower() in ("on", "true", "yes", "1")


def think_hold_seconds() -> int:
    """0 (off, the default) .. THINK_HOLD_MAX_S."""
    return _live_int("think_hold_s", 0, 0, THINK_HOLD_MAX_S)


def hold_default_seconds() -> int:
    """How long a bare "hold on" waits: `[live] hold_s`, HOLD_MIN_S..HOLD_MAX_S
    (Settings -> "How long a plain "hold on" waits"). HOLD_DEFAULT_S when unset."""
    return _live_int("hold_s", HOLD_DEFAULT_S, HOLD_MIN_S, HOLD_MAX_S)


#: The spoken failure line (2026-12-10, switched OFF): when Live cannot get an
#: answer (the model is busy or not reachable) it says so out loud instead of
#: going silent, so a hands-free owner is not left wondering. A FIXED line: it
#: never carries anything heard or remembered. `[live] say_failures = "on"`.
SAY_FAILED = "Sorry, I couldn't get an answer. Try again in a moment."


def fail_line_enabled() -> bool:
    return str(_live_cfg("say_failures", "off")).strip().lower() in ("on", "true", "yes", "1")


def quiet_seconds() -> int:
    """How long a quiet Live session waits before it turns itself off.

    ONE READER OF ONE KEY. The value lives in `[live].quiet_s` in the owner's
    settings file, which is the key `jarvis_limits.LIMITS`' own row
    (`live_idle_seconds`) writes, and which the PC's Settings card and the
    phone's Limits plate change through `POST /api/limits/settings`. So the
    number the owner sees in Settings is the number this engine acts on - the
    spoken "make Atlas Live wait three minutes" goes through that same route.

    The bounds and the default come from the row itself when this backend has
    `jarvis_limits.py`; `QUIET_MIN_S`/`QUIET_MAX_S`/`QUIET_S` are only the
    fallback for a PC running this module without it. Bounding here as well as
    at the route is deliberate: a hand-edited `quiet_s = 99999` in the file must
    not keep a microphone open for a day, and a `quiet_s = 1` must not end Live
    before the owner can speak.
    """
    lo, hi, default = QUIET_MIN_S, QUIET_MAX_S, QUIET_S
    try:
        import jarvis_limits as limits
        row = limits.find("live_idle_seconds")
        if row is not None:
            lo, hi, default = int(row.low), int(row.high), int(row.default)
    except Exception:
        pass
    return _live_int("quiet_s", default, lo, hi)


def live_limits() -> dict:
    """The Live-only limits exposed in status; `[live]` may override them.

    `trust_window_s` is the SESSION now (`TRUST_SESSION_S`), and
    `trust_max_short_clips` is 0 - no cap - because one successful check
    verifies the whole session (the owner's request of 2026-11-01). The old
    `[live] trust_window_s` and `[live] trust_max_short_clips` keys are
    deliberately NOT read any more: an installed settings file still carrying
    `trust_window_s = 120` must not put the "say a full sentence so I can
    re-check your voice" line back two minutes after the owner verified.
    """
    return {"trust_window_s": int(TRUST_SESSION_S), "trust_max_short_clips": 0,
            "trust_first_s": TRUST_FIRST_S, "trust_steady_s": TRUST_STEADY_S,
            "trust_spot_s": TRUST_SPOT_S,
            "context_tokens": _live_int("context_tokens", 16384, 4096, 65536),
            "max_pause_ms": _live_int("max_pause_ms", 1500, 500, 4000),
            "tool_limit": live_tool_limit(),
            # How long a quiet moment after a sentence that sounds finished
            # lasts before Live sends it (2026-12-19; both apps used 200 ms).
            "ask_after_ms": _live_int("ask_after_ms", 500, 200, 1500),
            # ADDITIVE (2026-12-14): may the app send a "draft" of the clip
            # while it waits to be sure the owner has finished? An app that
            # does not know the field never sends one; a PC that does not send
            # it is never sent one.
            "early_start": early_start_on()}
#: The route both apps use.
ROUTE = "/api/voice/live"
TITLE = "Atlas Live"

#: Slice G's frozen contract (2026-10-21, docs/DESIGN-PHONE-LIVE-STREAM.md):
#: the persistent-stream URL is reserved here as a switched-off 501 stub. The
#: URL, the switch key and the refusal shape are fixed before any audio path
#: exists, so both apps and a later implementation cannot disagree about them.
#: NO AUDIO IS READ on this route: it never opens the microphone, never stores
#: a byte and never reaches the speech pipeline.
STREAM_ROUTE = "/api/live/stream"
STREAM_OFF_REASON = ("Atlas can't stream Live audio yet - the persistent "
                     "stream is switched off on this PC.")
STREAM_NOT_BUILT_REASON = ("Atlas can't stream Live audio yet - the persistent "
                           "stream is not built.")

#: The speech hand-off seam (Slice G, G2). The transport (`jarvis_live_stream`)
#: is built and switched off; it calls this callable with one complete WAV when
#: the phone sends `end_turn`. It stays None until the slice that wires the
#: one-shot `hear()` path sets it - until then a served stream refuses the turn
#: in plain words rather than pretending to answer, and the switch is OFF by
#: default anyway. Tests inject their own callable here.
_STREAM_SINK = None


#: "Live goes first" (the Atlas Live research plan's step 2, 2026-12-13): while
#: a Live session is on, the PC's own background model work waits, so a Live
#: turn never queues behind it. Only ONE model call runs at a time on this PC
#: (OLLAMA_NUM_PARALLEL=1), so a background call that starts first makes the
#: owner's next spoken question wait for it. Two kinds of background work ask
#: the model by themselves today, and both wait:
#:   * the learning pass, which runs after 45 seconds of quiet - a pause in a
#:     Live conversation is exactly that. While Live is on, its own loop wakes
#:     the learner every second, the same signal a new chat turn sends, so the
#:     learner's quiet wait starts again and the pass runs after Live ends;
#:   * the background job queue, ticked by the 30-minute heartbeat. A tick
#:     that comes while Live is on is skipped; the next one runs it.
#: ON by default since 2026-12-19 (the owner's pick after the 2026-12-18 field
#: test, where Live's delay ran 4.5 to 23 seconds), and a missing key is ON. It
#: is the `live_goes_first` row in Settings (jarvis_limits), so either app, chat
#: or Live can turn it off; `go_first = false` in the file still means off.
GO_FIRST_SETTING = "go_first"


def go_first_on() -> bool:
    """`[live] go_first` - ON unless it really says false."""
    value = _live_cfg(GO_FIRST_SETTING, True)
    if value is True:
        return True
    if value is False:
        return False
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() not in ("0", "false", "no", "off")
    return True


#: "Start working early" (the owner's pick 3B of 2026-12-14, ON by default).
#: While Live waits to be sure the owner has finished a sentence that SOUNDS
#: unfinished (Smart Turn said "not yet", so the app keeps listening up to
#: `max_pause_ms`), the app sends the clip so far as a DRAFT. The PC turns the
#: draft into words beside nothing else and keeps them for a few seconds
#: (`jarvis_speech._Draft`). If the owner says nothing more, the app sends that
#: SAME clip as the real turn and the words are already made; if the owner
#: carries on, the longer clip is a different clip and the draft's words are
#: thrown away unread. A draft never answers, never runs the voice check's
#: session steps, a Live phrase, a tool or the model, and never speaks.
EARLY_START_SETTING = "early_start"


def early_start_on() -> bool:
    """`[live] early_start` - ON unless it says off (the owner chose ON by
    default, 2026-12-14). Anything that is not plainly off reads as on."""
    value = _live_cfg(EARLY_START_SETTING, True)
    if value is False:
        return False
    return not (isinstance(value, str)
                and value.strip().lower() in ("0", "false", "no", "off"))


def background_waits(engine=None) -> bool:
    """Should the PC's own background model work wait right now? True only
    when `[live] go_first` is on AND a Live session is on (or paused). Never
    raises: anything it cannot read means False, so a broken check can never
    stop background work for good."""
    try:
        if not go_first_on():
            return False
        eng = engine if engine is not None else globals().get("ENGINE")
        return bool(eng is not None and eng._on())
    except Exception:
        return False


def _learner_objects() -> list:
    """The HUD's learner, wherever the server runs from: `jarvis_hud` when
    imported, `__main__` when started as a script. Only an object with the
    learner's own wake signal (`_woken`, a threading.Event) counts."""
    found = []
    for name in ("jarvis_hud", "__main__"):
        mod = sys.modules.get(name)
        got = getattr(mod, "LEARNER", None) if mod is not None else None
        woken = getattr(got, "_woken", None)
        if got is not None and hasattr(woken, "set") and got not in found:
            found.append(got)
    return found


def hold_learner(learners=None) -> int:
    """Restart the learner's quiet wait, as a new chat turn would. Returns how
    many learners were held. Wakes it ONLY - nothing is offered, read, kept or
    dropped, and a pass already running is not stopped."""
    held = 0
    for got in (_learner_objects() if learners is None else learners):
        try:
            got._woken.set()
            held += 1
        except Exception:
            continue
    return held


def stream_enabled() -> bool:
    """The `[live] stream` switch: OFF by default, and a missing key is OFF.

    A settings file with no `[live]` table, or with the key absent, is never
    read as permission (the same rule `[app_control]` keeps). The value may be
    a real TOML boolean or one of the plain on/off words an older hand edit
    might write; anything else is OFF.
    """
    value = _live_cfg("stream", False)
    if value is True:
        return True
    return isinstance(value, str) and value.strip().lower() in (
        "1", "true", "yes", "on")


def stream_stub(enabled: Optional[bool] = None) -> tuple:
    """(501, body) for the frozen route. It never reads, stores or plays audio.

    `enabled=None` reads the switch; a caller (the suite) may pass one so the
    two states are testable without touching a settings file. Both states are
    501 on purpose: this slice freezes the contract, it does not build the
    transport - "switched off" and "not built yet" are different sentences for
    the owner, and neither ever pretends the feature works.
    """
    on = stream_enabled() if enabled is None else bool(enabled)
    return 501, {"ok": False, "available": False, "enabled": on,
                 "stream": "not_built" if on else "off",
                 "error": STREAM_NOT_BUILT_REASON if on else STREAM_OFF_REASON}

OFF, ON, PAUSED, ENDED = "off", "on", "paused", "ended"

# --------------------------------------------------------------------------
#   Fixed words - the apps show and say these, never anything heard
# --------------------------------------------------------------------------

#: Every pause line says what happens next, or what to do (the review of
#: 2026-09-28). Neither "tap" nor "click": the same words go to both apps.
PAUSE_WORDS = {
    "card": "Waiting for the card - approve or deny it, and Live carries on",
    "cards_unknown": "Paused: can't check for cards - Live carries on when it can, or use End Live",
    "other_voices": "Paused: other voices - just talk to carry on, or use Carry on",
    "voice_trouble": ("Paused: I'm having trouble recognising your voice - move closer or "
                      "retrain, then talk to carry on"),
}
#: The pauses the owner's own voice ends by itself (the clip is CHECKED, never
#: transcribed, while paused; the owner's voice carries on without a tap).
VOICE_PAUSES = ("other_voices", "voice_trouble")
#: The pauses for cards: nothing is checked until the card is decided.
CARD_PAUSES = ("card", "cards_unknown")
HINT_WORDS = {
    "other_voices": "Hearing other voices - only yours counts",
    "voice_trouble": "I'm having trouble recognising your voice - move closer or retrain",
}
#: Why the microphone is closed: the owner muted, or a call (the apps see it:
#: the phone's call state, another program using the PC's microphone).
MUTE_WORDS = {
    "owner": "Mic off - Atlas can't hear you. Use Mic on to carry on",
    "call": "Paused: you're on a call - Live carries on after it, or use Listen anyway",
    "mic_in_use": ("Paused: another program is using the microphone - Live carries on when "
                   "it lets go, or use Listen anyway"),
}
MUTE_WHYS = tuple(MUTE_WORDS)
#: Why it ended, as whole sentences - shown under "Atlas Live ended".
END_WORDS = {
    "owner": "You ended it.",
    "bye": "You said that's all.",
    "quiet": "It was quiet for a while.",
    "time": "The time was up.",
    "stop_all": "Stop everything ended it.",
    "other_device": "It moved to your other device.",
    "untrained_off": "Live without voice training is over. Start Live again.",
    "locked": "Windows locked.",
    "slept": "The PC went to sleep.",
    "app_lock": "App lock came on.",
    "standby": "Atlas went on standby.",
    # The phone's "End Live when: Only when the phone's screen locks" (the
    # owner's decision of 2026-09-28, the Atlas Live extras): the phone
    # reports it when its own screen lock comes on.
    "screen_lock": "The phone's screen locked.",
    # WHY THE PHONE'S LIVE STOPPED, when Android is what stopped it (the
    # owner's Pixel 9, 2026-10-17). These are the phone's reasons, reported
    # over the same stop route; the phone's own words for the same events are
    # APP_STOP_WORDS below, and the shared fixture pins both (they are the
    # same sentences). Owner's rule: the end screen must never blame him for
    # something he did not do.
    "fgs_refused": ("Android ended it: it would not let Atlas Live use the microphone "
                    "in the background."),
    "mic_permission": ("Atlas needs the microphone for Atlas Live. Allow it, then start "
                       "Live again."),
    "mic_stopped": "The microphone stopped. Start Atlas Live again from the Live screen.",
    # The fallback for an end nobody explained (an unknown wire reason, or one
    # missing). NEVER "owner": that was the lie - an end nobody supplied used
    # to reach the PC as "owner" and both apps then said "You ended it."
    "unknown": "Live ended.",
}

#: The end reasons an APP may report (POST {"do": "stop", "why": ...}). The
#: rest are the PC's own. The last three are the phone's microphone-service
#: reasons (2026-10-17); the phone sends them, the PC words them.
APP_END_REASONS = ("owner", "app_lock", "locked", "screen_lock",
                   "fgs_refused", "mic_permission", "mic_stopped")

#: The APP's own line while its microphone stopped - not the PC's words (an
#: app shows these beside its buttons; END_WORDS is the ended screen). The
#: phone's LiveRules constants are held to these by the shared fixture
#: (tools/gen_live_cases.py writes it; the phone's JVM test reads it), so the
#: two apps and the PC cannot drift apart.
APP_STOP_WORDS = {
    "fgs_refused": ("Android did not let Atlas Live use the microphone in the background. "
                    "Open Atlas, then start Live from the Live screen."),
    "mic_permission": ("Atlas needs the microphone for Atlas Live. Allow it, then start "
                       "Live again."),
    "mic_stopped": "The microphone stopped. Start Atlas Live again from the Live screen.",
}


#: What Atlas says, in fixed words - safe in any room (nothing heard, nothing
#: private). jarvis_speech hands the right one to the app as `live_say`. Any
#: phrase they ask the owner to say is long enough to pass the 2-second
#: voice check at Very strict.
SAY_STARTED = "I'm listening."
SAY_WAKING = "Waking up, a few seconds."
SAY_SHORT = "Say a bit more, so I can tell it's you."
SAY_BYE = "Okay. Live ended."
SAY_EXTENDED = "Okay, {n} more minutes."
SAY_WARN = "Two minutes left. To keep going, say: give me twenty more minutes."
SAY_QUIET = "Live ended - it was quiet."
#: What the device the session was on SAYS when Live ended by itself (the
#: review of 2026-09-28: it used to end without a word for most reasons).
#: None for the owner's own End (a short end tone only), "that's all"
#: (SAY_BYE already), Stop everything (the owner asked for quiet), or a
#: locked or sleeping PC (nobody is there to hear it).
END_SAID = {
    "quiet": SAY_QUIET,
    "time": "Live ended - the time was up.",
    "app_lock": "Live ended - App lock came on.",
    "standby": "Live ended - Atlas is on standby.",
    "other_device": "Live moved to your other device.",
}
#: What both apps SHOW while a session that just started is not ready to hear
#: yet: the microphone is open and the PC is warming the engines behind it
#: (status()["starting"]). Shown, never said - the ready line (SAY_STARTED) is
#: the one that means "I can hear you now". An older app that does not know the
#: key simply shows the session as it always did.
START_WORDS = "Starting microphone & voice..."
#: Every fixed line, for the apps' shared fixture (tools/gen_live_cases.py).
LINES = {"started": SAY_STARTED, "waking": SAY_WAKING, "short": SAY_SHORT, "bye": SAY_BYE,
         "extended": SAY_EXTENDED, "warn": SAY_WARN, "quiet": SAY_QUIET,
         "failed": SAY_FAILED}
#: Lines that must NOT restart the quiet clock when Atlas says them: asking
#: for more words is not a conversation going on.
QUIET_KEEPS = frozenset({SAY_SHORT})

#: What both apps SHOW (never say): fixed words.
SEEN = {
    "short": "Didn't catch that - say a bit more",
    "heard": "Heard you - thinking",
    "quiet_warn": "Live ends soon - it's quiet. Say something to keep going",
    # The owner, 2026-11-02: "get rid of the 'or use end live' wording." End
    # Live is a button on the same card, so the sentence teaches only the
    # spoken phrase that ends Live by voice.
    "end_hint": "To end, say \"Okay Atlas, that's all for now\".",
    "call_unknown": "Atlas can't tell when you're on a call - use Mic off",
    "move": "Live is on your {device} - move it here?",
    "elsewhere": "Atlas Live is on your {device}",
    "not_for_me": "(not for Atlas)",
    "trouble": "Heard you, but the words couldn't be made out - say it again",
    "busy_mic": "Atlas Live is already listening - just talk",
    # Incognito is on (the owner, 2026-09-29): an incognito chat is never in
    # History, so a Live session started in one is not kept either. Shown by
    # both apps while Incognito is on; the PC only supplies the words.
    "temporary_on": "Incognito is on - this Live session will not be kept in History.",
}
#: How each device is named in words ("Live is on your PC") - never
#: "desktop" in anything the owner reads or hears.
DEVICE_WORDS = {"desktop": "PC", "phone": "phone"}


def device_words(device) -> str:
    """"PC", "phone", or "other device"."""
    return DEVICE_WORDS.get(str(device or ""), "other device")


#: Why Live will not start: no real voice check (broad mode, no voice print
#: for this microphone, or no voice-ID model). Each app's own place to train
#: it is added (needs_voice_words); both apps also offer a button there.
NEEDS_VOICE = "Atlas Live didn't start: it needs your voice trained first."
NEEDS_VOICE_WHERE = {"desktop": "Settings, then Voice", "phone": "Settings, then Train my voice"}
#: An untrained session on the phone needs the lock screen out of the way: with
#: no voice to check, the phone's own lock is the only thing left that says who
#: is holding it. A phone that did not say (an older app) is read as locked.
UNTRAINED_NEEDS_UNLOCK = ("Unlock your phone first. Without a trained voice, Atlas Live "
                          "only starts on an unlocked phone.")
UNTRAINED_NEEDS_WINDOWS = ("Unlock Windows first. Without a trained voice, Atlas Live only "
                           "starts on an unlocked PC.")
SAY_UNTRAINED_OVER = "Atlas Live without voice training has ended. Start Live again."
#: An untrained phone session hears nothing unless the phone said it was
#: unlocked this recently, and ends when it has been silent this long.
UNLOCK_STALE_S = 20.0
UNLOCK_END_S = 60.0
#: How long after an untrained session ends a Live question is still marked.
UNTRAINED_LINGER_S = 120.0
#: How long Windows may give no answer about its lock screen (a window
#: changing does, for a moment) before an untrained session on the PC ends.
#: Nothing is heard meanwhile.
LOCK_UNSURE_S = 5.0
#: What both apps show for the whole of an untrained session.
UNTRAINED_WORDS = ("Your voice isn't trained, so anyone near the microphone can talk to "
                   "Atlas. It can set timers, reminders and to-dos and cancel a timer; "
                   "web searches, lights, plugs and fans ask on a card; approvals need "
                   "your tap.")
#: The reminder's reasons, one sentence each, shown in turn.
VOICE_REMINDERS = (
    "Train your voice so Atlas answers you and not a TV or someone else in the room.",
    "With your voice trained, Atlas can change and cancel things by voice and use what it "
    "remembers.",
    "With your voice trained, Atlas can tell it is you, so it can read private answers "
    "aloud when you have allowed that.",
)
#: A reminder is shown at most this often (seconds): once a week, while this
#: process keeps running. Only the owner's own "Don't remind me" choice is
#: saved; when a reminder was last shown and how many times is never written.
VOICE_REMINDER_EVERY_S = 7 * 86400
VOICE_REMINDER_FILE = "voice-reminder.json"
#: When the reminder was last shown and how many times, in memory only: a
#: restart forgets them, so the first reminder may show again. The file holds
#: only {"off": bool}.
_REMINDER_SHOWN = {"last": 0.0, "n": 0}
_REMINDER_LOCK = threading.Lock()
#: How long the words of an unverified clip are remembered (as a one-way hash,
#: never the words), so the chat turn that carries them is marked unverified
#: even after the session ends, and when the app sends the chat again.
UNVERIFIED_KEEP_S = MAX_MINUTES * 60.0
#: Why a `live` clip was refused before anything looked at it.
NOT_ON = "Atlas Live is not on for this device"
NOT_ON_OTHER = "Atlas Live is on your {device}"

# --------------------------------------------------------------------------
#   When App lock ends a session on the PC (the owner's decision of
#   2026-09-28): by default when App lock would ask again ("Lock again
#   after", 1 minute after the owner last touched an Atlas window - talking
#   does not count), with the voice setting `live_end` to end it only when
#   Windows itself locks. The looser choice is an approval card
#   (jarvis_voice_enroll); the stricter one is immediate. The desktop app
#   reads it from status()["end_on"]. The phone keeps App lock's own rule.
# --------------------------------------------------------------------------

END_ON_APP_LOCK = "app_lock"
END_ON_WINDOWS_LOCK = "windows_lock"
#: jarvis_voice's `live_end` values, and what each means here.
_END_ON = {"live_end_app_lock": END_ON_APP_LOCK, "live_end_windows_lock": END_ON_WINDOWS_LOCK}


def _default_untrained(device: str) -> bool:
    """True only when the owner's switch is on AND there is NO voice print at
    all for this microphone (or the general one it falls back to) while the
    voice check is on and in owner mode. Anything unreadable is False: Live
    then refuses, as before."""
    try:
        if not untrained_setting():
            return False
        import jarvis_voice as V
        cfg = getattr(V, "_cfg")
        if not bool(cfg("enabled", True)):
            return False
        if str(cfg("mode", "owner") or "owner").strip().lower() != "owner":
            return False
        return V.find_profile(device)[0] is None
    except Exception:
        return False


# --------------------------------------------------------------------------
#   The switch: "Use Atlas Live without voice training" (off by default)
# --------------------------------------------------------------------------

UNTRAINED_FILE = "untrained.json"
UNTRAINED_SETTING = "live_without_voice_training"
UNTRAINED_ACTION = "change_own_config"
UNTRAINED_CARD = ("Let Atlas Live start without voice training? Anyone near the microphone, "
                  "a TV too, could talk to it. It could add timers, reminders and to-dos, "
                  "cancel a timer, and show your email or calendar on the screen. It would "
                  "not read those aloud or use saved memories. Web searches, lights, plugs "
                  "and fans would ask you on a card each time.")
UNTRAINED_CARD_WHY = "let Atlas Live start before your voice is trained"
UNTRAINED_ON_WORDS = ("On: Atlas Live can start from a button before your voice is trained. "
                      "Train your voice so Atlas knows it is you.")
UNTRAINED_OFF_WORDS = "Off: Atlas Live needs your voice trained first."
_UNTRAINED_LOCK = threading.Lock()
_UNTRAINED_SWITCH = threading.Lock()
_UNTRAINED_PENDING: dict = {}
_UNTRAINED_WITHDRAWN: set = set()


def _untrained_path() -> Path:
    return _config_dir() / "live" / UNTRAINED_FILE


def untrained_setting() -> bool:
    """Off unless the file says exactly {"on": true}."""
    try:
        return json.loads(_untrained_path().read_text(encoding="utf-8")).get("on") is True
    except Exception:
        return False


def _save_untrained(on: bool) -> dict:
    path = _untrained_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps({"on": bool(on)}) + "\n", encoding="utf-8")
        tmp.replace(path)
    except Exception as exc:
        return {"ok": False, "error": f"could not save that setting ({type(exc).__name__})"}
    return {"ok": True}


def untrained_status() -> dict:
    on = untrained_setting()
    with _UNTRAINED_LOCK:
        waiting = bool(_UNTRAINED_PENDING)
    return {"on": on, "waiting": waiting, "default": False,
            "words": UNTRAINED_ON_WORDS if on else UNTRAINED_OFF_WORDS}


def _untrained_card_ask(pid: str, gate: Callable, tier_of: Callable) -> None:
    """The ON card's own thread: raise it, wait for the owner, save if yes."""
    def finish(outcome: str) -> None:
        with _UNTRAINED_LOCK:
            if _UNTRAINED_PENDING.get("id") == pid:
                _UNTRAINED_PENDING.clear()
            _UNTRAINED_WITHDRAWN.discard(pid)

    detail = {"text": UNTRAINED_CARD, "what": UNTRAINED_CARD_WHY, "leaves_this_pc": False}
    try:
        verdict = gate(UNTRAINED_ACTION, detail, UNTRAINED_CARD)
    except Exception as exc:
        return finish(f"refused:{type(exc).__name__}")
    tier = getattr(verdict, "tier", "unknown")
    allowed = getattr(verdict, "allowed", False) is True
    outcome = getattr(verdict, "outcome", None) or (
        "approved" if (allowed and tier == "ask") else "refused")
    if tier != "ask" or tier_of(UNTRAINED_ACTION) != "ask":
        return finish("refused:tier")
    if not (allowed and outcome == "approved"):
        return finish(str(outcome))
    with _UNTRAINED_SWITCH:
        with _UNTRAINED_LOCK:
            withdrawn = pid in _UNTRAINED_WITHDRAWN
        if withdrawn:
            return finish("withdrawn")
        saved = _save_untrained(True)
        return finish("enabled" if saved.get("ok") else "failed")


def request_untrained(body=None, *, gate: Optional[Callable] = None,
                      tier_of: Optional[Callable[[str], str]] = None,
                      spawn: Optional[Callable] = None) -> tuple:
    """POST /api/voice/live {"do": "untrained", "enabled": bool|absent}.

    No `enabled` reads it. OFF is at once: it withdraws a waiting card and ends
    an untrained session. ON is 202 while ONE card waits."""
    body = body if body is not None else {}
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "send a JSON object"}
    gate = gate or _voice_check_gate
    tier_of = tier_of or _voice_check_tier
    spawn = spawn or _voice_check_spawn
    enabled = body.get("enabled", None)
    if enabled is None:
        out = untrained_status()
        out.update(ok=True, message=out["words"])
        return 200, out
    if not isinstance(enabled, bool):
        return 400, {"ok": False,
                     "error": 'need {"enabled": true|false}, or no "enabled" to read it'}
    if not enabled:
        with _UNTRAINED_SWITCH:
            with _UNTRAINED_LOCK:
                if _UNTRAINED_PENDING:
                    _UNTRAINED_WITHDRAWN.add(_UNTRAINED_PENDING["id"])
                    _UNTRAINED_PENDING.clear()
            saved = _save_untrained(False)
        if saved.get("ok") is False:
            return 500, saved
        engine = globals().get("ENGINE")
        if engine is not None:
            engine.end_untrained("untrained_off")
        return 200, {"ok": True, "on": False, "waiting": False,
                     "message": UNTRAINED_OFF_WORDS}
    if untrained_setting():
        return 200, {"ok": True, "on": True, "waiting": False, "message": UNTRAINED_ON_WORDS}
    if tier_of(UNTRAINED_ACTION) != "ask":
        return 503, {"ok": False, "error": (
            "Turning this on needs a person to say yes, so "
            f"{UNTRAINED_ACTION} must be 'ask' in your settings file")}
    with _UNTRAINED_LOCK:
        if _UNTRAINED_PENDING:
            return 202, {"ok": True, "on": False, "waiting": True,
                         "message": "A card for this is already waiting for your approval."}
        pid = hashlib.sha1(f"{time.time()}-{id(body)}".encode()).hexdigest()[:16]
        _UNTRAINED_PENDING.update(id=pid, since=time.time())
    try:
        spawn(lambda: _untrained_card_ask(pid, gate, tier_of))
    except Exception:
        with _UNTRAINED_LOCK:
            _UNTRAINED_PENDING.clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "on": False, "waiting": True,
                 "message": "Waiting for your approval. It turns on only if you approve "
                            "the card, on your PC or phone."}


def _reminder_path() -> Path:
    return _config_dir() / "live" / VOICE_REMINDER_FILE


def _read_reminder() -> dict:
    """Only the owner's choice {"off": bool} - never a history of reminders.

    An older build of this PR also stored "last" and "n" here; those keys are
    ignored now, and _write_reminder drops them the next time the choice is
    changed."""
    try:
        doc = json.loads(_reminder_path().read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(doc, dict):
        return {}
    off = doc.get("off")
    return {"off": off} if isinstance(off, bool) else {}


def _write_reminder(doc: dict) -> bool:
    """Save only the owner's own choice. No last-shown time, no count."""
    path = _reminder_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps({"off": bool(doc.get("off"))}, sort_keys=True) + "\n",
                       encoding="utf-8")
        tmp.replace(path)
        return True
    except Exception:
        return False


def voice_reminders_on() -> bool:
    """On unless the owner said "Don't remind me"."""
    return _read_reminder().get("off") is not True


def set_voice_reminders(on: bool) -> bool:
    """A reminder is only a reminder, so switching it either way needs no card.

    Only this choice is saved, never when a reminder was last shown."""
    return _write_reminder({"off": not on})


def _due_reminder(now: float) -> Optional[str]:
    """The reason to show now, or None. Counts it as shown, in memory only.

    Wall clock. Nothing about showing it is written to disk, so a restart
    forgets when it was last shown and how many times (and may show the first
    reason again); only the owner's "Don't remind me" choice persists."""
    if not voice_reminders_on():
        return None
    with _REMINDER_LOCK:
        last = float(_REMINDER_SHOWN.get("last") or 0.0)
        n = int(_REMINDER_SHOWN.get("n") or 0)
        if last and 0 <= now - last < VOICE_REMINDER_EVERY_S:
            return None
        _REMINDER_SHOWN["last"], _REMINDER_SHOWN["n"] = now, n + 1
    return VOICE_REMINDERS[n % len(VOICE_REMINDERS)]


# --------------------------------------------------------------------------
#   Unverified words: an untrained session's clips, and the chat turn
# --------------------------------------------------------------------------

_UNVERIFIED_LOCK = threading.Lock()
_UNVERIFIED: dict = {}          # sha256 of the words -> monotonic time heard


def _words_key(text) -> str:
    return hashlib.sha256(" ".join(str(text or "").lower().split()).encode("utf-8")).hexdigest()


def note_unverified(text) -> None:
    """jarvis_speech: these words came from a clip no voice check ran on."""
    if not str(text or "").strip():
        return
    now = time.monotonic()
    with _UNVERIFIED_LOCK:
        for k in [k for k, at in _UNVERIFIED.items() if now - at > UNVERIFIED_KEEP_S]:
            _UNVERIFIED.pop(k, None)
        _UNVERIFIED[_words_key(text)] = now


def forget_unverified() -> None:
    """A checked session began: the same words said now are the owner's."""
    with _UNVERIFIED_LOCK:
        _UNVERIFIED.clear()


def _was_unverified(text) -> bool:
    with _UNVERIFIED_LOCK:
        at = _UNVERIFIED.get(_words_key(text))
    return at is not None and time.monotonic() - at <= UNVERIFIED_KEEP_S


#: What stands where Atlas's earlier answers were, in an unverified turn: an
#: answer can quote the owner's mail or calendar, and "say that again" from
#: anyone in the room must not read it out.
EARLIER_ANSWER = "(answered on the screen)"
#: How many earlier unverified questions an unverified turn keeps.
EARLIER_KEPT = 6


def _message_words(m: dict) -> str:
    content = m.get("content")
    if isinstance(content, list):
        content = " ".join(str(p.get("text") or "") for p in content
                           if isinstance(p, dict))
    return str(content or "")


def mark_unverified(body) -> bool:
    """A /api/chat request, changed IN PLACE when its newest question came from
    an unverified clip. True when it did. Never raises.

    Which words count: any spoken message whose words match a clip no voice
    check ran on (by their hash, whatever the session is doing by now), and,
    while an untrained session is on, the newest spoken message whatever it
    says. Each is marked `voice_unverified` (not the owner's own words).

    When the NEWEST is one of them, the whole request is made strict:
    temporary (no saved memories, nothing learned or kept, no cloud), no cloud
    lane or yes, no project, no picture, file, screen or shared text, and no
    history but the earlier unverified questions."""
    try:
        msgs = body.get("messages") if isinstance(body, dict) else None
        if not isinstance(msgs, list):
            return False
        users = [m for m in msgs if isinstance(m, dict) and m.get("role") == "user"]
        if not users:
            return False
        newest = users[-1]
        engine = globals().get("ENGINE")
        open_session = engine is not None and engine.untrained_on()
        # A Live question can arrive after its untrained session ended (the
        # phone locked), with words the app joined together, so no hash
        # matches: for a little while such a question is still marked.
        just_ended = engine is not None and engine.untrained_just_ended()
        for m in users:
            tag = m.get("provenance")
            if tag == "voice_unverified":
                continue
            # "picture_caption" is a picture with the owner's words, typed OR
            # spoken: by itself it does not say "spoken". A spoken one is
            # caught by its live mark or its words (the apps also send an
            # unchecked one as "voice_unverified" themselves).
            said = tag == "voice" or m.get("live") is True
            if (said or tag == "picture_caption") and _was_unverified(_message_words(m)):
                m["provenance"] = "voice_unverified"
            elif m is newest and ((open_session and said)
                                  or (just_ended and m.get("live") is True)):
                m["provenance"] = "voice_unverified"
        if newest.get("provenance") != "voice_unverified":
            return False
        earlier = [m for m in users[:-1]
                   if m.get("provenance") == "voice_unverified"][-EARLIER_KEPT:]
        keep = []
        for m in earlier:
            keep.append({"role": "user", "content": _message_words(m),
                         "provenance": "voice_unverified", "live": True})
            keep.append({"role": "assistant", "content": EARLIER_ANSWER})
        last = {"role": "user", "content": _message_words(newest),
                "provenance": "voice_unverified", "live": True}
        for k in ("conversation_id", "device"):
            if k in newest:
                last[k] = newest[k]
        msgs[:] = keep + [last]
        # Whether the app itself said this was Atlas Live (the line above says
        # "live" whatever it was, to keep the stricter Live rules). setdefault:
        # a second marking of the same request must not change the answer.
        body.setdefault("said_in_live", newest.get("live") is True)
        body["temporary"] = True
        body["auto"] = True
        for k in ("lane", "cloud_yes", "project", "has_image"):
            body.pop(k, None)
        return True
    except Exception:           # a turn that cannot be read is not broken by this
        return False


def is_unverified_turn(body) -> bool:
    """Is the newest question of this request marked as unverified?"""
    try:
        users = [m for m in body.get("messages") or []
                 if isinstance(m, dict) and m.get("role") == "user"]
        return bool(users) and users[-1].get("provenance") == "voice_unverified"
    except Exception:
        return False


def needs_voice_words(device) -> str:
    """NEEDS_VOICE, with where to train the voice on `device`."""
    where = NEEDS_VOICE_WHERE.get(str(device or ""))
    return f"{NEEDS_VOICE[:-1]} - {where}." if where else NEEDS_VOICE

# --------------------------------------------------------------------------
#   Side talk (the owner's answer of 2026-09-28): the owner talking to
#   someone else. The model is told (MODEL_NOTE, added by jarvis_agent to a
#   spoken Live turn only) to answer with the marker alone; both apps then
#   say nothing and show at most "(not for Atlas)", and the turn is never
#   learned from or counted. It is NOT kept in chat history at all (the
#   owner's answer of 2026-09-28): jarvis_chat_log.record_turn drops a turn
#   whose `side_talk` is true, and both apps leave it out of the
#   conversation they send next.
# --------------------------------------------------------------------------

SIDE_TALK_MARK = "[not for me]"
#: The note jarvis_agent adds, never first, to a SPOKEN Live turn's request
#: for this PC's model - never to the caller's messages, never to a cloud
#: model (the same placing as SPOKEN_NOTE).
MODEL_NOTE = (
    "This is a live spoken conversation: the owner is listening hands-free and may not be "
    "looking at the monitor, so the answer must be complete as speech. Never answer that "
    "the answer is on the screen, in the chat, below, or in a table - a screen line is "
    "never the answer. When you already have the answer in hand - a tool result, a page "
    "you read, a quick fact, a list - SAY it: the key answer in one to four clear "
    "sentences, and when it is a list or a table read the first five items or rows aloud "
    "as plain prose, then say how many more there are. Write it the way it is said aloud: "
    "no Markdown, no bullets, no table. The owner's very short replies, like yes or no, "
    "cannot be checked by their voice, so do not end with a yes-or-no question: when you "
    "need a choice, name the options in a few words each, so the owner can say one as a "
    "full phrase. If these words were clearly said to someone else in the room and not to "
    "you, reply with exactly " + SIDE_TALK_MARK + " and nothing else.")


def is_side_talk(answer) -> bool:
    """Is this whole answer the side-talk marker (any case, a full stop or
    spaces around it allowed)?"""
    a = str(answer or "").strip().lower().rstrip(".").strip()
    return a == SIDE_TALK_MARK


_SIDE: "OrderedDict[str, float]" = OrderedDict()
_SIDE_LOCK = threading.Lock()


def _side_key(text) -> str:
    t = " ".join(str(text or "").lower().split())
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def note_side_talk(text, now: Optional[float] = None) -> None:
    """jarvis_agent: the model called this turn side talk. Its words are
    remembered as a one-way hash, for a day, so the learner skips them
    (was_side_talk) - never the words themselves. Live's turn count does not
    count it either."""
    if not str(text or "").strip():
        return
    now = time.time() if now is None else now
    with _SIDE_LOCK:
        _SIDE.pop(_side_key(text), None)
        _SIDE[_side_key(text)] = now
        while len(_SIDE) > SIDE_TALK_MAX:
            _SIDE.popitem(last=False)
    try:
        ENGINE.uncount_turn()
    except Exception:
        pass


def was_side_talk(text, now: Optional[float] = None) -> bool:
    """jarvis_intake.owner_turns: were these words side talk (within a day)?"""
    now = time.time() if now is None else now
    with _SIDE_LOCK:
        at = _SIDE.get(_side_key(text))
    return at is not None and now - at <= SIDE_TALK_KEEP_S


# --------------------------------------------------------------------------
#   What the owner says to start, end and extend it
#
#   A GRAMMAR, like jarvis_quick.py: the WHOLE sentence must match, after a
#   leading "hey Atlas" / "Atlas" / "okay" / "thanks" / "no" / "please" and
#   a trailing "please" / "thanks" / "Atlas" are taken off. Only words that
#   passed the owner check ever reach this (jarvis_speech.hear); the model has
#   no tool that starts Live, so nothing it reads - and no schedule - can
#   start one. Plain "stop" is NOT here: it still only stops Atlas talking.
#   A phrase must still be LONG ENOUGH for the voice check (2 seconds at Very
#   strict, quiet included) - said on its own, "bye" is refused as too
#   short, so every phrase Atlas teaches is a longer one.
# --------------------------------------------------------------------------

START_PHRASES = frozenset({
    "let's talk", "lets talk", "let us talk", "go live", "start live",
    "start atlas live", "start a live conversation",
})
#: Not here, on purpose (the review of 2026-09-28): a bare "that's it",
#: "I'm done", "we're done" or "all done" - everyday confirmations ("Right,
#: that's it.", "Okay, I'm done." about a task) that used to end Live. Each
#: counts only with "for now" or with Live named.
END_PHRASES = frozenset({
    "that's all", "that is all", "thats all", "that's all for now", "that is all for now",
    "that's all for now bye", "that's all bye", "that's all thanks bye",
    "that's it for now", "that is it for now", "thats it for now",
    "that'll be all", "that will be all", "thatll be all",
    "i'm done for now", "i am done for now", "im done for now",
    "we're done for now", "we are done for now",
    "i'm done with live", "we're done with live", "that's it for live",
    "bye", "goodbye", "good bye", "bye bye", "bye for now", "bye then",
    "stop live", "end live", "stop atlas live", "end atlas live", "exit live",
    "end the conversation", "end this conversation",
})
_NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10,
                 "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
                 "forty five": 45, "fifty": 50, "sixty": 60}
_EXTEND_RX = re.compile(
    # "me ...": the microphone can lose the first word of "give me 20 more
    # minutes" (field test 2026-12-31), and it must still extend.
    r"^(?:give me |me |i need |add |can i have |can we have |let's have |another )?"
    r"(?:(?P<n>\d{1,3}|"
    + "|".join(sorted(_NUMBER_WORDS, key=len, reverse=True))
    + r") )?more (?:time|minutes?)$")
_HOLD_RX = re.compile(
    r"^give me (?P<n>\d{1,2}|"
    + "|".join(sorted(_NUMBER_WORDS, key=len, reverse=True))
    + r") minutes?$")
# Only "atlas": the old name is not accepted (the owner's ruling, 2026-12-20).
_LEAD = re.compile(r"^(?:(?:hey|hi|ok|okay|alright|all right|so|well|um|uh|please|atlas|"
                   r"thanks|thank you|cheers|great|perfect|right|no(?! more))\b[\s,]*)+")
_TRAIL = re.compile(r"(?:[\s,]+(?:please|thanks|thank you|atlas|then))+$")


def normalise(text) -> str:
    t = str(text or "").lower().replace("’", "'").replace("‘", "'")
    t = re.sub(r"[^a-z0-9' ]+", " ", t)
    t = " ".join(t.split())
    # "that's all" keeps its apostrophe; a stray leading or trailing one goes.
    t = t.strip("' ")
    prev = None
    while prev != t:
        prev = t
        t = _LEAD.sub("", t).strip()
        t = _TRAIL.sub("", t).strip()
    return t


def phrase(text) -> Optional[tuple]:
    """("start"|"end"|"extend", minutes or None) when the whole sentence is one
    of Live's own phrases, else None."""
    t = normalise(text)
    if not t:
        return None
    if t in START_PHRASES or t in own_start_phrases():
        return ("start", None)
    if t in END_PHRASES:
        return ("end", None)
    m = _EXTEND_RX.match(t)
    if m:
        n = m.group("n")
        if n is None:
            return ("extend", None)
        minutes = int(n) if n.isdigit() else _NUMBER_WORDS.get(n)
        return ("extend", minutes)
    if hold_words_enabled():
        if t in HOLD_PHRASES:
            return ("hold", hold_default_seconds())
        m = _HOLD_RX.match(t)
        if m:
            n = m.group("n")
            minutes = int(n) if (n and n.isdigit()) else _NUMBER_WORDS.get(n or "", None)
            if minutes:
                return ("hold", max(HOLD_MIN_S, min(HOLD_MAX_S, minutes * 60)))
    return None


# --------------------------------------------------------------------------
#   The owner's OWN words that start Live (2026-12-13)
#
#   The owner asked to choose words of their own, beside the built-in ones
#   ("let's talk", "go live" ...): "Atlas, let's chat", "we need to talk".
#   They live in `[live] start_words` as ONE string, the phrases separated by
#   ";", so both apps' Limits card can show and edit them as one line (the
#   row `live_start_words` in jarvis_limits.py) and chat can add and remove
#   them. They only ever ADD sentences to the start grammar above: a phrase
#   still has to be the WHOLE sentence, and it still reaches phrase() only
#   after the owner check passed - so a phrase of their own starts Live
#   exactly when "let's talk" would, and never on a weaker check.
# --------------------------------------------------------------------------

#: How many phrases of their own, at most.
START_WORDS_MAX = 10
#: How many words a phrase must have once "hey Atlas" and the like are taken
#: off: one word ("chat") is too easy to say by accident to be a start command.
START_WORDS_MIN_WORDS = 2
#: ...and at most, so a phrase stays something said in one breath.
START_WORDS_MAX_WORDS = 8
#: Letters, digits, spaces and the punctuation a phrase is written with. No
#: quote, backslash or "#": the value is one quoted line in the owner's TOML.
_START_WORDS_CHARS = re.compile(r"^[A-Za-z0-9 ',.!?\-]*$")


class StartWordsError(ValueError):
    """A phrase list that cannot be used, said in plain words."""


def split_start_words(value) -> list:
    """The phrases in a stored or typed value, trimmed, empties dropped."""
    return [p.strip() for p in re.split(r"[;\n]+", str(value or "")) if p.strip()]


def _clashes(t: str) -> str:
    """Why `t` (normalised) cannot be a start phrase, or "" when it can."""
    if t in END_PHRASES:
        return "already ends Atlas Live"
    if _EXTEND_RX.match(t) or (t in HOLD_PHRASES) or _HOLD_RX.match(t):
        return "already asks Atlas Live for more time"
    return ""


def check_start_words(value) -> str:
    """The owner's start phrases as they will be stored - "; " between them -
    or a StartWordsError saying, in plain words, which phrase cannot be used.

    Kept as the owner wrote them (only trimmed), so Settings shows their own
    words; matching goes through normalise(), so case, commas and a leading
    "hey Atlas" never matter. A phrase that is already one of the built-in
    start phrases is dropped quietly: it already starts Live."""
    kept, seen = [], set()
    for p in split_start_words(value):
        if not _START_WORDS_CHARS.match(p):
            raise StartWordsError(
                f"\"{p}\" has a character I can't use. Use letters, numbers, "
                "spaces and simple punctuation only.")
        t = normalise(p)
        n = len(t.split())
        if n < START_WORDS_MIN_WORDS:
            raise StartWordsError(
                f"\"{p}\" is too short. Use at least {START_WORDS_MIN_WORDS} words "
                "after \"Hey Atlas\", so it isn't said by accident.")
        if n > START_WORDS_MAX_WORDS:
            raise StartWordsError(
                f"\"{p}\" is too long. Use at most {START_WORDS_MAX_WORDS} words.")
        why = _clashes(t)
        if why:
            raise StartWordsError(f"\"{p}\" can't start Live: it {why}.")
        if t in START_PHRASES or t in seen:
            continue
        seen.add(t)
        kept.append(p)
    if len(kept) > START_WORDS_MAX:
        raise StartWordsError(f"That's more than {START_WORDS_MAX} phrases. "
                              "Remove one first.")
    return "; ".join(kept)


def own_start_phrases() -> frozenset:
    """The owner's own start phrases, normalised, from `[live] start_words`.

    A value that fails check_start_words (a hand-edited file) counts as none,
    so a bad line can never make an everyday word start Live."""
    try:
        return frozenset(normalise(p) for p in
                         split_start_words(check_start_words(_live_cfg("start_words", ""))))
    except Exception:
        return frozenset()


def wake_alone_starts() -> bool:
    """Does a plain "Hey Atlas", with nothing after it, start Atlas Live?

    `[live] wake_alone_starts` (the owner's choice of 2026-12-13: "Plain 'Hey
    Atlas' opens Live", with a way back in Settings and by chat - the row
    `live_wake_alone_starts` in jarvis_limits.py). ON by default; "off" brings
    back the older behaviour, where a plain "Hey Atlas" only listens for one
    sentence. It changes WHICH words start Live, never how sure Atlas must be
    that it was the owner: jarvis_speech.hear() still starts Live only from a
    clip that passed the owner check AND was long enough to be a full command
    check, exactly like "Hey Atlas, let's talk"."""
    v = _live_cfg("wake_alone_starts", True)
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() not in ("off", "false", "no", "0")


# --------------------------------------------------------------------------
#   The session
# --------------------------------------------------------------------------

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


def _default_cards_waiting() -> list:
    """The approval cards waiting (jarvis_gate.pending(), the owner's file).
    RAISES when it cannot be read: Live then pauses ("Paused: can't check for
    cards") - fail closed."""
    import jarvis_gate
    return list(jarvis_gate.pending() or [])


def _default_voice_ready(device: str) -> Optional[str]:
    """None when Live may start on `device`, else why not (NEEDS_VOICE).
    Owner mode, the voice check switched on, a voice print for that
    microphone (or the general one it falls back to), and the voice-ID model
    installed - not the spectral fallback, which refuses everyone."""
    try:
        import jarvis_voice as V
        cfg = getattr(V, "_cfg")
        if not bool(cfg("enabled", True)):
            return NEEDS_VOICE
        if str(cfg("mode", "owner") or "owner").strip().lower() != "owner":
            return NEEDS_VOICE
        if V.find_profile(device)[0] is None:
            return NEEDS_VOICE
        if not V.speaker_model_path().is_file():
            return NEEDS_VOICE
        return None
    except Exception:
        return NEEDS_VOICE


def _default_power_mode() -> str:
    """"active", "quiet" or "standby" (jarvis_power.py); "" unknown."""
    try:
        import jarvis_power
        return str(jarvis_power.current() or "")
    except Exception:
        return ""


def _default_warm_ready() -> bool:
    """Has the warm `_default_warm` started reported for the SPEECH engines?

    True once `jarvis_speech.prewarm` has answered - whether it loaded them or
    failed, because a failure is also an answer and waiting longer would be the
    same lie in slower words. The model's own warm is NOT waited for: it is the
    first turn's job, and the apps must be told they can start listening before
    a 10-second model load finishes. Never raises; a missing engine report is
    "not ready yet" (the START_MAX_S ceiling in Live.tick ends the wait)."""
    try:
        eng = globals().get("ENGINE")
        warm = getattr(eng, "_warm", None) if eng is not None else None
        return isinstance(warm, dict) and isinstance(warm.get("speech"), dict)
    except Exception:
        return False


def _default_warm() -> None:
    """Pre-warm everything Live's first turn needs, concurrently.

    The measured warm chain makes STT + Kokoro + the model the three cold
    loads; at Start Live this loads all three at once (STT/TTS/VAD through
    jarvis_speech.prewarm, then the model through warm_everyday). With
    `own_model` off that is the chat's own model on its own server
    (warm_everyday chooses the model, and does nothing for a preset on the
    three-card server, which applying the preset already loaded). With it on,
    `[live] model` on lane_url(). Never on Standby (the caller decides) and
    never raises into the session.
    """
    own = own_model_on()
    choice = live_model_choice()
    url = lane_url() if own else chat_lane_url()
    model = choice["model"] if own else None
    globals().get("ENGINE")._warm = {"model": choice["model"],
        "fallback": bool(choice["fallback"]), "line": choice["line"],
        "available": bool(choice["available"]), "lane_url": url or "",
        "warm": False}
    def run():
        out = {}
        try:
            import jarvis_speech
            out["speech"] = jarvis_speech.prewarm()
        except Exception as exc:
            out["speech"] = {"ok": False, "why": {type(exc).__name__: 1}}
        try:
            import jarvis_agent
            out["model"] = bool(jarvis_agent.warm_everyday(
                ollama_url=url, model=model))
        except Exception as exc:
            out["model"] = False
            out["model_why"] = type(exc).__name__
        try:
            eng = globals().get("ENGINE")
            if eng is not None:
                eng._warm = {**eng._warm, "warm": bool(out.get("model")),
                             "speech": out.get("speech") or {}}
        except Exception:
            pass
    threading.Thread(target=run, name="jarvis-live-warm", daemon=True).start()


def _chat_model() -> Optional[str]:
    """The model chat uses now (jarvis_power_switch.chat_model), or None -
    warm_everyday then asks the same question itself."""
    try:
        import jarvis_power_switch
        return jarvis_power_switch.chat_model()
    except Exception:
        return None


def _default_windows_locked() -> Optional[bool]:
    """Is the Windows lock screen in front? None when this cannot tell. Only
    a positive "locked" ends a session here; the desktop app reports the lock
    itself, and pauses Live when IT cannot tell (live.rs)."""
    if os.name != "nt":
        return None
    try:
        import jarvis_front
        read = getattr(jarvis_front, "_windows_front", None)
        front = read() if read else None
    except Exception:
        return None
    if not front:
        return None
    import ntpath
    return ntpath.basename(str(front.get("exe") or "")).lower() == "lockapp.exe"


def _default_end_on() -> str:
    """END_ON_APP_LOCK or END_ON_WINDOWS_LOCK, from jarvis_voice's `live_end`
    setting. The stricter one when it cannot be read (an older
    jarvis_voice.py, a damaged file)."""
    try:
        import jarvis_voice as V
        return _END_ON.get(str(V.settings().get("live_end") or ""), END_ON_APP_LOCK)
    except Exception:
        return END_ON_APP_LOCK


def _norm_device(device) -> str:
    d = str(device or "").strip().lower()
    return d if d in DEVICES else ""


def _created(row) -> Optional[float]:
    v = row.get("created") if isinstance(row, dict) else None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


# --------------------------------------------------------------------------
#   THE ONE VOICE-CHECK RULE (the owner, 2026-11-03) and its one setting
# --------------------------------------------------------------------------
#
# The owner's words: "my voice should only need to be confirmed if i say hi
# jarvis when the phone is locked ... when i start jarvis live on my unlocked
# phone i dont want it to need to confirm my voice. make this a setting i can
# change".
#
# So ONE decision, written once - `voice_check_needed()` below - for the
# PHONE's three voice triggers:
#
#   (a) pressing the mic for one verbal input           - NEVER checks;
#   (b) saying "hi Atlas" while the phone is LOCKED    - checks (the only
#       check left);
#   (c) starting Atlas Live from an UNLOCKED phone     - no check.
#
# (d) ... and it is ONE setting the owner can change - `VOICE_CHECK_SETTING`
# below, ON by default (= exactly the rule above). OFF means the OLD, FULL
# CHECKS, not "no checks": the phone's "I am unlocked" is then IGNORED and
# every trigger left runs the check it ran before this rule existed. (a) is
# the one thing the setting does not touch - the mic press never checks,
# because the press is the act and not a claim about the lock. Turning it ON
# raises ONE approval card; turning it OFF is at once (the project's standing
# rule, jarvis_settings_registry.py).
#
# WHY OFF IS THE STRICT ANSWER, and not "no checks". The thing the owner
# changes is the EXEMPTION, not the check: ON is the new rule - a Live session
# started from an unlocked phone is not asked to prove itself. OFF withdraws
# that exemption, and withdrawing an exemption must never quietly weaken a
# gate. So with the setting OFF `locked=0` is a claim, not a permission: it is
# ignored and the old, full checks come back. For the same reason an
# unreadable setting file reads as ON: the default is the owner's own rule,
# and only the owner may move the gate.
#
# FAIL CLOSED, ALWAYS. The phone's screen lock is the PHONE's own word:
# `locked` is True or False only when the phone really said so, and None
# means it did not (any phone older than 2026-11-03 sends no `locked`).
# Unknown is never read as "unlocked", so a phone that cannot say keeps every
# check it has today - the whole rule is backwards compatible by that one
# line.
#
# THE DESKTOP IS NOT PART OF THIS RULE. A PC has no "locked phone", so
# `device` is an input here: the desktop keeps the once-per-session rule
# (`Live.trust_decision`) exactly as it was. Said plainly rather than
# silently: this is the owner's ask about HIS PHONE, and the PC's own Live
# rule was not part of it.
VOICE_CHECK_FILE = "voice-check.json"
#: The key inside VOICE_CHECK_FILE. The file holds this ONE answer; a missing
#: file, a missing key or an unreadable file all read as ON (the owner's rule
#: is the default, and a broken file must not quietly turn a check off).
VOICE_CHECK_SETTING = "check_when_locked"
VOICE_CHECK_DEFAULT = True
#: The gate action turning it back ON goes through. NOT a new action and not a
#: new tier: this is the same `change_own_config` card every other settings
#: change raises, so its words, tier and stale-link rules are unchanged.
VOICE_CHECK_ACTION = "change_own_config"
#: The three triggers, as the phone names them.
TRIGGER_MIC_PRESS = "mic_press"
TRIGGER_WAKE = "wake_word"
TRIGGER_LIVE_START = "live_start"
VOICE_CHECK_TRIGGERS = (TRIGGER_MIC_PRESS, TRIGGER_WAKE, TRIGGER_LIVE_START)
#: The card that turning it ON raises (the looser direction asks, the stricter
#: one is at once), and the two lines the phone's switch shows. Fixed words:
#: they say exactly what changes and nothing more. THE WAKE WORD'S HALF IS NOT
#: APPLIED YET (DEF-033): the wake route cannot carry the phone's lock state
#: until the patch wave, so a wake clip is still checked on an unlocked phone -
#: more checking than the rule asks, never less - and these words say so
#: instead of claiming it.
VOICE_CHECK_CARD = ("Only check your voice when you say \"Hey Atlas\" on a locked phone? "
                    "Starting Atlas Live on an unlocked phone does not ask, and the mic "
                    "button never does. Saying \"Hey Atlas\" on an unlocked phone is still "
                    "checked for now - a later PC update stops that.")
VOICE_CHECK_CARD_WHY = ("only check your voice when you say \"Hey Atlas\" on your locked phone")
VOICE_CHECK_ON_WORDS = ("Your voice is checked when you say \"Hey Atlas\" on a locked phone and "
                        "when Atlas Live starts on a locked phone. Starting Live on an unlocked "
                        "phone does not check it. \"Hey Atlas\" on an unlocked phone is still "
                        "checked for now.")
VOICE_CHECK_OFF_WORDS = ("Your voice is checked every time you say \"Hey Atlas\" and every time "
                         "Atlas Live starts, locked or not. The mic button never checks.")


def _locked_flag(value) -> Optional[bool]:
    """The phone's own word about its screen lock: True, False, or None.

    None means the phone did not say - an app older than 2026-11-03 sends no
    `locked` at all - and every reader below treats None as "not known", never
    as "unlocked" (fail closed).
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    return None


def voice_check_setting() -> bool:
    """Is the phone's voice-print check on? ON unless the owner turned it off.

    ONE READER OF ONE FILE. The answer is kept beside the other Live state
    (`<config>/live/voice-check.json`), because this setting belongs to THIS
    module - it is the rule in `voice_check_needed()` that it switches - and
    it is read and written ONLY through the existing `/api/voice/live` route's
    `voice_check` command, so no route was added for it. A file that cannot be
    read reads as ON: the owner's rule is the default, and a broken file must
    never quietly remove a check.
    """
    try:
        doc = json.loads(_voice_check_path().read_text(encoding="utf-8"))
    except Exception:
        return VOICE_CHECK_DEFAULT
    if not isinstance(doc, dict):
        return VOICE_CHECK_DEFAULT
    value = doc.get(VOICE_CHECK_SETTING)
    return VOICE_CHECK_DEFAULT if not isinstance(value, bool) else value


def _voice_check_path() -> Path:
    return _config_dir() / "live" / VOICE_CHECK_FILE


def _save_voice_check(on: bool) -> dict:
    """Write the owner's answer. The ONLY writer, called from the card's
    approval and from an OFF that is at once."""
    path = _voice_check_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        current: dict = {}
        try:
            read = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(read, dict):
                current = read
        except Exception:
            current = {}
        current[VOICE_CHECK_SETTING] = bool(on)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(current, indent=1, sort_keys=True) + "\n",
                       encoding="utf-8")
        tmp.replace(path)
    except Exception as exc:
        return {"ok": False,
                "error": f"could not save the voice check setting ({type(exc).__name__})"}
    _audit("voice.live", {"did": "voice_check", "on": bool(on)})
    return {"ok": True}


def voice_check_needed(trigger, *, device="phone", locked=None,
                       setting_on: Optional[bool] = None) -> bool:
    """Should this phone trigger check the owner's voice print? THE ONE RULE.

    Answered in this order, and the order is the rule:

      1. a device that is not the phone -> True (the desktop keeps its own
         once-per-session rule, `Live.trust_decision`);
      2. (a) the mic press -> False, whatever the setting says: the press on
         the paired phone is the act;
      3. the setting is read here when the caller did not pass it;
      4. the setting OFF -> True for every trigger still left, which is the
         OLD, FULL CHECKS. `locked` is IGNORED then: "my phone is unlocked" is
         a claim by the phone, never an exemption the owner granted;
      5. setting ON and a Live start -> `locked is not False`: an unlocked
         phone skips (the unlock is the act), while `locked=True` and
         `locked=None` both check - fail closed, because an app older than
         2026-11-03 sends no `locked` at all;
      6. setting ON and "hi Atlas" -> `locked is not False`: the same line,
         so a LOCKED phone checks (the only check left) and a phone that did
         not say keeps the check it has today;
      7. any other trigger -> True.

    So `locked=None` never means "unlocked", and OFF never means "no checks".
    This function only DECIDES: the place that skips a check says so in the
    audit trail itself (`Live.start`).
    """
    trig = str(trigger or "").strip().lower()
    if _norm_device(device) != "phone":
        return True                                    # the desktop keeps its own rule
    if trig == TRIGGER_MIC_PRESS:
        return False                                   # (a) the press is the act
    if setting_on is None:
        setting_on = voice_check_setting()
    if not setting_on:
        return True                    # (d) OFF = the old, full checks: locked is ignored
    if trig == TRIGGER_LIVE_START:
        return locked is not False                     # (c) only an unlocked phone skips
    if trig == TRIGGER_WAKE:
        return locked is not False                     # (b) only a locked phone checks
    return True                                        # an unknown trigger: fail closed


#: One ON card at a time, the same shape the other settings cards use
#: (jarvis_chat_log.py, jarvis_screen_picture.py) rather than a second
#: invention: the id of the waiting card, the ones withdrawn by an OFF, and
#: the lock held from an approved card's "was it withdrawn?" check to the save.
_VOICE_CHECK_LOCK = threading.Lock()
_VOICE_CHECK_PENDING: dict = {}
_VOICE_CHECK_WITHDRAWN: set = set()
_VOICE_CHECK_SWITCH = threading.Lock()


def _voice_check_gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _voice_check_tier(action: str) -> str:
    try:
        mod = sys.modules.get("jarvis_framework") or fw
        return str(mod.action_tier(action))
    except Exception as exc:
        return f"unreadable ({type(exc).__name__})"


def _voice_check_spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-live-voice-check-card", daemon=True).start()


def _voice_check_finish(pid: str, outcome: str) -> None:
    with _VOICE_CHECK_LOCK:
        if _VOICE_CHECK_PENDING.get("id") == pid:
            _VOICE_CHECK_PENDING.clear()
        _VOICE_CHECK_WITHDRAWN.discard(pid)
    _audit("voice.live", {"did": "voice_check_card", "outcome": outcome})


def _voice_check_card_ask(pid: str, gate: Callable, tier_of: Callable) -> None:
    """The ON card's own thread: raise it, wait for the owner, save if yes.

    Named "ask" and not "decide" on purpose: this module never approves
    anything itself - the card does, and `backend/test_live.py` holds that
    claim to the source.
    """
    detail = {"text": VOICE_CHECK_CARD, "what": VOICE_CHECK_CARD_WHY,
              "leaves_this_pc": False}
    try:
        verdict = gate(VOICE_CHECK_ACTION, detail, VOICE_CHECK_CARD)
    except Exception as exc:
        return _voice_check_finish(pid, f"refused:{type(exc).__name__}")
    vtier = getattr(verdict, "tier", "unknown")
    allowed = getattr(verdict, "allowed", False) is True
    outcome = getattr(verdict, "outcome", None)
    if outcome is None:
        outcome = "approved" if (allowed and vtier == "ask") else "refused"
    if vtier != "ask" or tier_of(VOICE_CHECK_ACTION) != "ask":
        return _voice_check_finish(pid, "refused:tier")
    if not (allowed and outcome == "approved"):
        return _voice_check_finish(pid, str(outcome))
    with _VOICE_CHECK_SWITCH:
        with _VOICE_CHECK_LOCK:
            withdrawn = pid in _VOICE_CHECK_WITHDRAWN
        if withdrawn:
            return _voice_check_finish(pid, "withdrawn")
        saved = _save_voice_check(True)
        if saved.get("ok") is False:
            return _voice_check_finish(pid, "failed")
        _voice_check_finish(pid, "enabled")


def request_voice_check(body=None, *, gate: Optional[Callable] = None,
                        tier_of: Optional[Callable[[str], str]] = None,
                        spawn: Optional[Callable] = None) -> tuple:
    """POST /api/voice/live {"do": "voice_check", "enabled": bool|absent}.

    Returns (http code, body). WITH NO `enabled` it is a READ - the one way an
    app learns the answer, because this setting deliberately adds no route and
    no `status` field (a status field would rewrite both apps' shared
    live-cases fixture for one boolean). OFF is at once and also withdraws a
    waiting ON card, so approving it afterwards changes nothing (the rule
    every other settings switch here keeps). ON is 202 while ONE card waits -
    never "it is on" - and nothing changes unless the owner approves it.
    """
    if body is None:
        body = {}
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "send a JSON object"}
    gate = gate or _voice_check_gate
    tier_of = tier_of or _voice_check_tier
    spawn = spawn or _voice_check_spawn
    enabled = body.get("enabled", None)
    if enabled is None:
        out = voice_check_status()
        out.update(ok=True, message=out["words"])
        return 200, out
    if not isinstance(enabled, bool):
        return 400, {"ok": False,
                     "error": 'need {"enabled": true|false}, or no "enabled" to read it'}
    if not enabled:
        with _VOICE_CHECK_SWITCH:
            with _VOICE_CHECK_LOCK:
                if _VOICE_CHECK_PENDING:
                    _VOICE_CHECK_WITHDRAWN.add(_VOICE_CHECK_PENDING["id"])
                    _VOICE_CHECK_PENDING.clear()
            saved = _save_voice_check(False)
        if saved.get("ok") is False:
            return 500, saved
        return 200, {"ok": True, "on": False, "waiting": False,
                     "message": VOICE_CHECK_OFF_WORDS}
    if voice_check_setting():
        return 200, {"ok": True, "on": True, "waiting": False,
                     "message": VOICE_CHECK_ON_WORDS}
    if tier_of(VOICE_CHECK_ACTION) != "ask":
        return 503, {"ok": False, "error": (
            "Turning the voice check back on needs a person to say yes, so "
            f"{VOICE_CHECK_ACTION} must be 'ask' in your settings file")}
    with _VOICE_CHECK_LOCK:
        if _VOICE_CHECK_PENDING:
            return 202, {"ok": True, "on": False, "waiting": True,
                         "message": ("A card to check your voice on a locked phone is "
                                     "already waiting for your approval.")}
        pid = hashlib.sha1(f"{time.time()}-{id(enabled)}".encode()).hexdigest()[:16]
        _VOICE_CHECK_PENDING.update(id=pid, since=time.time())
    try:
        spawn(lambda: _voice_check_card_ask(pid, gate, tier_of))
    except Exception:
        with _VOICE_CHECK_LOCK:
            _VOICE_CHECK_PENDING.clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "on": False, "waiting": True,
                 "message": "Waiting for your approval. The voice check turns on only if you "
                            "approve the card, on your PC or phone."}


def voice_check_status() -> dict:
    """What both apps read for this setting: its value, its words, and whether
    a card to turn it on is waiting. Numbers and fixed words only."""
    on = voice_check_setting()
    with _VOICE_CHECK_LOCK:
        waiting = bool(_VOICE_CHECK_PENDING)
    return {"on": on, "waiting": waiting,
            "words": VOICE_CHECK_ON_WORDS if on else VOICE_CHECK_OFF_WORDS,
            "default": VOICE_CHECK_DEFAULT}


# --------------------------------------------------------------------------
#   Where "open Spotify" opens when the owner is in Live on the phone
# --------------------------------------------------------------------------
#
# THE OWNER'S PICK (2026-12-13, Atlas Live tool review, question 5, answer
# "5a but preferences for number 5 built with the ability to be changeable"):
# when he says "open Spotify" in Live on his phone, the app opens ON THE PHONE,
# where he is talking - and that is a setting he can change back to the PC.
# Before this, the sentence was answered "I have asked this PC to open
# Spotify", so a Live turn on the phone opened a program on a PC across the
# room. Opening on the phone goes through the existing `control_phone` tool,
# whose ask-tier card is unchanged (device control always needs a tap: the
# owner's pick 3A of the same day). Nothing here opens anything.
OPEN_APPS_FILE = "open-apps.json"
OPEN_APPS_SETTING = "live_phone_open_apps_on"
OPEN_APPS_PHONE = "phone"
OPEN_APPS_PC = "pc"
OPEN_APPS_CHOICES = (OPEN_APPS_PHONE, OPEN_APPS_PC)
#: The owner's pick is the default; a missing or broken file reads as it.
OPEN_APPS_DEFAULT = OPEN_APPS_PHONE
OPEN_APPS_WORDS = {
    OPEN_APPS_PHONE: ("In Live on your phone, \"open\" an app opens it on the phone, "
                      "after you tap the card."),
    OPEN_APPS_PC: "In Live on your phone, \"open\" an app opens it on the PC.",
}


def _open_apps_path() -> Path:
    return _config_dir() / "live" / OPEN_APPS_FILE


def open_apps_on() -> str:
    """"phone" or "pc": where an app opens from a Live turn on the phone.
    ONE READER OF ONE FILE (`<config>/live/open-apps.json`); anything it
    cannot read reads as the owner's default, the phone."""
    try:
        doc = json.loads(_open_apps_path().read_text(encoding="utf-8"))
    except Exception:
        return OPEN_APPS_DEFAULT
    value = doc.get(OPEN_APPS_SETTING) if isinstance(doc, dict) else None
    return value if value in OPEN_APPS_CHOICES else OPEN_APPS_DEFAULT


def set_open_apps_on(value) -> dict:
    """The ONLY writer. Either direction applies at once and asks no card:
    neither choice opens anything by itself, and opening on the phone still
    raises the `control_phone` card every time."""
    value = str(value or "").strip().lower()
    if value not in OPEN_APPS_CHOICES:
        return {"ok": False, "error": "say phone or PC"}
    before = open_apps_on()
    if value == before and _open_apps_path().exists():
        return {"ok": True, "changed": False, "on": value,
                "message": OPEN_APPS_WORDS[value]}
    path = _open_apps_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps({OPEN_APPS_SETTING: value}, indent=1,
                                  sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(path)
    except Exception as exc:
        return {"ok": False,
                "error": f"could not save where apps open ({type(exc).__name__})"}
    _audit("voice.live", {"did": "open_apps_on", "on": value})
    return {"ok": True, "changed": value != before, "on": value,
            "message": OPEN_APPS_WORDS[value]}


def opens_on_phone(*, live: bool, phone: bool) -> bool:
    """Does "open <app>" on this turn belong on the phone? Only a Live turn
    from the phone, and only while the setting says the phone. A typed turn,
    a desktop turn and the "pc" choice keep the old behaviour exactly."""
    if not (live and phone):
        return False
    return open_apps_on() == OPEN_APPS_PHONE


def _forget_cloud_yes() -> None:
    """"One tap per Live session" lasts one session: a session starting or
    ending forgets the yes (jarvis_live_cloud). Never raises."""
    try:
        import jarvis_live_cloud                                # noqa: PLC0415
        jarvis_live_cloud.end_all_sessions()
    except Exception:                                           # noqa: BLE001
        pass


class Live:
    """One Atlas Live session at a time. Every reader is injected, so the
    tests drive the clock, the card queue, the power mode and the lock."""

    def __init__(self, *, clock: Callable[[], float] = time.time,
                 publish: Optional[Callable] = None,
                 cards_waiting: Optional[Callable[[], object]] = None,
                 windows_locked: Optional[Callable[[], Optional[bool]]] = None,
                 voice_ready: Optional[Callable[[str], Optional[str]]] = None,
                 untrained_ok: Optional[Callable[[str], bool]] = None,
                 wall: Optional[Callable[[], float]] = None,
                 power_mode: Optional[Callable[[], str]] = None,
                 warm: Optional[Callable[[], None]] = None,
                 warm_ready: Optional[Callable[[], bool]] = None,
                 end_on: Optional[Callable[[], str]] = None,
                 run_loop: bool = True):
        self.clock = clock
        self.publish = publish or _default_publish
        self.cards_waiting = cards_waiting or _default_cards_waiting
        self.windows_locked = windows_locked or _default_windows_locked
        self.voice_ready = voice_ready or _default_voice_ready
        self.untrained_ok = untrained_ok or _default_untrained
        self.wall = wall or time.time
        #: This session runs with no voice print (see the header), and the
        #: reminder it is showing, if one is due.
        self.untrained = False
        self.unlocked_at = 0.0
        self.unsure_since: Optional[float] = None
        self.untrained_ended_at: Optional[float] = None
        self.reminder: Optional[str] = None
        self.power_mode = power_mode or _default_power_mode
        self.warm = warm or _default_warm
        self.warm_ready = warm_ready or _default_warm_ready
        self.end_on = end_on or _default_end_on
        self.run_loop = run_loop
        # Whether the session's own loop ticks (so a gap in its ticks means
        # the PC slept). The tests set it without starting the thread.
        self.loop_ticks = run_loop
        self._lock = threading.RLock()
        self.state = OFF
        self.device = ""
        self.pause: Optional[str] = None
        self.hint: Optional[str] = None
        self.started_at = 0.0
        self.ends_at = 0.0
        self.active_at = 0.0          # the quiet clock: last owner clip, Atlas speaking, start
        self.warned = False
        #: The quiet clock waits until these pass: the owner's "hold on" and the
        #: think-hold after a question (both off by default; see HOLD_PHRASES).
        self.hold_until = 0.0
        self.think_until = 0.0
        #: Live questions being answered now, and until when that holds the
        #: quiet clock (WORKING_MAX_S).
        self.working = 0
        self.working_until = 0.0
        self.ended_why: Optional[str] = None
        self.ended_device = ""
        self.ended_at = 0.0
        self.last_tick = 0.0
        # The session's own loop's last tick - only the loop sets it, so a
        # status read after the PC slept cannot hide the gap (B8 of the
        # review, 2026-09-28).
        self.last_loop_tick = 0.0
        self.crisis_at = 0.0
        # The chat this session's words are kept in (the app's own
        # conversation id, sent with Start). "Move it here" on the other
        # device takes it over, so the session stays ONE chat in History
        # (the chat audit, 2026-09-28). An opaque id - never a word.
        self.conversation_id = ""
        self.session = 0             # numbered, so an app can tell a new session
        self.turns = 0                # clips that became words - a number only
        self.refused_row = 0
        self.near_row = 0
        self.refused_since = 0.0
        self.short_said_at = -1e18
        self.muted = False
        self.muted_why = ""
        self.started_by = ""
        #: A session that just started, while the PC is still warming the
        #: speech engines behind an open microphone: the apps show
        #: START_WORDS and do NOT say "I'm listening." yet. Cleared by tick()
        #: when the warm reports (or after START_MAX_S, so it cannot stick).
        self.starting = False
        self.starting_since = 0.0
        #: The phone's OWN word about its screen lock when this session
        #: started: True/False, or None when it did not say (an older app).
        #: `voice_check_needed()` is the only reader that decides anything
        #: with it, and None keeps every check (fail closed).
        self.phone_locked: Optional[bool] = None
        self.crisis = False
        self.awake_seen = False       # the power mode was not standby at some tick
        self._gen = 0
        # Session verification (the owner's request of 2026-11-01): the time
        # ONE successful strict check this session happened, what it proved
        # (its strictness, so an answer's read-aloud flags keep what the real
        # check earned), and which enrolled print it verified. Numbers and
        # fixed words only - never audio or text.
        self.trust_verified_at = 0.0
        self.trust_short_since = 0
        self.trust_active = False
        self.trust_first_done = False
        self.trust_expired = ""
        self.trust_checks = 0
        self.trust_short_clips = 0
        self.trust_aborts = 0
        self.trust_strictness = ""
        self.trust_print = ""
        self.trust_print_id = ""
        self._warm = {}

    # -- plumbing" -----------------------------------------------------------------
    def _emit(self) -> None:
        try:
            self.publish(EVENT_KIND, self.status())
        except Exception:
            pass

    def _on(self) -> bool:
        return self.state in (ON, PAUSED)

    def _end(self, why: str) -> None:
        # Called with the lock held.
        self.ended_device = self.device
        self.ended_at = self.clock()
        if self.untrained:
            self.untrained_ended_at = self.ended_at
        self.state, self.pause, self.hint, self.ended_why = ENDED, None, None, why
        self.starting = False
        self.starting_since = 0.0
        self.ends_at, self.warned, self.crisis = 0.0, False, False
        self.muted, self.muted_why = False, ""
        self.refused_row, self.near_row, self.refused_since = 0, 0, 0.0
        self.untrained, self.reminder = False, None
        self._trust_end()
        self._gen += 1
        _forget_cloud_yes()

    def untrained_on(self, device=None) -> bool:
        """Is an untrained session on (on `device`, when one is named)?"""
        dev = _norm_device(device)
        with self._lock:
            return bool(self.untrained and self._on() and (not dev or dev == self.device))

    def untrained_just_ended(self) -> bool:
        """Did an untrained session end in the last UNTRAINED_LINGER_S?"""
        with self._lock:
            at = self.untrained_ended_at
            return at is not None and self.clock() - at < UNTRAINED_LINGER_S

    def _windows_not_clear(self) -> bool:
        """For an untrained session: True unless Windows says plainly that it
        is not locked. "Cannot tell" (the lock screen often gives no window at
        all) counts as locked."""
        try:
            return self.windows_locked() is not False
        except Exception:
            return True

    def note_unlocked(self, device, locked) -> None:
        """The phone saying, every few seconds of an untrained session, that it
        is still unlocked. Anything but a plain "not locked" ends the session."""
        with self._lock:
            if not (self.untrained and self._on() and _norm_device(device) == "phone"
                    and self.device == "phone"):
                return
            if _locked_flag(locked) is False:
                self.unlocked_at = self.clock()
                return
            self._end("screen_lock")
        self._emit()

    def end_untrained(self, why: str) -> None:
        with self._lock:
            if not (self.untrained and self._on()):
                return
            self._end(why)
        self._emit()

    def _untrained_over(self) -> str:
        """Why an untrained session must end now, or "". Call with the lock."""
        if not (self.untrained and self._on()):
            return ""
        try:
            still = self.untrained_ok(self.device)
        except Exception:
            still = False
        if not still:
            return "untrained_off"
        if self.device == "desktop":
            try:
                reading = self.windows_locked()
            except Exception:
                reading = None
            if reading is True:
                return "locked"
            if reading is False:
                self.unsure_since = None
            elif self.unsure_since is None:
                self.unsure_since = self.clock()
            elif self.clock() - self.unsure_since >= LOCK_UNSURE_S:
                return "locked"
        if self.device == "phone" and self.clock() - self.unlocked_at > UNLOCK_END_S:
            return "screen_lock"
        return ""

    def dismiss_reminder(self) -> None:
        with self._lock:
            self.reminder = None
        self._emit()

    def _mode(self) -> str:
        try:
            return str(self.power_mode() or "")
        except Exception:
            return ""

    # -- start / stop / extend / resume / mute ----------------------------------------
    def start(self, device, minutes=None, by: str = "button",
              conversation_id=None, locked=None) -> dict:
        """No card: the owner's own act. Ends a session on the other device.
        Refused without a real voice check (voice_ready). On standby it starts
        and says "Waking up" - the first question wakes the model, as any
        question does; nothing here loads it then. `conversation_id`: the
        app's chat for this session (8-64 letters, digits, - or _; anything
        else is none), shown in status() while it is on, so "Move it here"
        carries on the same chat.

        `locked`: the PHONE's own word about its screen lock (True/False), or
        None when it did not say. It is the input to `voice_check_needed()`'s
        case (c) - a Live session started from an unlocked phone runs no
        voice-print check - and None keeps the checks (fail closed). A
        desktop says nothing here and keeps its own rule."""
        cid = conversation_id if isinstance(conversation_id, str) \
            and _CID.fullmatch(conversation_id) else ""
        dev = _norm_device(device)
        if not dev:
            return {"ok": False, "error": "say which device: phone or desktop"}
        by = by if by in STARTED_BY else "button"
        locked_flag = _locked_flag(locked)
        try:
            why = self.voice_ready(dev)
        except Exception:
            why = NEEDS_VOICE
        untrained = False
        if why:
            if why == NEEDS_VOICE and by in APP_STARTS and self.untrained_ok(dev):
                # A button, the tray or a hotkey - never "Hey Atlas".
                if dev == "phone" and locked_flag is not False:
                    return {"ok": False, "error": UNTRAINED_NEEDS_UNLOCK, "needs": "unlock"}
                if dev == "desktop" and self._windows_not_clear():
                    return {"ok": False, "error": UNTRAINED_NEEDS_WINDOWS, "needs": "unlock"}
                untrained = True
            else:
                if why == NEEDS_VOICE:
                    why = needs_voice_words(dev)
                return {"ok": False, "error": why, "needs": "voice"}
        try:
            m = int(minutes) if minutes is not None else DEFAULT_MINUTES
        except (TypeError, ValueError):
            return {"ok": False, "error": "say how many minutes, like 30"}
        m = max(MIN_MINUTES, min(MAX_MINUTES, m))
        standby = self._mode() == "standby"
        reminder = _due_reminder(self.wall()) if untrained else None
        if not untrained:
            forget_unverified()
        moved = False
        with self._lock:
            if self._on() and self.device != dev:
                moved = True
                self._end("other_device")
            now = self.clock()
            self.state, self.device = ON, dev
            self.pause = self.hint = self.ended_why = None
            self.ended_device, self.ended_at = "", 0.0
            self.started_at = now
            self.ends_at = now + m * 60
            self.active_at = self.last_tick = self.last_loop_tick = now
            self.warned = self.crisis = False
            self.crisis_at = 0.0
            self.hold_until = self.think_until = 0.0
            self.working, self.working_until = 0, 0.0
            self.muted, self.muted_why = False, ""
            self.started_by = by
            self.conversation_id = cid
            _forget_cloud_yes()
            self.refused_row, self.near_row, self.refused_since = 0, 0, 0.0
            self.turns = 0
            # A fresh session that will warm its engines in the background is
            # "starting" until they report (or START_MAX_S): the microphone is
            # open, but nothing may claim to be listening yet. Standby warms
            # nothing (see below), so it has nothing to wait for.
            self.starting = not standby
            self.starting_since = now
            self._trust_start()
            self.phone_locked = locked_flag
            self.untrained, self.reminder = untrained, reminder
            if not untrained:
                # A checked session: an earlier untrained one's grace time
                # must not restrict its questions.
                self.untrained_ended_at = None
            self.unlocked_at = now
            self.unsure_since = None
            self.awake_seen = not standby
            self.session += 1
            self._gen += 1
            gen = self._gen
        _audit("voice.live", {"did": "start", "device": dev, "minutes": m, "by": by,
                              "ended_other": moved, "standby": standby,
                              "locked": locked_flag})
        if not untrained and not voice_check_needed(TRIGGER_LIVE_START, device=dev, locked=locked_flag):
            # THIS session will run no voice-print check at all, because the
            # phone said it was unlocked and the setting is ON (case (c)).
            # Said ONCE, here, in plain words: a check that was skipped belongs
            # in the audit trail even though nothing was checked. Many clips
            # later it is still the same one line - the decision is made at
            # the start, and nothing about a clip (no words, no audio, no
            # length) is ever written down.
            _audit("voice.live", {"did": "voice_check_skipped",
                                  "why": "unlocked phone, setting on",
                                  "trigger": TRIGGER_LIVE_START})
        if not standby:
            # Warm the everyday model now, so the first answer does not wait
            # for it to load. Never on Standby: that is the owner's to end.
            try:
                self.warm()
            except Exception:
                pass
        self.tick()
        if self.run_loop:
            threading.Thread(target=self._loop, args=(gen,), name="jarvis-live",
                             daemon=True).start()
        self._emit()
        return {"ok": True, "status": self.status(),
                # "I'm listening." only when it can hear: a starting session
                # says nothing yet, and the ready line is said on the status
                # that clears `starting` (live-rules.js `liveTransition`).
                "say": SAY_WAKING if standby else ("" if self.starting else SAY_STARTED)}

    def _loop(self, gen: int) -> None:
        while True:
            time.sleep(TICK_S)
            with self._lock:
                if gen != self._gen or not self._on():
                    return
            try:
                self.tick(loop=True)
            except Exception:
                pass

    def stop(self, why: str = "owner", device=None) -> dict:
        """End it. Always allowed - never held on a stale link, never a card.
        `device`: only end a session on that device (a phone's App lock must
        not end the desktop's session)."""
        # An end nobody explained is "unknown", never "owner": blaming the
        # owner for an end he did not ask for was the 2026-10-17 lie.
        why = why if why in END_WORDS else "unknown"
        dev = _norm_device(device)
        with self._lock:
            was = self._on() and (not dev or dev == self.device)
            if was:
                self._end(why)
        if was:
            _audit("voice.live", {"did": "end", "why": why})
            self._emit()
        return {"ok": True, "stopped": was, "status": self.status()}

    def extend(self, minutes=None) -> dict:
        try:
            m = int(minutes) if minutes is not None else EXTEND_DEFAULT_MIN
        except (TypeError, ValueError):
            return {"ok": False, "error": "say how many more minutes, like 20"}
        if m < 1:
            return {"ok": False, "error": "say how many more minutes, like 20"}
        with self._lock:
            if not self._on():
                return {"ok": False, "error": "Atlas Live is not on."}
            now = self.clock()
            # Never more than MAX_MINUTES from now, whatever is asked - but
            # never sooner than a crisis turn's extra time either.
            self.ends_at = max(min(self.ends_at + m * 60, now + MAX_MINUTES * 60),
                               self.ends_at if self.crisis else 0.0)
            self.active_at = now
            if self.ends_at - now > WARN_BEFORE_S:
                self.warned = False
        _audit("voice.live", {"did": "extend", "minutes": m})
        self._emit()
        return {"ok": True, "minutes": m, "status": self.status()}

    def hold(self, seconds=None) -> dict:
        """The owner said "hold on": the quiet clock waits for `seconds`
        (HOLD_MIN_S..HOLD_MAX_S, default HOLD_DEFAULT_S), then runs as ever.
        Only a Live that is on; never the time limit."""
        try:
            n = int(seconds) if seconds is not None else hold_default_seconds()
        except (TypeError, ValueError):
            n = hold_default_seconds()
        n = max(HOLD_MIN_S, min(HOLD_MAX_S, n))
        with self._lock:
            if not self._on():
                return {"ok": False, "error": "Atlas Live is not on."}
            now = self.clock()
            self.hold_until = now + n
            self.active_at = now
        _audit("voice.live", {"did": "hold", "seconds": n})
        self._emit()
        return {"ok": True, "seconds": n}

    def resume(self) -> dict:
        """"Carry on" after a voice pause (other voices, or trouble with the
        owner's voice). A card pause ends by itself when the card is decided."""
        with self._lock:
            if self.state != PAUSED or self.pause not in VOICE_PAUSES:
                return {"ok": True, "resumed": False, "status": self.status()}
            self._carry_on()
        _audit("voice.live", {"did": "resume"})
        self.tick()
        self._emit()
        return {"ok": True, "resumed": True, "status": self.status()}

    def _carry_on(self) -> None:
        # Called with the lock held.
        self.state, self.pause, self.hint = ON, None, None
        self.refused_row, self.near_row, self.refused_since = 0, 0, 0.0
        self.active_at = self.clock()

    def mute(self, muted: bool, device=None, why: str = "owner") -> dict:
        """Mute: the app closes its microphone and sends nothing; the session
        and its time limit carry on, the quiet clock stands still. Unmute
        listens again, and the quiet clock starts from then. `why`: "owner"
        (the Mute button), "call" (the phone is on a call) or "mic_in_use"
        (another program has the PC's microphone). A call ending never
        unmutes what the OWNER muted. Neither is held on a stale link:
        muting only makes Atlas hear less, and unmuting changes nothing the
        owner did not already start."""
        dev = _norm_device(device)
        why = why if why in MUTE_WHYS else "owner"
        with self._lock:
            if not self._on() or (dev and dev != self.device):
                return {"ok": False, "error": "Atlas Live is not on."}
            before = (self.muted, self.muted_why)
            if muted:
                if not (self.muted and self.muted_why == "owner"):
                    self.muted, self.muted_why = True, why
            elif not (why != "owner" and self.muted_why == "owner"):
                self.muted, self.muted_why = False, ""
            self.active_at = self.clock()
            changed = before != (self.muted, self.muted_why)
        if changed:
            _audit("voice.live", {"did": "mute" if muted else "unmute", "why": why})
            self._emit()
        return {"ok": True, "status": self.status()}

    def note_active(self, device=None, conversation_id=None) -> dict:
        """The owner typed, or tapped a quick answer, in Live on `device` (B4
        of the review, 2026-09-28): that is the conversation going on too,
        so the quiet clock starts again - as a spoken sentence does. Nothing
        else changes, and nothing typed comes here (the words go to the chat
        route as usual). Not held on a stale link: it can only keep open a
        session the owner started, never start or widen anything.

        `conversation_id` (the chat audit, 2026-09-28): a session started by
        voice ("Hey Atlas, let's talk") has no chat of its own yet; the app
        it is on names its chat here, once, so "Move it here" can carry it
        on. A session that already has one keeps it."""
        dev = _norm_device(device)
        cid = conversation_id if isinstance(conversation_id, str) \
            and _CID.fullmatch(conversation_id) else ""
        with self._lock:
            if not self._on() or (dev and dev != self.device):
                return {"ok": False, "error": "Atlas Live is not on."}
            if self.pause not in CARD_PAUSES and not self.muted:
                self.active_at = max(self.active_at, self.clock())
            if cid and not self.conversation_id:
                self.conversation_id = cid
        return {"ok": True, "status": self.status()}

    # -- the check, once a second ----------------------------------------------------
    def _new_cards(self) -> int:
        """Approval cards raised since this session started (a card with no
        readable time counts as new); RAISES when the queue cannot be read."""
        rows = self.cards_waiting()
        if isinstance(rows, bool):
            rows = []
        if isinstance(rows, int):
            return rows
        n = 0
        for row in rows or []:
            t = _created(row)
            if t is None or t >= self.started_at - CARD_SLACK_S:
                n += 1
        return n

    def tick(self, *, loop: bool = False) -> None:
        changed = False
        with self._lock:
            if not self._on():
                return
            now = self.clock()
            mode = self._mode()
            if mode and mode != "standby":
                self.awake_seen = True
            # The PC slept: the session's own loop could not tick for a
            # while. Checked on EVERY tick (a status read or a clip after the
            # PC woke may come before the loop's next one), against the
            # loop's own last tick - which only the loop moves - so a read
            # cannot hide the gap. Only when the loop runs at all (the tests
            # drive the clock without it).
            if (loop or self.loop_ticks) and self.last_loop_tick \
                    and now - self.last_loop_tick > SLEEP_GAP_S:
                self._end("slept")
                changed = True
            elif now >= self.ends_at:
                self._end("time")
                changed = True
            elif mode == "standby" and self.awake_seen:
                # Standby began DURING Live (by hand or by the schedule).
                self._end("standby")
                changed = True
            elif self._untrained_over():
                self._end(self._untrained_over())
                changed = True
            else:
                self.last_tick = now
                if loop:
                    self.last_loop_tick = now
                    # Live goes first (`[live] go_first`): keep the learner
                    # waiting while the session is on. Only on the loop's own
                    # ticks, so a status read never does it.
                    if background_waits(self):
                        hold_learner()
                # The starting sign ends when the speech engines' warm reports,
                # or after START_MAX_S whatever happens - so "Starting..." is
                # never a state the session can be stuck in.
                if self.starting:
                    try:
                        ready = bool(self.warm_ready())
                    except Exception:
                        ready = False
                    if ready or now - self.starting_since >= START_MAX_S:
                        self.starting = False
                        changed = True
                locked = None
                if self.device == "desktop":
                    try:
                        locked = self.windows_locked()
                    except Exception:
                        locked = None
                if locked is True:
                    self._end("locked")
                    changed = True
                else:
                    try:
                        waiting = self._new_cards()
                    except Exception:
                        waiting = -1          # cannot tell: fail closed
                    held = "card" if waiting > 0 else "cards_unknown" if waiting < 0 else None
                    if held:
                        # A card waits (or the queue cannot be read): nothing
                        # is heard until it is decided or times out, and the
                        # quiet clock does not run.
                        self.active_at = now
                        if self.pause != held:
                            self.state, self.pause = PAUSED, held
                            changed = True
                    elif self.pause in CARD_PAUSES:
                        self.state, self.pause = ON, None
                        self.active_at = now
                        changed = True
                    if self.muted:
                        # A closed microphone cannot be forgotten open: the
                        # quiet clock waits for Unmute.
                        self.active_at = now
                    if (now < self.hold_until or now < self.think_until
                            or now < self.working_until):
                        self.active_at = now
                    if _tutor_hold():
                        # "Take your time" in a lesson (jarvis_tutor, 5 minutes at
                        # most): the quiet clock waits, so thinking is not "quiet".
                        self.active_at = now
                    if (self._on() and self.pause not in CARD_PAUSES
                            and not self.crisis
                            and now - self.active_at >= quiet_seconds()):
                        self._end("quiet")
                        changed = True
                    elif (self._on() and not self.warned and not self.crisis
                          and self.ends_at - now <= WARN_BEFORE_S):
                        # No "minutes left" warning after a crisis turn.
                        self.warned = True
                        changed = True
            ended = self.state == ENDED
            why = self.ended_why
        if changed:
            if ended:
                _audit("voice.live", {"did": "end", "why": why})
            self._emit()

    def note_crisis(self) -> None:
        """A crisis turn while Live is on (jarvis_agent.note_crisis_turn): no
        quiet-timeout end and no "minutes left" warning for the rest of this
        session, and the time limit moves to at least CRISIS_MORE_S after
        this turn (the owner's answer of 2026-09-28) - quietly: nothing is
        said or shown about it beyond the minutes left."""
        changed = False
        with self._lock:
            if self._on():
                now = self.clock()
                self.crisis, self.crisis_at = True, now
                self.warned = False
                if self.ends_at < now + CRISIS_MORE_S:
                    self.ends_at = now + CRISIS_MORE_S
                changed = True
        if changed:
            self._emit()

    # -- session verification (the owner's request of 2026-11-01) --------------
    def _trust_start(self) -> None:
        self.trust_verified_at = 0.0
        self.trust_short_since = 0
        self.trust_active = False
        self.trust_first_done = False
        self.trust_expired = ""
        self.trust_checks = 0
        self.trust_short_clips = 0
        self.trust_aborts = 0
        self.trust_strictness = ""
        self.trust_print = ""
        self.trust_print_id = ""

    def _trust_end(self) -> None:
        self.trust_active = False
        self.trust_first_done = False
        self.trust_expired = "ended"
        self.trust_strictness = ""
        self.trust_print = ""
        self.trust_print_id = ""

    def _trust_print_changed(self, device) -> bool:
        """Has the enrolled print this session was verified against changed?

        Called with the lock held, once per clip. A re-enrol rewrites the
        print's file, so its identity differs: this session's verification is
        dropped and the next full sentence is checked again - "a changed voice
        is never treated as verified". An identity that cannot be worked out at
        all ("" on either side) is never read as a change, so a machine where
        the print's file cannot be read is not pushed into asking the owner to
        verify again; the check itself is unchanged there.
        """
        if not self.trust_first_done:
            return False
        was = self.trust_print_id
        if not was:
            return False
        now_id = print_identity(device, self.trust_print)
        if not now_id or now_id == was:
            return False
        self.trust_active = False
        self.trust_first_done = False
        self.trust_expired = "print"
        self.trust_strictness = ""
        self.trust_print = ""
        self.trust_print_id = ""
        return True

    def session_voice_check(self, device) -> bool:
        """Does a Live clip from `device` in THIS session run the voice-print
        check?

        THE 2026-11-03 RULE, applied to a session: a PHONE session started
        from an UNLOCKED phone checks nothing - the unlock is the act (case
        (c) of `voice_check_needed()`) - while the setting is ON, which is its
        default. With the setting OFF the OLD, full checks are back and this
        session checks exactly as it did before 2026-11-03, because OFF
        withdraws the exemption rather than the check. A session whose `locked`
        the phone never sent (any app older than 2026-11-03, and every session
        started by VOICE - `jarvis_speech` starts those with no app body, so
        they say nothing) keeps the once-per-session rule below, exactly as
        before. A session on the DESKTOP keeps it too: a PC has no locked
        phone at all.
        """
        with self._lock:
            if not self._on() or _norm_device(device) != self.device:
                return True
            if _norm_device(device) != "phone":
                return True                    # the PC has no "locked phone": unchanged
            locked = self.phone_locked
        return voice_check_needed(TRIGGER_LIVE_START, device=device, locked=locked)

    def trust_decision(self, device, seconds) -> dict:
        """What to do with one Live clip, by its speech seconds.

        Returns {"action": ...}: "check" (run the full strict check and, on a
        pass, verify this session), "trusted" (no voice-print check on this
        clip: session trust, NO speaker model and nothing said about it),
        "refuse_first"/"refuse_stale" (say a full sentence), or "too_short"
        (the old under-1.5 s path). No audio/text is read here.

        THE 2026-11-03 RULE COMES FIRST (the owner's words, at the top of this
        file): when `session_voice_check()` says this session's trigger needed
        no check, NO clip in it runs one - every clip is "trusted" whatever its
        length. "trusted" here carries no strictness, so nothing that needs a
        real check is read aloud on it (`_really_checked` answers False): the
        session earned no privilege, it simply was not asked to prove itself.

        WHAT IS LEFT, AND WHY (the 2026-11-01 rule, unchanged for every
        session that still checks): one successful check covers the session,
        so nothing asks the owner to verify again for as long as it lasts. A
        session that is off, on another device, or paused-unknown fails closed
        with "refuse_stale"; a session whose verification was voided by a
        failed check or a re-enrolled print asks for a full sentence once,
        exactly like a new session.
        """
        with self._lock:
            if not self._on() or _norm_device(device) != self.device:
                return {"action": "refuse_stale", "words": SAY_RECHECK}
            if self.untrained:
                if self._untrained_over():
                    # The switch went off, a voice was trained, the PC locked:
                    # never carry an unchecked session on as a checked one.
                    return {"action": "refuse_stale", "words": SAY_UNTRAINED_OVER}
                # No print to check against: heard, but never as the owner's
                # own words (jarvis_speech).
                return {"action": "unverified", "strictness": "", "checked": False}
            if not self.session_voice_check(device):
                # The trigger needed no check: case (c), a phone session
                # started from an unlocked phone with the setting ON. Nothing
                # in this session asks for one, and no clip's length changes
                # that. (Case (b), the wake word, is not a Live session at
                # all, so it never reaches here; with the setting OFF this
                # session checks like every session did before 2026-11-03.)
                return {"action": "trusted", "strictness": "", "checked": False}
            self._trust_print_changed(device)
            try:
                spoken = float(seconds or 0.0)
            except (TypeError, ValueError):
                spoken = 0.0
            if not self.trust_first_done:
                if spoken < TRUST_FIRST_S:
                    return {"action": "refuse_first", "words": SAY_RECHECK}
                return {"action": "check"}
            if spoken >= TRUST_SPOT_S:
                # Still the silent spot check: it is what refuses a voice that
                # is not the owner's, and what lets a private answer be read
                # aloud. Nothing is said to the owner about it.
                return {"action": "check"}
            if spoken >= TRUST_STEADY_S:
                if self.trust_active:
                    # The strictness the session's own check earned travels
                    # with it: an answer that uses what Atlas remembers may be
                    # read aloud on this clip exactly as it could on the clip
                    # that passed (the owner's complaint of 2026-11-01: Live
                    # saying "it's on your screen" for an answer it could say).
                    return {"action": "trusted",
                            "strictness": self.trust_strictness}
                return {"action": "refuse_stale", "words": SAY_RECHECK}
            return {"action": "too_short"}

    def radio_guard(self, device, seconds, had_wake: bool = False) -> dict:
        """Does this latched clip still have to prove it is the owner?

        `{"needed": True, "min_cosine": ..., "seconds": ...}` when it does:
        the caller puts the clip to the CAM++ embedding and compares the
        cosine with the enrolled print, dropping it as background audio when
        it comes in under `min_cosine`. `{"needed": False}` in every other
        case, and that answer is not a pass - it only means the guard has no
        opinion and the ordinary decision stands.

        IT ONLY APPLIES TO A LATCHED SESSION (`trust_active`). Before the
        session's first verified sentence the real strict check runs and this
        guard has nothing to add; a session whose verification was voided asks
        for a full sentence again, exactly as before. The one thing the guard
        changes is the LATTER half of the latch: the 1.5-2.0 s band that runs
        on session trust with no speaker model at all, and every latched clip
        at or above RADIO_GUARD_S next to it.

        Reads no audio and writes nothing: this is the rule, and
        `jarvis_speech.hear` is what measures the cosine.
        """
        with self._lock:
            if not self._on() or _norm_device(device) != self.device:
                return {"needed": False}
            if not self.trust_active:
                return {"needed": False}
            try:
                spoken = float(seconds or 0.0)
            except (TypeError, ValueError):
                return {"needed": False}
            if spoken < RADIO_GUARD_S:
                # "yes", "do it", "stop": under the guard's own floor, and
                # deliberately allowed while latched.
                return {"needed": False}
            return {"needed": True, "seconds": spoken,
                    "min_cosine": (RADIO_MIN_COSINE if had_wake
                                   else RADIO_MIN_COSINE_NO_WAKE)}

    def note_verified(self, device, strictness: str = "", label: str = "") -> dict:
        """A >= 2.0 s clip passed the full strict check: this session is verified.

        `strictness` is the verdict's own ("very_strict", "balanced"), kept so
        the clips that follow on session trust carry what this real check
        proved; `label` is the print that passed ("phone", "desktop",
        "general"), so a re-enrol can be told apart from the print verified
        here. Neither is ever audio or text."""
        with self._lock:
            self.trust_verified_at = self.clock()
            self.trust_short_since = 0
            self.trust_active = True
            self.trust_first_done = True
            self.trust_expired = ""
            self.trust_checks += 1
            self.trust_strictness = str(strictness or "")[:40]
            self.trust_print = str(label or "")[:40]
            self.trust_print_id = print_identity(device, self.trust_print)
            state = self.trust_state()
        _audit("voice.live", {"did": "trust_refresh", "device": _norm_device(device),
                              "short_since": state["short_clips_since"],
                              "window_s": state["window_s"],
                              "strictness": state["strictness"]})
        return state

    def note_trusted_short(self, device) -> dict:
        """One 1.5 s+ clip transcribed on the session's verification."""
        with self._lock:
            if self.trust_active:
                self.trust_short_since += 1
                self.trust_short_clips += 1
            state = self.trust_state()
        _audit("voice.live", {"did": "trust_short", "device": _norm_device(device),
                              "short_since": state["short_clips_since"],
                              "active": state["active"]})
        return state

    def abort_trust(self, why: str = "check_failed") -> dict:
        """A failed/erroring strict check ends session trust immediately."""
        with self._lock:
            was = self.trust_active
            self.trust_active = False
            self.trust_first_done = False
            self.trust_expired = str(why or "check_failed")[:40]
            self.trust_strictness = ""
            self.trust_print = ""
            self.trust_print_id = ""
            self.trust_aborts += 1
            state = self.trust_state()
        _audit("voice.live", {"did": "trust_abort", "why": self.trust_expired,
                              "was": bool(was)})
        return state

    def trust_state(self) -> dict:
        """Honest numbers for status/audit: no words, no audio.

        `window_s` is the whole session now (the owner's request of
        2026-11-01), and `max_short_clips` is 0 - no cap. Both are kept in the
        payload so an app that reads them goes on working.
        """
        with self._lock:
            now = self.clock()
            last = self.trust_verified_at
            return {"active": bool(self.trust_active and self._on()),
                    "first_clip_done": bool(self.trust_first_done),
                    "last_verified_at": last or None,
                    "last_verified_ago_s": (max(0, int(round(now - last)))
                                            if last else None),
                    "short_clips_since": int(self.trust_short_since),
                    "short_clips_total": int(self.trust_short_clips),
                    "checks": int(self.trust_checks),
                    "aborts": int(self.trust_aborts),
                    "strictness": self.trust_strictness or None,
                    "print": self.trust_print or None,
                    "window_s": int(live_limits()["trust_window_s"]),
                    "max_short_clips": int(live_limits()["trust_max_short_clips"]),
                    "expired": self.trust_expired or None,
                    "first_clip_s": TRUST_FIRST_S,
                    "steady_clip_s": TRUST_STEADY_S,
                    "spot_clip_s": TRUST_SPOT_S}

    def trust_source(self, device) -> str:
        """What a Live clip from `device` asks jarvis_voice.hands_free_trusted
        about: TRUST_VOICE_STARTED when the session was started by voice,
        TRUST_LIVE otherwise."""
        with self._lock:
            by = self.started_by if self._on() else ""
        return TRUST_VOICE_STARTED if by == "voice" else TRUST_LIVE

    # -- what jarvis_speech tells it --------------------------------------------------
    def accepts(self, device) -> dict:
        """May a `live` clip from `device` be looked at? Checked BEFORE
        anything else in jarvis_speech.hear().

        {"ok": True} - look at it as usual.
        {"ok": False, "state", "code", "words", "check": bool} - refused;
        with `check` (a voice pause) it may still be put to the voice check
        - never to speech-to-text - so the owner's voice can carry on."""
        self.tick()
        dev = _norm_device(device)
        with self._lock:
            if not self._on() or not dev or dev != self.device:
                if self._on() and dev and dev != self.device:
                    return {"ok": False, "state": OFF, "code": "",
                            "words": NOT_ON_OTHER.format(device=device_words(self.device)),
                            "check": False}
                return {"ok": False, "state": OFF, "code": "", "words": NOT_ON, "check": False}
            if self.untrained and self.device == "desktop" and self._windows_not_clear():
                return {"ok": False, "state": PAUSED, "code": "muted",
                        "words": UNTRAINED_NEEDS_WINDOWS, "check": False}
            if (self.untrained and self.device == "phone"
                    and self.clock() - self.unlocked_at > UNLOCK_STALE_S):
                return {"ok": False, "state": PAUSED, "code": "muted",
                        "words": UNTRAINED_NEEDS_UNLOCK, "check": False}
            if self.muted:
                return {"ok": False, "state": PAUSED, "code": "muted",
                        "words": MUTE_WORDS.get(self.muted_why, MUTE_WORDS["owner"]),
                        "check": False}
            if self.state == PAUSED:
                return {"ok": False, "state": PAUSED, "code": self.pause or "",
                        "words": PAUSE_WORDS.get(self.pause or "", ""),
                        "check": self.pause in VOICE_PAUSES}
            return {"ok": True, "state": ON, "code": "", "words": "", "check": False}

    def carry_on_by_voice(self, device) -> bool:
        """The owner's voice passed the check during a voice pause: Live
        carries on without a tap. True when it was paused that way."""
        with self._lock:
            if (not self._on() or _norm_device(device) != self.device
                    or self.state != PAUSED or self.pause not in VOICE_PAUSES):
                return False
            self._carry_on()
        _audit("voice.live", {"did": "resume", "by": "voice"})
        self._emit()
        return True

    def on_elsewhere(self, device) -> str:
        """The device Live is on, when it is on and is NOT `device`; else ""."""
        dev = _norm_device(device)
        with self._lock:
            if self._on() and dev and self.device != dev:
                return self.device
        return ""

    def note_owner(self, device) -> None:
        """A `live` clip passed the owner check and became words."""
        changed = False
        with self._lock:
            if not self._on() or _norm_device(device) != self.device:
                return
            self.turns += 1
            self.active_at = self.clock()
            th = think_hold_seconds()
            if th:
                # Atlas may take a while to answer: the quiet clock waits.
                self.think_until = self.active_at + th
            if self.refused_row or self.hint:
                changed = self.hint is not None
                self.refused_row, self.near_row, self.refused_since = 0, 0, 0.0
                self.hint = None
        if changed:
            self._emit()

    def work_started(self) -> None:
        """A Live question is being answered (jarvis_agent): the quiet clock
        waits until work_ended, for at most WORKING_MAX_S. The time limit
        runs as ever."""
        with self._lock:
            if self._on():
                self.working += 1
                self.working_until = self.clock() + WORKING_MAX_S

    def work_ended(self) -> None:
        """That answer is finished or failed: with none left, the quiet clock
        starts again from now."""
        with self._lock:
            if not self._on() or self.working <= 0:
                return
            self.working -= 1
            if not self.working:
                # Not past the cap: a hung turn that ends late gets no extra time.
                if self.clock() < self.working_until and self.pause not in CARD_PAUSES:
                    self.active_at = self.clock()
                self.working_until = 0.0

    def uncount_turn(self) -> None:
        """A turn the model called side talk is not counted either."""
        with self._lock:
            if self._on() and self.turns > 0:
                self.turns -= 1

    def note_refused(self, device, near_miss: bool = False) -> None:
        """A `live` clip that was NOT the owner's voice. The quiet clock does
        not move (the TV must not keep Live open). `near_miss`: it was close
        to the bar - most such in a row means the owner's own voice is
        failing, and the sign says so instead of "other voices"."""
        changed = False
        with self._lock:
            if not self._on() or _norm_device(device) != self.device:
                return
            now = self.clock()
            if self.refused_row == 0:
                self.refused_since = now
            self.refused_row += 1
            self.near_row += 1 if near_miss else 0
            kind = "voice_trouble" if self.near_row * 2 > self.refused_row else "other_voices"
            if self.refused_row >= HINT_AFTER and self.hint != kind:
                self.hint = kind
                changed = True
            if self.state == ON and (self.refused_row >= PAUSE_AFTER or
                                     now - self.refused_since >= PAUSE_AFTER_S):
                self.state, self.pause = PAUSED, kind
                changed = True
            elif self.state == PAUSED and self.pause in VOICE_PAUSES and self.pause != kind:
                self.pause = kind
                changed = True
        if changed:
            _audit("voice.live", {"did": "refusals", "in_a_row": self.refused_row,
                                  "paused": self.state == PAUSED})
            self._emit()

    def short_line_due(self) -> bool:
        """Say SAY_SHORT now? At most once every SHORT_LINE_EVERY_S."""
        with self._lock:
            now = self.clock()
            if now - self.short_said_at < SHORT_LINE_EVERY_S:
                return False
            self.short_said_at = now
            return True

    def note_spoke(self, device="", text: str = "") -> None:
        """Atlas made the sound of a sentence (jarvis_speech.say): the quiet
        clock starts again - unless the sentence was only Live asking for
        more words (QUIET_KEEPS). Any device - the say route does not always
        say which app plays it."""
        if text in QUIET_KEEPS:
            return
        with self._lock:
            if self._on() and self.pause not in CARD_PAUSES:
                self.active_at = max(self.active_at, self.clock())

    # -- what the apps see ------------------------------------------------------------
    def status(self) -> dict:
        """On/off, the device, time left and reasons from FIXED lists."""
        with self._lock:
            now = self.clock()
            on = self._on()
            # The owner's own quiet window (jarvis_limits.py's
            # live_idle_seconds, read from `[live].quiet_s`): 90 s unless they
            # changed it, in Settings or by asking.
            quiet = quiet_seconds()
            left = int(max(0, round(self.ends_at - now))) if on else None
            quiet_left = (int(max(0, round(quiet - (now - self.active_at))))
                          if on and self.pause not in CARD_PAUSES
                          and not self.muted and not self.crisis else None)
            resumable = (self.state == ENDED and self.ended_why in ("quiet", "time")
                         and now - self.ended_at <= RESUME_S)
            ended = self.state == ENDED
            # Seconds since it ended, as the PC counts them: the apps show
            # "Atlas Live ended" for ENDED_SHOW_S (or "Resume Live" while
            # resumable) from this, counting on by themselves - a status
            # read once is never taken as "just now" (the review's #4, #5).
            ended_ago = int(max(0, round(now - self.ended_at))) if ended else None
            out = {
                "state": self.state,
                "on": on,
                "device": self.device if on else None,
                "session": self.session,
                "left_s": left,
                "minutes_left": (left + 59) // 60 if left is not None else None,
                "quiet_left_s": quiet_left,
                "quiet_warn": bool(quiet_left is not None and quiet_left <= QUIET_WARN_S),
                "paused": self.pause if self.state == PAUSED else None,
                "pause_words": PAUSE_WORDS.get(self.pause) if self.state == PAUSED else None,
                # Just started: the microphone is open but the speech engines
                # may still be loading. Nothing may say "listening" yet; both
                # apps show START_WORDS for these few seconds (an older app
                # does not know the keys and shows the session as before).
                "starting": bool(on and self.starting),
                "starting_words": START_WORDS if on and self.starting else None,
                "muted": bool(on and self.muted),
                "muted_why": self.muted_why if on and self.muted else None,
                "muted_words": (MUTE_WORDS.get(self.muted_why) if on and self.muted else None),
                "started_by": self.started_by if on else None,
                # The chat this session is kept in, while it is on - "Move it
                # here" takes it over (JARVIS-API section 63.1).
                "conversation_id": (self.conversation_id or None) if on else None,
                # When it started, by the PC's clock - the same clock an
                # approval card's `created` is on, so an app can tell a card
                # raised in THIS session from one that was already waiting
                # (the design's C8; the review's B8: an old card must not
                # hold Live, nor hide the tap buttons).
                "started_at": self.started_at if on else None,
                "untrained": bool(on and self.untrained),
                "untrained_words": UNTRAINED_WORDS if on and self.untrained else None,
                "reminder": self.reminder if on and self.untrained else None,
                "hint": self.hint if on else None,
                "hint_words": HINT_WORDS.get(self.hint) if on and self.hint else None,
                "ending_soon": bool(on and self.warned),
                "ended": self.ended_why if ended else None,
                "ended_words": END_WORDS.get(self.ended_why) if ended else None,
                "ended_say": END_SAID.get(self.ended_why) if ended else None,
                "ended_device": self.ended_device if ended else None,
                "ended_ago_s": ended_ago,
                "resumable": resumable,
                "turns": self.turns,
                "refused_in_a_row": self.refused_row if on else 0,
                "trust": self.trust_state() if on else {"active": False,
                    "first_clip_done": False, "last_verified_at": None,
                    "last_verified_ago_s": None, "short_clips_since": 0,
                    "short_clips_total": 0, "checks": 0, "aborts": 0,
                    "strictness": None, "print": None,
                    "window_s": int(live_limits()["trust_window_s"]),
                    "max_short_clips": int(live_limits()["trust_max_short_clips"]),
                    "expired": self.trust_expired or None,
                    "first_clip_s": TRUST_FIRST_S, "steady_clip_s": TRUST_STEADY_S,
                    "spot_clip_s": TRUST_SPOT_S},
                "model": dict(self._warm) if self._warm else {},
                "limits": {"default_minutes": DEFAULT_MINUTES, "max_minutes": MAX_MINUTES,
                           "trust_window_s": int(live_limits()["trust_window_s"]),
                           "trust_max_short_clips": int(live_limits()["trust_max_short_clips"]),
                           "context_tokens": int(live_limits()["context_tokens"]),
                           "max_pause_ms": int(live_limits()["max_pause_ms"]),
                           "ask_after_ms": int(live_limits()["ask_after_ms"]),
                           "extend_minutes": EXTEND_DEFAULT_MIN, "quiet_s": quiet,
                           "quiet_warn_s": QUIET_WARN_S, "warn_s": WARN_BEFORE_S,
                           "resume_s": RESUME_S, "ended_show_s": ENDED_SHOW_S,
                           "crisis_more_s": CRISIS_MORE_S},
                "lines": dict(LINES),
                "seen": dict(SEEN),
            }
        try:
            end_on = str(self.end_on() or END_ON_APP_LOCK)
        except Exception:
            end_on = END_ON_APP_LOCK
        # When App lock ends a session on the PC (the `live_end` setting).
        out["end_on"] = end_on if end_on in (END_ON_APP_LOCK, END_ON_WINDOWS_LOCK) \
            else END_ON_APP_LOCK
        out["camera"] = camera_status()
        out["voice_reminders"] = voice_reminders_on()
        # Live errands (2026-12-19, jarvis_live_errands.py): counts, ids and
        # states only - never a question or an answer. Read outside the lock,
        # and never raising, so Live's own status cannot fail on it.
        out["errands"] = _errand_summary()
        return out

    def stop_everything(self) -> Optional[str]:
        with self._lock:
            was = self._on()
            if was:
                self._end("stop_all")
        if not was:
            return None
        _audit("voice.live", {"did": "end", "why": "stop_all"})
        self._emit()
        return "Atlas Live ended."


# --------------------------------------------------------------------------
#   The camera - built switched OFF (the owner's answer 3, 2026-09-28)
# --------------------------------------------------------------------------
#
# The camera switch appears in the phone ONLY when this says `ready`: the
# second card's Pictures lane is running AND jarvis_live_photo_test.py has
# written a PASSING result on this PC for the model that lane uses. No
# words-only camera on one card. On a one-card PC - the owner's PC today -
# there is no passing result, so this is false and cheap (one folder read).

PHOTO_TEST_DIR_NAME = "photo-test"
CAMERA_NEEDS = ("The camera needs an extra graphics card with its Pictures switch on and a "
                "passed photo test on this PC. Until then it stays off.")


def _config_dir() -> Path:
    if fw is not None and getattr(fw, "CONFIG_DIR", None):
        return Path(fw.CONFIG_DIR)
    return Path(os.environ.get("OPENJARVIS_CONFIG_DIR")
                or os.environ.get("JARVIS_CONFIG_DIR")
                or (Path.home() / ".openjarvis"))


def photo_test_dir() -> Path:
    """Where jarvis_live_photo_test.py writes one folder per run."""
    return _config_dir() / "live" / PHOTO_TEST_DIR_NAME


#: The PC's own half of a camera question - recording CAMERA_TOOL for the
#: turn, and telling the picture model never to name a person from their
#: face (the design's section 5) - is wired when the camera is switched on,
#: build step 10, after the card is measured. Until then the camera is not
#: ready even with a passing photo test: it stays off rather than half-built.
CAMERA_WIRED = False


def is_cloud_model(name) -> bool:
    """A model name Ollama answers off this machine ("...-cloud",
    "...:cloud"): never used for a picture (ARCHITECTURE section 4)."""
    n = str(name or "").strip().lower()
    return n.endswith("-cloud") or n.endswith(":cloud") or ":cloud" in n or "-cloud:" in n


def newest_photo_test() -> Optional[dict]:
    """The newest photo-test run's results (jarvis_live_photo_test.py), or
    None. Only the newest run counts: a later failing run takes the camera
    away again. A run whose results cannot be read counts as not passed."""
    root = photo_test_dir()
    try:
        runs = sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.name)
    except Exception:
        return None
    if not runs:
        return None
    try:
        doc = json.loads((runs[-1] / "results.json").read_text(encoding="utf-8"))
    except Exception:
        return {"passed": False}
    return doc if isinstance(doc, dict) else {"passed": False}


def _vision_lane():
    try:
        import jarvis_second_card
        return jarvis_second_card.lane_for("vision")
    except Exception:
        return None


def camera_status(*, lane_reader: Optional[Callable] = None) -> dict:
    """{"ready": bool, "why": str}. Ready only when the newest photo test
    PASSED for the model the second card's Pictures lane runs NOW - and the
    PC's half of a camera question is built (CAMERA_WIRED). Cheap on a
    one-card PC: one folder read, and the lane is not even asked."""
    doc = newest_photo_test()
    if doc is None or doc.get("passed") is not True:
        return {"ready": False, "why": CAMERA_NEEDS}
    lane = (lane_reader or _vision_lane)()
    if lane is None:
        return {"ready": False, "why": ("The photo test passed, but the second card's Pictures "
                                        "lane is not running now. Switch Pictures on in \"Your "
                                        "second graphics card\".")}
    lane_model = str(getattr(lane, "model", "") or "")
    if is_cloud_model(lane_model):
        # ARCHITECTURE section 4: a picture never leaves this PC.
        return {"ready": False, "why": ("The Pictures lane names a cloud model. A picture never "
                                        "leaves this PC, so the camera stays off.")}
    models = doc.get("models") if isinstance(doc.get("models"), dict) else {}
    got = models.get(lane_model)
    if not isinstance(got, dict) or got.get("passed") is not True:
        return {"ready": False, "why": ("The photo test passed for a different picture model "
                                        "than the one the second card runs now. Run the photo "
                                        "test again.")}
    if not CAMERA_WIRED:
        return {"ready": False, "why": ("The photo test passed. The PC's own half of the camera "
                                        "is the next build step, so the camera stays off until "
                                        "it is built.")}
    return {"ready": True, "why": ""}


def screen_picture_allowed(device) -> bool:
    """May a "Watch with me" screen picture go with a Live question asked on
    `device`? Only at the PC: a question asked on the phone never picks up
    the PC's screen (the rules review, 2026-09-28). For the chat route's
    screen wiring (docs/SCREEN-DESIGN.md step 3), which is not built yet."""
    return _norm_device(device) == "desktop"


# --------------------------------------------------------------------------
#   Is Live ready? (the research plan's step 1, 2026-12-13)
# --------------------------------------------------------------------------
#
# ONE read-only question before a field test or a Live session: is every part
# a Live turn needs actually there and loaded? GET /api/voice/live?view=ready.
# It turns nothing on and changes nothing; it uses no graphics card. Reading
# it may start the speech engines' usual background warm-up, exactly as an
# app reading /api/voice/status already does (jarvis_speech.status()).
#
# What it does NOT do: time anything. The per-turn delay numbers already exist
# in jarvis_voice_flow (the last 20 spoken turns, numbers only, in memory);
# `?view=timings` below shows the Live turns among them. Building a second
# recorder would have been a duplicate.

#: The checks, in the order a person reads them. `blocks`: Live cannot work
#: without it. The rest only make the first answer slow or pause it.
READY_CHECKS = ("voice", "speech_to_text", "voice_out", "model", "model_loaded",
                "power", "cards")

READY_WORDS = {
    "voice": ("Your voice is trained for this device.",
              "Your voice isn't trained for this device yet, so Live can't start."),
    "speech_to_text": ("Speech to text is installed on your PC.",
                       "Speech to text isn't working on your PC, so Live can't hear you."),
    "voice_out": ("Atlas's voice is installed on your PC.",
                  "Atlas's voice isn't installed on your PC, so answers can't be spoken."),
    "model": ("The model Live uses is installed.",
              "The model Live uses isn't installed."),
    "model_loaded": ("The model is already loaded, so the first answer won't wait for it.",
                     "The model isn't loaded yet, so the first answer waits while it loads."),
    "power": ("Atlas is awake.",
              "Atlas is on Standby, so the first answer waits while it wakes up."),
    "cards": ("No approval cards are waiting.",
              "An approval card is waiting, so Live will pause until you tap it."),
}
READY_UNKNOWN = "Atlas couldn't check this just now."
READY_BLOCKS = frozenset({"voice", "speech_to_text", "voice_out", "model"})


def _ready_speech() -> dict:
    import jarvis_speech                                        # noqa: PLC0415
    return jarvis_speech.status()


def _loaded_models(url: Optional[str]) -> Optional[set]:
    """The models Ollama has in memory now (/api/ps), or None if it can't say."""
    try:
        import jarvis_local_http                                # noqa: PLC0415
        with jarvis_local_http.urlopen((url or lane_url()) + "/api/ps", 2.0) as resp:
            doc = json.loads(resp.read().decode("utf-8"))
        rows = [m for m in (doc.get("models") or []) if isinstance(m, dict)]
        return {str(m.get("name") or "") for m in rows} | {str(m.get("model") or "") for m in rows}
    except Exception:
        return None


def _same_model(a: str, b: str) -> bool:
    """`gemma4:26b` and `gemma4:26b:latest`-style names are the same model."""
    a, b = str(a or "").strip(), str(b or "").strip()
    if not a or not b:
        return False
    strip = lambda s: s[:-len(":latest")] if s.endswith(":latest") else s  # noqa: E731
    return strip(a) == strip(b)


def readiness(device="desktop", *, voice_ready: Optional[Callable] = None,
              untrained_ok: Optional[Callable] = None,
              speech: Optional[Callable] = None, model_choice: Optional[Callable] = None,
              loaded: Optional[Callable] = None, power: Optional[Callable] = None,
              cards: Optional[Callable] = None) -> dict:
    """{"ready", "device", "model", "checks": [{"check", "ok", "blocks",
    "words"}]} - read-only, never raises. `ready` is true when every check
    that BLOCKS passed; the others only slow or pause the first answer. A
    check that could not run is `ok: None` with READY_UNKNOWN, and a blocking
    one then keeps `ready` false (fail closed). The keyword arguments are the
    suite's stand-ins; None means the real one."""
    dev = _norm_device(device) or "desktop"
    got: dict = {}

    def run(key, fn):
        try:
            got[key] = fn()
        except Exception:
            got[key] = None

    open_voice = False

    def voice_check():
        nonlocal open_voice
        if (voice_ready or _default_voice_ready)(dev) is None:
            return True
        open_voice = (untrained_ok or _default_untrained)(dev)
        return open_voice

    run("voice", voice_check)
    sp: dict = {}
    try:
        sp = (speech or _ready_speech)() or {}
    except Exception:
        sp = {}
    got["speech_to_text"] = bool(sp["stt_available"]) if "stt_available" in sp else None
    got["voice_out"] = bool(sp["tts_available"]) if "tts_available" in sp else None
    choice: dict = {}
    try:
        choice = (model_choice or live_model_choice)() or {}
    except Exception:
        choice = {}
    model = str(choice.get("model") or "")
    got["model"] = bool(choice.get("available")) if "available" in choice else None
    if model:
        url = lane_url() if own_model_on() else chat_lane_url()
        try:
            names = (loaded or _loaded_models)(url)
        except Exception:
            names = None
        got["model_loaded"] = (None if names is None
                               else any(_same_model(model, n) for n in names))
    else:
        got["model_loaded"] = None
    run("power", lambda: str((power or _default_power_mode)() or "").lower() != "standby")
    run("cards", lambda: not list((cards or _default_cards_waiting)() or []))
    rows = []
    for key in READY_CHECKS:
        ok = got.get(key)
        ok = None if ok is None else bool(ok)
        good, bad = READY_WORDS[key]
        if key == "voice" and open_voice:
            good = UNTRAINED_WORDS
        rows.append({"check": key, "ok": ok, "blocks": key in READY_BLOCKS,
                     "words": good if ok else bad if ok is False else READY_UNKNOWN})
    ready = all(r["ok"] is True for r in rows if r["blocks"])
    return {"ready": ready, "device": dev, "model": model, "checks": rows}


def live_timings(rows: Optional[list] = None) -> dict:
    """The Live turns among the voice delay rows (jarvis_voice_flow): numbers
    only, never words. {"turns", "summary", "rows"}; empty when the delay table
    isn't on this PC."""
    try:
        import jarvis_voice_flow as VF                          # noqa: PLC0415
    except Exception:
        VF = None
    try:
        all_rows = (VF.timings() if VF is not None else []) if rows is None else rows
    except Exception:
        all_rows = []
    blank = dict.fromkeys(getattr(VF, "FIELDS", ()) or ())
    live = [{**blank, **r} for r in all_rows
            if isinstance(r, dict) and r.get("source") == "live"]
    try:
        summary = VF.summary(live) if VF is not None else []
    except Exception:
        summary = []
    return {"turns": len(live), "summary": summary, "rows": live}


# --------------------------------------------------------------------------
#   The one engine, Stop everything, and the route
# --------------------------------------------------------------------------

ENGINE = Live()


def _stop_for_stop_all() -> Optional[str]:
    return ENGINE.stop_everything()


try:
    import jarvis_stop_all
    jarvis_stop_all.register(STOP_ALL_NAME, _stop_for_stop_all)
except Exception:
    pass    # without Stop everything on this PC, Live is ended by its own End button


def handle_get(query: str = "") -> tuple:
    """The status, or one read-only view: `?view=ready` (is everything a Live
    turn needs there and loaded, for `device`, default desktop) or
    `?view=timings` (the Live turns' delay numbers). Any other view is 400."""
    view, device = "", "desktop"
    try:
        from urllib.parse import parse_qs                       # noqa: PLC0415
        q = parse_qs(str(query or ""))
        view = str((q.get("view") or [""])[0]).strip().lower()
        device = str((q.get("device") or ["desktop"])[0])
    except Exception:
        view = ""
    if view == "ready":
        return 200, readiness(device)
    if view == "timings":
        return 200, live_timings()
    if view:
        return 400, {"ok": False, "error": "view must be ready or timings"}
    ENGINE.tick()
    return 200, ENGINE.status()


def handle_post(body) -> tuple:
    """{"do": "start", "device", "minutes"?, "locked"?} | {"do": "stop",
    "why"?, "device"?} | {"do": "extend", "minutes"?} | {"do": "resume"} |
    {"do": "mute"|"unmute", "device"?, "why"?: "owner"|"call"|"mic_in_use"} |
    {"do": "voice_reminder", "action": "dismiss"|"off"|"on"} (the reminder to
    train your voice: "Not now", "Don't remind me", and back on; no card) |
    {"do": "active", "device"?} (the owner typed or tapped in Live: the quiet
    clock starts again) | {"do": "voice_check", "enabled": bool} (the ONE
    voice-check setting, 2026-11-03: ON is ONE card, OFF is at once). Start,
    extend and resume are held by both apps on a stale link (rule 4); stop,
    mute, unmute and active always go. A stop's `why` must be one of
    APP_END_REASONS - the phone reports `fgs_refused`, `mic_permission` or
    `mic_stopped` when Android is what stopped it - and anything else,
    including a missing reason, is "unknown" (never "owner").

    `locked` on a start is the PHONE's own word about its screen lock (a JSON
    true/false; missing on any app older than 2026-11-03). It is what decides
    case (c) of `voice_check_needed()`; a missing one keeps every check."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "send a JSON object"}
    do = str(body.get("do") or "").strip().lower()
    if do == "start":
        by = str(body.get("by") or "button").strip().lower()
        out = ENGINE.start(body.get("device"), body.get("minutes"),
                           by=by if by in APP_STARTS else "button",
                           conversation_id=body.get("conversation_id"),
                           locked=body.get("locked"))
        return (200 if out.get("ok") else 409 if out.get("needs") else 400), out
    if do == "voice_check":
        return request_voice_check(body)
    if do == "untrained":
        return request_untrained(body)
    if do == "unlocked":
        ENGINE.note_unlocked(body.get("device"), body.get("locked"))
        return 200, {"ok": True, "status": ENGINE.status()}
    if do == "voice_reminder":
        action = str(body.get("action") or "").strip().lower()
        if action not in ("dismiss", "off", "on"):
            return 400, {"ok": False, "error": "action must be dismiss, off or on"}
        if action != "dismiss" and not set_voice_reminders(action == "on"):
            return 500, {"ok": False, "error": "could not save that setting"}
        if action != "on":
            ENGINE.dismiss_reminder()
        return 200, {"ok": True, "status": ENGINE.status()}
    if do == "stop":
        # An unknown or missing reason is "unknown", never "owner": an end
        # nobody supplied must not reach both apps as "You ended it."
        # (2026-10-17). "owner" is only ever what an app actually sent.
        why = str(body.get("why") or "").strip().lower()
        if why not in APP_END_REASONS:
            why = "unknown"
        return 200, ENGINE.stop(why, device=body.get("device"))
    if do == "extend":
        out = ENGINE.extend(body.get("minutes"))
        return (200 if out.get("ok") else 409), out
    if do == "resume":
        return 200, ENGINE.resume()
    if do in ("mute", "unmute"):
        why = str(body.get("why") or "owner").strip().lower()
        out = ENGINE.mute(do == "mute", device=body.get("device"),
                          why=why if why in MUTE_WHYS else "owner")
        return (200 if out.get("ok") else 409), out
    if do == "active":
        out = ENGINE.note_active(body.get("device"), body.get("conversation_id"))
        return (200 if out.get("ok") else 409), out
    return 400, {"ok": False,
                 "error": "do must be start, stop, extend, resume, mute, unmute, active "
                          "or voice_check"}


# --------------------------------------------------------------------------
#   Live errands (2026-12-19): the owner's pick 4 of "build all 5"
# --------------------------------------------------------------------------
#
# A job asked for in Live keeps running after the owner stops talking. The
# whole of it is jarvis_live_errands.py; this file only carries its counts in
# the status and hands it the four `do` values below, from the route, with the
# request's own token and port - an errand asks the PC's own /api/chat, and the
# PC holds no token of its own to ask with.

ERRAND_DOS = ("errand", "errand_answer", "errand_heard", "errand_stop")


def _errand_summary() -> dict:
    try:
        import jarvis_live_errands
        return jarvis_live_errands.summary()
    except Exception:
        return {"working": 0, "waiting": 0, "ready": 0, "items": [], "max": 0}


def _live_on(device) -> bool:
    """Is Live on, on `device`? (An errand starts only from a session there.)"""
    try:
        s = ENGINE.status()
    except Exception:
        return False
    return s.get("on") is True and s.get("device") == _norm_device(device)


def _errand_post(handler, body: dict) -> tuple:
    try:
        import jarvis_live_errands
    except Exception:
        return 501, {"ok": False, "available": False,
                     "error": "Live errands are not installed on this PC."}
    try:
        token = str(handler.headers.get("X-Jarvis-Token") or "")
    except Exception:
        token = ""
    try:
        port = int(handler.server.server_address[1])
    except Exception:
        port = 0
    if str(body.get("do") or "").strip().lower() == "errand" and ENGINE.untrained_on():
        # A background job runs on its own: not for a voice nobody checked.
        return 403, {"ok": False, "error": "Background jobs from Atlas Live need your voice "
                                           "trained first."}
    return jarvis_live_errands.handle(body, token=token, port=port, live_on=_live_on)


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET` and `do_POST` so /api/voice/live is answered
    here, after the server's own origin and token checks. Every other request
    goes straight to the original."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_live", False):
        return "  live       Atlas Live (already on)"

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
        parsed = urlsplit(str(getattr(self, "path", "") or ""))
        route = parsed.path.rstrip("/")
        if route == STREAM_ROUTE:
            # Slice G: auth is the same gate as every Live request, checked
            # first. While the switch is OFF the frozen 501 stub answers and no
            # frame is ever read; while it is ON the socket is handed to the
            # minimal RFC 6455 transport (jarvis_live_stream), and `end_turn`
            # runs one whole turn (jarvis_live_turn: hear -> the PC's own chat
            # route -> say). `_STREAM_SINK` stays a test/override seam.
            if not _allowed(self):
                return None
            if not stream_enabled():
                return self._send(*stream_stub())
            try:
                import jarvis_live_stream
                import jarvis_live_turn
            except Exception:
                return self._send(501, {"ok": False, "available": False,
                                        "enabled": True, "stream": "not_built",
                                        "error": STREAM_NOT_BUILT_REASON})
            try:
                jarvis_live_stream.serve(self, engine=ENGINE,
                                         sink=_STREAM_SINK or jarvis_live_turn.turn)
            except Exception as exc:
                try:
                    self._send(503, {"ok": False, "available": False,
                                     "error": type(exc).__name__})
                except Exception:
                    pass
            return None
        if route != ROUTE:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get(parsed.query)
        except Exception as exc:
            code, out = 503, {"available": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route == STREAM_ROUTE:
            # Before the body is read: the stub never accepts audio or a frame.
            if not _allowed(self):
                return None
            return self._send(*stream_stub())
        if route != ROUTE:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception as exc:
            return self._send(400, {"ok": False, "error": type(exc).__name__})
        if isinstance(body, dict) and str(body.get("do") or "").strip().lower() in ERRAND_DOS:
            # Live errands: after the same origin and token checks.
            try:
                code, out = _errand_post(self, body)
            except Exception as exc:
                code, out = 503, {"available": False, "error": type(exc).__name__}
            return self._send(code, out)
        try:
            code, out = handle_post(body)
        except Exception as exc:
            code, out = 503, {"available": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_live = True
    do_POST._jarvis_live = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    # Live's cloud and speak-up settings (jarvis_live_cloud.py, 2026-12-19):
    # their own routes, behind the same origin and token checks. A missing
    # module leaves Live exactly as it was.
    try:
        import jarvis_live_cloud                                # noqa: PLC0415
        jarvis_live_cloud.install(handler_cls, origin_ok=origin_ok,
                                  token_ok=token_ok, read_body=read_body)
        # The outer wrappers carry Live's mark too, so a second install
        # still sees "already on" and wraps nothing twice.
        handler_cls.do_GET._jarvis_live = True
        handler_cls.do_POST._jarvis_live = True
    except Exception:                                           # noqa: BLE001
        pass
    return "  live       Atlas Live: talk back and forth (camera off until the second card passes)"


def _reset_for_tests(**kw) -> "Live":
    """A fresh engine (tests)."""
    global ENGINE
    kw.setdefault("run_loop", False)
    ENGINE = Live(**kw)
    return ENGINE


# --------------------------------------------------------------------------
#   Wave D-2.4 (2026-10-22): the walk brain-dump and the evening report
# --------------------------------------------------------------------------
#
# "Talks through his mental to-do list on walks... saves the results for an
# evening report." The walk half is a SPLITTER and a CLASSIFIER, not an agent:
# it turns the owner's own spoken paragraph into discrete items, marks which
# ones can be prepared without interrupting the walk (read-only prep) and
# which need one of his approval cards, and stores them. The evening half is a
# BUNDLE: completed prep, their provenance, and the cards that are still
# waiting - withheld when the private lists are hidden or the app is locked.
# NOTHING IS SENT AND NOTHING IS APPROVED HERE; there is no outbound call in
# this section at all.

#: One walk session's staged items. In memory, per backend process, like the
#: side-talk store above: a walk dump is minutes-long material, and the
#: evening report reads it back. Bounded so a long walk cannot grow for ever.
WALK_MAX_ITEMS = 60
_WALK: dict = {}
_WALK_LOCK = threading.Lock()

#: "First ... second ... also ..." and the action words that begin a new item.
_WALK_ORDINAL = re.compile(
    r"(?:^|[.;,]\s*|\band\s+)(?:first(?:ly)?|second(?:ly)?|third(?:ly)?|"
    r"fourth(?:ly)?|fifth(?:ly)?|next|then|also|and another thing|another thing|"
    r"finally|lastly)\b[\s,:;-]*", re.IGNORECASE)
_WALK_ACTION = re.compile(
    r"\b(?:check|email|e-mail|send|buy|book|call|remind|note|write|read|look up|"
    r"research|prepare|draft|pay|order|schedule|message|text|ask|find|review)\b",
    re.IGNORECASE)
#: Items that are "prep" need no outbound action and no card: research/read/
#: look-up/check/prepare/draft/note/review/find. Everything else waits.
_WALK_READONLY = re.compile(
    r"\b(?:check|read|look up|research|prepare|draft|note|review|find|"
    r"summari[sz]e|compare|plan)\b", re.IGNORECASE)
#: Items that reach another person or spend money always need a card.
_WALK_NEEDS_CARD = re.compile(
    r"\b(?:email|e-mail|send|buy|book|pay|order|call|message|text|remind|"
    r"schedule|invite|post|publish|transfer|wire|trade)\b", re.IGNORECASE)


def _walk_split(text) -> list:
    """The owner's own spoken paragraph as separate items.

    Splits on ordinal markers ("first", "second", "also", "and another
    thing", "next", "finally") and on sentence boundaries, then trims the
    markers so each item is the action itself. Pure string work: no model,
    no network.
    """
    raw = " ".join(str(text or "").split())
    if not raw:
        return []
    parts = _WALK_ORDINAL.split(raw)
    if len(parts) <= 1:
        parts = [p for p in re.split(r"(?<=[.!?])\s+", raw)]
    items = []
    for p in parts:
        p = " ".join(str(p or "").split()).strip(" .,;:-")
        if not p:
            continue
        if items and not _WALK_ACTION.search(p):
            items[-1] = (items[-1] + " " + p).strip()
            continue
        items.append(p)
    return items[:WALK_MAX_ITEMS]


def _walk_classify(item: str) -> str:
    """"read_only_prep" or "needs_approval_card" for one item.

    A card is needed when the item reaches someone else or spends money. A
    read-only action is prep even if it also names a later step ("draft the
    email" is prep; "email Sam" is a card).
    """
    if _WALK_NEEDS_CARD.search(item) and not re.match(
            r"(?i)^\s*(?:check|read|look up|research|prepare|note|review|find|"
            r"summari[sz]e|compare|plan|draft)\b", item):
        return "needs_approval_card"
    if _WALK_READONLY.search(item):
        return "read_only_prep"
    if _WALK_NEEDS_CARD.search(item):
        return "needs_approval_card"
    return "read_only_prep"


def _walk_private() -> bool:
    try:
        import jarvis_private_view as pv
        state = pv.state()
        return bool(state.get("app_locked") or state.get("hide_memory_lists"))
    except Exception:                                        # noqa: BLE001
        # FAIL CLOSED: if the lock state cannot be read, the owner's words
        # stay hidden rather than shown because a read failed.
        return True


def stage_walk_brain_dump(utterances_or_text, *, session_id: str = "default",
                          now_ts: Optional[float] = None) -> dict:
    """Split one walk brain-dump into queued items, classified and stored.

    `utterances_or_text` is either the whole paragraph or the list of the
    recogniser's utterances (joined with spaces). Answers
    {ok, session_id, items: [{text, kind, status}], counts, stored}. Nothing
    is sent, no card is raised and no model is called: this is the splitter
    the evening report reads back. Bounded at WALK_MAX_ITEMS.
    """
    if isinstance(utterances_or_text, (list, tuple)):
        text = " ".join(str(u) for u in utterances_or_text)
    else:
        text = str(utterances_or_text or "")
    items = []
    for piece in _walk_split(text):
        kind = _walk_classify(piece)
        items.append({"text": piece, "kind": kind,
                      "status": "queued" if kind == "needs_approval_card"
                                else "ready"})
    if not items and text.strip():
        items = [{"text": " ".join(text.split()), "kind": "read_only_prep",
                  "status": "ready"}]
    session = str(session_id or "default")[:64]
    stamped = float(now_ts if now_ts is not None else time.time())
    with _WALK_LOCK:
        bucket = _WALK.setdefault(session, [])
        bucket.extend({**it, "staged_at": stamped} for it in items)
        overflow = len(bucket) - WALK_MAX_ITEMS
        if overflow > 0:
            del bucket[:overflow]
        stored = len(bucket)
    prep = sum(1 for it in items if it["kind"] == "read_only_prep")
    cards = len(items) - prep
    return {"ok": True, "session_id": session, "items": items,
            "counts": {"items": len(items), "read_only_prep": prep,
                       "needs_approval_card": cards},
            "stored": stored,
            "said": (f"{len(items)} item(s) from the walk: {prep} can be prepared "
                     f"without interrupting you and {cards} will wait for your yes.")}


def build_evening_report(session_id: str = "default", *,
                         hide_memory_lists: bool = False,
                         app_locked: bool = False,
                         now_ts: Optional[float] = None) -> dict:
    """Bundle the walk's items into one return-to-desk report.

    Completed read-only prep comes with its source provenance; the items that
    need a card are listed as waiting, never approved. When the private lists
    are hidden or the app is locked (by flag OR by the trusted state the HUD
    set), the item TEXT and its provenance are withheld - counts and the fact
    that something waits stay, because a count is not the owner's words. No
    autonomous send: this function has no outbound path.
    """
    locked = bool(hide_memory_lists or app_locked or _walk_private())
    session = str(session_id or "default")[:64]
    with _WALK_LOCK:
        staged = [dict(it) for it in _WALK.get(session, [])]
    done = [it for it in staged if it["kind"] == "read_only_prep"
            and it.get("status") == "done"]
    to_prepare = [it for it in staged if it["kind"] == "read_only_prep"
                  and it.get("status") != "done"]
    waiting = [it for it in staged if it["kind"] == "needs_approval_card"]
    report = {"ok": True, "session_id": session,
              "generated_at": float(now_ts if now_ts is not None else time.time()),
              "withheld": locked,
              "counts": {"prepared": len(done), "to_prepare": len(to_prepare),
                         "needs_approval_card": len(waiting),
                         "total": len(staged)},
              "prepared": [], "to_prepare": [], "waiting": []}
    if locked:
        report["said"] = (f"{len(done)} prepared item(s), {len(to_prepare)} still "
                          f"to prepare, and {len(waiting)} waiting card(s) are kept, "
                          f"but the details are hidden until you show the private "
                          f"lists.")
        report["words"] = "Hidden until you show the private lists."
        return report
    for it in done:
        row = {"text": it["text"], "status": it["status"]}
        row["source_provenance"] = {"kind": "walk_note",
                                    "label": "From: your walk brain-dump"}
        report["prepared"].append(row)
    for it in to_prepare:
        report["to_prepare"].append({"text": it["text"], "status": "to_prepare",
                                     "note": "classified from the walk; not "
                                             "prepared yet"})
    for it in waiting:
        report["waiting"].append({"text": it["text"], "status": "waiting_approval",
                                  "note": "needs your approval card - nothing is "
                                          "approved for you"})
    report["said"] = (f"Evening report: {len(done)} prepared item(s), "
                      f"{len(to_prepare)} still to prepare, and "
                      f"{len(waiting)} waiting for your yes.")
    return report
