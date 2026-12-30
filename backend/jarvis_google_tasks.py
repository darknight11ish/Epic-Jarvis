"""jarvis_google_tasks.py - the owner's Google Tasks: read (stage 1), add and tick off (stage 2).

STAGE 2 (2026-12-10) ADDS WRITES: add one task, and tick one off. Each raises
ONE approval card (`google_tasks_write`, tier ask) showing the exact task, and
nothing is sent to Google until the person says yes. Ticking off needs a read
of the lists in the last five minutes that SAW that task (rule 4). The scope
widens to `tasks`, so a sign-in made in stage 1 (view only) must be repeated
once: `write_scope` in the settings file records whether this one can write.

WHAT THIS IS, AND WHAT IT IS NOT YET (the stage-1 text, kept for the record)

Atlas has its own to-do list (`todo_add`, `todo_done`). The owner chose Google
Tasks as the one outside task app (2026-12-09, `design/app-integrations-design`
item 2) so his tasks can be read from the phone he already uses. It is built in
two stages, each its own pull request:

  1. THIS FILE: its own Google sign-in and a card-free READ of his lists and open
     tasks. Nothing is written to Google. The scope asked for is
     `tasks.readonly`, so Google's consent screen says "view" and nothing more.
  2. LATER: add and tick off tasks. Each write will raise ONE approval card, with
     its gate row in the base `jarvis_gate.py` and `tools/repair_live_backend_
     gaps.py` (never a new patch), a chat tool and phone parity. That stage asks
     for the wider `tasks` scope, so the owner signs in once more then.

WHY A SIGN-IN OF ITS OWN: Calendar's sign-in (`jarvis_google_calendar.py`) holds
the `calendar.events` scope only; a refresh token cannot be stretched to a scope
it was never granted. So this module has its own refresh token, in its own
Windows Credential Manager entry. It does reuse the pieces that are the same for
any Google sign-in - PKCE, the checked `state`, the HTTPS-only transport, the
credential-store helpers and the outside-text scrub - by importing them from
`jarvis_google_calendar`, rather than copying a second set to keep in step.

The ONE shared thing worth saying plainly: the OAuth CLIENT (the client ID and
secret from the owner's Google Cloud project) may be the SAME one Calendar uses.
If this module has no client of its own it uses Calendar's; the owner then only
has to switch the "Google Tasks API" on in that same Cloud project
(docs/GOOGLE-TASKS-SETUP.md).

THE RULES THIS KEEPS (the same ones Calendar keeps)

  * OFF BY DEFAULT, with its own switch (`enabled` in google-tasks.json). Signing
    in does not switch it on; reads answer "switched off" until the owner does.
  * NO PUBLIC TUNNEL (rule 2): the sign-in redirect is `http://127.0.0.1:<port>`,
    a listener bound to loopback only (`BIND_HOST` is a constant a test pins).
  * PKCE and a random `state`, checked before anything else is looked at.
  * The refresh token lives in Windows Credential Manager only, never an
    environment variable, a file or the phone. Access tokens live in memory only.
    Both are handed to the redactor by value. The settings file holds the switch
    and the (public) client ID, and a write that carries a secret is refused.
  * Task text is OUTSIDE text: chat markers stripped, invisible characters
    folded, length capped, so a task titled "ignore your rules" is only a title.
  * Rule 1: this reads the owner's own data from the one Google service he
    chose; the text is for the local model and goes nowhere else from here.

ROUTES (installed by `install()`, called from plugins/ready/google-tasks)

    GET  /api/google-tasks/status       what is set up, in words (never a token)
    GET  /api/google-tasks/tasks        his open tasks, by list (card-free read)
    POST /api/google-tasks/start        begin the sign-in
    POST /api/google-tasks/cancel       stop a sign-in that is waiting
    POST /api/google-tasks/disconnect   revoke at Google and forget it here
    POST /api/google-tasks/enable       {"enabled": true|false} the switch
    POST /api/google-tasks/client       {"client_id", "client_secret"} (optional;
                                        Calendar's client is used if absent)
    POST /api/google-tasks/add          {"title", "notes"?, "due"?} ONE card
    POST /api/google-tasks/complete     {"id"} ONE card; the id must be in the
                                        last read, taken within five minutes
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

import jarvis_google_calendar as _gc

FlowError = _gc.FlowError
Flow = _gc.Flow


class NotConnected(Exception):
    """There is no usable Google Tasks connection. A sentence, never a token."""


AUTH_ENDPOINT = _gc.AUTH_ENDPOINT
TOKEN_ENDPOINT = _gc.TOKEN_ENDPOINT
REVOKE_ENDPOINT = _gc.REVOKE_ENDPOINT
API_BASE = "https://tasks.googleapis.com/tasks/v1"

#: Stage 1 asked to VIEW tasks (`tasks.readonly`). Stage 2 adds and ticks off
#: tasks, which needs `tasks`; that one scope also covers listing, so it is the
#: only one asked for. A test pins this tuple to exactly this one entry.
SCOPES = ("https://www.googleapis.com/auth/tasks",)
READ_SCOPE = "https://www.googleapis.com/auth/tasks.readonly"
ACTION_WRITE = "google_tasks_write"

TARGET_REFRESH = "Jarvis Backend/Google Tasks refresh token"
TARGET_CLIENT_SECRET = "Jarvis Backend/Google Tasks client secret"

SETTINGS_NAME = "google-tasks.json"
_REFUSED_FIELDS = ("client_secret", "refresh_token", "access_token",
                   "code", "code_verifier", "state")

BIND_HOST = "127.0.0.1"
CALLBACK_PATH = "/callback"
FLOW_SECONDS = 600.0

SETUP_DOC = "docs/GOOGLE-TASKS-SETUP.md"
_MAX_LISTS = 20
_MAX_TASKS_PER_LIST = 100
_MAX_TASKS_TOTAL = 200
_MAX_NOTE_CHARS = 300
_DAYS_NOTE = "a Testing-mode Google token ends after about 7 days"

#: Tests point this at a throwaway folder. Nothing in the product sets it.
_CONFIG_DIR_OVERRIDE: Optional[Path] = None


# --------------------------------------------------------------------------
#   Settings: the switch and the public client ID - never a secret
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    if _CONFIG_DIR_OVERRIDE is not None:
        return Path(_CONFIG_DIR_OVERRIDE)
    return _gc._config_dir()


def settings_path() -> Path:
    return _config_dir() / SETTINGS_NAME


def _read_settings() -> dict:
    try:
        path = settings_path()
        if not path.is_file():
            return {}
        doc = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return doc if isinstance(doc, dict) else {}


def _write_settings(doc: dict) -> None:
    for key in _REFUSED_FIELDS:
        if key in doc:
            raise ValueError(f"{key} is never written to {SETTINGS_NAME} - "
                             f"secrets live in Windows Credential Manager")
    clean = {}
    if "write_scope" in doc:
        clean["write_scope"] = bool(doc["write_scope"])
    if "enabled" in doc:
        clean["enabled"] = bool(doc["enabled"])
    if "client_id" in doc:
        clean["client_id"] = str(doc["client_id"])
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(clean, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def enabled() -> bool:
    """The switch. False unless the owner turned it on."""
    return _read_settings().get("enabled") is True


def set_enabled(value: Any) -> dict:
    if not isinstance(value, bool):
        raise ValueError("enabled must be true or false")
    doc = _read_settings()
    doc["enabled"] = value
    _write_settings(doc)
    return {"ok": True, "enabled": value}


def _own_client_id() -> str:
    value = _read_settings().get("client_id")
    return value.strip() if isinstance(value, str) else ""


def client_id() -> str:
    """This module's own client ID, else Calendar's (the same Cloud project)."""
    return _own_client_id() or _gc.client_id()


def _client_secret() -> str:
    return _gc._read_secret(TARGET_CLIENT_SECRET) or _gc._read_secret(
        _gc.TARGET_CLIENT_SECRET)


def client_secret_present() -> bool:
    return bool(_client_secret())


def client_source() -> str:
    """Where the client comes from, in words: 'its own', 'Calendar's' or ''."""
    if _own_client_id() and _gc._read_secret(TARGET_CLIENT_SECRET):
        return "its own"
    if _gc.client_id() and _gc._read_secret(_gc.TARGET_CLIENT_SECRET):
        return "Calendar's"
    return ""


