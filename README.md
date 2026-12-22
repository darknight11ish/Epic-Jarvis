# Atlas, Personal Assistant Evolved

**Atlas carries the load, and keeps your world at home.** A private AI assistant for one person, running on your own Windows 11 PC and Android phone.

You talk to it by voice ("Hey Atlas") or by typing. The model runs on your own graphics card through [Ollama](https://ollama.com/), your memory stays in your own folders, the phone reaches the PC only over a private network, and nothing that changes anything happens until you approve a card.

> **Atlas is in beta.** Things may break or change. The plan is to wipe all of Atlas's memory when it leaves beta, so don't count on it keeping what you tell it yet.

> **About the name.** This project used to be called Epic Jarvis; the product is now **Atlas**. The repository address, installer, folders, commands and API headers still carry the old name on purpose, so existing installs and data paths do not move. If you see "jarvis" in a file name, it is the same program.

It is **working software with honest gaps**: a lot is built, and far less has been driven by hand on a real PC and phone. [Built vs. proven](#built-vs-proven) says exactly where it stands.

![A frame from the Atlas launch video v6](videos/v6/jarvis-launch-v6.jpg)

*Launch video: [Atlas v6](https://github.com/darknight11ish/Epic-Jarvis/releases/download/launch-videos/jarvis-launch-v6.mp4) (26 seconds). Earlier versions are in [videos/](videos/README.md).*

## Contents

1. [Why Atlas is different](#why-atlas-is-different)
2. [How Atlas compares](#how-atlas-compares)
3. [What it can do](#what-it-can-do)
4. [Built vs. proven](#built-vs-proven)
5. [Quick start](#quick-start)
6. [The five rules](#the-five-rules)
7. [Repository layout](#repository-layout)
8. [Docs, contributing and license](#docs-contributing-and-license)

## Why Atlas is different

Almost every personal assistant in 2026 runs on a company's cloud computer. Atlas takes the opposite position: it is **local, private, voice-first and phone-plus-PC at the same time**, and it never acts without your yes.

### 1. Your private material never leaves your PC

- **The thinking happens on your graphics cards.** Focus presets (General, Coding, Pictures & Screens and more) switch the local model for the job, and the largest ones spread one model across up to three cards.
- **One gate guards every way out.** [`backend/jarvis_egress_gate.py`](backend/jarvis_egress_gate.py) is the single check before any internet connection. Anything beyond the PC itself needs the cloud switch on, Lockdown off, and a monthly spending limit that is set and not reached.
- **Private turns stay local.** Once a conversation touches email, files, credentials, money or long-term memory, it is marked private and can never go to a cloud model.
- **Cloud help is optional and off on a fresh install.** You can add one cloud service with your own key and a monthly cap, and choose per kind of question (hard questions, code review, research, long writing) whether it is never used, used only when you ask, or offered on a card. Keys live in Windows Credential Manager, never in logs or plain files.
- **No public tunnel, ever.** The phone reaches the PC only over `127.0.0.1`, your home network, Tailscale or NordVPN Meshnet.

### 2. A card before anything acts

- **Every action that is not completely safe raises one approval card** in plain words. Nothing runs until you answer, and there is no "approve all" anywhere. A model never approves for you.
- **Risky cards need Windows Hello** on the PC or your screen lock on the phone. Deletes and overwrites need two presses.
- **Stop, Cancel, mute, Undo and Deny always work at once**, and every change leaves a receipt with an Undo.
- **One deliberate exception, and you switch it on:** the GitHub pull request worker. One card turns it on; after that it merges pull requests whose required checks all pass and pushes fixes for failing ones in your name, without a card each time, until you turn it off.
- **You can read the rules.** *Settings → What asks first* lists every action. Making one stricter is instant; loosening one costs a card plus Windows Hello.

### 3. Voice that answers only you

- **Its own wake word.** "Hey Atlas" is a model trained for this project ([`backend/wakeword/hey_atlas.onnx`](backend/wakeword/)), on both the PC and the phone, off until you turn it on.
- **It checks that the voice is yours.** After you teach it your voice once, only your enrolled voice may command it by default ([`jarvis_voiceprint.py`](backend/jarvis_voiceprint.py)).
- **Speech stays local.** Recognition (faster-whisper, Parakeet) and the spoken voice (Kokoro and voices you add) run on your PC.
- **Atlas Live** is a hands-free conversation you can talk over. Ask for an errand ("in the background, research 4K monitors") and it keeps working while you talk.

### 4. A full assistant on the phone, not just a remote

- Chat, cards, memory, reminders, a calendar, habits, trackers and Atlas Live, with home-screen widgets, Quick Settings tiles and a floating face.
- **Pairing takes one QR code**, four matching words on both screens, and Windows Hello on the PC. No Atlas account.
- **It still helps when the PC is off.** You can download a small model to the phone (Gemma 4 or LFM2.5 are recommended) and a small speech model, so a typed or spoken question is answered on the phone with nothing sent anywhere. Each part is off until you turn it on.
- **Phone abilities are opt-in and fenced:** texting a contact (with a card first), ringing your phone, reading notifications of apps you choose, and controlling chosen apps. Banking and password apps are always blocked.

### 5. Memory you can read, question and erase

- **It learns from your own words, not from what it reads.** An email, web page or imported chat is "outside text" and is never saved as a fact about you. Health and money facts wait for your yes.
- **Every fact is listed** with Forget, grouped by topic, with people dossiers and a wiki built only from documents you give it. You can even ask *"what did I believe on this date?"*
- **Incognito and Private chats** keep nothing. Chat history and backups are encrypted.

### 6. Outside text cannot push it around, and it is honest about itself

- After Atlas reads an email, page or file, the next risky step has to ask first, and text that tries to rush you raises a warning that no control can clear.
- **It answers questions about itself from its own feature list** ([`features/features.json`](features/features.json)), not from a model's guess, and a CI check fails if this page names a module or document that does not exist.

## How Atlas compares

Checked against each project's public pages and docs in December 2026. These products change monthly, so treat the details as a snapshot.

| | **Atlas** | **Cloud agents**<br>ChatGPT dots, Gemini Spark, Claude Duet, Meta Muse, Grok Bot | **Built-in assistants**<br>Siri, Alexa+ | **Open-source agents**<br>OpenClaw, Hermes Agent |
|---|---|---|---|---|
| Where the model runs | Your PC's graphics cards (and optionally your phone) | The company's cloud | Mostly the company's cloud (Siri adds on-device and Private Cloud Compute) | Your machine or a host; usually a cloud model you bring |
| Where your memory lives | Your PC, every fact listed | The company's servers | The company's servers | Files the agent writes, often by itself |
| How you reach it | Its own PC and phone apps, private network only | The company's apps, some add Slack, Teams, WhatsApp or texting | Phone, speakers, the company's apps | Chat apps (WhatsApp, Telegram, Slack and more) |
| Who approves actions | You, on a card, every time; no "always allow" (one opt-in exception: the GitHub worker) | You for sends and payments; some offer standing rules or auto-review | You for purchases and some actions | Configurable modes; some paths can auto-approve |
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

**Where the others lead:** working while your devices are off, realtime voice, iPhone apps, big plug-in and skill stores, helper agents running in parallel, and many users. **Where Atlas leads:** nothing private leaves your home, one card per action, a voice check, memory you can read line by line, and an answer that still comes with the internet unplugged. Atlas is one owner's project, built for one person.

## What it can do

A short list. [docs/ATLAS-IN-DETAIL.md](docs/ATLAS-IN-DETAIL.md) has every feature.

- **Chat and quick questions** from a bar on the PC (`Alt+Space`), a larger window (the HUD, with five built-in HUD layouts) and the phone, with thinking levels (Off, Quick, Deep, Auto).
- **Reminders, alarms, timers, lists and its own calendar**, trackers ("log 40 dollars of gas"), habit and mood check-ins, and a morning briefing.
- **Files and notes:** search and read documents, write notes with a copy kept first, and work with Obsidian, Logseq and Joplin.
- **Email, Google Calendar and Home Assistant** once you connect them, with a card before anything is sent or switched.
- **Research:** private web search on your PC, deep research with sources, page and news watches, and price watches across several shops.
- **Talk to other AIs for you:** ask Gemini, ChatGPT, Claude, Copilot or Perplexity on their own sites, or carry on a chat from a share link. Nothing private goes into those chats.
- **GitHub help:** read and act on your own repository, resolve conflicts card by card, and (once you switch it on) a pull request worker that merges passing pull requests and fixes failing ones by itself.
- **PC help and control:** what each graphics card is doing, why the PC feels slow, and (off by default, one card per action) control of programs, a browser tab and shell commands.
- **Change any setting by asking**, in your own words, with a card first.
- **Skills** in the same SKILL.md format OpenClaw and Hermes use, installed only from a folder on your PC after a scan and a card.

## Built vs. proven

This project's rule is that **nothing is claimed that is not true**.

- **Built:** 187 features in [`features/features.json`](features/features.json) and the Android app.
- **Proven by hand:** far fewer. As of 2026-12-19, 29 features had been driven on the owner's real PC or phone; most others are proved by automated tests only.
- **Not measured on real hardware yet:** voice delay, echo cancellation, and the wake word's false-alarm rate. The phone's "Hey Atlas" has not been driven with a real phone microphone.
- **The memory database is not encrypted at rest** (it relies on your Windows account and BitLocker). Chat history and backups are encrypted.
- **The approval check narrows a gap without closing it.** A program written to attack Atlas, running as you, could still get around it. The voice check cannot tell a recording of your voice from you.
- **Deliberately absent:** approve-all, reading text messages, chat-app channels, a public skill market, a public tunnel, and an iPhone app.
- **Setup is not push-button yet.** The one-line installer needs a published `atlas-v*` release, and none exists yet.

The full dated list is in [docs/ATLAS-IN-DETAIL.md](docs/ATLAS-IN-DETAIL.md) under **Honest limits**, and field tests are recorded in [docs/FIELD-TEST-MATRIX-2026-10-11.md](docs/FIELD-TEST-MATRIX-2026-10-11.md).

## Quick start

You need a **Windows 11 PC** with a graphics card that can run a local model (the everyday models download about 5 to 6.5 GB; the owner's PC has three NVIDIA cards, so a single smaller card is untested), and optionally an **Android phone**. [docs/INSTALL.md](docs/INSTALL.md) is the full guide.

### 1. Install on the PC

Open PowerShell. This line only **looks** at your PC and prints the plan. It changes nothing:

```powershell
& ([scriptblock]::Create((Invoke-RestMethod 'https://raw.githubusercontent.com/darknight11ish/Epic-Jarvis/main/scripts/install-atlas.ps1'))) -Print
```

Run the same line without `-Print` to install. It installs Python and Ollama if missing, downloads Atlas and the model, and hands over to `scripts\setup-jarvis.ps1`. It is safe to run again.

**Honest note:** the installer only installs a published `atlas-v*` release, and none exists yet, so for now it stops and says so. Add `-AllowUnpinned` to install the newest `main` without that check, or install Git, Python 3.12 and Ollama with `winget`, then:

```powershell
git clone https://github.com/darknight11ish/Epic-Jarvis.git; cd Epic-Jarvis; powershell -ExecutionPolicy Bypass -File .\scripts\setup-jarvis.ps1
```

and `ollama pull` the model it names. The desktop app's installer is on the [desktop-latest release](https://github.com/darknight11ish/Epic-Jarvis/releases/tag/desktop-latest); if Windows says it "protected your PC", click **More info**, then **Run anyway**.

### 2. Say hello

Press `Alt+Space`, type `hello` and press Enter. An answer means the whole chain works. Try *"what can you do?"* next, or ask for a reminder to meet your first approval card.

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
Epic-Jarvis/
├── jarvis-desktop/   # Windows desktop app (Tauri 2, Rust + WebView2): the bar and the HUD
├── jarvis-client/    # Android app (Kotlin + Jetpack Compose)
├── jarvis-backend/   # the complete Python backend the setup script installs
├── backend/          # the backend's shipped modules, patches and test suites
├── features/         # features.json, the checked list of every feature both apps read
├── contract/         # words and fixtures both apps share
├── plugins/          # drop-in plug-ins
├── scripts/          # PowerShell: install, setup, update, backup
├── tools/            # checkers and generators that CI runs
└── docs/             # design docs, API reference and decision log
```

## Docs, contributing and license

**Read next:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (the design and its invariants), [docs/ATLAS-IN-DETAIL.md](docs/ATLAS-IN-DETAIL.md) (every feature and the full honest-limits list), [docs/INSTALL.md](docs/INSTALL.md), [docs/JARVIS-API.md](docs/JARVIS-API.md), [docs/DECISIONS.md](docs/DECISIONS.md), [CHANGELOG.md](CHANGELOG.md), and [docs/README.md](docs/README.md) for the map of every document.

**Contributing.** This is one owner's project, so start with [CLAUDE.md](CLAUDE.md). In short: a file under `backend/` has a twin under `jarvis-backend/` that must match; a pull request adds one fragment under `changelog.d/` (and `decisions.d/` for a decision) instead of editing `CHANGELOG.md`; run `python -B backend/run_suites.py` before pushing; and seven required checks gate a merge (`rust`, `frontend`, `backend`, `backend-windows`, `credential-manager`, `powershell-5`, `phone-unit-tests`).

**License.** [MIT](LICENSE) for the code in this repository. Third-party parts keep their own terms, listed in [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt), including wake-word models that are for non-commercial use only.
