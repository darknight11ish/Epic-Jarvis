"""jarvis_file_cleaner.py - clear old screenshots, keeping what was useful.

    python3 test_file_cleaner.py

THE OWNER'S ASK (2026-12-26)

    "File cleaner but it pulls any useful info from things like screenshots
    before deleting ?"

and, offered choices for what to build: "Just focus on building everything for
now. And we'll work on what should be default or not later". So it is built,
and OFF until the owner turns it on.

WHAT HAPPENS, IN PLAIN WORDS
    1. "Clean up my Screenshots folder." The folder must be one on the list
       "Folders Jarvis may look in", or a folder directly inside one of those.
    2. Atlas reads the words in the oldest pictures there, on this PC, with
       Windows' own text reader (jarvis_ocr). Anything that looks like a
       password, key or card number is hidden first (jarvis_secrets); a
       picture that cannot be read or checked is left alone.
    3. It lists what it found in each: dates, amounts, order numbers, web
       addresses. Nothing has been touched.
    4. "Clean up all of them" or "clean up 1 and 3" raises ONE approval card
       naming every file.
    5. On a yes, the words are first written into a NEW note in that folder
       ("Atlas kept details ..."). Only if that worked do the pictures go to
       the Windows Recycle Bin, where they can be put back.

WHAT IT NEVER DOES
    * Never deletes for good. On a drive with no Recycle Bin (a USB stick, a
      network drive, a drive whose Recycle Bin is turned off, a file too big
      for it) it refuses.
    * Never offers a picture it could not read, or one with no words in it
      (that is usually a photo, not a screenshot).
    * Never looks in sub-folders, follows a shortcut, or touches a file that
      changed after it was listed.
    * Never puts the words from a picture into memory or the chat: the chat
      shows only dates, numbers and addresses; the words go into the note,
      which Atlas reads as outside text like any other file.
    * Never sends anything anywhere.

WHY NOT jarvis_storage_health. That module clears Atlas's OWN temporary files
and refuses everything of the owner's (the owner's ruling of 2026-11-03). This
is the separate, newer decision (decisions.d/2026-12-26-file-cleaner.md): the
owner's own pictures, only in a folder they name, only to the Recycle Bin.

Standard library only, apart from the modules beside it.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import sys
import threading
import time
from datetime import date
from pathlib import Path
from typing import Callable, Optional

try:
    import jarvis_documents as docs      # folders, the guards, the one refusal list
except Exception:                        # pragma: no cover - shipped beside it
    docs = None  # type: ignore

try:
    import jarvis_framework as fw
except Exception:                        # pragma: no cover
    fw = None  # type: ignore

#: The gate action the card is asked under. Tier "ask", and in
#: jarvis_asks_first's HARD_LIMITS and MUST_ASK: never loosened.
ACTION = "file_cleanup_recycle"

PICTURE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")
#: Pictures looked at in one round, and how many are read before giving up.
PER_ROUND = 20
MAX_READ_PER_ROUND = 60
MAX_PICTURE_BYTES = 25 * 1024 * 1024
#: The card holds about 4,000 characters; the file names get this much of it.
CARD_NAME_ROOM = 2600
ROUND_MINUTES = 30
DEFAULT_DAYS = 30
NOTE_STEM = "Atlas kept details"

OFF = ("The file cleaner is off. Turn it on under Settings, Limits, or say "
       "\"turn on the file cleaner\".")
NOT_HERE = "The file cleaner only works on the Windows PC."
NO_FOLDERS = ("There is no folder on the list yet. Add one on the PC: Settings, "
              "Folders Jarvis may look in.")
NOTHING_LISTED = ("There is no list to pick from. Say \"clean up my Screenshots "
                  "folder\" first (a list lasts 30 minutes).")
BUSY = "A clean-up card is already waiting for you. Answer that one first."
NOT_ASKED = ("Nothing was moved: this is set not to ask first, and it only runs "
             "after a card you approve.")

_LOCK = threading.RLock()
_ROUND: dict = {}           # the one current list
_PENDING: dict = {}         # {"since"} while a card waits
_LAST: dict = {}            # {"said", "at"} - how the last clean-up ended


# --------------------------------------------------------------------------
#   Settings
# --------------------------------------------------------------------------

def _section() -> dict:
    try:
        node = (fw.load_framework() or {}).get("file_cleaner") if fw is not None else {}
    except Exception:                                      # noqa: BLE001
        return {}
    return node if isinstance(node, dict) else {}


def enabled() -> bool:
    """`[file_cleaner] enabled` - the Limits row "file_cleaner". OFF unless it
    really says on, and off when the file cannot be read."""
    raw = _section().get("enabled")
    return raw is True or str(raw).strip().lower() in ("true", "1", "on", "yes")


def older_than_days() -> int:
    """`[file_cleaner] older_than_days` - only pictures at least this old."""
    try:
        return max(0, min(3650, int(float(str(_section().get("older_than_days",
                                                             DEFAULT_DAYS)).strip()))))
    except (TypeError, ValueError):
        return DEFAULT_DAYS


# --------------------------------------------------------------------------
#   Which folder
# --------------------------------------------------------------------------

def listed_folders() -> list:
    if docs is None:
        return []
    try:
        state = docs.load()
    except Exception:                                      # noqa: BLE001
        return []
    if state.get("why"):
        return []
    return [str(f["path"]) for f in state.get("folders") or []]


def _protection():
    try:
        import jarvis_protection
        return jarvis_protection
    except Exception:                                      # noqa: BLE001
        return None


def _usable(folder: str) -> bool:
    if not os.path.isdir(folder) or os.path.islink(folder) or docs.protected(folder):
        return False
    guard = _protection()
    return guard is None or not guard.path_refusal(folder, write=True)


def find_folders(words: str) -> list:
    """The listed folders, or folders directly inside one, that `words` names.
    No words means every folder called "Screenshots"."""
    want = re.sub(r"\s+folder$", "", " ".join(str(words or "").split()).casefold())
    want = re.sub(r"^(?:my|the)\s+", "", want) or "screenshots"
    found: list = []
    for root in listed_folders():
        places = [root]
        try:
            places += [e.path for e in os.scandir(root)
                       if e.is_dir(follow_symlinks=False) and not e.name.startswith(".")]
        except OSError:
            pass
        for place in places:
            if os.path.basename(os.path.normpath(place)).casefold() == want:
                if place not in found and _usable(place):
                    found.append(place)
    return found


# --------------------------------------------------------------------------
#   Reading one picture, and what is worth keeping
# --------------------------------------------------------------------------

_URL = re.compile(r"\bhttps?://[^\s<>\"']{4,120}", re.I)
_AMOUNT = re.compile(r"(?:[$£€]\s?\d[\d,]*(?:\.\d{2})?)|(?:\b\d[\d,]*\.\d{2}\s?(?:USD|EUR|GBP)\b)")
_ORDER = re.compile(r"\b(?:order|tracking|confirmation|booking|reference|ref|invoice|ticket)"
                    r"\s*(?:number|no\.?|#|id|code)?\s*[:#]?\s*((?=[A-Z0-9-]*\d)[A-Z0-9][A-Z0-9-]{4,39})\b",
                    re.I)
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
          r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_DATE = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}[/.]\d{1,2}[/.]\d{2,4}|"
                   r"\d{1,2}(?:st|nd|rd|th)?\s+" + _MONTH + r"(?:,?\s+\d{4})?|"
                   + _MONTH + r"\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?)\b", re.I)


def details_of(text: str) -> list:
    """[(kind, value)] - only dates, amounts, order-like numbers and web
    addresses, found by fixed patterns. Never a sentence from the picture."""
    out, seen = [], set()
    for kind, rx, group, most in (("order or reference", _ORDER, 1, 3), ("date", _DATE, 0, 3),
                                  ("amount", _AMOUNT, 0, 3), ("address", _URL, 0, 2)):
        n = 0
        for m in rx.finditer(text or ""):
            value = m.group(group).strip().rstrip(".,;)")
            if kind == "address":          # the site's name only: nothing to press
                value = value.split("//", 1)[-1].split("/", 1)[0].split("?", 1)[0]
            if value.casefold() in seen:
                continue
            seen.add(value.casefold())
            out.append((kind, value))
            n += 1
            if n >= most:
                break
    return out


def _hide_secrets(text: str) -> Optional[str]:
    """`text` with keys, tokens, passwords and card numbers hidden, or None when
    it cannot be checked. Two checks, as jarvis_helpers does: the log scrubber
    knows API keys by their shape, which jarvis_secrets alone lets through."""
    import jarvis_scrub
    import jarvis_secrets
    out = jarvis_scrub.scrub_text(text, identifiers=False)
    if "the scrubber failed" in out:
        return None
    for shape in jarvis_scrub._API_KEY_SHAPES:   # still caught without jarvis_router
        out = shape.sub("[hidden]", out)
    cleaned, _hidden = jarvis_secrets.redact_text(out)
    return cleaned


def _read_words(data: bytes) -> Optional[str]:
    """The words in the picture with secrets hidden, or None when it cannot be
    read or checked (then the picture is left alone)."""
    try:
        import jarvis_ocr
        got = jarvis_ocr.read_text(data)
        if not got.get("ok"):
            return None
        lines = [ln.get("text", "") for ln in got.get("lines") or []]
        text = "\n".join(lines) if lines else str(got.get("text") or "")
        cleaned = _hide_secrets(text)
        if cleaned is None:
            return None
        import jarvis_screenshot_lock
        jarvis_screenshot_lock.remember(cleaned)    # these words never leave this PC
        return cleaned.strip()
    except Exception:                                      # noqa: BLE001 - leave it
        return None


def _is_link(entry: os.DirEntry) -> bool:
    if entry.is_symlink():
        return True
    try:                                                   # a junction or cloud placeholder
        return bool(getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0) & 0x400)
    except OSError:
        return True


def _candidates(folder: str, days: int, now: float) -> list:
    out = []
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return []
    for e in entries:
        try:
            if (e.name.startswith(".") or _is_link(e) or not e.is_file(follow_symlinks=False)
                    or not e.name.lower().endswith(PICTURE_EXTS)):
                continue
            st = e.stat(follow_symlinks=False)
        except OSError:
            continue
        if now - st.st_mtime < days * 86400 or st.st_size > MAX_PICTURE_BYTES:
            continue
        out.append((st.st_mtime, e.name, e.path, st.st_size))
    out.sort()
    return out


def scan(words: str = "", *, reader: Optional[Callable[[bytes], Optional[str]]] = None,
         now: Optional[float] = None) -> str:
    """Make the numbered list for one folder. Reads only; touches nothing."""
    if not enabled():
        return OFF
    reader = reader or _read_words
    now = time.time() if now is None else now
    if not listed_folders():
        return NO_FOLDERS
    found = find_folders(words)
    if not found:
        names = ", ".join(sorted({os.path.basename(os.path.normpath(p)) for p in listed_folders()}))
        return ("I did not find that folder on the list. I can look in a listed folder or one "
                f"directly inside it. Listed: {names}.")
    if len(found) > 1:
        return "More than one folder has that name: " + "; ".join(found) + ". Which one?"
    folder = found[0]
    days = older_than_days()
    files = _candidates(folder, days, now)
    items, unreadable, wordless, looked, room = [], 0, 0, 0, 0
    for mtime, name, path, size in files:
        if len(items) >= PER_ROUND or looked >= MAX_READ_PER_ROUND:
            break
        if room + len(name) + 40 > CARD_NAME_ROOM:
            break
        if docs.allowed_path(path) is None:
            continue
        looked += 1
        try:
            data = Path(path).read_bytes()
        except OSError:
            unreadable += 1
            continue
        text = reader(data)
        if text is None:
            unreadable += 1
            continue
        if not text:
            wordless += 1
            continue
        room += len(name) + 40
        items.append({"path": path, "name": name, "size": len(data), "mtime": mtime,
                      "sha256": hashlib.sha256(data).hexdigest(), "text": text,
                      "details": details_of(text)})
    with _LOCK:
        _ROUND.clear()
        if items:
            _ROUND.update(folder=folder, items=items, at=now)
    left_alone = []
    if unreadable:
        left_alone.append(f"{unreadable} I could not read")
    if wordless:
        left_alone.append(f"{wordless} with no words (probably photos)")
    tail = f" I left alone: {', '.join(left_alone)}." if left_alone else ""
    if not items:
        return (f"Nothing to clear in {folder}: no picture with words in it is older than "
                f"{days} days.{tail} Nothing was touched.")
    lines = [f"Found {len(items)} old picture(s) with words in {folder}. Nothing has been "
             f"touched.{tail}"]
    for n, it in enumerate(items, 1):
        age = max(0, int((now - it["mtime"]) // 86400))
        kept = "; ".join(f"{k} {v}" for k, v in it["details"]) or "no dates or numbers found"
        lines.append(f"{n}. {it['name']} ({age} days old): {kept}")
    more = len(files) - looked
    if more > 0:
        lines.append(f"{more} more are waiting; ask again after this lot.")
    lines.append("Say \"clean up all of them\", or \"clean up 1 and 3\". Every word read from "
                 "each one is saved to a note first, and the pictures go to the Recycle Bin, "
                 "after you approve one card.")
    return "\n".join(lines)


# --------------------------------------------------------------------------
#   The Recycle Bin (Windows)
# --------------------------------------------------------------------------

def _reg_dword(hive, path: str, name: str) -> Optional[int]:
    import winreg
    try:
        with winreg.OpenKey(hive, path) as key:
            value, _ = winreg.QueryValueEx(key, name)
        return int(value)
    except (OSError, ValueError, TypeError):
        return None


def bin_refusal(path: str) -> str:
    """'' when deleting this file would really put it in the Recycle Bin, else
    why not. Cannot tell means no."""
    if sys.platform != "win32":
        return NOT_HERE
    import ctypes
    import winreg
    full = os.path.abspath(path)
    drive = os.path.splitdrive(full)[0]
    if len(drive) != 2 or len(full) >= 259:
        return "it is on a network folder or its path is too long for the Recycle Bin"
    root = drive + "\\"
    k32 = ctypes.windll.kernel32
    if k32.GetDriveTypeW(root) != 3:                       # DRIVE_FIXED
        return "that drive has no Recycle Bin (it is not one of the PC's own disks)"
    explorer = r"Software\Microsoft\Windows\CurrentVersion"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        if _reg_dword(hive, explorer + r"\Policies\Explorer", "NoRecycleFiles") == 1:
            return "Windows is set to delete files without using the Recycle Bin"
    buf = ctypes.create_unicode_buffer(64)
    if not k32.GetVolumeNameForVolumeMountPointW(root, buf, len(buf)):
        return "I could not check that drive's Recycle Bin"
    m = re.search(r"\{[0-9a-fA-F-]+\}", buf.value)
    if not m:
        return "I could not check that drive's Recycle Bin"
    volume = explorer + r"\Explorer\BitBucket\Volume" + "\\" + m.group(0)
    if _reg_dword(winreg.HKEY_CURRENT_USER, volume, "NukeOnDelete") == 1:
        return "the Recycle Bin is turned off for that drive"
    most = _reg_dword(winreg.HKEY_CURRENT_USER, volume, "MaxCapacity")     # in MB
    try:
        if most is not None and os.path.getsize(full) > most * 1024 * 1024:
            return "it is bigger than that drive's Recycle Bin"
    except OSError:
        return "it could not be measured"
    return ""


def recycle(path: str) -> str:
    """Send one file to the Recycle Bin. '' on success, else why not."""
    why = bin_refusal(path)
    if why:
        return why
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
                    ("pFrom", ctypes.c_void_p), ("pTo", ctypes.c_void_p),
                    ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]

    full = os.path.abspath(path)
    source = ctypes.create_unicode_buffer(full + "\0")     # a double-null-ended list
    op = SHFILEOPSTRUCTW()
    op.wFunc = 3                                           # FO_DELETE
    op.pFrom = ctypes.addressof(source)
    # ALLOWUNDO (the Recycle Bin) | NOCONFIRMATION | SILENT | NOERRORUI, and
    # WANTNUKEWARNING: Windows still asks on screen if it would destroy instead.
    op.fFlags = 0x0040 | 0x0010 | 0x0004 | 0x0400 | 0x4000
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if result != 0 or op.fAnyOperationsAborted or os.path.exists(full):
        return "Windows did not move it to the Recycle Bin"
    return ""


# --------------------------------------------------------------------------
#   The one card, then the work
# --------------------------------------------------------------------------

def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _tier(action: str) -> str:
    try:
        import jarvis_framework
        return str(jarvis_framework.load_framework().get("autonomy", {})
                   .get("tiers", {}).get(action, "ask"))
    except Exception:                                      # noqa: BLE001
        return "ask"


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="file-cleaner", daemon=True).start()


def card(folder: str, items: list) -> str:
    return "\n".join([
        f"Move {len(items)} old picture(s) to the Recycle Bin, from {folder}:",
        "",
        *[f"  {it['name']}" for it in items],
        "",
        f"First, the words read from each one are saved in a new note there "
        f"(\"{NOTE_STEM} ...\"), with passwords and card numbers hidden. If the "
        f"note cannot be written, nothing is moved.",
        "",
        "They can be put back from the Recycle Bin. If you say no: nothing changes.",
    ])


def pick(words: str, count: int) -> Optional[list]:
    """The numbers in "1, 3 and 5" or "all of them"; None when unclear."""
    said = " ".join(str(words or "").split()).casefold()
    if re.fullmatch(r"(?:all|everything|all of them|them all|all of these)", said):
        return list(range(1, count + 1))
    if not re.fullmatch(r"(?:(?:numbers?|no\.?|#)\s*)?\d+(?:\s*(?:,|and|&|,\s*and)\s*\d+)*", said):
        return None
    numbers = sorted({int(n) for n in re.findall(r"\d+", said)})
    if not numbers or numbers[0] < 1 or numbers[-1] > count:
        return None
    return numbers


def ask_to_recycle(words: str, *, gate: Optional[Callable] = None, tier_of: Optional[Callable] = None,
            spawn: Optional[Callable] = None, mover: Optional[Callable[[str], str]] = None) -> str:
    """Raise the ONE card for the chosen numbers. Nothing moves before a yes."""
    if not enabled():
        return OFF
    if mover is None and sys.platform != "win32":
        return NOT_HERE
    with _LOCK:
        if _PENDING:
            return BUSY
        if not _ROUND or time.time() - _ROUND.get("at", 0) > ROUND_MINUTES * 60:
            return NOTHING_LISTED
        items, folder = list(_ROUND["items"]), _ROUND["folder"]
    numbers = pick(words, len(items))
    if numbers is None:
        return f"Say which ones, for example \"clean up 1 and 3\" (1 to {len(items)}), or \"all of them\"."
    chosen = [items[n - 1] for n in numbers]
    if (tier_of or _tier)(ACTION) != "ask":
        return NOT_ASKED
    with _LOCK:
        _PENDING["since"] = time.time()

    def run() -> None:
        try:
            try:
                verdict = (gate or _gate)(ACTION, {"count": len(chosen)}, card(folder, chosen))
            except Exception:                              # noqa: BLE001
                _finish("The approval card could not be shown, so nothing was moved.")
                return
            if not (getattr(verdict, "tier", "ask") == "ask"
                    and getattr(verdict, "allowed", False)
                    and getattr(verdict, "outcome", None) == "approved"):
                _finish("You did not approve the clean-up, so nothing was moved.")
                return
            _finish(apply(folder, chosen, mover=mover or recycle))
        finally:
            with _LOCK:
                _PENDING.clear()

    (spawn or _spawn)(run)
    with _LOCK:
        waiting = bool(_PENDING)
    if waiting:
        return (f"I put a card on your screen naming {len(chosen)} picture(s). Nothing moves "
                "unless you approve it. Say \"how did the clean-up go\" afterwards.")
    return last()


def _finish(said: str) -> None:
    with _LOCK:
        _LAST.clear()
        _LAST.update(said=said, at=time.time())


def last() -> str:
    with _LOCK:
        if _PENDING:
            return "The clean-up card is still waiting for your answer."
        return _LAST.get("said") or "No clean-up has run since Atlas started."


def _still_same(folder: str, item: dict) -> bool:
    path = item["path"]
    try:
        st = os.stat(path, follow_symlinks=False)
        if (os.path.islink(path) or os.path.dirname(os.path.abspath(path)) != os.path.abspath(folder)
                or st.st_size != item["size"] or abs(st.st_mtime - item["mtime"]) > 1):
            return False
        return hashlib.sha256(Path(path).read_bytes()).hexdigest() == item["sha256"]
    except OSError:
        return False


def _write_note(folder: str, items: list) -> str:
    """The new note's path. Never overwrites; raises OSError when it cannot."""
    body = [f"# {NOTE_STEM}, {date.today().isoformat()}", "",
            "Words read from pictures before they were moved to the Recycle Bin. They were "
            "written by whoever made each picture, not by you.", ""]
    for it in items:
        body += [f"## {it['name']}", ""]
        body += [f"- {k}: {v}" for k, v in it["details"]]
        body += ["", "```", it["text"].replace("```", "'''"), "```", ""]
    stem = f"{NOTE_STEM} ({date.today().isoformat()})"
    for i in range(1, 1000):
        path = os.path.join(folder, f"{stem}.md" if i == 1 else f"{stem} ({i}).md")
        try:
            with open(path, "x", encoding="utf-8") as fh:
                fh.write("\n".join(body))
                fh.flush()
                os.fsync(fh.fileno())
            return path
        except FileExistsError:
            continue
    raise OSError("too many notes today")


