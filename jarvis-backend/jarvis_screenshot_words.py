"""jarvis_screenshot_words.py - search the words written in your screenshots (2026-12-26).

NEW MODULE, shipped whole. The second source of the reading log
(jarvis_reading_log), and step 3 of docs/READING-ONLY-NEW-DESIGN.md.

WHAT IT IS, IN PLAIN WORDS
Atlas reads the words in the pictures of your Screenshots folder, keeps them on
this PC, and "search my screenshots for the parking code" finds the picture.

WHAT HAPPENS
    1. Off until the owner turns it on ([screenshot_search] enabled - a Limits
       row, so turning it on asks one card).
    2. The folder is one called "Screenshots" (folder_name) that is on the
       Folders Jarvis may look in, or sits directly inside one.
    3. A look reads only new or changed pictures, with the PC's own picture-text
       reader (jarvis_ocr) - no model, no graphics card, nothing leaves the PC.
       Passwords, keys and card numbers are hidden (jarvis_secrets) before the
       words are kept, sealed, in the reading log. It happens when asked
       ("read my screenshots") and as the Reading new things settings say.
    4. A search lists the best pictures with the matching line.
    5. "Forget my screenshot words" deletes what was read.

WHAT IT NEVER DOES
    * Never moves, changes or copies a picture.
    * Never keeps or shows words it could not check for secrets.
    * Never turns what it read into a fact about the owner, and never acts on it.
      The words in a picture are somebody else's words: an answer that quotes
      them is marked as having read outside text.
"""
from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import jarvis_reading_log as RL

SOURCE = "screenshots"
#: Which reader made the words. A change here lets old pictures be read again.
READER = "picture-text-1"
MAX_PICTURES = 20_000
MAX_FILE_BYTES = 30 * 1024 * 1024
MAX_RESULTS = 6
MAX_LINE = 120

OFF = ("Screenshot search is off. Turn it on under Settings, Limits, or say "
       "\"turn on screenshot search\".")
NOT_READ = "I have not read your screenshots yet. Say \"read my screenshots\" first."
CAN_BE_WRONG = "Words are read from the pictures, so a letter or number can be misread."

_STATE = {"state": "idle", "done": 0, "skipped": 0, "total": 0, "note": "", "stop": False}
_LOCK = threading.RLock()


# --------------------------------------------------------------------------
#   Settings and the folder
# --------------------------------------------------------------------------

def _section(framework: Optional[dict] = None) -> dict:
    if framework is None:
        try:
            import jarvis_framework
            framework = jarvis_framework.load_framework() or {}
        except Exception:                                     # noqa: BLE001
            framework = {}
    sec = framework.get("screenshot_search")
    return sec if isinstance(sec, dict) else {}


def enabled(framework: Optional[dict] = None) -> bool:
    raw = _section(framework).get("enabled")
    return raw is True or str(raw).strip().lower() in ("on", "true", "yes", "1")


def folder_name(framework: Optional[dict] = None) -> str:
    return str(_section(framework).get("folder_name") or "").strip() or "screenshots"


def folder(framework: Optional[dict] = None) -> Optional[Path]:
    """The screenshots folder, or None. Only one the owner's Folders list reaches."""
    try:
        import jarvis_file_cleaner as FC
        found = sorted(FC.find_folders(folder_name(framework)))
    except Exception:                                         # noqa: BLE001
        return None
    return Path(found[0]) if found else None


def no_folder_words(framework: Optional[dict] = None) -> str:
    return (f"I cannot find a folder called \"{folder_name(framework)}\". Add it, or the folder that holds "
            "it, to Folders Jarvis may look in, on the PC.")


# --------------------------------------------------------------------------
#   Reading what is new or changed
# --------------------------------------------------------------------------

def _reader_problem() -> str:
    """"" when this PC can read words in pictures, else why not."""
    try:
        import jarvis_ocr
        st = jarvis_ocr.status()
        return "" if st.get("available") else str(st.get("why") or "it cannot read words in pictures")
    except Exception:                                         # noqa: BLE001
        return "the picture-text reader is not on this PC"


def _read_words(data: bytes) -> Optional[str]:
    """The words with secrets hidden, or None when they cannot be read or checked.
    The file cleaner's own reader, so both treat a picture the same way."""
    import jarvis_file_cleaner as FC
    return FC._read_words(data)


def _present(root: Path, limit: int, skip: dict) -> tuple:
    """({rel: (size, mtime_ns)}, complete). Not complete (a folder could not be
    opened, or the cap was reached) means nothing may be treated as deleted."""
    import jarvis_photo_search as PS
    errors: list = []
    names = PS.list_photos(root, limit, errors)
    complete = not errors and len(names) < limit
    present = {}
    for rel in names:
        if RL.left_out(SOURCE, rel, doc=skip):
            continue
        try:
            st = (root / rel).stat()
        except OSError:
            complete = False
            continue
        if st.st_size <= MAX_FILE_BYTES:
            present[rel] = (st.st_size, st.st_mtime_ns)
    return present, complete


