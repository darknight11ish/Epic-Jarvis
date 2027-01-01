"""One text message to many people: the PC's half.

THE OWNER'S DECISION (2026-12-31), asked by multiple choice: "One list card".
It is meant as the ONE exception
to "no approval in bulk", and only for this.

WHAT THIS MODULE DOES, AND WHAT IT CANNOT DO
  The PC passes the exact words and a number of days to the phone. THE CARD IS
  ON THE PHONE: the phone works out who the owner texted in that window, shows
  every name and the exact words with a tick beside each, and sends only after
  the owner approves that list with their fingerprint or PIN.

  So no name and no number ever reaches this PC: only counts come back. Nothing
  on this PC can approve, send, repeat, schedule or pre-approve it - there is no
  approval row, so a spoken hands-free yes, trusted mode, a job window and a
  pre-approval have nothing to answer.

  `jarvis_agent` refuses the call when outside text shaped the turn.

The phone answers over the route it already uses for a single text,
POST /api/phone/result (jarvis_handsfree.phone_result hands ids that start
`tm-` to `result()` here). Standard library only.
"""
from __future__ import annotations

import hashlib
import threading
import time
import uuid
from typing import Callable, Optional

EVENT = "text_many_request"
PREFIX = "tm-"

DEFAULT_DAYS = 7
MAX_DAYS = 31
#: Shorter than a single text (600): thirty long messages trip Android's own
#: limit on how many texts one app may send.
MAX_TEXT = 320
#: Android asks the owner again past 30 texts in 30 minutes.
MAX_PEOPLE = 30
#: The phone must be approved within this long, or the request is thrown away.
EXPIRES_SEC = 600.0
#: How long the chat waits for the phone to say it has put the card up.
WAIT_SECONDS = 12.0

SHOWN = "text_many:shown"
REFUSED = "text_many:refused"
DONE = "text_many:done"
MAX_WHY = 300


class Refused(ValueError):
    """A plain refusal with one sentence a person can act on."""


_LOCK = threading.Lock()
#: id -> {"at", "done": Event, "answer", "shown", "text_sha", "chars"}
_PENDING: dict = {}


def _audit(event: str, detail: dict) -> None:
    """Never raises. No name, no number, no words: counts and the text's hash."""
    try:
        import jarvis_framework as fw
        fw.audit_log(event, detail)
    except Exception:
        pass


def _publish_default(kind: str, data: dict) -> None:
    from jarvis_events import BUS
    BUS.publish(kind, data)


def _phone_ready() -> tuple:
    try:
        import jarvis_handsfree
        return jarvis_handsfree._phone_ready()
    except Exception:
        return True, ""          # not known: ask the phone, and let the wait say


def _texts_state() -> dict:
    """The owner's "stop reading my texts" switch and skip list. A file that
    cannot be read counts as stopped (jarvis_texts' own rule)."""
    try:
        import jarvis_texts
    except Exception:
        return {"skip": [], "paused": False}
    return jarvis_texts.load()


def _prune(now: float) -> None:
    for rid in [r for r, row in _PENDING.items() if now - row["at"] > EXPIRES_SEC]:
        _PENDING.pop(rid, None)


def prepare(args, *, phone: Optional[Callable] = None,
            texts: Optional[Callable] = None) -> tuple:
    """(state, the words describing the request). Refuses before anything
    leaves the PC when the words, the window or the phone will not do."""
    if not isinstance(args, dict):
        raise Refused("I need the message to send. Nothing was sent.")
    text = str(args.get("text") or "").strip()
    if not text:
        raise Refused("What should the message say? Nothing was sent.")
    if len(text) > MAX_TEXT:
        raise Refused(f"That message is longer than {MAX_TEXT} characters, which is "
                      "too long to send to many people, so nothing was sent.")
    raw = args.get("days")
    try:
        days = DEFAULT_DAYS if raw in (None, "") else int(raw)
    except (TypeError, ValueError):
        raise Refused("I need the window as a whole number of days. Nothing was sent.")
    if isinstance(raw, bool) or not 1 <= days <= MAX_DAYS:
        raise Refused(f"I can look back 1 to {MAX_DAYS} days. Nothing was sent.")
    state = (texts or _texts_state)() or {}
    if state.get("paused"):
        raise Refused("You told me to stop reading your texts, so I cannot work out "
                      "who you texted. Say \"you can read my texts again\" first. "
                      "Nothing was sent.")
    ready, why = (phone or _phone_ready)()
    if not ready:
        raise Refused(why or "Your phone cannot take the message, so nothing was sent.")
    words = (f"Text everyone you texted in the last {days} day(s), from your phone, "
             f"after you approve the list there:\n\n{text}")
    return {"id": PREFIX + uuid.uuid4().hex[:16], "days": days, "text": text,
            "skip": list(state.get("skip") or [])}, words


