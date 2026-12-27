"""jarvis_cloud_kinds.py - a cloud setting for each KIND of help, and "yes for
this session".

NEW MODULE, shipped whole (2026-12-19). The owner's picks from the doc
"Atlas cloud escalation: options by kind and frequency":

  1A  "One setting per kind": a hard question, a second try after a failed
      local answer, a code review, debugging, planning a change, research and
      long writing each get their own level, instead of one switch for all.
  2A  "A card with once, this session, or deny": for hard questions and second
      tries, the cloud offer may be answered "yes for this session", so the
      next questions of that kind in the same conversation go without another
      tap, for at most two hours. No answer is a no.

  CODE  (the owner's answer to question 3, 2026-12-19: "options one, two and
      four", as settings he can switch). Code review, debugging and planning
      carry code, and code never goes to DeepSeek. Each code kind has:
        route   "openrouter_zdr" - OpenRouter, every request asking for zero
                data retention (`provider.zdr`, added in jarvis_chatbot_api);
                or "openai_direct" - OpenAI's own API, which its docs say is
                not used for training and is kept up to 30 days for abuse
                checks (developers.openai.com, "your data", read 2026-12-19);
                or "anthropic_direct" - Claude's own API (2026-12-26, the
                owner's "Yes, as an option"), which Anthropic's privacy pages
                say is not used for training and is deleted within 30 days
                (privacy.claude.com, read 2026-12-26). Off until he saves his
                own key, like every route.
        amount  "slice" - only the failing test and the functions it touches;
                or "full" - the whole change, redacted. Read by the code
                senders (the cloud review card), not by chat, where only the
                newest question ever goes.
      A code kind reaches the cloud only while the service chosen in the
      Presets menu IS its route's service; otherwise it stays on this PC and
      the reason says which service to choose. Chat sends to one chosen
      service, so this check is what keeps code off DeepSeek without a second
      sender.

THE ONE MAIN CHOICE (2026-12-27, the design the owner approved on 2026-12-22,
docs/CLOUD-SETTINGS-DESIGN.md). "Cloud help" is one of:
  off            nothing is sent to a cloud AI, by anything: chat, Live,
                 chatbots, quiz grading and cloud reviews included.
  each_time      (the starting choice) Atlas may suggest the cloud; nothing
                 goes until the owner sees the exact words and taps.
  once_per_chat  the first tap in a chat also covers later questions of the
                 same ROW in that chat, for two hours, without showing words.
It replaces the old "escalate to the cloud" switch, which `escalate_on()` now
reads from here (on = not "off"). Under it, THREE ROWS replace the seven kinds
as what the owner sees: questions and second tries; code; research and long
writing - plus where code goes. The kinds stay as the router's own names.
  cloud-help.json {"mode": "..."}   Missing: "each_time" if a cloud service was
                 already chosen (or the old switch was on, or Live had its free
                 cloud brain), else "off" - never more open than before.
                 Unreadable or corrupt: "off".
  Turning it DOWN is instant from anywhere; UP raises ONE change_own_config
  card and writes nothing before the yes.

WHAT THIS MODULE DECIDES, AND WHAT IT CANNOT
It can only make the cloud LESS reachable than `jarvis_router.choose()`
already made it, or turn the owner's own recorded yes into the per-question
yes. `choose()` calls `rule()` AFTER every privacy gate (Lockdown, taint,
picture, file, screen, private words, secrets, own repository) and after the
complexity gate, so nothing here can lift one of those. A level of "never"
removes the offer entirely; "ask_me" stops the standing switches (Presets and
full GitHub mode) from sending this kind without the owner's own ask; "offer"
is today's behaviour.

THE LEVELS, least to most open:
  never    this kind always stays on this PC, even when asked in the message
  ask_me   only when the owner asks: the "Try the cloud model" button or "ask
           the cloud" in the message. The standing switches do not count.
  offer    today's rule: offered when it looks hard or the local answer failed,
           and sent with the owner's yes or a standing switch.

THE FILES, in the settings folder (`jarvis_presets._config_dir()`):
  cloud-kinds.json           {"kinds": {"<kind>": {"level": "<level>"}}},
                             and for a code kind also "route" and "amount"
                             Missing: the defaults below. Unreadable or
                             corrupt: every kind reads "ask_me" (fail closed,
                             but the owner's own ask still works). A kind
                             missing from a readable file reads its default.
                             Each kind is an object, so a budget can be added
                             to it later without a new file.
  cloud-session-grants.json  the "yes for this session" grants: a hash of the
                             conversation id, the kind and when it ends. Never
                             a word of any message.

  GET  /api/cloud/kinds also carries "help": the main choice, the three rows,
                             where code goes, the service and this month's money
  POST /api/cloud/kinds      {"kind": "cloud_help", "level": "<mode>"} sets the
                             main choice; {"kind": "<row>", "level"?, "route"?}
                             sets one row; a single kind sets its whole row

CHANGING A LEVEL. Tighter (toward never) is instant. Looser raises ONE
`change_own_config` card and writes nothing before the yes - the same rule
`jarvis_presets.cloud_escalate` keeps. Routes (installed by
`jarvis_presets.install`, the same way `jarvis_reversible_ui` is):

  GET  /api/cloud/kinds          every kind, its level (and a code kind's
                                 route and amount), the choices, the file
  POST /api/cloud/kinds          {"kind": "...", "level"?, "route"?, "amount"?}
  POST /api/cloud/session-yes    {"conversation_id": "...", "kind": "..."}
  POST /api/cloud/session-end    {"conversation_id": "..."}

A SESSION GRANT has the same trust as the per-question "Try the cloud model"
yes: the same origin and token checks, from the owner's own app. It is narrower
than a click in one way - only for a kind at level "offer" that is in
SESSION_KINDS - and wider in one: it lasts SESSION_MINUTES. It is kept on this
PC, ends by itself, ends at once on session-end, and never lifts a gate.

Standard library only. No I/O at import. Never raises into a chat turn.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import unicodedata
import time
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
#   The kinds and the levels
# ---------------------------------------------------------------------------

#: The kinds, in the order the apps list them.
KINDS = ("question", "second_try", "code_review", "debugging", "planning",
         "research", "writing")

#: The plain name each app shows.
LABELS = {
    "question": "Hard questions",
    "second_try": "Second try after a failed answer",
    "code_review": "Code review",
    "debugging": "Debugging",
    "planning": "Planning a code change",
    "research": "Research",
    "writing": "Long writing",
}

LEVELS = ("never", "ask_me", "offer")

LEVEL_WORDS = {
    "never": "Never",
    "ask_me": "Only when I ask",
    "offer": "Offer with a card",
}

#: The doc's suggested defaults, which the owner's pick 1A took. Research and
#: long writing are tighter than before this module: the standing switch no
#: longer sends them without the owner's ask.
DEFAULT_LEVEL = {
    "question": "offer",
    "second_try": "offer",
    "code_review": "offer",
    "debugging": "offer",
    "planning": "offer",
    "research": "ask_me",
    "writing": "ask_me",
}

#: What a level reads as when the file cannot be read: tighter than any
#: default, but the owner's own ask still reaches the cloud.
UNREADABLE_LEVEL = "ask_me"

#: The kinds whose offer may be answered "yes for this session" (pick 2A).
SESSION_KINDS = frozenset({"question", "second_try"})

#: The kinds that carry code (question 3): never DeepSeek, one of ROUTES.
CODE_KINDS = frozenset({"code_review", "debugging", "planning"})

#: route id -> (the service id in jarvis_chatbot_api.PRESETS, plain words).
ROUTES = {
    "openrouter_zdr": ("openrouter_api", "OpenRouter, keeping nothing (zero data retention)"),
    "openai_direct": ("openai_api", "OpenAI's own API (no training; kept up to 30 days for abuse checks)"),
    "anthropic_direct": ("anthropic_api", "Claude's own API (no training; deleted within 30 days)"),
}
DEFAULT_ROUTE = "openrouter_zdr"

AMOUNTS = {
    "slice": "Only the failing test and the functions it touches",
    "full": "The whole change, redacted",
}
DEFAULT_AMOUNT = "slice"

SESSION_MINUTES = 120

#: The main choice, least to most open, and the words each app shows.
MODES = ("off", "each_time", "once_per_chat")
MODE_WORDS = {"off": "Off", "each_time": "Ask every time",
              "once_per_chat": "Ask once per chat"}
MODE_DETAIL = {
    "off": "Nothing is sent to a cloud AI, by anything.",
    "each_time": ("Atlas may suggest the cloud. Nothing goes until you see the "
                  "exact words and tap."),
    "once_per_chat": ("You see the words and tap for the first one. Later questions "
                      "of that kind in the same chat go without showing you the "
                      "words first, for up to 2 hours."),
}
HELP_FILE = "cloud-help.json"
HELP_KIND = "cloud_help"
_OLD_SWITCH_FILE = "escalate-cloud.json"
_OLD_LIVE_FILE = "live-cloud.json"

#: The rows the owner sees: (id, label, the kinds in it).
ROWS = (("questions", "Questions (and second tries)", ("question", "second_try")),
        ("code", "Code (review, debugging, planning)",
         ("code_review", "debugging", "planning")),
        ("writing", "Research and long writing", ("research", "writing")))
ROW_IDS = tuple(r[0] for r in ROWS)
ROW_LEVEL_WORDS = {"offer": "Suggest it", "ask_me": "Only when I ask", "never": "Never"}
MAX_GRANTS = 64

KINDS_FILE = "cloud-kinds.json"
GRANTS_FILE = "cloud-session-grants.json"

KINDS_PATH = "/api/cloud/kinds"
SESSION_YES_PATH = "/api/cloud/session-yes"
SESSION_END_PATH = "/api/cloud/session-end"
NEVER_PATH = "/api/cloud/never-send"
CHECK_PATH = "/api/cloud/check"

#: The owner's never-send list (2026-12-27): words and names that never go to a
#: cloud AI. Adding one is at once; taking one off is one card.
NEVER_FILE = "never-send.json"
MAX_NEVER = 200
MAX_NEVER_CHARS = 80
#: What `never_hit` answers when the list cannot be read: nothing may go.
NEVER_UNREADABLE = "(the list cannot be read)"

CARD_ACTION = "change_own_config"

_LOCK = threading.RLock()


def _rank(level: str) -> int:
    return LEVELS.index(level) if level in LEVELS else 0


# ---------------------------------------------------------------------------
#   Which kind a turn is (fixed rules, never a model's guess)
# ---------------------------------------------------------------------------

_REVIEW = re.compile(
    r"\breview\b.*\b(?:diff|code|change|changes|patch|pr|pull\s+request|commit|function)\b"
    r"|\b(?:diff|code|change|changes|patch|pr|pull\s+request|commit)\b.*\breview\b"
    r"|\bcode\s+review\b", re.I | re.S)
_DEBUG = re.compile(
    r"\b(?:traceback|stack\s*trace|exception|error|errors|crash(?:es|ed)?|"
    r"fail(?:s|ing|ed)?|broken|bug|bugs|debug|doesn'?t\s+work|not\s+working)\b", re.I)
_PLAN = re.compile(
    r"\b(?:plan|design|architect(?:ure)?|refactor|restructure|structure|"
    r"across\s+(?:the\s+)?files|multi-?file|migrat(?:e|ion))\b", re.I)
_RESEARCH = re.compile(
    r"\b(?:research|look\s+up|find\s+out|latest|news|sources?|cite|citations?|"
    r"studies|study\s+on|what'?s\s+new)\b", re.I)
_WRITING = re.compile(
    r"\b(?:write|draft|rewrite|re-?word|polish|proofread|edit\s+my)\b.*?"
    r"\b(?:letter|email|e-mail|essay|post|blog|story|poem|article|speech|"
    r"cover\s+letter|bio|message|report|summary)\b", re.I | re.S)


def kind_of(query, *, coding: bool = False, answer_failed: bool = False,
            fallback: bool = False) -> str:
    """The kind of help this turn would ask the cloud for.

    `coding` is `jarvis_router.is_coding_turn`'s answer, `answer_failed` that
    the local answer failed its check, `fallback` the router's two-strike
    coding rule. Order: a failed answer is a second try; a coding turn is
    debugging, a review or planning; otherwise writing, research or a hard
    question. A word list, so it can be wrong - which only ever means another
    kind's setting applies, and every privacy gate has already run.
    """
    q = " ".join(str(query or "").split())
    if answer_failed:
        return "second_try"
    if coding or fallback:
        if _REVIEW.search(q):
            return "code_review"
        if fallback or _DEBUG.search(q):
            return "debugging"
        if _PLAN.search(q):
            return "planning"
        return "question"
    if _REVIEW.search(q) and re.search(r"\b(?:code|diff|pr|pull\s+request|patch)\b", q, re.I):
        return "code_review"
    if _WRITING.search(q):
        return "writing"
    if _RESEARCH.search(q):
        return "research"
    return "question"


# ---------------------------------------------------------------------------
#   The files
# ---------------------------------------------------------------------------

def _config_dir() -> Path:
    try:
        import jarvis_presets as P
        return Path(P._config_dir())
    except Exception:                                       # noqa: BLE001
        env = os.environ.get("OPENJARVIS_CONFIG_DIR")
        return Path(os.path.expanduser(env)) if env else (
            Path(os.path.expanduser("~")) / ".openjarvis")


def _kinds_path() -> Path:
    return _config_dir() / KINDS_FILE


def _grants_path() -> Path:
    return _config_dir() / GRANTS_FILE


def _write_json(path: Path, doc) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
        return True
    except Exception:                                       # noqa: BLE001
        return False


def read_settings() -> tuple:
    """({kind: {"level", "route", "amount"}}, readable, why). Never raises.

    Missing file: the defaults, readable. Unreadable, not an object, or a
    `kinds` that is not an object: every kind UNREADABLE_LEVEL, not readable.
    A level, route or amount this module does not know reads as the tighter
    choice: UNREADABLE_LEVEL, DEFAULT_ROUTE, "slice"."""
    def row(level):
        return {"level": level, "route": DEFAULT_ROUTE, "amount": DEFAULT_AMOUNT}
    path = _kinds_path()
    if not path.exists():
        return {k: row(DEFAULT_LEVEL[k]) for k in KINDS}, True, ""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except Exception:                                       # noqa: BLE001
        doc = None
    kinds = doc.get("kinds") if isinstance(doc, dict) else None
    if not isinstance(kinds, dict):
        return ({k: row(UNREADABLE_LEVEL) for k in KINDS}, False,
                f"{KINDS_FILE} cannot be read, so every kind is set to "
                f"\"{LEVEL_WORDS[UNREADABLE_LEVEL]}\" until it is saved again")
    out = {}
    for k in KINDS:
        got = kinds.get(k)
        if got is None:
            out[k] = row(DEFAULT_LEVEL[k])
            continue
        got = got if isinstance(got, dict) else {}
        level = got.get("level")
        r = row(level if level in LEVELS else UNREADABLE_LEVEL)
        if got.get("route") in ROUTES:
            r["route"] = got["route"]
        if got.get("amount") in AMOUNTS:
            r["amount"] = got["amount"]
        out[k] = r
    return out, True, ""


def row_of(kind: str) -> str:
    for rid, _label, kinds in ROWS:
        if kind == rid or kind in kinds:
            return rid
    return ""


def _row_kinds(row: str) -> tuple:
    for rid, _label, kinds in ROWS:
        if rid == row:
            return kinds
    return ()


def _row_level(rows: dict, row: str) -> str:
    """A row reads as the STRICTEST of its kinds (the design's migration rule)."""
    return min((rows[k]["level"] for k in _row_kinds(row)), key=_rank,
               default=UNREADABLE_LEVEL)


# ---------------------------------------------------------------------------
#   The main choice
# ---------------------------------------------------------------------------

def _help_path() -> Path:
    return _config_dir() / HELP_FILE


def _legacy_mode() -> str:
    """Before any choice is saved: a chosen service (or the old switch) means
    "ask every time", else "off"."""
    if chosen_service():
        return "each_time"
    try:
        # Atlas Live's own free cloud brain, chosen before this setting existed.
        live = json.loads((_config_dir() / _OLD_LIVE_FILE).read_text(encoding="utf-8"))
        if isinstance(live, dict) and live.get("brain") in ("free", "free_plus_paid"):
            return "each_time"
    except Exception:                                       # noqa: BLE001
        pass
    try:
        doc = json.loads((_config_dir() / _OLD_SWITCH_FILE).read_text(encoding="utf-8"))
    except Exception:                                       # noqa: BLE001
        return "off"
    return "each_time" if isinstance(doc, dict) and doc.get("on") is True else "off"


def mode_read() -> tuple:
    """(mode, readable, why). Never raises; anything unreadable is "off"."""
    try:
        path = _help_path()
        if not path.exists():
            return _legacy_mode(), True, ""
        doc = json.loads(path.read_text(encoding="utf-8"))
        got = doc.get("mode") if isinstance(doc, dict) else None
        if got in MODES:
            return got, True, ""
    except Exception:                                       # noqa: BLE001
        pass
    return "off", False, (f"{HELP_FILE} cannot be read, so cloud help is Off until "
                          "a choice is saved again")


def mode() -> str:
    return mode_read()[0]


OFF_WORDS = ("Cloud help is Off on this PC, so nothing is sent to a cloud AI. You can "
             "change it under Cloud help.")


def blocked_words() -> str:
    """OFF_WORDS when the owner saved "Off" (or the choice cannot be read),
    else "". Asked BEFORE a card, so no card is raised for something that could
    not be sent; the outgoing gate refuses anyway."""
    return OFF_WORDS if saved_off() else ""


def saved_off() -> bool:
    """"Off" that the owner saved (or a saved choice that cannot be read)."""
    try:
        return _help_path().exists() and mode() == "off"
    except Exception:                                       # noqa: BLE001
        return True


def _mode_card_words(now: str, want: str) -> str:
    words = (f"Cloud help: \"{MODE_WORDS[now]}\" becomes \"{MODE_WORDS[want]}\". "
             f"{MODE_DETAIL[want]}")
    service = chosen_service()
    if service:
        try:
            import jarvis_chatbot_api as API
            words += f" Service: {API.PRESETS[service].company}."
        except Exception:                                   # noqa: BLE001
            pass
    if now == "off":
        words += (" Chatbot conversations, quiz grading and cloud reviews may run "
                  "again, each with its own card.")
    return (words + " Private questions, files, pictures and screen text stay on "
            "this PC, and your monthly money limit still applies.")


def set_mode(want, *, gate_check=None) -> tuple:
    """Change the main choice. Down is at once; up raises ONE card first."""
    if want not in MODES:
        return 400, {"ok": False, "error": "unknown choice; expected one of "
                                           + ", ".join(MODES)}
    with _LOCK:
        now, readable, _why = mode_read()
        if now == want and readable:
            return 200, {"ok": True, "changed": False, "card": False,
                         "message": f"Cloud help is already \"{MODE_WORDS[want]}\".",
                         "state": state()}
        looser = MODES.index(want) > MODES.index(now)
        if looser:
            verdict = (gate_check or _gate)(
                CARD_ACTION, {"text": _mode_card_words(now, want),
                              "costs_money": "cloud", "pid": chosen_service()},
                "change cloud help")
            if not getattr(verdict, "allowed", False):
                return 200, {"ok": False, "changed": False, "card": True,
                             "outcome": str(getattr(verdict, "outcome", "refused")),
                             "message": "Not changed.", "state": state()}
        if not _write_json(_help_path(), {"mode": want, "since": time.time()}):
            return 503, {"ok": False, "changed": False, "card": looser,
                         "error": "the setting could not be saved on this PC"}
        end_all_sessions()
    message = f"Cloud help is now \"{MODE_WORDS[want]}\"."
    if want != "off" and not chosen_service():
        message += " No cloud service is chosen yet: pick one in the Presets menu."
    return 200, {"ok": True, "changed": True, "card": looser, "message": message,
                 "state": state()}


def end_all_sessions() -> None:
    """Every "yes for this session" ends: a changed setting, or a restart."""
    try:
        _grants_path().unlink()
    except OSError:
        pass
    try:
        import jarvis_live_cloud
        jarvis_live_cloud.end_all_sessions()
    except Exception:                                       # noqa: BLE001
        pass


def note_tap(conversation, kind) -> None:
    """The owner tapped "Send it" for this kind in this conversation. Under
    "Ask once per chat" that covers the kind's whole row there. Never raises."""
    try:
        if mode() != "once_per_chat" or not _conv_key(conversation):
            return
        row = row_of(str(kind or ""))
        for k in _row_kinds(row):
            if level_for(k) == "offer":
                grant_session(conversation, k)
    except Exception:                                       # noqa: BLE001
        pass


def moved_note() -> str:
    """The design's "you are told once, in plain words, what moved where":
    said while an older PC's cloud settings are there and no choice has been
    saved in the new place yet. "" otherwise."""
    try:
        if _help_path().exists():
            return ""
        old = [_config_dir() / name for name in (_OLD_SWITCH_FILE, _OLD_LIVE_FILE,
                                                 KINDS_FILE)]
        if not (chosen_service() or any(p.exists() for p in old)):
            return ""
        return ("Your cloud settings are now this one choice. The old escalate switch, "
                "GitHub mode's cloud part and the list by kind moved here. Nothing was "
                "made more open: you are on \"" + MODE_WORDS[mode()] + "\".")
    except Exception:                                       # noqa: BLE001
        return ""


def help_state() -> dict:
    """What both apps draw: the main choice, the three rows, where code goes,
    the service and this month's money. Never raises."""
    current, readable, why = mode_read()
    rows, _r, rows_why = read_settings()
    service = chosen_service()
    out = {
        "mode": current,
        "modes": [{"id": m, "words": MODE_WORDS[m], "detail": MODE_DETAIL[m]}
                  for m in MODES],
        "rows": [{"id": rid, "label": label, "level": _row_level(rows, rid),
                  "level_words": ROW_LEVEL_WORDS[_row_level(rows, rid)],
                  "choices": [{"id": lv, "words": ROW_LEVEL_WORDS[lv]}
                              for lv in ("offer", "ask_me", "never")]}
                 for rid, label, _k in ROWS],
        "code_route": rows["code_review"]["route"],
        "routes": [{"id": rid, "words": v[1]} for rid, v in ROUTES.items()],
        "readable": readable,
        "why": why or rows_why,
        "moved": moved_note(),
        "service": service,
        "service_name": "",
        "money": "",
        "lockdown": False,
    }
    try:
        import jarvis_cloud_offers as OF
        out["offers"] = OF.state()
    except Exception:                                       # noqa: BLE001
        pass
    try:
        import jarvis_cloud_log as CL
        out["log"] = CL.state()
    except Exception:                                       # noqa: BLE001
        pass
    try:
        import jarvis_cloud_extra as CX
        out["extra"] = CX.state()
    except Exception:                                       # noqa: BLE001
        pass
    try:
        import jarvis_chatbot_api as API
        if service in API.PRESETS:
            out["service_name"] = API.PRESETS[service].company
    except Exception:                                       # noqa: BLE001
        pass
    try:
        import jarvis_cloud_settings as CS
        out["money"] = CS.money_line()
    except Exception:                                       # noqa: BLE001
        pass
    try:
        import jarvis_asks_first as AF
        out["lockdown"] = bool(AF.lockdown_on())
    except Exception:                                       # noqa: BLE001
        pass
    return out


def set_row(row, *, level=None, route=None, gate_check=None) -> tuple:
    """One row's level, and (for code) where code goes: at most ONE card."""
    if row not in ROW_IDS:
        return 400, {"ok": False, "error": "unknown row; expected one of "
                                           + ", ".join(ROW_IDS)}
    if level is None and route is None:
        return 400, {"ok": False, "error": "nothing to change: send level or route"}
    if level is not None and level not in LEVELS:
        return 400, {"ok": False, "error": "unknown level; expected one of "
                                           + ", ".join(LEVELS)}
    if route is not None and (row != "code" or route not in ROUTES):
        return 400, {"ok": False, "error": "route is only for code, one of "
                                           + ", ".join(ROUTES)}
    kinds = _row_kinds(row)
    label = next(lb for rid, lb, _k in ROWS if rid == row)
    with _LOCK:
        rows, readable, _why = read_settings()
        now_level = _row_level(rows, row)
        changes = []
        if level is not None and _rank(level) > _rank(now_level):
            changes.append(f"\"{ROW_LEVEL_WORDS[now_level]}\" becomes "
                           f"\"{ROW_LEVEL_WORDS[level]}\"")
        if route is not None and any(rows[k]["route"] != route for k in kinds):
            changes.append(f"code goes to {ROUTES[route][1]}")
        looser = bool(changes)
        if looser:
            words = (f"Cloud help for {label.lower()}: " + "; ".join(changes)
                     + ". Private questions, files, pictures and screen text stay "
                     "on this PC.")
            verdict = (gate_check or _gate)(
                CARD_ACTION, {"text": words, "costs_money": "cloud",
                              "pid": chosen_service()},
                f"change cloud help for {label.lower()}")
            if not getattr(verdict, "allowed", False):
                return 200, {"ok": False, "changed": False, "card": True,
                             "outcome": str(getattr(verdict, "outcome", "refused")),
                             "message": "Not changed.", "state": state()}
            rows, readable, _why = read_settings()
        if not readable:
            rows = _tighten_unreadable(rows)
        for k in kinds:
            if level is not None:
                rows[k]["level"] = level
            if route is not None:
                rows[k]["route"] = route
        if not _save_rows(rows):
            return 503, {"ok": False, "changed": False, "card": looser,
                         "error": "the setting could not be saved on this PC"}
        end_all_sessions()
    return 200, {"ok": True, "changed": True, "card": looser,
                 "message": f"{label} saved.", "state": state()}


def _tighten_unreadable(rows: dict) -> dict:
    """The owner is saving a choice now: every kind keeps the tighter of its
    default and what it read."""
    return {k: {**rows[k], "level": (DEFAULT_LEVEL[k]
                                     if _rank(DEFAULT_LEVEL[k]) <= _rank(rows[k]["level"])
                                     else rows[k]["level"])} for k in KINDS}


def _save_rows(rows: dict) -> bool:
    doc = {"kinds": {k: ({"level": rows[k]["level"], "route": rows[k]["route"],
                          "amount": rows[k]["amount"]} if k in CODE_KINDS
                         else {"level": rows[k]["level"]}) for k in KINDS}}
    return _write_json(_kinds_path(), doc)


def read_levels() -> tuple:
    """({kind: level}, readable, why) - read_settings, levels only."""
    rows, readable, why = read_settings()
    return {k: rows[k]["level"] for k in KINDS}, readable, why


def level_for(kind: str) -> str:
    """The level of the kind's ROW: the strictest of the kinds in it."""
    row = row_of(kind)
    if not row:
        return UNREADABLE_LEVEL
    return _row_level(read_settings()[0], row)

def code_route(kind: str) -> dict:
    """For a code kind: {"route", "service", "words", "amount", "amount_words"}.
    {} for any other kind. The code senders read this; never raises."""
    if kind not in CODE_KINDS:
        return {}
    try:
        row = read_settings()[0][kind]
    except Exception:                                       # noqa: BLE001
        row = {"route": DEFAULT_ROUTE, "amount": DEFAULT_AMOUNT}
    service, words = ROUTES[row["route"]]
    return {"route": row["route"], "service": service, "words": words,
            "amount": row["amount"], "amount_words": AMOUNTS[row["amount"]]}


def route_problem(kind: str) -> str:
    """"" when this kind may use the chosen service; else why not, in words."""
    route = code_route(kind)
    if not route:
        return ""
    if chosen_service() == route["service"]:
        return ""
    return (f"{LABELS[kind]} carries your code, and code goes only to "
            f"{route['words'].split(' (')[0]}, which is not the cloud service chosen "
            "on this PC, so it stays on this machine. Choosing that service in the "
            "Presets menu, or another code route, would allow it")


def chosen_service() -> str:
    try:
        import jarvis_presets as P
        return str(P.cloud_chosen() or "")
    except Exception:                                       # noqa: BLE001
        return ""


# ---------------------------------------------------------------------------
#   The never-send list
# ---------------------------------------------------------------------------

def _never_path() -> Path:
    return _config_dir() / NEVER_FILE


def never_words() -> tuple:
    """(words, readable). A missing file is an empty list. Anything else wrong
    is unreadable, and then nothing may be sent (fail closed)."""
    path = _never_path()
    try:
        if not path.exists():
            return [], True
        doc = json.loads(path.read_text(encoding="utf-8"))
        words = doc["words"]
        if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
            return [], False
    except Exception:                                       # noqa: BLE001
        return [], False
    return [w for w in words if w.strip()], True


def _fold(text) -> str:
    t = unicodedata.normalize("NFKD", str(text or "")).casefold()
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).split())


