"""jarvis_chatbot_routes.py - the routes both apps use to have Jarvis talk to
an AI chatbot for the owner (docs/JARVIS-API.md section 87; step 3 of the
chatbot driver's build, docs/CHATBOT-DRIVER-DESIGN.md section 8).

NEW MODULE, shipped whole; chatbot-routes.patch adds one install() call to
jarvis_hud.py. Every rule about the conversation itself - the card, the
limits, the last check before every message, the clean context, when it
stops - is in jarvis_chatbot.py, and nothing here loosens or repeats one.
This file only turns HTTP into those calls:

    GET  /api/chatbot/status (?id=)   jarvis_chatbot.view(): the chatbots,
                                      which version runs, and the
                                      conversation (the latest live one, or
                                      the one named) with its transcript
    POST /api/chatbot/start           plan() then start(): ONE approval card.
                                      Nothing is sent until a person says
                                      yes. A goal or limit plan() refuses is
                                      a 400 with the reason in plain words,
                                      and no card.
    POST /api/chatbot/stop            stop(): never a card
    POST /api/chatbot/limits          change_limits(): a NEW card; the limits
                                      change only on a yes. The card waits
                                      for the owner, so this answers 202 at
                                      once and the outcome rides on the next
                                      GET (`limits`).

"Ask several and compare" (jarvis_chatbot_compare.py, the owner's decision
of 2026-09-28; JARVIS-API section 87.7):

    GET  /api/chatbot/status          also carries `compare`: the latest
         (?compare=)                  comparison still going, or the one
                                      named, with every conversation in it
                                      and the ONE summary at the end; and
                                      `tier.compare_min` / `compare_max`
    POST /api/chatbot/compare/start   plan() then start(): ONE approval card
                                      listing every chatbot. `chatbots` is a
                                      list of ids. A refused plan is a 400
                                      with the reason, and no card.
    POST /api/chatbot/compare/stop    stop(): the whole comparison. Never a
                                      card. /api/chatbot/stop with one of
                                      its conversations' ids stops the whole
                                      comparison too.

"Chat with customer support for me" (jarvis_support.py, the owner's
decisions of 2026-09-28; JARVIS-API section 65) - a separate mode of the
driver, reached through the same routes file:

    GET  /api/chatbot/status          also carries `support`: the latest
         (?support=)                  support chat still going, or the one
                                      named, with its transcript, its
                                      waiting offer and its summary;
                                      `companies`; and `support_tier`
    POST /api/chatbot/support/start   plan() then start(): ONE details card
                                      (support_chat) listing every detail
                                      Jarvis may give. A refused plan is a
                                      400 with the reason, and no card.
    POST /api/chatbot/support/stop    stop(): never a card
    POST /api/chatbot/support/takeover  Jarvis stops sending within a few
                                      seconds; the owner types in the
                                      window. Never a card.
    POST /api/chatbot/support/answer  the owner's choice about a waiting
                                      offer OTHER than accepting: decline,
                                      say (their own words, through the
                                      same last check) or takeover.
                                      Accepting is only ever the offer card
                                      (support_offer).
    GET  /api/chatbot/support/export  the transcript as plain text, for the
         ?id=                         desktop's "Export transcript" (it
                                      writes the file the owner picks; this
                                      route writes nothing). `&scrub=1` for
                                      the optional scrubbed copy: the values
                                      of the details the owner allowed are
                                      replaced and anything shaped like a
                                      password, key or one-time code is
                                      removed. Refuses when the scrubber is
                                      not there - never a plain file wearing
                                      the scrubbed name.

"Solve it here" - a captcha or sign-in page handed to the owner's phone
(jarvis_handoff.py, the owner's decision of 2026-09-28; JARVIS-API section
87.8). Every rule is jarvis_handoff's; these only turn HTTP into its calls:

    GET  /api/chatbot/status          also carries `handoff`: is a page
                                      waiting for the owner (a conversation
                                      or support chat paused at a captcha, a
                                      sign-in page or an "unusual activity"
                                      page), which site and why. Never a
                                      picture.
    POST /api/chatbot/handoff/start   {"kind", "id"}: start passing that one
                                      window on. No card.
    GET  /api/chatbot/handoff/preview ?kind=&id=: ONE picture for the phone's
                                      alert, captcha only, not kept
    GET  /api/chatbot/handoff/frame   ?h=: ONE picture of that window, not
                                      kept. 410 once the hand-off has ended.
    POST /api/chatbot/handoff/input   {"h", "type": tap|text|key|scroll}:
                                      ONE input from the owner, to that
                                      window only, only while it is paused
                                      there.
    POST /api/chatbot/handoff/end     {"h"}: never held, never a card.

Pause and Resume are the existing /api/task/pause and /api/task/resume
(Resume is its own card); Stop everything (/api/stop_all) stops a
conversation too. Every route sits behind the server's own origin and token
checks, like every other install()-shaped route.

NO EVENT OF ITS OWN. The core reports progress through the one activity
line ("Talking to Gemini: message 3 of 5."); it publishes no transcript on
the bus. Both apps read GET /api/chatbot/status again every few seconds
while a conversation is live, and on every activity event.

OUTSIDE TEXT. The chatbot's words and the end summary come back marked
`outside_text: true` (source "chatbot_transcript"), with `read_aloud: false`.
Both apps show them in their outside-text style, never read them aloud, and
never offer to remember anything from them.

WORDS is the one set of sentences both apps show for this feature;
tools/gen_chatbot_cases.py writes it, with real answers from these routes,
into both apps' contract file.

Standard library only. No I/O at import.
"""
from __future__ import annotations

