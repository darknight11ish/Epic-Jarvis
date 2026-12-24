"""tools/jarvis_data_backup.py takes one consistent, verified snapshot of the
owner's Jarvis data, keeps only the newest few, and can put one back.

    python3 test_data_backup.py

WHY

The owner's personal data - 19 SQLite databases, his settings file, his
voice-print - lives in `~/.openjarvis`, and on 2026-10-13 the only copy of
several of those databases was the one Jarvis itself keeps open. The attempt at
a copy that existed was a plain file copy, and it was measurably not a
snapshot: **16 tables and 10 rows were lost**, three databases were missing
outright, and its `agents.db` was an empty shell (0 tables where the live
database reads 6) because the database was still in a 115 KB `-wal` that the
copy left behind.

That is the failure this suite is built around. Everything here is a fixture
made in a temp folder: **nothing in this file reads or writes the owner's real
`~/.openjarvis`**, so it runs in CI where no such folder exists. What it proves:

  1. the tool contains no network call at all - checked by reading the module's
     own source, because the claim is about the file, not about a run;
  2. a database whose newest rows are still only in the `-wal` is snapshotted
     whole, and the `-wal` itself is never copied - the exact failure above,
     reproduced in a fixture and then shown to be fixed;
  3. every database in a snapshot opens, passes `PRAGMA integrity_check`, and
     holds the tables and rows the live database had;
  4. a snapshot that lost a table, or was truncated, is CAUGHT - this is the
     check a plain copy cannot pass;
  5. the tool never writes into the folder it is reading, and a restore refuses
     to write there either - asked for and refused, with the folder shown to be
     untouched afterwards;
  6. a restore to a spare folder really puts the data back, rows and all;
  7. keeping the newest few deletes only snapshots of this tool's own making -
     the owner's `.jbak` files and the older plain copy are left alone;
  8. a sealed snapshot round-trips, a wrong passphrase is refused in plain
     words, and a missing `cryptography` refuses BEFORE anything is written;
  9. a NordLocker locker is refused as a destination, before anything is
     written - measured on the owner's PC, a locker does not encrypt a file
     while the app is closed, so a weekly run into one would have written his
     data in the clear and reported success;
  10. the weekly task runs `pythonw.exe` (no window), weekly, with no `/RU` and
      no `/RP` (no administrator, no stored password), and says in its own
      description that the snapshot it makes is NOT encrypted.
  11. **a destination path longer than Windows allows is NOT fatal** - the
      2026-11-01 failure, reproduced in a fixture and then shown to be fixed -
      and one file that still will not copy leaves the snapshot `-INCOMPLETE`
      and the run failing, never a silent week;
  12. **a failed run can never look like a pass**: however a run ends, FAILED
      reaches `last-run.txt` in BOTH the destination and the installed folder,
      the run's own half-built `.partial` folder is cleaned up, and retention
      can only ever touch this tool's own `jarvis-snap-*` and
      `.partial-XXXXXXXX.partial` names.
"""
import argparse
import contextlib
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
import jarvis_data_backup as jdb  # noqa: E402

FAILED, PASSED, SKIPPED = [], [], []
ROOT_TMP = None


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(name, why):
    """A check this machine cannot run. Printed as `skip`, counted on its own,
    never as a pass."""
    SKIPPED.append(name)
    print(f"skip  {name} - {why}")


# ---------------------------------------------------------------------------
#   Fixtures - a small stand-in for ~/.openjarvis, in a temp folder
# ---------------------------------------------------------------------------


def make_wal_db(path: Path, rows: int = 5):
    """A database whose newest rows are STILL ONLY IN THE -wal.

    The connection is returned open and must stay open: closing it checkpoints
    the log away and the fixture would stop reproducing the real failure
    (`agents.db`, 4,096 bytes of file beside a 115,392-byte log).
    """
    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA wal_autocheckpoint=0")
    conn.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT)")
    conn.executemany("INSERT INTO notes (body) VALUES (?)",
                     [(f"row {i}",) for i in range(rows)])
    conn.commit()
    return conn


def make_plain_db(path: Path, rows: int = 3):
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE facts (id INTEGER PRIMARY KEY, word TEXT)")
    conn.executemany("INSERT INTO facts (word) VALUES (?)",
                     [(f"fact {i}",) for i in range(rows)])
    conn.commit()
    conn.close()


def build_source(base: Path) -> Path:
    """A source folder shaped like the real one, and small."""
    src = base / "source"
    (src / "voice").mkdir(parents=True)
    (src / "devices").mkdir(parents=True)
    (src / "voice-models").mkdir(parents=True)
    src.joinpath("config.toml").write_text("[server]\nport = 8765\n", encoding="utf-8")
    src.joinpath("speed.jsonl").write_text('{"t": 1}\n', encoding="utf-8")
    src.joinpath("voice", "owner-phone.json").write_text('{"print": "his"}', encoding="utf-8")
    src.joinpath("devices", "registry.json").write_text('{"phones": 1}', encoding="utf-8")
    # 1.14 GB on the real PC; here, enough to prove the exclusion is by name
    src.joinpath("voice-models", "big.bin").write_bytes(b"x" * 4096)
    make_plain_db(src / "memory.db", rows=3)
    return src


def manifest_of(snapshot) -> dict:
    return json.loads((Path(snapshot) / jdb.MANIFEST).read_text(encoding="utf-8"))


def rows_of(db: Path, table: str) -> int:
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        return conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
    finally:
        conn.close()


def _can_still_write(conn) -> bool:
    """Proves the snapshot did not lock or damage the live database: the
    process that owns it can still commit a row afterwards."""
    try:
        conn.execute("INSERT INTO notes (body) VALUES ('written after the snapshot')")
        conn.commit()
        return True
    except sqlite3.DatabaseError:
        return False


def _raised(fn):
    """Run it and hand back the exception, so a check can look at it."""
    try:
        fn()
    except Exception as exc:      # noqa: BLE001 - the point is to inspect it
        return exc
    return None


# ---------------------------------------------------------------------------
#   The snapshots are SEALED by default (2026-10-18, audit HIGH-4)
# ---------------------------------------------------------------------------


class _FakeKeyStore:
    """The tests' stand-in for Windows Credential Manager: one dict, no OS."""

    DATA: dict = {}

    def __init__(self, target):
        self.target = target

    def read(self):
        return _FakeKeyStore.DATA.get(self.target)

    def write(self, value):
        _FakeKeyStore.DATA[self.target] = value


def _backup_args(src, dest, **kw):
    fields = dict(action="backup", snapshot=None, source=str(src), dest=str(dest),
                  keep=jdb.KEEP, seal=False, passphrase_env="JARVIS_TEST_NO_SUCH_ENV",
                  passphrase_file=None, plaintext=False)
    fields.update(kw)
    return argparse.Namespace(**fields)


