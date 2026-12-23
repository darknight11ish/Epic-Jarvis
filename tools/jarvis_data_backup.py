#!/usr/bin/env python3
"""jarvis_data_backup.py - one consistent, verified, local snapshot of the
owner's personal Jarvis data, and a weekly timer that takes it.

WHY THIS EXISTS (measured on the owner's PC, 2026-10-13)

His personal data lives in `C:\\Users\\alex\\.openjarvis\\`: 19 SQLite
databases plus a settings file and a few small folders - **1.26 MB of
irreplaceable data** beside 1.14 GB of re-downloadable `voice-models`. Until
now the only copy of several of those databases was the one Jarvis itself
keeps open, and the only attempt at a copy was a plain `Copy-Item` of the
folder (`C:\\Users\\alex\\jarvis-data-backups\\jarvis-data-2026-10-13-223631`).
A plain copy is not a snapshot, and this was measured rather than assumed -
comparing that copy with a real SQLite snapshot of the same minute:

  * it holds 16 of the 19 databases: `digest.db`, `telemetry.db` and
    `traces.db` are **absent**;
  * its `agents.db` is an **empty shell - 0 tables where the live database
    reads 6** - because `agents.db` is 4,096 bytes while `agents.db-wal` is
    115,392 bytes: the database IS the write-ahead log, and a plain copy takes
    the empty file and leaves the log behind;
  * `traces.db` (9 rows) and `telemetry.db` (1 row) are the same shape, with
    78,312-byte and 28,872-byte logs;
  * **16 tables and 10 rows of real data were lost**, and the copy cannot be
    verified at all - nothing checks that what it wrote opens.

The rest of the brief's picture was confirmed too: Windows' File History has
no backup target, the `Backup` scheduled tasks are empty Windows placeholders
(`\\Microsoft\\Windows\\AppListBackup\\Backup`, `\\Microsoft\\Windows\\CloudRestore\\Backup`),
and no task has ever copied this folder.

WHAT ALREADY EXISTS, AND WHY THIS IS NOT A SECOND COPY OF IT

`backend/jarvis_backup.py` (the live copy is byte-identical to this
repository's base, sha256 4DA65FBC...) already takes a consistent snapshot with
SQLite's online backup API and seals it with Argon2id + AES-256-GCM. The owner
has used it: four real `.jbak` files sit in
`C:\\Users\\alex\\Documents\\Jarvis Backups`, newest 2026-10-10 09:49. That
is not nothing, and this tool does not replace it.

It cannot, however, be put on a timer, and that is the whole reason this tool
exists. `generate_code()` makes a **fresh recovery code for every backup**,
returns it once in the response, and never writes it anywhere - its own
docstring says "NEVER written to a file, a log, or the audit trail". An
unattended run would therefore produce a locked file **nobody could ever
open**, which is worse than no backup because it looks like one. (Three of the
owner's four `.jbak` files were made within twenty seconds of each other on
2026-10-10 and nothing has run since, which is what "there is no timer" looks
like from the outside.)

It also does not cover everything: its `SOURCE_DBS` names 12 databases, and
`knowledge.db`, `agents.db`, `audit.db`, `sync_state.db`, `telemetry.db`,
`traces.db` and `digest.db` are not among them; `approvals.db` (51 rows) is
excluded on purpose; its `*.json` glob does not match `speed.jsonl`; and its
only `.toml` is `jarvis-framework.toml`, which lives in the program folder - so
`~/.openjarvis/config.toml`, the HUD's own settings file (`jarvis_hud.py:89`,
10,923 characters), is in no backup of any kind.

So the division of labour is deliberate and worth saying plainly:

  * `jarvis_backup.py` - the owner's encrypted, code-plus-data, shown-once-code
    archive, made when he presses the button, kept 5.
  * this tool - an **unattended, verified, local** snapshot of the personal
    data alone, on a weekly timer, kept 4. No code (rule 5 of the brief: this
    is about personal data, not the program), no recovery code to lose, and
    every file proved to open before the snapshot counts as one.

HOW A SNAPSHOT IS TAKEN, AND WHY THAT IS SAFE WHILE JARVIS RUNS

Never `Copy-Item`. SQLite is asked to copy itself:

  * each database is opened **read-only** (`file:...?mode=ro`) with a 30-second
    `busy_timeout`, and **`VACUUM INTO`** writes a fresh, compacted,
    single-file copy of it. SQLite reads one consistent view of the database
    and folds the write-ahead log into the result, so a database mid-write
    still produces a file that opens. This was measured on his PC with Jarvis
    running: **all 19 databases** snapshotted, `PRAGMA integrity_check` "ok"
    for every one, row counts identical to the live source;
  * if `VACUUM INTO` refuses for any reason (an old SQLite, a lock that will
    not clear), the same connection falls back to the **online backup API**
    (`Connection.backup`) - the equivalent primitive, and the one
    `jarvis_backup.py` uses. Which method produced each database is written
    into the manifest, so the claim is checkable rather than asserted;
  * `-wal`, `-shm` and `-journal` companions are **never copied**. They are
    already inside the snapshot, and a stale `-wal` landing beside a fresh
    `-db` is a way to corrupt a restore, not a way to complete one;
  * the non-database files are copied plainly (`config.toml`, `speed.jsonl`,
    every other top-level file, and the small data folders - `voice/` holds his
    voice-print enrolments and is as irreplaceable as anything here).

NOTHING IS TRUSTED. Every database in the snapshot is then opened again and
checked: `PRAGMA integrity_check` must say `ok`, its set of tables must be the
same set the live database had, and it must not hold fewer rows than the live
one did. A snapshot that fails any of that is retried once against a fresh read
of the live database and, if it still fails, is kept as
`<name>-INCOMPLETE` for inspection, never counted as a backup, and reported as
a failure. This is the check that a plain copy cannot pass and that this
repository's own habit - "BLOCKED is never a pass" - demands.

WHAT IS KEPT, AND FOR HOW LONG

The newest **4** good snapshots, `KEEP = 4`. Weekly, so that is about a month:
enough that a bad write noticed a fortnight later can still be walked back,
few enough that it cannot pile up the way the code backups did (23 of them,
pruned by hand on 2026-10-13). Making a new one deletes the ones past that.
Nothing but this tool's own `jarvis-snap-*` entries is ever deleted - the
owner's `.jbak` files, and the older plain copy, are not this tool's business.

DEEP PATHS, AND THE FOUR WEEKLY RUNS THAT FAILED WITHOUT SAYING SO (2026-11-04)

On 2026-11-01 the weekly task ran, failed with result `1`, and left the backup
folder saying `OK` from 2026-10-25. It did that again every week: the newest
snapshot was 2026-10-25 and the 0-byte-looking `.partial-msiqbffm.partial` from
03:00:01 that morning was the only trace, holding 45 of the 277 files under
`~/.openjarvis/apps`.

**The cause was MAX_PATH.** `~/.openjarvis/apps/.tasks/.../desugar_graph/.../
graph.bin` is a 235-character path - it opens fine where it lives, which is why
nothing else on the PC ever noticed. A snapshot is built inside the destination
in a `.partial-XXXXXXXX.partial` folder, and that folder's name alone is 42
characters longer, so the same file asked for a 274-character destination path.
Windows on this PC has long paths switched off (`LongPathsEnabled = 0`, read
from the registry, 2026-11-04), so `CopyFile2` refused with
`FileNotFoundError [WinError 3] The system cannot find the path specified` -
which reads like a missing folder, not like a long name. 12 of the 339 files
were over the limit; the copy died on the 46th and took the run with it.

Three separate faults turned one long path into a silently dead backup, and all
three are fixed here:

  1. **The copy raised instead of coping.** `_long_path` now puts Windows'
     own `\\\\?\\` prefix on a destination path that is over `MAX_WINDOWS_PATH`,
     and the copy succeeds. That is the cause fixed, not worked around.
  2. **One file could take the whole snapshot down.** `_copy_file` now records
     a `problems` entry and returns False, so anything that still will not copy
     leaves the snapshot `-INCOMPLETE` and the run exiting non-zero - an honest
     "not verified" rather than a lost week.
  3. **The failure left no record anywhere.** `cmd_backup` caught `Refused` and
     nothing else, so an `OSError` went straight out of `main()`, and under
     `pythonw.exe` a traceback goes to a console that does not exist. Every way
     out of a backup run now writes `last-run.txt` saying FAILED, into the
     destination **and** into the installed folder. `take_snapshot` also removes
     its own partial folder however it ends, and clears an older one at the
     start, so a crash cannot leave half-copied personal data in the backup
     folder for ever. Those cleanups match this tool's own
     `.partial-XXXXXXXX.partial` shape and its own `jarvis-snap-*` names, and
     nothing else.

WHERE IT LANDS - ONE DESTINATION, AND THE OWNER PICKS IT (2026-10-14)

**`folder` in `~/.openjarvis/backup.json` is the one setting.** This tool reads
that key at run time, and so does `backend/jarvis_backup.py` (which has kept its
own `.jbak` files in that folder since 2026-09-27); the desktop's Settings ->
Backups window is where the owner changes it, with Windows' own folder picker
and one approval card. Before this, the two halves of Jarvis disagreed: the
`.jbak` backups went where he chose and these snapshots went to a folder
compiled into this file, so "where are my backups" had two answers.

Read at RUN TIME, every time - not copied into the task when it is registered.
The weekly task is registered once and runs for years, so a destination baked
into its command line would have stopped following the setting the moment it
changed. `--dest` still overrides it for a hand-run.

What he gets if he has never chosen: `~/jarvis-data-snapshots`, where the first
copy of these snapshots went. It is a default, not a decision, and the folder he
picks wins over it.

SEALED BY DEFAULT (2026-10-18, audit HIGH-4)

Every snapshot is now ONE sealed `.jba` file, using the same AES-256-GCM +
Argon2id construction as the app's `.jbak` archives. The passphrase is 32 random
bytes kept in **Windows Credential Manager** under `Jarvis Backend/data backup
key`, made on the first run and never printed, never written to a file and never
sent off this PC - so the destination folder no longer matters (a sync folder,
another drive, a NAS) and a plaintext SQLite file is never left there. The cost,
said plainly: **a sealed snapshot opens only on this Windows account on this
PC**. If the profile or Credential Manager entry is lost, the snapshots cannot be
opened - the `.jbak` archives (whose recovery code the owner holds) are the
disaster-recovery path. `--plaintext` writes an old-style readable folder and is
for debugging only; it says NOT SEALED in its output and in `last-run.txt`.

The plaintext snapshots already on the PC are NOT deleted by this tool. After
the first sealed snapshot, a run NAMES every old plaintext `jarvis-snap-*`
folder still in its destination, says plainly that the encrypted `.jbak`
archives are untouched, and prints the exact one-line PowerShell that removes
them. Deleting somebody's old backups automatically is an action that waits for
the owner's own command; `last-run.txt` carries the same names and command, and
sealed/`.jbak`/`-INCOMPLETE`/`.partial` entries are never in that list.

THE ONE THING TO KNOW ABOUT A SHARED FOLDER: the `.jbak` half is encrypted
before it is written, so the app's own docstring rightly says a NordLocker or
OneDrive folder is fine for *it*. Snapshots are sealed by default now (see SEALED BY DEFAULT below), so a sync
folder receives ciphertext; before 2026-10-18 they were plain files, and any
snapshot made then is deleted by the first sealed run.
The validation refuses the places that are never right - a folder inside
`~/.openjarvis`, inside this tool's own program folder, and inside a NordLocker
locker. The locker is the one of the three that would otherwise LOOK like it
worked: a locker does not encrypt a file written while its app is closed, so a
weekly run pointed there would write the snapshot in the clear and report OK -
unlike a plain sync folder, whose trade the panel names out loud. See the
NORDLOCKER section below for the measurement. The drive is named as a note when
it is not the one Windows is on.

RULE 1 AND THE ONE THING THIS TOOL WILL NOT DO

**This tool contains no network call at all** - no `socket`, no `urllib`, no
`http`, no `requests`, and no import of any of them. It reads
`~/.openjarvis`, writes to the destination folder, and that is the whole of it.
Nothing is uploaded, and there is nothing in the file that could upload
anything: the claim is machine-checked by `backend/test_data_backup.py`, which
reads this module's own source and refuses the list of network modules by name.
A backup on a timer is exactly the kind of thing that quietly grows a "send it
to the cloud" option later, so the door is nailed shut here and the test is the
nail.

**It never writes into `~/.openjarvis`.** The source is opened read-only, and
both the destination and any restore target are refused if they resolve inside
the source folder (`refuse_write_inside`), so a typo cannot turn a backup into
a write over the live data. Restoring is a separate, explicit act with its own
target folder - and the target is never the live folder. Nor into the folder
this tool itself runs from: a backup kept beside the program can be replaced or
deleted with it, which is the same mistake one step out.

**A chosen folder that is gone or unwritable STOPS the run and says so.** The
folder chosen in the app must already be there: the picker can only pick a
folder that exists, so a folder that has since disappeared means a drive that
was unplugged or a folder that was deleted, and quietly re-making it would put
the backup on a path the owner never chose. The run then writes a FAILED
`last-run.txt` - in the destination when it can, and in the installed copy's own
folder when it cannot - and exits non-zero, because an unattended run with no
console has nothing else to be loud with.

ENCRYPTION - THE HALF THAT IS SAFE TO DECIDE, DECIDED

The decision about encrypting the **live** files is the owner's and has not
been made, so this tool does not touch, encrypt or move them. The archive
itself is a supported, documented option:

  * `--seal` with a passphrase (`--passphrase-env VAR` or
    `--passphrase-file FILE`) writes **one** `jarvis-snap-<stamp>.jba` file
    instead of a folder: the zip of the snapshot, sealed AES-256-GCM under a
    key stretched from the passphrase by Argon2id. The construction is
    deliberately the same as `jarvis_backup.py`'s `JBAK1` - one format for this
    project to reason about rather than two - with a different magic (`JDBA1`)
    so the two can never be mistaken for each other;
  * it needs only `cryptography`, which is **already installed** on his PC
    (50.0.2, and its `Argon2id` imports) and is already a pinned dependency for
    chat history. Nothing is downloaded. Checked rather than assumed: there is
    no 7-Zip, no GnuPG, no OpenSSL, no `age` and no WinRAR on that machine,
    NordLocker is installed but has no command line (GUI only), and
    `Compress-Archive` cannot password a file at all - so `cryptography` is the
    only safe option already present, and it is the one used;
  * if `cryptography` is missing, even the default sealed run **refuses in plain
    words** and writes nothing. It never quietly writes the data unsealed instead;
  * the default is SEALED since 2026-10-18: the timer's key is kept in Windows
    Credential Manager (not on the backup disk), so an unattended run can seal
    without a human typing anything - the construction below is unchanged and
    the key never leaves this PC. `--plaintext` exists for a deliberate
    exception; a sealed snapshot opens only on this Windows account.

NORDLOCKER - MEASURED, AND WHY A LOCKER IS REFUSED AS A DESTINATION
(2026-10-13, on this PC, read-only first and then with a probe file that was
removed afterwards)

The owner asked for the weekly snapshots to be encrypted at rest with
NordLocker, which is installed. It cannot do that job, and this is what was
measured rather than assumed:

  * **NordLocker has no service and no named driver of its own.** Nothing
    matching `nord` or `locker` appears in the service list or in
    `C:\\Windows\\System32\\drivers` (that is a search by name, so it proves the
    absence of a *named* NordLocker driver rather than of any driver at all;
    `fltmc` needs administrator and was refused). What it does ship is
    `NordLocker.CloudFilter.dll`, and its vault folder
    (`C:\\Users\\alex\\NordLocker_9019064`) is a **Windows Cloud Files
    placeholder** - `fsutil reparsepoint query` reports tag `0x9000201a`
    (hydrate-on-open) and `0x9000301a` (hydrate-on-close), the same reparse
    machinery OneDrive uses. The vault is *file names plus placeholders*, not a
    mounted encrypted volume;
  * **when the folder is not being hydrated, writes land as plaintext.** With
    NordLocker closed, a 40 MB file of a repeated ASCII marker written into
    `NordLocker_9019064\\My Files\\` **consumed 42.03 MB of free space on C:**
    (131066798080 -> 131022725120 bytes), and `fsutil reparsepoint query` said
    of that file *"The file or directory is not a reparse point"* - it was not
    a cloud placeholder at all, but an ordinary local file. Restarting
    NordLocker and waiting 20 seconds did **not** encrypt it or turn it into a
    placeholder;
  * **the same is true of a real database.** A `SQLite format 3` file written
    into the locker with NordLocker closed read back its first 16 bytes as
    `53 51 4c 69 74 65 20 66 6f 72 6d 61 74 20 33 00` and still contained its
    plaintext marker;
  * the locker folder is writable in both states - so a weekly run pointed
    there would **succeed**, write the snapshot in the clear, and report OK.
    That silent success is the whole danger, and it is why this tool refuses a
    locker destination outright (`refuse_write_into_a_locker`, called from
    `check_destination`, which every destination goes through) rather than
    warning about it;
  * NordLocker's own data is not in doubt: its `node_system_cache.db` (48 MB)
    and `crypto_identity_cache.db` begin `4b f3 31 d0...` and `de b1 23 9d...` -
    high-entropy blobs with no `SQLite format 3` header, so its cache is
    encrypted. That is the cache, not the vault folder.

So an unattended encrypted run through NordLocker is **not possible on this
PC**: unlocking a locker is a thing a person does in a window, with a password,
and at 03:00 on a Sunday nobody is there to do it. The alternative that works
unattended is Windows' own **EFS** on the snapshot folder (transparent,
per-user, key tied to the Windows account) - **already on** for the two folders
this tool writes to since 2026-10-14, and machine-checked by
`tools/check_snapshots_encrypted.py`, so the weekly run is encrypted at rest
without this tool knowing anything about EFS. **BitLocker** on the whole drive is
the other route and is the owner's to choose; `docs/DATA-BACKUP.md` writes up
what each does and does not protect against.

THE ONE LINE, AND THE TIMER

Back up now, one line, pasted into a terminal:

    python "$env:LOCALAPPDATA\\JarvisDataBackup\\jarvis_data_backup.py"

It prints where the snapshot landed in plain words - the same folder the app's
`.jbak` backups go to, unless `--dest` overrides it for this run. Set it up once
with:

    python "<a checkout>\\tools\\jarvis_data_backup.py" --install --register-task

`--install` copies this file to `%LOCALAPPDATA%\\JarvisDataBackup\\` and
`--register-task` registers the Windows task **`Jarvis Personal Data Backup`**
- weekly, Sunday 03:00, per-user, no administrator, running `pythonw.exe` so
**no window ever flashes on his screen**, and with `StartWhenAvailable` so a run
missed because the PC was asleep happens at the next opportunity instead of
never. It runs while he is signed in: that is what "per-user and no
administrator" costs, and it is the same shape as the two `Jarvis Ollama` tasks
already on that PC (measured: both are `InteractiveToken` with
`StartWhenAvailable` true), not a new invention. That is why both the line above
and the task point at the installed copy rather than at a checkout: this repository
is worked in parallel `git worktree`s, the owner's own checkout sits on
whatever branch is current, and a backup that stops happening because a branch
changed is not a backup. The installed copy is a deployment artifact, not a
second source: every manifest records the tool's own version and sha256, so a
snapshot says which build made it.

Restore is a real, testable path - to a spare folder, never over the live data:

    python "$env:LOCALAPPDATA\\JarvisDataBackup\\jarvis_data_backup.py" restore --to-temp

    python tools/jarvis_data_backup.py                      # back up now
    python tools/jarvis_data_backup.py status               # what exists, next run
    python tools/jarvis_data_backup.py verify <snapshot>    # is this one good?
    python tools/jarvis_data_backup.py restore <snapshot> --to <folder>
    python tools/jarvis_data_backup.py --install --register-task

Standard library only, plus `cryptography` (snapshots are SEALED by default).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

TOOL = "jarvis_data_backup.py"
#: Bumped by hand when the on-disk shape of a snapshot changes. Every manifest
#: carries it, so a snapshot always says which build made it.
VERSION = "1"

DEFAULT_DEST = Path(os.path.expanduser("~")) / "jarvis-data-snapshots"

#: The settings file the OTHER half of Jarvis already keeps its backup folder
#: in, and the key inside it. One file and one key on purpose: `backup.json`
#: `{"folder": ...}` is what `backend/jarvis_backup.py` reads and writes
#: (`settings_path`), what the desktop's Settings -> Backups window sets through
#: `/api/backup/folder`, and what the phone-control work is being told to use.
#: A second setting here would be a second answer to "where are my backups".
SETTINGS_NAME = "backup.json"
SETTINGS_KEY = "folder"


def default_source() -> Path:
    """Where Jarvis keeps its data: `OPENJARVIS_CONFIG_DIR`, then
    `JARVIS_CONFIG_DIR`, then `~/.openjarvis`.

    The same two variables, in the same order, that `jarvis_backup.py` and
    `jarvis_framework.py` already use - so this backs up the folder Jarvis is
    actually using rather than a guess that happens to be right today. Under
    the scheduled task neither variable is set and it is `~/.openjarvis`."""
    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
        value = os.environ.get(name)
        if value:
            return Path(os.path.expanduser(value))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def settings_file() -> Path:
    """`backup.json` in the folder Jarvis keeps its settings in - the file the
    app's own backup feature reads its destination from. Read, never written:
    this tool must not change a setting the owner set in the app."""
    return default_source() / SETTINGS_NAME


def chosen_destination():
    """The folder the owner chose in Jarvis (Settings, Backups) - the `folder`
    key of `backup.json` - or None when he has never chosen one.

    Read at RUN TIME, every run. The weekly task is registered once and runs for
    years, so a destination read once and written into the task would stop
    following the setting the moment it changed. A file that is missing, is not
    JSON, is not an object or holds a folder that is not a string is "he has not
    chosen one" - never a crash and never a guess."""
    try:
        raw = json.loads(settings_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    value = raw.get(SETTINGS_KEY)
    if isinstance(value, str) and value.strip():
        return Path(value.strip())
    return None


#: Where the key that seals every snapshot is kept: Windows Credential
#: Manager, under its own name - the SAME store `jarvis_token_store.WindowsStore`
#: uses for the pairing token and the chat-history key. This tool opens it with
#: ctypes (standard library) so the installed single file needs no backend
#: import, and the key never leaves this PC.
BACKUP_KEY_TARGET = "Jarvis Backend/data backup key"

#: Tests replace this with `factory(target) -> object with read()/write()` so a
#: suite never touches the real Credential Manager (the same seam
#: `jarvis_token_store._STORE_FACTORY` uses).
KEY_STORE = None

SNAP_PREFIX = "jarvis-snap-"
INCOMPLETE = "-INCOMPLETE"
MANIFEST = "manifest.json"
README = "README.txt"
SEAL_SUFFIX = ".jba"
#: `jarvis-snap-YYYYmmdd-HHMMSS`, an optional `-N` for two snapshots made in the
#: same second, an optional `-INCOMPLETE`, and an optional `.jba` when sealed.
SNAP_RE = re.compile(r"^jarvis-snap-(\d{8}-\d{6})(?:-(\d+))?(-INCOMPLETE)?(\.jba)?$")
STAMP_FMT = "%Y%m%d-%H%M%S"

#: The newest snapshots kept. Weekly, so about a month - see the docstring.
KEEP = 4
#: A crashed run's leftovers, and failed snapshots, are cleared after this long:
#: long enough to look at a failure, short enough not to pile up.
STALE_DAYS = 7
#: A folder bigger than this is not copied; it is named in the manifest instead
#: so nothing is dropped in silence. No folder here is near it today (the
#: largest kept one is voice/ at 0.2 MB).
MAX_DIR_BYTES = 256 * 1024 * 1024

#: The path length past which this tool stops trusting Windows with a plain
#: path. MAX_PATH is 260 counting the terminating NUL, and long paths are
#: switched off on this PC (`LongPathsEnabled = 0`, read from the registry,
#: 2026-11-04) - but the exact ceiling is not one number: measured that day, a
#: 260-character file destination failed with `WinError 3`, a 259-character
#: folder path failed with `WinError 206`, and a 235-character destination
#: worked. It also moves with the length of the last name, because a single
#: component has its own ceiling. So this is a deliberate margin below the
#: smallest of those, not a measurement sitting on an edge: a `\\\\?\\` prefix on
#: a path that would have been fine anyway costs nothing, while a path one
#: character over the line costs a silent week's backup. See `_long_path`.
MAX_WINDOWS_PATH = 240

#: The build folder a snapshot is made in, exactly as `tempfile.mkdtemp` names
#: it: `.partial-XXXXXXXX.partial`. Matched by this shape and no other, so a
#: `.something.partial` belonging to some other program is never deleted here.
PARTIAL_RE = re.compile(r"^\.partial-[a-z0-9_]{4,16}\.partial$")

#: A `.partial` folder older than this is a crashed run's leftover. A real run
#: takes seconds (5.8 MB of data on 2026-11-04) and the weekly task's own limit
#: is one hour, so two hours cannot be a run that is still going.
PARTIAL_STALE_SECONDS = 2 * 3600

#: Folders deliberately not copied, with the reason that goes into the manifest.
#: `voice-models` is 1.14 GB of downloadable engine files, `models` is a 64 MB
#: Hugging Face cache for the embedding model, and `logs` is 13 MB of daily
#: diagnostics - one day of it alone is 10.8 MB. None is the owner's data;
#: `audit.db` is where the audit trail proper lives and it IS backed up.
EXCLUDED_DIRS = {
    "voice-models": "downloaded voice engines, re-downloadable (1.14 GB)",
    "models": "a downloaded embedding-model cache, re-downloadable (64 MB)",
    "logs": "daily diagnostic logs, not data (13 MB)",
    "__pycache__": "compiled bytecode, rebuilt from source",
}

SEAL_MAGIC = b"JDBA1"
ARGON_LANES = 4
ARGON_MEMORY_KIB = 64 * 1024
ARGON_ITERATIONS = 3
KEY_LEN = 32
SALT_LEN = 16
NONCE_LEN = 12
SEAL_HEADER = 1 + 4 + 4  # lanes, memory KiB, iterations (the rest is salt+nonce)

TASK_NAME = "Jarvis Personal Data Backup"
TASK_DAY = "SUN"
TASK_AT = "03:00"

#: What the task says about itself, shown in Task Scheduler's own window and in
#: `schtasks /Query /V`. Written for whoever finds this task in a year: it says
#: what runs, where the output lands, and - the part that is easy to get wrong -
#: **that the snapshot is not encrypted**, so nobody mistakes it for the locked
#: `.jbak` archive the app's own button makes. See the NORDLOCKER section of the
#: module docstring for why the weekly run cannot be sealed by itself.
TASK_DESCRIPTION = (
    "Weekly verified snapshot of the owner's personal Jarvis data "
    "(~/.openjarvis), taken by tools/jarvis_data_backup.py. "
    "Lands in the backup folder as plain files, newest 4 kept. "
    "NOT encrypted: an unattended run has no passphrase, and NordLocker does not "
    "encrypt anything while its app is closed (measured 2026-10-13 - see "
    "docs/DATA-BACKUP.md). For the encrypted copy, run the tool with --seal by hand.")

#: A NordLocker vault folder, as it appears on Windows:
#: `C:\Users\<user>\NordLocker_9019064`. See `refuse_write_into_a_locker` - and
#: the module docstring's NORDLOCKER section - for why this tool refuses one
#: rather than writing into it.
LOCKER_DIR = re.compile(r"^nordlocker_\d+$", re.IGNORECASE)


class Refused(Exception):
    """This cannot go ahead; the message is plain words for the owner."""


# ---------------------------------------------------------------------------
#   Small helpers
# ---------------------------------------------------------------------------


def _force_long(path) -> str:
    """`_long_path`, but the `\\\\?\\` prefix is ALWAYS added on Windows.

    Needed wherever Windows is going to build its own longer strings from the
    one it is handed. `shutil.rmtree` and `os.walk` both descend by joining, so
    a SHORT root over a deep tree still has to be prefixed: without it the
    descent stops at the first path past the limit, and `os.walk` reports
    nothing while `rmtree(ignore_errors=True)` leaves the tree behind. That is
    the difference between "the snapshot was sealed" and "the plaintext copy is
    still there", so it is not a detail.
    """
    if os.name != "nt":
        return os.fspath(path)
    text = os.fspath(path)
    if text.startswith("\\\\?\\"):
        return text
    absolute = os.path.abspath(text)
    if absolute.startswith("\\\\"):
        return "\\\\?\\UNC\\" + absolute[2:]
    return "\\\\?\\" + absolute


def _long_path(path) -> str:
    """`path` as text Windows can open even when it is longer than MAX_PATH.

    With `LongPathsEnabled = 0` - the default, and this PC's setting - Windows
    refuses a path over about 259 characters, and the refusal is not the
    obvious one: `shutil.copy2` goes through `CopyFile2`, which reports
    `FileNotFoundError [WinError 3] The system cannot find the path specified`
    for a destination that is simply too long, and `os.mkdir` reports
    `[WinError 206]`. Both read like a missing folder or a bad name. That is the
    whole of the 2026-11-01 failure: `~/.openjarvis/apps/.../desugar_graph/
    .../graph.bin` is 235 characters where it lives and 274 once it is under the
    destination's `.partial-XXXXXXXX.partial` folder, so the copy died 12 files
    into 339 and took the run with it.

    `\\\\?\\` is Windows' own way of saying "do not apply the limit to this
    one". Windows also stops normalising the rest of the string after it, which
    is why an over-long path is made absolute first: a `.`/`..` segment or a
    forward slash is not understood on that side of the prefix.

    A path that already fits is returned exactly as it was given, so nothing
    about the ordinary case changes - which is what keeps every other file in
    this tool (and its whole test suite) on the code path it was on before.
    """
    text = os.fspath(path)
    if os.name != "nt" or len(text) <= MAX_WINDOWS_PATH:
        return text
    if text.startswith("\\\\?\\"):
        return text
    absolute = os.path.abspath(text)
    if absolute.startswith("\\\\"):
        return "\\\\?\\UNC\\" + absolute[2:]
    return "\\\\?\\" + absolute


def sha256_file(path: Path) -> str:
    """The file's sha256, read in 1 MiB blocks - a snapshot of these sizes is
    a fraction of a second, and nothing is ever held in memory whole."""
    h = hashlib.sha256()
    with open(_long_path(path), "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _resolve(path) -> Path:
    """A real, comparable absolute path. `resolve()` alone would follow a
    symlink into the live folder and let a destination outside it pass a check
    that meant to stop it, so the resolved form is what every guard uses."""
    return Path(os.path.abspath(str(Path(path).expanduser())))


def is_inside(child, parent) -> bool:
    """Is `child` the same as `parent`, or inside it? Windows paths are
    case-insensitive, so the comparison is too."""
    c, p = _resolve(child), _resolve(parent)
    if c == p:
        return True
    try:
        c.relative_to(p)
        return True
    except ValueError:
        return False


def refuse_write_inside(target, source) -> Path:
    """`target` as a Path, or Refused when writing there would write into the
    live data. THE guard the brief asks for: this tool never writes into
    `~/.openjarvis`, and this is what makes that true rather than intended.
    A backup inside the thing being backed up is not a backup."""
    t = _resolve(target)
    if is_inside(t, source):
        raise Refused(
            f"{t} is inside {_resolve(source)}, the folder Jarvis is using right now - "
            f"a backup inside the thing being backed up is not a backup. Nothing was "
            f"written there and nothing will be. Choose a folder outside it in Jarvis "
            f"(Settings, Backups); with nothing chosen at all, this tool's own default "
            f"is {DEFAULT_DEST}")
    return t


def refuse_write_into_a_locker(target) -> Path:
    """`target` as a Path, or Refused when it is inside a NordLocker locker.

    Measured on the owner's PC, 2026-10-13 - the whole of the reason is in the
    module docstring's NORDLOCKER section - so the short version is here: a
    NordLocker vault folder is a Windows Cloud Files placeholder, not a locked
    disk, and with the app closed a file written into it lands on the disk as
    ordinary plaintext, is NOT encrypted when the app next starts, and reads
    back word for word with nothing but the path.

    The weekly task runs unattended at 03:00, so that is exactly the state it
    would be writing in - and it would look like a success, because the write
    really does succeed. A backup that reports OK and is secretly readable is
    the one outcome this tool must never produce, so a locker destination is
    refused rather than warned about, and the refusal says what to do instead.
    """
    t = _resolve(target)
    for part in t.parts:
        if LOCKER_DIR.match(part):
            raise Refused(
                f"{t} is inside a NordLocker locker. A locker only encrypts a file "
                f"while the NordLocker app is running and unlocked - with it closed, "
                f"files written here are left on the disk as ordinary readable files, "
                f"and NordLocker does not encrypt them afterwards. The weekly task "
                f"runs with no one there to unlock anything, so it would write your "
                f"data out in the clear and still report success. Nothing was written "
                f"there. Choose a folder outside the locker, such as {DEFAULT_DEST}, "
                f"and if you want the archive itself protected use --seal with a "
                f"passphrase (see docs/DATA-BACKUP.md).")
    return t


def program_folder() -> Path:
    """The folder this tool's own program lives in - the installed copy under
    `%LOCALAPPDATA%\\JarvisDataBackup`, or the `tools/` folder of a checkout it
    is being run from. There is exactly one honest answer and this is it: the
    copy that is executing is in that folder by definition."""
    try:
        return Path(__file__).resolve().parent
    except Exception:
        return Path.cwd()


def check_destination(dest, source) -> Path:
    """The destination as a Path, or Refused with a sentence. EVERY path that
    writes goes through here, so no caller can route round it:

      * never inside the folder Jarvis is using right now (`refuse_write_inside`);
      * never inside this tool's own program folder - a backup kept beside the
        program can be replaced or deleted with it.

    Existence and writability are NOT checked here, on purpose: the built-in
    default folder is created on a first run, and a hand-run `--dest` is a
    scratch folder that may not exist yet. `check_chosen_folder` is the strict
    half, for the folder the owner picked in the app."""
    t = refuse_write_inside(dest, source)
    # ...and never into a locker, where the file would be written in the clear
    # while the folder's whole promise is that it is encrypted. Every
    # destination this tool writes to comes through here - `--dest`, the folder
    # chosen in the app and the built-in default alike - which is why this is
    # the one place the locker rule has to be. See
    # `refuse_write_into_a_locker` and the module docstring's NORDLOCKER
    # section. `record_failed_run` calls it too, for the note it writes after a
    # refusal: that note's own mkdir must not create the locker path.
    refuse_write_into_a_locker(t)
    program = program_folder()
    if is_inside(t, program):
        raise Refused(
            f"{t} is inside {program}, which is where this tool's own program "
            f"lives. A backup kept in the program folder is lost with the program: "
            f"choose another folder in Jarvis (Settings, Backups)")
    return t


def can_write(folder: Path) -> bool:
    """Whether a file can actually be created in `folder`.

    This is the only honest test on Windows, where a *folder's* "read-only"
    attribute means something else entirely and tells you nothing. One empty
    file with this process's id in its name, removed at once; nothing else in
    the folder is touched, and a folder that refuses it is reported rather than
    written into anyway."""
    probe = folder / f".jarvis-write-test-{os.getpid()}"
    try:
        probe.write_bytes(b"")
    except OSError:
        return False
    try:
        probe.unlink()
    except OSError:
        pass
    return True


def drive_note(folder: Path) -> str:
    """A sentence to show the owner when the folder is not on the drive Windows
    is on, and "" when it is (or when this is not Windows).

    A note, not a refusal: another disk, a USB stick or a memory card is a
    perfectly good place for a backup. But a backup on a drive that gets
    unplugged is a backup that stops happening, and the owner is the only one
    who knows which kind of drive it is."""
    if os.name != "nt":
        return ""
    try:
        here = (folder.drive or "").rstrip("\\/").upper()
        system = (os.environ.get("SystemDrive") or "C:").rstrip("\\/").upper()
    except Exception:
        return ""
    if not here or here == system:
        return ""
    return (f"this folder is on drive {here}, not the drive Windows is on ({system})")


def check_chosen_folder(path, source) -> tuple:
    """The folder the owner chose in the app, or Refused with plain words.

    Returns `(the folder, a note to show him)`. This is the strict half of the
    destination rules and applies only to a folder he picked:

      * **it must be there.** The app's picker can only pick a folder that
        exists, so a folder that has since gone means a drive was unplugged or
        the folder was deleted - and re-making it would quietly put the backup
        somewhere he never chose;
      * **Jarvis must be able to write into it** - one empty probe file,
        removed at once;
      * never inside `~/.openjarvis`, never inside this tool's own program
        folder;
      * a folder on a drive that is not the one Windows is on is allowed, and
        comes back with a note saying so. It is his drive; only he knows whether
        it stays plugged in.
    """
    p = _resolve(path)
    if not p.is_dir():
        raise Refused(
            f"{p} is not a folder on this PC any more, so the weekly backup has "
            f"nowhere to put a snapshot and DID NOT run. Nothing was written. If it is "
            f"a drive or a card, plug it back in; otherwise open Jarvis, Settings, "
            f"Backups and choose the folder again")
    if p.parent == p:
        # The app's own check (`jarvis_documents.check_folder`) refuses a drive's
        # top for the same reason, so a folder set there cannot reach this tool -
        # but a hand-edited backup.json can, and every file on a whole drive is
        # not a backup folder.
        raise Refused(
            f"{p} is the top of a whole drive, so your backups would be mixed in with "
            f"everything else on it. Choose a folder of its own in Jarvis (Settings, "
            f"Backups)")
    p = check_destination(p, source)
    if not can_write(p):
        raise Refused(
            f"Jarvis cannot write into {p} - the empty test file it tried to create "
            f"there was refused (a full disk, or a folder only another account may "
            f"write to). The weekly backup DID NOT run and nothing was written. Choose "
            f"a folder you can write to, in Jarvis, Settings, Backups")
    return p, drive_note(p)


def destination(dest=None, source=None) -> tuple:
    """`(where this run writes, a note to show)`, in this order:

      1. `--dest`, the hand-run override. Taken as given - it may be a scratch
         folder that does not exist yet, and it is created - but still checked
         against the two places a backup must never go;
      2. **the folder the owner chose in Jarvis, Settings, Backups**, read from
         `backup.json` at run time and validated strictly by
         `check_chosen_folder`. This is the one that makes the weekly task
         follow the setting;
      3. `DEFAULT_DEST`, this tool's own default, created if it is missing -
         what a PC where he has never chosen a folder gets.

    Raises Refused with a sentence when the destination is a place a backup must
    never go, or when the chosen folder is gone or unwritable."""
    source = _resolve(source or default_source())
    if dest:
        return check_destination(dest, source), ""
    chosen = chosen_destination()
    if chosen is not None:
        return check_chosen_folder(chosen, source)
    return check_destination(DEFAULT_DEST, source), ""


def older_snapshots_elsewhere(dest) -> list:
    """Snapshots still sitting in the built-in default folder, when this run is
    writing somewhere else. `[{"folder", "count", "newest"}]`.

    Kept, and said out loud, rather than moved or deleted: they are real backups
    of real data, retention only ever looks in the folder the run itself is
    writing to, and changing the destination must not silently empty the old
    folder or make its snapshots invisible."""
    default = _resolve(DEFAULT_DEST)
    if dest is None or _resolve(dest) == default or not default.is_dir():
        return []
    rows = [r for r in list_snapshots(default) if not r["incomplete"]]
    if not rows:
        return []
    return [{"folder": default, "count": len(rows),
             "newest": time.strftime("%Y-%m-%d %H:%M", time.localtime(rows[0]["at"]))}]


def old_plaintext_snapshots(dest) -> list:
    """The OLD PLAINTEXT snapshot folders still in `dest`, as names.

    NOT deleted here, deliberately (Gemini's ruling on HIGH-4). The owner's PC
    holds plaintext snapshots taken before this change; deleting another
    person's backups automatically, even old copies, is the kind of action that
    needs the owner's hand on the command. The run NAMES them, says what they
    are, and prints the exact one-line PowerShell that removes them - after the
    owner has seen a sealed snapshot and knows the encrypted `.jbak` archives
    remain untouched. Sealed files, `-INCOMPLETE` entries and `.partial`
    folders are not in this list."""
    folder = Path(dest)
    out = []
    for row in list_snapshots(folder):
        if not row["sealed"] and row["path"].is_dir():
            out.append(row["name"])
    return out


def plaintext_delete_command(folder, names) -> str:
    """The exact one-line PowerShell that removes those old folders.

    Shown, never run: `-LiteralPath` so a name can never be taken as a pattern,
    `-Recurse -Force` for the folder, and one line because the owner pastes it.
    """
    if not names:
        return ""
    paths = " , ".join(f"'{(Path(folder) / n).as_posix()}'" for n in names)
    return f"Remove-Item -LiteralPath @({paths}) -Recurse -Force"


#: ACEs that are the owner's own account (or the OS itself) - everything else
#: can read the live data folder and is named as a problem. Windows profile
#: folders normally carry SYSTEM, Administrators and the owner only.
_ACL_ALLOWED_HINTS = ("nt authority\\system", "creator owner", "owner rights")


def acl_problems_from_icacls(text: str, user: str | None = None) -> list:
    """ACEs in `icacls <folder>` output that are NOT the owner/SYSTEM/Admins.

    Audit DATA D2 (2026-10-18): `~/.openjarvis` holds the personal databases in
    the clear, so "only this Windows account can read it" is part of the threat
    model. A folder inherited from somewhere else can carry `Everyone:(R)` or
    `BUILTIN\\Users:(RX)`; nothing in the app would ever say so. Returns a list of
    plain problem strings (empty = clean). Pure text parsing, so the checker can
    be tested without a Windows ACL.
    """
    user = (user or os.environ.get("USERNAME") or "").strip().lower()
    problems = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        m = re.match(r"^(.+?):((?:\([^)]*\))+)\s*$", line)
        if not m:
            continue
        who, perms = m.group(1).strip(), m.group(2)
        low = who.lower()
        if "successfully processed" in low or "failed processing" in low:
            continue
        allowed = any(hint in low for hint in _ACL_ALLOWED_HINTS)
        if not allowed and "\\administrators" in low:
            allowed = True
        if not allowed and user and (low == user or low.endswith("\\" + user)):
            allowed = True
        if not allowed:
            problems.append(f"{who} has {perms}")
    return problems


def acl_problems(source) -> list:
    """Run the ACL read on `source` - [] when it cannot be read (never a reason
    to fail a backup), the problems otherwise."""
    if os.name != "nt":
        return []
    try:
        done = subprocess.run(["icacls", str(source)], capture_output=True,
                              text=True, errors="replace", timeout=15)
    except Exception:
        return []
    return acl_problems_from_icacls(done.stdout)


#: The first 16 bytes of every ordinary SQLite file. A database Atlas has LOCKED
#: (backend/jarvis_sealed_db.py, SQLCipher) starts with random-looking bytes.
SQLITE_HEADER = b"SQLite format 3\x00"

try:                                    # the lock library; only locked files need it
    import sqlcipher3.dbapi2 as _cipher
except Exception:                       # noqa: BLE001 - not installed on this Python
    _cipher = None

#: Both libraries' errors. SQLCipher's are NOT subclasses of sqlite3's.
DB_ERRORS = ((sqlite3.DatabaseError,) if _cipher is None
             else (sqlite3.DatabaseError, _cipher.DatabaseError))


class LockedDatabase(sqlite3.DatabaseError):
    """A locked database that cannot be opened here; the text says why."""


def is_locked_db(path) -> bool:
    """True for a file that is not an ordinary (or empty) SQLite file. The same
    16-byte test the backend uses: no key and no library needed."""
    try:
        with open(_long_path(path), "rb") as fh:
            head = fh.read(16)
    except OSError:
        return False
    return head not in (b"", SQLITE_HEADER)


def lock_key_target(path) -> str:
    """The Credential Manager entry that opens the locked database `path`: the
    names `jarvis_sealed_db.target_for` uses (backend/test_data_backup.py checks
    that the two agree)."""
    return f"Jarvis Backend/{Path(path).stem.lower()} key"


def _connect_locked(path, timeout: float):
    import base64
    name = Path(path).name
    if _cipher is None:
        raise LockedDatabase(f"{name} is locked and this Python has no lock library "
                             f"(sqlcipher3), so it cannot be checked")
    target = lock_key_target(path)
    try:
        store = KEY_STORE(target) if KEY_STORE is not None else _CredStore(target)
        key = base64.b64decode((store.read() or "").strip(), validate=True)
    except Exception as exc:            # noqa: BLE001 - no key is one plain answer
        raise LockedDatabase(f"{name} is locked and its key could not be read "
                             f"({type(exc).__name__})") from None
    if len(key) != 32:
        raise LockedDatabase(f"{name} is locked and its key is not on this PC")
    conn = _cipher.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True,
                           timeout=timeout)
    try:
        conn.execute('PRAGMA key = "x\'%s\'"' % key.hex())
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except _cipher.DatabaseError:
        conn.close()
        raise LockedDatabase(f"{name} is damaged, or is locked with a key this PC "
                             f"does not have") from None
    return conn


def _connect_ro(path, timeout=30.0) -> sqlite3.Connection:
    """A read-only connection with a long busy timeout. Read-only means a bug
    here cannot write to the live database; the timeout is what makes a
    database another process is writing to settle instead of failing.

    A database Atlas has locked is opened with its own key (2026-12-23). Until
    then every locked file was "not a database" to this tool, so each weekly
    run after a lock was INCOMPLETE and held no copy of that file at all."""
    if is_locked_db(path):
        conn = _connect_locked(path, timeout)
        conn.execute(f"PRAGMA busy_timeout={int(timeout * 1000)}")
        return conn
    conn = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True,
                           timeout=timeout)
    conn.execute(f"PRAGMA busy_timeout={int(timeout * 1000)}")
    return conn