import json
import re
import threading
import time
from typing import Callable, Optional
from urllib.parse import parse_qs, urlsplit

import jarvis_chatbot as CB
import jarvis_chatbot_compare as CMP
import jarvis_handoff as HO
import jarvis_support as SUP

try:
    import jarvis_handoff_mode as HM
except Exception:  # pragma: no cover - shipped beside this file on the PC
    HM = None

try:
    import jarvis_handoff_front as HF
except Exception:  # pragma: no cover - shipped beside this file on the PC
    HF = None

STATUS_ROUTE = "/api/chatbot/status"
START_ROUTE = "/api/chatbot/start"
STOP_ROUTE = "/api/chatbot/stop"
LIMITS_ROUTE = "/api/chatbot/limits"
COMPARE_START_ROUTE = "/api/chatbot/compare/start"
COMPARE_STOP_ROUTE = "/api/chatbot/compare/stop"
SUPPORT_START_ROUTE = "/api/chatbot/support/start"
SUPPORT_STOP_ROUTE = "/api/chatbot/support/stop"
SUPPORT_TAKEOVER_ROUTE = "/api/chatbot/support/takeover"
SUPPORT_ANSWER_ROUTE = "/api/chatbot/support/answer"
SUPPORT_EXPORT_ROUTE = "/api/chatbot/support/export"
HANDOFF_START_ROUTE = "/api/chatbot/handoff/start"
HANDOFF_FRAME_ROUTE = "/api/chatbot/handoff/frame"
HANDOFF_INPUT_ROUTE = "/api/chatbot/handoff/input"
HANDOFF_END_ROUTE = "/api/chatbot/handoff/end"
HANDOFF_PREVIEW_ROUTE = "/api/chatbot/handoff/preview"
#: How long the hand-off stays on offer (backend/jarvis_handoff_mode.py; the
#: owner's decision of 2026-10-08): the setting BOTH apps show. Deliberately
#: NOT under "/api/chatbot/handoff/" - the desktop names none of the hand-off's
#: own picture or input routes, and tests/handoff.mjs checks that it never
#: does, because it has the real window and pictures nothing.
HANDOFF_MODE_ROUTE = "/api/chatbot/handoff_mode"
#: What a captcha does about its browser window (backend/jarvis_handoff_front.py;
#: the owner's decision of 2026-10-09): the setting BOTH apps show. A sibling of
#: HANDOFF_MODE_ROUTE above, and deliberately NOT under "/api/chatbot/handoff/"
#: for the same reason - the desktop names none of the hand-off's own picture or
#: input routes (tests/handoff.mjs checks), because it has the real window and
#: pictures nothing.
HANDOFF_FRONT_ROUTE = "/api/chatbot/handoff_front"
HANDOFF_POST_ROUTES = (HANDOFF_START_ROUTE, HANDOFF_INPUT_ROUTE, HANDOFF_END_ROUTE)
POST_ROUTES = (START_ROUTE, STOP_ROUTE, LIMITS_ROUTE, COMPARE_START_ROUTE, COMPARE_STOP_ROUTE,
               SUPPORT_START_ROUTE, SUPPORT_STOP_ROUTE, SUPPORT_TAKEOVER_ROUTE,
               SUPPORT_ANSWER_ROUTE, HANDOFF_MODE_ROUTE,
               HANDOFF_FRONT_ROUTE) + HANDOFF_POST_ROUTES
