"""jarvis_corrections.py - a private notebook of the owner's corrections
(2026-12-08).

WHAT IT IS. Each time the owner says an answer was wrong, or asks again
because the first answer missed, there is a labelled example sitting in plain
view: the question, the answer that missed, and (when the owner typed it, or a
later retry was marked right) the answer that was wanted. This module keeps
those as rows in ONE local file, `corrections.db`, beside memory.db. They are
the raw material for two later things the owner chose and neither is built
here: measuring Atlas on its own past mistakes (the eval), and, far later,
tuning. Today it only COLLECTS, and it only collects when the owner has said so.

THE SWITCH. `[learning] keep_corrections` in jarvis-framework.toml: "off" (the
default - a missing file, key or odd value is "off") or "on". Off: `record`
writes nothing and says so. Nothing here ever turns itself on.

THE RULES IT KEEPS
  * Private to this PC (rule 1). No socket, no network import, no cloud. The
    export writes a file only at a path the caller names.
  * Only the OWNER's own taps and typed words start a row: the caller passes a
    source of "wrong_mark", "retry" or "owner_words". Nothing from a web page,
    email, document or tool output is ever a question or a wanted answer here.
  * A private/incognito chat is never recorded (`private=True` refuses).
  * Never memory: a row is NOT a remembered fact, never reaches the recall
    path, and nothing here can make Atlas answer differently. It is a notebook.
  * Every row can be forgotten, one at a time or all at once, and both are
    immediate. Rows are capped (MAX_ROWS, oldest dropped) and each field is
    bounded; over-long text is refused, never silently cut.
  * Kept in the clear in that one file, like feedback.db - it holds the
    owner's own words, so treat the file as you treat memory.db.

WIRED IN (2026-12-11), ONE PLACE. `jarvis_feedback.save_test_draft` - the
owner's own yes to "keep this wrong answer as a test" - also calls `record`:
the question and the answer that missed, plus what the owner typed as the
answer they wanted (or the correction typed on the wrong mark). Both apps reach
it through the same /api/feedback/test-draft route, so there is nothing
one-sided. A bare wrong tap does NOT reach here: the PC keeps no question or
answer text for an answer (jarvis_feedback's rule), so there is nothing to
store until the owner sends the words. The "retry" source has no caller yet:
neither app has a retry button that links a second answer to a first.

Standard library plus jarvis_sqlite (already shipped).
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path
from typing import Optional

try:
    import jarvis_sqlite
except Exception:  # pragma: no cover - works standalone
    jarvis_sqlite = None  # type: ignore
try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - works standalone
    fw = None  # type: ignore

#: Where a row may come from. Anything else is refused.
SOURCES = ("wrong_mark", "retry", "owner_words")
MODES = ("off", "on")

MAX_QUESTION = 2000
MAX_ANSWER = 6000
MAX_ROWS = 2000

_LOCK = threading.RLock()


def mode(framework: Optional[dict] = None) -> str:
    """`[learning] keep_corrections`: "off" (default) or "on"."""
    try:
        if framework is None:
            import jarvis_framework
            framework = jarvis_framework.load_framework() or {}
        raw = (framework.get("learning") or {}).get("keep_corrections")
    except Exception:                               # noqa: BLE001 - fail closed
        return "off"
    value = str(raw if raw is not None else "").strip().lower()
    return value if value in MODES else "off"


def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def db_path() -> Path:
    """JARVIS_CORRECTIONS_DB overrides it; the tests give each case its own."""
    env = os.environ.get("JARVIS_CORRECTIONS_DB")
    return Path(env) if env else _config_dir() / "corrections.db"


def _create_schema(c: sqlite3.Connection) -> None:
    c.execute("""CREATE TABLE IF NOT EXISTS corrections (
        id        INTEGER PRIMARY KEY,
        key       TEXT NOT NULL UNIQUE,
        question  TEXT NOT NULL,
        bad       TEXT NOT NULL,
        good      TEXT NOT NULL DEFAULT '',
        source    TEXT NOT NULL,
        created   REAL NOT NULL)""")


def _connect() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        import jarvis_sealed_db as _sealed
    except Exception:                                      # noqa: BLE001 - optional
        _sealed = None
    # A locked corrections.db (jarvis_sealed_db.py) is opened with its key; a
    # plain one exactly as before.
    c = (_sealed.locked_connect(p, timeout=30, isolation_level=None)
         if _sealed is not None else None)
    if c is None:
        c = sqlite3.connect(p, timeout=30, isolation_level=None)
    c.row_factory = sqlite3.Row
    if jarvis_sqlite is not None:
        jarvis_sqlite.apply_pragmas(c)
        jarvis_sqlite.ensure_schema(p, _create_schema)
    else:  # pragma: no cover
        _create_schema(c)
    return c


def _key(question: str, bad: str) -> str:
    return hashlib.sha256((question + "\x00" + bad).encode("utf-8")).hexdigest()[:32]


def _text(value, limit: int, label: str) -> tuple:
    """(trimmed text, error words or None). Over the limit is refused."""
    if value is None:
        return "", None
    if not isinstance(value, str):
        return "", f"{label} must be text"
    text = value.strip()
    if len(text) > limit:
        return "", f"{label} must be {limit} characters or fewer"
    return text, None


def record(question, bad_answer, good_answer="", *, source: str,
           private: bool = False, framework: Optional[dict] = None) -> dict:
    """Keep ONE correction example. Returns {"ok", "saved", "id", "reason"}.

    Writes nothing unless the switch is on, the chat is not private, the source
    is one of SOURCES, and there is both a question and an answer that missed.
    The same question and missed answer is kept once; a later call with a
    wanted answer fills it in (it never overwrites a wanted answer already kept).
    """
    if mode(framework) != "on":
        return {"ok": True, "saved": False, "id": None,
                "reason": "Keeping corrections is off."}
    if private:
        return {"ok": True, "saved": False, "id": None,
                "reason": "A private chat is never kept."}
    if source not in SOURCES:
        return {"ok": False, "saved": False, "id": None,
                "reason": "source must be one of " + ", ".join(SOURCES)}
    q, why = _text(question, MAX_QUESTION, "question")
    if why:
        return {"ok": False, "saved": False, "id": None, "reason": why}
    b, why = _text(bad_answer, MAX_ANSWER, "bad answer")
    if why:
        return {"ok": False, "saved": False, "id": None, "reason": why}
    g, why = _text(good_answer, MAX_ANSWER, "good answer")
    if why:
        return {"ok": False, "saved": False, "id": None, "reason": why}
    if not q or not b:
        return {"ok": True, "saved": False, "id": None,
                "reason": "Needs the question and the answer that missed."}
    key = _key(q, b)
    try:
        with _LOCK, closing(_connect()) as c:
            row = c.execute("SELECT id, good FROM corrections WHERE key=?",
                            (key,)).fetchone()
            if row:
                if g and not row["good"]:
                    c.execute("UPDATE corrections SET good=? WHERE id=?",
                              (g, row["id"]))
                return {"ok": True, "saved": False, "id": row["id"],
                        "reason": "Already kept."}
            cur = c.execute(
                "INSERT INTO corrections (key, question, bad, good, source, created)"
                " VALUES (?,?,?,?,?,?)", (key, q, b, g, source, time.time()))
            rid = cur.lastrowid
            # Keep the newest MAX_ROWS; the oldest go first.
            c.execute("DELETE FROM corrections WHERE id NOT IN "
                      "(SELECT id FROM corrections ORDER BY id DESC LIMIT ?)",
                      (MAX_ROWS,))
        return {"ok": True, "saved": True, "id": rid, "reason": ""}
    except Exception as exc:                        # noqa: BLE001 - never raise
        return {"ok": False, "saved": False, "id": None,
                "reason": f"{type(exc).__name__}"}


def examples(limit: int = 50, source: Optional[str] = None) -> list:
    """Newest first. Reading works whether or not the switch is on, so the
    owner can always see (and forget) what was kept."""
    try:
        n = max(1, min(int(limit), MAX_ROWS))
    except (TypeError, ValueError):
        n = 50
    sql = "SELECT id, question, bad, good, source, created FROM corrections"
    args: list = []
    if source:
        sql += " WHERE source=?"
        args.append(source)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(n)
    try:
        with _LOCK, closing(_connect()) as c:
            return [dict(r) for r in c.execute(sql, args)]
    except Exception:                               # noqa: BLE001
        return []


def count() -> int:
    try:
        with _LOCK, closing(_connect()) as c:
            return int(c.execute("SELECT COUNT(*) FROM corrections").fetchone()[0])
    except Exception:                               # noqa: BLE001
        return 0


def forget(row_id) -> bool:
    """Forget ONE row. True if a row was removed."""
    try:
        with _LOCK, closing(_connect()) as c:
            return c.execute("DELETE FROM corrections WHERE id=?",
                             (int(row_id),)).rowcount > 0
    except Exception:                               # noqa: BLE001
        return False


def forget_all() -> int:
    """Forget every row. Returns how many were removed."""
    try:
        with _LOCK, closing(_connect()) as c:
            return c.execute("DELETE FROM corrections").rowcount
    except Exception:                               # noqa: BLE001
        return 0


def export_jsonl(path) -> int:
    """Write every row, one JSON object per line, to a path the caller chose.
    Returns the number written. Local file only; nothing is sent anywhere."""
    rows = examples(MAX_ROWS)
    with open(path, "w", encoding="utf-8") as fh:
        for r in reversed(rows):
            fh.write(json.dumps({"ask": r["question"], "bad": r["bad"],
                                 "good": r["good"], "source": r["source"],
                                 "created": r["created"]},
                                ensure_ascii=False) + "\n")
    return len(rows)