def send(state: dict, *, publish: Optional[Callable] = None,
         wait: float = WAIT_SECONDS, now: Optional[float] = None) -> dict:
    """Hand the request to the phone and wait briefly for it to say the card is
    up. It NEVER reports a text as sent: only the owner's yes on the phone can
    send, and this call ends long before that."""
    rid = str((state or {}).get("id") or "")
    text = str((state or {}).get("text") or "")
    days = int((state or {}).get("days") or DEFAULT_DAYS)
    if not rid.startswith(PREFIX) or not text:
        return {"ok": False, "sent": False, "error": "That request was not complete, "
                                                     "so nothing was sent."}
    at = float(time.time() if now is None else now)
    done = threading.Event()
    with _LOCK:
        _prune(at)
        row = _PENDING[rid] = {"at": at, "done": done, "answer": None, "shown": False,
                         "chars": len(text),
                         "text_sha": hashlib.sha256(text.encode("utf-8")).hexdigest()}
    try:
        (publish or _publish_default)(EVENT, {
            "id": rid, "days": days, "text": text, "limit": MAX_PEOPLE,
            "skip": list((state or {}).get("skip") or []), "expires": at + EXPIRES_SEC})
    except Exception as exc:                                # noqa: BLE001
        with _LOCK:
            _PENDING.pop(rid, None)
        return {"ok": False, "sent": False,
                "error": f"your phone could not be reached ({type(exc).__name__}), "
                         "so nothing was sent"}
    _audit("text_many.asked", {"id": rid, "days": days, "chars": len(text),
                               "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()})
    done.wait(wait)
    with _LOCK:
        answer = row["answer"]          # kept here even if the row was dropped
    if answer and not answer.get("ok"):
        return {"ok": False, "sent": False, "error": answer["said"]}
    said = (answer["said"] if answer else
            "I asked your phone to list everyone you texted. It has not answered yet: "
            "open Atlas on your phone. If no card ever appears, update Atlas on the phone.")
    return {"ok": True, "queued": True, "sent": False, "id": rid,
            "said": said + " Nothing is sent until you approve the list on your phone."}


def _count(value) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) \
        and 0 <= value <= 1000 else 0


def result(body: dict) -> tuple:
    """The phone's word: the card is up, or it could not be shown, or what
    happened after the owner's yes. Counts only - never a name or a number."""
    rid = str(body.get("id") or "")
    receipt = str(body.get("receipt") or "")
    why = " ".join(str(body.get("why") or "").split())[:MAX_WHY]
    with _LOCK:
        row = _PENDING.get(rid)
        if not row:
            return 409, {"ok": False, "error": "no text request is waiting on that id"}
        if receipt == SHOWN:
            if row["shown"]:
                return 409, {"ok": False, "error": "that card is already up"}
            row["shown"] = True
            n = _count(body.get("count"))
            said = (f"Your phone is showing the list of {n} "
                    f"{'person' if n == 1 else 'people'} to text.")
            row["answer"] = {"ok": True, "said": said}
        elif receipt == REFUSED:
            said = why or "Your phone could not show the list, so nothing was sent."
            row["answer"] = {"ok": False, "said": said}
            _PENDING.pop(rid, None)
        elif receipt == DONE:
            sent, failed = _count(body.get("sent")), _count(body.get("failed"))
            stopped = _count(body.get("stopped"))
            said = (f"Your phone sent the text to {sent} {'person' if sent == 1 else 'people'}"
                    + (f", {failed} failed" if failed else "")
                    + (f", {stopped} not sent" if stopped else "") + ".")
            if why:
                said += " " + why
            row["answer"] = {"ok": True, "said": said}
            _PENDING.pop(rid, None)
            _audit("text_many.result", {"id": rid, "sent": sent, "failed": failed,
                                        "stopped": stopped, "text_sha256": row["text_sha"]})
        else:
            return 400, {"ok": False, "error": "that is not a text-to-many answer"}
        row["done"].set()
    return 200, {"ok": True, "id": rid, "say": said}
