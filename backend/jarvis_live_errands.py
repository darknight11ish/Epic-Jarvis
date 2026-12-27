"""jarvis_live_errands.py - Live errands: a job asked for in Atlas Live that
keeps running after the owner stops talking, with a clear status.

NEW MODULE, shipped whole (apply-patches.ps1 copies it beside jarvis_live.py).
No patch: `jarvis_live.install` already owns POST /api/voice/live, and the few
`do` values below are answered there, before the session's own handler.

WHY THIS EXISTS (the owner's pick of 2026-12-19, item 4 of "build all 5"):
"Errands that keep running: ask during Live, and the job carries on after you
stop talking, with a clear 'listening / working / waiting for you' status like
the big assistants show." Until now a Live question held the microphone shut
until its answer was spoken (live-rules.js `liveListen`: no clip while
"answering"), the phone's stream gave up on an answer after 180 seconds, and an
answer still running when Live ended was spoken to nobody.

IN PLAIN WORDS, WHAT HAPPENS
  * In Live the owner says a job with an errand phrase: "in the background,
    research the best budget 4K monitors", "errand: find me three Saturday
    dentists", "compare these two phones and tell me when you're done".
    The phrase is found by PLAIN CODE here (`match`), never by a model, and
    only on a Live clip that already passed the owner check.
  * Atlas says one fixed line ("On it. I'll keep working on that...") and
    Live LISTENS AGAIN at once - the errand does not hold the microphone.
  * The PC runs the question as an ordinary chat turn on ITSELF: the same
    `/api/chat` route both apps use, over 127.0.0.1, with the app's own
    token from the request that started it (never stored, never logged).
    So every tool it uses goes through the ONE approval gate exactly as a
    typed question's would, every card is decided by tapping only, and the
    turn is kept in History in the Live session's own chat.
  * It keeps running when Live ends (the owner said "that's all", 90 quiet
    seconds, End Live). Nothing about it is tied to the session.
  * Its status is one of three, read by both apps from GET /api/voice/live
    (`errands`): WORKING, WAITING FOR YOU (a card raised since it started is
    waiting - Live itself pauses for that card as it always has), or READY
    (finished, not yet given to the owner). `work()` below is the one rule
    for the words both apps show; tools/gen_live_errand_cases.py writes it
    into the shared table both apps are tested against.
  * When it ends the PC publishes ONE `live_errand` event: id, state and the
    device it was asked on - never the question, never the answer. The app
    that asked fetches the answer (`errand_answer`), puts it in its chat,
    says it when Live is still on there, and otherwise shows a notification.

WHAT THIS IS NOT
  * Not a second gate, a second scheduler or a second queue. It approves
    nothing and widens nothing; it is a thread waiting on the chat route.
    Long Fuse (jarvis_jobs.py) stays the place for work that must outlive a
    restart: its capabilities are frozen at creation and it ticks on the
    heartbeat, which is the opposite of a question the owner is waiting on.
  * Not durable. Errands live in this process's memory: a backend restart
    forgets them, and the chat route's own turn - not this module - is what
    History keeps (KEPT_WORDS, for the docs).
  * Not a model tool. A model cannot start, stop or read an errand.

LIMITS: at most MAX_WORKING at once, each given up after DEADLINE_S, the
question capped at MAX_QUESTION_CHARS, the answer kept for KEEP_S.
"""

from __future__ import annotations

import http.client
import json
import re
import threading
import time
import uuid
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:                                            # noqa: BLE001
    fw = None


# --------------------------------------------------------------------------
#   The numbers
# --------------------------------------------------------------------------