def _run(fn, args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = fn(args)
    return code, buf.getvalue()


def _files_under(folder: Path):
    return [f for f in Path(folder).rglob("*") if f.is_file()]


# ---------------------------------------------------------------------------
#   1. no network call, read out of the module's own source
# ---------------------------------------------------------------------------

#: Every way this could reach off the machine, by the name it would be imported
#: or called under. A backup on a timer is exactly what grows a "send it to the
#: cloud" option later, so the door is checked shut rather than described as shut.
FORBIDDEN = ("socket", "urllib", "http.client", "httplib", "requests", "ftplib",
             "smtplib", "telnetlib", "xmlrpc", "paramiko", "pycurl", "webbrowser",
             "urlopen", "webhook", "boto3", "azure", "google.cloud")


def t_no_network_call_anywhere_in_the_tool():
    print("\n--- t_no_network_call_anywhere_in_the_tool ---")
    source = (ROOT / "tools" / jdb.TOOL).read_text(encoding="utf-8")
    code = "\n".join(line for line in source.splitlines()
                     if not line.lstrip().startswith("#"))
    # The module's own docstring NAMES these modules to say it does not use
    # them, so the prose is dropped and only real code is searched.
    code = code.split('"""', 2)[-1]
    found = [word for word in FORBIDDEN if word in code]
    check("the tool's own source names no way off this machine "
          f"({len(FORBIDDEN)} checked)", not found,
          "found: " + ", ".join(found))
    for module in ("socket", "urllib", "http"):
        check(f"`import {module}` appears nowhere in the tool",
              f"import {module}" not in code)
    check("and it really is the file the command line runs",
          "if __name__" in source and "main()" in source)


# ---------------------------------------------------------------------------
#   2 + 3. the -wal rows are in the snapshot, and the -wal itself is not
# ---------------------------------------------------------------------------


def t_a_database_living_in_its_wal_is_snapshotted_whole():
    print("\n--- t_a_database_living_in_its_wal_is_snapshotted_whole ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-wal-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "snapshots"
    conn = make_wal_db(src / "agents.db", rows=7)
    try:
        wal = src / "agents.db-wal"
        check("the fixture really has its rows in a -wal, as the live PC did",
              wal.is_file() and wal.stat().st_size > 0,
              f"wal exists={wal.is_file()}")

        # What a plain file copy does: take the .db, leave the log. This is the
        # measured failure (agents.db: 0 tables where the live one had 6), and
        # reproducing it here is what makes the next check mean something.
        plain = base / "plain-copy"
        plain.mkdir()
        shutil.copy2(src / "agents.db", plain / "agents.db")
        alone = sqlite3.connect(f"file:{(plain / 'agents.db').as_posix()}?mode=ro", uri=True)
        try:
            tables_alone = [r[0] for r in alone.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")]
        finally:
            alone.close()
        check("a plain copy of that .db alone loses the whole database "
              "(the failure being fixed)", tables_alone == [],
              f"the plain copy still had {tables_alone}")

        result = jdb.take_snapshot(src, dest, now=1_700_000_000)
        snap = Path(result["path"])
        check("the snapshot was taken and verified", result["ok"],
              "; ".join(result["problems"]))
        check("the whole database came across, tables and rows",
              rows_of(snap / "agents.db", "notes") == 7,
              f"{rows_of(snap / 'agents.db', 'notes')} rows, expected 7")
        check("no -wal, -shm or -journal file was copied into the snapshot",
              not [p.name for p in snap.iterdir()
                   if p.name.endswith(("-wal", "-shm", "-journal"))],
              str([p.name for p in snap.iterdir()]))
        entry = manifest_of(snap)["databases"]["agents.db"]
        check("the manifest says which SQLite method made it",
              entry["method"] in ("vacuum_into", "online_backup"), str(entry["method"]))
        check("and the manifest's own row count matches the file",
              entry["rows"] == 7, str(entry["rows"]))
        check("the source database is untouched and still writable afterwards",
              _can_still_write(conn),
              "writing to the live database failed after the snapshot")
    finally:
        conn.close()


# ---------------------------------------------------------------------------
#   4. a snapshot that lost something is caught
# ---------------------------------------------------------------------------


def t_a_broken_snapshot_is_caught_and_not_counted():
    print("\n--- t_a_broken_snapshot_is_caught_and_not_counted ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-bad-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "snapshots"
    result = jdb.take_snapshot(src, dest, now=1_700_000_100)
    snap = Path(result["path"])
    check("the good snapshot verifies with no problems",
          jdb.verify_snapshot(snap)["problems"] == [],
          str(jdb.verify_snapshot(snap)["problems"]))

    # (a) the empty shell: exactly what a plain copy of a WAL database leaves.
    shell = base / "shell.db"
    sqlite3.connect(str(shell)).close()
    shutil.copy2(shell, snap / "memory.db")
    problems = jdb.verify_snapshot(snap)["problems"]
    check("a database replaced by an empty shell IS caught",
          problems and any("sha256" in p or "tables" in p for p in problems),
          str(problems))

    # (b) a file cut short - the "copy that did not finish" case.
    shutil.copy2(src / "memory.db", snap / "memory.db")
    with open(snap / "memory.db", "r+b") as fh:
        fh.truncate(64)
    problems = jdb.verify_snapshot(snap)["problems"]
    check("a truncated database IS caught", bool(problems), str(problems))

    # (c) a changed settings file - not a database, and still caught.
    result2 = jdb.take_snapshot(src, dest, now=1_700_000_200)
    snap2 = Path(result2["path"])
    (snap2 / "config.toml").write_text("tampered\n", encoding="utf-8")
    problems = jdb.verify_snapshot(snap2)["problems"]
    check("a changed non-database file IS caught",
          any("config.toml" in p for p in problems), str(problems))


def t_a_failed_snapshot_is_kept_but_never_counted():
    print("\n--- t_a_failed_snapshot_is_kept_but_never_counted ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-inc-", dir=ROOT_TMP))
    src = build_source(base)
    # A file called .db that is not a database at all: the one thing that makes
    # a snapshot fail its own checks on a healthy machine.
    (src / "broken.db").write_bytes(b"this is not a sqlite database at all")
    dest = base / "snapshots"
    result = jdb.take_snapshot(src, dest, now=1_700_000_300)
    check("the run reports FAILED rather than pretending", result["ok"] is False)
    check("the failure names the database that would not open",
          any("broken.db" in p for p in result["problems"]), str(result["problems"]))
    check("the bad snapshot is kept for inspection, plainly named",
          result["name"].endswith(jdb.INCOMPLETE), result["name"])
    check("and it is never counted as one of the kept backups",
          [r["name"] for r in jdb.list_snapshots(dest) if not r["incomplete"]] == [],
          str([r["name"] for r in jdb.list_snapshots(dest)]))


# ---------------------------------------------------------------------------
#   5. it never writes into the folder it is reading
# ---------------------------------------------------------------------------


def t_it_never_writes_into_the_folder_it_reads():
    print("\n--- t_it_never_writes_into_the_folder_it_reads ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-guard-", dir=ROOT_TMP))
    src = build_source(base)
    before = sorted(p.name for p in src.iterdir())

    refused_dest = False
    try:
        jdb.take_snapshot(src, src / "snapshots", now=1_700_000_400)
    except jdb.Refused as exc:
        refused_dest = "inside" in str(exc)
    check("a destination inside the live folder is refused", refused_dest)
    check("...and nothing at all was created there",
          sorted(p.name for p in src.iterdir()) == before,
          f"{before} -> {sorted(p.name for p in src.iterdir())}")

    dest = base / "snapshots"
    snap = jdb.take_snapshot(src, dest, now=1_700_000_500)["path"]
    refused_restore = False
    try:
        jdb.restore_snapshot(snap, src, source=src)
    except jdb.Refused as exc:
        refused_restore = "inside" in str(exc)
    check("a restore INTO the live folder is refused too", refused_restore)
    check("...and the live folder is still exactly as it was",
          sorted(p.name for p in src.iterdir()) == before,
          f"{before} -> {sorted(p.name for p in src.iterdir())}")
    check("so a typo cannot turn a backup into a write over the live data",
          refused_dest and refused_restore)


# ---------------------------------------------------------------------------
#   6. a restore really puts it back, into a spare folder
# ---------------------------------------------------------------------------


def t_a_restore_really_puts_the_data_back():
    print("\n--- t_a_restore_really_puts_the_data_back ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-restore-", dir=ROOT_TMP))
    src = build_source(base)
    conn = make_wal_db(src / "agents.db", rows=9)
    try:
        dest = base / "snapshots"
        snap = jdb.take_snapshot(src, dest, now=1_700_000_600)["path"]
        manifest = manifest_of(snap)
        target = base / "restored"
        out = jdb.restore_snapshot(snap, target)

        check("the restore reports no problems", out["problems"] == [],
              str(out["problems"]))
        check("the restored folder holds every database the snapshot had",
              sorted(out["counts"]) == sorted(manifest["databases"]),
              f"{sorted(out['counts'])} vs {sorted(manifest['databases'])}")
        check("the row counts read back out of the RESTORE match the manifest",
              all(out["counts"][name] == manifest["databases"][name]["rows"]
                  for name in out["counts"]),
              f"{out['counts']} vs "
              f"{ {k: v['rows'] for k, v in manifest['databases'].items()} }")
        check("the rows that lived only in the -wal arrived with it",
              rows_of(target / "agents.db", "notes") == 9,
              f"{rows_of(target / 'agents.db', 'notes')} rows, expected 9")
        check("the plain files came back too",
              (target / "config.toml").is_file() and (target / "speed.jsonl").is_file()
              and (target / "voice" / "owner-phone.json").is_file())
        check("a note saying how to restore is written beside the data",
              (target / jdb.README).is_file()
              and "restore" in (target / jdb.README).read_text(encoding="utf-8").lower())
        spare = jdb.restore_snapshot(snap, to_temp=True)["target"]
        check("--to-temp lands in a fresh folder of its own, not in the live one",
              "jarvis-restore-" in spare)
        shutil.rmtree(spare, ignore_errors=True)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
#   7. retention: the newest few, and only its own
# ---------------------------------------------------------------------------


def t_keeping_the_newest_few_touches_nothing_else():
    print("\n--- t_keeping_the_newest_few_touches_nothing_else ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-keep-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "snapshots"
    dest.mkdir()

    # Things that are NOT this tool's: the owner's encrypted backups and the
    # older plain copy. Retention must not know they exist.
    (dest / "jarvis-backup-20261010-164905.jbak").write_bytes(b"JBAK1" + b"x" * 100)
    (dest / "jarvis-data-2026-10-13-223631").mkdir()
    (dest / "jarvis-data-2026-10-13-223631" / "memory.db").write_bytes(b"old copy")

    made = []
    for i in range(6):
        made.append(jdb.take_snapshot(src, dest, keep=4, now=1_700_001_000 + i)["name"])
    rows = jdb.list_snapshots(dest)
    good = [r for r in rows if not r["incomplete"]]
    check("only 4 of the 6 are kept", len(good) == 4, str([r["name"] for r in good]))
    check("the newest one is kept, not deleted by its own retention",
          made[-1] in [r["name"] for r in good], str(made))
    check("the oldest two are the ones removed",
          made[0] not in [r["name"] for r in good] and
          made[1] not in [r["name"] for r in good], str(sorted(r["name"] for r in good)))
    check("the owner's .jbak file is untouched",
          (dest / "jarvis-backup-20261010-164905.jbak").is_file())
    check("the older plain copy is untouched",
          (dest / "jarvis-data-2026-10-13-223631" / "memory.db").is_file())
    check("so a weekly timer cannot pile up the way the code backups did",
          len(good) == jdb.KEEP == 4)
    check("list_snapshots is newest first", 
          [r["name"] for r in rows] == sorted([r["name"] for r in rows], reverse=True),
          str([r["name"] for r in rows]))


# ---------------------------------------------------------------------------
#   8. sealing: the half that is safe to decide, and its refusals
# ---------------------------------------------------------------------------


def t_a_sealed_snapshot_round_trips():
    print("\n--- t_a_sealed_snapshot_round_trips ---")
    if jdb._crypto()[0] is None:
        skip("a sealed snapshot round trips", "the `cryptography` package is not installed")
        return
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-seal-", dir=ROOT_TMP))
    src = build_source(base)
    conn = make_wal_db(src / "agents.db", rows=4)
    try:
        dest = base / "snapshots"
        phrase = "correct horse battery staple"
        result = jdb.take_snapshot(src, dest, passphrase=phrase, now=1_700_002_000)
        sealed = Path(result["path"])
        check("a sealed snapshot is ONE file, not a folder",
              sealed.is_file() and sealed.suffix == jdb.SEAL_SUFFIX and not sealed.is_dir(),
              str(sealed))
        check("and no plainly readable folder was left beside it",
              not [p.name for p in dest.iterdir() if p.is_dir()], 
              str([p.name for p in dest.iterdir()]))
        check("it does not open without the passphrase - in plain words",
              isinstance(_raised(lambda: jdb.verify_snapshot(sealed)), jdb.Refused)
              and "passphrase" in str(_raised(lambda: jdb.verify_snapshot(sealed))),
              str(_raised(lambda: jdb.verify_snapshot(sealed))))
        opened = jdb.verify_snapshot(sealed, phrase)
        check("with the passphrase it opens and verifies clean",
              opened["problems"] == [], str(opened["problems"]))
        check("the rows that lived only in the -wal are in the sealed copy",
              opened["counts"].get("agents.db") == 4, str(opened["counts"]))
        wrong = _raised(lambda: jdb.verify_snapshot(sealed, "not the passphrase"))
        check("a wrong passphrase is refused in plain words, not a library error",
              isinstance(wrong, jdb.Refused) and "does not open" in str(wrong), str(wrong))
        restored = jdb.restore_snapshot(sealed, base / "out", passphrase=phrase)
        check("and it restores, with the real row counts",
              restored["problems"] == [] and rows_of(Path(restored["target"]) /
                                                     "agents.db", "notes") == 4,
              str(restored))
    finally:
        conn.close()


def t_sealing_without_the_library_writes_nothing():
    print("\n--- t_sealing_without_the_library_writes_nothing ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-nocrypto-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "snapshots"
    dest.mkdir()
    real = jdb._crypto
    jdb._crypto = lambda: (None, None)          # stand in for a PC without it
    try:
        folder = base / "made-up-snapshot"
        folder.mkdir()
        (folder / "memory.db").write_bytes(b"pretend")
        raised = _raised(lambda: jdb._seal_folder(folder, base / "sealed.jba", "phrase"))
        check("sealing without `cryptography` refuses in plain words",
              isinstance(raised, jdb.Refused) and "cryptography" in str(raised), str(raised))
        check("and it wrote no sealed file, and no unsealed copy either",
              not (base / "sealed.jba").exists()
              and not [p.name for p in base.iterdir() if p.name.endswith(jdb.SEAL_SUFFIX)],
              str([p.name for p in base.iterdir()]))
        os_environ_set("JARVIS_TEST_PHRASE", "phrase")
        code = jdb.main(["backup", "--source", str(src), "--dest", str(dest),
                         "--seal", "--passphrase-env", "JARVIS_TEST_PHRASE"])
        check("the command line refuses before taking any snapshot at all",
              code == 2 and jdb.list_snapshots(dest) == []
              and not [p.name for p in dest.iterdir() if p.is_dir()],
              f"exit {code}, dest holds {[p.name for p in dest.iterdir()]}")
    finally:
        jdb._crypto = real
        os_environ_unset("JARVIS_TEST_PHRASE")


# ---------------------------------------------------------------------------
#   8b. a NordLocker locker is refused, because it does not encrypt unattended
# ---------------------------------------------------------------------------
#
# Measured on the owner's PC, 2026-10-13: a locker folder is a Microsoft cloud
# placeholder, and with the NordLocker app closed a file written into it stays
# ordinary plaintext on the disk - 40 MB written cost 42.03 MB of free space and
# the file was not a reparse point at all. A weekly run pointed there would
# therefore have succeeded and left the data readable, which is the one outcome
# a backup must never produce quietly. `docs/DATA-BACKUP.md` has the numbers.


def t_a_nordlocker_locker_is_refused_as_a_destination():
    print("\n--- t_a_nordlocker_locker_is_refused_as_a_destination ---")
    # A branch merging without the guard is not a red build: the feature is
    # simply absent, and this says so rather than passing. `tools/` and this
    # suite are edited in parallel worktrees, so this is a real case and not a
    # hypothetical one.
    if not hasattr(jdb, "refuse_write_into_a_locker"):
        skip("a NordLocker locker destination is refused",
             "this build of the tool has no refuse_write_into_a_locker - the "
             "guard is not in this tree, so there is nothing to check")
        return
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-locker-", dir=ROOT_TMP))
    src = build_source(base)
    locker = base / "NordLocker_9019064"

    for gone in (locker, locker / "My Files", locker / "My Files" / "snapshots"):
        raised = _raised(lambda p=gone: jdb.refuse_write_into_a_locker(p))
        check(f"{gone.name} is refused in plain words, not taken as a destination",
              isinstance(raised, jdb.Refused) and "locker" in str(raised), str(raised))

    # The refusal has to happen BEFORE anything is written, or it is a comment
    # rather than a guard - and it has to hold on every destination path. Today
    # that is one funnel: `check_destination` is what `--dest`, the folder the
    # owner chose in the app and the built-in default all go through, which is
    # why the guard lives there rather than at the one call site the first
    # version of this work used.
    for dest in (locker, locker / "My Files" / "snapshots"):
        raised = _raised(lambda d=dest: jdb.check_destination(d, src))
        check(f"{dest.name} is refused by the one funnel every destination uses",
              isinstance(raised, jdb.Refused) and "locker" in str(raised), str(raised))

    with isolated_env(JARVIS_DATA_BACKUP_STATE_DIR=str(base / "state")):
        code = jdb.main(["backup", "--source", str(src), "--dest",
                         str(locker / "My Files" / "snapshots")])
    check("the command line stops before taking any snapshot at all",
          code == 2 and not locker.exists(),
          f"exit {code}, locker exists: {locker.exists()}")

    # ...and the failure note must not create the locker on its way out either.
    # `Refused` is not an `OSError`, so `record_failed_run` has to catch it by
    # name - without that, this note's own mkdir would undo the refusal it is
    # recording, and the trace would be the one write that got through.
    with isolated_env(JARVIS_DATA_BACKUP_STATE_DIR=str(base / "state2")):
        wrote = jdb.record_failed_run(locker / "My Files", "a test refusal", src)
    check("a failed run's own note does not create the locker path either",
          not locker.exists() and str(locker / "My Files") not in wrote,
          f"wrote: {wrote}, locker exists: {locker.exists()}")
    check("...and the refusal is still recorded where it can be found",
          (base / "state2" / "last-run.txt").is_file(),
          str(sorted(p.name for p in (base / "state2").iterdir()))
          if (base / "state2").is_dir() else "no state folder at all")

    # ...and an ordinary folder is still fine, so the guard is not a wall.
    allowed = _raised(lambda: jdb.refuse_write_into_a_locker(base / "snapshots"))
    check("an ordinary destination is still allowed", allowed is None, str(allowed))
    ok = jdb.take_snapshot(src, base / "snapshots")
    check("and a real snapshot into one still verifies",
          ok["ok"] and Path(ok["path"]).is_dir(), str(ok["problems"]))


# ---------------------------------------------------------------------------
#   9. the weekly timer: no window, no administrator
# ---------------------------------------------------------------------------


def t_two_runs_inside_one_second_do_not_collide():
    print("\n--- t_two_runs_inside_one_second_do_not_collide ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-tick-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "snapshots"
    # The SAME `now` for both: on Windows the clock only moves on the system
    # timer tick, so a hand-run and the weekly task really do ask for the same
    # name - and `mkdir` without asking the filesystem first dies with
    # FileExistsError [WinError 183]. tools/check_same_tick_paths.py exists for
    # the three Windows CI suites that shape broke.
    first = jdb.take_snapshot(src, dest, now=1_700_003_000)
    second = jdb.take_snapshot(src, dest, now=1_700_003_000)
    check("two snapshots taken in the same second are two folders, not one",
          first["name"] != second["name"] and Path(first["path"]).is_dir()
          and Path(second["path"]).is_dir(),
          f"{first['name']} / {second['name']}")
    check("both of them verify",
          jdb.verify_snapshot(first["path"])["problems"] == []
          and jdb.verify_snapshot(second["path"])["problems"] == [],
          f"{jdb.verify_snapshot(first['path'])['problems']} "
          f"{jdb.verify_snapshot(second['path'])['problems']}")
    check("and the second did not delete the first",
          len([r for r in jdb.list_snapshots(dest) if not r["incomplete"]]) == 2,
          str([r["name"] for r in jdb.list_snapshots(dest)]))
    check("no half-built folder is left behind",
          not [p.name for p in dest.iterdir() if p.name.endswith(".partial")],
          str([p.name for p in dest.iterdir()]))


def t_a_refused_run_still_leaves_a_trace():
    print("\n--- t_a_refused_run_still_leaves_a_trace ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-trace-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "snapshots"
    dest.mkdir()
    # The weekly task never passes --seal, so this refusal is not the task's
    # own path - but it is the shape of every early refusal, and the point is
    # that `pythonw.exe` has no console: a refusal printed to stdout goes
    # nowhere, and a task that FAILED must not look like one that has not run.
    real = jdb._crypto
    jdb._crypto = lambda: (None, None)
    os_environ_set("JARVIS_TEST_PHRASE", "phrase")
    try:
        with isolated_env(JARVIS_DATA_BACKUP_STATE_DIR=str(base / "state")):
            code = jdb.main(["backup", "--source", str(src), "--dest", str(dest),
                             "--seal", "--passphrase-env", "JARVIS_TEST_PHRASE"])
        note = dest / "last-run.txt"
        check("a run that refused before writing anything is recorded as FAILED",
              code == 2 and note.is_file() and "FAILED" in note.read_text(encoding="utf-8"),
              f"exit {code}, note: {note.read_text(encoding='utf-8') if note.is_file() else 'ABSENT'}")
        check("and the reason is in it, so the owner can act on it",
              note.is_file() and "cryptography" in note.read_text(encoding="utf-8"),
              note.read_text(encoding="utf-8") if note.is_file() else "ABSENT")
        check("...and nothing that looks like a backup was left behind",
              jdb.list_snapshots(dest) == [], str(jdb.list_snapshots(dest)))
    finally:
        jdb._crypto = real
        os_environ_unset("JARVIS_TEST_PHRASE")

    # And the note must never be the thing that writes into the live folder.
    refusals = src / "would-be-dest"
    with isolated_env(JARVIS_DATA_BACKUP_STATE_DIR=str(base / "state2")):
        jdb.main(["backup", "--source", str(src), "--dest", str(refusals)])
    check("a run refused because the destination is inside the live folder writes "
          "NO note there", not refusals.exists(),
          str(sorted(p.name for p in src.iterdir())))
    check("...and the record of it is written where it can still be found",
          (base / "state2" / "last-run.txt").is_file()
          and "FAILED" in (base / "state2" / "last-run.txt").read_text(encoding="utf-8"),
          (base / "state2" / "last-run.txt").read_text(encoding="utf-8")
          if (base / "state2" / "last-run.txt").is_file() else "ABSENT")


def t_the_data_folder_follows_the_same_setting_jarvis_uses():
    print("\n--- t_the_data_folder_follows_the_same_setting_jarvis_uses ---")
    # "Nothing set" has to be MADE true, not assumed: backend/run_suites.py sets
    # OPENJARVIS_CONFIG_DIR to its own state folder for every suite it runs, so
    # a check that read the environment as it found it passed here on the
    # owner's PC and failed in CI - measured, 67 passed / 1 failed in job
    # 115712066771. Both names are cleared, and put back afterwards.
    saved = {name: os.environ.pop(name)
             for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR")
             if name in os.environ}
    try:
        check("with neither variable set it is ~/.openjarvis, which is where his "
              "data really is", jdb.default_source() == Path.home() / ".openjarvis",
              str(jdb.default_source()))
    finally:
        os.environ.update(saved)

    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
        os_environ_set(name, r"C:\some\other\place")
        try:
            check(f"{name} is honoured, as jarvis_framework.py already honours it",
                  jdb.default_source() == Path(r"C:\some\other\place"),
                  str(jdb.default_source()))
        finally:
            os_environ_unset(name)
    check("and with both cleared again it is back to ~/.openjarvis",
          jdb.default_source() == Path.home() / ".openjarvis",
          str(jdb.default_source()))


def t_a_passphrase_without_seal_refuses_rather_than_ignoring_it():
    print("\n--- t_a_passphrase_without_seal_refuses_rather_than_ignoring_it ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-noseal-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "snapshots"
    dest.mkdir()
    os_environ_set("JARVIS_TEST_PHRASE", "phrase")
    try:
        code = jdb.main(["backup", "--source", str(src), "--dest", str(dest),
                         "--passphrase-env", "JARVIS_TEST_PHRASE"])
        check("a passphrase given without --seal stops, instead of quietly writing "
              "the data out readable",
              code == 2 and jdb.list_snapshots(dest) == []
              and not [p.name for p in dest.iterdir() if p.is_dir()],
              f"exit {code}, dest holds {[p.name for p in dest.iterdir()]}")
    finally:
        os_environ_unset("JARVIS_TEST_PHRASE")


def t_the_weekly_task_has_no_window_and_needs_no_administrator():
    print("\n--- t_the_weekly_task_has_no_window_and_needs_no_administrator ---")
    import os as _os
    exe = str(Path(_os.environ.get("SYSTEMROOT", "C:/Windows")) / "pythonw.exe")
    script = r"C:\somewhere with a space\jarvis_data_backup.py"
    text = jdb.task_script(exe, script)
    check("the task is named in plain words",
          jdb.TASK_NAME == "Jarvis Personal Data Backup", jdb.TASK_NAME)
    check("it is registered weekly", "-Weekly" in text and jdb.TASK_DAY in text, text)
    check("at a fixed time, so Windows can show a next run time",
          jdb.TASK_AT in text, text)
    check("the windowless interpreter runs it - no window ever flashes",
          f"-Execute '{exe}'" in text and "pythonw.exe" in exe, text)
    check("the script's path is quoted, because his paths have spaces in them",
          f"'{chr(34)}{script}{chr(34)}'" in text, text)
    check("StartWhenAvailable is set, so a run missed while the PC was asleep "
          "happens late rather than never", "-StartWhenAvailable" in text, text)
    check("no -RunLevel Highest: it does not ask for administrator",
          "-RunLevel" not in text, text)
    check("no -User and no -Password: it runs as this user and stores no password",
          "-User" not in text and "-Password" not in text, text)
    check("-Force is there, so re-registering replaces the old task",
          "-Force" in text, text)
    # The task's own description is what somebody reads in Task Scheduler a year
    # from now. The one thing about this task that could be mistaken for
    # something it is not is whether the data is protected, so it says so.
    check("the task describes itself, so it can be explained a year later",
          "-Description" in text
          and jdb.TASK_DESCRIPTION.replace("'", "''") in text,
          "no -Description in the registration script")
    check("and that description says plainly that the snapshot is NOT encrypted",
          "NOT encrypted" in jdb.TASK_DESCRIPTION
          and "--seal" in jdb.TASK_DESCRIPTION, jdb.TASK_DESCRIPTION)
    check("so re-running --register-task replaces the task and its description",
          "-Force" in text)
    check("pythonw_for picks the windowless interpreter when it is beside this one",
          jdb.pythonw_for(exe).endswith(("pythonw.exe", "pyw.exe", "python.exe")),
          jdb.pythonw_for(exe))
    check("registering is refused in plain words where there is no Task Scheduler",
          _os.name == "nt" or
          isinstance(_raised(lambda: jdb.register_task("x")), jdb.Refused))


def _raised(fn):
    """Run it and hand back the exception, so a check can look at it."""
    try:
        fn()
    except Exception as exc:      # noqa: BLE001 - the point is to inspect it
        return exc
    return None


def os_environ_set(name, value):
    import os
    os.environ[name] = value


def os_environ_unset(name):
    import os
    os.environ.pop(name, None)


class isolated_env:
    """Set environment variables for one check, and put every one of them back
    afterwards whatever it was.

    This matters more than it looks: `run_suites.py` sets `OPENJARVIS_CONFIG_DIR`
    AND `JARVIS_CONFIG_DIR` at a private folder before this file starts, so a
    check that unsets one of them and does not restore it changes the
    environment every check after it runs in - which is exactly how the
    "with nothing set it is ~/.openjarvis" check above came to fail under the
    runner while passing when this file was run on its own."""

    def __init__(self, **values):
        self.values = values
        self.kept = {}

    def __enter__(self):
        import os
        for name, value in self.values.items():
            self.kept[name] = os.environ.get(name)
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        return self

    def __exit__(self, *exc):
        import os
        for name, value in self.kept.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        return False


class default_folder:
    """Point the tool's built-in default folder at a temp folder for one check,
    so a test never reads or writes the real `~/jarvis-data-snapshots`."""

    def __init__(self, path):
        self.path = Path(path)
        self.real = None

    def __enter__(self):
        self.real = jdb.DEFAULT_DEST
        jdb.DEFAULT_DEST = self.path
        return self.path

    def __exit__(self, *exc):
        jdb.DEFAULT_DEST = self.real
        return False


# ---------------------------------------------------------------------------
#   10. ONE destination, chosen by the owner - backup.json's `folder` key
# ---------------------------------------------------------------------------


def t_the_destination_is_the_folder_the_owner_chose_in_the_app():
    """The `folder` key of `backup.json` - the file the app's own `.jbak`
    backups keep their destination in, and the window in Settings, Backups sets
    through `/api/backup/folder` - is what this tool reads, at run time."""
    print("\n--- t_the_destination_is_the_folder_the_owner_chose_in_the_app ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-choice-", dir=ROOT_TMP))
    src = build_source(base)
    config, chosen, previous = base / "config", base / "chosen by the owner", base / "default"
    for folder in (config, chosen, previous):
        folder.mkdir()
    (config / jdb.SETTINGS_NAME).write_text(json.dumps({jdb.SETTINGS_KEY: str(chosen)}),
                                            encoding="utf-8")
    # A snapshot from before the folder changed, in the built-in default.
    old = Path(jdb.take_snapshot(src, previous, now=1_700_004_000)["path"])

    with default_folder(previous), isolated_env(
            OPENJARVIS_CONFIG_DIR=str(config), JARVIS_CONFIG_DIR=None,
            JARVIS_DATA_BACKUP_STATE_DIR=str(base / "state")):
        check("the destination is read from the app's own settings file, not invented "
              "as a second setting here",
              jdb.settings_file() == config / jdb.SETTINGS_NAME
              and jdb.SETTINGS_KEY == "folder" and jdb.chosen_destination() == chosen,
              f"{jdb.settings_file()} -> {jdb.chosen_destination()}")
        where, note = jdb.destination(None, src)
        check("so the run's destination is the folder he chose, not the built-in default",
              where == chosen and note == "", f"{where} ({note!r})")

        code = jdb.main(["backup", "--source", str(src)])
        made = [r["name"] for r in jdb.list_snapshots(chosen) if not r["incomplete"]]
        check("the command line wrote the snapshot into the chosen folder",
              code == 0 and len(made) == 1, f"exit {code}, {made}")
        check("and nothing new was written into the built-in default folder",
              [r["name"] for r in jdb.list_snapshots(previous)] == [old.name],
              str([r["name"] for r in jdb.list_snapshots(previous)]))

        check("older snapshots left in the old folder are reported, not ignored",
              [r["count"] for r in jdb.older_snapshots_elsewhere(chosen)] == [1],
              str(jdb.older_snapshots_elsewhere(chosen)))
        check("...and the old folder still holds its snapshot, untouched",
              old.is_dir() and old.parent == previous)
        check("a hand-run --dest still overrides the setting for one run",
              jdb.destination(str(base / "elsewhere"), src)[0] == base / "elsewhere")

    # A PC where he has never chosen: nothing in backup.json, so the default.
    empty = base / "config with nothing in it"
    empty.mkdir()
    with default_folder(previous), isolated_env(OPENJARVIS_CONFIG_DIR=str(empty),
                                                JARVIS_CONFIG_DIR=None):
        check("with nothing chosen at all the built-in default is still used",
              jdb.destination(None, src)[0] == previous)


def t_the_weekly_tasks_own_command_line_follows_the_setting():
    """The task runs the script with NO arguments at all. That is the shape
    that has to follow the folder, not a hand-run that happens to pass one."""
    print("\n--- t_the_weekly_tasks_own_command_line_follows_the_setting ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-task-", dir=ROOT_TMP))
    live = build_source(base)                     # stands in for ~/.openjarvis
    chosen = base / "where he sends them"
    chosen.mkdir()
    settings = live / jdb.SETTINGS_NAME
    settings.write_text(json.dumps({jdb.SETTINGS_KEY: str(chosen)}, indent=2), encoding="utf-8")
    before = settings.read_text(encoding="utf-8")

    with default_folder(base / "unused default"), isolated_env(
            OPENJARVIS_CONFIG_DIR=str(live), JARVIS_CONFIG_DIR=None,
            JARVIS_DATA_BACKUP_STATE_DIR=str(base / "state")):
        code = jdb.main([])                       # the task's own command line
        made = [r for r in jdb.list_snapshots(chosen) if not r["incomplete"]]
        check("the weekly run, with no arguments, lands in the folder backup.json names",
              code == 0 and len(made) == 1, f"exit {code}, {[r['name'] for r in made]}")
        check("it read that folder from backup.json rather than the default",
              not list(jdb.list_snapshots(base / "unused default")))
        check("the setting file is left exactly as the app wrote it",
              settings.read_text(encoding="utf-8") == before)
        check("and the run's own record says where it landed",
              (chosen / "last-run.txt").is_file()
              and str(chosen) in (chosen / "last-run.txt").read_text(encoding="utf-8"),
              (chosen / "last-run.txt").read_text(encoding="utf-8")
              if (chosen / "last-run.txt").is_file() else "no last-run.txt")


def t_a_folder_inside_the_live_data_folder_is_refused_and_nothing_is_written():
    print("\n--- t_a_folder_inside_the_live_data_folder_is_refused_and_nothing_is_written ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-inside-", dir=ROOT_TMP))
    live = build_source(base)
    config = base / "config"
    config.mkdir()
    state = base / "state"
    (config / jdb.SETTINGS_NAME).write_text(json.dumps({jdb.SETTINGS_KEY: str(live)}),
                                            encoding="utf-8")

    with default_folder(base / "unused default"), isolated_env(
            OPENJARVIS_CONFIG_DIR=str(config), JARVIS_CONFIG_DIR=None,
            JARVIS_DATA_BACKUP_STATE_DIR=str(state)):
        before = sorted(p.name for p in live.iterdir())
        why = _raised(lambda: jdb.destination(None, live))
        check("a chosen folder inside the live data folder is refused",
              isinstance(why, jdb.Refused), str(why))
        check("...in plain words, naming the folder and the reason",
              isinstance(why, jdb.Refused) and str(live) in str(why)
              and "inside" in str(why), str(why))

        code = jdb.main(["backup", "--source", str(live)])
        after = sorted(p.name for p in live.iterdir())
        check("the run stops instead of backing up into the thing being backed up",
              code == 2, str(code))
        check("nothing at all was created in the live data folder",
              after == before, f"{before} -> {after}")
        check("not even the failure note - the guard is not routed round by the "
              "note about the failure", not (live / "last-run.txt").exists())
        note = state / "last-run.txt"
        check("the failure is written where it can still be seen, saying FAILED",
              note.is_file() and "FAILED" in note.read_text(encoding="utf-8"),
              note.read_text(encoding="utf-8") if note.is_file() else "no note")


def t_a_chosen_folder_that_is_gone_fails_loudly():
    print("\n--- t_a_chosen_folder_that_is_gone_fails_loudly ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-gone-", dir=ROOT_TMP))
    src = build_source(base)
    config, chosen, state = base / "config", base / "chosen", base / "state"
    for folder in (config, chosen):
        folder.mkdir()
    (config / jdb.SETTINGS_NAME).write_text(json.dumps({jdb.SETTINGS_KEY: str(chosen)}),
                                            encoding="utf-8")

    with default_folder(base / "unused default"), isolated_env(
            OPENJARVIS_CONFIG_DIR=str(config), JARVIS_CONFIG_DIR=None,
            JARVIS_DATA_BACKUP_STATE_DIR=str(state)):
        jdb.main(["backup", "--source", str(src)])
        good = (chosen / "last-run.txt").read_text(encoding="utf-8")
        check("a good run leaves an OK record in the folder", good.startswith("20")
              and "OK" in good, good)

        # The drive was unplugged, or the folder was deleted.
        shutil.rmtree(chosen)
        code = jdb.main(["backup", "--source", str(src)])
        check("the next run stops instead of quietly re-making the folder",
              code == 2, str(code))
        check("...and does not re-create a folder he did not choose this time",
              not chosen.exists())
        note = state / "last-run.txt"
        check("the failure is written where it can still be seen, saying FAILED",
              note.is_file() and "FAILED" in note.read_text(encoding="utf-8"),
              note.read_text(encoding="utf-8") if note.is_file() else "no note")
        check("status says the same rather than reporting an empty backup folder",
              jdb.main(["status"]) == 2)


def t_an_unwritable_folder_fails_loudly():
    print("\n--- t_an_unwritable_folder_fails_loudly ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-nowrite-", dir=ROOT_TMP))
    src = build_source(base)
    config, chosen, state = base / "config", base / "chosen", base / "state"
    for folder in (config, chosen):
        folder.mkdir()
    (config / jdb.SETTINGS_NAME).write_text(json.dumps({jdb.SETTINGS_KEY: str(chosen)}),
                                            encoding="utf-8")
    a_file = base / "not a folder"
    a_file.write_text("x", encoding="utf-8")

    check("a place that is not a folder at all cannot be written into",
          jdb.can_write(a_file) is False)
    real = jdb.can_write
    jdb.can_write = lambda folder: False          # stand in for a full or locked disk
    try:
        with default_folder(base / "unused default"), isolated_env(
                OPENJARVIS_CONFIG_DIR=str(config), JARVIS_CONFIG_DIR=None,
                JARVIS_DATA_BACKUP_STATE_DIR=str(state)):
            why = _raised(lambda: jdb.destination(None, src))
            check("a folder Jarvis cannot write into is refused, naming the folder",
                  isinstance(why, jdb.Refused) and str(chosen) in str(why)
                  and "cannot write" in str(why), str(why))
            code = jdb.main(["backup", "--source", str(src)])
            check("the run stops rather than reporting a backup it did not make",
                  code == 2, str(code))
            check("and no snapshot was left in the folder",
                  list(jdb.list_snapshots(chosen)) == [],
                  str(jdb.list_snapshots(chosen)))
            note = state / "last-run.txt"
            check("the failure is written where it can still be seen, saying FAILED",
                  note.is_file() and "FAILED" in note.read_text(encoding="utf-8"),
                  note.read_text(encoding="utf-8") if note.is_file() else "no note")
    finally:
        jdb.can_write = real
    skip("a directory whose Windows permissions really refuse a write",
         "making one needs icacls and this account's own name; the refusal above is "
         "driven through the same door the real probe goes through (can_write), and "
         "the probe itself is checked on a place that genuinely refuses one")


def t_the_other_drive_is_a_note_and_the_program_folder_is_a_refusal():
    print("\n--- t_the_other_drive_is_a_note_and_the_program_folder_is_a_refusal ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-drive-", dir=ROOT_TMP))
    src = build_source(base)
    note = jdb.drive_note(Path("D:/backups"))
    if os.name == "nt":
        check("a folder on another drive comes back as a note naming that drive",
              "D:" in note and "Windows" in note, note)
        check("a folder on the drive Windows is on has no note",
              jdb.drive_note(Path(os.environ.get("SystemDrive", "C:") + "/backups")) == "")
    else:
        skip("the other-drive note", "it is a Windows question; os.name is not nt")

    program = jdb.program_folder()
    refused = _raised(lambda: jdb.take_snapshot(src, program / "snapshots"))
    check("a destination inside this tool's own program folder is refused",
          isinstance(refused, jdb.Refused), str(refused))
    check("...in plain words, naming that folder",
          isinstance(refused, jdb.Refused) and str(program) in str(refused), str(refused))
    check("...and nothing was created there", not (program / "snapshots").exists())

    root = Path(Path.home().anchor)
    why = _raised(lambda: jdb.check_chosen_folder(root, src))
    check("the top of a whole drive is refused as a backup folder",
          isinstance(why, jdb.Refused) and "top of a whole drive" in str(why), str(why))

    # The note is RECORDED, not just printed: an unattended run has no console,
    # so a printed warning about the drive would never be read. (The note is
    # passed in rather than produced by a real second drive - this PC has one.)
    dest = base / "snapshots"
    jdb.take_snapshot(src, dest, now=1_700_004_500,
                      dest_note="this folder is on drive D:, not the drive Windows is on (C:)")
    text = (dest / "last-run.txt").read_text(encoding="utf-8")
    check("a note about the destination is written into last-run.txt, where an "
          "unattended run can be read later",
          "NOTE:" in text and "drive D:" in text, text)


