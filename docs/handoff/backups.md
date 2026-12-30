# Hand-over: backups (30 December 2026)

Work paused by the owner ("Assign all current work to Claude code sessions for
now. Pause work and reassign it"). No pull request was opened. **Do not merge
this branch until the list under "Left" is done.**

## His decisions

- **Newest 5** (30 December): keep the newest five daily backups, not two weeks.
  No monthly copies. Older ones only if marked "Keep this one".
- **All four fixes** (30 December): a safer restore that says what it changes and
  asks about permission settings; warn and stop deleting if data vanishes; tell
  him when a backup fails or is old; check the recovery code every 3 months.
- Earlier (29 December): one approval for daily backups; before-update, USB and
  second PC extras, each hideable; both old Windows backup jobs stay until a
  restore of a new backup has been tried on his PC.

Design: `/mnt/project-files/atlas/backup-design.md`. Panel findings:
`/mnt/project-files/atlas/backup-team-review.md`.

## Done

The first Backup section is already merged into `main`. This branch adds, on top
of it, both picks above:

- Retention: one copy for each of the newest five days, plus every copy of the
  latest day (so repeated "Back up now" presses do not push older days out, and
  the before-update copy stays that day). **This reading of "newest five daily"
  is Claude's; say so to him.**
- Vanished data holds all cleanup (`jarvis_backup_auto.watch`).
- Notices, a briefing "Backups" line, and the chat answer to "when was my last
  backup" say what is wrong.
- `POST /api/backup/code/check`; desktop "Check my code".
- Restore leaves permission settings alone unless ticked, and says what it
  changes and does not carry.
- Desktop screen, Rust commands, phone wording, docs, changelog and decision
  fragments.
- A second Claude audited it and found 11 faults. Fixed: 1-6, 8, 10, and part of
  11 (by hand, "old" is now a week). 7 is handled by the retention rule above.

## Checked

- `test_backup` 616/0, `test_backup_auto` 112/0, `test_base_matches_repo` 176/0.
- `cargo fmt --check` and Windows-target clippy clean.
- `check_parity` and `check_docs_map` clean.
- `tests/hud-shell.mjs` passes again after copying `invoke-budget.js`.

## Left

- Run the full `python3 backend/run_suites.py` again. The run made while files
  were still changing failed `test_backup*` for that reason only;
  `test_attached_file` (2) and `test_ai_news` also fail on `main`.
- After the audit fixes, rerun `test_rules`, `test_briefing`, `test_self_code`,
  `test_shipped_modules`, `check_feature_list` and
  `gen_feature_guide_catalogue.py --check` (they passed, or were regenerated,
  before those fixes).
- Audit item 9 is not changed on purpose: restoring an older backup, or deleting
  many chats, can raise the "much less is there" warning. It deletes nothing,
  and "I meant to remove it" clears it.
- Tests still to add: the notice after a failed manual run; an unreadable backup
  folder; accepting while a database is unreadable.
- Not run: the desktop screen tests (no browser here), the Android build,
  anything on Windows, and no real restore.
- Ideas from the research team, not asked for by him: a printable recovery sheet
  and a repeat restore drill. A second PC, a cloud sync folder and a VPN are not
  confirmed for him.
