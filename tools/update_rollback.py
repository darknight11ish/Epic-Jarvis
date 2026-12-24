"""Put the previous backend back when an update did not come back healthy.

The deploy tool (tools/reconcile_live_backend.py) already keeps a copy of every
file it overwrites, in a `_jarvis-deploy-backup-tool-<stamp>` folder with a
`_journal.json` naming each one. This module is what USES that copy on its own:
`tools/update_backend.py` calls it when a required check fails, or when the new
backend does not come back after its restart. It also trims the oldest of those
folders, only after the owner has said yes on the card that asks.

WHAT A RESTORE WILL AND WILL NOT TOUCH
  - Only paths the deploy's own journal names, plus the look spec when this run
    replaced it. Those are program files.
  - Never a database, memory, chat history, settings (`*.toml`), a key or a log,
    even if a journal named one (`DATA_SUFFIXES`). A copy from before the update
    must never replace newer data.
  - A program file somebody changed AFTER the update wrote it is left alone and
    named (the record holds the hash of what the update wrote).
  - Nothing is deleted. Whatever a restore replaces or removes is moved into
    `_replaced-by-rollback` inside the backup folder.

A RESTORE CAN BE INTERRUPTED AND RUN AGAIN. Each file is swapped in with one
rename, a file already back is skipped, and the record says `rolling_back` until
every file is, so the next run finishes the job before it does anything else.

It cannot undo the desktop app's own installer, and it does not undo a change a
newer backend made inside a database. Both are said in the report.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from datetime import datetime, timedelta
from pathlib import Path

#: Written by tools/reconcile_live_backend.py (its BACKUP_PREFIX / JOURNAL_NAME).
BACKUP_PREFIX = "_jarvis-deploy-backup-tool-"
JOURNAL_NAME = "_journal.json"
#: Beside the update's logs, inside the backend folder.
RECORD_REL = Path("_jarvis-logs") / "update-record.json"
RECORD_VERSION = 1
#: Where a restore puts what it replaces, inside the newest backup folder.
REPLACED_DIR = "_replaced-by-rollback"
LOOK_SPEC_NAME = "jarvis-visual-spec.json"
LOOK_SPEC_BEFORE = "_look-spec-before.json"
#: The release's own markers. Restored last, so an interrupted restore never
#: claims the old version over files that are still new.
MARKERS = ("SOURCE-COMMIT", "VERSION", "DEPLOY-MANIFEST")
#: Data and settings. Never restored over, whatever a journal says.
DATA_SUFFIXES = (".db", ".sqlite", ".sqlite3", ".db-wal", ".db-shm", ".jsonl",
                 ".toml", ".env", ".key", ".pem", ".log")
#: What a trim keeps: the newest few, and everything from the last two weeks.
KEEP_BACKUPS = 10
KEEP_DAYS = 14

#: Record states.
APPLYING = "applying"              # files are being written or checked
AWAITING_START = "awaiting_start"  # kept; the new backend has not been seen yet
HEALTHY = "healthy"                # the new backend answered after its restart
KEPT = "kept"                      # kept although a reported check failed
ROLLING_BACK = "rolling_back"      # a restore started and has not finished
ROLLED_BACK = "rolled_back"
ROLLBACK_FAILED = "rollback_failed"
#: A run in one of these states was cut off, so its backups still count.
UNFINISHED = (APPLYING, ROLLING_BACK, ROLLBACK_FAILED)


def record_path(backend) -> Path:
    return Path(backend) / RECORD_REL


def read_record(backend) -> dict:
    """The last update's record, or {} when there is none that can be read."""
    try:
        doc = json.loads(record_path(backend).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(doc, dict) or doc.get("version") != RECORD_VERSION:
        return {}
    return doc


def write_record(backend, record: dict) -> bool:
    """Write the record in one rename. False (never an exception) when it cannot."""
    path = record_path(backend)
    temp = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp.write_text(json.dumps(dict(record, version=RECORD_VERSION), indent=1,
                                   sort_keys=True), encoding="utf-8")
        os.replace(temp, path)
        return True
    except OSError:
        return False


def backup_folders(backend) -> list:
    """Every deploy backup folder's name, oldest first (the stamp sorts)."""
    try:
        return sorted(p.name for p in Path(backend).iterdir()
                      if p.name.startswith(BACKUP_PREFIX) and p.is_dir())
    except OSError:
        return []


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return ""


def _sha(path: Path) -> str:
    """A file's hash, or "" when it is not there."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return ""


def _inside(root: Path, rel: str) -> "Path | None":
    target = (root / rel).resolve()
    return target if root in target.parents else None


def begin(backend, *, commit: str = "") -> dict:
    """Start this run's record BEFORE anything is written.

    A previous run that was cut off leaves its backups in the new record, so a
    restore still reaches the last version that finished. A release that was
    undone before is remembered until an update succeeds.
    """
    old = read_record(backend)
    cut_off = old.get("state") in UNFINISHED
    record = {
        "state": APPLYING,
        "backups": list(old.get("backups") or []) if cut_off else [],
        "extra": list(old.get("extra") or []) if cut_off else [],
        "sealed": dict(old.get("sealed") or {}) if cut_off else {},
        "before": backup_folders(backend),
        "version_before": (old.get("version_before") if cut_off and old.get("backups") else "")
        or _read_text(Path(backend) / "VERSION"),
        "commit": commit,
        "undone_commit": old.get("undone_commit") or "",
    }
    write_record(backend, record)
    return record


def note_new_backups(backend, record: dict) -> list:
    """Add the backup folder(s) made since `begin` to the record; return them."""
    before = set(record.get("before") or [])
    new = [name for name in backup_folders(backend) if name not in before]
    have = list(record.get("backups") or [])
    record["backups"] = have + [name for name in new if name not in have]
    write_record(backend, record)
    return new


def journal_entries(backend, record: dict) -> tuple:
    """One entry per path, taken from the OLDEST backup that has it.

    Returns (entries, problems). An unreadable journal is a problem, never an
    empty list that would read as "nothing changed".
    """
    entries: dict = {}
    problems = []
    for folder in record.get("backups") or []:
        try:
            doc = json.loads((Path(backend) / folder / JOURNAL_NAME)
                             .read_text(encoding="utf-8"))
            rows = list(doc["entries"])
            paths = [str(row["path"]).replace("\\", "/") for row in rows]
        except (OSError, ValueError, KeyError, TypeError):
            problems.append(f"the backup list in {folder} cannot be read")
            continue
        for rel, row in zip(paths, rows):
            if rel and rel not in entries and not rel.endswith(".pyc"):
                entries[rel] = dict(row, path=rel, folder=folder)
    for row in record.get("extra") or []:
        entries.setdefault(row["path"], dict(row))
    return list(entries.values()), problems


def changed_files(backend, record: dict) -> tuple:
    """(program files this update really changed, problems). Markers left out."""
    entries, problems = journal_entries(backend, record)
    live = Path(backend)
    changed = []
    for entry in entries:
        rel = entry["path"]
        if rel in MARKERS:
            continue
        if entry.get("existed") and entry.get("kind") != "dir":
            saved = _sha(live / entry["folder"] / str(entry.get("backup") or ""))
            if saved and saved == _sha(live / rel):
                continue
        changed.append(rel)
    return sorted(changed), problems


def seal(backend, record: dict) -> None:
    """Remember what the update wrote, so a restore can spot later changes."""
    entries, _problems = journal_entries(backend, record)
    live = Path(backend)
    record["sealed"] = {e["path"]: _sha(live / e["path"]) for e in entries
                        if e.get("kind") != "dir"}
    write_record(backend, record)


def keep_look_spec(backend, record: dict) -> None:
    """Copy the look spec into this run's backup BEFORE it is replaced."""
    live = Path(backend)
    backups = record.get("backups") or []
    spec = live / LOOK_SPEC_NAME
    if not backups or not spec.is_file():
        return
    if any(row.get("path") == LOOK_SPEC_NAME for row in record.get("extra") or []):
        return
    try:
        shutil.copy2(spec, live / backups[-1] / LOOK_SPEC_BEFORE)
    except OSError:
        return
    record.setdefault("extra", []).append(
        {"path": LOOK_SPEC_NAME, "existed": True, "backup": LOOK_SPEC_BEFORE,
         "folder": backups[-1], "kind": "file"})
    write_record(backend, record)


def seal_path(backend, record: dict, rel: str) -> None:
    record.setdefault("sealed", {})[rel] = _sha(Path(backend) / rel)
    write_record(backend, record)


def _set_aside(target: Path, aside: Path) -> None:
    """Move `target` out of the way without overwriting an earlier set-aside."""
    aside.parent.mkdir(parents=True, exist_ok=True)
    spare, number = aside, 1
    while spare.exists():
        number += 1
        spare = aside.with_name(f"{aside.name}.{number}")
    os.replace(target, spare)


def restore(backend, record: dict) -> dict:
    """Put every changed program file back. Safe to run again after a cut-off.

    Returns {"ok", "restored", "removed", "skipped", "failed"}: `skipped` are
    files left alone on purpose (data, or changed since the update), `failed`
    are files that should be back and are not.
    """
    live = Path(backend).resolve()
    entries, problems = journal_entries(live, record)
    report = {"ok": False, "restored": [], "removed": [], "skipped": [],
              "failed": list(problems)}
    backups = record.get("backups") or []
    if not backups:
        report["failed"].append("no backup folder was recorded for that update")
        return report
    record["state"] = ROLLING_BACK
    write_record(live, record)
    aside_root = live / backups[-1] / REPLACED_DIR
    sealed = record.get("sealed") or {}
    entries.sort(key=lambda e: (e["path"] in MARKERS, e["path"]))
    for entry in entries:
        rel = entry["path"]
        try:
            target = _inside(live, rel)
            if target is None:
                report["failed"].append(f"{rel}: the path leaves the backend folder")
                continue
            if rel.lower().endswith(DATA_SUFFIXES):
                report["skipped"].append(f"{rel}: data or settings, never restored over")
                continue
            source = None
            if entry.get("existed"):
                source = _inside((live / entry["folder"]).resolve(),
                                 str(entry.get("backup") or ""))
                if source is None or not source.exists():
                    report["failed"].append(f"{rel}: its saved copy is missing")
                    continue
            if entry.get("kind") == "dir":
                if target.exists():
                    _set_aside(target, aside_root / rel)
                if source is None:
                    report["removed"].append(rel)
                else:
                    shutil.copytree(source, target)
                    report["restored"].append(rel)
                continue
            now = _sha(target)
            if now == (_sha(source) if source is not None else ""):
                continue                                          # already back
            # A missing file is a restore cut off between its two moves, not
            # somebody's change.
            if now and rel in sealed and now != sealed[rel]:
                report["skipped"].append(
                    f"{rel}: changed after the update, so it was left alone")
                continue
            if source is None:
                _set_aside(target, aside_root / rel)
                report["removed"].append(rel)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                temp = target.with_name(target.name + ".rollback-tmp")
                shutil.copy2(source, temp)
                if target.exists():
                    _set_aside(target, aside_root / rel)
                os.replace(temp, target)
                report["restored"].append(rel)
        except OSError as exc:
            report["failed"].append(f"{rel}: {type(exc).__name__}: {exc}")
    _drop_bytecode(live, report["restored"] + report["removed"])
    report["ok"] = not report["failed"]
    record["state"] = ROLLED_BACK if report["ok"] else ROLLBACK_FAILED
    record["undone_commit"] = record.get("commit") or ""
    write_record(live, record)
    return report


def _drop_bytecode(live: Path, paths: list) -> None:
    """Delete the compiled copies of restored modules; Python rebuilds them."""
    for rel in paths:
        path = live / rel
        if path.suffix != ".py":
            continue
        for stale in (path.parent / "__pycache__").glob(path.stem + ".*.pyc"):
            try:
                stale.unlink()
            except OSError:
                pass


def backup_day(name: str) -> "datetime | None":
    """When a deploy backup was made, from the stamp in its name."""
    try:
        return datetime.strptime(name[len(BACKUP_PREFIX):], "%Y%m%d-%H%M%S")
    except ValueError:
        return None


def trim_plan(backend, *, keep: int = KEEP_BACKUPS, days: int = KEEP_DAYS,
              now=None) -> dict:
    """Which old deploy backup folders a trim would delete. Deletes nothing.

    A folder is listed only when ALL of this is true: its name is exactly the
    deploy tool's prefix plus its date stamp; it is a real folder, not a link to
    somewhere else; it holds that tool's journal; the current record does not
    point at it; it is not one of the newest `keep`; and it is older than `days`
    days. Returns {"remove": [names, oldest first], "kept": count, "bytes": n}.
    """
    live = Path(backend)
    ours = []
    for name in backup_folders(live):
        folder = live / name
        if backup_day(name) is None or os.path.islink(folder):
            continue
        if os.path.realpath(folder) != os.path.join(os.path.realpath(live), name):
            continue                                # a junction points elsewhere
        try:
            doc = json.loads((folder / JOURNAL_NAME).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and isinstance(doc.get("entries"), list):
            ours.append(name)
    in_use = set(read_record(live).get("backups") or [])
    cutoff = (now or datetime.now()) - timedelta(days=days)
    remove = [n for n in ours[:max(0, len(ours) - max(1, keep))]
              if n not in in_use and backup_day(n) < cutoff]
    size = 0
    for name in remove:
        for root, _dirs, files in os.walk(live / name):
            for leaf in files:
                try:
                    size += os.lstat(os.path.join(root, leaf)).st_size
                except OSError:
                    pass
    return {"remove": remove, "kept": len(ours) - len(remove), "bytes": size}


def trim_backups(backend, names, *, now=None) -> dict:
    """Delete the folders in `names` that a fresh plan still lists. For good."""
    live = Path(backend)
    plan = trim_plan(live, now=now)
    out = {"deleted": [], "failed": [], "kept": plan["kept"]}
    for name in plan["remove"]:
        if name not in set(names):
            continue
        try:
            shutil.rmtree(live / name)
            out["deleted"].append(name)
        except OSError:
            out["failed"].append(name)
    return out


# --------------------------------------------------------------------------
#   What the owner chose, and what failed last time
# --------------------------------------------------------------------------
#
# Both live in the backend folder, so the updater (run from the program folder)
# and the running backend (jarvis_update.py) read the same two files.

SETTINGS_REL = Path("_jarvis-logs") / "update-settings.json"
PROBLEM_REL = Path("_jarvis-logs") / "update-problem.json"


def _read_dict(path: Path) -> dict:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def read_settings(backend) -> dict:
    return _read_dict(Path(backend) / SETTINGS_REL)


def undo_on_failed_check(backend) -> bool:
    """False unless the owner chose "undo the update". The default keeps it."""
    return read_settings(backend).get("on_failed_check") == "undo"


def trim_approved(backend) -> bool:
    """True only after the owner said yes on the card that asks for it."""
    return read_settings(backend).get("trim_backups") is True


def plain_check(check: str) -> str:
    """A failed check's id in plain words."""
    known = {"py_compile": "the new program files can be read by Python",
             "imports": "every new module loads",
             "live_hud": "Atlas starts and answers",
             "egress": "nothing can leave this PC without a card",
             "look_spec": "the face's look file matches this release",
             "config": "your settings file can be read"}
    if check in known:
        return known[check]
    name = check[len("test_"):] if check.startswith("test_") else check
    name = name[:-3] if name.endswith(".py") else name
    return f"the {name.replace('_', ' ')} tests"


def write_problem(backend, checks: list, *, version: str, commit: str,
                  undone: bool, lines=()) -> None:
    """Remember a failed check, with words a person can read or send on."""
    what = ", ".join(plain_check(c) for c in checks[:6]) or "a check"
    plain = (f"The update to {version or 'the new version'} failed this: {what}. "
             + ("It was undone, so you are on the version before." if undone else
                "It was kept, but that part is not proven to work."))
    home = str(Path.home())
    detail = "\n".join(str(line) for line in list(lines)[-30:])
    detail = detail.replace(str(Path(backend)), "<backend>").replace(home, "<home>")
    report = (f"Atlas update problem\nVersion: {version or 'unknown'} "
              f"(commit {commit[:12] or 'unknown'})\nUndone: {'yes' if undone else 'no'}\n"
              f"Failed: {', '.join(checks) or 'unknown'}\n{plain}\n\n{detail}".rstrip())
    old = _read_dict(Path(backend) / PROBLEM_REL)
    path = Path(backend) / PROBLEM_REL
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(
            {"checks": list(checks), "version": version, "commit": commit,
             "undone": undone, "plain": plain, "report": report,
             "asked_version": old.get("asked_version") or ""}, indent=1),
            encoding="utf-8")
    except OSError:
        pass


def clear_problem(backend) -> None:
    try:
        (Path(backend) / PROBLEM_REL).unlink()
    except OSError:
        pass
