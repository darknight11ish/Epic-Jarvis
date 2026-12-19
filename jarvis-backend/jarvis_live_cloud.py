"""jarvis_live_cloud.py - Atlas Live's cloud and speak-up options: the settings
and the rules, in one place.

NEW MODULE, shipped whole (2026-12-19). The owner's picks, from the doc
"Atlas Live: proactive voice, cloud modes and what to build next":

  * every choice is a setting, and the approval one can also be changed by
    asking Atlas (the registry rows in jarvis_settings_registry);
  * a pure cloud option from the start, with NO charge per hour of talk;
  * all four free cloud routes as options:
      1. free cloud brain, local voice   - Atlas hears and speaks on this PC
         and sends only the words to free cloud text models, moving to the
         next service when one is used up for the day;
      2. Gemini's free Live voice        - Google's free Live model hears and
         answers; Google may use and read what is said, so it is never the
         default and never for private talk;
      3. both, as settings               - brain "free" and voice "gemini_free"
         together; the private route stays the default;
      4. free brain plus a few cents per hard question - brain
         "free_plus_paid": the hard questions use the per-question cloud route
         of `jarvis_cloud_kinds` (PR #2199, the no-storage OpenRouter route or
         OpenAI's own API), each still behind its own card.
  * how a cloud send is approved: a tap every time, one tap per Live session,
    or a standing setting;
  * when Atlas may speak up on its own: only at your pauses, mid-sentence for
    something urgent, or never.

WHAT THIS MODULE IS, AND WHAT IT IS NOT YET
It holds the four settings, the file they live in, the card rule for changing
them, and the pure decisions a Live turn will ask: which route answers this
question, which free service is next, and what leaves the PC. It opens no
socket and sends nothing. The Live turn does not call it yet: that wiring,
Gemini's voice relay and the speak-up listener are the next PRs, and every
status sentence here says so rather than letting a saved setting read as a
working feature.

THE RULES THAT NOTHING HERE CAN LOOSEN
  * Memory, email, files, passwords, chats and settings never leave the PC
    (the owner's first rule). `plan_turn` only ever names the question's own
    words as what leaves, and a question the router's own checks call private,
    a secret, or Lockdown on, stays here whatever the settings say.
  * Never DeepSeek: no free route names it, and the paid hard-question route
    is `jarvis_cloud_kinds`, which keeps code off it.
  * The owner creates every account and key himself. A service with no saved
    key is simply skipped, and the status says which key is missing.
  * Changing a setting toward MORE cloud raises ONE `change_own_config` card
    and writes nothing before the yes; toward less is instant (the rule
    `jarvis_presets.cloud_escalate` and `jarvis_cloud_kinds` keep).

THE FILES, in the settings folder (`jarvis_presets._config_dir()`):
  live-cloud.json          {"brain", "voice", "approval", "speak_up"}.
                           Missing: the defaults (everything private).
                           Unreadable or corrupt: the defaults too - the
                           tightest choice of each - and the status says so.
  live-cloud-sessions.json the "yes for this Live session" grants: a hash of
                           the session id and when it ends. Never a word.
  live-cloud-used-up.json  which free service ran out today and until when.
                           Service ids and times only.

Standard library only. No I/O at import. Never raises into a Live turn.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
#   The four settings
# ---------------------------------------------------------------------------

#: Each setting: its choices, least to most open, and their plain words.
SETTINGS = {
    "brain": (
        ("local", "This PC only"),
        ("free", "Free cloud brain (words only)"),
        ("free_plus_paid", "Free cloud brain, plus a few cents per hard question"),
    ),
    "voice": (
        ("local", "This PC's voice"),
        ("gemini_free", "Gemini's free Live voice"),
    ),
    "approval": (
        ("each_time", "A tap every time"),
        ("once_per_session", "One tap per Live session"),
        ("standing", "No tap: a standing setting"),
    ),
    "speak_up": (
        ("never", "Never: only when I finish"),
        ("pauses", "Only at my pauses"),
        ("urgent", "Mid-sentence for something urgent"),
    ),
}

#: What each setting is called in the apps and in a sentence.
LABELS = {
    "brain": "Live's cloud brain",
    "voice": "Live's voice",
    "approval": "Approving cloud help in Live",
    "speak_up": "When Atlas may speak up in Live",
}

#: Everything private and quiet until the owner chooses otherwise.
DEFAULTS = {"brain": "local", "voice": "local", "approval": "each_time",
            "speak_up": "never"}

#: Settings where a later choice sends more off the PC, or lets Atlas act more
#: on its own: a change toward the later choice raises the card. speak_up is
#: here too - Atlas talking unasked is a change the owner should see once.
LOOSER_NEEDS_CARD = frozenset(SETTINGS)

#: The free cloud brain's services, in the order they are tried. Each is an
#: existing `jarvis_chatbot_api` preset (its pinned host, its key store, its
#: money ledger) with the model that its free tier serves. DeepSeek is not
#: here and never may be. Cerebras and GitHub Models are free too and are
#: added once they have presets of their own.
FREE_BRAIN = (
    {"pid": "groq_api", "model": "openai/gpt-oss-20b", "name": "Groq", "key": "Groq",
     "limit": "about 30 a minute and 1,000 a day"},
    {"pid": "openrouter_api", "model": "openrouter/free", "name": "OpenRouter's free models",
     "key": "OpenRouter",
     "limit": "50 a day, or 1,000 a day after a one-time $10 top-up"},
)

#: Gemini's free Live voice. The key is the owner's own, from Google AI Studio.
GEMINI_FREE = {"name": "Gemini's free Live voice", "model": "gemini-3.8-live",
               "keys_from": "https://aistudio.google.com/apikey"}

SESSION_MINUTES = 120
MAX_GRANTS = 64

SETTINGS_FILE = "live-cloud.json"
SESSIONS_FILE = "live-cloud-sessions.json"
USED_UP_FILE = "live-cloud-used-up.json"

STATE_PATH = "/api/live/cloud"
SESSION_YES_PATH = "/api/live/cloud/session-yes"

CARD_ACTION = "change_own_config"

#: Said wherever a saved setting could be mistaken for a working feature.
NOT_WIRED = ("Saved. Live turns don't use this yet: the next Atlas update "
             "connects it.")

_LOCK = threading.RLock()


def _rank(name: str, choice: str) -> int:
    ids = [c for c, _ in SETTINGS[name]]
    return ids.index(choice) if choice in ids else 0


def words_for(name: str, choice: str) -> str:
    return dict(SETTINGS.get(name, ())).get(choice, choice)


# ---------------------------------------------------------------------------
#   The files
# ---------------------------------------------------------------------------

def _config_dir() -> Path:
    try:
        import jarvis_presets as P                              # noqa: PLC0415
        return Path(P._config_dir())
    except Exception:                                           # noqa: BLE001
        env = os.environ.get("OPENJARVIS_CONFIG_DIR")
        return Path(os.path.expanduser(env)) if env else (
            Path(os.path.expanduser("~")) / ".openjarvis")


def _path(name: str) -> Path:
    return _config_dir() / name


def _write_json(path: Path, doc) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
        return True
    except Exception:                                           # noqa: BLE001
        return False


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:                                           # noqa: BLE001
        return None


def read_settings() -> tuple:
    """({setting: choice}, readable, why). Never raises.

    A missing file is the defaults. A file that cannot be read is the defaults
    too (they are the tightest choice of every setting), and `why` says so. A
    choice this module does not know reads as that setting's default."""
    path = _path(SETTINGS_FILE)
    if not path.exists():
        return dict(DEFAULTS), True, ""
    doc = _read_json(path)
    if not isinstance(doc, dict):
        return (dict(DEFAULTS), False,
                f"{SETTINGS_FILE} cannot be read, so Live stays on this PC until "
                "a choice is saved again")
    out = {}
    for name, choices in SETTINGS.items():
        got = doc.get(name)
        out[name] = got if got in dict(choices) else DEFAULTS[name]
    return out, True, ""


