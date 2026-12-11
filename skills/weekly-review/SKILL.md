---
name: weekly-review
description: Use when the owner asks for a weekly review, 'how did my week go', or 'plan my next week' - look back at what was done and ahead at what is coming, then agree three priorities.
license: MIT
allowed-tools:
  - calendar_read
  - coming_up
  - goals_list
  - notes_search
requires_tools:
  - calendar_read
  - coming_up
  - goals_list
  - notes_search
---

# Weekly review

Written for Atlas by this project (first-party, MIT). Origin: Atlas first-party skill. No code is bundled, and the tools named here are Atlas's own.

## When to use

When the owner asks for a weekly review, 'how did my week go', or 'plan my next week'.

## Steps

1. Read what was on the calendar for the past seven days (`calendar_read`) and what is coming (`coming_up`).
2. Read the owner's goals and their progress (`goals_list`).
3. Search the owner's notes for the same week (`notes_search`) for anything that was written down but not acted on.
4. Write a short review: what got done, what slipped, what is coming. Plain sentences, no table unless asked.
5. Ask the owner to pick up to three priorities for next week, then offer to add them as goals or to-dos. Adding one is its own tool call with its own card.

## Rules this skill keeps

- A skill is instructions, not permission. Every tool call above goes through the approval gate like any other call.
- Atlas does not install anything for this skill, and it names no outside address.
- Not for: making changes while reviewing, or deciding priorities for the owner.
