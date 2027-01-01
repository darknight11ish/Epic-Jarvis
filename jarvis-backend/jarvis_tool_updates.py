"""jarvis_tool_updates.py - "Check for tool updates", on request: is each
Python package, Rust building block and pinned GitHub-hosted tool Atlas is
built from still the newest version, or is a newer one out.

NEW MODULE, shipped whole. tool-updates.patch adds one call at start-up,
`install(Handler, ...)` (the same shape as jarvis_news.py, jarvis_media.py
and jarvis_stop_all.py), which answers GET /api/tool_updates and POST
/api/tool_updates/check. docs/JARVIS-API.md section 53; backend/README.md
"Checking for tool updates".

THE OWNER'S REQUEST (asked directly, not from the feasibility backlog):
"a feature that allows me to run it on request that looks for updates of
current tools that are integrated into Atlas already (through GitHub)."

REPORT ONLY - NEVER AN UPDATE ITSELF
This never runs `pip install`, `cargo update`, or anything else that changes
a file (the house rule the feasibility audit's I92 already wrote down for
Windows' own `winget` updates, not built yet: "Updating stays a line the
owner runs; never 'update all'"). It lists what is outdated and the exact
command to run - `py -3 -m pip install --upgrade <name>` or
`cargo update -p <name>` - and stops there. It never says "vulnerable" or
anything about safety: that is `tools/check_python_advisories.py`'s job (a
different check, already built); this is purely "is it current".

ONE APPROVAL CARD, EVER - THEN NEVER AGAIN
This is a new named way out of the PC (docs/ARCHITECTURE.md section 4): it
calls PyPI, crates.io and (if `GITHUB_TOOLS` below is ever non-empty)
GitHub's API, over the internet. The owner decided: ask with a card the
FIRST time this check is ever run; once approved, `tool_updates.json` in the
Atlas settings folder remembers it (`{"approved": true, "changed": epoch}`)
and every later run skips the card - the shape
`jarvis_asks_first.loosen_what_asks_first` uses for "ask once, remember the
answer, never ask that same thing again", simplified: there is no ON/OFF
here, only ever-approved-or-not, so there is no withdraw-a-waiting-card race
to guard (nothing here can be turned back off from either app). What leaves
the PC, ever: package and crate NAMES and PINNED VERSION NUMBERS only -
never a file path, never anything about the owner. Nothing here opens a
socket in anything read-only; the check itself only runs after a person's
yes, from `request_check`'s own gate call.

WHAT IS CHECKED, AND WHY
1. Python packages - `backend/requirements.lock` (the SAME hash-locked file
   `tools/check_python_advisories.py` already parses, copied beside
   `jarvis_hud.py` by `apply-patches.ps1` for this purpose) names every
   pinned package. For each one, the version actually installed in THIS
   Python process (`importlib.metadata.version`, standard library) is
   compared against PyPI's own `.../pypi/<name>/json` `info.version` - the
   real installed version, not merely the lock file's, because
   `apply-patches.ps1` installs from `requirements.txt` (`>=`), not the
   hash-locked file (a known, documented gap - `requirements.lock`'s own
   header says "NOT YET what scripts/apply-patches.ps1 installs from"), so
   the two can already disagree. The lock is only where the LIST of names
   comes from; when a package cannot be found installed at all (this
   process is not the real backend, or it was never installed), its pinned
   lock version is shown instead, said plainly.
2. Rust crates - `jarvis-desktop/src-tauri/Cargo.lock` (NOT `Cargo.toml` -
   the lock file has the exact resolved versions actually built), copied
   beside `jarvis_hud.py` as `rust-crates.lock` for the same reason as
   above (this backend module has no other way to reach a file in a
   different part of the repository on the owner's PC). Every `[[package]]`
   entry whose `source` is the crates.io registry is checked against
   `https://crates.io/api/v1/crates/<name>`'s `max_stable_version` (or
   `newest_version` if a crate has never had a stable release). The one
   package with no `source` at all is `jarvis-desktop` itself (a local
   path, not a downloaded crate) and is skipped.
3. GitHub-hosted tools, hand-installed (never through pip or cargo),
   PINNED TO A SPECIFIC RELEASE - `GITHUB_TOOLS` below, checked against
   `GET https://api.github.com/repos/<owner>/<repo>/releases/latest`
   (unauthenticated, 60 requests an hour; a 403/429 becomes one WARN line
   in the report, never a crash).

4. Evidence for one update card (ADDED 2026-10-23, audit Part 4 item 1).
   The owner's chosen policy is "one update per approval card", so every
   row that is OUTDATED also carries the facts a card would show, without
   changing any key that was already there:
   * `target` - the exact version that would be installed (the same string
     as `latest`, named so a card never shows "latest" with no version).
   * `pinned_line` - Python only: the exact `requirements.lock` line a
     Python update would replace, e.g. `filelock==4.0.0` (a marker such as
     `; python_full_version >= '3.11'` is kept; hashes are not part of it).
   * `released` - the release's own upload date, `YYYY-MM-DD`.
   * `age_days` - whole days between that date and `clock()`.
   * `eligible_after_7_days` - true only when `age_days >= 7` (the owner's
     seven-day wait); false under seven days; **null when the release date
     is unknown - never guessed**.
   * `bump` - `"patch"`, `"minor"`, `"major"` or `"unknown"`, from the
     current version to `target`.
   * `advisories` - Python only: the advisory ids PyPI lists for the
     version currently pinned (`vulnerabilities[].id` from
     `https://pypi.org/pypi/<name>/<current-version>/json`, the same API
     `tools/check_python_advisories.py` reads; withdrawn ones left out, as
     it leaves them out). An EMPTY list means only "PyPI listed no
     advisory for it" - not a statement that none exists. A failed
     advisory read is `null` with the reason in that row's `note`, never a
     crash. Rust rows carry `advisories: null` with the note "Rust crates
     are not checked for advisories" - crates.io has no advisory list this
     module reads, and inventing one would be worse than saying so.
   The release date costs no extra request: `/pypi/<name>/json` already
   answers the newest version and that release's upload time, and the
   crates.io answer already carries `versions[].created_at`. The advisory
   list is ONE extra PyPI request per outdated Python package (same
   `pypi.org` host); no other host is contacted, and none of this applies
   anything.

GITHUB TOOLS: WHY THE LIST BELOW IS EMPTY TODAY
The brief's own two candidates were checked against the real docs, and
neither actually fits this shape, so nothing is hand-written here as a
guess:
  * **Everything / `es.exe` (voidtools)** is NOT integrated into Atlas at
    all - `backend/README.md` ("Owner steps") and `docs/JARVIS-API.md`
    section 35.6 both say so plainly: "'Where's that file?' does not use
    Everything (`es.exe`)... it is a separate program to install and keep
    updated, and it could not be tried here." (It is feasibility idea I39,
    queued, not built.) There is nothing installed to check the version of.
  * **colibri** (`JustVugg/colibri`, the big model's engine) IS integrated,
    but `docs/BIG-MODEL.md` step 1 tells the owner to download "the newest
    release" every time, by design - there is no PINNED version to compare
    against; it is always current by construction. Comparing it to
    "GitHub's latest release" would always say "up to date" and add
    nothing a real check could ever catch.
  * **livekit-wakeword** (`livekit/livekit-wakeword`, the "hey Atlas"
    detector's optional training step) IS integrated and IS pinned - but to
    a COMMIT (`95448a7559c453fcd87645bd67b247ffb45f85b0`,
    `backend/README.md`, "Train my voice"), not a named release. GitHub's
    `/releases/latest` says nothing about whether a commit pin is behind:
    a repo can cut releases on a branch the pinned commit never touches, or
    have no releases at all. Checking it against "the latest release"
    would be comparing two different things and could tell the owner
    something false with a confident-sounding number attached to it, so it
    is left out rather than guessed at.
Sherpa-onnx's and openWakeWord's model-weight downloads (also from GitHub
releases) are deliberately NOT here either: they are pip-installed
(sherpa-onnx) or SHA-256 hash-pinned data files whose whole point is that
they do NOT quietly follow "the latest" (the voice upgrades are "each
measured before it replaces anything", CLAUDE.md, 2026-09-26) - a plain
version-bump suggestion for one of these would be actively wrong advice.
Add a real one here as a `GithubTool(name, "owner/repo", pinned, where)`
tuple entry once one exists; the checking code below already handles it,
tested with a fake entry injected (`test_tool_updates.py`).

STANDARD LIBRARY ONLY. `urllib.request`, `json`, `importlib.metadata` -
matching `tools/check_python_advisories.py`'s own house style. Nothing here
adds a new Python or npm dependency.

    python3 test_tool_updates.py
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

try:
    import tomllib as _toml
except ModuleNotFoundError:  # pragma: no cover - Python before 3.11
    try:
        import tomli as _toml  # type: ignore
    except ModuleNotFoundError:
        _toml = None  # type: ignore

try:
    import importlib.metadata as _im
except ImportError:  # pragma: no cover - Python before 3.8
    _im = None  # type: ignore

PATH = "/api/tool_updates"
CHECK_ROUTE = "/api/tool_updates/check"
ACTION = "check_tool_updates"

# ---------------------------------------------------------------------------
#   Words both apps show - desktop only, CLAUDE.md's standing rule against
#   deep config/dev tooling on the phone (docs/ARCHITECTURE.md section 8)
# ---------------------------------------------------------------------------

TITLE = "Check for tool updates"
DETAIL = ("Atlas can look up whether the Python packages, the Rust building blocks and any "
          "pinned GitHub-hosted tool it is built from have a newer version out. It only "
          "reports - it never installs or changes anything itself; it shows the exact command "
          "to run yourself. The first time you run this, Atlas asks once, because it means "
          "reaching the websites that publish them (PyPI for Python, crates.io for Rust, and "
          "GitHub) over the internet; after that one yes it never asks again.")
MISSING = "Your PC's Atlas cannot check for tool updates yet - run apply-patches.ps1 on this PC."
BUTTON_LABEL = "Check for tool updates"
WAITING = "Waiting for your yes on the approval card."

CARD = "\n".join([
    "Let Atlas check for tool updates?",
    "",
    "Atlas will ask three services, on the open internet, which version of each tool it is "
    "built from is newest: PyPI (pypi.org) for its Python packages, crates.io for the Rust "
    "building blocks in Atlas Desktop, and GitHub (api.github.com) for any pinned tool "
    "installed from there. Only a tool or package's NAME and the version number it is pinned "
    "to are ever sent - never a file path, a folder name, or anything about you.",
    "",
    "This only reports. Atlas never installs, upgrades or changes a file by itself - it "
    "shows you the exact command to run yourself, and stops there.",
    "",
    "This is the only time you are asked: once you say yes, later checks (the same button) "
    "never raise this card again.",
    "",
    "If you did not just do this, say no.",
    "",
    "If you say no: nothing is checked, and nothing changes.",
])

#: How the last card went, in words the apps show.
LAST_WORDS = {
    "approved": "You said yes. Atlas is checking now, and will not ask again.",
    "denied": "The card was turned down, so nothing was checked.",
    "timed_out": "Nobody answered the card in time, so nothing was checked.",
    "refused": "Your PC's settings do not let this be approved, so nothing was checked.",
    "failed": "It was approved, but the setting could not be saved, so it may ask again next "
              "time.",
}

# ---------------------------------------------------------------------------
#   The GitHub tools registry - see the module docstring for why this is
#   empty today, and how to add a real one later.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GithubTool:
    """One hand-installed, GitHub-released tool pinned to a fixed version."""
    name: str        # plain words for the report, e.g. "Everything (es.exe)"
    repo: str        # "owner/repo"
    pinned: str      # the version/tag named in the docs today
    where: str       # which doc names the pin, e.g. "docs/BIG-MODEL.md"


#: Empty by design - see "GITHUB TOOLS: WHY THE LIST BELOW IS EMPTY TODAY"
#: in the module docstring. A maintainer adds one entry here when a real
#: one exists; nothing else in this module needs to change.
GITHUB_TOOLS: tuple = ()

GITHUB_TOOLS_NOTE = ("No hand-installed tool pinned to one fixed GitHub release is checked "
                      "yet. Everything (es.exe) is not actually used by Atlas today; colibri "
                      "always installs \"the newest release\", so there is no pinned version "
                      "to compare; livekit-wakeword is pinned to a commit, not a release, which "
                      "this check cannot honestly compare against \"the latest release\". See "
                      "jarvis_tool_updates.py's own notes for the full reasoning.")

# ---------------------------------------------------------------------------
#   EVERYTHING ELSE ATLAS IS BUILT FROM (2026-12-20). The two lock files cover
#   Python and Rust. These three lists name the rest, so the report and chat can
#   say what is NOT checked instead of leaving it out. test_tool_updates_tracked.py
#   fails when a project is credited in THIRD-PARTY-NOTICES.txt, or a desktop or
#   phone library is added, without a line here.
# ---------------------------------------------------------------------------

#: Credited in THIRD-PARTY-NOTICES.txt: code, models, fonts, or a borrowed idea.
GITHUB_PROJECTS: tuple = (
    "AWeirdDev/flights",
    "Automattic/harper",
    "browser-use/browser-use",
    "RikkaApps/Shizuku",
    "RikkaApps/Shizuku-API",
    "cadsondemak/Chakra-Petch",
    "cjpais/Handy",
    "coddingtonbear/obsidian-local-rest-api",
    "cyanheads/obsidian-mcp-server",
    "dakidarts/dark-radar",
    "debpalash/VoiceStudio",
    "deedy5/ddgs",
    "droidrun/mobilerun",
    "dscripka/openWakeWord",
    "espeak-ng/espeak-ng",
    "esphome/micro-wake-word-models",
    "ethz-spylab/agentdojo",
    "gary23w/f-ck_data_brokers",
    "getzep/graphiti",
    "ggml-org/llama.cpp",
    "GiggleWang/MobileAgent-Android",
    "GitHub30/winocr",
    "gitleaks/gitleaks",
    "google/fonts",
    "google-ai-edge/LiteRT-LM",
    "h4ckf0r0day/obscura",
    "HKUDS/LightRAG",
    "huggingface/huggingface_hub",
    "huggingface/tokenizers",
    "IBM/plex",
    "jdepoix/youtube-transcript-api",
    "josch/img2pdf",
    "k2-fsa/sherpa-onnx",
    "k2-fsa/ZipVoice",
    "KevinAHM/pocket-tts-onnx-export",
    "KoljaB/stream2sentence",
    "kyutai-labs/pocket-tts",
    "kyutai-labs/unmute",
    "leon-ai/leon",
    "liamcain/obsidian-daily-notes-interface",
    "livekit/livekit-wakeword",
    "m4rc1e/Chakra-Petch",
    "met4citizen/HeadTTS",
    "met4citizen/TalkingHead",
    "adaptech-cz/Tesseract4Android",
    "microsoft/markitdown",
    "microsoft/onnxruntime",
    "microsoft/playwright-python",
    "microsoft/presidio",
    "microsoft/UFO",
    "miqdadbadjuber/anti-slop",
    "moeru-ai/airi",
    "morluto/rea",
    "mrdoob/three.js",
    "OHF-Voice/pymicro-wakeword",
    "ollama/ollama",
    "onnx/onnx",
    "open-spaced-repetition/py-fsrs",
    "openai/skills",
    "OpenBMB/MiniCPM-V",
    "orailnoor/cross-platform-llm-client",
    "orangeduck/Spring-It-On",
    "pikepdf/pikepdf",
    "pipecat-ai/smart-turn",
    "pixiv/ChatVRM",
    "punitarani/fli",
    "puppeteer/puppeteer",
    "pywinrt/pywinrt",
    "rhasspy/piper",
    "rhasspy/pymicro-features",
    "rsms/inter",
    "snakers4/silero-vad",
    "snap-research/locomo",
    "supermemoryai/supermemory",
    "SWivid/F5-TTS",
    "techjarves/Mobile-Harness",
    "thewh1teagle/espeakng-loader",
    "undercasetype/Fraunces",
    "usefulsensors/moonshine",
    "vectorize-io/hindsight",
    "Vinzent03/obsidian-advanced-uri",
    "wenet-e2e/wespeaker",
    "xiaowu0162/LongMemEval",
)


#: jarvis-desktop/package.json.
DESKTOP_LIBRARIES: tuple = (
    "@tauri-apps/cli",
    "typescript",
)


#: jarvis-client/app/build.gradle.kts.
PHONE_LIBRARIES: tuple = (
    "androidx.activity:activity-compose",
    "androidx.biometric:biometric",
    "androidx.camera:camera-camera2",
    "androidx.camera:camera-lifecycle",
    "androidx.camera:camera-view",
    "androidx.compose.foundation:foundation",
    "androidx.compose.material3:material3",
    "androidx.compose.ui:ui",
    "androidx.compose.ui:ui-graphics",
    "androidx.compose:compose-bom",
    "androidx.core:core-ktx",
    "androidx.fragment:fragment",
    "androidx.glance:glance",
    "androidx.glance:glance-appwidget",
    "androidx.health.connect:connect-client",  # APPLE-WATCH-BRIDGE
    "androidx.lifecycle:lifecycle-runtime-compose",
    "androidx.lifecycle:lifecycle-runtime-ktx",
    "androidx.startup:startup-runtime",
    "androidx.work:work-runtime-ktx",
    "com.google.ai.edge.litertlm:litertlm-android",
    "com.google.zxing:core",
    "com.microsoft.onnxruntime:onnxruntime-android",
    "com.squareup.okhttp3:okhttp",
    "com.squareup.okio:okio",
    "cz.adaptech.tesseract4android:tesseract4android",
    "dev.rikka.shizuku:api",       # "Close apps" (2026-12-31)
    "dev.rikka.shizuku:provider",
    "org.jetbrains.kotlinx:kotlinx-coroutines-android",
    "org.jetbrains.kotlinx:kotlinx-serialization-json",
)


# ---------------------------------------------------------------------------
#   What is read, and the gate - replaceable, so the tests open nothing
# ---------------------------------------------------------------------------


def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def settings_path() -> Path:
    return _config_dir() / "tool_updates.json"


def _tier(action: str) -> str:
    try:
        return str(fw.action_tier(action)) if fw is not None else "ask"
    except Exception:
        return "ask"


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-tool-updates-card", daemon=True).start()


def _audit(event: str, detail: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


def _lockdown_on() -> bool:
    """Lockdown (jarvis_asks_first.py): False without that module; if it
    cannot be read, True - the card is shown rather than skipped."""
    try:
        import jarvis_asks_first
    except Exception:
        return False
    try:
        return bool(jarvis_asks_first.lockdown_on())
    except Exception:
        return True


def _person_said_yes(v) -> bool:
    if getattr(v, "allowed", False) is not True:
        return False
    outcome = getattr(v, "outcome", None)
    if outcome is not None:
        return outcome == "approved" and getattr(v, "tier", "ask") == "ask"
    return getattr(v, "tier", None) == "ask"


# ---------------------------------------------------------------------------
#   The one persisted flag: has the owner ever said yes?
# ---------------------------------------------------------------------------

_S_LOCK = threading.Lock()


def approved() -> bool:
    """No file, an unreadable file, damaged JSON, or anything but a literal
    `true`: not approved (fails closed - a damaged file must never skip the
    one card this feature is built around)."""
    with _S_LOCK:
        try:
            raw = settings_path().read_text(encoding="utf-8")
        except OSError:
            return False
    try:
        doc = json.loads(raw)
        return isinstance(doc, dict) and doc.get("approved") is True
    except Exception:
        return False


def _read_flags() -> dict:
    with _S_LOCK:
        try:
            doc = json.loads(settings_path().read_text(encoding="utf-8"))
        except Exception:
            return {}
    return doc if isinstance(doc, dict) else {}


def _set_flag(key: str) -> None:
    """Writes `key: true`, keeping every other flag already saved. Written
    only by an approved card."""
    with _S_LOCK:
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(doc, dict):
                doc = {}
        except Exception:
            doc = {}
        doc[key] = True
        doc["changed"] = time.time()
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(doc), encoding="utf-8")
        os.replace(tmp, p)


def _set_approved() -> None:
    """Written only by an approved card - see request_check()."""
    _set_flag("approved")


def models_approved() -> bool:
    """Has the owner ever said yes to asking Ollama's own model library
    (registry.ollama.ai) which version of an installed model is newest?
    Fails closed, like approved()."""
    return _read_flags().get("models_approved") is True


def _set_models_approved() -> None:
    _set_flag("models_approved")


# ---------------------------------------------------------------------------
#   Fetching - stdlib only, one User-Agent per service naming this tool as
#   local and non-commercial - a name of its own, not a bare HTTP library's,
#   as crates.io's data-access policy asks. It used to add the owner's own
#   GitHub address as a contact; the card promises "never ... anything
#   about you", and that address named the owner to three services on every
#   check, together with their internet address (security/privacy audit,
#   2026-09-27). Checked that day: crates.io answers this User-Agent
#   (HTTP 200 for /api/v1/crates/serde); its policy text was not re-read.
#   Nothing here is called from a read-only path: only run_check() (itself
#   only reached after a person's yes) opens a socket.
# ---------------------------------------------------------------------------

_PYPI_UA = "Atlas-tool-update-check/1 (local, non-commercial)"
_CRATES_UA = "Atlas-tool-update-check/1 (local, non-commercial)"
_GITHUB_UA = "Atlas-tool-update-check/1 (local, non-commercial)"
_TIMEOUT = 20.0


class GithubRateLimited(Exception):
    """GitHub's unauthenticated 60/hour limit was hit (403 or 429). Caught
    by _github_group and turned into one WARN line, never a crash."""


#: With no internet, several hundred lookups would each fail, wait and retry:
#: "Checking now" for many minutes. After this many in a row that never reached
#: a server, the rest of the run gives up at once. Any answer resets it, and so
#: does the start of the next check.
NO_NETWORK_AFTER = 5
_NET_FAILS = [0]


def _get_json(url: str, *, user_agent: str, accept: str = "application/json",
              attempts: int = 2) -> dict:
    if _NET_FAILS[0] >= NO_NETWORK_AFTER:
        raise urllib.error.URLError("no network")
    req = urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept": accept})
    last: Optional[BaseException] = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:
                body = json.loads(r.read().decode("utf-8"))
            _NET_FAILS[0] = 0
            return body
        except urllib.error.HTTPError as exc:
            _NET_FAILS[0] = 0
            if exc.code == 404:
                raise
            last = exc
        except Exception as exc:  # a network hiccup: try once more
            last = exc
        if attempt + 1 < attempts:
            time.sleep(1.5 * (attempt + 1))
    if not isinstance(last, urllib.error.HTTPError):
        _NET_FAILS[0] += 1
    raise last  # type: ignore[misc]


def _default_pypi_fetch(url: str) -> dict:
    return _get_json(url, user_agent=_PYPI_UA)


def _default_crates_fetch(url: str) -> dict:
    return _get_json(url, user_agent=_CRATES_UA)


def _default_github_fetch(url: str) -> dict:
    return _get_json(url, user_agent=_GITHUB_UA, accept="application/vnd.github+json")


def _problem_words(exc: BaseException) -> str:
    """A network problem, in one short, plain sentence - never a stack trace,
    never the raw exception text (which could quote a URL oddly)."""
    if isinstance(exc, GithubRateLimited):
        return str(exc)
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code in (403, 429):
            return "rate-limited right now - try again later"
        if exc.code == 404:
            return "not found there any more"
        return f"the server answered with an error ({exc.code})"
    if isinstance(exc, urllib.error.URLError):
        return "could not be reached (no network, or it is down)"
    s = str(exc).strip() or type(exc).__name__
    return s[:200]


def _pypi_version(data) -> str:
    v = (data.get("info") or {}).get("version") if isinstance(data, dict) else None
    if not isinstance(v, str) or not v:
        raise ValueError("PyPI's answer had no version in it")
    return v


def _pypi_info(name: str, *, fetch: Optional[Callable] = None) -> dict:
    """The whole `/pypi/<name>/json` answer. Its `info.version` is the newest
    version; its `urls` (and the `releases` map) carry that release's own
    upload time, so the 7-day evidence needs no second request per package."""
    fetch = fetch or _default_pypi_fetch
    url = f"https://pypi.org/pypi/{urllib.parse.quote(name)}/json"
    data = fetch(url)
    _pypi_version(data)  # raises the same plain ValueError on a bad answer
    return data


def _pypi_latest(name: str, *, fetch: Optional[Callable] = None) -> str:
    return _pypi_version(_pypi_info(name, fetch=fetch))


def _crates_info(name: str, *, fetch: Optional[Callable] = None) -> dict:
    """The newest version of a crate and that version's own release date.

    `/api/v1/crates/<name>` already carries every version's `created_at`, so
    the card's release-date evidence costs no extra request. `released` is
    the raw timestamp string or None - `_iso_day` below normalises it."""
    fetch = fetch or _default_crates_fetch
    url = f"https://crates.io/api/v1/crates/{urllib.parse.quote(name)}"
    data = fetch(url)
    crate = (data.get("crate") or {}) if isinstance(data, dict) else {}
    v = crate.get("max_stable_version") or crate.get("newest_version")
    if not isinstance(v, str) or not v:
        raise ValueError("crates.io's answer had no version in it")
    released = None
    versions = (data.get("versions") or []) if isinstance(data, dict) else []
    for entry in versions:
        if isinstance(entry, dict) and entry.get("num") == v:
            raw = entry.get("created_at")
            released = raw if isinstance(raw, str) else None
            break
    return {"latest": v, "released": released}


def _crates_latest(name: str, *, fetch: Optional[Callable] = None) -> str:
    return str(_crates_info(name, fetch=fetch)["latest"])


def _github_latest_release(repo: str, *, fetch: Optional[Callable] = None) -> str:
    fetch = fetch or _default_github_fetch
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    try:
        data = fetch(url)
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise GithubRateLimited(
                "GitHub's API is rate-limited right now (60 checks an hour with no sign-in) "
                "- try again in a while") from exc
        raise
    tag = data.get("tag_name") if isinstance(data, dict) else None
    if not isinstance(tag, str) or not tag:
        raise ValueError("GitHub's answer had no release tag in it")
    return tag


def _installed_version(dist_name: str) -> Optional[str]:
    """The version really installed in THIS Python process, by distribution
    name (never the import name) - `None` when it cannot be found, so the
    caller falls back to the lock file's own pinned version."""
    if _im is None:
        return None
    try:
        return _im.version(dist_name)
    except Exception:
        return None


