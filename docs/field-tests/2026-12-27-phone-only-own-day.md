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
| D13 | Set a reminder for later today, then change the phone's time zone in Android settings. | It rings at that clock time in the new zone; one already gone by shows at once as missed. | NOT RUN |
| D14 | Add a calendar entry that starts in 10 minutes. | The answer says it will remind you when it starts, and it does. | NOT RUN |
| D15 | Say "remind me tonight at 12", then "remind me to buy milk when I get to the shop". | Both are refused with an example; nothing is set. | NOT RUN |

## The cloud choice (needs a free key; not in airplane mode)

Type "turn off phone offline" first.

| Row | What to do | What should happen | Result |
|---|---|---|---|
| C1 | Local AI, Cloud help on a fresh install. | "Off" is picked. Nothing is sent. | NOT RUN |
| C2 | Pick "Ask each time", save a key, turn the phone's model off, ask an everyday question. | A card shows the question. "No" sends nothing; "Send once" answers, labelled with the service. | NOT RUN |
| C3 | Turn the model on, ask a question, then type "ask the cloud". | The phone answers; then the card shows the same question. | NOT RUN |
| C4 | Pick "Cloud first". | A sentence about what is sent, then the fingerprint. Cancel leaves it as it was. | NOT RUN |
| C5 | Ask a question, then a follow-up that needs the first. | Both answered by the cloud; the second says earlier cloud messages went too. | NOT RUN |
| C6 | Ask "what is in my email" and "remind me tomorrow to call Sam". | Neither goes to the cloud. | NOT RUN |
| C7 | Airplane mode on, at "Cloud first". | The phone answers, after saying the cloud did not. | NOT RUN |
| C8 | Type "cloud off". | "The cloud is off. Nothing is sent." and Local AI shows Off. | NOT RUN |
| C9 | In an Incognito chat at "Cloud first". | Nothing goes to the cloud. | NOT RUN |
