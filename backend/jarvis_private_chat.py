"""jarvis_private_chat.py - the fail-closed read-only gate for a private chat.

THE RULING. Gemini, principal architect, 2026-10-25 (H10, design (A)): a
PRIVATE chat - `"private": true` on POST /api/chat - is strictly reads-only.
It recalls no memory and learns nothing (that is the temporary chat this flag
implies), and it writes NOTHING to disk: not the chat history, not a learned
fact, not the feedback row, not the speed record, not the route audit line,
not an approval, not a receipt, not a device's last_seen. The one sentence it
gets back when it asks for a change is REFUSAL below.

WHY FAIL-CLOSED. The private flag can only ever make a turn stricter, so every
doubt is answered "no". `persist()` refuses a write for a private turn, and it
refuses a write whose kind is not in KINDS: an unknown writer is a bug here,
not a writer that gets a pass. `is_private()` reads only JSON `true` -
"yes", 1 and "true" are ordinary chats, exactly the rule the temporary flag
has always had.

WHAT ASKS THIS MODULE. jarvis_quick.py refuses a mutating fast-path intent
before it runs (so no reminder, receipt, setting or file is touched), and the
jarvis_hud.py patch (private-chat.patch) asks `persist()` at every disk write
its chat turn makes and `is_private()` for X-Jarvis-Route, the tools switch
and the device last_seen hold.

NOT IN HERE. The word hash the live-turn registry keeps in RAM (the temporary
chat's own behaviour - it is never the words, and never on disk). A backend
without this module is exactly the backend before private-chat.patch: the
flag is ignored, the fast path behaves as always, and nothing errors.
"""
from __future__ import annotations

import contextlib
import contextvars

#: The one sentence a private chat answers with when it asks for a change.
#: Agreed with the architect on 2026-10-25 (H10, ruling point 3).
REFUSAL = ("A private chat can read, search, and answer, but it doesn't change "
           "settings, save items, or run actions — switch back to a normal chat "
           "to do that.")

#: Every disk write a chat turn can make. `persist()` refuses all of them for
#: a private turn. This tuple IS the contract: a new writer must add its kind
#: here, and the suite walks it and proves each one is refused.
KINDS = ("chat_history", "memory", "learner", "feedback_turn", "speed",
         "route_audit", "approvals", "receipts", "device_last_seen", "sources",
         "budget")


def is_private(body) -> bool:
    """Is this /api/chat request a private chat? Only JSON `true` - the same
    strict reading `temporary` gets in jarvis_hud._temporary_chat."""
    private = isinstance(body, dict) and body.get("private") is True
    # A1 (field run 2026-12-11): the hud reads the body with this function at
    # the very top of every /api/chat turn, BEFORE the router picks a lane, in
    # the thread that serves that one request (the server speaks HTTP/1.0: one
    # request per thread). Nothing ever entered `turn(body)`, so a private turn
    # was answered by the cloud when the standing escalation switch was on.
    # Remembering the reading for the rest of this thread is what lets
    # `jarvis_presets.cloud_lanes()` and `escalate_on()` say "none" and "off"
    # for the turn. Only a real chat body (one with `messages`) moves it, so a
    # stray call with some other dict cannot clear it mid-turn. A turn read as
    # private by this function is therefore private for everything after it.
    if isinstance(body, dict) and "messages" in body:
        # Atlas Live with no trained voice (2026-12-30): the words are marked
        # `voice_unverified` in this same request, before anything reads them.
        unverified = False
        try:
            import jarvis_live as _live
            unverified = _live.mark_unverified(body)
        except Exception:  # pragma: no cover - never a failed turn
            pass
        try:
            _IN_PRIVATE_TURN.set(private)
            # Incognito (2026-12-22, the owner's "Upgrade Incognito"): a
            # temporary chat never uses the cloud either. Only the app's own
            # flag counts - a game the PC made temporary is not Incognito.
            # An unverified voice stays off the cloud too.
            _IN_INCOGNITO_TURN.set(body.get("temporary") is True or unverified)
        except Exception:  # pragma: no cover - never a failed turn
            pass
        # The same moment tells Atlas Live's cloud settings whether this turn
        # is a spoken Live one (2026-12-19, jarvis_live_cloud.note_turn), so
        # `jarvis_presets.cloud_lanes()` can offer Live's free cloud lane and
        # nothing else. A private Live turn is still private: cloud_lanes()
        # answers none for it before it asks about Live at all.
        try:
            import jarvis_live_cloud as _lc
            _lc.note_turn(body)
        except Exception:  # pragma: no cover - never a failed turn
            pass
    return private


def persist(kind: str, body=None) -> bool:
    """The single fail-closed write gate: may this turn write `kind` to disk?

    False for every kind in a private chat (zero exceptions); False for a
    kind not in KINDS (fail closed - an unknown writer is refused rather than
    let through); True otherwise, so an ordinary chat is exactly what it was.
    """
    if kind not in KINDS:
        return False
    return not is_private(body)


# ---------------------------------------------------------------------------
# THE FENCE FOR CLOUD SENDS (DEF-090, 2026-12-08)
#
# A private chat promises that its words stay on this PC. `jarvis_egress_gate`
# can already refuse a send for that reason (`local_only=True`), but no live
# caller ever said so, so the only thing keeping a private turn off the cloud
# was the standing cloud switch being OFF. The turn's handler now enters
# `turn(body)`; the gate asks `in_private_turn()` whenever its caller did not
# say either way. A turn that is not private is exactly what it was.
# ---------------------------------------------------------------------------

_IN_PRIVATE_TURN: "contextvars.ContextVar[bool]" = contextvars.ContextVar(
    "jarvis_private_turn", default=False)


_IN_INCOGNITO_TURN: "contextvars.ContextVar[bool]" = contextvars.ContextVar(
    "jarvis_incognito_turn", default=False)


def in_incognito_turn() -> bool:
    """True while the current turn (this thread / task) is an Incognito chat
    (`"temporary": true`). It keeps the turn off the cloud and nothing else:
    a web search is not the cloud, so `in_private_turn()` stays False."""
    try:
        return bool(_IN_INCOGNITO_TURN.get())
    except Exception:  # pragma: no cover - fail closed
        return True


def in_private_turn() -> bool:
    """True while the current turn (this thread / task) is a private chat."""
    try:
        return bool(_IN_PRIVATE_TURN.get())
    except Exception:  # pragma: no cover - fail closed: doubt reads as private
        return True


@contextlib.contextmanager
def turn(body):
    """`with turn(body):` around one chat turn. Only a private body (JSON
    `true`) changes anything; an ordinary turn is left exactly as it was.

    A new thread does NOT inherit the flag, so code that hands the turn's
    work to a thread must read `in_private_turn()` first and pass it on
    (`jarvis_chatbot_api.ApiChatbot.send` does)."""
    if not is_private(body):
        yield
        return
    token = _IN_PRIVATE_TURN.set(True)
    try:
        yield
    finally:
        _IN_PRIVATE_TURN.reset(token)
