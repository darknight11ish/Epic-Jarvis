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
  With one code set up, `.jbak` files made with it are kept for `keep_days`
  (14), the newest one always, and any the owner marked "keep this one".
  Older files made with their own codes keep the old newest-5 rule.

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

KEEP_DAYS = 14
KEEP_DAYS_MIN, KEEP_DAYS_MAX = 7, 90
#: "Only if changed" - but a look is due this often.
CHECK_EVERY_S = 24 * 3600
#: How often the thread wakes (so a USB drive plugged in is noticed soon).
TICK_S = 300
#: Say "your backup is old" after this long without a good check.
WARN_AFTER_S = 3 * 24 * 3600
#: Contents that change on their own and are not worth a new backup.
NOISE = ("manifest.json", "settings/speed.jsonl", "settings/bench.jsonl")

PLACES = ("cloud", "usb", "second_pc")
#: Everything a person can ask not to be shown.
HIDEABLE = ("cloud", "usb", "second_pc", "before_update")
PLACE_WORDS = {"cloud": "the cloud folder", "usb": "the USB drive",
               "second_pc": "the second PC", "before_update": "a backup before every update"}

CARD_ACTION = B.CARD_ACTION

NO_CODE = "Set up your recovery code first (Settings, Backups, on the PC)."
NO_CRYPTO = B.NO_CRYPTO
NO_KEY = ("Atlas could not use Windows Credential Manager, so it cannot sign backups. "
          "Nothing was set up.")

_LOCK = threading.RLock()
#: Only one write at a time, whoever asked (a press, the timer, an update).
_RUN_LOCK = threading.Lock()
_PENDING_CODE: dict = {}   # {"code", "at"} - memory only, 15 minutes
_CARD: dict = {}           # {"id", "what"} - one card at a time
_LAST_CARD: dict = {}


# ---------------------------------------------------------------------------
#   Settings
# ---------------------------------------------------------------------------


def state_path() -> Path:
    return B._config_dir() / STATE_FILE