def setting(name: str) -> str:
    try:
        return read_settings()[0].get(name, DEFAULTS.get(name, ""))
    except Exception:                                           # noqa: BLE001
        return DEFAULTS.get(name, "")


# ---------------------------------------------------------------------------
#   Changing a setting
# ---------------------------------------------------------------------------

def _gate(action: str, detail: dict, prompt: str):
    class _Refused:
        allowed = False
        outcome = "refused"

    try:
        import jarvis_gate                                      # noqa: PLC0415
        return jarvis_gate.check(action, detail, prompt=prompt)
    except Exception:                                           # noqa: BLE001
        return _Refused()


def _card_words(name: str, now: str, want: str) -> str:
    base = (f"{LABELS[name]}: \"{words_for(name, now)}\" becomes "
            f"\"{words_for(name, want)}\".")
    if name == "brain":
        return (base + " The words of a Live question may go to a free cloud "
                "service, one at a time and only as your approval setting says. "
                "Memory, email, files, passwords and private questions stay on "
                "this PC. Free services may keep what they receive under their "
                "own terms.")
    if name == "voice":
        return (base + " While it is on, what you say in Live goes to Google, "
                "which may use it to improve its products and may have people "
                "read it. Memory, email and files stay on this PC.")
    if name == "approval":
        return (base + " Fewer taps before a Live question goes to the cloud. "
                "Private questions still never go.")
    return (base + " Atlas may start talking without being asked, at the moments "
            "this choice allows.")


