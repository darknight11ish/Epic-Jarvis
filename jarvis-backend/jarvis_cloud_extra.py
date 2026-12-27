"""jarvis_cloud_extra.py - cloud help for what a tool group found, one card
every time (the owner's pick "D", 2026-12-27).

THE OWNER'S WORDS, the option they picked: "you can turn asking on for any
group, mail and money too. Loosens your private-stays-home rule." With the
rules it came with: web, coding, study and projects ask each time; every
private group is off until the owner switches it on, with a plain warning; and
every send is still shown and asked.

HOW IT WORKS
  * The chat remembers which tool groups ran in each conversation (in memory
    only) and the answer that came out.
  * "Ask the cloud about that" raises ONE approval card holding the exact words
    - your question and Atlas's answer. Only a yes on that card sends them.
  * A group that is off, a screen or picture, a password or key or account
    number, or a never-send word: nothing is sent, and Atlas says why.
  * There is no "yes for this chat" here: every send is its own card.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Optional

try:
    import jarvis_framework as fw
except Exception:                                           # noqa: BLE001
    fw = None

ACTION = "cloud_extra_send"
FILE = "cloud-extra.json"
#: The most words one send carries; a longer answer is refused, not cut, so
#: nothing is sent that the card did not show whole.
MAX_CHARS = 6000
REPLY_SECONDS = 120.0

#: (id, label, on until switched off, the plain warning for a private one)
GROUPS = (
    ("web", "Web pages and searches", True, ""),
    ("coding", "Coding and GitHub", True, ""),
    ("study", "Study", True, ""),
    ("projects", "Projects and goals", True, ""),
    ("reverse", "Reverse engineering", False,
     "what it finds comes from files on your PC"),
    ("files", "Your files and documents", False, "it can hold anything in those files"),
    ("mail_calendar", "Email and calendar", False,
     "other people's words and your plans would go"),
    ("notes", "Notes, lists and reminders", False, "your own notes would go"),
    ("money_health", "Money and health", False,
     "your money and health details would go"),
    ("recordings", "Recordings and videos", False, "what people said would go"),
    ("phone", "Phone apps and messages", False, "messages and names would go"),
    ("smart_home", "Smart home", False, "it can show when you are home"),
    ("pc_control", "Controlling this PC", False, "it can show what is on your PC"),
    ("stories", "Story desk", False, "it is about your family and their lives"),
    ("addons", "Other add-ons", False, "Atlas can't tell what an add-on read"),
)
LABELS = {g: label for g, label, _d, _w in GROUPS}
DEFAULT_ON = {g: on for g, _l, on, _w in GROUPS}
WARNINGS = {g: w for g, _l, _d, w in GROUPS}
CODE_GROUPS = ("coding", "reverse")

#: A tool whose answer never goes: screens, pictures and saved memory.
NEVER_TOOLS = {
    "picture_look", "self_portrait", "memory_search", "conversation_find",
    "conversation_open", "screen_look", "look_at_screen",
}
#: Tools that read nothing of the owner's: they add no group.
PLAIN_TOOLS = {
    "calculator", "set_timer", "feature_guide", "atlas_abilities", "show_visual",
    "refresh_abilities", "cloud_escalation", "change_setting", "approval_policy",
    "approve_web_search_for_conversation", "stop_web_search_approval",
    "skills_and_plugins", "plugin_list", "plugin_switch", "pack_list", "pack_inspect",
    "pack_install", "pack_remove", "connect_account",
}
_GROUP_TOOLS = {
    "web": ("web_search", "read_web", "read_web_page", "read_web_pages", "web_archive",
            "product_check", "news_read"),
    "coding": ("github_search", "github_list", "github_read_file", "github_ci_status",
               "github_comment", "github_open_issue", "github_rerun_workflow",
               "github_create_repo", "github_pr_scan", "github_merge_pr",
               "github_fix_and_push", "review_changes", "check_records", "github_pr_detail",
               "github_open_pr", "github_workflow", "github_issue_labels", "github_edit_pr",
               "github_pr_review", "github_issue_state", "github_issue_edit",
               "github_mode", "github_plan", "github_pr_read", "android_app"),
    "study": ("quiz_me", "setup_quiz"),
    "projects": ("project_create", "project_seed_plan", "project_decompose_plan",
                 "project_plan", "project_read", "project_checkpoint_reflect",
                 "project_export_obsidian_hub", "work_item_add", "work_item_update_status",
                 "work_item_link_dependency", "work_items", "goals_list", "goal_add",
                 "goal_change", "goal_progress", "goal_done", "propose_plan"),
    "reverse": ("rea_investigate",),
    "files": ("file_read", "my_files", "run_data_script", "protect_from_jarvis"),
    "mail_calendar": ("email_check", "send_email", "draft_email", "tidy_inbox",
                      "calendar_read", "calendar_write"),
    "notes": ("notes_search", "notes_app_add", "append_logseq_journal",
              "append_obsidian_daily", "create_joplin_note", "vault_read", "vault_write",
              "vault_delete", "set_reminder", "todo_add", "todo_done", "coming_up",
              "cancel_scheduled", "snooze_scheduled", "edit_scheduled"),
    "money_health": ("my_spending", "retirement_whatif"),
    "phone": ("control_phone", "phone_apps", "send_text_message", "send_message",
              "send_file_to_phone"),
    "smart_home": ("home_read", "home_control"),
    "pc_control": ("control_computer", "shell_exec", "browser_control"),
    "stories": ("story_add", "story_look"),
}
TOOL_GROUP = {tool: group for group, tools in _GROUP_TOOLS.items() for tool in tools}

#: The words jarvis_agent gives to text it read into a turn that is not a model
#: tool: the screen and pictures never go, the others count as their group.
_AGENT_SOURCES = {"screen": "never", "picture": "never", "look": "never",
                  "file": "files", "attach": "files", "video": "recordings"}

_LOCK = threading.RLock()
_SEEN: dict = {}
_KEPT = 100


def group_of(tool: str) -> Optional[str]:
    """The group of one tool, "never", or None for a tool that reads nothing.
    A tool this list does not know is an add-on's (off until switched on)."""
    name = str(tool or "")
    if name in NEVER_TOOLS:
        return "never"
    if name in PLAIN_TOOLS:
        return None
    if name in TOOL_GROUP:
        return TOOL_GROUP[name]
    low = name.lower()
    for word, group in _AGENT_SOURCES.items():
        if word in low:
            return group
    return "addons"


