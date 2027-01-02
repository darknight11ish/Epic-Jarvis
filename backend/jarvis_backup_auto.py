"""jarvis_backup_auto.py - one recovery code, backups that run by themselves,
and the extra places they are copied to (the owner's choices of 2026-12-29;
decisions.d/2026-12-29-backup-one-code-and-automatic.md).

`jarvis_backup.py` still builds the archive and does restores. This file adds:

ONE CODE, NEVER STORED READABLE
  A two-key lock: anyone can post into a letterbox, only the key opens it.
  The code is stretched (Argon2id, the same settings the old locked file uses)
  into a private key and a check key. The PC keeps only the PUBLIC half, so it
  can lock a backup at any time and cannot open one. The code itself is never
  written anywhere.

  So that someone who can write into a synced folder cannot plant a fake
  backup, every file is also SIGNED with a key kept in Windows Credential
  Manager, and the signing key's public half is stamped with a check value
  that only the code can produce. Restore refuses a file that fails either.

      b"JBAK2" | argon2 lanes(1) memory(4) iterations(4) | salt(16)
      | one-off public key(32) | nonce(12) | signing public key(32)
      | check(32) | AES-256-GCM(zip), AAD = everything before it
      | Ed25519 signature(64) over SHA-256 of everything before it

  Old `.jbak` files (b"JBAK1") still open with their own codes.

DAILY, ONLY IF CHANGED
  One approval card turns it on; it stays on until switched off (approve once,
  the owner's choice - a named exception to the 30-day repeating approval).
  Off is immediate. A thread looks every few minutes and, at most once a day
  (and at start-up if a day was missed), builds the archive, compares a
  fingerprint of its contents and writes a file only if something changed.

OLD COPIES
  With one code set up, the newest five `.jbak` files made with it are kept,
  and any the owner marked "keep this one" (the owner's choice of 2026-12-30,
  replacing two weeks of daily copies). Older files made with their own codes
  keep the old newest-5 rule.

WHAT THE OWNER IS TOLD (his four picks of 2026-12-30)
  If data that mattered vanishes, nothing old is deleted until it comes back
  or he says he removed it. A failed or old backup raises one notice and a
  briefing line. Every three months he is asked to type the code, to check a
  backup opens.

EXTRA PLACES (all off until turned on, all hideable)
  cloud folder, USB drive, second PC over Tailscale or NordVPN Meshnet, and a
  backup before every update. Every copy is the same locked file. A second PC
  must be a private-network share, never a public address (rule 2).

Nothing here sends anything anywhere itself: it writes files into folders the
owner picked. No route, log or setting ever holds the recovery code.
"""
from __future__ import annotations

import hashlib
import hmac as _hmac
import io
import ipaddress
import json
import os
import re
import secrets
import shutil
import struct
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Callable, Optional

import jarvis_backup as B

try:
    from cryptography.exceptions import InvalidSignature, InvalidTag
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (Ed25519PrivateKey,
                                                                   Ed25519PublicKey)
    from cryptography.hazmat.primitives.asymmetric.x25519 import (X25519PrivateKey,
                                                                  X25519PublicKey)
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
except Exception:  # pragma: no cover - cryptography not installed
    Ed25519PrivateKey = None  # type: ignore

MAGIC2 = b"JBAK2"
SIG_LEN = 64
CHECK_LEN = 32
KEY_TARGET = "Jarvis Backend/backup signing key"
CHECK_LABEL = b"atlas-backup-check"

#: Settings for this file's own half of Backups. Not `*.json`, on purpose: the
#: archive takes every `*.json` in the settings folder, and these name folders
#: on this PC that mean nothing in a restore.
STATE_FILE = "backup-options.state"

#: The newest backups made with the one code that are kept. Older ones go,
#: unless marked "keep this one" (the owner, 2026-12-30: keep the newest five).
KEEP_NEWEST = 5
#: How often the owner is asked to type the code, to check a backup opens.
CODE_CHECK_EVERY_S = 90 * 24 * 3600
#: The tables whose sudden emptying means something went wrong. Other tables
#: (queues, search indexes) empty by themselves and are not watched.
WATCHED = {"memory.db": ("facts", "entities"), "chat-history.db": ("conversations", "turns"),
           "projects.db": ("projects",), "study.db": ("decks", "cards")}
WATCH_WORDS = {"memory.db": "what Atlas remembers", "chat-history.db": "your chats",
               "projects.db": "your projects", "study.db": "your study decks",
               "health.db": "your medical record",
               "notes": "your notes", "stories": "your story recordings"}
#: "Only if changed" - but a look is due this often.
CHECK_EVERY_S = 24 * 3600
#: A failed run is tried again after this long.
RETRY_AFTER_S = 3600
#: How often the thread wakes (so a USB drive plugged in is noticed soon).
TICK_S = 300
#: Say "your backup is old" after this long without a good check.
WARN_AFTER_S = 3 * 24 * 3600
#: Contents that change on their own and are not worth a new backup.
NOISE = ("manifest.json", "settings/speed.jsonl", "settings/bench.jsonl")

PLACES = ("cloud", "usb", "second_pc")
#: Everything a person can ask not to be shown.
HIDEABLE = ("cloud", "usb", "second_pc", "before_update", "code_check")
PLACE_WORDS = {"cloud": "the cloud folder", "usb": "the USB drive",
               "second_pc": "the second PC", "before_update": "a backup before every update",
               "code_check": "the three-monthly code check"}

CARD_ACTION = B.CARD_ACTION

NO_CODE = "Set up your recovery code first (Settings, Backups, on the PC)."
NO_CRYPTO = B.NO_CRYPTO
NO_KEY = ("Atlas could not use Windows Credential Manager, so it cannot sign backups. "
          "Nothing was set up.")

_LOCK = threading.RLock()
#: Only one write at a time, whoever asked (a press, the timer, an update).
_RUN_LOCK = threading.Lock()
_MIRROR_LOCK = threading.Lock()
#: Cards turned down by a later "off" or "remove": their yes does nothing.
_WITHDRAWN: set = set()
_PENDING_CODE: dict = {}   # {"code", "at"} - memory only, 15 minutes
_CARD: dict = {}           # {"id", "what"} - one card at a time
_LAST_CARD: dict = {}


# ---------------------------------------------------------------------------
#   Settings
# ---------------------------------------------------------------------------


def state_path() -> Path:
    return B._config_dir() / STATE_FILE


class StateUnreadable(B.BackupUnavailable):
    """The settings file is there but cannot be read. Nothing is changed or
    deleted on a guess."""


UNREADABLE = ("Atlas could not read its backup settings, so it changed and deleted nothing. "
              "Try again; if it keeps happening, restart Atlas.")


def _read_state(path: Path) -> Optional[dict]:
    """{} for no file, None for one that cannot be read or is damaged."""
    for attempt in range(3):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else None
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            if attempt < 2:
                time.sleep(0.05)
    return None


def _state() -> Optional[dict]:
    """The settings, falling back to the last good copy; None if neither reads."""
    with _LOCK:
        got = _read_state(state_path())
        if got is None or (got == {} and not state_path().exists()):
            spare = _read_state(state_path().with_name(STATE_FILE + ".bak"))
            got = spare or got
        return got


def readable() -> bool:
    return _state() is not None


def load() -> dict:
    return _state() or {}


