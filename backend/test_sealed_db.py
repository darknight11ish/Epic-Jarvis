"""test_sealed_db.py - memory.db can be LOCKED as a whole file (DEF-055).

    python3 backend/test_sealed_db.py

The owner's choice of 2026-12-11: lock the whole memory file with SQLCipher.
jarvis_sealed_db.py does the locking; rebuilt/jarvis_memory.py opens through it;
jarvis_backup.py and jarvis_data_health.py know a locked file when they meet one.

Proved here, against real files in a temp folder, with a fake key store (the
suite never touches the real Credential Manager):

  * a plain memory file is locked by seal(): the raw bytes then hold none of the
    words (not in the file and not in its -wal), and the file no longer starts
    with SQLite's header;
  * everything still works through MemoryStore afterwards: the rows, keyword
    search (facts_fts) and meaning search (facts_vec) answer as before;
  * FAIL CLOSED: no key, a wrong key and a missing library each say why in
    plain words and write nothing - and never start a fresh empty file;
  * a key is never made over a locked file;
  * the safe lock: a failure before the swap leaves the original byte for
    byte, and a locked file that will not open is swapped back;
  * unseal() gives the same rows back;
  * the switch: `[memory] encrypt` is off by default and a store does not lock
    anything until it is on;
  * the plain copy is listed, and deleting it is refused while memory is plain;
  * the backup snapshot of a locked file is a readable plain copy, so a backup
    never silently drops memory.

No pytest, no network, no model. Skipped (said out loud, never passed) when
sqlcipher3 is not installed on this machine.
"""
from __future__ import annotations

import base64
import json
import os
import sqlite3
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-sealed-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "cfg")
os.environ.pop("JARVIS_MEMORY_ENCRYPT", None)

from _where import REPO, require_shipped  # noqa: E402

require_shipped("rebuilt/jarvis_memory.py", "jarvis_sealed_db.py", "jarvis_chat_log.py",
                "jarvis_backup.py", "jarvis_data_health.py", "jarvis_habits.py", "jarvis_mood.py",
                "jarvis_receipts.py", "jarvis_schedule.py", "jarvis_sqlite.py")

try:
    import jarvis_memory as M
except ImportError:
    sys.path.append(str(REPO / "backend" / "rebuilt"))
    import jarvis_memory as M
import jarvis_sealed_db as S  # noqa: E402

PASSED, FAILED, SKIPPED = [], [], []
SECRET = "Zorblaxine"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class FakeStore:
    """Stands in for jarvis_token_store.WindowsStore: one text value in memory."""

    def __init__(self, shared: dict):
        self.d = shared

    def read(self):
        return self.d.get("v")

    def write(self, text):
        self.d["v"] = text


def keystore():
    shared: dict = {}
    return shared, (lambda: FakeStore(shared))


class Emb(M.Embedder):
    name, dim, semantic = "sealed-test-v1", 8, True

    def embed(self, texts):
        return [[1.0 + ((hash(t) >> i) & 1) for i in range(self.dim)] for t in texts]


_N = [0]


def fresh(name):
    _N[0] += 1
    d = _TMP / f"{name}-{_N[0]}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def make_store(d, factory=None):
    st = M.MemoryStore(path=d / "memory.db", embedder=Emb())
    M._store = st
    return st


def fill(st):
    st.add(f"The owner is allergic to {SECRET} and keeps the pills in the blue drawer")
    for i in range(30):
        st.add(f"filler fact number {i} about tea and biscuits")


def raw_hits(path: Path, needle: str) -> int:
    n = 0
    for suffix in ("", "-wal", "-shm"):
        f = Path(str(path) + suffix)
        if f.is_file():
            n += f.read_bytes().lower().count(needle.lower().encode())
    return n


def rows(path, factory=None) -> list:
    c = S.connect(path, store_factory=factory)
    try:
        return [tuple(r) for r in c.execute("SELECT id, text FROM facts ORDER BY id")]
    finally:
        c.close()


def close_store(st):
    # the store keeps no connection open between calls; nothing to close
    pass


# --------------------------------------------------------------------- tests