def _norm(text) -> str:
    return " ".join(str(text or "").split())


def note_turn(conversation, tools, answer) -> None:
    """After a chat turn: which groups ran in this conversation, and the answer.
    In memory only; nothing is written to disk. Never raises."""
    try:
        cid = str(conversation or "").strip()
        if not cid:
            return
        groups = {group_of(t) for t in (tools or [])} - {None}
        with _LOCK:
            entry = _SEEN.get(cid)
            if entry is None:
                if not groups:
                    return
                entry = _SEEN[cid] = {"groups": set(), "never": False, "answer": ""}
                while len(_SEEN) > _KEPT:
                    _SEEN.pop(next(iter(_SEEN)), None)
            entry["never"] = entry["never"] or "never" in groups
            entry["groups"] |= groups - {"never"}
            entry["answer"] = str(answer or "").strip()
            entry["at"] = time.time()
    except Exception:                                       # noqa: BLE001
        pass


def forget(conversation=None) -> None:
    with _LOCK:
        if conversation is None:
            _SEEN.clear()
        else:
            _SEEN.pop(str(conversation), None)


# ---------------------------------------------------------------------------
#   The switches
# ---------------------------------------------------------------------------

def _path() -> Path:
    try:
        import jarvis_cloud_kinds as CK
        return CK._config_dir() / FILE
    except Exception:                                       # noqa: BLE001
        return Path.home() / ".openjarvis" / FILE


def read_on() -> tuple:
    """({group: on}, readable). A file that cannot be read is all off."""
    path = _path()
    if not path.exists():
        return dict(DEFAULT_ON), True
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        got = data["on"]
        return ({g: (got[g] is True if g in got else DEFAULT_ON[g]) for g in LABELS},
                True)
    except Exception:                                       # noqa: BLE001
        return {g: False for g in LABELS}, False


