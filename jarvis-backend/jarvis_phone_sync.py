"""jarvis_phone_sync.py - what the phone did while the PC was out of reach,
handed to the PC when the two meet again (the owner's pick of 2026-12-27:
notes, timers, alarms, reminders and phone-answered chats, then one "what
synced" line on the phone; since 2026-12-30 also the repeating reminders and
list items in the phone's own My day).

THE PC STAYS THE MAIN COPY. The phone keeps a "to send" list and posts it
here. This module decides what happens to each item and answers one state per
item, so the phone knows what it may forget:

    saved    it is on the PC now (or already was). The phone drops it.
    rang     its time has passed: it rang on the phone and is not set again.
    waiting  a note is waiting for the owner's yes on an approval card.
    kept     not saved, and may be tried again later; `why` says why.
    refused  the owner said no on the card, or did not answer it. The phone
             keeps its copy and only sends it again when the owner taps.
    dropped  it will never be saved (the PC's chat history is off, or the
             item cannot be read); `why` says why.
    unsure   an earlier try broke half way, or the PC restarted before it saw
             how a note's card ended. It is NOT done again by itself, because
             it may already be there; the owner can look, then tap "Try again".

NEVER TWICE. Each item carries an id made on the phone. A small ledger
(phone-sync.json) remembers what happened to each id, so a send that is
repeated because the connection dropped adds nothing a second time. The ledger
holds ids, kinds, states and times - never a word of a note or a chat.

REMINDERS AND LIST ITEMS made in the phone's own My day are COPIED here (the
owner's pick of 2026-12-30): the phone keeps its own, and keeps ringing it.
A list item is added to the list of the same name; a repeating one becomes a
repeating reminder here.

NOTHING LOUDER THAN BEFORE.
  - A reminder, alarm or timer is a one-off, set with no card, the same as one
    set from either app (docs/ARCHITECTURE.md section 3). The phone does not
    set its own alarm for it again: its Clock app already has one.
  - A note goes through `jarvis_note_capture.capture()` - the same gate, the
    same tier, the same card as any note from either app.
  - A chat answered by the phone is kept in chat history only when history is
    on, marked provenance "unknown", so automatic learning never takes a fact
    from it (the PC never saw those words arrive as a turn).
  - Nothing here leaves this PC, and nothing here reaches any model.

An Incognito chat never reaches this module: the phone never lists one.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional

PATH = "/api/phone-sync"

KINDS = ("reminder", "alarm", "timer", "note", "chat", "repeating", "list_item")

#: The phone's repeat names (offline/MyDay.kt), and this PC's rule for each.
REPEATS = {"daily": "day", "weekdays": "weekday", "weekly": "week",
           "monthly": "month", "yearly": "year"}

#: One send. The phone sends more in a second request.
MAX_ITEMS = 50
MAX_TEXT = 4000
MAX_ANSWER = 4000
#: Ids remembered, oldest dropped first. Far more than the phone can hold.
LEDGER_MAX = 2000
LEDGER_NAME = "phone-sync.json"

#: A time this close (seconds) has, for the owner, already passed.
PASSED_WITHIN = 5.0

#: Which note app takes a phone note, first one that is set up.
NOTE_TARGETS = ("obsidian", "logseq", "joplin")

_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")
_LOCK = threading.Lock()

HISTORY_OFF = "chat history is off on your PC, so it was not kept"
NO_NOTE_APP = "no note app is set up on your PC"
UNSURE = "it may already be there, so look on your PC before sending it again"


def _config_dir() -> Path:
    try:
        import jarvis_framework as fw
        return Path(fw.CONFIG_DIR)
    except Exception:
        return Path(os.path.expanduser("~")) / ".openjarvis"


class Ledger:
    """What happened to each id. Ids, kinds, states and times; no words."""

    def __init__(self, path: Path):
        self.path = Path(path)

    def read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            items = data.get("items")
            return dict(items) if isinstance(items, dict) else {}
        except FileNotFoundError:
            return {}
        except Exception:
            # A damaged file is set aside, never silently overwritten: without
            # it every id is "new", so the next send could add things twice.
            try:
                self.path.replace(self.path.with_suffix(".damaged"))
            except OSError:
                pass
            return {}

    def write(self, items: dict) -> None:
        if len(items) > LEDGER_MAX:
            oldest = sorted(items, key=lambda k: float(items[k].get("at") or 0.0))
            for k in oldest[:len(items) - LEDGER_MAX]:
                items.pop(k, None)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        part = self.path.with_name(self.path.name + ".part")
        part.write_text(json.dumps({"items": items}), encoding="utf-8")
        os.replace(part, self.path)


class Sync:
    """One PC's side. The three ways out are passed in so tests can fake them."""

    def __init__(self, ledger: Ledger, *, clock: Callable[[], float] = time.time,
                 schedule: Optional[Callable] = None, notes=None, chats=None,
                 audit: Optional[Callable] = None):
        self.ledger = ledger
        self._clock = clock
        self._schedule = schedule
        self._notes = notes
        self._chats = chats
        self._audit = audit

    # -- the three ways out -------------------------------------------------
    def schedule(self):
        if self._schedule is not None:
            return self._schedule()
        import jarvis_schedule
        return jarvis_schedule.get()

    def notes(self):
        if self._notes is not None:
            return self._notes
        import jarvis_note_capture
        return jarvis_note_capture

    def chats(self):
        if self._chats is not None:
            return self._chats
        import jarvis_chat_log
        return jarvis_chat_log

    # -- one request ----------------------------------------------------------
    def send(self, body) -> tuple:
        """(http status, json body) for POST /api/phone-sync."""
        if not isinstance(body, dict) or not isinstance(body.get("items"), list):
            return 400, {"ok": False, "error": "need {\"items\": [...]}"}
        items = body["items"]
        if len(items) > MAX_ITEMS:
            return 400, {"ok": False, "error": f"up to {MAX_ITEMS} items in one send"}
        results = []
        with _LOCK:
            book = self.ledger.read()
            for raw in items:
                results.append(self._one(raw, book))
        self._note_down(results)
        return 200, {"ok": True, "results": results}

    def _note_down(self, results: list) -> None:
        counts: dict = {}
        for r in results:
            counts[r["state"]] = counts.get(r["state"], 0) + 1
        if not counts:
            return
        try:
            if self._audit is not None:
                self._audit("phone_sync", counts)
            else:
                import jarvis_framework as fw
                fw.audit_log("phone_sync", counts)
        except Exception:
            pass

    def _one(self, raw, book: dict) -> dict:
        raw = raw if isinstance(raw, dict) else {}
        iid = raw.get("id")
        if not (isinstance(iid, str) and _ID.fullmatch(iid)):
            return {"id": iid if isinstance(iid, str) else "", "state": "dropped",
                    "why": "it could not be read"}
        kind = raw.get("kind")
        if kind not in KINDS:
            return {"id": iid, "state": "dropped",
                    "why": "this copy of Atlas on your PC does not know that kind"}
        seen = book.get(iid)
        if (seen is not None and raw.get("retry") is True
                and seen.get("state") in ("refused", "unsure", "started")):
            seen = None                 # the owner tapped "Try again"
        if seen is not None:
            return self._again(iid, seen, book)
        now = self._clock()
        book[iid] = {"kind": kind, "state": "started", "at": now}
        self.ledger.write(book)
        try:
            out = self._do(kind, raw, now)
        except Exception:
            # Left as "started": it may have happened.
            return {"id": iid, "state": "unsure", "why": UNSURE}
        if out["state"] == "kept":
            book.pop(iid, None)        # nothing was done: try again later
        else:
            book[iid] = {"kind": kind, "at": now,
                         **{k: out[k] for k in ("state", "job", "due", "why") if k in out}}
        self.ledger.write(book)
        return {"id": iid, **out}

    def _again(self, iid: str, seen: dict, book: dict) -> dict:
        """The answer for an id already met."""
        state = seen.get("state")
        if state in ("started", "unsure"):
            return {"id": iid, "state": "unsure", "why": UNSURE}
        if state != "waiting":
            return {"id": iid, **{k: seen[k] for k in ("state", "job", "due", "why")
                                  if k in seen}}
        code, job = self.notes().capture_status(str(seen.get("job") or ""))
        if code == 404:
            # The PC restarted (or forgot the job) before it saw how this note
            # ended. It may have been filed after the owner's yes, so it is
            # never filed again by itself.
            book[iid] = {"kind": seen.get("kind"), "at": seen.get("at"), "state": "unsure"}
            self.ledger.write(book)
            return {"id": iid, "state": "unsure", "why": UNSURE}
        out = self._note_answer(code, job)
        if out["state"] == "kept":
            book.pop(iid, None)
        else:
            book[iid] = {**seen, **{k: out[k] for k in ("state", "job", "why") if k in out}}
        self.ledger.write(book)
        return {"id": iid, **out}

    def _do(self, kind: str, raw: dict, now: float) -> dict:
        text = raw.get("text")
        text = text.strip()[:MAX_TEXT] if isinstance(text, str) else ""
        made = raw.get("made")
        made = float(made) if isinstance(made, (int, float)) and not isinstance(made, bool) else now
        made = min(max(made, 0.0), now)
        if kind == "note":
            return self._note(text, made)
        if kind == "chat":
            return self._chat(raw, text, made)
        if kind == "list_item":
            return self._list_item(text, raw.get("list"))
        due = raw.get("due")
        if not isinstance(due, (int, float)) or isinstance(due, bool) or due != due:
            return {"state": "dropped", "why": "it had no time"}
        if kind == "repeating":
            return self._repeating(text, raw.get("repeat"), float(due), now, raw.get("first"))
        return self._ring(kind, text, float(due), now)

    def _list_item(self, text: str, name) -> dict:
        if not text:
            return {"state": "dropped", "why": "it had no words"}
        try:
            self.schedule().add_todo(text, source="app",
                                     list_name=name if isinstance(name, str) else None)
        except OverflowError as exc:
            return {"state": "kept", "why": str(exc)}
        except (ValueError, TypeError) as exc:
            return {"state": "dropped", "why": str(exc)}
        return {"state": "saved"}

    def _repeating(self, text: str, repeat, due: float, now: float, first=None) -> dict:
        """`due` is the next time the phone will ring it; `first` its first date,
        so a monthly one on the 31st is not fixed to the 28th by February."""
        every = REPEATS.get(repeat) if isinstance(repeat, str) else None
        if every is None:
            return {"state": "dropped", "why": "it had a repeat this PC does not know"}
        try:
            lt = time.localtime(due)
            rule = {"every": every, "at": f"{lt.tm_hour:02d}:{lt.tm_min:02d}"}
            if every == "week":
                rule["days"] = [lt.tm_wday]
            elif every in ("month", "year"):
                month, day = lt.tm_mon, lt.tm_mday
                found = re.fullmatch(r"\d{4}-(\d\d)-(\d\d)", first) if isinstance(first, str) else None
                if found:
                    month, day = int(found.group(1)), int(found.group(2))
                rule["day"] = day
                if every == "year":
                    rule["month"] = month
            import jarvis_schedule
            rule = jarvis_schedule.check_rule(rule, now)
            # A repeat that starts later must not ring here before then.
            if jarvis_schedule.next_run(rule, now) < due - 60:
                return {"state": "kept", "why": "it starts later, so it is copied nearer the time"}
            job = self.schedule().add_repeat("reminder", rule, text, source="app")
        except OverflowError as exc:
            return {"state": "kept", "why": str(exc)}
        except (ValueError, TypeError, OSError) as exc:
            return {"state": "dropped", "why": str(exc)}
        return {"state": "saved", "job": str(job.get("id") or ""),
                "due": float(job.get("due") or due)}

    def _ring(self, kind: str, text: str, due: float, now: float) -> dict:
        if due <= now + PASSED_WITHIN:
            return {"state": "rang"}
        s = self.schedule()
        try:
            if kind == "timer":
                job = s.add_timer(due - now, text, source="app")
            else:
                job = s.add_at(kind, due, text, source="app")
        except OverflowError as exc:       # too many already
            return {"state": "kept", "why": str(exc)}
        except (ValueError, TypeError) as exc:
            return {"state": "dropped", "why": str(exc)}
        return {"state": "saved", "job": str(job.get("id") or ""),
                "due": float(job.get("due") or due)}

    def _note(self, text: str, made: float) -> dict:
        if not text:
            return {"state": "dropped", "why": "it had no words"}
        notes = self.notes()
        ready = list(notes.available_targets())
        target = next((t for t in NOTE_TARGETS if t in ready), None)
        if target is None:
            return {"state": "kept", "why": NO_NOTE_APP}
        stamp = time.strftime("%d %b %H:%M", time.localtime(made))
        title = "Phone note " + time.strftime("%Y-%m-%d %H%M%S", time.localtime(made))
        code, job = notes.capture(target, f"From my phone, {stamp}: {text}",
                                  title=title if target == "joplin" else "", by="phone-sync")
        return self._note_answer(code, job)

    @staticmethod
    def _note_answer(code: int, job) -> dict:
        job = job if isinstance(job, dict) else {}
        state = job.get("state")
        if state == "filed":
            return {"state": "saved"}
        if state == "waiting":
            return {"state": "waiting", "job": str(job.get("id") or ""),
                    "why": "waiting for your yes on the card"}
        why = str(job.get("message") or job.get("error") or "the PC could not save it")
        # A no, or a card nobody answered: never raise the same card again by
        # itself - only when the owner taps "Try again" on the phone.
        if job.get("outcome") == "denied":
            return {"state": "refused", "why": "you said no on the card"}
        if job.get("outcome") == "timed_out":
            return {"state": "refused", "why": "the card was not answered in time"}
        return {"state": "kept", "why": why}

    def _chat(self, raw: dict, text: str, made: float) -> dict:
        answer = raw.get("answer")
        answer = answer.strip()[:MAX_ANSWER] if isinstance(answer, str) else ""
        if not text or not answer:
            return {"state": "dropped", "why": "it had no words"}
        chats = self.chats()
        body = {
            "conversation_id": "phone-" + time.strftime("%Y%m%d", time.localtime(made)),
            "device": "phone",
            # "unknown" on purpose: see the module's own note.
            "messages": [{"role": "user", "content": text, "provenance": "unknown"}],
        }
        out = chats.record_turn(body, turn={"answer": answer, "finish_reason": "stop"},
                                at=made)
        if out.get("recorded"):
            return {"state": "saved"}
        if not chats.status().get("enabled"):
            return {"state": "dropped", "why": HISTORY_OFF}
        return {"state": "kept", "why": str(out.get("why") or "the PC could not save it")}


