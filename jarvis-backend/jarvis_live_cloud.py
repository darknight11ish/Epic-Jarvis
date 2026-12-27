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
  * how a cloud send is approved: since 2026-12-27 Cloud help's main choice
    decides it (Off keeps Live here; "Ask every time" or "Ask once per chat");
  * when Atlas may speak up on its own: only at your pauses, mid-sentence for
    something urgent, or never.

WHAT THIS MODULE IS, AND WHAT IT IS NOT YET
It holds the six settings, the file they live in, the card rule for changing
them, and the decisions a Live turn asks: which route answers this question,
which free service is next, and what leaves the PC. It opens no socket and
sends nothing. Gemini's voice relay (jarvis_live_gemini.py) and the speak-up
logic (jarvis_live_speak_up.py) exist, but the Live stream does not call them
yet, and the paid hard-question route is not connected: every status sentence
here says so rather than letting a saved setting read as a working feature.

THE RULES THAT NOTHING HERE CAN LOOSEN
  * Memory, passwords, chats and settings never leave the PC, and email and
    files leave only as one tool result at a time, each after its own card
    that shows the text, never by a standing or once-per-session yes (the
    owner's first rule and his ruling of 2026-12-22,
    jarvis_live_cloud_tools.py). `plan_turn` only ever names the question's
    own words as what leaves, and a question the router's own checks call private,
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

import contextvars
import datetime as _dt
import hashlib
import re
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
    ),
    "speak_up": (
        ("never", "Never: only when I finish"),
        ("pauses", "Only at my pauses"),
        ("urgent", "Mid-sentence for something urgent"),
    ),
    # The owner's pick of 2026-12-19 ("All, as a setting"): where Atlas's
    # tools run while the free cloud brain answers Live. Tools staying on the
    # PC is the starting choice.
    "tools": (
        ("on_pc", "Tools stay on this PC"),
        ("cloud_asks", "The cloud asks, this PC runs the tool"),
    ),
    # The owner's pick of 2026-12-19 for "the cloud asks, this PC runs" ("Both,
    # as a setting", private-safe first): which tool results may go back to
    # the cloud brain. jarvis_live_cloud_tools.py does what it says.
    "results": (
        ("private_safe", "Only results that aren't private"),
        ("any_with_card", "Email and files too, each after a card showing the text"),
    ),
}

#: What each setting is called in the apps and in a sentence.
LABELS = {
    "brain": "Live's cloud brain",
    "voice": "Live's voice",
    "approval": "Approving cloud help in Live",
    "speak_up": "When Atlas may speak up in Live",
    "tools": "Where Live's tools run with the cloud brain",
    "results": "Which tool results may go to Live's cloud brain",
}

#: Everything private and quiet until the owner chooses otherwise.
DEFAULTS = {"brain": "local", "voice": "local", "approval": "each_time",
            "speak_up": "never", "tools": "on_pc", "results": "private_safe"}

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

#: What a Live turn uses today (2026-12-19, the Live turn wiring): the cloud
#: brain and the approval setting are used by every Live question; tools stay
#: on the PC. Gemini's voice, speaking up and "the cloud asks, this PC runs"
#: are saved and shown but not used yet, and each one's sentence says so.
WIRED_NOW = frozenset({("brain", "local"), ("brain", "free"),
                       ("approval", "each_time"),
                       ("approval", "once_per_session"),
                       ("tools", "on_pc"), ("tools", "cloud_asks"),
                       ("results", "private_safe"), ("results", "any_with_card"),
                       ("voice", "local"), ("speak_up", "never")})

#: The cloud lane a Live question goes to when the free cloud brain answers it.
#: `jarvis_presets.cloud_lanes()` offers it only during a Live turn with the
#: brain off "local"; `jarvis_router.choose()` decides it at its own gate, after
#: every privacy gate; `jarvis_chatbot_api.lane_service()` resolves it to the
#: next ready free service here, never to the owner's paid provider.
LIVE_LANE = "jarvis-live-free"

WIRED_WORDS = ("Live questions use the cloud brain and tools settings, and "
               "Cloud help's way of asking, now. Gemini's voice and speaking up on its own are saved but "
               "not used yet: the next Atlas updates connect them.")


