"""jarvis_backup.py - one locked backup file, a recovery code, restore with a
card (the owner's decision of 2026-09-27, CLAUDE.md; the design in
docs/CUTTING-EDGE-2026-09-26-round2-trust.md, "2. Encrypted backup and plain
restore"). docs/JARVIS-API.md section 45.

NEW MODULE, shipped whole. backup.patch adds one call at start-up,
`install(Handler, ...)`, which answers the twelve routes below (the same shape
as jarvis_documents.py). The tenth is `DISMISS_ROUTE` (2026-10-20): the last
restore's outcome is now PERSISTED in `last-restore.json` so a poll can never
swallow it, and dismissing it is an explicit POST rather than a side effect of
reading it.

THE 2026-10-21 AUDIT FIXES (independent audit of the 2026-10-20 slice;
`.dsh-scratch/AUDIT-678-BACKUP-FAIL-CLOSED-2026-10-21.md`, finding ids in the
code and the suite): `last-restore.json` never rides into a backup (M1); a
paired device cannot dismiss the notice while this PC still holds the safety
backup's unread one-time code, because that would destroy the only way to open
it (M2); a failed record write leaves an honest fallback marker, or removes the
stale record, so a restart never reports an older restore as the current one
(M3); the record is written under the same lock that publishes it (LOW-1); a
partial restore failure names what it had replaced (LOW-2); an exception in
verification is a clean refusal rather than a dead card thread (LOW-3); a
verification-failed safety backup is removed, or named if it cannot be (LOW-4);
and a successful apply re-checks the safety backup's presence/size and says so
if it has gone (LOW-5). The fail-closed order and the one-time-code rule are
UNCHANGED by all of that.

THE PHONE'S HALF (2026-10-13, the owner asked for a "Back up now" button on
the phone on 2026-10-10 and was told why not - this is the answer built for
real). Three routes: `STATUS_ROUTE` (read-only, any paired device) says what
the folder holds; `PREPARE_ROUTE` (any paired device) mints this run's one-time
recovery code and writes NOTHING; `COMMIT_ROUTE` writes the file when the
owner says he has kept the code - with that same code, so the code he kept is
the code that opens it. The owner upgraded this on 2026-10-24: the phone's
finish tap now makes the PC write the file (one tap, no step on the PC).
`COMMIT_ROUTE` is then bound to the caller that MINTED the run (the identity
`prepare` recorded) or to this PC (the typed-code fallback) - NOT to any other
paired device that merely learned or holds the same code; that guard, its
fallback for a run minted without an identity, and what it does not claim are
at COMMIT_ROUTE's own comment. The write is still done by this PC's backend,
into this PC's folder - only the trigger comes from the phone. That
deliberately relaxes the 2026-10-13 rule "a phone may ask, only the PC may
write"; the code AND the caller it was minted to are the authorisation, and the
residual risk is named at COMMIT_ROUTE's own comment and in docs/DECISIONS.md
(2026-10-24). See
PREPARE_ROUTE's own comment for why it is two calls rather than one: an
unfinished run must leave the folder exactly as it was, because a new backup
DELETES the oldest of the KEEP, and a file nobody can open is worse than no
new file at all.

THE OWNER'S DECISION (CLAUDE.md, 2026-09-27, answering
docs/OWNER-QUESTIONS-2026-09-27.md): "one locked backup file into a folder
the owner picks, a NordLocker (or other cloud-synced) folder included.
Locked with a recovery code only the owner has (shown once); Atlas keeps
only the last few. This bends rule 1 for that one locked file only, and the
app must say plainly that a lost code means a useless backup and that
erased facts stay in older backups until they age out."

THIS BENDS RULE 1 (docs/ARCHITECTURE.md invariant 1), on purpose, for this
one file only: a folder the owner picks can be one a cloud-sync program
(NordLocker, OneDrive, ...) uploads. Atlas itself sends nothing anywhere -
it only writes one encrypted file to a folder on this PC, exactly as
"Folders Atlas may look in" does - but if that folder is synced, the sync
program uploads it, the same as anything else the owner puts there. That is
the whole exception: one named file, encrypted before it is written, never
readable without a recovery code only the owner ever holds.

THE FOLDER - reused exactly, "Folders Atlas may look in"'s own picker
  * Setting it: only from this PC (jarvis_owner_check.from_this_pc), ONE
    approval card (action `change_own_config`, tier "ask" only - the same
    action jarvis_documents.py uses for adding a folder). Refused for the
    same places `jarvis_documents.check_folder` refuses (a drive's top, the
    whole user folder, Windows' folders, protected places): imported from
    there, not copied, so the two lists of refusals can never drift apart.
    A NordLocker-synced folder is an ordinary folder to Windows, so nothing
    special is needed for it.
  * "Back up now": no card. The owner already approved the folder, and
    pressing the button on the PC is the same shape as the Notion import
    (jarvis_documents.py) - an explicit action the owner started, writing
    only into a folder already on the list.

WHAT IS BACKED UP - verified against this repository's real file names,
2026-09-27 (the design doc's names had drifted: it said "history.db"; the
real file, made by jarvis_chat_log.py, is "chat-history.db")
  * The SQLite databases in SOURCE_DBS, snapshotted with the online backup API
    (`sqlite3.Connection.backup`, safe while Atlas keeps them open):
    memory.db, chat-history.db, schedule.db, feedback.db, projects.db, goals.db,
    and (2026-09-30) study.db, the review decks; and (2026-10-07) arbiter.db,
    jobs.db, ledger.db and watch.db, the files of the arbiter, jobs, ledger and
    watch modules; and (2026-10-08) tasks.db, the job list; and (2026-10-14)
    receipts.db, the action receipts and their Undo snapshots
    (jarvis_receipts.py); and (2026-10-21) price-radar.db, the flight price
    history (jarvis_price_radar.py) - a fare observed yesterday cannot be
    re-fetched, so the history is carried like the owner's other data; and
    (2026-11-02) habits.db and mood.db, the owner's own habit ticks and mood
    log (jarvis_habits.py, jarvis_mood.py) - the record of what he did and how
    the day felt, which he cannot retype and which nothing else copies; and
    (2026-12-12) workout.db, the owner's own training style and workout log
    (jarvis_workout.py), for the same reason; and (2026-12-26) subscriptions.db,
    the owner's own subscription list (jarvis_subscriptions.py) and
    post-drafts.db, the Facebook posts he is keeping ready
    (jarvis_post_drafts.py). A receipt holds the owner's own words - what changed,
    and what the thing looked like before - and a restore that put goals.db or
    projects.db back while dropping the receipts for those rows would leave
    Undo pointing at changes the archive had already replaced. The whole
    archive is encrypted, so the words are never in the clear.
  * Every `*.json` file directly in the Atlas settings folder (folders.
    json, asks_first.json, manner.json, and so on) - never a subfolder, so
    this glob can never reach into "voice" or "notes" by accident.
  * TWO named settings files the `*.json` glob above cannot match, because
    their extensions are not `.json` (`SETTINGS_NAMES`, 2026-10-13):
      - `config.toml` - the HUD's OWN settings, 10.9 KB, and until this
        change it was in NO backup of any kind: this module's only `.toml`
        was jarvis-framework.toml, which lives in the program folder, so
        every setting the owner changes in Atlas's own window lived in
        exactly one place on Earth. Its real contents were read and checked
        on 2026-10-13 before it was added: **it holds no secret of any
        kind** - see "WHAT `config.toml` ACTUALLY HOLDS" below, and
        `t_config_toml_holds_no_secret` in test_backup.py, which fails if
        that ever stops being true.
      - `speed.jsonl` - one JSON object per line, the response-speed
        measurements the desktop HUD draws its own graph from. 24 KB. A
        `.jsonl` is not a `.json`, so the glob above never matched it; the
        format is deliberately one line per sample, so it cannot be renamed
        into the glob's reach either.
    Both are written under the same `settings/` prefix as the JSON files, so
    a restore puts them back the same way; `_apply_restore` routes that whole
    prefix to the settings folder already.
  * jarvis-framework.toml, wherever `jarvis_framework.config_path()` finds
    the owner's real copy.
  * The notes folder (`notes/`), copied whole, recursively.
  * The owner's add-ons (2026-12-15, under `addons/`): the private add-ons
    folder (`<settings>/private`, the owner's own skills, plug-ins and files
    that never go on GitHub), the installed skills, the turned-off skills and
    the drop-in plug-in folders. Bounded, links never followed, and anything
    cut for size is named; see ADDON_TREES.
  * **NOT the voice enrolment folder (`voice/`)** (2026-10-23, Backup-Gap 1):
    the owner's own voice-print is sealed with a key in Windows Credential
    Manager on THIS PC, so after a bare-metal restore it could not be opened on
    the new PC. Carrying it would restore files that look present and are dead.
    This module leaves it out, records `voice_profile_backed_up: false` and its
    plain-words note in the manifest, and the restore path never writes a voice
    file it cannot open on this PC (older archives that carried sealed voice
    files are skipped with `voice_needs_re_enrolment` rather than copied).
    `voice-models/` (downloaded engine files) and `voices/` (the custom-voice
    bank) were never carried either.
  * The chat-history encryption key, read from Windows Credential Manager
    (jarvis_chat_log.CredentialKey, KEY_TARGET) and kept, base64, as ONE
    small file INSIDE the archive - which is encrypted before it ever
    touches a disk, so the key is never written out in the clear.
  * The review decks' own key (jarvis_decks.KEY_TARGET, "Jarvis Backend/study
    decks key"), carried the same way as secrets/study-decks-key.b64, and only
    when study.db exists AND the key can be read: the deck words are sealed
    under it, so a study.db without it is left out rather than carried
    unopenable. A restore writes the file and the key back together and makes
    the running store reopen (jarvis_decks.forget_key). Same recovery code, same
    lock; the deck words are never in the archive in the clear.
  * **The medical record** (2026-10-24, the owner's decision: "I wanted it
    encrypted as well and part of that file"). `health.db` in its own
    `medical/` folder is snapshotted like every other database and carried
    under `db/medical/health.db` - its own folder, never flattened beside
    memory.db - with its own key as secrets/medical-key.b64
    (jarvis_medical_advocate.KEY_TARGET, "Jarvis Backend/medical key"). Every
    record field in it is AES-GCM sealed, so the key travels inside this
    archive or the file is left out: a sealed medical database nothing on the
    new PC could open is not a restore. This replaces the module's first
    version, which named health.db in NOT_BACKED_UP while the owner's answer
    was still pending; docs/DECISIONS.md records the reversal.
  * **The backend's own program files** - every `*.py` directly in the folder
    this module is running from (`_source_dir()`), kept as `source/<name>.py`.
    Added 2026-10-05, after an audit found FIVE files that existed in exactly
    one place on Earth - the live backend folder - and were read by no backup
    of any kind: not this module (nothing in it read a `.py` file), not
    apply-patches.ps1, not git (`backend/.gitignore` keeps the live sources
    out on purpose, with a written exception only for the ten under
    `backend/rebuilt/`). The five were `jarvis_hud.py` (the whole control
    plane), `jarvis_gate.py` (the approval gate), `jarvis_extract.py`,
    `jarvis_models.py` and `jarvis_skills.py`; a bad patch or a deleted folder
    would have taken them with it. TOP LEVEL ONLY, never the tree: the folder
    also holds `__pycache__/` (9.6 MB of bytecode that is rebuilt from the
    sources anyway) and the patcher's own `_jarvis-backup-*` folders, which
    already hold older copies of the same sources - archiving those would nest
    a copy of the whole source inside every new backup and grow each
    generation. Top level is 188 files, 10.1 MB, about 3.6 MB once deflated: a
    bounded, one-off cost beside data that grows on its own. The source rides
    inside the same encrypted archive, so the code is never in the clear
    either. A restore writes these back into the folder this module runs from,
    so the CODE comes back with the data - and therefore a restore also
    replaces the current program files with that day's, which the restore card
    now says in plain words.

EXPLICITLY NOT BACKED UP (CLAUDE.md rule 3; the owner's own words)
  * The pairing token and every API key (Exa, Tavily, Brave, DeepSeek, GitHub, ...):
    all of them live in Windows Credential Manager under their OWN target
    names (jarvis_token_store.py, jarvis_search.py) - never in a `*.json`
    settings file - and this module reads exactly one Credential Manager
    entry, the chat-history key, and the review decks' key, and no other. A key that is re-entered
    once, on the PC that needs it, is safer than one that can be dug out of
    a backup file years later.
  * Model files (large, and Ollama already keeps its own copy) and logs
    (`*.log` in the settings folder - the `*.json` glob above never matches
    them).
  * Any backend file that is NOT a top-level `*.py`: the subfolders
    (`__pycache__/`, `_jarvis-logs/`, the patcher's `_jarvis-backup-*`
    folders - see the source bullet above), other file types beside the
    sources, and `*.py` nested deeper than one level.
  * approvals.db and holds.db (pending-approval state, not memory - restoring
    a stale "waiting" row would be misleading, never a security hole: the
    in-memory approval stamp, jarvis_owner_check.stamp, is gone the moment
    the backend restarts, so nothing written into approvals.db by a restore
    can forge an approval).
  * SEVEN more databases that were measured on 2026-10-13 (five of them) and
    2026-10-16 (the search index) and left out on purpose - agents.db,
    audit.db, digest.db, sync_state.db and telemetry.db, plus
    documents-index.db, plus media-index.db (F5 S2, 2026-10-19). Each one's
    reason is written beside it in `NOT_BACKED_UP` above, so the decision is
    recorded rather than inferred from its absence. In one line each:
    agents.db and digest.db are empty template tables the modules recreate,
    audit.db is a security trail rather than memory, sync_state.db holds sync
    cursors whose staleness loses data, telemetry.db is measurements of the
    machine with its writer switched off by design, documents-index.db is a
    derived ranking rebuilt from the files it describes, holding no document
    text, and media-index.db is the readable words kept from recordings on the
    owner's decision - excluded so a Delete cannot be undone from a backup
    made before it.
  * The File Guardian's store, `$OPENJARVIS_HOME/guardian/`: its
    `guardian.jsonl` journal, `pins.json` and `blobs/<sha256>.gz` (capped at
    250 MiB, jarvis_file_guardian.py) are device-local file history, not
    memory - the journal names paths on this PC, and the blob store must never
    bloat an archive or carry one off it. `energy.jsonl` (machine measurements,
    writer off by default, 500-row cap) and `ledger-anchors.jsonl` (anchors the
    owner copies elsewhere, and an old anchor beside a restored ledger.db could
    wrongly flag it) are the other non-SQLite stores left out. Each is recorded
    with its reason in `NOT_BACKED_UP_PATHS`, and the coverage check in
    test_backup.py fails if a module names a `.jsonl` store that is neither
    carried nor written down there.
  * The `-wal`, `-shm` and `-journal` files beside a database: never copied,
    and never needed. The online backup API above reads one consistent view
    and folds the log into the snapshot, so the rows that live only in the log
    arrive inside the snapshot and a second file is not merely redundant but
    dangerous - a stale log landing beside a fresh database is a way to corrupt
    a restore, not to complete one. `t_a_database_whose_rows_live_in_the_wal_
    is_captured_whole` in test_backup.py proves the rows arrive, and
    `_apply_restore` moves any leftover `-wal`/`-shm` aside for the same
    reason.
  * The settings folder's own `.md` files (USER.md, SOUL.md, MEMORY.md) and
    the file with no extension that marks a first chat (first_chat_sent):
    measured 2026-10-13 at 18, 69, 18 and 0 bytes, unedited template stubs.
    Nothing is lost with them, and the `*.json` glob plus SETTINGS_NAMES is
    the whole of what this module claims to carry.
  * The `devices/` folder, which holds the list of devices allowed to talk to
    Atlas and a SHA-256 of each one's pairing token. It is NOT backed up, and
    this is the one exclusion here that is a privacy decision as much as a
    correctness one: that list is authorization state, so a restore of an old
    copy would re-authorize a phone the owner had since removed - and the
    tokens' hashes have no business being copied off the machine that checks
    them. (Rule 3: a key re-entered once on the PC that needs it is safer than
    one that can be dug out of a backup years later.) The `*.json` glob cannot
    reach a subfolder, so this was already true; it is written down because it
    was checked rather than assumed. `chatbot/api-money.json` - the spending
    limits the owner set - is in that same subfolder, and it WAS a stated gap
    here; since 2026-12-10 it is carried (and ONLY it - no other `chatbot/`
    file), by an exact name, `MONEY_ARCHIVE_NAME`, never by walking the
    subfolder. The file is numbers only (the monthly caps and the month's
    spending ledger, no key and no token), so carrying it breaks no rule; the
    privacy review of 2026-12-10 (PR 1896) found that a restore on a new PC
    silently came back with no spending limits at all.

WHAT `config.toml` ACTUALLY HOLDS (read on 2026-10-13, before it was added)

The setting that carries a secret in this project is the pairing token, and
rule 3 says it is never written to disk in plain text. `config.toml` was
checked line by line rather than taken on faith, because it is the HUD's own
settings file and a token in it would have been swept into the archive by this
change:

  * **Every** token, password, app_secret and api_key line in the file is
    COMMENTED OUT and holds the empty string - `# bot_token = ""`, for
    Telegram, Discord, Slack, WhatsApp, Teams, Matrix, Mattermost and Feishu,
    each followed by "Or set <SERVICE>_TOKEN env var". Measured: 14 such lines,
    0 of them live.
  * The one place the file mentions how a real key arrives says it arrives from
    the ENVIRONMENT, not from the file: the vLLM slot's comment reads "Auth
    comes from the VLLM_API_KEY environment variable, which must hold the
    proxy's LITELLM_MASTER_KEY".
  * The weather credentials are not here either, in the file's own words:
    "Weather API credentials belong in credentials.toml or the environment, not
    here." There is no `credentials.toml`, and no `*.env` file, anywhere in the
    settings folder (checked).
  * `[server]` is `host = "127.0.0.1"` with the file's own comment "Loopback is
    safe for local use and works without API authentication", and the
    `host = "0.0.0.0"` line below it is commented out.
  * The only matches that are NOT comments are ordinary settings whose names
    merely contain the words: `max_tokens = 1024` and `secret_scanner = true`.

So adding it puts no secret into the archive, and the archive is AES-256-GCM
under a recovery code only the owner holds in any case. What the owner should
still know is the other half: if a token is ever pasted into this file instead
of into Windows Credential Manager or the environment, then that token starts
travelling in every backup from then on. The test suite pins the state that was
measured - `t_config_toml_holds_no_secret` reads the real file and fails on a
live token-shaped line - so the day that changes, a test goes red rather than
the change going unnoticed.

THE LOCK - AES-256-GCM with a key stretched from the recovery code by
Argon2id (`cryptography`, already a dependency here for chat history and
already pinned in requirements.lock at 50.0.1, which has had Argon2id since
44.0.0). NOT the `pyrage`/age route the design doc offered as its other
option: this repository pins every dependency with hashes
(requirements.lock, tools/check_python_advisories.py) and a brand-new
package needs that lock remade and re-checked before it can ship. (Said
plainly, security/privacy audit 2026-09-27: apply-patches.ps1 still
installs from requirements.txt, not the lock, and leaves an installed
package alone - so the PC's `cryptography` is whatever was there first. One
older than 44.0.0 has no Argon2id; the import below then fails and backing
up refuses in words, never writing anything unencrypted.) A package
already here, already reviewed and already the exact tool this job needs,
is the lower-friction and no less honest choice. The cost, said plainly:
`age -d` cannot open this file - only Atlas, or someone who reads this
docstring and reimplements the format below, can.

    b"JBAK1" | argon2 lanes (1 byte) | argon2 memory KiB (4 bytes) |
    argon2 iterations (4 bytes) | salt (16 bytes) | nonce (12 bytes) |
    AES-256-GCM(zip bytes), AAD = every byte before the ciphertext

The recovery code (`generate_code`) is 20 characters from a 32-symbol
alphabet with no 0/O/1/I/L (about 100 bits) - typed once, shown once, in
four groups of five. It is NEVER written to a file, a log, or the audit
trail, and this module has no code path that could recover it: the only
way to open a backup is to have kept the code that made it. Said plainly,
in every place the code is shown and on the restore card: A LOST CODE MEANS
A USELESS BACKUP - there is no way in without it. And: "Erase the words"
cannot reach into an OLDER backup that still holds an erased fact's
original text; it only stops mattering once every backup kept from before
the erase has aged out (KEEP, below).

RETENTION - the newest KEEP (5) backup files in the folder are kept; making
a new one deletes the rest. Five, not three, because a card is shown for
each restore anyway (so keeping more costs disk, not safety), and not more
than five because a folder that is also synced to the cloud should not grow
without bound. Named `jarvis-backup-<UTC time>.jbak`, sorted by that name.

RESTORE - pick a file, type its code, see COUNTS and a DATE only (read from
the archive's own manifest.json, never any content) as a preview
(`preview_restore`); then ONE approval card that ALWAYS needs Windows Hello
and ALWAYS comes from this PC (action `restore_backup`, in
jarvis_owner_check.PC_ONLY_ACTIONS - the same mechanism
`loosen_what_asks_first` and `enable_reading_tool` already use), whatever
the gate's own risk table would say on its own: replacing everything Atlas
knows is exactly the kind of action that must never go through on a stolen
token from another device. Before the restore itself, Atlas backs up the
CURRENT state first, automatically, with a FRESH recovery code shown once
in the same response - so the restore itself can be undone, and the owner
is told the one code they need to undo it.

Restore only ADDS AND OVERWRITES; it never deletes a file that is not in
the backup. Said plainly on the restore card: this can bring back an erased
fact's original words, if an older backup still has them - the same limit
CLAUDE.md itself states.

TWO THINGS THE ROUTE MUST NOT DO (both fixed 2026-10-10, after a restore
that could never be approved). It must not promise a card to a caller that
can never approve one: a restore request from anything but this PC is
refused up front, in RESTORE_PC_ONLY's words, before the body is read. And
the card it raises must not NAME a file jarvis_gate.py protects
(jarvis_hud.py among them): the gate reads the card's own text for those
names and refuses at tier "never" if it finds one, so a card that names
them is never shown to anybody - and no Windows Hello prompt ever comes.
The refusal the owner reads is plain words with the next step in them
(RESTORE_LAST_WORDS); the technical reason is kept in the record's `why`,
for a bug report.

Standard library plus `cryptography` (already required by chat history;
without it, backing up and restoring both refuse, in words, rather than
ever writing anything unencrypted).
"""
from __future__ import annotations

import base64
import calendar
import shutil
import io
import json
import os
import re
import secrets
import sqlite3
import stat
import struct
import tempfile
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

try:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
except Exception:  # pragma: no cover - cryptography not installed
    AESGCM = None  # type: ignore
    Argon2id = None  # type: ignore
    InvalidTag = Exception  # type: ignore

PATH = "/api/backup"
FOLDER_ROUTE = "/api/backup/folder"
NOW_ROUTE = "/api/backup/now"
LIST_ROUTE = "/api/backup/list"
PREVIEW_ROUTE = "/api/backup/restore/preview"
RESTORE_ROUTE = "/api/backup/restore"
#: Dismissing the last restore's outcome (Gemini ruling 8.1, 2026-10-20).
#: The outcome is persisted and readable by both apps until the owner clears
#: it; this route is the ONLY thing that clears it, so no poll can swallow it.
#: Any paired device may ask, BUT while this PC still holds the safety
#: backup's one-time recovery code (the PC has not read it out yet) a device's
#: dismiss is refused with DISMISS_CODE_PENDING: clearing the record would
#: destroy the only copy of the code and leave the safety backup unopenable
#: (audit 2026-10-21, M2). The PC itself may always clear it - the owner is
#: sitting there and can read the code in the same panel first. The restore
#: itself stays THIS PC ONLY.
DISMISS_ROUTE = "/api/backup/restore/dismiss"
#: Said to a paired device that asks to dismiss while the PC has not shown
#: this restore's one-time recovery code yet. Plain words: what to do instead.
DISMISS_CODE_PENDING = ("Read it on the PC first: this restore made a safety backup whose "
                        "recovery code is shown only once, on the PC (Settings, Backups), "
                        "and clearing the notice from here would throw that code away. "
                        "Nothing was cleared - open Atlas on the PC and read the code, "
                        "then dismiss the notice from wherever you like.")
#: A safety backup that could not be verified before the restore would touch
#: anything. The audit record of such a refusal carries this exact reason.
SAFETY_UNVERIFIED = "safety_unverified"

#: The PHONE's half of Backups (2026-10-13, the owner's question of 2026-10-10
#: answered for real). Two routes, both about ONE thing: the phone may ask for
#: a backup and may see what the folder holds - and the PC does the writing.
#:
#:   * `STATUS_ROUTE` (GET, any paired device): what the FOLDER holds - when
#:     the last backup was made, which folder it went to (its last path
#:     segment), how many are kept and how many are there, and whether the
#:     newest file is complete and well formed. It NEVER carries a recovery
#:     code and never can: `status_view` reads the settings file and the
#:     folder, and neither has a code in it (`_load_settings` keeps "folder"
#:     and nothing else; `_audit` refuses to record one).
#:
#:   * `PREPARE_ROUTE` (POST, any paired device) and `COMMIT_ROUTE` (POST, the
#:     device that MINTED the run, or this PC): the phone asks, and the PC
#:     writes. This pair replaces the old plain "no, a phone may never ask"
#:     with a rule that cannot lose a backup - see "WHY THE PHONE'S RUN IS TWO
#:     CALLS" below.
#:
#: WHY THE PHONE'S RUN IS TWO CALLS, AND WHY THAT IS THE WHOLE SAFETY OF IT.
#: Each backup file is locked with its OWN one-time recovery code and the code
#: is never stored anywhere (`generate_code`; the module docstring). A backup
#: whose code was never written down is a file nobody can ever open - and
#: because making a new one deletes the oldest of the KEEP (5), a run whose
#: code never reached the owner does not just add a dud: it PUSHES OUT an
#: older backup that its own code could still open. That is the one outcome
#: this feature may never produce.
#:
#: So the phone's run does not write a file when it is asked. `prepare` mints
#: the code and holds it - in memory, for PENDING_TTL_S, never on disk - and
#: hands it back to the phone. The phone shows it, in the owner's face, and
#: asks him to keep it. Only his "I have saved it", carrying that same code
#: back (`commit`), writes anything. A phone that is put down, a link that
#: drops, a run nobody finishes: each of those writes NO FILE AT ALL, so the
#: five backups already in the folder are untouched. The old file is never
#: replaced by one nobody can open.
#:
#: The code does therefore travel to the phone, once, in the reply to
#: `prepare`, and lives on the phone's screen until the run is finished - the
#: change `docs/ARCHITECTURE.md` section 8 records for this one screen. Its
#: cost is the same as the code's cost on the PC, and it is said on the screen
#: in so many words: a code that is not kept is a backup that can never be
#: opened, and Atlas cannot recover it.
#:
#: WHO MAY CALL `commit` (changed 2026-10-24, the owner's decision; narrowed
#: the same day by Gemini's Q-A asker guard). TWO callers may finish a run:
#:   * THE DEVICE THAT MINTED IT - `prepare` records the caller's device
#:     identity in the pending run (`asker`, set from `handler._jarvis_device`,
#:     the same identity `jarvis_devices` stamps on every request and
#:     `jarvis_chatbot_limits` reads: "pc", "shared", or a paired device's id
#:     such as "d1a2b3c4"), and a commit whose identity matches is the phone's
#:     one-tap finish; or
#:   * THIS PC - the owner typing the same code (`finish_phone_backup`), the
#:     documented fallback for a run the phone left waiting.
#: ANY OTHER paired device that merely learned or holds the code is refused 403
#: (`COMMIT_OTHER_DEVICE`) BEFORE the code is compared, writes NOTHING, and
#: does not spend the run - the minting phone can still finish it afterwards.
#: The code alone is no longer the whole authorisation: it is the code AND the
#: caller it was minted to. That still relaxes the 2026-10-13 rule "a phone may
#: ask, only the PC may write" - the write still physically happens here, by
#: this backend, into this PC's folder, and only the trigger comes from the
#: phone. WHAT MAKES IT SAFE, and what it does NOT claim:
#:   * nothing is written without a LIVE run minted by `prepare` and the exact
#:     one-time code it minted, returned before PENDING_TTL_S runs out - so a
#:     code cannot be guessed, and a used or expired one can write nothing. It
#:     does NOT stop a caller that holds the pairing token: `prepare` hands such a
#:     caller a fresh code, and the same caller may then commit as the device
#:     that minted it, so it can churn the kept backups. That was already the
#:     recorded gap (`docs/JARVIS-API.md` section 45.6), and the one-tap change
#:     makes it direct rather than theoretical; the asker guard does not close
#:     it, it stops a DIFFERENT device finishing a run it did not mint. What it
#:     still cannot do is read a backup, or open one: the file is encrypted and
#:     the code that was used is never returned again.
#:   * THE FALLBACK, said plainly because it is a real limit of the guard: a run
#:     whose asker identity was NOT recorded cannot be bound to anybody. That is
#:     every run minted when `prepare` got no device identity to record - a
#:     direct in-process call (the unit tests), or a backend where
#:     `jarvis_devices` is not installed, so the token wrapper that stamps
#:     `handler._jarvis_device` never ran. Possession of the live code still
#:     decides for such a run, exactly as it did before this guard; without the
#:     devices module the shared token makes every device indistinguishable
#:     anyway. Said in the tests by name
#:     (`t_a_run_minted_without_a_device_identity_is_decided_by_its_code`).
#:   * THE LEGACY SHARED KEY cannot be told apart per device: before the first
#:     device is paired its identity is "shared" for every holder, so a run it
#:     minted can be committed by any other holder of that key. Once any device
#:     has a key of its own, `jarvis_devices.wrap_token_ok` refuses the shared
#:     key from another device, so this is the bootstrap case only.
#:   * the run is CLAIMED under `_P_LOCK` before the write, so a second press
#:     (either app, or both at once) is refused `COMMIT_NO_RUN` and exactly one
#:     file is written.
#:   * THE RESIDUAL RISK, named rather than hidden: the "I have written this
#:     code down" tick is a CLIENT-SIDE promise inside the phone app. A
#:     modified or misused paired phone can tick it without the owner having
#:     kept anything, and then commit - the PC writes a backup whose code
#:     nobody kept, and because making a new backup deletes the oldest of the
#:     KEEP, the oldest of the five kept is pushed out. The owner accepted this
#:     on 2026-10-24 (`docs/DECISIONS.md`, `docs/ARCHITECTURE.md` section 8).
#: The PC's own "Back up now" (`NOW_ROUTE`) is untouched: still one call, still
#: no card, still this PC only.
STATUS_ROUTE = "/api/backup/status"
#: The Story desk copy (2026-12-27). Both are PC only.
STORIES_ROUTE = "/api/backup/stories"
STORIES_RESTORE_ROUTE = "/api/backup/restore/stories"
PREPARE_ROUTE = "/api/backup/prepare"
COMMIT_ROUTE = "/api/backup/commit"

#: How long a prepared run stays open. Long enough to read a code out and put
#: it in a password manager or a notes app, short enough that a forgotten run
#: cannot be committed hours later out of a stale screen. The same 15 minutes
#: approval cards wait (the owner's decision of 2026-10-13, #378).
PENDING_TTL_S = 15 * 60

#: Setting the folder - jarvis_documents.py's own action for "let Atlas see
#: (or write into) one more place".
CARD_ACTION = "change_own_config"

#: Restoring from a backup. jarvis_owner_check.PC_ONLY_ACTIONS holds the
#: same name.
RESTORE_ACTION = "restore_backup"

#: How many backup files are kept in the folder. Chosen, not measured: a
#: card is shown per restore either way, so more costs disk, not safety; a
#: synced folder should not grow without bound. See the module docstring.
KEEP = 5
#: A file name dated more than this far ahead of the PC's clock cannot be
#: trusted (the clock was wrong when it was made, or the name was edited): it is
#: ranked by the file's own modified time instead (see `list_backups`).
FUTURE_SLACK_S = 300

FILE_SUFFIX = ".jbak"
MAGIC = b"JBAK1"

#: Argon2id, OWASP's 2026 minimum for a low-value key doubled: about
#: 0.5-1.5s on an ordinary PC, cheap once, expensive at scale for an
#: attacker who has already stolen the file.
ARGON_LANES = 4
ARGON_MEMORY_KIB = 64 * 1024      # 64 MiB
ARGON_ITERATIONS = 3
KEY_LEN = 32
SALT_LEN = 16
NONCE_LEN = 12
TAG_LEN = 16                       # AES-GCM's check bytes at the end
_HEADER_STRUCT = struct.Struct(">B I I")   # lanes, memory_kib, iterations

