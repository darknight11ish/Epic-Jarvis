"""jarvis_smart_memory.py - the five "smart memory" switches, one place.

THE OWNER'S ASKS, 2026-12-13: "atlas shouldnt remember things like I've asked
what 2+2 is in the past", "it should have smart memory management", then, for
the plan's four changes, "All four (2)" and "build all of them with the
ability to turn them off" - each switch changeable in Settings, by chat and
from Atlas Live, on the phone and the PC.

THE FIVE SWITCHES (`SWITCHES` below, in this order everywhere)
    skip_questions  ON  - the learner is told to keep only facts about the
                          owner's own life, and jarvis_intake drops a new fact
                          that only says the owner asked something ("Owner has
                          asked what 2+2 is") or is a bare sum.
    worth_cards     ON  - the overnight tidy's "Worth keeping?" card about a
                          saved fact that looks like a passing question or
                          general knowledge (jarvis_tidy). Accepting is a
                          Forget.
    quiet_recall    OFF - the memory re-ranker plus its "stay quiet" gate
                          (jarvis_memory): recall re-checks which saved facts
                          fit the question and leaves out ones that do not.
                          OFF to start, because the owner's 2026-09-26 rule
                          keeps a recall change only once the memory self-test
                          shows it helps; the switch is the owner's way to try
                          it. JARVIS_MEMORY_RERANK=1 / JARVIS_MEMORY_QUIET_GATE=1
                          still turn the two halves on as before.
    fade_unused     ON  - the tidy's "Still worth keeping?" card about a fact
                          Atlas saved by itself over 90 days ago and has not
                          used in an answer since. Accepting ENDS it as
                          history, never a Forget.
    merge_repeats   (the file's [memory] tidy_duplicates) - the tidy's "Said
                          twice?" card (2026-12-08). Until this switch is used
                          it follows jarvis-framework.toml exactly as before
                          (on in a fresh install since 2026-12-11).

WHAT THEY NEVER DO
    No switch removes, edits or hides a fact by itself: the three tidy looks
    raise cards only, and the night still runs only while "Overnight memory
    tidying" is on. Neither direction raises an approval card - each switch
    only decides whether Atlas ASKS (or, for the skip list, whether it saves
    a passing question), so it is a preference like the Anti-Slop filter. The
    file holds five yes/no values and a time, never a fact or a word.

WHERE IT IS KEPT
    `smart-memory.json` in the backend's config folder. A missing or damaged
    file, or a value that is not a real true/false, is that switch's default.

ROUTES (installed by plugins/ready/smart-memory, no patch)
    GET  /api/memory/smart                     the five switches and the tidy's state
    POST /api/memory/smart {"switch": id, "on": bool}   ONE change, cardless

docs/JARVIS-API.md section 19 and 78.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

STATE_PATH = "/api/memory/smart"
FILE_NAME = "smart-memory.json"
TITLE = "Smart memory"
DETAIL = ("How Atlas keeps its memory tidy. None of these removes anything by "
          "itself: the overnight tidy only asks you, one fact at a time.")

#: id -> (default, title, what it does). `None` as a default means "what the
#: settings file says" (merge_repeats only).
SWITCHES: dict = {
    "skip_questions": (
        True, "Skip passing questions",
        "Atlas does not save that you asked something, or general knowledge "
        "like sums and capitals. Facts about your own life are saved as before."),
    "worth_cards": (
        True, "Ask about old trivia",
        "The overnight tidy asks about saved facts that look like a passing "
        "question or general knowledge. Nothing goes unless you tap it."),
    "quiet_recall": (
        False, "Quieter recall",
        "Atlas re-checks which saved facts fit your question and leaves out "
        "the ones that do not. Off to start: it is a try until the memory "
        "self-test on this PC shows it helps."),
    "fade_unused": (
        True, "Ask about facts Atlas never uses",
        "The overnight tidy asks about a fact Atlas saved by itself over 3 "
        "months ago and has not needed since. Stopping it keeps it in the "
        "history."),
    "merge_repeats": (
        None, "Ask about facts said twice",
        "The overnight tidy asks about two saved facts that say the same "
        "thing, and keeps the newer one if you say so."),
}
ORDER = tuple(SWITCHES)

TIDY_OFF_NOTE = ("The three tidy questions only come while Overnight memory "
                 "tidying is on.")
MISSING = "Your PC's Atlas has no smart memory switches yet - run apply-patches.ps1 on the PC."

_LOCK = threading.Lock()


def _config_dir() -> Optional[Path]:
    try:
        import jarvis_framework as fw
        return Path(fw.CONFIG_DIR)
    except Exception:
        return None


def _path() -> Optional[Path]:
    d = _config_dir()
    return d / FILE_NAME if d is not None else None


def _file() -> dict:
    p = _path()
    if p is None or not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _merge_default() -> bool:
    """What `[memory] tidy_duplicates` says, read the way jarvis_tidy always
    read it. Off on any doubt."""
    try:
        import jarvis_framework as fw
        mem = (fw.load_framework() or {}).get("memory") or {}
        raw = mem.get("tidy_duplicates") if isinstance(mem, dict) else None
    except Exception:
        return False
    return raw is True or str(raw).strip().lower() == "on"


def default(key: str) -> bool:
    d = SWITCHES[key][0]
    return _merge_default() if d is None else bool(d)


def chosen(key: str) -> Optional[bool]:
    """The owner's own choice for one switch, or None when they never made
    one (then the default holds)."""
    v = _file().get(key)
    return v if isinstance(v, bool) else None


def enabled(key: str) -> bool:
    """One switch, as it stands. An unknown name is off. Never raises."""
    if key not in SWITCHES:
        return False
    try:
        v = chosen(key)
        return default(key) if v is None else v
    except Exception:
        d = SWITCHES[key][0]
        return bool(d) if d is not None else False


def _tidy_on() -> Optional[bool]:
    try:
        import jarvis_sleep
        return bool(jarvis_sleep.enabled())
    except Exception:
        return None


def said(key: str, on: bool) -> str:
    title = SWITCHES[key][1]
    return f"{title} is {'on' if on else 'off'}."


def state() -> dict:
    """The five switches in the PC's own words, and whether the tidy runs."""
    rows = []
    for key in ORDER:
        _d, title, detail = SWITCHES[key]
        rows.append({"id": key, "title": title, "detail": detail,
                     "on": enabled(key), "default": default(key),
                     "tidy": key in ("worth_cards", "fade_unused", "merge_repeats")})
    tidy = _tidy_on()
    out = {"ok": True, "title": TITLE, "detail": DETAIL, "switches": rows,
           "tidy_on": tidy}
    if tidy is False:
        out["tidy_note"] = TIDY_OFF_NOTE
    out["words"] = " ".join(said(r["id"], r["on"]) for r in rows)
    return out


