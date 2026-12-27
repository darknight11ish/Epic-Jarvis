"""jarvis_reading_log.py - read only what is new or changed (2026-12-26).

NEW MODULE, shipped whole. The design is docs/READING-ONLY-NEW-DESIGN.md; the
owner's choices are in decisions.d/.

WHAT IT IS, IN PLAIN WORDS
One list of what Atlas has already read, shared by everything that reads in the
background. For each item (a photo, later a chat message or an email) it keeps a
fingerprint, which model read it, and what was made from it. So a second look
reads nothing that has not changed, a renamed file is not read again, deleting
an item deletes what was made from it, and a correction the owner made is never
written over.

THE THREE CHECKS (`Log.plan`)
    1. quick    - size and change time unchanged: stop. Costs almost nothing.
    2. fingerprint - something moved: same content means nothing to read.
    3. read     - only then does the caller read it, and call `Log.note_read`.
A look that was cut short (`complete=False`) removes nothing.

WHAT IS STORED, AND HOW
reading-log.db in Atlas's settings folder. The item's name, what was made from
it and the owner's correction are sealed with AES-GCM under this module's own
key in Windows Credential Manager; the item and the fingerprint are looked up by
keyed hashes, so the file names none of them. With no key, nothing is kept.

THE THREE SETTINGS (reading-log.json; the Settings page, chat and Atlas Live)
    how_often   nightly (default) | arrival | ask
    on_find     briefing (default) | quiet | notify
    redo        ask (default) | nightly | never
A source (photo search, ...) registers itself with `register_source`; its own
on switch is still its own. Each can also be paused here, and told to leave
folders out - both only ever make Atlas read less, so neither raises a card.

WHAT IT NEVER DOES
    * Calls no model and opens no socket. The sources read; this remembers.
    * Never turns what it reads into a fact about the owner, and never acts.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path
from typing import Callable, Iterable, Optional

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except Exception:                                             # noqa: BLE001
    AESGCM = None  # type: ignore

KEY_TARGET = "Jarvis Backend/reading log key"
DB_FILE = "reading-log.db"
SETTINGS_FILE = "reading-log.json"
STATE_PATH = "/api/reading"
MAX_TRIES = 3
MAX_MADE_CHARS = 4000
NIGHTLY_REDO_LIMIT = 50

#: The hourly look, and the one-off that says what was read ("Notification").
LOOK_KIND = "reading_look"
NOTICE_KIND = "reading_notice"

#: Modules that register a source when imported. A missing one is skipped.
SOURCE_MODULES = ("jarvis_photo_search", "jarvis_chat_notes", "jarvis_mail_notes", "jarvis_index")
NOTES_PATH = "/api/chat-notes"
MAIL_PATH = "/api/email-notes"
#: path -> the module that answers it.
NOTE_ROUTES = {NOTES_PATH: "jarvis_chat_notes", MAIL_PATH: "jarvis_mail_notes"}

SETTINGS = (
    ("how_often", "How often Atlas looks for new things", "nightly", (
        ("nightly", "Once a night, and when I ask",
         "Looks in the quiet hours while the PC is idle. News can be a day old."),
        ("arrival", "Soon after something arrives",
         "Looks about every hour, so your graphics cards work during the day."),
        ("ask", "Only when I ask", "Nothing is read on its own."),
    )),
    ("on_find", "When Atlas finds something new", "briefing", (
        ("briefing", "Put it in the morning briefing", "One line in your next briefing."),
        ("quiet", "Just keep notes", "You see it only when you ask."),
        ("notify", "Send a notification", "Told when the reading is done."),
    )),
    ("redo", "When a better model can read old things", "ask", (
        ("ask", "Read them again only when I ask", "New things use the new model."),
        ("nightly", "Read them again at night", "A few each night until all are done."),
        ("never", "Never read them again", "Old notes stay as they are."),
    )),
)
_SPEC = {key: (label, default, choices) for key, label, default, choices in SETTINGS}


class LogError(Exception):
    """A plain-words reason the reading log cannot be used."""


# --------------------------------------------------------------------------
#   Where the files are
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    try:
        import jarvis_framework as fw
        return Path(fw.CONFIG_DIR)
    except Exception:                                         # noqa: BLE001
        pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def db_path() -> Path:
    return _config_dir() / DB_FILE


def settings_path() -> Path:
    return _config_dir() / SETTINGS_FILE


# --------------------------------------------------------------------------
#   Settings
# --------------------------------------------------------------------------

_SETTINGS_LOCK = threading.RLock()


def load(path: Optional[Path] = None) -> dict:
    """The settings, every key present. A missing or broken file gives the defaults,
    except that a broken file never switches a paused source back on: it reads as
    `how_often: ask`."""
    out = {key: default for key, _l, default, _c in SETTINGS}
    out.update(paused=[], leave_out={}, last_nightly="", last_briefed=0.0, chat_notes=False,
               email_notes=False)
    p = path or settings_path()
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("not an object")
    except FileNotFoundError:
        return out
    except (OSError, ValueError):
        out["how_often"] = "ask"
        return out
    for key, _label, _default, choices in SETTINGS:
        if raw.get(key) in [c[0] for c in choices]:
            out[key] = raw[key]
    out["paused"] = [str(s) for s in raw.get("paused") or [] if isinstance(s, str)]
    lo = raw.get("leave_out")
    if isinstance(lo, dict):
        out["leave_out"] = {str(k): [str(x) for x in v] for k, v in lo.items() if isinstance(v, list)}
    out["last_nightly"] = str(raw.get("last_nightly") or "")
    out["chat_notes"] = raw.get("chat_notes") is True
    out["email_notes"] = raw.get("email_notes") is True
    try:
        out["last_briefed"] = float(raw.get("last_briefed") or 0)
    except (TypeError, ValueError):
        pass
    return out


def _save(doc: dict, path: Optional[Path] = None) -> None:
    p = path or settings_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _change(fn: Callable[[dict], None], path: Optional[Path] = None) -> dict:
    with _SETTINGS_LOCK:
        doc = load(path)
        fn(doc)
        _save(doc, path)
        return doc


def setting_words(key: str, value: str) -> str:
    label, _default, choices = _SPEC[key]
    name = next(c[1] for c in choices if c[0] == value)
    return f"{label}: {name.lower()}."


def set_setting(key: str, value: str, *, path: Optional[Path] = None) -> str:
    """Change one of the three settings. No card: nothing new may be read, only
    when and how the owner hears about what already may."""
    if key not in _SPEC:
        raise LogError("There is no reading setting by that name.")
    if value not in [c[0] for c in _SPEC[key][2]]:
        names = ", ".join(c[0] for c in _SPEC[key][2])
        raise LogError(f"Choose one of: {names}.")
    _change(lambda d: d.__setitem__(key, value), path)
    if path is None:
        ensure_job()
    return setting_words(key, value)


def pause_source(source: str, paused: bool, *, path: Optional[Path] = None) -> str:
    src = SOURCES.get(source)
    label = src.label if src else source
    def fn(d):
        have = set(d["paused"])
        have.add(source) if paused else have.discard(source)
        d["paused"] = sorted(have)
    _change(fn, path)
    return f"{label}: reading is {'paused' if paused else 'on again'}."


def is_paused(source: str, *, path: Optional[Path] = None) -> bool:
    return source in load(path)["paused"]


def _clean_folder(folder: str) -> str:
    return str(folder or "").replace("\\", "/").strip().strip("/")


def leave_out(source: str, folder: str, *, add: bool = True, path: Optional[Path] = None) -> str:
    """Leave one folder (inside the source) out of reading, or take it back."""
    src = SOURCES.get(source)
    if src is not None and src.leave_item:
        folder = " ".join(str(folder or "").split())[:200]
        if len(folder) < 3:
            raise LogError("Name a sender, like news@shop.com or shop.com.")
    else:
        folder = _clean_folder(folder)
        if not folder or ".." in folder.split("/"):
            raise LogError("Name a folder inside it, like Holidays/Private.")

    def fn(d):
        have = [f for f in d["leave_out"].get(source, []) if f.lower() != folder.lower()]
        if add:
            have.append(folder)
        d["leave_out"][source] = have
    _change(fn, path)
    if add:
        return (f"I will leave {folder} out from the next look, and forget what I made from it then.")
    return f"{folder} is no longer left out."


def left_out(source: str, item: str, *, path: Optional[Path] = None, doc: Optional[dict] = None) -> bool:
    """True when `item` (a /-separated path) is inside a folder the owner left out."""
    doc = doc if doc is not None else load(path)
    low = _clean_folder(item).lower()
    return any(low == f.lower() or low.startswith(f.lower() + "/")
               for f in doc["leave_out"].get(source, []))


# --------------------------------------------------------------------------
#   The log
# --------------------------------------------------------------------------

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v BLOB)",
    "CREATE TABLE IF NOT EXISTS items (source TEXT NOT NULL, ikey TEXT NOT NULL,"
    " fp TEXT NOT NULL DEFAULT '', size INTEGER NOT NULL DEFAULT 0,"
    " mtime_ns INTEGER NOT NULL DEFAULT 0, reader TEXT NOT NULL DEFAULT '',"
    " read_at REAL NOT NULL DEFAULT 0, failed INTEGER NOT NULL DEFAULT 0,"
    " data BLOB NOT NULL, PRIMARY KEY (source, ikey))",
)
_CHECK = "jarvis reading log"

#: fn(source, [item]) - told when rows are removed, so anything made elsewhere
#: from those items (a topic note line) can go too.
ON_FORGET: list = []


class Entry:
    def __init__(self, source: str, row: tuple, data: dict):
        self.source = source
        self.item = data.get("item", "")
        self.made = data.get("made", "")
        self.yours = data.get("yours")
        self.extra = data.get("extra") or {}
        self.why_failed = data.get("why", "")
        _ikey, self.fp, self.size, self.mtime_ns, self.reader, self.read_at, self.failed = row

    @property
    def text(self) -> str:
        """The owner's correction when there is one, else what was read."""
        return self.yours if self.yours is not None else self.made

    @property
    def readable(self) -> bool:
        return bool(self.text)