#: No 0/O, 1/I/L: nothing that can be misread out loud or by eye.
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
CODE_GROUPS, CODE_GROUP_LEN = 4, 5

#: The real databases this backend has today (verified against the modules
#: that make them, 2026-09-27 - see the module docstring). projects.db
#: (jarvis_projects.py: projects, their benchmarks and every number the
#: owner logged) joined on 2026-09-28, found by the Projects feature audit.
#: goals.db (jarvis_goals.py) joined on 2026-09-29, found by the cohesiveness
#: audit: schedule.db WAS backed up, and it holds each goal's weekly check-in
#: job, so a restore brought back check-ins whose goals were gone - and Stop
#: tracking (the only way to remove one) needs the goal.
#: study.db (jarvis_decks.py, review decks) joined on 2026-09-30, the owner's
#: decision after the decks audit: same recovery code, same lock. Its words are
#: sealed under a Credential Manager key of their own, so that key travels the
#: way the chat-history key does (secrets/study-decks-key.b64) - and a study.db
#: is only written into an archive together with its key, never without.
#: arbiter.db (jarvis_arbiter.py), jobs.db (jarvis_jobs.py), ledger.db
#: (jarvis_ledger.py) and watch.db (jarvis_watch.py) joined on 2026-10-07: those
#: four modules began being shipped that day, each keeps its own SQLite file in
#: the settings folder, and test_backup.py refuses to let a database a module
#: names go unbacked. A name whose file is not there is skipped, as for the rest.
#: tasks.db (jarvis_tasks.py, the job list) joined on 2026-10-08: it is where a
#: job remembers which step it got to, so a restore without it would leave the
#: owner's unfinished work as a row nothing can pick up again. It holds ids,
#: states, tool names, step counts and the same words a step was approved with -
#: no more than the other working databases here - and it travels only inside
#: this one locked file, like every name below.
#: knowledge.db (6 tables) and traces.db (7 tables) joined on 2026-10-13, after
#: the coverage gap was measured against the owner's own install: 19 databases
#: live in ~/.openjarvis and this list named 12 of them. These two are the ones
#: of the remaining seven that hold the OWNER'S OWN CONTENT - things he pastes
#: and imports into the knowledge store, and the words he typed and the answer
#: he was given. The other five are written down as deliberate exclusions, with
#: their reasons, in `NOT_BACKED_UP` below; test_backup.py fails if a database
#: stops being in one list or the other.
#:
#:
#: voiceprint.db (2026-10-14) is the "Write Like Me" exemplars: what the owner
#: wrote, kept so Atlas can draft in his own voice. It is the owner's own words
#: about his own life, so it belongs in the locked backup for the same reason
#: memory.db does - and test_backup.py's own rule catches a module that names a
#: database and does not get it in here, which is how this was found.
#: price-radar.db (2026-10-21) is the flight price history (jarvis_price_radar.py):
#: whole-cent fare snapshots per tracked route. A fare observed yesterday cannot
#: be re-fetched -- the page only shows today's price -- so losing it loses the
#: history itself, which is the same "the owner's own data, not a cache" reason
#: receipts.db and voiceprint.db are carried. It is read-only in the module that
#: writes it until the owner turns [price_radar] on.
#: health.db (2026-10-24) is the owner's own medical record
#: (jarvis_medical_advocate.py). Its module keeps it in its own folder,
#: <settings>/medical/health.db, so it is NOT read from `conf / name` like the
#: rest: `_medical_db()` asks that module where the file really is, and the
#: archive carries it under `db/medical/health.db` - its own folder, never
#: flattened beside memory.db. The archive also carries the store's own
#: Credential Manager key, or the file is left out: a sealed medical database
#: nothing on the new PC could open is not a restore. The owner decided the
#: record travels (2026-10-24, "I wanted it encrypted as well and part of that
#: file"), reversing this module's first, exclusion-by-default version; that
#: earlier reason is in docs/DECISIONS.md and docs/MEDICAL-STORE.md.
#: The sealed chat history's file name. It is in SOURCE_DBS below like any
#: other database, but it is the only one whose KEY is proved before the
#: archive claims it: a backup must never say it carries chats that nothing can
#: open (data-integrity audit F1, 2026-10-28). `_apply_restore` uses the same
#: name to find the file it just put back and test the archive's key against it.
CHAT_HISTORY_DB = "chat-history.db"

SOURCE_DBS = ("memory.db", CHAT_HISTORY_DB, "schedule.db", "feedback.db", "corrections.db", "projects.db",
              "goals.db", "study.db", "arbiter.db", "jobs.db", "ledger.db", "watch.db",
              "tasks.db", "knowledge.db", "traces.db",
              "receipts.db", "voiceprint.db", "price-radar.db", "health.db",
              # The Atlas calendar's own events (2026-10-29). Backups copy a
              # LIST of files, not the folder, so a name missing here silently
              # drops every event; the file is kept while the feature is off.
              "calendar.db",
              # Habit check-ins and the owner's own mood log (2026-11-02,
              # JARVIS-API section 180). Both are the owner's own record of
              # what he did and how the day felt, kept on this PC only - and a
              # backup that carried his goals and his to-do list while dropping
              # these two would silently lose the history he cannot retype.
              # "Excluded from learning entirely" is about the learner, not
              # about his own backup: this archive is encrypted and local, and
              # a bare-metal restore is exactly when he would want them back.
              "habits.db", "mood.db",
              # The workout coach (2026-12-12, JARVIS-API section 243): the
              # owner's own training style and every set he logged. Like the
              # habit ticks, a log he cannot retype.
              "workout.db",
              # The owner's subscription list (2026-12-26): prices, renewal
              # dates and cancel notes he typed in himself, nowhere else.
              "subscriptions.db",
              # Facebook posts he asked Atlas to keep ready (2026-12-26).
              "post-drafts.db",
              # The entities and links behind the brain map (2026-12-12). No
              # module in this repository writes it - jarvis_hud.py only reads
              # it for /api/graph - so it was missed by the check that every
              # named database is either here or excluded with a reason: that
              # check scanned backend/ and never the base-only modules. It
              # holds what Atlas recorded about the owner's world, so it is
              # carried. A PC without the file simply has nothing to copy.
              "knowledge_graph.db",
              # Which companies were asked to delete the owner's data, and what
              # came back (2026-12-23). Left out until the tool began writing it;
              # it has since. It lives in privacy/ and travels under db/privacy/.
              "tracker.db")


#: How long a snapshot/table-count connection waits for a lock before giving
#: up. `sqlite3.connect(timeout=...)` IS SQLite's busy handler (it passes the
#: seconds to `sqlite3_busy_timeout` in milliseconds), so this is the same
#: 10-second wait the rest of the backend asks for - `jarvis_receipts.py`,
#: `jarvis_ledger.py`, `jarvis_tasks.py` and the rest. A backup runs while
#: Atlas is live and writing; the connect default is 5 seconds, which is
#: short enough for a busy writer to lose a whole database out of the archive
#: instead of waiting for it.
DB_BUSY_TIMEOUT_S = 10.0

#: Databases in the settings folder this module leaves out ON PURPOSE
#: (2026-10-13). Named here, with the reason, so an exclusion is a decision
#: written down rather than a name somebody forgot - the same rule
#: `SETTINGS_NAMES` keeps for the files that ARE added. `approvals.db` and
#: `holds.db` are not in this mapping because the module docstring's longer
#: explanation owns them already ("pending-approval state, not memory"), and
#: test_backup.py's own NOT_BACKED_UP set covers all of them.
#:
#: agents.db   6 empty template tables (managed_agents, agent_tasks, ...). The
#:             whole schema lives in the 115,392-byte `-wal` file beside a
#:             4,096-byte main file, so a plain copy takes an empty shell -
#:             which is exactly what SQLite's online backup API fixes, and why
#:             the WAL regression test uses this shape. But there is nothing in
#:             it to restore: measured 2026-10-13, 6 tables and 0 rows, and the
#:             modules recreate it if the feature is ever switched on.
#: audit.db    an empty hash-chained security-event trail (1 table, 0 rows).
#:             Left out for the reason approvals.db is: it is a trail, not
#:             memory. A stale trail restored beside a current hash chain would
#:             mislead, and showing what really happened is its whole purpose.
#: digest.db   an empty generated-digest store (1 table, 0 rows). Digests are
#:             re-generated from data that IS backed up, so nothing is lost
#:             that cannot be made again.
#: sync_state.db  sync cursors (1 table, 0 rows). An old cursor tells a
#:             connector it has already fetched items it has not, which loses
#:             data rather than saving it - the same "stale state is worse than
#:             absent state" call as approvals.db.
#: telemetry.db   GPU and power measurements (2 tables, 1 row): operability data
#:             about the machine, not the owner's data, and the code that would
#:             write it is switched off on purpose (jarvis_child_env.py,
#:             test_telemetry_off.py; docs/FEATURE-REVIEW-2026-10-04.md calls it
#:             a "Template telemetry store ... no writer found").
#: documents-index.db  the search index behind `search` in jarvis_documents.py
#:             (2026-10-16). There is nothing in it to restore: it is rebuilt
#:             from the folders the owner listed on the next search, and it
#:             holds no document text at all (its FTS5 table is contentless -
#:             the words are indexed, the text is not stored). A restored copy
#:             could only be a stale ranking of files that have moved on, which
#:             is the same call digest.db gets below. The files themselves are
#:             the source of truth, and those are the owner's own folders,
#:             backed up by whatever he keeps them in - not by this.
#:
#:             `notes-index.db` was here for a day and is NOT: the Obsidian
#:             vault search it would have served (jarvis_notes.py) keeps its
#:             documented "every word must match" contract, and `bm25` ranks by
#:             ANY matching word, so an index there would have changed what a
#:             vault search returns. That change was made and reverted; see
#:             backend/test_obsidian_notes.py, which caught it.
#:
#: media-index.db  the readable words kept from recordings and videos
#:             (jarvis_media_index.py; F5 S2, owner decision 2026-10-19).
#:             This is the one exclusion that is NOT derived: it holds a
#:             readable copy of what was said, because the owner chose that
#:             over a word list. It must never be in a backup: a backup made
#:             before a Delete would still hold the words afterwards, and
#:             "Delete really deletes" is the promise the Settings card makes.
#:             The recording itself stays in the owner's own folder, backed up
#:             by whatever he keeps them in - never by this.
#:
#: health.db was here for part of 2026-10-24 and is NOT: it was left out only
#: until the owner decided. On 2026-10-24 he chose "I wanted it encrypted as
#: well and part of that file", so the medical record joined SOURCE_DBS above
#: (encrypted at rest, its key inside the archive, under db/medical/). The
#: reversal and the reason are recorded in docs/DECISIONS.md; do not "restore"
#: the exclusion without his word.
NOT_BACKED_UP = {
    # The reading log (2026-12-26, jarvis_reading_log.py).
    "reading-log.db": "sealed with a key in this PC's Credential Manager that a backup does not carry, so a copy could not be opened; the next look reads again",
    "agents.db": "template tables the modules recreate; empty today (0 rows)",
    "audit.db": "a security trail, not memory; restoring a stale one misleads",
    "digest.db": "generated digests, re-made from data that is backed up",
    "sync_state.db": "sync cursors; a restored old cursor loses un-fetched items",
    "telemetry.db": "machine measurements, not the owner's data; writer off",
    "documents-index.db": "derived word index; rebuilt from the folders on the next search",
    "vault-meaning.db": "derived meaning numbers for the notes; rebuilt from the vault over the next searches",
    "media-index.db": "kept readable speech; excluded so Delete cannot be undone from an older backup",
    # Screen history (2026-12-12, off by default): the words read off the screen,
    # kept for at most 30 days. Like the speech index above, a backup would
    # let a Delete be undone from an older copy, so it is never carried.
    "screen-history.db": "screen words kept a few days; excluded so Delete cannot be undone from an older backup",
    # The parking lookup's 24-hour cache (2026-10-30, JARVIS-API section 165):
    # public parking prices for an area, re-fetched on the next lookup. It is a
    # local file only (no lane reads it), but its geocode keys DO hold the place
    # names the owner looked up, so "nothing of the owner's" would be too
    # strong: the honest reason is that a restore would only put yesterday's
    # prices back in front of today's question.
    "parking-cache.db": "public parking prices and the place names looked up, kept a day; re-fetched on the next lookup",
    # Clear old chats' own rehearsal (jarvis_history_purge.py, 2026-11-04): to
    # answer "how long would this take on my history" it copies the chat
    # database to `live-copy.db` and builds a small `synthetic.db` history, both
    # inside a throwaway temp folder that is deleted when the measurement
    # returns. Neither is ever a store in the settings folder, so neither is
    # anything a backup could carry.
    "live-copy.db": "a throwaway copy the purge rehearsal measures in a temp folder, deleted before it returns",
    "synthetic.db": "a throwaway history the purge rehearsal builds in a temp folder, deleted before it returns",
    # key4.db is NOT an Atlas store and nothing here ever opens it: it is
    # Firefox's own key database, named in jarvis_rea.py's
    # `_CREDENTIAL_NAMES` as a credential store REA refuses to read, attach to
    # or patch. It is written down here because the coverage check in
    # test_backup.py scans every quoted `.db` name in a backend module and must
    # be able to see that the name was considered: backing up somebody else's
    # browser key store is exactly what this archive must never do (2026-11-05).
    "key4.db": "not an Atlas store - Firefox's own key database, named only as a credential target REA refuses",
}

#: Non-SQLite stores under the settings folder that are deliberately NOT
#: carried, with a reason each (2026-10-18, the Frontier 2 backup audit). Kept
#: beside NOT_BACKED_UP rather than in it: the values here are relative paths
#: (a file, or a directory ending in "/"), so the coverage check in
#: test_backup.py can see the `.jsonl` and blob stores its older `.db`-only
#: scan could not. A path is a decision somebody wrote, not an omission.
NOT_BACKED_UP_PATHS = {
    "guardian/guardian.jsonl": "device-local file history; its path rows name this PC, not memory",
    "guardian/pins.json": "the guardian pins which saved versions to keep; useful only with its blobs",
    "guardian/blobs/": "saved file bytes, up to 250 MiB, device-local; must never bloat an archive",
    "self-check.jsonl": "the learn-you self-check scores: numbers only, no words; a run of tools/self_check.py makes them again, and an old restored line would only show an old score",
    "energy.jsonl": "energy measurements: GPU power draw, machine data; writer off by default, 500-row cap",
    "ledger-anchors.jsonl": "tamper anchors the owner copies off the PC; stale ones would flag a restore",
    # Clear old chats' own trail (jarvis_history_purge.py, 2026-11-04): one line
    # per deletion - the window, the counts, the ids, never a word of content.
    # Like audit.db above it is a security trail rather than memory: a stale one
    # restored beside the chats from an earlier backup would claim deletions the
    # restored history contradicts.
    "outside-log.jsonl": "the 30-day list of what left this PC (jarvis_outside_log.py): host names and sizes, never content; it ages out by itself and a restored old list would claim connections this install never made",
    "voice_fixes.enc": "the tap-to-fix word list (jarvis_voice_fixes.py), encrypted with a key in this PC's Credential Manager that a backup does not carry, so a copy could not be opened",
    "purge-audit.jsonl": "a trail of deletions, never content; a stale one would claim deletions the restored history contradicts",
    # The self-awareness change journal (jarvis_quick.py, Wave 8.2, 2026-11-07):
    # a bounded local record (500 rows) of what changed on this PC - keys, old
    # and new values, times. It carries no owner content and is rebuilt from
    # the live state, so a restore does not need it and a stale copy would only
    # claim changes the restored state contradicts.
    "changes.jsonl": "a bounded local record of what changed, rebuilt from the live state; no owner content",
    # Folders and nested files (2027-01-01): the check in test_backup.py now sees
    # them too. What the owner MADE is not here: that is OPTIONAL_KINDS above.
    "atlas-trash/": "things already deleted, kept a while for Undo; carrying them would bring deleted files back",
    "backup-options.state": "the backup's own settings and marks; an old copy would point at the wrong folder and files",
    "brief-changes.snap": "what the last briefings compared, locked with a key a backup does not carry; rebuilt by the next one",
    "browser-https/": "this PC's own certificate for the browser page and its locked key; made again",
    "browser-profile/": "the browser's own sign-ins, which are credentials and never go in a backup",
    "signed-in/": "website sign-ins, which are credentials and never go in a backup",
    "chatbot/support-check.txt": "the time of the last support-page check; made again",
    "chatbot/terms-warning.json": "which warnings were already shown; showing one again does no harm",
    "devices/registry.json": "the paired phones; pairing is a credential and is done again on a new PC",
    "litellm-proxy.yaml": "a file Atlas writes for a helper program from its own settings; written again",
    "live/": "Atlas Live's permission switches for this PC and its test photos; the switches are chosen again on a new PC",
    "logs/": "logs, not the owner's data",
    "big-model-engine.log": "a log, not the owner's data",
    "obscura.log": "a log, not the owner's data",
    "screen-picture-ollama.log": "a log, not the owner's data",
    "second-card-ollama.log": "a log, not the owner's data",
    "model-benchmarks/": "measured numbers about models; measured again",
    "models/": "downloaded model files; downloaded again",
    "voice-models/": "downloaded voice engine files; downloaded again",
    "obscura/": "a downloaded helper program; downloaded again",
    "ollama-update/": "a downloaded installer; downloaded again",
    "tools/": "downloaded helper programs and their working copies; downloaded again",
    "tool_update_snapshots/": "lists of the package versions on this PC, for undoing an update here",
    "personas/": "persona folders from the original template; Atlas only lists them and writes none",
    "purge-auth.key": "a secret made on this PC; never in a backup, and made again",
    "token": "the pairing token, a credential that never goes in a backup",
    "recording-transcripts/": "the queue of recordings waiting to be written down; the transcript goes beside its recording",
    "share/replies.json": "someone else's replies to a shared copy, kept apart and locked with a key a backup does not carry",
    "creator-incoming/": "a new skill still waiting for its checks; not installed yet",
    "SOUL.md": "a template page; unedited when measured (2026-10-13)",
    "USER.md": "a template page; unedited when measured (2026-10-13)",
    "update-helper.lock": "a lock while an update runs",
    "update-in-progress.lock": "a lock while an update runs",
    "vault-organizer-backups/": "older copies of notes kept for undo; the vault is the owner's own folder",
    "voice/": "the voice-print, locked to this PC (see VOICE_REENROL_NOTE); enrolled again on a new one",
    "bench-scores.jsonl": "the benchmark scorecards (model/quant/ctx/date and measured numbers) written by the benchmark runner; re-measurable on this PC and never owner content",
}

#: The settings files the `*.json` glob cannot reach, because their extension is
#: not `.json`, added 2026-10-13 (see the module docstring's "WHAT IS BACKED
#: UP"). Written under the `settings/` prefix exactly like the JSON files, and
#: restored BY that prefix, so a restore needs no rule of its own for them.
#:
#: config.toml  the HUD's own settings. Checked for secrets before it was
#:              added: it holds none (see the module docstring).
#: speed.jsonl  one JSON object per line - the response-speed samples the
#:              desktop graph is drawn from. Never renamed into the glob's
#:              reach: the format is one line per sample by design.
#: bench.jsonl  the SELF-BENCHMARK's own history (jarvis_bench.py, 2026-11-04):
#:              one JSON object per line, two row kinds, and no text but a model
#:              name, a lane name and a short machine reason - `_clean()` is an
#:              allowlist, so a prompt or an answer cannot be written to it.
#:              It is the owner's own measurements, exactly like speed.jsonl, so
#:              it is carried rather than excused; `backend/test_backup.py`
#:              fails if a `.jsonl` a backend module names is in neither list.
#: memory_facts.jsonl joined on 2026-12-12: the older fact file the brain map
#: still reads (jarvis_hud.py FACTS_FILE). The backup check never saw it,
#: because it scanned backend/ and not the base-only modules.
#: task-records.jsonl joined on 2026-12-22: how each coding-fix try went
#: (jarvis_task_limits). No code, titles or file names; it is this PC's own
#: history, which the "likely or unlikely" words are worked out from.
SETTINGS_NAMES = ("config.toml", "speed.jsonl", "bench.jsonl", "memory_facts.jsonl",
                  "task-records.jsonl")

#: The spending limits (2026-12-10). `chatbot/api-money.json` lives in a
#: SUBFOLDER the settings walk never enters, so it rides under this one exact
#: archive name and restore puts it back at `MONEY_LIVE_PARTS`. Matched exactly
#: both ways: no other `chatbot/` file, and no other nested name, can use it.
MONEY_ARCHIVE_NAME = "settings/chatbot/api-money.json"
MONEY_LIVE_PARTS = ("chatbot", "api-money.json")

STUDY_DB = "study.db"

#: Plain words for the one thing a backup deliberately does NOT carry
#: (2026-10-23, Backup-Gap 1 of Gemini's security work order). The voice
#: profile is sealed with a key in Windows Credential Manager on THIS PC; after
#: a bare-metal restore that key is gone, so the sealed files could not be
#: opened on the new PC. Carrying them would restore files the owner believes
#: are back while they are dead - so they are left out, the manifest says so in
#: these exact words, and a restore never writes a voice file it cannot open.
VOICE_REENROL_NOTE = (
    "Your voice profile is not carried in a backup: it is locked to this PC, "
    "so it would not work on a new one. After a bare-metal restore, enrol your "
    "voice again in Settings, Voice.")


def not_backed_up_reason(path) -> str:
    """The recorded reason the settings-folder `path` is deliberately not
    carried, or "" when this module has no record of it.

    `path` may be an absolute path, a relative path (`guardian/blobs/x.gz`) or
    just the name a module uses (`guardian.jsonl`, `agents.db`). This is what
    makes an exclusion checkable instead of inferred from absence: the tests
    ask it about every store a backend module names, and about the guardian
    store laid out for real. Backslashes are compared as forward slashes;
    a directory entry (one ending in "/") covers everything below it.
    """
    raw = str(path or "").strip().replace("\\", "/")
    while raw.startswith("./"):
        raw = raw[2:]
    raw = raw.strip("/")
    if not raw:
        return ""
    base = raw.rsplit("/", 1)[-1]
    if base in NOT_BACKED_UP:
        return NOT_BACKED_UP[base]
    for entry, why in NOT_BACKED_UP_PATHS.items():
        e = entry.strip().replace("\\", "/").strip("/")
        if not e:
            continue
        if raw == e or raw.endswith("/" + e) or base == e or e.endswith("/" + base):
            return why
        if raw.startswith(e + "/") or ("/" + e + "/") in ("/" + raw):
            return why
    return ""


#: The backend's own program files, inside the archive (2026-10-05). Added
#: after an audit found five sources - jarvis_hud.py, jarvis_gate.py,
#: jarvis_extract.py, jarvis_models.py, jarvis_skills.py - that existed in
#: exactly one place on Earth (the live backend folder) and that no backup of
#: any kind read. See the module docstring's "WHAT IS BACKED UP".
#: TOP LEVEL ONLY: `*.py` directly in the folder this module runs from, never
#: a subfolder - `__pycache__/` is bytecode that rebuilds itself, and the
#: patcher's `_jarvis-backup-*` folders already hold older copies of these same
#: sources, so recursing would nest the whole source inside every new backup.
SOURCE_PREFIX = "source/"
SOURCE_GLOB = "*.py"

#: The owner's add-ons, inside the archive (2026-12-15, "Private add-ons"). Four
#: folders no backup carried until then, each under its own name:
#:   private     <settings>/private - the owner's own skills, plug-ins and other
#:               files that never go on GitHub (jarvis_private_addons.py)
#:   skills      the installed skills (jarvis_skills.SKILLS_DIR), with their
#:               index and trust records, so a restore needs no new approval
#:   skills-off  the skills the menu turned off (jarvis_skill_menu.off_root)
#:   plugins     the drop-in plug-in folders beside the program
#:               (jarvis_plugins.plugins_dir) - their plugin.json files; the
#:               modules they name are the top-level *.py already under source/
#: Each is walked whole, links never followed, bytecode left out, and BOUNDED:
#: a folder past ADDON_MAX_FILES or ADDON_MAX_BYTES carries what fits and names
#: the rest in `excluded_addons`, so an archive can never balloon and a gap is
#: never silent. Skills-quarantine (refused content) and skills-incoming (a
#: throwaway) are deliberately not carried; neither is a project's own
#: .jarvis/skills, which lives in, and travels with, that project's folder.
ADDON_PREFIX = "addons/"
ADDON_TREES = ("private", "skills", "skills-off", "plugins")
ADDON_MAX_FILES = 4000
ADDON_MAX_BYTES = 64 * 1024 * 1024
ADDON_SKIP_DIRS = ("__pycache__",)
ADDON_SKIP_SUFFIXES = (".pyc", ".pyo")
ADDON_TOO_BIG = "left out: past the size limit for one backup"

#: WHAT IS STILL NOT INSIDE A BACKUP (2027-01-01). Things the owner made that no
#: backup carries yet. WHAT a backup should hold is the owner's choice and he has
#: not made it, so every kind is OFF: this table only makes each backup SAY what
#: it lacks, and makes a kind easy to switch on. One row each:
#:   id      its folder inside the archive, `addons/<id>/` (an older Atlas that
#:           restores such a file skips a folder it does not know)
#:   label   the plain words every screen uses
#:   on      True carries it. Nothing else has to change for a `ready` kind.
#:   ready   the way in and back out is built and tested
#:   why_not why a kind that is not `ready` cannot simply be switched on
#:   only    the exact file names, when it is not a whole folder
#:   asks    True: a restore puts it back only with the permission tick, because
#:           a card said yes to it once
OPTIONAL_KINDS = (
    {"id": "built-apps", "label": "apps Atlas built for you", "on": False, "ready": False,
     "why_not": "an app can be far bigger than the one locked file can hold, and its "
                "history folder has read-only files that would stop a restore on Windows; "
                "it needs a separate file, like the stories"},
    {"id": "custom-voices", "label": "custom voices", "on": False, "ready": True, "asks": True},
    {"id": "taught-websites", "label": "websites you taught Atlas", "on": False, "ready": True,
     "only": ("taught-sites.json",), "asks": True},
    {"id": "privacy-details", "label": "your details for privacy removal", "on": False,
     "ready": True, "only": ("profile.json",)},
    {"id": "cloud-lessons", "label": "saved cloud lessons", "on": False, "ready": False,
     "why_not": "they are locked with a key this PC keeps, and a backup may not carry "
                "that key until the owner says so"},
    {"id": "call-recordings", "label": "call recordings", "on": False, "ready": False,
     "why_not": "recordings can be gigabytes; they need a separate file, like the stories"},
    {"id": "audio-episodes", "label": "audio episodes", "on": False, "ready": False,
     "why_not": "they can be gigabytes; they need a separate file, like the stories"},
    {"id": "pictures", "label": "pictures Atlas made", "on": False, "ready": False,
     "why_not": "they can be gigabytes; they need a separate file, like the stories"},
)
OPTIONAL_BY_ID = {k["id"]: k for k in OPTIONAL_KINDS}
NOT_INSIDE_TAIL = "Copy anything you want to keep safe yourself."
#: For a backup made before backups said this about themselves.
NOT_INSIDE_OLDER = ("This backup does not hold any "
                    + ", ".join(k["label"] for k in OPTIONAL_KINDS[:-1])
                    + " or " + OPTIONAL_KINDS[-1]["label"] + ".")

MISSING = "backup.py could not be reached - run apply-patches.ps1 on this PC"
NO_CRYPTO = ("Backing up needs the `cryptography` package, which is not installed on this "
             "PC - without it nothing is ever written unencrypted, so backups are off "
             "until it is installed")
NO_FOLDER = "Choose a folder for backups first (Settings, Backups)."
PC_ONLY = "Backups are set up on the PC only (Settings, Backups)."
#: The two RESTORE routes' own refusal, said before anything is read
#: (2026-10-10). `PC_ONLY` above is the backups-PANEL line: it tells a caller
#: where the setting lives, which for a restore reads as advice to go and set
#: backups up. What a caller trying to RESTORE needs to hear is that
#: restoring happens at the PC, and that this attempt changed nothing.
#: Measured that night: an API caller was answered 202 "Waiting for your
#: approval, with Windows Hello" and the restore was refused a millisecond
#: later, with no card and no prompt - the route had promised a card that
#: could never appear. A caller that is not this PC is now refused BEFORE the
#: body is looked at, in these words, and is never told to wait: the action is
#: in jarvis_owner_check.PC_ONLY_ACTIONS, so such a caller can never approve
#: it, and the route already knows that (the same `_from_this_pc` the folder
#: route uses). No address and no port is named here.
RESTORE_PC_ONLY = ("Restoring has to be done in Atlas on your PC, so nothing was restored. "
                   "Open Atlas there, then Settings, Backups.")
LOST_CODE = ("Write this down or save it somewhere safe now - Atlas will not show it "
             "again, and cannot recover it. If it is lost, this backup can never be "
             "opened again; there is no other way in.")
#: WHY a database is not in the archive, in the brackets each `excluded_dbs`
#: entry carries (data-integrity audit F1 and F4, 2026-10-28). The chat-history
#: reason is the audit's own ruling: a history whose key is not on this PC, or
#: is not the one that opens it, is left out rather than carried unreadable.
CHAT_HISTORY_KEY_MISSING = ("encryption key missing or mismatched in Windows "
                            "Credential Manager")
#: The same reason for the two OTHER sealed stores (`study.db`, `health.db`),
#: whose key is only ever READ here and never proved against the file - so the
#: honest word is "unreadable", not "mismatched" (data-integrity audit F1,
#: 2026-10-28). A database whose own key could not be read is left out of the
#: archive AND named, exactly like a chat history whose key does not open it.
SEALED_KEY_UNREADABLE = ("encryption key missing or unreadable in Windows "
                         "Credential Manager")
#: And when there IS a key but it does not open the file (2027-01-01): the day
#: a lost key had been replaced by a new one, backups went on reading as complete
#: while every copy of the decks or the medical record in them was unopenable.
SEALED_KEY_WRONG = ("the encryption key in Windows Credential Manager does not "
                    "open it")
SNAPSHOT_FAILED = "could not be read"
#: A settings file that is there but does not read as settings (2027-01-01). It is
#: left out and named in `damaged_settings`, and holds the older backups the way a
#: lost key does: one of them may hold the last good copy.
SETTINGS_DAMAGED = "damaged, so it cannot be read"
#: Why a settings file is not in the archive, in the brackets its
#: `excluded_settings` entry carries (2026-10-30). It should never fire: a file
#: attached to a chat is never written down. It exists so that if one ever is,
#: the archive leaves it out AND says so rather than carrying it silently.
ATTACHMENT_BODY_REFUSED = ("holds a file attached to a chat, which is never written down")
ERASE_LIMIT = ("\"Erase the words\" cannot reach into an older backup: an erased fact's "
               "original words may still be readable in a backup made before it was erased, "
               "until that backup is removed (when it leaves the newest {keep}, unless you marked it "
               "to keep). "
               "A chat you delete is the same, and so is a review deck or card.").format(keep=KEEP)

#: The phone's run, said before it starts (2026-10-13). What a caller about to
#: ask for a backup has to know first: where the file goes, that the code is
#: the only way in, and that nothing is written until the code is kept.
PREPARE_LEAD = ("Your PC will make one locked backup into the folder you chose there, and show "
                "you a recovery code for it. Nothing is written until you say you have saved "
                "that code - so a run you do not finish leaves your PC exactly as it was.")
#: Said when the prepared run exists but the folder does not. `NO_FOLDER` is the
#: PC's own sentence and is reused, never a second wording of the same thing.
COMMIT_NO_RUN = ("That backup run has expired or was never started, so nothing was written. "
                 "Ask for a backup again from your phone.")
COMMIT_WRONG_CODE = ("That is not the code for the backup waiting to be written, so nothing "
                     "was written and your folder is unchanged. Ask for a backup again.")
#: Said to a paired device that is NOT the one that minted this live run (and is
#: not this PC) - even when it presents the exact code (Gemini's Q-A asker
#: guard, 2026-10-24). Plain words: what happened, that nothing changed, and
#: where the run CAN be finished. Deliberately does NOT name the minting
#: device's id or name: a caller that was refused is told what to do, not who
#: to go and ask.
COMMIT_OTHER_DEVICE = (
    "That backup was started on another device, so nothing was written and your folder is "
    "unchanged. Finish it on the phone that started it, or on your PC (Settings, Backups).")
