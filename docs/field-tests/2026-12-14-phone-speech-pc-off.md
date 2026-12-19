# Field test: talking to the phone with the PC off (2026-12-14)

**Status: NOT RUN.** Proved by automated tests only (`offline/speech/PhoneSpeechTest.kt`).
None of it counts as a PASS until it is driven on the owner's phone.

Setup: turn the PC's Atlas off so the phone shows the link as down. Open Local AI and switch on
"Android's offline speech" under "Hear me on this phone while my PC is off". For F5, also switch
on Local AI with a model loaded.

| # | Do this | You should see / hear | Result |
|---|---|---|---|
| F1 | Phone unlocked, press the microphone and say "set a timer for one minute" | The microphone is usable with the link down. "Heard on this phone: set a timer for one minute", the phone's voice says the Clock app was asked, and a 1-minute timer runs. | NOT RUN |
| F2 | Say "take a note: field test speech" | "Saved on this phone..." spoken; "show my phone notes" lists it. | NOT RUN |
| F3 | Lock the phone, press the microphone on the lock-screen surface if there is one | "Your PC is off, and this phone only listens to you itself while it is unlocked..." and nothing is heard. | NOT RUN |
| F4 | In Android's settings, check whether the offline speech language pack is installed. If not, try F1 first | Without the pack: the "...is not on this phone. Add it in Android's settings..." line, and nothing is sent. With it: F1 works. | NOT RUN |
| F5 | With Local AI on, ask "what is the capital of France" | The phone's voice says "From this phone: ..." and the chat shows the phone's labelled answer. | NOT RUN |
| F6 | Turn on airplane mode, then repeat F1 | Still works, proving Android's speech stayed on the phone. | NOT RUN |
| F7 | With the PC ON, press the microphone and speak | The PC writes the words as before; nothing says "Heard on this phone". | NOT RUN |
| F8 | Switch the setting to Atlas's speech model, PC off, press and speak | "Atlas's speech model is not on this phone yet..." (until the next step ships). | NOT RUN |
