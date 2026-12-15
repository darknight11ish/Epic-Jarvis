# Installing Atlas on Linux

Atlas started as a Windows program. Since 2026-12-12 its backend (the part
that thinks, remembers and talks to the phone) can be installed on a Linux PC
too, with one script. This page says how, and is honest about what has and
has not been tried.

**Status, in plain words:**

- **Tested:** the backend starts on Linux from the published files and answers
  (`/api/status`, `/api/voice/status`); saved keys live in the desktop keyring
  (GNOME Keyring or KDE Wallet); the installer's look-and-plan screen; the
  model-lane code that starts one Ollama per card (`backend/test_model_lanes_linux.py`);
  the desktop app compiles and its tests pass on Linux.
- **Not tried yet:** a full install on a real Linux desktop PC from start to
  finish, the multi-card lanes on real cards, voice and wake word on a Linux
  microphone, and the desktop app running on Linux. If a step fails, the script
  says which one, and running it again is safe.
- **Windows only, still:** screen reading and screen control features say
  "This is not Windows" on Linux and do nothing.

## What you need first

The script installs nothing with `sudo` and changes no system setting. It
checks for these and, if one is missing, names it with the command to install
it and stops:

- **Python 3.11.5 or newer**, with `venv`. Ubuntu/Debian: `sudo apt install python3 python3-venv`.
- **Ollama**, from <https://ollama.com/download/linux>.
- **secret-tool**, so Atlas can keep its pairing token and keys in your keyring.
  Ubuntu/Debian: `sudo apt install libsecret-tools`. Fedora: `sudo dnf install libsecret`.
- **An NVIDIA driver, version 550 or newer**, if you want the graphics cards
  used (Ollama's own requirement for these cards). Without it, Atlas still
  runs, slowly, on the processor.
- A normal desktop session on a distribution with **systemd** (Ubuntu, Fedora,
  Debian, Mint, Pop!_OS and most others).

## Install

Get the script (from a clone of this repository, or the release zip), then
read the plan first. This changes nothing:

```bash
bash scripts/install-atlas-linux.sh --print
```

If the plan looks right, run it for real. It asks once before changing anything:

```bash
bash scripts/install-atlas-linux.sh
```

What it does, in order:

1. Downloads the newest Atlas release and checks its SHA-256 fingerprint. If
   the fingerprint does not match, it deletes the download and stops.
2. Copies the backend to `~/.local/share/atlas/backend`, with its own Python
   packages in a private folder (`.venv`), installed with their hashes checked.
3. Downloads the model it recommends for your card (`qwen3.5:9b` for a card
   with 10 GB or more, otherwise `qwen3.5:4b`) and the fallback `qwen3:8b`.
4. Starts the backend as a **systemd user service**, `atlas-backend`, so it
   starts again by itself when you sign in.

Then open <http://localhost:4719> on the PC. To see the pairing token for the
phone:

```bash
~/.local/share/atlas/backend/.venv/bin/python ~/.local/share/atlas/backend/jarvis_token_store.py show
```

**Keeping it running after you sign out** is your choice and the script does
not change it. If you want it: `loginctl enable-linger "$USER"`.

## More than one graphics card

On Windows each "model lane" (one Ollama pinned to one card) is a Task
Scheduler task. On Linux, add `--lanes` and the script writes one systemd user
service per lane:

- `atlas-ollama-everyday.service` on port 11436, using the first card;
- `atlas-ollama-coding.service` on port 11435, using the second card.

Each listens on `127.0.0.1` only, and uses the same settings as the Windows
lanes (pinned to the card by its ID, one model at a time, Vulkan off). Atlas
then starts a lane the same way it does on Windows, through its normal
approval card. Check them with `systemctl --user status atlas-ollama-everyday`.

## The phone

Same as on Windows: the phone reaches the PC over **Tailscale** or **NordVPN
Meshnet**, never a public tunnel. Set the backend's bind address to the PC's
Tailscale or Meshnet address (`[security] bind_address` in
`~/.local/share/atlas/backend/jarvis-framework.toml`), then restart it with
`systemctl --user restart atlas-backend`. Atlas refuses to listen on every
network at once.

## Updating

```bash
bash scripts/update-atlas-linux.sh --print
bash scripts/update-atlas-linux.sh
```

It checks the new release's fingerprint, backs up the backend folder to
`~/.local/share/atlas/backups/`, stops Atlas, copies the new files in (never
deleting a file and never touching your `jarvis-framework.toml`), updates the
packages and starts Atlas again. It prints the one command that puts the
backup back.

## The desktop app on Linux

The desktop app is **not published for Linux yet**. It can be built from this
repository (`jarvis-desktop/`): on Linux, Tauri picks up
`tauri.linux.conf.json` and makes a `.deb` and an AppImage instead of the
Windows installers. Building needs Rust, Node and the WebKitGTK development
packages (Ubuntu/Debian:
`sudo apt install libwebkit2gtk-4.1-dev libgtk-3-dev librsvg2-dev libxdo-dev libssl-dev libpipewire-0.3-dev libasound2-dev`).
The app compiles and its tests pass on Linux; running it on a real Linux
desktop has not been tried yet.

## Dual boot

Windows and Linux can each have their own Atlas. They do not share memory or
chat history, and each needs its own pairing with the phone. The models are
large, so expect to download them once per system.
