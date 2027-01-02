# Installing Atlas, start to finish

From a Windows 11 PC with nothing on it to a working, fully patched Atlas,
in order. Nothing here is aspirational: where something does not work yet,
it says so and tells you what to do instead.

**The desktop app is a download now, not a build.** A signed installer is
published on the [`desktop-latest`
release](https://github.com/darknight11ish/Epic-Jarvis/releases/tag/desktop-latest),
and step 5 installs it by double-clicking it. Building the app from source is
an appendix at the end of this page, for anyone changing the app itself.

**How to use this page.** Every command is ONE line. Copy the whole line,
paste it into **PowerShell** (Start menu → type `PowerShell` → Enter), press
Enter, and wait for it to finish before the next one. Where a step says
"open a NEW PowerShell window", do that - a program you just installed is
only found by windows opened after it.

The short version of the backend part: install four programs, get two
folders, then **one script** (`scripts\apply-patches.ps1`) does everything
else - the patches, the modules, the settings file, the Python packages -
and tests the result.

---

## The one-step way (new PC, nothing installed)

**Status: written and tested up to its plan screen, not yet run end to end on a
clean PC.** If it stops, it says which step failed, and running it again is
safe: whatever is already done is recognised and skipped.

`scripts\install-atlas.ps1` is the whole install below in one go, and it needs
no Git and no clone. It looks at the PC (Windows, graphics card and its memory,
RAM, free disk), prints a plain plan with the model it recommends and the size
of the download, and asks you **once**. Then it installs Python and Ollama with
winget if they are missing, downloads Atlas as a zip, downloads the models,
and hands over to `scripts\setup-jarvis.ps1`.

Open PowerShell (Start menu, type `PowerShell`, Enter). First read the plan -
this changes nothing:

```powershell
& ([scriptblock]::Create((Invoke-RestMethod 'https://raw.githubusercontent.com/darknight11ish/Epic-Jarvis/main/scripts/install-atlas.ps1'))) -Print
```

If you are happy with it, run the same line without `-Print`. (You can read the
script first at `scripts/install-atlas.ps1` in this repository; it is the file
that line downloads.) The recommendation is 9 GB-class `qwen3.5:9b` for a card
with 10 GB or more and `qwen3.5:4b` otherwise; add `-Model <name>` to choose
another. Installing the phone app and pairing are not part of it (part 3).

It installs only a **published, checked release**: the newest `atlas-v*` release
on GitHub, whose zip it compares with the SHA-256 published beside it, and it
deletes the download and stops on a mismatch. If no such release exists yet it
refuses; `-AllowUnpinned` installs from `-Ref` (default `main`) with no check, and
says so. The release is made by pushing a tag, for example `git tag atlas-v0.2.1;
git push origin atlas-v0.2.1` (`.github/workflows/atlas-source-release.yml`).
Not yet run: no release tag exists, so the pinned path is untested end to end.

The long way, step by step, follows - use it if the one-step way stops, or if
you want to see each part.

---

## Quick start: the shortest way to a first chat

The fewest steps from a fresh Windows 11 PC to typing a question and getting
an answer, then pairing the phone. Voice, tools and notes are left out - add
them later from the full sections. Each step names the full section that
explains it, for when something does not go as written.

In every command, replace `<your backend folder>` with the folder that holds
`jarvis_hud.py` on your PC (keep the quotes around it).

**You type that path once, not every time.** Step 3 below runs a script that
tells this PC where the folder is; the live check and the test suites read it
from then on. The patch script still takes the path on its own command line,
so keep it there where you see it.

**On the PC**

1. **Install Git, Python and Ollama** (section 1.1). One line; the programs
   install into their usual places under Program Files and your user folder:

   ```powershell
   winget install --id Git.Git -e; winget install --id Python.Python.3.12 -e; winget install --id Ollama.Ollama -e
   ```

   Then close PowerShell and open a new one.

2. **Get this repository** (section 1.2). It lands in
   `C:\Users\<you>\Epic-Jarvis`, and PowerShell moves into it:

   ```powershell
   git clone https://github.com/darknight11ish/Epic-Jarvis.git "$env:USERPROFILE\Epic-Jarvis"; cd "$env:USERPROFILE\Epic-Jarvis"
   ```

3. **Have your backend folder ready** (section 1.3). It is published in this
   repository, as `jarvis-backend\`, so copying it into place and pointing this
   PC at it is two lines - or one command, `scripts\setup-jarvis.ps1`, which
   also patches it, deals with the model, installs the desktop app and checks
   the result. By hand, first tell this PC where the folder is: one line, it
   changes nothing inside the folder, and the live check and the test suites
   then find the folder by themselves (section 1.5 has this in full):

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\install-backend.ps1 -BackendPath "<your backend folder>"
   ```

   Then set it up with the one script (section 1.5). It changes
   only that folder, and saves everything it prints to
   `<your backend folder>\_jarvis-logs\apply-patches-<date>.txt`:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\apply-patches.ps1 -BackendPath "<your backend folder>"
   ```

4. **Get the models** (section 1.8). The everyday model, `qwen3.5:9b`, is
   about 6.5 GB, downloaded into Ollama's own
   models folder (`C:\Users\<you>\.ollama\models`). Then quit Ollama from its
   tray icon and start it again from the Start menu:

   ```powershell
   [Environment]::SetEnvironmentVariable('OLLAMA_KV_CACHE_TYPE', 'q8_0', 'User'); [Environment]::SetEnvironmentVariable('OLLAMA_KEEP_ALIVE', '-1', 'User'); ollama pull qwen3.5:9b
   ```

   The Fast preset, for the quickest short answers, uses the smaller
   `qwen3.5:4b` - run `ollama pull qwen3.5:4b` too if you want it. **Settings
   → Focus presets** describes each of the ten.

   **And the older fallback, once.** Typed chat still names the older tuned
   copy `jarvis-primary` by default, and Live names plain `qwen3:8b`; neither
   has moved off that family yet, and the setup script mentioned in step 3
   waits for `jarvis-primary` before it starts Atlas. It is legacy, not the
   everyday model, but a fresh install still needs it. About 5 GB:

   ```powershell
   ollama pull qwen3:8b; ollama create jarvis-primary -f backend\jarvis-primary.Modelfile
   ```

5. **Install the desktop app** (section 2.1). It is a **download**, about 5 MB,
   signed, and it updates itself from the same release after this. This one
   line opens the release page:

   ```powershell
   Start-Process "https://github.com/darknight11ish/Epic-Jarvis/releases/tag/desktop-latest"
   ```

   Download `jarvis-desktop_0.2.<n>_x64-setup.exe` from it (the `.msi` beside
   it does the same job) and double-click it. Windows says it "protected your
   PC": click **More info**, then **Run anyway** (section 2.2). Nothing is
   built and nothing needs Visual Studio, Rust or Node.

   Building the app yourself is still possible and is in the
   [Appendix A](#appendix-a-building-the-desktop-app-from-source) at the end of
   this page - that is for changing the app, not for installing it.

6. **Let the desktop app start Atlas for you** - no PowerShell window to
   keep open (section 2.5). In Jarvis Desktop: tray icon → **Settings and
   help…** → **More options** (the closed box near the end) → **Starting
   Atlas for you**:
   - **Program**: press **Find it for me**.
   - **Arguments**: `<your backend folder>\jarvis_hud.py`
   - Switch on **Let Jarvis Desktop start and stop Atlas**, press **Save**,
     then **Start**.

7. **Your first chat.** Press `Alt+Space` (or tray icon → **Show or hide the
   Atlas bar**, if another program took that key), type `hello`, and press
   Enter. An answer means the whole chain works.

8. **Check everything at once** (section 1.11), from the repository folder.
   It changes nothing, and saves its result as `preflight.txt` on your
   Desktop:

   ```powershell
   cd "$env:USERPROFILE\Epic-Jarvis"; $env:JARVIS_BACKEND = "<your backend folder>"; $env:PYTHONIOENCODING = "utf-8"; py -3 backend\selftest.py --preflight | Tee-Object -FilePath "$env:USERPROFILE\Desktop\preflight.txt"; Write-Host "Saved to $env:USERPROFILE\Desktop\preflight.txt"
   ```

**The phone** (Part 3). It reaches the PC only through **Tailscale** or
**NordVPN Meshnet**, at home too. Tailscale is shown here.

9. **Tailscale on both** (section 3.1). On the PC, one line (it installs
   into Program Files), then open Tailscale from the Start menu and sign in.
   On the phone, install Tailscale from the Play Store, sign in with the
   same account, and switch it on:

   ```powershell
   winget install --id Tailscale.Tailscale -e
   ```

10. **Let the phone in** (section 3.2). In Jarvis Desktop, Settings →
    **Connection** → **Let my phone reach this**: type the PC's Tailscale
    address (it starts with `100.`; the Tailscale app shows it), press
    **Save**, then in **Starting Atlas for you** press **Stop** and
    **Start**. Then one line in PowerShell **opened as administrator**
    (right-click PowerShell → Run as administrator); it adds one Windows
    Firewall rule and writes no file:

    ```powershell
    New-NetFirewallRule -DisplayName "Atlas backend (private mesh only)" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 4719 -RemoteAddress 100.64.0.0/10 -Profile Any
    ```

11. **Install the app and pair** (section 3.3). Install the APK from the
    [`client-latest` release](https://github.com/darknight11ish/Epic-Jarvis/releases/tag/client-latest).
    Easiest: on the PC open **Settings → Devices → Pair a phone**, then on the
    phone tap **Scan the code on your PC** (section 3.3 has the details).
    The older way still works: on the pairing screen, type the PC's Tailscale
    **name** (it ends in `.ts.net`), then the token from Jarvis Desktop's
    Settings → **Connection** → **Show the token for my phone**. Spaces do not
    matter. **Show token** under the box shows what you typed, to check it.

12. **If the phone does not connect**, run step 8's line again: its "Can your
    phone reach Atlas?" lines check the phone address, Tailscale on the PC,
    Atlas listening for the phone, and the firewall rule, and each says
    what to do. The phone itself says "Tailscale (or Meshnet) is off on this
    phone" when that is the problem. Section 3.4 has the rest.

After a restart of the PC, Atlas starts again when Jarvis Desktop does; to
have Jarvis Desktop start with Windows, switch on **Start Jarvis Desktop
when Windows starts** (Settings → More options → Startup and logs).

---

## What you are installing

Three things, and it is worth knowing which is which, because when something
breaks the error usually names the wrong one.

| | what it is | who starts it |
|---|---|---|
| **The backend** | `jarvis_hud.py` — a Python program. This *is* Atlas: the model, the memory, the approval queue. | you, or the desktop app |
| **Jarvis Desktop** | the Windows app: the Atlas bar (Alt+Space), the tray icon, the widget, the Brain. A **client**. | you |
| **The phone app** | `jarvis-client`. Also a client. | you |

Both clients are windows onto the backend. If the backend is not running,
both are offline and neither can do anything about it on its own.

Two folders, and they are different:

- **This repository** (the code on GitHub) - the patches, the modules, the
  scripts, the apps. Step 1.2 puts it at `C:\Users\<you>\Epic-Jarvis`.
- **Your backend folder** - where `jarvis_hud.py` lives, on your PC only.
  The owner's is
  `C:\Users\alex\Documents\Claude\Open jarvis files\Desktop program`.
  The commands below use that path; change it if yours is elsewhere.

---

## Part 1 — The backend

### 1.1 Install the programs

Git (to get this repository), Python (runs the backend) and Ollama (runs the
model on your graphics card). One line:

```powershell
winget install --id Git.Git -e; winget install --id Python.Python.3.12 -e; winget install --id Ollama.Ollama -e
```

Then **close PowerShell and open a new one**, and check all three are found:

```powershell
git --version; py -3 --version; ollama --version
```

Three version numbers means you are done. **Do not use the word `python` on
its own** to run anything: on a fresh Windows 11, `python` is a Microsoft
Store shortcut that is not Python at all - it opens the Store, or prints
"Python was not found", and a program started with it looks started while
nothing is running. `py -3` is the real one. The scripts here know this and
use `py -3` themselves.

### 1.2 Get this repository

One line. It lands in `C:\Users\<you>\Epic-Jarvis`, and the second half moves
PowerShell into that folder:

```powershell
git clone https://github.com/darknight11ish/Epic-Jarvis.git "$env:USERPROFILE\Epic-Jarvis"; cd "$env:USERPROFILE\Epic-Jarvis"
```

If the repository is private, Git opens a browser window to sign in to
GitHub first. **Run every command below from this folder** - each one names
files relative to it. To get back here in a new window:
`cd "$env:USERPROFILE\Epic-Jarvis"`. To update it later: `git pull`.

### 1.3 Get the backend files

**This is now a copy, not a search.** The Python program that does the work —
`jarvis_hud.py` and the 180 files beside it — is published in this repository,
in [`jarvis-backend/`](../jarvis-backend/README.md), as plain source under the
same licence as everything else here. Step 1.2's clone already fetched it.

Copy it to a folder of your own, because the next steps write into it and a git
clone is a bad place for a program that rewrites itself:

```powershell
Copy-Item -Recurse -Force .\jarvis-backend "$env:USERPROFILE\Documents\jarvis-backend"
```

**Wherever this page says "your backend folder", use
`C:\Users\<you>\Documents\jarvis-backend`.**

**If you are the author**, this section is not for you. Your backend is the
folder you have always used, and the patches in `backend\` are written against
it; keep using its path in the steps below.

**Why this took until 2026-10-06.** The backend existed in exactly one place on
Earth — the author's PC. Searching for a public copy found two unrelated things
(`open-jarvis/OpenJarvis` keeps its code under `src/openjarvis/` with no flat
`jarvis_*.py` at all, and `Twsman1/JARVIS`'s `jarvis_hud.py` is a wake-word
overlay, not an HTTP server), and fifteen modules — `jarvis_hud.py`,
`jarvis_gate.py`, `jarvis_extract.py`, `jarvis_models.py`, `jarvis_skills.py`
and ten others — had no copy anywhere. They were produced in assistant
conversations and saved to disk, which made those conversations their only
origin. `jarvis-backend/README.md` says where the published copy came from and
what it deliberately leaves out.

Ten modules that were lost *have* been rebuilt, and live in this repository
(`backend\rebuilt\`), along with every newer module. You do not copy those by
hand: step 1.5 does, and the published folder already has them.

**Or let one command do the whole first part.** From the folder you downloaded
this into:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup-jarvis.ps1
```

It copies the published folder into place, runs 1.5's two scripts, says whether
Ollama and Atlas's model are ready, installs the desktop app (part 2, by
calling `scripts\update-jarvis.ps1`), starts the backend, and runs the live
check. Two honest limits, both by design: it **prints** 1.7's model command
rather than downloading about 5 GB for you, and if the model is missing it stops
before starting an assistant that cannot answer.