# ---------------------------------------------------------------------------


def t_a_snapshot_is_sealed_by_default_and_leaves_no_plaintext_db():
    print("\n--- t_a_snapshot_is_sealed_by_default_and_leaves_no_plaintext_db ---")
    if jdb._crypto()[0] is None:
        skip("a snapshot is sealed by default", "the `cryptography` package is not installed")
        return
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-sealed-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "dest"
    _FakeKeyStore.DATA.clear()
    code, out = _run(jdb.cmd_backup, _backup_args(src, dest))
    check("a default run succeeds, sealed", code == 0 and "(sealed)" in out, out[-800:])
    check("... it names where the key is kept, in plain words",
          "Windows Credential Manager" in out and jdb.BACKUP_KEY_TARGET in out, out[-800:])
    entries = sorted(x.name for x in dest.iterdir())
    check("the destination holds ONE .jba file (plus last-run.txt), not a folder",
          len([n for n in entries if n.endswith(jdb.SEAL_SUFFIX)]) == 1
          and not any(n.startswith(jdb.SNAP_PREFIX) and not n.endswith(jdb.SEAL_SUFFIX)
                      for n in entries), entries)
    files = _files_under(dest)
    check("NO plaintext SQLite/DB file anywhere in the snapshot destination",
          not [str(f) for f in files
               if f.name.endswith((".db", ".db-wal", ".db-shm", ".db-journal"))], files)
    check("... and no file starts with the SQLite header either",
          not [str(f) for f in files if f.read_bytes()[:16] == b"SQLite format 3\x00"], files)
    check("a sealed default run never prints the NOT SEALED warning",
          "NOT SEALED" not in out, out[-400:])


