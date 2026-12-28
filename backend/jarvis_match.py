"""Do the phone app and this PC speak the same Atlas?

The owner's question of 2026-12-27: *"what happens if Alice on Android is on a
different version than Atlas on desktop? And what if the user isn't aware of
this?"* His pick: a notice saying which side is older and how to update it, plus
a pause on actions that need matching versions, with the reason.

WHY NOT COMPARE THE VERSION NUMBERS
===================================
They cannot be compared. The phone's "0.2.N" is its own workflow's run number
and the desktop's "0.2.M" is another workflow's (build.gradle.kts,
desktop-release.yml), so the bigger number means nothing about which is newer.

WHAT IS COMPARED INSTEAD
========================
What each side actually has:

* **The PC is older** when the phone calls an address this PC does not serve.
  The phone's build writes down every ``/api/...`` address it can call and sends
  that list after each connection (``POST /api/match``). This module looks for
  each one in the code installed beside it - the files that are really running
  this PC, not a number. A PC too old to have this route answers 404, which the
  phone reads the same way: older.
* **The phone is older** when the PC tells it something it does not know - a
  capability name or a field on an approval card. The phone notices that itself
  and sends ``phone_older``. A phone too old to send any report at all is noticed
  here: it keeps asking ``/api/version`` and never follows with a report.

WHAT IT NEVER DOES
==================
Nothing is approved, denied, changed or written to disk. The reports live in
memory and are gone on a restart; the phone sends a fresh one as soon as it
reconnects.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

PATH = "/api/match"
VERSION_PATH = "/api/version"
ROUTES = (PATH,)

#: A phone that connected this long ago and has sent no report has no way to
#: send one: it predates this check.
GRACE_SECONDS = 300.0
#: A phone not heard from for this long is no longer spoken about.
FORGET_SECONDS = 86400.0
#: A list longer than this is not a phone's list of addresses.
MAX_ROUTES = 3000
_ROUTE = re.compile(r"^/api/[A-Za-z0-9_\-/]{1,120}$")
_LITERAL = re.compile(r"""["'](/api/[A-Za-z0-9_\-/]*)""")
_WORD = re.compile(r"""(?<=["'/])([A-Za-z0-9_\-]+)(?=["'/?])""")
_SKIP_FOLDERS = {"venv", ".venv", "env", "site-packages", "node_modules",
                 "__pycache__", "tests"}

#: The words the desktop shows, so both apps say the same things.
PHONE_OLDER = ("Your phone's Atlas is older than this PC's. On the phone, open Atlas "
               "and say \"update my phone\".")
PC_OLDER = ("This PC's Atlas is older than your phone's. Open Settings, then Updates, "
            "and press Update everything.")
BOTH = ("Your phone and this PC are on different versions of Atlas. Say \"update my "
        "phone\" on the phone, and press Update everything here.")

_LOCK = threading.Lock()
_PHONES: dict = {}
_INDEX = None


def _norm(route: str) -> str:
    return route.rstrip("/")


def build_index(folder) -> list:
    """[(addresses, words)] for every Python file installed under ``folder``."""
    folder = Path(folder)
    out = []
    for path in folder.rglob("*.py"):
        parts = path.relative_to(folder).parts
        if parts[-1].startswith("test_") or _SKIP_FOLDERS.intersection(parts[:-1]):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        addresses = {_norm(m.group(1)) for m in _LITERAL.finditer(text)}
        if addresses:
            out.append((addresses, set(_WORD.findall(text))))
    return out


def is_served(route: str, index) -> bool:
    """Whether the installed code answers ``route``.

    Some modules name their address once and add the verb later
    (``PATH + "/verb"``), so a route also counts when a shorter part of it is
    named in a file that names the rest. That errs towards "served": a missed
    mismatch is better than pausing something that works.
    """
    route = _norm(route)
    under = route + "/"
    # The route itself, or the start of longer ones ("/api/pair/").
    if any(route in addresses or any(a.startswith(under) for a in addresses)
           for addresses, _ in index):
        return True
    parts = route.split("/")
    for cut in range(len(parts) - 1, 2, -1):
        parent, rest = "/".join(parts[:cut]), parts[cut:]
        for addresses, words in index:
            if parent in addresses and all(word in words for word in rest):
                return True
    return False


