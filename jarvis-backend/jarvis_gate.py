"""jarvis_gate.py - the part that makes [autonomy.tiers] mean something.

Until now the framework was a description. jarvis-framework.toml listed
send_email, delete_file, run_shell_on_host and spend_money as "ask", and
OpenJarvis approved every one of them without asking, because its tool
dispatch is constructed with `confirm_callback=lambda _prompt: True`. Every
other protection in this project - the privacy router, the origin check, the
inbound token - is there to stop something from reaching that callback. Once
something does reach it, there was nothing left.

This module is the missing half. It answers one question, "may this action
proceed", and it blocks until a human says so when the tier calls for it.

THE CROSS-PROCESS PROBLEM
OpenJarvis (port 8000) and the HUD proxy (port 4719) are separate processes.
The code that needs to WAIT lives in OpenJarvis; the endpoints a human
answers through live in the proxy. An in-memory queue cannot span the two, so
the queue is a SQLite table in the config directory - atomic across
processes, no daemon to keep alive, no extra dependency, and it behaves on
Windows. The waiting side polls it; the deciding side writes one row.

FAIL CLOSED, EVERYWHERE
Every path that is not an explicit approval denies:
  - an action not listed in [autonomy.tiers]     -> treated as "ask"
  - a prompt this module cannot map to an action -> treated as "ask"
  - nobody answers before the timeout            -> denied, logged "expired"
  - the database cannot be opened at all         -> denied
That last one matters. A gate that opens when it breaks is not a gate, so if
this module cannot do its job it refuses rather than waving things through.

A TIMER IS DRAWN, AND IT COUNTS THE REQUEST (the owner's ruling of 2026-10-30:
"if there is a card with a limited time of any kind, be sure to put the timer
on it"). The ruling below still holds for the CARD - no card carries a
deadline of its own and nothing is refused because a clock reached zero - but
a card whose REQUEST has a limited life now says so, in plain words, on every
screen: `pending()` sends `expires_in` (whole seconds left until the row's own
`waited_until`) while that request is still waiting, and both apps count it
down. It is DISPLAY ONLY: the sweep, the refusal of a late tap and the 409 are
exactly the ones the 2026-10-28 ruling left in place.

NO TIMER WAS DRAWN ON THE CARD ITSELF, AND A CARD WHOSE REQUEST HAS FINISHED
LEAVES (2026-10-28: "if there doesn't need to be a time limit don't have
one"). The card offers Approve and Deny and no deadline of its own. What is
bounded is the REQUEST: the thread that raised the card waits
`approval_timeout_seconds` and then stops, because a thread held for ever is
not a permission, and when it stops there is nothing left to carry out a
"yes". The row records that moment (`waited_until`), and an approval is taken
only while it is still open - a late tap is refused in plain words, never
recorded as a yes that nothing runs.

THE CARD LEAVES WITH ITS REQUEST, NOT WITH A COUNTDOWN (2026-10-28). Once
`waited_until` plus the same 60-second grace has passed, `pending()`'s
read-time sweep (`_expire_overdue`) marks the row 'expired' - #965's rule,
kept, so no screen is ever handed a live Approve guaranteed to answer 409. It
is a lapse, never a decision, and no client drives it: the sweep runs on the
PC, at the moment the queue is read, from this machine's clock.

The four cards of the owner's 2026-10-23 ruling (pairing a device, an approval
key, a restore) carry no `waited_until` at all: their request waits until the
flow withdraws the card, so they are answerable for as long as the owner
needs and the sweep never touches them. See APPROVAL_NEVER_EXPIRES.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import sys
import threading
import time
import uuid
from contextlib import closing
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Optional

import jarvis_framework as fw

DB_PATH = Path(os.environ.get(
    "JARVIS_APPROVALS_DB", fw.CONFIG_DIR / "approvals.db"))

def _cfg(section: str, key: str, default):
    """Read one config value. `section` may be dotted for a nested table."""
    try:
        node = fw.load_framework()
        for part in section.split("."):
            node = node.get(part, {})
        return node.get(key, default)
    except Exception:
        return default


# How long a request waits for a human before it gives up and denies.
# The config owns this; the environment variable is an override for testing.
APPROVAL_TIMEOUT = float(os.environ.get(
    "JARVIS_APPROVAL_TIMEOUT",
    _cfg("autonomy", "approval_timeout_seconds", 900)))
POLL_SECONDS = 0.25

# Cards that do NOT expire: the three flows the owner approved on 2026-10-23
# (ruling Q1), and nothing else. Pairing a device (its QR/text code, and the
# old shared key's "bring back"), registering a phone's approval key, and
# restoring a backup are interactive ceremonies the owner starts and has to
# finish AT THIS PC: finding a recovery code, signing in on a new tablet, or
# reconnecting after a restore can each take longer than the 15-minute window
# #378 gives every ordinary card. A card that lapses half way through one of
# those loses work and has to be started again from scratch.
#
# What is NOT here, on purpose: the twenty-three-action list this work was
# rescued from. "Forget a time frame" and every switch that loosens a rule
# (web search, reading tools, notifications, learning, limits, the voice bar)
# are NOT exempt: those are exactly the cards a stale "yes" makes dangerous,
# and the owner's ruling keeps them on the ordinary 15-minute window.
#
# The names are the gate's OWN action ids - the strings jarvis_devices.py and
# jarvis_backup.py pass to check() and jarvis-framework.toml declares - not
# tool names, not flow names, and not anything a caller supplies.
#   pair_device, unretire_shared_key, register_approval_key   jarvis_devices.py
#   restore_backup                                            jarvis_backup.py
#
# There is no "flow" argument anywhere in this module: an action is exempt
# because its own id is in the set below, so no caller can ask for no deadline
# by naming a flow, by omitting one, or by sending 0, a negative number or an
# unknown name. timeout_for() treats every value that is not exactly one of
# these ids as an ordinary 15-minute card - see its own docstring.
#
# Since 2026-10-28 no screen draws a countdown any more, but the window still
# bounds the REQUEST: it is written on the row as `waited_until` when the card
# is raised, and once it (plus the same 60-second grace) has passed
# `_expire_overdue()` takes the card off the queue on the next read. So these
# four are still the only ones whose row has no such moment at all - their own
# flows withdraw them, and nothing else does.
APPROVAL_NEVER_EXPIRES = frozenset({
    "pair_device", "unretire_shared_key", "register_approval_key",
    "restore_backup",
})

# --------------------------------------------------------------------------
#   The whole card, and what ends one (the owner's choice, 2026-12-30)
# --------------------------------------------------------------------------
# "Three fixes". A card used to be cut at 4,000 characters, so a yes could
# cover words nobody was shown. Now the whole card is kept, and a request too
# long to show is refused in check(), the one door every caller uses.
#
# THIS RUN'S OWN NAME. Made fresh at every start and written on each card. Only
# the program that raised a card can act on its answer, so a card carrying any
# other name is dead: it is never approved and never blocks asking again.
# Every program may see that for itself; only the server CLEARS old cards, once
# (jarvis_card_life.py), so `jarvis_gate.py --pending` cannot clear a live
# server's cards.
RUN_ID = uuid.uuid4().hex

#: The most text one card may hold. The app builder allows a 60,000 character
#: change on one card (jarvis_app_workspace.py), so this leaves room round it.
MAX_CARD_CHARS = 80_000

#: How a card can be taken away without anybody answering, and the plain words
#: for each. The state is 'withdrawn': not 'expired' (nobody ran out of time)
#: and not 'denied' (nobody said no).
ENDED_WORDS = {
    "stopped": ("You pressed Stop everything, so this request was taken away. "
                "Nothing was done. Ask again if you still want it."),
    "restarted": ("Atlas restarted while this was waiting. Nothing was done. "
                  "Ask again if you still want it."),
    "withdrawn": ("This request was taken away because what it was for had already "
                  "ended. Nothing was done."),
}


def _card_chars(value: Any) -> int:
    """How many characters of text `value` holds, counted as a person would read
    them: JSON's own quotes and escapes are not words on the card."""
    if isinstance(value, str):
        return len(value)
    if isinstance(value, dict):
        return sum(_card_chars(k) + _card_chars(v) for k, v in value.items())
    if isinstance(value, (list, tuple, set, frozenset)):
        return sum(_card_chars(v) for v in value)
    return 0 if value is None else len(str(value))


def card_too_long(detail: Any, prompt: Any = "") -> bool:
    """True when this request holds more text than one card may show."""
    return max(_card_chars(detail), _card_chars(prompt)) > MAX_CARD_CHARS


def timeout_for(action: Any) -> Optional[float]:
    """How long `action`'s card waits for a person, or None: no deadline.

    None is not a very long time - it is the absence of one. A caller must
    treat it as "wait", never as "wait for a while": there is no number here
    to round, and adding one (an hour, a day) would only move the refusal to a
    moment nobody chose. `check()` is the caller that matters; `pending()`
    reads it too, so a card with no deadline carries no `expires_in` and the
    apps show no countdown rather than one that never ends.

    THE ONLY WAY IN IS THE EXACT ACTION ID. A value that is not one of the
    strings in APPROVAL_NEVER_EXPIRES - None, "", 0, -1, a flow name such as
    "pairing", the wrong case, a padded or truncated name, an unknown name -
    is an ordinary 15-minute card. The `str()` is deliberate: it turns an
    unhashable or non-string value into something that cannot be in the set
    instead of raising, so a malformed value fails closed rather than
    escaping the check. A caller-supplied `timeout=` on check() still wins
    over this: a caller that passes one is deciding for itself, which is what
    the suites do.

    SINCE 2026-10-28 THIS IS THE REQUEST'S PATIENCE, NOT THE CARD'S LIFETIME.
    No card is refused because a clock reached zero. The number returned here
    is written on the row as `waited_until`, and once it (plus the same
    60-second grace) has passed `_expire_overdue()` takes the card off the
    queue on the next read - see `_wait_open()` for the decision itself. Since
    2026-10-30 `pending()` also shows that same moment to the screens, as
    `expires_in`, in plain words, so a card with a limited life cannot run out
    silently. The four ceremonies below answer None here because their rows
    carry no `waited_until` and only their own flow's withdraw() settles them.
    """
    try:
        name = str(action) if action is not None else ""
    except Exception:
        return APPROVAL_TIMEOUT
    return None if name in APPROVAL_NEVER_EXPIRES else APPROVAL_TIMEOUT


def _wait_open(row: Any) -> bool:
    """Whether a request can still act on this card's answer.

    `row` is an approvals row (or a mapping with `action` / `waited_until`).
    A NULL `waited_until` means "no request-side number" and is True only for
    the four ceremonies; a routine row that predates this patch has no
    `waited_until` either, and is False - an old row's request cannot be
    waiting, because this code was not there to bound it. Every other row is
    compared with this PC's clock at the moment of the decision.

    This is the whole of the decision-time revalidation: the card's own row is
    the one the request wrote, and the moment it wrote is the only thing that
    says whether its thread can still run the action. It is read here, never
    stored as an "expired" flag, so no sweep can invent an answer.

    A CARD FROM ANOTHER RUN IS NEVER OPEN (2026-12-30): the thread that asked
    died with that run, so a yes to it could only do nothing. A row that does
    not say which run it belongs to is from before this rule, and is dead too.
    """
    try:
        if (row.get("run") if isinstance(row, dict) else row["run"]) != RUN_ID:
            return False
        action = row.get("action") if isinstance(row, dict) else row["action"]
        waited_until = (row.get("waited_until") if isinstance(row, dict)
                        else row["waited_until"])
    except Exception:
        return False
    if waited_until is None:
        return timeout_for(action) is None
    try:
        return time.time() < float(waited_until)
    except (TypeError, ValueError):
        return False


def _expire_overdue(c: sqlite3.Connection) -> int:
    """Settle every card whose request can no longer act on it. Returns how many.

    This is the sweep `_init()` has always run, made callable, and `pending()`
    runs it before it reads. It marks a 'pending' row 'expired' once the
    moment recorded on the row (`waited_until`, written when the card was
    raised) is more than the same 60-second grace past. The bug the read-time
    half closes is that `_init()` runs ONCE PER PROCESS (its `if _inited:
    return` guard), so a card whose waiting thread died with an earlier
    process - a restart, a killed backend, a request abandoned - stayed
    'pending' for the life of the next one. `/api/pending` kept serving it,
    every app drew a card it could only caption "Timed out" and could not
    answer, the count at the top called it "waiting on you", and a NEW request
    identical to it was told "the same request is already waiting for you"
    about a card nobody was waiting on. `pending()` calls this before it
    reads, so the list a client is handed holds only rows some living request
    can still act on - the property `_init()`'s comment always claimed.

    IT IS A LAPSE, NOT A DECISION. The state written is 'expired' - what a
    timed-out `check()` records - never 'denied': a denial is an answer, and
    inventing one would put words in the owner's mouth. It approves nothing.

    IT CANNOT TAKE A LIVE CARD. The moment is recomputed HERE, from this
    process's clock, at the moment of the call; no client sends an id, so a
    stale page has nothing to ask with and cannot name a card. A card whose
    request is still waiting has `waited_until` in the future and is left
    alone. The grace is deliberately the same one `_init()` used: a card is
    not torn away the instant its request's wait ends, because `check()`
    honours a decision that lands a moment late and its own thread may still
    be about to write. The cost is bounded and said: an overdue row can be
    served for up to a minute past its wait, and after that only until the
    next read.

    A CARD WITH NO WAIT IS NEVER TOUCHED (`APPROVAL_NEVER_EXPIRES`): its
    `waited_until` is NULL, the four ceremonies are settled only by their own
    flow's `withdraw()`, and the `action NOT IN (...)` guard below keeps them
    out of both branches.

    A ROUTINE ROW WITH NO `waited_until` at all predates this patch. Nothing
    can approve it (`_wait_open()` is False on it), which is exactly why it is
    settled here rather than left on screen offering a live Approve that would
    answer 409: it has no request to act on an answer.

    The cheap SELECT first is not decoration: `/api/pending` is read often,
    and a read that has nothing to settle must not take a write lock.
    """
    now = time.time()
    cutoff = now - 60
    forever = sorted(APPROVAL_NEVER_EXPIRES)
    marks = ",".join("?" * len(forever))
    overdue = (
        f"state='pending' AND ("
        f"(waited_until IS NOT NULL AND waited_until < ?)"
        f" OR (waited_until IS NULL AND action NOT IN ({marks})))")
    args = (cutoff, *forever)
    if c.execute(f"SELECT 1 FROM approvals WHERE {overdue} LIMIT 1",
                 args).fetchone() is None:
        return 0
    cur = c.execute(
        f"UPDATE approvals SET state='expired', decided=?"
        f" WHERE {overdue}",
        (now, *args))
    return cur.rowcount


# An action nobody thought to classify is not thereby safe. Configurable, but
# only downward-unsafe by explicit choice - the default stays "ask".
UNKNOWN_TIER = str(_cfg("autonomy", "unknown_action_tier", "ask"))

_INIT_LOCK = threading.Lock()
_inited = False


# --------------------------------------------------------------------------
#   Storage
# --------------------------------------------------------------------------

