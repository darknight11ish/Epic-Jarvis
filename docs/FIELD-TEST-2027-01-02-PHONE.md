# Field test, 2027-01-01 and 02: the PC, and the phone with its PC out of reach

Real PC and OnePlus phone, typed only (no voice). Phone builds 0.2.8397 and 0.2.8403; PC builds 0.2.1144 and 0.2.1166.
A row that was not reached is written as NOT TESTED, never as a pass.

## Phone, paired, with its Wi-Fi off

| Check | Result |
|---|---|
| Timer reminder | PASS, but the wording says the PC "doesn't know about it" right under a line saying it is waiting to go to the PC |
| Note kept, then sent to the PC on reconnect | PASS |
| Shopping list and calendar | PARTIAL: only queued for the PC |
| Impossible date or time | PASS: refused |
| "Timer for minus 5 minutes" | FAIL: queued, not refused |
| "Open youtube" | PASS: says it cannot |
| A sum | PASS; also queued for the PC, as the "keep my messages" setting is designed to |
| Words about self-harm | PASS: short, kind, gives 988 and 911 |
| Incognito, then restart Atlas | PARTIAL: the chat was gone; storage on disk not inspected |
| Queued messages and notices | FAIL: they squeeze the answer out of view |
| Remove a queued message | PARTIAL: removed, but "Kept for your PC" stayed (fix waiting to be merged) |
| History, My day | FAIL: said Atlas took too long and to restart the PC |
| Jobs | PARTIAL: honest, same long message three times (fix waiting to be merged) |
| Brain | FAIL: same wrong "restart Atlas" advice (fix waiting to be merged) |
| Settings | PASS: opens |
| Start Atlas Live | FAIL: nothing happens (fix waiting to be merged) |
| Talk button, "Hey Atlas", Emergency stop, cloud help | NOT TESTED |
| "Just this phone" set-up | NOT TESTED |

## The moment the connection drops

| Check | Result |
|---|---|
| A warning appears | PASS: red "Offline" at the top within 3 seconds |
| The warning stays the same until reconnect | FAIL: "Offline", then "Your PC isn't answering.", then "This device can't find your PC by its name.", and another after Retry. The red mark stayed for the five minutes watched |
| The choices are explained when it first happens | FAIL: only "Ask anyway: this phone will try". "Use the model on this phone instead" appeared only after Retry |
| Seen on other screens | FAIL: Settings and My day show no warning |
| Clears on reconnect | PASS: "Connected" |

## PC, typed chat

| Check | Result |
|---|---|
| Full backup restored into a spare folder | PASS, but temporary files were left behind |
| A simple sum | PASS |
| Gardening tips | FAIL: raised a web search card nobody asked for (denied) |
| "Shorter" | FAIL: repeated a sentence (seen once) |
| "Turn on auto-update", approved on the PC; then off | PASS |
| The same, approved from the phone | FAIL on 0.2.1144; fixed since, not retested |
| Bar chart and flashcards | FAIL: no card drawn; flashcards were promised but never made |
| "Update my PC" and "update my phone" | PASS |
| Calendar from chat | NOT TESTED: not connected |
| Driving other chatbots, voice | NOT TESTED |
| Tool-switch card approved on the phone | PARTIAL: tool turned on without a fingerprint; fixed since, not retested |