def _write(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + f".{uuid.uuid4().hex[:8]}.tmp")
    try:
        with tmp.open("w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, indent=2))
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:          # Windows: someone has it open
                if attempt == 4:
                    raise
                time.sleep(0.1)
    finally:
        if tmp.exists():
            tmp.unlink()


def save(changes: dict) -> None:
    with _LOCK:
        data = _state()
        if data is None:
            raise StateUnreadable(UNREADABLE)
        data.update(changes)
        p = state_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        _write(p, data)
        try:
            _write(p.with_name(STATE_FILE + ".bak"), data)
        except OSError:
            pass


def _code_record() -> Optional[dict]:
    rec = load().get("code")
    if isinstance(rec, dict) and all(isinstance(rec.get(k), str)
                                     for k in ("salt", "public", "sign_public", "check")):
        return rec
    return None


def ready() -> bool:
    """A recovery code is set up, so files can be locked without asking."""
    return _code_record() is not None


def places() -> dict:
    got = load().get("places")
    got = got if isinstance(got, dict) else {}
    return {k: v for k, v in got.items() if k in PLACES and isinstance(v, str) and v}


def hidden() -> list:
    got = load().get("hidden")
    return [h for h in (got if isinstance(got, list) else []) if h in HIDEABLE]


def kept_names() -> list:
    got = load().get("keep")
    return [n for n in (got if isinstance(got, list) else []) if isinstance(n, str)]


def auto_on() -> bool:
    return load().get("auto") is True and ready()


def before_update_on() -> bool:
    return load().get("before_update") is True and ready()


# ---------------------------------------------------------------------------
#   The lock
# ---------------------------------------------------------------------------


def _require_crypto() -> None:
    if Ed25519PrivateKey is None:
        raise B.BackupUnavailable(NO_CRYPTO)


def signing_key() -> bytes:
    """32 bytes kept in Windows Credential Manager, made on first use."""
    try:
        import jarvis_chat_log
        return jarvis_chat_log.CredentialKey(KEY_TARGET)()
    except Exception as exc:
        raise B.BackupUnavailable(f"{NO_KEY} ({type(exc).__name__})") from None


def _raw_public(key) -> bytes:
    return key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def _from_code(code: str, salt: bytes) -> tuple:
    """(box private key, check key) out of the code. Slow on purpose."""
    seed = Argon2id(salt=salt, length=64, iterations=B.ARGON_ITERATIONS,
                    lanes=B.ARGON_LANES, memory_cost=B.ARGON_MEMORY_KIB
                    ).derive(B._clean_code(code).encode("utf-8"))
    return X25519PrivateKey.from_private_bytes(seed[:32]), seed[32:]


def _check_value(check_key: bytes, sign_pub: bytes, box_pub: bytes) -> bytes:
    return _hmac.new(check_key, CHECK_LABEL + sign_pub + box_pub, hashlib.sha256).digest()


def make_record(code: str, *, sign_key: Optional[Callable[[], bytes]] = None) -> dict:
    """What is kept for a code: public values only, nothing that opens a file."""
    _require_crypto()
    salt = secrets.token_bytes(B.SALT_LEN)
    box_private, check_key = _from_code(code, salt)
    box_pub = _raw_public(box_private.public_key())
    sign_pub = _raw_public(Ed25519PrivateKey.from_private_bytes(
        (sign_key or signing_key)()).public_key())
    return {"salt": salt.hex(), "public": box_pub.hex(), "sign_public": sign_pub.hex(),
            "check": _check_value(check_key, sign_pub, box_pub).hex(), "since": time.time()}


def _shared_key(private, public_bytes: bytes, salt: bytes, ephemeral: bytes,
                box_pub: bytes) -> bytes:
    shared = private.exchange(X25519PublicKey.from_public_bytes(public_bytes))
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=salt,
                info=b"atlas-jbak2" + ephemeral + box_pub).derive(shared)


_HEAD_LEN = len(MAGIC2) + B._HEADER_STRUCT.size + B.SALT_LEN + 32 + B.NONCE_LEN + 32 + CHECK_LEN
MIN_FILE_BYTES = _HEAD_LEN + B.TAG_LEN + SIG_LEN


def lock_bytes(data: bytes, record: Optional[dict] = None, *,
               sign_key: Optional[Callable[[], bytes]] = None) -> bytes:
    """`data` locked for the code `record` was made from."""
    _require_crypto()
    record = record or _code_record()
    if record is None:
        raise B.BackupUnavailable(NO_CODE)
    salt = bytes.fromhex(record["salt"])
    box_pub = bytes.fromhex(record["public"])
    signer = Ed25519PrivateKey.from_private_bytes((sign_key or signing_key)())
    sign_pub = bytes.fromhex(record["sign_public"])
    if _raw_public(signer.public_key()) != sign_pub:
        raise B.BackupUnavailable("The signing key on this PC is not the one your recovery code "
                                  "was set up with. Replace the recovery code in Settings, "
                                  "Backups.")
    eph = X25519PrivateKey.generate()
    eph_pub = _raw_public(eph.public_key())
    nonce = secrets.token_bytes(B.NONCE_LEN)
    head = (MAGIC2 + B._HEADER_STRUCT.pack(B.ARGON_LANES, B.ARGON_MEMORY_KIB, B.ARGON_ITERATIONS)
            + salt + eph_pub + nonce + sign_pub + bytes.fromhex(record["check"]))
    key = _shared_key(eph, box_pub, salt, eph_pub, box_pub)
    body = head + AESGCM(key).encrypt(nonce, data, head)
    return body + signer.sign(hashlib.sha256(body).digest())


def _parse(blob: bytes) -> dict:
    if len(blob) < MIN_FILE_BYTES or blob[:len(MAGIC2)] != MAGIC2:
        raise B.WrongCode("that backup file is damaged - it is cut short (a copy or a sync "
                          "that did not finish?)")
    at = len(MAGIC2)
    params = B._HEADER_STRUCT.unpack_from(blob, at)
    if params != (B.ARGON_LANES, B.ARGON_MEMORY_KIB, B.ARGON_ITERATIONS):
        raise B.WrongCode("that backup file is damaged")
    at += B._HEADER_STRUCT.size
    out = {}
    for name, size in (("salt", B.SALT_LEN), ("eph", 32), ("nonce", B.NONCE_LEN),
                       ("sign_public", 32), ("check", CHECK_LEN)):
        out[name] = blob[at:at + size]
        at += size
    out["head"] = blob[:at]
    out["cipher"] = blob[at:-SIG_LEN]
    out["signed"] = blob[:-SIG_LEN]
    out["signature"] = blob[-SIG_LEN:]
    return out


def unlock_bytes(blob: bytes, code: str) -> bytes:
    """The zip back, or `jarvis_backup.WrongCode` with a sentence."""
    _require_crypto()
    parts = _parse(bytes(blob))
    box_private, check_key = _from_code(code, parts["salt"])
    box_pub = _raw_public(box_private.public_key())
    if not _hmac.compare_digest(_check_value(check_key, parts["sign_public"], box_pub),
                                parts["check"]):
        raise B.WrongCode("that recovery code does not open this backup (or the file was "
                          "changed or damaged)")
    try:
        Ed25519PublicKey.from_public_bytes(parts["sign_public"]).verify(
            parts["signature"], hashlib.sha256(parts["signed"]).digest())
    except InvalidSignature:
        raise B.WrongCode("that backup file was changed or damaged after Atlas made it, "
                          "so Atlas will not open it") from None
    key = _shared_key(box_private, parts["eph"], parts["salt"], parts["eph"], box_pub)
    try:
        return AESGCM(key).decrypt(parts["nonce"], parts["cipher"], parts["head"])
    except InvalidTag:
        raise B.WrongCode("that backup file was changed or damaged") from None


# ---------------------------------------------------------------------------
#   Old copies
# ---------------------------------------------------------------------------


_KINDS: dict = {}


def kind_of(path) -> str:
    """"one" (made with the one code), "own" (its own code) or "unknown" (it
    cannot be read right now - a cloud file that is only online, a locked
    file). An unknown file is never deleted."""
    path = str(path)
    try:
        st = os.stat(path)
        key = (path, st.st_size, st.st_mtime_ns)
        if key in _KINDS:
            return _KINDS[key]
        with open(path, "rb") as fh:
            head = fh.read(len(MAGIC2))
    except OSError:
        return "unknown"
    got = "one" if head == MAGIC2 else "own" if head == B.MAGIC else "unknown"
    if got != "unknown":
        _KINDS[key] = got
    return got


def is_one_code_file(path) -> bool:
    return kind_of(path) == "one"