def t_state_reads_the_header_only():
    d = fresh("state")
    check("a missing file is 'missing'", S.state(d / "nope.db") == "missing")
    (d / "plain.db").write_bytes(S.PLAIN_HEADER + b"x" * 100)
    check("a SQLite header is 'plain'", S.state(d / "plain.db") == "plain")
    (d / "empty.db").write_bytes(b"")
    check("an empty file is 'plain' (a store about to be made)", S.state(d / "empty.db") == "plain")
    (d / "odd.db").write_bytes(b"\x8a" * 64)
    check("random bytes are 'locked'", S.state(d / "odd.db") == "locked")


def t_lock_hides_every_word():
    d = fresh("lock")
    shared, fac = keystore()
    st = make_store(d)
    fill(st)
    before = rows(d / "memory.db")
    check("the secret words are in the plain file first", raw_hits(d / "memory.db", SECRET) > 0)
    r = S.seal(d / "memory.db", store_factory=fac)
    check("seal() reports success", r.get("ok") and r.get("changed"), str(r))
    check("the live file is locked", S.state(d / "memory.db") == "locked")
    check("the live file holds none of the words", raw_hits(d / "memory.db", SECRET) == 0)
    check("the key was kept by the key store, 32 bytes",
          len(base64.b64decode(shared.get("v", ""))) == 32)
    after = rows(d / "memory.db", fac)
    check("every row is still there, word for word", after == before, f"{len(after)} vs {len(before)}")
    check("the kept plain copy is listed", len(S.plain_copies(d / "memory.db")) == 1)
    return d, fac, shared


def t_the_store_works_on_a_locked_file():
    d, fac, shared = t_lock_hides_every_word()
    # Point the key lookup at the fake store for the whole store.
    S._default_factory = fac
    try:
        st = M.MemoryStore(path=d / "memory.db", embedder=Emb())
        M._store = st
        hit = st.search("allergic pills blue drawer", k=5)
        texts = " ".join(str(getattr(h, "text", None) or (h.get("text") if isinstance(h, dict) else h)) for h in hit)
        check("keyword/meaning search finds the fact in the locked file", SECRET in texts, texts[:200])
        before = st.status().get("facts")
        st.add("A brand new fact added after the lock about kayaks")
        check("a new fact can be added", st.status().get("facts") == (before or 0) + 1)
        check("still no plain words on disk after the write", raw_hits(d / "memory.db", "kayaks") == 0
              and raw_hits(d / "memory.db", SECRET) == 0)
        c = st._connect()
        try:
            n = c.execute("SELECT count(*) FROM facts_fts WHERE facts_fts MATCH 'kayaks'").fetchone()[0]
            v = c.execute("SELECT count(*) FROM facts_vec").fetchone()[0] if st._vec_ok else None
        finally:
            c.close()
        check("the keyword index (facts_fts) answers inside the locked file", n == 1, str(n))
        if st._vec_ok:
            check("the meaning index (facts_vec) is populated inside the locked file", (v or 0) > 0, str(v))
        else:
            SKIPPED.append("sqlite-vec is not installed here: meaning search not exercised")
            print("skip  sqlite-vec is not installed here: meaning search not exercised")
    finally:
        S._default_factory = None