def _version_key(v: str) -> tuple:
    """A loose, digits-only sort key - good enough to say "is a newer
    number out", not a real PEP 440/semver comparison (adding a library for
    that is against this module's stdlib-only rule, and a friendly "is it
    current" hint does not need one). A version with no digits sorts as
    (0,), so it never looks newer than a real one."""
    parts = re.findall(r"\d+", v or "")
    return tuple(int(p) for p in parts) if parts else (0,)


def _iso_day(raw) -> Optional[str]:
    """A release timestamp from PyPI or crates.io as `YYYY-MM-DD`.

    Accepts a full ISO 8601 timestamp (with `Z` or an offset) and a bare
    date; anything else is None - the card's wait evidence must never be a
    guessed date."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    return moment.astimezone(datetime.timezone.utc).date().isoformat()


def _pypi_release_day(data, version: str) -> Optional[str]:
    """The upload date of the newest release from `/pypi/<name>/json`.

    The spec prefers `urls[].upload_time_iso_8601` and falls back to
    `releases[version][0].upload_time_iso_8601`; older payloads carry
    `upload_time` instead, which is the same fact. All files of one release
    share its date, so the first answer is used."""
    if not isinstance(data, dict):
        return None
    for entry in data.get("urls") or []:
        if isinstance(entry, dict):
            day = _iso_day(entry.get("upload_time_iso_8601") or entry.get("upload_time"))
            if day:
                return day
    releases = data.get("releases")
    if isinstance(releases, dict) and isinstance(releases.get(version), list):
        for entry in releases[version]:
            if isinstance(entry, dict):
                day = _iso_day(entry.get("upload_time_iso_8601") or entry.get("upload_time"))
                if day:
                    return day
    return None


def _age_days(released: Optional[str], clock: Callable[[], float]) -> Optional[int]:
    """Whole days between a `YYYY-MM-DD` release date (midnight UTC) and now.

    None when the date is unknown; a future date reads as a negative age,
    which is honest and simply not eligible yet."""
    if not released:
        return None
    try:
        day = datetime.date.fromisoformat(released)
    except ValueError:
        return None
    then = datetime.datetime.combine(day, datetime.time.min,
                                     tzinfo=datetime.timezone.utc).timestamp()
    return int((clock() - then) // 86400)


def _bump_kind(current: str, target: str) -> str:
    """`"patch"`, `"minor"`, `"major"` or `"unknown"` between two versions.

    Digits are compared position by position (major, then minor, then
    patch). Two special cases, because the plain comparison misled the card:
    a version that starts with 0 has no promise of compatibility, so a change
    in its second number is `"major"`; and a version that starts with a year
    (2026.11.20) is a date, so the size of the change is `"unknown"` unless
    only the last part moved. It is only ever a label, never a decision."""
    old = [int(p) for p in re.findall(r"\d+", str(current or ""))]
    new = [int(p) for p in re.findall(r"\d+", str(target or ""))]
    if not old or not new:
        return "unknown"
    part = lambda v, i: v[i] if i < len(v) else 0
    changed = next((i for i in (0, 1, 2) if part(old, i) != part(new, i)), None)
    if changed is None:
        return "unknown"
    if changed < 2 and old[0] >= 2000 and new[0] >= 2000:
        return "unknown"
    if changed == 1 and old[0] == 0 and new[0] == 0:
        return "major"
    return ("major", "minor", "patch")[changed]


#: How big a change is, in words a person can act on. Shown on the Settings
#: page, on every update card and in chat.
RISK_WORDS = {
    "major": ("Big version jump. Its maker may have changed or removed things, so part of "
              "Atlas could stop working."),
    "minor": ("Medium change. It mostly adds things, but now and then something behaves "
              "differently."),
    "patch": "Small fix. Usually safe.",
    "unknown": ("The version numbers do not say how big this change is, so treat it as a "
                "big one."),
}
RUST_RISK_WORDS = ("It is built into the desktop app, so nothing changes until the app "
                   "itself is rebuilt and updated.")
MODEL_RISK_WORDS = ("Ollama keeps no copy of the old version, so this cannot be undone. "
                    "The new one may answer differently or need more graphics memory.")


def is_big(item: dict) -> bool:
    """An update worth a warning: a big or unknown-size jump, a new security
    problem in the newer version, or a release its maker withdrew."""
    return (item.get("bump") in ("major", "unknown") or bool(item.get("target_advisories"))
            or item.get("yanked") is True or bool(item.get("needs_code_change")))


def risk_words(item: dict) -> str:
    """The plain-language risk of one outdated row. Only what the row's own
    facts support - never a claim that something is safe to install."""
    words = [RISK_WORDS.get(str(item.get("bump")), RISK_WORDS["unknown"])]
    if item.get("advisories"):
        n = len(item["advisories"])
        words.append(f"The version you have now has {n} known security "
                     f"problem{'s' if n != 1 else ''}, so updating is worth it.")
    if item.get("target_advisories"):
        words.append("Warning: the newer version also has a known security problem.")
    if item.get("yanked") is True:
        words.append("Warning: its maker has withdrawn this release.")
    return " ".join(words)


def _pypi_advisory_ids(name: str, version: str, *,
                       fetch: Optional[Callable] = None) -> list:
    """Advisory ids PyPI lists for ONE pinned release, withdrawn left out.

    The same route `tools/check_python_advisories.py` reads
    (`/pypi/<name>/<version>/json` -> `vulnerabilities[].id`). An empty list
    means only "PyPI listed no advisory for it" - never a claim that none
    exists. The caller turns a failure into that row's note, not a raise."""
    fetch = fetch or _default_pypi_fetch
    url = (f"https://pypi.org/pypi/{urllib.parse.quote(name)}/"
           f"{urllib.parse.quote(str(version))}/json")
    data = fetch(url)
    return _listed_ids(data.get("vulnerabilities") if isinstance(data, dict) else None)


