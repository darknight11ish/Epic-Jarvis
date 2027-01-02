"""jarvis_chat_log.py - chat history, kept on this PC, encrypted.

NEW MODULE, shipped whole (chat-history.patch calls it from /api/chat and
adds the /api/history routes; docs/JARVIS-API.md section 18).

WHAT IT IS FOR
The owner decided on 2026-09-24 that chat history, including what is said to
Atlas by voice, is kept on the PC by default, encrypted, with a switch to
turn it off. Until now the only copy of a conversation was the one an app
held in memory, and it was gone when the app closed.

It is also the PC's OWN record of each turn, written as the turn arrives,
with where its words came from (`provenance`): typed, voice, shared from
another app, the clipboard, pasted, or words sent with a picture. The apps
re-send the whole conversation with every question, and a re-sent turn is
the app's say-so, not the PC's. Automatic learning (jarvis_auto_learn.py,
docs/JARVIS-API.md section 19) trusts this PC's record instead - through
the LIVE-TURN REGISTRY (_note_live, live_turn), which record_turn() writes
on every request WHETHER OR NOT history is on: in memory only, the newest
LIVE_MAX turns, a hash of each live message (never the words) with its
provenance, the voice check's facts, the conversation id, the app, and
whether a tool read outside text in that turn.

TAINT SURVIVES A RESTART (security review G1, 2026-09-26). "Has this
conversation read outside text?" (conversation_tainted, the tool loop's
note-write, web-search and lights-without-a-card checks) must not forget
across a backend restart, nor when a conversation falls out of the newest
LIVE_MAX. The first time this process meets a conversation that already has
earlier turns (_seed), it asks the history database's per-turn
`read_outside` column; that answer counts only when the database holds every
earlier user message the request carries. Otherwise - history off, the
database unreadable, a temporary chat, a gap - the conversation counts as
tainted. It fails CLOSED: a turn this process cannot vouch for asks, as a
turn automatic learning does not remember already does.

WHAT IS KEPT, per /api/chat request
  - The NEWEST user message only - the live one, never the re-sent history
    (plus, when the phone shared text, the shared message sent just before
    it in the same request; see _live_user_messages).
  - The answer, only when the local model made it through
    jarvis_agent.run_local_turn and it finished. A cloud answer is NOT kept:
    the user turn is recorded with answer_kept false.
  - `read_outside`: true when any tool ran in that turn (every tool result
    is text Atlas did not get from the owner). From that turn on the
    conversation is `tainted`.
  - when, which app (`device`, informational only), which model (`lane`),
    and the turn's number in the conversation.
  - A picture: its words only, as `picture_caption`. The picture never.
A pasted password, PIN or one-time code within a KEPT message's words is
masked before it is written - see `_mask_for_storage` and
`jarvis_paste_guard.py` (feasibility I115, 2026-09-27). It reaches the
model exactly as typed; only the copy on disk is different.
Not kept: anything from a TEMPORARY chat (`"temporary": true` on the
request, 2026-09-25) - only the registry's hash of its live message, under
the provenance "temporary", so automatic learning never saves from it.
Also not kept: the bytes of a FILE the owner attached to a chat. The
`attachment` field is taken off every message by `strip_attachment_fields`
before anything below reads one, so only the owner's own typed words are
recorded - never the file's text, its base64, or even its name (2026-10-30;
docs/JARVIS-API.md section 163.5). A name is metadata the feature does not
need to keep, and keeping less is the safer direction.
Also not kept: tool output, system or context messages, deep questions, wiki
jobs, notes (#obs, #log), approval cards - none of them come through here.

ENCRYPTION (CLAUDE.md rule 3)
Every piece of text - each turn, and each conversation's title - is
encrypted on its own with AES-256-GCM (the `cryptography` package) and a
fresh 12-byte nonce. The conversation id and turn number are the associated
data, so a row cannot be moved to another conversation or place and still
open. The key is 32 random bytes, kept in Windows Credential Manager under
KEY_TARGET (through jarvis_token_store.WindowsStore), made on first use and
read back before it is used.

FAIL CLOSED. If `cryptography` is missing, Credential Manager cannot be used,
or the key does not open what is already kept: NOTHING is recorded, nothing
is written in plain text, and status() says why in plain words
(`recording: false`, `why_not`). There is no plain-text fallback anywhere.

What is NOT encrypted, said plainly: the plain columns - conversation id,
turn number, times, role, provenance, device, model name, read_outside,
answer_kept. They say when and how often you talked to Atlas, not what
about. The settings file (on/off and how long to keep) is plain too; it
holds no chat text.

KEEPING AND DELETING
`keep_days` is 0 (keep until deleted, the default), 30, 90 or 365.
Conversations whose last turn is older are deleted when this module is
first used after the backend starts, and then at most once a day. Deleting
removes the rows; SQLite would otherwise leave the deleted bytes in the
file's free pages until they are reused, so `secure_delete` is on (freed
content is overwritten with zeros) and VACUUM runs after a delete, at most
once an hour. A conversation's own words are also scrubbed out of the
receipts store, whichever way it went: a delete by hand, a retention sweep,
or a Forget-a-time-frame whose ten-minute Undo expired (data-integrity audit
F2, 2026-10-28 - the sweep and the expired Undo used to skip that scrub).

WHAT KIND OF CONVERSATION (the chat audit, 2026-09-28; JARVIS-API section
18.2): each conversation has a plain `kind` - chat, live (Atlas Live),
support (a customer-support record), chatbot (a conversation with another
AI) or compare (a comparison) - and a `project`, empty until Projects step 4.
A history kept before them is given both in place on first use (_migrate).
A chat that held a crisis turn is titled "A difficult moment", never with
the owner's words (CRISIS_TITLE). Chatbot and compare records are written
whole by record_chatbot, the shape of a support record: role "chatbot",
outside text, never learned from. A support record is never deleted by
"Delete conversations older than" (sweep): only by the owner, in History.

ARCHIVING A CHAT (the owner, 2026-10-29; JARVIS-API section 18.3)
Archiving puts one chat away without deleting anything: a plain `archived_at`
column in this same encrypted history file, NULL while the chat is in the
list and the moment it was put away once it is. `GET /api/history` lists only
the chats not archived unless `?archived=1` asks for the archived ones, and
`POST /api/history/archive {"id", "archived"}` is the one route that changes
it; `archived: false` is Unarchive. It is REVERSIBLE and metadata only - no
text is opened, sealed or rewritten, `updated` does not move, and no approval
card is raised: putting a chat away reveals nothing and sends nothing, so
both apps offer it without a confirm step.

SEARCHING WHAT WAS SAID (docs/JARVIS-API.md section 71, 2026-09-28)
ChatLog.search, for the apps' History search box only (GET
/api/history/search, answered by jarvis_brain_reads.py). Each search opens
every kept turn with the key, in memory, compares it and drops it. There is
NO index and nothing is written - an index would be a plain-text copy of
what this module exists to keep encrypted. Not a tool: nothing a model or a
chat turn can call reaches it.

THE SWITCH (the same shape as jarvis_learning_switch.py)
  ON   one approval card, action `history_enable`, and 202 {"waiting": true}
       at once. Only tier "ask" with outcome "approved" turns it on.
  OFF  immediate, never a card; withdraws a waiting ON. What is already kept
       stays until it is deleted or expires.
"""
from __future__ import annotations

import base64
import errno
import hashlib
import jarvis_sqlite
import json
import math
import os
import re
import secrets
import shutil
import sqlite3
import sys
import threading
import time
import unicodedata
import uuid as _uuid
from collections import OrderedDict
from contextlib import closing
from pathlib import Path
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:
    fw = None  # type: ignore

try:
    # Feasibility I115, "Paste guard": masks a pasted password, PIN or
    # one-time code before it is written to the database - see
    # _mask_for_storage. Optional the same way jarvis_framework is above:
    # without it, chat history still works exactly as it did before this
    # feature.
    import jarvis_paste_guard as _paste_guard
except Exception:
    _paste_guard = None  # type: ignore

try:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except Exception:
    AESGCM = None  # type: ignore
    InvalidTag = Exception  # type: ignore

ACTION = "history_enable"

#: Where the key is filed in Credential Manager. The owner can see (and
#: delete) it in Control Panel -> Credential Manager -> Windows Credentials.
KEY_TARGET = "Jarvis Backend/chat history key"

#: What an app may say a user message's words came from. Anything else, or
#: nothing, is recorded as "unknown" - and "unknown" counts as NOT the
#: owner's own words to everything that cares.
PROVENANCES = ("typed", "voice", "shared", "clipboard", "pasted", "picture_caption",
               "suggestion")  # the prompt coach wrote some or all of the words
#: The authors of a customer-support chat's rows (record_support, role
#: "support"): the company's side (outside text), Atlas writing in the
#: owner's name, the owner's own words (typed in the window or in an app),
#: and Atlas's notes (the details card, offer cards, the reference).
SUPPORT_PROVENANCES = ("support_company", "support_jarvis", "support_owner", "support_note")
SUPPORT_MAX_ROWS = 600
#: The authors of a kept chatbot conversation or comparison's rows
#: (record_chatbot, role "chatbot" - never "user", so the learner never reads
#: a word of it): what Atlas sent the chatbot, the chatbot's reply (outside
#: text), a note (the goal, how it ended), and the summary this PC wrote from
#: the replies (outside text too).
CHATBOT_PROVENANCES = ("chatbot_jarvis", "chatbot_reply", "chatbot_note", "chatbot_summary")
CHATBOT_MAX_ROWS = 600
#: What kind of conversation a History row is (the chat audit, 2026-09-28;
#: the owner's decisions "History marks Live sessions" and "Chats, after the
#: chat audit"). One column, `conversations.kind`:
#:   chat     an ordinary chat, typed or spoken (every row kept before this
#:            column existed, except support records, is one)
#:   live     an Atlas Live session (its first message came with `live: true`)
#:   support  a customer-support chat's record (record_support)
#:   chatbot  a conversation Atlas had with another AI chatbot for the owner
#:   compare  "Ask several and compare": every chatbot's conversation, and the
#:            summary
#: Chats brought in from ChatGPT, Claude, Gemini or DeepSeek (JARVIS-API
#: section 85) are NOT added to History, so there is no "imported" kind.
KINDS = ("chat", "live", "support", "chatbot", "compare")
#: The kinds "Continue this chat" may carry on. Support, chatbot and compare
#: records are read-only: the other side of those was not Atlas answering
#: the owner, and re-sending them would hand outside text to the model as if
#: it were the owner's conversation.
CONTINUABLE = ("chat", "live")
#: A conversation that held a crisis turn is kept but titled this, never with
#: the owner's words (the owner, 2026-09-28, "Chats, after the chat audit").
CRISIS_TITLE = "A difficult moment"
DEVICES = ("desktop", "hud", "phone")
KEEP_DAYS = (0, 30, 90, 365)

# How long a deleted chat can still be brought back (2026-12-12, the owner's
# pick: "Undo window for deleting a chat: a setting", 10 minutes, 1 hour or
# off, starting at 10 minutes). 0 is off: a delete is final at once, as it was.
UNDO_MINUTES = (0, 10, 60)
UNDO_DEFAULT = 10

#: Every one of a conversation's own user turns is handed to the receipts
#: store's purge, on a delete, on a retention sweep and when a Forget-a-time-
#: frame Undo expires (audit DATA D5, 2026-10-18; the old 200-turn cap was
#: removed by the data-integrity audit F2, 2026-10-28 - a 500-turn chat's later
#: words were never scrubbed, even by a plain delete). The cost is bounded on
#: the receipts side instead: one pass over the table per 200 words
#: (`jarvis_receipts.purge_many`).


def _forget_tool_results(cids) -> None:
    """Drop what tools found in these chats (jarvis_agent keeps it in memory for
    follow-up questions): a deleted chat must not keep it (2026-12-05). Only an
    agent already loaded can be holding any. Never raises."""
    agent = sys.modules.get("jarvis_agent")
    if agent is None:
        return
    for cid in cids:
        try:
            agent.forget_seen(cid)
        except Exception:                                  # noqa: BLE001
            pass


def _purge_receipts(words) -> None:
    """Scrub conversation words out of receipts, best effort, never raises.

    ONE pass for the whole list when the receipts module has `purge_many`
    (2026-10-28): a retention sweep can hand this hundreds of words, and the
    old per-word loop re-read every receipt for each one. The per-word loop
    stays as the fallback for a receipts module older than that function."""
    words = [str(w) for w in (words or []) if str(w or "").strip()]
    if not words:
        return
    try:
        import jarvis_receipts
    except Exception:
        return
    many = getattr(jarvis_receipts, "purge_many", None)
    if callable(many):
        try:
            many(words)
            return
        except Exception:
            pass
    for word in words:
        try:
            jarvis_receipts.purge_words(word)
        except Exception:
            continue
VOICE_WINDOW = 600          # a transcript counts as voice for 10 minutes
LIVE_MAX = 200              # the live-turn registry holds this many turns
#: The most user turns of one continued chat put back in the registry from
#: its own record (see ChatLog._rehydrate). More than the apps ever re-send.
REHYDRATE_MAX = 60
TITLE_CHARS = 80
#: temporary-chat.patch looks for this before it hands this module a
#: temporary chat: a jarvis_chat_log.py without it would keep one.
TEMPORARY_CHAT = True
TEMPORARY_WHY = "a temporary chat is never kept"
#: Atlas Live's side talk (the owner's answer of 2026-09-28): a remark the
#: model called "not for me" (jarvis_agent's `side_talk`) is not kept in chat
#: history at all - neither the owner's words nor the marker. It goes in the
#: live-turn registry (a hash, in memory) as "temporary", like a temporary
#: chat's turn, so if an app ever re-sent it, automatic learning would make
#: it a card, never a saved fact. jarvis_live.was_side_talk skips it anyway.
SIDE_TALK_WHY = "a side remark in Atlas Live is never kept"
#: A deleted chat stays deleted (2027-01-02): a window or a phone that still
#: has it open sends the same id with its next question, and that used to put
#: the chat back in History.
DELETED_WHY = "that chat was deleted, so nothing more is kept under it"
#: How long a deleted chat's id is remembered. Only the random id, no words.
_GONE_DAYS = 90
LIST_DEFAULT, LIST_MAX = 30, 100
_CID = re.compile(r"[A-Za-z0-9_-]{8,64}")   # used with fullmatch: no trailing newline
_SWEEP_EVERY = 86400
_VACUUM_EVERY = 3600
_CHECK = b"jarvis chat history"
#: The associated data of the `meta` row `k='check'` - the proof that a key
#: opens this history. One statement of it, so `_cipher_locked` and
#: `verify_key_opens_db` cannot drift.
_CHECK_AAD = b"check"

CARD_TEXT = "\n".join([
    "Turn chat history back on?",
    "",
    "Atlas will keep your chats, including voice, on this PC, encrypted. "
    "Nothing leaves this PC.",
    "",
    "If you say no: chat history stays off.",
])

OFF_TEXT = ("Chat history is off. Nothing new is kept. What is already kept "
            "stays until you delete it.")


class KeyUnavailable(Exception):
    """The key could not be had. The message is plain words for the owner and
    never holds the key."""


class KeepDaysFailed(Exception):
    """A change of the retention window that did not fully happen.

    `deleted` is how many conversations the sweep removed before it failed (0
    when the sweep itself failed - its deletes are one transaction, so a
    failure rolls them back), and `saved` says whether the new window reached
    the settings file. The message is plain words for the owner, and it never
    says "could not save the setting" about a window that WAS saved (data-
    integrity audit F5, 2026-10-28)."""

    def __init__(self, message: str, *, deleted: int = 0, saved: bool = False):
        super().__init__(message)
        self.deleted = int(deleted)
        self.saved = bool(saved)


# ------------------------------------------------------------------ the key

class CredentialKey:
    """The key in Windows Credential Manager, through
    jarvis_token_store.WindowsStore (reused, not copied).

    A key provider is any callable that returns the 32-byte key or raises
    KeyUnavailable; tests pass their own. (A later Docker option will need a
    provider that reads a secret file - not built.)
    """

    def __init__(self, target: str = KEY_TARGET, store_factory: Optional[Callable] = None):
        self.target = target
        self._factory = store_factory

    def _store(self):
        if self._factory is not None:
            return self._factory()
        try:
            import jarvis_token_store as ts
        except Exception:
            raise KeyUnavailable("jarvis_token_store.py is not installed, so the key "
                                 "cannot be kept in Credential Manager") from None
        try:
            return ts.WindowsStore(target=self.target)
        except ts.Unavailable:
            raise KeyUnavailable("there is no Windows Credential Manager on this "
                                 "system to keep the key in") from None
        except Exception as exc:
            raise KeyUnavailable(f"Credential Manager could not be opened "
                                 f"({type(exc).__name__})") from None

    def __call__(self) -> bytes:
        """The key, MADE when Credential Manager holds no entry.

        This is the raw store-level mint, kept because a provider is "any
        callable that returns the key". Production code does not call it
        directly: `get_or_create_key()` is the guarded API, and it refuses to
        make one unless the chat history at that path is brand-new and empty
        (data-integrity audit F1, 2026-10-28). A caller that must only report
        what exists asks `get_existing_key()`."""
        store = self._store()
        try:
            text = store.read()
            if text is None:
                made = base64.b64encode(secrets.token_bytes(32)).decode("ascii")
                store.write(made)
                text = store.read()
                if text != made:
                    raise KeyUnavailable("a new key was saved in Credential Manager "
                                         "but could not be read back")
            key = base64.b64decode(text, validate=True)
        except KeyUnavailable:
            raise
        except Exception as exc:
            # StoreError carries a Windows error number only; anything else is
            # named by type, never by message, so no key text can reach a log.
            why = str(exc) if type(exc).__name__ == "StoreError" else type(exc).__name__
            raise KeyUnavailable(f"Credential Manager could not be used for the "
                                 f"chat history key ({why})") from None
        if len(key) != 32:
            raise KeyUnavailable("the chat history key in Credential Manager is not "
                                 "a 32-byte key")
        return key

    def get_existing(self) -> Optional[bytes]:
        """The key ALREADY on this PC, or None when there is none - and this
        NEVER makes one.

        `__call__` above mints a fresh key when Credential Manager holds no
        entry, which is right for a brand-new history and wrong for anything
        that only reports what exists. `jarvis_backup.py` used to call it, so a
        backup taken on a PC whose key was gone made a NEW key, embedded it, and
        said the archive carried the chat history: an archive nothing could
        open. The data-integrity audit (F1, 2026-10-28) is why this exists; a
        backup must never be the thing that makes a key.

        None for "no entry". Raises KeyUnavailable for "Credential Manager
        could not be used", so the caller can tell the two apart."""
        store = self._store()
        try:
            text = store.read()
            if text is None:
                return None
            key = base64.b64decode(text, validate=True)
        except Exception as exc:
            # Same rule as __call__: StoreError's Windows number is kept, and
            # anything else is named by type, never by message, so no key text
            # can reach a log.
            why = str(exc) if type(exc).__name__ == "StoreError" else type(exc).__name__
            raise KeyUnavailable(f"Credential Manager could not be used for the "
                                 f"chat history key ({why})") from None
        if len(key) != 32:
            raise KeyUnavailable("the chat history key in Credential Manager is not "
                                 "a 32-byte key")
        return key


def _history_is_new_or_empty(db_path) -> bool:
    """True only for a chat history that holds nothing yet.

    "Brand-new" means the file is not there, and "empty" means it has no row in
    any of its three tables - no `check` row (never sealed), no conversation and
    no turn. Anything this PC cannot read is NOT new: the answer is False, so
    the caller refuses rather than making a key over data it could not see.

    This is what `get_or_create_key()` guards the mint with (data-integrity
    audit F1, 2026-10-28). It opens the file read-only and closes it at once."""
    path = Path(db_path)
    if not path.is_file():
        return True
    try:
        if path.stat().st_size == 0:
            return True
        conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            for table in ("meta", "conversations", "turns"):
                try:
                    row = conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
                except sqlite3.Error:
                    continue        # no such table: nothing kept in it
                if row is not None:
                    return False
        finally:
            conn.close()
        return True
    except Exception:
        return False


def get_existing_key(target: str = KEY_TARGET, store_factory: Optional[Callable] = None
                     ) -> Optional[bytes]:
    """The chat-history key already on this PC (32 bytes), or None.

    READ-ONLY: it never makes a key, and never raises - a missing entry, no
    Credential Manager and a damaged entry all answer None. This is the half a
    backup and a restore ask for, because neither may ever be the thing that
    creates a key for history it did not make (data-integrity audit F1,
    2026-10-28). The other half is `verify_key_opens_db` below, which PROVES a
    key opens a particular history."""
    try:
        return CredentialKey(target, store_factory).get_existing()
    except Exception:
        return None


def get_or_create_key(db_path, target: str = KEY_TARGET,
                      store_factory: Optional[Callable] = None) -> bytes:
    """The chat-history key, MAKING one only when `db_path` holds no history.

    The rule the data-integrity audit's F1 asks for, in one place: a key may be
    minted while a history is being started, and never over a history that
    already exists. An existing history whose key is gone is a history that
    cannot be read; making a fresh key would silently replace the only thing
    that could ever open it, so this raises `KeyUnavailable` and writes
    nothing.

    `db_path` is required on purpose: there is no call that mints without
    naming the history it is for."""
    if not _history_is_new_or_empty(db_path):
        raise KeyUnavailable(
            "there is no chat history key on this PC, and the chat history already "
            "kept here cannot be opened without it - so nothing was made and nothing "
            "is written. Keep the chat-history key from the PC that made this history, "
            f"or delete {db_path} to start an empty one.")
    return CredentialKey(target, store_factory)()


def verify_key_opens_db(db_path, key_bytes) -> bool:
    """True only when `key` really opens the chat history at `db_path`.

    The proof is the one this module already keeps: the `meta` row `k='check'`,
    sealed with the key under the AAD `b"check"`. It is read and nothing is
    created: False for a missing file, a missing row, a damaged file, a key of
    the wrong length or one that does not decrypt. Never raises.

    READ-ONLY FIRST: `mode=ro` with the path as a URI (percent-encoded, which is
    what SQLite's URI form wants - the folder can have a space in it), so not
    even a `-wal` file is made beside a database nobody is using. A LIVE
    database another connection has open in WAL mode cannot always be opened
    that way (SQLite needs the `-shm` file), so that one failure falls back to a
    normal connection with `PRAGMA query_only = 1` - still a SELECT of one row,
    and a connection the caller closes at once."""
    if not isinstance(key_bytes, (bytes, bytearray)) or len(key_bytes) != 32:
        return False
    path = Path(db_path)
    if not path.is_file() or AESGCM is None:
        return False
    row = None
    for open_it in (lambda: sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True),
                    lambda: sqlite3.connect(str(path), timeout=5.0)):
        conn = None
        try:
            conn = open_it()
            conn.execute("PRAGMA query_only = 1")
            row = conn.execute("SELECT v FROM meta WHERE k='check'").fetchone()
            break
        except Exception:
            row = None
            continue
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    if row is None or row[0] is None:
        return False
    try:
        return ChatLog._open(AESGCM(bytes(key_bytes)), row[0], _CHECK_AAD) == _CHECK
    except Exception:
        return False


def read_store(db_path, ask):
    """`ask(conn)` over a store opened read-only, as `verify_key_opens_db` opens
    one; raises what the last attempt raised. For the other sealed stores (the
    review decks, the medical record), 2027-01-01."""
    path = Path(db_path)
    try:
        conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            return ask(conn)
        finally:
            conn.close()
    except sqlite3.OperationalError:
        # A live write-ahead file cannot always be read that way.
        conn = sqlite3.connect(str(path), timeout=5.0)
        try:
            conn.execute("PRAGMA query_only = 1")
            return ask(conn)
        finally:
            conn.close()


def store_rows(conn) -> dict:
    """{table: True when it holds a row}, for every table in the file."""
    names = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    return {n: conn.execute('SELECT 1 FROM "%s" LIMIT 1' % n.replace('"', '""')).fetchone()
            is not None for n in names}


def restart_check(conn, meta: str, others, key: str, blob: bytes, old=()) -> bool:
    """Put a new check row in a sealed store that holds nothing any more, and
    drop the old ones, which no key may open. False, with nothing changed, when
    any table but `others` (and `meta` itself) holds a row. `conn` must not be
    inside a transaction. The names are the caller's own constants."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        rows = store_rows(conn)
        if any(v for n, v in rows.items() if n != meta and n not in others):
            conn.execute("ROLLBACK")
            return False
        for k in (key, *old):
            conn.execute(f"DELETE FROM {meta} WHERE k=?", (k,))
        conn.execute(f"INSERT INTO {meta} (k, v) VALUES (?, ?)", (key, blob))
        conn.execute("COMMIT")
        return True
    except Exception:
        conn.execute("ROLLBACK")
        raise


def store_key(target: str, needs_key: bool, what: str) -> bytes:
    """The key of another sealed store, MADE only when `needs_key` is False:
    nothing sealed is in the store yet. The chat history's own rule
    (`get_or_create_key`), for the stores that share this helper: a fresh key
    over sealed data opens nothing and hides that the right one is gone.
    `what` is plain words for what the store holds."""
    existing = CredentialKey(target).get_existing()
    if existing is not None:
        return existing
    if needs_key:
        raise KeyUnavailable(
            f"the key for {what} is not on this PC any more, and {what} already kept "
            "here cannot be opened without it, so no new key was made. "
            "An older backup may hold the right key: restore one in Settings, Backups, "
            "on the PC")
    return CredentialKey(target)()


def _history_key_provider(db_path) -> Callable[[], bytes]:
    """The production key provider for one chat history: never mints over data.

    `get_existing_key()` first; a key is made only when the history at
    `db_path` is brand-new and empty (`get_or_create_key`). A history whose key
    is gone therefore fails closed with plain words instead of being given a
    key that opens nothing (data-integrity audit F1, 2026-10-28)."""
    def provide() -> bytes:
        existing = get_existing_key()
        if existing is not None:
            return existing
        return get_or_create_key(db_path)
    return provide


def _config_dir() -> Path:
    """The same folder jarvis_voices._config_dir() uses (not imported from
    there: that module loads the voice engines)."""
    if fw is not None and getattr(fw, "CONFIG_DIR", None):
        return Path(fw.CONFIG_DIR)
    return Path(os.environ.get("OPENJARVIS_CONFIG_DIR")
                or os.environ.get("JARVIS_CONFIG_DIR")
                or (Path.home() / ".openjarvis"))


def _cfg(key: str, default):
    """One number from jarvis-framework.toml's [chat] table, or `default`.

    The same shape jarvis_jobs._cfg uses: no framework module - the test
    suites run this file without one - or a settings file that will not read,
    gives the default rather than an exception. Every number read this way is
    a window the module has always had; the key only lets a settings writer
    change it later."""
    try:
        return fw.load_framework().get("chat", {}).get(key, default)
    except Exception:
        return default


def _int_cfg(key: str, default: int, lo: int, hi: int) -> int:
    """One whole number from the settings file, inside lo..hi, else `default`.

    The shape jarvis_big_model._int_cfg uses: a typo, a value of the wrong
    kind or one outside the range is the default, never a crash and never a
    window of the wrong length."""
    try:
        v = int(_cfg(key, default))
    except (TypeError, ValueError):
        return default
    return v if lo <= v <= hi else default


# ----------------------------------------------------------- reading a turn

#: The field a file the owner ATTACHED rides in (docs/JARVIS-API.md section
#: 163.1: a sibling of `content`, on the newest user message, whose `data` is
#: the file's bytes in base64). It is named here, in the module that keeps
#: history, because THIS is where the promise "an attached file's words are
#: never written down" has to be true rather than assumed: no matter what a
#: caller passes to record_turn, the field is gone before this module reads a
#: message. jarvis_backup.py asks for the same names (its backup boundary).
ATTACHMENT_FIELDS = ("attachment",)


def strip_attachment_fields(messages):
    """`messages` with every attachment field taken off every message.

    A COPY, never the caller's list or dicts, and `data` is never read, decoded
    or copied: this function looks only at which keys are present. An
    attachment's `content` sibling (the owner's own typed words) is untouched,
    so the turn is still recorded exactly as it was said - what is left out is
    only the file, which the feature keeps nowhere (docs/JARVIS-API.md section
    163.5).

    Non-list input and non-dict entries come back as they were: this is a
    removal of one known field, not a validator.
    """
    if not isinstance(messages, list):
        return messages
    out = []
    for m in messages:
        if isinstance(m, dict) and any(k in m for k in ATTACHMENT_FIELDS):
            m = {k: v for k, v in m.items() if k not in ATTACHMENT_FIELDS}
        out.append(m)
    return out


def _text_of(content):
    """(words, has_picture) of one message's content."""
    if isinstance(content, str):
        return content, False
    if isinstance(content, list):
        words, picture = [], False
        for part in content:
            if not isinstance(part, dict):
                continue
            kind = part.get("type")
            if kind == "text" and isinstance(part.get("text"), str):
                words.append(part["text"])
            elif kind in ("image_url", "image", "input_image") or "image_url" in part:
                picture = True
        return "\n".join(w for w in words if w), picture
    return "", False


def _live_user_messages(messages) -> list:
    """The user message(s) this request is really asking, oldest first.

    The newest user message only - everything before it is history the app
    re-sent. One exception: the phone sends shared text as its own message,
    `provenance: "shared"`, IMMEDIATELY before the owner's typed message in
    the same request (docs/JARVIS-API.md section 18). That one is live too,
    so it is kept with it. On the next request an answer sits between them,
    so it is never picked up twice."""
    if not isinstance(messages, list):
        return []
    at = None
    for i in range(len(messages) - 1, -1, -1):
        m = messages[i]
        if isinstance(m, dict) and m.get("role") == "user":
            at = i
            break
    if at is None:
        return []
    out = [messages[at]]
    if at > 0:
        prev = messages[at - 1]
        if (isinstance(prev, dict) and prev.get("role") == "user"
                and prev.get("provenance") == "shared"
                and messages[at].get("provenance") != "shared"):
            out.insert(0, prev)
    return out


def _earlier_user_messages(messages) -> Optional[int]:
    """How many turns come before the live message(s) in a request: the
    user messages with words or a picture, the way record_turn counts them -
    or 1 when there are none of those but an answer or tool turn is there
    (something earlier happened). None when `messages` is not a list, so it
    cannot be counted."""
    if not isinstance(messages, list):
        return None
    live = _live_user_messages(messages)
    start = len(messages)
    if live:
        start = next(i for i, m in enumerate(messages) if m is live[0])
    users, other = 0, False
    for m in messages[:start]:
        if not isinstance(m, dict):
            continue
        if m.get("role") == "user":
            text, picture = _text_of(m.get("content"))
            if text.strip() or picture:
                users += 1
        elif m.get("role") in ("assistant", "tool"):
            other = True
    return users if users or not other else 1


#: Said under an opened conversation that cannot be continued, by kind. The
#: apps show it where "Continue this chat" would be (both apps, the same
#: words; tools/gen_history_kinds.py copies them into the contract file).
CONTINUE_WHY = {
    "support": "A customer-support record can't be continued: it is the company's words "
               "and what was sent in your name, kept as your record.",
    "chatbot": "A chat with another AI can't be continued here: its replies are outside "
               "text, not a conversation with Atlas.",
    "compare": "A comparison can't be continued here: its replies are outside text, not a "
               "conversation with Atlas.",
}


#: Said, in place of the button, under an opened "A difficult moment" chat
#: (the second chat audit, 2026-09-28: "gate on crisis chats"). A crisis turn
#: is never learned from or counted, and the PC puts no such chat's words back
#: in its registry (ChatLog._rehydrate); carrying it on would re-send those
#: words to the model, so the apps offer a fresh start instead. Sent by the PC
#: as `continue_why`, so it is not in the shared per-kind contract.
CRISIS_CONTINUE_WHY = ("This chat is kept as your own record. It is not carried on - start a "
                       "new chat any time, and nothing from that moment is read again.")


# ------------------------------------------------------------ Fork from here
#
# "Fork from here" (owner, 2026-09-30; docs/CHAT-TAGS-DESIGN.md section 8 and
# its frozen "Fork contract"; docs/JARVIS-API.md section 110): copies the first
# turns of a kept chat, up to and including the message the owner chose, into a
# NEW conversation titled "Fork of <title>". No tree, no table, no card (the
# owner's own kept words never leave the PC).
#: What the fork's title starts with (shared word, both apps).
FORK_PREFIX = "Fork of "
#: Said in place of the button under a chat of a kind that is not the owner's
#: own conversation with Atlas (a support record, a chat with another AI, a
#: comparison), and in the not_forkable answer.
FORK_WHY_KIND = ("A customer-support record, a chat with another AI and a comparison can't "
                 "be forked: they hold another side's words, kept as your record.")
#: Said for a chat titled "A difficult moment". It is never carried on or
#: copied: nothing from that moment is read again.
FORK_WHY_CRISIS = ("This chat is kept as your own record. It can't be forked - start a new "
                   "chat any time, and nothing from that moment is read again.")
FORK_MESSAGES = {
    "bad_request": "Choose a message in this chat to fork from.",
    "bad_upto": "That message is not in this chat, so it was not forked.",
    "not_found": "That chat is not kept any more, so it was not forked.",
}


