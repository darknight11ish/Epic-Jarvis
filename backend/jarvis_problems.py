"""jarvis_problems.py - read Atlas's own logs and say what went wrong.

The owner's ask of 2026-12-23 ("See and fix"): Atlas looks at its own logs, says
what broke in plain words, shows the code an error names, and the chat can then
turn that into a pull request through the GitHub tools, each on its own card.

WHAT IT READS, AND WHAT IT DOES NOT

  * In the desktop app's log folder: `crash-notes.json` (crashes and hangs the
    app noted) and the newest part of `backend.log` (and `backend.log.1`, the
    older half the app keeps). Nothing else in that folder.
  * For "explain problem N": a few lines of the backend's OWN files, the ones
    the error names, found by file name in the folder this module runs from.
    Never a path out of the log, so a log line cannot make it open another file.

It writes nothing, sends nothing, asks no model and raises no card. Every line it
hands back goes through `jarvis_scrub.scrub_text`; with no scrubber it reads
nothing out. What it returns can carry words from outside (an error message can
quote them), so each answer latches the conversation as tainted, which only ever
refuses a cloud lane.

LIMITS, said in the answers too: it sees only errors that were PRINTED. An error
the program caught and dropped quietly, and anything on the phone, is not here.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

#: The newest this many bytes of each backend log are read.
TAIL_BYTES = 512 * 1024
#: How many problems one answer lists.
MAX_LISTED = 5
#: How much of an error's own message is repeated.
MAX_MESSAGE = 200
#: Lines of code shown either side of the line an error names.
CONTEXT = 2
#: How many of an error's places are shown, deepest last.
MAX_PLACES = 2

_FRAME = re.compile(r'^\s*File "(?P<path>[^"]+)", line (?P<line>\d+)(?:, in (?P<func>.+))?\s*$')
_FINAL = re.compile(r"^(?P<kind>[A-Za-z_][\w.]*(?:Error|Exception|Warning|Exit|Interrupt|"
                    r"Timeout|StopIteration|KeyError))(?::\s*(?P<message>.*))?$")
_START = "Traceback (most recent call last):"
#: A line the desktop app stamps (`logfile.rs`): the time the next lines came after.
_STAMP = re.compile(r"^\[?(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\]?\s")


@dataclass
class Problem:
    """One kind of thing that went wrong, however often it happened."""

    kind: str                                  # "error" | "crash" | "hang" | ...
    title: str
    message: str = ""
    places: Tuple[Tuple[str, int, str], ...] = ()   # (file name, line, function)
    count: int = 1
    seen: str = ""                             # "" when the log gave no time
    order: float = 0.0                         # larger is newer


def log_dir() -> Optional[str]:
    """The desktop app's log folder, or None when it cannot be read here."""
    folder = os.environ.get("JARVIS_DESKTOP_LOG_DIR") or ""
    if not folder:
        local = os.environ.get("LOCALAPPDATA") or ""
        folder = os.path.join(local, "com.jarvis.desktop", "logs") if local else ""
    return folder if folder and os.path.isdir(folder) else None


def _scrubber():
    try:
        from jarvis_scrub import scrub_text
    except Exception:                                          # noqa: BLE001
        return None
    return scrub_text


def _latch() -> None:
    try:
        import jarvis_gate
        jarvis_gate.latch_taint(why="read_own_logs")
    except Exception:                                          # noqa: BLE001
        pass


def _tail(path: str) -> str:
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - TAIL_BYTES))
            return fh.read().decode("utf-8", "replace")
    except OSError:
        return ""


def _name_of(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1]


def parse_tracebacks(text: str) -> List[Problem]:
    """Every Python traceback in `text`, oldest first, one Problem each.

    A chained traceback ("During handling of the above exception ...") shows as
    two, which is what Python printed. A traceback cut off by the end of the
    read has no final line and is left out rather than guessed at.
    """
    found: List[Problem] = []
    places: Optional[List[Tuple[str, int, str]]] = None
    seen = ""
    for line in text.splitlines():
        stamp = _STAMP.match(line)
        if stamp:
            seen = stamp.group(1)
        if line.strip().endswith(_START):
            places = []
            continue
        if places is None:
            continue
        frame = _FRAME.match(line)
        if frame:
            places.append((_name_of(frame["path"]), int(frame["line"]),
                           (frame["func"] or "").strip()))
            continue
        if not line or line[:1] in (" ", "\t"):
            continue
        final = _FINAL.match(line.strip())
        if final and places:
            kind = final["kind"].rsplit(".", 1)[-1]
            name, number, func = places[-1]
            found.append(Problem(
                "error", f"{kind} in {name} line {number}",
                (final["message"] or "")[:MAX_MESSAGE],
                tuple(places), seen=seen, order=float(len(found))))
        places = None
    return found


def _group(problems: List[Problem]) -> List[Problem]:
    """Repeats of one error at one place become one row with a count."""
    rows: dict = {}
    for item in problems:
        key = (item.title, item.places[-1:] if item.places else ())
        old = rows.get(key)
        if old:
            item.count = old.count + 1
            item.seen = item.seen or old.seen
        rows[key] = item
    return sorted(rows.values(), key=lambda p: -p.order)