def _listed_ids(entries) -> list:
    """The advisory ids in PyPI's `vulnerabilities` list, withdrawn left out."""
    out = []
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict) or entry.get("withdrawn"):
            continue
        ident = entry.get("id")
        if isinstance(ident, str) and ident.strip():
            out.append(ident.strip())
    return sorted(set(out))


# ---------------------------------------------------------------------------
#   Parsing the two lock files
# ---------------------------------------------------------------------------

_PIP_PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)")


def _join_logical_lines(text: str) -> list:
    """requirements.lock's backslash-continued lines, joined - the same
    join tools/check_python_advisories.py's lock_entries() does, without
    its hash bookkeeping (this module never checks a hash)."""
    logical, cur = [], ""
    for raw in text.splitlines():
        s = raw.split(" #", 1)[0].rstrip() if not raw.lstrip().startswith("#") else ""
        if not s.strip():
            if cur:
                logical.append(cur)
                cur = ""
            continue
        if s.endswith("\\"):
            cur += s[:-1] + " "
            continue
        logical.append(cur + s)
        cur = ""
    if cur:
        logical.append(cur)
    return logical


def parse_python_lock_entries(text: str) -> list:
    """[{name, version, line}] in file order, for the card's pinned-line
    evidence.

    `line` is the exact pin a Python update would replace: a marker
    (`; python_full_version >= '3.11'`) is kept, the continuation backslash
    and every `--hash` are not part of it."""
    out = []
    for joined in _join_logical_lines(text):
        s = joined.strip()
        if not s or s.startswith("#"):
            continue
        m = _PIP_PIN.match(s)
        if not m:
            continue
        pin = s.split(" --hash", 1)[0].strip()
        if pin.endswith("\\"):
            pin = pin[:-1].strip()
        out.append({"name": m.group(1), "version": m.group(2), "line": pin})
    return out


def parse_python_lock(text: str) -> dict:
    """{canonical name: (original name, pinned version)} - one entry per
    package. When the lock pins two versions for different Python versions
    (a marker such as `python_full_version >= '3.11'`), the LAST one seen
    wins; this is only ever used as a fallback (see `_installed_version`
    above), never as the number actually shown when the package is really
    installed here."""
    out: dict = {}
    for entry in parse_python_lock_entries(text):
        out[re.sub(r"[-_.]+", "-", entry["name"]).lower()] = (entry["name"],
                                                              entry["version"])
    return out


