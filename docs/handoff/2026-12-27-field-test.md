# Field test handoff, 27 December 2026

Stopped early: the owner is low on usage. No test is running.

Versions: desktop Atlas 0.2.1063, phone 0.2.7912, PC model gemma4:26b-a4b-it-qat, General preset.

## Tested
Full detail: `2026-12-27-field-test-notes.md` (story mode, phone cut off from the PC, Atlas Live by
synthetic voice, cloud escalation, Gmail send, reminders, phone shortcuts and tiles).

## Side-by-side run list (PR 2598)
Replies: `2026-12-27-side-by-side-results.jsonl`. Not scored.
- Run: tasks 1 to 14. **Run from the phone, not the desktop window** (the desktop's Incognito is on
  the Atlas bar, which would not send while in the background). Same PC model.
- Seconds are rough: 4 means "4 seconds or less".
- No approval card or cloud offer appeared in tasks 1 to 14. The replies did not say they came from a cloud model.
- Task 8 timer and task 9 reminder were cancelled afterwards, no card needed.
- **Not run or not recorded:** 15 to 20. Task 15 may have been sent when the run was stopped.
  16 and 17 need the two pictures attached.

## Left to do
- Needs the owner (approval, fingerprint or Windows Hello): second test email with an attachment,
  reading email (replies, writing style, email database), drafts, scheduled email with attachment,
  Atlas calendar changes, reverse-engineering rows D10 to D14.
- Free cloud while the PC is off (needs a key); desktop cloud preview "Send it" with the window in front.
- Phone widgets, desktop tray. "Start with Windows" looks off (no startup entry); not tested.
- Once merged and installed: the queue in the notes (PRs 2573 to 2585 and later).

## Problems found, not fixed
- While muted, "are you muted?" answered "I'm not muted". No chat command for mute exists.
- Asked to send with no mail server saved, Atlas said "I cannot send emails" instead of naming the fix.
- "What did I miss?" still says "Jarvis" (PR 2491 covers wording).
- Atlas Live twice missed the next question while showing "Stop talking".

## Fix pull requests
Merged: 2568, 2569, 2570, 2571. Open: 2576 (Start Atlas Live), 2592 (doubled question mark).

## Settings changed and put back
- Gmail server names saved for the test, now blank again. **Mail cannot send or read until they are
  filled in (Settings, Accounts).** The saved sign-in was not touched.
- send_email and draft_email switched on, then off; the settings file matched the earlier copy.
- Atlas muted by a tile press, then unmuted. Phone tile layout restored. Incognito off.
- Test timers, reminders and the test file removed.
- Left: the everyday model server is running (Atlas uses it). A made-up "Test Rose" story is still in
  the Family stories folder, because deleting it was never approved.
