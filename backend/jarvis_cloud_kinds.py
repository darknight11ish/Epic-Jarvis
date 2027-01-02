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

      "deepseek_own_repo" (the owner's pick A of 2026-12-20, built
      2026-12-27): code review only, and never chat. It lets
      jarvis_cloud_review send ONE pull request of this project's own
      repository to DeepSeek, when the owner asks for it by number, after its
      card. Code typed in a chat still never goes to DeepSeek. Off unless the
      owner picks it.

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

#: Batch 2 (2027-01-02, the owner's pick): every cloud send asks with a tap.
#: A session yes sent later questions without their words being shown, so none
#: is offered, saved or honoured until the one cloud switch is built.
SESSION_YES_OFFERED = False
TAP_EVERY_TIME = ("For now every cloud send asks with a tap, so there is no "
                  "\"yes for this session\".")

#: The kinds that carry code (question 3): never DeepSeek, one of ROUTES.
CODE_KINDS = frozenset({"code_review", "debugging", "planning"})

#: route id -> (the service id in jarvis_chatbot_api.PRESETS, plain words).
ROUTES = {
    "openrouter_zdr": ("openrouter_api", "OpenRouter, keeping nothing (zero data retention)"),
    "openai_direct": ("openai_api", "OpenAI's own API (no training; kept up to 30 days for abuse checks)"),
    "anthropic_direct": ("anthropic_api", "Claude's own API (no training; deleted within 30 days)"),
}
DEFAULT_ROUTE = "openrouter_zdr"

#: This project's own pull requests to DeepSeek (never chat). See the module
#: note; jarvis_cloud_review is the only sender that honours it.
OWN_REPO_ROUTE = "deepseek_own_repo"
ROUTES[OWN_REPO_ROUTE] = ("deepseek_api",
                          "DeepSeek, only to review this project's own pull requests")

#: A route that fits only some code kinds. A route not listed fits them all.
ROUTE_KINDS = {OWN_REPO_ROUTE: ("code_review",)}

#: Said on the card that turns it on.
OWN_REPO_WARNING = "DeepSeek stores what it receives in China and may train on it."


def route_fits(route, kind: str) -> bool:
    return route in ROUTES and kind in ROUTE_KINDS.get(route, CODE_KINDS)

AMOUNTS = {
    "slice": "Only the failing test and the functions it touches",
    "full": "The whole change, redacted",
}
DEFAULT_AMOUNT = "slice"

SESSION_MINUTES = 120
MAX_GRANTS = 64

KINDS_FILE = "cloud-kinds.json"
GRANTS_FILE = "cloud-session-grants.json"

KINDS_PATH = "/api/cloud/kinds"
SESSION_YES_PATH = "/api/cloud/session-yes"
SESSION_END_PATH = "/api/cloud/session-end"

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
        if route_fits(got.get("route"), k):
            r["route"] = got["route"]
        if got.get("amount") in AMOUNTS:
            r["amount"] = got["amount"]
        out[k] = r
    return out, True, ""


def read_levels() -> tuple:
    """({kind: level}, readable, why) - read_settings, levels only."""
    rows, readable, why = read_settings()
    return {k: rows[k]["level"] for k in KINDS}, readable, why


