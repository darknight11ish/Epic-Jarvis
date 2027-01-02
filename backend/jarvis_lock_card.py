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

A BACKUP FIRST (2027-01-01)
    Lock is refused, in plain words and with no card, until the backup folder
    holds a complete backup no more than three days old. If the key were ever
    lost, a backup is the way back once the plain copy is gone. Unlock is never
    held back. What this cannot know: whether the owner still has the recovery
    code, so the sentence reminds them.

DRIVE ENCRYPTION
    The list also says whether Windows drive encryption (BitLocker, or "Device
    encryption" on Windows Home) is on for the drive these files are on: it
    protects every file at once. It is READ, off the request, with a question
    Windows answers without administrator rights. Nothing here turns it on.

THE OFFER
    While these files are plain, the briefing says ONCE (one day, then never
    again) that they can be locked. It asks for nothing and locks nothing.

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

import contextlib
import json
import os
import re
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

#: The newest complete backup may be this old before a lock asks for a new one.
#: The same three days after which jarvis_backup_auto calls a backup old.
BACKUP_MAX_AGE_S = 3 * 24 * 3600

OFFER_NAME = "lock-offer.json"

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


# ------------------------------------------------------------- a backup first

def backup_state(now: Optional[float] = None) -> dict:
    """{"ok", "at", "said"}: is there a fresh, complete backup to come back to?
    Anything that cannot be read counts as NO, never as yes."""
    now = time.time() if now is None else now
    try:
        import jarvis_backup as B
        st = B.status_view()
        at, whole = st.get("last_backup_at"), (st.get("verify") or {}).get("ok") is True
        if whole:
            import jarvis_backup_auto as A
            if not A.readable():
                raise ValueError("the backup records cannot be read")
            name, auto = st.get("last_backup_name"), A.load()
            if name in (auto.get("incomplete") or []):
                return {"ok": False, "at": None, "said": (
                    "Your newest backup is missing something, so it does not count here. Open "
                    "Settings, Backups on your PC to see what. Then you can lock a file.")}
            # A daily run that found nothing new writes no file, but it did check
            # that its last one still holds everything. That says nothing about
            # any other file, or a folder chosen since.
            if name and (auto.get("last_file") or [None])[0] == name:
                at = max(float(at or 0), float(A._past(auto.get("last_ok_at"), now) or 0))
    except Exception:                                      # noqa: BLE001
        return {"ok": False, "at": None, "said": (
            "Atlas could not check your backups, so nothing can be locked yet. Open "
            "Settings, Backups on your PC.")}
    if not whole or not at:
        return {"ok": False, "at": None, "said": (
            "Make a backup first (Settings, Backups, Back up now) and keep its recovery "
            "code somewhere that is not this PC. Then you can lock a file.")}
    if now - float(at) > BACKUP_MAX_AGE_S:
        return {"ok": False, "at": at, "said": (
            "Your last backup is more than 3 days old. Make a new one first (Settings, "
            "Backups, Back up now). Then you can lock a file.")}
    return {"ok": True, "at": at, "said": (
        "You have a recent backup. Keep its recovery code somewhere that is not this PC: "
        "without the code a backup cannot be opened.")}


# ---------------------------------------------------- Windows drive encryption

#: What Windows' own "BitLocker protection" property says about a drive. Any
#: other answer is "unknown", never "off" and never "on".
_DRIVE_STATES = {1: "on", 2: "off", 3: "starting", 4: "stopping", 5: "paused", 6: "on",
                 8: "starting"}

DRIVE_WORDS = {
    "on": "Windows drive encryption is on for the drive these files are on.",
    "off": ("Windows drive encryption (BitLocker, or Device encryption) is off for the drive "
            "these files are on. Turning it on protects every file at once: in Windows "
            "Settings, search for \"encryption\". Save its recovery key somewhere else first."),
    "starting": "Windows drive encryption is still being turned on for the drive these files are on.",
    "stopping": "Windows drive encryption is being turned off for the drive these files are on.",
    "paused": "Windows drive encryption is paused for the drive these files are on.",
    "unknown": ("Atlas could not tell whether Windows drive encryption is on. To check, open "
                "Windows Settings and search for \"encryption\"."),
}

_DRIVE_TTL_S = 600.0
_DRIVE: dict = {"state": None, "at": 0.0, "busy": False}


def read_drive(path, *, run: Optional[Callable] = None) -> str:
    """Ask Windows about the drive `path` is on. A read: it changes nothing and
    needs no administrator rights. Takes a second or two."""
    drive = os.path.splitdrive(str(path))[0]
    if not re.fullmatch(r"[A-Za-z]:", drive):
        return "unknown"
    script = ("$v=(New-Object -ComObject Shell.Application).NameSpace('" + drive + "\\')."
              "Self.ExtendedProperty('System.Volume.BitLockerProtection'); \"protection=$v\"")
    try:
        if run is None:
            import jarvis_defender
            run = jarvis_defender._run
        code, out = run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script])
    except Exception:                                      # noqa: BLE001
        return "unknown"
    got = re.search(r"protection=(\d+)", str(out or ""))
    return _DRIVE_STATES.get(int(got.group(1)), "unknown") if code == 0 and got else "unknown"