# ------------------------------------------------------------ New section here
#
# "New section here" (owner, 2026-09-30; docs/OVERNIGHT-TAGS-DESIGN.md
# section 5, JARVIS-API section 106): a divider the owner puts above one of
# their messages in a long chat. VIEW-ONLY (owner, 2026-09-30: "only a
# divider"): Atlas still reads the whole chat the same way, nothing here
# reaches a model, the learner, memory or a search index. The marker is a turn
# number kept in the `marks` table, sealed with the turns' own key
# (AAD = id|"marks"), so a copy of the file shows how many chats have markers
# but not which turns. No card: the owner's own layout of a chat already kept.
MARK_MAX = 20                # markers in one chat
MARK_MIN_TURNS = 10          # offered once a chat has this many turns
MARK_WHY_KIND = ("A customer-support record, a chat with another AI and a comparison can't "
                 "have section breaks: they hold another side's words, kept as your record.")
MARK_WHY_CRISIS = ("This chat is kept as your own record. It can't have section breaks - "
                   "start a new chat any time, and nothing from that moment is read again.")
MARK_WHY_SHORT = "Section breaks are offered once a chat has 10 or more messages."
MARK_MESSAGES = {
    "bad_request": "Choose one of your messages in this chat.",
    "not_found": "That chat is not kept any more, so no section break was saved.",
    "too_many_marks": "You can have at most 20 section breaks in one chat.",
}


# ------------------------------------------------------------ chat tags
#
# "Chat tags and sections in History" (owner, 2026-09-30; docs/CHAT-TAGS-DESIGN.md,
# JARVIS-API section 99). Tag NAMES are the owner's words, so the whole registry
# is one sealed value in `meta` (key "tags"); a chat carries only an opaque
# `tag_id` number in a plain column. Nothing here is ever an index, a fact, or
# read by the learner or a model.

TAG_MAX = 12
TAG_NAME_MAX = 24
TAG_COLOURS = 8
TAG_ICONS = ("briefcase", "book", "home", "folder", "lightbulb", "star", "flag",
             "wrench", "leaf", "music")
#: The starter tags, written the first time the registry is read (ids 1-5).
TAG_STARTERS = (("Work", 0, "briefcase"), ("Learning", 1, "book"), ("Personal", 2, "home"),
                ("Projects", 3, "folder"), ("Ideas", 4, "lightbulb"))
_TAGS_KEY = "tags"
_TAGS_AAD = b"meta|tags"

# ------------------------------------------------------- pinned chats
#
# "Pinnable chats" (owner, 2026-10-27; JARVIS-API section 18.3). A pinned chat
# sits at the top of the History sidebar, above every tag's group, and stays
# pinned across a restart because the flag is a column in this same encrypted
# history file - not a list in either app. It is metadata only: no text is
# written by the pin, no approval card is raised, and the phone and the PC read
# the same `pinned` field back from GET /api/history, so the two agree.
#
# TWO columns, not one: `pinned` is the yes/no, and `pinned_at` is WHEN it was
# pinned, so the Pinned group has a stable order of its own (`pinned_at DESC,
# updated DESC` - the newest pin first, a chat pinned before another never
# jumping above it because a message arrived). Pinning a chat that is already
# pinned keeps the first `pinned_at`: pinning twice is pinning once.
_PIN_MESSAGES = {
    "bad_request": "A pin needs one chat's id and pinned set to true or false.",
    "not_found": "That chat is gone - it may have been deleted.",
    "locked": 'Hidden while App lock or "Hide memory lists and chat history" is on.',
}


def _pin_fail(code: str) -> dict:
    """{"ok": false, "error", "message"} for POST /api/history/pin."""
    return {"ok": False, "error": code, "message": _PIN_MESSAGES[code]}


#: The longest id the pin route will even look at. A real conversation id is 32
#: characters; the cap only stops a request from carrying a novel to SQLite.
_PIN_ID_MAX = 128

# ------------------------------------------------------- archived chats
#
# "Archive a chat" (the owner, 2026-10-29: "make sure i can archive and delete
# chats (with a confirm step)"; JARVIS-API section 18.3). Archiving puts a chat
# away WITHOUT deleting it: one plain `archived_at` column in this same
# encrypted history file - NULL while the chat is in the list, the moment it
# was put away once it is. Nothing about the words is stored in it, so nothing
# is sealed any differently and nothing is sent anywhere.
#
# It is REVERSIBLE: Unarchive is the same route with `archived: false`. That is
# why it raises no approval card and needs no confirm step - it is the owner's
# own tidying, the same class of change as pinning or filing a chat under a
# tag. Delete keeps its confirm; putting a chat away can always be undone.
_ARCHIVE_MESSAGES = {
    "bad_request": 'An archive needs one chat id and "archived" set to true or false.',
    "not_found": "No such conversation - it may already have been deleted.",
    "locked": 'Hidden while App lock or "Hide memory lists and chat history" is on.',
}


def _archive_fail(code: str) -> dict:
    """{"ok": false, "error", "message"} for POST /api/history/archive - the
    same classified-refusal shape the pin route answers with."""
    return {"ok": False, "error": code, "message": _ARCHIVE_MESSAGES[code]}


#: The longest id the archive route will even look at. A real conversation id
#: is 32 characters; the cap only stops a request from carrying a novel to
#: SQLite, the same cap the pin route uses.
_ARCHIVE_ID_MAX = 128


# ------------------------------------------------------- pinned messages
#
# "Pinned messages" (the owner, 2026-12-15: "Can atlas pin messages within a
# conversation? And have a list of pinned messages I can view that puts all of
# the pinned messages from a variety of conversations?"; JARVIS-API section
# 18.8). NOT the same thing as a pinned CHAT above: that is one flag on a whole
# conversation; this is one message inside one, and the list gathers them from
# every chat.
#
# WHERE: a `message_pins` table in this same encrypted history file, keyed by
# (conversation id, turn number). The PC holds it - not either app - so a pin
# made on the phone is the same pin on the PC and the other way round.
#
# WHAT IS KEPT: the reference (chat id + turn number), who said it (role), when
# it was pinned, and a SHORT copy of the words (MESSAGE_PIN_WORDS characters,
# sealed exactly as a turn is, AAD "<id>|pin:<idx>") so the list can be drawn
# without opening every chat. The chat's title is read at list time, never
# copied, so a renamed chat shows its new name.
#
# WHEN A CHAT GOES, ITS PINS GO WITH IT (`_drop`, the one place every delete
# path ends: Delete, keep_days, Forget a time frame; while a deleted chat waits
# in Recently deleted its pins wait with it, `_BIN_TABLES`). Chosen over a "chat
# deleted" row because the pin's words are a copy of that chat's words, and a
# deleted chat must not leave its words behind in a list.
#
# NO APPROVAL CARD: a pin is the owner's own bookmark, undone in one tap, and
# changes nothing Atlas reads, learns or does - the same class of change as
# pinning a whole chat (`/api/history/pin`) or a section break (`/mark`).
MESSAGE_PIN_MAX = 200        # pins in the whole list; past it, pinning refuses
MESSAGE_PIN_WORDS = 300      # characters of a message the list keeps
#: How much of a message's words an app sends to find it ("pin this answer on
#: screen", where the app knows the words but not the PC's turn number). Both
#: sides compare only this many characters of the words with whitespace
#: squeezed, so a long answer is found without sending all of it.
MESSAGE_PIN_MATCH = 2000
MESSAGE_PINS_PATH = "/api/history/message-pins"
MESSAGE_PIN_PATH = "/api/history/message-pin"
_MESSAGE_PIN_ROLES = ("user", "assistant", "support", "chatbot")
_MESSAGE_PIN_MESSAGES = {
    "bad_request": ('A message pin needs one chat id, "pinned" set to true or false, '
                    'and the message: its number ("idx") or its words ("text").'),
    "not_found": "That chat is gone - it may have been deleted.",
    "not_kept": ("That message is not kept in your PC's History, so it cannot be "
                 "pinned. A cloud answer, a temporary chat, or a message sent while "
                 "chat history was off is not kept."),
    "full": f"You can pin up to {MESSAGE_PIN_MAX} messages. Unpin one to make room.",
    "locked": 'Hidden while App lock or "Hide memory lists and chat history" is on.',
    "unavailable": "The chat history could not be opened, so nothing was pinned.",
}


def _message_pin_fail(code: str, message: str = "") -> dict:
    """{"ok": false, "error", "message"} for POST /api/history/message-pin."""
    return {"ok": False, "error": code, "message": message or _MESSAGE_PIN_MESSAGES[code]}


def _pin_words(text: str) -> str:
    """Whitespace squeezed to single spaces, ends trimmed: the form a pin's
    words are kept, shown and matched in. The phone's ChatPins.normalise and
    the desktop's pinWords do the same, so the three agree on "same words"."""
    return " ".join(str(text or "").split())


def _pin_snippet(text: str) -> str:
    """The short copy the list keeps: MESSAGE_PIN_WORDS characters, "…" when cut."""
    words = _pin_words(text)
    if len(words) <= MESSAGE_PIN_WORDS:
        return words
    return words[:MESSAGE_PIN_WORDS].rstrip() + "\u2026"


def _pin_match(text: str) -> str:
    """A short fingerprint of a message's words, so an app can tell "this
    answer on my screen is pinned" without the PC sending the whole message:
    16 hex characters of SHA-256 over the first MESSAGE_PIN_MATCH characters
    of the words with their spaces squeezed - the same words `_find_turn`
    compares. Not a secret and not a key: it names one message to the app
    that already shows it."""
    return hashlib.sha256(_pin_words(text)[:MESSAGE_PIN_MATCH].encode("utf-8")).hexdigest()[:16]


# ------------------------------------------------------- renaming a chat
#
# "Rename a chat" (the owner, 2026-12-12: "dozens upon dozens of conversations"
# whose titles are only the first words said). A new title is the owner's own
# words for a chat that is already kept: it is sealed exactly as the first title
# was (AAD id|"title"), nothing is sent anywhere and no approval card is raised -
# the same class of change as a pin, a tag or Archive, and renaming again puts
# the old name back. Two refusals keep a safety mark meaningful: a chat titled
# "A difficult moment" keeps that title (it is what keeps it out of Continue and
# out of the overnight tagger), and no chat may be renamed TO it.
_RENAME_MESSAGES = {
    "bad_request": "A rename needs one chat's id and a new title.",
    "bad_title": "A title is 1 to 80 characters on one line.",
    "not_found": "That chat is gone - it may have been deleted.",
    "crisis": "This chat keeps its title, \"A difficult moment\", so none of its "
              "words are shown in the list.",
    "reserved": "That title is kept for chats that held a difficult moment. Pick "
                "another name.",
    "locked": 'Hidden while App lock or "Hide memory lists and chat history" is on.',
    "unavailable": "The chat history could not be opened, so the chat was not renamed.",
}


# Merging chats (2026-12-12, the owner: "consolidate or merge them ... so they
# don't pile up but don't get erased accidentally or important details lost").
# A merge COPIES every message of two or more chats into ONE new chat and puts
# the originals in Archived - it deletes nothing, so nothing can be lost, and
# "Undo merge" removes the copy and brings the originals back.
MERGE_MAX = 20
MERGE_PREFIX = "Merged: "

# ------------------------------------------- Branch chats (2026-12-22)
#
# "Branch" copies PICKED exchanges of a kept chat into a new chat (normal), or
# hands them to the app for an incognito or a cloud chat. "Merge back" appends
# a branch's NEW messages to the chat it came from. JARVIS-API section 18.12.
BRANCH_PREFIX = "Branch of "
BRANCH_MODES = ("normal", "incognito", "cloud")
#: Most exchanges one branch may carry, and the longest text a cloud branch
#: may put in one message.
BRANCH_PICK_MAX = 200
CLOUD_BRANCH_CHARS = 12000
#: The line between the owner's question and the copied context. Merging a
#: cloud branch back keeps only what is above it, so nothing is doubled.
CLOUD_BRANCH_MARK = "--- From an earlier chat ---"
SUMMARY_QUESTION = "Summary of a side chat"

_BRANCH_MESSAGES = {
    "bad_request": "Choose the messages to branch from.",
    "not_found": "That chat is not kept any more.",
    "bad_question": "Type the question for the cloud first.",
    "too_long": "That is too much to send in one message. Pick fewer messages.",
    "read_outside": "Some of those messages read outside text (a web page, email or "
                    "file), so nothing from them goes to the cloud. An incognito or "
                    "normal branch still works.",
    "private": "Some of those messages look private (or hold a password or key), so "
               "they stay on this PC. Untick them to branch to the cloud.",
    "money": "That chat added up bank spending, so it does not go to the cloud.",
    "unavailable": "The PC could not check or open those messages, so nothing was done.",
    "not_branch": "This chat is not a branch, so there is nothing to merge back.",
    "nothing_new": "This branch has no new messages to merge back.",
    "source_gone": "The chat this was branched from is not kept any more.",
    "no_summary": "The AI model on this PC did not write a summary, so nothing was "
                  "merged. You can merge the messages instead.",
    "not_merged_back": "There is no merge-back to undo on this chat.",
    "changed": "This chat has new messages since the merge, so it cannot be undone "
               "without losing them.",
    "locked": "Show your chats first.",
}


def _branch_fail(code: str, **more) -> dict:
    return dict({"ok": False, "error": code,
                 "message": _BRANCH_MESSAGES.get(code, _BRANCH_MESSAGES["unavailable"])},
                **more)


def _cloud_blocked(text: str) -> bool:
    """True when this text must not leave the PC, by the router's own two
    checks. No router to ask counts as True (fail closed)."""
    try:
        import jarvis_router
        return bool(jarvis_router.is_private(text)
                    or jarvis_router.looks_like_a_secret(text))
    except Exception:                                    # noqa: BLE001
        return True


def _exchanges(rows_roles: list, picks) -> Optional[list]:
    """The picked turn numbers, widened to whole exchanges: the owner's message
    and the answer to it go together (a chat cannot be carried on from half of
    one). `rows_roles`: [(idx, role)] in order. None when a pick is not a turn."""
    have = dict(rows_roles)
    out: set = set()
    order = [i for i, _ in rows_roles]
    for p in picks:
        if p not in have:
            return None
        at = order.index(p)
        if have[p] != "user":
            out.add(p)
            if at and have[order[at - 1]] == "user":
                out.add(order[at - 1])
        else:
            out.add(p)
            if at + 1 < len(order) and have[order[at + 1]] == "assistant":
                out.add(order[at + 1])
    return sorted(out)
_MERGE_MESSAGES = {
    "bad_request": "A merge needs two to 20 different chats.",
    "bad_title": "A title is 1 to 80 characters on one line.",
    "not_found": "One of those chats is gone - it may have been deleted.",
    "not_mergeable": "Only your own chats and Live sessions can be merged. A customer-support "
                     "record, a chat with another AI, a comparison and a chat kept as \"A "
                     "difficult moment\" stay as they are.",
    "locked": 'Hidden while App lock or "Hide memory lists and chat history" is on.',
    "unavailable": "The chat history could not be opened, so nothing was merged.",
    "not_merged": "That chat was not made by a merge, so there is nothing to undo.",
    "changed": "That merged chat has new messages since it was made, so it was not undone - "
               "undoing it now would lose them. The original chats are under Archived.",
}


_RESTORE_MESSAGES = {
    "bad_request": 'Send exactly {"id": "<conversation id>"}.',
    "not_found": "That chat is no longer in Recently deleted - its time to undo is up, "
                 "so it is gone for good.",
    "clash": "A chat with that id is already in your list, so nothing was changed.",
    "locked": 'Hidden while App lock or "Hide memory lists and chat history" is on.',
    "unavailable": "The chat history could not be read, so Recently deleted cannot be shown.",
}


def _restore_fail(code: str) -> dict:
    return {"ok": False, "error": code, "message": _RESTORE_MESSAGES[code]}


def undo_setting_words(minutes: int) -> str:
    """Said after the undo window was changed."""
    if minutes <= 0:
        return "Deleting a chat is now final at once - there is no Recently deleted."
    span = "an hour" if minutes == 60 else f"{minutes} minutes"
    return f"A deleted chat now waits in Recently deleted for {span}, so you can bring it back."


def undo_words(minutes: int) -> str:
    """How long a deleted chat can be brought back, in plain words."""
    if minutes <= 0:
        return "This cannot be undone."
    span = "an hour" if minutes == 60 else f"{minutes} minutes"
    return (f"For {span} you can bring it back from Recently deleted. After that it is gone "
            f"for good and cannot be undone.")


def _bin_timer(log, seconds: float) -> None:
    """Purge the bin once a held chat's window is up, even if nothing reads
    the history before then. Best effort: every read purges too."""
    try:
        t = threading.Timer(seconds, lambda: log.purge_bin())
        t.daemon = True
        t.start()
    except Exception:                       # noqa: BLE001 - the next read purges
        pass


def _merge_fail(code: str, message: str = "") -> dict:
    return {"ok": False, "error": code, "message": message or _MERGE_MESSAGES[code]}


def _rename_fail(code: str, message: str = "") -> dict:
    """{"ok": false, "error", "message"} for POST /api/conversations/rename."""
    return {"ok": False, "error": code, "message": message or _RENAME_MESSAGES[code]}


def clean_title(v) -> Optional[str]:
    """A new chat title, tidied, or None when it cannot be one: a string with a
    visible character, on one line, at most TITLE_CHARS long once runs of spaces
    are folded. Quotes around the whole title (said as "call it 'Boiler'") are
    taken off."""
    if not isinstance(v, str):
        return None
    if "\n" in v or "\r" in v:
        return None
    t = " ".join(v.split())
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'\u201c\u201d\u2018\u2019":
        t = t[1:-1].strip()
    if len(t) >= 2 and t[0] in "\u201c\u2018" and t[-1] in "\u201d\u2019":
        t = t[1:-1].strip()
    if not t or len(t) > TITLE_CHARS or not _has_visible_char(t):
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in t):
        return None
    return t


def _private_view() -> dict:
    """App lock / "Hide memory lists and chat history", as `jarvis_private_view`
    has it for this process (Q1 ruling, 2026-10-20).

    The hook is ABSENT -> unlocked, which is that module's own rule 2: a
    standalone checkout, a test or an older PC behaves exactly as it did before
    the module existed. It can only ever ADD withholding, never remove it."""
    try:
        import jarvis_private_view as _pv
    except Exception:
        return {"locked": False, "why": ""}
    try:
        got = _pv.effective()
    except Exception:
        return {"locked": False, "why": ""}
    return {"locked": bool(got.get("locked")),
            "why": str(got.get("why") or "")}


def _tag_filter(tag):
    """GET /api/history's `tag=` value: an int id, "none", or None (no filter;
    anything else is ignored, like `kind`)."""
    if isinstance(tag, bool):
        return None
    if isinstance(tag, int):
        return tag if tag > 0 else None
    if isinstance(tag, str):
        t = tag.strip()
        if t.lower() == "none":
            return "none"
        if t.isascii() and t.isdigit() and len(t) <= 9 and int(t) > 0:
            return int(t)
    return None


def _tag_where(tag):
    """(sql or "", args) for an already-checked tag filter."""
    if tag == "none":
        return "c.tag_id IS NULL", []
    if isinstance(tag, int):
        return "c.tag_id = ?", [tag]
    return "", []


def _archived_filter(v) -> bool:
    """GET /api/history's `archived=` value: True only for 1 or true (any
    case) - the archived chats and nothing else. Absent, 0, false and any
    value that cannot be read are the ordinary list, the same leniency `kind`
    and `tag` already have; the two lists are never mixed."""
    if isinstance(v, bool):
        return v
    return str(v or "").strip().lower() in ("1", "true")


def _tag_err(code: str, message: str) -> dict:
    return {"ok": False, "error": code, "message": message}


TAG_MESSAGES = {
    "bad_name": "A tag name needs 1 to 24 characters, with at least one letter, number or symbol it can show.",
    "name_taken": "You already have a tag with that name.",
    "too_many_tags": "You can have up to 12 tags. Delete one to make room.",
    "bad_colour": "That colour is not one of the eight.",
    "bad_icon": "That icon is not on the list.",
    "tag_not_found": "That tag is gone. Reload History to see your tags.",
    "not_found": "That chat is gone - it may have been deleted.",
    "bad_request": "That request was not understood.",
}


def _tag_fail(code: str, message: str = "") -> dict:
    return _tag_err(code, message or TAG_MESSAGES.get(code, ""))


def _mark_fail(code: str, message: str = "") -> dict:
    """{"ok": false, "error", "message"} for POST /api/history/mark."""
    return {"ok": False, "error": code,
            "message": message or MARK_MESSAGES.get(code) or MARK_MESSAGES["bad_request"]}


def _fork_fail(code: str, message: str = "") -> dict:
    """{"ok": false, "error", "message"} for POST /api/history/fork."""
    return {"ok": False, "error": code,
            "message": message or FORK_MESSAGES.get(code) or FORK_WHY_KIND}


def _has_visible_char(n: str) -> bool:
    """True when the name has at least one character a person can see: a
    letter, number, mark, punctuation or symbol. Spaces, control and format
    characters (zero-width joiner...), and blank fillers such as U+3164
    (Hangul filler, category Lo but drawn empty) do not count."""
    for ch in n:
        if ch in "\u3164\u115f\u1160\uffa0\u2800":
            continue
        if unicodedata.category(ch)[0] in "LNMPS":
            return True
    return False


def _clean_tag_name(v):
    """The trimmed, NFC-normalised name, or None if it is not 1-24 code
    points of printable characters with at least one visible one."""
    if not isinstance(v, str):
        return None
    n = unicodedata.normalize("NFC", v).strip()
    if not (1 <= len(n) <= TAG_NAME_MAX):
        return None
    # Printable only - but the joiners that build one emoji out of several
    # (a family, a flag with a skin tone) are allowed inside a name.
    if any(not (ch.isprintable() or ch in "\u200d\u200c") for ch in n):
        return None
    if not _has_visible_char(n):
        return None
    return n


def _tag_key(n: str) -> str:
    """What "the same name" means: NFC, then casefold, then NFC again."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", n).casefold())


def _off_message(why: str, tail: str) -> str:
    """Why history cannot take a change right now, in one plain sentence pair."""
    why = (why or "Chat history is off.").strip()
    return why[:1].upper() + why[1:].rstrip(".") + ". " + tail


_INT64_MAX = 2 ** 63 - 1


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)



def _tag_id(v):
    """A stored tag_id column value as an int, or None (no tag)."""
    return v if isinstance(v, int) and not isinstance(v, bool) else None


#: The `conversations` columns, in ONE place and in one order. Every path that
#: copies a conversation row (get, brief, list, overlapping, take_out, and
#: put_back's _put_one) reads or writes this list, so a new column is one edit
#: here (plus the CREATE TABLE and _migrate) - it can no longer be dropped by
#: one hand-written positional tuple that was missed (the chat tags audit,
#: 2026-09-30; a test pins the list against the real table).
#: A conversation's newest message time, else its `updated` (a fork's
#: `updated` is the moment of the fork, not a message time: "Forget a time
#: frame" lists by the messages themselves).
_LAST_AT = ("COALESCE((SELECT MAX(at) FROM turns t2 WHERE t2.conversation_id=c.id),"
            " c.updated)")

CONV_COLS = ("id", "title", "started", "updated", "device", "kind", "project", "tag_id",
             "pinned", "pinned_at", "archived_at")


def _conv_cols(alias: str = "", *, raw: bool = False) -> str:
    """CONV_COLS as SQL. `kind` reads as 'chat' when empty, unless `raw`
    (take_out holds a row exactly as it was)."""
    a = alias + "." if alias else ""
    return ", ".join(("COALESCE(%skind, 'chat')" % a) if (c == "kind" and not raw)
                     else a + c for c in CONV_COLS)


def _active_project_id() -> Optional[str]:
    """The project the next turn belongs to, or None - and NEVER raises.

    THIS IS PROJECTS STEP 4'S MISSING WRITER. The `project` column has existed
    since step 1 with nothing filling it ("empty until Projects step 4"). This
    reads the active project from `jarvis_projects`, lazily, and every failure
    - the module not installed, no state file, a file that will not parse -
    answers None, which records the turn exactly the way every turn was
    recorded before step 4. A turn must never fail because a project could not
    be read, and a chat outside Project Mode must record exactly as it did.
    """
    try:
        import jarvis_projects
        return jarvis_projects.active_project_id()
    except Exception:
        return None


def _fill_project(c, cid: str) -> None:
    """Give an older chat its project, ONCE, when the owner enters Project Mode
    in the middle of it. Never overwrites a project already recorded, and never
    nulls one out: a chat that belonged to a project keeps belonging to it."""
    pid = _active_project_id()
    if pid:
        c.execute("UPDATE conversations SET project = ? WHERE id = ? AND project IS NULL",
                  (pid, cid))


def _conv_named(row) -> dict:
    """The first len(CONV_COLS) values of a row read with _conv_cols, by name."""
    return dict(zip(CONV_COLS, row))


def _row(cid, title, started, updated, turns, device, voice, outside, kind, project,
         tag_id=None, pinned=None, pinned_at=None, archived_at=None) -> dict:
    """One History list row, as GET /api/history and the search send it.
    `tag_id`: the chat's one tag (chat tags, 2026-09-30), or None.
    `pinned`: the owner pinned it to the top of the list (2026-10-27), and
    `pinned_at` when that happened (unix seconds, or None when it is not
    pinned) - so the Pinned group can order itself by the pin and not by the
    chat's own time. `archived_at`: when the chat was put away (2026-10-30),
    or None while it is in the list; the row carries the yes/no as `archived`,
    always present, so an app that has never heard of archiving reads exactly
    the rows it always did."""
    return {"id": cid, "title": title,
            "started": int(started or 0), "updated": int(updated or 0),
            "turns": int(turns), "device": device or "unknown",
            "has_voice": bool(voice), "tainted": bool(outside),
            "kind": kind if kind in KINDS else "chat", "project": project or None,
            "tag_id": _tag_id(tag_id), "pinned": bool(pinned),
            "pinned_at": int(pinned_at) if pinned_at else None,
            "archived": bool(archived_at)}


def _title_from(rows) -> str:
    """A new conversation's title: the first line of the owner's own words
    (typed or said) when there are some, else of the first message - so a
    chat that began with shared text is titled with what the owner asked, not
    with the start of an email (the chat audit, 2026-09-28)."""
    own = [r[0] for r in rows if r[0].strip() and r[1] in ("typed", "voice", "picture_caption", "suggestion")]
    first = own[0] if own else next((r[0] for r in rows if r[0].strip()), "")
    return (first.strip().splitlines() or [""])[0][:TITLE_CHARS]


def _crisis_turn(rows, turn) -> bool:
    """Was this a crisis turn? The answering loop's own flag (`crisis` in
    what jarvis_agent.run_local_turn returned), or the crisis help line's
    phrase check (jarvis_wellbeing.crisis, the same one wellbeing.patch
    runs) on the words just said. Never raises; without jarvis_wellbeing.py
    only the loop's flag counts."""
    if isinstance(turn, dict) and turn.get("crisis"):
        return True
    try:
        import jarvis_wellbeing
    except Exception:
        return False
    for text, _prov, _vc in rows:
        try:
            if jarvis_wellbeing.crisis(text):
                return True
        except Exception:
            continue
    return False


def _norm(text: str) -> str:
    return " ".join(str(text or "").split())


def _hash(text: str) -> str:
    return hashlib.sha256(_norm(text).encode("utf-8")).hexdigest()


# ------------------------------------------------------------- the search
#
# "Search what was said in old chats" (docs/JARVIS-API.md section 71,
# ChatLog.search). The helpers below are pure: they see one conversation's
# opened words, in memory, and return a short snippet in PARTS - plain text
# and matched text, never character offsets - so an app highlights a match
# without counting characters (Python counts code points, JavaScript UTF-16
# units, and an emoji would put every mark after it in the wrong place).

SEARCH_MIN_CHARS = 2         # a search word shorter than this is skipped
SEARCH_MAX_CHARS = 100       # the whole search, after spaces are tidied
SEARCH_MAX_WORDS = 8
SEARCH_DEFAULT, SEARCH_MAX = 20, 50
SEARCH_SCAN_MAX = 5000       # conversations looked at per search, newest first
SEARCH_SECONDS = 4.0         # and no longer than this
SNIPPET_BEFORE = 60          # characters shown before the first match
SNIPPET_CHARS = 180          # characters in a snippet at most

SEARCH_TOO_SHORT = "Type at least two letters to search what was said."
SEARCH_TOO_LONG = (f"That search is too long. Use up to {SEARCH_MAX_WORDS} words, "
                   f"{SEARCH_MAX_CHARS} characters in all.")


def search_terms(query):
    """(the search words, None) or (None, why in plain words). Each word
    once, in the order typed; words shorter than SEARCH_MIN_CHARS are
    skipped ("a", "I" would match every chat)."""
    q = _norm(query if isinstance(query, str) else "")
    if len(q) > SEARCH_MAX_CHARS:
        return None, SEARCH_TOO_LONG
    terms = []
    for w in q.split(" "):
        if len(w) >= SEARCH_MIN_CHARS and w.casefold() not in (t.casefold() for t in terms):
            terms.append(w)
    if not terms:
        return None, SEARCH_TOO_SHORT
    if len(terms) > SEARCH_MAX_WORDS:
        return None, SEARCH_TOO_LONG
    return terms, ""


def _spans(rx, text: str) -> list:
    """Every match of every search word in `text`, overlapping ones merged:
    [(start, end)], in order."""
    spans = sorted((m.start(), m.end()) for r in rx for m in r.finditer(text)
                   if m.end() > m.start())
    merged = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return merged