#: The phone-run refusals, and the ONE deliberate change from the first
#: one-tap decision (2026-10-24): there is still no "a phone may not commit"
#: sentence - the phone that minted the run may - but another device holding
#: the code is refused above. The live run, the exact code and the TTL decide
#: WHETHER anything is written; the asker identity decides WHO may make it.
#: `verify.why` values, in the phone's own words. Each says what was ACTUALLY
#: checked: the file's own bytes, never that it can be opened.
CHECK_WORDS = {
    "complete": "Atlas checked this file just now: it is a complete, well-formed backup, "
                "and nothing about it has changed since it was written.",
    "missing": "Atlas cannot find that backup file in the folder any more. Look in the "
               "folder on your PC.",
    "too_small": "That backup file is smaller than a real backup can be, so it is not "
                 "usable. Something may have cut the copy short - make a new backup on "
                 "your PC.",
    "not_a_backup": "That file is not one of Atlas's own backup files. Something else has "
                    "taken its name in the folder - look at the folder on your PC.",
    "unreadable": "Atlas could not read that backup file just now. It may be locked by "
                  "another program (a sync program, or an antivirus scan). More backups are "
                  "still kept; look at the folder on your PC.",
    "no_folder": "No folder has been chosen on your PC yet, so there is nothing to check.",
    "empty": "There is no backup in the folder on your PC yet.",
}
#: Always drawn beside the check line. The one thing a check CANNOT prove, said
#: rather than left to be inferred: only the code opens a backup, and only the
#: PC can try a code.
CHECK_LIMIT = ("Atlas cannot prove from your phone that a backup OPENS - that needs the "
               "recovery code, and codes are only ever typed on your PC. To prove one "
               "opens, open Atlas there, Settings, Backups, and check it with its code.")


class WrongCode(Exception):
    """The recovery code does not open this file (or it is not one of ours)."""


class BackupUnavailable(Exception):
    """Backing up or restoring cannot go ahead; the message is plain words."""


# ---------------------------------------------------------------------------
#   Settings, the gate, the clock - replaceable, so the tests open nothing
# ---------------------------------------------------------------------------


def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def _source_dir() -> Path:
    """The folder this module is RUNNING FROM - the live backend folder, the
    one holding jarvis_hud.py, jarvis_gate.py and the rest. There is exactly
    one honest answer and this is it: the copy of this module that is executing
    is in that folder by definition, so `__file__` always names it, with no
    setting to keep in step and nothing to get wrong on the owner's PC (the
    path is different on every machine, and a setting would only be a second
    thing to fix).

    Replaceable in tests, exactly like `_config_dir()`, so a test never writes
    into the folder the test itself is running from."""
    try:
        return Path(__file__).resolve().parent
    except Exception:
        return Path.cwd()


#: The medical record's own file name, and the archive name it travels under
#: (2026-10-24). It is NOT a flat name in the settings folder: its module owns
#: the `medical/` folder and the JARVIS_MEDICAL_DB override, and this module
#: must carry the file the store actually reads, so both directions ask
#: `_medical_db()`. The archive keeps the folder too (`db/medical/health.db`),
#: so a restore puts it back inside `medical/` and never beside memory.db.
MEDICAL_DB = "health.db"
MEDICAL_ARCHIVE_DB = "medical/health.db"


#: The data-removal tracker, the other database with a folder of its own.
TRACKER_DB = "tracker.db"
TRACKER_ARCHIVE_DB = "privacy/tracker.db"


def _tracker_db() -> Path:
    """Where jarvis_privacy_removal.py keeps its tracker, under the same folder
    every other database is read from and restored to."""
    return _config_dir() / "privacy" / TRACKER_DB


def _medical_db() -> Path:
    """The medical record's real path on this PC, as its own module computes it.

    Imported, not copied: jarvis_medical_advocate.store_path() owns the folder,
    the file name and the JARVIS_MEDICAL_DB override, and a backup must carry
    the same file the store reads. A backend without that module (an older
    install) falls back to <settings>/medical/health.db, where the feature puts
    it. Replaceable in tests exactly like `_config_dir()` and `_source_dir()`,
    so a suite never reads or writes the owner's own record.
    """
    try:
        import jarvis_medical_advocate as medical
        return Path(medical.store_path())
    except Exception:                              # noqa: BLE001 - absence is enough
        return _config_dir() / "medical" / MEDICAL_DB


def settings_path() -> Path:
    """backup.json in the Atlas settings folder: {"folder": str|None}. The
    LAST backup's own outcome is kept in memory only (_B_STATE), never here -
    it can carry a one-time recovery code, which must never touch disk."""
    return _config_dir() / "backup.json"


def _load_settings() -> dict:
    try:
        raw = json.loads(settings_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"folder": None}
    except (OSError, ValueError):
        return {"folder": None}
    if not isinstance(raw, dict):
        return {"folder": None}
    folder = raw.get("folder")
    out = {"folder": folder if isinstance(folder, str) and folder else None}
    if raw.get("stories") is True:
        out["stories"] = True
    return out


def _save_settings(data: dict) -> None:
    p = settings_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + f".{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, p)


#: The LAST restore's outcome, PERSISTED (Gemini ruling 8.1, 2026-10-20). It
#: used to live only in this process's memory: any later GET /api/backup - the
#: desktop's own panel poll, or the phone asking for the folder - handed the
#: outcome (and once, the safety backup's recovery code) to whoever read first,
#: and a restart lost it entirely. Now the record is written here and read
#: until the owner DISMISSES it (`DISMISS_ROUTE`), not until someone polls.
LAST_RESTORE_FILE = "last-restore.json"

#: Said IN the persisted record, because the recovery code itself is
#: deliberately absent: the code is one-time and never touches disk
#: (`settings_path`, `take_restore_result`). Persisting the code would turn a
#: theft of one small file into "open every older backup", which is exactly the
#: rule the design refuses - so the durable record keeps everything EXCEPT the
#: code, and says so rather than looking silently incomplete.
RECOVERY_CODE_HINT = ("The safety backup's recovery code was shown once, in the panel, when "
                      "the restore finished. It is deliberately NOT stored on disk by "
                      "Atlas (a stored code would open the safety backup for anyone who "
                      "read the file), so write it down when you see it.")

#: The short record left when the FULL `last-restore.json` could not be written
#: (a full disk, a folder that went away). The previous restore's record would
#: otherwise stay there and be reported as the current one after a restart
#: (audit 2026-10-21, M3), so the fallback says plainly what happened and keeps
#: only the outcome it knows; the names of restored files are what is lost.
PERSIST_FAILED_WORDS = ("The restore finished, but Atlas could not save its full record to "
                        "disk (a full disk, or the settings folder could not be written). "
                        "What is known is shown here; after a restart only this short notice "
                        "remains, without the list of restored files. The safety backup's "
                        "recovery code was shown once, in the panel.")

#: The most a `last-restore.json` may be before it is refused as damaged. The
#: record is a handful of short fields; anything bigger is not one of ours (a
#: corrupt or hand-edited file must not be read into memory without a bound).
MAX_RESTORE_RESULT_BYTES = 256 * 1024

#: Added when the safety backup that made the restore undoable is not there any
#: more after the apply finished (audit 2026-10-21, LOW-5).
SAFETY_LOST_WARNING = ("WARNING: the safety backup made just before this restore is no longer "
                       "in the backup folder, so the one-time recovery code can no longer "
                       "open it. Your data was restored, but the step back is gone - check "
                       "the backup folder before relying on it.")


def last_restore_path() -> Path:
    """last-restore.json in the Atlas settings folder.

    Everything a reader needs to show the last restore - outcome, when, the
    safety backup's NAME, and the exact filenames replaced - EXCEPT the
    one-time recovery code, which is never written here (see
    `RECOVERY_CODE_HINT`)."""
    return _config_dir() / LAST_RESTORE_FILE


def _own_settings_files() -> tuple:
    """The settings-folder JSON files that are JARVIS'S OWN BOOKKEEPING.

    `backup.json` names the backup folder; `last-restore.json` is the last
    restore's record. Neither is owner data, so neither belongs inside a
    backup - and the restore's own settings allow-list must refuse them too:
    a `last-restore.json` riding in an archive would be restored as if it were
    a settings file and could put an OLD record over the current one (audit
    2026-10-21, M1). One tuple, so the archive rule and the restore rule
    cannot drift apart."""
    return (settings_path().name, last_restore_path().name)


def _write_json_durable(path: Path, data: dict) -> None:
    """Write one small JSON state file, flushed and fsynced before the rename.

    `last-restore.json` is the owner's only record of what a restore replaced
    once the process has restarted, so it must be on disk when this returns,
    not merely in the page cache. The temp file goes beside it (same folder,
    same volume, so the rename is atomic) and is removed if anything fails.

    FSYNC DECISION (audit 2026-10-21, NIT): the FILE is fsynced, the containing
    DIRECTORY is not. On this project's platform (Windows/NTFS) a rename is
    journaled, so the directory fsync POSIX would want is not needed here; and
    on POSIX a lost rename after a crash costs one restore notice (the code it
    could carry was never on disk anyway, `RECOVERY_CODE_HINT`), never data."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{uuid.uuid4().hex[:8]}.tmp")
    try:
        with tmp.open("w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, indent=2))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def _tier(action: str) -> str:
    try:
        return str(fw.action_tier(action)) if fw is not None else "ask"
    except Exception:
        return "ask"


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-backup-card", daemon=True).start()


def _audit(event: str, detail: dict) -> None:
    # Counts and outcomes only: never a folder's path, never a recovery code,
    # and never the CONTENT of a file. THE ONE EXCEPTION (2026-10-20 ruling
    # 8.1, accepted; audit 2026-10-21 LOW-6): `backup.restored` carries the
    # exact NAMES of the files put back, because the owner asked for that
    # receipt - names are metadata, not the files' words.
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


def _from_this_pc(peer, local) -> bool:
    try:
        import jarvis_owner_check
        return bool(jarvis_owner_check.from_this_pc(peer, local))
    except Exception:
        return False  # cannot tell: fail closed, nothing runs


def _owner_check_armed() -> bool:
    try:
        import jarvis_owner_check
        return bool(jarvis_owner_check.armed())
    except Exception:
        return False


def check_folder(path) -> str:
    """The folder, as it would be kept, or ValueError with a sentence.

    Reused from jarvis_documents.py - not copied - so backups are refused
    the same places "Folders Atlas may look in" is (a drive's top, the
    whole user folder, Windows' own folders, anywhere file_read refuses):
    one list of unsafe places, never two that can drift apart.
    """
    import jarvis_documents
    return jarvis_documents.check_folder(path)


# ---------------------------------------------------------------------------
#   The lock: AES-256-GCM, a key stretched from the code by Argon2id
# ---------------------------------------------------------------------------


def generate_code() -> str:
    """A fresh recovery code: 20 characters, 4 groups of 5, from an
    alphabet with no 0/O/1/I/L. Never logged, never written to a file,
    never kept by this module past the response that shows it once."""
    chars = [secrets.choice(CODE_ALPHABET) for _ in range(CODE_GROUPS * CODE_GROUP_LEN)]
    groups = ["".join(chars[i:i + CODE_GROUP_LEN])
              for i in range(0, len(chars), CODE_GROUP_LEN)]
    return "-".join(groups)


def _clean_code(code) -> str:
    """As the owner would type it back: upper-cased, hyphens and spaces
    dropped, so "abcd-efghj" and "ABCDEFGHJ" and "abcd efgh j" all match."""
    return "".join(ch for ch in str(code or "").upper() if ch.isalnum())


def _auto():
    """jarvis_backup_auto.py (one recovery code, daily backups, extra places),
    or None on an install that does not have it yet."""
    try:
        import jarvis_backup_auto
        return jarvis_backup_auto
    except Exception:  # pragma: no cover - not shipped yet
        return None


def one_code_ready() -> bool:
    auto = _auto()
    return bool(auto is not None and auto.ready())


def _require_crypto() -> None:
    if AESGCM is None or Argon2id is None:
        raise BackupUnavailable(NO_CRYPTO)


def _derive_key(salt: bytes, code: str) -> bytes:
    kdf = Argon2id(salt=salt, length=KEY_LEN, iterations=ARGON_ITERATIONS,
                   lanes=ARGON_LANES, memory_cost=ARGON_MEMORY_KIB)
    return kdf.derive(_clean_code(code).encode("utf-8"))


def encrypt_blob(data: bytes, code: str) -> bytes:
    """The on-disk format - see the module docstring's diagram. `data` is
    the whole zip archive's bytes, held in memory only until this returns."""
    _require_crypto()
    salt = secrets.token_bytes(SALT_LEN)
    nonce = secrets.token_bytes(NONCE_LEN)
    header = MAGIC + _HEADER_STRUCT.pack(ARGON_LANES, ARGON_MEMORY_KIB, ARGON_ITERATIONS)
    header += salt + nonce
    key = _derive_key(salt, code)
    aes = AESGCM(key)
    return header + aes.encrypt(nonce, data, header)


def decrypt_blob(blob: bytes, code: str) -> bytes:
    """The zip bytes back, or WrongCode - never AESGCM's own exception, so a
    caller never has to know cryptography's exception types to handle it."""
    _require_crypto()
    auto = _auto()
    if auto is not None and isinstance(blob, (bytes, bytearray)) and \
            bytes(blob[:len(auto.MAGIC2)]) == auto.MAGIC2:
        return auto.unlock_bytes(bytes(blob), code)
    head_len = len(MAGIC) + _HEADER_STRUCT.size + SALT_LEN + NONCE_LEN
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < head_len or \
            bytes(blob[:len(MAGIC)]) != MAGIC:
        raise WrongCode("that is not an Atlas backup file")
    header = bytes(blob[:head_len])
    lanes, memory_kib, iterations = _HEADER_STRUCT.unpack(
        header[len(MAGIC):len(MAGIC) + _HEADER_STRUCT.size])
    salt = header[len(MAGIC) + _HEADER_STRUCT.size: len(MAGIC) + _HEADER_STRUCT.size + SALT_LEN]
    nonce = header[len(MAGIC) + _HEADER_STRUCT.size + SALT_LEN:head_len]
    ciphertext = bytes(blob[head_len:])
    if len(ciphertext) < TAG_LEN:
        raise WrongCode("that backup file is damaged - it is cut short (a copy or a sync "
                        "that did not finish?)")
    try:
        kdf = Argon2id(salt=salt, length=KEY_LEN, iterations=iterations,
                       lanes=lanes, memory_cost=memory_kib)
        key = kdf.derive(_clean_code(code).encode("utf-8"))
        aes = AESGCM(key)
        return aes.decrypt(nonce, ciphertext, header)
    except InvalidTag:
        raise WrongCode("that recovery code does not open this backup (or the file is "
                        "damaged, for instance a copy that did not finish)") from None
    except (ValueError, TypeError) as exc:
        raise WrongCode(f"that backup file is damaged ({type(exc).__name__})") from None


# ---------------------------------------------------------------------------
#   Gathering what gets backed up
# ---------------------------------------------------------------------------


#: The working folders that hold unlocked database copies while a backup is
#: made. A crash or a power cut leaves one behind in the temporary folder.
TEMP_PREFIX = "jarvis-backup-tmp-"
#: Our own names only: the prefix above, or the plain one used before it, and
#: the eight characters `tempfile` adds.
_TEMP_NAME = re.compile(r"jarvis-backup-(tmp-)?[a-z0-9_]{8}")
TEMP_STALE_S = 15 * 60


def _is_link(st) -> bool:
    """A symbolic link, or on Windows a junction or other reparse point."""
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)


def clean_temp_leftovers(root=None, *, now: Optional[float] = None) -> int:
    """Removes working folders an interrupted backup left behind. Returns how
    many. A folder goes only when its name is ours, everything in it is a plain
    file named like a database a backup copies, and nothing in it has changed
    for `TEMP_STALE_S` (another backup may be running). Links are never
    followed, and anything else is left exactly as it is."""
    root = Path(root or tempfile.gettempdir())
    now = time.time() if now is None else now
    ours = {n + tail for n in SOURCE_DBS for tail in ("", "-wal", "-shm", "-journal")}
    removed = 0
    try:
        entries = list(os.scandir(root))
    except OSError:
        return 0
    for entry in entries:
        if not _TEMP_NAME.fullmatch(entry.name):
            continue
        try:
            st = os.lstat(entry.path)
            if not stat.S_ISDIR(st.st_mode) or _is_link(st):
                continue
            files, newest = [], st.st_mtime
            for inner in os.scandir(entry.path):
                info = os.lstat(inner.path)
                if inner.name not in ours or not stat.S_ISREG(info.st_mode) or _is_link(info):
                    files = None
                    break
                files.append(inner.path)
                newest = max(newest, info.st_mtime)
            # An empty folder under the old, shorter name could be anyone's.
            if files is None or now - newest < TEMP_STALE_S or (
                    not files and not entry.name.startswith(TEMP_PREFIX)):
                continue
            for f in files:
                os.unlink(f)
            os.rmdir(entry.path)
            removed += 1
        except OSError:
            continue
    if removed:
        _audit("backup.temp_cleaned", {"folders": removed})
    return removed


def _table_counts(db_path: Path) -> dict:
    """{table: row count} for every real table in `db_path` - a manifest
    number, never a row's content. {} for a missing or unreadable file."""
    if not db_path.is_file():
        return {}
    try:
        conn = sqlite3.connect(str(db_path), timeout=DB_BUSY_TIMEOUT_S)
    except sqlite3.DatabaseError:
        return {}
    try:
        conn.execute("PRAGMA query_only = 1")
        names = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        out = {}
        for name in names:
            try:
                out[name] = conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            except sqlite3.DatabaseError:
                continue
        return out
    except sqlite3.DatabaseError:
        return {}
    finally:
        conn.close()


def _snapshot_db(src: Path, dest: Path) -> bool:
    """A safe-while-running copy of `src` at `dest`, via SQLite's own online
    backup API. False (never raises) when `src` does not exist or cannot be
    read - that database is simply left out of the archive."""
    if not src.is_file():
        return False
    # A LOCKED memory.db (jarvis_sealed_db.py, DEF-055) does not open with plain
    # sqlite3, and without this branch it would be silently left out of every
    # backup. The archive is itself encrypted, so a plain copy inside it is
    # fine; a restore hands back a plain file that the lock switch locks again.
    # No key, no library or a wrong key: False - "could not be read" - never an
    # empty file standing in for the memory.
    try:
        import jarvis_sealed_db as _sealed
    except Exception:                              # noqa: BLE001 - optional module
        _sealed = None
    if _sealed is not None and _sealed.is_locked(src):
        return _sealed.plain_snapshot(src, dest)
    try:
        source = sqlite3.connect(str(src), timeout=DB_BUSY_TIMEOUT_S)
    except sqlite3.DatabaseError:
        return False
    try:
        target = sqlite3.connect(str(dest), timeout=DB_BUSY_TIMEOUT_S)
        try:
            source.backup(target)
        finally:
            target.close()
    except sqlite3.DatabaseError:
        return False
    finally:
        source.close()
    return dest.is_file()


def _chat_history_key_b64() -> Optional[str]:
    """The chat-history encryption key that is ALREADY on this PC, base64, or
    None when there is none (or Credential Manager cannot be reached).

    READ-ONLY, and that is the whole point (data-integrity audit F1,
    2026-10-28). This used to call `jarvis_chat_log.CredentialKey()()`, whose
    provider MINTS a fresh key when Credential Manager holds no entry - so a
    backup taken on a PC whose key was gone made a new key, embedded it, and
    recorded `chat_history_key: true` for an archive nothing could open. It now
    asks `jarvis_chat_log.get_existing_key()`, which never makes one, and the
    result is only used when it PROVES itself against the archived database:
    see `_chat_history_key_opens` and `build_archive`.

    Read the SAME way jarvis_chat_log.py reads it - not copied."""
    try:
        import jarvis_chat_log
        key = jarvis_chat_log.get_existing_key()
    except Exception:                              # noqa: BLE001 - reported by absence
        return None
    if not isinstance(key, (bytes, bytearray)) or len(bytes(key)) != 32:
        return None
    return base64.b64encode(bytes(key)).decode("ascii")


def _chat_history_key_opens(key_b64, db_path) -> bool:
    """True only when the base64 key really opens the chat history at
    `db_path` (the `meta` `k='check'` row, read read-only).

    The test itself is jarvis_chat_log.py's own (`verify_key_opens_db`), not a
    copy: the seal format, the associated data and the check row all live
    there. False for anything else - a key that is not base64, a missing
    module, a database this PC cannot read."""
    if not key_b64:
        return False
    try:
        import jarvis_chat_log
        key = base64.b64decode(str(key_b64).encode("ascii"), validate=True)
        return bool(jarvis_chat_log.verify_key_opens_db(db_path, key))
    except Exception:                              # noqa: BLE001 - reported by False
        return False


def _db_has_rows(db_path) -> bool:
    """True when any table of the database at `db_path` holds a row.

    Used by `build_archive` to tell an EMPTY chat history (nothing to protect,
    so it may ride without a key) from one that holds the owner's conversations
    or tag names (which must never be carried without a key that opens them).
    A database this PC cannot read answers True: the cautious half, because the
    alternative would carry it with no key and call it complete."""
    counts = _table_counts(db_path)
    if not counts:
        return True
    return any(int(n or 0) > 0 for n in counts.values())


def _study_decks_key_b64() -> Optional[str]:
    """The review decks' own encryption key, base64, or None when it cannot
    be read. Read the SAME way jarvis_decks.py reads it (its own Credential
    Manager entry, "Jarvis Backend/study decks key"), and only called when
    study.db exists.

    READ-ONLY (data-integrity audit F1, 2026-10-28, same rule as the chat
    history): `jarvis_decks`'s own provider makes a key on first use, and a
    backup must not. Minting one here would put a fresh key into the archive
    beside a `study.db` sealed with the OLD one - a database nothing can open,
    printed as a complete backup. No readable key means no file (see
    `build_archive`)."""
    try:
        import jarvis_chat_log
        import jarvis_decks
        key = jarvis_chat_log.CredentialKey(jarvis_decks.KEY_TARGET).get_existing()
        if not isinstance(key, (bytes, bytearray)) or len(bytes(key)) != 32:
            return None
        return base64.b64encode(bytes(key)).decode("ascii")
    except Exception:
        return None


def _medical_key_b64() -> Optional[str]:
    """The medical store's own encryption key, base64, or None when it cannot
    be read. Read the SAME way jarvis_medical_advocate.py reads it - through
    that module's own Credential Manager entry, "Jarvis Backend/medical key",
    never chat history's - and only called when health.db exists.

    READ-ONLY for the same reason as the review decks: the module's provider
    mints on first use, and a backup that minted would carry health.db under a
    key that opens nothing. No readable key, no health.db in the archive: see
    `build_archive`."""
    try:
        import jarvis_chat_log
        import jarvis_medical_advocate
        key = jarvis_chat_log.CredentialKey(
            jarvis_medical_advocate.KEY_TARGET).get_existing()
        if not isinstance(key, (bytes, bytearray)) or len(bytes(key)) != 32:
            return None
        return base64.b64encode(bytes(key)).decode("ascii")
    except Exception:                              # noqa: BLE001 - reported by absence
        return None


def _sealed_module(name: str):
    """The module that owns a sealed store; it knows how to test a key."""
    import importlib
    return importlib.import_module({STUDY_DB: "jarvis_decks",
                                    MEDICAL_DB: "jarvis_medical_advocate"}[name])


def _store_needs_key(name: str, db_path) -> bool:
    """True when the store holds something sealed. Unsure is True."""
    try:
        return bool(_sealed_module(name).needs_key(db_path))
    except Exception:                              # noqa: BLE001
        return True


def _store_key_opens(name: str, key_b64, db_path) -> bool:
    """True only when the base64 key really opens the store at `db_path`."""
    if not key_b64:
        return False
    try:
        if isinstance(key_b64, (bytes, bytearray)):
            key_b64 = bytes(key_b64).decode("ascii").strip()
        key = base64.b64decode(key_b64, validate=True)
        return bool(_sealed_module(name).verify_key_opens_db(db_path, key))
    except Exception:                              # noqa: BLE001
        return False


def _entry_name(entry) -> str:
    return str(entry).split(" (", 1)[0]


def key_trouble(manifest) -> list:
    """What a backup left out because nothing here opens it: a store whose key
    is gone, or a damaged settings file."""
    why = (CHAT_HISTORY_KEY_MISSING, SEALED_KEY_UNREADABLE, SEALED_KEY_WRONG)
    manifest = manifest or {}
    return ([_entry_name(e) for e in manifest.get("excluded_dbs") or []
             if str(e).endswith(tuple(f"({w})" for w in why))]
            + [str(n) for n in manifest.get("damaged_settings") or []])


def _settings_bytes(path: Path) -> tuple:
    """(bytes, "") for a settings file that reads; (None, "") when it holds
    nothing at all, which is the same as no file; (None, why) otherwise."""
    import jarvis_safe_file as SF
    try:
        raw = SF._bytes(path)
    except OSError:
        return None, SNAPSHOT_FAILED
    if raw is None:
        # Nothing in it. Bytes that are all zeros or spaces are what a power cut
        # leaves, so the older backups that hold the real file are kept.
        try:
            hollow = path.stat().st_size > 0
        except OSError:
            hollow = False
        return None, SETTINGS_DAMAGED if hollow else ""
    return (raw, "") if SF._parse(raw, object)[1] else (None, SETTINGS_DAMAGED)


def _leave_out_settings(manifest: dict, name: str, why: str) -> None:
    manifest.setdefault("excluded_settings", []).append(f"{name} ({why})")
    if why == SETTINGS_DAMAGED:
        manifest.setdefault("damaged_settings", []).append(name)


#: The job helper's two private files (2026-12-10). When sealed, the key that
#: opens them travels inside this encrypted archive, or the files are left out
#: (and named): a sealed file nobody can open is not a backup.
JOB_FILES = ("job_vault.json", "job_tracker.json")
JOB_FILES_KEY_ARCHIVE = "secrets/job-files-key.b64"


def _job_files_key_b64() -> Optional[str]:
    """The job files' key, base64, or None. READ-ONLY: a backup never mints a key."""
    try:
        import jarvis_job_hunt
        key = jarvis_job_hunt.get_key(create=False)
        if not isinstance(key, (bytes, bytearray)) or len(bytes(key)) != 32:
            return None
        return base64.b64encode(bytes(key)).decode("ascii")
    except Exception:                              # noqa: BLE001 - reported by absence
        return None


def _is_sealed_job_file(path: Path) -> bool:
    try:
        import jarvis_job_hunt
        return path.name.casefold() in JOB_FILES and jarvis_job_hunt.is_sealed(path)
    except Exception:                              # noqa: BLE001
        return False


def _toml_source() -> Optional[Path]:
    try:
        if fw is not None:
            p = fw.config_path()
            return Path(p) if p else None
    except Exception:
        pass
    return None


def _walk_files(root: Path):
    if not root.is_dir():
        return
    for p in sorted(root.rglob("*")):
        if p.is_file():
            yield p


def _addon_roots() -> dict:
    """tree name -> the live folder it is carried from and restored to.

    Asked at call time, never captured, and each by the rule its own module
    keeps (the env overrides included), so a backup reads exactly the folders
    the running program reads. `_config_dir()` and `_source_dir()` are the two
    places a test points at scratch, and every root below follows them."""
    conf = _config_dir()
    try:
        import jarvis_private_addons as _pa
        private = Path(_pa.private_root(conf))
    except Exception:                                   # noqa: BLE001
        private = conf / "private"
    skills = Path(os.environ.get("JARVIS_SKILLS_DIR") or (conf / "skills"))
    off_env = str(os.environ.get("JARVIS_SKILLS_OFF") or "").strip()
    skills_off = Path(off_env) if off_env else skills.parent / "skills-off"
    try:
        import jarvis_plugins as _pl
        plugins = Path(_pl.plugins_dir(here=_source_dir()))
    except Exception:                                   # noqa: BLE001
        plugins = _source_dir() / "jarvis_plugins"
    return {"private": private, "skills": skills, "skills-off": skills_off,
            "plugins": plugins}


def _optional_places() -> dict:
    """kind id -> where it lives on this PC: a folder (or, for a kind with
    `only`, the folder its files are in). Asked at call time."""
    conf = _config_dir()
    out = {"built-apps": conf / "apps", "custom-voices": conf / "voices",
           "taught-websites": conf / "chatbot", "privacy-details": conf / "privacy",
           "cloud-lessons": conf,
           "call-recordings": Path(os.environ.get("JARVIS_CALL_RECORDINGS")
                                   or conf / "call-recordings"),
           "audio-episodes": conf / "episodes"}
    try:
        import jarvis_audio_episode
        out["audio-episodes"] = Path(jarvis_audio_episode.episodes_folder())
    except Exception:                                   # noqa: BLE001
        pass
    out["pictures"] = _pictures_folder(conf)
    return out


def _pictures_folder(conf: Path) -> Path:
    """Where made pictures are saved. The settings file is read here: the
    picture module itself is kept out of every other module's reach."""
    try:
        chosen = json.loads((conf / "pictures.json").read_text(encoding="utf-8")).get("folder")
        if isinstance(chosen, str) and chosen.strip():
            return Path(chosen.strip())
    except Exception:                                   # noqa: BLE001
        pass
    home = os.environ.get("USERPROFILE") or os.environ.get("HOME") or ""
    return Path(home) / "Pictures" / "Jarvis" if home else Path.cwd() / "Jarvis pictures"


def _kind_has_something(kind: dict, root: Path) -> bool:
    """Whether this PC holds anything of this kind. Stops at the first file."""
    try:
        if kind["id"] == "cloud-lessons":
            return (root / "cloud-lessons-store.bin").is_file()
        if kind.get("only"):
            return any((root / n).is_file() for n in kind["only"])
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames[:] = [d for d in dirnames if d != ".tasks"]
            if any(not (kind["id"] == "custom-voices" and Path(dirpath) == root)
                   for _n in filenames):       # voices/state.json is a setting, not a voice
                return True
    except OSError:
        pass
    return False


def not_inside() -> list:
    """The labels of what is on this PC and not in its backups, in table order."""
    places = _optional_places()
    return [k["label"] for k in OPTIONAL_KINDS
            if not (k["on"] and k["ready"]) and k["id"] in places
            and _kind_has_something(k, places[k["id"]])]


def not_inside_words(labels) -> str:
    """"Not in this backup: a and b. ...", or "" when nothing is missing."""
    labels = [str(n) for n in labels or [] if n]
    return f"Not in this backup: {_name_list(labels)}. {NOT_INSIDE_TAIL}" if labels else ""


def manifest_not_inside(manifest) -> str:
    """The same words about a backup already made."""
    got = (manifest or {}).get("not_inside")
    return not_inside_words(got) if isinstance(got, list) else NOT_INSIDE_OLDER


def _addon_files(root: Path):
    """Every file to carry under `root`, as (path, posix relative name), in
    a fixed order. Links are never followed or carried: a link could point the
    walk anywhere on the PC."""
    if not root.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        here = Path(dirpath)
        dirnames[:] = sorted(d for d in dirnames
                             if d not in ADDON_SKIP_DIRS and not (here / d).is_symlink())
        for name in sorted(filenames):
            f = here / name
            if name.endswith(ADDON_SKIP_SUFFIXES) or f.is_symlink() or not f.is_file():
                continue
            yield f, f.relative_to(root).as_posix()


def _archive_addons(zf: zipfile.ZipFile, manifest: dict) -> None:
    """The owner's add-on folders, under `addons/<tree>/` (see ADDON_TREES)."""
    counts = {}
    roots = dict(_addon_roots())
    places = _optional_places()
    roots.update({k["id"]: places[k["id"]] for k in OPTIONAL_KINDS
                  if k["on"] and k["ready"] and k["id"] in places})
    for tree, root in roots.items():
        n, size, left_out = 0, 0, 0
        only = OPTIONAL_BY_ID.get(tree, {}).get("only")
        for f, rel in _addon_files(root):
            if only and rel not in only:
                continue
            try:
                st = f.stat().st_size
            except OSError:
                continue
            if n >= ADDON_MAX_FILES or size + st > ADDON_MAX_BYTES:
                left_out += 1
                continue
            try:
                zf.write(f, arcname=f"{ADDON_PREFIX}{tree}/{rel}")
            except OSError:
                continue
            n += 1
            size += st
        counts[tree] = n
        if left_out:
            manifest.setdefault("excluded_addons", []).append(
                f"{left_out} file{'' if left_out == 1 else 's'} in your {tree} "
                f"folder ({ADDON_TOO_BIG})")
    manifest["addon_files"] = counts
    manifest["not_inside"] = not_inside()


