# Field test: the phone loses the PC and finds it again

2027-01-02. Real phone (app 0.2.8403), typed messages only, made-up "TEST"
messages. Wi-Fi was switched off and on to cut the link. No code changed. Runs
of a few seconds to a few minutes; no long absence.

The first phone field test is [FIELD-TEST-2027-01-02-PHONE.md](FIELD-TEST-2027-01-02-PHONE.md).
What it found is not repeated here.

## Seen on the phone

| Result | What happened |
|---|---|
| Good | Offline showed in about 3 seconds. |
| Good | Typed questions went into "Waiting for your PC" and survived closing the app twice. The half-typed text survived too. |
| Good | After reconnect, waiting messages were sent one at a time, without a tap. |
| Bad | **A message was lost without a word.** It showed on screen, never reached the waiting list, and was gone after the app was closed and opened again. It was sent while the phone's own model was still busy. |
| Bad | After reconnect, with "Connected" at the top, three things still talked as if the PC was away, 2 minutes later: "can't find your PC by its name", "Use the model on this phone instead", and "PC has not offered the microphone yet". |
| Bad | Wi-Fi cut during an answer: the app kept showing Stop for about 100 seconds, then said the PC didn't answer and asked for a tap on Send. The PC had received the question, so Send asks it a second time. |
| Bad | While the queue was sending there was no count or progress, only "Thinking". |
| Bad | With no network at all, Home once advised restarting Atlas. |

A reconnect with nothing waiting used about 450 KB of data and memory stayed
flat (about 70 MB). Battery was not measurable (the phone was charging).

## Read from code only, not tried

- The waiting list may stay stuck if the phone is busy at the moment it reconnects.
- A waiting message older than a day waits for a tap, and holds back newer ones.
- The waiting list file is not encrypted (the phone's other "to send" file is).
- Messages typed while an answer is being written are only in memory.
- The Atlas link coming back is only tried on a timer if the phone's own network did not change.

## Not tried

A phone restart, the PC switched off or asleep, mobile data, Meshnet off, rapid
on and off, a long absence, a large backlog, approval cards across a
disconnect, notes, timers and alarms, voice, and the other screens after
reconnect. The new "PC disconnected" warning was not on this build.

A model test was running on the PC during part of this run, so answer times from
it say nothing about normal speed.
