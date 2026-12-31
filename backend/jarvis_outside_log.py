"""jarvis_outside_log.py - "What left this PC": every outside connection, in plain words.

THE OWNER'S ASK (2026-12-21): a screen on both apps listing every outside
connection - WHEN, WHICH FEATURE, WHICH SERVICE, HOW BIG - never the content and
never a secret, kept on the PC, "covering EVERY exit path (the cloud egress gate
is only one)", with a plain note of anything it cannot see.

WHY A SOCKET HOOK, NOT A CALL IN EACH FEATURE. The backend reaches the outside
from some 66 modules (`urllib`, `http.client`, `smtplib`, `imaplib`, the chatbot
drivers, the model downloaders ...). A line added to each one is a line the next
feature forgets. So this module watches the one place they all end: Python's own
`socket.connect`. Every connection the backend process makes to anything but
this PC itself goes through it, whichever library opened it, so a feature added
tomorrow is covered the day it is written. `jarvis_egress_gate` stays what it is
(the question "may this go out?" asked BEFORE a cloud call); this is the record
of what DID go out, from every path, gate or no gate.

WHAT IS KEPT (and nothing else): the minute, the feature (named from the
`jarvis_*` module that was running), the host name (never a path, never a query,
never a header - the socket does not even see those), whether it was the
internet or the home network, how many connections, and bytes out and in. Never
a word of what was said, never a key or a token. Kept in `outside-log.jsonl`
beside the other settings, on this PC only, and never sent anywhere. The stated
30-day/20,000-row cap is not enforced; with recording off, old rows stay until
the owner deletes them.

RECORDING IS OFF BY DEFAULT (the owner, 2026-12-30: no logs unless consented to
or essential). `install()` only wires the read-only route; it does not call
`start()`. The hook remains here for tests and a future explicit opt-in, and no
production caller starts it. The screen says the list is not being kept. Old
rows stay in `outside-log.jsonl` until the owner deletes them.

WHAT IT CANNOT SEE (`CANNOT_SEE`, shown under the list in both apps, and
`docs/OUTSIDE-EXITS.md` is the inventory those sentences come from):
  * what other programs do on their own - the desktop app's own update check,
    Ollama downloading a model, `git`, `pip` and the other helper programs Atlas
    starts - they open their own connections, outside this process;
  * the phone's own connections (its update download);
  * a page open in the owner's own browser;
  * sizes are the words and files handed to the connection, not the exact bytes
    on the wire;
  * behind a proxy or VPN the address shown is the proxy's.

`test_outside_exits.py` fails when a backend module starts using a network
library that the inventory does not list, so a new exit cannot appear quietly.

Never raises into a caller: every hook is wrapped, a failure here costs a log
line and never a connection. Standard library only.
"""

from __future__ import annotations

import atexit
import ipaddress
import json
import os
import socket
import ssl
import sys
import threading
import time
from pathlib import Path
from typing import Optional

FILE_NAME = "outside-log.jsonl"
PATH = "/api/outside-log"
KEEP_DAYS = 30
MAX_ROWS = 20000
DEFAULT_DAYS = 7
MAX_ITEMS = 300
FLUSH_EVERY = 15.0

TITLE = "What left this PC"
NOTE = ("This list is off. Atlas is not recording outside connections. Old rows stay on "
        "this PC until you delete them.")
NONE = "Nothing has left this PC in this time."
NOT_RUNNING = "Atlas is not keeping this list. Nothing new is recorded."

#: Said under the list in both apps. Plain words; each is a real limit.
CANNOT_SEE = (
    "Other programs open their own connections, which this list does not see: the Atlas "
    "desktop app's own update check, Ollama downloading a model, and helper programs Atlas "
    "starts such as git and pip.",
    "Your phone's own connections (such as its update download) are not here.",
    "Sizes are the words and files handed to the connection, so they are close, not exact.",
    "Behind a proxy or VPN you see its address, not the site's.",
    "A page you open in your own browser is that browser's connection, not Atlas's.",
    "Nothing before this list existed, or while Atlas was off, is here.",
)