def t_old_plaintext_snapshots_are_named_with_the_owner_s_own_command():
    print("\n--- t_old_plaintext_snapshots_are_named_with_the_owner_s_own_command ---")
    if jdb._crypto()[0] is None:
        skip("old plaintext snapshots are named, not deleted", "cryptography is not installed")
        return
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-oldplain-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "dest"
    dest.mkdir()
    old = dest / f"{jdb.SNAP_PREFIX}20260101-030000"
    old.mkdir()
    (old / "memory.db").write_bytes(b"SQLite format 3\x00" + b"x" * 20)
    (old / jdb.MANIFEST).write_text("{}", encoding="utf-8")
    code, out = _run(jdb.cmd_backup, _backup_args(src, dest))
    check("the sealed run succeeds", code == 0, out[-800:])
    check("the old PLAINTEXT snapshot is NOT deleted automatically (owner ruling)",
          old.exists(), old)
    check("... it is NAMED in the output", old.name in out, out[-1200:])
    check("... and the exact one-line owner command is printed",
          "Remove-Item -LiteralPath @(" in out and old.as_posix() in out, out[-1200:])
    check("... the output says the encrypted .jbak archives are untouched",
          "encrypted .jbak archives are untouched" in out, out[-1200:])
    sealed = [x for x in dest.iterdir() if x.name.endswith(jdb.SEAL_SUFFIX)]
    check("the sealed snapshot is still written beside it", len(sealed) == 1, sealed)