def set_option(name, choice, *, gate_check=None) -> tuple:
    """Change one setting. Tighter is at once; looser raises ONE card first."""
    if name not in SETTINGS:
        return 400, {"ok": False, "error": "unknown setting; expected one of "
                                           + ", ".join(SETTINGS)}
    if choice not in dict(SETTINGS[name]):
        return 400, {"ok": False, "error": "unknown choice; expected one of "
                                           + ", ".join(c for c, _ in SETTINGS[name])}
    with _LOCK:
        rows, readable, _why = read_settings()
        now = rows[name]
        if now == choice and readable:
            return 200, {"ok": True, "changed": False, "card": False,
                         "said": f"{LABELS[name]} is already \"{words_for(name, choice)}\".",
                         "state": state()}
        looser = name in LOOSER_NEEDS_CARD and _rank(name, choice) > _rank(name, now)
        if looser:
            verdict = (gate_check or _gate)(
                CARD_ACTION, {"text": _card_words(name, now, choice),
                              "costs_money": "cloud" if choice == "free_plus_paid" else ""},
                f"change {LABELS[name].lower()}")
            if not getattr(verdict, "allowed", False):
                return 200, {"ok": False, "changed": False, "card": True,
                             "outcome": str(getattr(verdict, "outcome", "refused")),
                             "said": "Not changed.", "state": state()}
            rows, readable, _why = read_settings()
        rows[name] = choice
        if not _write_json(_path(SETTINGS_FILE), {k: rows[k] for k in SETTINGS}):
            return 503, {"ok": False, "changed": False, "card": looser,
                         "error": "the setting could not be saved on this PC"}
    said = f"{LABELS[name]}: \"{words_for(name, choice)}\"."
    if choice != DEFAULTS[name]:
        said += " " + NOT_WIRED
    return 200, {"ok": True, "changed": True, "card": looser, "said": said,
                 "state": state()}


# ---------------------------------------------------------------------------
#   "Yes for this Live session"
# ---------------------------------------------------------------------------

def _session_key(session) -> str:
    s = str(session or "").strip()
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:32] if s else ""


def _read_grants(now: float) -> list:
    doc = _read_json(_path(SESSIONS_FILE))
    rows = doc.get("grants") if isinstance(doc, dict) else None
    out = []
    for r in rows if isinstance(rows, list) else []:
        if (isinstance(r, dict) and isinstance(r.get("key"), str)
                and isinstance(r.get("until"), (int, float)) and r["until"] > now):
            out.append({"key": r["key"], "until": float(r["until"])})
    return out[-MAX_GRANTS:]


def session_yes(session, now: Optional[float] = None) -> bool:
    key = _session_key(session)
    if not key:
        return False
    t = time.time() if now is None else now
    try:
        return any(r["key"] == key for r in _read_grants(t))
    except Exception:                                           # noqa: BLE001
        return False


