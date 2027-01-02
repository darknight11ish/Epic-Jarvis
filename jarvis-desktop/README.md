# Jarvis Desktop

A native **Windows 11** client for the Atlas stack: a Rust (Tauri v2) backend
driving a WebView2 frontend.

* **The Atlas bar** (the code calls it the quickbar) — a 750×80 frameless, transparent, always-on-top spotlight bar
  summoned with `Alt+Space`. Streams answers from the local Atlas server into
  an expandable card that the native window grows to fit.
* **HUD** — a 1280×820 frameless window pointed at `http://127.0.0.1:4719`.
* **Widget** — a 320px glass pane that lives on the desktop: a 44px mini-pill
  that expands to a telemetry panel, pending approval gates and a one-shot
  capture field.
* **Tray** — five groups: what Atlas is, what is waiting on you, the four
  windows, the machinery, and Quit. See the menu sketch in `src-tauri/src/tray.rs`.
* **Vibrancy** — Windows 11 Acrylic behind the quickbar, Mica behind the HUD
  (Acrylic fallback on Windows 10).

## Running against the backend — read this first

The HUD window loads the bundled `jarvis_hud.html`, so its origin is
`http://tauri.localhost`, not the server. Two things follow:

**1. The backend no longer needs to be told about this origin.**

Until 2026-09-25 the HUD page called the backend straight from the webview,
so the backend had to allow `http://tauri.localhost` (`JARVIS_HUD_ORIGINS`),
and `sidecar.rs` set it on a backend it started. Now every request from the
HUD page is made by Rust (`hud_proxy.rs`, see point 2), which sends no
`Origin` - the backend's `_origin_ok()` then accepts the `X-Jarvis-Client: hud`
header, as for every other window. So nothing needs setting, and the app no
longer sets it. If you set `JARVIS_HUD_ORIGINS` yourself before, you can
leave it out: it is harmless, and not needed.

**2. The base URL comes from the desktop shell, and the page never gets the token.**

The base URL lives in the settings store (`jarvis-desktop.json` in the app
config dir), is read in Rust, and is pushed into the page as
`JARVIS.set(base, "", false)` on page load - with an EMPTY token, and
`persist = false`, so nothing is cached in `localStorage`. `JARVIS_HUD_BASE`
is the environment fallback. Nothing hardcodes a port: `JARVIS_HUD_PORT`
defaults to 4719 in `jarvis_hud.py` and `DEFAULT_BASE` in `commands.rs`
matches it. Either way the address must be on the owner's own networks
(this PC, the home network, Tailscale or NordVPN Meshnet - the backend's
own rule, `docs/ARCHITECTURE.md` section 2, rule 2); one that is not is
refused in Settings, and one saved or set before that rule is not used:
requests go to this PC's `DEFAULT_BASE` and the link stays offline, saying
why.

The page used to be given the token too, so any script running in it could
call the whole API, `POST /api/approve` included (apps security audit M2,
2026-09-25). Now every request the page makes to Atlas goes through Rust
(`src-tauri/src/hud_proxy.rs`), which adds the token itself: the page's own
reads from a fixed list (`hud_get`), its chat (`hud_chat`, streamed back over
a channel) and the right/wrong mark (`mark_answer`). `hud_bootstrap.js`
section 2c routes them. Approve and Deny are not answered in the HUD at all:
its buttons are removed, and approvals are answered in the Atlas bar or the
widget.

## Global hotkeys

| Shortcut | Action |
|----------|--------|
| `Alt` + `Space` | Toggle the quickbar. On show it is centred, focused, and the frontend receives `focus-input`. |
| `Win` + `Shift` + `J` | Read the clipboard and inject it into the quickbar as context. |
| `Alt` + `Shift` + `S` | Capture the primary display and attach it to the next prompt. |
| `Alt` + `Shift` + `N` | Open the Atlas bar pre-armed for a note (`#log `, or the first note app the PC is set up for). |
| `Ctrl` + `+` / `-` / `0` | Text size, per window. Not a global hotkey — the window must have focus. |

Every global combination in that table is a **default**, not a constant. They
are configurable in Settings → Shortcuts, which exists because `Alt+Space` is
claimed by PowerToys Run and, on recent Windows 11 builds, by the Copilot app —
and until that section existed, a refused binding meant the spotlight had no
shortcut and no way to give it one. Each row shows whether the OS actually
took the combination, because saving one and binding one are different things.
| `Alt` + `Shift` + `W` | Show or hide the desktop widget. |