#: How many errands may run at once. The PC's model answers one call at a
#: time, so a third would only queue behind the two - and each one also makes
#: the owner's next Live question wait its turn (said in the docs).
MAX_WORKING = 2
#: The longest one errand may run before it is given up as failed. A chat turn
#: has a hard ceiling of seven model requests (jarvis_agent.py), so ten
#: minutes covers a cold model load plus a full tool-using turn.
DEADLINE_S = 600.0
#: How long one read from the loopback chat may sit still. The route sends a
#: keep-alive line every few seconds while the model works.
READ_TIMEOUT_S = 60.0
#: A finished errand is kept this long (memory only) for the app to fetch.
KEEP_S = 3600.0
#: At most this many finished errands are kept; the oldest go first.
KEEP_MAX = 12
MAX_QUESTION_CHARS = 2000
MAX_ANSWER_CHARS = 20000
#: A card counts as this errand's when it was raised at most this long before
#: the errand started (clocks on one PC; the slack covers a rounding second).
CARD_SLACK_S = 2.0
#: The event every app hears when an errand starts or ends.
EVENT = "live_errand"
DEVICES = ("phone", "desktop")

#: Errand states. WAITING is never stored: it is WORKING while a card raised
#: since the errand started waits for the owner's tap.
WORKING = "working"
WAITING = "waiting"
DONE = "done"
FAILED = "failed"
STOPPED = "stopped"
ENDED = (DONE, FAILED, STOPPED)

#: The `do` values POST /api/voice/live answers here (jarvis_live.install).
DOS = ("errand", "errand_answer", "errand_heard", "errand_stop")


# --------------------------------------------------------------------------
#   Fixed words. Nothing heard is ever put in one of these.
# --------------------------------------------------------------------------

#: What Atlas SAYS. The apps say these as they are.
SAY = {
    "started": "On it. I'll keep working on that while we talk, and tell you when it's done.",
    "busy": "I'm already working on two errands. Ask again when one of them is done.",
    "not_live": "Errands start from Atlas Live. Start Live and ask again.",
    "empty": "Tell me what the errand is, too.",
    "done": "Your errand is done. The answer is in the chat.",
    "failed": "Sorry, your errand didn't finish. Try asking again.",
    "stopped": "Okay, I stopped that errand.",
    "gone": "That errand isn't here any more.",
    # Slow Live answers (2026-12-26, see `slow_step`).
    "slow_ask": ("This is taking a while. Should I keep working on it in the "
                 "background while we talk?"),
    "slow_moved": ("This is taking a while, so I'll keep working on it in the "
                   "background and tell you when it's done."),
    "slow_wait": "Okay, I'll keep working on it here.",
}

#: What the apps SHOW as the status line (see `work`).
SEEN = {
    "listening": "Listening",
    "working_one": "Listening - working on 1 errand",
    "working_many": "Listening - working on {n} errands",
    "waiting": "Waiting for you: an errand needs your tap on its card",
    "waiting_card": "Waiting for you: tap the card",
    "ready": "Your errand is done - the answer is in the chat",
    "after_one": "Atlas is still working on 1 errand from Live",
    "after_many": "Atlas is still working on {n} errands from Live",
    "after_waiting": "An errand from Live is waiting for your tap on its card",
}

#: The button both apps show beside a working errand.
STOP_BUTTON = "Stop errand"

#: What the finished errand's notification says (the app's own toast/notice).
#: Never the answer: a notification can be read over a shoulder.
NOTICE = {
    "title": "Atlas",
    "done": "Your errand from Live is done. The answer is in your chat.",
    "failed": "Your errand from Live didn't finish.",
    "locked_done": "An errand finished.",
    "locked_failed": "An errand stopped.",
}

#: Said in the docs: what is and is not kept.
KEPT_WORDS = ("Errands are kept in the PC's memory only: a restart forgets them. The "
              "question and answer are kept in History like any other chat turn.")


# --------------------------------------------------------------------------
#   The errand phrase - plain code, never a model
# --------------------------------------------------------------------------
#
# An errand is asked for in so many words. Leading phrases are unambiguous
# ("in the background, ..."). A TRAILING "in the background" is not: "what's
# that noise in the background" is a question about a noise. So a trailing
# phrase counts only after a job verb at the start (`_JOB_VERB`), and the
# trailing "tell me when you're done" family counts after any words, because
# nobody says it about a question answered at once.