def grant_session(session, now: Optional[float] = None) -> tuple:
    """The owner's "yes for this Live session" (his tap on the card). Only
    counts while the approval setting is "once_per_session"."""
    key = _session_key(session)
    if not key:
        return 400, {"ok": False, "error": "send the Live session's id"}
    if setting("approval") != "once_per_session":
        return 409, {"ok": False, "error": "the approval setting is not \"one tap per "
                                           "Live session\", so each question asks"}
    t = time.time() if now is None else now
    with _LOCK:
        grants = [r for r in _read_grants(t) if r["key"] != key]
        grants.append({"key": key, "until": t + SESSION_MINUTES * 60})
        if not _write_json(_path(SESSIONS_FILE), {"grants": grants[-MAX_GRANTS:]}):
            return 503, {"ok": False, "error": "the yes could not be saved on this PC"}
    return 200, {"ok": True, "minutes": SESSION_MINUTES}


def end_session(session, now: Optional[float] = None) -> None:
    key = _session_key(session)
    if not key:
        return
    t = time.time() if now is None else now
    with _LOCK:
        _write_json(_path(SESSIONS_FILE),
                    {"grants": [r for r in _read_grants(t) if r["key"] != key]})


# ---------------------------------------------------------------------------
#   Free services that ran out for the day
# ---------------------------------------------------------------------------

def _next_midnight_pacific(now: float) -> float:
    """The next midnight in Los Angeles (the owner's day), as a timestamp."""
    try:
        from zoneinfo import ZoneInfo                           # noqa: PLC0415
        tz = ZoneInfo("America/Los_Angeles")
    except Exception:                                           # noqa: BLE001
        tz = _dt.timezone(_dt.timedelta(hours=-8))
    here = _dt.datetime.fromtimestamp(now, tz)
    tomorrow = (here + _dt.timedelta(days=1)).replace(hour=0, minute=0, second=0,
                                                       microsecond=0)
    return tomorrow.timestamp()


def note_used_up(pid: str, *, retry_after: Optional[float] = None,
                 now: Optional[float] = None) -> float:
    """A free service said it is out (HTTP 429): skip it until `retry_after`
    seconds from now, or until the owner's next midnight. Returns the time."""
    t = time.time() if now is None else now
    until = t + float(retry_after) if retry_after and retry_after > 0 else _next_midnight_pacific(t)
    with _LOCK:
        doc = _read_json(_path(USED_UP_FILE))
        rows = doc if isinstance(doc, dict) else {}
        rows = {k: v for k, v in rows.items()
                if isinstance(k, str) and isinstance(v, (int, float)) and v > t}
        rows[str(pid)] = until
        _write_json(_path(USED_UP_FILE), rows)
    return until


def used_up_until(pid: str, now: Optional[float] = None) -> Optional[float]:
    t = time.time() if now is None else now
    doc = _read_json(_path(USED_UP_FILE))
    v = doc.get(pid) if isinstance(doc, dict) else None
    return float(v) if isinstance(v, (int, float)) and v > t else None


def _key_saved(pid: str) -> Optional[bool]:
    try:
        import jarvis_chatbot_api as API                        # noqa: PLC0415
        return API.key_saved(pid)
    except Exception:                                           # noqa: BLE001
        return None


def free_services(now: Optional[float] = None, key_saved=None) -> list:
    """Each free service with whether it can be used now, and why not."""
    ks = key_saved or _key_saved
    out = []
    for row in FREE_BRAIN:
        saved = ks(row["pid"])
        until = used_up_until(row["pid"], now)
        why = ""
        if saved is not True:
            why = (f"no {row['key']} key is saved on this PC" if saved is False
                   else f"this PC could not check for a {row['key']} key")
        elif until is not None:
            why = f"{row['name']} is used up for today"
        out.append({**row, "ready": not why, "why": why, "used_up_until": until})
    return out


def next_free_service(now: Optional[float] = None, key_saved=None) -> Optional[dict]:
    for row in free_services(now, key_saved):
        if row["ready"]:
            return row
    return None


# ---------------------------------------------------------------------------
#   One Live question: which route answers it
# ---------------------------------------------------------------------------

