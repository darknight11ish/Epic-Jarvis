"""jarvis_first_use.py - the first time Atlas uses an important tool, it asks ONE
short multiple-choice question about how the owner wants it, and saves the answer
as that tool's real setting. Every other tool keeps a safe default, and a
correction the owner keeps repeating becomes a habit offer (jarvis_habit_offers).

NEW MODULE, shipped whole. No route and no patch of its own: two small hooks call
it - jarvis_agent.run_local_turn (after a turn whose tools ran, it may end the
answer with the question) and jarvis_quick (the owner's short answer, the on/off
switch, and the question riding on a fast-path reply when it was not asked yet).

THE OWNER'S ASK (2026-12-19): "Let's say a new user installs Atlas and sets it up.
There are a lot of different preferences that aren't necessarily established until
a person runs into that tool ... How does Atlas ask for a preference or default
setting on that?" Offered three ways, he chose "Both": important tools ask on
first use; small tools use safe defaults and Atlas offers a setting after it sees
the same correction a few times. Then, the same evening: "Can you make sure for any
new tools that are added that this same approach is taken" - so EVERY tool in
jarvis_agent.TOOLS has a row in TOOL_FIRST_USE below, and
backend/test_first_use.py fails when a new tool has none (CLAUDE.md, "Every new
tool gets a first-use row").

WHAT THIS NEVER DOES (the rules it is built inside):
  * It adds no setting, no gate action, no tier and no card. A question here IS
    one of the setup quiz's own questions (jarvis_setup.QUESTIONS), and an answer
    is applied by jarvis_setup.apply() - the same existing setters, the same
    approval card for any loosening, the same PC-only refusal (with the request's
    real address) and the same refusal while outside text may be steering the
    turn (jarvis_gate.taint_active). The answer is also saved as that quiz
    answer, so the quiz shows it pre-filled.
  * It never waits on a card: a loosening answer raises its card and the reply
    says one card is waiting; the card is answered like any other.
  * It asks each question once. "skip" (or answering something else) keeps the
    current setting and the question is not asked again. A question the quiz
    already has an answer for is never asked.
  * It never asks while outside text may be steering the conversation (the same
    latch): the question waits for a later reply instead, because an answer then
    could not be applied anyway.
  * Never in a private or temporary chat, never on a crisis turn.
  * "turn off first-use questions" stops it at once, no card - it only removes a
    question; "turn on first-use questions" starts it again.

STORAGE: `first_use.json` beside the other settings files - question ids, tool
names and times only. Never the owner's words.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Iterable, Optional

try:                                                  # beside the framework, in use
    import jarvis_framework as fw
except Exception:                                     # pragma: no cover - tests, bare checkout
    fw = None

#: How long an asked question waits for the owner's short answer. After that a
#: bare "2" means something else, so the question closes (it is not asked again).
OPEN_SECONDS = 30 * 60

#: What every row's first use is. "ask" rows name a setup-quiz question; every
#: other kind keeps its safe default and is covered by habit offers.
KINDS = {
    "ask": "asks one short question the first time it runs",
    "read": "only reads; nothing to choose before it is used",
    "act": "changes or sends something, and the approval gate's own rule for it "
           "decides whether it asks on a card",
    "own": "changes only Atlas's own lists (timers, reminders, to-dos, goals, "
           "projects), which the owner can see and undo",
    "settings": "is itself a way to change a setting, through that setting's own "
                "card",
}

# --------------------------------------------------------------------------
#   Every tool, and what its first use is
# --------------------------------------------------------------------------
#
# ADDING A TOOL? Add its row here in the same pull request. "ask" needs a
# single-choice question that already exists in jarvis_setup.QUESTIONS (add the
# question there first if none fits - the quiz then has it too). Anything else is
# one of the other KINDS. backend/test_first_use.py holds this table against
# jarvis_agent.TOOLS both ways: a tool with no row fails, and so does a row for a
# tool that no longer exists.

def _ask(question: str) -> tuple:
    return ("ask", question)


TOOL_FIRST_USE: dict = {
    # --- asks on first use -------------------------------------------------
    "web_search": _ask("search_asking"),
    "home_control": _ask("lights_without_card"),
    "calendar_read": _ask("carefulness"),
    "email_check": _ask("carefulness"),
    "notes_search": _ask("carefulness"),
    "home_read": _ask("carefulness"),
    "append_logseq_journal": _ask("carefulness"),
    "append_obsidian_daily": _ask("carefulness"),
    "create_joplin_note": _ask("carefulness"),
    "notes_app_add": _ask("carefulness"),
    "memory_search": _ask("learning"),
    # --- reads only --------------------------------------------------------
    "atlas_abilities": ("read", ""),
    "calculator": ("read", ""),
    "picture_look": ("read", ""),  # re-reads a picture the owner attached
    "point_on_screen": ("read", ""),  # marks the screen; its own switch, off by default
    "check_records": ("read", ""),
    "coming_up": ("read", ""),
    "conversation_find": ("read", ""),
    "conversation_open": ("read", ""),
    "feature_guide": ("read", ""),
    "show_visual": ("read", ""),
    "file_read": ("read", ""),
    "github_ci_status": ("read", ""),
    "github_list": ("read", ""),
    "github_pr_detail": ("read", ""),
    "github_pr_read": ("read", ""),
    "github_pr_scan": ("read", ""),
    "github_read_file": ("read", ""),
    "github_search": ("read", ""),
    "goals_list": ("read", ""),
    "story_look": ("read", ""),
    # One card every time it is used, so there is no first-use question.
    "story_add": ("act", ""),
    "my_files": ("read", ""),
    "my_spending": ("read", ""),
    "pack_inspect": ("read", ""),
    "pack_list": ("read", ""),
    "plugin_list": ("read", ""),
    "product_check": ("read", ""),
    "project_read": ("read", ""),
    "quiz_me": ("read", ""),
    "rea_investigate": ("read", ""),
    "read_web": ("read", ""),
    "read_web_page": ("read", ""),
    "read_web_pages": ("read", ""),
    "web_archive": ("read", ""),
    "retirement_whatif": ("read", ""),
    "review_changes": ("read", ""),
    "self_portrait": ("read", ""),
    "vault_read": ("read", ""),
    # --- changes or sends something: the gate's own rule ------------------
    "android_app": ("act", ""),
    "browser_control": ("act", ""),
    "connect_account": ("act", ""),
    "control_computer": ("act", ""),
    "control_phone": ("act", ""),
    "draft_email": ("act", ""),
    "github_comment": ("act", ""),
    "github_create_repo": ("act", ""),
    "github_edit_pr": ("act", ""),
    "github_fix_and_push": ("act", ""),
    "github_issue_edit": ("act", ""),
    "github_issue_labels": ("act", ""),
    "github_issue_state": ("act", ""),
    "github_merge_pr": ("act", ""),
    "github_open_issue": ("act", ""),
    "github_open_pr": ("act", ""),
    "github_pr_review": ("act", ""),
    "github_rerun_workflow": ("act", ""),
    "github_workflow": ("act", ""),
    # One card every time it is used, so there is no first-use question.
    "calendar_write": ("act", ""),
    "pack_install": ("act", ""),
    "pack_remove": ("act", ""),
    "phone_apps": ("act", ""),
    "protect_from_jarvis": ("act", ""),
    "run_data_script": ("act", ""),
    "send_email": ("act", ""),
    "send_file_to_phone": ("act", ""),
    "send_message": ("act", ""),
    "send_text_message": ("act", ""),
    # The card on the phone is the question: it names everyone and takes the yes.
    "send_text_to_many": ("act", ""),
    "shell_exec": ("act", ""),
    "tidy_inbox": ("act", ""),
    "vault_delete": ("act", ""),
    "vault_write": ("act", ""),
    # --- Atlas's own lists -------------------------------------------------
    "cancel_scheduled": ("own", ""),
    "edit_scheduled": ("own", ""),
    "goal_add": ("own", ""),
    "goal_change": ("own", ""),
    "goal_done": ("own", ""),
    "goal_progress": ("own", ""),
    "project_checkpoint_reflect": ("own", ""),
    "project_create": ("own", ""),
    "project_decompose_plan": ("own", ""),
    "project_export_obsidian_hub": ("own", ""),
    "project_plan": ("own", ""),
    "project_seed_plan": ("own", ""),
    "propose_plan": ("own", ""),
    "set_reminder": ("own", ""),
    "set_timer": ("own", ""),
    "snooze_scheduled": ("own", ""),
    "todo_add": ("own", ""),
    "todo_done": ("own", ""),
    "work_item_add": ("own", ""),
    "work_item_link_dependency": ("own", ""),
    "work_item_update_status": ("own", ""),
    "work_items": ("own", ""),
    # --- a way to change settings itself ----------------------------------
    "approval_policy": ("settings", ""),
    "approve_web_search_for_conversation": ("settings", ""),
    "change_setting": ("settings", ""),
    "cloud_escalation": ("settings", ""),
    "github_mode": ("settings", ""),
    "github_plan": ("act", ""),
    "plugin_switch": ("settings", ""),
    "refresh_abilities": ("settings", ""),
    "setup_quiz": ("settings", ""),
    "skills_and_plugins": ("settings", ""),
    "stop_web_search_approval": ("settings", ""),
}

#: The plain words for "you just used X for the first time", per question.
WHAT_RAN = {
    "search_asking": "searched the web",
    "lights_without_card": "switched something in your home",
    "carefulness": "read or wrote your own things (calendar, email, notes or home)",
    "learning": "looked in what it remembers about you",
}

_LOCK = threading.RLock()


def question_for(tool: str) -> Optional[str]:
    row = TOOL_FIRST_USE.get(str(tool or ""))
    if row and row[0] == "ask":
        return row[1]
    return None


# --------------------------------------------------------------------------
#   State
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    return Path(os.path.expanduser("~")) / ".openjarvis"


def state_path() -> Path:
    return _config_dir() / "first_use.json"


def _stamps(v) -> dict:
    if not isinstance(v, dict):
        return {}
    return {str(k): float(t) for k, t in v.items()
            if isinstance(t, (int, float)) and not isinstance(t, bool)}


def _load() -> dict:
    try:
        raw = json.loads(state_path().read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            due = raw.get("due") if isinstance(raw.get("due"), dict) else {}
            opened = raw.get("open") if isinstance(raw.get("open"), dict) else None
            return {"on": raw.get("on") is not False,
                    "due": {str(q): {"tool": str((d or {}).get("tool") or ""),
                                     "at": float((d or {}).get("at") or 0)}
                            for q, d in due.items() if isinstance(d, dict)},
                    "asked": _stamps(raw.get("asked")),
                    "answered": _stamps(raw.get("answered")),
                    "skipped": _stamps(raw.get("skipped")),
                    "open": opened}
    except Exception:
        pass
    return {"on": True, "due": {}, "asked": {}, "answered": {}, "skipped": {},
            "open": None}


def _save(data: dict) -> None:
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _setup():
    import jarvis_setup
    return jarvis_setup


def _question(qid: str) -> Optional[dict]:
    try:
        q = _setup()._QUESTIONS_BY_ID.get(qid)
    except Exception:
        return None
    if not q or q.get("multi"):
        return None
    return q


def _quiz_has_answer(qid: str) -> bool:
    try:
        return qid in (_setup()._read_saved().get("answers") or {})
    except Exception:
        return False


def _tainted() -> bool:
    try:
        return bool(_setup()._tainted())
    except Exception:
        return True


def _done(data: dict, qid: str) -> bool:
    return qid in data["asked"] or qid in data["answered"] or qid in data["skipped"]


# --------------------------------------------------------------------------
#   Noting a first use
# --------------------------------------------------------------------------

def note_used(tools: Iterable[str], now: Optional[float] = None) -> list:
    """Mark the question of each important tool that just ran as due. Returns the
    question ids that became due. Never raises."""
    try:
        now = float(time.time() if now is None else now)
        made = []
        with _LOCK:
            data = _load()
            if not data["on"]:
                return []
            for tool in tools or ():
                qid = question_for(tool)
                if not qid or qid in data["due"] or _done(data, qid):
                    continue
                if _question(qid) is None or _quiz_has_answer(qid):
                    continue
                data["due"][qid] = {"tool": str(tool), "at": now}
                made.append(qid)
            if made:
                _save(data)
        return made
    except Exception:
        return []


# --------------------------------------------------------------------------
#   Asking
# --------------------------------------------------------------------------

def _atlas(s: str) -> str:
    return str(s or "").replace("Jarvis", "Atlas")


def _label(o: dict) -> str:
    return _atlas(re.sub(r"\s*\((?:default|recommended)\)\s*$", "", str(o.get("label") or "")))


def _option_notes(qid: str) -> dict:
    """{option id: " - raises one approval card" / " (how it is now)"} from the
    quiz's own read-only plan. Never raises; an unreadable plan adds nothing."""
    notes = {}
    q = _question(qid) or {}
    for o in q.get("options") or ():
        oid = str(o["id"])
        try:
            planned = _setup().plan({qid: oid})
        except Exception:
            continue
        if not planned.get("ok"):
            continue
        changes = planned.get("changes") or []
        if not changes and o.get("changes"):
            notes[oid] = " (how it is now)"
        else:
            cards = sum(1 for c in changes if c.get("effect") == "card")
            if cards == 1:
                notes[oid] = " - asks you on one approval card first"
            elif cards > 1:
                notes[oid] = f" - asks you on {cards} approval cards first, one at a time"
    return notes