def _archive_settings_names(zf: zipfile.ZipFile, conf: Path, manifest: dict) -> None:
    """The settings files the `*.json` glob cannot match, because their
    extension is not `.json`: `SETTINGS_NAMES` (2026-10-13 - config.toml, the
    HUD's own settings, was in no backup of any kind until this). Written
    under the same `settings/` prefix as the JSON files, so a restore routes
    them home through the rule that already exists. A name whose file is not
    there is skipped, exactly as for a database; one that cannot be read is
    skipped too and the count says how many really went in, because a file
    that will not open is never a reason to fail the whole backup.
    """
    for name in SETTINGS_NAMES:
        src = conf / name
        if not src.is_file():
            continue
        try:
            zf.write(src, arcname=f"settings/{name}")
            manifest["settings_files"] += 1
            manifest["named_settings"][name] = True
        except OSError:
            continue


def _archive_money_limits(zf: zipfile.ZipFile, conf: Path, manifest: dict) -> None:
    """Carry the spending limits (`chatbot/api-money.json`, 2026-12-10).

    Only when the file is a JSON object (numbers only, by its own module's
    contract); a file that is not is left out and the manifest names it, never
    its content. Missing or unreadable is skipped like any settings file."""
    src = conf.joinpath(*MONEY_LIVE_PARTS)
    if not src.is_file():
        return
    raw, why = _settings_bytes(src)
    if why:
        _leave_out_settings(manifest, MONEY_LIVE_PARTS[-1], why)
        return
    if raw is None:
        return
    if not isinstance(json.loads(raw.decode("utf-8-sig")), dict):
        manifest.setdefault("excluded_settings", []).append(
            f"{MONEY_LIVE_PARTS[-1]} (could not be read as the spending limits)")
        return
    zf.writestr(MONEY_ARCHIVE_NAME, raw)
    manifest["settings_files"] += 1
    manifest["named_settings"][MONEY_LIVE_PARTS[-1]] = True


def _named_settings_entries(names) -> list:
    """The archive entries that belong in the settings folder: the JSON files
    (`settings/*.json`, the long-standing rule) and `SETTINGS_NAMES`
    (`settings/config.toml`, `settings/speed.jsonl`). One list, so the rule for
    what may land in the owner's settings folder is stated once and
    `_apply_restore` cannot drift away from `build_archive`.

    Atlas's OWN bookkeeping JSON files are refused here even when an archive
    carries them (an older backup, or a crafted one): `_own_settings_files`
    (audit 2026-10-21, M1) - restoring `last-restore.json` from a backup would
    report an OLD restore as the current one, and `backup.json` would silently
    change the backup folder from an archive. Compared CASEFOLDED: NTFS is
    case-insensitive, so `settings/Last-restore.json` would otherwise land on
    the real `last-restore.json` (audit addendum 2026-10-21, V1).
    """
    own = {name.casefold() for name in _own_settings_files()}
    out = []
    for name in names:
        if not name.startswith("settings/"):
            continue
        rest = name[len("settings/"):]
        if name == MONEY_ARCHIVE_NAME:
            out.append(name)
            continue
        if rest.casefold() in own:
            continue
        if rest.endswith(".json") or rest in SETTINGS_NAMES:
            out.append(name)
    return out


# ---------------------------------------------------------------------------
#   An attached file's bytes never ride in a backup (2026-10-30)
# ---------------------------------------------------------------------------
# The owner's decision of 2026-10-29: a file attached to a chat is read on this
# PC and never written down. jarvis_chat_log.strip_attachment_fields enforces
# that for the history, and jarvis_agent takes the field off before a model
# sees it. This is the third boundary - the `.jbak` archive - because a backup
# copies what this PC has written, and "nothing wrote it" is a promise that has
# to be checkable at the door where it would leave the machine.
#
# What can carry a body: the encrypted chat-history.db (its rows are sealed by
# jarvis_chat_log, and the field never entered a row at all), the notes walk,
# the backend's own `*.py` sources, and the settings JSON files. Only the last
# one is data an arbitrary code path could write, so it is the one this guard
# reads: a settings JSON holding an `attachment` whose value carries `data` is
# NOT written into the archive, and the manifest NAMES it - never its content.

#: The field name(s) a file the owner attached rides in. jarvis_chat_log owns
#: the list; a backend without it still has the one name the wire format uses.
def attachment_fields() -> tuple:
    """The field names an attachment rides in - jarvis_chat_log's own list."""
    try:
        import jarvis_chat_log
        return tuple(jarvis_chat_log.ATTACHMENT_FIELDS)
    except Exception:
        return ("attachment",)


def _attachment_body_in(value, depth: int = 0):
    """The key path of an attached file's BYTES in a JSON-shaped value, or "".

    Only a field that really holds bytes counts: an `attachment` whose value is
    a dict carrying a `data` string (or bytes) longer than a name could argue
    for. A settings file that merely mentions the word is left alone - this is
    not a content filter, it is the one shape the wire format writes.
    """
    if depth > 12:
        return ""
    if isinstance(value, dict):
        for key in attachment_fields():
            got = value.get(key)
            if isinstance(got, dict):
                data = got.get("data")
                if isinstance(data, (bytes, bytearray)) or (
                        isinstance(data, str) and len(data) > 64):
                    return str(key) + ".data"
        for key, got in value.items():
            found = _attachment_body_in(got, depth + 1)
            if found:
                return f"{key}.{found}" if isinstance(key, str) else found
    elif isinstance(value, (list, tuple)):
        for i, got in enumerate(value):
            found = _attachment_body_in(got, depth + 1)
            if found:
                return f"[{i}].{found}"
    return ""


def _settings_json_holds_attachment(src: Path) -> bool:
    """True when this settings file holds an attached file's bytes. Unreadable
    or not-JSON is False: a file this guard cannot parse is the glob's own
    ordinary case, not evidence about an attachment."""
    try:
        return bool(_attachment_body_in(json.loads(src.read_text(encoding="utf-8"))))
    except Exception:
        return False


def build_archive() -> tuple:
    """(zip_bytes, manifest). The manifest is also written INSIDE the zip
    as manifest.json, so a restore preview can read counts and a date
    without touching anything else in the archive."""
    conf = _config_dir()
    manifest = {"created_at": time.time(), "databases": {}, "settings_files": 0,
                "notes_files": 0, "voice_files": 0,
                # Backup-Gap 1 (2026-10-23): the voice profile is NOT carried,
                # and the manifest says so in the owner's words. `voice_files`
                # stays as 0 for older readers.
                "voice_profile_backed_up": False,
                "voice_note": VOICE_REENROL_NOTE,
                # F1/F4 (2026-10-28): `chat_history_key` is true ONLY when the
                # archive holds a key that was PROVED against the database
                # beside it, and `excluded_dbs` names every database this PC
                # has and the archive does not - each entry carrying its own
                # reason in brackets. Both are spoken in the result and the
                # panel, so a backup can never read as complete when it is not.
                "chat_history_key": False,
                "excluded_dbs": [],
                "study_decks_key": False, "medical_key": False,
                "job_files_key": False,
                "framework_toml": False,
                "source_files": 0, "named_settings": {}}
    buf = io.BytesIO()
    with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX) as tmp:
        tmp_path = Path(tmp)
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            chat_key_b64 = None
            store_key_b64 = None
            for name in SOURCE_DBS:
                src = (_medical_db() if name == MEDICAL_DB
                       else _tracker_db() if name == TRACKER_DB else conf / name)
                dest = tmp_path / name
                if name in (STUDY_DB, MEDICAL_DB) and not src.is_file():
                    continue
                made = _snapshot_db(src, dest)
                excluded = ""
                if made and name == CHAT_HISTORY_DB:
                    # PROVE THE KEY OPENS THIS HISTORY BEFORE CARRYING IT (F1,
                    # 2026-10-28). The database is sealed per row, so an archive
                    # that holds it without a key that opens it is an archive
                    # nothing can read: it is EXCLUDED instead, and named in the
                    # result and the panel. A backup never mints a key
                    # (`_chat_history_key_b64` is read-only), so "no key here"
                    # means exactly that. An EMPTY history is the one exception -
                    # there is nothing in it to be unable to read - and it rides
                    # with no key at all.
                    chat_key_b64 = _chat_history_key_b64()
                    if not _chat_history_key_opens(chat_key_b64, dest):
                        if _db_has_rows(dest):
                            chat_key_b64 = None
                            made = False
                            excluded = CHAT_HISTORY_KEY_MISSING
                        else:
                            chat_key_b64 = None
                if made and name in (STUDY_DB, MEDICAL_DB):
                    # The same rule for the decks and the medical record
                    # (2026-10-24, 2026-10-28; PROVED since 2027-01-01, not only
                    # read): their rows are sealed, so the key that opens them
                    # travels inside this encrypted archive, or the file is left
                    # out AND NAMED. A store with nothing sealed in it rides
                    # without a key.
                    store_key_b64 = None
                    if _store_needs_key(name, dest):
                        store_key_b64 = (_study_decks_key_b64() if name == STUDY_DB
                                         else _medical_key_b64())
                        if not _store_key_opens(name, store_key_b64, dest):
                            excluded = (SEALED_KEY_WRONG if store_key_b64
                                        else SEALED_KEY_UNREADABLE)
                            made = False
                if made:
                    manifest["databases"][name] = _table_counts(dest)
                    arcname = (f"db/{MEDICAL_ARCHIVE_DB}" if name == MEDICAL_DB
                               else f"db/{TRACKER_ARCHIVE_DB}" if name == TRACKER_DB
                               else f"db/{name}")
                    zf.write(dest, arcname=arcname)
                    if name == STUDY_DB and store_key_b64:
                        zf.writestr("secrets/study-decks-key.b64", store_key_b64)
                        manifest["study_decks_key"] = True
                    if name == MEDICAL_DB and store_key_b64:
                        zf.writestr("secrets/medical-key.b64", store_key_b64)
                        manifest["medical_key"] = True
                    if name == CHAT_HISTORY_DB and chat_key_b64:
                        zf.writestr("secrets/chat-history-key.b64", chat_key_b64)
                        manifest["chat_history_key"] = True
                elif src.is_file():
                    # F4 (2026-10-28): a database that IS on this PC and did
                    # not make it into the archive is named, not silently
                    # dropped.
                    manifest["excluded_dbs"].append(
                        f"{name} ({excluded or SNAPSHOT_FAILED})")
            own = {name.casefold() for name in _own_settings_files()}
            for jf in sorted(conf.glob("*.json")):
                if jf.name.casefold() in own:
                    # backup.json names only a folder - never useful inside
                    # itself; last-restore.json is the LAST restore's record -
                    # inside a backup it would ride into every later archive,
                    # be restored as if it were owner data, and could report an
                    # OLD restore as current (audit 2026-10-21, M1). Casefolded
                    # because NTFS is case-insensitive (V1 of the addendum).
                    continue
                if _is_sealed_job_file(jf):
                    try:
                        raw, why = jf.read_bytes(), ""     # scrambled on purpose
                    except OSError:
                        raw, why = None, SNAPSHOT_FAILED
                else:
                    raw, why = _settings_bytes(jf)
                if why:
                    _leave_out_settings(manifest, jf.name, why)
                    continue
                if raw is None:
                    continue              # nothing in it: the same as no file
                if _settings_json_holds_attachment(jf):
                    # 2026-10-30: a file attached to a chat is never written
                    # down, so a backup must never carry one. A settings file
                    # that somehow holds the bytes is LEFT OUT and named - the
                    # same shape as a database the archive cannot open.
                    manifest.setdefault("excluded_settings", []).append(
                        f"{jf.name} ({ATTACHMENT_BODY_REFUSED})")
                    continue
                if _is_sealed_job_file(jf):
                    # Sealed (2026-12-10): carry the key too, or leave it out
                    # AND name it - the same rule as the other sealed stores.
                    job_key_b64 = _job_files_key_b64()
                    if not job_key_b64:
                        manifest.setdefault("excluded_settings", []).append(
                            f"{jf.name} ({SEALED_KEY_UNREADABLE})")
                        continue
                    if not manifest["job_files_key"]:
                        zf.writestr(JOB_FILES_KEY_ARCHIVE, job_key_b64)
                        manifest["job_files_key"] = True
                zf.writestr(f"settings/{jf.name}", raw)
                manifest["settings_files"] += 1
            # The settings files whose extension the glob above cannot match
            # (2026-10-13). See SETTINGS_NAMES.
            _archive_settings_names(zf, conf, manifest)
            _archive_money_limits(zf, conf, manifest)
            toml_src = _toml_source()
            if toml_src is not None and toml_src.is_file():
                try:
                    zf.write(toml_src, arcname="jarvis-framework.toml")
                    manifest["framework_toml"] = True
                except OSError:
                    pass
            notes_root = conf / "notes"
            for f in _walk_files(notes_root):
                zf.write(f, arcname=f"notes/{f.relative_to(notes_root)}")
                manifest["notes_files"] += 1
            # The voice enrolment folder is deliberately NOT walked (2026-10-23,
            # Backup-Gap 1): the files are sealed with a Windows Credential
            # Manager key on THIS PC, which a bare-metal restore does not have,
            # so they would come back as dead files the owner believes are
            # usable. The manifest carries the plain-words note instead, and
            # restore refuses to write any voice file it cannot open here.
            # Deliberately NOT walked: the guardian store (guardian/) and the
            # two other non-SQLite files in NOT_BACKED_UP_PATHS. This module
            # never recurses an arbitrary settings subfolder - the notes walk
            # above is the only recursive one left - so a 250 MiB blob store
            # cannot bloat an archive. The recorded reasons are the decision.
            # The backend's own program files, so a backup brings the CODE back
            # with the data (2026-10-05). Top level only: `glob`, not
            # `_walk_files` - see SOURCE_GLOB above for why recursing here is
            # wrong, not merely expensive. A file that cannot be read is left
            # out and the count says how many really went in; this is never a
            # reason to fail the whole backup.
            source_root = _source_dir()
            for sf in sorted(source_root.glob(SOURCE_GLOB)):
                if not sf.is_file():
                    continue
                try:
                    zf.write(sf, arcname=f"{SOURCE_PREFIX}{sf.name}")
                    manifest["source_files"] += 1
                except OSError:
                    continue
            # The owner's skills, plug-in folders and private add-ons
            # (2026-12-15). Bounded and named when cut; see ADDON_TREES.
            _archive_addons(zf, manifest)
            # The chat-history key is written in the database loop above, and
            # only after it PROVES it opens the archived database (F1,
            # 2026-10-28). It used to be written here unconditionally, after
            # the database had already gone in - which is how an archive could
            # say `chat_history_key: true` about a key that opened nothing.
            zf.writestr("manifest.json", json.dumps(manifest))
    return buf.getvalue(), manifest


# ---------------------------------------------------------------------------
#   Making one backup file, and keeping only the last few
# ---------------------------------------------------------------------------


def _with_manifest(zip_bytes: bytes, manifest: dict) -> bytes:
    """The same archive with `manifest` as its manifest.json."""
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as src, \
            zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
        for info in src.infolist():
            if info.filename != "manifest.json":
                out.writestr(info, src.read(info.filename))
        out.writestr("manifest.json", json.dumps(manifest))
    return buf.getvalue()


def _with_member(zip_bytes: bytes, name: str, text: str) -> bytes:
    buf = io.BytesIO(zip_bytes)
    with zipfile.ZipFile(buf, "a", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(name, text)
    return buf.getvalue()


def _file_name(at: float) -> str:
    return time.strftime("jarvis-backup-%Y%m%d-%H%M%S", time.gmtime(at)) + FILE_SUFFIX


def _stamp_of(name: str) -> Optional[str]:
    """The "jarvis-backup-YYYYmmdd-HHMMSS" part of a name that may carry a
    "-N" disambiguator before the extension (two backups made in the same
    second), or None if `name` is not shaped like one of ours."""
    if not (name.startswith("jarvis-backup-") and name.endswith(FILE_SUFFIX)):
        return None
    body = name[:-len(FILE_SUFFIX)]
    parts = body.split("-")
    # "jarvis-backup-YYYYmmdd-HHMMSS" is 4 parts; a 5th, all-digit part is
    # the disambiguator added below for two backups made in the same second.
    if len(parts) == 5 and parts[-1].isdigit():
        return "-".join(parts[:-1])
    return body


#: Smallest a real backup can be: the header, then at least the check bytes.
MIN_FILE_BYTES = len(MAGIC) + _HEADER_STRUCT.size + SALT_LEN + NONCE_LEN + TAG_LEN


def _suffix_of(name: str) -> int:
    """The "-N" a same-second backup carries (1 when it has none)."""
    body = name[:-len(FILE_SUFFIX)] if name.endswith(FILE_SUFFIX) else name
    parts = body.split("-")
    if len(parts) == 5 and parts[-1].isdigit():
        return int(parts[-1])
    return 1


def list_backups(folder, *, now: Optional[float] = None) -> list:
    """[{"name", "at", "size", "complete"}], newest first. `at` is read from
    the file's own name (UTC) - a copy or a sync program can change a file's
    modified time, so the name is trusted - EXCEPT a name dated in the future
    (more than FUTURE_SLACK_S ahead of `now`: the PC's clock was wrong, or the
    name was edited): that one is dated by the file's real modified time
    instead, so it can neither sit at the top for ever nor push the newest
    real backup out. Same second: the "-N" number breaks the tie, so a
    same-second backup is newer than the one it did not overwrite.
    `complete` is False for a file too small to be a backup at all (a copy
    that was cut short): it is listed but never counts as one of the kept."""
    p = Path(folder)
    if not p.is_dir():
        return []
    now = time.time() if now is None else now
    out = []
    for f in p.iterdir():
        if not f.is_file():
            continue
        stamp = _stamp_of(f.name)
        if stamp is None:
            continue
        try:
            at = calendar.timegm(time.strptime(stamp, "jarvis-backup-%Y%m%d-%H%M%S"))
        except ValueError:
            continue
        try:
            st = f.stat()
            size, mtime = st.st_size, st.st_mtime
        except OSError:
            size, mtime = 0, None
        if at > now + FUTURE_SLACK_S and mtime is not None:
            at = min(at, mtime)
        out.append({"name": f.name, "at": at, "size": size, "complete": size >= MIN_FILE_BYTES})
    out.sort(key=lambda r: (r["at"], _suffix_of(r["name"]), r["name"]), reverse=True)
    return out


def check_file(path) -> dict:
    """{"ok", "why", "size"} for one backup file, read from the file itself.

    What this CAN prove, and it is worth saying exactly: the file starts with
    our own magic bytes, its length is a whole one (a header, a salt, a nonce,
    at least the check bytes, and no trailing rubbish), and the Argon2id
    parameters in that header are the ones `encrypt_blob` writes. That is the
    difference between a backup and a copy that was cut short, and it is the
    check `list_backups` alone cannot make - `complete` there is a length, not
    a shape.

    What it CANNOT prove, and never claims to: that the file OPENS. That needs
    the recovery code, which is not on disk anywhere and by design cannot be
    (`generate_code`; `t_a_lost_code_truly_cannot_be_recovered`). So the words
    the phone draws beside a pass are `CHECK_WORDS["complete"]`, and
    `CHECK_LIMIT` says the rest - never "this backup works"."""
    p = Path(path)
    try:
        st = p.stat()
    except FileNotFoundError:
        return {"ok": False, "why": "missing", "size": 0}
    except OSError:
        return {"ok": False, "why": "unreadable", "size": 0}
    size = st.st_size
    if size < MIN_FILE_BYTES:
        return {"ok": False, "why": "too_small", "size": size}
    try:
        with p.open("rb") as fh:
            head = fh.read(len(MAGIC) + _HEADER_STRUCT.size)
    except OSError:
        return {"ok": False, "why": "unreadable", "size": size}
    auto = _auto()
    if auto is not None and head.startswith(auto.MAGIC2):
        if size < auto.MIN_FILE_BYTES:
            return {"ok": False, "why": "too_small", "size": size}
    elif not head.startswith(MAGIC):
        return {"ok": False, "why": "not_a_backup", "size": size}
    try:
        lanes, memory_kib, iterations = _HEADER_STRUCT.unpack_from(head, len(MAGIC))
    except struct.error:                       # pragma: no cover - size checked above
        return {"ok": False, "why": "not_a_backup", "size": size}
    if (lanes, memory_kib, iterations) != (ARGON_LANES, ARGON_MEMORY_KIB, ARGON_ITERATIONS):
        return {"ok": False, "why": "not_a_backup", "size": size}
    # No trailing rubbish: our own file is exactly its header, its salt, its
    # nonce and its ciphertext (which carries the tag). A file LONGER than the
    # minimum by anything is still fine - what would not be is a file whose
    # declared shape cannot fit inside it, and `MIN_FILE_BYTES` is that shape's
    # floor. Everything past the floor is ciphertext, which only the code can
    # read.
    return {"ok": True, "why": "complete", "size": size}


def _folder_name(folder: Optional[str]) -> Optional[str]:
    """The LAST segment of the backup folder, for a phone.

    Deliberately not the whole path: `C:\\Users\\<name>\\Documents\\Jarvis
    Backups` names the owner's Windows account and his folder tree, and
    `docs/ARCHITECTURE.md` section 8 already keeps the memory store's own path
    off the phone for exactly that reason. "Jarvis Backups" answers "where did
    it go?" - which is the question - and the whole path is one tap away on the
    PC that has it."""
    if not folder:
        return None
    try:
        name = Path(folder).name
    except Exception:                          # pragma: no cover - Path is forgiving
        return None
    return name or folder


def status_view() -> dict:
    """GET /api/backup/status - what the FOLDER holds, for the phone.

    Read-only, on any paired device, and it carries no recovery code and no
    full path (see `_folder_name`). Everything in it is read from the folder
    and the settings file at the moment it is asked, so it is TRUE after the
    backend restarts - which the older `last_backup_at` (the PC's memory only,
    cleared on start-up) was not. `net/Backup.kt` draws it; the desktop may
    read the same keys out of `GET /api/backup` and does not need to.

    `verify` is about the NEWEST kept file, read now. `last_attempt` is the
    last run THIS backend made, remembered in memory - it is the only place a
    refusal can be seen, so a failed backup is never reported as a success."""
    with _B_LOCK:
        last_attempt = dict(_B_STATE["last"]) if _B_STATE["last"] else None
    prepared = _pending_for_reader()
    st = _load_settings()
    folder = st["folder"]
    rows = list_backups(folder) if folder else []
    complete = [r for r in rows if r["complete"]]
    newest = complete[0] if complete else None
    if not folder:
        check = {"ok": False, "why": "no_folder"}
    elif newest is None:
        check = {"ok": False, "why": "empty"}
    else:
        check = check_file(Path(folder) / newest["name"])
        check.pop("size", None)
    # The time the phone shows: the newest kept file's own date, which is true
    # after a restart. Falling back to the last ATTEMPT's time only when the
    # folder holds nothing (a run whose file was deleted since, or one that
    # failed after the folder was set).
    at = newest["at"] if newest else (last_attempt or {}).get("at")
    return {
        "available": True,
        "folder": _folder_name(folder),
        "keep": KEEP,
        "kept": len(complete),
        "last_backup_at": at or None,
        "last_backup_name": newest["name"] if newest else None,
        "verify": {"ok": bool(check["ok"]), "why": check["why"],
                   "words": CHECK_WORDS.get(check["why"], ""), "proves_open": False,
                   "limit": CHECK_LIMIT},
        "last_attempt": ({"ok": bool(last_attempt.get("ok")),
                          "at": last_attempt.get("at"),
                          "error": last_attempt.get("error") or ""} if last_attempt else None),
        "prepared": prepared,
        "one_code": _auto().view(here=False) if _auto() is not None else None,
    }


def _still_missing(manifest) -> bool:
    """Something the owner has not let go of was left out of this backup."""
    auto = _auto()
    left = auto.unsettled(manifest) if auto is not None else (manifest or {})
    return bool(left.get("excluded_dbs") or left.get("damaged_settings"))


def _retain(folder, keep_name: Optional[str] = None) -> None:
    """Keeps the newest KEEP complete backups and deletes the rest. The file
    just written (`keep_name`) is NEVER deleted, whatever its rank, and counts
    as one of the KEEP. A file that is too small to be a backup is not counted
    and not deleted (it may be a sync still in progress)."""
    rows = [r for r in list_backups(folder) if r["complete"]]
    auto = _auto()
    if auto is not None:
        if not auto.readable() or auto.held():
            return
        marked = set(auto.kept_names())
        # Files made with the one code, and marked ones, are never counted here.
        rows = [r for r in rows if r["name"] not in marked
                and auto.kind_of(Path(folder) / r["name"]) == "own"
                and auto.made_here(Path(folder) / r["name"])]
    others = [r for r in rows if r["name"] != keep_name]
    room = KEEP - (1 if keep_name and any(r["name"] == keep_name for r in rows) else 0)
    # The newest backup with a story copy stays until a newer one has its own (2026-12-27):
    # a run of backups that could not copy the stories must not push out the last copy.
    last_copy = next((r["name"] for r in rows
                      if _stories_beside(folder, r["name"]).is_file()), None)
    for row in others[max(room, 0):]:
        if row["name"] != last_copy:
            _unlink_backup(folder, row["name"])


# ---------------------------------------------------------------------------
#   The Story desk's folder (2026-12-27, the owner's choice after the review of
#   Atlas's own tools)
#
#   Family recordings and pages are ordinary files in a folder the owner listed,
#   so the archive above never held them. With "also back up my story folders"
#   on, each backup gets a SECOND file beside it, same name, ending ".stories",
#   locked with the SAME recovery code.
#
#   It is a separate file because recordings can be gigabytes: the main archive
#   is built and locked in memory, and AES-GCM refuses more than 2 GiB in one
#   go. This file is written and read in 4 MiB pieces instead. Each piece is
#   locked on its own, numbered, and the last one is marked, so a piece that was
#   changed, moved, dropped or cut off is refused.
#
#   Getting them back never overwrites anything: the files are unpacked into a
#   NEW folder.
# ---------------------------------------------------------------------------

STORIES_SUFFIX = ".stories"
STORIES_MAGIC = b"JSTR1"
STORIES_CHUNK = 4 * 1024 * 1024
#: Story copies are kept beside the newest two backups only: recordings are large.
STORIES_KEEP = 2
STORIES_PHONE = ("this backup was finished from your phone. Press Back up now on your "
                 "PC to copy it")
_S_HEAD = len(STORIES_MAGIC) + _HEADER_STRUCT.size + SALT_LEN + 8


class StoriesUnavailable(Exception):
    """The story copy could not be made or read; the words are for the owner."""


def _story_root() -> Optional[Path]:
    """The Story desk's folder, or None. jarvis_story_desk checks it is still listed."""
    try:
        import jarvis_story_desk
        return jarvis_story_desk.root(must=False)
    except Exception:
        return None


def _story_files(root: Path) -> list:
    """(path, name inside the copy) for every real file on the desk. Links are not
    followed, and a backup file kept inside the folder is not copied into itself."""
    out = []
    for base, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not os.path.islink(os.path.join(base, d)))
        for name in sorted(names):
            path = Path(base) / name
            if name.endswith((FILE_SUFFIX, STORIES_SUFFIX)) or os.path.islink(path) \
                    or not path.is_file():
                continue
            out.append((path, path.relative_to(root).as_posix()))
    return out


def _size_words(n: float) -> str:
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.1f} GB"
    return f"{max(n / 1024 ** 2, 0.1):.1f} MB"


def story_size() -> Optional[tuple]:
    """(files, bytes) on the desk now, or None with no desk folder."""
    root = _story_root()
    if root is None:
        return None
    total = count = 0
    for path, _rel in _story_files(root):
        try:
            total += path.stat().st_size
        except OSError:
            continue
        count += 1
    return count, total


def _piece_aad(head: bytes, number: int, last: bool) -> bytes:
    return head + number.to_bytes(4, "big") + (b"\x01" if last else b"\x00")


class _PieceWriter:
    """Bytes in, locked pieces out."""

    def __init__(self, fh, key: bytes, head: bytes, prefix: bytes):
        self._fh, self._aes, self._head, self._prefix = fh, AESGCM(key), head, prefix
        self._buf, self._n = bytearray(), 0

    def write(self, data: bytes) -> None:
        self._buf += data
        # Strictly greater, so there is always something left for the marked last piece.
        while len(self._buf) > STORIES_CHUNK:
            self._piece(bytes(self._buf[:STORIES_CHUNK]), False)
            del self._buf[:STORIES_CHUNK]

    def close(self) -> None:
        self._piece(bytes(self._buf), True)
        self._buf = bytearray()

    def _piece(self, data: bytes, last: bool) -> None:
        sealed = self._aes.encrypt(self._prefix + self._n.to_bytes(4, "big"), data,
                                   _piece_aad(self._head, self._n, last))
        self._fh.write((b"\x01" if last else b"\x00") + len(sealed).to_bytes(4, "big"))
        self._fh.write(sealed)
        self._n += 1


class _PieceReader:
    """Locked pieces in, bytes out. read(n) returns exactly n bytes or refuses."""

    def __init__(self, fh, code: str):
        _require_crypto()
        head = fh.read(_S_HEAD)
        if len(head) != _S_HEAD or head[:len(STORIES_MAGIC)] != STORIES_MAGIC:
            raise StoriesUnavailable("That is not a story copy made by Atlas.")
        at = len(STORIES_MAGIC)
        lanes, memory_kib, iterations = _HEADER_STRUCT.unpack(head[at:at + _HEADER_STRUCT.size])
        at += _HEADER_STRUCT.size
        salt, prefix = head[at:at + SALT_LEN], head[at + SALT_LEN:]
        key = Argon2id(salt=salt, length=KEY_LEN, iterations=iterations, lanes=lanes,
                       memory_cost=memory_kib).derive(_clean_code(code).encode("utf-8"))
        self._fh, self._aes, self._head, self._prefix = fh, AESGCM(key), head, prefix
        self._buf, self._n, self._done = bytearray(), 0, False

    def _more(self) -> None:
        if self._done:
            raise StoriesUnavailable("The story copy ends in the middle of a file.")
        frame = self._fh.read(5)
        length = int.from_bytes(frame[1:], "big") if len(frame) == 5 else 0
        sealed = self._fh.read(length) if 0 < length <= STORIES_CHUNK + TAG_LEN else b""
        if not sealed or len(sealed) != length:
            raise StoriesUnavailable("The story copy is cut short or damaged (a copy or a "
                                     "sync that did not finish?).")
        last = frame[:1] == b"\x01"
        try:
            data = self._aes.decrypt(self._prefix + self._n.to_bytes(4, "big"), sealed,
                                     _piece_aad(self._head, self._n, last))
        except InvalidTag:
            raise StoriesUnavailable("That recovery code does not open this story copy, or "
                                     "the file is damaged.") from None
        self._buf += data
        self._n += 1
        self._done = last

    def read(self, n: int) -> bytes:
        while len(self._buf) < n:
            self._more()
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out


def _write_stories(dest: Path, code: str, root: Path) -> dict:
    """The locked copy of the desk at `dest`. {"files", "bytes", "unreadable"}."""
    _require_crypto()
    files = _story_files(root)
    need = 0
    for path, _rel in files:
        try:
            need += path.stat().st_size
        except OSError:
            pass
    free = shutil.disk_usage(dest.parent).free
    if need * 1.01 + 64 * 1024 * 1024 > free:
        raise StoriesUnavailable(f"the story folder is {_size_words(need)} and the backup "
                                 f"drive has {_size_words(free)} free")
    salt, prefix = secrets.token_bytes(SALT_LEN), secrets.token_bytes(8)
    head = (STORIES_MAGIC + _HEADER_STRUCT.pack(ARGON_LANES, ARGON_MEMORY_KIB,
                                                ARGON_ITERATIONS) + salt + prefix)
    count, total, unreadable = 0, 0, []
    with dest.open("wb") as fh:
        fh.write(head)
        out = _PieceWriter(fh, _derive_key(salt, code), head, prefix)
        for path, rel in files:
            name = rel.encode("utf-8", "surrogateescape")
            try:
                src = path.open("rb")
            except OSError:
                unreadable.append(rel)
                continue
            with src:
                out.write(len(name).to_bytes(2, "big") + name)
                try:
                    while True:
                        data = src.read(STORIES_CHUNK)
                        if not data:
                            break
                        out.write(len(data).to_bytes(4, "big") + data)
                        total += len(data)
                except OSError:
                    unreadable.append(rel)
                else:
                    count += 1
                out.write((0).to_bytes(4, "big"))
        out.write((0).to_bytes(2, "big"))
        out.close()
        fh.flush()
        try:
            os.fsync(fh.fileno())
        except OSError:
            pass
    return {"files": count, "bytes": total, "unreadable": len(unreadable)}