class Plan:
    """What one look found. `todo` is [(item, why, fingerprint)]."""

    def __init__(self):
        self.todo: list = []
        self.moved: list = []
        self.gone: list = []
        self.unchanged = 0
        self.older = 0


def _default_provider() -> bytes:
    from jarvis_chat_log import CredentialKey
    return CredentialKey(KEY_TARGET)()


class Log:
    def __init__(self, path=None, key_provider: Optional[Callable[[], bytes]] = None):
        self.path = Path(path) if path else db_path()
        self._provider = key_provider or _default_provider
        self._keys = None
        self._lock = threading.RLock()

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(str(self.path), timeout=10)
        for stmt in _SCHEMA:
            c.execute(stmt)
        return c

    def _cipher(self):
        """(AESGCM, the hashing key). Raises LogError with a plain reason."""
        with self._lock:
            if self._keys is not None:
                return self._keys
            if AESGCM is None:
                raise LogError("The encryption package is not installed, so nothing can be remembered "
                               "about what was read.")
            try:
                key = self._provider()
            except Exception as exc:                          # noqa: BLE001
                raise LogError(f"The reading log's key could not be had ({type(exc).__name__}).")
            if not isinstance(key, (bytes, bytearray)) or len(key) != 32:
                raise LogError("The reading log's key is not a 32-byte key.")
            aead = AESGCM(bytes(key))
            with closing(self._connect()) as c:
                row = c.execute("SELECT v FROM meta WHERE k='check'").fetchone()
                if row is None:
                    c.execute("INSERT INTO meta (k, v) VALUES ('check', ?)",
                              (self._seal(aead, {"check": _CHECK}, "check"),))
                    c.commit()
                else:
                    try:
                        ok = self._open(aead, row[0], "check").get("check") == _CHECK
                    except Exception:                         # noqa: BLE001
                        ok = False
                    if not ok:
                        raise LogError("The key in Credential Manager does not open the reading log on "
                                       "this PC.")
            self._keys = (aead, hmac.new(bytes(key), b"reading-log-index", hashlib.sha256).digest())
            return self._keys

    @staticmethod
    def _seal(aead, doc: dict, aad: str) -> bytes:
        nonce = secrets.token_bytes(12)
        return nonce + aead.encrypt(nonce, json.dumps(doc, ensure_ascii=False).encode("utf-8"),
                                    aad.encode("utf-8"))

    @staticmethod
    def _open(aead, blob, aad: str) -> dict:
        blob = bytes(blob)
        return json.loads(aead.decrypt(blob[:12], blob[12:], aad.encode("utf-8")).decode("utf-8"))

    def _hash(self, *parts: str) -> str:
        _aead, k = self._cipher()
        return hmac.new(k, "\0".join(parts).encode("utf-8"), hashlib.sha256).hexdigest()

    def _rows(self, c, source: str) -> dict:
        """item -> Entry for every row of one source."""
        aead, _k = self._cipher()
        out = {}
        for row in c.execute("SELECT ikey, fp, size, mtime_ns, reader, read_at, failed, data "
                             "FROM items WHERE source=?", (source,)):
            data = self._open(aead, row[7], source + "\0" + row[0])
            e = Entry(source, row[:7], data)
            out[e.item] = e
        return out

    def _put(self, c, source: str, item: str, *, fp: str, size: int, mtime_ns: int, reader: str,
             read_at: float, failed: int, data: dict) -> None:
        aead, _k = self._cipher()
        ikey = self._hash(source, item)
        data = dict(data, item=item)
        c.execute("INSERT OR REPLACE INTO items (source, ikey, fp, size, mtime_ns, reader, read_at, "
                  "failed, data) VALUES (?,?,?,?,?,?,?,?,?)",
                  (source, ikey, fp, int(size), int(mtime_ns), reader, float(read_at), int(failed),
                   self._seal(aead, data, source + "\0" + ikey)))

    def _delete(self, c, source: str, item: str) -> None:
        c.execute("DELETE FROM items WHERE source=? AND ikey=?", (source, self._hash(source, item)))

    @staticmethod
    def _data(e: Entry) -> dict:
        return {"item": e.item, "made": e.made, "yours": e.yours, "extra": e.extra, "why": e.why_failed}

    def content_print(self, content: bytes) -> str:
        """The fingerprint of an item's content (keyed, so the file cannot be
        used to check whether a known document was read)."""
        _aead, k = self._cipher()
        return hmac.new(k, content, hashlib.sha256).hexdigest()

    # -- the look --------------------------------------------------------

    def plan(self, source: str, present: dict, *, fingerprint: Callable[[str], str], reader: str = "",
             redo: bool = False, complete: bool = True) -> Plan:
        """What needs reading. `present` is {item: (size, mtime_ns)}: everything the
        source can see now. Renames and deletions are applied here (they cost no
        model); reading is left to the caller, one `note_read` at a time."""
        p = Plan()
        gone_from: list = []
        with self._lock, closing(self._connect()) as c:
            rows = self._rows(c, source)
            gone = {i: e for i, e in rows.items() if i not in present} if complete else {}
            by_print: dict = {}
            for i, e in gone.items():
                if e.fp:
                    by_print.setdefault(e.fp, []).append(i)
            for item, (size, mtime_ns) in present.items():
                e = rows.get(item)
                if e is not None:
                    same = e.size == int(size) and e.mtime_ns == int(mtime_ns)
                    fp = e.fp
                    if not same:
                        try:
                            fp = fingerprint(item)
                        except OSError:
                            continue
                        if fp != e.fp:
                            p.todo.append((item, "changed", fp))
                            continue
                        self._put(c, source, item, fp=fp, size=size, mtime_ns=mtime_ns, reader=e.reader,
                                  read_at=e.read_at, failed=e.failed, data=self._data(e))
                    if e.failed:
                        if e.failed < MAX_TRIES:
                            p.todo.append((item, "retry", fp))
                        continue
                    if reader and e.reader and e.reader != reader and e.yours is None:
                        p.older += 1
                        if redo:
                            p.todo.append((item, "older", fp))
                            continue
                    p.unchanged += 1
                    continue
                try:
                    fp = fingerprint(item)
                except OSError:
                    continue
                if by_print.get(fp):
                    old = by_print[fp].pop()
                    moved = gone.pop(old)
                    self._delete(c, source, old)
                    moved.item = item
                    self._put(c, source, item, fp=fp, size=size, mtime_ns=mtime_ns, reader=moved.reader,
                              read_at=moved.read_at, failed=moved.failed, data=self._data(moved))
                    p.moved.append((old, item))
                    continue
                p.todo.append((item, "new", fp))
            for item in gone:
                self._delete(c, source, item)
                gone_from.append(item)
            c.commit()
        p.gone = gone_from
        self._told(source, gone_from)
        return p

    def note_read(self, source: str, item: str, *, fp: str, size: int, mtime_ns: int, made: str,
                  reader: str = "", extra: Optional[dict] = None, at: Optional[float] = None) -> None:
        with self._lock, closing(self._connect()) as c:
            old = self._rows_one(c, source, item)
            yours = old.yours if old is not None else None
            self._put(c, source, item, fp=fp, size=size, mtime_ns=mtime_ns, reader=reader,
                      read_at=time.time() if at is None else at, failed=0,
                      data={"made": str(made)[:MAX_MADE_CHARS], "yours": yours, "extra": extra or {},
                            "why": ""})
            c.commit()

    def note_failed(self, source: str, item: str, *, fp: str, size: int, mtime_ns: int, why: str,
                    reader: str = "") -> None:
        """It could not be read. Tried again up to MAX_TRIES, then listed, never
        skipped in silence. What was read before is kept."""
        with self._lock, closing(self._connect()) as c:
            old = self._rows_one(c, source, item)
            tries = (old.failed + 1) if old is not None and old.fp == fp else 1
            data = self._data(old) if old is not None else {"made": "", "yours": None, "extra": {}}
            data["why"] = str(why)[:80]
            self._put(c, source, item, fp=fp, size=size, mtime_ns=mtime_ns,
                      reader=old.reader if old is not None else reader,
                      read_at=old.read_at if old is not None else 0.0, failed=tries, data=data)
            c.commit()

    def _rows_one(self, c, source: str, item: str) -> Optional[Entry]:
        aead, _k = self._cipher()
        ikey = self._hash(source, item)
        row = c.execute("SELECT ikey, fp, size, mtime_ns, reader, read_at, failed, data FROM items "
                        "WHERE source=? AND ikey=?", (source, ikey)).fetchone()
        if row is None:
            return None
        return Entry(source, row[:7], self._open(aead, row[7], source + "\0" + ikey))

    def get(self, source: str, item: str) -> Optional[Entry]:
        if not self.path.is_file():
            return None
        with self._lock, closing(self._connect()) as c:
            return self._rows_one(c, source, item)

    def entries(self, source: str) -> list:
        if not self.path.is_file():
            return []
        with self._lock, closing(self._connect()) as c:
            return list(self._rows(c, source).values())

    def correct(self, source: str, item: str, text: Optional[str]) -> bool:
        """The owner's own words for this item. No later read writes over them.
        None takes the correction away."""
        with self._lock, closing(self._connect()) as c:
            e = self._rows_one(c, source, item)
            if e is None:
                return False
            e.yours = None if text is None else str(text)[:MAX_MADE_CHARS]
            self._put(c, source, item, fp=e.fp, size=e.size, mtime_ns=e.mtime_ns, reader=e.reader,
                      read_at=e.read_at, failed=0 if e.yours else e.failed, data=self._data(e))
            c.commit()
        return True

    def forget(self, source: str) -> int:
        """Everything remembered about one source. Needs no key: it only deletes."""
        if not self.path.is_file():
            return 0
        items: list = []
        if ON_FORGET:
            try:
                items = [e.item for e in self.entries(source)]
            except LogError:
                items = []
        with self._lock, closing(self._connect()) as c:
            n = c.execute("DELETE FROM items WHERE source=?", (source,)).rowcount
            c.commit()
            c.execute("VACUUM")
        self._told(source, items)
        return int(n or 0)

    def count(self, source: str) -> int:
        if not self.path.is_file():
            return 0
        with closing(self._connect()) as c:
            return int(c.execute("SELECT COUNT(*) FROM items WHERE source=? AND read_at>0",
                                 (source,)).fetchone()[0])

    def count_failed(self, source: str) -> int:
        if not self.path.is_file():
            return 0
        with closing(self._connect()) as c:
            return int(c.execute("SELECT COUNT(*) FROM items WHERE source=? AND failed>=?",
                                 (source, MAX_TRIES)).fetchone()[0])

    def read_since(self, source: str, since: float) -> int:
        if not self.path.is_file():
            return 0
        with closing(self._connect()) as c:
            return int(c.execute("SELECT COUNT(*) FROM items WHERE source=? AND read_at>?",
                                 (source, float(since))).fetchone()[0])

    def last_read(self, source: str) -> float:
        if not self.path.is_file():
            return 0.0
        with closing(self._connect()) as c:
            row = c.execute("SELECT MAX(read_at) FROM items WHERE source=?", (source,)).fetchone()
        return float(row[0] or 0.0)

    @staticmethod
    def _told(source: str, items: Iterable[str]) -> None:
        items = list(items)
        if not items:
            return
        for fn in list(ON_FORGET):
            try:
                fn(source, items)
            except Exception:                                 # noqa: BLE001
                pass