def read_shape(conn: sqlite3.Connection) -> dict:
    """{table: row count} for every real table, read through SQLite - which
    folds in the write-ahead log, so this is the LIVE shape and not the shape
    of the .db file on its own. A table whose count cannot be read is None
    (a virtual table, say), and None is compared as "cannot tell", never as 0.
    """
    shape: dict = {}
    names = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
        "ORDER BY name")]
    for name in names:
        try:
            shape[name] = conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
        except DB_ERRORS:
            shape[name] = None
    return shape


def total_rows(shape: dict) -> int:
    return sum(v for v in shape.values() if isinstance(v, int))


# ---------------------------------------------------------------------------
#   The snapshot itself
# ---------------------------------------------------------------------------


def snapshot_db(src: Path, dest: Path, timeout: float = 30.0) -> dict:
    """One consistent copy of `src` at `dest`. Returns
    {"method", "source_shape", "shape", "integrity", "problems", "notes"}.

    `VACUUM INTO` first - SQLite's own "write me a fresh single-file copy",
    safe while Jarvis keeps writing, with the write-ahead log folded in. The
    online backup API is the fallback, for the case where VACUUM INTO refuses
    (it needs a moment of quiet and its own SQLite floor of 3.27).

    `notes` and `problems` are kept apart on purpose: falling back to the other
    method and succeeding anyway is a note, and a note must not mark a
    perfectly good snapshot incomplete.
    """
    out = {"method": "", "source_shape": {}, "shape": {}, "integrity": "",
           "problems": [], "notes": [], "bytes": 0, "sha256": ""}
    if dest.exists():
        dest.unlink()
    try:
        conn = _connect_ro(src, timeout)
    except DB_ERRORS as exc:
        out["problems"].append(f"the live database cannot be opened ({exc})")
        return out
    try:
        try:
            out["source_shape"] = read_shape(conn)
        except DB_ERRORS as exc:
            # One unreadable file must never abort the whole backup: it is
            # named, reported, and the rest of the databases are still taken.
            out["problems"].append(f"the live database cannot be read ({exc})")
            return out
        try:
            conn.execute("VACUUM INTO ?", (str(dest),))
            out["method"] = "vacuum_into"
        except DB_ERRORS as exc:
            if is_locked_db(src):
                # The other method would write the copy with no lock on it.
                if dest.exists():
                    dest.unlink()
                out["problems"].append(f"the locked database could not be copied ({exc})")
                return out
            out["notes"].append(f"VACUUM INTO refused ({exc}); used the online backup API")
            if dest.exists():
                dest.unlink()
            try:
                target = sqlite3.connect(str(dest))
                try:
                    conn.backup(target)
                finally:
                    target.close()
                out["method"] = "online_backup"
            except DB_ERRORS as exc2:
                out["problems"].append(f"the online backup API refused too ({exc2})")
                return out
    finally:
        conn.close()

    # Everything below is read back OUT of the snapshot, never trusted from
    # the copy above: an unwritten or half-written file is a file that does not
    # open, and this is where that is found.
    check = verify_db_file(dest, out["source_shape"])
    out["problems"].extend(check["problems"])
    out["shape"] = check["shape"]
    out["integrity"] = check["integrity"]
    if dest.is_file():
        out["bytes"] = dest.stat().st_size
        out["sha256"] = sha256_file(dest)
    return out