def parse_cargo_lock(text: str) -> Optional[list]:
    """[(name, version), ...] - every `[[package]]` entry whose `source` is
    the crates.io registry (a local path package, such as jarvis-desktop
    itself, has no `source` and is skipped; a git-sourced one would be too,
    though none exist in this project's Cargo.lock today). `None` - never
    an empty list - when the file cannot be parsed at all (no `tomllib`
    and no `tomli`, or genuinely malformed TOML): "cannot be read" must not
    look like "nothing to check"."""
    if _toml is None:
        return None
    try:
        doc = _toml.loads(text)
    except Exception:
        return None
    out = []
    for pkg in doc.get("package") or []:
        if not isinstance(pkg, dict):
            continue
        name, version, source = pkg.get("name"), pkg.get("version"), pkg.get("source")
        if not isinstance(name, str) or not isinstance(version, str):
            continue
        if not isinstance(source, str) or "crates.io-index" not in source:
            continue
        out.append((name, version))
    return out


# ---------------------------------------------------------------------------
#   The report itself
# ---------------------------------------------------------------------------


def _backend_dir() -> Path:
    return Path(__file__).resolve().parent


def _python_group(backend_dir: Path, pypi_fetch: Optional[Callable],
                  installed_version: Callable[[str], Optional[str]],
                  *, clock: Optional[Callable[[], float]] = None,
                  advisory_fetch: Optional[Callable] = None) -> dict:
    path = backend_dir / "requirements.lock"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {"ecosystem": "Python packages", "available": False,
                "why": "requirements.lock is not beside jarvis_hud.py - run apply-patches.ps1 "
                       "on this PC.", "items": [], "unreachable": []}
    # One entry per canonical name, LAST marker line wins - the same answer
    # parse_python_lock gives, plus the exact pin line the card can show.
    entries: dict = {}
    for entry in parse_python_lock_entries(text):
        entries[re.sub(r"[-_.]+", "-", entry["name"]).lower()] = entry
    clock = clock or time.time
    fetch_advisories = advisory_fetch or _default_pypi_fetch
    items, unreachable = [], []
    for _canon in sorted(entries):
        entry = entries[_canon]
        orig, lock_version = entry["name"], entry["version"]
        pinned_line = entry["line"]
        real = installed_version(orig)
        current = real or lock_version
        note = (None if real else "not installed in this Python right now - showing the "
                                   "version this project's lock file pins")
        try:
            data = _pypi_info(orig, fetch=pypi_fetch)
            latest = _pypi_version(data)
        except Exception as exc:
            unreachable.append({"name": orig, "current": current, "why": _problem_words(exc)})
            continue
        outdated = _version_key(latest) > _version_key(current)
        item = {"name": orig, "current": current, "latest": latest, "outdated": outdated,
                "installed": real is not None,
                "command": (f"py -3 -m pip install --upgrade {orig}"
                            if outdated and real else None)}
        if outdated:
            # The card-ready evidence (2026-10-23, audit Part 4 item 1).
            released = _pypi_release_day(data, latest)
            age = _age_days(released, clock)
            item.update({
                "target": latest,
                "pinned_line": pinned_line,
                "released": released,
                "age_days": age,
                # False when the release is younger than the owner's 7-day
                # wait; null when the date is unknown - never guessed.
                "eligible_after_7_days": (age >= 7 if age is not None else None),
                "bump": _bump_kind(current, latest),
                # The same answer already describes the NEWEST release: the
                # security problems PyPI lists for it, and whether its maker
                # withdrew it. No extra request.
                "target_advisories": _listed_ids(data.get("vulnerabilities")),
                "yanked": any(isinstance(f, dict) and f.get("yanked") is True
                              for f in (data.get("urls") or [])),
            })
            try:
                item["advisories"] = _pypi_advisory_ids(
                    orig, current, fetch=fetch_advisories)
            except Exception as exc:
                # A failed advisory read is said on THIS row, never a crash
                # and never an empty list (which would read as "none").
                item["advisories"] = None
                words = f"the advisory list could not be read ({_problem_words(exc)})"
                item["note"] = words
            item["risk"] = (risk_words(item) if real else
                            "Not installed on this PC, so there is nothing to update.")
            if real and lock_version and lock_version != latest:
                item["risk"] += f" Atlas was tested with {lock_version}."
        if note:
            item["note"] = f"{note}; {item['note']}" if item.get("note") else note
        items.append(item)
    return {"ecosystem": "Python packages", "available": True, "why": "", "items": items,
            "unreachable": unreachable}


def _cargo_can_move(current: str, latest: str) -> bool:
    """Whether `cargo update` can go from `current` to `latest`: only within
    the same leftmost non-zero number (1.x to 1.y, 0.3.x to 0.3.y). Anything
    else is a new, incompatible version and needs the desktop app's code or
    Cargo.toml changed, so no command is offered for it."""
    def parts(v):
        nums = re.findall(r"\d+", str(v).split("+")[0].split("-")[0])[:3]
        return [int(n) for n in nums] + [0] * (3 - len(nums))
    old, new = parts(current), parts(latest)
    for i in range(3):
        if old[i] != new[i]:
            return False
        if old[i] != 0:
            return True
    return True


NEEDS_CODE_WORDS = ("a new incompatible version - cargo update cannot move to it; it needs a "
                    "change to the desktop app")


def _rust_group(backend_dir: Path, crates_fetch: Optional[Callable],
                *, clock: Optional[Callable[[], float]] = None) -> dict:
    path = backend_dir / "rust-crates.lock"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {"ecosystem": "Rust crates", "available": False,
                "why": "rust-crates.lock is not beside jarvis_hud.py - run apply-patches.ps1 "
                       "on this PC.", "items": [], "unreachable": []}
    pins = parse_cargo_lock(text)
    if pins is None:
        return {"ecosystem": "Rust crates", "available": False,
                "why": "this Python cannot read rust-crates.lock (it needs Python 3.11 or "
                       "newer, or the tomli package)", "items": [], "unreachable": []}
    clock = clock or time.time
    items, unreachable = [], []
    info_by_name: dict = {}
    # `cargo update -p <name>` refuses with "the specification is ambiguous"
    # the moment a name is pinned at two or more versions at once (a
    # transitive-dependency situation, not a mistake) - 61 of 576 names in
    # this project's own lock file, today. `-p <name>@<version>` is the one
    # cargo accepts (bug audit 2026-09-27, backend finding #6).
    name_counts = Counter(name for name, _ in pins)
    for name, version in sorted(pins):
        if name not in info_by_name:
            try:
                info_by_name[name] = ("ok", _crates_info(name, fetch=crates_fetch))
            except Exception as exc:
                info_by_name[name] = ("err", _problem_words(exc))
        kind, val = info_by_name[name]
        if kind == "err":
            unreachable.append({"name": name, "current": version, "why": val})
            continue
        latest = str(val["latest"])
        outdated = _version_key(latest) > _version_key(version)
        spec = f"{name}@{version}" if name_counts[name] > 1 else name
        item = {"name": name, "current": version, "latest": latest, "outdated": outdated,
                "command": (f"cd jarvis-desktop\\src-tauri; cargo update -p {spec}"
                            if outdated and _cargo_can_move(version, latest) else None)}
        if outdated:
            # The card-ready evidence. crates.io's answer already carries the
            # release date; it has no advisory list this module reads, so the
            # row says that plainly instead of inventing one.
            released = _iso_day(val.get("released"))
            age = _age_days(released, clock)
            item.update({
                "target": latest,
                "released": released,
                "age_days": age,
                "eligible_after_7_days": (age >= 7 if age is not None else None),
                "bump": _bump_kind(version, latest),
                "advisories": None,
                "note": "Rust crates are not checked for advisories",
            })
            if not item["command"]:
                item["needs_code_change"] = True
                item["note"] = f"{NEEDS_CODE_WORDS}; {item['note']}"
            item["risk"] = f"{RISK_WORDS.get(item['bump'], RISK_WORDS['unknown'])} {RUST_RISK_WORDS}"
        items.append(item)
    return {"ecosystem": "Rust crates", "available": True, "why": "", "items": items,
            "unreachable": unreachable}


def _github_group(github_fetch: Optional[Callable], tools: tuple = GITHUB_TOOLS) -> dict:
    items, unreachable = [], []
    for tool in tools:
        try:
            latest = _github_latest_release(tool.repo, fetch=github_fetch)
        except Exception as exc:
            unreachable.append({"name": tool.name, "current": tool.pinned,
                                "why": _problem_words(exc)})
            continue
        outdated = latest != tool.pinned
        items.append({"name": tool.name, "current": tool.pinned, "latest": latest,
                      "outdated": outdated, "command": None,
                      "note": f"pinned in {tool.where}" if outdated else None})
    return {"ecosystem": "GitHub tools", "available": True,
            "why": "" if tools else GITHUB_TOOLS_NOTE, "items": items,
            "unreachable": unreachable}


def _installed_additions() -> list:
    """Skills and plug-in programs added on this PC. Read at check time, so a
    newly added one is listed without anyone editing a table."""
    out = []
    try:
        import jarvis_skills
        out += [{"name": str(c.get("name")), "kind": "skill"}
                for c in jarvis_skills.cards() if c.get("name")]
    except Exception:
        pass
    try:
        import jarvis_mcp
        for s in jarvis_mcp.servers_now() or ():
            name = getattr(s, "name", None) or (s.get("name") if isinstance(s, dict) else s)
            if isinstance(name, str) and name:
                out.append({"name": name, "kind": "plug-in program"})
    except Exception:
        pass
    return out


def not_checked(additions: Optional[Callable[[], list]] = None) -> list:
    """Every integration no version check covers, as [{"name","kind"}]."""
    rows = list((additions or _installed_additions)())
    rows += [{"name": n, "kind": "GitHub project"} for n in GITHUB_PROJECTS]
    rows += [{"name": n, "kind": "desktop library"} for n in DESKTOP_LIBRARIES]
    rows += [{"name": n, "kind": "phone library"} for n in PHONE_LIBRARIES]
    return rows


def _summary(outdated: int, checked: int, unreachable: int, code_change: int = 0) -> str:
    if checked == 0 and unreachable == 0:
        return "Atlas has nothing to check yet."
    parts = []
    if checked:
        s = "s" if checked != 1 else ""
        parts.append(f"All {checked} of your tool{s} are on their latest version" if not outdated
                     else f"{outdated} of your {checked} tool{s} have a newer version")
    if code_change:
        parts.append(f"{code_change} of those need a change to the app, not just an update")
    if unreachable:
        parts.append(f"{unreachable} could not be checked (see below)")
    return ". ".join(parts) + "."


def run_check(*, backend_dir: Optional[Path] = None, pypi_fetch: Optional[Callable] = None,
             crates_fetch: Optional[Callable] = None, github_fetch: Optional[Callable] = None,
             installed_version: Optional[Callable[[str], Optional[str]]] = None,
             github_tools: tuple = GITHUB_TOOLS, clock: Optional[Callable[[], float]] = None,
             advisory_fetch: Optional[Callable] = None
             ) -> dict:
    """The whole report: {"checked_at", "summary", "total_checked",
    "total_outdated", "groups": [...]}. Never raises for a network problem
    (each item that could not be checked lands in that group's
    "unreachable" list instead) - only a genuine bug here would raise.

    `advisory_fetch` is the additional PyPI read the card evidence needs for
    each OUTDATED Python package (see `_pypi_advisory_ids`); like every other
    fetch it is injectable, so tests pass a fake and open no socket."""
    clock = clock or time.time
    _NET_FAILS[0] = 0
    backend_dir = backend_dir or _backend_dir()
    installed_version = installed_version or _installed_version
    groups = [
        _python_group(backend_dir, pypi_fetch, installed_version, clock=clock,
                      advisory_fetch=advisory_fetch or _default_pypi_fetch),
        _rust_group(backend_dir, crates_fetch, clock=clock),
        _github_group(github_fetch, github_tools),
    ]
    total_checked = sum(len(g["items"]) for g in groups)
    total_outdated = sum(1 for g in groups for it in g["items"] if it["outdated"])
    total_unreachable = sum(len(g["unreachable"]) for g in groups)
    code_change = sum(1 for g in groups for it in g["items"] if it.get("needs_code_change"))
    return {"not_checked": not_checked(),
            "checked_at": clock(), "summary": _summary(total_outdated, total_checked,
                                                        total_unreachable, code_change),
            "total_checked": total_checked, "total_outdated": total_outdated,
            "total_unreachable": total_unreachable, "groups": groups}