PAID_NOT_WIRED = ("The free cloud brain is used now; paying a few cents for hard "
                  "questions is not connected yet.")


def not_wired_words(name: str, choice: str) -> str:
    """"" when a Live turn uses this choice today, else the sentence saying so."""
    if (name, choice) in WIRED_NOW:
        return ""
    if (name, choice) == ("brain", "free_plus_paid"):
        return PAID_NOT_WIRED
    return NOT_WIRED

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


def _main_choice() -> str:
    """Cloud help's main choice (jarvis_cloud_kinds); "off" when unreadable."""
    try:
        import jarvis_cloud_kinds as CK                         # noqa: PLC0415
        return CK.mode()
    except Exception:                                           # noqa: BLE001
        return "off"


def _follow_main_choice(rows: dict) -> dict:
    """Live follows the one main choice (2026-12-27): "Off" keeps Live on this
    PC, and its approval is the main one - the old "standing" (no tap) is gone."""
    choice = _main_choice()
    if choice == "off":
        rows["brain"], rows["voice"] = "local", "local"
    rows["approval"] = "once_per_session" if choice == "once_per_chat" else "each_time"
    return rows


def read_settings() -> tuple:
    """({setting: choice}, readable, why). Never raises.

    A missing file is the defaults. A file that cannot be read is the defaults
    too (they are the tightest choice of every setting), and `why` says so. A
    choice this module does not know reads as that setting's default."""
    path = _path(SETTINGS_FILE)
    if not path.exists():
        return _follow_main_choice(dict(DEFAULTS)), True, ""
    doc = _read_json(path)
    if not isinstance(doc, dict):
        return (dict(DEFAULTS), False,
                f"{SETTINGS_FILE} cannot be read, so Live stays on this PC until "
                "a choice is saved again")
    out = {}
    for name, choices in SETTINGS.items():
        got = doc.get(name)
        out[name] = got if got in dict(choices) else DEFAULTS[name]
    return _follow_main_choice(out), True, ""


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
                "Memory, passwords and private questions stay on this PC, and so "
                "do email and files unless you also choose to send them after a "
                "card. Free services may keep what they receive under their "
                "own terms.")
    if name == "voice":
        return (base + " While it is on, what you say in Live goes to Google, "
                "which may use it to improve its products and may have people "
                "read it. Atlas sends it no memory, email or files.")
    if name == "approval":
        return (base + " Fewer taps before a Live question goes to the cloud. "
                "Private questions still never go.")
    if name == "tools":
        return (base + " When the free cloud brain answers Live and a question "
                "needs one of Atlas's tools, the cloud asks for the tool, this PC "
                "runs it behind its usual cards, and the result goes to the cloud "
                "service as your results setting allows (to start, only results "
                "that aren't private: email, files, passwords and memory stay "
                "here).")
    if name == "results":
        return (base + " With \"the cloud asks, this PC runs\", an email or a "
                "file's text may go to the free cloud service, but each result only "
                "after a card shows you exactly the text that would leave and you "
                "say yes, every time. Memory, notes, calendar and anything that "
                "looks like a password, key or card number never go.")
    return (base + " Atlas may start talking without being asked, at the moments "
            "this choice allows.")