def _snippet(rx, role, at, text: str) -> dict:
    """A short piece of `text` around its first match, as parts:
    {"role", "at", "before": cut at the start, "after": cut at the end,
    "parts": [{"text", "hit"}]}. Cut on a space where one is near, so a word
    is never shown half."""
    spans = _spans(rx, text)
    first = spans[0][0] if spans else 0
    start = max(0, first - SNIPPET_BEFORE)
    if start > 0:
        space = text.find(" ", start, first)
        start = space + 1 if space != -1 else start
    end = min(len(text), start + SNIPPET_CHARS)
    if end < len(text):
        space = text.rfind(" ", max(first + 1, start + SNIPPET_CHARS // 2), end)
        end = space if space != -1 else end
    parts, at_ = [], start
    for s, e in spans:
        if e <= start or s >= end:
            continue
        s, e = max(s, start), min(e, end)
        if s > at_:
            parts.append({"text": text[at_:s], "hit": False})
        parts.append({"text": text[s:e], "hit": True})
        at_ = e
    if at_ < end:
        parts.append({"text": text[at_:end], "hit": False})
    return {"role": role if role in ("user", "assistant", "title") else "user",
            "at": int(at or 0), "before": start > 0, "after": end < len(text),
            "parts": parts}


def _conversation_hit(rx, title: str, texts: list):
    """(snippet, hits) when EVERY search word is somewhere in the
    conversation - its title or any of its messages - else None. `hits` is
    how many messages hold at least one of them. The snippet is from the
    message that holds the most different search words (the earliest of
    those), or from the title when no message does."""
    seen = [False] * len(rx)
    best, best_n, hits = None, 0, 0
    for role, at, text in texts:
        have = [bool(r.search(text)) for r in rx]
        n = sum(have)
        if n:
            hits += 1
            seen = [a or b for a, b in zip(seen, have)]
            if n > best_n:
                best, best_n = (role, at, text), n
    title_has = [bool(r.search(title or "")) for r in rx]
    seen = [a or b for a, b in zip(seen, title_has)]
    if not all(seen):
        return None
    if best is None:
        return _snippet(rx, "title", 0, title), 0
    return _snippet(rx, *best), hits


# ------------------------------------------------------------------ the log

#: The owner is told about failing saves once, and again only if it still fails
#: this long after (or after a good save in between).
SAVE_TELL_EVERY = 6 * 3600.0


#: Less room than this beside the history file is a full disk, whatever SQLite
#: called the failure: on a really full disk it says "disk I/O error" (measured).
DISK_FULL_BYTES = 2 * 1024 * 1024


def _disk_is_full(folder) -> bool:
    try:
        return folder is not None and shutil.disk_usage(str(folder)).free < DISK_FULL_BYTES
    except OSError:
        return False


def save_problem_words(exc: BaseException, folder=None) -> str:
    """Why a save failed, in plain words. Never the error's own message: it can
    quote a path."""
    said = str(exc).lower()
    if (getattr(exc, "errno", None) in (errno.ENOSPC, getattr(errno, "EDQUOT", -1))
            or getattr(exc, "winerror", None) in (39, 112)
            or "disk is full" in said or _disk_is_full(folder)):
        return "the disk on this PC is full"
    if isinstance(exc, sqlite3.DatabaseError):
        if "locked" in said or "busy" in said:
            return "another program is holding the chat history file"
        if "malformed" in said or "not a database" in said:
            return "the chat history file is damaged"
        if "readonly" in said or "read-only" in said:
            return "Atlas is not allowed to write to the chat history file"
    if isinstance(exc, PermissionError):
        return "Atlas is not allowed to write to the chat history file"
    return f"the chat history file could not be written ({type(exc).__name__})"


def _tell_unsaved(words: str) -> None:
    """One notice in both apps that needs no disk write. Never raises."""
    try:
        import jarvis_schedule
        jarvis_schedule.tell_from_memory(words)
    except Exception:
        pass


class ChatLog:
    """One history database. The module keeps one (see _log()); tests make
    their own with a temporary folder and a key provider of their own."""

    def __init__(self, db_path, settings_path, key_provider: Callable[[], bytes], *,
                 clock: Callable[[], float] = time.time, crypto: bool = True):
        self.db_path = Path(db_path)
        self.settings_path = Path(settings_path)
        self._provider = key_provider
        self._clock = clock
        self._crypto = crypto and AESGCM is not None
        self._lock = threading.RLock()
        # Recently deleted may hold chats from before this process started, so
        # the first read looks; an empty bin turns the look off until the next
        # held delete.
        self._bin_may_hold = True
        self._aead = None
        self._last_sweep: Optional[float] = None
        self._last_vacuum = 0.0
        self._vacuum_due = False
        self._heard: dict = {}        # sha256 of a transcript -> (at, facts)
        # The live-turn registry (see _note_live): in memory only, hashes
        # and tags, never the words.
        self._live: "OrderedDict" = OrderedDict()   # (cid, sha256) -> entry
        self._taint: "OrderedDict" = OrderedDict()  # cid -> seq it was tainted from
        self._other: dict = {}      # conversation ids: other_words()
        # The conversations this process has met (_seed), newest used last.
        # A conversation not in it is "unknown", and is asked about afresh -
        # after a restart, or after LIVE_MAX newer ones pushed it out.
        # _taint only ever holds conversations that are in here.
        self._seen: "OrderedDict" = OrderedDict()   # cid -> True
        self._live_seq = 0
        # conversation id -> {"seq", "erased"}: turns re-registered from the
        # record (see _rehydrate) up to this seq were already learned from
        # before the owner Forgot or Erased a fact of the chat, so the
        # learner must never learn from them again (jarvis_auto_learn.hushed).
        self._hush_floor: dict = {}
        # Conversations in which the owner's bank spending was added up
        # (my_spending; docs/ARCHITECTURE.md section 5, "money-sensitive
        # conversation"): cid -> True (marked) / False (looked up, not marked).
        # The mark is also kept in `meta` ("money:<cid>", no words), so it
        # survives a restart, "Continue this chat" and a fork.
        self._money: "OrderedDict" = OrderedDict()
        self._schema_ok = False       # _migrate has run on this file (kind, project)
        # The last save that failed ({"why", "at"}), in memory only: a full disk
        # cannot hold a note about itself. Cleared by the next good save.
        self._save_problem: Optional[dict] = None
        self._save_told: Optional[float] = None     # when the owner was last told

    # -- settings ---------------------------------------------------------
    def settings(self) -> dict:
        """{"enabled", "keep_days", "why"}. No file: on, keep forever - the
        owner's default. A file that cannot be read: OFF, and why - it may
        be the file that said off."""
        try:
            raw = self.settings_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {"enabled": True, "keep_days": 0, "undo_minutes": UNDO_DEFAULT, "why": ""}
        except OSError as exc:
            return {"enabled": False, "keep_days": 0, "undo_minutes": 0,
                    "why": f"the chat history settings file could not be read "
                           f"({type(exc).__name__}), so nothing is kept until it can"}
        try:
            d = json.loads(raw)
            enabled = d.get("enabled", True)
            keep = d.get("keep_days", 0)
            if not isinstance(enabled, bool) or keep not in KEEP_DAYS or isinstance(keep, bool):
                raise ValueError
        except Exception:
            return {"enabled": False, "keep_days": 0, "undo_minutes": 0,
                    "why": f"the chat history settings file ({self.settings_path}) is "
                           f"damaged, so nothing is kept. Turn history off and on again "
                           f"to rewrite it"}
        # The undo window is read on its own: a file from before it existed
        # (or with an odd value) gets the default rather than turning the
        # whole history off.
        undo = d.get("undo_minutes", UNDO_DEFAULT)
        if isinstance(undo, bool) or undo not in UNDO_MINUTES:
            undo = UNDO_DEFAULT
        return {"enabled": enabled, "keep_days": keep, "undo_minutes": undo, "why": ""}

    def _save_settings(self, **changes) -> dict:
        with self._lock:
            cur = self.settings()
            new = {"enabled": cur["enabled"], "keep_days": cur["keep_days"],
                   "undo_minutes": cur.get("undo_minutes", UNDO_DEFAULT)}
            new.update(changes)
            self.settings_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.settings_path.with_name(self.settings_path.name + ".tmp")
            tmp.write_text(json.dumps(new), encoding="utf-8")
            os.replace(tmp, self.settings_path)
            return new

    def set_enabled(self, on: bool) -> dict:
        self._save_settings(enabled=bool(on))
        return {"ok": True, "enabled": bool(on)}

    # -- the database -----------------------------------------------------
    def _connect(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(str(self.db_path), timeout=10.0)
        c.execute("PRAGMA secure_delete = ON")
        # Optimization 4.1 (2026-10-20): WAL / synchronous=NORMAL /
        # busy_timeout / temp_store, the four every connection gets.
        jarvis_sqlite.apply_pragmas(c)
        # AND THE SCHEMA IS BUILT ONCE PER FILE, not once per call. This
        # helper runs on every History read and every turn written; measured
        # on this tree, 100 `_connect()` calls executed 500 CREATE TABLE /
        # CREATE INDEX statements (5 per call). `ensure_schema` runs them the
        # first time this process meets the file and answers False after that.
        ran = jarvis_sqlite.ensure_schema(self.db_path, self._create_schema)
        if not ran and not self._schema_ok:
            # A PATH THIS PROCESS HAS ALREADY INITIALISED CAN STILL BE A FILE
            # THIS INSTANCE HAS NEVER OPENED, and a history written before
            # `kind`/`project`/`tag_id` existed must still be migrated in
            # place. Two shapes of that: the suites replace a history file
            # behind the process to prove the migration (t_migration in
            # test_chat_kinds.py, t_migration_of_an_old_file in
            # test_chat_tags.py), and a new HUD build meets an old
            # chat-history.db. Run the idempotent schema pass once for THIS
            # instance on the caller's own connection; repeat calls stay at
            # zero DDL because `_schema_ok` is then True.
            self._create_schema(c)
        return c

    def _create_schema(self, c) -> None:
        """The tables a history file needs, run ONCE per database path.

        Called through `jarvis_sqlite.ensure_schema` from `_connect`; the
        migration below rides the same once-per-file call (it was already
        once per ChatLog instance, but a long-lived process makes a new
        instance for every HUD restart without a new file).
        """
        c.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v BLOB)")
        c.execute("CREATE TABLE IF NOT EXISTS conversations ("
                  " id TEXT PRIMARY KEY, title BLOB, started REAL, updated REAL,"
                  " device TEXT, kind TEXT, project TEXT, tag_id INTEGER,"
                  " pinned INTEGER, pinned_at REAL, archived_at REAL)")
        c.execute("CREATE TABLE IF NOT EXISTS turns ("
                  " conversation_id TEXT NOT NULL, idx INTEGER NOT NULL, at REAL,"
                  " role TEXT, provenance TEXT, device TEXT, lane TEXT,"
                  " read_outside INTEGER, answer_kept INTEGER, voice_check TEXT,"
                  " text BLOB, used_saved INTEGER, PRIMARY KEY (conversation_id, idx))")
        # "New section here" (2026-09-30): the list of marked turn numbers,
        # sealed (AAD id|"marks"). One row per chat that has any.
        c.execute("CREATE TABLE IF NOT EXISTS marks ("
                  " conversation_id TEXT PRIMARY KEY, v BLOB)")
        # Pinned messages (2026-12-15, section 18.8): one row per pinned
        # message, the words sealed (AAD id|"pin:<idx>"). Created on an old
        # file too - IF NOT EXISTS - so no migration step is needed.
        c.execute("CREATE TABLE IF NOT EXISTS message_pins ("
                  " conversation_id TEXT NOT NULL, idx INTEGER NOT NULL,"
                  " role TEXT, pinned_at REAL, v BLOB,"
                  " PRIMARY KEY (conversation_id, idx))")
        c.execute("CREATE INDEX IF NOT EXISTS conversations_updated"
                  " ON conversations (updated)")
        # Meaning fingerprints for search (2026-12-27, jarvis_chat_meaning.py):
        # sealed numbers, never words. The triggers drop them the moment their
        # message is deleted, rewritten or replaced, whatever path does it.
        c.execute("CREATE TABLE IF NOT EXISTS chat_vectors ("
                  " conversation_id TEXT NOT NULL, idx INTEGER NOT NULL,"
                  " part INTEGER NOT NULL, model TEXT NOT NULL, v BLOB,"
                  " PRIMARY KEY (conversation_id, idx, part, model))")
        for name, when, row in (("del", "DELETE", "OLD"), ("ins", "INSERT", "NEW"),
                                ("upd_old", "UPDATE", "OLD"), ("upd_new", "UPDATE", "NEW")):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS chat_vectors_{name}"
                      f" AFTER {when} ON turns BEGIN"
                      f" DELETE FROM chat_vectors WHERE conversation_id = {row}.conversation_id"
                      f" AND idx = {row}.idx; END")
        self._migrate(c)

    def _migrate(self, c) -> None:
        """A history kept before `kind` and `project` existed (the chat audit,
        2026-09-28): both columns are added once, in place. Every existing
        row becomes "chat", except a customer-support record (its turns are
        role "support"), which becomes "support". An older Live session
        cannot be told from an ordinary chat afterwards - nothing marked it -
        so it stays "chat". `project` stays empty: no chat belongs to a
        project until Projects step 4 is built. Plain columns: no key is
        needed, and no text is opened or rewritten. Pinning (2026-10-27) and
        archiving (2026-10-30) are added the same way on the same pass: plain
        columns, nothing sealed."""
        cols = {r[1] for r in c.execute("PRAGMA table_info(conversations)")}
        with c:
            if "kind" not in cols:
                c.execute("ALTER TABLE conversations ADD COLUMN kind TEXT")
            if "project" not in cols:
                c.execute("ALTER TABLE conversations ADD COLUMN project TEXT")
            # Chat tags (2026-09-30): the chat's one tag, an opaque number.
            # The names live sealed in `meta` (key "tags"), never here.
            if "tag_id" not in cols:
                c.execute("ALTER TABLE conversations ADD COLUMN tag_id INTEGER")
            # Pinned chats (JARVIS-API section 18.3, 2026-10-27): a plain
            # column beside `tag_id`, 1 or NULL, plus the moment of the pin.
            # Nothing about the words is stored here, so there is nothing to
            # seal: the title stays the only text this table keeps, and it is
            # sealed as it always was.
            if "pinned" not in cols:
                c.execute("ALTER TABLE conversations ADD COLUMN pinned INTEGER")
            if "pinned_at" not in cols:
                c.execute("ALTER TABLE conversations ADD COLUMN pinned_at REAL")
            # Archived chats (JARVIS-API section 18.3, 2026-10-30): a plain
            # column beside `pinned_at`, NULL while the chat is in the list and
            # the moment it was archived once it is put away. Nothing about the
            # words is stored here, so there is nothing to seal: only a number,
            # and the title stays sealed exactly as it always was.
            if "archived_at" not in cols:
                c.execute("ALTER TABLE conversations ADD COLUMN archived_at REAL")
            # View copies: what went into each answer (record_turn). Old rows
            # stay NULL, "no note", which a view copy treats as locked.
            if "used_saved" not in {r[1] for r in c.execute("PRAGMA table_info(turns)")}:
                c.execute("ALTER TABLE turns ADD COLUMN used_saved INTEGER")
            c.execute("UPDATE conversations SET kind='support' WHERE kind IS NULL AND id IN"
                      " (SELECT DISTINCT conversation_id FROM turns WHERE role='support')")
            c.execute("UPDATE conversations SET kind='chat' WHERE kind IS NULL")
        self._schema_ok = True

    def _cipher(self):
        """The AES-GCM object, or KeyUnavailable with the reason in words."""
        # The whole of it under the lock, the key provider included: two
        # requests on first use each made a key, and the one cached for this
        # process could differ from the one Credential Manager kept - after a
        # restart the history could not be opened at all (chat history
        # audit, 2026-09-24, reproduced).
        with self._lock:
            return self._cipher_locked()

    def _cipher_locked(self):
        if self._aead is not None:
            return self._aead
        if not self._crypto:
            raise KeyUnavailable("the encryption package (cryptography) is not "
                                 "installed on this PC, so nothing is kept. Install it "
                                 "with: py -3 -m pip install -r backend\\requirements.txt")
        key = self._provider()
        if not isinstance(key, (bytes, bytearray)) or len(key) != 32:
            raise KeyUnavailable("the chat history key is not a 32-byte key")
        aead = AESGCM(bytes(key))
        with closing(self._connect()) as c:
            row = c.execute("SELECT v FROM meta WHERE k='check'").fetchone()
            if row is None:
                with c:
                    c.execute("INSERT INTO meta (k, v) VALUES ('check', ?)",
                              (self._seal(aead, _CHECK, _CHECK_AAD),))
            else:
                try:
                    ok = self._open(aead, row[0], _CHECK_AAD) == _CHECK
                except Exception:
                    ok = False
                if not ok:
                    raise KeyUnavailable(
                        "the key in Credential Manager does not open the chat history "
                        "kept on this PC (it was replaced or deleted), so nothing new is "
                        "kept. To start again with an empty history, stop Atlas and "
                        f"delete {self.db_path}")
        self._aead = aead
        return aead

    @staticmethod
    def _seal(aead, plain: bytes, aad: bytes) -> bytes:
        nonce = secrets.token_bytes(12)
        return nonce + aead.encrypt(nonce, plain, aad)

    @staticmethod
    def _open(aead, blob: bytes, aad: bytes) -> bytes:
        blob = bytes(blob)
        return aead.decrypt(blob[:12], blob[12:], aad)

    @staticmethod
    def _aad(cid: str, idx) -> bytes:
        return f"{cid}|{idx}".encode("utf-8")

    def _recording(self):
        """(aead or None, why_not)."""
        st = self.settings()
        if not st["enabled"]:
            return None, st["why"] or "Chat history is off."
        try:
            return self._cipher(), ""
        except KeyUnavailable as exc:
            return None, str(exc)
        except Exception as exc:
            return None, f"the chat history could not be opened ({type(exc).__name__})"

    # -- a save that failed (the full-disk fix, 2027-01-01) -----------------
    def _save_failed(self, exc: BaseException) -> None:
        """A chat that should have been kept was not. Remember why (status()
        then says it is not recording) and tell the owner once. Writes nothing
        to disk and never raises: the caller's own error goes on as it was."""
        try:
            why = save_problem_words(exc, self.db_path.parent)
            now = self._clock()
            self._save_problem = {"why": why, "at": now}
            if self._save_told is not None and 0 <= now - self._save_told < SAVE_TELL_EVERY:
                return
            self._save_told = now
            _audit("history.save_failed", {"error": type(exc).__name__})
            _tell_unsaved(f"New chats are not being saved: {why}. You can keep chatting, "
                          f"and Atlas tries to save again with every message.")
        except Exception:
            pass

    def _save_worked(self) -> None:
        if self._save_problem is not None:
            self._save_problem = None
            self._save_told = None

    # -- housekeeping -----------------------------------------------------
    def _housekeeping(self) -> None:
        now = self._clock()
        if self._last_sweep is None or now - self._last_sweep >= _SWEEP_EVERY:
            self._last_sweep = now
            try:
                self.sweep()
            except Exception:
                pass
        if self._bin_may_hold:
            try:
                self.purge_bin()
            except Exception:
                pass
        if self._vacuum_due and now - self._last_vacuum >= _VACUUM_EVERY:
            self._vacuum()

    def _vacuum(self) -> None:
        with self._lock:
            try:
                with closing(self._connect()) as c:
                    c.execute("VACUUM")
                self._vacuum_due = False
                self._last_vacuum = self._clock()
            except Exception:
                self._vacuum_due = True

    def _deleted(self) -> None:
        """After rows were deleted: VACUUM now, or once the hour is up."""
        self._vacuum_due = True
        if self._clock() - self._last_vacuum >= _VACUUM_EVERY:
            self._vacuum()

    def _drop(self, c, ids) -> None:
        for cid in ids:
            c.execute("DELETE FROM turns WHERE conversation_id=?", (cid,))
            c.execute("DELETE FROM marks WHERE conversation_id=?", (cid,))
            # A deleted chat's pinned messages go with it (section 18.8): the
            # pin keeps a copy of the chat's words, so it must not outlive it.
            c.execute("DELETE FROM message_pins WHERE conversation_id=?", (cid,))
            c.execute("DELETE FROM conversations WHERE id=?", (cid,))
            c.execute("DELETE FROM meta WHERE k=?", (self._hush_key(cid),))
            c.execute("DELETE FROM meta WHERE k=?", (self._money_key(cid),))
            c.execute("DELETE FROM meta WHERE k=?", (self._merge_key(cid),))
            c.execute("DELETE FROM meta WHERE k=?", ("branch:" + cid,))
            c.execute("DELETE FROM meta WHERE k=?", ("mergedback:" + cid,))
            self._hush_floor.pop(cid, None)
            self._money.pop(cid, None)

    def sweep(self, keep_days=None) -> int:
        """Delete conversations whose last turn is older than keep_days.
        Returns how many.

        A customer-support chat's record is NOT deleted by this (the owner,
        2026-09-28: "auto-delete ... asks before removing a support chat"):
        it is the owner's own record of what a company agreed to, so it goes
        only when the owner deletes it in History, which asks first. How many
        were kept back is support_past_keep().

        `keep_days` runs the sweep for a window that is not saved yet.
        `set_keep_days` uses it to sweep BEFORE the new window is written (the
        data-integrity audit F5, 2026-10-28).

        The words of every conversation it deletes are scrubbed out of the
        receipts store, exactly as `delete()` does (the same audit, F2): a
        retention expiry is a delete the owner never sees happen, so it must
        not leave what was said behind in another store. The rows go in one
        transaction and the purge runs after it commits."""
        keep = self.settings()["keep_days"] if keep_days is None else int(keep_days)
        if not keep or not self.db_path.exists():
            return 0
        cutoff = self._clock() - keep * 86400
        words = []
        with self._lock, closing(self._connect()) as c:
            with c:
                ids = [r[0] for r in c.execute(
                    "SELECT id FROM conversations WHERE updated < ?"
                    " AND COALESCE(kind, 'chat') != 'support'", (cutoff,))]
                for cid in ids:
                    words.extend(self._words_for_receipts(c, cid))
                self._drop(c, ids)
        if ids:
            self._deleted()
            _purge_receipts(words)
        return len(ids)

    def support_past_keep(self) -> int:
        """How many customer-support records are older than keep_days - kept
        by sweep() on purpose, for the owner to delete by hand. 0 when
        everything is kept anyway."""
        keep = self.settings()["keep_days"]
        if not keep or not self.db_path.exists():
            return 0
        cutoff = self._clock() - keep * 86400
        with self._lock, closing(self._connect()) as c:
            return int(c.execute("SELECT COUNT(*) FROM conversations WHERE updated < ?"
                                 " AND kind='support'", (cutoff,)).fetchone()[0])

    # -- voice ------------------------------------------------------------
    def note_transcript(self, text: str, *, strictness, model, mode,
                        source: str = "") -> None:
        """The PC's speech route produced this transcript. For 10 minutes a
        user message with exactly these words, claimed as voice, is recorded
        as "voice"; otherwise as "voice_unverified". Only a hash is kept.

        `source` is how the clip started: "push_to_talk" (the talk button)
        or "wake_word" ("hey Atlas") or, since 2026-09-28, "live" (Atlas
        Live, jarvis_live.py), kept with the voice check's facts so
        automatic learning can honour the owner's "hands-free" voice setting
        (jarvis_auto_learn.check_voice). "" when the speech route did not
        say - which that check treats as hands-free."""
        if not isinstance(text, str) or not _norm(text):
            return
        now = self._clock()
        with self._lock:
            for h in [h for h, (t, _) in self._heard.items() if now - t > VOICE_WINDOW]:
                del self._heard[h]
            if len(self._heard) >= 500:
                del self._heard[min(self._heard, key=lambda h: self._heard[h][0])]
            self._heard[_hash(text)] = (now, {"strictness": str(strictness),
                                              "model": str(model), "mode": str(mode),
                                              "source": str(source or "")})

    def _heard_facts(self, text: str):
        # Used up on the first match: one spoken sentence verifies ONE chat
        # turn, not any number of claims of it for ten minutes.
        with self._lock:
            got = self._heard.pop(_hash(text), None)
        if got is None or self._clock() - got[0] > VOICE_WINDOW:
            return None
        return got[1]

    # -- the live-turn registry -------------------------------------------
    def _note_live(self, cid: str, rows, device: str, read_outside: bool,
                   now: float, project: Optional[str] = None) -> None:
        """Remember, for automatic learning, that THIS PC saw these user
        messages arrive live, with where their words came from.

        Written on every /api/chat request whether or not history is on,
        because automatic learning must work either way and must never trust
        a turn only because an app re-sent it (docs/JARVIS-API.md section
        19). In memory only, and never the words: a hash of each message,
        its provenance, the voice check's facts for a verified voice turn,
        the conversation id, the app, and whether a tool read outside text
        in that turn. The newest LIVE_MAX turns; a restart forgets them all,
        and a turn this PC does not remember is never learned from
        automatically (it becomes a card instead). Conversation TAINT does
        not end with a restart: see _seed."""
        with self._lock:
            first = None
            for text, prov, voice_check in rows:
                self._live_seq += 1
                first = self._live_seq if first is None else first
                key = (cid, _hash(text))
                before = self._live.pop(key, None)
                # The same words sent from two different places (two projects,
                # or a project and an ordinary chat): neither is certain.
                said_in = project
                if before is not None and "project" in before and before["project"] != project:
                    said_in = None
                self._live[key] = {"conversation_id": cid, "message_hash": key[1],
                                   "project": said_in,
                                   "provenance": prov, "voice_check": voice_check,
                                   "read_outside": bool(read_outside), "device": device,
                                   "at": now, "seq": self._live_seq}
            if read_outside and first is not None and cid not in self._taint:
                # From this turn on, the whole conversation is tainted.
                self._taint[cid] = first
            self._met(cid)
            while len(self._live) > LIVE_MAX:
                self._live.popitem(last=False)

    def _met(self, cid: str) -> None:
        """Mark `cid` as met by this process, newest last. The oldest beyond
        LIVE_MAX is forgotten WHOLE - its taint and its live turns together -
        so it is never half-remembered as clean: next time it is unknown, and
        _seed asks afresh. Under self._lock."""
        self._seen.pop(cid, None)
        self._seen[cid] = True
        while len(self._seen) > LIVE_MAX:
            old, _ = self._seen.popitem(last=False)
            self._taint.pop(old, None)
            self._hush_floor.pop(old, None)
            for key in [k for k in self._live if k[0] == old]:
                del self._live[key]

    # -- taint for a conversation this process has not met ------------------
    def other_words(self, conversation_id, messages, app_context: bool = False) -> bool:
        """See the module's `other_words`. NOT the outside-text latch: it
        changes only what the tool loop may do unasked, never learning or
        which lane answers. Kept across a restart by the history file's own
        `provenance` column (and by the marks the apps re-send)."""
        if not (isinstance(conversation_id, str) and _CID.fullmatch(conversation_id)):
            return False                # conversation_tainted already says yes
        messages = messages if isinstance(messages, list) else []
        live = _live_user_messages(messages)
        start = next((i for i, m in enumerate(messages) if live and m is live[0]),
                     len(messages))
        with self._lock:
            found = conversation_id in self._other or any(
                isinstance(m, dict) and m.get("role") == "user" and _not_own(m)
                for m in messages[:start])
            if not found and self.db_path.exists():
                try:
                    with closing(self._connect()) as c:
                        found = c.execute(
                            "SELECT 1 FROM turns WHERE conversation_id=? AND role='user'"
                            " AND provenance NOT IN (?, ?) LIMIT 1",
                            (conversation_id,) + _OWN_MARKS).fetchone() is not None
                except Exception:
                    found = True
            # The question being asked: a missing mark is left to the agent's
            # own rule for it; a later turn finds it in the history.
            if found or app_context or any(
                    m.get("provenance") is not None and _not_own(m) for m in live):
                self._other[conversation_id] = True
                while len(self._other) > LIVE_MAX:
                    self._other.pop(next(iter(self._other)))
        return found

    def note_outside(self, conversation_id) -> bool:
        """Mark this conversation tainted NOW, before the turn is recorded.

        WHY (security audit 2026-10-18, I6). The end-of-turn record taints a
        conversation from `turn.tools_ran` (record_turn). A turn that reads an
        email and then never finishes - the app goes away, the answer is
        stopped - may never hand that record in, and the turn after it could
        be offered a cloud lane. jarvis_agent calls this the moment a reading
        tool returns, so the conversation is already tainted if the answer
        does not finish. In memory only: the encrypted turn row is still
        written by record_turn, exactly as before. Exactly once: an existing
        taint is never moved or shortened; a bad conversation id is refused
        rather than guessed at."""
        if not (isinstance(conversation_id, str) and _CID.fullmatch(conversation_id)):
            return False
        with self._lock:
            if conversation_id not in self._seen:
                self._met(conversation_id)
            if conversation_id not in self._taint:
                self._taint[conversation_id] = 0    # tainted from before any turn
        return True

    def _db_turns(self, cid: str):
        """(user rows, any turn read outside text) for `cid` in the history
        database, or None when there is no database or no row for it. Plain
        columns only: no key is needed. Raises when the file cannot be read."""
        if not self.db_path.exists():
            return None
        with closing(self._connect()) as c:
            row = c.execute("SELECT SUM(role='user'), MAX(read_outside) FROM turns"
                            " WHERE conversation_id=?", (cid,)).fetchone()
        if row is None or row[0] is None:
            return None
        return int(row[0] or 0), bool(row[1])

    def _unknown_tainted(self, cid, messages) -> bool:
        """Is a conversation this process has not met tainted? `messages`:
        the request as it arrived (None when the caller has none).

        No earlier turn in the request: a new conversation - clean. The
        history database says a turn read outside text: tainted. The
        database holds every earlier user message the request carries, and
        none read outside text: clean. Anything else - no database, history
        off when those turns were said, a temporary chat, an unreadable file,
        no messages to count - tainted: this PC cannot vouch for turns it
        did not see (G1)."""
        earlier = _earlier_user_messages(messages)
        if earlier == 0:
            return False
        if not (isinstance(cid, str) and _CID.fullmatch(cid)):
            return True
        try:
            db = self._db_turns(cid)
        except Exception:
            return True
        if db is None:
            return True
        users, outside = db
        if outside:
            return True
        return earlier is None or users < earlier

    def _seed(self, cid, messages) -> None:
        """The first time this process meets `cid`: decide its taint from
        _unknown_tainted and remember it. A tainted one is tainted from before
        any turn this process saw (seq 0). Under self._lock."""
        if cid in self._seen:
            self._seen.move_to_end(cid)
            return
        tainted = self._unknown_tainted(cid, messages)
        self._met(cid)
        if tainted:
            self._taint[cid] = 0
        self._rehydrate(cid)

    def _rehydrate(self, cid) -> None:
        """A conversation this process meets for the first time, and the PC
        already holds (after a restart, or "Continue this chat" on a chat the
        registry has forgotten): put the owner's own typed and spoken
        messages of it back in the live-turn registry, from the encrypted
        record.

        Why (the owner, 2026-09-28, after the second chat audit): the apps
        re-send earlier messages with every question, and automatic learning
        saves a fact only from messages this PC saw arrive live. A restart
        wiped the registry, so after Continue every new fact waited as a card
        for about ten questions. The PC's own record is as good as having
        seen the message: it wrote those words itself.

        Only what the record vouches for: user rows tagged "typed" or "voice"
        (never shared, pasted, clipboard, picture, chatbot, support, imported
        or tool text), with the voice check's facts kept beside a spoken one,
        in a chat of a kind the apps may continue, and never in a chat titled
        "A difficult moment". The outside-text mark is not decided here: it
        is the taint _seed just worked out from the same record, and every
        re-registered turn of a tainted chat is tainted. A message the app
        re-sends with other words matches nothing (the registry is keyed by
        the words' hash), so it is a card, as before. Best effort: no key,
        no record or any error re-registers nothing, which is the old
        behaviour. Under self._lock."""
        try:
            if not self.db_path.exists():
                return
            with closing(self._connect()) as c:
                conv = c.execute("SELECT title, COALESCE(kind, 'chat') FROM conversations"
                                 " WHERE id=?", (cid,)).fetchone()
                if conv is None or conv[1] not in CONTINUABLE:
                    return
                rows = c.execute(
                    "SELECT idx, at, provenance, device, read_outside, voice_check, text"
                    " FROM turns WHERE conversation_id=? AND role='user'"
                    " AND provenance IN ('typed', 'voice') ORDER BY idx DESC LIMIT ?",
                    (cid, REHYDRATE_MAX)).fetchall()
                hush = self._hush_read(c, cid)
            if not rows:
                return
            aead = self._cipher()
            if self._title(aead, cid, conv[0]) == CRISIS_TITLE:
                return
            floor_seq = None
            for idx, at, prov, device, outside, vc, blob in reversed(rows):
                try:
                    text = self._open(aead, blob, self._aad(cid, idx)).decode("utf-8")
                except Exception:
                    continue
                if not _norm(text):
                    continue
                voice_check = None
                if prov == "voice" and vc:
                    try:
                        got = json.loads(vc)
                        voice_check = got if isinstance(got, dict) else None
                    except ValueError:
                        voice_check = None
                self._live_seq += 1
                key = (cid, _hash(text))
                self._live.pop(key, None)
                self._live[key] = {"conversation_id": cid, "message_hash": key[1],
                                   "provenance": prov, "voice_check": voice_check,
                                   "read_outside": bool(outside),
                                   "device": device if device in DEVICES else "unknown",
                                   "at": float(at or 0), "seq": self._live_seq,
                                   "from_record": True}
                if hush is not None and idx <= hush["upto"]:
                    floor_seq = self._live_seq
            if floor_seq is not None:
                self._hush_floor[cid] = {"seq": floor_seq, "erased": hush["erased"]}
            while len(self._live) > LIVE_MAX:
                self._live.popitem(last=False)
        except Exception:
            return

    @staticmethod
    def _hush_key(cid: str) -> str:
        return "hush:" + cid

    @staticmethod
    def _merge_key(cid: str) -> str:
        """The meta row that says a chat was made by a merge, and from what:
        {"from": [ids], "was_archived": {id: archived_at or null}, "turns": n}.
        Only random ids and counts, never a word of the chats."""
        return "merged:" + cid

    def _merged_ids(self, c) -> set:
        """Every chat made by a merge that can still be undone."""
        try:
            return {str(k)[len("merged:"):] for (k,) in
                    c.execute("SELECT k FROM meta WHERE k LIKE 'merged:%'").fetchall()}
        except Exception:
            return set()

    @staticmethod
    def _money_key(cid: str) -> str:
        return "money:" + cid

    # -- the money-sensitive mark -------------------------------------------
    def note_money(self, cid, *, keep: bool = False) -> None:
        """This conversation added up the owner's bank spending: from now on a
        web search asks first and a chatbot is not started from it. Marked in
        memory at once (a temporary chat, history off). With `keep`, also in
        `meta`, so a restart, Continue and a fork keep it (record_turn passes
        it once the turn is written)."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)):
            return
        with self._lock:
            self._money.pop(cid, None)
            self._money[cid] = True
            while len(self._money) > 2000:
                self._money.popitem(last=False)
        if not keep:
            return
        try:
            with self._lock, closing(self._connect()) as c:
                with c:
                    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                              (self._money_key(cid), b"1"))
        except Exception:
            pass            # the in-memory mark still holds for this run

    def conversation_money(self, conversation_id, messages=None) -> bool:
        """Did any turn of this conversation add up the owner's bank spending?
        Read from memory, else from the history file's `meta` (plain, no key
        needed). False when there is no usable id or nothing says so."""
        cid = conversation_id
        if not (isinstance(cid, str) and _CID.fullmatch(cid)):
            return False
        with self._lock:
            if cid in self._money:
                return bool(self._money[cid])
        marked = False
        try:
            if self.db_path.exists():
                with closing(self._connect()) as c:
                    marked = c.execute("SELECT 1 FROM meta WHERE k=?",
                                       (self._money_key(cid),)).fetchone() is not None
        except Exception:
            marked = False
        with self._lock:
            self._money[cid] = marked
            while len(self._money) > 2000:
                self._money.popitem(last=False)
        return marked

    def _hush_read(self, c, cid: str):
        """{"upto": last turn number, "erased": bool} or None."""
        row = c.execute("SELECT v FROM meta WHERE k=?", (self._hush_key(cid),)).fetchone()
        if row is None:
            return None
        try:
            d = json.loads(bytes(row[0]).decode("utf-8"))
            upto = d["upto"]
            if isinstance(upto, bool) or not isinstance(upto, int):
                return None
            return {"upto": upto, "erased": bool(d.get("erased"))}
        except Exception:
            return None

    def note_hush(self, cid, erased: bool = False) -> None:
        """The owner Forgot or Erased a fact that was said in `cid`
        (jarvis_auto_learn.forgotten_in): keep, in the record itself, that
        every message of it kept so far was already learned from - numbers
        only, never words. After a restart and "Continue this chat" those
        messages come back into the registry (_rehydrate), and without this
        the learner would propose the forgotten fact again. Nothing to keep
        for a chat that is not in the record (a temporary chat, history off).
        Never raises."""
        try:
            if not (isinstance(cid, str) and _CID.fullmatch(cid)) or not self.db_path.exists():
                return
            with self._lock, closing(self._connect()) as c:
                last = c.execute("SELECT MAX(idx) FROM turns WHERE conversation_id=?"
                                 " AND role='user'", (cid,)).fetchone()
                if last is None or last[0] is None:
                    return
                prev = self._hush_read(c, cid) or {"upto": -1, "erased": False}
                new = {"upto": max(int(last[0]), prev["upto"]),
                       "erased": bool(erased or prev["erased"])}
                with c:
                    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                              (self._hush_key(cid), json.dumps(new).encode("utf-8")))
        except Exception:
            pass

    def hush_floor(self, cid) -> Optional[dict]:
        """{"seq", "erased"} - registry turns of `cid` up to `seq` were
        already learned from before a Forget or Erase - or None."""
        with self._lock:
            got = self._hush_floor.get(cid)
            return dict(got) if got else None

    def live_upto(self, cid) -> Optional[int]:
        """The newest registry seq of `cid`, or None when it has no turn there."""
        with self._lock:
            seqs = [e["seq"] for (c, _h), e in self._live.items() if c == cid]
            return max(seqs) if seqs else None

    def live_turn(self, conversation_id, text) -> Optional[dict]:
        """The registry's entry for this message in this conversation, or
        None if this PC did not see it arrive live (or has forgotten it).
        `tainted` is true when the conversation read outside text at or
        before this turn."""
        if not (isinstance(conversation_id, str) and _CID.fullmatch(conversation_id)):
            return None
        if not isinstance(text, str) or not _norm(text):
            return None
        with self._lock:
            got = self._live.get((conversation_id, _hash(text)))
            if got is None:
                return None
            out = dict(got)
            if isinstance(out.get("voice_check"), dict):
                out["voice_check"] = dict(out["voice_check"])
            since = self._taint.get(conversation_id)
            out["tainted"] = since is not None and since <= out["seq"]
            return out

    def live_turn_any(self, text, skip_hushed: bool = False) -> Optional[dict]:
        """live_turn() for a message in ANY conversation: the newest entry
        with exactly these words, or None. For "said again" (jarvis_intake.
        note_said_again), whose caller - the learner - does not know which
        conversation it is reading.

        `skip_hushed`: leave out entries at or below their chat's hush floor
        (messages put back from the record that a Forget/Erase, or a fork
        point, says were already read - so a copy of a message in a fork
        cannot make the same words count a second time). The newest entry
        above every floor wins; the caller gets None if there is none."""
        if not isinstance(text, str) or not _norm(text):
            return None
        h = _hash(text)
        with self._lock:
            best = None
            for (cid, hh), entry in self._live.items():      # oldest first
                if hh != h:
                    continue
                if skip_hushed:
                    floor = self._hush_floor.get(cid)
                    if floor and entry["seq"] <= floor["seq"]:
                        continue
                best = (cid, entry)
            if best is None:
                return None
            cid, got = best
            out = dict(got)
            if isinstance(out.get("voice_check"), dict):
                out["voice_check"] = dict(out["voice_check"])
            since = self._taint.get(cid)
            out["tainted"] = since is not None and since <= out["seq"]
            return out

    def conversation_tainted(self, conversation_id, messages=None) -> bool:
        """Has any earlier turn of this conversation read outside text?
        `messages`: the request's messages as they arrived, for a
        conversation this process has not met (see _unknown_tainted). A
        request with no usable conversation id cannot be looked up: it is
        tainted when it carries any earlier turn. Fails closed."""
        if not (isinstance(conversation_id, str) and _CID.fullmatch(conversation_id)):
            return _earlier_user_messages(messages) != 0
        with self._lock:
            self._seed(conversation_id, messages)
            return conversation_id in self._taint

    # -- recording ----------------------------------------------------------
    def record_turn(self, body, *, lane: str = "", turn: Optional[dict] = None,
                    at: Optional[float] = None) -> dict:
        """_record_turn, and a save that fails is remembered and said (see
        _save_failed) before the error goes on to the caller, which has always
        caught it so that chat itself never fails."""
        try:
            return self._record_turn(body, lane=lane, turn=turn, at=at)
        except Exception as exc:
            kept = not (isinstance(body, dict) and body.get("temporary") is True
                        or isinstance(turn, dict) and turn.get("side_talk") is True)
            if kept and self.settings()["enabled"]:
                self._save_failed(exc)
            raise

    def _record_turn(self, body, *, lane: str = "", turn: Optional[dict] = None,
                     at: Optional[float] = None) -> dict:
        """Record one /api/chat request. `body` is the request as it arrived
        (with provenance, conversation_id and device); `turn` is what
        jarvis_agent.run_local_turn returned, or None when the answer was not
        made by it (a cloud lane, or the plain relay). Never raises for a bad
        body; returns {"recorded": bool, "why": ...}."""
        if not isinstance(body, dict):
            return {"recorded": False, "why": "not a chat request"}
        # A file the owner ATTACHED is never kept, and that is enforced HERE
        # rather than trusted from the caller (2026-10-30). The attachment is a
        # sibling field of the newest user message; it is taken off a COPY of
        # the request before ANY reading path below sees a message, so no
        # history row, title, live-turn hash or learner input can hold the
        # file's bytes - whatever a caller hands over. jarvis_agent strips the
        # same field before a model sees it, and jarvis_backup refuses to carry
        # a body either; this is the one place history is written, so it is the
        # one that has to be unconditional.
        body = dict(body)
        body["messages"] = strip_attachment_fields(body.get("messages"))
        self._housekeeping()
        live = _live_user_messages(body.get("messages"))
        if not live:
            return {"recorded": False, "why": "no user message"}
        now = self._clock()
        at = float(at) if isinstance(at, (int, float)) and not isinstance(at, bool) else now
        device = body.get("device") if body.get("device") in DEVICES else "unknown"
        cid = body.get("conversation_id")
        if not (isinstance(cid, str) and _CID.fullmatch(cid)):
            # An older app sends none. Its turns are kept together per app
            # and per day rather than lost or scattered one per request.
            cid = "untagged-" + device + "-" + time.strftime("%Y%m%d", time.localtime(at))
        turn = turn if isinstance(turn, dict) else None
        # `tools_read` (2026-12-19) names only the tools that read outside
        # text; a turn summary without it (the fixed-command path, an older
        # backend) still counts every tool that ran, as before.
        read_outside = bool(turn and (turn.get("tools_read") if "tools_read" in turn
                                      else turn.get("tools_ran")))
        # For view copies: 1 when the answer ran any tool or was written with
        # something the owner has saved (recalled facts, the about-you card,
        # project notes); 0 when the turn says neither; NULL when the turn does
        # not say (an older backend, a plain relay).
        used_saved = None
        if turn and "used_saved" in turn:
            used_saved = int(bool(turn.get("used_saved") or turn.get("tools_ran")))
        answer = turn.get("answer") if turn else None
        answer_kept = bool(turn and turn.get("finish_reason") and not turn.get("client_gone")
                           and isinstance(answer, str) and answer.strip())
        rows = self._live_rows(live)
        side_talk = bool(turn and turn.get("side_talk") is True)
        temporary = body.get("temporary") is True or side_talk
        if temporary:
            # temporary-chat.patch (the owner's decision, 2026-09-25): a
            # temporary chat is never kept. Its turns still go in the
            # live-turn registry below - a hash, never the words, in memory
            # only - so a tool that read outside text still marks the rest of
            # the conversation (the note-write card, jarvis_agent), but under
            # the provenance "temporary": if an app ever re-sent one of them
            # in a normal chat, automatic learning would make it a card
            # ("said in a temporary chat"), never a saved fact.
            rows = [(text, "temporary", None) for text, _prov, _vc in rows]
        # The live-turn registry is written for EVERY request, before the
        # switch is read: automatic learning trusts only turns this PC saw
        # arrive, whether or not history is kept (jarvis_auto_learn.py).
        # A conversation this process has not met is seeded first - from the
        # database as it was BEFORE this turn is written (G1).
        with self._lock:
            self._seed(cid, body.get("messages"))
        # The project this message was sent in (the id the apps send), for
        # filing a learned fact under it. Anything else is "no project".
        said_in = body.get("project")
        if not (isinstance(said_in, str) and re.fullmatch(r"[0-9a-f]{32}", said_in)):
            said_in = None
        self._note_live(cid, rows, device, read_outside, now, project=said_in)
        if turn and turn.get("money") is True:
            self.note_money(cid)
        if side_talk:
            return {"recorded": False, "why": SIDE_TALK_WHY}
        if temporary:
            return {"recorded": False, "why": TEMPORARY_WHY}
        aead, why = self._recording()
        if aead is None:
            return {"recorded": False, "why": why}
        # Feasibility I115, "Paste guard": masked HERE, after _note_live above
        # already hashed the ORIGINAL words (so live_turn()'s exact-hash
        # lookup for automatic learning still matches what the model was
        # actually shown this turn), and only now, right before the words
        # are written to the encrypted database for good.
        crisis = _crisis_turn(rows, turn)
        # The answer is kept too: it must not repeat what the guard takes out.
        if answer_kept and _paste_guard is not None:
            answer = _paste_guard.scrub_reply(answer, *[text for text, _p, _v in rows])
        rows = [(self._mask_for_storage(text), prov,
                 None if vc is None else json.dumps(vc, sort_keys=True))
                for text, prov, vc in rows]
        if not rows:
            return {"recorded": False, "why": "no words in the user message"}
        # Atlas Live marks each spoken message it sends (`live: true`, the
        # apps' JARVIS-API section 63): a conversation that starts with one
        # is a Live session in History.
        kind = "live" if any(isinstance(m, dict) and m.get("live") is True for m in live) \
            else "chat"
        # The write itself refuses a deleted chat, in the same transaction, so
        # an answer that was still running when the delete landed cannot bring
        # the chat back either.
        written = self._write_turn(aead, cid, rows, device, lane, read_outside, answer_kept,
                                   answer, at, now, kind=kind, crisis=crisis,
                                   used_saved=used_saved)
        self._save_worked()
        if written.get("recorded") and turn and turn.get("money") is True:
            self.note_money(cid, keep=True)
        return written

    def _live_rows(self, live) -> list:
        """[(words, provenance, voice check facts or None)] for the live
        message(s). A claimed "voice" turn uses up its transcript here, once:
        see _heard_facts."""
        rows = []
        for m in live:
            text, picture = _text_of(m.get("content"))
            prov = m.get("provenance")
            prov = prov if prov in PROVENANCES else "unknown"
            voice_check = None
            if picture and prov in ("typed", "voice", "suggestion"):
                # Only the owner's own words become "picture_caption". Pasted,
                # clipboard and shared text sent with a picture keep their
                # less-trusted tag, and a missing tag stays "unknown".
                prov = "picture_caption"
            elif prov == "voice":
                facts = self._heard_facts(text)
                if facts is None:
                    prov = "voice_unverified"
                else:
                    voice_check = dict(facts)
            if not text.strip() and not picture:
                continue
            rows.append((text, prov, voice_check))
        return rows

    def _mask_for_storage(self, text: str) -> str:
        """Feasibility I115, "Paste guard": a pasted password, PIN or
        one-time code, masked before these words are written to the
        encrypted database - never before now. By the time this runs, the
        model has already answered this turn on the ORIGINAL words (`turn`
        is what it returned), and _note_live above has already hashed the
        ORIGINAL words too, so this changes only what is kept, never what
        was seen. Without jarvis_paste_guard.py, or on any error inside it
        (which itself never raises - this is only for a missing module),
        the words are stored exactly as they were before this feature."""
        if _paste_guard is None:
            return text
        try:
            masked, _changed = _paste_guard.guard(text)
            return masked
        except Exception:
            return text

    def _write_turn(self, aead, cid, rows, device, lane, read_outside, answer_kept,
                    answer, at, now, *, kind: str = "chat", crisis: bool = False,
                    used_saved: Optional[int] = None) -> dict:
        lane = str(lane or "")[:200]
        kind = kind if kind in KINDS else "chat"
        with self._lock, closing(self._connect()) as c:
            with c:
                conv = c.execute("SELECT id FROM conversations WHERE id=?", (cid,)).fetchone()
                if conv is None and self._marked_gone(c, cid):
                    return {"recorded": False, "why": DELETED_WHY}
                nxt = c.execute("SELECT COALESCE(MAX(idx), -1) + 1 FROM turns"
                                " WHERE conversation_id=?", (cid,)).fetchone()[0]
                if conv is None:
                    title = CRISIS_TITLE if crisis else _title_from(rows)
                    c.execute("INSERT INTO conversations (id, title, started, updated, device,"
                              " kind, project) VALUES (?,?,?,?,?,?,?)",
                              (cid, self._seal(aead, title.encode("utf-8"),
                                               self._aad(cid, "title")), at, now, device, kind,
                               _active_project_id()))
                elif crisis:
                    # A crisis turn later in a chat: from now on the chat is
                    # titled "A difficult moment" - never the owner's words.
                    c.execute("UPDATE conversations SET title=? WHERE id=?",
                              (self._seal(aead, CRISIS_TITLE.encode("utf-8"),
                                          self._aad(cid, "title")), cid))
                if conv is not None and rows[0][1] == "shared" and len(rows) > 1:
                    # A shared message already recorded with the turn before
                    # (that turn failed, so the app re-sent it next to this one).
                    last = c.execute("SELECT idx, text, provenance FROM turns WHERE"
                                     " conversation_id=? AND role='user'"
                                     " ORDER BY idx DESC LIMIT 1", (cid,)).fetchone()
                    if last and last[2] == "shared":
                        try:
                            same = self._open(aead, last[1], self._aad(cid, last[0])) \
                                == rows[0][0].encode("utf-8")
                        except Exception:
                            same = False
                        if same:
                            rows = rows[1:]
                for text, prov, voice_check in rows:
                    c.execute("INSERT INTO turns (conversation_id, idx, at, role, provenance,"
                              " device, lane, read_outside, answer_kept, voice_check, text,"
                              " used_saved) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                              (cid, nxt, at, "user", prov, device, lane, int(read_outside),
                               int(answer_kept), voice_check,
                               self._seal(aead, text.encode("utf-8"), self._aad(cid, nxt)),
                               used_saved))
                    nxt += 1
                if answer_kept:
                    c.execute("INSERT INTO turns (conversation_id, idx, at, role, provenance,"
                              " device, lane, read_outside, answer_kept, voice_check, text,"
                              " used_saved) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                              (cid, nxt, now, "assistant", None, device, lane,
                               int(read_outside), 1, None,
                               self._seal(aead, answer.encode("utf-8"), self._aad(cid, nxt)),
                               used_saved))
                c.execute("UPDATE conversations SET updated=?, device=? WHERE id=?",
                          (now, device, cid))
                # Step 4's writer for a chat that began BEFORE the owner entered
                # Project Mode: it joins the project once, and a project already
                # recorded is never overwritten.
                _fill_project(c, cid)
        return {"recorded": True, "conversation_id": cid, "answer_kept": answer_kept}

    # -- a customer-support chat (jarvis_support.py) -------------------------
    def record_support(self, cid, title, rows) -> dict:
        """Keep a finished customer-support chat as ONE conversation of its
        own: every row role "support" (never "user", so the learner never
        reads a word of it - jarvis_intake.owner_turns reads role "user"
        only), each with its author as `provenance` (SUPPORT_PROVENANCES),
        read_outside true (the company's words are outside text, so the
        whole record is tainted) and answer_kept false. It never touches the
        live-turn registry: nothing here was said to Atlas by the owner.
        Encrypted like every other turn; a pasted password or code in any
        row is masked first (_mask_for_storage). Writing the same chat
        again replaces it (a Resume after a pause ends in one record)."""
        return self._record_whole(cid, title or "Support chat", rows, kind="support",
                                  role="support", provenances=SUPPORT_PROVENANCES,
                                  max_rows=SUPPORT_MAX_ROWS)

    # -- a chatbot conversation or comparison (jarvis_chatbot*.py) ----------
    def record_chatbot(self, cid, title, rows, *, kind: str = "chatbot") -> dict:
        """Keep a finished conversation Atlas had with another AI chatbot
        (kind "chatbot") or a whole comparison (kind "compare") as ONE
        conversation of its own - the owner's decision of 2026-09-28 ("Chats
        with other AIs and comparisons are kept in History, encrypted, marked
        as outside text, never learned from, never read aloud"). Exactly the
        shape of a support record: every row role "chatbot" (never "user" -
        the learner reads role "user" only, so no word of it is ever learned
        from), its author as `provenance` (CHATBOT_PROVENANCES), read_outside
        true (the chatbot's replies are outside text, so the whole record is
        tainted), answer_kept false, never in the live-turn registry. Neither
        app offers "Continue this chat" on it. Writing the same id again
        replaces it."""
        kind = kind if kind in ("chatbot", "compare") else "chatbot"
        return self._record_whole(cid, title or ("Comparison" if kind == "compare"
                                                 else "Chat with a chatbot"),
                                  rows, kind=kind, role="chatbot",
                                  provenances=CHATBOT_PROVENANCES,
                                  max_rows=CHATBOT_MAX_ROWS)

    def _record_whole(self, cid, title, rows, **how) -> dict:
        try:
            out = self._write_whole(cid, title, rows, **how)
        except Exception as exc:
            self._save_failed(exc)
            raise
        if out.get("recorded"):
            self._save_worked()
        return out

    def _write_whole(self, cid, title, rows, *, kind, role, provenances, max_rows) -> dict:
        """record_support and record_chatbot: one finished record, all
        outside text, written whole (the same id again replaces it)."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)):
            return {"recorded": False, "why": "not a conversation id"}
        aead, why = self._recording()
        if aead is None:
            return {"recorded": False, "why": why}
        clean = []
        for r in list(rows or [])[:max_rows]:
            if not isinstance(r, dict):
                continue
            prov = r.get("provenance")
            prov = prov if prov in provenances else f"{role}_note"
            text = self._mask_for_storage(str(r.get("text") or ""))
            try:
                at = float(r.get("at") or self._clock())
            except (TypeError, ValueError):
                at = self._clock()
            if text.strip():
                clean.append((prov, text, at))
        if not clean:
            return {"recorded": False, "why": "nothing was said"}
        now = self._clock()
        title = str(title)[:TITLE_CHARS]
        with self._lock, closing(self._connect()) as c:
            with c:
                self._drop(c, [cid])
                c.execute("INSERT INTO conversations (id, title, started, updated, device, kind)"
                          " VALUES (?,?,?,?,?,?)",
                          (cid, self._seal(aead, title.encode("utf-8"),
                                           self._aad(cid, "title")), clean[0][2], now, "pc",
                           kind))
                for idx, (prov, text, at) in enumerate(clean):
                    c.execute("INSERT INTO turns (conversation_id, idx, at, role, provenance,"
                              " device, lane, read_outside, answer_kept, voice_check, text)"
                              " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                              (cid, idx, at, role, prov, "pc", "", 1, 0, None,
                               self._seal(aead, text.encode("utf-8"), self._aad(cid, idx))))
        return {"recorded": True, "conversation_id": cid, "rows": len(clean)}

    # -- reading ------------------------------------------------------------
    def status(self) -> dict:
        st = self.settings()
        aead, why = self._recording()
        problem = self._save_problem
        if aead is not None and problem is not None:
            # The last save failed: saying "recording" would not be true.
            aead, why = None, (f"new chats are not being saved: {problem['why']}. Atlas tries "
                               f"again with every message")
        return {"enabled": st["enabled"], "recording": aead is not None, "why_not": why,
                "waiting": state()["waiting"], "keep_days": st["keep_days"],
                "undo_minutes": st.get("undo_minutes", UNDO_DEFAULT),
                "encrypted": True}

    def _keeping(self) -> dict:
        """Whether NEW messages are being kept right now - the small answer
        "Continue this chat" needs (the owner, 2026-09-29): the same
        `enabled` / `recording` / `why_not` the list already carries, nothing
        more. Never raises: a history that cannot say reads as not recording."""
        try:
            st = self.status()
            return {"enabled": bool(st["enabled"]), "recording": bool(st["recording"]),
                    "why_not": str(st["why_not"] or "")}
        except Exception as exc:  # noqa: BLE001 - a read that must not break the chat
            return {"enabled": False, "recording": False,
                    "why_not": f"the chat history could not be checked ({type(exc).__name__})"}

    def list(self, limit=LIST_DEFAULT, before=None, kind=None, tag=None,
             archived=False) -> dict:
        """One page of the History list, newest first. `kind`: only that
        kind (KINDS) - "Live only" in both apps; anything else is ignored.
        `tag`: an int (only that tag's chats) or "none" (untagged); anything
        else is ignored. `archived`: False (the default) lists only the chats
        that are NOT archived - the list both apps have always shown - and
        True lists only the archived ones, the apps' "Archived" view. The two
        are never mixed, and every row says which one it is with `archived`."""
        self._housekeeping()
        out = self.status()
        out["conversations"] = []
        try:
            limit = max(1, min(LIST_MAX, int(limit)))
        except (TypeError, ValueError):
            limit = LIST_DEFAULT
        if not self.db_path.exists():
            return out
        try:
            aead = self._cipher()
        except KeyUnavailable as exc:
            # Titles cannot be opened; say why rather than show blanks.
            out["why_not"] = out["why_not"] or str(exc)
            return out
        sql = ("SELECT " + _conv_cols("c") + ","
               " (SELECT COUNT(*) FROM turns t WHERE t.conversation_id=c.id),"
               " (SELECT COUNT(*) FROM turns t WHERE t.conversation_id=c.id AND"
               "   t.provenance IN ('voice','voice_unverified')),"
               " (SELECT COUNT(*) FROM turns t WHERE t.conversation_id=c.id AND"
               "   t.read_outside=1)"
               " FROM conversations c")
        # Paging by whole seconds (`updated` goes out as one, and comes back
        # as `before`). A page never splits a second: when its last row shares
        # a second with rows the LIMIT cut off, those rows join this page. So
        # `before` can safely mean "strictly older seconds" - nothing is
        # skipped and nothing repeats (chat history audit, 2026-09-24: rows in
        # the boundary's second used to be skipped).
        where, args = [], []
        if isinstance(before, (int, float)) and not isinstance(before, bool) \
                and math.isfinite(before):
            where.append("c.updated < ?")
            args.append(float(math.floor(before)))
        kind = kind if kind in KINDS else None
        if kind is not None:
            where.append("COALESCE(c.kind, 'chat') = ?")
            args.append(kind)
        out["kind"] = kind
        tag = _tag_filter(tag)
        tag_sql, tag_args = _tag_where(tag)
        if tag_sql:
            where.append(tag_sql)
            args += tag_args
        # Archived chats (2026-10-30): the ordinary list is "not archived" and
        # `archived=1` is the archive, so a chat appears in exactly ONE of the
        # two lists - never both, never neither.
        where.append("c.archived_at IS NOT NULL" if archived else "c.archived_at IS NULL")
        clause = (" WHERE " + " AND ".join(where)) if where else ""
        with self._lock, closing(self._connect()) as c:
            rows = c.execute(sql + clause + " ORDER BY c.updated DESC, c.id DESC LIMIT ?",
                             args + [limit]).fetchall()
            if len(rows) == limit:
                sec = math.floor(rows[-1][CONV_COLS.index("updated")] or 0)
                have = {r[0] for r in rows}
                extra = " AND COALESCE(c.kind, 'chat') = ?" if kind is not None else ""
                if tag_sql:
                    extra += " AND " + tag_sql
                # The same archive filter, so the rows that share this page's
                # last second cannot leak in from the other list.
                extra += (" AND c.archived_at IS NOT NULL" if archived
                          else " AND c.archived_at IS NULL")
                rest = c.execute(sql + " WHERE c.updated >= ? AND c.updated < ?" + extra
                                 + " ORDER BY c.updated DESC, c.id DESC",
                                 [float(sec), float(sec + 1)]
                                 + ([kind] if kind is not None else [])
                                 + tag_args).fetchall()
                rows += [r for r in rest if r[0] not in have]
            merged = self._merged_ids(c)
        nc = len(CONV_COLS)
        for r in rows:
            cv = _conv_named(r)
            n, voice, outside = r[nc:nc + 3]
            row = _row(
                cv["id"], self._title(aead, cv["id"], cv["title"]), cv["started"],
                cv["updated"], n, cv["device"], bool(voice), bool(outside),
                cv["kind"], cv["project"], cv["tag_id"], cv["pinned"], cv["pinned_at"],
                cv["archived_at"])
            # Made by a merge that "Undo merge" can still take back (2026-12-12).
            # Always present, so an older app simply ignores it.
            row["merged"] = cv["id"] in merged
            out["conversations"].append(row)
        return out

    def last_answers(self, limit=20, days=14) -> dict:
        """For the Needs input list (jarvis_answer_buttons.needs_input): each
        of the newest chats that can be continued and ENDS on Atlas's answer,
        with that answer's words. Only the last line of each is opened."""
        self._housekeeping()
        out = {"chats": [], "why": "", "hidden": False}
        if _private_view()["locked"]:
            out.update(hidden=True, why="Your private lists are hidden. Press Show first.")
            return out
        if not self.db_path.exists():
            return out
        try:
            aead = self._cipher()
        except KeyUnavailable as exc:
            out["why"] = str(exc)
            return out
        since = self._clock() - max(1, int(days)) * 86400
        kinds = sorted(CONTINUABLE)
        with self._lock, closing(self._connect()) as c:
            rows = c.execute(
                "SELECT c.id, c.title, c.updated, t.idx, t.role, t.text FROM conversations c"
                " JOIN turns t ON t.conversation_id=c.id AND t.idx=("
                "   SELECT MAX(idx) FROM turns WHERE conversation_id=c.id)"
                " WHERE c.archived_at IS NULL AND c.updated >= ?"
                f"   AND COALESCE(c.kind, 'chat') IN ({','.join('?' * len(kinds))})"
                " ORDER BY c.updated DESC LIMIT ?",
                [since, *kinds, max(1, int(limit))]).fetchall()
        for cid, title_blob, updated, idx, role, blob in rows:
            if role != "assistant":
                continue
            title = self._title(aead, cid, title_blob)
            if title == CRISIS_TITLE:
                continue
            try:
                text = self._open(aead, blob, self._aad(cid, idx)).decode("utf-8")
            except Exception:
                continue
            out["chats"].append({"id": cid, "title": title, "at": int(updated or 0),
                                 "text": text})
        return out

    def recent_own_words(self, limit=60, days=90) -> dict:
        """For Loose ends (jarvis_loose_ends): the newest chats that can be
        continued, with the lines the owner typed or spoke themself - never
        pasted, shared or suggested words - and, for the chat's last message
        when it is the owner's, whether an answer was kept and which model was
        asked."""
        self._housekeeping()
        out = {"chats": [], "why": "", "hidden": False}
        if _private_view()["locked"]:
            out.update(hidden=True, why="Your private lists are hidden. Press Show first.")
            return out
        if not self.db_path.exists():
            return out
        try:
            aead = self._cipher()
        except KeyUnavailable as exc:
            out["why"] = str(exc)
            return out
        since = self._clock() - max(1, int(days)) * 86400
        kinds = sorted(CONTINUABLE)
        with self._lock, closing(self._connect()) as c:
            convs = c.execute(
                "SELECT id, title, updated FROM conversations"
                " WHERE archived_at IS NULL AND updated >= ?"
                f"   AND COALESCE(kind, 'chat') IN ({','.join('?' * len(kinds))})"
                " ORDER BY updated DESC LIMIT ?",
                [since, *kinds, max(1, int(limit))]).fetchall()
            found = []
            for cid, title_blob, updated in convs:
                rows = c.execute(
                    "SELECT idx, at, role, provenance, lane, answer_kept, text FROM turns"
                    " WHERE conversation_id=? ORDER BY idx", (cid,)).fetchall()
                found.append((cid, title_blob, updated, rows))
        for cid, title_blob, updated, rows in found:
            title = self._title(aead, cid, title_blob)
            if title == CRISIS_TITLE or not rows:
                continue
            last_idx = rows[-1][0]
            lines = []
            for idx, at, role, prov, lane, kept, blob in rows:
                if role != "user" or prov not in ("typed", "voice"):
                    continue
                try:
                    text = self._open(aead, blob, self._aad(cid, idx)).decode("utf-8")
                except Exception:
                    continue
                lines.append({"idx": int(idx), "text": text, "at": int(at or 0),
                              "last": idx == last_idx, "answer_kept": bool(kept),
                              "lane": str(lane or "")})
            out["chats"].append({"id": cid, "title": title, "at": int(updated or 0),
                                 "lines": lines})
        return out

    def _title(self, aead, cid, blob) -> str:
        try:
            return self._open(aead, blob, self._aad(cid, "title")).decode("utf-8")
        except Exception:
            return "(this title could not be opened)"

    def get(self, cid):
        """The whole conversation, or None if there is no such one. Raises
        KeyUnavailable when it cannot be opened. `kind` says what it is,
        `continuable` whether the apps may offer "Continue this chat" on it
        (CONTINUABLE, and not a chat titled "A difficult moment"), and
        `continue_why` why not when they may not. `history` says whether new
        messages are being kept (`enabled`, `recording`, `why_not`), so
        "Continue this chat" can warn when they will not be. `archived` says
        whether the chat is in the archive (2026-10-30) - always present, so
        an app can tell a chat put away from one still in the list."""
        self._housekeeping()
        if not (isinstance(cid, str) and _CID.fullmatch(cid)) or not self.db_path.exists():
            return None
        with self._lock, closing(self._connect()) as c:
            got = c.execute(f"SELECT {_conv_cols()} FROM conversations WHERE id=?",
                            (cid,)).fetchone()
            if got is None:
                return None
            conv = _conv_named(got)
            rows = c.execute("SELECT idx, at, role, provenance, read_outside, answer_kept,"
                             " text, used_saved FROM turns WHERE conversation_id=? ORDER BY idx",
                             (cid,)).fetchall()
        aead = self._cipher()
        turns = []
        for idx, at, role, prov, outside, kept, blob, saved in rows:
            try:
                text = self._open(aead, blob, self._aad(cid, idx)).decode("utf-8")
            except Exception:
                text = "(this line could not be opened)"
            t = {"idx": int(idx), "role": role, "text": text, "at": int(at or 0)}
            if role == "support":
                # A customer-support chat (record_support): who wrote it.
                t.update(provenance=prov or "support_note", read_outside=True)
            elif role == "chatbot":
                # A chatbot conversation or comparison (record_chatbot): who
                # wrote it. Outside text as a whole, like a support record.
                t.update(provenance=prov or "chatbot_note", read_outside=True)
            elif role == "user":
                t.update(provenance=prov or "unknown", read_outside=bool(outside),
                         answer_kept=bool(kept))
            if role == "assistant" and saved is not None:
                t["used_saved"] = bool(saved)          # absent: no note
            turns.append(t)
        kind = conv["kind"] if conv["kind"] in KINDS else "chat"
        title = self._title(aead, cid, conv["title"])
        crisis = kind in CONTINUABLE and title == CRISIS_TITLE
        marks, markable, mark_why = self._marks_view(cid, aead, kind, crisis, len(rows))
        return {"id": cid, "title": title, "history": self._keeping(),
                "tainted": any(bool(r[4]) for r in rows), "turns": turns,
                "kind": kind, "project": conv["project"] or None,
                "tag_id": _tag_id(conv["tag_id"]), "pinned": bool(conv["pinned"]),
                "pinned_at": int(conv["pinned_at"]) if conv["pinned_at"] else None,
                "archived": bool(conv["archived_at"]),
                "started": int(conv["started"] or 0), "updated": int(conv["updated"] or 0),
                "continuable": kind in CONTINUABLE and not crisis,
                "continue_why": (CRISIS_CONTINUE_WHY if crisis
                                 else "" if kind in CONTINUABLE else CONTINUE_WHY[kind]),
                # "Fork from here" (section 110): the same chats Continue
                # works on, and `fork_why` in words when it does not.
                "forkable": kind in CONTINUABLE and not crisis,
                "fork_why": (FORK_WHY_CRISIS if crisis
                             else "" if kind in CONTINUABLE else FORK_WHY_KIND),
                # "New section here" (section 106): the marked turn numbers,
                # whether the apps may offer the button, and why not in words.
                "marks": marks, "markable": markable, "mark_why": mark_why,
                # Pinned messages (section 18.8): the turn numbers pinned in
                # this chat, so both apps draw "Pinned" beside each one.
                "pinned_turns": self._pinned_turns(cid),
                # Branch chats (section 18.12).
                **self.branch_info(cid)}

    def search(self, query, limit=SEARCH_DEFAULT, kind=None) -> dict:
        """Search what was said in the kept conversations (GET
        /api/history/search, docs/JARVIS-API.md section 71; the owner's
        choice of 2026-09-28, under their answer of 2026-09-27: "A search
        box in History for the owner's own old chats is allowed now (shown
        on screen only; nothing saved, nothing handed to the AI)").

        UNLOCK AND SCAN, IN MEMORY, FOR EACH SEARCH. Every turn is opened
        with the key, compared with the search words, and dropped. There is
        NO search index - not FTS5, not a word list, not a cache between
        searches: an index would be a plain-text copy of the chats on disk,
        beside the encrypted one, and "encrypted or not kept" (ARCHITECTURE
        section 5) allows no such thing. The search words are not written
        anywhere, not logged and not audited; nothing in this method writes
        to the database except the keep-period sweep list() already runs.

        The words are matched as the owner typed them, each one anywhere in
        the conversation (so "dentist tuesday" finds a chat that says both,
        in any order, in any message), case ignored. Newest conversations
        first; at most `limit` of them come back, and `more` says there
        were others. The scan stops at SEARCH_SCAN_MAX conversations or
        SEARCH_SECONDS, whichever comes first, and `partial` says so.

        What it reaches is exactly what the History list shows: what is
        still kept. A temporary chat was never kept, so it is never found.
        A chat put away in the archive (2026-10-30) IS still kept, so a
        search still finds it; its row says `archived: true`, and the apps
        may show it with that mark. With history OFF the kept conversations
        are still searched, as the list still lists them - and nothing new is
        kept by searching.

        `kind` (one of KINDS; anything else is ignored) searches only that
        kind, so "Live only" and a typed search combine (the second chat
        audit, 2026-09-28, finding 8: the search used to return every kind
        while the filter still said "Live only").

        Returns status() plus {"query_ok", "kind", "conversations": [a list() row
        plus "snippet" and "hits"], "more", "partial", "searched"}; or, for
        search words that are too short or too long, {"query_ok": false,
        "why": "<plain sentence>"} and no conversation."""
        self._housekeeping()
        out = self.status()
        kind = kind if kind in KINDS else None
        out.update(query_ok=True, why="", conversations=[], more=False,
                   partial=False, searched=0, kind=kind)
        terms, why = search_terms(query)
        if terms is None:
            out.update(query_ok=False, why=why)
            return out
        try:
            limit = max(1, min(SEARCH_MAX, int(limit)))
        except (TypeError, ValueError):
            limit = SEARCH_DEFAULT
        if not self.db_path.exists():
            return out
        try:
            aead = self._cipher()
        except KeyUnavailable as exc:
            out["why_not"] = out["why_not"] or str(exc)
            return out
        found = []
        jarvis_sqlite.ensure_schema(self.db_path, self._create_schema)
        # ONE connection for the whole search (Optimization 4.1: "where a
        # single request performs multiple reads on one DB, reuse the
        # connection for the call"). Before this, one search opened two
        # connections and ran the schema statements twice; measured on this
        # tree, 2 opens and 10 CREATEs per search, and 1 open + 0 CREATEs
        # after the first. The lock is still held only for the list query -
        # the scan below decrypts and matches in memory and must not block a
        # turn being written on another thread for SEARCH_SECONDS.
        with jarvis_sqlite.session(self.db_path) as c:
            with self._lock:
                convs = c.execute(
                    "SELECT " + _conv_cols("c") + " FROM conversations c"
                    + (" WHERE COALESCE(c.kind, 'chat') = ?" if kind is not None else "")
                    + " ORDER BY c.updated DESC, c.id DESC LIMIT ?",
                    ([kind] if kind is not None else []) + [SEARCH_SCAN_MAX + 1]).fetchall()
            if len(convs) > SEARCH_SCAN_MAX:
                convs = convs[:SEARCH_SCAN_MAX]
                out["partial"] = True
            rx = [re.compile(re.escape(t), re.IGNORECASE) for t in terms]
            deadline = time.monotonic() + SEARCH_SECONDS
            for n, conv_row in enumerate(convs):
                cv = _conv_named(conv_row)
                cid, title_blob, started, updated = cv["id"], cv["title"], cv["started"], cv["updated"]
                device, rkind, project, tid = cv["device"], cv["kind"], cv["project"], cv["tag_id"]
                pin = cv["pinned"]
                pin_at = cv["pinned_at"]
                if time.monotonic() > deadline:
                    out["partial"] = True
                    break
                out["searched"] = n + 1
                rows = c.execute(
                    "SELECT idx, at, role, provenance, read_outside, text FROM turns"
                    " WHERE conversation_id=? ORDER BY idx", (cid,)).fetchall()
                title = self._title(aead, cid, title_blob)
                texts = []   # (role, at, words) - only while this conversation is looked at
                voice = outside = False
                for idx, at, role, prov, ro, blob in rows:
                    voice = voice or prov in ("voice", "voice_unverified")
                    outside = outside or bool(ro)
                    try:
                        words = self._open(aead, blob, self._aad(cid, idx)).decode("utf-8")
                    except Exception:
                        continue
                    texts.append((role, at, words))
                hit = _conversation_hit(rx, title, texts)
                texts = None
                if hit is None:
                    continue
                if len(found) >= limit:
                    out["more"] = True
                    break
                snippet, hits = hit
                row = _row(cid, title, started, updated, len(rows), device, voice, outside,
                           rkind, project, tid, pin, pin_at, cv["archived_at"])
                row.update(snippet=snippet, hits=hits)
                found.append(row)
        out["conversations"] = found
        return out

    def brief(self, cid) -> Optional[dict]:
        """One conversation's title, kind and when it was last added to -
        no message is opened. For "Erase the words"'s "Also delete the chat
        it came from" (the chat audit, 2026-09-28), which names the chat
        before asking. None when there is no such conversation; raises
        KeyUnavailable when its title cannot be opened."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)) or not self.db_path.exists():
            return None
        with self._lock, closing(self._connect()) as c:
            row = c.execute(f"SELECT {_conv_cols()} FROM conversations WHERE id=?",
                            (cid,)).fetchone()
        if row is None:
            return None
        cv = _conv_named(row)
        aead = self._cipher()
        return {"id": cid, "title": self._title(aead, cid, cv["title"]),
                "updated": int(cv["updated"] or 0),
                "kind": cv["kind"] if cv["kind"] in KINDS else "chat",
                "tag_id": _tag_id(cv["tag_id"])}

    # -- "New section here" (docs/OVERNIGHT-TAGS-DESIGN.md section 5, section 106) --
    @staticmethod
    def _marks_clean(v) -> list:
        """A stored/decoded marker list as sorted unique whole numbers >= 0,
        at most MARK_MAX. Anything else is dropped."""
        if not isinstance(v, list):
            return []
        return sorted({int(x) for x in v if _is_int(x) and 0 <= x <= _INT64_MAX})[:MARK_MAX]

    def _marks_read(self, c, aead, cid: str) -> list:
        """The chat's marker numbers, opened. [] when it has none. Raises when
        a stored value will not open - never guesses."""
        row = c.execute("SELECT v FROM marks WHERE conversation_id=?", (cid,)).fetchone()
        if row is None:
            return []
        return self._marks_clean(json.loads(
            self._open(aead, row[0], self._aad(cid, "marks")).decode("utf-8")))

    def _marks_write(self, c, aead, cid: str, marks: list) -> None:
        """Seal and store the list; an empty list removes the row."""
        marks = self._marks_clean(marks)
        if not marks:
            c.execute("DELETE FROM marks WHERE conversation_id=?", (cid,))
            return
        c.execute("INSERT OR REPLACE INTO marks (conversation_id, v) VALUES (?, ?)",
                  (cid, self._seal(aead, json.dumps(marks).encode("utf-8"),
                                   self._aad(cid, "marks"))))

    def _marks_raw(self, c, cid: str):
        """The sealed row exactly as stored (take_out holds it so), or None."""
        row = c.execute("SELECT v FROM marks WHERE conversation_id=?", (cid,)).fetchone()
        return None if row is None else bytes(row[0])

    @staticmethod
    def _mark_block(kind: str, crisis: bool, turns: int) -> str:
        """"" when a chat of this kind and length may have section breaks,
        else the plain sentence saying why not (the same test as `forkable`,
        plus the 10-turn floor)."""
        if crisis:
            return MARK_WHY_CRISIS
        if kind not in CONTINUABLE:
            return MARK_WHY_KIND
        if turns < MARK_MIN_TURNS:
            return MARK_WHY_SHORT
        return ""

    def _marks_view(self, cid, aead, kind, crisis, turns) -> tuple:
        """(marks, markable, mark_why) for GET /api/history/conversation."""
        why = self._mark_block(kind, crisis, turns)
        try:
            with closing(self._connect()) as c:
                marks = self._marks_read(c, aead, cid)
        except Exception:
            marks = []
        return marks, not why, why

    def set_mark(self, cid, idx, on) -> tuple:
        """POST /api/history/mark: put a "New section" divider above turn
        `idx` of chat `cid` (on=True), or take it away (on=False). (http code,
        answer). Idempotent both ways. View-only: no turn is touched and no
        model, learner or memory hears of it. No card; works while recording is
        switched off (it marks an already-kept chat); needs the key."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)) or not _is_int(idx) \
                or idx < 0 or idx > _INT64_MAX or not isinstance(on, bool):
            return 400, _mark_fail("bad_request")
        aead, why = self._tag_cipher()
        if aead is None:
            return 503, _mark_fail("bad_request",
                                   _off_message(why, "The section break was not saved."))
        if not self.db_path.exists():
            return 404, _mark_fail("not_found")
        with self._lock, closing(self._connect()) as c:
            got = c.execute(f"SELECT {_conv_cols()} FROM conversations WHERE id=?",
                            (cid,)).fetchone()
            if got is None:
                return 404, _mark_fail("not_found")
            conv = _conv_named(got)
            kind = conv["kind"] if conv["kind"] in KINDS else "chat"
            crisis = kind in CONTINUABLE and self._title(aead, cid, conv["title"]) == CRISIS_TITLE
            n = c.execute("SELECT COUNT(*) FROM turns WHERE conversation_id=?",
                          (cid,)).fetchone()[0]
            block = self._mark_block(kind, crisis, int(n))
            if block:
                return 409, dict(_mark_fail("not_markable", block), mark_why=block)
            try:
                marks = self._marks_read(c, aead, cid)
            except Exception:
                return 503, _mark_fail("bad_request", "The section breaks could not be "
                                       "opened, so nothing was changed.")
            exists = c.execute("SELECT 1 FROM turns WHERE conversation_id=? AND idx=?",
                               (cid, idx)).fetchone() is not None
            if not exists and not (not on and idx in marks):
                return 400, _mark_fail("bad_request")
            if on:
                if idx not in marks:
                    if len(marks) >= MARK_MAX:
                        return 409, _mark_fail("too_many_marks")
                    marks = sorted(marks + [idx])
            else:
                marks = [m for m in marks if m != idx]
            with c:
                self._marks_write(c, aead, cid, marks)
        return 200, {"ok": True, "id": cid, "idx": idx, "on": on, "marks": marks}

    # -- what jarvis_tag_suggest.py needs (docs/OVERNIGHT-TAGS-DESIGN.md, section 104) --
    #
    # The ONE place chat words are opened for the overnight tag suggestion, so
    # the rules about which chats may be read live beside the key, not in the
    # module that talks to the model. Nothing here writes a word anywhere.
    SUGGEST_META = ("tag_suggest_on", "tag_suggest_day", "tag_suggest_denied_streak",
                    "tag_suggest_paused", "tag_suggest_declined", "tag_suggest_offered",
                    "tag_suggest_looked")
    SUGGEST_MIN_TURNS = 2
    #: How long a kept chat must have been quiet before the overnight tag
    #: suggester may read it. This is the DEFAULT, not the only number:
    #: _min_age() reads jarvis-framework.toml's [chat]
    #: tag_suggest_quiet_minutes (whole minutes) and falls back to this one
    #: when the key is absent, unreadable or nonsense. 0 there means no
    #: waiting at all - a chat is old enough as soon as it exists; the other
    #: rules in suggest_candidates still apply to it.
    SUGGEST_MIN_AGE = 30 * 60
    SUGGEST_USER_MSGS = 6
    SUGGEST_SCAN = 500

    def _min_age(self) -> float:
        """How long a kept chat must have been quiet, in seconds: this class's
        own SUGGEST_MIN_AGE (30 minutes), or the owner's own number of minutes
        from the settings file. Nothing over a day is a window worth reading;
        a negative value is the default."""
        return _int_cfg("tag_suggest_quiet_minutes",
                        int(self.SUGGEST_MIN_AGE // 60), 0, 24 * 60) * 60.0

    def meta_get(self, key: str) -> str:
        """One of SUGGEST_META, as text ("" when unset). Opaque values only:
        a switch, a date, a count, chat ids. Any other key is refused."""
        if key not in self.SUGGEST_META:
            raise KeyError(key)
        if not self.db_path.exists():
            return ""
        with self._lock, closing(self._connect()) as c:
            row = c.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
        return "" if row is None else bytes(row[0]).decode("utf-8", "replace")

    def meta_put(self, key: str, value: str) -> None:
        if key not in self.SUGGEST_META:
            raise KeyError(key)
        with self._lock, closing(self._connect()) as c:
            with c:
                c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                          (key, str(value).encode("utf-8")))

    def tag_names(self) -> list:
        """[(id, name)] of the owner's tags, or [] when they cannot be read
        (no key, nothing to open). Names are the owner's words; the caller
        keeps them in memory for one pass only."""
        aead, _why = self._tag_cipher()
        if aead is None or not self.db_path.exists():
            return []
        try:
            with self._lock, closing(self._connect()) as c:
                reg = self._load_tags(c, aead)
        except Exception:
            return []
        return [(t["id"], t["name"]) for t in reg["tags"]]

    def chat_state(self, cid) -> Optional[dict]:
        """{"tag_id": int | None} for a kept chat, or None when it is gone."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)) or not self.db_path.exists():
            return None
        with self._lock, closing(self._connect()) as c:
            row = c.execute("SELECT tag_id FROM conversations WHERE id=?", (cid,)).fetchone()
        return None if row is None else {"tag_id": _tag_id(row[0])}

    def suggest_candidates(self, *, exclude=(), limit: int = 5,
                           now: Optional[float] = None) -> dict:
        """Up to `limit` kept chats the overnight tagger may read, newest
        first: {"ok", "why", "chats": [{"id", "title", "updated", "texts"}]}.
        `texts`: the owner's first SUGGEST_USER_MSGS own typed or spoken
        messages, opened - never an answer, never another chat.

        A chat qualifies only if ALL of these hold: it has no tag; it is an
        ordinary chat (not live, support, chatbot or comparison); it is not
        titled "A difficult moment" and none of its first messages trips the
        crisis check (the same _crisis_turn that titles a chat that way); no
        turn read outside text (read_outside) and every message of the owner's
        was typed or spoken (never shared, pasted, clipboard or a picture
        caption); it has at least 2 turns and has been quiet for longer than the
        quiet window (30 minutes by default; the settings file's [chat]
        tag_suggest_quiet_minutes decides it); it is not under a Forget/Erase
        hush and is not marked as having
        added up bank spending; and its id is not in `exclude`. Needs history
        to be ON and the key (this READS chat words): otherwise ok is False and
        nothing is opened."""
        out = {"ok": False, "why": "", "chats": []}
        aead, why = self._recording()
        if aead is None:
            out["why"] = why
            return out
        out["ok"] = True
        if not self.db_path.exists():
            return out
        now = float(now) if isinstance(now, (int, float)) and not isinstance(now, bool) \
            else self._clock()
        skip = set(exclude or ())
        with self._lock, closing(self._connect()) as c:
            rows = c.execute(
                "SELECT id, title, updated FROM conversations WHERE tag_id IS NULL"
                " AND COALESCE(kind, 'chat') = 'chat' AND updated < ?"
                " ORDER BY updated DESC, id DESC LIMIT ?",
                (now - self._min_age(), self.SUGGEST_SCAN)).fetchall()
            for cid, title_blob, updated in rows:
                if len(out["chats"]) >= max(0, int(limit)):
                    break
                if cid in skip or not _CID.fullmatch(cid):
                    continue
                if self._hush_read(c, cid) is not None:
                    continue
                if c.execute("SELECT 1 FROM meta WHERE k=?",
                             (self._money_key(cid),)).fetchone() is not None:
                    continue
                n = c.execute("SELECT COUNT(*) FROM turns WHERE conversation_id=?",
                              (cid,)).fetchone()[0]
                if n < self.SUGGEST_MIN_TURNS:
                    continue
                if c.execute(
                        "SELECT 1 FROM turns WHERE conversation_id=? AND (read_outside=1"
                        " OR role NOT IN ('user','assistant')"
                        " OR (role='user' AND COALESCE(provenance,'') NOT IN ('typed','voice')))"
                        " LIMIT 1", (cid,)).fetchone() is not None:
                    continue
                title = self._title(aead, cid, title_blob)
                if title == CRISIS_TITLE:
                    continue
                trows = c.execute("SELECT idx, provenance, text FROM turns WHERE"
                                  " conversation_id=? AND role='user' ORDER BY idx LIMIT ?",
                                  (cid, self.SUGGEST_USER_MSGS)).fetchall()
                try:
                    texts = [self._open(aead, blob, self._aad(cid, idx)).decode("utf-8")
                             for idx, _prov, blob in trows]
                except Exception:
                    continue
                texts = [t for t in texts if t.strip()]
                if not texts:
                    continue
                if _crisis_turn([(t, "typed", None) for t in texts], None):
                    continue
                out["chats"].append({"id": cid, "title": title, "updated": float(updated or 0),
                                     "texts": texts})
        return out

    # -- chat topic notes (jarvis_chat_notes.py, 2026-12-26) ----------------
    NOTES_SCAN = 2000
    NOTES_MSGS = 60

    def notes_index(self) -> dict:
        """The chats topic notes may read: {"ok", "why", "complete",
        "chats": {id: (owner message count, updated_ns)}, "busy": {id}}.
        Ordinary chats only; none that read outside text, holds a message that
        was not typed or spoken, is under a Forget/Erase hush or added up bank
        spending. "busy" ones were written to in the last 30 minutes and are
        not read yet. Opens no words, so it works with history switched off and
        a deleted chat is noticed at once."""
        out = {"ok": False, "why": "", "complete": False, "chats": {}, "busy": set()}
        aead, why = self._tag_cipher()
        if aead is None:
            out["why"] = why
            return out
        out["ok"] = True
        if not self.db_path.exists():
            out["complete"] = True
            return out
        recent = self._clock() - self._min_age()
        with self._lock, closing(self._connect()) as c:
            rows = c.execute(
                "SELECT c.id, c.updated, COUNT(t.idx) FROM conversations c JOIN turns t"
                " ON t.conversation_id = c.id AND t.role = 'user'"
                " WHERE COALESCE(c.kind, 'chat') = 'chat'"
                " AND NOT EXISTS (SELECT 1 FROM turns x WHERE x.conversation_id = c.id AND"
                " (x.read_outside=1 OR x.role NOT IN ('user','assistant') OR (x.role='user'"
                " AND COALESCE(x.provenance,'') NOT IN ('typed','voice'))))"
                " GROUP BY c.id ORDER BY c.updated DESC, c.id DESC LIMIT ?",
                (self.NOTES_SCAN + 1,)).fetchall()
            for cid, updated, n in rows[:self.NOTES_SCAN]:
                if not _CID.fullmatch(cid) or self._hush_read(c, cid) is not None:
                    continue
                if c.execute("SELECT 1 FROM meta WHERE k=?",
                             (self._money_key(cid),)).fetchone() is not None:
                    continue
                out["chats"][cid] = (int(n), int(float(updated or 0) * 1e9))
                if float(updated or 0) > recent:
                    out["busy"].add(cid)
        out["complete"] = len(rows) <= self.NOTES_SCAN
        return out

    def notes_texts(self, cid: str):
        """The owner's own messages of one chat from notes_index, newest
        NOTES_MSGS, opened - never an answer. None when it cannot be read now;
        [] for a chat kept as "A difficult moment"."""
        aead, _why = self._recording()
        if aead is None or not self.db_path.exists():
            return None
        with self._lock, closing(self._connect()) as c:
            row = c.execute("SELECT title FROM conversations WHERE id=?", (cid,)).fetchone()
            if row is None:
                return None
            trows = c.execute("SELECT idx, text FROM turns WHERE conversation_id=? AND"
                              " role='user' ORDER BY idx", (cid,)).fetchall()
        try:
            if self._title(aead, cid, row[0]) == CRISIS_TITLE:
                return []
            texts = [self._open(aead, blob, self._aad(cid, idx)).decode("utf-8")
                     for idx, blob in trows]
        except Exception:
            return None
        if _crisis_turn([(t, "typed", None) for t in texts], None):
            return []
        return texts

    # -- chat tags (docs/CHAT-TAGS-DESIGN.md, JARVIS-API section 99) --------
    def _tag_cipher(self):
        """(aead or None, why). Tags are the owner's own labels on chats that
        are already saved, so they work while chat history is switched OFF
        (owner, 2026-09-30: filing an old chat records nothing new). Only a
        missing or wrong key stops them - fail closed, nothing read or
        written."""
        try:
            return self._cipher(), ""
        except KeyUnavailable as exc:
            return None, str(exc)
        except Exception as exc:
            return None, f"the chat history could not be opened ({type(exc).__name__})"

    def _load_tags(self, c, aead) -> dict:
        """The registry {"next_id", "tags": [{"id","name","colour","icon"}]}
        from `meta` (or the starter tags, not yet written). Raises on a value
        that will not open - never guesses."""
        row = c.execute("SELECT v FROM meta WHERE k=?", (_TAGS_KEY,)).fetchone()
        if row is None:
            return {"next_id": len(TAG_STARTERS) + 1, "fresh": True,
                    "tags": [{"id": i + 1, "name": n, "colour": col, "icon": ic}
                             for i, (n, col, ic) in enumerate(TAG_STARTERS)]}
        d = json.loads(self._open(aead, row[0], _TAGS_AAD).decode("utf-8"))
        tags = [{"id": int(t["id"]), "name": str(t["name"]), "colour": int(t["colour"]),
                 "icon": str(t["icon"])} for t in d["tags"]]
        return {"next_id": max(int(d["next_id"]), max((t["id"] for t in tags), default=0) + 1),
                "fresh": False, "tags": tags}

    def _save_tags(self, c, aead, reg: dict) -> None:
        plain = json.dumps({"next_id": reg["next_id"], "tags": reg["tags"]},
                           ensure_ascii=False).encode("utf-8")
        c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                  (_TAGS_KEY, self._seal(aead, plain, _TAGS_AAD)))
        reg["fresh"] = False

    def _tags_answer(self, c, reg: dict) -> dict:
        counts = {int(r[0]): int(r[1]) for r in c.execute(
            "SELECT tag_id, COUNT(*) FROM conversations WHERE tag_id IS NOT NULL"
            " GROUP BY tag_id")}
        ids = {t["id"] for t in reg["tags"]}
        total = int(c.execute("SELECT COUNT(*) FROM conversations").fetchone()[0])
        tagged = sum(n for i, n in counts.items() if i in ids)
        return {"ok": True,
                "tags": [dict(t, order=i, count=counts.get(t["id"], 0))
                         for i, t in enumerate(reg["tags"])],
                "untagged": total - tagged}

    def tags(self) -> dict:
        """GET /api/history/tags: {"ok", "tags": [Tag + count], "untagged"}.
        The starter tags are written the first time this is read with the
        key. Without the key: the tags cannot be opened, so none are listed
        and `why_not` says why (the chats still list, untagged)."""
        self._housekeeping()
        try:
            aead = self._cipher()
        except KeyUnavailable as exc:
            return {"ok": True, "tags": [], "untagged": 0, "why_not": str(exc)}
        except Exception as exc:
            return {"ok": True, "tags": [], "untagged": 0,
                    "why_not": f"the chat history could not be opened ({type(exc).__name__})"}
        try:
            with self._lock, closing(self._connect()) as c:
                reg = self._load_tags(c, aead)
                if reg["fresh"]:
                    with c:
                        self._save_tags(c, aead, reg)
                return self._tags_answer(c, reg)
        except Exception as exc:
            return {"ok": True, "tags": [], "untagged": 0,
                    "why_not": f"the tags could not be opened ({type(exc).__name__})"}

    def tag_op(self, body) -> tuple:
        """POST /api/history/tags: add / rename / style / move / delete.
        (http code, answer). Nothing is written without the key or while
        history is off; nothing is guessed."""
        if not isinstance(body, dict) or not isinstance(body.get("op"), str):
            return 400, _tag_fail("bad_request")
        op = body["op"]
        if op not in ("add", "rename", "style", "move", "delete"):
            return 400, _tag_fail("bad_request")
        aead, why = self._tag_cipher()
        if aead is None:
            return 503, _tag_fail("bad_request", _off_message(why, "Tags are not changed."))
        with self._lock, closing(self._connect()) as c:
            try:
                reg = self._load_tags(c, aead)
            except Exception:
                return 503, _tag_fail("bad_request", "The tags could not be opened, so "
                                      "they are not changed.")
            tags = reg["tags"]

            def find(v):
                if not _is_int(v):
                    return None
                return next((t for t in tags if t["id"] == v), None)

            def taken(name, skip=None):
                return any(_tag_key(t["name"]) == _tag_key(name) and t is not skip
                           for t in tags)

            with c:
                if op == "add":
                    if len(tags) >= TAG_MAX:
                        return 409, _tag_fail("too_many_tags")
                    name = _clean_tag_name(body.get("name"))
                    if name is None:
                        return 400, _tag_fail("bad_name")
                    colour = body.get("colour", len(tags) % TAG_COLOURS)
                    if not _is_int(colour) or not 0 <= colour < TAG_COLOURS:
                        return 400, _tag_fail("bad_colour")
                    icon = body.get("icon", "star")
                    if icon not in TAG_ICONS:
                        return 400, _tag_fail("bad_icon")
                    if taken(name):
                        return 409, _tag_fail("name_taken")
                    tag = {"id": reg["next_id"], "name": name, "colour": colour, "icon": icon}
                    reg["next_id"] += 1
                    tags.append(tag)
                elif op == "rename":
                    tag = find(body.get("id"))
                    if tag is None:
                        return 404, _tag_fail("tag_not_found")
                    name = _clean_tag_name(body.get("name"))
                    if name is None:
                        return 400, _tag_fail("bad_name")
                    if taken(name, skip=tag):
                        return 409, _tag_fail("name_taken")
                    tag["name"] = name
                elif op == "style":
                    tag = find(body.get("id"))
                    if tag is None:
                        return 404, _tag_fail("tag_not_found")
                    if "colour" not in body and "icon" not in body:
                        return 400, _tag_fail("bad_request")
                    if "colour" in body:
                        col = body["colour"]
                        if not _is_int(col) or not 0 <= col < TAG_COLOURS:
                            return 400, _tag_fail("bad_colour")
                    if "icon" in body and body["icon"] not in TAG_ICONS:
                        return 400, _tag_fail("bad_icon")
                    if "colour" in body:
                        tag["colour"] = body["colour"]
                    if "icon" in body:
                        tag["icon"] = body["icon"]
                elif op == "move":
                    tag = find(body.get("id"))
                    if tag is None:
                        return 404, _tag_fail("tag_not_found")
                    before = body.get("before")
                    if before is not None:
                        anchor = find(before)
                        if anchor is None:
                            return 404, _tag_fail("tag_not_found")
                    if before is None:
                        tags.remove(tag)
                        tags.append(tag)
                    elif anchor is not tag:
                        tags.remove(tag)
                        tags.insert(tags.index(anchor), tag)
                else:   # delete
                    tag = find(body.get("id"))
                    if tag is None:
                        return 404, _tag_fail("tag_not_found")
                    tags.remove(tag)
                    c.execute("UPDATE conversations SET tag_id=NULL WHERE tag_id=?",
                              (tag["id"],))
                self._save_tags(c, aead, reg)
            out = self._tags_answer(c, reg)
            out["tag"] = next((dict(t, order=i, count=0) for i, t in enumerate(tags)
                               if t["id"] == tag["id"]), None) if op != "delete" else None
            if out["tag"] is not None:
                out["tag"]["count"] = next(t["count"] for t in out["tags"]
                                           if t["id"] == tag["id"])
            return 200, out

    def set_tag(self, cid, tag_id) -> tuple:
        """POST /api/history/tag: file one chat under a tag, or (None) unfile
        it. (http code, answer). One tag per chat; moving is just setting."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)) \
                or not (tag_id is None or _is_int(tag_id)):
            return 400, _tag_fail("bad_request")
        aead, why = self._tag_cipher()
        if aead is None:
            return 503, _tag_fail("bad_request", _off_message(why, "The chat is not filed."))
        if not self.db_path.exists():
            return 404, _tag_fail("not_found")
        with self._lock, closing(self._connect()) as c:
            if c.execute("SELECT 1 FROM conversations WHERE id=?", (cid,)).fetchone() is None:
                return 404, _tag_fail("not_found")
            if tag_id is not None:
                try:
                    reg = self._load_tags(c, aead)
                except Exception:
                    return 503, _tag_fail("bad_request", "The tags could not be opened, so "
                                          "the chat is not filed.")
                if not any(t["id"] == tag_id for t in reg["tags"]):
                    return 404, _tag_fail("tag_not_found")
                if reg["fresh"]:
                    with c:
                        self._save_tags(c, aead, reg)
            with c:
                c.execute("UPDATE conversations SET tag_id=? WHERE id=?", (tag_id, cid))
        return 200, {"ok": True, "id": cid, "tag_id": tag_id}

    def set_pin(self, cid, pinned) -> tuple:
        """POST /api/history/pin: pin one chat to the top of History, or take
        the pin off. (http code, answer). One flag per chat; the flag itself
        is the whole record, so pinning twice is the same as pinning once -
        including its `pinned_at`, which keeps the FIRST moment it was pinned
        so a second pin cannot shuffle the Pinned group around.

        The refusals are the contract (JARVIS-API section 18.3): an id that is
        not a string, is empty, or is longer than 128 characters is a 400, a
        `pinned` that is not a JSON boolean is a 400, and a chat that is not
        there is a 404 with **nothing written** - never a ghost row. The id
        itself is only ever a bound SQL parameter, so a strange one is simply
        not found rather than an error the caller could read something into.

        Metadata only, like a tag: no text is opened, sealed or rewritten,
        no approval card is raised (it is the owner's own tidying, and it
        loosens nothing). The pin survives a restart because it is a column in
        the same encrypted history file every other History fact lives in -
        and both apps read it back from the same list, so the phone and the PC
        agree without either one keeping a list of its own."""
        if not (isinstance(cid, str) and 0 < len(cid) <= _PIN_ID_MAX):
            return 400, _pin_fail("bad_request")
        if not isinstance(pinned, bool):
            return 400, _pin_fail("bad_request")
        if not self.db_path.exists():
            return 404, _pin_fail("not_found")
        with self._lock, closing(self._connect()) as c:
            got = c.execute("SELECT pinned_at FROM conversations WHERE id=?",
                            (cid,)).fetchone()
            if got is None:
                return 404, _pin_fail("not_found")
            if pinned:
                at = got[0] if got[0] else int(self._clock())
                with c:
                    c.execute("UPDATE conversations SET pinned=1, pinned_at=? WHERE id=?",
                              (at, cid))
            else:
                at = None
                with c:
                    c.execute("UPDATE conversations SET pinned=NULL, pinned_at=NULL"
                              " WHERE id=?", (cid,))
        return 200, {"ok": True, "id": cid, "pinned": bool(pinned),
                     "pinned_at": int(at) if at else None}

    def set_archived(self, cid, archived) -> tuple:
        """POST /api/history/archive: put one chat away, or take it back out
        of the archive. (http code, answer). One flag per chat: `archived_at`
        is the moment it was put away, NULL while it is in the list - so
        archiving twice is the same as archiving once, and keeps the FIRST
        moment, exactly as pinning twice keeps the first pin.

        `archived: false` is Unarchive: it clears the column, and the chat is
        back in the ordinary list where it was. The chat itself is never
        deleted and nothing about its words is touched: no message is opened,
        no title is re-sealed, and `updated` does not move (putting a chat
        away is not an edit), so Unarchive cannot shuffle the list.

        The refusals are the contract (JARVIS-API section 18.3): an id that
        is not a string, is empty, or is longer than 128 characters is a 400,
        an `archived` that is not a JSON boolean is a 400, and a chat that is
        not there is a 404 with **nothing written** - never a ghost row. The
        id is only ever a bound SQL parameter, so a strange one is simply not
        found rather than an error the caller could read something into.

        Metadata only, and no approval card: it is the owner's own tidying,
        the same class of change as a pin or a tag. It reveals nothing (the
        list already says whether a chat is archived) and sends nothing
        anywhere, and Unarchive takes it back - which is why it needs no
        confirm step, unlike Delete."""
        if not (isinstance(cid, str) and 0 < len(cid) <= _ARCHIVE_ID_MAX):
            return 400, _archive_fail("bad_request")
        if not isinstance(archived, bool):
            return 400, _archive_fail("bad_request")
        if not self.db_path.exists():
            return 404, _archive_fail("not_found")
        with self._lock, closing(self._connect()) as c:
            got = c.execute("SELECT archived_at FROM conversations WHERE id=?",
                            (cid,)).fetchone()
            if got is None:
                return 404, _archive_fail("not_found")
            if archived:
                # Already archived: keep the first moment, so a second archive
                # cannot reorder an archive view that orders by it.
                at = got[0] if got[0] else int(self._clock())
                with c:
                    c.execute("UPDATE conversations SET archived_at=? WHERE id=?",
                              (at, cid))
            else:
                with c:
                    c.execute("UPDATE conversations SET archived_at=NULL WHERE id=?",
                              (cid,))
        return 200, {"ok": True, "id": cid, "archived": bool(archived)}

    def merge(self, ids, title=None) -> tuple:
        """POST /api/conversations/merge: (http code, answer). Copies every
        message of the chats `ids` (2 to MERGE_MAX, all different) into ONE new
        chat, oldest chat first and each chat's messages in their own order,
        with a section break where each later chat starts. Then the originals
        are ARCHIVED, in the same transaction - nothing is deleted, so nothing
        can be lost, and `unmerge` takes it all back.

        * Each message is opened with its old seal and sealed again under the
          new id and place (AAD = id|idx), exactly as `fork` does, and keeps
          its own time, provenance, device, lane and marks.
        * The new chat: `title` (cleaned like a rename) or "Merged: <the
          oldest chat's title>"; kind "chat", unless every original was a Live
          session; `started` the earliest; `updated` now (top of History); the
          tag only when every original shared it; never pinned or archived.
        * Learning: every copied user message was already read by the learner
          in its own chat, so the new chat is hushed up to its last user
          message (the same rule as `fork`), and erased if any original was.
          Money-sensitive if any original was.
        * Only chats the apps may Continue, and none titled "A difficult
          moment"; anything else is `not_mergeable` and nothing is written.
        * No card, and it works while recording is off: it records nothing
          new. Without the key nothing is read or written (fail closed)."""
        if not isinstance(ids, list) or not 2 <= len(ids) <= MERGE_MAX \
                or len(set(map(str, ids))) != len(ids) \
                or not all(isinstance(i, str) and _CID.fullmatch(i) for i in ids):
            return 400, _merge_fail("bad_request")
        new_title = None
        if title is not None:
            new_title = clean_title(title)
            if new_title is None:
                return 400, _merge_fail("bad_title")
            if new_title.casefold() == CRISIS_TITLE.casefold():
                return 400, _merge_fail("bad_title", _RENAME_MESSAGES["reserved"])
        aead, why = self._tag_cipher()
        if aead is None:
            return 503, _merge_fail("unavailable", _off_message(why, "Nothing was merged."))
        if not self.db_path.exists():
            return 404, _merge_fail("not_found")
        cols = [x.strip() for x in self._TURN_COLS.split(",")]
        ix = {name: i for i, name in enumerate(cols)}
        with self._lock, closing(self._connect()) as c:
            srcs = []
            for cid in ids:
                got = c.execute(f"SELECT {_conv_cols(raw=True)} FROM conversations WHERE id=?",
                                (cid,)).fetchone()
                if got is None:
                    return 404, _merge_fail("not_found")
                src = _conv_named(got)
                kind = src["kind"] if src["kind"] in KINDS else "chat"
                stitle = self._title(aead, cid, src["title"])
                if kind not in CONTINUABLE or stitle == CRISIS_TITLE:
                    return 409, _merge_fail("not_mergeable")
                rows = c.execute(f"SELECT {self._TURN_COLS} FROM turns WHERE conversation_id=?"
                                 " ORDER BY idx", (cid,)).fetchall()
                srcs.append({"id": cid, "conv": src, "kind": kind, "title": stitle,
                             "rows": rows})
            # Oldest chat first: by its first message's time, else its start.
            def first_at(s):
                r = s["rows"]
                return (float(r[0][ix["at"]] or 0) if r
                        else float(s["conv"]["started"] or 0), s["id"])
            srcs.sort(key=first_at)
            # Open every line first: one that cannot be opened stops the merge
            # before anything is written.
            plain = []
            try:
                for s in srcs:
                    for r in s["rows"]:
                        plain.append(self._open(aead, r[ix["text"]],
                                                self._aad(s["id"], r[ix["idx"]])))
            except Exception:
                return 503, _merge_fail("unavailable", "Some of these chats could not be "
                                        "opened, so nothing was merged.")
            for _ in range(8):
                new = "merge-" + secrets.token_urlsafe(12)
                if c.execute("SELECT 1 FROM conversations WHERE id=?", (new,)).fetchone() is None:
                    break
            else:
                return 503, _merge_fail("unavailable", "A new chat could not be made, so "
                                        "nothing was merged.")
            if new_title is None:
                base = srcs[0]["title"]
                room = TITLE_CHARS - len(MERGE_PREFIX)
                base = base if len(base) <= room else base[:max(0, room - 1)].rstrip() + "\u2026"
                new_title = MERGE_PREFIX + base
            now = self._clock()
            first = srcs[0]["conv"]
            tags = {s["conv"]["tag_id"] for s in srcs}
            kind = "live" if all(s["kind"] == "live" for s in srcs) else "chat"
            started = min(float(s["conv"]["started"] or now) for s in srcs)
            erased = any((self._hush_read(c, s["id"]) or {}).get("erased") for s in srcs)
            money = any(c.execute("SELECT 1 FROM meta WHERE k=?",
                                  (self._money_key(s["id"]),)).fetchone() is not None
                        for s in srcs)
            was_archived = {s["id"]: s["conv"]["archived_at"] for s in srcs}
            with c:
                values = []
                for col in CONV_COLS:
                    if col == "id":
                        values.append(new)
                    elif col == "title":
                        values.append(self._seal(aead, new_title.encode("utf-8"),
                                                 self._aad(new, "title")))
                    elif col == "kind":
                        values.append(kind)
                    elif col == "updated":
                        values.append(now)
                    elif col == "started":
                        values.append(started)
                    elif col == "tag_id":
                        values.append(tags.pop() if len(tags) == 1 else None)
                    elif col in ("archived_at", "pinned", "pinned_at"):
                        values.append(None if col != "pinned" else 0)
                    else:
                        values.append(first[col])
                c.execute(f"INSERT INTO conversations ({', '.join(CONV_COLS)}) VALUES "
                          f"({','.join('?' * len(CONV_COLS))})", tuple(values))
                marks = ",".join("?" * len(cols))
                n, last_user, breaks = 0, -1, []
                k = 0
                for s in srcs:
                    if n and s["rows"]:
                        breaks.append(n)
                    for r in s["rows"]:
                        row = list(r)
                        row[ix["conversation_id"]] = new
                        row[ix["idx"]] = n
                        row[ix["text"]] = self._seal(aead, plain[k], self._aad(new, n))
                        c.execute(f"INSERT INTO turns ({self._TURN_COLS}) VALUES ({marks})", row)
                        if row[ix["role"]] == "user":
                            last_user = n
                        n += 1
                        k += 1
                if breaks:
                    self._marks_write(c, aead, new, breaks)
                if money:
                    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                              (self._money_key(new), b"1"))
                    self._money[new] = True
                if last_user >= 0:
                    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                              (self._hush_key(new),
                               json.dumps({"upto": last_user, "erased": bool(erased)}
                                          ).encode("utf-8")))
                c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                          (self._merge_key(new),
                           json.dumps({"from": [s["id"] for s in srcs],
                                       "was_archived": was_archived, "turns": n}
                                      ).encode("utf-8")))
                at = int(now)
                for s in srcs:
                    c.execute("UPDATE conversations SET archived_at=COALESCE(archived_at, ?)"
                              " WHERE id=?", (at, s["id"]))
        return 200, {"ok": True, "id": new, "title": new_title, "turns": n,
                     "merged": [s["id"] for s in srcs], "archived": [s["id"] for s in srcs]}

    def unmerge(self, cid) -> tuple:
        """POST /api/conversations/unmerge: (http code, answer). Takes a merge
        back: the originals that were in the list before the merge come out of
        Archived exactly as they were, and the merged copy is removed. Its
        words are NOT purged from the receipts store, because every one of
        them still lives in an original.

        Refused - with nothing changed - when `cid` was not made by a merge
        (409 `not_merged`) or has new messages since (409 `changed`): undoing
        then would lose them. An original deleted since is simply not there to
        bring back; the answer lists the ones that were."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)):
            return 400, _merge_fail("bad_request")
        if not self.db_path.exists():
            return 404, _merge_fail("not_found")
        with self._lock, closing(self._connect()) as c:
            if c.execute("SELECT 1 FROM conversations WHERE id=?", (cid,)).fetchone() is None:
                return 404, _merge_fail("not_found")
            meta = c.execute("SELECT v FROM meta WHERE k=?", (self._merge_key(cid),)).fetchone()
            try:
                rec = json.loads(bytes(meta[0]).decode("utf-8")) if meta else None
            except Exception:
                rec = None
            if not isinstance(rec, dict) or not isinstance(rec.get("from"), list):
                return 409, _merge_fail("not_merged")
            have = c.execute("SELECT COUNT(*) FROM turns WHERE conversation_id=?",
                             (cid,)).fetchone()[0]
            if int(have) != int(rec.get("turns") or 0):
                return 409, _merge_fail("changed")
            was = rec.get("was_archived") if isinstance(rec.get("was_archived"), dict) else {}
            restored = []
            with c:
                for oid in rec["from"]:
                    if not (isinstance(oid, str) and _CID.fullmatch(oid)):
                        continue
                    hit = c.execute("SELECT 1 FROM conversations WHERE id=?",
                                    (oid,)).fetchone()
                    if hit is None:
                        continue
                    c.execute("UPDATE conversations SET archived_at=? WHERE id=?",
                              (was.get(oid), oid))
                    restored.append(oid)
                self._drop(c, [cid])
        _forget_tool_results([cid])
        return 200, {"ok": True, "id": cid, "restored": restored}

    # -- recently deleted (the undo window, 2026-12-12) ---------------------
    #
    # A held delete MOVES the chat's rows into four bin tables (its row, its
    # turns, its marks and its meta keys) and stamps when. Nothing else in this
    # module reads the bin, so a deleted chat is out of the list, the search,
    # Continue, merge and rename exactly as if it were gone - only
    # `binned()` and `restore()` see it. Once its window is up, `purge_bin()`
    # deletes it for good, with the same receipts purge `delete()` makes. The
    # rows stay sealed the whole time (they are moved, never opened).

    # A held chat's pinned messages (section 18.8) move to the bin with it, so
    # they leave the pinned list while it is held, come back on Restore, and go
    # for good when the window closes - never outliving the chat's own words.
    _BIN_TABLES = ("conversations", "turns", "marks", "message_pins")

    def _bin_schema(self, c) -> None:
        c.execute("CREATE TABLE IF NOT EXISTS bin (id TEXT PRIMARY KEY, deleted_at REAL)")
        c.execute("CREATE TABLE IF NOT EXISTS bin_meta (id TEXT, k TEXT, v BLOB)")
        for name in self._BIN_TABLES:
            c.execute(f"CREATE TABLE IF NOT EXISTS bin_{name} AS SELECT * FROM {name} WHERE 0")

    @staticmethod
    def _shared_cols(c, a: str, b: str) -> str:
        """The columns two tables share, in `a`'s order - so a bin made before
        a column was added still moves back cleanly."""
        have = [r[1] for r in c.execute(f"PRAGMA table_info({a})")]
        other = {r[1] for r in c.execute(f"PRAGMA table_info({b})")}
        return ", ".join(col for col in have if col in other)

    def _move(self, c, cid, *, to_bin: bool) -> None:
        for name in self._BIN_TABLES:
            src, dst = (name, f"bin_{name}") if to_bin else (f"bin_{name}", name)
            key = "id" if name == "conversations" else "conversation_id"
            cols = self._shared_cols(c, dst, src)
            c.execute(f"INSERT INTO {dst} ({cols}) SELECT {cols} FROM {src} WHERE {key}=?", (cid,))
            c.execute(f"DELETE FROM {src} WHERE {key}=?", (cid,))
        keys = (self._hush_key(cid), self._money_key(cid), self._merge_key(cid),
                "branch:" + cid, "mergedback:" + cid)
        if to_bin:
            for k in keys:
                row = c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
                if row is not None:
                    c.execute("INSERT INTO bin_meta (id, k, v) VALUES (?, ?, ?)", (cid, k, row[0]))
                c.execute("DELETE FROM meta WHERE k=?", (k,))
            self._hush_floor.pop(cid, None)
            self._money.pop(cid, None)
        else:
            for k, v in c.execute("SELECT k, v FROM bin_meta WHERE id=?", (cid,)).fetchall():
                if k in keys:
                    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (k, v))
            c.execute("DELETE FROM bin_meta WHERE id=?", (cid,))

    def _mark_gone(self, c, cid: str) -> None:
        """Remember that the OWNER deleted this one chat. An app that sends no
        id shares one "untagged-" chat per day, so those are not remembered:
        the rest of that day would silently stop being kept."""
        if cid.startswith("untagged-"):
            return
        now = float(self._clock())
        c.execute("DELETE FROM meta WHERE k LIKE 'gone:%' AND CAST(v AS REAL) < ?",
                  (now - _GONE_DAYS * 86400,))
        c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", ("gone:" + cid, now))

    @staticmethod
    def _marked_gone(c, cid: str) -> bool:
        return c.execute("SELECT 1 FROM meta WHERE k=?", ("gone:" + cid,)).fetchone() is not None

    def was_deleted(self, cid) -> bool:
        """Did the owner delete this chat, and is it still gone? False for a
        chat never kept (Incognito, history off), and for one brought back."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)) or not self.db_path.exists():
            return False
        with self._lock, closing(self._connect()) as c:
            return self._marked_gone(c, cid) and c.execute(
                "SELECT 1 FROM conversations WHERE id=?", (cid,)).fetchone() is None

    def undo_minutes(self) -> int:
        try:
            return int(self.settings().get("undo_minutes", UNDO_DEFAULT))
        except Exception:
            return 0

    def set_undo_minutes(self, minutes) -> dict:
        if isinstance(minutes, bool) or minutes not in UNDO_MINUTES:
            raise ValueError(minutes)
        self._save_settings(undo_minutes=minutes)
        if minutes == 0:
            # Off means a delete is final: anything still held goes now.
            self.purge_bin(everything=True)
        return {"ok": True, "undo_minutes": minutes}

    def hold_delete(self, cid) -> dict:
        """The owner's one-chat delete, with the undo window: the chat moves to
        Recently deleted for `undo_minutes`, then is deleted for good. With
        the window off it is `delete()` - final at once. {"deleted": bool,
        "held": bool, "minutes": int}."""
        minutes = self.undo_minutes()
        if minutes <= 0:
            return {"deleted": self.delete(cid), "held": False, "minutes": 0}
        if not (isinstance(cid, str) and _CID.fullmatch(cid)) or not self.db_path.exists():
            return {"deleted": False, "held": False, "minutes": minutes}
        self.purge_bin()
        with self._lock, closing(self._connect()) as c:
            with c:
                if c.execute("SELECT 1 FROM conversations WHERE id=?", (cid,)).fetchone() is None:
                    return {"deleted": False, "held": False, "minutes": minutes}
                self._bin_schema(c)
                # A chat deleted, restored and deleted again: the older stamp goes.
                for name in self._BIN_TABLES:
                    key = "id" if name == "conversations" else "conversation_id"
                    c.execute(f"DELETE FROM bin_{name} WHERE {key}=?", (cid,))
                c.execute("DELETE FROM bin_meta WHERE id=?", (cid,))
                self._move(c, cid, to_bin=True)
                c.execute("INSERT OR REPLACE INTO bin (id, deleted_at) VALUES (?, ?)",
                          (cid, float(self._clock())))
                self._mark_gone(c, cid)
        self._bin_may_hold = True
        _forget_tool_results([cid])
        _bin_timer(self, minutes * 60 + 1)
        return {"deleted": True, "held": True, "minutes": minutes}

    def _bin_ids(self, c) -> list:
        try:
            return c.execute("SELECT id, deleted_at FROM bin ORDER BY deleted_at DESC").fetchall()
        except sqlite3.OperationalError:
            return []                       # no bin table yet: nothing was held

    def purge_bin(self, everything: bool = False) -> int:
        """Delete for good every held chat whose window is up (or all of them).
        The receipts purge `delete()` makes runs for each. Returns how many."""
        if not self.db_path.exists():
            # No history file, so nothing can be held: stop looking until the
            # next held delete, so a read opens no extra connection for this.
            self._bin_may_hold = False
            return 0
        window = self.undo_minutes() * 60
        now = float(self._clock())
        gone = []
        with self._lock, closing(self._connect()) as c:
            held = self._bin_ids(c)
            due = [cid for cid, at in held
                   if everything or window <= 0 or now - float(at or 0) >= window]
            if len(due) == len(held):
                self._bin_may_hold = False
            if not due:
                return 0
            with c:
                for cid in due:
                    words = []
                    try:
                        aead = self._cipher()
                        for idx, blob in c.execute(
                                "SELECT idx, text FROM bin_turns WHERE conversation_id=?"
                                " AND role='user' ORDER BY idx", (cid,)).fetchall():
                            try:
                                w = " ".join(self._open(aead, blob, self._aad(cid, idx))
                                             .decode("utf-8").split())
                            except Exception:
                                continue
                            if w:
                                words.append(w)
                    except Exception:
                        words = []
                    for name in self._BIN_TABLES:
                        key = "id" if name == "conversations" else "conversation_id"
                        c.execute(f"DELETE FROM bin_{name} WHERE {key}=?", (cid,))
                    c.execute("DELETE FROM bin_meta WHERE id=?", (cid,))
                    c.execute("DELETE FROM bin WHERE id=?", (cid,))
                    gone.append(words)
        self._deleted()
        for words in gone:
            _purge_receipts(words)
        return len(gone)

    def binned(self) -> list:
        """Recently deleted, newest first: [{"id", "title", "deleted",
        "seconds_left"}]. Titles are opened with the chat key; one that cannot
        be opened reads "(no title)"."""
        self.purge_bin()
        if not self.db_path.exists():
            return []
        window = self.undo_minutes() * 60
        now = float(self._clock())
        out = []
        try:
            aead, _why = self._tag_cipher()
        except Exception:
            aead = None
        with self._lock, closing(self._connect()) as c:
            for cid, at in self._bin_ids(c):
                title = ""
                try:
                    row = c.execute("SELECT title FROM bin_conversations WHERE id=?",
                                    (cid,)).fetchone()
                    if row and row[0] is not None and aead is not None:
                        title = self._open(aead, row[0], self._aad(cid, "title")).decode("utf-8")
                except Exception:
                    title = ""
                out.append({"id": cid, "title": title or "(no title)",
                            "deleted": int(at or 0),
                            "seconds_left": max(0, int(window - (now - float(at or 0))))})
        return out

    def restore(self, cid) -> tuple:
        """POST /api/conversations/restore: bring one held chat back, exactly
        as it was (its pin, tag, archive mark and every message)."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)):
            return 400, _restore_fail("bad_request")
        self.purge_bin()
        if not self.db_path.exists():
            return 404, _restore_fail("not_found")
        with self._lock, closing(self._connect()) as c:
            if not any(i == cid for i, _ in self._bin_ids(c)):
                return 404, _restore_fail("not_found")
            if c.execute("SELECT 1 FROM conversations WHERE id=?", (cid,)).fetchone():
                return 409, _restore_fail("clash")
            with c:
                self._move(c, cid, to_bin=False)
                c.execute("DELETE FROM bin WHERE id=?", (cid,))
                c.execute("DELETE FROM meta WHERE k=?", ("gone:" + cid,))
        title = ""
        try:
            got = self.get(cid)
            if isinstance(got, dict):
                title = str(got.get("title") or "")
        except Exception:                   # noqa: BLE001 - it is back either way
            title = ""
        return 200, {"ok": True, "id": cid, "title": title}

    def set_title(self, cid, title) -> tuple:
        """POST /api/conversations/rename: give one kept chat a new title.
        (http code, answer). The title is sealed as the first one was, so it
        needs the key - and only the key: like a tag it works while recording
        is switched off, because renaming an old chat records nothing new.

        `updated` does not move (a new name is not a new message, so the list
        is not reshuffled). A chat titled "A difficult moment" is refused, and
        so is that title for any chat (_RENAME_MESSAGES says why)."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)):
            return 400, _rename_fail("bad_request")
        new = clean_title(title)
        if new is None:
            return 400, _rename_fail("bad_title")
        if new.casefold() == CRISIS_TITLE.casefold():
            return 400, _rename_fail("reserved")
        aead, why = self._tag_cipher()
        if aead is None:
            return 503, _rename_fail("unavailable",
                                     _off_message(why, "The chat was not renamed."))
        if not self.db_path.exists():
            return 404, _rename_fail("not_found")
        with self._lock, closing(self._connect()) as c:
            got = c.execute("SELECT title FROM conversations WHERE id=?", (cid,)).fetchone()
            if got is None:
                return 404, _rename_fail("not_found")
            old = self._title(aead, cid, got[0])
            if old == CRISIS_TITLE:
                return 409, _rename_fail("crisis")
            if old != new:
                with c:
                    c.execute("UPDATE conversations SET title=? WHERE id=?",
                              (self._seal(aead, new.encode("utf-8"),
                                          self._aad(cid, "title")), cid))
        return 200, {"ok": True, "id": cid, "title": new, "was": old,
                     "changed": old != new}

    def fork(self, cid, upto, *, only: Optional[list] = None) -> tuple:
        """POST /api/history/fork: (http code, answer). Copies turns 0..`upto`
        (an `idx` from GET /api/history/conversation, inclusive) of the kept
        chat `cid` into a NEW conversation, "Fork of <title>".

        * A fork point is a message: `upto` may be any kept turn (the apps
          offer it on the owner's messages and on Atlas's answers). Stopping
          at a user message copies that message without its answer; its
          `answer_kept` mark is then cleared, because no answer is kept here.
        * Each turn is opened with its old seal and sealed again under the new
          id and its new place (AAD = id|idx); the title is sealed too. The
          copy keeps each turn's own time, provenance, device, lane, voice
          check, read_outside and answer_kept marks, and the chat keeps its
          device, started time, project and tag. Its `updated` is the moment
          of the fork (it counts as new: top of History, a full retention
          window); the source's `started` stays. The fork is kind
          "chat" even when copied from a Live session (it is not a Live
          session, and a Live label would tell the History length line a lie).
          It is also never archived, even from an archived source: it is a new
          chat the owner made just now, so it must show in the list.
        * Only chats the apps may Continue (CONTINUABLE) and that are not
          titled "A difficult moment"; anything else is `not_forkable`.
        * The source's hush is not copied as it stands: the fork gets its own,
          set at the fork point, and it keeps the source's `erased` flag (a
          fact the owner Erased in the source is secure-deleted, not kept as
          a rejected proposal, if a copied message would teach it again). Every
          user message copied was already read by the learner in the source
          chat, so when "Continue this chat" puts them back in the registry
          (_rehydrate) automatic learning drops what they alone would teach
          again instead of proposing every fact a second time. "Said again"
          counts skip them too (live_turn_any(skip_hushed=True)), so a copy
          never counts the same words twice, whatever time the record and
          the live registry each hold. Messages said after the fork are
          learned as usual. A message the source's learner never got to
          (learning off, a fact waiting as a card there) is not learned in
          the fork either; the source's card is still the place to decide it.
        * No card, and it works while recording is switched off: filing away
          words that are already kept records nothing new. Only the key
          matters - without it nothing is read or written (fail closed).
        Never touches the source chat.

        `only` (branch(), section 18.12): copy exactly these turn numbers
        instead of 0..upto, title it "Branch of ...", and remember where it
        came from so it can be merged back."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)):
            return 400, _fork_fail("bad_request")
        if only is not None:
            upto = max(only)
        prefix = FORK_PREFIX if only is None else BRANCH_PREFIX
        if not _is_int(upto) or upto < 0 or upto > _INT64_MAX:
            return 400, _fork_fail("bad_request")
        aead, why = self._tag_cipher()
        if aead is None:
            return 503, _fork_fail("bad_request", _off_message(why, "The chat was not forked."))
        if not self.db_path.exists():
            return 404, _fork_fail("not_found")
        with self._lock, closing(self._connect()) as c:
            got = c.execute(f"SELECT {_conv_cols(raw=True)} FROM conversations WHERE id=?",
                            (cid,)).fetchone()
            if got is None:
                return 404, _fork_fail("not_found")
            src = _conv_named(got)
            kind = src["kind"] if src["kind"] in KINDS else "chat"
            title = self._title(aead, cid, src["title"])
            if kind not in CONTINUABLE:
                return 409, _fork_fail("not_forkable", FORK_WHY_KIND)
            if title == CRISIS_TITLE:
                return 409, _fork_fail("not_forkable", FORK_WHY_CRISIS)
            rows = c.execute(f"SELECT {self._TURN_COLS} FROM turns WHERE conversation_id=?"
                             " AND idx <= ? ORDER BY idx", (cid, int(upto))).fetchall()
            if not rows or int(rows[-1][1]) != int(upto):
                return 400, _fork_fail("bad_request", FORK_MESSAGES["bad_upto"])
            if only is not None:
                wanted = set(only)
                rows = [r for r in rows if int(r[1]) in wanted]
            cols = [x.strip() for x in self._TURN_COLS.split(",")]
            ix = {name: i for i, name in enumerate(cols)}
            # Open every copied line first: one that cannot be opened stops
            # the fork before anything is written.
            plain = []
            try:
                for r in rows:
                    plain.append(self._open(aead, r[ix["text"]],
                                            self._aad(cid, r[ix["idx"]])))
            except Exception:
                return 503, _fork_fail("bad_request", "Some of this chat could not be opened, "
                                       "so it was not forked.")
            for _ in range(8):
                new = ("fork-" if only is None else "branch-") + secrets.token_urlsafe(12)
                if c.execute("SELECT 1 FROM conversations WHERE id=?", (new,)).fetchone() is None:
                    break
            else:
                return 503, _fork_fail("bad_request", "A new chat could not be made, so it "
                                       "was not forked.")
            room = TITLE_CHARS - len(prefix)
            base = title if len(title) <= room else title[:max(0, room - 1)].rstrip() + "\u2026"
            new_title = prefix + base
            # The user messages at the tail whose answer is not copied.
            last_assistant = max((i for i, r in enumerate(rows)
                                  if r[ix["role"]] == "assistant"), default=-1)
            fork_time = self._clock()
            src_hush = self._hush_read(c, cid)
            with c:
                c.execute(f"INSERT INTO conversations ({', '.join(CONV_COLS)}) VALUES "
                          f"({','.join('?' * len(CONV_COLS))})",
                          tuple(new if col == "id"
                                else self._seal(aead, new_title.encode("utf-8"),
                                                self._aad(new, "title")) if col == "title"
                                else "chat" if col == "kind"
                                else fork_time if col == "updated"
                                # A fork is a NEW chat the owner just made, so
                                # it is never born archived - it must show in
                                # the list even when its source was put away.
                                else None if col == "archived_at"
                                else src[col]
                                for col in CONV_COLS))
                marks = ",".join("?" * len(cols))
                last_user = -1
                old_marks = []
                try:
                    old_marks = self._marks_read(c, aead, cid)
                except Exception:
                    old_marks = []          # unreadable: the fork simply has none
                renumber = {int(r[ix["idx"]]): n for n, r in enumerate(rows)}
                self._marks_write(c, aead, new, [renumber[m] for m in old_marks
                                                 if m in renumber])
                for n, (r, text) in enumerate(zip(rows, plain)):
                    row = list(r)
                    row[ix["conversation_id"]] = new
                    row[ix["idx"]] = n
                    if row[ix["role"]] == "user" and n > last_assistant:
                        row[ix["answer_kept"]] = 0
                    row[ix["text"]] = self._seal(aead, text, self._aad(new, n))
                    c.execute(f"INSERT INTO turns ({self._TURN_COLS}) VALUES ({marks})", row)
                    if row[ix["role"]] == "user":
                        last_user = n
                if c.execute("SELECT 1 FROM meta WHERE k=?",
                             (self._money_key(cid),)).fetchone() is not None:
                    # The fork of a chat that added up bank spending is money-
                    # sensitive too (a web search asks, a chatbot is refused).
                    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                              (self._money_key(new), b"1"))
                    self._money[new] = True
                if last_user >= 0:
                    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                              (self._hush_key(new),
                               json.dumps({"upto": last_user,
                                          "erased": bool(src_hush and src_hush["erased"])}
                                         ).encode("utf-8")))
                if only is not None:
                    self._meta_json(c, "branch:" + new, {"from": cid, "base": len(rows)})
        return 200, {"ok": True, "id": new, "title": new_title, "turns": len(rows),
                     "tag_id": _tag_id(src["tag_id"])}

    # -- branch and merge back (section 18.12) ------------------------------
    @staticmethod
    def _meta_json(c, key: str, value: Optional[dict]) -> None:
        if value is None:
            c.execute("DELETE FROM meta WHERE k=?", (key,))
        else:
            c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                      (key, json.dumps(value).encode("utf-8")))

    @staticmethod
    def _meta_read(c, key: str) -> Optional[dict]:
        row = c.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
        try:
            got = json.loads(bytes(row[0]).decode("utf-8")) if row else None
        except Exception:
            return None
        return got if isinstance(got, dict) else None

    def branch(self, cid, picks, mode="normal", question=None, *,
               blocked: Callable[[str], bool] = _cloud_blocked) -> tuple:
        """POST /api/conversations/branch: (http code, answer).

        normal: a new kept chat of the picked exchanges (fork's own copy).
        incognito: the picked messages, for the app to carry on in an incognito
        chat. Nothing is written.
        cloud: ONE message for the app to put in the box of a new chat - the
        question, then the picked messages. It is sent by the ordinary "send
        this to the cloud" road, which shows the exact words and runs every
        privacy gate again; nothing is sent from here. Refused when the picked
        messages read outside text, are about money or look private."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)) or mode not in BRANCH_MODES \
                or not isinstance(picks, list) or not 1 <= len(picks) <= BRANCH_PICK_MAX \
                or not all(_is_int(p) and 0 <= p <= _INT64_MAX for p in picks):
            return 400, _branch_fail("bad_request")
        ask = " ".join(str(question or "").split())
        if mode == "cloud" and not ask:
            return 400, _branch_fail("bad_question")
        aead, _why = self._tag_cipher()
        if aead is None:
            return 503, _branch_fail("unavailable")
        if not self.db_path.exists():
            return 404, _branch_fail("not_found")
        with self._lock, closing(self._connect()) as c:
            got = c.execute(f"SELECT {_conv_cols(raw=True)} FROM conversations WHERE id=?",
                            (cid,)).fetchone()
            if got is None:
                return 404, _branch_fail("not_found")
            src = _conv_named(got)
            kind = src["kind"] if src["kind"] in KINDS else "chat"
            title = self._title(aead, cid, src["title"])
            if kind not in CONTINUABLE:
                return 409, _fork_fail("not_forkable", FORK_WHY_KIND)
            if title == CRISIS_TITLE:
                return 409, _fork_fail("not_forkable", FORK_WHY_CRISIS)
            roles = [(int(i), r) for i, r in c.execute(
                "SELECT idx, role FROM turns WHERE conversation_id=? ORDER BY idx", (cid,))]
            wanted = _exchanges(roles, picks)
            if wanted is None:
                return 400, _branch_fail("bad_request")
            if mode != "normal":
                rows = [r for r in c.execute(
                    "SELECT idx, role, provenance, read_outside, text FROM turns"
                    " WHERE conversation_id=? ORDER BY idx", (cid,)).fetchall()
                    if int(r[0]) in set(wanted)]
                try:
                    said = [(int(i), role, prov, bool(out),
                             self._open(aead, blob, self._aad(cid, i)).decode("utf-8"))
                            for i, role, prov, out, blob in rows]
                except Exception:
                    return 503, _branch_fail("unavailable")
                money = c.execute("SELECT 1 FROM meta WHERE k=?",
                                  (self._money_key(cid),)).fetchone() is not None
        if mode == "normal":
            return self.fork(cid, None, only=wanted)
        outside = any(s[3] for s in said)
        if mode == "incognito":
            return 200, {"ok": True, "mode": mode, "title": title, "tainted": outside,
                         "messages": [dict({"role": role, "content": text},
                                           **({"provenance": prov or "unknown"}
                                              if role == "user" else {}))
                                      for _i, role, prov, _o, text in said]}
        if outside:
            return 409, _branch_fail("read_outside")
        if money:
            return 409, _branch_fail("money")
        bad = [i for i, _r, _p, _o, text in said if blocked(text)]
        if bad or blocked(ask):
            return 409, _branch_fail("private", turns=bad)
        lines = "\n\n".join(("Me: " if role == "user" else "Atlas: ") + text
                            for _i, role, _p, _o, text in said)
        whole = f"Send this to the cloud: {ask}\n\n{CLOUD_BRANCH_MARK}\n{lines}"
        if len(whole) > CLOUD_BRANCH_CHARS:
            return 409, _branch_fail("too_long")
        new = "cloud-" + secrets.token_urlsafe(12)
        with self._lock, closing(self._connect()) as c, c:
            self._meta_json(c, "branch:" + new, {"from": cid, "base": 0, "cloud": True})
        return 200, {"ok": True, "mode": mode, "id": new, "title": title, "text": whole}

    def branch_info(self, cid) -> dict:
        """{"branch_of": {...} or None, "merged_back": n} for one chat."""
        out = {"branch_of": None, "merged_back": 0}
        if not self.db_path.exists():
            return out
        aead = self._cipher()
        with self._lock, closing(self._connect()) as c:
            back = self._meta_read(c, "mergedback:" + cid)
            if back:
                out["merged_back"] = int(back.get("count") or 0)
            meta = self._meta_read(c, "branch:" + cid)
            if not meta:
                return out
            src = c.execute("SELECT title FROM conversations WHERE id=?",
                            (meta.get("from"),)).fetchone()
            if src is None:
                return out
            have = c.execute("SELECT COUNT(*) FROM turns WHERE conversation_id=?",
                             (cid,)).fetchone()[0]
            out["branch_of"] = {"id": meta["from"],
                                "title": self._title(aead, meta["from"], src[0]),
                                "new": max(0, int(have) - int(meta.get("base") or 0))}
        return out

    def merge_back(self, cid, summary=False, *, ask_factory=None) -> tuple:
        """POST /api/conversations/merge_back: append the branch `cid`'s NEW
        messages to the end of the chat it came from, under a section break.
        `summary`: append one short summary (written by the model on this PC)
        instead. The branch is archived, not deleted. unmerge_back() takes it
        all back. No card: it only copies the owner's own kept words."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)) or not isinstance(summary, bool):
            return 400, _branch_fail("bad_request")
        aead, _why = self._tag_cipher()
        if aead is None:
            return 503, _branch_fail("unavailable")
        if not self.db_path.exists():
            return 404, _branch_fail("not_found")
        cols = [x.strip() for x in self._TURN_COLS.split(",")]
        ix = {name: i for i, name in enumerate(cols)}

        def read():
            with self._lock, closing(self._connect()) as c:
                meta = self._meta_read(c, "branch:" + cid)
                if not meta:
                    return 409, "not_branch"
                into = str(meta.get("from") or "")
                if c.execute("SELECT 1 FROM conversations WHERE id=?", (into,)).fetchone() is None:
                    return 409, "source_gone"
                rows = c.execute(f"SELECT {self._TURN_COLS} FROM turns WHERE conversation_id=?"
                                 " AND idx >= ? ORDER BY idx",
                                 (cid, int(meta.get("base") or 0))).fetchall()
                if not rows:
                    return 409, "nothing_new"
                try:
                    plain = [self._open(aead, r[ix["text"]],
                                        self._aad(cid, r[ix["idx"]])) for r in rows]
                except Exception:
                    return 503, "unavailable"
                return 200, (meta, into, [list(r) for r in rows], plain)

        code, got = read()
        if code != 200:
            return code, _branch_fail(got)
        meta, into, rows, plain = got
        # What was read here is all this merge covers: a message said while the
        # summary is being written stays "new" for the next merge.
        upto = int(meta.get("base") or 0) + len(rows)
        if meta.get("cloud"):
            mark = ("\n\n" + CLOUD_BRANCH_MARK).encode("utf-8")
            plain = [t.split(mark)[0] if r[ix["role"]] == "user" else t
                     for r, t in zip(rows, plain)]
        if summary:
            # Outside the lock: the model can take a while.
            if ask_factory is None:
                try:
                    import jarvis_ai_jobs
                    ask_factory = jarvis_ai_jobs.ASK_FACTORY
                except Exception:                        # noqa: BLE001
                    return 503, _branch_fail("no_summary")
            ask, _why = ask_factory()
            said = "\n".join(("Me: " if r[ix["role"]] == "user" else "Atlas: ")
                             + t.decode("utf-8", "replace") for r, t in zip(rows, plain))
            text = ask("Summarise this side chat in a few short plain sentences: what was "
                       "asked, what was decided, what is still open. Only what it says.\n\n"
                       + said[-12000:]) if ask else None
            text = " ".join(str(text or "").split())
            if not text:
                return 503, _branch_fail("no_summary")
            last = rows[-1]
            outside = 1 if any(r[ix["read_outside"]] for r in rows) else 0
            pair = []
            for role, words in (("user", SUMMARY_QUESTION), ("assistant", text)):
                row = list(last)
                row[ix["role"]] = role
                row[ix["at"]] = self._clock()
                # "pasted": not the owner's own words, so nothing is learned.
                row[ix["provenance"]] = "pasted" if role == "user" else None
                row[ix["read_outside"]] = outside
                row[ix["answer_kept"]] = 1 if role == "user" else 0
                row[ix["voice_check"]] = None
                # A summary may repeat anything the chat used.
                got = [r[ix["used_saved"]] for r in rows]
                row[ix["used_saved"]] = (1 if 1 in got else None if None in got else 0)
                pair.append(row)
            rows, plain = pair, [SUMMARY_QUESTION.encode("utf-8"), text.encode("utf-8")]
        with self._lock, closing(self._connect()) as c:
            have = int(c.execute("SELECT COUNT(*) FROM turns WHERE conversation_id=?",
                                 (into,)).fetchone()[0])
            start = int(c.execute("SELECT COALESCE(MAX(idx), -1) + 1 FROM turns"
                                  " WHERE conversation_id=?", (into,)).fetchone()[0])
            before = c.execute("SELECT updated, archived_at FROM conversations WHERE id=?",
                               (into,)).fetchone()
            if before is None:
                return 409, _branch_fail("source_gone")
            try:
                marks = self._marks_read(c, aead, into)
            except Exception:
                return 503, _branch_fail("unavailable")
            hush = self._hush_read(c, into)
            money_row = c.execute("SELECT 1 FROM meta WHERE k=?",
                                  (self._money_key(into),)).fetchone()
            now = self._clock()
            with c:
                q = ",".join("?" * len(cols))
                last_user = -1
                for n, (row, text) in enumerate(zip(rows, plain)):
                    idx = start + n
                    row[ix["conversation_id"]] = into
                    row[ix["idx"]] = idx
                    row[ix["text"]] = self._seal(aead, text, self._aad(into, idx))
                    c.execute(f"INSERT INTO turns ({self._TURN_COLS}) VALUES ({q})", row)
                    if row[ix["role"]] == "user":
                        last_user = idx
                if rows[0][ix["role"]] == "user" and start > 0:
                    self._marks_write(c, aead, into, marks + [start])
                if last_user >= 0:
                    # Already read by the learner in the branch (fork's rule).
                    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                              (self._hush_key(into),
                               json.dumps({"upto": last_user,
                                           "erased": bool(hush and hush["erased"])}
                                          ).encode("utf-8")))
                    self._hush_floor.pop(into, None)
                if money_row is None and c.execute(
                        "SELECT 1 FROM meta WHERE k=?", (self._money_key(cid),)).fetchone():
                    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                              (self._money_key(into), b"1"))
                    self._money[into] = True
                c.execute("UPDATE conversations SET updated=?, archived_at=NULL WHERE id=?",
                          (now, into))
                c.execute("UPDATE conversations SET archived_at=COALESCE(archived_at, ?)"
                          " WHERE id=?", (int(now), cid))
                self._meta_json(c, "mergedback:" + into,
                                {"branch": cid, "start": start, "count": len(rows),
                                 "turns": have + len(rows), "was_updated": before[0],
                                 "base": int(meta.get("base") or 0),
                                 "added_money": money_row is None, "hush": hush})
                self._meta_json(c, "branch:" + cid, dict(meta, base=upto))
        if any(r[ix["read_outside"]] for r in rows):
            self.note_outside(into)
        return 200, {"ok": True, "id": into, "added": len(rows), "summary": summary}

    def unmerge_back(self, cid) -> tuple:
        """POST /api/conversations/unmerge_back: take the last merge-back into
        `cid` out again. Refused when the chat has new messages since."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)):
            return 400, _branch_fail("bad_request")
        aead, _why = self._tag_cipher()
        if aead is None:
            return 503, _branch_fail("unavailable")
        if not self.db_path.exists():
            return 404, _branch_fail("not_found")
        with self._lock, closing(self._connect()) as c:
            back = self._meta_read(c, "mergedback:" + cid)
            if not back:
                return 409, _branch_fail("not_merged_back")
            have = int(c.execute("SELECT COUNT(*) FROM turns WHERE conversation_id=?",
                                 (cid,)).fetchone()[0])
            if have != int(back.get("turns") or 0):
                return 409, _branch_fail("changed")
            start = int(back.get("start") or 0)
            branch = str(back.get("branch") or "")
            try:
                marks = self._marks_read(c, aead, cid)
            except Exception:
                return 503, _branch_fail("unavailable")
            with c:
                c.execute("DELETE FROM turns WHERE conversation_id=? AND idx >= ?", (cid, start))
                c.execute("DELETE FROM message_pins WHERE conversation_id=? AND idx >= ?",
                          (cid, start))
                self._marks_write(c, aead, cid, [m for m in marks if m < start])
                hush = back.get("hush")
                self._meta_json(c, self._hush_key(cid), hush if isinstance(hush, dict) else None)
                self._hush_floor.pop(cid, None)
                if back.get("added_money"):
                    c.execute("DELETE FROM meta WHERE k=?", (self._money_key(cid),))
                    self._money.pop(cid, None)
                c.execute("UPDATE conversations SET updated=? WHERE id=?",
                          (back.get("was_updated"), cid))
                c.execute("UPDATE conversations SET archived_at=NULL WHERE id=?", (branch,))
                meta = self._meta_read(c, "branch:" + branch)
                if meta:
                    self._meta_json(c, "branch:" + branch,
                                    dict(meta, base=int(back.get("base") or 0)))
                self._meta_json(c, "mergedback:" + cid, None)
        _forget_tool_results([cid])
        return 200, {"ok": True, "id": cid, "branch": branch}

    def _drop_unknown_tag(self, c, cid: str) -> None:
        """After a chat was put back: a tag deleted while it was held is
        gone, so the chat comes back untagged rather than under a number
        nothing explains. Leaves it alone if the registry cannot be read."""
        try:
            row = c.execute("SELECT tag_id FROM conversations WHERE id=?", (cid,)).fetchone()
            if row is None or row[0] is None:
                return
            ids = {t["id"] for t in self._load_tags(c, self._cipher())["tags"]}
        except Exception:
            return
        if row[0] not in ids:
            c.execute("UPDATE conversations SET tag_id=NULL WHERE id=?", (cid,))

    def tainted_from(self, cid):
        """The number of the first turn that read outside text, or None. Every
        turn from that one on is tainted. The running PC does not call this
        (the learner reads each turn's own `read_outside` mark, and
        _rehydrate does the same per row); it is kept for the tests that
        pin the marks (the second chat audit, 2026-09-28)."""
        if not self.db_path.exists():
            return None
        with self._lock, closing(self._connect()) as c:
            row = c.execute("SELECT MIN(idx) FROM turns WHERE conversation_id=?"
                            " AND read_outside=1", (cid,)).fetchone()
        return None if row is None or row[0] is None else int(row[0])

    def delete(self, cid) -> bool:
        """One conversation. True if there was one. There is no delete-all here: the one
        exception, "Forget a time frame", is take_out() below, after a checked
        list and ONE approval card.

        The conversation's own user words are ALSO scrubbed out of the receipts
        store before the rows go (audit DATA D5, 2026-10-18): a receipt records
        what a tool was given, and a turn's words could have been put in one.
        The words are read with the chat key, inside this delete, and handed to
        jarvis_receipts.purge_words after the rows are gone - best effort, like
        memory's erase: the deletion itself never fails because of it."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)) or not self.db_path.exists():
            return False
        words = []
        with self._lock, closing(self._connect()) as c:
            with c:
                found = c.execute("SELECT 1 FROM conversations WHERE id=?",
                                  (cid,)).fetchone() is not None
                if found:
                    words = self._words_for_receipts(c, cid)
                    self._drop(c, [cid])
                    self._mark_gone(c, cid)
        if found:
            self._deleted()
            _purge_receipts(words)
            _forget_tool_results([cid])
        return found

    def _words_for_receipts(self, c, cid) -> list:
        """EVERY one of the user's own words in `cid`, for the receipts purge.
        [] when the key is unavailable (nothing can be read, and the delete
        still happens).

        The 200-turn limit that used to be here is gone (data-integrity audit
        F2, 2026-10-28): a 500-turn conversation's later words were never
        scrubbed, so a receipt could keep what a delete was supposed to forget.
        The key is asked for with `_cipher()`, not `_recording()`, so a delete
        made while the chat-history SWITCH is off still scrubs its receipts -
        the rows are there either way."""
        try:
            aead = self._cipher()
        except Exception:
            return []
        out = []
        try:
            rows = c.execute(
                "SELECT idx, text FROM turns WHERE conversation_id=? AND role='user'"
                " ORDER BY idx", (cid,)).fetchall()
        except Exception:
            return []
        # _connect() here does not set a row factory (this module reads plain
        # columns on purpose, so it never needs one): rows are tuples.
        for idx, blob in rows:
            try:
                text = self._open(aead, blob, self._aad(cid, idx)).decode("utf-8")
            except Exception:
                continue
            text = " ".join(text.split())
            if text:
                out.append(text)
        return out

    def set_keep_days(self, days) -> int:
        """Set the retention window, sweeping FIRST and saving after.

        THE ORDER IS THE FIX (data-integrity audit F5, 2026-10-28). It used to
        save the window and THEN sweep, so a sweep that raised left the new
        window saved while the caller answered "could not save the setting" -
        false, and it hid the fact that the window had changed. Now:

          * the sweep runs for the NEW window before anything is saved, so a
            sweep that fails changes nothing at all and says so;
          * the window is saved only after the sweep committed, so "saved" is
            never claimed for a window whose deletion did not happen;
          * a save that fails after a successful sweep says exactly that, with
            the number already deleted.

        Raises `KeepDaysFailed` with the plain words for either half."""
        try:
            deleted = self.sweep(keep_days=days)
        except Exception as exc:
            raise KeepDaysFailed(
                "Nothing was changed: the conversations outside the new window could not "
                f"be deleted ({type(exc).__name__}), so the new window was NOT saved.",
                deleted=0) from exc
        try:
            self._save_settings(keep_days=days)
        except Exception as exc:
            raise KeepDaysFailed(
                "The new window could not be saved "
                f"({type(exc).__name__}), but {deleted} "
                f"conversation{'' if deleted == 1 else 's'} "
                f"{'was' if deleted == 1 else 'were'} already deleted for it.",
                deleted=deleted) from exc
        return deleted

    # -- "Forget a time frame" (jarvis_forget_range.py, 2026-09-28) --------
    #
    # The one exception to "there is no delete-all" (docs/JARVIS-API.md
    # section 18): the owner's decision of 2026-09-28. It never deletes by
    # itself - jarvis_forget_range.py lists the conversations first, the
    # owner unticks any to keep, ONE approval card lists every one, and only
    # the ids on that card reach take_out(). What take_out() removes is held
    # IN MEMORY for the 10-minute Undo (put_back()), still sealed exactly as
    # it was on disk, and never written anywhere else.

    _TURN_COLS = ("conversation_id, idx, at, role, provenance, device, lane, read_outside,"
                  " answer_kept, voice_check, text, used_saved")

    def overlapping(self, start: float, end: float, limit: int = 201,
                    only=None, pinned=None) -> dict:
        """The conversations that OVERLAP [start, end) - a message at or
        after `start` and before `end`, or one that started before and went
        on after. Oldest first, at most `limit`, with how many in all.

        {"items": [{"id", "title", "started", "updated", "turns", "in_frame",
        "spills", "pinned"}], "total": n, "why_not": ""}. `spills`: the
        conversation also has messages outside the frame - deleting it deletes
        those too, and the list says so. Titles need the key; without it
        `why_not` says why and `items` is empty. `only`: these ids and no
        others (checking that the ids on an approval card are still in the
        frame). `pinned`: None (every conversation, as before), True (only
        pinned ones) or False (only the ones "Forget a time frame" may delete
        - a pinned chat is always kept, owner's decision 2026-11-04)."""
        out = {"items": [], "total": 0, "why_not": ""}
        if not self.db_path.exists():
            return out
        ids = None
        if only is not None:
            ids = [i for i in only if isinstance(i, str) and _CID.fullmatch(i)]
            if not ids:
                return out
        with self._lock, closing(self._connect()) as c:
            # A conversation's own first and last message, from its turns
            # (`started`/`updated` are the same moments, kept on the row).
            sql = ("SELECT " + _conv_cols("c") + ","
                   " (SELECT COUNT(*) FROM turns t WHERE t.conversation_id=c.id),"
                   " (SELECT COUNT(*) FROM turns t WHERE t.conversation_id=c.id"
                   "   AND t.at >= ? AND t.at < ?),"
                   " (SELECT MIN(at) FROM turns t WHERE t.conversation_id=c.id),"
                   " (SELECT MAX(at) FROM turns t WHERE t.conversation_id=c.id)"
                   " FROM conversations c"
                   " WHERE COALESCE(c.started, c.updated) < ? AND " + _LAST_AT + " >= ?")
            where = ("SELECT COUNT(*) FROM conversations c"
                     " WHERE COALESCE(c.started, c.updated) < ? AND " + _LAST_AT + " >= ?")
            args = [float(start), float(end), float(end), float(start)]
            count_args = [float(end), float(start)]
            if ids is not None:
                marks = ",".join("?" * len(ids))
                sql += f" AND c.id IN ({marks})"
                where += f" AND c.id IN ({marks})"
                args += ids
                count_args += ids
            if pinned is not None:
                # False: the deletable ones (`pinned` is 1 or NULL, never 0).
                flt = " AND c.pinned IS " + ("NOT NULL" if pinned else "NULL")
                sql += flt
                where += flt
            out["total"] = int(c.execute(where, count_args).fetchone()[0])
            rows = c.execute(sql + " ORDER BY COALESCE(c.started, c.updated), c.id LIMIT ?",
                             args + [max(0, int(limit))]).fetchall()
        if not rows:
            return out
        try:
            aead = self._cipher()
        except KeyUnavailable as exc:
            out["why_not"] = str(exc)
            return out
        except Exception as exc:
            out["why_not"] = f"the chat history could not be opened ({type(exc).__name__})"
            return out
        nc = len(CONV_COLS)
        for r in rows:
            cv = _conv_named(r)
            cid, title, started, updated = cv["id"], cv["title"], cv["started"], cv["updated"]
            kind, tid = cv["kind"], cv["tag_id"]
            n, inside, first, last = r[nc:nc + 4]
            first = first if first is not None else started
            last = last if last is not None else updated
            out["items"].append({
                "id": cid, "title": self._title(aead, cid, title),
                "started": float(started or first or 0), "updated": float(updated or last or 0),
                "turns": int(n), "in_frame": int(inside),
                "kind": kind if kind in KINDS else "chat", "tag_id": _tag_id(tid),
                "pinned": bool(cv["pinned"]),
                "spills": bool((first is not None and first < start)
                               or (last is not None and last >= end))})
        return out

    def take_out(self, cids) -> dict:
        """Deletes these conversations from the file - secure_delete and the
        usual VACUUM, as delete() does - and returns them, sealed as they
        were, for put_back(): {cid: {"conversation": row, "turns": [rows]}}.
        An id that is not there is skipped. The caller keeps what comes back
        in memory only, for the 10-minute Undo."""
        held = {}
        if not self.db_path.exists():
            return held
        with self._lock, closing(self._connect()) as c:
            with c:
                for cid in cids:
                    if not (isinstance(cid, str) and _CID.fullmatch(cid)):
                        continue
                    conv = c.execute(f"SELECT {_conv_cols(raw=True)} FROM conversations"
                                     " WHERE id=?", (cid,)).fetchone()
                    if conv is None:
                        continue
                    turns = c.execute(f"SELECT {self._TURN_COLS} FROM turns"
                                      " WHERE conversation_id=? ORDER BY idx", (cid,)).fetchall()
                    held[cid] = {"conversation": tuple(conv), "turns": [tuple(t) for t in turns]}
                    hush = c.execute("SELECT v FROM meta WHERE k=?",
                                     (self._hush_key(cid),)).fetchone()
                    if hush is not None:
                        held[cid]["hush"] = bytes(hush[0])
                    sealed_marks = self._marks_raw(c, cid)
                    if sealed_marks is not None:
                        # Still sealed as on disk (AAD id|"marks" needs no key
                        # to hold, only to open when the chat is joined back).
                        held[cid]["marks"] = sealed_marks
                    if c.execute("SELECT 1 FROM meta WHERE k=?",
                                 (self._money_key(cid),)).fetchone() is not None:
                        held[cid]["money"] = True
                    # Pinned messages ride along, still sealed, so the
                    # 10-minute Undo of "Forget a time frame" puts them back.
                    pins = c.execute("SELECT idx, role, pinned_at, v FROM message_pins"
                                     " WHERE conversation_id=?", (cid,)).fetchall()
                    if pins:
                        held[cid]["message_pins"] = [
                            (int(p[0]), p[1], p[2], bytes(p[3])) for p in pins]
                    self._drop(c, [cid])
        if held:
            self._deleted()
            _forget_tool_results(list(held))
        return held

    def purge_held_receipts(self, held) -> int:
        """Scrub the words of conversations HELD for the Forget-a-time-frame
        Undo, once that Undo has expired (data-integrity audit F2, 2026-10-28).

        `held` is exactly what `take_out()` returned: the rows, still sealed as
        they were on disk. This is NOT done at take_out() time because the
        receipts scrub cannot be undone, and the ten minutes are a real Undo -
        so `jarvis_forget_range` calls this the moment the window closes.
        Never raises (the chats are already gone; a receipts store that cannot
        be reached must not turn that into an error) and returns how many
        words were handed to the purge.

        KNOWN LIMIT, said rather than hidden: the Undo lives in this process's
        memory, so a backend restart inside the ten minutes drops the held rows
        and this scrub never runs (finding F6 of the same audit, not fixed
        here). The chats are gone either way; only their words in old receipts
        would remain."""
        words = []
        try:
            aead = self._cipher()
        except Exception:
            return 0
        for cid, h in (held or {}).items():
            if not isinstance(h, dict):
                continue
            for t in h.get("turns") or []:
                try:
                    row_cid, idx, _at, role = t[:4]
                    blob = t[10]                        # text (_TURN_COLS)
                except (TypeError, ValueError, IndexError):
                    continue
                if role != "user" or not isinstance(blob, (bytes, bytearray)):
                    continue
                try:
                    text = self._open(aead, blob, self._aad(row_cid or cid, idx)).decode("utf-8")
                except Exception:
                    continue
                text = " ".join(text.split())
                if text:
                    words.append(text)
        if words:
            _purge_receipts(words)
        return len(words)

    def put_back(self, held: dict) -> dict:
        """Undo for take_out(): {"restored": [cid], "failed": {cid: why}}.

        A conversation the owner went on with after it was deleted (the app
        still had it open, so a new message made it again) is joined back
        together: the old messages first, the new ones after them. The new
        ones are re-sealed at their new places, which needs the key; without
        it that one conversation is not put back, and `failed` says why."""
        out = {"restored": [], "failed": {}}
        if not isinstance(held, dict) or not held:
            return out
        with self._lock, closing(self._connect()) as c:
            for cid, h in held.items():
                try:
                    with c:
                        self._put_one(c, cid, h)
                        self._drop_unknown_tag(c, cid)
                    out["restored"].append(cid)
                except KeyUnavailable as exc:
                    out["failed"][cid] = str(exc)
                except Exception as exc:
                    out["failed"][cid] = f"it could not be written back ({type(exc).__name__})"
        return out

    def _put_one(self, c, cid: str, h: dict) -> None:
        conv = h["conversation"]
        turns = h["turns"]
        if h.get("money") is True:
            c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                      (self._money_key(cid), b"1"))
            self._money[cid] = True
        if isinstance(h.get("hush"), (bytes, bytearray)):
            # "Already learned from before a Forget" goes back with the chat.
            c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                      (self._hush_key(cid), bytes(h["hush"])))
        marks = ",".join("?" * len(self._TURN_COLS.split(",")))
        now_conv = c.execute("SELECT updated FROM conversations WHERE id=?", (cid,)).fetchone()
        if now_conv is None:
            n = len(CONV_COLS)
            conv = tuple(conv) + (None,) * (n - len(conv))    # held before kind/tag existed
            c.execute("INSERT INTO conversations (%s) VALUES (%s)"
                      % (", ".join(CONV_COLS), ",".join("?" * n)), conv[:n])
            for t in turns:
                c.execute(f"INSERT INTO turns ({self._TURN_COLS}) VALUES ({marks})", t)
            if isinstance(h.get("marks"), (bytes, bytearray)):
                c.execute("INSERT OR REPLACE INTO marks (conversation_id, v) VALUES (?, ?)",
                          (cid, bytes(h["marks"])))
            self._put_back_pins(c, cid, h)
            return
        aead = self._cipher()
        newer = c.execute(f"SELECT {self._TURN_COLS} FROM turns WHERE conversation_id=?"
                          " ORDER BY idx", (cid,)).fetchall()
        c.execute("DELETE FROM turns WHERE conversation_id=?", (cid,))
        for t in turns:
            c.execute(f"INSERT INTO turns ({self._TURN_COLS}) VALUES ({marks})", t)
        nxt = (max((t[1] for t in turns), default=-1)) + 1
        # Only messages said AFTER the ones held: anything at or before the
        # last held one is already among them - a copy put back by other
        # means in the meantime (restoring a backup, say) - and would
        # otherwise appear twice.
        last_held = max((float(t[2] or 0) for t in turns), default=0.0)
        newer = [t for t in newer if float(t[2] or 0) > last_held]
        moved = {}                      # a newer message's old number -> its new one
        for t in newer:
            plain = self._open(aead, t[10], self._aad(cid, t[1]))
            row = list(t)
            moved[int(t[1])] = nxt
            row[1] = nxt
            row[10] = self._seal(aead, plain, self._aad(cid, nxt))
            c.execute(f"INSERT INTO turns ({self._TURN_COLS}) VALUES ({marks})", row)
            nxt += 1
        # Section breaks: the held ones come back as they were; ones made since
        # follow their messages to the new numbers (a break above a message
        # that was already among the held ones is dropped with the duplicate).
        held_marks, now_marks = [], []
        try:
            if isinstance(h.get("marks"), (bytes, bytearray)):
                held_marks = self._marks_clean(json.loads(self._open(
                    aead, bytes(h["marks"]), self._aad(cid, "marks")).decode("utf-8")))
            now_marks = [moved[m] for m in self._marks_read(c, aead, cid) if m in moved]
            self._marks_write(c, aead, cid, held_marks + now_marks)
        except Exception:
            pass        # a section break that will not open never blocks Undo
        # Pinned messages: a pin made since on a newer message follows it to its
        # new number (its words are re-sealed for that number); the held pins
        # come back at their old numbers, which the held messages kept.
        # All read first and all deleted before any is written back: a moved
        # number can equal another pin's old number, and writing one by one
        # would overwrite that pin before it had moved.
        try:
            now_pins = c.execute("SELECT idx, role, pinned_at, v FROM message_pins"
                                 " WHERE conversation_id=?", (cid,)).fetchall()
            c.execute("DELETE FROM message_pins WHERE conversation_id=?", (cid,))
            for idx, role, at, blob in now_pins:
                if int(idx) not in moved:
                    continue
                new_idx = moved[int(idx)]
                try:
                    words = self._open(aead, blob, self._aad(cid, f"pin:{idx}"))
                except Exception:
                    continue    # a pin that will not open never blocks Undo
                c.execute("INSERT OR REPLACE INTO message_pins"
                          " (conversation_id, idx, role, pinned_at, v)"
                          " VALUES (?, ?, ?, ?, ?)",
                          (cid, new_idx, role, at,
                           self._seal(aead, words, self._aad(cid, f"pin:{new_idx}"))))
        except Exception:
            pass        # a pin that will not open never blocks Undo
        self._put_back_pins(c, cid, h)
        # The old title and first moment; the newer last moment stays.
        c.execute("UPDATE conversations SET title=?, started=? WHERE id=?",
                  (conv[CONV_COLS.index("title")], conv[CONV_COLS.index("started")], cid))
        # The tag it had, unless the owner filed it somewhere since.
        held_tag = conv[CONV_COLS.index("tag_id")] if len(conv) > CONV_COLS.index("tag_id") \
            else None
        if held_tag is not None:
            c.execute("UPDATE conversations SET tag_id=? WHERE id=? AND tag_id IS NULL",
                      (held_tag, cid))

    @staticmethod
    def _put_back_pins(c, cid: str, h: dict) -> None:
        """The pinned messages take_out() held, back as they were (still
        sealed for their own numbers). A pin already there is left alone."""
        for row in h.get("message_pins") or ():
            try:
                idx, role, at, blob = row
                c.execute("INSERT OR IGNORE INTO message_pins"
                          " (conversation_id, idx, role, pinned_at, v)"
                          " VALUES (?, ?, ?, ?, ?)", (cid, int(idx), role, at, bytes(blob)))
            except Exception:
                continue

    # -- pinned messages (section 18.8, 2026-12-15) -------------------------
    def _find_turn(self, c, aead, cid: str, text: str, role) -> Optional[tuple]:
        """(idx, role, plain words) of the NEWEST kept turn in `cid` whose words
        match `text` (whitespace squeezed, first MESSAGE_PIN_MATCH characters
        compared), or None. `role`, when given, must match too. This is how an
        app pins the answer on its screen without knowing the PC's turn
        number; it reads only this one chat."""
        want = _pin_words(text)[:MESSAGE_PIN_MATCH]
        if not want:
            return None
        rows = c.execute("SELECT idx, role, text FROM turns WHERE conversation_id=?"
                         " ORDER BY idx DESC", (cid,)).fetchall()
        for idx, r, blob in rows:
            if role is not None and r != role:
                continue
            try:
                plain = self._open(aead, blob, self._aad(cid, idx)).decode("utf-8")
            except Exception:
                continue
            if _pin_words(plain)[:MESSAGE_PIN_MATCH] == want:
                return int(idx), r, plain
        return None

    def set_message_pin(self, cid, pinned, *, idx=None, text=None, role=None) -> tuple:
        """POST /api/history/message-pin: pin ONE message of one kept chat, or
        take the pin off. (http code, answer). The message is named by its turn
        number `idx` (History knows it) or by its words `text` (the chat on
        screen knows only those). Pinning twice is pinning once, and keeps the
        first moment. Works while recording is switched off - it marks a chat
        already kept - but needs the key, because the words are sealed."""
        if not (isinstance(cid, str) and _CID.fullmatch(cid)) or not isinstance(pinned, bool):
            return 400, _message_pin_fail("bad_request")
        by_idx = idx is not None
        if by_idx:
            if not _is_int(idx) or idx < 0 or idx > _INT64_MAX or text is not None:
                return 400, _message_pin_fail("bad_request")
        elif not (isinstance(text, str) and _pin_words(text)):
            return 400, _message_pin_fail("bad_request")
        if role is not None and role not in _MESSAGE_PIN_ROLES:
            return 400, _message_pin_fail("bad_request")
        aead, why = self._tag_cipher()
        if aead is None:
            return 503, _message_pin_fail(
                "unavailable", _off_message(why, "Nothing was pinned."))
        if not self.db_path.exists():
            return 404, _message_pin_fail("not_found")
        with self._lock, closing(self._connect()) as c:
            if c.execute("SELECT 1 FROM conversations WHERE id=?", (cid,)).fetchone() is None:
                return 404, _message_pin_fail("not_found")
            if by_idx:
                got = c.execute("SELECT idx, role, text FROM turns"
                                " WHERE conversation_id=? AND idx=?", (cid, idx)).fetchone()
                found = None
                if got is not None and (role is None or got[1] == role):
                    try:
                        found = (int(got[0]), got[1], self._open(
                            aead, got[2], self._aad(cid, got[0])).decode("utf-8"))
                    except Exception:
                        found = None
            else:
                found = self._find_turn(c, aead, cid, text, role)
            if found is None:
                # Unpinning a message that is no longer there is still a
                # success when no pin is left for it: nothing to take off.
                if not pinned and by_idx:
                    with c:
                        c.execute("DELETE FROM message_pins WHERE conversation_id=?"
                                  " AND idx=?", (cid, idx))
                    return 200, {"ok": True, "id": cid, "idx": int(idx), "pinned": False,
                                 "pinned_at": None, "count": self._pin_count(c)}
                return 404, _message_pin_fail("not_kept")
            at_idx, at_role, plain = found
            have = c.execute("SELECT pinned_at FROM message_pins WHERE conversation_id=?"
                             " AND idx=?", (cid, at_idx)).fetchone()
            if pinned:
                if have is not None:
                    at = have[0]
                else:
                    # The cap REFUSES rather than dropping the oldest pin: a
                    # list that quietly forgets what the owner kept is worse
                    # than one that says why it cannot take another.
                    if self._pin_count(c) >= MESSAGE_PIN_MAX:
                        return 409, _message_pin_fail("full")
                    at = int(self._clock())
                    with c:
                        c.execute("INSERT INTO message_pins"
                                  " (conversation_id, idx, role, pinned_at, v)"
                                  " VALUES (?, ?, ?, ?, ?)",
                                  (cid, at_idx, at_role, at, self._seal(
                                      aead, _pin_snippet(plain).encode("utf-8"),
                                      self._aad(cid, f"pin:{at_idx}"))))
            else:
                at = None
                with c:
                    c.execute("DELETE FROM message_pins WHERE conversation_id=? AND idx=?",
                              (cid, at_idx))
            count = self._pin_count(c)
        return 200, {"ok": True, "id": cid, "idx": at_idx, "role": at_role,
                     "pinned": pinned, "pinned_at": int(at) if at else None,
                     "count": count}

    @staticmethod
    def _pin_count(c) -> int:
        return int(c.execute("SELECT COUNT(*) FROM message_pins").fetchone()[0])

    def _pinned_turns(self, cid: str) -> list:
        """The turn numbers of `cid` that are pinned, for the conversation read."""
        try:
            with closing(self._connect()) as c:
                return sorted(int(r[0]) for r in c.execute(
                    "SELECT idx FROM message_pins WHERE conversation_id=?", (cid,)))
        except Exception:
            return []

    def message_pins(self) -> dict:
        """GET /api/history/message-pins: every pinned message, newest pin
        first, at most MESSAGE_PIN_MAX. Each row: the chat id and title, the
        turn number, who said it, the short copy of the words, when the
        message was said and when it was pinned. A pin whose chat has gone
        (it cannot normally happen - `_drop` removes them together) is
        removed here rather than shown."""
        base = {"ok": True, "pins": [], "count": 0, "cap": MESSAGE_PIN_MAX,
                "why_not": ""}
        if not self.db_path.exists():
            return base
        aead, why = self._tag_cipher()
        if aead is None:
            return dict(base, ok=False, why_not=why)
        out = []
        with self._lock, closing(self._connect()) as c:
            rows = c.execute(
                "SELECT p.conversation_id, p.idx, p.role, p.pinned_at, p.v,"
                " cv.title, t.at, cv.conversation_id IS NULL, t.text"
                " FROM message_pins p"
                " LEFT JOIN (SELECT id AS conversation_id, title FROM conversations) cv"
                "   ON cv.conversation_id = p.conversation_id"
                " LEFT JOIN turns t ON t.conversation_id = p.conversation_id AND t.idx = p.idx"
                " ORDER BY p.pinned_at DESC, p.conversation_id, p.idx DESC"
                " LIMIT ?", (MESSAGE_PIN_MAX,)).fetchall()
            orphans = [(r[0], r[1]) for r in rows if r[7]]
            if orphans:
                with c:
                    c.executemany("DELETE FROM message_pins WHERE conversation_id=?"
                                  " AND idx=?", orphans)
            for cid, idx, role, at, blob, title_blob, said_at, orphan, turn_blob in rows:
                if orphan:
                    continue
                try:
                    words = self._open(aead, blob, self._aad(cid, f"pin:{idx}")).decode("utf-8")
                except Exception:
                    words = "(this message could not be opened)"
                # The fingerprint is taken from the whole kept message, not the
                # short copy, so it matches what the app has on screen.
                try:
                    match = _pin_match(self._open(aead, turn_blob, self._aad(cid, idx)).decode("utf-8"))
                except Exception:
                    match = ""
                out.append({"id": cid, "idx": int(idx), "role": role or "",
                            "text": words, "title": self._title(aead, cid, title_blob),
                            "at": int(said_at or 0), "pinned_at": int(at or 0),
                            "match": match})
        return dict(base, pins=out, count=len(out))