_FILLER = r"(?:hey|hi|ok|okay|so|alright|all right|um|uh|please|atlas|jarvis|and)"
_LEAD_FILLER = re.compile(rf"^(?:{_FILLER}\b[\s,.:;!-]*)+", re.IGNORECASE)

_LEADING = re.compile(
    r"^(?:"
    r"in the background(?: please)?|"
    r"as an? (?:background )?(?:errand|job|task)|"
    r"(?:run|do|start|here'?s|got) an errand(?: for me)?|"
    r"errand(?: for you)?|"
    r"keep working on (?:this|that|it)|"
    r"while we (?:keep )?talk(?:ing)?|"
    r"take your time(?: and| to| on this| on it)?"
    r")\b[\s,.:;!-]*", re.IGNORECASE)

_TRAILING_ANY = re.compile(
    r"[\s,;.-]*(?:and )?(?:"
    r"(?:tell|let) me (?:know )?when (?:you'?re|you are|it'?s|it is|you'?ve|you have) "
    r"(?:done|finished|ready|got (?:it|something))|"
    r"get back to me(?: when (?:you'?re|you are|it'?s|it is) (?:done|ready|finished))?|"
    r"as an? (?:background )?(?:errand|job|task)|"
    r"while we (?:keep )?talk(?:ing)?"
    r")[\s.!?]*$", re.IGNORECASE)

_TRAILING_BACKGROUND = re.compile(
    r"[\s,;.-]*(?:in the background|on the side)(?: please)?[\s.!?]*$", re.IGNORECASE)

_JOB_VERB = re.compile(
    r"^(?:please\s+)?(?:research|find|look (?:up|into)|look for|search(?: for)?|check|"
    r"compare|work out|figure out|find out|plan|draft|write|summari[sz]e|go through|"
    r"read|sort out|put together|make (?:me )?a list|list|get me|dig into|review|"
    r"track down|price|work on)\b", re.IGNORECASE)

_TIDY_END = re.compile(r"[\s,;:-]+$")


def match(text) -> Optional[str]:
    """The job, when `text` asks for an errand in so many words; else None.

    The phrase itself is taken off and the job keeps the owner's own words:
    "In the background, research budget 4K monitors." -> "research budget 4K
    monitors." Fewer than three words left is not a job ("in the background,
    please" is None) - `SAY["empty"]` is for the route, not for this test.
    """
    raw = " ".join(str(text or "").replace("’", "'").split())
    if not raw:
        return None
    body = _LEAD_FILLER.sub("", raw)
    job = None
    lead = _LEADING.match(body)
    if lead:
        job = body[lead.end():]
        # "In the background, ... and tell me when you're done" - both.
        job = _TRAILING_ANY.sub("", job)
    else:
        tail = _TRAILING_ANY.search(body)
        if tail and tail.start() > 0:
            job = body[:tail.start()]
        else:
            tail = _TRAILING_BACKGROUND.search(body)
            if tail and tail.start() > 0 and _JOB_VERB.match(body):
                job = body[:tail.start()]
    if job is None:
        return None
    job = _TIDY_END.sub("", job.strip())
    if len(job.split()) < 3:
        return None
    return job[:1].upper() + job[1:]


# --------------------------------------------------------------------------
#   The status words - the ONE rule both apps follow
# --------------------------------------------------------------------------

def _count(summary, key: str) -> int:
    v = summary.get(key) if isinstance(summary, dict) else None
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else 0


