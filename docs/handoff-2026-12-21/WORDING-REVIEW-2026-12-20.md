# Wording review: phone app and desktop program (2026-12-20)

Nothing has been edited. This file is not committed.

## How this was checked, and what it does not cover

- Source code only, from `main` at `637a2867e`. No app was opened and the phone was not touched.
- A script pulled out every sentence in both apps (about 4,700 per app). I read the **longest** ones (about 330 characters and up, 380 on the desktop) and the preset menu. **Short texts were not reviewed one by one**, so "every description" is not fully covered.
- Preset lengths come from the saved test copy of the PC's answer (`backend/fixtures/work_presets.json`).

## Do these first: things that are wrong, not just long

| # | Where | Problem | Fix |
|---|---|---|---|
| 1 | Phone, preset menu, "Why this one" | The heading "What it is for:" sits above the **cost** paragraph. The "What it costs:" heading is never used. (`FocusPresetsPlate.kt` lines 359-366) | Put "What it is for:" above the first paragraph and "What it costs:" above the second. |
| 2 | Desktop, Settings, Focus presets | Says a heavy preset "still raise[s] their one approval card". It does not: your own click applies it with no card (your ruling of 2026-11-16). The phone says this correctly. | "Picking a preset switches straight away, with no card. Asking for one in chat still asks you first. Cloud also asks, because your words leave this PC." |
| 3 | Desktop, sending a picture to a model that cannot see | Mentions "your planned second graphics card". You have three installed. (`main.js` line 2433) | "Your current model can't see pictures. Switch to the Pictures & Screens preset, or send your words without the picture?" (the button wording needs checking first) |
| 4 | Both, older-PC fallback text | "Needs both cards... the other two models are paused". Only shows if the PC sends no text of its own. | "This preset needs all three cards. The everyday model pauses while it runs." |

## 1. Preset menu (both apps): the worst offender

The text comes from the PC (`backend/jarvis_presets.py`), so **one rewrite fixes both apps**.

- The eight presets carry about **12,500 characters** (roughly 2,000 words) between them.
- **Desktop shows all of it at once**, inside each preset's button: model, lane, context, cost, weakness and heavy mode.
- Phone hides most of it behind "Why this one", but the heavy-mode paragraph always shows.

| Preset | Characters now |
|---|---|
| General Uncensored | 3,800 |
| Coding | 1,900 |
| General | 1,600 |
| Pictures & Screens | 1,500 |
| Medical Expert | 1,500 |
| Fast | 970 |
| Agentic + Vision | 680 |
| Documents & Notes | 580 |

What should go: dates, port numbers, gigabytes, spill figures, test-run history and file paths. Speed already has its own line in the menu. The measurements stay in the code's `measured` record and the docs.

Suggested text:

| Preset | What it is for | What it costs | Weak at |
|---|---|---|---|
| General | Everyday questions, writing and paperwork. The best all-round model. | Uses all three cards. Takes about 50 seconds to load. | Picture quality is untested. It thinks before answering, so a short answer limit can cut it off. |
| General Uncensored | Everyday work when the normal model refuses or waters down an answer. | Uses all three cards. Takes about a minute to load. | Cannot see pictures. Scored a little below General. Speed varies a lot. |
| Coding | Writing and fixing code, and long multi-step coding jobs. | Uses all three cards. Takes about half a minute to load. | Nothing else can run beside it. Switching back means another load. |
| Agentic + Vision | Multi-step jobs with tools (browser, phone, forms) and pictures. | Runs on one card. | Slow on pictures: about 45 to 70 seconds for a full answer. |
| Fast | The quickest short answers. | A small model on one card. | Less careful. Going back to General takes about 50 seconds. |
| Pictures & Screens | Looking at a picture or screenshot and talking about it. | Uses all three cards. Takes about 20 seconds to load. | May misread a busy screenshot. Live camera is untested. |
| Documents & Notes | Long documents, web pages, notes and study. | Runs on one card. | Not the quickest. |
| Medical Expert | Reading lab results, letters and medicine lists in plain words. Not a doctor. | Uses all three cards. Takes about 50 seconds to load. | Slow, cannot use tools, and can be wrong about your case. |

With this, the separate "heavy mode" paragraph can be one shared line: "Uses all three cards. The everyday model pauses until you pick another preset."

**Phone, top of the preset list** (510 characters):
"Picking a preset switches straight away. Loading takes 12 seconds to a minute. Asking for one in chat asks you first. Cloud is picked on the PC or in chat."

## 2. "All features" list (both apps, one shared file)

187 entries. A typical one is fine (about 450 characters when opened). The problem is a handful of huge ones, plus developer detail such as `GET/POST /api/habits`, folder paths and settings-file names.