`-Print` means "show me the plan and change nothing". Add it to see each command
it would run, with your own paths in it. One exception, because there is nothing
else it could do: if Ollama or the model is missing, the model line is printed as
two commands for **you** to run, in the same words a real run would use. The
other switches: `-RunTests` also runs the long test suites (off by default), `-BackendPath` puts the folder
somewhere else, `-SkipDesktop` leaves the desktop app alone, `-NoStart` starts
nothing and prints the start line instead, and `-FromSource` builds the desktop
app from this folder instead of downloading the published installer.

### 1.4 Check the backend folder

One line. It reads every file in your backend folder, works out which
modules they need, and says which are there. It changes nothing.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\check-backend.ps1 -BackendPath "$env:USERPROFILE\Documents\jarvis-backend"
```

(`-ExecutionPolicy Bypass` lets Windows run this one script file without
changing any setting. Without it, Windows refuses script files by default.)

- **`ok`** - there.
- **`not yet`** - this repository ships it; step 1.5 copies it in. On the
  published folder from 1.3 there should be none of these.
- **`MISSING`** - not there, and this repository does not have it either.
  Find it before going on (the list is most-needed first, and one missing
  file hides the others). It lists the files that need each one.

### 1.5 Tell this PC where the backend is, then run the one script

**First, one line that retires the path.** Almost every command in this
project needs to know which folder your backend is in, and this writes it
down once, for your Windows account:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install-backend.ps1 -BackendPath "$env:USERPROFILE\Documents\jarvis-backend"
```

(That is the folder you made in 1.3. If you are the author it is your own
backend folder instead — **replace the path with yours**, the folder holding
`jarvis_hud.py`. Every command on this page with that path in it needs the same
replacement.)

It checks the folder really is a backend folder (it must hold
`jarvis_hud.py`) **before** it changes anything, so a wrong path cannot be
half-installed. It looks at file **names** in that folder and nothing else:
it never opens a file, and the only thing it changes anywhere is that one
setting. It prints exactly what it changed and how to undo it. Add `-Print`
to see what it would do without doing it. Safe to run twice, and again if
you move the folder.

If it says the folder has no `jarvis_hud.py`, fix that first - step 1.3 says
where those files come from. **Open a NEW PowerShell window** afterwards, so
the new setting is picked up.