def verify_db_file(path: Path, expect_shape=None) -> dict:
    """Open `path` and check it is a working database. Returns
    {"shape", "integrity", "problems"}.

    Three things are demanded of it, and each is a real failure this project
    has already seen a copy commit:
      * it opens at all, and `PRAGMA integrity_check` says `ok`;
      * it has the same SET of tables the live database had - the empty-shell
        case, `agents.db` with 0 tables where the live one had 6, is caught
        here and nowhere else;
      * no table holds fewer rows than the live one did. `>=` and not `==`
        because Jarvis may write during the second this takes, and a snapshot
        that is NEWER than the reading is not a broken snapshot.
    """
    out = {"shape": {}, "integrity": "", "problems": []}
    try:
        conn = _connect_ro(path)
    except DB_ERRORS as exc:
        out["problems"].append(f"the snapshot cannot be opened at all ({exc})")
        return out
    try:
        try:
            out["integrity"] = str(conn.execute("PRAGMA integrity_check").fetchone()[0])
            if out["integrity"] != "ok":
                out["problems"].append(f"integrity_check said {out['integrity']!r}, not 'ok'")
        except DB_ERRORS as exc:
            out["problems"].append(f"integrity_check could not run ({exc})")
        try:
            out["shape"] = read_shape(conn)
        except DB_ERRORS as exc:
            out["problems"].append(f"the snapshot's tables cannot be read ({exc})")
    finally:
        conn.close()

    if expect_shape is not None:
        was, now = set(expect_shape), set(out["shape"])
        if was != now:
            missing = sorted(was - now)
            extra = sorted(now - was)
            detail = []
            if missing:
                detail.append("missing " + ", ".join(missing))
            if extra:
                detail.append("unexpected " + ", ".join(extra))
            out["problems"].append(
                f"the snapshot's tables do not match the live database's "
                f"({len(now)} vs {len(was)}; {'; '.join(detail)})")
        for name, count in expect_shape.items():
            if count is None:
                continue
            got = out["shape"].get(name)
            if isinstance(got, int) and got < count:
                out["problems"].append(
                    f"{name} holds {got} rows where the live database held {count}")
    return out


