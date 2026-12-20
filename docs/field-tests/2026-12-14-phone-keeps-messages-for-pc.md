# Field test: messages kept on the phone while the PC is off, sent when it is back (2026-12-14)

**Status: NOT RUN.** Proved by automated tests only (`jarvis-client/.../offline/PcWaitTest.kt`).
Nothing below has been driven on the owner's phone, and none of it counts as a PASS until it is.

Setup: "Keep my messages while my PC is off" and "Send them by themselves when my PC is back" are on by
default (Home, More, Local AI). Turn Local AI's own model OFF for W1 to W6, so only this feature answers.
To make the PC unreachable, stop Atlas on the PC (or switch off the PC's network).

| # | Do this | You should see | Result |
|---|---|---|---|
| W1 | PC off. Type `what is on my calendar tomorrow` and press Send | Send can be pressed with the link down. The reply says it is kept on this phone and goes to your PC by itself. Home shows "Waiting for your PC (1)" with the message, Send (greyed) and Remove. | NOT RUN |
| W2 | Close the app fully (swipe it away), open it again | The kept message is still listed. | NOT RUN |
| W3 | Type a second message, then turn the PC's Atlas back on | Once the link shows connected, the two messages go to the PC in order, the second only after the first is answered. The list empties. | NOT RUN |
| W4 | Turn "Send them by themselves" off. PC off, type a message. PC back on | The message stays listed. Pressing its Send hands it to the PC. | NOT RUN |
| W5 | PC off, attach a photo and send | Nothing is kept; the photo is not listed. | NOT RUN |
| W6 | PC off, use the talk button (phone speech on) | The spoken words are answered on the phone and are NOT listed for the PC. | NOT RUN |
| W7 | Turn Local AI's model ON. PC off, type a plain question | The phone's quick answer appears, followed by the line saying the message is also kept. When the PC is back, the PC answers it too. | NOT RUN |
| W8 | Turn "Keep my messages" off. PC off and Local AI off | Send is greyed again with the link down, as before this feature. | NOT RUN |
| W9 | Pull the network in the middle of a send to the PC (hard to time; optional) | The message is not kept and not resent. If it was from the list, the list says it paused and why. | NOT RUN |

What is not covered yet: a message kept for over a day (it should wait for a tap and say so), and
sending notes saved on the phone to the PC.