def _router():
    try:
        import jarvis_router as R                               # noqa: PLC0415
        return R
    except Exception:                                           # noqa: BLE001
        return None


def _stays_here(question: str) -> str:
    """Why this question may not leave the PC, or "". Fails closed."""
    R = _router()
    if R is None:
        return "this PC could not run its privacy checks"
    try:
        if R.lockdown_on():
            return "Lockdown is on"
    except Exception:                                           # noqa: BLE001
        return "this PC could not check Lockdown"
    try:
        if R.is_private(question):
            return "it touches something private"
        if R.looks_like_a_secret(question):
            return "it looks like it holds a password, key or card number"
    except Exception:                                           # noqa: BLE001
        return "this PC could not run its privacy checks"
    return ""


def plan_turn(question, *, session="", tainted: bool = False,
              local_failed: bool = False, now: Optional[float] = None,
              key_saved=None, settings: Optional[dict] = None) -> dict:
    """Which route answers this Live question. Never raises.

    {"route": "local" | "free" | "paid", "service": {...} | None,
     "needs_card": bool, "why": str, "leaves": str}

    `route` "local" with `why` set means a cloud route was chosen in the
    settings but this question stays here. `needs_card` means the approval
    setting asks for a tap before the words go. `leaves` is exactly what would
    leave the PC: the question's own words, nothing else."""
    q = str(question or "")
    try:
        s = settings or read_settings()[0]
    except Exception:                                           # noqa: BLE001
        s = dict(DEFAULTS)
    out = {"route": "local", "service": None, "needs_card": False, "why": "",
           "leaves": ""}
    brain = s.get("brain", "local")
    if brain == "local":
        return out
    if tainted:
        out["why"] = ("this conversation read text from outside, so it stays on "
                      "this PC")
        return out
    stay = _stays_here(q)
    if stay:
        out["why"] = f"this question stays on this PC: {stay}"
        return out
    if brain == "free_plus_paid" and local_failed:
        paid = _paid_rule(q, session)
        if paid.get("ok"):
            out.update({"route": "paid", "service": {"name": paid.get("service", "")},
                        "needs_card": not paid.get("session"),
                        "leaves": "the words of this one question"})
            return out
        out["why"] = paid.get("why", "")
    svc = next_free_service(now, key_saved)
    if svc is None:
        whys = [r["why"] for r in free_services(now, key_saved)]
        out["why"] = "no free cloud service is ready (" + "; ".join(whys) + ")"
        return out
    approval = s.get("approval", "each_time")
    needs = (approval == "each_time"
             or (approval == "once_per_session" and not session_yes(session, now)))
    out.update({"route": "free", "service": svc, "needs_card": needs,
                "leaves": "the words of this one question"})
    return out


#: The cloud-settings-by-kind module (jarvis_cloud_kinds, PR #2199), handed
#: in by the Live turn wiring; None until then.
PAID_KINDS = None


def _paid_rule(question: str, session) -> dict:
    """The hard-question route of `jarvis_cloud_kinds` (PR #2199), or why not."""
    # jarvis_cloud_kinds arrives with PR #2199, which is not merged yet, and
    # backend/test_shipped_modules.py rightly refuses an import of a module
    # this tree does not ship. So it is HANDED IN (`PAID_KINDS`) by the Live
    # turn wiring once #2199 is in; until then this route says plainly that
    # it is not on this PC.
    CK = PAID_KINDS
    if CK is None:
        return {"ok": False, "why": "the paid hard-question route needs the cloud "
                                    "settings by kind, which are not on this PC yet"}
    try:
        r = CK.rule(question, conversation=str(session or ""), answer_failed=True)
    except Exception:                                           # noqa: BLE001
        return {"ok": False, "why": "the paid hard-question route could not be checked"}
    if r.get("refuse_gate"):
        return {"ok": False, "why": str(r.get("refuse_why") or "")}
    try:
        service = CK.chosen_service()
    except Exception:                                           # noqa: BLE001
        service = ""
    if not service:
        return {"ok": False, "why": "no paid cloud service is chosen in Presets"}
    return {"ok": True, "service": service, "session": bool(r.get("session"))}