def t_the_snapshot_destination_holds_no_plaintext_canary():
    print("\n--- t_the_snapshot_destination_holds_no_plaintext_canary ---")
    if jdb._crypto()[0] is None:
        skip("no plaintext canary in the snapshot destination", "cryptography is not installed")
        return
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-canary-", dir=ROOT_TMP))
    src = build_source(base)
    canary = "JARVIS-CANARY-7f3c9d-DO-NOT-APPEAR"
    (src / "canary.txt").write_text(canary, encoding="utf-8")
    dest = base / "dest"
    _FakeKeyStore.DATA.clear()
    code, out = _run(jdb.cmd_backup, _backup_args(src, dest))
    check("the sealed run succeeds", code == 0, out[-600:])
    blobs = {f: f.read_bytes() for f in _files_under(dest)}
    check("NO file in the destination contains the plaintext canary string",
          not [str(f) for f, data in blobs.items() if canary.encode() in data], list(blobs))
    check("... nor the canary FILE NAME (a zip keeps names uncompressed)",
          not [str(f) for f, data in blobs.items() if b"canary.txt" in data], list(blobs))
    check("... and no file starts with the SQLite header",
          not [str(f) for f, data in blobs.items() if data[:16] == b"SQLite format 3\x00"],
          list(blobs))