# ---------------------------------------------------------------------------
#   The one-time card, then the check itself
# ---------------------------------------------------------------------------

_P_LOCK = threading.Lock()
_P_STATE: dict = {"pending": {}, "last": {}, "latest": {}}
_R_LOCK = threading.Lock()
_R_STATE: dict = {"report": None}
#: Whether a check is running right now, in the background - never inside
#: the HTTP request that asked for it. A real check asks crates.io once per
#: crate NAME in Cargo.lock (576 of them in this project alone today) plus
#: PyPI once per Python package, one request at a time; that can genuinely
#: take a few minutes on a slow connection, so nothing here ever blocks a
#: request waiting for it - the button's press starts it and returns at
#: once, and the page polls GET /api/tool_updates until "checking" is false
#: and a fresh "report" has arrived (the same "start it, poll for it" shape
#: hardware-panel.js already uses for measuring the graphics cards).
_C_LOCK = threading.Lock()
_C_STATE: dict = {"running": False}
CHECKING_MESSAGE = ("Checking now - this can take a few minutes the first time. Come back to "
                    "this page in a bit.")


def report_path() -> Path:
    return _config_dir() / "tool_updates_report.json"


def _save_report(report: Optional[dict]) -> None:
    """Keeps the finished report on disk, so a restart does not lose a check that
    took minutes. Only package, crate and model NAMES and VERSIONS are in it (the same
    words the page shows). Best effort: failing to save never breaks a check."""
    if not isinstance(report, dict):
        return
    try:
        p = report_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(report), encoding="utf-8")
        os.replace(tmp, p)
    except Exception:
        pass


def _load_report() -> Optional[dict]:
    try:
        doc = json.loads(report_path().read_text(encoding="utf-8"))
    except Exception:
        return None
    return doc if isinstance(doc, dict) and isinstance(doc.get("groups"), list) else None


def last_report() -> Optional[dict]:
    with _R_LOCK:
        if _R_STATE["report"] is None and not _R_STATE.get("loaded"):
            _R_STATE["loaded"] = True      # read the disk copy once per run
            _R_STATE["report"] = _load_report()
        return _R_STATE["report"]


def checking() -> bool:
    with _C_LOCK:
        return bool(_C_STATE["running"])


def _finish(pid: str, outcome: str, why: str = "") -> None:
    with _P_LOCK:
        if _P_STATE["pending"].get("id") == pid:
            _P_STATE["pending"].clear()
        if _P_STATE["latest"].get("id") not in (None, pid):
            return
        _P_STATE["last"].clear()
        _P_STATE["last"].update(outcome=outcome, why=why, at=time.time(),
                                message=LAST_WORDS.get(outcome, ""))
    _audit("tool_updates.card", {"outcome": outcome})


def _run_in_background(run: Callable[[], dict]) -> None:
    """Runs `run()` off the request thread and stores whatever it returns as
    the last report - a genuine failure (a bug, not a single package's own
    network problem, which `run_check` already turns into an "unreachable"
    line) simply leaves the last report as it was, rather than raising
    somewhere nobody is listening. Always clears the "checking" flag,
    whatever happens, so a bug here can never wedge the button off forever."""
    try:
        report = run()
    except Exception:
        report = None
    finally:
        with _C_LOCK:
            _C_STATE["running"] = False
    if report is not None:
        with _R_LOCK:
            _R_STATE["report"] = report
        _save_report(report)


