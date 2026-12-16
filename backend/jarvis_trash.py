"""jarvis_trash.py - Atlas's trash bin: anything Atlas deletes waits here first,
for a keep time the owner chooses, and then goes for good on its own.

THE OWNER'S REQUEST (2026-12-13, his words), asked whether Atlas should have a
full trash bin - "anything Atlas deletes, notes or files, goes there first and is
kept for a set time, such as 30 days" - and his answer: "Do number 2 not have it
my customizable on the timeframe of auto deletion including if I specify for a
certain item or item type". So: ONE trash, ONE list, ONE restore and ONE timer,
and the keep time is the owner's at three levels - a default (30 days), one per
item type (notes, documents, pictures, other files) and one per single item, any
of which may be "keep forever".

WHERE THINGS WAIT (one list, two places, and why)
  * A NOTE Atlas deletes or merges away stays exactly where the notes editor has
    always put it: `<vault>/.trash`, Obsidian's own trash folder
    (jarvis_notes_edit.py, 2026-11-23). That is the smallest change - every card,
    sentence and test about deleting a note stays true, Obsidian's own "restore
    from .trash" still works, and nothing is copied twice. This module only
    RECORDS it: where it came from, when, its type, its own keep time.
  * Any OTHER file Atlas deletes is moved into Atlas's own folder,
    `<settings folder>/atlas-trash/files/<item id>/<name>`, by `put()` below. No
    shipped tool deletes such a file today (every other delete in the backend is
    a temporary file Atlas made itself); `put()` is the one door a future delete
    tool must use, and its tests prove it.
  * A file in `<vault>/.trash` that Atlas did NOT put there (Obsidian's own
    delete, or the owner's, in Explorer) is listed too - one list - but marked
    "not put here by Atlas", and Atlas NEVER deletes it on its own. It can still
    be restored or deleted for good from the list, through the same card.

THE KEEP TIME, AND WHAT A CHANGE NEEDS
  * Default 30 days (`DEFAULT_DAYS`). A type may follow the default or have its
    own; an item may follow its type or have its own. Each is a whole number of
    days from `MIN_DAYS` to `MAX_DAYS`, or "forever".
  * LONGER, or forever, or back to a longer default: at once, no card - it only
    keeps things longer.
  * SHORTER - anything that makes something be deleted sooner - raises ONE
    approval card, `trash_keep_shorter`, that names every item that would now go
    sooner, with the old and the new day. Nothing changes until a person says yes.
  * Nothing is ever deleted the moment a keep time changes: every item still gets
    its one heads-up the day before, and goes no sooner than a day after it.

THE TIMER (the existing scheduler, no thread of our own)
  `jarvis_schedule.KIND_MODULES` imports this module, which registers two kinds:
  `trash_sweep` - a quiet hourly look, not listed in Coming up, telling nobody -
  and `trash_notice`, a one-off that goes off a second after it is added and
  carries ONE count sentence ("3 things in Atlas's trash will be deleted for good
  tomorrow ..."). The scheduler's ordinary `schedule` event is the doorbell
  (ids and the kind only, ARCHITECTURE section 6); both apps already toast a
  fired job by reading its words by id, so no new event kind exists. The words
  are a COUNT and never a name.
  Each hour `sweep()`:
    1. drops records whose file is gone (emptied in Explorer, or by the notes
       editor's own "empty the vault trash");
    2. for every item due within a day that has had no heads-up, marks it and
       sends ONE notice for the lot;
    3. deletes for good every item whose time is up AND whose heads-up went out
       at least a day ago, writing one audit line each (id, type, size, age -
       never a name). An item whose time passed while the PC was off gets its
       heads-up first and goes a day later, never with no warning.
  Automatic deletion is the owner's own setting, not an approval: no card is
  raised for it, so "the app never auto-approves anything" (rule 4) still holds.

DELETING FOR GOOD BY HAND
  Emptying the trash, or deleting one or several items for good, ALWAYS raises
  ONE card, `trash_delete_for_good` ("no"/"local": a person's yes, Windows Hello
  or the phone's own fingerprint), listing every item that goes - its name, type,
  age and size - and the count and the total size. The shape is the notes
  editor's empty-trash card (PR #2072). If the trash no longer holds exactly
  what the card listed when the yes arrives, NOTHING is deleted. A card too long
  to show whole (more than `MAX_CARD_ITEMS`) is refused, never cut.

RESTORING
  No card, like the notes editor's own additive writes: a restore puts the file
  back at its original place and NEVER overwrites - if that name is taken it is
  restored as "<name> (restored)", then "(restored 2)" and so on. A link or
  junction anywhere on the way is refused, a Protected place is refused (the
  "Protected from Jarvis" list), and a missing folder is recreated inside the
  vault but never outside it (then a plain sentence says the folder is gone).

ROUTES (installed by the ready plug-in `trash`, `install()` below; no patch)
    GET  /api/trash   the list, the keep times, and any card waiting
    POST /api/trash   {"do": "restore", "id"} | {"do": "delete", "ids": [...]}
                      | {"do": "empty"} | {"do": "keep", "id", "keep"}
                      | {"do": "settings", "default"?, "types"?: {...}}
docs/JARVIS-API.md, the "Atlas's trash bin" section.
"""
from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import threading
import time
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlsplit

try:
    import jarvis_framework as fw
except Exception:                                           # noqa: BLE001
    fw = None  # type: ignore

ROUTE = "/api/trash"
DELETE_ACTION = "trash_delete_for_good"
SHORTER_ACTION = "trash_keep_shorter"

STORE_DIR = "atlas-trash"
INDEX_NAME = "index.json"
SETTINGS_NAME = "settings.json"
FILES_DIR = "files"
VAULT_TRASH = ".trash"          # the notes editor's TRASH_DIR, Obsidian's own

DEFAULT_DAYS = 30
MIN_DAYS = 1
MAX_DAYS = 3650
FOREVER = "forever"
DEFAULT = "default"
DAY_S = 86400.0
#: The heads-up comes this long before an item goes, and an item never goes
#: sooner than this after its heads-up.
HEADS_UP_S = DAY_S
#: The most items one card may name. A longer card is refused, never cut.
MAX_CARD_ITEMS = 50
#: The most rows one list answer carries (`truncated` says when there are more).
MAX_LIST = 500

TYPES = ("notes", "documents", "pictures", "other")
TYPE_WORDS = {"notes": "Notes", "documents": "Documents", "pictures": "Pictures",
              "other": "Other files"}