_LOG: Optional[Log] = None
_LOG_LOCK = threading.Lock()


def get_log() -> Log:
    global _LOG
    with _LOG_LOCK:
        if _LOG is None:
            _LOG = Log()
        return _LOG


# --------------------------------------------------------------------------
#   Sources
# --------------------------------------------------------------------------

FOLDER_HINT = "A folder to leave out, like Holidays/Private"


class Source:
    """One thing Atlas reads in the background.

    run(redo: bool, stop: Callable[[], bool], redo_limit: int) -> {"read": n,
    "removed": n, "failed": n, "note": str}. `redo_limit` caps how many items an
    older model read are read again in this run; 0 means all of them (the
    owner asked). `enabled()` is the source's own switch;
    `things` is its plural noun ("photos"); `older()` counts what an older
    model read."""

    def __init__(self, sid: str, label: str, things: str, run: Callable, enabled: Callable[[], bool],
                 older: Optional[Callable[[], int]] = None, set_on: Optional[Callable] = None,
                 leave_hint: str = FOLDER_HINT, leave_item: bool = False):
        self.id = sid
        self.label = label
        self.things = things
        self.run = run
        self.enabled = enabled
        self.older = older
        #: set_on(on) -> {"ok", "words"}: a source whose own switch is on the
        #: card. None for one switched elsewhere (photo search).
        self.set_on = set_on
        #: What the card asks to leave out ("" hides the box).
        self.leave_hint = leave_hint
        #: True when what is left out is not a folder (an email sender).
        self.leave_item = leave_item


