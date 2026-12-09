# Atlas

> **The name.** The product is **Atlas**, and its spoken wake phrase is **"Hey Atlas"**. The repository is still called `Epic-Jarvis`, and the installer, folders, commands, data paths and API headers keep their `jarvis` names on purpose, so where your data lives and how updates arrive do not change. If you see "Jarvis" in a file name or a command, it is the same program. (`docs/ARCHITECTURE.md` section 8 has the wake-phrase detail, including how an older PC set to `hey_jarvis` keeps working.)

**A local-first personal AI assistant for one person: your Windows 11 PC and your Android phone.**

Your private material stays on your own machine. The everyday model runs on your own graphics card through Ollama, your memory and files stay in your own folders, and the phone reaches the PC only over a private device-to-device network. Anything consequential waits for an approval card that you answer.

**Who this is for, and what it is not.** This is **one person's assistant**, built for one owner and one home PC. It is not a team product, not a cloud service and not something that runs on a server you rent. You install it on your own Windows 11 PC, pair your own phone, and use it. It is **non-commercial**: the phone app is sideloaded and never listed on Google Play.

It is also **working software with honest gaps**, not a finished product. See [Honest limits](#honest-limits).

**Last refreshed 2026-12-08.**

## Contents

1. [What Atlas is](#what-atlas-is)
2. [What you need](#what-you-need)
3. [Quick start](#quick-start)
4. [Your first ten minutes](#your-first-ten-minutes)
5. [The five rules that are not negotiable](#the-five-rules-that-are-not-negotiable)
6. [What asks first](#what-asks-first)
7. [What Atlas can do](#what-atlas-can-do)
8. [Honest limits](#honest-limits)
9. [Repository structure](#repository-structure)
10. [Where to read next](#where-to-read-next)
11. [Contributing](#contributing)
12. [License and credits](#license-and-credits)

## What Atlas is

Atlas is three programs that talk to each other on your own network.

- **The backend** is a Python program on your Windows 11 PC. It holds your memory, decides what needs your permission, and talks to a local model through [Ollama](https://ollama.com/). It is the only part that touches your files, email and accounts. The desktop app can start it for you, so once it is set up there is no terminal window to keep open.
- **The desktop app** is the face on the PC: a small always-ready bar (press `Alt+Space`) for quick questions, and a larger window (the HUD) with five built-in HUD layouts, a Reminders tab, History, the approval cards and a view of what Atlas remembers. It is a Windows app built with Tauri, Rust and WebView2.
- **The Android app** is the companion on your phone, reached over **Tailscale** or **NordVPN Meshnet** (private device-to-device networks, never a public tunnel). It can chat, answer approval cards, show your memory lists, keep reminders and a calendar, and run Atlas Live (hands-free voice).

Everything that touches private material (email, files, credentials, stored memory) is answered by the **model on your PC**. A cloud model is used only for a turn you allow, inside a monthly spending cap you set, and it never sees the private material. A fresh install has no cloud lane at all.

![A frame from the Atlas launch video v6: an example answer that lists the web pages it read and flags a quote it could not find](videos/v6/jarvis-launch-v6.jpg)

*Watch the launch video: [Atlas launch video v6](https://github.com/darknight11ish/Epic-Jarvis/releases/download/launch-videos/jarvis-launch-v6.mp4) (26 seconds). Every earlier version is kept in [videos/](videos/README.md).*

## What you need

- **A Windows 11 PC.** The backend and the desktop app are Windows-only.
- **A graphics card that can run a local model.** The everyday models in the install steps below are downloads of about 5 to 6.5 GB. The larger focus presets (for example **General**, which uses `gemma4:26b-a4b-it-qat`) are chosen in the app afterwards, and the biggest ones spread one model across up to three cards. **Not verified:** this repository does not state a minimum card, and the owner's own PC has three NVIDIA cards, so treat a single smaller card as untested until you try it.
- **Three free programs, installed by one command below:** Git, Python 3.12 and Ollama. Add **Tailscale** or **NordVPN Meshnet** only if you want the phone.
- **An Android phone (optional).** The companion app is installed by sideloading an APK, never from the Play Store.
- **Free disk space for the models.** Plan on more if you add the large presets.

## Quick start

These are the shortest steps to a first chat. Each one has a full section in [docs/INSTALL.md](docs/INSTALL.md), which is the walking version - read that when something does not go as written.

1. **Install the programs.** Download [Git](https://git-scm.com/), [Python 3.12](https://www.python.org/downloads/) and [Ollama](https://ollama.com/) on the PC. One line does all three:

   ```powershell
   winget install --id Git.Git -e; winget install --id Python.Python.3.12 -e; winget install --id Ollama.Ollama -e
   ```

   Then close PowerShell and open a new one.

2. **Get this repository.**

   ```powershell
   git clone https://github.com/darknight11ish/Epic-Jarvis.git "$env:USERPROFILE\Epic-Jarvis"; cd "$env:USERPROFILE\Epic-Jarvis"
   ```

3. **Run the one setup script.** It copies the backend into `Documents\jarvis-backend`, sets it up, tells you the model command, installs the desktop app (from the signed published installer, or builds it), starts Atlas and checks it. It changes only that folder and your own user account:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\setup-jarvis.ps1
   ```

4. **Get the models.** The everyday model, `qwen3.5:9b` (the one the Documents & Notes and Agentic + Vision presets use), is about 6.5 GB, downloaded into Ollama's own folder. Then quit Ollama from its tray icon and start it again:

   ```powershell
   [Environment]::SetEnvironmentVariable('OLLAMA_KV_CACHE_TYPE','q8_0','User'); [Environment]::SetEnvironmentVariable('OLLAMA_KEEP_ALIVE','-1','User'); [Environment]::SetEnvironmentVariable('OLLAMA_CONTEXT_LENGTH','16384','User'); ollama pull qwen3.5:9b
   ```

   Fast uses the smaller `qwen3.5:4b` (`ollama pull qwen3.5:4b`). Typed chat still names the older **legacy** `jarvis-primary` copy (built from `qwen3:8b`) by default and Live names plain `qwen3:8b`, and `scripts\setup-jarvis.ps1` waits for `jarvis-primary` before starting Atlas, so a fresh install needs that about-5-GB line too:

   ```powershell
   ollama pull qwen3:8b; ollama create jarvis-primary -f backend\jarvis-primary.Modelfile
   ```

   **Settings → Focus presets** says which of the ten uses which model (and [docs/INSTALL.md](docs/INSTALL.md) section 1.8 explains the legacy copy); once the app is running, **Settings → Brain → Model** switches between models the PC already has.

5. **Check the backend is up.** Open [http://127.0.0.1:4719/](http://127.0.0.1:4719/) in a browser: you should see Atlas's own page. For a full check of everything at once, run this line (it changes nothing and saves `preflight.txt` on your Desktop):

   ```powershell
   $env:JARVIS_BACKEND = "$env:USERPROFILE\Documents\jarvis-backend"; $env:PYTHONIOENCODING = "utf-8"; py -3 backend\selftest.py --preflight | Tee-Object -FilePath "$env:USERPROFILE\Desktop\preflight.txt"; Write-Host "Saved to $env:USERPROFILE\Desktop\preflight.txt"
   ```

6. **Install the desktop app**, if the setup script did not: download the **signed** `.msi` or `-setup.exe` from the [desktop-latest release](https://github.com/darknight11ish/Epic-Jarvis/releases/tag/desktop-latest), or build it from this folder - needs Visual Studio Build Tools with the C++ workload, Rust and Node.js:

   ```powershell
   cd "$env:USERPROFILE\Epic-Jarvis\jarvis-desktop"; npm install; npm run tauri build
   ```

   The installer lands in `jarvis-desktop\src-tauri\target\release\bundle\nsis\`. Windows may say it "protected your PC": click **More info**, then **Run anyway**. Updates after that come from the same signed release (`scripts\update-jarvis.ps1`, or **Settings → Updates**, which says which version you are running and whether it is the newest published). Both download tags - `desktop-latest` for the PC and `client-latest` for the phone - are **rolling**: every build's own release notes name its exact version and the commit on `main` it came from (0.2.374 and 0.2.3303, the versions the 2026-10-31 field pass used), so that page, not this one, is where a version number belongs.

7. **Pair the phone.** Install **Tailscale** (or **NordVPN Meshnet**) on the PC and the phone and sign in with the same account. In the desktop app: **Settings → Connection → Let my phone reach this** (type the PC's `100.` address) and save; then the one firewall line in [docs/INSTALL.md](docs/INSTALL.md) section 3.2, and restart Atlas. Install the APK from the [client-latest release](https://github.com/darknight11ish/Epic-Jarvis/releases/tag/client-latest), open it, and on the pairing screen type the PC's Tailscale name (`yourpc.tailnet.ts.net:4719`) and the token from **Settings → Connection → Show the token for my phone**. Two things are worth knowing before you start: **pairing needs Windows Hello set up on the PC** (a PIN is enough), because the card that lets a phone in is a PC-only card that always asks for it; and if the phone already holds a token from an earlier try - a rotated key, a reinstalled PC, a moved address - it will not show the pairing screen again on its own, so open **Settings → Devices → Pair with your PC** in the phone app and start from there. **Unpair & clear the token** sits right below it and only takes the pairing away. If the phone's Devices card cannot reach the PC it now says exactly that, instead of calling a PC that is off or asleep an old one.

8. **Your first chat.** Press `Alt+Space` (or click **Re-claim `Alt+Space`** in **Settings → Shortcuts**, or tray icon → **Show or hide the Atlas bar** if another program took that key), type `hello`, and press Enter. An answer means the whole chain works.

## Your first ten minutes

Once `hello` gets an answer (step 8), these are good first things to try. All of them are in the shipped app; nothing here needs a cloud account.

- **Ask Atlas about itself.** Try *"what can you do?"* or *"how do I set a reminder?"*. Atlas answers from its own generated feature list and tutorials, not from the model's guess, and the same list is in **Settings → Abilities & commands** on both apps.
- **Meet your first approval card.** Ask for something that changes things, such as setting a reminder or reading a file. A card appears on the desktop (and on the phone once paired) saying exactly what will happen. Nothing runs until you press Approve, and Deny always works.
- **See what asks first.** Open **Settings → What asks first** to read, in plain words, which actions always raise a card. You can make it stricter there.
- **Look at what it remembers.** Atlas learns facts only from your own words, lists every one in both apps, and gives each a **Forget** button.
- **Pick how it talks.** **Settings → How Atlas talks** has built-in personalities, and **Settings → Focus presets** switches the local model for the job (the first switch to a large preset downloads that model).
- **Pair the phone** (step 7) when you want Atlas away from the desk. Pairing needs Windows Hello (a PIN is enough) set up on the PC.

If something does not go as written, [docs/INSTALL.md](docs/INSTALL.md) is the walking version and its **Known rough edges** list is the place to look first.

## The five rules that are not negotiable

These are not features. They are the promises the whole program is built around, and every change is checked against them. They are in the owner's own words, because the exact wording is part of the decision.

1. Anything touching email, files, credentials or stored memory stays on the local model. The app sends none of it anywhere.
2. The app never opens a public tunnel. No ngrok, no Cloudflare Tunnel, no Tailscale Funnel, no "share my Atlas".
3. API keys are allowed in the app - the owner reversed the old blanket ban on 2026-09-17, to unblock things like a GitHub API integration. Any key still gets the same care the pairing token already gets: never logged, sent only to the one service it authenticates against, and kept out of anything the app writes to disk in plain text.
4. The app never auto-approves anything, and blocks acting when the event stream is stale.
5. Non-commercial build. Sideloaded via adb, never listed on Play. The owner said on 2026-09-28 that Atlas will **never be commercialized**. So a non-commercial licence (CC BY-NC, CC BY-NC-SA) is no reason to avoid or replace a part - don't raise "it blocks selling Atlas" as a concern. Everything else those licences ask still applies: credit in `THIRD-PARTY-NOTICES.txt`, share-alike, no redistribution against their terms.

> **Five approved exceptions exist, and each is named and bounded.** Rule 1 is bent for exactly two things in what ships today.
>
> - A project's **"Shareable"** switch - off by default, approved by you each time it is used, and it never carries health or money numbers, memory, email or credentials - may send a short piece of that project's files, shown word for word on its card first, to a web search or a chatbot.
> - The **locked backup file** may be saved into a folder your cloud service syncs. It is a locked copy of what Atlas knows - which is exactly why its recovery code matters so much.
>
> Rule 4 is bent for exactly two things. One approval covers a whole chatbot conversation, and Atlas may then keep asking questions on its own, inside the limits you set (see **What asks first** below). One approval can also cover **web searches for the rest of a chat**: search only, granted by the card, ended by saying stop, by the chat ending, by an 8-hour cap or by a restart, kept in memory only, and Lockdown outranks it (the 2026-11-01 decision).
>
> And the fifth, decided by the owner on 2026-10-27: **"escalate to the cloud when the work is too complex"** is a standing yes to sending a hard question to your one chosen cloud service without a card for each question. It is off by default, it turns on only through one approval card, turning it off is instant, and every privacy gate plus the monthly money limit still run first (`docs/DECISIONS.md`, the 2026-10-27 entry). With it off - the default - nothing leaves the PC without your yes for that turn. Beyond these five, nothing else in these five rules is loosened anywhere.

### How the five rules are enforced

The rules above are the promises; this is the machinery behind them, so a reader can check them rather than take them on trust. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) has the full design.

- **Private by architecture, not just policy.** Anything touching your emails, local files, credentials, finances or long-term memory raises a latch that keeps that conversation on the local model - and the latch is re-checked on every hop toward a cloud model, so a sensitive turn cannot leave the PC.
- **One gate asks before any word leaves the PC.** `backend/jarvis_egress_gate.py` is the single question every part of Atlas asks before it opens a connection to the internet. An address on this PC itself is always allowed. Any other address needs three things at once: the standing cloud switch is on, Lockdown is off, and the monthly spending limit for that service is set and not yet reached. A feature that must never leave the PC can say so, and then the gate refuses whatever the switches say. A missing or damaged switch file counts as off. The chatbot API and the cloud quiz already ask it.
- **No public tunnel, by design.** The phone can only reach the PC over `127.0.0.1`, Tailscale or NordVPN Meshnet. There is no code path that opens an ingress tunnel, and the firewall rule in the install guide only allows the private `100.64` range.
- **Secrets by name, never by value.** Passwords and tokens live in Windows Credential Manager and are referred to as `vault://...`. A value is resolved only at the one outbound request that authenticates with it, and is scrubbed from logs, cards, results and errors everywhere else.
- **A person answers before anything consequential runs.** Actions follow **Plan → Describe → Gate → Run**: the plan is shown, a card says what will happen, nothing runs until you answer, and reversible changes keep a before/after snapshot so Undo can put them back. Deny always works, even while the connection is catching up - only Approve waits.

## What asks first

**Atlas never acts without a card for anything that leaves the PC or touches private things** - except the two standing yeses you can give it, both off until you grant them: the cloud escalation of 2026-10-27 (above) and the per-chat web-search grant (above). Otherwise it asks, you decide - on the PC or on the phone. Rule 4 above is the short version. Two qualifications, said plainly: **a card can cover a whole job, not just a single message.** When you approve a chatbot conversation, Atlas may then follow up with that AI *on its own*, inside the limits you set; and once you grant web search for a chat, later searches there go without a card until you stop it. Those are the two places rule 4 is deliberately loosened.

- Every action that is not completely safe raises **one approval card**. Nothing runs until you answer, and there is no "approve all" control anywhere. A card whose request has stopped waiting is marked expired - never approved - and the four cards with no deadline wait for you instead.
- **Risky cards** need Windows Hello on the PC, or your screen lock on the phone. With no lock set up, a risky card is refused until you set one up. A **small** read-only card - a web search, the news, a public query, or reading your own calendar, mail, notes or home - is approved by the card alone, with no fingerprint on top. That is the default on both apps; on the PC, saying "check the small approvals too" puts the check back on the small cards, and the phone's Security screen carries the same three choices as its own setting. This narrows a real gap without closing it - see **Honest limits** below.
- **Cards that replace or delete what is already there say so and take two presses.** They draw a plain warning heading stating whether the action deletes data, overwrites an existing note (where Joplin and Logseq keep no old copy), or replaces live code or state; the first press arms the button and says what the second will do, and only the second press sends. This covers deleting a file or a note, editing a note, forgetting a range of memory, clearing saved voice training, restoring a backup, registering an approval key and changing Atlas's own code. A single press only arms, so a cancelled card decides nothing.
- **Stopping is never held back.** Stop everything, Cancel on a job, muting and Undo all happen at once, with no card. The same is true of refusing an approval card: Deny works even while the connection is catching up - only Approve waits.
- **Outside text raises the bar.** In a turn that has read an email, a page, a file or other outside text, note writes, web searches and smart-home switches ask first.
- The named ways out of the PC - sending email, the chatbot driver, Open-Meteo weather, a web search that could repeat something private - each get their own card, and each card says what will leave the PC. The one exception is a search inside a chat where you granted web search above: that grant covers `search_the_web` and nothing else.

The full list, in plain words, is **Settings → What asks first** in both apps. It also has "make stricter" switches, and a short safe list the PC may loosen - each change costing one card plus Windows Hello. Nothing outside that list can be loosened from an app.

## What Atlas can do

A short version. [docs/ATLAS-IN-DETAIL.md](docs/ATLAS-IN-DETAIL.md) has the long, dated description of each feature.

- **Chat and quick questions** with `Alt+Space`, on the PC and the phone, with the model running locally.
- **Approvals from anywhere:** the bar, the big window and the phone all show the same card.
- **Memory that learns from your own words**, with a list you can read and a Forget button, plus encrypted chat history and encrypted backups.
- **Reminders and a calendar of its own**, including reminders that ask a question and routines of timed steps.
- **Your files and notes:** search and read documents, work with Obsidian, Logseq and Joplin notes, import a Notion export. Anything that writes asks first and keeps a copy of what it replaces.
- **Voice:** hands-free **Atlas Live** on the phone, and on the PC a check that a clip is your voice before the words are used. Speech recognition and speech output run locally.
- **Money and study helpers:** read bank files for spending, and study with flashcards graded without a model.
- **PC help:** what each graphics card is doing, and why the PC feels slow.
- **Focus presets:** switch the local model for the job from the Presets menu, with optional cloud lanes that are off by default and capped by a monthly spending limit.

The app also answers questions about itself from a generated list of its features (the in-app **Abilities & commands** directory), so the apps cannot drift apart from what they say they can do.

## Honest limits

This project says what is not done. One of its own architecture rules is that **nothing is claimed that is not true**. The headlines:

- **A lot is proved by automated tests, not by hands on a real PC or phone.** A row counts as working only after the feature is driven on real hardware; the record is [docs/FIELD-TEST-MATRIX-2026-10-11.md](docs/FIELD-TEST-MATRIX-2026-10-11.md), and **BLOCKED and NOT-TESTABLE are never counted as passes**.
- **Voice latency and echo cancellation are not measured on real hardware**, and no phone microphone has been driven for the "Hey Atlas" phone model. Its false-accept rate is unmeasured.
- **The memory database is not encrypted at rest** (it is plain SQLite behind your Windows account and BitLocker); chat history and backups are encrypted.
- **The approval gap is narrowed, not closed.** A program written specifically to attack Atlas can still get around it, and a token in Windows Credential Manager can be read by any program running as you.
- **Some features are built but not reachable yet** (for example habit and mood logs, the accounts view and the storage scan have no screen on either app).
- **Some things are deliberately absent:** no always-on screen watching, no approve-all, no deleting notes, no flight booking, no speech-to-text on the phone, no add-on marketplace.
- **Setup is not push-button.** It is a self-hosted install with a few PowerShell steps, which is why [docs/INSTALL.md](docs/INSTALL.md) has a "Known rough edges" list.

The full dated list, with the measurements, is in [docs/ATLAS-IN-DETAIL.md](docs/ATLAS-IN-DETAIL.md) under **Honest limits (the full dated list)**. A comparison with other personal assistants is in the same page.

## Repository structure

```text
Epic-Jarvis/
├── jarvis-desktop/   # the Windows 11 desktop app (Tauri 2, Rust + WebView2): the bar and the big HUD
├── jarvis-client/    # the Android app (Kotlin + Jetpack Compose)
├── jarvis-backend/   # the complete Python backend, ready to run (the setup script copies this to your PC)
├── backend/          # the backend's shipped modules, its patches against the PC copy, and the test suites that prove them
├── plugins/          # drop-in plug-ins (a loader and the ready ones)
├── tokens/           # W3C design tokens, compiled to desktop CSS and Android Compose
├── contract/         # the words and fixtures both apps read, so they cannot disagree
├── docker/searxng/   # local, private web search in a container
├── scripts/          # PowerShell: setup, update, backup and the patch stack
├── tools/            # checkers and generators, the ones CI runs
├── videos/           # each launch video's poster, plan, brief and share copy (the videos themselves are on the release)
└── docs/             # design docs, the API reference and the decision log
```

The counts in this tree move every day, so this page does not repeat them. [docs/README.md](docs/README.md) is the map of `docs/` and is kept current by its own checker.

## Where to read next

- [docs/ATLAS-IN-DETAIL.md](docs/ATLAS-IN-DETAIL.md) - the long feature description, the full dated honest-limits list and the comparison with other assistants.
- [CHANGELOG.md](CHANGELOG.md) - what changed, newest first.
- [docs/ABOUT-JARVIS.md](docs/ABOUT-JARVIS.md) - what Atlas is, in the project's own words.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) - **read first for the design**: the invariants, the one permission model every feature uses, memory, events, and what does not exist yet (section 8 lists what is desktop-only on purpose).
- [docs/JARVIS-API.md](docs/JARVIS-API.md) - the API reference, route by route, including the words the apps show.
- [docs/DECISIONS.md](docs/DECISIONS.md) - the dated record of the owner's decisions, and why each one exists.
- [docs/INSTALL.md](docs/INSTALL.md) - the long install guide, start to finish, with "Known rough edges".
- [docs/GOOGLE-CALENDAR-SETUP.md](docs/GOOGLE-CALENDAR-SETUP.md) - the one-time Google Cloud setup for the two-way calendar, click by click, and which of the two calendar ways to pick.
- [docs/MODEL-TOPOLOGY.md](docs/MODEL-TOPOLOGY.md), [docs/MEASURED-2026-10-30-CONTEXT.md](docs/MEASURED-2026-10-30-CONTEXT.md), [docs/MEASURED-2026-11-02-POOLED-LANE.md](docs/MEASURED-2026-11-02-POOLED-LANE.md), [docs/MEASURED-2026-11-07-THREE-GPU.md](docs/MEASURED-2026-11-07-THREE-GPU.md) and [docs/MEASURED-2026-10-05-owner-pc.md](docs/MEASURED-2026-10-05-owner-pc.md) - what runs on the cards; the measured 196,608-token everyday lane on 11436 and the 16,384-token default server on 11434; the 2026-10-30 ladder (and why 32K and 64K are not recommended there); the measured Coding pooled lane, its 49,152-token three-card window and its earlier two-card spill cap; and the numbers measured on this PC.
- [docs/MEDICAL-STORE.md](docs/MEDICAL-STORE.md) - the separated medical record: what protects it, what it deliberately leaves out, and the offline FHIR checker.
- [docs/FIELD-TEST-MATRIX-2026-10-11.md](docs/FIELD-TEST-MATRIX-2026-10-11.md) - what has been driven on real hardware and what has not; **BLOCKED and NOT-TESTABLE are never counted as passes**.
- [docs/README.md](docs/README.md) - every document, and which ones are current.

## Contributing

This is one owner's project, so start by reading [CLAUDE.md](CLAUDE.md): it holds the rules every change is checked against (the five rules above, a short list of owner decisions, and how the three apps stay in step).

- **Backend changes are two-file changes.** A file under `backend/` has a twin under `jarvis-backend/`, and the two must stay equal. `docs/ARCHITECTURE.md` and CLAUDE.md say which files this covers.
- **A pull request adds one changelog fragment** under `changelog.d/` and, for a decision, one under `decisions.d/`. It does not edit `CHANGELOG.md` or `docs/DECISIONS.md` directly (`changelog.d/README.md` and `decisions.d/README.md` explain why).
- **Run the backend checks before you push.** From the repository folder, this runs every backend test suite that can run on your machine (it stages a throwaway copy of the backend and never touches your real data; four suites that open a real browser window are skipped unless `JARVIS_ALLOW_VISIBLE_BROWSER_TESTS=1` is set):

  ```powershell
  python -B backend/run_suites.py
  ```

- **Seven required checks gate a merge** on GitHub: `rust`, `frontend`, `backend`, `backend-windows`, `credential-manager`, `powershell-5` and `phone-unit-tests`. The other jobs are informational.

## License and credits

Released under the **MIT License** - see [LICENSE](LICENSE), and [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt) for every third-party part and its own terms, including wake-word models that are non-commercial use only. The build is non-commercial and sideloaded only (rule 5 above); the MIT licence covers the code in this repository, not the parts it borrows.
