"""jarvis_phone_updates.py - short progress updates to the owner's phone (2026-12-11).

STEP 1 OF "TEXTING AND CHAT WITH ATLAS" (the owner chose "Own ntfy server, updates
out first"; report: the project's messaging report, plan: docs/ARCHITECTURE.md
section 8, "Progress updates to the phone"). Updates go OUT only. Nothing here
listens for anything, and no text sent back ever starts an action (step 2, not built).

WHAT IT DOES, IN PLAIN WORDS
    When a background task of Atlas's finishes a step, finishes, stops with a
    problem or is waiting for the owner, Atlas can send ONE short line to the
    owner's phone through the owner's OWN ntfy server (ntfy is a tiny
    notification program the owner runs on the PC). The phone reaches that server
    only over Tailscale, so nothing goes through a public service.

WHY IT IS SAFE
    * OFF unless `[progress_push] enabled = "on"` in the settings file.
    * It needs the same two settings the approval doorbell uses
      (JARVIS_NTFY_SERVER and JARVIS_NTFY_TOPIC). No default server, ever.
    * The server must be on the owner's private network: this PC itself, a
      Tailscale address (100.64.x.x to 100.127.x.x, or fd7a:115c:a1e0::/48), or a
      `*.ts.net` name. Any other address is refused and nothing is sent.
    * The words are FIXED (see message_for). Never a task title, step text, file
      name, email, memory or any model-written text: a doorbell, not the content.
    * Stops while Lockdown is on, and while the conversation is latched private
      (the same two stops the approval doorbell has). Either one unreadable counts
      as ON.
    * Slowed down: at most one line per 15 seconds and 30 per hour.
    * The optional ntfy access token is read from JARVIS_NTFY_TOKEN only, sent only
      to that one server, and never logged or written to disk.
    * It cannot raise an error into the caller: a failed send is a quiet no.

    python3 test_phone_updates.py
"""
from __future__ import annotations

import ipaddress
import os
import re
import threading
import time
from typing import Any, Callable, Optional
from urllib.parse import urlsplit

MIN_GAP_SECONDS = 15.0
MAX_PER_HOUR = 30
TIMEOUT = 5.0
#: kinds that skip the 15-second gap (they still count toward the hourly cap)
URGENT = ("finished", "problem", "waiting")

_TOPIC = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_TAILSCALE_V4 = ipaddress.ip_network("100.64.0.0/10")
_TAILSCALE_V6 = ipaddress.ip_network("fd7a:115c:a1e0::/48")

_LOCK = threading.Lock()
_SENT: list = []          # send times, newest last (kept in memory only)
_LAST = {"why": "nothing sent yet"}

SETUP_WORDS = (
    "To get progress updates on your phone: 1) run ntfy on this PC (a small free notification program), "
    "2) install the ntfy app on your phone and join it to Tailscale, 3) set JARVIS_NTFY_SERVER to this PC's "
    "Tailscale address, for example http://100.x.y.z:2586 , and JARVIS_NTFY_TOPIC to a name you choose, "
    "4) in the settings file set [progress_push] enabled = \"on\", 5) restart Atlas, then say "
    "\"send a test update to my phone\".")


def _framework(framework: Optional[dict]) -> dict:
    if framework is not None:
        return framework
    try:
        import jarvis_framework  # type: ignore
        return jarvis_framework.load_framework() or {}
    except Exception:                                        # noqa: BLE001 - fail closed
        return {}


def enabled(framework: Optional[dict] = None) -> bool:
    sec = _framework(framework).get("progress_push")
    raw = sec.get("enabled") if isinstance(sec, dict) else None
    return str(raw if raw is not None else "").strip().lower() in ("on", "true", "yes", "1")