def has_word(text, word) -> bool:
    """Is `word` in `text` as whole words? Accents, capitals and spacing do
    not matter; "Sam" is not found inside "same"."""
    w = _fold(word)
    if not w:
        return False
    return re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", _fold(text)) is not None


def never_hit(text) -> str:
    """"" when nothing on the never-send list is in `text`, else the word (or
    NEVER_UNREADABLE when the list cannot be read)."""
    words, readable = never_words()
    if not readable:
        return NEVER_UNREADABLE
    for w in words:
        if has_word(text, w):
            return w
    return ""


def never_reason(hit: str) -> str:
    if hit == NEVER_UNREADABLE:
        return ("your never-send list cannot be read, so nothing is sent to a cloud "
                "AI until it can")
    return f"it has a word from your never-send list (\"{hit}\")"


def never_state() -> dict:
    words, readable = never_words()
    return {"ok": True, "words": words, "readable": readable, "max": MAX_NEVER}


def _clean_never(raw) -> list:
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list) or not all(isinstance(w, str) for w in raw):
        raise ValueError("send the words as a list of text")
    out = []
    for w in raw:
        w = " ".join(w.split()).strip(" \"'.,;:")
        if not w:
            continue
        if len(w) > MAX_NEVER_CHARS:
            raise ValueError(f"each entry can be up to {MAX_NEVER_CHARS} characters")
        out.append(w)
    if not out:
        raise ValueError("there was nothing to add")
    return out


