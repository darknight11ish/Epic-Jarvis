"""jarvis_checkin_list.py - check-ins you write yourself (the owner's 2026-12-12
choice, the first build from the competitive audit).

NEW MODULE, shipped whole. Its route, /api/checkin-list, is added by the ready
plug-in `checkin-list` (plugins/ready/checkin-list/plugin.json), so no patch is
needed. The chat sentences reach it through jarvis_schedule's seam
(`checkin_list_phrase_*`), and the heartbeat runs it from
`jarvis_initiative.Engine._attach_jobs_ticker`.

WHAT IT IS, IN PLAIN WORDS
A short list, in your own words, of things you want Atlas to keep an eye on:
"email from Sam", "new email", "my habits", "approval cards waiting". Every few
hours (you pick how often) Atlas looks at the ones it knows how to check, and
if one of them came up it leaves a note in Atlas's inbox, which both apps
already show. If phone updates are on, your phone also gets one fixed line,
"Atlas has a check-in for you", with nothing from the note in it.

WHAT IT CAN CHECK (decided in code, never by the AI model)
  * mail_from - "email from Sam", "messages from the school", "anything from
                Dana": the From line of your newest unread emails (at most 5,
                with PEEK, so nothing is marked as read; no subject or text).
                It says so when a NEW matching name shows up.
  * new_mail  - "new email", "unread email", "my inbox": the unread count went
                up since the last look (the number only).
  * habits    - "my habits": after 6 in the evening, active habits you have not
                ticked today. Once a day at most.
  * cards     - "approval cards", "anything waiting for my approval": more
                cards are waiting than at the last look.
  * anything else is SAVED and LISTED, and the list says plainly that Atlas
    cannot check it yet. Nothing pretends.

WHAT IT DELIBERATELY DOES NOT DO
  * It starts OFF. Turning it ON raises ONE `change_own_config` approval card;
    turning it OFF is at once. Adding or removing an item, or changing how
    often it looks, changes nothing it may read, so those are at once too.
  * It pauses during your quiet hours (Settings -> Notifications) and while
    Lockdown is on. A pause does not count as a look, so it looks soon after.
  * It sends nothing anywhere and nothing goes to the AI model. The heartbeat's
    doorbell carries a COUNT, never the note, and the phone line is fixed.
  * It never acts on what it finds. It only tells you.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import importlib
import json
import os
import re
import threading
import time
import uuid
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

ROUTE = "/api/checkin-list"
ACTION = "change_own_config"
EMAIL_ACTION = "email_read"
CHECK_NAME = "check-in list"
MAX_ITEMS = 12
MAX_TEXT = 80
MAX_FINDINGS = 5
SENDERS_NEWEST = 5
EVERY_CHOICES = (1, 2, 3, 4, 6, 8, 12, 24)
DEFAULT_EVERY = 6
HABITS_AFTER_HOUR = 18

KINDS = ("mail_from", "new_mail", "habits", "cards", "unknown")
#: What each kind does, in the words both apps show beside an item.
WHAT = {
    "mail_from": "Atlas checks who your newest unread emails are from.",
    "new_mail": "Atlas checks whether you have more unread email.",
    "habits": "Atlas checks, after 6 pm, for habits not ticked today.",
    "cards": "Atlas checks for more approval cards waiting.",
    "unknown": "Atlas can't check this yet. It is saved, but nothing reads it.",
}

CARD_FMT = "\n".join([
    "Let Atlas look at your check-in list every {every}?",
    "",
    "Atlas would look at the things on your list it knows how to check: who your "
    "newest unread emails are from (the From line only, nothing marked as read), "
    "your habits, and approval cards waiting. If one comes up, Atlas leaves a note "
    "in its inbox, and your phone gets a fixed \"Atlas has a check-in for you\" if "
    "phone updates are on. It pauses in your quiet hours and during Lockdown. "
    "Nothing leaves this PC and nothing goes to the AI model.",
    "",
    "If you did not just do this, say no.",
    "",
    "If you say no: nothing changes.",
])
LAST_WORDS = {
    "enabled": "You approved the card, so your check-in list is on.",
    "denied": "The card was turned down, so nothing changed.",
    "timed_out": "Nobody answered the card in time, so nothing changed.",
    "refused": "Your PC's settings do not let this be approved, so nothing changed.",
    "withdrawn": "You turned it off while the card waited, so approving it changed nothing.",
    "failed": "It was approved, but the setting could not be saved, so nothing changed.",
}


# --------------------------------------------------------------------------
#   The settings file
# --------------------------------------------------------------------------

def _config_dir():
    from pathlib import Path
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def settings_path():
    return _config_dir() / "checkin_list.json"


_FILE_LOCK = threading.RLock()


def _clean(text, cap: int = MAX_TEXT) -> str:
    t = re.sub(r"[\x00-\x1f\x7f]+", " ", str(text or ""))
    t = " ".join(t.split()).strip(" .!?")
    return t[:cap].rstrip()


def _default() -> dict:
    return {"enabled": False, "every_hours": DEFAULT_EVERY, "items": [],
            "last_run": 0.0, "seen": {}}


def load() -> dict:
    """The whole file, tidied. Off unless the file says `true`; a damaged or
    unreadable file reads as off with an empty list."""
    out = _default()
    try:
        doc = json.loads(settings_path().read_text(encoding="utf-8"))
    except Exception:
        return out
    if not isinstance(doc, dict):
        return out
    out["enabled"] = doc.get("enabled") is True
    every = doc.get("every_hours")
    if isinstance(every, int) and not isinstance(every, bool) and every in EVERY_CHOICES:
        out["every_hours"] = every
    items = []
    for row in doc.get("items") or ():
        if isinstance(row, dict):
            text = _clean(row.get("text"))
            iid = str(row.get("id") or "")[:32]
            if text and re.fullmatch(r"[0-9a-f]{6,32}", iid):
                items.append({"id": iid, "text": text})
    out["items"] = items[:MAX_ITEMS]
    try:
        out["last_run"] = max(0.0, float(doc.get("last_run") or 0.0))
    except (TypeError, ValueError):
        out["last_run"] = 0.0
    seen = doc.get("seen")
    out["seen"] = seen if isinstance(seen, dict) else {}
    return out


def _save(doc: dict) -> None:
    with _FILE_LOCK:
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(doc), encoding="utf-8")
        os.replace(tmp, p)


def _update(fn: Callable[[dict], None]) -> dict:
    with _FILE_LOCK:
        doc = load()
        fn(doc)
        _save(doc)
        return doc


def enabled() -> bool:
    return load()["enabled"]


def _write_enabled(on: bool) -> dict:
    def go(doc):
        doc["enabled"] = bool(on)
        if on:
            doc["last_run"] = 0.0        # look at the next beat, not hours later
    _update(go)
    return {"ok": True, "on": bool(on)}


def _audit(event: str, detail: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


def every_words(n: int) -> str:
    return "hour" if n == 1 else ("day" if n == 24 else f"{n} hours")


# --------------------------------------------------------------------------
#   What an item is (in code, never by a model)
# --------------------------------------------------------------------------

_P_MAIL_FROM = re.compile(
    r"(?:any\s+|new\s+|unread\s+)*(?:e-?mails?|mail|messages?|anything|something)"
    r"\s+from\s+(?P<who>.{2,60})")
_P_NEW_MAIL = re.compile(
    r"(?:any\s+|my\s+)?(?:new|unread)\s+(?:e-?mails?|mail|messages?)|(?:my\s+)?inbox"
    r"|(?:my\s+)?(?:e-?mails?|mail)")
_P_HABITS = re.compile(r"(?:my\s+)?habits?(?:\s+(?:not\s+done|left|today))?")
_P_CARDS = re.compile(
    r"(?:any\s+|new\s+|my\s+)?(?:approval\s+)?cards?(?:\s+waiting)?"
    r"|(?:any\s*thing|something)\s+waiting\s+for\s+(?:my\s+)?(?:approval|me)"
    r"|(?:any\s+)?approvals?(?:\s+waiting)?")


def classify(text: str) -> tuple:
    """(kind, who). `who` is the lower-case name for mail_from, else ''."""
    s = _clean(text).lower()
    s = re.sub(r"^(?:check\s+(?:for\s+)?|look\s+for\s+|watch\s+for\s+|tell\s+me\s+about\s+)",
               "", s)
    m = _P_MAIL_FROM.fullmatch(s)
    if m:
        who = m.group("who").strip(" \"'")
        who = re.sub(r"^(?:the\s+)", "", who) or who
        if len(who) >= 2:
            return "mail_from", who
    if _P_NEW_MAIL.fullmatch(s):
        return "new_mail", ""
    if _P_HABITS.fullmatch(s):
        return "habits", ""
    if _P_CARDS.fullmatch(s):
        return "cards", ""
    return "unknown", ""


def _item_view(row: dict) -> dict:
    kind, _who = classify(row["text"])
    return {"id": row["id"], "text": row["text"], "kind": kind,
            "can_check": kind != "unknown", "what": WHAT[kind]}


def add_item(text) -> tuple:
    t = _clean(text)
    if not t:
        return 400, {"ok": False, "error": "say what to check, in a few words"}
    if len(str(text or "").strip()) > 200:
        return 400, {"ok": False, "error": f"keep it to {MAX_TEXT} characters"}
    box = {}

    def go(doc):
        if any(r["text"].lower() == t.lower() for r in doc["items"]):
            box["dup"] = True
            return
        if len(doc["items"]) >= MAX_ITEMS:
            box["full"] = True
            return
        doc["items"].append({"id": uuid.uuid4().hex[:12], "text": t})
    _update(go)
    if box.get("full"):
        return 409, {"ok": False, "error": f"the list is full ({MAX_ITEMS} items); remove one first"}
    kind, _ = classify(t)
    if box.get("dup"):
        return 200, dict(ok=True, checkin_list=status(), message=f"\"{t}\" is already on your check-in list.")
    tail = ("" if kind != "unknown" else
            " Atlas can't check that one yet, so it is saved but nothing reads it.")
    off = "" if enabled() else " The list is off, so nothing is checked until you turn it on."
    return 200, dict(ok=True, checkin_list=status(),
                     message=f"Added \"{t}\" to your check-in list.{tail}{off}")


def remove_item(key) -> tuple:
    k = _clean(key).lower()
    box = {}

    def go(doc):
        keep = []
        for r in doc["items"]:
            if not box and (r["id"] == str(key) or r["text"].lower() == k):
                box["gone"] = r["text"]
                doc["seen"].pop(r["id"], None)
                continue
            keep.append(r)
        doc["items"] = keep
    if k or key:
        _update(go)
    if not box:
        return 404, {"ok": False, "error": "that is not on your check-in list"}
    return 200, dict(ok=True, checkin_list=status(),
                     message=f"Took \"{box['gone']}\" off your check-in list.")


def set_every(hours) -> tuple:
    try:
        n = int(hours)
    except (TypeError, ValueError):
        n = -1
    if isinstance(hours, bool) or n not in EVERY_CHOICES:
        return 400, {"ok": False, "error": "pick one of: " + ", ".join(
            every_words(x) for x in EVERY_CHOICES)}
    _update(lambda doc: doc.__setitem__("every_hours", n))
    return 200, dict(ok=True, checkin_list=status(),
                     message=f"Your check-in list is now looked at every {every_words(n)}.")


# --------------------------------------------------------------------------
#   Turning it on (one card) or off (at once)
# --------------------------------------------------------------------------

_LOCK = threading.Lock()
_SWITCH = threading.Lock()
_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}, "run": {}}


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _tier(action: str) -> str:
    try:
        return str(fw.action_tier(action)) if fw is not None else "unreadable"
    except Exception as exc:
        return f"unreadable ({type(exc).__name__})"


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-checkin-list-card", daemon=True).start()


def status() -> dict:
    doc = load()
    with _LOCK:
        waiting = bool(_STATE["pending"])
        last = dict(_STATE["last"]) or None
        run = dict(_STATE["run"]) or None
    return {"enabled": doc["enabled"], "every_hours": doc["every_hours"],
            "every_choices": list(EVERY_CHOICES), "max_items": MAX_ITEMS,
            "items": [_item_view(r) for r in doc["items"]],
            "last_run": doc["last_run"] or None, "last_look": run,
            "waiting": waiting, "last": last}


def _finish(pid: str, outcome: str, why: str = "") -> None:
    s = _STATE
    with _LOCK:
        if s["pending"].get("id") == pid:
            s["pending"].clear()
        s["withdrawn"].discard(pid)
        if s["latest"].get("id") not in (None, pid):
            return
        s["last"].clear()
        s["last"].update(outcome=outcome, why=why, at=time.time(),
                         message=LAST_WORDS.get(outcome, ""))
    _audit("checkin_list.card", {"outcome": outcome})


def _decide(pid: str, apply: Callable, gate: Callable, tier_of: Callable[[str], str]) -> None:
    card = CARD_FMT.format(every=every_words(load()["every_hours"]))
    detail = {"text": card, "what": "turn on your check-in list",
              "setting": "check-in list", "to": True}
    try:
        v = gate(ACTION, detail, card)
    except Exception as exc:
        return _finish(pid, "refused", f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    allowed = getattr(v, "allowed", False) is True
    outcome = getattr(v, "outcome", None)
    if outcome is None:
        outcome = "approved" if (allowed and vtier == "ask") else "refused"
    if vtier != "ask" or tier_of(ACTION) != "ask":
        return _finish(pid, "refused", f"the gate answered at tier {vtier!r}, not a person saying yes")
    if not (allowed and outcome == "approved"):
        if outcome in ("denied", "timed_out"):
            return _finish(pid, outcome)
        return _finish(pid, "refused", str(getattr(v, "reason", "refused"))[:200])
    with _SWITCH:
        with _LOCK:
            withdrawn = pid in _STATE["withdrawn"]
        if withdrawn:
            return _finish(pid, "withdrawn")
        try:
            out = apply(True) or {}
        except Exception as exc:
            return _finish(pid, "failed", type(exc).__name__)
        if out.get("ok") is False or out.get("on") is not True:
            return _finish(pid, "failed")
        _finish(pid, "enabled")


def request_enabled(enabled, *, gate: Optional[Callable] = None,
                    tier_of: Optional[Callable[[str], str]] = None,
                    spawn: Optional[Callable] = None, apply: Optional[Callable] = None) -> tuple:
    """THE ONE door for the switch: the route, Settings, chat and Live all call
    it. Returns (code, body). OFF is at once; ON is ONE approval card."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    apply = apply or _write_enabled
    s = _STATE
    if not isinstance(enabled, bool):
        return 400, {"ok": False, "error": 'need {"enabled": true|false}'}
    if not enabled:
        with _SWITCH:
            with _LOCK:
                if s["pending"]:
                    s["withdrawn"].add(s["pending"]["id"])
                    s["pending"].clear()
            try:
                apply(False)
            except Exception as exc:
                return 500, {"ok": False, "error": f"could not save the setting ({type(exc).__name__})"}
        _audit("checkin_list.off", {})
        return 200, dict(ok=True, checkin_list=status(), waiting=False,
                         message="Done - your check-in list is off. Your items are kept.")
    if enabled_now():
        return 200, dict(ok=True, checkin_list=status(), waiting=False,
                         message="Your check-in list is already on.")
    tier = tier_of(ACTION)
    if tier != "ask":
        return 503, {"ok": False, "error": (
            f"{ACTION} is tier {tier!r} in jarvis-framework.toml; this needs a person to say "
            f"yes, so it must be 'ask'")}
    with _LOCK:
        pid = None if s["pending"] else uuid.uuid4().hex
        if pid is not None:
            s["pending"].update(id=pid, since=time.time())
            s["latest"]["id"] = pid
    if pid is None:
        return 202, dict(ok=True, checkin_list=status(), waiting=True,
                         message="A card to turn this on is already waiting for your approval.")
    try:
        spawn(lambda: _decide(pid, apply, gate, tier_of))
    except Exception:
        with _LOCK:
            s["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, dict(ok=True, checkin_list=status(), waiting=True,
                     message="Waiting for your approval on a card, on your PC or phone.")