# ---------------------------------------------------------------------------
#   What each setting does today, in plain words
# ---------------------------------------------------------------------------

def gemini_voice_status() -> dict:
    """Gemini's free Live voice: chosen or not, and what it still needs
    (jarvis_live_gemini.status(); never the key)."""
    try:
        import jarvis_live_gemini as LG                         # noqa: PLC0415
        return LG.status()
    except Exception:                                           # noqa: BLE001
        chosen = setting("voice") == "gemini_free"
        return {"chosen": chosen, "ready": False, "wired": False,
                "why": ("Gemini's free Live voice is not connected yet: the PC needs "
                        "the voice relay from the next Atlas update and your own "
                        f"Gemini API key from {GEMINI_FREE['keys_from']}.")}


def speak_up_status() -> dict:
    """When Atlas may speak up on its own (jarvis_live_speak_up.status())."""
    try:
        import jarvis_live_speak_up as SU                       # noqa: PLC0415
        return SU.status(setting)
    except Exception:                                           # noqa: BLE001
        choice = setting("speak_up")
        if choice == "never":
            return {"choice": choice, "ready": True,
                    "why": "Atlas only answers when you finish."}
        return {"choice": choice, "ready": False,
                "why": ("Saved, but Atlas can't speak up on its own yet: that comes "
                        "in a later update, so for now it only answers when you "
                        "finish.")}


def state(now: Optional[float] = None, key_saved=None) -> dict:
    rows, readable, why = read_settings()
    return {
        "settings": [{"id": name, "label": LABELS[name], "choice": rows[name],
                      "words": words_for(name, rows[name]), "default": DEFAULTS[name],
                      "choices": [{"id": c, "words": w} for c, w in SETTINGS[name]]}
                     for name in SETTINGS],
        "free_services": [dict(r) for r in free_services(now, key_saved)],
        "gemini_voice": gemini_voice_status(),
        "speak_up": speak_up_status(),
        "wired": False,
        "wired_words": NOT_WIRED,
        "readable": readable,
        "why": why,
        "file": SETTINGS_FILE,
        "session_minutes": SESSION_MINUTES,
    }


# ---------------------------------------------------------------------------
#   Routes
# ---------------------------------------------------------------------------

def from_body(path: str, body) -> tuple:
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "expected a JSON object"}
    if path == STATE_PATH:
        return set_option(body.get("setting"), body.get("choice"))
    if path == SESSION_YES_PATH:
        return grant_session(body.get("session"))
    return 404, {"ok": False, "error": "Atlas has no Live cloud setting at that address"}


def install(Handler, *, origin_ok, token_ok, read_body) -> str:
    """Wire GET/POST /api/live/cloud and POST .../session-yes onto the HUD's
    Handler; every other path passes on."""
    original_get = getattr(Handler, "do_GET", None)
    original_post = getattr(Handler, "do_POST", None)

    def do_GET(self):
        path = str(getattr(self, "path", "") or "").split("?", 1)[0]
        if path != STATE_PATH:
            if original_get is None:
                return self._send(404, {"error": "Atlas has nothing at that address"})
            return original_get(self)
        if not origin_ok(self):
            return self._send(403, {"error": "cross-origin request refused"})
        if not token_ok(self):
            return self._send(401, {"error": "bad or missing X-Jarvis-Token"})
        return self._send(200, state())

    def do_POST(self):
        path = str(getattr(self, "path", "") or "").split("?", 1)[0]
        if path not in (STATE_PATH, SESSION_YES_PATH):
            if original_post is None:
                return self._send(404, {"error": "Atlas has nothing at that address"})
            return original_post(self)
        if not origin_ok(self):
            return self._send(403, {"error": "cross-origin request refused"})
        if not token_ok(self):
            return self._send(401, {"error": "bad or missing X-Jarvis-Token"})
        try:
            body = json.loads(read_body(self) or b"{}")
        except (ValueError, json.JSONDecodeError) as exc:
            return self._send(400, {"error": str(exc)})
        code, out = from_body(path, body)
        return self._send(code, out)

    Handler.do_GET = do_GET
    Handler.do_POST = do_POST
    return f"live cloud {STATE_PATH}, {SESSION_YES_PATH}"