**Then the script that does the work.** One line:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\apply-patches.ps1 -BackendPath "$env:USERPROFILE\Documents\jarvis-backend"
```

**On a fresh copy of the published folder it does not use the patches.** Five
main files in that copy are finished by `tools/finish_new_install.py` instead:
the log says `New PC  : this folder started as this repository's own published
copy`, then `The five main files are finished and up to date`. It checks the
result before it writes, and keeps the old files in a `_jarvis-backup-...`
folder. A PC that is already in use is patched as before. The script then does
its other work — the Python packages, the settings file, and the test suites
(add `-SkipTests` to leave those out: they take hours, and some of them fail on
a fresh copy).

(If it stops and says an Atlas program is running, close Atlas first —
right-click the tray icon and choose "Stop the backend" — then run the line
again. `-Force` skips that check; only use it when you know the folder is not
in use.)

**Keep `-BackendPath` on this one, with your own folder in it.** The setting
you just saved is read by the live check and the test suites; this script
still has a folder of its own written into it, and if you leave the parameter
out it uses that one. (Making it read the saved setting too is a change to
the patch script itself - the one script on this page that is allowed to
alter your backend - so it is written down here rather than done quietly:
**not done yet**.)

In order, it:

1. **Rehearses** every patch on a throwaway copy of your files. If any would
   not apply, it stops, prints why, and says **NOTHING HAS BEEN CHANGED** -
   true: your folder was never opened. Send that output back.
2. **Backs up** every file it is about to change, into a
   `_jarvis-backup-<date>` folder inside your backend folder, then applies
   the patches. Among them: the pairing token, `127.0.0.1` staying reachable
   when the phone is paired, chat actually reaching Ollama, nothing ever
   approved without you, and private content never leaving the PC.
3. **Copies in every module this repository ships** - the ten rebuilt ones,
   the tools, and the new modules the patches call - backing up any older
   copy first.
4. **The settings file** (`jarvis-framework.toml`): if you have none, it
   puts this repository's copy beside `jarvis_hud.py`. **If you have one, it
   is never overwritten** - the script lists, setting by setting, how yours
   differs from this repository's, for you to decide on.
5. **Installs the Python packages** in `backend\requirements.txt` (memory
   search by meaning, the voice features). A minute or two the first time.
6. **Runs the test suites** against your backend and prints a summary.

**Everything it prints is also saved**, one file per run, in a
`_jarvis-logs` folder inside your backend folder
(`_jarvis-logs\apply-patches-<date>.txt`); the `Log` line near the top of
what it prints gives the exact file. Send that file back if a run goes
wrong - no token or key is ever printed by the script.

It is safe to run again - after a `git pull`, run the same line. It works out
what is already done and does the rest.

**Update the desktop app at the same time** (build and install it again,
Part 2). The first time the patched backend starts, it moves its pairing
token out of the old plain-text file into Windows Credential Manager and
deletes the file. A desktop app built before 2026-09-24 only knows that old
file, so it would be locked out of its own backend until it is updated.

**If you ran this script before, it will recognise the older patches and
replace them.** Some patches were changed after they were first published.
The script keeps every earlier version (in `backend\patch-history`), finds
which one your backend has, takes it off and puts the current one on -
rehearsed on a copy first like everything else. It prints a line starting
`older` for each one it replaces, so you can see what happened.

**If it ends with failures**, send back what it printed. A failing suite
here is a real finding: CI runs the suites too, but the ones that test a
patch against *your* `jarvis_hud.py` can only run on your PC.

### 1.6 The settings file, and turning tools on

`jarvis-framework.toml` holds the decisions only you make: which actions ask
you first (`[autonomy.tiers]`), and which tools the model may use. The
backend looks for it in this order and uses the first it finds:

1. the file named by the `JARVIS_FRAMEWORK_TOML` environment variable, if set;
2. `C:\Users\<you>\.openjarvis\jarvis-framework.toml`;
3. beside `jarvis_hud.py` in your backend folder (where step 1.5 puts one);
4. the folder above that.

**Tools are off until you name them - except web search.** Step 1.5 copies
in the tool modules (checking GitHub for an existing library, reading and
clicking other windows, the phone over adb, a browser, calendar, email,
notes, Home Assistant), but the model is offered a tool only if the
`enabled` list under `[tools]` names it - and every action a tool takes
still goes through the approval gate. This repository's copy of the file
ends with:

```toml
[tools]
enabled = ["web_search"]
```

so a PC set up from it can search the web and nothing else (the owner's
decision of 2026-09-27, "web search ships switched on"). **If your settings
file is older than that, it has no `[tools]` section at all**, so every
tool is off, web search included, until you add one.

To turn another tool on, add its name **inside that same list** (the names
are the tools' names in `backend\jarvis_agent.py`), for example
`enabled = ["web_search", "calculator"]`. If your file has no `[tools]`
line yet, add both lines above at the end of it. **Do not add a second
`[tools]` line** to a file that already has one: a settings file with the
same heading twice cannot be read at all.

The four reading tools (calendar, email, notes and home status) can also be
switched on from the desktop app instead of this file: Settings, **What asks
first**, "Offer this to the AI model" - one approval card plus Windows Hello
each. `backend\README.md` has a section per tool saying what it needs set up
first and which approval tier it asks under. Restart the backend after
editing the file.

### 1.7 Web search, if you want it to work straight away

Skip this if you do not care about web search yet - but know what it costs
to skip. **Atlas's shipped search is SearXNG, and SearXNG is a Docker
container on this PC.** With Docker not installed or not running, your first
"look that up" fails, and the reason is not one this guide has raised until
now. Nothing else in Atlas needs Docker: this is the one thing it is for.

**The way that needs no Docker: use DuckDuckGo instead.** It is built in (it
needs one Python package, `ddgs`, which step 1.5 installs) and needs no key
and no account. Say to Atlas:

> use DuckDuckGo for web search

**The default way, in four lines.** Install **Docker Desktop** (with WSL 2,
which its own installer offers), **leave it running**, then:

```powershell
cd "$env:USERPROFILE\Epic-Jarvis\docker\searxng"; docker compose up -d; docker compose ps
```

`docker compose ps` should list `searxng` with a status starting `Up`. Its
files are the repository's `docker\searxng\` folder, and it answers only on
this PC - never your home network, never the internet - because the compose
file publishes it on `127.0.0.1`.

**What you will see if neither is running**, in Atlas's own words:

> SearXNG isn't running on this PC - nothing answered at http://127.0.0.1:8888.
> Start it in Docker Desktop (backend/README.md, "Web search"), or switch web
> search to another provider.

That message offers to switch, and says how: say **"use DuckDuckGo for web
search"**, or choose a provider in Settings, Web search. Those two are the
providers that need no key and no account; Atlas has five, and
`backend\README.md`, "Web search", step 3a is the full runbook for the
default one (the one setting SearXNG needs, how to check it answers, how to
stop it).

### 1.8 The models

One time. The first two commands are settings Ollama reads at start-up (a
Modelfile cannot hold them); the rest downloads the everyday model,
`qwen3.5:9b` - about 6.5 GB - into Ollama's own models
folder:

```powershell
[Environment]::SetEnvironmentVariable('OLLAMA_KV_CACHE_TYPE', 'q8_0', 'User'); [Environment]::SetEnvironmentVariable('OLLAMA_KEEP_ALIVE', '-1', 'User'); ollama pull qwen3.5:9b
```

Then quit Ollama from its tray icon and start it again, so it reads the two
settings. [`MODEL-TOPOLOGY.md`](MODEL-TOPOLOGY.md) says why this model and
these numbers, and how to check it is really running on the graphics card
and not spilling into system memory (which makes everything about five times
slower with no warning).

**Fast.** The Fast preset, for the quickest short answers, names the smaller
`qwen3.5:4b`; pull it too if you want that preset:

```powershell
ollama pull qwen3.5:4b
```

The presets in the chat bar (Settings → **Focus presets** describes each one,
and `backend\jarvis_presets.py` is the list they come from) name `qwen3.5:9b`
on most lanes and `qwen3.5:4b` for Fast; Coding and General Uncensored name
their own models, which this page does not download. A preset switches the
model the app uses; it does not change your chats, your memory or the settings
above.

**The older fallback (legacy).** Typed chat still names the older tuned copy
`jarvis-primary` as its built-in default (`backend\jarvis_chatbot.py`'s
`MAIN_MODEL_DEFAULT`), and Live names its plain base model, `qwen3:8b`
(`[live] model` in the shipped settings). `scripts\setup-jarvis.ps1` refuses
to start Atlas until `jarvis-primary` is built. The presets above are the
everyday models; this one stays only because those code paths still need it.
About 5 GB:

```powershell
ollama pull qwen3:8b; ollama create jarvis-primary -f backend\jarvis-primary.Modelfile
```

**Another graphics card, or a different one?** Once the desktop app is
running (Part 2), open Settings, **Hardware and models**. It lists your
cards and offers three setups worked out for them (fastest answers,
smartest answers, most features), each with its own one-line command.
Nothing changes until you pick one, and each step then asks you with its
own approval card. Its **Measure** button checks that the model really is
all on the graphics card.

**Voice (optional).** Talking to Atlas needs model files downloaded onto the
PC as well. `backend\README.md`, section **"Voice that works"**, has the
steps.

**And it has to know it is you before it acts on anything you say.** The
shipped settings have `[voice]` `enabled = true`, `mode = "owner"`, which
**fails closed**: with no voice of yours learned, a spoken command is refused
rather than obeyed (`backend\rebuilt\jarvis-framework.toml`, section 14 -
"no model, no profile, or a processing error all mean 'not the owner'").
Teach it your voice first in **Settings → Voice** (*"You can teach it your
voice here, through this PC's microphone"*), or type instead of speaking
until you have. The phone can do the training too, for this PC's microphone.

### 1.9 Start it

One line (change the path if your backend folder is elsewhere):

```powershell
cd "$env:USERPROFILE\Documents\Claude\Open jarvis files\Desktop program"; $env:HF_HUB_DISABLE_TELEMETRY = "1"; $env:DO_NOT_TRACK = "1"; $env:ANONYMIZED_TELEMETRY = "False"; py -3 jarvis_hud.py
```

The three `$env:` settings in the middle tell the libraries Atlas uses (the
model downloader, and tools that honour the shared "do not track" switch) not
to report anything about your use. Atlas also sets them itself once it is
running; putting them in the start line makes sure they are on before any
library loads. (Supply-chain audit, 2026-09-30. They cover those three names
only - `docs/ARCHITECTURE.md` says which telemetry is not covered.)

Read what it prints at the top. Three lines matter:

- A `token` line saying `in Windows Credential Manager` - the pairing token
  was made and saved (step 1.5 applied the patches that do it). If it says
  `NOT SAVED` or `STILL IN THE OLD PLAIN-TEXT FILE` instead, the lines under
  it say why. If it says `token NONE - jarvis_token_store.py is missing from
  this folder`, that file was not copied in; run step 1.5 again. No token
  line at all - or one that only shows a file path ending in
  `.openjarvis\token` - means `token-store.patch` is not applied yet; run
  step 1.5 again and read what it says about that patch.
- `routing off - jarvis_router.py / jarvis_recall.py not found` — **this
  message names the wrong file.** It prints both names whichever is missing.
  Check which one you actually lack.
- If the memory block is missing entirely, one of the memory modules failed
  to import and Atlas has no memory. The banner does not say so.

Leave this window open. Everything it prints goes here and nowhere else.

The browser page at `http://localhost:4719/` needs `jarvis_hud.html` beside
`jarvis_hud.py`. The desktop app does not: it carries its own copy. If you
want the browser page, copy `jarvis-desktop\src\jarvis_hud.html` into your
backend folder; without it that address returns an error (a 500) while
everything else works.