def _installed_index():
    global _INDEX
    with _LOCK:
        if _INDEX is None:
            _INDEX = build_index(Path(__file__).resolve().parent)
        return _INDEX


def note_version(phone: str, now: float = None) -> None:
    """A phone asked /api/version (the handshake it makes on every connection)."""
    now = time.time() if now is None else now
    with _LOCK:
        row = _PHONES.setdefault(phone, {})
        row.setdefault("first_seen", now)
        row["seen"] = now


def report(phone: str, body, *, index=None, now: float = None) -> tuple:
    """POST /api/match: (status, answer)."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "send a JSON object"}
    routes = body.get("routes")
    if (not isinstance(routes, list) or len(routes) > MAX_ROUTES
            or not all(isinstance(r, str) and _ROUTE.match(r) for r in routes)):
        return 400, {"ok": False, "error": "routes must be a list of /api/ addresses"}
    index = _installed_index() if index is None else index
    # An index with nothing in it means the code could not be read, not that
    # the PC serves nothing.
    missing = sorted({r for r in routes if not is_served(r, index)}) if index else []
    now = time.time() if now is None else now
    with _LOCK:
        row = _PHONES.setdefault(phone, {})
        row.setdefault("first_seen", now)
        row["seen"] = now
        row["reported"] = now
        row["pc_older"] = bool(missing)
        row["phone_older"] = body.get("phone_older") is True
        row["missing"] = missing
    return 200, {"ok": True, "pc_older": bool(missing), "missing": missing}


def notice(now: float = None) -> dict:
    """GET /api/match: what the desktop should say, or "" for nothing."""
    now = time.time() if now is None else now
    pc_older = phone_older = False
    with _LOCK:
        for row in _PHONES.values():
            if now - row["seen"] > FORGET_SECONDS:
                continue
            if "reported" in row:
                pc_older = pc_older or row["pc_older"]
                phone_older = phone_older or row["phone_older"]
            elif now - row["first_seen"] > GRACE_SECONDS:
                phone_older = True
    which, words = "", ""
    if pc_older and phone_older:
        which, words = "both", BOTH
    elif phone_older:
        which, words = "phone_older", PHONE_OLDER
    elif pc_older:
        which, words = "pc_older", PC_OLDER
    return {"ok": True, "which": which, "words": words}


def _phone_key(handler) -> str:
    """"" unless this request came from the phone app; else who it is."""
    headers = getattr(handler, "headers", None)
    if headers is None or str(headers.get("X-Jarvis-Surface") or "").strip() != "phone":
        return ""
    # jarvis_devices stamps the paired device's id while checking the token.
    return str(getattr(handler, "_jarvis_device", None) or "phone")


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET`/`do_POST`: answer /api/match after the server's
    own origin and token checks, and notice each phone's /api/version. Every
    request still reaches the original handler."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_match", False):
        return "  match      Phone and PC version check (already on)"

    def _route(self) -> str:
        return str(getattr(self, "path", "") or "").split("?", 1)[0].rstrip("/")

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
        route = _route(self)
        if route == VERSION_PATH:
            try:
                if token_ok(self):
                    phone = _phone_key(self)
                    if phone:
                        note_version(phone)
            except Exception:
                pass                    # noticing must never break connecting
            return get0(self)
        if route != PATH:
            return get0(self)
        if not _allowed(self):
            return None
        return self._send(200, notice())

    def do_POST(self):
        if _route(self) != PATH:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:
            body = None
        try:
            code, out = report(_phone_key(self) or "phone", body)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_match = True
    do_POST._jarvis_match = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "  match      Phone and PC version check (GET/POST /api/match)"