def made_here(path) -> bool:
    """Whether this PC made the file, so cleanup may remove it. A new PC
    pointed at the old PC's backup folder must delete none of them.

    A one-code file carries the public half of the signing key kept in this
    PC's Credential Manager. A file with its own code carries nothing of the
    kind, so only the names noted when they were written count."""
    kind = kind_of(path)
    if kind == "own":
        got = load().get("made_own")
        return Path(path).name in (got if isinstance(got, list) else [])
    rec = _code_record()
    if kind != "one" or rec is None:
        return False
    try:
        with open(path, "rb") as fh:
            head = fh.read(_HEAD_LEN)
    except OSError:
        return False
    at = _HEAD_LEN - CHECK_LEN - 32
    return head[at:at + 32].hex() == rec["sign_public"]


def note_own(name: str) -> None:
    """A file with its own code was written here."""
    try:
        if readable():
            got = load().get("made_own")
            got = got if isinstance(got, list) else []
            save({"made_own": [n for n in got if n != name][-499:] + [name]})
    except (OSError, B.BackupUnavailable):
        pass          # not noted only means it is never cleaned up


def story_places() -> list:
    """The extra places whose approval card said story recordings go there."""
    got = load().get("stories_to")
    return [p for p in (got if isinstance(got, list) else []) if p in PLACES]


def cover_stories(names) -> None:
    save({"stories_to": sorted(set(story_places()) | set(names))})


def _newest_days(rows: list) -> set:
    """The names to keep out of `rows` (newest first): one copy for each of the
    newest `KEEP_NEWEST` days, a whole one if the day has one, and every copy
    of the newest day, so pressing "Back up now" never pushes history out."""
    partial = set(load().get("incomplete") or [])
    days: dict = {}
    for row in rows:
        days.setdefault(time.localtime(row["at"])[:3], []).append(row["name"])
    kept: set = set()
    for i, names in enumerate(list(days.values())[:KEEP_NEWEST]):
        kept.update(names if i == 0 else
                    [next((n for n in names if n not in partial), names[0])])
    return kept


def retain(folder, keep_name: Optional[str] = None, *, now: Optional[float] = None,
           only: Optional[set] = None, incomplete_only: bool = False) -> int:
    """Cleanup of one-code files. Returns how many were removed.

    Kept: the newest five daily copies (`_newest_days`), the file just written,
    anything marked "keep this one", the only copy of the story folder, and
    anything that cannot be read. While data has vanished (`held`), nothing
    goes. Files with their own codes keep the old newest-`KEEP` rule. `only`
    limits it to names Atlas itself put there (an extra place);
    `incomplete_only` to backups that were missing something."""
    if not readable():
        return 0          # "keep this one" marks cannot be read: delete nothing
    if shrunk() or (key_lost() and not incomplete_only):
        # Data vanished: the older copies may be the only good ones. With a lost
        # key the newest copies are all partial, and only those may still age out.
        return 0
    now = time.time() if now is None else now
    rows = [r for r in B.list_backups(folder, now=now) if r["complete"]]
    if only is not None:
        rows = [r for r in rows if r["name"] in only]
    kinds = {r["name"]: kind_of(Path(folder) / r["name"]) for r in rows}
    mine = {r["name"] for r in rows if made_here(Path(folder) / r["name"])}
    ours = [r for r in rows if kinds[r["name"]] == "one" and r["name"] in mine]
    kept = set(kept_names()) | {keep_name}
    last_copy = next((r["name"] for r in B.list_backups(folder, now=now)
                      if B._stories_beside(folder, r["name"]).is_file()), None)
    kept.add(last_copy)
    kept.update(_newest_days(ours))
    partial = set(load().get("incomplete") or [])
    removed = 0
    for row in ours:
        if row["name"] in kept:
            continue
        if incomplete_only and row["name"] not in partial:
            continue
        removed += B._unlink_backup(folder, row["name"])
    if only is None and not incomplete_only:
        for row in [r for r in rows if kinds[r["name"]] == "own"
                    and r["name"] in mine][B.KEEP:]:
            if row["name"] not in kept:
                removed += B._unlink_backup(folder, row["name"])
    return removed


# ---------------------------------------------------------------------------
#   Data that vanished
# ---------------------------------------------------------------------------


def _counts(manifest: dict) -> dict:
    """What the next backup is compared with: the watched numbers only."""
    out = {}
    for name, tables in (manifest.get("databases") or {}).items():
        tables = tables if isinstance(tables, dict) else {}
        row = {t: int(tables.get(t) or 0) for t in WATCHED.get(name, ())}
        row["_total"] = sum(int(v or 0) for v in tables.values())
        out[name] = row
    out["notes"] = {"files": int(manifest.get("notes_files") or 0)}
    stories = manifest.get("stories")
    if isinstance(stories, dict) and "files" in stories:
        out["stories"] = {"files": int(stories.get("files") or 0)}
    return out


def _lost(had: int, now: int) -> bool:
    return (had >= 5 and now * 5 < had) or (had >= 10 and now * 2 < had)


def _rows(row: dict) -> dict:
    """The numbers that matter in one entry: its watched tables."""
    return {t: int(v or 0) for t, v in row.items() if t != "_total"}


def _vanished(before: dict, now: dict, left_out: set) -> list:
    lost = []
    for name, row in before.items():
        if name in left_out or not isinstance(row, dict):
            continue                  # "could not be read" is said on its own
        got = now.get(name)
        if name == "stories":
            # Absent means not copied this time (a phone's run), not gone.
            if got is not None and row.get("files", 0) > 0 and got["files"] * 2 < row["files"]:
                lost.append(name)
            continue
        if got is None:
            if row.get("_total", 0) > 0:
                lost.append(name)
            continue
        if any(_lost(had, int(got.get(t) or 0)) for t, had in _rows(row).items()):
            lost.append(name)
    return lost


def _back(row: dict, got: Optional[dict]) -> bool:
    """Whether what vanished is there again: nine tenths of it, not a trickle."""
    if got is None:
        return False
    had = _rows(row) or {"_total": row.get("_total", 0)}
    return all(int(got.get(t) or 0) * 10 >= n * 9 for t, n in had.items())


def shrunk() -> bool:
    """Data vanished and the owner has not said he removed it."""
    return isinstance(load().get("shrunk"), dict)


def key_lost() -> list:
    """The stores nothing on this PC opens any more, and the settings files that
    are damaged, until they are back or the owner lets them go (2027-01-01)."""
    got = load().get("key_lost")
    return [str(n) for n in got] if isinstance(got, list) else []


def let_go() -> list:
    """What the owner said to stop waiting for (`accept_loss`). A name leaves
    the list when a backup has that thing again, so a later loss is told anew."""
    got = load().get("let_go")
    return [str(n) for n in got] if isinstance(got, list) else []


def unsettled(manifest) -> dict:
    """The manifest without what the owner has let go of."""
    out, gone = dict(manifest or {}), set(let_go())
    if gone:
        for field in ("excluded_dbs", "damaged_settings"):
            out[field] = [e for e in out.get(field) or [] if B._entry_name(e) not in gone]
    return out


def held() -> bool:
    """Data vanished, or the key to it did: delete no old backup, because an
    older one may be the only good one."""
    return shrunk() or bool(key_lost())


def key_lost_words() -> str:
    lost = key_lost()
    if not lost:
        return ""
    files = [n for n in lost if n.endswith(".json")]
    names = [WATCH_WORDS.get(n, n) for n in lost if n not in files]
    out = []
    if names:
        out.append(f"The key that opens {B._name_list(names)} is missing from this PC or was "
                   "replaced, so new backups leave that out, and Atlas has stopped removing old "
                   "backups. An older backup may hold the right key: restore one made before "
                   "this started.")
    if files:
        one = len(files) == 1
        out.append(f"The settings {'file' if one else 'files'} {B._name_list(files)} "
                   f"{'is' if one else 'are'} damaged, so new backups leave "
                   f"{'it' if one else 'them'} out, and Atlas has stopped removing old backups. "
                   "An older backup may hold a good copy: restore one made before this started.")
    out.append("If you have no such backup, or do not need it, press \"I know, let it go\" "
               "on the PC.")
    return " ".join(out)