SOURCES: dict = {}


def register_source(sid: str, label: str, things: str, run: Callable, enabled: Callable[[], bool],
                    older: Optional[Callable[[], int]] = None,
                    set_on: Optional[Callable] = None, leave_hint: str = FOLDER_HINT,
                    leave_item: bool = False) -> Source:
    SOURCES[sid] = Source(sid, label, things, run, enabled, older, set_on, leave_hint, leave_item)
    return SOURCES[sid]


def load_sources() -> None:
    import importlib
    for name in SOURCE_MODULES:
        try:
            importlib.import_module(name)
        except Exception:                                     # noqa: BLE001 - not on this PC
            pass
    try:
        import jarvis_screenshot_words                       # noqa: F401 - registers itself
    except Exception:                                         # noqa: BLE001 - not on this PC
        pass


# --------------------------------------------------------------------------
#   One look
# --------------------------------------------------------------------------

def _signals():
    import jarvis_review_modes as RM
    return RM


def may_start(how_often: str, *, signals=None) -> str:
    """"" when an automatic look may start now, else why not."""
    try:
        S = signals or _signals()
        if S._power_mode() != "active":
            return "Atlas is resting"
        if S._chatting():
            return "you are chatting"
        other = S._other_work()
        if other:
            return other
        if how_often == "nightly":
            idle = S.keyboard_idle_seconds()
            if idle is None:
                return "the keyboard cannot be seen"
            if idle < S.IDLE_TO_START_S:
                return "the PC is in use"
            if not S.in_quiet_hours():
                return "it is not quiet hours"
    except Exception:                                         # noqa: BLE001 - never guess "free"
        return "it is not clear whether the PC is free"
    return ""


