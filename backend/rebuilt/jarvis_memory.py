"""jarvis_memory.py - what Jarvis knows about you, and when it was true.

PART RECOVERED, PART REBUILT. READ THIS FIRST.

The original is gone. More of this file survived than of any other, though,
because five patches in `backend/` quote it: memory-safety, memory-pane,
bitemporal, embedding-guard and memory-noise. 178 lines of the text below are
VERBATIM original source lifted from their context and removed lines - the
whole table schema, add(), retire(), _embed_rows(), the search fusion loop,
current_facts() and status() among them. Where something had to be written
rather than recovered, the comment says INFERRED.

WHAT THIS STORE IS

Two ideas, both of which the patches explain in the original's own words:

  1. Hybrid search. Words (FTS5/bm25) and meaning (vector) are searched
     separately and the two result lists fused with reciprocal rank fusion, so
     a fact that does well on either is found.

  2. Bi-temporal facts: know WHEN a fact was true, AND when we found out.
     Two different questions, two different axes, and conflating them loses
     the one case this store exists for.

     VALID TIME - valid_from, valid_to - is when the fact was true in the
     world. "Mario lives at X" with no dates means that when he moves, both
     addresses sit there as equals.

     TRANSACTION TIME - created, retired_at - is when this machine believed
     it. created is stamped on insert; retired_at is stamped when the fact
     stops being recalled.

     Retiring sets BOTH: retired_at is always now, because that is when we
     learned, and valid_to defaults to now but can be set earlier. That is
     what makes "I moved in January, I am telling you in March" storable. One
     axis cannot hold it: with valid_to alone you either lie about when the
     move happened or lie about when you were told, and a fact accepted late
     out of the review queue has the same problem.

     Since memory idea 4 (2026-09-26) add() also reads that date from the
     words themselves: "I moved to Leeds in January", told in March, is
     true from 1 January (true_from(), fixed rules, never a future date),
     and a correction that is OLDER news than the fact it names keeps that
     fact and is stored as history (Graphiti's rule; add()).

     A fact is never deleted, so "where do I live" returns the current answer,
     "where did I live last year" works, and "what did you think you knew in
     June" is answerable from the same rows.

     THE ONE EXCEPTION IS erase() ("Erase the words", the owner's decision of
     2026-09-24). It wipes a fact's WORDS for good - the text, its search
     entry, its meaning vector, and every copy of the text elsewhere in this
     file - and keeps the row, its id and its dates, so the history still
     shows that something was here and when. The row is never removed.

     "ALWAYS KEEP IN MIND" (the owner's decision of 2026-09-24) is a short
     list of pinned fact IDS - the `profile` table, pin() and profile()
     below - read with every local chat question (with_profile()). It
     holds no words: the facts' own text is read, word for word, and a
     pinned fact that stops being current leaves the list by itself.

     "USED IN THIS ANSWER" (2026-09-25) reads facts BY ID for the apps -
     used_view(), GET /api/memory/used - because the chat reply's header
     and the memory_saved event carry ids only, never words.

     This is the Graphiti idea done natively in the one SQLite file the
     project already uses, because Graphiti requires a graph database server -
     neo4j>=5.26 is not optional there - and the whole point here is one file,
     no daemons. See docs/PEERS.md.

DEGRADES, NEVER FAILS. If the embedding model is not installed or cannot
download, search falls back to words alone and says so in status(); it does
not raise and it does not return nothing.

THE FIVE WAYS THIS FILE USED TO DESTROY DATA, all fixed, none to be undone:

  1. A correction retired a RANDOM unrelated fact. `_accept` took the model's
     free-text `replaces`, ran search(k=1), and retired whatever came back -
     and search has no relevance floor, so it always came back with
     something. Measured: accepting "Mario drives a 1998 Volvo" retired "Mario
     prefers tabs over spaces in Go". find_one() below is the fix: two
     overlapping content words AND 50% containment, or None. **None means
     store the new fact and retire nothing.** Two facts that disagree can be
     sorted out later; a deleted allergy cannot.
  2. FTS5 has no stoplist, so an OR-query built from every word in a question
     matched almost the whole store on "the" and "is". _STOP below.
  3. A NaN or all-zero embedding was stored without complaint, and the row was
     then UNREACHABLE FOREVER - every distance comparison against NaN is
     false, so the fact could never be returned by any query.
     _usable_vector() below.
  4. A different embedding model silently made old vectors incomparable.
     The `meta` table records which model wrote them and rebuilds on change.
  5. retire() with no row matched returned nothing distinguishable from
     success. It returns cur.rowcount > 0.
"""
from __future__ import annotations

import json
import hashlib
import math
import os
import re
import sqlite3

try:
    # Whole-file lock for memory.db (DEF-055, 2026-12-11). Optional the way the
    # framework is: without it the store opens a plain file exactly as before.
    import jarvis_sealed_db as _sealed
except Exception:
    _sealed = None  # type: ignore

#: What `except` must catch for a database error: sqlite3's own, plus the lock
#: library's (separate classes), because a locked memory.db is read through it.
_DB_ERRORS = _sealed.db_errors() if _sealed is not None else (sqlite3.Error,)
_DB_OPERATIONAL = (_sealed.operational_errors() if _sealed is not None
                   else (sqlite3.OperationalError,))
import struct
import sys
import threading
import zlib
import time
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - the store must work standalone
    fw = None  # type: ignore

try:
    import jarvis_chat_log as _chat_log
except Exception:  # pragma: no cover - the store must work standalone,
    _chat_log = None  # type: ignore  # e.g. in a test that never touches history


# --------------------------------------------------------------------------
#   Where
# --------------------------------------------------------------------------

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


#: backend/README.md: "DOCS_DB is ~/.openjarvis/memory.db. The memory store
#: creates that file for you." JARVIS_MEMORY_DB overrides it, which is how the
#: surviving test suites give each test its own database.
DOCS_DB = Path(os.environ.get("JARVIS_MEMORY_DB") or (_config_dir() / "memory.db"))

_LOCK = threading.RLock()


def model_cache_dir() -> str:
    """Where Jarvis keeps the meaning model and the re-ranker (the memory
    review of 2026-09-27, B17): FASTEMBED_CACHE_PATH if set, else a "models"
    folder in Jarvis's own data folder (~/.openjarvis/models).

    The folder is a Hugging Face cache, and it is unchanged from when fastembed
    owned it, so a model that is already here is found and used WITHOUT a
    download (or a network round-trip) by the direct ONNX path. The variable's
    name is kept for the same reason: a PC that already set it keeps working,
    and the installed base's models stay where they are."""
    env = os.environ.get("FASTEMBED_CACHE_PATH")
    path = Path(os.path.expanduser(env)) if env else _config_dir() / "models"
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return str(path)


# --------------------------------------------------------------------------
#   Vectors
# --------------------------------------------------------------------------

def _pack(v: Iterable[float]) -> bytes:
    v = list(v)
    return struct.pack(f"{len(v)}f", *v)


def _usable_vector(v, dim: int) -> bool:
    """Is this embedding safe to store or query with?

    THE BUG THIS EXISTS FOR, from embedding-guard.patch. `_pack` will happily
    serialise NaN - struct does not care - and a NaN row is then unreachable
    FOREVER, because every distance comparison against NaN is false. The fact
    is in the database, counts in status(), and can never be returned by any
    query. An all-zero vector is the same class of problem from the other
    direction: cosine divides by the norm, so it makes every score NaN rather
    than merely inaccurate. Jan documents that case for the same reason
    (evaluateEmbeddingVector, janhq/jan, Apache-2.0).

    Silent, permanent, and invisible in every count. Checked before the write.

    The WIDTH check is here for a different failure. facts_vec is declared
    float[dim] at creation and sqlite-vec raises on a mismatch; the store
    already handles the model CHANGING width by dropping the table, but a
    single short row from a partial read would raise per-insert for ever.

    Cheap: one pass over 384 floats, on a path that has just run a transformer.
    """
    if not isinstance(v, (list, tuple)) or len(v) != dim:
        return False
    total = 0.0
    for x in v:
        # bool is a subclass of int, and [True]*dim is not an embedding.
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            return False
        if not math.isfinite(x):
            return False
        # _pack writes float32. struct.pack('f', 1e39) does NOT raise - it
        # silently produces +inf, so a value this check called finite became
        # a non-finite vector on disk, counted as embedded, with meaningless
        # distances. The float32 ceiling is ~3.4e38.
        if abs(float(x)) > 3.4e38:
            return False
        total += float(x) * float(x)
    # Not `total == 0`: an all-but-zero vector normalises to garbage just as
    # badly, and float error means an exact zero is not the only way to get
    # there. This threshold is far below any real unit vector, whose norm is 1.
    return total > 1e-12


# Words that match nearly every fact and so tell you nothing about which one.
# FTS5 has no stoplist of its own, so an OR-query built from every word in the
# question matched almost the whole store on "the" and "is", and bm25 then
# ranked that noise. Only content words get a vote.
_STOP = {
    "a", "an", "and", "any", "are", "as", "at", "be", "been", "but", "by",
    "can", "could", "did", "do", "does", "for", "from", "had", "has", "have",
    "how", "i", "if", "in", "is", "it", "its", "just", "me", "my", "no",
    "not", "of", "on", "or", "our", "out", "should", "so", "that", "the",
    "their", "them", "then", "there", "these", "they", "this", "to", "up",
    "am", "he", "her", "hers", "him", "his", "she", "us",
    "was", "we", "were", "what", "when", "where", "which", "who", "why",
    "will", "with", "would", "you", "your",
}


#: How far a vector hit may be before it stops counting. Without this a k-NN
#: scan returns its nearest rows for ANY query, so a full k facts came back for
#: "why is the sky blue" - and put the owner's medication in that prompt.
_MAX_VEC_DISTANCE = float(os.environ.get("JARVIS_MEMORY_MAX_DISTANCE", "1.0"))


def _share_env(name: str, default: float) -> float:
    """A number from 0 to 1 out of the environment, never an exception.

    Not float(os.environ.get(...)) like the line above: that raises at
    import on "" or "half", and an import error here is "memory layer failed
    to start". `$env:X = ""` in PowerShell sets the variable to empty, not
    unset, so empty is the realistic mistake. Anything unreadable is the
    default; anything outside 0..1 is clamped to it.
    """
    raw = os.environ.get(name, "")
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(v):
        return default
    return min(1.0, max(0.0, v))


#: The floor for WORD search (finding F3 of the 2026-09-24 memory research).
#:
#: The distance floor above only ever applied to the meaning (vector) list.
#: Every word-search hit was fused in with no cut-off at all, so a question
#: that shared ONE ordinary word with a fact got that fact: "what is my dog
#: called?" came back with "Owner's cat is called Biscuit", on nothing but
#: "called". On day one - before the meaning model has downloaded - words are
#: the only list there is, so this was the whole of recall.
#:
#: The rule: a fact must match at least this SHARE of the question's content
#: words, each word weighted by how rare it is in the store (the same idf
#: weighting bm25 uses). A rare word the question asks about ("dog") that no
#: fact contains carries most of the weight, so a fact that matches only the
#: common word next to it ("called") falls below the line. A fact matching
#: the one specific word ("Where do I live?" -> "Owner lives in Leeds") keeps
#: its full share. 0 turns the floor off (the old behaviour); 1 would demand
#: every word. The default was chosen by backend/eval_memory.py on half of
#: the golden questions and reported on the other half - backend/README.md,
#: "The memory self-test", has the table. Set JARVIS_MEMORY_MIN_WORD_SHARE to
#: change it.
_MIN_WORD_SHARE = _share_env("JARVIS_MEMORY_MIN_WORD_SHARE", 0.1)

#: Words that frame a question rather than say what it is about. They still
#: search (FTS ranks with them, exactly as before); they only do not count
#: towards the floor's share. Without this, "Where did I live BEFORE?" asked
#: the floor to find "before" in the fact about Harrogate, and "What is my
#: dog CALLED?" let the cat fact through on "called" alone. Time words are
#: here because jarvis_past.py reads them as dates; they are never in a fact
#: about the thing asked.
_FRAME = {
    "name", "names", "named", "called", "call", "kind", "sort", "type", "about",
    "ever", "now", "still", "currently", "usually", "often", "always",
    "much", "many", "long", "time", "times", "again", "also", "really",
    "actually", "exactly", "please", "jarvis", "remember", "tell", "told",
    "say", "said", "know", "knew", "think", "thought", "believe", "believed",
    "before", "previously", "formerly", "earlier", "ago", "back", "last",
    "year", "years", "month", "months", "week", "weeks", "use", "used",
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
}


#: Month names DO count towards the floor (the memory review of 2026-09-27,
#: B2). The comment above was true until memory idea 4: since then a fact
#: carries its month ("... a Pixel 8 in June 2026"), and "What phone did I
#: have in June?" weighed only "phone" - which that fact does not say - so
#: the floor dropped the one right answer. They stay in _FRAME itself,
#: which names and nicknames also read: "May", "June" and "April" must
#: never become somebody's name.
_MONTH_NAMES = {"january", "february", "march", "april", "may", "june", "july",
                "august", "september", "october", "november", "december"}
_FLOOR_FRAME = _FRAME - _MONTH_NAMES


def _floor_terms(terms) -> list:
    """The question's words that the floor weighs: not frame words (month
    names do count - _FLOOR_FRAME), not a bare year."""
    return [t for t in terms
            if t not in _FLOOR_FRAME and not re.fullmatch(r"(?:19|20)\d\d", t)]


def _words(text: str) -> set:
    """Content words, lowercased, possessives folded. For overlap tests.

    VERBATIM from memory-safety.patch, and the two details that look cosmetic
    are the whole point. Folding "'?s$" and dropping single characters is what
    stops "Mario's" splitting into {"mario", "s"} - because a bare "s" is then
    a free overlap token shared by every fact containing an apostrophe, and
    find_one's "at least two overlapping words" bar is cleared by one real
    word plus "s".

    Measured with the naive split: find_one("Mario's allergy") returned
    "Mario's editor is Vim" - the exact pair memory-safety.patch was written
    about, reproduced by a reconstruction that had dropped two lines.
    """
    out = set()
    for w in re.findall(r"[\w\-]+", str(text).lower()):
        w = re.sub(r"'?s$", "", w) or w
        if len(w) > 1 and w not in _STOP:
            out.add(w)
    return out


def _fts_terms(text: str) -> set:
    """Content words for the FTS5 MATCH query. NOT possessive-folded.

    Separate from `_words` above, and the difference is a real bug that was
    shipped. `facts_fts` is `tokenize='porter unicode61'`, so the index
    already holds Porter stems, and Porter deliberately keeps a double `s`
    ("class" stems to "class", "address" to "address"). `_words` strips one
    trailing `s` from everything - which turns "address" into "addres", a
    string Porter then stems to something the index does not contain. The
    result:

        search("email address")  ->  ['My email address is bob@exam...']
        search("address")        ->  []

    Every word ending in `ss` was unfindable on its own: class, pass,
    address, business, access, press, boss, glass. And `search` swallows
    `sqlite3.OperationalError`, so it would have stayed silent even if it
    had raised.

    Feeding the RAW token and letting Porter do the stemming is both the fix
    and the simpler rule: one stemmer, on both sides of the index. `_words`
    keeps its folding because it is used for the OVERLAP test in
    `find_one`, where both sides are folded the same way and the folding is
    what stops "Mario's" contributing a bare "s".
    """
    out = set()
    for w in re.findall(r"[\w\-]+", str(text).lower()):
        if len(w) > 1 and w not in _STOP:
            out.add(w)
    return out


def _content_words(text: str) -> list[str]:
    return sorted(_words(text))


# --------------------------------------------------------------------------
#   Embedders
# --------------------------------------------------------------------------

def quiet_onnxruntime() -> None:
    """Switch off ONNX Runtime's own trace events before a model is loaded.
    They are ON by default in Microsoft's builds (its docs/Privacy.md; on
    Windows they go to ETW and, with the owner's Windows diagnostic-data
    consent, may reach Microsoft). Rule 1: nothing about the owner leaves the
    PC. Process-wide and repeatable; a missing or older onnxruntime is
    harmless."""
    try:
        import onnxruntime
        onnxruntime.disable_telemetry_events()
    except Exception:
        pass


class Embedder:
    """The base every embedder subclasses, and the shape the store relies on.

    The shape the store relies on - nothing else is assumed:

        name       str   identifies the MODEL. Written into the meta table; a
                         change to it is what triggers the facts_vec rebuild,
                         so two different models must never share one.
        dim        int   how many floats embed() returns per text. facts_vec is
                         declared float[dim] at creation and sqlite-vec raises
                         on a mismatch.
        semantic   bool  whether these vectors mean anything. False for the
                         hash fallback, and search() checks it before
                         consulting vectors at all.
        cache_query_vectors
                   bool  may a QUESTION's vector be shared with another
                         instance of the same model? Only an embedder whose
                         `name` really identifies a model may say yes: the
                         query cache keys on (class, name), so two instances of
                         one model share one vector and nothing else does. Off
                         by default - a caller's own object has promised
                         nothing, so it is never cached or served another
                         object's vector.
        embed(ts)  ->    one vector per text, in order. A LIST in, a list of
                         lists out - never a single text.

    It exists as a real class rather than as a convention because the suites
    subclass it: `class Broken(M.Embedder)` in test_memory_safety.py and
    `class Bad(M.Embedder)` in test_embedding_guard.py are how a store gets an
    embedder that returns NaN, or the wrong width, or raises. Without the base
    class those files fail at import with AttributeError and none of their
    assertions run - which is exactly what happened.

    The defaults below are deliberately useless: a subclass that forgets to
    set `dim` should be obviously wrong, not quietly one-dimensional.
    """

    name = "base"
    dim = 0
    semantic = False
    #: Off unless the subclass promises that (class, name) identifies one
    #: model - see the attribute's line in the docstring above.
    cache_query_vectors = False

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError


class HashEmbedder(Embedder):
    """A deterministic non-semantic embedder. The fallback, not the plan.

    INFERRED. The original's fallback did not survive, but the module docstring
    that did says "DEGRADES, NEVER FAILS: if the embedding model is not
    installed or cannot download, search falls back to words alone". So there
    has to be something here that never raises.

    `semantic = False` is the important field: search() checks it before
    consulting vectors at all, so this contributes nothing to ranking and
    cannot pollute it with hash noise dressed up as meaning. status() reports
    it, so "why are my results worse" has an answer on the screen.
    """

    name = "hash-v1"
    dim = 64
    semantic = False

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            v = [0.0] * self.dim
            for w in _content_words(t):
                # zlib.crc32, not hash(). Python's hash() is seed-randomised
                # PER PROCESS, so "deterministic" was false across restarts:
                # the same text embedded to different vectors each run, and
                # because the embedder NAME stayed "hash-v1" the meta-table
                # rebuild never fired - facts_vec quietly accumulated vectors
                # from many different seeds, all marked embedded=1.
                v[zlib.crc32(w.encode()) % self.dim] += 1.0
            n = math.sqrt(sum(x * x for x in v))
            out.append([x / n for x in v] if n else v)
        return out


#: The meaning model Jarvis has always used. JARVIS_MEMORY_EMBED_MODEL names
#: another one (the "Model tryouts" group, 2026-09-28); left unset, nothing
#: about the store changes - same model, same name, same vectors.
EMBED_MODEL_DEFAULT = "BAAI/bge-small-en-v1.5"

#: What some models need written in front of a QUESTION and of a stored FACT
#: to work as their makers measured them. From the model library's own 0.8.1
#: list, which says so in each model's description (read 2026-09-28):
#: EmbeddingGemma wants "task: search result | query: " and "title: none |
#: text: "; Qwen3-Embedding wants "Instruct: <the task>\nQuery:" before a
#: question and nothing before a fact. The library itself added none of them
#: (its query_embed() was plain embed() for these models), so they are added
#: here. The default model has none, so its vectors and name are unchanged.
#:
#: REACHABILITY, 2026-10-21: the direct ONNX path copies the model list this
#: project's pinned library had (0.8.0). These two models arrived in 0.8.1,
#: which the lock deliberately never took, so a locked install could only run
#: them after a hand-install - and the direct path does not list them yet.
#: The entries are kept because the STORE's name for a model carries the
#: prefix version (EMBED_PREFIX_VERSION), so a store written by a build that
#: did run one still identifies its vectors correctly rather than silently
#: comparing them with a different model's.
EMBED_PREFIXES = {
    "google/embeddinggemma-300m": ("task: search result | query: ", "title: none | text: "),
    "Qwen/Qwen3-Embedding-0.6B": (
        "Instruct: Given a question, retrieve the saved facts that answer it\nQuery:", ""),
    "Qwen/Qwen3-Embedding-0.6B-Q": (
        "Instruct: Given a question, retrieve the saved facts that answer it\nQuery:", ""),
}
#: Bumped if the prefixes above ever change, so the store's name for the
#: model changes with them and every fact is embedded again (see _init()).
EMBED_PREFIX_VERSION = 1


def embed_model_wanted() -> str:
    """The meaning model the owner asked for (JARVIS_MEMORY_EMBED_MODEL), or
    the default."""
    return (os.environ.get("JARVIS_MEMORY_EMBED_MODEL") or "").strip() or EMBED_MODEL_DEFAULT


class EmbedModelUnavailable(Exception):
    """The model asked for is not one this build has, or cannot be loaded.
    str() is a plain sentence for the owner."""


#: Why the model asked for is not the one in use, in plain words - or "".
#: status() shows it, and it is said once in the backend's window.
_embed_refused = ""


# --------------------------------------------------------------------------
#   The ONNX models (replacing fastembed, 2026-10-21)
# --------------------------------------------------------------------------
#
# WHY THIS EXISTS. `_make_embedder` used to hand the model to the `fastembed`
# library, which opened ONNX Runtime for us. fastembed is a good library, but
# every release of it forbids Pillow 13, and Pillow 12.3.0 carries 24 security
# advisories that only Pillow 13 fixes - so the dependency had to go, not the
# ONNX Runtime underneath it. What is left is the same engine fastembed used,
# called directly: `onnxruntime` runs the model, `tokenizers` turns text into
# the model's numbers, and `huggingface_hub` fetches a model once if this PC
# does not have it yet.
#
# THE VECTORS ARE UNCHANGED, MEASURED ON THIS PC. Both models were run through
# both paths over a corpus (short facts, a question, an empty string, a text
# longer than 512 tokens, unpunctuated text) and every float32 came out
# identical - see `backend/memory_embed_golden.json`, filled in by
# `tools/gen_memory_embed_golden.py` while fastembed was still installed, and
# re-checked by `tools/check_onnx_parity.py` against the direct path.
# `OnnxEmbedder.name` is therefore the SAME model name as before, so a store
# written by fastembed is not re-embedded.
#
# WHAT fastembed DID FOR THE DEFAULT MODELS, copied exactly (read from
# fastembed 0.8.0's own files on 2026-10-21): `tokenizer.json` truncated at the
# model's own `model_max_length` (512) and padded to `[PAD]`/id 0; feed
# `input_ids` plus `attention_mask` and zero `token_type_ids` when the graph
# declares them; take `output[0]`; when it is 3-D take token 0 (CLS - the
# default meaning model is CLS-pooled, NOT mean-pooled, whatever fastembed's
# own docstring said), when 2-D use it as it is; then divide each row by
# max(its L2 norm, 1e-12). The re-ranker feeds (query, document) PAIRS with the
# tokenizer's `type_ids` and returns column 0 of the logits, with no sigmoid.
#
# WHICH MODELS. `ONNX_EMBED_MODELS` is fastembed 0.8.0's own embedding model
# list, one for one, each model's pooling and normalize flag taken from the
# class that used to run it. The two models that needed a model-specific
# recipe rather than one of those three - `jinaai/jina-embeddings-v3` (a task
# prefix per request) and `Qdrant/clip-ViT-B-32-text` (half of an image
# model) - are refused in plain words rather than run with the wrong recipe.
# `ONNX_RERANK_MODELS` is its cross-encoder list, also one for one.
#
# A model NOT in `MODEL_PINS` is downloaded and loaded without a byte check,
# exactly as fastembed left it; the two models this project actually uses keep
# the files' SHA-256 pins the security audit asked for (M8, 2026-10-18).
#
# WHERE THE MODELS LIVE. `model_cache_dir()` - unchanged, so a model fastembed
# already downloaded on this PC is found and used without a download (the
# directory is a Hugging Face cache: `models--<owner>--<name>/snapshots/<rev>/`).

#: fastembed 0.8.0's embedding models, by name: where the ONNX file lives on
#: Hugging Face, how wide it is, how token vectors are pooled ("cls" = the
#: first token, "mean" = the attention-masked average) and whether each row is
#: L2-normalized after pooling. Copied one for one from the five classes
#: fastembed ran them with (OnnxTextEmbedding, CLIPOnnxEmbedding,
#: PooledNormalizedEmbedding, PooledEmbedding, JinaEmbeddingV3).
ONNX_EMBED_MODELS = {
    "BAAI/bge-base-en": {"source": "Qdrant/fast-bge-base-en",
                         "file": "model_optimized.onnx", "dim": 768},
    "BAAI/bge-base-en-v1.5": {"source": "qdrant/bge-base-en-v1.5-onnx-q",
                              "file": "model_optimized.onnx", "dim": 768},
    "BAAI/bge-large-en-v1.5": {"source": "qdrant/bge-large-en-v1.5-onnx",
                               "file": "model.onnx", "dim": 1024},
    "BAAI/bge-small-en": {"source": "Qdrant/bge-small-en",
                          "file": "model_optimized.onnx", "dim": 384},
    "BAAI/bge-small-en-v1.5": {"source": "Qdrant/bge-small-en-v1.5-onnx-Q",
                               "file": "model_optimized.onnx", "dim": 384},
    "BAAI/bge-small-zh-v1.5": {"source": "Qdrant/bge-small-zh-v1.5",
                               "file": "model_optimized.onnx", "dim": 512},
    "mixedbread-ai/mxbai-embed-large-v1": {
        "source": "mixedbread-ai/mxbai-embed-large-v1",
        "file": "onnx/model.onnx", "dim": 1024},
    "snowflake/snowflake-arctic-embed-xs": {
        "source": "snowflake/snowflake-arctic-embed-xs",
        "file": "onnx/model.onnx", "dim": 384},
    "snowflake/snowflake-arctic-embed-s": {
        "source": "snowflake/snowflake-arctic-embed-s",
        "file": "onnx/model.onnx", "dim": 384},
    "snowflake/snowflake-arctic-embed-m": {
        "source": "Snowflake/snowflake-arctic-embed-m",
        "file": "onnx/model.onnx", "dim": 768},
    "snowflake/snowflake-arctic-embed-m-long": {
        "source": "snowflake/snowflake-arctic-embed-m-long",
        "file": "onnx/model.onnx", "dim": 768},
    "snowflake/snowflake-arctic-embed-l": {
        "source": "snowflake/snowflake-arctic-embed-l",
        "file": "onnx/model.onnx", "dim": 1024},
    "jinaai/jina-clip-v1": {"source": "jinaai/jina-clip-v1",
                            "file": "onnx/text_model.onnx", "dim": 768},
    "sentence-transformers/all-MiniLM-L6-v2": {
        "source": "qdrant/all-MiniLM-L6-v2-onnx",
        "file": "model.onnx", "dim": 384,
        "pool": "mean", "normalize": True},
    "jinaai/jina-embeddings-v2-base-en": {
        "source": "xenova/jina-embeddings-v2-base-en",
        "file": "onnx/model.onnx", "dim": 768,
        "pool": "mean", "normalize": True},
    "jinaai/jina-embeddings-v2-small-en": {
        "source": "xenova/jina-embeddings-v2-small-en",
        "file": "onnx/model.onnx", "dim": 512,
        "pool": "mean", "normalize": True},
    "jinaai/jina-embeddings-v2-base-de": {
        "source": "jinaai/jina-embeddings-v2-base-de",
        "file": "onnx/model_fp16.onnx", "dim": 768,
        "pool": "mean", "normalize": True},
    "jinaai/jina-embeddings-v2-base-code": {
        "source": "jinaai/jina-embeddings-v2-base-code",
        "file": "onnx/model.onnx", "dim": 768,
        "pool": "mean", "normalize": True},
    "jinaai/jina-embeddings-v2-base-zh": {
        "source": "jinaai/jina-embeddings-v2-base-zh",
        "file": "onnx/model.onnx", "dim": 768,
        "pool": "mean", "normalize": True},
    "jinaai/jina-embeddings-v2-base-es": {
        "source": "jinaai/jina-embeddings-v2-base-es",
        "file": "onnx/model.onnx", "dim": 768,
        "pool": "mean", "normalize": True},
    "thenlper/gte-base": {"source": "thenlper/gte-base",
                          "file": "onnx/model.onnx", "dim": 768,
                          "pool": "mean", "normalize": True},
    "thenlper/gte-large": {"source": "qdrant/gte-large-onnx",
                           "file": "model.onnx", "dim": 1024,
                           "pool": "mean", "normalize": True},
    "nomic-ai/nomic-embed-text-v1.5": {
        "source": "nomic-ai/nomic-embed-text-v1.5",
        "file": "onnx/model.onnx", "dim": 768,
        "pool": "mean", "normalize": False},
    "nomic-ai/nomic-embed-text-v1.5-Q": {
        "source": "nomic-ai/nomic-embed-text-v1.5",
        "file": "onnx/model_quantized.onnx", "dim": 768,
        "pool": "mean", "normalize": False},
    "nomic-ai/nomic-embed-text-v1": {
        "source": "nomic-ai/nomic-embed-text-v1",
        "file": "onnx/model.onnx", "dim": 768,
        "pool": "mean", "normalize": False},
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2": {
        "source": "qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q",
        "file": "model_optimized.onnx", "dim": 384,
        "pool": "mean", "normalize": False},
    "sentence-transformers/paraphrase-multilingual-mpnet-base-v2": {
        "source": "xenova/paraphrase-multilingual-mpnet-base-v2",
        "file": "onnx/model.onnx", "dim": 768,
        "pool": "mean", "normalize": False},
    "intfloat/multilingual-e5-large": {
        "source": "qdrant/multilingual-e5-large-onnx",
        "file": "model.onnx", "dim": 1024,
        "pool": "mean", "normalize": False},
}

#: fastembed 0.8.0's cross-encoder re-rankers, by name. Every one takes
#: (query, document) pairs and answers with the first column of its logits.
ONNX_RERANK_MODELS = {
    "Xenova/ms-marco-MiniLM-L-6-v2": {
        "source": "Xenova/ms-marco-MiniLM-L-6-v2", "file": "onnx/model.onnx"},
    "Xenova/ms-marco-MiniLM-L-12-v2": {
        "source": "Xenova/ms-marco-MiniLM-L-12-v2", "file": "onnx/model.onnx"},
    "BAAI/bge-reranker-base": {
        "source": "BAAI/bge-reranker-base", "file": "onnx/model.onnx"},
    "jinaai/jina-reranker-v1-tiny-en": {
        "source": "jinaai/jina-reranker-v1-tiny-en",
        "file": "onnx/model.onnx"},
    "jinaai/jina-reranker-v1-turbo-en": {
        "source": "jinaai/jina-reranker-v1-turbo-en",
        "file": "onnx/model.onnx"},
    "jinaai/jina-reranker-v2-base-multilingual": {
        "source": "jinaai/jina-reranker-v2-base-multilingual",
        "file": "onnx/model.onnx"},
}

#: The two files this project's own models are checked against, by SHA-256,
#: taken from the Hugging Face repositories on 2026-10-18 (the security
#: audit's supply-chain finding M8). A download checks sizes and hub blob ids,
#: not a cryptographic hash; this is the check that the bytes loaded are the
#: bytes measured. A different model the owner chooses
#: (JARVIS_MEMORY_EMBED_MODEL / _RERANK_MODEL) has no pin here and is left to
#: the downloader's own checks, exactly as it was under fastembed.
MODEL_PINS = {
    "BAAI/bge-small-en-v1.5": {
        "source": "Qdrant/bge-small-en-v1.5-onnx-Q",
        "file": "model_optimized.onnx",
        "sha256": "51f1bd0addd6e859e42c2c8021a5e5461385bb676a649f4b269aa445449f2431"},
    "Xenova/ms-marco-MiniLM-L-6-v2": {
        "source": "Xenova/ms-marco-MiniLM-L-6-v2",
        "file": "onnx/model.onnx",
        "sha256": "c623d0bcb99f4622beb413eaef00cfbe5db20df9f1dd982da4b4f26022881870"},
}

#: How many texts one ONNX pass takes for the meaning model, and how many
#: (query, document) pairs one pass takes for the re-ranker - fastembed's own
#: defaults (`onnx_embedding.py:265` and `onnx_text_cross_encoder.py:163`).
EMBED_BATCH = 256
RERANK_BATCH = 64

#: The files a cached model must have beside its ONNX file to be loaded.
_MODEL_SIDE_FILES = ("config.json", "tokenizer.json",
                     "tokenizer_config.json", "special_tokens_map.json")

#: Setting any of these to a true value stops the downloader from touching the
#: network; a model already in the cache still loads (huggingface_hub's own
#: offline switches, honoured here so a suite run or an offline PC cannot hang).
_OFFLINE_ENV = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE")

_TRUE = ("1", "true", "yes", "on")


def _offline() -> bool:
    return any(str(os.environ.get(name, "")).strip().lower() in _TRUE
               for name in _OFFLINE_ENV)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _hf_cache_root(source: str) -> Path:
    """`model_cache_dir()/models--<owner>--<name>`, as Hugging Face names it.

    The name on disk can differ in CASE between fastembed versions (0.8.0
    asks for `qdrant/...`, the pin records `Qdrant/...`), and Windows would
    not care while Linux would - so a case-insensitive match is used before
    falling back to the exact name.
    """
    wanted = source.replace("/", "--")
    root = Path(model_cache_dir()) / f"models--{wanted}"
    if root.is_dir():
        return root
    try:
        for candidate in sorted(Path(model_cache_dir()).glob("models--*")):
            if candidate.name.lower() == root.name.lower():
                return candidate
    except OSError:
        pass
    return root


def _snapshot_root(model_file: Path, rel: str) -> Path:
    """The `snapshots/<revision>/` folder holding a model file."""
    root = model_file
    for _ in Path(rel).parts:
        root = root.parent
    return root


def _cached_snapshot(spec: dict) -> Optional[Path]:
    """The newest cached copy of a model that has every file it needs, or None."""
    root = _hf_cache_root(spec["source"])
    try:
        hits = sorted(root.glob(f"snapshots/*/{spec['file']}"))
    except OSError:
        return None
    for hit in reversed(hits):
        snapshot = _snapshot_root(hit, spec["file"])
        if all((snapshot / name).is_file() for name in _MODEL_SIDE_FILES):
            return snapshot
    return None


def _lockdown_on() -> bool:
    """Lockdown (jarvis_asks_first.py): False without that module; True if it
    cannot be read. A model download starts by itself and has no card, so under
    Lockdown it does not happen."""
    try:
        import jarvis_asks_first
    except ImportError:
        return False
    try:
        return bool(jarvis_asks_first.lockdown_on())
    except Exception:                                       # noqa: BLE001
        return True