def shrunk_words() -> str:
    got = load().get("shrunk")
    if not isinstance(got, dict):
        return ""
    return B._name_list([WATCH_WORDS.get(n, n) for n in got.get("what") or []])


def shrunk_warning() -> str:
    return (f"Much less is there than before in {shrunk_words()}, so Atlas has stopped "
            "removing old backups. If you meant to remove it, or restored an older "
            "backup, press \"I meant to remove it\" on the PC. If not, restore a "
            "backup.") if shrunk() else ""


def watch(manifest: dict) -> None:
    """Called with every archive's manifest before any old copy is removed."""
    if not readable():
        return
    st = load()
    before = st.get("baseline") if isinstance(st.get("baseline"), dict) else {}
    now = _counts(manifest)
    left_out = {str(e).split(" (", 1)[0] for e in manifest.get("excluded_dbs") or []}
    was = st.get("shrunk") if isinstance(st.get("shrunk"), dict) else {}
    # A store whose key is gone holds every old copy until a backup has it again,
    # or its file is gone too (that is "vanished", below).
    # A store that could not be read this time is neither back nor gone.
    unread = left_out | {B._entry_name(e) for e in manifest.get("excluded_settings") or []}
    trouble = B.key_trouble(manifest)
    trouble += [n for n in key_lost() if n in unread and n not in trouble]
    settled = [n for n in let_go() if n in trouble or n in unread]
    gone = [n for n in trouble if n not in settled]
    new = [n for n in gone if n not in key_lost()]
    if gone != key_lost() or settled != let_go():
        save({"key_lost": gone, "let_go": settled})
    if new:
        _notice("Atlas can no longer open some of your data, so it has stopped removing old "
                "backups. Open Settings, Backups on your PC.")
    lost = _vanished(before, now, left_out)
    # Once held, it takes what vanished coming back (or the owner) to let go.
    lost += [n for n in was.get("what") or []
             if n not in lost and isinstance(before.get(n), dict)
             and not _back(before[n], now.get(n))]
    if lost:
        save({"shrunk": {"what": lost, "now": now, "at": time.time()}})
        if not was:
            _notice("Some of your data is much smaller than before, so Atlas has stopped "
                    "removing old backups. Open Settings, Backups on your PC.")
    else:
        # What could not be read this time keeps its old numbers.
        for name, row in before.items():
            if name in left_out or name not in now and name == "stories":
                now[name] = row
        save({"baseline": now, "shrunk": None})


def accept_shrink() -> None:
    """The owner removed it on purpose: only what he was told about moves."""
    got = load().get("shrunk")
    if not isinstance(got, dict):
        return
    base = dict(load().get("baseline") or {})
    now = got.get("now") or {}
    for name in got.get("what") or []:
        if name in now:
            base[name] = now[name]
        else:
            base.pop(name, None)
    save({"baseline": base, "shrunk": None})


def accept_loss(names) -> bool:
    """The owner knows these cannot be opened here and lets them go: old backups
    are removed as usual again. Only names he was shown; nothing else changes,
    and the locked or damaged file itself is not touched."""
    now = key_lost()
    gone = [n for n in now if n in names]
    if not gone:
        return False
    save({"key_lost": [n for n in now if n not in gone], "let_go": let_go() + gone})
    left = load().get("last_missing")
    if isinstance(left, dict):
        save({"last_warning": "; and ".join(B.manifest_warnings(unsettled(left)))})
    B._audit("backup.loss_accepted", {"count": len(gone)})
    return True


def note_made(at: float) -> None:
    """A good backup was written, however it was asked for."""
    if readable() and ready():
        save({"last_ok_at": at, "last_error": "", "told_failed": False})


def _notice(words: str) -> None:
    """A plain notification on the PC and the phone. Never raises."""
    try:
        import jarvis_schedule as S
        sched = S.get()
        sched.add_at(S.NOTICE_KIND, sched.now() + 2.0, words, source="atlas")
    except Exception as exc:                                       # noqa: BLE001
        B._audit("backup.notice_failed", {"why": type(exc).__name__})


# ---------------------------------------------------------------------------
#   Checking the code
# ---------------------------------------------------------------------------


def code_check_due(now: Optional[float] = None) -> bool:
    rec = _code_record()
    if rec is None or "code_check" in hidden():
        return False
    now = time.time() if now is None else now
    last = max(_past(rec.get("since"), now) or 0, _past(load().get("code_checked_at"), now) or 0)
    return now - last >= CODE_CHECK_EVERY_S


def request_check_code(body, *, here: bool) -> tuple:
    """POST /api/backup/code/check {"code"}: opens the newest backup made with
    the code now set, in memory, and writes nothing back. PC only. The code is
    never kept or logged."""
    if not here:
        return 403, {"ok": False, "error": B.PC_ONLY, "pc_only": True}
    code = body.get("code") if isinstance(body, dict) else None
    if not isinstance(code, str) or not code.strip():
        return 400, {"ok": False, "error": "Type your recovery code."}
    rec = _code_record()
    if rec is None:
        return 409, {"ok": False, "error": NO_CODE}
    folder = B._load_settings()["folder"]
    if not folder:
        return 409, {"ok": False, "error": B.NO_FOLDER}
    salt = bytes.fromhex(rec["salt"])
    for row in B.list_backups(folder):
        path = Path(folder) / row["name"]
        if not row["complete"] or kind_of(path) != "one":
            continue
        try:
            blob = path.read_bytes()
            if _parse(blob)["salt"] != salt:
                continue              # made with an earlier code
            data = unlock_bytes(blob, code)
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if zf.testzip() is not None:
                    raise zipfile.BadZipFile("a file inside is damaged")
        except B.WrongCode as exc:
            return 400, {"ok": False, "error": str(exc), "wrong_code": True}
        except (OSError, zipfile.BadZipFile) as exc:
            return 500, {"ok": False, "error": "Atlas could not read your newest backup "
                                               f"({type(exc).__name__}). Make a new one."}
        save({"code_checked_at": time.time()})
        B._audit("backup.code_checked", {"ok": True})
        return 200, {"ok": True, "message": "That code opens your newest backup, and every "
                                            "file in it reads back."}
    return 409, {"ok": False, "error": "There is no backup made with your code yet. Press "
                                       "Back up now first."}


# ---------------------------------------------------------------------------
#   Extra places
# ---------------------------------------------------------------------------

_UNC = re.compile(r"^\\\\([^\\/?*:\"<>|]+)\\([^\\/?*:\"<>|]+)(\\.*)?$")


def _private_host(host: str) -> bool:
    """True for a name or address that only exists on Tailscale or Meshnet."""
    h = host.strip().lower().rstrip(".")
    if h.endswith(".ts.net") or h.endswith(".nord"):
        return True
    try:
        return ipaddress.ip_address(h) in ipaddress.ip_network("100.64.0.0/10")
    except ValueError:
        return False


def check_place(place: str, path) -> str:
    """The folder as it will be kept, or ValueError with a sentence."""
    if place == "second_pc":
        raw = str(path or "").strip().replace("/", "\\")
        m = _UNC.match(raw)
        if m is None or ".." in raw:
            raise ValueError("give the other PC's shared folder like "
                             "\\\\my-pc.tail1234.ts.net\\backups")
        if not _private_host(m.group(1)):
            raise ValueError("that is not an address on your private network. Use the other "
                             "PC's Tailscale or Meshnet name or 100.x address.")
        if not os.path.isdir(raw):
            raise ValueError("Atlas cannot open that shared folder right now. Check the other "
                             "PC is on and the folder is shared.")
        return raw
    raw = str(path or "").strip()
    if place == "usb" and re.fullmatch(r"[A-Za-z]:[\\/]?", raw):
        # The stick itself was picked: use a folder on it, made on the yes.
        if raw[0].upper() == os.environ.get("SystemDrive", "C:")[:1].upper():
            raise ValueError("that is this PC's own drive, not a USB stick")
        if not os.path.isdir(raw[0] + ":\\"):
            raise ValueError("there is no drive with that letter right now")
        if _network_drive(raw[0] + ":\\"):
            raise ValueError("that is a network drive. For another computer, choose Second PC.")
        return raw[0].upper() + ":\\Atlas backups"
    real = B.check_folder(path)
    if _network_drive(real):
        raise ValueError("that is a network drive. For another computer, choose Second PC.")
    return real