# ------------------------------------------------------ the module's own log

_DEFAULT: Optional[ChatLog] = None
_DEFAULT_LOCK = threading.Lock()


def _log() -> ChatLog:
    global _DEFAULT
    with _DEFAULT_LOCK:
        if _DEFAULT is None:
            d = _config_dir()
            _DEFAULT = ChatLog(d / "chat-history.db", d / "chat-history.json",
                               _history_key_provider(d / "chat-history.db"))
        return _DEFAULT


def use(log: Optional[ChatLog]) -> None:
    """Replace the module's log (tests). None: make the real one on next use."""
    global _DEFAULT
    with _DEFAULT_LOCK:
        _DEFAULT = log


def record_turn(body, *, lane: str = "", turn: Optional[dict] = None,
                at: Optional[float] = None) -> dict:
    return _log().record_turn(body, lane=lane, turn=turn, at=at)


def last_answers(limit=20, days=14) -> dict:
    return _log().last_answers(limit=limit, days=days)


def recent_own_words(limit=60, days=90) -> dict:
    return _log().recent_own_words(limit=limit, days=days)


def note_transcript(text: str, *, strictness, model, mode, source: str = "") -> None:
    """Called by the PC's speech route with each transcript it produced."""
    _log().note_transcript(text, strictness=strictness, model=model, mode=mode,
                           source=source)