def t_verify_opens_a_key_sealed_snapshot():
    print("\n--- t_verify_opens_a_key_sealed_snapshot ---")
    if jdb._crypto()[0] is None:
        skip("verify opens a key-sealed snapshot", "the `cryptography` package is not installed")
        return
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-verifykey-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "dest"
    _FakeKeyStore.DATA.clear()
    code, out = _run(jdb.cmd_backup, _backup_args(src, dest))
    check("a sealed default snapshot was made", code == 0, out[-800:])
    args = argparse.Namespace(action="verify", snapshot=None, dest=str(dest),
                              source=str(src), seal=False,
                              passphrase_env="JARVIS_TEST_NO_SUCH_ENV",
                              passphrase_file=None, plaintext=False)
    code, out = _run(jdb.cmd_verify, args)
    check("verify opens it with the key from Credential Manager, no passphrase typed",
          code == 0 and "every database opens" in out, out[-800:])


def t_plaintext_is_written_only_when_explicitly_asked():
    print("\n--- t_plaintext_is_written_only_when_explicitly_asked ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-plain-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "dest"
    code, out = _run(jdb.cmd_backup, _backup_args(src, dest, plaintext=True))
    check("--plaintext still writes a folder, and succeeds", code == 0, out[-800:])
    check("... and the output says NOT SEALED out loud", "NOT SEALED" in out, out[-800:])
    entries = sorted(x.name for x in dest.iterdir())
    check("... the folder is a plaintext snapshot directory",
          any(n.startswith(jdb.SNAP_PREFIX) and not n.endswith(jdb.SEAL_SUFFIX)
              for n in entries), entries)


def t_the_acl_check_names_other_user_aces():
    print("\n--- t_the_acl_check_names_other_user_aces ---")
    owner = "EXAMPLE-PC\\alex"
    clean = (f"{owner}:(F)\nNT AUTHORITY\\SYSTEM:(F)\n"
             f"BUILTIN\\Administrators:(F)\n")
    check("the owner, SYSTEM and Administrators are the allowed set",
          jdb.acl_problems_from_icacls(clean, user="alex") == [],
          jdb.acl_problems_from_icacls(clean, user="alex"))
    for bad in ("Everyone:(R)", "BUILTIN\\Users:(RX)", "NT AUTHORITY\\Authenticated Users:(R)",
                "MACHINE\\someone-else:(F)"):
        got = jdb.acl_problems_from_icacls(bad + "\n", user="alex")
        check(f"an ACE for {bad.split('(')[0].strip()} is NAMED as a problem", bool(got), got)
    check("a deny ACE for another user is also named (it still means the folder is shared)",
          bool(jdb.acl_problems_from_icacls("Everyone:(DENY)(R)\n", user="alex")))


def t_a_sealed_run_warns_when_the_data_folder_is_readable_by_others():
    print("\n--- t_a_sealed_run_warns_when_the_data_folder_is_readable_by_others ---")
    if jdb._crypto()[0] is None:
        skip("a sealed run warns about folder ACLs", "cryptography is not installed")
        return
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-acl-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "dest"
    saved = jdb.acl_problems
    jdb.acl_problems = lambda source: ["BUILTIN\\Users has (RX)"]
    try:
        code, out = _run(jdb.cmd_backup, _backup_args(src, dest))
    finally:
        jdb.acl_problems = saved
    check("the run still happens (a bad ACL is a warning, not a refusal)", code == 0, out[-800:])
    check("... and the output NAMES the folder permission problem",
          "WARNING" in out and "BUILTIN\\Users" in out and "permission" in out.lower(), out[-1200:])


# ---------------------------------------------------------------------------
#   11. deep paths, and a run that must never fail in silence (2026-11-04)
# ---------------------------------------------------------------------------
#
# On 2026-11-01 the weekly task ran, failed with result 1, and left the backup
# folder still saying OK from 2026-10-25. It did the same every week after. The
# cause was one destination path too long for Windows: `~/.openjarvis/apps` was
# created on 2026-10-30, and the 235-character `graph.bin` inside it became a
# 274-character destination path once the snapshot's `.partial-XXXX.partial`
# folder name was in front of it. `CopyFile2` answers that with `WinError 3`,
# `cmd_backup` caught only `Refused`, and `pythonw.exe` has no console for the
# traceback - so nothing was written anywhere and nobody was told.
#
# The checks below pin the cause fixed, and - more important - pin it so a run
# can never again fail without saying so.


def t_a_file_deeper_than_windows_allows_is_backed_up():
    print("\n--- t_a_file_deeper_than_windows_allows_is_backed_up ---")
    # The mechanism first, so it is readable even where the limit does not bite.
    short = "C:\\Users\\alex\\.openjarvis\\appearance.json"
    check("a path that already fits is handed on untouched",
          jdb._long_path(short) == short, jdb._long_path(short))
    over = ("C:\\Users\\alex\\Documents\\Jarvis Backups\\.partial-msiqbffm.partial\\"
            "apps\\.tasks\\field-test-app-45744cbe8f9e\\app\\build\\intermediates\\"
            "desugar_graph\\debug\\dexBuilderDebug\\out\\currentProject\\"
            + "j" * 64 + "_bucket_0\\graph.bin")
    if os.name == "nt":
        got = jdb._long_path(over)
        check("a path past the Windows limit gets the \\\\?\\ prefix",
              got.startswith("\\\\?\\") and got.endswith("graph.bin"), got[:44])
        check("...and asking for it twice does not double the prefix",
              jdb._long_path(got) == got, jdb._long_path(got)[:24])
    else:
        skip("the \\\\?\\ prefix", "this is not Windows")

    # Then the real shape: the DESTINATION is long enough that the build
    # folder's own name is what pushes the copy over the line. No databases in
    # this fixture on purpose - this is the file-copy path, and SQLite has its
    # own long-path ceiling that a 200-character destination would trip
    # instead, which would test the wrong thing.
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-deep-", dir=ROOT_TMP))
    src = base / "source"
    (src / "voice").mkdir(parents=True)
    src.joinpath("config.toml").write_text("[server]\nport = 8765\n", encoding="utf-8")
    rel = f"apps/field-test-app/{'d' * 24}/{'e' * 24}/graph.bin"
    deep = src / rel
    deep.parent.mkdir(parents=True)
    deep.write_bytes(b"DEEP" * 64)
    dest = base / ("p" * 40) / ("q" * 40) / ("r" * 40) / "snapshots"
    dest.mkdir(parents=True)
    worst = len(str(dest)) + 1 + len(".partial-abcdefgh.partial") + 1 + len(rel)
    if os.name != "nt" or worst <= jdb.MAX_WINDOWS_PATH + 1:
        skip("a snapshot whose destination is past the Windows path limit",
             f"this machine does not enforce it, or the temp folder is too short "
             f"({worst} characters)")
        return

    with isolated_env(JARVIS_DATA_BACKUP_STATE_DIR=str(base / "state")):
        result = jdb.take_snapshot(src, dest)
    check("a snapshot holding a path over the limit completes and verifies",
          result["ok"] and not result["problems"], str(result["problems"])[:400])
    check("...and the deep file is IN it, not quietly left out",
          rel in result["manifest"]["files"],
          str([k for k in result["manifest"]["files"] if "graph" in k]))
    on_disk = Path(result["path"]) / rel
    try:
        with open(jdb._long_path(on_disk), "rb") as fh:
            first = fh.read(8)
    except OSError as exc:
        first = f"UNREADABLE: {exc}"
    check("...with its real bytes on disk", first == b"DEEPDEEP", str(first))
    with isolated_env(JARVIS_DATA_BACKUP_STATE_DIR=str(base / "state")):
        verified = jdb.verify_snapshot(result["path"])
    check("...and the snapshot verifies with the deep file in place",
          verified["problems"] == [], str(verified["problems"])[:300])


def t_one_file_that_will_not_copy_is_reported_and_never_a_pass():
    print("\n--- t_one_file_that_will_not_copy_is_reported_and_never_a_pass ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-poison-", dir=ROOT_TMP))
    src = build_source(base)
    dest, state = base / "snapshots", base / "state"
    dest.mkdir()
    real = jdb.shutil.copy2

    def poison(src_path, dst_path, *a, **k):
        # The 2026-11-01 shape: ONE file refuses to copy, everything else is
        # fine. It must not take the whole snapshot down with it.
        if str(src_path).endswith("owner-phone.json"):
            raise PermissionError(13, "the file is locked by another program")
        return real(src_path, dst_path, *a, **k)

    jdb.shutil.copy2 = poison
    try:
        with isolated_env(JARVIS_DATA_BACKUP_STATE_DIR=str(state)):
            code, out = _run(jdb.cmd_backup, _backup_args(src, dest, plaintext=True))
            note = dest / "last-run.txt"
            installed = state / "last-run.txt"
            note_text = note.read_text(encoding="utf-8") if note.is_file() else "ABSENT"
            installed_text = (installed.read_text(encoding="utf-8")
                              if installed.is_file() else "ABSENT")
    finally:
        jdb.shutil.copy2 = real

    snapshots = jdb.list_snapshots(dest)
    check("one file that will not copy does NOT take the snapshot down",
          len(snapshots) == 1 and len(snapshots[0]["path"].parts) > 0, str(snapshots))
    check("...the snapshot is kept as -INCOMPLETE, never as a verified one",
          len(snapshots) == 1 and snapshots[0]["incomplete"], str([r["name"] for r in snapshots]))
    check("...and last-run.txt says FAILED, naming the file",
          "FAILED" in note_text and "owner-phone.json" in note_text, note_text)
    check("...the installed folder's copy says the same, so neither can look like a pass",
          "FAILED" in installed_text and "owner-phone.json" in installed_text, installed_text)
    check("the run exits non-zero, so the task's own result is a failure",
          code == 1, str(code))
    check("...and the destination holds the rest of the data, not an empty folder",
          len(jdb.verify_snapshot(snapshots[0]["path"])["counts"]) > 0
          if snapshots else False, str(snapshots))