def _download_snapshot(model: str, spec: dict) -> Path:
    """Fetch a model once from Hugging Face, or refuse in plain words."""
    if _offline():
        raise EmbedModelUnavailable(
            f"The memory search model {model!r} is not on this PC, and "
            "downloads are switched off (HF_HUB_OFFLINE is set), so it was "
            "not used.")
    if _lockdown_on():
        # Only a model that is NOT here gets this far (_ensure_snapshot), so one
        # already downloaded keeps working under Lockdown.
        raise EmbedModelUnavailable(
            f"The memory search model {model!r} is not on this PC, and "
            "Lockdown is on, so it was not downloaded. Memory search goes by "
            "words alone until you turn Lockdown off (on the PC, Settings, "
            "What asks first) and restart Atlas.")
    try:
        from huggingface_hub import snapshot_download
        snapshot = snapshot_download(
            repo_id=spec["source"],
            cache_dir=model_cache_dir(),
            allow_patterns=list(_MODEL_SIDE_FILES) + [spec["file"]],
        )
    except Exception as exc:  # noqa: BLE001 - every failure is words-only search
        raise EmbedModelUnavailable(
            f"The memory search model {model!r} could not be downloaded "
            f"({type(exc).__name__}), so it was not used. Words alone are "
            "used until it can be fetched.") from None
    return Path(str(snapshot))


def _verify_model_pin(model: str, snapshot: Path) -> None:
    """Refuse a pinned model whose bytes do not match its pin, in plain words."""
    pin = MODEL_PINS.get(model)
    if not pin:
        return
    path = snapshot / pin["file"]
    try:
        got = _sha256_file(path)
    except OSError as exc:
        raise EmbedModelUnavailable(
            f"The memory search model {model!r} on this PC could not be read "
            f"({type(exc).__name__}), so it was not used.") from None
    if got.lower() != pin["sha256"].lower():
        raise EmbedModelUnavailable(
            f"The memory search model {model!r} on this PC does not match its "
            f"pinned SHA-256, so it was not used. Delete {path.parent} and let "
            "Jarvis download it again; nothing was loaded from the changed "
            "bytes.")


def _ensure_snapshot(model: str, spec: dict) -> Path:
    """The model's folder on this PC, cached or fetched once, then pin-checked.

    A cached copy is used with NO network call at all (fastembed re-validated
    it online on every start, which made an offline PC wait for a timeout).
    """
    snapshot = _cached_snapshot(spec)
    if snapshot is None:
        snapshot = _download_snapshot(model, spec)
    _verify_model_pin(model, snapshot)
    return snapshot


def _load_tokenizer(model_dir: Path):
    """The model's own tokenizer, configured the way fastembed configured it."""
    from tokenizers import Tokenizer

    with open(model_dir / "config.json", encoding="utf-8") as handle:
        config = json.load(handle)
    with open(model_dir / "tokenizer_config.json", encoding="utf-8") as handle:
        tokenizer_config = json.load(handle)
    with open(model_dir / "special_tokens_map.json", encoding="utf-8") as handle:
        tokens_map = json.load(handle)

    if "model_max_length" not in tokenizer_config:
        max_context = tokenizer_config["max_length"]
    elif "max_length" not in tokenizer_config:
        max_context = tokenizer_config["model_max_length"]
    else:
        max_context = min(tokenizer_config["model_max_length"],
                          tokenizer_config["max_length"])

    tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=max_context)
    if not tokenizer.padding:
        tokenizer.enable_padding(
            pad_id=config.get("pad_token_id", 0),
            pad_token=tokenizer_config["pad_token"])
    for token in tokens_map.values():
        if isinstance(token, str):
            tokenizer.add_special_tokens([token])
    return tokenizer


def _pool_and_normalize(raw, attention_mask, spec: dict):
    """Turn a model's raw output into one vector per text, as fastembed did."""
    import numpy as np

    if getattr(raw, "ndim", 0) == 3:
        if spec.get("pool") == "mean":
            if attention_mask is None:
                raise ValueError("mean pooling needs an attention mask")
            mask = np.asarray(attention_mask, dtype="float32")[..., None]
            counts = np.maximum(mask.sum(axis=1), 1e-9)
            vectors = (raw * mask).sum(axis=1) / counts
        else:
            vectors = raw[:, 0]
    elif getattr(raw, "ndim", 0) == 2:
        vectors = raw
    else:
        raise ValueError(f"unsupported model output shape {getattr(raw, 'shape', None)}")

    if spec.get("normalize", True):
        norm = np.linalg.norm(vectors, ord=2, axis=1, keepdims=True)
        norm = np.maximum(norm, 1e-12)
        vectors = vectors / norm
    return vectors


class _OnnxBackend:
    """One loaded ONNX model: the session, the tokenizer, and one way to run it.

    The ONLY place this module talks to onnxruntime or tokenizers. It is a
    separate object so the suites can replace it with a stand-in (through
    `_backend_for` below) without downloading a model or importing the engine.
    """

    def __init__(self, model: str, spec: dict, *, rerank: bool) -> None:
        try:
            import numpy as np
            import onnxruntime as ort
        except Exception:  # noqa: BLE001 - a missing engine means words-only search
            raise EmbedModelUnavailable(
                "the memory search needs the onnxruntime and tokenizers "
                "packages, and one of them is not installed, so meaning search "
                "is off and words alone are used.") from None
        self._np = np
        self.model = model
        self.spec = dict(spec)
        self.rerank = bool(rerank)
        self.snapshot = _ensure_snapshot(model, spec)
        try:
            self.tokenizer = _load_tokenizer(self.snapshot)
        except Exception as exc:  # noqa: BLE001 - words-only rather than a crash
            raise EmbedModelUnavailable(
                f"The memory search model {model!r} on this PC is missing a "
                f"tokenizer file ({type(exc).__name__}), so it was not used.") from None

        options = ort.SessionOptions()
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        # CPU on purpose: docs/MODEL-TOPOLOGY.md keeps the embedder off the
        # graphics cards, and this is the provider every Windows PC has.
        self.session = ort.InferenceSession(
            str(self.snapshot / spec["file"]),
            providers=["CPUExecutionProvider"],
            sess_options=options)
        self.input_names = {node.name for node in self.session.get_inputs()}
        self.dim = 0 if self.rerank else int(spec.get("dim") or 0)

    def _feed(self, encodings) -> dict:
        np = self._np
        feed = {"input_ids": np.array([e.ids for e in encodings], dtype=np.int64)}
        if "attention_mask" in self.input_names:
            feed["attention_mask"] = np.array(
                [e.attention_mask for e in encodings], dtype=np.int64)
        if "token_type_ids" in self.input_names:
            if self.rerank:
                feed["token_type_ids"] = np.array(
                    [e.type_ids for e in encodings], dtype=np.int64)
            else:
                feed["token_type_ids"] = np.array(
                    [np.zeros(len(e.ids), dtype=np.int64) for e in encodings],
                    dtype=np.int64)
        return feed

    def embed_texts(self, texts: list) -> list:
        """One pooled, normalized vector per text, in order."""
        out = []
        for start in range(0, len(texts), EMBED_BATCH):
            batch = list(texts[start:start + EMBED_BATCH])
            encoded = self.tokenizer.encode_batch(batch)
            feed = self._feed(encoded)
            raw = self.session.run(None, feed)[0]
            vectors = _pool_and_normalize(
                raw, feed.get("attention_mask"), self.spec)
            out.extend([[float(x) for x in row] for row in vectors])
        return out

    def score_pairs(self, query: str, texts: list) -> list:
        """One score per (query, text) pair, in order; higher answers better."""
        scores = []
        for start in range(0, len(texts), RERANK_BATCH):
            batch = list(texts[start:start + RERANK_BATCH])
            encoded = self.tokenizer.encode_batch([(query, text) for text in batch])
            feed = self._feed(encoded)
            raw = self.session.run(None, feed)[0]
            scores.extend([float(row[0]) for row in raw])
        return scores


def _backend_for(model: str, spec: dict, *, rerank: bool):
    """The one seam the suites replace, so nothing downloads in a test run."""
    return _OnnxBackend(model, spec, rerank=rerank)


class OnnxEmbedder(Embedder):
    """The real one, on ONNX Runtime directly (was fastembed's TextEmbedding).

    THE GUARD IS THE POINT. embedding-guard.patch found that a model that
    returned NaN - which they do, on an empty string or a pathological input -
    wrote a row nothing could ever find again. Checked here, at the only place
    vectors are produced.

    A model other than the default must be one this build's `ONNX_EMBED_MODELS`
    lists, or this refuses it with EmbedModelUnavailable (a plain sentence)
    before anything is downloaded or loaded. Its name in the store carries the
    prefix version when it uses prefixes, so a change of prefixes counts as a
    change of model: the store then embeds every fact again (never a mix -
    MemoryStore._init() compares the name, not the width). Keeping the name
    the same as fastembed's for the default model is deliberate: measured
    bit-identical vectors, so no fact is re-embedded by this change.

    The ONE embedder that opts in to the shared question cache: its `name` is
    the model (plus the prefix version), so two instances - the memory store's
    and jarvis_documents' - may share one question's vector. See
    `_embed_query` below.
    """

    semantic = True
    cache_query_vectors = True

    def __init__(self, model: Optional[str] = None) -> None:
        model = (model or embed_model_wanted()).strip()
        spec = ONNX_EMBED_MODELS.get(model)
        if spec is None:
            raise EmbedModelUnavailable(
                f"The memory search model {model!r} is not one this build can "
                "run, so it was not used. Remove JARVIS_MEMORY_EMBED_MODEL to "
                f"use {EMBED_MODEL_DEFAULT!r}, the model Jarvis uses by default.")
        quiet_onnxruntime()
        self._b = _backend_for(model, spec, rerank=False)
        self._q, self._d = EMBED_PREFIXES.get(model, ("", ""))
        self.name = model if not (self._q or self._d) else \
            f"{model}+prefixes-{EMBED_PREFIX_VERSION}"
        probe = self._d + "probe" if self._d else "probe"
        self.dim = len(self._b.embed_texts([probe])[0])

    def _vectors(self, texts) -> list[list[float]]:
        out: list[list[float]] = []
        vectors = self._b.embed_texts(list(texts))
        for vec in vectors:
            # Zero rather than NaN. The caller (_embed_rows) drops non-finite
            # vectors; returning the wrong LENGTH here would corrupt the vec0
            # table instead, which is worse.
            out.append(list(vec) if _usable_vector(vec, self.dim) else [0.0] * self.dim)
        return out

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Facts, and anything compared with facts."""
        return self._vectors([self._d + t for t in texts] if self._d else texts)

    def embed_query(self, texts: list[str]) -> list[list[float]]:
        """A question to search with. The same as embed() for the default."""
        return self._vectors([self._q + t for t in texts] if self._q else texts)


#: How many distinct (model, question) vectors the question cache holds. One
#: turn can ask the same question of several stores - memory, then the folders
#: - and each store used to pay for its own ONNX pass. 256 distinct questions
#: is far more than a turn asks, and one vector is a few hundred floats.
QUERY_CACHE_SIZE = 256

#: Which embedder may answer for each cached (class, model name). Kept outside
#: the lru_cache because the cache is keyed by the model's identity, not by the
#: instance: that is what lets the memory store and the documents store - two
#: OnnxEmbedder instances of one model - share a question's vector. An entry
#: only holds one reference per model, so this stays tiny.
_QUERY_EMBEDDERS: dict = {}
_QUERY_LOCK = threading.Lock()


def _query_cache_key(embedder):
    """(class, model name) for an embedder that opted in, else None.

    `Embedder.name`'s contract is that it identifies the MODEL, so two
    instances of one class with one name compute one question's vector. An
    embedder that did not opt in (`cache_query_vectors`) has promised nothing -
    a caller's own object keeps its own behaviour, uncached and unshared.
    """
    if not getattr(embedder, "cache_query_vectors", False):
        return None
    name = str(getattr(embedder, "name", "") or "").strip()
    if not name:
        return None
    return (type(embedder), name)


def _query_vector_of(embedder, query: str) -> tuple:
    """The one place a question's vector is computed, in the same order
    jarvis_documents has always used: embed_query() where there is one."""
    fn = getattr(embedder, "embed_query", None)
    return tuple(float(x) for x in
                 (fn if callable(fn) else embedder.embed)([query])[0])


@lru_cache(maxsize=QUERY_CACHE_SIZE)
def _query_vector_cached(key, query: str) -> tuple:
    """One question's vector for one model, computed once. `key` identifies the
    model; the embedder that first asked stays registered so a later store with
    the same model can be answered from here (see `_QUERY_EMBEDDERS`)."""
    with _QUERY_LOCK:
        embedder = _QUERY_EMBEDDERS.get(key)
    if embedder is None:
        # _clear_query_cache() ran between the registration and this lookup
        # (another thread choosing a model). The caller computes it directly.
        raise LookupError("the embedder for this cached question vector is gone")
    return _query_vector_of(embedder, query)


def _embed_query(embedder, query: str):
    """One question's vector, computed once per (model, normalized question).

    Opt 5.1 of the 2026-10-20 work order. The same question is asked of memory
    and then of the folders in one turn; before this cache each store ran its
    own ONNX pass for it (measured in the suite: two passes for one question).
    The cache is keyed by the MODEL, so a change of model can never be served
    the old model's vector, and `_make_embedder()` clears it when a model is
    chosen again.

    The cached value is a tuple, and every caller gets a fresh list, so nothing
    outside can mutate what a later search is served. An embedder that has not
    opted in (`_query_cache_key` returns None) is not cached at all.
    """
    normalized = " ".join(str(query).split())
    key = _query_cache_key(embedder)
    if key is None or not normalized:
        return _query_vector_of(embedder, normalized)
    with _QUERY_LOCK:
        _QUERY_EMBEDDERS.setdefault(key, embedder)
    try:
        return list(_query_vector_cached(key, normalized))
    except LookupError:
        return _query_vector_of(embedder, normalized)


def _clear_query_cache() -> None:
    """Forget every cached question vector. Called when the MODEL may have
    changed (`_make_embedder`), and by the suites that pin the cache."""
    _query_vector_cached.cache_clear()
    with _QUERY_LOCK:
        _QUERY_EMBEDDERS.clear()


def _query_cache_info() -> tuple:
    """(hits, misses, size, maxsize) - the suite that pins the cache."""
    info = _query_vector_cached.cache_info()
    return (info.hits, info.misses, info.currsize, info.maxsize)


def _say_refused(why: str) -> None:
    global _embed_refused
    _embed_refused = why
    try:
        instead = ("" if embed_model_wanted() == EMBED_MODEL_DEFAULT
                   else f" Using {EMBED_MODEL_DEFAULT} instead.")
        print(f"  memory     {why}{instead}", file=sys.stderr)
    except Exception:
        pass


def _make_embedder():
    """The best available, never an exception.

    JARVIS_MEMORY_EMBED_MODEL naming a model this build does not have (or one
    that cannot be loaded) is REFUSED in plain words - said once, and in
    status() - and the default model is used instead, never a silent drop to
    words only.

    Choosing an embedder is choosing a MODEL, so any cached question vector
    from the previous one is forgotten here: the cache is keyed by the model,
    but this also releases the old model's embedder reference."""
    _clear_query_cache()
    if os.environ.get("JARVIS_NO_EMBED"):
        return HashEmbedder()
    wanted = embed_model_wanted()
    try:
        return OnnxEmbedder(wanted)
    except EmbedModelUnavailable as exc:
        _say_refused(str(exc))
    except Exception as exc:
        if wanted == EMBED_MODEL_DEFAULT:
            return HashEmbedder()
        _say_refused(f"The memory search model {wanted!r} could not be loaded "
                     f"({type(exc).__name__}), so it was not used.")
    try:
        return OnnxEmbedder(EMBED_MODEL_DEFAULT)
    except Exception:
        return HashEmbedder()


# --------------------------------------------------------------------------
#   The re-ranker (memory idea 1, docs/MEMORY-RESEARCH-2026-09-26.md)
# --------------------------------------------------------------------------
#
# Search makes three lists - words, meaning, people - and merges them by
# rank (RRF, in search()). A re-ranker reads the question and each
# candidate fact TOGETHER and scores how well the fact answers it, which a
# rank formula cannot do. Chat recall (jarvis_past.recall) asks for it: the
# top RERANK_POOL facts search found are re-ordered, and the first k go to
# the model as before. It never adds a fact, never drops one that would
# have been in the pool, never changes k or either floor, and never touches
# find_one(), corrections or anything that writes.
#
# The model is the cross-encoder `Xenova/ms-marco-MiniLM-L-6-v2`
# (Apache-2.0, about 80 MB, English only - like the meaning model), the
# default of Hindsight (MIT). It runs on the processor, on this PC, through
# the same direct ONNX Runtime path the meaning model uses; the model is
# downloaded once, the way the meaning model is.
#
# OFF BY DEFAULT (2026-09-26, the owner's rule: a change is kept only once
# the memory self-test shows it helps). It has only been measured as a
# word-overlap stand-in, which proves the wiring, not a gain, so the backend
# does not load it until JARVIS_MEMORY_RERANK=1. The self-test
# (`eval_memory.py --reranker auto`, the default) still loads the real
# model and measures it, whatever the setting.
#
# FAILS SOFT. When it is on, the model is loaded on a background thread the
# first time recall asks - never on the chat's own thread - and until it is
# ready, recall is exactly what it was. If it cannot load (no onnxruntime or
# tokenizers, no download), recall stays as it was for good, and that is said
# ONCE (the audit log and the backend's window, and status()). Once it is
# loaded, a chat's recall WAITS for it, up to RERANK_BUDGET_S seconds (1.5 s);
# a re-rank slower than that is not waited for any longer and that question
# gets the merged order.

RERANK_MODEL_DEFAULT = "Xenova/ms-marco-MiniLM-L-6-v2"
#: JARVIS_MEMORY_RERANK_MODEL names another of this build's re-rankers (the
#: "Model tryouts" group, 2026-09-28) - for the self-test's tryout, or for
#: real once the self-test shows it helps. Unset: the default above.
RERANK_MODEL = (os.environ.get("JARVIS_MEMORY_RERANK_MODEL") or "").strip() \
    or RERANK_MODEL_DEFAULT


def _env_int(name: str, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(os.environ.get(name) or default)))
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float, lo: float, hi: float) -> float:
    try:
        v = float(os.environ.get(name) or default)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, v)) if math.isfinite(v) else default


#: How many of search's facts the re-ranker re-orders ("the top ~20").
RERANK_POOL = _env_int("JARVIS_MEMORY_RERANK_POOL", 20, 1, 100)
#: The longest a question waits for the re-ranker, in seconds.
RERANK_BUDGET_S = _env_float("JARVIS_MEMORY_RERANK_BUDGET", 1.5, 0.05, 10.0)
#: Off unless JARVIS_MEMORY_RERANK is 1/on/true/yes (see above).
_RERANK_ON = os.environ.get("JARVIS_MEMORY_RERANK", "0").strip().lower() in (
    "1", "on", "true", "yes")
#: The apps show it after "off - ", so it is plain words, not a setting's name
#: and no repo path (a phone cannot open one; docs/MEMORY-SCOREBOARD.md has the one
#: line that turns it on).
RERANK_OFF_WHY = "not switched on until the memory self-test on this PC shows it helps"


def _quiet_recall_switch() -> bool:
    """The owner's "Quieter recall" switch (jarvis_smart_memory, 2026-12-13):
    ON turns the re-ranker AND its "stay quiet" gate on together, without
    the environment variables. Off unless the owner turned it on; never
    raises."""
    try:
        import jarvis_smart_memory as SM
        return bool(SM.enabled("quiet_recall"))
    except Exception:
        return False


def _rerank_on() -> bool:
    return bool(_RERANK_ON) or _quiet_recall_switch()

# The "stay quiet" gate (the memory review of 2026-12-06, fix 2). The
# re-ranker above only RE-ORDERS: on a question memory cannot answer, the
# five best of a bad lot still go to the model - the self-test measured about
# 1.5 unrelated facts per "don't know" question, and nearly always a wrong one
# at 10,000 facts. Research (OP-Bench, 2026; "the hidden costs of
# personalization", 2026) names exactly that - personal facts dragged into an
# answer that did not need them - as the main way memory makes answers worse.
#
# With the gate on, a fact the re-ranker scored below RERANK_MIN is DROPPED
# from chat recall, and when none pass, the chat gets no recalled facts at
# all. It only ever removes: it never adds a fact, never touches a pinned
# ("Always keep in mind") fact - with_profile() adds those after search - and
# never touches find_one(), the owner's lists, corrections or anything that
# writes. It acts only when the re-ranker really scored this question: no
# re-ranker loaded, a slow or busy one, or a failure is the old list, exactly
# (fail soft, like the re-ranker itself).
#
# OFF BY DEFAULT, like the re-ranker and for the same reason: the threshold
# must be chosen on this PC's own self-test (eval_memory.py sweeps it, picks
# it on half the questions and reports it on the other half). It needs the
# re-ranker on too. JARVIS_MEMORY_QUIET_GATE=1 turns it on, and
# JARVIS_MEMORY_RERANK_MIN sets the threshold the self-test chose. 0.0 is the
# usual "relevant / not relevant" point of an MS MARCO cross-encoder's raw
# score, and only a starting guess.
RERANK_MIN = _env_float("JARVIS_MEMORY_RERANK_MIN", 0.0, -50.0, 50.0)
_QUIET_GATE = os.environ.get("JARVIS_MEMORY_QUIET_GATE", "0").strip().lower() in (
    "1", "on", "true", "yes")
QUIET_GATE_OFF_WHY = ("not switched on until the memory self-test on this PC "
                      "shows it helps")


def _quiet_gate_on() -> bool:
    return bool(_QUIET_GATE) or _quiet_recall_switch()

# "Said again" as a tie-breaker (milestone 12, docs/AUDIT-2026-09-28-REPO-REFS.md
# section 6). When chat recall's merged ranking (RRF) gives two or more of the
# facts it chose EXACTLY the same score - and the re-ranker, if it ran, the
# same score too - the fact the owner has said again more often goes first.
# Nothing else: it runs on the final list, so the same facts come back, the
# same number of them; it never moves a fact past one the ranking put clearly
# above it, and it never hides, fades or drops anything (the memory research:
# "recency as a small tie-break is fine; hiding is not"). Chat recall asks for
# it (search(said_again=True), through jarvis_past.recall); find_one(),
# corrections and anything that writes never do.
#
# OFF BY DEFAULT, like the re-ranker: kept only if the memory self-test on
# the PC shows it helps. JARVIS_MEMORY_SAID_AGAIN_TIEBREAK=1 turns it on.
_SAID_AGAIN_TIEBREAK = os.environ.get(
    "JARVIS_MEMORY_SAID_AGAIN_TIEBREAK", "0").strip().lower() in ("1", "on", "true", "yes")
#: Two fused (or re-ranker) scores closer than this are "the same score" -
#: float noise only (two neighbouring RRF ranks differ by about 1e-4, and
#: a real difference between two fused sums is many orders above this).
_TIE_EPS = 1e-12


class Reranker:
    """The shape the store relies on: `name`, and score(query, texts) - one
    number per text, in order, higher = answers the question better."""

    name = "base"

    def score(self, query: str, texts: list) -> list:
        raise NotImplementedError


class OnnxReranker(Reranker):
    """The cross-encoder, on ONNX Runtime directly (was fastembed's)."""

    def __init__(self, model: str = RERANK_MODEL) -> None:
        model = (model or RERANK_MODEL).strip()
        spec = ONNX_RERANK_MODELS.get(model)
        if spec is None:
            raise EmbedModelUnavailable(
                f"the re-ranking model {model!r} is not one this build can run - "
                "remove JARVIS_MEMORY_RERANK_MODEL to use "
                f"{RERANK_MODEL_DEFAULT!r}")
        quiet_onnxruntime()
        self._b = _backend_for(model, spec, rerank=True)
        self.name = model
        # Load it now, not on a question: a bad model is refused before recall
        # ever waits on it.
        self._b.score_pairs("probe", ["probe"])

    def score(self, query: str, texts: list) -> list:
        return self._b.score_pairs(query, list(texts))


_rr_lock = threading.Lock()
_rr_busy = threading.Lock()
_rr: dict = {"state": "not started", "model": None, "why": "", "said": False,
             "slow": 0, "used": 0}


def _rr_say_once(why: str) -> None:
    """Said once per process: in the audit log and the backend's window.
    Recall carries on as it was."""
    if _rr["said"]:
        return
    _rr["said"] = True
    try:
        if fw is not None:
            fw.audit_log("memory.rerank_off", {"why": why[:200]})
    except Exception:
        pass
    try:
        print(f"  memory     the re-ranker is off ({why}); recall works as before",
              file=sys.stderr)
    except Exception:
        pass


def _rr_load(factory) -> None:
    """Load it; only a load still wanted ("loading") changes the state, so a
    set_reranker() made meanwhile is never overwritten."""
    try:
        m = factory()
        with _rr_lock:
            if _rr["state"] == "loading":
                _rr.update(state="ready", model=m, why="")
    except Exception as exc:
        why = (str(exc) if isinstance(exc, EmbedModelUnavailable) else
               f"{type(exc).__name__}: the memory search packages are not installed"
               if isinstance(exc, ImportError) else
               f"{type(exc).__name__}: the re-ranking model could not be loaded")
        with _rr_lock:
            if _rr["state"] != "loading":
                return
            _rr.update(state="off", model=None, why=why)
        _rr_say_once(why)


def reranker(*, wait: bool = False):
    """The loaded re-ranker, or None. The first call starts loading it on a
    background thread and returns None at once (`wait=True` loads it on this
    thread instead). Off (JARVIS_MEMORY_RERANK not 1): nothing is loaded,
    and only one set with set_reranker() - the self-test's - is used."""
    with _rr_lock:
        st = _rr["state"]
        if st == "ready":
            return _rr["model"]
        if st != "not started" or not _rerank_on():
            return None
        _rr["state"] = "loading"
    if wait:
        _rr_load(OnnxReranker)
        return _rr["model"]
    threading.Thread(target=_rr_load, args=(OnnxReranker,), daemon=True,
                     name="jarvis-memory-reranker").start()
    return None


def set_reranker(model) -> None:
    """Use this re-ranker (a Reranker, or None for none at all). For the
    self-test's stand-in and the tests; the backend never calls it."""
    with _rr_lock:
        if model is None:
            _rr.update(state="off", model=None, why="switched off here")
        else:
            _rr.update(state="ready", model=model, why="")


def reranker_status() -> dict:
    """{"state": "on" | "loading" | "off" | "not started", "model", "why",
    "used", "slow", "quiet_gate"} - for status(). Never the words of
    anything. `quiet_gate` is the "stay quiet" gate: {"on", "min",
    "dropped", "silenced"} - how many facts it held back, and on how many
    questions it held back every one."""
    with _rr_lock:
        gate_on = _quiet_gate_on()
        gate = {"on": gate_on, "min": RERANK_MIN,
                "dropped": _rr.get("gate_dropped", 0),
                "silenced": _rr.get("gate_silenced", 0)}
        if not gate_on:
            gate["why"] = QUIET_GATE_OFF_WHY
        st = _rr["state"]
        if not _rerank_on() and st != "ready":
            return {"state": "off", "model": None, "why": RERANK_OFF_WHY,
                    "used": _rr["used"], "quiet_gate": gate}
        out = {"state": "on" if st == "ready" else st,
               "model": getattr(_rr["model"], "name", None), "why": _rr["why"],
               "used": _rr["used"], "quiet_gate": gate}
        if _rr["slow"]:
            out["slow"] = _rr["slow"]
        return out


def quiet_gate(facts: list, scores: dict, floor: Optional[float] = None) -> list:
    """The facts whose re-ranker score is at or above `floor` (RERANK_MIN
    when not given), in their order. A fact with no score - which only
    happens if the caller passes a fact the re-ranker never saw - is KEPT:
    the gate drops only what it measured as unrelated. Counts what it held
    back for reranker_status(). Never raises; on anything wrong the list as
    it was."""
    try:
        lim = RERANK_MIN if floor is None else float(floor)
        kept = [f for f in facts
                if f.get("id") not in scores or scores[f["id"]] >= lim]
        dropped = len(facts) - len(kept)
        if dropped:
            with _rr_lock:
                _rr["gate_dropped"] = _rr.get("gate_dropped", 0) + dropped
                if not kept:
                    _rr["gate_silenced"] = _rr.get("gate_silenced", 0) + 1
        return kept
    except Exception:  # noqa: BLE001 - fail soft: the list as it was
        return facts


def _rerank(query: str, facts: list, scores_out: Optional[dict] = None) -> Optional[list]:
    """`facts` re-ordered by the re-ranker, best first - or None, meaning
    "keep the merged order": no re-ranker (yet), one still busy with an
    earlier question, a failure, or no answer within RERANK_BUDGET_S.
    `scores_out`, when given, gets {fact id: re-ranker score} on success
    (the "said again" tie-break must not undo the re-ranker's order)."""
    rr = reranker()
    if rr is None or len(facts) < 2:
        return None
    if not _rr_busy.acquire(blocking=False):
        return None
    box: dict = {}

    def work():
        try:
            box["scores"] = rr.score(query, [f["text"] for f in facts])
        except Exception as exc:
            box["error"] = exc
        finally:
            _rr_busy.release()
    t = threading.Thread(target=work, daemon=True, name="jarvis-memory-rerank")
    t.start()
    t.join(RERANK_BUDGET_S)
    if t.is_alive():
        with _rr_lock:
            _rr["slow"] += 1
        return None
    scores = box.get("scores")
    if not isinstance(scores, list) or len(scores) != len(facts) or not all(
            isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
            for x in scores):
        return None
    with _rr_lock:
        _rr["used"] += 1
    if scores_out is not None:
        for f, x in zip(facts, scores):
            scores_out[f["id"]] = float(x)
    # Stable: equal scores keep the merged order.
    order = sorted(range(len(facts)), key=lambda i: (-scores[i], i))
    return [facts[i] for i in order]


# --------------------------------------------------------------------------
#   "True from" dates from the owner's words (memory idea 4)
# --------------------------------------------------------------------------
#
# A fact's valid_from - when it became TRUE - used to be the moment it was
# saved, always. But the owner's words often say when: "I moved to Leeds in
# January", told in March. true_from() reads that date, with fixed rules and
# no model, and add() stores it as valid_from. So "where did I live in
# February?" is answered from when things really changed, not from when
# Jarvis was told.
#
# THE RULES, ALL STRICT ON PURPOSE - a date that is not clearly "when this
# became true" is left alone, and the fact keeps the day it was saved, as
# before:
#   * the words must say something CHANGED or began, in the past: "moved",
#     "started", "joined", "switched", "got", "bought", "left", "since"...
#     A fact that only mentions a date ("visited Iceland in 2023",
#     "passport expires in January 2028") keeps the day it was saved;
#   * nothing may point at the future: "will", "going to", "next week", "plan",
#     "is moving" ... - "I'm moving to Leeds in March" is a plan, true NOW
#     as a plan, and a true-from date in March would hide it until March;
#   * exactly ONE date: two ("married in 2019 and moved in 2021") is
#     ambiguous, so none;
#   * the date must already have begun. NEVER a future date: a fact "true
#     from" a day that has not come yet would be hidden until then;
#   * the date is the START of what was said: "in January" is 1 January,
#     "in 2025" is 1 January 2025, "(week of 2026-09-14)" is that Monday. A
#     month or year with no year is the most recent one that has begun
#     ("in January", said in March, is this January; "last June", said in
#     June, is last year's), like jarvis_past.when();
#   * the dates jarvis_intake adds in brackets ("yesterday (2026-09-25)",
#     "last month (2026-08)", "(around 2026-06-24)") are read as dates; its
#     "(as of 2023-05-01)" on an old imported fact is NOT a true-from date -
#     it is the day the words were said, and a bare month is read from it.
#   * English only, like the relation words of the entity layer. Anything
#     it cannot read is the old behaviour, never an error.

_MONTH_NUM = {m: i for i, m in enumerate(
    ("january february march april may june july august september october november "
     "december").split(), 1)}
_MONTH_NUM.update({m[:3]: i for m, i in list(_MONTH_NUM.items())})
_MONTH_NUM["sept"] = 9
_MONTH_WORD = r"(?:january|february|march|april|may|june|july|august|september|october" \
              r"|november|december|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec)"

#: Words that say something changed or began, in the past. Not "founded",
#: "opened" or "launched" (the memory review of 2026-09-27, B8): they are
#: nearly always about something ELSE - "Owner works at Initech, which was
#: founded in 2010" got 2010, and a correction then left the old job in use
#: and filed the new one as history. "Stopped", "gave up", "ended", "moved
#: out" and "broke up" are changes too, and had no date.
_BEGAN = re.compile(
    r"\b(?:moved|relocated|started|began|begun|joined|switched|changed|became|got|bought"
    r"|adopted|took\s+up|left|quit|retired|graduated|married|engaged|divorced|sold"
    r"|finished|hired|promoted|signed|enrolled|arrived|since|stopped|gave\s+up|given\s+up"
    r"|ended|moved\s+out|broke\s+up|split\s+up"
    # Where a thing was put ("Where did I put ...?", 2026-09-28): "put the
    # coats in the loft in January" is where they have been since January.
    r"|put|placed|stored|stashed|hid|parked"
    r"|has\s+been|have\s+been|has\s+had|have\s+had|has\s+lived|has\s+worked)\b", re.I)
#: "next" only as a time ("next week", "next Friday") - never "next to the
#: park" (B8).
_NEXT_TIME = (r"next\s+(?:week|weekend|month|year|time|term|season|spring|summer|autumn"
              r"|fall|winter|monday|tuesday|wednesday|thursday|friday|saturday|sunday"
              r"|january|february|march|april|may|june|july|august|september|october"
              r"|november|december|day|morning|evening|night)")
#: Anything that points at the future, or is only a wish or a maybe.
_NOT_YET = re.compile(
    r"\b(?:will|shall|going\s+to|gonna|plans?|planning|planned|" + _NEXT_TIME + r"|soon|upcoming"
    r"|hopes?|hoping|wants?\s+to|wanted\s+to|would|might|could|intends?"
    r"|is\s+(?:moving|starting|joining|switching|leaving|getting|buying)"
    r"|are\s+(?:moving|starting|joining|switching|leaving|getting|buying))\b"
    r"|'ll\b|\btomorrow\b", re.I)
#: "may" the maybe, in lower case - "May" the month is capitalised.
_MAYBE = re.compile(r"\bmay\b(?!\s+\d)")
_AS_OF = re.compile(r"\(as of (\d{4})-(\d{2})-(\d{2})\)")

_DATE_FORMS = [
    # jarvis_intake's brackets, and plain ISO dates
    ("day", re.compile(r"\((?:(?:week|weekend) of |around )?(\d{4})-(\d{2})-(\d{2})\)")),
    ("month", re.compile(r"\((?:around )?(\d{4})-(\d{2})\)")),
    ("year", re.compile(r"\((\d{4})\)")),
    ("day", re.compile(r"(?<![\d(-])(\d{4})-(\d{2})-(\d{2})(?![\d-])")),
    # "14 March 2026", "14th of March 2026", "March 14, 2026"
    ("dmy", re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH_WORD})\s+"
                       r"((?:19|20)\d\d)\b", re.I)),
    ("mdy", re.compile(rf"\b({_MONTH_WORD})\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+"
                       r"((?:19|20)\d\d)\b", re.I)),
    # "March 2026"
    ("my", re.compile(rf"\b({_MONTH_WORD})\s+((?:19|20)\d\d)\b", re.I)),
    # "in / since / from / last / back in March" - no year
    ("m", re.compile(rf"\b(in|since|from|during|last|back\s+in)\s+({_MONTH_WORD})\b(?!\s+\d)",
                     re.I)),
    # "in / since 2025"
    ("y", re.compile(r"\b(?:in|since|from|during)\s+((?:19|20)\d\d)\b(?![-/]\d)", re.I)),
]


