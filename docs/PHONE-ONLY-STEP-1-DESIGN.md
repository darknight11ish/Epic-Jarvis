# Step 1 design: opening Atlas with no PC

**Design only, 2026-12-26. Nothing here is built, and nothing gets built until the owner approves it.**
It follows [PHONE-ONLY-ATLAS-2026-12-26.md](PHONE-ONLY-ATLAS-2026-12-26.md), where the owner picked "One app, two ways to start".
Everything about today's app was read from the source at `18dc5600`. Nothing was run on a phone.

## Short version

- The first screen offers **Connect to my PC** or **Just this phone**.
- "Just this phone" gives you chat, the talk button, notes, and timers and alarms. Everything stays on the phone.
- A phone that already has a PC looks and works as it does now, plus two safety additions: a crisis check and an Offline switch.
- It would be built as **three parts**. The first two also help you today, so they come first.

| Part | What it does | Helps you even with a PC? |
|---|---|---|
| **A. Crisis check on the phone** | Gives real help-line numbers when someone sounds in danger | Yes, whenever the PC is off |
| **B. Offline switch on the phone** | One switch that stops the app using the internet | Yes |
| **C. Just this phone** | The new first screen, and a direct path to the phone's own answers | It's for people with no PC |

## Something I found that affects you now

The PC checks every message for signs that someone may harm themselves, and answers with fixed words and the numbers 988 and 911. **The phone has no such check.** So with your PC off, a message like that can today:

- go to the phone's small model, which may answer badly;
- be saved in the "keep for my PC" list, which is on unless you turned it off;
- bring up the free-cloud card, if you turned that on and saved a key. Its private-topic list has no entry for this. If you had already tapped "Yes for this session", it would be sent without another question.

I read this in the code; I did not try it on a phone. Part A fixes all three, which is why I'd build it first even if you never want phone-only Atlas.

## Part A. The crisis check

- The phone gets the same check as the PC: **fixed rules, no AI, no off switch**.
- It runs before anything else on every path where the phone answers by itself: typed, spoken, the Local AI screen, and quick answers while the PC is slow.
- When it matches, Atlas shows the PC's exact words in the same calm panel, or says the spoken version. The model does not run for that message. The message is not kept for the PC, not offered to the cloud, and not logged or counted.
- A second mention in the same conversation gets the PC's short reminder, not the whole message again.
- With the PC connected, the PC still does the checking. The only change there is that the phone gives no quick answer to such a message.

**Keeping the two copies the same.** The PC's check is in Python and the phone's would be in Kotlin. One shared file of example sentences is tested against both: real ones, false alarms ("this bug is killing me") and disguised spellings. If the copies disagree on any example, the tests fail. Kotlin and Python can treat accented letters differently in this kind of rule, so the file includes some.

**Limits, same as the PC's:** English only, and United States numbers only. That matters if someone elsewhere ever uses the phone-only version.

## Part B. The Offline switch

One switch in Settings: **"Offline: Atlas uses no internet from this phone."**

The app has five places that open internet-style connections:

| Connection | With Offline on |
|---|---|
| Your own PC, over your private network | **Still works.** It goes straight between your own devices. |
| Free cloud model | Blocked |
| Model downloads | Blocked, and a running one stops |
| Update check | Blocked. Today it already obeys the *PC's* offline mode. |
| Update download | Blocked |

- If either the PC's or the phone's switch is on, these stay blocked.
- When you tap something that needs the internet, Atlas asks: "Offline is on. Allow this one download?" The yes covers that download only.
- One shared check guards all four. A test fails if anyone later adds a new internet connection that skips it.
- "Wake my PC" sends a tiny signal on your home Wi-Fi only, so it stays allowed.

**What it can't control:** other apps. If you tap a web link, your browser opens it. The Clock app and Android's own speech are separate programs, though Atlas only asks Android for its on-device speech.

**Starting position (your choice):** I recommend **on** for "Just this phone", turned on at the end of set-up, and **off** for a phone with a PC, so nothing changes for you. The catch is that a phone-only person won't hear about app updates unless they tap "Check now". Settings would say so.

## Part C. Just this phone

### The first screen

> **How do you want to use Atlas?**
>
> **Connect to my PC** - The full Atlas. Your PC does the thinking and the phone talks to it.
>
> **Just this phone** - A smaller Atlas that works by itself. You can add a PC later.

"Connect to my PC" opens today's pairing screen, unchanged. Help and Checks stay reachable from both.

### Set-up: two questions, both can be skipped

1. **Do you want Atlas to chat?** Atlas checks the phone's memory and free space, then suggests one model that fits, with its size. The choices are Download, Use a file I already have, or Not now. On a phone too weak for a model it says so, and suggests Not now.
2. **Do you want to talk to it?** Atlas's own speech model is about 28 MB. The choices are Download, Use Android's offline speech, or Not now.

Then: "Offline is now on. Atlas won't use the internet unless you say so." Android asks for the microphone the first time you press the talk button, not before.

### What works and what doesn't

| | Just this phone |
|---|---|
| **Works** | Chat (with a model), talk button, answers read aloud, notes, timers, alarms, short reminders through the Clock app, faces, appearance, app lock, Help, Settings |
| **Hidden** | Approvals, Inbox, Brain, memory, chat history, calendar, files, Live, "Hey Atlas", voice training, and anything else the PC does |
| **Shows "Needs a PC"** | Widgets and quick-settings tiles already placed on the phone, and links or shares from other apps |