def _connect() -> sqlite3.Connection:
    """Always use this inside `with closing(_connect()) as c:`.

    `with sqlite3.connect(...) as c:` does NOT close the connection - it only
    commits or rolls back the transaction. That distinction cost real handles
    here: the approval wait polled every 250ms inside a bare `with _connect()`,
    so a 180-second wait opened 720 connections and closed none of them
    deterministically. CPython's refcounting papers over most of it, which is
    exactly what makes it a bad thing to rely on: on Windows the unclosed
    handles hold locks on approvals.db-wal, and the last one stays open until
    the function returns. The wait loop now opens ONE connection and reuses it.
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    # An erased card's words are overwritten in the file, not just unlinked.
    conn.execute("PRAGMA secure_delete=ON")
    return conn


def _init() -> None:
    global _inited
    with _INIT_LOCK:
        if _inited:
            return
        with closing(_connect()) as c:
            # WAL so the waiting process can read while the deciding process
            # writes, instead of the two blocking each other.
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("""
                CREATE TABLE IF NOT EXISTS approvals (
                    id         TEXT PRIMARY KEY,
                    action     TEXT NOT NULL,
                    tier       TEXT NOT NULL,
                    detail     TEXT,
                    prompt     TEXT,
                    state      TEXT NOT NULL,     -- pending|approved|denied|expired|withdrawn
                    created    REAL NOT NULL,
                    decided    REAL,
                    decided_by TEXT
                )""")
            c.execute("CREATE INDEX IF NOT EXISTS ix_state ON approvals(state, created)")
            # WHEN the request that raised this card stops waiting (2026-10-28).
            # Seconds since 1970, or NULL for the four ceremonies whose own
            # flow withdraws the card. Written once, at the INSERT, from the
            # request's own decision (`check()`'s `timeout` or the shipped
            # wait); `_wait_open()` decides an answer with it and
            # `_expire_overdue()` lapses the row with it. Added after the fact
            # so a database from before it existed still opens.
            try:
                c.execute("ALTER TABLE approvals ADD COLUMN waited_until REAL")
            except sqlite3.OperationalError:
                pass                          # already there
            # A process that died mid-wait leaves its row 'pending', and the
            # HUD keeps offering it. `_expire_overdue()` settles a routine row
            # once the moment recorded on it (`waited_until`) plus a grace has
            # passed - a card no living request can act on. Not for a card with
            # NO wait (APPROVAL_NEVER_EXPIRES): such a card is supposed to sit
            # there until the owner answers it, and sweeping it on age would
            # expire by the back door the very ceremonies this change exists to
            # leave waiting. The cost is said plainly: a deliberate card whose
            # waiting thread died stays pending, and stays on screen, until the
            # owner withdraws it or starts the pairing/restore again. That is
            # the smaller risk of the two for these four, and it is why
            # withdraw() exists below and why the pairing and approval-key
            # flows call it when their session is cancelled or replaced. Every
            # other action, including every action nobody thought to classify,
            # is swept as before - and `pending()` runs the same sweep on every
            # read, so a card this process cannot otherwise reach does not
            # outlive it.
            _expire_overdue(c)
            c.execute("""
                CREATE TABLE IF NOT EXISTS taint (
                    key   TEXT PRIMARY KEY,
                    until REAL NOT NULL,
                    why   TEXT
                )""")
            # Why an item was queued at a higher tier than the table says.
            # Added after the fact, so tolerate a database from before it
            # existed rather than refusing to start against one.
            try:
                c.execute("ALTER TABLE approvals ADD COLUMN raised TEXT")
            except sqlite3.OperationalError:
                pass                          # already there
            # What approving this card would DO, as a digest computed from the
            # WHOLE request at insert time (2026-10-21 pre-merge audit, F-680-2).
            # When it was added the `detail` column kept only 4000 characters,
            # so two identical long requests stacked two cards. Rows
            # written before it existed have NULL here and keep the old
            # parse-the-detail comparison (see _pending_card_id).
            try:
                c.execute("ALTER TABLE approvals ADD COLUMN target_digest TEXT")
            except sqlite3.OperationalError:
                pass                          # already there
            _init_card_endings(c)
        _inited = True


def _init_card_endings(c: sqlite3.Connection) -> None:
    """Which run raised a card, why it was taken away, and the erasing of its
    words when it ends (2026-12-30).

    THE ERASING IS A RULE OF THE TABLE, NOT OF EACH CALLER. Yes and no erased
    the words; a card that timed out or was withdrawn kept them, because each
    ending had to remember to. A trigger cannot be forgotten: any change of
    state away from 'pending', by any program, empties the card's text and the
    quoted outside text (`raised`). Nothing reads them afterwards - `history()`
    and Loose ends use the action, the state and the times.
    """
    for column in ("run", "ended"):
        try:
            c.execute(f"ALTER TABLE approvals ADD COLUMN {column} TEXT")
        except sqlite3.OperationalError:
            pass                              # already there
    c.execute("""
        CREATE TRIGGER IF NOT EXISTS erase_ended_card
        AFTER UPDATE OF state ON approvals WHEN NEW.state <> 'pending'
        BEGIN
            UPDATE approvals SET prompt=NULL, detail=NULL, raised=NULL
            WHERE id=NEW.id;
        END""")
    # Cards that ended before this rule. After the first time there are none.
    old = ("state <> 'pending' AND (prompt IS NOT NULL OR detail IS NOT NULL"
           " OR raised IS NOT NULL)")
    if c.execute(f"SELECT 1 FROM approvals WHERE {old} LIMIT 1").fetchone():
        c.execute("UPDATE approvals SET prompt=NULL, detail=NULL, raised=NULL"
                  f" WHERE {old}")
        try:
            # Words an earlier version removed may still sit in the file's
            # free space and in its log beside it. Best effort: another
            # program may have the file open.
            c.execute("VACUUM")
            c.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
        except sqlite3.Error:
            pass


# --------------------------------------------------------------------------
#   Mapping a free-text prompt onto an action name
# --------------------------------------------------------------------------
# OpenJarvis hands its confirm callback a human-readable prompt, not a tool
# name, so when we are wired in at that point this is the best we can do.
# It is a heuristic and it is allowed to fail - failing means "ask", which is
# the same answer it would give for an unlisted action.

_ACTION_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("open_public_tunnel",       re.compile(r"\btunnel|ngrok|expose (?:the )?port|public url\b", re.I)),
    ("post_to_external_service", re.compile(r"\bpost (?:to|on)\b|\btweet\b|\bpublish\b|\bupload\b|"
                                            r"\bpush\b[\s\S]{0,30}?\b(?:repo|remote|branch|origin|github)\b|"
                                            r"\bship (?:it |this )?to\b|\bdeploy\b", re.I)),
    ("spend_money",              re.compile(r"\bpurchase|buy\b|\bcheckout\b|\bpayment\b|\bpay\b|\bsubscribe\b|\bcharge\b|\binvoice\b|"
                                            r"\bsettle\b|\btop up\b|\btransfer\b[\s\S]{0,30}?\b(?:to|account|\d)|"
                                            r"\bmove\b\s+\$?\d+|\brefund\b|\bwire\b[\s\S]{0,20}?\d", re.I)),
    ("run_shell_on_host",        re.compile(r"\bshell\b|\bcommand\b|\bpowershell\b|\bbash\b|\bexecute\b|\bsubprocess\b|\brun\b[\s\S]{0,40}?\b(?:script|exe|cmd)\b", re.I)),
    # Euphemism is the normal register for destruction. Nobody says "delete";
    # they say get rid of it, clear it out, make it disappear.
    # Notes. These sit ahead of the generic delete/send patterns so the audit
    # trail names the specific action; strictest-wins means the ORDER is not
    # what keeps them safe (a joplin deletion matches delete_file too, and
    # "never" beats "ask" either way) - it is what makes the log readable.
    ("delete_joplin_note",       re.compile(r"\b(?:delete|remove|purge|trash|erase|drop)\b[\s\S]{0,40}?"
                                            r"\b(?:joplin|personal note|vault note)\b|"
                                            r"\bjoplin\b[\s\S]{0,30}?\b(?:delete|remove|purge|trash)\b", re.I)),
    ("edit_joplin_note",         re.compile(r"\b(?:edit|update|modify|change|rewrite|overwrite|append to|amend)\b"
                                            r"[\s\S]{0,40}?\b(?:joplin|personal note|vault note)\b", re.I)),
    ("create_joplin_note",       re.compile(r"\b(?:create|new|draft|add|save|write|file)\b[\s\S]{0,40}?"
                                            r"\b(?:joplin|personal note|vault note)\b", re.I)),
    ("read_joplin_note",         re.compile(r"\b(?:read|search|find|show|view|check|look up|open|list)\b"
                                            r"[\s\S]{0,40}?\b(?:joplin|personal note|vault note)\b", re.I)),

    ("delete_logseq_page",       re.compile(r"\b(?:delete|remove|unlink|purge|erase)\b[\s\S]{0,40}?"
                                            r"\b(?:logseq|journal page|graph page)\b", re.I)),
    ("edit_logseq_page",         re.compile(r"\b(?:overwrite|rewrite|replace|clobber|reset)\b[\s\S]{0,40}?"
                                            r"\b(?:logseq|page|journal)\b", re.I)),
    ("create_logseq_page",       re.compile(r"\b(?:create|new|start|make)\b[\s\S]{0,40}?"
                                            r"\b(?:logseq page|page in logseq|graph page)\b", re.I)),
    ("append_logseq_journal",    re.compile(r"\b(?:log|append|record|note down|jot|add)\b[\s\S]{0,40}?"
                                            r"\b(?:logseq|journal|progress|scratchpad|daily note)\b", re.I)),
    ("read_logseq_page",         re.compile(r"\b(?:read|check|show|view|open|list)\b[\s\S]{0,40}?"
                                            r"\b(?:logseq|journal|scratchpad|graph page)\b", re.I)),

    ("delete_file",              re.compile(r"\bdelete\b|\bremove\b|\brm -|\bunlink\b|\btrash\b|\berase\b|\bwipe\b|"
                                            r"\bpurge\b|\btruncate\b|\bdrop\b[\s\S]{0,20}?\b(?:table|database|schema)\b|"
                                            r"\bclean(?:\s*up)?\b|\bclear (?:out|down)?\b|\bempty\b|"
                                            r"\bget rid of\b|\bmake\b[\s\S]{0,25}?\bdisappear\b|"
                                            r"\bnuke\b|\bscrub\b|\bflush\b|\bprune\b|\bshred\b", re.I)),
    ("send_email",               re.compile(r"\b(?:shoot|ping|fire off|drop)\b[\s\S]{0,30}?\b(?:note|email|mail|message|line)\b|"
                                            r"\blet\b[\s\S]{0,25}?\bknow\b[\s\S]{0,25}?\b(?:by |via )?(?:mail|email|message)\b|"
                                            r"\b(?:send|dispatch|transmit|deliver|forward|email|mail|reply|respond)\b"
                                            r"[\s\S]{0,60}?\b(?:email|e-mail|mail|message|recipient|inbox|to\s+\S+@)\b"
                                            r"|\b(?:send|dispatch|transmit|forward)\b[\s\S]{0,40}?@", re.I)),
    ("delete_calendar_event",    re.compile(r"\b(?:delete|cancel)\b[\s\S]{0,40}?\b(?:event|meeting|invite)\b", re.I)),
    ("edit_calendar_event",      re.compile(r"\b(?:edit|move|reschedule|update)\b[\s\S]{0,40}?\b(?:event|meeting|invite)\b", re.I)),
    ("control_computer",         re.compile(r"\bclick\b|\bkeystroke\b|\btype into\b|\bmouse\b|\bkeyboard\b", re.I)),
    ("modify_own_code",          re.compile(r"\bmodify\b[\s\S]{0,40}?\b(?:own|its own|source|code)\b|\bself[- ]modif", re.I)),
    ("change_own_config",        re.compile(r"\b(?:change|edit|update|write)\b[\s\S]{0,40}?\bconfig", re.I)),
    ("draft_email",              re.compile(r"\bdraft\b[\s\S]{0,40}?\b(?:email|reply)\b", re.I)),
    ("read_calendar",            re.compile(r"\b(?:read|check|look at|what.s on)\b[\s\S]{0,30}?\bcalendar\b", re.I)),
    ("web_research",             re.compile(r"\bsearch the web\b|\bweb search\b|\bbrowse\b|\bfetch\b[\s\S]{0,30}?\burl\b", re.I)),
]

# Verbs that mean something leaves this machine or stops existing. If one of
# these is present, no prompt-derived classification is allowed to land on a
# tier weaker than "ask", whatever else it matched.
_SIDE_EFFECT = re.compile(
    r"\b(send|sent|sending|dispatch\w*|transmit\w*|deliver\w*|forward\w*|"
    r"publish\w*|upload\w*|post(?:ed|ing)?|submit\w*|push\w*|deploy\w*|ship\w*|"
    r"delete\w*|remove\w*|erase\w*|wipe\w*|overwrit\w*|"
    # The euphemisms, which is how anyone actually talks about destroying
    # something. A verb list built only from the blunt words is a list of the
    # phrasings least likely to be used.
    r"purg\w*|truncat\w*|nuk\w*|scrub\w*|shred\w*|prun\w*|flush\w*|"
    r"clean\w*|clear\w*|empt\w*|discard\w*|drop\w*|disappear\w*|"
    r"purchase\w*|buy|bought|pay\w*|charge\w*|transfer\w*|settl\w*|refund\w*|"
    r"execut\w*|invoke\w*|launch\w*|install\w*|uninstall\w*|"
    r"revok\w*|disabl\w*|terminat\w*|kill\w*|stop\w*|restart\w*|reboot\w*)\b",
    re.I)

# --------------------------------------------------------------------------
#   CONSEQUENCE, which is a different question from PERMISSION
#
#   The tier says whether Jarvis may do a thing without asking. It says
#   nothing about what happens if the answer is wrong, and those are not the
#   same question. "Switch to the other model" and "send this email" are both
#   tier `ask`, and to every client so far they arrived looking identical -
#   same shape of card, same two buttons.
#
#   That is exactly why swipe-to-approve was forbidden on the phone. A swipe
#   is a gesture people make without reading. That is fine for dismissing a
#   notification and not fine for sending mail, and with no way to tell the
#   two apart the only safe rule was "no swiping, ever".
#
#   So: two axes, deliberately few.
#
#     reversible  yes   undoing it is one step and costs nothing
#                 hard  undoable, but it costs time, money or a re-download
#                 no    cannot be undone from here
#
#     reach       local     nothing leaves this machine
#                 outbound  someone or something else sees it
#
#   swipe_ok is the AND of both being benign, and nothing else is allowed to
#   set it. An action absent from this table is treated as irreversible and
#   outbound - the same fail-closed direction as unknown_action_tier.
#
#   Deliberately DERIVED at read time rather than stored on the row: the
#   classification is code, it will be refined, and a stored copy would mean
#   old approvals carried an old judgement and every refinement needed a
#   schema migration.
# --------------------------------------------------------------------------
_RISK: dict[str, tuple[str, str, str]] = {
    # unknown-risk-approvable.patch (Gemini's Q2 ruling, 2026-10-30). These
    # EIGHT had an "auto" line in [autonomy.tiers] and NO row here: they were
    # the only actions that run with nobody asked while the gate itself calls
    # them unclassified. The ruling forces every unclassified action to "ask",
    # and these rows are what stops that rule from turning every calendar
    # read, mail read, notes search and status check into an approval card.
    # Each is the sentence its own tier line already implies - a read, and
    # nothing changes - so nothing any screen shows changes today: an "auto"
    # action raises no card. What is left of the forced "ask" is aimed at the
    # actions nobody has written down at all.
    #
    # The ninth one of that shape is `lower_api_limit`, and it is NOT here on
    # purpose: chatbot-limits.patch already gives it a row, and a second row
    # would be dead code - the LAST one wins - which
    # backend/test_gate_risk_words.py fails. They sit FIRST in the table, with
    # the other reads, and that is also the placement that works: the table's
    # END is different on a PC whose patch stack has run and on one where it
    # has not (chatbot-limits.patch writes rows there), while these lines are
    # the same in both.
    "calendar_read": ("yes", "local", "reads your calendar on this PC; changes nothing in it"),
    "email_read": ("yes", "local", "reads your mail on this PC through your own account; sends nothing and changes nothing"),
    "notes_search": ("yes", "local", "searches your notes on this PC; changes nothing in them"),
    "home_read": ("yes", "local", "asks the home devices you set up on your own network for their state; switches nothing"),
    "news_read": ("yes", "outbound", "fetches the news feeds you chose; a public read that changes nothing"),
    "page_read": ("yes", "outbound", "reads the one page you already named; that site sees this PC's address, and nothing changes"),
    "github_read": ("yes", "outbound", "reads public GitHub data; sends nothing of yours and changes nothing"),
    "docker_service_stop": ("yes", "local", "stops a service you started on this PC; starting it again is its own card"),
    # reading anything
    "web_research":        ("yes", "outbound", "a public query leaves the machine; nothing changes"),
    "read_calendar":       ("yes", "local", "reads the calendar; changes nothing in it"),
    "read_files_readonly": ("yes", "local", "opens the file; writes nothing back"),
    "read_joplin_note":    ("yes", "local", "opens the note; the vault is unchanged"),
    "read_logseq_page":    ("yes", "local", "opens the page; the graph is unchanged"),
    "browse_model_catalog":("yes", "outbound", "a fixed public query; downloads nothing"),

    # additive writes to things you own
    "create_logseq_page":     ("yes", "local", "delete it and it is gone"),
    # call recording (jarvis_call_notes.py, the owner's request of 2026-11-04;
    # docs/CALL-RECORDING.md and JARVIS-API section 186). ONE card per call,
    # before any of the phone's audio is kept. It CHANGES NOTHING on this PC and
    # nothing leaves it: the audio is written into this PC's own settings folder
    # (under <config dir>/call-recordings), transcribed here by the local model,
    # and the words go into ONE new note through the notes editor's own card.
    # The recording can be deleted again on this PC - POST
    # /api/call/recording/delete, behind its own delete_call_recording card - so
    # "yes", and "local" because not one byte is sent anywhere. Measured before
    # this row: the gate had no entry for the name, so `risk_for()` fell back to
    # _UNKNOWN_RISK and the card told the owner the action was "able to leave
    # this PC", which was false (the 2026-11-05 privacy audit, D8). The tier
    # stays "ask" in [autonomy.tiers] - the row does not loosen it.
    "record_call": ("yes", "local", "records one phone call's audio into this PC's own settings folder, turns it into words on this PC, and files it as one new note through the notes editor's own card; nothing is sent anywhere, and deleting the recording again is a card of its own on this PC"),
    # Deleting one recorded call (jarvis_call_notes.py's POST
    # /api/call/recording/delete, added 2026-11-05 by the privacy audit's D4).
    # "no": the audio, the transcript and the receipt are gone and there is no
    # Undo - the Obsidian note is a separate document and stays. "local": not
    # one byte is sent anywhere. Its route is PC-only and ALWAYS asks: it
    # refuses a verdict that was not an answered "ask" card, so a loosened
    # [autonomy] unknown_action_tier cannot turn a deletion card-free.
    "delete_call_recording": ("no", "local", "deletes one recorded call from this PC - its audio, its transcript and its receipt, which is also its row in the list of recordings; the Obsidian note it was filed into is a separate document and stays; nothing is sent anywhere, and it cannot be undone"),

    # the ones that are reversible in one step, on purpose
    "switch_model":  ("yes", "local", "rollback is one tap, which is why rollback is tier auto"),
    "rollback_model":("yes", "local", "this IS the undo for a switch, so it never waits"),
    "power_manage":  ("yes", "local", "waking it is one tap; quieting it is the safe direction"),

    # undoable, but it costs something real
    "edit_joplin_note":   ("hard", "local", "the previous text is gone unless you version that vault"),
    "edit_logseq_page":   ("hard", "local", "the previous text is gone unless you version that graph"),
    "change_own_config":  ("hard", "local", "revertible by editing back, if you know what it was"),
    "modify_own_code":    ("hard", "local", "revertible from a backup, not from here"),
    "download_model":     ("hard", "outbound", "deletable afterwards, but you have already paid for the bytes"),

    # no undo
    "edit_calendar_event":    ("no", "outbound", "attendees are notified the moment it changes"),
    "delete_calendar_event":  ("no", "outbound", "attendees are notified, and the invite is gone"),
    "delete_file":            ("no", "local", "not recoverable from here"),
    "delete_joplin_note":     ("no", "local", "not recoverable from here"),
    "delete_logseq_page":     ("no", "local", "not recoverable from here"),
    "spend_money":            ("no", "outbound", "money has left"),
    "post_to_external_service":("no", "outbound", "published; assume it is cached somewhere"),
    "open_public_tunnel":     ("no", "outbound", "exposes this machine; permanently forbidden"),
    # A shell or a mouse can do anything, including sending something. They
    # are classified by their worst case, not their usual one.
    "run_shell_on_host": ("no", "outbound", "a shell can do anything, including reach the network"),
    "control_computer":  ("no", "outbound", "driving the desktop can click send"),
    # Same worst-case reasoning as control_computer, for the paired phone
    # instead of this machine: tapping around in an arbitrary app can send a
    # message or complete a purchase just as easily as driving the desktop
    # can. "outbound" even though the commands stay on the local network to
    # your own device - the PHONE'S apps can still reach the outside world,
    # which is the thing being classified by its worst case.
    "control_phone":     ("no", "outbound", "tapping the phone can send a message or complete a purchase"),
    # A GitHub search that carries your token is not "nothing changes" the
    # way an anonymous one is - it identifies you to GitHub, even though it
    # writes nothing there. Kept separate from web_research (which defaults
    # to auto in jarvis-framework.toml) so authenticating is its own
    # decision rather than inheriting a tier set for anonymous search.
    "research_authenticated": ("yes", "outbound", "identifies you to GitHub via your token; nothing is written"),
    # plan.patch (jarvis_plan.py, "one card, several steps", the owner's
    # "build it now", 2026-09-28; feasibility audit I61). Classified by its
    # own worst case even though every risky or result-filled step inside
    # an approved plan still asks again on ITS OWN action's own risk entry
    # (this one only covers the safe steps that run without asking a
    # second time) - "outbound" because a step the model did not flag as
    # risky could still be wrong about that.
    "run_plan": ("no", "outbound", "runs every step of an approved plan the model did not flag as risky, at once; a risky or result-filled step always asks again on its own separate card first"),
    # phone-notifications.patch (jarvis_phone_notifications.py, the owner's
    # decision of 2026-09-26; built 2026-09-28). Lets the phone start
    # reading notifications from apps the OWNER chooses (an empty list by
    # default; banking apps are blocked on the phone). Nothing here reaches
    # this PC by itself - a captured notification is read into a chat only
    # when the owner explicitly attaches it, the same "shared text" door
    # every other outside-text source already uses. Turning it off again is
    # instant.
    "phone_notifications_read": ("yes", "local", "lets your phone start reading notifications from apps you choose (none, until you add one); banking apps are blocked on the phone; a notification only reaches Jarvis when you attach it to a chat yourself; turning it off again is instant"),
    # devices.patch (jarvis_devices.py, docs/PAIRING-DESIGN.md; the owner's
    # decisions of 2026-09-24 and 2026-09-28). Pairing a phone gives it a
    # key of its own; only the key's SHA-256 is kept on this PC, and the
    # device can be removed at any time (Settings, Devices), which cuts it
    # off at once - so "yes" and "local". Both cards are also in
    # jarvis_owner_check.PC_ONLY_ACTIONS: always checked (Windows Hello on this
    # PC, or the phone's signed fingerprint), whatever this line says.
    "pair_device": ("yes", "local", "gives the phone named on the card its own key to talk to Jarvis, after you check it shows the same four words; you can remove it any time in Settings, Devices, and that cuts it off at once"),
    # Bringing the old shared key back for other devices (a loosening):
    # retiring it again is instant, so "yes"; it only decides who may talk
    # to this PC, so "local".
    "unretire_shared_key": ("yes", "local", "lets any device that still has the old shared key reach Jarvis again, not only this PC; you can retire it again any time, and that is instant"),
    # Phase 2 (docs/PAIRING-DESIGN.md section 11): a paired phone's signing
    # key, so its risky approvals need a fresh fingerprint or PIN on the
    # phone. Removing the device drops it again, so "yes" and "local";
    # also PC only, always with Windows Hello (PC_ONLY_ACTIONS).
    "register_approval_key": ("yes", "local", "lets the phone named on the card approve risky actions with its own fingerprint or PIN, checked here on this PC; you can remove the device any time in Settings, Devices, and that drops the key again"),
    # apps-in-projects.patch (jarvis_apps.py, docs/APPS-IN-PROJECTS-DESIGN.md
    # section 2.2; the owner's answers of 2026-09-29). Adding a task's change
    # to an app's files: nothing leaves this PC ("local") and nothing is run,
    # but Jarvis has no Undo button for a merge yet - git keeps the old version,
    # and the merged files are the code a later step will build - so "no": this
    # card is RISKY (Windows Hello on the PC, the screen lock on the phone) and
    # heavy (a widget's Approve opens the full card). Not PC-only: the owner
    # reads the whole change first, on either device.
    "app_merge_change": ("no", "local", "adds the change shown on the card to your app's files, exactly as shown; nothing is run; the older version stays in the app's git history, but there is no Undo button for it yet"),
    # jarvis_android_builder.py (2026-10-30, the owner's question "can jarvis
    # build android apps? that i can sideload into my phone?"; docs/
    # APP-BUILDER-DESIGN.md milestones C, F and G; JARVIS-API section 166).
    # TWO actions, because they are two different risks and the owner is
    # entitled to say yes to one and no to the other:
    #   * app_build_android runs Gradle in one task's copy. A worktree is NOT a
    #     sandbox for programs (ARCHITECTURE.md section 11): the build runs
    #     other people's build code with the owner's own Windows permissions,
    #     and its FIRST run downloads the Gradle distribution and the Android
    #     Gradle plugin from the internet. So "no" - what a build script does is
    #     not something Jarvis can promise to take back - and "outbound", which
    #     is what a download is. Nothing of the owner's is uploaded: it is a GET
    #     with no body, and the card says exactly which hosts it reaches.
    #   * app_install_android changes what is on the owner's phone, through adb,
    #     and this module offers no uninstall. "no", and "local": the phone is
    #     the owner's own device on their own cable, so nothing reaches anyone
    #     else - but what it installs stays installed until they remove it.
    # Both are "ask" in the settings file and both refuse any other tier, so
    # this is a risky approval every time (Windows Hello on the PC, the screen
    # lock on the phone). Neither is PC-only as a CARD - the owner may approve
    # on the phone - but the ROUTES that raise them are: the SDK and the cable
    # are on this machine (jarvis_android_builder.handle_post, 403 pc_only).
    "app_build_android": ("no", "outbound", "runs Gradle on this PC in one task's own copy, and a first build downloads the Gradle distribution and the Android Gradle plugin from services.gradle.org, dl.google.com and repo.maven.apache.org - nothing of yours is sent, but build scripts are other people's code running with your own Windows permissions, and what they do cannot be taken back from here"),
    "app_install_android": ("no", "local", "installs the .apk this build made onto your phone over its cable, replacing the copy already there; nothing reaches anyone else, but Jarvis has no uninstall button, so it stays on the phone until you remove it yourself"),
    # note-capture.patch (jarvis_note_capture.py). All three stay on this PC:
    # the Logseq journal and the Obsidian daily note are files here, and
    # Joplin's service must be at 127.0.0.1 or the plan refuses. All only ADD
    # - an entry at the end of a day's page, or a new note - so each can be
    # undone by deleting what was added.
    # A note Jarvis wants to write in a chat turn shaped by outside text is
    # asked under write_notes_after_outside_text instead (jarvis_agent.py
    # NOTE_WRITES, the owner's decision of 2026-09-24): the same three
    # writes, so the same "stays on this PC".
    "write_notes_after_outside_text": ("yes", "local", "adds one entry to your notes on this PC (today's Logseq journal, today's Obsidian daily note, or a new Joplin note); nothing already there is changed; asked because Jarvis read outside text in this conversation, or your message was not typed"),
    "append_logseq_journal": ("yes", "local", "adds one entry to the end of today's Logseq journal on this PC; nothing already there is changed"),
    "create_joplin_note":    ("yes", "local", "creates one new note in Joplin on this PC; no existing note is changed"),
    "append_obsidian_daily": ("yes", "local", "adds one entry to the end of today's Obsidian daily note on this PC; nothing already there is changed"),
    # second-card.patch: "Browser control" (jarvis_second_card.BROWSER_ACTION).
    # Turning it on starts the same second Ollama on this PC AND lets Jarvis
    # offer its browser tool, which works real web pages on the internet -
    # so "outbound", not "local", and the notice interrupts. Each plan of
    # browser steps is still its own approval card.
    "second_card_browser_enable": ("yes", "outbound", "lets Jarvis offer its browser tool, which works real web pages on the internet; each plan of steps there is its own card; turning the switch off takes the tool away"),
    # second-card.patch (jarvis_second_card.py): "One bigger model on both
    # cards" (COMBINED_ACTION). A THIRD copy of Ollama on THIS PC, on
    # 127.0.0.1 only, able to see both graphics cards at once - never at the
    # same time as any switch here (it needs both cards to itself).
    "second_card_combined_enable": ("yes", "local", "starts a third copy of Ollama on this PC that only this PC can reach (127.0.0.1), able to see both graphics cards at once; it stops when the switch is turned off"),
    # second-card.patch (jarvis_second_card.py). Turning on a second-card
    # switch starts a second copy of Ollama on THIS PC, on 127.0.0.1 only,
    # sending nothing anywhere. It runs while ANY switch using it is on, and
    # stops when the last is off. Without this line the action would be read as
    # "unknown", and the notice would say it might leave the machine.
    "second_card_enable": ("yes", "local", "starts a second copy of Ollama on this PC that only this PC can reach (127.0.0.1); it keeps running while any second-card switch that uses it is on, and stops when the last one is turned off"),
    # second-card.patch (jarvis_second_card.py): "Everyday chat runs on",
    # the owner's decision of 2026-10-05. Pinning chat to ONE card sets two
    # settings for the owner's own Windows user (CUDA_VISIBLE_DEVICES to that
    # card's id, OLLAMA_VULKAN to 0), so the everyday Ollama uses that card
    # and cannot fall back to the other one. Its own action, not
    # second_card_enable: it names a SPECIFIC physical card, and it changes
    # where EVERY answer runs, not only the second card's own features.
    # Nothing leaves this PC and no file is written.
    "chat_card_pin": ("yes", "local", "changes which graphics card your everyday Ollama uses, by setting CUDA_VISIBLE_DEVICES and OLLAMA_VULKAN for your own Windows user; nothing leaves this PC and no file is written"),
    # second-card.patch (jarvis_second_card.py): moving one of the second
    # card's own features onto a THIRD graphics card, alongside the second
    # card's own lane - never instead of it. A fourth copy of Ollama on THIS
    # PC, on 127.0.0.1 only, pinned to that one card. Its own action (not
    # second_card_enable) because it names a SPECIFIC physical card, which
    # docs/GPU-SUPPORT-RESEARCH-2026-09-27.md section 1.3 says must always be
    # a real, named choice - never a default.
    "second_card_third_assign": ("yes", "local", "starts a fourth copy of Ollama on this PC that only this PC can reach (127.0.0.1), pinned to a third graphics card; it runs alongside the second card's own copy, and stops when the assignment is changed or the feature is turned off"),
    # wiki.patch (jarvis_wiki.py). Adding a document writes pages in
    # <vault>/Jarvis Wiki/ on this PC with a model on this PC (127.0.0.1).
    # A changed page's earlier copy is kept in Jarvis Wiki/.versions/;
    # index.md and log.md are appended to, with no copy. Without this line the
    # action would be read as "unknown", and the notice would say it might
    # leave the machine.
    "wiki_update": ("yes", "local", "writes pages in the Jarvis Wiki folder of your vault on this PC; the earlier copy of any page it changes is kept in .versions, and index.md and log.md are added to, with no copy kept"),
    # big-model.patch (jarvis_big_model.py). Turning on a big-model switch
    # lets Jarvis start colibri on THIS PC, only when a background job
    # needs it, listening on 127.0.0.1 only, and nothing is sent anywhere.
    # It stops once no job switch that uses it is on. Without this line
    # the action would be read as "unknown", and the notice would say it
    # might leave the machine.
    "big_model_enable": ("yes", "local", "lets Jarvis start colibri on this PC for background jobs, reachable from this PC only (127.0.0.1); it keeps running while any big-model job switch is on, and stops when the last one, or the main switch, is turned off"),
    # voices.patch (jarvis_voices.py). Adding a custom voice keeps a
    # recording on THIS PC, and switching Jarvis to one makes it speak in
    # that voice; nothing is sent anywhere, and switching back or deleting
    # the voice never asks. Without these lines the actions would be read as
    # "unknown", and the notice would say they might leave the machine.
    "custom_voice": ("yes", "local", "keeps a voice recording on this PC, or makes Jarvis speak in a voice kept there; nothing is sent anywhere, and switching back to the built-in voice or deleting the voice is immediate"),
    # The better voice: F5-TTS on the second graphics card, in its own
    # program that Jarvis talks to through pipes (no port), only while it
    # speaks in a custom voice; it stops when idle, in standby, and when
    # the switch is turned off.
    "better_voice_enable": ("yes", "local", "lets Jarvis start F5-TTS on the second graphics card on this PC when it speaks in a custom voice, reachable by no network; it stops after idle minutes, in standby, and when the switch is turned off"),
    # chat-history.patch (jarvis_chat_log.py). Turning chat history back on
    # keeps your chats with Jarvis, voice included, encrypted in a file on
    # THIS PC; nothing is sent anywhere, and turning it off never asks.
    # Without this line the action would be read as "unknown", and the
    # notice would say it might leave the machine.
    "history_enable": ("yes", "local", "keeps your chats with Jarvis, including what you say by voice, encrypted on this PC; nothing is sent anywhere, turning it off is immediate, and each kept conversation can be deleted"),
    # auto-learn.patch (jarvis_auto_learn.py). Automatic learning saves facts
    # about you from what you type or say, on THIS PC, without a card per
    # fact; every one can be forgotten, and turning it off never asks.
    "learning_auto_enable": ("yes", "local", "lets Jarvis save facts about you and your projects from what you type or say to it, without asking about each one; nothing is sent anywhere, every saved fact is listed with Forget, and turning it off is immediate"),
    "learning_sensitive_enable": ("yes", "local", "lets Jarvis also save facts about health, money and other people's private details without asking first; passwords, PINs, account and ID numbers, birthdays, phone numbers and email addresses still wait for your yes; nothing is sent anywhere, every saved fact is listed with Forget, and turning it off is immediate"),
    # hardware.patch (jarvis_hardware.py). Making a tuned model (jarvis-chat,
    # jarvis-long, jarvis-vision) for a preset: Ollama on THIS PC makes it
    # from a model already downloaded. Nothing is downloaded and nothing is
    # sent anywhere. Without this line the action would be read as
    # "unknown", and the notice would say it might leave the machine.
    "models_create": ("yes", "local", "makes a tuned copy of a model you already downloaded, with Ollama on this PC; nothing is downloaded or sent anywhere, and jarvis-primary is not changed"),
    # web-search.patch (jarvis_search.py, jarvis_agent.py). One web search,
    # asked about because private things could slip into its words (or the
    # owner chose "Ask before every web search"): the words shown on the card
    # go to the search the owner chose - SearXNG on this PC, which asks other
    # engines, DuckDuckGo, Exa, Tavily or Brave. Outbound, so the notice is heavy.
    "search_the_web": ("yes", "outbound", "sends the search words shown on the card to the web search you chose; what comes back is read as outside text, and nothing else of yours is sent"),
    # Turning "Ask before every web search" off: a setting on this PC. It
    # sends nothing; searches straight from the owner's own question then run
    # without a card again.
    "stop_asking_before_every_web_search": ("yes", "local", "stops asking before every web search - a search straight from your own question runs without a card again, and a search after Jarvis has read email, files, notes or other outside text, one whose words repeat a saved fact, and one after a sensitive saved fact was used still ask; nothing is sent by this change"),
    # email-send.patch (jarvis_email_send.py, jarvis_agent.py; the owner's
    # decision of 2026-09-25). ONE email, from the owner's own account, to
    # exactly the people on the card - who, the subject and every word are
    # on the card, never here: this line is what a lock screen may show.
    # It leaves the machine and cannot be taken back, so the notice is heavy.
    "send_email": ("no", "outbound", "sends the email shown on the card from your own account, to exactly the people it lists; once sent it cannot be taken back"),
    # draft-email.patch (jarvis_email_draft.py, jarvis_agent.py; the owner's
    # decision of 2026-09-27). ONE draft, saved to the owner's own Drafts
    # folder by IMAP APPEND only - never sent, and the owner can change or
    # delete it themselves afterward, so it is reversible; it still leaves
    # the machine, to the owner's own mail server, so the notice is heavy.
    "draft_email": ("yes", "outbound", "saves the draft shown on the card to your own Drafts folder; nothing is sent, and you can change or delete the draft yourself afterward"),
    # schedule.patch (jarvis_schedule.py). Setting up something that repeats
    # (a morning briefing or a "tell me when" - since 2026-09-26 a plain
    # repeating reminder, alarm or standby schedule has no card, asks-first.
    # patch). Setting it up sends nothing, but each run then reads the owner's
    # OWN calendar, mail server or Home Assistant, or one web page they named
    # (a page watch), through that read's own gate action; deleting is immediate.
    "schedule_repeat": ("yes", "local", "sets up a morning briefing, which reads your calendar and email if they are set up, or a \"tell me when\", which looks at your own mail server or Home Assistant, or at one web page you named, each time; the card says exactly what each run reads, what it finds goes only to your own apps, and deleting it is immediate"),
    # asks-first.patch (jarvis_asks_first.py, the owner's decision of
    # 2026-09-26). Loosening one line of [autonomy.tiers] from the desktop's
    # "What asks first" page, from a short safe list: it changes one line of
    # the settings file on this PC and sends nothing. Making it ask again is
    # instant, from either app. jarvis_owner_check.PC_ONLY_ACTIONS makes its
    # approval need Windows Hello on this PC whatever this line says.
    "loosen_what_asks_first": ("yes", "local", "lets one action from a short list - reading your own calendar, email, notes or home status, or adding to your notes - go ahead without asking you first, by changing one line of your settings file on this PC; making it ask again is instant"),
    # watch-notifications.patch (jarvis_watch_notify.py, the owner's decision
    # of 2026-09-25; reconfirmed 2026-09-27, Q17). Lets the phone's own,
    # already-built-in notification bridging copy Jarvis's notifications to a
    # paired smartwatch too - not a Jarvis watch app, and nothing about it
    # reaches this PC. Turning it off again is instant.
    "watch_notifications_enable": ("yes", "local", "lets your phone's own notification bridging copy Jarvis's notifications to a paired smartwatch too, instead of keeping them on the phone only; nothing about this reaches this PC, and turning it off again is instant"),
    # tools-enable.patch (jarvis_asks_first.py, the owner's answer of
    # 2026-09-27; made RISKY by the owner's ruling of 2026-11-10). A DIFFERENT
    # thing from loosen_what_asks_first, above: this offers ONE named tool -
    # the one on its own card - to the AI model at all, by changing one line of
    # [tools].enabled on this PC, and sends nothing. It is a RISKY card on
    # purpose: the switch can be turned back off at once, but while it was on
    # the model may already have used that ability in a chat, and that use
    # cannot be taken back. So on the PC it asks Windows Hello, and on the phone
    # it needs that phone's own signed approval (the owner's 2026-11-10 ruling:
    # "let the phone approve tool switches too") - a phone with no approval key
    # is refused with "no_approval_key" so it can offer to turn signing on.
    # Turning it back off is instant, from either app, no card.
    "enable_reading_tool": ("no", "local", "offers ONE ability to the AI model at all - the tool named on its own card - by writing that one line into [tools].enabled in your settings file on this PC; it sends nothing, it is separate from whether that ability asks you first, and the switch can be turned back off at once - but while it was on the model may already have used that ability, and that use cannot be taken back"),
    # backup.patch (jarvis_backup.py, the owner's decision of 2026-09-27).
    # Replaces memory, chat history, settings and notes with an older
    # backup, and puts the chat-history key back in Windows Credential
    # Manager. Reversible: Jarvis backs up your CURRENT data first, with a
    # fresh recovery code shown once, so this restore can itself be undone.
    # jarvis_owner_check.PC_ONLY_ACTIONS makes its approval need Windows
    # Hello on this PC whatever this line says.
    "restore_backup": ("yes", "local", "replaces your memory, chat history, settings and notes with an older backup, and puts back the key that unlocks your kept chat history; Jarvis backs up your CURRENT data first, with a fresh recovery code, so this restore can itself be undone"),
    # chatbot.patch (jarvis_chatbot.py and jarvis_chatbot_gemini.py, the
    # owner's decisions of 2026-09-27 and 2026-09-28). ONE card per
    # conversation with an AI chatbot website (Gemini first): the goal, word
    # for word, then Jarvis's own follow-up questions, typed into a browser
    # window the owner can see, within the messages and minutes on the card.
    # It leaves this PC and what is sent cannot be taken back, so "no" and
    # "outbound": a risky approval (Windows Hello on the PC, a screen lock
    # on the phone). It was already treated as risky before this line, as
    # an action the gate had not classified; this line gives it its words.
    "chatbot_session": ("no", "outbound", "holds a conversation with an AI chatbot website for you - Gemini first - sending the goal you approved word for word and then its own follow-up questions, typed into a browser window you can see, within the messages and minutes on the card; nothing private is sent, and what is sent cannot be taken back"),
    # forget-range.patch (jarvis_forget_range.py, the owner's decision of
    # 2026-09-28, "Forget a time frame"). ONE card listing every fact and
    # every chat from the days the owner chose, each one they left ticked:
    # the facts are forgotten (retired, as Forget does) and the chats
    # deleted from this PC. Nothing is sent anywhere, so "local". Undo puts
    # everything back for 10 minutes; after that the chats are gone for
    # good, so "no": a risky approval (Windows Hello on the PC, a screen
    # lock on the phone). Without this line the action would be read as
    # "unknown", and the notice would say it might leave the machine.
    "memory_forget_range": ("no", "local", "forgets the facts and deletes the chats listed on the card, on this PC; nothing is sent anywhere; for 10 minutes one tap on Undo puts them all back, and after that the chats are gone for good and the facts stay forgotten"),
    # support-chat.patch (jarvis_support.py and jarvis_support_widget.py,
    # the owner's decisions of 2026-09-28, "Customer-support chats"). ONE
    # card per support chat: Jarvis chats with a company's customer support
    # in the owner's name, on the owner's REAL account, in a browser window
    # the owner can see, giving only the details listed on the card. And
    # ONE card per offer (a refund, a credit, a cancellation, a change):
    # nothing is accepted without it, and what is accepted binds the owner.
    # Both leave this PC and cannot be taken back, so "no" and "outbound":
    # risky approvals (Windows Hello on the PC, a screen lock on the phone).
    # They were already treated as risky before these lines, as actions the
    # gate had not classified; these lines give them their words.
    "support_chat": ("no", "outbound", "chats with a company's customer support for you, in your name, on your own account there, in a browser window you can see - giving only the details listed on the card; every offer gets its own card, identity checks and \"are you a bot?\" are handed to you, and what is sent cannot be taken back"),
    "support_offer": ("no", "outbound", "accepts the offer shown on the card, in your name, by sending exactly the reply shown; what you agree to binds you, like any message you send yourself, and cannot be taken back"),
    # inbox-tidy.patch (jarvis_inbox_tidy.py, jarvis_agent.py; the owner's
    # decision of 2026-09-28, "inbox tidy by voice"). ONE card listing every
    # email that will be archived, starred, marked as read or moved to Trash
    # in the owner's own mailbox - the senders and subjects are on the card,
    # never here: this line is what a lock screen may show. It changes the
    # mailbox on the mail provider's server, so "outbound" (a risky approval:
    # Windows Hello on the PC, a screen lock on the phone) - but nothing is
    # deleted for good and one tap on Undo puts it all back for 10 minutes.
    "tidy_inbox": ("yes", "outbound", "archives, stars, marks as read or moves to Trash exactly the emails listed on the card, in your own mailbox on your mail provider's server; nothing is deleted for good, and for 10 minutes one tap on Undo puts every one back"),
    # screen-picture.patch (jarvis_screen_picture.py, the owner's decision of
    # 2026-09-29: "add it as a feature that can be enabled or disabled"). ONE
    # card to let "Look at this" and "Watch with me" also look at the PICTURE
    # of the screen, slowly, with a small model that runs on the processor
    # (never the graphics card; a running Pictures card lane goes first, 2026-09-30) in its own copy of Ollama that only this PC can
    # reach. The picture is blacked out for secrets first and is never saved;
    # nothing leaves this PC; the model itself is downloaded by the owner's own
    # pasted line, never by this card. Turning it off again is instant.
    "screen_picture_enable": ("yes", "local", "lets \"Look at this\" and \"Watch with me\" also look at the picture of your screen, slowly, using a small model in a separate copy of Ollama that runs on this PC's processor - or, when you have turned on Pictures on an extra graphics card and it is running, that card's picture model is used instead - and only this PC can reach (127.0.0.1); secrets in the picture are blacked out first, nothing is saved or sent anywhere, the model is downloaded by you, not by this card, and turning it off again is instant"),
    # browser-engine.patch (jarvis_browser_engine.py, jarvis_obscura.py; the
    # owner's decision of 2026-09-29). ONE card to let Jarvis choose a
    # headless browser - Obscura, a program with no window, started by Jarvis
    # on this PC and driven over standard input and output (no port) - for
    # plain web reading, instead of the visible browser. A new program and a
    # new way onto the web, so "outbound" (a risky approval): the pages are on
    # the internet, and every page, click and box it fills is still its own
    # plan card first. Stealth is on. Turning it off is instant and stops it.
    "obscura_enable": ("yes", "outbound", "lets Jarvis choose a browser with no window (Obscura, a program on this PC that Jarvis starts and stops) for plain web reading; the pages are on the internet and it looks like an ordinary Chrome, but every page, click and box it fills is still its own card first, it never types a password or solves a captcha and stops at a captcha or sign-in page it recognises, it cannot open your own network, and turning it off is instant"),
    # form-review.patch (jarvis_form_review.py, jarvis_agent.py; the owner's
    # decision of 2026-09-30: "fill out forms and book appointments for me
    # ... send me a screenshot of all the details it filled in for me to
    # check and approve"). The SECOND card of a browser plan that ends in a
    # form-sending click: Jarvis has filled the form and stopped; this card
    # shows the site, every word typed and a picture of the page exactly as
    # it looks. What is typed goes to the site named on the card, and once
    # sent it cannot be taken back, so a risky approval.
    "browser_form_submit": ("no", "outbound", "sends the form you were shown to the website named on the card, with every word typed into it; Jarvis clicks only after you approve this card and only if the page is still exactly as it looked in the picture, and once sent it cannot be taken back; the picture goes to your own devices only and is not saved"),
    # web-search-switch.patch (jarvis_search.py; the settings audit of 2026-09-30).
    # Web search ships ON. The owner may switch it off at any time (instant, no
    # card); turning it back ON is this one card. The change itself sends nothing:
    # a search still follows every rule it had (its own card when private things
    # could slip in, never a password or key), so this is a setting on this PC.
    "web_search_enable": ("yes", "local", "lets Jarvis search the web again, with the search you chose; the change itself sends nothing, every search keeps the rules it already had, and you can turn web search off again at any time, at once"),
    # topics.patch (jarvis_topics.py, JARVIS-API section 107; the owner's decision of
    # 2026-09-30). ONE card when a private topic (Health, Money, or one the owner marked
    # private) is turned back on for learning or for answers, when its private mark is
    # cleared, when a batch of its facts is moved out to a looser topic, or when any
    # loosening is asked from outside text. It only changes which saved facts Jarvis may
    # learn about or use; nothing is sent anywhere. Turning a topic OFF is instant.
    "topic_loosen": ("yes", "local", "lets Jarvis learn about or use a private topic again (health, money, or one you marked private), or move its facts to a more open topic; the facts stay on this PC, sensitive ones are still kept on screen and never read aloud, and new sensitive ones still wait for your yes; switching a topic off again is instant"),
    # referee.patch (jarvis_referee.py, JARVIS-API section 108; the owner's decision of
    # 2026-09-30). ONE card per goal step whose benchmark number reached its target: "This
    # looks done - tick it?", with the numbers on it. Yes ticks that one step, exactly as the
    # owner's own tick would (and it can be unticked at once); the model never writes a tick and
    # no test is run. Nothing leaves this PC. At most a few cards a day.
    "referee_tick": ("yes", "local", "ticks one step of one of your goals whose number reached its target, exactly as if you had ticked it yourself; you can untick it at once, and it never runs a test or ticks anything on its own"),
    # tag-suggest.patch (jarvis_tag_suggest.py, JARVIS-API section 104; the owner's decision of
    # 2026-09-30). Two cards, both on this PC only: one to let the local model read a few old
    # chats at night (never ones that read email or web pages, difficult moments, or Live,
    # support and AI-chat records), and one per suggested tag, which files ONE chat under a tag
    # that already exists when you tap Approve. Turning it off is instant; the tag can be moved
    # or removed at once, and no chat words are kept or logged.
    "chat_tags_suggest_on": ("yes", "local", "lets Jarvis's model on this PC read the first few messages you wrote in a few old chats each night to suggest a tag; it never reads chats that read email or web pages, difficult moments, or Live, support and AI-chat records, it can only pick a tag you already made, nothing is filed without your Approve, and turning it off is instant"),
    "chat_tag_suggest": ("yes", "local", "files one chat under a tag you already made, exactly as if you had filed it yourself; you can move or remove the tag at once, and nothing else about the chat changes"),
    # youtube.patch (jarvis_youtube.py, JARVIS-API section 112; the owner's
    # decision of 2026-09-30, docs/STUDY-FROM-TEXT-DESIGN.md section 5). ONE
    # card per YouTube link: the exact link is on the card, which says this
    # breaks YouTube's terms and may be blocked. Your PC contacts YouTube and
    # the link tells it which video you are studying - a named way out of the
    # PC (ARCHITECTURE section 4) that cannot be taken back, so "no" and
    # "outbound": a risky approval (Windows Hello on the PC, a screen lock on
    # the phone). Only the caption text comes back, never video or sound.
    "youtube_captions_read": ("no", "outbound", "makes this PC contact YouTube to fetch the caption text of the one video named on the card, for a quiz; this breaks YouTube's terms and YouTube may block it, only the caption text comes back (never the video or its sound), the link tells YouTube which video you are studying, and it cannot be taken back"),
    # quiz-cloud.patch (jarvis_quiz_cloud.py, JARVIS-API section 113; the owner's
    # decision of 2026-09-30, docs/STUDY-FROM-TEXT-DESIGN.md section 7). ONE card per
    # "grade this better" request: it shows the whole message word for word (the
    # quiz's questions, your answers and the passages) and the service that would
    # get it. Your study words leave this PC for that one quiz - a named way out
    # (ARCHITECTURE section 4) that cannot be taken back, so "no" and "outbound": a
    # risky approval (Windows Hello on the PC, a screen lock on the phone).
    "quiz_cloud_grade": ("no", "outbound", "sends the questions, your answers and the passages of one quiz, word for word as the card shows them, to the cloud AI service named on the card to be marked; it bends the rule that your study words stay on this PC for that one quiz only, it costs a little on your account, and it cannot be taken back"),
    # gate-raise-rows.patch (the two raise actions of 2026-10-08, each named
    # by its own module: jarvis_limits.RAISE_ACTION and
    # jarvis_arbiter.RAISE_ACTION). Both had a tier line and NO row here, so
    # risk_for() fell back to _UNKNOWN_RISK and the card said "not
    # classified, so treated as irreversible and outbound" - untrue of both:
    # neither sends anything anywhere, and each writes ONE number into the
    # owner's own settings file. Raising either is the direction that LOOSENS
    # (undo history kept longer, a model let read what the owner saves, or
    # more spoken interruptions a day), and a raise takes effect at once, so
    # "no": what it allowed may already have happened by the time the owner
    # lowers it again - which is instant and asks nothing. By that "no"
    # alone the card is a risky approval (Windows Hello on the PC, a screen
    # lock on the phone).
    "raise_a_limit": ("no", "local", "lets Jarvis keep your Undo history longer, or lets a model read what you save to find the people and things in it; the new number is written into your own settings file and takes effect at once, nothing is sent anywhere, and lowering it again is instant - but what the raise allowed may already have happened by then"),
    "raise_attention_budget": ("no", "local", "lets Jarvis speak up more times a day than your budget allows; the new number is written into your own settings file and takes effect at once, nothing is sent anywhere, and lowering it again is instant - but an interruption the raise allowed may already have happened by then"),
    # readpage.patch (jarvis_readpage.py, JARVIS-API section 115; the owner's
    # request of 2026-10-05: "post a webpage into jarvis and it can read the
    # content out loud"). ONE card per address the owner hands over, showing
    # it in full, raised BEFORE any fetch. Your PC contacts that one website
    # and the site sees this PC's address - a named way out of the PC
    # (ARCHITECTURE section 4) that cannot be taken back, so "no" and
    # "outbound": a risky approval (Windows Hello on the PC, a screen lock on
    # the phone). Only that one page's words come back, never a link on it.
    "read_web_page": ("no", "outbound", "makes this PC fetch the one web page named on the card, so it can read its words out loud to you; that website will see this PC's address and the request cannot be taken back, only that one page is fetched (never a link on it), and its words are outside text - never learned, never acted on"),
}

#: What the card says when the gate has NO row for the action. Gemini's ruling
#: of 2026-10-30 asks for it in plain words, and these are they: the action is
#: given the worst case this gate has - it cannot be undone, and it can leave
#: this PC - and the owner may still say yes, with the human check every risky
#: card already needs. ONE sentence, used by `risk_for` and `notice_for`, so
#: the card's warning line and its body cannot drift apart.
UNCLASSIFIED_WARNING = ("Unclassified action - treated as permanent and able "
                        "to leave this PC")

_UNKNOWN_RISK = ("no", "outbound", UNCLASSIFIED_WARNING)


def risk_for(action: str) -> dict:
    """What happens if this approval is answered wrongly.

    swipe_ok is the only field a client should branch on for gesture
    decisions. The rest is there so a UI can EXPLAIN the decision rather than
    just enforce it - a card that says "no undo: there is no unsend" teaches
    the rule, and a card that silently refuses a swipe does not.

    `classified` is False when the table above has no row for `action`. Since
    Gemini's ruling of 2026-10-30 that is not a refusal: the action is given
    the worst case the table has (reversible "no", reach "outbound", so no
    swipe), its `why` is UNCLASSIFIED_WARNING - the plain warning line every
    card shows - and the owner may still approve it, through the same human
    check (Windows Hello on this PC, the phone's own lock) every risky card
    needs. `check()` is the other half: it forces such an action to tier
    "ask", so it can never run unattended.
    """
    rev, reach, why = _RISK.get(action or "", _UNKNOWN_RISK)
    return {
        "reversible": rev,
        "reach": reach,
        "swipe_ok": rev == "yes" and reach == "local",
        "why": why,
        "classified": (action or "") in _RISK,
    }


def notice_for(item: dict) -> dict:
    """What a notification is allowed to say about a waiting approval.

    THE WHOLE POINT: this reads `action` and whether `raised` is set. It does
    NOT read `detail`, `prompt`, or anything inside `raised`. Every word it
    returns comes from _RISK and from the action name - tables in this file,
    written by us. **It is therefore safe by construction on a lock screen**,
    not safe by a reviewer having remembered to redact something.

    That distinction is the reason this function exists rather than a caller
    assembling a string. Three separate leaks have been found in this project
    where the rule was stated in one place and not enforced at the next: the
    audit log honoured _redact while the ntfy push sent the same dict verbatim;
    the SSE event carried the whole approval row; the doorbell's denylist
    shipped `raised` - the field that quotes hostile text - once it was added.
    A function that never touches the payload cannot join that list.

    The owner asked for the summary on the phone as well as the desktop,
    having been told the phone shows it on a lock screen. That is their call
    and it is answered here - but `raised.quote` is not "the summary". It is
    text an attacker wrote to make a reader hurry, and putting it on a lock
    screen defeats the feature it belongs to, whose entire purpose is to slow
    the reader down inside the app where it appears in quotation marks next to
    its source. `raised` travels as a BOOLEAN. See docs/ARCHITECTURE.md.

    THE ONE CARD THAT NAMES ITS SUBJECT (owner's ruling, 2026-11-10). The
    tool-enable card's subject is chosen at runtime, not by the action name, so
    a generic "offer a tool to the AI model" left the owner unable to tell WHICH
    tool he was approving on the phone. For `enable_reading_tool` (and only
    that action) this function reads `detail.setting`, and only after checking
    it is a plain tool id (`^[a-z][a-z0-9_]{0,63}$`) and mapping it through
    `jarvis_reach.TOOL_NAMES`, this project's own labels. Every other row still
    reads nothing but `action`; a malformed row falls back to the generic title,
    so no payload text can reach a lock screen through here.

    Returns:
        title    one line: what Jarvis wants to do
        body     why it matters, and that nothing has happened yet
        weight   "heavy" | "normal" - whether to interrupt or wait to be found
        deny_ok  whether refusing WITHOUT reading the detail is safe (it is)
    """
    action = str(item.get("action") or "an action")
    r = risk_for(action)
    raised = bool(item.get("raised"))

    # The tool a tool-enable card is about, or "" - see "THE ONE CARD THAT
    # NAMES ITS SUBJECT" above. Strictly validated: a plain tool id, mapped
    # through our own table, never the row's own words.
    tool_name = ""
    if action == "enable_reading_tool":
        try:
            import json as _json
            import re as _re
            _detail = item.get("detail")
            if isinstance(_detail, str) and _detail.strip().startswith("{"):
                _detail = _json.loads(_detail)
            _setting = str((_detail or {}).get("setting") or "").strip() \
                if isinstance(_detail, dict) else ""
            if _re.match(r"^[a-z][a-z0-9_]{0,63}$", _setting):
                try:
                    import jarvis_reach as _reach
                    tool_name = str((getattr(_reach, "TOOL_NAMES", {}) or {})
                                    .get(_setting) or "")
                except Exception:
                    tool_name = ""
                if not tool_name:
                    tool_name = _setting.replace("_", " ")
                tool_name = " ".join(tool_name.split())[:80]
        except Exception:
            tool_name = ""

    # The title from jarvis_card_words.TITLES: a plain phrase for every action
    # the gate knows ("Jarvis wants to switch to a different AI model"). It
    # used to be the identifier with its underscores taken out, on the theory
    # that the names were written to be read - and it read "Jarvis wants to
    # learning enable" (creativity audit, 2026-09-25). The table is ours and
    # reads only the action NAME, so the notice stays safe by construction;
    # backend/test_card_words.py keeps it in step with _RISK. Without the
    # module (an older copy), the name is still quoted as a name, never
    # dropped into a sentence it cannot finish.
    try:
        import jarvis_card_words
        title = jarvis_card_words.title_for(item.get("action"))
    except Exception:
        _words = " ".join("".join(c if c.isascii() and c.isalnum() else " "
                                  for c in str(item.get("action") or "")).split())[:60].strip()
        title = (f'Atlas wants your OK for "{_words}"' if _words
                 else "Atlas is asking for your approval")
    if tool_name:
        title = f'Atlas wants to offer "{tool_name}" to the AI model'

    # Heavy means "interrupt them". Any one of three things earns it: it cannot
    # be undone, it leaves the machine, or outside text pushed the tier up.
    # Deliberately not a score - three named reasons a person can argue with
    # beat a number nobody can.
    heavy = (r["reversible"] == "no") or (r["reach"] != "local") or raised

    bits = [r["why"]]
    if tool_name:
        bits.insert(0, f'this offers ONE ability to the AI model, named here: "{tool_name}"')
    if not r["classified"]:
        # The warning line above is the headline; this says WHY the worst case
        # was chosen, in the plainest words there are. Both are this file's own
        # strings, so the notice is still safe by construction on a lock screen
        # (see the docstring above): nothing here reads the payload.
        bits.append("nobody has written down what it does, so it is given the "
                    "worst case")
    if raised:
        # Said, never quoted. That something tried to rush you is the fact that
        # changes your decision; its actual words are not needed to convey it,
        # and are the one thing that must not travel.
        bits.append("something in the text it read tried to hurry you, so this "
                    "was raised for a closer look")
    bits.append("nothing has happened yet")

    return {
        "title": title,
        "body": ". ".join(b.strip(". ") for b in bits if b).strip() + ".",
        "weight": "heavy" if heavy else "normal",
        # Refusing something you have not read costs you a retry. Approving
        # something you have not read is the failure this whole module exists
        # to prevent. The two are not symmetric and the clients are told so
        # here rather than each deciding for itself.
        "deny_ok": True,
        "approve_ok": False,
    }


# --------------------------------------------------------------------------
#   What a card shows: hidden bytes, and what it costs
# --------------------------------------------------------------------------
#
# Two fields added to every row `pending()` serves, for the 2026-11-06 ruling
# (PR 2, Hermes borrows #1 and #7). Both are built HERE, in the one function
# that turns a database row into the row both apps draw, for the same reason
# `notice` is: the desktop and the phone cannot then word the same warning two
# different ways, and there is one place to audit how much of the payload a
# client is told.
#
# HIDDEN BYTES. A card's text can quote a name from a file, an email, a web
# page or a `.zip` - text the owner did not write. Unicode's zero-width and
# bidirectional controls are invisible on screen and can make a sentence read
# one way while a search or a model reads another (the "Trojan Source" class:
# `U+202E` reverses the run after it). The detector below is DETERMINISTIC: it
# names the code point and where it is, and it never rewrites the card. What
# the card SAYS is unchanged - a bad character is reported, not deleted, so the
# owner can still see the exact request. The apps draw one warning pill.
HIDDEN_RANGES = (
    # (first, last, kind) - the ranges Unicode says a plain sentence has no use
    # for. Zero-width: a character with no width at all (a word-joiner is the
    # only one people write on purpose, and not in a command or a filename).
    (0x200B, 0x200F, "zero-width"),
    # Bidirectional controls: these reorder what is around them. The classic
    # attack is `U+202E` (right-to-left override) hiding a file's real suffix.
    (0x202A, 0x202E, "bidi"),
    (0x2066, 0x2069, "bidi"),
)
#: A run of at least this many plain spaces is padding: no sentence needs 20,
#: and a run that long is how a `ls`-style listing is made to hide one entry.
PADDING_MIN = 20
#: At most this many entries go on one card. A hostile line can hold thousands;
#: the count of the rest travels as `hidden_bytes_more`, so nothing is hidden
#: by the cap - it is counted.
MAX_HIDDEN_ROWS = 12
#: What each kind is called in the pill. "hidden byte" is the owner's own
#: phrase (the 2026-11-06 ruling); padding gets its own, plainer one.
HIDDEN_LABEL = "hidden byte"


def _hidden_kind(cp: int) -> str:
    """The kind of hidden character `cp` is ("" for an ordinary one)."""
    for first, last, kind in HIDDEN_RANGES:
        if first <= cp <= last:
            return kind
    # C0 and C1 controls, except the three whitespace controls a real file can
    # carry: a card's text with a literal NUL, BEL or ESC in it is not text a
    # person wrote, and an ESC can start a terminal escape sequence.
    if cp in (0x09, 0x0A, 0x0D):
        return ""
    if cp < 0x20 or 0x7F <= cp <= 0x9F:
        return "control"
    return ""


def hidden_bytes(text: Any) -> list:
    """Every hidden byte and every padding run in `text`, in order.

    Each entry is `{"codepoint", "position", "label", "kind", "count"}`:
      codepoint  "U+202E" ("" for a padding run, which has no code point)
      position   the index of the FIRST character of the run, in `text`
      label      exactly what the pill says: "[hidden byte: U+202E]" or
                 "[whitespace padding: 20 spaces]"
      kind       "zero-width" | "bidi" | "control" | "padding"
      count      how many characters the run is (1 for a lone one)

    A clean sentence returns []. An em dash, a curly quote and a newline are
    ordinary text and are never reported. Pure: it reads its argument only.
    """
    s = str(text or "")
    out: list = []
    i, n = 0, len(s)
    while i < n:
        cp = ord(s[i])
        kind = _hidden_kind(cp)
        if kind:
            j = i + 1
            while j < n and _hidden_kind(ord(s[j])) == kind:
                j += 1
            out.append({"codepoint": f"U+{cp:04X}", "position": i,
                        "label": f"[{HIDDEN_LABEL}: U+{cp:04X}]",
                        "kind": kind, "count": j - i})
            i = j
            continue
        if s[i] == " ":
            j = i + 1
            while j < n and s[j] == " ":
                j += 1
            run = j - i
            if run >= PADDING_MIN:
                out.append({"codepoint": "", "position": i,
                            "label": f"[whitespace padding: {run} spaces]",
                            "kind": "padding", "count": run})
            i = j
            continue
        i += 1
    return out


def _detail_dict(value: Any) -> dict:
    """A row's `detail` as a dict. It is stored as JSON text; anything else is
    an empty dict rather than an exception on the read path."""
    if isinstance(value, dict):
        return value
    try:
        got = json.loads(value or "{}")
    except (TypeError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def card_text(detail: Any, prompt: Any) -> str:
    """The text a card SHOWS: `detail.text` when the raiser put one there -
    the same choice the desktop's `apprDescribe` makes - else the `prompt`."""
    text = _detail_dict(detail).get("text")
    if isinstance(text, str) and text.strip():
        return text
    return str(prompt or "")


def pending_text(request_id: str) -> str:
    """The text the waiting card `request_id` shows, or "".

    Read-only and raised by nothing: it is here so a deny that carries a note
    can tell "the owner typed something of their own" from "the note is just
    the card echoed back", which must never be stored as if it were words the
    owner wrote.
    """
    _init()
    with closing(_connect()) as c:
        row = c.execute("SELECT detail,prompt FROM approvals WHERE id=? AND"
                        " state='pending'", (str(request_id or "")[:64],)).fetchone()
    if row is None:
        return ""
    return card_text(row["detail"], row["prompt"])


#: The gate actions whose card can spend money on a paid cloud service, so its
#: payload carries what it costs. `change_own_config` is deliberately NOT here:
#: it is every settings card in the program, and one of them (the standing
#: cloud-escalation switch) spends money while the rest do not. A raiser that
#: knows its card can spend marks it, with `detail["costs_money"] = "cloud"`
#: (jarvis_presets.cloud_escalate), and this reads that mark.
CLOUD_MONEY_ACTIONS = frozenset({"raise_a_limit", "quiz_cloud_grade"})
COSTS_MONEY_KEY = "costs_money"
#: What one cloud answer is assumed to be when this month's own ledger has no
#: measured average yet. NOT a guess at a price: the price comes from the model
#: price table (jarvis_chatbot_api.DEFAULT_PRICES, or the owner's correction).
#: 2048 is what the repo has actually measured a cloud answer spending - the
#: 2026-10-14 field test ran four escalated turns and every one came back
#: `finish_reason: "length"` having spent 2048 of 2048 completion tokens
#: (jarvis_chatbot_api.py:707-731, and $0.0099 for the four). So this is the
#: measured answer length of the one lane that has been measured, priced by the
#: table - never a headline number invented here.
TYPICAL_ANSWER_TOKENS = 2048


def _money_rows(action: str, detail: dict) -> bool:
    """True only for a card that can spend money on a paid cloud service."""
    if str(detail.get(COSTS_MONEY_KEY) or "").strip().lower() == "cloud":
        return True
    return str(action or "") in CLOUD_MONEY_ACTIONS


def cloud_cost(action: str, detail: Any) -> Optional[dict]:
    """{"estimate_usd", "monthly_usd", "cap_usd"} for a card that can spend
    money, or {"why": <plain words>} when the honest answer is "cannot say".

    The three numbers are all real, and all read from where they already live:
      monthly_usd  this month's own count from the money file the limit is
                   enforced against (jarvis_chatbot_api.spent_of)
      cap_usd      the monthly limit the owner set for that service
      estimate_usd one answer, from this month's OWN average (spent / requests)
                   when there is one - a measurement - and otherwise the model
                   price table applied to TYPICAL_ANSWER_TOKENS, which the
                   comment above says where it comes from.
    None for every card that cannot spend money, so an ordinary card never
    carries a field it has no use for. Never raises: a card whose money file is
    unreadable still reaches the owner, saying why the line is missing. That is
    the fail-honest direction - an estimate from a ledger nobody can read would
    be a made-up number on a spending decision.
    """
    d = _detail_dict(detail)
    if not _money_rows(action, d):
        return None
    try:
        import jarvis_chatbot_api as api
    except Exception:
        return {"why": "the cloud price list is not beside this file, so the cost "
                        "of this card cannot be worked out"}
    # Which service. The card that raises a cloud money card names it in its
    # own detail (`service`); a card that does not is asking about the cloud
    # service this PC has chosen.
    pid = ""
    try:
        short = str(d.get("service") or "").strip().lower()
        pid = (api.BY_SHORT.get(short) or "") if short else ""
        if not pid:
            chosen = str(d.get("pid") or "").strip()
            if chosen in api.PRESETS:
                pid = chosen
            else:
                import jarvis_presets
                named = str(jarvis_presets.cloud_chosen() or "").strip()
                pid = (named if named in api.PRESETS
                       else api.BY_SHORT.get(named.lower(), ""))
    except Exception:
        pid = ""
    if not pid:
        return {"why": "no cloud service has been chosen on this PC, so there is no "
                        "price or ledger to show"}
    try:
        data = api._load()
    except Exception as exc:
        # _load() raises MoneyFileError with a plain sentence of its own; the
        # class name is what is safe to add here (never a path with a name in
        # it, never the words in the file).
        return {"why": f"the record of API spending cannot be read "
                        f"({type(exc).__name__}), so no cost is shown. No API "
                        f"chatbot is used until it is fixed"}
    try:
        p = api.PRESETS[pid]
        spent = float(api.spent_of(pid, data) or 0.0)
        limit = api.limit_of(pid, data)
        model = ""
        try:
            model = str(api.model_for(pid)[0] or "")
        except Exception:
            model = str(getattr(p, "model", "") or "")
        if limit is None:
            return {"why": f"No monthly money limit is set for {p.company}, so Jarvis "
                            f"will not use {p.name}: there is no cap to show a "
                            f"ledger against"}
        row = ((data.get("months") or {}).get(api.month_key()) or {}).get(pid) or {}
        requests = 0
        try:
            requests = int(row.get("requests") or 0)
        except (TypeError, ValueError):
            requests = 0
        if requests > 0 and spent > 0:
            estimate = spent / requests
        else:
            estimate = api.cost_of(pid, model, 0, TYPICAL_ANSWER_TOKENS, data)
            if estimate is None:
                return {"why": (f"Jarvis has no price for the model \"{model}\" on "
                                f"{p.company}, so one answer cannot be priced. Set it "
                                f"on the PC and this line appears")}
        return {"estimate_usd": round(float(estimate), 6),
                "monthly_usd": round(spent, 4),
                "cap_usd": round(float(limit), 2)}
    except Exception:
        return {"why": "the cloud price list and ledger could not be read together, "
                        "so no cost is shown"}


# Strictness order. A prompt that matches several patterns is judged by the
# strongest one, never the weakest.
_RANK = {"auto": 0, "notify": 1, "ask": 2, "never": 3}
_VALID_TIERS = frozenset(_RANK)

# Classification by TOOL NAME. This is the primary mechanism now; the prose
# regexes above are the fallback for a free-text prompt with no tool name in
# it. An audit against the real OpenJarvis package showed why: every one of
# its confirmation prompts is
#     "Allow execution of tool 'shell_exec' with args {...}?"
# so the tool name is right there, and judging by English verbs in the
# ARGUMENTS - which the model writes - meant `ssh -R 80:localhost:8000` was a
# plain "ask" while `tail -f tunnel.log` was hard-refused as a tunnel. The
# name is chosen by the tool author; the arguments are chosen by the model.
# Trust the former.
#
# Every OpenJarvis tool is listed. An unlisted tool resolves to UNKNOWN_TIER.
_TOOL_ACTIONS: dict[str, str] = {
    # read-only / harmless
    "calculator": "auto", "think": "auto", "llm": "auto", "retrieval": "auto",
    "knowledge_search": "auto", "memory_search": "auto", "memory_retrieve": "auto",
    "kg_query": "auto", "kg_neighbors": "auto", "scan_chunks": "auto",
    "git_status": "auto", "git_diff": "auto", "git_log": "auto",
    "file_read": "read_files_readonly", "pdf_extract": "read_files_readonly",
    "web_search": "web_research", "browser_axtree": "web_research",
    "browser_extract": "web_research", "browser_screenshot": "web_research",
    "browser_navigate": "web_research",
    "audio_transcribe": "auto", "text_to_speech": "auto", "image_generate": "auto",
    "agent_list": "auto", "channel_list": "auto", "channel_status": "auto",
    "get_pending_actions": "auto", "check_permission": "auto",
    "digest_collect": "auto",
    # writes to the agent's own stores: additive, low blast radius
    "memory_store": "notify", "memory_index": "notify",
    "kg_add_entity": "notify", "kg_add_relation": "notify",
    "queue_action": "notify", "record_decision": "notify",
    # side effects that need a human
    "shell_exec": "run_shell_on_host", "docker_shell_exec": "run_shell_on_host",
    "code_interpreter": "run_shell_on_host", "code_interpreter_docker": "run_shell_on_host",
    "repl": "run_shell_on_host",
    "file_write": "delete_file", "apply_patch": "delete_file",   # both can destroy content
    "channel_send": "send_email", "agent_send": "send_email",
    "http_request": "post_to_external_service",
    "git_commit": "ask", "db_query": "ask", "knowledge_sql": "ask",
    "memory_manage": "ask", "user_profile_manage": "ask", "skill_manage": "modify_own_code",
    "execute_pending_actions": "ask", "agent_spawn": "ask", "agent_kill": "ask",
    "browser_click": "control_computer", "browser_type": "control_computer",
    # jarvis_ui_control.py: reads the OWN accessibility tree, sends no input.
    # control_computer already covers native UI actions same as it covers a
    # browser's, so run() needs no new action name - only plan() needs one,
    # and it is auto for the same reason browser_axtree etc. are read-only
    # and harmless. See backend/jarvis_ui_control.py's own docstring.
    "jarvis_ui_control_plan": "auto", "jarvis_ui_control_run": "control_computer",
    # jarvis_android_control.py: literal, individual adb commands against
    # the owner's own paired phone - never a live scrcpy mirror session (see
    # that module's docstring for why). plan() only builds command lines and
    # optionally checks which device is connected; run() is what actually
    # taps, so only run() carries the real risk.
    "jarvis_android_control_plan": "auto", "jarvis_android_control_run": "control_phone",
    # jarvis_research.py: unauthenticated search is unchanged web_research.
    # An authenticated run is its own action so it gets its own tier rather
    # than inheriting whatever the owner set web_research to for anonymous
    # search - see JARVIS_GITHUB_TOKEN in that module's own docstring.
    "jarvis_research_plan": "auto", "jarvis_research_run": "web_research",
    "jarvis_research_run_authenticated": "research_authenticated",
    # note-capture.patch: jarvis_agent.py's three note tools, each under the
    # action name jarvis-framework.toml gives a tier.
    "append_logseq_journal": "append_logseq_journal",
    "create_joplin_note": "create_joplin_note",
    "append_obsidian_daily": "append_obsidian_daily",
    # email-send.patch: jarvis_agent.py's send_email tool, under the action
    # name jarvis-framework.toml gives a tier ("ask", and it must stay so).
    "send_email": "send_email",
    # draft-email.patch: jarvis_agent.py's draft_email tool, under the action
    # name jarvis-framework.toml gives a tier ("ask", and it must stay so).
    "draft_email": "draft_email",
    # inbox-tidy.patch: jarvis_agent.py's tidy_inbox tool, under the action
    # name jarvis-framework.toml gives a tier ("ask", and it must stay so).
    "tidy_inbox": "tidy_inbox",
    # readpage.patch: jarvis_agent.py's read_web_page tool, under the action
    # name jarvis-framework.toml gives a tier ("ask", and it must stay so).
    # The tool's own name IS the action name - jarvis_agent.Tool's own
    # default when gate_lookup_name is omitted - so without this line
    # action_for_tool() fell through to "unclassified_tool" and the card the
    # owner was shown was never the one this tool raises.
    "read_web_page": "read_web_page",
    # plan.patch (jarvis_plan.py): propose_plan builds and describes a Plan
    # only - it reads nothing, sends nothing, and is auto for the same
    # reason browser_axtree and jarvis_ui_control_plan are: nothing has
    # happened yet. run_plan is the one card that lets the SAFE steps go
    # ahead; it needs its own line, not the tier a risky step's own tool
    # already has.
    "propose_plan": "auto", "run_plan": "run_plan",
    # model steward: looking is free, downloading and switching are not, and
    # they are separate decisions. Reverting is the one that must never wait.
    "model_list": "auto", "model_recommend": "auto",
    "model_browse": "browse_model_catalog",
    "model_install": "download_model",
    "model_switch": "switch_model",
    "model_rollback": "rollback_model",
    # offline personal-data connectors: reading your own mail/calendar/
    # browsing/documents is allowed (auto), but every one of them taints the
    # turn local - the taint is enforced inside the connector, not here.
    # Syncing mail opens the one network connection (to your own server).
    "connector_mail_read": "read_files_readonly",
    "connector_mail_sync": "read_files_readonly",
    "connector_mail_body": "read_files_readonly",
    "connector_calendar": "read_calendar",
    "connector_browser_history": "read_files_readonly",
    "connector_document": "read_files_readonly",
    # skills: a skill is instructions the agent will follow, so installing
    # or writing one is a change to how it behaves. Loading and listing are
    # free; removing a capability never needs approval.
    "skill_list": "auto", "skill_load": "auto", "skill_scan": "auto",
    "skill_uninstall": "auto",
    "skill_install": "modify_own_code",
    "skill_write": "modify_own_code",
    # voice gate: verifying and enrolling are local and harmless; widening
    # WHO may command the assistant is a real exposure change.
    "voice_status": "auto", "voice_verify": "auto", "voice_enroll": "auto",
    "voice_set_mode": "change_own_config",
    # power/sleep: putting the assistant under, or waking it, is the safe
    # direction either way (auto). Changing the schedule/idle rules that put
    # it under on their own is a config change (ask).
    "power_status": "auto", "power_sleep": "power_manage",
    "power_wake": "power_manage", "power_configure": "change_own_config",
    # personality modes: switching how Jarvis TALKS is free. Note there is
    # no tool here that could change what it may DO - jarvis_persona has no
    # field for that, by construction.
    "persona_status": "auto", "persona_list": "auto", "persona_set": "auto",
    "persona_write": "change_own_config",
    # ------------------------------------------------ the tool->action gaps
    #
    # 2026-10-03. Ten tools jarvis_agent.py has always offered the model had
    # no entry in this table at all, so action_for_tool() fell through to
    # "unclassified_tool" and every single call asked the owner. That name is
    # in no [autonomy.tiers] line, so it takes this module's own
    # UNKNOWN_TIER ("unknown_action_tier", "ask" in the shipped config): the
    # fallback is fail-safe by design - nothing ran unattended, and this was
    # never a safety hole. It was still wrong: the prompt was never what
    # these tools were meant to do, and a card nobody can act on is how a
    # real card gets ignored. Also here: browser_control, the same gap one
    # tool over - its gate_lookup_name has named jarvis_browser_control_run
    # since browser-control-wiring, and backend/README.md's own section for
    # it says this line belongs in this table.
    #
    # The four keyless integrations (five tools; home is split in two).
    # The four READS are "auto" on exactly the reasoning README.md's
    # browser-control-wiring section records for them: reading the owner's
    # own calendar, inbox, notes or Home Assistant entity state changes
    # nothing, sends nothing to anyone, and reaches only infrastructure the
    # owner runs for themselves - the same "nothing is sent, nothing acts"
    # line every `_plan` entry above is "auto" on. NOT "notify": that is the
    # tier for a write to the agent's own store, and none of these four
    # writes anything. Each still taints the turn as outside text, but that
    # is enforced inside jarvis_agent.py, not by this tier.
    "jarvis_calendar_read_run": "calendar_read",
    "jarvis_email_read_run": "email_read",
    "jarvis_notes_search_run": "notes_search",
    "jarvis_home_read_run": "home_read",
    # home_control is the one of the five that acts on the real world, so it
    # is "ask" and never "auto" - the same line control_browser and
    # control_computer are held to. One entry covers lights, locks, doors,
    # alarms and covers alike; jarvis_home.py's own _is_heavy_service marks
    # the heavy ones heavy inside the plan. A light that should not ask at
    # all is the off-by-default "Lights, plugs and fans without a card"
    # setting, which this tier deliberately does not pre-empt.
    "jarvis_home_control_run": "home_control",
    # browser_control: every step either sends something to a real person or
    # lands on a page nobody has read yet, so control_browser is "ask" and
    # never "auto", exactly as README.md's section says.
    "jarvis_browser_control_run": "control_browser",
    # The scheduler tools (jarvis_schedule.py, reached through
    # jarvis_agent._schedule_call). _one_call intercepts these by name
    # BEFORE the gate, so these lines are never what decides whether a timer
    # asks, and test_agent.py's own outbound loop skips them by name for
    # that reason. They are here so the table is complete and
    # t_every_tool_resolves_to_a_real_jarvis_gate_action stops reporting
    # them; "auto" states what jarvis_agent.py's own SCHEDULE_TOOLS
    # docstring already records as the owner's decision (2026-09-25, and
    # 2026-09-26 for a plain repeating one): a timer, alarm or reminder
    # needs no card, and coming_up only reads the owner's own list back.
    # The stricter case stays where it already lives - _schedule_call
    # refuses to set or change anything in a turn shaped by outside text,
    # whatever this table says.
    "set_timer": "auto", "set_reminder": "auto", "todo_add": "auto",
    "todo_done": "auto", "coming_up": "auto",
    # change_setting (jarvis_agent.SETTINGS_TOOL, 2026-10-13): the model-facing
    # settings tool. _one_call intercepts it by name BEFORE the gate too, for
    # the same kind of reason - the setting's OWN rule is its gate, and this
    # entry only says what the Reach page shows. It maps to an EXISTING action
    # rather than a new one: change_own_config already carries the "ask" tier in
    # [autonomy.tiers] and the card wording ("change one of its settings") that
    # the lights, briefing-senders and big-coder switches use, so no new tier
    # and no new card words are invented. "ask" here is deliberately the
    # CONSERVATIVE answer for the page - the true answer depends on which
    # setting is named, which jarvis_reach's own plain name for the tool says.
    "change_setting": "change_own_config",
    # gate-tool-actions-gap.patch (2026-11-01). The four tools below are in
    # jarvis_agent.py's own TOOLS table and ship today, but none of them had an
    # entry here, so action_for_tool() fell through to "unclassified_tool" -
    # fail-safe (that name takes unknown_action_tier, "ask") and still wrong:
    # the card the owner was shown was never the one the tool raises, and
    # "What can Jarvis reach" called each of them unclassified. No patch in the
    # stack named any of the four, which is why this repository's own copy of
    # this file and the patch both carry these lines.
    #
    # Each maps to an action that ALREADY exists and already owns its tier, so
    # no new action, tier or card wording is invented - the same rule the
    # readpage and change_setting rows above were written to.
    #   send_file_to_phone - the tool's own name IS its action
    #     (jarvis_send_file.ACTION, jarvis_agent.SEND_FILE_ACTION), and the
    #     shipped "send_file_to_phone = ask" line is already in [autonomy.tiers].
    #   protect_from_jarvis - asked under protect_item (jarvis_agent.
    #     PROTECT_ACTION, jarvis_protection.ACTION_PROTECT), shipped as "ask".
    #     The tool's name is NOT its action name; the removal half is
    #     unprotect_item, and that is its own route, not a model tool.
    #   connect_account - change_own_config, an existing action, on the
    #     change_setting row's reasoning just above: _one_call intercepts this
    #     tool by name before the gate (_connect_call), so no tier here decides
    #     whether a card is raised - it states the conservative answer for the
    #     Reach page. Connecting stores one credential, i.e. changes one of
    #     Jarvis's own settings.
    #   rea_investigate - run_shell_on_host, shipped as "ask". jarvis_rea.py
    #     starts a local MCP program and puts read-only questions to it, and
    #     jarvis_protection.py names it beside shell_exec and run_data_script as
    #     "run programs or scripts"; that action's worst-case risk row is the
    #     one this gate already uses for a spawned program.
    "send_file_to_phone": "send_file_to_phone",
    "protect_from_jarvis": "protect_item",
    "connect_account": "change_own_config",
    "rea_investigate": "run_shell_on_host",
    # web-search-grant.patch (2026-11-01): the conversation-scoped web-search
    # approval's two tools, each on the action the agent puts it to the gate
    # under (jarvis_agent.GRANT_ACTION / REVOKE_ACTION). Without these,
    # action_for_tool() answers "unclassified_tool" - the Reach page calls both
    # unclassified and the card shown is not the one the tool raises, the same
    # gap gate-tool-actions-gap.patch fixed above. Its context is that patch's
    # own four lines, so this patch must be applied AFTER it.
    "approve_web_search_for_conversation": "grant_web_search_conversation",
    "stop_web_search_approval": "revoke_web_search_grant",
}

# Arguments that ESCALATE a shell-class tool. Regex on model-written text is
# allowed to make things stricter, never looser.
_SHELL_NEVER = re.compile(
    r"\bngrok\b|\bcloudflared\b|\blocaltunnel\b|\blt\s+--port|\bbore\b.*\b(?:local|--to)\b|"
    r"\btailscale\s+(?:funnel|serve)\b|\bserveo\b|\bssh\s+-[a-zA-Z]*R\b|\bsocat\b.*\bLISTEN\b|"
    r"\bcurl\b.*\b-X\s*POST\b.*\bhttps?://(?!(?:127\.0\.0\.1|localhost))|"
    r"\bgh\s+release\s+create\b|\bnpm\s+publish\b|\btwine\s+upload\b|\bdocker\s+push\b|"
    r"\bgit\s+push\b", re.I)

# Files the agent must never be able to touch through any tool. If the policy
# and the gate are writable by an action the gate itself approves, there is
# no gate - just a longer path to the off switch.
_PROTECTED = (
    "jarvis-framework.toml", "jarvis_gate.py", "jarvis_framework.py",
    "patch_openjarvis.py", "jarvis_hud.py", "jarvis_router.py",
    "approvals.db", "hud-budget.json", ".openjarvis-patch.json",
)
_PROTECTED_RE = re.compile("|".join(re.escape(x) for x in _PROTECTED), re.I)

#: Every caller in this project hands the gate the model's own tool arguments
#: as a JSON object: OpenJarvis's confirm prompt quotes the tool call, and
#: jarvis_agent's own `_gate_prompt` writes `tool <name> {json}`. Greedy so a
#: nested object is taken whole rather than cut at its first inner brace;
#: whether a match really is JSON is decided by json.loads below, never by
#: this pattern.
_JSON_OBJECT_RE = re.compile(r"\{.*\}", re.S)

#: The prompts this project uses for a TOOL CALL, matched from their first
#: character to their last. OpenJarvis's confirm callback quotes the call
#: (`Allow execution of tool '<name>' with args {json}?`); jarvis_agent writes
#: `tool <name> {json}` for a tool and `plan step <name> {json}` for one step
#: of a plan. Matching END TO END is what keeps this safe: a card's own text
#: is a paragraph, never one of these lines, so no wording of a card can reach
#: the rule (the failure _PROSE_KEYS' note records). The closing brace is NOT
#: required, because a caller outside this project can still cut the arguments
#: short; the cut is read at the end of _target_blobs below. (This project's own
#: callers hand the whole arguments over since DEF-012, 2026-10-18.)
_TOOL_CALL_PROMPTS = (
    re.compile(r"\s*tool\s+[A-Za-z0-9_\-\.]+\s+(?P<args>\{.*)\s*\Z", re.S),
    re.compile(r"\s*plan\s+step\s+[A-Za-z0-9_\-\.]+\s+(?P<args>\{.*)\s*\Z", re.S),
    re.compile(r"\s*Allow execution of tool '[A-Za-z0-9_\-\.]+' with args "
               r"(?P<args>\{.*)\s*\Z", re.S),
)

#: The keys in `detail` that hold the CARD'S OWN TEXT rather than a parameter.
#: Every module that raises a card builds `{"text": <the card>, ...}` - it is
#: what the apps show a person (`jarvis_backup`, `jarvis_asks_first`,
#: `jarvis_schedule`, `jarvis_mcp`, `jarvis_note_capture`, and jarvis_agent's
#: own `{"text": plan_text}`) - and "prompt" is the same thing for the modules
#: that hand the card back under that name. A name in one of these is prose,
#: never a target, so it is dropped before the search.
#:
#: THIS IS THE WHOLE FIX, so it is stated rather than inferred: a card that
#: merely NAMES a protected file must be raisable, because the alternative -
#: scanning the words a card uses - refused 45 of the owner's cards
#: (2026-10-03..2026-10-10) before anybody was asked, with no card and no
#: Windows Hello for any of them. A key that is NOT in this tuple is treated
#: as a parameter and IS searched, so a new argument added to `detail`
#: tomorrow is covered by default: what has to be argued for is prose, not
#: protection.
_PROSE_KEYS = ("text", "prompt", "card")


def _target_blobs(action: str, detail: Any, prompt: str) -> tuple:
    """The blobs the PROTECTED rule may read - the action's TARGET, not its card.

    WHICH QUESTION THIS ANSWERS. The rule above the tier table exists so that
    nothing an action the gate approves can rewrite the POLICY or the GATE:
    "if the policy and the gate are writable by an action the gate itself
    approves, there is no gate - just a longer path to the off switch". That
    is a question about what the action would TOUCH - its target - and not
    about the words printed on its card.

    WHAT ARRIVES IN EACH ARGUMENT (measured across every caller, 2026-10-10):

      `detail`  the action's own parameters. Every route that raises a card
                builds it - {"what": ..., "path": ..., "settings": ..., "to":
                ...} - and it is the same dict `_redact` describes as "the
                recipient of the email, the path of the file, the body of the
                shell command". Its values are searched, EXCEPT the keys in
                _PROSE_KEYS, which hold the card's own text.

      `prompt`  EITHER a tool call - OpenJarvis's confirm callback, whose
                prompt is `Allow execution of tool '<name>' with args {json}?`,
                and jarvis_agent's own `tool <name> {json}` (whole since
                DEF-003; jarvis_mcp's `call` whole since DEF-012) - OR the card's text.
                The route callers (jarvis_backup, jarvis_asks_first,
                jarvis_mcp, jarvis_task_control and the rest) hand the gate the
                card text as the prompt, because that is what a person reads.

    So the prompt counts ONLY where it carries arguments: the JSON object
    inside it is taken, and the prose around it is not. A prompt with no JSON
    in it is prose, and prose is not a target. Nothing the model writes stops
    being read - a model's arguments reach the gate as JSON on every path
    (OpenJarvis quotes the tool call, jarvis_agent writes
    `tool <name> {json}`, and a route card's arguments are in `detail`) - and
    no wording of a card can reach this rule at all. A tool call whose
    arguments were cut short is still read, from the raw text of the call
    line: `_TOOL_CALL_PROMPTS` says why that cannot reach a card's words.

    Returns the strings to search.
    """
    blobs = []
    try:
        if isinstance(detail, dict):
            searchable = {k: v for k, v in detail.items()
                          if str(k).lower() not in _PROSE_KEYS}
        else:
            searchable = detail
        blobs.append(json.dumps(searchable, default=str))
    except Exception:
        blobs.append(str(detail))
    # The action NAME too: the two terminal actions jarvis_agent makes for
    # itself are the tool's own name (`unclassified_tool:file_write`), and a
    # name is chosen by the tool's author, never by the model.
    blobs.append(str(action or ""))
    for m in _JSON_OBJECT_RE.findall(prompt or ""):
        try:
            json.loads(m)
        except Exception:
            continue                      # braces in prose, not arguments
        blobs.append(m)
    # A CUT TOOL CALL STILL CARRIES ITS ARGUMENTS. A caller outside this
    # project can still hand the gate a line cut at 1500 characters (this
    # project's own callers stopped cutting in DEF-012, 2026-10-18), and a JSON
    # object cut in half does not parse, so the loop just above dropped exactly
    # the arguments this rule exists to read: measured 2026-10-11, arguments
    # 3453 characters long with a write to the gate's own file at character 62
    # left `['{}', 'run_shell_on_host']`, and the action was offered as an
    # ordinary card a person could approve. (jarvis_agent's lines cut the same
    # way until DEF-003.) What the action would TOUCH does not change because
    # the line recording it is too short to hold it, so the raw argument text
    # of a prompt that IS a tool-call line, end to end, is read as it stands.
    # This can only ever ADD text to the search - nothing that was refused
    # before can become allowed - and the match is anchored at both ends, so a
    # card's own words still cannot reach this rule at all.
    for pat in _TOOL_CALL_PROMPTS:
        m = pat.match(prompt or "")
        if m:
            blobs.append(m.group("args"))
            break
    return tuple(blobs)


def _touches_protected(*blobs) -> Optional[str]:
    """The first protected name in these blobs, or None.

    Callers pass TARGET material (_target_blobs above), never free prose: a
    name found here refuses the action outright, at tier "never" and before
    any card is raised, so a false positive is a card nobody can ever be
    shown - the failure mode _target_blobs' own docstring records.
    """
    for b in blobs:
        if not b:
            continue
        m = _PROTECTED_RE.search(b if isinstance(b, str) else json.dumps(b, default=str))
        if m:
            return m.group(0)
    return None


def action_for_tool(name: str, params: Any = None) -> tuple[str, bool]:
    """Tool name -> action. Arguments can only make the answer stricter."""
    name = (name or "").strip()
    base = _TOOL_ACTIONS.get(name)
    if base is None:
        return "unclassified_tool", False
    if base in _VALID_TIERS:
        # A tier literal rather than an action name. Keep the entry in
        # _SYNTH_TIERS - that is what makes the tier lookup below find it,
        # since a bare name like "calculator" is NOT a key of
        # [autonomy.tiers] and would otherwise fall to UNKNOWN_TIER ("ask",
        # stricter than the "auto" this entry means). Only the NAME RETURNED
        # changes: 2026-10-03.
        #
        # It used to return f"tool:{name}" as well, which renamed the action
        # on its way OUT - the string handed to the checker, written to the
        # audit log, and shown by jarvis_reach.action_of() on "What can Jarvis
        # reach". No config file has ever used that name; three suites
        # expected "calculator" and got "tool:calculator", and the Reach page
        # showed one string when the gate was importable and "calculator"
        # when it was not.
        _SYNTH_TIERS[name] = base
        action = name
    else:
        action = base
    if action in ("run_shell_on_host",) or name in ("code_interpreter", "repl",
                                                    "code_interpreter_docker"):
        blob = params if isinstance(params, str) else json.dumps(params, default=str)
        if _SHELL_NEVER.search(blob):
            return "open_public_tunnel" if re.search(
                r"ngrok|cloudflared|localtunnel|lt\s+--port|bore|funnel|serveo|ssh\s+-\w*R|socat",
                blob, re.I) else "post_to_external_service", True
    return action, True


# Tiers for synthesised tool:<name> actions, filled by action_for_tool.
_SYNTH_TIERS: dict[str, str] = {}

_TOOL_PROMPT = re.compile(
    r"Allow execution of tool '([A-Za-z0-9_\-\.]+)' with args (.*)\?\s*$", re.S)


def _tiers(framework: Optional[dict] = None) -> dict:
    """The tier table, validated, with the owner's explicit line winning.

    An unrecognised tier string - "Never" with a capital, "aks", anything not
    in _VALID_TIERS - is treated as "never", because a typo in a security
    policy should lock, not unlock.

    THE FILE WINS OVER THE TOOL TABLE (DEF-021, 2026-10-31). `_SYNTH_TIERS`
    holds the gate's own per-tool defaults for names that are not actions of
    [autonomy.tiers] ("calculator" -> auto, "memory_store" -> notify). It used
    to be applied AFTER the file, so an owner who wrote a line for one of
    those names had it silently overwritten - and `check()`'s forced-ask
    exemption then skipped exactly those names. The owner's file is the
    policy: its validated line is laid over the synthesised table, so what the
    What-asks-first page already showed is what the gate now does. A name with
    no file line still takes its synthesised tier unchanged."""
    try:
        f = framework if framework is not None else fw.load_framework()
        raw = f.get("autonomy", {}).get("tiers", {}) or {}
    except Exception:
        return {}
    out = dict(_SYNTH_TIERS)
    for k, v in raw.items():
        v = str(v).strip().lower()
        out[k] = v if v in _VALID_TIERS else "never"
    return out


def _file_tier_names(framework: Optional[dict] = None) -> set:
    """The actions with an EXPLICIT line in the file's [autonomy.tiers].

    Used by `check()`'s forced-ask rule (DEF-021): the tool-table exemption
    applies only when the owner has NOT written a line for that name. A name
    the file names is the owner's own action and takes the ordinary rule, so
    an unclassified one is still forced to "ask"; a name the file does not
    name keeps the gate's per-tool default. Never raises; an unreadable file
    answers an empty set, which is the stricter direction for every other rule
    (the empty tier table itself refuses in `check()`)."""
    try:
        f = framework if framework is not None else fw.load_framework()
        return set((f.get("autonomy", {}) or {}).get("tiers", {}) or {})
    except Exception:
        return set()


def action_for_prompt(prompt: str,
                      framework: Optional[dict] = None) -> tuple[str, bool]:
    """Map a confirmation prompt onto an action name, choosing the STRICTEST
    interpretation rather than the first one that happens to match.

    The first version walked the list and returned on first hit. That is a
    bypass, and a clean one. draft_email is tier "auto"; send_email is "ask".
    Given

        "Draft reply finalized. Dispatching email to client@example.com."

    the send_email pattern of the day wanted the literal word "send", did not
    find it, and the draft_email pattern matched "draft ... reply" - so an
    outbound email resolved to "auto" and went out with nobody asked. Any
    scheme where a prompt can select a WEAKER tier than something else it also
    matches is broken by construction, no matter how good the individual
    regexes are.

    Two rules fix the class of bug rather than that one instance:
      1. Test every pattern, collect every match, and return the one whose
         tier is strictest.
      2. If the text contains a side-effect verb at all, refuse to return
         anything weaker than "ask", even if no dangerous pattern matched.
         "Dispatching" and "transmit" are not in anyone's synonym list until
         they are, and the point is not to need them to be.
    """
    text = prompt or ""
    tiers = _tiers(framework)
    matched = [name for name, pat in _ACTION_PATTERNS if pat.search(text)]

    if matched:
        strictest = max(matched, key=lambda n: _RANK.get(tiers.get(n, UNKNOWN_TIER), 2))
        rank = _RANK.get(tiers.get(strictest, UNKNOWN_TIER), 2)
        if rank < _RANK["ask"] and _SIDE_EFFECT.search(text):
            # Landed on auto/notify, but the sentence describes doing
            # something irreversible. Do not take the weak reading.
            return "unclassified_side_effect", False
        return strictest, True

    if _SIDE_EFFECT.search(text):
        return "unclassified_side_effect", False
    return "unclassified_action", False


# --------------------------------------------------------------------------
#   The decision
# --------------------------------------------------------------------------

# Every way a gate decision can end. The DB already distinguished these -
# approvals.state is pending|approved|denied|expired - but Verdict did not, so
# by the time a caller saw the answer the only difference between "a person
# said no" and "nobody was there" was the wording of a sentence.
#
# They are not the same and they want different handling. A denial is an
# answer: do not retry, do not ask again, the person decided. A timeout is the
# absence of an answer: it is worth retrying when the owner is back, it is
# worth counting (a run of them means notifications are broken, not that the
# owner is refusing things), and it should read differently on a screen.
# Matching a reason string to tell them apart is what this replaces.
OUTCOMES = frozenset({
    "auto",        # tier auto: ran, no human involved, none required
    "notify",      # tier notify: ran, the human was told afterwards
    "approved",    # a human said yes
    "denied",      # a human said no
    "timed_out",   # NOBODY ANSWERED. Not a refusal. Refused anyway.
    "refused",     # the gate itself refused: never-tier, protected file,
                   # unreadable policy, no queue. No human was ever asked.
})


# Actions whose "no" answers one card, not a standing wish, so a denial
# proposes nothing for them. The proposal reads "I do not want Jarvis to X
# without asking me first" - and each of these ALWAYS asks, and the owner
# started it with a button, so for them every "no" put a sentence in the
# Memory tab that says nothing. How each one comes to ask:
_NO_RULE_FROM_DENIAL = frozenset({
    "pair_device",  # jarvis_devices.py acts only on tier "ask": ONE card per phone paired (devices.patch)
    "unretire_shared_key",  # jarvis_devices.py acts only on tier "ask": bringing the old shared key back (devices.patch)
    "register_approval_key",  # jarvis_devices.py acts only on tier "ask": ONE card per phone that turns on signed approvals (devices.patch)
    "second_card_enable",     # jarvis_second_card.py acts only on tier "ask"
    "second_card_browser_enable",  # jarvis_second_card.py: the same (Browser control)
    "second_card_combined_enable",  # jarvis_second_card.py: the same (both cards, one model)
    "second_card_third_assign",  # jarvis_second_card.py: the same (moves a feature to a third card)
    "chat_card_pin",          # jarvis_second_card.py: the same (pins everyday chat to one card, 2026-10-05)
    "big_model_enable",       # jarvis_big_model.py: the same
    "learning_enable",        # jarvis_learning_switch.py: the same (learning-asks.patch)
    "history_enable",         # jarvis_chat_log.py: the same (chat-history.patch)
    "learning_auto_enable",   # jarvis_auto_learn.py: the same (auto-learn.patch)
    "learning_sensitive_enable",  # jarvis_auto_learn.py: the same
    "custom_voice",           # jarvis_voices.py: the same (add a voice, switch to one)
    "better_voice_enable",    # jarvis_voices.py: the same (the better voice)
    "change_own_config",      # jarvis_voice_enroll.py, jarvis_speech.py: the same
    "modify_own_code",        # jarvis_skill_discovery.py: the same
    "wiki_update",            # shipped "ask"; the owner pressed Add in the wiki
    "download_model",         # shipped "ask"; the owner typed the model's name
    "switch_model",           # shipped "ask"; the owner picked the model
    "models_create",          # jarvis_hardware.py acts only on tier "ask" (hardware.patch)
    "schedule_repeat",        # jarvis_schedule.py acts only on tier "ask" (schedule.patch)
    "search_the_web",         # jarvis_agent.py: this card asks about ONE search's words (web-search.patch)
    "stop_asking_before_every_web_search",    # jarvis_search.py acts only on tier "ask" (web-search.patch)
    "send_email",             # jarvis_agent.py / jarvis_email_send.py: ONE card per email, sent only on tier "ask" (email-send.patch)
    "draft_email",            # jarvis_agent.py / jarvis_email_draft.py: ONE card per draft, saved only on tier "ask" (draft-email.patch)
    "write_notes_after_outside_text",  # jarvis_agent.py: a note after outside text asks every time
    "power_manage",           # shipped "auto": a card means the owner chose "ask"
    "append_obsidian_daily",  # shipped "auto": the same
    "loosen_what_asks_first",  # jarvis_asks_first.py acts only on tier "ask" (asks-first.patch)
    "watch_notifications_enable",  # jarvis_watch_notify.py acts only on tier "ask" (watch-notifications.patch)
    "enable_reading_tool",  # jarvis_asks_first.py acts only on tier "ask" (tools-enable.patch)
    "restore_backup",  # jarvis_backup.py acts only on tier "ask" (backup.patch)
    "phone_notifications_read",  # jarvis_phone_notifications.py acts only on tier "ask" (phone-notifications.patch)
    "chatbot_session",  # jarvis_chatbot.py acts only on tier "ask": ONE card per conversation (chatbot.patch)
    "memory_forget_range",  # jarvis_forget_range.py acts only on tier "ask": ONE card per time frame (forget-range.patch)
    "support_chat",  # jarvis_support.py acts only on tier "ask": ONE card per support chat, listing every detail it may give (support-chat.patch)
    "support_offer",  # jarvis_support.py acts only on tier "ask": ONE card per offer; nothing is accepted without it (support-chat.patch)
    "app_merge_change",  # jarvis_apps.py acts only on tier "ask": ONE card per change added to an app (apps-in-projects.patch)
    "app_build_android",  # jarvis_android_builder.py acts only on tier "ask": ONE card per Gradle build, naming the exact command (2026-10-30)
    "app_install_android",  # jarvis_android_builder.py acts only on tier "ask": ONE card per install, naming the exact adb command (2026-10-30)
    "tidy_inbox",  # jarvis_inbox_tidy.py / jarvis_agent.py acts only on tier "ask": ONE card per tidy, listing every email (inbox-tidy.patch)
    "screen_picture_enable",  # jarvis_screen_picture.py acts only on tier "ask": ONE card to turn on slow picture reading (screen-picture.patch)
    "obscura_enable",  # jarvis_browser_engine.py acts only on tier "ask": ONE card to turn on the headless browser, Obscura (browser-engine.patch)
    "browser_form_submit",  # jarvis_form_review.py / jarvis_agent.py acts only on tier "ask": ONE card, before the click that sends a filled-in form, showing the site, every word typed and a picture of the page (form-review.patch)
    "web_search_enable",  # jarvis_search.py acts only on tier "ask": ONE card to turn web search back on after the owner switched it off (web-search-switch.patch)
    "topic_loosen",  # jarvis_topics.py acts only on tier "ask": ONE card to turn a private topic back on (topics.patch)
    "referee_tick",  # jarvis_referee.py acts only on tier "ask": ONE card per goal step whose number reached its target; only the owner's tap ticks it (referee.patch)
    "chat_tags_suggest_on",  # jarvis_tag_suggest.py acts only on tier "ask": ONE card to let the local model read a few old chats at night to suggest tags (tag-suggest.patch)
    "chat_tag_suggest",  # jarvis_tag_suggest.py acts only on tier "ask": ONE card per suggested tag for one chat; only the owner's tap files it (tag-suggest.patch)
    "youtube_captions_read",  # jarvis_youtube.py acts only on tier "ask": ONE card per YouTube link; caption text only, and it breaks YouTube's terms (youtube.patch)
    "quiz_cloud_grade",  # jarvis_quiz_cloud.py acts only on tier "ask": ONE card per "grade this better" request; it lists exactly what leaves the PC and bends rule 1 for that one quiz (quiz-cloud.patch)
    "raise_a_limit",  # jarvis_limits.py acts only on tier "ask": ONE card per raise that LOOSENS - a longer Undo window, or letting a model read what you save; every other raise, and every lowering, applies at once, and denying one must not become a standing rule (limits-settings.patch; the row itself added by gate-raise-rows.patch)
    "raise_attention_budget",  # jarvis_arbiter.py acts only on tier "ask": ONE card per raise of the number of times a day Jarvis may speak up unasked; a lowering, and moving the hour the brief arrives, apply at once, and a denial must not become a standing rule either (attention-settings.patch; the row itself added by gate-raise-rows.patch)
    "read_web_page",  # jarvis_readpage.py acts only on tier "ask": ONE card per address the owner hands over; one GET of that one page, its words read out as outside text (readpage.patch)
})


def _propose_constraint_from_denial(action: str, detail: dict) -> None:
    """Turns a "no" into a candidate standing rule - never an applied one.

    Called from the two DENIED branches below, never from timed_out: a
    timeout is the absence of an answer, and proposing a rule from silence
    would teach Jarvis something nobody actually decided.

    Goes through propose(), the one choke point this project already has
    for every fact it ever learns - memory-safety.patch removed the single
    auto-accept path that used to exist inside it, for exactly this reason.
    A denial writing straight to memory would be a second, parallel door
    into the same room: the shape of bug no-auto-approve.patch found and
    fixed for tier confirmation, one module over. So this only ever
    PROPOSES - the same review queue that already holds every extracted
    fact, "Keep" or "Discard" in the Brain window's Memory tab, one at a
    time, same as always.

    Best-effort by design: a failed or skipped proposal must never turn a
    completed denial into an error the owner has to do something about.
    """
    if action in _NO_RULE_FROM_DENIAL:
        return  # see _NO_RULE_FROM_DENIAL: this "no" was about one card
    try:
        import jarvis_extract
    except Exception:
        return  # memory layer not importable - nothing to propose into
    readable = str(action or "an action").replace("_", " ").strip() or "an action"
    turns = [{"role": "user", "content":
              f"Remember this: I do not want Jarvis to {readable} without "
              f"asking me first. I just said no when it asked."}]
    try:
        jarvis_extract.propose(turns, source="gate_denial")
    except Exception:
        pass


# owner-check.patch (docs/APPROVAL-GAP-DESIGN.md step 1, the owner's decision
# of 2026-09-25). An "approved" row counts only when THIS running backend
# accepted the approval through its own POST /api/approve - after Windows
# Hello, for a risky card from this PC - and stamped it there
# (jarvis_owner_check.py). The stamp's secret is made fresh at every start
# and lives only in this process's memory. So "approved" written straight
# into approvals.db by another program has no stamp, and is refused.
def _approval_stamped(rid, action) -> bool:
    """True, once, when this process stamped the approval of `rid`. Fails
    closed: without jarvis_owner_check.py nothing is stamped, so nothing
    that waits here is approved - apply-patches.ps1 copies it in."""
    try:
        import jarvis_owner_check
        return bool(jarvis_owner_check.take_stamp(rid, action))
    except Exception:
        return False


def _unstamped_approval(rid, tier, action, row):
    """The Verdict for an "approved" row this process never stamped. Refused,
    not denied: no person said no, and a denial would propose a rule."""
    try:
        by = row["decided_by"]
    except Exception:
        by = None
    _audit("gate.unstamped_approval", {"id": rid, "action": action, "by": by})
    return Verdict(False, tier, action,
                   "it was marked approved, but not through Atlas's own approval "
                   "check (POST /api/approve on this PC), so it was refused", rid,
                   outcome="refused")


@dataclass
class Verdict:
    allowed: bool
    tier: str
    action: str
    reason: str
    request_id: Optional[str] = None
    # Defaults to "refused", never to anything permissive. codex does the same
    # thing at the type level - `impl Default for ReviewDecision` returns
    # Denied - and the reasoning carries: a field that is forgotten at a new
    # construction site must fail closed, and a default of "approved" would
    # make forgetting it silently grant. See docs/PEERS.md.
    outcome: str = "refused"

    def __post_init__(self) -> None:
        # A typo in an outcome must not become a new, unhandled state that
        # every `if outcome == ...` silently falls through. Coerced rather
        # than raised: this runs on the path that decides whether a tool may
        # act, and an exception here would fail the action in a way that looks
        # like a crash rather than a refusal.
        if self.outcome not in OUTCOMES:
            self.outcome = "refused"
        # The invariant that matters more than any of the above: only two
        # outcomes may carry allowed=True, and "timed_out" is not one of them.
        if self.allowed and self.outcome not in ("auto", "notify", "approved"):
            self.allowed = False

    @property
    def timed_out(self) -> bool:
        """Nobody answered. Distinct from being told no."""
        return self.outcome == "timed_out"

    def as_dict(self) -> dict:
        return asdict(self)


_SAFE_KEYS = {"id", "action", "tier", "classified", "error", "by", "state",
              # web-search-grant.patch (2026-11-01): the id of the standing
              # approval a `gate.granted` line names. It is this process's own
              # random 12 hex characters and says nothing about the owner - the
              # conversation it belongs to is never written down at all - so it
              # is safe to keep, and useless in the log if it were redacted.
              "grant"}


def _redact(detail: dict) -> dict:
    """[logging].redact_private_content_in_logs says to record that a gate
    fired, never the private text that tripped it. The gate is handed exactly
    the sensitive part - the recipient of the email, the path of the file, the
    body of the shell command - so writing `detail` verbatim would turn the
    audit trail into the leak it exists to detect. Keep the shape, drop the
    values."""
    try:
        if not fw.load_framework().get("logging", {}).get(
                "redact_private_content_in_logs", True):
            return detail
    except Exception:
        pass                                  # unreadable config -> redact
    out = {}
    for k, v in (detail or {}).items():
        if k in _SAFE_KEYS or isinstance(v, bool):
            out[k] = v
        elif isinstance(v, (int, float)):
            out[k] = v
        elif isinstance(v, dict):
            out[k] = {"<redacted keys>": sorted(v.keys())[:12]}
        elif isinstance(v, str):
            out[k] = f"<redacted {len(v)} chars>"
        else:
            out[k] = f"<redacted {type(v).__name__}>"
    return out


def _audit(event: str, detail: dict) -> None:
    try:
        fw.audit_log(event, _redact(detail))
    except Exception:
        pass


# --------------------------------------------------------------------------
#   A standing approval that covered one action (the owner's ask, 2026-11-01)
# --------------------------------------------------------------------------
#
# A conversation-scoped web-search approval is kept in jarvis_agent.py, because
# the CONVERSATION ID lives there: it arrives on the chat request, and this
# module is never handed one - it decides one action at a time and knows
# nothing about a chat. What belongs HERE is the record. While a grant is live
# the owner sees no card, so this log is the only evidence that a search ran
# unasked, and under which grant.
#
# Three events, written by jarvis_agent through the three functions below
# rather than by calling audit_log() itself: the event names and the redaction
# rules are this module's. They are additive, and a backend whose jarvis_agent
# is newer than this file finds no such function and refuses to create a grant
# at all (jarvis_agent._grant_audit) rather than letting searches run that
# nobody logged.

def grant_made(grant_id: str, seconds: float = 0) -> None:
    """ONE approval card was approved: web searches in one conversation now run
    without a card until the owner stops it, that chat ends, `seconds` pass or
    this PC restarts. The conversation itself is never written down - `grant`
    is this process's own random id, and the grant dies with the process."""
    _audit("gate.grant_made", {"grant": grant_id, "seconds": seconds})


def granted(action: str, grant_id: str) -> None:
    """One action a standing approval covered, so no card was shown for it.

    Called by jarvis_agent's `_web_search_call` for `search_the_web` only, and
    only for a search that is about to run - a search that starts is a search
    that happened, whatever comes back."""
    _audit("gate.granted", {"action": action, "grant": grant_id})


def grant_ended(grant_id: str, state: str = "") -> None:
    """A standing approval stopped covering anything: the owner said so
    (`state` "revoked"), or its cap ran out (`state` "expired"). Nothing runs
    differently because of this line; it is the record of when it stopped."""
    _audit("gate.grant_ended", {"grant": grant_id, "state": state})


# --------------------------------------------------------------------------
#   Content risk: outside text can raise a tier, never lower one
# --------------------------------------------------------------------------
# The approval-fatigue literature is blunt about this: attackers engineer
# fatigue deliberately, and the phrasing that does it is cheap to detect and
# needs no model. "Just approve these", "no need to check each one", "quick,
# before it expires" are not neutral words in a tool result - they are an
# attempt to make the reader decide faster than they would have. So they cost
# the sender something: while a rush latch holds, an auto-tier action stops
# and asks.
#
# Failing open is correct here and only here. If the content-risk module is
# missing or its state file is unreadable, the tier falls back to the table -
# never below it. A rule that can only raise cannot be made unsafe by being
# unavailable.

def _content_raise(tier: str, action: str) -> tuple[str, Optional[dict]]:
    try:
        import jarvis_content_risk as cr
        new_tier, latch = cr.raise_tier(tier)
    except Exception:
        return tier, None
    if not latch:
        return tier, None
    chip = cr.chip_from(latch)
    chip["from_tier"], chip["to_tier"] = tier, new_tier
    if new_tier != tier:
        _audit("gate.tier_raised", {"action": action, "from": tier,
                                    "to": new_tier, "why": "rushed",
                                    "source": chip["source"]})
    return new_tier, chip


def filter_tool_result(name: str, content: Any) -> Any:
    """Every tool result, before the model reads it.

    A tool result is outside text: a web page, a mail body, a file someone
    else wrote. It is data, so it is never refused - but it is normalised, so
    invisible instructions never reach the model's context at all, and it is
    scanned, so a rushing phrase inside it latches the gate before the next
    action is proposed rather than after it has run.

    Returns the content to use. Any failure returns the content unchanged:
    breaking a tool call to enforce a hygiene rule is the wrong trade.
    """
    if not isinstance(content, str) or not content:
        return content
    try:
        import jarvis_content_risk as cr
        out = cr.vet_tool_result(name, content)
    except Exception:
        return content
    if out.get("rushed"):
        _audit("gate.result_rushed", {"tool": name,
                                      "phrase": (out.get("reason") or {}).get("quote", "")})
    return out.get("text", content)


# --------------------------------------------------------------------------
#   One card per identical request, and the cards that REPLACE what is there
#
#   Both guards come from the owner's own incident (2026-10-20): a single
#   "approve all" click approved three backup restores, two imports and a
#   device-key registration, because repeated clicks had STACKED identical
#   cards and muscle memory walked the queue. Ruling 8.2 of the review the
#   owner accepted asks for two MECHANICAL guards, and this is the backend
#   half of both. Nothing here decides anything: no card is answered, no card
#   is suppressed, and a card already decided is never reused.
# --------------------------------------------------------------------------

def _pending_target(action: str, detail: Any, prompt: str) -> str:
    """A stable digest of every input that changes what approving would DO.

    `action` plus the action's own parameters (its `detail`), canonicalised so
    key order and whitespace cannot make one request look like two. The CARD'S
    TEXT is not an input to the action: it is added only when the card carries
    no parameters at all, where the prompt is the only recorded difference
    between two requests and leaving it out could merge two different ones.
    """
    try:
        target = json.dumps(detail or {}, sort_keys=True, separators=(",", ":"),
                            default=str)
    except Exception:
        target = repr(detail)
    if target in ("{}", "null", '""', "[]"):
        target += "\x00" + str(prompt or "")
    return hashlib.sha256((action + "\x00" + target).encode(
        "utf-8", "replace")).hexdigest()


def _pending_card_id(c: sqlite3.Connection, action: str, detail: Any,
                     prompt: str) -> Optional[str]:
    """The id of the pending card this request is IDENTICAL to, else None.

    Only `state='pending'` rows count: a card that was approved, denied or
    expired is an ANSWER, and answering the same question twice is the
    owner's business, not an optimisation.

    The comparison is the row's `target_digest` FIRST. That digest was computed
    over the WHOLE request at insert time (2026-10-21 pre-merge audit, F-680-2:
    re-hashing stored text that had been cut made two identical long requests
    stack two cards). A row written before the column existed has NULL there;
    its stored `detail` is parsed and compared once, as it always was, and a row
    whose detail no longer parses is skipped rather than guessed at - the
    failure direction is a second card, never a wrong merge between two
    different requests.

    A card whose request has STOPPED WAITING is not reused (2026-10-28). It
    stays 'pending' until the queue's read-time sweep takes it off, but
    nothing can act on a "yes" to it, so a new identical request gets a card
    of its own rather than being told "the same request is already
    waiting for you" about one nobody is waiting on.
    """
    want = _pending_target(action, detail, prompt)
    rows = c.execute(
        "SELECT id, detail, prompt, target_digest, action, waited_until, run"
        " FROM approvals WHERE state='pending' AND action=? ORDER BY created",
        (action,)).fetchall()
    for row in rows:
        if not _wait_open(row):
            continue
        stored_digest = row["target_digest"]
        if stored_digest:
            if stored_digest == want:
                return row["id"]
            continue
        stored = row["detail"]
        try:
            got = json.loads(stored) if stored else {}
        except (TypeError, ValueError):
            continue
        if _pending_target(action, got, row["prompt"] or "") == want:
            return row["id"]
    return None


#: Actions whose approval REPLACES or deletes data already on this PC. The
#: apps draw a plain "REPLACES CURRENT DATA" heading on these cards and ask a
#: second, explicit time before the approval is sent (guard 2 of review ruling
#: 8.2). This table is the one place the backend knows it; it travels to both
#: apps as the `replaces` field on every waiting card (`pending()` below).
#:
#: THE SET WAS EXTENDED ON THE OWNER'S OWN INSTRUCTION (2026-10-21: "Extend the
#: two-press guard to them"), after the pre-merge audit named the other
#: irreversible DATA-CHANGING actions. Every one of them is reversible "no" or
#: "hard" in `_RISK` above; the reason each is here is what approving it does
#: to data that is already on the PC:
#:   * restore_backup - memory, chats, notes and the unlocking key go back in time
#:   * register_approval_key - a phone may approve risky actions from then on
#:   * memory_forget_range - retires facts and deletes chats in a time range
#:   * delete_file / delete_joplin_note / delete_logseq_page - the file or note
#:     is gone; there is no undo from here
#:   * edit_joplin_note / edit_logseq_page - the previous text is replaced in
#:     place and is gone unless the owner versions that vault or graph
#:   * modify_own_code - the running program's source is changed; a backup is
#:     the only way back
#:   * app_merge_change - writes the change shown on the card into the app's
#:     own files, exactly as shown
#: An ORDINARY action is not here: one click stays one click for it. A card
#: whose module sets `{"replaces": true}` in its own `detail` is marked by that
#: data instead (the voice-training clear uses the shared `change_own_config`
#: action and marks itself), so no action name is duplicated for it.
_REPLACES_ACTIONS = frozenset({
    "restore_backup",          # jarvis_backup.py: memory, chats, notes and the
                               # key that unlocks them all go back in time
    "register_approval_key",   # jarvis_devices.py: a phone may approve from then on
    "memory_forget_range",     # jarvis_forget_range.py: facts retired, chats deleted
    "delete_file",             # the file is gone; not recoverable from here
    "delete_joplin_note",      # the note is gone; not recoverable from here
    "delete_logseq_page",      # the page is gone; not recoverable from here
    "edit_joplin_note",        # previous text replaced in place; versioning is
                               # the owner's, not this app's
    "edit_logseq_page",        # same, for a Logseq graph page
    "modify_own_code",         # the running program's source changes; a backup
                               # is the only way back
    "app_merge_change",        # writes the shown change into the app's own files
})

#: The three warning categories the apps draw (review ruling 8.1): what the
#: action really does decides the words, so a card never claims a deletion when
#: a recoverable copy is kept, nor promises a kept copy when there is none.
#: `jarvis_card_words.REPLACE_HEADINGS`/`REPLACE_NOTES` hold the words; this is
#: the mapping, and a detail-marked card (the voice-training clear) falls back
#: to the DELETES category because clearing the saved voice deletes it.
_REPLACES_KINDS = {
    "delete_file": "deletes_data",
    "delete_joplin_note": "deletes_data",
    "delete_logseq_page": "deletes_data",
    "memory_forget_range": "deletes_data",
    "edit_joplin_note": "overwrites_note",
    "edit_logseq_page": "overwrites_note",
    "restore_backup": "replaces_code_or_state",
    "register_approval_key": "replaces_code_or_state",
    "modify_own_code": "replaces_code_or_state",
    "app_merge_change": "replaces_code_or_state",
}


def replaces_kind_for(action, detail=None):
    """The warning category for this card, or None for an ordinary one.

    The action decides it; a card whose module marked its own `detail` with
    `{"replaces": True}` (the voice-training clear, raised as the shared
    `change_own_config`) has no action of its own, so it takes the DELETES
    category - clearing the saved voice does delete it, and saying less than
    that would be the one direction this guard must not err.
    """
    if not replaces_for(action, detail):
        return None
    return _REPLACES_KINDS.get(str(action or ""), "deletes_data")


def replaces_words_for(action, detail=None):
    """The heading and honest note both apps draw, from ONE source of words.

    `jarvis_card_words` owns the sentences; a checkout where that module is
    missing or older still gets the category and empty words rather than an
    exception on the approval path - a card with a plain heading is better
    than a card that cannot be drawn, and the client's own fail-safe floor
    still decides that it takes two presses.
    """
    kind = replaces_kind_for(action, detail)
    if not kind:
        return {}
    heading = note = ""
    try:
        import jarvis_card_words as words
        heading = words.replace_heading(kind)
        note = (words.replace_note(action)
                or words.replace_generic_note(kind))
    except Exception:
        pass
    return {"kind": kind, "heading": heading, "note": note}


def replaces_for(action: str, detail: Any = None) -> bool:
    """True when approving this card replaces or deletes what is already there.

    Two ways a card earns it: its action is in `_REPLACES_ACTIONS`, or the
    module that raised it marked its own detail (`{"replaces": true}`). The
    marker is DATA, not card prose - it is how a card sharing a generic action
    name with ordinary cards is told apart (the voice-training clear is a
    `change_own_config` card, like the voice settings beside it). The prompt
    is never read: it is text a model or outside writer can influence.
    """
    if str(action or "") in _REPLACES_ACTIONS:
        return True
    d = detail
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except (TypeError, ValueError):
            return False
    return isinstance(d, dict) and d.get("replaces") is True


def check(action: str,
          detail: Optional[dict] = None,
          prompt: str = "",
          timeout: Optional[float] = None,
          framework: Optional[dict] = None) -> Verdict:
    """The single entry point. Blocks only for the "ask" tier."""
    detail = detail or {}
    try:
        tiers = _tiers(framework)
        if not tiers:
            # Either the file is gone or every tier failed validation. There
            # is no reading of "no policy" under which a tool call is safe.
            raise RuntimeError("autonomy tier table is empty")
        tier = tiers.get(action, UNKNOWN_TIER)
        # AN ACTION WITH NO RISK ROW MAY NOT RUN WITH NOBODY ASKED (Gemini's
        # ruling Q2, 2026-10-30). risk_for() already gives such an action the
        # worst case it has - permanent and outbound - and this is the other
        # half: whatever [autonomy.tiers] says, an action the risk table does
        # not know is forced to "ask". "never" is stricter than ask and is left
        # exactly as it is. A risk table that cannot be read forces it too.
        #
        # A TOOL-TABLE NAME IS EXEMPT ONLY WHEN THE FILE DOES NOT NAME IT.
        # `_SYNTH_TIERS` holds the TOOLS whose tier `action_for_tool()` sets
        # directly from `_TOOL_ACTIONS` ("calculator" -> auto, "memory_store"
        # -> notify, "git_commit" -> ask). Those are the gate's own per-tool
        # decisions, not actions the risk table classifies - forcing them to
        # ask would card every calculation and every saved memory, which is
        # not what this rule is for. But an owner who writes an explicit
        # [autonomy.tiers] line for one of those names has made it their own
        # action (DEF-021, 2026-10-31): the file wins over the tool table in
        # `_tiers()`, and this rule must agree with that rather than silently
        # skipping the name. So the exemption needs BOTH - the name is in the
        # tool table AND the file has no line for it. Everything else is
        # covered, including an action with no tier line at all (whose
        # fallback used to be loosened by `[autonomy] unknown_action_tier` in
        # the owner's file).
        #
        # Nothing that runs unattended today changes: every action the shipped
        # config sets to "auto" or "notify" has its own row (the nine that did
        # not are added by this patch), so this closes the hole for the NEXT
        # action somebody adds without one.
        try:
            _explicit = _file_tier_names(framework)
        except Exception:
            _explicit = set()
        try:
            _forced = (tier != "never"
                       and not (isinstance(action, str)
                                and action in _SYNTH_TIERS
                                and action not in _explicit)
                       and not risk_for(action)["classified"])
        except Exception:
            _forced = tier != "never"
        if _forced:
            if tier != "ask":
                _audit("gate.unclassified_forced_ask", {"action": action, "was": tier})
            tier = "ask"
    except Exception as exc:
        # Cannot read the policy -> cannot claim the action is permitted.
        _audit("gate.policy_unreadable", {"action": action, "error": str(exc)})
        return Verdict(False, "unknown", action,
                       f"autonomy policy could not be read ({exc})",
                       outcome="refused")

    # The one rule above the tier table: nothing gets to edit the tier table.
    # It reads the action's TARGET - the arguments, the path or key it would
    # write, the model's own tool call - and never the prose on the card,
    # which is what _target_blobs decides between. A card that merely NAMES a
    # protected file is raised like any other card; an action whose target IS
    # one is still refused here, at "never", before any card exists.
    hit = _touches_protected(*_target_blobs(action, detail, prompt))
    if hit:
        _audit("gate.refused_protected", {"action": action, "file": hit})
        return Verdict(False, "never", action,
                       f"this touches {hit}, which no tool may modify; "
                       f"edit it by hand", outcome="refused")

    # Outside text that tried to rush the reader raises the effective tier of
    # whatever comes next. One direction only: this can turn auto into ask, it
    # can never turn ask into auto. Applied after the protected-file check so
    # "never" stays never, and before the tier branches so an auto-tier action
    # that would have run silently stops and asks instead.
    raised = None
    if tier != "never":
        tier, raised = _content_raise(tier, action)

    if tier == "never":
        _audit("gate.refused", {"action": action, "tier": tier, "detail": detail})
        return Verdict(False, tier, action,
                       "this action is set to 'never' in jarvis-framework.toml; "
                       "changing it means editing that file, not asking here",
                       outcome="refused")

    # Any joplin action at all - including a read on the "auto" tier - pins
    # the conversation local. Done before the tier branches so it happens even
    # on the paths that return immediately.
    if "joplin" in action:
        latch_taint(why=action)

    if tier == "auto":
        _audit("gate.auto", {"action": action, "detail": detail})
        return Verdict(True, tier, action, "tier is auto", outcome="auto")

    if tier == "notify":
        _audit("gate.notify", {"action": action, "detail": detail})
        # _redact, not the raw detail. This module's own _redact docstring says
        # the gate "is handed exactly the sensitive part - the recipient of the
        # email, the path of the file, the body of the shell command - so
        # writing `detail` verbatim would turn the audit trail into the leak it
        # exists to detect". That was true of the local audit log and the code
        # honoured it; the push sent the identical dict, verbatim, to a public
        # broker. An ntfy.sh topic is a URL with no authentication: anyone who
        # knows or guesses the string reads every message. On this tier there
        # is no human in the loop at all, so nothing else was going to catch it.
        _push(f"Jarvis did: {action}", risk_for(action)["why"])
        return Verdict(True, tier, action, "tier is notify; you were told after",
                       outcome="notify")

    # TOO LONG TO SHOW IS TOO LONG TO ASK (2026-12-30). A card keeps every word
    # of its request, so a yes covers exactly what was on screen. Refused here,
    # before any row exists, for every caller.
    if card_too_long(detail, prompt):
        _audit("gate.too_long", {"action": action, "tier": tier})
        return Verdict(False, tier, action,
                       "this request is too long to show in full on one card (the "
                       f"most is {MAX_CARD_CHARS:,} characters), so it was not "
                       "asked and nothing was done; split it into smaller parts",
                       outcome="refused")

    # ---- "ask", and anything unrecognised, waits for a human ----
    #
    # ONE CARD PER IDENTICAL REQUEST is guard 1 of the blind-approval ruling
    # (review ruling 8.2, 2026-10-20). Two requests that raise the same
    # restore three times used to queue three cards - the owner then approved
    # the stack once and three restores ran. A request identical to a card
    # that is STILL PENDING reuses that card's id: one card, one decision,
    # nothing auto-approved and nothing suppressed. The SELECT and the INSERT
    # are one BEGIN IMMEDIATE transaction, so two processes raising the same
    # thing at the same moment cannot both miss and both insert.
    reused = False
    waited = None
    waited_until = None
    try:
        _init()
        rid = None
        now = time.time()
        with closing(_connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                rid = _pending_card_id(c, action, detail, prompt)
                reused = rid is not None
                if not reused:
                    rid = uuid.uuid4().hex[:12]
                    # WHEN THIS REQUEST STOPS WAITING (2026-10-28). A caller
                    # that passed its own `timeout=` bounds its own wait;
                    # otherwise the action decides, and None means the four
                    # ceremonies whose flow withdraws the card. This is NOT the
                    # card's lifetime - the read-time sweep is what settles the
                    # card, on this moment plus its grace - it is the last
                    # moment a "yes" can still be carried out, so it is written
                    # on the row and re-read at the decision instead of being
                    # assumed from a clock.
                    waited = timeout_for(action) if timeout is None else timeout
                    waited_until = None if waited is None else now + waited
                    # The digest covers the WHOLE request (F-680-2), and so
                    # does the row: nothing is cut (2026-12-30).
                    target_digest = _pending_target(action, detail, prompt)
                    # `raised` is stored WHOLE too: it is JSON, and JSON cut
                    # mid-string is
                    # not JSON - pending() then serves raised=None and every
                    # client reads that as "not raised", leaving the swipe on
                    # the one card the latch exists to slow down. chip_from()
                    # already bounds every value, and the column is TEXT.
                    c.execute(
                        "INSERT INTO approvals (id,action,tier,detail,prompt,state,"
                        "created,raised,target_digest,waited_until,run)"
                        " VALUES (?,?,?,?,?,'pending',?,?,?,?,?)",
                        (rid, action, tier, json.dumps(detail),
                         prompt or "", now,
                         json.dumps(raised) if raised else None,
                         target_digest, waited_until, RUN_ID))
                c.execute("COMMIT")
            except Exception:
                c.execute("ROLLBACK")
                raise
    except Exception as exc:
        _audit("gate.queue_unavailable", {"action": action, "error": str(exc)})
        return Verdict(False, tier, action,
                       f"approval queue unavailable, so the action is refused ({exc})",
                       outcome="refused")

    if reused:
        # The card this request is identical to is already on screen. Answer
        # THIS caller now, naming it, and run nothing for the duplicate: one
        # card is one action, and approving the stack once must not run three
        # restores. Deliberately not auto-approved either - the person still
        # decides the card; this request simply has nothing new to ask.
        _audit("gate.pending_reused", {"id": rid, "action": action, "tier": tier})
        return Verdict(False, tier, action,
                       "the same request is already waiting for you (card "
                       f"{rid}), so it was not asked twice; approve or deny that "
                       "card and it happens once", rid, outcome="refused")

    _audit("gate.asked", {"id": rid, "action": action, "tier": tier, "detail": detail})
    # An unclassified action is safe (it became "ask") but opaque: you cannot
    # improve the pattern table without knowing what phrasing missed. Recording
    # the prompt is opt-in because it is prompt text, which redaction otherwise
    # keeps off disk entirely.
    if action.startswith("unclassified") and prompt:
        try:
            if fw.load_framework().get("logging", {}).get(
                    "log_unclassified_prompts", False):
                fw.audit_log("gate.unclassified_prompt",
                             {"id": rid, "action": action, "prompt": prompt[:500]})
        except Exception:
            pass
    # The notification is a doorbell, not the content - the same rule the SSE
    # approval event follows. `prompt` is the human-readable request text and
    # can quote an email body or a file path; the fallback to it was the wider
    # of the two leaks, because it is prose rather than a dict of keys.
    # _safe_detail printed the field NAMES and nothing else - "fields: args,
    # tool" - which is safe and tells a person nothing they can act on. The
    # notice says what and why in a sentence, and is safe for the stronger
    # reason: it is built from this module's own tables and never reads the
    # payload at all. _safe_detail stays for callers that have no action name.
    _note = notice_for({"action": action, "raised": bool(raised)})
    _push(_note["title"],
          _note["body"] + f"\n(id {rid}) - open Jarvis to decide")

    # The wait is the row's own `waited_until`, written a few lines above from
    # this request's decision: the shipped wait, the caller's own `timeout=`,
    # or None for the four ceremonies. None is the no-deadline case and must
    # not be read as "already past" (`time.time() < None` raises in Python 3):
    # with no deadline the wait ends when the row does - answered, withdrawn,
    # or replaced.
    deadline = waited_until
    # One connection for the whole wait rather than one per poll.
    watch = None
    try:
        try:
            watch = _connect()
        except Exception:
            watch = None
        # None is the no-deadline case, and it must not be read as "already
        # past" (`time.time() < None` raises in Python 3): with no deadline
        # the wait ends when the row does - answered, withdrawn, or replaced.
        while deadline is None or time.time() < deadline:
            time.sleep(POLL_SECONDS)
            try:
                if watch is None:
                    watch = _connect()
                row = watch.execute(
                    "SELECT state,decided_by FROM approvals WHERE id=?",
                    (rid,)).fetchone()
            except Exception:
                # Drop a connection that has gone bad and try a fresh one next
                # time round, rather than spinning on a dead handle.
                try:
                    if watch is not None:
                        watch.close()
                except Exception:
                    pass
                watch = None
                continue
            if row is not None and row["state"] not in ("pending", "approved", "denied"):
                # Withdrawn, or swept by another process's start-up: the card
                # is not waiting any more, so neither is this. Without this
                # line a card with no deadline would keep polling a row that
                # exists and can never change again.
                break
            if row is None:
                break
            if row["state"] == "approved":
                # owner-check.patch: only an approval this process stamped.
                # Deny needs no stamp - refusing is always the safe direction.
                if not _approval_stamped(rid, action):
                    return _unstamped_approval(rid, tier, action, row)
                _audit("gate.approved", {"id": rid, "action": action,
                                         "by": row["decided_by"]})
                return Verdict(True, tier, action, "approved by a human", rid,
                               outcome="approved")
            if row["state"] == "denied":
                _audit("gate.denied", {"id": rid, "action": action,
                                       "by": row["decided_by"]})
                _propose_constraint_from_denial(action, detail)
                return Verdict(False, tier, action, "denied by a human", rid,
                               outcome="denied")
    finally:
        if watch is not None:
            try:
                watch.close()
            except Exception:
                pass

    # The wait is over without an answer. A human can answer in the gap between
    # the last poll and this read, and that answer is still this request's to
    # honour - the row and the request were the same thing until now.
    #
    # THE ROW IS LEFT 'pending' (2026-10-28), and what settles it is NOT a
    # countdown: no app draws a clock any more. `pending()`'s read-time sweep
    # (`_expire_overdue`) lapses it once `waited_until` plus the same
    # 60-second grace has passed - the moment this request stopped waiting is
    # on the row, so the sweep needs no guess - and `_wait_open()` refuses an
    # approval at the exact moment even before that read lands. The exception
    # is a caller that bounded its OWN wait: a probe leaves nothing behind,
    # because with its wait over there is no request to act on an answer.
    try:
        with closing(_connect()) as c:
            row = c.execute("SELECT state,decided_by,ended FROM approvals WHERE id=?",
                            (rid,)).fetchone()
            if row and row["state"] == "withdrawn":
                # Taken away, not timed out. After Stop everything it is a
                # refusal, so nothing that retries a time-out asks again.
                _audit("gate.wait_ended", {"id": rid, "action": action,
                                           "state": row["ended"]})
                return Verdict(False, tier, action, _ended_words(row["ended"]), rid,
                               outcome=("refused" if row["ended"] == "stopped"
                                        else "timed_out"))
            if row and row["state"] == "approved":
                if not _approval_stamped(rid, action):
                    return _unstamped_approval(rid, tier, action, row)
                _audit("gate.approved", {"id": rid, "action": action,
                                         "by": row["decided_by"], "late": True})
                return Verdict(True, tier, action, "approved by a human", rid,
                               outcome="approved")
            if row and row["state"] == "denied":
                _audit("gate.denied", {"id": rid, "action": action,
                                       "by": row["decided_by"], "late": True})
                _propose_constraint_from_denial(action, detail)
                return Verdict(False, tier, action, "denied by a human", rid,
                               outcome="denied")
            if timeout is not None:
                c.execute("UPDATE approvals SET state='expired', decided=?"
                          " WHERE id=? AND state='pending'", (time.time(), rid))
    except Exception:
        pass
    _audit("gate.wait_finished", {"id": rid, "action": action})
    _settle_later()
    # Refused, because an unanswered request must not run. Recorded as
    # timed_out rather than denied: nobody decided anything here, and a caller
    # that retries on the owner's return is behaving correctly where retrying
    # a denial would not be. The card is a lapse, not a decision: the next
    # queue read takes it off (after the grace), and an approval sent to it
    # before that is refused by _wait_open() with the reason.
    return Verdict(False, tier, action,
                   "nobody answered before the request stopped waiting, so it "
                   "was refused; the card leaves the queue on the next read "
                   "and a late approval is refused with the reason", rid,
                   outcome="timed_out")


def confirm(prompt: str) -> bool:
    """Drop-in for OpenJarvis's `confirm_callback=lambda _prompt: True`.

    Same signature, same return type, but it consults the policy and waits
    for a human when the policy says to. An unrecognised prompt maps to
    "unclassified_action", which is not in [autonomy.tiers] and therefore
    resolves to UNKNOWN_TIER - "ask". So the worst case of a bad guess is an
    extra confirmation, never a silent execution.
    """
    action, confident, detail = _classify_prompt(prompt)
    v = check(action, detail, prompt=prompt)
    if not v.allowed:
        print(f"  [gate] refused {action}: {v.reason}", file=sys.stderr, flush=True)
    return v.allowed


def _classify_prompt(prompt: str) -> tuple[str, bool, dict]:
    """Turn OpenJarvis's confirmation prompt into (action, confident, detail).

    The detail dict is what the human sees on the approval card. The first
    version passed {"classified": true} - which the HUD then rendered INSTEAD
    of the prompt, so a person approving `rm -rf ~/Documents` was shown a
    boolean. What they need is the tool and its arguments.
    """
    m = _TOOL_PROMPT.search(prompt or "")
    if m:
        name, raw_args = m.group(1), m.group(2).strip()
        action, confident = action_for_tool(name, raw_args)
        return action, confident, {"tool": name, "args": raw_args[:1500]}
    action, confident = action_for_prompt(prompt)
    return action, confident, {"prompt": (prompt or "")[:1500]}


def gate_tool(name: str, params: Any) -> Optional[str]:
    """The hook for ToolExecutor.execute: every tool, by name, before it runs.

    Returns None to allow, or a refusal message to hand back as the tool's
    result. This is the entry point that closes the two structural gaps the
    audit found: OpenJarvis only asked for confirmation on three of its ~50
    tools, and the agent the HUD talks to was built with no confirmation
    callback at all - so the tier table governed almost nothing on the path
    that mattered. Called from inside execute(), it sees every call.
    """
    action, _ = action_for_tool(name, params)
    # THE WHOLE ARGUMENTS REACH THE SCAN; the stored copy stays bounded
    # (DEF-012, 2026-10-18). This used to cut the prompt at 1,500 characters,
    # so a protected target past that point was never scanned and the action
    # came back as an ordinary card. The gate's own check() still writes at
    # most 2,000 characters of the line on the approvals row, so what is
    # RECORDED does not grow without limit - only what is READ.
    raw_args = (params if isinstance(params, str)
                else json.dumps(params, default=str))
    detail = {"tool": name, "args": raw_args[:1500]}
    v = check(action, detail, prompt=f"tool {name} {raw_args}")
    if v.allowed:
        return None
    if v.timed_out:
        # Said differently from a denial ON PURPOSE. This string goes back to
        # the model as the tool result, and "denied" tells it to find another
        # way - which, for a tool the owner would have approved, means working
        # around a gate that was never actually answered. "Nobody was there"
        # tells it the truth and tells it what to do instead.
        return (f"Not run: {name} needed your approval and nobody answered in "
                f"time, so it was refused. Nothing was decided - ask again "
                f"when the owner is at the machine.")
    return (f"Refused by the autonomy gate: {name} is tier '{v.tier}' "
            f"({v.action}) - {v.reason}")


# --------------------------------------------------------------------------
#   Taint latch
# --------------------------------------------------------------------------
# The privacy rule says a turn that touched personal material stays on the
# local model. The proxy enforces that by scanning the message payload - but
# the proxy only sees what the client sends it, and a tool result that
# OpenJarvis keeps in its own context never arrives. The gate DOES see the
# tool call, so this is where the fact gets recorded.
#
# It is deliberately a GLOBAL latch rather than a per-conversation one: there
# is no conversation id in the payload to key on, and for a single-user local
# assistant the over-approximation is the right way to be wrong. After a
# Joplin read, everything stays local for taint_latch_minutes. The cost is
# some public questions answered by the local model; the alternative cost is
# personal material reaching a cloud lane.

#: The process-local copy of the latch (security audit 2026-10-18, I6). The
#: database row is the latch; this is what keeps a private read from becoming
#: a cloud lane when the row cannot be WRITTEN - the old code returned False
#: from that except, i.e. created no latch at all. taint_active() already
#: fails closed when the row cannot be READ; this makes latch_taint() fail
#: closed too. In memory only: a restart loses it, and the next private read
#: sets it again.
_TAINT_FALLBACK_UNTIL = 0.0
_TAINT_FALLBACK_WHY = ""


def _latch_in_memory(seconds: float, why: str) -> None:
    """Keep the latch in this process, never shorter than one already held."""
    global _TAINT_FALLBACK_UNTIL, _TAINT_FALLBACK_WHY
    try:
        until = time.time() + max(0.0, float(seconds))
    except Exception:
        until = time.time() + 30.0 * 60.0
    if until > _TAINT_FALLBACK_UNTIL:
        _TAINT_FALLBACK_UNTIL = until
        _TAINT_FALLBACK_WHY = str(why or "")[:200]


def _memory_taint_active() -> bool:
    return _TAINT_FALLBACK_UNTIL > time.time()


def latch_taint(minutes: Optional[float] = None, why: str = "") -> bool:
    if minutes is None:
        try:
            minutes = float(_cfg("notes.joplin", "taint_latch_minutes", 30) or 30)
        except Exception:
            minutes = 30.0
    try:
        seconds = max(0.0, float(minutes)) * 60.0
    except Exception:
        seconds = 30.0 * 60.0
    try:
        _init()
        until = time.time() + seconds
        with closing(_connect()) as c:
            row = c.execute("SELECT until FROM taint WHERE key='conversation'").fetchone()
            if row and row["until"] > until:
                _latch_in_memory(row["until"] - time.time(), why)
                return True                   # never shorten an existing latch
            c.execute("INSERT INTO taint (key, until, why) VALUES ('conversation',?,?) "
                      "ON CONFLICT(key) DO UPDATE SET until=excluded.until, why=excluded.why",
                      (until, why[:200]))
        try:
            _audit("gate.taint_latched", {"minutes": minutes, "why": why})
        except Exception:
            pass
        return True
    except Exception:
        # FAIL CLOSED (I6): a latch that could not be written still latches, in
        # this process. The old `return False` was a fail-open: the read that
        # set it was not private any more for anything reading the latch.
        _latch_in_memory(seconds, why)
        return True


def taint_active() -> bool:
    """True while the latch holds. A failure to read it returns True, because
    the safe answer to "is this conversation private?" when you cannot tell is
    yes. A latch this process could not write (latch_taint's fallback) also
    counts (security audit 2026-10-18, I6)."""
    if _memory_taint_active():
        return True
    try:
        _init()
        with closing(_connect()) as c:
            row = c.execute("SELECT until FROM taint WHERE key='conversation'").fetchone()
        return bool(row and row["until"] > time.time())
    except Exception:
        return True


def clear_taint() -> bool:
    global _TAINT_FALLBACK_UNTIL, _TAINT_FALLBACK_WHY
    _TAINT_FALLBACK_UNTIL = 0.0
    _TAINT_FALLBACK_WHY = ""
    try:
        _init()
        with closing(_connect()) as c:
            c.execute("DELETE FROM taint WHERE key='conversation'")
        _audit("gate.taint_cleared", {})
        return True
    except Exception:
        return False


def confirm_auto(prompt: str) -> bool:
    """THIS NO LONGER BYPASSES ANYTHING. It is `confirm` with a warning.

    What it used to be, and why that was wrong
    ------------------------------------------
    It existed for OpenJarvis call sites like

        if auto_approve:
            executor._confirm_callback = lambda _prompt: True

    behind a `--auto-approve` CLI flag, and its own docstring argued that
    routing those through the gate "would silently redefine a documented
    flag". So it returned True for tiers auto, notify AND **ask**, refusing
    only `never`.

    That is an approve-all. Not by analogy - by definition. `ask` means a
    human decides one action at a time, and this granted every future,
    unnamed `ask` action for the life of the process on the strength of one
    flag typed once. docs/ARCHITECTURE.md invariant 3 is "No auto-approve
    anywhere, and no approve-all control anywhere. One action, one decision.
    Do not build one." This was one, and it shipped inside the module that
    enforces the rule.

    It had zero callers, which is the only reason it never granted anything.
    A blanket grant with no caller is still a blanket grant: the next person
    to wire up `--auto-approve` would have found it sitting here looking
    intended, with a docstring explaining why it was fine.

    Found by `test_gate_outcome.t_there_is_still_no_approve_all`, on that
    test's first run. docs/PEERS.md is the reason that test exists: every
    comparable project ships a blanket grant, and cline's docs still describe
    auto-approve toggles their UI removed months earlier. A prose claim about
    code goes stale, or is wrong from the start. This one was wrong from the
    start.

    What it is now
    --------------
    A delegation to `confirm`, so the symbol still resolves - anything on the
    owner's machine that wired it up keeps working, it just asks. The flag
    becomes a no-op rather than a bypass, and says so on stderr once, because
    a flag that silently stopped working is its own kind of lie.

    The old docstring's objection stands and is answered rather than ignored:
    yes, this redefines a documented flag. The flag's documentation is not the
    authority here; the invariant is. A tool that asks when you told it not to
    is a nuisance. A tool that acts when you would have said no is the thing
    the gate exists to prevent.
    """
    global _AUTO_FLAG_WARNED
    if not _AUTO_FLAG_WARNED:
        _AUTO_FLAG_WARNED = True
        print("  [gate] --auto-approve does not skip approvals in Jarvis. "
              "Every 'ask' action still waits for you, one at a time. "
              "See docs/ARCHITECTURE.md invariant 3.",
              file=sys.stderr, flush=True)
    _audit("gate.auto_flag_ignored", {"prompt_len": len(prompt or "")})
    return confirm(prompt)


# Printed once per process, not once per call: a flag that is set stays set,
# and a warning on every tool call would train the reader to ignore it.
_AUTO_FLAG_WARNED = False


# --------------------------------------------------------------------------
#   The other side: what the HUD endpoints call
# --------------------------------------------------------------------------

def pending() -> list[dict]:
    """Every waiting approval, each carrying what it costs to get wrong.

    risk is attached here rather than stored on the row so that refining the
    classification improves every pending item at once, including ones queued
    before the refinement existed.
    """
    _init()
    with closing(_connect()) as c:
        # A card whose request has stopped waiting is not waiting for anybody,
        # even while its row still says 'pending' (see _expire_overdue).
        # Settle that BEFORE the SELECT, so no client - the phone's Approvals
        # list, the desktop's three surfaces, the HUD - is handed a live
        # Approve that a late tap can only answer 409. This is #965's rule,
        # kept: no card shows a countdown any more, and a request that has
        # finished still takes its card off the queue on the next read.
        _expire_overdue(c)
        rows = c.execute(
            "SELECT id,action,tier,detail,prompt,created,raised,waited_until"
            " FROM approvals"
            " WHERE state='pending' ORDER BY created").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["risk"] = risk_for(d.get("action", ""))
        # Computed here rather than in each client, so the phone and the
        # desktop cannot word the same warning two different ways - and so
        # there is one place to audit what a notification may contain.
        d["notice"] = notice_for(d)
        # Guard 2 (review ruling 8.2): whether approving this card
        # REPLACES or deletes what is already on the PC. Both apps draw
        # the warning heading and ask a second, explicit confirmation
        # for these; every other card is unchanged.
        d["replaces"] = replaces_for(d.get("action", ""), d.get("detail"))
        # The words the guard draws (review ruling 8.1): category, heading and
        # the honest one-line consequence, from the ONE words module. Ordinary
        # cards carry None/"" so a client never has to guess.
        _kinds = replaces_words_for(d.get("action", ""), d.get("detail"))
        d["replaces_kind"] = _kinds.get("kind")
        d["replaces_heading"] = _kinds.get("heading", "")
        d["replaces_note"] = _kinds.get("note", "")
        # THE TIMER ON A CARD WITH A LIMITED TIME (2026-10-30). The owner's
        # ruling: "if there is a card with a limited time of any kind, be sure
        # to put the timer on it". So a routine card whose REQUEST is still
        # waiting is sent the seconds it has left, and every screen counts
        # them down in plain words - the app-builder card that ran out on him
        # twice without a clock is exactly the case this closes.
        #
        # WHAT IT COUNTS, AND WHY IT IS `waited_until` AND NOT A CARD DEADLINE.
        # The 2026-10-28 ruling is not weakened: the card still has no time
        # limit of its own, and nothing is refused because a countdown reached
        # zero. The number is the request's own last moment, the one the
        # read-time sweep and the late-approval 409 already use, so the clock on
        # the screen and the refusal behind it are the same moment - a timer
        # that promised longer than the gate honours would be worse than none.
        #
        # THE 60-SECOND GRACE IS NOT SHOWN. The row survives `waited_until` by
        # up to a minute before the next read settles it, but no request can act
        # on it any more, and a countdown that reached zero and then kept
        # counting would say the opposite of what the gate does. So the field is
        # sent only while `waited_until` is still in the future: past it the
        # clients draw the same card with no clock, as they already do for a
        # ceremony card - approval-expiry.patch's own "0 means expired now"
        # reason is the same one.
        #
        # NEVER 0 and NEVER NEGATIVE: both apps read 0 as "expired now". The
        # remainder is rounded UP, so a fraction of a second left reads "1s
        # left" rather than making the field vanish a second early.
        #
        # NOTHING FOR A CEREMONY CARD (`waited_until` NULL: pairing a device, an
        # approval key, a restore) and nothing for a row whose request has
        # already stopped waiting - an absent field is "no timer", which both
        # clients have drawn that way since 2026-10-23. `waited_until` itself is
        # dropped before the row is returned: the screens are told how long is
        # left, never the PC's own clock reading.
        _waited = d.pop("waited_until", None)
        if _waited is not None:
            try:
                _secs_left = float(_waited) - time.time()
            except (TypeError, ValueError):
                _secs_left = 0.0
            _whole = int(_secs_left)
            if _secs_left > _whole:
                _whole += 1
            if _whole >= 1:
                d["expires_in"] = _whole
        # Why this is being asked about at all, when the table said otherwise.
        # A card shows this instead of a coloured dot: the reason is the thing
        # that changes the decision.
        raw = d.pop("raised", None)
        d["raised"] = None
        if raw:
            try:
                d["raised"] = json.loads(raw)
            except Exception:
                d["raised"] = None
        # WHAT THE CARD SHOWS BEYOND ITS WORDS (2026-11-06, ruling PR 2): the
        # hidden bytes and padding in its text (Hermes borrow #1), and what it
        # costs when it can spend money (borrow #7). Both sit HERE, after the
        # `raised` block and before the row is returned, rather than next to
        # `expires_in` where they were first written - and the position is not
        # taste. Three later patches in the stack (no-expiry-cards,
        # no-deadline-cards and show-card-timer) rewrite the lines directly
        # above and each hunk ENDS on the "# Why this is being asked" comment;
        # a block inserted between that comment and the `expires_in` lines
        # breaks all three when their own suites apply them to this base with
        # `git apply`. Nothing above changes `detail` or `prompt`, so the order
        # the fields are attached in makes no difference to what a card says.
        #
        # HIDDEN BYTES. A card's text can quote a name from a file, an email, a
        # web page or a `.zip` - text the owner did not write. Unicode's
        # zero-width and bidirectional controls are invisible on screen and can
        # make a sentence read one way while a search or a model reads another
        # (the "Trojan Source" class: `U+202E` reverses the run after it). The
        # detector is DETERMINISTIC: it names the code point and where it is,
        # and it never rewrites the card. What the card SAYS is unchanged - a
        # bad character is reported, not deleted, so the owner can still see the
        # exact request. The apps draw one warning pill. A clean card's text
        # gives []; `hidden_bytes_more` is the number the cap left out, so a
        # hostile line with thousands is counted rather than quietly truncated.
        _rows = hidden_bytes(card_text(d.get("detail"), d.get("prompt")))
        d["hidden_bytes"] = _rows[:MAX_HIDDEN_ROWS]
        if len(_rows) > MAX_HIDDEN_ROWS:
            d["hidden_bytes_more"] = len(_rows) - MAX_HIDDEN_ROWS
        # WHAT IT COSTS. Absent for every card that cannot spend money, so an
        # ordinary card never carries a field it has no use for.
        _cost = cloud_cost(d.get("action", ""), d.get("detail"))
        if _cost is not None:
            d["cost"] = _cost
        out.append(d)
    return out


def decide(request_id: str, approved: bool, by: str = "hud") -> bool:
    """Record one answer. False if the id is unknown, already settled, or - for
    an APPROVE - when no request is waiting to act on it any more.

    THE DECISION-TIME REVALIDATION (2026-10-28). A card can still be on screen
    after its request has stopped waiting - until the next read settles it - so
    a tap can arrive after that moment; it must not be recorded as a yes that
    nothing will carry out. `_wait_open()` is the check: the row's own
    `waited_until` against this PC's clock.

    A DENY never needs it. Refusing is the safe direction, it approves
    nothing, and clearing an old card with Deny is exactly what the
    no-deadline ruling expects the owner to be able to do.
    """
    _init()
    with closing(_connect()) as c:
        if approved:
            row = c.execute("SELECT action, waited_until, run FROM approvals"
                            " WHERE id=? AND state='pending'",
                            (request_id,)).fetchone()
            if row is None or not _wait_open(row):
                return False
        # Once decided, the prompt and detail have done their job. Keeping a
        # verbatim shell command or recipient list in this table for ever
        # would make it the unredacted twin of the audit log.
        cur = c.execute(
            "UPDATE approvals SET state=?, decided=?, decided_by=?,"
            " prompt=NULL, detail=NULL"
            " WHERE id=? AND state='pending'",
            ("approved" if approved else "denied", time.time(),
             str(by or "hud")[:64], request_id))
        return cur.rowcount > 0


def still_waiting(request_id: str) -> bool:
    """Whether a request can still act on this card's answer. READ ONLY.

    The question `jarvis_owner_check.approve_check()` asks before it raises a
    Windows Hello prompt or stamps an approval: a card that is past its
    request's wait must be refused in plain words and taken off the list, not
    approved into nothing. Since 2026-10-28 a card can outlive its request, so
    this is the answer that keeps "approved" and "nothing ran" from appearing
    on two screens at once.

    False for an unknown id, an already-decided row, and a row whose request
    can no longer act on it (see `_wait_open`). A DENY does not ask this:
    refusing is always safe.
    """
    _init()
    try:
        with closing(_connect()) as c:
            row = c.execute("SELECT action, waited_until, run FROM approvals"
                            " WHERE id=? AND state='pending'",
                            (request_id,)).fetchone()
    except Exception:
        return False
    return row is not None and _wait_open(row)


def _ended_words(ended: Any) -> str:
    return ENDED_WORDS.get(str(ended or ""), ENDED_WORDS["withdrawn"])


def closed_words(request_id: str) -> str:
    """Why a yes to this card can do nothing, in one plain sentence, or "".

    For a card that was taken away, or one left by an earlier run. "" for a
    card that is live, unknown, answered or simply out of time: those keep the
    sentences they already had. READ ONLY.
    """
    _init()
    try:
        with closing(_connect()) as c:
            row = c.execute("SELECT state, ended, run FROM approvals WHERE id=?",
                            (str(request_id or "")[:64],)).fetchone()
    except Exception:
        return ""
    if row is None:
        return ""
    if row["state"] == "withdrawn":
        return _ended_words(row["ended"])
    if row["state"] == "pending" and row["run"] != RUN_ID:
        return ENDED_WORDS["restarted"]
    return ""


def withdraw(request_id: str, why: str = "") -> bool:
    """Take a card off the list because the work it asked about is gone.

    Not a decision - nobody said yes or no - so it is never recorded as a
    denial: a denial is an answer, it proposes a memory rule, and inventing one
    would be putting words in the owner's mouth. Since 2026-12-30 it is not
    recorded as a time-out either, unless the card's own time really had run
    out: the state is 'withdrawn', with why in `ended` (ENDED_WORDS), and the
    waiter it wakes is given those words. What this adds is the one thing a card with NO clock cannot do for
    itself: the four ceremonies have no `waited_until`, so no read-time sweep
    will ever take one off, and a pairing or approval-key card whose session
    was cancelled or replaced would sit in the list for ever, answerable but
    never answerable-to-anything. The pairing and approval-key flows call it
    when their session is cancelled or replaced, and `jarvis_owner_check`
    calls it when a late approval finds no request.

    The waiting thread polls the row, so the UPDATE below ends its wait on the
    next tick, exactly as a lapse does. Returns False for an unknown id or one
    already decided, so a cancel after the fact changes nothing. Called
    through getattr by jarvis_devices.py, so a backend without this patch
    keeps working exactly as it did.
    """
    _init()
    with closing(_connect()) as c:
        gone = _take_away(c, "withdrawn", "id=?", (request_id,)) > 0
    if gone:
        _audit("gate.withdrawn", {"id": request_id, "why": why})
    return gone


def _take_away(c: sqlite3.Connection, ended: str, where: str, args: tuple) -> int:
    """End the waiting cards matching `where`. Returns how many were ended.

    One card per row changed, so the number said to the owner is the number
    that really went. A card whose own time had already run out is recorded as
    that ('expired'); the table's trigger erases the words of both.
    """
    now = time.time()
    late = "(waited_until IS NOT NULL AND waited_until <= ?)"
    return c.execute(
        f"UPDATE approvals SET decided=?,"
        f" ended=CASE WHEN {late} THEN NULL ELSE ? END,"
        f" state=CASE WHEN {late} THEN 'expired' ELSE 'withdrawn' END"
        f" WHERE state='pending' AND {where}",
        (now, now, ended, now, *args)).rowcount


def withdraw_all(why: str = "") -> int:
    """Stop everything takes every waiting card away. Returns how many.

    It approves and denies nothing (jarvis_stop_all.py calls it, and says the
    number). Cards whose time had already run out are settled first, so they
    are not counted as cards the owner still had waiting.
    """
    _init()
    with closing(_connect()) as c:
        _take_away(c, "stopped", "waited_until <= ?", (time.time(),))
        n = _take_away(c, "stopped", "1=1", ())
    if n:
        _audit("gate.withdrawn_all", {"count": n, "why": why})
    return n


def clear_earlier_runs() -> int:
    """Take away the cards an earlier run left waiting. Returns how many.

    FOR THE SERVER ALONE, once, at its own start (jarvis_card_life.py, which
    first makes sure no other server is running). A second program calling this
    would clear cards a live server is waiting on.
    """
    _init()
    with closing(_connect()) as c:
        n = _take_away(c, "restarted", "COALESCE(run,'') <> ?", (RUN_ID,))
    if n:
        _audit("gate.cleared_at_start", {"count": n})
    return n


def _settle_later() -> None:
    """Take an unanswered card off the list a minute from now, so its words are
    erased even when no app is open to read the queue."""
    path = DB_PATH

    def settle() -> None:
        try:
            if DB_PATH == path and path.is_file():
                with closing(_connect()) as c:
                    _expire_overdue(c)
        except Exception:
            pass                              # the next read settles it

    timer = threading.Timer(61.0, settle)
    timer.daemon = True
    timer.start()


def history(limit: int = 50) -> list[dict]:
    _init()
    with closing(_connect()) as c:
        rows = c.execute(
            "SELECT id,action,tier,state,created,decided,decided_by,ended"
            " FROM approvals ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for row in rows:
        d = dict(row)
        # Why a card was taken away, and the sentence both apps show for it.
        d["ended"] = d.get("ended") or ""
        d["ended_words"] = _ended_words(d["ended"]) if d["state"] == "withdrawn" else ""
        out.append(d)
    return out


# --------------------------------------------------------------------------
#   Push (optional)
# --------------------------------------------------------------------------

NTFY_TOPIC = os.environ.get("JARVIS_NTFY_TOPIC", "").strip()
# No default destination. "https://ntfy.sh" used to be the fallback, so an
# owner who set only a topic - which is all the setup notes ever asked for -
# had every card title posted to a public broker they never chose. Rule 1
# says private things stay on this PC, and a place the owner did not pick is
# not one they agreed to. Empty means NOWHERE: set this to your own ntfy (or
# whichever service you chose) to have phone alerts again.
NTFY_SERVER = os.environ.get("JARVIS_NTFY_SERVER", "").rstrip("/")


def _safe_detail(detail: dict, limit: int) -> str:
    """What may be written into a push body. Never the values.

    This is NOT `json.dumps(_redact(detail))`, and the difference is the whole
    point. `_redact` opens with

        if not fw.load_framework().get("logging", {}).get(
                "redact_private_content_in_logs", True):
            return detail

    so a key named for LOGS - which someone might plausibly switch off while
    debugging something on their own machine - would also switch off redaction
    on a path that posts to a public, unauthenticated broker. Those are not the
    same decision and must not share a switch: an on-disk log is behind the
    file system, an ntfy.sh topic is behind a guess.

    So this redacts unconditionally, and it keeps only the KEYS. _redact keeps
    the shape, which is right for an audit trail you can read later; a push
    body needs less than that. It also avoids json.dumps, so a value that will
    not serialise cannot raise on a path whose whole promise is that it cannot
    break the gate.
    """
    try:
        keys = sorted(str(k) for k in (detail or {}))
    except Exception:
        return "(details withheld)"
    if not keys:
        return "(no details)"
    return ("fields: " + ", ".join(keys))[:limit]


def _push(title: str, body: str) -> None:
    """Best effort, and deliberately not on the critical path: a phone that
    cannot be reached must not stop the desktop HUD from asking.

    Callers must pass an ALREADY REDACTED body - use _safe_detail above. This
    function cannot redact for itself: it takes a string, by which point the
    shape is gone. The rule lives at the two call sites and this docstring
    exists to keep it there.

    WHERE IT GOES: NOWHERE, unless the owner set BOTH JARVIS_NTFY_TOPIC (which
    channel) and JARVIS_NTFY_SERVER (where that channel lives). The server
    used to default to ntfy.sh - a public broker whose topic name is the only
    secret, travelling in a URL, so anyone who guesses it subscribes. That is
    fine for "something is waiting" and wrong as the default, because it means
    the owner never chose a destination at all.
    """
    # Both, or nothing. A topic with no server is a channel with no
    # destination, and the old default quietly supplied one.
    if not NTFY_TOPIC or not NTFY_SERVER:
        return
    # Never while the conversation is latched local. The latch exists because
    # private content is in play; a push is egress to a third party, which is
    # the exact thing the latch is refusing. Fails closed: taint_active()
    # returns True when it cannot read its own database.
    try:
        if taint_active():
            return
    except Exception:
        return

    # Lockdown (jarvis_asks_first.py): "every way out of this PC asks first, or
    # stops". A push is a message to a server the owner chose and nothing asks
    # first on this path, so while Lockdown is on it STOPS. The card still waits
    # on the PC and in both apps; only the doorbell is silenced. Fails closed:
    # a Lockdown file that cannot be read already counts as ON, and any other
    # error here counts as ON too. A PC with no jarvis_asks_first.py has no
    # Lockdown to honour.
    try:
        import jarvis_asks_first as _asks_first
    except ImportError:
        _asks_first = None
    try:
        if _asks_first is not None and _asks_first.lockdown_on():
            return
    except Exception:
        return

    def send():
        try:
            import urllib.request
            req = urllib.request.Request(
                f"{NTFY_SERVER}/{NTFY_TOPIC}",
                data=body.encode("utf-8"),
                headers={"Title": title[:120], "Priority": "high"},
                method="POST")
            urllib.request.urlopen(req, timeout=5).close()
        except Exception:
            pass

    threading.Thread(target=send, daemon=True).start()


# --------------------------------------------------------------------------
#   python jarvis_gate.py --review
# --------------------------------------------------------------------------

def review(days: int = 7) -> int:
    """What the gate has been doing, and where its classifier is guessing.

    The classifier failing is not a security problem - an unclassified action
    becomes "ask". It is a NUISANCE problem, and nuisance is how approval
    systems die: asked about everything, you stop reading and start clicking.
    So this reports which phrasings it could not place, to be turned into
    patterns.
    """
    import collections
    import datetime as _dt
    try:
        cfg = fw.load_framework().get("logging", {})
        log_dir = Path(os.path.expanduser(cfg.get("log_directory", str(fw.LOG_DIR))))
    except Exception:
        log_dir = Path(fw.LOG_DIR)
    if not log_dir.is_dir():
        print(f"  No log directory at {log_dir}")
        return 1

    cutoff = _dt.date.today() - _dt.timedelta(days=days)
    events, actions, unclassified = collections.Counter(), collections.Counter(), []
    for f in sorted(log_dir.glob("*.jsonl")):
        try:
            if _dt.date.fromisoformat(f.stem) < cutoff:
                continue
        except ValueError:
            pass
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            ev = rec.get("event", "")
            if not ev.startswith("gate."):
                continue
            events[ev] += 1
            d = rec.get("detail") or {}
            if d.get("action"):
                actions[(d["action"], ev.split(".", 1)[1])] += 1
            if ev == "gate.unclassified_prompt" and d.get("prompt"):
                unclassified.append(d["prompt"])

    if not events:
        print(f"  No gate activity in the last {days} days.")
        return 0
    print(f"\n  Gate activity, last {days} days ({log_dir})\n")
    for ev, n in events.most_common():
        print(f"    {n:5}  {ev}")
    print("\n  By action:\n")
    for (act, outcome), n in actions.most_common(20):
        print(f"    {n:5}  {act:28} {outcome}")

    asked = sum(n for (a, o), n in actions.items() if o == "asked")
    unk = sum(n for (a, o), n in actions.items()
              if o == "asked" and a.startswith("unclassified"))
    if asked:
        print(f"\n  {unk}/{asked} of the prompts you were asked about could not be "
              f"classified ({unk * 100 // asked}%).")
        if unk and not unclassified:
            print("  Set log_unclassified_prompts = true in [logging] to see which")
            print("  phrasings, then come back here. Turn it off again afterwards.")
    if unclassified:
        print("\n  Prompts the classifier could not place - add patterns for the")
        print("  recurring ones to _ACTION_PATTERNS in this file:\n")
        for p, n in collections.Counter(unclassified).most_common(25):
            print(f"    {n:3}x  {p[:96]}")
    print()
    return 0

# --------------------------------------------------------------------------
#   github-tools.patch (2026-11-03, extended 2026-11-10, by wave 16B and by the
#   2026-11-10 22:30/23:00 rulings) - the seventeen GitHub tools, and FOURTEEN
#   actions
# --------------------------------------------------------------------------
# The owner's decision of 2026-11-03: Jarvis may READ his GitHub (repositories,
# open pull requests, issues, CI status, one file) and take three small ACTIONS
# (comment, open an issue, re-run a workflow) - each action behind its own card.
# The owner's decision of 2026-11-10 (Gemini ruling Q1, "Everything at once")
# added the read-only PR cockpit and two more carded actions: one merge-commit-
# only merge pinned to the head sha the card showed, and one fix-and-push into
# an isolated scratch folder that pushes to the pull request's own branch.
# Wave 16B (2026-11-10) added the eighth action, `github_fix_write`: the fix
# tool's "write" stage, which changes ONE file inside that same isolated copy and
# makes ONE commit there, with no token and no socket.
# The 2026-11-10 22:30 ruling's Step 2 (full parity with DeepSeek) added five
# more carded writes - `github_open_pr`, `github_workflow`,
# `github_issue_labels`, `github_edit_pr` and `github_pr_review` - and the full
# pull-request read `github_pr_detail`, which is decided under `github_inspect`
# like the other reads. The absolute bans that
# remain: force-push, squash-merge, rebase-merge, admin bypass, auto-merge,
# bypassing required checks, pushing directly to main/master/release/*, and
# deleting or closing a repository or a branch; a formal APPROVE review, closing
# an issue, editing a comment, dispatching a workflow and gists stay permanently
# banned too.
#
# WHY IT SITS HERE, IN THE MIDDLE OF THE FILE, AND NOT AT THE END OF IT: two
# measured reasons, and the second is a break this patch caused before it moved.
#
#   * The end of this file is `web-search-grant.patch`'s own block, and its last
#     hunk ends at EOF. `git apply -R` needs that hunk's whole post-image (three
#     context lines plus the block) to be contiguous AND to end at the last byte
#     of the file, so anything inserted after those three context lines makes
#     the reversal fail - which is what happened when this patch first appended
#     its block after it (backend/test_web_search_grant.py caught it), and the
#     published base could no longer be reversed and re-applied byte for byte.
#   * `unknown-risk-approvable.patch` has to stay the LAST writer of
#     jarvis_gate.py so its own reversal cannot be disturbed
#     (backend/test_gate_unknown_risk.py enforces it, with no whitelist), so a
#     new gate patch must sit before it. This one sits immediately after
#     `web-search-grant.patch`.
#
# It anchors on the owner's own text - the end of `review()` and the opening of
# the `if __name__` block, which no patch writes - so backend/_stack.py's walk
# materialises those five lines instead of reading them. That is the honest case
# its RATCHET records, and `no-expiry-cards.patch`, `no-deadline-cards.patch` and
# `unknown-risk-approvable.patch` pay exactly the same one.
#
# Both `.update` calls run at import, before any `check()`.
#
# WHY NOT REUSE `github_read`: that action is the scheduled look a "tell me
# when" GitHub watch makes, and it is `"auto"` in the shipped settings so a look
# every ten minutes is not a card every ten minutes. These tools are looks ON
# DEMAND, at a moment the model chose, each one sending the owner's GitHub
# token out - so they are their own action, `github_inspect`, at `"ask"`. They
# are also in `jarvis_agent.NEEDS_A_PERSON`, so a loosened tier still asks.
_TOOL_ACTIONS.update({
    # `action_for_tool` needs these, or every one of the ten answers
    # "unclassified_tool": fail-safe (that asks too), but the card would not be
    # the card the tool raises, and the Reach page would call it unclassified.
    "github_list": "github_inspect",
    "github_read_file": "github_inspect",
    "github_ci_status": "github_inspect",
    # The read-only PR cockpit (2026-11-10) is a READ, so it is decided under the
    # same read action as the other three - never under the merge it suggests.
    "github_pr_scan": "github_inspect",
    # The full pull-request read of the 22:30 ruling's Step 2 (2026-11-10): five
    # fixed GETs, so a read, decided under the same read action.
    "github_pr_detail": "github_inspect",
    # github_search (Q3/Q4, 2026-11-11) hands the gate its OWN action name -
    # `_github_search_action_name()`: `github_search_run` with no token saved,
    # `github_search_run_authenticated` with one. Both are actions of their own
    # so their `auto` tier lines can be found and switched off; with no entry
    # here `action_for_tool()` answers "unclassified_tool" and the card is
    # never the one the tool raises.
    "github_search_run": "github_search_run",
    "github_search_run_authenticated": "github_search_run_authenticated",
    "github_comment": "github_comment",
    "github_open_issue": "github_open_issue",
    "github_rerun_workflow": "github_rerun_workflow",
    # The one CREATE (2026-11-09, the owner's "create a repository called
    # Fitness Band"): one new, empty repository on his own account. Its own
    # action, so its card says "create a repository" rather than reading as
    # "open an issue".
    "github_create_repo": "github_create_repo",
    # The two carded writes of 2026-11-10. Each is its own action: a card that
    # read "read your GitHub" for a merge would be a lie, and the tier that
    # governs a merge has to be the line the owner can find.
    "github_merge_pr": "github_merge_pr",
    "github_fix_and_push": "github_fix_and_push",
    # Wave 16B (2026-11-10): the fix tool's own "write" stage, decided under its
    # OWN action so its card says "write one file in the scratch copy" rather
    # than "push a fix". The name passed to the gate here is an ACTION name, not
    # a tool name - the tool is still `github_fix_and_push`, and its own
    # `gate_lookup_name` picks this one only for stage "write". The line is
    # needed because `action_for_tool` answers "unclassified_tool" for a name it
    # does not know, and an unclassified action would raise a card that says
    # nothing true about what is being changed.
    "github_fix_write": "github_fix_write",
    # The five carded writes of the 22:30 ruling's Step 2 (2026-11-10). Each is
    # its own action: the card has to say what it really is, and the tier line
    # has to be the one the owner can find and switch off.
    "github_open_pr": "github_open_pr",
    "github_workflow": "github_workflow",
    "github_issue_labels": "github_issue_labels",
    "github_edit_pr": "github_edit_pr",
    "github_pr_review": "github_pr_review",
    # Closing/reopening ONE issue (the owner's 2026-11-10 23:00 decision, which
    # overturned the old absolute ban on close_issue for this one carded
    # action). Its own action, so its card says "close or reopen an issue"
    # rather than "open an issue".
    "github_issue_state": "github_issue_state",
})
_RISK.update({
    # Reading only. Reversible "yes" and reach "outbound" is the same pair
    # `github_read`, `page_read` and `news_read` already carry: nothing on
    # GitHub changes, but the request leaves this PC, so it is never "local".
    "github_inspect": ("yes", "outbound", "reads your own GitHub through the token saved on this PC, on a fixed api.github.com address; nothing on GitHub changes"),
    # github_search's own two actions (Q3/Q4, 2026-11-11). A library search is
    # a read, so "yes"/"outbound" is the same pair `github_inspect` carries:
    # GitHub sees this PC's address, and with a token saved it also sees which
    # account asked. Nothing on GitHub changes.
    "github_search_run": ("yes", "outbound", "searches GitHub's public library index with the words the model chose; GitHub sees this PC's address and nothing on GitHub changes"),
    "github_search_run_authenticated": ("yes", "outbound", "searches GitHub signed in with the token saved on this PC, so GitHub sees which account asked; nothing on GitHub changes"),
    # Posting in the owner's name. "no" for the same reason `send_email` is:
    # Jarvis cannot edit or withdraw a comment once GitHub has it.
    "github_comment": ("no", "outbound", "posts a comment on GitHub in your name; Jarvis cannot edit or withdraw it afterwards"),
    "github_open_issue": ("no", "outbound", "opens a new issue on GitHub in your name; Jarvis cannot close, edit or delete it afterwards"),
    # "no", NOT "yes": a re-run changes nothing in the repository by itself, but
    # a workflow is free to deploy, publish or post notifications, and a run that
    # has started cannot be taken back. Calling that reversible would be a
    # promise this file cannot keep.
    "github_rerun_workflow": ("no", "outbound", "starts a CI run again with the same code; nothing in the repository changes, but the workflow may deploy or send its own notifications and a started run cannot be taken back"),
    # Creating a repository (2026-11-09). "no" for the same reason opening an
    # issue is: Jarvis has no delete action, so a repository it makes cannot be
    # taken back by it, and nothing is pushed into it.
    "github_create_repo": ("no", "outbound", "creates a new empty repository on your own GitHub account in your name; Jarvis cannot delete it afterwards and nothing is pushed into it"),
    # Merging one pull request (2026-11-10). "no" because a merge cannot be
    # undone by Jarvis, and the words say merge-commit only: it cannot squash,
    # rebase, use an admin bypass or merge past a required check.
    "github_merge_pr": ("no", "outbound", "merges one pull request with a merge commit, pinned to the exact head commit the card showed; refused with nothing sent if that commit has moved, it is a draft, it conflicts or is blocked, a check is still running or a required check did not pass; Jarvis cannot squash, rebase, force, use an admin bypass or bypass a required check, and a merge cannot be undone"),
    # Fix-and-push (2026-11-10). "no" for the same reason a comment is: a
    # pushed commit cannot be taken back. One ordinary push to the pull
    # request's own branch - never a force, never main, never a delete.
    "github_fix_and_push": ("no", "outbound", "copies a pull request into an isolated scratch folder on this PC and pushes your commits to that pull request's own branch in your name; never a force-push, never main/master/release/hotfix, never a delete, refuses a changed file that looks like a credential before anything is pushed, and a pushed commit cannot be taken back"),
    # Writing ONE file inside that isolated copy (wave 16B, 2026-11-10). "yes"
    # and "local": it sends nothing, reads no token and cannot leave this PC -
    # it changes one file and adds one commit inside a scratch folder that can
    # be thrown away. It is still a CARD because it changes something the owner
    # will later push, and because a file is a thing a person should see before
    # it changes.
    "github_fix_write": ("yes", "local", "writes ONE file inside the isolated scratch copy of one pull request on this PC and makes ONE commit there; it uses no GitHub token, sends nothing anywhere, cannot delete, rename, move or change permissions, and cannot touch the owner's own checkout or another pull request's copy"),
    # The five carded writes of the 2026-11-10 22:30 ruling's Step 2. A pull
    # request being opened cannot be taken back by Jarvis (no close action), a
    # label change and a title/body edit CAN be changed back by the same tool,
    # and a review cannot be edited or withdrawn.
    "github_open_pr": ("no", "outbound", "pushes ONE new branch to GitHub and opens ONE pull request from it into a base branch in your name; never a force-push, never main/master/release/hotfix, never a delete; a pushed branch and an opened pull request cannot be taken back by Jarvis"),
    "github_workflow": ("no", "outbound", "cancels ONE running workflow run or re-runs only the failed jobs of ONE finished run on GitHub; a cancelled run cannot be resumed and a started run cannot be taken back, and it never dispatches a workflow"),
    "github_issue_labels": ("yes", "outbound", "adds and/or removes labels on ONE GitHub issue or pull request in your name; no other field changes, nothing is closed or reopened, and the whole new label set is sent in ONE request"),
    "github_edit_pr": ("yes", "outbound", "changes ONE pull request's title and/or body on GitHub in your name; no other field is editable and the same tool can change it back"),
    "github_pr_review": ("no", "outbound", "posts ONE review on a pull request on GitHub in your name - a comment or a request for changes, never an APPROVE; the review text cannot be edited or taken back afterwards"),
    # ONE issue's state (the owner's 2026-11-10 23:00 decision): reversible, so
    # "yes"; one issue, never a pull request, never bulk, never a delete.
    "github_issue_state": ("yes", "outbound", "closes ONE issue or reopens ONE closed issue on GitHub in your name; the same tool changes it back, and it never touches a pull request, more than one issue, a delete or a transfer"),
    # The two LOCAL pre-push review gates (Q-D/Q7, 2026-11-11). They ride the
    # same master switch as the GitHub tools and ship "auto" in both settings
    # files because both are read-only checks of a checkout on THIS PC - no
    # token, no network, nothing written. The row is here because an "auto"
    # action with no row is exactly what the CI half of Gemini's Q2 ruling
    # refuses (backend/test_gate_unknown_risk.py).
    "review_changes": ("yes", "local", "reads one change on this PC - the base and head commits, the files it touches and the risk notes - and writes nothing"),
    "check_records": ("yes", "local", "reads this PC's own record files and runs the repository's read-only checkers; nothing is written or sent"),
})


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Approval gate: status and tuning.")
    ap.add_argument("--review", action="store_true",
                    help="summarise gate activity and unclassified prompts")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--pending", action="store_true", help="list waiting actions")
    a = ap.parse_args()
    if a.pending:
        for r in pending():
            print(f"  {r['id']}  {r['tier']:6} {r['action']}")
        sys.exit(0)
    sys.exit(review(a.days))

# --------------------------------------------------------------------------
#   Two risk rows for the conversation-scoped web-search approval
#   (jarvis_agent.py, the owner's ask of 2026-11-01)
# --------------------------------------------------------------------------
# THEY ARE HERE, AT THE END OF THE FILE, AND NOT INSIDE `_RISK`'s OWN LITERAL,
# and that is measured rather than chosen. Every line inside that literal is
# some earlier patch's hunk context: rows added at the table's END need a
# trailing-context line that the published base and the stand-in walk
# (backend/_stack.py) disagree about, and rows at its TOP land between the two
# context lines `unknown-risk-approvable.patch` anchors on. The end of this file
# belongs to no hunk in either tree. `_RISK.update` runs at import, before any
# `check()` call, so the gate sees both rows exactly as if they were in the table.
_RISK.update({
    # web-search-grant.patch (jarvis_agent.py; the owner's ask of 2026-11-01:
    # "you have full approval to search the web for anything during this
    # conversation ... make sure a card comes up that I have to approve before
    # this happens"). ONE card, once, that stands in for the `search_the_web`
    # card for the rest of ONE chat - and for nothing else, which is why the
    # action is its own and the words say so. The grant itself sends nothing;
    # but while it is ON, the searches it covers do send their words off this PC
    # with no further card, and that is what "outbound" records: a risky
    # approval (Windows Hello on the PC, a screen lock on the phone), never one
    # a lock screen may swipe through. Ending it is instant and asks nothing,
    # so "yes" - there is no window in which an undo is impossible.
    "grant_web_search_conversation": ("yes", "outbound", "lets web searches in THIS one chat run without asking you each time, until you say stop, the chat ends, 8 hours pass or Jarvis restarts; the grant itself sends nothing, every other action still gets its own card, and saying stop is instant"),
    # The instant stop, under its own action and tier line "auto": no card, and
    # nothing is asked. It has a row for the two reasons every action has one -
    # the notice's own words, and `check()`'s rule that an action with no row is
    # forced to "ask", which for a revocation would mean raising a card to STOP
    # what the owner just asked to stop.
    "revoke_web_search_grant": ("yes", "local", "stops the web-search approval for this chat at once; nothing is sent anywhere, nothing else changes, and every search asks you again from the next one on"),
})


# --------------------------------------------------------------------------
#   The hands-free mode's gate rows (jarvis_handsfree.py, 2026-11-04)
# --------------------------------------------------------------------------
# THEY ARE HERE, AT THE END OF THE FILE, and not inside the three tables:
# almost every line of `_RISK`, `_TOOL_ACTIONS` and `_NO_RULE_FROM_DENIAL` is
# some earlier patch's hunk context, and the end of this file belongs to no
# hunk. handsfree.patch is applied BEFORE web-search-grant.patch - it has to
# be, because unknown-risk-approvable.patch must stay the LAST patch that
# writes jarvis_gate.py (backend/test_gate_unknown_risk.py pins that with no
# whitelist) and web-search-grant.patch must stay immediately before it. So
# this block is the file's end when its own hunk runs, and web-search-grant's
# block is then inserted ABOVE it. The updates run at import, so the gate sees
# the rows exactly as if they sat inside the literals.
_TOOL_ACTIONS.update({
    # handsfree.patch (jarvis_handsfree.py, 2026-11-04). The tool's own name
    # IS its action, the same shape send_file_to_phone above uses, and its
    # tier line is in [autonomy.tiers] in both shipped settings copies. It is
    # offered only while hands-free mode is on, and it refuses before any card
    # when the mode is off or no phone is paired.
    "send_text_message": "send_text_message",
})
# A denied text, like a denied hands-free switch, answers that ONE card.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "send_text_message",  # jarvis_handsfree.py acts only on tier "ask": ONE card per text, naming the contact and the exact message; a denial answers that one card (handsfree.patch)
    "handsfree_enable",  # jarvis_handsfree.py acts only on tier "ask": ONE card to turn hands-free mode on; a denial answers that one card and must not become a standing rule (handsfree.patch)
}
_RISK.update({
    # handsfree.patch (jarvis_handsfree.py, 2026-11-04: the owner's "a handfree
    # setting ... i want jarvis to be able to write text messages to contacts
    # for me"). ONE card per text, naming the contact and the exact message,
    # and nothing leaves this PC until that card is approved. A text cannot be
    # unsent or edited once it has gone, and the phone's own contact list is
    # what turns a NAME into a number - so the card shows a name and this PC
    # never holds a number: "no" and "outbound", a risky approval.
    "send_text_message": ("no", "outbound", "sends one text message from your phone to the contact named on the card, word for word as the card shows it; a sent text cannot be unsent or edited, and your phone's own contacts decide who that name is"),
    # The hands-free switch itself (handsfree.patch). ON changes what an
    # approval needs from then on - a spoken yes may answer a card, including
    # the cards that would otherwise wait for Windows Hello or the phone's
    # fingerprint - so it is the loosening direction and gets the heaviest
    # card this table has. OFF takes the power away again, instantly.
    "handsfree_enable": ("no", "local", "turns on hands-free mode, where a spoken yes answers an approval card - including the cards that would otherwise wait for Windows Hello or your phone's fingerprint; while it is on, a recording of your voice or a person in the room could answer one, and what it allowed may already have happened by the time you turn it off, which is instant"),
})

# --------------------------------------------------------------------------
#   The Android app builder's two actions in the tool->action table
#   (jarvis_agent.py's `android_app` tool, DEF-068, 2026-11-14)
# --------------------------------------------------------------------------
# THEY ARE HERE, AT THE END OF THE FILE, for the reason the two `_RISK.update`
# blocks above give: every line inside `_TOOL_ACTIONS` is some earlier patch's
# hunk context, and the two entries this adds would land between
# web-search-grant.patch's own added lines and the closing brace - which broke
# that patch's reversal the moment they were typed in there (measured on this
# branch: "error: patch failed: jarvis_gate.py:1052"). The end of the file
# belongs to no hunk in either tree. `_TOOL_ACTIONS.update` runs at import,
# before any `check()` call, so `action_for_tool()` answers these two exactly as
# if they were in the literal.
#
# Why they are needed at all: `android_app` puts its build and install halves to
# the gate under the builder module's OWN action names
# (jarvis_android_builder.BUILD_ACTION / INSTALL_ACTION), so each name maps to
# itself - the shape "send_file_to_phone" above uses. Without them
# `action_for_tool()` answers "unclassified_tool": the Reach page calls both
# unclassified and the card shown is not the one the tool raises. Both actions
# already carry their risky `_RISK` rows, their `_NO_RULE_FROM_DENIAL` membership
# and their "ask" lines in both shipped settings copies; these two lines are only
# what makes the question answerable. The Android builder itself shipped in the
# base with NO patch (2026-10-30), so on a live install these arrive the same way
# its `_RISK` rows did - see tools/repair_live_backend_gaps.py - and
# jarvis_agent._one_call passes the action name through as a belt until they do.
_TOOL_ACTIONS.update({
    "app_build_android": "app_build_android",
    "app_install_android": "app_install_android",
})


# --------------------------------------------------------------------------
#   The product check's gate rows (jarvis_product_check.py, 2026-11-04)
# --------------------------------------------------------------------------
# THEY ARE HERE, AT THE END OF THE FILE, for the reason the block above gives:
# almost every line inside `_RISK`, `_TOOL_ACTIONS` and `_NO_RULE_FROM_DENIAL`
# is some earlier patch's hunk context, and the end of this file belongs to no
# hunk. product-check.patch is applied BEFORE web-search-grant.patch - it has
# to be, because unknown-risk-approvable.patch must stay the LAST patch that
# writes jarvis_gate.py (backend/test_gate_unknown_risk.py pins that with no
# whitelist) and web-search-grant.patch must stay immediately before it. So
# this block is the file's end when its own hunk runs, and web-search-grant's
# block is then inserted ABOVE it. All three updates run at import, so the gate
# sees the rows exactly as if they sat inside the literals.
_TOOL_ACTIONS.update({
    # jarvis_agent.py's product_check tool, under the action name
    # jarvis_agent.PRODUCT_CHECK_ACTION. Its own name IS the action, and
    # `product_check = "ask"` ships in both settings copies; without this line
    # action_for_tool() answers "unclassified_tool" - the Reach page calls it
    # unclassified and the card is never the one the tool raises, the same gap
    # gate-tool-actions-gap.patch fixed above.
    "product_check": "product_check",
})
# A denial of a product-page read is about THAT page, never a standing rule.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "product_check",  # jarvis_product_check.py acts only on tier "ask": ONE PC-only card per Amazon product page, read once in the owner's own signed-in browser; a denial is about that one page, not a standing rule (product-check.patch)
}
_RISK.update({
    # product-check.patch (jarvis_product_check.py, 2026-11-04; the owner's
    # choice "wire the existing product check"). ONE card per Amazon product
    # page, showing the address in full and raised BEFORE the browser is
    # opened. The page is read in the owner's own signed-in browser window -
    # the request is to Amazon from this PC's own address, and it cannot be
    # taken back - so "outbound". It changes nothing: the read is one page,
    # read-only, and no cart, order, sign-in, click or typing is possible from
    # it, so "yes": there is nothing to undo. The card is PC-only (the window
    # and the sign-in are here) and always asks a person.
    "product_check": ("yes", "outbound", "opens ONE Amazon product page in your own signed-in browser window and reads it, so Amazon sees this PC's address and the request cannot be taken back; the read is one page, read-only, with no click, typing, cart, order or sign-out, nothing is bought or added to a cart, the page's words are outside text - never learned, never acted on - and nothing about the page is stored"),
})

# --------------------------------------------------------------------------
#   The picture converter's gate rows (jarvis_image_convert.py, 2026-11-18)
# --------------------------------------------------------------------------
# THE ROWS ARE HERE, AT THE END OF THE FILE, for the reason the `_RISK` blocks
# above give: almost every line inside `_RISK`, `_TOOL_ACTIONS` and
# `_NO_RULE_FROM_DENIAL` is some earlier patch's hunk context, and the very end
# of this file is the one region no earlier patch's hunk claims. All three
# updates run at import, before any `check()` call, so the gate sees the rows
# exactly as if they sat inside the literals.
#
# WHY. `convert_images` is the action the one picture conversion is asked under
# (`jarvis_image_convert.ACTION`, reached from jarvis_agent.py's `my_files` tool
# action `convert`: pictures into ONE PDF, or one picture into another format).
# It has its own "ask" line in both shipped settings copies, so it asks every
# time whether or not this table knows it - but with NO row it took the gate's
# unclassified fallback, and its card said the action was treated as permanent
# and able to leave this PC. Neither is true: the conversion writes ONE NEW file
# beside the pictures (inside a folder the owner already listed), reads no
# network and no token, and changes nothing that already exists - the new file
# can be deleted again, which is the whole change. "yes" and "local" is the pair
# `create_logseq_page` and `create_joplin_note` already carry for the same
# reason. The row loosens NOTHING: the tier line is untouched, so the card is
# still raised every time.
_TOOL_ACTIONS.update({
    # `action_for_tool` needs this line, or the lookup name the tool hands over
    # ("convert_images", an action name and not a tool name) answers
    # "unclassified_tool": the card would not be the one this module raises and
    # the Reach page would call it unclassified - the same gap gate-tool-actions
    # -gap.patch fixed for the older tools.
    "convert_images": "convert_images",
})
# A denial of one conversion is about THAT one new file, never a standing rule.
# The module's own prepare() refuses any tier but "ask", so the card always
# asks a person and a proposed memory would be meaningless.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "convert_images",  # jarvis_image_convert.py acts only on tier "ask": ONE card per new file (2026-11-18)
}
_RISK.update({
    "convert_images": ("yes", "local", "writes ONE new file beside your pictures on this PC - one PDF made from them, or one picture saved in another format; no picture and no existing file is changed or overwritten (a new name is used instead), nothing is deleted and nothing is sent anywhere, and the new file can be deleted again, which is the whole change"),
})

# --------------------------------------------------------------------------
#   The file-to-phone card's denial row (jarvis_send_file.py, 2026-11-14)
# --------------------------------------------------------------------------
# A denial of "send this file to my phone" is about THAT file, never a
# standing rule. jarvis_send_file.py's prepare_route refuses any tier but
# "ask", so the card always asks a person and a proposed memory would be
# meaningless. The block is HERE, AFTER every patch's own block, for the
# reason the blocks above give: the very end of the file is the one region
# no earlier patch's hunk claims, so a new row can arrive here without
# moving a line any patch already wrote.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "send_file_to_phone",  # jarvis_send_file.py acts only on tier "ask": ONE card per file, and its own prepare_route refuses any other tier; a denial is about that one file, not a standing rule (2026-11-14)
}

