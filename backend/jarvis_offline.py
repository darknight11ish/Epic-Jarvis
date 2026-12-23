"""jarvis_offline.py - offline mode: Atlas stops all its own internet use.

WHAT THE OWNER ASKED (2026-12-22): a switch, in chat and in Settings on both
apps. On is at once; off asks for one approval card. Meshnet and the home
network stay. Jobs that need the internet pause and resume. A Windows firewall
block (scripts/offline-firewall.ps1) is an optional extra the owner may run;
nothing here needs it.

HOW IT HOLDS, IN PLAIN WORDS
  1. Every connection this Python program opens is checked. While offline mode
     is on, only this PC, the home network and Meshnet are allowed; anything
     else fails with the sentence BLOCKED.
  2. The local helpers that would go out to the internet on Atlas's behalf are
     refused too: the web-search box (SearXNG) and the cloud proxy on this PC,
     and programs such as git, pip or docker when asked to download or upload.
  3. Features say so plainly, and jobs that need the internet wait.

WHAT IT CANNOT HOLD, and says so: a program Atlas does not start itself
(Docker's own containers, Ollama's own update check), and a library that does
its networking below Python (the DuckDuckGo one - which is refused at the
search itself). The firewall block is the belt for those.

FAIL CLOSED: a settings file that exists but cannot be read means ON.
"""
from __future__ import annotations

import ipaddress
import json
import os
import socket
import subprocess
import threading
import time
import urllib.parse
import uuid
from pathlib import Path
from typing import Callable, Optional

#: The row's id on "What asks first". Not a gate action: turning offline mode off
#: is asked under jarvis_asks_first.LOOSEN_ACTION.
ROW_ID = "offline"
LABEL = "Offline mode"
DETAIL = ("Atlas stops using the internet. Chat, memory, lists, reminders and your home "
          "network keep working, and your phone still connects over Meshnet. Jobs that "
          "need the internet wait. Turning it off is approved on the PC.")
BLOCKED = "Offline mode is on, so Atlas did not use the internet."
ON_SAYS = ("Offline mode is on: Atlas is not using the internet. Your phone still connects "
           "over Meshnet. Jobs that need the internet are waiting.")
OFF_SAYS = "Offline mode is off."
DONE_ON = ("Offline mode is on. Atlas has stopped using the internet; downloads and watches "
           "that need it wait until you turn it off.")
ALREADY_ON = "Offline mode is already on."
ALREADY_OFF = "Offline mode is already off."
WAITING = ("I raised an approval card. Approve it on the PC and offline mode turns off; "
           "until then it stays on.")
CARD = ("Turn off offline mode?\n\nAtlas will be able to use the internet again, and jobs "
        "that were waiting carry on.")
_DAMAGED = ("The offline mode file on this PC could not be read, so offline mode counts "
            "as on.")

_CACHE: dict = {}
_LOCK = threading.Lock()
_STATE: dict = {"pending": "", "withdrawn": set(), "last": ""}


def state_path() -> Path:
    import jarvis_asks_first as AF
    return AF._config_dir() / "offline-mode.json"


def setting() -> dict:
    """{"on": bool, "why": str}. No file: off. Unreadable: on."""
    try:
        p = state_path()
        st = os.stat(p)
    except FileNotFoundError:
        return {"on": False, "why": ""}
    except Exception:                                        # noqa: BLE001
        return {"on": True, "why": _DAMAGED}
    key = (str(p), st.st_mtime_ns, st.st_size)
    if _CACHE.get("key") == key:
        return dict(_CACHE["value"])
    try:
        on_ = json.loads(p.read_text(encoding="utf-8")).get("on")
        value = {"on": on_, "why": ""} if isinstance(on_, bool) else {"on": True,
                                                                       "why": _DAMAGED}
    except FileNotFoundError:
        return {"on": False, "why": ""}
    except Exception:                                        # noqa: BLE001
        value = {"on": True, "why": _DAMAGED}
    _CACHE.update(key=key, value=value)
    return dict(value)


def on() -> bool:
    """Is offline mode on? What every other module asks. Never raises."""
    try:
        return setting()["on"] is True
    except Exception:                                        # noqa: BLE001
        return True


def set_state(value: bool) -> None:
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps({"on": bool(value), "changed": time.time()}), encoding="utf-8")
    os.replace(tmp, p)
    _CACHE.clear()