def _write(on: dict) -> bool:
    try:
        path = _path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"on": on}, indent=1), encoding="utf-8")
        tmp.replace(path)
        return True
    except Exception:                                       # noqa: BLE001
        return False


def _card_gate(action, detail, prompt):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _card_words(group: str) -> str:
    warn = WARNINGS.get(group) or ""
    text = (f"Let Atlas ask to send what it found with \"{LABELS[group]}\" to a cloud AI. "
            "Every send still shows the exact words on its own card first.")
    if warn:
        text += (f" This is private: {warn}. It loosens your rule that private data "
                 "stays on this PC. If you did not just ask for this, say no.")
    return text


def set_group(group: str, on: bool, *, gate_check=None) -> tuple:
    """Off is at once; on raises ONE card first. (status, body)."""
    if group not in LABELS:
        return 400, {"ok": False, "error": "that is not a tool group"}
    now, readable = read_on()
    if readable and now[group] == bool(on):
        state_words = "on" if on else "off"
        return 200, {"ok": True, "changed": False, "card": False,
                     "message": f"Asking for \"{LABELS[group]}\" is already {state_words}."}
    if on:
        verdict = None
        try:
            verdict = (gate_check or _card_gate)(
                "change_own_config", {"text": _card_words(group)},
                "change cloud help for a tool group")
        except Exception:                                   # noqa: BLE001
            pass
        if not getattr(verdict, "allowed", False):
            return 200, {"ok": False, "changed": False, "card": True,
                         "message": "Not changed."}
    with _LOCK:
        now, _readable = read_on()
        now[group] = bool(on)
        if not _write(now):
            return 503, {"ok": False, "changed": False,
                         "error": "the setting could not be saved on this PC"}
    words = (f"Atlas may now ask to send \"{LABELS[group]}\" answers to the cloud, "
             "one card each time." if on
             else f"\"{LABELS[group]}\" never goes to the cloud now.")
    return 200, {"ok": True, "changed": True, "card": bool(on), "message": words}


def state() -> dict:
    """What the settings cards draw."""
    on, readable = read_on()
    return {"readable": readable,
            "groups": [{"id": g, "label": label, "on": on[g], "private": not default,
                        "warning": warn}
                       for g, label, default, warn in GROUPS]}


# ---------------------------------------------------------------------------
#   The send
# ---------------------------------------------------------------------------

def _secret_reason(text: str) -> str:
    """Why a password, key, card, bank or ID number keeps this here, or "".
    Fails closed."""
    try:
        import jarvis_secrets
        import jarvis_sensitive
        if jarvis_sensitive.always_asks(text):
            return "it holds a password, account or ID number"
        if jarvis_secrets.redact([text], kinds=("card", "crypto", "iban", "ssn")).hidden:
            return "it holds a password, key, card or account number"
        return ""
    except Exception:                                       # noqa: BLE001
        return "it could not be checked for passwords and keys"


def _service(groups: set) -> tuple:
    """(service id, "") or ("", why). Code goes only to the code route."""
    try:
        import jarvis_cloud_kinds as CK
        chosen = CK.chosen_service()
        if any(g in CODE_GROUPS for g in groups):
            route = CK.read_settings()[0]["code_review"]["route"]
            want, words = CK.ROUTES[route]
            if chosen != want:
                return "", (f"code goes only to {words}: choose that service in the "
                            "Presets menu first")
        if not chosen:
            return "", "no cloud service is chosen yet: pick one in the Presets menu"
        return chosen, ""
    except Exception:                                       # noqa: BLE001
        return "", "the cloud settings could not be read"


def _refusal(text: str) -> str:
    """Why these words may not go, or "". Every check the cards show."""
    try:
        import jarvis_cloud_kinds as CK
        if CK.mode_read()[0] == "off":
            return "Cloud help is Off"
        hit = CK.never_hit(text)
        if hit:
            return CK.never_reason(hit)
        import jarvis_asks_first as AF
        if AF.lockdown_on():
            return "lockdown is on"
    except Exception:                                       # noqa: BLE001
        return "the cloud settings could not be read"
    return _secret_reason(text)


def _private_line(text: str) -> str:
    try:
        import jarvis_cloud_check as CC
        return CC.private_sentence(CC.find_private(text, CC.known_names()))
    except Exception:                                       # noqa: BLE001
        return ""