def live_turn(conversation_id, text) -> Optional[dict]:
    """For jarvis_auto_learn: did this PC see this message arrive live, in
    this conversation, and with what provenance? None if not."""
    return _log().live_turn(conversation_id, text)


def note_hush(conversation_id, erased: bool = False) -> None:
    _log().note_hush(conversation_id, erased)


def hush_floor(conversation_id) -> Optional[dict]:
    return _log().hush_floor(conversation_id)


def live_upto(conversation_id) -> Optional[int]:
    return _log().live_upto(conversation_id)


def live_turn_any(text, skip_hushed: bool = False) -> Optional[dict]:
    """live_turn() in any conversation: the newest entry for these words."""
    return _log().live_turn_any(text, skip_hushed)


_NOTED = threading.local()


def _newest_words(messages) -> str:
    for m in reversed(messages if isinstance(messages, list) else []):
        if isinstance(m, dict) and m.get("role") == "user":
            return json.dumps(m.get("content"), sort_keys=True, default=str)
    return ""


#: The only marks that mean "the owner's own words" (jarvis_agent._NOT_OWN_WORDS
#: is every other one).
_OWN_MARKS = ("typed", "voice")


def _not_own(message) -> bool:
    text, picture = _text_of(message.get("content"))
    return bool((text.strip() or picture) and message.get("provenance") not in _OWN_MARKS)


