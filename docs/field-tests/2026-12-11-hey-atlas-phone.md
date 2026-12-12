# Field test: "Hey Atlas" on the phone (2026-12-11)

**Status: NOT RUN.** In code and unit tests only: the phone and the PC ship the same
`hey_atlas.onnx`, and the wake rules and wording are tested. **No phone microphone has ever
been driven.** Nothing below counts as a PASS until you write a real result. The false-wake
bar (under about one wrong wake every ten hours) is **not measured**; never write that it is met.

Setup (once): the phone and PC both say "Hey Atlas" (PC: Settings -> Voice; a PC still on
`wake_phrase = "hey_jarvis"` will refuse the phone's wake). On the PC, turn the wake word on
(approve the card). On the phone, open Settings -> Voice and switch on "Listen on this phone".
Allow the microphone and notifications. Write the phone model and Android version here: ___

| # | Where | Do this | You should see | Result |
|---|---|---|---|---|
| W1 | Phone | Switch on "Listen on this phone". | A quiet notification saying it listens for "Hey Atlas", a Stop button on it, and the green mic dot. | NOT RUN |
| W2 | Phone | Screen on, app open, 1 m away: say "Hey Atlas, what time is it", 5 times. | Spoken answer each time. Write how many worked: ___ / 5 | NOT RUN |
| W3 | Phone | Screen on, a different app in front (e.g. YouTube paused), same 5 tries. | Same. ___ / 5 | NOT RUN |
| W4 | Phone | Lock the phone, put it on a table, say it 5 times from 1 m. | It wakes and answers aloud, or not. Write what happens; screen stays locked, which is fine. ___ / 5 | NOT RUN |
| W5 | Phone | Say only "Hey Atlas", wait, then "what is the weather". | It records the next sentence and answers. | NOT RUN |
| W6 | Phone | Say "Hey Atlas" while Atlas is speaking an answer, then "stop". | Speech stops; no crash. (Only on phones with an echo canceller.) | NOT RUN |
| W7 | Phone | Connect Bluetooth earbuds, say it 5 times wearing them. | Wakes? ___ / 5. Which mic heard you: earbuds or phone? ___ (the app now says it under "Listen on this phone": "Hearing you on ..."; write that line, and whether it was right) | NOT RUN |
| W8 | Phone | Turn off the PC's wake word (or turn the PC off). | The phone stops listening and says why; it never sends a clip. | NOT RUN |
| W9 | Phone | Reboot the phone. | It is NOT listening; one "tap to turn it back on" notice appears. Tap it: listening again. | NOT RUN |
| W10 | Phone | Leave it listening 1 hour, TV or video playing 2 m away. Count wrong wake-ups: ___ | Write only the number. The app also counts: under "Listen on this phone" it says how many wakes the PC ignored. Copy that here too: ___ | NOT RUN |
| W11 | Phone | Note the battery % at the start and after 3 hours of listening with the screen off (Settings -> Battery -> Atlas). Start ___ End ___ | Write the numbers and what Android says Atlas used, and the "Battery fell about ...% per hour" line the app shows (needs 30+ minutes, not charging). | NOT RUN |
| W12 | PC | Say "Hey Atlas, what time is it" 5 times from 2 m, then leave a video on for 30 minutes (same as B23). ___ woke / ___ wrong wake-ups | Numbers only. | NOT RUN |
| W13 | Both | Say it near BOTH the phone and the PC. | Write which answered, or both. Note any double answer. | NOT RUN |

Also write down anything odd: a slow start, the notification vanishing, Android showing a
"battery restricted" warning. Anything that differs between phone and PC is a FAIL: write both.