def _midnight(y: int, m: int, d: int = 1) -> Optional[float]:
    try:
        return time.mktime((y, m, d, 0, 0, 0, 0, 0, -1))
    except (OverflowError, ValueError):
        return None


#: meta["true_from"] on a fact whose valid_from came from its words.
TRUE_FROM_SAID = "said"


def said_from(meta) -> bool:
    """Did this fact's valid_from come from its own words (true_from)?
    `meta` is the row's meta, as stored (JSON text) or a dict."""
    if isinstance(meta, str):
        try:
            meta = json.loads(meta or "{}")
        except Exception:
            return False
    return isinstance(meta, dict) and meta.get("true_from") == TRUE_FROM_SAID


def _short_hash(text) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()[:16]


def _set_meta(c, fact_id: int, **values) -> None:
    """Set (or, with None, remove) keys in one fact's meta, inside the
    caller's transaction. Labels and dates only - never words. Never raises:
    the change it goes with is what matters, and has already been made."""
    try:
        row = c.execute("SELECT meta FROM facts WHERE id=?", (int(fact_id),)).fetchone()
        if row is None:
            return
        try:
            meta = json.loads(row[0] or "{}")
        except (TypeError, ValueError):
            meta = {}
        if not isinstance(meta, dict):
            meta = {}
        for k, v in values.items():
            if v is None:
                meta.pop(k, None)
            else:
                meta[k] = v
        c.execute("UPDATE facts SET meta=? WHERE id=?", (json.dumps(meta), int(fact_id)))
    except Exception:
        pass


def true_from(text: str, now: Optional[float] = None) -> Optional[float]:
    """When the fact's own words say it became true, as epoch seconds (the
    start of that day, month or year, this PC's time zone) - or None: no
    clear date, a date in the future, or a plan. See the rules above."""
    if not isinstance(text, str) or not text.strip():
        return None
    now = time.time() if now is None else float(now)
    ref = now
    m = _AS_OF.search(text)
    if m:
        ref = _midnight(int(m.group(1)), int(m.group(2)), int(m.group(3))) or now
        ref = min(ref + 86399, now)
    body = _AS_OF.sub(" ", text)
    # The END date of "until 12 October" (true_until, below) is not when
    # the fact began: taken out first, so "started a contract in March
    # 2026 that runs until September 2026" is still true from March
    # (smarter memory dates, 2026-09-28; JARVIS-API section 78).
    body = _until_spans_off(body)
    if not _BEGAN.search(body) or _NOT_YET.search(body) or _MAYBE.search(body):
        return None
    found = []
    taken = []
    for kind, rx in _DATE_FORMS:
        for mm in rx.finditer(body):
            if any(a < mm.end() and mm.start() < b for a, b in taken):
                continue            # inside a date already read
            taken.append((mm.start(), mm.end()))
            g = mm.groups()
            lt = time.localtime(ref)
            when = None
            if kind == "day":
                when = _midnight(int(g[0]), int(g[1]), int(g[2]))
            elif kind == "month":
                when = _midnight(int(g[0]), int(g[1]))
            elif kind == "year":
                when = _midnight(int(g[0]), 1)
            elif kind == "dmy":
                when = _midnight(int(g[2]), _MONTH_NUM[g[1].lower()], int(g[0]))
            elif kind == "mdy":
                when = _midnight(int(g[2]), _MONTH_NUM[g[0].lower()], int(g[1]))
            elif kind == "my":
                when = _midnight(int(g[1]), _MONTH_NUM[g[0].lower()])
            elif kind == "m":
                n = _MONTH_NUM[g[1].lower()]
                if g[0].lower() == "last":
                    y = lt.tm_year if n < lt.tm_mon else lt.tm_year - 1
                else:
                    y = lt.tm_year if n <= lt.tm_mon else lt.tm_year - 1
                when = _midnight(y, n)
            elif kind == "y":
                when = _midnight(int(g[0]), 1)
            if when is None:
                return None
            found.append(when)
    if len(set(found)) != 1:
        return None
    when = found[0]
    # Never a date that has not begun, and never before 1900.
    if when > now or when < -2208988800:
        return None
    return when


# --------------------------------------------------------------------------
#   "True until" dates from the owner's words (smarter memory dates, 2026-09-28)
# --------------------------------------------------------------------------
#
# The other end of true_from (research audit 2026-09-28, section 8.6 gap B):
# "on holiday in Lisbon until 12 October", "the lease ends in December
# 2026", "lived in Leeds until 2024" were stored with no end at all, so they
# stayed current for ever. true_until() reads that end date, with fixed
# rules and no model, and add() keeps it in the fact's meta:
#
#   meta["true_until"]       when it stops being true, as epoch seconds -
#                            the END of what was said: "until 12 October"
#                            is midnight at the start of 13 October,
#                            "ends in December 2026" is 1 January 2027,
#                            "until 2024" is 1 January 2025;
#   meta["true_until_said"]  that date as it was said, "2026-10-12",
#                            "2026-12" or "2024" (a label, never words).
#
# IT IS A LABEL, NOT A HIDE. valid_to - the column every reader uses for
# "still in use" - is NOT set from the words. The owner's decision for this
# feature was "never hidden on its own": once the date passes, the fact
# stays in use and the overnight tidy offers ONE "Still true?" card
# (jarvis_tidy.py). Only a yes on that card ends the fact, with valid_to the
# said date (retire(), "tidy cards"). A lease that ends in December is
# current until then, AND after, until the owner answers - never quietly
# gone because a rule misread a sentence. Recall shows "(until 12 Oct)"
# while the date is still ahead (jarvis_past.label_until).
#
# THE RULES, STRICT like true_from:
#   * a word that means an END - "until", "till", "through", "ends in",
#     "ending in", "runs until" ... - followed straight away by a date;
#   * a date this parser can read: "12 October 2026", "October 12, 2026",
#     "12 October", "October 2026", "October", "2024", "2026-10-12", or the
#     date jarvis_intake put in brackets after a relative one ("until next
#     Friday (2026-10-02)"). "until 5pm", "until late", "till then": none;
#   * exactly ONE such date - two is ambiguous, so none;
#   * not after "not" or "wait": "I don't start until March" says when
#     something BEGINS, and "can't wait until Friday" ends nothing;
#   * a date with no year is the next one that has not ended yet ("until
#     12 October", said on 28 September, is this 12 October) - unless the
#     words are in the past tense ("lived in Leeds until March"), then the
#     most recent one;
#   * English only, like true_from. Anything it cannot read is no end date,
#     never an error.

#: meta keys: see above.
TRUE_UNTIL = "true_until"
TRUE_UNTIL_SAID = "true_until_said"

_UNTIL_WORD = (r"(?:until|till|til|'til|through|thru|up\s+to\s+and\s+including"
               r"|(?:ends?|ended|ending|finish(?:es|ed)?|runs?|ran|lasts?|lasted)"
               r"\s+(?:in|on|at|until|till|through|thru|to|by))")
_UNTIL_LEAD = re.compile(r"\b" + _UNTIL_WORD + r"\s+(?:the\s+)?(?:end\s+of\s+)?", re.I)
#: The date forms an end may take, tried in this order at the very start of
#: what follows the end word.
_UNTIL_DATES = [
    ("iso", re.compile(r"(\d{4})-(\d{2})-(\d{2})(?![\d-])")),
    ("dmy", re.compile(rf"(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH_WORD})\.?,?\s+"
                       r"((?:19|20)\d\d)\b", re.I)),
    ("mdy", re.compile(rf"({_MONTH_WORD})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+"
                       r"((?:19|20)\d\d)\b", re.I)),
    ("my", re.compile(rf"({_MONTH_WORD})\.?,?\s+((?:19|20)\d\d)\b", re.I)),
    ("dm", re.compile(rf"(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH_WORD})\b(?!\s*\d)",
                      re.I)),
    ("md", re.compile(rf"({_MONTH_WORD})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?!\s*,?\s*\d)",
                      re.I)),
    ("m", re.compile(rf"({_MONTH_WORD})\b(?!\s*\d)", re.I)),
    ("y", re.compile(r"((?:19|20)\d\d)\b(?![-/]\d)")),
    # "until next Friday (2026-10-02)": up to four words, then the date
    # jarvis_intake anchored in brackets.
    ("bracket", re.compile(r"(?:[a-z']+\s+){0,4}\((?:(?:week|weekend) of |around )?"
                           r"(\d{4})-(\d{2})(?:-(\d{2}))?\)", re.I)),
]
#: "not until", "don't ... until", "wait until": the date is when something
#: begins, or nothing ends. Read on what comes before the end word, in the
#: same clause.
_UNTIL_NOT = re.compile(r"(?:\bnot\b|n't\b|\bnever\b|\bwait(?:s|ed|ing)?\b)"
                        r"[^.;,]{0,40}$", re.I)
#: The past tense, for a date with no year ("lived in Leeds until March").
_UNTIL_PAST = re.compile(r"\b(?:lived|worked|was|were|had|stayed|studied|rented|owned"
                         r"|used\s+to|did|kept|ran|ended|lasted|finished|expired|went)\b", re.I)


def _day_start(y: int, m: int, d: int) -> Optional[float]:
    try:
        return time.mktime((y, m, d, 0, 0, 0, 0, 0, -1))
    except (OverflowError, ValueError):
        return None


def _period_end(y: int, m: Optional[int] = None, d: Optional[int] = None) -> Optional[float]:
    """The first instant AFTER a day, a month or a year (this PC's time)."""
    if d is not None and m is not None:
        try:
            import datetime as _dt
            nxt = _dt.date(y, m, d) + _dt.timedelta(days=1)
        except (ValueError, OverflowError):
            return None
        return _day_start(nxt.year, nxt.month, nxt.day)
    if m is not None:
        return _day_start(y + (m == 12), 1 if m == 12 else m + 1, 1)
    return _day_start(y + 1, 1, 1)


def _until_matches(text: str) -> list:
    """Each end date in `text`, as (start, end, kind, groups) - the span
    runs from the end word to the end of the date."""
    out = []
    for lead in _UNTIL_LEAD.finditer(text):
        before = text[:lead.start()]
        tail = text[lead.end():]
        for kind, rx in _UNTIL_DATES:
            m = rx.match(tail)
            if m:
                out.append((lead.start(), lead.end() + m.end(), kind, m.groups(),
                            bool(_UNTIL_NOT.search(before))))
                break
    return out


def _until_spans_off(text: str) -> str:
    """`text` with every "until <date>" taken out, for true_from."""
    try:
        spans = _until_matches(text)
    except Exception:
        return text
    for start, end, *_ in sorted(spans, reverse=True):
        text = text[:start] + " " + text[end:]
    return text


def true_until(text: str, now: Optional[float] = None) -> Optional[dict]:
    """When the fact's own words say it stops being true: {"end": epoch
    seconds (the first instant after the date said), "said": "2026-10-12" |
    "2026-10" | "2026", "grain": "day" | "month" | "year"} - or None. Past or
    future. See the rules above."""
    if not isinstance(text, str) or not text.strip():
        return None
    now = time.time() if now is None else float(now)
    body = _AS_OF.sub(" ", text)
    try:
        found = _until_matches(body)
    except Exception:
        return None
    if len(found) != 1:
        return None
    _s, _e, kind, g, negated = found[0]
    if negated:
        return None
    lt = time.localtime(now)
    past = bool(_UNTIL_PAST.search(body))
    y = m = d = None
    try:
        if kind == "iso":
            y, m, d = int(g[0]), int(g[1]), int(g[2])
        elif kind == "dmy":
            y, m, d = int(g[2]), _MONTH_NUM[g[1].lower()], int(g[0])
        elif kind == "mdy":
            y, m, d = int(g[2]), _MONTH_NUM[g[0].lower()], int(g[1])
        elif kind == "my":
            y, m = int(g[1]), _MONTH_NUM[g[0].lower()]
        elif kind in ("dm", "md", "m"):
            if kind == "dm":
                m, d = _MONTH_NUM[g[1].lower()], int(g[0])
            elif kind == "md":
                m, d = _MONTH_NUM[g[0].lower()], int(g[1])
            else:
                m = _MONTH_NUM[g[0].lower()]
            # No year: this year's, or the next / the last one.
            y = lt.tm_year
            this_end = _period_end(y, m, d)
            if this_end is None:
                return None
            if past:
                begins = _day_start(y, m, d or 1)
                if begins is not None and begins > now:
                    y -= 1
            elif this_end <= now:
                y += 1
        elif kind == "y":
            y = int(g[0])
        elif kind == "bracket":
            y, m = int(g[0]), int(g[1])
            d = int(g[2]) if g[2] else None
    except (KeyError, ValueError, TypeError):
        return None
    if y is None or not (1900 <= y <= 2200) or (m is not None and not 1 <= m <= 12):
        return None
    if d is not None and not 1 <= d <= 31:
        return None
    end = _period_end(y, m, d)
    if end is None or end > now + 60 * 365 * 86400:
        return None
    if d is not None:
        said, grain = f"{y:04d}-{m:02d}-{d:02d}", "day"
    elif m is not None:
        said, grain = f"{y:04d}-{m:02d}", "month"
    else:
        said, grain = f"{y:04d}", "year"
    return {"end": end, "said": said, "grain": grain}


