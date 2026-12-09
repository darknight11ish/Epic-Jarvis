"""jarvis_cloud_lessons.py - keep a cloud answer as a saved lesson, so cloud use shrinks.

NEW MODULE, shipped whole (2026-12-08, the owner's "cloud answers that teach
Atlas" pick, idea 4 of research/new-ideas-2026-12-08.md).

WHAT IT IS FOR
When the local model could not answer well and the owner had allowed the
question to go to the cloud, the cloud's answer is normally thrown away after it
is shown. With this switched ON, a cleaned copy of the question and the answer
is kept on THIS PC as a "lesson". The next time a very similar question comes
up, the lesson can be offered to the local model as a reference, so the cloud is
needed less and less. That is the whole idea: cloud use should shrink.

OFF BY DEFAULT, ITS OWN SWITCH
`cloud-lessons.json` in the settings folder says `{"on": true}` only when the
owner turned it on. Absent, unreadable or anything else reads as OFF (the same
fail-closed shape `jarvis_presets.escalate_on` keeps). Turning it ON raises ONE
`change_own_config` card whose words say exactly what is kept and what never
is; turning it OFF is instant. Separate from the cloud-escalation switch: you
can have either without the other.

WHAT IS NEVER KEPT
  * Anything from a private chat (`jarvis_private_chat.is_private`).
  * Anything from a conversation that took in outside text (web page, email,
    document) - `conversation_tainted` - because the answer may carry it.
  * A question on a sensitive topic (passwords, money and bank details, health,
    identity numbers): it is refused whole, not cleaned.
  * Emails, phone numbers, web addresses, Windows user paths, IP addresses,
    long number runs and key-looking strings are REPLACED by a marker before
    anything is written; the marker count is shown with the lesson.

WHAT THIS MODULE DOES NOT DO
It sends nothing anywhere. It does not call the cloud, does not change the
router and does not decide when a question escalates; the cloud dial owns that.
It is called AFTER a cloud answer, by whoever sent it: `record(...)`. And it is
READ later by `lookup(...)`, whose result is a hint for the local model, never a
command and never a fact about the owner (learning reads only the owner's own
words, so a lesson is not fed to the fact learner).

Standard library only. No I/O at import. Nothing here raises into a chat turn.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Callable, Optional

SWITCH_FILE = "cloud-lessons.json"
STORE_FILE = "cloud-lessons-store.json"

MAX_LESSONS = 200
MAX_QUESTION_CHARS = 400
MAX_ANSWER_CHARS = 2000
MIN_ANSWER_CHARS = 20
#: How alike two questions must be (shared meaningful words / all of them).
MATCH_THRESHOLD = 0.75
MIN_MATCH_WORDS = 3

CHANGE_ACTION = "change_own_config"


# ---------------------------------------------------------------------------
#   Files
# ---------------------------------------------------------------------------

def _config_dir() -> Path:
    try:
        import jarvis_presets as P
        return Path(P._config_dir())
    except Exception:                                       # noqa: BLE001
        env = os.environ.get("OPENJARVIS_CONFIG_DIR")
        return Path(os.path.expanduser(env)) if env else (
            Path(os.path.expanduser("~")) / ".openjarvis")


def _write_json(path: Path, doc) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
        return True
    except Exception:                                       # noqa: BLE001
        return False


def is_on() -> bool:
    """ON only when the file says `"on": true`, literally. Never raises."""
    try:
        doc = json.loads((_config_dir() / SWITCH_FILE).read_text(encoding="utf-8"))
    except Exception:                                       # noqa: BLE001
        return False
    return isinstance(doc, dict) and doc.get("on") is True


def _load() -> list:
    try:
        doc = json.loads((_config_dir() / STORE_FILE).read_text(encoding="utf-8"))
    except Exception:                                       # noqa: BLE001
        return []
    items = doc.get("lessons") if isinstance(doc, dict) else None
    out = []
    for it in items if isinstance(items, list) else []:
        if (isinstance(it, dict) and isinstance(it.get("id"), str)
                and isinstance(it.get("q"), str) and isinstance(it.get("a"), str)):
            out.append(it)
    return out


def _save(items: list) -> bool:
    return _write_json(_config_dir() / STORE_FILE, {"lessons": items})


# ---------------------------------------------------------------------------
#   Cleaning: what is replaced, what is refused
# ---------------------------------------------------------------------------

_REDACTIONS = (
    ("email", re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")),
    ("web address", re.compile(r"(?:https?://|www\.)\S+", re.I)),
    ("PC path", re.compile(r"[A-Za-z]:\\(?:Users|Documents and Settings)\\[^\s\\]+(?:\\[^\s]*)?"
                           r"|/(?:home|Users)/[^\s/]+(?:/\S*)?")),
    ("IP address", re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")),
    ("key", re.compile(r"\b(?:sk|pk|ghp|gho|xox[abp]|AKIA)[-_A-Za-z0-9]{12,}\b"
                       r"|\b(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{32,}\b")),
    ("phone number", re.compile(r"(?<!\w)\+?\d[\d\s().\-]{7,}\d(?!\w)")),
    ("long number", re.compile(r"\b\d{6,}\b")),
)

_SENSITIVE = re.compile(
    r"\b(?:passwords?|passcodes?|pin\s+number|credit\s+card|debit\s+card|card\s+number|"
    r"cvv|iban|routing\s+number|bank\s+account|account\s+number|social\s+security|ssn|"
    r"tax\s+id|passport|diagnos\w*|prescription\w*|medication\w*|symptoms?|therap\w+|"
    r"salary|api\s+key|secret\s+key|recovery\s+phrase|seed\s+phrase)\b", re.I)


def clean(text: str) -> tuple:
    """(cleaned text, how many pieces were replaced)."""
    out, n = str(text or ""), 0
    for label, rx in _REDACTIONS:
        out, k = rx.subn("[" + label + "]", out)
        n += k
    return out.strip(), n


def preview(question: str, answer: str, *, private: bool = False,
            tainted: bool = False) -> dict:
    """Exactly what WOULD be kept, and why not when it would not. Writes nothing.

    `refused` is "" when the lesson would be kept, else the plain reason.
    """
    q_raw, a_raw = str(question or "").strip(), str(answer or "").strip()
    refused = ""
    if private:
        refused = "this was a private chat, and a private chat saves nothing"
    elif tainted:
        refused = ("this conversation had outside text in it (a web page, email or "
                   "document), and the answer may carry some of it")
    elif not q_raw or len(a_raw) < MIN_ANSWER_CHARS:
        refused = "there was no usable answer to keep"
    elif _SENSITIVE.search(q_raw) or _SENSITIVE.search(a_raw):
        refused = "it touches a sensitive topic (money, health, passwords or ID), so it is not kept at all"
    q, nq = clean(q_raw)
    a, na = clean(a_raw)
    q, a = q[:MAX_QUESTION_CHARS], a[:MAX_ANSWER_CHARS]
    words = ("Would keep, on this PC only: the question \"{0}\" and the cloud's answer "
             "({1} characters). {2} piece(s) were replaced by markers.".format(
                 q, len(a), nq + na)) if not refused else (
        "Would NOT keep this: " + refused + ".")
    return {"keep": not refused, "refused": refused, "question": q, "answer": a,
            "replaced": nq + na, "words": words}


# ---------------------------------------------------------------------------
#   Matching
# ---------------------------------------------------------------------------

_STOP = frozenset("the and for are but not you your with that this what when where which "
                  "who how why can could would should did does has have was were from "
                  "into about please tell give show".split())


def _tokens(text: str) -> frozenset:
    return frozenset(w for w in re.findall(r"[a-z0-9]+", str(text or "").lower())
                     if len(w) >= 3 and w not in _STOP)


def _similar(a: frozenset, b: frozenset) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


# ---------------------------------------------------------------------------
#   Record / look up / list / forget
# ---------------------------------------------------------------------------

def record(question: str, answer: str, *, body=None, tainted: bool = False,
           now: Optional[float] = None) -> dict:
    """Keep a cleaned lesson after a cloud answer, if every rule allows it.

    `body` is the /api/chat request body (for the private-chat fence). Returns
    {"saved": bool, "why": plain words, "id": str}. Never raises.
    """
    try:
        if not is_on():
            return {"saved": False, "why": "saving cloud answers is off", "id": ""}
        try:
            import jarvis_private_chat as PC
            private = PC.is_private(body)
        except Exception:                                   # noqa: BLE001
            private = isinstance(body, dict) and body.get("private") is True
        pv = preview(question, answer, private=private, tainted=tainted)
        if not pv["keep"]:
            return {"saved": False, "why": pv["refused"], "id": ""}
        items = _load()
        qt = _tokens(pv["question"])
        stamp = float(now if now is not None else time.time())
        for it in items:               # the same question again: newest answer wins
            if _similar(qt, _tokens(it["q"])) >= 0.95:
                it.update(a=pv["answer"], q=pv["question"], saved=stamp)
                ok = _save(items)
                return {"saved": ok, "why": "updated an existing lesson" if ok
                        else "could not write the lesson", "id": it["id"]}
        lid = "l{0}".format(int(stamp * 1000))
        items.append({"id": lid, "q": pv["question"], "a": pv["answer"],
                      "saved": stamp, "used": 0, "replaced": pv["replaced"]})
        items = sorted(items, key=lambda i: i.get("saved", 0))[-MAX_LESSONS:]
        ok = _save(items)
        return {"saved": ok, "why": "kept" if ok else "could not write the lesson",
                "id": lid if ok else ""}
    except Exception as exc:                                # noqa: BLE001
        return {"saved": False, "why": "not saved ({0})".format(type(exc).__name__), "id": ""}


def lookup(question: str, *, body=None) -> Optional[dict]:
    """The saved lesson closest to this question, or None. A hint, never a command.

    Only while the switch is ON and never for a private chat. Counts the use,
    so `stats()` can show how often the cloud was avoided.
    """
    try:
        if not is_on() or (isinstance(body, dict) and body.get("private") is True):
            return None
        qt = _tokens(question)
        if len(qt) < MIN_MATCH_WORDS:
            return None
        items = _load()
        best, score = None, 0.0
        for it in items:
            s = _similar(qt, _tokens(it["q"]))
            if s > score:
                best, score = it, s
        if best is None or score < MATCH_THRESHOLD:
            return None
        best["used"] = int(best.get("used") or 0) + 1
        _save(items)
        return {"id": best["id"], "question": best["q"], "answer": best["a"],
                "saved": best.get("saved"), "score": round(score, 2),
                "note": "From an earlier cloud answer. A hint to check, not an order."}
    except Exception:                                       # noqa: BLE001
        return None


def lessons() -> list:
    """Every saved lesson, newest first, as the owner would read it."""
    return [dict(i) for i in sorted(_load(), key=lambda i: -float(i.get("saved") or 0))]


def stats() -> dict:
    items = _load()
    return {"on": is_on(), "count": len(items),
            "times_used": sum(int(i.get("used") or 0) for i in items)}


def forget(lesson_id: str) -> bool:
    items = _load()
    keep = [i for i in items if i["id"] != str(lesson_id)]
    return len(keep) != len(items) and _save(keep)


def forget_all() -> int:
    n = len(_load())
    return n if n and _save([]) else 0


# ---------------------------------------------------------------------------
#   The switch: ON = one card, OFF = at once
# ---------------------------------------------------------------------------

CARD_WORDS = ("Keep cloud answers as lessons on this PC? When a question goes to the "
              "cloud, Atlas will save a cleaned copy of the question and the answer here, "
              "so a similar question can be answered locally next time. Emails, phone "
              "numbers, web addresses, file paths and number strings are replaced first. "
              "Private chats, chats that read a web page, email or document, and anything "
              "about money, health, passwords or ID are never kept. Nothing is sent "
              "anywhere by this, and you can see and forget every lesson.")


def _gate(action: str, detail: dict, prompt: str):
    try:
        import jarvis_presets as P
        return P._gate(action, detail, prompt)
    except Exception as exc:                                # noqa: BLE001
        class _R:
            allowed = False
            outcome = "refused"
            reason = "the approval gate is not available here ({0})".format(type(exc).__name__)
        return _R()


def set_switch(on: bool, *, gate_check: Optional[Callable] = None) -> tuple:
    """(status, body). ON raises ONE card and writes nothing before the yes."""
    want, now = bool(on), is_on()
    if want == now:
        return 200, {"ok": True, "on": now, "changed": False, "card": False,
                     "message": "Saving cloud answers is already {0}.".format("on" if now else "off")}
    if want:
        verdict = (gate_check or _gate)(CHANGE_ACTION, {"text": CARD_WORDS},
                                        "keep cloud answers as lessons on this PC")
        if not getattr(verdict, "allowed", False):
            return 200, {"ok": False, "on": now, "changed": False, "card": True,
                         "outcome": str(getattr(verdict, "outcome", "refused")),
                         "message": "Left off: the card was not approved."}
    if not _write_json(_config_dir() / SWITCH_FILE, {"on": want, "since": time.time()}):
        return 500, {"ok": False, "on": now, "changed": False, "card": want,
                     "message": "Could not save the setting, so nothing changed."}
    return 200, {"ok": True, "on": want, "changed": True, "card": want,
                 "message": "Saving cloud answers is now {0}.".format("on" if want else "off")}