def enabled_now() -> bool:
    return enabled()


# --------------------------------------------------------------------------
#   Looking (the heartbeat calls tick(); "run it now" calls run_now())
# --------------------------------------------------------------------------

def _mod(name: str):
    try:
        return importlib.import_module(name)
    except Exception:
        return None


def _minutes(hhmm: str) -> Optional[int]:
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", str(hhmm or ""))
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def in_quiet_hours(now: Optional[_dt.datetime] = None, prefs: Optional[dict] = None) -> bool:
    """Your own quiet hours (Settings -> Notifications). Off unless switched on."""
    if prefs is None:
        np = _mod("jarvis_notify_prefs")
        try:
            prefs = np.read() if np is not None else {}
        except Exception:
            prefs = {}
    if not (prefs or {}).get("quiet_enabled"):
        return False
    a, b = _minutes(prefs.get("quiet_start")), _minutes(prefs.get("quiet_end"))
    if a is None or b is None or a == b:
        return False
    now = now or _dt.datetime.now()
    t = now.hour * 60 + now.minute
    return (a <= t < b) if a < b else (t >= a or t < b)


def lockdown_on() -> bool:
    af = _mod("jarvis_asks_first")
    try:
        return bool(af.lockdown_on()) if af is not None else False
    except Exception:
        return True           # unreadable counts as on: pausing is the safe side


