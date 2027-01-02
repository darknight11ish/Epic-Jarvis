"""jarvis_safe_file.py - one careful way to read and save a small settings file.

WHY (2027-01-01). Each settings module had its own copy of "read the file, or
start empty" and "write a temporary file, then move it into place". Two things
went wrong in all of them:

  * a file damaged by a power cut or a bad edit was READ AS EMPTY, and the next
    ordinary save then wrote that emptiness over what was left of it - the
    owner's standing rules, routines, modes and so on were gone, unsaid;
  * the new file was moved into place before its bytes had reached the disk, so
    a power cut in those seconds could leave a file full of zeros.

THE RULES HERE
  * no file is empty, which is normal; so is a file with nothing in it (no
    bytes, only spaces, or only zeros), because there is nothing to lose;
  * a file that is there but cannot be read as settings is DAMAGED: it stays
    where it is, a dated copy is kept beside it (`<name>.corrupt-<date>`, one
    per distinct damage), the save is REFUSED, and the owner is told once;
  * a file that could not be opened just now (another program holds it) is not
    "empty" either: the save that would follow that read is refused, even when
    a second read in between went well (`_RECENT_S`);
  * a save is flushed to the disk before it replaces the old file.

`DamagedFile` is an OSError, so every caller that already handles "could not be
saved" handles it, and its words can be shown to the owner as they are.

THE MAIN SETTINGS FILE (jarvis-framework.toml) is edited one line at a time by
several modules. `TOML_LOCK` is the ONE lock they all take around read, change
and write: each used to have its own, so two settings saved at the same moment
both answered "saved" and one was lost. `write_toml` checks that the new text
still reads, and says only what was meant, BEFORE the old file is replaced.
The lock covers this program's threads. Another program (the updater, Notepad)
is not held out by it.

Standard library only. No model, no network.
"""

from __future__ import annotations

import functools
import json
import os
import re
import stat
import tempfile
import threading
import time
from pathlib import Path
from typing import Iterable, Optional

try:
    import tomllib as _toml
except ImportError:                                   # pragma: no cover - Python < 3.11
    try:
        import tomli as _toml                         # type: ignore
    except ImportError:
        _toml = None                                  # type: ignore


class DamagedFile(OSError):
    """A settings file that is there but cannot be read, so nothing was saved
    over it. str() is plain words for the owner."""

    def __init__(self, words: str):
        super().__init__(words)
        self.words = words

    def __str__(self) -> str:
        return self.words


def why(exc: BaseException) -> str:
    """What to show the owner for a save that failed: a DamagedFile's own words,
    or only the kind of error (its message could quote a path)."""
    return str(exc) if isinstance(exc, DamagedFile) else f"Could not save ({type(exc).__name__})."


def said(exc: BaseException) -> str:
    """The same for a route whose other errors are only named."""
    return str(exc) if isinstance(exc, DamagedFile) else type(exc).__name__


# --------------------------------------------------------------------------
#   Reading
# --------------------------------------------------------------------------

_LOCK = threading.RLock()
_TOLD: dict = {}                    # path -> the damage already reported
_FAILED = threading.local()         # path -> when a read of it failed on THIS thread
#: How long a failed read counts against the next save from the same thread. A
#: module may read twice before it saves; what it took from the first read is
#: the defaults, so a good second read proves nothing.
_RECENT_S = 30.0
#: Windows refuses to open or replace a file another thread has open for a
#: moment; a few short tries get past that.
_TRIES, _PAUSE = 5, 0.04


def _failed() -> dict:
    got = getattr(_FAILED, "paths", None)
    if got is None:
        got = _FAILED.paths = {}
    return got


def _just_failed(path: Path) -> bool:
    at = _failed().get(str(path))
    return at is not None and time.monotonic() - at < _RECENT_S


def blank(raw: bytes) -> bool:
    """Nothing in it at all: no bytes, only spaces and line ends, or only zeros."""
    return not raw.strip(b"\0 \t\r\n\xef\xbb\xbf")


def _bytes(path: Path) -> Optional[bytes]:
    """The file's bytes, or None when there is no file, or nothing in it.
    OSError otherwise."""
    for n in range(_TRIES):
        try:
            raw = path.read_bytes()
            if not blank(raw):
                return raw
            if raw:
                _tell_hollow(path)
            return None
        except FileNotFoundError:
            return None
        except PermissionError:
            if n == _TRIES - 1:
                raise
            time.sleep(_PAUSE)
    return None                                       # pragma: no cover