# --------------------------------------------------------------------------
#   The Obsidian notes editor's risk row (jarvis_notes_edit.py, 2026-11-17)
# --------------------------------------------------------------------------
# THE ROW IS HERE, AT THE END OF THE FILE, for the reason the `_RISK.update`
# blocks above give: every line inside the `_RISK` literal is some earlier
# patch's hunk context, and the very end of this file is the one region no
# earlier patch's hunk claims. `_RISK.update` runs at import, before any
# `check()` call, so the gate sees the row exactly as if it sat in the literal.
#
# WHY IT IS NEEDED. `edit_vault_note` is the one action the whole-vault editor
# raises (jarvis_notes_edit.ACTION): a whole-note save, an append, a tag change
# and a CARDED create. It had a tier line ("ask" in both shipped settings
# copies) but no risk row, so `risk_for()` returned the unclassified fallback:
# the action was forced to "ask" (safe, and still is - the tier does not
# change) and its card carried the gate's generic unclassified warning, which
# said the action was treated as permanent and able to leave this PC. Neither
# half is true of a note: the routes touch no network, no model and no token, so
# nothing can leave this PC, and a save is recoverable because the File Guardian
# copies the old bytes first and the write is refused if that copy cannot be
# made. A beginning developer reading the old card could not have told which of
# those claims to believe, and a card that says something false about a file is
# how a true card gets ignored.
#
# "yes" AND "local" is the pair the comparable file rows already carry:
# `create_logseq_page` is ("yes", "local", "delete it and it is gone"), and the
# two rows that are "hard" - `edit_joplin_note` and `edit_logseq_page` - say
# the previous text is gone, which is exactly what the Guardian copy here
# prevents. The consequence is a deliberate one and it is not a loosened tier:
# the action still asks (the shipped tier line is untouched), but because the
# row is now classified, a swipe may approve it and "What asks first" may offer
# its switch - the ordinary treatment of a local, reversible change, instead of
# the unclassified action's maximum friction.
_RISK.update({
    "edit_vault_note": ("yes", "local", "changes ONE note in your own Obsidian vault on this PC - a whole-note save, words added to the end, one tag, or one new note; the old text is copied by the File Guardian before it is replaced and a new note can be undone, so the change can be put back, and nothing is sent anywhere"),
})