def question_words(qid: str, *, spoken: bool = False) -> str:
    q = _question(qid)
    if q is None:
        return ""
    ran = WHAT_RAN.get(qid, "used a new tool")
    notes = _option_notes(qid)
    opts = list(q["options"])
    n = len(opts)
    nums = ", ".join(str(i) for i in range(1, n)) + f" or {n}" if n > 1 else "1"
    head = (f"One quick question, since Atlas just {ran} for the first time: "
            f"{_atlas(q['title'])}")
    if spoken:
        lines = " ".join(f"{i}: {_label(o)}{notes.get(str(o['id']), '')}."
                         for i, o in enumerate(opts, 1))
        return (f"{head} {lines} Say {nums}, or say skip to leave it as it is. "
                "You can change it later in Settings, under Personalize.")
    lines = "\n".join(f"{i}. {_label(o)}{notes.get(str(o['id']), '')}"
                      for i, o in enumerate(opts, 1))
    return (f"{head}\n{lines}\nAnswer with {nums}, or \"skip\" to leave it as it is. "
            "You can change it later in Settings, under Personalize.")


def announce(now: Optional[float] = None, *, spoken: bool = False,
             conversation: Optional[str] = None) -> str:
    """The question for the oldest due tool, to end a reply with, or "". Marks it
    asked and open. Nothing while a question is already open, while the switch is
    off, or while outside text may be steering the conversation. Never raises."""
    try:
        now = float(time.time() if now is None else now)
        with _LOCK:
            data = _load()
            if not data["on"] or not data["due"]:
                return ""
            o = data["open"]
            if o and now - float(o.get("at") or 0) < OPEN_SECONDS:
                return ""
            if _tainted():
                return ""
            changed = False
            for qid, _d in sorted(data["due"].items(), key=lambda kv: kv[1]["at"]):
                data["due"].pop(qid, None)
                changed = True
                if _done(data, qid) or _quiz_has_answer(qid):
                    continue
                words = question_words(qid, spoken=spoken)
                if not words:
                    continue
                data["asked"][qid] = now
                data["open"] = {"question": qid, "at": now,
                                "conversation": conversation if isinstance(conversation, str) else None}
                _save(data)
                return words
            if changed:
                _save(data)
        return ""
    except Exception:
        return ""