Capture is **not** bound to `Win+Shift+S`: the shell owns that for the Snipping
Tool, so `RegisterHotKey` returns ERROR_HOTKEY_ALREADY_REGISTERED (1409) and the
user gets the Snipping Tool instead. Any registration failure is logged and
non-fatal — the tray still drives everything.

## Layout

```text
jarvis-desktop/
├── package.json              # dev/build scripts (@tauri-apps/cli)
├── tauri.conf.json           # Tauri v2 config — source of truth
├── src/                      # WebView2 frontend (no bundler, no framework)
│   ├── index.html            # spotlight markup
│   ├── style.css             # AMOLED dark theme
│   ├── main.js               # streaming, markdown, events, window sizing
│   ├── widget.html           # desktop widget markup
│   ├── widget.css            # widget glass styling
│   └── widget.js             # widget state machine and event wiring
└── src-tauri/
    ├── Cargo.toml
    ├── build.rs
    ├── capabilities/default.json
    ├── icons/                # app icon set (tools/make_app_icons.py)
    └── src/
        ├── main.rs           # shim over the library
        ├── lib.rs            # plugins, hotkeys, tray + window setup
        ├── commands.rs       # capture, health checks, window/clipboard IPC
        ├── tray.rs           # notification-area icon and menu
        └── windows.rs        # vibrancy, spotlight placement, auto-hide
```

### A note on `tauri.conf.json`

It lives at `src-tauri/tauri.conf.json`, which is where the Tauri CLI and
`tauri::generate_context!()` both look. There is one copy and no sync step.

(An earlier version of this section described a root-level config copied into
place by a `sync:config` npm script. Neither ever existed in this repo.)

## Building

### Prerequisites

Run `powershell -ExecutionPolicy Bypass -File scripts\verify-windows.ps1`
first — it reports which of these are present and nothing else, changing
nothing.

| | Why |
|---|---|
| **Visual Studio Build Tools**, "Desktop development with C++" | Supplies `link.exe`. Rust on Windows links through MSVC and cannot build without it. This is the one people miss. |
| **Rust**, MSVC toolchain | `rustup default stable-x86_64-pc-windows-msvc` |
| **Node 18+** | For the Tauri CLI. Nothing is bundled — there is no bundler. |
| **WebView2 runtime** | Present on Windows 11. The installer carries a bootstrapper for Windows 10. |
| **Python** | Only for the Atlas backend itself, not for the desktop build. |

### Build

```bash
npm install
npm run dev            # hot-reloading dev build — start here
npm run build          # release build + MSI and NSIS installers
npm run bundle:msi     # MSI only
npm run lint           # cargo clippy -D warnings
npm test               # the Rust unit tests
```

`npm run build` writes the installers to
`src-tauri/target/release/bundle/msi/` and `.../nsis/`. Use the NSIS one
(`nsis\*-setup.exe`): it installs for your user only, into `%LOCALAPPDATA%`
(`installMode: currentUser` in `tauri.conf.json`), so it does not ask for
administrator rights.

Everything in `src/` is copied verbatim — `frontendDist` is `../src` and there
is no build step for the frontend, so `npm run dev` picks up an edit to a
`.js` or `.css` file on reload.

### First run

Started by you, the app opens the **HUD window** (1280×820, centred) and the
small **widget** pill at the top-left, and puts an icon in the notification
area - on Windows 11 that icon starts hidden under the `^` arrow; drag it
onto the taskbar. Started by Windows at login, or by a notification's Deny
button, the HUD is built but stays hidden until you open it from the tray
(`build_hud_window` in `src-tauri/src/lib.rs`). `Alt`+`Space` opens the
quick-ask bar either way.

If nothing happens on `Alt`+`Space`, the hotkey was refused — PowerToys Run
claims the same combination. The app raises a Windows notification naming the
combinations it could not register; `verify-windows.ps1` also reports whether a
known contender is running.

## Updating

Jarvis Desktop can look at its own GitHub releases and tell you when a newer
build exists. **It will not install one.** Checking is a single outbound HTTPS
GET carrying nothing but the request — no identifier, no telemetry, no account
— and installing is a button in Settings → Updates, pressed by a person. That
is the same rule the rest of the app follows for every action it can take, and
an update replaces the executable, so it applies here most of all.

