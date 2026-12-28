"""jarvis_ollama_update.py - notice a newer Ollama, and update it on one card.

Ollama is the program that runs the local AI models. This module:

  * CHECKS (read-only) the newest official release at
    api.github.com/repos/ollama/ollama/releases/latest, against the version on
    this PC. The first check asks on one card; after that yes it also looks
    once a day, until the owner says "stop checking for Ollama updates".
    Nothing about this PC or the owner is sent.
  * UPDATES only on a card for THAT ONE update (action `update_ollama`, tier
    "ask"): downloads the official OllamaSetup.exe from that release (resuming
    after a dropped connection), checks its size and SHA-256, checks Windows'
    signature says it is signed by "Ollama Inc." and the file's version is the
    one on the card, stops the model servers, installs silently, starts again
    what it stopped, and says how it went. Any check that fails deletes the file
    and changes nothing.

It never updates by itself, never approves anything, and never runs any other
file. The version it replaced is written down (`ollama-update.json`) with the
address of that release's installer, so the owner can go back by hand.

No new HTTP route: both apps reach this through chat ("is there a newer
Ollama?", "update Ollama"), and the cards arrive like any other. Windows only.
Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlsplit

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - tests, bare checkout
    fw = None

#: The card for one update.
ACTION = "update_ollama"
#: The card for "may Atlas look on GitHub": the tool-update check's own action.
CHECK_ACTION = "check_tool_updates"

RELEASE_URL = "https://api.github.com/repos/ollama/ollama/releases/latest"
#: The only place an installer may come from, and where GitHub redirects it.
DOWNLOAD_PREFIX = "https://github.com/ollama/ollama/releases/download/"
REDIRECT_HOSTS = ("github.com", "objects.githubusercontent.com",
                  "release-assets.githubusercontent.com")
INSTALLER = "OllamaSetup.exe"
SIGNER = re.compile(r'(?:^|, )CN="?Ollama Inc\.?"?(?:,|$)')
UA = "Atlas-ollama-update"

CHECK_EVERY = 24 * 3600
TRIES = 8
DELAYS = (5, 10, 20, 40, 60, 120, 300)
INSTALL_TIMEOUT = 900
BACK_UP_SECONDS = 120
APP_TASK_PREFIX = "Jarvis Ollama - App"
#: Where a model server may be answering; asked before and after.
PORTS = (11434, 11435, 11436, 11450)

CHECK_CARD = "\n".join([
    "Let Atlas look for newer versions of Ollama, the program that runs your "
    "local AI models?",
    "",
    "Atlas will ask GitHub (api.github.com) what Ollama's newest release is, now and "
    "once a day after this. Nothing about you or your PC is sent.",
    "",
    "It only looks. Installing a new version is always a separate card. Say \"stop "
    "checking for Ollama updates\" to turn the daily look off.",
    "",
    "If you did not just ask for this, say no.",
])

_LOCK = threading.Lock()
#: state: "" (nothing), "asking", "downloading", "checking", "installing",
#: "restarting", "done", "failed", "declined". words: what to tell the owner.
_STATE: dict = {"state": "", "words": ""}
_WATCHING = False


# --------------------------------------------------------------------------
#   Small shared things
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    return Path(env) if env else Path.home() / ".openjarvis"


def _record_path() -> Path:
    return _config_dir() / "ollama-update.json"


def record() -> dict:
    try:
        data = json.loads(_record_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _remember(**fields) -> None:
    data = dict(record(), **fields)
    path = _record_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _say(state: str, words: str) -> None:
    with _LOCK:
        _STATE.update(state=state, words=words)
    try:
        import jarvis_events
        jarvis_events.BUS.publish("model", {"ref": "Ollama", "words": words,
                                            "download": {"state": "info"}})
    except Exception:
        pass


def status() -> dict:
    with _LOCK:
        return dict(_STATE)


def busy() -> bool:
    return status()["state"] in ("asking", "downloading", "checking",
                                 "installing", "restarting")


def _lockdown_on() -> bool:
    try:
        import jarvis_tool_updates
        return bool(jarvis_tool_updates._lockdown_on())
    except Exception:
        return False


def _gate(action: str, detail: dict, prompt: str):
    try:
        import jarvis_gate
    except Exception as exc:
        class _No:
            allowed, tier, outcome, reason = False, "unknown", "refused", str(exc)
        return _No()
    return jarvis_gate.check(action, detail=detail, prompt=prompt)


def _person_said_yes(v) -> bool:
    return (getattr(v, "tier", None) == "ask" and bool(getattr(v, "allowed", False))
            and getattr(v, "outcome", "") == "approved")


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, daemon=True).start()


def _child_env() -> Optional[dict]:
    try:
        import jarvis_child_env
        return jarvis_child_env.inherited()
    except Exception:
        return None


def _run(argv: list, timeout: float = 60, env: Optional[dict] = None) -> tuple:
    """(exit code, output). Never a shell."""
    done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                          shell=False, env=env or _child_env(),
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return done.returncode, (done.stdout or "") + (done.stderr or "")


# --------------------------------------------------------------------------
#   Versions
# --------------------------------------------------------------------------

def _key(version: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", str(version))[:4])


def newer(latest: str, installed: str) -> bool:
    return bool(_key(latest)) and bool(_key(installed)) and _key(latest) > _key(installed)


def ollama_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Programs" / "Ollama"


def installed_version() -> str:
    exe = ollama_dir() / "ollama.exe"
    found = str(exe) if exe.is_file() else shutil.which("ollama")
    if not found:
        return ""
    try:
        _, out = _run([found, "--version"], timeout=30)
    except Exception:
        return ""
    # A running server of another version adds a second line about the client;
    # the client's is the file on disk, so it wins.
    m = re.search(r"client version is (\d+\.\d+\.\d+)", out) or \
        re.search(r"version is (\d+\.\d+\.\d+)", out)
    return m.group(1) if m else ""


def _fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def latest_release(fetch: Optional[Callable] = None) -> dict:
    """{version, url, size, sha256} of the official Windows installer, or raise."""
    data = (fetch or _fetch_json)(RELEASE_URL)
    version = str(data.get("tag_name") or "").lstrip("v")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or data.get("prerelease") or data.get("draft"):
        raise ValueError("GitHub's newest release has no version this reads")
    for asset in data.get("assets") or ():
        if asset.get("name") == INSTALLER:
            url = str(asset.get("browser_download_url") or "")
            if not url.startswith(f"{DOWNLOAD_PREFIX}v{version}/"):
                raise ValueError("the installer's address is not Ollama's own release")
            digest = str(asset.get("digest") or "")
            return {"version": version, "url": url, "size": int(asset.get("size") or 0),
                    "sha256": digest[7:] if digest.startswith("sha256:") else ""}
    raise ValueError("that release has no Windows installer")


def check_now(*, fetch: Optional[Callable] = None,
              installed: Optional[Callable] = None) -> dict:
    """Look once. Returns {ok, installed, latest, newer, words}."""
    have = (installed or installed_version)()
    if not have:
        return {"ok": False, "words": "I could not find Ollama on this PC, so there "
                                      "is nothing to compare."}
    try:
        rel = latest_release(fetch)
    except Exception as exc:
        return {"ok": False, "installed": have,
                "words": f"I could not ask GitHub for Ollama's newest version "
                         f"({type(exc).__name__}). This PC has {have}."}
    is_new = newer(rel["version"], have)
    words = (f"A newer Ollama is out: {rel['version']}. This PC has {have}. Say "
             f"\"update Ollama\" and I will ask before anything is installed.") if is_new \
        else f"Ollama is up to date ({have})."
    return {"ok": True, "installed": have, "latest": rel["version"], "newer": is_new,
            "release": rel, "words": words}


# --------------------------------------------------------------------------
#   Asking to check, and checking once a day
# --------------------------------------------------------------------------

def checking_allowed() -> bool:
    return record().get("check") is True


def stop_checking() -> str:
    _remember(check=False)
    return ("I have stopped looking for newer Ollama versions. Ask \"is there a newer "
            "Ollama?\" whenever you like.")


def request_check(*, gate: Optional[Callable] = None, spawn: Optional[Callable] = None,
                  **kw) -> str:
    """The words to answer "is there a newer Ollama?" with."""
    if _lockdown_on():
        return "Lockdown is on, so I did not look online for a newer Ollama."
    if checking_allowed():
        return check_now(**kw)["words"]

    def ask():
        v = (gate or _gate)(CHECK_ACTION, {"text": CHECK_CARD, "leaves_this_pc": True,
                                           "what": "look for a newer Ollama"}, CHECK_CARD)
        if _person_said_yes(v):
            _remember(check=True)
            _say("", check_now(**kw)["words"])

    (spawn or _spawn)(ask)
    return ("Looking for a newer Ollama means asking GitHub, so I raised one approval "
            "card. Say yes to it, then ask me again.")


def watch_once(**kw) -> None:
    """The daily look: says so once per new version, never does anything."""
    if not checking_allowed() or _lockdown_on():
        return
    found = check_now(**kw)
    if found.get("newer") and record().get("announced") != found["latest"]:
        _remember(announced=found["latest"])
        _say("", found["words"])


def start_watching() -> None:
    global _WATCHING
    with _LOCK:
        if _WATCHING:
            return
        _WATCHING = True

    def loop():
        time.sleep(120)
        while True:
            try:
                watch_once()
            except Exception:
                pass
            time.sleep(CHECK_EVERY)

    _spawn(loop)


# --------------------------------------------------------------------------
#   Download and prove the installer
# --------------------------------------------------------------------------

class Refused(Exception):
    """The message is what the owner is told."""


def _open(url: str, start: int):
    headers = {"User-Agent": UA}
    if start:
        headers["Range"] = f"bytes={start}-"
    r = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120)
    host = (urlsplit(r.geturl()).hostname or "").lower()
    if urlsplit(r.geturl()).scheme != "https" or host not in REDIRECT_HOSTS:
        r.close()
        raise Refused("The download was sent somewhere other than GitHub, so I "
                      "stopped. Nothing was installed.")
    return r


def download(rel: dict, folder: Path, *, opener: Optional[Callable] = None,
             sleep: Callable = time.sleep, say: Callable = _say) -> Path:
    """Fetch the installer, carrying on after a dropped connection."""
    opener = opener or _open
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / f"OllamaSetup-{rel['version']}.exe"
    part = final.with_suffix(".part")
    failures, shown = 0, -1
    while True:
        have = part.stat().st_size if part.is_file() else 0
        if rel["size"] and have >= rel["size"]:
            break
        got_before = have
        try:
            with opener(rel["url"], have) as r:
                if have and getattr(r, "status", 206) != 206:
                    have = got_before = 0
                with open(part, "ab" if have else "wb") as out:
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
                        have += len(chunk)
                        step = have * 10 // rel["size"] if rel["size"] else 0
                        if step != shown:
                            shown = step
                            say("downloading", f"Downloading Ollama {rel['version']}… "
                                               f"{step * 10}%")
            if not rel["size"] or have >= rel["size"]:
                break
        except (urllib.error.URLError, OSError) as exc:
            if isinstance(exc, urllib.error.HTTPError) and exc.code < 500 and exc.code != 429:
                raise Refused(f"GitHub refused the download ({exc.code}).")
        now = part.stat().st_size if part.is_file() else 0
        failures = 1 if now > got_before else failures + 1
        if failures >= TRIES:
            raise Refused(f"The connection kept dropping. I tried {TRIES} times, kept what "
                          f"I had, and stopped. Say \"update Ollama\" to carry on.")
        say("downloading", f"The connection dropped. Reconnecting (try {failures + 1} of "
                           f"{TRIES}); what has downloaded is kept.")
        sleep(DELAYS[min(failures - 1, len(DELAYS) - 1)])
    os.replace(part, final)
    return final


def read_signature(path: Path) -> dict:
    """{status, subject, version} as Windows reports them."""
    script = ("$s = Get-AuthenticodeSignature -LiteralPath $env:ATLAS_FILE; "
              "[pscustomobject]@{status = [string]$s.Status; "
              "subject = [string]$s.SignerCertificate.Subject; "
              "version = [string](Get-Item -LiteralPath $env:ATLAS_FILE).VersionInfo"
              ".ProductVersion} | ConvertTo-Json -Compress")
    env = _child_env() or dict(os.environ)
    env["ATLAS_FILE"] = str(path)
    code, out = _run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                     timeout=300, env=env)
    if code != 0:
        raise Refused("Windows could not check the installer's signature, so I did not "
                      "run it.")
    return json.loads(out.strip().splitlines()[-1])


def verify(path: Path, rel: dict, *, signature: Optional[Callable] = None) -> None:
    """Raise Refused unless this is exactly the official installer on the card."""
    if rel["size"] and path.stat().st_size != rel["size"]:
        raise Refused("The download's size is wrong, so I did not run it.")
    if rel["sha256"]:
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                digest.update(block)
        if digest.hexdigest() != rel["sha256"].lower():
            raise Refused("The download does not match GitHub's fingerprint, so I did "
                          "not run it.")
    sig = (signature or read_signature)(path)
    if sig.get("status") != "Valid" or not SIGNER.search(str(sig.get("subject") or "")):
        raise Refused("Windows does not say this installer is signed by Ollama Inc., so I "
                      "did not run it.")
    if _key(sig.get("version")) != _key(rel["version"]):
        raise Refused(f"The installer says it is version {sig.get('version')}, not "
                      f"{rel['version']}, so I did not run it.")


# --------------------------------------------------------------------------
#   Stopping, installing, starting again
# --------------------------------------------------------------------------

def _answers(port: int) -> bool:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{port}/api/version", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def _process_running(image: str) -> bool:
    _, out = _run(["tasklist", "/FI", f"IMAGENAME eq {image}", "/FO", "CSV", "/NH"])
    return image.lower() in out.lower()


class Pc:
    """What the update does to this PC. A test passes its own."""

    def __init__(self):
        import jarvis_model_lanes
        self.lanes = jarvis_model_lanes

    def snapshot(self) -> dict:
        tasks = self.lanes.scheduled_tasks()
        running = []
        for lane in self.lanes.LANES:
            name = self.lanes.task_for(lane, tasks)
            if name and self.lanes.task_running(name):
                running.append(name)
        # The owner may start the tray app with a task of its own (to pin it to
        # one card); starting the program directly would lose that.
        app_task = next((t for t in tasks if t.startswith(APP_TASK_PREFIX)), "")
        return {"tasks": running, "app": _process_running("ollama app.exe"),
                "app_task": app_task,
                "ports": [p for p in PORTS if _answers(p)]}

    def stop(self, before: dict) -> None:
        # The lane watchdog would otherwise restart a lane in the middle.
        self.lanes.hold(INSTALL_TIMEOUT + BACK_UP_SECONDS)
        for name in before["tasks"]:
            _run(["schtasks", "/end", "/tn", name])
        for image in ("ollama app.exe", "ollama.exe", "ollama_llama_server.exe"):
            _run(["taskkill", "/F", "/T", "/IM", image])
        time.sleep(3)

    def install(self, path: Path) -> int:
        code, _ = _run([str(path), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                       timeout=INSTALL_TIMEOUT)
        return code

    def start(self, before: dict) -> list:
        """Start what was stopped; the ports that did not come back."""
        # The installer may have opened the tray app itself. With a task of its
        # own, close that copy first - before the lanes start, since /T only
        # takes the app's own children with it.
        if before.get("app_task"):
            _run(["taskkill", "/F", "/T", "/IM", "ollama app.exe"])
            if before["app"]:
                _run(["schtasks", "/run", "/tn", before["app_task"]])
        for name in before["tasks"]:
            _run(["schtasks", "/run", "/tn", name])
        if before["app"] and not before.get("app_task") \
                and not _process_running("ollama app.exe"):
            subprocess.Popen([str(ollama_dir() / "ollama app.exe")], env=_child_env(),
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        deadline = time.monotonic() + BACK_UP_SECONDS
        down = list(before["ports"])
        while down and time.monotonic() < deadline:
            down = [p for p in down if not _answers(p)]
            if down:
                time.sleep(3)
        self.lanes.release()
        return down


def _port_words(down: list) -> str:
    if not down:
        return ""
    words = (" Not back yet: the model server on port " +
             ", ".join(str(p) for p in down) + ".")
    if 11450 in down:
        words += " Open Presets and pick your preset again to bring the big model back."
    return words


def run_update(rel: dict, had: str, *, pc=None, opener: Optional[Callable] = None,
               signature: Optional[Callable] = None, installed: Optional[Callable] = None,
               folder: Optional[Path] = None, sleep: Callable = time.sleep) -> str:
    """After the yes. Returns the report (also said through `_say`)."""
    folder = folder or _config_dir() / "ollama-update"
    path = None
    try:
        path = download(rel, folder, opener=opener, sleep=sleep)
        _say("checking", "Checking the installer is really Ollama's…")
        verify(path, rel, signature=signature)
        pc = pc or Pc()
        before = pc.snapshot()
        _remember(previous=had,
                  previous_installer=f"{DOWNLOAD_PREFIX}v{had}/{INSTALLER}")
        code, down = 1, list(before["ports"])
        try:
            _say("installing", f"Stopping the model servers and installing Ollama "
                               f"{rel['version']}. Chat pauses for a few minutes.")
            pc.stop(before)
            code = pc.install(path)
        finally:
            _say("restarting", "Starting the model servers again…")
            down = pc.start(before)
        now = (installed or installed_version)()
        if code == 0 and _key(now) == _key(rel["version"]):
            words = (f"Ollama is updated from {had} to {now}." + _port_words(down) +
                     f" To go back, run the {had} installer from "
                     f"{DOWNLOAD_PREFIX}v{had}/{INSTALLER}.")
            state = "done"
            path.unlink(missing_ok=True)
        else:
            words = (f"The Ollama update did not finish (the installer answered {code}; "
                     f"the version now is {now or 'unknown'}, it was {had})." +
                     _port_words(down))
            state = "failed"
    except Refused as exc:
        words, state = str(exc), "failed"
        if path is not None and path.is_file():
            path.unlink()          # never keep a file that failed its checks
    except Exception as exc:
        words = f"The Ollama update stopped ({type(exc).__name__})."
        state = "failed"
    _say(state, words)
    return words


def risk_line(had: str, new: str) -> str:
    """How big the change is, for the card. Ollama's versions start with 0, so
    a change in the second number can change how things work."""
    old = [int(n) for n in re.findall(r"\d+", str(had))[:2]]
    now = [int(n) for n in re.findall(r"\d+", str(new))[:2]]
    big = len(old) < 2 or len(now) < 2 or old != now
    return ("Risk: " + ("this is a big version jump. " if big else "this is a small fix. ")
            + "A new Ollama can change how your models run or use your graphics cards.")


def card_text(rel: dict, had: str) -> str:
    size = f"about {rel['size'] / 2**30:.1f} GB" if rel["size"] else "size not given"
    return "\n".join([
        f"Update Ollama from {had} to {rel['version']}?",
        "",
        f"Atlas downloads Ollama's official installer from GitHub ({size}), checks it is "
        "signed by Ollama Inc., then stops your local models, installs it and starts them "
        "again. Chat pauses for a few minutes.",
        "",
        risk_line(had, rel["version"]),
        "",
        f"The version you have now ({had}) is written down, so you can go back by "
        "installing it again.",
        "",
        "If you did not just ask for this, say no.",
    ])


def request_update(*, gate: Optional[Callable] = None, spawn: Optional[Callable] = None,
                   fetch: Optional[Callable] = None, installed: Optional[Callable] = None,
                   runner: Optional[Callable] = None, windows: Optional[bool] = None) -> str:
    """The words to answer "update Ollama" with; the card and work follow."""
    if not (os.name == "nt" if windows is None else windows):
        return "Updating Ollama from here works on Windows only. Nothing was changed."
    if _lockdown_on():
        return "Lockdown is on, so nothing was downloaded."
    with _LOCK:
        if _STATE["state"] in ("asking", "downloading", "checking", "installing",
                               "restarting"):
            return "An Ollama update is already under way. " + _STATE["words"]
        _STATE.update(state="asking", words="It is waiting for your approval.")
    # The person asked, so this one look needs no earlier yes to the daily check:
    # the update card itself says it goes to GitHub.
    found = check_now(fetch=fetch, installed=installed)
    if not found.get("newer"):
        with _LOCK:
            _STATE.update(state="", words="")
        return found["words"] + " Nothing was installed."
    rel, had = found["release"], found["installed"]

    def ask_then_run():
        text = card_text(rel, had)
        try:
            v = (gate or _gate)(ACTION, {"text": text, "what": "update Ollama",
                                         "from": had, "to": rel["version"],
                                         "leaves_this_pc": True}, text)
            if not _person_said_yes(v):
                _say("declined", "Ollama was not updated: the card was not approved.")
                return
            (runner or run_update)(rel, had)
        except Exception as exc:
            _say("failed", f"The Ollama update stopped ({type(exc).__name__}).")

    (spawn or _spawn)(ask_then_run)
    return (f"Ollama {rel['version']} is out (you have {had}). I raised one approval card; "
            f"nothing is downloaded or installed unless you say yes.")


def progress_words() -> str:
    st = status()
    if st["words"]:
        return st["words"]
    prev = record().get("previous")
    return ("No Ollama update is running." +
            (f" The version before the last update was {prev}." if prev else ""))
