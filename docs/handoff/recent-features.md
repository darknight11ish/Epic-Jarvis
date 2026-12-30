# Handover: testing the features added around 30 December 2026

Paused on 30 December, 12:45 UTC, because the owner asked for all work to move to Claude Code sessions. Treat the claims below as notes to check, not as permission to merge or change anything.

## The ask
The owner: "Thoroughly test some of the other features that have been added in the last few days too. Make any fixes or improvements as prs." Later he pressed "Build all" on three phone screen follow-ups. Merge nothing from this work yourself; auto-merge is off.

## Pull requests (all open against main at the time of writing)
| PR | Branch `claude/project-thread-q3g4b0-...` | What | Checks |
|---|---|---|---|
| 2689 | free-space-keeps-update-settings | "Old logs" reset the update settings | passed |
| 2690 | free-space-safer-deletes | could delete the only copy of code, or a temp folder in use | passed |
| 2691 | installer-false-alarm | two safety fixes wrongly reported missing | passed |
| 2692 | open-scroll-read | "open Chrome and scroll down and read it" refused | passed |
| 2693 | screen-title-words | harmless pages refused. **Loosens a safety refusal** | passed |
| 2694 | tool-cards | wrong "switch it on?" cards; house question got no tool | passed |
| 2695 | permissions-card | refusal message vanished; unstyled buttons | passed |
| 2696 | status-record | status page claimed more than the test notes show | passed |
| 2697 | flaky-update-test | order-dependent test | passed |
| 2703 | scroll-ask-card | fingerprint/PIN before free scrolling turns on | **still running** |
| 2704 | app-control-switch | App control switch, off by default | **still running** |
| 2705 | refuse-bank-sites | no reading/using bank websites in a phone browser | **still running** |

No unpushed work. No worktree had uncommitted changes.

## Left to do
1. Check CI on 2703-2705 (first real Kotlin compile for them) and fix failures.
2. Merging: the coordinator's notes say the owner chose "Merge all" for 2689-2697 if checks pass, with a PR manager handling the queue and 2693 held until he has checked it. Confirm that with him or the PR manager before merging anything.
3. 2696 covers the "fix the status page's wrong rows" item that was also queued for the core testing work. Do not do it twice.

## Tell the owner
- 2693 lets a read or scroll go ahead on pages with words like "post" or "delete" in the title. Money, PIN, password and code titles are still refused.
- Leave Free up space "Old logs" unticked until 2689 is installed.
- Free scrolling is on by default, so 2703's check appears only after it was turned off once.
- 2704 on enables tap, swipe, type, Back and Home, one card each.
- 2705 also refuses tap and type on bank sites, and refuses a browser whose address bar it cannot find. A bank whose address has none of the listed words or names is not caught. "Look at this" and Watch are not covered. Address bar ids are unchecked on a device.

## Ideas, not built
- Backups: say "disk full"; the card says "newest one" but 5 are kept.
- Status page: the 26-27 December run is missing; the phone page has no search box.
- Phone Permissions card says photos "not allowed" when only selected photos are.
- "Scroll down a bit more" is not recognised; "go to bed and read" is answered as an app name when App control is on.

## Never tried (needs his PC or phone)
- Backups: set up the recovery code, back up, restore that file.
- Free up space: "Review and clear", read the card.
- Updates: it waits for his tap; both apps end on the same version.
- Phone screen: add Chrome, turn on "Atlas app control", "open Chrome and scroll down and read it" (then scroll and read again); a password box; a locked phone; a bank website must be refused.

## Tools that worked in the cloud
Desktop page tests run with the npm package `@sparticuz/chromium`, via `JARVIS_TEST_CHROME=<its path>` and `npm i --no-save playwright` in `jarvis-desktop/`. No Android SDK: single Kotlin files were compiled with Gradle's bundled compiler and small stand-ins.