def _tell_hollow(path: Path) -> None:
    """A file that has a size but nothing in it: start it fresh, but say so once."""
    with _LOCK:
        if _TOLD.get(str(path), (None,))[0] == b"":
            return
        words = (f"Your settings file {path.name} (in the folder {path.parent}) had nothing "
                 f"left in it, which can happen after a power cut. Atlas is starting it fresh. "
                 f"An earlier backup may still have your settings (Settings, Backups).")
        _TOLD[str(path)] = (b"", words)
    _tell(words)


def _parse(raw: bytes, kind):
    """(value, True) or (None, False)."""
    try:
        doc = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        return None, False
    return (doc, True) if isinstance(doc, kind) else (None, False)


def read_json(path, kind=dict):
    """The file's value, or None: no file, or one that could not be read. A
    damaged one is copied and reported once; whatever the caller does with the
    None, `write_json` will not save over it."""
    path = Path(path)
    try:
        raw = _bytes(path)
    except OSError:
        unread(path)
        return None
    if raw is None:
        return None
    doc, ok = _parse(raw, kind)
    if not ok:
        _damaged(path, raw)
        return None
    return doc


def problem(path, kind=dict) -> str:
    """"" when the file is absent or reads well, else plain words."""
    path = Path(path)
    try:
        raw = _bytes(path)
    except OSError as exc:
        return (f"{path.name} could not be read just now ({type(exc).__name__}), so nothing "
                f"was changed. Try again in a moment.")
    if raw is None or _parse(raw, kind)[1]:
        return ""
    return _damaged(path, raw)


def unread(path) -> None:
    """A module's own check (a size cap, say) gave up on the file there: the
    next save from this thread is refused rather than written over it."""
    _failed()[str(Path(path))] = time.monotonic()


def doubt(path, kind=dict) -> str:
    """`problem`, and also when a read of the file just failed on this thread:
    ask it before answering "it is already like that" from what was read."""
    path = Path(path)
    if _just_failed(path):
        _failed().pop(str(path), None)
        return f"{path.name} could not be read just now, so nothing was changed. Try again in a moment."
    return problem(path, kind)


# --------------------------------------------------------------------------
#   A damaged file
# --------------------------------------------------------------------------

def keep_copy(path: Path, raw: bytes) -> str:
    """Keep `raw` beside the file as `<name>.corrupt-<date>` and return that
    name ("" when it could not be written). One copy per distinct damage;
    nothing is moved or deleted."""
    try:
        for old in sorted(path.parent.glob(path.name + ".corrupt-*")):
            try:
                if old.read_bytes() == raw:
                    return old.name
            except OSError:
                continue
        name = f"{path.name}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}"
        n = 1
        while path.with_name(name).exists():
            n += 1
            name = f"{path.name}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}-{n}"
        path.with_name(name).write_bytes(raw)
        return name
    except OSError:
        return ""


def _damaged(path: Path, raw: bytes) -> str:
    with _LOCK:
        told = _TOLD.get(str(path))
        if told is not None and told[0] == raw:
            return told[1]
        copy = keep_copy(path, raw)
        words = (f"Your settings file {path.name} (in the folder {path.parent}) is damaged "
                 f"and cannot be read, so Atlas "
                 f"will not save over it. "
                 + (f"A copy is kept beside it as {copy}. " if copy else "")
                 + "Restore an earlier backup (Settings, Backups), or delete that file to "
                   "start it fresh.")
        _TOLD[str(path)] = (raw, words)
    _tell(words)
    return words


def forget(path) -> bool:
    """Delete the file, the dated copies kept of it and any half-written one.
    True only when none of them is left. For an explicit "forget" only."""
    path = Path(path)

    def left() -> list:
        return [p for p in (path, *path.parent.glob(path.name + ".corrupt-*"),
                            *path.parent.glob(path.name + ".*.tmp"))
                if p.is_symlink() or p.exists()]
    with _LOCK:
        _TOLD.pop(str(path), None)          # the damaged bytes, kept in memory
        for n in range(_TRIES):
            try:
                for p in left():
                    try:
                        p.unlink()
                    except FileNotFoundError:
                        pass
                return not left()
            except OSError:
                if n < _TRIES - 1:
                    time.sleep(_PAUSE)
        return False


def _tell(words: str) -> None:
    """One notice in both apps, kept in memory. Never raises."""
    try:
        import jarvis_schedule
        jarvis_schedule.tell_from_memory(words)
    except Exception:
        pass


# --------------------------------------------------------------------------
#   Saving
# --------------------------------------------------------------------------

