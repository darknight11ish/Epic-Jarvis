---
title: Update rolls back: "a ready plug-in could not be added"
status: in-progress
area: updates
aliases: update failure, update failing, rollback
updated: 2026-12-16
---

# Update rolls back: "a ready plug-in could not be added"

## What Mark asked

On 2026-12-16 the update from Settings rolled back and the PC stayed on 0.2.871.

## Where it stands

Cause found and fixed in a pull request that is not merged yet: the updater read the word "skip" inside a plug-in's description as a failed step. The PC still needs the update run after the merge.

## Links

- [PR #2185 - the fix, open](https://github.com/darknight11ish/Epic-Jarvis/pull/2185)