### Turning on updates

**Where things stand:** the pieces are built, but updates are off until you
do the steps below once. Settings → Updates says "Not set up yet" until
then, and that is true.

What is already done: the app's updater (`src-tauri/src/update.rs`), and a
GitHub Actions workflow (`.github/workflows/desktop-release.yml`) that builds
the Windows installer on GitHub's own Windows machine every time desktop code
or backend code (the two halves update together) changes on `main` or on the
working branch Claude pushes to
(`claude/admiring-ritchie-5urg5h` - the same rule as the phone's app;
other branches no longer publish, since 2026-09-26). Without a key it builds an unsigned installer, keeps it
with the run for 14 days, and publishes nothing. With a key it signs the
installer and publishes it, with the small `latest.json` file the app reads,
to the release called **`desktop-latest`**.

What a signing key is, in one line: a pair of files. The **private** key
stamps each installer; the **public** key goes inside the app, so the app
can tell a real installer from a tampered one. The private key must stay
secret. The public key is safe to share.

**1. Make the key, on your PC.** Open PowerShell and paste this one line.
It asks for a password twice: pick one and write it down, you need it in
step 3. (It needs Node, which you already have if you build the app.)

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.tauri" | Out-Null; npx --yes @tauri-apps/cli@2 signer generate -w "$env:USERPROFILE\.tauri\jarvis-desktop.key"; Write-Host "Private key (keep secret): $env:USERPROFILE\.tauri\jarvis-desktop.key"; Write-Host "Public key (safe to share): $env:USERPROFILE\.tauri\jarvis-desktop.key.pub"
```

Both files land in the `.tauri` folder inside your user folder
(`C:\Users\<you>\.tauri\`). **Back up the private key and the password**
somewhere safe, such as a password manager. If you lose them, the copies
already installed cannot accept updates made with a new key, and you would
have to install once by hand again.

**2. Put the public key in the app.** This copies it to your clipboard:

```powershell
(Get-Content "$env:USERPROFILE\.tauri\jarvis-desktop.key.pub" -Raw).Trim() | Set-Clipboard; Write-Host "The PUBLIC key is on your clipboard."
```

Open `jarvis-desktop\src-tauri\tauri.conf.json`, find the line
`"pubkey": "",` near the bottom, and paste between the two quotes, so it
reads `"pubkey": "<the long text>",`. Commit and push it. (Easier: send the
PUBLIC key to Claude and ask for it to be put in. Never send the private key.)

**3. Give GitHub the private key.** This copies it to your clipboard:

```powershell
(Get-Content "$env:USERPROFILE\.tauri\jarvis-desktop.key" -Raw).Trim() | Set-Clipboard; Write-Host "The PRIVATE key is on your clipboard. Paste it into GitHub now, then copy something else."
```

Then, on github.com:

1. Open the repository (`darknight11ish/Epic-Jarvis`) and click
   **Settings** (the tab at the top of the repository, not your account).
2. In the left column: **Secrets and variables** → **Actions**.
3. Click the green **New repository secret**.
4. Name: `TAURI_SIGNING_PRIVATE_KEY`. Secret: paste. Click **Add secret**.
5. **New repository secret** again. Name:
   `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`. Secret: the password from step 1.
   Click **Add secret**.

**Put these two in the `signing` environment, not in repository secrets**
(Settings → Environments → `signing` → limit it to the `main` branch → add the
secrets there). Repository secrets work too, but every branch can read them.

Nobody, including you, can read a secret back after saving it; GitHub
only hands it to the workflow while it builds.

**4. Make the first signed build.** Pushing step 2's change starts it. Or: the repository's **Actions** tab → **Desktop release** (left
column) → **Run workflow** → **Run workflow**. It takes about 15-25
minutes. The run's summary says in one line what it did ("Signed, and
published...", or why not).

**5. Install that build once, by hand.** The copy you have now was built
without the public key, so it cannot check, or accept, any update. Open the
repository's **Releases** (right-hand column on the main page) →
**Jarvis Desktop - latest** → download
`jarvis-desktop_0.2.<number>_x64-setup.exe` and run it. From then on,
Settings → Updates shows "Check now", and each new build appears there.
Installing is still the Install button, pressed by you.

If the run fails at "Publish" with a 403: the repository's **Settings** →
**Actions** → **General** → **Workflow permissions** → **Read and write
permissions** → **Save**, then run it again.

**How versions work:** Atlas has one version number, in the `VERSION` file
at the top of the repository (0.2.0), shared by this app, the phone app and
the backend files. Each published build is `0.2.<run number>`, so every
build is newer than the one before. The updater only ever offers a higher
number than the one installed.

**Which commit is each piece on:** the desktop, the phone's APK and the live
backend each record the commit they were built from. The desktop's start-up
log line names it (the build reads it from `git` at build time, so it is the
commit this binary really came from), `latest.json` carries it as a `commit`
field so a program can read what the release notes say in prose, and the
backend keeps a `SOURCE-COMMIT` file beside `VERSION` (written by
`tools/reconcile_live_backend.py`). `py -3 backend\selftest.py --preflight`
reads them and prints **MIXED COMMITS** when two pieces disagree. That is a
warning, never a block: an urgent one-piece fix may still be installed.

**What leaves your PC:** a check is one plain request for `latest.json` at
`https://github.com/darknight11ish/Epic-Jarvis/releases/download/desktop-latest/latest.json`,
with nothing about you in it. A download whose signature does not match the
public key inside the app is refused before anything runs, so a replaced
file, a hijacked DNS answer or a proxy rewriting the response all fail
closed.