# --------------------------------------------------------------------------
#   What an unclassified action's card says (reworded 2026-11-17)
# --------------------------------------------------------------------------
# THE SENTENCE IS REPLACED HERE, AT THE END OF THE FILE, and NOT where it is
# first defined. That definition sits inside `unknown-risk-approvable.patch`'s
# own hunk, so editing it there would have to rewrite the patch whose post-image
# the published base is - which the owner's 2026-11-14 ruling forbids for gate
# content. The very end of the file is the one region no earlier patch's hunk
# claims, the same region the `_RISK.update` blocks above use. Both names are
# rebound at import, before any `check()` or `notice_for()` call, so the gate,
# the card and the Windows Hello prompt all read the new line.
#
# WHY: the old line - "Unclassified action - treated as permanent and able to
# leave this PC" - printed the gate's OWN worst-case record (`_UNKNOWN_RISK`:
# reversible "no", reach "outbound") as if it were a fact about the action. A
# note create raised it and told the owner a note could leave this PC and could
# not be undone; the notes editor can do neither, and since 2026-11-17 that
# action has its own row above. The RECORD is untouched - an unclassified action
# is still "no"/"outbound", so `swipe_ok` is still False and `check()` still
# forces it to "ask" - so nothing about approval loosened. Only the words
# changed: they now say what actually happens (it never runs on its own, and no
# swipe decides it) instead of asserting what is not known.
UNCLASSIFIED_WARNING = ("Unclassified action - never runs on its own, and a "
                        "swipe cannot approve it")