| Entry | Problem | Suggested text |
|---|---|---|
| Focus presets | "One limit" is 2,800 characters of history | "Picking one in the app switches with no card. Asking in chat raises a card. If a switch fails, you go back to the one you had." |
| Focus presets | "What it does" is 870 | "Eight presets for different kinds of work. Each says what it is for, what it costs and what it is weak at." |
| GitHub | "What", "Asks first", "How to reach" and "Limit" are each 1,200 to 1,500 | What: "Reads your repositories, pull requests, issues and test results, and can act on them." Asks: "Reading needs no card. Every change raises its own card first." Limit: "Never force-pushes, never pushes to main, never deletes. A merge needs all required checks to pass and cannot be undone." |
| GitHub | "How to reach" lists 17 internal tool names | "Say 'connect my GitHub', then turn on 'Offer GitHub tools to the AI model' in Settings, What asks first." |
| Trackers, Habits, Mood | 630 to 780, with server routes and plug-in folders | "Ask in chat, for example 'log 40 dollars of gas'. Or use the Trackers card: PC: Brain, Work. Phone: Brain, Money and time." (same shape for Habits and Mood) |
| Workout coach | 1,300 | "Ask in chat, for example 'log 3 sets of 8 squats at 185' or 'show my workout progress'. Both apps also have a Workout coach card." |

Also very long, not yet read in full: "Check a product's reviews", "Jarvis starts the local model again", "Ask which model is answering".

## 3. Phone settings screens

These are shown in full under a switch or heading.

| Screen | Now | Suggested text |
|---|---|---|
| Screen: picture mode (also desktop) | 785 | "Off by default. Lets Atlas see charts, buttons and photos, not just words. Slow unless an extra card is doing pictures. Keys, card numbers and passwords are blacked out first. Nothing leaves your PC or is saved. Turning it on asks first, because it downloads a model." |
| Windowless browser (also desktop) | 770 | "Off by default. A second browser with no window, for quick reading. Atlas uses the normal one when you may need to sign in. Each page still needs your card. It cannot reach your home network and keeps no cookies or files." |
| Windowless browser: disguise warning (also desktop) | 410 | "It poses as Chrome, but sites can still block it or close an account. It never types passwords or solves captchas; it hands those to the visible browser." |
| Prompt coach (also desktop) | 700 to 1,000 | "Off by default. Adds a 'Coach this' button that suggests a better version of your question. It never sends or changes anything by itself. Runs on your PC, and its advice can be wrong." |
| Screen: hold Home to read | 550 | "Off by default. Hold Home to let Atlas read the words on screen for your next question. Set Atlas as your assistant app first (Android Settings, Default apps). Nothing is saved; it goes only to your PC." |
| Screen: apps never read | 410 | "Atlas skips itself, password managers and apps that look like banks. That is a guess, so add any app you want left alone, especially one that shows passwords or private numbers." |
| Watch this phone | 460 | "Android asks to share your screen each time. Atlas takes one picture when you ask. It stops after 30 minutes, on lock, or when you press Stop. Close password pages first." |
| Lockdown | 460 | "One tap stops anything leaving your PC without asking: web, email, smart home, cloud AI and the rest. Turning it off needs a card and Windows Hello on the PC." |
| Home screen widget (two texts) | 450 + 390 | "Try: 'my next 3 reminders and a 10-minute timer button'. Then tap Put it on my home screen." and "With App lock or hidden lists on, widgets show counts, not words." |
| "Tell me when" (also desktop) | 460 | "Say 'tell me when an email from Alex arrives' or 'tell me when the price drops below 25'. Add 'urgently' to make it ring. It asks once, then only tells you." |

## 4. Desktop settings and help

| Screen | Now | Suggested text |
|---|---|---|
| Spoken yes/no approvals | 810 | "Off by default. Cards are read to your phone and you answer yes or no. **This also covers cards that would normally need your fingerprint or Windows Hello.** Only your trained voice counts. Turning it on needs a card." |
| Security: "Risky only" | 940 | "Risky only skips the extra identity check for small things: searches, lights, email drafts, sending a file to your phone. Everything else still checks it is you. Denying never asks." |
| Backup | 710 | "Writes one encrypted backup to a folder you pick, with a new recovery code each time. Keeps the newest 5. Weekly snapshots go there too, and those are **not** encrypted unless you seal them." |
| What the AI is offered | 710 | "Which abilities the AI can use at all. Turning one on needs a card; turning it off is instant." |
| Second graphics card | 730 | "Lets an extra card handle longer chats, pictures and more. Everything here is off until you turn it on. Nothing leaves this computer." (It also says sizes are "not measured yet": worth checking.) |
| Phone access address | 700 | "Only for phone access over Tailscale or Meshnet. Type this PC's 100.x address. Blank keeps Atlas private to this PC. Works only when this app starts Atlas." |
| Help: Quiet and Standby | 930 | "Quiet stops background work but answers stay instant. Standby also frees the graphics card; waking reloads the model. Right-click the tray icon, Change power mode." |
| Help: Live conversation | 710 | "Click Live and just talk, no wake phrase. Needs your voice trained. Cards still need a click. End with End Live or 90 seconds of silence." |
| Wi-Fi reconnect | 470 | Drop "as you asked" (it appears in two places). |

## Fine to leave long

- Phone and desktop FAQ answers: collapsed until tapped, and people open them for detail.
- The phone's screen-control disclosure (Android requires it) and the "technical" line on Platform checks (hidden behind a tap).
- Cloud fallback, token and lost-phone warnings: every sentence is a real risk.

## Already being worked on, so not repeated here

- Hundreds of places still say "Jarvis" on screen. Open pull request #2248 renames them.
- Open pull request #2246 changes Settings wording in the feature list.

Any rewrite should wait for those two to merge, or it will collide with them.