def set_option(name, choice, *, gate_check=None) -> tuple:
    """Change one setting. Tighter is at once; looser raises ONE card first."""
    if name == "approval":
        return 409, {"ok": False, "changed": False, "card": False,
                     "error": ("Live now follows Cloud help: choose \"Ask every time\" "
                               "or \"Ask once per chat\" there")}
    if name not in SETTINGS:
        return 400, {"ok": False, "error": "unknown setting; expected one of "
                                           + ", ".join(SETTINGS)}
    if choice not in dict(SETTINGS[name]):
        return 400, {"ok": False, "error": "unknown choice; expected one of "
                                           + ", ".join(c for c, _ in SETTINGS[name])}
    with _LOCK:
        if name in ("brain", "voice") and choice != "local" and _main_choice() == "off":
            return 409, {"ok": False, "changed": False, "card": False,
                         "error": ("Cloud help is Off, so Live stays on this PC. "
                                   "Change Cloud help first.")}
        rows, readable, _why = read_settings()
        now = rows[name]
        if now == choice and readable:
            already = f"{LABELS[name]} is already \"{words_for(name, choice)}\"."
            return 200, {"ok": True, "changed": False, "card": False,
                         "said": f"{already} {_missing_after(name)}".strip(),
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
        # Saved as chosen; "Off" is applied when read, so turning cloud help
        # back on restores what was picked here.
        saved = _read_json(_path(SETTINGS_FILE)) if _path(SETTINGS_FILE).exists() else {}
        rows = {k: ((saved or {}).get(k) if (saved or {}).get(k) in dict(SETTINGS[k])
                    else DEFAULTS[k]) for k in SETTINGS}
        rows[name] = choice
        if not _write_json(_path(SETTINGS_FILE), {k: rows[k] for k in SETTINGS}):
            return 503, {"ok": False, "changed": False, "card": looser,
                         "error": "the setting could not be saved on this PC"}
    said = f"{LABELS[name]}: \"{words_for(name, choice)}\"."
    later = not_wired_words(name, choice)
    if later:
        said += " " + later
    said = f"{said} {_missing_after(name)}".strip()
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


def end_all_sessions() -> None:
    """Forget every "yes for this Live session": a session ended or a new one
    began (jarvis_live). Never raises."""
    try:
        with _LOCK:
            if _path(SESSIONS_FILE).exists():
                _write_json(_path(SESSIONS_FILE), {"grants": []})
    except Exception:                                           # noqa: BLE001
        pass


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


def _money_why(pid: str, company: str) -> str:
    """Why this service cannot be used although its key is saved, or "". A free
    model still needs a monthly money limit: without one the send is refused
    (jarvis_chatbot_api.ready_for), so Live must not call the service ready."""
    try:
        import jarvis_chatbot_api as API                        # noqa: PLC0415
        if API.limit_of(pid) is None:
            return f"no monthly money limit is set for {company}"
        return API.ready_for(pid).rstrip(".")
    except Exception:                                           # noqa: BLE001
        return f"this PC could not check the money limit for {company}"


def free_services(now: Optional[float] = None, key_saved=None,
                  money_why=None) -> list:
    """Each free service with whether it can be used now, and why not."""
    ks = key_saved or _key_saved
    # A test that stands in for the key store has no money file to read.
    mw = money_why or (_money_why if key_saved is None else (lambda _p, _c: ""))
    out = []
    for row in FREE_BRAIN:
        saved = ks(row["pid"])
        until = used_up_until(row["pid"], now)
        why = ""
        if saved is not True:
            why = (f"no {row['key']} key is saved on this PC" if saved is False
                   else f"this PC could not check for a {row['key']} key")
        elif mw(row["pid"], row["key"]):
            why = mw(row["pid"], row["key"])
        elif until is not None:
            why = f"{row['name']} is used up for today"
        out.append({**row, "ready": not why, "why": why, "used_up_until": until,
                    "key_saved": saved is True})
    return out


def next_free_service(now: Optional[float] = None, key_saved=None) -> Optional[dict]:
    for row in free_services(now, key_saved):
        if row["ready"]:
            return row
    return None


# ---------------------------------------------------------------------------
#   What a choice still needs before it can work
# ---------------------------------------------------------------------------

NEEDS_KEY_AND_LIMIT = (
    "Still needed for the free cloud brain: a Groq or OpenRouter key AND a "
    "monthly money limit for that service (the free models cost nothing, but "
    "Atlas still asks for a limit). Until then Live answers on this PC. Set "
    "both on the PC: Settings, Chatbot API keys.")

NEEDS_SWITCH = (
    "\"The cloud asks, this PC runs the tool\" also needs Cloud help. It is Off, "
    "so questions that need a tool are answered on this PC. Change it in "
    "Settings, under Cloud help.")

#: Said when Cloud help is Off and Live's own choices would use the cloud.
CLOUD_OFF_WORDS = ("Cloud help is Off, so Live stays on this PC whatever is picked "
                   "here. Change it in Settings, under Cloud help.")

NEEDS_FREE_BRAIN = (
    "\"The cloud asks, this PC runs the tool\" does nothing while Live's cloud "
    "brain is \"This PC only\". Choose a free cloud brain above to use it.")


def standing_cloud_on() -> bool:
    """Is Cloud help on (jarvis_presets.escalate_on)? Anything unreadable is
    off. The name is from the old standing switch it replaced."""
    try:
        import jarvis_presets as P                              # noqa: PLC0415
        return bool(P.escalate_on())
    except Exception:                                           # noqa: BLE001
        return False


def missing(rows: dict, *, now: Optional[float] = None, key_saved=None,
            money_why=None) -> list:
    """[(setting, sentence)] for every chosen option that cannot work yet, in
    plain words. Turns nothing on."""
    if _main_choice() == "off":
        saved = _read_json(_path(SETTINGS_FILE)) if _path(SETTINGS_FILE).exists() else {}
        saved = saved if isinstance(saved, dict) else {}
        wants = (saved.get("brain", "local") != "local"
                 or saved.get("voice", "local") != "local"
                 or rows.get("tools") == "cloud_asks")
        return [("brain", CLOUD_OFF_WORDS)] if wants else []
    out = []
    brain = rows.get("brain", "local") != "local"
    if brain:
        services = free_services(now, key_saved, money_why)
        # "Used up for today" passes by itself, so it is not something to set up.
        if not any(r["ready"] or r["used_up_until"] for r in services):
            keyed = [r for r in services if r["key_saved"]]
            if keyed:
                out.append(("brain", (
                    "Still needed for the free cloud brain: " + "; ".join(
                        r["why"] for r in keyed) + ". Until then Live answers on "
                    "this PC. On the PC: Settings, Chatbot API keys, type a "
                    "monthly amount such as 1 beside the service and press "
                    "\"Set this limit\".")))
            else:
                out.append(("brain", NEEDS_KEY_AND_LIMIT))
    if rows.get("tools") == "cloud_asks":
        if not brain:
            out.append(("tools", NEEDS_FREE_BRAIN))
        if not standing_cloud_on():
            out.append(("tools", NEEDS_SWITCH))
    return out


def _missing_after(name: str) -> str:
    """The missing-things sentences that belong beside a change to `name`."""
    try:
        return " ".join(words for about, words in missing(read_settings()[0])
                        if about == name or (name == "brain" and about == "tools"))
    except Exception:                                           # noqa: BLE001
        return ""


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
        import jarvis_cloud_kinds as CK                         # noqa: PLC0415
        hit = CK.never_hit(question)
        if hit:
            return CK.never_reason(hit)
    except Exception:                                           # noqa: BLE001
        return "this PC could not check your never-send list"
    try:
        if R.is_private(question):
            return "it touches something private"
        if R.looks_like_a_secret(question):
            return "it looks like it holds a password, key or card number"
    except Exception:                                           # noqa: BLE001
        return "this PC could not run its privacy checks"
    return ""


def _has_private(question) -> bool:
    """A name, a contact detail or "don't send ..." in the words: always asked."""
    try:
        import jarvis_cloud_check as CC                         # noqa: PLC0415
        return bool(CC.leave_out(question)["asked"] or CC.find_private(question))
    except Exception:                                           # noqa: BLE001
        return True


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
                        "needs_card": (not paid.get("session")) or _has_private(q),
                        "leaves": "the words of this one question"})
            return out
        out["why"] = paid.get("why", "")
    svc = next_free_service(now, key_saved)
    if svc is None:
        whys = [r["why"] for r in free_services(now, key_saved)]
        out["why"] = "no free cloud service is ready (" + "; ".join(whys) + ")"
        return out
    # Only an earlier tap in this Live session skips the tap (2026-12-27: the
    # old "no tap" choice is gone, and an old value of it asks).
    needs = (not (s.get("approval") == "once_per_session" and session_yes(session, now))
             or _has_private(q))
    out.update({"route": "free", "service": svc, "needs_card": needs,
                "leaves": "the words of this one question"})
    return out