def _safe_name(name: str) -> Optional[list]:
    """The parts of a name from inside a copy, or None if it could land elsewhere."""
    parts = name.split("/")
    if any(p in ("", ".", "..") or "\\" in p or ":" in p or "\x00" in p for p in parts):
        return None
    return parts


def _unpack_stories(copy: Path, code: str, dest: Path) -> int:
    """Every file in `copy`, into the empty folder `dest`. Returns how many."""
    count = 0
    with copy.open("rb") as fh:
        source = _PieceReader(fh, code)
        while True:
            size = int.from_bytes(source.read(2), "big")
            if not size:
                return count
            parts = _safe_name(source.read(size).decode("utf-8", "surrogateescape"))
            if parts is None:
                raise StoriesUnavailable("The story copy names a file outside its own folder, "
                                         "so nothing was unpacked.")
            target = dest.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as out:
                while True:
                    block = int.from_bytes(source.read(4), "big")
                    if not block:
                        break
                    if block > STORIES_CHUNK:
                        raise StoriesUnavailable("The story copy is damaged.")
                    out.write(source.read(block))
            count += 1


def _stories_beside(folder, name: str) -> Path:
    return Path(folder) / (name[:-len(FILE_SUFFIX)] + STORIES_SUFFIX)


def _unlink_backup(folder, name: str) -> bool:
    """One backup file and the story copy beside it."""
    try:
        (Path(folder) / name).unlink()
    except OSError:
        return False
    try:
        _stories_beside(folder, name).unlink()
    except OSError:
        pass
    return True


def _retain_stories(folder, only: Optional[set] = None) -> None:
    """Story copies stay beside the newest STORIES_KEEP backups that have one.
    Only copies this PC made are ever removed; `only` narrows it further."""
    auto = _auto()
    have = [r["name"] for r in list_backups(folder)
            if r["complete"] and _stories_beside(folder, r["name"]).is_file()
            and (only is None or r["name"] in only)
            and (auto is None or auto.made_here(Path(folder) / r["name"]))]
    for name in have[STORIES_KEEP:]:
        try:
            _stories_beside(folder, name).unlink()
        except OSError:
            pass


def _restored_folder() -> Path:
    """A new, empty folder for the unpacked stories: beside the desk's folder, or in
    Documents on a PC with no desk yet. Never inside the backup folder, which may be
    synced to a cloud."""
    root = _story_root()
    base = root.parent if root is not None else Path(os.path.expanduser("~")) / "Documents"
    if not base.is_dir():
        base = Path(os.path.expanduser("~"))
    stem = "Family stories (from backup " + time.strftime("%Y-%m-%d") + ")"
    for n in range(1, 1000):
        dest = base / (stem if n == 1 else f"{stem} {n}")
        try:
            dest.mkdir()
            return dest
        except FileExistsError:
            continue
    raise StoriesUnavailable("There are too many unpacked story folders already.")


def request_restore_stories(body, *, peer=None, local=None,
                            here: Optional[bool] = None) -> tuple:
    """POST /api/backup/restore/stories {"name","code"}. PC only, no card: it only
    makes new files in a new folder, from a backup whose code the owner typed."""
    is_here = bool(here) if here is not None else _from_this_pc(peer, local)
    if not is_here:
        return 403, {"ok": False, "error": RESTORE_PC_ONLY, "pc_only": True}
    if not isinstance(body, dict) or not isinstance(body.get("name"), str) or \
            not isinstance(body.get("code"), str):
        return 400, {"ok": False, "error": 'need {"name": "<backup file>", "code": '
                                           '"<recovery code>"}'}
    st = _load_settings()
    if not st["folder"]:
        return 409, {"ok": False, "error": NO_FOLDER}
    name = body["name"]
    if ".." in name or "/" in name or "\\" in name or _stamp_of(name) is None:
        return 404, {"ok": False, "error": "That backup file could not be found."}
    copy = _stories_beside(st["folder"], name)
    if not copy.is_file():
        return 404, {"ok": False, "error": "There is no story copy beside that backup. Only "
                                           f"the newest {STORIES_KEEP} backups keep one."}
    dest = None
    code = body["code"]
    try:
        auto = _auto()
        main = Path(st["folder"]) / name
        if auto is not None and auto.is_one_code_file(main):
            zip_bytes = decrypt_blob(main.read_bytes(), code)
            with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
                code = zf.read(STORIES_CODE_MEMBER).decode("ascii")
        dest = _restored_folder()
        count = _unpack_stories(copy, code, dest)
    except (StoriesUnavailable, BackupUnavailable, WrongCode, OSError, ValueError,
            KeyError, zipfile.BadZipFile) as exc:
        if dest is not None:
            shutil.rmtree(dest, ignore_errors=True)    # only the folder made just now
        words = (str(exc) if isinstance(exc, (StoriesUnavailable, BackupUnavailable,
                                              WrongCode))
                 else f"The stories could not be unpacked ({type(exc).__name__}).")
        return 400, {"ok": False, "error": words}
    _audit("backup.stories.unpacked", {"files": count})
    return 200, {"ok": True, "files": count, "folder": str(dest),
                 "message": f"Unpacked {count} file{'' if count == 1 else 's'} into {dest}. "
                            "Nothing that was already there was changed."}


def stories_on() -> bool:
    return _load_settings().get("stories") is True


def set_stories(on: bool) -> None:
    """The raw writer. Turning it on goes through a card (the route below, or the
    settings registry's in chat)."""
    st = _load_settings()
    st["stories"] = bool(on)
    _save_settings(st)


def stories_view() -> dict:
    """What the PC's Backups panel shows: the switch, and how big a copy would be."""
    size = story_size()
    folder = _load_settings()["folder"]
    newest = None
    if folder:
        newest = next((r["name"] for r in list_backups(folder)
                       if r["complete"] and _stories_beside(folder, r["name"]).is_file()), None)
    with _S_LOCK:
        waiting = bool(_S_STATE["pending"])
    return {"on": stories_on(), "waiting": waiting, "keep": STORIES_KEEP,
            "desk": size is not None, "files": size[0] if size else 0,
            "bytes": size[1] if size else 0,
            "words": _size_words(size[1]) if size else "",
            "newest_with_copy": newest}


_S_LOCK = threading.Lock()
_S_STATE: dict = {"pending": {}}


def stories_card() -> str:
    size = story_size()
    how_big = (f"{size[0]} files, {_size_words(size[1])}" if size
               else "no Story desk folder yet")
    return "\n".join([
        "Also back up your Story desk folder?",
        "",
        f"Now: {how_big}.",
        "",
        "Each backup gets a second locked file beside it, with your family's recordings, "
        "pages and photos, opened by the same recovery code. It is kept for the newest "
        f"{STORIES_KEEP} backups.",
        "",
        "It is also copied to the extra places you turned on (cloud folder, USB stick, "
        "second PC).",
        "",
        "If the backup folder is synced by NordLocker, OneDrive or a similar program, "
        "that program uploads the locked file too.",
        "",
        "If you say no: nothing changes.",
    ])


def _decide_stories(pid: str, gate: Callable, tier_of: Callable) -> None:
    text = stories_card()
    detail = {"text": text, "what": "also back up the Story desk folder",
              "setting": "back up story folders", "to": "on", "leaves_this_pc": False}
    try:
        v = gate(CARD_ACTION, detail, text)
        if _person_said_yes(v) and tier_of(CARD_ACTION) == "ask":
            with _S_LOCK:
                if _S_STATE["pending"].get("id") == pid:
                    set_stories(True)
                    auto = _auto()
                    if auto is not None and auto.readable():
                        # This card says the extra places get the copy too.
                        auto.cover_stories(auto.places())
                    _audit("backup.stories.on", {})
    finally:
        with _S_LOCK:
            if _S_STATE["pending"].get("id") == pid:
                _S_STATE["pending"].clear()


def request_set_stories(body, *, peer=None, local=None, here: Optional[bool] = None,
                        gate: Optional[Callable] = None, tier_of: Optional[Callable] = None,
                        spawn: Optional[Callable] = None) -> tuple:
    """POST /api/backup/stories {"on": true|false}. PC only. Off is instant and
    withdraws a waiting card; on is ONE approval card."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    is_here = bool(here) if here is not None else _from_this_pc(peer, local)
    if not is_here:
        return 403, {"ok": False, "error": PC_ONLY, "pc_only": True}
    if not isinstance(body, dict) or not isinstance(body.get("on"), bool):
        return 400, {"ok": False, "error": 'need {"on": true|false}'}
    if not body["on"]:
        with _S_LOCK:
            _S_STATE["pending"].clear()
            set_stories(False)
        return 200, {"ok": True, "on": False,
                     "message": "Story folders are no longer backed up. Copies already made "
                                "stay where they are."}
    if stories_on():
        return 200, {"ok": True, "on": True, "message": "Story folders are already backed up."}
    if tier_of(CARD_ACTION) != "ask":
        return 503, {"ok": False, "error": f"{CARD_ACTION} must be 'ask' in "
                                           "jarvis-framework.toml to turn this on."}
    with _S_LOCK:
        if _S_STATE["pending"]:
            return 409, {"ok": False, "error": "A card for this is already waiting."}
        pid = uuid.uuid4().hex
        _S_STATE["pending"].update(id=pid)
    try:
        spawn(lambda: _decide_stories(pid, gate, tier_of))
    except Exception:
        with _S_LOCK:
            _S_STATE["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True,
                 "message": "Waiting for your approval. Nothing changes unless you approve "
                            "the card."}


#: The story copy's own random code, kept INSIDE the locked main archive when
#: one recovery code is set up (the PC cannot use the owner's code to lock it).
STORIES_CODE_MEMBER = "secrets/stories-code.txt"

#: One write at a time: two at once could pick the same file name.
_W_LOCK = threading.RLock()


def backup_now(folder, *, code: Optional[str] = None, stories: Optional[bool] = None,
               leave_stories: str = "", one_code: Optional[bool] = None,
               prebuilt: Optional[tuple] = None) -> dict:
    """`_backup_now`, one at a time."""
    with _W_LOCK:
        return _backup_now(folder, code=code, stories=stories, leave_stories=leave_stories,
                           one_code=one_code, prebuilt=prebuilt)


def _backup_now(folder, *, code: Optional[str] = None, stories: Optional[bool] = None,
               leave_stories: str = "", one_code: Optional[bool] = None,
               prebuilt: Optional[tuple] = None) -> dict:
    """Makes one encrypted backup file in `folder`. `code` lets a caller
    (the restore flow's safety backup) supply its own fresh code; a plain
    "Back up now" leaves it None and gets one made here. Returns
    {"name", "at", "counts", "recovery_code"} - the code is in the return
    value ONLY, never written anywhere by this function. `leave_stories` is a
    reason not to copy the story folder this time, said in the result.

    With one recovery code set up (`one_code`, by default whenever there is
    one) the file is locked for that code instead and `recovery_code` is "".
    A caller that passes `code` wants its own code. `prebuilt` is an archive
    already made by `build_archive`."""
    real = check_folder(folder)
    auto = _auto()
    if auto is not None and not auto.readable():
        # Unknown settings mean unknown "keep this one" marks: make and delete nothing.
        raise BackupUnavailable(auto.UNREADABLE)
    if one_code is None:
        one_code = code is None and one_code_ready()
    made_code = code or generate_code()
    wanted = stories_on() if stories is None else stories
    story_tmp, story_note = None, None
    if wanted:
        root = _story_root()
        if leave_stories:
            story_note = {"left_out": leave_stories}
        elif root is None:
            story_note = {"left_out": "there is no Story desk folder to copy"}
        else:
            story_tmp = Path(real) / f".stories.{uuid.uuid4().hex[:8]}.tmp"
            try:
                story_note = _write_stories(story_tmp, made_code, root)
            except (StoriesUnavailable, OSError) as exc:
                story_tmp.unlink(missing_ok=True)
                story_tmp = None
                story_note = {"left_out": str(exc) if isinstance(exc, StoriesUnavailable)
                              else f"it could not be copied ({type(exc).__name__})"}
            except BaseException:
                story_tmp.unlink(missing_ok=True)
                raise
    try:
        zip_bytes, manifest = prebuilt or build_archive()
        if story_note is not None:
            manifest = dict(manifest, stories=story_note)
            zip_bytes = _with_manifest(zip_bytes, manifest)
        if auto is not None:
            # Before any old copy can go (the owner, 2026-12-30).
            auto.watch(manifest)
        if one_code:
            if story_tmp is not None:
                zip_bytes = _with_member(zip_bytes, STORIES_CODE_MEMBER, made_code)
            blob = _auto().lock_bytes(zip_bytes)
        else:
            blob = encrypt_blob(zip_bytes, made_code)
    except BaseException:
        if story_tmp is not None:
            story_tmp.unlink(missing_ok=True)
        raise
    at = time.time()
    base = _file_name(at)
    name, dest, n = base, Path(real) / base, 1
    # Two backups in the same second (e.g. "Back up now" right before a
    # restore's automatic safety backup) must never share a name - that
    # would silently overwrite the first with the second's content.
    while dest.exists():
        n += 1
        name = base[:-len(FILE_SUFFIX)] + f"-{n}" + FILE_SUFFIX
        dest = Path(real) / name
    tmp = Path(real) / f".{name}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        tmp.write_bytes(blob)
        # FLUSHED TO DISK BEFORE THE RENAME (Gemini ruling 8.1, 2026-10-20). The
        # restore's fail-closed check reads this file straight back and refuses
        # to touch live data unless it is whole; a write sitting in the page
        # cache would pass that read and then be lost in a crash between the
        # rename and the restore. The rename itself is the atomic step.
        try:
            with tmp.open("rb+") as fh:
                fh.flush()
                os.fsync(fh.fileno())
        except OSError:
            # The write itself is already done and checked below by the caller;
            # a file system that refuses fsync (some network shares) must not
            # turn a usable backup into a crash here - but the restore's own
            # read-back verification is what decides whether it may proceed.
            pass
        os.replace(tmp, dest)
        if one_code and dest.read_bytes() != blob:
            # Read back and compared: nobody can open it here to check it any
            # other way, and a bad write must never read as a good backup.
            dest.unlink(missing_ok=True)
            raise OSError("the backup did not read back as written")
    except BaseException:
        # A full disk (or a folder that went away) must not leave a half-written
        # hidden file behind in the owner's backup folder.
        try:
            tmp.unlink()
        except OSError:
            pass
        if story_tmp is not None:
            story_tmp.unlink(missing_ok=True)
        raise
    if one_code and auto is not None:
        auto.note_made(at)
    elif auto is not None:
        auto.note_own(name)
    if story_tmp is not None:
        try:
            os.replace(story_tmp, _stories_beside(real, name))
        except OSError as exc:
            story_tmp.unlink(missing_ok=True)
            manifest["stories"] = {"left_out": f"it could not be saved ({type(exc).__name__})"}
        else:
            if auto is None or not auto.held():
                _retain_stories(real)
    if not _still_missing(manifest):
        # A backup with a database left out never pushes out an older one: that
        # older file may hold the only copy of what is missing (2026-12-22),
        # unless the owner has said to let that go (2027-01-01).
        if one_code_ready():
            _auto().retain(real, keep_name=name)
        else:
            _retain(real, keep_name=name)
    return {"name": name, "at": at, "counts": manifest,
            "recovery_code": "" if one_code else made_code,
            "size": dest.stat().st_size}


# ---------------------------------------------------------------------------
#   Setting the folder - the folder-add card, jarvis_documents.py's own shape
# ---------------------------------------------------------------------------

_F_LOCK = threading.Lock()
_F_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}}
_F_SWITCH = threading.Lock()

LAST_WORDS = {
    "set": "Set. Atlas will back up into that folder.",
    "denied": "You said no, so the folder was not changed.",
    "timed_out": "Nobody answered the card in time, so the folder was not changed.",
    "withdrawn": "You changed your mind before the card was answered, so nothing changed.",
    "refused": "The card could not be answered, so the folder was not changed.",
    "failed": "It was approved, but the setting could not be saved, so the folder was not "
              "changed.",
}


def folder_card(path: str) -> str:
    return "\n".join([
        "Back up into this folder?",
        "",
        f"Folder: {path}",
        "",
        "From now on, \"Back up now\" writes one locked file here - your memory, chat "
        "history, settings and notes, encrypted, with a recovery code shown once that "
        "only you will have. Atlas keeps the newest "
        f"{KEEP} backups here and deletes older ones.",
        "",
        "If this folder is synced by NordLocker, OneDrive or a similar program, that "
        "program uploads the file, as it does anything else you put there - the file "
        "itself stays locked either way.",
        "",
        f"A lost recovery code means a useless backup: {LOST_CODE}",
        "",
        "If you did not just do this, say no.",
        "",
        "If you say no: nothing changes.",
    ])


def _folder_finish(pid: str, outcome: str, why: str = "") -> None:
    with _F_LOCK:
        if _F_STATE["pending"].get("id") == pid:
            _F_STATE["pending"].clear()
        _F_STATE["withdrawn"].discard(pid)
        if _F_STATE["latest"].get("id") not in (None, pid):
            return
        _F_STATE["last"].clear()
        _F_STATE["last"].update(outcome=outcome, why=why, at=time.time(),
                                message=LAST_WORDS.get(outcome, ""))
    _audit("backup.folder.card", {"outcome": outcome})


def _person_said_yes(v) -> bool:
    if getattr(v, "allowed", False) is not True:
        return False
    outcome = getattr(v, "outcome", None)
    if outcome is not None:
        return outcome == "approved" and getattr(v, "tier", "ask") == "ask"
    return getattr(v, "tier", None) == "ask"


def _decide_folder(pid: str, path: str, gate: Callable, tier_of: Callable,
                   write: Callable[[str], None]) -> None:
    text = folder_card(path)
    detail = {"text": text, "what": "back up into one more folder",
              "setting": "backup folder", "to": path, "leaves_this_pc": False}
    try:
        v = gate(CARD_ACTION, detail, text)
    except Exception as exc:
        return _folder_finish(pid, "refused", f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    outcome = getattr(v, "outcome", None)
    if vtier != "ask" or tier_of(CARD_ACTION) != "ask":
        return _folder_finish(pid, "refused",
                              f"the gate answered at tier {vtier!r}, which is not a person "
                              f"saying yes")
    if not _person_said_yes(v):
        if outcome in ("denied", "timed_out"):
            return _folder_finish(pid, outcome)
        return _folder_finish(pid, "refused", str(getattr(v, "reason", "refused"))[:200])
    with _F_SWITCH:
        with _F_LOCK:
            withdrawn = pid in _F_STATE["withdrawn"]
        if withdrawn:
            return _folder_finish(pid, "withdrawn")
        try:
            write(path)
        except Exception as exc:
            return _folder_finish(pid, "failed", type(exc).__name__)
    _audit("backup.folder.set", {})
    _folder_finish(pid, "set")


def _set_folder_now(path: str) -> None:
    _save_settings(dict(_load_settings(), folder=path))


def request_set_folder(body, *, peer=None, local=None, here: Optional[bool] = None,
                       gate: Optional[Callable] = None, tier_of: Optional[Callable] = None,
                       spawn: Optional[Callable] = None,
                       write: Optional[Callable[[str], None]] = None) -> tuple:
    """POST /api/backup/folder {"path"}. (code, body). 202 and ONE card."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    write = write or _set_folder_now
    is_here = bool(here) if here is not None else _from_this_pc(peer, local)
    if not is_here:
        return 403, {"ok": False, "error": PC_ONLY, "pc_only": True}
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": 'need {"path": "<a folder on this PC>"}'}
    try:
        real = check_folder(body.get("path"))
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}
    except BackupUnavailable as exc:
        return 503, {"ok": False, "error": str(exc)}
    t = tier_of(CARD_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{CARD_ACTION} is tier {t!r} in jarvis-framework.toml; setting the backup "
            f"folder needs a person to say yes, so it must be 'ask'")}
    with _F_LOCK:
        if _F_STATE["pending"]:
            return 409, {"ok": False, "error": "A card to set the backup folder is already "
                                               "waiting - answer it first."}
        pid = uuid.uuid4().hex
        _F_STATE["pending"].update(id=pid, path=real, since=time.time())
        _F_STATE["latest"]["id"] = pid
    try:
        spawn(lambda: _decide_folder(pid, real, gate, tier_of, write))
    except Exception:
        with _F_LOCK:
            _F_STATE["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True, "message": "Waiting for your approval. Nothing "
                                                          "changes unless you approve the "
                                                          "card."}


# ---------------------------------------------------------------------------
#   "Back up now" - no card
# ---------------------------------------------------------------------------

_B_LOCK = threading.Lock()
_B_STATE: dict = {"last": {}}   # {"name","at","counts","ok","error"} - never the code


def _record_backup_outcome(ok: bool, *, name: str = "", at: float = 0.0, counts=None,
                           error: str = "") -> None:
    with _B_LOCK:
        _B_STATE["last"] = {"ok": ok, "name": name, "at": at or time.time(),
                            "counts": counts or {}, "error": error}


def _name_list(names) -> str:
    """"memory.db" / "memory.db and notes.json" / "a, b and c"."""
    names = [str(n) for n in names]
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def _stories_words(manifest) -> str:
    """One sentence on the story copy, or "" when it is switched off."""
    note = manifest.get("stories") if isinstance(manifest, dict) else None
    if not isinstance(note, dict):
        return ""
    if "left_out" in note:
        return f" Your story folder is NOT backed up: {note['left_out']}."
    n, missed = note.get("files", 0), note.get("unreadable", 0)
    said = (f" Your story folder is copied too ({n} file{'' if n == 1 else 's'}, "
            f"{_size_words(note.get('bytes', 0))}).")
    if missed:
        said += f" {missed} of its files could not be read and are NOT in the copy."
    return said


def manifest_warnings(manifest) -> list:
    """Plain sentences for what an archive does NOT have, or [] when it has
    everything this module meant to put in it.

    ONE list is spoken (data-integrity audit F1 and F4, 2026-10-28):
    `excluded_dbs`, which `build_archive` fills with every database that is on
    this PC and is not in the archive - each entry already carrying its reason
    in brackets ("chat-history.db (encryption key missing or mismatched in
    Windows Credential Manager)", "memory.db (could not be read)").

    The manifest is the one source. `backup_message` below turns these into the
    sentence the apps show, and the desktop panel's preview reads the same
    field for its own sentence, so the two cannot disagree."""
    manifest = manifest if isinstance(manifest, dict) else {}
    excluded = [str(n) for n in (manifest.get("excluded_dbs") or []) if n]
    out = []
    if excluded:
        out.append(f"{_name_list(excluded)} "
                   f"{'is' if len(excluded) == 1 else 'are'} NOT in this backup")
    hurt = [str(n) for n in (manifest.get("damaged_settings") or []) if n]
    if hurt:
        out.append(f"{_name_list(hurt)} {'is' if len(hurt) == 1 else 'are'} damaged and NOT in "
                   "this backup")
    # Add-on files past the size limit (2026-12-15) are named the same way.
    out += [str(n) for n in (manifest.get("excluded_addons") or []) if n]
    return out


def backup_message(manifest, *, one_code: bool = False) -> str:
    """The sentence the owner is shown after a backup, on either app.

    NEVER a bare "Backed up." over an archive something is missing from (the
    same audit): a database left out is named, with its reason, and the count
    is the number that really went in. `request_backup_now`, `request_commit`
    and the fresh backup in "Delete older backups" all answer with this - one
    wording, so the apps cannot drift from the manifest.

    The shape is the audit's own: "Backed up N databases, except chat-history.db
    (...), left out to prevent an unreadable backup."."""
    manifest = manifest if isinstance(manifest, dict) else {}
    excluded = [str(n) for n in (manifest.get("excluded_dbs") or []) if n]
    addons = [str(n) for n in (manifest.get("excluded_addons") or []) if n]
    # Add-on files cut for size (2026-12-15) are said too, never dropped quietly.
    cut = (f" Not carried: {_name_list(addons)}." if addons else "")
    hurt = [str(n) for n in (manifest.get("damaged_settings") or []) if n]
    if hurt:
        cut += (f" NOT in it, because {'it is' if len(hurt) == 1 else 'they are'} damaged: "
                f"{_name_list(hurt)}.")
    cut += _stories_words(manifest)
    if manifest.get("not_inside"):
        cut += " " + not_inside_words(manifest["not_inside"])
    tail = "" if one_code else f" {LOST_CODE}"
    if not excluded:
        return f"Backed up.{cut}{tail}"
    kept = manifest.get("databases")
    n = len(kept) if isinstance(kept, dict) else 0
    return (f"Backed up {n} database{'' if n == 1 else 's'}, except "
            f"{_name_list(excluded)}, left out to prevent an unreadable backup.{cut}"
            f"{tail}")


def _excludes_chat_history(manifest) -> bool:
    """True when the archive itself says its chat history was left out.

    Reads the ONE field `build_archive` writes - an `excluded_dbs` entry whose
    name is `chat-history.db` (data-integrity audit F1, 2026-10-28) - so the
    restore card can say the chats stay as they are instead of leaving the
    owner to find out afterwards."""
    if not isinstance(manifest, dict):
        return False
    for entry in manifest.get("excluded_dbs") or []:
        if str(entry).split(" (", 1)[0].strip() == CHAT_HISTORY_DB:
            return True
    return False


def request_backup_now(body=None, *, peer=None, local=None, here: Optional[bool] = None,
                       run: Optional[Callable[[str], dict]] = None) -> tuple:
    """POST /api/backup/now {}. PC only, no card - the folder was already
    approved. Runs synchronously: a backup is small enough (settings,
    notes, a few SQLite files) that there is nothing to poll for."""
    default = run is None
    run = run or backup_now
    is_here = bool(here) if here is not None else _from_this_pc(peer, local)
    if not is_here:
        return 403, {"ok": False, "error": PC_ONLY, "pc_only": True}
    st = _load_settings()
    if not st["folder"]:
        return 409, {"ok": False, "error": NO_FOLDER}
    if default and one_code_ready():
        # One code: the same road as the daily run, so the status, the copies
        # and "nothing changed" all stay true.
        got = _auto().run("pressed", force=True, copy_now=False)
        if not got["ok"]:
            return 503, {"ok": False, "error": got["message"]}
        return 200, {"ok": True, "name": got["name"], "at": got["at"], "counts": got["counts"],
                     "recovery_code": "", "one_code": True, "message": got["message"]}
    try:
        out = run(st["folder"])
    except (BackupUnavailable, ValueError) as exc:
        _record_backup_outcome(False, error=str(exc))
        return 503, {"ok": False, "error": str(exc)}
    except OSError as exc:
        _record_backup_outcome(False, error=f"could not write the backup ({type(exc).__name__})")
        return 500, {"ok": False, "error": f"could not write the backup file "
                                           f"({type(exc).__name__})"}
    _record_backup_outcome(True, name=out["name"], at=out["at"], counts=out["counts"])
    _audit("backup.made", {"ok": True})
    # The message is built from the manifest, so it names anything the archive
    # does not have (F1/F4, 2026-10-28) instead of a flat "Backed up.".
    return 200, {"ok": True, "name": out["name"], "at": out["at"], "counts": out["counts"],
                "recovery_code": out["recovery_code"],
                "one_code": not out["recovery_code"],
                "message": backup_message(out["counts"],
                                          one_code=not out["recovery_code"])}


def request_list(*, peer=None, local=None, here: Optional[bool] = None) -> tuple:
    """GET /api/backup/list. PC only."""
    is_here = bool(here) if here is not None else _from_this_pc(peer, local)
    if not is_here:
        return 403, {"ok": False, "error": PC_ONLY, "pc_only": True}
    st = _load_settings()
    if not st["folder"]:
        return 200, {"ok": True, "backups": []}
    return 200, {"ok": True, "backups": list_backups(st["folder"])}


# ---------------------------------------------------------------------------
#   The phone's run: ask, then keep the code - the file is written on the ask
#   that comes back (2026-10-13; the routes and the reasoning are at
#   PREPARE_ROUTE, near the top)
# ---------------------------------------------------------------------------

_P_LOCK = threading.Lock()
#: ONE run at a time: {"id", "code", "asker", "at", "expires_at"}. `code` is
#: held here for at most PENDING_TTL_S and is never written to disk, logged or
#: audited - `_audit` refuses to carry one. `asker` is the device identity the
#: minting caller presented ("pc", "shared", or a paired device's id - see
#: `request_commit`'s Q-A guard), and it is used for ONE decision: who may
#: finish this run. It is never written anywhere and never carried by a read.
#: Cleared by a commit, by the next prepare, and by a failed code check on an
#: expired run.
_P_STATE: dict = {"pending": {}}


def _clear_pending() -> None:
    with _P_LOCK:
        _P_STATE["pending"].clear()


def _is_expired(row: dict) -> bool:
    try:
        return float(row.get("expires_at") or 0) <= time.time()
    except (TypeError, ValueError):            # pragma: no cover - we write floats
        return True


def _pending_for_reader() -> Optional[dict]:
    """A waiting run, as a READ may carry it: `{at, expires_at}` or None.

    Both reads that may say a run is waiting ask here - `view(here=True)` on
    the PC and `status_view()` on the phone - so neither can drift into showing
    a run that has already expired, and neither can ever carry the run's `code`,
    its `id` or its `asker` identity: this function builds a NEW dict with those
    two fields and nothing else, rather than handing out a copy of the stored
    row. That last omission is deliberate (2026-10-24, the Q-A guard): the
    identity that decides who may finish a run is server-side state, not
    something a read hands to a phone.

    A read does not clear an expired row (`_clear_pending` from a read would be
    a write); the commit path already drops it when it refuses (`COMMIT_NO_RUN`),
    and a new ask replaces it."""
    with _P_LOCK:
        row = dict(_P_STATE["pending"]) if _P_STATE["pending"] else {}
    if not row or _is_expired(row):
        return None
    return {"at": row.get("at"), "expires_at": row.get("expires_at")}


def request_prepare(body=None, *, peer=None, local=None, here: Optional[bool] = None,
                    device=None) -> tuple:
    """POST /api/backup/prepare {} - the phone asks for a backup.

    Answers 200 with the recovery code, which the caller must show the owner
    and send back to `COMMIT_ROUTE` before ANYTHING is written. This PC only
    is not required (the phone is the point); the folder is, because a code
    minted with nowhere to write is a code the owner would be told to keep for
    nothing.

    `device` is WHO is asking, in the same identity the rest of the backend
    uses (`handler._jarvis_device`, stamped by `jarvis_devices`' token check:
    "pc", "shared", or a paired device's id). It is recorded in the pending run
    and nothing else - `request_commit` compares it there. When it is None
    (no `jarvis_devices` on this PC, or a direct in-process call) the run is
    UNBOUND and the code alone decides who finishes it, exactly as before the
    guard: see `request_commit`'s comment for why that fallback has to stay."""
    st = _load_settings()
    if not st["folder"]:
        return 409, {"ok": False, "error": NO_FOLDER}
    if one_code_ready():
        # One recovery code is set up: the file opens with the code the owner
        # already has, so there is nothing to show and nothing to confirm.
        out = _auto().phone_backup()
        if not out["ok"]:
            return 503, {"ok": False, "error": out["message"]}
        return 200, {"ok": True, "one_code": True, "pending": False, "name": out["name"],
                     "message": out["message"]}
    code = generate_code()
    now = time.time()
    pid = uuid.uuid4().hex
    with _P_LOCK:
        _P_STATE["pending"].clear()          # one run at a time; the older code is dropped
        _P_STATE["pending"].update(id=pid, code=code, asker=device, at=now,
                                   expires_at=now + PENDING_TTL_S)
    return 200, {"ok": True, "pending": True, "id": pid, "recovery_code": code,
                 "at": now, "expires_at": now + PENDING_TTL_S,
                 "folder": _folder_name(st["folder"]), "keep": KEEP,
                 "message": PREPARE_LEAD + " " + LOST_CODE}


