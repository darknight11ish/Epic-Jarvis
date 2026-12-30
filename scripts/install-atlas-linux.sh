#!/usr/bin/env bash
# install-atlas-linux.sh - Atlas on a Linux PC in one step.
#
# The Linux twin of scripts/install-atlas.ps1. It looks at the PC, says what
# it will do, asks once, then: downloads Atlas (a checked release zip), puts
# the backend in its own folder with its own Python packages, downloads the
# model, and starts the backend as a systemd USER service, so it comes back
# by itself after a restart. With --lanes it also sets up one Ollama per
# graphics card, the Linux form of the Windows "Jarvis Ollama" tasks.
#
#   bash scripts/install-atlas-linux.sh --print      look and plan only
#   bash scripts/install-atlas-linux.sh              do it (asks once first)
#
# WHAT IT NEVER DOES. It never opens a public tunnel and never binds anything
# to an outside address (the backend and every Ollama it starts listen on
# 127.0.0.1 only; reach Atlas from the phone over Tailscale or Meshnet, as on
# Windows). It never uses sudo and never installs a system package: what is
# missing is named, with the command to install it, and the script stops. It
# never overwrites an existing backend folder. It sends nothing about this PC
# anywhere (the downloads come TO you).
#
# Honest about what has NOT been proven: the --print mode and the pieces are
# tested (backend/test_linux_install.py), and the backend itself was started
# on Linux from the published base, but a full run on a clean Linux desktop
# PC has not been done yet. If a step fails it stops, says which one, and
# running it again is safe.
#
# Options:
#   --print               look and plan only; nothing is installed or changed
#   --yes                 skip the one question
#   --model NAME          use this Ollama model instead of the recommended one
#   --skip-models         download no model
#   --lanes               also set up one Ollama per graphics card (multi-card PCs)
#   --backend-path DIR    where the backend lives (default ~/.local/share/atlas/backend)
#   --from-folder DIR     use an Atlas download already on disk (holds jarvis-backend/)
#   --allow-unpinned      download --ref (default main) with no fingerprint check
#   --ref REF             branch or tag for --allow-unpinned (default main)
#   --no-start            install the service but do not start it
set -euo pipefail

REPO_URL="https://github.com/darknight11ish/Epic-Jarvis"
API_URL="https://api.github.com/repos/darknight11ish/Epic-Jarvis/releases?per_page=30"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
UNIT_DIR="$CONFIG_HOME/systemd/user"
WORK="$DATA_HOME/atlas/download"

PRINT=0; YES=0; MODEL=""; SKIP_MODELS=0; LANES=0; FROM=""; UNPINNED=0; REF="main"; NO_START=0
BACKEND="$DATA_HOME/atlas/backend"

say()  { printf '%s\n' "$*"; }
step() { printf '\n== %s ==\n' "$*"; }
fail() { printf '\nFAIL  %s\n' "$*" >&2; printf 'Running this script again is safe.\n' >&2; exit 1; }

while [ $# -gt 0 ]; do
    case "$1" in
        --print) PRINT=1 ;;
        --yes) YES=1 ;;
        --model) MODEL="${2:?--model needs a name}"; shift ;;
        --skip-models) SKIP_MODELS=1 ;;
        --lanes) LANES=1 ;;
        --backend-path) BACKEND="${2:?--backend-path needs a folder}"; shift ;;
        --from-folder) FROM="${2:?--from-folder needs a folder}"; shift ;;
        --allow-unpinned) UNPINNED=1 ;;
        --ref) REF="${2:?--ref needs a name}"; shift ;;
        --no-start) NO_START=1 ;;
        -h|--help) sed -n '2,40p' "$0"; exit 0 ;;
        *) fail "I do not know the option '$1'. Run with --help to see the list." ;;
    esac
    shift
done

# --------------------------------------------------------------- 1. look
step "Looking at this PC (nothing is changed)"
[ "$(uname -s)" = "Linux" ] || fail "This script is for Linux. On Windows use scripts/install-atlas.ps1."
problems=()

PY=""
for cand in python3.13 python3.12 python3.11 python3; do
    if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11, 5) else 1)' 2>/dev/null; then
        PY="$(command -v "$cand")"; break
    fi