def wait_until_online(cancel=None, poll: float = 2.0,
                      sleep: Optional[Callable[[float], None]] = None) -> bool:
    """Block while offline mode is on. False if `cancel` (an Event) was set."""
    while on():
        if cancel is not None and cancel.is_set():
            return False
        (sleep or time.sleep)(poll)
    return True


def status() -> dict:
    st = setting()
    with _LOCK:
        waiting = bool(_STATE["pending"])
        last = _STATE["last"]
    return {"on": st["on"], "waiting": waiting, "why": st["why"], "last": last,
            "label": LABEL, "detail": DETAIL, "says": ON_SAYS if st["on"] else OFF_SAYS}


def _publish(value: bool) -> None:
    try:
        import jarvis_events
        import jarvis_asks_first as AF
        jarvis_events.BUS.publish("lockdown", {"on": AF.lockdown_on(), "offline": bool(value)})
    except Exception:                                        # noqa: BLE001
        pass


def _decide(pid: str, gate: Callable, tier_of: Callable) -> None:
    import jarvis_asks_first as AF
    detail = {"text": CARD, "what": "turn off offline mode", "setting": ROW_ID,
              "to": False, "leaves_this_pc": False}
    said = "The card was not approved, so offline mode is still on."
    try:
        v = gate(AF.LOOSEN_ACTION, detail, CARD)
        yes = (getattr(v, "tier", "") == "ask" and tier_of(AF.LOOSEN_ACTION) == "ask"
               and AF._person_said_yes(v))
    except Exception:                                        # noqa: BLE001
        yes = False
    with _LOCK:
        if _STATE["pending"] == pid:
            _STATE["pending"] = ""
        withdrawn = pid in _STATE["withdrawn"]
        _STATE["withdrawn"].discard(pid)
        if yes and not withdrawn:
            try:
                set_state(False)
                said = "You approved the card, so offline mode is off."
            except Exception:                                # noqa: BLE001
                said = "It was approved, but the setting could not be saved; still on."
        _STATE["last"] = said
    AF._audit("offline.card", {"on": on()})
    _publish(on())


def request(value, *, gate: Optional[Callable] = None, tier_of: Optional[Callable] = None,
            spawn: Optional[Callable] = None) -> tuple:
    """On: at once, never a card. Off: ONE approval card. (code, body)."""
    import jarvis_asks_first as AF
    if not isinstance(value, bool):
        return 400, {"ok": False, "error": 'need {"action": "offline", "ask": true|false}'}
    if value:
        with _LOCK:
            if _STATE["pending"]:
                _STATE["withdrawn"].add(_STATE["pending"])
                _STATE["pending"] = ""
            st = setting()
            if st["on"] and not st["why"]:
                return 200, {"ok": True, "changed": False, "message": ALREADY_ON}
            try:
                set_state(True)
            except Exception as exc:                         # noqa: BLE001
                return 500, {"ok": False, "error": "could not turn offline mode on "
                                                   f"({type(exc).__name__})"}
        AF._audit("offline.on", {"on": True})
        _publish(True)
        return 200, {"ok": True, "changed": True, "message": DONE_ON}
    if not on():
        return 200, {"ok": True, "changed": False, "message": ALREADY_OFF}
    gate, tier_of = gate or AF._gate, tier_of or AF._tier
    if tier_of(AF.LOOSEN_ACTION) != "ask":
        return 503, {"ok": False, "error": "Turning offline mode off needs your yes, and "
                                           "the settings file does not ask for one."}
    with _LOCK:
        if _STATE["pending"]:
            return 409, {"ok": False, "error": "A card to turn offline mode off is already "
                                               "waiting - answer it first."}
        pid = _STATE["pending"] = uuid.uuid4().hex
    try:
        (spawn or AF._spawn)(lambda: _decide(pid, gate, tier_of))
    except Exception:                                        # noqa: BLE001
        with _LOCK:
            _STATE["pending"] = ""
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True, "message": WAITING}


# --------------------------------------------------------------------------
#   The guard
# --------------------------------------------------------------------------

class OfflineModeError(OSError):
    """A connection or program refused because offline mode is on."""

    def __init__(self, what: str = BLOCKED):
        super().__init__(what)


#: Names that stay on the home network or Meshnet.
_LOCAL_SUFFIXES = (".local", ".lan", ".home", ".home.arpa", ".internal", ".localhost",
                   ".nord", ".ts.net")