def _network_drive(path: str) -> bool:
    if os.name != "nt" or not re.match(r"[A-Za-z]:", path):
        return False
    try:
        import ctypes
        return ctypes.windll.kernel32.GetDriveTypeW(path[:2] + "\\") == 4     # DRIVE_REMOTE
    except Exception:                                                        # noqa: BLE001
        return False


def copied_names(place: str) -> list:
    """The files Atlas itself put in this place's CURRENT folder."""
    where = load().get("copied_path")
    if isinstance(where, dict) and place in where and where[place] != places().get(place):
        return []
    got = load().get("copied")
    got = got.get(place) if isinstance(got, dict) else None
    return [n for n in (got if isinstance(got, list) else []) if isinstance(n, str)]


def mirror(folder: Optional[str] = None) -> dict:
    """Copies the newest backup to every extra place that lacks it, checks it by
    its contents, then tidies only the copies Atlas itself put there, by the same
    rule. The story copy goes along only to a place whose approval said so.
    Returns {place: "ok" | a reason}."""
    with _MIRROR_LOCK:
        folder = folder or B._load_settings()["folder"]
        out: dict = {}
        if not folder or not readable():
            return out
        # Only files the everyday code opens: a restore's safety copy has its own
        # one-time code and stays in the main folder.
        rows = [r for r in B.list_backups(folder)
                if r["complete"] and kind_of(Path(folder) / r["name"]) == "one"
                and made_here(Path(folder) / r["name"])]
        if not rows:
            return out
        name = rows[0]["name"]
        src = Path(folder) / name
        hide = set(hidden())
        whole = name not in (load().get("incomplete") or [])
        seen = load().get("verified")
        seen = dict(seen) if isinstance(seen, dict) else {}
        copied = load().get("copied")
        copied = dict(copied) if isinstance(copied, dict) else {}
        for place, path in places().items():
            if place in hide:
                continue
            try:
                dest_dir = Path(path)
                if not dest_dir.is_dir():
                    out[place] = "not there right now"
                    continue
                if _same(dest_dir, folder):
                    out[place] = "it is the backup folder itself"
                    continue
                dest = dest_dir / name
                st = dest.stat() if dest.is_file() else None
                checked = st is not None and seen.get(place) == [name, st.st_size, st.st_mtime_ns]
                if not checked:
                    want = _digest(src)
                    mine = copied_names(place)
                    if st is None or _digest(dest) != want:
                        for old in dest_dir.glob(".jarvis-backup-*.tmp"):
                            old.unlink()          # left by a copy that was cut off
                        tmp = dest_dir / f".{name}.{uuid.uuid4().hex[:8]}.tmp"
                        try:
                            shutil.copyfile(src, tmp)
                            if _digest(tmp) != want:
                                raise OSError("the copy did not match")
                            os.replace(tmp, dest)
                        finally:
                            if tmp.exists():
                                tmp.unlink()
                        if name not in mine:
                            mine.append(name)
                        copied[place] = mine
                    st = dest.stat()
                    seen[place] = [name, st.st_size, st.st_mtime_ns]
                    stored = load().get("copied_path")
                    stored = dict(stored) if isinstance(stored, dict) else {}
                    stored[place] = path
                    save({"copied": copied, "copied_path": stored})
                if B.stories_on() and place in story_places():
                    _mirror_stories(folder, dest_dir, rows, seen, place)
                _purge_due(place, dest_dir, name)
                retain(dest_dir, name, only=set(copied_names(place)),
                       incomplete_only=not whole)
                left = [n for n in copied_names(place) if (dest_dir / n).is_file()]
                copied[place] = left
                out[place] = "ok"
            except OSError as exc:
                out[place] = f"could not copy ({type(exc).__name__})"
        save({"mirrors": out, "verified": seen, "copied": copied})
        return out


def _mirror_stories(folder, dest_dir: Path, rows: list, seen: dict, place: str) -> None:
    """The newest story copy, beside its backup, in one extra place."""
    name = next((r["name"] for r in rows
                 if B._stories_beside(folder, r["name"]).is_file()), None)
    if name is None or name not in copied_names(place) or not (dest_dir / name).is_file():
        return
    src = B._stories_beside(folder, name)
    dest = B._stories_beside(dest_dir, name)
    key = place + ".stories"
    st = dest.stat() if dest.is_file() else None
    if st is None or seen.get(key) != [name, st.st_size, st.st_mtime_ns]:
        want = _digest(src)
        if st is None or _digest(dest) != want:
            tmp = dest_dir / f".jarvis-backup-stories.{uuid.uuid4().hex[:8]}.tmp"
            try:
                shutil.copyfile(src, tmp)
                if _digest(tmp) != want:
                    raise OSError("the copy did not match")
                os.replace(tmp, dest)
            finally:
                if tmp.exists():
                    tmp.unlink()
        st = dest.stat()
        seen[key] = [name, st.st_size, st.st_mtime_ns]
    if not held():
        B._retain_stories(dest_dir, only=set(copied_names(place)))


def _same(a, b) -> bool:
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def _overlaps(a, b) -> bool:
    """One folder is the other, or inside it."""
    x = os.path.normcase(os.path.abspath(str(a))).rstrip("\\/") + os.sep
    y = os.path.normcase(os.path.abspath(str(b))).rstrip("\\/") + os.sep
    return x.startswith(y) or y.startswith(x)