def _crash_notes(folder: str) -> List[Problem]:
    try:
        with open(os.path.join(folder, "crash-notes.json"), encoding="utf-8") as fh:
            notes = json.load(fh)
    except (OSError, ValueError):
        return []
    out = []
    what = {"panic": "The app crashed", "crash": "It crashed", "hang": "It stopped answering",
            "start": "It could not start", "bad_shutdown": "It did not close properly"}
    for note in notes if isinstance(notes, list) else []:
        if not isinstance(note, dict):
            continue
        try:
            when = float(note.get("when") or 0)
        except (TypeError, ValueError):
            when = 0.0
        who = "Desktop app" if note.get("source") == "desktop" else "Atlas on the PC"
        kind = str(note.get("kind") or "")
        detail = str(note.get("detail") or "").split("Longer copy:")[0]
        out.append(Problem(
            kind or "crash", f"{who}: {what.get(kind, 'had a problem')}",
            " ".join(detail.split())[:MAX_MESSAGE],
            seen=time.strftime("%d %b %H:%M", time.localtime(when)) if when else "",
            order=when))
    return sorted(out, key=lambda p: -p.order)


def gather(folder: Optional[str] = None) -> Optional[List[Problem]]:
    """Newest first: code errors from the backend log, then crash notes.

    None when the log folder cannot be read here (not the same as "nothing").
    """
    folder = folder or log_dir()
    if not folder:
        return None
    text = (_tail(os.path.join(folder, "backend.log.1")) + "\n"
            + _tail(os.path.join(folder, "backend.log")))
    return _group(parse_tracebacks(text)) + _crash_notes(folder)


def _clean(text: str) -> str:
    scrub = _scrubber()
    return scrub(text) if scrub else ""


def report(folder: Optional[str] = None) -> str:
    """The answer to "look at your logs"."""
    if _scrubber() is None:
        return "I will not read the logs out: the part that hides secrets is missing."
    problems = gather(folder)
    if problems is None:
        return ("I can't read the desktop app's logs from here. They are on your PC in "
                "Settings, under \"Hang and crash notes\".")
    if not problems:
        return ("I found no printed errors or crash notes. An error that was caught "
                "quietly, or anything on your phone, would not show here.")
    _latch()
    lines = ["Here is what I found in my logs, code errors first:"]
    for number, item in enumerate(problems[:MAX_LISTED], 1):
        extra = []
        if item.count > 1:
            extra.append(f"{item.count} times")
        if item.seen:
            extra.append(f"after {item.seen}" if item.places else item.seen)
        tail = f" ({', '.join(extra)})" if extra else ""
        said = f" - {item.message}" if item.message else ""
        lines.append(_clean(f"{number}. {item.title}{tail}{said}"))
    if len(problems) > MAX_LISTED:
        lines.append(f"...and {len(problems) - MAX_LISTED} more.")
    lines.append("Say \"explain problem 1\" to see the code it points at.")
    return "\n".join(lines)


def _code_around(name: str, number: int, root: Path) -> List[str]:
    """A few numbered lines of one of the backend's own files, or []."""
    if not name.endswith(".py") or name != _name_of(name):
        return []
    path = root / name
    try:
        if path.is_symlink() or not path.is_file():
            return []
        body = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    if not 1 <= number <= len(body):
        return []
    low, high = max(1, number - CONTEXT), min(len(body), number + CONTEXT)
    return [_clean(f"{'>' if n == number else ' '} {n}: {body[n - 1][:200]}")
            for n in range(low, high + 1)]


def explain(number: int = 1, folder: Optional[str] = None,
            root: Optional[Path] = None) -> str:
    """The answer to "explain problem N": the error, and the code it names."""
    if _scrubber() is None:
        return "I will not read the logs out: the part that hides secrets is missing."
    problems = gather(folder)
    if not problems:
        return "I have no problem to explain. Say \"look at your logs\" first."
    if not 1 <= number <= len(problems):
        return f"There is no problem {number}. I have {len(problems)}."
    item = problems[number - 1]
    _latch()
    lines = [_clean(f"Problem {number}: {item.title}. {item.message}".rstrip())]
    root = Path(root) if root else Path(__file__).resolve().parent
    shown = 0
    for name, at, func in reversed(item.places):
        code = _code_around(name, at, root)
        if not code:
            continue
        lines.append(f"\n{name}, line {at}" + (f", in {func}" if func else "") + ":")
        lines.append("```\n" + "\n".join(code) + "\n```")
        shown += 1
        if shown == MAX_PLACES:
            break
    if shown:
        lines.append("The code shown is the copy installed now, which may be newer than "
                     "the one that failed.")
        lines.append(f"Say \"open a pull request to fix problem {number}\" and, with the "
                     "GitHub tools switched on, I will draft a change. Each step that "
                     "changes or sends anything asks you first.")
        lines.append(f"If I cannot fix it, say \"open a GitHub issue for problem {number}\". "
                     "You see every line on the card before it is posted, and a public "
                     "repository means anyone can read it.")
    else:
        lines.append("The log does not name a file of mine, so I have no code to show.")
    return "\n".join(lines)