def should_stop(how_often: str, *, signals=None) -> bool:
    """Ask between items. Live, chatting or resting stop any look; using the PC
    also stops a nightly one."""
    try:
        S = signals or _signals()
        if S._chatting() or S._power_mode() != "active" or S._other_work():
            return True
        if how_often == "nightly":
            idle = S.keyboard_idle_seconds()
            return idle is not None and idle < S.PAUSE_IF_INPUT_WITHIN_S
    except Exception:                                         # noqa: BLE001
        return False
    return False


def found_words(found: dict) -> str:
    """"3 new photos" - counts only, never a name."""
    parts = []
    for sid, n in found.items():
        src = SOURCES.get(sid)
        things = src.things if src else "items"
        if n == 1 and things.endswith("s"):
            things = things[:-1]
        parts.append(f"{n} new or changed {things}")
    return ", ".join(parts)


def _send_notice(words: str) -> bool:
    try:
        import jarvis_schedule as S
        S.get().add_at(NOTICE_KIND, time.time() + 1.0, words, source="reading")
        return True
    except Exception:                                         # noqa: BLE001
        return False


def look(*, now: Optional[float] = None, path: Optional[Path] = None, signals=None,
         notify: Optional[Callable[[str], bool]] = None, sources: Optional[dict] = None) -> dict:
    """The automatic look. Does nothing on "only when I ask"; a nightly one runs
    at most once a day, in the quiet hours, while the PC is idle."""
    doc = load(path)
    how = doc["how_often"]
    if how == "ask":
        return {"ran": False, "why": "only when asked"}
    now = time.time() if now is None else now
    day = time.strftime("%Y-%m-%d", time.localtime(now))
    if how == "nightly" and doc["last_nightly"] == day:
        return {"ran": False, "why": "already looked tonight"}
    why = may_start(how, signals=signals)
    if why:
        return {"ran": False, "why": why}
    if sources is None:
        load_sources()
        sources = SOURCES

    def stop() -> bool:
        return should_stop(how, signals=signals)

    found, cut = {}, False
    for sid, src in list(sources.items()):
        if stop():
            cut = True
            break
        try:
            if sid in doc["paused"] or not src.enabled():
                continue
            got = src.run(doc["redo"] == "nightly", stop, NIGHTLY_REDO_LIMIT) or {}
        except Exception:                                     # noqa: BLE001 - one source never stops the rest
            continue
        if got.get("read"):
            found[sid] = int(got["read"])
    if how == "nightly" and not cut and not stop():
        _change(lambda d: d.__setitem__("last_nightly", day), path)
    if found and doc["on_find"] == "notify":
        (notify or _send_notice)(f"Atlas read {found_words(found)}.")
    return {"ran": True, "found": found}