def _digest(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ---------------------------------------------------------------------------
#   Daily, only if changed
# ---------------------------------------------------------------------------


def fingerprint(zip_bytes: bytes) -> str:
    """What is in the archive, ignoring the parts that change on their own."""
    h = hashlib.sha256()
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for name in sorted(zf.namelist()):
            if name in NOISE:
                continue
            h.update(name.encode("utf-8", "surrogateescape") + b"\0")
            h.update(hashlib.sha256(zf.read(name)).digest())
    if B.stories_on():
        root = B._story_root()
        for path in (B._story_files(root) if root is not None else []):
            f = path[0] if isinstance(path, tuple) else path
            try:
                st = os.stat(f)
            except OSError:
                continue
            h.update(f"{f}|{st.st_size}|{int(st.st_mtime)}\n".encode("utf-8", "surrogateescape"))
    return h.hexdigest()


def run(reason: str = "auto", *, force: bool = False, copy_now: bool = True,
        leave_stories: str = "") -> dict:
    """Makes a backup if something changed (or `force`). Records the outcome.

    {"made": bool, "name": str, "message": str, "ok": bool}, and for a file
    made, "at" and "counts". The copies to the extra places are made before
    returning, unless `copy_now` is False (a press someone is waiting on: a
    dead network share must not hold up the answer)."""
    with _RUN_LOCK:
        now = time.time()
        folder = B._load_settings()["folder"]
        if not readable():
            return {"ok": False, "made": False, "name": "", "message": UNREADABLE}
        if not ready():
            return {"ok": False, "made": False, "name": "", "message": NO_CODE}
        if not folder:
            return {"ok": False, "made": False, "name": "", "message": B.NO_FOLDER}
        try:
            with B._W_LOCK:          # never while a restore is replacing files
                built = B.build_archive()
                fp = fingerprint(built[0])
                if not force and _unchanged(folder, fp):
                    save({"checked_at": now, "last_ok_at": now, "last_error": ""})
                    out = {"ok": True, "made": False, "name": load()["last_file"][0],
                           "message": "Nothing has changed since the last backup."}
                else:
                    made = B.backup_now(folder, one_code=True, prebuilt=built,
                                        leave_stories=leave_stories)
                    B._record_backup_outcome(True, name=made["name"], at=made["at"],
                                             counts=made["counts"])
                    missing = B.manifest_warnings(unsettled(made["counts"]))
                    partial = [n for n in (load().get("incomplete") or []) if n != made["name"]]
                    if missing:
                        partial.append(made["name"])
                        # Older complete copies stay; only older partial ones age out.
                        retain(folder, made["name"], incomplete_only=True)
                    path = Path(folder) / made["name"]
                    story_missed = bool(leave_stories and B.stories_on())
                    save({"checked_at": now, "last_ok_at": now, "last_error": "",
                          # A run that left the stories out must not stop the next
                          # daily run from copying them.
                          "fingerprint": None if story_missed else fp,
                          "last_file": [made["name"], path.stat().st_size, _digest(path)],
                          "incomplete": partial[-200:],
                          "last_missing": {k: made["counts"].get(k) or [] for k in
                                           ("excluded_dbs", "damaged_settings",
                                            "excluded_addons")},
                          "last_warning": "; and ".join(missing)})
                    B._audit("backup.made", {"ok": True, "reason": reason})
                    out = {"ok": True, "made": True, "name": made["name"], "at": made["at"],
                           "counts": made["counts"],
                           "message": B.backup_message(made["counts"], one_code=True)}
        except Exception as exc:                                       # noqa: BLE001
            words = str(exc) if isinstance(exc, (B.BackupUnavailable, ValueError)) else (
                f"the backup could not be written ({type(exc).__name__})")
            tell = reason == "auto" and not load().get("told_failed")
            if tell:
                _notice("Atlas could not back up. Open Settings, Backups on your PC to see "
                        "why.")
            try:
                save({"failed_at": now, "last_error": words,
                      **({"told_failed": True} if tell else {})})
            except (OSError, B.BackupUnavailable):
                pass
            B._record_backup_outcome(False, error=words)
            return {"ok": False, "made": False, "name": "", "message": words}
    if copy_now:
        mirror(folder)
    else:
        B._spawn(lambda: mirror(folder))
    return out


def _unchanged(folder, fp: str) -> bool:
    """The contents match AND the file they went into is still there, whole."""
    st = load()
    last = st.get("last_file")
    if st.get("fingerprint") != fp or not (isinstance(last, list) and len(last) == 3):
        return False
    path = Path(folder) / str(last[0])
    try:
        return path.stat().st_size == last[1] and _digest(path) == last[2]
    except OSError:
        return False


def _past(value, now: float) -> Optional[float]:
    """A stored time, or None when missing or in the future (a clock that was
    wrong once must not stop backups for a year)."""
    if isinstance(value, (int, float)) and value <= now + B.FUTURE_SLACK_S:
        return float(value)
    return None


def due(now: Optional[float] = None) -> bool:
    now = time.time() if now is None else now
    st = load()
    last, failed = _past(st.get("checked_at"), now), _past(st.get("failed_at"), now)
    if failed is not None and (last is None or failed > last):
        return now - failed >= RETRY_AFTER_S      # a failure is retried the same day
    return last is None or now - last >= CHECK_EVERY_S


#: A second press from a phone this soon after the last one makes no new file.
PHONE_AGAIN_S = 600


def phone_backup() -> dict:
    """A backup asked for from a phone. The story folder is left out (copying it
    can take longer than a phone waits), and pressing again and again does not
    pile up files."""
    st = load()
    last = st.get("last_file")
    asked = _past(st.get("asked_at"), time.time())
    folder = B._load_settings()["folder"]
    if (asked is not None and time.time() - asked < PHONE_AGAIN_S and last and folder
            and (Path(folder) / str(last[0])).is_file()):
        return {"ok": True, "made": False, "name": last[0],
                "message": "Atlas made a backup a few minutes ago."}
    out = run("asked", force=True, copy_now=False, leave_stories=B.STORIES_PHONE)
    if out["ok"]:
        save({"asked_at": time.time()})
    return out


def tick(now: Optional[float] = None) -> Optional[dict]:
    """One turn of the thread: a backup if one is due, else catch up copies."""
    if not ready():
        return None
    if auto_on() and due(now):
        return run("auto")
    _tell_if_old(time.time() if now is None else now)
    if places():
        mirror()
    return None


def _last_good() -> float:
    """When Atlas last had a good backup: a run that checked, or the newest file."""
    last = _past(load().get("last_ok_at"), time.time()) or 0.0
    folder = B._load_settings()["folder"]
    try:
        rows = [r for r in B.list_backups(folder) if r["complete"]] if folder else []
    except OSError:
        rows = []
    return max(last, rows[0]["at"] if rows else 0.0)


def _tell_if_old(now: float) -> None:
    """One notice for each good backup that has gone stale."""
    if not auto_on():
        return
    good = _last_good()
    if good and now - good > WARN_AFTER_S and load().get("told_old") != good:
        _notice("Your last good backup is more than 3 days old. Open Settings, Backups on "
                "your PC.")
        save({"told_old": good})


def briefing_lines() -> list:
    """What the briefing says about backups: nothing when all is well."""
    if not B._load_settings()["folder"]:
        return []
    out = []
    warning = view()["warning"]
    if warning:
        out.append(warning)
    if code_check_due():
        out.append("It has been three months: type your recovery code in Settings, Backups "
                   "to check a backup opens.")
    return out


def _loop(stop: threading.Event) -> None:
    while not stop.wait(TICK_S):
        try:
            B.clean_temp_leftovers()
            tick()
        except Exception as exc:                                       # noqa: BLE001
            B._audit("backup.auto.error", {"why": type(exc).__name__})


_THREAD: Optional[threading.Thread] = None
_STOP = threading.Event()


def start() -> None:
    global _THREAD
    if _THREAD is None or not _THREAD.is_alive():
        _STOP.clear()
        _THREAD = threading.Thread(target=_loop, args=(_STOP,), name="atlas-backup",
                                   daemon=True)
        _THREAD.start()


def before_update() -> Optional[str]:
    """Called just before Atlas updates itself. None to go on; a sentence to
    stop, because the owner asked to be able to go back."""
    if not readable():
        return f"{UNREADABLE} It did not update."
    if not before_update_on():
        return None
    # The main file is what the owner goes back to; a slow copy to a USB stick or
    # another PC must not hold the update up (it is caught up after).
    out = run("before_update", force=True, copy_now=False)
    if out["ok"]:
        return None
    return ("Atlas could not make the backup you asked for before every update, so it did not "
            f"update: {out['message']}")


# ---------------------------------------------------------------------------
#   What the apps show
# ---------------------------------------------------------------------------


def view(*, here: bool = False) -> dict:
    """The one-code half of Backups. From anywhere but this PC: no paths."""
    st = load()
    hide = hidden()
    last_ok = st.get("last_ok_at")
    good = _last_good()
    # By hand, a week; by itself, three days.
    old = bool(good) and time.time() - good > (WARN_AFTER_S if auto_on() else 7 * 24 * 3600)
    mirrors = st.get("mirrors") if isinstance(st.get("mirrors"), dict) else {}
    failed = [PLACE_WORDS[p] for p, v in mirrors.items() if v != "ok" and p in places()]
    warning = ""
    if not readable():
        warning = UNREADABLE
    elif held():
        # Two different things, each with its own button: both are said.
        warning = " ".join(w for w in (key_lost_words(), shrunk_warning()) if w)
    elif st.get("last_error"):
        warning = f"The last backup failed: {st['last_error']}"
    elif st.get("last_warning"):
        warning = f"The last backup is missing something: {st['last_warning']}."
    elif old:
        warning = "Your last good backup is more than 3 days old."
    elif failed:
        warning = f"The backup was not copied to {B._name_list(failed)}."
    out = {"one_code": ready(), "auto": auto_on(), "before_update": before_update_on(),
           "keep_newest": KEEP_NEWEST, "data_shrunk": shrunk(),
           # The PC page puts each button under its own one of these.
           "shrunk_warning": shrunk_warning(), "lost": key_lost(),
           "lost_warning": key_lost_words(),
           "code_check_due": code_check_due(), "code_checked_at": st.get("code_checked_at"),
           "hidden": hide, "checked_at": st.get("checked_at"),
           "last_ok_at": last_ok, "warning": warning,
           "places": {p: {"set": p in places(), "hidden": p in hide,
                          "status": mirrors.get(p, ""),
                           "stories": p in story_places()} for p in PLACES}}
    if here:
        for p, path in places().items():
            out["places"][p]["path"] = path
        out["kept"] = kept_names()
        with _LOCK:
            out["card_waiting"] = _CARD.get("what")
            out["last_card"] = dict(_LAST_CARD) or None
    return out


# ---------------------------------------------------------------------------
#   Cards
# ---------------------------------------------------------------------------


def _withdraw(what: str) -> None:
    with _LOCK:
        if _CARD.get("what") == what:
            _WITHDRAWN.add(_CARD["id"])


def _raise_card(what: str, text: str, detail: dict, apply: Callable[[], None], *,
                gate: Optional[Callable] = None, tier_of: Optional[Callable] = None,
                spawn: Optional[Callable] = None) -> tuple:
    """ONE approval card, then `apply` - only on a person's yes at tier ask."""
    gate = gate or B._gate
    tier_of = tier_of or B._tier
    spawn = spawn or B._spawn
    if tier_of(CARD_ACTION) != "ask":
        return 503, {"ok": False, "error": f"{CARD_ACTION} must be 'ask' in "
                                           "jarvis-framework.toml for this."}
    with _LOCK:
        if _CARD:
            return 409, {"ok": False, "error": "A backup card is already waiting - answer it "
                                               "first."}
        pid = uuid.uuid4().hex
        _CARD.update(id=pid, what=what)
        _WITHDRAWN.clear()

    def decide() -> None:
        outcome, why = "refused", ""
        try:
            v = gate(CARD_ACTION, dict(detail, text=text, leaves_this_pc=False), text)
            if (getattr(v, "tier", None) == "ask" and tier_of(CARD_ACTION) == "ask"
                    and B._person_said_yes(v)):
                with _LOCK:
                    withdrawn = pid in _WITHDRAWN
                    if not withdrawn:
                        apply()
                outcome = "withdrawn" if withdrawn else "approved"
            else:
                got = getattr(v, "outcome", None)
                outcome = got if got in ("denied", "timed_out") else "refused"
        except Exception as exc:                                       # noqa: BLE001
            outcome, why = "failed", type(exc).__name__
        finally:
            with _LOCK:
                _CARD.clear()
                _LAST_CARD.clear()
                _LAST_CARD.update(what=what, outcome=outcome, why=why, at=time.time())

    try:
        spawn(decide)
    except Exception:
        with _LOCK:
            _CARD.clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True,
                 "message": "Waiting for your approval. Nothing changes unless you approve."}