**Why `desktop-latest` and not GitHub's "latest release" link:** that link
means "whichever normal release in this whole repository is newest", which
could be anything, and the phone's `client-latest` release lives in the same
repository. A fixed name for the desktop's own release cannot be taken over
by something else.

## IPC surface

Commands exposed to the frontend (`invoke("<name>", …)`):

| Command | Purpose |
|---------|---------|
| `stream_chat` | Open a chat stream against the Atlas server and push each response line down a Tauri channel. Returns the stream's generation number. |
| `cancel_chat` | Abort the stream in flight; drops the socket, so the workstation stops generating. |
| `decide_approval` | Answer a pending approval — `POST /api/approve` or `/api/deny` with `{id, by: "desktop_spotlight"}`. An Approve asks Windows Hello first when Settings' Security section says it should (`lock.rs`); Deny never does. |
| `get_security_settings` / `set_security_settings` | Settings' Security section: the app lock, Windows Hello for approvals, and Windows Hello for memory lists and chat history. Loosening one asks Windows Hello first. Settings window only. |
| `reveal_private_answers` | The Brain's Show button on its hidden memory lists: asks Windows Hello. Brain window only. |
| `capture_screen` | Grab the primary display, return a base64 JPEG data URI. |
| `check_server_health` | Probe Atlas (`:4719/api/status`), Ollama (`:11434/api/tags`) and LiteLLM (`:4000/health`) concurrently; returns a structured report. |
| `hide_quickbar` / `show_quickbar` | Dismiss or summon the spotlight. |
| `toggle_hud` | Show/hide the HUD window. |
| `resize_quickbar` | Grow the native window to fit the answer card. |
| `set_quickbar_pinned` / `is_quickbar_pinned` | Keep the bar open through focus loss. |
| `write_clipboard` / `read_clipboard` | Clipboard access. |
| `notify_user` | Raise a Windows toast. |
| `open_external_url` | Validate an http(s) URL and hand it to the OS shell. |
| `resize_desktop_widget` | Expand/collapse the widget, or match a measured content height. |
| `set_widget_always_on_top` | Float the widget, or let active windows cover it. |
| `toggle_widget` | Show or hide the widget. |
| `save_widget_position` / `get_widget_prefs` | Persist and read the widget's geometry and mode. |
| `prefill_quickbar` | Summon the spotlight with a note prefix armed. |
| `capture_note` | File a note without opening the spotlight (`stream: false`). |
| `announce_approval` / `set_route_lane` | Relay state between windows through the backend. |
| `quit_app` | Release the hotkeys and exit. |

Events emitted to the frontend: `focus-input`, `clipboard-inject`,
`screen-captured`, `capture-failed`, `health-report`, `pin-changed`.

## Security posture

Each window has its own capability file in `src-tauri/capabilities/`, and
`build.rs` declares an app manifest, so every app command is permission-gated:
a window can call only the sets its file grants (`permissions/surfaces.toml`).
The core permissions are listed by hand in each file instead of
`core:default`: app, path, webview and window defaults, and event
`listen`/`unlisten` only - no `emit` or `emit_to`, so no page can send events
that other windows trust (apps security audit M1). The clipboard,
notification and global-shortcut *plugin* permissions are not granted to any
window; Rust uses those plugins itself.

