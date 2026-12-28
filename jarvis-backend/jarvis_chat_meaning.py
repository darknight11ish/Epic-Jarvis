"""jarvis_chat_meaning.py - find old chats by what they mean (2026-12-27).

NEW MODULE, shipped whole. The owner's pick for the new search: old chats are
searched by meaning too, through a LOCKED index on this PC ("Chats too").
decisions.d/2026-12-27-search-old-chats-by-meaning.md has the why; it changes
the earlier "no index of chats at all" rule.

WHAT IS KEPT, AND HOW
  * For each kept message, a list of numbers (a "fingerprint") that the local
    meaning model makes from its words. Never the words.
  * Each fingerprint is sealed with the chat history's own AES-GCM key (the one
    in Windows Credential Manager), bound to its chat, message, piece and
    model, and kept in the chat history file itself (table chat_vectors).
  * The history file's own triggers drop a message's fingerprints the moment
    the message is deleted, moved to the recycle bin, trimmed by the keep
    time, rewritten or replaced - no delete path can forget them.
  * Turning the switch off deletes every fingerprint at once.

WHAT IT NEVER DOES
    * Never opens a socket and never calls a language model: the fingerprints
      are made by the same local meaning model saved facts and notes use.
    * Never keeps a copy of a message's words, or of a search's words.

Stdlib only (numpy is used when the model's own stack has it); ASCII only.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
from array import array
from contextlib import closing
from pathlib import Path
from typing import Optional

#: Kinds of message that get fingerprints.
ROLES = ("user", "assistant", "support")
#: One message is cut into pieces of about this size, and at most MAX_PARTS.
CHUNK_CHARS = 1000
MAX_PARTS = 6
#: A message with fewer words than this carries no meaning worth keeping.
MIN_WORDS = 3
#: Messages fingerprinted inside one search, before it answers.
PER_SEARCH = 64
#: ...and in each step of the background fill that carries on afterwards.
PER_STEP = 32
SETTINGS_FILE = "search-meaning.json"

OFF_WORDS = ("Old chats are searched by exact words only. Meaning search for old "
             "chats is switched off, and no fingerprints are kept.")

_FILE_LOCK = threading.Lock()
_FILL_LOCK = threading.Lock()
_FILLING: set = set()


# --------------------------------------------------------------------------
#   The switch
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    try:
        import jarvis_framework
        return Path(jarvis_framework.CONFIG_DIR)
    except Exception:
        pass
    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
        raw = os.environ.get(name)
        if raw:
            return Path(os.path.expanduser(raw))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def settings_path() -> Path:
    return _config_dir() / SETTINGS_FILE


def enabled() -> bool:
    """ON unless the file says false. A damaged file reads as OFF: keeping
    fewer fingerprints is the safe reading."""
    p = settings_path()
    if not p.exists():
        return True
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return False
    return not (isinstance(doc, dict) and doc.get("chats_by_meaning") is False)


def set_enabled(on: bool, *, log=None) -> dict:
    """Write the switch. Off deletes every fingerprint. Both directions are
    immediate, with no card: nothing leaves this PC either way, and ON only
    adds fingerprints of chats already kept."""
    with _FILE_LOCK:
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps({"chats_by_meaning": bool(on)}), encoding="utf-8")
        os.replace(tmp, p)
    if on:
        return {"ok": True, "chats_by_meaning": True,
                "said": "Old chats are now searched by meaning too."}
    removed = forget_all(log=log)
    said = OFF_WORDS if removed is not None else (
        "Meaning search for old chats is off. The fingerprints could not be "
        "deleted just now; they are deleted at the next search.")
    return {"ok": True, "chats_by_meaning": False, "said": said}


def _the_log(log=None):
    if log is not None:
        return log
    import jarvis_chat_log as CL
    return CL._log()


def forget_all(log=None) -> Optional[int]:
    """Delete every fingerprint. None when the history file could not be opened."""
    try:
        lg = _the_log(log)
        if not lg.db_path.exists():
            return 0
        with lg._lock, closing(lg._connect()) as c:
            with c:
                return c.execute("DELETE FROM chat_vectors").rowcount
    except Exception:
        return None


# --------------------------------------------------------------------------
#   Making fingerprints
# --------------------------------------------------------------------------

def chunks(text: str) -> list:
    """The pieces of one message, cut at paragraph or word breaks."""
    s = str(text or "").strip()
    if len(s.split()) < MIN_WORDS:
        return []
    out = []
    while s and len(out) < MAX_PARTS:
        if len(s) <= CHUNK_CHARS:
            out.append(s)
            break
        cut = max(s.rfind("\n", 0, CHUNK_CHARS), s.rfind(" ", 0, CHUNK_CHARS))
        if cut < CHUNK_CHARS // 2:
            cut = CHUNK_CHARS
        out.append(s[:cut].strip())
        s = s[cut:].strip()
    return out


def model_name(emb) -> str:
    return str(getattr(emb, "model", "") or getattr(emb, "name", "") or "?")


def _aad(cid: str, idx: int, part: int, model: str) -> bytes:
    return f"vec|{cid}|{idx}|{part}|{model}".encode("utf-8")


def _unit(vec) -> list:
    v = [float(x) for x in vec]
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v] if n else []


def _pack(vec: list) -> bytes:
    return array("f", vec).tobytes()


def _unpack(raw: bytes) -> array:
    a = array("f")
    a.frombytes(raw)
    return a


def _passages(emb, texts: list) -> list:
    """Fingerprints for passages (not the question's form)."""
    try:
        got = [list(v) for v in emb.embed(list(texts))]
    except Exception:
        return []
    return got if len(got) == len(texts) else []


_PENDING_SQL = (" FROM turns t WHERE t.role IN (%s) AND NOT EXISTS ("
                "SELECT 1 FROM chat_vectors v WHERE v.conversation_id = t.conversation_id"
                " AND v.idx = t.idx AND v.model = ?)" % ",".join("?" * len(ROLES)))


def index(log, emb, limit: int = PER_SEARCH) -> int:
    """Fingerprint up to `limit` messages that have none yet, newest first.
    Returns how many messages were handled."""
    if emb is None or not enabled() or not log.db_path.exists():
        return 0
    aead = log._cipher()
    model = model_name(emb)
    with log._lock, closing(log._connect()) as c:
        with c:
            c.execute("DELETE FROM chat_vectors WHERE model != ?", (model,))
        rows = c.execute("SELECT t.conversation_id, t.idx, t.text" + _PENDING_SQL
                         + " ORDER BY t.at DESC LIMIT ?",
                         (*ROLES, model, max(1, int(limit)))).fetchall()
    if not rows:
        return 0
    jobs = []        # (cid, idx, sealed words, [piece, ...])
    for cid, idx, blob in rows:
        try:
            words = log._open(aead, blob, log._aad(cid, idx)).decode("utf-8")
        except Exception:
            words = ""          # unreadable: a marker row, so it is not retried
        jobs.append((cid, idx, blob, chunks(words)))
    texts = [p for job in jobs for p in job[3]]
    vecs = _passages(emb, texts) if texts else []
    if texts and not vecs:
        return 0                # the model failed; try again another time
    out, n = [], 0
    for cid, idx, blob, pieces in jobs:
        if not pieces:
            out.append((cid, idx, 0, model, None, cid, idx, blob))
            continue
        for part, _ in enumerate(pieces):
            unit = _unit(vecs[n])
            n += 1
            sealed = log._seal(aead, _pack(unit), _aad(cid, idx, part, model)) if unit else None
            out.append((cid, idx, part, model, sealed, cid, idx, blob))
    with log._lock, closing(log._connect()) as c:
        with c:
            # Only while the message is still there and unchanged: one deleted
            # while the model was working must not get a fingerprint back.
            c.executemany(
                "INSERT OR REPLACE INTO chat_vectors (conversation_id, idx, part, model, v)"
                " SELECT ?, ?, ?, ?, ? WHERE EXISTS (SELECT 1 FROM turns"
                " WHERE conversation_id = ? AND idx = ? AND text = ?)", out)
    return len(jobs)


def progress(log, emb) -> tuple:
    """(messages with fingerprints, messages that should have them)."""
    if not log.db_path.exists():
        return 0, 0
    model = model_name(emb)
    with log._lock, closing(log._connect()) as c:
        total = c.execute("SELECT COUNT(*) FROM turns WHERE role IN (%s)"
                          % ",".join("?" * len(ROLES)), ROLES).fetchone()[0]
        todo = c.execute("SELECT COUNT(*)" + _PENDING_SQL, (*ROLES, model)).fetchone()[0]
    return int(total - todo), int(total)


def fill_in_background(log, emb, *, pause: float = 0.2) -> bool:
    """Carry on fingerprinting after a search, one small step at a time. At
    most one filler per history file. True when one was started."""
    key = str(log.db_path)
    with _FILL_LOCK:
        if key in _FILLING:
            return False
        _FILLING.add(key)

    def run():
        try:
            while enabled() and index(log, emb, PER_STEP):
                time.sleep(pause)
        except Exception:
            pass
        finally:
            with _FILL_LOCK:
                _FILLING.discard(key)

    threading.Thread(target=run, daemon=True, name="chat-meaning").start()
    return True


# --------------------------------------------------------------------------
#   Searching
# --------------------------------------------------------------------------

def _cosines(query: list, vectors: list) -> list:
    """Unit vectors in, one similarity each."""
    try:
        import numpy as np
        m = np.frombuffer(b"".join(v.tobytes() for v in vectors), dtype="float32")
        m = m.reshape(len(vectors), -1)
        return [float(x) for x in m @ np.asarray(query, dtype="float32")]
    except Exception:
        return [sum(a * b for a, b in zip(query, v)) for v in vectors]


def scores(log, emb, query_vec) -> dict:
    """{conversation id: (similarity, message idx, piece)} for the chats near
    enough by meaning - the same floor and margin the notes search uses."""
    q = _unit(query_vec or [])
    if not q or not enabled() or not log.db_path.exists():
        return {}
    aead = log._cipher()
    model = model_name(emb)
    with log._lock, closing(log._connect()) as c:
        rows = c.execute("SELECT conversation_id, idx, part, v FROM chat_vectors"
                         " WHERE model = ? AND v IS NOT NULL", (model,)).fetchall()
    keys, vectors = [], []
    for cid, idx, part, blob in rows:
        try:
            v = _unpack(log._open(aead, blob, _aad(cid, idx, part, model)))
        except Exception:
            continue
        if len(v) == len(q):
            keys.append((cid, idx, part))
            vectors.append(v)
    if not vectors:
        return {}
    sims = _cosines(q, vectors)
    best: dict = {}
    for (cid, idx, part), s in zip(keys, sims):
        if cid not in best or s > best[cid][0]:
            best[cid] = (s, idx, part)
    floor, margin = _thresholds()
    top = max(s for s, _, _ in best.values())
    cut = max(floor, top * margin)
    return {cid: hit for cid, hit in best.items() if hit[0] >= cut}


def _thresholds() -> tuple:
    try:
        import jarvis_vault_find as VF
        return VF.MEANING_MIN, VF.MEANING_MARGIN
    except Exception:
        return 0.55, 0.90


def passage(log, cid: str, idx: int, part: int) -> str:
    """The words of one matched piece, opened for this answer only."""
    try:
        aead = log._cipher()
        with log._lock, closing(log._connect()) as c:
            row = c.execute("SELECT text FROM turns WHERE conversation_id = ? AND idx = ?",
                            (cid, idx)).fetchone()
        words = log._open(aead, row[0], log._aad(cid, idx)).decode("utf-8")
        pieces = chunks(words)
        return pieces[part] if part < len(pieces) else words
    except Exception:
        return ""