def _last(messages, role: str, skip: int = 0) -> str:
    said = [m.get("content") for m in (messages or [])
            if isinstance(m, dict) and m.get("role") == role
            and isinstance(m.get("content"), str)]
    return said[-1 - skip].strip() if len(said) > skip else ""


def pending(conversation) -> bool:
    """True when this chat has a tool answer that could be sent."""
    with _LOCK:
        return str(conversation or "") in _SEEN


def _blocked(why: str) -> None:
    """A line in the cloud log: the gate's fixed words, never the chat's."""
    try:
        import jarvis_cloud_log as CL
        CL.record("blocked", CL.BLOCK_WHY.get(why, "kept on this PC"))
    except Exception:                                       # noqa: BLE001
        pass


def ask(conversation, messages, *, gate_check=None, send=None) -> Optional[str]:
    """"Ask the cloud about that": the words for the chat, or None when this
    chat used no tool (the sentence then goes the normal way)."""
    with _LOCK:
        entry = _SEEN.get(str(conversation or ""))
        entry = dict(entry, groups=set(entry["groups"])) if entry else None
    if not entry:
        return None
    if entry["never"]:
        _blocked("screen")
        return ("Nothing was sent: this chat has your screen, a picture or your memory in "
                "it, which never goes to a cloud AI.")
    on, readable = read_on()
    if not readable:
        return "Nothing was sent: the cloud settings for tools could not be read."
    off = sorted(LABELS[g] for g in entry["groups"] if not on.get(g))
    if off:
        _blocked("kind_never")
        names = " and ".join(off)
        return (f"Nothing was sent: asking the cloud is off for {names}. Turn it on in the "
                "Cloud help settings if you want that.")
    answer = entry["answer"]
    shown = _norm(_last(messages, "assistant"))
    if not answer or not (shown.startswith(_norm(answer)) or _norm(answer).startswith(shown)
                          and shown):
        return ("Nothing was sent: I can only send the last answer that used a tool. "
                "Ask your question again, then say \"ask the cloud about that\".")
    # The newest user turn is the "ask the cloud" sentence itself.
    question = _last(messages, "user", skip=1)
    text = f"My question: {question}\n\nWhat my assistant found:\n{answer}"
    if len(text) > MAX_CHARS:
        return ("Nothing was sent: that answer is too long to show whole on one card. "
                "Ask for a shorter part first.")
    why = _refusal(text)
    if why:
        _blocked("never_send" if "never-send" in why else "cloud_off" if "Off" in why
                 else "secret")
        return f"Nothing was sent: {why}."
    pid, why = _service(entry["groups"])
    if why:
        return f"Nothing was sent: {why}."
    return (send or _send)(pid, entry["groups"], text, gate_check or _card_gate)


def _send(pid: str, groups: set, text: str, gate_check) -> str:
    """One card, then one message to one service."""
    try:
        import jarvis_chatbot_api as API
        preset = API.PRESETS[pid]
        why = API.ready_for(pid)
        model = API.model_for(pid)[0]
        if not why:
            why, _cap = API.money_check(pid, model, next_chars=len(text), next_messages=1)
        if why:
            return f"Nothing was sent: {why}"
    except Exception:                                       # noqa: BLE001
        return "Nothing was sent: the cloud service could not be checked."
    names = ", ".join(sorted(LABELS[g] for g in groups))
    card = [f"Send this to {preset.company} ({preset.host}) to help with {names}?"]
    found = _private_line(text)
    if found:
        card.append(found)
    card += ["", "Exactly these words go, nothing else:", "", text, "",
             "It costs a little, is kept under that company's terms, and can't be taken back."]
    card = "\n".join(card)
    try:
        verdict = gate_check(ACTION, {"text": card, "to": preset.host,
                                      "what": "send a tool's answer to a cloud AI",
                                      "leaves_this_pc": True}, card)
        tier = str(fw.action_tier(ACTION)) if fw is not None else "ask"
    except Exception:                                       # noqa: BLE001
        return "Nothing was sent: the approval card could not be shown."
    if (getattr(verdict, "allowed", False) is not True or tier != "ask"
            or getattr(verdict, "tier", "ask") != "ask"):
        return "Nothing was sent: the card was not approved."
    why = _refusal(text)                                    # settings may have changed
    if why:
        return f"Nothing was sent: {why}."
    try:
        import jarvis_egress_gate as EG
        decision = EG.check_egress("jarvis_cloud_extra", API.request_url(preset), text,
                                   "cloud_extra")
        if not decision.allowed:
            return f"Nothing was sent: {decision.words}"
        import jarvis_cloud_log as CL
        with CL.purpose("a tool's answer"):
            adapter = API.ApiChatbot(preset, model)
        deadline = time.monotonic() + REPLY_SECONDS
        try:
            adapter.open()
            adapter.send(text)
            reply = None
            while reply is None:
                if time.monotonic() > deadline:
                    return f"{preset.company} did not answer in time."
                reply = adapter.read_reply(1.0)
        finally:
            adapter.close()
    except Exception as exc:                                # noqa: BLE001
        words = str(getattr(exc, "words", "") or "")
        return words or "The cloud service could not be reached."
    _audit({"outcome": "sent", "groups": sorted(groups), "service": pid})
    return f"From {preset.company}:\n\n{str(reply).strip()}"