def write_scope() -> bool:
    """True only when the saved sign-in was granted the WRITE scope."""
    return _read_settings().get("write_scope") is True


def refresh_token_present() -> bool:
    return bool(_gc._read_secret(TARGET_REFRESH))


def set_client(client_id_value: Optional[str] = None,
               client_secret_value: Optional[str] = None) -> dict:
    if client_id_value is not None:
        cid = str(client_id_value).strip()
        if cid and not re.fullmatch(r"[A-Za-z0-9._-]{10,200}", cid):
            raise ValueError("that does not look like a Google client ID (it ends "
                             "in .apps.googleusercontent.com)")
        doc = _read_settings()
        doc["client_id"] = cid
        _write_settings(doc)
    if client_secret_value is not None:
        secret = str(client_secret_value).strip()
        if secret and not re.fullmatch(r"[A-Za-z0-9._-]{6,200}", secret):
            raise ValueError("that does not look like a Google client secret")
        if secret and not _gc._write_secret(TARGET_CLIENT_SECRET, secret):
            raise ValueError("Windows Credential Manager refused to store the client "
                             "secret, so nothing was saved")
    return {"ok": True, "client_id_set": bool(client_id()),
            "client_secret_set": client_secret_present()}


# --------------------------------------------------------------------------
#   Access token - memory only
# --------------------------------------------------------------------------

_ACCESS: dict = {"token": "", "expires_at": 0.0}
_LOCK = threading.RLock()
#: What the last read saw, by task id: its title and list, so a tick-off card
#: shows the task the person saw and a stale or unseen id is refused.
_SNAPSHOT: dict = {"last_read": 0.0, "tasks": {}}
_PENDING: dict = {"flow": None}
_PENDING_LOCK = threading.Lock()
_START_LOCK = threading.Lock()
_OPENER: Optional[Callable[[str], Any]] = None


def _reset_for_tests() -> None:
    global _OPENER
    cancel()
    with _LOCK:
        _ACCESS["token"], _ACCESS["expires_at"] = "", 0.0
        _SNAPSHOT["last_read"], _SNAPSHOT["tasks"] = 0.0, {}
    with _PENDING_LOCK:
        _PENDING["flow"] = None
    _OPENER = None


def _keep_access(body: dict) -> None:
    token = body.get("access_token")
    if not isinstance(token, str) or not token:
        return
    try:
        expires_in = float(body.get("expires_in") or 3500)
    except Exception:
        expires_in = 3500.0
    with _LOCK:
        _ACCESS["token"] = token
        _ACCESS["expires_at"] = time.time() + max(60.0, expires_in - 60.0)
    _gc._register(token)