def t_a_run_that_dies_still_writes_last_run_in_both_folders():
    print("\n--- t_a_run_that_dies_still_writes_last_run_in_both_folders ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-dies-", dir=ROOT_TMP))
    src = build_source(base)
    dest, state = base / "snapshots", base / "state"
    dest.mkdir()
    real = jdb._fill_snapshot

    def boom(*a, **k):
        raise RuntimeError("the disk went away")

    jdb._fill_snapshot = boom
    try:
        with isolated_env(JARVIS_DATA_BACKUP_STATE_DIR=str(state)):
            code, out = _run(jdb.cmd_backup, _backup_args(src, dest, plaintext=True))
            note = dest / "last-run.txt"
            installed = state / "last-run.txt"
            note_text = note.read_text(encoding="utf-8") if note.is_file() else "ABSENT"
            installed_text = (installed.read_text(encoding="utf-8")
                              if installed.is_file() else "ABSENT")
    finally:
        jdb._fill_snapshot = real

    check("a run that died unexpectedly exits non-zero", code != 0, str(code))
    check("...writes last-run.txt in the DESTINATION saying FAILED",
          "FAILED" in note_text, note_text)
    check("...and says why, in words that name the real trouble",
          "the disk went away" in note_text, note_text)
    check("...and the same record in the INSTALLED folder",
          "FAILED" in installed_text and "the disk went away" in installed_text,
          installed_text)
    left = [p.name for p in dest.iterdir() if jdb.PARTIAL_RE.match(p.name)]
    check("...and it does not leave its own half-built folder behind", left == [], str(left))
    check("...so nothing that looks like a snapshot was left",
          jdb.list_snapshots(dest) == [], str(jdb.list_snapshots(dest)))