def note_request(body) -> None:
    """Remember, for this request's thread only, which conversation the newest
    question belongs to. The PC's chat route hands the agent a copy of the
    request without `conversation_id`, so every follow-up question looked like
    one from a chat this PC had never met, and was treated as if it had read
    outside text (field test, 2026-12-31: a timer was refused)."""
    cid = body.get("conversation_id") if isinstance(body, dict) else None
    words = _newest_words(body.get("messages")) if isinstance(cid, str) else ""
    _NOTED.seen = (cid, words) if words else None


def noted_conversation(messages) -> str:
    """The id note_request() saw on this thread for this same question, or ""."""
    seen = getattr(_NOTED, "seen", None)
    return seen[0] if seen and seen[1] == _newest_words(messages) else ""


def conversation_tainted(conversation_id, messages=None) -> bool:
    """For jarvis_agent: has an earlier turn of this conversation read
    outside text? `messages`: the request's, as they arrived. Fails closed
    for a conversation this process has not met (G1)."""
    return _log().conversation_tainted(conversation_id, messages)


def other_words(conversation_id, messages, app_context: bool = False) -> bool:
    """For jarvis_agent: did an EARLIER turn of this conversation hold words
    that are not the owner's own (pasted, shared, clipboard, a picture's
    caption, an unchecked voice, an app's note) or a system message from the
    app? The turn being asked now is remembered for the next one. Fails closed."""
    return _log().other_words(conversation_id, messages, app_context)