def work(status, me: str, *, thinking: bool = False, card_shown: bool = False) -> dict:
    """The "listening / working / waiting for you" line on device `me`.

    `status` is GET /api/voice/live (its `errands` is `Errands.summary()`).
    Answers {"state", "words", "stop"}: state is "", "listening",
    "working", "waiting" or "ready"; `stop` says whether a Stop errand button
    belongs beside it. The desktop (live-rules.js `liveWork`) and the phone
    (LiveRules.work) are held to this by the shared table.

    Only what the sign does not already say: a Live sign that shows a pause,
    a card, the mute, "Heard you - thinking" and so on keeps showing it, and
    this line is the one shown when that sign has nothing else to say.
    """
    s = status if isinstance(status, dict) else {}
    e = s.get("errands") if isinstance(s.get("errands"), dict) else {}
    working = _count(e, "working")
    waiting = _count(e, "waiting")
    ready = _count(e, "ready")
    on_here = s.get("on") is True and s.get("device") == me
    none = {"state": "", "words": "", "stop": False}
    if not on_here:
        # Live is off here (ended, never started, or on the other device):
        # an errand still running says so; nothing else is said.
        if waiting:
            return {"state": WAITING, "words": SEEN["after_waiting"], "stop": True}
        if working:
            key = "after_one" if working == 1 else "after_many"
            return {"state": WORKING, "words": SEEN[key].format(n=working), "stop": True}
        return none
    if waiting:
        return {"state": WAITING, "words": SEEN["waiting"], "stop": True}
    if card_shown:
        return {"state": WAITING, "words": SEEN["waiting_card"], "stop": False}
    if thinking:
        # The sign already says "Heard you - thinking": this adds nothing.
        return {"state": WORKING, "words": "", "stop": False}
    if working:
        key = "working_one" if working == 1 else "working_many"
        return {"state": WORKING, "words": SEEN[key].format(n=working), "stop": True}
    if ready:
        return {"state": "ready", "words": SEEN["ready"], "stop": False}
    return {"state": "listening", "words": SEEN["listening"], "stop": False}


# --------------------------------------------------------------------------
#   Running one errand: the PC's own chat route, over 127.0.0.1
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
#   Slow Live answers (the owner's pick of 2026-12-26)
# --------------------------------------------------------------------------
#
# "All of them should be built with ask me as the default": jarvis_live_cloud's
# `slow` setting, changeable in Settings and by telling Atlas (the settings
# registry's `live_slow_answers`):
#
#   said      only "in the background, ..." starts an errand (as before);
#   ask       after SLOW_SECONDS with no words of the answer yet, Atlas asks
#             SAY["slow_ask"]; a yes (`slow_reply`) moves it, a no waits on;
#   hand_off  after SLOW_SECONDS Atlas says SAY["slow_moved"] and moves it.
#
# Moving it is the app's: it stops waiting for the answer it asked for (the PC
# stops making it when the app lets go) and starts an errand with the SAME
# question, so the answer starts again on the PC as an errand. A card waiting
# on the owner is not slowness (the answer is waiting on them), and a full
# errand list moves nothing. Both apps follow these two functions, held to
# live-errand-cases.json.

SLOW_SECONDS = 10
SLOW_CHOICES = ("said", "ask", "hand_off")
SLOW_DEFAULT = "ask"

#: What `slow_step` answers.
SLOW_NONE = "none"
SLOW_ASK = "ask"
SLOW_MOVE = "hand_off"

_SLOW_FILLER = re.compile(rf"^(?:{_FILLER}\b[\s,.:;!-]*)+", re.IGNORECASE)
_SLOW_YES = re.compile(
    r"^(?:yes|yeah|yep|yup|sure|ok|okay|please|go ahead|do it|do that|"
    r"please do|yes please|sure thing|sounds good|that's fine|that is fine|"
    r"background|in the background|the background|keep going|carry on|"
    r"keep working|keep working on it|move it|hand it off|do it in the background|"
    r"yes in the background|yes do it in the background|yes keep going|"
    r"yes please do|yeah go ahead|yes go ahead|okay go ahead|ok go ahead)$")