- With no model, the message box still handles notes and timers. Any other message gets: "I can do timers, alarms and notes. To chat, add a model in Local AI."
- Hidden things also disappear from Find and from "Everything Atlas can do", so nothing leads to a dead end.
- Every screen must be marked "works alone" or "needs a PC". The app won't compile if a new screen has no mark.
- Home shows "Just this phone" where it normally shows the link. No red "disconnected" warnings.

### How a message is answered

Today the phone always tries the PC first and helps only after that fails. With no PC it goes straight through these, in order:

1. Crisis check.
2. The app's own commands, such as "turn on phone tools".
3. Timers, alarms, reminders and notes, by fixed rules.
4. The phone's model, if there is one.

It never offers "keep this for your PC", and never offers the free cloud.

**New wording.** The model is currently told "their PC is off", and answers begin "From this phone: no memory, files or tools". Both need phone-only versions that never mention a PC. The model would also be told what it can't do, so it doesn't promise emails or reminders it can't set. Settings that say "while your PC is off" need the same treatment.

### Safety with no PC

- **Nothing new can act.** The phone does only what it can do now: your own plain request for a timer, alarm, reminder or note. If the *model* suggests one, you still tap to confirm.
- **Talk button only, on an unlocked phone.** Nobody checks whose voice it is, so "Hey Atlas" and hands-free stay off.
- Approval cards come in step 4, so nothing that needs a card comes before then.

### What is kept

- **Notes** stay on the phone (200 at most), as now.
- **Chats are not saved.** They disappear when the app closes. Saving them safely needs the encrypted storage that step 3 builds, so I'd rather not do it twice.
- **There is no backup yet.** The phone's notes are the only copy, and the app deliberately leaves nothing in Android's own backup. The Notes screen would say: "These are only on this phone. Removing Atlas deletes them."

### Changing your mind

| You do this | What happens |
|---|---|
| Add a PC later (Settings, "Connect to my PC") | Normal pairing. Atlas becomes the full one. Notes stay on the phone and are not sent to the PC. |
| The PC is off for a while | You're still "with my PC". It works as it does today and never switches by itself. |
| Unpair the PC | Back to the first screen, with both choices. Notes and models stay. |
| The saved pairing key gets lost or damaged | The pairing screen, as today. It never quietly becomes "Just this phone". |

## The one rule that changes

**Today:** the phone may turn your speech into words only while the PC can't be reached.
**Needed:** it may also do so when the phone has no PC at all.

The rest of that rule stays: talk button only, unlocked phone only, nothing sent anywhere. Approving part C approves this change. The rule is written in `CLAUDE.md`, in the rules Atlas recites, and in the decision record, so all three would be updated together.

## What step 1 does not include

Memory, saved chats, lists, a calendar, a briefing, dated or repeating reminders, reading files, approval cards, add-ons, and sharing anything with a PC. Those are steps 2 to 6.

## How it would be checked

**By computer, before you get it**
- The shared crisis examples, on both sides.
- Offline: each of the four internet connections refuses, and "allow this one" covers only one.
- A phone-only message never touches the PC path, the "keep for my PC" list or the cloud.
- Phone-only text never mentions "your PC", except where it offers to add one.
- A paired phone behaves exactly as before.
- Pictures of the first screen, set-up and Home from the test phone that GitHub runs.
- The usual feature audit: bugs, both apps, and fit. "Just this phone" goes in the list of things deliberately on one side only.

**By you, on the 10T**
1. Clear install, choose "Just this phone", skip everything. Set a timer and save a note.
2. Add the suggested model and ask five everyday questions. Note the speed and how hot the phone feels.
3. Airplane mode on: chat and the talk button still work.
4. Pair your PC, check your notes are still there, then unpair.

Until those are done, the feature would be marked "not tested on a phone".

## Notes for whoever builds it

- **Mode.** One stored choice (`phone_only`), and one helper that answers *not chosen*, *just this phone* or *with a PC*. Being paired always wins. `JarvisRuntime.isPaired()` is used in 13 files, and each use needs a look. Do not make it return true.
- **Gate.** `MainActivity.kt` near line 3521. Several screens there already open unpaired (`CHECKS`, `FAQ`, `SECURITY`, `SETTINGS`); replace that list with the per-screen mark.
- **Send path.** Branch at the top of `sendTypedChatNow`, before `chat.send`. `phoneHearing.answer` is the closest existing order. Keep one shared function, not a third copy.
- **"PC away" checks.** `phoneLocalCommand` and `PhoneSpeechRules.verdict` treat "not connected" as "away", so they should already work unpaired. Prove it with a test.
- **Crisis.** Port `crisis`, `_fold`, `_variants` and the phrase tables from `jarvis_wellbeing.py`. Pattern for shared cases: `jarvis-desktop/tests/fixtures/settings-words-cases.json`, read by `SettingsWordsTest`. The unit tests run on a computer, so also run the cases once on the emulator: its pattern matcher is a different one.
- **Offline.** Clients are built in `UpdateChecker`, `ResumingDownload`, `ModelDownloadAndroid` and `PhoneCloudClient`; `JarvisApi` is the PC link. Check on every redirect, not only at the start.
- **Start-up.** `BootReceiver` already re-arms place alerts and phone alarms without a PC, and starts the link service only when paired. Keep both.
- **Order.** A, then B, then C, one pull request each. C ships whole: a first screen without the direct answer path would be a dead end.

## What I did not check

- Anything on a real phone, including whether the suggested model is good enough by itself. That is step 0 of the report, and it's still worth doing first.
- Every screen for leftover "your PC" wording. That sweep is part of building C.
- Whether any bundled library contacts the internet by itself. I looked at Atlas's own code only; B should check this on the test phone.