def note_outside(conversation_id) -> bool:
    """For jarvis_agent: mark this conversation tainted as soon as a reading
    tool returns, before the turn is recorded (security audit 2026-10-18).
    Same in-memory mark the end-of-turn record makes; no database write."""
    return _log().note_outside(conversation_id)


def conversation_money(conversation_id, messages=None) -> bool:
    """For jarvis_agent: did an earlier turn of this conversation add up the
    owner's bank spending (my_spending)? A web search then asks first and a
    chatbot is not started from it. Not a taint: nothing else changes."""
    return _log().conversation_money(conversation_id, messages)


def note_money(conversation_id) -> None:
    _log().note_money(conversation_id)


def delete(conversation_id) -> bool:
    """One conversation, gone for good. True if there was one to delete.

    The same call `/api/history/delete` makes (`handle_post`, above) and
    what "Erase the words" + "Also delete the chat it came from" makes
    (`jarvis_memory.py` `erase()`, the owner's decision, 2026-09-27) - one
    module function, so both callers delete a conversation the same way."""
    return _log().delete(conversation_id)


def record_support(cid, title, rows) -> dict:
    """A finished customer-support chat (jarvis_support.py), kept encrypted
    as its own conversation - see ChatLog.record_support."""
    return _log().record_support(cid, title, rows)