def request_commit(body=None, *, peer=None, local=None, here: Optional[bool] = None,
                   device=None, run: Optional[Callable[[str, str], dict]] = None) -> tuple:
    """POST /api/backup/commit {"id","code"} - the owner says the code is kept.

    THREE facts authorise a write, and this function enforces each rather than
    assumes it: the run is LIVE (minted by `prepare`, inside PENDING_TTL_S),
    this caller is ALLOWED to finish it, and the code is the exact one that run
    minted. The run is CLAIMED under `_P_LOCK` before anything is written, so a
    second press - from either app, or the phone and the PC at once - writes
    nothing.

    WHO IS ALLOWED (2026-10-24, Gemini's Q-A asker guard). `prepare` records
    the minting caller's `device` identity; this call is accepted from
      (a) THIS PC - `is_here`, the existing `_from_this_pc` test, which is how
          `finish_phone_backup` types the code in on the PC; or
      (b) THE DEVICE THAT MINTED THE RUN - `device` equal to the recorded
          `asker`, which is the phone's own one-tap finish.
    ANY OTHER paired device holding the code is answered 403
    (`COMMIT_OTHER_DEVICE`), BEFORE the code is compared (so the route is not a
    code oracle for a device that may not use it anyway), writes NOTHING, and
    does not spend the run - the minting phone or the PC can still finish it.

    THE FALLBACK THAT MUST STAY, said plainly: a run whose `asker` was never
    recorded cannot be bound to anybody. That is a run minted when `prepare`
    had no device identity to record - a direct in-process call (every existing
    test fixture, and the honest reason those fixtures do not change), or a
    backend without `jarvis_devices`, where the token wrapper that stamps
    `handler._jarvis_device` never ran. For such a run possession of the live
    code still decides, exactly as it did before this guard. Anything stricter
    would break every legitimate run minted before this guard existed (they are
    15 minutes long) and every fixture that calls `prepare` without a device;
    what makes that safe to keep is that on a real PC `jarvis_devices` IS
    installed, so the run a phone mints carries its id.

    The write itself is still done HERE, by this PC's backend, into this PC's
    folder - a phone has no view of that disk and no way to write to it. The
    code and the caller together are the authorisation. The residual risk - the
    "I saved it" tick is a client-side promise, so a modified phone could write
    a backup whose code nobody kept and push the oldest kept one out - is the
    owner's, accepted on 2026-10-24 (COMMIT_ROUTE's comment; DECISIONS.md).

    A wrong or missing code, and an expired or never-started run, both write
    NOTHING and leave the folder byte-for-byte as it was - the whole point of
    the two calls. The file is made with that same code
    (`backup_now(code=...)`), so the code the owner kept is the code that opens
    what lands. Returns the same shape the PC's own "Back up now" does, plus
    the file's byte size, which is what the phone shows him next to the code."""
    # A run the phone finishes leaves the story folder out: copying recordings
    # can take far longer than the phone waits for an answer.
    run = run or (lambda folder, code: backup_now(
        folder, code=code, leave_stories="" if is_here else STORIES_PHONE))
    # `peer`, `local` and `here` are read for ONE thing now: is this caller
    # this PC? (`is_here` below - the fallback, `finish_phone_backup`.) The
    # body is read only for the code, and the id `prepare` minted is not
    # compared - so the PC's fallback needs nothing from the phone but the code
    # the owner wrote down.
    is_here = bool(here) if here is not None else _from_this_pc(peer, local)
    want = body.get("code") if isinstance(body, dict) else None
    # Cleaned the way the owner would type it (`_clean_code`: uppercased, and
    # hyphens and spaces dropped), because the phone shows him the code in four
    # groups of five and may hand it back with or without the hyphens. Both
    # sides are cleaned, so either shape matches - and a code that is not this
    # run's still matches nothing.
    want = _clean_code(want)
    with _P_LOCK:
        row = dict(_P_STATE["pending"]) if _P_STATE["pending"] else {}
        if not row or _is_expired(row):
            _P_STATE["pending"].clear()
            return 409, {"ok": False, "error": COMMIT_NO_RUN}
        # THE ASKER GUARD (Gemini Q-A, 2026-10-24). A run minted with a device
        # identity may be finished ONLY by that device or by this PC. Checked
        # before the code so a device that may not finish the run learns
        # nothing from the route about whether a guess was right, and the run
        # is left untouched for its real finisher.
        asker = row.get("asker")
        refused_here = bool(asker) and not is_here and device != asker
        if not refused_here and (not want or want != _clean_code(row["code"])):
            # The run stays open, so a mistyped code can be corrected. Nothing
            # is written either way - that is the guarantee, not the message.
            return 400, {"ok": False, "error": COMMIT_WRONG_CODE}
        if not refused_here:
            # CLAIMED, under the lock, BEFORE anything is written (2026-10-24).
            # The write below runs outside this lock, so clearing the run only at
            # the end let two windows both pass the checks above and both write a
            # file with the same code - and the second one's `_retain` could then
            # push an older backup out of the five kept. Popping the run here
            # means the second caller finds none and is refused `COMMIT_NO_RUN`,
            # which is what a press after a success already gets. Every failure
            # path below clears the run again, which is now a no-op: the
            # invariant stays "no successful or failed commit leaves a live run
            # behind".
            _P_STATE["pending"].clear()
    if refused_here:
        # Audited WITHOUT the code and WITHOUT the asker id: a refusal has to be
        # visible in a security trail, and neither is that trail's business.
        _audit("backup.commit_refused", {"ok": False, "why": "other_device"})
        return 403, {"ok": False, "error": COMMIT_OTHER_DEVICE, "other_device": True}
    st = _load_settings()
    if not st["folder"]:
        # Q-F detail 2 (2026-10-24 hardening): the run was CLAIMED above and the
        # write cannot happen, so record the failed attempt with the module's
        # own outcome record - the same honesty the OSError and refusal paths
        # below keep. It used to return here having recorded nothing, so the
        # phone's `last_attempt` could still show the PREVIOUS run's success.
        # The response shape and status are unchanged (409 + NO_FOLDER).
        _record_backup_outcome(False, error=NO_FOLDER)
        _clear_pending()
        return 409, {"ok": False, "error": NO_FOLDER}
    try:
        out = run(st["folder"], row["code"])
    except (BackupUnavailable, ValueError) as exc:
        _record_backup_outcome(False, error=str(exc))
        _clear_pending()
        return 503, {"ok": False, "error": str(exc)}
    except OSError as exc:
        _record_backup_outcome(False, error=f"could not write the backup ({type(exc).__name__})")
        _clear_pending()
        return 500, {"ok": False, "error": f"could not write the backup file "
                                           f"({type(exc).__name__})"}
    size = out.get("size")
    if size is None:
        try:
            size = (Path(st["folder"]) / out["name"]).stat().st_size
        except OSError:                        # pragma: no cover - a write we just made
            size = 0
    _record_backup_outcome(True, name=out["name"], at=out["at"], counts=out["counts"])
    _audit("backup.made", {"ok": True, "from": "commit"})
    _clear_pending()
    return 200, {"ok": True, "name": out["name"], "at": out["at"], "counts": out["counts"],
                 "size": size, "folder": _folder_name(st["folder"]), "keep": KEEP,
                 "recovery_code": out["recovery_code"],
                 "message": backup_message(out["counts"])}


# ---------------------------------------------------------------------------
#   "Delete older backups now" - offered after an "Erase the words"
# ---------------------------------------------------------------------------
# The owner's choice (2026-09-30 audit): erased words can still be readable in
# a backup made before the erase, until it ages out. After an Erase the apps
# offer a button that makes ONE fresh backup (so the newest one is from after
# the erase) and deletes every other backup file. It is a real deletion, so it
# asks: ONE card (change_own_config, the folder card's own action), this PC
# only, listing exactly how many files go. The fresh backup's recovery code is
# shown once, like any other.

_D_LOCK = threading.Lock()
_D_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}}
_D_SWITCH = threading.Lock()
DELETE_ROUTE = "/api/backup/delete-older"

DELETE_LAST_WORDS = {
    "deleted": "Done. Atlas made one fresh backup and deleted the older ones. Write down the "
               "new backup's recovery code now - it is shown once.",
    "denied": "You said no, so no backup was deleted.",
    "timed_out": "Nobody answered the card in time, so no backup was deleted.",
    "withdrawn": "You changed your mind before the card was answered, so nothing changed.",
    "refused": "The card could not be answered, so no backup was deleted.",
    "failed": "It was approved, but the fresh backup could not be made, so NO backup was "
              "deleted.",
}


KEPT_OLDER_WORDS = (
    "Your older backups were NOT deleted. The fresh backup is missing something, so an "
    "older one may be the only copy of it. Write down the new backup's recovery code now "
    "- it is shown once.")


def delete_older_card(names: list, *, one_code: bool = False) -> str:
    tail = ("The fresh backup opens with your recovery code. Copies Atlas made in your extra "
            "places are deleted too; backups you marked to keep are not."
            if one_code else
            "The fresh backup gets a NEW recovery code, shown once; the old codes then open "
            "nothing.")
    return "\n".join([
        "Delete your older backups?",
        "",
        f"Atlas will make one fresh, locked backup now, then delete {len(names)} older "
        f"backup file{'s' if len(names) != 1 else ''} from your backup folder.",
        "",
        "Why: words you erased can still be readable in a backup made before you erased "
        "them. The fresh one is made after, so it does not have them.",
        "",
        "This cannot be undone: a deleted backup is gone, and so is anything only it held. "
        + tail,
        "",
        "If you did not just do this, say no.",
        "",
        "If you say no: nothing changes.",
    ])


def _delete_finish(pid: str, outcome: str, why: str = "", *, fresh=None, deleted: int = 0,
                   message: str = "") -> None:
    with _D_LOCK:
        if _D_STATE["pending"].get("id") == pid:
            _D_STATE["pending"].clear()
        _D_STATE["withdrawn"].discard(pid)
        if _D_STATE["latest"].get("id") not in (None, pid):
            return
        _D_STATE["last"].clear()
        _D_STATE["last"].update(outcome=outcome, why=why, at=time.time(), deleted=deleted,
                                message=message or DELETE_LAST_WORDS.get(outcome, ""),
                                fresh_backup=fresh)
    _audit("backup.delete_older.card", {"outcome": outcome, "deleted": deleted})


def take_delete_older_result() -> Optional[dict]:
    """The last "Delete older backups" outcome, the fresh backup's one-time
    recovery code included - read ONCE, like `take_restore_result`."""
    with _D_LOCK:
        last = dict(_D_STATE["last"])
        if last:
            fresh = last.get("fresh_backup")
            if isinstance(fresh, dict) and "recovery_code" in fresh:
                _D_STATE["last"]["fresh_backup"] = {k: v for k, v in fresh.items()
                                                    if k != "recovery_code"}
    return last or None


def _delete_older_now(folder: str) -> dict:
    """One fresh backup, then every other backup file in the folder deleted
    (only ones shaped like ours). If the fresh one cannot be made, nothing is
    deleted. {"fresh": backup_now's answer, "deleted": n}."""
    fresh = backup_now(folder)
    deleted = 0
    counts = fresh.get("counts") or {}
    if (_still_missing(counts) or "left_out" in (counts.get("stories") or {})
            or (_auto() is not None and _auto().held())):
        # The fresh one is not whole, so an older file may be the only copy of
        # what it lacks. Deleting cannot be undone; the owner is told instead.
        return {"fresh": fresh, "deleted": 0, "kept_older": True}
    kept = set(_auto().kept_names()) if _auto() is not None else set()
    for row in list_backups(folder):
        if row["name"] == fresh["name"] or row["name"] in kept:
            continue
        deleted += _unlink_backup(folder, row["name"])
    away = _auto().purge_places(fresh["name"]) if one_code_ready() else []
    return {"fresh": fresh, "deleted": deleted, "away": away}


def _decide_delete(pid: str, names: list, folder: str, gate: Callable, tier_of: Callable,
                   do: Callable[[str], dict]) -> None:
    text = delete_older_card(names, one_code=one_code_ready())
    detail = {"text": text, "what": f"delete {len(names)} older backup file(s) after making "
                                    "a fresh one", "setting": "older backups", "to": folder,
              "leaves_this_pc": False}
    try:
        v = gate(CARD_ACTION, detail, text)
    except Exception as exc:
        return _delete_finish(pid, "refused", f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    outcome = getattr(v, "outcome", None)
    if vtier != "ask" or tier_of(CARD_ACTION) != "ask":
        return _delete_finish(pid, "refused", f"the gate answered at tier {vtier!r}, which is "
                                              f"not a person saying yes")
    if not _person_said_yes(v):
        if outcome in ("denied", "timed_out"):
            return _delete_finish(pid, outcome)
        return _delete_finish(pid, "refused", str(getattr(v, "reason", "refused"))[:200])
    with _D_SWITCH:
        with _D_LOCK:
            withdrawn = pid in _D_STATE["withdrawn"]
        if withdrawn:
            return _delete_finish(pid, "withdrawn")
        try:
            done = do(folder)
        except Exception as exc:
            return _delete_finish(pid, "failed", type(exc).__name__)
    fresh = done["fresh"]
    _record_backup_outcome(True, name=fresh["name"], at=fresh["at"], counts=fresh["counts"])
    _audit("backup.older_deleted", {"deleted": done["deleted"]})
    # The fresh backup gets the same honesty as any other (F1/F4, 2026-10-28):
    # if a database was left out of it, this "done" sentence says so rather
    # than leaving the owner with a backup they believe is complete.
    warns = manifest_warnings(fresh.get("counts"))
    if not fresh.get("recovery_code"):
        message = ("Your older backups were NOT deleted. The fresh backup is missing something, "
                   "so an older one may be the only copy of it." if done.get("kept_older") else
                   "Done. Atlas made one fresh backup and deleted the older ones.")
    else:
        message = KEPT_OLDER_WORDS if done.get("kept_older") else DELETE_LAST_WORDS["deleted"]
    if done.get("away"):
        message += (f" Not reachable right now: {_name_list(done['away'])}. Atlas deletes the "
                    "older copies there when it can.")
    if warns:
        message = message + " WARNING: " + "; and ".join(warns) + "."
    _delete_finish(pid, "deleted", deleted=done["deleted"],
                   fresh={"name": fresh["name"], "at": fresh["at"],
                          "recovery_code": fresh["recovery_code"]},
                   message=message)


def request_delete_older(body=None, *, peer=None, local=None, here: Optional[bool] = None,
                         gate: Optional[Callable] = None, tier_of: Optional[Callable] = None,
                         spawn: Optional[Callable] = None,
                         do: Optional[Callable[[str], dict]] = None) -> tuple:
    """POST /api/backup/delete-older {}. PC only. 202 and ONE card (the same
    `change_own_config` action the folder card uses). 409 when there is nothing
    older to delete."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    do = do or _delete_older_now
    is_here = bool(here) if here is not None else _from_this_pc(peer, local)
    if not is_here:
        return 403, {"ok": False, "error": PC_ONLY, "pc_only": True}
    st = _load_settings()
    if not st["folder"]:
        return 409, {"ok": False, "error": NO_FOLDER}
    if _auto() is not None and _auto().held():
        return 409, {"ok": False, "error": _auto().key_lost_words() or
                                           "Some of your data is much smaller than before, so "
                                           "the older backups may be the only good ones. "
                                           "Deal with that warning first."}
    kept = set(_auto().kept_names()) if _auto() is not None else set()
    names = [r["name"] for r in list_backups(st["folder"]) if r["name"] not in kept]
    if not names:
        return 409, {"ok": False, "error": "There are no backups in the folder to delete."}
    t = tier_of(CARD_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{CARD_ACTION} is tier {t!r} in jarvis-framework.toml; deleting backups needs a "
            f"person to say yes, so it must be 'ask'")}
    with _D_LOCK:
        if _D_STATE["pending"]:
            return 409, {"ok": False, "error": "A card to delete older backups is already "
                                               "waiting - answer it first."}
        pid = uuid.uuid4().hex
        _D_STATE["pending"].update(id=pid, since=time.time())
        _D_STATE["latest"]["id"] = pid
    try:
        spawn(lambda: _decide_delete(pid, names, st["folder"], gate, tier_of, do))
    except Exception:
        with _D_LOCK:
            _D_STATE["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True, "count": len(names),
                 "message": "Waiting for your approval. Nothing is deleted unless you approve "
                            "the card."}


# ---------------------------------------------------------------------------
#   Restore preview - counts and a date only, never content
# ---------------------------------------------------------------------------


def _read_manifest(zip_bytes: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        try:
            return json.loads(zf.read("manifest.json"))
        except (KeyError, ValueError):
            return {}


def preview_restore(body, *, peer=None, local=None, here: Optional[bool] = None) -> tuple:
    """POST /api/backup/restore/preview {"name","code"}. PC only. Decrypts
    to read manifest.json ONLY - counts and the backup's own date - never
    any other file inside. Nothing is changed."""
    is_here = bool(here) if here is not None else _from_this_pc(peer, local)
    if not is_here:
        return 403, {"ok": False, "error": RESTORE_PC_ONLY, "pc_only": True}
    if not isinstance(body, dict) or not isinstance(body.get("name"), str) or \
            not isinstance(body.get("code"), str):
        return 400, {"ok": False, "error": 'need {"name": "<backup file>", "code": '
                                           '"<recovery code>"}'}
    st = _load_settings()
    if not st["folder"]:
        return 409, {"ok": False, "error": NO_FOLDER}
    path = Path(st["folder"]) / body["name"]
    if ".." in body["name"] or "/" in body["name"] or "\\" in body["name"] or not path.is_file():
        return 404, {"ok": False, "error": "That backup file could not be found."}
    try:
        blob = path.read_bytes()
        zip_bytes = decrypt_blob(blob, body["code"])
        manifest = _read_manifest(zip_bytes)
    except WrongCode as exc:
        return 400, {"ok": False, "error": str(exc), "wrong_code": True}
    except (OSError, zipfile.BadZipFile, BackupUnavailable) as exc:
        return 500, {"ok": False, "error": f"that backup could not be read ({type(exc).__name__})"}
    return 200, {"ok": True, "name": body["name"], "created_at": manifest.get("created_at"),
                "counts": manifest, "not_inside": manifest_not_inside(manifest),
                "erase_limit": ERASE_LIMIT}


# ---------------------------------------------------------------------------
#   Restore - one card, always Windows Hello, always this PC
# ---------------------------------------------------------------------------

_R_LOCK = threading.Lock()
_R_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}}
_R_SWITCH = threading.Lock()

RESTORE_LAST_WORDS = {
    # The tray has no "Restart" row, and closing a window only hides it
    # (setup/recovery audit, 2026-09-27): these are the real steps. The
    # safety backup's code is shown once, in this same panel, and lives only
    # in this process's memory - so it comes before the restart.
    "restored": "Restored. First write down the safety backup's recovery code (\"Your data "
               "just before the restore\", in Settings, Backups). Then restart Atlas so every part of it uses the restored data - "
               "some of it was already open while the files underneath it changed: tray "
               "icon, Stop the backend, then Start the backend (or, if you started Atlas "
               "yourself in PowerShell, close that window and start it again).",
    "denied": "You said no, so nothing was restored.",
    "timed_out": "Nobody answered the card in time, so nothing was restored.",
    "withdrawn": "You changed your mind before the card was answered, so nothing was "
                "restored.",
    # WHAT THE OWNER READS WHEN A RESTORE IS REFUSED (2026-10-10). It used to
    # be "The card could not be answered, so nothing was restored." - true and
    # useless: it did not say the one thing that helps, which is where a
    # restore can be approved at all. This is the sentence the desktop shows
    # (`last_restore.message`, jarvis-desktop/src/backup-settings.js), so it is
    # plain words with the next step in it. The technical reason for the
    # refusal stays in the record's own `why` (GET /api/backup), for a bug
    # report: it is never what the owner is shown.
    "refused": "Nothing was restored. Restoring has to be done in Atlas on your PC - open "
               "Atlas there, then Settings, Backups, and start the restore again.",
    "failed": "It was approved, but the restore itself failed. Everything it had already "
              "changed was put back, so your data is as it was - the safety backup made just "
              "before it is still there.",
    # "could not be made OR VERIFIED" (audit 2026-10-21, LOW-6): the safety
    # backup may have been written and then failed its on-disk check, which is
    # not the same as never made - the sentence stays plain and true for both.
    "failed_before": "It was approved, but the safety backup could not be made or verified "
                     "first, so nothing was restored and your data was not changed.",
    # A file was open (2027-01-01). Nothing is wrong with the data, so this must
    # not read like an alarm.
    "failed_busy": "Nothing was restored: {files} was in use, so Atlas could not replace "
                   "it. Your data is as it was before. Restart Atlas (tray icon, Stop the "
                   "backend, then Start the backend) and try again. If it happens again, "
                   "restart the PC first.",
    "failed_partial": "It was approved, but the restore failed part-way AND putting things "
                      "back did not fully work, so some of your files may now be the backup's "
                      "and some may be as they were. Do not carry on as normal: your data as "
                      "it was just before the restore is in the safety backup. If this panel "
                      "shows a recovery code for it, write that down first (it is shown once). "
                      "Then restart Atlas (tray icon, Stop the backend, then Start the "
                      "backend) and restore that one to get back to where you were.",
}
#: Added to "restored" when one thing could not be put back.
KEY_WARNING = ("WARNING: the key that opens your restored chat history could not be put back "
               "in Windows Credential Manager, so restored chats may not open. Restore again "
               "after Windows Credential Manager works, or keep the chat-history key from "
               "the PC the backup came from.")
#: Added to "restored" when the archive's own chat-history key does NOT open the
#: chat history in the archive. The key on this PC is deliberately left alone
#: (data-integrity audit F1, 2026-10-28): writing a key that opens nothing over
#: the live one would break the history that is already on this PC.
KEY_REFUSED_WARNING = ("WARNING: the chat-history key inside this backup does not open the "
                       "chat history inside it, so the key on this PC was left exactly as it "
                       "was - the restored chats may not open. Keep the chat-history key from "
                       "the PC that made this backup.")
#: Added to "restored" when the chat history in the archive could not be opened
#: here at all (data-integrity audit F1's restore rule, 2026-10-28): neither the
#: archive's key nor this PC's own key decrypts the staged database's `check`
#: row. The live `chat-history.db` and the live key are then left EXACTLY as
#: they were, and the database is named so nobody wonders what was skipped.
HISTORY_REFUSED_WARNING = ("WARNING: chat-history.db in this backup could not be opened - "
                           "neither the key inside the backup nor the key on this PC opens it - "
                           "so chat-history.db on this PC was left exactly as it was and the "
                           "backup's chat history was NOT restored. Your chats are still the "
                           "ones you had before this restore.")
#: Added to "restored" when the decks or the medical record in the backup could
#: not be opened by any key here (2027-01-01).
STORE_WORDS = {"study.db": "your study decks", "health.db": "your medical record"}
STORE_REFUSED_WARNING = ("WARNING: {what} in this backup could not be opened - neither the key "
                         "inside the backup nor the key on this PC opens it - so what is on "
                         "this PC was left exactly as it was. An older backup may hold the "
                         "right key.")
STORE_KEY_WARNING = ("WARNING: the key that opens {what} could not be put back in Windows "
                     "Credential Manager, so what was restored may not open. Restore again "
                     "once Windows Credential Manager works.")
#: Said in the CARD, before the owner approves, when the archive has no chat
#: history in it (`excluded_dbs` named it when the backup was made). Nothing on
#: this PC is replaced for it - the DB is simply not in the archive.
NO_HISTORY_IN_BACKUP_CARD = ("This backup has no chat history in it (it was left out when the "
                             "backup was made), so your chats stay exactly as they are now.")


def _without_source(zip_bytes: bytes) -> bytes:
    """The same archive with Atlas's own program files taken out."""
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as src, \
            zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
        for info in src.infolist():
            if not info.filename.startswith(SOURCE_PREFIX):
                out.writestr(info, src.read(info.filename))
    return buf.getvalue()


#: The ONLY settings files a restore puts back without the permission tick:
#: the owner's own content and how things look. Everything else in settings/ -
#: switches, approvals, allow-lists, limits, and any file added after this list
#: was written - stays as it is today, and is named to the owner. A new
#: permission file is therefore held back without anyone remembering to add it.
SAFE_SETTINGS = frozenset((
    "animal.json", "answer-buttons.json", "answer-style.json", "antislop.json",
    "appearance.json", "brief-goal-links.json", "chat_fullness.json", "chat_tidy.json",
    "day_counters.json", "face_extras.json", "focus_ledger.json",
    "habit_offers.json", "job_tracker.json", "job_vault.json",
    "learn_mistakes.json", "learned_week.json", "learning-stats.json", "loose_ends.json",
    "manner.json", "muted_notices.json", "my_quotes.json", "notification_styles.json",
    "offers.json", "personality-drafts.json", "promise-offers.json", "routines.json",
    "spending-categories.json", "spending-profiles.json", "story-notes.json",
    "tutor-prefs.json", "view-copies.json", "widgets.json",
    "speed.jsonl", "bench.jsonl", "memory_facts.jsonl", "task-records.jsonl",
))
#: (checkin_list.json holds a switch a card turns on, and jobs.json a queue of
#: recordings a card said yes to, so neither is in the list above.)
#: Add-on folders that give Atlas abilities: skills and plug-ins.
ABILITY_PREFIXES = tuple(ADDON_PREFIX + p for p in (
    "skills/", "skills-off/", "plugins/", "private/skills/", "private/plugins/")
    + tuple(k["id"] + "/" for k in OPTIONAL_KINDS if k.get("asks")))
#: Scheduled kinds that never needed a card, so they may come back running.
_CARDLESS_KINDS = ("alarm", "reminder", "timer", "todo", "goal_checkin",
                   "habit_checkin", "week_review", "review")
#: What inside a database is a saved yes. Cleared in the restored copy. A card
#: said yes once to a repeating job, so it comes back paused; so does anything
#: that runs something. A request still waiting on its card is dropped.
PERMISSION_RESETS = {
    "db/schedule.db": (
        "DELETE FROM jobs WHERE state = 'waiting'",
        "UPDATE jobs SET state = 'paused' WHERE state = 'active' AND rule IS NOT NULL "
        "AND kind NOT IN (%s)" % ", ".join(f"'{k}'" for k in _CARDLESS_KINDS),
        "UPDATE jobs SET state = 'paused' WHERE state = 'active' "
        "AND action IS NOT NULL AND action NOT IN ('', '{}', 'null')",
        "UPDATE jobs SET state = 'paused' WHERE state = 'active' "
        "AND steps IS NOT NULL AND steps NOT IN ('', '[]', 'null')",
        "UPDATE jobs SET approval = NULL",
    ),
    "db/jobs.db": (
        "DELETE FROM job_grants",
        "UPDATE jobs SET state = 'cancelled' "
        "WHERE state IN ('queued', 'running', 'waiting_approval')",
    ),
    "db/projects.db": ("UPDATE projects SET auto_route_cloud = 0",
                       "UPDATE projects SET shareable = 0"),
}


def _plain_member(member: str) -> str:
    """The name as Windows would take it: any case, and with the trailing dots
    and spaces it drops from each part."""
    return "/".join(p.rstrip(" .") for p in member.split("/")).casefold()


#: The only database names a restore puts back without the tick.
_DB_MEMBERS = frozenset(f"db/{n}".casefold() for n in
                        SOURCE_DBS + (MEDICAL_ARCHIVE_DB, TRACKER_ARCHIVE_DB))


def held_without_tick(member: str) -> bool:
    """True for an archive member a restore leaves out unless the owner ticked
    the permission settings."""
    plain = _plain_member(member)
    if plain == "jarvis-framework.toml" or plain.startswith(ABILITY_PREFIXES):
        return True
    if plain.startswith("settings/"):
        return plain[len("settings/"):] not in SAFE_SETTINGS
    if plain.startswith("db/"):
        return plain not in _DB_MEMBERS
    return False


def _without_saved_yes(data: bytes, statements: tuple) -> Optional[bytes]:
    """A database with its saved approvals cleared, or None when that could not
    be done (the caller then leaves today's database alone)."""
    with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX) as tmp:
        path = Path(tmp) / "schedule.db"       # one of the names the cleanup knows
        path.write_bytes(data)
        try:
            conn = sqlite3.connect(str(path), timeout=DB_BUSY_TIMEOUT_S)
            try:
                conn.execute("PRAGMA journal_mode=DELETE")
                for sql in statements:
                    try:
                        conn.execute(sql)
                    except sqlite3.OperationalError as exc:
                        # An older file without that table or column holds no
                        # such approval.
                        if not str(exc).startswith(("no such table", "no such column")):
                            raise
                conn.commit()
            finally:
                conn.close()
        except sqlite3.DatabaseError:
            return None
        return path.read_bytes()


def _without_permissions(zip_bytes: bytes) -> tuple:
    """(the archive without anything that says what Atlas may do, the names of
    what was left out)."""
    buf = io.BytesIO()
    held: list = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as src, \
            zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
        for info in src.infolist():
            name = info.filename
            if held_without_tick(name):
                held.append(name)
                continue
            data = src.read(name)
            plain = _plain_member(name)
            if plain in PERMISSION_RESETS:
                data = _without_saved_yes(data, PERMISSION_RESETS[plain])
                if data is None:
                    held.append(name)
                    continue
            out.writestr(info, data)
    return buf.getvalue(), held


def _held_words(held: list) -> str:
    """Plain names of what was left as it is, for the screen (never the card:
    the gate refuses a card that names a protected file)."""
    if not held:
        return ""
    names = sorted({n.split("/", 1)[1] if n.startswith(("settings/", "db/"))
                    else "/".join(n.split("/")[:3]) if n.startswith(ADDON_PREFIX)
                    else "the main settings file" for n in held})
    more = f", and {len(names) - 15} more" if len(names) > 15 else ""
    return f"Left as they are now: {', '.join(names[:15])}{more}."


#: What a restore changes that nobody would expect, and what it cannot bring.
RESTORE_SIDE_EFFECTS = (
    "Settings, scheduled jobs and reminders also go back to that day, so something you have "
    "switched off since may be on again. Check Settings afterwards.")
RESTORE_NOT_CARRIED = (
    "Voice training, API keys and phone pairing are not in a backup. If your memory was "
    "locked, check that it still is.")
RESTORE_SET_UP_AGAIN = (
    "Set up your recovery code, daily backups and extra places again (Settings, Backups): "
    "they are not in a backup.")


def _after_restore_words() -> str:
    words = f"{RESTORE_SIDE_EFFECTS} {RESTORE_NOT_CARRIED}"
    auto = _auto()
    if auto is None or not auto.ready():
        words += f" {RESTORE_SET_UP_AGAIN}"
    return words


def restore_card(name: str, manifest: dict) -> str:
    when = manifest.get("created_at")
    when_text = time.strftime("%Y-%m-%d %H:%M", time.localtime(when)) if when else "an unknown time"
    # IT MUST NOT NAME A FILE THE GATE PROTECTS. This text is handed to
    # jarvis_gate.check() as the card's `prompt`, and the gate reads that
    # prompt for the names in its own `_PROTECTED` list (jarvis-framework.toml,
    # jarvis_gate.py, jarvis_hud.py, ...) before it raises anything: a prompt
    # that names one is refused at tier "never", and NO CARD IS EVER SHOWN.
    # Measured on the owner's PC, 2026-10-10: this card said "(the .py files
    # beside jarvis_hud.py)" and the audit log reads
    # `gate.refused_protected / restore_backup / <redacted 13 chars>` followed
    # by `backup.restore.card / outcome "refused"` - so a restore could never
    # be approved by anyone, at the PC or anywhere else. The folder is named
    # instead of the file, which is also plainer; test_backup.py keeps it that
    # way by checking this text against the gate's own list.
    return "\n".join([
        "Restore Atlas from this backup?",
        "",
        f"Backup: {name}",
        f"Made: {when_text}",
        "",
        "This REPLACES your memory and chat files, your knowledge and trace stores, review "
        "decks, settings, notes, skills, plug-in folders and private add-ons with that day's "
        "copies. Anything you added or changed in them since is lost - unless it is in the "
        "safety backup Atlas makes first. Only files the backup does not have at all are left "
        "as they are.",
        "",
        *(["You also ticked Atlas's own program files (the .py files in the folder Atlas runs "
           "from): that day's copies go back into it, which undoes any updates applied to the "
           "code since. Run apply-patches.ps1 again afterwards if you want those back."]
          if manifest.get("restore_program") else
          ["Atlas's own program files are not changed."]),
        "",
        *(["You also ticked the old permission settings (what Atlas may do without asking "
           "you): that day's permission settings, skills, plug-ins and saved yeses for "
           "scheduled jobs and project sharing replace today's."]
          if manifest.get("restore_permissions") else
          ["Your permission settings (what Atlas may do without asking you) stay as they are "
           "now. So do your skills, plug-ins and any settings file Atlas is not sure is "
           "harmless. Repeating jobs, and reminders that run something, come back paused: "
           "turn on the ones you want. Unfinished background jobs are cancelled, and "
           "projects lose their saved yes for sharing."]),
        "",
        _after_restore_words(),
        "",
        "Before doing this, Atlas will back up your CURRENT data first, with a fresh "
        "recovery code shown once, so this restore itself can be undone.",
        "",
        # Said BEFORE the owner approves it, when the archive has no chat
        # history in it (data-integrity audit F1's backup rule, 2026-10-28): a
        # restore he believes brings his chats back, and does not, is exactly
        # the claim this change exists to stop.
        manifest_not_inside(manifest),
        *([NO_HISTORY_IN_BACKUP_CARD] if _excludes_chat_history(manifest) else []),
        "",
        # The story copy is a separate file a restore never reads (2026-12-27).
        *(["Your Story desk folder is not changed by this restore. Use \"Get stories back\" "
           "for those files.", ""] if (manifest.get("stories") or {}).get("files") else []),
        ERASE_LIMIT,
        "",
        "If you did not just do this, say no.",
        "",
        "If you say no: nothing changes.",
    ])


