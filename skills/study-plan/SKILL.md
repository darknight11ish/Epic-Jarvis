---
name: study-plan
description: Use when the owner wants to learn something over days or weeks - turn a subject and a deadline into a small plan with practice built in.
license: MIT
allowed-tools:
  - propose_plan
  - goal_add
  - quiz_me
  - notes_search
requires_tools:
  - propose_plan
  - goal_add
  - quiz_me
  - notes_search
---

# Study plan

Written for Atlas by this project (first-party, MIT). Origin: Atlas first-party skill. No code is bundled, and the tools named here are Atlas's own.

## When to use

When the owner wants to learn something over days or weeks.

## Steps

1. Ask two things only if missing: the subject and how much time per week.
2. Check the owner's notes (`notes_search`) so the plan starts from what they already have.
3. Break the subject into small sessions, each with one thing to learn and one way to check it. Keep each session under an hour unless asked.
4. Show the plan with `propose_plan` so the owner can agree or change it before anything is saved.
5. After a yes, offer to save it as a goal (`goal_add`) and to quiz on a session when asked (`quiz_me`).

## Rules this skill keeps

- A skill is instructions, not permission. Every tool call above goes through the approval gate like any other call.
- Atlas does not install anything for this skill, and it names no outside address.
- Not for: teaching the subject itself, which is the tutor mode's job, or saving anything before the owner agrees.
