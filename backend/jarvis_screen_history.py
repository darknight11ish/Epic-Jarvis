"""jarvis_screen_history.py - searchable screen history: off by default, words only,
encrypted, easy to pause and delete.

THE OWNER'S ASK (2026-12-12, the second "add everything" list, approved with "Build
all of them"): "searchable screen history (off by default, encrypted, easy to
pause and delete)". It widens the 2026-09-28 rule that the screen is looked at only
when asked and nothing is kept: ONLY while the owner has turned this on, and only
in the shape below. decisions.d/2026-12-12-screen-history-words-only.md has the why.

IN PLAIN WORDS, WHAT HAPPENS
  * Off until the owner turns it on, and turning it on raises ONE approval card
    (`screen_history_on`, tier "ask"; refused at any other tier). Off, pause and
    resume are immediate. Delete asks "are you sure?" first, in chat.
  * While on, once a minute, the WORDS of the window in front are read the same
    way "Look at this" reads them (the window's own labels and text, password
    boxes skipped, anything that looks like a key, password or card number
    hidden - and if that check cannot run, nothing is kept). NO PICTURE is taken
    or kept. Every pause rule of "Look at this" applies first: the lock screen, an
    admin prompt, Atlas's own windows, the "Never look at" list, a private browser
    window, a window that asks not to be captured, a password box, Protected from
    Atlas - and "cannot tell" is a pause, never a look.
  * Each kept moment is the time, the program, the window's title and its words.
    The title and the words are sealed with AES-GCM under this module's own key in
    Windows Credential Manager; the file is screen-history.db in Atlas's settings
    folder. A moment with the same words as the one before is not kept twice.
    Moments older than the keep time (7 days by default, 1 to 30) are deleted.
  * Searching is plain code on this PC: the words are opened and matched here. No
    model reads the history, no route serves it, it is never sent anywhere, the
    learner never reads it, and it is never put in chat history (the search answer
    is, like any chat answer, only when the owner asks).
  * Stop everything pauses it (registered as "screen_history").

WHAT IS NOT BUILT: a Settings card in either app (it is a chat phrase for now),
reading the phone's screen (the phone's own rules make that a separate feature),
and pictures of any kind.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path
from typing import Callable, Optional

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except Exception:  # pragma: no cover
    AESGCM = None  # type: ignore

ACTION_ON = "screen_history_on"
KEY_TARGET = "Jarvis Backend/screen history key"
STOP_ALL_NAME = "screen_history"
EVERY_S = 60
KEEP_DAYS_DEFAULT = 7
KEEP_DAYS_MAX = 30
MAX_WORDS_CHARS = 4000
MAX_ROWS = 50000
MAX_PAUSE_MIN = 24 * 60
_CHECK = "screen-history-ok"


class HistoryError(Exception):
    def __init__(self, words: str):
        super().__init__(words)
        self.words = words


def _config_dir() -> Path:
    return Path(os.environ.get("OPENJARVIS_CONFIG_DIR")
                or os.environ.get("JARVIS_CONFIG_DIR")
                or (Path.home() / ".openjarvis"))


def settings_path() -> Path:
    return _config_dir() / "screen-history.json"


def db_path() -> Path:
    env = os.environ.get("JARVIS_SCREEN_HISTORY_DB")
    return Path(env) if env else _config_dir() / "screen-history.db"


# --------------------------------------------------------------------------
#   The switch, the pause and the keep time
# --------------------------------------------------------------------------

def load(path: Optional[Path] = None) -> dict:
    """{"on", "paused_until", "keep_days"}; a missing or broken file reads as OFF."""
    doc = {"on": False, "paused_until": 0.0, "keep_days": KEEP_DAYS_DEFAULT}
    p = Path(path) if path else settings_path()
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return doc
    if isinstance(raw, dict):
        doc["on"] = raw.get("on") is True
        try:
            doc["paused_until"] = max(0.0, float(raw.get("paused_until") or 0))
        except (TypeError, ValueError):
            pass
        kd = raw.get("keep_days")
        if isinstance(kd, int) and 1 <= kd <= KEEP_DAYS_MAX:
            doc["keep_days"] = kd
    return doc


def save(doc: dict, path: Optional[Path] = None) -> None:
    p = Path(path) if path else settings_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc), encoding="utf-8")
    os.replace(tmp, p)


def _tier(action: str) -> str:
    try:
        import jarvis_framework as fw
        return str(fw.action_tier(action))
    except Exception:                                         # noqa: BLE001
        return "unknown"


def ask(detail: dict, prompt: str, gate: Optional[Callable] = None,
        tier_of: Optional[Callable[[str], str]] = None) -> dict:
    """{"allowed", "why"}. Refused unless the tier is "ask" before the card AND in the verdict."""
    tier = (tier_of or _tier)(ACTION_ON)
    if tier != "ask":
        return {"allowed": False,
                "why": f"this needs a person to approve it, and its approval setting is {tier!r} instead of \"ask\""}
    try:
        if gate is None:
            import jarvis_gate
            gate = lambda a, d, p: jarvis_gate.check(a, detail=d, prompt=p)    # noqa: E731
        v = gate(ACTION_ON, detail, prompt)
    except Exception as exc:                                  # noqa: BLE001
        return {"allowed": False, "why": f"the approval card could not be shown ({type(exc).__name__})"}
    get = (lambda k, d=None: v.get(k, d)) if isinstance(v, dict) else (lambda k, d=None: getattr(v, k, d))
    if get("tier", "ask") != "ask":
        return {"allowed": False, "why": "the answer did not come from a person"}
    ok = get("allowed") is True and get("outcome") in (None, "approved")
    return {"allowed": ok, "why": "" if ok else str(get("reason") or get("outcome") or "not approved")}


def turn_on(*, path: Optional[Path] = None, gate=None, tier_of=None, start: bool = True) -> str:
    doc = load(path)
    if doc["on"]:
        return "Screen history is already on."
    prompt = ("Turn on screen history. Once a minute, Atlas keeps the words of the window in front "
              f"(never a picture), encrypted on this PC, for {doc['keep_days']} days. It skips password "
              "boxes, private windows and your Never look at list. You can pause or delete it at any time.")
    v = ask({"what": "turn on screen history", "keep_days": doc["keep_days"]}, prompt, gate, tier_of)
    if not v["allowed"]:
        return f"Nothing was changed: {v['why']}."
    doc = load(path)
    doc["on"], doc["paused_until"] = True, 0.0
    save(doc, path)
    if start:
        WATCHER.start()
    return ("Screen history is on. Once a minute I keep the words of the window in front, never a "
            f"picture, encrypted on this PC for {doc['keep_days']} days. Say \"pause screen history\" "
            "or \"delete my screen history\" at any time.")


def turn_off(*, path: Optional[Path] = None) -> str:
    doc = load(path)
    doc["on"], doc["paused_until"] = False, 0.0
    save(doc, path)
    return ("Screen history is off. What it already kept stays until it is older than "
            f"{doc['keep_days']} days, or until you say \"delete my screen history\".")


def pause(minutes: int, *, path: Optional[Path] = None, now: Optional[float] = None) -> str:
    doc = load(path)
    if not doc["on"]:
        return "Screen history is off, so there is nothing to pause."
    minutes = max(1, min(int(minutes), MAX_PAUSE_MIN))
    now = time.time() if now is None else now
    doc["paused_until"] = now + minutes * 60
    save(doc, path)
    return f"Screen history is paused for {_span(minutes)}. Say \"resume screen history\" to start it sooner."


def resume(*, path: Optional[Path] = None) -> str:
    doc = load(path)
    if not doc["on"]:
        return "Screen history is off. Say \"turn on screen history\" to start it."
    doc["paused_until"] = 0.0
    save(doc, path)
    return "Screen history is running again."


def set_keep_days(days: int, *, path: Optional[Path] = None) -> str:
    if not isinstance(days, int) or not 1 <= days <= KEEP_DAYS_MAX:
        return f"Screen history can be kept for 1 to {KEEP_DAYS_MAX} days."
    doc = load(path)
    doc["keep_days"] = days
    save(doc, path)
    return f"Screen history now keeps {days} {'day' if days == 1 else 'days'}."


def _span(minutes: int) -> str:
    if minutes % 60 == 0:
        h = minutes // 60
        return f"{h} {'hour' if h == 1 else 'hours'}"
    return f"{minutes} {'minute' if minutes == 1 else 'minutes'}"


def running(doc: dict, now: float) -> bool:
    return doc["on"] and doc["paused_until"] <= now


# --------------------------------------------------------------------------
#   The sealed store
# --------------------------------------------------------------------------

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v BLOB)",
    "CREATE TABLE IF NOT EXISTS moments (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL,"
    " program TEXT NOT NULL, title BLOB NOT NULL, words BLOB NOT NULL, digest TEXT NOT NULL)",
)


def _default_provider() -> bytes:
    from jarvis_chat_log import CredentialKey
    return CredentialKey(KEY_TARGET)()


def _seal(aead, text: str, aad: str) -> bytes:
    nonce = secrets.token_bytes(12)
    return nonce + aead.encrypt(nonce, text.encode("utf-8"), aad.encode("utf-8"))


def _open(aead, blob, aad: str) -> str:
    blob = bytes(blob)
    return aead.decrypt(blob[:12], blob[12:], aad.encode("utf-8")).decode("utf-8")


class Store:
    def __init__(self, path=None, key_provider: Optional[Callable[[], bytes]] = None):
        self.path = Path(path) if path else db_path()
        self._provider = key_provider or _default_provider
        self._aead = None
        self._lock = threading.RLock()

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(str(self.path))
        for stmt in _SCHEMA:
            c.execute(stmt)
        return c

    def _cipher(self):
        with self._lock:
            if self._aead is not None:
                return self._aead
            if AESGCM is None:
                raise HistoryError("The encryption package is not installed, so screen history keeps nothing.")
            try:
                key = self._provider()
            except Exception as exc:                          # noqa: BLE001
                raise HistoryError(f"The screen history key could not be had ({type(exc).__name__}), "
                                   "so nothing is kept.")
            if not isinstance(key, (bytes, bytearray)) or len(key) != 32:
                raise HistoryError("The screen history key is not a 32-byte key, so nothing is kept.")
            aead = AESGCM(bytes(key))
            with closing(self._connect()) as c:
                row = c.execute("SELECT v FROM meta WHERE k='check'").fetchone()
                if row is None:
                    c.execute("INSERT INTO meta (k, v) VALUES ('check', ?)", (_seal(aead, _CHECK, "check"),))
                    c.commit()
                else:
                    try:
                        ok = _open(aead, row[0], "check") == _CHECK
                    except Exception:                         # noqa: BLE001
                        ok = False
                    if not ok:
                        raise HistoryError("The key in Credential Manager does not open the screen history "
                                           "on this PC, so nothing new is kept.")
            self._aead = aead
            return aead

    def add(self, at: float, program: str, title: str, words: str) -> bool:
        """Keep one moment; False when its words match the moment before."""
        words = str(words or "").strip()[:MAX_WORDS_CHARS]
        if not words:
            return False
        digest = hashlib.sha256((program + "\n" + words).encode("utf-8")).hexdigest()
        aead = self._cipher()
        with self._lock, closing(self._connect()) as c:
            last = c.execute("SELECT digest FROM moments ORDER BY id DESC LIMIT 1").fetchone()
            if last is not None and last[0] == digest:
                return False
            c.execute("INSERT INTO moments (at, program, title, words, digest) VALUES (?,?,?,?,?)",
                      (float(at), str(program or "")[:80], _seal(aead, str(title or "")[:200], "title"),
                       _seal(aead, words, "words"), digest))
            c.execute("DELETE FROM moments WHERE id NOT IN (SELECT id FROM moments ORDER BY id DESC LIMIT ?)",
                      (MAX_ROWS,))
            c.commit()
        return True

    def trim(self, older_than: float) -> int:
        if not self.path.is_file():
            return 0
        with self._lock, closing(self._connect()) as c:
            n = c.execute("DELETE FROM moments WHERE at < ?", (float(older_than),)).rowcount
            c.commit()
        return int(n or 0)

    def count(self) -> int:
        if not self.path.is_file():
            return 0
        with closing(self._connect()) as c:
            return int(c.execute("SELECT COUNT(*) FROM moments").fetchone()[0])

    def delete_all(self) -> int:
        if not self.path.is_file():
            return 0
        with self._lock, closing(self._connect()) as c:
            n = c.execute("SELECT COUNT(*) FROM moments").fetchone()[0]
            c.execute("DELETE FROM moments")
            c.commit()
            c.execute("VACUUM")
        return int(n)

    def search(self, query: str, since: float = 0.0, limit: int = 5) -> list:
        """Newest first: [{"at", "program", "title", "snippet"}] whose words hold every query word."""
        terms = [t for t in re.findall(r"[\w']+", str(query or "").casefold()) if len(t) >= 2][:8]
        if not terms or not self.path.is_file():
            return []
        aead = self._cipher()
        with closing(self._connect()) as c:
            rows = c.execute("SELECT at, program, title, words FROM moments WHERE at >= ? ORDER BY id DESC",
                             (float(since),)).fetchall()
        out = []
        for at, program, title_b, words_b in rows:
            try:
                title, words = _open(aead, title_b, "title"), _open(aead, words_b, "words")
            except Exception:                                 # noqa: BLE001
                continue
            hay = (title + "\n" + words).casefold()
            if all(t in hay for t in terms):
                out.append({"at": at, "program": program, "title": title,
                            "snippet": snippet(words, terms[0])})
                if len(out) >= limit:
                    break
        return out


def snippet(words: str, term: str, width: int = 90) -> str:
    flat = " ".join(str(words or "").split())
    i = flat.casefold().find(term)
    if i < 0:
        return flat[:width] + ("..." if len(flat) > width else "")
    a = max(0, i - width // 2)
    b = min(len(flat), a + width)
    return ("..." if a else "") + flat[a:b] + ("..." if b < len(flat) else "")


# --------------------------------------------------------------------------
#   One look a minute, through the same pause rules as "Look at this"
# --------------------------------------------------------------------------

def _program(snap: dict) -> str:
    try:
        import jarvis_screen
        return jarvis_screen.program_name(str(snap.get("exe") or ""))
    except Exception:                                         # noqa: BLE001
        return re.split(r"[\\/]", str(snap.get("exe") or ""))[-1]


def take_moment(readers: dict, pause_reason: Callable, words_of: Callable) -> Optional[tuple]:
    """(program, title, words) for the window in front, or None (a pause, or nothing to read).
    The pause rules run before the words are read and again after, on a fresh look."""
    try:
        snap = readers["front_reader"]()
        if pause_reason(snap) is not None:
            return None
        items = readers["ui_text"](snap)
        after = readers["front_reader"]()
        if pause_reason(after) is not None or not isinstance(after, dict) \
                or after.get("hwnd") != snap.get("hwnd"):
            return None
        text, _left, _hidden, unchecked = words_of(items)
    except Exception:                                         # noqa: BLE001
        return None
    if unchecked or not text:
        return None
    return _program(snap), str(snap.get("title") or ""), text


def _live_parts() -> tuple:
    """The Windows readers and the live pause rules, or ({}, None, None) off Windows."""
    try:
        import jarvis_screen
        import jarvis_screen_win as win
        if not win.available():
            return {}, None, None
        rd = win.readers(never=lambda: jarvis_screen.ENGINE.never)
        return (rd, lambda s: jarvis_screen.pause_reason(s, jarvis_screen.ENGINE.never),
                jarvis_screen.ui_words_checked)
    except Exception:                                         # noqa: BLE001
        return {}, None, None


class Watcher:
    def __init__(self, store: Optional[Store] = None, settings: Optional[Path] = None,
                 parts: Optional[Callable[[], tuple]] = None, clock: Callable[[], float] = time.time):
        self.store = store
        self.settings = settings
        self._parts = parts or _live_parts
        self._clock = clock
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self.last_error = ""

    def _store(self) -> Store:
        if self.store is None:
            self.store = Store()
        return self.store

    def tick(self) -> str:
        """One minute's work: "off", "paused", "unavailable", "skipped", "same" or "kept"."""
        doc = load(self.settings)
        now = self._clock()
        # Old moments are deleted whether or not it is on: off stops the looking,
        # never the expiry.
        try:
            self._store().trim(now - doc["keep_days"] * 86400)
        except Exception:                                     # noqa: BLE001
            pass
        if not doc["on"]:
            return "off"
        if not running(doc, now):
            return "paused"
        readers, reason, words_of = self._parts()
        if not readers or reason is None:
            return "unavailable"
        got = take_moment(readers, reason, words_of)
        if got is None:
            return "skipped"
        try:
            return "kept" if self._store().add(now, *got) else "same"
        except HistoryError as exc:
            self.last_error = exc.words
            return "unavailable"

    def _wanted(self) -> bool:
        """Running is needed while it is on, or while anything kept can still
        expire."""
        if load(self.settings)["on"]:
            return True
        try:
            return self._store().count() > 0
        except Exception:                                     # noqa: BLE001
            return False

    def _loop(self) -> None:
        while True:
            try:
                self.tick()
            except Exception:                                 # noqa: BLE001
                pass
            time.sleep(EVERY_S)
            with self._lock:
                if not self._wanted():
                    self._thread = None
                    return

    def start(self) -> bool:
        with self._lock:
            if self._thread is not None or not self._wanted():
                return False
            self._thread = threading.Thread(target=self._loop, name="atlas-screen-history", daemon=True)
            self._thread.start()
            return True


