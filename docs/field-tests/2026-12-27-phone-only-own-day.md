# Field test: a phone with no PC keeps its own day

**Added 2026-12-27. NOT RUN.** Every row is NOT RUN until done on a real phone set up as "Just this phone".
The computer tests prove how sentences are read and what is kept; they prove nothing about alarms,
notifications or the screens on a phone.

**Do rows D1 to D8 in airplane mode** (Wi-Fi and Bluetooth off too): this is the offline check.

| Row | What to do | What should happen | Result |
|---|---|---|---|
| D1 | Type "remind me in 2 minutes to stretch", then lock the phone. | It says the exact time back. A notification with those words comes, with Snooze and Stop. | NOT RUN |
| D2 | Press Snooze on it. | "Snoozed for 10 minutes." It comes again with the same words. No "connecting" notice stays. | NOT RUN |
| D3 | Set a reminder 5 minutes ahead, restart the phone, unlock it. | It still comes. If the phone was off past its time, a quiet "missed" note with its words. | NOT RUN |
| D4 | Set a reminder, swipe Atlas away from Recents, wait. | It still comes with its words. | NOT RUN |
| D5 | "add dentist to my calendar tomorrow at 2 pm", "add milk and eggs to my shopping list", then open My day. | Both show. Delete asks first. | NOT RUN |
| D6 | "turn on my morning briefing at" a time 2 minutes ahead. | A "Morning briefing" notification with today's calendar, reminders and lists. | NOT RUN |
| D7 | "I prefer short answers", then ask the phone model a question (with a model added). | The line shows in How you like your phone; the answer is short. | NOT RUN |
| D8 | Open the talk button and say "remind me tomorrow to call Sam". | The same as typing it. | NOT RUN |
| D9 | In an Incognito chat, ask "what are my reminders". | It says it will not use them there. | NOT RUN |
| D10 | Read the first screen (fresh install) and "What this phone can do". | Nothing it says works fails to work. | NOT RUN |
| D11 | With App lock or "Hide memory lists" on, let a reminder come while locked. | The lock screen shows no words. | NOT RUN |
| D12 | Pair a PC afterwards. | The phone's reminders still ring, and My day is still in Settings. | NOT RUN |