def _read_senders() -> dict:
    """{"ok", "count", "senders"} over every mail account. From lines only,
    PEEK - except for an account with email rules, which needs the subject and
    a short preview to apply them (jarvis_mail_rules; the model on this PC)."""
    mail = _mod("jarvis_email")
    if mail is None:
        return {"ok": False, "why": "email is not set up on this PC"}
    try:
        import jarvis_mail_accounts as acc
        import jarvis_mail_rules as rules
    except ImportError:
        acc = rules = None
    listed = acc.accounts() if acc is not None else []
    if len(listed) < 2 and not (listed and rules and rules.rules_for(listed[0].id)):
        return _read_one(mail, rules, "", "")
    count, senders, why = 0, [], ""
    read_any = False
    for a in listed:
        got = _read_one(mail, rules, "" if a.id == "main" else a.id,
                        a.name if len(listed) > 1 else "")
        if not got.get("ok"):
            why = got.get("why", "")
            continue
        read_any = True
        count += got["count"]
        senders += got["senders"]
    if not read_any:
        return {"ok": False, "why": why or "email's settings on this PC need a look"}
    return {"ok": True, "count": count, "senders": senders}


def _read_one(mail, rules, account: str, label: str) -> dict:
    try:
        ruled = bool(rules and rules.rules_for(account or "main"))
        p = (mail.plan(mail._MAX_MESSAGES if ruled else 1, unread_only=True, account=account)
             if account or ruled else mail.plan(1, unread_only=True))
        if not p.configured:
            return {"ok": False, "why": "email's settings on this PC need a look"}
        whose = f" in your {label} account" if label else ""
        what = ("the sender, subject and a short preview of your unread emails, to apply "
                "your email rules," if ruled else
                f"the From line only of your newest {SENDERS_NEWEST} unread emails")
        text = (f"Atlas would like to read {what}{whose} for your check-in list (with PEEK, "
                "so nothing is marked as read)"
                + ("." if ruled else " - no subject or text is read."))
        v = _gate(EMAIL_ACTION, {"text": text, "for": "your check-in list"}, text)
        if getattr(v, "allowed", False) is not True:
            return {"ok": False, "why": "the approval gate did not let the email read run"}
        out = mail.senders(p, approved=True, newest=SENDERS_NEWEST)
        hidden, kept_names = 0, None
        if ruled and isinstance(out, dict) and out.get("ok"):
            got = mail.run(p, approved=True)
            if got.get("ok"):
                sorted_ = rules.apply(account or "main", got.get("messages") or [])
                hidden = sorted_["hidden"]
                kept_names = [mail.sender_name(("From: " + str(m.get("from") or "")).encode())
                              for m in sorted_["kept"]][:SENDERS_NEWEST]
    except Exception as exc:
        return {"ok": False, "why": f"the mail read failed ({type(exc).__name__})"}
    if not isinstance(out, dict) or not out.get("ok"):
        return {"ok": False, "why": "the mail server did not answer"}
    found = kept_names if kept_names is not None else (out.get("senders") or [])
    names = [_clean(x, 60) for x in found if isinstance(x, str)]
    names = [f"{n} ({label})" if label else n for n in names if n]
    return {"ok": True, "count": max(0, int(out.get("count") or 0) - hidden), "senders": names}


