"""jarvis_close_apps.py - Atlas closes apps on the phone that the owner picked.

NEW MODULE, shipped whole, no patch: jarvis_brain_reads.install() wraps its one
route round the server, jarvis_quick.py answers the owner's words, and
jarvis_schedule.py runs the scheduled version. docs/JARVIS-API.md,
"Closing apps on the phone".

THE OWNER'S CHOICE (2026-12-31): "Really close apps". Atlas force-stops apps
the owner has put on a list, when asked or on a schedule. An ordinary Android
app cannot do that (Android 14 and later), so the phone uses Shizuku, a
separate free app the owner installs and starts themselves.

THE SHAPE
  * OFF until the owner turns it on (one card). Off is at once.
  * The list is the owner's: adding an app is one card naming the app and its
    package; removing one is at once. Nothing else can add to it.
  * Every close is the owner's yes: one card now, or, for a schedule, the yes
    given when it was set up (jarvis_preapproval, 30 days, pauses if the list
    changed). There is no "approve all" and no standing yes.
  * The PC sends the phone a doorbell with no words (`close_apps`: an id and a
    time). The phone then asks for that job once, with its token, and can only
    get back packages that are still on the list. It force-stops those and
    reports what happened, which is kept and listed.
  * The phone does nothing while its event link is stale, and a job that is not
    collected in `JOB_SECONDS` is gone.

NEVER CLOSED, whatever anyone says: `refused()` (Atlas's own hard list, reused
from jarvis_app_control - system screens, password managers, banks,
authenticators, the private network - plus Shizuku, Google Play services,
launchers and keyboards). The phone checks its own list too.

Standard library only. Opens no socket.
"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlsplit

ROUTE = "/api/phone/close"
EVENT = "close_apps"
STATE_NAME = "close_apps.json"
#: Turning it on and adding an app are settings changes; closing is a phone
#: action. Both are already "ask" in the shipped tiers.
ACTION_SETTING = "change_own_config"
ACTION_CLOSE = "control_phone"

#: How long the phone has to collect a job before it is gone.
JOB_SECONDS = 120.0
MAX_APPS = 30
MAX_NAME = 40
MAX_RUNS = 20
MAX_WHY = 120

_PACKAGE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+$")

#: Beyond jarvis_app_control's own hard list: closing these would break the
#: phone or stop the feature itself.
EXTRA_DENY = {
    "android": "Android itself",
    "com.google.android.gms": "Google Play services",
    "com.google.android.gsf": "Google's services framework",
    "moe.shizuku.privileged.api": "Shizuku, which does the closing",
}
EXTRA_DENY_PARTS = (("launcher", "a home screen"), ("inputmethod", "a keyboard"),
                    (".keyboard", "a keyboard"), ("com.android.providers.", "Android's own storage"),
                    # A force-stopped clock loses its alarms: a missed wake-up.
                    ("deskclock", "your clock and its alarms"),
                    ("clockpackage", "your clock and its alarms"))

WARNING = ("A closed app sends no notifications and rings no alarms until you open it "
           "again, and anything unsaved in it is lost.")
OFF = ("Closing apps is switched off. Turn it on in the Atlas app on your phone, "
       "Settings, Close apps.")
EMPTY = ("There are no apps on your close list yet. Add them in the Atlas app on your "
         "phone, Settings, Close apps.")
BUSY = "There is already a card for closing apps - answer it first."

_LOCK = threading.RLock()
#: Jobs the phone has not collected yet: id -> {"apps", "expires"}. Memory only,
#: so a yes never outlives a restart.
_JOBS: dict = {}
_ASKING = {"close": False}

#: Tests stand in for the gate, the tier, the state folder, the bus and threads.
_STATE: dict = {"gate": None, "tier_of": None, "dir": None, "publish": None,
                "spawn": None}


class CloseError(ValueError):
    """A refusal in the owner's words. Nothing changed."""


# ---------------------------------------------------------------------------
#   The file
# ---------------------------------------------------------------------------
def _dir() -> Path:
    if _STATE.get("dir"):
        return Path(_STATE["dir"])
    import jarvis_asks_first as AF
    return AF._config_dir()


