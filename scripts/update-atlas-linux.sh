#!/usr/bin/env bash
# update-atlas-linux.sh - bring an Atlas backend on Linux up to the newest release.
#
# The Linux twin of scripts/update-jarvis.ps1's backend half, for a PC set up
# with scripts/install-atlas-linux.sh. In order:
#   1. look: the backend folder, its service, the newest release (nothing changed);
#   2. download the release and check its SHA-256 (refuses on a mismatch);
#   3. back up the backend folder (everything but its .venv) to a dated .tar.gz;
#   4. stop the service, copy the new files in, start it again.
# It never deletes a file from the backend folder, and it never overwrites
# your settings file, jarvis-framework.toml. Running it twice is safe.
#
#   bash scripts/update-atlas-linux.sh --print    plan only, nothing changed
#   bash scripts/update-atlas-linux.sh            do it (asks once first)
#
# Options: --print, --yes, --backend-path DIR, --from-folder DIR (an Atlas
# download already on disk), --allow-unpinned [--ref REF].
set -euo pipefail

REPO_URL="https://github.com/darknight11ish/Epic-Jarvis"
API_URL="https://api.github.com/repos/darknight11ish/Epic-Jarvis/releases?per_page=30"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
BACKEND="$DATA_HOME/atlas/backend"
WORK="$DATA_HOME/atlas/download"
BACKUPS="$DATA_HOME/atlas/backups"
PRINT=0; YES=0; FROM=""; UNPINNED=0; REF="main"

say()  { printf '%s\n' "$*"; }
step() { printf '\n== %s ==\n' "$*"; }
fail() { printf '\nFAIL  %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
    case "$1" in
        --print) PRINT=1 ;;
        --yes) YES=1 ;;
        --backend-path) BACKEND="${2:?--backend-path needs a folder}"; shift ;;
        --from-folder) FROM="${2:?--from-folder needs a folder}"; shift ;;
        --allow-unpinned) UNPINNED=1 ;;
        --ref) REF="${2:?--ref needs a name}"; shift ;;
        -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
        *) fail "I do not know the option '$1'. Run with --help to see the list." ;;
    esac
    shift
done

step "Looking (nothing is changed)"
[ "$(uname -s)" = "Linux" ] || fail "This script is for Linux. On Windows use scripts/update-jarvis.ps1."
[ -f "$BACKEND/jarvis_hud.py" ] || fail "There is no Atlas backend at $BACKEND. Install it first with scripts/install-atlas-linux.sh, or pass --backend-path."
[ -x "$BACKEND/.venv/bin/python" ] || fail "$BACKEND has no .venv, so it was not set up by install-atlas-linux.sh. Nothing was changed."
say "  backend  : $BACKEND"
SERVICE=0
if command -v systemctl >/dev/null 2>&1 && systemctl --user cat atlas-backend.service >/dev/null 2>&1; then
    SERVICE=1; say "  service  : atlas-backend.service ($(systemctl --user is-active atlas-backend.service 2>/dev/null || true))"
else
    say "  service  : none found - stop Atlas yourself before updating, and start it after"
fi
if [ -n "$FROM" ]; then say "  source   : the folder $FROM"
elif [ "$UNPINNED" = 1 ]; then say "  source   : $REPO_URL/archive/$REF.zip (WARNING: NOT checked against a fingerprint)"
else say "  source   : the newest published Atlas release, checked against its SHA-256"; fi
say "  backup   : $BACKUPS/backend-<date>.tar.gz (the folder without its .venv)"
say "  kept     : jarvis-framework.toml and every file the release does not carry"
[ "$PRINT" = 1 ] && { say ""; say "PRINT mode: nothing was changed."; exit 0; }
if [ "$YES" != 1 ]; then
    printf '\nUpdate now? Atlas stops for a minute. [y/N] '
    read -r answer
    case "$answer" in y|Y|yes|Yes) ;; *) say "Nothing was changed."; exit 0 ;; esac
fi

step "Getting the new version"
PY="$BACKEND/.venv/bin/python"
if [ -n "$FROM" ]; then
    SRC="$(cd "$FROM" && pwd)"
else
    rm -rf "$WORK"; mkdir -p "$WORK"; zip="$WORK/atlas.zip"
    if [ "$UNPINNED" = 1 ]; then
        curl -fsSL "$REPO_URL/archive/$REF.zip" -o "$zip"
    else
        read -r zip_url sha_url tag < <(curl -fsSL -H 'User-Agent: atlas-updater' "$API_URL" | "$PY" -c '
import json, sys
for r in json.load(sys.stdin):
    if r.get("tag_name", "").startswith("atlas-v") and not r.get("draft") and not r.get("prerelease"):
        a = {x["name"]: x["browser_download_url"] for x in r.get("assets", [])}
        z = [n for n in a if n.startswith("atlas-source-") and n.endswith(".zip")]
        if z and z[0] + ".sha256" in a:
            print(a[z[0]], a[z[0] + ".sha256"], r["tag_name"])
        break
') || true
        [ -n "${zip_url:-}" ] || fail "No published release with a fingerprint was found, so nothing was changed. --allow-unpinned updates from '$REF' without a check."
        say "  downloading release $tag"
        curl -fsSL "$zip_url" -o "$zip"
        want="$(curl -fsSL "$sha_url" | awk '{print tolower($1)}')"
        got="$(sha256sum "$zip" | awk '{print $1}')"
        if [ "${#want}" != 64 ] || [ "$got" != "$want" ]; then
            rm -f "$zip"; fail "The download's SHA-256 does not match the published one. It was deleted and nothing was changed."
        fi
        say "  SHA-256 matches"
    fi
    "$PY" -m zipfile -e "$zip" "$WORK/unpacked"
    SRC="$(find "$WORK/unpacked" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
fi
[ -f "$SRC/jarvis-backend/jarvis_hud.py" ] || fail "$SRC is not an Atlas download (no jarvis-backend/jarvis_hud.py). Nothing was changed."

step "Backing up"
mkdir -p "$BACKUPS"
backup="$BACKUPS/backend-$(date +%Y-%m-%d-%H%M%S).tar.gz"
tar -czf "$backup" --exclude=./.venv -C "$BACKEND" .
say "  saved $backup"

step "Updating"
[ "$SERVICE" = 1 ] && systemctl --user stop atlas-backend.service
# Copy every file the release carries, except the settings file when one exists.
( cd "$SRC/jarvis-backend" && find . -type f ! -path './__pycache__/*' -print0 ) |
while IFS= read -r -d '' f; do
    if [ "$f" = "./jarvis-framework.toml" ] && [ -f "$BACKEND/jarvis-framework.toml" ]; then continue; fi
    mkdir -p "$BACKEND/$(dirname "$f")"
    cp -p "$SRC/jarvis-backend/$f" "$BACKEND/$f"
done
[ -f "$SRC/backend/jarvis-primary.Modelfile" ] && cp "$SRC/backend/jarvis-primary.Modelfile" "$BACKEND/"
"$PY" -m pip install --quiet --require-hashes -r "$BACKEND/requirements.lock" \
    || { [ "$SERVICE" = 1 ] && systemctl --user start atlas-backend.service; fail "Installing the new packages failed. The files are updated; to go back: tar -xzf $backup -C $BACKEND"; }
[ "$SERVICE" = 1 ] && systemctl --user start atlas-backend.service

step "Done"
say "  Atlas is updated. Your settings file was left as it was."
say "  To go back: stop Atlas, then  tar -xzf $backup -C $BACKEND"