def _read_cards() -> Optional[int]:
    g = _mod("jarvis_gate")
    try:
        return len(g.pending()) if g is not None else None
    except Exception:
        return None


def _read_habits_left(today: str) -> Optional[list]:
    h = _mod("jarvis_habits")
    try:
        rows = h.list_habits(1) if h is not None else None
    except Exception:
        return None
    if rows is None:
        return None
    return [_clean(r.get("text"), 40) for r in rows
            if isinstance(r, dict) and r.get("active") and str(r.get("last_tick") or "") != today]


def _h(s: str) -> str:
    return hashlib.sha256(s.lower().encode("utf-8")).hexdigest()[:16]


def look(*, now: Optional[_dt.datetime] = None, readers: Optional[dict] = None) -> dict:
    """One look at every checkable item. Returns {"findings": [str], "notes": [str]}
    and saves what was seen, so the same thing is not reported twice.

    `readers` lets a test drive it with no mailbox, gate or habit store:
    {"senders": fn() -> dict, "cards": fn() -> int|None, "habits": fn(day) -> list|None}.
    """
    readers = readers or {}
    now = now or _dt.datetime.now()
    today = now.date().isoformat()
    doc = load()
    findings, notes = [], []
    rows = [(r, classify(r["text"])) for r in doc["items"]]
    kinds = {k for _, (k, _) in rows}
    mail = None
    if kinds & {"mail_from", "new_mail"}:
        mail = (readers.get("senders") or _read_senders)()
        if not mail.get("ok"):
            notes.append("Email not read: " + str(mail.get("why") or "it did not work") + ".")
    cards = (readers.get("cards") or _read_cards)() if "cards" in kinds else None
    left = None
    if "habits" in kinds and now.hour >= HABITS_AFTER_HOUR:
        left = (readers.get("habits") or _read_habits_left)(today)
    seen = dict(doc["seen"])
    for row, (kind, who) in rows:
        mark = seen.get(row["id"]) if isinstance(seen.get(row["id"]), dict) else {}
        if kind == "mail_from" and mail and mail.get("ok"):
            match = [n for n in mail["senders"] if who in n.lower()]
            fresh = [n for n in match if _h(n) not in set(mark.get("names") or [])]
            if fresh:
                findings.append(f"Check-in \"{row['text']}\": new unread email from "
                                + ", ".join(fresh[:3]) + ".")
            seen[row["id"]] = {"names": [_h(n) for n in match][:SENDERS_NEWEST]}
        elif kind == "new_mail" and mail and mail.get("ok"):
            n, before = int(mail["count"]), int(mark.get("count") or 0)
            if n > before:
                findings.append(f"Check-in \"{row['text']}\": you have {n} unread "
                                f"email{'s' if n != 1 else ''} ({n - before} new since the last look).")
            seen[row["id"]] = {"count": n}
        elif kind == "cards" and cards is not None:
            before = int(mark.get("count") or 0)
            if cards > before:
                findings.append(f"Check-in \"{row['text']}\": {cards} approval "
                                f"card{'s are' if cards != 1 else ' is'} waiting for you.")
            seen[row["id"]] = {"count": cards}
        elif kind == "habits" and left is not None:
            if left and mark.get("day") != today:
                findings.append(f"Check-in \"{row['text']}\": not ticked yet today: "
                                + ", ".join(left[:4]) + ("" if len(left) <= 4 else ", and more") + ".")
                seen[row["id"]] = {"day": today}
    _update(lambda d: d.__setitem__("seen", {k: v for k, v in seen.items()
                                             if any(r["id"] == k for r in d["items"])}))
    return {"findings": findings[:MAX_FINDINGS], "notes": notes}


