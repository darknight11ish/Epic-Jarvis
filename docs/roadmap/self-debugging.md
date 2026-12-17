---
title: Atlas explains why something failed, and how to fix it
status: planned
area: self-knowledge
aliases: why did it fail, debug yourself, troubleshooting
updated: 2026-12-16
---

# Atlas explains why something failed, and how to fix it

## What Mark asked

Ask "why is your update failing?" and get a plain answer with fixes. Also a list of questions worth asking.

## Where it stands

Atlas can say whether both halves of an update match, and has a self-test. It does not yet read the update log and explain a failure.

Questions this should answer:
- Why did my update fail?
- Why did that tool not run?
- Why was that answer slow?
- Why can't the phone reach the PC?
- Why didn't Hey Atlas wake up?
- What did you try, and what stopped you?

## Links

- [Self-test](https://github.com/darknight11ish/Epic-Jarvis/blob/main/backend/selftest.py)
- [PR #2162 - background jobs say how far along, open](https://github.com/darknight11ish/Epic-Jarvis/pull/2162)