def level_for(kind: str) -> str:
    if kind not in KINDS:
        return UNREADABLE_LEVEL
    return read_levels()[0].get(kind, UNREADABLE_LEVEL)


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
    if route["route"] == OWN_REPO_ROUTE:
        return (f"{LABELS[kind]} is set to DeepSeek, which only reviews this "
                "project's own pull requests when you ask by number; code in "
                "a chat stays on this PC")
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

    False for a kind not in SESSION_KINDS, for a kind no longer at "offer",
    for an empty conversation id, and for any unreadable file. Never raises."""
    try:
        if (not SESSION_YES_OFFERED or kind not in SESSION_KINDS
                or level_for(kind) != "offer"):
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
    """Record "yes for this session". Returns (http status, body)."""
    if not SESSION_YES_OFFERED:
        return 409, {"ok": False, "error": TAP_EVERY_TIME}
    key = _conv_key(conversation)
    if not key:
        return 400, {"ok": False, "error": "Say which conversation this is for; nothing was changed."}
    if kind not in SESSION_KINDS:
        return 400, {"ok": False, "error": (
            f"\"yes for this session\" is only for "
            f"{' and '.join(LABELS[k].lower() for k in KINDS if k in SESSION_KINDS)}")}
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
    if SESSION_YES_OFFERED and level == "offer" and kind in SESSION_KINDS:
        out["session_ok"] = True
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
                "session_ok": k in SESSION_KINDS,
                "code": k in CODE_KINDS}
        if k in CODE_KINDS:
            item.update({"route": r["route"], "route_words": ROUTES[r["route"]][1],
                         "amount": r["amount"], "amount_words": AMOUNTS[r["amount"]],
                         # The pull request sender is pinned to DeepSeek, so the
                         # service chosen for chat does not matter to it.
                         "route_ready": (r["route"] == OWN_REPO_ROUTE
                                         or chosen_service() == ROUTES[r["route"]][0])})
        kinds.append(item)
    return {
        "kinds": kinds,
        "levels": [{"id": lv, "words": LEVEL_WORDS[lv]} for lv in LEVELS],
        "routes": [{"id": rid, "service": v[0], "words": v[1],
                    "kinds": [k for k in KINDS if k in ROUTE_KINDS.get(rid, CODE_KINDS)]}
                   for rid, v in ROUTES.items()],
        "amounts": [{"id": a, "words": w} for a, w in AMOUNTS.items()],
        "readable": readable,
        "why": why,
        "file": KINDS_FILE,
        "session_minutes": SESSION_MINUTES,
        "service": chosen_service(),
    }


def set_kind(kind, *, level=None, route=None, amount=None, gate_check=None) -> tuple:
    """Change one kind. Tighter is at once; looser raises ONE card first.

    Looser means: a level toward "offer", ANY change of a code route (the
    code would go to a different company), or the amount "full". Several
    changes in one call raise at most one card."""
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
    if route is not None and not route_fits(route, kind):
        return 400, {"ok": False, "error": f"{ROUTES[route][1]}: that choice is for "
                                           "code review only"}
    with _LOCK:
        rows, readable, _why = read_settings()
        now = dict(rows[kind])
        want = dict(now)
        if level is not None:
            want["level"] = level
        if route is not None:
            want["route"] = route
        if amount is not None:
            want["amount"] = amount
        if want == now and readable:
            return 200, {"ok": True, "changed": False, "card": False, "state": state()}
        changes = []
        if _rank(want["level"]) > _rank(now["level"]):
            changes.append(f"\"{LEVEL_WORDS[now['level']]}\" becomes "
                           f"\"{LEVEL_WORDS[want['level']]}\"")
        # Going back from DeepSeek to the default (which keeps nothing) is
        # turning it off, so it is at once.
        turning_off = now["route"] == OWN_REPO_ROUTE and want["route"] == DEFAULT_ROUTE
        if want["route"] != now["route"] and not turning_off:
            changes.append(f"code goes to {ROUTES[want['route']][1]} instead of "
                           f"{ROUTES[now['route']][1]}")
            if want["route"] == OWN_REPO_ROUTE:
                changes.append("a review sends as much of that pull request's change "
                               "as fits on its card")
                changes.append(OWN_REPO_WARNING.rstrip("."))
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
            # The owner is saving a choice now: every other kind keeps the
            # tighter of its default and what it read.
            rows = {k: {**rows[k], "level": (DEFAULT_LEVEL[k]
                                             if _rank(DEFAULT_LEVEL[k]) <= _rank(rows[k]["level"])
                                             else rows[k]["level"])} for k in KINDS}
        rows[kind] = want
        doc = {"kinds": {k: ({"level": rows[k]["level"], "route": rows[k]["route"],
                              "amount": rows[k]["amount"]} if k in CODE_KINDS
                             else {"level": rows[k]["level"]}) for k in KINDS}}
        if not _write_json(_kinds_path(), doc):
            return 503, {"ok": False, "changed": False, "card": looser,
                         "error": "the setting could not be saved on this PC"}
    return 200, {"ok": True, "changed": True, "card": looser,
                 "message": f"{LABELS[kind]} saved.", "state": state()}


def set_level(kind, level, *, gate_check=None) -> tuple:
    """One kind's level (set_kind with level only)."""
    return set_kind(kind, level=level, gate_check=gate_check)


def from_body(path: str, body) -> tuple:
    """One POST route's body -> (status, answer)."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "expected a JSON object"}
    if path == KINDS_PATH:
        return set_kind(body.get("kind"), level=body.get("level"),
                        route=body.get("route"), amount=body.get("amount"))
    if path == SESSION_YES_PATH:
        return grant_session(body.get("conversation_id"), body.get("kind"))
    if path == SESSION_END_PATH:
        return end_session(body.get("conversation_id"))
    return 404, {"ok": False, "error": "There is no cloud kinds page at that address; nothing was changed."}


def install(Handler, *, origin_ok, token_ok, read_body) -> str:
    """Wire the four routes onto the HUD's Handler; every other path passes on."""
    original_get = getattr(Handler, "do_GET", None)
    original_post = getattr(Handler, "do_POST", None)

    def do_GET(self):
        path = str(getattr(self, "path", "") or "").split("?", 1)[0]
        if path != KINDS_PATH:
            if original_get is None:
                return self._send(404, {"error": "There is no page at that address; nothing was changed."})
            return original_get(self)
        if not origin_ok(self):
            return self._send(403, {"error": "cross-origin request refused"})
        if not token_ok(self):
            return self._send(401, {"error": "bad or missing X-Jarvis-Token"})
        return self._send(200, state())

    def do_POST(self):
        path = str(getattr(self, "path", "") or "").split("?", 1)[0]
        if path not in (KINDS_PATH, SESSION_YES_PATH, SESSION_END_PATH):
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
    return f"cloud kinds {KINDS_PATH}, {SESSION_YES_PATH}, {SESSION_END_PATH}"