WATCHER = Watcher()


def status(*, path: Optional[Path] = None, store: Optional[Store] = None, now: Optional[float] = None) -> str:
    doc = load(path)
    now = time.time() if now is None else now
    try:
        n = (store or WATCHER._store()).count()
    except Exception:                                         # noqa: BLE001
        n = 0
    kept = f"{n} {'moment' if n == 1 else 'moments'} kept"
    if not doc["on"]:
        return f"Screen history is off ({kept}). Say \"turn on screen history\" to start it."
    if doc["paused_until"] > now:
        left = max(1, int((doc["paused_until"] - now + 59) // 60))
        return f"Screen history is paused for {_span(left)} more ({kept}, for {doc['keep_days']} days)."
    return f"Screen history is on ({kept}, for {doc['keep_days']} days). It keeps words only, never pictures."


def _when(at: float, now: float) -> str:
    lt, ln = time.localtime(at), time.localtime(now)
    clock = time.strftime("%I:%M %p", lt).lstrip("0")
    if lt.tm_yday == ln.tm_yday and lt.tm_year == ln.tm_year:
        return f"today {clock}"
    return time.strftime("%A ", lt) + clock


def search_answer(query: str, *, store: Optional[Store] = None, path: Optional[Path] = None,
                  now: Optional[float] = None) -> str:
    query = str(query or "").strip()
    if not query:
        return "Tell me what to look for, for example \"search my screen history for flight to Denver\"."
    now = time.time() if now is None else now
    try:
        hits = (store or WATCHER._store()).search(query)
    except HistoryError as exc:
        return exc.words
    if not hits:
        tail = "" if load(path)["on"] else " Screen history is off, so nothing new is being kept."
        return f"I found nothing about \"{query}\" in your screen history.{tail}"
    lines = [f"Here is where \"{query}\" was on your screen, newest first:"]
    for h in hits:
        where = h["program"] + (f", \"{h['title'][:60]}\"" if h["title"] else "")
        lines.append(f"- {_when(h['at'], now)}, {where}: {h['snippet']}")
    return "\n".join(lines)


def delete_all(*, store: Optional[Store] = None) -> str:
    try:
        n = (store or WATCHER._store()).delete_all()
    except Exception as exc:                                  # noqa: BLE001
        return f"Screen history could not be deleted ({type(exc).__name__})."
    return f"Deleted your screen history: {n} {'moment' if n == 1 else 'moments'}. This cannot be undone."


def _stop_for_stop_all() -> Optional[str]:
    doc = load()
    if not running(doc, time.time()):
        return None
    pause(60)
    return "screen history paused for an hour"


try:
    import jarvis_stop_all
    jarvis_stop_all.register(STOP_ALL_NAME, _stop_for_stop_all)
except Exception:                                             # noqa: BLE001
    pass

try:
    import jarvis_schedule as _S
    _S.after_start(lambda: WATCHER.start())
except Exception:                                             # noqa: BLE001
    pass