def _decide(pid: str, gate: Callable, tier_of: Callable, write: Callable[[], None],
           run: Callable[[], dict]) -> None:
    detail = {"text": CARD, "what": "check online for newer versions of "
                                    "the tools Atlas is built from",
              # True: approving it is what lets Atlas ask PyPI, crates.io and
              # GitHub over the internet.
              "leaves_this_pc": True}
    try:
        v = gate(ACTION, detail, CARD)
    except Exception as exc:
        return _finish(pid, "refused", f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    outcome = getattr(v, "outcome", None)
    if vtier != "ask" or tier_of(ACTION) != "ask":
        return _finish(pid, "refused", f"the gate answered at tier {vtier!r}, which is not a "
                                       f"person saying yes")
    if not _person_said_yes(v):
        if outcome in ("denied", "timed_out"):
            return _finish(pid, outcome)
        return _finish(pid, "refused", str(getattr(v, "reason", "refused"))[:200])
    try:
        write()
    except Exception as exc:
        return _finish(pid, "failed", type(exc).__name__)
    _audit("tool_updates.approved", {})
    with _C_LOCK:
        _C_STATE["running"] = True
    _finish(pid, "approved")
    # Already off the request thread (this whole function runs inside the
    # thread request_check() spawned for the card) - no second thread needed.
    _run_in_background(run)


def request_check(body=None, *, gate: Optional[Callable] = None,
                  tier_of: Optional[Callable[[str], str]] = None,
                  spawn: Optional[Callable] = None, write: Optional[Callable[[], None]] = None,
                  run: Optional[Callable[[], dict]] = None) -> tuple:
    """POST /api/tool_updates/check. (code, body). Never blocks on the check
    itself: approved already starts it in the background and returns at
    once (202, "checking"); not yet approved raises the ONE card and
    returns 202 "waiting" - the card's own background thread starts the
    check once approved. Either way, GET /api/tool_updates is where the
    finished report shows up."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    write = write or _set_approved
    run = run or run_check
    # Bug audit 2026-09-27, finding #4: read first, every time - not only
    # before the FIRST ever approval. Without this, a later "never" (or
    # "notify") in jarvis-framework.toml stopped meaning anything the
    # moment the owner had said yes once: "What asks first" would say the
    # feature was switched off while this button still reached PyPI,
    # crates.io and GitHub. The same refusal, in the same words, whether or
    # not this has ever run before.
    try:
        import jarvis_offline
        if jarvis_offline.on():
            return 409, {"ok": False, "offline": True,
                         "error": "offline mode is on, so Atlas did not check online"}
    except ImportError:
        pass
    t = tier_of(ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{ACTION} is tier {t!r} in jarvis-framework.toml; the check "
            f"needs a person to say yes, so it must be 'ask'")}
    if approved() and not _lockdown_on():
        # (While Lockdown is on - jarvis_asks_first.py, 2026-09-28 - the one
        # "yes" from long ago does not count: every way out of this PC asks
        # first, so this raises its card again, below.)
        # `view()` (below) calls `checking()`, which takes _C_LOCK itself -
        # never called while THIS function still holds it, or a thread
        # deadlocks on its own non-reentrant lock.
        already_running = False
        with _C_LOCK:
            if _C_STATE["running"]:
                already_running = True
            else:
                _C_STATE["running"] = True
        if already_running:
            return 202, {"ok": True, "checking": True, "view": view(),
                         "message": CHECKING_MESSAGE}
        try:
            spawn(lambda: _run_in_background(run))
        except Exception:
            with _C_LOCK:
                _C_STATE["running"] = False
            return 503, {"ok": False, "error": "could not start the check"}
        return 202, {"ok": True, "checking": True, "view": view(), "message": CHECKING_MESSAGE}
    with _P_LOCK:
        if _P_STATE["pending"]:
            return 202, {"ok": True, "waiting": True, "view": view(),
                         "message": "A card is already waiting - answer it first."}
        pid = uuid.uuid4().hex
        _P_STATE["pending"].update(id=pid, since=time.time())
        _P_STATE["latest"]["id"] = pid
    try:
        spawn(lambda: _decide(pid, gate, tier_of, write, run))
    except Exception:
        with _P_LOCK:
            _P_STATE["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True, "view": view(),
                 "message": "Waiting for your approval. Nothing is checked unless you say "
                            "yes, and this is the only time you are asked."}


def view() -> dict:
    """GET /api/tool_updates."""
    with _P_LOCK:
        pending = dict(_P_STATE["pending"])
        last = dict(_P_STATE["last"]) or None
    return {"available": True, "title": TITLE, "detail": DETAIL, "button_label": BUTTON_LABEL,
            "approved": approved(), "waiting": bool(pending), "checking": checking(),
            "last": last, "report": last_report(), "apply": apply_view(),
            "models_approved": models_approved()}


def handle_get() -> tuple:
    return 200, view()


def handle_post(route: str, body) -> tuple:  # CHECK_ROUTE, APPLY_ROUTE or UNDO_ROUTE
    if route == APPLY_ROUTE:
        return request_apply(body)
    if route == UNDO_ROUTE:
        return request_undo(body)
    if isinstance(body, dict) and body.get("models"):
        return request_models_check()
    return request_check(body)


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET` and `do_POST` so the tool-update routes are
    answered here, after the server's own origin and token checks. Every
    other request goes straight to the original - the same shape as
    jarvis_news.install/jarvis_media.install."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_tool_updates", False):
        return "  tool-updates  Check for tool updates (already on)"

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        from urllib.parse import urlsplit
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != PATH:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get()
        except Exception as exc:
            code, out = 503, {"available": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        from urllib.parse import urlsplit
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route not in (CHECK_ROUTE, APPLY_ROUTE, UNDO_ROUTE):
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception as exc:
            return self._send(400, {"error": type(exc).__name__})
        try:
            code, out = handle_post(route, body)
        except Exception as exc:
            code, out = 503, {"available": False, "error": type(exc).__name__}
        return self._send(code, out)

    try:
        import jarvis_download_retry
        print(jarvis_download_retry.arm())
        import jarvis_offline
        print(jarvis_offline.install())
    except Exception:                                        # noqa: BLE001
        pass
    try:
        import jarvis_ollama_update
        jarvis_ollama_update.start_watching()
    except Exception:                                        # noqa: BLE001
        pass
    do_GET._jarvis_tool_updates = True
    do_POST._jarvis_tool_updates = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "  tool-updates  Check for tool updates: ready"


# ---------------------------------------------------------------------------
#   UPDATING (2026-12-11, the owner's "update all applicable tools, but ask
#   with a card first"). Everything above only REPORTS. Below, an update is
#   done ONLY by this module, ONLY for a row the last report listed as
#   outdated, and ONLY after a card for THAT ONE update is answered yes:
#     * a Python package  -> card action `modify_own_code` (it changes the
#       code Atlas runs), then `pip install name==target` in this Python
#     * an Ollama model   -> card action `download_model` (the same card the
#       model installer raises), then a re-pull of the same name
#   WHAT IS NOT UPDATED, ON PURPOSE, AND SAID SO: Rust crates (they need the
#   desktop app rebuilt), Ollama itself (jarvis_ollama_update.py, its own card),
#   skills (a skill is copied from a folder the owner picked; there is no
#   upstream to compare with) and connectors (MCP servers are installed once
#   by hand; jarvis_mcp refuses npx/uvx). Those stay "check and tell me".
#   No card is ever remembered: every update asks again. Every Python update
#   saves the installed versions first and can be undone (UNDOING AN UPDATE).
# ---------------------------------------------------------------------------

APPLY_ROUTE = "/api/tool_updates/apply"
PIP_TIMEOUT = 900.0
SEVEN_DAYS_WORDS = ("released less than seven days ago (or the date is unknown), so it is "
                    "waiting out your seven-day rule")
NOT_UPDATED_WORDS = ("Rust building blocks need the desktop app rebuilt, Ollama itself has "
                     "its own update (say \"update Ollama\"), and skills and connectors have no "
                     "upstream Atlas can compare with - those are only ever checked and reported.")

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
_VER_RE = re.compile(r"^[0-9][0-9A-Za-z.!+_-]{0,39}$")
_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}$")

MODELS_CARD = "\n".join([
    "Let Atlas check which of your Ollama models have a newer version?",
    "",
    "Atlas will ask Ollama's public model library (registry.ollama.ai) for the newest "
    "fingerprint of each model you have installed. Only the model's NAME is sent - never a "
    "file path, a chat, or anything about you.",
    "",
    "This only reports. A model is only ever downloaded again after a separate card for "
    "that one model.",
    "",
    "This is the only time you are asked: after this yes, model checks never raise this "
    "card again.",
    "",
    "If you did not just do this, say no.",
    "",
    "If you say no: nothing is checked, and nothing changes.",
])

_A_LOCK = threading.Lock()
_A_STATE: dict = {"running": False, "queue": [], "results": []}


def _registry_parts(ref: str):
    """(path, tag) for a library-style model name, or None when the model is
    not on Ollama's own library (a Hugging Face or other-host model)."""
    name, _, tag = str(ref).partition(":")
    tag = tag or "latest"
    first = name.split("/")[0]
    if "." in first or not _MODEL_RE.match(ref):
        return None
    path = name if "/" in name else f"library/{name}"
    return path, tag


def _default_local_models() -> list:
    import jarvis_models
    raw = jarvis_models._get(f"{jarvis_models.OLLAMA}/api/tags", timeout=6.0)
    rows = json.loads(raw).get("models", []) if raw else []
    return [{"name": m.get("name", ""), "digest": str(m.get("digest", ""))}
            for m in rows if m.get("name")]


def _default_registry_digest(ref: str) -> Optional[str]:
    parts = _registry_parts(ref)
    if parts is None:
        return None
    path, tag = parts
    url = "https://registry.ollama.ai/v2/%s/manifests/%s" % (
        urllib.parse.quote(path, safe="/"), urllib.parse.quote(tag, safe=""))
    req = urllib.request.Request(url, headers={
        "User-Agent": _PYPI_UA,
        "Accept": "application/vnd.docker.distribution.manifest.v2+json"})
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:
        header = r.headers.get("Docker-Content-Digest") or ""
        if header.startswith("sha256:"):
            return header[7:]
        import hashlib
        return hashlib.sha256(r.read()).hexdigest()


def _models_group(local_models: Optional[Callable] = None,
                  registry_digest: Optional[Callable] = None) -> dict:
    local_models = local_models or _default_local_models
    registry_digest = registry_digest or _default_registry_digest
    base = {"ecosystem": "Ollama models", "kind": "model", "items": [], "unreachable": []}
    try:
        local = local_models()
    except Exception:
        return dict(base, available=False,
                    why="Ollama did not answer, so no model could be checked.")
    for m in local:
        ref, have = str(m.get("name") or ""), str(m.get("digest") or "")
        if _registry_parts(ref) is None:
            base["unreachable"].append({"name": ref, "current": have[:12],
                                        "why": "not from Ollama's own library, so there is "
                                               "nothing to compare with"})
            continue
        try:
            want = registry_digest(ref)
        except Exception as exc:
            base["unreachable"].append({"name": ref, "current": have[:12],
                                        "why": _problem_words(exc)})
            continue
        if not want:
            base["unreachable"].append({"name": ref, "current": have[:12],
                                        "why": "the library gave no fingerprint"})
            continue
        outdated = bool(have) and want != have
        base["items"].append({
            "name": ref, "current": have[:12], "latest": want[:12], "outdated": outdated,
            "target": ref, "command": f"ollama pull {ref}" if outdated else None,
            "risk": MODEL_RISK_WORDS if outdated else None})
    return dict(base, available=True, why="")


def request_models_check(*, gate: Optional[Callable] = None,
                         tier_of: Optional[Callable[[str], str]] = None,
                         local_models: Optional[Callable] = None,
                         registry_digest: Optional[Callable] = None) -> tuple:
    """Checks installed Ollama models against Ollama's library. Needs its own
    one-time yes (a different website from the other three). Runs inline - it
    is one small request per installed model. Returns (code, body); on success
    the models group is folded into the last report."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    if tier_of(ACTION) != "ask":
        return 503, {"ok": False, "error": f"{ACTION} is not tier 'ask'"}
    if not (models_approved() and not _lockdown_on()):
        try:
            v = gate(ACTION, {"text": MODELS_CARD, "leaves_this_pc": True,
                              "what": "check Ollama's library for newer model versions"},
                     MODELS_CARD)
        except Exception as exc:
            return 503, {"ok": False, "error": f"the approval gate failed "
                                               f"({type(exc).__name__})"}
        if getattr(v, "tier", "unknown") != "ask" or not _person_said_yes(v):
            return 200, {"ok": False, "declined": True,
                         "message": "Not approved, so no model was checked."}
        try:
            _set_models_approved()
        except Exception:
            pass
    group = _models_group(local_models, registry_digest)
    with _R_LOCK:
        rep = _R_STATE["report"]
        if rep is None:
            rep = {"checked_at": time.time(), "summary": "", "total_checked": 0,
                   "total_outdated": 0, "total_unreachable": 0, "groups": []}
        rep["groups"] = [g for g in rep["groups"] if g.get("ecosystem") != "Ollama models"]
        rep["groups"].append(group)
        rep["total_checked"] = sum(len(g["items"]) for g in rep["groups"])
        rep["total_outdated"] = sum(1 for g in rep["groups"] for i in g["items"]
                                    if i["outdated"])
        rep["total_unreachable"] = sum(len(g["unreachable"]) for g in rep["groups"])
        rep["summary"] = _summary(rep["total_outdated"], rep["total_checked"],
                                  rep["total_unreachable"],
                                  sum(1 for g in rep["groups"] for i in g["items"]
                                      if i.get("needs_code_change")))
        _R_STATE["report"] = rep
    _save_report(rep)
    return 200, {"ok": True, "group": group}


def updatable_items(report: Optional[dict] = None) -> list:
    """Outdated Python packages and models from the last report, each as
    {"kind","name","current","target", ...}. Nothing else is ever updatable."""
    report = report if report is not None else last_report()
    out = []
    for g in (report or {}).get("groups") or ():
        eco = g.get("ecosystem")
        kind = "python" if eco == "Python packages" else \
            "model" if eco == "Ollama models" else None
        if kind is None:
            continue
        for it in g.get("items") or ():
            # A package this PC does not have is never "updated": pip would
            # install something new that nothing asked for.
            if it.get("outdated") and it.get("target") and it.get("installed") is not False:
                out.append(dict(it, kind=kind))
    return out


def _problem_with(item: dict) -> str:
    """Why this item may not be updated, or ''. The name/version shapes keep
    anything odd out of the command line."""
    if item["kind"] == "python":
        if not _NAME_RE.match(str(item["name"])) or not _VER_RE.match(str(item["target"])):
            return "its name or version looks unsafe, so it was not touched"
        if item.get("eligible_after_7_days") is not True:
            return SEVEN_DAYS_WORDS
    elif not _MODEL_RE.match(str(item["name"])):
        return "its name looks unsafe, so it was not touched"
    return ""


def _card_for(item: dict, preview: Optional[dict] = None) -> tuple:
    """(action, detail, text) for one update's own card. `preview` is what
    `_default_preview` found would move along with it, or None."""
    if item["kind"] == "python":
        adv = item.get("advisories")
        adv_words = ("PyPI lists no advisory for the version you have." if adv == []
                     else f"PyPI lists advisories for your current version: {', '.join(adv)}."
                     if adv else "Its advisory list could not be read.")
        lines = [
            f"Update the Python package {item['name']} from {item['current']} to "
            f"{item['target']}?",
            "", f"Risk: {item.get('risk') or risk_words(item)}",
            "", f"Released {item.get('released') or 'on an unknown date'}; "
                f"{item.get('bump', 'unknown')} change. {adv_words}"]
        lines += _preview_lines(preview)
        lines += [
            f"What changed is listed at pypi.org/project/{item['name']}/{item['target']}/",
            "It is installed with pip into the Python Atlas runs in. Restart Atlas "
            "afterwards to use it.",
            "Every installed version is saved first, so \"undo the tool update\" can put "
            "them back.",
            "", "If you did not just ask for this, say no."]
        text = "\n".join(lines)
        return ("modify_own_code", {"text": text, "what": f"update {item['name']}",
                                    "package": item["name"], "from": item["current"],
                                    "to": item["target"], "leaves_this_pc": True}, text)
    text = "\n".join([
        f"Download the newer version of the model {item['name']}?",
        "", f"Risk: {MODEL_RISK_WORDS}",
        "", "Only the changed parts are downloaded from Ollama's library, and the model "
            "keeps its name. No other model changes.",
        "", "If you did not just ask for this, say no."])
    return ("download_model", {"text": text, "ref": item["name"], "size_gb": None,
                               "fits": True, "update": True, "leaves_this_pc": True}, text)


# ---------------------------------------------------------------------------
#   What else an update would move, worked out BEFORE its card
# ---------------------------------------------------------------------------

PREVIEW_TIMEOUT = 180.0
PREVIEW_UNKNOWN = ("Atlas could not work out in advance whether other packages would "
                   "change too.")


def _short(rows: list, sep: str = ", ") -> str:
    """At most eight, so a card stays readable on a phone."""
    more = len(rows) - 8
    return sep.join(rows[:8]) + (f"{sep}and {more} more" if more > 0 else "")


def _preview_lines(preview: Optional[dict]) -> list:
    if preview is None:
        return []
    if preview.get("error"):
        return [str(preview["error"])]
    others = preview.get("also") or []
    breaks = preview.get("breaks") or []
    lines = ([f"It would also change {len(others)} other package"
              f"{'s' if len(others) != 1 else ''}: {_short(others)}."] if others
             else ["No other package would change."])
    if breaks:
        lines.append(f"Warning, this may break something: {_short(breaks, '; ')}.")
    return lines


def _requirement_class():
    # Named in requirements.txt. Imported here so a PC without it only loses
    # this one warning (the caller catches the error).
    from packaging.requirements import Requirement
    return Requirement


def _newly_broken(new: dict, installed: dict, requires: dict) -> list:
    """Installed packages whose own requirement the new versions would no
    longer meet. `new`/`installed` are {canonical name: version}; `requires`
    is {canonical name: [requirement strings]}. pip's resolver does not look
    at these, so an update can break them without saying so."""
    Requirement = _requirement_class()
    out = []
    for owner, reqs in sorted(requires.items()):
        if owner in new:            # it moves too; pip picked a version that fits
            continue
        for raw in reqs or ():
            try:
                r = Requirement(raw)
                if r.marker is not None and not r.marker.evaluate({"extra": ""}):
                    continue
                name = _canon(r.name)
                if (name in new and name in installed
                        and r.specifier.contains(installed[name], prereleases=True)
                        and not r.specifier.contains(new[name], prereleases=True)):
                    out.append(f"{owner} needs {r.name}{r.specifier}, but it would become "
                               f"{new[name]}")
            except Exception:
                continue
    return out


def _installed_requires() -> dict:
    out: dict = {}
    for dist in (_im.distributions() if _im is not None else ()):
        try:
            name = dist.metadata.get("Name")
            if name:
                out.setdefault(_canon(name), list(dist.requires or ()))
        except Exception:
            continue
    return out


def _default_pip_plan(item: dict) -> list:
    """[(name, version)] pip says it would install - a dry run, so nothing is
    installed. `--only-binary` means no package code is run to work it out."""
    import subprocess
    import sys
    import jarvis_child_env
    proc = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--dry-run", "--only-binary=:all:",
         "--quiet", "--no-input", "--disable-pip-version-check", "--report", "-",
         f"{item['name']}=={item['target']}"],
        capture_output=True, text=True, timeout=PREVIEW_TIMEOUT, shell=False,
        env=jarvis_child_env.inherited())
    if proc.returncode != 0:
        raise RuntimeError("pip could not work out the plan")
    doc = json.loads(proc.stdout)
    return [(str(r["metadata"]["name"]), str(r["metadata"]["version"]))
            for r in doc["install"]]


def _default_preview(item: dict, plan: Optional[Callable] = None,
                     freeze: Optional[Callable[[], dict]] = None,
                     requires: Optional[Callable[[], dict]] = None) -> dict:
    """{"also": [words], "breaks": [words]} or {"error": words}. Never raises."""
    if _lockdown_on():
        return {"error": "Lockdown is on, so Atlas did not look ahead at what else would "
                         "change."}
    try:
        rows = (plan or _default_pip_plan)(item)
        installed = (freeze or _default_freeze)()
        new = {_canon(n): v for n, v in rows}
        target = _canon(item["name"])
        also = [f"{n} {installed[n]} to {v}" if n in installed else f"{n} {v} (new)"
                for n, v in sorted(new.items()) if n != target and installed.get(n) != v]
        breaks = _newly_broken(new, installed, (requires or _installed_requires)())
        return {"also": also, "breaks": breaks}
    except Exception:
        return {"error": PREVIEW_UNKNOWN}


def _default_runner(item: dict) -> dict:
    if item["kind"] == "python":
        import subprocess
        import sys
        import jarvis_child_env
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", f"{item['name']}=={item['target']}"],
            capture_output=True, text=True, timeout=PIP_TIMEOUT, shell=False,
            env=jarvis_child_env.inherited())
        now = _installed_version(item["name"])
        ok = proc.returncode == 0 and now == item["target"]
        return {"ok": ok, "now": now,
                "why": "" if ok else (proc.stderr or proc.stdout or "pip failed")[-300:]}
    import jarvis_models
    last = ""
    for frame in jarvis_models._pull_lines(item["name"]):
        if frame.get("error"):
            return {"ok": False, "why": str(frame["error"])[:300]}
        last = frame.get("status", last)
    return {"ok": last == "success" or jarvis_models.is_installed(item["name"]),
            "why": ""}


def _apply_worker(items: list, gate: Callable, tier_of: Callable, runner: Callable,
                  freeze: Optional[Callable[[], dict]] = None,
                  preview: Optional[Callable[[dict], dict]] = None) -> None:
    freeze = freeze or _default_freeze
    snap = None   # the saved "before" list, taken just before the first pip install
    try:
        for item in items:
            seen = None
            # Only for a card that can actually be asked.
            if (preview is not None and item["kind"] == "python"
                    and tier_of("modify_own_code") == "ask"):
                try:
                    seen = preview(item)
                except Exception:
                    seen = {"error": PREVIEW_UNKNOWN}
            action, detail, text = _card_for(item, seen)
            row = {"kind": item["kind"], "name": item["name"], "to": item["target"],
                   "at": time.time()}
            try:
                if tier_of(action) != "ask":
                    row.update(outcome="refused", why=f"{action} is not tier 'ask'")
                    stop = True
                else:
                    v = gate(action, detail, text)
                    if getattr(v, "tier", "unknown") != "ask" or not _person_said_yes(v):
                        row.update(outcome=getattr(v, "outcome", None) or "refused")
                        stop = True
                    else:
                        if item["kind"] == "python" and snap is None:
                            snap = _try_snapshot(freeze)
                        if item["kind"] == "python" and snap is None:
                            # No saved "before" list, no install: without it
                            # there would be nothing to undo with.
                            row.update(outcome="refused", why=SNAPSHOT_FAILED_WORDS)
                            stop = True
                        else:
                            res = runner(item)
                            row.update(outcome="updated" if res.get("ok") else "failed",
                                       why=str(res.get("why") or ""))
                            stop = False
            except Exception as exc:
                row.update(outcome="failed", why=type(exc).__name__)
                stop = False
            _audit("tool_updates.apply", {"kind": row["kind"], "name": row["name"],
                                          "outcome": row["outcome"]})
            with _A_LOCK:
                _A_STATE["results"].append(row)
                _A_STATE["queue"] = [q for q in _A_STATE["queue"]
                                     if q["name"] != item["name"]]
            if stop:  # a "no" ends the run: nothing further is asked
                break
    finally:
        changes = None
        if snap:
            try:
                changes = _record_changes(snap, freeze)
            except Exception:
                changes = {"error": "the versions after the update could not be read, so "
                                    "what changed is not known"}
        with _A_LOCK:
            _A_STATE["running"] = False
            _A_STATE["queue"] = []
            _A_STATE["changes"] = changes


def request_apply(body=None, *, gate: Optional[Callable] = None,
                  tier_of: Optional[Callable[[str], str]] = None,
                  spawn: Optional[Callable] = None,
                  runner: Optional[Callable[[dict], dict]] = None,
                  freeze: Optional[Callable[[], dict]] = None,
                  preview: Optional[Callable[[dict], dict]] = None) -> tuple:
    """POST /api/tool_updates/apply {"kind": "python"|"model"|"all", "name": "..."}.
    Raises ONE card per update, one after another, in the background. Before
    the first pip install, every installed version is saved (see
    "UNDOING AN UPDATE" below); if that cannot be saved, nothing is installed."""
    body = body if isinstance(body, dict) else {}
    kind, name = str(body.get("kind") or "all"), str(body.get("name") or "")
    if kind not in ("python", "model", "all"):
        return 400, {"ok": False, "error": "kind must be python, model or all"}
    items = [i for i in updatable_items()
             if (kind == "all" or i["kind"] == kind)
             and (not name or i["name"].lower() == name.lower())]
    if not items:
        return 409, {"ok": False, "error": "nothing outdated matches in the last check - "
                                           "run \"check for tool updates\" first",
                     "not_updated": NOT_UPDATED_WORDS}
    skipped = []
    ready = []
    for it in items:
        why = _problem_with(it)
        (skipped.append({"name": it["name"], "why": why}) if why else ready.append(it))
    if not ready:
        return 409, {"ok": False, "skipped": skipped,
                     "error": "none of them may be updated yet"}
    with _A_LOCK:
        if _A_STATE["running"]:
            return 202, {"ok": True, "already_running": True, "view": apply_view()}
        _A_STATE.update(running=True, queue=[dict(name=i["name"], kind=i["kind"])
                                             for i in ready], results=[], changes=None)
    if preview is None and runner is None:   # a fake runner gets no real pip
        preview = _default_preview
    try:
        (spawn or _spawn)(lambda: _apply_worker(ready, gate or _gate, tier_of or _tier,
                                                runner or _default_runner, freeze,
                                                preview))
    except Exception:
        with _A_LOCK:
            _A_STATE["running"] = False
        return 503, {"ok": False, "error": "could not raise the approval cards"}
    return 202, {"ok": True, "waiting": True, "cards": len(ready), "skipped": skipped,
                 "not_updated": NOT_UPDATED_WORDS,
                 "message": f"{len(ready)} update card(s) will come one at a time. "
                            f"Nothing changes unless you say yes to each."}


def apply_view() -> dict:
    with _A_LOCK:
        out = {"running": _A_STATE["running"], "queue": list(_A_STATE["queue"]),
               "results": list(_A_STATE["results"]),
               "changes": _A_STATE.get("changes"), "undo_result": _A_STATE.get("undo")}
    out["undo"] = undo_offer()
    return out


# ---------------------------------------------------------------------------
#   UNDOING AN UPDATE (2026-12-13, the owner's pick from the code review:
#   `pip install name==target` let pip move other packages along with the one
#   named, and nothing recorded what had been there before).
#     1. Just before the FIRST pip install of a run - after that update's yes -
#        every installed Python package and its exact version is saved to a
#        dated file in `tool_update_snapshots/` in the Atlas settings folder
#        (written atomically; the newest SNAPSHOT_KEEP are kept). If it cannot
#        be saved, nothing is installed and the run stops.
#     2. When the run ends, the versions are read again and what changed is
#        worked out (old -> new, added, removed) and said in plain words.
#     3. "Undo the tool update" raises ONE `tool_update_undo` card listing
#        every package and the exact version it goes back to, and every one
#        the update added (which is removed). On a yes, pip puts exactly those
#        versions back with --no-deps, so no other package moves. A snapshot
#        is undone once. A snapshot whose file is missing, or whose bytes no
#        longer match the SHA-256 written in `index.json` when it was saved, is
#        refused. The hash catches a damaged or hand-edited file; it is not a
#        lock against someone who can rewrite both files on this PC.
#   Models are not covered: Ollama keeps no older copy to go back to.
# ---------------------------------------------------------------------------

UNDO_ROUTE = "/api/tool_updates/undo"
UNDO_ACTION = "tool_update_undo"
SNAPSHOT_KEEP = 10
SNAPSHOT_FAILED_WORDS = ("the list of installed versions could not be saved first, so "
                         "nothing was installed - without it the update could not be undone")
_U_LOCK = threading.Lock()   # index.json is read, changed and written under it


def snapshot_dir() -> Path:
    return _config_dir() / "tool_update_snapshots"


def _index_path() -> Path:
    return snapshot_dir() / "index.json"


def _canon(name) -> str:
    """pip's own normalised name (PEP 503): `Foo_Bar.baz` -> `foo-bar-baz`."""
    return re.sub(r"[-_.]+", "-", str(name)).lower()


def _default_freeze() -> dict:
    """{name: version} for every package installed in THIS Python - the same
    interpreter the update runs pip in (`sys.executable -m pip`). Where one
    name is found twice, the first on sys.path wins, as it does for import."""
    if _im is None:
        raise RuntimeError("importlib.metadata is not available")
    import importlib
    importlib.invalidate_caches()   # pip just changed site-packages under us
    out: dict = {}
    for dist in _im.distributions():
        try:
            name, version = dist.metadata.get("Name"), dist.version
        except Exception:
            continue
        if name and version:
            out.setdefault(_canon(name), str(version))
    return out


def _write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _read_index() -> list:
    """The saved snapshots, oldest first. No file, or a damaged one: none."""
    try:
        doc = json.loads(_index_path().read_text(encoding="utf-8"))
    except Exception:
        return []
    rows = doc.get("snapshots") if isinstance(doc, dict) else None
    return [r for r in rows if isinstance(r, dict) and r.get("id")] \
        if isinstance(rows, list) else []


def _take_snapshot(freeze: Callable[[], dict]) -> dict:
    """Saves every installed version, or raises. Returns {"id", "packages"}."""
    packages = freeze()
    if not isinstance(packages, dict) or not packages or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in packages.items()):
        raise ValueError("the installed versions could not be read")
    taken = time.time()
    sid = time.strftime("%Y-%m-%d_%H%M%S", time.localtime(taken)) + "_" + uuid.uuid4().hex[:6]
    body = json.dumps({"id": sid, "taken_at": taken,
                       "packages": dict(sorted(packages.items()))}, indent=1, sort_keys=True)
    folder = snapshot_dir()
    folder.mkdir(parents=True, exist_ok=True)
    _write_atomic(folder / f"{sid}.json", body)
    row = {"id": sid, "file": f"{sid}.json", "taken_at": taken, "changes": None,
           "undone_at": None,
           "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest()}
    with _U_LOCK:
        rows = _read_index() + [row]
        keep, drop = rows[-SNAPSHOT_KEEP:], rows[:-SNAPSHOT_KEEP]
        _write_atomic(_index_path(), json.dumps({"snapshots": keep}, indent=1))
    for old in drop:
        try:
            (folder / Path(str(old.get("file") or "")).name).unlink()
        except Exception:
            pass
    _audit("tool_updates.snapshot", {"id": sid, "packages": len(packages)})
    return {"id": sid, "packages": dict(packages)}


def _try_snapshot(freeze: Callable[[], dict]) -> Optional[dict]:
    try:
        return _take_snapshot(freeze)
    except Exception as exc:
        _audit("tool_updates.snapshot_failed", {"error": type(exc).__name__})
        return None


def _diff(before: dict, after: dict) -> dict:
    return {"changed": {n: [before[n], after[n]] for n in sorted(before)
                        if n in after and after[n] != before[n]},
            "added": {n: after[n] for n in sorted(after) if n not in before},
            "removed": {n: before[n] for n in sorted(before) if n not in after}}


def changes_words(changes: Optional[dict]) -> str:
    """What changed, in one or three plain sentences."""
    if not isinstance(changes, dict):
        return ""
    if changes.get("error"):
        return str(changes["error"])
    parts = []
    if changes.get("changed"):
        parts.append("Changed: " + ", ".join(f"{n} {a} -> {b}" for n, (a, b)
                                             in changes["changed"].items()) + ".")
    if changes.get("added"):
        parts.append("Newly installed: " + ", ".join(
            f"{n} {v}" for n, v in changes["added"].items()) + ".")
    if changes.get("removed"):
        parts.append("Removed: " + ", ".join(
            f"{n} {v}" for n, v in changes["removed"].items()) + ".")
    return " ".join(parts) or "No installed Python package changed."


def _record_changes(snap: dict, freeze: Callable[[], dict]) -> dict:
    """After the run: what changed, saved beside the snapshot it is undone from."""
    changes = _diff(snap["packages"], freeze())
    changes["words"] = changes_words(changes)
    with _U_LOCK:
        rows = _read_index()
        for r in rows:
            if r.get("id") == snap["id"]:
                r["changes"] = changes
        _write_atomic(_index_path(), json.dumps({"snapshots": rows}, indent=1))
    return dict(changes, snapshot=snap["id"])


def _has_changes(row: dict) -> bool:
    ch = row.get("changes")
    return isinstance(ch, dict) and any(ch.get(k) for k in ("changed", "added", "removed"))


def _newest_with_changes() -> Optional[dict]:
    return next((r for r in reversed(_read_index()) if _has_changes(r)), None)


def undo_offer() -> Optional[dict]:
    """The update "undo the tool update" would put back, or None. Only the
    NEWEST update that changed something is offered, and only until it is
    undone - going back past a later update would undo that one too."""
    row = _newest_with_changes()
    if row is None or row.get("undone_at"):
        return None
    return {"snapshot": row["id"], "taken_at": row.get("taken_at"),
            "words": changes_words(row.get("changes"))}


def _load_snapshot(row: dict) -> dict:
    """The saved versions, checked against the hash written when they were
    saved. Raises ValueError with words for the owner."""
    path = snapshot_dir() / Path(str(row.get("file") or "")).name
    try:
        raw = path.read_bytes()
    except OSError:
        raise ValueError("the saved list of versions from before that update is missing")
    if hashlib.sha256(raw).hexdigest() != row.get("sha256"):
        raise ValueError("the saved list of versions from before that update has been "
                         "changed since it was saved, so it is not trusted")
    try:
        doc = json.loads(raw.decode("utf-8"))
        packages = doc["packages"]
        assert doc.get("id") == row.get("id") and isinstance(packages, dict)
    except Exception:
        raise ValueError("the saved list of versions from before that update cannot be read")
    return packages


def _undo_plan(row: dict, packages: dict) -> dict:
    """{"restore": [{"name","to","now"}], "remove": [{"name","now"}]} - the
    versions come from the hash-checked snapshot, never from the index."""
    ch = row.get("changes") or {}
    restore, remove = [], []
    for name, pair in sorted((ch.get("changed") or {}).items()):
        restore.append({"name": name, "to": packages.get(name),
                        "now": pair[1] if isinstance(pair, list) and len(pair) == 2 else "?"})
    for name in sorted(ch.get("removed") or {}):
        restore.append({"name": name, "to": packages.get(name), "now": None})
    for name, now in sorted((ch.get("added") or {}).items()):
        if name in packages:
            raise ValueError("the record of that update does not match its saved list")
        remove.append({"name": name, "now": str(now)})
    for p in restore:
        if not isinstance(p["to"], str):
            raise ValueError("the record of that update does not match its saved list")
        if not _VER_RE.match(p["to"]):
            raise ValueError("a version in it looks unsafe")
    if not all(_NAME_RE.match(p["name"]) for p in restore + remove):
        raise ValueError("a package name in it looks unsafe")
    if not restore and not remove:
        raise ValueError("that update changed nothing, so there is nothing to undo")
    return {"restore": restore, "remove": remove}


def _undo_card(row: dict, plan: dict) -> tuple:
    """(detail, text) for the ONE undo card: every package, by name, with the
    exact version it goes back to."""
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(row.get("taken_at") or 0)))
    lines = [f"Undo the tool update of {when}?", ""]
    if plan["restore"]:
        lines.append("These Python packages go back to the exact version they had before:")
        lines += [f"  {p['name']}: {p['now']} back to {p['to']}" if p["now"] else
                  f"  {p['name']}: put back at {p['to']} (the update removed it)"
                  for p in plan["restore"]]
    if plan["remove"]:
        lines += ["", "The update installed these, so they are removed:"]
        lines += [f"  {p['name']} {p['now']}" for p in plan["remove"]]
    lines += ["",
              "pip downloads each old version from PyPI (pypi.org) and installs exactly that "
              "version with --no-deps, so no other package moves. Restart Atlas afterwards to "
              "use them. This update can be undone once.",
              "", "If you did not just ask for this, say no."]
    text = "\n".join(lines)
    detail = {"text": text, "what": "put back the Python package versions from before the "
                                    "last tool update",
              "snapshot": row["id"],
              "packages": [{"name": p["name"], "to": p["to"]} for p in plan["restore"]],
              "remove": [p["name"] for p in plan["remove"]],
              # Data, not prose: the gate's two-press guard for a card that
              # replaces what is there (jarvis_gate.replaces_for).
              "replaces": True, "leaves_this_pc": True}
    return detail, text