#: A module's plain feature name. Anything not listed reads as its own name with
#: the "jarvis_" taken off and spaces for underscores.
FEATURES = {
    "jarvis_email": "Email", "jarvis_email_send": "Sending email",
    "jarvis_email_draft": "Email drafts", "jarvis_inbox_tidy": "Inbox tidy",
    "jarvis_google_calendar": "Google Calendar", "jarvis_google_tasks": "Google Tasks",
    "jarvis_connect_account": "Connecting an account", "jarvis_news": "News",
    "jarvis_sky": "Sun and moon", "jarvis_price_radar": "Price radar",
    "jarvis_price_sources": "Price radar", "jarvis_readpage": "Reading a web page",
    "jarvis_job_read": "Reading a job page", "jarvis_deep_research": "Deep research",
    "jarvis_research": "Research", "jarvis_search": "Web search",
    "jarvis_chatbot_api": "Cloud chat", "jarvis_chatbot_web": "Other chatbots",
    "jarvis_chatbot": "Other chatbots", "jarvis_tool_updates": "Update check",
    "jarvis_hf_inspect": "Model lookup", "jarvis_model_lab": "Model lab",
    "jarvis_model_recommendations": "Model advice", "jarvis_second_card": "Second model",
    "jarvis_tellme": "Tell me", "jarvis_privacy_removal": "Privacy removal",
    "jarvis_screen_picture": "Reading the screen", "jarvis_big_coder": "Big coder",
    "jarvis_decision_lab": "Decision lab", "jarvis_speed": "Speed check",
    "jarvis_bench": "Benchmark", "jarvis_wiki": "Wiki", "jarvis_agent": "Chat",
    "jarvis_live": "Atlas Live", "jarvis_github": "GitHub",
}

#: A host's plain service name, by its ending. First match wins.
SERVICES = (
    ("api.github.com", "GitHub"), ("github.com", "GitHub"),
    ("githubusercontent.com", "GitHub"), ("huggingface.co", "Hugging Face"),
    ("hf.co", "Hugging Face"), ("openai.com", "OpenAI"), ("anthropic.com", "Anthropic"),
    ("deepseek.com", "DeepSeek"), ("googleapis.com", "Google"), ("google.com", "Google"),
    ("gmail.com", "Gmail"), ("open-meteo.com", "Open-Meteo"), ("duckduckgo.com", "DuckDuckGo"),
    ("exa.ai", "Exa"), ("tavily.com", "Tavily"), ("brave.com", "Brave Search"),
    ("ollama.com", "Ollama"), ("x.ai", "xAI"), ("mistral.ai", "Mistral"),
    ("perplexity.ai", "Perplexity"), ("microsoft.com", "Microsoft"), ("live.com", "Microsoft"),
    ("outlook.com", "Outlook"), ("office365.com", "Outlook"), ("yahoo.com", "Yahoo"),
    ("icloud.com", "iCloud"), ("nordvpn.com", "NordVPN"), ("tailscale.com", "Tailscale"),
)

_LOCK = threading.RLock()
_PENDING: dict = {}          # (minute, feature, host, where) -> {"n","out","in"}
_HOSTS: dict = {}            # ip -> host name, from getaddrinfo (small, newest kept)
_LIVE: dict = {}             # id(socket) -> state
_STARTED = False
_LAST_FLUSH = 0.0
_SKIP_MODULES = ("jarvis_outside_log", "jarvis_local_http", "jarvis_backoff")


def _config_dir() -> Path:
    override = str(os.environ.get("JARVIS_CONFIG_DIR", "") or "").strip()
    if override:
        return Path(override)
    for name in ("jarvis_manner", "jarvis_search"):
        try:
            return __import__(name)._config_dir()
        except Exception:                                # noqa: BLE001
            continue
    return Path.home() / ".openjarvis"


def path() -> Path:
    return _config_dir() / FILE_NAME


# ---------------------------------------------------------------------------
#   Naming things
# ---------------------------------------------------------------------------

def where_of(ip: str) -> str:
    """"this_pc" (ignored), "home" (your own network, a VPN between your own
    devices) or "internet"."""
    try:
        addr = ipaddress.ip_address(str(ip).split("%")[0])
    except ValueError:
        return "internet"
    if getattr(addr, "ipv4_mapped", None):
        addr = addr.ipv4_mapped
    if addr.is_loopback or addr.is_unspecified:
        return "this_pc"
    if addr.is_private or addr.is_link_local:
        return "home"
    if addr.version == 4 and addr in ipaddress.ip_network("100.64.0.0/10"):
        return "home"                      # Tailscale / Meshnet addresses
    return "internet"