def _remember_run(result: dict, why: str) -> None:
    with _LOCK:
        _STATE["run"].clear()
        _STATE["run"].update(at=time.time(), found=len(result.get("findings") or []),
                             notes=list(result.get("notes") or []), why=why)


def tick(*, now: Optional[_dt.datetime] = None, readers: Optional[dict] = None,
         push: Optional[Callable[[str], None]] = None):
    """The heartbeat's call. Returns findings for the inbox, or None.

    Skips (without counting as a look) while off, in quiet hours or during
    Lockdown, and runs only once `every_hours` have passed since the last look.
    """
    doc = load()
    if not doc["enabled"] or not doc["items"]:
        return None
    if in_quiet_hours(now) or lockdown_on():
        return None
    clock = time.time() if now is None else now.timestamp()
    if doc["last_run"] and clock - doc["last_run"] < doc["every_hours"] * 3600 - 60:
        return None
    _update(lambda d: d.__setitem__("last_run", clock))
    result = look(now=now, readers=readers)
    _remember_run(result, "scheduled")
    found = result["findings"]
    if not found:
        return None
    try:
        (push or _push)("checkin")
    except Exception:
        pass
    return [{"level": "info", "check": CHECK_NAME, "message": m} for m in found]


def _push(kind: str) -> None:
    pu = _mod("jarvis_phone_updates")
    if pu is not None:
        pu.notify(kind)