def _publish() -> None:
    """A doorbell for an open Settings page or plate: one `smart_memory`
    frame, which carries only the five yes/no values."""
    try:
        import jarvis_events
        jarvis_events.BUS.publish("smart_memory",
                                  {k: enabled(k) for k in ORDER})
    except Exception:
        pass


def set_switch(key: str, on: bool) -> dict:
    """ONE change, cardless either way. Writes the whole small file
    atomically (a temp file renamed over the real one)."""
    if key not in SWITCHES:
        return {"ok": False, "error": "unknown_switch",
                "message": f"smart memory has no switch called {key}"}
    if not isinstance(on, bool):
        return {"ok": False, "error": "bad_value", "message": "on must be true or false"}
    p = _path()
    if p is None:
        return {"ok": False, "error": "no_config",
                "message": "this PC has no settings folder to save it in"}
    with _LOCK:
        data = _file()
        data[key] = on
        data["changed"] = time.time()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            tmp.replace(p)
        except Exception as exc:
            return {"ok": False, "error": type(exc).__name__,
                    "message": "the smart memory setting could not be saved"}
    try:
        import jarvis_framework as fw
        fw.audit_log("memory.smart_switch", {"switch": key, "on": on})
    except Exception:
        pass
    if key in ("worth_cards", "fade_unused", "merge_repeats"):
        # No job to add or remove: these looks are steps of the one tidy job,
        # read each night, so the next night simply follows the switch.
        pass
    _publish()
    out = state()
    out.update({"id": key, "on": on, "said": said(key, on)})
    if on and key in ("worth_cards", "fade_unused", "merge_repeats") \
            and out.get("tidy_on") is False:
        out["said"] += " " + TIDY_OFF_NOTE
    return out


def status_words() -> str:
    return state()["words"]


# --------------------------------------------------------------------------
#   Routes
# --------------------------------------------------------------------------


def handle_get(route: str, query: str = "") -> tuple:
    if route != STATE_PATH:
        return 404, {"ok": False, "error": "not_found"}
    return 200, state()


def handle_post(route: str, body: object) -> tuple:
    if route != STATE_PATH:
        return 404, {"ok": False, "error": "not_found"}
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "bad_body",
                     "message": "the request body must be a JSON object"}
    key, on = body.get("switch"), body.get("on")
    if not isinstance(key, str) or not isinstance(on, bool) or set(body) - {"switch", "on"}:
        return 400, {"ok": False, "error": "bad_body",
                     "message": 'need {"switch": "<name>", "on": true|false}'}
    out = set_switch(key, on)
    if not out.get("ok"):
        return (400 if out.get("error") in ("unknown_switch", "bad_value") else 503), out
    return 200, out


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `do_GET`/`do_POST` so /api/memory/smart is answered here, after
    the server's own origin and token checks - the jarvis_antislop shape, so
    no patch carries this feature (plugins/ready/smart-memory)."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_smart_memory", False):
        return "smart-memory   smart memory switches (already on)"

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
        if route != STATE_PATH:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get(route, parts.query)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        route = parts.path.rstrip("/")
        if route != STATE_PATH:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:
            body = None
        try:
            code, out = handle_post(route, body)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_smart_memory = True
    do_POST._jarvis_smart_memory = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "smart-memory   smart memory switches (GET/POST /api/memory/smart)"