def _mkdirs(folder: Path) -> None:
    """`mkdir -p` for a folder that may itself be past MAX_PATH - the folders
    under a deep path are as long as the file that goes in them, so they need
    the same `\\\\?\\` treatment the file does."""
    Path(_long_path(folder)).mkdir(parents=True, exist_ok=True)


def _walk_files(root, errors: list | None = None) -> list:
    """Every file under `root`, as `(a path Windows can open, a relative name)`.

    `os.walk` started from a `\\\\?\\` root keeps the prefix on everything it
    yields, so a folder holding paths past MAX_PATH can still be walked.
    `Path.rglob` cannot: it builds its own strings as it descends and stops
    part-way down. That is not hypothetical - it is how the FIRST rehearsal of
    the 2026-11-04 fix still failed, because the copy succeeded and then sealing
    could not read back the files it had just written.

    A folder that cannot be listed is appended to `errors` when a list is given,
    rather than skipped in silence: a backup that quietly leaves a folder out is
    the thing this whole file is written to prevent.
    """
    base = _force_long(root)

    def _failed(exc):
        if errors is not None:
            errors.append(exc)

    out = []
    for dirpath, _dirnames, filenames in os.walk(base, onerror=_failed):
        for name in filenames:
            full = os.path.join(dirpath, name)
            out.append((Path(full), Path(os.path.relpath(full, base)).as_posix()))
    out.sort(key=lambda pair: pair[1])
    return out


def _copy_file(src: Path, dest: Path, manifest: dict, arcname: str) -> bool:
    """Copy one file into the partial folder, and record it in the manifest.

    Returns False - with a `problems` entry, never an exception - when this one
    file cannot be copied. **A single file that will not copy must not take the
    whole snapshot down.** That is exactly how the weekly run died on
    2026-11-01: one destination path 274 characters long raised
    `FileNotFoundError`, nothing caught it, `pythonw.exe` printed the traceback
    to a console it does not have, and four weeks went by with the folder still
    saying `OK` from 2026-10-25.

    A problem recorded here makes the snapshot `-INCOMPLETE` and the run exit
    non-zero, which is the honest report: it was not verified, so it is not
    called one."""
    try:
        _mkdirs(dest.parent)
        shutil.copy2(_long_path(src), _long_path(dest))
        manifest["files"][arcname] = {"bytes": os.path.getsize(_long_path(dest)),
                                      "sha256": sha256_file(dest)}
        return True
    except OSError as exc:
        manifest["problems"].append(f"{arcname}: could not be copied ({exc})")
        return False


def _snapshot_into(src: Path, dest: Path, manifest: dict, arcname: str,
                   timeout: float = 30.0) -> dict:
    """`snapshot_db` with one retry, written into the manifest under `arcname`.
    The caller decides what a problem means."""
    attempt, result = 0, None
    while attempt < 2:
        attempt += 1
        result = snapshot_db(src, dest, timeout)
        if not result["problems"]:
            break
        # One retry, against a FRESH reading of the live database: the
        # usual cause is Jarvis deleting a row between the reading and the
        # copy, which a second try settles.
        time.sleep(0.2)
    manifest["databases"][arcname] = {
        "method": result["method"], "integrity": result["integrity"],
        "rows": total_rows(result["shape"]), "tables": result["shape"],
        "source_rows": total_rows(result["source_shape"]),
        "bytes": result["bytes"], "sha256": result["sha256"],
        "attempts": attempt,
    }
    for note in result["notes"]:
        manifest["notes"].append(f"{arcname}: {note}")
    return result


#: Databases Atlas keeps in a folder of its own. They get the same consistent
#: copy as the ones at the top level (2026-12-23): copying the file and its log
#: one after the other while Atlas writes can catch the two out of step.
NESTED_DATABASES = ("medical/health.db", "privacy/tracker.db")


def _copy_dir(src: Path, dest: Path, manifest: dict, arcname: str) -> None:
    unreadable: list = []
    try:
        entries = _walk_files(src, unreadable)
        size = sum(f.stat().st_size for f, _rel in entries)
    except OSError as exc:
        # Unreadable rather than uncopyable - a folder that cannot even be
        # listed is one more problem to report, not a reason to lose the other
        # twenty-one databases.
        manifest["problems"].append(f"{arcname}: could not be read ({exc})")
        return
    for exc in unreadable:
        manifest["problems"].append(f"{arcname}: part of it could not be listed ({exc})")
    if size > MAX_DIR_BYTES:
        manifest["excluded"].append(
            {"path": arcname, "bytes": size,
             "why": f"larger than {MAX_DIR_BYTES // (1024 * 1024)} MB"})
        return
    done: set = set()
    for f, rel in entries:
        name = f"{arcname}/{rel}"
        if name in NESTED_DATABASES:
            _mkdirs((dest / rel).parent)
            result = _snapshot_into(f, dest / rel, manifest, name)
            manifest["problems"].extend(f"{name}: {p}" for p in result["problems"])
            done.update((name, name + "-wal", name + "-shm", name + "-journal"))
    for f, rel in entries:
        if f"{arcname}/{rel}" not in done:
            _copy_file(f, dest / rel, manifest, f"{arcname}/{rel}")