def apply(folder: str, chosen: list, *, mover: Callable[[str], str] = recycle) -> str:
    """After a yes: note first, then each unchanged file to the Recycle Bin."""
    if not _usable(folder):
        return "That folder cannot be changed any more, so nothing was moved."
    same = [it for it in chosen if _still_same(folder, it)]
    changed = len(chosen) - len(same)
    if not same:
        return "Those files changed after they were listed, so nothing was moved."
    try:
        note = _write_note(folder, same)
    except OSError:
        return "I could not write the note with the details, so nothing was moved."
    moved, kept = 0, []
    for it in same:
        why = mover(it["path"]) if _still_same(folder, it) else "it changed"
        if why:
            kept.append(f"{it['name']} ({why})")
        else:
            moved += 1
    with _LOCK:
        _ROUND.clear()
    said = (f"Moved {moved} picture(s) to the Recycle Bin. Their words are in "
            f"\"{os.path.basename(note)}\" in that folder.")
    if changed:
        said += f" {changed} changed after the list, so they stayed."
    if kept:
        said += " Left in place: " + "; ".join(kept[:5]) + "."
    return said


def has_list() -> bool:
    """Whether "clean up 1 and 3" has a list to pick from."""
    with _LOCK:
        return bool(_ROUND) and time.time() - _ROUND.get("at", 0) <= ROUND_MINUTES * 60


def _reset_for_tests() -> None:
    with _LOCK:
        _ROUND.clear()
        _PENDING.clear()
        _LAST.clear()


def chat(do: str, words: str = "") -> str:
    """The one door jarvis_quick uses."""
    if do == "scan":
        return scan(words)
    if do == "pick":
        return ask_to_recycle(words)
    return last()