#: The cloud-settings-by-kind module (jarvis_cloud_kinds). Nothing hands it in
#: yet, so the paid hard-question route stays off (PAID_NOT_WIRED says so).
PAID_KINDS = None


def _paid_rule(question: str, session) -> dict:
    """The hard-question route of `jarvis_cloud_kinds` (PR #2199), or why not."""
    # HANDED IN (`PAID_KINDS`), never imported: connecting the paid route means
    # spending the owner's money and needs its own change to the router.
    CK = PAID_KINDS
    if CK is None:
        return {"ok": False, "why": "the paid hard-question route is not connected "
                                    "to Live yet"}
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
#   The Live turn (2026-12-19): which lane answers a Live question
# ---------------------------------------------------------------------------
#
# THE SEAM. `jarvis_private_chat.is_private(body)` is read at the very top of
# every /api/chat turn, before the router picks a lane, in the thread that
# serves that one request; it hands the body to `note_turn()` here, which
# remembers for this thread whether the turn is a spoken Live one and which
# conversation it belongs to. `jarvis_presets.cloud_lanes()` then offers
# `LIVE_LANE` (and only it) during a Live turn whose brain is not "local", and
# `jarvis_router.choose()` asks `route()` at its own gate - AFTER Lockdown,
# taint, pictures, files, the screen, private words, secrets and questions
# about this PC itself have all had their chance to keep the turn here. No
# HUD patch is needed, and a typed (non-Live) turn is exactly what it was.