def take_snapshot(source=None, dest=None, *, keep: int = KEEP, passphrase=None,
                  timeout: float = 30.0, now: float | None = None,
                  dest_note: str = "") -> dict:
    """Take, verify, keep. Returns a result dict - {"name", "path", "manifest",
    "problems", "removed", "sealed", "ok"} - and never raises for a database
    that merely failed its checks; that is reported in `problems` with `ok`
    False, and the snapshot is kept as `-INCOMPLETE` so it can be looked at.

    `dest_note` is a sentence about the destination worth keeping - currently
    "this folder is on another drive" - written into `last-run.txt`, because an
    unattended run has no console for a printed warning to be read on."""
    source = _resolve(source or default_source())
    if not source.is_dir():
        raise Refused(f"{source} is not a folder, so there is nothing to back up")
    if dest:
        dest = check_destination(dest, source)
    else:
        # No destination named: the same three-step rule the command line uses,
        # so a caller that does not name one still honours the folder the owner
        # chose in the app rather than a second, compiled-in answer.
        dest, _note = destination(None, source)
    dest.mkdir(parents=True, exist_ok=True)

    # A crashed run's own build folder is cleared FIRST, before this run makes
    # one of its own - so debris from 2026-11-01 cannot still be sitting in the
    # backup folder a year later. Only this tool's `.partial-XXXXXXXX.partial`
    # shape is touched; see `clear_stale_partials`.
    clear_stale_partials(dest)

    at = time.time() if now is None else now
    stamp = time.strftime(STAMP_FMT, time.localtime(at))
    # The folder the snapshot is BUILT in asks the filesystem for its name
    # (`tempfile.mkdtemp`), never the clock. This is not fussiness: on Windows
    # the clock only moves on the system timer tick, about 15.6 ms, and
    # `time.strftime("%Y%m%d-%H%M%S")` is good for a whole second - so a
    # hand-run and the weekly task landing together would ask for the same
    # folder, and `mkdir` would raise `FileExistsError [WinError 183]` (or,
    # with `exist_ok=True`, quietly build two half-snapshots in one folder).
    # `tools/check_same_tick_paths.py` is the check, and its own docstring has
    # the three Windows CI suites this shape really broke.
    try:
        partial = Path(tempfile.mkdtemp(prefix=".partial-", suffix=".partial", dir=dest))
    except OSError as exc:
        # `mkdtemp` cannot be given a `\\?\` name (the prefix would end up in
        # the folder it returns, and from there in the report this tool writes
        # for a person to read), so a destination already so deep that the
        # build folder cannot be created is named plainly instead of crashing.
        raise Refused(
            f"a snapshot could not be started in {dest} ({exc}). The folder is "
            f"either not writable, full, or so deep that Windows will not create "
            f"another folder inside it - choose a shorter path in Jarvis, "
            f"Settings, Backups") from None
    try:
        return _fill_snapshot(source, dest, partial, stamp=stamp, at=at, keep=keep,
                              passphrase=passphrase, timeout=timeout,
                              dest_note=dest_note)
    except BaseException:
        # Whatever went wrong, this run's own half-built folder goes with it -
        # named by the path `mkdtemp` just handed back and never by pattern, so
        # it cannot touch another run's. A failure that leaves megabytes of
        # half-copied personal data in the backup folder is exactly the failure
        # this is being fixed for, and `BaseException` rather than `Exception`
        # because a Ctrl-C or a killed task is a failure too.
        _remove(partial)
        raise


def _fill_snapshot(source, dest, partial, *, stamp, at, keep, passphrase,
                   timeout, dest_note) -> dict:
    """Build the snapshot inside `partial`, then name it, seal it and keep it.

    Split out of `take_snapshot` for one reason: so a single `try` there can
    guarantee the partial folder is cleaned up however this ends - a refusal,
    an OSError, a crash or a kill. Nothing here is different from what
    `take_snapshot` used to do inline.
    """
    manifest: dict = {
        "tool": TOOL, "tool_version": VERSION,
        "tool_sha256": sha256_file(Path(__file__)) if Path(__file__).is_file() else "",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(at)),
        "created_epoch": at, "stamp": stamp, "source": str(source),
        "sealed": bool(passphrase), "databases": {}, "files": {},
        "excluded": [{"path": d, "why": why} for d, why in sorted(EXCLUDED_DIRS.items())
                     if (source / d).is_dir()],
        "problems": [], "notes": [], "verified": False,
    }

    # --- the databases: one consistent copy each, checked by opening it again
    for src in sorted(source.glob("*.db")):
        result = _snapshot_into(src, partial / src.name, manifest, src.name, timeout)
        for problem in result["problems"]:
            manifest["problems"].append(f"{src.name}: {problem}")
        if result["problems"] and is_locked_db(src) and not (partial / src.name).exists():
            # Locked, and this Python could not open it. An unchecked copy of the
            # files, still locked, beats no copy; the run stays INCOMPLETE.
            for side in ("", "-wal"):
                raw = src.with_name(src.name + side)
                if raw.is_file():
                    _copy_file(raw, partial / raw.name, manifest, raw.name)
            manifest["notes"].append(f"{src.name}: copied as it is, still locked, "
                                     f"and not checked")

    # --- everything else at the top level, and the small data folders. The
    # `-wal`, `-shm` and `-journal` companions are already inside the snapshots
    # above; copying one would leave a stale log beside a fresh database.
    for entry in sorted(source.iterdir()):
        if entry.is_file():
            if entry.suffix in (".db",) or entry.name.endswith(("-wal", "-shm", "-journal")):
                continue
            if entry.name in (MANIFEST, README):
                continue
            _copy_file(entry, partial / entry.name, manifest, entry.name)
        elif entry.is_dir():
            if entry.name in EXCLUDED_DIRS:
                continue
            _copy_dir(entry, partial / entry.name, manifest, entry.name)

    manifest["totals"] = {
        "databases": len(manifest["databases"]),
        "database_rows": sum(d["rows"] for d in manifest["databases"].values()),
        "files": len(manifest["files"]),
        "bytes": (sum(d["bytes"] for d in manifest["databases"].values())
                  + sum(f["bytes"] for f in manifest["files"].values())),
    }
    manifest["verified"] = not manifest["problems"]

    _write_text(partial / MANIFEST, json.dumps(manifest, indent=2) + "\n")
    _write_text(partial / README, _readme(manifest))

    final_name = _place_snapshot(partial, dest, stamp, manifest["verified"])
    final = dest / final_name

    result = {"name": final_name, "path": str(final), "manifest": manifest,
              "problems": list(manifest["problems"]), "removed": [],
              "sealed": False, "ok": manifest["verified"], "keep": keep}

    if passphrase:
        sealed_path = dest / f"{final_name}{SEAL_SUFFIX}"
        try:
            _seal_folder(final, sealed_path, passphrase)
        except BaseException as exc:
            # Sealing was asked for and could not be done. A plaintext folder
            # left behind would quietly defeat the request, so it is removed:
            # nothing unsealed is ever kept in the place of a sealed backup.
            #
            # `BaseException`, not `Refused`. It used to be `Refused` only,
            # which meant a full disk, a locked destination or a bug inside
            # `_seal_folder` left the whole snapshot sitting there READABLE
            # while the run reported a failure - the one outcome a sealed
            # backup must never have. Any way of failing gets the same cleanup;
            # a clean refusal still gets the plain-words sentence.
            _remove(final)
            _remove(sealed_path)
            if not isinstance(exc, Refused):
                raise
            raise Refused(
                "the snapshot could not be sealed, so it was NOT kept - a backup you "
                "asked to be protected must not be left readable instead") from None
        _remove(final)
        if os.path.exists(_long_path(final)):
            # The sealed file is there, but the readable copy would not go. That
            # is the one state a sealed run must never pass over in silence, so
            # the run reports FAILED and names the folder. `_remove` is used
            # rather than `shutil.rmtree` because the folder being deleted can
            # itself hold paths past MAX_PATH - which is how the plaintext copy
            # would otherwise survive the run that meant to remove it.
            raise Refused(
                f"the snapshot was sealed, but the plaintext copy at {final} could "
                f"not be removed. Delete that folder before trusting this backup.")
        # The `.jba` is what retention must protect: the folder is gone.
        final_name = f"{final_name}{SEAL_SUFFIX}"
        result.update(name=final_name, path=str(sealed_path), sealed=True)

    result["removed"] = retain(dest, keep, protect=final_name, now=at)
    result["dest_note"] = dest_note
    _write_last_run(dest, result)
    return result


def _place_snapshot(partial: Path, dest: Path, stamp: str, verified: bool) -> str:
    """Give the finished snapshot its dated name, and return that name.

    The dated name is what a person reads, so it is kept - but the clock is
    only good for ONE SECOND, so a name another run already holds is skipped
    rather than written over. That is the same same-tick race the partial
    folder above avoids, one step later, and this is where it would otherwise
    delete a snapshot that had just been made. Nothing is ever removed here.

    The `-N` goes BEFORE the `-INCOMPLETE` marker, so the name still reads as
    one of ours (`SNAP_RE`) whatever happened to the run.
    """
    for n in range(1, 1000):
        name = (f"{SNAP_PREFIX}{stamp}" + ("" if n == 1 else f"-{n}")
                + ("" if verified else INCOMPLETE))
        try:
            # `os.rename`, not `Path.rename`, so the two names can be prefixed
            # for a destination past MAX_PATH. It still REFUSES when the name is
            # taken (`os.replace` would silently overwrite a snapshot), which is
            # the whole reason this loop exists.
            os.rename(_long_path(partial), _long_path(dest / name))
            return name
        except OSError:
            continue
    # A thousand snapshots inside one second is not a real state; it means the
    # destination is not writable or is full. Say so instead of losing the work.
    raise Refused(f"could not give the snapshot a name in {dest} - is the folder "
                  f"writable and is there room on the disk?")


def _readme(manifest: dict) -> str:
    """A plain-words note inside every snapshot, because the person who needs
    it will be reading it at the worst possible moment."""
    return (
        f"One backup of your Jarvis data, made {manifest['created_at']}.\n"
        f"\n"
        f"{manifest['totals']['databases']} databases "
        f"({manifest['totals']['database_rows']} rows) and "
        f"{manifest['totals']['files']} other files, copied with SQLite itself "
        f"so every one is consistent even while Jarvis was running.\n"
        f"\n"
        f"Every database in here was opened and checked when this was made, and "
        f"the check result is in {MANIFEST}.\n"
        f"\n"
        f"TO PUT IT BACK: do not copy these files over your live data by hand. "
        f"Run this instead, which restores into a spare folder and checks every "
        f"database opens, so nothing you are using is touched:\n"
        f"\n"
        f'  python "$env:LOCALAPPDATA\\JarvisDataBackup\\{TOOL}" restore '
        f'--to-temp\n'
        f"\n"
        f"It will print the folder it used and how many rows are in each "
        f"database.\n")