def run_now(*, readers: Optional[dict] = None) -> tuple:
    """"Check my check-in list now": works while the list is off too, because you
    just asked; it still never runs during Lockdown. The answer is shown to you
    here, so nothing is filed in the inbox."""
    doc = load()
    if not doc["items"]:
        return 200, dict(ok=True, checkin_list=status(), findings=[],
                         message="Your check-in list is empty. Say \"add email from Sam to my "
                                 "check-in list\" to start.")
    if lockdown_on():
        return 200, dict(ok=True, checkin_list=status(), findings=[],
                         message="Lockdown is on, so Atlas is not checking anything right now.")
    result = look(readers=readers)
    _remember_run(result, "asked")
    found, notes = result["findings"], result["notes"]
    if found:
        msg = "From your check-in list:\n" + "\n".join("- " + f for f in found)
    else:
        msg = "Nothing new on your check-in list."
    if notes:
        msg += "\n" + " ".join(notes)
    if not any(_item_view(r)["can_check"] for r in doc["items"]):
        msg = "Atlas can't check anything on your list yet. " + WHAT["mail_from"]
    return 200, dict(ok=True, checkin_list=status(), findings=found, message=msg)


def list_words() -> str:
    st = status()
    if not st["items"]:
        lead = "Your check-in list is empty."
    else:
        lead = "Your check-in list:\n" + "\n".join(
            f"- {i['text']}" + ("" if i["can_check"] else " (Atlas can't check this yet)")
            for i in st["items"])
    state = (f"It is on, and Atlas looks every {every_words(st['every_hours'])}."
             if st["enabled"] else "It is off.")
    return lead + "\n" + state


