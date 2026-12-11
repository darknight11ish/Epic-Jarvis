# Design: encrypt the private files that are still plain (DEF-055 and its neighbours)

Written 2026-12-10. **Design only. No code, no key and no live data is touched.** It replaces the S3 section of `docs/SECURITY-HARDENING-DESIGN-2026-12-08.md` with a wider and more careful plan; read that section for the first draft.

## The short version

Today these Atlas files are plain SQLite on the PC. Anything running as the owner's Windows user can read them:

| File | What is in it | Text worth sealing |
|---|---|---|
| `memory.db` | learned facts, profile, entities, topics | `facts.text`, `facts.meta`, `profile` values, `entities`/`aliases`/`topics` names |
| `schedule.db` | reminders, to-dos, goal check-ins | the words of each job |
| `habits.db` | habits and ticks | `habits.text`, `habits.rule`, `ticks.words` |
| `mood.db` | one mood number a day plus optional words | `moods.words` |
| `receipts.db` | what Atlas did, with undo snapshots | `summary`, `before_snapshot_json`, `after_snapshot_json` |
| writing samples | the owner's own writing used for style (`jarvis_style.py` reads them) | the sample text |

Already sealed with AES-256-GCM, each with its own Credential Manager key: chat history, study decks, the medical record, voice biometrics, the brief-changes store, and backups (a passphrase-derived key).

**Recommendation: seal the text columns of each file, one key per file, the way `jarvis_chat_log.py` and `jarvis_medical_advocate.py` already do.** Do not encrypt whole files. Build it in four small steps, memory first, each behind its own switch that is OFF until the owner turns it on.

## What I checked in the code

- `jarvis_chat_log.py` is the pattern to copy: AES-256-GCM, 12-byte random nonce, conversation id + turn as associated data, 32-byte key in Credential Manager (`KEY_TARGET`), a `meta` row `k='check'` that proves a key opens the file, and **fail closed** (no key means nothing is read or written in plain text). `CredentialKey`, `get_existing_key`, `verify_key_opens_db` are reusable.
- The medical record already proved a **second, separate key** works and is carried in backups (`secrets/medical-key.b64` inside the encrypted archive).
- **A catch the first draft missed:** `memory.db` has `facts_fts`, an on-disk full-text index of every fact (`jarvis_memory.py:2191-2204`, triggers copy `text` into it), plus embedding vectors. Sealing `facts.text` alone would leave a plain copy of every fact in the index. The index must go, or the seal is theatre.
- Backups list the files by name (`SOURCE_DBS`, `jarvis_backup.py:634`): they carry `memory.db`, `schedule.db`, `habits.db`, `mood.db`, `receipts.db`. A sealed file is useless in a backup unless its key travels too.
- I did not find a single dedicated "writing samples" file; `jarvis_style.py` has exemplars it pulls from stored text. **Open item: confirm where the live PC keeps them before building step 4.** I have not read the owner's live install.

## The design

### 1. Keys
- One 32-byte key per file, each its own Credential Manager entry: `Jarvis Backend/memory key`, `.../schedule key`, `.../habits key`, `.../mood key`, `.../receipts key`. Losing one never loses the others.
- Same fail-closed rule as chat history. Missing library, unreadable key, or a key that does not open the `check` row: that store is **unavailable and says why in plain words**; it never falls back to plain text and never silently starts a fresh empty file.
- The key is never logged and never sent anywhere (rule 3).

### 2. What is sealed, and how
- Sealed text columns, per the table. Plain: ids, timestamps, numbers, flags (they say *when*, not *what*). Mood's `value` (1 to 5) stays plain for charts; this is stated in the app, the same way chat history states its plain columns.
- Each value: `nonce(12) | AES-256-GCM(ciphertext+tag)`, stored in the same column as a BLOB with a one-byte version prefix (`0x01`) so a plain row and a sealed row are told apart and a half-finished migration is readable.
- Associated data = `table | column | row id`, so a value cannot be copied to another row or column and still open.

### 3. Search over sealed facts (the hard part)
- **Keyword index:** drop `facts_fts` and its triggers from disk. Build the same FTS index **in memory** after the key is read, at startup and on each write. Nothing about it reaches disk.
- **Vectors:** an embedding leaks a lot about its sentence. Two honest options: (a) keep vectors plain and say so in Settings, (b) seal the vector blobs and load them into memory at startup. Recommendation: **(b)**, because it costs only startup time and removes the leak. It is the owner's call (see the questions below). Speed on the real database size must be measured on the PC before it ships.

### 4. Habits and mood stay out of the agent (standing rule)
Habits and mood must **never become agent tools or tool-router targets** (`test_learning_exclusion.py`, 2026-11-02). Encryption must not change that:
- Their modules are the only code that holds their key. The key is not passed to `jarvis_agent`, the tool router, the recall pipeline or the learner.
- Unlocking happens inside `jarvis_habits` / `jarvis_mood` on a call from the existing `jarvis_schedule` fast path, not through a new tool.
- No new `TOOLS` entry, no gate row, no recall source. A new test must assert the key target names appear in no agent or router module, and the existing learning-exclusion test must stay green.
- Sealed words are never fed to the learner, even decrypted.