def never_add(raw) -> tuple:
    """Add words: more stays on the PC, so it happens at once."""
    try:
        new = _clean_never(raw)
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}
    with _LOCK:
        words, readable = never_words()
        if not readable:
            return 503, {"ok": False, "error": "your never-send list cannot be read, so it "
                                               "was not changed (nothing is sent meanwhile)"}
        have = {_fold(w) for w in words}
        added = []
        for w in new:
            if _fold(w) not in have:
                have.add(_fold(w))
                added.append(w)
        if len(words) + len(added) > MAX_NEVER:
            return 400, {"ok": False, "error": f"the list holds up to {MAX_NEVER} entries"}
        if added and not _write_json(_never_path(), {"words": words + added}):
            return 503, {"ok": False, "error": "the list could not be saved on this PC"}
        end_all_sessions()
    return 200, {"ok": True, "changed": bool(added), "card": False, "added": added,
                 "message": "Added to your never-send list." if added
                 else "That is already on your never-send list.",
                 "state": never_state()}


def never_remove(word, *, gate_check=None) -> tuple:
    """Take one word off: more may go, so it is ONE card first."""
    words, readable = never_words()
    if not readable:
        return 503, {"ok": False, "error": "your never-send list cannot be read, so it "
                                           "was not changed"}
    want = _fold(word)
    hit = next((w for w in words if _fold(w) == want), None)
    if hit is None:
        return 404, {"ok": False, "error": "that is not on your never-send list"}
    verdict = (gate_check or _gate)(
        CARD_ACTION,
        {"text": f"Take \"{hit}\" off your never-send list, so it may go to a cloud AI "
                 "(you are still shown the words first)."},
        "take a word off the never-send list")
    if not getattr(verdict, "allowed", False):
        return 200, {"ok": False, "changed": False, "card": True,
                     "outcome": str(getattr(verdict, "outcome", "refused")),
                     "message": "Not changed.", "state": never_state()}
    with _LOCK:
        words, readable = never_words()
        if not readable:
            return 503, {"ok": False, "error": "your never-send list cannot be read"}
        left = [w for w in words if _fold(w) != want]
        if not _write_json(_never_path(), {"words": left}):
            return 503, {"ok": False, "error": "the list could not be saved on this PC"}
        end_all_sessions()
    return 200, {"ok": True, "changed": True, "card": True,
                 "message": "Taken off your never-send list.", "state": never_state()}


