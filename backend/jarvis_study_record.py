"""jarvis_study_record.py - the Study tab's record of finished quizzes.

One row per finished quiz: the day, where it came from (notes, a video or
pasted text), how many answers were right out of how many, and the questions
that were missed. It lives in study.db beside the review decks, under the
decks' own key, so the app's encrypted backup already carries it (and the key)
and nothing new can be lost. The title and the missed questions are sealed with
AES-GCM; the day, the source kind and the counts are plain so the screen can add
them up.

Recommendations are plain code, not a model: a topic with misses is offered
for another go, newest first. Nothing leaves the PC, and forget_all() empties
the record.
"""
from __future__ import annotations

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

KINDS = ("notes", "video", "text")
MAX_MISSED = 10
MAX_RESULTS = 200
_CHECK = b"study-record-ok"
_CHECK_KEY = "record_check"


class RecordError(Exception):
    def __init__(self, code: str, words: str):
        super().__init__(words)
        self.code, self.words = code, words


def _config_dir() -> Path:
    return Path(os.environ.get("OPENJARVIS_CONFIG_DIR")
                or os.environ.get("JARVIS_CONFIG_DIR")
                or (Path.home() / ".openjarvis"))


def db_path() -> Path:
    """The decks' own file: the record rides in study.db, which the backup carries."""
    env = os.environ.get("JARVIS_STUDY_DB")
    return Path(env) if env else _config_dir() / "study.db"


def _default_provider() -> bytes:
    """The review decks' key, from the same Credential Manager entry."""
    import jarvis_decks
    return jarvis_decks._default_provider(db_path())


def _seal(aead, text: str, aad: str) -> bytes:
    nonce = secrets.token_bytes(12)
    return nonce + aead.encrypt(nonce, text.encode("utf-8"), aad.encode("utf-8"))


def _open(aead, blob, aad: str) -> str:
    blob = bytes(blob)
    return aead.decrypt(blob[:12], blob[12:], aad.encode("utf-8")).decode("utf-8")


def _clean(s, limit: int) -> str:
    return re.sub(r"\s+", " ", s).strip()[:limit] if isinstance(s, str) else ""


_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v BLOB)",
    "CREATE TABLE IF NOT EXISTS results (id TEXT PRIMARY KEY, day TEXT NOT NULL,"
    " at REAL NOT NULL, kind TEXT NOT NULL, title BLOB NOT NULL, right_n INTEGER NOT NULL,"
    " total_n INTEGER NOT NULL, missed BLOB NOT NULL)",
)