def _guard(path: Path, kind) -> None:
    """Raise DamagedFile when saving now would lose something."""
    if str(path) in _failed():
        recent = _just_failed(path)
        _failed().pop(str(path), None)
        if recent and path.exists():
            raise DamagedFile(f"{path.name} could not be read just now, so nothing was "
                              f"changed. Try again in a moment.")
    try:
        raw = _bytes(path)
    except OSError as exc:
        raise DamagedFile(f"{path.name} could not be read just now ({type(exc).__name__}), "
                          f"so nothing was changed. Try again in a moment.") from exc
    if raw is not None and not _parse(raw, kind)[1]:
        raise DamagedFile(_damaged(path, raw))


def write_bytes(path, data: bytes) -> None:
    """Put `data` in `path` in one step, on the disk before the old file goes.
    Raises OSError, and the old file is then as it was."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        try:
            # The file's own permissions, not the temporary file's.
            os.chmod(tmp, stat.S_IMODE(os.stat(path).st_mode))
        except OSError:
            pass
        for n in range(_TRIES):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if n == _TRIES - 1:
                    raise
                time.sleep(_PAUSE)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_json(path, doc, *, kind=dict, **how) -> None:
    """Save `doc`, unless the file there now is damaged (DamagedFile). `how`
    goes to json.dumps. Any other failure is an ordinary OSError."""
    path = Path(path)
    data = json.dumps(doc, **how).encode("utf-8")
    with _LOCK:
        _guard(path, kind)
        write_bytes(path, data)


# --------------------------------------------------------------------------
#   The main settings file, jarvis-framework.toml
# --------------------------------------------------------------------------

#: The ONE lock around every read-change-write of the main settings file.
TOML_LOCK = threading.RLock()


def toml_edit(fn):
    """A function that reads, changes and writes the main settings file holds
    TOML_LOCK for all of it."""
    @functools.wraps(fn)
    def run(*a, **k):
        with TOML_LOCK:
            return fn(*a, **k)
    return run


#: A heading line, with or without the owner's own note after it:
#: `[tools]`, `[tools]  # what Atlas may use`. `[[name]]` is a heading too.
SECTION_LINE = re.compile(r"^\s*\[\[?(?P<name>[^\[\]]+)\]\]?\s*(?:#.*)?$")


def heading(line: str) -> str:
    """The table a heading line opens ("tools"), or "" for any other line."""
    m = SECTION_LINE.match(line.rstrip("\r\n"))
    return m.group("name").strip() if m else ""


class TomlRefused(ValueError):
    """The edit was not written. str() is plain words for the owner."""


TOML_BROKEN = ("Your settings file (jarvis-framework.toml) already has a mistake in it, so "
               "nothing was changed. Fix it first, or restore an earlier backup")
TOML_SPOILT = ("That change would have left your settings file (jarvis-framework.toml) "
               "unreadable or changed something else in it, so nothing was changed. Edit "
               "that line by hand")


def _without(doc: dict, changed) -> str:
    """`doc` as comparable text, leaving out the values that were meant to move."""
    doc = json.loads(json.dumps(doc, default=str))
    for section, key in changed:
        table, parents = doc, []
        for part in [p.strip().strip("\"'") for p in section.split(".")]:
            parents.append((table, part))
            table = table.get(part) if isinstance(table, dict) else None
        if isinstance(table, dict):
            table.pop(key, None)
        for holder, part in reversed(parents):
            if isinstance(holder, dict) and holder.get(part) == {}:
                holder.pop(part)
    return json.dumps(doc, sort_keys=True)


def check_toml(old: str, new: str, changed: Iterable[tuple]) -> None:
    """Raise TomlRefused unless `new` reads as settings and differs from `old`
    only in the (section, key) pairs in `changed`. Without a TOML reader in this
    Python nothing can be checked, and nothing here reads the file either."""
    if _toml is None:                                 # pragma: no cover
        return
    try:
        before = _toml.loads(old)
    except Exception:
        raise TomlRefused(TOML_BROKEN) from None
    try:
        after = _toml.loads(new)
    except Exception:
        raise TomlRefused(TOML_SPOILT) from None
    changed = list(changed)
    if _without(before, changed) != _without(after, changed):
        raise TomlRefused(TOML_SPOILT)


def write_toml(path, old: str, new: str, *, changed: Iterable[tuple], bom: bool = False) -> None:
    """check_toml, then replace the file. Call it holding TOML_LOCK, with `old`
    read under that same hold. TomlRefused or OSError: the file is as it was."""
    check_toml(old, new, changed)
    write_bytes(path, (b"\xef\xbb\xbf" if bom else b"") + new.encode("utf-8"))