def check_words(text) -> dict:
    """What the card shows before a send: what private things are in the words,
    the words with them taken out, and whether they may go at all."""
    import jarvis_cloud_check as CC
    q = str(text or "")
    try:
        out = CC.what_leaves(q)
        names = CC.known_names()
        leave = CC.leave_out(q)
        found = CC.find_private(CC.without_instruction(q, leave) if leave["asked"] else q, names)
        out.update(found=[{"kind": f["kind"], "text": f["text"]} for f in found],
                   says=CC.private_sentence(found),
                   redacted=CC.cleaned(q, leave, names),
                   asked_leave_out=leave["asked"])
        left = CC.still_there(q, leave, names) if leave["asked"] else ""
        if out["can_send"] and left:
            out.update(can_send=False, why=left[0].upper() + left[1:] + ".")
        hit = never_hit(q)
        if hit:
            why = never_reason(hit)
            out.update(can_send=False, never=hit, why=why[0].upper() + why[1:] + ".")
        else:
            out["never"] = ""
    except Exception:                                       # noqa: BLE001
        out = {"words": q, "found": [], "says": "", "redacted": q, "never": "",
               "can_send": False, "asked_leave_out": False,
               "why": "The privacy check could not run, so nothing is sent."}
    out["ok"] = True
    return out