def _write_text(path: Path, text: str) -> None:
    with open(_long_path(path), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _write_last_run(dest: Path, result: dict) -> None:
    """`last-run.txt` in the destination folder: what the timer did, and when.
    An unattended run has no console to print to, so without this file there
    would be no way to tell a working timer from a dead one. Counts and names
    only - never a row of anybody's data.

    Written into the INSTALLED folder too, always. That copy is the one that
    survives the destination going away, and the one a person finds without
    knowing where the backups point. It used to be written only into the
    destination, which meant a run that finished `-INCOMPLETE` left FAILED in
    the backup folder and an older `OK` standing in the installed one - and a
    destination that has been unplugged completes the illusion. A failed run
    must never be able to look like a pass from either folder.
    """
    lines = [
        f"{time.strftime('%Y-%m-%d %H:%M:%S')}  "
        f"{'OK' if result['ok'] else 'FAILED'}",
        f"  snapshot: {result['name']}",
        f"  sealed: {result['sealed']}",
        f"  databases: {result['manifest']['totals']['databases']}, "
        f"rows: {result['manifest']['totals']['database_rows']}, "
        f"other files: {result['manifest']['totals']['files']}",
        f"  removed older: {', '.join(result['removed']) or 'none'}",
        f"  landed in: {Path(result['path']).parent}",
    ]
    if result.get("dest_note"):
        lines.append(f"  NOTE: {result['dest_note']}")
    if result.get("sealed_by") == "key":
        lines.append(f"  sealed by the key in Windows Credential Manager "
                     f"(\"{BACKUP_KEY_TARGET}\") - it never leaves this PC")
    if result.get("plaintext_old"):
        lines.append(f"  WARNING: {len(result['plaintext_old'])} old PLAINTEXT snapshot(s) "
                     f"remain here and were NOT deleted: "
                     f"{', '.join(result['plaintext_old'])}")
        lines.append(f"  remove them with: {result.get('plaintext_command', '')}")
    for problem in result.get("acl_problems") or []:
        lines.append(f"  WARNING: folder permission lets someone else read the "
                     f"live data folder: {problem}")
    for problem in result["problems"]:
        lines.append(f"  PROBLEM: {problem}")
    text = "\n".join(lines) + "\n"
    # The destination's copy may raise - if the drive has gone, that is the
    # failure the caller has to report, and `record_failed_run` then writes the
    # record into both folders anyway.
    _write_text(dest / "last-run.txt", text)
    other = state_dir()
    if str(other) != str(dest):
        try:
            other.mkdir(parents=True, exist_ok=True)
            _write_text(other / "last-run.txt", text)
        except (OSError, Refused):
            # A read-only program folder must not fail an otherwise good backup.
            pass


def state_dir() -> Path:
    """Where a run's outcome is written when the DESTINATION cannot hold it:
    the installed copy's own folder, which is this tool's own program folder and
    is there whether or not the drive the backups go to is.

    A missing or unwritable destination is exactly the failure that has nowhere
    else to be written down, and under `pythonw.exe` there is no console to
    print to either - so a weekly run that stopped happening would otherwise
    leave the last good run's `OK` line standing in the folder for ever.
    `JARVIS_DATA_BACKUP_STATE_DIR` overrides it, which is how the test suite
    writes a failure without touching a real install folder."""
    override = os.environ.get("JARVIS_DATA_BACKUP_STATE_DIR")
    if override:
        return Path(os.path.expanduser(override))
    return install_dir()


def record_failed_run(dest, why: str, source=None) -> list:
    """Write `last-run.txt` saying FAILED, and return the folders it reached.

    Written into the destination when it is reachable, so `status` and anyone
    looking in the backup folder sees the failure where the last good run's
    record sits - and into the state folder as well, so a destination that has
    gone away cannot take the record of its own disappearance with it.

    NEVER into the live data folder: the refusal that got here may have been
    "that destination is inside the folder Jarvis is using", and a failure note
    must not be the one write that gets through the guard the destination was
    refused by. **And never into a locker**, which is the same sentence one
    guard over: a note written there would create the locker path that the run
    itself was refused for, so the trace would undo the refusal instead of
    recording it. Nothing here raises: a run that could not write its own failure
    note must still print the reason and exit non-zero."""
    dest = _resolve(dest) if dest else None
    live = [default_source()] + ([source] if source else [])
    if dest is not None and any(is_inside(dest, folder) for folder in live):
        dest = None
    lines = [
        f"{time.strftime('%Y-%m-%d %H:%M:%S')}  FAILED - nothing was backed up",
        f"  why: {why}",
        f"  destination: {dest or '(none)'}",
        "  nothing was written to the destination; the last good snapshot is still there",
    ]
    text = "\n".join(lines) + "\n"
    places = []
    for where in (dest, state_dir()):
        if where is not None and str(where) not in places:
            places.append(str(where))
    wrote = []
    for where in places:
        try:
            # A failure note is not a reason to write into a locker either, and
            # this one matters twice over: without the guard, the mkdir below
            # would CREATE the locker path on the way to writing the note -
            # which is the one thing the refusal exists to prevent. `Refused` is
            # not an `OSError`, so it is caught by name.
            refuse_write_into_a_locker(where)
            Path(where).mkdir(parents=True, exist_ok=True)
            _write_text(Path(where) / "last-run.txt", text)
            wrote.append(where)
        except (OSError, Refused):
            continue
    return wrote


# ---------------------------------------------------------------------------
#   Finding what is there, and keeping only the newest few
# ---------------------------------------------------------------------------


def list_snapshots(dest) -> list:
    """Every `jarvis-snap-*` entry in `dest`, newest first, each as
    {"name", "path", "sealed", "incomplete", "at"}. Anything that is not one of
    ours - the owner's `.jbak` files above all - is not listed and not touched.
    """
    out = []
    folder = Path(dest)
    if not folder.is_dir():
        return out
    for entry in folder.iterdir():
        m = SNAP_RE.match(entry.name)
        if not m:
            continue
        if not (entry.is_dir() or entry.is_file()):
            continue
        stamp, tie, incomplete, sealed = m.groups()
        try:
            at = time.mktime(time.strptime(stamp, STAMP_FMT))
        except ValueError:
            continue
        out.append({"name": entry.name, "path": entry, "sealed": bool(sealed),
                    "incomplete": bool(incomplete), "at": at, "tie": int(tie or 1)})
    out.sort(key=lambda r: (r["at"], r["tie"], r["name"]), reverse=True)
    return out


def retain(dest, keep: int = KEEP, *, protect=None, now: float | None = None) -> list:
    """Keep the newest `keep` verified snapshots; remove the rest. Returns the
    names removed. `protect` is the snapshot just made - never removed, and it
    counts as one of the `keep`. Leftover `.partial` folders and failed
    `-INCOMPLETE` ones older than STALE_DAYS are cleared too, so a crash cannot
    pile up either.
    """
    now = time.time() if now is None else now
    rows = [r for r in list_snapshots(dest) if not r["incomplete"]]
    keeping = {r["name"] for r in rows[:keep]}
    if protect:
        keeping.add(protect)
    removed = []
    for row in rows:
        if row["name"] in keeping:
            continue
        _remove(row["path"])
        removed.append(row["name"])

    cut = now - STALE_DAYS * 86400
    for entry in Path(dest).iterdir():
        # `PARTIAL_RE`, not "starts with a dot and ends with .partial": this
        # loop deletes, so it matches this tool's own build folders and nothing
        # else. A `.something.partial` belonging to another program is left
        # alone - and so is every `jarvis-backup-*.jbak`, which `SNAP_RE` has
        # never matched.
        stale = bool(PARTIAL_RE.match(entry.name)) or \
                bool(SNAP_RE.match(entry.name) and entry.name.endswith(INCOMPLETE))
        if not stale:
            continue
        try:
            if entry.stat().st_mtime < cut:
                _remove(entry)
                removed.append(entry.name)
        except OSError:
            continue
    return removed


def _retry_writable(func, path, _exc) -> None:
    """`shutil.rmtree`'s callback: make a read-only file writable and try again.

    Git marks its object files read-only on Windows, and `rmtree` stops dead on
    the first one with `PermissionError [WinError 5]`. That is not a corner
    case: `~/.openjarvis/apps/` was created on 2026-10-30 and holds a checked-out
    project with a `.git` in it, so it is exactly the folder a snapshot of this
    PC has to be able to delete again. Without this the plaintext copy survived
    every sealed run, and the old retention would have left a dead snapshot
    behind rather than reclaiming it.

    `_exc` is not used: whatever went wrong, the one thing worth trying is
    clearing the read-only bit. If that does not fix it the file stays, and the
    caller decides what to say about that.
    """
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


def _remove(path: Path) -> None:
    """Remove a file or a folder tree, best effort, and never raise.

    `\\\\?\\` goes in first for the same reason it does everywhere else here: a
    half-built snapshot can hold paths past MAX_PATH, and `shutil.rmtree` walks
    the tree itself, so without the prefix it can fail on exactly the files
    that broke the run in the first place - leaving the crash's own debris
    permanently in the owner's backup folder.
    """
    target = Path(_long_path(path))
    if target.is_dir():
        # `_force_long` on the ROOT even when it is short: `rmtree` joins its own
        # strings as it descends, so an unprefixed root over a deep tree stops
        # at the first file past the limit - and with `ignore_errors` it leaves
        # that half of the tree behind without a word.
        root = _force_long(target)
        if sys.version_info >= (3, 12):
            shutil.rmtree(root, onexc=_retry_writable)
        else:
            shutil.rmtree(root, onerror=_retry_writable)
    else:
        try:
            os.chmod(_long_path(target), stat.S_IWRITE)
            target.unlink()
        except OSError:
            pass


def clear_stale_partials(dest, max_age: float = PARTIAL_STALE_SECONDS,
                         now: float | None = None) -> list:
    """Remove THIS tool's own abandoned build folders from `dest`; return their
    names. Called at the start of every run, so a crashed week cannot leave
    megabytes of half-copied personal data in the backup folder for ever.

    What it will touch is deliberately narrow, because this is the one function
    in the tool that deletes something it did not make in this run:

      * the name must match `PARTIAL_RE` - `.partial-XXXXXXXX.partial`, the
        exact shape `tempfile.mkdtemp` gives this tool. A `.something.partial`
        written by any other program is not matched and not removed;
      * it must be a folder, not a file;
      * it must be older than `max_age`, so a run that is genuinely still going
        (a hand-run beside the weekly one, say) is never pulled out from under
        itself. The weekly task's own execution limit is one hour, so two hours
        cannot be a live run.

    NOTHING else in the folder is read, moved or deleted - not a `jarvis-snap-*`
    snapshot, not a `jarvis-backup-*.jbak`, not anything else of the owner's."""
    now = time.time() if now is None else now
    removed: list = []
    try:
        entries = list(Path(dest).iterdir())
    except OSError:
        return removed
    for entry in entries:
        if not PARTIAL_RE.match(entry.name):
            continue
        try:
            if not entry.is_dir() or entry.stat().st_mtime >= now - max_age:
                continue
        except OSError:
            continue
        _remove(entry)
        removed.append(entry.name)
    return removed


# ---------------------------------------------------------------------------
#   Verifying, and putting it back
# ---------------------------------------------------------------------------


def _is_file(path) -> bool:
    """`Path.is_file()`, but past MAX_PATH too - a snapshot's `files` entries
    can be deep, and a file that is there must not be reported as missing."""
    try:
        return os.path.isfile(_long_path(path))
    except OSError:
        return False


def _read_text(path) -> str:
    """`Path.read_text()`, but past MAX_PATH too."""
    with open(_long_path(path), "r", encoding="utf-8") as fh:
        return fh.read()


def verify_snapshot(path, passphrase=None) -> dict:
    """Check a snapshot against its own manifest, file by file. Returns
    {"manifest", "problems", "counts"} - `counts` is {database: rows} read back
    out of the snapshot, so a caller can report real numbers rather than a
    promise."""
    path = Path(path)
    workdir = None
    try:
        folder = path
        if path.suffix == SEAL_SUFFIX:
            if not passphrase:
                raise Refused(
                    f"{path.name} is a sealed snapshot: give its passphrase with "
                    f"--passphrase-env or --passphrase-file to open it")
            workdir = Path(_temp_dir("jarvis-verify-"))
            _open_seal(path, workdir, passphrase)
            folder = workdir
        manifest_file = folder / MANIFEST
        if not _is_file(manifest_file):
            raise Refused(f"{folder} is not a snapshot of mine - there is no {MANIFEST} in it")
        manifest = json.loads(_read_text(manifest_file))
        problems, counts = [], {}
        for name, entry in sorted(manifest.get("databases", {}).items()):
            db = folder / name
            if not _is_file(db):
                problems.append(f"{name} is missing from the snapshot")
                continue
            if entry.get("sha256") and sha256_file(db) != entry["sha256"]:
                problems.append(f"{name} is not the file this manifest describes "
                                f"(its sha256 changed)")
                continue
            check = verify_db_file(db, entry.get("tables"))
            counts[name] = total_rows(check["shape"])
            problems.extend(f"{name}: {p}" for p in check["problems"])
            if entry.get("tables") is not None and check["shape"] != entry["tables"]:
                problems.append(f"{name}: the row counts no longer match the manifest")
        for name, entry in sorted(manifest.get("files", {}).items()):
            f = folder / name
            if not _is_file(f):
                problems.append(f"{name} is missing from the snapshot")
            elif entry.get("sha256") and sha256_file(f) != entry["sha256"]:
                problems.append(f"{name} is not the file this manifest describes")
        return {"manifest": manifest, "problems": problems, "counts": counts}
    finally:
        if workdir is not None:
            shutil.rmtree(workdir, ignore_errors=True)


def restore_snapshot(snapshot, target=None, *, passphrase=None, to_temp=False,
                     source=None) -> dict:
    """Put a snapshot back, into `target` - which is refused if it is inside the
    live data, so this can never be the thing that overwrites it. Returns
    {"target", "counts", "problems"}: the databases really open and the real
    row counts, checked after the copy rather than inferred from it.
    """
    source = _resolve(source or default_source())
    snapshot = Path(snapshot)
    if to_temp and target:
        raise Refused("give --to or --to-temp, not both")
    if to_temp:
        target = Path(_temp_dir("jarvis-restore-"))
    elif target:
        target = refuse_write_inside(target, source)
    else:
        raise Refused(f"say where to put it: --to <a folder> or --to-temp "
                      f"(nothing is ever written into {source})")
    target.mkdir(parents=True, exist_ok=True)

    workdir = None
    try:
        folder = snapshot
        if snapshot.suffix == SEAL_SUFFIX:
            if not passphrase:
                raise Refused(f"{snapshot.name} is sealed: give its passphrase")
            workdir = Path(_temp_dir("jarvis-open-"))
            _open_seal(snapshot, workdir, passphrase)
            folder = workdir
        manifest_file = folder / MANIFEST
        if not manifest_file.is_file():
            raise Refused(f"{folder} is not a snapshot of mine - there is no {MANIFEST} in it")
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        for entry in sorted(folder.iterdir()):
            if entry.name in (MANIFEST, README):
                continue
            into = target / entry.name
            if entry.is_dir():
                shutil.copytree(entry, into, dirs_exist_ok=True)
            else:
                shutil.copy2(entry, into)
        _write_text(target / README, _readme(manifest))
    finally:
        if workdir is not None:
            shutil.rmtree(workdir, ignore_errors=True)

    # Check what actually landed, by opening it. These are the numbers a
    # restore test reports.
    problems, counts, tables = [], {}, {}
    for name, entry in sorted(manifest.get("databases", {}).items()):
        db = target / name
        if not db.is_file():
            problems.append(f"{name} did not arrive")
            continue
        check = verify_db_file(db, entry.get("tables"))
        counts[name] = total_rows(check["shape"])
        tables[name] = len(check["shape"])
        problems.extend(f"{name}: {p}" for p in check["problems"])
    return {"target": str(target), "counts": counts, "tables": tables,
            "problems": problems, "manifest": manifest}


def _temp_dir(prefix: str) -> str:
    return tempfile.mkdtemp(prefix=prefix)


# ---------------------------------------------------------------------------
#   Sealing, for the runs the owner starts by hand
# ---------------------------------------------------------------------------
#
#   b"JDBA1" | lanes (1) | memory KiB (4, big endian) | iterations (4) |
#   salt (16) | nonce (12) | AES-256-GCM(zip bytes), AAD = every byte before it
#
# Deliberately the same construction as jarvis_backup.py's JBAK1 - one format
# for this project to reason about instead of two - with a different magic so
# the two can never be confused. See the module docstring for why the default
# is unsealed and why no passphrase is ever stored.


def _crypto():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
    except Exception:
        return None, None
    return AESGCM, Argon2id


def _seal_folder(folder: Path, out_path: Path, passphrase: str) -> None:
    """One sealed `.jba` file holding the whole snapshot folder."""
    import io
    import secrets
    import struct

    aesgcm, argon2 = _crypto()
    if aesgcm is None:
        raise Refused(
            "sealing a backup needs the `cryptography` package, which is not installed "
            "here. Nothing was written unsealed instead - either install it, or take "
            "the backup without --seal.")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # `_walk_files`, not `folder.rglob`: the snapshot being sealed can hold
        # paths past MAX_PATH, and a plain walk stops part-way down and takes
        # the seal with it.
        for full, rel in _walk_files(folder):
            zf.write(full, arcname=rel)
    salt, nonce = secrets.token_bytes(SALT_LEN), secrets.token_bytes(NONCE_LEN)
    header = (SEAL_MAGIC
              + struct.pack(">BII", ARGON_LANES, ARGON_MEMORY_KIB, ARGON_ITERATIONS)
              + salt + nonce)
    key = argon2(salt=salt, length=KEY_LEN, iterations=ARGON_ITERATIONS,
                 lanes=ARGON_LANES, memory_cost=ARGON_MEMORY_KIB).derive(
        passphrase.encode("utf-8"))
    blob = header + aesgcm(key).encrypt(nonce, buf.getvalue(), header)
    tmp = out_path.with_name("." + out_path.name + ".tmp")
    tmp.write_bytes(blob)
    os.replace(tmp, out_path)


def _open_seal(path: Path, into: Path, passphrase: str) -> None:
    """Unseal `path` into the folder `into`. A wrong passphrase is refused in
    plain words, never as a library exception."""
    import io
    import struct

    aesgcm, argon2 = _crypto()
    if aesgcm is None:
        raise Refused("opening a sealed backup needs the `cryptography` package, which "
                      "is not installed here")
    head_len = len(SEAL_MAGIC) + SEAL_HEADER + SALT_LEN + NONCE_LEN
    blob = path.read_bytes()
    if len(blob) < head_len or blob[:len(SEAL_MAGIC)] != SEAL_MAGIC:
        raise Refused(f"{path.name} is not a sealed backup of mine")
    body = blob[len(SEAL_MAGIC):len(SEAL_MAGIC) + SEAL_HEADER]
    lanes, memory_kib, iterations = struct.unpack(">BII", body)
    salt = blob[len(SEAL_MAGIC) + SEAL_HEADER:len(SEAL_MAGIC) + SEAL_HEADER + SALT_LEN]
    nonce = blob[len(SEAL_MAGIC) + SEAL_HEADER + SALT_LEN:head_len]
    key = argon2(salt=salt, length=KEY_LEN, iterations=iterations, lanes=lanes,
                 memory_cost=memory_kib).derive(passphrase.encode("utf-8"))
    try:
        plain = aesgcm(key).decrypt(nonce, blob[head_len:], blob[:head_len])
    except Exception:
        raise Refused(f"that passphrase does not open {path.name} (or the file is "
                      f"damaged)") from None
    with zipfile.ZipFile(io.BytesIO(plain)) as zf:
        for info in zf.infolist():
            # Checked as TEXT, not by resolving a joined path. An entry may name
            # anything, and a resolved path is one more thing that can fail
            # confusingly once long paths are in play. Anything absolute, on a
            # drive, or holding `..` is refused.
            name = info.filename.replace("\\", "/")
            bits = [b for b in name.split("/") if b not in ("", ".")]
            if (name.startswith("/") or ":" in name.split("/")[0]
                    or any(b == ".." for b in bits)):
                raise Refused(
                    f"{path.name} holds an entry that points outside the folder it "
                    f"is unpacked into ({info.filename})")
        # Written out one file at a time through `_long_path` rather than with
        # `extractall`: a snapshot taken from a deep folder has to come back out
        # of the same deep folder, and `extractall` joins its own strings.
        for info in zf.infolist():
            if info.is_dir():
                continue
            target = into / info.filename
            _mkdirs(target.parent)
            with zf.open(info) as src, open(_long_path(target), "wb") as out:
                shutil.copyfileobj(src, out)


def passphrase_from(args, *, required: bool = False) -> str:
    """The passphrase, from the file or the environment variable the caller
    named. Never from the command line itself: a passphrase typed as an
    argument lands in PowerShell's history and in the process list.

    Read for `verify` and `restore` too, so an already-sealed snapshot opens
    without having to say `--seal` again; `required` is what makes it an error
    rather than an empty string.
    """
    phrase = ""
    if args.passphrase_file:
        text = Path(args.passphrase_file).expanduser().read_text(encoding="utf-8")
        phrase = text.splitlines()[0].strip() if text.strip() else ""
    else:
        phrase = os.environ.get(args.passphrase_env, "")
    if required and not phrase:
        raise Refused(
            f"--seal needs a passphrase: set {args.passphrase_env} first, or use "
            f"--passphrase-file <a file only you can read>. Nothing was written.")
    return phrase


class _CredStore:
    """advapi32's CredReadW/CredWriteW through ctypes - standard library, the
    same three calls token_store.rs and jarvis_token_store.WindowsStore make.

    Kept INSIDE this file on purpose: `--install` copies this one script to
    %LOCALAPPDATA%\\JarvisDataBackup and the weekly task runs that copy, which
    has no backend folder beside it to import from.
    """

    def __init__(self, target: str = BACKUP_KEY_TARGET):
        if os.name != "nt":
            raise Refused("there is no Windows Credential Manager on this system")
        import ctypes
        from ctypes import wintypes

        class FILETIME(ctypes.Structure):
            _fields_ = [("dwLowDateTime", wintypes.DWORD),
                        ("dwHighDateTime", wintypes.DWORD)]

        class CREDENTIALW(ctypes.Structure):
            _fields_ = [("Flags", wintypes.DWORD),
                        ("Type", wintypes.DWORD),
                        ("TargetName", wintypes.LPWSTR),
                        ("Comment", wintypes.LPWSTR),
                        ("LastWritten", FILETIME),
                        ("CredentialBlobSize", wintypes.DWORD),
                        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                        ("Persist", wintypes.DWORD),
                        ("AttributeCount", wintypes.DWORD),
                        ("Attributes", ctypes.c_void_p),
                        ("TargetAlias", wintypes.LPWSTR),
                        ("UserName", wintypes.LPWSTR)]

        api = ctypes.WinDLL("advapi32", use_last_error=True)
        api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                  ctypes.POINTER(ctypes.POINTER(CREDENTIALW))]
        api.CredReadW.restype = wintypes.BOOL
        api.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIALW), wintypes.DWORD]
        api.CredWriteW.restype = wintypes.BOOL
        api.CredFree.argtypes = [ctypes.c_void_p]
        api.CredFree.restype = None
        self._ctypes, self._api, self._cred = ctypes, api, CREDENTIALW
        self.target = target

    def read(self):
        c = self._ctypes
        ptr = c.POINTER(self._cred)()
        if not self._api.CredReadW(self.target, 1, 0, c.byref(ptr)):
            if c.get_last_error() == 1168:          # ERROR_NOT_FOUND
                return None
            raise Refused(f"Windows Credential Manager could not be read "
                          f"(error {c.get_last_error()})")
        try:
            cred = ptr.contents
            size = int(cred.CredentialBlobSize)
            raw = c.string_at(cred.CredentialBlob, size) if size and cred.CredentialBlob else b""
        finally:
            self._api.CredFree(c.cast(ptr, c.c_void_p))
        try:
            return raw.decode("utf-8").strip() or None
        except UnicodeDecodeError:
            raise Refused("the backup key in Credential Manager is not valid text") from None

    def write(self, value: str) -> None:
        c = self._ctypes
        data = value.encode("utf-8")
        blob = (c.c_ubyte * len(data)).from_buffer_copy(data)
        cred = self._cred()
        cred.Type = 1
        cred.TargetName = self.target
        cred.UserName = "jarvis"
        cred.CredentialBlobSize = len(data)
        cred.CredentialBlob = c.cast(blob, c.POINTER(c.c_ubyte))
        cred.Persist = 2                              # CRED_PERSIST_LOCAL_MACHINE
        ok = self._api.CredWriteW(c.byref(cred), 0)
        code = c.get_last_error()
        c.memset(blob, 0, len(data))                  # do not leave the copy lying about
        if not ok:
            raise Refused(f"the backup key could not be saved to Credential Manager "
                          f"(error {code})")