def load() -> dict:
    try:
        raw = json.loads(state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    return raw if isinstance(raw, dict) else {}


def save(changes: dict) -> None:
    with _LOCK:
        data = load()
        data.update(changes)
        p = state_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + f".{uuid.uuid4().hex[:8]}.tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, p)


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


def keep_days() -> int:
    got = load().get("keep_days")
    if isinstance(got, int) and not isinstance(got, bool):
        return min(max(got, KEEP_DAYS_MIN), KEEP_DAYS_MAX)
    return KEEP_DAYS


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


def is_one_code_file(path) -> bool:
    try:
        with open(path, "rb") as fh:
            return fh.read(len(MAGIC2)) == MAGIC2
    except OSError:
        return False


def retain(folder, keep_name: Optional[str] = None, *, now: Optional[float] = None) -> int:
    """Time-based cleanup of one-code files. Returns how many were removed.

    Kept: the newest complete file, the file just written, anything the owner
    marked "keep this one", and everything made in the last `keep_days`. Files
    with their own codes (older backups, restore safety copies) are trimmed by
    the old newest-`KEEP` rule, never by age."""
    now = time.time() if now is None else now
    rows = [r for r in B.list_backups(folder, now=now) if r["complete"]]
    ours = [r for r in rows if is_one_code_file(Path(folder) / r["name"])]
    others = [r for r in rows if r not in ours]
    removed = 0
    kept = set(kept_names())
    newest = ours[0]["name"] if ours else None
    cutoff = now - keep_days() * 86400
    for row in ours:
        if row["name"] in (keep_name, newest) or row["name"] in kept or row["at"] >= cutoff:
            continue
        removed += B._unlink_backup(folder, row["name"])
    last_copy = next((r["name"] for r in rows
                      if B._stories_beside(folder, r["name"]).is_file()), None)
    for row in others[B.KEEP:]:
        if row["name"] not in (keep_name, last_copy) and row["name"] not in kept:
            removed += B._unlink_backup(folder, row["name"])
    return removed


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
    return B.check_folder(path)


def mirror(folder: Optional[str] = None) -> dict:
    """Copies the newest backup to every extra place that lacks it, then tidies
    that place by the same rule. Returns {place: "ok" | a plain reason}."""
    folder = folder or B._load_settings()["folder"]
    out: dict = {}
    if not folder:
        return out
    rows = [r for r in B.list_backups(folder) if r["complete"]]
    if not rows:
        return out
    name = rows[0]["name"]
    src = Path(folder) / name
    hide = set(hidden())
    for place, path in places().items():
        if place in hide:
            continue
        try:
            dest_dir = Path(path)
            if not dest_dir.is_dir():
                out[place] = "not there right now"
                continue
            dest = dest_dir / name
            if not dest.is_file() or dest.stat().st_size != src.stat().st_size:
                tmp = dest_dir / f".{name}.{uuid.uuid4().hex[:8]}.tmp"
                try:
                    shutil.copyfile(src, tmp)
                    if _digest(tmp) != _digest(src):
                        raise OSError("the copy did not match")
                    os.replace(tmp, dest)
                finally:
                    if tmp.exists():
                        tmp.unlink()
            if is_one_code_file(dest):
                retain(dest_dir, name)
            out[place] = "ok"
        except OSError as exc:
            out[place] = f"could not copy ({type(exc).__name__})"
    save({"mirrors": out})
    return out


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


def run(reason: str = "auto", *, force: bool = False) -> dict:
    """Makes a backup if something changed (or `force`). Records the outcome.

    {"made": bool, "name": str, "message": str, "ok": bool}"""
    with _RUN_LOCK:
        now = time.time()
        folder = B._load_settings()["folder"]
        if not ready():
            return {"ok": False, "made": False, "name": "", "message": NO_CODE}
        if not folder:
            return {"ok": False, "made": False, "name": "", "message": B.NO_FOLDER}
        try:
            built = B.build_archive()
            fp = fingerprint(built[0])
            have = [r for r in B.list_backups(folder) if r["complete"]
                    and is_one_code_file(Path(folder) / r["name"])]
            if not force and have and load().get("fingerprint") == fp:
                save({"checked_at": now, "last_ok_at": now, "last_error": ""})
                out = {"ok": True, "made": False, "name": have[0]["name"],
                       "message": "Nothing has changed since the last backup."}
            else:
                made = B.backup_now(folder, one_code=True, prebuilt=built)
                B._record_backup_outcome(True, name=made["name"], at=made["at"],
                                         counts=made["counts"])
                save({"checked_at": now, "last_ok_at": now, "last_error": "", "fingerprint": fp})
                B._audit("backup.made", {"ok": True, "reason": reason})
                out = {"ok": True, "made": True, "name": made["name"],
                       "message": B.backup_message(made["counts"], one_code=True)}
        except Exception as exc:                                       # noqa: BLE001
            words = str(exc) if isinstance(exc, (B.BackupUnavailable, ValueError)) else (
                f"the backup could not be written ({type(exc).__name__})")
            save({"checked_at": now, "last_error": words})
            B._record_backup_outcome(False, error=words)
            return {"ok": False, "made": False, "name": "", "message": words}
    mirror(folder)
    return out


def due(now: Optional[float] = None) -> bool:
    now = time.time() if now is None else now
    last = load().get("checked_at")
    return not isinstance(last, (int, float)) or now - last >= CHECK_EVERY_S


def tick(now: Optional[float] = None) -> Optional[dict]:
    """One turn of the thread: a backup if one is due, else catch up copies."""
    if not ready():
        return None
    if auto_on() and due(now):
        return run("auto")
    if places():
        mirror()
    return None


def _loop(stop: threading.Event) -> None:
    while not stop.wait(TICK_S):
        try:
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
    if not before_update_on():
        return None
    out = run("before_update", force=True)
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
    old = isinstance(last_ok, (int, float)) and time.time() - last_ok > WARN_AFTER_S
    mirrors = st.get("mirrors") if isinstance(st.get("mirrors"), dict) else {}
    failed = [PLACE_WORDS[p] for p, v in mirrors.items() if v != "ok" and p in places()]
    warning = ""
    if st.get("last_error"):
        warning = f"The last automatic backup failed: {st['last_error']}"
    elif auto_on() and old:
        warning = "Your last good backup is more than 3 days old."
    elif failed:
        warning = f"The backup was not copied to {B._name_list(failed)}."
    out = {"one_code": ready(), "auto": auto_on(), "before_update": before_update_on(),
           "keep_days": keep_days(), "hidden": hide, "checked_at": st.get("checked_at"),
           "last_ok_at": last_ok, "warning": warning,
           "places": {p: {"set": p in places(), "hidden": p in hide,
                          "status": mirrors.get(p, "")} for p in PLACES}}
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

    def decide() -> None:
        outcome, why = "refused", ""
        try:
            v = gate(CARD_ACTION, dict(detail, text=text, leaves_this_pc=False), text)
            if (getattr(v, "tier", None) == "ask" and tier_of(CARD_ACTION) == "ask"
                    and B._person_said_yes(v)):
                apply()
                outcome = "approved"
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
    "extra places you turned on. It keeps the last two weeks of daily copies, and always the "
    "newest one. It stays on until you turn it off in Settings, Backups - turning it off needs "
    "no card.\n\n"
    "It opens nothing and sends nothing by itself. Only your recovery code opens a backup.\n\n"
    "If you say no: nothing changes."
)


