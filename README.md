# Atlas, Personal Assistant Evolved

**Atlas carries the load, and keeps your world at home.** A private AI assistant for one person, running on your own Windows 11 PC and Android phone.

**Make Atlas yours. Build what you can imagine.** Say what you want as a widget, a routine, a personality or a small app; Atlas shows how to build it, or says what is in the way. It runs on models on your own PC, and you can add a cloud model with your own key.

You talk to it by voice ("Hey Atlas") or by typing. The model runs on your own graphics card through [Ollama](https://ollama.com/), your memory stays in your own folders, the phone reaches the PC only over a private network, and anything risky waits for your yes on an approval card.

> **Atlas is in alpha.** Things may break or change. The plan is to wipe all of Atlas's memory when it leaves alpha, so don't count on it keeping what you tell it yet.

> **About the name.** This project used to be called Epic Jarvis. It is now **Atlas**, and the repository is moving from `Epic-Jarvis` to `Atlas` too (old links keep working). Some file names, folders, commands and messages still say "jarvis": it is the same program, and existing installs do not move.

It is **working software with honest gaps**: a lot is built, and far less has been driven by hand on a real PC and phone. [Built vs. proven](#built-vs-proven) says exactly where it stands.

![A frame from the Atlas launch video v6](videos/v6/jarvis-launch-v6.jpg)

*Launch video: [Atlas v6](https://github.com/darknight11ish/Epic-Jarvis/releases/download/launch-videos/jarvis-launch-v6.mp4) (26 seconds). Earlier versions are in [videos/](videos/README.md).*

## Contents

1. [Why Atlas is different](#why-atlas-is-different)
2. [How Atlas compares](#how-atlas-compares)
3. [What it can do](#what-it-can-do)
4. [New in late December 2026](#new-in-late-december-2026)
5. [Work in progress](#work-in-progress)
6. [Built vs. proven](#built-vs-proven)
7. [Quick start](#quick-start)
8. [The five rules](#the-five-rules)
9. [Repository layout](#repository-layout)
10. [Docs, contributing and license](#docs-contributing-and-license)

## Why Atlas is different

Most personal assistants run on a company's cloud computer. Atlas takes the opposite position: it is **local, private, voice-first and on your PC and phone at once**, and it asks before it does anything risky.

### 1. Your private material stays at home

- **The thinking happens on your graphics cards.** Focus presets (General, Coding, Pictures & Screens and more) switch the local model for the job, and the largest ones spread one model across three cards.
- **Cloud AI has one gate.** [`backend/jarvis_egress_gate.py`](backend/jarvis_egress_gate.py) is the single check in front of the cloud AI services and paid web searches: the cloud switch must be on, Lockdown off, and a monthly money limit set and not reached. (A chatbot website has no bill, so there the switch and Lockdown decide.) Web search, email, calendar and GitHub have their own rules, and Atlas can list everything it can reach.
- **Private turns stay local.** Email, files, credentials and saved memory never go to a cloud model, and a chat that has read outside text stays on your PC. Spotting private wording uses a word list, which can never be complete, so you are shown the words before they go (unless you chose "yes for this session").
- **Cloud help is optional and off on a fresh install.** Add a service with your own key and a monthly cap, and set each kind of question (hard questions, code review, research, long writing and more) to never, only when you ask, or offered on a card. Keys live in Windows Credential Manager, never in logs or plain files.
- **Offline mode.** Say "go offline" and Atlas stops using the internet, while your home network and your private phone link keep working.
- **No public tunnel, ever.** The phone reaches the PC only over your home network, Tailscale or NordVPN Meshnet.

### 2. A card before anything risky

- **An action that is not completely safe raises an approval card** in plain words. Nothing runs until you answer, and there is no "approve all". A model never approves for you.
- **Small, safe things just happen:** a timer, a one-time reminder, a search from your own question, or reading your connected GitHub need no card.
- **Risky cards need Windows Hello** on the PC or your screen lock on the phone. Some, such as updating Atlas on the PC, take one press of Approve.
- **Stop, mute and Deny always work at once**, and changes leave receipts with an Undo for as long as that change can be undone (a GitHub merge cannot).
- **A few things you can switch on once and leave running:** naming lights and plugs to switch, scheduled modes, a one-hour "trusted mode" for one GitHub repository (PC only, with Windows Hello), the pull request worker, which merges pull requests whose required checks all pass and tries to fix failing ones until you turn it off, and three GitHub shortcuts (one card for a whole job, no card for re-running a test or opening a draft, and merging your own pull requests once their checks pass).
- **You can read the rules.** *Settings, What asks first* lists what asks and lets you make it stricter at once; loosening costs a card plus Windows Hello. Or ask "what are your rules?" in chat.

### 3. Voice that answers to you

- **Its own wake word.** "Hey Atlas" is a model trained for this project ([`backend/wakeword/hey_atlas.onnx`](backend/wakeword/)), on both the PC and the phone, off until you turn it on.
- **It checks that the voice is yours.** Teach it your voice once and, by default, only your voice may command it ([`jarvis_voiceprint.py`](backend/jarvis_voiceprint.py)). It cannot tell a recording or a copy of your voice from you.
- **Speech stays local.** Recognition (faster-whisper, Parakeet) and the spoken voice (Kokoro and voices you add) run on your PC.
- **Atlas Live** is a hands-free conversation you can cut into. Ask for an errand ("in the background, research 4K monitors") and it keeps working while you talk. It checks your voice once per session, not on every sentence.

### 4. A full assistant on the phone, not just a remote

- Chat, approval cards, memory, reminders, a calendar, habits, trackers and Atlas Live, with home-screen widgets, Quick Settings tiles and a floating face.
- **Pairing takes one QR code**, four matching words on both screens, and Windows Hello on the PC. No Atlas account.
- **Helpful with the PC off.** Timers, alarms and reminders the phone already knows about still ring. You can also download a small model (Gemma 4 or LFM2.5) and a speech model to the phone, so a question is answered there with nothing sent anywhere. Those are off until you turn them on.
- **Or no PC at all.** A new phone can be set up as "Just this phone": chat with the phone's own model, a talk button, notes, timers and reminders, with an Offline switch.
- **Share to Atlas** a PDF, Office file or voice recording from another app, then type your question.
- **Phone abilities are opt-in and fenced:** texting a contact (with a card first), ringing your phone, reading notifications of apps you choose, and opening chosen apps. Banking and password apps are refused.

### 5. Memory you can read, question and erase

- **It learns from your own words, not from what it reads.** An email, web page or imported chat is "outside text" and is never saved as a fact about you. Health and money facts wait for your yes.
- **Every fact is listed** with Forget, grouped by topic, with people dossiers and a wiki built only from documents you give it. You can even ask *"what did I believe on this date?"*
- **Say "I live in Leeds now"** and an everyday fact is corrected at once, with the old one kept as history and an Undo button.
- **Incognito chats keep nothing.** Chat history and backups are encrypted.

### 6. Outside text cannot push it around, and it is honest about itself

- After Atlas reads an email, page or file, the next risky step has to ask first, and text that tries to rush you raises a warning that no control can clear.
- **It answers questions about itself from its own feature list** ([`features/features.json`](features/features.json)) and change record, not from a model's guess. Ask *"what is new since last week?"*

## How Atlas compares

Checked against each project's public pages and docs in December 2026. These products change monthly, so treat the details as a snapshot.

| | **Atlas** | **Cloud agents**<br>ChatGPT dots, Gemini Spark, Claude Duet, Meta Muse, Grok Bot | **Built-in assistants**<br>Siri, Alexa+ | **Open-source agents**<br>OpenClaw, Hermes Agent |
|---|---|---|---|---|
| Where the model runs | Your PC's graphics cards (and optionally your phone) | The company's cloud | Mostly the company's cloud (Siri adds on-device and Private Cloud Compute) | Your machine or a host; usually a cloud model you bring |
| Where your memory lives | Your PC, every fact listed | The company's servers | The company's servers | Files the agent writes, often by itself |
| How you reach it | Its own PC and phone apps, private network only | The company's apps, some add Slack, Teams, WhatsApp or texting | Phone, speakers, the company's apps | Chat apps (WhatsApp, Telegram, Slack and more) |
| Who approves actions | You, on a card, for anything risky; no approve-all (a few opt-in switches run without one) | You for sends and payments; some offer standing rules or auto-review | You for purchases and some actions | Configurable modes; some paths can auto-approve |
| Checks the voice is yours | Yes, on your PC | No | Partly (voice profiles) | No |
| Works with the internet off | Yes | No | Basic tasks at most | Only with a local model |
| Cost | Free (your own hardware) | Monthly subscription | Included with the device or plan | Free software, plus model and hosting costs |

**One line on each:**

- **ChatGPT dots:** a cloud computer that works in the background, with per-action rules and Slack and Teams. Strong at long research; your data lives with OpenAI.
- **Gemini Spark:** runs many tasks at once in Google's cloud and works deep inside Gmail and Android. Scheduled tasks can run without asking.
- **Claude Duet:** messages you first with briefs and check-ins and keeps a Tasks page; asks before sends, payments and deletes. Cloud only, phone and web.
- **Meta Muse:** reachable in WhatsApp, builds small custom tools, has its own gadget. Cloud only.
- **Grok Bot:** several named bots sharing one cloud computer, on every desktop and phone. Can be set to "always allow".
- **Siri and Alexa+:** the best at phones, speakers and the smart home you already own, with no setup. Many requests go to Apple's or Amazon's servers.
- **OpenClaw and Hermes Agent:** MIT-licensed, self-hosted, huge chat-app and skill ecosystems. Hermes learns new skills from finished tasks. Both default to a cloud model, and sandboxing and approvals are yours to configure.

**Where the others lead:** working while your computer is off, realtime voice, iPhone apps, big plug-in and skill stores, helper agents running in parallel (Atlas's "mini agents" take turns), and many users. **Where Atlas leads:** private material stays home, a card before risky actions, a voice check, memory you can read line by line, and an answer that still comes with the internet unplugged. Atlas is one owner's project, built for one person.

## What it can do

A short list. [docs/ATLAS-IN-DETAIL.md](docs/ATLAS-IN-DETAIL.md) has more, and the feature list inside both apps is the current one.

- **Chat and quick questions** from a bar on the PC (`Alt+Space`), a larger window (the HUD, with five built-in HUD layouts) and the phone, with thinking levels (Off, Quick, Deep, Auto). Edit and resend a message, reply to one part of an answer, or branch a chat.
- **Reminders, alarms, timers, lists and its own calendar**, goals, trackers ("log 40 dollars of gas"), habit and mood check-ins, and a morning briefing.
- **Files and notes:** search and read documents, write notes with a copy kept first, work with Obsidian, Logseq and Joplin, and group work into projects.
- **Email, Google Calendar and Home Assistant** once you connect them, with a card before an email is sent (attachments named on it).
- **Research:** web search, deep research with sources, page and news watches, price watches across several shops, and a read-only flight price radar (off by default).
- **Watch a YouTube video together:** share the link and Atlas follows the captions, takes questions, and turns it into a quiz or study notes. It follows the captions, not the video or its sound; a now-and-then look at your screen is an extra switch, off until you turn it on.
- **A face with personality:** animals or fifteen characters (the Steward, the Knight, the Whiz and more) that dress for your weather and react to your chats, with characters that move to your music. Change any of it by click or by asking.
- **Talk to other AIs for you:** ask Gemini, ChatGPT, Claude, Copilot, Perplexity or Poe, by API key or on their own sites (not yet tried for real). Nothing private goes into those chats.
- **GitHub help:** read and act on your own repository, resolve conflicts card by card, or approve one plan card for a whole job.
- **PC help and control:** what each graphics card is doing, why the PC feels slow, and (off by default) control of programs, a browser tab and shell commands.
- **Change settings by asking**, in your own words: "make the text bigger", "use the easy to read font", "go offline".
- **Skills** in the same SKILL.md format OpenClaw and Hermes use, installed only from a folder on your PC after a scan and a card.

## New in late December 2026

These are in the code now. They pass automated tests, and **many have not been tried on a real PC or phone yet**.

- **More places to use it:** a phone with no PC ("Just this phone"), and an iPad or any browser, signed in by scanning a code, with no app to install.
- **Family stories:** the Story desk records, plays back and helps you write them. Atlas asks questions; it never writes the story for you.
- **Answers you can see:** charts, flowcharts, flashcards, quizzes and step-by-step guides drawn under an answer.
- **Keeping track:** a list of your subscriptions with renewal reminders, saved Facebook drafts, and calendar changes in your own words after one card.
- **Reading for you, off until you turn it on:** your texts (when you ask or on a schedule), short notes on new email, notes by topic from your chats, and search inside your screenshots.
- **GitHub for beginners:** each approval card says in plain words what a yes does, and "set up GitHub" walks through it in one go.
- **Easier setup:** a welcome setup on a new PC that scans your graphics cards and picks models for the jobs you want.
- **Safety on the phone:** its own PIN or pattern, "cut off a lost phone" from the PC, and a calm help message for crisis messages while the PC is off.

The full list, newest first, is in [CHANGELOG.md](CHANGELOG.md) and [changelog.d/](changelog.d/).

## Work in progress

As of 27 December 2026. These are **not in the app yet**: they are written or being written, and waiting in [open pull requests](https://github.com/darknight11ish/Epic-Jarvis/pulls) (proposed changes that still need checking).

- **Calendar:** ask when you are free, skip or move one date of a repeating event, offer to save a date Atlas saw in an email or picture, and change Google Calendar by chat.
- **Chat and voice:** checklists and day plans as cards you can tick, and Atlas Live moving a slow answer into the background.
- **Screens:** shorter approval cards, more features on the phone, and switching PC keyboard shortcuts off.
- **Story desk:** a short writing guide for life stories, and a story tree that grows with the story, of a kind you choose.
- **Safety:** a "check this add-on first" button.
- **Speed:** a faster model engine for newer phones.
- **The name:** replacing the remaining visible "Jarvis" wording with "Atlas".

**Also ongoing:** trying the newest features on a real PC and phone, and fixing what that finds.

**Longer-term goal:** Atlas as an Android app that works fully on its own, with connecting a PC as an option. "Just this phone" is the first step.

## Built vs. proven

This project's rule is that **nothing is claimed that is not true**, so here is the part other READMEs leave out.

- **Built:** 208 features are listed in [`features/features.json`](features/features.json), the list both apps show.
- **Proven by hand:** far fewer. Most are checked by automated tests only, and field tests on the real PC and phone keep finding faults, which then get fixed. Some of the newest additions say in their own notes that they have not been tried on a real device.
- **Not measured on real hardware yet:** voice delay, echo cancellation, and the wake word's false-alarm rate. There is no recorded test of "Hey Atlas" on a real phone microphone.
- **The memory database is not encrypted at rest** (it relies on your Windows account and BitLocker). Chat history and backups are encrypted.
- **The approval check narrows a gap without closing it.** A program written to attack Atlas, running as you, could still get around it.
- **Deliberately absent:** approve-all, chat-app channels, a public skill market, a public tunnel, and an iPhone app.
- **Setup is not push-button yet.** The one-line installer needs a published `atlas-v*` release, and none exists yet.

The longer dated list is in [docs/ATLAS-IN-DETAIL.md](docs/ATLAS-IN-DETAIL.md) under **Honest limits** (older entries may be behind the code), and field tests are recorded in [docs/FIELD-TEST-2026-12-21.md](docs/FIELD-TEST-2026-12-21.md) and earlier files beside it.

## Quick start

You need a **Windows 11 PC** with a graphics card that can run a local model (setup needs two model downloads, about 8 GB together on a smaller card and 12 GB on a bigger one; the owner's PC has three NVIDIA cards, so a single smaller card is untested), and optionally an **Android phone**. [docs/INSTALL.md](docs/INSTALL.md) is the full guide.

### 1. Install on the PC

Open PowerShell. This line only **looks** at your PC and prints the plan. It changes nothing:

```powershell
& ([scriptblock]::Create((Invoke-RestMethod 'https://raw.githubusercontent.com/darknight11ish/Epic-Jarvis/main/scripts/install-atlas.ps1'))) -Print
```

Run the same line without `-Print` to install. It installs Python and Ollama if missing, downloads Atlas and the models, and hands over to `scripts\setup-jarvis.ps1`. It is safe to run again.

**Honest note:** the installer only installs a published `atlas-v*` release, and none exists yet, so for now it stops and says so. Add `-AllowUnpinned` to install the newest `main` without that check, or install Git, Python 3.12 and Ollama with `winget`, then:

```powershell
git clone https://github.com/darknight11ish/Epic-Jarvis.git; cd Epic-Jarvis; powershell -ExecutionPolicy Bypass -File .\scripts\setup-jarvis.ps1
```

If a model is missing, setup prints the download line: run it, then run setup again. The desktop app's installer is on the [desktop-latest release](https://github.com/darknight11ish/Epic-Jarvis/releases/tag/desktop-latest); if Windows says it "protected your PC", click **More info**, then **Run anyway**. After that, updates come through the app, and a PC update that fails to start puts the previous version back.

### 2. Say hello

Press `Alt+Space`, type `hello` and press Enter. An answer means the whole chain works. Try *"what can you do?"* next, or ask for a reminder to meet your first approval card.

- **[Roadmap](docs/roadmap/README.md)**: every idea and piece of work in progress, by status.

### 3. Pair your phone (optional)

1. Install **Tailscale** (or **NordVPN Meshnet**) on the PC and the phone, signed in to the same account.
2. On the PC: **Settings → Connection → Let my phone reach this**, enter the PC's `100.` address, then run the firewall line in [docs/INSTALL.md](docs/INSTALL.md) section 3.2 and restart Atlas.
3. On the phone: install the `.apk` from the [client-latest release](https://github.com/darknight11ish/Epic-Jarvis/releases/tag/client-latest) (sideloaded, never on Google Play).
4. On the PC: **Settings → Devices → Pair a phone**. On the phone: **Scan the code on your PC**, then approve the card on the PC if both screens show the same four words.

## The five rules

Every change is checked against these. The exact wording and the few bounded exceptions are in [CLAUDE.md](CLAUDE.md) and [docs/DECISIONS.md](docs/DECISIONS.md).

1. **Private stays local.** Anything touching email, files, credentials or stored memory stays on the local model.
2. **No public tunnel.** No ngrok, Cloudflare Tunnel, Tailscale Funnel or "share my Atlas".
3. **Keys are handled like the pairing token:** never logged, sent only to the one service they belong to, never stored in plain text.
4. **Nothing is auto-approved**, and acting is blocked when the event stream is stale.
5. **Non-commercial.** Sideloaded, never on Google Play, and never to be sold.

## Repository layout

```text
Atlas/
├── jarvis-desktop/   # Windows desktop app (Tauri 2, Rust + WebView2): the bar and the HUD
├── jarvis-client/    # Android app (Kotlin + Jetpack Compose)
├── jarvis-backend/   # the complete Python backend the setup script installs
├── backend/          # the backend's shipped modules, patches and test suites
├── features/         # features.json, the checked list of every feature both apps read
├── contract/         # words and fixtures both apps share
├── plugins/          # drop-in plug-ins
├── skills/           # SKILL.md skills
├── obsidian-plugin/  # an add-on for the Obsidian notes app
├── scripts/          # PowerShell: install, setup, update, backup
├── tools/            # checkers and generators that CI runs
├── videos/           # every launch video, numbered
└── docs/             # design docs, API reference and decision log
```

## Docs, contributing and license

**Read next:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (the design and its invariants), [docs/ATLAS-IN-DETAIL.md](docs/ATLAS-IN-DETAIL.md) (every feature and the full honest-limits list), [docs/INSTALL.md](docs/INSTALL.md), [docs/JARVIS-API.md](docs/JARVIS-API.md), [docs/DECISIONS.md](docs/DECISIONS.md), [CHANGELOG.md](CHANGELOG.md), and [docs/README.md](docs/README.md) for the map of every document.

**Contributing.** This is one owner's project, so start with [CLAUDE.md](CLAUDE.md). In short: a file under `backend/` has a twin under `jarvis-backend/` that must match; a pull request adds one fragment under `changelog.d/` (and `decisions.d/` for a decision) instead of editing `CHANGELOG.md`; run `python -B backend/run_suites.py` before pushing; and seven required checks gate a merge (`rust`, `frontend`, `backend`, `backend-windows`, `credential-manager`, `powershell-5`, `phone-unit-tests`).

**License.** [MIT](LICENSE) for the code in this repository. Third-party parts keep their own terms, listed in [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt), including wake-word models that are for non-commercial use only.