_SLOW_NO = re.compile(
    r"^(?:no|nope|nah|no thanks|no thank you|wait|i'll wait|i will wait|"
    r"wait here|stay|stay here|keep it here|not now|no i'll wait|no wait|"
    r"no keep it here|i can wait|no i can wait)$")


def slow_step(choice, waited_s, *, words_came: bool = False, offered: bool = False,
              card_shown: bool = False, working: int = 0) -> str:
    """What to do about a Live answer still not started after `waited_s`
    seconds: SLOW_NONE, SLOW_ASK (say SAY["slow_ask"] once) or SLOW_MOVE (say
    SAY["slow_moved"] and move it). An unknown choice is the default."""
    choice = choice if choice in SLOW_CHOICES else SLOW_DEFAULT
    try:
        waited = float(waited_s)
    except (TypeError, ValueError):
        return SLOW_NONE
    if (choice == "said" or words_came or offered or card_shown
            or waited < SLOW_SECONDS or int(working or 0) >= MAX_WORKING):
        return SLOW_NONE
    return SLOW_ASK if choice == "ask" else SLOW_MOVE


def slow_reply(text) -> Optional[str]:
    """The owner's answer to SAY["slow_ask"]: "move", "wait", or None when the
    sentence is something else (then it is an ordinary Live sentence)."""
    t = " ".join(str(text or "").lower().replace("\u2019", "'").split())
    t = re.sub(r"[.!?,;:]+", " ", t)
    t = " ".join(t.split())
    if not t or len(t.split()) > 7:
        return None
    # A bare "okay" is a yes here, so the whole sentence is tried before the
    # filler words ("okay", "so", "um", "atlas") are taken off its start.
    for cand in (t, _SLOW_FILLER.sub("", t).strip()):
        cand = re.sub(r"\s*\b(?:atlas|jarvis|please|thanks|thank you)$", "", cand).strip()
        if _SLOW_YES.match(cand):
            return "move"
        if _SLOW_NO.match(cand):
            return "wait"
    return None


def _slow_choice() -> str:
    try:
        import jarvis_live_cloud as LC                        # noqa: PLC0415
        got = LC.setting("slow")
    except Exception:                                          # noqa: BLE001
        got = SLOW_DEFAULT
    return got if got in SLOW_CHOICES else SLOW_DEFAULT


class _Failed(Exception):
    pass


def _delta(chunk: dict) -> str:
    try:
        import jarvis_live_turn
        return jarvis_live_turn._delta(chunk)
    except Exception:                                        # noqa: BLE001
        choices = chunk.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            for part in ("delta", "message"):
                box = choices[0].get(part)
                if isinstance(box, dict) and isinstance(box.get("content"), str):
                    return box["content"]
        return chunk.get("content") if isinstance(chunk.get("content"), str) else ""


def _terminal(chunk: dict) -> bool:
    if chunk.get("done") is True or chunk.get("finished") is True:
        return True
    choices = chunk.get("choices")
    return bool(isinstance(choices, list) and choices and isinstance(choices[0], dict)
                and choices[0].get("finish_reason"))


