---
title: Old update backup folders pile up
status: planned
area: updates
aliases: backup folders, deploy backup cleanup
updated: 2026-12-16
---

# Old update backup folders pile up

## What Mark asked

There were 120 _jarvis-deploy-backup-tool-* folders on the PC and counting.

## Where it stands

The storage check already recognises these folders as leftovers it can list. Nothing removes old ones automatically after a good update.

## Open decisions

- How many to keep (suggestion: the newest 3), and whether removing them needs a card each time or a standing setting. Deleting them cannot be undone.

## Links

- [Storage check](https://github.com/darknight11ish/Epic-Jarvis/blob/main/backend/jarvis_storage_health.py)
- [Where the folders are made](https://github.com/darknight11ish/Epic-Jarvis/blob/main/tools/reconcile_live_backend.py)