def service_of(host: str) -> str:
    h = str(host or "").lower().rstrip(".")
    for ending, name in SERVICES:
        if h == ending or h.endswith("." + ending):
            return name
    return h or "an unnamed address"


def feature_of(module: str) -> str:
    m = str(module or "")
    if m in FEATURES:
        return FEATURES[m]
    base = m[7:] if m.startswith("jarvis_") else m
    return (base.replace("_", " ").strip().capitalize()) or "Atlas"


def _caller_module() -> str:
    """The nearest `jarvis_*` module on the stack: the feature that asked."""
    try:
        frame = sys._getframe(2)
    except ValueError:
        return ""
    while frame is not None:
        name = str(frame.f_globals.get("__name__", ""))
        if name.startswith("jarvis_") and name not in _SKIP_MODULES:
            return name
        frame = frame.f_back
    return ""


# ---------------------------------------------------------------------------
#   Recording
# ---------------------------------------------------------------------------

def record(feature: str, host: str, where: str, out: int = 0, inn: int = 0, n: int = 1,
           at: Optional[float] = None) -> None:
    """Add one connection's worth to the minute it happened in."""
    if where == "this_pc":
        return
    minute = int((at if at is not None else time.time()) // 60 * 60)
    key = (minute, str(feature or "Atlas"), str(host or "").lower()[:200], where)
    with _LOCK:
        row = _PENDING.setdefault(key, {"n": 0, "out": 0, "in": 0})
        row["n"] += int(n)
        row["out"] += max(0, int(out))
        row["in"] += max(0, int(inn))
    _maybe_flush()


def _maybe_flush(force: bool = False) -> None:
    global _LAST_FLUSH
    now = time.time()
    if not force and now - _LAST_FLUSH < FLUSH_EVERY:
        return
    _LAST_FLUSH = now
    for st in list(_LIVE.values()):                      # bytes of connections still open
        _bank(st)
    with _LOCK:
        if not _PENDING:
            return
        rows = dict(_PENDING)
        _PENDING.clear()
    try:
        target = path()
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a", encoding="utf-8") as fh:
            for (minute, feature, host, where), v in rows.items():
                fh.write(json.dumps({"t": minute, "feature": feature, "host": host,
                                     "where": where, "n": v["n"], "out": v["out"],
                                     "in": v["in"]}, ensure_ascii=False,
                                    separators=(",", ":")) + "\n")
    except OSError:
        pass                                   # a full disk costs the list, never a connection


def _read_rows() -> list:
    _maybe_flush(force=True)
    out = []
    try:
        text = path().read_text(encoding="utf-8")
    except OSError:
        return out
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and isinstance(row.get("t"), int):
            out.append(row)
    return out


def prune(now: Optional[float] = None) -> int:
    """Drop rows older than KEEP_DAYS and beyond MAX_ROWS. Returns rows kept."""
    rows = _read_rows()
    cut = (now if now is not None else time.time()) - KEEP_DAYS * 86400
    keep = [r for r in rows if r["t"] >= cut][-MAX_ROWS:]
    if len(keep) != len(rows):
        try:
            tmp = path().with_suffix(".jsonl.tmp")
            tmp.write_text("".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n"
                                   for r in keep), encoding="utf-8")
            os.replace(tmp, path())
        except OSError:
            pass
    return len(keep)


# ---------------------------------------------------------------------------
#   The reading the apps draw
# ---------------------------------------------------------------------------

def view(days: int = DEFAULT_DAYS, now: Optional[float] = None) -> dict:
    """The list, newest first: one row per feature + service per hour."""
    try:
        days = max(1, min(KEEP_DAYS, int(days)))
    except (TypeError, ValueError):
        days = DEFAULT_DAYS
    now = now if now is not None else time.time()
    cut = now - days * 86400
    merged: dict = {}
    for r in _read_rows():
        if r["t"] < cut:
            continue
        hour = r["t"] // 3600 * 3600
        key = (hour, r.get("feature", "Atlas"), r.get("host", ""), r.get("where", "internet"))
        m = merged.setdefault(key, {"n": 0, "out": 0, "in": 0, "last": 0})
        m["n"] += int(r.get("n", 1))
        m["out"] += int(r.get("out", 0))
        m["in"] += int(r.get("in", 0))
        m["last"] = max(m["last"], r["t"])
    items = []
    for (hour, feature, host, where), m in merged.items():
        items.append({"at": m["last"], "feature": feature, "service": service_of(host),
                      "host": host, "where": where, "connections": m["n"],
                      "bytes_out": m["out"], "bytes_in": m["in"]})
    items.sort(key=lambda i: i["at"], reverse=True)
    return {"ok": True, "title": TITLE, "note": NOTE, "days": days,
            "running": _STARTED, "available": bool(_STARTED), "total": len(items),
            "bytes_out": sum(i["bytes_out"] for i in items),
            "bytes_in": sum(i["bytes_in"] for i in items),
            "items": items[:MAX_ITEMS], "cannot_see": list(CANNOT_SEE),
            "none": NONE if not items else "",
            "why": "" if _STARTED else NOT_RUNNING}