def until_words(said, now: Optional[float] = None) -> str:
    """ "12 Oct", "12 Oct 2027", "December", "December 2027" or "2024" - a
    fact's true_until_said as a person reads it, the year left out when it
    is this year. "" for anything that is not one of those shapes."""
    if not isinstance(said, str):
        return ""
    now = time.time() if now is None else float(now)
    this_year = time.localtime(now).tm_year
    m = re.fullmatch(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", said)
    if not m:
        return ""
    y = int(m.group(1))
    months = ("January", "February", "March", "April", "May", "June", "July", "August",
              "September", "October", "November", "December")
    if m.group(3):
        mo = int(m.group(2))
        if not 1 <= mo <= 12:
            return ""
        out = f"{int(m.group(3))} {months[mo - 1][:3]}"
        return out if y == this_year else f"{out} {y}"
    if m.group(2):
        mo = int(m.group(2))
        if not 1 <= mo <= 12:
            return ""
        return months[mo - 1] if y == this_year else f"{months[mo - 1]} {y}"
    return str(y)


# --------------------------------------------------------------------------
#   The store
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
#   Topic controls: which facts may not be used (docs/TOPIC-CONTROLS-DESIGN.md)
# --------------------------------------------------------------------------
#
# A topic's MODE is two switches, learn and use (jarvis_topics.MODES):
#
#     both        learn yes, use yes      (the default of every topic)
#     use_only    learn no,  use yes
#     learn_only  learn yes, use no
#     off         learn no,  use no
#
# search() takes topics="use" BY DEFAULT: facts of a topic whose use switch is
# no are kept out of the candidate lists themselves, before the cut to k, so
# the best ALLOWED facts fill the slots. A reader that must see every fact -
# one that only protects the owner (duplicate checks, the chatbot leak check)
# and never shows the text to a model or an answer - says topics="all", and
# is listed in test_topics_leaks.py. "visible" hides only the facts of an OFF
# topic: the owner's own lists.
#
# When no topic has a mode other than "both", nothing is skipped and every
# result is byte-for-byte what it was before this existed (the fast path in
# topic_blocked: one query, no rows).
#
# A fact with two topics (`alt_topic_id`, the stricter one is `topic_id`) is
# blocked when EITHER topic blocks it: the effective mode is the AND of both.
# A fact with no fact_topics row follows the Unsorted topic (id 1).

TOPIC_MODES = ("both", "use_only", "learn_only", "off")
TOPIC_UNSORTED = 1
_TOPIC_KINDS = ("use", "visible", "all")
_TLS = threading.local()


def topic_blocked(c, kind: str = "use") -> frozenset:
    """The ids of the facts the topic modes keep out: kind "use" - the ones
    whose topic may not be USED in an answer (learn_only and off); kind
    "visible" - the ones in an OFF topic (hidden from the owner's lists, with
    a Show button); kind "all" - none. Any mode this file does not know is
    treated as the stricter one (fail closed). Never raises: a store from
    before the tables existed, or any failure, blocks nothing - the old
    behaviour."""
    if kind == "all":
        return frozenset()
    ok = ("both", "use_only") if kind == "use" else ("both", "use_only", "learn_only")
    try:
        marks = ",".join("?" * len(ok))
        ids = [r[0] for r in c.execute(
            f"SELECT id FROM topics WHERE mode NOT IN ({marks})", ok)]
        if not ids:
            return frozenset()
        m = ",".join("?" * len(ids))
        out = {r[0] for r in c.execute(
            f"SELECT fact_id FROM fact_topics WHERE topic_id IN ({m}) OR alt_topic_id IN ({m})",
            ids + ids)}
        if TOPIC_UNSORTED in ids:
            # Unsorted is stricter than "both": every fact nobody has filed
            # follows it.
            out |= {r[0] for r in c.execute(
                "SELECT id FROM facts WHERE id NOT IN (SELECT fact_id FROM fact_topics)")}
        return frozenset(out)
    except _DB_ERRORS:
        return frozenset()


def project_hidden() -> Optional[frozenset]:
    """The facts kept inside a project right now ("Use project facts in
    ordinary chats" off; jarvis_projects.kept_inside). Empty when the switch is
    on or there are no projects; None when it cannot be told, which readers
    treat as every fact."""
    try:
        import jarvis_projects
    except ImportError:
        return frozenset()
    try:
        return jarvis_projects.kept_inside()
    except Exception:
        return None


def take_left_out() -> int:
    """How many facts this thread's last topic-filtered search kept out of
    its candidates, and forget the number (so a later turn that never
    searched cannot report an old one). A count only - never words."""
    n = int(getattr(_TLS, "left_out", 0) or 0)
    _TLS.left_out = 0
    return n


class MemoryStore:

    #: Did the last add(supersedes=...) actually retire what it was aiming at?
    #: A CLASS default, because add() only assigns it when a supersede is
    #: attempted - so anything reading it on a fresh store (the memory pane
    #: rendering a correction card) got AttributeError instead of "no".
    last_supersede_failed = False
    #: Did the last add(supersedes=...) find the correction was OLDER news
    #: than the fact it named, and so keep that fact (memory idea 4)?
    last_older_news = False

    def __init__(self, path: Optional[Path] = None, embedder=None) -> None:
        self.path = Path(path or DOCS_DB)
        self.embedder = embedder or _make_embedder()
        self._vec_ok = False
        # The entity layer's "is this a likely typo of a name we have?"
        # index: {entity id: (fuzzy form, 3-letter chunks)}. Built on first
        # use; only ever a hint for a card, so a copy that another process
        # has moved on from costs at most one card not raised.
        self._fuzzy_index: Optional[dict] = None
        self._entity_errors = 0
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if _sealed is not None:
            # The switch is `[memory] encrypt` (off by default). Nothing has
            # the file open yet, so this is the one safe moment to lock it.
            # What the owner approved on the lock card is done first, at this
            # start, when nothing has the files open (jarvis_lock_card.py).
            _sealed.apply_pending()
            _sealed.lock_if_wanted(self.path)
        self._init()

    # ---- plumbing ---------------------------------------------------------

    def _connect(self):
        # isolation_level=None - AUTOCOMMIT, and this is not a preference.
        #
        # jarvis_extract owns the review queue but not its own database: it
        # writes through this store's connection, `with closing(store._connect())
        # as c`, and never calls commit(). Under the sqlite3 default that opens
        # an implicit transaction and close() discards it, so propose() returned
        # the rows it had just inserted while pending() found an empty queue -
        # the extraction queue silently did nothing, for every proposal, for
        # ever. Measured: `proposed [{...}], pending []`.
        #
        # The store's own writes do call commit(); under autocommit those are
        # harmless no-ops. Making the caller commit instead would mean editing
        # a module that is not in this repository, on the owner's machine, to
        # match a rebuild - which is backwards.
        if _sealed is not None:
            # A plain file gets the ordinary sqlite3 connection (and its Row);
            # a LOCKED one gets a keyed SQLCipher connection, or `Locked` with
            # a plain-words reason - never a fresh empty file.
            c = _sealed.connect(self.path, timeout=30, isolation_level=None)
        else:
            c = sqlite3.connect(self.path, timeout=30, isolation_level=None)
            c.row_factory = sqlite3.Row
        # WAL so a read during a write does not raise "database is locked" -
        # the HUD reads this on the request thread while the extractor writes
        # on another.
        try:
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA synchronous=NORMAL")
        except _DB_ERRORS:
            pass
        # EVERY connection, not just the one that built the table.
        #
        # A sqlite3 extension is loaded per CONNECTION, not per database file.
        # An earlier version of this method loaded sqlite-vec once during
        # _init() and nowhere else, so `CREATE VIRTUAL TABLE ... USING vec0`
        # succeeded, the table existed on disk, _vec_ok said True - and every
        # subsequent connection raised "no such module: vec0" on touching it.
        # Because _embed_rows and search() both wrap their vector work in
        # `except: continue`, that failed SILENTLY: facts were stored, never
        # embedded, never found by meaning, and status() reported
        # "vector_search": true the whole time.
        #
        # A capability that reports itself available and does nothing is the
        # exact failure JARVIS-FRAMEWORK.md calls out ("that's how you end up
        # trusting a control that doesn't do anything"). Caught by a test
        # asserting unembedded == 0, not by reading the code.
        self._load_vec(c)
        return c

    @staticmethod
    def _load_vec(c) -> bool:
        try:
            import sqlite_vec  # type: ignore
            c.enable_load_extension(True)
            sqlite_vec.load(c)
            c.enable_load_extension(False)
            return True
        except Exception:
            return False

    def _try_vec(self, c) -> bool:
        """Does vector search actually WORK on this connection?

        Not "is sqlite_vec importable" - that was the old test and it was true
        on a machine where nothing worked. This creates a throwaway vec0 table
        and writes one row to it. Only a probe that exercises the thing can
        answer whether the thing is available.
        """
        if not self._load_vec(c):
            return False
        try:
            c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp._vec_probe "
                      "USING vec0(id INTEGER PRIMARY KEY, embedding float[2])")
            c.execute("INSERT OR REPLACE INTO temp._vec_probe (id, embedding) "
                      "VALUES (1, ?)", (_pack([0.0, 1.0]),))
            c.execute("DROP TABLE temp._vec_probe")
            # Belt and braces. _connect() is autocommit now, so this INSERT
            # opens no transaction and this commit() is a no-op. It is kept
            # because of what happened when it was not: under the sqlite3
            # default the INSERT opened an implicit deferred transaction, the
            # rest of _init() ran inside it, and "INSERT OR REPLACE INTO meta"
            # became a read->write upgrade - which SQLite refuses with
            # SQLITE_BUSY WITHOUT invoking the busy handler, so the 30-second
            # timeout was skipped and __init__ raised "database is locked"
            # instantly. Measured: 5 of 6 concurrent processes failed to
            # construct a store, reported by jarvis_hud as "memory layer failed
            # to start". If the isolation level is ever changed back, this line
            # is what stops that returning.
            c.commit()
            return True
        except Exception:
            try:
                c.rollback()
            except Exception:
                pass
            return False

    def _init(self) -> None:
        with _LOCK, closing(self._connect()) as c:
            self._vec_ok = self._try_vec(c)
            c.execute("""
                CREATE TABLE IF NOT EXISTS facts (
                    id         INTEGER PRIMARY KEY,
                    text       TEXT NOT NULL,
                    source     TEXT,
                    created    REAL NOT NULL,
                    valid_from REAL NOT NULL,
                    valid_to   REAL,            -- NULL = still true
                    retired_at REAL,            -- when WE stopped believing it
                    retired_by INTEGER,         -- the fact that replaced this one
                    embedded   INTEGER NOT NULL DEFAULT 0,
                    meta       TEXT
                )""")
            # Stores written before retired_at existed. ALTER TABLE ADD COLUMN
            # is the one schema change SQLite does cheaply and without
            # rewriting the file, and it cannot be made conditional in SQL, so
            # the column list is read first. Doing it inside a try/except
            # instead would swallow a real failure as "already there".
            have = {r["name"] for r in c.execute("PRAGMA table_info(facts)")}
            if "retired_at" not in have:
                try:
                    c.execute("ALTER TABLE facts ADD COLUMN retired_at REAL")
                except _DB_OPERATIONAL as e:
                    # NOTHING HOLDS A LOCK between the PRAGMA above and this
                    # ALTER, so two processes opening the same pre-retired_at
                    # store can both read "no retired_at" and both try to add
                    # it. The loser gets "duplicate column name", which
                    # escapes _init() -> __init__ -> store() and surfaces as
                    # "memory layer failed to start". Measured with eight
                    # processes released at the same instant: a failure in 2
                    # trials of 8, only on the ONE run that migrates an old
                    # database - which is the owner's upgrade path.
                    #
                    # Narrow: only this error, and only here. Anything else
                    # from an ALTER is a real problem and still raises. This
                    # is the one case where "already there" is the truth
                    # rather than a swallowed failure, because the PRAGMA
                    # said otherwise a moment ago.
                    if "duplicate column name" not in str(e).lower():
                        raise
                # The best available guess for rows retired before the column
                # existed, and it is only a guess: back then the two axes were
                # the same number, so every historical retirement reads as
                # "we learned the moment it stopped being true". That is often
                # false and there is no way to recover the truth. New
                # retirements record both separately.
                c.execute("UPDATE facts SET retired_at=valid_to "
                          "WHERE valid_to IS NOT NULL AND retired_at IS NULL")
            if "erased_at" not in have:
                # "Erase the words" (erase() below): when a fact's words were
                # wiped. NULL for every fact that still has them. Added the
                # same way, and with the same race handled the same way, as
                # retired_at above.
                try:
                    c.execute("ALTER TABLE facts ADD COLUMN erased_at REAL")
                except _DB_OPERATIONAL as e:
                    if "duplicate column name" not in str(e).lower():
                        raise
            if "preference" not in have:
                # Preference or fact (is_preference), for the optional filter.
                try:
                    c.execute("ALTER TABLE facts ADD COLUMN preference INTEGER")
                except _DB_OPERATIONAL as e:
                    if "duplicate column name" not in str(e).lower():
                        raise
            c.execute("CREATE INDEX IF NOT EXISTS ix_facts_valid ON facts(valid_to, valid_from)")
            c.execute("CREATE INDEX IF NOT EXISTS ix_facts_known ON facts(created, retired_at)")
            c.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS facts_fts USING fts5(
                    text, content='facts', content_rowid='id', tokenize='porter unicode61')""")
            c.execute("""
                CREATE TRIGGER IF NOT EXISTS facts_ai AFTER INSERT ON facts BEGIN
                  INSERT INTO facts_fts(rowid, text) VALUES (new.id, new.text);
                END;""")
            c.execute("""
                CREATE TRIGGER IF NOT EXISTS facts_ad AFTER DELETE ON facts BEGIN
                  INSERT INTO facts_fts(facts_fts, rowid, text) VALUES('delete', old.id, old.text);
                END;""")
            c.execute("""
                CREATE TRIGGER IF NOT EXISTS facts_au AFTER UPDATE OF text ON facts BEGIN
                  INSERT INTO facts_fts(facts_fts, rowid, text) VALUES('delete', old.id, old.text);
                  INSERT INTO facts_fts(rowid, text) VALUES (new.id, new.text);
                END;""")
            if self._vec_ok:
                c.execute(f"""
                    CREATE VIRTUAL TABLE IF NOT EXISTS facts_vec USING vec0(
                        fact_id INTEGER PRIMARY KEY,
                        embedding float[{self.embedder.dim}])""")
            c.execute("""
                CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)""")
            # "Always keep in mind" (the owner's decision, 2026-09-24): the
            # facts the owner pinned, BY ID ONLY. The words stay in `facts`,
            # word for word - nothing here holds, summarises or rewrites
            # them - and profile() joins back to the facts that are still
            # current, so a pinned fact that is forgotten, corrected, runs
            # out or is erased simply stops being read. See pin().
            c.execute("""
                CREATE TABLE IF NOT EXISTS profile (
                    fact_id INTEGER PRIMARY KEY,
                    added   REAL NOT NULL,
                    how     TEXT NOT NULL DEFAULT 'tap')""")
            # "Who is my sister?" - the entity layer (memory wave 3,
            # 2026-09-25; the section "The entity layer" below). Three plain
            # tables, the research sketch's own, plus the bookkeeping for
            # the "are these the same?" cards. They never touch the three
            # tables welded to one fact id. Links are made from SAVED facts
            # only, and a link can only ADD a fact to what recall considers
            # - nothing here retires, edits or hides a fact.
            c.execute("""
                CREATE TABLE IF NOT EXISTS entities (
                    id          INTEGER PRIMARY KEY,
                    name        TEXT NOT NULL,
                    kind        TEXT,
                    created     REAL NOT NULL,
                    merged_into INTEGER)""")      # a merge is a pointer, never a delete
            c.execute("""
                CREATE TABLE IF NOT EXISTS entity_aliases (
                    alias     TEXT NOT NULL,
                    entity_id INTEGER NOT NULL,
                    fact_id   INTEGER,               -- the fact that taught it; NULL = the name itself
                    PRIMARY KEY (alias, entity_id))""")
            c.execute("""
                CREATE TABLE IF NOT EXISTS fact_entities (
                    fact_id   INTEGER NOT NULL,
                    entity_id INTEGER NOT NULL,
                    PRIMARY KEY (fact_id, entity_id))""")
            # "Said again" (memory idea 3, 2026-09-26): each time the owner
            # says something Jarvis already knows, one row - the fact's ID,
            # when this PC saw the owner's turn arrive, and whether it was
            # typed or said aloud. NO WORDS, and nothing a guess can be
            # checked against: see said_again().
            c.execute("""
                CREATE TABLE IF NOT EXISTS fact_repeats (
                    fact_id INTEGER NOT NULL,
                    said_at REAL NOT NULL,
                    how     TEXT NOT NULL,
                    PRIMARY KEY (fact_id, said_at))""")
            # Topic controls (jarvis_topics.py, JARVIS-API section 107,
            # 2026-09-30): three plain tables, ids and counts only. Every
            # fact sits under ONE topic; a topic has a mode that says whether
            # Jarvis may LEARN about it and whether it may USE it in an
            # answer. `topic_blocked()` below is the one place the "may it
            # be used" rule is worked out. With no rows here (or every topic
            # on "both") nothing changes anywhere. Plain, like the facts
            # beside them: memory.db has no cipher, and a topic's NAME is the
            # owner's own word (docs/TOPIC-CONTROLS-DESIGN.md section 3.1).
            c.execute("""
                CREATE TABLE IF NOT EXISTS topics (
                    id      INTEGER PRIMARY KEY,
                    name    TEXT NOT NULL,
                    colour  INTEGER NOT NULL DEFAULT 0,
                    icon    TEXT NOT NULL DEFAULT 'folder',
                    mode    TEXT NOT NULL DEFAULT 'both',
                    private INTEGER NOT NULL DEFAULT 0,
                    words   TEXT NOT NULL DEFAULT '',
                    ord     INTEGER NOT NULL DEFAULT 0,
                    system  INTEGER NOT NULL DEFAULT 0,
                    created REAL NOT NULL)""")
            c.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_topics_name"
                      " ON topics(lower(name))")
            c.execute("""
                CREATE TABLE IF NOT EXISTS fact_topics (
                    fact_id      INTEGER PRIMARY KEY,
                    topic_id     INTEGER NOT NULL,
                    alt_topic_id INTEGER,
                    how          TEXT NOT NULL DEFAULT 'rule',
                    checked      INTEGER NOT NULL DEFAULT 0,
                    assigned     REAL NOT NULL)""")
            c.execute("CREATE INDEX IF NOT EXISTS ix_ft_topic ON fact_topics(topic_id)")
            c.execute("CREATE INDEX IF NOT EXISTS ix_ft_alt ON fact_topics(alt_topic_id)")
            c.execute("""
                CREATE TABLE IF NOT EXISTS topic_skips (
                    topic_id INTEGER NOT NULL,
                    day      TEXT NOT NULL,
                    n        INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (topic_id, day))""")
            c.execute("CREATE INDEX IF NOT EXISTS ix_fe_entity ON fact_entities(entity_id)")
            c.execute("CREATE INDEX IF NOT EXISTS ix_ea_fact ON entity_aliases(fact_id)")
            c.execute("""
                CREATE TABLE IF NOT EXISTS entity_merge_asks (
                    a           INTEGER NOT NULL,    -- the older entity (kept)
                    b           INTEGER NOT NULL,    -- the newer one
                    proposal_id INTEGER,             -- the card, once raised
                    state       TEXT NOT NULL DEFAULT 'waiting',
                    created     REAL NOT NULL,
                    PRIMARY KEY (a, b))""")
            # The overnight tidy's cards (jarvis_tidy.py, 2026-09-28): ids
            # and dates only. See TIDY_TABLE and _tidy_ending().
            c.execute(f"""
                CREATE TABLE IF NOT EXISTS {TIDY_TABLE} (
                    proposal_id INTEGER PRIMARY KEY,
                    kind        TEXT NOT NULL,     -- 'until' | 'conflict' | 'words' | 'duplicate' | 'worth' | 'unused'
                    fact_id     INTEGER NOT NULL,  -- the fact the card would stop using
                    other_id    INTEGER,           -- 'conflict': the newer fact
                    ends        REAL,              -- 'until': the end its words gave
                    asked       REAL NOT NULL,
                    subject     TEXT NOT NULL UNIQUE)""")
            if not c.execute("SELECT 1 FROM meta WHERE k='entities'").fetchone():
                # A store written before the entity layer: link the facts it
                # already has, once. The same rules as a new fact.
                self._backfill_entities(c)
                c.execute("INSERT OR REPLACE INTO meta VALUES ('entities', ?)",
                          (ENTITY_LAYER_VERSION,))
            row = c.execute("SELECT v FROM meta WHERE k='embedder'").fetchone()
            if row and row["v"] != self.embedder.name:
                # A different model: the vectors are not comparable. Rebuild.
                #
                # DROP, not DELETE. `CREATE VIRTUAL TABLE IF NOT EXISTS` above
                # has already run, so a DELETE leaves the table DECLARED AT THE
                # OLD WIDTH - and every later insert of a differently-sized
                # vector fails silently inside _embed_rows. Measured with a
                # 256-dim stand-in replaced by a 384-dim model: unembedded only
                # ever climbed, backfill returned 0 for ever, and
                # "vector_search": true throughout.
                if self._vec_ok:
                    c.execute("DROP TABLE IF EXISTS facts_vec")
                    c.execute(f"""
                        CREATE VIRTUAL TABLE IF NOT EXISTS facts_vec USING vec0(
                            fact_id INTEGER PRIMARY KEY,
                            embedding float[{self.embedder.dim}])""")
                c.execute("UPDATE facts SET embedded=0")
            c.execute("INSERT OR REPLACE INTO meta VALUES ('embedder', ?)", (self.embedder.name,))
            c.commit()

    # ---- writing ----------------------------------------------------------

    def set_preference(self, fid: int, on: bool) -> dict:
        """Move ONE saved item between facts and preferences."""
        c = self._connect()
        try:
            row = c.execute("SELECT preference FROM facts WHERE id=?", (int(fid),)).fetchone()
            if row is None:
                return {"reason": "no_such_fact"}
            c.execute("UPDATE facts SET preference=? WHERE id=?", (int(bool(on)), int(fid)))
        finally:
            c.close()
        return {"ok": True, "id": int(fid), "kind": "preference",
                "changed": row[0] != int(bool(on))}

    def preferences_of(self, ids) -> dict:
        """{id: True for a preference}. Items saved before the column are
        filled in from their words here, once."""
        ids = [int(i) for i in ids]
        if not ids:
            return {}
        c = self._connect()
        try:
            rows = c.execute("SELECT id, preference, text FROM facts WHERE id IN (%s)"
                             % ",".join("?" * len(ids)), ids).fetchall()
        finally:
            c.close()
        return {int(r[0]): bool(r[1]) if r[1] is not None else is_preference(r[2])
                for r in rows}

    def add(self, text: str, source: str = "", meta: Optional[dict] = None,
            valid_from: Optional[float] = None,
            supersedes: Optional[int] = None,
            topic=None) -> int:
        """Store one fact. Returns its id.

        valid_from   when it became TRUE. Left out, it is the date the
                     fact's own words give (true_from(), memory idea 4:
                     "moved to Leeds in January" is true from 1 January),
                     marked meta["true_from"] = "said" - and otherwise now,
                     as it always was.
        supersedes   the id of the fact this one corrects. It is retired on
                     both axes: retired_at now (when Jarvis learned), and
                     valid_to the new fact's true-from date when the words
                     give one after the old fact began, else now. UNLESS the
                     correction is older news (Graphiti's rule): both facts'
                     dates come from the owner's words and this one's is
                     EARLIER - then the old fact stays in use, and this one
                     is kept as history, true until the old one began
                     (last_older_news says so).
        topic        which topic the fact is filed under (topic controls): a
                     topic id, or {"topic_id", "alt_topic_id", "how",
                     "checked"}. Left out, jarvis_topics (when it is loaded)
                     files it by fixed rules in the same transaction; with
                     it not loaded the fact simply has no row and follows
                     the Unsorted topic.
        """
        text = " ".join(str(text).split())
        if not text:
            raise ValueError("refusing to store an empty fact")
        # Kept under its own name: the code below reuses `topic` for the
        # sensitive-topic label a held-back card carried.
        file_under = topic
        now = time.time()
        meta = dict(meta or {})
        said = None
        if valid_from is None:
            try:
                said = true_from(text, now)
            except Exception:
                said = None          # an unreadable date is the old behaviour
            if said is not None:
                meta["true_from"] = TRUE_FROM_SAID
        if TRUE_UNTIL not in meta:
            # "True until" (smarter memory dates, 2026-09-28): the end the
            # words give, kept as a LABEL - valid_to is not touched, so the
            # fact is never hidden on its own (see true_until above).
            try:
                until = true_until(text, now)
            except Exception:
                until = None         # an unreadable date is no end date
            if until is not None:
                meta[TRUE_UNTIL] = until["end"]
                meta[TRUE_UNTIL_SAID] = until["said"]
        with _LOCK, closing(self._connect()) as c:
            if meta.get("proposal_id") is not None and not meta.get("sensitive"):
                # A card held back for a sensitive topic, accepted: the fact
                # keeps the topic, so read-aloud and web search still treat
                # it as sensitive (saved_topic; the memory review, B13).
                topic = _card_topic(c, meta.get("proposal_id"))
                if topic:
                    meta["sensitive"] = topic
            old = None
            if supersedes:
                old = c.execute("SELECT valid_from, valid_to, meta FROM facts WHERE id=?",
                                (supersedes,)).fetchone()
            # Older news never replaces newer news: only when BOTH dates are
            # the owner's own words. A date that is only when Jarvis was told
            # says nothing about when the old fact became true.
            older_than = None
            if (old is not None and said is not None and said_from(old["meta"])
                    and (old["valid_to"] is None or old["valid_to"] > now)
                    and said < float(old["valid_from"])):
                older_than = float(old["valid_from"])
            if older_than is None:
                cur = c.execute(
                    "INSERT INTO facts (text, source, created, valid_from, meta)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (text, source, now, valid_from or said or now, json.dumps(meta)))
            else:
                # History from the start: true from its own date until the
                # newer fact began, and never in use - retired_at now, and
                # retired_by the fact that is newer, so timeline() shows the
                # two in order and erasing that fact erases this one too
                # (its earlier wordings, erase()).
                cur = c.execute(
                    "INSERT INTO facts (text, source, created, valid_from, valid_to,"
                    " retired_at, retired_by, meta) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (text, source, now, said, older_than, now, int(supersedes),
                     json.dumps(meta)))
            fid = cur.lastrowid
            # A reworded fact stays where the owner put the old one.
            kept = c.execute("SELECT preference FROM facts WHERE id=?",
                             (int(supersedes),)).fetchone() if supersedes else None
            c.execute("UPDATE facts SET preference=? WHERE id=?",
                      (kept[0] if kept and kept[0] is not None else int(is_preference(text)), fid))
            self.last_older_news = older_than is not None
            if older_than is not None:
                self.last_supersede_failed = False
                try:
                    if fw is not None:
                        fw.audit_log("memory.older_news", {"new": fid, "kept": supersedes})
                except Exception:
                    pass
            elif supersedes:
                # Both axes. A correction arriving now means we learned now
                # (retired_at). The old fact stopped being true when the new
                # one's own words say it began - if they say, and it is after
                # the old one began - and otherwise now. Callers that know
                # the real date call retire() with it before adding.
                end = now
                if old is not None and said is not None and said > float(old["valid_from"]):
                    end = said
                # "Still in use" is valid_to NULL OR in the future - the rule
                # every reader uses. This matched `valid_to IS NULL` only, so
                # a fact that ends later (a lease to December) could never be
                # corrected (the bug fixed with memory idea 4, 2026-09-26).
                done = c.execute(
                    "UPDATE facts SET valid_to=?, retired_at=?, retired_by=?"
                    " WHERE id=? AND (valid_to IS NULL OR valid_to > ?)",
                    (end, now, fid, supersedes, now))
                if done.rowcount:
                    # The old wording is history now: its names and the
                    # "sister" it taught stop being looked up (the entity
                    # layer). The new wording links its own below.
                    self._unlink_safely(c, int(supersedes))
                if done.rowcount == 0:
                    # Already retired - and that is the DOCUMENTED workflow,
                    # not a failure. retire()'s own docstring tells a caller
                    # who knows the real date to "call retire() with it before
                    # adding", which sets valid_to and makes the UPDATE above
                    # match nothing. So "I moved in January, I am telling you
                    # in March" left retired_by NULL, broke the chain
                    # timeline() walks, and logged memory.supersede_missed on
                    # a correction that was filed exactly as instructed.
                    #
                    # Link it without touching either date: the valid_to the
                    # caller set is the one they meant, and retire() is still
                    # one-way. retired_by IS NULL so this cannot re-point a
                    # fact that some other version already superseded.
                    done = c.execute(
                        "UPDATE facts SET retired_by=?"
                        " WHERE id=? AND retired_by IS NULL", (fid, supersedes))
                    if done.rowcount:
                        # retire() first, then this: a dated correction, not
                        # a Forget - it stays recallable history (B15).
                        _set_meta(c, int(supersedes), forgotten_at=None)
                if done.rowcount == 0:
                    # The caller believes it filed a correction that retired
                    # the old fact. It did not - the id does not exist, or was
                    # already retired - and add() returning the new id either
                    # way said nothing. retire() reports this; so does this.
                    self.last_supersede_failed = True
                    try:
                        if fw is not None:
                            fw.audit_log("memory.supersede_missed",
                                         {"new": fid, "wanted": supersedes})
                    except Exception:
                        pass
                else:
                    self.last_supersede_failed = False
            self._embed_rows(c, [(fid, text)])
            # The entity layer: who and what this SAVED fact names, found
            # without a model, in the same breath as the save. Never raises -
            # like _embed_rows, the fact is already stored by now. Not for
            # older news: it is history from the start, like a retired fact.
            if older_than is None:
                self._link_safely(c, fid, text)
            self._file_topic_safely(c, fid, text, meta, file_under, supersedes)
            c.commit()
            try:
                waiting = c.execute("SELECT 1 FROM entity_merge_asks"
                                    " WHERE state='waiting' LIMIT 1").fetchone()
            except _DB_ERRORS:
                waiting = None
        if waiting:
            self.raise_merge_cards()
        return fid

    #: The name jarvis_hud reaches for in one place. Same call, kept so a
    #: caller written against either name works.
    add_fact = add

    def _file_topic_safely(self, c, fid: int, text: str, meta: dict, topic,
                           supersedes) -> None:
        """File a just-saved fact under a topic, in the same breath as the
        save. Never raises (like _link_safely): the fact is already stored,
        and an unfiled fact just follows the Unsorted topic."""
        try:
            if topic is None:
                jt = sys.modules.get("jarvis_topics")
                fn = getattr(jt, "label_new_fact", None) if jt is not None else None
                if fn is not None:
                    fn(c, int(fid), text, meta, supersedes)
                return
            row = topic if isinstance(topic, dict) else {"topic_id": topic}
            tid = row.get("topic_id")
            if isinstance(tid, bool) or not isinstance(tid, int):
                return
            if not c.execute("SELECT 1 FROM topics WHERE id=?", (tid,)).fetchone():
                return
            alt = row.get("alt_topic_id")
            alt = alt if (isinstance(alt, int) and not isinstance(alt, bool)
                          and c.execute("SELECT 1 FROM topics WHERE id=?", (alt,)).fetchone()
                          and alt != tid) else None
            how = row.get("how") if row.get("how") in ("rule", "model", "owner", "new") else "owner"
            c.execute("INSERT OR REPLACE INTO fact_topics (fact_id, topic_id, alt_topic_id,"
                      " how, checked, assigned) VALUES (?,?,?,?,?,?)",
                      (int(fid), tid, alt, how, 1 if row.get("checked") else 0, time.time()))
        except Exception:
            pass

    def retire(self, fact_id: int, replaced_by: Optional[int] = None,
               valid_to: Optional[float] = None) -> bool:
        """Stop recalling a fact. Never deletes it.

        retired_at is always now - that is when this machine learned. valid_to
        is when the fact stopped being TRUE, which defaults to now but is the
        parameter to pass when you know better: "I moved in January" told in
        March is retire(id, valid_to=<january>), and the row then says both
        things at once.

        A valid_to in the future is allowed and means exactly what it says -
        a lease that ends in December is not retired today - so nothing that
        reads these rows may treat "valid_to is not NULL" as "not current".
        """
        with _LOCK, closing(self._connect()) as c:
            now = time.time()
            # A "Still true?" or "Which is true now?" card from the overnight
            # tidy (jarvis_tidy.py), being accepted this moment: the owner
            # said the fact has ENDED - on the date its own words gave, or
            # because a newer fact replaced it - which is history, not a
            # Forget. See _tidy_ending(). Anything else is unchanged.
            ended = False
            if replaced_by is None and valid_to is None:
                tidy = _tidy_ending(c, int(fact_id), now)
                if tidy is not None:
                    ended = True
                    replaced_by, valid_to = tidy
            vt = now if valid_to is None else float(valid_to)
            # retired_at only once the fact has actually STOPPED being
            # recalled. A valid_to in the future has not happened yet - the
            # docstring above says so, current_facts(), status() and search()
            # all agree, and known_at() did not: it reads retired_at, so a
            # lease recorded in October as ending in December vanished from
            # the memory pane's as-of view the moment it was entered, while
            # recall went on injecting it into prompts. Two screens, opposite
            # answers, no error anywhere. Nothing was retracted, so nothing is
            # stamped; when December arrives the fact leaves current_facts on
            # the valid-time axis, which is the axis that ended it.
            #
            # This diverges from bitemporal.patch, which stamps now
            # unconditionally. The patch predates retire() taking a date.
            ra = now if vt <= now else None
            # "Still in use" is valid_to NULL OR in the future, the rule
            # every reader uses. `valid_to IS NULL` alone meant a fact that
            # ends later (a lease to December) could never be forgotten, and
            # a "stop using this fact?" card on it did nothing (the bug fixed
            # with memory idea 4, 2026-09-26).
            forgot_in = None
            cur = c.execute("UPDATE facts SET valid_to=?, retired_at=?, retired_by=?"
                            " WHERE id=? AND (valid_to IS NULL OR valid_to > ?)",
                            (vt, ra, replaced_by, fact_id, now))
            if cur.rowcount and ra is not None and replaced_by is None and not ended:
                # A Forget (the route, or a "stop using this fact?" card):
                # both apps promise "Jarvis will not use it again", so a
                # question about the past must not bring it back either
                # (jarvis_past.forgotten; the memory review, B15). Marked,
                # never deleted. A correction is not a Forget: add(supersedes=)
                # clears this mark when it links a fact retired here first.
                _set_meta(c, int(fact_id), forgotten_at=now)
                got = c.execute("SELECT meta FROM facts WHERE id=?", (int(fact_id),)).fetchone()
                forgot_in = _fact_conversation_id(got[0] if got else None)
            if cur.rowcount and ra is not None:
                # Forget (or a correction) takes the fact's links and the
                # aliases it taught with it: "sister" stops meaning Priya the
                # moment "My sister is called Priya" is forgotten. A lease
                # that ends later is still current, so it keeps them until
                # then - and every lookup checks the fact is current anyway.
                self._unlink_safely(c, int(fact_id))
            c.commit()
            done = cur.rowcount > 0
        # After the commit, outside the store's lock: the learner stops
        # learning this again from the turns it has already read
        # (jarvis_auto_learn.forgotten_in, research audit 2026-09-28 §8.6 A).
        if forgot_in:
            _tell_learner_forgotten(forgot_in, erased=False)
        # rowcount, not None. "Retired a fact that was already retired" and
        # "retired the fact" have to be distinguishable, or the caller
        # cannot tell a no-op from a change.
        return done

    def edit(self, fact_id: int, text: str) -> bool:
        """Correct a fact's wording in place. Used by the memory pane.

        Re-embeds, because the trigger updates FTS but nothing updates the
        vector - leaving the old meaning indexed against the new words.
        """
        text = " ".join(str(text).split())
        if not text:
            return False
        with _LOCK, closing(self._connect()) as c:
            # A retired fact is history. bitemporal's whole premise is that a
            # superseded version stays readable as it was; rewriting one makes
            # "where did I live last year" answer with today's words.
            row = c.execute("SELECT valid_to FROM facts WHERE id=?", (fact_id,)).fetchone()
            # Still in use = valid_to NULL or in the future (a lease that ends
            # in December is still current, and can be reworded).
            if row is None or (row["valid_to"] is not None and row["valid_to"] <= time.time()):
                return False
            cur = c.execute("UPDATE facts SET text=?, embedded=0 WHERE id=?", (text, fact_id))
            if cur.rowcount:
                # DELETE THE OLD VECTOR FIRST. The FTS trigger has already
                # reindexed the new words, but if the new text fails to embed
                # - NaN, model down, width mismatch - _embed_rows skips its
                # INSERT OR REPLACE and the PREVIOUS text's vector stays in
                # facts_vec. Words and meaning then point at different facts:
                # measured, a row edited from "allergic to penicillin" to
                # "enjoys long walks" was still returned for "allergic to
                # penicillin" with zero word overlap.
                if self._vec_ok:
                    try:
                        c.execute("DELETE FROM facts_vec WHERE fact_id=?", (fact_id,))
                    except Exception:
                        pass
                self._embed_rows(c, [(int(fact_id), text)])
                # New words, new "true until": the end date is read from the
                # words, so a reworded end date replaces the old one, and a
                # wording with none takes it away (2026-09-28).
                try:
                    until = true_until(text)
                except Exception:
                    until = None
                _set_meta(c, int(fact_id),
                          **{TRUE_UNTIL: until["end"] if until else None,
                             TRUE_UNTIL_SAID: until["said"] if until else None})
                # New words, new links: the old wording's names and aliases
                # go, and whatever the new wording names is linked instead
                # (first, so a name both wordings say keeps its entry).
                try:
                    self._unlink_fact(c, int(fact_id), new_text=text)
                except Exception:
                    self._entity_errors += 1
            c.commit()
            return cur.rowcount > 0

    def erase(self, fact_id: int, *, earlier: bool = True,
              also_delete_conversation: bool = False) -> Optional[dict]:
        """"Erase the words": wipe one fact's text for good. Keep its dates.

        The owner's decision of 2026-09-24 (CLAUDE.md). Forget (retire())
        hides a fact and keeps its words as history; this is the second
        action, for words that must really be gone. It is the one place in
        this store that destroys anything, so it destroys exactly one thing -
        the words - and keeps the row:

          * `text` becomes ERASED_TEXT, a fixed marker with no words in it.
          * `meta` keeps only ERASE_KEEPS_META - dates, ids, where it came
            from, and its "Between us" tag if it had one (`kind`, 2026-09-27
            - a label, never words, so the owner's history still shows a
            shared joke sat here) - and drops everything else, above all
            `message_hash` (a hash of the words, which a guess can be
            checked against) and `conversation_id` (which points at where
            the words were said).
          * the word-search row (facts_fts) and the meaning vector
            (facts_vec) for this id are deleted - they are the words too.
          * if the fact is still current, it is retired exactly as retire()
            stamps it (valid_to and retired_at = now); a fact already retired
            keeps the dates it has.
          * `erased_at` records when. id, created, valid_from, valid_to,
            retired_at, retired_by and source are left as they were, so the
            history, the supersede chain and "what did you know in June"
            still show that a fact was here - and never what it said.
          * every COPY of the words elsewhere in this file goes too: the
            review-queue rows that became this fact or named it as the fact
            they would replace, and any queue row holding exactly these
            words (a card still waiting with them is turned down - keeping
            it would keep the words). See _erase_copies().
          * then the file itself: word search is compacted ('optimize'), and
            the whole file is rebuilt (VACUUM), so the words are gone from
            memory.db rather than merely unreachable, and the write-ahead log
            (the -wal file) is checkpointed and truncated to nothing. The
            VACUUM is not belt-and-braces: secure_delete does not cover a row
            overwritten in place, and the leftovers it leaves are exactly the
            words this action promises to destroy. See _scrub_file().

        Works on a current fact AND on one already forgotten (retired), so
        the owner can erase something forgotten earlier. Erasing an erased
        fact again changes nothing but re-runs the clean-up.

        THE EARLIER WORDINGS GO TOO (security audit L3, 2026-09-25). A fact
        that was reworded (/api/memory/edit) or corrected is a NEW row that
        supersedes the old one, and the old row keeps the old words as
        history ("Owner's bank PIN is 4821" under "... 4822"). Erasing only
        the newest row left the earlier words in memory.db - and the phone,
        which lists only current facts, could never reach them. So `earlier`
        (the default) erases, the same way, every row this fact replaced,
        and every row THOSE replaced: the whole chain of this fact's earlier
        wordings, found by `retired_by`. Never a LATER one - erasing an old
        wording does not erase the fact that replaced it, which may be what
        the owner still wants remembered.

        ALSO DELETE THE CHAT IT CAME FROM (the owner's decision, 2026-09-27):
        `also_delete_conversation`, off by default. A fact's `meta` records
        the `conversation_id` it was said in (chat-history.patch) until this
        very method strips it out above - so THIS fact's own conversation_id
        is read from the row before that happens, and, if the flag is set and
        one is on record, the whole conversation is deleted from chat history
        the same way `/api/history/delete` does (`jarvis_chat_log.delete()`) -
        every turn of it, not only the one that taught this fact. Only for
        the fact named in THIS call, never for the earlier wordings `earlier`
        erases alongside it (a reworded fact may have been said in a
        different conversation than the one that replaced it, and the owner
        asked to delete one chat, not every chat a fact ever passed through).
        A fact with no conversation_id on record (never had one, or was
        already erased once, which took it out) simply has nothing to
        delete - `chat_deleted` is false, and nothing else happens.

        Returns None if there is no such fact, else
        {"id", "erased_at", "already_erased", "retired_now", "file_clean",
        "copies", "earlier", "chat_deleted"} - `earlier` the ids of the
        earlier wordings erased with it, `chat_deleted` whether this fact's
        own conversation was found and deleted. Never the words.
        """
        fid = int(fact_id)
        if earlier:
            out = self.erase(fid, earlier=False,
                              also_delete_conversation=also_delete_conversation)
            if out is None:
                return None
            chain = self._earlier_wordings(fid)
            for old in chain:
                done = self.erase(old, earlier=False)
                if done is not None and not done["file_clean"]:
                    out["file_clean"] = False
            out["earlier"] = chain
            return out
        with _LOCK, closing(self._connect()) as c:
            row = c.execute("SELECT * FROM facts WHERE id=?", (fid,)).fetchone()
            if row is None:
                return None
            row = dict(row)
            old_text = str(row.get("text") or "")
            already = row.get("erased_at") is not None
            # Read BEFORE _erased_meta() strips it below - this is the one
            # chance to know where these words were said.
            conversation_id = None if already else _fact_conversation_id(row.get("meta"))
            now = time.time()
            # Before any write on this connection: freed space is zeroed.
            try:
                c.execute("PRAGMA secure_delete=ON")
            except _DB_ERRORS:
                pass
            c.execute("BEGIN IMMEDIATE")
            try:
                vt, ra = row.get("valid_to"), row.get("retired_at")
                retired_now = False
                # The same rule every reader uses for "current": valid_to
                # NULL or still in the future. A lease that ends in December
                # is current today, and an erased fact must never be recalled
                # again, so it is retired now too (retire() uses the same rule
                # since 2026-09-26; it used to match valid_to IS NULL only).
                if vt is None or float(vt) > now:
                    vt, retired_now = now, True
                if ra is None and float(vt) <= now:
                    ra = now
                erased_at = row.get("erased_at") if already else now
                c.execute("UPDATE facts SET meta=?, valid_to=?, retired_at=?, erased_at=?,"
                          " embedded=0 WHERE id=?",
                          (json.dumps(_erased_meta(row.get("meta"))), vt, ra, erased_at, fid))
                if not already:
                    # The UPDATE OF text trigger takes the OLD words out of
                    # facts_fts and puts the marker in; the marker then comes
                    # out too, so an erased fact is found by no word at all.
                    # Only when the words are still there: run on a row that
                    # is already the marker, the trigger would ask FTS5 to
                    # delete an entry it no longer has, which corrupts it.
                    c.execute("UPDATE facts SET text=? WHERE id=?", (ERASED_TEXT, fid))
                    c.execute("INSERT INTO facts_fts(facts_fts, rowid, text)"
                              " VALUES('delete', ?, ?)", (fid, ERASED_TEXT))
                if self._vec_ok:
                    try:
                        c.execute("DELETE FROM facts_vec WHERE fact_id=?", (fid,))
                    except _DB_ERRORS:
                        pass
                copies = _erase_copies(c, fid, old_text if not already else "", now)
                # The entity layer: this fact's links and the aliases it
                # taught go, and so does every name that no other fact still
                # says - with any "are these the same?" card that showed it.
                # Inside this transaction, on this secure_delete connection,
                # so the scrub below zeroes those bytes too. Not "safely":
                # an erase that could not take the names out must fail.
                copies += self._unlink_fact(c, fid, now=now)
                _repeats_to_the_day(c, fid)
                c.execute("COMMIT")
            except Exception:
                try:
                    c.execute("ROLLBACK")
                except _DB_ERRORS:
                    pass
                raise
            file_clean = _scrub_file(c)
        try:
            if fw is not None:
                fw.audit_log("memory.erased", {"id": fid})   # the id only, never the words
        except Exception:
            pass
        # DELETION REACHABILITY (audit DATA D5, 2026-10-18): a receipt's summary
        # or its before/after snapshot can quote words a tool was given, and a
        # private word is not a secret shape the receipts scrubber removes. Ask
        # the receipts store to replace these words now. Best effort on purpose:
        # the words are already out of memory.db above, and a missing or failing
        # receipts module must not turn a finished erase into an error.
        try:
            import jarvis_receipts
            jarvis_receipts.purge_words(old_text)
        except Exception:
            pass
        # The file time machine keeps previous file bytes; a forgotten fact's
        # words can sit in one of those copies. Remove the UNPINNED copies that
        # contain them; a pinned version is the owner's own decision to keep
        # (audit DATA D2/D5). Best effort, same reason as the receipts purge.
        try:
            import jarvis_file_guardian
            jarvis_file_guardian.purge_words(old_text)
        except Exception:
            pass
        # Chat history is a different file with its own lock (jarvis_chat_log
        # .py) - done after this store's own transaction and scrub, so a slow
        # or failing chat-history delete can never leave a fact half-erased.
        if conversation_id:
            _tell_learner_forgotten(conversation_id, erased=True)
        chat_deleted = False
        if also_delete_conversation and conversation_id and _chat_log is not None:
            try:
                chat_deleted = bool(_chat_log.delete(conversation_id))
            except Exception:
                chat_deleted = False
        return {"id": fid, "erased_at": erased_at, "already_erased": already,
                "retired_now": retired_now, "file_clean": file_clean, "copies": copies,
                "earlier": [], "chat_deleted": chat_deleted}

    def _earlier_wordings(self, fact_id: int) -> list:
        """The ids of every fact `fact_id` replaced, directly or through
        another: the rows whose `retired_by` leads, step by step, to it.
        Oldest last. A loop in the links (which add() cannot make, but a
        hand-edited file could) is walked once."""
        seen, chain, todo = {int(fact_id)}, [], [int(fact_id)]
        with _LOCK, closing(self._connect()) as c:
            while todo:
                cur = todo.pop(0)
                for (i,) in c.execute("SELECT id FROM facts WHERE retired_by=? ORDER BY id DESC",
                                      (cur,)).fetchall():
                    if i not in seen:
                        seen.add(i)
                        chain.append(i)
                        todo.append(i)
        return chain

    def fact_history(self, fact_id: int, limit: Optional[int] = None) -> Optional[list]:
        """"History of this fact" (docs/JARVIS-API.md section 71): every
        version of one fact - the wordings it replaced and the ones that
        replaced it - oldest first, as raw rows. None if there is no such
        fact. At most FACT_HISTORY_MAX rows (or `limit`); a loop in the
        links (which add() cannot make, but a hand-edited file could) is
        walked once.

        A "version" is a row joined to this one by `retired_by`, the column
        add(supersedes=...) and the Reword route write: the old row's
        `retired_by` is the id of the row that replaced it. Every row reached
        that way, in either direction, is part of the history - including a
        correction kept as older news (ARCHITECTURE section 5, "Real true
        from dates"), which points at the newer fact it did NOT replace.

        Adapted from supermemory's VersionChainIndex.getChain
        (packages/memory-graph/src/canvas/version-chain.ts, read 2026-09-28),
        MIT License, Copyright (c) 2025 supermemory - the full notice is in
        THIRD-PARTY-NOTICES.txt. What changed: supermemory's link points
        back (a memory names its parent), Jarvis's points forward (an old
        fact names what replaced it); supermemory follows the first branch
        only, this walks every link both ways, because a Jarvis fact can
        have two earlier versions; and the rows are read from this store by
        id instead of from a map built once per render.

        Reads only. The words of an ERASED row are the marker, and callers
        must never show them - fact_history_view() sends "" in their place."""
        cap = FACT_HISTORY_MAX if limit is None else max(1, int(limit))
        fid = int(fact_id)
        with _LOCK, closing(self._connect()) as c:
            first = c.execute("SELECT * FROM facts WHERE id=?", (fid,)).fetchone()
            if first is None:
                return None
            rows = {fid: dict(first)}
            todo = [fid]
            while todo and len(rows) < cap:
                cur = rows[todo.pop(0)]
                # Backward: the rows this one replaced.
                near = c.execute("SELECT * FROM facts WHERE retired_by=? ORDER BY id",
                                 (int(cur["id"]),)).fetchall()
                # Forward: the row that replaced this one.
                if cur.get("retired_by") is not None:
                    nxt = c.execute("SELECT * FROM facts WHERE id=?",
                                    (int(cur["retired_by"]),)).fetchone()
                    if nxt is not None:
                        near.append(nxt)
                for r in near:
                    if r["id"] not in rows and len(rows) < cap:
                        rows[r["id"]] = dict(r)
                        todo.append(r["id"])
        return sorted(rows.values(), key=_version_order)

    # Counted rather than logged: this module has no logger, and a print on a
    # background thread in a windowed app goes to a closed handle. status() is
    # where it becomes visible.
    _bad_vectors = 0

    def _embed_rows(self, c, rows: list[tuple[int, str]]) -> int:
        """Embed and index. Returns how many rows were actually written.

        A count, not None: backfill_embeddings loops until this stops making
        progress, and a version that returned nothing would either loop for
        ever or stop after one batch depending on how the caller guessed.

        AND IT NEVER RAISES. Restored from memory-safety.patch, whose copy of
        this docstring is the original's: "add_fact's INSERT has already
        committed by the time this runs (isolation_level=None), so an
        exception escaping here reported failure for a fact that was in fact
        stored - and each retry of the 'failed' accept wrote another copy of
        it." Measured with an embedder whose embed() returns None: add()
        raised TypeError, one row was in facts, the retry raised again, and
        two identical facts were stored.

        The shipped embedders cannot do that. A test double, a half-installed
        engine, or a future embedder can, and the caller cannot tell the
        difference - so the whole body is guarded, not only the parts that
        looked risky.
        """
        if not rows or not self._vec_ok:
            return 0
        try:
            vecs = list(self.embedder.embed([t for _, t in rows]))
        except Exception:
            return 0
        try:
            dim = int(self.embedder.dim)
        except Exception:
            # An embedder with no usable dim cannot be width-checked, so
            # nothing it produces may be stored.
            return 0
        done = 0
        for (fid, _), v in zip(rows, vecs):
            try:
                v = list(v)
            except TypeError:
                # An embedder that returned a scalar, or a flat list of floats
                # for one text (the single-vector API mistake). Outside the
                # try this raised out of add() and the fact was never stored -
                # "DEGRADES, NEVER FAILS" says it must be stored and merely
                # unembedded.
                continue
            if not _usable_vector(v, dim):
                # Leave embedded=0, exactly as a failed INSERT does. The row
                # stays findable by WORDS, and backfill will try it again when
                # a better model is installed. Storing it would make the fact
                # permanently unreachable and say nothing about it anywhere.
                self._bad_vectors += 1
                continue
            try:
                c.execute("INSERT OR REPLACE INTO facts_vec (fact_id, embedding) VALUES (?, ?)",
                          (fid, _pack(v)))
                c.execute("UPDATE facts SET embedded=1 WHERE id=?", (fid,))
                done += 1
            except Exception:
                continue
        return done

    def backfill_embeddings(self, batch: int = 64, limit: Optional[int] = None) -> int:
        """Embed anything that was stored while no model was available.

        `limit` bounds ONE call to at most that many rows - the learning pass
        asks for a small number on every pass (owner's 2026-11-10 10:40 PT
        ruling, Q6 Bug 6A: this method existed with no caller at all, so a
        fact saved while the embedding model was down stayed keyword-only for
        ever, and `status()` honestly reported `unembedded: 4`). The default
        None keeps the original "until nothing more can be embedded" behaviour
        every existing caller and test relies on.
        """
        cap = None if limit is None else max(0, int(limit))
        done = 0
        while True:
            take = batch if cap is None else min(batch, cap - done)
            if take <= 0:
                break
            with _LOCK, closing(self._connect()) as c:
                # Never an erased fact: its text is only the marker, and a
                # vector of "[erased]" would be a search hit for nothing.
                rows = c.execute("SELECT id, text FROM facts WHERE embedded=0"
                                 " AND erased_at IS NULL LIMIT ?",
                                 (take,)).fetchall()
                if not rows:
                    break
                wrote = self._embed_rows(c, [(r["id"], r["text"]) for r in rows])
                c.commit()
                if not wrote:
                    # No vector table, no embedder, or every row was refused.
                    # The next SELECT would return these same rows, so
                    # continuing spins on them forever.
                    break
                done += wrote
        return done

    def import_legacy(self, path: Optional[Path] = None) -> int:
        """Pull facts out of an older store. Best-effort, never destructive."""
        src = Path(path) if path else (_config_dir() / "facts.json")
        if not src.is_file():
            return 0
        try:
            rows = json.loads(src.read_text(encoding="utf-8-sig"))
        except Exception:
            return 0
        if isinstance(rows, dict):
            rows = rows.get("facts") or []
        n = 0
        for r in rows:
            text = r.get("text") if isinstance(r, dict) else str(r)
            if not text:
                continue
            try:
                self.add(text, source=(r.get("source") if isinstance(r, dict) else "") or "legacy")
                n += 1
            except Exception:
                continue
        return n

    # ---- reading ----------------------------------------------------------

    def _word_floor(self, c, terms: list, rows: list, floor: float) -> list:
        """The word-search hits that match at least `floor` of the question.

        Each content word of the question is weighted by how rare it is in
        the store, ln(1 + (N + 1) / (df + 0.5)), and a hit's share is the
        weight of the words it contains over the weight of all of them.

        Not bm25's own idf, ln(1 + (N - df + 0.5) / (df + 0.5)), which was
        tried first: it gives a word that is in EVERY fact a weight of almost
        nothing, so in a small store where every fact mentions the laptop,
        "what did I say about my laptop" weighed "laptop" at 0.18 against
        1.79 for "about" and floored the right fact away. This one still
        ranks rare words above common ones, and never weighs a word at zero. Which words a hit contains is asked of FTS5 itself,
        one word at a time, so the Porter stemming is the index's own and
        "lives" still matches "live".

        Two small queries per content word (a question has one to six), and
        only over the hits already found. If anything here fails the hits
        come back unfiltered: this decides relevance, not safety, and the
        old behaviour is the right thing to degrade to.
        """
        terms = _floor_terms(terms)
        if floor <= 0 or not rows or all(t in _MONTH_NAMES for t in terms):
            # Nothing left to judge by ("what's my name?" is all frame, and
            # "what did I do in June?" is frame and a month): the hits
            # stand, as they always did.
            return rows
        try:
            n = c.execute("SELECT COUNT(*) FROM facts").fetchone()[0]
            ids = [row["rowid"] for row in rows]
            marks = ",".join("?" * len(ids))
            weight, has = {}, {}
            for t in terms:
                q = f'"{t}"'
                df = c.execute("SELECT COUNT(*) FROM facts_fts WHERE facts_fts MATCH ?",
                               (q,)).fetchone()[0]
                weight[t] = math.log(1.0 + (n + 1.0) / (df + 0.5))
                has[t] = {r[0] for r in c.execute(
                    "SELECT rowid FROM facts_fts WHERE facts_fts MATCH ?"
                    f" AND rowid IN ({marks})", (q, *ids))}
            total = sum(weight.values())
            if total <= 0:
                return rows
            keep = [row for row in rows
                    if sum(w for t, w in weight.items() if row["rowid"] in has[t]) / total
                    >= floor - 1e-9]
            months = [t for t in terms if t in _MONTH_NAMES]
            if not months:
                return keep
            # A hit that matches NOTHING but the month ("in June") counts
            # only when that month is when the fact's own words say it
            # became true ("... a Pixel 8 in June 2026", memory idea 4):
            # that is evidence about June. "Viktor's birthday is on 15 June"
            # is not - measured, a thousand such facts pushed "Owner lives
            # in York" out of "Where did I live in May?" (B2's first cut).
            only = [row for row in keep
                    if not any(row["rowid"] in has[t] for t in terms if t not in months)]
            if not only:
                return keep
            dated = {}
            ids = [row["rowid"] for row in only]
            for fid, vf, meta in c.execute(
                    f"SELECT id, valid_from, meta FROM facts WHERE id IN "
                    f"({','.join('?' * len(ids))})", ids):
                if said_from(meta) and isinstance(vf, (int, float)):
                    dated[fid] = time.localtime(vf).tm_mon
            want = {_MONTH_NUM[t] for t in months}
            drop = {row["rowid"] for row in only if dated.get(row["rowid"]) not in want}
            return [row for row in keep if row["rowid"] not in drop]
        except Exception:
            return rows

    def search(self, query: str, k: int = 8, candidates: int = 50,
               at: Optional[float] = None, include_retired: bool = False,
               known_at: Optional[float] = None,
               word_floor: Optional[float] = None,
               entities: bool = False, rerank: bool = False,
               said_again: bool = False, topics: str = "use",
               every_project: bool = False) -> list[dict]:
        """Words and meaning, fused with reciprocal rank fusion.

        at          VALID time: only facts true at that moment (default now).
        known_at    TRANSACTION time: only facts this machine BELIEVED at that
                    moment - the same condition known_at() uses, created <= t
                    and not yet retired at t. On its own it answers "what did
                    Jarvis think in June", right or wrong, so the valid-time
                    filter is then applied only when `at` is given as well.
        include_retired  skip the valid-time filter (timeline()).
        word_floor  the share of the question a word-search hit must match;
                    None is _MIN_WORD_SHARE, 0 turns it off (find_one does).
        entities    the entity layer (chat recall asks for it, through
                    jarvis_past.recall; nothing else does). The question's
                    words are looked up in the alias table - "my sister's"
                    finds Priya - the full names are added to the question
                    for word and meaning search, and the facts linked to
                    those people and things are a THIRD list in the fusion.
                    No model is asked. k and both floors are unchanged, and
                    a link can only add a candidate. JARVIS_MEMORY_ENTITIES=0
                    turns it off.
        rerank      the re-ranker (memory idea 1, above; chat recall asks for
                    it, through jarvis_past.recall): the first RERANK_POOL
                    facts that pass every filter are re-ordered by it before
                    the first k are kept. Without a loaded re-ranker, or on
                    any failure, the merged order - exactly as without it.
        said_again  the "said again" tie-break (milestone 12, above; chat
                    recall asks for it, through jarvis_past.recall). Only
                    while _SAID_AGAIN_TIEBREAK is on (it is off by default):
                    facts in the final list with exactly the same score are
                    put in "said again" order, most first. The same facts,
                    the same number; off, or on with no ties, the order is
                    exactly what it would have been.
        topics      topic controls (docs/TOPIC-CONTROLS-DESIGN.md section 4.2):
                    "use" (the default) keeps out every fact whose topic may
                    not be used in an answer, INSIDE the candidate lists, so
                    the best allowed facts fill the slots; "visible" keeps
                    out only an OFF topic's facts; "all" is for a reader that
                    only protects the owner and never shows the text to a
                    model (duplicate checks, the chatbot leak check) - each
                    is listed in test_topics_leaks.py. With every topic on
                    "both" the result is identical to before.

        every_project  for the owner's own search page only: show project facts
                    even while they are kept out of chats (project_hidden).
        """
        at_given = at is not None
        if topics not in _TOPIC_KINDS:
            topics = "use"                # an unknown word is the safe one
        query = " ".join(str(query).split())
        if not query:
            return []
        if k <= 0:
            # The truncation below appends and THEN checks `len(out) >= k`, so
            # k=0 returned exactly one fact. That reads as an off-by-one and is
            # worse than one, because this is the function that decides what
            # private text goes into a prompt: someone setting the recall width
            # to zero to turn recall OFF still got a fact in every request.
            return []
        at = time.time() if at is None else at
        # Asked before the lock: it may file waiting labels, which reads here.
        inside = (project_hidden() if topics == "use" and not every_project
                  else frozenset())
        if inside is None:
            return []
        with _LOCK, closing(self._connect()) as c:
            ranks: dict[int, float] = {}
            roots: list = []
            by_topic = topic_blocked(c, topics)
            blocked = by_topic | inside
            # Over-fetch by the blocked count (capped: sqlite-vec allows 4096)
            # so the blocked ones cannot use up the slots.
            more = min(len(blocked), max(0, 4000 - candidates)) if blocked else 0
            seen_blocked: set = set()
            if entities and _ENTITY_RECALL:
                try:
                    roots, names = self._entity_hits(c, query, at)
                except Exception:
                    roots, names = [], []
                # The rewrite: "where is my sister getting married?" is also
                # searched as "... Priya", so word and meaning search can
                # find "Priya's wedding is in Lisbon". Only names the
                # question does not already say.
                have = " " + _name_key(query) + " "
                extra = [n for n in names if f" {_name_key(n)} " not in have]
                if extra:
                    query = query + " " + " ".join(extra)
            # words. Content terms only, and RAW - see _fts_terms. An
            # OR-query over every word in the question matched most of the
            # store on "the" and "is", so a fact that shared nothing but
            # function words still got a rank.
            terms = sorted(_fts_terms(query))
            try:
                if not terms:
                    raise sqlite3.OperationalError("no content terms")
                q = " OR ".join(f'"{w}"' for w in terms)
                rows = c.execute(
                    "SELECT rowid, bm25(facts_fts) AS s FROM facts_fts WHERE facts_fts MATCH ?"
                    " ORDER BY s LIMIT ?", (q, candidates + more)).fetchall()
                if blocked:
                    seen_blocked |= {row["rowid"] for row in rows if row["rowid"] in blocked}
                    rows = [row for row in rows if row["rowid"] not in blocked][:candidates]
                # The floor (F3): a hit that matches too little of the
                # question does not get a rank at all. See _MIN_WORD_SHARE.
                rows = self._word_floor(
                    c, terms, rows, _MIN_WORD_SHARE if word_floor is None else word_floor)
                for r, row in enumerate(rows, 1):
                    ranks[row["rowid"]] = ranks.get(row["rowid"], 0) + 1.0 / (60 + r)
            except _DB_OPERATIONAL:
                pass
            # meaning
            if self._vec_ok and self.embedder.semantic:
                try:
                    qv = _embed_query(self.embedder, query)
                    # A bad QUERY vector is worse than a bad stored one: it
                    # does not fail, it silently ranks the whole table by
                    # distance-from-nonsense, and those rows then outrank the
                    # keyword hits through RRF. Drop the vector vote and let
                    # FTS5 answer alone - the same thing that happens on a
                    # machine with no embedding model at all.
                    if _usable_vector(list(qv), self.embedder.dim):
                        rows = c.execute(
                            "SELECT fact_id, distance FROM facts_vec WHERE embedding MATCH ?"
                            " ORDER BY distance LIMIT ?",
                            (_pack(qv), candidates + more)).fetchall()
                        if blocked:
                            # Counted only while still within the distance
                            # floor: a far-off fact is not "left out", it
                            # simply did not match.
                            for row in rows:
                                if (row["distance"] is not None
                                        and row["distance"] > _MAX_VEC_DISTANCE):
                                    break
                                if row["fact_id"] in blocked:
                                    seen_blocked.add(row["fact_id"])
                            rows = [row for row in rows
                                    if row["fact_id"] not in blocked][:candidates]
                        for r, row in enumerate(rows, 1):
                            # Sorted by distance, so the first one that is too
                            # far ends it. Without this floor a k-NN scan
                            # returns its nearest rows for ANY query and a full
                            # k facts come back for "why is the sky blue".
                            if (row["distance"] is not None
                                    and row["distance"] > _MAX_VEC_DISTANCE):
                                break
                            ranks[row["fact_id"]] = ranks.get(row["fact_id"], 0) + 1.0 / (60 + r)
                except Exception:
                    pass
            # people and things: the facts linked to whoever the question
            # named, most names shared first, newest first. The same RRF
            # constant as the other two lists, so a linked fact that neither
            # words nor meaning found ranks like a word hit would.
            if roots:
                try:
                    linked = self._linked_facts(
                        c, roots, candidates + more, at=at,
                        include_retired=include_retired or (known_at is not None
                                                            and not at_given),
                        known_at=known_at)
                    if blocked:
                        seen_blocked |= {fid for fid in linked if fid in blocked}
                        linked = [fid for fid in linked if fid not in blocked][:candidates]
                    for r, fid in enumerate(linked, 1):
                        ranks[fid] = ranks.get(fid, 0) + 1.0 / (60 + r)
                except Exception:
                    pass

            if topics != "all":
                # The number is about topic settings only.
                _TLS.left_out = len(seen_blocked - (inside - by_topic))
            if not ranks:
                return []
            ids = sorted(ranks, key=lambda i: -ranks[i])
            marks = ",".join("?" * len(ids))
            rows = {r["id"]: dict(r) for r in c.execute(
                f"SELECT * FROM facts WHERE id IN ({marks})", ids)}

        out: list[dict] = []
        for fid in ids:
            f = rows.get(fid)
            if f is None or fid in blocked:
                continue
            # The owner's "not relevant here" / "don't bring it up" taps: only
            # for a reader that shows the words to a model (topics == "use").
            if topics == "use" and _asked_quiet(f.get("meta"), query, f.get("text") or ""):
                continue
            score = ranks[fid]
            if known_at is not None:
                # What this machine believed at known_at: the exact condition
                # known_at() uses, so the memory pane's as-of list and a
                # search as of the same moment cannot disagree.
                if f["created"] > known_at:
                    continue
                if f["retired_at"] is not None and f["retired_at"] <= known_at:
                    continue
            valid = f["valid_from"] <= at and (f["valid_to"] is None or f["valid_to"] > at)
            if (not valid and not include_retired
                    and (known_at is None or at_given)):
                continue
            f["score"] = round(score, 5)
            # Was `f["valid_to"] is None`, which disagreed with the validity
            # line above it for a valid_to in the FUTURE: the fact counted as
            # valid and was returned, then arrived flagged not-current.
            # Unreachable while retire() could only stamp now; reachable the
            # moment it takes a date. Same rule in both places.
            f["current"] = f["valid_to"] is None or f["valid_to"] > at
            out.append(f)
            if len(out) >= (max(k, RERANK_POOL) if rerank else k):
                break
        # Asked even when k facts or fewer were found (the memory review's
        # I2, "skip it then", was measured and not kept: every fact is kept
        # either way, but the order within them - recall@1 and MRR - got
        # worse without it; the time it would save shows only on the PC).
        rr_scores: dict = {}
        if rerank:
            ranked = _rerank(query, out, rr_scores)
            if ranked is not None:
                out = ranked
                if _quiet_gate_on():
                    # The "stay quiet" gate: only facts the re-ranker scored
                    # at or above RERANK_MIN go on. None passing is no
                    # recalled facts at all - the point of the gate.
                    out = quiet_gate(out, rr_scores)
        out = out[:k]
        if said_again and _SAID_AGAIN_TIEBREAK and len(out) > 1:
            try:
                out = self._said_again_ties(out, ranks, rr_scores)
            except Exception:
                pass                      # the order as it was: never an error
        if (entities and _ENTITY_RECALL and ENTITY_WHO_MAX > 0 and out
                and known_at is None and not include_retired and _ASKS_WHO.search(query)):
            # One step out from a person (the memory review, I13): the fact
            # that says WHO someone in the top facts is - only for a
            # question that asks who ("for whose wedding?"). Measured: for
            # every question, it added a wrong fact to "Which hospital was I
            # born in?" (don't-know facts 1.47 -> 1.50); asked only for
            # "who", it did not.
            try:
                out += self._who_facts(out, at, blocked)
            except Exception:
                pass
        return out

    def _said_again_ties(self, out: list, fused: dict, rr_scores: dict) -> list:
        """`out` with each run of NEIGHBOURS that tie - the same fused score,
        and the same re-ranker score when it ran - put in "said again" order,
        most first; equal counts keep their order. A permutation of `out`:
        nothing added, nothing dropped, and no fact moves past one that
        scored differently."""
        counts = {i: v["count"] for i, v in self.said_again_counts(
            [f["id"] for f in out]).items()}
        if not counts:
            return out

        def same(a: dict, b: dict) -> bool:
            if abs(fused.get(a["id"], 0.0) - fused.get(b["id"], 0.0)) > _TIE_EPS:
                return False
            if rr_scores and abs(rr_scores.get(a["id"], 0.0)
                                 - rr_scores.get(b["id"], 0.0)) > _TIE_EPS:
                return False
            return True
        res: list = []
        i = 0
        while i < len(out):
            j = i + 1
            while j < len(out) and same(out[j - 1], out[j]):
                j += 1
            run = out[i:j]
            if len(run) > 1:
                run = sorted(run, key=lambda f: -counts.get(f["id"], 0))   # stable
            res += run
            i = j
        return res

    def _who_facts(self, top: list, at: float, blocked=frozenset()) -> list:
        """For the people and things the first ENTITY_WHO_FROM of `top`
        name: the facts that say who they are - the ones that taught an
        alias ("Owner's sister is called Priya" for "Priya's wedding is in
        Lisbon") - current, not erased, not already in `top`. At most
        ENTITY_WHO_MAX, newest first."""
        have = {f["id"] for f in top}
        src = [f["id"] for f in top[:ENTITY_WHO_FROM]]
        with _LOCK, closing(self._connect()) as c:
            marks = ",".join("?" * len(src))
            ents = [r[0] for r in c.execute(
                f"SELECT DISTINCT entity_id FROM fact_entities WHERE fact_id IN ({marks})",
                src)]
            group = []
            for e in ents:
                for g in self._group(c, self._root(c, e)):
                    if g not in group:
                        group.append(g)
            if not group:
                return []
            marks = ",".join("?" * len(group))
            rows = [dict(r) for r in c.execute(
                "SELECT DISTINCT f.* FROM entity_aliases a JOIN facts f ON f.id = a.fact_id"
                f" WHERE a.entity_id IN ({marks}) AND f.erased_at IS NULL"
                " AND f.valid_from <= ? AND (f.valid_to IS NULL OR f.valid_to > ?)"
                " ORDER BY f.id DESC", (*group, at, at))]
        out = []
        for f in rows:
            if f["id"] in have or f["id"] in blocked:
                continue
            f["score"] = 0.0
            f["current"] = True
            f["who"] = True
            out.append(f)
            have.add(f["id"])
            if len(out) >= ENTITY_WHO_MAX:
                break
        return out

    # ---- "said again" (memory idea 3, 2026-09-26) -------------------------

    def said_again(self, fact_id: int, said_at: float, how: str = "typed") -> bool:
        """Record that the owner said this fact again. True if a row was
        written.

        `said_at` is when this PC saw the owner's turn arrive (the live-turn
        registry's time, jarvis_chat_log) - so the same turn, read again by
        the learner on its next pass over the conversation, is the same row
        and is not counted twice. `how` is "typed" or "voice"; the caller
        (jarvis_intake.note_said_again) has already checked the turn with
        the same rules automatic learning uses.

        Only for a fact that is still in use and whose words are not erased,
        only for a turn AFTER the fact was saved (a turn from before is the
        one it was learned from, not a repeat), and never a time in the
        future. The row holds no words: erasing the fact's words leaves it,
        like the fact's own dates. It never makes a fact harder to forget,
        correct or erase; the only thing that may read it to decide anything
        is recall's tie-break (search(said_again=True), off by default),
        which only orders facts that tie exactly."""
        if how not in ("typed", "voice"):
            return False
        try:
            t = float(said_at)
        except (TypeError, ValueError):
            return False
        now = time.time()
        if not math.isfinite(t) or t > now + 60:
            return False
        with _LOCK, closing(self._connect()) as c:
            row = c.execute("SELECT created, valid_to, erased_at FROM facts WHERE id=?",
                            (int(fact_id),)).fetchone()
            if row is None or row["erased_at"] is not None:
                return False
            if row["valid_to"] is not None and row["valid_to"] <= now:
                return False
            if t <= float(row["created"]):
                return False
            cur = c.execute("INSERT OR IGNORE INTO fact_repeats (fact_id, said_at, how)"
                            " VALUES (?, ?, ?)", (int(fact_id), t, how))
            c.commit()
            return cur.rowcount > 0

    def said_again_counts(self, ids) -> dict:
        """{fact id: {"count": times said again, "last": when, epoch
        seconds}} for those of `ids` said again at least once."""
        ids = [int(i) for i in ids or [] if isinstance(i, int) and not isinstance(i, bool)]
        if not ids:
            return {}
        out = {}
        with _LOCK, closing(self._connect()) as c:
            for i in range(0, len(ids), 500):
                part = ids[i:i + 500]
                for r in c.execute(
                        "SELECT fact_id, COUNT(*) AS n, MAX(said_at) AS last FROM fact_repeats"
                        f" WHERE fact_id IN ({','.join('?' * len(part))}) GROUP BY fact_id",
                        part):
                    out[int(r["fact_id"])] = {"count": int(r["n"]), "last": float(r["last"])}
        return out

    def get(self, fact_id: int) -> Optional[dict]:
        """One fact by id, retired or not. None if it is not there."""
        with _LOCK, closing(self._connect()) as c:
            row = c.execute("SELECT * FROM facts WHERE id=?", (int(fact_id),)).fetchone()
        return dict(row) if row else None

    def find_one(self, text: str, *, min_overlap: float = 0.5) -> Optional[dict]:
        """The one current fact a correction is about, or None.

        VERBATIM contract from memory-safety.patch, including the DICT return
        type - a first reconstruction returned an int, and the patched
        `jarvis_extract._accept` does `target["id"]`, so it raised TypeError
        on the one path that matters.

        search() is the wrong tool for this and using it cost data: it is a
        ranker, it returns its top-k whatever the query, and the top-1 for a
        string that matches nothing is an arbitrary fact - which then got
        retired. Accepting "Mario drives a 1998 Volvo" retired "Mario prefers
        tabs over spaces"; a replaces string reading "Mario's allergy" retired
        the note about Vim.

        Containment, not Jaccard: a correction names the old fact in fewer
        words than the fact itself, so the shorter side is the denominator.
        Two content words minimum, whatever the ratio - "where Mario is"
        reduces to the single word "mario", which is in half the store, and
        one common word is not an identification. When it is ambiguous the
        answer is None: two facts that disagree can be sorted out later, a
        fact retired in error cannot be got back.
        """
        want = _words(text)
        if not want:
            return None
        best, best_score = None, 0.0
        # word_floor=0: this has its own, stricter rule below (two shared
        # words and 50% containment), and a correction names facts in its
        # own words - "Mario drives a 2005 Honda" shares only two of four
        # with the fact it replaces, and the recall floor would hide it.
        # topics="all": this only decides which fact a correction is ABOUT
        # (a protective read, never shown to a model), and a correction of a
        # fact in a topic the owner turned off must still find it.
        for cand in self.search(text, k=5, word_floor=0.0, topics="all"):
            have = _words(cand["text"])
            shared = want & have
            if len(shared) < 2:
                continue
            score = len(shared) / min(len(want), len(have))
            if score > best_score:
                best, best_score = cand, score
        return best if best_score >= min_overlap else None

    def timeline(self, query: str, k: int = 20, topics: str = "visible") -> list[dict]:
        """Every version of the matching facts, retired ones included, oldest
        first - the 'where did I live last year' view. The owner's own view,
        so only an OFF topic's facts are hidden (topics="visible")."""
        hits = self.search(query, k=k, include_retired=True, topics=topics)
        if not hits:
            return []
        ids = [h["id"] for h in hits]
        seen = set(ids)
        with _LOCK, closing(self._connect()) as c:
            # Walk the retired_by chain both ways so a fact's whole history
            # comes back, not only the versions that matched the words.
            frontier = list(ids)
            while frontier:
                marks = ",".join("?" * len(frontier))
                rows = c.execute(
                    f"SELECT id, retired_by FROM facts WHERE retired_by IN ({marks})"
                    f" OR id IN (SELECT retired_by FROM facts WHERE id IN ({marks}))",
                    frontier + frontier).fetchall()
                frontier = [r["id"] for r in rows if r["id"] not in seen]
                seen.update(frontier)
            marks = ",".join("?" * len(seen))
            hist = [dict(r) for r in c.execute(
                f"SELECT * FROM facts WHERE id IN ({marks}) ORDER BY valid_from, id",
                list(seen))]
        now = time.time()
        for h in hist:
            # Same rule as search() and current_facts(). This line said
            # `h["valid_to"] is None`, so the same row came back current from
            # search and not-current from timeline - the exact disagreement
            # retire()'s docstring forbids: "nothing that reads these rows may
            # treat valid_to is not NULL as not current".
            h["current"] = h["valid_to"] is None or h["valid_to"] > now
        return hist

    def current_facts(self, limit: int = 400, topics: str = "visible") -> list[dict]:
        """What is true NOW. A valid_to in the future has not happened yet.
        The owner's own list, so the facts of an OFF topic are left out
        (topics="visible"; "all" for a caller that must see every fact)."""
        with _LOCK, closing(self._connect()) as c:
            hide = topic_blocked(c, topics)
            rows = [dict(r) for r in c.execute(
                "SELECT * FROM facts WHERE valid_to IS NULL OR valid_to > ?"
                " ORDER BY id DESC LIMIT ?", (time.time(), limit + len(hide)))]
        if hide:
            rows = [r for r in rows if r["id"] not in hide][:limit]
        return rows

    def topic_blocked(self, kind: str = "use") -> frozenset:
        """The ids of the facts the topic modes keep out ("use", "visible");
        see the module-level topic_blocked()."""
        with _LOCK, closing(self._connect()) as c:
            return topic_blocked(c, kind)

    def topic_of_facts(self, ids) -> dict:
        """{fact id: the topic id that keeps it out of answers} for the given
        facts - the id of the topic (its own or its second choice) whose mode
        may not be used, else its own topic; a fact nobody has filed is under
        Unsorted. Never raises: {} on any failure."""
        ids = [int(i) for i in ids]
        if not ids:
            return {}
        try:
            with _LOCK, closing(self._connect()) as c:
                modes = {r[0]: r[1] for r in c.execute("SELECT id, mode FROM topics")}
                out = {i: TOPIC_UNSORTED for i in ids}
                m = ",".join("?" * len(ids))
                for r in c.execute("SELECT fact_id, topic_id, alt_topic_id FROM fact_topics"
                                   f" WHERE fact_id IN ({m})", ids):
                    fid, own, alt = r[0], r[1], r[2]
                    pick = own
                    for t in (own, alt):
                        if t is not None and modes.get(t, "off") not in ("both", "use_only"):
                            pick = t
                            break
                    out[fid] = pick
                return out
        except _DB_ERRORS:
            return {}

    # ---- "Forget a time frame" (jarvis_forget_range.py, 2026-09-28) -------

    def saved_between(self, start: float, end: float, limit: int = 201) -> tuple:
        """(facts, how many) - the CURRENT facts this PC SAVED at or after
        `start` and before `end` (epoch seconds; `end` is exclusive), oldest
        first, at most `limit` of them; and how many there are in all.

        By `created` - when Jarvis learned the fact - never `valid_from`,
        which can be a "true from" date taken from the words themselves ("I
        moved here in 2019", memory idea 4): "forget what you learned last
        week" is about when Jarvis learned it. Only facts still in use
        (valid_to NULL or later - the rule every reader uses) and never an
        erased one: an already forgotten fact has nothing left to forget."""
        now = time.time()
        where = ("created >= ? AND created < ? AND erased_at IS NULL"
                 " AND (valid_to IS NULL OR valid_to > ?)")
        args = (float(start), float(end), now)
        with _LOCK, closing(self._connect()) as c:
            total = c.execute(f"SELECT COUNT(*) FROM facts WHERE {where}", args).fetchone()[0]
            rows = [dict(r) for r in c.execute(
                f"SELECT * FROM facts WHERE {where} ORDER BY created, id LIMIT ?",
                args + (max(0, int(limit)),))]
        return rows, int(total)

    def unforget(self, fact_id: int, *, stamp: float,
                 valid_to_before: Optional[float] = None) -> bool:
        """Undo ONE Forget, for "Forget a time frame"'s 10-minute Undo only.

        Puts the fact back exactly as it was: `valid_to` as before (NULL, or
        the later date a lease ends on), `retired_at` and `retired_by`
        cleared, the "forgotten" mark taken off, and its names linked again.
        ONLY when the row is still in the state that Forget left it in -
        retired at `stamp` (the retired_at retire() wrote), replaced by
        nothing, and its words not erased since. Anything else (erased in
        the meantime, corrected, forgotten again later) is left alone and
        this returns False: an Undo must never bring back words the owner
        wiped, or undo a later decision. retire() itself stays one-way for
        every other caller."""
        with _LOCK, closing(self._connect()) as c:
            row = c.execute("SELECT text FROM facts WHERE id=?", (int(fact_id),)).fetchone()
            if row is None:
                return False
            cur = c.execute(
                "UPDATE facts SET valid_to=?, retired_at=NULL, retired_by=NULL"
                " WHERE id=? AND retired_at=? AND retired_by IS NULL AND erased_at IS NULL",
                (valid_to_before, int(fact_id), float(stamp)))
            if cur.rowcount:
                _set_meta(c, int(fact_id), forgotten_at=None)
                self._link_safely(c, int(fact_id), str(row["text"]))
            c.commit()
            return cur.rowcount > 0

    # ---- a correction Atlas made by itself, and its Undo (2026-12-22) ------

    def mark_corrected(self, new_id: int, old_id: int) -> bool:
        """Note on the NEW fact which one it replaced, so both apps can show
        "was: ..." and Undo. Ids, a time and a short hash of the new words
        (so an Undo can tell they were edited since) - never the old words."""
        with _LOCK, closing(self._connect()) as c:
            new = c.execute("SELECT text FROM facts WHERE id=?", (int(new_id),)).fetchone()
            old = c.execute("SELECT retired_at, retired_by FROM facts WHERE id=?",
                            (int(old_id),)).fetchone()
            if not new or not old or old["retired_by"] != int(new_id) \
                    or old["retired_at"] is None:
                return False
            _set_meta(c, int(new_id), corrected={"id": int(old_id), "at": old["retired_at"],
                                                 "hash": _short_hash(new["text"])})
            c.commit()
        _audit("memory.corrected", {"new": int(new_id), "old": int(old_id)})
        return True

    @staticmethod
    def _undoable(new, old, mark, now: float) -> bool:
        """Is everything still as that correction left it?"""
        return bool(
            new is not None and old is not None and isinstance(mark, dict)
            and new["erased_at"] is None and new["valid_to"] is None
            and old["erased_at"] is None and old["retired_by"] == new["id"]
            and old["retired_at"] == mark.get("at") and float(old["retired_at"]) <= now
            and mark.get("hash") == _short_hash(new["text"]))

    def replaced_by(self, row: dict, blocked=frozenset()) -> Optional[dict]:
        """{"id", "text", "undo"} for the fact `row` replaced without a card, or
        None. The old words are read from the old fact, so erasing it (or
        switching its topic off) takes them away here too."""
        try:
            mark = _meta_dict(row.get("meta")).get("corrected")
            if not isinstance(mark, dict):
                return None
            new, old = self.get(int(row["id"])), self.get(int(mark["id"]))
            if not old or old.get("erased_at") is not None or int(old["id"]) in blocked:
                return None
            return {"id": int(old["id"]), "text": str(old.get("text") or ""),
                    "undo": self._undoable(new, old, mark, time.time())}
        except Exception:
            return None

    def undo_correction(self, new_id: int) -> dict:
        """Put back the fact a correction replaced, and stop using the new one.
        Both or neither, in one transaction, and only while nothing about
        either has changed since (erased, edited, corrected or forgotten).
        Returns {"ok", "id", "kind", "changed"} + "restored", or "reason":
        "no_such_fact" / "too_late". The new fact counts as forgotten, so the
        same words are not learned again by themselves."""
        fid, now = int(new_id), time.time()
        out = {"ok": False, "id": fid, "kind": UNDO_CORRECTION, "changed": False}
        with _LOCK, closing(self._connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                new = c.execute("SELECT * FROM facts WHERE id=?", (fid,)).fetchone()
                if new is None:
                    c.execute("ROLLBACK")
                    return {**out, "reason": "no_such_fact"}
                mark = _meta_dict(new["meta"]).get("corrected")
                old = c.execute("SELECT * FROM facts WHERE id=?",
                                (int(mark["id"]),)).fetchone() if isinstance(mark, dict) else None
                if not self._undoable(new, old, mark, now):
                    c.execute("ROLLBACK")
                    return {**out, "reason": "too_late"}
                c.execute("UPDATE facts SET valid_to=?, retired_at=?, retired_by=NULL"
                          " WHERE id=?", (now, now, fid))
                c.execute("UPDATE facts SET valid_to=NULL, retired_at=NULL, retired_by=NULL"
                          " WHERE id=?", (int(old["id"]),))
                _set_meta(c, fid, corrected=None, forgotten_at=now)
                self._unlink_safely(c, fid)
                self._link_safely(c, int(old["id"]), str(old["text"]))
                c.execute("COMMIT")
            except Exception:
                try:
                    c.execute("ROLLBACK")
                except _DB_ERRORS:
                    pass
                raise
        said_in = _fact_conversation_id(new["meta"])
        if said_in:
            _tell_learner_forgotten(said_in, erased=False)
        _audit("memory.correction_undone", {"new": fid, "old": int(old["id"])})
        return {**out, "ok": True, "changed": True, "restored": int(old["id"])}

    def known_at(self, when: float, limit: int = 400, topics: str = "visible") -> list[dict]:
        """What this machine BELIEVED at a past moment, right or wrong.

        The transaction-time query, and the reason retired_at exists. A fact
        entered on Tuesday and retired on Friday is in Wednesday's answer even
        though it is not in today's, and a fact learned yesterday about last
        year is not in last year's answer at all.
        """
        with _LOCK, closing(self._connect()) as c:
            hide = topic_blocked(c, topics)
            rows = [dict(r) for r in c.execute(
                "SELECT * FROM facts WHERE created <= ?"
                " AND (retired_at IS NULL OR retired_at > ?)"
                " ORDER BY id DESC LIMIT ?", (when, when, limit + len(hide)))]
        if hide:
            rows = [r for r in rows if r["id"] not in hide][:limit]
        return rows

    def status(self) -> dict:
        with _LOCK, closing(self._connect()) as c:
            total = c.execute("SELECT COUNT(*) FROM facts").fetchone()[0]
            current = c.execute(
                "SELECT COUNT(*) FROM facts WHERE valid_to IS NULL OR valid_to > ?",
                (time.time(),)).fetchone()[0]
            pending = c.execute("SELECT COUNT(*) FROM facts WHERE embedded=0"
                                " AND erased_at IS NULL").fetchone()[0]
            erased = c.execute("SELECT COUNT(*) FROM facts"
                               " WHERE erased_at IS NOT NULL").fetchone()[0]
            ents = c.execute("SELECT COUNT(*) FROM entities WHERE merged_into IS NULL"
                             ).fetchone()[0]
            repeats = c.execute("SELECT COUNT(*) FROM fact_repeats").fetchone()[0]
        out = {"db": str(self.path), "facts": total, "current": current,
               "retired": total - current,
               "embedder": self.embedder.name, "semantic": self.embedder.semantic,
               "vector_search": self._vec_ok, "unembedded": pending,
               "erased": erased, "entities": ents, "reranker": reranker_status(),
               "said_again": repeats}
        if _embed_refused:
            # Only when the model asked for could not be used: why, in plain
            # words (another one is in use, or words alone).
            out["embedder_refused"] = _embed_refused
        if self._entity_errors:
            out["entity_errors"] = self._entity_errors
        if self._bad_vectors:
            # Only when it has happened. A permanent "bad_vectors: 0" line is
            # noise on every screen that renders status().
            out["bad_vectors"] = self._bad_vectors
            out["bad_vectors_note"] = (
                f"{self._bad_vectors} embedding(s) came back unusable - not a "
                "number, or all zeros - and were not stored. Those facts are "
                "still found by keyword. If this keeps climbing the embedding "
                "model is broken, not the store.")
        return out

    # ---- "Always keep in mind" (the owner's decision, 2026-09-24) ---------

    #: The one rule for "a pinned fact Jarvis still reads": pinned, current
    #: (the same `valid_to IS NULL OR valid_to > now` every reader uses),
    #: and its words not erased. Oldest pin first, so the list reads the
    #: same on every turn until the owner changes it.
    _PROFILE_SQL = (
        "SELECT f.id, f.text, f.created, f.valid_from, f.source, p.added, p.how"
        " FROM profile p JOIN facts f ON f.id = p.fact_id"
        " WHERE (f.valid_to IS NULL OR f.valid_to > ?) AND f.erased_at IS NULL"
        " ORDER BY p.added, p.fact_id")

    def profile(self, topics: str = "all") -> list[dict]:
        """The pinned facts Jarvis reads with every question, oldest pin
        first: each fact's own row (id, text, created, valid_from, source)
        plus when it was pinned (`added`) and how (`how`).

        A JOIN to the facts that are current NOW, never a copy: a pinned
        fact that is forgotten, corrected (which retires it), reaches its
        end date or has its words erased drops out here at once, with
        nothing to clean up. Its pin row stays, holding an id and nothing
        else; no fact comes back to life, so it is never read again."""
        inside = project_hidden() if topics == "use" else frozenset()
        if inside is None:
            return []
        with _LOCK, closing(self._connect()) as c:
            rows = [dict(r) for r in c.execute(self._PROFILE_SQL, (time.time(),))]
            # topics="use" is what a chat turn reads (with_profile): a pin in
            # a topic that may not be used stays on the list - the owner's
            # own view, topics="all" - but is not read (owner's answer,
            # 2026-09-30: the topic wins).
            hide = topic_blocked(c, topics) if topics != "all" else frozenset()
        hide = hide | inside
        return [r for r in rows if r["id"] not in hide] if hide else rows

    def is_pinned(self, fact_id: int) -> bool:
        """Is this fact on the "Always keep in mind" list now?"""
        return any(p["id"] == int(fact_id) for p in self.profile())

    def pin(self, fact_id: int, how: str = "tap") -> dict:
        """Put ONE current fact on the "Always keep in mind" list.

        Only its id is stored. Refused, with `reason`, when there is no such
        fact ("no_such_fact"), when it is no longer current or its words
        were erased ("not_current"), when it is longer than the whole list
        allows ("fact_too_long"), or when the pinned facts' words would then
        pass PROFILE_LIMIT characters ("too_long"). The check and the write
        are one transaction, so two pins at once cannot both squeeze under
        the limit. Pinning a fact that is already pinned changes nothing.

        `how` is who put it there. "tap" - the owner's own tap on a fact they
        can see - is the only one today; a later suggestion card would say
        so here. Returns {"ok", "id", "pinned", "changed", "chars", "limit"}
        (+ "reason" when refused). Never the words."""
        fid = int(fact_id)
        how = how if isinstance(how, str) and _META_LABEL.match(how) else "tap"
        now = time.time()
        with _LOCK, closing(self._connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                row = c.execute("SELECT text, valid_to, erased_at FROM facts WHERE id=?",
                                (fid,)).fetchone()
                pins = [dict(r) for r in c.execute(self._PROFILE_SQL, (now,))]
                used = sum(len(str(p["text"] or "")) for p in pins)
                out = {"ok": False, "id": fid, "pinned": False, "changed": False,
                       "chars": used, "limit": PROFILE_LIMIT}
                if row is None:
                    out["reason"] = "no_such_fact"
                elif (row["erased_at"] is not None
                      or (row["valid_to"] is not None and float(row["valid_to"]) <= now)):
                    out["reason"] = "not_current"
                elif any(p["id"] == fid for p in pins):
                    out.update(ok=True, pinned=True)
                else:
                    n = len(str(row["text"] or ""))
                    if n > PROFILE_LIMIT:
                        out["reason"] = "fact_too_long"
                    elif used + n > PROFILE_LIMIT:
                        out["reason"] = "too_long"
                    else:
                        # INSERT OR REPLACE: a pin row left behind by a fact
                        # that stopped being current cannot be this id (a
                        # fact never becomes current again), but a stale
                        # row must never block a pin either.
                        c.execute("INSERT OR REPLACE INTO profile (fact_id, added, how)"
                                  " VALUES (?, ?, ?)", (fid, now, how))
                        out.update(ok=True, pinned=True, changed=True, chars=used + n)
                c.execute("COMMIT")
            except Exception:
                try:
                    c.execute("ROLLBACK")
                except _DB_ERRORS:
                    pass
                raise
        if out["changed"]:
            _audit("memory.pinned", {"id": fid, "how": how})   # the id only, never the words
        return out

    def unpin(self, fact_id: int) -> dict:
        """Take ONE fact off the list. The fact itself is not touched - only
        the pin goes. Unpinning a fact that is not pinned changes nothing.
        Returns {"ok": True, "id", "pinned": False, "changed", "chars",
        "limit"}."""
        fid = int(fact_id)
        with _LOCK, closing(self._connect()) as c:
            cur = c.execute("DELETE FROM profile WHERE fact_id=?", (fid,))
            changed = cur.rowcount > 0
            used = sum(len(str(r["text"] or ""))
                       for r in c.execute(self._PROFILE_SQL, (time.time(),)))
        if changed:
            _audit("memory.unpinned", {"id": fid})
        return {"ok": True, "id": fid, "pinned": False, "changed": changed,
                "chars": used, "limit": PROFILE_LIMIT}

    # ---- "Between us" (the owner's decision, 2026-09-27) -------------------
    #
    # Not a new table like "Always keep in mind" - a LABEL in the fact's own
    # meta, meta["kind"] = "shared", so it passes _META_LABEL, and so
    # ERASE_KEEPS_META (below) can keep it after "Erase the words": the
    # owner's history still shows where a shared joke sat, never its words.
    # Only ever set by the owner's own tap (`shared()`, below) - never by the
    # model, and never automatically by auto-learning, however the fact
    # itself was saved.

    def is_shared(self, fact_id: int) -> bool:
        """Is this fact "Between us" - has it got meta.kind == "shared"?
        False for no such fact, and for one whose meta has no `kind` at
        all (every fact before this feature, and every ordinary one since)."""
        row = self.get(int(fact_id))
        return _fact_kind(row.get("meta") if row else None) == "shared"

    def shared_facts(self, limit: int = 400) -> list[dict]:
        """The "Between us" list: current facts tagged shared, newest first -
        the same shape current_facts() rows have. A fact that stops being
        current (forgotten, corrected, its words erased) drops off here too,
        the same way it drops off "Always keep in mind"."""
        return [f for f in self.current_facts(limit=max(limit, 400))
                if _fact_kind(f.get("meta")) == "shared"][:max(0, int(limit))]

    def shared(self, fact_id: int, want: bool) -> dict:
        """Tag (`want=True`) or untag (`False`) ONE CURRENT fact as "Between
        us". Only the owner's own tap does this (the caller, not this
        method, is the one place that must never be reached from the
        model). Tagging an already-tagged fact, or untagging one that is
        not tagged, changes nothing.

        Refused, with `reason`, when there is no such fact
        ("no_such_fact") or it is no longer current, its words erased
        included ("not_current"). Returns {"ok", "id", "shared", "changed"}
        (+ "reason" when refused). Never the words."""
        fid = int(fact_id)
        now = time.time()
        with _LOCK, closing(self._connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                row = c.execute("SELECT meta, valid_to, erased_at FROM facts WHERE id=?",
                                (fid,)).fetchone()
                out = {"ok": False, "id": fid, "shared": False, "changed": False}
                if row is None:
                    out["reason"] = "no_such_fact"
                elif (row["erased_at"] is not None
                      or (row["valid_to"] is not None and float(row["valid_to"]) <= now)):
                    out["reason"] = "not_current"
                else:
                    was = _fact_kind(row["meta"]) == "shared"
                    if was == bool(want):
                        out.update(ok=True, shared=was)
                    else:
                        meta = _meta_dict(row["meta"])
                        if want:
                            meta["kind"] = "shared"
                        else:
                            meta.pop("kind", None)
                        c.execute("UPDATE facts SET meta=? WHERE id=?", (json.dumps(meta), fid))
                        out.update(ok=True, shared=bool(want), changed=True)
                c.execute("COMMIT")
            except Exception:
                try:
                    c.execute("ROLLBACK")
                except _DB_ERRORS:
                    pass
                raise
        if out["changed"]:
            _audit("memory.shared" if want else "memory.unshared", {"id": fid})
        return out

    def feedback(self, fact_id: int, kind: str, question: Optional[str] = None,
                 on: bool = True) -> dict:
        """The owner's tap on ONE current fact: "wrong", "not_relevant" or
        "quiet" (see "Use it only when it helps" above). Returns {"ok",
        "id", "kind", "changed"} (+ "reason" when refused: "no_such_fact",
        "not_current"). Never the words."""
        if kind not in FEEDBACK_KINDS:
            raise ValueError("unknown feedback kind")
        fid = int(fact_id)
        now = time.time()
        out = {"ok": False, "id": fid, "kind": kind, "changed": False}
        retire_it = False
        with _LOCK, closing(self._connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                row = c.execute("SELECT meta, valid_to, erased_at FROM facts WHERE id=?",
                                (fid,)).fetchone()
                if row is None:
                    out["reason"] = "no_such_fact"
                elif (row["erased_at"] is not None
                      or (row["valid_to"] is not None and float(row["valid_to"]) <= now)):
                    out["reason"] = "not_current"
                else:
                    meta = _meta_dict(row["meta"])
                    changed = False
                    if kind == "wrong":
                        if not meta.get("owner_said_wrong"):
                            meta["owner_said_wrong"] = True
                            changed = True
                        retire_it = True
                    elif kind == "quiet":
                        if bool(meta.get("quiet")) != bool(on):
                            if on:
                                meta["quiet"] = True
                            else:
                                meta.pop("quiet", None)
                            changed = True
                    else:
                        stems = " ".join(sorted(_stems(question or "")))
                        if stems:
                            keep = [e for e in (meta.get("not_for") or [])
                                    if isinstance(e, str) and e != stems]
                            meta["not_for"] = (keep + [stems])[-NOT_FOR_MAX:]
                            changed = True
                    if changed:
                        c.execute("UPDATE facts SET meta=? WHERE id=?",
                                  (json.dumps(meta), fid))
                    out.update(ok=True, changed=changed or retire_it)
                c.execute("COMMIT")
            except Exception:
                try:
                    c.execute("ROLLBACK")
                except _DB_ERRORS:
                    pass
                raise
        if retire_it:
            # Outside the lock above: retire() takes it itself.
            self.retire(fid)
        if out["ok"] and out["changed"]:
            _audit("memory.feedback", {"id": fid, "kind": kind})
        return out

    # ---- the entity layer (memory wave 3, 2026-09-25) --------------------
    #
    # See the module-level section "The entity layer" for the rules. These
    # methods are the store's half: linking a saved fact, unlinking one that
    # was forgotten, corrected or erased, the lookup chat recall uses, the
    # list the desktop shows, and merging two entries - one pair, by card.

    def _link_safely(self, c, fid: int, text: str) -> None:
        """_link_fact, never raising (a counted failure instead): the fact is
        already saved, and a save must never fail because of its links."""
        try:
            self._link_fact(c, fid, text)
        except Exception:
            self._entity_errors += 1

    def _unlink_safely(self, c, fid: int) -> None:
        try:
            self._unlink_fact(c, fid)
        except Exception:
            self._entity_errors += 1

    def _link_fact(self, c, fid: int, text: str, found: Optional[dict] = None) -> dict:
        """Link ONE saved fact to the people and things it names.

        `found` is {"names": [(name, kind)], "aliases": [(alias, name)]} -
        find_entities(text) when not given (the no-model linker), or what
        the optional local-model pass read (jarvis_entities.py). Either way
        the same rules hold here, where the rows are written:

          * GROUNDED OR DROPPED: a name or alias that is not in this fact's
            own text word for word is not linked.
          * An alias ("sister") is kept only with a name from the SAME fact
            ("My sister is called Priya"), and it records this fact's id -
            forget the fact and the alias goes.
          * The same name, once normalised, is the same entry (the only
            automatic merge). A name that is only LIKE one already there
            ("Priya Sharma" / "Priya Sharmaa") gets its own entry and a
            waiting "are these the same?" question - see raise_merge_cards.

        Returns {"entities": [ids linked], "aliases": n}."""
        found = found if found is not None else find_entities(text)
        c.execute("SAVEPOINT entity_link")
        try:
            out = self._link_rows(c, int(fid), text, found)
        except Exception:
            c.execute("ROLLBACK TO entity_link")
            c.execute("RELEASE entity_link")
            raise
        c.execute("RELEASE entity_link")
        return out

    def _link_rows(self, c, fid: int, text: str, found: dict) -> dict:
        out = {"entities": [], "aliases": 0}
        now = time.time()
        by_key: dict = {}
        fresh: list = []
        for name, kind in found.get("names") or []:
            name = " ".join(str(name).split())
            key = _name_key(name)
            if not _entity_name_ok(name, key) or not _grounded(text, name):
                continue
            kind = kind if kind in ENTITY_KINDS else None
            row = c.execute("SELECT entity_id FROM entity_aliases WHERE alias=? AND"
                            " fact_id IS NULL ORDER BY entity_id LIMIT 1", (key,)).fetchone()
            if row is None:
                eid = c.execute("INSERT INTO entities (name, kind, created) VALUES (?, ?, ?)",
                                (name, kind, now)).lastrowid
                c.execute("INSERT OR IGNORE INTO entity_aliases (alias, entity_id, fact_id)"
                          " VALUES (?, ?, NULL)", (key, eid))
                fresh.append((eid, name))
            else:
                eid = int(row[0])
                if kind:
                    c.execute("UPDATE entities SET kind=? WHERE id=? AND kind IS NULL",
                              (kind, eid))
            c.execute("INSERT OR IGNORE INTO fact_entities (fact_id, entity_id) VALUES (?, ?)",
                      (int(fid), eid))
            by_key[key] = eid
            if eid not in out["entities"]:
                out["entities"].append(eid)
        for alias, name in found.get("aliases") or []:
            alias = " ".join(str(alias).split())
            akey = _name_key(alias)
            eid = by_key.get(_name_key(name))
            if (eid is None or not _alias_ok(akey) or akey == _name_key(name)
                    or not _grounded(text, alias) or not _grounded(text, name)):
                continue
            cur = c.execute("INSERT OR IGNORE INTO entity_aliases (alias, entity_id, fact_id)"
                            " VALUES (?, ?, ?)", (akey, eid, int(fid)))
            out["aliases"] += max(cur.rowcount, 0)
        for eid, name in fresh:
            self._note_likely_same(c, eid, name, now)
        return out

    def _unlink_fact(self, c, fid: int, now: Optional[float] = None,
                     new_text: Optional[str] = None) -> int:
        """Take ONE fact out of the entity layer: its links, the aliases it
        taught, and every entry no fact links to any more - with the
        "are these the same?" cards that named one (their words wiped, a
        waiting one turned down). An alias another current fact ALSO
        teaches is put back from that fact. `new_text`: the fact's new
        wording (an edit in place), linked BEFORE the clean-up, so a name
        both wordings say keeps its entry (and its merges and cards).
        Returns how many cards' words were wiped."""
        c.execute("SAVEPOINT entity_unlink")
        try:
            wiped = self._unlink_rows(c, int(fid), time.time() if now is None else now,
                                      new_text)
        except Exception:
            c.execute("ROLLBACK TO entity_unlink")
            c.execute("RELEASE entity_unlink")
            raise
        c.execute("RELEASE entity_unlink")
        return wiped

    def _unlink_rows(self, c, fid: int, now: float, new_text: Optional[str] = None) -> int:
        linked = {r[0] for r in c.execute(
            "SELECT entity_id FROM fact_entities WHERE fact_id=?", (fid,))}
        taught = {r[0] for r in c.execute(
            "SELECT entity_id FROM entity_aliases WHERE fact_id=?", (fid,))}
        affected = linked | taught
        c.execute("DELETE FROM fact_entities WHERE fact_id=?", (fid,))
        c.execute("DELETE FROM entity_aliases WHERE fact_id=?", (fid,))
        if new_text is not None:
            self._link_fact(c, fid, new_text)
        if not affected:
            return 0
        if taught:
            # Only aliases can need putting back - another fact's LINKS were
            # never touched - so only the facts about the entries this one
            # taught an alias for are read again. Idempotent: the same names
            # map to the same entries, and only the aliases a fact itself
            # teaches come back.
            marks = ",".join("?" * len(taught))
            others = c.execute(
                "SELECT DISTINCT f.id, f.text FROM fact_entities fe"
                " JOIN facts f ON f.id = fe.fact_id"
                f" WHERE fe.entity_id IN ({marks}) AND f.id != ? AND f.erased_at IS NULL"
                " AND (f.valid_to IS NULL OR f.valid_to > ?)",
                (*taught, fid, now)).fetchall()
            for ofid, otext in others:
                self._link_fact(c, int(ofid), str(otext or ""))
        wiped = 0
        for eid in sorted(affected):
            if not c.execute("SELECT 1 FROM fact_entities WHERE entity_id=? LIMIT 1",
                             (eid,)).fetchone():
                wiped += self._drop_entity(c, eid, now)
        return wiped

    def _drop_entity(self, c, eid: int, now: float) -> int:
        """Delete one entry nothing links to any more, and keep the merges
        around it: entries merged INTO it now point where it pointed (or
        the oldest of them becomes the entry the rest point at). Its cards
        go with it. The only deletes in the entity layer, and only of
        derived rows - a fact is never touched."""
        row = c.execute("SELECT merged_into FROM entities WHERE id=?", (eid,)).fetchone()
        parent = row[0] if row else None
        kids = [r[0] for r in c.execute("SELECT id FROM entities WHERE merged_into=?"
                                        " ORDER BY id", (eid,))]
        if kids:
            if parent is None:
                parent = kids[0]
                c.execute("UPDATE entities SET merged_into=NULL WHERE id=?", (parent,))
            c.execute("UPDATE entities SET merged_into=? WHERE merged_into=? AND id != ?",
                      (parent, eid, parent))
        c.execute("DELETE FROM entity_aliases WHERE entity_id=?", (eid,))
        c.execute("DELETE FROM entities WHERE id=?", (eid,))
        if self._fuzzy_index is not None:
            self._fuzzy_index.pop(eid, None)
        wiped = 0
        for pid, state in c.execute("SELECT proposal_id, state FROM entity_merge_asks"
                                    " WHERE a=? OR b=?", (eid, eid)).fetchall():
            if pid is not None:
                wiped += _wipe_merge_card(c, int(pid), now)
        c.execute("DELETE FROM entity_merge_asks WHERE a=? OR b=?", (eid, eid))
        return wiped

    def _backfill_entities(self, c) -> int:
        """Link every current fact of a store that predates the entity
        layer. Once (the meta row 'entities'), in one transaction."""
        rows = c.execute("SELECT id, text FROM facts WHERE erased_at IS NULL"
                         " AND (valid_to IS NULL OR valid_to > ?)", (time.time(),)).fetchall()
        n = 0
        c.execute("BEGIN IMMEDIATE")
        try:
            for fid, text in rows:
                try:
                    # _link_fact undoes its own half-written rows on failure.
                    self._link_fact(c, int(fid), str(text or ""))
                    n += 1
                except Exception:
                    self._entity_errors += 1
            c.execute("COMMIT")
        except Exception:
            try:
                c.execute("ROLLBACK")
            except _DB_ERRORS:
                pass
            raise
        return n

    def _root(self, c, eid: int) -> int:
        """Follow `merged_into` to the entry a group is known by. A loop (a
        hand-edited file) is walked at most a few steps."""
        seen = set()
        cur = int(eid)
        while cur not in seen and len(seen) < 32:
            seen.add(cur)
            row = c.execute("SELECT merged_into FROM entities WHERE id=?", (cur,)).fetchone()
            if row is None or row[0] is None:
                return cur
            cur = int(row[0])
        return cur

    def _group(self, c, root: int) -> list:
        """The root and every entry merged into it, however deep."""
        return [r[0] for r in c.execute(
            "WITH RECURSIVE g(id) AS (SELECT ? UNION"
            " SELECT e.id FROM entities e JOIN g ON e.merged_into = g.id)"
            " SELECT id FROM g LIMIT 200", (int(root),))]

    def _entity_hits(self, c, query: str, at: float) -> tuple:
        """([root ids], [their names]) that the question names, by the alias
        table. Aliases count only while the fact that taught them is
        current; an alias that points at more than ALIAS_MAX_ENTITIES
        different people or things ("friend", with thirty friends) says
        nothing about which, so it is left out."""
        grams = _query_grams(query)
        if not grams:
            return [], []
        marks = ",".join("?" * len(grams))
        rows = c.execute(
            "SELECT a.alias, a.entity_id FROM entity_aliases a"
            " LEFT JOIN facts f ON f.id = a.fact_id"
            f" WHERE a.alias IN ({marks}) AND (a.fact_id IS NULL OR (f.id IS NOT NULL"
            " AND f.erased_at IS NULL AND (f.valid_to IS NULL OR f.valid_to > ?)))",
            (*grams, at)).fetchall()
        by_alias: dict = {}
        for alias, eid in rows:
            by_alias.setdefault(alias, set()).add(self._root(c, eid))
        order = {g: i for i, g in enumerate(grams)}
        roots: list = []
        for alias in sorted(by_alias, key=lambda a: order.get(a, 0)):
            group = by_alias[alias]
            if len(group) > ALIAS_MAX_ENTITIES:
                continue
            for r in sorted(group):
                if r not in roots:
                    roots.append(r)
        roots = roots[:ENTITY_HITS_MAX]
        names = []
        for r in roots:
            row = c.execute("SELECT name FROM entities WHERE id=?", (r,)).fetchone()
            if row and row[0]:
                names.append(str(row[0]))
        return roots, names

    def _linked_facts(self, c, roots, limit: int, *, at: float,
                      include_retired: bool = False,
                      known_at: Optional[float] = None) -> list:
        """The third list: facts linked to these entries (and whatever was
        merged into them), most of them named first, then newest first.
        Never an erased fact; by default only facts true at `at`."""
        ids = []
        most = self._common_cut(c) if _ENTITY_COMMON_CUT else None
        for r in roots:
            group = self._group(c, r)
            if most is not None and self._linked_count(c, group) > most:
                # "Too common to help" (effectiveness audit 2026-09-28, 3.1):
                # someone linked to most of memory brings back only the
                # newest facts about them, pushing the relevant ones out.
                # OFF unless JARVIS_MEMORY_ENTITY_COMMON_CUT=1.
                continue
            for e in group:
                if e not in ids:
                    ids.append(e)
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        where, args = "", []
        if known_at is not None:
            where = " AND f.created <= ? AND (f.retired_at IS NULL OR f.retired_at > ?)"
            args = [known_at, known_at]
        if not include_retired:
            where += " AND f.valid_from <= ? AND (f.valid_to IS NULL OR f.valid_to > ?)"
            args += [at, at]
        return [r[0] for r in c.execute(
            "SELECT fe.fact_id, COUNT(*) AS n FROM fact_entities fe"
            " JOIN facts f ON f.id = fe.fact_id"
            f" WHERE fe.entity_id IN ({marks}) AND f.erased_at IS NULL{where}"
            " GROUP BY fe.fact_id ORDER BY n DESC, fe.fact_id DESC LIMIT ?",
            (*ids, *args, int(limit)))]

    @staticmethod
    def _common_cut(c) -> int:
        """How many facts one entry may be linked to before it counts as too
        common to help: max(ENTITY_COMMON_MIN, ENTITY_COMMON_SHARE of every
        fact not erased)."""
        total = c.execute("SELECT COUNT(*) FROM facts WHERE erased_at IS NULL").fetchone()[0]
        return max(ENTITY_COMMON_MIN, int(int(total or 0) * ENTITY_COMMON_SHARE))

    @staticmethod
    def _linked_count(c, group) -> int:
        """How many facts (not erased) are linked to this entry or anything
        merged into it."""
        group = list(group)
        if not group:
            return 0
        marks = ",".join("?" * len(group))
        return int(c.execute(
            "SELECT COUNT(DISTINCT fe.fact_id) FROM fact_entities fe"
            " JOIN facts f ON f.id = fe.fact_id"
            f" WHERE fe.entity_id IN ({marks}) AND f.erased_at IS NULL",
            tuple(group)).fetchone()[0] or 0)

    def _note_likely_same(self, c, eid: int, name: str, now: float) -> None:
        """A NEW entry whose name is a likely typo of one already there
        ("Priya Sharmaa" beside "Priya Sharma") gets ONE waiting question,
        per pair, ever: entity_merge_asks. Graphiti's own test
        (dedup_helpers.py): both names specific enough - at least 6
        characters or two words, and entropy of at least 1.5 - and at least
        90% of their three-letter chunks shared. Anything less stays apart."""
        fz = _fuzzy_form(name)
        if not _has_high_entropy(fz):
            if self._fuzzy_index is not None:
                self._fuzzy_index[eid] = (fz, None)
            return
        mine = _shingles(fz)
        if self._fuzzy_index is None:
            self._fuzzy_index = {}
            for oid, oname in c.execute("SELECT id, name FROM entities"):
                ofz = _fuzzy_form(oname)
                self._fuzzy_index[int(oid)] = (
                    ofz, _shingles(ofz) if _has_high_entropy(ofz) else None)
        self._fuzzy_index[eid] = (fz, mine)
        n = len(mine)
        for oid, (ofz, theirs) in list(self._fuzzy_index.items()):
            if oid == eid or not theirs or ofz == fz:
                continue
            m = len(theirs)
            if min(n, m) < MERGE_JACCARD * max(n, m):
                continue          # too different in length to reach 0.9
            if _jaccard(mine, theirs) < MERGE_JACCARD:
                continue
            if not c.execute("SELECT 1 FROM entities WHERE id=?", (oid,)).fetchone():
                self._fuzzy_index.pop(oid, None)
                continue
            if self._root(c, oid) == self._root(c, eid):
                continue
            a, b = min(oid, eid), max(oid, eid)
            c.execute("INSERT OR IGNORE INTO entity_merge_asks (a, b, state, created)"
                      " VALUES (?, ?, 'waiting', ?)", (a, b, now))

    def raise_merge_cards(self) -> int:
        """Turn each waiting "are these the same?" question into ONE card in
        the ordinary review queue - jarvis_extract.propose_merge, which
        memory-entities.patch adds. Never a list form, never an
        approve-all: one pair, one card, one decision, the owner's.

        Also notes the answers that came back: a card turned down means
        "different", and the pair is never asked about again. Without the
        patch in this process, the questions wait (nothing is guessed).
        Returns how many cards were raised."""
        import sys
        x = sys.modules.get("jarvis_extract")
        propose = getattr(x, "propose_merge", None) if x is not None else None
        raised = 0
        try:
            with _LOCK, closing(self._connect()) as c:
                if _has_table(c, "proposals"):
                    c.execute(
                        "UPDATE entity_merge_asks SET state='different' WHERE state='asked'"
                        " AND proposal_id IN (SELECT id FROM proposals WHERE state='rejected')")
                if propose is None:
                    return 0
                waiting = c.execute("SELECT a, b FROM entity_merge_asks WHERE state='waiting'"
                                    " ORDER BY created, a, b LIMIT 20").fetchall()
                for a, b in waiting:
                    ra = c.execute("SELECT name, kind FROM entities WHERE id=?", (a,)).fetchone()
                    rb = c.execute("SELECT name, kind FROM entities WHERE id=?", (b,)).fetchone()
                    if ra is None or rb is None:
                        c.execute("DELETE FROM entity_merge_asks WHERE a=? AND b=?", (a, b))
                        continue
                    if self._root(c, a) == self._root(c, b):
                        c.execute("UPDATE entity_merge_asks SET state='same' WHERE a=? AND b=?",
                                  (a, b))
                        continue
                    pid = propose(merge_card_text(ra[0], rb[0], ra[1] or rb[1]))
                    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
                        break          # the queue is full: try again after the next save
                    c.execute("UPDATE entity_merge_asks SET state='asked', proposal_id=?"
                              " WHERE a=? AND b=?", (pid, a, b))
                    raised += 1
        except Exception:
            self._entity_errors += 1
        return raised

    def merge_from_card(self, proposal_id: int) -> Optional[dict]:
        """The owner said yes on ONE "are these the same?" card: join that
        pair. Called by jarvis_extract when that card is accepted - never
        by anything else, and never for more than the one pair the card
        named. None when the card names no pair (or it is gone)."""
        with _LOCK, closing(self._connect()) as c:
            row = c.execute("SELECT a, b FROM entity_merge_asks WHERE proposal_id=?",
                            (int(proposal_id),)).fetchone()
        if row is None:
            return None
        out = self.merge(int(row[0]), int(row[1]))
        if out is not None:
            with _LOCK, closing(self._connect()) as c:
                c.execute("UPDATE entity_merge_asks SET state='same' WHERE proposal_id=?",
                          (int(proposal_id),))
        return out

    def merge(self, keep: int, other: int) -> Optional[dict]:
        """Join two entries: `other`'s group now points at `keep`'s. A
        pointer, never a delete - every link and alias stays where it is,
        and lookups follow the pointer. Exactly two ids; there is no list
        form. None when either is gone."""
        with _LOCK, closing(self._connect()) as c:
            if not (c.execute("SELECT 1 FROM entities WHERE id=?", (int(keep),)).fetchone()
                    and c.execute("SELECT 1 FROM entities WHERE id=?", (int(other),)).fetchone()):
                return None
            rk, ro = self._root(c, keep), self._root(c, other)
            if rk != ro:
                c.execute("UPDATE entities SET merged_into=? WHERE id=?", (rk, ro))
        _audit("memory.entities_merged", {"keep": rk, "other": ro})   # ids only
        return {"keep": rk, "merged": ro, "changed": rk != ro}

    def link_entities(self, fact_id: int, found: dict) -> Optional[dict]:
        """Link one CURRENT fact to names a local model read in it (the
        optional pass, jarvis_entities.py). Every rule of _link_fact holds -
        above all, a name or alias not in the fact word for word is
        dropped. None for a fact that is gone, forgotten or erased."""
        with _LOCK, closing(self._connect()) as c:
            row = c.execute("SELECT text, valid_to, erased_at FROM facts WHERE id=?",
                            (int(fact_id),)).fetchone()
            if (row is None or row["erased_at"] is not None
                    or (row["valid_to"] is not None and float(row["valid_to"]) <= time.time())):
                return None
            out = self._link_fact(c, int(fact_id), str(row["text"] or ""), found=found)
        self.raise_merge_cards()
        return out

    def entities_view(self, limit: int = 500, now: Optional[float] = None,
                      topics: str = "visible") -> dict:
        """GET /api/memory/entities: the people and things Jarvis has linked
        facts to, for the desktop's "About <name>".

            {"entities": [{"id", "name", "kind", "also": [other names joined
              to it], "aliases": ["sister"], "fact_ids": [newest first],
              "facts": n}], "count": n, "limit": limit}

        One entry per group (merges followed), only groups with at least
        one current, unerased fact, most facts first. Words only as they
        are in the facts; nothing is summarised. The facts' own words are
        read by id (GET /api/memory/used).

        topics="visible" (the default, the owner's Galaxy): a person or thing
        linked only to the facts of an OFF topic is not listed, and one
        linked to visible facts lists only those. "all" is for a caller that
        only checks names (jarvis_search.names_for_facts)."""
        now = time.time() if now is None else float(now)
        with _LOCK, closing(self._connect()) as c:
            hide = topic_blocked(c, topics)
            ents = {int(r[0]): {"name": r[1], "kind": r[2], "into": r[3]}
                    for r in c.execute("SELECT id, name, kind, merged_into FROM entities")}
            root = {eid: self._root(c, eid) for eid in ents}
            links = c.execute(
                "SELECT fe.entity_id, fe.fact_id FROM fact_entities fe"
                " JOIN facts f ON f.id = fe.fact_id WHERE f.erased_at IS NULL"
                " AND (f.valid_to IS NULL OR f.valid_to > ?)", (now,)).fetchall()
            aliases = c.execute(
                "SELECT a.alias, a.entity_id, a.fact_id FROM entity_aliases a"
                " JOIN facts f ON f.id = a.fact_id"
                " WHERE f.erased_at IS NULL AND (f.valid_to IS NULL OR f.valid_to > ?)",
                (now,)).fetchall()
        # An alias taught by a hidden fact ("sister") is hidden with it.
        aliases = [(a, e) for a, e, f in aliases if int(f) not in hide]
        if hide:
            links = [(e, f) for e, f in links if int(f) not in hide]
        groups: dict = {}
        for eid, fid in links:
            r = root.get(int(eid))
            if r is None or r not in ents:
                continue
            g = groups.setdefault(r, {"facts": set(), "aliases": set()})
            g["facts"].add(int(fid))
        for alias, eid in aliases:
            r = root.get(int(eid))
            if r in groups:
                groups[r]["aliases"].add(str(alias))
        members: dict = {}
        for e, r in root.items():
            members.setdefault(r, []).append(e)
        out = []
        for r, g in groups.items():
            group = members.get(r, [r])
            also = sorted({ents[e]["name"] for e in group
                           if e != r and ents[e]["name"] != ents[r]["name"]})
            out.append({"id": r, "name": ents[r]["name"],
                        "kind": ents[r]["kind"] or next(
                            (ents[e]["kind"] for e in group if ents[e]["kind"]), None),
                        "also": also, "aliases": sorted(g["aliases"]),
                        "fact_ids": sorted(g["facts"], reverse=True),
                        "facts": len(g["facts"])})
        out.sort(key=lambda e: (-e["facts"], str(e["name"]).lower(), e["id"]))
        return {"entities": out[:max(0, int(limit))], "count": len(out), "limit": int(limit)}


# --------------------------------------------------------------------------
#   "Erase the words" (the owner's decision, 2026-09-24)
# --------------------------------------------------------------------------

#: What an erased fact's text becomes. Fixed, and no words of the fact in it.
#: The apps never show it: they read `erased_at` and say "Erased on <date>".
ERASED_TEXT = "[erased]"

#: The meta keys an erased fact keeps: dates, ids and where it came from -
#: never words, and never a hash of them. Anything else in meta is dropped,
#: including keys this list has never heard of: an allowlist, because meta
#: is free-form and a new key holding words must not survive by default.
ERASE_KEEPS_META = ("auto", "saved_at", "proposal_id", "proposal_source", "provenance",
                    "device", "tainted", "confidence", "true_from", "forgotten_at",
                    "sensitive", "kind")

#: A kept string value must look like a label ("typed", "phone",
#: "import:claude"), never like a sentence.
_META_LABEL = re.compile(r"^[a-z][a-z0-9_:.-]{0,31}$")

#: The review-queue source of a "retire this?" card (feedback.patch). Its
#: `fact_id` names the fact it RETIRED, and its `text` is only the reason.
_RETIRE_SOURCE = "feedback_retire"

#: The overnight tidy's cards (jarvis_tidy.py, 2026-09-28): which "stop
#: using this fact?" card asked about which fact, and why. IDS AND DATES
#: ONLY - the words are the fact's own, in `facts`, and the card's in
#: `proposals`. `subject` is what was asked ("until:<fact>:<date>" or
#: "conflict:<older>:<newer>"), so the same question is never asked twice.
TIDY_TABLE = "tidy_cards"


def _tidy_ending(c, fact_id: int, now: float):
    """(replaced_by, valid_to) when retire() is being called because the
    owner is accepting one of the overnight tidy's cards about this fact,
    else None.

    The tidy raises ordinary "stop using this fact?" cards (source
    feedback_retire), so both apps already label them "Stop using this
    fact" / "Keep using it", and accepting one runs the owner's own
    jarvis_extract._accept_retire, which calls retire(fact_id) with nothing
    else. That would file it as a Forget - never recalled again, not even
    for "where was I on holiday in October?". But the owner's yes on THESE
    cards says the fact ended: on the date its own words gave ("Still
    true?"), or because the newer fact the card named replaced it ("Which
    is true now?"). The card is claimed ('accepting', decide-once.patch)
    on an autocommit connection before _accept runs, so it can be seen
    here. A Forget from a list while the card only waits is 'pending', and
    stays a Forget. Never raises."""
    try:
        row = c.execute(
            f"SELECT t.kind, t.other_id, t.ends FROM {TIDY_TABLE} t"
            " JOIN proposals p ON p.id = t.proposal_id"
            " WHERE t.fact_id=? AND p.state='accepting' AND p.source=?"
            " AND p.replaces_id=? ORDER BY t.proposal_id DESC LIMIT 1",
            (fact_id, _RETIRE_SOURCE, fact_id)).fetchone()
    except _DB_ERRORS:
        return None
    if row is None:
        return None
    kind, other, ends = row[0], row[1], row[2]
    if kind == "until" and isinstance(ends, (int, float)):
        # The end the fact's words give NOW - a Reword since the card was
        # raised may have moved it - and the card's own date otherwise.
        got = c.execute("SELECT meta FROM facts WHERE id=?", (fact_id,)).fetchone()
        said = _meta_dict(got[0] if got else None).get(TRUE_UNTIL)
        if isinstance(said, (int, float)) and not isinstance(said, bool):
            ends = said
        return None, min(float(ends), now)
    if kind == "unused":
        # "Still worth keeping?" (smart memory, 2026-12-13): the owner says it
        # no longer matters, so it ends today as history - never a Forget, so
        # "what did I tell you about ..." still finds it. ("Worth keeping?",
        # kind "worth", falls through to None: a plain Forget, like "Check
        # this?", because that fact was never about the owner.)
        return None, now
    if kind == "duplicate" and isinstance(other, int):
        # "Said twice?": the older copy ends as history, replaced by the newer
        # one that stays - unless that one is gone meanwhile (a plain retire).
        theirs = c.execute("SELECT valid_to FROM facts WHERE id=?", (other,)).fetchone()
        if theirs is None or (theirs[0] is not None and float(theirs[0]) <= now):
            return None
        return int(other), now
    if kind == "conflict" and isinstance(other, int):
        mine = c.execute("SELECT valid_from FROM facts WHERE id=?", (fact_id,)).fetchone()
        theirs = c.execute("SELECT valid_from, meta, valid_to FROM facts WHERE id=?",
                           (other,)).fetchone()
        if theirs is None or (theirs[2] is not None and float(theirs[2]) <= now):
            return None      # the newer fact is gone meanwhile: a plain retire
        end = now
        if (mine is not None and said_from(theirs[1])
                and float(mine[0]) < float(theirs[0]) <= now):
            end = float(theirs[0])
        return int(other), end
    return None


#: The same shape `jarvis_chat_log.py`'s `_CID` checks (docs/JARVIS-API.md
#: 18.1: 8-64 characters of A-Z a-z 0-9 _ -). Checked again here, on the way
#: OUT of a fact's meta, so a hand-edited or malformed value in the database
#: is never handed to jarvis_chat_log.delete() as if it were a real id.
_CONV_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def _meta_dict(raw) -> dict:
    """A fact's raw `meta` column (JSON text, already-parsed dict, or
    None/damaged) as a plain dict - never raises, never returns anything
    that is not a dict. The one place both `_fact_conversation_id` and the
    "Between us" methods (shared(), is_shared(), _fact_kind) turn the
    column into something they can read."""
    try:
        meta = json.loads(raw) if isinstance(raw, str) and raw else (raw or {})
    except (TypeError, ValueError):
        return {}
    return meta if isinstance(meta, dict) else {}


def _tell_learner_forgotten(conversation_id, *, erased: bool) -> None:
    """Forget and Erase tell the learner, if it is loaded, which conversation
    the fact came from (jarvis_auto_learn.forgotten_in). Looked up in
    sys.modules, never imported here: without the learner running there is
    no automatic learning to stop. Never raises."""
    try:
        learner = sys.modules.get("jarvis_auto_learn")
        fn = getattr(learner, "forgotten_in", None)
        if fn is not None:
            fn(conversation_id, erased=erased)
    except Exception:
        pass


def _fact_conversation_id(raw) -> Optional[str]:
    """The `conversation_id` a fact's meta names, if it looks like a real
    one - read for "Also delete the chat it came from" BEFORE `_erased_meta`
    (below) drops it for good, since that is the one chance to know where
    a fact's words were said. None for a fact with no such record."""
    cid = _meta_dict(raw).get("conversation_id")
    return cid if isinstance(cid, str) and _CONV_ID_RE.match(cid) else None


def _fact_kind(raw) -> str:
    """A fact's meta["kind"] ("shared" for "Between us", 2026-09-27), or ""
    for none - every fact before this feature, and every ordinary one
    since. Never raises."""
    k = _meta_dict(raw).get("kind")
    return k if isinstance(k, str) and _META_LABEL.match(k) else ""


def _erased_meta(raw) -> dict:
    """An erased fact's meta: ERASE_KEEPS_META only, and only plain values."""
    try:
        meta = json.loads(raw) if isinstance(raw, str) and raw else (raw or {})
    except (TypeError, ValueError):
        meta = {}
    if not isinstance(meta, dict):
        return {}
    out = {}
    for k in ERASE_KEEPS_META:
        v = meta.get(k)
        if isinstance(v, bool) or (isinstance(v, (int, float)) and math.isfinite(v)):
            out[k] = v
        elif isinstance(v, str) and _META_LABEL.match(v):
            out[k] = v
    return out


def _repeats_to_the_day(c, fid: int) -> None:
    """An erased fact's "said again" times, rounded down to the day they
    were said (the memory review of 2026-09-27, I12). Kept to the second,
    each one pointed at one exact chat turn - and the chat history may still
    hold that turn's words, so the time was a way back to the words the
    owner erased. The COUNT stays the same: rows said on the same day keep
    their order a millisecond apart (the table allows one row per time).
    Called inside erase()'s transaction, with secure_delete on, so the old
    times are zeroed in the file, not only replaced."""
    rows = c.execute("SELECT said_at, how FROM fact_repeats WHERE fact_id=? ORDER BY said_at",
                     (int(fid),)).fetchall()
    if not rows:
        return
    c.execute("DELETE FROM fact_repeats WHERE fact_id=?", (int(fid),))
    per_day: dict = {}
    for said_at, how in rows:
        lt = time.localtime(float(said_at))
        day = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
        n = per_day.get(day, 0)
        per_day[day] = n + 1
        c.execute("INSERT OR IGNORE INTO fact_repeats (fact_id, said_at, how) VALUES (?,?,?)",
                  (int(fid), day + n * 0.001, how))


def _same_words(a, b: str) -> bool:
    return isinstance(a, str) and " ".join(a.split()).lower() == b


def _erase_copies(c, fid: int, old_text: str, now: float) -> int:
    """Every copy of an erased fact's words elsewhere in memory.db. Returns
    how many rows it changed.

    What is in this file (checked 2026-09-24): `facts`, `facts_fts`,
    `facts_vec` (erase() handles those three), `meta` (the embedder's name
    only), `profile` ("Always keep in mind": fact ids and dates, never
    words - an erased fact is no longer current, so it leaves that list by
    itself), `auto_learn_notes` (why a card stayed a card - a fixed sentence,
    never the fact), a `documents` table that is not Jarvis's, and the
    review queue, `proposals`, which jarvis_extract keeps here:

      * the card that BECAME this fact (`fact_id`): its text is the words.
        Not a "retire this?" card, whose `fact_id` names the fact it retired
        and whose text is only the reason.
      * cards that named this fact as the one they would replace
        (`replaces_id`): their `replaces` / `replaces_text` are its words.
        A "retire this?" card still waiting about it is turned down - the
        fact is retired already, and the card showed nothing but its words.
      * any card holding exactly these words (a card discarded earlier, or
        one proposed again and still waiting). A waiting one is turned down:
        keeping it would keep the words, and keeping it by mistake later
        would save them again.

    A table the owner's jarvis_extract has not created yet, or an older one
    without some column, is simply skipped.
    """
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='proposals'"
                     ).fetchone():
        return 0
    cols = {r[1] for r in c.execute("PRAGMA table_info(proposals)")}
    if "text" not in cols:
        return 0
    has = cols.__contains__
    n = 0

    def turn_down(pid: int) -> None:
        if has("state"):
            sets = "state='rejected'" + (", decided=?" if has("decided") else "")
            c.execute(f"UPDATE proposals SET {sets} WHERE id=? AND state='pending'",
                      ((now, pid) if has("decided") else (pid,)))

    if has("fact_id"):
        if has("source"):
            cur = c.execute("UPDATE proposals SET text=? WHERE fact_id=? AND text IS NOT ?"
                            " AND COALESCE(source, '') != ?",
                            (ERASED_TEXT, fid, ERASED_TEXT, _RETIRE_SOURCE))
        else:
            cur = c.execute("UPDATE proposals SET text=? WHERE fact_id=? AND text IS NOT ?",
                            (ERASED_TEXT, fid, ERASED_TEXT))
        n += max(cur.rowcount, 0)
    if has("replaces_id"):
        for col in ("replaces", "replaces_text"):
            if has(col):
                cur = c.execute(f"UPDATE proposals SET {col}=? WHERE replaces_id=?"
                                f" AND {col} IS NOT NULL AND {col} IS NOT ?",
                                (ERASED_TEXT, fid, ERASED_TEXT))
                n += max(cur.rowcount, 0)
        if has("source") and has("state"):
            for (pid,) in c.execute("SELECT id FROM proposals WHERE replaces_id=? AND source=?"
                                    " AND state='pending'", (fid, _RETIRE_SOURCE)).fetchall():
                turn_down(pid)
    # The overnight tidy's "Which is true now?" card quotes the NEWER fact
    # in its own text (jarvis_tidy.py, 2026-09-28): a card about another
    # fact that quotes this one loses the words, and is turned down.
    if _has_table(c, TIDY_TABLE):
        for (pid,) in c.execute(f"SELECT proposal_id FROM {TIDY_TABLE} WHERE other_id=?",
                                (fid,)).fetchall():
            cur = c.execute("UPDATE proposals SET text=? WHERE id=? AND text IS NOT ?",
                            (ERASED_TEXT, pid, ERASED_TEXT))
            n += max(cur.rowcount, 0)
            turn_down(pid)
    want = " ".join(str(old_text or "").split()).lower()
    if want:
        pick = ["id", "text"] + [k for k in ("replaces", "state") if has(k)]
        for r in c.execute(f"SELECT {', '.join(pick)} FROM proposals").fetchall():
            r = dict(zip(pick, r))
            if r.get("state") == "accepting":
                continue            # mid-decision elsewhere; not this call's to touch
            if _same_words(r["text"], want):
                c.execute("UPDATE proposals SET text=? WHERE id=?", (ERASED_TEXT, r["id"]))
                n += 1
                if r.get("state") == "pending":
                    turn_down(r["id"])
            if _same_words(r.get("replaces"), want):
                c.execute("UPDATE proposals SET replaces=? WHERE id=?", (ERASED_TEXT, r["id"]))
                n += 1
    return n


def _scrub_file(c) -> bool:
    """Make the erased words really gone from the file, not only unreachable.

    SQLite does not overwrite what it frees, and it does not always free at
    all. Measured on this suite's own fixture (2026-10-04, three findings,
    each from reading memory.db as raw bytes):

      * FTS5 does not drop a deleted entry at once - it adds a "deleted"
        marker and keeps the old stemmed words in its index pages until the
        index is merged. 'optimize' merges it.
      * `PRAGMA secure_delete=ON` covers a cell that is DROPPED, but not a
        row overwritten in place: when a fact's text and meta are updated on
        a page that is already full, SQLite writes the new, shorter cell over
        the old one and leaves the tail of the old cell exactly where it was
        (btreeOverwriteCell). On an 80-row fixture that left the whole
        sentence, the meta and the message hash in page 2's free space, and
        secure_delete never touched them - 2 hits after erase. The same
        fixture with only four rows left 0: the page still had room, so
        SQLite moved the cell instead of overwriting it.
      * The -wal file is not where those leftovers live. It holds the newest
        page images; the words are in memory.db's own current image, so
        checkpointing the log is not enough by itself.

    So, on the connection that erased (which has secure_delete on, so the
    cells and pages it does free are zeroed): merge the word index
    ('optimize'), then VACUUM - which rebuilds the file from the rows that
    survive, dropping every byte no live row needs - and then copy the
    write-ahead log into the rebuilt file and truncate the log to nothing.
    The checkpoint MUST come after the VACUUM: measured, a VACUUM with no
    checkpoint behind it writes the rebuilt file into memory.db-wal and
    leaves memory.db byte-for-byte as it was (same size, same 2 hits), which
    is why the old order - checkpoint first - never removed them.

    VACUUM rewrites the whole file, so it needs room for a copy in the temp
    folder and a database no one else is writing. On the owner's own 172 KB
    memory.db that measured 0.02 s; it is paid once per erased row, and
    erasing is a deliberate, rare action by the owner.

    Returns whether the file can be called clean: true only when the VACUUM
    and the checkpoint both worked. False when another part of Jarvis was
    reading, or the file could not be rebuilt (no room in the temp folder, a
    database another program still holds) - an older copy may then stay in
    memory.db or memory.db-wal until the next erase. The caller says so; it
    never claims the words are gone when they are not.
    """
    try:
        c.execute("INSERT INTO facts_fts(facts_fts) VALUES('optimize')")
    except _DB_ERRORS:
        pass
    # A VACUUM waits on another connection through the busy handler, which
    # _connect() sets to 30 seconds, and a TRUNCATE checkpoint does the same;
    # five tries of that would hold the erase (and _LOCK, and the owner's
    # button) for two and a half minutes. Short waits here, about two seconds
    # in all; the caller says when it did not work.
    try:
        c.execute("PRAGMA busy_timeout=200")
    except _DB_ERRORS:
        pass
    vacuumed = True
    try:
        c.execute("VACUUM")
    except _DB_ERRORS:
        vacuumed = False
    for attempt in range(5):
        try:
            busy = c.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
        except _DB_ERRORS:
            busy = 1
        if not busy:
            return vacuumed
        time.sleep(0.1 * (attempt + 1))
    return False


def handle_erase(body) -> tuple:
    """POST /api/memory/erase {"id": <fact id>, "also_delete_conversation":
    <bool, optional>} -> (http status, reply).

    memory-erase.patch hands the route here after the same origin and token
    checks as /api/memory/forget. One fact per request, and nothing else in
    the body but the optional flag: there is no list form, the same as
    forget and decide. The reply never carries the words - not even the
    "was" forget sends back.

    `also_delete_conversation` (the owner's decision, 2026-09-27): "Erase
    the words" also offers "Also delete the chat it came from". Off by
    default, so an older app that never sends it behaves exactly as before.
    """
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "need an object"}
    fid = body.get("id")
    if not isinstance(fid, int) or isinstance(fid, bool):
        return 400, {"ok": False, "error": "need an integer id"}
    if set(body) - {"id", "also_delete_conversation"}:
        return 400, {"ok": False, "error": 'erase takes one fact: {"id": <int>, '
                                           '"also_delete_conversation": <bool, optional>} '
                                           'and nothing else'}
    also = body.get("also_delete_conversation", False)
    if not isinstance(also, bool):
        return 400, {"ok": False, "error": "also_delete_conversation must be true or false"}
    try:
        out = store().erase(fid, also_delete_conversation=also)
    except Exception as exc:
        return 500, {"ok": False, "error": type(exc).__name__}
    if out is None:
        return 404, {"ok": False, "reason": "no_such_fact", "error": "no fact with that id"}
    note = ("Erased. The words are gone from Jarvis's memory on this PC; only the "
            "dates are kept, so the history shows something was erased here. "
            "There is no undo.")
    if also:
        note += (" The chat it came from has also been deleted." if out["chat_deleted"]
                 else " Jarvis found no chat on record for this fact, so nothing else"
                      " was deleted.")
    if not out["file_clean"]:
        note += (" Another part of Jarvis was reading the memory file at that "
                 "moment, so it could not be rebuilt: an older copy of these "
                 "words may stay in memory.db or memory.db-wal until the fact "
                 "is erased again.")
    return 200, {"ok": True, **out, "note": note}


# --------------------------------------------------------------------------
#   "Always keep in mind" (the owner's decision, 2026-09-24)
# --------------------------------------------------------------------------
#
# A short list of facts the owner pins, read with EVERY local chat question,
# word for word. Search brings back the five facts that share words or
# meaning with the question; "the owner is vegetarian" shares neither with
# "what should I cook tonight?", so it was never there when it mattered.
# (The idea is Letta's, MIRIX's and MemoryOS's "core memory" - with none of
# their rewriting: nothing here lets a model add to, merge or summarise the
# list. docs/RESEARCH-2026-09-24.md section 3 item 2.)
#
# The words are never copied, shortened or rewritten. Summarising drops
# words, and the word most often dropped is "not" - this store is
# bi-temporal precisely because negation matters (docs/ARCHITECTURE.md
# section 5: "never compress facts").

#: How many characters the pinned facts' words may add up to. About 300
#: tokens, around 7% of the 4,096-token context the primary model runs with
#: today (jarvis-primary.Modelfile) - re-read on every local question, so it
#: is kept small. Counted as the facts' own text, without the date or the
#: "- " each line gets in the prompt.
PROFILE_LIMIT = 1200

#: The refusals, in the words both apps show.
PIN_TOO_LONG = "That would make the list too long - unpin something first"
PIN_FACT_TOO_LONG = ("That fact is too long for the list on its own - the list holds "
                     f"{PROFILE_LIMIT:,} characters in all")
PIN_NOT_CURRENT = "That fact is no longer in use, so it cannot be kept in mind"
PIN_NO_SUCH_FACT = "no fact with that id"


def _audit(event: str, data: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log(event, data)
    except Exception:
        pass


def profile_view(st: Optional["MemoryStore"] = None) -> dict:
    """GET /api/memory/profile's answer: {"facts": [{"id", "text",
    "added"}], "chars", "limit"}. `chars` counts the words of the facts
    listed - the pinned facts that are still current - which is what the
    limit is about."""
    st = st or store()
    try:
        paused = st.topic_blocked("use")
    except Exception:
        paused = frozenset()
    facts = []
    pins = st.profile()
    homes = {}
    if paused:
        try:
            homes = st.topic_of_facts([int(p["id"]) for p in pins if int(p["id"]) in paused])
        except Exception:
            homes = {}
    for p in pins:
        row = {"id": int(p["id"]), "text": str(p["text"] or ""), "added": p["added"]}
        if int(p["id"]) in paused:
            # "paused: Work is off" (topic controls): still pinned, not read
            # with questions until its topic may be used again. `topic` is
            # the id of the topic that pauses it, so the apps can name it and
            # say whether it is Off or "Learn, but don't use".
            row["paused"] = True
            if homes.get(int(p["id"])) is not None:
                row["topic"] = int(homes[int(p["id"])])
        facts.append(row)
    return {"facts": facts, "chars": sum(len(f["text"]) for f in facts),
            "limit": PROFILE_LIMIT}


def handle_profile_get() -> tuple:
    """GET /api/memory/profile -> (http status, reply). memory-profile.patch
    hands the route here after the token and origin checks."""
    try:
        return 200, profile_view()
    except Exception as exc:
        return 500, {"error": type(exc).__name__}


def handle_profile(body) -> tuple:
    """POST /api/memory/profile {"id": <fact id>, "pinned": true|false} ->
    (http status, reply).

    ONE fact per request, and nothing else in the body - no list form, the
    same as forget, erase and decide. No approval card: this is the owner's
    own tap on a fact they can see (like Forget), and both apps hold it on a
    stale link. The reply never carries the words; an app reads the list
    again (GET) to draw it.

      200  {"ok": true, "id", "pinned", "changed", "chars", "limit", "note"}
      404  {"ok": false, "reason": "no_such_fact", "error"}
      409  {"ok": false, "reason": "too_long" | "fact_too_long" | "not_current",
            "error": <the sentence to show>, "chars", "limit"}
      400  anything but one integer id and one true/false
    """
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "need an object"}
    fid, want = body.get("id"), body.get("pinned")
    if not isinstance(fid, int) or isinstance(fid, bool):
        return 400, {"ok": False, "error": "need an integer id"}
    if not isinstance(want, bool):
        return 400, {"ok": False, "error": 'need "pinned": true or false'}
    if set(body) - {"id", "pinned"}:
        return 400, {"ok": False,
                     "error": 'pin one fact: {"id": <int>, "pinned": true|false} and nothing else'}
    try:
        st = store()
        out = st.pin(fid) if want else st.unpin(fid)
    except Exception as exc:
        return 500, {"ok": False, "error": type(exc).__name__}
    reason = out.get("reason")
    if reason == "no_such_fact":
        return 404, {"ok": False, "reason": reason, "error": PIN_NO_SUCH_FACT}
    if reason:
        return 409, {**out, "error": {"too_long": PIN_TOO_LONG,
                                      "fact_too_long": PIN_FACT_TOO_LONG,
                                      "not_current": PIN_NOT_CURRENT}[reason]}
    note = ("Jarvis will read this with every question, word for word." if want
            else "Jarvis will only use this when a question calls for it.")
    return 200, {**out, "note": note}


def without_shared_in_plain(hits: list, manner: Optional[str]) -> list:
    """"Between us" (the owner's decision, 2026-09-27): Jarvis "may use it in
    an answer when relevant, in Warm only." A shared-joke fact
    (`meta.kind == "shared"`) is taken out of `hits` when `manner` is
    "plain"; anything else - "warm", None, an unknown value - changes
    nothing. Called wherever a manner is known and facts are about to reach
    the model (jarvis_agent._run_memory_search; with_profile, below, for a
    caller that passes one)."""
    if manner != "plain":
        return list(hits or [])
    return [h for h in (hits or []) if _fact_kind(h.get("meta") if isinstance(h, dict) else None)
            != "shared"]


# --------------------------------------------------------------------------
#   One total cap on what a turn recalls (Mark, 2026-12-13)
# --------------------------------------------------------------------------
#
# Each part had its own limit - the About card's core 800 characters, the
# pinned list 1,200, one recalled fact 500 (jarvis_auto_learn) - but nothing
# held them together, so a question that matched many long facts and many
# card lines could fill a small model's window with memory. This is the one
# number over all of them: the owner's own row in jarvis_limits ("Most
# remembered text in one question", [memory] recall_total_chars), changed in
# Settings -> Limits on either app or by saying it in chat or Atlas Live.
#
# Who gets the room, in order: the About card's core lines, then the pinned
# facts (both always, whole - they are the owner's own explicit choices and
# each already has its own small cap), then the searched facts in the order
# the search ranked them, then the About card's other lines. Nothing is ever
# cut mid-fact: a fact that does not fit is left out and the next, shorter
# one may still fit. Only what goes INTO the prompt changes; the saved facts,
# the card and what both apps show are untouched.
#
# THE HAND-OVER TO THE ABOUT CARD. The facts are chosen first and the card's
# lines after, in the same request, on the same thread (jarvis_hud's chat
# turn). So with_profile() notes how much it used in a thread-local ledger
# and jarvis_about_card.message() reads what is left with recall_room(). The
# note is read once, and only within RECALL_LEDGER_SECONDS of being written,
# so a turn that never chose facts (or another request) cannot inherit it.

#: The default, used when the owner's row or file cannot be read. About
#: 1,500 to 2,000 tokens - above an ordinary turn (ten short facts and a short
#: card are well under it) and about half of the worst case before this.
RECALL_TOTAL_DEFAULT = 6000

#: The limits row that holds the owner's number.
RECALL_TOTAL_KEY = "memory_total_chars"

#: What one fact line costs besides its words: "- ", the date and spacing.
_RECALL_LINE_EXTRA = 16

#: How long the note for the About card stays good.
RECALL_LEDGER_SECONDS = 60.0

_RECALL_LEDGER = threading.local()


def recall_total_chars() -> int:
    """The owner's total cap on recalled text, in characters."""
    try:
        import jarvis_limits as JL
        row = JL.find(RECALL_TOTAL_KEY)
        if row is not None:
            return max(1, int(JL.value_of(row)))
    except Exception:
        pass
    return RECALL_TOTAL_DEFAULT


def _fact_cost(fact) -> int:
    """What one recalled fact costs in the prompt: its words as recall_line
    would put them (at most jarvis_auto_learn's per-fact cap) plus the line's
    own few characters."""
    text = str((fact or {}).get("text") or "")
    try:
        import jarvis_auto_learn as _al
        most = int(getattr(_al, "RECALL_FACT_MAX_CHARS", 0) or 0)
    except Exception:
        most = 0
    n = min(len(text), most) if most > 0 else len(text)
    return n + _RECALL_LINE_EXTRA


def _about_core_chars() -> int:
    """How much the About card's core lines will take, or 0 when the card is
    off, empty or cannot be read."""
    try:
        import jarvis_about_card as _about
        return int(_about.core_chars())
    except Exception:
        return 0


def _note_recall_used(used: int) -> None:
    _RECALL_LEDGER.used = int(used)
    _RECALL_LEDGER.at = time.monotonic()


def recall_room() -> Optional[int]:
    """What is left of the total for the About card's other lines on THIS
    turn, or None when no facts were chosen on this thread just now. Reading
    it clears it."""
    used = getattr(_RECALL_LEDGER, "used", None)
    at = getattr(_RECALL_LEDGER, "at", None)
    _RECALL_LEDGER.used = None
    _RECALL_LEDGER.at = None
    if used is None or at is None or time.monotonic() - at > RECALL_LEDGER_SECONDS:
        return None
    return max(0, recall_total_chars() - int(used))


def within_total(pinned: list, searched: list, total: Optional[int] = None,
                 reserved: int = 0) -> tuple:
    """(pinned, the searched facts that fit, characters used).

    `pinned` are kept whole; `reserved` is room already promised (the About
    card's core). The searched facts are kept in their own order while they
    fit what is left; one that does not fit is skipped, never cut."""
    total = recall_total_chars() if total is None else int(total)
    used = max(0, int(reserved)) + sum(_fact_cost(p) for p in pinned)
    kept = []
    for h in searched:
        cost = _fact_cost(h)
        if used + cost > total:
            continue
        kept.append(h)
        used += cost
    return pinned, kept, used


#: with_profile()'s "no manner passed" marker. The chat path in jarvis_hud.py
#: calls with_profile(store, hits, MEMORY_K) with no manner at all, so until
#: 2026-12-12 a Plain-manner chat turn was handed "Between us" facts that
#: ARCHITECTURE section 5 says it never sees (the memory and health review of
#: 2026-12-12). Leaving `manner` out now reads the owner's saved manner;
#: passing None explicitly still means "no manner known" and filters nothing.
_MANNER_UNSET = object()


def _saved_manner() -> Optional[str]:
    """The PC's saved manner ("warm"/"plain"), or None when it cannot be read
    (a backend without jarvis_manner.py, or a damaged settings file) - then
    nothing is filtered, as before."""
    try:
        import jarvis_manner
        return jarvis_manner.current()
    except Exception:
        return None


def with_profile(st, hits, k: int, manner=_MANNER_UNSET) -> list:
    """What a local chat turn recalls, the pinned facts first.

    `hits` is what the search found (jarvis_past.recall's answer: current
    facts, and on a question about the past some retired ones, labelled).
    The pinned facts go in front, each marked `pinned: True`, and a pinned
    fact the search also found is left out of the rest, so nothing is said
    twice. k <= 0 - JARVIS_MEMORY_K=0, the switch for no memory at all - is
    NOTHING, pinned facts included. If the list cannot be read, the search's
    facts alone: the old behaviour.

    `manner` (2026-09-27, optional so an older caller is unchanged): passed
    to without_shared_in_plain() on `hits` before pins are added. Left out,
    the owner's saved manner is read (_saved_manner, 2026-12-12), because the
    chat path passes none; an explicit None filters nothing. A fact
    the owner PINNED stays regardless of manner, the same as it always has
    (pinning is its own, separate, explicit choice); only the SEARCHED
    facts are filtered.

    2026-12-13: the searched facts are then held to the owner's one total
    cap (within_total), after the About card's core and the pinned facts,
    and how much was used is noted for the card (recall_room)."""
    if k <= 0:
        return []
    if manner is _MANNER_UNSET:
        manner = _saved_manner()
    hits = without_shared_in_plain(hits, manner)
    try:
        try:
            pins = st.profile(topics="use")
        except TypeError:
            pins = st.profile()          # a stand-in store from before topics
    except Exception:
        pins = []
    pins = list(pins or [])
    ids = {p["id"] for p in pins}
    pinned = [dict(p, pinned=True, current=True) for p in pins]
    rest = [h for h in (hits or []) if h.get("id") not in ids]
    # One total cap over the whole turn (see within_total, above).
    pinned, rest, used = within_total(pinned, rest, reserved=_about_core_chars())
    _note_recall_used(used)
    return pinned + rest


# --------------------------------------------------------------------------
#   "Between us" (the owner's decision, 2026-09-27)
# --------------------------------------------------------------------------
#
# "Remember: we call the printer 'the beast'" is saved as an ordinary fact,
# exactly as any other "Remember: ..." is (jarvis_auto_learn.after_remember)
# - nothing here changes how a fact is SAVED. This is only the tag: the
# owner's own tap, on a fact they can already see, adds or removes
# meta["kind"] = "shared" - never set automatically, and never by the model.
# A tagged fact still goes through every usual check (Forget, Erase, the
# sensitive-topic rules); it is simply also listed under "Between us", and
# left out of a Plain-manner turn's recall (without_shared_in_plain, above).

SHARED_NO_SUCH_FACT = "no fact with that id"
SHARED_NOT_CURRENT = "That fact is no longer in use, so it cannot be a shared joke"


def shared_view(st: Optional["MemoryStore"] = None) -> dict:
    """GET /api/memory/shared's answer: {"facts": [{"id", "text", "created",
    ...}]} - the store's own shared_facts() rows, current only."""
    st = st or store()
    return {"facts": [dict(f) for f in st.shared_facts()]}


def handle_shared_get() -> tuple:
    """GET /api/memory/shared -> (http status, reply)."""
    try:
        return 200, shared_view()
    except Exception as exc:
        return 500, {"error": type(exc).__name__}


def handle_shared(body) -> tuple:
    """POST /api/memory/shared {"id": <fact id>, "shared": true|false} ->
    (http status, reply).

    ONE fact per request, and nothing else in the body - no list form, the
    same as forget, erase, decide and profile. No approval card: the
    owner's own tap on a fact they can see, held on a stale link like every
    other memory write. The reply never carries the words; an app reads the
    list again (GET) to draw it.

      200  {"ok": true, "id", "shared", "changed"}
      404  {"ok": false, "reason": "no_such_fact", "error"}
      409  {"ok": false, "reason": "not_current", "error"}
      400  anything but one integer id and one true/false
    """
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "need an object"}
    fid, want = body.get("id"), body.get("shared")
    if not isinstance(fid, int) or isinstance(fid, bool):
        return 400, {"ok": False, "error": "need an integer id"}
    if not isinstance(want, bool):
        return 400, {"ok": False, "error": 'need "shared": true or false'}
    if set(body) - {"id", "shared"}:
        return 400, {"ok": False,
                     "error": 'tag one fact: {"id": <int>, "shared": true|false} and nothing else'}
    try:
        out = store().shared(fid, want)
    except Exception as exc:
        return 500, {"ok": False, "error": type(exc).__name__}
    reason = out.get("reason")
    if reason == "no_such_fact":
        return 404, {"ok": False, "reason": reason, "error": SHARED_NO_SUCH_FACT}
    if reason:
        return 409, {**out, "error": SHARED_NOT_CURRENT}
    return 200, out


# --------------------------------------------------------------------------
#   "Use it only when it helps" (the owner's choice, 2026-12-06)
# --------------------------------------------------------------------------
#
# Three taps on a fact the owner can see under an answer ("Facts used"):
#
#   wrong         the fact is not true. It is retired (history kept, never
#                 deleted) and marked meta["owner_said_wrong"], so a list can
#                 tell it from an ordinary change. Forget stays as it was.
#   not_relevant  "not for a question like that one". The question's own
#                 words are NOT kept - only a few short word stems of it, in
#                 meta["not_for"] (at most NOT_FOR_MAX questions) - and a
#                 later question that shares at least half of those stems
#                 does not get this fact.
#   quiet         "don't bring this up unprompted" (meta["quiet"]): the fact
#                 is used only when the question itself shares a word with
#                 it. Off again with quiet=false.
#
# All three are the owner's own tap, one fact per request, no approval card
# (they only make Jarvis say LESS, never more), held on a stale link like
# every memory write. A fact the owner PINNED ("Always keep in mind") is
# deliberately NOT affected by quiet or not_relevant: pinning is the stronger,
# separate choice, and with_profile() puts pinned facts in front anyway.
# Only a reader that shows the words to a model is filtered (search(topics=
# "use")); duplicate checks and the owner's own lists see every fact.

NOT_FOR_MAX = 8
NOT_FOR_SHARE = 0.5
FEEDBACK_KINDS = ("wrong", "not_relevant", "quiet")
#: Undo a correction Atlas made by itself (2026-12-22, jarvis_memory_fix.py):
#: the old fact comes back and the new one stops being used. A tap, no card.
UNDO_CORRECTION = "undo_correction"
UNDO_TOO_LATE = "One of the two facts has changed since, so nothing was undone"
FEEDBACK_NO_SUCH_FACT = "no fact with that id"
FEEDBACK_NOT_CURRENT = "That fact is no longer in use"
_STEM_LEN = 5


def _stems(text: str) -> set:
    """Short word stems of a text's content words: "snacks" and "snack" are
    one. For the two feedback taps only - never shown, never sent."""
    return {w[:_STEM_LEN] for w in _words(text)}


def _asked_quiet(meta, query: str, text: str) -> bool:
    """True when this fact must NOT be offered to this question because of
    the owner's own taps (see above). Never raises: any doubt offers it, the
    old behaviour."""
    try:
        m = _meta_dict(meta)
        if not m.get("quiet") and not m.get("not_for"):
            return False
        q = _stems(query)
        if m.get("quiet") is True and not (q & _stems(text)):
            return True
        for entry in m.get("not_for") or []:
            if not isinstance(entry, str):
                continue
            s = set(entry.split())
            if s and q and len(s & q) / len(s | q) >= NOT_FOR_SHARE - 1e-9:
                return True
        return False
    except Exception:
        return False


#: Words that make a saved item a preference rather than a fact about the
#: world (the owner, 2026-12-28: an optional All / Facts / Preferences filter).
#: A guess; the owner can move any item with one tap.
_PREFERENCE_RE = re.compile(
    r"\b(prefers?|preferred|preferences?|loves?|enjoys?|dislikes?|hates?|favou?rites?|"
    r"would rather|rather than|(?<!looks )(?<!sounds )(?<!feels )(?<!just )likes?|"
    r"(?:does not|doesn't|do not|don't) (?:like|want)|"
    r"wants? (?:answers|replies|atlas|jarvis))\b", re.IGNORECASE)


def is_preference(text) -> bool:
    return bool(_PREFERENCE_RE.search(str(text or "").replace("\u2019", "'")))


def handle_feedback(body) -> tuple:
    """POST /api/memory/feedback -> (http status, reply).

    {"id": <fact id>, "kind": "wrong"}
    {"id": <fact id>, "kind": "not_relevant", "question": "<the question>"}
    {"id": <fact id>, "kind": "quiet", "on": true|false}
    {"id": <the NEW fact's id>, "kind": "undo_correction"}
    {"id": <fact id>, "kind": "preference", "on": true|false}   (move it)

    ONE fact per request, nothing else in the body. The reply never carries
    the words.

      200  {"ok": true, "id", "kind", "changed"}
      404  {"ok": false, "reason": "no_such_fact", "error"}
      409  {"ok": false, "reason": "not_current", "error"}
      400  anything else
    """
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "need an object"}
    fid, kind = body.get("id"), body.get("kind")
    if not isinstance(fid, int) or isinstance(fid, bool):
        return 400, {"ok": False, "error": "need an integer id"}
    if kind not in FEEDBACK_KINDS + (UNDO_CORRECTION, "preference"):
        return 400, {"ok": False, "error": 'say what is wrong: the fact is wrong, not useful here, or should stay quiet'}
    allowed = {"id", "kind"} | ({"question"} if kind == "not_relevant" else
                                {"on"} if kind in ("quiet", "preference") else set())
    if set(body) - allowed:
        return 400, {"ok": False, "error": "that kind takes only: " + ", ".join(sorted(allowed))}
    question, on = None, True
    if kind == "not_relevant":
        question = body.get("question")
        if not isinstance(question, str) or not question.strip() or len(question) > 2000:
            return 400, {"ok": False, "error": 'need "question": the question the fact was not for'}
    if kind in ("quiet", "preference"):
        on = body.get("on", True)
        if not isinstance(on, bool):
            return 400, {"ok": False, "error": '"on" must be true or false'}
    try:
        if kind == UNDO_CORRECTION:
            out = store().undo_correction(fid)
        elif kind == "preference":
            out = store().set_preference(fid, on)
        else:
            out = store().feedback(fid, kind, question=question, on=on)
    except Exception as exc:
        return 500, {"ok": False, "error": type(exc).__name__}
    reason = out.get("reason")
    if reason == "no_such_fact":
        return 404, {"ok": False, "reason": reason, "error": FEEDBACK_NO_SUCH_FACT}
    if reason == "too_late":
        return 409, {**out, "error": UNDO_TOO_LATE}
    if reason:
        return 409, {**out, "error": FEEDBACK_NOT_CURRENT}
    return 200, out


# --------------------------------------------------------------------------
#   "Used in this answer" (the owner's decision, 2026-09-25)
# --------------------------------------------------------------------------
#
# The chat reply's X-Jarvis-Route header lists the facts an answer used by
# id only (`injected_ids`, "mem:<id>"), and the `memory_saved` event lists
# the facts automatic learning just saved by id only - both reach places a
# fact's words must not (a phone's lock screen, a log). An app that wants to
# SHOW those facts asks for their words here, behind the pairing token, the
# same as every other memory read: GET /api/memory/used?ids=12,15.
#
# Read-only. One call reads a handful of facts the owner is looking at -
# there is nothing here to act on, so no list form of any write follows
# from it: Forget and Erase stay one fact per request.

#: The most ids one read takes. An answer uses at most JARVIS_MEMORY_K
#: searched facts, three past ones and the pinned list (1,200 characters -
#: a few dozen short facts at the very most); one learning pass saves a few.
USED_MAX = 100


def parse_used_ids(raw) -> Optional[list]:
    """The fact ids in `?ids=`, in the order given, each once - or None when
    the value is not a comma-separated list of 1..USED_MAX whole numbers
    above 0. "mem:12" (the header's own spelling) is read as 12; anything
    else - "fact:3" (the old word list, which has no id), a name, a
    negative, a fraction - makes the whole request a 400, rather than a
    silently shorter list."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    out = []
    for part in raw.split(","):
        part = part.strip()
        if part.startswith("mem:"):
            part = part[4:]
        # ASCII digits only: str.isdigit() would also take "١٢" and "²".
        if not re.fullmatch(r"[0-9]{1,12}", part):
            return None
        n = int(part)
        if n <= 0:
            return None
        if n not in out:
            out.append(n)
    if not out or len(out) > USED_MAX:
        return None
    return out


def used_view(ids, st: Optional["MemoryStore"] = None,
              now: Optional[float] = None) -> dict:
    """GET /api/memory/used's answer for these fact ids:

        {"facts": [{"id", "text", "current", "pinned", "created",
                    "valid_to", "erased_at"}], "missing": [id, ...]}

    In the order asked. `current` is the rule every reader uses (valid_to
    empty or still ahead) and false for an erased fact; `pinned` is whether
    it is on "Always keep in mind" now. A fact that is no longer current
    still comes with its words - an answer may have used it (a question
    about the past recalls retired facts, labelled), and Forget kept them -
    so an app can say "no longer in use" beside them. An ERASED fact never
    comes with words: `text` is "" (never the "[erased]" marker) and
    `erased_at` says when. An id with no fact at all is in `missing`."""
    st = st or store()
    now = time.time() if now is None else float(now)
    try:
        pinned = {int(p["id"]) for p in st.profile()}
    except Exception:
        pinned = set()
    try:
        # A fact an answer used before the owner switched its topic off: its
        # words are not shown here now (topic controls, section 4.4).
        left_out = st.topic_blocked("use")
    except Exception:
        left_out = frozenset()
    facts, missing = [], []
    for fid in ids:
        row = st.get(fid)
        if row is None:
            missing.append(int(fid))
            continue
        erased = row.get("erased_at")
        vt = row.get("valid_to")
        current = erased is None and (vt is None or float(vt) > now)
        item = {
            "id": int(row["id"]),
            "text": "" if erased is not None else str(row.get("text") or ""),
            "current": bool(current),
            "pinned": bool(current and int(row["id"]) in pinned),
            "created": row.get("created"),
            "valid_to": vt,
            "erased_at": erased,
        }
        if int(row["id"]) in left_out:
            item["text"] = ""
            item["left_out"] = True
        elif current:
            was = st.replaced_by(row, left_out)
            if was:
                item["replaced"] = was
        facts.append(item)
    return {"facts": facts, "missing": missing}


def handle_used_get(query: str) -> tuple:
    """GET /api/memory/used?ids=<id>,<id>... -> (http status, reply).

    temporary-chat.patch hands the route here after the same token and
    origin checks as every other memory read. 400 for anything but 1 to
    USED_MAX whole-number ids (see parse_used_ids)."""
    try:
        from urllib.parse import parse_qs
        raw = (parse_qs(query or "", keep_blank_values=True).get("ids") or [""])[0]
    except Exception:
        raw = ""
    ids = parse_used_ids(raw)
    if ids is None:
        return 400, {"error": f"need ?ids= with 1 to {USED_MAX} fact ids, "
                              "separated by commas (for example ?ids=12,15)"}
    try:
        return 200, used_view(ids)
    except Exception as exc:
        return 500, {"error": type(exc).__name__}


# --------------------------------------------------------------------------
#   "History of this fact" (docs/JARVIS-API.md section 71, 2026-09-28)
# --------------------------------------------------------------------------

#: The most versions one answer carries. A fact reworded more often than
#: this is very unlikely; the answer says `more` when it happens.
FACT_HISTORY_MAX = 50


def _version_order(r) -> tuple:
    """Oldest version first: by when it was TRUE from, then when Jarvis was
    told, then id. Not by `created` alone - a correction kept as older news
    is written after the fact it did not replace, but was true before it."""
    return (float(r.get("valid_from") or r.get("created") or 0),
            float(r.get("created") or 0), int(r["id"]))


def fact_history_view(fact_id: int, st: Optional["MemoryStore"] = None,
                      now: Optional[float] = None) -> Optional[dict]:
    """GET /api/memory/fact-history's answer, or None for no such fact:

        {"id", "versions": [{"id", "text", "this", "current", "forgotten",
          "erased_at", "created", "valid_from", "valid_to", "retired_at",
          "retired_by", "source"}], "count", "more"}

    Oldest first. `this` marks the fact that was asked about. AN ERASED
    VERSION NEVER COMES WITH WORDS: `text` is "" (never the "[erased]"
    marker) and `erased_at` says when - "Erase the words" stays true in a
    history view too. `forgotten` is Forget's own mark (meta.forgotten_at);
    `current` is the rule every reader uses (valid_to empty or still ahead,
    and not erased). No meta, no conversation id, nothing else."""
    st = st or store()
    now = time.time() if now is None else float(now)
    rows = st.fact_history(fact_id, limit=FACT_HISTORY_MAX + 1)
    if rows is None:
        return None
    more = len(rows) > FACT_HISTORY_MAX
    if more:
        # Keep the asked-about fact whatever happens; drop the oldest.
        keep = [r for r in rows if int(r["id"]) == int(fact_id)]
        rest = [r for r in rows if int(r["id"]) != int(fact_id)][-(FACT_HISTORY_MAX - 1):]
        rows = sorted(keep + rest, key=_version_order)
    out = []
    for r in rows:
        erased = r.get("erased_at")
        vt = r.get("valid_to")
        source = r.get("source")
        out.append({
            "id": int(r["id"]),
            "text": "" if erased is not None else str(r.get("text") or ""),
            "this": int(r["id"]) == int(fact_id),
            "current": bool(erased is None and (vt is None or float(vt) > now)),
            "forgotten": bool(_meta_dict(r.get("meta")).get("forgotten_at")),
            "erased_at": erased,
            "created": r.get("created"),
            "valid_from": r.get("valid_from"),
            "valid_to": vt,
            "retired_at": r.get("retired_at"),
            "retired_by": r.get("retired_by"),
            "source": source if isinstance(source, str) and _META_LABEL.match(source) else "",
        })
    return {"id": int(fact_id), "versions": out, "count": len(out), "more": more}


def handle_fact_history_get(query: str) -> tuple:
    """GET /api/memory/fact-history?id=<fact id> -> (http status, reply).

    jarvis_brain_reads.py hands the route here after the token and origin
    checks every memory read has. 400 for anything but one whole-number id
    above 0; 404 for no such fact. A read: nothing is written, and the
    fact's words are never logged."""
    try:
        from urllib.parse import parse_qs
        raw = (parse_qs(query or "", keep_blank_values=True).get("id") or [""])[0]
    except Exception:
        raw = ""
    if not re.fullmatch(r"[0-9]{1,12}", raw or "") or int(raw) <= 0:
        return 400, {"error": "need ?id=<one fact id>, a whole number (for example ?id=12)"}
    try:
        view = fact_history_view(int(raw))
    except Exception as exc:
        return 500, {"error": type(exc).__name__}
    if view is None:
        return 404, {"error": "no such fact - it may never have been saved"}
    return 200, view


# --------------------------------------------------------------------------
#   "Facts this chat taught" (2026-09-28; JARVIS-API section 79)
# --------------------------------------------------------------------------
#
# Deleting a chat in History offers to forget the facts it taught (the
# owner's choice of 2026-09-28, research audit section 3 idea 9) - the other
# direction of "Erase the words" -> "Also delete the chat it came from". This
# is the READ the apps ask first: which facts in use say, in their own meta,
# that they were learned in this conversation. Forgetting any of them is the
# ordinary Forget route, one fact at a time, after the owner ticks it - there
# is no route here that forgets anything, and no list form of Forget.

CONVERSATION_FACTS_MAX = 50


def conversation_facts_view(conversation_id: str, st: Optional["MemoryStore"] = None,
                            now: Optional[float] = None) -> dict:
    """GET /api/memory/conversation-facts's answer:

        {"conversation_id", "facts": [{"id", "text", "created", "source"}],
         "count", "more"}

    The facts STILL IN USE (valid_to empty or ahead), not erased and not
    forgotten, whose meta says they came from `conversation_id` - newest
    first, at most CONVERSATION_FACTS_MAX. Only facts saved automatically
    (and "Remember:") record where they came from; a card the owner
    accepted by hand does not, and is not listed. The words are shown only
    where the apps show memory lists (hidden with them). A read."""
    st = st or store()
    now = time.time() if now is None else float(now)
    out = []
    more = False
    if isinstance(conversation_id, str) and _CONV_ID_RE.match(conversation_id):
        with closing(st._connect()) as c:
            rows = c.execute(
                "SELECT id, text, created, source, meta FROM facts"
                " WHERE erased_at IS NULL AND (valid_to IS NULL OR valid_to > ?)"
                " AND meta LIKE ? ORDER BY created DESC, id DESC",
                (now, f"%{conversation_id}%")).fetchall()
            # Facts in an OFF topic are kept but hidden from the owner's lists
            # (topic controls) - this list too. Never raises; blocks nothing
            # on a store from before topics.
            off_topic = topic_blocked(c, "visible")
        for r in rows:
            meta = _meta_dict(r["meta"])
            if meta.get("conversation_id") != conversation_id or meta.get("forgotten_at"):
                continue
            if int(r["id"]) in off_topic:
                continue
            if len(out) >= CONVERSATION_FACTS_MAX:
                more = True
                break
            source = r["source"]
            out.append({"id": int(r["id"]), "text": str(r["text"] or ""),
                        "created": r["created"],
                        "source": source if isinstance(source, str)
                        and _META_LABEL.match(source) else ""})
    return {"conversation_id": conversation_id, "facts": out, "count": len(out),
            "more": more}


def handle_conversation_facts_get(query: str) -> tuple:
    """GET /api/memory/conversation-facts?conversation_id=<id> -> (http
    status, reply). jarvis_brain_reads.py hands the route here after the
    token and origin checks every memory read has. 400 for anything but one
    conversation id (JARVIS-API 18.1's shape). A read: nothing is written,
    and no fact's words are logged."""
    try:
        from urllib.parse import parse_qs
        raw = (parse_qs(query or "", keep_blank_values=True).get("conversation_id")
               or [""])[0]
    except Exception:
        raw = ""
    if not _CONV_ID_RE.match(raw or ""):
        return 400, {"error": "need ?conversation_id=<one conversation id> (8-64 letters, "
                              "digits, - or _)"}
    try:
        return 200, conversation_facts_view(raw)
    except Exception as exc:
        return 500, {"error": type(exc).__name__}


# --------------------------------------------------------------------------
#   The entity layer - "who is my sister?" (memory wave 3, 2026-09-25)
# --------------------------------------------------------------------------
#
# Word search and meaning search cannot connect "my sister's wedding" to
# "Priya's wedding is in Lisbon": nothing in the question says Priya. A fact
# the owner saved can - "Owner's sister is called Priya" - so each saved fact
# is linked to the people, pets, places and things it names, and the word
# the owner uses for them ("sister") becomes an ALIAS of that name. Recall
# then looks the question's words up in the alias table, adds the full names
# to the search, and fuses the facts linked to them in as a third list.
#
# The research sketch's seven rules (memresearch/graph/REPORT.md, "Design
# sketch: the entity layer"), and where each one is kept:
#
#   1. Links come from SAVED facts only, never from the conversation - they
#      are made in MemoryStore.add() (and edit()), after every check the fact
#      already passed. Nothing else writes them.
#   2. A link can only ADD a candidate to recall. Nothing here retires,
#      edits, hides or re-orders a stored fact; search() keeps its k and both
#      floors, and the third list goes through the same current-only filter.
#   3. Grounded or dropped: every name and alias must be in the fact's own
#      text word for word (_grounded), whoever found it - these fixed rules
#      or the optional local model. An alias is kept only with a name from
#      the SAME fact, and records that fact's id; forgetting, correcting or
#      erasing the fact takes the alias and the links with it, and erasing
#      takes every name no other fact still says (_unlink_fact).
#   4. Merging is the owner's call, one pair at a time: only an EXACT match
#      after normalising joins by itself (the same entry is reused). A likely
#      typo raises ONE "are these the same?" card per pair, ever, in the
#      ordinary review queue; anything less stays apart.
#   5. The model is optional (jarvis_entities.py, OFF by default, unmeasured):
#      one local call per learner pass, on the learner's background thread.
#      The no-model rules below run on every save.
#   6. Recall: possessives folded, aliases looked up, names added to the
#      question, linked facts as a third RRF list. No model call on the chat
#      path - there is no import of anything that could make one.
#   7. Both apps: recall improves in both because it happens on the PC. The
#      desktop lists an entry's facts ("About Priya", no summary); the phone
#      shows no graph, by rule (ARCHITECTURE.md section 8).
#
# LANGUAGES. The relation pattern ("my sister is called Priya", "my brother
# Arjun", "Mario is my manager") is ENGLISH only. Finding capitalised names
# works for any language written in Latin letters that capitalises names,
# but the list of capitalised words that are not names (sentence starters,
# days, months) is English, so another language gets more noise entries -
# which can only add candidates, never remove one. Names in other scripts
# are not found by these rules at all.

#: Stored in meta once a store's existing facts have been linked.
ENTITY_LAYER_VERSION = "1"

#: The kinds an entry may have. The no-model rules only ever say person or
#: pet (from the relation word); the optional model may say the rest.
ENTITY_KINDS = ("person", "pet", "place", "organisation", "project", "thing")

#: Chat recall uses the entity layer unless JARVIS_MEMORY_ENTITIES=0.
_ENTITY_RECALL = os.environ.get("JARVIS_MEMORY_ENTITIES", "1").strip().lower() not in (
    "0", "false", "off", "no")

#: "Too common to help" (the effectiveness audit, 2026-09-28, 3.1): in chat
#: recall's third list, skip an entry linked to more than
#: max(ENTITY_COMMON_MIN, ENTITY_COMMON_SHARE x every fact) facts - a person
#: named in most of memory only floods the top results with their newest
#: facts. OFF BY DEFAULT, like the tie-breaker: kept only if the memory
#: self-test on the PC (eval_memory.py, and --locomo) shows no number
#: getting worse. JARVIS_MEMORY_ENTITY_COMMON_CUT=1 turns it on
#: (eval_memory.py --common-cut does the same for one run).
_ENTITY_COMMON_CUT = os.environ.get(
    "JARVIS_MEMORY_ENTITY_COMMON_CUT", "0").strip().lower() in ("1", "on", "true", "yes")
ENTITY_COMMON_MIN = 20
ENTITY_COMMON_SHARE = 0.05

#: An alias that names more than this many different entries ("friend",
#: with thirty friends in memory) does not say which one - it is ignored.
ALIAS_MAX_ENTITIES = 2

#: At most this many entries from one question.
ENTITY_HITS_MAX = 5

#: "One step out from a person" (the memory review, I13): at most this many
#: extra facts saying who someone in the first ENTITY_WHO_FROM facts is.
ENTITY_WHO_MAX = 2
ENTITY_WHO_FROM = 1
_ASKS_WHO = re.compile(r"\bwho(?:se|m|'s)?\b", re.I)

#: Graphiti's thresholds (graphiti_core/utils/maintenance/dedup_helpers.py,
#: Apache-2.0, checked 2026-09-25): names must be at least 6 characters or
#: two words, with character entropy of at least 1.5, and share at least 90%
#: of their three-letter chunks. What that catches, measured in
#: backend/test_memory_entities.py: a letter doubled or dropped at the END of
#: a long name ("Priya Sharma" / "Priya Sharmaa"). What it does not: a typo
#: inside a short name ("Priya" / "Priyaa" share 3 of 4 chunks, 0.75) - those
#: stay two entries, which is the safe side.
MERGE_JACCARD = 0.9
_MIN_NAME_LENGTH = 6
_MIN_TOKEN_COUNT = 2
_NAME_ENTROPY_THRESHOLD = 1.5

#: The review-queue `source` of an "are these the same?" card
#: (jarvis_extract.MERGE_SOURCE, memory-entities.patch).
MERGE_SOURCE = "entity_merge"

#: Relation words, English. Each maps to the kind of entry it names.
_PEOPLE = """
sister brother sis bro mum mom mother mam mummy mommy dad father daddy parent
wife husband partner spouse girlfriend boyfriend fiance fiancé fiancee fiancée
son daughter child kid baby stepson stepdaughter
aunt auntie aunty uncle cousin niece nephew godmother godfather goddaughter godson
grandma grandmother gran granny nan nana nanna grandad granddad grandfather grandpa
grandson granddaughter grandchild stepmum stepmom stepmother stepdad stepfather
stepsister stepbrother sister-in-law brother-in-law mother-in-law father-in-law
friend mate pal buddy colleague coworker co-worker boss manager supervisor
flatmate roommate housemate neighbour neighbor landlord landlady lodger tenant
doctor gp dentist therapist counsellor counselor physio optician vet
teacher tutor coach trainer mentor babysitter nanny cleaner accountant lawyer solicitor
""".split()
_PETS = "cat dog puppy kitten rabbit bunny hamster guinea-pig parrot budgie horse pony tortoise turtle pet".split()
_RELATIONS = {w: "person" for w in _PEOPLE}
_RELATIONS.update({w: "pet" for w in _PETS})

#: A modifier before a relation that means the name is NOT who that word
#: means now ("my former manager Marta"): then only "former manager" is an
#: alias, never "manager".
_PAST_MODIFIERS = {"former", "old", "previous", "ex", "late", "last", "first"}

#: Capitalised words that are not names on their own: pronouns and
#: determiners, titles, the owner, days and months, common sentence starters.
_NOT_NAMES = set("""
i i'm i've i'd i'll im ive owner owners the a an my our your his her their its this that these
those he she they we you it me him them us there here mr mrs ms miss mx dr prof sir madam
monday tuesday wednesday thursday friday saturday sunday mondays tuesdays wednesdays thursdays
fridays saturdays sundays weekend weekends today tomorrow yesterday tonight morning evening
january february march april may june july august september october november december
jan feb mar apr jun jul aug sep sept oct nov dec
yes no ok okay please thanks thank hi hello hey also maybe sometimes usually every each all
some most both when if after before since because remember note always never not once
""".split())

#: Titles stay on the front of a name: "Mrs Okafor" is one name, not "Okafor".
_TITLES = {"mr", "mrs", "ms", "miss", "mx", "dr", "prof", "sir"}

_UPPER = "A-ZÀ-ÖØ-Þ"
_WORD_CAP = rf"[{_UPPER}][\w'’\-]*"
#: A name: capitalised words, a title allowed first ("Dr Singh", "Mrs Okafor").
_NAME_RX = rf"(?:(?:Dr|Mr|Mrs|Ms|Miss|Mx|Prof)\.?\s+)?{_WORD_CAP}(?:\s+{_WORD_CAP})*"
_POSS_RX = r"(?i:my|our|the\s+owner['’]s|owner['’]s|owners['’])"
_REL_RX = "|".join(re.escape(w) for w in sorted(_RELATIONS, key=len, reverse=True))
_MOD_RX = r"(?:(?P<mod>(?i:[a-z][a-z\-]*))\s+)?"
#: "my sister is called Priya", "Owner's best friend Kofi", "my dentist, Dr Singh".
_REL_FORWARD = re.compile(
    rf"(?<![\w']){_POSS_RX}\s+{_MOD_RX}(?P<rel>(?i:{_REL_RX}))(?![\w\-])\s*,?\s*"
    r"(?:(?i:is\s+called|is\s+named|was\s+called|is|['’]s\s+name\s+is|called|named)\s+)?"
    rf"(?P<name>{_NAME_RX})")
#: "Mario is my manager".
_REL_BACKWARD = re.compile(
    rf"(?P<name>{_NAME_RX})\s+(?i:is)\s+{_POSS_RX}\s+{_MOD_RX}"
    rf"(?P<rel>(?i:{_REL_RX}))(?![\w\-])")
_TOKEN_RX = re.compile(r"[\w][\w'’\-]*|[.!?;:]")
_CONNECT = {"of", "de", "da", "del", "della", "van", "von", "der", "den", "la", "le", "du",
            "di", "dos", "das", "bin", "al"}


def _fold(text: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFKC", str(text or "")).replace("’", "'").replace("‘", "'")


def _key_tokens(text: str) -> list:
    """Lowercased words with "'s" (and a bare trailing apostrophe) taken
    off - "Priya's" and "Priya" are one name, "sister's" is "sister". Not
    _words(): that strips ANY trailing s, so "Jonas" and "Jonas's" came out
    different. Single letters go; numbers stay ("RTX 2080")."""
    out = []
    for w in re.findall(r"[\w][\w'\-]*", _fold(text).lower()):
        w = re.sub(r"'s$", "", w).rstrip("'")
        if len(w) > 1 or w.isdigit():
            out.append(w)
    return out


def _name_key(text: str) -> str:
    """The normalised form two names must share EXACTLY to be one entry
    (the only merge that happens by itself), and the form every alias is
    stored and looked up in. A leading "the" does not count."""
    toks = _key_tokens(text)
    if len(toks) > 1 and toks[0] == "the":
        toks = toks[1:]
    return " ".join(toks)


def _grounded(text: str, phrase: str) -> bool:
    """Is `phrase` in `text` word for word (case and spacing aside)? The
    rule every name and alias must pass, whoever found it."""
    t = " ".join(_fold(text).lower().split())
    p = " ".join(_fold(phrase).lower().split())
    if not p:
        return False
    return re.search(r"(?<![\w])" + re.escape(p) + r"(?![\w])", t) is not None


def _entity_name_ok(name: str, key: str) -> bool:
    if not key or len(key) > 80 or len(key.split()) > 6:
        return False
    toks = key.split()
    if all(t in _NOT_NAMES or t in _STOP or t in _FRAME or t.isdigit() for t in toks):
        return False
    return any(ch.isalpha() for ch in name)


def _alias_ok(akey: str) -> bool:
    """An alias must say something: not a stop or framing word, not a
    name-shaped nothing, at most four words."""
    toks = akey.split()
    if not toks or len(toks) > 4:
        return False
    return not all(t in _STOP or t in _FRAME or t in _NOT_NAMES for t in toks)


def _query_grams(query: str) -> list:
    """The question's word runs of one to four words, in the order they
    appear, in the alias table's own form - only those with at least one
    word that is not a stop or framing word ("my" alone never matches)."""
    # A long message is looked at in full up to QUERY_TOKENS_MAX words, and
    # the list stays under SQLite's oldest limit on "?" marks (999).
    toks = _key_tokens(query)[:QUERY_TOKENS_MAX]
    out, seen = [], set()
    for n in (1, 2, 3, 4):
        for i in range(len(toks) - n + 1):
            g = toks[i:i + n]
            if all(t in _STOP or t in _FRAME for t in g):
                continue
            s = " ".join(g)
            if s not in seen:
                seen.add(s)
                out.append(s)
            if len(out) >= 800:
                return out
    # Other words for the same person (the memory review, I1): "my boss"
    # also looks up who "manager" names, "my GP" who "doctor" names. Only
    # when LOOKING UP - never when saving, so an alias is always the owner's
    # own word - and never partner/husband/wife, which made "my wife" find
    # the partner.
    for t in list(toks):
        for other in _SAME_PERSON.get(t, ()):
            if other not in seen and len(out) < 800:
                seen.add(other)
                out.append(other)
    return out


#: Words for the same relation, for looking up only (I1, above).
_SAME_PERSON = {}
for _group in (("boss", "manager"), ("gp", "doctor"), ("mum", "mom", "mother"),
               ("dad", "father"), ("flatmate", "roommate", "housemate"),
               ("neighbour", "neighbor")):
    for _w in _group:
        _SAME_PERSON[_w] = tuple(x for x in _group if x != _w)


#: How many of a question's words the alias lookup reads.
QUERY_TOKENS_MAX = 200


def _clean_name(raw: str) -> str:
    """A name as found: spacing tidied, a trailing "'s" off, a leading
    "The" off."""
    name = " ".join(str(raw).split())
    name = re.sub(r"['’]s$", "", name).rstrip("'’")
    name = re.sub(r"^The\s+", "", name)
    return name.strip()


def _capitalised_names(text: str) -> list:
    """Runs of capitalised words that read as names: "Priya", "Hull City",
    "Priory Medical Centre", "The Left Hand of Darkness" (kept as "Left Hand
    of Darkness"). A single capitalised word that opens a sentence counts
    only when it is not a common English word there ("Priya's wedding"
    yes, "Tomorrow" no)."""
    toks = [(m.group(0), m.start()) for m in _TOKEN_RX.finditer(_fold(text))]
    out, i, start = [], 0, True
    while i < len(toks):
        tok, _ = toks[i]
        if tok in ".!?;:":
            start = True
            i += 1
            continue
        if not (tok[:1].isupper() and tok[:1].isalpha()):
            start = False
            i += 1
            continue
        run, j = [tok], i + 1
        while j < len(toks):
            t = toks[j][0]
            if t[:1].isupper() and t[:1].isalpha():
                run.append(t)
                j += 1
            elif t.isdigit() and len(run) >= 1:
                run.append(t)
                j += 1
            elif (t in _CONNECT and j + 1 < len(toks)
                  and toks[j + 1][0][:1].isupper() and toks[j + 1][0][:1].isalpha()):
                run += [t, toks[j + 1][0]]
                j += 2
            else:
                break
        at_start = start
        start = False
        i = j
        # Words at the front that are not part of a name: "Owner's", "The".
        while len(run) > 1 and _name_key(run[0]) in _NOT_NAMES and _name_key(run[0]) not in _TITLES:
            run = run[1:]
            at_start = False
        name = _clean_name(" ".join(run))
        key = _name_key(name)
        if not _entity_name_ok(name, key):
            continue
        if len(key.split()) == 1 and at_start and (key in _STOP or key in _FRAME
                                                    or key in _NOT_NAMES):
            continue
        out.append(name)
    return out


def find_entities(text: str) -> dict:
    """The no-model linker: {"names": [(name, kind)], "aliases": [(alias,
    name)]} for one fact's text. Fixed rules, no model, English relation
    words (see LANGUAGES above). Everything returned is in the text word
    for word; _link_fact checks that again anyway."""
    text = str(text or "")
    names: dict = {}
    aliases: list = []

    def add(name, kind=None):
        name = _clean_name(name)
        key = _name_key(name)
        if not _entity_name_ok(name, key):
            return None
        old = names.get(key)
        if old is None:
            names[key] = (name, kind)
        elif kind and not old[1]:
            names[key] = (old[0], kind)
        return names[key][0]

    for rx in (_REL_FORWARD, _REL_BACKWARD):
        for m in rx.finditer(_fold(text)):
            rel = m.group("rel").lower()
            mod = (m.group("mod") or "").lower()
            if mod in _RELATIONS or mod in ("is", "was", "called", "named"):
                mod = ""          # "my sister is ..." - no modifier there
            name = add(m.group("name"), _RELATIONS.get(rel))
            if name is None:
                continue
            if mod and mod not in _STOP:
                aliases.append((f"{mod} {rel}", name))
            if not mod or mod not in _PAST_MODIFIERS:
                aliases.append((rel, name))
    for name in _capitalised_names(text):
        add(name)
    return {"names": [v for v in names.values()], "aliases": aliases}


# Graphiti's matching, word for word in behaviour (dedup_helpers.py
# _normalize_name_for_fuzzy, _name_entropy, _has_high_entropy, _shingles,
# _jaccard_similarity). Apache-2.0; see THIRD-PARTY-NOTICES.txt.

def _fuzzy_form(name: str) -> str:
    s = re.sub(r"[\s]+", " ", str(name or "").lower()).strip()
    s = re.sub(r"[^a-z0-9' ]", " ", s).strip()
    return re.sub(r"[\s]+", " ", s)


def _name_entropy(fz: str) -> float:
    chars = fz.replace(" ", "")
    if not chars:
        return 0.0
    counts: dict = {}
    for ch in chars:
        counts[ch] = counts.get(ch, 0) + 1
    total = len(chars)
    return -sum((n / total) * math.log2(n / total) for n in counts.values())


def _has_high_entropy(fz: str) -> bool:
    if len(fz) < _MIN_NAME_LENGTH and len(fz.split()) < _MIN_TOKEN_COUNT:
        return False
    return _name_entropy(fz) >= _NAME_ENTROPY_THRESHOLD


def _shingles(fz: str) -> set:
    cleaned = fz.replace(" ", "")
    if len(cleaned) < 2:
        return {cleaned} if cleaned else set()
    return {cleaned[i:i + 3] for i in range(len(cleaned) - 2)}


def _jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def likely_same(a: str, b: str) -> bool:
    """Would these two names raise an "are these the same?" card? Not the
    same after normalising (that joins by itself), both specific enough,
    and at least MERGE_JACCARD of their three-letter chunks shared."""
    fa, fb = _fuzzy_form(a), _fuzzy_form(b)
    if _name_key(a) == _name_key(b) or fa == fb:
        return False
    if not (_has_high_entropy(fa) and _has_high_entropy(fb)):
        return False
    return _jaccard(_shingles(fa), _shingles(fb)) >= MERGE_JACCARD


def merge_card_text(a: str, b: str, kind: Optional[str] = None) -> str:
    """The card's words. Both names, as the facts wrote them - and nothing
    else from any fact."""
    who = "the same person" if kind in ("person", "pet") else "the same"
    return (f"Are these {who}? “{a}” and “{b}”. Saying yes joins them, so "
            f"a question about one also finds what Jarvis knows about the other. No fact is "
            f"changed or forgotten. Saying no keeps them apart, and Jarvis will not ask again.")


def _has_table(c, name: str) -> bool:
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                     (name,)).fetchone() is not None


def _wipe_merge_card(c, pid: int, now: float) -> int:
    """An "are these the same?" card that names an entry being deleted: its
    words (the two names) go, and if it is still waiting it is turned down
    - keeping it would keep the names. 1 if a card was changed."""
    if not _has_table(c, "proposals"):
        return 0
    cols = {r[1] for r in c.execute("PRAGMA table_info(proposals)")}
    if "text" not in cols:
        return 0
    cur = c.execute("UPDATE proposals SET text=? WHERE id=? AND text IS NOT ?",
                    (ERASED_TEXT, pid, ERASED_TEXT))
    if "state" in cols:
        if "decided" in cols:
            c.execute("UPDATE proposals SET state='rejected', decided=? WHERE id=?"
                      " AND state='pending'", (now, pid))
        else:
            c.execute("UPDATE proposals SET state='rejected' WHERE id=? AND state='pending'",
                      (pid,))
    return 1 if cur.rowcount else 0


def accept_merge_card(proposal_id: int) -> Optional[dict]:
    """jarvis_extract calls this when the owner accepts ONE "are these the
    same?" card (memory-entities.patch). Joins that pair, nothing else."""
    return store().merge_from_card(int(proposal_id))


def handle_entities_get() -> tuple:
    """GET /api/memory/entities -> (http status, reply). memory-entities.patch
    hands the route here after the token and origin checks. A read."""
    try:
        return 200, store().entities_view()
    except Exception as exc:
        return 500, {"error": type(exc).__name__}


# --------------------------------------------------------------------------
#   The singleton
# --------------------------------------------------------------------------

_store: Optional[MemoryStore] = None


def store(path: Optional[Path] = None) -> MemoryStore:
    """The one store. Eight call sites, all `jarvis_memory.store()`.

    Opening a second MemoryStore on the same file is not an error - SQLite
    handles it - but each one re-probes sqlite-vec and re-checks the embedder
    name, which is slow enough to notice on a per-request path.
    """
    global _store
    with _LOCK:
        if _store is None or (path is not None and Path(path) != _store.path):
            _store = MemoryStore(path)
        return _store


#: The labels jarvis_past puts on a recalled fact's words (B1, the
#: "(no longer true since ...)" of past recall, and since 2026-09-28 the
#: "(until 12 Oct)" of a fact whose words give an end) - taken off before a fact is
#: looked up by its words.
_RECALL_LABEL = re.compile(r"\s*\((?:no longer true(?: since [\d-]+)?|true since [\d-]+"
                           r"|known since [\d-]+|until (?:\d{1,2} [A-Z][a-z]{2}|[A-Z][a-z]+)"
                           r"(?: \d{4})?|until \d{4})\)\s*$")


def saved_topic(text) -> str:
    """The sensitive topic a SAVED fact with these exact words was saved
    with (meta "sensitive": "health", "other_people", ... or "unsure"), or
    "" - the memory review of 2026-09-27, B13.

    Read-aloud and web search judge a recalled fact by its words alone
    (jarvis_sensitive.topic), and those can look everyday - "Owner's best
    mate Liam tried to kill himself in May" names only a person - while the
    local model said "health" when it was saved. The fact keeps that answer,
    and this returns it. Only the store already open is read (none is made
    here); anything that fails is ""."""
    st = _store
    if st is None or not isinstance(text, str) or not text.strip():
        return ""
    t = _RECALL_LABEL.sub("", " ".join(text.split()))
    try:
        with closing(st._connect()) as c:
            rows = c.execute("SELECT meta FROM facts WHERE text=? AND erased_at IS NULL"
                             " ORDER BY id DESC LIMIT 20", (t,)).fetchall()
    except Exception:
        return ""
    for (raw,) in rows:
        try:
            meta = json.loads(raw or "{}")
        except (TypeError, ValueError):
            continue
        v = meta.get("sensitive") if isinstance(meta, dict) else None
        if isinstance(v, str) and _META_LABEL.match(v):
            return v
    return ""


def _card_topic(c, proposal_id) -> str:
    """The sensitive topic a card was held back for (jarvis_auto_learn's
    auto_learn_notes, B13), so accepting it saves the fact with that topic.
    "" when there is none, or no such table."""
    try:
        row = c.execute("SELECT sensitive FROM auto_learn_notes WHERE proposal_id=?",
                        (int(proposal_id),)).fetchone()
    except Exception:
        return ""
    v = row[0] if row else None
    return v if isinstance(v, str) and _META_LABEL.match(v) else ""


def reset() -> None:
    """Drop the singleton. For tests, which give each one its own database."""
    global _store
    with _LOCK:
        _store = None


if __name__ == "__main__":
    for k, v in store().status().items():
        print(f"  {k:<16} {v}")
