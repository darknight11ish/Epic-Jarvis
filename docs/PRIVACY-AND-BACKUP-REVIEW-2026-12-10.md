# Atlas privacy and backup review (2026-12-10)

**What this is.** A plain-words read of what Atlas keeps about you, how each
thing is protected, and how you get it back. It is built from the code and the
existing audit pages (`docs/AT-REST-2026-10-18.md`, `docs/DATA-BACKUP.md`,
`docs/SNAPSHOT-ENCRYPTION.md`, `docs/MEDICAL-STORE.md`, DEF-055 in
`docs/DEFECT-REGISTER.md`), read on `origin/main` `5afa652`.

**What this is not.** I did not look at your real PC or your real data. Nothing
below says what is on your disk today. Where a claim needs the PC, it says so
and gives a command to check.

## The short version

- Your **chat history, study decks, medical record and voice profile are
  encrypted** on the disk. Backups are encrypted too.
- Your **learned facts (memory), reminders, habits, mood, goals, receipts and
  writing samples are NOT encrypted** inside Atlas. They sit in plain database
  files in `~/.openjarvis`, protected only by your Windows account (and
  BitLocker, if you have switched it on). This is a known, written-down gap
  (DEF-055), not a surprise.
- **Backing up is a button you press** ("Back up now"). Nothing presses it for
  you. A second, automatic weekly copy exists, but I could not confirm it runs
  on your current PC.
- **Your voice profile is deliberately not in a backup.** After a restore on a
  new PC you record your voice again.

## What Atlas stores, and how it is protected

| What | Where | On disk | In the `.jbak` backup? |
|---|---|---|---|
| Chat history (including voice transcripts) | `chat-history.db` | **Encrypted** (AES-256-GCM per row, key in Windows Credential Manager). Fails closed: if it cannot encrypt, it records nothing. | Yes, key travels inside |
| Study decks and study record | `study.db` | **Encrypted** (own key, Credential Manager) | Yes, key travels inside |
| Medical record | `medical/health.db` | **Encrypted** (own key) | Yes, key travels inside |
| Voice profile and wake-word verifier | `voice/` | **Encrypted** (sealed with a key in Credential Manager) | **No, on purpose** (the key is locked to this PC) |
| Learned facts about you | `memory.db` | **Plain** | Yes |
| Reminders, jobs, goals, projects, tasks, calendar, feedback, corrections | `schedule.db`, `goals.db` and others | **Plain** | Yes |
| Habits and mood | `habits.db`, `mood.db` | **Plain** | Yes |
| "Write Like Me" samples (your own words) | `voiceprint.db` | **Plain** | Yes |
| Receipts (what changed, with before/after snapshots) | `receipts.db` | **Plain**, capped, freed bytes zeroed | Yes |
| Notes folder | `notes/` | Plain files | Yes |
| Settings (`config.toml`, `*.json`) | settings folder | Plain, checked to hold no secret | Yes |
| Passwords, API keys, tokens | Windows Credential Manager | **Encrypted by Windows**, never in a file | No (never written out) |
| Old file versions Atlas keeps before changing a file | `guardian/` | **Plain** (compressed only), up to 250 MB, no age limit | No, on purpose |
| Logs | `logs/` and app logs | Plain, 90 days, ids and counts only | No |
| Pending approvals, audit trail | `approvals.db`, `audit.db` | Plain | No, on purpose (restoring a stale one would mislead) |

"Plain" means anyone or anything running as your Windows account, or anyone who
takes the disk if it is not BitLocker-encrypted, can read it. Encryption in
Atlas is aimed at the disk leaving your hands (a stolen laptop, a resold PC, a
synced folder), not at hiding things from you.

## How backup and restore work

**The button.** Settings, Backups, "Back up now" (or the phone's Back up now).
It writes one locked `.jbak` file into the folder you picked and shows a
**recovery code once**. It keeps the newest 5.

**Restore.** Pick a backup, see a preview of what it holds, approve the card,
and confirm with Windows Hello. Atlas first backs up your *current* data with a
fresh code, so the restore itself can be undone. A restore only comes from the
PC, not the phone.

**The weekly copy.** A Windows scheduled task (Sundays 03:00) makes a sealed
`.jba` snapshot of your data. Its key lives in Credential Manager on that
Windows account, so it opens **only on that PC and account**. It is a safety
net, not a disaster-recovery copy.

**Checking, read-only, on the PC:**
`py -3 tools/jarvis_data_backup.py status` and
`py -3 tools/check_openjarvis_acl.py`.

## Gaps, most important first

1. **Memory and most other personal databases are not encrypted (DEF-055).**
   Learned facts, reminders, habits, mood, receipts and writing samples are
   plain. Fixing it needs a design plus a careful migration of live data, so it
   is not a small fix and I did not attempt one.
2. **One recovery code opens everything in a `.jbak`**, including the chat and
   deck keys. If it is lost, that backup is useless; if it leaks, that whole
   backup is open. Keep the code off this PC (a password manager or paper).
3. **No automatic locked backup.** The `.jbak` needs you to press the button,
   because each one needs a new code you keep. If you forget, nothing is
   backed up on that path. Check the age of your newest `.jbak`.
4. **I cannot confirm the weekly task runs on this PC.** The docs describe it
   on an older install path (`C:\Users\alex`). Your current PC user is
   different. Run the `status` command above to see when it last ran.
5. **Not carried by any backup:** your spending limits
   (`chatbot/api-money.json`, three numbers, a stated gap), paired devices
   (on purpose: restoring would re-allow a phone you removed), and the data
   removal tracker `privacy/tracker.db` (excluded until its writer lands; its
   own comment says that change must decide how to carry it).
   **Since 2026-12-23 the tracker is in the locked `.jbak`.**
6. **Erased facts stay in older backups** until those age out (5 kept). This is
   a stated rule, but worth knowing: "Forget" does not reach into a `.jbak`.
7. **Voice profile needs re-recording after a restore on a new PC.** Safe, but
   a surprise if not told. The restore path says so.
8. **Old plaintext weekly snapshots** from before 2026-10-18 are not deleted by
   the tool. Atlas prints the one `Remove-Item` line to clear them; check they
   are gone.
9. **Guardian copies of files** are plain and have no age limit, only a size
   limit.

## What I suggest, in order

1. Press "Back up now" and store the code somewhere that is not this PC.
2. Run the two read-only checks above and send me the output if you want me to
   read it.
3. Decide whether memory encryption (DEF-055) is worth a project: it is the one
   large privacy gap left. I would do it as a design first, then a migration
   with a rollback, off until you turn it on.
4. A small, safe follow-up if you want it: carry `api-money.json` in the
   backup (needs subfolder support in the archive layout; it touches
   `backend/` and `jarvis-backend/` and the backup tests, so it should be its
   own PR).

I made no code change in this review. Nothing here is a fix, because none of
the gaps has a small, safe fix: each one changes how live data is stored or
what a backup file contains.