_LIVE_TURN: "contextvars.ContextVar[tuple]" = contextvars.ContextVar(
    "jarvis_live_cloud_turn", default=(False, ""))
#: Set by `route()` when the router keeps a Live question on this PC so that
#: "the cloud asks, this PC runs" can answer it (gate "live_cloud_tools");
#: read by jarvis_agent through jarvis_live_cloud_tools.for_turn().
_CLOUD_TOOLS: "contextvars.ContextVar[bool]" = contextvars.ContextVar(
    "jarvis_live_cloud_tools_turn", default=False)


def cloud_tools_turn() -> bool:
    """Does "the cloud asks, this PC runs" answer the turn being served now?"""
    try:
        return bool(_CLOUD_TOOLS.get())
    except Exception:                                           # noqa: BLE001
        return False


def note_turn(body) -> None:
    """Remember, for this request's thread, whether it is a spoken Live turn:
    the newest user message carries `"live": true` (both apps and the phone
    stream mark it so). Only a real chat body (one with `messages`) moves it."""
    if not isinstance(body, dict) or "messages" not in body:
        return
    live = False
    msgs = body.get("messages")
    if isinstance(msgs, list):
        for m in reversed(msgs):
            if isinstance(m, dict) and m.get("role") == "user":
                live = m.get("live") is True
                break
    session = str(body.get("conversation_id") or "")[:200] if live else ""
    try:
        _LIVE_TURN.set((live, session))
        _CLOUD_TOOLS.set(False)
    except Exception:                                           # noqa: BLE001
        pass


def in_live_turn() -> bool:
    try:
        return bool(_LIVE_TURN.get()[0])
    except Exception:                                           # noqa: BLE001
        return False


def turn_session() -> str:
    try:
        return str(_LIVE_TURN.get()[1])
    except Exception:                                           # noqa: BLE001
        return ""


def live_lane_offered() -> bool:
    """Is `LIVE_LANE` the cloud lane for the turn being served right now?"""
    if not in_live_turn():
        return False
    try:
        return setting("brain") != "local"
    except Exception:                                           # noqa: BLE001
        return False


#: A Live question that needs one of Atlas's own tools: the PC's apps, files,
#: mail, calendar, reminders, timers, its settings, the phone, the screen, or
#: the web right now. The cloud brain has none of them, so with tools on the PC
#: such a question is answered here. Deliberately broad: a miss only means the
#: PC answers a question the cloud could have, the safe direction.
_PC_TOOL_WORDS = re.compile(
    r"\b(?:open|launch|start|close|quit|play|pause|skip|mute|unmute|volume|"
    r"remind|reminder|timer|alarm|schedule|calendar|meeting|appointment|"
    r"email|e-mail|inbox|mail|message|text|call|send|reply|"
    r"file|files|folder|document|download|note|notes|vault|"
    r"screen|window|click|type|tab|browser|"
    r"setting|settings|turn on|turn off|switch on|switch off|"
    r"phone|battery|wifi|wi-fi|bluetooth|"
    r"remember|forget|my memory|"
    r"weather|forecast|news|search|look up|latest|today|tonight|tomorrow|right now|"
    r"price|stock|score)\b", re.I)