def ask_pc(question: str, *, token: str, port: int, device: str,
           conversation_id: str = "", stopped: Callable[[], bool] = lambda: False,
           deadline: float = DEADLINE_S, timeout: float = READ_TIMEOUT_S) -> str:
    """One whole answer from the PC's own `/api/chat`, or _Failed.

    The question is marked `provenance: "voice"` (the owner said it) and NOT
    `live`: an errand gets a whole written answer, not Live's short spoken
    one. It goes into the Live session's chat (`conversation_id`), so History
    keeps it there. 127.0.0.1 only - the listener that served the request.
    """
    payload = {"messages": [{"role": "user", "content": question, "provenance": "voice"}],
               "stream": True}
    if conversation_id:
        payload["conversation_id"] = conversation_id
    end_by = time.monotonic() + float(deadline)
    conn = http.client.HTTPConnection("127.0.0.1", int(port), timeout=timeout)
    pieces = []
    try:
        try:
            conn.request("POST", "/api/chat", body=json.dumps(payload).encode("utf-8"), headers={
                "Content-Type": "application/json",
                "X-Jarvis-Token": token,
                "X-Jarvis-Client": "hud",
                "X-Jarvis-Surface": device,
            })
            resp = conn.getresponse()
        except Exception as exc:                             # noqa: BLE001
            raise _Failed(type(exc).__name__)
        if resp.status != 200:
            raise _Failed(f"http {resp.status}")
        while True:
            if stopped():
                return ""
            if time.monotonic() > end_by:
                raise _Failed("deadline")
            try:
                line = resp.readline()
            except Exception as exc:                         # noqa: BLE001
                raise _Failed(type(exc).__name__)
            if not line:
                break
            line = line.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except Exception:                                # noqa: BLE001
                continue
            if not isinstance(chunk, dict):
                continue
            if chunk.get("error"):
                raise _Failed("error line")
            piece = _delta(chunk)
            if piece:
                pieces.append(piece)
            if _terminal(chunk):
                break
    finally:
        try:
            conn.close()
        except Exception:                                    # noqa: BLE001
            pass
    answer = "".join(pieces).strip()
    if not answer:
        raise _Failed("empty")
    return answer[:MAX_ANSWER_CHARS]


# --------------------------------------------------------------------------
#   The registry
# --------------------------------------------------------------------------

def _audit(event: str, detail: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:                                        # noqa: BLE001
        pass


def _default_publish(kind: str, data: dict) -> None:
    try:
        import jarvis_events
        jarvis_events.BUS.publish(kind, data)
    except Exception:                                        # noqa: BLE001
        pass


def _default_cards() -> list:
    """The waiting approval cards. RAISES when the queue cannot be read; the
    caller then claims nothing about waiting."""
    import jarvis_gate
    return list(jarvis_gate.pending() or [])


def _default_spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="live-errand", daemon=True).start()


def _created(row) -> Optional[float]:
    v = row.get("created") if isinstance(row, dict) else None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