def server_problem(server: str) -> str:
    """'' if `server` is a place on the owner's own private network, else why not."""
    s = str(server or "").strip()
    if not s:
        return "no ntfy server is set (JARVIS_NTFY_SERVER)"
    try:
        u = urlsplit(s)
        host = (u.hostname or "").lower()
        _ = u.port
    except ValueError:
        return "the ntfy server address is not valid"
    if u.scheme not in ("http", "https") or not host:
        return "the ntfy server address must start with http:// or https://"
    if u.username or u.password or u.query or u.fragment or u.path not in ("", "/"):
        return "the ntfy server address must be just the address and port, nothing else"
    if host in ("localhost",) or host.endswith(".ts.net"):
        return ""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return ("the ntfy server must be this PC or a Tailscale address (100.x.x.x or a name ending in "
                ".ts.net), so no message ever goes over the open internet")
    if ip.is_loopback or ip in _TAILSCALE_V4 or ip in _TAILSCALE_V6:
        return ""
    return ("the ntfy server must be this PC or a Tailscale address (100.x.x.x or a name ending in "
            ".ts.net), so no message ever goes over the open internet")


# How loudly each line arrives on the phone (ntfy's own Priority header,
# 2026-12-12 notification review). A step line is progress nobody has to act on,
# so it is LOW (no sound on most phones); a problem or a task waiting for the
# owner is HIGH, because something needs him; a finished task and the test stay
# at the ordinary level. Before this every line arrived at "default".
PRIORITY = {"step": "low", "finished": "default", "test": "default",
            "problem": "high", "waiting": "high"}


def priority_for(kind: str) -> str:
    """ntfy's Priority for a kind; "default" for anything not listed."""
    return PRIORITY.get(kind, "default")


def message_for(kind: str, done: Optional[int] = None, total: Optional[int] = None) -> Optional[tuple]:
    """(title, body) for a kind, or None. FIXED words; the numbers are the only variable part."""
    if kind == "step":
        try:
            d, t = int(done), int(total)
        except (TypeError, ValueError):
            return None
        if not (0 < d < t <= 999):
            return None
        return ("Atlas is working", f"{d} of {t} steps done.")
    if kind == "finished":
        return ("Atlas finished", "A task is done. Open Atlas to see it.")
    if kind == "problem":
        return ("Atlas needs a look", "A task stopped with a problem. Open Atlas to see it.")
    if kind == "waiting":
        return ("Atlas is waiting for you", "A task is waiting for you. Open Atlas.")
    if kind == "checkin":
        return ("Atlas has a check-in for you",
                "Something on your check-in list came up. Open Atlas to see it.")
    if kind == "test":
        return ("Atlas test", "This is a test update. If you can read it, progress updates work.")
    return None


def _lockdown_or_private() -> str:
    """'' only if neither stop applies. Anything unreadable counts as ON."""
    try:
        import jarvis_asks_first as _af
    except ImportError:
        _af = None
    try:
        if _af is not None and _af.lockdown_on():
            return "Lockdown is on"
    except Exception:                                        # noqa: BLE001
        return "Lockdown could not be read"
    try:
        import jarvis_gate
        if jarvis_gate.taint_active():
            return "this conversation is private"
    except Exception:                                        # noqa: BLE001
        return "the private-chat latch could not be read"
    return ""


def _default_post(url: str, headers: dict, body: bytes) -> int:
    import urllib.request

    class _No(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):                 # a redirect could leave the private network
            return None

    opener = urllib.request.build_opener(_No)
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with opener.open(req, timeout=TIMEOUT) as r:
        return int(getattr(r, "status", 200))


def send(kind: str, done: Optional[int] = None, total: Optional[int] = None, *,
         framework: Optional[dict] = None, env: Optional[Callable[[str], Optional[str]]] = None,
         post: Optional[Callable[[str, dict, bytes], int]] = None, now: Optional[float] = None,
         stops: Optional[Callable[[], str]] = None, force: bool = False) -> dict:
    """Send one line. Returns {"sent": bool, "why": str}. Never raises.
    `force` is only for the owner's own "send a test" (it still needs every check below
    except 'enabled' - the test is how the owner finds out the setup works)."""
    try:
        return _send(kind, done, total, framework, env or os.environ.get, post or _default_post,
                     time.time() if now is None else now, stops or _lockdown_or_private, force)
    except Exception as exc:                                 # noqa: BLE001
        return _note(False, f"it failed quietly ({type(exc).__name__})")