def _default_undo_runner(plan: dict) -> dict:
    import subprocess
    import sys
    import jarvis_child_env
    why = []
    steps = []
    if plan["restore"]:
        steps.append(["install", "--no-deps", "--no-input"]
                     + [f"{p['name']}=={p['to']}" for p in plan["restore"]])
    if plan["remove"]:
        steps.append(["uninstall", "-y"] + [p["name"] for p in plan["remove"]])
    for step in steps:
        proc = subprocess.run([sys.executable, "-m", "pip"] + step, capture_output=True,
                              text=True, timeout=PIP_TIMEOUT, shell=False,
                              env=jarvis_child_env.inherited())
        if proc.returncode != 0:
            why.append((proc.stderr or proc.stdout or "pip failed")[-300:])
    return {"ok": not why, "why": " ".join(why)}


def _set_undo(result: dict) -> None:
    with _A_LOCK:
        _A_STATE["undo"] = dict(result, at=time.time())


def _undo_worker(row: dict, plan: dict, gate: Callable, tier_of: Callable,
                 runner: Callable, freeze: Callable) -> None:
    try:
        detail, text = _undo_card(row, plan)
        if tier_of(UNDO_ACTION) != "ask":
            return _set_undo({"outcome": "refused", "snapshot": row["id"],
                              "words": f"{UNDO_ACTION} is not tier 'ask', so nothing was "
                                       f"put back."})
        v = gate(UNDO_ACTION, detail, text)
        if getattr(v, "tier", "unknown") != "ask" or not _person_said_yes(v):
            return _set_undo({"outcome": getattr(v, "outcome", None) or "refused",
                              "snapshot": row["id"],
                              "words": "Not approved, so nothing was put back."})
        # Read again after the wait: the files may have changed meanwhile.
        with _U_LOCK:
            now_row = next((r for r in _read_index() if r.get("id") == row["id"]), None)
        if now_row is None or now_row.get("undone_at"):
            return _set_undo({"outcome": "refused", "snapshot": row["id"],
                              "words": "That update was already undone, so nothing ran."})
        try:
            if _undo_plan(now_row, _load_snapshot(now_row)) != plan:
                raise ValueError("its saved record changed while the card waited")
        except ValueError as exc:
            return _set_undo({"outcome": "refused", "snapshot": row["id"],
                              "words": f"Nothing was put back: {exc}."})
        res = runner(plan)
        after = freeze()
        left = [p["name"] for p in plan["restore"] if after.get(p["name"]) != p["to"]] + \
               [p["name"] for p in plan["remove"] if p["name"] in after]
        ok = bool(res.get("ok")) and not left
        if ok:
            with _U_LOCK:
                rows = _read_index()
                for r in rows:
                    if r.get("id") == row["id"]:
                        r["undone_at"] = time.time()
                _write_atomic(_index_path(), json.dumps({"snapshots": rows}, indent=1))
        _audit("tool_updates.undo", {"snapshot": row["id"],
                                     "outcome": "undone" if ok else "failed"})
        _set_undo({"outcome": "undone" if ok else "failed", "snapshot": row["id"],
                   "why": str(res.get("why") or ""),
                   "words": ("The packages are back at the versions they had before the "
                             "update. Restart Atlas to use them.") if ok else
                            ("The undo did not finish: " + (", ".join(left) or "pip failed")
                             + " is not back yet. You can ask again.")})
    except Exception as exc:
        _set_undo({"outcome": "failed", "snapshot": row.get("id"),
                   "words": f"The undo failed ({type(exc).__name__})."})
    finally:
        with _A_LOCK:
            _A_STATE["running"] = False