def _reset_for_tests() -> None:
    with _LOCK:
        for v in _STATE.values():
            v.clear()


# --------------------------------------------------------------------------
#   The route (both apps' Settings)
# --------------------------------------------------------------------------

def handle_get() -> tuple:
    return 200, {"ok": True, "checkin_list": status()}


def handle_post(body) -> tuple:
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "send a JSON object"}
    if "enabled" in body:
        return request_enabled(body.get("enabled"))
    if "every_hours" in body:
        return set_every(body.get("every_hours"))
    if "add" in body:
        return add_item(body.get("add"))
    if "remove" in body:
        return remove_item(body.get("remove"))
    if body.get("run") is True:
        return run_now()
    return 400, {"ok": False, "error": "send one change: on or off, how often, something to add "
                                       "or remove, or check now"}


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap do_GET/do_POST so this module answers /api/checkin-list. The shape
    jarvis_lock_card.install uses; the ready plug-in checkin-list names this
    module, so no patch is needed."""
    import json as _json
    from urllib.parse import urlsplit
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_checkin_list", False):
        return "checkin-list    check-ins you write yourself (already on)"

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:                                  # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != ROUTE:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get()
        except Exception as exc:                           # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != ROUTE:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = _json.loads(read_body(self) or b"{}")
        except Exception:                                  # noqa: BLE001
            body = None
        try:
            code, out = handle_post(body)
        except Exception as exc:                           # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_checkin_list = True      # type: ignore[attr-defined]
    do_POST._jarvis_checkin_list = True     # type: ignore[attr-defined]
    handler_cls.do_GET, handler_cls.do_POST = do_GET, do_POST
    return "checkin-list    check-ins you write yourself (GET/POST /api/checkin-list)"


# --------------------------------------------------------------------------
#   Chat sentences (whole-match; reached through the scheduler's seam)
# --------------------------------------------------------------------------

_LIST = r"(?:my\s+|the\s+)?check[\s-]?in\s+list"
_NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "six": 6, "eight": 8, "twelve": 12,
         "an": 1, "a": 1, "twenty four": 24, "twenty-four": 24}
_P_ADD = re.compile(r"(?:add|put)\s+(?P<t>.{2,80}?)\s+(?:to|on)\s+" + _LIST)
_P_REMOVE = re.compile(r"(?:remove|delete|take)\s+(?P<t>.{2,80}?)\s+(?:from|off)\s+(?:of\s+)?" + _LIST)
_P_SHOW = re.compile(r"(?:what(?:'s|\s+is)\s+on|show(?:\s+me)?|list|read(?:\s+me)?)\s+" + _LIST)
_P_RUN = re.compile(r"(?:run|check)\s+" + _LIST + r"(?:\s+now)?")
_P_EVERY = re.compile(r"(?:check\s+in|look\s+at\s+" + _LIST + r"|run\s+" + _LIST + r"|check\s+"
                      + _LIST + r")\s+(?:every|once\s+every)\s+(?P<n>\d{1,2}|[a-z-]+(?:\s+four)?)"
                      r"\s*(?:hours?|hrs?)|(?:check\s+in|check\s+" + _LIST + r")\s+once\s+a\s+day")
_P_STATUS = re.compile(r"is\s+" + _LIST + r"\s+on")


def parse_phrase(sentence: str):
    s = str(sentence or "").strip().lower().rstrip(".!?")
    if not s or len(s) > 120 or not re.search(r"check[\s-]?in", s):
        return None
    m = _P_ADD.fullmatch(s)
    if m:
        return "add", {"text": m.group("t").strip(" \"'")}
    m = _P_REMOVE.fullmatch(s)
    if m:
        return "remove", {"text": m.group("t").strip(" \"'")}
    if _P_SHOW.fullmatch(s):
        return "show", {}
    if _P_RUN.fullmatch(s):
        return "run", {}
    if _P_STATUS.fullmatch(s):
        return "status", {}
    m = _P_EVERY.fullmatch(s)
    if m:
        raw = m.group("n")
        if raw is None:
            return "every", {"hours": 24}
        n = int(raw) if raw.isdigit() else _NUMW.get(raw)
        return ("every", {"hours": n}) if n else None
    return None


def run_phrase(kind: str, fields: dict) -> str:
    if kind == "add":
        code, body = add_item(fields.get("text"))
    elif kind == "remove":
        code, body = remove_item(fields.get("text"))
    elif kind == "every":
        code, body = set_every(fields.get("hours"))
    elif kind == "run":
        code, body = run_now()
    elif kind in ("show", "status"):
        return list_words()
    else:
        return "That did not work."
    return str(body.get("message") or body.get("error") or "That did not work.")
