"""Lock a whole SQLite file (SQLCipher), starting with memory.db (DEF-055).

WHAT THIS IS, IN PLAIN WORDS
    memory.db holds everything Atlas has learned about the owner. It used to be
    an ordinary SQLite file that anything running as the owner's Windows user
    could open. This module can LOCK that file: every page of it, including the
    search index and the meaning-search numbers, is scrambled with AES-256 and
    opens only with a 32-byte key kept in Windows Credential Manager. The key
    is never written beside the file, never logged and never sent anywhere.

WHY THE WHOLE FILE AND NOT JUST THE TEXT COLUMNS
    The 2026-12-10 plan (docs/DESIGN-ENCRYPT-REMAINING-PRIVATE-FILES-2026-12-10.md)
    sealed columns one by one and had to rebuild search in memory. The owner
    chose, on 2026-12-11, to lock the whole file instead: SQLCipher scrambles
    the full-text index (`facts_fts`) and the vectors (`facts_vec`) too, so
    there is no plain copy of a fact left in a side table, and every query the
    store already makes keeps working unchanged. Measured here before building:
    FTS5 and sqlite-vec's vec0 both work inside a locked file, and a search of
    the raw bytes finds none of the words.

WHAT IT DOES AND DOES NOT PROTECT
    It protects a file copied off the disk, a sync folder, a backup taken
    without the key, and casual reading. It does NOT protect against malware
    running as the owner while Atlas is unlocked: that can ask Credential
    Manager for the key too. File name, size and timestamps stay visible.

THE RULES (the same ones chat history keeps)
    * FAIL CLOSED. A locked file with no library, no key or the wrong key is
      "locked" and says why in plain words. It is never read as empty, never
      replaced by a fresh empty file, and never written in plain text.
    * A KEY IS NEVER MADE OVER A LOCKED FILE. A key is made only at the moment
      a plain file is being locked. A locked file whose key is gone cannot be
      opened by anything, so making a new key would only hide that.
    * NO LOCK WITHOUT A VERIFIED BACKUP. `seal()` copies the plain file first,
      compares every table's row count, locks into a NEW file, opens that and
      compares again, and only then swaps the files. Any failure before the
      swap leaves the original untouched; a failure just after it swaps back.
    * THE PLAIN COPY IS KEPT until the owner says to delete it
      (`delete_plain_copies`), because leaving it is the only way a lost key is
      recoverable - and deleting it is the step that makes the lock real. The
      status says so in plain words. It is never deleted while the locked file
      does not open with the key on this PC.

A file is "locked" when it does not start with SQLite's well-known header: a
SQLCipher file starts with random-looking bytes. That test needs no library and
no key, so it is what every other module uses to ask "can I open this normally".

Windows Credential Manager entry: "Jarvis Backend/memory key" (its own entry,
so losing it never loses chat history, the medical record or anything else).
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path
from typing import Callable, Optional

try:                                    # the lock library; optional at import
    import sqlcipher3.dbapi2 as _cipher  # type: ignore
except Exception:                       # not installed: nothing can be locked
    _cipher = None                      # type: ignore

try:
    import jarvis_framework as fw
except Exception:
    fw = None  # type: ignore

#: The Credential Manager entry that holds this file's key.
KEY_TARGET = "Jarvis Backend/memory key"

#: Every plain SQLite file starts with exactly these 16 bytes.
PLAIN_HEADER = b"SQLite format 3\x00"

#: Suffixes the safe lock leaves beside the file. Dated, never overwritten.
PLAIN_COPY_TAG = ".plain."
BACKUP_TAG = ".pre-lock."
TMP_SUFFIX = ".locking.tmp"

#: Row-count tables are compared with this order; the tables the virtual
#: search indexes make for themselves (`*_fts*`, `*_vec*`) are rebuilt by the
#: copy and compared by a real query instead (see `_verify`).
_SKIP_COUNT = ("sqlite_",)


class Locked(Exception):
    """The file is locked and cannot be opened right now. `str(exc)` is a plain
    sentence for the owner: what is missing, and what to do."""


# ---------------------------------------------------------------- the library

def available() -> bool:
    """True when the lock library (sqlcipher3) can be imported."""
    return _cipher is not None


def db_errors() -> tuple:
    """Every database error class a caller should catch: sqlite3's own, plus
    the lock library's (which are separate classes, not subclasses)."""
    return (sqlite3.Error, _cipher.Error) if _cipher is not None else (sqlite3.Error,)


def operational_errors() -> tuple:
    return ((sqlite3.OperationalError, _cipher.OperationalError)
            if _cipher is not None else (sqlite3.OperationalError,))