def request_undo(body=None, *, gate: Optional[Callable] = None,
                 tier_of: Optional[Callable[[str], str]] = None,
                 spawn: Optional[Callable] = None,
                 runner: Optional[Callable[[dict], dict]] = None,
                 freeze: Optional[Callable[[], dict]] = None) -> tuple:
    """POST /api/tool_updates/undo {"snapshot": "<id>"} (the id is optional:
    the newest update that changed something). Raises ONE card, in the
    background; the answer lands in GET /api/tool_updates' apply.undo_result."""
    body = body if isinstance(body, dict) else {}
    tier_of = tier_of or _tier
    t = tier_of(UNDO_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": f"{UNDO_ACTION} is tier {t!r} in "
                                           f"jarvis-framework.toml; the undo needs a person "
                                           f"to say yes, so it must be 'ask'"}
    want = str(body.get("snapshot") or "")
    row = next((r for r in _read_index() if r.get("id") == want), None) if want \
        else _newest_with_changes()
    if row is None:
        return 409, {"ok": False, "error": "there is no saved tool update to undo"}
    if row.get("undone_at"):
        return 409, {"ok": False, "error": "that tool update was already undone"}
    try:
        plan = _undo_plan(row, _load_snapshot(row))
    except ValueError as exc:
        return 409, {"ok": False, "error": str(exc)}
    with _A_LOCK:
        if _A_STATE["running"]:
            return 409, {"ok": False, "error": "an update or undo is already waiting on a "
                                               "card - answer that first"}
        _A_STATE.update(running=True, undo=None)
    try:
        (spawn or _spawn)(lambda: _undo_worker(row, plan, gate or _gate, tier_of,
                                               runner or _default_undo_runner,
                                               freeze or _default_freeze))
    except Exception:
        with _A_LOCK:
            _A_STATE["running"] = False
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True, "snapshot": row["id"], "plan": plan,
                 "words": changes_words(row.get("changes")),
                 "message": "One card lists every package and the version it goes back "
                            "to. Nothing changes unless you say yes."}


def _reset_for_tests() -> None:
    with _P_LOCK:
        _P_STATE["pending"].clear()
        _P_STATE["last"].clear()
        _P_STATE["latest"].clear()
    with _R_LOCK:
        _R_STATE["report"] = None
        _R_STATE["loaded"] = True      # tests never read an old report from disk
    with _C_LOCK:
        _C_STATE["running"] = False
    with _A_LOCK:
        _A_STATE.update(running=False, queue=[], results=[], changes=None, undo=None)
