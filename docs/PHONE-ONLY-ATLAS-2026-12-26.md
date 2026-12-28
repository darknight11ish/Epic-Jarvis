# Could Atlas run on the phone alone?

**Exploration only, 2026-12-26. Nothing in Atlas was changed and nothing here is approved.**
Repo facts were read from `origin/main` at `18dc5600`. Nothing was tried on a phone for this report.

## Short answer

- **Yes, the whole core can run on your phone.** It would be a smaller Atlas, mainly because the AI model is smaller.
- **Today it can't stand alone.** Without a paired PC, the app stops at the pairing screen. Only Checks, Help, Security and Settings open.
- **Most of the core doesn't need an AI model.** Reminders, lists, calendar, briefing, approval cards and the add-on manager are ordinary app code. So even a phone too weak for a model could run a useful Atlas.
- **My recommendation: one app with two ways to start**, "With my PC" and "Just this phone". Not a second app.
- **The hardest part is memory**: keeping the phone's and the PC's copies in step, so that something you told Atlas to forget stays forgotten.

## 1. What the phone does by itself today

"With the PC off" here means a phone that was already paired.

| Core part | With the PC off today | What is missing for phone-only |
|---|---|---|
| **Stays at home** | The phone's model runs on the phone. The free cloud option is off and asks first. | Its own Offline switch. Today it only follows the PC's, and only for update checks. |
| **Chat** | Works, using a model you download or import. Off until you turn on Local AI. | A way in without pairing, and saved chats. |
| **Voice** | Built: the talk button turns speech into words on the phone and reads answers with Android's offline voice. **Its test sheet is still marked NOT RUN.** | "Hey Atlas" can start listening, but needs the PC to check your voice and act. Live needs the PC too. |
| **Approval cards and safety** | The phone shows the *PC's* cards. It has app lock and a fingerprint check. | Its own cards, action log and Lockdown. Its model also has no check for someone in crisis; the PC does. |
| **Memory** | A read-only copy of facts you pinned: at most 20, off by default. | A real memory: save, search, correct, forget, back up. |
| **Reminders, timers, lists, calendar** | Rings copies of the PC's reminders. Passes new timers and alarms to the Clock app. Keeps up to 200 notes. | Its own reminders with dates and repeats, lists, and a calendar. |
| **Reading your files** | Nothing. The phone sends a file to the PC, and the PC reads it. | A folder picker and readers for text and PDF. |
| **Morning briefing** | Nothing. The PC writes it. | A phone version. The PC's uses no AI, so this is simple once lists and calendar exist. |
| **Add-on manager** | Nothing. All 80 drop-in modules are PC programs. | A phone version, with add-ons made for the phone. |

**In one line:** chat and simple timers are mostly there, voice and memory are partly there, and the rest needs building.

### The on-device model on your OnePlus 10T

The speeds below were measured on your phone on 2026-11-13. The answer times are my own arithmetic.

| Model size | Speed | A 100-word answer takes about |
|---|---|---|
| 0.5B (tiny) | 27.1 tokens a second | 5 seconds |
| 1.5B (small) | 13.8 | 10 seconds |
| 3B (the most sensible size) | 7.7 | 17 seconds |

(A token is a piece of a word. "3B" means 3 billion settings inside the model; more is usually smarter and slower.)