#: ONE table from a file's extension to its type. Anything not here is "other".
EXTENSION_TYPES = {
    ".md": "notes", ".txt": "notes", ".canvas": "notes", ".org": "notes",
    ".pdf": "documents", ".doc": "documents", ".docx": "documents",
    ".odt": "documents", ".rtf": "documents", ".xls": "documents",
    ".xlsx": "documents", ".ods": "documents", ".csv": "documents",
    ".ppt": "documents", ".pptx": "documents", ".odp": "documents",
    ".epub": "documents",
    ".png": "pictures", ".jpg": "pictures", ".jpeg": "pictures",
    ".gif": "pictures", ".webp": "pictures", ".heic": "pictures",
    ".heif": "pictures", ".bmp": "pictures", ".tif": "pictures",
    ".tiff": "pictures", ".svg": "pictures", ".avif": "pictures",
}

NOT_BY_ATLAS = ("Atlas did not put this in the trash, so it is never deleted on its "
                "own. You can restore it or delete it for good.")
EMPTY_SAID = "Atlas's trash is empty, so there was nothing to delete and no card was raised."
_REFUSED = {
    "denied": "You said no, so nothing in the trash changed.",
    "timed_out": "Nobody answered the card in time, so nothing in the trash changed.",
}

_LOCK = threading.RLock()
_CARD_LOCK = threading.Lock()
#: The ONE trash card waiting now, or None: {"id", "what", "since"}.
_WAITING: dict = {}
#: How the last card ended: {"outcome", "message", "at"}.
_LAST: dict = {}

_FILE_ATTRIBUTE_REPARSE_POINT = 0x400


# --------------------------------------------------------------------------
#   Small helpers
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    """The Atlas settings folder, the same order every shipped module uses."""
    try:
        import jarvis_framework  # type: ignore
        return Path(jarvis_framework.CONFIG_DIR)
    except Exception:                                       # noqa: BLE001
        pass
    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
        raw = os.environ.get(name)
        if raw:
            return Path(raw)
    return Path.home() / ".openjarvis"


def store_root() -> Path:
    return _config_dir() / STORE_DIR


def _files_root() -> Path:
    return store_root() / FILES_DIR


def _audit(event: str, detail: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:                                       # noqa: BLE001
        pass


def _tier(action: str) -> str:
    try:
        return str(fw.action_tier(action)) if fw is not None else "ask"
    except Exception:                                       # noqa: BLE001
        return "ask"


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-trash-card", daemon=True).start()


def _person_said_yes(v) -> bool:
    if getattr(v, "allowed", False) is not True:
        return False
    outcome = getattr(v, "outcome", None)
    if outcome is not None:
        return outcome == "approved" and getattr(v, "tier", "ask") == "ask"
    return getattr(v, "tier", None) == "ask"


def _is_link(path) -> bool:
    """True for a symlink OR a Windows junction/mount point at `path`."""
    try:
        st = os.lstat(str(path))
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & _FILE_ATTRIBUTE_REPARSE_POINT)


def _inside(root: Path, path: Path) -> bool:
    try:
        r = os.path.normcase(os.path.realpath(str(root)))
        p = os.path.normcase(os.path.realpath(str(path)))
        return os.path.commonpath([r, p]) == r
    except (OSError, ValueError):
        return False


def _links_between(root: Path, path: Path) -> bool:
    """True when ANY component from `root` (exclusive) down to `path` is a link."""
    try:
        rel = os.path.relpath(str(path), str(root))
    except ValueError:
        return True
    if rel.startswith(".."):
        return True
    here = Path(root)
    for part in Path(rel).parts:
        here = here / part
        if _is_link(here):
            return True
    return False


def type_of(name: str) -> str:
    """The item type of a file name, from `EXTENSION_TYPES`."""
    return EXTENSION_TYPES.get(os.path.splitext(str(name or ""))[1].lower(), "other")


def size_words(total: int) -> str:
    total = int(total or 0)
    if total >= 1024 * 1024:
        return f"{round(total / (1024 * 1024), 1)} MB"
    if total >= 1024:
        return f"{round(total / 1024, 1)} KB"
    return f"{total} byte{'' if total == 1 else 's'}"


def _days(n: int) -> str:
    return f"{n} day{'' if n == 1 else 's'}"


def keep_words(keep) -> str:
    """A keep value in the owner's words: "30 days", "forever"."""
    if keep == FOREVER:
        return "forever"
    if keep is None or keep == DEFAULT:
        return "the default"
    return _days(int(keep))


def parse_keep(raw, *, allow_default: bool) -> tuple:
    """`(value, why)`: an int of days, "forever", or "default" (when allowed)."""
    if isinstance(raw, str):
        word = raw.strip().lower()
        if word in (FOREVER, "keep forever", "never"):
            return FOREVER, ""
        if word == DEFAULT and allow_default:
            return DEFAULT, ""
        if re.fullmatch(r"\d{1,5}", word):
            raw = int(word)
    if isinstance(raw, bool) or not isinstance(raw, int):
        extra = ', "default"' if allow_default else ""
        return None, f'a keep time is a number of days, "forever"{extra}'
    if not MIN_DAYS <= raw <= MAX_DAYS:
        return None, f"a keep time is from {MIN_DAYS} to {MAX_DAYS} days, or forever"
    return int(raw), ""


