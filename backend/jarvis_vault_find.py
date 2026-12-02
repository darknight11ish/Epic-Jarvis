"""jarvis_vault_find.py - find notes in the owner's Obsidian vault by MEANING.

The question it answers: "which of my notes are about this?", including notes
that never use the words in the question. The notes search that already exists
(jarvis_notes.py) keeps its "every word must match" contract on purpose, so
this is a separate action, `find`, on the existing `vault_read` tool. It adds
no tool, no approval card and no setting: it only reads.

HOW IT RANKS (the same recipe the folder search in jarvis_documents.py uses):
  * each note is cut into pieces at its headings, and each piece starts with
    the note's title and its heading, so a piece knows what it belongs to;
  * a word ranking (BM25 - words that are rare in the vault count for more)
    with extra weight for a note's title, aliases and tags;
  * a meaning ranking, when the local meaning model is there: the piece's
    numbers are compared with the question's numbers (cosine);
  * the two rankings are merged by reciprocal-rank fusion (RRF, k=60), so two
    lists that agree lift a note and one list alone cannot bury it.

THE MEANING MODEL IS THE ONE THAT ALREADY EXISTS. `jarvis_documents
.document_embedder()` hands back the memory model or None - never an error. With
none (CI, or a PC without it, or JARVIS_NO_EMBED=1) the word ranking answers on
its own and the result says `meaning: false`. Nothing here installs or downloads
a model, and nothing is sent anywhere: the vector numbers stay in
`vault-meaning.db` in the settings folder, a DERIVED file (the notes are the
source of truth; delete it and the next searches rebuild it).

FIRST SEARCH IS NEVER SLOW. At most EMBED_MAX_PER_CALL pieces get their numbers
per search, so a big vault fills in over the next few searches; the result says
how many pieces have numbers (`meaning_ready` of `pieces`). It is honest about
being partial rather than waiting.

READ-ONLY. It never writes to the vault. A note saved from outside text is
marked `source_taint: "outside_web"` by the caller, the same as a read.
Stdlib only; ASCII only.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import sqlite3
import struct
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import jarvis_vault_graph as G

INDEX_FILE = "vault-meaning.db"
#: A piece is cut here, so one huge section cannot hide the rest of a note.
PIECE_MAX_CHARS = 1200
#: Pieces shorter than this (a bare heading) carry no meaning and are left out.
PIECE_MIN_CHARS = 20
#: A vault bigger than this is searched up to here, and the result says so.
MAX_PIECES = 6000
#: How many pieces get their numbers per search; the rest wait for the next one.
EMBED_MAX_PER_CALL = 64
RRF_K = 60
#: Same idea and same defaults as the folder search: a piece joins by meaning
#: only above a floor AND within a margin of the best piece, so a question with
#: no near note adds none instead of handing back the nearest wrong ones.
MEANING_MIN = float(os.environ.get("JARVIS_VAULT_FIND_MIN", "0.55"))
MEANING_MARGIN = float(os.environ.get("JARVIS_VAULT_FIND_MARGIN", "0.90"))
DEFAULT_LIMIT = 8
MAX_LIMIT = 20

_STOP = frozenset("""a an and are as at be but by do does for from had has have how i if in into is it its
me my no not of on or our so than that the their them then there these they this to us was we were what
when where which who why will with you your about find note notes""".split())
_WORD = re.compile(r"[a-z0-9][a-z0-9'_-]*")
_HEAD = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$")
_FENCE = re.compile(r"^[ \t]*(```|~~~)")


def _terms(words: str) -> List[str]:
    out: List[str] = []
    for w in _WORD.findall(str(words or "").lower()):
        w = w.strip("'-_")
        if len(w) >= 2 and w not in _STOP and w not in out:
            out.append(w)
    return out[:24]


def _tokens(text: str) -> List[str]:
    return [w.strip("'-_") for w in _WORD.findall(text.lower()) if len(w.strip("'-_")) >= 2]


def _body_without_front_matter(text: str) -> str:
    text = text.lstrip("\ufeff")
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            nl = text.find("\n", end + 1)
            return text[nl + 1:] if nl != -1 else ""
    return text


def split_pieces(title: str, text: str) -> List[Tuple[str, str]]:
    """[(heading path, text)] for one note. Headings inside a code fence are
    not headings. The heading path is "A > B" for a B under an A."""
    body = _body_without_front_matter(text)
    pieces: List[Tuple[str, str]] = []
    stack: List[Tuple[int, str]] = []
    cur: List[str] = []
    in_fence = False

    def flush() -> None:
        chunk = "\n".join(cur).strip()
        cur.clear()
        if len(chunk) < PIECE_MIN_CHARS:
            return
        path = " > ".join(h for _lvl, h in stack)
        for i in range(0, len(chunk), PIECE_MAX_CHARS):
            part = chunk[i:i + PIECE_MAX_CHARS].strip()
            if len(part) >= PIECE_MIN_CHARS:
                pieces.append((path, part))

    for line in body.splitlines():
        if _FENCE.match(line):
            in_fence = not in_fence
            cur.append(line)
            continue
        m = None if in_fence else _HEAD.match(line)
        if m:
            flush()
            level, head = len(m.group(1)), m.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, head))
        else:
            cur.append(line)
    flush()
    return pieces


# --------------------------------------------------------------------------
#   the numbers cache (derived; the notes are the source of truth)
# --------------------------------------------------------------------------


def _index_path() -> Path:
    import jarvis_documents as D
    return D.index_path(INDEX_FILE)


def _open(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=5)
    con.execute("CREATE TABLE IF NOT EXISTS vec (path TEXT NOT NULL, idx INTEGER NOT NULL, "
                "h TEXT NOT NULL, model TEXT NOT NULL, dim INTEGER NOT NULL, v BLOB NOT NULL, "
                "PRIMARY KEY (path, idx))")
    return con


def _pack(vec) -> bytes:
    return struct.pack(f"{len(vec)}f", *[float(x) for x in vec])


def _unpack(blob: bytes, dim: int) -> List[float]:
    return list(struct.unpack(f"{dim}f", blob))


def _cosine(a: List[float], b: List[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _piece_hash(title: str, heading: str, text: str) -> str:
    return hashlib.sha1(f"{title}\n{heading}\n{text}".encode("utf-8")).hexdigest()[:16]


def _piece_text(title: str, heading: str, text: str) -> str:
    return f"{title} > {heading}\n{text}" if heading else f"{title}\n{text}"


# --------------------------------------------------------------------------
#   the search
# --------------------------------------------------------------------------


def _read_text(root: Path, rel: str) -> str:
    try:
        return (root / rel).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def _word_scores(terms: List[str], pieces: List[dict], notes: Dict[str, "G.Note"]) -> List[float]:
    """BM25 over the pieces, plus weight for a title, alias or tag hit."""
    n = len(pieces)
    if not terms or not n:
        return [0.0] * n
    toks = [_tokens(p["text"]) for p in pieces]
    avg = (sum(len(t) for t in toks) / n) or 1.0
    df = {t: sum(1 for ts in toks if t in ts) for t in terms}
    scores: List[float] = []
    for p, ts in zip(pieces, toks):
        score = 0.0
        ln = len(ts) or 1
        for t in terms:
            tf = ts.count(t)
            if tf:
                idf = math.log(1.0 + (n - df[t] + 0.5) / (df[t] + 0.5))
                score += idf * (tf * 2.5) / (tf + 1.5 * (0.25 + 0.75 * ln / avg))
        note = notes.get(p["path"])
        if note is not None:
            head = " ".join([note.title] + list(note.aliases) + [p["heading"]]).lower()
            tags = " ".join(note.tags).lower()
            for t in terms:
                if t in head:
                    score += 3.0
                if t in tags:
                    score += 1.5
        scores.append(score)
    return scores


def find(query: str, vault, *, embedder="auto", limit: int = DEFAULT_LIMIT,
         index_path: Optional[Path] = None, protect=None) -> dict:
    """Rank the vault's notes for `query`. Never raises; read-only.

    Returns {"ok": True, "query", "results": [{path, title, heading, snippet,
    score, how}], "notes", "pieces", "meaning": bool, "meaning_ready": n,
    "truncated": bool}. `how` is "words", "meaning" or "both".
    """
    q = str(query or "").strip()
    if not q:
        return {"ok": False, "error": "Say what the notes should be about."}
    try:
        limit = max(1, min(MAX_LIMIT, int(limit)))
    except (TypeError, ValueError):
        limit = DEFAULT_LIMIT
    root = Path(vault)
    blocked = None
    if protect is not None:
        said = protect.path_refusal(str(root))
        if said:
            return {"ok": False, "error": str(said)}
        blocked = protect.blocked_path
    graph = G.build(root, blocked)
    notes = graph.notes
    pieces: List[dict] = []
    truncated = False
    for rel in sorted(notes, key=lambda p: -notes[p].mtime):
        text = _read_text(root, rel)
        for heading, part in split_pieces(notes[rel].title, text):
            if len(pieces) >= MAX_PIECES:
                truncated = True
                break
            pieces.append({"path": rel, "heading": heading, "text": part,
                           "h": _piece_hash(notes[rel].title, heading, part)})
        if truncated:
            break
    terms = _terms(q)
    word = _word_scores(terms, pieces, notes)
    ranked_words = [i for i in sorted(range(len(pieces)), key=lambda i: -word[i]) if word[i] > 0]

    emb = None
    if embedder == "auto":
        try:
            import jarvis_documents as D
            emb = D.document_embedder()
        except Exception:  # noqa: BLE001
            emb = None
    else:
        emb = embedder
    meaning: Dict[int, float] = {}
    ready = 0
    if emb is not None and pieces:
        try:
            meaning, ready = _meaning_scores(q, pieces, notes, emb, index_path)
        except Exception:  # noqa: BLE001 - a broken model is not a search error
            meaning, ready = {}, 0
    ranked_meaning = _near(meaning)

    fused: Dict[int, float] = {}
    how: Dict[int, set] = {}
    for tag, lst in (("words", ranked_words[:50]), ("meaning", ranked_meaning[:50])):
        for r, i in enumerate(lst, 1):
            fused[i] = fused.get(i, 0.0) + 1.0 / (RRF_K + r)
            how.setdefault(i, set()).add(tag)
    best: Dict[str, int] = {}
    for i in sorted(fused, key=lambda i: -fused[i]):
        best.setdefault(pieces[i]["path"], i)
    results = []
    for path, i in sorted(best.items(), key=lambda kv: -fused[kv[1]])[:limit]:
        p = pieces[i]
        results.append({"path": path, "title": notes[path].title, "heading": p["heading"],
                        "snippet": " ".join(p["text"].split())[:200],
                        "score": round(fused[i], 4),
                        "how": "both" if len(how[i]) == 2 else next(iter(how[i]))})
    return {"ok": True, "query": q, "results": results, "notes": len(notes),
            "pieces": len(pieces), "meaning": bool(meaning) or (emb is not None and ready > 0),
            "meaning_ready": ready, "truncated": truncated}


def _near(meaning: Dict[int, float]) -> List[int]:
    """Piece indexes that are near enough by meaning, best first."""
    if not meaning:
        return []
    top = max(meaning.values())
    floor = max(MEANING_MIN, top * MEANING_MARGIN)
    return [i for i, s in sorted(meaning.items(), key=lambda kv: -kv[1]) if s >= floor]


def _meaning_scores(q: str, pieces: List[dict], notes, emb, index_path) -> Tuple[Dict[int, float], int]:
    import jarvis_documents as D
    model = str(getattr(emb, "model", "") or getattr(emb, "name", "") or "?")
    qv = D._query_vector(emb, q)
    if not qv:
        return {}, 0
    con = _open(index_path or _index_path())
    try:
        have: Dict[Tuple[str, int], Tuple[str, str, int, bytes]] = {}
        for path, idx, h, m, dim, blob in con.execute("SELECT path, idx, h, model, dim, v FROM vec"):
            have[(path, idx)] = (h, m, dim, blob)
        slot: Dict[str, int] = {}
        keys: List[Tuple[str, int]] = []
        for p in pieces:
            k = (p["path"], slot.get(p["path"], 0))
            slot[p["path"]] = k[1] + 1
            keys.append(k)
        missing = [i for i, k in enumerate(keys)
                   if k not in have or have[k][0] != pieces[i]["h"] or have[k][1] != model]
        todo = missing[:EMBED_MAX_PER_CALL]
        if todo:
            texts = [_piece_text(notes[pieces[i]["path"]].title, pieces[i]["heading"], pieces[i]["text"])
                     for i in todo]
            vecs = D._embed_texts(emb, texts)
            if len(vecs) == len(todo):
                for i, v in zip(todo, vecs):
                    k = keys[i]
                    con.execute("INSERT OR REPLACE INTO vec VALUES (?,?,?,?,?,?)",
                                (k[0], k[1], pieces[i]["h"], model, len(v), _pack(v)))
                    have[k] = (pieces[i]["h"], model, len(v), _pack(v))
                con.commit()
        live = set(keys)
        stale = [k for k in have if k not in live and k[0] in slot]
        if stale and not missing:
            con.executemany("DELETE FROM vec WHERE path=? AND idx=?", stale)
            con.commit()
        out: Dict[int, float] = {}
        for i, k in enumerate(keys):
            row = have.get(k)
            if row and row[0] == pieces[i]["h"] and row[1] == model:
                out[i] = _cosine(qv, _unpack(row[3], row[2]))
        return out, len(out)
    finally:
        con.close()