def after_turn(tools_ran: Iterable[str], now: Optional[float] = None, *,
               spoken: bool = False, conversation: Optional[str] = None) -> str:
    """For the end of a model turn: note the tools that ran, then the question
    to end the answer with, or "". Never raises."""
    note_used(tools_ran, now)
    return announce(now, spoken=spoken, conversation=conversation)


# --------------------------------------------------------------------------
#   The owner's answer
# --------------------------------------------------------------------------

_NUM = {"one": 1, "two": 2, "three": 3, "first": 1, "second": 2, "third": 3,
        "1st": 1, "2nd": 2, "3rd": 3}
_PICK = re.compile(r"^(?:(?:option|number|answer|choice|pick|go\s+with|i'?ll\s+take)\s+)?"
                   r"(?:the\s+)?(?P<n>[1-3]|one|two|three|first|second|third|1st|2nd|3rd)"
                   r"(?:\s+(?:one|option|please))?$")
_SKIP = re.compile(r"^(?:skip(?:\s+(?:it|that|this(?:\s+one)?))?|not\s+now|no\s+thanks|nah|pass"
                   r"|never\s*mind|leave\s+it(?:\s+as\s+it\s+is)?|keep\s+it(?:\s+as\s+it\s+is)?"
                   r"|keep\s+(?:it|the)\s+default|(?:the\s+)?default|doesn'?t\s+matter)$")