class Record:
    def __init__(self, path=None, key_provider: Optional[Callable[[], bytes]] = None, *,
                 clock: Callable[[], float] = time.time):
        self.path = Path(path) if path else db_path()
        self._provider = key_provider or _default_provider
        self._clock = clock
        self._aead = None
        self._lock = threading.RLock()

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(str(self.path))
        for stmt in _SCHEMA:
            c.execute(stmt)
        return c

    def _still_opens(self) -> bool:
        """The key in hand is the file's (jarvis_decks.Decks._still_opens)."""
        with closing(self._connect()) as c:
            row = c.execute("SELECT v FROM meta WHERE k=?", (_CHECK_KEY,)).fetchone()
        try:
            return row is not None and _open(self._aead, row[0], _CHECK_KEY).encode() == _CHECK
        except Exception:
            return False

    def _cipher(self):
        with self._lock:
            if self._aead is not None and self._still_opens():
                return self._aead
            self._aead = None
            if AESGCM is None:
                raise RecordError("record_unavailable",
                                  "The encryption package (cryptography) is not installed, "
                                  "so no quiz result is kept.")
            try:
                key = self._provider()
            except Exception as exc:
                why = str(exc) if type(exc).__name__ == "KeyUnavailable" else type(exc).__name__
                raise RecordError("record_unavailable",
                                  f"The study record's key could not be had ({why}). "
                                  "Nothing was kept.")
            if not isinstance(key, (bytes, bytearray)) or len(key) != 32:
                raise RecordError("record_unavailable",
                                  "The study record's key is not a 32-byte key. Nothing was kept.")
            aead = AESGCM(bytes(key))
            with closing(self._connect()) as c:
                row = c.execute("SELECT v FROM meta WHERE k=?", (_CHECK_KEY,)).fetchone()
                if row is None:
                    c.execute("INSERT INTO meta (k, v) VALUES (?, ?)",
                              (_CHECK_KEY, _seal(aead, _CHECK.decode(), _CHECK_KEY)))
                    c.commit()
                else:
                    try:
                        ok = _open(aead, row[0], _CHECK_KEY).encode() == _CHECK
                    except Exception:
                        ok = False
                    if not ok:
                        # Nothing sealed is left in the file: start again.
                        import jarvis_decks
                        ok = jarvis_decks.restart_check(
                            c, _CHECK_KEY, _seal(aead, _CHECK.decode(), _CHECK_KEY))
                    if not ok:
                        raise RecordError("record_unavailable",
                                          "The key in Credential Manager does not open the study "
                                          "record kept with your decks on this PC, so nothing new "
                                          "is kept.")
            self._aead = aead
            return aead

    # ---- writing -------------------------------------------------------

    def add(self, kind: str, title: str, right: int, total: int, missed=None) -> dict:
        kind = kind if kind in KINDS else "text"
        total = max(0, int(total))
        right = min(max(0, int(right)), total)
        if total == 0:
            raise RecordError("nothing_to_keep", "A quiz with no answers is not kept.")
        title = _clean(title, 120) or "A quiz"
        misses = [m for m in (_clean(x, 200) for x in (missed or [])) if m][:MAX_MISSED]
        aead = self._cipher()
        now = self._clock()
        rid = secrets.token_hex(8)
        with self._lock, closing(self._connect()) as c:
            c.execute("INSERT INTO results (id, day, at, kind, title, right_n, total_n, missed)"
                      " VALUES (?,?,?,?,?,?,?,?)",
                      (rid, time.strftime("%Y-%m-%d", time.localtime(now)), now, kind,
                       _seal(aead, title, "title"), right, total,
                       _seal(aead, json.dumps(misses), "missed")))
            c.execute("DELETE FROM results WHERE id NOT IN (SELECT id FROM results"
                      " ORDER BY at DESC LIMIT ?)", (MAX_RESULTS,))
            c.commit()
        return {"id": rid, "right": right, "total": total}

    def forget_all(self) -> int:
        with self._lock, closing(self._connect()) as c:
            n = c.execute("SELECT COUNT(*) FROM results").fetchone()[0]
            c.execute("DELETE FROM results")
            c.commit()
        return n

    # ---- reading -------------------------------------------------------

    def results(self, limit: int = 50) -> list:
        if not self.path.is_file():
            return []
        aead = self._cipher()
        with closing(self._connect()) as c:
            rows = c.execute("SELECT id, day, kind, title, right_n, total_n, missed FROM results"
                             " ORDER BY at DESC LIMIT ?", (max(1, min(int(limit), MAX_RESULTS)),)
                             ).fetchall()
        out = []
        for rid, day, kind, title, r, t, missed in rows:
            try:
                out.append({"id": rid, "day": day, "kind": kind,
                            "title": _open(aead, title, "title"), "right": r, "total": t,
                            "missed": json.loads(_open(aead, missed, "missed"))})
            except Exception:
                continue
        return out

    def recommendations(self, limit: int = 3) -> list:
        """Plain-code advice: quizzes with misses, newest first, one per title."""
        seen, out = set(), []
        for r in self.results(MAX_RESULTS):
            key = r["title"].casefold()
            if key in seen or not r["missed"]:
                continue
            seen.add(key)
            n = len(r["missed"])
            out.append({"title": r["title"], "kind": r["kind"],
                        "words": f"{n} {'question' if n == 1 else 'questions'} missed in "
                                 f"\"{r['title']}\" - ask Atlas to quiz you on it again."})
            if len(out) >= limit:
                break
        return out

    def summary(self) -> dict:
        rs = self.results(MAX_RESULTS)
        right = sum(r["right"] for r in rs)
        total = sum(r["total"] for r in rs)
        return {"quizzes": len(rs), "right": right, "total": total,
                "recent": rs[:10], "recommendations": self.recommendations()}


_REC: Optional[Record] = None


def get() -> Record:
    global _REC
    if _REC is None:
        _REC = Record()
    return _REC


def summary_view() -> dict:
    """What GET /api/study returns; an unreadable record is a plain sentence."""
    try:
        return {"ok": True, **get().summary()}
    except RecordError as exc:
        return {"ok": False, "code": exc.code, "words": exc.words}