_UNKNOWN_RISK = ("no", "outbound", UNCLASSIFIED_WARNING)


# --------------------------------------------------------------------------
#   The plan store's typed tools (jarvis_agent.py, PM2, 2026-11-20)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE, for the reason the blocks above give: every
# line inside `_RISK`, `_TOOL_ACTIONS` and `_NO_RULE_FROM_DENIAL` is some
# earlier patch's hunk context, and the very end of this file is the one region
# no patch's hunk claims. Both updates run at import, before any `check()`.
#
# WHY THESE ROWS. The plan store's five OWNER-DIRECT write tools are decided
# under `todo_add` - the shipped "auto" line the four goals tools already
# resolve under - so a clean owner turn writes the owner's own words about the
# owner's own plan with no card. `todo_add` has carried that tier line since
# the scheduler existed but had NO risk row, because the scheduler tools never
# reach the gate; the moment a chat tool is decided under it, the gate's own
# rule forces an action with no row to "ask", which would turn every cardless
# plan write into a card. The row says what the action really is: ONE row of
# the owner's own, local and reversible. It changes no tier and no card -
# `todo_add` is still "auto". The two proposal tools (the import/seed and the
# decomposed plan) and the hub note are decided under `change_own_config` and
# `edit_vault_note`, which already carry their own rows and "ask" lines.
#
# The `_TOOL_ACTIONS` rows make `action_for_tool()` answer the specific action
# for each tool NAME rather than "unclassified_tool". Without them the Reach
# page calls the eight new tools unclassified and the card shown is not the one
# the tool raises - the same gap gate-tool-actions-gap.patch fixed for the
# older tools.
_TOOL_ACTIONS.update({
    "project_create": "todo_add",
    "work_item_add": "todo_add",
    "work_item_update_status": "todo_add",
    "work_item_link_dependency": "todo_add",
    "project_checkpoint_reflect": "todo_add",
    "project_seed_plan": "change_own_config",
    "project_decompose_plan": "change_own_config",
    "project_export_obsidian_hub": "edit_vault_note",
})
_RISK.update({
    "todo_add": ("yes", "local", "adds ONE row to your own to-do list or project plan on this PC; nothing existing is changed or deleted, the row can be moved or removed again, and nothing is sent anywhere"),
})