def key_store():
    """The store the snapshot key lives in, or Refused saying why there is none.
    `KEY_STORE` is the tests' seam; the real one is Windows Credential Manager."""
    if KEY_STORE is not None:
        return KEY_STORE(BACKUP_KEY_TARGET)
    try:
        return _CredStore(BACKUP_KEY_TARGET)
    except Refused:
        raise
    except Exception as exc:
        raise Refused("Windows Credential Manager could not be opened "
                      f"({type(exc).__name__})") from None


def default_passphrase(*, create: bool) -> str:
    """The key the snapshots are sealed with, from Windows Credential Manager.

    `create=True` makes one on the first run (32 random bytes, base64). It is
    never printed, never written to a file and never leaves this PC: a sealed
    snapshot opens on this Windows account and nowhere else. `create=False` is
    for `verify`/`restore` and refuses in plain words when the key is absent.
    """
    st = key_store()
    try:
        value = (st.read() or "").strip()
    except Refused:
        raise
    except Exception as exc:
        raise Refused(f"the backup key could not be read from Credential Manager "
                      f"({type(exc).__name__})") from None
    if value:
        return value
    if not create:
        raise Refused(
            "this snapshot is sealed with the key kept in Windows Credential "
            f"Manager under \"{BACKUP_KEY_TARGET}\", and that key is not on this "
            "PC. It never leaves the PC that made the snapshot - a sealed snapshot "
            "cannot be opened anywhere else.")
    import base64
    import secrets
    value = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    try:
        st.write(value)
    except Refused:
        raise
    except Exception as exc:
        raise Refused(f"a backup key could not be saved to Credential Manager "
                      f"({type(exc).__name__}); nothing was written in the clear") from None
    return value


# ---------------------------------------------------------------------------
#   Installing it somewhere stable, and the weekly timer
# ---------------------------------------------------------------------------


def install_dir() -> Path:
    """Where the installed copy lives: `%LOCALAPPDATA%\\JarvisDataBackup` on
    Windows. Stable on purpose - see the docstring on why the timer does not
    point at a git checkout."""
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"),
                                                          ".local", "share")
    return Path(base) / "JarvisDataBackup"


def install(into=None) -> Path:
    """Copy this file to the stable folder, atomically. Returns the path."""
    into = Path(into) if into else install_dir()
    into.mkdir(parents=True, exist_ok=True)
    dest = into / TOOL
    tmp = into / f".{TOOL}.tmp"
    shutil.copy2(Path(__file__), tmp)
    os.replace(tmp, dest)
    return dest


def pythonw_for(exe=None) -> str:
    """`pythonw.exe` beside the interpreter if it is there, so the timer runs
    with no console window at all; otherwise the interpreter itself."""
    exe = Path(exe or sys.executable)
    quiet = exe.with_name("pythonw.exe")
    return str(quiet if quiet.is_file() else exe)


def powershell_exe() -> str:
    """Windows PowerShell 5.1, by its full path - the one interpreter that is
    on every Windows machine. It is what the owner's two existing Jarvis tasks
    run, and it is here for the same reason: a task that cannot find its shell
    is a task that silently does nothing."""
    system = os.environ.get("SYSTEMROOT", r"C:\Windows")
    exe = Path(system) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return str(exe) if exe.is_file() else "powershell"


def task_script(exe, script, *, name: str = TASK_NAME, day: str = TASK_DAY,
                at: str = TASK_AT, description: str = TASK_DESCRIPTION) -> str:
    """The PowerShell that registers the weekly run. Pure - `register_task`
    runs it, and a test can read it without touching the Task Scheduler.

    `pythonw.exe` is what makes no window appear. No `-User` and no
    `-Password`: the task runs as this user, when this user is signed in, so
    registering it needs no administrator and no password is stored anywhere.
    `-StartWhenAvailable` is what makes a run that was MISSED happen - at 03:00
    his PC may well be asleep, and without it the weekly backup would simply
    never happen, which is the one failure worse than a late backup.

    `-Description` is what the task says about itself in Task Scheduler's own
    window, and it says plainly that this snapshot is NOT encrypted - see
    `TASK_DESCRIPTION`. A scheduled task with no description is a task nobody
    can explain a year later, and the one thing about this one that could be
    mistaken for something it is not is whether the data is protected.
    """
    parent = Path(script).parent
    # PowerShell single-quoted strings escape a quote by doubling it.
    described = description.replace("'", "''")
    return "\n".join([
        "$ErrorActionPreference = 'Stop'",
        f"$action = New-ScheduledTaskAction -Execute '{exe}' "
        f"-Argument '\"{script}\"' -WorkingDirectory '{parent}'",
        f"$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek {day} -At '{at}'",
        "$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable "
        "-AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
        "-MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1)",
        f"Register-ScheduledTask -TaskName '{name}' -Description '{described}' "
        f"-Action $action -Trigger $trigger -Settings $settings -Force | Out-Null",
        "Write-Output 'registered'",
    ])