def _restored_names(applied) -> dict:
    """The EXACT filenames a restore put back, grouped by the archive's own
    folders (2026-10-20, Gemini ruling 8.1). Empty groups are left out.

    `_apply_restore` builds this; `_restore_finish` puts it in the audit record
    and in `last_restore`, so neither the owner's receipt nor a bug report has
    to guess from "1 database" which database it was."""
    out = {}
    restored = applied.get("restored") if isinstance(applied, dict) else None
    if not isinstance(restored, dict):
        return out
    for group in ("databases", "settings_files", "notes_files", "voice_files",
                  "source_files", "framework_toml", "addon_files", "keys"):
        names = [str(n) for n in (restored.get(group) or []) if n]
        if names:
            out[group] = sorted(names)
    return out


def _without_code(record: dict) -> dict:
    """The record as it may be written to disk: no recovery code anywhere."""
    safe = {k: v for k, v in record.items() if k != "recovery_code"}
    safety = safe.get("safety_backup")
    if isinstance(safety, dict):
        safe["safety_backup"] = {k: v for k, v in safety.items() if k != "recovery_code"}
    safe["recovery_code_hint"] = RECOVERY_CODE_HINT
    return safe


def _persist_restore_result(record: dict) -> bool:
    """Write the last restore's record to `last-restore.json`, WITHOUT the code.

    Returns True when the full record is on disk. Never raises: the restore has
    already happened (or its refusal is already in memory) when this is called,
    and a full disk must not turn a finished restore into an exception the
    card's thread drops. The one-time recovery code is stripped here - it was
    never on disk and this file must not be the first place it is - and a hint
    says where it was shown instead.

    A FAILED WRITE MUST NOT LEAVE THE OLDER RESTORE LOOKING CURRENT (audit
    2026-10-21, M3): the file still holds the PREVIOUS restore's record, which a
    restart would then report as the latest. So on failure this writes a short
    fallback record saying the full one could not be saved (and which outcome
    this run knew), and if even that cannot be written it removes the stale
    file - "no record" is honest, an older restore reported as current is not.
    """
    try:
        _write_json_durable(last_restore_path(), _without_code(record))
        return True
    except Exception:                                          # noqa: BLE001
        _audit("backup.restore.persist_failed", {"why": "could not write last-restore.json"})
    fallback = {"outcome": record.get("outcome") or "unknown",
                "persist_failed": True,
                "at": record.get("at") or time.time(),
                "message": PERSIST_FAILED_WORDS,
                "warning": "", "restored": {},
                "safety_backup": None,
                "recovery_code_hint": RECOVERY_CODE_HINT}
    try:
        _write_json_durable(last_restore_path(), fallback)
        _audit("backup.restore.persist_fallback", {"how": "marker"})
        return False
    except Exception:                                          # noqa: BLE001
        pass
    try:
        last_restore_path().unlink()
        _audit("backup.restore.persist_fallback", {"how": "removed stale"})
    except FileNotFoundError:
        _audit("backup.restore.persist_fallback", {"how": "none"})
    except OSError:
        # Nothing can be written and the old file cannot even be removed: the
        # reader may still see the older record, but the audit line above says
        # so and the in-memory record carries `persist_failed`.
        _audit("backup.restore.persist_fallback", {"how": "failed"})
    return False


def _load_restore_result() -> dict:
    """The persisted last restore, or {} when there is none (or it is damaged).

    Never raises and can never contain a recovery code: the file it reads has
    never had one (`_persist_restore_result` strips it). A file bigger than
    `MAX_RESTORE_RESULT_BYTES` is not one of ours (or is damaged) and is
    ignored instead of being read into memory unbounded."""
    try:
        path = last_restore_path()
        if path.stat().st_size > MAX_RESTORE_RESULT_BYTES:
            return {}
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _restore_finish(pid: str, outcome: str, *, why: str = "", safety=None,
                    message: Optional[str] = None, warning: str = "",
                    applied=None, reason: str = "", partial: bool = False) -> None:
    record = {
        "outcome": outcome, "why": why, "at": time.time(),
        "message": (message if message is not None
                    else RESTORE_LAST_WORDS.get(outcome, "")),
        "safety_backup": safety, "warning": warning,
        # EXACT filenames, not counts (2026-10-20, ruling 8.1): "1 database" is
        # useless both in the owner's receipt and in a bug report. `applied` is
        # `_apply_restore`'s own dict; a failure before any write passes none,
        # and the record then says so by having no `restored` groups at all.
        # A partial failure passes the names it HAD replaced before it stopped
        # (audit 2026-10-21, LOW-2) with `partial` set, so the reader knows the
        # list is "what may now be the backup's", not "everything went in".
        "restored": _restored_names(applied),
    }
    if reason:
        record["reason"] = reason
    if partial:
        record["partial"] = True
    with _R_LOCK:
        if _R_STATE["pending"].get("id") == pid:
            _R_STATE["pending"].clear()
        _R_STATE["withdrawn"].discard(pid)
        if _R_STATE["latest"].get("id") not in (None, pid):
            return
        _R_STATE["last"].clear()
        _R_STATE["last"].update(record)
        # DURABLE, so a restart and any number of polls keep the outcome
        # (ruling 8.1); the record in memory additionally holds the one-time
        # code for exactly one read.
        #
        # THE DISK WRITE IS INSIDE THE LOCK (audit 2026-10-21, LOW-1): a dismiss
        # can then only run BEFORE the new record is visible or AFTER it is on
        # disk - never in the window between, where it would report success and
        # the write would put the record back. A dismiss that runs after this
        # release clears both copies; a dismiss that ran before it saw the old
        # state, which is the truth it acted on.
        persisted = _persist_restore_result(record)
        if not persisted:
            # The full record is not on disk. In memory the outcome is still
            # true, and the flag says the durable copy is the fallback marker
            # (or gone), so a reader never mistakes it for the full receipt.
            _R_STATE["last"]["persist_failed"] = True
    _audit("backup.restore.card", {"outcome": outcome, "reason": reason,
                                   "partial": bool(partial)})


def take_restore_result() -> Optional[dict]:
    """The last restore's outcome, WITH the safety backup's one-time recovery
    code if this process still holds it - the code is readable exactly once.

    Two things changed on 2026-10-20 (Gemini ruling 8.1), and only one of them
    relaxes:
      * the RECORD persists now. It is written to `last-restore.json` and is
        read here (and by both apps through GET /api/backup) until the owner
        dismisses it - a poll can no longer swallow the outcome;
      * the CODE keeps its old rule. The first read here hands it over and
        removes it from memory, and it was NEVER on disk, so a persisted file
        can never open the safety backup. The record says so in
        `recovery_code_hint`."""
    with _R_LOCK:
        last = dict(_R_STATE["last"])
        if last:
            safety = last.get("safety_backup")
            if isinstance(safety, dict) and "recovery_code" in safety:
                _R_STATE["last"]["safety_backup"] = {k: v for k, v in safety.items()
                                                     if k != "recovery_code"}
    if not last:
        last = _load_restore_result()
    return last or None


def restore_result_for_reader(*, here: bool) -> Optional[dict]:
    """What GET /api/backup's `last_restore` shows.

    `here` (this PC): the record, and once only the in-memory recovery code.
    Any other paired device: the persisted summary and NEVER the code - and
    reading it consumes nothing, so a phone poll cannot swallow the recovery
    information the owner still needs. (The technical `why` is left out of the
    phone's copy: it is for a bug report, and it is the one field that can name
    an engine-room cause.)"""
    if here:
        return take_restore_result()
    stored = _load_restore_result()
    if not stored:
        return None
    return {k: v for k, v in stored.items() if k != "why"}


def _code_unread_locked() -> bool:
    """Is the safety backup's one-time recovery code still held, unread?

    Called with `_R_LOCK` held. The code is the only copy anywhere - it was
    never written to disk - so clearing the record before the PC has read it
    would leave the safety backup permanently unopenable (audit 2026-10-21,
    M2)."""
    safety = _R_STATE["last"].get("safety_backup")
    return bool(isinstance(safety, dict) and safety.get("recovery_code"))


def recovery_code_pending() -> bool:
    """True while this process holds a safety-backup code no PC read has shown.

    Both app views carry it, so a dismiss button can say why a device's clear
    was refused; it reveals nothing (the record itself is already visible to a
    paired device)."""
    with _R_LOCK:
        return _code_unread_locked()


def dismiss_restore_result(*, remote: bool = False) -> tuple:
    """Clear the last restore's outcome everywhere.

    Returns `(cleared, refused)`: `cleared` is True when there was something to
    clear and it is gone; `refused` is "" normally, or the plain sentence a
    REMOTE caller is given when the PC has not yet shown this restore's
    one-time recovery code (`DISMISS_CODE_PENDING`). That refusal is the M2
    rule (audit 2026-10-21): the code exists only in this process's memory, so
    a device clearing the notice first would destroy the one way back to the
    safety backup. The PC itself never hits it - the owner is sitting there
    and can read the code in the same panel first.

    The ONLY thing that clears the record (ruling 8.1): a read never does. A
    notice that cannot be removed from disk is not reported as dismissed."""
    with _R_LOCK:
        if remote and _code_unread_locked():
            return False, DISMISS_CODE_PENDING
        had = last_restore_path().is_file() or bool(_R_STATE["last"])
        _R_STATE["last"].clear()
        try:
            last_restore_path().unlink()
        except FileNotFoundError:
            pass
        except OSError:
            _audit("backup.restore.dismiss_failed", {"remote": bool(remote)})
            return False, ""
    return had, ""


def _inside(root: Path, rel: str, *, flat: bool = False) -> Optional[Path]:
    """`root` joined with the archive path `rel`, or None when `rel` could
    land anywhere but inside `root`: a "..", an empty or "." part, a
    leading "/", a backslash, or a drive letter (on Windows, `root /
    "C:/x"` IS "C:/x"). `flat`: one name only, no folder (db/ and
    settings/ hold top-level files only - build_archive never writes
    deeper). Security/privacy audit, 2026-09-27: restore used to join
    whatever name the archive held, so "db/../../x" wrote outside the
    settings folder. build_archive never writes such a name, and a file
    needs its recovery code to open, so this is a second lock, not a
    reported attack."""
    if not rel or "\\" in rel or rel.startswith("/") or ":" in rel:
        return None
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts) or (flat and len(parts) != 1):
        return None
    return root.joinpath(*parts)


class RestoreError(Exception):
    """A restore that stopped. `state`: "unchanged" (nothing had been replaced
    yet, or everything replaced was put back) or "partial" (putting back failed
    too - some files may be the backup's and some the old ones).

    `applied` (audit 2026-10-21, LOW-2): the `_apply_restore` summary of what
    had really been put in place before the failure, so a PARTIAL restore can
    still name the files that may now be the backup's. None when nothing was
    written, or when everything was put back."""

    def __init__(self, message: str, state: str = "unchanged", applied=None, busy=None):
        super().__init__(message)
        self.state = state
        #: The names of files that were in use (2027-01-01), or [].
        self.busy = list(busy or [])
        self.applied = applied


class BackupRestoreRefusedError(ValueError):
    """A restore archive was refused before any live file was touched.

    Raised for an unsafe member (a name that would leave its own folder, a
    symbolic or hard link, an absolute or drive-qualified name, or a name
    outside the folders a backup may carry) and for a staged database that
    fails its SQLite header or its own quick_check/integrity_check. The
    message is plain words; the restore card never proceeds past it."""


#: The 16 bytes every real SQLite database starts with.
SQLITE_MAGIC_HEADER = b"SQLite format 3\x00"

#: The only top-level names a .jbak may carry. The five folders are the ones
#: `build_archive` writes; the two bare files are the framework's settings file
#: and the archive's own manifest.
_ARCHIVE_ALLOWED_EXACT = ("manifest.json", "jarvis-framework.toml")
_ARCHIVE_ALLOWED_PREFIXES = ("db/", "settings/", "notes/", "voice/",
                             SOURCE_PREFIX, "secrets/", ADDON_PREFIX)


def _member_is_link(info: zipfile.ZipInfo) -> bool:
    """True for a ZipInfo whose Unix mode says it is a symbolic link.

    ZIP has no portable link flag; a zip made by a Unix tool puts the mode in
    the high 16 bits of `external_attr` (0o120000 there is a symlink). Atlas's
    own archives never contain one, so a member that carries it is a crafted or
    foreign archive and is refused before anything is read."""
    try:
        mode = int(getattr(info, "external_attr", 0)) >> 16
    except (TypeError, ValueError):
        return False
    return stat.S_ISLNK(mode)


def validate_archive_member_path(
    member_name: str,
    *,
    is_symlink: bool = False,
    is_hardlink: bool = False,
) -> str:
    """The safe archive-relative name, or raise `BackupRestoreRefusedError`.

    One place for the archive-reader's path rules so they cannot drift: no
    link, no empty or NUL name, no absolute path, no drive letter or colon, no
    `.`/empty-segment trick, no `..` in any position, and nothing outside the
    six folders a backup carries. `is_hardlink` is here for a caller that knows
    a link's kind from another format; ZIP is always asked about symlinks.
    """
    if is_symlink or is_hardlink:
        raise BackupRestoreRefusedError(
            f"the backup contains a link ({member_name}); nothing on this PC was changed")
    if not isinstance(member_name, str) or not member_name or "\x00" in member_name:
        raise BackupRestoreRefusedError(
            "the backup contains a file with an empty or invalid name; "
            "nothing on this PC was changed")
    normalized = member_name.replace("\\", "/").strip()
    if normalized.startswith("/") or ":" in normalized:
        raise BackupRestoreRefusedError(
            f"the backup contains an absolute path ({member_name}); "
            "nothing on this PC was changed")
    parts = [p for p in normalized.split("/") if p and p != "."]
    if not parts or any(p == ".." for p in parts):
        raise BackupRestoreRefusedError(
            f"the backup contains a path that could escape its folder ({member_name}); "
            "nothing on this PC was changed")
    clean = "/".join(parts)
    if not (clean in _ARCHIVE_ALLOWED_EXACT
            or any(clean.startswith(prefix) for prefix in _ARCHIVE_ALLOWED_PREFIXES)):
        raise BackupRestoreRefusedError(
            f"the backup contains a file outside the backed-up folders ({clean}); "
            "nothing on this PC was changed")
    return clean


def _voice_file_usable(data) -> bool:
    """True only when THIS PC can actually open a voice file from an archive.

    The voice profile is sealed with a Windows Credential Manager key created on
    the PC that enrolled it; after a bare-metal restore that key is gone. A
    restore must not write such a file and count it as restored - the owner
    would believe their voice is back when it is dead. So each `voice/` member
    of an OLDER archive is opened in RAM here first (no write, no plaintext on
    disk); only an openable one is staged. Anything else is skipped and the
    restore says re-enrolment is needed. Never raises: an unreadable file is
    simply not usable."""
    try:
        doc = json.loads(data.decode("utf-8") if isinstance(data, (bytes, bytearray))
                         else str(data))
    except Exception:
        return False
    try:
        import jarvis_voice
        if jarvis_voice.is_sealed_doc(doc):
            jarvis_voice.unseal_envelope(doc, what="the backup's voice file")
            return True
    except Exception:
        return False
    # A plain JSON voice file is not one this module writes; the sealed form is
    # the only production shape. Fail closed rather than restore an unsealed
    # print to disk (the #600 invariant).
    return False


def verify_staged_sqlite_db(db_path) -> tuple:
    """(True, "ok") or (False, plain why) for a staged database file.

    Read-only: the 16-byte header, then SQLite's own `quick_check` and
    `integrity_check`. The archive carries SQLite snapshots, so a live `-wal`
    holding rows never reaches here. Any failure is the plain reason the
    restore is refused, and the live file is never touched."""
    path = Path(db_path)
    try:
        if not path.is_file():
            return False, f"the backup's database {path.name} is missing after unpacking"
        size = path.stat().st_size
        if size < 100:
            return False, f"the backup's database {path.name} is cut short ({size} bytes)"
        with path.open("rb") as fh:
            header = fh.read(16)
        if header != SQLITE_MAGIC_HEADER:
            return False, f"the backup's database {path.name} is not a SQLite database"
        conn = None
        try:
            conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True,
                                   timeout=10.0)
            quick = conn.execute("PRAGMA quick_check;").fetchall()
            if quick != [("ok",)]:
                return False, (f"the backup's database {path.name} did not pass its "
                               f"quick check")
            integ = conn.execute("PRAGMA integrity_check;").fetchall()
            if integ != [("ok",)]:
                return False, (f"the backup's database {path.name} did not pass its "
                               f"full integrity check")
        finally:
            if conn is not None:
                conn.close()
    except BackupRestoreRefusedError:
        raise
    except Exception as exc:
        return False, (f"the backup's database {path.name} could not be checked "
                       f"({type(exc).__name__})")
    return True, "ok"


def _apply_restore(zip_bytes: bytes) -> dict:
    """Writes the archive's files back. Only adds and overwrites: a file that
    is present now but absent from the backup is left alone. Returns a short
    summary for the audit log (counts only). A name that would land outside
    its own folder is skipped and counted (`_inside`).

    All-or-nothing, as far as a plain file system allows (2026-09-30 audit):
      1. every file is read from the archive and written beside its place as a
         hidden temp file first - a bad or full disk fails here, before
         anything real is touched;
      2. each real file is copied aside, then replaced in one step
         (os.replace); a database's leftover -wal/-shm files (which belong to
         the OLD database and would corrupt the restored one) are moved aside
         too;
      3. on ANY failure everything already replaced is put back and every temp
         file removed (RestoreError.state says whether that worked).
    Nothing here can pause the programs that have these files open: the
    backend has no hook for that, so a restore should be followed by a restart
    (the restore message says so)."""
    conf = _config_dir()
    conf.mkdir(parents=True, exist_ok=True)
    applied = {"databases": 0, "settings_files": 0, "notes_files": 0, "voice_files": 0,
               "framework_toml": False, "chat_history_key": False, "study_decks_key": False,
               "medical_key": False, "job_files_key": False, "job_files_key_failed": False,
               "source_files": 0, "addon_files": 0,
               # Backup-Gap 1 (2026-10-23): an OLDER archive may still carry
               # sealed voice files. They are counted here only when they could
               # NOT be opened on this PC, and the note says re-enrol.
               "voice_files_skipped": 0, "voice_needs_re_enrolment": False,
               "voice_note": "",
               "skipped": 0, "chat_history_key_failed": False, "study_decks_key_failed": False,
               "medical_key_failed": False,
               # F1 (2026-10-28): the archive's `chat-history.db` could not be
               # opened by ANY key this restore could use - not the one inside
               # the archive, not the one on this PC - so the live database was
               # left exactly as it was and no key was written.
               "chat_history_refused": False, "chat_history_key_refused": False,
               # The same for the decks and the medical record (2027-01-01).
               "stores_refused": [],
               # The EXACT names behind those counts (2026-10-20, ruling 8.1).
               # Filled below and handed to the audit record and the receipt.
               "restored": {"databases": [], "settings_files": [], "notes_files": [],
                            "voice_files": [], "source_files": [], "framework_toml": [],
                            "addon_files": [], "keys": []}}
    plan: list = []              # (dest, data, is_database)
    key_data = None
    study_key_data = None
    medical_key_data = None
    job_key_data = None
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        # REFUSE an unsafe archive BEFORE a single byte is read or written
        # (Backup-Gap 2, 2026-10-23). The `_inside` guard below still runs per
        # destination, but this is the whole-archive gate: it also refuses a
        # symbolic link, an absolute or drive-qualified name, a `..` anywhere,
        # and any member outside the six folders a backup may carry. Raising
        # here has touched nothing, so every live file is exactly as it was.
        for info in zf.infolist():
            if info.filename.endswith("/"):
                continue
            validate_archive_member_path(info.filename,
                                         is_symlink=_member_is_link(info))
        # Read ONCE, outside the loop: the one list of what may land in the
        # settings folder (see `_named_settings_entries`), and the manifest's
        # own claim about the voice profile (Backup-Gap 1, 2026-10-23).
        allowed_settings = set(_named_settings_entries(zf.namelist()))
        archive_manifest: dict = {}
        try:
            if "manifest.json" in zf.namelist():
                archive_manifest = json.loads(zf.read("manifest.json") or b"{}")
        except Exception:
            archive_manifest = {}
        for info in zf.infolist():
            name = info.filename
            if name.endswith("/") or name == "manifest.json":
                continue
            where = None
            #: The archive-relative name as the RECEIPT says it (2026-10-20,
            #: ruling 8.1): "db/memory.db" is shown as "memory.db" under the
            #: databases group, a nested note keeps its folders.
            shown = ""
            if name.startswith("db/"):
                shown = name[len("db/"):]
                if shown == MEDICAL_ARCHIVE_DB:
                    # The medical record's own folder (2026-10-24). Its one
                    # archive name is matched EXACTLY - never joined from the
                    # archive - and the destination comes from its module's own
                    # path, so this cannot land anywhere the store does not
                    # read. `flat=True` would refuse the folder on purpose for
                    # every other database, and is still what runs for them.
                    where = ("databases", _medical_db())
                elif shown == TRACKER_ARCHIVE_DB:
                    # Matched exactly too, with its own fixed place.
                    where = ("databases", _tracker_db())
                else:
                    where = ("databases", _inside(conf, shown, flat=True))
            elif name.startswith("settings/"):
                # The JSON files, plus the named ones whose extension is not
                # `.json` (config.toml, speed.jsonl - 2026-10-13). Both land in
                # the settings folder; `_named_settings_entries` is the single
                # statement of what may, so this cannot drift from
                # build_archive. A name that is neither is counted as skipped,
                # not written anywhere.
                if name not in allowed_settings:
                    applied["skipped"] += 1
                    continue
                shown = name[len("settings/"):]
                if name == MONEY_ARCHIVE_NAME:
                    # The one nested settings name (2026-12-10): fixed
                    # destination, never joined from the archive. It must
                    # still be a JSON object, or it is skipped, not written.
                    try:
                        good = isinstance(json.loads(zf.read(info).decode("utf-8")), dict)
                    except (OSError, ValueError):
                        good = False
                    if not good:
                        applied["skipped"] += 1
                        continue
                    where = ("settings_files", conf.joinpath(*MONEY_LIVE_PARTS))
                else:
                    where = ("settings_files", _inside(conf, shown, flat=True))
            elif name.startswith("notes/"):
                shown = name[len("notes/"):]
                where = ("notes_files", _inside(conf / "notes", shown))
            elif name.startswith("voice/"):
                # Backup-Gap 1 (2026-10-23): an OLDER archive may still carry
                # sealed voice files. Open each one in RAM first; only a file
                # this PC can really use is staged. An unopenable one is never
                # written (it would be dead data counted as restored) - it is
                # skipped and the outcome says re-enrolment is needed.
                shown = name[len("voice/"):]
                dest = _inside(conf / "voice", shown)
                voice_data = zf.read(info)
                if dest is None or not _voice_file_usable(voice_data):
                    applied["voice_files_skipped"] += 1
                    applied["voice_needs_re_enrolment"] = True
                    applied["skipped"] += 1
                    continue
                plan.append((dest, voice_data, False, "voice_files", shown))
                applied["voice_files"] += 1
                continue
            elif name.startswith(SOURCE_PREFIX):
                # The backend's own program files go back into the folder this
                # module runs from (2026-10-05) - `_source_dir()`, read HERE and
                # not before the chain, so an archive with no `source/` entry
                # (every backup made before this change) never even asks where
                # the sources live. `flat=True`: build_archive writes one name
                # per file, so a nested name is a tampered archive, not a
                # layout to honour - `_inside` refuses it and it is counted
                # under "skipped" like any other bad name.
                shown = name[len(SOURCE_PREFIX):]
                where = ("source_files", _inside(_source_dir(), shown, flat=True))
            elif name.startswith(ADDON_PREFIX):
                # The owner's add-ons (2026-12-15): `addons/<tree>/<path>` goes
                # back into that tree's own live folder, asked the same way the
                # backup asked. An unknown tree, or a path that would leave its
                # folder, is counted as skipped and written nowhere.
                shown = name[len(ADDON_PREFIX):]
                tree, _sep, rel = shown.partition("/")
                root = _addon_roots().get(tree)
                kind = OPTIONAL_BY_ID.get(tree)
                if kind and kind["ready"] and rel in (kind.get("only") or (rel,)):
                    # Put back whatever the backup holds, switched on or not.
                    root = _optional_places().get(tree)
                where = ("addon_files", _inside(root, rel) if root is not None and rel
                         else None)
            if where is not None and where[1] is None:
                applied["skipped"] += 1
                continue
            data = zf.read(info)
            if where is not None:
                plan.append((where[1], data, where[0] == "databases", where[0], shown))
                applied[where[0]] += 1
            elif name == "jarvis-framework.toml":
                toml_dest = _toml_source()
                plan.append((toml_dest if toml_dest is not None else (conf / name),
                             data, False, "framework_toml", name))
                applied["framework_toml"] = True
            elif name == "secrets/chat-history-key.b64":
                key_data = data
            elif name == "secrets/study-decks-key.b64":
                study_key_data = data
            elif name == "secrets/medical-key.b64":
                medical_key_data = data
            elif name == JOB_FILES_KEY_ARCHIVE:
                job_key_data = data
    tag = uuid.uuid4().hex[:8]
    staged: list = []            # (dest, temp, is_database, group, shown name)
    steps: list = []             # what was done to each file, for putting it back
    #: group -> the names really replaced (a swap that succeeded). Built while
    #: swapping, not while planning: a PARTIAL failure must not claim a file it
    #: never got to (audit 2026-10-21, LOW-2).
    done: dict = {}
    for group in applied["restored"]:
        done[group] = []
    try:
        for dest, data, is_db, group, shown in plan:
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.parent / f".{dest.name}.{tag}.tmp"
            # listed first: cleaned up even if half-written
            staged.append((dest, tmp, is_db, group, shown))
            tmp.write_bytes(data)
            if is_db or group in ("settings_files", "notes_files"):
                # On the disk before it takes a real file's name, so a power cut
                # cannot leave the owner's data as an empty file. A folder that
                # refuses fsync (some network shares) must not stop a restore.
                try:
                    with open(tmp, "rb+") as fh:
                        os.fsync(fh.fileno())
                except OSError:
                    pass
    except BaseException as exc:
        _remove_all(_staged_files(staged))
        raise RestoreError(f"could not prepare the files ({type(exc).__name__})") from exc
    # VERIFY the staged databases BEFORE the first live file is replaced
    # (Backup-Gap 2, 2026-10-23): a cut-short or corrupted .db must refuse the
    # whole restore while every live database is still the old one. The check
    # reads the temp file only; nothing live has been touched yet.
    bad = []
    for _dest, tmp, is_db, _group, _shown in staged:
        if is_db:
            ok, why = verify_staged_sqlite_db(tmp)
            if not ok:
                bad.append(why)
    if bad:
        _remove_all(_staged_files(staged))
        raise BackupRestoreRefusedError(
            "the backup was refused, and nothing on this PC was changed: "
            + "; ".join(bad[:3]) + ".")
    # F1's RESTORE RULE (data-integrity audit, 2026-10-28): a chat history whose
    # `meta` `check` row NEITHER the archive's own key NOR this PC's current key
    # opens must never replace the live one. Applying it would swap a readable
    # history for bytes nothing here can read - and could pair it with a key
    # that opens nothing. So it is not applied: the live `chat-history.db`, the
    # live Credential Manager entry and the live `-wal`/`-shm` stay exactly as
    # they were, and the outcome NAMES the database.
    history_tmp = next((tmp for dest, tmp, is_db, _g, _s in staged
                        if is_db and dest.name == CHAT_HISTORY_DB), None)
    history_refused = False
    if history_tmp is not None:
        archive_key = None
        if key_data is not None:
            try:
                candidate = base64.b64decode(
                    bytes(key_data).decode("ascii", "ignore").strip(), validate=True)
                archive_key = bytes(candidate) if len(candidate) == 32 else None
            except Exception:                      # noqa: BLE001 - not a key, then
                archive_key = None
        opens = False
        try:
            import jarvis_chat_log
            if archive_key is not None and jarvis_chat_log.verify_key_opens_db(
                    history_tmp, archive_key):
                opens = True
            else:
                live_key = jarvis_chat_log.get_existing_key()
                if live_key is not None and jarvis_chat_log.verify_key_opens_db(
                        history_tmp, live_key):
                    opens = True
        except Exception:                          # noqa: BLE001 - unreadable is refused
            opens = False
        if not opens:
            history_refused = True
            applied["chat_history_refused"] = True
            applied["databases"] = max(0, applied["databases"] - 1)
    # The same rule for the decks and the medical record (2027-01-01): a file no
    # key here opens never replaces the live one, and a key that does not open the
    # file it came with is never written over this PC's key.
    refused = {history_tmp} if history_refused else set()
    for store, member, key, live in (
            (STUDY_DB, STUDY_DB, study_key_data, _study_decks_key_b64),
            (MEDICAL_DB, MEDICAL_ARCHIVE_DB, medical_key_data, _medical_key_b64)):
        store_tmp = next((tmp for _d, tmp, is_db, _g, shown in staged
                          if is_db and shown == member), None)
        proved = store_tmp is not None and _store_key_opens(store, key, store_tmp)
        if not proved:
            if store == STUDY_DB:
                study_key_data = None
            else:
                medical_key_data = None
        if (store_tmp is not None and not proved and _store_needs_key(store, store_tmp)
                and not _store_key_opens(store, live(), store_tmp)):
            refused.add(store_tmp)
            applied["stores_refused"].append(store)
            applied["databases"] = max(0, applied["databases"] - 1)
    todo = []
    for dest, tmp, is_db, group, shown in staged:
        if tmp in refused:
            continue                # refused just above: the live file is untouched
        if _same_bytes(tmp, dest) and not (is_db and any(s.exists() for s in _sides(dest))):
            if shown:               # already exactly the backup's
                done[group].append(shown)
            continue
        todo.append((dest, tmp, is_db, group, shown))
    # Windows will not replace or delete a file while something has it open
    # (2027-01-01). Every file is asked about BEFORE the first one is touched.
    until = time.monotonic() + BUSY_WAIT_S
    busy = []
    for dest, _tmp, is_db, _group, _shown in todo:
        for path in [dest] + (_sides(dest) if is_db else []):
            try:
                _patiently(lambda: _ask_if_free(path), until)
            except OSError:
                busy.append(dest.name)
                break
    if busy:
        _remove_all(_staged_files(staged))
        raise RestoreError(f"in use: {_name_list(busy)}", "unchanged", busy=busy)
    try:
        for dest, tmp, is_db, group, shown in todo:
            until = time.monotonic() + BUSY_WAIT_S
            step = {"dest": dest, "tmp": tmp, "old": None, "sides": [], "folded": False}
            steps.append(step)
            if is_db:
                # The old write log goes BEFORE the new database arrives. SQLite
                # replays any -wal it finds beside a database, so a power cut
                # between the two steps, taken the other way round, wrote the old
                # rows over the restored ones and still passed its own check.
                for side in _sides(dest):
                    if side.exists():
                        moved = dest.parent / f".{side.name}.{tag}.old"
                        shutil.copyfile(side, moved)
                        step["sides"].append((side, moved))
                step["folded"] = _fold_in_wal(dest)
                for side in _sides(dest):
                    _patiently(lambda: side.unlink(missing_ok=True), until)
            if dest.exists():
                old = dest.parent / f".{dest.name}.{tag}.old"
                shutil.copyfile(dest, old)
                step["old"] = old
            _patiently(lambda: os.replace(tmp, dest), until)
            if shown:
                done[group].append(shown)
    except BaseException as exc:
        problems = _put_back(steps)
        _remove_all(_staged_files(staged))
        # When putting back failed too, the names replaced before the stop are
        # exactly what may now be the backup's - handed to the record.
        applied["restored"].update({g: sorted(v) for g, v in done.items()})
        raise RestoreError(f"could not replace a file ({type(exc).__name__})",
                           "partial" if problems else "unchanged",
                           applied=applied if problems else None,
                           busy=([steps[-1]["dest"].name] if steps
                                 and isinstance(exc, PermissionError) else None)) from exc
    _remove_all([p for s in steps for p in [s["old"]] + [m for _p, m in s["sides"]] if p]
                + _staged_files(staged))
    if key_data is not None and not history_refused:
        # A KEY THAT OPENS NOTHING MUST NEVER REPLACE THE LIVE ONE (data-
        # integrity audit F1, 2026-10-28). An archive made by an older version
        # can carry a key that does not open the chat history inside it, and a
        # restore used to write it into Credential Manager regardless - which
        # breaks the history that is already on this PC, not just the restored
        # one. The proof is the same `meta` check row a backup uses, against
        # the chat history now in place (the archive's own if it had one).
        if not _chat_history_key_opens(key_data.decode("ascii", "ignore"),
                                       conf / CHAT_HISTORY_DB):
            applied["chat_history_key_refused"] = True
        else:
            try:
                import jarvis_token_store as ts
                import jarvis_chat_log
                ts.WindowsStore(target=jarvis_chat_log.KEY_TARGET).write(
                    key_data.decode("ascii"))
                applied["chat_history_key"] = True
                applied["restored"]["keys"].append("chat-history-key")
            except Exception:
                # Not swallowed: the files ARE restored, but chats written with
                # the backup's key will not open without it. The outcome says so.
                applied["chat_history_key_failed"] = True
    if study_key_data is not None:
        try:
            import jarvis_token_store as ts
            import jarvis_decks
            ts.WindowsStore(target=jarvis_decks.KEY_TARGET).write(study_key_data.decode("ascii"))
            applied["study_decks_key"] = True
            applied["restored"]["keys"].append("study-decks-key")
            jarvis_decks.forget_key()   # the running store must reopen with this key
        except Exception:
            applied["study_decks_key_failed"] = True
    if medical_key_data is not None:
        try:
            import jarvis_token_store as ts
            import jarvis_medical_advocate
            ts.WindowsStore(target=jarvis_medical_advocate.KEY_TARGET).write(
                medical_key_data.decode("ascii"))
            applied["medical_key"] = True
            applied["restored"]["keys"].append("medical-key")
            # No forget_key() here: jarvis_medical_advocate reads its key on
            # every operation rather than caching one for the process, so the
            # next store call on this PC already uses the restored key.
        except Exception:
            # The files ARE restored; the outcome says the record may not open.
            applied["medical_key_failed"] = True
    if job_key_data is not None:
        try:
            import jarvis_token_store as ts
            import jarvis_job_hunt
            ts.WindowsStore(target=jarvis_job_hunt.KEY_TARGET).write(
                job_key_data.decode("ascii"))
            applied["job_files_key"] = True
            applied["restored"]["keys"].append("job-files-key")
        except Exception:
            # The files ARE restored; the outcome says they may not open.
            applied["job_files_key_failed"] = True
    for group, names in done.items():
        if group == "keys":
            # `done` starts as one empty list per restored group, so the loop
            # used to overwrite the key names appended above with [] - the
            # receipt and the audit never named a single restored key (found
            # by the medical round-trip test, 2026-10-24).
            continue
        applied["restored"][group] = sorted(names)
    applied["restored"]["keys"] = sorted(applied["restored"]["keys"])
    # Backup-Gap 1 (2026-10-23): say plainly what happened to the voice
    # profile. A NEW archive says it was never carried; an OLDER one that
    # carried sealed files this PC could not open says re-enrolment is needed.
    if archive_manifest.get("voice_profile_backed_up") is False:
        note = str(archive_manifest.get("voice_note") or VOICE_REENROL_NOTE).strip()
        if note:
            applied["voice_note"] = note
    elif applied["voice_needs_re_enrolment"]:
        applied["voice_note"] = VOICE_REENROL_NOTE
    return applied