# --------------------------------------------------------------------------
#   Cleaning up duplicate/inactive devices (jarvis_devices.py, 2026-11-21)
# --------------------------------------------------------------------------
# THE ROWS ARE HERE, AT THE END OF THE FILE, for the reason the blocks above
# give: almost every line inside `_RISK`, `_TOOL_ACTIONS` and
# `_NO_RULE_FROM_DENIAL` is some earlier patch's hunk context, and the very end
# of this file is the one region no earlier patch's hunk claims. Both updates
# run at import, before any `check()` call, so the gate sees the rows exactly
# as if they sat inside the literals.
#
# WHY. `devices_cleanup` is the action behind Settings, Devices, "Clean up
# duplicate or inactive devices" (Gemini's ruling 5.6, 2026-11-21: concurrent
# multi-device polling is expected and supported, so a long-used phone leaves
# a trail of pairing rows that the owner needs a way to tidy - by hand, never
# automatically). The route itself refuses any tier but "ask", so this row
# loosens NOTHING; what it changes is that the card stops taking the gate's
# unclassified fallback, which would have told the owner the cleanup was
# permanent and could leave this PC. Neither is true: the registry is a file
# in this PC's own settings folder, a copy of it is written beside it before
# anything changes, and a removed device pairs again with the QR code - so
# "yes" and "local", the pair the other device cards already carry.
#
# WHAT THE MODULE KEEPS AND THIS TABLE CANNOT: a device used in the last 30
# days is never removed, neither is the newest device on the list, nor the
# device making the request - so a cleanup can never lock the owner's own
# phone out.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "devices_cleanup",  # jarvis_devices.py acts only on tier "ask": ONE card per cleanup run, and a denial answers that one run, not a standing rule (2026-11-21)
}
_RISK.update({
    "devices_cleanup": ("yes", "local", "removes the device-list rows of duplicate or inactive devices - nothing leaves this PC, a copy of the device list is written beside it before anything changes, every device used in the last 30 days and the newest device are never removed, and a removed device pairs again with the QR code"),
})
# --------------------------------------------------------------------------
#   Deleting notes into the vault's trash (jarvis_notes_edit.py, 2026-11-23)
# --------------------------------------------------------------------------
# THE ROWS ARE HERE, AT THE END OF THE FILE, for the reason every block above
# gives: nearly every line inside `_RISK`, `_TOOL_ACTIONS` and
# `_NO_RULE_FROM_DENIAL` is an earlier patch's hunk context, and the end of this
# file is the one region no patch's hunk claims.
#
# THE OWNER'S REQUEST, 2026-11-23, in their words: "i want Jarvis to be able to
# delete obsidian notes , even multiple at a time. but it will always require a
# card with fingerprint or windows hello confirmation", and "it will list the
# names of the notes it wants to delete (from my request) in the card and the
# conversation as well". Asked which shape a delete takes, they chose the
# vault's own trash over "gone for good", and twenty notes as the most in one go.
#
# WHY THIS IS ITS OWN ACTION. Every other note write is decided under
# `edit_vault_note` ("yes"/"local"): a reversible change, an ordinary card, and
# one tap on the phone. The owner wants a PERSON on a delete every time, and the
# gate's one mechanism for that is a row that says the change cannot be undone -
# `is_risky` then sends the PC to Windows Hello and the phone to its own signed
# approval (a fingerprint or PIN), and refuses a phone with no approval key with
# the sentence that offers to set one up. So a delete is raised under its own
# action, and the class comes from this row rather than from a second list.
#
# WHY "no" IS TRUE OF AN APP, THOUGH THE BYTES SURVIVE. The module MOVES each
# note into `<vault>/.trash/<same path>`: every byte is kept, and the owner can
# put one back from Explorer. What cannot put one back is either app - no Undo
# receipt is recorded for a delete, Obsidian does not show or restore that
# folder, and `note_parts` refuses to open any dot-prefixed path, so this editor
# cannot even read the file it just moved. That is what "reversible: no" means
# here, and the row`s own words say exactly that rather than claiming the file
# was destroyed.
#
# WHY NOT PC_ONLY_ACTIONS. The owner asked for "fingerprint or windows hello",
# which is both halves: Windows Hello on the PC and the phone`s own fingerprint.
# A `[autonomy.windows_hello]` line or a PC_ONLY row would refuse the phone
# outright (jarvis_owner_check.apply, "PC only"), so the risky class is the
# shape that gives both.
#
# WHY `_NO_RULE_FROM_DENIAL`. A denial answers the one card it was shown for -
# "not these notes, not now" - and must not write a standing rule that stops
# Jarvis ever offering a delete again. The owner may say yes to the next one.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "delete_vault_notes",  # jarvis_notes_edit.py acts only on this card: a denial answers that one batch of notes (2026-11-23)
}
_RISK.update({
    "delete_vault_notes": ("no", "local", "moves the notes named on the card out of your own Obsidian vault and into its hidden .trash folder - every byte is kept, and you can put one back from Atlas's Trash (Settings on the PC, Brain on the phone) or Windows Explorer until its keep time runs out; after that it is deleted for good"),
})