# ---------------------------------------------------------------------------
#   "Yes for this session"
# ---------------------------------------------------------------------------

def _conv_key(conversation) -> str:
    c = str(conversation or "").strip()
    if not c:
        return ""
    return hashlib.sha256(c.encode("utf-8")).hexdigest()[:16]


def _read_grants(now: float) -> list:
    try:
        doc = json.loads(_grants_path().read_text(encoding="utf-8"))
    except Exception:                                       # noqa: BLE001
        return []
    rows = doc.get("grants") if isinstance(doc, dict) else None
    out = []
    for r in rows if isinstance(rows, list) else []:
        try:
            until = float(r.get("until"))
            key, kind = str(r.get("conversation")), str(r.get("kind"))
        except Exception:                                   # noqa: BLE001
            continue
        if until > now and key and kind in SESSION_KINDS:
            out.append({"conversation": key, "kind": kind, "until": until})
    return out


def session_yes(conversation, kind: str, now: Optional[float] = None) -> bool:
    """Has the owner said yes to this kind for this conversation, still in time?

    Only under "Ask once per chat". False for a kind no longer at "offer", for
    an empty conversation id, and for any unreadable file. Never raises."""
    try:
        if kind not in KINDS or mode() != "once_per_chat" or level_for(kind) != "offer":
            return False
        key = _conv_key(conversation)
        if not key:
            return False
        t = time.time() if now is None else float(now)
        return any(g["conversation"] == key and g["kind"] == kind
                   for g in _read_grants(t))
    except Exception:                                       # noqa: BLE001
        return False


