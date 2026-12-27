"""jarvis_security_level.py - Minimal, Moderate or Maximum: how much Atlas asks.

NEW MODULE, shipped whole. No new route and no new approval action: the choice
travels on POST /api/asks_first/tier as {"action": "security_level", "level":
"<id>"}, and GET /api/asks_first carries the "level" block both apps draw.

THE OWNER'S ASK (2026-12-26): "I would like a several security defaults
(minimal, moderate, and maximum), each adjusting the default amount of
approval and review that atlas gives the user for different tasks and tools
and additions to atlas. And these modes are also flexible within reason too".

THE THREE LEVELS
  moderate  The default, and EXACTLY what Atlas did before this module: the
            owner's own settings, nothing added.
  minimal   Moderate, plus: lights, plugs and fans the owner names switch
            without a card (the setting of 2026-09-26, on for this level).
            Nothing else. Every other card stays.
  maximum   Moderate, made stricter:
              * everything "What asks first" can let go ahead asks first
                (COVERED_ACTIONS), and reading a named site does too;
              * lights, plugs and fans always get a card; an app note is
                always asked about;
              * every web search asks;
              * no trusted mode, no "searches in this chat" approval, and full
                GitHub mode gives no standing yes;
              * a plug-in program asks at every start;
              * sending, paying, deleting and adding take two yeses
                (TWO_YES_ACTIONS);
              * small cards ask Windows Hello on the PC and the phone's own
                check on the phone.

WHAT NO LEVEL DOES (CLAUDE.md, rules 3 and 4). No level removes the card for
paying, sending, posting, deleting, adding code, or changing an account or a
security setting, or anything approved with Windows Hello or a fingerprint.
Minimal touches ONE thing, the everyday home devices, which already take no
Windows Hello and keep their card for locks, doors, alarms and covers.

THE SETTINGS FILE IS NEVER REWRITTEN BY A LEVEL. A level is laid over the
owner's own lines (the shape Lockdown has), so going back to Moderate puts
everything back exactly as it was.

FLEXIBLE: a choice the owner makes on one item while a level is on (What asks
first: "Ask me first" on or off, or the lights switch) wins over the level for
that item, until the level is changed. Loosening an item still takes its own
card, as before. Web searches, trusted mode, plug-in starts, two yeses and
Windows Hello on small cards have no per-item switch: choose Moderate.

DIRECTION. Raising the level (more asking) is at once, no card, from either
app or by chat or voice. Lowering it, from either app or by chat or voice, is
ONE card of the existing loosening action (jarvis_asks_first.LOOSEN_ACTION, so
Windows Hello on the PC or the phone's own fingerprint), refused while
Lockdown is on.

THE PHONE (the owner's pick of 2026-12-27). At Maximum the phone asks its own
check on every card this PC would ask Windows Hello for: its small and
card-only skips are off. The PC says the level in /api/version
(capabilities.security_level) and in a `security_level` event, and
jarvis_owner_check holds a phone's own key to the same rule.

KEPT in security_level.json in the Jarvis settings folder: {"level", "items":
{"<item>": "ask"|"allow"}, "changed"}. No file: moderate. A file that cannot
be read, or holds anything else: MAXIMUM (fails closed), and the page says why.

Standard library only. Nothing here opens a socket.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Optional

#: The pseudo-action on POST /api/asks_first/tier.
NAME = "security_level"

MINIMAL = "minimal"
MODERATE = "moderate"
MAXIMUM = "maximum"
#: In order: each one asks more than the one before it.
LEVELS = (MINIMAL, MODERATE, MAXIMUM)
LABELS = {MINIMAL: "Minimal", MODERATE: "Moderate", MAXIMUM: "Maximum"}

#: The settings-file actions Maximum makes ask: every one "What asks first"
#: can let go ahead (jarvis_asks_first.LOOSE) and the named-site browser line.
#: Written out here so the framework's every tier lookup needs no other
#: module; backend/test_security_level.py holds it equal to LOOSE.
COVERED_ACTIONS = frozenset({
    "calendar_read", "email_read", "notes_search", "home_read",
    "append_obsidian_daily", "append_logseq_journal", "create_joplin_note",
    "read_files_readonly", "read_joplin_note", "read_logseq_page",
    "create_logseq_page", "power_manage", "github_inspect",
    "phone_everyday", "phone_screen_read", "computer_read_named",
    "browser_read_named",
})

#: What takes two yeses on Maximum: sending, paying, deleting, and adding
#: something to Atlas.
TWO_YES_ACTIONS = frozenset({
    "send_email", "tidy_inbox",
    "spend_money", "purchase_approve", "payments_enable", "browser_pay_saved_card",
    "delete_file", "delete_calendar_event", "delete_joplin_note",
    "delete_logseq_page", "github_merge_pr",
    "modify_own_code", "skill_market_fetch", "enable_reading_tool", "connect_mail",
})

#: The item names for the two choices that are not settings-file lines.
LIGHTS = "lights"
APP_NOTES = "app_notes"

TITLE = "Security level"
DETAIL = ("How much Atlas asks before it acts. At every level, sending, paying, deleting, "
          "adding a skill or plug-in and changing an account still need your yes. Raising "
          "the level happens at once. Lowering it needs one approval card.")
SAYS = {
    MINIMAL: ("The fewest cards. Like Moderate, except that lights, plugs and fans you name "
              "switch without a card. Locks, doors and alarms still ask."),
    MODERATE: "The everyday default: your own settings, exactly as you have them.",
    MAXIMUM: ("Asks about almost everything. Reading your calendar, email, notes, files and "
              "home asks first, so the morning briefing and \"tell me when\" leave them out. "
              "Every web search and every light asks. Plug-ins ask at every start. Sending, "
              "paying, deleting and adding things take two yeses. Small cards ask for "
              "Windows Hello or your phone's fingerprint too. Trusted mode and full "
              "GitHub mode stay off."),
}
FLEXIBLE = ("You can still change one item in the list below. That choice stays until you "
            "change the level.")
ROW_NOTE = "Your security level is Maximum, so this asks you first."
RAISED = "Done. The security level is {label}."
ALREADY = "The security level is already {label}."
WAITING = "Waiting for your yes on the approval card, and Windows Hello, on your PC."
WAITING_PHONE = ("Waiting for your approval. Approve it on the PC with Windows Hello, or on "
                 "this phone with your fingerprint.")
BAD = "That is not a security level. Choose Minimal, Moderate or Maximum."
LOCKDOWN_NO_LOWER = ("Lockdown is on, so the security level cannot be lowered. Turn Lockdown "
                     "off first.")
NO_OWNER_CHECK = ("Your PC's Jarvis cannot ask Windows Hello itself yet, so the level cannot "
                  "be lowered. Run apply-patches.ps1 on the PC.")
CARD_ALREADY = "A card to lower the security level is already waiting - answer it first."
LAST_WORDS = {
    "lowered": "The security level was changed.",
    "denied": "You said no, so the security level did not change.",
    "timed_out": "Nobody answered the card, so the security level did not change.",
    "withdrawn": "The card was overtaken, so it changed nothing.",
    "refused": "The security level did not change.",
    "failed": "The security level could not be saved, so it did not change.",
}
_DAMAGED = ("The security level file on this PC could not be read, so Atlas is using "
            "Maximum. Choose a level to write it again.")

_FILE = threading.Lock()
_CACHE_LOCK = threading.Lock()
_CACHE: dict = {}
_LOCK = threading.Lock()
_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}}
_SWITCH = threading.Lock()


# ---------------------------------------------------------------------------
# The setting
# ---------------------------------------------------------------------------


def _config_dir() -> Path:
    try:
        import jarvis_framework as fw
        got = getattr(fw, "CONFIG_DIR", None)
        if got:
            return Path(got)
    except Exception:
        pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    return Path(os.path.expanduser(env)) if env else Path.home() / ".openjarvis"


def path() -> Path:
    """security_level.json in the Jarvis settings folder."""
    return _config_dir() / "security_level.json"


def setting() -> dict:
    """{"level", "items", "why"}. No file: moderate. Anything unreadable:
    maximum, and `why` says so."""
    p = path()
    broken = {"level": MAXIMUM, "items": {}, "why": _DAMAGED}
    try:
        st = os.stat(p)
    except FileNotFoundError:
        return {"level": MODERATE, "items": {}, "why": ""}
    except OSError:
        return broken
    key = (str(p), st.st_mtime_ns, st.st_size)
    with _CACHE_LOCK:
        if _CACHE.get("key") == key:
            v = _CACHE["value"]
            return dict(v, items=dict(v["items"]))
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        lvl = doc.get("level") if isinstance(doc, dict) else None
        items = doc.get("items", {}) if isinstance(doc, dict) else None
        if lvl not in LEVELS or not isinstance(items, dict) \
                or any(v not in ("ask", "allow") for v in items.values()):
            value = broken
        else:
            value = {"level": lvl, "items": items, "why": ""}
    except FileNotFoundError:
        return {"level": MODERATE, "items": {}, "why": ""}
    except Exception:
        value = broken
    with _CACHE_LOCK:
        _CACHE["key"] = key
        _CACHE["value"] = value
    return dict(value, items=dict(value["items"]))


def level() -> str:
    """The level now. Never raises; anything odd reads as maximum."""
    try:
        return setting()["level"]
    except Exception:
        return MAXIMUM


def _write(lvl: str, items: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps({"level": lvl, "items": items, "changed": time.time()}),
                   encoding="utf-8")
    os.replace(tmp, p)
    with _CACHE_LOCK:
        _CACHE.clear()


def set_level(lvl: str) -> None:
    """Write a new level. The choices made on single items end with the old
    level. Only request() lowers it, and only on an approved card."""
    if lvl not in LEVELS:
        raise ValueError(lvl)
    with _FILE:
        _write(lvl, {})


def note_choice(item: str, choice: str) -> None:
    """The owner chose "ask" or "allow" for one item (called by the writers
    in jarvis_asks_first). Kept only away from Moderate, where the owner's
    own settings already are the whole answer. Never raises."""
    if choice not in ("ask", "allow"):
        return
    try:
        with _FILE:
            st = setting()
            if st["level"] == MODERATE or st["why"]:
                return
            items = dict(st["items"])
            items[str(item)] = choice
            _write(st["level"], items)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# What the rest of Atlas asks
# ---------------------------------------------------------------------------


def maximum() -> bool:
    return level() == MAXIMUM


def forced_ask(item: str) -> bool:
    """Does Maximum make `item` ask (no choice of the owner's says otherwise)?"""
    try:
        st = setting()
    except Exception:
        return True
    if st["level"] != MAXIMUM:
        return False
    if item not in COVERED_ACTIONS and item != APP_NOTES:
        return False
    return st["items"].get(item) != "allow"


def level_tier(action: str, tier: str) -> str:
    """The tier this level leaves for `action` whose line says `tier`. Only
    ever stricter. jarvis_framework.action_tier() calls this on every lookup."""
    if tier in ("auto", "notify") and action in COVERED_ACTIONS and forced_ask(action):
        return "ask"
    return tier


def overlay(action: str, tier: str) -> str:
    """`tier` as the level and then Lockdown leave it: what
    jarvis_framework.action_tier() does, for a tier already read."""
    tier = level_tier(action, tier)
    try:
        import jarvis_asks_first
    except ImportError:
        return tier
    try:
        return str(jarvis_asks_first.lockdown_tier(action, tier))
    except Exception:
        return "ask" if tier in ("auto", "notify") else tier


def cover_gate(gate=None) -> bool:
    """Make the approval gate read the same tiers everything else reads.

    THE GAP THIS CLOSES (found 2026-12-27). jarvis_gate.check() reads the
    settings file's tier table itself (`_tiers`), not
    jarvis_framework.action_tier(). So a chat's own tool call whose line said
    "auto" went through with no card even under Lockdown (and would have under
    Maximum): only things that run by themselves stopped. This lays both over
    the gate's table. Only ever stricter; safe to call twice. True when the
    gate is covered."""
    if gate is None:
        try:
            import jarvis_gate as gate          # type: ignore
        except Exception:
            return False
    real = getattr(gate, "_tiers", None)
    if not callable(real):
        return False
    if getattr(real, "_jarvis_overlay", False):
        return True

    def tiers(framework=None):
        got = real(framework)
        return {a: overlay(a, t) for a, t in got.items()} if got else got

    tiers._jarvis_overlay = True
    gate._tiers = tiers
    return True


def lights(file_on: bool) -> bool:
    """Lights, plugs and fans without a card, given the owner's own switch."""
    try:
        st = setting()
    except Exception:
        return False
    mine = st["items"].get(LIGHTS)
    if st["level"] == MAXIMUM:
        return bool(file_on) and mine == "allow"
    if st["level"] == MINIMAL:
        return mine != "ask"
    return bool(file_on)


def two_yeses(action: str) -> bool:
    return action in TWO_YES_ACTIONS and maximum()


# ---------------------------------------------------------------------------
# What both apps show, and changing it
# ---------------------------------------------------------------------------


def status(*, here: bool = False) -> dict:
    """The "level" block of GET /api/asks_first."""
    st = setting()
    with _LOCK:
        waiting = dict(_STATE["pending"])
        last = dict(_STATE["last"]) or None
    now = st["level"]
    return {
        "level": now,
        "label": LABELS[now],
        "title": TITLE,
        "detail": DETAIL,
        "flexible": FLEXIBLE,
        "why": st["why"],
        "choices": [{"id": i, "label": LABELS[i], "says": SAYS[i], "current": i == now,
                     "lower": LEVELS.index(i) < LEVELS.index(now)} for i in LEVELS],
        "waiting": ({"level": waiting["level"],
                     "said": WAITING if here else WAITING_PHONE} if waiting else None),
        "last": last,
    }


def lower_card(old: str, new: str) -> str:
    """The card's words. They name no protected file (the gate would refuse
    the card: jarvis_asks_first.loosen_card says why)."""
    return "\n".join([
        f"Lower the security level from {LABELS[old]} to {LABELS[new]}?",
        "",
        f"{LABELS[new]}: {SAYS[new]}",
        "",
        "Sending, paying, deleting, adding a skill or plug-in and changing an account still "
        "need your yes.",
        "",
        "Approving it needs Windows Hello on this PC, or your phone's fingerprint. You can "
        "raise the level again at any time, and that is instant.",
        "",
        "If you did not just do this, say no.",
        "",
        f"If you say no: nothing changes - the level stays {LABELS[old]}.",
    ])


def _finish(pid: str, outcome: str, why: str = "") -> None:
    with _LOCK:
        if _STATE["pending"].get("id") == pid:
            _STATE["pending"].clear()
        _STATE["withdrawn"].discard(pid)
        if _STATE["latest"].get("id") not in (None, pid):
            return
        _STATE["last"].clear()
        _STATE["last"].update(outcome=outcome, why=why, at=time.time(),
                              message=LAST_WORDS.get(outcome, ""))
    _audit("security_level.card", {"outcome": outcome})


def _audit(event: str, detail: dict) -> None:
    try:
        import jarvis_framework as fw
        fw.audit_log(event, detail)
    except Exception:
        pass


def _decide(pid: str, old: str, new: str, gate: Callable, tier_of: Callable) -> None:
    import jarvis_asks_first as AF
    card = lower_card(old, new)
    detail = {"text": card, "what": f"lower the security level to {LABELS[new]}",
              "setting": "security level", "to": new, "leaves_this_pc": False}
    try:
        v = gate(AF.LOOSEN_ACTION, detail, card)
    except Exception as exc:
        return _finish(pid, "refused", f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    outcome = getattr(v, "outcome", None)
    if vtier != "ask" or tier_of(AF.LOOSEN_ACTION) != "ask":
        return _finish(pid, "refused", f"the gate answered at tier {vtier!r}, which is not a "
                                       f"person saying yes")
    if not AF._person_said_yes(v):
        if outcome in ("denied", "timed_out"):
            return _finish(pid, outcome)
        return _finish(pid, "refused", str(getattr(v, "reason", "refused"))[:200])
    with _SWITCH:
        with _LOCK:
            withdrawn = pid in _STATE["withdrawn"]
        if withdrawn or level() != old:
            return _finish(pid, "withdrawn")
        try:
            set_level(new)
        except Exception as exc:
            return _finish(pid, "failed", type(exc).__name__)
    _audit("security_level.changed", {"from": old, "to": new})
    _finish(pid, "lowered")
    _publish(new)


def _publish(level_now: str) -> None:
    """A doorbell for both apps: {"level": str}, never anything else."""
    try:
        import jarvis_events
        jarvis_events.BUS.publish("security_level", {"level": str(level_now)})
    except Exception:
        pass


def withdraw_card() -> None:
    """A waiting card to lower the level is overtaken."""
    with _LOCK:
        p = _STATE["pending"]
        if p:
            _STATE["withdrawn"].add(p["id"])
            p.clear()


def raise_to(new: str) -> dict:
    """Make Atlas ask more: at once, never a card. {"ok", "changed",
    "message"}. Ends what the owner had opened that the new level does not
    allow, and withdraws waiting cards that would loosen something."""
    with _SWITCH:
        now = setting()
        if now["level"] == new and not now["why"]:
            withdraw_card()
            return {"ok": True, "changed": False, "message": ALREADY.format(label=LABELS[new])}
        withdraw_card()
        set_level(new)
    _audit("security_level.changed", {"from": now["level"], "to": new})
    _publish(new)
    try:
        import jarvis_asks_first as AF
        AF.withdraw_loosening_cards()
    except Exception:
        pass
    if new == MAXIMUM:
        try:
            import jarvis_trusted
            jarvis_trusted.stop()
        except Exception:
            pass
    return {"ok": True, "changed": True, "message": RAISED.format(label=LABELS[new])}


def request(new, *, peer=None, local=None, gate: Callable, tier_of: Callable,
            spawn: Callable, armed: Callable[[], bool], lockdown: Callable[[], bool],
            here: bool) -> tuple:
    """Change the level. (code, body). The dependencies are jarvis_asks_first's
    own, injected so the suite can run with no gate and no card."""
    if new not in LEVELS:
        return 400, {"ok": False, "error": BAD}
    now = setting()
    lower = LEVELS.index(new) < LEVELS.index(now["level"])
    if not lower:
        try:
            out = raise_to(new)
        except Exception as exc:
            return 500, {"ok": False, "error": f"could not save it ({type(exc).__name__})"}
        return 200, out
    old = now["level"]
    if lockdown():
        return 409, {"ok": False, "error": LOCKDOWN_NO_LOWER, "lockdown": True}
    if not armed():
        return 503, {"ok": False, "error": NO_OWNER_CHECK}
    import jarvis_asks_first as AF
    t = tier_of(AF.LOOSEN_ACTION)
    if t != "ask":
        return 503, {"ok": False, "error": (
            f"{AF.LOOSEN_ACTION} is tier {t!r} in your settings file; lowering the level needs "
            f"a person to say yes, so it must be 'ask'")}
    with _LOCK:
        if _STATE["pending"]:
            return 409, {"ok": False, "error": CARD_ALREADY}
        pid = uuid.uuid4().hex
        _STATE["pending"].update(id=pid, level=new, since=time.time())
        _STATE["latest"]["id"] = pid
    try:
        spawn(lambda: _decide(pid, old, new, gate, tier_of))
    except Exception:
        with _LOCK:
            _STATE["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True,
                 "message": WAITING if here else WAITING_PHONE}


def _reset_for_tests() -> None:
    with _LOCK:
        for v in _STATE.values():
            v.clear()
    with _CACHE_LOCK:
        _CACHE.clear()