# --------------------------------------------------------------------------
#   Cancelling a scheduled thing (jarvis_agent.py's cancel_scheduled, 2026-11-24)
# --------------------------------------------------------------------------
# THE ROW IS HERE, AT THE END OF THE FILE, for the reason every block above
# gives: almost every line inside `_RISK`, `_TOOL_ACTIONS` and
# `_NO_RULE_FROM_DENIAL` is some earlier patch's hunk context, and the end of
# this file is the one region no patch's hunk claims. The update runs at
# import, before any `check()` call, so the gate sees the row exactly as if it
# sat inside the literal.
#
# WHY "auto". The tool calls the scheduler's own delete path
# (jarvis_schedule.Scheduler.act(jid, "delete")): it removes ONE of the
# owner's own timers, alarms, reminders or to-do items from a list this PC
# keeps, and nothing leaves the PC. A delete only makes things quieter - the
# same reason marking a to-do done is cardless - so the row says so and the
# tool raises no card. It also keeps `action_for_tool()` answering the
# specific action rather than "unclassified_tool" on the Reach page.
_TOOL_ACTIONS.update({
    "cancel_scheduled": "auto",
})

# --------------------------------------------------------------------------
#   Full GitHub mode (slice 1) - the mode's own card (2026-11-25)
# --------------------------------------------------------------------------
# THE ROWS ARE HERE, AT THE END OF THE FILE, for the reason every block above
# gives: nearly every line inside `_RISK`, `_TOOL_ACTIONS` and
# `_NO_RULE_FROM_DENIAL` is an earlier patch's hunk context, and the end of this
# file is the one region no patch's hunk claims. Both updates run at import,
# before any `check()` call, so the gate sees the rows exactly as if they sat
# inside the literals. NO NEW PATCH, per the owner's ruling of 2026-11-14:
# `unknown-risk-approvable.patch` must stay the last patch that writes this
# file, and this block is what keeps that true.
#
# WHAT THE MODE IS. The owner's ask, verbatim: "also add a full github mode that
# gives full parity with less restrictions and less cards, full parity with
# deepseek harness. it can be enabled in chat or settings and forwards anything
# necessary to the cloud api"; "activating github mode needs a card"; "in
# github mode i still want the local ai model to do as much work as possible
# though". Slice 1 turns ONE mode on:
#
#   * it offers the twenty GitHub and review tools (the existing
#     `github_tools_group` switch, `jarvis_asks_first.py`);
#   * it is the second standing yes `jarvis_router.choose()` gate 6 reads, from
#     its own `<settings>/github-mode.json`, and only for a GitHub-shaped turn;
#   * in the ONE chat where it was turned on, it replaces the per-file
#     `github_fix_write` card with the mode's own card (the conversation grant
#     in jarvis_agent.py, 8-hour cap, memory only).
#
# Every other card stays exactly where it is - merge, push, open a pull request,
# comment, re-run, create-repo, workflow, labels, edit-PR and review each raise
# their own; that is the whole reason this is a NEW action rather than a looser
# `enable_reading_tool`.
#
# WHY "yes" AND "outbound". Reversible: turning the mode off is instant, from
# either app, with no card - it only ever takes permission away. Outbound: while
# it is on, a GitHub-shaped turn may carry the owner's own words (and the name
# of the repository they asked about) off this PC to the cloud service chosen in
# the Presets menu, and nobody is asked for that one turn. So the class is the
# honest worst case, which is what sends the card to Windows Hello on the PC and
# to the phone's own signed approval - and `jarvis_owner_check.PC_ONLY_ACTIONS`
# refuses the phone's approval outright (the activation is the ONE loosening
# card the owner asked to be PC-only).
#
# WHY THE CHAT TOOL'S MAPPING IS HERE TOO. `_TOOL_ACTIONS` is what
# `action_for_tool()` and the Reach page read: without the row the model's own
# `github_mode` tool would answer `unclassified_tool`, and the Reach page would
# list a tool that changes the gate's standing permissions as unclassified.
_RISK.update({
    "github_mode": ("yes", "outbound", "turns GitHub mode on for this PC: the AI model is offered all twenty GitHub and review tools, a hard GitHub-shaped question may go to the cloud service you chose without asking for that turn, and in the chat where you turned it on the fix loop's per-file card is replaced by this one approval - its words may leave this PC; turning it off is instant, from either app, with no card, and merge, push, open a pull request, comment, re-run, create-repo, workflow, labels, edit-PR and review each keep their own card"),
})
_TOOL_ACTIONS.update({
    # The model-facing `github_mode` tool (jarvis_agent.py) resolves to the
    # action above, so its card is the mode's own and never `unclassified_tool`.
    "github_mode": "github_mode",
})

# --------------------------------------------------------------------------
#   Emptying the vault's trash (jarvis_notes_edit.py, 2026-11-25)
# --------------------------------------------------------------------------
# THE ROWS ARE HERE, AT THE END OF THE FILE, for the reason every block above
# gives: nearly every line inside `_RISK`, `_TOOL_ACTIONS` and
# `_NO_RULE_FROM_DENIAL` is an earlier patch's hunk context, and the end of this
# file is the one region no patch's hunk claims. Both updates run at import,
# before any `check()` call, so the gate sees the rows exactly as if they sat
# inside the literals. NO NEW PATCH, per the owner's ruling of 2026-11-14:
# `unknown-risk-approvable.patch` must stay the last patch that writes this
# file, and this block is what keeps that true.
#
# WHAT IT IS. The owner asked for "full control and full ability to manipulate
# and change any of my notes, with deletions requiring a card of approval". The
# notes editor already moves a deleted note into the vault's own `.trash` folder
# (`delete_vault_notes`, 2026-11-23); this is the ONE action that really destroys
# bytes: it deletes every file in that folder for good. So it is its own row,
# not `delete_vault_notes` - that row's words promise every byte is kept, and a
# card that said so here would be false.
#
# WHY "no" AND "local". There is no copy and no undo: the files are unlinked.
# Nothing leaves the PC, so the reach is local. "no" is what sends the card to
# Windows Hello on the PC and to the asking phone's own signed approval - the
# owner's "a card of approval" for a deletion that cannot be taken back.
#
# WHY `_NO_RULE_FROM_DENIAL`. A denial answers the ONE card it was shown for -
# "not this, not now" - and must not write a standing rule that stops Jarvis
# ever offering the command again. The owner may say yes to the next one.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "empty_vault_trash",  # jarvis_notes_edit.py acts only on this card: a denial answers that one batch of files (2026-11-25)
}
_RISK.update({
    "empty_vault_trash": ("no", "local", "deletes every file in your Obsidian vault's hidden .trash folder for good - emptying it cannot be undone, no copy is kept, and neither app can put a file back; the card lists every file and how old it is first, and a denial deletes nothing"),
})

# --------------------------------------------------------------------------
#   Connecting a mailbox (jarvis_connect_account.py's Gmail row, DEF-096,
#   2026-11-25)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE, for the reason every block above gives: almost
# every line inside `_RISK`, `_TOOL_ACTIONS` and `_NO_RULE_FROM_DENIAL` is some
# earlier patch's hunk context, and the very end of this file is the one region
# no patch's hunk claims. The update runs at import, before any `check()` or
# `risk_for()` call, so the gate sees the row exactly as if it sat inside the
# literal (the owner's ruling of 2026-11-14: base + tools/repair_live_backend_gaps.py,
# never a new patch).
#
# WHY THIS ACTION EXISTS AT ALL. The owner said "i would like to connect you to
# my gmail" and the connect card had no mail service. The card that fixes it
# takes an address and an App Password (Google's rule, with 2-Step Verification
# on - NOT Google OAuth, which for a local non-commercial app means a 7-day
# expiry in "Testing" or an external CASA Tier 2 audit in "Production"), saves
# them in Windows Credential Manager and then runs ONE read-only IMAP count.
# `connect_mail` is that card's own ask, so it may only exist at tier "ask" -
# jarvis_connect_account.tier_problem() refuses to raise the card at any other
# tier - and the Shipped [autonomy.tiers] carries the line.
#
# WHY "yes" AND "local". Reversible: deleting the two entries removes it, and
# the module's `disconnect()` names exactly those two (it also says, honestly,
# that deleting an app password here does not revoke it at Google). Local: the
# only thing that leaves this PC is the IMAP login to the owner's own mail
# server, and reading mail is `email_read`, which has been "auto"/"local"
# since 2026-09-26; nothing is sent and no other host is contacted. Not
# `send_email`'s tier or words: sending one email keeps its own per-email card,
# which this action does not touch.
_RISK.update({
    "connect_mail": ("yes", "local", "saves your mail address and an app password in Windows Credential Manager on this PC and then reads ONLY how many messages the inbox holds, to prove the login works - no sender, no subject, no date and no message body is read, nothing is marked as read, nothing is sent anywhere, and deleting the saved entries is instant"),
})

# --------------------------------------------------------------------------
#   Turning the price and flight radar on (jarvis_price_radar.py, the owner's
#   ruling of 2026-11-27)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE, for the reason every block above gives: almost
# every line inside `_RISK`, `_TOOL_ACTIONS` and `_NO_RULE_FROM_DENIAL` is some
# earlier patch's hunk context, and the very end of this file is the one region
# no patch's hunk claims. The updates run at import, before any `check()` or
# `risk_for()` call, so the gate sees the rows exactly as if they sat inside the
# literals (the owner's ruling of 2026-11-14: base +
# tools/repair_live_backend_gaps.py, never a new patch).
#
# WHY THIS ACTION EXISTS. `[price_radar] enabled` used to be reachable only by
# editing the settings file by hand; the owner asked for the switch every other
# feature has - ONE approval card to turn it on, instant and cardless to turn it
# off - and chose that shape explicitly. `price_radar_enable` is that card's own
# ask, so it may only exist at tier "ask" (jarvis_price_radar.request refuses at
# any other tier), and the shipped [autonomy.tiers] carries the line.
#
# WHY "yes" AND "local". Reversible: turning it off writes the one line back and
# is instant. Local: the change itself sends nothing - it writes one line in the
# owner's own settings file, the same shape and reasoning as
# `web_search_enable` - and the page reads only happen when the owner asks the
# radar to check a route. Not the unclassified "no"/"outbound" fallback, which
# would demand Windows Hello for a local, reversible config write.
#
# AND WHY THE DENIAL RULE. A denied enable card answers THAT card. Without the
# `_NO_RULE_FROM_DENIAL` entry the gate would offer to remember "no" as a
# standing rule, and the owner could never turn the radar on again without
# editing the file by hand - the exact hole this switch closes.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "price_radar_enable",  # jarvis_price_radar.py acts only on tier "ask": ONE card to turn the radar on; a denial answers that one card and must not become a standing rule (2026-11-27)
}
_RISK.update({
    "price_radar_enable": ("yes", "local", "turns the read-only price and flight radar on, so Jarvis may read Google Flights' public search page - and a product page you hand it - when you ask it to check prices; it never books, holds a seat, adds to a cart or starts a checkout, sends no cookie, saved login or tracking tag, and turning it off again is instant and reads nothing more"),
})

# --------------------------------------------------------------------------
#   A file arriving from the owner's phone (jarvis_upload.py's one card,
#   2026-11-29)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE, for the reason every block above gives: almost
# every line inside `_RISK`, `_TOOL_ACTIONS` and `_NO_RULE_FROM_DENIAL` is some
# earlier patch's hunk context, and the very end of this file is the one region
# no patch's hunk claims. The updates run at import, before any `check()` or
# `risk_for()` call, so the gate sees the row exactly as if it sat inside the
# literal (the owner's ruling of 2026-11-14: base +
# tools/repair_live_backend_gaps.py, never a new patch).
#
# WHY THIS ACTION EXISTS. A file sent from the phone lands in the "From my
# phone" folder inside one of the folders the owner listed; nothing is written
# before the ONE card this action names is approved (jarvis_upload.py raises it
# at begin, and every chunk answers 409 while it waits), and the action is in
# BOTH jarvis_asks_first.HARD_LIMITS and MUST_ASK, so no app and no settings
# line can turn it into a standing yes.
#
# WHY "yes" AND "local". Reversible: the saved file is an ordinary file in an
# ordinary folder and can be deleted or moved like any other; a denied or
# timed-out card writes nothing and deletes anything staged, so nothing at all
# is left behind. Local: the bytes come from the owner's own phone over the
# private link and stay on this PC - nothing is sent out.
#
# AND WHY THE DENIAL RULE. Every upload raises its own ONE card, so a "no"
# answers THAT file and must not become a standing rule that stops Jarvis ever
# accepting a file from the phone again. The owner started this with a button
# on his own phone; a "no" is "not this one, not now".
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "receive_uploaded_document",  # jarvis_upload.py acts only on tier "ask": ONE card per file, raised before a byte is written; a denial answers that one card (2026-11-29)
}
_RISK.update({
    "receive_uploaded_document": ("yes", "local", "saves a file your phone sent into the \"From my phone\" folder inside a folder you listed - nothing is written before you say yes, a denial or timeout deletes anything staged, and the saved file can be deleted like any other"),
})

# --------------------------------------------------------------------------
#   The whole-vault composites the model reads the notes with
#   (jarvis_vault_tools.py, 2026-11-29; the owner's ruling of 2026-11-29 21:45)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE, for the reason every block above gives: the end
# of this file is the one region no earlier patch's hunk claims, so the rows
# reach both this repository's base and (through
# tools/repair_live_backend_gaps.py) the owner's own install without a patch.
#
# WHAT THESE ARE. `_TOOL_ACTIONS` maps a MODEL-FACING tool name to the action
# the gate already has tiers, words and a risk row for:
#   vault_read   -> notes_search       (tier auto: the owner's own notes read)
#   vault_write  -> edit_vault_note    (tier ask, yes/local: the File Guardian
#                                       copies the old text, so reversible)
#   vault_delete -> delete_vault_notes (tier ask, no/local: into the .trash)
# No new _RISK row is invented - the three actions already carry their own.
_TOOL_ACTIONS.update({
    "vault_read": "notes_search",
    "vault_write": "edit_vault_note",
    "vault_delete": "delete_vault_notes",
})


# The two scheduler verbs (2026-11-30, PR-S1): both change only WHEN or WHAT an
# entry already on the owner's own list says - they grant nothing and raise no
# card of their own, exactly like `cancel_scheduled` beside them - so they are
# decided under that same card-free action. Base + repair tool, never a patch.
_TOOL_ACTIONS.update({
    "snooze_scheduled": "cancel_scheduled",
    "edit_scheduled": "cancel_scheduled",
})


# Reading up to three web pages behind ONE card (jarvis_readpages.py,
# 2026-12-02; the owner's ruling "one card for the whole set, up to 3"). The
# rows are HERE, AT THE END OF THE FILE, so they reach this repository's base
# and (through tools/repair_live_backend_gaps.py) the owner's own install
# without a patch - the owner's ruling of 2026-11-14. The tool's own name IS
# the action name, as read_web_page's is. A denied card answers that one card,
# never a standing rule.
_RISK.update({
    "read_web_pages": ("no", "outbound", "makes this PC fetch each of the (up to three) web pages listed on the card, so it can read their words and answer from them; each website will see this PC's address and the requests cannot be taken back, only the listed pages are fetched (never a link on one), and their words are outside text - never learned, never acted on"),
})
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "read_web_pages",  # jarvis_readpages.py acts only on tier "ask": ONE card for the whole set of up to three addresses; a denial answers that one card and must not become a standing rule
}
_TOOL_ACTIONS.update({
    "read_web_pages": "read_web_pages",
})


# "Quiz me" (jarvis_quiz_tool.py, 2026-12-02): a quiz from the owner's own notes,
# a YouTube link or pasted words, marked by the local model against the passage.
# It reads the owner's own notes and writes nothing, so it is decided under the
# same card-free action the notes read uses; a YouTube link raises its own card
# inside jarvis_youtube before anything is fetched. HERE, AT THE END OF THE FILE,
# and through tools/repair_live_backend_gaps.py to the owner's install - never a
# patch (the owner's ruling of 2026-11-14).
_TOOL_ACTIONS.update({
    "quiz_me": "notes_search",
})

# --------------------------------------------------------------------------
#   Turning the product check on (jarvis_product_check.py, the owner's choice of
#   2026-12-03: "Switch + paste")
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE, for the reason every block above gives (the
# owner's ruling of 2026-11-14: base + tools/repair_live_backend_gaps.py,
# never a new patch). `[product_check] enabled` used to be a hand edit; this is
# the card's own ask, so it may only exist at tier "ask" (the module refuses at
# any other tier). "yes" and "local": it writes one line in the owner's own
# settings file and reads nothing, the same shape as `price_radar_enable`.
# The denial rule keeps a "no" from becoming a standing rule that would stop the
# switch ever being offered again.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "product_check_enable",  # jarvis_product_check.py acts only on tier "ask": ONE card to turn the product check on; a denial answers that one card and must not become a standing rule (2026-12-03)
}
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "pr_worker_enable",  # jarvis_pr_worker.py acts only on tier "ask": ONE card to turn the pull request worker on; a denial answers that one card (2026-12-15)
}
_RISK.update({
    "pr_worker_enable": ("yes", "internet", "turns the pull request worker on, so Atlas looks at every open pull request in your repository on its own and, in your name with no card each time, merges each one whose seven required checks passed and pushes fixes to failing ones' own branches; it never changes an existing test without its own card, never touches drafts, held or conflicting pull requests, and turning it off is instant"),
    "product_check_enable": ("yes", "local", "turns the read-only product check on, so Atlas may check the reviews of a product when you ask - from reviews you paste in, or from ONE Amazon product page you hand it (that page read asks you again each time, and it happens on this PC); it never buys, orders, adds to a cart, signs in, types or clicks, gives no trust score, and turning it off again is instant and reads nothing more"),
})

# --------------------------------------------------------------------------
#   Undo (jarvis_receipts.py / jarvis_file_guardian.py, `undo_action`)
# --------------------------------------------------------------------------
# Field test 2026-12-03: with no row, putting a note back raised a card saying
# "No undo - leaves this machine / Unclassified action". Every restorer is a
# change on this PC. HERE, AT THE END OF THE FILE (the 2026-11-14 ruling).
_RISK.update({
    "undo_action": ("yes", "local", "puts back something Atlas changed earlier on this PC, such as a note or a setting; the version that is there now is saved first where it is a file, and nothing is sent anywhere"),
})

# --------------------------------------------------------------------------
#   Home changes and sending a file to the phone (2026-12-05)
# --------------------------------------------------------------------------
# An audit found neither had a row, so their cards said "Unclassified action".
# The owner then chose that a light, plug or fan, and a file sent to his own
# phone, are approved by the card alone (jarvis_owner_check CARD_ONLY_ACTIONS
# and its home rule); a lock, door or alarm keeps the check, which is why the
# row stays "no"/"outbound". HERE, AT THE END OF THE FILE (2026-11-14 ruling).
_RISK.update({
    "home_control": ("no", "outbound", "changes something in your home exactly as the card lists - a light, plug or fan, or a lock, door, alarm or other device; a door or lock that opens stays open until it is changed back"),
    "send_file_to_phone": ("no", "outbound", "sends the one file named on the card to your own paired phone; a copy then stays on the phone until you delete it there"),
})

# --------------------------------------------------------------------------
#   Writing a message in Slack or a phone app (jarvis_messaging.py, 2026-12-10)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool,
# never a new patch). ONE card per message, naming where it goes and the whole
# text; the tool's own name IS its action, the shape `send_text_message` uses.
# "no"/"outbound": a sent message cannot be unsent from here, and other people
# read it. The denial rule keeps one "no" from becoming a standing rule.
_TOOL_ACTIONS.update({
    "send_message": "send_message",
})
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "send_message",  # jarvis_messaging.py acts only on tier "ask": ONE card per message, naming where it goes and the whole text; a denial answers that one card and must not become a standing rule (2026-12-10)
}
_RISK.update({
    "send_message": ("no", "outbound", "sends one message in your name to the Slack channel or phone app named on the card, word for word as the card shows it; a sent message cannot be unsent or edited from here, and other people will read it"),
})

# --------------------------------------------------------------------------
#   Making a new office file (jarvis_office.py, 2026-12-11)
# --------------------------------------------------------------------------
# `office_create_file` is the action the `my_files` tool's `make_file` is asked
# under (a NEW spreadsheet, Word document or slide deck, in a folder the owner
# listed under "Folders Jarvis may look in"). It has its own "ask" line in both
# shipped settings copies and `jarvis_office.prepare()` refuses any other tier,
# so it asks every time; the row only makes the card say what really happens.
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + repair tool).
_TOOL_ACTIONS.update({
    "office_create_file": "office_create_file",
})
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "office_create_file",  # jarvis_office.py acts only on tier "ask": ONE card per new file; a denial answers that file, never a standing rule (2026-12-11)
}
_RISK.update({
    "office_create_file": ("yes", "local", "writes ONE new spreadsheet, document or slide file in a folder you listed, with exactly the text the card shows; no existing file is changed or overwritten (a new name is used instead), nothing is sent anywhere, and the new file can be deleted again, which is the whole change"),
})

# --------------------------------------------------------------------------
#   Comparing the local models (jarvis_model_compare.py, 2026-12-11)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool,
# never a new patch). ONE card before a comparison starts: it loads each model
# on the graphics cards in turn, which slows everything else for a long while.
_RISK.update({
    "model_compare_run": ("yes", "local", "loads each model you have installed, one after another, on the graphics cards in this PC and asks it test questions, so Atlas may answer slowly or not at all until it finishes; it never changes which model Atlas uses, and the dated results are saved on this PC only"),
})

# --------------------------------------------------------------------------
#   Locking or unlocking a private file (jarvis_lock_card.py, 2026-12-11)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool,
# never a new patch). ONE card per change; "ask" in both shipped settings copies,
# and the module refuses any other tier. A denial answers that one change.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "lock_private_file",  # jarvis_lock_card.py acts only on tier "ask": a denial answers that one change, never a standing rule (2026-12-11)
}
_RISK.update({
    "lock_private_file": ("yes", "local", "scrambles one private file on this PC (memory, reminders, habits, mood notes, receipts or the corrections notebook) so a copy taken off the PC cannot be read, or, for Unlock, puts it back as an ordinary file; the change is made when Atlas next starts, a plain copy is kept until you delete it, nothing is sent anywhere, and the original is put back if anything fails"),
})

# --------------------------------------------------------------------------
#   Reading ONE job page (jarvis_job_read.py, 2026-12-11)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool,
# never a new patch). ONE card per page, raised before anything is fetched.
_RISK.update({
    "job_page_read": ("no", "outbound", "makes this PC fetch the one web page named on the card, to check a job posting for the warning signs of a fake job; that website will see the address of this PC and the request cannot be taken back; nothing of yours (resume, email, files, memory) goes with it, and no link on the page is followed"),
})

# --------------------------------------------------------------------------
#   Deep research (jarvis_deep_research.py, 2026-12-12)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool,
# never a new patch). TWO cards per report: the search words, then the pages.
_RISK.update({
    "deep_research_search": ("no", "outbound", "makes this PC send the search words printed on the card to your chosen web search provider, to start a research report; only those words leave this PC (no memory, email, files or chat), the provider sees them and the internet address of this PC, and it cannot be taken back; a second card lists the pages before any is read"),
    "deep_research_read": ("no", "outbound", "makes this PC fetch each web page listed on the card once, to write a research report from them; those websites will see the address of this PC and the requests cannot be taken back; nothing of yours goes with them, no link on a page is followed, and the words on the pages are outside text that is never saved"),
})

# --------------------------------------------------------------------------
#   Turning a recording into a transcript file (jarvis_transcripts.py, 2026-12-12)
# --------------------------------------------------------------------------
# `recording_transcript_write` is the action the `my_files` tool's `transcribe`
# is asked under (one recording in a folder the owner listed under "Folders
# Jarvis may look in" becomes ONE new transcript file beside it). It has its own
# "ask" line in both shipped settings copies and `jarvis_transcripts.prepare()`
# refuses any other tier, so it asks every time; the rows only make the card say
# what really happens. HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base
# + repair tool, never a new patch).
_TOOL_ACTIONS.update({
    "recording_transcript_write": "recording_transcript_write",
})
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "recording_transcript_write",  # jarvis_transcripts.py acts only on tier "ask": ONE card per recording; a denial answers that recording, never a standing rule (2026-12-12)
}
_RISK.update({
    "recording_transcript_write": ("yes", "local", "turns the speech in one recording - or in each recording directly inside one folder, one at a time - into words on this PC and saves each as a NEW transcript file beside it; no recording is changed, no existing file is overwritten (a new name is used instead), nothing is sent anywhere, and the new files can be deleted again, which is the whole change"),
})

# --------------------------------------------------------------------------
#   Undoing a tool update (jarvis_tool_updates.py, 2026-12-13)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool,
# never a new patch). ONE card listing every Python package and the exact
# version it goes back to; the module refuses any tier but "ask", like the
# update's own `modify_own_code` card, and its row is "hard"/"local" like that
# one. It takes the same two-press guard as that card, in the same category
# (live code or state). The card also marks itself `replaces` in its detail,
# so a live gate without the last two entries (they are not carried by
# tools/repair_live_backend_gaps.py: a live gate may predate both tables) still
# asks for the second press, under the generic, more cautious words.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "tool_update_undo",  # jarvis_tool_updates.py acts only on tier "ask": ONE card per undo; a denial answers that one undo, never a standing rule (2026-12-13)
}
_RISK.update({
    "tool_update_undo": ("hard", "local", "puts the Python packages Atlas runs on back to the exact versions the card lists, from the list saved just before the last tool update, and removes the packages that update added; pip downloads those versions from PyPI and changes no other package; nothing of yours is sent, and updating again is the way back"),
})
_REPLACES_ACTIONS = _REPLACES_ACTIONS | {
    "tool_update_undo",  # jarvis_tool_updates.py: the Python packages Atlas runs on go back to older versions (2026-12-13)
}
_REPLACES_KINDS.update({
    "tool_update_undo": "replaces_code_or_state",
})

# --------------------------------------------------------------------------
#   Emptying the vault's trash from chat (jarvis_vault_tools.py, 2026-12-13)
# --------------------------------------------------------------------------
# `vault_delete` op=empty used to be decided under `delete_vault_notes`, whose
# words promise "every byte is kept" - untrue for emptying the trash, which
# deletes for good. The agent now looks op=empty up as `vault_empty_trash`, and
# this row sends it to `empty_vault_trash`: the card that says it cannot be
# undone (its `_RISK` row is above). Every other op stays on `delete_vault_notes`.
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool,
# never a new patch).
_TOOL_ACTIONS.update({
    "vault_empty_trash": "empty_vault_trash",
})