def t_fail_closed():
    d, fac, shared = t_lock_hides_every_word()
    p = d / "memory.db"
    size = p.stat().st_size
    blob = p.read_bytes()
    # no key at all
    _, empty = keystore()
    try:
        S.connect(p, store_factory=empty)
        check("no key: connect refuses", False)
    except S.Locked as exc:
        check("no key: connect refuses in plain words", "key is not on this PC" in str(exc), str(exc))
    # a wrong key
    wrong, wfac = keystore()
    wrong["v"] = base64.b64encode(b"\x07" * 32).decode()
    try:
        S.connect(p, store_factory=wfac)
        check("wrong key: connect refuses", False)
    except S.Locked as exc:
        check("wrong key: connect refuses in plain words", "does not open it" in str(exc), str(exc))
    check("neither refusal wrote a byte", p.read_bytes() == blob and p.stat().st_size == size)
    # a key is never made over a locked file
    made, mfac = keystore()
    try:
        S.key_for(p, mfac)
    except S.Locked:
        pass
    check("a key is never made for a locked file", "v" not in made)
    # the library missing
    lib = S._cipher
    S._cipher = None
    try:
        try:
            S.connect(p, store_factory=fac)
            check("no library: connect refuses", False)
        except S.Locked as exc:
            check("no library: connect refuses in plain words", "not installed" in str(exc), str(exc))
        r = S.seal(d / "other-missing.db", store_factory=fac)
        check("no library: seal changes nothing", not r["changed"])
    finally:
        S._cipher = lib
    # the store must not turn a locked file with no key into a fresh empty memory
    S._default_factory = empty
    try:
        raised = False
        try:
            M.MemoryStore(path=p, embedder=Emb())
        except Exception as exc:  # noqa: BLE001
            raised = True
            check("the store refuses a locked file with no key (Locked)", isinstance(exc, S.Locked), repr(exc))
        check("the store raised rather than starting empty", raised)
        check("the locked file is untouched", p.read_bytes() == blob)
    finally:
        S._default_factory = None


def t_swap_back_when_the_new_file_will_not_open():
    d = fresh("swapback")
    shared, fac = keystore()
    st = make_store(d)
    fill(st)
    p = d / "memory.db"
    original = p.read_bytes()
    real = S.connect
    S.connect = lambda *a, **k: (_ for _ in ()).throw(S.Locked("pretend"))
    try:
        r = S.seal(p, store_factory=fac)
    finally:
        S.connect = real
    check("a locked file that will not open is reported", not r["ok"], str(r))
    check("the original is put back, byte for byte", p.read_bytes() == original)
    check("the file is plain again", S.state(p) == "plain")


def t_failure_before_the_swap_changes_nothing():
    d = fresh("early")
    shared, fac = keystore()
    st = make_store(d)
    fill(st)
    p = d / "memory.db"
    sidecar_free = S.state(p) == "plain"
    orig = S._export
    S._export = lambda *a, **k: (_ for _ in ()).throw(sqlite3.OperationalError("disk full"))
    try:
        r = S.seal(p, store_factory=fac)
    finally:
        S._export = orig
    check("a failed export reports and changes nothing", not r["ok"] and not r["changed"], str(r))
    check("the file is still plain and readable", sidecar_free and len(rows(p)) == 31)
    check("no half-made file is left behind", not (d / ("memory.db" + S.TMP_SUFFIX)).exists())


def t_unlock_gives_the_rows_back():
    d, fac, shared = t_lock_hides_every_word()
    p = d / "memory.db"
    before = rows(p, fac)
    r = S.unseal(p, store_factory=fac)
    check("unseal() reports success", r.get("ok") and r.get("changed"), str(r))
    check("the file is plain again", S.state(p) == "plain")
    check("the rows are identical", rows(p) == before)