AUTO_CARD = (
    "Atlas wants to back up by itself, every day, without asking again.\n\n"
    "If you say yes: once a day (and after a missed day when Atlas starts), if anything "
    "changed, Atlas writes one locked backup into your backup folder and copies it to the "
    "extra places you turned on. It keeps the newest five, and any you marked to keep. It stays on until you turn it off in Settings, Backups - turning it off needs "
    "no card.\n\n"
    "It opens nothing and sends nothing by itself. Only your recovery code opens a backup.\n\n"
    "If you say no: nothing changes."
)


def request_auto(body, *, here: bool, **seams) -> tuple:
    on = body.get("on") if isinstance(body, dict) else None
    if not isinstance(on, bool):
        return 400, {"ok": False, "error": 'need {"on": true or false}'}
    if not on:
        _withdraw("automatic backups")
        save({"auto": False})
        B._audit("backup.auto.off", {})
        return 200, {"ok": True, "auto": False, "message": "Automatic backups are off."}
    if not here:
        return 403, {"ok": False, "error": B.PC_ONLY, "pc_only": True}
    if not ready():
        return 409, {"ok": False, "error": NO_CODE}
    if not B._load_settings()["folder"]:
        return 409, {"ok": False, "error": B.NO_FOLDER}
    if auto_on():
        return 200, {"ok": True, "auto": True, "message": "Automatic backups are already on."}

    def turn_on() -> None:
        save({"auto": True, "checked_at": None, "failed_at": None, "last_error": ""})
        B._audit("backup.auto.on", {})
        B._spawn(lambda: run("auto"))

    return _raise_card("automatic backups", AUTO_CARD,
                       {"what": "back up every day by itself", "setting": "automatic backups",
                        "to": "on"}, turn_on, **seams)


def request_new_code(body=None, *, here: bool) -> tuple:
    """Step 1: a fresh code, shown once, held in memory until typed back."""
    if not here:
        return 403, {"ok": False, "error": B.PC_ONLY, "pc_only": True}
    if Ed25519PrivateKey is None:
        return 503, {"ok": False, "error": NO_CRYPTO}
    code = B.generate_code()
    with _LOCK:
        _PENDING_CODE.clear()
        _PENDING_CODE.update(code=code, at=time.time())
    return 200, {"ok": True, "recovery_code": code, "replacing": ready(),
                 "message": "Write this down, then type it back. " + B.LOST_CODE}


def request_confirm_code(body, *, here: bool, sign_key: Optional[Callable] = None,
                         **seams) -> tuple:
    """Step 2: the code typed back. Replacing a code takes a card."""
    if not here:
        return 403, {"ok": False, "error": B.PC_ONLY, "pc_only": True}
    typed = body.get("code") if isinstance(body, dict) else None
    with _LOCK:
        pending = dict(_PENDING_CODE)
    if not pending or time.time() - pending["at"] > B.PENDING_TTL_S:
        return 409, {"ok": False, "error": "That code expired. Start again."}
    if not isinstance(typed, str) or B._clean_code(typed) != B._clean_code(pending["code"]):
        return 400, {"ok": False, "error": "That is not the code just shown. Check it and type "
                                           "it again."}
    try:
        record = make_record(pending["code"], sign_key=sign_key)
    except B.BackupUnavailable as exc:
        return 503, {"ok": False, "error": str(exc)}

    def keep_it() -> None:
        save({"code": record, "fingerprint": None, "checked_at": None, "failed_at": None,
              "last_error": ""})
        with _LOCK:
            _PENDING_CODE.clear()
        B._audit("backup.code.set", {})

    if not ready():
        keep_it()
        return 200, {"ok": True, "message": "Your recovery code is set. Every backup from now on "
                                            "opens with it."}
    return _raise_card(
        "replace the recovery code",
        "Atlas wants to use a NEW recovery code for backups made from now on.\n\n"
        "Backups made before still open only with the code they were made with.\n\n"
        "If you say no: nothing changes.",
        {"what": "replace the backup recovery code", "setting": "recovery code"}, keep_it,
        **seams)


