# Atlas

**A private AI assistant for one person, running on your own Windows 11 PC and Android phone.**

You talk to it by voice ("Hey Atlas") or by typing. The model runs on your own graphics card through [Ollama](https://ollama.com/), your memory stays in your own folders, the phone reaches the PC only over a private network, and nothing that changes anything happens until you approve a card.

> **About the name.** The product is **Atlas**. The repository, installer, folders, commands and API headers keep their old `jarvis` names on purpose, so existing installs and data paths do not move. If you see "Jarvis" in a file name, it is the same program.

It is **working software with honest gaps**: a lot is built, and far less has been driven by hand on a real PC and phone. [Built vs. proven](#built-vs-proven) says exactly where it stands.

![A frame from the Atlas launch video v6](videos/v6/jarvis-launch-v6.jpg)

*Launch video: [Atlas v6](https://github.com/darknight11ish/Epic-Jarvis/releases/download/launch-videos/jarvis-launch-v6.mp4) (26 seconds). Earlier versions are in [videos/](videos/README.md).*

## Contents

1. [What makes Atlas unique](#what-makes-atlas-unique)
2. [What it can do](#what-it-can-do)
3. [Built vs. proven](#built-vs-proven)
4. [Quick start](#quick-start)
5. [The five rules](#the-five-rules)
6. [Repository layout](#repository-layout)
7. [Docs, contributing and license](#docs-contributing-and-license)

## What makes Atlas unique

Most AI assistants today run on a company's cloud computer (Gemini, ChatGPT, Meta, Grok), or are free agents like OpenClaw and Hermes that default to a cloud model and are reached through chat apps such as Telegram or WhatsApp. Atlas takes the opposite position on almost every design choice. No other assistant we compared is **local, private, voice-first and phone-plus-PC at the same time**.

### 1. Your private material never leaves your PC

- **The thinking happens on your graphics cards.** The everyday model runs locally through Ollama. Focus presets switch models for the job (General, Coding, Pictures & Screens and more), and the largest ones spread one model across up to three cards.
- **One gate guards every way out.** [`backend/jarvis_egress_gate.py`](backend/jarvis_egress_gate.py) is the single check every part of Atlas must pass before opening an internet connection. Any address other than the PC itself needs the cloud switch on, Lockdown off, and a monthly spending limit that is set and not yet reached. A missing or damaged switch file counts as off.
- **Private turns are locked to the local model.** Once a conversation touches your email, files, credentials, money or long-term memory, it is marked private, and that mark is re-checked on every step toward a cloud model.
- **Cloud help is optional and off on a fresh install.** You can add one cloud service you choose (with your own key and a monthly cap) for questions that are too hard for your PC. Secrets live in Windows Credential Manager and are referred to by name (`vault://...`), never written to logs, cards or plain files.
- **No public tunnel, ever.** The phone reaches the PC only over `127.0.0.1`, your home network, Tailscale or NordVPN Meshnet. There is no code path that opens a public tunnel.

### 2. A card before anything acts, and a model never approves for you

- **Every action that is not completely safe raises one approval card** that says, in plain words, what will happen. Nothing runs until you answer. There is no "approve all" anywhere.
- **Risky cards need Windows Hello** on the PC or your screen lock on the phone. Cards that delete or overwrite something say so in a warning heading and need two presses.
- **Stopping is never held back.** Stop everything, Cancel, mute, Undo and Deny always work at once, even while the connection is catching up.
- **Every change leaves a receipt with an Undo**, and Atlas keeps a copy of a file before it changes it, so you can see the difference and put a version back.
- **You can read the rules.** *Settings → What asks first* lists every action and whether it asks. You can make any of them stricter instantly; loosening one costs a card plus Windows Hello.

By contrast, Hermes defaults to a "smart" mode where a model decides which commands need you, and an unconfigured OpenClaw runs commands with full access and no asking. Atlas has no such mode by design.

### 3. Voice that answers only you

- **Its own wake word.** "Hey Atlas" is a model trained for this project ([`backend/wakeword/hey_atlas.onnx`](backend/wakeword/)), shipped on both the PC and the phone. It is off until you turn it on with one card.
- **It checks that the voice is yours.** You teach Atlas your voice once (twelve short sentences, approved by a card). By default only your enrolled voice may command it ([`jarvis_voiceprint.py`](backend/jarvis_voiceprint.py)), and the PC checks that a clip is your voice before it uses the words. Neither OpenClaw nor Hermes does this.
- **Speech stays local.** Speech recognition (faster-whisper, Parakeet) and the spoken voice (Kokoro, plus voices you add) run on your PC.
- **Atlas Live** is a hands-free back-and-forth conversation on the PC or phone. You can talk over it and it stops at once. Cards are still decided by tapping, never by voice.

Honest limits: Live is turn by turn (a turn takes a couple of seconds), not a realtime stream yet. The voice check cannot tell a recording of your voice from you. The phone's "Hey Atlas" has not been driven with a real phone microphone yet.

### 4. A full assistant on the phone, not just a remote

- The Android app chats, answers cards, shows your memory, keeps reminders and a calendar, tracks habits and moods, and runs Atlas Live, with home-screen widgets, Quick Settings tiles and a floating face.
- **Pairing takes one QR code**, four matching words on both screens, and Windows Hello on the PC. No Atlas account and no token to copy.
- **It still answers when the PC is off.** You can load a small model on the phone itself (off until you turn it on, and Atlas never downloads one on its own). If the PC cannot be reached, a typed question is answered on the phone, clearly marked, with no memory, files or tools.
- **Phone abilities are opt-in and fenced.** Texting a contact by voice (with a card before sending), ringing your phone to find it, reading notifications of apps you choose (never banking, never text messages) and controlling chosen phone apps without a cable are all built. Banking and password apps are always blocked from control. Most of these are off by default and not yet driven on a real phone.

### 5. Memory you can read, question and erase

- **Atlas learns from your own words, not from what it reads.** An email, web page or imported chat is "outside text" and is never saved as a fact about you. Health, money and other sensitive facts wait for your yes.
- **Every fact is listed** with Forget and Erase-the-words buttons, grouped by topic, with people dossiers and a wiki built only from documents you give it.
- **You can ask "what did I believe on this date?"** and see what a fact said on a past day.
- **Incognito and Private chats** keep nothing and learn nothing. Chat history and backups are encrypted.

OpenClaw and Hermes let the model write its own memory files. Atlas shows you every fact and never keeps one you cannot see.

### 6. Outside text cannot push it around

Once Atlas has read an email, page or file in a turn, it says so on the answer and on the next card, and the next risky step (writing a note, a web search, a smart-home switch) has to ask first. If outside text tries to rush you into approving something, a warning banner appears that no control can clear, and an audit chain records what Atlas decided.

### 7. It is honest about itself

- **Atlas answers questions about itself from its own feature list** ([`features/features.json`](features/features.json), shown as *Settings → Abilities & commands*), not from a model's guess. Both apps read the same list, and a CI check fails if a screen or menu is missing from it or a listed one is gone.
- **Field tests never count a blocked test as a pass.** [`docs/FIELD-TEST-MATRIX-2026-10-11.md`](docs/FIELD-TEST-MATRIX-2026-10-11.md) records what was driven on real hardware.
- **Even this page is checked.** A CI job (`tools/check_readme_truth.py`) fails if the README points at a module or document that does not exist.

### Also rare elsewhere

- **Atlas can talk to other AIs for you:** it holds a conversation with Gemini, ChatGPT, Claude, Copilot or Perplexity on their own sites and brings back the answer, after one card that lists every chatbot it will ask. Nothing private goes into those chats.
- **Bring in old chats** from ChatGPT, Claude, Gemini or DeepSeek exports. Every fact found waits for its own yes.
- **Talk-to-type** (hold a key and speak into any program) and **Look at this** (Atlas reads the window in front of you once, with passwords, keys and card numbers blacked out first).

### At a glance

Checked against each project's own code and docs in December 2026. Details are in [docs/ATLAS-IN-DETAIL.md](docs/ATLAS-IN-DETAIL.md).

| | Atlas | OpenClaw | Hermes Agent | Big company assistants |
|---|---|---|---|---|
| Where the model runs | Your PC's graphics cards | Cloud by default, local possible | Cloud by default, local possible | The company's cloud |
| How you reach it | Its own PC and phone apps, private network only | Chat apps (Telegram, WhatsApp and many more) | Chat apps, desktop and phone apps | The company's apps |
| Who approves actions | You, on a card, every time | Permission modes, including a model review | "Smart" mode (a model decides) by default | You, for sends and purchases |
| What it remembers | Only facts from your words, all listed | Files the model writes | Files the model writes | The company's memory |
| Checks the voice is yours | Yes, on your PC | No | No | Not compared |

Where the others lead: realtime voice, iPhone apps, a large plug-in ecosystem, helper agents that run in parallel, and many users. Atlas is one owner's project.

## What it can do

A short list. [docs/ATLAS-IN-DETAIL.md](docs/ATLAS-IN-DETAIL.md) has every feature in detail.

- **Chat and quick questions** from a bar on the PC (`Alt+Space`), a larger window (the HUD, with five built-in HUD layouts) and the phone, with thinking levels (Off, Quick, Deep, Auto).
- **Reminders, alarms, timers, to-dos and its own calendar**, reminders that ask a question, timed routines, and a morning briefing built without the model.
- **Files and notes:** search and read documents, work with Obsidian, Logseq and Joplin, import a Notion export. Writing always asks first and keeps a copy.
- **Email, Google Calendar and Home Assistant** once you connect them, with a card before anything is sent or switched.
- **Research:** web search through a private search engine on your PC, deep research with sources, and page and news watches.
- **Jobs that survive a restart**, and a check-in pass every 30 minutes that files what it finds quietly.
- **Money, study and health helpers:** spending from bank files, flashcards, habits and a mood log (no scores, nothing learned from them).
- **PC help:** what each graphics card is doing, and why the PC feels slow.
- **Control of PC programs, a browser tab and shell commands**, each built, off by default and one card per action.
- **Skills** in the same SKILL.md format OpenClaw and Hermes use, installed only from a folder on your PC after a scan and one card. A skill cannot run code.

## Built vs. proven

This project's own rule is that **nothing is claimed that is not true**, so here is where it stands.

- **Built:** 187 features in [`features/features.json`](features/features.json) and the Android app.
- **Proven by hand:** far fewer. As of 2026-12-19, 29 features had been driven on the owner's real PC or phone; most others are proved by automated tests only. Most Live, phone-control and PC-control rows have not been run on real devices yet.
- **Voice delay and echo cancellation are not measured** on real hardware, and the wake word's false-alarm rate is unmeasured.
- **The memory database is not encrypted at rest** (it relies on your Windows account and BitLocker). Chat history and backups are encrypted.
- **The approval check narrows a gap without closing it.** A program written specifically to attack Atlas, running as you, could still get around it.
- **Deliberately absent:** approve-all, reading text messages, chat-app channels, a public skill market, a public tunnel, and an iPhone app.
- **Setup is not push-button yet.** The one-line installer needs a published `atlas-v*` release, and none exists yet (see below).

The full dated list is in [docs/ATLAS-IN-DETAIL.md](docs/ATLAS-IN-DETAIL.md) under **Honest limits**.

## Quick start

You need a **Windows 11 PC** with a graphics card that can run a local model (the everyday models download about 5 to 6.5 GB; the owner's PC has three NVIDIA cards, so a single smaller card is untested), and optionally an **Android phone**. [docs/INSTALL.md](docs/INSTALL.md) is the full guide, with a "Known rough edges" list.

### 1. Install on the PC

Open PowerShell. This line only **looks** at your PC and prints the plan (which model, how much it will download). It changes nothing:

```powershell
& ([scriptblock]::Create((Invoke-RestMethod 'https://raw.githubusercontent.com/darknight11ish/Epic-Jarvis/main/scripts/install-atlas.ps1'))) -Print
```

Run the same line without `-Print` to install. It installs Python and Ollama if missing, downloads Atlas and the model, and hands over to `scripts\setup-jarvis.ps1`, which sets Atlas up and starts it. It is safe to run again.

**Honest note:** the installer only installs a checked, published `atlas-v*` release, and none has been published yet, so for now it stops and says so. Add `-AllowUnpinned` to install the newest `main` without that check, or use the manual route: install Git, Python 3.12 and Ollama with `winget`, then

```powershell
git clone https://github.com/darknight11ish/Epic-Jarvis.git
cd Epic-Jarvis
powershell -ExecutionPolicy Bypass -File .\scripts\setup-jarvis.ps1
```

and `ollama pull` the model it names. The desktop app's own installer (`.msi` or `-setup.exe`) is on the [desktop-latest release](https://github.com/darknight11ish/Epic-Jarvis/releases/tag/desktop-latest); if Windows says it "protected your PC", click **More info**, then **Run anyway**.

### 2. Say hello

Open [http://127.0.0.1:4719/](http://127.0.0.1:4719/) to see Atlas's own page, then press `Alt+Space`, type `hello` and press Enter. An answer means the whole chain works. Try *"what can you do?"* next, or ask for a reminder to meet your first approval card.

### 3. Pair your phone (optional)

1. Install **Tailscale** (or **NordVPN Meshnet**) on the PC and the phone, signed in to the same account.
2. On the PC: **Settings → Connection → Let my phone reach this**, enter the PC's `100.` address, save, then run the firewall line in [docs/INSTALL.md](docs/INSTALL.md) section 3.2 and restart Atlas.
3. On the phone: open the [client-latest release](https://github.com/darknight11ish/Epic-Jarvis/releases/tag/client-latest) and tap the `.apk` (it is sideloaded, never on Google Play).
4. On the PC: **Settings → Devices → Pair a phone**. On the phone: **Scan the code on your PC**, check the PC name, tap **Connect**.
5. Approve the card on the PC if both screens show the same four words. Windows Hello (a PIN is enough) must be set up.

## The five rules

Every change is checked against these. The owner's exact wording, and the few named, bounded exceptions, are in [CLAUDE.md](CLAUDE.md) and [docs/DECISIONS.md](docs/DECISIONS.md).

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
├── plugins/          # drop-in plug-ins
├── contract/         # words and fixtures both apps share, so they cannot disagree
├── tokens/           # design tokens for desktop CSS and Android
├── docker/searxng/   # private local web search
├── scripts/          # PowerShell: install, setup, update, backup
├── tools/            # checkers and generators that CI runs
├── videos/           # launch video posters, plans and share copy
└── docs/             # design docs, API reference and decision log
```

## Docs, contributing and license

**Read next:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (the design and its invariants), [docs/ATLAS-IN-DETAIL.md](docs/ATLAS-IN-DETAIL.md) (every feature and the full honest-limits list), [docs/INSTALL.md](docs/INSTALL.md), [docs/JARVIS-API.md](docs/JARVIS-API.md), [docs/DECISIONS.md](docs/DECISIONS.md), [CHANGELOG.md](CHANGELOG.md), and [docs/README.md](docs/README.md) for the map of every document.

**Contributing.** This is one owner's project, so start with [CLAUDE.md](CLAUDE.md). In short: a file under `backend/` has a twin under `jarvis-backend/` and the two must match; a pull request adds one fragment under `changelog.d/` (and `decisions.d/` for a decision) instead of editing `CHANGELOG.md`; run `python -B backend/run_suites.py` before pushing; and seven required checks gate a merge (`rust`, `frontend`, `backend`, `backend-windows`, `credential-manager`, `powershell-5`, `phone-unit-tests`).

**License.** [MIT](LICENSE) for the code in this repository. Third-party parts keep their own terms, listed in [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt), including wake-word models that are for non-commercial use only.