_CGNAT = ipaddress.ip_network("100.64.0.0/10")          # Meshnet and Tailscale
#: Programs on this PC that pass Atlas's words on to the internet: the cloud
#: proxy and OpenJarvis. (SearXNG is refused at the search itself.)
_RELAYS = (("LITELLM_URL", "http://127.0.0.1:4000"), ("JARVIS_URL", "http://127.0.0.1:8000"))


def address_ok(host) -> bool:
    """May this address be reached while offline mode is on?"""
    h = host.decode("ascii", "replace") if isinstance(host, bytes) else str(host or "")
    h = h.strip("[]").split("%", 1)[0].lower().rstrip(".")
    if not h:
        return True
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return h == "localhost" or "." not in h or h.endswith(_LOCAL_SUFFIXES)
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_unspecified
            or (ip.version == 4 and ip in _CGNAT))


def _relay_ports() -> set:
    out = set()
    for env, default in _RELAYS:
        try:
            u = urllib.parse.urlsplit(os.environ.get(env) or default)
            if address_ok(u.hostname) and u.port:
                out.add(u.port)
        except ValueError:
            pass
    return out


def _refused(address) -> bool:
    if not isinstance(address, tuple) or len(address) < 2 or not on():
        return False
    host = str(address[0])
    if not address_ok(host):
        return True
    return host in ("127.0.0.1", "::1", "localhost") and address[1] in _relay_ports()


#: program -> the words in its arguments that mean "go online". None: always.
_ONLINE_PROGRAMS = {
    "git": {"fetch", "pull", "push", "clone", "ls-remote", "submodule"},
    "pip": {"install", "download", "index"}, "pip3": {"install", "download", "index"},
    "npm": {"install", "i", "ci", "add", "update", "exec"}, "pnpm": {"install", "add"},
    "npx": None, "winget": None, "curl": None, "wget": None, "gh": None,
    "cargo": {"install", "fetch", "update", "add", "search", "publish"},
    "docker": {"pull", "push", "login"}, "ollama": {"pull", "push"},
}


def command_goes_online(args) -> bool:
    """Would this command line use the internet? (Best effort, by its words.)"""
    if isinstance(args, (str, bytes)):
        words = (args.decode("utf-8", "replace") if isinstance(args, bytes) else args).split()
    else:
        words = [os.fsdecode(a) if isinstance(a, (bytes, os.PathLike)) else str(a)
                 for a in (args or ())]
    if not words:
        return False
    name = os.path.basename(words[0].strip('"')).lower()
    name = name.rsplit(".", 1)[0] if name.endswith((".exe", ".cmd", ".bat")) else name
    rest = words[1:]
    if name in ("py", "python", "python3", "pythonw") and "-m" in rest:
        i = rest.index("-m")
        name, rest = (rest[i + 1] if i + 1 < len(rest) else ""), rest[i + 2:]
    if name not in _ONLINE_PROGRAMS:
        return False
    verbs = _ONLINE_PROGRAMS[name]
    return verbs is None or any(w.lower() in verbs for w in rest)


_INSTALLED = False


def install() -> str:
    """Put the check around this process's connections and programs. Safe to
    call twice; while offline mode is off it changes nothing."""
    global _INSTALLED
    if _INSTALLED:
        return "  offline    ready"
    _INSTALLED = True
    real_connect, real_connect_ex = socket.socket.connect, socket.socket.connect_ex
    real_getaddrinfo, real_popen = socket.getaddrinfo, subprocess.Popen.__init__

    def connect(self, address):
        if _refused(address):
            raise OfflineModeError()
        return real_connect(self, address)

    def connect_ex(self, address):
        if _refused(address):
            raise OfflineModeError()
        return real_connect_ex(self, address)

    def getaddrinfo(host, *args, **kwargs):
        if host is not None and not address_ok(host) and on():
            raise OfflineModeError()
        return real_getaddrinfo(host, *args, **kwargs)

    def popen(self, args, *a, **k):
        if command_goes_online(args) and on():
            raise OfflineModeError()
        real_popen(self, args, *a, **k)

    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex
    socket.getaddrinfo = getaddrinfo
    subprocess.Popen.__init__ = popen
    return "  offline    ready" + ("  (offline mode is ON)" if on() else "")
