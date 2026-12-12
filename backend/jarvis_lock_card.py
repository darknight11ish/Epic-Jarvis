"""jarvis_lock_card.py - the Settings line and the approval card for locking
Atlas's private files (2026-12-11, DEF-055; the owner's ask: "the missing
approval card and Settings line, on both desktop and phone").

WHAT THE OWNER SEES
    Settings -> "Lock private files" lists memory, reminders, habits, mood
    notes, receipts and the corrections notebook, each as "stored as a plain
    file" or "locked", with a Lock (or Unlock) button. A button raises ONE
    approval card on the PC and on the phone. Nothing locks unless the owner
    taps yes on that card.

WHAT A YES DOES
    It writes the owner's decision down (jarvis_sealed_db.add_pending: an id and
    one word, never a key). The change itself is made the next time Atlas
    STARTS, because that is the one moment nothing else has the files open: a
    lock made while Atlas is writing to the same file could lose a write. The
    Settings line says so ("will lock when Atlas next starts"), and says how it
    went afterwards. The safe-lock steps are jarvis_sealed_db.seal(): verified
    plain backup first, new file, row-for-row check, swap, swap back on any
    failure. See that module for what a lock does and does not protect.

THE RULES
    * `lock_private_file` is an "ask" action: a looser line in the settings file
      is refused, the same as every action that needs a person's yes. Locking
      makes Atlas stricter, but unlocking makes it looser, and both ride one
      card so neither can be done by the model or from a stale link.
    * Off by default: nothing is pending until a card is approved.
    * One card at a time per file; a second tap while one waits answers
      "already waiting".
    * The card and every answer name the file in the owner's words and never
      carry a key, a path or a row.

ROUTE   GET/POST /api/lock (installed by the ready plug-in `lock-settings`,
        `install()` below; no patch). POST {"file": "memory", "change": "lock"}.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from typing import Callable, Optional
from urllib.parse import urlsplit

try:
    import jarvis_framework as fw
except Exception:
    fw = None  # type: ignore

import jarvis_sealed_db as S

ROUTE = "/api/lock"
ACTION = "lock_private_file"

TITLE = "Lock private files"
DETAIL = ("Scramble one of Atlas's private files so nobody who copies it off this PC can "
          "read it. It opens with a key kept in Windows Credential Manager, and Atlas asks "
          "your yes first. It is OFF until you lock a file.")

LOCK_WHEN = ("The change is made the next time Atlas starts, and a plain copy is kept until "
             "you delete it.")

_LOCK = threading.Lock()
#: {file id: {"id": card id, "change": "lock"|"unlock", "since": time}} - cards waiting now.
_WAITING: dict = {}
#: {file id: {"outcome", "message", "at"}} - how the last card for that file ended.
_LAST_CARD: dict = {}


def _tier(action: str) -> str:
    try:
        return str(fw.action_tier(action)) if fw is not None else "ask"
    except Exception:
        return "ask"


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-lock-card", daemon=True).start()


def _audit(event: str, detail: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:                                      # noqa: BLE001
        pass


def _person_said_yes(v) -> bool:
    if getattr(v, "allowed", False) is not True:
        return False
    outcome = getattr(v, "outcome", None)
    if outcome is not None:
        return outcome == "approved" and getattr(v, "tier", "ask") == "ask"
    return getattr(v, "tier", None) == "ask"


def _title_of(file_id: str) -> str:
    for ident, title, _name, _env in S.LOCKABLE:
        if ident == file_id:
            return title
    return file_id


def card_text(file_id: str, change: str) -> str:
    title = _title_of(file_id)
    if change == "lock":
        return "\n".join([
            f"Lock {title.lower()}?",
            "",
            f"This scrambles the file where Atlas keeps {title.lower()} so nobody who copies it "
            "off this PC can read it. The key stays in Windows Credential Manager on this PC "
            "and is never shown or sent anywhere.",
            "",
            LOCK_WHEN + " Nothing is lost if anything goes wrong: the original is put back.",
            "",
            "If you lose the key and delete the plain copy, that file cannot be opened again. "
            "A backup taken here still restores it.",
            "",
            "If you say no: nothing changes.",
        ])
    return "\n".join([
        f"Unlock {title.lower()}?",
        "",
        f"This puts {title.lower()} back as an ordinary file that anything running as you on "
        "this PC can read.",
        "",
        "The change is made the next time Atlas starts. If you did not just do this, say no.",
        "",
        "If you say no: nothing changes.",
    ])


def _row(ident: str, title: str) -> dict:
    p = S.path_of(ident)
    st = S.status(p) if p is not None else {"state": "missing", "locked": False}
    pending = S.pending_changes().get(ident)
    with _LOCK:
        waiting = dict(_WAITING.get(ident) or {})
        card = dict(_LAST_CARD.get(ident) or {})
    last = S.last_results().get(ident)
    if waiting:
        words = f"Waiting for your yes on the card ({waiting.get('change')})."
    elif pending == "lock":
        words = f"Will be locked when Atlas next starts."
    elif pending == "unlock":
        words = f"Will be unlocked when Atlas next starts."
    else:
        words = st.get("message", "")
    return {
        "id": ident, "title": title, "state": st.get("state"), "locked": bool(st.get("locked")),
        "key": bool(st.get("key")), "plain_copies": len(st.get("plain_copies") or []),
        "pending": pending, "waiting": bool(waiting), "said": words,
        "last": ({"ok": bool(last.get("ok")), "message": last.get("message", "")} if last
                 else ({"ok": False, "message": card.get("message", "")} if card.get("message") else None)),
        "can_lock": bool(S.available()) and st.get("state") == "plain" and not pending and not waiting,
        "can_unlock": st.get("state") == "locked" and not pending and not waiting,
    }


def view() -> dict:
    """GET /api/lock."""
    files = [_row(ident, title) for ident, title, _n, _e in S.LOCKABLE]
    return {"ok": True, "title": TITLE, "detail": DETAIL, "when": LOCK_WHEN,
            "library": bool(S.available()),
            "any_locked": any(f["locked"] for f in files),
            "files": files}


def _finish(file_id: str, pid: str, outcome: str, message: str = "") -> None:
    with _LOCK:
        if (_WAITING.get(file_id) or {}).get("id") == pid:
            _WAITING.pop(file_id, None)
        _LAST_CARD[file_id] = {"outcome": outcome, "message": message, "at": time.time()}
    _audit("lock.card", {"file": file_id, "outcome": outcome})


_WORDS = {
    "denied": "The card was turned down, so nothing changed.",
    "timed_out": "Nobody answered the card in time, so nothing changed.",
}


def _decide(file_id: str, change: str, pid: str, gate: Callable, tier_of: Callable,
            write: Callable) -> None:
    text = card_text(file_id, change)
    detail = {"text": text, "what": f"{change} {_title_of(file_id).lower()}",
              "leaves_this_pc": False}
    try:
        v = gate(ACTION, detail, text)
    except Exception as exc:                               # noqa: BLE001
        return _finish(file_id, pid, "refused",
                       f"The approval gate failed ({type(exc).__name__}), so nothing changed.")
    outcome = getattr(v, "outcome", None)
    if getattr(v, "tier", "unknown") != "ask" or tier_of(ACTION) != "ask" or not _person_said_yes(v):
        if outcome in ("denied", "timed_out"):
            return _finish(file_id, pid, outcome, _WORDS[outcome])
        return _finish(file_id, pid, "refused",
                       "Your PC did not get a person's yes, so nothing changed.")
    try:
        write(file_id, change)
    except Exception as exc:                               # noqa: BLE001
        return _finish(file_id, pid, "failed",
                       f"You said yes, but the decision could not be saved ({type(exc).__name__}).")
    _audit("lock.approved", {"file": file_id, "change": change})
    _finish(file_id, pid, "approved", "You said yes. " + LOCK_WHEN)


def request_change(body, *, gate: Optional[Callable] = None,
                   tier_of: Optional[Callable[[str], str]] = None,
                   spawn: Optional[Callable] = None,
                   write: Optional[Callable] = None) -> tuple:
    """POST /api/lock {"file": id, "change": "lock"|"unlock"}. (code, body).
    Always raises ONE card; never changes a file itself."""
    gate, tier_of, spawn = gate or _gate, tier_of or _tier, spawn or _spawn
    write = write or S.add_pending
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": 'need {"file": "memory", "change": "lock"}'}
    file_id, change = body.get("file"), body.get("change")
    if file_id not in S.lockable_ids() or change not in ("lock", "unlock"):
        return 400, {"ok": False,
                     "error": 'need {"file": one of ' + ", ".join(S.lockable_ids())
                              + ', "change": "lock" or "unlock"}'}
    t = tier_of(ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{ACTION} is tier {t!r} in jarvis-framework.toml; locking needs a person to "
            "say yes, so it must be 'ask'")}
    p = S.path_of(file_id)
    state = S.state(p)
    if change == "lock":
        if not S.available():
            return 503, {"ok": False, "error": (
                "The lock library (sqlcipher3) is not installed on this PC, so nothing can "
                "be locked yet. Nothing was changed.")}
        if state == "locked":
            return 200, {"ok": True, "changed": False,
                         "message": f"{_title_of(file_id)} is already locked.", "view": view()}
        if state == "missing":
            return 200, {"ok": True, "changed": False, "message": (
                f"There is no {_title_of(file_id).lower()} file yet, so there is nothing to lock."),
                "view": view()}
    elif state != "locked":
        return 200, {"ok": True, "changed": False,
                     "message": f"{_title_of(file_id)} is not locked.", "view": view()}
    with _LOCK:
        already = file_id in _WAITING
        pid = uuid.uuid4().hex
        if not already:
            _WAITING[file_id] = {"id": pid, "change": change, "since": time.time()}
    if already:
        # view() takes _LOCK itself, so it is never called while this holds it.
        return 202, {"ok": True, "waiting": True, "view": view(),
                     "message": "A card for this is already waiting - answer it first."}
    try:
        spawn(lambda: _decide(file_id, change, pid, gate, tier_of, write))
    except Exception:                                      # noqa: BLE001
        with _LOCK:
            _WAITING.pop(file_id, None)
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True, "view": view(),
                 "message": "Waiting for your approval. Nothing changes unless you say yes."}


def handle_get() -> tuple:
    return 200, view()


def handle_post(body) -> tuple:
    return request_change(body)


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap do_GET/do_POST so this module answers `/api/lock`, and do what the
    owner already approved (Atlas is starting; nothing has the files open yet).
    The shape jarvis_tutor_prefs.install uses; the ready plug-in lock-settings
    names this module, so no patch is needed."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_lock_card", False):
        return "lock-settings   lock private files (already on)"
    try:
        S.apply_pending()
    except Exception:                                      # noqa: BLE001 - never stop the server
        pass

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:                                  # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != ROUTE:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get()
        except Exception as exc:                           # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != ROUTE:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:                                  # noqa: BLE001
            body = None
        try:
            code, out = handle_post(body)
        except Exception as exc:                           # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_lock_card = True      # type: ignore[attr-defined]
    do_POST._jarvis_lock_card = True     # type: ignore[attr-defined]
    handler_cls.do_GET, handler_cls.do_POST = do_GET, do_POST
    return "lock-settings   lock private files (GET/POST /api/lock)"