GET_ROUTES = (STATUS_ROUTE, SUPPORT_EXPORT_ROUTE, HANDOFF_FRAME_ROUTE, HANDOFF_MODE_ROUTE,
              HANDOFF_FRONT_ROUTE, HANDOFF_PREVIEW_ROUTE)
SUPPORT_BUSY = "A customer-support chat is still going - stop it or let it finish first."

#: What a conversation id looks like (jarvis_chatbot._new_id).
_ID = re.compile(r"^chat_[0-9a-f]{12}$")
#: What a comparison's id looks like (jarvis_chatbot_compare._new_id).
_CMP_ID = re.compile(r"^cmp_[0-9a-f]{12}$")

#: The sentences both apps show, word for word (tools/gen_chatbot_cases.py).
WORDS = {
    "title": "Talk to a chatbot for me",
    "detail": ("Jarvis asks an AI chatbot about something for you, and writes its own "
               "follow-up questions on this PC, within limits you set. One approval card "
               "covers the whole conversation. While it does this, Jarvis knows only your "
               "goal - not your memory, email, calendar, notes or files."),
    "chatbot_label": "Chatbot",
    "goal_label": "What should Jarvis find out?",
    "goal_note": "These words will be sent to the chatbot exactly as you type them.",
    "messages_label": "Most messages",
    "minutes_label": "Most minutes",
    "never_label": "Words it must never send (optional, separated by commas)",
    "start": "Start",
    "start_note": "Nothing is sent until you approve the card.",
    "pause": "Pause",
    "resume": "Resume",
    "stop": "Stop",
    "change_limits": "Change limits",
    "limits_note": "A change to the limits needs a new approval card.",
    "transcript_title": "The conversation",
    "outside_note": ("The chatbot's words are outside text: shown here, never learned from, "
                     "never read aloud."),
    "summary_title": "What Jarvis found",
    # Since the chat audit (2026-09-28) a finished conversation is kept in
    # the encrypted History (jarvis_chat_log.record_chatbot) - when history is
    # on and the PC could write it. The apps no longer promise it: they say
    # what the PC said (`history`, below; the second chat audit, phone B4).
    "summary_note": ("Written on this PC from the chatbot's words, so it is outside text too."),
    "history_kept": "Kept in your encrypted chat history on the PC.",
    "history_not_kept": "Not kept in your chat history: {why}",
    "history_open": "Open in History",
    "history_open_title": "Read it, or delete it, in History.",
    "claim_sourced": "it gave a source (not checked by Jarvis)",
    "claim_unsourced": "no source given",
    "open_title": "Still open",
    "question_title": "The chatbot asked about you",
    "question_note": ("Jarvis never answers questions about you. It is shown here for you to "
                      "decide."),
    "none_built": ("No chatbot can be reached from this PC yet. The line beside each one "
                   "says what is missing. Start waits until one can."),
    "sign_in_pc": ("Signing in to the chatbot's account happens on the PC only, in the "
                   "browser window Jarvis uses."),
    "missing": ("Your PC's Jarvis cannot talk to chatbots yet - run apply-patches.ps1 on "
                "the PC."),
    "gone": ("That conversation is no longer in memory: Jarvis on the PC restarted. If chat "
             "history is on, a conversation that finished is in History."),
    "hidden": ("The goal and the conversation are hidden until you confirm it is you."),
    "version": "Version",
    "notify_running": "Talking to {name}, {used} of {max}",
    "notify_waiting": "Waiting for your yes to talk to {name}",
    "notify_paused": "Paused: talking to {name}, {used} of {max}",
    "notify_locked": "Jarvis is talking to a chatbot for you.",
    # "Ask several and compare" (jarvis_chatbot_compare.py).
    "compare_toggle": "Ask several and compare",
    "compare_detail": ("Jarvis asks two or more chatbots the same goal, one after another, each "
                       "in its own conversation under the same limits. One approval card lists "
                       "every chatbot it will ask. At the end, one summary shows where they "
                       "agree, where they disagree, and the sources each gave."),
    "compare_pick": "Chatbots to ask (pick {min} to {max})",
    "compare_limits_note": "Most messages and most minutes apply to each chatbot on its own.",
    "compare_title": "Comparing chatbots",
    "compare_summary_title": "Where they agree and disagree",
    "compare_summary_note": ("Written on this PC from the chatbots' words, so it is outside "
                             "text too."),
    "agree_title": "They agree",
    "disagree_title": "They disagree",
    "sources_title": "Sources each gave (not checked by Jarvis)",
    "dropped_title": "Dropped out",
    "conversations_title": "Each conversation",
    "compare_too_few": "Pick at least {min} chatbots to compare.",
    "compare_too_many": "Pick at most {max} chatbots in this version.",
    "compare_not_enough": ("Fewer than two chatbots can be reached from this PC, so there is "
                           "nothing to compare yet."),
    "compare_gone": ("That comparison is no longer in memory: Jarvis on the PC restarted. If "
                     "chat history is on, a comparison that finished is in History."),
    "notify_compare_running": "Comparing {count} chatbots: asking {name}, {at} of {count}",
    "notify_compare_waiting": "Waiting for your yes to ask {count} chatbots",
    "notify_compare_paused": "Paused: comparing {count} chatbots",
    "member_waiting": "Waiting its turn.",
    # The chooser, grouped by how each chatbot is reached (`kind` in
    # jarvis_chatbot.choices()), in this order, in both apps.
    "kind_website": "Websites (a browser window on the PC)",
    "kind_api": "With a key (each message costs a little)",
    "kind_local": "On this PC",
    # What an API (or local) conversation has used so far (`usage` on the
    # session); {requests} is "3 requests" / "1 request", {tokens} is
    # grouped with commas ("4,210"). ", model {model}" is left out when the
    # PC names no model, and ", about {cost}" when it sends no `cost` (the
    # PC writes it: "$0.03", an estimate - jarvis_chatbot_api.dollars).
    "usage_line": ("Used so far: {requests}, {tokens} word-pieces (tokens), model {model}, "
                   "about {cost}"),
    # An API service's monthly money limit (`money` on each chatbot in the
    # list; jarvis_chatbot_api.MONEY_LEFT, word for word - the card says the
    # same). {left}, {limit} are the PC's own "$4.02"; {company} "OpenAI".
    "money_left": ("About {left} of {limit} left this month for {company} (prices are "
                   "estimates you can correct on the PC)."),
    "money_pc_only": ("Each service with a key needs a monthly money limit before Jarvis uses "
                      "it. You can raise one here with your fingerprint or PIN; lowering one, "
                      "removing one and correcting a price change at once, with no card. The "
                      "amounts are estimates."),
    # Under a chatbot's answer that the money limit's answer-length cap cut
    # short (`cut_off: true` on that transcript entry;
    # jarvis_chatbot_api.CUT_OFF, word for word).
    "cut_off": ("Jarvis asked for a short answer so it stays within your limit; the rest was "
                "cut off."),
}