def grant_session(conversation, kind, now: Optional[float] = None) -> tuple:
    """Record a yes that covers this kind in this conversation (under "Ask once
    per chat" only). Returns (http status, body)."""
    key = _conv_key(conversation)
    if not key:
        return 400, {"ok": False, "error": "Say which conversation this is for; nothing was changed."}
    if kind not in KINDS:
        return 400, {"ok": False, "error": "unknown kind; nothing was changed"}
    if mode() != "once_per_chat":
        return 409, {"ok": False, "error": (
            "\"Yes for this session\" was replaced by the Cloud help setting "
            "\"Ask once per chat\", which is not chosen")}
    if level_for(kind) != "offer":
        return 409, {"ok": False, "error": (
            f"{LABELS[kind]} is set to \"{LEVEL_WORDS[level_for(kind)]}\", so a "
            "session yes cannot apply")}
    t = time.time() if now is None else float(now)
    until = t + SESSION_MINUTES * 60
    with _LOCK:
        rows = [g for g in _read_grants(t)
                if not (g["conversation"] == key and g["kind"] == kind)]
        rows.append({"conversation": key, "kind": kind, "until": until})
        rows = sorted(rows, key=lambda g: g["until"])[-MAX_GRANTS:]
        if not _write_json(_grants_path(), {"grants": rows}):
            return 503, {"ok": False, "error": "the yes could not be saved on this PC"}
    return 200, {"ok": True, "kind": kind, "until": int(until),
                 "minutes": SESSION_MINUTES,
                 "message": (f"{LABELS[kind]} in this conversation may go to the cloud "
                             f"without asking for the next {SESSION_MINUTES // 60} hours. "
                             "Private questions, files, pictures and screen text still "
                             "stay here.")}