def build(root: Path, *, read_words: Optional[Callable] = None, log=None, limit: int = MAX_PICTURES,
          redo: bool = False, redo_limit: int = 0, stop: Optional[Callable] = None,
          settings: Optional[Path] = None, problem: Optional[str] = None) -> dict:
    """Read every picture that is new or changed. Resumable. Returns counts."""
    def stopped(note: str) -> dict:
        with _LOCK:
            _STATE.update(state="stopped", note=note, stop=False)
        return {"read": 0, "skipped": 0, "removed": 0, "total": 0, "note": note}

    why = _reader_problem() if problem is None else problem
    if why:
        return stopped(f"Your screenshots could not be read: {why.rstrip('.')}.")
    try:
        lg = log or RL.get_log()
        if any(e.extra.get("folder") not in (None, str(root)) for e in lg.entries(SOURCE)):
            lg.forget(SOURCE)                     # a different folder: its own pictures only
        present, complete = _present(root, limit, RL.load(settings))
        found = lg.plan(SOURCE, present, fingerprint=lambda rel: lg.content_print((root / rel).read_bytes()),
                        reader=READER, redo=redo, complete=complete)
    except (RL.LogError, OSError) as exc:
        return stopped(str(exc) if isinstance(exc, RL.LogError) else "The screenshots could not be looked at.")
    todo = found.todo
    if redo_limit:
        older = [t for t in todo if t[1] == "older"][:redo_limit]
        todo = [t for t in todo if t[1] != "older"] + older
    with _LOCK:
        _STATE.update(state="indexing", done=0, skipped=0, total=len(todo), note="")
    for rel, _why, fp in todo:
        with _LOCK:
            if _STATE["stop"]:
                break
        if stop is not None and stop():
            break
        size, mtime_ns = present[rel]
        try:
            words = (read_words or _read_words)((root / rel).read_bytes())
        except Exception:                                     # noqa: BLE001 - leave that one
            words = None
        if words is None:
            lg.note_failed(SOURCE, rel, fp=fp, size=size, mtime_ns=mtime_ns, why="unreadable")
            with _LOCK:
                _STATE["skipped"] += 1
            continue
        lg.note_read(SOURCE, rel, fp=fp, size=size, mtime_ns=mtime_ns, made=words, reader=READER,
                     extra={"taken": mtime_ns / 1e9, "folder": str(root)})
        with _LOCK:
            _STATE["done"] += 1
    with _LOCK:
        was_stopped = _STATE["stop"]
        _STATE.update(state="stopped" if was_stopped else "done", stop=False)
        return {"read": _STATE["done"], "skipped": _STATE["skipped"], "removed": len(found.gone),
                "total": lg.count(SOURCE), "note": _STATE["note"]}


# --------------------------------------------------------------------------
#   Searching
# --------------------------------------------------------------------------

_STOP = frozenset("a an the of in on with and or my me to for by some any that this is are was were it "
                  "screenshot screenshots says say saying mentions mention about showing".split())
_URL = re.compile(r"\b(?:https?://|www\.)[^\s<>\"']+", re.I)


def _tokens(text: str) -> list:
    return re.findall(r"[a-z0-9]+", str(text or "").casefold())


def _no_links(line: str) -> str:
    """A web address becomes the site's name only: nothing to press."""
    return _URL.sub(lambda m: m.group(0).split("//", 1)[-1].split("/", 1)[0].split("?", 1)[0], line)


def best_line(text: str, want: set) -> str:
    """The line of the picture that holds the most of the wanted words."""
    lines = [ln.strip() for ln in str(text or "").splitlines() if ln.strip()]
    if not lines:
        return ""
    line = max(lines, key=lambda ln: len(want & set(_tokens(ln))))
    if not want & set(_tokens(line)):
        return ""
    line = _no_links(" ".join(line.split()))
    return line if len(line) <= MAX_LINE else line[:MAX_LINE - 3].rstrip() + "..."


def search(query: str, entries: list, *, settings: Optional[Path] = None) -> list:
    """The best matches, best first: [{rel, line, taken, score}]."""
    want = {w for w in _tokens(query) if w not in _STOP}
    if not want:
        return []
    phrase = " ".join(_tokens(query))
    skip = RL.load(settings)
    hits = []
    for e in entries:
        if RL.left_out(SOURCE, e.item, doc=skip):
            continue
        words = _tokens(e.text) + _tokens(e.item)
        share = len(want & set(words)) / len(want)
        if share < 0.5:
            continue
        exact = 1 if phrase and f" {phrase} " in f" {' '.join(words)} " else 0
        hits.append({"rel": e.item, "line": best_line(e.text, want), "taken": e.extra.get("taken") or 0,
                     "score": share + exact})
    hits.sort(key=lambda h: (-h["score"], -float(h["taken"] or 0)))
    return hits[:MAX_RESULTS]