class Errands:
    """Every errand this process knows. One lock; nothing on disk."""

    def __init__(self, *, ask: Optional[Callable] = None, cards: Optional[Callable] = None,
                 publish: Optional[Callable] = None, spawn: Optional[Callable] = None,
                 clock: Callable[[], float] = time.time):
        self.ask = ask or ask_pc
        self.cards = cards or _default_cards
        self.publish = publish or _default_publish
        self.spawn = spawn or _default_spawn
        self.clock = clock
        self._lock = threading.Lock()
        self._rows: dict = {}

    # -- reading ------------------------------------------------------------

    def _tidy(self, now: float) -> None:
        ended = [r for r in self._rows.values() if r["state"] in ENDED]
        for r in ended:
            if now - float(r["ended"] or now) > KEEP_S:
                self._rows.pop(r["id"], None)
        ended = sorted((r for r in self._rows.values() if r["state"] in ENDED),
                       key=lambda r: r["ended"] or 0)
        while len(ended) > KEEP_MAX:
            self._rows.pop(ended.pop(0)["id"], None)

    def _waiting_ids(self, rows: list) -> set:
        """The working errands a card raised since they started waits on.
        Unreadable cards: none (nothing is claimed about waiting)."""
        working = [r for r in rows if r["state"] == WORKING]
        if not working:
            return set()
        try:
            cards = self.cards()
        except Exception:                                    # noqa: BLE001
            return set()
        if isinstance(cards, bool) or not isinstance(cards, (list, tuple)):
            return set()
        stamps = [_created(c) for c in cards]
        out = set()
        for r in working:
            for t in stamps:
                if t is None or t >= r["started"] - CARD_SLACK_S:
                    out.add(r["id"])
                    break
        return out

    def summary(self) -> dict:
        """What GET /api/voice/live carries as `errands`: counts and, per
        errand, its id, state, device and age - never the question or answer.
        A card waiting makes every errand started before it WAITING: cards
        do not say whose they are, and "needs your tap" is true either way."""
        with self._lock:
            now = self.clock()
            self._tidy(now)
            rows = [dict(r) for r in self._rows.values()]
        waiting = self._waiting_ids(rows)
        items = []
        for r in sorted(rows, key=lambda r: r["started"]):
            state = WAITING if r["id"] in waiting else r["state"]
            items.append({"id": r["id"], "state": state, "device": r["device"],
                          "age_s": int(max(0, round(now - r["started"]))),
                          "heard": bool(r["heard"])})
        return {
            "working": sum(1 for i in items if i["state"] == WORKING),
            "waiting": sum(1 for i in items if i["state"] == WAITING),
            "ready": sum(1 for i in items if i["state"] == DONE and not i["heard"]),
            "items": items,
            "max": MAX_WORKING,
            "slow": _slow_choice(),
            "slow_s": SLOW_SECONDS,
        }

    # -- starting -----------------------------------------------------------

    def start(self, question, *, device: str, token: str, port: int,
              conversation_id: str = "") -> dict:
        q = " ".join(str(question or "").split())[:MAX_QUESTION_CHARS]
        device = device if device in DEVICES else ""
        if len(q.split()) < 2:
            return {"ok": False, "why": "empty", "say": SAY["empty"]}
        if not device or not token or int(port or 0) <= 0:
            return {"ok": False, "why": "bad_request", "say": SAY["failed"]}
        cid = str(conversation_id or "")[:80]
        with self._lock:
            running = sum(1 for r in self._rows.values() if r["state"] == WORKING)
            if running >= MAX_WORKING:
                return {"ok": False, "why": "busy", "say": SAY["busy"]}
            eid = uuid.uuid4().hex[:12]
            row = {"id": eid, "state": WORKING, "device": device, "question": q,
                   "conversation_id": cid, "answer": "", "started": self.clock(),
                   "ended": None, "heard": False, "stop": False}
            self._rows[eid] = row

        def stopped() -> bool:
            with self._lock:
                r = self._rows.get(eid)
                return bool(r is None or r["stop"])

        def run() -> None:
            state, answer = DONE, ""
            try:
                answer = self.ask(q, token=token, port=int(port), device=device,
                                  conversation_id=cid, stopped=stopped)
            except Exception:                                # noqa: BLE001
                state = FAILED
            self._finish(eid, state, answer)

        _audit("voice.live_errand", {"did": "start", "device": device, "chars": len(q)})
        self.publish(EVENT, {"id": eid, "state": WORKING, "device": device})
        try:
            self.spawn(run)
        except Exception:                                    # noqa: BLE001
            self._finish(eid, FAILED, "")
            return {"ok": False, "why": "no_thread", "say": SAY["failed"]}
        return {"ok": True, "id": eid, "say": SAY["started"]}

    def _finish(self, eid: str, state: str, answer: str) -> None:
        with self._lock:
            r = self._rows.get(eid)
            if r is None or r["state"] in ENDED:
                return
            if r["stop"]:
                state, answer = STOPPED, ""
            elif state == DONE and not (answer or "").strip():
                state = FAILED
            r["state"] = state
            r["answer"] = (answer or "")[:MAX_ANSWER_CHARS] if state == DONE else ""
            r["ended"] = self.clock()
            device = r["device"]
            took = int(max(0, round(r["ended"] - r["started"])))
        _audit("voice.live_errand", {"did": state, "device": device, "seconds": took})
        self.publish(EVENT, {"id": eid, "state": state, "device": device})

    # -- the app's three asks --------------------------------------------------

    def answer(self, eid) -> dict:
        """The finished answer and the question it answers, for the app that
        asked. Not marked as given - `heard` does that, once it is shown."""
        with self._lock:
            r = self._rows.get(str(eid or ""))
            if r is None:
                return {"ok": False, "why": "gone", "say": SAY["gone"]}
            out = {"ok": True, "id": r["id"], "state": r["state"], "device": r["device"],
                   "question": r["question"], "conversation_id": r["conversation_id"] or None}
            if r["state"] == DONE:
                out["text"] = r["answer"]
                out["say"] = SAY["done"]
            elif r["state"] == FAILED:
                out["say"] = SAY["failed"]
            elif r["state"] == STOPPED:
                out["say"] = SAY["stopped"]
            return out

    def heard(self, eid) -> dict:
        with self._lock:
            r = self._rows.get(str(eid or ""))
            if r is None:
                return {"ok": False, "why": "gone"}
            r["heard"] = True
            return {"ok": True, "id": r["id"]}

    def stop(self, eid=None) -> dict:
        """Stop one errand (or, with no id, every working one). The PC stops
        WAITING for it and drops its answer. A tool step it had already
        started on the PC may still finish - said in the docs, never hidden.
        Stopping is the safe direction, so it raises no card."""
        stopped = []
        with self._lock:
            for r in self._rows.values():
                if r["state"] == WORKING and (eid is None or r["id"] == str(eid)):
                    r["stop"] = True
                    stopped.append(r["id"])
        for sid in stopped:
            self._finish(sid, STOPPED, "")
        if eid is not None and not stopped:
            return {"ok": False, "why": "gone", "say": SAY["gone"]}
        return {"ok": True, "stopped": stopped, "say": SAY["stopped"] if stopped else ""}