- That is fast enough for short questions, rewording and explaining. It is slow for long documents.
- **It is not reliable enough to act by itself.** In a real-phone test on 2026-12-22, a 3B model got Christmas's weekday wrong and said it couldn't set a reminder.
- Published scores agree. On a common test of using tools correctly, LFM2.5 2.6B (the app's recommended model) scores about 57 out of 100 and Gemma 4 E2B about 37. Those are [LFM's own maker's figures](https://huggingface.co/LiquidAI/LFM2.5-2.6B).
- So the current rule should stay: **fixed rules do the work, the model only talks and suggests, and you tap.**
- **Not measured on your phone:** the three models the app now recommends, plus heat, battery use, and how long it takes to read a long question.

## 2. The options

### A. Keep the phone as a companion, just a better one
The PC stays in charge, and the phone copes better when it's off.
- **Good:** least work, and no second memory to manage.
- **Bad:** still useless to anyone without a PC. Not what you asked for.

### B. One app, two ways to start (recommended)
The first screen offers "Connect to my PC" or "Just this phone". The phone gets its own small core. A PC can be added or removed later.
- **Good:** one app to update, and it's the same Atlas everywhere. Every step below also helps you when your PC is off.
- **Bad:** the core exists twice, in two programming languages. Shared test cases that both must pass keep them matching; this project already does that for settings search.

### C. A separate "Atlas Lite" app
- **Good:** small and simple. It could even be built without Android's internet permission, the strongest privacy proof there is.
- **Bad:** two apps to build, test and update, and two memories on one phone. Moving up to a PC later means changing app.

### D. Put the PC's program inside the phone app
The PC side is written in Python, and a tool called [Chaquopy](https://github.com/chaquo/chaquopy) can run Python inside an Android app.
- **What I tried:** ten core parts of the PC program, on Linux here. All ten loaded without Windows. That shows they start, not that they work on Android.
- **Bad:** the whole program is 431 files and about 639,000 lines, much of it for controlling a PC. Just the quick-answers part used about 150 MB of memory here, which would compete with the model.
- Worth keeping as a fallback for single parts, not as the plan.

## 3. How the answer changes

### By phone memory (RAM)

The app lets a model use 45% of the phone's memory. These rows apply its own formula.

| Phone | Largest model file | What Atlas would be |
|---|---|---|
| 4 GB | about 1.2 GB | Everything except good chat. A 0.7 GB model fits, for simple answers. |
| 6 GB | about 2.1 GB | The recommended 1.6 GB model fits on paper, though the app's own text says it needs about 8 GB. Start with the 0.7 GB one. |
| **8 GB (probably yours)** | about 2.8 GB | **All three recommended models fit.** A good pocket assistant. |
| 12 GB or more | about 4.6 GB | Room for bigger models, but speed becomes the limit. |

I think yours is the 8 GB version because the November test showed a 3.2 GB model allowance. Settings → About device will confirm it.

### By storage

| Setup | Space needed |
|---|---|
| No model | Under 100 MB to download: the app (42 MB) and the speech model (27 MB) |
| Small model | about 0.8 GB |
| Recommended model | about 1.7 GB |
| Google's Gemma 4 E2B | about 2.6 GB |

Your facts, lists and chats are only words, so they should stay small. The search model that finds facts by meaning would be extra; I did not measure it. Searching by words needs no download.

### By what the person needs

| Person | Best setup |
|---|---|
| You: a strong PC, often away from it | With my PC, plus the phone core for when it's off |
| Someone with no PC | Just this phone |
| Someone with an old or full phone | Just this phone, no model: reminders, lists, calendar, briefing, notes |
| Someone who wants maximum privacy | Just this phone, Offline on, model copied over by USB |
| Someone who wants email, web jobs, smart home or long documents | They need a PC |

At first start, Atlas should check the phone, then suggest one of these in plain words. The person can always pick another.

### Things about your phone

- **The OnePlus 10T no longer gets security updates.** [TechRepublic reports](https://www.techrepublic.com/article/news-oneplus-10t-security-support-ended/) that they ended on 1 August 2026. I could not open OnePlus's own page. This matters more once your full memory lives on the phone. Atlas would still encrypt it, but I'd keep sensitive facts on the PC by default.
- Android 15, which it runs, can [read the text in a PDF](https://developer.android.com/reference/android/graphics/pdf/PdfRenderer.Page) by itself. The app also supports Android 13 and 14, which would need an extra library.

## 4. Keeping two memories in step

This matters only when someone uses a phone *and* a PC. Three ways to do it:

| Way | How it works | Verdict |
|---|---|---|
| **PC leads, phone keeps a change list** | The phone holds a copy. Anything new is written down, then handed over when they meet. | **Recommended** |
| Both equal | Either can change anything, and the two are merged. | Riskiest. The PC numbers its facts in its own way, and [ARCHITECTURE.md](ARCHITECTURE.md) section 5 warns that shared numbering means rebuilding three linked tables. |
| Separate | They never share. | Simple, but Atlas seems forgetful. Fine as a first step. |

**How the recommended way would work:**

1. Every fact or reminder made on the phone gets its own unique tag. The PC keeps a small list matching tags to its own numbers, so its memory needs no rebuild and nothing is added twice.
2. When they reconnect, **forgets go first**, then corrections, then new facts. "Forget" always wins. An old copy can never bring back something you erased.
3. If both changed the same fact, Atlas **asks you** and shows both versions.
4. Sensitive facts (health, money, private details about others) **stay on the PC** unless you choose to copy them. Passwords are never copied.
5. Words the phone heard by voice are marked that way. The PC doesn't treat them as typed by you today, and that should stay.
6. Each reminder has one tag, so it rings once, not twice.
7. It all travels over your private network, straight between your own devices.

**Limits to know about:**
- If you erase something on the PC while the phone is off, the phone still has it until they next meet. The app should say so.
- With no PC, the phone holds the **only** copy of your memory. Lose the phone and it's gone. So an encrypted backup file must arrive *with* phone memory. The app already has a locked backup, but for settings only.

## 5. Add-ons on the phone

| Kind | How it works | Verdict |
|---|---|---|
| **Built-in parts with switches** | They ship inside Atlas. "Remove" switches one off and deletes its data. | Start here |
| **Instruction packs** | Small files holding only words and settings, no program code. | Next. The PC already limits downloaded packs to this. |
| **Add-ons as separate apps** | Each is its own Android app that talks to Atlas. | Later. Safest for real code, because Android keeps apps apart. |
| Program code downloaded into Atlas | | **No.** It could reach everything Atlas can, including your memory. |

Your careful defaults from 2026-12-25 fit as they are: new add-ons start off, changes ask, and sending or web stays off until you turn it on. PC add-ons would each need a phone version.

## 6. Rules you would need to change

I would not build past these without your yes.

| Rule today | Why phone-only needs a change |
|---|---|
| The phone may turn speech into words only while the PC can't be reached | With no PC at all, it always would. |
| "Hey Atlas", Live and hands-free never use phone speech, because only the PC can check your voice | Keep this at first and use the talk button. Hands-free needs a voice check on the phone. |
| The only memory the phone's model holds is your pinned list | It would hold its own memory. |
| Only the PC makes or changes a reminder | The phone would too. |
| The app avoids calendar permission | Atlas can keep its own calendar without it. Reading your phone's calendar would need it. |
| Acting is blocked when the link to the PC is stale | With no PC there is no link. The phone's own card and log would do that job. |

**These stay the same:** private things stay on the local model, nothing acts without your yes, no public tunnels, no bulk approval, and no selling it.

## 7. What it still could not do

With no PC there is no email handling, web jobs, control of a computer, GitHub or coding work, picture making, custom voices or big models. Long conversations and long documents would be weaker too. Some could return as add-ons, but anything that reaches the internet falls outside "stays at home".

## 8. The order I would build it

Each step is useful by itself, so you can stop at any point.

| Step | What you get | Size |
|---|---|---|
| **0. Test what exists** | Real answers on your 10T: the recommended models, heat, battery, offline speech, timers. The test sheets are written but still marked NOT RUN. | Small |
| **1. "Just this phone"** | The app opens with no PC. Chat, talk button, notes and timers work. Adds the phone's Offline switch and the crisis check. | Small to medium |
| **2. The day** | The phone's own reminders, lists, calendar and briefing. No AI needed. | Medium |
| **3. Memory and backup** | Save, search, correct, forget and back up on the phone. Not shared with the PC yet. | Large |
| **4. Cards and files** | The phone's own approval cards, action log and Lockdown, and reading files in folders you pick. | Medium |
| **5. In step with the PC** | Section 4 of this report. | Large, and the riskiest |
| **6. Add-on manager** | Switches first, then instruction packs. | Medium |

Until step 4, the phone would do only what it does now: act on your own plain request, or on a button you tap. Nothing riskier comes before the cards do.

**Step 0 comes first because it could change the plan.** If the recommended model makes the phone hot or drains it, phone-only Atlas should lean on fixed rules and treat chat as an extra.

## 9. If other people would use it

- You could share it as a file, never on the Play Store, as your rules say.
- Google is tightening installs from outside its store, worldwide in 2027. Its [free account for hobbyists](https://developer.android.com/developer-verification/guides/limited-distribution) covers up to 50 devices and needs your legal name and address, but no ID.
- Without that, people face a [one-time 24-hour wait](https://developer.android.com/developer-verification/guides/faq). Installing from a PC by cable stays allowed.

## 10. What I did not check

- Anything on a real phone. The speeds are the project's own November results.
- Battery and heat, which nobody has measured on the 10T.
- Whether a phone voice check is good enough for hands-free.
- Whether the PC's Python parts work on Android; I only loaded them on Linux.
- Exact build effort. The sizes in section 8 are relative guesses.

## Where the facts come from

| Fact | Source |
|---|---|
| Only four screens open before pairing | `MainActivity.kt`, lines 3521-3532 |
| Measured speeds, and the 3.2 GB allowance | `docs/DECISIONS.md`, 2026-11-13 (on-device engine) |
| Memory limits by phone | `localai/DeviceTiers.kt`: 45% of memory, minus 400 MB |
| Models offered, with sizes | `modeldl/RecommendedModels.kt` |
| Pinned facts limit | `localai/ConnectedHelp.kt` |
| Timers, alarms and notes with the PC off | `offline/PhoneTools.kt`, `offline/PhoneNotes.kt` |
| Rings with the PC off | `service/PhoneAlarms.kt`; decision of 2026-12-24 |
| Speech rules | Decision of 2026-12-14 (phone speech) |
| No crisis check in the phone's model | `localai/LocalPersona.kt` |
| PC add-ons | `plugins/README.md`; decisions of 2026-11-05 and 2026-12-25 |
| Tests not yet run | `docs/field-tests/2026-12-14-phone-*.md`, `2026-12-19-phone-ai-options.md` |
