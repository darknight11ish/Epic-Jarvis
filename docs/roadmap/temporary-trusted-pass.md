---
title: Temporary trusted pass (no cards for one job for an hour)
status: planned
area: approvals
aliases: trusted mode, trusted pass
updated: 2026-12-16
---

# Temporary trusted pass (no cards for one job for an hour)

## What Mark asked

For example: for the next hour, no cards for pull request review on epic-jarvis.

## Where it stands

The design is written and the grant engine exists (jarvis_grants.py), but it is not wired to the chat or the gate. The PR worker (open) is the other way to get hands-off reviewing.

## Open decisions

- A time limit on the PR worker, or full trusted mode as the design describes?

## Links

- [Design](https://github.com/darknight11ish/Epic-Jarvis/blob/main/docs/PLAN-CARD-AND-TRUSTED-MODE.md)
- [PR #2171 - PR worker, open](https://github.com/darknight11ish/Epic-Jarvis/pull/2171)