def briefing_line(*, now: Optional[float] = None, path: Optional[Path] = None, log: Optional[Log] = None,
                  mark: bool = True) -> str:
    """One line for the morning briefing: what was read since the last one. ""
    unless "When Atlas finds something new" is the briefing."""
    doc = load(path)
    if doc["on_find"] != "briefing":
        return ""
    now = time.time() if now is None else now
    since = max(doc["last_briefed"], now - 7 * 86400)
    log = log or get_log()
    load_sources()
    found = {}
    for sid in SOURCES:
        n = log.read_since(sid, since)
        if n:
            found[sid] = n
    if mark:
        _change(lambda d: d.__setitem__("last_briefed", now), path)
    return f"Read since your last briefing: {found_words(found)}." if found else ""


def redo_now(source: str, *, spawn: bool = True) -> str:
    """"Read them again with the newer model" - the owner's own ask."""
    load_sources()
    src = SOURCES.get(source)
    if src is None:
        raise LogError("Atlas does not read that.")
    if not src.enabled():
        return f"{src.label} is off, so there is nothing to read again."
    if spawn:
        threading.Thread(target=src.run, args=(True, lambda: False, 0), daemon=True).start()
    else:
        src.run(True, lambda: False, 0)
    return f"Reading your {src.things} again where an older model read them. Corrections you made are kept."