There is deliberately no `remote` block: every window, the HUD included,
loads a bundled page. The HUD page (vendored from the backend) holds no
token and gets only `hud-voice` and `hud-link` (see "Running against the backend", point 2, above).
Note that Tauri's IPC works from it despite its own CSP - Tauri falls back to
`postMessage` - so its capability file, not its CSP, is what limits it.

External links in the answer card are opened by `open_external_url`, which
validates the URL and then spawns `rundll32 url.dll,FileProtocolHandler`. It
deliberately does **not** shell out through `cmd /C start`: `cmd.exe` re-parses
its command line, Rust's argument escaping targets the C runtime convention
rather than cmd's metacharacters, and link text here is written by a language
model — a URL containing `&` would become a second command.

## Quick notes: Logseq, Joplin, Obsidian

A prefix at the head of the prompt files the rest as a note instead of asking
Atlas anything, and shows a chip beside the reactor while you type:

| Prefix | Target | Chip |
|--------|--------|------|
| `#log`, `#logseq`, `#journal` | today's Logseq journal (`append_logseq_journal`) | cyan **Logseq Journal** |
| `#joplin`, `#jop` | a new Joplin note (`create_joplin_note`) | violet **Joplin Note** |
| `#obs`, `#obsidian`, `#daily`, `#vault` | today's Obsidian daily note (`append_obsidian_daily`) | violet **Obsidian Daily Note** |

`#vault` meant Joplin until 2026-09-24; it moved to Obsidian, whose own word
it is.

The prefix is stripped, and the rest goes to `/api/notes/capture` through the
`capture_note` command — no chat turn and no model. The backend writes it
through the approval gate and the card shows its answer: filed (and where),
waiting for approval, or not filed and why.

**Only the note apps the PC is set up for are shown.** `note_targets` asks the
backend (`GET /api/notes/capture` with no id) when the bar starts and each
time it is focused; the help list shows only those prefixes. A prefix typed
by hand for an app the PC said is not set up turns the chip amber ("not set
up"), and Enter says "Obsidian isn't set up on your PC" (or Logseq, or
Joplin) and sends nothing. If the backend could not be asked, the help shows
no prefix and says why; a typed note is then still sent, and the backend's
own answer is shown. Setting each one up: `docs/INSTALL.md`, "Notes".

`Alt+Shift+N` summons the bar with `#log ` already typed (or the first note
app that is set up, if Logseq is not) and the caret after it; anything
already in the box is kept.

## Approval gates

When the server answers `409` or streams a chunk marked `"tier": "ask"`, the
spotlight renders an approval card instead of prose: the action name, a preview
of the change, and Approve / Deny. Nothing runs until the human decides.

* The gate pins the window, so clicking away to read the diff does not dismiss
  it.
* **Neither `Enter` nor `Esc` decides anything.** Opening the gate moves focus
  to the card so `Enter` does nothing at all, and `Esc` *parks* the gate — it
  stays pending, just off screen. This is the opposite of what this README said
  until now, and the reason is in `main.js`: a gate can arrive while you are
  mid-sentence, and the `Enter` you were about to press to send your prompt
  would have approved an action you had not read. Approve and Deny are clicks,
  deliberately.
* A `diff` preview is colour-coded by rebuilding the escaped text into tagged
  spans, so the escape-first guarantee still holds — no raw HTML is ever
  inserted.
* The card is fed by whatever the server sends. It recognises the id under
  `id`, `request_id` or `approval_id`; the action under `action`, `tool` or
  `name`; and a preview from `diff`, `command`, `preview`, `content`, `body`,
  `text`, `summary`, or an `arguments` object rendered as JSON. Anything nested
  under `approval`, `pending_approval` or `approval_request` is unwrapped
  first.

## Chat protocol

Chat requests are made **from Rust**, not from the WebView. `stream_chat` posts
to `http://127.0.0.1:4719/api/chat` with `reqwest` and pushes each line of the
response down a `tauri::ipc::Channel`:

```jsonc
{
  "messages": [
    { "role": "system", "content": "Context:\n…clipboard…" },
    { "role": "user",   "content": "…" }
  ],
  "has_image": true,
  "images": ["data:image/jpeg;base64,…"],
  "stream": true,
  "auto": true
}
```