# ----------------------------------------- a locked file for the other stores

def _to_sqlite(exc):
    """The sqlite3 error that matches a lock-library one, by name, so a store's
    own `except sqlite3.OperationalError` keeps working on a locked file. The
    two libraries' error classes are separate and cannot be joined."""
    cls = getattr(sqlite3, type(exc).__name__, sqlite3.DatabaseError)
    if not (isinstance(cls, type) and issubclass(cls, sqlite3.Error)):
        cls = sqlite3.DatabaseError
    new = cls(*getattr(exc, "args", ()))
    for attr in ("sqlite_errorcode", "sqlite_errorname"):
        if hasattr(exc, attr):
            try:
                setattr(new, attr, getattr(exc, attr))
            except Exception:                              # noqa: BLE001
                pass
    return new


if _cipher is not None:

    def _translated(name):
        base = getattr(_cipher.Cursor, name)

        def call(self, *a, **k):
            try:
                return base(self, *a, **k)
            except _cipher.Error as exc:
                raise _to_sqlite(exc) from None
        call.__name__ = name
        return call

    class _TranslatingCursor(_cipher.Cursor):
        execute = _translated("execute")
        executemany = _translated("executemany")
        executescript = _translated("executescript")
        fetchone = _translated("fetchone")
        fetchmany = _translated("fetchmany")
        fetchall = _translated("fetchall")
        __next__ = _translated("__next__")

    _RF = _cipher.Connection.row_factory

    #: The lock library's own connection class under a plain name: this is NOT a
    #: sqlite3.Connection subclass, so test_sqlite_close_guard.py's "one module
    #: defines one" rule (jarvis_sqlite.py) is untouched.
    _CipherBase = _cipher.Connection

    class ClosingConnection(_CipherBase):
        """A locked-file connection that behaves like jarvis_sqlite's closing
        sqlite3 one: `with ... as c:` commits and then CLOSES it; errors are
        sqlite3's classes; `row_factory = sqlite3.Row` is accepted."""

        def cursor(self, factory=_TranslatingCursor):
            return super().cursor(factory)

        def execute(self, *a, **k):
            return self.cursor().execute(*a, **k)

        def executemany(self, *a, **k):
            return self.cursor().executemany(*a, **k)

        def executescript(self, *a, **k):
            return self.cursor().executescript(*a, **k)

        def commit(self):
            try:
                return super().commit()
            except _cipher.Error as exc:
                raise _to_sqlite(exc) from None

        def rollback(self):
            try:
                return super().rollback()
            except _cipher.Error as exc:
                raise _to_sqlite(exc) from None

        @property
        def row_factory(self):
            return _RF.__get__(self)

        @row_factory.setter
        def row_factory(self, value):
            _RF.__set__(self, _cipher.Row if value is sqlite3.Row else value)

        def __exit__(self, *exc):
            try:
                return super().__exit__(*exc)
            finally:
                self.close()


def locked_connect(path, *, timeout: float = 30, isolation_level="",
                   store_factory: Optional[Callable] = None):
    """For the stores that open their own file: None when `path` is NOT locked
    (open it as you always did), otherwise a keyed, closing, error-translating
    connection - or `Locked` with a plain-words reason. Never an empty file."""
    p = Path(path)
    if state(p) != "locked":
        return None
    if _cipher is None:
        raise Locked(f"{_what(p)} is locked, but the lock library (sqlcipher3) is not "
                     "installed on this PC, so it cannot be read. Nothing was "
                     "changed. Install the backend's requirements again.")
    key = key_for(p, store_factory)
    c = _cipher.connect(str(p), timeout=timeout, isolation_level=isolation_level,
                        factory=ClosingConnection)
    try:
        c.execute(_pragma_key(key))
        c.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except sqlite3.Error:
        with contextlib.suppress(Exception):
            c.close()
        _KEY_CACHE.pop(target_for(p), None)
        raise Locked(f"{_what(p)} is locked and the key on this PC does not open it "
                     "(it may belong to another copy). Nothing was changed and "
                     "nothing new was written.") from None
    return c


# ------------------------------------------------------------------ the state

def state(path) -> str:
    """"missing", "plain" (a normal SQLite file, or an empty one) or "locked".

    Reads 16 bytes and nothing else: no library, no key, no connection."""
    p = Path(path)
    try:
        if not p.is_file():
            return "missing"
        with open(p, "rb") as fh:
            head = fh.read(16)
    except OSError:
        return "missing"
    if head == b"" or head == PLAIN_HEADER:
        return "plain"
    return "locked"


def is_locked(path) -> bool:
    return state(path) == "locked"


# --------------------------------------------------------------------- the key

