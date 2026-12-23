#!/usr/bin/env python3
"""restore_drill.py - prove that a backup really gives the data back.

It takes the newest backup of each kind, restores it into a spare folder with
the SAME code a real restore uses, opens everything, and compares it with the
live data:

  * the weekly copy (`jarvis-snap-*.jba`, tools/jarvis_data_backup.py);
  * the app's own backup (`*.jbak`, Settings -> Backups), which needs its
    recovery code. You type it; it is never printed or saved.

    python tools/restore_drill.py                  # both kinds
    python tools/restore_drill.py --weekly-only    # no recovery code needed
    python tools/restore_drill.py --selftest       # on made-up data

WHAT IT NEVER DOES
  Nothing is written to the live data or to Windows Credential Manager: every
  destination is pointed at the spare folder, and the key store is swapped for
  one held in memory while the restore runs. The spare folder holds readable
  private data, so it is deleted at the end (`--keep` leaves it and says where).
  It prints names, counts and sizes. Never a row, a key or the recovery code.

THE ANSWER
  PASS (exit 0), FAIL (exit 1), or NOT TESTED (exit 2). A backup that could not
  be tried is NOT TESTED, never a pass.
"""
from __future__ import annotations

import argparse
import contextlib
import getpass
import hashlib
import io
import os
import shutil
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
for _p in (str(REPO / "backend" / "rebuilt"), str(REPO / "backend"), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import jarvis_data_backup as weekly  # noqa: E402

PASS, FAIL, NOT_TESTED = "PASS", "FAIL", "NOT TESTED"
OLD_DAYS = 8
SIDE = ("-wal", "-shm", "-journal")


class Result:
    def __init__(self, title: str):
        self.title, self.good, self.bad, self.notes = title, [], [], []
        self.not_tested = ""

    @property
    def verdict(self) -> str:
        if self.bad:
            return FAIL
        return NOT_TESTED if self.not_tested else PASS

    def show(self) -> None:
        print(f"\n== {self.title}: {self.verdict}")
        if self.not_tested:
            print(f"  {self.not_tested}")
        for mark, lines in (("PROBLEM", self.bad), ("ok", self.good), ("note", self.notes)):
            for line in lines:
                print(f"  {mark:7} {line}")


# ------------------------------------------------------------------ comparing

def table_rows(path: Path) -> dict:
    """{table: [row fingerprints], or None when it cannot be read}. The search
    indexes SQLite builds for itself are left out: they are made from the rows."""
    conn = weekly._connect_ro(path)
    try:
        listed = conn.execute("SELECT name, sql FROM sqlite_master WHERE type='table' "
                              "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        virtual = [n for n, sql in listed
                   if str(sql or "").lstrip().upper().startswith("CREATE VIRTUAL")]
        out = {}
        for name, _sql in listed:
            if name in virtual or any(name.startswith(v + "_") for v in virtual):
                continue
            quoted = name.replace('"', '""')
            try:
                out[name] = [hashlib.sha256(repr(tuple(row)).encode("utf-8", "replace")).digest()
                             for row in conn.execute(f'SELECT * FROM "{quoted}"')]
            except weekly.DB_ERRORS:
                out[name] = None
        return out
    finally:
        conn.close()


def compare_db(name: str, live: Path, restored: Path, made_at: float, out: Result) -> None:
    """One database, live against restored. `made_at` is when the backup was."""
    if not restored.is_file():
        if live.stat().st_mtime < made_at:
            out.bad.append(f"{name} was already on this PC when the backup was made, and "
                           f"is not in it")
        else:
            out.notes.append(f"{name} is not in the backup and has changed since it was made, "
                             f"so it may be new")
        return
    try:
        before = table_rows(restored)
    except weekly.DB_ERRORS as exc:
        out.bad.append(f"{name} was restored but does not open ({exc})")
        return
    try:
        now = table_rows(live)
    except weekly.DB_ERRORS as exc:
        out.notes.append(f"{name}: restored and opens, but the live one could not be read to "
                         f"compare ({exc})")
        return
    kept = gone = newer = 0
    for table, rows in before.items():
        if rows is None or now.get(table) is None:
            continue
        have = set(now[table])
        same = sum(1 for r in rows if r in have)
        kept, gone = kept + same, gone + len(rows) - same
        newer += sum(1 for r in now[table] if r not in set_of(rows))
    unread = [t for t, rows in before.items() if rows is None]
    if unread:
        out.bad.append(f"{name}: could not read {', '.join(unread)} after the restore")
        return
    words = f"{name}: {kept} rows identical to today"
    if gone:
        words += f", {gone} you have since changed or removed"
    if newer:
        words += f", {newer} new or changed since the backup"
    out.good.append(words)
    if gone and not kept:
        out.notes.append(f"{name}: no row matches today's, so the comparison proves little")
    fresh = sorted(t for t in now if t not in before)
    if fresh:
        out.notes.append(f"{name}: {', '.join(fresh)} is not in the backup's copy (it may be "
                         f"newer than the backup)")


_SETS: dict = {}


def set_of(rows: list) -> set:
    key = id(rows)
    if key not in _SETS:
        _SETS.clear()
        _SETS[key] = set(rows)
    return _SETS[key]


def live_databases(source: Path) -> dict:
    """{name: path} for each of Atlas's own databases."""
    out = {p.name: p for p in sorted(source.glob("*.db"))}
    for name in weekly.NESTED_DATABASES:
        if (source / name).is_file():
            out[name] = source / name
    return out


def size_words(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB" if n >= 1024 * 1024 / 10 else f"{max(1, n // 1024)} KB"


def left_out(source: Path, restored: Path, reasons, out: Result, skip=()) -> None:
    """Everything on this PC that the backup does not hold, by top-level name."""
    for entry in sorted(source.iterdir()):
        if entry.name in skip or entry.name.endswith(SIDE) or entry.suffix == ".db":
            continue
        why = reasons(entry.name)
        if entry.is_file():
            if not (restored / entry.name).is_file():
                out.notes.append(f"left out: {entry.name} ({size_words(entry.stat().st_size)})"
                                 + (f" - {why}" if why else " - no reason is written down"))
            continue
        files = [(f, r) for f, r in weekly._walk_files(entry) if not r.endswith(SIDE)]
        missing = [f for f, r in files if not (restored / entry.name / r).is_file()]
        if missing:
            size = sum(f.stat().st_size for f in missing)
            out.notes.append(f"left out: {len(missing)} of {len(files)} files in {entry.name}/ "
                             f"({size_words(size)})"
                             + (f" - {why}" if why else " - no reason is written down"))


def age(made_at: float, out: Result) -> None:
    days = int((time.time() - made_at) // 86400)
    said = time.strftime("%d %B %Y, %H:%M", time.localtime(made_at))
    line = f"made {said} ({days} day{'' if days == 1 else 's'} ago)"
    if days > OLD_DAYS:
        out.notes.append(f"{line}. Anything newer is NOT protected: make a new one")
    else:
        out.good.append(line)


# ------------------------------------------------------------ the weekly copy

def drill_weekly(source: Path, folder: Path, spare: Path) -> Result:
    out = Result("The weekly copy")
    good = [s for s in weekly.list_snapshots(folder) if not s["incomplete"]]
    broken = [s for s in weekly.list_snapshots(folder) if s["incomplete"]]
    if broken:
        out.bad.append(f"{len(broken)} weekly run(s) ended INCOMPLETE. Read last-run.txt in "
                       f"the backup folder for the reason")
    if not good:
        out.not_tested = "There is no finished weekly copy in the backup folder."
        return out
    newest = max(good, key=lambda s: s["at"])
    try:
        key = weekly.default_passphrase(create=False) if newest["sealed"] else None
        done = weekly.restore_snapshot(newest["path"], spare, passphrase=key, source=source)
    except Exception as exc:                       # noqa: BLE001 - any refusal is the answer
        out.bad.append(f"{newest['name']} could not be restored: {exc}")
        return out
    out.good.append(f"{newest['name']} restored into a spare folder")
    out.bad.extend(done["problems"])
    made_at = float(done["manifest"].get("created_epoch") or 0)
    age(made_at, out)
    for name, entry in sorted(done["manifest"].get("files", {}).items()):
        f = spare / name
        if not weekly._is_file(f) or weekly.sha256_file(f) != entry.get("sha256"):
            out.bad.append(f"{name} did not come back as it was saved")
    for name, live in live_databases(source).items():
        compare_db(name, live, spare / name, made_at, out)
    why = {e["path"]: e["why"] for e in done["manifest"].get("excluded", [])}
    left_out(source, spare, lambda n: why.get(n, ""), out)
    return out


# ----------------------------------------------------------- the app's backup

class MemoryStore:
    """Stands in for Credential Manager while a restore runs."""
    items: dict = {}

    def __init__(self, target=""):
        self.target = target

    def read(self):
        return self.items.get(self.target)

    def write(self, value):
        self.items[self.target] = value


@contextlib.contextmanager
def restoring_into(B, spare: Path):
    """Point every place `_apply_restore` can write to at `spare`."""
    import jarvis_token_store as ts
    program = spare.parent / (spare.name + "-program")
    program.mkdir()
    swaps = {(B, "_config_dir"): lambda: spare,
             (B, "_source_dir"): lambda: program,
             (B, "_medical_db"): lambda: spare / "medical" / "health.db",
             (B, "_toml_source"): lambda: program / "jarvis-framework.toml",
             (B, "_addon_roots"): lambda: {t: spare / t for t in
                                           ("private", "skills", "skills-off", "plugins")},
             (ts, "WindowsStore"): MemoryStore}
    old = {k: getattr(*k) for k in swaps}
    MemoryStore.items = {}
    for (mod, name), new in swaps.items():
        setattr(mod, name, new)
    try:
        yield program
    finally:
        for (mod, name), was in old.items():
            setattr(mod, name, was)


def newest_jbak(folder: Path):
    files = [p for p in folder.glob("*.jbak") if p.is_file()]
    return max(files, key=lambda p: p.stat().st_mtime) if files else None


def drill_app(source: Path, folder: Path, spare: Path, code: str) -> Result:
    out = Result("The app's own backup")
    path = newest_jbak(folder)
    if path is None:
        out.not_tested = "There is no .jbak file in the backup folder."
        return out
    if not code.strip():
        out.not_tested = f"{path.name} needs its recovery code, and none was given."
        return out
    try:
        import jarvis_backup as B
    except Exception as exc:                       # noqa: BLE001
        out.not_tested = f"The backup code could not be loaded ({type(exc).__name__})."
        return out
    try:
        archive = B.decrypt_blob(path.read_bytes(), code)
        manifest = B._read_manifest(archive)
    except Exception as exc:                       # noqa: BLE001 - WrongCode says it plainly
        out.bad.append(f"{path.name} did not open: {exc}")
        return out
    # Read before the swap: the keys this PC uses now.
    keys_now = {"chat_history_key": B._chat_history_key_b64(),
                "study_decks_key": B._study_decks_key_b64(),
                "medical_key": B._medical_key_b64(), "job_files_key": B._job_files_key_b64()}
    try:
        with restoring_into(B, spare) as program:
            applied = B._apply_restore(archive)
    except Exception as exc:                       # noqa: BLE001
        out.bad.append(f"{path.name} opened, but the restore was refused: {exc}")
        return out
    out.good.append(f"{path.name} opened with your code and restored into a spare folder")
    made_at = float(manifest.get("created_at") or path.stat().st_mtime)
    age(made_at, out)
    if applied.get("skipped"):
        out.bad.append(f"{applied['skipped']} file(s) in the backup were skipped by the restore")
    if applied.get("chat_history_refused"):
        out.bad.append("the chat history in this backup cannot be opened by any key")
    for name in manifest.get("excluded_dbs") or []:
        out.bad.append(f"the backup itself says it is missing {name}")

    where = {B.MEDICAL_DB: B.MEDICAL_ARCHIVE_DB, B.TRACKER_DB: B.TRACKER_ARCHIVE_DB}
    for name, counts in sorted((manifest.get("databases") or {}).items()):
        got = B._table_counts(spare / where.get(name, name))
        if got != counts:
            out.bad.append(f"{name}: the restored row counts are not the ones the backup "
                           f"recorded")
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        for label, member, target in (
                ("chat history", "secrets/chat-history-key.b64", "chat_history_key"),
                ("review decks", "secrets/study-decks-key.b64", "study_decks_key"),
                ("medical record", "secrets/medical-key.b64", "medical_key"),
                ("job files", B.JOB_FILES_KEY_ARCHIVE, "job_files_key")):
            if member not in zf.namelist():
                continue
            carried = zf.read(member).decode("ascii", "ignore").strip()
            if target == "chat_history_key":
                good = B._chat_history_key_opens(carried, spare / B.CHAT_HISTORY_DB)
                (out.good if good else out.bad).append(
                    f"{label}: the key inside the backup "
                    + ("opens it" if good else "does NOT open it"))
            elif carried == keys_now[target]:
                out.good.append(f"{label}: the key inside the backup is the one in use now")
            else:
                out.notes.append(f"{label}: the backup carries a different key from the one in "
                                 f"use now, so this drill cannot say it opens")

    for name, live in live_databases(source).items():
        why = B.NOT_BACKED_UP.get(Path(name).name, "")
        if Path(name).name in ("approvals.db", "holds.db"):
            why = "cards waiting for an answer, not memory"
        if why:
            out.notes.append(f"left out on purpose: {name} - {why}")
            continue
        compare_db(name, live, spare / name, made_at, out)
    code_files = len(list(program.glob("*.py")))
    out.good.append(f"{code_files} program files came back")

    def reason(name: str) -> str:
        return (weekly.EXCLUDED_DIRS.get(name)
                or next((w for p, w in B.NOT_BACKED_UP_PATHS.items()
                         if p == name or p.startswith(name + "/")), ""))
    left_out(source, spare, reason, out, skip=B._own_settings_files())
    return out


# ------------------------------------------------------------------- the runs

def run(source: Path, folder: Path, *, code=None, do_weekly=True, do_app=True,
        keep=False) -> list:
    """The results. `code` None means "ask at the keyboard if one is needed"."""
    base = Path(tempfile.mkdtemp(prefix="atlas-restore-drill-"))
    results = []
    try:
        if do_weekly:
            (base / "weekly").mkdir()
            results.append(drill_weekly(source, folder, base / "weekly"))
        if do_app:
            if code is None and newest_jbak(folder) is not None:
                code = getpass.getpass("Recovery code for your newest app backup (nothing "
                                       "shows as you type; Enter to skip): ")
            (base / "app").mkdir()
            results.append(drill_app(source, folder, base / "app", code or ""))
    finally:
        if keep:
            print(f"\nThe restored copies were KEPT, readable, in {base}. Delete that folder "
                  f"when you are done.")
        else:
            weekly._remove(base)
            if base.exists():
                print(f"\nCould not delete the spare folder {base}. It holds readable private "
                      f"data: delete it yourself.")
    return results


def made_up(base: Path) -> tuple:
    """A small made-up data folder and its backups: (source, folder, code)."""
    import sqlite3
    import jarvis_backup as B
    source, folder = base / "data", base / "backups"
    source.mkdir()
    folder.mkdir()
    for name in ("memory.db", "goals.db", "privacy/tracker.db"):
        p = source / name
        p.parent.mkdir(exist_ok=True)
        c = sqlite3.connect(str(p))
        c.execute("CREATE TABLE things (id INTEGER, words TEXT)")
        c.executemany("INSERT INTO things VALUES (?, ?)", [(i, f"made-up {i}") for i in range(9)])
        c.commit()
        c.close()
    (source / "folders.json").write_text('{"folders": []}', encoding="utf-8")
    (source / "notes").mkdir()
    (source / "notes" / "todo.md").write_text("buy milk", encoding="utf-8")
    weekly.take_snapshot(source, folder, passphrase="made-up")
    saved = (B._config_dir, B._source_dir, B._medical_db, B._toml_source)
    try:
        B._config_dir = lambda: source
        B._source_dir = lambda: base
        B._medical_db = lambda: source / "medical" / "health.db"
        B._toml_source = lambda: None
        code = B.backup_now(str(folder))["recovery_code"]
    finally:
        B._config_dir, B._source_dir, B._medical_db, B._toml_source = saved
    return source, folder, code


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Restore the newest backups into a spare folder "
                                             "and compare them with the live data.")
    ap.add_argument("--folder", help="the backup folder (default: the one chosen in Settings)")
    ap.add_argument("--source", help="the live data folder (default: the one Atlas uses)")
    ap.add_argument("--weekly-only", action="store_true", help="skip the app's own backup")
    ap.add_argument("--app-only", action="store_true", help="skip the weekly copy")
    ap.add_argument("--keep", action="store_true", help="keep the restored copies")
    ap.add_argument("--selftest", action="store_true", help="run on made-up data")
    args = ap.parse_args(argv)
    if args.selftest:
        base = Path(tempfile.mkdtemp(prefix="atlas-restore-drill-self-"))
        was = weekly.KEY_STORE
        try:
            weekly.KEY_STORE = lambda _t: type("S", (), {"read": lambda s: "made-up"})()
            source, folder, code = made_up(base)
            results = run(source, folder, code=code)
        finally:
            weekly.KEY_STORE = was
            weekly._remove(base)
    else:
        source = Path(args.source) if args.source else weekly.default_source()
        folder = Path(args.folder) if args.folder else (weekly.chosen_destination()
                                                        or weekly.DEFAULT_DEST)
        if not source.is_dir() or not folder.is_dir():
            print(f"NOT TESTED: {source if not source.is_dir() else folder} is not there.")
            return 2
        results = run(source, folder, do_weekly=not args.app_only,
                      do_app=not args.weekly_only, keep=args.keep)
    for r in results:
        r.show()
    verdicts = [r.verdict for r in results]
    print("\nRESULT: " + ", ".join(f"{r.title}: {r.verdict}" for r in results))
    if FAIL in verdicts:
        return 1
    return 2 if NOT_TESTED in verdicts else 0


if __name__ == "__main__":
    raise SystemExit(main())
