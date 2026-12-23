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
its tools for searching and reading notes (`notes_search`, `vault_read`),
changing them (`vault_write`), work items and goals are not switched on. It can
use the to-do list and reminders.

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

## What I would build

1. **Make it usable**: pick the notes folder in the app, and switch the note
   tools on with one approval.
2. **Your own rules**: a plain note such as "Atlas priorities" where you write
   what matters ("family first, work deadlines next, house jobs on weekends").
   Ranking and plans follow it, and you edit it like any note.
3. **Plan my week**: a proposed list by day, from your notes, to-dos and
   calendar. You keep, move or drop each line; nothing changes on its own.
4. **Tidy session**: group notes by subject, then walk through them a few at a
   time: merge, keep, archive. Merges drafted as one clean note that you see in
   full before saying yes, with the originals kept.
5. **Remove the limits** that skip notes (500, 1,200), since the speed allows it.
6. **Daily check-in**: the three most important things in the morning briefing,
   and a weekly "what slipped".

Steps 2 to 4 lean on the model on your PC, so expect sensible drafts to check,
not decisions to trust blindly. No outside projects were researched for this
review. Open work that touches this: #2337 (several tasks in one message),
#2384 (edit a reminder on the phone), #2392 (plans).