_SWITCH = re.compile(r"^(?:atlas\s+)?(?P<act>turn\s+off|switch\s+off|stop|disable|turn\s+on"
                     r"|switch\s+on|start|enable)\s+(?:the\s+|my\s+)?first[\s-]+(?:time\s+|use\s+)?"
                     r"(?:use\s+)?questions$")
_LEAD = re.compile(r"^(?:(?:ok|okay|hmm|um|uh|atlas|hey\s+atlas|well|so|let'?s\s+do)[\s,]+)+")


def _norm(text: str) -> str:
    t = " ".join(str(text or "").lower().replace("’", "'").split()).strip(" .!?,")
    return _LEAD.sub("", t).strip(" .!?,")


def set_on(on: bool) -> str:
    with _LOCK:
        data = _load()
        if data["on"] == bool(on):
            return ("First-use questions are already on." if on
                    else "First-use questions are already off.")
        data["on"] = bool(on)
        if not on:
            data["due"], data["open"] = {}, None
        _save(data)
    if on:
        return ("First-use questions are on. The first time Atlas uses an important "
                "tool, it asks one short question about how you want it, and nothing "
                "changes unless you answer.")
    return ("First-use questions are off. Atlas will keep each tool's current setting "
            "and won't ask. Say \"turn on first-use questions\" to start them again.")