def read_now(source: str, *, spawn: bool = True) -> str:
    load_sources()
    src = SOURCES.get(source)
    if src is None:
        raise LogError("Atlas does not read that.")
    if not src.enabled():
        return f"{src.label} is off, so nothing was read."
    if is_paused(source):
        return f"Reading is paused for {src.label}."
    if spawn:
        threading.Thread(target=src.run, args=(False, lambda: False, 0), daemon=True).start()
    else:
        src.run(False, lambda: False, 0)
    return f"Looking for new or changed {src.things} now."


def forget(source: str, *, log: Optional[Log] = None) -> str:
    load_sources()
    src = SOURCES.get(source)
    if src is None:
        raise LogError("Atlas does not read that.")
    n = (log or get_log()).forget(source)
    return f"{src.label}: forgot what was read about {n} item(s). Your own files were not touched."


# --------------------------------------------------------------------------
#   The routes (both apps' Settings card)
# --------------------------------------------------------------------------

def view(*, path: Optional[Path] = None, log: Optional[Log] = None) -> dict:
    """What the Settings card draws - from the PC's own lists, so a source added
    later shows up with no app change."""
    load_sources()
    doc = load(path)
    log = log or get_log()
    settings = [{"key": key, "label": label, "value": doc[key],
                 "choices": [{"id": c[0], "label": c[1], "help": c[2]} for c in choices]}
                for key, label, _d, choices in SETTINGS]
    sources = []
    for sid, src in SOURCES.items():
        try:
            on = bool(src.enabled())
            sources.append({
                "id": sid, "label": src.label, "things": src.things, "on": on,
                "paused": sid in doc["paused"], "read": log.count(sid),
                "could_not_read": log.count_failed(sid),
                "older": int(src.older()) if src.older and on else 0,
                "last_read": log.last_read(sid),
                "leave_out": doc["leave_out"].get(sid, []),
                "leave_hint": src.leave_hint,
                "switch": src.set_on is not None})
        except Exception:                                     # noqa: BLE001
            continue
    return {"ok": True, "settings": settings, "sources": sources}


