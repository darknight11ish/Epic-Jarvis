---
title: Atlas does the right thing with times and actions
status: done
area: chat
aliases: do the right thing, group 5
updated: 2027-01-02
---

# Atlas does the right thing with times and actions

## What Mark asked

Group 5 of the fix plan: "in 3 months" is not 3 minutes; "make that 15
minutes" changes the timer; "move my alarm" never moves a pill reminder;
"next week" and "on Friday" read the right days; a repeated tool call runs
once and a Deny stops the rest of that step; Atlas checks something happened
before it says so.

## Where it stands

Built on 2 January and covered by automated tests. Not yet tried on the PC or
the phone.

Still open: "am I free at 3?" and "what's my next event?" read Atlas's own
calendar only, not Google Calendar.