def _audit(detail: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log("cloud_extra.send", detail)
    except Exception:                                       # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
#   The chat sentences
# ---------------------------------------------------------------------------

_ASK_THAT = re.compile(
    r"(?:(?:please\s+)?(?:ask|send\s+(?:that|this)\s+to)\s+(?:the\s+)?cloud"
    r"(?:\s+(?:ai|model))?(?:\s+(?:about\s+(?:that|this|it)|for\s+help(?:\s+with\s+"
    r"(?:that|this|it))?))?|get\s+cloud\s+help\s+(?:with|on|for)\s+(?:that|this|it))[.!?]?",
    re.I)


def is_ask(text) -> bool:
    words = _norm(text)
    words = re.sub(r"^(?:hey\s+)?atlas[,:]?\s+", "", words, flags=re.I)
    return bool(_ASK_THAT.fullmatch(words))


_NAMES = {
    "web": "web", "websites": "web", "web pages": "web", "searches": "web",
    "coding": "coding", "code": "coding", "github": "coding",
    "study": "study", "studying": "study",
    "projects": "projects", "goals": "projects",
    "reverse engineering": "reverse",
    "files": "files", "documents": "files", "my files": "files",
    "mail": "mail_calendar", "email": "mail_calendar", "emails": "mail_calendar",
    "calendar": "mail_calendar",
    "notes": "notes", "reminders": "notes", "lists": "notes",
    "money": "money_health", "health": "money_health", "spending": "money_health",
    "recordings": "recordings", "videos": "recordings",
    "phone": "phone", "messages": "phone", "texts": "phone",
    "smart home": "smart_home", "home": "smart_home",
    "pc control": "pc_control",
    "stories": "stories", "story desk": "stories",
    "add-ons": "addons", "addons": "addons", "plug-ins": "addons",
}
_SWITCH = re.compile(
    r"(?:please\s+)?(?:(?:turn|switch)\s+(?P<a>on|off)\s+cloud\s+help\s+for\s+"
    r"(?:my\s+|the\s+)?(?P<g1>[a-z \-]+?)|(?P<b>never\s+use|don'?t\s+use|allow)\s+"
    r"(?:the\s+)?cloud(?:\s+help)?\s+for\s+(?:my\s+|the\s+)?(?P<g2>[a-z \-]+?))[.!]?", re.I)


def switch_words(text) -> Optional[tuple]:
    """("mail_calendar", True) for "turn on cloud help for email", else None."""
    words = _norm(text).replace("\u2019", "'")
    words = re.sub(r"^(?:hey\s+)?atlas[,:]?\s+", "", words, flags=re.I)
    m = _SWITCH.fullmatch(words)
    if not m:
        return None
    name = (m.group("g1") or m.group("g2") or "").strip().lower()
    group = _NAMES.get(name)
    if not group:
        return None
    on = (m.group("a") or "").lower() == "on" or (m.group("b") or "").lower() == "allow"
    return group, on