def _pick(t: str, q: dict) -> Optional[str]:
    opts = list(q["options"])
    m = _PICK.match(t)
    if m:
        n = m.group("n")
        i = int(n) if n.isdigit() else _NUM[n]
        return str(opts[i - 1]["id"]) if 1 <= i <= len(opts) else None
    for o in opts:
        if t == _label(o).lower().strip(" .!?,"):
            return str(o["id"])
    return None


def _cards(qid: str, oid: str) -> int:
    """How many approval cards this answer would raise, from the quiz's own
    read-only plan. Unreadable counts as many, so nothing is raised here."""
    try:
        planned = _setup().plan({qid: oid})
        if not planned.get("ok"):
            return 99
        return sum(1 for c in planned.get("changes") or [] if c.get("effect") == "card")
    except Exception:
        return 99


def _no_wait(_ch, _deadline) -> dict:
    return {"state": "asked-no-answer",
            "message": "one approval card is waiting; answer it and it changes."}


def _close(data: dict, qid: str, bucket: Optional[str], now: float) -> None:
    data["open"] = None
    if bucket:
        data[bucket][qid] = now


def answer(text: str, *, conversation: Optional[str] = None, peer=None, local=None,
           now: Optional[float] = None, apply=None) -> Optional[str]:
    """The reply to the owner's own short answer to the open question, or to
    "turn on/off first-use questions", or None (then the turn goes on as usual).
    `apply` is the suite's; the shipped path uses jarvis_setup.apply."""
    t = _norm(text)
    if not t or len(t.split()) > 12:
        return None
    m = _SWITCH.match(t)
    if m:
        return set_on(m.group("act").split()[-1] in ("on", "start", "enable"))
    now = float(time.time() if now is None else now)
    with _LOCK:
        data = _load()
        o = data["open"]
        if not o:
            return None
        qid = str(o.get("question") or "")
        stale = now - float(o.get("at") or 0) >= OPEN_SECONDS
        other_chat = (isinstance(conversation, str) and isinstance(o.get("conversation"), str)
                      and conversation != o.get("conversation"))
        q = _question(qid)
        if stale or q is None:
            _close(data, qid, None, now)
            _save(data)
            return None
        if other_chat:
            return None
        if _SKIP.match(t):
            _close(data, qid, "skipped", now)
            _save(data)
            return ("Okay, I left it as it is and won't ask again. You can change it "
                    "any time in Settings, under Personalize.")
        oid = _pick(t, q)
        if oid is None:
            # The owner moved on: the question closes and is not asked again.
            _close(data, qid, None, now)
            _save(data)
            return None
    if _cards(qid, oid) > 1:
        # The quiz raises such cards ONE AT A TIME and waits for each; a chat
        # reply cannot wait, so it is never started here (no two cards at once).
        return ("That choice needs a separate approval card for each thing it "
                "changes, one at a time, so I didn't start it from chat and nothing "
                "changed. Settings, under Personalize, walks you through those cards.")
    run = apply or _setup().apply
    try:
        out = run({qid: oid}, confirm=True, peer=peer, local=local, wait=_no_wait)
    except Exception as exc:
        return (f"I couldn't change that just now ({type(exc).__name__}), so nothing "
                "changed. You can set it in Settings, under Personalize.")
    with _LOCK:
        data = _load()
        if out.get("tainted"):
            # Not asked again until a later reply, when it can be applied.
            data["open"] = None
            data["asked"].pop(qid, None)
            data["due"][qid] = {"tool": "", "at": now}
            _save(data)
            return ("I read something from outside a moment ago, so I can't change "
                    "settings right now and nothing changed. I'll ask this again a bit "
                    "later.")
        if out.get("pc_only"):
            _close(data, qid, None, now)
            _save(data)
            return ("That one can only be changed at the PC, so nothing changed here. "
                    "On the PC it's in Settings, under Personalize.")
        if not out.get("ok"):
            _close(data, qid, None, now)
            _save(data)
            return (str(out.get("error") or "That didn't work, so nothing changed.")
                    + " You can set it in Settings, under Personalize.")
        _close(data, qid, "answered", now)
        _save(data)
    picked = next((x for x in q["options"] if str(x["id"]) == oid), {})
    said = [str(x.get("message") or "") for x in out.get("outcomes") or [] if x.get("message")]
    if not out.get("outcomes"):
        body = "it was already set that way, so nothing needed to change."
    elif any(x.get("state") == "asked-no-answer" for x in out.get("outcomes") or []):
        body = "one approval card is waiting; once you approve it, it changes."
    else:
        body = "done." if all(x.get("state") == "changed" for x in out["outcomes"]) \
            else " ".join(said)
    return (f"Saved: {_label(picked)} - {body} You can change it any time in "
            "Settings, under Personalize.")


def status() -> dict:
    """Read-only: the switch and what has been asked (question ids only)."""
    data = _load()
    return {"on": data["on"], "due": sorted(data["due"]), "asked": sorted(data["asked"]),
            "answered": sorted(data["answered"]), "skipped": sorted(data["skipped"]),
            "open": (data["open"] or {}).get("question")}