_DEFAULT: Optional[Sync] = None


def default() -> Sync:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = Sync(Ledger(_config_dir() / LEDGER_NAME))
    return _DEFAULT


def handle_post(body) -> tuple:
    return default().send(body)


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_POST` so PATH is answered here, after the server's
    own origin and token checks. Every other request goes straight on."""
    post0 = getattr(handler_cls, "do_POST", None)
    if getattr(post0, "_jarvis_phone_sync", False):
        return "  phone sync  Phone notes, reminders and chats come back to this PC (already on)"

    def do_POST(self):
        route = str(getattr(self, "path", "") or "").split("?", 1)[0].rstrip("/")
        if route != PATH:
            if post0 is None:
                return self._send(404, {"error": "this PC has nothing at that address"})
            return post0(self)
        try:
            if not origin_ok(self):
                return self._send(403, {"error": "cross-origin request refused"})
            if not token_ok(self):
                return self._send(401, {"error": "bad or missing X-Jarvis-Token"})
        except Exception:
            return self._send(401, {"error": "bad or missing X-Jarvis-Token"})
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception as exc:
            return self._send(400, {"ok": False, "error": type(exc).__name__})
        try:
            code, out = handle_post(body)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_POST._jarvis_phone_sync = True
    handler_cls.do_POST = do_POST
    return "  phone sync  Phone notes, reminders and chats come back to this PC"