def handle_get(route: str, query: str = "") -> tuple:
    if route != PATH:
        return 404, {"ok": False, "error": "not_found"}
    days = DEFAULT_DAYS
    for part in str(query or "").split("&"):
        if part.startswith("days="):
            days = part[5:]
    return 200, view(days)


# ---------------------------------------------------------------------------
#   The hook
# ---------------------------------------------------------------------------

def _remember_hosts(host, results) -> None:
    try:
        if not host or not isinstance(host, str):
            return
        with _LOCK:
            if len(_HOSTS) > 2000:
                _HOSTS.clear()
            for res in results:
                _HOSTS[str(res[4][0])] = host
    except Exception:                                    # noqa: BLE001
        pass


class _State:
    __slots__ = ("feature", "host", "where", "out", "inn")

    def __init__(self, feature, host, where):
        self.feature, self.host, self.where = feature, host, where
        self.out = self.inn = 0


def _fd(sock) -> int:
    try:
        return int(sock.fileno())
    except Exception:                                    # noqa: BLE001
        return -1


def _bank(st) -> None:
    """Hand a connection's byte counts so far to the list (count stays 0: the
    connection itself was counted when it opened)."""
    if st.out or st.inn:
        out, inn = st.out, st.inn
        st.out = st.inn = 0
        record(st.feature, st.host, st.where, out, inn, n=0)


def _finish(fd) -> None:
    st = _LIVE.pop(fd, None)
    if st is not None:
        _bank(st)


def _begin(sock, address) -> None:
    try:
        ip = str(address[0])
        where = where_of(ip)
        if where == "this_pc":
            return
        host = ""
        try:
            host = getattr(sock, "server_hostname", None) or ""
        except Exception:                                # noqa: BLE001
            host = ""
        host = host or _HOSTS.get(ip, "") or ip
        fd = _fd(sock)
        if fd < 0:
            return
        _finish(fd)                                      # an old entry on a reused number
        st = _State(feature_of(_caller_module()), host, where)
        _LIVE[fd] = st
        record(st.feature, st.host, st.where, 0, 0, n=1)
    except Exception:                                    # noqa: BLE001
        pass


def _count(sock, out=0, inn=0) -> None:
    st = _LIVE.get(_fd(sock))
    if st is not None:
        st.out += out
        st.inn += inn


_ORIG: dict = {}


def start() -> bool:
    """Install the hook once. True when it is running.

    EXPLICIT ONLY (2026-12-30). No production caller starts the hook any more;
    `install()` wires the read screen without starting it. This stays for the
    module's own tests and for a future, separately consented opt-in.
    """
    global _STARTED
    with _LOCK:
        if _STARTED:
            return True
        try:
            _install()
            atexit.register(lambda: _maybe_flush(force=True))
            _STARTED = True
        except Exception:                                # noqa: BLE001
            _STARTED = False
    return _STARTED