def _write_json(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{secrets.token_hex(4)}.tmp")
    tmp.write_text(json.dumps(doc, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(str(tmp), str(path))


def _read_json(path: Path, fallback):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return fallback
    except Exception:                                       # noqa: BLE001
        return None


# --------------------------------------------------------------------------
#   The keep-time settings
# --------------------------------------------------------------------------

def settings() -> dict:
    """{"default": days|"forever", "types": {type: days|"forever"|None}}.

    An unreadable file reads as the shipped default - which KEEPS things (30
    days), never deletes sooner - and `view()` says the file could not be read."""
    doc = _read_json(store_root() / SETTINGS_NAME, {})
    if not isinstance(doc, dict):
        doc = {}
    default, why = parse_keep(doc.get("default", DEFAULT_DAYS), allow_default=False)
    if why:
        default = DEFAULT_DAYS
    types = {}
    raw_types = doc.get("types") if isinstance(doc.get("types"), dict) else {}
    for t in TYPES:
        v = raw_types.get(t)
        if v is None:
            types[t] = None
            continue
        value, why = parse_keep(v, allow_default=True)
        types[t] = None if (why or value == DEFAULT) else value
    return {"default": default, "types": types}


def _save_settings(doc: dict) -> None:
    _write_json(store_root() / SETTINGS_NAME,
                {"default": doc["default"], "types": dict(doc["types"])})


def _days_of(keep) -> Optional[float]:
    """Seconds an item is kept for, or None for forever."""
    return None if keep == FOREVER else float(keep) * DAY_S


def effective_keep(item: dict, conf: dict):
    """The keep value that applies to one item: its own, else its type's, else
    the default."""
    own = item.get("keep")
    if own not in (None, DEFAULT):
        return own
    t = conf["types"].get(item.get("type") or "other")
    return conf["default"] if t is None else t


def due_at(item: dict, conf: dict) -> Optional[float]:
    """When this item's keep time is up, or None (forever, or not put here by
    Atlas)."""
    if not item.get("by_atlas"):
        return None
    span = _days_of(effective_keep(item, conf))
    if span is None:
        return None
    return float(item.get("deleted_at") or 0.0) + span


def goes_at(item: dict, conf: dict) -> Optional[float]:
    """When the sweep may really delete it: its due time, but never sooner than a
    day after its heads-up - and not at all before the heads-up has gone out.
    Before the heads-up this answers the earliest it COULD go."""
    due = due_at(item, conf)
    if due is None:
        return None
    sent = item.get("heads_up_at")
    if sent:
        return max(due, float(sent) + HEADS_UP_S)
    return due


# --------------------------------------------------------------------------
#   The index: what Atlas put in the trash
# --------------------------------------------------------------------------

def _load_index() -> dict:
    doc = _read_json(store_root() / INDEX_NAME, {"items": []})
    if not isinstance(doc, dict) or not isinstance(doc.get("items"), list):
        return {"items": [], "unreadable": doc is None}
    return {"items": [i for i in doc["items"] if isinstance(i, dict) and i.get("id")]}


def _save_index(doc: dict) -> None:
    _write_json(store_root() / INDEX_NAME, {"items": doc["items"]})


def _new_id() -> str:
    return "t" + secrets.token_hex(6)


def _editor():
    import jarvis_notes_edit as E
    return E


def _vault() -> tuple:
    """(vault Path or None, why)."""
    try:
        return _editor()._vault()
    except Exception as exc:                                # noqa: BLE001
        return None, f"the notes editor is not available here ({type(exc).__name__})"


def _protection_refusal(full: Path) -> str:
    try:
        P = _editor()._protection()
    except Exception:                                       # noqa: BLE001
        P = None
    if P is None:
        try:
            import jarvis_protection as P  # type: ignore
        except Exception:                                   # noqa: BLE001
            return ""
    try:
        return str(P.path_refusal(str(full), write=True) or "")
    except Exception:                                       # noqa: BLE001
        return ""


def record_vault_moves(rows, *, by: str = "notes", now: Optional[float] = None) -> int:
    """The notes editor moved these notes into `<vault>/.trash`: write them down.

    `rows` is a list of `(original vault-relative path, path inside .trash,
    bytes)`. Never raises: a note is already safely in the trash folder whether
    or not this record is written, and a missing record only means the timer
    does not start for it (it is listed as "not put here by Atlas" instead)."""
    stamp = time.time() if now is None else float(now)
    try:
        with _LOCK:
            doc = _load_index()
            have = {(i.get("where"), str(i.get("stored") or "").casefold()): i
                    for i in doc["items"]}
            n = 0
            for rel, target, size in rows:
                key = ("vault", str(target).casefold())
                old = have.get(key)
                if old is not None:
                    doc["items"].remove(old)
                name = Path(str(rel)).name
                doc["items"].append({
                    "id": _new_id(), "where": "vault", "name": name,
                    "type": type_of(name), "original": str(rel),
                    "stored": str(target), "bytes": int(size or 0),
                    "deleted_at": stamp, "keep": None, "heads_up_at": None,
                    "by": str(by or "notes"), "by_atlas": True})
                n += 1
            _save_index(doc)
        _audit("trash.recorded", {"where": "vault", "count": n, "by": str(by)})
        return n
    except Exception:                                       # noqa: BLE001
        return 0


def put(path, *, roots, by: str, now: Optional[float] = None) -> tuple:
    """Move ONE file Atlas is deleting into Atlas's trash, instead of deleting it.

    THE door every delete tool outside the vault must use (2026-12-13). `roots`
    are the folders the caller is allowed to touch (the owner's listed folders);
    the file must be a plain file inside one of them with no link or junction on
    the way, and not on the Protected list. Returns `(item dict or None, why)`;
    on any refusal nothing is moved."""
    stamp = time.time() if now is None else float(now)
    full = Path(os.path.abspath(str(path or "")))
    root = None
    for r in roots or ():
        rp = Path(os.path.abspath(str(r)))
        if _inside(rp, full) and not _links_between(rp, full):
            root = rp
            break
    if root is None:
        return None, f"{full.name} is not inside a folder Atlas may change, so it was not moved."
    if _is_link(full) or not full.is_file():
        return None, f"{full.name} is not a plain file, so it was not moved."
    said = _protection_refusal(full)
    if said:
        return None, said
    item_id = _new_id()
    dest_dir = _files_root() / item_id
    dest = dest_dir / full.name
    size = full.stat().st_size
    dest_dir.mkdir(parents=True, exist_ok=False)
    try:
        try:
            os.replace(str(full), str(dest))
        except OSError as exc:
            if exc.errno != errno.EXDEV:
                raise
            shutil.copy2(str(full), str(dest))
            if dest.stat().st_size != size:
                raise OSError("the copy in the trash is not the same size")
            os.unlink(str(full))
    except Exception as exc:                                # noqa: BLE001
        shutil.rmtree(str(dest_dir), ignore_errors=True)
        return None, f"{full.name} could not be moved to the trash ({type(exc).__name__}), so it was left where it was."
    item = {"id": item_id, "where": "atlas", "name": full.name,
            "type": type_of(full.name), "original": str(full), "root": str(root),
            "stored": f"{item_id}/{full.name}", "bytes": int(size),
            "deleted_at": stamp, "keep": None, "heads_up_at": None,
            "by": str(by or "atlas"), "by_atlas": True}
    with _LOCK:
        doc = _load_index()
        doc["items"].append(item)
        _save_index(doc)
    _audit("trash.recorded", {"where": "atlas", "count": 1, "by": str(by)})
    return item, ""


def _stored_path(item: dict, vault: Optional[Path]) -> Optional[Path]:
    """Where an item's bytes are now, or None when that cannot be known safely."""
    stored = str(item.get("stored") or "")
    if not stored or stored.startswith("/") or ".." in stored.split("/"):
        return None
    if item.get("where") == "vault":
        if vault is None:
            return None
        root = vault / VAULT_TRASH
    else:
        root = _files_root()
    full = root.joinpath(*stored.split("/"))
    if _links_between(root, full):
        return None
    return full


def _scan_vault_trash(vault: Path) -> list:
    """Every file in `<vault>/.trash`: (rel inside .trash, full, bytes, mtime)."""
    root = vault / VAULT_TRASH
    out = []
    if not root.is_dir() or _is_link(root):
        return out
    for dirpath, dirnames, filenames in os.walk(str(root), followlinks=False):
        here = Path(dirpath)
        dirnames[:] = sorted(d for d in dirnames if not _is_link(here / d))
        for name in sorted(filenames):
            full = here / name
            if _is_link(full):
                continue
            try:
                st = os.stat(str(full))
            except OSError:
                continue
            rel = os.path.relpath(str(full), str(root)).replace(os.sep, "/")
            out.append((rel, full, int(st.st_size), float(st.st_mtime)))
    return out


def items(*, now: Optional[float] = None) -> tuple:
    """`(items, vault why)`: every thing in the trash, records reconciled.

    A record whose file is gone (emptied in Explorer or by the notes editor's own
    route) is dropped here, so the list never names a file that is not there."""
    vault, why = _vault()
    with _LOCK:
        doc = _load_index()
        keep, out, dropped = [], [], 0
        seen_vault = set()
        for item in doc["items"]:
            if item.get("where") == "vault" and vault is None:
                keep.append(item)          # cannot check now; never dropped blind
                continue
            full = _stored_path(item, vault)
            if full is None or not full.is_file():
                dropped += 1
                continue
            keep.append(item)
            out.append(dict(item, full=str(full)))
            if item.get("where") == "vault":
                seen_vault.add(str(item.get("stored")).casefold())
        if dropped:
            doc["items"] = keep
            _save_index(doc)
    if dropped:
        _audit("trash.gone", {"count": dropped})
    if vault is not None:
        for rel, full, size, mtime in _scan_vault_trash(vault):
            if rel.casefold() in seen_vault:
                continue
            ident = "v" + hashlib.sha1(rel.casefold().encode("utf-8")).hexdigest()[:12]
            name = Path(rel).name
            out.append({"id": ident, "where": "vault", "name": name,
                        "type": type_of(name), "original": rel, "stored": rel,
                        "bytes": size, "deleted_at": mtime, "keep": None,
                        "heads_up_at": None, "by": "", "by_atlas": False,
                        "full": str(full)})
    return out, ("" if vault is not None else why)


def _find(item_id: str, rows: list) -> Optional[dict]:
    return next((r for r in rows if r.get("id") == item_id), None)


def _update_item(item_id: str, **changes) -> bool:
    with _LOCK:
        doc = _load_index()
        for item in doc["items"]:
            if item.get("id") == item_id:
                item.update(changes)
                _save_index(doc)
                return True
    return False


def _forget(item_ids) -> None:
    gone = set(item_ids)
    with _LOCK:
        doc = _load_index()
        doc["items"] = [i for i in doc["items"] if i.get("id") not in gone]
        _save_index(doc)


# --------------------------------------------------------------------------
#   What the apps show
# --------------------------------------------------------------------------

def _when_words(at: Optional[float], now: float) -> str:
    if at is None:
        return ""
    left = at - now
    if left <= 0:
        return "deleted for good at the next check"
    days = int(left // DAY_S)
    if days < 1:
        return "deleted for good within a day"
    if days == 1:
        return "deleted for good tomorrow"
    return f"deleted for good in {days} days"


def _row(item: dict, conf: dict, now: float, vault: Optional[Path]) -> dict:
    age = max(0, int((now - float(item.get("deleted_at") or now)) // DAY_S))
    goes = goes_at(item, conf)
    if not item.get("by_atlas"):
        said = NOT_BY_ATLAS
    elif goes is None:
        said = "Kept until you delete it."
    else:
        said = _when_words(goes, now).capitalize() + "."
    if item.get("where") == "vault":
        came_from = "your Obsidian vault: " + str(item.get("original") or item.get("name"))
    else:
        came_from = str(item.get("original") or "")
    own = item.get("keep")
    return {
        "id": item["id"], "name": item.get("name") or "", "type": item.get("type") or "other",
        "type_words": TYPE_WORDS.get(item.get("type") or "other", "Other files"),
        "from": came_from, "where": item.get("where"),
        "bytes": int(item.get("bytes") or 0), "size_words": size_words(item.get("bytes") or 0),
        "deleted_at": float(item.get("deleted_at") or 0.0), "age_days": age,
        "by_atlas": bool(item.get("by_atlas")),
        "keep": own if own not in (None, DEFAULT) else None,
        "keep_words": keep_words(own) if own not in (None, DEFAULT) else
        f"follows {TYPE_WORDS.get(item.get('type') or 'other', 'Other files').lower()} "
        f"({keep_words(effective_keep(item, conf))})",
        "goes_at": goes, "said": said,
        "heads_up_sent": bool(item.get("heads_up_at")),
    }


def view(*, now: Optional[float] = None) -> dict:
    """GET /api/trash: the list, the keep times, and the card state."""
    now = time.time() if now is None else float(now)
    rows, why = items(now=now)
    conf = settings()
    vault, _w = _vault()
    rows.sort(key=lambda r: -float(r.get("deleted_at") or 0.0))
    shown = [_row(r, conf, now, vault) for r in rows[:MAX_LIST]]
    total = sum(int(r.get("bytes") or 0) for r in rows)
    with _CARD_LOCK:
        waiting = dict(_WAITING)
        last = dict(_LAST)
    return {
        "ok": True, "title": "Trash",
        "detail": ("Anything Atlas deletes waits here first. It is deleted for good when "
                   "its keep time is up, with a heads-up the day before."),
        "count": len(rows), "bytes": total, "size_words": size_words(total),
        "items": shown, "truncated": len(rows) > MAX_LIST,
        "vault": "" if not why else "The Obsidian vault could not be read: " + why + ".",
        "keep": {
            "default": conf["default"], "default_words": keep_words(conf["default"]),
            "types": [{"type": t, "words": TYPE_WORDS[t], "keep": conf["types"][t],
                       "keep_words": (keep_words(conf["types"][t]) if conf["types"][t] is not None
                                      else f"the default ({keep_words(conf['default'])})")}
                      for t in TYPES],
            "min": MIN_DAYS, "max": MAX_DAYS,
        },
        "waiting": bool(waiting), "waiting_what": waiting.get("what", ""),
        "last": ({"outcome": last.get("outcome"), "message": last.get("message", "")}
                 if last else None),
    }


# --------------------------------------------------------------------------
#   Restore
# --------------------------------------------------------------------------

def _free_name(folder: Path, name: str) -> Optional[Path]:
    stem, ext = os.path.splitext(name)
    for n in range(1, 50):
        cand = name if n == 1 else (f"{stem} (restored){ext}" if n == 2
                                    else f"{stem} (restored {n - 1}){ext}")
        if not os.path.lexists(str(folder / cand)):
            return folder / cand
    return None


def _move_no_overwrite(src: Path, dst: Path) -> None:
    """Move src to dst, and fail - never overwrite - if dst exists."""
    try:
        os.link(str(src), str(dst))
    except FileExistsError:
        raise
    except OSError:
        if os.path.lexists(str(dst)):
            raise FileExistsError(str(dst))
        os.rename(str(src), str(dst))        # Windows' rename refuses an existing dst
        return
    os.unlink(str(src))


def restore(item_id: str, *, now: Optional[float] = None) -> tuple:
    """Put one item back where it came from. No card; never overwrites.

    Held under the store lock, like the hourly sweep and the card's deletes, so a
    sweep can never delete an item halfway through being restored."""
    with _LOCK:
        return _restore(item_id, now=now)


def _restore(item_id: str, *, now: Optional[float] = None) -> tuple:
    rows, why = items(now=now)
    item = _find(str(item_id or ""), rows)
    if item is None:
        return 409, {"ok": False, "error": "That is not in the trash any more, so nothing was restored."}
    src = Path(item["full"])
    name = item.get("name") or src.name
    if item.get("where") == "vault":
        vault, vwhy = _vault()
        if vault is None:
            return 503, {"ok": False, "error": "Nothing was restored: " + str(vwhy) + "."}
        rel = str(item.get("original") or item.get("stored") or name)
        parts = [p for p in rel.replace("\\", "/").split("/") if p not in ("", ".")]
        if not parts or ".." in parts or any(p.startswith(".") for p in parts):
            return 400, {"ok": False, "error": f"{name} has no safe place to go back to, so it was not restored."}
        folder = vault.joinpath(*parts[:-1])
        if _links_between(vault, folder):
            return 400, {"ok": False, "error": f"The folder for {name} is a link, so it was not restored."}
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return 503, {"ok": False, "error": f"The folder for {name} could not be made ({type(exc).__name__}), so it was not restored."}
        root = vault
    else:
        original = Path(str(item.get("original") or ""))
        root = Path(str(item.get("root") or ""))
        folder = original.parent
        if not str(item.get("root") or "") or not root.is_dir() or not _inside(root, original):
            return 409, {"ok": False, "error": f"The folder {name} came from is no longer one Atlas may change, so it was not restored."}
        if not folder.is_dir():
            return 409, {"ok": False, "error": f"The folder {name} came from is gone ({folder}), so it was not restored. Nothing was changed."}
        if _links_between(root, folder):
            return 400, {"ok": False, "error": f"The folder for {name} is a link, so it was not restored."}
        parts = [original.name]
    dest = _free_name(folder, parts[-1])
    if dest is None:
        return 409, {"ok": False, "error": f"Too many files called {parts[-1]} are already there, so it was not restored."}
    said = _protection_refusal(dest)
    if said:
        return 403, {"ok": False, "error": said}
    try:
        _move_no_overwrite(src, dest)
    except FileExistsError:
        return 409, {"ok": False, "error": f"A file called {dest.name} appeared just now, so nothing was restored. Try again."}
    except OSError as exc:
        return 503, {"ok": False, "error": f"{name} could not be restored ({type(exc).__name__}), so it is still in the trash."}
    if item.get("by_atlas"):
        _forget([item["id"]])
    if item.get("where") == "atlas":
        try:
            os.rmdir(str(src.parent))
        except OSError:
            pass
    try:
        where = os.path.relpath(str(dest), str(root)).replace(os.sep, "/")
    except ValueError:
        where = str(dest)
    renamed = dest.name != parts[-1]
    _audit("trash.restored", {"id": item["id"], "type": item.get("type"), "renamed": renamed})
    if renamed:
        msg = (f'Restored "{name}". A file with that name was already there, so it is back as '
               f'"{dest.name}" ({where}).')
    else:
        msg = f'Restored "{name}" to {where}.'
    return 200, {"ok": True, "message": msg, "restored_as": where, "view": view(now=now)}


# --------------------------------------------------------------------------
#   Deleting for good (always ONE card that lists every item)
# --------------------------------------------------------------------------

def _delete_card(rows: list, *, everything: bool, now: float) -> tuple:
    """(prompt, detail): every item, its type, age and size, the count and total."""
    total = sum(int(r.get("bytes") or 0) for r in rows)
    listing = "; ".join(
        f'"{r.get("name")}" ({TYPE_WORDS.get(r.get("type") or "other", "Other files").lower()}, '
        f'{_days(max(0, int((now - float(r.get("deleted_at") or now)) // DAY_S)))} old, '
        f'{size_words(r.get("bytes") or 0)})' for r in rows)
    what = "empty Atlas's trash" if everything else "delete from Atlas's trash"
    prompt = (f"{what} for good: {len(rows)} item(s) taking {size_words(total)}, and this "
              f"cannot be undone - {listing}")
    detail = {"action": "empty the trash" if everything else "delete from the trash",
              "count": len(rows), "bytes": total,
              "files": [r.get("name") for r in rows],
              "types": [r.get("type") for r in rows],
              "ages": [max(0, int((now - float(r.get("deleted_at") or now)) // DAY_S)) for r in rows],
              "undo": False, "deletes": True, "leaves_this_pc": False}
    return prompt, detail


def _unlink_item(item: dict) -> bool:
    full = Path(item["full"])
    if _is_link(full) or not full.is_file():
        return False
    try:
        os.unlink(str(full))
    except OSError:
        return False
    if item.get("where") == "atlas":
        try:
            os.rmdir(str(full.parent))
        except OSError:
            pass
    return True


def _start_card(what: str, run: Callable[[str], None], spawn) -> Optional[tuple]:
    """Claim the ONE trash card slot; None when it was claimed."""
    with _CARD_LOCK:
        busy = bool(_WAITING)
        if not busy:
            pid = secrets.token_hex(8)
            _WAITING.update({"id": pid, "what": what, "since": time.time()})
    if busy:
        # view() takes the same lock, so it is read only after it is let go.
        return 202, {"ok": True, "waiting": True, "view": view(),
                     "message": "A trash card is already waiting - answer it first."}
    try:
        spawn(lambda: run(pid))
    except Exception:                                       # noqa: BLE001
        with _CARD_LOCK:
            _WAITING.clear()
        return 503, {"ok": False, "error": "The approval card could not be raised, so nothing changed."}
    return None


def _end_card(pid: str, outcome: str, message: str) -> None:
    with _CARD_LOCK:
        if _WAITING.get("id") == pid:
            _WAITING.clear()
        _LAST.clear()
        _LAST.update({"outcome": outcome, "message": message, "at": time.time()})


def _verdict_words(v) -> tuple:
    """(outcome, message) for a card that did not get a person's yes."""
    outcome = str(getattr(v, "outcome", "refused") or "refused")
    if outcome in _REFUSED:
        return outcome, _REFUSED[outcome]
    return "refused", "Your PC did not get a person's yes, so nothing in the trash changed."


def request_delete(body, *, gate: Optional[Callable] = None, tier_of=None, spawn=None,
                   now: Optional[float] = None, wait_s: float = 0.0) -> tuple:
    """POST /api/trash {"do": "delete", "ids": [...]} or {"do": "empty"}.

    Always ONE card listing every item; nothing is deleted without a person's
    yes, and nothing at all if the trash changed while the card waited."""
    gate, tier_of, spawn = gate or _gate, tier_of or _tier, spawn or _spawn
    stamp = time.time() if now is None else float(now)
    everything = str((body or {}).get("do")) == "empty"
    rows, _why = items(now=stamp)
    if everything:
        chosen = rows
        if not chosen:
            return 200, {"ok": True, "changed": False, "message": EMPTY_SAID, "view": view(now=stamp)}
    else:
        ids = (body or {}).get("ids")
        if isinstance(ids, str):
            ids = [ids]
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
            return 400, {"ok": False, "error": 'Say which items to delete for good: {"ids": [...]}.'}
        if len(set(ids)) != len(ids):
            return 400, {"ok": False, "error": "An item was named twice, so nothing was deleted."}
        chosen = []
        for i in ids:
            row = _find(i, rows)
            if row is None:
                return 409, {"ok": False, "error": "One of those is not in the trash any more, so nothing was deleted."}
            chosen.append(row)
    if len(chosen) > MAX_CARD_ITEMS:
        return 400, {"ok": False, "error": (
            f"That is {len(chosen)} items, and one card lists at most {MAX_CARD_ITEMS}, so "
            "nothing was deleted. Delete some of them for good first, a few at a time.")}
    t = tier_of(DELETE_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{DELETE_ACTION} is tier {t!r} in jarvis-framework.toml; deleting for good needs "
            "a person to say yes, so it must be 'ask'. Nothing was deleted.")}
    prompt, detail = _delete_card(chosen, everything=everything, now=stamp)
    expected = sorted((r["id"], r["full"], int(r.get("bytes") or 0)) for r in chosen)
    whole = sorted(r["id"] for r in rows)

    def run(pid: str) -> None:
        try:
            v = gate(DELETE_ACTION, detail, prompt)
        except Exception as exc:                            # noqa: BLE001
            return _end_card(pid, "refused", f"The approval gate failed ({type(exc).__name__}), so nothing was deleted.")
        if getattr(v, "tier", "ask") != "ask" or not _person_said_yes(v):
            return _end_card(pid, *_verdict_words(v))
        with _LOCK:
            return _delete_after_yes(pid)

    def _delete_after_yes(pid: str) -> None:
        now_rows, _w = items()
        now_pick = [r for r in now_rows if r["id"] in {e[0] for e in expected}]
        changed = sorted((r["id"], r["full"], int(r.get("bytes") or 0)) for r in now_pick) != expected
        if everything and sorted(r["id"] for r in now_rows) != whole:
            changed = True
        if changed:
            _audit("trash.delete_refused", {"why": "changed"})
            return _end_card(pid, "failed", "The trash changed while the card waited, so nothing was "
                                            "deleted. Ask again to see the new list.")
        gone, stuck = [], []
        for r in now_pick:
            (gone if _unlink_item(r) else stuck).append(r)
        _forget([r["id"] for r in gone if r.get("by_atlas")])
        _audit("trash.deleted_for_good", {"count": len(gone), "stuck": len(stuck),
                                           "bytes": sum(int(r.get("bytes") or 0) for r in gone)})
        if stuck:
            return _end_card(pid, "failed", f"{len(gone)} item(s) were deleted for good and "
                                            f"{len(stuck)} could not be: "
                                            + ", ".join(r.get("name") for r in stuck) + ".")
        _end_card(pid, "approved", f"Deleted {len(gone)} item(s) from the trash for good. "
                                   "This cannot be undone.")

    what = "empty the trash" if everything else f"delete {len(chosen)} item(s) for good"
    busy = _start_card(what, run, spawn)
    if busy is not None:
        code, out = busy
        out["view"] = view(now=stamp)
        return code, out
    _wait(wait_s)
    return _after_card(stamp)


def _wait(wait_s: float) -> None:
    end = time.time() + max(0.0, float(wait_s))
    while time.time() < end:
        with _CARD_LOCK:
            if not _WAITING:
                return
        time.sleep(0.05)


def _after_card(stamp) -> tuple:
    with _CARD_LOCK:
        waiting = bool(_WAITING)
        last = dict(_LAST)
    if waiting:
        return 202, {"ok": True, "waiting": True, "view": view(),
                     "message": "Waiting for your yes on the card. Nothing changes unless you say yes."}
    ok = last.get("outcome") == "approved"
    return (200 if ok else 409), ({"ok": True, "message": last.get("message", ""), "view": view()}
                                  if ok else {"ok": False, "error": last.get("message", ""),
                                              "view": view()})


# --------------------------------------------------------------------------
#   Keep times: longer at once, shorter behind ONE card
# --------------------------------------------------------------------------

def _sooner(rows: list, old: dict, new: dict, new_keeps: dict) -> list:
    """Items whose time would come SOONER under the new settings or keep values."""
    out = []
    for r in rows:
        if not r.get("by_atlas"):
            continue
        before = due_at(r, old)
        after = due_at(dict(r, keep=new_keeps.get(r["id"], r.get("keep"))), new)
        if after is not None and (before is None or after < before):
            out.append((r, before, after))
    return out


def _span(keep) -> float:
    return float("inf") if keep == FOREVER else float(keep)


def _settings_shorter(old: dict, new: dict) -> bool:
    for t in TYPES:
        a = old["types"][t] if old["types"][t] is not None else old["default"]
        b = new["types"][t] if new["types"][t] is not None else new["default"]
        if _span(b) < _span(a):
            return True
    return False


def _shorter_card(change_words: str, sooner: list, now: float) -> tuple:
    if sooner:
        listing = "; ".join(
            f'"{r.get("name")}" (now {(_when_words(max(a, now + HEADS_UP_S), now) or "never")}, '
            f'was {(_when_words(b, now) if b is not None else "kept forever")})'
            for r, b, a in sooner)
        lines = f"{len(sooner)} item(s) now in the trash would be deleted sooner: {listing}"
    else:
        lines = "nothing in the trash now would be deleted sooner, but things you delete from now on would be"
    prompt = (f"keep things in Atlas's trash for less time: {change_words}. {lines}. Nothing is "
              "deleted the moment you say yes - each item still gets its heads-up the day before.")
    detail = {"action": "shorten the trash keep time", "change": change_words,
              "count": len(sooner), "files": [r.get("name") for r, _b, _a in sooner],
              "undo": True, "deletes": False, "leaves_this_pc": False}
    return prompt, detail


def _reset_heads_up(conf: dict, now: float) -> None:
    """After a change: an item whose time moved more than a day away again gets a
    fresh heads-up later, instead of going with the old one."""
    with _LOCK:
        doc = _load_index()
        touched = False
        for item in doc["items"]:
            if not item.get("heads_up_at"):
                continue
            due = due_at(item, conf)
            if due is None or due > now + HEADS_UP_S:
                item["heads_up_at"] = None
                touched = True
        if touched:
            _save_index(doc)


def _apply_keep(new_conf: Optional[dict], item_keeps: dict, now: float) -> None:
    if new_conf is not None:
        _save_settings(new_conf)
    for item_id, keep in item_keeps.items():
        _update_item(item_id, keep=None if keep == DEFAULT else keep)
    _reset_heads_up(settings(), now)


def request_keep(body, *, gate: Optional[Callable] = None, tier_of=None, spawn=None,
                 now: Optional[float] = None, wait_s: float = 0.0) -> tuple:
    """POST /api/trash {"do": "settings", ...} or {"do": "keep", "id", "keep"}."""
    gate, tier_of, spawn = gate or _gate, tier_of or _tier, spawn or _spawn
    stamp = time.time() if now is None else float(now)
    body = body if isinstance(body, dict) else {}
    old = settings()
    new = {"default": old["default"], "types": dict(old["types"])}
    item_keeps: dict = {}
    rows, _why = items(now=stamp)
    if body.get("do") == "keep":
        row = _find(str(body.get("id") or ""), rows)
        if row is None:
            return 409, {"ok": False, "error": "That is not in the trash any more, so nothing was changed."}
        if not row.get("by_atlas"):
            return 400, {"ok": False, "error": NOT_BY_ATLAS}
        value, why = parse_keep(body.get("keep"), allow_default=True)
        if why:
            return 400, {"ok": False, "error": why.capitalize() + "."}
        item_keeps[row["id"]] = value
        how = keep_words(value) if value != DEFAULT else "for its type's keep time"
        change_words = f'"{row.get("name")}" kept {how}'
        new_conf = None
    else:
        if "default" in body:
            value, why = parse_keep(body.get("default"), allow_default=False)
            if why:
                return 400, {"ok": False, "error": why.capitalize() + "."}
            new["default"] = value
        types = body.get("types")
        if types is not None:
            if not isinstance(types, dict) or any(t not in TYPES for t in types):
                return 400, {"ok": False, "error": "The item types are: " + ", ".join(TYPES) + "."}
            for t, raw in types.items():
                value, why = parse_keep(raw, allow_default=True)
                if why:
                    return 400, {"ok": False, "error": why.capitalize() + "."}
                new["types"][t] = None if value == DEFAULT else value
        if "default" not in body and types is None:
            return 400, {"ok": False, "error": 'Send "default" or "types" to change a keep time.'}
        bits = [f"the default to {keep_words(new['default'])}"] if new["default"] != old["default"] else []
        for t in TYPES:
            if new["types"][t] != old["types"][t]:
                bits.append(f"{TYPE_WORDS[t].lower()} to "
                            + (keep_words(new["types"][t]) if new["types"][t] is not None else "the default"))
        change_words = ", ".join(bits) or "no change"
        new_conf = new
    sooner = _sooner(rows, old, new, item_keeps)
    shorter = bool(sooner) or (new_conf is not None and _settings_shorter(old, new))
    if not shorter:
        _apply_keep(new_conf, item_keeps, stamp)
        _audit("trash.keep_changed", {"shorter": False, "items": len(item_keeps)})
        return 200, {"ok": True, "message": f"Done: {change_words}. That only keeps things longer, "
                                            "so no card was needed.", "view": view(now=stamp)}
    t = tier_of(SHORTER_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{SHORTER_ACTION} is tier {t!r} in jarvis-framework.toml; a shorter keep time needs "
            "a person to say yes, so it must be 'ask'. Nothing was changed.")}
    if len(sooner) > MAX_CARD_ITEMS:
        return 400, {"ok": False, "error": (
            f"That would make {len(sooner)} items go sooner, and one card lists at most "
            f"{MAX_CARD_ITEMS}, so nothing was changed. Delete some for good first.")}
    prompt, detail = _shorter_card(change_words, sooner, stamp)

    def run(pid: str) -> None:
        try:
            v = gate(SHORTER_ACTION, detail, prompt)
        except Exception as exc:                            # noqa: BLE001
            return _end_card(pid, "refused", f"The approval gate failed ({type(exc).__name__}), so nothing was changed.")
        if getattr(v, "tier", "ask") != "ask" or not _person_said_yes(v):
            return _end_card(pid, *_verdict_words(v))
        with _LOCK:
            if settings() != old:
                return _end_card(pid, "failed", "The keep times changed while the card waited, so nothing "
                                                "was changed. Ask again.")
            return _keep_after_yes(pid)

    def _keep_after_yes(pid: str) -> None:
        try:
            _apply_keep(new_conf, item_keeps, time.time())
        except Exception as exc:                            # noqa: BLE001
            return _end_card(pid, "failed", f"You said yes, but it could not be saved ({type(exc).__name__}).")
        _audit("trash.keep_changed", {"shorter": True, "items": len(item_keeps),
                                      "sooner": len(sooner)})
        _end_card(pid, "approved", f"Done: {change_words}. Each item still gets a heads-up the day before it goes.")

    busy = _start_card("a shorter keep time", run, spawn)
    if busy is not None:
        code, out = busy
        out["view"] = view(now=stamp)
        return code, out
    _wait(wait_s)
    return _after_card(stamp)


# --------------------------------------------------------------------------
#   The hourly look: heads-up, then delete what is due
# --------------------------------------------------------------------------

NOTICE_KIND = "trash_notice"
SWEEP_KIND = "trash_sweep"


def notice_words(n: int) -> str:
    """The ONE heads-up sentence: a count, never a name."""
    thing = "thing" if n == 1 else "things"
    verb = "is" if n == 1 else "are"
    return (f"{n} {thing} in Atlas's trash {verb} due to be deleted for good tomorrow. "
            "To keep any, open Trash (Settings on the PC, Brain on the phone).")


def _send_notice(n: int) -> bool:
    try:
        import jarvis_schedule as S
        S.get().add_at(NOTICE_KIND, time.time() + 1.0, notice_words(n), source="trash")
        return True
    except Exception:                                       # noqa: BLE001
        return False


def sweep(*, now: Optional[float] = None, notify: Optional[Callable[[int], bool]] = None) -> dict:
    """ONE look: drop missing records, send a heads-up, delete what is due.

    Never raises. Returns {"warned": n, "deleted": n} for the tests and the log."""
    stamp = time.time() if now is None else float(now)
    notify = notify or _send_notice
    try:
        # Under the store lock: a restore or a longer keep time is never half-seen.
        with _LOCK:
            return _sweep(stamp, notify)
    except Exception as exc:                                # noqa: BLE001
        _audit("trash.sweep_failed", {"why": type(exc).__name__})
        return {"warned": 0, "deleted": 0}


def _sweep(stamp: float, notify: Callable[[int], bool]) -> dict:
    """The sweep itself, called with the store lock held."""
    rows, _why = items(now=stamp)
    conf = settings()
    warn, due = [], []
    for r in rows:
        if not r.get("by_atlas"):
            continue
        d = due_at(r, conf)
        if d is None:
            continue
        sent = r.get("heads_up_at")
        if not sent:
            if d <= stamp + HEADS_UP_S:
                warn.append(r)
            continue
        if stamp >= max(d, float(sent) + HEADS_UP_S):
            due.append(r)
    if warn:
        if notify(len(warn)):
            # The day's wait starts only once the heads-up really went out.
            for r in warn:
                _update_item(r["id"], heads_up_at=stamp)
            _audit("trash.heads_up", {"count": len(warn)})
        else:
            # Not sent: nothing is marked, so nothing can go without a
            # heads-up; the next hourly look tries again.
            _audit("trash.heads_up_failed", {"count": len(warn)})
    deleted = 0
    for r in due:
        if _unlink_item(r):
            _forget([r["id"]])
            deleted += 1
            _audit("trash.auto_deleted", {
                "id": r["id"], "type": r.get("type"), "bytes": int(r.get("bytes") or 0),
                "age_days": max(0, int((stamp - float(r.get("deleted_at") or stamp)) // DAY_S))})
    return {"warned": len(warn), "deleted": deleted}


def ensure_job(sched=None) -> str:
    """ONE quiet hourly look on the scheduler: "added", "kept" or ""."""
    try:
        if sched is None:
            import jarvis_schedule
            sched = jarvis_schedule.get()
        have = sched.jobs_of(SWEEP_KIND)
        if have:
            for jid in have[1:]:
                sched.act(jid, "delete")
            return "kept"
        sched.add_repeat(SWEEP_KIND, {"every": "hours", "hours": 1,
                                      "start": time.time() + 60.0}, source="trash")
        return "added"
    except Exception:                                       # noqa: BLE001
        return ""


try:
    import jarvis_schedule as _S
    _S.register_kind(SWEEP_KIND, "trash check", "Atlas: trash check.", has_text=False,
                     on_fire=lambda _jid: sweep(), owner_listed=False, notify=False,
                     silent=True, single=True, repeatable=True, plain_repeat=True)
    # Not owner-listed: a one-off that goes off a second after it is made, so
    # there is nothing to pause or move. It still notifies, so both apps toast
    # it through the ordinary "went off" path (its text is a count, no names).
    _S.register_kind(NOTICE_KIND, "trash heads-up",
                     "Atlas: some things in the trash go tomorrow.", has_text=True,
                     owner_listed=False)
    _S.after_start(lambda: ensure_job())
except Exception:                                           # noqa: BLE001 - scheduler ships beside it
    _S = None


# --------------------------------------------------------------------------
#   Chat (jarvis_quick.py's trash phrases call these; Atlas Live reaches them
#   through the same /api/chat)
# --------------------------------------------------------------------------

def find_by_name(name: str, rows: list) -> tuple:
    """(row or None, why): exactly ONE item whose name matches, never a guess."""
    want = " ".join(str(name or "").casefold().split())
    if not want:
        return None, "Say which item, by its name."
    exact = [r for r in rows if r.get("name", "").casefold() == want
             or os.path.splitext(r.get("name", ""))[0].casefold() == want]
    if len(exact) == 1:
        return exact[0], ""
    hits = exact or [r for r in rows if want in r.get("name", "").casefold()]
    if not hits:
        return None, f'Nothing called "{name}" is in the trash.'
    names = ", ".join(f'"{r.get("name")}"' for r in hits[:5])
    if len(hits) > 1:
        return None, f'{len(hits)} things in the trash match "{name}" ({names}). Say the whole name.'
    # A part of a name is never acted on: the one close match is said, not guessed.
    return None, f'Nothing in the trash is called exactly "{name}". Did you mean {names}? Say the whole name.'


def chat_summary(*, now: Optional[float] = None) -> str:
    v = view(now=now)
    if not v["count"]:
        return ("Atlas's trash is empty. Anything I delete waits there for "
                f"{v['keep']['default_words']} before it is deleted for good.")
    soon = [i for i in v["items"] if i.get("goes_at") is not None]
    nxt = min(soon, key=lambda i: i["goes_at"]) if soon else None
    tail = (f' The next to go is "{nxt["name"]}", {_when_words(nxt["goes_at"], time.time() if now is None else now)}.'
            if nxt else "")
    return (f"Atlas's trash holds {v['count']} item(s), {v['size_words']}. Things are kept for "
            f"{v['keep']['default_words']} unless you set otherwise.{tail} Open Trash (Settings on the PC, Brain on the phone) to "
            "restore or delete them.")


def _say(code: int, out: dict) -> str:
    return str(out.get("message") or out.get("error") or "").strip()


def chat_restore(name: str) -> str:
    rows, _w = items()
    row, why = find_by_name(name, rows)
    if row is None:
        return why
    return _say(*restore(row["id"]))


def chat_keep_item(name: str, keep) -> str:
    rows, _w = items()
    row, why = find_by_name(name, rows)
    if row is None:
        return why
    return _say(*request_keep({"do": "keep", "id": row["id"], "keep": keep}, wait_s=1.0))


def chat_keep(kind: Optional[str], keep) -> str:
    """Set the default (kind None) or one type's keep time from chat."""
    body = {"do": "settings"}
    if kind is None:
        body["default"] = keep
    else:
        body["types"] = {kind: keep}
    return _say(*request_keep(body, wait_s=1.0))


def chat_empty() -> str:
    return _say(*request_delete({"do": "empty"}, wait_s=1.0))


# --------------------------------------------------------------------------
#   HTTP
# --------------------------------------------------------------------------

def handle_get(query: str = "") -> tuple:
    return 200, view()


def handle_post(body) -> tuple:
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": 'Need a JSON object like {"do": "restore", "id": "..."}.'}
    do = str(body.get("do") or "")
    if do == "restore":
        return restore(str(body.get("id") or ""))
    if do in ("delete", "empty"):
        return request_delete(body, wait_s=1.5)
    if do in ("keep", "settings"):
        return request_keep(body, wait_s=1.5)
    return 400, {"ok": False, "error": '"do" is one of: restore, delete, empty, keep, settings.'}


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap do_GET/do_POST so this module answers `/api/trash` (the shape
    jarvis_lock_card.install uses; the ready plug-in `trash` names this module)."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_trash", False):
        return "trash           Atlas's trash bin (already on)"

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:                                   # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        if parts.path.rstrip("/") != ROUTE:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get(parts.query)
        except Exception as exc:                            # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != ROUTE:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:                                   # noqa: BLE001
            body = None
        try:
            code, out = handle_post(body)
        except Exception as exc:                            # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_trash = True          # type: ignore[attr-defined]
    do_POST._jarvis_trash = True         # type: ignore[attr-defined]
    handler_cls.do_GET, handler_cls.do_POST = do_GET, do_POST
    return "trash           Atlas's trash bin (GET/POST /api/trash)"