#: The states in which a conversation is still going (jarvis_chatbot._live).
LIVE = ("asking", "approved", "running", "paused")

_LOCK = threading.Lock()
#: session id -> {"waiting": bool, "said": str}: the last limits change.
_LIMITS: dict = {}

#: A paused conversation that jarvis_task_control no longer holds (Stop on the
#: task, or its hour ran out) can never be resumed. jarvis_chatbot ends one
#: only when a NEW conversation is planned, so until then both apps showed
#: "Paused" and a Resume that could only fail, the phone kept its
#: notification up, and a chatbot window would stay open. Each read ends one
#: here - after this many seconds, because a conversation that has just
#: paused is handed to jarvis_task_control a moment AFTER its state says
#: paused, and must not be ended in that gap.
UNHELD_GRACE = 10.0
#: session id -> when a read first saw it paused and not held.
_UNHELD: dict = {}
_now = time.monotonic


def _sentence(text: str) -> str:
    """The core's reasons are lower-case fragments ("the goal cannot be
    sent: ..."); an app shows a sentence."""
    t = " ".join(str(text or "").split())
    if not t:
        return t
    t = t[0].upper() + t[1:]
    return t if t.endswith((".", "!", "?")) else t + "."


def _valid_id(value) -> Optional[str]:
    v = str(value or "")
    return v if _ID.match(v) else None


def _limits_view(session_id: str) -> dict:
    with _LOCK:
        got = dict(_LIMITS.get(session_id) or {})
    return {"waiting": bool(got.get("waiting")), "said": str(got.get("said") or "")}


