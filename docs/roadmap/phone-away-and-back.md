---
title: The phone away from the PC, and coming back
status: idea
area: apps
aliases: disconnect, reconnect, resync, while you were away
updated: 2027-01-02
---

# The phone away from the PC, and coming back

## What Mark asked

A full look at what the phone does when it loses the PC and finds it again, then ideas.

## Where it stands

Looked at on 2027-01-02, in the code and on a real phone (short drops only). Nothing built.

- Holds up: approving stays blocked until the phone has re-read what is waiting, and things done on the phone are not sent twice.
- Gap: after a long absence or a PC restart, the phone is not told that a job finished, a reminder fired or a card expired. Shown for the PC side with made-up data; not tried on a phone.
- Gap: "What did I miss?" leaves out background jobs and does not know when the phone was away.
- Gap: Stop, Snooze and edits made while away are not passed to the PC.

- Gap, seen on a phone: one message was lost when the app closed while the phone's own model was busy.
- Gap, seen on a phone: after reconnect, some warnings and the microphone line still said the PC was away.
- Gap, seen on a phone: a cut during an answer says the PC did not answer, though it got the question.
- Not tried: a long absence, a phone restart, the PC switched off, approval cards across a drop.

## Open decisions

- Which of these to fix first.
- If the same thing changed on both, whether to ask or to let the PC win.