ERRANDS = Errands()


# --------------------------------------------------------------------------
#   The route's half (jarvis_live.install calls this for `do` in DOS)
# --------------------------------------------------------------------------

def handle(body: dict, *, token: str, port: int, live_on: Callable[[str], bool],
           errands: Optional[Errands] = None) -> tuple:
    """(code, answer) for POST /api/voice/live {"do": "errand..."}.

    `token` and `port` come from the request (the app's own token, never
    kept past the errand's own call). `live_on(device)`: is Live on there?
    An errand STARTS only from a Live session on that device; its answer,
    `heard` and Stop work whether Live is on or not.
    """
    e = errands or ERRANDS
    body = body if isinstance(body, dict) else {}
    do = str(body.get("do") or "")
    if do == "errand":
        device = str(body.get("device") or "")
        if device not in DEVICES:
            return 400, {"ok": False, "error": "device must be phone or desktop"}
        try:
            on = bool(live_on(device))
        except Exception:                                    # noqa: BLE001
            on = False
        if not on:
            # `error` too: the desktop's live.rs shows a refusal's `error`.
            return 409, {"ok": False, "why": "not_live", "say": SAY["not_live"],
                         "error": SAY["not_live"]}
        out = e.start(body.get("text"), device=device, token=token, port=port,
                      conversation_id=str(body.get("conversation_id") or ""))
        return 200, out
    if do == "errand_answer":
        return 200, e.answer(body.get("id"))
    if do == "errand_heard":
        return 200, e.heard(body.get("id"))
    if do == "errand_stop":
        eid = body.get("id")
        return 200, e.stop(str(eid) if eid else None)
    return 400, {"ok": False, "error": f"unknown errand action {do!r}"}


def summary() -> dict:
    """`ERRANDS.summary()`, never raising (Live's status must not fail on it)."""
    try:
        return ERRANDS.summary()
    except Exception:                                        # noqa: BLE001
        return {"working": 0, "waiting": 0, "ready": 0, "items": [], "max": MAX_WORKING,
                "slow": SLOW_DEFAULT, "slow_s": SLOW_SECONDS}


def _reset_for_tests(**kw) -> Errands:
    global ERRANDS
    ERRANDS = Errands(**kw)
    return ERRANDS