def t_the_switch_is_off_by_default():
    d = fresh("switch")
    st = make_store(d)
    fill(st)
    os.environ.pop("JARVIS_MEMORY_ENCRYPT", None)
    check("the switch is off with nothing set", S.wanted() is False)
    M.MemoryStore(path=d / "memory.db", embedder=Emb())
    check("a store does not lock anything while it is off", S.state(d / "memory.db") == "plain")
    toml = (REPO / "backend" / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")
    check("the shipped settings file has the line, set to false",
          "encrypt = false" in toml.split("[memory]", 1)[1].split("[memory.extraction]", 1)[0])
    os.environ["JARVIS_MEMORY_ENCRYPT"] = "1"
    try:
        check("the environment can turn it on (tests, quick off-switch)", S.wanted() is True)
        os.environ["JARVIS_MEMORY_ENCRYPT"] = "0"
        check("... and off", S.wanted() is False)
    finally:
        os.environ.pop("JARVIS_MEMORY_ENCRYPT", None)


def t_plain_copies_and_their_deletion():
    d, fac, shared = t_lock_hides_every_word()
    p = d / "memory.db"
    s = S.status(p, store_factory=fac)
    check("status says locked and names the plain copy", s["locked"] and s["plain_copies"], str(s))
    check("status says it in plain words", "plain cop" in s["message"], s["message"])
    r = S.delete_plain_copies(p, store_factory=fac)
    check("the owner can delete the plain copy", r["ok"] and r["deleted"] == 1, str(r))
    check("no plain copy is left", S.plain_copies(p) == [])
    check("no word of memory is left outside the locked file",
          not any(SECRET.lower().encode() in f.read_bytes().lower() for f in d.iterdir() if f.is_file()))
    # refused on a plain file
    d2 = fresh("refuse")
    make_store(d2).add("one fact")
    r2 = S.delete_plain_copies(d2 / "memory.db")
    check("deleting is refused while memory is plain", not r2["ok"], str(r2))


def t_plain_copies_are_kept_when_the_locked_file_does_not_open():
    """The plain copy is the only way back from a lost key, so it is deleted
    only after the locked file has been opened and has passed its own check."""
    for why in ("the key is gone", "the key is another one", "the file is damaged"):
        d, fac, shared = t_lock_hides_every_word()
        p = d / "memory.db"
        kept = [f.name for f in S.plain_copies(p)]
        if why == "the key is gone":
            shared.clear()
        elif why == "the key is another one":
            for k in list(shared):
                shared[k] = base64.b64encode(b"\x07" * 32).decode()
        else:
            raw = bytearray(p.read_bytes())
            half = len(raw) // 2
            raw[half:half + 4096] = os.urandom(4096)
            p.write_bytes(bytes(raw))
        r = S.delete_plain_copies(p, store_factory=fac)
        check(f"{why}: deleting the plain copy is refused", r["ok"] is False and r["deleted"] == 0, str(r))
        check(f"{why}: the plain copy is still there",
              kept and [f.name for f in S.plain_copies(p)] == kept)
        check(f"{why}: and it says the copy was kept", "kept" in r["message"], r["message"])


def t_a_file_someone_is_still_using_is_not_locked():
    """Words that are still only in SQLite's side file (the -wal) belong to
    somebody who has the file open: locking then would leave them out of the
    kept plain copy."""
    d = fresh("busywal")
    p = d / "habits.db"
    w = sqlite3.connect(str(p))
    w.execute("PRAGMA journal_mode=WAL")
    w.execute("create table habits(id text, text text)")
    w.execute("insert into habits values('1', 'early')")
    w.commit()
    r = sqlite3.connect(str(p))             # a reader in the middle of a read
    r.execute("BEGIN")
    r.execute("select * from habits").fetchall()
    w.execute("insert into habits values('2', ?)", (SECRET,))
    w.commit()
    _shared, fac = keystore()
    try:
        out = S.seal(p, store_factory=fac)
        check("a file in use is not locked", out["ok"] is False and S.state(p) == "plain", str(out))
        check("... and is tried again at the next start", out.get("retry") is True, str(out))
        check("... and nothing of it is lost",
              w.execute("select count(*) from habits").fetchone()[0] == 2)
    finally:
        r.close()
        w.close()
    out = S.seal(p, store_factory=fac)
    check("once it is closed it locks", out["ok"] and S.state(p) == "locked", str(out))
    kept = S.plain_copies(p)[0]
    c = sqlite3.connect(str(kept))
    check("the kept plain copy holds every row", c.execute("select count(*) from habits").fetchone()[0] == 2)
    c.close()


def t_backup_snapshot_of_a_locked_file():
    d, fac, shared = t_lock_hides_every_word()
    p = d / "memory.db"
    dest = d / "snap.db"
    S._default_factory = fac
    try:
        ok = S.plain_snapshot(p, dest)
    finally:
        S._default_factory = None
    check("a locked file can be snapshotted for a backup", ok and dest.is_file())
    check("the snapshot is a plain, readable file", S.state(dest) == "plain" and len(rows(dest)) == 31)
    S._default_factory = keystore()[1]
    try:
        check("a snapshot with no key is False, not an exception, and not an empty file",
              S.plain_snapshot(p, d / "snap2.db") is False and not (d / "snap2.db").exists())
    finally:
        S._default_factory = None


def t_backup_and_health_know_a_locked_file():
    import jarvis_backup as B
    import jarvis_data_health as H
    d, fac, shared = t_lock_hides_every_word()
    p = d / "memory.db"
    S._default_factory = fac
    try:
        dest = d / "from-backup.db"
        check("the backup's own snapshot step keeps a locked memory file",
              B._snapshot_db(p, dest) and len(rows(dest)) == 31)
        check("the health check says nothing is wrong with a locked file that opens",
              H._sqlite_problem(p) is None)
    finally:
        S._default_factory = None
    S._default_factory = keystore()[1]
    try:
        why = H._sqlite_problem(p)
        check("the health check names the missing key, not 'damaged'", why and "key" in why, str(why))
        check("a backup with no key leaves the file out rather than faking it",
              B._snapshot_db(p, d / "x.db") is False)
    finally:
        S._default_factory = None


def t_the_other_private_files_lock_the_same_way():
    """schedule.db, habits.db, mood.db and receipts.db: each its own key, each
    opened by its own module through jarvis_sqlite, words gone from the bytes."""
    import jarvis_habits as H
    import jarvis_mood as MD
    import jarvis_receipts as R
    import jarvis_schedule as SC
    WORD = "Quillbarrow"
    d = fresh("private")
    os.environ["JARVIS_HABITS_DB"] = str(d / "habits.db")
    os.environ["JARVIS_MOOD_DB"] = str(d / "mood.db")
    os.environ["JARVIS_RECEIPTS_DB"] = str(d / "receipts.db")
    shared = {}
    fac = None
    stores = {}

    class PerTarget:
        """One fake Credential Manager entry per target name."""
        def __init__(self, target):
            self.t = target

        def read(self):
            return stores.get(self.t)

        def write(self, text):
            stores[self.t] = text

    import jarvis_chat_log as CL
    real_cred = S._credential

    def cred(store_factory=None, path=None):
        return CL.CredentialKey(S.target_for(path), lambda: PerTarget(S.target_for(path))), CL.KeyUnavailable

    S._credential = cred
    try:
        sched = SC.Scheduler(path=d / "schedule.db")
        sched.add_todo(f"buy {WORD} bread")
        h = H.create(f"practise {WORD} scales")
        MD.record(4, words=f"felt {WORD}")
        rid = R.record("test_tool", f"did a {WORD} thing")
        for name in ("schedule.db", "habits.db", "mood.db", "receipts.db"):
            check(f"{name}: the word is in the plain file first", raw_hits(d / name, WORD) > 0)
            r = S.seal(d / name)
            check(f"{name}: lock succeeds", r.get("ok") and r.get("changed"), str(r))
            check(f"{name}: no word left in the file or its -wal", raw_hits(d / name, WORD) == 0)
        check("each file has its OWN key", len({v for v in stores.values()}) == 4 and len(stores) == 4,
              str(sorted(stores)))
        check("the key names are the documented ones",
              sorted(stores) == sorted(["Jarvis Backend/schedule key", "Jarvis Backend/habits key",
                                        "Jarvis Backend/mood key", "Jarvis Backend/receipts key"]))
        # A PC RESTART (2026-12-22): each store's schema step runs once per
        # process, so without forgetting that here this test never opened a
        # locked file the way the next start does - and four stores answered
        # "file is not a database" there while this suite was green.
        import jarvis_corrections as CO
        import jarvis_sqlite as JS
        os.environ["JARVIS_CORRECTIONS_DB"] = str(d / "corrections.db")
        CO._connect().close()
        check("corrections.db: lock succeeds", S.seal(d / "corrections.db").get("ok"))
        JS.reset_initialized_for_tests()
        c = CO._connect()
        check("corrections: opens after a restart",
              c.execute("SELECT count(*) FROM corrections").fetchone()[0] == 0)
        c.close()
        with JS.session(d / "habits.db") as c:
            check("a session opens a locked file too",
                  c.execute("SELECT count(*) FROM habits").fetchone()[0] == 1)
        import jarvis_quick as Q
        import jarvis_tellme as T
        sched_t = SC.Scheduler(path=d / "schedule.db")
        T._save("watch-1", sched_t, looked_at=7.0)
        check("email watches still work once the reminders file is locked",
              T._state("watch-1", sched_t).get("looked_at") == 7.0)
        sched_t.set_todo_mode(SC.TODO_MODE_DAY)
        os.environ["JARVIS_SCHEDULE_DB"] = str(d / "schedule.db")
        try:
            check("the to-do carryover choice is still read", bool(Q._safe_todo_carryover_words()))
        finally:
            os.environ.pop("JARVIS_SCHEDULE_DB", None)
        # the modules still read AND write
        sched2 = SC.Scheduler(path=d / "schedule.db")
        check("schedule: the to-do is still listed", WORD in json.dumps(sched2.listed_of("todo"), default=str))
        sched2.add_todo("another thing after the lock")
        check("schedule: a new to-do can be added", "another thing" in json.dumps(sched2.listed_of("todo"), default=str))
        check("habits: the habit is still listed", WORD in json.dumps(H.list_habits(), default=str))
        check("mood: the entry is still there", WORD in json.dumps(MD.history(30), default=str))
        check("receipts: the receipt is still listed", WORD in json.dumps(R.list_view(10, app_locked=False,
                                                                                       hide_memory_lists=False), default=str))
        for name in ("schedule.db", "habits.db", "mood.db", "receipts.db"):
            check(f"{name}: still no word on disk after use", raw_hits(d / name, WORD) == 0)
        # a store with its key gone fails closed, in plain words, and writes nothing
        stores.pop("Jarvis Backend/mood key")
        before = (d / "mood.db").read_bytes()
        try:
            MD.history(30)
            check("mood with no key refuses", False)
        except S.Locked as exc:
            check("mood with no key refuses in plain words", "Mood notes is locked" in str(exc) and "key" in str(exc), str(exc))
        check("... and wrote nothing", (d / "mood.db").read_bytes() == before)
        # an sqlite3 error handler still works on a locked file (translated errors)
        try:
            with S.locked_connect(d / "habits.db") as c:
                c.execute("SELECT * FROM no_such_table")
            check("a missing table raises", False)
        except sqlite3.OperationalError:
            check("a missing table raises sqlite3.OperationalError (translated)", True)
    finally:
        S._credential = real_cred
        for k in ("JARVIS_HABITS_DB", "JARVIS_MOOD_DB", "JARVIS_RECEIPTS_DB"):
            os.environ.pop(k, None)


def t_a_power_cut_while_locking_never_leaves_an_empty_file():
    """2026-12-22: the plain file used to be moved away first and the locked one
    moved in second. A power cut between the two left nothing at the path, and
    the next start made a fresh EMPTY file there."""
    for step in ("seal", "unseal"):
        d = fresh("powercut-" + step)
        p = d / "habits.db"
        c = sqlite3.connect(p)
        c.execute("CREATE TABLE t (x)")
        c.execute("INSERT INTO t VALUES ('kept')")
        c.commit()
        c.close()
        shared, fac = keystore()
        if step == "unseal":
            check("locked first", S.seal(p, store_factory=fac).get("ok"))
        real, there = os.replace, []

        def watching(a, b):
            real(a, b)
            there.append(p.exists())

        S.os.replace = watching
        try:
            r = getattr(S, step)(p, store_factory=fac)
        finally:
            S.os.replace = real
        check(f"{step}: worked", r.get("ok") and r.get("changed"), str(r))
        check(f"{step}: there is a file at the path after every single step",
              there and all(there), str(there))


def t_a_damaged_file_is_not_called_locked():
    """2026-12-23: a damaged file and a locked one start the same way. Only a
    file that CAN be locked is treated as locked, and one that cannot be opened
    raises the sqlite3 error its store already answers for."""
    import sqlite3
    import jarvis_sqlite as JS
    d = Path(tempfile.mkdtemp())
    for name, want in (("calendar.db", ("not a database",)),
                       # No key store here, or a key that does not fit: both honest.
                       ("habits.db", ("Habits", "Credential Manager"))):
        f = d / name
        f.write_bytes(b"this is not a database, and it is not locked either")
        for how in ("ensure_schema", "session"):
            JS.forget_initialized()
            try:
                if how == "session":
                    with JS.session(f) as c:
                        c.execute("SELECT 1 FROM sqlite_master").fetchall()
                else:
                    JS.ensure_schema(f, lambda c: c.execute("CREATE TABLE t(x)"))
                said = "nothing was raised"
            except sqlite3.Error as exc:
                said = str(exc)
            except Exception as exc:                       # noqa: BLE001
                said = "wrong class: " + type(exc).__name__
            check(f"{how} on a damaged {name} says so as a sqlite3 error", any(w in said for w in want), said)
        check(f"the damaged {name} is untouched",
              f.read_bytes().startswith(b"this is not a database"))


def t_no_library_says_so_plainly():
    """Runs WITHOUT sqlcipher3: a locked-looking file is refused in plain words."""
    d = fresh("nolib")
    (d / "memory.db").write_bytes(b"\x8a" * 4096)
    lib = S._cipher
    S._cipher = None
    try:
        try:
            S.connect(d / "memory.db")
            check("no library: a locked file is refused", False)
        except S.Locked as exc:
            check("no library: a locked file is refused in plain words", "not installed" in str(exc), str(exc))
        check("no library: nothing is written", (d / "memory.db").read_bytes() == b"\x8a" * 4096)
        r = S.seal(d / "plain.db")
        check("no library: seal changes nothing and says so", not r["changed"])
        check("no library: the status says the library is missing",
              S.status(d / "memory.db")["library"] is False)
    finally:
        S._cipher = lib


def t_seal_an_empty_or_missing_file():
    d = fresh("nothing")
    r = S.seal(d / "memory.db")
    check("nothing to lock yet is said plainly", not r["ok"] and "no memory file" in r["message"].lower(), str(r))


def t_the_key_is_read_from_windows_once():
    calls = []
    real = S.existing_key
    S._KEY_CACHE.clear()
    S.existing_key = lambda factory=None, path=None: (calls.append(1) or b"k" * 32)
    try:
        a, b = S.key_for("memory.db"), S.key_for("memory.db")
        S.key_for("mood.db")
        check("the same file's key is asked for once, another file's separately",
              a == b and len(calls) == 2, str(calls))
        S.forget_cached_keys()
        S.key_for("memory.db")
        check("forgetting the keys asks again", len(calls) == 3, str(calls))
    finally:
        S.existing_key = real
        S._KEY_CACHE.clear()


TESTS = [t_the_key_is_read_from_windows_once, t_a_damaged_file_is_not_called_locked, t_state_reads_the_header_only, t_no_library_says_so_plainly, t_seal_an_empty_or_missing_file,
         t_lock_hides_every_word, t_the_store_works_on_a_locked_file, t_fail_closed,
         t_swap_back_when_the_new_file_will_not_open,
         t_failure_before_the_swap_changes_nothing, t_unlock_gives_the_rows_back,
         t_the_switch_is_off_by_default, t_plain_copies_and_their_deletion, t_plain_copies_are_kept_when_the_locked_file_does_not_open,
         t_a_file_someone_is_still_using_is_not_locked,
         t_backup_snapshot_of_a_locked_file, t_backup_and_health_know_a_locked_file,
         t_the_other_private_files_lock_the_same_way,
         t_a_power_cut_while_locking_never_leaves_an_empty_file]


def main() -> int:
    if not S.available():
        # The checks that need no library still run and count; the rest are
        # SKIPPED out loud, never passed.
        for t in (t_the_key_is_read_from_windows_once, t_state_reads_the_header_only, t_the_switch_is_off_by_default,
                  t_no_library_says_so_plainly):
            print(f"\n--- {t.__name__} ---")
            t()
        print("skip  sqlcipher3 is not installed on this machine: the lock itself was NOT "
              "exercised, and only the library-free checks above passed")
        SKIPPED.append("sqlcipher3 missing")
        print(f"\n{len(PASSED)} passed, {len(FAILED)} failed, {len(SKIPPED)} skipped")
        return 1 if FAILED else 0
    for t in TESTS:
        print(f"\n--- {t.__name__} ---")
        try:
            t()
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            check(f"{t.__name__} ran without raising", False)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed, {len(SKIPPED)} skipped")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