def _install() -> None:
    S = socket.socket
    _ORIG.update(connect=S.connect, connect_ex=S.connect_ex, close=S.close,
                 send=S.send, sendall=S.sendall, recv=S.recv, recv_into=S.recv_into,
                 getaddrinfo=socket.getaddrinfo)

    def connect(self, address, *a, **k):
        r = _ORIG["connect"](self, address, *a, **k)
        _begin(self, address)
        return r

    def connect_ex(self, address, *a, **k):
        r = _ORIG["connect_ex"](self, address, *a, **k)
        if r in (0, 115, 10035):                         # connected, or on its way
            _begin(self, address)
        return r

    def close(self):
        try:
            _finish(_fd(self))
        except Exception:                                # noqa: BLE001
            pass
        return _ORIG["close"](self)

    def send(self, data, *a, **k):
        n = _ORIG["send"](self, data, *a, **k)
        if not isinstance(self, ssl.SSLSocket):
            _count(self, out=n or 0)
        return n

    def sendall(self, data, *a, **k):
        r = _ORIG["sendall"](self, data, *a, **k)
        if not isinstance(self, ssl.SSLSocket):
            try:
                _count(self, out=len(memoryview(data)))
            except TypeError:
                pass
        return r

    def recv(self, n, *a, **k):
        data = _ORIG["recv"](self, n, *a, **k)
        if not isinstance(self, ssl.SSLSocket):
            _count(self, inn=len(data))
        return data

    def recv_into(self, buf, *a, **k):
        n = _ORIG["recv_into"](self, buf, *a, **k)
        if not isinstance(self, ssl.SSLSocket):
            _count(self, inn=n or 0)
        return n

    def getaddrinfo(host, *a, **k):
        res = _ORIG["getaddrinfo"](host, *a, **k)
        _remember_hosts(host, res)
        return res

    S.connect, S.connect_ex, S.close = connect, connect_ex, close
    S.send, S.sendall, S.recv, S.recv_into = send, sendall, recv, recv_into
    socket.getaddrinfo = getaddrinfo

    # TLS: an SSLSocket's own methods carry the words, so they are counted here
    # (the plain-socket methods above skip an SSLSocket so nothing counts twice).
    T = ssl.SSLSocket
    for name in ("send", "write", "read"):
        _ORIG["ssl_" + name] = getattr(T, name)

    def ssl_send(self, data, *a, **k):
        n = _ORIG["ssl_send"](self, data, *a, **k)
        _count(self, out=n or 0)
        return n

    def ssl_write(self, data):
        n = _ORIG["ssl_write"](self, data)
        _count(self, out=n or 0)
        return n

    def ssl_read(self, *a, **k):
        data = _ORIG["ssl_read"](self, *a, **k)
        try:
            _count(self, inn=len(data) if isinstance(data, (bytes, bytearray)) else int(data or 0))
        except TypeError:
            pass
        return data

    # SSLSocket.sendall calls self.send in a loop, so counting send counts it once.
    T.send, T.write, T.read = ssl_send, ssl_write, ssl_read


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Answer `GET /api/outside-log` (same token and origin checks as every
    other route) without starting the recording hook.

    Every other request goes straight on. The hook is started only by an
    explicit `start()` (tests, or a future opt-in); the answer-style drop-in
    calls this function and no production caller starts the hook.
    """
    get0 = handler_cls.do_GET
    if getattr(get0, "_jarvis_outside_log", False):
        return "outside-log   what left this PC (read-only screen already wired; recording off)"
    from urllib.parse import urlsplit

    def do_GET(self):
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        if parts.path.rstrip("/") != PATH:
            return get0(self)
        try:
            if not origin_ok(self):
                return self._send(403, {"error": "cross-origin request refused"})
            if not token_ok(self):
                return self._send(401, {"error": "bad or missing X-Jarvis-Token"})
        except Exception:                                # noqa: BLE001
            return self._send(401, {"error": "bad or missing X-Jarvis-Token"})
        try:
            code, out = handle_get(PATH, parts.query)
        except Exception as exc:                         # noqa: BLE001 - never a traceback page
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_outside_log = True
    handler_cls.do_GET = do_GET
    return "outside-log   what left this PC (read-only route; recording off)"


def stop() -> None:
    """Take the hook out again (tests)."""
    global _STARTED
    with _LOCK:
        if not _STARTED:
            return
        S, T = socket.socket, ssl.SSLSocket
        S.connect, S.connect_ex, S.close = _ORIG["connect"], _ORIG["connect_ex"], _ORIG["close"]
        S.send, S.sendall = _ORIG["send"], _ORIG["sendall"]
        S.recv, S.recv_into = _ORIG["recv"], _ORIG["recv_into"]
        socket.getaddrinfo = _ORIG["getaddrinfo"]
        T.send, T.write, T.read = _ORIG["ssl_send"], _ORIG["ssl_write"], _ORIG["ssl_read"]
        _STARTED = False
    _maybe_flush(force=True)