def handle_get(route: str, query: str = "") -> tuple:
    try:
        return 200, view()
    except LogError as exc:
        return 200, {"ok": False, "error": str(exc)}


def handle_post(route: str, body) -> tuple:
    """One change at a time: {"setting","value"} | {"source","on"} | {"source","paused"} |
    {"source","leave_out","add"} | {"source","action": read|redo|forget}."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "send one change"}
    try:
        if "setting" in body:
            words = set_setting(str(body.get("setting")), str(body.get("value")))
        else:
            source = str(body.get("source") or "")
            load_sources()
            if source not in SOURCES:
                return 400, {"ok": False, "error": "Atlas does not read that."}
            if isinstance(body.get("on"), bool) and SOURCES[source].set_on is not None:
                got = SOURCES[source].set_on(body["on"])
                if not got.get("ok"):
                    return 400, {"ok": False, "error": got.get("words", "")}
                words = got.get("words", "")
            elif isinstance(body.get("paused"), bool):
                words = pause_source(source, body["paused"])
            elif isinstance(body.get("leave_out"), str) and isinstance(body.get("add"), bool):
                words = leave_out(source, body["leave_out"], add=body["add"])
            elif body.get("action") == "read":
                words = read_now(source)
            elif body.get("action") == "redo":
                words = redo_now(source)
            elif body.get("action") == "forget":
                words = forget(source)
            else:
                return 400, {"ok": False, "error": "send one change"}
    except LogError as exc:
        return 400, {"ok": False, "error": str(exc)}
    # "message" is what the phone's write reader shows; "words" is the desktop's.
    return 200, {"ok": True, "words": words, "message": words}


def _handler(route: str):
    """The module that answers a route: this one, or a source's notes."""
    import importlib
    import sys
    if route in NOTE_ROUTES:
        return importlib.import_module(NOTE_ROUTES[route])
    return sys.modules[__name__]


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `do_GET`/`do_POST` so /api/reading is answered here, after the
    server's own origin and token checks - no patch."""
    from urllib.parse import urlsplit
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    line = "reading    what Atlas reads in the background (GET/POST /api/reading, /api/chat-notes, /api/email-notes)"
    if getattr(get0, "_jarvis_reading_log", False):
        return line + " (already on)"
    if read_body is None:
        return "reading    NOT ON - the server gave no request reader"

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
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        route = parts.path.rstrip("/")
        if route != STATE_PATH and route not in NOTE_ROUTES:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = _handler(route).handle_get(route, parts.query)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        route = parts.path.rstrip("/")
        if route != STATE_PATH and route not in NOTE_ROUTES:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:
            body = None
        try:
            code, out = _handler(route).handle_post(route, body)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_reading_log = True
    do_POST._jarvis_reading_log = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return line


# --------------------------------------------------------------------------
#   The timer (the one scheduler)
# --------------------------------------------------------------------------

def ensure_job(sched=None) -> str:
    """One quiet hourly look unless "only when I ask". Returns "added", "kept",
    "removed" or ""."""
    try:
        if sched is None:
            import jarvis_schedule
            sched = jarvis_schedule.get()
        have = sched.jobs_of(LOOK_KIND)
        if load()["how_often"] == "ask":
            for jid in have:
                sched.act(jid, "delete")
            return "removed" if have else ""
        if have:
            for jid in have[1:]:
                sched.act(jid, "delete")
            return "kept"
        sched.add_repeat(LOOK_KIND, {"every": "hours", "hours": 1, "start": time.time() + 600},
                         source="reading")
        return "added"
    except Exception:                                         # noqa: BLE001
        return ""


try:
    import jarvis_schedule as _S
    _S.register_kind(LOOK_KIND, "reading check", "Atlas: reading check.", has_text=False,
                     on_fire=lambda _jid: look(), owner_listed=False, notify=False, silent=True,
                     single=True, repeatable=True, plain_repeat=True)
    _S.register_kind(NOTICE_KIND, "reading news", "Atlas: something new was read.", has_text=True,
                     owner_listed=False)
    _S.after_start(lambda: ensure_job())
except Exception:                                             # noqa: BLE001 - scheduler ships beside it
    _S = None