def t_an_abandoned_partial_is_cleared_and_never_blocks_the_next_run():
    print("\n--- t_an_abandoned_partial_is_cleared_and_never_blocks_the_next_run ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-partial-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "snapshots"
    dest.mkdir()
    old = time.time() - 3 * 3600

    # The real one found on this PC on 2026-11-04, 0 bytes in the folder listing
    # and 45 half-copied files inside it.
    abandoned = dest / ".partial-msiqbffm.partial"
    (abandoned / "apps").mkdir(parents=True)
    (abandoned / "apps" / "half-copied.db").write_bytes(b"x" * 32)
    os.utime(str(abandoned), (old, old))
    # A run that may genuinely still be going.
    fresh = dest / ".partial-stillgoing.partial"
    fresh.mkdir()
    # Two things that are NOT this tool's, and must never be touched.
    strangers_file = dest / ".video.partial"
    strangers_file.write_bytes(b"somebody else's half download")
    strangers_dir = dest / ".partial-ABCDEFGH.partial"
    strangers_dir.mkdir()
    os.utime(str(strangers_dir), (old, old))

    removed = jdb.clear_stale_partials(dest)
    check("a crashed run's own build folder is cleared",
          removed == [abandoned.name] and not abandoned.exists(), str(removed))
    check("a young one is left alone, because a run may still be using it",
          fresh.is_dir())
    check("a .partial file belonging to another program is NOT touched",
          strangers_file.is_file())
    check("...nor a folder whose name is not this tool's own shape",
          strangers_dir.is_dir())
    check("the shape cleaned up is exactly this tool's own build folder",
          bool(jdb.PARTIAL_RE.match(".partial-msiqbffm.partial"))
          and not jdb.PARTIAL_RE.match(".video.partial")
          and not jdb.PARTIAL_RE.match("jarvis-backup-20261010-163158.jbak")
          and not jdb.PARTIAL_RE.match("jarvis-snap-20261025-030001.jba"))

    # And a leftover from last week must not stop this week's snapshot.
    stale = dest / ".partial-zzzzzzzz.partial"
    stale.mkdir()
    os.utime(str(stale), (old, old))
    with isolated_env(JARVIS_DATA_BACKUP_STATE_DIR=str(base / "state")):
        result = jdb.take_snapshot(src, dest)
    check("last week's leftover does not stop this week's snapshot",
          result["ok"] and not stale.exists(),
          f"ok={result['ok']}, leftover still there={stale.exists()}")


def t_a_sealing_failure_never_leaves_the_snapshot_readable():
    print("\n--- t_a_sealing_failure_never_leaves_the_snapshot_readable ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-sealfail-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "snapshots"
    dest.mkdir()
    real = jdb._seal_folder

    def nospace(folder, out_path, passphrase):
        # NOT a Refused: a full disk, a locked file, a bug. The old code caught
        # only Refused here, so the whole readable snapshot stayed on disk while
        # the run reported a failure - a sealed backup that is not sealed.
        raise OSError(28, "There is not enough space on the disk")

    jdb._seal_folder = nospace
    try:
        with isolated_env(JARVIS_DATA_BACKUP_STATE_DIR=str(base / "state")):
            why = _raised(lambda: jdb.take_snapshot(src, dest, passphrase="a phrase"))
            left = [str(f) for f in _files_under(dest)]
    finally:
        jdb._seal_folder = real

    check("a sealing failure that is NOT a clean refusal still stops the run",
          isinstance(why, OSError), repr(why))
    check("...and leaves NO readable copy of the data behind",
          not any(name.endswith(".db") for name in left), str(left[:5]))
    check("...and no snapshot of any kind is left to be mistaken for one",
          jdb.list_snapshots(dest) == [], str(jdb.list_snapshots(dest)))


def t_retention_can_only_touch_this_tools_own_files():
    print("\n--- t_retention_can_only_touch_this_tools_own_files ---")
    base = Path(tempfile.mkdtemp(prefix="jarvis-databak-own-", dir=ROOT_TMP))
    src = build_source(base)
    dest = base / "snapshots"
    dest.mkdir()
    jbak = dest / "jarvis-backup-20261010-163158.jbak"
    jbak.write_bytes(b"JBAK1" + b"x" * 64)
    stranger = dest / ".video.partial"
    stranger.write_bytes(b"somebody else's half download")
    note = dest / "notes.txt"
    note.write_text("the owner's own note", encoding="utf-8")
    plain_copy = dest / "jarvis-data-2026-10-13-223631"
    plain_copy.mkdir()
    (plain_copy / "memory.db").write_bytes(b"old plain copy")
    stale_incomplete = dest / f"jarvis-snap-20200101-000000{jdb.INCOMPLETE}"
    stale_incomplete.mkdir()
    # Older than STALE_DAYS relative to the `now` the runs below are given, so
    # this check does not depend on today's date.
    long_ago = 1_700_010_000 - 30 * 86400
    os.utime(str(stale_incomplete), (long_ago, long_ago))

    with isolated_env(JARVIS_DATA_BACKUP_STATE_DIR=str(base / "state")):
        made = [jdb.take_snapshot(src, dest, keep=2, now=1_700_010_000 + i)["name"]
                for i in range(4)]
    names = [r["name"] for r in jdb.list_snapshots(dest)]
    complete = [n for n in names if not n.endswith(jdb.INCOMPLETE)]

    check("the owner's encrypted .jbak file is untouched", jbak.is_file())
    check("another program's .partial file is untouched", stranger.is_file())
    check("a file of the owner's in the same folder is untouched", note.is_file())
    check("the older plain copy is untouched",
          plain_copy.is_dir() and (plain_copy / "memory.db").is_file())
    check("only the newest 2 complete snapshots are kept",
          len(complete) == 2 and made[-1] in complete, str(complete))
    check("a failed snapshot older than the stale window is cleared",
          not stale_incomplete.exists(), str(names))
    check("nothing this tool did not make was ever in `removed`",
          all(jdb.SNAP_RE.match(n) or jdb.PARTIAL_RE.match(n) for n in names),
          str(names))


def t_a_locked_database_is_copied_still_locked_and_checked():
    """Atlas can lock memory.db with SQLCipher. To plain sqlite3 that file is
    "not a database", so until 2026-12-23 every weekly run after a lock was
    INCOMPLETE and held no memory at all."""
    sys.path.insert(0, str(HERE))
    sys.path.append(str(HERE / "rebuilt"))
    import jarvis_sealed_db as sealed
    for name in ("memory.db", *sealed.PRIVATE_FILES):
        check(f"{name}: this tool asks for the same key as the backend",
              jdb.lock_key_target(name) == sealed.target_for(name))
    if jdb._cipher is None:
        skip("a locked database is copied", "sqlcipher3 is not installed here")
        return
    keys: dict = {}

    class Store:
        def __init__(self, target):
            self.target = target

        def read(self):
            return keys.get(self.target)

        def write(self, value):
            keys[self.target] = value

    base = Path(tempfile.mkdtemp(dir=ROOT_TMP))
    src, dest = base / "live", base / "snaps"
    src.mkdir()
    dest.mkdir()
    conn = sqlite3.connect(str(src / "memory.db"))
    conn.execute("CREATE TABLE facts (body TEXT)")
    conn.executemany("INSERT INTO facts VALUES (?)", [("CANARY-WORD",)] * 6)
    conn.commit()
    conn.close()
    done = sealed.seal(src / "memory.db", store_factory=lambda *_a, **_k: Store(sealed.KEY_TARGET))
    check("the fixture is really locked", done.get("ok") and jdb.is_locked_db(src / "memory.db"),
          done)
    for plain in src.glob("memory.db.plain.*"):
        plain.unlink()
    was, jdb.KEY_STORE = jdb.KEY_STORE, Store
    try:
        made = jdb.take_snapshot(src, dest)
        copy = Path(made["path"]) / "memory.db"
        check("the snapshot is complete", made["ok"], made["problems"])
        check("the copy is still locked, so no fact is readable in it",
              jdb.is_locked_db(copy) and b"CANARY-WORD" not in copy.read_bytes())
        check("verify and restore open it with the key and count its rows",
              jdb.verify_snapshot(made["path"])["counts"].get("memory.db") == 6
              and jdb.restore_snapshot(made["path"], base / "back", source=src)["counts"]
              .get("memory.db") == 6)
        keys.clear()
        made = jdb.take_snapshot(src, dest)
        check("with no key it is INCOMPLETE and says why, and still carries the locked file",
              not made["ok"] and "locked" in " ".join(made["problems"])
              and jdb.is_locked_db(Path(made["path"]) / "memory.db"), made["problems"])
    finally:
        jdb.KEY_STORE = was


def t_a_database_in_its_own_folder_is_snapshotted_whole():
    base = Path(tempfile.mkdtemp(dir=ROOT_TMP))
    src, dest = base / "live", base / "snaps"
    (src / "medical").mkdir(parents=True)
    dest.mkdir()
    conn = make_wal_db(src / "medical" / "health.db", rows=4)
    try:
        made = jdb.take_snapshot(src, dest)
        folder = Path(made["path"]) / "medical"
        check("medical/health.db is a checked database, its log folded in",
              made["ok"] and made["manifest"]["databases"]["medical/health.db"]["rows"] == 4
              and sorted(p.name for p in folder.iterdir()) == ["health.db"], made["problems"])
    finally:
        conn.close()


def main() -> int:
    global ROOT_TMP
    ROOT_TMP = tempfile.mkdtemp(prefix="jarvis-databak-")
    jdb.KEY_STORE = lambda target: _FakeKeyStore(target)
    # Every run now writes `last-run.txt` into the installed folder as well as
    # the destination. Point "the installed folder" at this suite's own temp
    # folder so the suite can never write into a real install - and so the
    # checks that assert BOTH copies are testing a folder this file owns.
    os.environ["JARVIS_DATA_BACKUP_STATE_DIR"] = str(Path(ROOT_TMP) / "installed")
    try:
        for fn in (t_no_network_call_anywhere_in_the_tool,
                   t_a_database_living_in_its_wal_is_snapshotted_whole,
                   t_a_broken_snapshot_is_caught_and_not_counted,
                   t_a_failed_snapshot_is_kept_but_never_counted,
                   t_it_never_writes_into_the_folder_it_reads,
                   t_a_restore_really_puts_the_data_back,
                   t_keeping_the_newest_few_touches_nothing_else,
                   t_a_sealed_snapshot_round_trips,
                   t_a_snapshot_is_sealed_by_default_and_leaves_no_plaintext_db,
                   t_old_plaintext_snapshots_are_named_with_the_owner_s_own_command,
                   t_the_snapshot_destination_holds_no_plaintext_canary,
                   t_the_acl_check_names_other_user_aces,
                   t_a_sealed_run_warns_when_the_data_folder_is_readable_by_others,
                   t_verify_opens_a_key_sealed_snapshot,
                   t_plaintext_is_written_only_when_explicitly_asked,
                   t_sealing_without_the_library_writes_nothing,
                   t_a_nordlocker_locker_is_refused_as_a_destination,
                   t_two_runs_inside_one_second_do_not_collide,
                   t_a_refused_run_still_leaves_a_trace,
                   t_the_data_folder_follows_the_same_setting_jarvis_uses,
                   t_a_passphrase_without_seal_refuses_rather_than_ignoring_it,
                   t_the_weekly_task_has_no_window_and_needs_no_administrator,
                   t_the_destination_is_the_folder_the_owner_chose_in_the_app,
                   t_the_weekly_tasks_own_command_line_follows_the_setting,
                   t_a_folder_inside_the_live_data_folder_is_refused_and_nothing_is_written,
                   t_a_chosen_folder_that_is_gone_fails_loudly,
                   t_an_unwritable_folder_fails_loudly,
                   t_the_other_drive_is_a_note_and_the_program_folder_is_a_refusal,
                   t_a_file_deeper_than_windows_allows_is_backed_up,
                   t_one_file_that_will_not_copy_is_reported_and_never_a_pass,
                   t_a_run_that_dies_still_writes_last_run_in_both_folders,
                   t_an_abandoned_partial_is_cleared_and_never_blocks_the_next_run,
                   t_a_sealing_failure_never_leaves_the_snapshot_readable,
                   t_retention_can_only_touch_this_tools_own_files,
                   t_a_locked_database_is_copied_still_locked_and_checked,
                   t_a_database_in_its_own_folder_is_snapshotted_whole):
            try:
                fn()
            except Exception:
                FAILED.append(fn.__name__)
                traceback.print_exc()
    finally:
        shutil.rmtree(ROOT_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
