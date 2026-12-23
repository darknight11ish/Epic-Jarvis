# Analytics and "What Atlas did" (design, 2026-12-23)

**Status: design only. No feature code is written.** The owner's choices are at
the end.

## The idea in three lines

- A new **Analytics** menu in both apps.
- Page 1, **Summary**: a few counts ("12 changes, 3 approvals, 41 connections").
- Page 2, **What Atlas did**: a list in plain words, newest first, with
  **Show details** and **Save to a file**.

It only **reads** what Atlas already keeps. It records nothing new.

## Why it is not called "Activity log"

"Activity" already means three things in the apps: the **Activity** card (past
approvals, Brain -> Work), the **Activity** squares (goal progress) and the
phone's **Live activity panel**. A fourth would confuse. So this design says
**What Atlas did**.

## What already exists (read from the code)

| Record | What it holds | Kept for | Use it? |
|---|---|---|---|
| Receipts (`receipts.db`) | What a change did, before and after, undo | 90 days, newest 5,000 | Yes |
| Approvals (`approvals.db`) | Each card: the kind of action, yes/no/timed out, when, which device. **Not** what was in it (erased when you answer) | I found no code that trims it | Yes |
| What left this PC (`outside-log.jsonl`) | Time, feature, service, size. Never the words | 30 days | Yes |
| Audit log (`logs/jarvis-<date>.jsonl`) | Technical event lines | 90 days | **No** (below) |
| Ledger (`jarvis_ledger.py`) | Tamper check chain, already on the Trust screen | - | No |

**Why not the audit log.** It is written for a programmer, not a person. The
gate blanks most values to "<redacted 40 chars>", so "Show details" would show
nothing useful. Other parts of Atlas write to it directly, without that
blanking. And one optional setting writes prompt text into it. Exporting it
would be a privacy risk.

**What Summary cannot count today**, because nothing saves it: how many answers
Atlas gave, tokens and speed over time (they are shown under an answer, and I
found no code that saves them), and how often each tool ran (the settings file
has a `log_every_tool_call` line, but I found no code that reads it). Counting
these would mean new recording: not in this first version.

Only some actions write a receipt, so the list is **not** every action Atlas
ever took. The screen says so.

## The receipts problem found first

The owner's `receipts.db` was at its 5,000 row cap, with rows that look like
test data. I have not seen the file, so I do not know the cause.

- At the cap, the **oldest rows are deleted**, so real receipts may already be
  gone.
- A possible cause, from reading the code: `backend/run_suites.py` points tests
  at a throwaway folder, but a test file **run by hand** gets no such redirect
  for receipts (the audit log has one; `_where.py` only moves temp files). Not
  proven.

A screen built on this file would show the junk rows as your history. So the
first job is a small separate fix: stop tests writing there, then clear the
test rows after you have seen a sample of them. **Nothing is deleted without
your yes.**

## Mock screens

Desktop: a new tab **Analytics** in the Brain window. Phone: an **Analytics**
section on the Brain screen. Both show the same two pages. All numbers below are
made up.

### Summary

```
 Analytics                      [ Summary ]  What Atlas did
 Show:  ( Today )  (•7 days )  ( 30 days )

 +----------------+ +----------------+ +----------------+
 | 12             | | 3              | | 41             |
 | changes made   | | cards answered | | connections    |
 | 2 undone       | | 2 yes, 1 no    | | 1.2 MB sent    |
 +----------------+ +----------------+ +----------------+

 Who Atlas talked to most
   Web search ........ 22
   Email ............. 11
   News ..............  8

 Counts cover only what Atlas keeps. Not every action is recorded.
```

### What Atlas did

```
 Analytics                        Summary  [ What Atlas did ]
 Show:  ( 7 days )   Kind: ( All )        [ Save to a file ]

 Today
  14:02  Changed a setting: the Live timeout          Show details
  13:40  You said yes: delete a calendar entry (phone) Show details
  11:15  Sent to the internet: Web search, 4 KB       Show details
 Yesterday
  19:30  Ticked a step on a goal                      Show details
  08:00  A card timed out: send an email              Show details

                       [ Show older ]
```

### Show details (opens under the line)

```
  14:02  Changed a setting: the Live timeout
         Before: 2 minutes
         After:  5 minutes
         Kept by: a receipt, until 23 March (or sooner if the list is full)
         [ Undo ]     <- raises the usual approval card
```

For an approval the details are only: kind of action, answer, time asked, time
answered, device. The screen says: *"What was in the card is erased when you
answer, so it cannot be shown."*

### Save to a file

```
  Save what you see (7 days, 58 lines)?
  The file is not encrypted: anyone who can open your Downloads
  folder can read it.
  [ ] Include details (before and after - may hold private words)
  [ Save ]   [ Cancel ]
```

## Privacy rules it follows

- **Stays yours.** Built on the PC, read by your own two apps over the private
  network. Nothing is sent to a cloud model, a web search or a chatbot.
- **No model writes it.** Every sentence is a fixed template filled in by code.
- **Not learned, not read aloud, not in notifications.**
- **Hidden** while App lock or "Hide memory lists and chat history" is on, the
  same as the receipts and history reads.
- **Never in it:** the token, keys, email text, chat words, file contents. The
  file is run through the same secret scrubber again before saving, and if the
  scrubber cannot run, nothing is saved.
- **Temporary (private) chats:** must add nothing to it. To be checked while
  building.
- **Export is your button only.** No schedule, no tool, no model can start it.

## How it would be built (for the developer)

- One new module, `backend/jarvis_activity_log.py` (and its `jarvis-backend/`
  copy), loaded through `plugins/ready/`, like receipts: no patch.
- `GET /api/activity-log?days=&kind=&before=` for the list and the counts, and
  one export route that returns the file's text. Both are reads.
- It reads through each module's own functions (`jarvis_receipts.recent`,
  `jarvis_gate.history`, `jarvis_outside_log`). Receipts stop at 200 rows a
  call and these do not page today, so those functions need a "before this
  time" option.
- Approvals and receipts share no id, so one action can show as two lines ("You
  said yes" and "Changed..."). Version 1 shows both and does not guess.
- Undo uses the existing receipts route and `undo_action` card. No new gate
  rows, no new card.
- Same words in both apps; menu entries in "Show or hide menus";
  `tools/check_parity.py` clean; the usual three-part audit after building.
- `docs/ARCHITECTURE.md` and `docs/JARVIS-API.md` say today there is no receipts
  list screen on purpose; update both.

## Your choices

**1. What should Analytics be in the first version?**

- **Summary and "What Atlas did"** (recommended): only what Atlas already keeps.
- **The list only**: smaller; counts can come later.
- **Also start counting answers, speed and tool use**: richer, but Atlas records
  more about you.

**2. Where should "Save to a file" be?**

- **Both apps** (recommended): the same button, the same warning.
- **PC only**: no private file lands on the phone.

**3. The test rows in your receipts list?**

- **Fix the leak, show you a sample, then delete them** (recommended).
- **Fix the leak and let them age out** (up to 90 days).
