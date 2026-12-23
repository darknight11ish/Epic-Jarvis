# How well does Atlas manage your notes and tasks? (2026-12-23)

**Short answer: Atlas has good, careful tools for single notes and simple lists.
It is not yet something that can take a pile of notes and help you run your
life from them.** It does not plan, make timelines or know what matters to you,
and several note abilities are switched off until you set them up.

How this was checked: reading the code on `main`, running 34 everyday sentences
through the real chat matcher, and timing Atlas on a made-up vault of 2,000
notes (in a Linux test box). **Not tried on your PC, with your notes, or with a
real model.**

## What it can do today (with an Obsidian vault set up)

| You want | What Atlas does |
|---|---|
| Find, read, create, add to, format, rename, move, delete a note | Yes, by chat or in the Notes screen. Changes ask first and can be undone. |
| Tasks written in notes (`- [ ]` boxes) | "What tasks are in my notes" lists the 10 most pressing with a reason each. "Add 1 and 3 to my to-do list" keeps them. |
| Tasks written as plain sentences | "Find to-dos I didn't write as boxes" reads recent notes with the model on your PC. |
| Copies of notes | Finds identical and nearly identical notes (found 120 of 120 practice pairs with 2% to 8% of words changed) and offers to merge or trash them. |
| Organize | "Organize my notes" plans tags and index pages. It moves nothing by default, and first works on a copy of the vault. |
| To-do list | Named lists, due dates, priority, reminders, "coming up". |
| Projects and goals | A work list, goals and steps per project; "what should I work on next" inside a project. |

## How intuitive

Plain commands work well. These went straight to the right place: "add milk to
my to do list", "what tasks are in my notes", "merge my duplicate notes",
"organize my notes", "search my notes for insurance".

These matched nothing and are left to the model: "what should I do today",
"prioritize my tasks", "what are my most important tasks", "plan my week",
"make me a timeline for my projects", "what's overdue", "what's due this week",
"what am I forgetting", "consolidate my notes about the house", "which notes
are out of date", "turn the tasks in my meeting note into to-dos".

**With the shipped settings the model cannot help with most of those**, because
its tools for searching and reading notes and changing them are switched off.
Each has its own switch in the app: Settings, "What asks first", under "Notes
and reading" ("Searching your notes", "Reading your Obsidian vault", "Changing
one note in your vault"). (An earlier draft of this page missed those switches.)

**Setup is harder than it should be.** I found no setting in either app for the
notes folder: you type it into `jarvis-framework.toml` (a settings file) by
hand, and the folder must be a real Obsidian vault.

## How efficient

Fast enough. On 2,000 made-up notes: the task list took 0.3 seconds, the
organize plan 2.4 seconds, the duplicate scan 2.3 seconds.

The limits matter more than the speed if you have many notes:

- The duplicate scan opens only the newest **1,200** notes.
- A chat search looks inside at most **500** notes.
- The Notes screen lists at most **2,000**.
- The plain-sentence task search reads **60** notes changed in the last 90 days,
  and forgets what it found when Atlas restarts.

## How well it recommends tasks and timelines

Weakly.

- The ranking is fixed arithmetic: overdue, due soon, priority mark, already
  started, note changed recently. **You cannot change it**, and it knows nothing
  about your goals, how long a task takes or what depends on what.
- **No timeline or weekly plan** is made from your notes.
- The morning briefing includes Atlas's to-do list, not the tasks in your notes.
- A task with no box, date or priority mark is close to invisible.

## Consolidating notes

- Only copies and near-copies are found. Two notes on the same subject in
  different words ("Boiler" and "Heating") are not suggested.
- A merge **stacks one note under the other**. It does not rewrite them into one
  clean note.

## Fixed during this review

Adding a task from your notes to the to-do list **threw away its due date and
priority**. It keeps them now.

## Built since this review (same day)

The owner chose all three of: usable with your own rules (first), tidying, and
planning the week.

- "What should I do today", "prioritize my tasks", "what's overdue", "what is
  due this week": one ranked list from your notes' tasks and your to-do list.
- A note called **Atlas priorities** steers it: one line per thing that matters,
  most important first, plus `show:`, `ignore:`, `per day:`, `days off:`.
- "Plan my week": a proposed list by day. "Add 1 and 4 to my to-do list" keeps
  lines with their day. The calendar is not counted yet.

Still to build: choosing the notes folder in the app, the tidy session, the
note limits, and the morning briefing using note tasks.

## Your Notion export, when you get to it

Atlas already has "Update your vault from a later Notion export" in the
desktop's Settings. Tried with a practice export: unchanged pages are left
alone, a renamed page is still matched, and every changed page waits for your
choice (yours, Notion's, or both), with old text backed up.

Two weaknesses to fix in the tidy step:

- It cannot tell "only Notion changed" from "you both changed it", so every
  difference asks you the same way. Remembering what Notion said last time
  would fix that.
- A new page with exactly the same words as a note you have is added again
  without saying so.

The first import into a vault lands in its own dated folder, and the duplicate
search only checks the newest 1,200 notes.