#: A key-store factory every call uses when none is passed. None in production
#: (Credential Manager); the test suites set it to a fake.
_default_factory: Optional[Callable] = None


#: The files this module may lock besides memory.db, each with its OWN key (a
#: lost key never loses another file). 2026-12-11, the owner's "lock the rest".
PRIVATE_FILES = ("schedule.db", "habits.db", "mood.db", "receipts.db", "corrections.db",
                 # The "Write like me" samples (2026-12-27). Locked by its own
                 # module as soon as it is used, so it is not in LOCKABLE below.
                 "voiceprint.db")


def target_for(path) -> str:
    """The Credential Manager entry for the file at `path`: memory.db keeps
    "Jarvis Backend/memory key"; every other file has "Jarvis Backend/<name> key"
    (schedule, habits, mood, receipts), so losing one key loses one file."""
    name = Path(path).name.lower() if path else "memory.db"
    if name in ("memory.db", ""):
        return KEY_TARGET
    stem = name[:-3] if name.endswith(".db") else name
    return f"Jarvis Backend/{stem} key"


def _credential(store_factory: Optional[Callable] = None, path=None):
    store_factory = store_factory or _default_factory
    try:
        import jarvis_chat_log as _cl
    except Exception:
        raise Locked("jarvis_chat_log.py is not installed, so the memory key "
                     "cannot be kept in Credential Manager") from None
    return _cl.CredentialKey(target_for(path), store_factory), _cl.KeyUnavailable


def existing_key(store_factory: Optional[Callable] = None, path=None) -> Optional[bytes]:
    """The memory key already on this PC (32 bytes), or None. READ-ONLY: it
    never makes a key. Raises `Locked` when Credential Manager cannot be used,
    so "no key" and "cannot ask" stay different answers."""
    cred, unavailable = _credential(store_factory, path)
    try:
        return cred.get_existing()
    except unavailable as exc:
        raise Locked(str(exc).replace("chat history key", "memory key")) from None


def _make_key(store_factory: Optional[Callable] = None, path=None) -> bytes:
    cred, unavailable = _credential(store_factory, path)
    try:
        return cred()
    except unavailable as exc:
        raise Locked(str(exc).replace("chat history key", "memory key")) from None


def _what(path) -> str:
    """The owner's word for the file: "Memory", "Reminders", ..."""
    return {"memory.db": "Memory", "schedule.db": "Reminders", "habits.db": "Habits",
            "mood.db": "Mood notes", "receipts.db": "Receipts",
            "voiceprint.db": "Writing samples",
            "corrections.db": "The corrections notebook"}.get(
        Path(path).name.lower(), Path(path).name)


#: Keys already read from Credential Manager this run, by entry name. Every query opens
#: a fresh connection, and asking Windows for the key each time is an operating-system
#: call per query. Only used with the real store (no test factory), and dropped the
#: moment a key fails to open its file, so a replaced key is read again.
_KEY_CACHE: dict = {}
_REAL_CREDENTIAL = _credential   # a suite that swaps the key store in is never cached


def forget_cached_keys() -> None:
    _KEY_CACHE.clear()


def key_for(path, store_factory: Optional[Callable] = None) -> bytes:
    """The key that opens the locked file at `path`. Never makes one."""
    use_cache = (store_factory is None and _default_factory is None
                 and _credential is _REAL_CREDENTIAL)
    name = target_for(path)
    if use_cache and name in _KEY_CACHE:
        return _KEY_CACHE[name]
    key = existing_key(store_factory, path)
    if key is None:
        raise Locked(
            f"{_what(path)} is locked and its key is not on this PC, so it cannot be "
            "read. Nothing was changed and nothing new was written. Restore the "
            "key from a backup made on the PC that locked it, or restore the "
            f"plain copy kept beside {Path(path).name} if one still exists.")
    if use_cache:
        _KEY_CACHE[name] = key
    return key


def _pragma_key(key: bytes) -> str:
    # A RAW key ("x'<64 hex>'"), so SQLCipher skips its slow password-to-key
    # step on every connection. The store opens a connection per call.
    return 'PRAGMA key = "x\'%s\'"' % bytes(key).hex()


# ----------------------------------------------------------------- connections