def _note(sent: bool, why: str) -> dict:
    _LAST["why"] = why
    return {"sent": sent, "why": why}


def _send(kind, done, total, framework, env, post, now, stops, force) -> dict:
    if not force and not enabled(framework):
        return _note(False, "progress updates are switched off")
    msg = message_for(kind, done, total)
    if msg is None:
        return _note(False, "that is not an update Atlas sends")
    server = (env("JARVIS_NTFY_SERVER") or "").strip().rstrip("/")
    topic = (env("JARVIS_NTFY_TOPIC") or "").strip()
    if not topic or not _TOPIC.match(topic):
        return _note(False, "no valid ntfy topic is set (JARVIS_NTFY_TOPIC)")
    bad = server_problem(server)
    if bad:
        return _note(False, bad)
    stop = stops()
    if stop:
        return _note(False, f"{stop}, so nothing was sent")
    with _LOCK:
        _SENT[:] = [t for t in _SENT if now - t < 3600]
        if len(_SENT) >= MAX_PER_HOUR:
            return _note(False, "too many updates in the last hour")
        if kind not in URGENT and kind != "test" and _SENT and now - _SENT[-1] < MIN_GAP_SECONDS:
            return _note(False, "too soon after the last update")
        _SENT.append(now)
    headers = {"Title": msg[0], "Priority": priority_for(kind), "Tags": "robot"}
    token = (env("JARVIS_NTFY_TOKEN") or "").strip()
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        code = post(f"{server}/{topic}", headers, msg[1].encode("utf-8"))
    except Exception:                                        # noqa: BLE001 - never echo the error (it may carry the URL)
        return _note(False, "the ntfy server did not answer")
    if not (200 <= int(code) < 300):
        return _note(False, f"the ntfy server answered {int(code)}")
    return _note(True, "sent")


def notify(kind: str, done: Optional[int] = None, total: Optional[int] = None) -> None:
    """Fire and forget, for code that must never wait or fail because of a phone."""
    try:
        if not enabled():
            return
        threading.Thread(target=send, args=(kind, done, total), daemon=True).start()
    except Exception:                                        # noqa: BLE001
        pass


def status_words(framework: Optional[dict] = None, env: Optional[Callable] = None) -> str:
    env = env or os.environ.get
    on = enabled(framework)
    topic = (env("JARVIS_NTFY_TOPIC") or "").strip()
    bad = server_problem((env("JARVIS_NTFY_SERVER") or "").strip())
    if not on:
        return "Progress updates to your phone are off. " + SETUP_WORDS
    if not topic or bad:
        return ("Progress updates are switched on but not ready: "
                + (bad or "no ntfy topic is set (JARVIS_NTFY_TOPIC)") + ". " + SETUP_WORDS)
    return ("Progress updates to your phone are on, through your own ntfy server on your private network. "
            "They are short fixed lines (\"2 of 5 steps done\", \"finished\", \"stopped with a problem\", "
            "\"waiting for you\") with no task names or content, and they stop while Lockdown is on or a chat is "
            "private. Last attempt: " + _LAST["why"] + ". Say \"send a test update to my phone\" to try it.")


def chat(do: str, framework: Optional[dict] = None) -> str:
    """What the chat door says. `test` is the owner's own request, so it may run
    while the switch is off, but it never works around any other check."""
    if do == "test":
        r = send("test", framework=framework, force=True)
        if r["sent"]:
            return "I sent a test update to your phone. If you can read it there, it works."
        return f"The test update was not sent: {r['why']}."
    return status_words(framework)


def _reset_for_tests() -> None:
    with _LOCK:
        _SENT.clear()
    _LAST["why"] = "nothing sent yet"