**After every restart of the PC, Atlas is off again** until you run this
line again - or until the desktop app starts it for you (step 2.5, "Let
Jarvis Desktop start and stop Atlas", together with "Start Jarvis Desktop
when Windows starts").

### 1.10 Keep the PC awake

**Alarms, reminders and "tell me when" go off on the PC, by the PC's clock.**
While Windows has the PC asleep, nothing goes off, and the phone cannot reach
Atlas either; when the PC wakes, anything that was due goes off once and
says when it was missed (backend/README.md, "Timers, alarms, reminders").

To keep the PC awake while it is plugged in, one line in PowerShell (the
screen can still turn itself off; this changes only the sleep timer on mains
power, and writes no file):

```powershell
powercfg /change standby-timeout-ac 0
```

To undo it, the same line with a number of minutes instead of `0`, or
Windows Settings → System → Power → Screen and sleep. The live check
(below) warns when the PC sleeps on mains power.

### 1.11 Check that it all works

With Atlas running, open a **second** PowerShell window in this
repository's folder (`cd "$env:USERPROFILE\Epic-Jarvis"`) and run this one
line, with your backend folder - the one holding `jarvis_hud.py` - between
the first quotes. It checks the running Atlas end to end and ends with
"N pass, N fail, N warn"; the result is also saved as `preflight.txt` on
your Desktop:

```powershell
$env:JARVIS_BACKEND = "$env:USERPROFILE\Documents\Claude\Open jarvis files\Desktop program"; $env:PYTHONIOENCODING = "utf-8"; py -3 backend\selftest.py --preflight | Tee-Object -FilePath "$env:USERPROFILE\Desktop\preflight.txt"; Write-Host "Saved to $env:USERPROFILE\Desktop\preflight.txt"
```

It changes nothing. Each FAIL says what to do. If it says `jarvis_hud.py is
not in ...`, the folder between the first quotes is not your backend
folder.

---

## Part 2 — The desktop app

### 2.1 Install it

There is nothing to build and nothing to install first. Every push to `main`
that changes the desktop app publishes a new signed installer to the rolling
[`desktop-latest` release](https://github.com/darknight11ish/Epic-Jarvis/releases/tag/desktop-latest),
and the app you install updates itself from that same release afterwards.

1. **Open the release page** (one line; the link works in a browser too):

   ```powershell
   Start-Process "https://github.com/darknight11ish/Epic-Jarvis/releases/tag/desktop-latest"
   ```

2. **Download `jarvis-desktop_0.2.<n>_x64-setup.exe`** - the newest one, about
   5 MB. The `.msi` beside it does the same job if you prefer that kind of
   installer. Every installer there has a `.sig` file next to it; that is the
   signature the app checks before it will install an update, and a release
   with an installer but no `.sig` is one to leave alone.

3. **Double-click it.** Windows says it "protected your PC" - that is the next
   section (2.2), and it is expected: signing here means the *update* is
   verified by the app, not that Windows trusts the publisher.

**Nothing installs on its own.** A person presses the button - in **Settings →
Updates**, or by running `scripts\update-jarvis.ps1`, which checks the same
signature before it runs a download. That is a rule here, not a setting you
have not found yet.

**Building it yourself** - Visual Studio build tools, Rust and Node.js, then
20-40 minutes of compiling - stays possible and is what you want if you are
changing the app. Those commands are in
[Appendix A](#appendix-a-building-the-desktop-app-from-source) at the end of
this page, and section 1.3's setup script does it for you with `-FromSource`.

### 2.2 Get past SmartScreen

The app is **not code-signed**. There is no way around this that does not cost
money, and paying for an EV certificate no longer buys instant reputation —
Microsoft removed that in 2024. So:

1. If your browser blocks the download: ⋮ → **Keep** → **Keep anyway**.
2. Double-click the installer. A blue dialog says *"Windows protected your PC"*.
   The only button is **Don't run**.
3. Click **More info** — the small link, easy to miss.
4. Click **Run anyway**.
5. The installer runs. No UAC prompt: it installs for you only, into
   `%LOCALAPPDATA%`, which is where all its settings live anyway.

### 2.3 What you will actually see on first launch

The README used to say the app has no window at startup. **It does.** Expect:

- a **1280×820 HUD window**, centred and focused;
- a small **320×44 glass pill** at the top-left — the widget, always on top;
- a **tray icon**, which on Windows 11 starts hidden in the `^` overflow.
  Drag it onto the taskbar now. You will need it.
- the first time only, a small **Welcome** window: **five** short screens (the
  tray icon, approval cards, what Atlas remembers, how to talk to it, and
  where the settings are). Press **Next** to go through them, or Esc to close
  it. It comes back once whenever a later version of the app changes what it
  says, and **Settings → Set up Atlas → Show the intro again** replays it any
  time.

If the HUD window says **"demo · not connected"** with a banner telling you to
run `py -3 jarvis_hud.py`, the desktop app could not reach Atlas: the HUD's
requests go through the desktop app (since 2026-09-25), to the address in
Settings → Connection. Check that Atlas is running (Part 1, step 1.9) and
that address (step 2.5). The HUD checks only when it opens, and closing its
window only hides it, so then quit Jarvis Desktop (tray icon → **Quit
Atlas**) and start it again from the Start menu. (This page
used to say the banner could be ignored because the HUD did not know the
desktop app existed; that stopped being true on 2026-09-25.) The tray and
the Atlas bar tell you the same thing in plainer words.

### 2.4 The hotkeys, which may not work

Seven are registered at startup:

| key | what it does |
|---|---|
| `Alt+Space` | show or hide the Atlas bar |
| `Win+Shift+J` | attach what is on the clipboard |
| `Alt+Shift+S` | attach a screen capture |
| `Alt+Shift+N` | quick note |
| `Alt+Shift+W` | show or hide the widget |
| `Alt+Shift+F` | show or hide the floating face |
| `Alt+Shift+X` | **Stop everything** - Atlas stops talking and stops anything it is doing on the screen or the phone, at once |

**`Alt+Space` is the most contested key on
Windows 11** — PowerToys Run and the Copilot app both claim it, both start at
login, and Atlas starts after them, so Atlas loses.

If a key was refused you get a toast saying so. If the toast fails you get
nothing at all, because release builds have no console.

**The fallback, worth memorising now:** right-click the tray icon → **Settings and help…**
→ **Shortcuts**. Every binding is editable and each shows whether Windows
accepted it.

`Alt+Shift+S/N/W/X/F` clash with the Windows keyboard-layout switch if you have
two or more layouts installed. Stop everything is also in the tray menu, so
it still works if its key was refused.

### 2.5 Point it at the backend

Tray → **Settings and help…** → **Connection**.

- Leave **Atlas's address on this computer** at `http://127.0.0.1:4719`.
- **Letting the app start Atlas for you** is under **More options** (the
  closed box near the end of Settings) → **Starting Atlas for you** →
  **Let Jarvis Desktop start and stop Atlas**. It is off by default and
  that is deliberate: with it on, the app starts Atlas when it opens and
  stops it when it quits. An Atlas you started yourself in PowerShell is
  never taken over and never stopped. Its **Start** button is greyed out
  until this switch is on.
- If you do turn it on, set **Program** to the full path of the real
  `python.exe` — not `python`, which may be the Store shortcut from step 1.1.
  The **Find it for me** button under the box searches this PC for a working
  Python and fills the box in (it saves nothing; check it and press **Save**).
  Or this one line prints it:
  `py -3 -c "import sys; print(sys.executable)"` (typically
  `C:\Users\<you>\AppData\Local\Programs\Python\Python312\python.exe`).
  Set **Arguments** to the full path of `jarvis_hud.py`.
- **Start Jarvis Desktop when Windows starts** (More options → Startup and
  logs) starts the app, not Atlas. Atlas starts with it only when "Let
  Jarvis Desktop start and stop Atlas" is on too.

**Know the trade:** with that switch on, quitting Jarvis Desktop also stops
Atlas, and therefore stops the phone from reaching anything.

**What it does if Atlas crashes.** With that switch on, the desktop app
checks on the Atlas it started every 15 seconds or so. If Atlas has
crashed, or has not answered for about three and a half minutes, the app
restarts it - at most 3 times in 15 minutes. After that it stops trying and
shows one notification saying so; see "When something goes wrong", below,
for what to do then. An Atlas you started yourself in PowerShell is never
watched or restarted.

### 2.6 Set up Windows Hello (a PIN is enough)

Risky approvals - sending an email, restoring a backup, loosening what asks
first - need Windows to confirm it is you, and **on a PC without Windows
Hello they are refused**, with a message saying so. If you do not already
sign in to Windows with a PIN, fingerprint or face: Windows Settings →
**Accounts** → **Sign-in options** → **PIN (Windows Hello)** → Set up. The
desktop app's Settings → **Security** shows whether this PC has it.

---

## Atlas learns from your conversations, and it is on

Worth knowing before you use it rather than after.

About 45 seconds after a conversation goes quiet, Atlas re-reads **what you
typed or said** — never its own replies, never anything a tool returned — and asks the
local model which of it would still be true and useful next month.

**Facts from your own words are saved straight away** ("Learn automatically",
on by default) - never from emails, web pages, documents or files. Every one
is listed under "Saved automatically" in the Memory tab of the Brain window,
with a Forget button. **Health, money, passwords and other people's private
details wait for your yes**, one at a time, in the same tab, unless you turn
on "Also remember sensitive topics automatically" (off by default). Anything
Atlas is not sure came from you waits for your yes too. The Memory tab is
also where you can reword a fact, stop one being recalled, or copy the lot
out as JSON.

It never leaves the machine: the extractor talks to Ollama on loopback and
refuses to run at all if `OLLAMA_URL` points anywhere else.

To turn it off: the switch is in that same Memory tab. To turn it off before
Atlas has ever started, set `JARVIS_EXTRACT=0` — that is a floor the in-app
switch cannot lift.

---

## Notes: Logseq, Joplin and Obsidian

Atlas can file a note you type straight into a notes app on this PC:
`#log` for today's Logseq journal, `#joplin` (or `#jop`) for a new Joplin
note, `#obs` for today's Obsidian daily note. On the phone it is Home →
**More** → **Quick note**. No model is involved: what you typed is what gets written,
and nothing leaves the PC.

**Only the apps that are set up on the PC are shown** — in the quickbar's
help, on the widget, and on the phone. If you type a prefix for one that is
not set up, Atlas says "Obsidian isn't set up on your PC" (or Logseq, or
Joplin) and files nothing. If the desktop or phone cannot ask the PC which
apps are set up, it shows none, and says why.

What "set up" means for each:

- **Logseq**: the graph folder exists — `[notes.logseq] graph_directory` in
  `jarvis-framework.toml` (or the `JARVIS_LOGSEQ_GRAPH` environment variable).
- **Joplin**: Joplin's Web Clipper token (Joplin: Tools → Options → Web
  Clipper) is in an environment variable Atlas can read:
  `JARVIS_JOPLIN_TOKEN`, or else the one named by `[notes.joplin] token_env`
  in `jarvis-framework.toml` (that is `JOPLIN_TOKEN` unless you changed it).
  Filing notes and the notes search both look in the same two places.
  Joplin also has to be open when you file.
- **Obsidian**: the vault folder is set, below.

### Obsidian

Atlas reads and writes your vault as a plain folder of files. It needs no
Obsidian plugin and no API key.

1. **Find your vault folder.** It is the folder that has a hidden
   `.obsidian` folder inside it. In Obsidian: click the vault name at the
   bottom left → **Manage vaults**; the path is shown under each vault's name.
2. **Tell Atlas where it is.** Open your `jarvis-framework.toml` (step 1.6
   says where it is) in Notepad and add, or fill in:
   ```toml
   [notes.obsidian]
   vault_directory = 'C:\Users\you\Documents\MyVault'
   ```
   Use single quotes, so the backslashes are kept as they are. The folder
   must already exist; Atlas never creates a vault.
3. **Let `#obs` save straight away.** In the same file, under
   `[autonomy.tiers]`, add:
   ```toml
   append_obsidian_daily     = "auto"
   ```
   This repository's copy already has that line; yours is left alone, so
   `apply-patches.ps1` prints it as a difference instead. Without it, every
   `#obs` note waits for you to approve it first. Put `"ask"` there if that
   is what you want. (A note Atlas writes **from chat** after it has read
   an email, a web page, a file or other outside text - or after you pasted
   or shared something - always asks first, whatever this line says. That
   is `write_notes_after_outside_text = "ask"`; a file without that line
   asks anyway.)
4. **Turn on Daily notes in Obsidian.** Settings (the gear, bottom left) →
   **Core plugins** → switch on **Daily notes**. Its options (Settings →
   **Daily notes**) decide where today's note is:
   - **New file location**: the folder. Empty means the top of the vault.
   - **Date format**: the file name. Leave it as `YYYY-MM-DD`. Atlas also
     follows `YYYY/MM/YYYY-MM-DD`-style formats that make a folder per year or
     month, and words in square brackets like `[Journal]`. It will **not**
     guess formats with month or day *names* (`MMMM`, `dddd`) or week numbers:
     it refuses and tells you which part it could not follow.
   - **Template**: when Obsidian makes today's note, it uses your template.
     When Atlas makes it (because you filed a note before opening today's
     note), the file holds just your note; the template is not applied.
   If the Periodic Notes community plugin is on and handles daily notes,
   Atlas refuses rather than guess, because that plugin can name the note
   instead.
5. **Restart the backend.** Then open the quickbar: its help should now list
   `#obs`. Type `#obs call the plumber` and press Enter; it should say
   "Filed in Obsidian, 2026-09-24.md" (with today's date). The note is added
   at the **end** of today's note, after a blank line; nothing already in the
   file is changed.

**Searching the vault.** When a vault is set, Atlas's notes search (the
`notes_search` tool, which is off until you add it to `[tools].enabled`,
step 1.6) reads the vault's `.md` files directly. It skips the `.obsidian`
and `.trash` folders, and anything linked from outside the vault, and it
stops after 5,000 files or 5 seconds so a big vault cannot hold up an
answer. What it finds goes only to the local model on this PC. If you also
use Joplin for search, the vault wins; set the environment variable
`JARVIS_NOTES_BACKEND=joplin` to search Joplin instead.

### Your vault on your phone, with Syncthing

Atlas does nothing with Syncthing; this is only how to get the same vault
onto your phone. Syncthing copies a folder between your own devices,
directly, with no account.

**On the PC (Windows):**

1. Download the Windows zip from Syncthing's releases page
   (`https://github.com/syncthing/syncthing/releases/latest`, the file named
   `syncthing-windows-amd64-v….zip`), unzip it, and double-click `syncthing.exe`. The
   first time, it opens its control page in your browser at
   `http://127.0.0.1:8384`; that page is where Syncthing is controlled. It
   syncs only while it is running; Syncthing's own documentation
   ("Starting Syncthing Automatically") shows how to start it with Windows.
2. Click **Add Folder**. For **Folder Path**, give your vault folder (the one
   from step 1 above). Give it a label such as `Obsidian`. Save.
3. Click **Actions** (top right) → **Show ID**. Leave that showing; the
   phone needs it.

**On the phone (Android):**

4. Install **Syncthing-Fork** (from F-Droid, or its GitHub releases page:
   `https://github.com/researchxxl/syncthing-android/releases`). The original
   Syncthing Android app is discontinued; Syncthing-Fork is the maintained one.
5. Open it, allow what it asks for (it needs file access to write the vault).
6. **Devices** tab → **+** → scan the QR code the PC is showing (or type the
   ID). Save.
7. On the PC, a message appears asking to add the phone. Click **Add
   Device**, and on the **Sharing** tab tick the `Obsidian` folder. Save.
8. On the phone, accept the `Obsidian` folder when it is offered, and choose
   where it goes (for example a new folder `Obsidian` in the phone's storage).
9. Install Obsidian on the phone, choose **Open folder as vault**, and pick
   that folder.

Two things worth knowing:

- If you edit today's note on the phone at the same moment Atlas adds to it
  on the PC, Syncthing keeps both, and names one of them
  `...sync-conflict-....md`. Nothing is lost, but you merge them by hand.
- Syncthing encrypts everything between your devices. By default, when the
  two cannot reach each other directly, it may pass that encrypted traffic
  through a public relay server. To keep it on your own network only: in
  the PC's Syncthing page, **Actions → Settings → Connections**, untick
  **Enable Relaying** and **Global Discovery** (and do the same on the
  phone). The two then only find each other on the same network, or over
  Tailscale if you type the other's Tailscale address into the device.

---

## Part 3 — The phone

**Read this part before you start it.**

### 3.1 What works

A private network between your own devices: **Tailscale** (both devices on the
same tailnet, with MagicDNS on) or **NordVPN Meshnet** (both devices on your
Meshnet). The owner's setup uses Meshnet, with names like
`my-pc.nord`. A private mesh between two devices you own is not a
public tunnel; nothing is exposed to the internet.

**You need one even at home, on the same Wi-Fi.** The phone app can only
reach the PC by its Tailscale name (ending in `.ts.net`) or its Meshnet name
(ending in `.nord`): Android lets this app use plain `http://` only to those
names (`jarvis-client/app/src/main/res/xml/network_security_config.xml`),
so a home-network address such as `192.168.1.20`, a name ending in
`.local`, or the PC's `100.x` number does not work from the phone, even
though it is on your own network. The phone says so as soon as you pair,
in one sentence, and tells you to type the name instead - the Tailscale or
NordVPN app shows it. (Atlas on the PC does not listen on your home Wi-Fi
anyway, only on its Tailscale or Meshnet address; `docs/ARCHITECTURE.md`
section 2, "Which addresses the phone can use", has the reasons.)

**Tailscale, step by step** (Meshnet works the same way, in the NordVPN app):

1. **On the PC**, one line in PowerShell, then open **Tailscale** from the
   Start menu and sign in (a Google, Microsoft or GitHub account; the free
   plan is enough):

   ```powershell
   winget install --id Tailscale.Tailscale -e
   ```

2. **On the phone**, install **Tailscale** from the Play Store, open it,
   sign in with the **same** account, and switch it on.
3. In a browser, open Tailscale's admin page, **DNS**
   (`https://login.tailscale.com/admin/dns`), and check **MagicDNS** is on -
   that is what gives the PC a name.
4. **The PC's name** is in the admin page's **Machines** list. It ends in
   `.ts.net`, for example `desktop.tail1234.ts.net`. That name, followed by
   `:4719`, is what the phone's Pairing screen asks for (step 3.3).
5. Then step 3.2 below: the PC side, which lets the phone in.

Both devices must be signed in and switched on in Tailscale whenever the
phone talks to Atlas - at home too.

**If Tailscale is off or logged out on the PC**, Atlas still starts and works
on the PC itself. It keeps trying the phone's address and starts answering the
phone once Tailscale is back, with no restart. To see where things stand, ask
Atlas *"is Tailscale on?"* or *"what is my PC's Tailscale address?"*. The
**Pair a phone** page also says so when Tailscale is logged out or off.

**Switching from NordVPN Meshnet to Tailscale**: the PC listens for the phone on
one address only, so put the PC's Tailscale `100.` address in **Let my phone
reach this** (in place of the Meshnet one), restart Atlas, and pair the phone
again with the `.ts.net` name. An Android phone runs one VPN at a time, so
switch NordVPN off on the phone while it uses Tailscale.

### 3.2 Reaching a supervised backend from the phone

**Fixed 2026-09-16.** The desktop app used to never tell a backend it started
to listen anywhere but loopback — it passed three environment variables to a
supervised backend and the bind address was not one of them, so that backend
was unreachable from the phone no matter what you did on the phone's side.

It is now a setting: **Settings → Connection → "Let my phone reach this
(Tailscale or NordVPN Meshnet)."** Type this machine's own address on that
network there (it looks like `100.x.x.x`; the Tailscale or NordVPN app shows
it) and save. The desktop sets
`JARVIS_HUD_BIND` on the supervised backend from that value every time it
starts it. Leave the field blank — the default — and nothing changes: the
backend stays loopback-only.

**Keep the desktop's own Base URL at `http://127.0.0.1:4719` either way.** The
backend used to have one socket, so a bind address *moved* it off loopback and
the desktop lost it the moment the phone could reach it. `loopback-too.patch`
makes it listen on `127.0.0.1` as well. Do not point the desktop at the
mesh address instead: its HUD window is only allowed to talk to `127.0.0.1`
and `localhost`, and every request it makes to anything else is refused.

**On the phone, type the computer's NAME, not that number.** The desktop box
takes the `100.x` address; the phone takes the name, followed by `:4719` — the
Tailscale name ending in `.ts.net`, or the Meshnet name ending in `.nord`
(for example `my-pc.nord:4719`).

That field only takes an address that starts with `100.64` up to `100.127`
(the range Tailscale and NordVPN Meshnet hand out), `127.0.0.1` or
`localhost`. It refuses `0.0.0.0` — "every network interface", which
includes the café Wi-Fi — in every spelling, including the short ones such as
`0` and `0x0` that Windows reads the same way (an older version only caught
the exact text `0.0.0.0`). It also refuses a home-network address such as
`192.168.x.x`, because that would open Atlas to everything on your Wi-Fi,
and a name such as `mypc.nord`, because it cannot tell what a name points
at. A value an older version saved that is refused now is not passed to the
backend at all; Settings says so in red.

With `bind-wildcard.patch` the backend refuses too: started with
`JARVIS_HUD_BIND` (or `bind_address`) set to any spelling of "every
interface", it prints why and stops instead of listening. Type the specific
Tailscale address, never the wildcard — that is what keeps the port
unreachable from the café Wi-Fi. (The Windows Firewall still asks about
`python.exe` the first time; see the firewall step.)

**It does NOT keep Windows Firewall out of the picture.** This page used to
say it did, and that was wrong. The first time the backend listens on the
`100.x` address, Windows asks whether to let Python through the firewall.
The Tailscale and Meshnet network adapters are often classed as **Public**
networks, and the prompt's default is Private only - so the phone can be
blocked while everything looks right. One line, in PowerShell **opened as
administrator** (right-click PowerShell → Run as administrator), lets in the
backend's port from private-mesh addresses only and nothing else:

```powershell
New-NetFirewallRule -DisplayName "Atlas backend (private mesh only)" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 4719 -RemoteAddress 100.64.0.0/10 -Profile Any
```

`100.64.0.0/10` is the private address range Tailscale uses for devices on
your tailnet (all of them start `100.`); NordVPN Meshnet addresses are in it
too. If you answered **Cancel** or **Don't allow** to Windows' prompt, it
made a rule that *blocks* Python, and a block beats any allow. This line
lists Python's rules, so you can see one (it changes nothing):

```powershell
Get-NetFirewallRule -Direction Inbound | Where-Object { $_.DisplayName -like '*python*' } | Format-Table DisplayName, Action, Profile, Enabled
```

A row with `Block` in it is the one; delete it in **Windows Defender Firewall
with Advanced Security → Inbound Rules** (search the Start menu for
"firewall").

If you start the backend yourself rather than letting the desktop supervise
it, the desktop's setting does not apply — set the environment variables by
hand instead. One line (put in your own `100.x` address, and change the path
if your backend folder is elsewhere):

```powershell
cd "$env:USERPROFILE\Documents\Claude\Open jarvis files\Desktop program"; $env:JARVIS_HUD_BIND = "<your 100.x address>"; $env:HF_HUB_DISABLE_TELEMETRY = "1"; $env:DO_NOT_TRACK = "1"; $env:ANONYMIZED_TELEMETRY = "False"; py -3 jarvis_hud.py
```

**Do not set `HUD_TOKEN` here.** This page used to tell you to invent one,
and that was wrong: a `HUD_TOKEN` you set wins over the token saved in
Credential Manager, and the desktop app and the phone only know the saved
one - so both would be locked out. Leave it unset and the backend uses the
saved token.

`JARVIS_HUD_ORIGINS` used to be in that line too, for the desktop's HUD
window. It is not needed any more (2026-09-25): the HUD's requests are now
made by the desktop app itself, not by the window's page, so the server
never sees the window's origin. If you still set it, it does no harm.

The server refuses to start on a non-loopback bind with no token, which is
correct. Its refusal message tells you to edit `bind_address` in
`jarvis-framework.toml`.

**That advice used to be wrong and is now right.** This page said "ignore that,
the module that reads that file does not exist" — true at the time, because
`jarvis_framework.py` was one of the ten missing modules, so
`[security].bind_address` was a setting nothing read. It was rebuilt on
2026-09-16 and the setting works: with `bind_address = "100.64.1.5"` in the
TOML, `jarvis_hud._bind_address()` returns `100.64.1.5`. Verified, not assumed.

`JARVIS_HUD_BIND` still wins over the file, so the command above is still the
quickest way to do it once. Use the TOML if you want it to persist.

**The token is now made for you.** On first run the backend makes a random one
and saves it in **Windows Credential Manager** (as `Jarvis Backend/pairing
token` - never a plain file, per CLAUDE.md rule 3), and the desktop app reads
it from there, so neither end needs configuring. To get it for the phone, open
the desktop app's **Settings → Connection → Show the token for my phone** and
type what it shows into the phone's Token box (it hides itself again after a
minute). Without the desktop app, this one line in PowerShell prints it (change
the path if your backend folder is elsewhere):
`cd "$env:USERPROFILE\Documents\Claude\Open jarvis files\Desktop program"; py -3 jarvis_token_store.py show`

If an older backend left the token in the plain file
`%USERPROFILE%\.openjarvis\token`, the first start after `apply-patches.ps1`
moves it into Credential Manager, checks it arrived, and deletes the file - so
the phone stays paired. The banner says `moved out of the plain-text file`.

Setting `HUD_TOKEN` yourself still wins over the saved token, and nothing new
is made in that case (an old token file is still moved into Credential
Manager, as above). Only do it if you want to choose the token yourself -
and then type that same token into the desktop app (**Settings →
Connection**) and into the phone, or neither can connect. To get a new token (which is also how
you unpair a device you no longer have), run
`py -3 jarvis_token_store.py forget` in the backend folder and start Atlas
again; every device then has to pair again.

**`forget` does not unpair anything while another token is in use.** It
only deletes the token kept in Credential Manager. Two other tokens win over
that one, and `forget` cannot touch either:

- **A token typed into the desktop app's Settings.** When the desktop app
  starts Atlas, it hands that token over, and Atlas uses it. Clear it
  first: desktop app, **Settings → Connection → Clear token**. Then run
  `forget`.
- **`HUD_TOKEN` set in your environment.** Remove it first with this one
  line in PowerShell, then open a new PowerShell window before running
  `forget`:
  `[Environment]::SetEnvironmentVariable('HUD_TOKEN', $null, 'User')`

`forget` reminds you of both when it runs (the `HUD_TOKEN` one only when
it is set in the window you run it in).

If the banner says `NOT SAVED`, Credential Manager refused the token: Atlas
uses it for that run only and writes nothing to disk, so the phone would need
pairing again after every restart. The lines under it give the Windows error.
Setting `HUD_TOKEN` yourself avoids it (with the same catch as above: type it
into both apps too).

### 3.3 Pair

1. **Get the APK.** Open the
   [`client-latest` release](https://github.com/darknight11ish/Epic-Jarvis/releases/tag/client-latest).
   The file is named `jarvis-client-<commit>.apk` (for example
   `jarvis-client-497563d.apk`); the top of the release notes says which
   branch and commit it was built from.
2. **Install it**, one of two ways:
   - **On the phone:** open that page in the phone's browser and tap the
     `.apk`. The first time, Android asks to allow installing apps from that
     browser (Settings → Apps → *your browser* → **Install unknown apps** →
     Allow). Then tap Install.
   - **From the PC, over USB:** turn on USB debugging on the phone (Settings
     → About phone → tap **Build number** seven times; then Settings →
     System → Developer options → **USB debugging**), plug it in, accept the
     prompt on the phone, and from the folder the APK is in:
     `adb install -r jarvis-client-<commit>.apk`. (`adb` comes with Google's
     "SDK Platform Tools", one line: `winget install --id Google.PlatformTools -e`.)

   **Android developer verification (2027).** Google is changing how
   Android installs apps from outside the Play Store. From 2027, on phones
   with Google's apps and Google's certification (most phones sold with
   Google Play), installing an app from a developer Google has not verified
   **by tapping the file** will need a one-time "advanced" flow with a
   24-hour wait. **Installing with `adb` from the PC (the second way above)
   stays allowed.** Atlas is not verified - it is sideloaded, never on Play
   (rule 5) - so on such a phone use `adb`, or do the 24-hour flow once. This
   comes from a search summary of Google's announcement (developer.android.com,
   "developer verification", and press coverage), not from trying it on a
   phone; the exact screens are not known yet. GrapheneOS is not a
   Google-certified system, so it is **likely** unaffected - not checked
   (`docs/GRAPHENEOS.md`).

   If it says `INSTALL_FAILED_UPDATE_INCOMPATIBLE`, the copy already on the
   phone was signed with the old key; [`keystore/README.md`](../keystore/README.md)
   has the three steps (uninstall once, install, pair again).

   If it says `INSTALL_FAILED_VERSION_DOWNGRADE`, the APK you are installing
   is numbered *lower* than the copy already on the phone - an older release
   file, or a build made on a PC. Install the newest
   `jarvis-client-<commit>.apk` from
   [`client-latest`](https://github.com/darknight11ish/Epic-Jarvis/releases/tag/client-latest)
   instead. Since 2026-10-12 a published release is numbered above anything
   built anywhere else on purpose (`VERSION_CODE_BASE` in
   `jarvis-client/app/build.gradle.kts`, and why it exists), so this message
   means the file is old, not that the release is broken. **Do not uninstall
   to get past it**: that is the message's whole cost - an uninstall wipes
   the app's data and the pairing token with it.
3. **Easiest way - the QR code.** On the PC, open the desktop app's
   **Settings → Devices → Pair a phone**. A QR code and an 8-character code
   appear. On the phone, open the app and tap **Scan the code on your PC**
   (or **Type the code instead**), check the PC name it shows, and tap
   **Connect**. A card then appears on the PC showing four words; if the
   phone shows the same four, approve it (it asks for Windows Hello - a PIN is
   enough). No token to copy.
4. **The older way - address and token.** Open the phone app → Pairing →
   "Use the old shared key instead" → host `yourpc.tailnet.ts.net:4719`
   (Tailscale) or `yourpc.nord:4719` (Meshnet, e.g. `my-pc.nord:4719`), then the
   token: on the PC, the desktop app's **Settings → Connection → Show the
   token for my phone** (or `py -3 jarvis_token_store.py show` in the
   backend folder). Connect.

#### Before you pair: the private network comes first

This is not a GrapheneOS step — it is true of every phone — but it is worth doing in this order,
because getting it wrong does not look like a network problem. **Atlas has no transport of its
own:** the phone reaches the PC only over Tailscale or NordVPN Meshnet (sections 3.1 and 3.2). So
install the app, then **install and sign in to Tailscale or Meshnet and only then pair**. With no
mesh running, the app does not say "the network is off" — it says **"Your PC isn't answering."**,
which reads as an Atlas fault and sends you looking at the PC.

#### On GrapheneOS, three extra taps first

GrapheneOS is a more locked-down Android built by a different team from
Google's. The app is built for exactly that — it needs none of Google's
services — so the steps above do not change. But three of them behave
differently, and all three are easy to misread as "the app is broken".

1. **Unlock the phone before you plug in the USB cable.** GrapheneOS's USB-C
   port defaults to *charging only while the phone is locked*, so on a locked
   phone the `adb install` line above does nothing at all and can look like it
   has hung. Unlock first, then plug in and run it. It can also drop out again
   if the screen locks mid-install.

2. **"Allow restricted settings" — needed only for reading phone
   notifications.** Since Android 13, an app that was **not** installed from
   the Play Store (so: every `adb install`) cannot be given **Notification
   access** until the owner allows it by hand. The reading-notifications
   feature is off by default and will not switch on until this is done:
   - Settings → Apps → **Atlas** → the **three-dot menu** (top right) →
     **Allow restricted settings**;
   - then Settings → Apps → Special app access → **Notification access** →
     enable **Atlas**;
   - then turn the feature on inside Atlas's own settings.

   Nothing else in the app needs this step.

3. **Wait a second before tapping "Allow".** On GrapheneOS the allow button on
   a permission prompt — and on the "allow USB debugging?" prompt — is
   deliberately dead for one second after the dialog appears, so a tap that
   lands during a sneak attack cannot grant anything. **A fast tap simply does
   nothing**, which looks exactly like a tap that was ignored. Pause, then tap;
   if it did not take, tap again.

**One more thing worth knowing before you chase a phantom fault:** GrapheneOS
adds its own per-app **Network** on/off toggle. If that is ever switched off,
the app does not see a permission error — it sees *"the network is down"* and
reports **"Your PC isn't answering."** Check that toggle before suspecting the
PC or the mesh.

The full evaluation, and what is expected but not yet proven on a real
GrapheneOS phone, is in
[`GRAPHENEOS-PIXEL9-EVAL-2026-10-12.md`](GRAPHENEOS-PIXEL9-EVAL-2026-10-12.md).

### 3.5 An iPad, or any computer without the app

The browser shows Atlas's main screen, served by your PC. NordVPN Meshnet (or
Tailscale) has to be on at both ends.

**The easy way: scan.** On the PC, Settings, Devices, **Sign in a browser**.
Point the iPad's camera at the code and tap the link, check both screens show
the same four words, and approve the card on the PC
(`DESIGN-BROWSER-SIGN-IN.md`). For a Home Screen icon: open
`http://<your PC's name>.nord:4719/sign-in` in Safari, Share, **Add to Home
Screen**, open the icon and type the code shown under the QR code.

**Or with a key:**

1. **On the PC**, Settings, Devices, **Make a key**, choose **tablet**. The key
   is shown once.
2. **On the iPad**, open `http://<your PC's name>.nord:4719/` (or its
   `100.x.y.z` address) in Safari. To have it as an icon: Share, **Add to Home
   Screen**, then open that icon and sign in there.
3. Paste the key and press **Sign in**. Get it across without putting it in a
   chat, a note or an email.

**To talk to it**, the browser needs the https address:

1. On the PC, in the backend folder, one line:
   `py -3 jarvis_browser.py --make-certificate yourpc.nord 100.x.y.z`
   (your own PC's mesh name and address, both shown in the NordVPN app).
2. Restart Atlas. If Windows asks about port 4720, allow it on private networks.
3. On the iPad, open `http://yourpc.nord:4719/atlas-certificate.crt` and allow
   the download. Then Settings, General, **VPN & Device Management**, install
   the profile. Then Settings, General, About, **Certificate Trust Settings**,
   turn it on.
4. Open `https://yourpc.nord:4720/`, sign in, tap the microphone, talk, tap it
   again. Your PC writes the words into the box; check them and press send.

Your voice is checked against the voice print you saved for the PC, so train
that first. An iPad's microphone has not been tried against it.

The certificate lasts 800 days and can only vouch for the names and addresses
you typed; the key that signs certificates is thrown away as soon as it is
made. `py -3 jarvis_browser.py --remove-certificate` turns https off.

**What a browser cannot do:** approve a risky action (use the phone or the PC),
open the desktop's Settings, or hear "Hey Atlas". None of this has been tried
on a real iPad yet.

### 3.4 When it fails

The phone says one of these (the desktop app uses the same words):

- *"Your PC isn't answering."* Nothing answered at all. The PC may be asleep
  or switched off (step 1.10), or Tailscale or Meshnet may be off at one end.
  Windows Firewall blocking the port looks the same (step 3.2, the firewall
  line).
- *"Atlas isn't running on your PC."* The PC answered, but nothing was
  listening for the phone. Either Atlas is not started - start it (step
  1.8, or the desktop app's Settings → More options → Starting Atlas for
  you → Start) - or **it is running but listens on this PC only**
  (`127.0.0.1`, no bind address), which looks exactly the same from the
  phone. If Atlas is running on the PC, check the bind next (step 3.2).
- *"This device can't find your PC by its name."* The name is wrong, or
  Tailscale or Meshnet is off on the phone.
- *"Tailscale (or Meshnet) is off on this phone"*, under the link on Home
  and on Checks: the phone has no VPN running at all, and both Tailscale
  and Meshnet run as one. Switch it on in the Tailscale or NordVPN app; the
  phone reconnects by itself as soon as the network changes.

On the PC, `selftest.py --preflight` (step 1.11) checks the PC's half in
one go - the phone address, Tailscale or Meshnet on the PC, Atlas
listening for the phone, and the firewall rule - under "Can your phone
reach Atlas?".
- *"Your PC didn't accept this app's pairing key."* The key is wrong - or the
  **server has no key at all**: when its banner says `token NONE`, the
  server accepts only callers on the PC itself, so the phone is refused as
  if the key were wrong. (Normally the backend makes and saves a key for
  itself; `NONE` almost always means `jarvis_token_store.py` is missing -
  see step 1.9. The lines under it say why.)

Every message has a **Details** line under it for a bug report, with keys
and passwords taken out. It can be selected and copied by hand.

---

## Backups

Settings → **Backups** writes one locked file - your memory, chat history,
settings and notes, encrypted - into a folder you pick (a NordLocker,
OneDrive or other synced folder is fine: the file stays locked either way).
Choosing the folder asks once with an approval card; after that, **Back up
now** needs no card. Atlas keeps the newest 5 backups there and deletes
older ones. It does not back up on a timer: a backup is made only when you
press the button.

Three things to know before you rely on it:

- **Every backup gets its own recovery code**, shown once, right after it
  is made. Write it down with the date of that backup. A code opens only
  the backup it was made with.
- **A lost code means a useless backup.** Atlas never keeps a copy of the
  code and has no way round it.
- Keys and passwords (the pairing token, web search keys, the email
  password, the calendar link, the Home Assistant token) are **not** in a
  backup; after a restore on a new PC, enter them again. And "Erase the
  words" cannot reach into a backup made before the erase: those words stay
  in it until it is one of the older ones deleted.

Restoring is a card plus Windows Hello, on the PC only. Atlas backs up
what it has now first, with a fresh code of its own (shown once, like the
others), so a restore can be undone.

---

## Updating everything

When this repository changes (the apps say "run apply-patches.ps1" when
your PC's Atlas is too old for something), update all three parts.

**Or update both halves in one command.** From the folder you downloaded this
into. It stops Atlas, patches the backend, updates the desktop app, starts
Atlas again and runs the live check:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\update-jarvis.ps1
```

It is safe to run again, keeps a log of its own output in `_jarvis-logs` inside
your backend folder, stops and says plainly what it did and did not change when
something is wrong, and prints the whole plan first with `-Print` ("show me the
plan and change nothing": no file, no app, nothing installed - it does read the
release page once, a few hundred bytes, so the plan can say which route it would
take). It is steps 1, 2 and 4 below, in the one order that works - do those by
hand instead when it stops and says why. The phone is still step 3.

**What it checks before touching the backend.** When your PC's Atlas is
deploy-managed (`DEPLOY-MANIFEST` beside `VERSION`), the backend half is
updated by `tools\update_backend.py`. Before it checks out or runs any code,
that tool verifies the published release's `source_signature`: the same
minisign signature, against the same public key the desktop app carries, over
the release's version and full commit. The desktop app's own Settings ->
Updates and the phone's update do the same check. If the release page's commit
or version was changed without re-signing, the signature is missing, malformed
or made with another key, the release page cannot be read, it names no commit,
or the signed commit is not in this checkout, the update stops and says so;
nothing is deployed from `origin/main` or from the folder by hand. A developer
who means to deploy a commit they chose can run `py -3 tools\update_backend.py
--repo <repo> --backend <backend> --ref <commit>`: that is the documented
developer path, not the release-managed update. A **patch-only** install (no
`DEPLOY-MANIFEST`) is not this route: it still pulls the newest code and runs
the patch stack, and is not covered by the release's source signature.

**You do not have to close Atlas first.** The command waits up to 90 seconds for
you to close it (it says what to click), or closes it for you if you add `-Force`
- which cuts off whatever Atlas was doing at that moment. It starts Atlas
again when it is done, and it leaves your phone paired and your Settings switches
as you set them.

1. **The backend.** Stop Atlas (close its PowerShell window, or quit the
   desktop app if it starts Atlas for you). Then one line in PowerShell -
   it gets the newest copy of this repository and runs the patch script
   again, which keeps your settings file and backs up everything it
   replaces; its log lands in `_jarvis-logs` inside your backend folder:

   ```powershell
   cd "$env:USERPROFILE\Epic-Jarvis"; git pull; powershell -ExecutionPolicy Bypass -File .\scripts\apply-patches.ps1 -BackendPath "$env:USERPROFILE\Documents\Claude\Open jarvis files\Desktop program"
   ```

   Then start Atlas again (step 1.9).
2. **The desktop app.** It is the app's own button: **Settings → Updates →
   Check now**, then **Install**. `scripts\update-jarvis.ps1` (above) does the
   same job from one command line, and checks the installer's signature before
   it runs it. Your settings and your pairing stay either way.
3. **The phone app.** Download the newest `.apk` from the `client-latest`
   release and install it over the old one (step 3.3, 1-2). It stays
   paired: an update signed with the same key keeps the app's data.
4. **Check** with the live check (step 1.11).

**Not the same thing:** Settings → **Check for tool updates** looks up
whether the Python packages and other building blocks Atlas is made from
have newer versions out, and shows a command for each. It never installs
anything, and the first press asks once with an approval card (it reaches
the internet). You do not need it to update Atlas: the steps above are the
update. A command it shows is a version nobody has tested with Atlas yet,
so leave those alone unless you know why you want one.

---

## The update signing key (whoever publishes the installer)

**You do not need this section to install Atlas.** The key exists, the
installer is published, and step 2.1 installs it. This section is for the
person who has to make a key, or replace one that was lost - and for anyone
who wants to know why a downloaded installer can be trusted.

Every push to `main` that changes the desktop app publishes a signed installer
to the rolling `desktop-latest` release, and the app in this repository carries
the matching
public key (`jarvis-desktop\src-tauri\tauri.conf.json`, `plugins.updater` →
`pubkey`), so **Settings → Updates** works out of the box. Until 2026-10-27
this section was the ten-minute job that made that true; it is now a record of
how, plus the steps for replacing the key.

**What it checks before running it.** `scripts\update-jarvis.ps1` downloads the
installer over HTTPS from this project's own release page and then verifies its
minisign signature against the app's own update public key (through
`scripts\verify_minisign.py` and Python's `cryptography` package) before it
runs the file. Only a verified download is installed: a missing verifier, a
missing key, or a signature that does not verify means nothing is run, and the
script builds the app from this folder instead. The app's own
**Settings → Updates** button checks the same signature; add `-FromSource` to
build from this folder if you would rather nothing was downloaded at all.

**What it checks before using the release's code.** That installer signature
only proves the app download. The backend half is patched from the release's
commit, so that commit is signed too: `latest.json` carries `source_signature`,
a minisign signature over `atlas-source-v1`, the release's version and its full
commit. The desktop app, the phone's update and the manual
`scripts\update-jarvis.ps1` (through `tools\update_backend.py`, for a
deploy-managed backend) all verify it against the same pinned public key
(`plugins.updater.pubkey`) before moving the program folder or checking out any
code. A manifest that names a different commit with an old signature, or whose
signature is missing, malformed or made with another key, is refused: nothing
runs from it, and the update stops instead of falling back to another commit.
A patch-only manual install still takes the patch-stack route and is not
covered by this source signature.

**What a signing key is, in one line.** Two files made together: the
**private** key stamps each installer (kept secret, on your PC and in
GitHub's secrets), and the **public** key goes inside the app so it can
refuse any installer that does not match. The public key is safe to share;
the private one is the whole security of the update, so it follows the same
rule as every other key in this project (rule 3) and **never goes in this
repository**.

**Do not do half of this.** Half-done is worse than not started: an app with
a public key but a build nobody signed cannot check anything, and a release
page with an installer but no signature is a download the app must refuse.
So the order below is the order that works, and nothing publishes until both
halves exist. **The repository has both halves today** - the public key is in
`tauri.conf.json` and the release is signed - so the order below is what to
follow only when you are replacing a key, and it starts from the key you no
longer have.

### 1. Make the key

One line, in PowerShell. It needs Node, which step 2.1 already installed
(the command downloads the Tauri tool itself, so it works before you have
ever built the app):

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.tauri" | Out-Null; npx --yes @tauri-apps/cli@2 signer generate -w "$env:USERPROFILE\.tauri\jarvis-desktop.key"
```

The plain command is `tauri signer generate`; the line above is only that,
wrapped so it writes to a known place without a prompt.

- **It asks twice for a password.** Type one and write it down somewhere
  safe (a password manager). It is asked for every time the installer is
  signed, so step 3 needs it too.
  - **Choose a password.** If you press Enter twice and leave it blank, the
    key has no password and the key file alone signs anything - so anyone who
    ever copies that one file could publish an update your app would accept.
    The password is the only thing that stops that.
- It writes **two** files into `C:\Users\<you>\.tauri\`:
  - `jarvis-desktop.key` - the **private** key. Secret. Never send it to
    anyone, never paste it into a chat, never commit it.
  - `jarvis-desktop.key.pub` - the **public** key. It goes in the app.

**Back both up now** - the two files and the password. If you lose the
private key or its password, GitHub can no longer sign a build that your
installed copy will accept, and getting updates working again means
installing one build by hand (step 5, all over again).

### 2. Put the public key in the app

This copies the public key to your clipboard:

```powershell
(Get-Content "$env:USERPROFILE\.tauri\jarvis-desktop.key.pub" -Raw).Trim() | Set-Clipboard; Write-Host "The PUBLIC key is on your clipboard."
```

Open `jarvis-desktop\src-tauri\tauri.conf.json` and find `"pubkey"` under
`plugins.updater`. **It is already filled in**, with one very long string
starting `dW50cnVzdGVkIGNvbW1lbnQ6` - that is the key the published installer
is signed with today. Paste yours between those two quotes **only** if you
made a new key in step 1: an app carrying one public key refuses every
installer signed with another, so the two halves must always be replaced
together.

**What an empty value means, and why it is not the state of this repository.**
With no key, the app is built unable to verify an update and `update.rs`
deliberately reports "this build cannot update itself" instead of offering a
Check button that could only fail. That is the honest "no" a fork with no key
of its own starts from - a working answer, not a placeholder somebody forgot -
and it is never filled in by a script.

**`createUpdaterArtifacts` stays `false` in this file. Do not change it.** It
is off so that a build on your own PC works with no key at all, exactly as
building it yourself needs (Appendix A). The build that runs on GitHub turns
it on **by itself,
only in the run where a key is present**, using a small extra settings file
it writes for that one build. That is the same "off unless it can really
sign" rule as above, done where it cannot be forgotten. (A test in
`jarvis-desktop\tests\updates.mjs` fails if this line is ever committed as
`true`, on purpose: a `true` here would make your own local builds fail
looking for a key that is not in the repository.)

Commit and push that one-line change (or ask for it to be put in for you -
it is the public key, so it is safe to send).

### 3. Give GitHub the private key, and the password

This copies the private key to your clipboard:

```powershell
(Get-Content "$env:USERPROFILE\.tauri\jarvis-desktop.key" -Raw).Trim() | Set-Clipboard; Write-Host "The PRIVATE key is on your clipboard. Paste it into GitHub now, then copy something else."
```

Then, on github.com:

1. Open `darknight11ish/Epic-Jarvis` and click **Settings** (the tab at the
   top of the repository, not your account).
2. In the left column: **Secrets and variables** → **Actions**.
3. **New repository secret**. Name: `TAURI_SIGNING_PRIVATE_KEY`. Secret:
   paste. **Add secret**.
4. **New repository secret** again. Name:
   `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`. Secret: the password from step 1.
   **Add secret**.

**Put these two in the `signing` environment, not in repository secrets**
(Settings → Environments → `signing` → limit it to the `main` branch → add the
secrets there). Repository secrets work too, but every branch can read them.

Nobody can read a secret back after saving it - not even you; GitHub hands
it to the build machine only while it builds.

These two names are not a choice: `TAURI_SIGNING_PRIVATE_KEY` is the name the
Tauri build reads and the name this repository's workflow looks for. Under
any other name the build finds no key, signs nothing, and publishes nothing -
after twenty minutes of building.

**Both secrets, or neither is any use.** GitHub shows a secret's name and
never its value, so if you are unsure whether the password one saved, the
run in step 4 is what tells you: a build with the private key but the wrong
password fails at "Build the installer" instead of publishing something
unsigned.

### 4. Let it build and publish

Push the step-2 change, or press the button: repository **Actions** tab →
**Desktop release** in the left column → **Run workflow** → **Run workflow**
(choose the branch). It takes 15-25 minutes.

**Pushing only starts it by itself on `main`** (and on the one working branch
the workflow names). A push on any other branch builds nothing at all - that
is deliberate, not broken: whichever branch could publish is a branch that can
replace your own download. **Run workflow works from any branch**, so that is
the way to try it from wherever you are now.

Read the run's own summary line before anything else - it says in one plain
sentence what happened:

| the summary says | what it means |
|---|---|
| `Signed, and published to the 'desktop-latest' release as version 0.2.<n>` | worked; the installer and its signature are on the release you download from |
| `The TAURI_SIGNING_PRIVATE_KEY secret is not set...` | step 3 did not save, or you are on a branch that does not publish |
| `The signing secret is set, but tauri.conf.json has no public key...` | step 2 did not get committed, or is not on this branch |
| `Signed, but <branch> is neither main nor the owner's working branch, so it is not published` | everything works; this branch is just not a publishing one. Take the installer from the run itself (the **Artifacts** box at the bottom of the run's page) |

**If it failed at "Publish" with a 403:** repository **Settings** →
**Actions** → **General** → **Workflow permissions** → **Read and write
permissions** → **Save**, then run it again.

**What should be on the release afterwards:** the installer
(`jarvis-desktop_0.2.<n>_x64-setup.exe`), a small `latest.json` next to it
(the file the app reads), and - the proof that signing happened - an
`.exe.sig` file beside the installer. A release with the installer but no
`.sig` is not a signed release, whatever the summary said; do not install
from it.

### 5. Install that build once, by hand

The copy on your PC carries the **old** public key, so it will refuse
anything signed with the new one - and the new build is the one that can
accept it. This is the one step that cannot be done through the app.

Open the repository's **Releases** (right-hand column on the main page) →
**Jarvis Desktop - latest** → download
`jarvis-desktop_0.2.<n>_x64-setup.exe` → run it. SmartScreen will complain
exactly as in step 2.2 (**More info** → **Run anyway**); that is unchanged
and is not a sign anything is wrong, because signing here means the *update*
is verified by the app, not that Windows trusts the publisher.

Your settings and your pairing stay: the installer runs over the old one.

### 6. Check it, then stop thinking about it

Open the new app: tray icon → **Settings and help…** → **Updates**. It should
now offer **Check now** instead of saying "Not set up yet". Press it. If it
answers "the newest published", you are done - the whole path works, and
**every future build on `main` publishes itself** from then on.

Installing stays a button a person presses. Nothing installs on its own; that
is a rule, not an unfinished setting.

---

## If you lose your phone

Whoever has it unlocked can use Atlas. On the PC, in this order:

1. **Cut it off.** Atlas desktop app, **Settings → Devices → Cut off a lost
   phone**. Every paired phone is removed at once, and the old shared key stops
   working from other devices. Laptops and tablets stay paired: press
   **Remove** on the row of a lost one, or of any browser that was signed in on
   the lost phone.
2. **Take it off your private network**: Tailscale's admin page, **Machines** →
   the phone → **Remove** (or remove it from your Meshnet in the NordVPN app).
3. **If you saved a cloud AI key in the phone app**, delete that key on the
   company's website. The phone keeps its own copy, which Atlas cannot reach.
4. **Pair your new phone** with the QR code (step 3.3).

You don't need to make a new pairing key for your other devices.

---

## Uninstalling

The uninstaller leaves your settings behind, including **the pairing token
and your keys**, in Windows Credential Manager (Control Panel → Credential
Manager → Windows Credentials). Atlas may have made up to eleven entries
there; remove each one that is listed (select it, then **Remove**):

| entry | what it is |
|---|---|
| `Jarvis Backend/pairing token` | the pairing key Atlas made |
| `Jarvis Desktop/pairing token` | a pairing key you typed into the desktop app's Settings |
| `Jarvis Backend/chat history key` | the key your kept chats are encrypted with. **Remove it only if you are also deleting your chats** (the `.openjarvis` folder below): without it they can never be read again |
| `Jarvis Backend/study decks key` | the key your review decks (`study.db`) are sealed with. **Remove it only if you are also deleting the decks**: without it they can never be read again. It is kept in your locked backup too |
| `Jarvis Backend/Exa key` | your Exa web search key, if you added one |
| `Jarvis Backend/Tavily key` | your Tavily web search key, if you added one |
| `Jarvis Backend/Brave Search key` | your Brave Search key, if you added one |
| `Jarvis Big Model/api key` | the key between Atlas and the big model's engine, if you switched the big model on |
| `Jarvis Backend/IMAP username` | your email account's username, if you entered it in Settings, "Accounts" rather than as an environment variable |
| `Jarvis Backend/IMAP password` | your email account's password, the same way |
| `Jarvis Backend/Calendar iCal link` | your Google Calendar private link ("Secret address in iCal format"), the same way |
| `Jarvis Backend/Home Assistant token` | your Home Assistant long-lived access token, the same way |

The last four are only there if you entered them in Settings, "Accounts"
(added 2026-09-27) instead of - or as well as - a Windows environment
variable; if you set one of those variables instead, remove it the usual
way (Windows Settings → search "environment variables" → Environment
Variables → your user variables → select it → Delete), separately from
Credential Manager.

A backend older than 2026-09-24 also left the pairing token in plain text
as `.openjarvis\token` in your user folder. To remove everything else:

```
%APPDATA%\com.jarvis.desktop\
%LOCALAPPDATA%\com.jarvis.desktop\
%USERPROFILE%\.openjarvis\        <- your memory and facts. Back this up first.
```

Backup files you made (Settings → Backups; "Backups", above) are not in any of those
folders: they stay in the folder you chose for them, as
`jarvis-backup-<date>.jbak`, until you delete them there.

---

## When something goes wrong

Open **Settings → More options → Startup and logs → Open the log folder**.
Two files:

- `jarvis-desktop.log` — the app itself: what it started, what failed.
- `backend.log` — everything the Python backend printed, including the reason
  it refused to start. **It exists only when the desktop app starts Atlas
  for you** (step 2.5); an Atlas you start in PowerShell prints to that
  window instead.

Both roll over at 4 MB, keeping one previous copy as `.1`. Atlas takes
passwords, keys and the pairing key out of what it writes to `backend.log`
(`log-scrub.patch`), but a list of patterns never catches everything, and
`jarvis-desktop.log` has no such pass - so read either before you share it.

The patch script keeps its own log of each run in `_jarvis-logs` inside your
backend folder (step 1.5).

**"...so Jarvis Desktop stopped restarting it."** When the desktop app
starts Atlas for you, it restarts an Atlas that crashes or stops answering,
at most 3 times in 15 minutes (step 2.5). A fourth time, it gives up and
shows that notification, because restarting again would only repeat the
same crash. What to do, in order:

1. Open `backend.log` (the log folder, above) and read its last lines: the
   reason Atlas stopped is usually the last thing it printed. **Settings →
   More options → Hang and crash notes** lists when each crash or hang
   happened.
2. Fix what it names, if you can (a missing file usually means running
   `apply-patches.ps1` again, step 1.5).
3. Start Atlas again from the tray icon. If its menu shows **Stop the
   backend (pid ...)**, press that first - after a crash the app still holds
   on to the Atlas that stopped - and then press **Start the backend**. (The
   same in Settings → More options → Starting Atlas for you: **Stop**, then
   **Start**. Its status line may still say Atlas "has been running" until
   you do.)

Until you quit and reopen Jarvis Desktop, the app does not restart a crashed
Atlas on its own again, even after you start it by hand - so if it crashes
once more, start it by hand again (or quit and reopen the app). If you
cannot tell why it crashes, send the last lines of `backend.log` (read them
first, as above).

**"Cannot reach" errors while everything is running: check for a proxy.**
A proxy is a go-between server some workplaces, VPNs or "privacy" apps set
up for internet traffic. Windows keeps two separate proxy settings, and a
third can come from environment variables:

- **Settings → Network & internet → Proxy.** The one browsers and most apps
  use. For Atlas you want "Automatically detect settings" and nothing under
  "Manual proxy setup", or, if a proxy is needed there, the box
  "Don't use the proxy server for local (intranet) addresses" ticked.
- **The WinHTTP proxy**, used by some programs and services, and the
  `HTTP_PROXY` / `HTTPS_PROXY` environment variables, which Python reads.
  This one line shows both (it changes nothing):

```powershell
netsh winhttp show proxy; Get-ChildItem Env: | Where-Object { $_.Name -like '*proxy*' } | Format-Table Name, Value
```

`Direct access (no proxy server).` and no rows under it mean there is no
proxy there. Atlas's calls to programs on this PC (the backend, Ollama) are
being changed to never use a proxy at all; until that is done, a proxy set in
any of these places can get between them.

**"Atlas got slow."** Open the Brain → Model → Models. If the model has fallen off
the graphics card onto the CPU, there is now a yellow line at the top of that
list saying so, with the percentage. Nothing used to say it — Ollama reports
the model as loaded and healthy either way.

---

## Known rough edges

Things you will hit that are already on the list, so you know they are known
rather than your fault.

- ~~No autostart.~~ Fixed. Settings → More options → Startup and logs →
  **Start Jarvis Desktop when Windows starts**. It starts the app; Atlas
  itself starts with it only when "Let Jarvis Desktop start and stop Atlas"
  is on too. It still loses the `Alt+Space` race, though: every startup
  program asks for its shortcuts at once and whoever asks first wins, so being
  present after a reboot is not the same as owning the key.
- ~~No log file.~~ Fixed. Settings → More options → Startup and logs →
  **Open the log folder**. `jarvis-desktop.log` is the app, `backend.log` is
  everything the Python side printed when the app started it — which used to
  go to a closed handle, which is why the advice was to run it in a
  terminal. Both are plain text; `backend.log` has passwords, keys and the
  pairing key taken out, `jarvis-desktop.log` does not, and neither catches
  everything - so read one before sending it anywhere.
- ~~The updater is off until you make a signing key.~~ **Fixed 2026-10-27.**
  The app carries a real public key, a push to `main` that changes the desktop
  app publishes a signed installer to `desktop-latest`, and **Settings →
  Updates** checks and installs from it. A **private** key still cannot live in
  a repository and never will; the steps to replace one are in "The update
  signing key" above.
- ~~There is no download link for the backend, and there will not be one.~~
  **Fixed 2026-10-06.** Until then the Python program Atlas is made of existed
  on the author's PC only, so a second person could not install Atlas at all.
  It is now published in this repository as [`jarvis-backend\`](../jarvis-backend/README.md),
  as plain source - step 1.3, and `scripts\setup-jarvis.ps1` copies it into
  place for you. Nothing about the five rules changes: the published copy is
  the same local-first program, and it still sends none of your things
  anywhere.
- **Where the token is kept, honestly.** Two places.
  - A token you **typed into Settings** is in **Windows Credential Manager**
    (since 2026-09-23), encrypted to your Windows account — the same place
    Windows keeps saved network passwords. An older version kept it in the
    app's settings file under `%APPDATA%` as plain text; the first start of
    this version moves it across, checks it arrived, and only then deletes
    the plain-text copy. If Credential Manager refuses that move, the old
    copy is left as it was (so you are not unpaired) and Settings says so.
    A NEW token Credential Manager refuses is not saved at all (since
    2026-09-24; it used to fall back to the settings file) - Settings says
    so, and nothing is written to disk.
  - The token **the backend makes for itself** is in Credential Manager too
    (since 2026-09-24, `token-store.patch`), as `Jarvis Backend/pairing
    token`. It used to be a plain file, `%USERPROFILE%\.openjarvis\token`;
    the first start after the update moves it in and deletes the file.
  - What this does not change: any program running as you can still ask
    Credential Manager for either token, just as it could read the old
    file. What changes is that neither sits on disk as readable text - in a
    backup, a copied or synced folder, or a file search.
- **Do not run the OpenJarvis copy you downloaded.** It writes into the same `%USERPROFILE%\.openjarvis\` folder as Atlas, including a `documents` table in `memory.db`; with `documents-owned.patch` applied Atlas ignores that table, but nothing stops OpenJarvis changing the folder.

---

## Appendix A: building the desktop app from source

**You do not need this to install Atlas.** Section 2.1 installs the signed
download in a few clicks. This is for changing the app itself, or for a PC
that must not run a downloaded installer (`scripts\setup-jarvis.ps1
-FromSource` does the same thing for you, and `scripts\update-jarvis.ps1
-FromSource` does it when updating).

It needs three more programs - Microsoft's C++ build tools, Rust and Node.js.
One line (the build tools are large, and the line takes a while):

```powershell
winget install --id Microsoft.VisualStudio.2022.BuildTools -e --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"; winget install --id Rustlang.Rustup -e; winget install --id OpenJS.NodeJS.LTS -e
```

Open a **NEW** PowerShell window - a program you just installed is only found
by windows opened after it - then build it, one line:

```powershell
cd "$env:USERPROFILE\Epic-Jarvis\jarvis-desktop"; npm install; npm run tauri build
```

The installers land in `jarvis-desktop\src-tauri\target\release\bundle\` -
`nsis\*-setup.exe` and `msi\*.msi`. Use the NSIS one. Windows says it
"protected your PC": that is section 2.2.

**A local build is not a published one.** Nothing is signed, so it is not what
other people download - publishing is the workflow in "The update signing key"
above, and `createUpdaterArtifacts` stays `false` here so that a build on your
own PC never asks for a key that is not in the repository.