def needs_pc_tools(question) -> str:
    """Why this Live question needs Atlas's own tools, or "" when it does not."""
    m = _PC_TOOL_WORDS.search(str(question or ""))
    if not m:
        return ""
    return (f"it needs one of Atlas's tools on this PC (\"{m.group(0).lower()}\"), "
            "and tools stay on this PC")


def live_lane_service(now: Optional[float] = None, key_saved=None) -> tuple:
    """(service id, model) for `LIVE_LANE`: the next ready free service, or
    ("", "") when none is - never the owner's paid provider."""
    svc = next_free_service(now, key_saved)
    if not svc:
        return "", ""
    return str(svc["pid"]), str(svc["model"])


def _log_free(name: str) -> None:
    """One line in the cloud log for a free Live question (jarvis_cloud_log)."""
    try:
        import jarvis_cloud_log as CL
        CL.record("sent", "Atlas Live", name, 0)
    except Exception:                                           # noqa: BLE001
        pass


def route(query, *, owner_said_yes: bool = False, local_failed: bool = False,
          now: Optional[float] = None, key_saved=None) -> dict:
    """`jarvis_router.choose()`'s Live gate: {"go", "offer", "gate", "why"}.

    `go` sends the question's words to `LIVE_LANE`; `offer` keeps it here and
    asks for the per-question yes (the apps' "Try the cloud model" tap, which
    comes back as `owner_said_yes`). Never raises; anything unexpected keeps
    the question on this PC."""
    out = {"go": False, "offer": False, "gate": "live_local", "why": ""}
    try:
        tools_why = needs_pc_tools(query)
        cloud_asks = bool(tools_why) and setting("tools") == "cloud_asks"
        if tools_why and not cloud_asks:
            out.update(gate="live_tools", why=f"this Live question stays here: {tools_why}")
            return out
        session = turn_session()
        plan = plan_turn(query, session=session, local_failed=local_failed,
                         now=now, key_saved=key_saved)
        if plan.get("route") != "free":
            out["why"] = plan.get("why") or "the cloud brain is off for Live"
            if tools_why:
                out.update(gate="live_tools",
                           why=f"this Live question stays here: {tools_why}")
            return out
        name = (plan.get("service") or {}).get("name") or "a free cloud service"
        # The tool rounds go through the egress gate, which needs Cloud help
        # on: without it a tap would send nothing, so none is offered.
        if cloud_asks and not standing_cloud_on():
            out.update(gate="live_tools",
                       why=(f"this Live question stays here: {tools_why.split(', and')[0]}. "
                            + NEEDS_SWITCH))
            return out
        if cloud_asks:
            if plan.get("needs_card") and not owner_said_yes:
                out.update(offer=True, gate="offer",
                           why=(f"{name} could answer this Live question with Atlas's "
                                "tools running on this PC, but only when you say yes "
                                "for it"))
                return out
            if owner_said_yes and setting("approval") == "once_per_session" and session:
                grant_session(session, now)
            _CLOUD_TOOLS.set(True)
            _log_free(name)
            out.update(gate="live_cloud_tools",
                       why=(f"Live's free cloud brain ({name}) asks for the tools and "
                            "this PC runs them; only the question's words and the "
                            "results your setting allows leave this PC"))
            return out
        if plan.get("needs_card") and not owner_said_yes:
            out.update(offer=True, gate="offer",
                       why=(f"{name} could answer this Live question, but only its "
                            "words go, and only when you say yes for it"))
            return out
        if owner_said_yes and setting("approval") == "once_per_session" and session:
            grant_session(session, now)
        _log_free(name)
        out.update(go=True, gate="escalate",
                   why=(f"Live's free cloud brain ({name}) answers this; only the "
                        "words of this one question leave this PC"))
        return out
    except Exception:                                           # noqa: BLE001
        out["why"] = "this PC could not check the Live cloud settings"
        return out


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
                     for name in SETTINGS if name != "approval"],
        "free_services": [dict(r) for r in free_services(now, key_saved)],
        "gemini_voice": gemini_voice_status(),
        "speak_up": speak_up_status(),
        "wired": False,
        "wired_words": " ".join([WIRED_WORDS] + [
            words for _about, words in missing(rows, now=now, key_saved=key_saved)]),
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