def _end_forgotten(deps) -> None:
    """End a paused conversation jarvis_task_control has let go of (see
    UNHELD_GRACE). Stopping only ever makes Jarvis do less."""
    try:
        import jarvis_task_control as tc
        p = tc.paused()
    except Exception:
        return
    held = str(p.get("id")) if isinstance(p, dict) else ""
    with CB._LOCK:
        paused = [s for s in CB._SESSIONS.values() if s.state == "paused" and s.task_id]
    now = _now()
    seen = set()
    for s in paused:
        if s.task_id == held:
            continue
        seen.add(s.id)
        with _LOCK:
            first = _UNHELD.setdefault(s.id, now)
        if now - first >= UNHELD_GRACE:
            try:
                CB._end_now(s, "stopped", "The paused conversation was stopped: it could no "
                                          "longer be resumed.", deps or CB.DEPS)
            except Exception:
                pass
    with _LOCK:
        for k in [k for k in _UNHELD if k not in seen]:
            _UNHELD.pop(k, None)


def handle_get(query: str = "", *, deps=None) -> tuple:
    """GET /api/chatbot/status. A read: no card; the one thing it may change
    is ending a paused conversation (or comparison) that can no longer be
    resumed."""
    _end_forgotten(deps)
    CMP.sweep_forgotten(deps, grace=UNHELD_GRACE, now=_now)
    q = parse_qs(str(query or ""))
    raw = (q.get("id") or [""])[0]
    sid = ""
    if raw:
        sid = _valid_id(raw) or ""
        if not sid:
            return 400, {"error": "that is not a conversation id"}
    raw_cmp = (q.get("compare") or [""])[0]
    cid = ""
    if raw_cmp:
        cid = raw_cmp if _CMP_ID.match(raw_cmp) else ""
        if not cid:
            return 400, {"error": "that is not a comparison id"}
    out = CB.view(sid, deps=deps)
    out["routed"] = True
    out["available"] = True
    if isinstance(out.get("tier"), dict):
        out["tier"]["compare_min"] = CMP.MIN_AIS
        out["tier"]["compare_max"] = CMP.max_ais(out["tier"].get("id", ""))
    out["compare"] = CMP.view(cid)
    raw_sup = (q.get("support") or [""])[0]
    if raw_sup and not SUP.valid_id(raw_sup):
        return 400, {"error": "that is not a support chat id"}
    SUP.sweep_forgotten(deps, grace=UNHELD_GRACE, now=_now)
    out["support"] = SUP.view(raw_sup)
    out["companies"] = SUP.companies()
    out["support_tier"] = SUP.tier_view(deps)
    # "Solve it here": is a page waiting for the owner? Never a picture.
    out["handoff"] = HO.offer()
    s = out.get("session")
    out["limits"] = _limits_view(s["id"]) if isinstance(s, dict) else {"waiting": False,
                                                                         "said": ""}
    return 200, out


def _live_session() -> Optional[dict]:
    got = CB.view("").get("session")
    return got if isinstance(got, dict) and got.get("state") in LIVE else None


#: A conversation that added up the owner's bank spending (my_spending) is
#: money-sensitive: nothing is started from it (docs/ARCHITECTURE.md section 5).
MONEY_CHAT_REFUSED = ("That conversation looked at your bank spending, and money details are "
                      "never sent to a chatbot. Start it from a new conversation.")


def _money_conversation(cid) -> bool:
    try:
        import jarvis_chat_log
        return bool(jarvis_chat_log.conversation_money(cid))
    except Exception:
        return False


def _start(body: dict, deps, wait: bool) -> tuple:
    if body.get("conversation_id") and _money_conversation(body.get("conversation_id")):
        return 409, {"ok": False, "error": MONEY_CHAT_REFUSED}
    why = CB.tier_problem(deps)
    if why:
        return 409, {"ok": False, "error": _sentence(why)}
    live = _live_session()
    if live:
        return 409, {"ok": False, "session": live["id"],
                     "error": "Another chatbot conversation is still running or paused - "
                              "stop it or let it finish first."}
    if CMP.live():
        return 409, {"ok": False, "error": "A comparison of several chatbots is still running "
                                           "or paused - stop it or let it finish first."}
    if SUP.live():
        return 409, {"ok": False, "error": SUPPORT_BUSY}
    s = CB.plan(body.get("chatbot"), body.get("goal"),
                max_turns=body.get("max_messages"), max_minutes=body.get("max_minutes"),
                never_send=body.get("never_send"), deps=deps)
    code, out = CB.start(s, deps=deps, wait=wait)
    if "error" in out:
        out["error"] = _sentence(out["error"])
    return code, out


def _stop(body: dict, deps) -> tuple:
    sid = _valid_id(body.get("id"))
    if not sid:
        return 400, {"ok": False, "error": "Say which conversation to stop."}
    c = CMP.of_session(sid)
    if c is not None:
        # One of a comparison's conversations: Stop means the whole
        # comparison (the phone's ongoing notification carries this id).
        code, out = CMP.stop(c.id, deps=deps)
    else:
        code, out = CB.stop(sid, deps=deps)
    if "error" in out:
        out["error"] = _sentence(out["error"])
    return code, out