def record_chatbot(cid, title, rows, *, kind: str = "chatbot") -> dict:
    """A finished chatbot conversation or comparison (jarvis_chatbot.py,
    jarvis_chatbot_compare.py), kept encrypted as its own conversation of
    kind "chatbot" or "compare" - see ChatLog.record_chatbot."""
    return _log().record_chatbot(cid, title, rows, kind=kind)


def status() -> dict:
    return _log().status()


def brief(conversation_id) -> Optional[dict]:
    """One conversation's title, kind and last change - see ChatLog.brief."""
    return _log().brief(conversation_id)


def overlapping(start: float, end: float, limit: int = 201, only=None,
                pinned=None) -> dict:
    """"Forget a time frame" (jarvis_forget_range.py): the conversations in
    a time frame, with their titles - optionally only the pinned ones (kept)
    or only the deletable ones. See ChatLog.overlapping."""
    return _log().overlapping(start, end, limit, only, pinned)


def take_out(cids) -> dict:
    """"Forget a time frame", after its ONE approval card: these
    conversations deleted from the file, and handed back sealed, for the
    10-minute Undo. See ChatLog.take_out."""
    return _log().take_out(cids)


def put_back(held: dict) -> dict:
    """The Undo of take_out(). See ChatLog.put_back."""
    return _log().put_back(held)


def purge_held_receipts(held: dict) -> int:
    """The receipts scrub for a Forget-a-time-frame whose Undo has expired.
    See ChatLog.purge_held_receipts: the held rows are exactly what take_out()
    returned."""
    return _log().purge_held_receipts(held)


def tags() -> dict:
    """GET /api/history/tags's answer (ChatLog.tags)."""
    return _log().tags()


def tag_chat(cid, tag_id) -> tuple:
    """POST /api/history/tag: (http code, answer). See ChatLog.set_tag. The
    same call "label this chat Work" makes (jarvis_quick.py)."""
    return _log().set_tag(cid, tag_id)


def fork_chat(cid, upto) -> tuple:
    """POST /api/history/fork: (http code, answer). See ChatLog.fork."""
    return _log().fork(cid, upto)


def mark_chat(cid, idx, on) -> tuple:
    """POST /api/history/mark: (http code, answer). See ChatLog.set_mark."""
    return _log().set_mark(cid, idx, on)


def rename_chat(cid, title) -> tuple:
    """Rename one kept chat. (http code, answer). See ChatLog.set_title."""
    return _log().set_title(cid, title)


def rename_post(body) -> tuple:
    """POST /api/conversations/rename {"id", "title"} - the route's whole job.

    WHILE THE LISTS ARE HIDDEN IT ANSWERS 423 FOR EVERY ID, before it looks at
    one, exactly like pin and archive: a 200 against a 404 would tell a locked
    PC's caller whether a chat exists. The audit line says only that a chat was
    renamed - never the old or the new title."""
    if _private_view()["locked"]:
        return 423, _rename_fail("locked")
    if not isinstance(body, dict) or set(body) != {"id", "title"}:
        return 400, _rename_fail("bad_request")
    code, out = rename_chat(body["id"], body["title"])
    if code == 200:
        _audit("history.rename", {"changed": bool(out.get("changed"))})
    return code, out


def merge_post(body) -> tuple:
    """POST /api/conversations/merge {"ids": [...], "title"?} (JARVIS-API
    section 18.10). 423 for every request while the lists are hidden, before
    any id is looked at. The audit line says how many chats - never a title."""
    if _private_view()["locked"]:
        return 423, _merge_fail("locked")
    if not isinstance(body, dict) or "ids" not in body or not set(body) <= {"ids", "title"}:
        return 400, _merge_fail("bad_request")
    code, out = _log().merge(body["ids"], body.get("title"))
    if code == 200:
        _audit("history.merge", {"chats": len(out.get("merged") or [])})
    return code, out


def branch_post(body) -> tuple:
    """POST /api/conversations/branch {"id", "picks", "mode", "question"?}
    (JARVIS-API section 18.12). 423 while the lists are hidden. The audit line
    says the kind and how many messages were picked - never a word."""
    if _private_view()["locked"]:
        return 423, _branch_fail("locked")
    if not isinstance(body, dict) or not {"id", "picks", "mode"} <= set(body) \
            or not set(body) <= {"id", "picks", "mode", "question"}:
        return 400, _branch_fail("bad_request")
    code, out = _log().branch(body["id"], body["picks"], body["mode"], body.get("question"))
    if code == 200:
        _audit("history.branch", {"mode": body["mode"], "picked": len(body["picks"])})
    return code, out


def merge_back_post(body) -> tuple:
    """POST /api/conversations/merge_back {"id", "summary"?}."""
    if _private_view()["locked"]:
        return 423, _branch_fail("locked")
    if not isinstance(body, dict) or "id" not in body or not set(body) <= {"id", "summary"}:
        return 400, _branch_fail("bad_request")
    code, out = _log().merge_back(body["id"], body.get("summary", False))
    if code == 200:
        _audit("history.merge_back", {"added": out["added"], "summary": out["summary"]})
    return code, out


def unmerge_back_post(body) -> tuple:
    """POST /api/conversations/unmerge_back {"id"}: Undo merge back."""
    if _private_view()["locked"]:
        return 423, _branch_fail("locked")
    if not isinstance(body, dict) or set(body) != {"id"}:
        return 400, _branch_fail("bad_request")
    code, out = _log().unmerge_back(body["id"])
    if code == 200:
        _audit("history.unmerge_back", {})
    return code, out


def unmerge_post(body) -> tuple:
    """POST /api/conversations/unmerge {"id"}: Undo merge. 423 while hidden."""
    if _private_view()["locked"]:
        return 423, _merge_fail("locked")
    if not isinstance(body, dict) or set(body) != {"id"}:
        return 400, _merge_fail("bad_request")
    code, out = _log().unmerge(body["id"])
    if code == 200:
        _audit("history.unmerge", {"restored": len(out.get("restored") or [])})
    return code, out


def delete_held(conversation_id) -> dict:
    """The owner's one-chat delete WITH the undo window (the clear card's
    approved delete): Recently deleted for
    `undo_minutes`, then gone for good. {"deleted", "held", "minutes"}."""
    return _log().hold_delete(conversation_id)


def was_deleted(conversation_id) -> bool:
    """True when the owner deleted this chat and it has not been brought back."""
    return _log().was_deleted(conversation_id)


def undo_minutes() -> int:
    """The undo window now, in minutes (0: off). Reads only the settings file."""
    return _log().undo_minutes()


def deleted_get() -> tuple:
    """GET /api/conversations/deleted: Recently deleted, newest first, and the
    window. 423 while the lists are hidden - a title is the owner's words."""
    if _private_view()["locked"]:
        return 423, _restore_fail("locked")
    log = _log()
    try:
        rows = log.binned()
    except Exception:                       # noqa: BLE001 - said, never raised
        return 503, _restore_fail("unavailable")
    return 200, {"ok": True, "undo_minutes": log.undo_minutes(), "conversations": rows}


def restore_post(body) -> tuple:
    """POST /api/conversations/restore {"id"}: bring one deleted chat back
    while its window is open. 423 for every id while the lists are hidden."""
    if _private_view()["locked"]:
        return 423, _restore_fail("locked")
    if not isinstance(body, dict) or set(body) != {"id"}:
        return 400, _restore_fail("bad_request")
    code, out = _log().restore(body["id"])
    if code == 200:
        _audit("history.restore", {})
    return code, out


def search(query, limit=SEARCH_DEFAULT, kind=None) -> dict:
    """GET /api/history/search's answer (ChatLog.search). For the apps'
    History screens only: nothing a model or a chat turn can call reaches
    this (docs/JARVIS-API.md section 71)."""
    return _log().search(query, limit=limit, kind=kind)


# ------------------------------------------------------ turning it back on

_LOCK = threading.Lock()
_PENDING: dict = {}          # {"id", "since"} while an ON card waits
_WITHDRAWN: set = set()
_LAST: dict = {}             # {"outcome", "why", "at"} - how the last card ended
_LATEST: dict = {}           # {"id"} - the card raised most recently; only it sets _LAST
#: Held from an approved card's "was it withdrawn?" check through
#: set_enabled(True), and from OFF's withdrawing through set_enabled(False):
#: an OFF pressed in between used to be answered "off" and then overwritten
#: by the card (red team R5). Always taken BEFORE _LOCK.
_SWITCH = threading.Lock()


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _tier(action: str) -> str:
    try:
        import jarvis_framework as _fw
        return str(_fw.action_tier(action))
    except Exception as exc:
        return f"unreadable ({type(exc).__name__})"


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-history-card", daemon=True).start()


def _audit(event: str, detail: dict) -> None:
    try:
        import jarvis_framework as _fw
        _fw.audit_log(event, detail)
    except Exception:
        pass


def _finish(pid: str, outcome: str, why: str = "") -> None:
    with _LOCK:
        if _PENDING.get("id") == pid:
            _PENDING.clear()
        _WITHDRAWN.discard(pid)
        if _LATEST.get("id") not in (None, pid):
            # An older, withdrawn card answered after a newer one was raised:
            # its outcome must not be shown as the newer card's.
            return
        _LAST.clear()
        _LAST.update(outcome=outcome, why=why, at=time.time())
    _audit("history.card", {"outcome": outcome})


def _decide(pid: str, apply: Callable[[bool], dict], gate: Callable,
            tier_of: Callable[[str], str]) -> None:
    try:
        v = gate(ACTION, {"text": CARD_TEXT, "what": "turn on chat history",
                          "leaves_this_pc": False}, CARD_TEXT)
    except Exception as exc:
        return _finish(pid, "refused", f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    allowed = getattr(v, "allowed", False) is True
    outcome = getattr(v, "outcome", None)
    if outcome is None:
        outcome = "approved" if (allowed and vtier == "ask") else "refused"
    if vtier != "ask" or tier_of(ACTION) != "ask":
        return _finish(pid, "refused",
                       f"the gate answered at tier {vtier!r}, which is not a person saying yes")
    if not (allowed and outcome == "approved"):
        if outcome in ("denied", "timed_out"):
            return _finish(pid, outcome)
        return _finish(pid, "refused", str(getattr(v, "reason", "refused")))
    with _SWITCH:
        # Held until history is on and _LAST says so: an OFF pressed
        # meanwhile waits for it, then turns history off (R5).
        with _LOCK:
            withdrawn = pid in _WITHDRAWN
        if withdrawn:
            return _finish(pid, "withdrawn",
                           "you turned chat history off while the card was waiting")
        try:
            out = apply(True) or {}
        except Exception as exc:
            return _finish(pid, "failed", f"{type(exc).__name__}")
        if out.get("ok") is False:
            return _finish(pid, "failed", str(out.get("error", "")))
        _finish(pid, "enabled")


#: Said with every "Delete conversations older than" choice, in both apps'
#: confirm: customer-support records are never deleted by it.
SUPPORT_KEPT_NOTE = ("Customer-support chat records are not deleted by this - delete one "
                     "yourself in History if you want it gone.")


def support_kept_words(n: int) -> str:
    """After a keep_days change, when support records older than it were
    kept back (ChatLog.sweep)."""
    return (f" {n} customer-support chat record{' was' if n == 1 else 's were'} older than "
            "that and kept - delete one yourself in History if you want it gone.")


def _keep_words(days: int) -> str:
    return {0: "Conversations are kept until you delete them.",
            30: "Conversations older than 30 days are deleted.",
            90: "Conversations older than 90 days are deleted.",
            365: "Conversations older than 1 year are deleted."}[days]


def request_settings(body, *, gate: Optional[Callable] = None,
                     tier_of: Optional[Callable[[str], str]] = None,
                     spawn: Optional[Callable] = None, log: Optional[ChatLog] = None) -> tuple:
    """POST /api/history/settings. Returns (http code, body). One setting per
    request: {"enabled": bool} or {"keep_days": 0|30|90|365}."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    log = log or _log()
    if not isinstance(body, dict) or len(body) != 1:
        return 400, {"error": 'send one setting: {"enabled": true|false}, '
                              '{"keep_days": 0|30|90|365} or {"undo_minutes": 0|10|60}'}
    key, value = next(iter(body.items()))
    if key == "undo_minutes":
        # The undo window (2026-12-12): how long a deleted chat waits in
        # Recently deleted. Either way at once, no card: it never makes a
        # chat leave the PC, and Off deletes whatever is still held.
        if isinstance(value, bool) or value not in UNDO_MINUTES:
            return 400, {"error": "The undo window must be 0 (off), 10 or 60 minutes."}
        try:
            log.set_undo_minutes(value)
        except Exception as exc:
            return 500, {"ok": False, "error": f"could not save the setting ({type(exc).__name__})"}
        _audit("history.undo_minutes", {"undo_minutes": value})
        out = log.status()
        out.update(ok=True, message=undo_setting_words(value))
        return 200, out
    if key == "keep_days":
        if isinstance(value, bool) or value not in KEEP_DAYS:
            return 400, {"error": "keep_days must be 0 (keep until deleted), 30, 90 or 365"}
        try:
            deleted = log.set_keep_days(value)
        except KeepDaysFailed as exc:
            # The order changed (data-integrity audit F5, 2026-10-28): the
            # sweep runs BEFORE the save, so this answer never claims a window
            # that was changed was not saved, and never calls a failed
            # half-change "could not save the setting". `exc` carries the
            # plain words for whichever half failed and how many chats were
            # already deleted.
            _audit("history.keep_days_failed", {"keep_days": value,
                                                "deleted": exc.deleted,
                                                "saved": exc.saved})
            return 500, {"ok": False, "error": str(exc), "deleted": exc.deleted}
        except Exception as exc:
            return 500, {"ok": False, "error": f"could not save the setting ({type(exc).__name__})"}
        _audit("history.keep_days", {"keep_days": value, "deleted": deleted})
        try:
            held = log.support_past_keep()
        except Exception:
            held = 0
        out = log.status()
        out.update(ok=True, deleted=deleted, support_kept=held,
                   message=_keep_words(value) + (
                       f" {deleted} conversation{'' if deleted == 1 else 's'} "
                       f"{'was' if deleted == 1 else 'were'} deleted now." if deleted
                       else " None were deleted now.") + (support_kept_words(held)
                                                           if held else ""))
        return 200, out
    if key != "enabled" or not isinstance(value, bool):
        return 400, {"error": 'need {"enabled": true|false} or {"keep_days": 0|30|90|365}'}
    if not value:
        with _SWITCH:
            # The lock an approved card holds from its withdrawn check to
            # set_enabled(True): this OFF is never overwritten by it (R5).
            with _LOCK:
                if _PENDING:
                    # Withdrawn AND no longer the waiting card: approving it
                    # does nothing, and a later ON raises a fresh card instead
                    # of pointing at this one (chat history audit, 2026-09-24).
                    _WITHDRAWN.add(_PENDING["id"])
                    _PENDING.clear()
            try:
                log.set_enabled(False)
            except Exception as exc:
                return 500, {"ok": False,
                             "error": f"could not save the setting ({type(exc).__name__})"}
        _audit("history.off", {})
        out = log.status()
        out.update(ok=True, enabled=False, waiting=False, message=OFF_TEXT)
        return 200, out
    if log.settings()["enabled"] and not state()["waiting"]:
        out = log.status()
        out.update(ok=True, message="Chat history is already on.")
        return 200, out
    tier = tier_of(ACTION)
    if tier != "ask":
        return 503, {"ok": False, "error": (
            f"{ACTION} is tier {tier!r} in jarvis-framework.toml; turning chat history on "
            f"needs a person to say yes, so it must be 'ask'")}
    with _LOCK:
        pid = None if _PENDING else _uuid.uuid4().hex
        if pid is not None:
            _PENDING.update(id=pid, since=time.time())
            _LATEST["id"] = pid
    if pid is None:
        # status() reads the card state under _LOCK, so not inside it.
        out = log.status()
        out.update(ok=True, waiting=True, enabled=False,
                   message="A card to turn chat history on is already waiting for "
                           "your approval.")
        return 202, out
    try:
        spawn(lambda: _decide(pid, log.set_enabled, gate, tier_of))
    except Exception:
        with _LOCK:
            _PENDING.clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    out = log.status()
    out.update(ok=True, waiting=True, enabled=False,
               message="Waiting for your approval. Chat history turns on only if you "
                       "approve the card, on your PC or phone.")
    return 202, out


def state() -> dict:
    """{"waiting": bool, "last": {...} | None} - the ON card."""
    with _LOCK:
        return {"waiting": bool(_PENDING), "last": dict(_LAST) or None}


def _reset_for_tests() -> None:
    with _LOCK:
        _PENDING.clear()
        _WITHDRAWN.clear()
        _LAST.clear()
        _LATEST.clear()


# ------------------------------------------------------------- the routes

def _query(qs: str) -> dict:
    from urllib.parse import parse_qs
    try:
        return {k: v[0] for k, v in parse_qs(qs or "", keep_blank_values=True).items() if v}
    except Exception:
        return {}


#: GET /api/history/search (section 71). jarvis_brain_reads.py answers it;
#: chat-history.patch's own dispatch in jarvis_hud.py never sees it.
SEARCH_PATH = "/api/history/search"


def _hidden_list(out: dict) -> dict:
    """GET /api/history's answer while App lock or "Hide memory lists and chat
    history" is on: every row goes - a title is the owner's own words, and a
    PINNED row is no different, so the Pinned group disappears with the rest -
    and the counts and the switch stay, because they say nothing about what
    was said. This is the same shape the desktop applies to the same answer
    (`redact_list` in `lock/rules.rs`), so the two cannot describe it two
    ways; a client that gets it shows its "hidden" line instead of a list."""
    if not isinstance(out, dict):
        return out
    rows = out.get("conversations")
    if isinstance(rows, list):
        out = dict(out)
        out["hidden_count"] = len(rows)
        out["hidden"] = True
        out["conversations"] = []
    return out


def handle_get(path: str, query: str = "") -> tuple:
    """GET /api/history, /api/history/conversation, /api/history/search and
    /api/history/tags. (code, body). `/api/history` takes `archived=1` (or
    `true`) for the archived chats only; absent, `0`, `false` or anything
    unreadable is the ordinary list - every chat that is NOT archived."""
    q = _query(query)
    log = _log()
    if path == "/api/history":
        try:
            limit = int(q.get("limit", LIST_DEFAULT))
        except (TypeError, ValueError):
            limit = LIST_DEFAULT
        before = None
        try:
            b = float(q["before"]) if q.get("before") else None
            # Seconds, not milliseconds: anything past tomorrow is ignored.
            if b is not None and 0 < b < time.time() + 86400:
                before = b
        except (TypeError, ValueError):
            before = None
        out = log.list(limit=limit, before=before,
                       kind=q.get("kind") or None, tag=q.get("tag") or None,
                       archived=_archived_filter(q.get("archived")))
        # While App lock or "Hide memory lists and chat history" is on, EVERY
        # row is withheld - a pinned one too - so no caller can learn a chat's
        # title (or that it exists) from this route. The hook is absent ->
        # unlocked, so a standalone checkout is unchanged.
        return 200, _hidden_list(out) if _private_view()["locked"] else out
    if path == "/api/history/tags":
        return 200, log.tags()
    if path == "/api/history/tags/suggest":
        # Overnight suggested tags (section 104): the switch's state only.
        try:
            import jarvis_tag_suggest
        except Exception:
            return 404, {"error": "no such route"}
        return jarvis_tag_suggest.handle_get()
    if path == SEARCH_PATH:
        # "Search what was said" (section 71). The words arrive in ?q=, are
        # used for this one scan and dropped: never logged, never audited,
        # never kept. A too-short or too-long search is a 200 with
        # query_ok false and a sentence, not an error.
        try:
            limit = int(q.get("limit", SEARCH_DEFAULT))
        except (TypeError, ValueError):
            limit = SEARCH_DEFAULT
        return 200, log.search(q.get("q", ""), limit=limit, kind=q.get("kind") or None)
    if path == MESSAGE_PINS_PATH:
        # Pinned messages (section 18.8): every pin, newest first. While the
        # private lists are hidden NO row leaves - a pin carries the owner's
        # words and a chat's title - and the count stays, like History's list.
        out = log.message_pins()
        if _private_view()["locked"]:
            out = dict(out, hidden=True, hidden_count=len(out.get("pins") or []), pins=[],
                       count=0)
        return 200, out
    if path == "/api/history/conversation":
        cid = q.get("id", "")
        if not _CID.fullmatch(cid or ""):
            return 400, {"error": "need ?id=<conversation id>"}
        try:
            conv = log.get(cid)
        except KeyUnavailable as exc:
            return 503, {"error": str(exc)}
        if conv is None:
            return 404, {"error": "no such conversation - it may have been deleted"}
        return 200, conv
    return 404, {"error": "no such route"}


def handle_post(route: str, body) -> tuple:
    """POST /api/history/delete, /settings, /tags, /tag, /pin, /archive,
    /fork, /mark and /tags/suggest. (code, body)."""
    if route == "/api/history/delete":
        if not isinstance(body, dict) or set(body) != {"id"} or not isinstance(body["id"], str):
            return 400, {"error": 'need {"id": "<conversation id>"} - one conversation '
                                  'per request'}
        # This direct, cardless route is final at once, as it always was: no
        # app calls it (both use the carded /api/conversations/clear, whose
        # approved delete waits in Recently deleted - delete_held below).
        if not _log().delete(body["id"]):
            return 404, {"error": "no such conversation - it may already be deleted"}
        _audit("history.delete", {})
        return 200, {"ok": True}
    if route == "/api/history/settings":
        return request_settings(body)
    if route == "/api/history/tags":
        # Chat tags (section 99): the owner's own organisation, no card.
        return _log().tag_op(body)
    if route == "/api/history/tag":
        if not isinstance(body, dict) or set(body) != {"id", "tag_id"}:
            return 400, _tag_fail("bad_request")
        return _log().set_tag(body["id"], body["tag_id"])
    if route == "/api/history/pin":
        # Pinned chats (section 18.3, 2026-10-27): one chat, one flag, no
        # card. The audit line says which way it went and nothing else - no
        # title, no words.
        #
        # WHILE THE LISTS ARE HIDDEN THIS ROUTE ANSWERS 423 FOR EVERY ID,
        # before it looks at one: a 200 ("pinned it") against a 404 ("no such
        # chat") would tell a locked PC's caller whether a chat exists, which
        # is exactly what App lock is for. Same body, same sentence, whatever
        # was asked.
        view = _private_view()
        if view["locked"]:
            return 423, _pin_fail("locked")
        if not isinstance(body, dict) or set(body) != {"id", "pinned"}:
            return 400, _pin_fail("bad_request")
        code, out = _log().set_pin(body["id"], body["pinned"])
        if code == 200:
            _audit("history.pin", {"pinned": out["pinned"]})
        return code, out
    if route == "/api/history/archive":
        # Archived chats (section 18.3, 2026-10-30): one chat, one reversible
        # local flag, no card - putting a chat away reveals nothing and sends
        # nothing. The audit line says which way it went and nothing else: no
        # title, no words.
        #
        # WHILE THE LISTS ARE HIDDEN THIS ROUTE ANSWERS 423 FOR EVERY ID,
        # before it looks at one, exactly like /api/history/pin: a 200
        # ("archived it") against a 404 ("no such chat") would tell a locked
        # PC's caller whether a chat exists. Same body, same sentence,
        # whatever was asked.
        view = _private_view()
        if view["locked"]:
            return 423, _archive_fail("locked")
        if not isinstance(body, dict) or set(body) != {"id", "archived"}:
            return 400, _archive_fail("bad_request")
        code, out = _log().set_archived(body["id"], body["archived"])
        if code == 200:
            _audit("history.archive", {"archived": out["archived"]})
        return code, out
    if route == MESSAGE_PIN_PATH:
        # Pinned messages (section 18.8): one message, one reversible
        # bookmark, no card. 423 for EVERY body while the lists are hidden,
        # before anything is looked up - the same no-oracle rule as /pin. The
        # audit line says which way it went and nothing else.
        if _private_view()["locked"]:
            return 423, _message_pin_fail("locked")
        if not isinstance(body, dict) or not {"id", "pinned"} <= set(body) \
                or not set(body) <= {"id", "pinned", "idx", "text", "role"} \
                or ("idx" in body) == ("text" in body):
            return 400, _message_pin_fail("bad_request")
        text = body.get("text")
        if isinstance(text, str) and len(text) > 4 * MESSAGE_PIN_MATCH:
            return 400, _message_pin_fail("bad_request")
        code, out = _log().set_message_pin(body["id"], body["pinned"], idx=body.get("idx"),
                                           text=text, role=body.get("role"))
        if code == 200:
            _audit("history.message_pin", {"pinned": out["pinned"]})
        return code, out
    if route == "/api/history/tags/suggest":
        # Overnight suggested tags (section 104): on = ONE card, off = at once.
        try:
            import jarvis_tag_suggest
        except Exception:
            return 404, {"error": "no such route"}
        return jarvis_tag_suggest.handle_post(body)
    if route == "/api/history/mark":
        # New section here (section 106): a divider, view-only, no card. The
        # audit line holds no words and no turn number.
        if not isinstance(body, dict) or set(body) != {"id", "idx", "on"}:
            return 400, _mark_fail("bad_request")
        code, out = _log().set_mark(body["id"], body["idx"], body["on"])
        if code == 200:
            _audit("history.mark", {"on": out["on"]})
        return code, out
    if route == "/api/history/fork":
        # Fork from here (section 110): the owner's own kept words, copied
        # on this PC; no card. The audit line holds counts, never words.
        if not isinstance(body, dict) or set(body) != {"id", "upto"}:
            return 400, _fork_fail("bad_request")
        code, out = _log().fork(body["id"], body["upto"])
        if code == 200:
            _audit("history.fork", {"turns": out["turns"]})
        return code, out
    return 404, {"error": "no such route"}
