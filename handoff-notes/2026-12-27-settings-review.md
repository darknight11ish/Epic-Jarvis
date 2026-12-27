# Handoff: settings, search and what's-new review (2026-12-27)

Status: review done, fixes approved, **no code written yet**. Work was paused
by the owner on 2026-12-27.

## Approved by the owner
Card choice "Everything, plus tidier menus" (2026-12-27):
1. Fix the PC settings search order.
2. A small, easy-to-dismiss "what's new since the last update" notice on the PC
   and the phone: features first, bug fixes below, a "Show more" under each item.
3. Change the three headings that still say "Jarvis".
4. Regroup the settings menus on both apps. Show the owner the new grouping
   before moving anything.
Build after the merge queue finishes. Account switching was NOT approved.

## Findings
- Search bug: `jarvis-desktop/src/settings-search.js`, `orderMatches()` uses
  `bar.nextSibling` (the `#menus-hidden-bar`) as its anchor. After the first
  keystroke that is a card the search itself moved, so typed queries come out in
  the wrong order (typing "update" puts "Check for tool updates" first and
  "Updates" drops out of the top five). Pasted text is fine.
  `tests/settings-search.mjs` uses `fill()`, so add a test that types with
  `pressSequentially`.
- "volume" finds nothing. "theme" (pasted) matches 32 cards, probably because
  near-miss matching also applies to body text (guess).
- Phone search (code read, not run): results stay in screen order, not ranked.
  Updates is not in Settings; search points to "Platform checks".
- No what's-new pop-up on either app. A change history exists (Help/Tutorials,
  `jarvis_changelog.py`, `/api/recent-changes`); the phone also lists changes
  before an update (`ReleaseNotes.kt`). Changelog entries have no
  feature/bug-fix tag, so one is needed for item 2.
- PC menus: one long page, about 55 jump links; voice split between "Talk and
  voice" and "Voice and sound"; "On this PC" is a mix of unrelated things;
  headings "How Jarvis talks", "Folders Jarvis may look in", "What Jarvis can
  reach".
- Accounts: one email mailbox and one login per website, no switching
  (website logins are PR #2498, open when checked).

## Also required (CLAUDE.md)
New features get their own audit, both apps, and a `changelog.d/` fragment.

## Next step
Start with item 1.