def _limits(body: dict, deps, spawn: Callable) -> tuple:
    sid = _valid_id(body.get("id"))
    if not sid:
        return 400, {"ok": False, "error": "Say which conversation's limits to change."}
    s = CB.get(sid)
    if s is None:
        return 404, {"ok": False, "error": "No such conversation."}
    if s.compare:
        return 409, {"ok": False, "error": _sentence(CB.COMPARE_LIMITS)}
    if s.state not in ("running", "paused"):
        return 409, {"ok": False, "error": "Only a running or paused conversation's limits "
                                           "can change."}
    why = CB.tier_problem(deps)
    if why:
        return 409, {"ok": False, "error": _sentence(why)}
    # The same checks change_limits() makes before its card, made here too so
    # a bad number is a 400 now rather than a message on a later read.
    lim = CB.TIER_LIMITS[s.tier.id]
    try:
        new = CB.Limits(
            CB._limit(body.get("max_messages"), s.limits.max_turns, lim["turns"][1],
                      "messages"),
            CB._limit(body.get("max_minutes"), s.limits.max_minutes, lim["minutes"][1],
                      "minutes"),
            s.limits.never_send if body.get("never_send") is None
            else CB._clean_words(body.get("never_send")))
    except ValueError as exc:
        return 400, {"ok": False, "error": _sentence(str(exc))}
    if new == s.limits:
        return 200, {"ok": True, "changed": False, "message": "Those are the limits already."}
    with _LOCK:
        if (_LIMITS.get(sid) or {}).get("waiting"):
            return 409, {"ok": False, "error": "A card for new limits is already waiting for "
                                               "your answer."}
        _LIMITS[sid] = {"waiting": True, "said": ""}

    def ask():
        said = "The limits were not changed."
        try:
            _code, out = CB.change_limits(sid, max_turns=new.max_turns,
                                          max_minutes=new.max_minutes,
                                          never_send=list(new.never_send), deps=deps)
            said = str(out.get("message") or out.get("error") or said)
        except Exception as exc:  # the card failing is a no
            said = f"The limits were not changed ({type(exc).__name__})."
        with _LOCK:
            _LIMITS[sid] = {"waiting": False, "said": _sentence(said)}

    try:
        spawn(ask)
    except Exception:
        with _LOCK:
            _LIMITS.pop(sid, None)
        raise
    return 202, {"ok": True, "asking": True, "session": sid,
                 "message": "Nothing has changed yet. An approval card shows the new limits; "
                            "they apply only if you approve it."}


def _compare_start(body: dict, deps, wait: bool) -> tuple:
    why = CB.tier_problem(deps)
    if why:
        return 409, {"ok": False, "error": _sentence(why)}
    live = _live_session()
    if live:
        return 409, {"ok": False, "session": live["id"],
                     "error": "Another chatbot conversation is still running or paused - "
                              "stop it or let it finish first."}
    if CMP.live():
        return 409, {"ok": False, "error": "Another comparison is still running or paused - "
                                           "stop it or let it finish first."}
    if SUP.live():
        return 409, {"ok": False, "error": SUPPORT_BUSY}
    c = CMP.plan(body.get("chatbots"), body.get("goal"),
                 max_turns=body.get("max_messages"), max_minutes=body.get("max_minutes"),
                 never_send=body.get("never_send"), deps=deps)
    code, out = CMP.start(c, deps=deps, wait=wait)
    if "error" in out:
        out["error"] = _sentence(out["error"])
    return code, out


def _compare_stop(body: dict, deps) -> tuple:
    cid = str(body.get("id") or "")
    if not _CMP_ID.match(cid):
        return 400, {"ok": False, "error": "Say which comparison to stop."}
    code, out = CMP.stop(cid, deps=deps)
    if "error" in out:
        out["error"] = _sentence(out["error"])
    return code, out