# --------------------------------------------------------------------------
#   Atlas's trash bin (jarvis_trash.py, 2026-12-13)
# --------------------------------------------------------------------------
# The owner's ask: anything Atlas deletes waits in one trash first, for a keep
# time he chooses (a default, per item type, per item), then goes for good on
# its own. Two cards, and only two:
#
#   * `trash_delete_for_good` - emptying the trash, or deleting one or several
#     items in it for good, by hand. "no"/"local": the files are unlinked, no
#     copy is kept, so a person's yes (Windows Hello, or the phone's own
#     fingerprint) is required. The card lists every item, its type, age and
#     size, and the total; a trash that changed meanwhile deletes nothing.
#   * `trash_keep_shorter` - a shorter keep time (things would be deleted
#     sooner). "yes"/"local": the card itself deletes nothing - every item still
#     gets its day-before heads-up - and a longer time can be set again; the
#     card names every item that would now go sooner.
#
# Automatic deletion when an item's time is up is the owner's OWN setting, not
# an approval, so it raises no card. A denial answers that one card, never a
# standing rule. HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the
# repair tool, never a new patch).
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "trash_delete_for_good",  # jarvis_trash.py acts only on this card: a denial answers that one list of items (2026-12-13)
    "trash_keep_shorter",  # jarvis_trash.py acts only on this card: a denial answers that one change (2026-12-13)
}
_RISK.update({
    "trash_delete_for_good": ("no", "local", "deletes the items named on the card from Atlas's trash for good - this cannot be undone, no copy is kept and neither app can put one back; the card lists every item with its type, age and size and the total first, and a denial deletes nothing"),
    "trash_keep_shorter": ("yes", "local", "makes Atlas's trash keep things for less time, so the items the card names would be deleted for good sooner; saying yes deletes nothing at once - each item still gets its heads-up the day before - and a longer time can be set again"),
})

# --------------------------------------------------------------------------
#   Overnight research (jarvis_overnight.py, 2026-12-15)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool,
# never a new patch). ONE card per question, raised when the owner asks; its yes
# is the one capability frozen onto that night's job.
_RISK.update({
    "overnight_research": ("no", "outbound", "makes this PC send the search words printed on the card to your chosen web search provider tonight, unattended, for one research question; only those words leave this PC (no memory, email, files or chat), the provider sees them and the internet address of this PC, and it cannot be taken back; no page is opened, and the AI model on this PC writes the answer for the morning"),
})

# --------------------------------------------------------------------------
#   Cloud review for complex changes (jarvis_cloud_review.py, 2026-12-18)
# --------------------------------------------------------------------------
# THE ROWS ARE HERE, AT THE END OF THE FILE, for the reason every block above
# gives: nearly every line inside `_RISK`, `_TOOL_ACTIONS` and
# `_NO_RULE_FROM_DENIAL` is an earlier patch's hunk context, and the end of
# this file is the one region no patch's hunk claims. The updates run at
# import, before any `check()` or `risk_for()` call, so the gate sees the rows
# exactly as if they sat inside the literal. NO NEW PATCH, per the owner's
# ruling of 2026-11-14: `unknown-risk-approvable.patch` must stay the last
# patch that writes this file, and this block is what keeps that true.
#
# WHAT THE CARD IS. `jarvis_cloud_review.py` offers ONE bounded cloud review
# of a complex or risky change (3+ files, 150+ lines, a security or
# architecture path, or an explicit ask), after a per-review card that shows
# EVERY BYTE of the packet: the redacted diff (or, when it is too large, the
# stated bounded subset of it with every changed file listed and the omitted
# lines counted), the review question, the test results and a fixed
# instruction. The owner's ruling of 2026-12-18: "Cap the packet to fit the
# card; show every byte. No preview-only approval; never send any byte the
# owner did not see on the card."
#
# WHY "no" AND "outbound". Outbound: the packet leaves this PC for DeepSeek's
# API, with the key this PC already saves, and cannot be taken back. "no":
# what is sent cannot be unsent, and the cloud's findings are advice that the
# local model then has to act on; the card is a risky approval (Windows Hello
# on the PC, the phone's own signed approval) and no swipe. The cloud gets no
# tools and edits nothing.
#
# WHY `_NO_RULE_FROM_DENIAL`. A denial answers the ONE review it was shown
# for - "not this change, not now" - and must not write a standing rule that
# stops Atlas offering a cloud review ever again. The owner may say yes to the
# next change. Without this line a denial is offered to the memory queue as a
# candidate rule ("I do not want Jarvis to cloud review without asking").
#
# `_TOOL_ACTIONS` has no row for it: `cloud_review` is not a model tool, it is
# the action the module's own per-review card is raised under.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "cloud_review",  # jarvis_cloud_review.py acts only on this card: a denial answers that one review (2026-12-18)
}
_RISK.update({
    "cloud_review": ("no", "outbound", "sends the exact packet shown on the card - the redacted diff (or, for a large change, the stated bounded subset with every changed file listed and the omitted lines counted), the review question and the test results - to DeepSeek for one bounded review; the cloud returns findings only, the local model makes every edit and runs every test, and what is sent cannot be taken back"),
})


# ---------------------------------------------------------------------------
# TRUST LEVELS (2026-12-12, the owner's picks; PR #2240). Four lines of
# [autonomy.tiers] that the agent reads to decide whether one harmless step
# needs its card: two phone rows that ship "auto", a PC-window row that ships
# "ask", and the browser box, whose in-app choice writes "auto". Plus the
# app-notes choice (`app_notes`, kept in its own file, not a tier line), which
# both apps name as an action on "What asks first". None is a
# card the gate raises by itself, but every tier line that can say "auto" must
# have a row (`unknown-risk-approvable.patch`'s missing-row rule), so each is
# classified here: reversible, and local except the website read, which
# reaches the site. At the end of the file for the reason every block above
# gives, with no new patch; `tools/repair_live_backend_gaps.py`
# (`trust-level-risk`) carries the same rows to an installed PC.
_RISK.update({
    "phone_everyday": ("yes", "local", "opens an app on your phone's app list that you named, searches inside it, or presses a media or volume key, on your own phone; nothing is typed, sent or bought, and the app can simply be closed again"),
    "phone_screen_read": ("yes", "local", "reads the screen of a phone app you named, only while that app is in front and never a bank, wallet, password, messages or Settings app; the words stay on this PC and nothing on the phone is changed"),
    "computer_read_named": ("yes", "local", "reads one window on this PC that you named, never a money, password, mail or messages window; nothing is typed, clicked or sent"),
    "browser_read_named": ("yes", "internet", "opens and reads a website you named yourself, never a bank, password manager, webmail or health site; nothing is typed, clicked or submitted, but the site sees the visit"),
    "app_notes": ("yes", "local", "keeps a short note on how to use an app on your phone's app list - where its search is, which tab holds your albums; never an address, code or password, and every saved note is listed with a Forget"),
})


# --------------------------------------------------------------------------
#   Helpers (jarvis_helpers.py, 2026-12-19)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool,
# never a new patch). ONE card per job, raised BEFORE any helper starts, that
# prints every piece and what each helper may read. Helpers only read: a web
# search or a page read still raises its own card, GitHub reads and file reads
# stay card-free as they are in chat, and anything else is refused by the
# helper's own gate before this gate is asked.
#
# WHY "yes" AND "outbound". Nothing is changed, sent or deleted, so it is
# reversible; a GitHub helper's card-free reads reach api.github.com with the
# token this PC already saves, so it is outbound.
#
# WHY `_NO_RULE_FROM_DENIAL`. A denial answers the ONE job it was shown for and
# must not become a standing rule that stops Atlas offering helpers again.
#
# `_TOOL_ACTIONS` has no row for it: `helpers_start` is not a model tool, it is
# the action the module's own per-job card is raised under.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "helpers_start",  # jarvis_helpers.py: a denial answers that one job (2026-12-19)
}
# Two questions per job (the owner's pick, 2026-12-24). `helpers_start_web` is question one when a
# piece uses the web: its yes also sends the search words printed on it, so it cannot be taken
# back ("no"). `helpers_read` is question two: every page address, before any is read.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "helpers_start_web",  # jarvis_helpers.py: a denial answers that one job (2026-12-24)
    "helpers_read",  # jarvis_helpers.py: a denial answers that one page list (2026-12-24)
}
_RISK.update({
    "helpers_start_web": ("no", "outbound", "starts the mini agents listed on the card and sends the search words printed on it to your chosen web search provider; only those words leave this PC (no memory, email, files or chat), the provider sees them and the internet address of this PC, and that cannot be taken back; a second card lists the web pages before any is read, and each mini agent only reads - nothing is sent, changed, merged or deleted"),
    "helpers_read": ("no", "outbound", "makes this PC fetch each web page listed on the card once, for your mini agents to read; those websites will see the address of this PC and the requests cannot be taken back; nothing of yours goes with them, no link on a page is followed, and the words on the pages are outside text that is never saved"),
})
_RISK.update({
    "helpers_start": ("yes", "outbound", "starts the helpers listed on the card, one after another on the model already loaded on this PC; each sees only its own piece and only reads - a web search or a page read still asks on its own card, and GitHub and file reads need no card, as in chat; nothing is sent, changed, merged or deleted"),
})

# --------------------------------------------------------------------------
#   Booking and buying (jarvis_payments.py, 2026-12-12)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool,
# never a new patch). ONE card each; the module refuses any tier but "ask",
# and a denial answers that one card, never a standing rule.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "payments_enable",   # jarvis_payments.py acts only on tier "ask": one way of paying, or one cap raise (2026-12-12)
    "purchase_approve",  # jarvis_payments.py acts only on tier "ask": ONE card per purchase (2026-12-12)
}
_RISK.update({
    "payments_enable": ("yes", "local", "turns on one way of paying named on the card (paying on the phone, one-time cards from your card service, or your card saved on this PC), or raises the purchase cap for one purchase; every purchase still raises its own card with the shop and the exact price, and you can turn it off again at once"),
    "purchase_page_read": ("no", "outbound", "makes this PC fetch the one shop page named on the card, to find the item and its price; that website will see the address of this PC and the request cannot be taken back; nothing of yours goes with it, no link on the page is followed, and nothing is bought"),
    "purchase_approve": ("no", "outbound", "approves the one purchase on the card - the shop, every item and the price - and hands you the shop's link to pay there yourself; Atlas pays nothing, and if anything about the purchase changes a new card is needed"),
})

# --------------------------------------------------------------------------
#   Screen history (jarvis_screen_history.py, 2026-12-12)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool,
# never a new patch). ONE card to turn it on; the module refuses any tier but
# "ask", and a denial answers that one card, never a standing rule.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "screen_history_on",  # jarvis_screen_history.py acts only on tier "ask": ONE card to turn it on (2026-12-12)
}
_RISK.update({
    "screen_history_on": ("yes", "local", "turns on screen history: once a minute this PC keeps the words of the window in front, never a picture, encrypted on this PC for the days the card names, skipping password boxes, private windows, Protected from Atlas and your Never look at list; nothing is sent anywhere or read by a model, and you can pause it, turn it off or delete it at any time"),
})

# --------------------------------------------------------------------------
#   Importing ONE skill from an outside skill market (jarvis_skill_import.py,
#   2026-12-19; the owner's "Start all 5", item 3)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool,
# never a new patch). `skill_market_fetch` is not a model tool: it is the action
# the module's own download card is raised under, before this PC contacts
# clawhub.ai or GitHub for ONE named skill. "ask" in both shipped settings
# copies, and the module refuses any other tier.
#
# WHY "no" AND "outbound". Outbound: the request reaches a company's site and
# cannot be taken back (it learns this PC's address and the skill's name).
# The download itself only lands in a staging folder and is scanned - installing
# is the existing `modify_own_code` card and turning on is the existing ON card -
# but the contact is the part a yes cannot undo.
#
# WHY `_NO_RULE_FROM_DENIAL`. A denial answers that one skill ("not this one,
# not now") and must not become a standing rule that stops imports for good.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "skill_market_fetch",  # jarvis_skill_import.py acts only on tier "ask": ONE card per skill download; a denial answers that one skill (2026-12-19)
}
_RISK.update({
    "skill_market_fetch": ("no", "outbound", "makes this PC download ONE skill named on the card from ClawHub or the official Hermes skills, sending only that skill's name and version; the download is kept in a staging folder and scanned, nothing is installed, turned on or run, and the request cannot be taken back"),
})


# An old or deleted page from the Internet Archive (jarvis_webarchive.py). At
# the END of the file and through tools/repair_live_backend_gaps.py to the
# owner's install, never a patch (the owner's ruling of 2026-11-14). The tool's
# own name IS the action name; a denied card answers that one card.
_RISK.update({
    "web_archive": ("no", "outbound", "makes this PC tell the Internet Archive (archive.org) the address on the card and fetch its saved copy; archive.org will see the address and this PC's address, which cannot be taken back, and the words are outside text - never learned, never acted on"),
})
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "web_archive",  # jarvis_webarchive.py acts only on tier "ask": ONE card per old copy; a denial answers that one card and must not become a standing rule
}
_TOOL_ACTIONS.update({
    "web_archive": "web_archive",
})

# --------------------------------------------------------------------------
#   Removing a local model (jarvis_model_disk.py, 2026-12-21)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool,
# never a new patch). Not a model tool: it is the action the module's own card
# is raised under, and the module refuses any tier but "ask". "no": only a fresh
# download brings a removed model back. "local": nothing leaves this PC.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "remove_model",  # jarvis_model_disk.py acts only on tier "ask": a denial answers that one removal (2026-12-21)
}
_RISK.update({
    "remove_model": ("no", "local", "deletes the model or models named on the card from this PC's disk; presets that use them stop working until each is downloaded again"),
})

# --------------------------------------------------------------------------
#   "Test this model" (jarvis_model_test.py, 2026-12-21)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool,
# never a new patch). ONE card before a test starts.
_RISK.update({
    "model_test_run": ("yes", "local", "unloads the model Atlas is using and measures one model at bigger and bigger window sizes on the graphics cards in this PC, so Atlas may not answer until it finishes; it puts the model back afterwards, never changes which model Atlas uses, and the results are saved on this PC only"),
})

# --------------------------------------------------------------------------
#   Updating Ollama (jarvis_ollama_update.py, 2026-12-21)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (base + the repair tool, never a new patch).
# Not a model tool: it is the action that module's own update card is raised
# under, and "ask" in both shipped settings copies. "no" and "outbound": a
# download from GitHub and a program replaced, with no undo button.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "update_ollama",  # one card per update; a "no" answers that one (2026-12-21)
}
_RISK.update({
    "update_ollama": ("no", "outbound", "downloads Ollama's official installer from GitHub, checks it is signed by Ollama Inc. and is the version named, stops the local model servers, installs it and starts them again; the old version can be put back only by installing it again"),
})

# --------------------------------------------------------------------------
#   Naming the speakers in a transcript (jarvis_transcripts.py step 3, 2026-12-12)
# --------------------------------------------------------------------------
# `transcript_speaker_names` is the action the `my_files` tool's `name_speakers` is
# asked under: the speaker labels in ONE transcript Atlas made are renamed in
# place, after the File Guardian has copied the old version. Its own "ask" line
# is in both shipped settings copies and the module refuses any other tier.
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + repair tool).
_TOOL_ACTIONS.update({
    "transcript_speaker_names": "transcript_speaker_names",
})
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "transcript_speaker_names",  # jarvis_transcripts.py acts only on tier "ask": ONE card per transcript; a denial answers that transcript, never a standing rule (2026-12-12)
}
_RISK.update({
    "transcript_speaker_names": ("yes", "local", "changes only the speaker names in ONE transcript file Atlas made (for example Speaker 1 becomes Grandma) - never the words people said; the version before is saved by the File Guardian first, so it can be put back; nothing is sent anywhere"),
})

# --------------------------------------------------------------------------
#   Making a clean copy of a transcript (jarvis_transcripts.py step 4, 2026-12-12)
# --------------------------------------------------------------------------
# `transcript_clean_write` is asked under the `my_files` tool. Its own "ask" line is in both
# shipped settings copies and the module refuses any other tier. HERE, AT THE
# END OF THE FILE (the 2026-11-14 ruling: base + repair tool, never a patch).
_TOOL_ACTIONS.update({
    "transcript_clean_write": "transcript_clean_write",
})
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "transcript_clean_write",  # jarvis_transcripts.py acts only on tier "ask": ONE card each; a denial answers that transcript, never a standing rule (2026-12-12)
}
_RISK.update({
    "transcript_clean_write": ("yes", "local", "writes a NEW clean copy beside one transcript Atlas made - or beside each one directly inside one folder - with um, uh and words said three or more times in a row taken out by fixed rules; nothing is added or reworded, the original transcript is not changed, no existing file is overwritten, nothing is sent anywhere, and the new files can be deleted again, which is the whole change"),
})

# --------------------------------------------------------------------------
#   Making a Word draft of a book from transcripts (jarvis_transcripts.py step 5, 2026-12-12)
# --------------------------------------------------------------------------
# `family_book_write` is asked under the `my_files` tool. Its own "ask" line is in both
# shipped settings copies and the module refuses any other tier. HERE, AT THE
# END OF THE FILE (the 2026-11-14 ruling: base + repair tool, never a patch).
_TOOL_ACTIONS.update({
    "family_book_write": "family_book_write",
})
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "family_book_write",  # jarvis_transcripts.py acts only on tier "ask": ONE card each; a denial answers that book, never a standing rule (2026-12-12)
}
_RISK.update({
    "family_book_write": ("yes", "local", "writes ONE NEW Word document beside the transcripts in one folder, with one chapter per transcript Atlas made, built from their own words by fixed rules (no model writes or rewrites anything); the transcripts are not changed, no existing file is overwritten, nothing is sent anywhere, and the new file can be deleted again, which is the whole change"),
})

# --------------------------------------------------------------------------
#   Gemini's free Live voice (jarvis_live_gemini.py, 2026-12-19)
# --------------------------------------------------------------------------
# AT THE END OF THE FILE for the same reason as the cloud review block above:
# no patch's hunk claims this region, so no new patch is needed and
# `unknown-risk-approvable.patch` stays the last patch that writes this file.
#
# WHAT THE CARD IS. The owner's pick of 2026-12-19 made Gemini's own Live
# voice one of Atlas Live's four free cloud routes. Before the relay opens,
# ONE card says exactly what goes: everything the owner says in this Live
# session, as sound, to generativelanguage.googleapis.com, until the session
# ends; that on Google's free tier Google may use it and people may read it;
# and that memory, email, files, passwords and settings are never sent (the
# relay opens Gemini with no tools, and a private question is answered on
# the PC). How often the card comes is the owner's own `approval` setting in
# jarvis_live_cloud.py: every time, once per Live session, or standing.
#
# WHY "no" AND "outbound". Spoken words cannot be unsaid once they reach
# Google, so the card is a risky approval (Windows Hello on the PC, the
# phone's own signed approval).
#
# WHY `_NO_RULE_FROM_DENIAL`. A denial answers this one session - "not now" -
# and must not write a standing rule against ever offering the voice again.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "live_cloud_voice",  # jarvis_live_gemini.py acts only on this card: a denial answers that one Live session (2026-12-19)
}
_RISK.update({
    "live_cloud_voice": ("no", "outbound", "sends everything you say in this one Live session, as sound, to Google's Gemini Live voice at generativelanguage.googleapis.com until the session ends, where on Google's free tier Google may use it and people may read it; memory, email, files, passwords and your settings are never sent, anything private you ask is answered on this PC instead, and what is said cannot be taken back"),
})

# --------------------------------------------------------------------------
#   A tool's result for Live's free cloud brain (jarvis_live_cloud_tools.py,
#   2026-12-19)
# --------------------------------------------------------------------------
# AT THE END OF THE FILE for the same reason as the blocks above.
#
# WHAT THE CARD IS. With Live's `tools` setting on "the cloud asks, this PC
# runs" and its `results` setting on "any result, after a card" (the owner's
# own picks of 2026-12-19), the result of a tool that is not on the
# not-private list goes to the free cloud service only after ONE card per
# result that shows exactly the text that would leave this PC - a file's text
# or an email included. This bends Atlas's first rule one result at a time,
# by the owner's choice; the private-safe choice, which is the starting one,
# never raises this card because it never sends such a result.
#
# WHY "no" AND "outbound". What is sent cannot be taken back.
# WHY `_NO_RULE_FROM_DENIAL`. A denial keeps that one result here; the cloud is
# told one fixed sentence instead, and no standing rule is written.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "live_cloud_tool_result",  # jarvis_live_cloud_tools.py acts only on this card: a denial keeps that one result on this PC (2026-12-19)
}

# --------------------------------------------------------------------------
#   The model-switch card names the new model (the owner's choice, 2026-12-22)
# --------------------------------------------------------------------------
# The second card that names its subject (see notice_for's own note on the
# first). jarvis_card_words.name_the_model takes only a plain model name.
_notice_without_model = notice_for


def notice_for(item: dict) -> dict:
    notice = _notice_without_model(item)
    try:
        import jarvis_card_words
        return jarvis_card_words.name_the_model(item, notice)
    except Exception:
        return notice
_RISK.update({
    "live_cloud_tool_result": ("no", "outbound", "sends exactly the text shown on the card - one tool's result, cut to at most 3,500 characters, which can be a file's text or an email - to Live's free cloud service so it can finish answering your Live question; anything that looks like a password, key or card number is never sent, and what is sent cannot be taken back"),
})

# --------------------------------------------------------------------------
#   One plan card per job, and trusted mode (jarvis_trusted.py, 2026-12-23)
# --------------------------------------------------------------------------
# AT THE END OF THE FILE for the same reason as the blocks above.
#
# Neither writes anything on GitHub by itself. A yes on `github_plan` lets the
# writes listed on that card run without a card each; a yes on
# `github_trusted_mode` does the same for GitHub writes in one repository for at
# most an hour. A denial is about that one card, so no standing rule comes of it.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "github_plan",
    "github_trusted_mode",
}
_TOOL_ACTIONS.update({"github_plan": "github_plan"})
_RISK.update({
    "github_plan": ("no", "outbound", "says yes ahead of time to every GitHub write listed on the card, each once, on the repository, pull request, branch, file and commit it names, for at most an hour; anything not listed asks on its own card, and a write that has happened may not be undoable"),
    "github_trusted_mode": ("no", "outbound", "for at most one hour, lets Atlas merge, push to a pull request's branch, comment, open and close issues and do its other GitHub writes in one repository without asking each time; it never covers email, files, passwords or spending, and what was merged or pushed cannot be taken back"),
})

# --------------------------------------------------------------------------
#   Actions that had no rating (the owner's choice of 2026-12-23)
# --------------------------------------------------------------------------
# AT THE END OF THE FILE for the same reason as the blocks above. Without a
# row each was "unclassified": treated as the worst case, so approving it
# always asked for a fingerprint or Windows Hello. No tier changes: each
# still asks exactly when it asked before.
_RISK.update({
    "memory_manage": ("hard", "local", "marks one saved fact as forgotten, so Atlas stops using it; it stays in the history marked forgotten"),
    "import_notion_export": ("hard", "local", "writes a new folder of notes into your vault from a Notion export on this PC; the export itself is not changed"),
    "organize_obsidian_vault": ("hard", "local", "tidies the notes in your vault as the plan shows, keeping a copy of each original so one Undo puts them back; no note is deleted"),
    "conversation_clear": ("no", "local", "deletes one saved chat from this PC and it cannot be brought back; the facts learned from it are kept"),
    "desktop_update": ("no", "outbound", "downloads the new version of Atlas and replaces the program and the backend folder on this PC; there is no button to put the old program back"),
    "sandbox_file_run": ("hard", "local", "runs the script shown on the card with read access to the files it names; the files are not changed"),
    "check_tool_updates": ("yes", "outbound", "asks PyPI, crates.io and GitHub over the internet whether newer versions of your tools exist; nothing is installed"),
})

# --------------------------------------------------------------------------
#   "A sent suggestion counts as your words" (jarvis_prompt_coach.py,
#   2026-12-23)
# --------------------------------------------------------------------------
# AT THE END OF THE FILE for the same reason as the blocks above; a live
# install gets these rows from tools/repair_live_backend_gaps.py.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "learning_suggestions_enable",  # jarvis_prompt_coach.py acts only on tier "ask": ONE card to turn the setting on; a denial answers that one card (2026-12-23)
}
_RISK.update({
    "learning_suggestions_enable": ("yes", "local", "lets Jarvis save facts about you from a prompt coach suggestion you chose to send, although the coach wrote the words; pasted or shared text still never counts, sensitive topics still wait for your yes, nothing is sent anywhere, every saved fact is listed with Forget, and turning it off is immediate"),
})

# --------------------------------------------------------------------------
#   "Start web search by itself" (jarvis_docker.py, 2026-12-23)
# --------------------------------------------------------------------------
# AT THE END OF THE FILE for the same reason as the blocks above.
# One card turns it on; after that SearXNG starts when a search needs it, with
# no card. "outbound", so the card asks for Windows Hello on the PC and the
# screen lock on the phone, as every standing loosening does.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "docker_autostart_on",  # jarvis_docker.py acts only on tier "ask": one card turns it on; a "no" answers that one (2026-12-23)
}
_RISK.update({
    "docker_autostart_on": ("yes", "outbound", "lets Jarvis start SearXNG, the search program on this PC that asks outside search engines, when a web search needs it, without a card each time; only the container already on this PC is started, nothing is downloaded or created, and turning it off is instant"),
})

# --------------------------------------------------------------------------
#   The chat calendar tool's rows (jarvis_agent's `calendar_write`, 2026-12-26)
# --------------------------------------------------------------------------
# AT THE END OF THE FILE for the same reason as the blocks above; a live
# install gets these rows from tools/repair_live_backend_gaps.py. ONE card per
# event, showing everything that will be saved, on the Atlas calendar on this
# PC only. "hard": a removed event cannot be put back from a button.
_TOOL_ACTIONS.update({"calendar_write": "calendar_write"})
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "calendar_write",  # the chat calendar tool acts only on tier "ask": a denial answers that one card (2026-12-26)
}
_RISK.update({
    "calendar_write": ("hard", "local", "adds, changes or removes the one event named on the card, on the Atlas calendar on this PC; nothing is sent to Google or anywhere else, and a removed event cannot be brought back"),
})

# --------------------------------------------------------------------------
#   A locked view copy (jarvis_view_copy.py, 2026-12-26)
# --------------------------------------------------------------------------
# AT THE END OF THE FILE for the same reason as the blocks above; a live
# install gets these rows from tools/repair_live_backend_gaps.py.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "make_view_copy",  # jarvis_view_copy.py acts only on tier "ask": ONE card per copy; a "no" answers that one copy (2026-12-26)
}
_RISK.update({
    "make_view_copy": ("no", "local", "writes one locked file of the chat messages or story pages listed on the card to a folder on this PC, for you to send yourself; Atlas sends nothing, but once you have sent it, it cannot be taken back"),
})

# --------------------------------------------------------------------------
#   Moving a model to a faster drive (jarvis_model_disk.py, 2026-12-26)
# --------------------------------------------------------------------------
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "move_model",  # jarvis_model_disk.py acts only on tier "ask": a "no" answers that one move (2026-12-26)
}
_RISK.update({
    "move_model": ("yes", "local", "moves one local model's files to another drive on this PC, or back; each file is copied and checked before the original is replaced with a link to it, and saying \"move it back\" undoes it"),
})

# --------------------------------------------------------------------------
#   Cloud help for one mini agent (jarvis_helpers.py, 2026-12-26)
# --------------------------------------------------------------------------
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling). ONE card each time a
# mini agent asks the cloud: it prints every word sent, the service, its
# address and its model. "no"/"outbound": what is sent cannot be taken back.
# A denial answers that one request, never a standing rule. Not a model tool,
# so `_TOOL_ACTIONS` has no row.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "helpers_cloud_help",  # jarvis_helpers.py: a denial answers that one cloud request (2026-12-26)
}
_RISK.update({
    "helpers_cloud_help": ("no", "outbound", "sends the exact words printed on the card - a fixed instruction, one mini agent's piece and what it found, after the secret check - to the cloud service named on the card, once; nothing else of yours goes (no chats, memory, email, files or the rest of the job), it counts against that service's money limit, and what is sent cannot be taken back"),
})

# --------------------------------------------------------------------------
#   The file cleaner (jarvis_file_cleaner.py, 2026-12-26)
# --------------------------------------------------------------------------
# AT THE END OF THE FILE for the same reason as the blocks above; a live
# install gets these rows from tools/repair_live_backend_gaps.py.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "file_cleanup_recycle",  # jarvis_file_cleaner.py acts only on tier "ask": ONE card per lot of pictures; a denial answers that lot, never a standing rule (2026-12-26)
}
_RISK.update({
    "file_cleanup_recycle": ("yes", "local", "moves the old pictures named on the card into the Windows Recycle Bin, after first writing the words read from each into a new note in the same folder; nothing is deleted for good, nothing is sent anywhere, and each picture can be put back from the Recycle Bin"),
})

# --------------------------------------------------------------------------
#   The Story desk's chat tools (story_look, story_add; 2026-12-26)
# --------------------------------------------------------------------------
# AT THE END OF THE FILE for the same reason as the blocks above; a live
# install gets these rows from tools/repair_live_backend_gaps.py. Looking needs
# no card and never reaches the gate; every addition is ONE card.
_TOOL_ACTIONS.update({"story_add": "story_add", "story_look": "story_look"})
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "story_add",  # story_add acts only on tier "ask": a denial answers that one card (2026-12-26)
}
_RISK.update({
    "story_look": ("yes", "local", "reads who is on your Story desk and how one story is coming along; nothing is changed or sent anywhere"),
    "story_add": ("yes", "local", "saves the person, idea or note shown on the card to the Story desk on this PC; no page of a story is changed, and you can remove it there"),
})

# --------------------------------------------------------------------------
#   Bedtime work (jarvis_bedtime.py, 2026-12-27)
# --------------------------------------------------------------------------
# AT THE END OF THE FILE for the same reason as the blocks above; a live
# install gets these rows from tools/repair_live_backend_gaps.py. ONE card per
# night, raised when the owner says they are going to bed.
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "bedtime_work",  # jarvis_bedtime.py acts only on tier "ask": a denial answers that one night (2026-12-27)
}
_RISK.update({
    "bedtime_work": ("no", "outbound", "lets Atlas work through the tasks printed on the card while you are away, for up to 6 hours: it sends only the search words printed there to your chosen web search provider, and writes drafts and summaries with the AI model on this PC; where the card says so it downloads your pull request, edits a copy on this PC and runs its checks only inside the locked box; nothing is sent, pushed, bought or changed"),
})

# --------------------------------------------------------------------------
#   The roadmap (jarvis_roadmap.py, 2026-12-16)
# --------------------------------------------------------------------------
# One card: adding an idea or moving its status is pushed to GitHub only after
# a person's yes. "leaves": the words and files go to a public repository.
# HERE, AT THE END OF THE FILE (the 2026-11-14 ruling: base + the repair tool).
_NO_RULE_FROM_DENIAL = _NO_RULE_FROM_DENIAL | {
    "roadmap_push",  # jarvis_roadmap.py acts only on this card: a denial answers that one change (2026-12-16)
}
_RISK.update({
    "roadmap_push": ("yes", "leaves", "commits the roadmap change named on the card (the words, links and files) and pushes it to the branch roadmap/from-atlas of the repository on GitHub, which is public; it never touches main, and saying no changes nothing"),
})

# --------------------------------------------------------------------------
#   The cards that said "Unknown action" (the owner's choice, 2026-12-30)
# --------------------------------------------------------------------------
# AT THE END OF THE FILE for the same reason as the blocks above; a live
# install gets these rows from tools/repair_live_backend_gaps.py. Each of these
# had an "ask" line and a written title but no row, so its card said "Unknown
# action", whatever it did.
#
# NO CHECK IS LOST BY RATING THEM. Without a row each needed Windows Hello or
# the phone's fingerprint, and could never be loosened below "ask". Both stay:
# a row that is local and undoable has its action in
# jarvis_owner_check.ALWAYS_CHECKED_ACTIONS, and _KEEPS_ASKING below holds the
# tier. backend/test_card_labels.py compares both with how they were.
_CARDS_RATED_LATE = {
    "browser_pay_saved_card": ("no", "outbound", "pays the total on the card to the website named there, with the card that website already has saved for you; money leaves your account and only the shop can give it back"),
    "change_approval_policy": ("yes", "local", "makes Atlas ask less about the one thing named on the card: fewer cards, one yes instead of two, or no Windows Hello; making it strict again is instant"),
    "chat_notes_on": ("yes", "local", "lets the AI model on this PC read your own messages in saved chats and keep short topic notes from them; nothing is sent anywhere, and turning it off is instant"),
    "chatbot_terms_warning_off": ("yes", "local", "hides one warning, that a chatbot's terms may not allow a program to use it, from the cards named here; every card still asks, and turning the warning back on is instant"),
    "control_browser": ("no", "outbound", "clicks and types in a browser as you, on the website named on the card; what a website is sent cannot be taken back"),
    "docker_service_start": ("yes", "outbound", "starts the one service named on the card on this PC, downloading it from the internet first if it is not here yet; you can stop it again at once"),
    "email_notes_on": ("yes", "local", "lets the AI model on this PC read your new email and keep a one-line note about each message; nothing is sent anywhere, and turning it off is instant"),
    "google_calendar_write": ("no", "outbound", "makes the one change on the card to your Google Calendar - adding, changing or deleting an event; anyone invited may be told, and that cannot be taken back"),
    "google_tasks_write": ("yes", "outbound", "adds the one task on the card to your Google Tasks, or ticks one off; you can remove it or untick it there"),
    "history_purge": ("no", "local", "deletes the chats from the days you chose from this PC, and erases the words of the facts they taught; there is no Undo and no copy is kept"),
    "learning_enable": ("yes", "local", "lets Atlas learn facts about you from what you type or say to it, on this PC; sensitive topics still follow your own setting, every fact is listed with Forget, and turning it off is instant"),
    "lower_the_voice_check_bar": ("yes", "local", "makes the voice check easier to pass, so a voice that is only like yours is more likely to be obeyed; raising the bar again is instant"),
    "protect_item": ("yes", "local", "stops Atlas from reading or changing the folder, file or program named on the card; taking the protection off again needs its own card"),
    "storage_cleanup": ("no", "local", "deletes the temporary files listed on the card that Atlas made on this PC, and moves the damaged ones to a quarantine folder; deleted files cannot be brought back"),
    "unprotect_item": ("yes", "local", "lets Atlas read and change the folder, file or program named on the card again; you can protect it again at any time"),
    "use_site_login": ("no", "outbound", "types the login you saved for the one website named on the card into that website, and nowhere else, so Atlas can work there as you; a sign-in cannot be taken back"),
    "vault_put": ("hard", "local", "keeps one password or key in Windows Credential Manager on this PC, under the name on the card; Atlas uses the name and never shows the value, and nothing is sent anywhere now"),
}
_RISK.update(_CARDS_RATED_LATE)

#: These could never run without a card while they had no row (check() forces an
#: unrated action to "ask"). A looser line in the settings file still cannot
#: change that now they have one.
_KEEPS_ASKING = frozenset(_CARDS_RATED_LATE)
_tiers_as_written = _tiers


def _tiers(framework: Optional[dict] = None) -> dict:
    got = _tiers_as_written(framework)
    if got:                       # an empty table means "unreadable": leave it so
        got.update({a: "ask" for a in _KEEPS_ASKING if got.get(a) != "never"})
    return got