def request_place(body, *, here: bool, **seams) -> tuple:
    """{"place": "usb", "path": "E:\\\\"} sets (one card); "" removes (no card)."""
    if not here:
        return 403, {"ok": False, "error": B.PC_ONLY, "pc_only": True}
    place = body.get("place") if isinstance(body, dict) else None
    path = body.get("path") if isinstance(body, dict) else None
    if place not in PLACES or not isinstance(path, str):
        return 400, {"ok": False, "error": 'need {"place": "cloud"|"usb"|"second_pc", "path": ""}'}
    current = places()
    if not path.strip():
        _withdraw(f"copy backups to {PLACE_WORDS[place]}")
        current.pop(place, None)
        save({"places": current, "stories_to": [p for p in story_places() if p != place]})
        return 200, {"ok": True, "message": f"Atlas no longer copies to {PLACE_WORDS[place]}. "
                                            "The copies already there stay."}
    try:
        real = check_place(place, path)
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}
    main = B._load_settings()["folder"]
    others = [v for k, v in current.items() if k != place] + ([main] if main else [])
    if any(_overlaps(real, o) for o in others):
        return 400, {"ok": False, "error": "Atlas already copies backups to that folder, or "
                                           "one inside it. A second copy there protects "
                                           "nothing."}

    def add() -> None:
        if place == "usb":
            os.makedirs(real, exist_ok=True)
        got = places()
        got[place] = real
        changes = {"places": got, "hidden": [h for h in hidden() if h != place]}
        stored = load().get("copied_path")
        if isinstance(stored, dict) and stored.get(place) not in (None, real):
            # A different folder: nothing in it was put there by Atlas.
            for key in ("copied", "verified", "purge", "copied_path"):
                old = load().get(key)
                if isinstance(old, dict):
                    changes[key] = {k: v for k, v in old.items() if k != place}
        changes["stories_to"] = sorted(set(story_places()) | {place})
        save(changes)
        B._spawn(lambda: mirror())

    where = ("another computer on your private network" if place == "second_pc"
             else "a folder on this PC")
    return _raise_card(
        f"copy backups to {PLACE_WORDS[place]}",
        f"Atlas wants to copy each backup to {PLACE_WORDS[place]}, {where}:\n\n{real}\n\n"
        "Only the locked backup file goes there, and only your recovery code opens it. A cloud "
        "program that syncs that folder will upload it. If you also back up your story folders, "
        "their locked copy (your family's recordings) goes there too. Atlas keeps the newest five copies it made there and removes the older ones; it never "
        "touches other files.\n\nIf you say no: nothing changes.",
        {"what": f"copy backups to one more place", "setting": "backup place", "to": real}, add,
        **seams)


def request_options(body, *, here: bool) -> tuple:
    """No card: each only narrows what Atlas does, or changes which copies stay.
    {"hide": x} | {"show": x} | {"before_update": bool} | {"keep": name,
    "on": bool} | {"accept_shrink": true} | {"let_go": [names from `lost`]}. Hiding also turns the thing off."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "nothing to change"}
    if "hide" in body or "show" in body:
        hiding = "hide" in body
        what = body.get("hide" if hiding else "show")
        if what not in HIDEABLE:
            return 400, {"ok": False, "error": "that is not something that can be hidden"}
        now = [h for h in hidden() if h != what]
        changes: dict = {"hidden": now + [what] if hiding else now}
        off = ""
        if hiding and what == "before_update" and load().get("before_update") is True:
            changes["before_update"] = False
            off = " It is off now."
        elif hiding and what in places():
            got = places()
            got.pop(what)
            changes["places"] = got
            changes["stories_to"] = [p for p in story_places() if p != what]
            off = " It is off now; the copies already there stay."
        if hiding and what in PLACES:
            _withdraw(f"copy backups to {PLACE_WORDS[what]}")
        save(changes)
        if off and not here:
            _notice(f"From your phone, {PLACE_WORDS[what]} was hidden and switched off for "
                    "backups. If that was not you, set it up again in Settings, Backups on "
                    "your PC.")
        return 200, {"ok": True, "message": (f"Atlas will not show {PLACE_WORDS[what]} again."
                                             f"{off}" if hiding else
                                             f"{PLACE_WORDS[what][:1].upper()}{PLACE_WORDS[what][1:]} is shown "
                                             "again.")}
    if not here:
        return 403, {"ok": False, "error": B.PC_ONLY, "pc_only": True}
    if "before_update" in body:
        on = body["before_update"]
        if not isinstance(on, bool):
            return 400, {"ok": False, "error": "need true or false"}
        if on and not ready():
            return 409, {"ok": False, "error": NO_CODE}
        save({"before_update": on})
        return 200, {"ok": True, "message": "Atlas will back up before every update." if on
                     else "Atlas will not back up before updates."}
    if "keep" in body:
        name, on = body.get("keep"), body.get("on", True)
        folder = B._load_settings()["folder"]
        if not folder or not isinstance(name, str) or not any(
                r["name"] == name for r in B.list_backups(folder)):
            return 404, {"ok": False, "error": "That backup file could not be found."}
        got = [n for n in kept_names() if n != name]
        save({"keep": got + [name] if on else got})
        return 200, {"ok": True, "message": "That backup will be kept." if on
                     else "That backup follows the usual newest-five rule again."}
    if body.get("accept_shrink") is True:
        accept_shrink()
        return 200, {"ok": True, "message": "Atlas will remove old backups as usual again." if
                     not held() else "Noted. Something else is still holding the old backups."}
    if "let_go" in body:
        names = body["let_go"]
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            return 400, {"ok": False, "error": "need the names shown on the page"}
        if not accept_loss(names):
            return 409, {"ok": False, "error": "That has changed since the page was shown. "
                                               "Look at the warning again."}
        return 200, {"ok": True, "message": "Atlas will remove old backups as usual again." if
                     not held() else "Noted. Something else is still holding the old backups."}
    return 400, {"ok": False, "error": "nothing to change"}


AUTO_ROUTE = "/api/backup/auto"
CODE_NEW_ROUTE = "/api/backup/code"
CODE_CONFIRM_ROUTE = "/api/backup/code/confirm"
PLACE_ROUTE = "/api/backup/place"
OPTIONS_ROUTE = "/api/backup/options"
#: The PC app's own update button asks this before it touches anything.
BEFORE_UPDATE_ROUTE = "/api/backup/before-update"
CODE_CHECK_ROUTE = "/api/backup/code/check"
ROUTES = (AUTO_ROUTE, CODE_NEW_ROUTE, CODE_CONFIRM_ROUTE, PLACE_ROUTE, OPTIONS_ROUTE,
          BEFORE_UPDATE_ROUTE, CODE_CHECK_ROUTE)


def handle_post(route: str, body, *, here: bool) -> tuple:
    try:
        return _post(route, body, here=here)
    except StateUnreadable as exc:
        return 503, {"ok": False, "error": str(exc)}


def _post(route: str, body, *, here: bool) -> tuple:
    if route == BEFORE_UPDATE_ROUTE:
        if not here:
            return 403, {"ok": False, "error": B.PC_ONLY, "pc_only": True}
        stop = before_update()
        return (200, {"ok": True}) if stop is None else (503, {"ok": False, "error": stop})
    if route == CODE_CHECK_ROUTE:
        return request_check_code(body, here=here)
    if route == AUTO_ROUTE:
        return request_auto(body, here=here)
    if route == CODE_NEW_ROUTE:
        return request_new_code(body, here=here)
    if route == CODE_CONFIRM_ROUTE:
        return request_confirm_code(body, here=here)
    if route == PLACE_ROUTE:
        return request_place(body, here=here)
    if route == OPTIONS_ROUTE:
        return request_options(body, here=here)
    return 404, {"ok": False, "error": "Atlas does not have that."}


def _purge_due(place: str, dest_dir: Path, fresh: str) -> None:
    """A "delete older backups" that was asked while this place was away."""
    due_at = load().get("purge")
    if held() or fresh in (load().get("incomplete") or []) or not (isinstance(due_at, dict) and place in due_at):
        return
    kept = set(kept_names()) | {fresh}
    for name in copied_names(place):
        if name not in kept and (dest_dir / name).is_file():
            B._unlink_backup(dest_dir, name)
    save({"purge": {k: v for k, v in due_at.items() if k != place}})


def purge_places(keep: str) -> list:
    """"Delete older backups now": the copies Atlas made in the extra places go
    too, but only once the fresh backup is there. Returns the places that were
    away; they are cleaned when they come back."""
    if not places():
        return []
    pending = load().get("purge")
    pending = dict(pending) if isinstance(pending, dict) else {}
    for place in places():
        pending[place] = keep
    save({"purge": pending})
    got = mirror()                      # copies the fresh file, then cleans
    return [PLACE_WORDS[p] for p in places() if got.get(p) != "ok"]


def _reset_for_tests() -> None:
    with _LOCK:
        _PENDING_CODE.clear()
        _CARD.clear()
        _LAST_CARD.clear()
        _WITHDRAWN.clear()
    _KINDS.clear()