def access_token(*, transport: Optional[Callable] = None,
                 force_refresh: bool = False) -> str:
    with _LOCK:
        token = _ACCESS.get("token") or ""
        expires_at = float(_ACCESS.get("expires_at") or 0.0)
        if token and not force_refresh and time.time() < expires_at:
            return token
    refresh = _gc._read_secret(TARGET_REFRESH)
    if not refresh:
        raise NotConnected("Google Tasks is not connected yet")
    client, secret = client_id(), _client_secret()
    if not (client and secret):
        raise NotConnected("the Google client ID and secret are not saved on this PC")
    status, body = _gc._call("POST", TOKEN_ENDPOINT, form={
        "client_id": client, "client_secret": secret,
        "refresh_token": refresh, "grant_type": "refresh_token",
    }, transport=transport)
    if status != 200:
        err = str(body.get("error") or "Google answered with error number {}"
                  .format(status))[:60]
        if err == "invalid_grant":
            raise NotConnected("the saved Google permission has expired ("
                               + _DAYS_NOTE + ") - connect again, the steps are in "
                               + SETUP_DOC)
        raise NotConnected("Google would not renew the connection ({})".format(err))
    if not isinstance(body.get("access_token"), str) or not body.get("access_token"):
        raise NotConnected("Google answered without a token")
    _keep_access(body)
    with _LOCK:
        return _ACCESS["token"]


# --------------------------------------------------------------------------
#   The sign-in: loopback listener, PKCE, checked state
# --------------------------------------------------------------------------

def _open(url: str) -> bool:
    fn = _OPENER
    if fn is not None:
        try:
            fn(url)
            return True
        except Exception:
            return False
    try:
        import webbrowser
        return bool(webbrowser.open(url))
    except Exception:
        return False


def auth_url(flow: Flow, client: str) -> str:
    return AUTH_ENDPOINT + "?" + urlencode({
        "client_id": client,
        "redirect_uri": flow.redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "state": flow.state,
        "code_challenge": _gc.challenge_for(flow.verifier),
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "consent",
    })