def connect(path, *, timeout: float = 30, isolation_level=None,
            store_factory: Optional[Callable] = None):
    """A connection to `path`, locked or not.

    A plain file gets an ordinary sqlite3 connection (exactly what callers had
    before). A locked file gets a SQLCipher connection, keyed and PROVED: one
    read that fails with a wrong key is turned into `Locked`. `row_factory` is
    set to the matching Row class, because sqlite3.Row will not take a
    SQLCipher cursor."""
    p = Path(path)
    if state(p) != "locked":
        c = sqlite3.connect(p, timeout=timeout, isolation_level=isolation_level)
        c.row_factory = sqlite3.Row
        return c
    if _cipher is None:
        raise Locked(f"{_what(p)} is locked, but the lock library (sqlcipher3) is not "
                     "installed on this PC, so it cannot be read. Nothing was "
                     "changed. Install the backend's requirements again.")
    key = key_for(p, store_factory)
    c = _cipher.connect(str(p), timeout=timeout, isolation_level=isolation_level)
    try:
        c.execute(_pragma_key(key))
        c.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except _cipher.Error:
        with contextlib.suppress(Exception):
            c.close()
        _KEY_CACHE.pop(target_for(p), None)
        raise Locked(f"{_what(p)} is locked and the key on this PC does not open it "
                     "(it may belong to another copy). Nothing was changed and "
                     "nothing new was written.") from None
    c.row_factory = _cipher.Row
    return c


@contextlib.contextmanager
def _open_plain(path):
    c = sqlite3.connect(str(path), timeout=30)
    try:
        yield c
    finally:
        c.close()


# ------------------------------------------------------------------ comparisons