#: How long a restore waits for a file another program has open (2027-01-01).
BUSY_WAIT_S = 6.0


def _patiently(act, until: float):
    """`act()`, tried again while the file is in use, up to the time `until`.
    Always tried at least once; the last refusal is raised."""
    while True:
        try:
            return act()
        except PermissionError:
            if time.monotonic() >= until:
                raise
            time.sleep(0.1)


def _ask_if_free(path) -> None:
    """Raises PermissionError when Windows would refuse to replace `path`: a
    rename to its own name needs the same access and changes nothing."""
    if Path(path).exists():
        os.rename(path, path)


def _sides(path) -> list:
    return [Path(path).parent / (Path(path).name + s) for s in ("-wal", "-shm")]


def _staged_files(staged: list) -> list:
    """Every temp file, with the little files checking a database leaves."""
    return [p for _d, t, _i, _g, _s in staged for p in [t] + _sides(t)]


def _same_bytes(a, b) -> bool:
    """True only when both files can be read and hold the same bytes."""
    try:
        if Path(a).stat().st_size != Path(b).stat().st_size:
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            while True:
                x = fa.read(1 << 20)
                if x != fb.read(1 << 20):
                    return False
                if not x:
                    return True
    except OSError:
        return False


def _fold_in_wal(path: Path) -> bool:
    """Best effort: move what is in a database's -wal into the database itself,
    so the live file is whole on its own once the -wal is taken away. True when
    all of it went in. A file that cannot be opened is left for the caller, which
    keeps a copy of both."""
    if not path.is_file():
        return False
    try:
        import jarvis_sqlite
        conn = jarvis_sqlite.connect(str(path), timeout=2)
        try:
            row = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        finally:
            conn.close()
        return bool(row) and row[0] == 0
    except Exception:                              # noqa: BLE001 - best effort
        return False


def _remove_all(paths) -> None:
    for pth in paths:
        try:
            Path(pth).unlink()
        except OSError:
            pass


def _put_back(steps: list) -> list:
    """Undoes a half-finished swap. Returns what could NOT be put back. A file
    that was never replaced is left alone: it is still the owner's own."""
    problems, spent = [], []
    until = time.monotonic() + BUSY_WAIT_S
    for step in reversed(steps):
        dest, old = Path(step["dest"]), step["old"]
        replaced = not Path(step["tmp"]).exists()
        try:
            if replaced and old is not None:
                _patiently(lambda: os.replace(old, dest), until)
            elif replaced and dest.exists():
                _patiently(dest.unlink, until)
        except OSError as exc:
            if old is None or not _same_bytes(old, dest):
                problems.append((str(dest), type(exc).__name__))
                continue            # its old write log never goes beside the backup's file
        # Whether the file is byte for byte the one the old write log belongs to.
        untouched = replaced or old is None or _same_bytes(old, dest)
        for side, moved in step["sides"]:
            extra = step["folded"] or side.name.endswith("-shm")
            if side.exists():
                if not extra and not _same_bytes(moved, side):
                    problems.append((str(side), "changed"))
                    continue
            elif untouched or not extra:
                try:
                    _patiently(lambda: os.replace(moved, side), until)
                except OSError as exc:
                    if not extra:
                        problems.append((str(side), type(exc).__name__))
                        continue
            spent.append(moved)
        if old is not None:
            spent.append(old)
    _remove_all(spent)
    return problems


class SafetyBackupUnverified(Exception):
    """The safety backup made just before a restore is not on disk as a whole,
    verifiable backup. A restore NEVER proceeds past this (Gemini ruling 8.1,
    2026-10-20, accepted by the owner).

    Audit 2026-10-21 (NIT): `backup_now` never raises this, so with the real
    safety backup the refusal is the `_verify_safety_backup` return below; the
    class stays for a caller that supplies its own `safety_fn` and wants to
    refuse in the same words. No branch here depends on it alone: an
    unexpected exception from a caller's safety_fn is caught by the same
    plain-words refusal."""


def _verify_safety_backup(safety, folder) -> str:
    """'' when the safety backup on disk is verifiably whole, else why not.

    FAIL-CLOSED, CHECKED BEFORE ANY LIVE FILE IS TOUCHED. Presence alone is not
    enough - a crash, a full disk or a synchronising program can leave an empty,
    cut-short or not-ours file with the right name, and a restore that trusts
    it destroys the only copy of the "before" state. So the checks are, in
    order: the record itself; a plain filename inside the backup folder; the
    file's own JBAK1 header and minimum shape (`check_file`); its size is the
    size that was written; it OPENS with the code it was written with; and its
    manifest reads back whole. Any failure is a plain reason, and nothing is
    restored.

    The recovery code is used here (in memory) and is still never written to
    disk. `folder` is the backup folder from the settings the restore was
    started against; None means the folder went away, which is also a refusal."""
    if not isinstance(safety, dict):
        return "no safety backup was recorded"
    name = safety.get("name")
    code = safety.get("recovery_code")
    if not isinstance(name, str) or not name:
        return "the safety backup has no file name"
    if not isinstance(code, str) or not code:
        return "the safety backup has no recovery code to verify it with"
    if not folder:
        return "the backup folder is not set, so the safety backup cannot be found"
    path = _inside(Path(folder), name, flat=True)
    if path is None:
        return "the safety backup's name is not a plain file name in the backup folder"
    shape = check_file(path)
    if not shape.get("ok"):
        return f"the safety backup is not on disk as a whole backup ({shape.get('why')})"
    size = int(shape.get("size") or 0)
    if size <= 0:
        return "the safety backup file is empty"
    claimed = safety.get("size")
    if isinstance(claimed, int) and not isinstance(claimed, bool) and claimed != size:
        return f"the safety backup is {size} bytes, not the {claimed} just written"
    try:
        zip_bytes = decrypt_blob(path.read_bytes(), code)
    except WrongCode:
        return "the safety backup will not open with the code it was written with"
    except (OSError, BackupUnavailable) as exc:
        return f"the safety backup could not be read back ({type(exc).__name__})"
    try:
        manifest = _read_manifest(zip_bytes)
    except Exception as exc:                                   # noqa: BLE001
        return f"the safety backup's manifest could not be read back ({type(exc).__name__})"
    if not isinstance(manifest, dict) or not manifest.get("created_at"):
        return "the safety backup's manifest could not be read back"
    return ""


def _discard_unverified_safety(safety, folder) -> str:
    """Remove a safety backup that FAILED verification; name it if it stays.

    Audit 2026-10-21 (LOW-4): such a file's one-time code was never shown, so
    nobody can ever open it - left on disk it is an unopenable orphan that
    still counts as one of the KEEP backups. Best effort: when it cannot be
    removed the returned sentence names it so the refusal record says so.
    """
    if not isinstance(safety, dict) or not folder:
        return ""
    name = safety.get("name")
    if not isinstance(name, str) or not name:
        return ""
    path = _inside(Path(folder), name, flat=True)
    if path is None:
        return ""
    try:
        path.unlink()
    except FileNotFoundError:
        _audit("backup.restore.safety_orphan", {"removed": True})
        return ""
    except OSError:
        _audit("backup.restore.safety_orphan", {"removed": False})
        return (f"A safety backup was written but failed verification and could not be "
                f"removed (\"{name}\"); it cannot be opened because its one-time code was "
                f"never shown, so it should be deleted from the backup folder by hand.")
    _audit("backup.restore.safety_orphan", {"removed": True})
    return ""


def _safety_after_restore_problem(safety, folder) -> str:
    """A cheap post-apply re-check of the safety backup: "" when it is there.

    Audit 2026-10-21 (LOW-5): the file was verified BEFORE the apply, and the
    apply can take a while - a sync client or a cleaning program can remove or
    replace it meanwhile, which would make the record's "the safety backup
    made just before it is still there" false. This checks presence and size
    only (never decrypts again); the caller reports what it finds honestly.
    """
    if not isinstance(safety, dict) or not folder:
        return ""
    name = safety.get("name")
    if not isinstance(name, str) or not name:
        return ""
    path = _inside(Path(folder), name, flat=True)
    if path is None or not path.is_file():
        return "the safety backup is no longer in the backup folder"
    try:
        size = path.stat().st_size
    except OSError:
        return "the safety backup could not be read after the restore"
    claimed = safety.get("size")
    if isinstance(claimed, int) and not isinstance(claimed, bool) and claimed != size:
        return (f"the safety backup changed size after the restore "
                f"({size} bytes now, {claimed} when written)")
    return ""


def _decide_restore(pid: str, name: str, code: str, manifest: dict, zip_bytes: bytes,
                    gate: Callable, tier_of: Callable, apply_fn: Callable,
                    safety_fn: Callable, folder: Optional[str] = None) -> None:
    text = restore_card(name, manifest)
    detail = {"text": text, "what": "replace memory, chat history, review decks, settings and notes with "
                                    f"the backup {name}", "setting": "restore from backup",
              "to": name, "leaves_this_pc": False}
    try:
        v = gate(RESTORE_ACTION, detail, text)
    except Exception as exc:
        return _restore_finish(pid, "refused", why=f"the approval gate failed "
                                                   f"({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    outcome = getattr(v, "outcome", None)
    if vtier != "ask" or tier_of(RESTORE_ACTION) != "ask":
        # The gate answered WITHOUT asking anybody: it refused before any card
        # existed (its own protected-file rule sees a name it protects in the
        # card's text, the tier is "never", or the policy cannot be read).
        # The owner is told what happened and what to do next, in the plain
        # words the app shows (RESTORE_LAST_WORDS["refused"]); the diagnosis -
        # which tier, and the gate's own sentence - goes in `why`, which only
        # GET /api/backup returns, for a bug report. This line used to be the
        # other way round: the record kept `the gate answered at tier 'never',
        # which is not a person saying yes` - accurate, and no use at all to
        # the owner, who read it as the answer to a restore that never
        # happened (2026-10-10).
        return _restore_finish(pid, "refused",
                               why=f"the gate answered at tier {vtier!r} without asking anyone: "
                                   f"{str(getattr(v, 'reason', '') or 'no reason given')[:300]}")
    if not _person_said_yes(v):
        if outcome in ("denied", "timed_out"):
            return _restore_finish(pid, outcome)
        return _restore_finish(pid, "refused", why=str(getattr(v, "reason", "refused"))[:200])
    with _R_SWITCH, _W_LOCK:          # no backup starts while files are being replaced
        with _R_LOCK:
            withdrawn = pid in _R_STATE["withdrawn"]
        if withdrawn:
            return _restore_finish(pid, "withdrawn")
        try:
            safety = safety_fn()
        except SafetyBackupUnverified as exc:
            return _restore_finish(pid, "failed",
                                   why=f"the safety backup was not verified ({exc})",
                                   message=RESTORE_LAST_WORDS["failed_before"],
                                   reason=SAFETY_UNVERIFIED)
        except Exception as exc:
            return _restore_finish(pid, "failed", why=f"the safety backup failed "
                                                       f"({type(exc).__name__})",
                                   message=RESTORE_LAST_WORDS["failed_before"])
        # FAIL CLOSED (Gemini ruling 8.1, 2026-10-20, accepted): the safety
        # backup must be provably ON DISK and whole BEFORE one live file is
        # touched. The write above only tells us it thinks it wrote something;
        # this reads the bytes back. Anything but a clean '' refuses the
        # restore with nothing changed, records why in the audit, and keeps the
        # outcome visible to the owner (persisted, ruling 8.1 part 2).
        #
        # AN UNEXPECTED EXCEPTION IN THE CHECK IS A REFUSAL, NOT A DEAD CARD
        # (audit 2026-10-21, LOW-3): before this, a raise from inside the
        # verifier escaped this thread before _restore_finish, leaving the
        # restore card "waiting" for ever and every later restore a 409.
        try:
            problem = _verify_safety_backup(safety, folder)
        except Exception as exc:                               # noqa: BLE001
            problem = f"the safety backup could not be checked ({type(exc).__name__})"
        if problem:
            orphan_left = _discard_unverified_safety(safety, folder)
            return _restore_finish(
                pid, "failed",
                why=f"nothing was restored: the safety backup could not be verified "
                    f"before the restore ({problem})",
                message=RESTORE_LAST_WORDS["failed_before"],
                reason=SAFETY_UNVERIFIED, warning=orphan_left or "")
        safety_out = {"name": safety["name"], "at": safety["at"],
                      "recovery_code": safety["recovery_code"],
                      # Kept so the post-apply re-check can compare the size
                      # it was written with (LOW-5); the persisted copy carries
                      # it too (no code, of course).
                      "size": safety.get("size")}
        try:
            applied = apply_fn(zip_bytes)
        except Exception as exc:
            # "Your data was not changed" is only said when that is true.
            partial = getattr(exc, "state", "unchanged") == "partial"
            busy = [str(n) for n in getattr(exc, "busy", None) or []]
            kind = ("failed_partial" if partial else "failed_busy" if busy else "failed")
            return _restore_finish(
                pid, "failed", safety=safety_out,
                why=type(exc).__name__ + (f" (in use: {_name_list(busy)})" if busy else ""),
                message=RESTORE_LAST_WORDS[kind].format(files=_name_list(busy)),
                # A partial failure still names what it had replaced before it
                # stopped (audit 2026-10-21, LOW-2).
                applied=getattr(exc, "applied", None), partial=partial)
    _audit("backup.restored", {"applied": applied})
    key_failed = bool(isinstance(applied, dict) and applied.get("chat_history_key_failed"))
    # F1 (2026-10-28): a chat history that cannot be opened after the restore is
    # NEVER left for the owner to discover. `key_refused` means the archive's own
    # key did not open it and the live key was left alone; `history_refused`
    # means the archive's history was not applied at all (neither key opened it)
    # and both the live database and the live key were left exactly as they
    # were.
    key_refused = bool(isinstance(applied, dict) and applied.get("chat_history_key_refused"))
    history_refused = bool(isinstance(applied, dict) and applied.get("chat_history_refused"))
    # POST-APPLY RE-CHECK (audit 2026-10-21, LOW-5): the safety backup was
    # verified before the apply; say plainly if it is not there any more.
    lost = _safety_after_restore_problem(safety_out, folder)
    extras = []
    if key_failed:
        extras.append(KEY_WARNING)
    if key_refused:
        extras.append(KEY_REFUSED_WARNING)
    if history_refused:
        extras.append(HISTORY_REFUSED_WARNING)
    got = applied if isinstance(applied, dict) else {}
    if got.get("stores_refused"):
        extras.append(STORE_REFUSED_WARNING.format(
            what=_name_list([STORE_WORDS.get(n, n) for n in got["stores_refused"]])))
    for flag, store in (("study_decks_key_failed", STUDY_DB), ("medical_key_failed", MEDICAL_DB)):
        if got.get(flag):
            extras.append(STORE_KEY_WARNING.format(what=STORE_WORDS[store]))
    warning = " ".join(extras)
    held_words = _held_words(manifest.get("held_back") or [])
    message = (RESTORE_LAST_WORDS["restored"] + " " + _after_restore_words()
               + (" " + held_words if held_words else "")
               + (" " + warning if warning else ""))
    if lost:
        _audit("backup.restore.safety_lost", {"why": lost})
        warning = (warning + " " + SAFETY_LOST_WARNING).strip()
        message = message + " " + SAFETY_LOST_WARNING
    _restore_finish(pid, "restored", safety=safety_out, warning=warning,
                    applied=applied, message=message)


def request_restore(body, *, peer=None, local=None, here: Optional[bool] = None,
                    gate: Optional[Callable] = None, tier_of: Optional[Callable] = None,
                    spawn: Optional[Callable] = None, apply_fn: Optional[Callable] = None,
                    safety_fn: Optional[Callable] = None,
                    armed: Optional[Callable[[], bool]] = None) -> tuple:
    """POST /api/backup/restore {"name","code"}. (code, body). 202 and ONE
    card that always needs Windows Hello and always comes from this PC -
    jarvis_owner_check.PC_ONLY_ACTIONS refuses its approval from anywhere
    else, whatever the gate's own risk table says about `restore_backup`.

    A caller that is not this PC can never approve that card, so it is
    refused here, in plain words and before the body is read - never with a
    202 that promises a card which cannot appear (2026-10-10)."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    apply_fn = apply_fn or _apply_restore
    armed = armed or _owner_check_armed
    is_here = bool(here) if here is not None else _from_this_pc(peer, local)
    if not is_here:
        return 403, {"ok": False, "error": RESTORE_PC_ONLY, "pc_only": True}
    if not isinstance(body, dict) or not isinstance(body.get("name"), str) or \
            not isinstance(body.get("code"), str):
        return 400, {"ok": False, "error": 'need {"name": "<backup file>", "code": '
                                           '"<recovery code>"}'}
    st = _load_settings()
    if not st["folder"]:
        return 409, {"ok": False, "error": NO_FOLDER}
    if not armed():
        return 503, {"ok": False, "error": "Atlas cannot check it is you on this PC yet "
                                           "(Windows Hello), so a restore is refused until "
                                           "it can - restart Atlas after setting up Windows "
                                           "Hello."}
    path = Path(st["folder"]) / body["name"]
    if ".." in body["name"] or "/" in body["name"] or "\\" in body["name"] or not path.is_file():
        return 404, {"ok": False, "error": "That backup file could not be found."}
    try:
        blob = path.read_bytes()
        zip_bytes = decrypt_blob(blob, body["code"])
        manifest = _read_manifest(zip_bytes)
    except WrongCode as exc:
        return 400, {"ok": False, "error": str(exc), "wrong_code": True}
    except (OSError, zipfile.BadZipFile, BackupUnavailable) as exc:
        return 500, {"ok": False, "error": f"that backup could not be read ({type(exc).__name__})"}
    t = tier_of(RESTORE_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{RESTORE_ACTION} is tier {t!r} in jarvis-framework.toml; restoring needs a "
            f"person to say yes, so it must be 'ask'")}
    # Atlas's own program files go back only when the owner ticked that too
    # (the owner's choice of 2026-12-29).
    program = body.get("program") is True
    if not program:
        zip_bytes = _without_source(zip_bytes)
    # The permission settings go back only when ticked too (the owner, 2026-12-30).
    permissions = body.get("permissions") is True
    held: list = []
    if not permissions:
        zip_bytes, held = _without_permissions(zip_bytes)
    manifest = dict(manifest, restore_program=program, restore_permissions=permissions,
                    held_back=held)
    # The safety backup skips the story folder: a restore never touches it. It
    # keeps its own one-time code, shown once, so it can be checked and opened
    # before anything is replaced.
    safety_fn = safety_fn or (lambda: backup_now(st["folder"], stories=False, one_code=False))
    with _R_LOCK:
        if _R_STATE["pending"]:
            return 409, {"ok": False, "error": "A restore card is already waiting - answer "
                                               "it first."}
        pid = uuid.uuid4().hex
        _R_STATE["pending"].update(id=pid, name=body["name"], since=time.time())
        _R_STATE["latest"]["id"] = pid
    try:
        spawn(lambda: _decide_restore(pid, body["name"], body["code"], manifest, zip_bytes,
                                      gate, tier_of, apply_fn, safety_fn,
                                      folder=st["folder"]))
    except Exception:
        with _R_LOCK:
            _R_STATE["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True, "message": "Waiting for your approval, with "
                                                          "Windows Hello. Nothing changes "
                                                          "unless you approve."}


def request_dismiss_restore(body=None, *, peer=None, local=None,
                            here: Optional[bool] = None) -> tuple:
    """POST /api/backup/restore/dismiss {"": nothing needed}. (code, body).

    The ONLY way the last restore's outcome is cleared (Gemini ruling 8.1,
    2026-10-20). Any paired device may ask - EXCEPT while this PC has not yet
    shown the restore's one-time recovery code: the code exists only in the
    PC's memory, so a device clearing the notice first would destroy the only
    way to open the safety backup (audit 2026-10-21, M2). That request is
    refused with **409** `{"ok": false, "code_pending": true, "error": ...}`
    and nothing is cleared; the PC itself may always clear it (the owner can
    read the code in the same panel first), and once the PC has read it any
    paired device can. The restore itself stays THIS PC ONLY
    (`request_restore`). Reading is never what clears it, so a phone poll can
    no longer swallow the outcome or the recovery hint.

    200 {"ok": True, "dismissed": <true when there was something to clear>}.
    Idempotent: dismissing an already-empty record is a 200, not an error."""
    is_here = bool(here) if here is not None else _from_this_pc(peer, local)
    had, refused = dismiss_restore_result(remote=not is_here)
    if refused:
        _audit("backup.restore.dismiss_refused", {"why": "code_pending",
                                                  "from": "device"})
        return 409, {"ok": False, "code_pending": True, "error": refused}
    _audit("backup.restore.dismissed", {"had": had, "from": "pc" if is_here else "device"})
    return 200, {"ok": True, "dismissed": had}


# ---------------------------------------------------------------------------
#   GET /api/backup
# ---------------------------------------------------------------------------


def view(*, here: bool = False) -> dict:
    """GET /api/backup. From this PC: the folder, whether a card is
    waiting, how the last folder-card and the last backup/restore went, and
    the retention count. From anywhere else (the phone): whether a backup has
    ever been made and when the last one was, plus the LAST RESTORE's outcome
    - read-only, with no recovery code and no `why` - so both apps can show
    it. From 2026-10-20 (ruling 8.1) that outcome is PERSISTED and reading it
    never consumes it; only `POST /api/backup/restore/dismiss` clears it, and
    from a paired device only after this PC has shown the one-time code
    (`recovery_code_pending` says whether that is still owed - audit
    2026-10-21, M2)."""
    with _B_LOCK:
        last_backup = dict(_B_STATE["last"]) if _B_STATE["last"] else None
    if not here:
        return {"available": True,
                "last_backup_at": last_backup["at"] if last_backup else None,
                "last_restore": restore_result_for_reader(here=False),
                "recovery_code_pending": recovery_code_pending()}
    st = _load_settings()
    with _F_LOCK:
        pending = dict(_F_STATE["pending"]) if _F_STATE["pending"] else None
        last_folder_card = dict(_F_STATE["last"]) if _F_STATE["last"] else None
    with _R_LOCK:
        restore_pending = dict(_R_STATE["pending"]) if _R_STATE["pending"] else None
    # `restore_result_for_reader`/`take_restore_result` take _R_LOCK themselves
    # - called after releasing it above, never from inside it (that would
    # deadlock: _R_LOCK is a plain Lock, not reentrant).
    last_restore = restore_result_for_reader(here=True)
    with _D_LOCK:
        delete_pending = dict(_D_STATE["pending"]) if _D_STATE["pending"] else None
    last_delete = take_delete_older_result()
    missing = not_inside()
    return {"available": True, "folder": st["folder"], "keep": KEEP,
           "pending_delete_older_card": delete_pending, "last_delete_older": last_delete,
           "last_backup": last_backup, "pending_folder_card": pending,
           "last_folder_card": last_folder_card, "pending_restore_card": restore_pending,
           "last_restore": last_restore, "recovery_code_pending": recovery_code_pending(),
           "erase_limit": ERASE_LIMIT, "stories": stories_view(),
           "not_inside": (f"Not in your backups: {_name_list(missing)}. {NOT_INSIDE_TAIL}"
                          if missing else ""),
           "one_code": _auto().view(here=True) if _auto() is not None else None,
           # A run the PHONE started and the PC has not written yet, so the
           # PC's Backups panel can offer to finish it (2026-10-24). The same
           # two fields the phone reads out of `status_view`, built by the same
           # helper - and never the code or the id, which no read carries.
           "prepared": _pending_for_reader()}


# ---------------------------------------------------------------------------
#   Wiring into jarvis_hud.py's server (backup.patch)
# ---------------------------------------------------------------------------

_ARMED = False


def armed() -> bool:
    return _ARMED


def _peer_local(handler) -> tuple:
    peer = (getattr(handler, "client_address", None) or ("",))[0]
    try:
        local = handler.connection.getsockname()[0]
    except Exception:
        local = None
    return peer, local


def handle_get(route: str, *, peer=None, local=None) -> tuple:
    here = _from_this_pc(peer, local)
    if route == PATH:
        return 200, view(here=here)
    if route == LIST_ROUTE:
        return request_list(peer=peer, local=local, here=here)
    if route == STATUS_ROUTE:
        return 200, status_view()
    return 404, {"ok": False, "error": "not found"}


def handle_post(route: str, body, *, peer=None, local=None, device=None) -> tuple:
    """`device` is who the request's own key said it was - "pc", "shared", or a
    paired device's id - read by `do_POST` out of `handler._jarvis_device`
    (stamped by `jarvis_devices.wrap_token_ok`). The SAME identity
    `jarvis_chatbot_limits` uses; no new header and no new token. It is passed
    to the two phone-run routes only: `prepare` records it in the run and
    `commit` compares it (the Q-A asker guard). Every other route here ignores
    it, exactly as before."""
    here = _from_this_pc(peer, local)
    auto = _auto()
    if auto is not None and route in auto.ROUTES:
        return auto.handle_post(route, body, here=here)
    if route == FOLDER_ROUTE:
        return request_set_folder(body, peer=peer, local=local, here=here)
    if route == NOW_ROUTE:
        return request_backup_now(body, peer=peer, local=local, here=here)
    if route == PREPARE_ROUTE:
        return request_prepare(body, peer=peer, local=local, here=here, device=device)
    if route == COMMIT_ROUTE:
        return request_commit(body, peer=peer, local=local, here=here, device=device)
    if route == PREVIEW_ROUTE:
        return preview_restore(body, peer=peer, local=local, here=here)
    if route == RESTORE_ROUTE:
        return request_restore(body, peer=peer, local=local, here=here)
    if route == DISMISS_ROUTE:
        return request_dismiss_restore(body, peer=peer, local=local, here=here)
    if route == DELETE_ROUTE:
        return request_delete_older(body, peer=peer, local=local, here=here)
    if route == STORIES_ROUTE:
        return request_set_stories(body, peer=peer, local=local, here=here)
    if route == STORIES_RESTORE_ROUTE:
        return request_restore_stories(body, peer=peer, local=local, here=here)
    return 404, {"ok": False, "error": "not found"}


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET`/`do_POST` so the twelve routes above are
    answered here, after the server's own origin and token checks; every
    other request goes straight to the original - the same shape as
    jarvis_documents.py's `install`."""
    global _ARMED
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_backup", False):
        _ARMED = True
        return ("  backups    /api/backup, folder, now, list, status, prepare, commit, "
                "restore, dismiss (already on)")

    from urllib.parse import urlsplit

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/") or "/"
        if route not in (PATH, LIST_ROUTE, STATUS_ROUTE):
            return get0(self)
        if not _allowed(self):
            return None
        peer, local = _peer_local(self)
        try:
            code, out = handle_get(route, peer=peer, local=local)
        except Exception as exc:
            code, out = 503, {"available": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        auto = _auto()
        if route not in (auto.ROUTES if auto else ()) + (
                         FOLDER_ROUTE, NOW_ROUTE, PREPARE_ROUTE, COMMIT_ROUTE,
                         PREVIEW_ROUTE, RESTORE_ROUTE, DISMISS_ROUTE, DELETE_ROUTE,
                         STORIES_ROUTE, STORIES_RESTORE_ROUTE):
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:
            return self._send(400, {"ok": False, "error": "bad JSON"})
        peer, local = _peer_local(self)
        try:
            code, out = handle_post(route, body, peer=peer, local=local,
                                    device=getattr(self, "_jarvis_device", None))
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    try:
        clean_temp_leftovers()
    except Exception as exc:                                       # noqa: BLE001
        _audit("backup.temp_clean_failed", {"why": type(exc).__name__})
    do_GET._jarvis_backup = True
    do_POST._jarvis_backup = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    _ARMED = True
    if _auto() is not None:
        _auto().start()
    return ("  backups    /api/backup, folder, now, list, status, prepare, commit, "
            "restore, dismiss")


def _reset_for_tests() -> None:
    global _ARMED
    _ARMED = False
    with _F_LOCK:
        _F_STATE.update(pending={}, withdrawn=set(), last={}, latest={})
    with _R_LOCK:
        _R_STATE.update(pending={}, withdrawn=set(), last={}, latest={})
    with _B_LOCK:
        _B_STATE["last"] = {}
    with _P_LOCK:
        _P_STATE["pending"].clear()
    with _D_LOCK:
        _D_STATE.update(pending={}, withdrawn=set(), last={}, latest={})
    try:
        last_restore_path().unlink()
    except OSError:
        pass


if __name__ == "__main__":
    print(f"  config dir  {_config_dir()}")
    print(f"  settings    {_load_settings()}")
    print(f"  crypto      {'ready' if AESGCM is not None and Argon2id is not None else NO_CRYPTO}")