def end_session(conversation, now: Optional[float] = None) -> tuple:
    """End every session yes for this conversation, at once."""
    key = _conv_key(conversation)
    if not key:
        return 400, {"ok": False, "error": "Say which conversation this is for; nothing was changed."}
    t = time.time() if now is None else float(now)
    with _LOCK:
        rows = _read_grants(t)
        kept = [g for g in rows if g["conversation"] != key]
        if len(kept) != len(rows) and not _write_json(_grants_path(), {"grants": kept}):
            return 503, {"ok": False, "error": "the change could not be saved on this PC"}
    return 200, {"ok": True, "ended": len(rows) - len(kept)}


# ---------------------------------------------------------------------------
#   What the router asks
# ---------------------------------------------------------------------------

def rule(query, *, conversation="", coding: bool = False,
         answer_failed: bool = False, fallback: bool = False) -> dict:
    """The kind's say on one turn, for `jarvis_router.choose()`.

    {"kind", "level", "refuse_gate", "refuse_why", "session", "session_ok"}.
    `refuse_gate` non-empty means: answer here, offer nothing. `session` means
    the owner's session yes covers this turn. `session_ok` means the offer may
    show "yes for this session". Never raises: a failure reads UNREADABLE_LEVEL.
    """
    try:
        kind = kind_of(query, coding=coding, answer_failed=answer_failed,
                       fallback=fallback)
    except Exception:                                       # noqa: BLE001
        kind = "question"
    try:
        level = level_for(kind)
    except Exception:                                       # noqa: BLE001
        level = UNREADABLE_LEVEL
    out = {"kind": kind, "level": level, "refuse_gate": "", "refuse_why": "",
           "session": False, "session_ok": False}
    if level == "never":
        out["refuse_gate"] = "kind_never"
        out["refuse_why"] = (f"cloud help for {LABELS[kind].lower()} is set to Never "
                             "on this PC, so it stays on this machine")
        return out
    problem = route_problem(kind)
    if problem:
        out["refuse_gate"] = "kind_route"
        out["refuse_why"] = problem
        return out
    # "Ask once per chat" (the main choice): an earlier tap in this chat covers
    # the row. `session_ok` stays False: the apps' old "yes for this session"
    # button was replaced by that choice.
    if level == "offer" and mode() == "once_per_chat":
        out["session"] = session_yes(conversation, kind)
    return out


# ---------------------------------------------------------------------------
#   Changing a level
# ---------------------------------------------------------------------------

def _gate(action: str, detail: dict, prompt: str):
    class _Refused:
        allowed = False
        outcome = "refused"

    try:
        import jarvis_gate
        return jarvis_gate.check(action, detail, prompt=prompt)
    except Exception:                                       # noqa: BLE001
        return _Refused()


def state() -> dict:
    rows, readable, why = read_settings()
    kinds = []
    for k in KINDS:
        r = rows[k]
        item = {"id": k, "label": LABELS[k], "level": r["level"],
                "level_words": LEVEL_WORDS[r["level"]],
                "default": DEFAULT_LEVEL[k],
                "session_ok": False,
                "code": k in CODE_KINDS}
        if k in CODE_KINDS:
            item.update({"route": r["route"], "route_words": ROUTES[r["route"]][1],
                         "amount": r["amount"], "amount_words": AMOUNTS[r["amount"]],
                         "route_ready": chosen_service() == ROUTES[r["route"]][0]})
        kinds.append(item)
    return {
        "kinds": kinds,
        "levels": [{"id": lv, "words": LEVEL_WORDS[lv]} for lv in LEVELS],
        "routes": [{"id": rid, "service": v[0], "words": v[1]} for rid, v in ROUTES.items()],
        "amounts": [{"id": a, "words": w} for a, w in AMOUNTS.items()],
        "readable": readable,
        "why": why,
        "file": KINDS_FILE,
        "session_minutes": SESSION_MINUTES,
        "service": chosen_service(),
        "help": help_state(),
    }


