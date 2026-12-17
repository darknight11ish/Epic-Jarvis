---
title: Raise the limit on tools carried between messages
status: idea
area: tools
aliases: max sticky tools, tool picker
updated: 2026-12-16
---

# Raise the limit on tools carried between messages

## What Mark asked

Raise MAX_STICKY_TOOLS (9) so a long chat keeps more tools.

## Where it stands

Unchanged at 9. More tools means a longer prompt and slower replies, so this wants a measurement first.

## Open decisions

- What number, after measuring?

## Links

- [Where the limit lives](https://github.com/darknight11ish/Epic-Jarvis/blob/main/backend/jarvis_agent.py)
- [PR #2109 - shorter tool list switch, open](https://github.com/darknight11ish/Epic-Jarvis/pull/2109)