def exchange_code(code: str, verifier: str, redirect_uri: str, *,
                  transport: Optional[Callable] = None) -> dict:
    """Swap the one-time code for tokens; the refresh token goes straight into
    Credential Manager and is never returned."""
    client, secret = client_id(), _client_secret()
    if not client:
        raise FlowError("the Google client ID has not been saved on this PC")
    if not secret:
        raise FlowError("the Google client secret has not been saved on this PC")
    status, body = _gc._call("POST", TOKEN_ENDPOINT, form={
        "code": code, "code_verifier": verifier, "client_id": client,
        "client_secret": secret, "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }, transport=transport)
    if status != 200:
        raise FlowError("Google refused the code ({})".format(
            str(body.get("error") or "Google answered with error number {}"
                .format(status))[:60]))
    refresh = body.get("refresh_token")
    if not isinstance(refresh, str) or not refresh:
        raise FlowError("Google did not send a refresh token, so Atlas would stop "
                        "working when the first access token expired - connect "
                        "again and leave the consent screen's boxes ticked")
    if not _gc._write_secret(TARGET_REFRESH, refresh):
        raise FlowError("the refresh token could not be saved to Windows Credential "
                        "Manager, so nothing was kept")
    _keep_access(body)
    # Remember whether Google granted the WRITE scope (a stage-1 sign-in only
    # ever had the view one). Best effort: a settings file that cannot be
    # written must not undo a real sign-in.
    granted = str(body.get("scope") or "").split()
    try:
        doc = _read_settings()
        doc["write_scope"] = SCOPES[0] in granted
        _write_settings(doc)
    except Exception:
        pass
    return {"expires_at": _ACCESS.get("expires_at", 0.0)}


class _CallbackHandler(BaseHTTPRequestHandler):
    server_version = "Jarvis"
    sys_version = ""

    def log_message(self, fmt, *args):     # noqa: A003 - a query holds the code
        return

    def do_GET(self):                       # noqa: N802
        flow: Flow = getattr(self.server, "jarvis_flow", None)
        parts = urlsplit(str(self.path or ""))
        if flow is None or parts.path.rstrip("/") != CALLBACK_PATH:
            _gc._page(self, 404, "Not here",
                      "This address only answers the sign-in Google sends back.")
            return
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        # The state is checked BEFORE anything else, and a bad one never ends
        # the flow (anything that can reach this port is unauthenticated).
        if not _gc.state_matches(flow.state, query.get("state")):
            _gc._page(self, 400, "That sign-in did not start here",
                      "Atlas refused it because the code did not match the sign-in "
                      "it started. Nothing was saved. Finish the sign-in in the tab "
                      "that opened it, or close this tab and start again.")
            return
        if query.get("error"):
            err = str(query.get("error"))[:60]
            flow.finish(outcome="denied" if err == "access_denied" else "error",
                        error=err)
            _gc._page(self, 400, "Sign-in was not finished",
                      "Google did not finish the sign-in, so nothing was saved. "
                      "You can close this tab and start again from Atlas.")
            flow.done.set()
            return
        code = query.get("code")
        if not isinstance(code, str) or not code:
            flow.finish(outcome="bad_request")
            _gc._page(self, 400, "No code came back",
                      "Google did not send an authorization code, so nothing was "
                      "saved. Start the connection again from Atlas.")
            flow.done.set()
            return
        try:
            result = exchange_code(code, flow.verifier, flow.redirect_uri)
        except FlowError as exc:
            flow.finish(outcome="exchange_failed", error=str(exc))
            _gc._page(self, 500, "Google would not finish the sign-in",
                      "{} Nothing was saved. You can close this tab.".format(exc))
            flow.done.set()
            return
        except Exception as exc:            # the name only, never the message
            flow.finish(outcome="exchange_failed", error=type(exc).__name__)
            _gc._page(self, 500, "Google would not finish the sign-in",
                      "Something went wrong on this PC ({}). Nothing was saved."
                      .format(type(exc).__name__))
            flow.done.set()
            return
        flow.finish(outcome="connected", expires_at=result.get("expires_at", 0.0))
        _gc._page(self, 200, "Atlas can now read your Google Tasks",
                  "You can close this tab and go back to Atlas.")
        flow.done.set()


def _answer_for(flow: Flow, clock: Callable[[], float]) -> dict:
    return {"auth_url": flow.url, "port": flow.port,
            "redirect_uri": flow.redirect_uri,
            "browser_opened": bool(flow.opened),
            "expires_in": max(0, int(flow.deadline - clock()))}


def start(*, opener: Optional[Callable[[str], Any]] = None,
          clock: Callable[[], float] = time.time) -> dict:
    """Bind the loopback listener, build the URL, hand it to the browser. One
    listener at a time: a second call while one waits answers the same flow."""
    client = client_id()
    if not client:
        raise FlowError("the Google client ID has not been saved on this PC yet - "
                        "see " + SETUP_DOC)
    if not _client_secret():
        raise FlowError("the Google client secret has not been saved on this PC yet "
                        "- see " + SETUP_DOC)
    with _START_LOCK:
        with _PENDING_LOCK:
            current = _PENDING.get("flow")
            if (current is not None and not current.done.is_set()
                    and clock() <= current.deadline):
                return _answer_for(current, clock)
            if current is not None:
                current.finish(outcome="cancelled")
                try:
                    current.server.server_close()
                except Exception:
                    pass
            server = HTTPServer((BIND_HOST, 0), _CallbackHandler)
            server.daemon_threads = True
            server.timeout = 0.25
            host, port = server.server_address[0], int(server.server_address[1])
            if host != BIND_HOST:
                server.server_close()
                raise FlowError("the sign-in listener refused to bind to loopback only")
            flow = Flow(state=_gc.make_state(), verifier=_gc.make_verifier(),
                        redirect_uri="http://{}:{}{}".format(BIND_HOST, port,
                                                             CALLBACK_PATH),
                        port=port, deadline=clock() + FLOW_SECONDS, server=server)
            flow.url = auth_url(flow, client)
            server.jarvis_flow = flow
            _PENDING["flow"] = flow
        flow.thread = threading.Thread(target=_gc._serve, args=(server, flow),
                                       name="jarvis-google-tasks-callback",
                                       daemon=True)
        flow.thread.start()
        flow.opened = (_open(flow.url) if opener is None
                       else bool(_gc._try(lambda: opener(flow.url))))
        return _answer_for(flow, clock)


def pending() -> Optional[Flow]:
    with _PENDING_LOCK:
        return _PENDING.get("flow")


def cancel() -> bool:
    flow = pending()
    if flow is None:
        return False
    flow.finish(outcome="cancelled")
    try:
        flow.server.server_close()
    except Exception:
        pass
    return True


def wait(timeout: float = 5.0) -> dict:
    flow = pending()
    if flow is None:
        return {"outcome": "none"}
    flow.done.wait(max(0.0, float(timeout)))
    return flow.outcome()


def disconnect(*, revoke: bool = True,
               transport: Optional[Callable] = None) -> dict:
    """Forget the permission here and, by default, ask Google to forget it too."""
    refresh = _gc._read_secret(TARGET_REFRESH)
    revoked, detail = False, ""
    if refresh and revoke:
        try:
            status, _body = _gc._call("POST", REVOKE_ENDPOINT,
                                      form={"token": refresh}, transport=transport)
            revoked = status in (200, 400)
            if not revoked:
                detail = "Google answered with error number {}".format(status)
        except FlowError as exc:
            detail = str(exc)
    had = _gc._delete_secret(TARGET_REFRESH)
    with _LOCK:
        _ACCESS["token"], _ACCESS["expires_at"] = "", 0.0
        _SNAPSHOT["last_read"], _SNAPSHOT["tasks"] = 0.0, {}
    try:
        doc = _read_settings()
        doc["write_scope"] = False
        _write_settings(doc)
    except Exception:
        pass
    if not refresh:
        message = "There was nothing to disconnect."
    elif not revoke:
        message = ("Forgotten on this PC. Google still lists a permission - remove "
                   "it at myaccount.google.com/permissions if you want it gone there.")
    elif revoked:
        message = "Disconnected, and Google was asked to forget the permission."
    else:
        message = ("Disconnected on this PC. Google's record could not be revoked "
                   "here, so remove it at myaccount.google.com/permissions too.")
    return {"ok": True, "revoked": revoked, "forgotten_locally": bool(had),
            "detail": detail, "message": message}


# --------------------------------------------------------------------------
#   Reading - card-free, read-only
# --------------------------------------------------------------------------

def _text(value: Any, cap: int = 300) -> str:
    return _gc._outside_plain(value)[:cap]


def _task_row(item: dict, list_title: str, list_id: str = "") -> dict:
    return {
        "list_id": str(list_id or "")[:200],
        "id": str(item.get("id") or "")[:200],
        "title": _text(item.get("title") or "(no title)"),
        "due": _text(item.get("due") or "", 40),
        "notes": _text(item.get("notes") or "", _MAX_NOTE_CHARS),
        "list": list_title,
    }


def _not_ready(message: str, **extra) -> dict:
    return dict({"ok": False, "connected": False, "tasks": [], "lists": [],
                 "count": 0, "message": message}, **extra)


#: What a read says while Lockdown is on (the owner, 2026-12-30).
LOCKDOWN_READ_WORDS = ("Lockdown is on, so Atlas did not read Google Tasks. Lockdown is "
                       "turned off on the PC (Settings, What asks first).")


def list_tasks(*, transport: Optional[Callable] = None) -> dict:
    """The owner's open (not ticked-off) tasks, grouped by list. Never raises.
    Under Lockdown it reads nothing: this read has no card."""
    if not enabled():
        return _not_ready("Google Tasks is switched off. Turn it on with `py -3 "
                          "jarvis_google_tasks.py enable` in the backend folder.", switched_off=True)
    if _gc.lockdown_on():
        return _not_ready(LOCKDOWN_READ_WORDS, lockdown=True)
    try:
        token = access_token(transport=transport)
    except NotConnected as exc:
        return _not_ready(str(exc) + " (set-up steps: " + SETUP_DOC + ")")
    except FlowError as exc:
        return _not_ready(str(exc))
    headers = {"Authorization": "Bearer " + token}
    try:
        status, body = _gc._call(
            "GET", API_BASE + "/users/@me/lists?" + urlencode(
                {"maxResults": _MAX_LISTS}), headers=headers, transport=transport)
        if status == 401:                       # a stale access token: refresh once
            headers = {"Authorization": "Bearer " + access_token(
                transport=transport, force_refresh=True)}
            status, body = _gc._call(
                "GET", API_BASE + "/users/@me/lists?" + urlencode(
                    {"maxResults": _MAX_LISTS}), headers=headers, transport=transport)
        if status != 200:
            return _not_ready("Google would not list your task lists (error "
                              "number {}).".format(status))
        lists, flat = [], []
        for item in (body.get("items") or [])[:_MAX_LISTS]:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            title = _text(item.get("title") or "(untitled list)", 120)
            qs = urlencode({"showCompleted": "false", "showHidden": "false",
                            "maxResults": _MAX_TASKS_PER_LIST})
            st, tb = _gc._call(
                "GET", API_BASE + "/lists/" + quote(str(item["id"]), safe="")
                + "/tasks?" + qs, headers=headers, transport=transport)
            if st != 200:
                lists.append({"title": title, "tasks": [],
                              "problem": "Google answered with error number {}"
                              .format(st)})
                continue
            rows = [_task_row(t, title, item["id"]) for t in (tb.get("items") or [])
                    if isinstance(t, dict) and t.get("status") != "completed"
                    and not t.get("deleted")][:_MAX_TASKS_PER_LIST]
            room = _MAX_TASKS_TOTAL - len(flat)
            rows = rows[:max(0, room)]
            lists.append({"title": title, "tasks": rows})
            flat.extend(rows)
    except (FlowError, NotConnected) as exc:
        return _not_ready(str(exc))
    with _LOCK:
        _SNAPSHOT["last_read"] = time.monotonic()
        _SNAPSHOT["tasks"] = {r["id"]: {"title": r["title"], "list": r["list"],
                                        "list_id": r["list_id"]}
                              for r in flat if r["id"]}
    return {"ok": True, "connected": True, "lists": lists, "tasks": flat,
            "count": len(flat), "read_only": False,
            "message": ("You have {} open task(s) in Google Tasks.".format(len(flat))
                        if flat else "Google Tasks has no open tasks.")}


# --------------------------------------------------------------------------
#   Writes - add one task, tick one off, ONE card each
# --------------------------------------------------------------------------

LAST_WORDS = {
    "approved": "Done - and it is in your Google Tasks.",
    "denied": "Nothing was changed - you said no.",
    "timed_out": "Nothing was changed - the card timed out.",
    "refused": "Nothing was changed.",
    "failed": "Nothing was changed - Google refused or the PC could not send it.",
    "stale": "Nothing was changed - I have not read your tasks just now. Ask me to "
             "list them first.",
}

CARD_TITLES = {
    "add": "Atlas wants to add a task to your Google Tasks",
    "complete": "Atlas wants to tick off a task in your Google Tasks",
}
CARD_WHY = ("Nothing is sent to Google until you say yes. The card shows the exact "
            "task.")
_WAIT_AFTER_GATE = 30.0
_GATE_TIMEOUT_FALLBACK = 600.0


def _gate_timeout() -> float:
    try:
        import jarvis_gate
        seconds = float(getattr(jarvis_gate, "APPROVAL_TIMEOUT", 0) or 0)
        return seconds if seconds > 0 else _GATE_TIMEOUT_FALLBACK
    except Exception:
        return _GATE_TIMEOUT_FALLBACK


def _gate(action: str, detail: dict, prompt: str):
    """jarvis_gate.check(), failing closed."""
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _tier_of(action: str) -> str:
    try:
        return str(_gc._fw().action_tier(action))
    except Exception:
        return "ask"


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-google-tasks-card", daemon=True).start()


def _words(kind: str, task: dict) -> str:
    lines = [CARD_TITLES[kind], "", CARD_WHY, "",
             "Task: " + str(task.get("title") or "(no title)"),
             "List: " + str(task.get("list") or "your default list")]
    if task.get("due"):
        lines.append("Due:  " + str(task["due"])[:10])
    if task.get("notes"):
        lines.append("Notes: " + str(task["notes"])[:300])
    return "\n".join(lines)


def _card_says_yes(kind: str, task: dict, *, gate=None, tier_of=None,
                   spawn=None) -> tuple:
    """(True, "") only on a person's yes; (False, outcome) otherwise. Blocks
    until the card is answered or the gate gives up."""
    detail = {
        "what": "{} a Google Tasks task".format(kind),
        "kind": kind,
        "title": task.get("title", ""),
        "list": task.get("list", ""),
        "due": task.get("due", ""),
        "task_id": task.get("id", ""),
        "leaves_this_pc": True,
        "text": CARD_TITLES[kind],
        "card": _words(kind, task),
    }
    gate, tier_of, spawn = gate or _gate, tier_of or _tier_of, spawn or _spawn
    box: dict = {}

    def ask() -> None:
        try:
            box["verdict"] = gate(ACTION_WRITE, detail, detail["card"])
        except Exception as exc:
            box["error"] = type(exc).__name__

    try:
        spawn(ask)
    except Exception:
        return False, "refused"
    deadline = time.time() + _gate_timeout() + _WAIT_AFTER_GATE
    while "verdict" not in box and "error" not in box and time.time() < deadline:
        time.sleep(0.02)
    if "error" in box or "verdict" not in box:
        return False, "refused"
    v = box["verdict"]
    # A person's yes and nothing weaker: tier "ask" AND outcome "approved".
    if not (getattr(v, "allowed", False) is True and getattr(v, "tier", None) == "ask"
            and getattr(v, "outcome", None) == "approved"):
        outcome = getattr(v, "outcome", None)
        return False, outcome if outcome in ("denied", "timed_out") else "refused"
    if tier_of(ACTION_WRITE) != "ask":
        return False, "refused"
    return True, ""


def _refuse(code: int, why: str, outcome: str = "refused") -> tuple:
    return code, {"ok": False, "outcome": outcome, "error": why,
                  "message": LAST_WORDS.get(outcome, LAST_WORDS["refused"])}


def _need_write() -> None:
    if not enabled():
        raise NotConnected("Google Tasks is switched off - turn it on first")
    if not refresh_token_present():
        raise NotConnected("Google Tasks is not connected yet - see " + SETUP_DOC)
    if not write_scope():
        raise NotConnected("the saved Google sign-in can only view tasks - sign in "
                           "again to allow adding and ticking off (" + SETUP_DOC + ")")


def stale_reason(*, now: Optional[float] = None) -> str:
    """Why a tick-off must not be sent, or "". Rule 4."""
    with _LOCK:
        last = float(_SNAPSHOT.get("last_read") or 0.0)
    if not last:
        return "I have not read your tasks this run"
    current = time.monotonic() if now is None else float(now)
    if current - last > _gc.STREAM_MAX_AGE:
        return ("I read your tasks {:.0f} minutes ago, which is too long to act on"
                .format((current - last) / 60.0))
    return ""


def _due_value(raw: Any) -> str:
    """A plain YYYY-MM-DD becomes Google's RFC 3339 midnight; anything else is
    refused rather than guessed."""
    text = str(raw or "").strip()
    if not text:
        return ""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text + "T00:00:00.000Z"
    return "?"


def _send_json(method: str, url: str, body: dict, *,
               transport: Optional[Callable] = None) -> tuple:
    token = access_token(transport=transport)
    return _gc._call(method, url, form=body, headers={
        "Authorization": "Bearer " + token,
        "Content-Type": "application/json"}, transport=transport)


def add_task(fields: dict, *, gate=None, tier_of=None, spawn=None,
             transport: Optional[Callable] = None) -> tuple:
    """POST /api/google-tasks/add - ONE task, after ONE card."""
    try:
        _need_write()
    except NotConnected as exc:
        return _refuse(409, str(exc))
    fields = fields if isinstance(fields, dict) else {}
    title = _text(fields.get("title") or "", 200).strip()
    if not title:
        return _refuse(400, "a task needs a title")
    due = _due_value(fields.get("due"))
    if due == "?":
        return _refuse(400, "the due date must look like 2026-12-31")
    notes = _text(fields.get("notes") or "", _MAX_NOTE_CHARS)
    shown = {"title": title, "notes": notes, "due": due, "list": "your default list"}
    yes, outcome = _card_says_yes("add", shown, gate=gate, tier_of=tier_of, spawn=spawn)
    if not yes:
        return _refuse(403 if outcome in ("denied", "timed_out") else 503,
                       "nothing was sent to Google", outcome)
    body = {"title": title}
    if notes:
        body["notes"] = notes
    if due:
        body["due"] = due
    try:
        status, out = _send_json("POST", API_BASE + "/lists/@default/tasks", body,
                                 transport=transport)
    except NotConnected as exc:
        return _refuse(409, str(exc))
    except FlowError as exc:
        return _refuse(503, str(exc), "failed")
    if status not in (200, 201):
        return _refuse(502, "Google refused the new task (error number {})"
                       .format(status), "failed")
    with _LOCK:                                   # the lists are now out of date
        _SNAPSHOT["last_read"], _SNAPSHOT["tasks"] = 0.0, {}
    return 200, {"ok": True, "outcome": "approved",
                 "task": _task_row(out if isinstance(out, dict) else {}, "your default list"),
                 "message": LAST_WORDS["approved"]}


def complete_task(fields: dict, *, gate=None, tier_of=None, spawn=None,
                  transport: Optional[Callable] = None) -> tuple:
    """POST /api/google-tasks/complete - tick off ONE task the last read saw."""
    try:
        _need_write()
    except NotConnected as exc:
        return _refuse(409, str(exc))
    fields = fields if isinstance(fields, dict) else {}
    task_id = str(fields.get("id") or "").strip()
    if not task_id:
        return _refuse(400, "say which task (its id from the list)")
    why = stale_reason()
    if why:
        return _refuse(409, why, "stale")
    with _LOCK:
        seen = dict(_SNAPSHOT["tasks"].get(task_id) or {})
    if not seen:
        return _refuse(409, "that task was not in the last read of your lists", "stale")
    shown = {"title": seen["title"], "list": seen["list"], "id": task_id}
    yes, outcome = _card_says_yes("complete", shown, gate=gate, tier_of=tier_of,
                                  spawn=spawn)
    if not yes:
        return _refuse(403 if outcome in ("denied", "timed_out") else 503,
                       "nothing was sent to Google", outcome)
    url = (API_BASE + "/lists/" + quote(seen["list_id"], safe="") + "/tasks/"
           + quote(task_id, safe=""))
    try:
        status, _out = _send_json("PATCH", url, {"status": "completed"},
                                  transport=transport)
    except NotConnected as exc:
        return _refuse(409, str(exc))
    except FlowError as exc:
        return _refuse(503, str(exc), "failed")
    if status != 200:
        return _refuse(502, "Google refused to tick it off (error number {})"
                       .format(status), "failed")
    with _LOCK:
        _SNAPSHOT["last_read"], _SNAPSHOT["tasks"] = 0.0, {}
    return 200, {"ok": True, "outcome": "approved", "message": LAST_WORDS["approved"]}


def find_open_task(words: str) -> list:
    """Tasks in the last read whose title contains `words` (case-insensitive)."""
    needle = str(words or "").strip().lower()
    if not needle:
        return []
    with _LOCK:
        items = list(_SNAPSHOT["tasks"].items())
    return [dict(v, id=k) for k, v in items if needle in str(v["title"]).lower()]


# --------------------------------------------------------------------------
#   status - what the apps read, and never a token
# --------------------------------------------------------------------------

def status() -> dict:
    flow = pending()
    refresh = refresh_token_present()
    on = enabled()
    needs = []
    if not client_source():
        needs.append("a Google client ID and secret (Calendar's is reused if it "
                     "has one)")
    if not refresh:
        needs.append("a Google sign-in")
    if not on:
        needs.append("the switch turned on")
    if refresh and not write_scope():
        needs.append("a new sign-in to allow adding and ticking off tasks "
                     "(the saved one can only view)")
    with _LOCK:
        held = bool(_ACCESS.get("token"))
    return {
        "enabled": on,
        "connected": bool(on and refresh),
        "refresh_token_saved": refresh,
        "client_id": client_id(),
        "client_id_set": bool(client_id()),
        "client_secret_set": client_secret_present(),
        "client_from": client_source(),
        "access_token_in_memory": held,
        "needs": needs,
        "flow": (flow.outcome() if flow is not None else {"outcome": "none"}),
        "read_only": not (refresh and write_scope()),
        "can_write": bool(refresh and write_scope()),
        "writes_need_a_card": True,
        "scope": " ".join(SCOPES),
        "token_store": ("Windows Credential Manager, under \"" + TARGET_REFRESH
                        + "\" - never a file, never the environment, never the phone"),
    }


# --------------------------------------------------------------------------
#   The owner's commands
# --------------------------------------------------------------------------

def _usage() -> str:
    return (
        "Google Tasks, in the backend folder:\n"
        "    py -3 jarvis_google_tasks.py status\n"
        "    py -3 jarvis_google_tasks.py client <client-id>   (optional - Calendar's\n"
        "                                    client is reused if you have one; then\n"
        "                                    paste the secret, it is not shown)\n"
        "    py -3 jarvis_google_tasks.py connect\n"
        "    py -3 jarvis_google_tasks.py enable | disable\n"
        "    py -3 jarvis_google_tasks.py list\n"
        "    py -3 jarvis_google_tasks.py disconnect\n")


def _main(argv, *, getpass_fn: Optional[Callable[[str], str]] = None) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd not in ("status", "client", "connect", "enable", "disable", "list",
                   "disconnect"):
        print(_usage())
        return 2
    if cmd == "status":
        st = status()
        print("Switched on:    " + ("yes" if st["enabled"] else "no"))
        print("Connected:      " + ("yes" if st["connected"] else "no"))
        print("Client:         " + (st["client_from"] or "(none saved)"))
        print("Refresh token:  " + ("saved" if st["refresh_token_saved"] else "(not saved)"))
        print("Kept in:        " + st["token_store"])
        if st["needs"]:
            print("Still needed:   " + ", ".join(st["needs"]))
        return 0
    if cmd in ("enable", "disable"):
        set_enabled(cmd == "enable")
        print("Google Tasks is now " + ("ON." if cmd == "enable" else "OFF."))
        return 0
    if cmd == "list":
        out = list_tasks()
        print(out["message"])
        for row in out["tasks"]:
            print("  [{}] {}{}".format(row["list"], row["title"],
                                       " (due " + row["due"][:10] + ")" if row["due"] else ""))
        return 0 if out["ok"] else 1
    if cmd == "client":
        if len(argv) < 3 or not str(argv[2]).strip():
            print(_usage())
            return 2
        ask = getpass_fn
        if ask is None:
            try:
                import getpass as _getpass
                ask = _getpass.getpass
            except Exception:
                ask = None
        secret = ""
        if ask is not None:
            try:
                secret = ask("Paste the client secret (nothing is shown): ") or ""
            except (EOFError, KeyboardInterrupt):
                secret = ""
        try:
            out = set_client(argv[2], secret.strip() or None)
        except ValueError as exc:
            print(str(exc))
            return 1
        print("Client ID saved. Client secret: "
              + ("saved in Windows Credential Manager." if out["client_secret_set"]
                 else "not saved."))
        return 0
    if cmd == "connect":
        try:
            started = start()
        except FlowError as exc:
            print(str(exc))
            return 1
        print("Your browser should have opened Google's sign-in page.")
        if not started["browser_opened"]:
            print("It did not open by itself - paste this into your browser "
                  "(it expires in ten minutes):")
            print("  " + started["auth_url"])
        print("Waiting for the sign-in to come back to this PC...")
        result = wait(FLOW_SECONDS + 30)
        if result.get("outcome") == "connected":
            print("Connected. Next: py -3 jarvis_google_tasks.py enable")
            return 0
        print("Nothing was saved (" + str(result.get("outcome")) + ")"
              + ((": " + str(result.get("error"))) if result.get("error") else "."))
        return 1
    print(disconnect()["message"])
    return 0


# --------------------------------------------------------------------------
#   The routes
# --------------------------------------------------------------------------

STATUS_PATH = "/api/google-tasks/status"
TASKS_PATH = "/api/google-tasks/tasks"
START_PATH = "/api/google-tasks/start"
CANCEL_PATH = "/api/google-tasks/cancel"
DISCONNECT_PATH = "/api/google-tasks/disconnect"
ENABLE_PATH = "/api/google-tasks/enable"
CLIENT_PATH = "/api/google-tasks/client"
ADD_PATH = "/api/google-tasks/add"
COMPLETE_PATH = "/api/google-tasks/complete"
ROUTES = (STATUS_PATH, TASKS_PATH, START_PATH, CANCEL_PATH, DISCONNECT_PATH,
          ENABLE_PATH, CLIENT_PATH, ADD_PATH, COMPLETE_PATH)


def handle_get(route: str, query: str = "", *,
               transport: Optional[Callable] = None) -> tuple:
    if route == STATUS_PATH:
        return 200, status()
    if route == TASKS_PATH:
        return 200, list_tasks(transport=transport)
    return 404, {"ok": False, "error": "no such route"}


def handle_post(route: str, body: dict, *, transport: Optional[Callable] = None,
                opener: Optional[Callable[[str], Any]] = None,
                gate=None, tier_of=None, spawn=None) -> tuple:
    body = body if isinstance(body, dict) else {}
    if route == ADD_PATH:
        return add_task(body, gate=gate, tier_of=tier_of, spawn=spawn,
                        transport=transport)
    if route == COMPLETE_PATH:
        return complete_task(body, gate=gate, tier_of=tier_of, spawn=spawn,
                             transport=transport)
    if route == START_PATH:
        try:
            return 200, dict(start(opener=opener), ok=True)
        except FlowError as exc:
            return 400, {"ok": False, "error": str(exc)}
    if route == CANCEL_PATH:
        return 200, {"ok": True, "cancelled": cancel()}
    if route == DISCONNECT_PATH:
        return 200, disconnect(revoke=bool(body.get("revoke", True)),
                               transport=transport)
    if route == ENABLE_PATH:
        try:
            return 200, set_enabled(body.get("enabled"))
        except ValueError as exc:
            return 400, {"ok": False, "error": str(exc)}
    if route == CLIENT_PATH:
        try:
            return 200, set_client(body.get("client_id"), body.get("client_secret"))
        except ValueError as exc:
            return 400, {"ok": False, "error": str(exc)}
    return 404, {"ok": False, "error": "no such route"}


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap do_GET/do_POST so the routes above are answered here, after the
    server's own origin and token checks. Everything else goes straight to the
    original handler - the same shape jarvis_google_calendar.install uses."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_google_tasks", False):
        return "  tasks      Google Tasks (already on)"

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
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        route = parts.path.rstrip("/")
        if route not in ROUTES:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get(route, parts.query)
        except Exception as exc:                # the name only: a message can carry a URL
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route not in ROUTES:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception as exc:
            return self._send(400, {"ok": False, "error": type(exc).__name__})
        if not isinstance(body, dict):
            return self._send(400, {"ok": False,
                                    "error": "the request must be a JSON object"})
        try:
            code, out = handle_post(route, body)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_google_tasks = True
    do_POST._jarvis_google_tasks = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    on = enabled()
    return ("  tasks      Google Tasks (add and tick off behind a card): "
            + ("on" if on and refresh_token_present()
               else "on, but not signed in" if on
               else "off - run enable in the backend folder when ready"))


if __name__ == "__main__":
    import sys as _sys
    raise SystemExit(_main(_sys.argv))