def _support_start(body: dict, deps, wait: bool) -> tuple:
    why = SUP.tier_problem(deps)
    if why:
        return 409, {"ok": False, "error": _sentence(why)}
    if SUP.live():
        return 409, {"ok": False, "error": "Another customer-support chat is still going - "
                                           "stop it or let it finish first."}
    if _live_session() or CMP.live():
        return 409, {"ok": False, "error": "A chatbot conversation or comparison is still "
                                           "going - stop it or let it finish first."}
    c = SUP.plan(body.get("company"), body.get("goal"), details=body.get("details"),
                 address=body.get("address"), max_messages=body.get("max_messages"),
                 max_minutes=body.get("max_minutes"),
                 max_queue_minutes=body.get("max_queue_minutes"), deps=deps)
    code, out = SUP.start(c, deps=deps, wait=wait)
    if "error" in out:
        out["error"] = _sentence(out["error"])
    return code, out


def _support_id(body: dict) -> Optional[str]:
    v = str(body.get("id") or "")
    return v if SUP.valid_id(v) else None


def _support_simple(route: str, body: dict, deps) -> tuple:
    sid = _support_id(body)
    if not sid:
        return 400, {"ok": False, "error": "Say which support chat."}
    if route == SUPPORT_STOP_ROUTE:
        code, out = SUP.stop(sid, deps=deps)
    elif route == SUPPORT_TAKEOVER_ROUTE:
        code, out = SUP.takeover(sid)
    else:
        text = body.get("text")
        if text is not None and not isinstance(text, str):
            return 400, {"ok": False, "error": "The words must be text."}
        code, out = SUP.answer(sid, body.get("offer"), str(body.get("choice") or ""),
                               text or "")
    if "error" in out:
        out["error"] = _sentence(out["error"])
    return code, out


#: The words the apps may send to mean "yes" on a boolean query flag. Kept as a
#: list rather than a truthiness test, so `?scrub=` with nothing in it is the
#: plain copy and never a surprise.
_TRUE_FLAGS = ("1", "true", "yes", "on")


def handle_export(query: str = "") -> tuple:
    """GET /api/chatbot/support/export?id= - the transcript as text. A read:
    nothing is written here (the desktop saves the file the owner picks).

    `&scrub=1` asks for the optional SCRUBBED copy: the values of the details
    the owner allowed are replaced and anything shaped like a password, key or
    one-time code is removed, because the plain file says in its own note that
    it is not encrypted. It refuses (503) rather than pass a plain file off as
    scrubbed when the scrubber is missing.
    """
    q = parse_qs(str(query or ""))
    sid = (q.get("id") or [""])[0]
    if not SUP.valid_id(sid):
        return 400, {"ok": False, "error": "Say which support chat."}
    scrub = (q.get("scrub") or [""])[0].strip().lower() in _TRUE_FLAGS
    return SUP.export(sid, scrub=scrub)


def handle_frame(query: str = "") -> tuple:
    """GET /api/chatbot/handoff/frame?h= - one picture, not kept."""
    q = parse_qs(str(query or ""))
    return HO.frame((q.get("h") or [""])[0])


def handle_preview(query: str = "") -> tuple:
    """GET /api/chatbot/handoff/preview?kind=&id= - one picture for the alert."""
    q = parse_qs(str(query or ""))
    return HO.preview((q.get("kind") or [""])[0], (q.get("id") or [""])[0])


def handle_handoff_mode(body, *, spawn: Optional[Callable] = None) -> tuple:
    """POST /api/chatbot/handoff_mode {"mode"} - the owner's choice of how long
    the hand-off stays on offer (jarvis_handoff_mode.py). "Stop early" is at
    once; "Keep offering it" raises ONE approval card and changes nothing until
    a person says yes."""
    if HM is None:
        return 503, {"ok": False,
                     "error": ("Your PC's Jarvis does not have the hand-off setting yet - run "
                               "apply-patches.ps1 on the PC.")}
    try:
        return HM.request(body.get("mode"), spawn=spawn)
    except KeyError:
        return 503, {"ok": False,
                     "error": ("This PC's hand-off setting is older than this app - run "
                               "apply-patches.ps1 on the PC.")}


def handle_handoff_mode_get() -> tuple:
    """GET /api/chatbot/handoff_mode - the choice, its two names and every word
    both apps show. A read: never held on a stale link, no card."""
    if HM is None:
        return 503, {"ok": False,
                     "error": ("Your PC's Jarvis does not have the hand-off setting yet - run "
                               "apply-patches.ps1 on the PC.")}
    return 200, HM.view()