def set_kind(kind, *, level=None, route=None, amount=None, gate_check=None) -> tuple:
    """Change one kind. Tighter is at once; looser raises ONE card first.

    Looser means: a level toward "offer", ANY change of a code route (the
    code would go to a different company), or the amount "full". Several
    changes in one call raise at most one card."""
    if str(kind).startswith("extra_"):
        try:
            import jarvis_cloud_extra as CX
        except Exception:                                   # noqa: BLE001
            return 400, {"ok": False, "error": "This PC can't change that."}
        if level not in ("on", "off"):
            return 400, {"ok": False, "error": "a tool group is on or off"}
        status, body = CX.set_group(str(kind)[len("extra_"):], level == "on",
                                    gate_check=gate_check)
        if status == 200:
            body["state"] = state()
        return status, body
    if str(kind).startswith("offers_"):
        try:
            import jarvis_cloud_offers as OF
        except Exception:                                   # noqa: BLE001
            return 400, {"ok": False, "error": "This PC can't change cloud help offers."}
        return OF.change(kind, str(level or ""))
    if kind == HELP_KIND:
        if route is not None or amount is not None:
            return 400, {"ok": False, "error": "cloud help takes a level only"}
        return set_mode(level, gate_check=gate_check)
    if kind in ROW_IDS:
        if amount is not None:
            return 400, {"ok": False, "error": "a row takes a level or a route"}
        return set_row(kind, level=level, route=route, gate_check=gate_check)
    if kind not in KINDS:
        return 400, {"ok": False, "error": "unknown kind; expected one of "
                                           + ", ".join(KINDS)}
    if level is None and route is None and amount is None:
        return 400, {"ok": False, "error": "nothing to change: send level, route or amount"}
    if level is not None and level not in LEVELS:
        return 400, {"ok": False, "error": "unknown level; expected one of "
                                           + ", ".join(LEVELS)}
    if (route is not None or amount is not None) and kind not in CODE_KINDS:
        return 400, {"ok": False, "error": "route and amount are only for the code kinds"}
    if route is not None and route not in ROUTES:
        return 400, {"ok": False, "error": "unknown route; expected one of "
                                           + ", ".join(ROUTES)}
    if amount is not None and amount not in AMOUNTS:
        return 400, {"ok": False, "error": "unknown amount; expected one of "
                                           + ", ".join(AMOUNTS)}
    with _LOCK:
        rows, readable, _why = read_settings()
        row = row_of(kind)
        now = dict(rows[kind])
        now["level"] = _row_level(rows, row)        # a kind reads as its row
        want = dict(now)
        if level is not None:
            want["level"] = level
        if route is not None:
            want["route"] = route
        if amount is not None:
            want["amount"] = amount
        uneven = level is not None and any(rows[k]["level"] != level
                                           for k in _row_kinds(row))
        if want == now and readable and not uneven:
            return 200, {"ok": True, "changed": False, "card": False, "state": state()}
        changes = []
        if _rank(want["level"]) > _rank(now["level"]):
            changes.append(f"\"{LEVEL_WORDS[now['level']]}\" becomes "
                           f"\"{LEVEL_WORDS[want['level']]}\"")
        if want["route"] != now["route"]:
            changes.append(f"code goes to {ROUTES[want['route']][1]} instead of "
                           f"{ROUTES[now['route']][1]}")
        if want["amount"] == "full" and now["amount"] != "full":
            changes.append("the whole redacted change may be sent, not only the "
                           "failing test and the functions it touches")
        looser = bool(changes)
        if looser:
            words = (f"Cloud help for {LABELS[kind].lower()}: " + "; ".join(changes)
                     + ". Every send still waits for its own card, and private "
                     "questions, files, pictures and screen text stay on this PC.")
            verdict = (gate_check or _gate)(
                CARD_ACTION, {"text": words, "costs_money": "cloud",
                              "pid": chosen_service()},
                f"change cloud help for {LABELS[kind].lower()}")
            if not getattr(verdict, "allowed", False):
                return 200, {"ok": False, "changed": False, "card": True,
                             "outcome": str(getattr(verdict, "outcome", "refused")),
                             "message": "Not changed.", "state": state()}
            rows, readable, _why = read_settings()
        if not readable:
            rows = _tighten_unreadable(rows)
        # A level sets the kind's whole row, a route sets all the code kinds.
        if level is not None:
            for k in _row_kinds(row):
                rows[k]["level"] = level
        if route is not None:
            for k in CODE_KINDS:
                rows[k]["route"] = route
        if amount is not None:
            rows[kind]["amount"] = amount
        if not _save_rows(rows):
            return 503, {"ok": False, "changed": False, "card": looser,
                         "error": "the setting could not be saved on this PC"}
        end_all_sessions()
    return 200, {"ok": True, "changed": True, "card": looser,
                 "message": f"{LABELS[kind]} saved.", "state": state()}


def set_level(kind, level, *, gate_check=None) -> tuple:
    """One kind's level (set_kind with level only)."""
    return set_kind(kind, level=level, gate_check=gate_check)


def from_body(path: str, body) -> tuple:
    """One POST route's body -> (status, answer)."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "expected a JSON object"}
    if path == CHECK_PATH:
        return 200, check_words(body.get("text"))
    if path == NEVER_PATH:
        if "add" in body:
            return never_add(body.get("add"))
        if "remove" in body:
            return never_remove(body.get("remove"))
        return 400, {"ok": False, "error": "send add or remove"}
    if path == KINDS_PATH:
        return set_kind(body.get("kind"), level=body.get("level"),
                        route=body.get("route"), amount=body.get("amount"))
    if path == SESSION_YES_PATH:
        # The old button. Under "Ask once per chat" the owner's "Send it" tap
        # itself records the yes (note_tap), so nothing is granted from here.
        return 409, {"ok": False, "error": (
            "\"Yes for this session\" was replaced by the Cloud help setting "
            "\"Ask once per chat\"")}
    if path == SESSION_END_PATH:
        return end_session(body.get("conversation_id"))
    return 404, {"ok": False, "error": "There is no cloud kinds page at that address; nothing was changed."}


def install(Handler, *, origin_ok, token_ok, read_body) -> str:
    """Wire the four routes onto the HUD's Handler; every other path passes on."""
    end_all_sessions()                      # a restart forgets every yes
    original_get = getattr(Handler, "do_GET", None)
    original_post = getattr(Handler, "do_POST", None)

    def do_GET(self):
        path = str(getattr(self, "path", "") or "").split("?", 1)[0]
        if path not in (KINDS_PATH, NEVER_PATH):
            if original_get is None:
                return self._send(404, {"error": "There is no page at that address; nothing was changed."})
            return original_get(self)
        if not origin_ok(self):
            return self._send(403, {"error": "cross-origin request refused"})
        if not token_ok(self):
            return self._send(401, {"error": "bad or missing X-Jarvis-Token"})
        return self._send(200, never_state() if path == NEVER_PATH else state())

    def do_POST(self):
        path = str(getattr(self, "path", "") or "").split("?", 1)[0]
        if path not in (KINDS_PATH, SESSION_YES_PATH, SESSION_END_PATH, NEVER_PATH,
                        CHECK_PATH):
            if original_post is None:
                return self._send(404, {"error": "There is no page at that address; nothing was changed."})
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
    return (f"cloud kinds {KINDS_PATH}, {SESSION_YES_PATH}, {SESSION_END_PATH}, "
            f"{NEVER_PATH}, {CHECK_PATH}")