def format_hits(query: str, hits: list, total: int) -> str:
    if not total:
        return NOT_READ
    if not hits:
        return (f"I looked through the words of {total} screenshots and found none that match "
                f"\"{query}\". Try other words. {CAN_BE_WRONG}")
    lines = [f"I found {len(hits)} screenshot(s) that may match \"{query}\":"]
    for i, h in enumerate(hits, 1):
        when = time.strftime("%d %b %Y", time.localtime(h["taken"])) if h["taken"] else "date unknown"
        line = f": {h['line']}" if h["line"] else " (matched on its file name)"
        lines.append(f"{i}. {h['rel']} ({when}){line}")
    lines += ["", CAN_BE_WRONG]
    return "\n".join(lines)


# --------------------------------------------------------------------------
#   The chat door
# --------------------------------------------------------------------------

def status(log=None) -> str:
    with _LOCK:
        st, done, skipped, total, note = (_STATE[k] for k in ("state", "done", "skipped", "total", "note"))
    try:
        have = (log or RL.get_log()).count(SOURCE)
    except RL.LogError as exc:
        return str(exc)
    if st == "indexing":
        return f"Reading your screenshots: {done} of {total} read so far ({skipped} could not be read)."
    if note:
        return note
    if st in ("done", "stopped"):
        word = "finished" if st == "done" else "stopped"
        return (f"Reading {word}. {have} screenshots can be searched ({skipped} could not be read, so they "
                "were left out).")
    return f"{have} screenshots can be searched." if have else NOT_READ


def forget(log=None) -> str:
    with _LOCK:
        if _STATE["state"] == "indexing":
            return "Your screenshots are being read. Say \"stop reading my screenshots\" first."
    try:
        n = (log or RL.get_log()).forget(SOURCE)
    except (OSError, RL.LogError) as exc:
        return f"The screenshot words could not be deleted ({type(exc).__name__})."
    if not n:
        return "There are no screenshot words to forget."
    return "Done: the words read from your screenshots are deleted. The pictures were not touched."


def chat(do: str, query: str = "", *, framework: Optional[dict] = None, spawn: bool = True,
         **deps) -> tuple:
    """(what to say, whether it quotes words from a picture). do: read, stop,
    status, find, forget."""
    log = deps.get("log")
    if do == "forget":
        return forget(log), False
    if not enabled(framework):
        return OFF, False
    root = folder(framework)
    if root is None:
        return no_folder_words(framework), False
    if do == "find":
        try:
            entries = [e for e in (log or RL.get_log()).entries(SOURCE)
                       if e.extra.get("folder") == str(root)]
        except RL.LogError as exc:
            return str(exc), False
        hits = search(query, entries)
        return format_hits(query, hits, len(entries)), any(h["line"] for h in hits)
    if do == "stop":
        with _LOCK:
            if _STATE["state"] != "indexing":
                return "Your screenshots are not being read right now.", False
            _STATE["stop"] = True
        return "Stopping after the picture it is on. What is read so far is kept.", False
    if do == "read":
        with _LOCK:
            if _STATE["state"] == "indexing":
                return status(log), False
            _STATE.update(state="indexing", stop=False, done=0, skipped=0, total=0, note="")
        kw = {"read_words": deps.get("read_words"), "log": log, "problem": deps.get("problem")}
        if spawn:
            threading.Thread(target=build, args=(root,), kwargs=kw, daemon=True).start()
        else:
            build(root, **kw)
        return (f"I am reading the words in the new and changed pictures in {root}, on this PC. Nothing "
                "leaves it and no picture is moved or changed. Ask \"how is the screenshot reading "
                "going?\" at any time."), False
    return status(log), False


# --------------------------------------------------------------------------
#   A source for the reading log (nightly, or soon after something arrives)
# --------------------------------------------------------------------------

def _run_for_log(redo: bool, stop: Callable, redo_limit: int = 0) -> dict:
    root = folder()
    if root is None:
        return {"read": 0}
    with _LOCK:
        if _STATE["state"] == "indexing":
            return {"read": 0, "note": "already reading"}
        _STATE.update(state="indexing", stop=False, done=0, skipped=0, total=0, note="")
    got = build(root, redo=redo, redo_limit=redo_limit, stop=stop)
    return {"read": got["read"], "removed": got.get("removed", 0), "failed": got["skipped"],
            "note": got["note"]}


RL.register_source(SOURCE, "Screenshots", "screenshots", _run_for_log,
                   lambda: enabled() and folder() is not None)


def _reset_for_tests() -> None:
    with _LOCK:
        _STATE.update(state="idle", done=0, skipped=0, total=0, note="", stop=False)