def register_task(script=None, *, name: str = TASK_NAME, day: str = TASK_DAY,
                  at: str = TASK_AT, exe=None) -> dict:
    """Register (or replace) the weekly task. Returns {"script", "output", "ok",
    "next_run"}. The PowerShell is handed over base64-encoded
    (`-EncodedCommand`), so no quote in any path can be mangled on the way - a
    path with a space in it is the normal case on this PC."""
    import base64

    script = str(Path(script) if script else install())
    if os.name != "nt":
        raise Refused("the weekly timer is a Windows scheduled task; this is not Windows")
    text = task_script(pythonw_for(exe), script, name=name, day=day, at=at)
    encoded = base64.b64encode(text.encode("utf-16-le")).decode("ascii")
    command = [powershell_exe(), "-NoProfile", "-NonInteractive",
               "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded]
    try:
        proc = subprocess.run(command, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refused(f"could not register the task ({type(exc).__name__}: {exc})") from None
    out = ((proc.stdout or "") + (proc.stderr or "")).strip()
    if proc.returncode != 0 or "registered" not in out:
        raise Refused(f"the task was not registered: {out or proc.returncode}")
    return {"script": text, "output": out, "ok": True, "next_run": task_next_run(name)}


def task_next_run(name: str = TASK_NAME) -> str:
    """The task's own next run time, as Windows reports it, or "" if it cannot
    be read. Shown to the owner and kept for the record: a timer nobody has
    seen the next run time of is a timer nobody knows is working."""
    if os.name != "nt":
        return ""
    try:
        proc = subprocess.run(["schtasks", "/Query", "/TN", name, "/V", "/FO", "LIST"],
                              capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return ""
    for line in (proc.stdout or "").splitlines():
        if line.lower().startswith("next run time"):
            return line.split(":", 1)[1].strip()
    return ""


# ---------------------------------------------------------------------------
#   The command line
# ---------------------------------------------------------------------------


def _print_snapshot(result: dict) -> None:
    m = result["manifest"]
    print(f"Jarvis personal data backup - {'OK' if result['ok'] else 'FAILED'}")
    print(f"  snapshot:   {result['name']}{'  (sealed)' if result['sealed'] else ''}")
    if result.get("sealed_by") == "key":
        print(f"  sealed by:  the key in Windows Credential Manager "
              f"(\"{BACKUP_KEY_TARGET}\") - it never leaves this PC")
    if result.get("plaintext_old"):
        print(f"  WARNING:    {len(result['plaintext_old'])} old PLAINTEXT snapshot(s) are "
              f"still in this folder: {', '.join(result['plaintext_old'])}")
        print("  They are NOT deleted by this tool. The encrypted .jbak archives are "
              "untouched. Once you have seen this sealed snapshot, remove them with:")
        print(f"    {result.get('plaintext_command', '')}")
    print(f"  databases:  {m['totals']['databases']} "
          f"({m['totals']['database_rows']} rows), "
          f"{m['totals']['files']} other files")
    print(f"  verified:   every database was opened again and checked"
          f"{'' if result['ok'] else ' -- SEE PROBLEMS BELOW'}")
    print(f"  kept:       newest {result['keep']}; removed {len(result['removed'])} older")
    if not result["sealed"]:
        print("  NOT SEALED: this snapshot is readable by anyone who can read the "
              "folder - only --plaintext does this on purpose.")
    for note in result["manifest"].get("notes", []):
        print(f"  note:       {note}")
    for problem in result["problems"]:
        print(f"  PROBLEM:    {problem}")
    print(f"  Backed up to {Path(result['path']).parent}")


def cmd_backup(args) -> int:
    """Every way a backup run can end, including the way that has no sentence.

    A thin wrapper around `_cmd_backup`, and its whole job is the promise this
    tool broke on 2026-11-01: **whatever happens, the run leaves a record.**

    Under `pythonw.exe` there is no console, so an exception that escapes this
    file goes nowhere at all. That is not a theory - the weekly task's own
    result was `1`, the backup folder went on saying `OK` from 2026-10-25, and
    nothing connected the two for four weeks. `_cmd_backup` turns everything it
    can into plain words itself; anything left is turned into the same record
    here, so no path through this command can end in silence.
    """
    try:
        return _cmd_backup(args)
    except Exception as exc:      # noqa: BLE001 - a run that dies must still say so
        return _nothing_backed_up(
            f"the run stopped unexpectedly before it finished "
            f"({type(exc).__name__}: {exc})",
            _destination_for_a_failure(args), getattr(args, "source", None))


def _destination_for_a_failure(args):
    """The folder a failure note should go into, worked out as safely as it can
    be. Never raises, because this runs while the run is already failing."""
    try:
        folder, _note = destination(getattr(args, "dest", None),
                                    getattr(args, "source", None))
        return folder
    except Exception:             # noqa: BLE001 - see the docstring
        return getattr(args, "dest", None)


def _cmd_backup(args) -> int:
    def failed(message, dest=None) -> int:
        """Every refusal in this command goes through here, not just the ones
        that got as far as the destination: `pythonw.exe` has no console, so a
        refusal printed to stdout goes nowhere and a task that FAILED must not
        look like one that has not run yet."""
        return _nothing_backed_up(message, dest if dest is not None else args.dest,
                                  args.source)

    plaintext = bool(getattr(args, "plaintext", False))
    try:
        phrase = passphrase_from(args, required=args.seal)
    except Refused as exc:
        return failed(str(exc))
    if phrase and not args.seal:
        # A passphrase was given but sealing was not asked for. Writing the
        # data out readable would quietly ignore the one thing the caller
        # clearly meant, so this stops instead.
        return failed("a passphrase was given but --seal was not, so the snapshot "
                      "would have been written readable. Add --seal, or leave the "
                      "passphrase out.")
    if plaintext and (phrase or args.seal):
        return failed("--plaintext and --seal together do not make sense: one asks "
                      "for an UNENCRYPTED snapshot and the other for a sealed one. "
                      "Nothing was written.")
    if args.seal:
        # Asked to seal: check the tool is here BEFORE a snapshot is taken, so a
        # missing `cryptography` cannot leave a plainly readable copy behind.
        aesgcm, _argon2 = _crypto()
        if aesgcm is None:
            return failed("sealing needs the `cryptography` package, which is not "
                          "installed here. Take the backup without --seal, or install "
                          "it - nothing was written unsealed instead.")
    # SEALED BY DEFAULT (2026-10-18, audit HIGH-4). The weekly personal-data
    # snapshot used to be a plain folder; the only protection was EFS on two
    # folders and the hope the destination never changed. Now the key is in
    # Windows Credential Manager (never printed, never on disk), so the
    # destination does not matter and the snapshot opens only on this account.
    # `--plaintext` exists for a deliberate, loud exception.
    if plaintext:
        phrase = ""
        sealed_by = ""
    elif args.seal:
        sealed_by = "passphrase"          # phrase came from the env/file above
    else:
        aesgcm, _argon2 = _crypto()
        if aesgcm is None:
            return failed("the personal-data snapshots are SEALED by default and "
                          "sealing needs the `cryptography` package, which is not "
                          "installed here. Install it, or pass --plaintext to write "
                          "an UNENCRYPTED snapshot on purpose. Nothing was written.")
        try:
            phrase = default_passphrase(create=True)
        except Refused as exc:
            return failed(f"{exc} Nothing was written in the clear instead.")
        sealed_by = "key"
    try:
        dest, note = destination(args.dest, args.source)
    except Refused as exc:
        return failed(str(exc))
    if note:
        print(f"Note: {note} - a backup there stops happening if it is unplugged.")
    try:
        result = take_snapshot(args.source, dest, keep=args.keep,
                               passphrase=phrase if phrase else None,
                               dest_note=note)
    except Refused as exc:
        return failed(str(exc), dest)
    except Exception as exc:      # noqa: BLE001 - a run that dies must still say so
        # Not a refusal but a failure. `take_snapshot` has already removed its
        # own partial folder; this turns whatever it was into the same
        # plain-words record the refusals get - and `dest` is known here, so the
        # note reaches BOTH the backup folder and the installed one.
        return failed(f"the snapshot could not be finished "
                      f"({type(exc).__name__}: {exc})", dest)
    result["sealed_by"] = sealed_by if result["sealed"] else ""
    # Owner-only DACL check on the live data folder (audit DATA D2): a folder
    # that lets another user or Everyone read it defeats the at-rest story
    # before any encryption is asked about. A WARNING, not a refusal: fixing an
    # ACL is an owner decision, and a backup must never stop over it.
    result["acl_problems"] = acl_problems(default_source())
    if result["acl_problems"]:
        print(f"  WARNING:    {len(result['acl_problems'])} folder permission(s) on "
              f"{default_source()} let someone other than you read it:")
        for problem in result["acl_problems"][:6]:
            print(f"    {problem}")
        print("  The live databases are not encrypted at rest; these snapshots are. "
              "Ask Jarvis/the PC owner to remove those ACEs with icacls.")
        _write_last_run(dest, result)
    if result["sealed"]:
        # Only after the sealed file exists and verified. The old plaintext
        # folders in THIS folder are named with the exact owner command; they
        # are not deleted by this tool (see old_plaintext_snapshots).
        result["plaintext_old"] = old_plaintext_snapshots(dest)
        if result["plaintext_old"]:
            result["plaintext_command"] = plaintext_delete_command(dest, result["plaintext_old"])
            _write_last_run(dest, result)
    _print_snapshot(result)
    _print_older_elsewhere(dest)
    return 0 if result["ok"] else 1


def _nothing_backed_up(message, dest, source=None) -> int:
    """A run that could not start, said three ways: on the screen, in the exit
    code, and in a `last-run.txt` where the failure can still be found later by
    a person the next morning. `pythonw.exe` has no console, so the file is the
    only one of the three the owner will ever see."""
    print(f"Nothing was backed up: {message}")
    wrote = record_failed_run(dest, str(message), source)
    for where in wrote:
        print(f"  A note saying so was written to {Path(where) / 'last-run.txt'}")
    if not wrote:
        print("  (no note could be written anywhere - the folder is gone)")
    return 2


def _print_older_elsewhere(dest) -> None:
    """Snapshots this tool left in the old default folder, when the destination
    has moved. Said after every run and by `status`, so a folder change does not
    make older backups invisible - they are kept, not moved and not deleted."""
    for row in older_snapshots_elsewhere(dest):
        print(f"Note: {row['count']} older snapshot(s) are still in {row['folder']} "
              f"(newest {row['newest']}). They are left exactly where they are.")


def cmd_verify(args) -> int:
    snapshot = args.snapshot or _newest(args.dest)
    try:
        phrase = passphrase_from(args)
    except Refused as exc:
        print(f"Nothing was verified: {exc}")
        return 2
    if not phrase:
        try:
            phrase = default_passphrase(create=False)
        except Refused:
            phrase = ""      # a plaintext snapshot needs no key; verify says which
    try:
        out = verify_snapshot(snapshot, phrase or None)
    except Refused as exc:
        print(str(exc))
        return 2
    print(f"Snapshot {Path(snapshot).name} - "
          f"{len(out['counts'])} databases, {sum(out['counts'].values())} rows")
    for name, rows in sorted(out["counts"].items()):
        print(f"  {name:<20} {rows:>7} rows")
    if out["problems"]:
        print(f"  {len(out['problems'])} problem(s):")
        for problem in out["problems"]:
            print(f"    {problem}")
        return 1
    print("  every database opens and matches its manifest.")
    return 0


def cmd_restore(args) -> int:
    snapshot = args.snapshot or _newest(args.dest)
    try:
        phrase = passphrase_from(args)
    except Refused as exc:
        print(f"Nothing was restored: {exc}")
        return 2
    if not phrase:
        try:
            phrase = default_passphrase(create=False)
        except Refused:
            phrase = ""
    try:
        out = restore_snapshot(snapshot, args.to, passphrase=phrase or None,
                              to_temp=args.to_temp, source=args.source)
    except Refused as exc:
        print(f"Nothing was restored: {exc}")
        return 2
    print(f"Restored into {out['target']}")
    for name, rows in sorted(out["counts"].items()):
        print(f"  {name:<20} {rows:>7} rows in {out['tables'][name]} tables")
    print(f"  {sum(out['counts'].values())} rows in total")
    if out["problems"]:
        print(f"  {len(out['problems'])} problem(s) - this restore is NOT good:")
        for problem in out["problems"]:
            print(f"    {problem}")
        return 1
    print("  Your live data was not touched: this is a copy in the folder above.")
    return 0


def cmd_status(args) -> int:
    try:
        dest, note = destination(args.dest, args.source)
    except Refused as exc:
        print(f"Nothing is being backed up: {exc}")
        print("  The folder the owner chose is the `folder` key of "
              f"{settings_file()} - change it in Jarvis, Settings, Backups.")
        return 2
    print(f"Snapshots go to {dest}"
          f"{'  (the folder you chose in Jarvis)' if not args.dest else '  (--dest)'}")
    if note:
        print(f"  note: {note}")
    rows = list_snapshots(dest)
    good = [r for r in rows if not r["incomplete"]]
    print(f"Snapshots in {dest}: {len(good)} good"
          f"{', ' + str(len(rows) - len(good)) + ' incomplete' if len(rows) > len(good) else ''}")
    print(f"  keeping the newest {KEEP}; the older ones are deleted as new ones arrive")
    plain = [r for r in good if not r["sealed"]]
    if plain:
        print(f"  WARNING: {len(plain)} PLAINTEXT snapshot(s) here "
              f"({', '.join(r['name'] for r in plain)}). New runs are sealed; "
              f"they are NOT deleted automatically. Remove them yourself with:")
        print(f"    {plaintext_delete_command(dest, [r['name'] for r in plain])}")
    for row in rows[:8]:
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(row["at"]))
        marks = "  (sealed)" if row["sealed"] else ""
        if row["incomplete"]:
            marks += "  (INCOMPLETE - do not rely on this one)"
        size = 0
        if row["path"].is_dir():
            size = sum(f.stat().st_size for f in row["path"].rglob("*") if f.is_file())
        elif row["path"].is_file():
            size = row["path"].stat().st_size
        print(f"  {when}  {size / 1024:8.0f} KB  {row['name']}{marks}")
    last = dest / "last-run.txt"
    if last.is_file():
        print("\nLast run (last-run.txt):")
        print("  " + last.read_text(encoding="utf-8").strip().replace("\n", "\n  "))
    else:
        elsewhere = state_dir() / "last-run.txt"
        if elsewhere.is_file():
            # The destination could not hold the record of its own failure, so
            # the tool's own folder did. Without this line a run that has been
            # failing for weeks reads as a folder that was never used.
            print(f"\nLast run ({elsewhere}):")
            print("  " + elsewhere.read_text(encoding="utf-8").strip().replace("\n", "\n  "))
    _print_older_elsewhere(dest)
    if os.name == "nt":
        print(f"\nWeekly task '{TASK_NAME}': next run {task_next_run() or 'not found'}")
        print(f"  It runs {install_dir() / TOOL} - re-run `install --register-task` after "
              f"this file changes, and it then follows the folder above.")
    return 0


def cmd_install(args) -> int:
    into = Path(args.install_to) if args.install_to else install_dir()
    dest = install(into)
    print(f"Installed to {dest}")
    print(f"  Back up now, one line:")
    print(f'    python "{dest}"')
    if args.register_task:
        out = register_task(dest, day=args.task_day, at=args.task_at)
        print(f"  Weekly task '{TASK_NAME}' registered: every {args.task_day} "
              f"at {args.task_at}")
        print(f"  Its next run: {out['next_run'] or 'not reported by Windows'}")
        print(f"  It runs with no window (pythonw.exe), as this user, and needs no "
              f"administrator.")
    return 0


def _newest(dest):
    """The newest good snapshot, in `--dest` when one is named and in the folder
    the owner chose otherwise - the same resolution a backup uses, so `verify`
    and `restore` look where the runs actually write."""
    folder = _resolve(dest) if dest else destination(None)[0]
    rows = [r for r in list_snapshots(folder) if not r["incomplete"]]
    if not rows:
        raise Refused(f"there are no snapshots in {folder} yet - make one first")
    return str(rows[0]["path"])


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=TOOL,
        description="One consistent, verified, local snapshot of the owner's Jarvis "
                    "data. Nothing leaves this PC.")
    p.add_argument("action", nargs="?", default="backup",
                   choices=["backup", "verify", "restore", "status", "install"],
                   help="backup (default), verify, restore, status or install")
    p.add_argument("snapshot", nargs="?", default=None,
                   help="the snapshot folder (or .jba file) to verify or restore; "
                        "the newest is used when this is left out")
    p.add_argument("--source", default=None,
                   help=f"the folder holding Jarvis's data (default {default_source()})")
    p.add_argument("--dest", default=None,
                   help="where snapshots are written for THIS run; left out, it is the "
                        f"folder you chose in Jarvis, Settings, Backups (the `{SETTINGS_KEY}` "
                        f"key of {SETTINGS_NAME}), and {DEFAULT_DEST} when you have chosen none")
    p.add_argument("--keep", type=int, default=KEEP,
                   help=f"how many snapshots to keep (default {KEEP})")
    p.add_argument("--to", default=None, help="restore into this folder")
    p.add_argument("--to-temp", action="store_true",
                   help="restore into a fresh folder under the system temp folder")
    p.add_argument("--seal", action="store_true",
                   help="write one passphrase-protected .jba file - snapshots are "
                        "sealed by default now; this keeps the old passphrase route")
    p.add_argument("--plaintext", action="store_true",
                   help="write an UNENCRYPTED folder snapshot (debugging only: "
                        "everyone who can read the folder can read the data)")
    p.add_argument("--passphrase-env", default="JARVIS_BACKUP_PASSPHRASE",
                   help="the environment variable holding the passphrase for --seal")
    p.add_argument("--passphrase-file", default=None,
                   help="a file whose first line is the passphrase (for --seal)")
    p.add_argument("--register-task", dest="register_task", action="store_true",
                   help="with the install action: also register the weekly task")
    p.add_argument("--install-to", default=None,
                   help="install into this folder instead of the default")
    p.add_argument("--task-day", default=TASK_DAY, help=f"task day (default {TASK_DAY})")
    p.add_argument("--task-at", default=TASK_AT, help=f"task time (default {TASK_AT})")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.action == "verify":
            return cmd_verify(args)
        if args.action == "restore":
            return cmd_restore(args)
        if args.action == "status":
            return cmd_status(args)
        if args.action == "install":
            return cmd_install(args)
        return cmd_backup(args)
    except Refused as exc:
        print(f"{exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
