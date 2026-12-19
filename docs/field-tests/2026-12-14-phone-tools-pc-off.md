# Field test: timers, alarms, reminders and notes on the phone with the PC off (2026-12-14)

**Status: NOT RUN.** Proved by automated tests only (`jarvis-client/.../offline/PhoneToolsTest.kt`).
Nothing below has been driven on the owner's phone, and none of it counts as a PASS until it is.

Setup: turn the PC's Atlas off (or switch off the PC's network) so the phone shows the link as down.
"Phone tools while your PC is off" is on by default (Home, More, Local AI).

| # | Do this (type in the chat box) | You should see | Result |
|---|---|---|---|
| T1 | `set a timer for 2 minutes` | Under the box: "Asked this phone's Clock app for a 2 minutes timer...". The Clock app shows a 2-minute timer running, and it rings after 2 minutes. | NOT RUN |
| T2 | `set an alarm for` a time 3 minutes from now, with AM/PM | "Asked this phone's Clock app for an alarm at ... today". The Clock app lists it, and it rings. Note whether the Clock app opened its own screen or stayed hidden. | NOT RUN |
| T3 | `remind me to check the oven in 1 minute` | A 1-minute timer labelled "check the oven" rings with that label. | NOT RUN |
| T4 | `take a note: field test note` then `show my phone notes` | "Saved on this phone..." then the list shows the note. The Local AI screen says "Notes kept on this phone: 1". | NOT RUN |
| T5 | `turn off phone tools`, then `set a timer for 1 minute` | The first says phone tools are off; the second says nothing was set, and no timer appears. Turn it back on after. | NOT RUN |
| T6 | With the PC ON again, `set a timer for 1 minute` | The PC's own timer runs (the phone does not hand it to the Clock app). | NOT RUN |
| T7 | With the link showing connected but the PC's Atlas stopped, `set a timer for 1 minute` | After the send fails, the reply in the chat is the phone's "Asked this phone's Clock app..." line. | NOT RUN |

What is not covered yet: saying these with the PC off (the phone's own speech-to-text is the next step),
and sending the phone's notes to the PC when it is back (step 3).