def handle_handoff_front(body, *, spawn: Optional[Callable] = None) -> tuple:
    """POST /api/chatbot/handoff_front {"mode"} - what a captcha does about its
    browser window (jarvis_handoff_front.py). "Leave it where it is" is at
    once; "Bring it to the front" raises ONE approval card and changes nothing
    until a person says yes."""
    if HF is None:
        return 503, {"ok": False,
                     "error": ("Your PC's Jarvis does not have the captcha window setting yet - "
                               "run apply-patches.ps1 on the PC.")}
    try:
        return HF.request(body.get("mode"), spawn=spawn)
    except KeyError:
        return 503, {"ok": False,
                     "error": ("This PC's captcha window setting is older than this app - run "
                               "apply-patches.ps1 on the PC.")}


def handle_handoff_front_get() -> tuple:
    """GET /api/chatbot/handoff_front - the choice, its two names and every word
    both apps show. A read: never held on a stale link, no card."""
    if HF is None:
        return 503, {"ok": False,
                     "error": ("Your PC's Jarvis does not have the captcha window setting yet - "
                               "run apply-patches.ps1 on the PC.")}
    return 200, HF.view()


def _handoff(route: str, body: dict) -> tuple:
    if route == HANDOFF_START_ROUTE:
        return HO.start(body.get("kind"), body.get("id"))
    if route == HANDOFF_INPUT_ROUTE:
        return HO.send_input(body.get("h"), body)
    return HO.end(body.get("h"))


def _thread(fn: Callable) -> None:
    threading.Thread(target=fn, name="jarvis-chatbot-limits", daemon=True).start()


def handle_post(route: str, body, *, deps=None, spawn: Optional[Callable] = None,
                wait: bool = False) -> tuple:
    """Everything the POST routes do. Returns (http status, body).
    `wait` and `spawn` are for the tests: the route itself asks the card on
    a background thread, because the gate waits for the owner."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "Need a JSON object."}
    if route == START_ROUTE:
        return _start(body, deps, wait)
    if route == STOP_ROUTE:
        return _stop(body, deps)
    if route == LIMITS_ROUTE:
        return _limits(body, deps, spawn or _thread)
    if route == COMPARE_START_ROUTE:
        return _compare_start(body, deps, wait)
    if route == COMPARE_STOP_ROUTE:
        return _compare_stop(body, deps)
    if route == SUPPORT_START_ROUTE:
        return _support_start(body, deps, wait)
    if route in (SUPPORT_STOP_ROUTE, SUPPORT_TAKEOVER_ROUTE, SUPPORT_ANSWER_ROUTE):
        return _support_simple(route, body, deps)
    if route in HANDOFF_POST_ROUTES:
        return _handoff(route, body)
    if route == HANDOFF_MODE_ROUTE:
        return handle_handoff_mode(body, spawn=spawn or _thread)
    if route == HANDOFF_FRONT_ROUTE:
        return handle_handoff_front(body, spawn=spawn or _thread)
    return 404, {"ok": False, "error": "no such route"}


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET` and `do_POST` so the chatbot routes are
    answered here, after the server's own origin and token checks. Every
    other request goes straight to the original."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    # Both apps can reach a conversation from here on: "What Jarvis can
    # reach" (jarvis_reach._chatbot_status) reads this, and without it
    # showed every chatbot way out as Off.
    CB.ROUTED = True
    if getattr(post0, "_jarvis_chatbot", False):
        return "  chatbot    Talk to a chatbot for me (already on)"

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
        if route not in GET_ROUTES:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            if route == SUPPORT_EXPORT_ROUTE:
                code, out = handle_export(parsed.query)
            elif route == HANDOFF_FRAME_ROUTE:
                code, out = handle_frame(parsed.query)
            elif route == HANDOFF_PREVIEW_ROUTE:
                code, out = handle_preview(parsed.query)
            elif route == HANDOFF_MODE_ROUTE:
                code, out = handle_handoff_mode_get()
            elif route == HANDOFF_FRONT_ROUTE:
                code, out = handle_handoff_front_get()
            else:
                code, out = handle_get(parsed.query)
        except Exception as exc:
            code, out = 503, {"available": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route not in POST_ROUTES:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception as exc:
            return self._send(400, {"ok": False, "error": type(exc).__name__})
        try:
            code, out = handle_post(route, body)
        except Exception as exc:
            code, out = 503, {"available": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_chatbot = True
    do_POST._jarvis_chatbot = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    built = [c["name"] for c in CB.choices() if c.get("built")]
    return ("  chatbot    Talk to a chatbot for me: "
            + (", ".join(built) if built else "no chatbot built yet"))


def _reset_for_tests() -> None:
    with _LOCK:
        _LIMITS.clear()
        _UNHELD.clear()
    CMP._reset_for_tests()
    SUP._reset_for_tests()
    HO._reset_for_tests()