### 5. Migration, one file at a time
Order: `mood.db` (smallest, easy to verify), `habits.db`, `receipts.db`, `schedule.db`, then `memory.db` (largest, riskiest). Each file has its own switch, OFF by default, and turning it on raises an approval card like any other change. Each follows the same steps:

1. **Pre-check.** The key can be created and read back; the disk has room for two copies; Atlas is not mid-write (take the store's lock).
2. **Backup first.** Copy to `<file>.pre-encrypt.<date>` using SQLite's online backup, then open the copy and compare row counts. No verified copy, no migration. Stop.
3. **Seal into a new file**, `<file>.sealed.tmp`, never in place. The live file is untouched while this runs.
4. **Verify.** Open every sealed value and compare it to the backup copy, row for row. Any mismatch deletes the tmp file and reports; the live file was never changed.
5. **Swap.** Rename live to `<file>.plain.<date>`, rename tmp to the live name, then run the store's normal open and a read test. If that fails, rename back automatically.
6. **Keep the plain copy** for 7 days, then ask the owner before deleting it. A plain copy left on disk defeats the point, so the card says so plainly, and "Delete the plain copy now" is one tap once the owner is satisfied. Deleting uses the same overwrite-then-delete care as chat history (`secure_delete`, VACUUM).

### 6. Rollback
- **Automatic:** any failure before the swap leaves the live file untouched; any failure just after the swap renames back.
- **Manual:** a "Decrypt this file back" action does the same seal procedure in reverse with the same checks, behind an approval card. Works as long as the key exists.
- **If the key is lost** and no plain copy or backup remains, that file is unrecoverable. This is the cost of encryption and is said on the card before the switch is turned on.

### 7. Backup and restore
- Backups must carry each key inside the already-encrypted archive, exactly as chat history's and the medical key already are. A backup that carries a sealed file without its key is refused (the existing rule: leave the file out rather than ship something nobody can open).
- Restore onto a fresh Windows account: restore the key into Credential Manager **first**, verify it opens the file's `check` row, then put the file in place. If the key will not open the file, the restore stops and the old file is not overwritten.
- **Restoring an old backup made before encryption** onto an encrypted install: the plain file is accepted, then offered for sealing through the same migration. It is never loaded as-is without telling the owner.
- Archive format gets a version bump so an older Atlas refuses a newer archive with a clear message instead of misreading it.
- Test needed: round trip (seal, back up, wipe, restore, open) for every store, in `test_backup.py`'s style.

### 8. Phone parity
The phone does not hold these databases; it asks the PC over `JARVIS-API`. So:
- **Nothing to migrate on the phone**, and it needs no key for them. Decryption happens on the PC; the phone sees the same JSON as now. Record this under "One-sided on purpose" in `docs/ARCHITECTURE.md` section 8 when it is built.
- **Phone-held copies to check:** `UpcomingCache` (a plain `SharedPreferences` JSON of upcoming reminders) is the one phone cache that holds reminder words unsealed. Move it to the Keystore-backed encrypted preferences the app already uses for `CapturedNotifications` and `TokenStore`. Small, separate, safe.
- Settings wording: one line per file in both apps, "Stored scrambled on this PC" with the on/off state read from the PC, same words in both.

### 9. Audit and tests (owed by the build)
- Per store: seal/open round trip, wrong key fails closed, tampered ciphertext fails, moved row fails (associated data), half-finished migration recovers, rollback restores the exact bytes, key lost reports plainly.
- Memory: search results identical before and after sealing on a fixed fixture; no plain fact text anywhere in the file's bytes (a grep over the raw file must find nothing).
- Habits/mood exclusion test as in section 4.
- Backup round trip as in section 7.
- Two-file rule: every change in `backend/` and `jarvis-backend/`; run the three twin checks. New gate rows, if any, go through the repair tool, not a patch.

## What this design does not claim
- It does not protect against malware that runs as the owner **while Atlas is unlocked**: it can ask Credential Manager for the key too. It protects files copied off the disk, sync folders, backups taken without the key, and casual reading.
- File names, sizes, row counts and timestamps stay visible.
- The 0.1-false-accept style claims are unrelated; nothing here has been measured on the owner's PC yet.

## Questions for the owner
1. **Vectors:** seal them too (recommended, slower startup) or leave them plain and say so?
2. **Order:** start with `mood.db` as a trial run (recommended) or start with `memory.db` because it is the real gap?
3. **Plain leftover copy:** keep for 7 days then ask (recommended), or delete as soon as verified?
4. **Where the key backup lives:** inside the existing encrypted backup archive (recommended), or also printed as a recovery code like decks?

## What must be tried on the owner's PC, never from here
The real Credential Manager entries, the real files, search speed at real size, and a real restore on a second account.

## Status, 2026-12-11: memory.db is built (switch off), the rest is still to do

The owner chose **memory first** and **lock the whole file** (SQLCipher) over the
column sealing this plan describes. So section 2 (sealed columns), section 3 (search over
sealed facts, vectors) and the per-column key list do **not** apply to `memory.db`: the
whole file is scrambled, which covers `facts_fts` and `facts_vec` with no extra work.
Sections 1 (key, fail closed), 5 (migration: verified backup, new file, verify, swap,
swap back), 6 (rollback) and 7 (backups carry the data) were followed. What was built is
`backend/jarvis_sealed_db.py` (twin in `jarvis-backend/`), with `jarvis_memory.py`,
`jarvis_backup.py` and `jarvis_data_health.py` opening through it, and
`backend/test_sealed_db.py` proving it.

Differences from the plan, said plainly:

- **The key is not carried in backups yet.** The plan's section 7 puts each key inside the
  encrypted archive. The build instead puts a **plain copy of the memory inside the
  already-encrypted archive**, so a backup always restores, with or without the key. The
  restored file is plain and the switch locks it again. Carrying the key as well is still
  open and is only needed if the owner wants the archive's memory to stay locked.
- **(Superseded by the third pull request, below.)** No approval card yet. The switch was `[memory] encrypt = true` in the settings file, or
  `python jarvis_sealed_db.py lock` with Atlas closed. A card needs a backend route and a gate row (through the repair tool).
- **(Superseded below.)** Both apps' Settings line was not built yet.

**Update, same day (second pull request):** `schedule.db`, `habits.db`, `mood.db` and `receipts.db` can now be locked the same way, each with its OWN key ("Jarvis Backend/schedule key", "... habits key", "... mood key", "... receipts key"). Their stores open through `jarvis_sqlite.connect` (receipts through its own `_connect`), which hands a locked file a keyed connection that still closes at the end of `with` and raises sqlite3's own error classes. There is no per-file switch: the file's own state is the truth, and the owner locks with `python jarvis_sealed_db.py lock --all` (Atlas closed). Habits and mood stay out of the agent: the key names are built inside `jarvis_sealed_db.py`, which no agent or router module imports.

### Field test the owner runs on the PC (nothing here was driven on a real PC)

1. Close Atlas. In PowerShell: `python jarvis_sealed_db.py status` - it should say memory is a plain file.
2. `python jarvis_sealed_db.py lock` (or `lock --all` for memory, reminders, habits, mood and receipts). It prints that memory is locked and a plain copy was kept.
3. Start Atlas. Ask it something it learned about you. It should answer as before.
4. Open Settings -> memory in the desktop app and the phone's memory list: the same facts show.
5. Take a backup, then restore it on a spare folder or account: memory comes back.
6. Only when all that is fine: `python jarvis_sealed_db.py delete-plain-copies`.
7. Say which of these worked in the thread. Anything not driven is written down as NOT TESTED, never as passed.

**Update, same day (third pull request):** the approval card and the Settings line exist. `GET`/`POST /api/lock` (`jarvis_lock_card.py`, plug-in `lock-settings`) lists `memory`, `schedule`, `habits`, `mood`, `receipts` and the new `corrections.db`, and one tap raises ONE card (`lock_private_file`, tier `ask`). Nothing locks without a person's yes, and an approved change is made the next time Atlas starts (`lock-pending.json`; a file still in use stays pending). Off by default: nothing is requested until someone taps. Desktop: Settings, "Lock private files". Phone: Brain, "Lock private files". `docs/JARVIS-API.md` section 239.

### Field test rows for the lock card (NOT TESTED - nothing here was driven on a real PC or phone)

| # | Step | Expect | Result |
|---|------|--------|--------|
| L1 | Desktop Settings, "Lock private files": open it | six rows with their states; every button says "Lock..." or "Unlock..." | NOT TESTED |
| L2 | Tap "Lock..." on Mood log, then say NO on the card | nothing changes; the line says the card was turned down | NOT TESTED |
| L3 | Tap it again and say YES, then quit and start Atlas | the row said "Will be locked when Atlas next starts" before the restart and "Locked" after; the file's first bytes are not `SQLite format 3` | NOT TESTED |
| L4 | Phone, Brain, "Lock private files" | the same six rows and words as the desktop; a tap shows "Waiting for your approval", never "Locked" | NOT TESTED |
| L5 | Phone: tap "Lock..." for Memory, approve on the phone Home card | PC row shows the pending sentence; phone holds no key and sends no file | NOT TESTED |
| L6 | Unlock Mood log the same way | after the next start the file opens as a plain file; the plain copy is still there | NOT TESTED |
| L7 | Lockdown on, then a lock request | the card still needs a person; no push is sent | NOT TESTED |