done
if [ -n "$PY" ]; then
    say "  python   : $("$PY" --version 2>&1) ($PY)"
    if ! "$PY" -c 'import venv, ensurepip' >/dev/null 2>&1; then
        problems+=("Python cannot make a private package folder (venv). Install it: Debian/Ubuntu 'sudo apt install python3-venv', Fedora has it already.")
    fi
else
    problems+=("Python 3.11.5 or newer is not installed. Debian/Ubuntu: 'sudo apt install python3 python3-venv'. Fedora: 'sudo dnf install python3'.")
fi

if command -v ollama >/dev/null 2>&1; then
    say "  ollama   : $(command -v ollama)"
else
    problems+=("Ollama is not installed. Install it from https://ollama.com/download/linux (its own instructions), then run this again.")
fi

CARDS=()
if command -v nvidia-smi >/dev/null 2>&1; then
    while IFS= read -r line; do
        [ -n "$line" ] && CARDS+=("$line")
    done < <(nvidia-smi --query-gpu=index,uuid,name,memory.total --format=csv,noheader,nounits 2>/dev/null || true)
fi
best_gb=0
if [ ${#CARDS[@]} -gt 0 ]; then
    for c in "${CARDS[@]}"; do
        IFS=',' read -r idx uuid name mem <<<"$c"
        gb=$(( ${mem// /} / 1024 ))
        say "  card $((idx)) : ${name# } (${gb} GB)"
        [ "$gb" -gt "$best_gb" ] && best_gb=$gb
    done
else
    say "  card     : no NVIDIA card answered (nvidia-smi). The model will run on the processor: it works, but slowly."
fi

if command -v secret-tool >/dev/null 2>&1; then
    say "  keyring  : secret-tool found"
else
    problems+=("secret-tool is missing, so Atlas cannot keep its pairing token or chat-history key. Debian/Ubuntu: 'sudo apt install libsecret-tools'. Fedora: 'sudo dnf install libsecret'.")
fi
if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
    say "  services : systemd user services are available"
else
    problems+=("systemd user services are not available here (systemctl --user), so the backend cannot be started for you. Atlas needs a desktop session on a systemd distribution.")
fi
for tool in curl sha256sum; do
    command -v "$tool" >/dev/null 2>&1 || problems+=("'$tool' is missing. Install it with your distribution's package manager.")
done

if [ -z "$MODEL" ]; then
    if [ "$best_gb" -ge 10 ]; then MODEL="qwen3.5:9b"; why="your graphics card has $best_gb GB, enough for the everyday model"
    elif [ "$best_gb" -gt 0 ]; then MODEL="qwen3.5:4b"; why="your graphics card has $best_gb GB; the smaller model leaves room for longer chats"
    else MODEL="qwen3.5:4b"; why="no NVIDIA card was found, so the smaller model keeps it usable on the processor"; fi
else
    why="you chose it"
fi

if [ "$LANES" = 1 ] && [ ${#CARDS[@]} -lt 2 ]; then
    problems+=("--lanes sets up one Ollama per graphics card, and this PC has ${#CARDS[@]} NVIDIA card(s). It needs two or more.")
fi

# ---------------------------------------------------------------- 2. plan
step "The plan"
if [ -d "$BACKEND" ] && [ -f "$BACKEND/jarvis_hud.py" ]; then
    say "  backend  : $BACKEND is already there, so it is NOT copied again (scripts/update-atlas-linux.sh updates it)"
else
    say "  backend  : copied to $BACKEND, with its own Python packages in $BACKEND/.venv"
fi
if [ -n "$FROM" ]; then
    say "  download : none - using the Atlas folder $FROM"
elif [ "$UNPINNED" = 1 ]; then
    say "  download : $REPO_URL/archive/$REF.zip (WARNING: --allow-unpinned, NOT checked against a fingerprint)"
else
    say "  download : the newest published Atlas release, checked against its SHA-256 before it is unpacked"
fi
if [ "$SKIP_MODELS" = 1 ]; then
    say "  model    : none (--skip-models). Atlas will not answer until one is installed."
else
    say "  model    : $MODEL ($why), plus the fallback model qwen3:8b that chat still waits for"
fi
say "  service  : $UNIT_DIR/atlas-backend.service (starts when you sign in; reachable from this PC only until you set up phone access)"
if [ "$LANES" = 1 ] && [ ${#CARDS[@]} -ge 2 ]; then
    IFS=',' read -r _ every_uuid _ _ <<<"${CARDS[0]}"
    IFS=',' read -r _ code_uuid _ _ <<<"${CARDS[1]}"
    say "  lanes    : atlas-ollama-everyday.service on 127.0.0.1:11436 using card 0, and"
    say "             atlas-ollama-coding.service on 127.0.0.1:11435 using card 1"
fi

if [ ${#problems[@]} -gt 0 ]; then
    step "Fix these first"
    for p in "${problems[@]}"; do say "  - $p"; done
    [ "$PRINT" = 1 ] && { say ""; say "PRINT mode: nothing was changed."; exit 0; }
    fail "Something this PC needs is missing (listed above). Nothing was changed."
fi
if [ "$PRINT" = 1 ]; then
    say ""; say "PRINT mode: nothing was changed. Run again without --print to do it."; exit 0
fi
if [ "$YES" != 1 ]; then
    printf '\nGo ahead? [y/N] '
    read -r answer
    case "$answer" in y|Y|yes|Yes) ;; *) say "Nothing was changed."; exit 0 ;; esac
fi

# -------------------------------------------------------------- 3. get it
step "Getting Atlas"
if [ -n "$FROM" ]; then
    SRC="$(cd "$FROM" && pwd)"
else
    rm -rf "$WORK"; mkdir -p "$WORK"
    zip="$WORK/atlas.zip"
    if [ "$UNPINNED" = 1 ]; then
        curl -fsSL "$REPO_URL/archive/$REF.zip" -o "$zip"
    else
        read -r zip_url sha_url tag < <(curl -fsSL -H 'User-Agent: atlas-installer' "$API_URL" | "$PY" -c '
import json, sys
for r in json.load(sys.stdin):
    if r.get("tag_name", "").startswith("atlas-v") and not r.get("draft") and not r.get("prerelease"):
        a = {x["name"]: x["browser_download_url"] for x in r.get("assets", [])}
        z = [n for n in a if n.startswith("atlas-source-") and n.endswith(".zip")]
        if z and z[0] + ".sha256" in a:
            print(a[z[0]], a[z[0] + ".sha256"], r["tag_name"])
        break
') || true
        [ -n "${zip_url:-}" ] || fail "There is no published Atlas release with a fingerprint to check against, so I will not install. Re-run with --allow-unpinned to install from '$REF' without a check."
        say "  downloading release $tag"
        curl -fsSL "$zip_url" -o "$zip"
        want="$(curl -fsSL "$sha_url" | awk '{print tolower($1)}')"
        got="$(sha256sum "$zip" | awk '{print $1}')"
        if [ "${#want}" != 64 ] || [ "$got" != "$want" ]; then
            rm -f "$zip"
            fail "The download's SHA-256 ($got) does not match the published one ($want). It was deleted and nothing was installed."
        fi
        say "  SHA-256 matches the published fingerprint"
    fi
    "$PY" -m zipfile -e "$zip" "$WORK/unpacked"
    SRC="$(find "$WORK/unpacked" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
fi
[ -f "$SRC/jarvis-backend/jarvis_hud.py" ] || fail "$SRC has no jarvis-backend/jarvis_hud.py, so it is not an Atlas download."

# --------------------------------------------------------- 4. the backend
step "The backend folder and its packages"
if [ -f "$BACKEND/jarvis_hud.py" ]; then
    say "  already there: $BACKEND (not overwritten)"
else
    mkdir -p "$BACKEND"
    cp -R "$SRC/jarvis-backend/." "$BACKEND/"
    [ -f "$SRC/backend/jarvis-primary.Modelfile" ] && cp "$SRC/backend/jarvis-primary.Modelfile" "$BACKEND/"
    say "  copied to $BACKEND"
    # Five files of the published copy are finished here, before anything runs
    # (tools/finish_new_install.py says why). On a failure the main file goes,
    # so the next run starts from a new copy and not from a half-finished one.
    "$PY" "$SRC/tools/finish_new_install.py" --backend-path "$BACKEND" --apply || {
        rm -f "$BACKEND/jarvis_hud.py"
        fail "The backend's main files could not be finished. Read what is printed above, then run this again."
    }
fi
[ -x "$BACKEND/.venv/bin/python" ] || "$PY" -m venv "$BACKEND/.venv"
"$BACKEND/.venv/bin/python" -m pip install --quiet --require-hashes -r "$BACKEND/requirements.lock" \
    || fail "Installing the backend's Python packages failed. Read what pip printed above."
say "  packages installed (hash-checked)"

# ----------------------------------------------------------- 5. the model
step "The model"
if [ "$SKIP_MODELS" = 1 ]; then
    say "  skipped (--skip-models)"
else
    for m in "$MODEL" qwen3:8b; do
        if ollama list 2>/dev/null | awk '{print $1}' | grep -qx "$m"; then say "  already have $m"
        else ollama pull "$m" || fail "ollama pull $m failed. Check the internet connection, and that Ollama is running ('systemctl status ollama')."; fi
    done
    if ! ollama list 2>/dev/null | awk '{print $1}' | grep -q '^jarvis-primary'; then
        [ -f "$BACKEND/jarvis-primary.Modelfile" ] && ollama create jarvis-primary -f "$BACKEND/jarvis-primary.Modelfile" \
            || say "  note: the jarvis-primary model was not built (no Modelfile here); chat uses qwen3:8b directly"
    fi
fi

# --------------------------------------------------------- 6. the service
step "Starting Atlas with your session"
mkdir -p "$UNIT_DIR"
cat > "$UNIT_DIR/atlas-backend.service" <<UNIT
[Unit]
Description=Atlas backend (the assistant's brain, on this PC only)
After=network-online.target

[Service]
Type=simple
WorkingDirectory=$BACKEND
Environment=HF_HUB_DISABLE_TELEMETRY=1
Environment=DO_NOT_TRACK=1
Environment=ANONYMIZED_TELEMETRY=False
Environment=OLLAMA_NO_CLOUD=1
ExecStart=$BACKEND/.venv/bin/python jarvis_hud.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
UNIT
say "  wrote $UNIT_DIR/atlas-backend.service"

if [ "$LANES" = 1 ]; then
    OLLAMA_BIN="$(command -v ollama)"
    write_lane() {  # key port uuid
        cat > "$UNIT_DIR/atlas-ollama-$1.service" <<UNIT
[Unit]
Description=Atlas model lane '$1' (one Ollama pinned to one graphics card)

[Service]
Type=simple
Environment=OLLAMA_HOST=127.0.0.1:$2
Environment=CUDA_VISIBLE_DEVICES=$3
Environment=OLLAMA_VULKAN=0
Environment=OLLAMA_MAX_LOADED_MODELS=1
Environment=OLLAMA_KV_CACHE_TYPE=q8_0
Environment=OLLAMA_KEEP_ALIVE=-1
Environment=OLLAMA_NUM_PARALLEL=1
Environment=OLLAMA_NO_CLOUD=1
ExecStart=$OLLAMA_BIN serve
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
UNIT
        say "  wrote $UNIT_DIR/atlas-ollama-$1.service (127.0.0.1:$2, card ${3})"
    }
    write_lane everyday 11436 "${every_uuid// /}"
    write_lane coding 11435 "${code_uuid// /}"
fi

systemctl --user daemon-reload
if [ "$NO_START" = 1 ]; then
    say "  not started (--no-start). Start it with: systemctl --user enable --now atlas-backend"
else
    systemctl --user enable --now atlas-backend.service
    [ "$LANES" = 1 ] && systemctl --user enable --now atlas-ollama-everyday.service atlas-ollama-coding.service
    say "  started. See it with: systemctl --user status atlas-backend"
fi

step "Atlas is installed"
say "  Backend : $BACKEND"
say "  Model   : $MODEL"
say "  Open    : http://localhost:4719 in a browser on this PC"
say "  Token   : $BACKEND/.venv/bin/python $BACKEND/jarvis_token_store.py show   (type it into the phone app)"
say "  Desktop : the desktop app is not published for Linux yet; docs/INSTALL-LINUX.md says how to build it."
say "  Note    : the backend runs while you are signed in. To keep it running after you sign out:"
say "            loginctl enable-linger \"$USER\"   (your choice; this script does not change it)"