Headers: `X-Jarvis-Client: hud`, plus `X-Jarvis-Token` when `JARVIS_TOKEN` or
`HUD_TOKEN` is set in the app process's environment.

Going through Rust rather than `fetch` buys four things:

* **No CORS, no preflight.** A native client should not negotiate with a
  browser sandbox to reach its own loopback service. `fetch` from
  `http://tauri.localhost` needs an `OPTIONS` round trip on every request even
  though the server allows that origin.
* **The token stays out of the WebView.** It is read from the environment in
  `commands.rs` and never enters JavaScript memory, so a script injected into
  the HUD cannot read it.
* **Cancelling drops the socket.** `cancel_chat` aborts the Tokio task; no
  abandoned fetch keeps draining a response.
* **One stream at a time.** Starting a stream bumps a generation counter and
  aborts the previous task, so a superseded stream cannot deliver late chunks.

The channel carries raw response lines and the promise carries the terminal
state: `stream_chat` resolves when the body ends and rejects with the failure
text otherwise, so the frontend never infers "the stream ended" from silence.
A `409` is not a failure — the body is forwarded down the channel so the
approval card renders through the normal parsing path. Lines are assembled from
raw bytes in Rust, so a multi-byte character split across two network chunks is
never decoded half-way.

The frontend parses each line itself, accepting Server-Sent Events
(`data: {…}`, `[DONE]`), newline-delimited JSON and plain text, and reading
token deltas from any of `choices[0].delta.content`,
`choices[0].message.content`, `message.content`, `response`, `delta`, `token`,
`content` or `text`. A `route`, `tier`, `provider` or `model` field anywhere in
a chunk flips the badge between **Local / qwen3:8b** and
**Cloud / jarvis-escalate**.

Opening `index.html` in a plain browser (no Tauri) falls back to a streaming
`fetch`, purely so the UI can be iterated on outside the app. That path is
subject to CORS and sends no token.

## Desktop widget

A separate `widget` window, 320px wide, transparent and frameless, with Acrylic
behind it. It starts visible and is remembered between runs.

**Collapsed (44px).** Connection dot, GPU temperature, the active route pill,
`#log` / `#jop` / `#obs` quick-capture buttons (only for the note apps the PC
is set up for), a pin toggle and the expand chevron. The
whole bar is a `data-tauri-drag-region`, so it drags from anywhere.

**Expanded.** Three meters (VRAM, CPU, GPU), any pending approval gate, and a
one-line capture field with a target switch. The window is sized from the
measured content rather than a fixed number, coalesced to one resize per 60ms
for the same DWM reason the spotlight throttles.

### Meter semantics

VRAM warns at 80% and turns red at 92% — running out is a real failure. CPU and
GPU *utilisation* are never coloured as warnings: a GPU at 95% during inference
is the machine working. The GPU bar's **length** is load, but its **colour** is
temperature (amber at 78°C, red at 87°C), which is the GPU number actually
worth reacting to.

### Telemetry

Sampled in Rust every 3 seconds and pushed to the widget alone, and only while
it is visible. CPU and RAM come from `sysinfo`; GPU temperature, utilisation and
VRAM come from `nvidia-smi --query-gpu=… --format=csv`, spawned with
`CREATE_NO_WINDOW` — without that flag a console flashes on every sample. The
first failed spawn disables the GPU probe permanently, so a machine without an
NVIDIA card pays nothing, and those meters render as `n/a` rather than zero.

### Pinning

The pin toggle switches between always-on-top and letting active windows cover
the widget. That second mode is not true desktop parenting: re-parenting to the
shell's `WorkerW` needs raw Win32 and breaks Acrylic on several builds, so the
widget still surfaces if you click it or Alt+Tab past it.

### Position persistence

Geometry, expanded state, pin mode and visibility live in `widget.json` beside
`config.json` in the app config dir — four scalars written from Rust, so a store
plugin would add a dependency and a capability grant to buy nothing. Dragging
emits a `Moved` event per mouse move, so position is held in memory and flushed
by the telemetry tick; a restored position that lands on a monitor that is no
longer attached is discarded rather than parking the widget off-screen.

### Approvals in two places

The spotlight finds gates in its own stream and relays them through
`announce_approval`, which the backend broadcasts to every window — the widget
has no stream to find them in. `decide_approval` broadcasts `approval-resolved`
after a successful decision, so answering in one window closes the card in the
other.