def _refresh_drive(read: Callable) -> None:
    state = "unknown"
    try:
        state = read(S._config_folder())
    except Exception:                                      # noqa: BLE001
        pass
    finally:
        with _LOCK:
            _DRIVE.update(state=state, at=time.monotonic(), busy=False)


def drive_state(*, spawn: Optional[Callable] = None, read: Optional[Callable] = None) -> Optional[str]:
    """The last answer, or None while the first one is still being asked for.
    Never waits: an old answer is refreshed behind the reader."""
    with _LOCK:
        known = _DRIVE["state"]
        due = not _DRIVE["busy"] and (known is None
                                      or time.monotonic() - _DRIVE["at"] > _DRIVE_TTL_S)
        if due:
            _DRIVE["busy"] = True
    if due:
        try:
            (spawn or _spawn)(lambda: _refresh_drive(read or read_drive))
        except Exception:                                  # noqa: BLE001
            with _LOCK:
                _DRIVE["busy"] = False
        with _LOCK:
            known = _DRIVE["state"]
    return known


# ---------------------------------------------------------------- the one offer

#: True once the route is installed: without it there is no button to point at.
_INSTALLED = [False]


def _plain_ids() -> list:
    """The lockable files that are plain and hold something."""
    out = []
    for ident in S.lockable_ids():
        p = S.path_of(ident)
        with contextlib.suppress(OSError):
            if S.state(p) == "plain" and p.stat().st_size > 0:
                out.append(ident)
    return out


def offer_line(now: Optional[float] = None) -> str:
    """The one-time offer for the briefing, or "". It is shown on one day only,
    so it can never become a nag, and it changes nothing by itself."""
    now = time.time() if now is None else now
    if not _INSTALLED[0] or not S.available() or "memory" not in _plain_ids():
        return ""
    with _LOCK:
        if _WAITING:
            return ""
    if S.pending_changes() or any(S.is_locked(S.path_of(i)) for i in S.lockable_ids()):
        return ""                                          # the owner already found it
    today = time.strftime("%Y-%m-%d", time.localtime(now))
    path = S._config_folder() / OFFER_NAME
    if path.exists():
        if S._read_json(path).get("day") != today:
            return ""
    else:
        try:
            S._write_json(path, {"day": today})
        except OSError:
            return ""                # it could not be remembered, so it is not said
    first = "" if backup_state(now)["ok"] else " Make a backup first."
    return ("What Atlas remembers about you is kept in ordinary files on this PC. If you like, "
            "you can lock them in Settings, Lock private files." + first +
            " Nothing locks without your tap. Atlas will not bring this up again.")


def notes(files: list) -> list:
    """The plain sentences both apps draw above the list."""
    out = []
    if any(f["state"] == "plain" for f in files):
        out.append(backup_state()["said"])
    if any(f["locked"] and f["plain_copies"] for f in files):
        out.append("A plain copy is still kept beside a locked file, in case the key is lost. "
                   "Until it is deleted, someone who takes this drive could read that copy.")
    drive = drive_state()
    if drive in DRIVE_WORDS:
        out.append(DRIVE_WORDS[drive])
    return out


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
            "A backup taken here still restores it, if you have its recovery code.",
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
            "notes": notes(files),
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
                   write: Optional[Callable] = None,
                   backup_of: Optional[Callable] = None) -> tuple:
    """POST /api/lock {"file": id, "change": "lock"|"unlock"}. (code, body).
    Raises ONE card; never changes a file itself. A lock with no fresh backup
    is a 409 that says so, and no card."""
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
        backup = (backup_of or backup_state)()
        if backup.get("ok") is not True:
            return 409, {"ok": False, "reason": "backup_first",
                         "error": str(backup.get("said") or "Make a backup first.")
                                  + " Nothing was changed."}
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
    _INSTALLED[0] = True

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