def request_auto(body, *, here: bool, **seams) -> tuple:
    on = body.get("on") if isinstance(body, dict) else None
    if not isinstance(on, bool):
        return 400, {"ok": False, "error": 'need {"on": true or false}'}
    if not on:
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
        save({"auto": True, "checked_at": None, "last_error": ""})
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
        save({"code": record, "fingerprint": None, "checked_at": None, "last_error": ""})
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
        current.pop(place, None)
        save({"places": current})
        return 200, {"ok": True, "message": f"Atlas no longer copies to {PLACE_WORDS[place]}. "
                                            "The copies already there stay."}
    try:
        real = check_place(place, path)
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}

    def add() -> None:
        got = places()
        got[place] = real
        save({"places": got, "hidden": [h for h in hidden() if h != place]})
        B._spawn(lambda: mirror())

    where = ("another computer on your private network" if place == "second_pc"
             else "a folder on this PC")
    return _raise_card(
        f"copy backups to {PLACE_WORDS[place]}",
        f"Atlas wants to copy each backup to {PLACE_WORDS[place]}, {where}:\n\n{real}\n\n"
        "Only the locked backup file goes there, and only your recovery code opens it. A cloud "
        "program that syncs that folder will upload it.\n\nIf you say no: nothing changes.",
        {"what": f"copy backups to one more place", "setting": "backup place", "to": real}, add,
        **seams)


def request_options(body, *, here: bool) -> tuple:
    """No card: each only narrows what Atlas does, or changes which copies stay.
    {"hide": x} | {"show": x} | {"before_update": bool} | {"keep": name,
    "on": bool} | {"keep_days": n}. Hiding also turns the thing off."""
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
            off = " It is off now; the copies already there stay."
        save(changes)
        return 200, {"ok": True, "message": (f"Atlas will not show {PLACE_WORDS[what]} again."
                                             f"{off}" if hiding else
                                             f"{PLACE_WORDS[what].capitalize()} is shown again.")}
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
                     else "That backup follows the usual two-week rule again."}
    if "keep_days" in body:
        n = body["keep_days"]
        if not isinstance(n, int) or isinstance(n, bool) or not KEEP_DAYS_MIN <= n <= KEEP_DAYS_MAX:
            return 400, {"ok": False, "error": f"choose {KEEP_DAYS_MIN} to {KEEP_DAYS_MAX} days"}
        save({"keep_days": n})
        return 200, {"ok": True, "message": f"Daily copies are kept for {n} days."}
    return 400, {"ok": False, "error": "nothing to change"}


AUTO_ROUTE = "/api/backup/auto"
CODE_NEW_ROUTE = "/api/backup/code"
CODE_CONFIRM_ROUTE = "/api/backup/code/confirm"
PLACE_ROUTE = "/api/backup/place"
OPTIONS_ROUTE = "/api/backup/options"
ROUTES = (AUTO_ROUTE, CODE_NEW_ROUTE, CODE_CONFIRM_ROUTE, PLACE_ROUTE, OPTIONS_ROUTE)


def handle_post(route: str, body, *, here: bool) -> tuple:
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
    return 404, {"ok": False, "error": "not found"}


def _reset_for_tests() -> None:
    with _LOCK:
        _PENDING_CODE.clear()
        _CARD.clear()
        _LAST_CARD.clear()
