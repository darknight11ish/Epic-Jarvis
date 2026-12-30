---
title: Old update backup folders pile up
status: done
area: updates
aliases: backup folders, deploy backup cleanup
updated: 2026-12-30
---

# Old update backup folders pile up

## What Mark asked

There were 120 _jarvis-deploy-backup-tool-* folders on the PC and counting.

## Where it stands

Built: after an update Atlas offers one card that trims old update copies, keeping the newest ten and the last two weeks. Not tried on a device as far as the field-test records show.

## Links

- [Storage check](https://github.com/darknight11ish/Epic-Jarvis/blob/main/backend/jarvis_storage_health.py)
- [Where the folders are made](https://github.com/darknight11ish/Epic-Jarvis/blob/main/tools/reconcile_live_backend.py)