def _read() -> dict:
    """{"on", "apps", "runs"}. Missing or damaged reads as off and empty."""
    try:
        doc = json.loads((_dir() / STATE_NAME).read_text(encoding="utf-8"))
        assert isinstance(doc, dict)
    except Exception:                                       # noqa: BLE001
        doc = {}
    apps = []
    for row in doc.get("apps") or ():
        if (isinstance(row, dict) and isinstance(row.get("name"), str)
                and isinstance(row.get("package"), str)
                and _PACKAGE.match(row["package"]) and not refused(row["package"])):
            apps.append({"name": row["name"][:MAX_NAME], "package": row["package"]})
    return {"on": doc.get("on") is True, "apps": apps[:MAX_APPS],
            "runs": [r for r in (doc.get("runs") or ()) if isinstance(r, dict)][-MAX_RUNS:]}


def _write(doc: dict) -> None:
    folder = _dir()
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / (STATE_NAME + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    tmp.replace(folder / STATE_NAME)


def _audit(event: str, detail: dict) -> None:
    try:
        import jarvis_framework as fw
        fw.audit_log(event, detail)
    except Exception:                                       # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
#   What may never be closed
# ---------------------------------------------------------------------------
def refused(package) -> str:
    """The plain name of why Atlas will never close this package, or ""."""
    pkg = str(package or "").strip().lower()
    if not pkg:
        return "no app"
    if pkg in EXTRA_DENY:
        return EXTRA_DENY[pkg]
    for part, human in EXTRA_DENY_PARTS:
        if part in pkg:
            return human
    try:
        import jarvis_app_control as AC
        _sentence, human = AC.denied_app(pkg)
        return human
    except Exception:                                       # noqa: BLE001
        return "something Atlas cannot check on this PC"    # fail closed


def _app(name, package) -> dict:
    if not isinstance(name, str) or not isinstance(package, str):
        raise CloseError("One app at a time: one name and one package.")
    name = " ".join(name.split())
    package = package.strip()
    if not name or len(name) > MAX_NAME or any(ord(c) < 32 for c in name):
        raise CloseError(f"An app's name is 1 to {MAX_NAME} plain characters.")
    if not _PACKAGE.match(package):
        raise CloseError("That is not an Android app's package name.")
    why = refused(package)
    if why:
        raise CloseError(f"{name} is {why}, and Atlas will never close it. Nothing was "
                         "changed.")
    return {"name": name, "package": package}


def _find(apps: list, name: str) -> Optional[dict]:
    want = " ".join(str(name or "").split()).casefold()
    return next((a for a in apps if want in (a["name"].casefold(), a["package"].casefold())),
                None)


def chosen(which: str, doc: Optional[dict] = None) -> list:
    """The apps a close would act on: "all", or one listed name. CloseError when
    off, empty or not listed."""
    doc = doc or _read()
    if not doc["on"]:
        raise CloseError(OFF)
    if not doc["apps"]:
        raise CloseError(EMPTY)
    if str(which or "all").strip().casefold() == "all":
        return list(doc["apps"])
    one = _find(doc["apps"], which)
    if one is None:
        raise CloseError(f"{which} is not on your close list, so Atlas will not close it. "
                         "Add it in the Atlas app on your phone, Settings, Close apps.")
    return [one]


def known(name: str) -> bool:
    return _find(_read()["apps"], name) is not None


def names(apps: list) -> str:
    got = [a["name"] for a in apps]
    return got[0] if len(got) == 1 else ", ".join(got[:-1]) + " and " + got[-1]


# ---------------------------------------------------------------------------
#   Reading
# ---------------------------------------------------------------------------
def view(now: Optional[float] = None) -> dict:
    now = time.time() if now is None else now
    doc = _read()
    runs = []
    for run in reversed(doc["runs"]):
        run = dict(run)
        if run.get("state") == "sent" and now - float(run.get("at") or 0) > JOB_SECONDS:
            run["state"] = "no_answer"
        run["said"] = _run_words(run)
        runs.append(run)
    return {"ok": True, "available": True, "on": doc["on"], "apps": doc["apps"],
            "count": len(doc["apps"]), "runs": runs, "warning": WARNING}


def _run_words(run: dict) -> str:
    asked = names([{"name": n} for n in run.get("asked") or ["the apps"]])
    state = run.get("state")
    if state == "sent":
        return f"Asked your phone to close {asked}. No answer yet."
    if state == "no_answer":
        return (f"Your phone did not answer, so {asked} may not have been closed. Open "
                "Atlas on the phone and check it is connected.")
    parts = []
    if run.get("closed"):
        parts.append("Closed " + names([{"name": n} for n in run["closed"]]) + ".")
    for name, why in run.get("failed") or ():
        parts.append(f"Did not close {name}: {why}")
    return " ".join(parts) or "Nothing was closed."


def last_words(now: Optional[float] = None) -> str:
    runs = view(now)["runs"]
    if not runs:
        return "Atlas has not closed any apps on your phone yet."
    return "Latest first: " + " ".join(
        f"{time.strftime('%d %b %H:%M', time.localtime(r['at']))}: {r['said']}"
        for r in runs[:5])


# ---------------------------------------------------------------------------
#   The card
# ---------------------------------------------------------------------------
def _dep(name: str, default):
    return _STATE.get(name) or default


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _tier(action: str) -> str:
    import jarvis_gate
    try:
        return str(jarvis_gate.tier_of(action))
    except Exception:                                       # noqa: BLE001
        return str(jarvis_gate._tiers().get(action, "ask"))


def _yes(action: str, detail: dict, prompt: str) -> str:
    """One card. "approved" only for a person's yes at tier "ask"."""
    try:
        if _dep("tier_of", _tier)(action) != "ask":
            return "refused"
        v = _dep("gate", _gate)(action, detail, prompt)
    except Exception:                                       # noqa: BLE001
        return "refused"
    if getattr(v, "tier", None) != "ask":
        return "refused"
    outcome = getattr(v, "outcome", None)
    if getattr(v, "allowed", False) is True and outcome in (None, "approved"):
        return "approved"
    return outcome if outcome in ("denied", "timed_out") else "refused"


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-close-apps", daemon=True).start()


def card_text(apps: list) -> str:
    lines = [f"Close {'this app' if len(apps) == 1 else 'these apps'} on your phone now?", ""]
    lines += [f"- {a['name']} ({a['package']})" for a in apps]
    lines += ["", "Atlas force-stops them. " + WARNING + " Nothing else on the phone changes. "
              "If you say no, nothing happens."]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
#   Closing
# ---------------------------------------------------------------------------
def _publish(kind: str, data: dict) -> None:
    import jarvis_events
    jarvis_events.BUS.publish(kind, data)


def send(which: str = "all", *, now: Optional[float] = None,
         only: Optional[list] = None) -> str:
    """Send an APPROVED close to the phone. Only a caller that holds the
    owner's yes may call this. `only` is the packages a card named, so an app
    added while it waited is not closed. Returns plain words."""
    now = time.time() if now is None else now
    with _LOCK:
        doc = _read()
        apps = chosen(which, doc)
        if only is not None:
            apps = [a for a in apps if a["package"] in only]
        jid = "c" + uuid.uuid4().hex[:12]
        for old in [k for k, j in _JOBS.items() if now > j["expires"]]:
            del _JOBS[old]               # two closes at once must both arrive
        _JOBS[jid] = {"apps": apps, "expires": now + JOB_SECONDS}
        doc["runs"].append({"id": jid, "at": now, "state": "sent",
                            "asked": [a["name"] for a in apps]})
        doc["runs"] = doc["runs"][-MAX_RUNS:]
        _write(doc)
        try:
            _dep("publish", _publish)(EVENT, {"id": jid, "at": now})
        except Exception:                                   # noqa: BLE001
            _JOBS.pop(jid, None)
            raise CloseError("Atlas could not reach your phone just now, so nothing was "
                             "closed.")
    _audit("close_apps.sent", {"id": jid, "count": len(apps)})
    return (f"Asked your phone to close {names(apps)}. It happens only if the Atlas app on "
            "the phone is connected.")


def request(which: str = "all") -> tuple:
    """(started, words): raise ONE card to close now, without waiting for it."""
    try:
        apps = chosen(which)
    except CloseError as exc:
        return False, str(exc)
    with _LOCK:
        if _ASKING["close"]:
            return False, BUSY
        _ASKING["close"] = True

    def run() -> None:
        try:
            outcome = _yes(ACTION_CLOSE, {"what": "close apps", "count": len(apps),
                                          "leaves_this_pc": False}, card_text(apps))
            if outcome != "approved":
                _audit("close_apps.refused", {"outcome": outcome})
                return
            # What the card named, if it is all still listed and switched on.
            named = [a["package"] for a in apps]
            if not set(named) <= {a["package"] for a in chosen("all")}:
                _audit("close_apps.refused", {"outcome": "withdrawn"})
                return
            send("all", only=named)
        except CloseError:
            _audit("close_apps.refused", {"outcome": "withdrawn"})
        finally:
            _ASKING["close"] = False

    _dep("spawn", _spawn)(run)
    return True, ("There is a card to close " + names(apps) + " on your phone. Nothing "
                  "closes until you say yes.")


def claim(jid, *, now: Optional[float] = None) -> tuple:
    """The phone collects ONE job, once. (code, body)."""
    now = time.time() if now is None else now
    with _LOCK:
        job = _JOBS.pop(str(jid or ""), None)
        if job is None or now > job["expires"]:
            return 409, {"ok": False, "error": "There is nothing approved to close."}
        doc = _read()
        # Taken again now: switched off or removed since the yes means no.
        listed = {a["package"] for a in doc["apps"]} if doc["on"] else set()
        apps = [a for a in job["apps"] if a["package"] in listed]
    return 200, {"ok": True, "id": jid, "apps": apps}


def report(jid, closed, failed) -> tuple:
    """What the phone did. Only names from that job are kept."""
    with _LOCK:
        doc = _read()
        run = next((r for r in doc["runs"] if r.get("id") == jid and r.get("state") == "sent"),
                   None)
        if run is None:
            return 409, {"ok": False, "error": "That close is not waiting for an answer."}
        asked = list(run.get("asked") or [])
        run["state"] = "done"
        run["closed"] = [n for n in (closed or []) if isinstance(n, str) and n in asked]
        run["failed"] = [[str(f.get("name")), str(f.get("why") or "")[:MAX_WHY]]
                         for f in (failed or []) if isinstance(f, dict) and f.get("name") in asked]
        _write(doc)
    _audit("close_apps.done", {"id": jid, "closed": len(run["closed"]),
                               "failed": len(run["failed"])})
    return 200, {"ok": True}


# ---------------------------------------------------------------------------
#   Changing the switch and the list
# ---------------------------------------------------------------------------
def _apply(mutate: Callable[[dict], None]) -> None:
    with _LOCK:
        doc = _read()
        mutate(doc)
        _write(doc)


def change(body) -> tuple:
    """POST /api/phone/close. One change, or one close, per call."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "Say what to change."}
    action = str(body.get("action") or "")
    if action == "claim":
        return claim(body.get("id"))
    if action == "report":
        return report(body.get("id"), body.get("closed"), body.get("failed"))
    if action == "close":
        started, said = request(body.get("app") or "all")
        return (202 if started else 409), {"ok": started, "waiting": started, "said": said,
                                           **({} if started else {"error": said})}
    if action == "off":
        _apply(lambda d: d.update(on=False))
        with _LOCK:
            _JOBS.clear()
        _audit("close_apps.off", {})
        return 200, dict(view(), said="Closing apps is off.")
    if action == "remove":
        one = _find(_read()["apps"], body.get("package") or body.get("name"))
        if one is None:
            return 404, {"ok": False, "error": "That app is not on the list."}
        _apply(lambda d: d.update(apps=[a for a in d["apps"]
                                        if a["package"] != one["package"]]))
        _audit("close_apps.removed", {"package": one["package"]})
        return 200, dict(view(), said=f"{one['name']} is off the list.")
    if action == "on":
        if _read()["on"]:
            return 200, dict(view(), said="Closing apps is already on.")
        prompt = ("Let Atlas close apps on your phone?\n\nOnly apps you put on the list, "
                  "and each close still needs your yes (a schedule gets it when you set it "
                  "up). Needs the Shizuku app on the phone. " + WARNING)
        if _yes(ACTION_SETTING, {"setting": "close_apps", "value": True,
                                 "leaves_this_pc": False}, prompt) != "approved":
            return 409, {"ok": False, "error": "That was not approved, so nothing changed."}
        _apply(lambda d: d.update(on=True))
        _audit("close_apps.on", {})
        return 200, dict(view(), said="Closing apps is on.")
    if action == "add":
        try:
            app = _app(body.get("name"), body.get("package"))
            doc = _read()
            if any(a["package"] == app["package"] for a in doc["apps"]):
                raise CloseError(f"{app['name']} is already on the list.")
            if len(doc["apps"]) >= MAX_APPS:
                raise CloseError(f"The list holds {MAX_APPS} apps. Remove one first.")
        except CloseError as exc:
            return 400, {"ok": False, "error": str(exc)}
        prompt = (f"Let Atlas close \"{app['name']}\" ({app['package']}) on your phone?\n\n"
                  "It only joins the list; closing it still needs your yes. " + WARNING)
        if _yes(ACTION_SETTING, {"setting": "close_apps", "app": app["name"],
                                 "package": app["package"],
                                 "leaves_this_pc": False}, prompt) != "approved":
            return 409, {"ok": False, "error": "That was not approved, so nothing changed."}

        def add(d: dict) -> None:
            if not any(a["package"] == app["package"] for a in d["apps"]):
                d["apps"].append(app)

        _apply(add)
        _audit("close_apps.added", {"package": app["package"]})
        return 200, dict(view(), said=f"{app['name']} is on the list.")
    return 400, {"ok": False, "error": "Say on, off, add, remove, close, claim or report."}


# ---------------------------------------------------------------------------
#   For jarvis_schedule: a close approved when it was set up
# ---------------------------------------------------------------------------
def problem(which) -> str:
    """'' when a schedule may be saved for `which`, else one plain sentence."""
    if not isinstance(which, str) or not which.strip():
        return "Say which app to close, or all."
    try:
        chosen(which)
    except CloseError as exc:
        return str(exc)
    return ""


def pin(which: str) -> dict:
    """What a yes is about: these exact apps. ValueError in a sentence."""
    return {"what": "close-apps", "which": which,
            "apps": sorted(a["package"] for a in chosen(which)),
            "names": names(chosen(which))}


def facts(which: str) -> dict:
    try:
        return {"apps": sorted(a["package"] for a in chosen(which))}
    except CloseError as exc:
        return {"problem": str(exc)}


# ---------------------------------------------------------------------------
#   The route
# ---------------------------------------------------------------------------
def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """GET and POST /api/phone/close, wrapped round the server's handler after
    its own origin and token checks (the shape jarvis_routines uses)."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_close_apps", False):
        return "  closeapps  closing apps on the phone (already on)"

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:                                   # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def _route(self) -> bool:
        return urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/") == ROUTE

    def do_GET(self):
        if not _route(self):
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = 200, view()
        except Exception as exc:                            # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        if not _route(self):
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:                                   # noqa: BLE001
            body = None
        try:
            code, out = change(body)
        except Exception as exc:                            # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_close_apps = True
    do_POST._jarvis_close_apps = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "  closeapps  closing apps on the phone (GET/POST /api/phone/close)"


def configure(**kw) -> None:
    """Tests only."""
    for key in _STATE:
        _STATE[key] = kw.get(key)
    _JOBS.clear()
    _ASKING["close"] = False