def _tables(c) -> list:
    return [r[0] for r in c.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def _table_digest(c, table: str) -> tuple:
    """(row count, sha256 of every row in a stable order). Virtual tables that
    cannot be read this way give (None, None) and are skipped by the caller."""
    h = hashlib.sha256()
    n = 0
    try:
        for row in c.execute(f'SELECT * FROM "{table}" ORDER BY 1'):
            h.update(repr(tuple(row)).encode("utf-8", "surrogatepass"))
            n += 1
    except db_errors():
        return None, None
    return n, h.hexdigest()


def _fingerprint(c) -> dict:
    out = {}
    for t in _tables(c):
        # facts_fts' shadow tables and the vec0 shadow tables differ in page
        # layout between a copy and an original; their CONTENT is compared by
        # the query check in _verify, not byte for byte here.
        if "_fts_" in t or t.endswith("_fts") or "_vec" in t or t.startswith("facts_fts"):
            continue
        out[t] = _table_digest(c, t)
    return out


# -------------------------------------------------------------- the safe lock

def _stamp(now: Optional[float] = None) -> str:
    return time.strftime("%Y%m%d-%H%M%S", time.localtime(now or time.time()))


def _sidecars(p: Path):
    for suf in ("-wal", "-shm", "-journal"):
        yield p.with_name(p.name + suf)


def _rm(p: Path) -> None:
    with contextlib.suppress(OSError):
        p.unlink()


def _checkpoint_and_close(path: Path) -> None:
    """Fold the write-ahead log into the file, so the copy below sees everything."""
    try:
        c = sqlite3.connect(str(path), timeout=10)
        try:
            c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            c.close()
    except sqlite3.Error:
        pass


def _still_in_use(path: Path) -> bool:
    """True when words are still waiting in SQLite's side file after
    `_checkpoint_and_close`: somebody has the database open, and those words
    would be missing from the plain copy the lock keeps."""
    try:
        return path.with_name(path.name + "-wal").stat().st_size > 0
    except OSError:
        return False


def _keep_copy(src: Path, dest: Path) -> None:
    """Copy `src` byte for byte and make sure it has reached the disk, so a
    power cut cannot leave a kept copy that is only a name."""
    shutil.copyfile(src, dest)
    with open(dest, "r+b") as fh:
        os.fsync(fh.fileno())


def _load_vec(c) -> None:
    """The vector-search extension is per connection. Best effort: a file with
    no vec0 tables does not need it."""
    try:
        import sqlite_vec  # type: ignore
        c.enable_load_extension(True)
        sqlite_vec.load(c)
        c.enable_load_extension(False)
    except Exception:
        pass


def _export(src_conn, dest: Path, key: Optional[bytes]) -> None:
    """Copy everything in an open connection into a new file at `dest`, locked
    with `key` (or plain when key is None), with SQLCipher's own export."""
    key_sql = ("x'%s'" % bytes(key).hex()) if key is not None else ""
    src_conn.execute("ATTACH DATABASE ? AS target KEY ?", (str(dest), key_sql))
    try:
        src_conn.execute("SELECT sqlcipher_export('target')").fetchone()
    finally:
        src_conn.execute("DETACH DATABASE target")


def _verify(a, b, *, queries=()) -> Optional[str]:
    """None when two open connections hold the same rows, else a plain reason."""
    fa, fb = _fingerprint(a), _fingerprint(b)
    if set(fa) != set(fb):
        return "the copy has different tables (%s)" % ", ".join(
            sorted(set(fa) ^ set(fb))[:5])
    for t in fa:
        if fa[t] != fb[t]:
            return f"table {t} differs between the original and the copy"
    for sql in queries:
        try:
            ra = [tuple(r) for r in a.execute(sql)]
            rb = [tuple(r) for r in b.execute(sql)]
        except db_errors():
            continue
        if ra != rb:
            return "a search answered differently on the copy"
    ia = b.execute("PRAGMA integrity_check").fetchone()
    if not ia or str(ia[0]) != "ok":
        return "the copy did not pass SQLite's own integrity check"
    return None


#: Searches both sides must answer identically before the swap. Skipped
#: quietly when the file has no such table (a different database).
_CHECK_QUERIES = (
    "SELECT rowid FROM facts_fts WHERE facts_fts MATCH 'the' ORDER BY rowid LIMIT 50",
)


def seal(path, *, store_factory: Optional[Callable] = None,
         now: Optional[float] = None) -> dict:
    """Lock the plain file at `path`. Returns {"ok": bool, "message": str, ...}.

    Never raises for an expected problem; a failure leaves the original file
    exactly as it was (or swaps it straight back) and says why. The caller must
    be the only thing using the file: close the store first (Windows will
    refuse the swap otherwise, and that refusal is reported, not hidden)."""
    p = Path(path)
    st = state(p)
    if st == "locked":
        return {"ok": True, "changed": False, "message": f"{_what(p)} is already locked."}
    if st == "missing":
        return {"ok": False, "changed": False, "message": f"There is no {_what(p).lower()} file to lock yet."}
    if _cipher is None:
        return {"ok": False, "changed": False,
                "message": "The lock library (sqlcipher3) is not installed, so "
                           "nothing was changed. Install the backend's requirements."}
    stamp = _stamp(now)
    backup = p.with_name(p.name + BACKUP_TAG + stamp)
    tmp = p.with_name(p.name + TMP_SUFFIX)
    plain_keep = p.with_name(p.name + PLAIN_COPY_TAG + stamp)
    try:
        key = existing_key(store_factory, p) or _make_key(store_factory, p)
    except Locked as exc:
        return {"ok": False, "changed": False, "message": str(exc)}
    _rm(tmp)
    try:
        _checkpoint_and_close(p)
        if _still_in_use(p):
            return {"ok": False, "changed": False, "retry": True,
                    "message": "Nothing was changed: the file is in use (close Atlas "
                               "and try again)."}
        # 1. a verified backup, by SQLite's own online backup
        src = sqlite3.connect(str(p), timeout=30)
        try:
            bk = sqlite3.connect(str(backup))
            try:
                src.backup(bk)
            finally:
                bk.close()
        finally:
            src.close()
        # 2. lock into a NEW file
        c = _cipher.connect(str(p), timeout=30)
        try:
            _load_vec(c)
            _export(c, tmp, key)
        finally:
            c.close()
        # 3. open the new file with the key and compare, row for row
        with _open_plain(backup) as a:
            _load_vec(a)
            b = _cipher.connect(str(tmp), timeout=30)
            try:
                b.execute(_pragma_key(key))
                _load_vec(b)
                why = _verify(a, b, queries=_CHECK_QUERIES)
            finally:
                b.close()
        if why:
            _rm(tmp)
            return {"ok": False, "changed": False, "backup": str(backup),
                    "message": f"Nothing was changed: {why}."}
        _keep_copy(p, plain_keep)        # the original, byte for byte, kept beside it
    except Locked:
        raise
    except (OSError, *db_errors()) as exc:
        _rm(tmp)
        _rm(plain_keep)
        return {"ok": False, "changed": False,
                "message": f"Nothing was changed: the lock could not be made "
                           f"({type(exc).__name__})."}
    # 4. swap in ONE step, and swap back if the new file will not open. The plain
    #    file used to be moved away first, so a power cut between the two moves
    #    left nothing here and the next start made a fresh EMPTY file.
    try:
        for s in _sidecars(p):
            _rm(s)
        os.replace(tmp, p)
    except OSError as exc:           # `p` itself was never moved
        _rm(tmp)
        _rm(plain_keep)
        return {"ok": False, "changed": False, "retry": True,
                "message": "Nothing was changed: the file is in use (close Atlas "
                           f"and try again) ({type(exc).__name__})."}
    try:
        t = connect(p, store_factory=store_factory)
        try:
            t.execute("SELECT count(*) FROM sqlite_master").fetchone()
        finally:
            t.close()
    except Exception:
        with contextlib.suppress(OSError):
            shutil.copyfile(p, p.with_name(p.name + ".failed-lock"))
            os.replace(plain_keep, p)
        return {"ok": False, "changed": False,
                "message": "The locked file would not open, so the original was "
                           "put back. Nothing was lost."}
    _rm(backup)                      # the kept original is the same bytes
    return {"ok": True, "changed": True,
            "plain_copy": str(plain_keep),
            "message": f"{_what(p)} is locked. A plain copy was kept beside it, "
                       "because it is the only way back if the key is ever "
                       "lost. Delete the plain copies once you have a backup "
                       "that carries the key - until then the lock only "
                       "protects against someone who finds the new file."}


def unseal(path, *, store_factory: Optional[Callable] = None,
           now: Optional[float] = None) -> dict:
    """Take the lock off: the same steps in reverse, with the same checks."""
    p = Path(path)
    st = state(p)
    if st != "locked":
        return {"ok": True, "changed": False, "message": f"{_what(p)} is not locked."}
    stamp = _stamp(now)
    tmp = p.with_name(p.name + TMP_SUFFIX)
    keep = p.with_name(p.name + ".locked." + stamp)
    try:
        key = key_for(p, store_factory)
        _rm(tmp)
        c = connect(p, store_factory=store_factory)
        try:
            c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            _load_vec(c)
            _export(c, tmp, None)
            _load_vec(c)
            with _open_plain(tmp) as b:
                _load_vec(b)
                why = _verify(c, b, queries=_CHECK_QUERIES)
        finally:
            c.close()
        if why:
            _rm(tmp)
            return {"ok": False, "changed": False, "message": f"Nothing was changed: {why}."}
        del key
        for s in _sidecars(p):
            _rm(s)
        try:
            _keep_copy(p, keep)          # a copy, so `p` is never missing
            os.replace(tmp, p)
        except OSError as exc:
            _rm(keep)                # `p` itself was never moved
            _rm(tmp)
            return {"ok": False, "changed": False, "retry": True,
                    "message": "Nothing was changed: the file is in use (close Atlas "
                               f"and try again) ({type(exc).__name__})."}
    except Locked as exc:
        _rm(tmp)
        return {"ok": False, "changed": False, "message": str(exc)}
    except (OSError, *db_errors()) as exc:
        _rm(tmp)
        return {"ok": False, "changed": False,
                "message": f"Nothing was changed ({type(exc).__name__})."}
    return {"ok": True, "changed": True, "locked_copy": str(keep),
            "message": f"{_what(p)} is no longer locked."}


# --------------------------------------------------------------- plain copies

def plain_copies(path) -> list:
    """Every plain copy the lock left beside `path` (the kept original and the
    pre-lock backups). A plain copy defeats the lock, so these are LISTED to
    the owner, never silently kept out of sight."""
    p = Path(path)
    out = []
    with contextlib.suppress(OSError):
        for f in sorted(p.parent.iterdir()):
            if f.name.startswith(p.name) and (PLAIN_COPY_TAG in f.name[len(p.name):]
                                               or BACKUP_TAG in f.name[len(p.name):]):
                out.append(f)
    return out


def opens(path, store_factory: Optional[Callable] = None) -> Optional[str]:
    """None when the locked file at `path` opens with the key on this PC and
    passes its own checks, else why not, in plain words. Read-only."""
    p = Path(path)
    try:
        c = connect(p, store_factory=store_factory)
        try:
            _load_vec(c)
            # The lock library's own check reads every page; it answers one row
            # for each page that is wrong, and none when all is well.
            if c.execute("PRAGMA cipher_integrity_check").fetchone():
                return f"{_what(p)} is locked, but part of the file is damaged."
            got = c.execute("PRAGMA integrity_check").fetchone()
            if not got or str(got[0]) != "ok":
                return f"{_what(p)} is locked, but the file did not pass its own check."
        finally:
            c.close()
    except Locked as exc:
        return str(exc)
    except (OSError, *db_errors()) as exc:
        return f"{_what(p)} is locked, but it could not be read ({type(exc).__name__})."
    return None


def delete_plain_copies(path, store_factory: Optional[Callable] = None) -> dict:
    """Overwrite then delete every plain copy. Only ever called on the owner's
    say-so. Refuses while the live file is not locked (the copy would be the
    only one left), and while the locked file does not open and pass its own
    check with the key on this PC (the copy would be the only way back)."""
    p = Path(path)
    if state(p) != "locked":
        return {"ok": False, "deleted": 0,
                "message": f"{_what(p)} is not locked, so the plain copy is the only "
                           "copy and was kept."}
    why = opens(p, store_factory)
    if why:
        return {"ok": False, "deleted": 0,
                "message": f"{why} The plain copy may be the only way back, so it was kept."}
    n = 0
    for f in plain_copies(p):
        try:
            size = f.stat().st_size
            with open(f, "r+b") as fh:
                fh.write(b"\x00" * size)
                fh.flush()
                os.fsync(fh.fileno())
            f.unlink()
            n += 1
        except OSError:
            continue
    return {"ok": True, "deleted": n,
            "message": f"Deleted {n} plain cop{'y' if n == 1 else 'ies'}."}


# ---------------------------------------------------------------------- reading

def plain_snapshot(src, dest) -> bool:
    """A plain, safe-while-running copy of `src` (locked or not) at `dest`.
    The backup archive is itself encrypted, so a plain copy INSIDE it is fine;
    restoring it gives a plain file that is offered for locking again. False,
    never an exception, when it cannot be made."""
    s, d = Path(src), Path(dest)
    try:
        if state(s) != "locked":
            a = sqlite3.connect(str(s), timeout=30)
            try:
                b = sqlite3.connect(str(d))
                try:
                    a.backup(b)
                finally:
                    b.close()
            finally:
                a.close()
        else:
            c = connect(s)
            try:
                _load_vec(c)
                _rm(d)
                _export(c, d, None)
            finally:
                c.close()
        return d.is_file()
    except (Locked, OSError, *db_errors()):
        return False


def status(path, store_factory: Optional[Callable] = None) -> dict:
    """What the owner is told (Settings, both apps, the field-test log)."""
    p = Path(path)
    st = state(p)
    try:
        has_key = existing_key(store_factory, p) is not None
        key_note = ""
    except Locked as exc:
        has_key, key_note = False, str(exc)
    copies = plain_copies(p)
    if st == "missing":
        words = f"No {_what(p).lower()} file yet."
    elif st == "plain":
        words = f"{_what(p)} is stored as a plain file on this PC."
    elif not available():
        words = f"{_what(p)} is locked, but the lock library is missing, so it cannot be read."
    elif not has_key:
        words = f"{_what(p)} is locked and its key is missing from this PC."
    else:
        words = f"{_what(p)} is locked on this PC."
        if copies:
            words += (f" {len(copies)} plain cop{'y is' if len(copies) == 1 else 'ies are'} "
                      "still beside it; delete them once you have a backup.")
    return {"state": st, "locked": st == "locked", "library": available(),
            "key": has_key, "key_note": key_note,
            "plain_copies": [f.name for f in copies], "message": words}


def wanted() -> bool:
    """Has the owner switched memory locking on? `[memory] encrypt` in
    jarvis-framework.toml, OFF by default; JARVIS_MEMORY_ENCRYPT=1/0 overrides
    it (the tests, and a quick way to turn it off)."""
    env = (os.environ.get("JARVIS_MEMORY_ENCRYPT") or "").strip().lower()
    if env in ("1", "true", "yes", "on"):
        return True
    if env in ("0", "false", "no", "off"):
        return False
    try:
        return bool(fw.load_framework().get("memory", {}).get("encrypt", False))
    except Exception:
        return False


def lock_if_wanted(path, store_factory: Optional[Callable] = None) -> Optional[dict]:
    """The one call a store makes before it opens its file: if locking is on
    and the file is plain, lock it now (nothing has it open yet). None when
    there was nothing to do."""
    if not wanted() or state(path) != "plain":
        return None
    if not Path(path).is_file() or Path(path).stat().st_size == 0:
        return None
    return seal(path, store_factory=store_factory)


# --------------------------------------------- the owner's tap: a pending change

#: The files the owner can lock from the apps: (id, the owner's word for it, file
#: name, the environment variable that moves it - the stores' own, for the tests).
LOCKABLE = (
    ("memory", "Memory", "memory.db", "JARVIS_MEMORY_DB"),
    ("schedule", "Reminders and to-dos", "schedule.db", "JARVIS_SCHEDULE_DB"),
    ("habits", "Habits", "habits.db", "JARVIS_HABITS_DB"),
    ("mood", "Mood notes", "mood.db", "JARVIS_MOOD_DB"),
    ("receipts", "Receipts", "receipts.db", "JARVIS_RECEIPTS_DB"),
    ("corrections", "The corrections notebook", "corrections.db", "JARVIS_CORRECTIONS_DB"),
)

PENDING_NAME = "lock-pending.json"
LAST_NAME = "lock-last.json"


def lockable_ids() -> tuple:
    return tuple(x[0] for x in LOCKABLE)


def path_of(file_id) -> Optional[Path]:
    """Where a lockable file is on this PC, or None for an id that is not one.
    The same place its own store reads (its environment variable, else the
    settings folder)."""
    for ident, _title, name, env in LOCKABLE:
        if ident == file_id:
            val = (os.environ.get(env) or "").strip()
            return Path(os.path.expanduser(val)) if val else _config_folder() / name
    return None


def can_be_locked(path) -> bool:
    """Is this one of the files in `LOCKABLE`, by name or by its real place?"""
    p = Path(path)
    if p.name.lower() in {x[2] for x in LOCKABLE}:
        return True
    here = os.path.normcase(os.path.abspath(p))
    return any(q is not None and os.path.normcase(os.path.abspath(q)) == here
               for q in map(path_of, lockable_ids()))


def _read_json(p: Path) -> dict:
    try:
        import json
        doc = json.loads(p.read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_json(p: Path, doc: dict) -> None:
    import json
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(doc), encoding="utf-8")
    os.replace(tmp, p)


def pending_changes() -> dict:
    """{file id: "lock" | "unlock"} - what the owner said yes to and Atlas has
    not done yet. Holds ids and two words, nothing else, never a key."""
    raw = _read_json(_config_folder() / PENDING_NAME)
    return {k: v for k, v in raw.items() if k in lockable_ids() and v in ("lock", "unlock")}


def add_pending(file_id: str, change: str) -> None:
    """Record the owner's yes. Only the approval card's yes calls this."""
    doc = pending_changes()
    doc[file_id] = change
    _write_json(_config_folder() / PENDING_NAME, doc)


def last_results() -> dict:
    raw = _read_json(_config_folder() / LAST_NAME)
    return {k: v for k, v in raw.items() if k in lockable_ids() and isinstance(v, dict)}


_APPLIED = [False]


def apply_pending(force: bool = False) -> list:
    """Do what the owner approved, at the one moment nothing else has the files
    open: Atlas starting. Once per run (`force` for the tests). A change that
    could not be made because a file was in use stays pending for the next
    start; anything else is recorded in lock-last.json and cleared. Never
    raises, and never touches a file nobody approved."""
    if _APPLIED[0] and not force:
        return []
    _APPLIED[0] = True
    try:
        todo = pending_changes()
    except Exception:                                      # noqa: BLE001
        return []
    if not todo:
        return []
    done, keep, last = [], {}, last_results()
    for ident, change in todo.items():
        p = path_of(ident)
        try:
            r = seal(p) if change == "lock" else unseal(p)
        except Exception as exc:                           # noqa: BLE001 - reported, not raised
            r = {"ok": False, "changed": False, "message": f"Nothing was changed ({type(exc).__name__})."}
        if not r.get("ok") and r.get("retry"):
            keep[ident] = change
        last[ident] = {"change": change, "ok": bool(r.get("ok")), "message": str(r.get("message", ""))[:400],
                       "at": time.time()}
        done.append((ident, r))
    try:
        _write_json(_config_folder() / PENDING_NAME, keep)
        _write_json(_config_folder() / LAST_NAME, last)
    except OSError:
        pass
    return done


def _config_folder() -> Path:
    if fw is not None and getattr(fw, "CONFIG_DIR", None):
        return Path(fw.CONFIG_DIR)
    return Path(os.environ.get("OPENJARVIS_CONFIG_DIR")
                or os.environ.get("JARVIS_CONFIG_DIR")
                or (Path.home() / ".openjarvis"))


def _main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(
        description="Lock or unlock Atlas's private files (memory.db, schedule.db, "
                    "habits.db, mood.db, receipts.db). Close Atlas first.")
    ap.add_argument("action", choices=("status", "lock", "unlock", "delete-plain-copies"))
    ap.add_argument("--file", default=None, help="one file; default memory.db")
    ap.add_argument("--all", action="store_true",
                    help="memory.db, schedule.db, habits.db, mood.db and receipts.db")
    a = ap.parse_args(argv)
    fn = {"status": status, "lock": seal, "unlock": unseal,
          "delete-plain-copies": delete_plain_copies}[a.action]
    if a.all:
        folder = _config_folder()
        paths = [str(folder / n) for n in ("memory.db",) + PRIVATE_FILES]
    elif a.file:
        paths = [a.file]
    else:
        # Not imported from jarvis_memory on purpose: this module must not be a
        # "learner" (test_learning_exclusion.py), because it holds the keys of
        # the habits and mood files.
        paths = [os.environ.get("JARVIS_MEMORY_DB") or str(_config_folder() / "memory.db")]
    code = 0
    for path in paths:
        r = fn(path)
        print(f"{Path(path).name}: {r.get('message', r)}")
        if not r.get("ok", True):
            code = 1
    return code


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
