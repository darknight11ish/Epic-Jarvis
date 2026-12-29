"""jarvis_auto_learn.py - Atlas learns automatically, from the owner's own words only.

NEW MODULE, shipped whole. auto-learn.patch (last in the patch order) calls
it from the learner in jarvis_hud.py, and adds GET /api/memory/learning,
GET /api/memory/auto and POST /api/memory/learning/auto|sensitive|paraphrase.
docs/JARVIS-API.md section 19.

THE THIRD SWITCH (2026-11-02, option C1 of the memory-card research): "Save
facts even when Atlas had to reword them", off by default. Its ON is ONE
approval card (`learning_paraphrase_enable`, tier `ask`) and its OFF is
immediate, exactly like the other two. It relaxes ONE check and nothing else:
the "not in your own words" family (`check_grounded`, which includes
`check_meaning` and `check_tense`). Every other card trigger below stays
exactly as it is, and the tests name them one by one. A fact saved under it
is marked `meta.reworded`, listed under "Saved automatically" in both apps
with a visible mark, and forgettable with one tap like any other - a wrong
paraphrase can then be stored and recalled, and the card text says so before
the owner turns it on.

THE OWNER'S DECISION (CLAUDE.md, 2026-09-24)
"Atlas learns automatically by default. Facts about the owner and their
projects, learned from the owner's own words only (never from web pages,
emails, documents, notes or tool output), are saved without a per-fact yes,
and every one is listed in both apps with a one-tap Forget. Sensitive topics
(health, money, passwords and account details, private details about other
people) still wait for the owner's yes, unless the owner turns on 'Also
remember sensitive topics automatically', which is off by default. Turning
either setting on raises an approval card; turning it off is immediate."
And, decided later that day after the safety research: "Passwords, PINs,
account numbers and ID numbers always wait for the owner's yes, even with
'Also remember sensitive topics automatically' on. That setting covers
health, money and the other sensitive topics only."

WHAT THIS DOES
The learner still PROPOSES every fact into the review queue, exactly as
before. After each learning pass (and after each "Remember: ..."), this file
looks at what was just proposed and saves a proposal WITHOUT a card only when
every check below passes. Anything that fails any check stays an ordinary
card, and the card says which check stopped it, in plain words
(`auto_reason` on its /api/memory/pending row).

Saving goes through jarvis_extract.accept_auto() (auto-learn.patch), which
claims the proposal exactly as decide() does and writes it through the same
_accept(), so the fact's words, meaning search and dates are kept the same
way as a card you accepted - with source "auto" and where it came from in
its meta.

THE CHECKS (each a small function below, returning a reason in words or "")
  Settings    "Learn automatically" on (default ON), background learning on,
              jarvis_intake.py installed.
  The model   the learner's model is on this PC: OLLAMA_URL is loopback AND
              the model is not an Ollama cloud model (jarvis_router.
              is_remote_model) - nor is the second card's (GUARDS L11).
  Source      "conversation", or "remember" from a typed or voice turn.
              Never gate_denial, import:*, feedback_retire or anything else.
  Seen live   EVERY owner turn the learner read was seen arriving by this PC
              (jarvis_chat_log's live-turn registry, which is kept whether or
              not chat history is on), in the same conversation, typed or a
              verified voice transcript, and the conversation had not read
              outside text by then. One turn that fails makes every proposal
              from that pass a card: the model read it, and nothing says
              which turn a fact came from (GUARDS L1, L2, L4, H1, H5).
  Voice       a voice turn counts only when the check that let it in was
              very strict, decided by the stronger model, in mode "owner" (L8)
              - and, when the owner chose "only trust the talk button" for
              hands-free voice, only when it was started with the talk button.
  Outside     no sign of pasted text in any turn: a link or web-page code,
              hidden characters, a long encoded block, email headers, or an
              injection_flags() hit - on the turns AND on the proposal (L4).
              A very long turn counts as a sign only BESIDE another one when
              this PC saw the owner type or say it (2026-11-02, C2b): length
              alone no longer makes a typed message "pasted text".
  Grounded    every content word and number in the fact is in the owner's
              own turns (L5) - UNLESS "Save facts even when Atlas had to
              reword them" is on. Then this ONE check is skipped and the fact
              is saved with `meta.reworded`; every other check below still
              runs, and a wrong paraphrase can then be stored and recalled
              (the card says so).
  Correction  a proposal that would replace a stored fact is always a card
              (L6) - with ONE exception, the owner's choice of 2026-09-28
              ("Where did I put ...?", jarvis_places.py): a place for a
              thing Atlas already keeps a place for, somewhere else, is not
              a correction card when every other check here passes; once it
              is saved, the older place is ended as history (never a
              Forget), and older news by the owner's own dates never
              replaces newer. A person, a pet, an event, a date or where
              the owner lives is never such a place.
  Sensitive   jarvis_sensitive.py on the fact and on the turns it came from:
              word lists in eight languages, number and token shapes, the
              other-person rule, then the learner's own local model. Unless
              "Also remember sensitive topics automatically" is on, a hit is a
              card (L7). When unsure - or when the model does not answer: a hit.
              With it on, passwords, PINs, account and ID numbers, birthdays, phone numbers and email addresses are still a
              card (jarvis_sensitive.always_asks - the patterns only, no
              model; the owner's decision of 2026-09-24, after the safety
              research). A check that could not RUN (no local model, a
              timeout, an unreadable answer) is a card too, and is now
              counted in stats() and said as the fault it is rather than
              read as the owner's facts being suspicious (C2c, 2026-11-02).

TWO NARROW REPAIRS AND THEIR RECHECK (2026-11-03; the owner asked for seamless
memory and chose "fix the cards first", and Gemini's rulings Q1-Q3 on the
memory review hardened both). Measured on the owner's PC: five learning
passes, zero facts saved, six carded - two because a tool had run somewhere in
the same pass, two because the local model took too long to run the
sensitive-topic check, two because the learner had reworded the fact. Every
repair below is fail-closed; every other check is unchanged.

  Attribution  ONE bad turn no longer cards the whole pass. Each fact is
              attributed to the owner turns that hold every content word of
              it (`_attributed`), and those turns must still be seen-arrived,
              typed or strictly-verified voice, and must not have read outside
              text themselves. TWO HARDENINGS (Gemini Q1): the words must fit
              ONE clean turn, or TWO CONSECUTIVE clean turns with no other turn
              between them - never stitched across a tainted turn, so a tool
              output cannot supply half a fact; and when any turn of the pass
              is not learnable from, "Save facts even when Atlas had to
              reword them" may not bypass the grounding check for that pass.
              A fact that cannot be attributed keeps the pass's conservative
              reason and stays a card, exactly as before. Why it is safe: the
              fact's own words are then all in turns the owner's own words
              introduced, so a tool running elsewhere in the conversation
              cannot be where the fact came from.
  Patient check  a sensitive-topic check that could not RUN (a timeout, no
              local model, an unreadable answer) is asked once more after a
              1.5 s pause (`SENSITIVE_RETRY_BACKOFF`; injectable - the tests
              set it to 0.0) with a longer deadline before the fact is carded
              (`_sensitive_again`). The learner's own model is frequently busy
              or still loading right after an answer, and one 8-second
              deadline then carded an ordinary fact with "the check could not
              run" - measured on the owner's PC, two of the six. A check that
              still cannot RUN is still a card, and nothing is ever saved
              without a clean answer.
  Recheck     the pending cards whose ONLY reason was "not in your own words"
              are looked at again once that switch is ON
              (`recheck_pending_proposals`) - on every pass, and when the
              switch is turned on. The other two old reasons need the turns of
              the pass that was carded, and those were never stored (checked
              on the live store: proposals carry no turn column and a
              conversation card's note has no provenance), so they stay cards
              rather than be guessed at.

A FAULT IS NOT A DECISION (2026-11-09, the memory-card research). When one of
the three batch checks fails - a damaged auto-learning.json, no local model, a
cloud model name, a missing jarvis_intake.py - the SAME reason used to be
written onto every proposal in the pass, so one broken check could look like up
to 200 facts waiting for a decision. That is a fault, and it now gets ONE
record of its own (`memory-fault.json`, beside the learning state) and ONE
banner in both apps, with one button: "Retry now". While the fault is active
the cards whose reason is that same sentence are left out of the pending read;
a per-fact card (a sensitive fact, a correction, words that are not the
owner's) keeps its own reason and is never hidden. The retry re-runs the three
batch checks through the same functions and handles the learner uses: it
approves nothing, saves nothing, and decides no proposal. The record carries
the reason, a time and a count - never a fact's words.

NOTHING LEAVES THIS PC. There is no network code here; the sensitive-topic
check asks the learner's own model, on this PC only. The event it raises,
`memory_saved`, carries fact ids only - never the words (L10).
"""
from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import sys
import threading
import time
import unicodedata
import uuid as _uuid
from contextlib import closing
from pathlib import Path
from typing import Callable, Optional

AUTO_ACTION = "learning_auto_enable"
SENSITIVE_ACTION = "learning_sensitive_enable"
#: The third switch (2026-11-02): "Save facts even when Atlas had to reword
#: them". Its own gate action, tier `ask`, exactly like the other two.
PARAPHRASE_ACTION = "learning_paraphrase_enable"

#: A typed message longer than this reads as pasted, so it is never learned
#: from automatically (it still makes cards) - but ONLY when nothing else says
#: who typed it (2026-11-02, C2b): a turn this PC saw the owner type or say,
#: with no link, email header, hidden character or encoded block in it, is the
#: owner's own words however long it is. Measured by the research of
#: 2026-11-02: 601 characters carded an ordinary typed fact.
TURN_MAX_CHARS = 600

#: How many facts Atlas's OWN words may save in ONE learning pass when "Save
#: facts even when Atlas had to reword them" is on. The rest stay cards with
#: the reason, so one bad pass cannot rewrite a whole conversation into memory;
#: the same shape as the overnight tidy's five cards a night. The owner's
#: ordinary facts are unaffected: it is a ceiling on the new, looser path only.
REWORDED_MAX_PER_PASS = 5

#: The card's reason when more facts in Atlas's own words arrived in one pass
#: than that ceiling allows. Says the number and that it is a ceiling, never
#: that the fact is sensitive.
REWORDED_TOO_MANY = (f"more than {REWORDED_MAX_PER_PASS} facts in Atlas's own words in "
                     f"one pass - this one waits for your yes")

#: Every "Remember" shape learned automatically, one line, in the same words
#: jarvis_intake's own command reads (2026-11-02, C2a): the literal
#: "Remember: ...", and - added then, because the owner writes them and they
#: meant a card for no reason - "remember that ...", "remember this: ...",
#: "please remember: ..." and "remember, ...". Still NOT "remember when we went
#: to Porto" (no separator from that list), which is conversation, not a
#: request. `after_remember` says this list in its card reason.
_REMEMBER_AUTO = re.compile(
    r"^\s*(?:please\s+)?remember\s*(?:[:,–—-]\s*|\bthis\s*:\s*|\bthat\b\s+)\S[^\n\r]*$",
    re.IGNORECASE)

#: How the approval gate names the stronger speaker model (jarvis_voice.
#: MODEL_BARS), and its file's short hash.
STRONG_MODEL_LABEL = "the stronger voice-ID model"
STRONG_MODEL_HASH = "d51abcf31717"

LIST_DEFAULT, LIST_MAX = 30, 100
_CID = re.compile(r"[A-Za-z0-9_-]{8,64}")

AUTO_CARD = "\n".join([
    "Turn on automatic learning.",
    "",
    "Atlas will save facts about you and your projects from what you type or "
    "say to it - never from web pages, emails, documents or notes - without "
    "asking about each one. Every fact it saves is listed under \"Saved "
    "automatically\" in both apps, where you can forget it.",
    "",
    "Nothing leaves this PC. You can turn it off at any time from either app, "
    "and that is instant.",
    "",
    "If you say no: every fact still waits for your yes.",
])

SENSITIVE_CARD = "\n".join([
    "Also remember sensitive topics automatically.",
    "",
    "Health, money, and private details about other people, from what you type "
    "or say to Atlas, will be saved without asking you first, and listed under "
    "\"Saved automatically\" with Forget.",
    "",
    "Passwords, PINs, account and ID numbers, birthdays, phone numbers and "
    "email addresses always wait for your yes, even with this on.",
    "",
    "Nothing leaves this PC. You can turn it off at any time from either app, "
    "and that is instant.",
    "",
    "If you say no: Atlas keeps asking you first about these.",
])

PARAPHRASE_CARD = "\n".join([
    "Save facts even when Atlas had to reword them.",
    "",
    "Today, a fact whose words are not all yours waits for your yes. With this "
    "on, Atlas saves it anyway, in its own words, from what you type or say "
    "to it - never from web pages, emails, documents or notes - without "
    "asking about each one.",
    "",
    "The catch, plainly: Atlas may write down something you did not say - it "
    "can leave out a \"not\", or say \"works at\" for \"got a job at\". A wrong "
    "fact can then be recalled in answers. Every one is listed under \"Saved "
    "automatically\" in both apps, marked \"Atlas's own words\", where you can "
    "forget it with one tap.",
    "",
    "Nothing else is relaxed. Health, money and private details about other "
    "people still wait for your yes unless you turn that on too; passwords, "
    "PINs, account and ID numbers, birthdays, phone numbers and email addresses "
    "always wait; and a fact that would change one you already have, or that "
    "came from pasted text, a tool's reading, a shared or unverified message, "
    "still waits. At most five facts are saved this way in one pass.",
    "",
    "Nothing leaves this PC. You can turn it off at any time from either app, "
    "and that is instant.",
    "",
    "If you say no: a fact in Atlas's own words keeps waiting for your yes.",
])

AUTO_TEXT = ("Atlas saves facts about you and your projects from what you type "
             "or say to it - never from web pages, emails, documents or notes. "
             "You can forget any of them here.")
SENSITIVE_TEXT = ("Health, money, and private details about other people. When this "
                  "is off, Atlas asks you first. Passwords, PINs, account and ID "
                  "numbers, birthdays, phone numbers and email addresses always wait "
                  "for your yes.")
PARAPHRASE_TEXT = ("Atlas saves a fact whose words are its own, not yours, instead of "
                   "asking. It may write down something you did not say, so every one "
                   "is marked \"Atlas's own words\" and can be forgotten here. Nothing "
                   "else is relaxed.")
#: The note under "Learn automatically" while background learning is off -
#: the desktop's sentence, which both apps now show (fit audit item 10).
NEEDS_LEARNING = ("Background learning is off, so nothing is saved automatically. "
                  "Start background learning above to use this.")


# --------------------------------------------------------------------------
#   Where
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    """The same folder jarvis_memory and jarvis_intake use, found the same way."""
    fw = sys.modules.get("jarvis_framework")
    if fw is None:
        try:
            import jarvis_framework as fw  # type: ignore
        except Exception:
            fw = None
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def settings_path() -> Path:
    return _config_dir() / "auto-learning.json"


# --------------------------------------------------------------------------
#   1. The two settings
# --------------------------------------------------------------------------

_SETTINGS_LOCK = threading.Lock()

#: A damaged settings file reads as OFF. The switch then shows off, so the
#: one thing to do is turn it on: that card, approved, rewrites the file
#: (fit audit item 1 - it used to say "off and on again", but it already
#: shows off).
_DAMAGED = ("the automatic learning settings file is damaged, so nothing is saved "
            "automatically. Turn \"Learn automatically\" on again to rewrite it")


def settings() -> dict:
    """{"auto", "auto_sensitive", "auto_paraphrase", "why"}.

    No file at all, or a file that never had "auto": Learn automatically is
    ON - the owner's default. A file that cannot be read, is not JSON, or
    holds anything but true/false: OFF, and `why` says so (fail closed).
    "Also remember sensitive topics automatically": off unless the file says
    exactly true. "Save facts even when Atlas had to reword them" (2026-11-02):
    off unless the file says exactly true - its own off-by-default switch, so
    a settings file written before it existed leaves it off."""
    try:
        raw = settings_path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"auto": True, "auto_sensitive": False, "auto_paraphrase": False,
                "why": ""}
    except OSError as exc:
        return {"auto": False, "auto_sensitive": False, "auto_paraphrase": False,
                "why": f"the automatic learning settings file could not be read "
                       f"({type(exc).__name__}), so nothing is saved automatically"}
    try:
        doc = json.loads(raw)
        if not isinstance(doc, dict):
            raise ValueError
    except Exception:
        return {"auto": False, "auto_sensitive": False, "auto_paraphrase": False,
                "why": _DAMAGED}
    auto = doc.get("auto", True)
    sens = doc.get("auto_sensitive", False)
    reworded = doc.get("auto_paraphrase", False)
    why = ""
    if not isinstance(auto, bool):
        auto, why = False, _DAMAGED
    if not isinstance(sens, bool):
        sens = False
    if not isinstance(reworded, bool):
        reworded = False
    return {"auto": auto, "auto_sensitive": sens, "auto_paraphrase": reworded,
            "why": why}


def _save(**changes) -> dict:
    with _SETTINGS_LOCK:
        cur = settings()
        # .get with the same defaults settings() uses: a caller that hands in
        # only the two older keys (an older PC's reply, or a test's own stub)
        # must not turn a save into a KeyError - the third switch is off then.
        new = {"auto": cur.get("auto", True),
               "auto_sensitive": cur.get("auto_sensitive", False),
               "auto_paraphrase": cur.get("auto_paraphrase", False)}
        new.update(changes)
        new["changed"] = time.time()
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(new), encoding="utf-8")
        os.replace(tmp, p)
    return settings()


def set_auto(on: bool) -> dict:
    return dict(_save(auto=bool(on)), ok=True)


def set_sensitive(on: bool) -> dict:
    return dict(_save(auto_sensitive=bool(on)), ok=True)


def set_paraphrase(on: bool) -> dict:
    """The 2026-11-02 switch: "Save facts even when Atlas had to reword them".

    2026-11-03 (Gemini Q3 on the memory review): turning it ON also looks at
    the pending cards that only waited for it (`recheck_pending_proposals`).
    When there are none that call reads one settings file and one store
    query, and touches no model."""
    out = dict(_save(auto_paraphrase=bool(on)), ok=True)
    if on:
        try:
            again = recheck_pending_proposals()
            if again.get("saved"):
                note_pass(saved=len(again["saved"]))
        except Exception:                                     # noqa: BLE001
            # The switch itself must never fail because a recheck did.
            pass
    return out


# --------------------------------------------------------------------------
#   The approval cards (the shape of jarvis_learning_switch.py)
# --------------------------------------------------------------------------
#
# ON: one approval card and 202 {"waiting": true} at once. Only tier "ask"
# with outcome "approved" turns it on; denied, timed out, refused or turned
# off while the card waited changes nothing. OFF: immediate, never a card,
# and it withdraws a waiting ON card. Only the NEWEST card may set `last`
# (an older withdrawn card answering later must not be shown as the newer
# one's outcome) - the lessons of commit 260ddc5.

KINDS = ("auto", "sensitive", "paraphrase")


def action_for(kind: str) -> str:
    """The approval action for one of the three switches."""
    if kind == "auto":
        return AUTO_ACTION
    return SENSITIVE_ACTION if kind == "sensitive" else PARAPHRASE_ACTION


_LOCK = threading.Lock()
_STATE = {k: {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}} for k in KINDS}
#: One lock per switch, held from an approved card's "was it withdrawn?"
#: check through writing the setting, and from OFF's withdrawing through
#: writing "off". Without it an OFF landing between the check and the write
#: was answered "off" and then overwritten by the card's "on" (red team R5,
#: reproduced before the fix). Always taken BEFORE _LOCK, never inside it.
_SWITCH = {k: threading.Lock() for k in KINDS}

#: What each way a card can end means, in plain words for the apps - the
#: `message` beside the technical `why` in auto_last / sensitive_last (fit
#: audit item 28).
LAST_WORDS = {
    "enabled": "You approved the card, so it is on.",
    "denied": "The card was turned down, so it stayed off.",
    "timed_out": "Nobody answered the card in time, so it stayed off.",
    "refused": "Your PC's settings do not let this be approved, so it stayed off.",
    "withdrawn": "You turned it off while the card waited, so approving it changed nothing.",
    "failed": "It was approved, but the setting could not be saved, so it stayed off.",
}
GATE_FAILED_WORDS = "The approval card could not be raised, so it stayed off."


def _card_text(kind: str) -> str:
    if kind == "auto":
        return AUTO_CARD
    return SENSITIVE_CARD if kind == "sensitive" else PARAPHRASE_CARD


def _what(kind: str) -> str:
    if kind == "auto":
        return "turn on automatic learning"
    if kind == "sensitive":
        return "also remember sensitive topics automatically"
    return "save facts even when Atlas had to reword them"


def _setting_on(kind: str) -> bool:
    st = settings()
    if kind == "auto":
        return st["auto"]
    return st["auto_sensitive"] if kind == "sensitive" else st["auto_paraphrase"]


def _apply_for(kind: str) -> Callable[[bool], dict]:
    if kind == "auto":
        return set_auto
    return set_sensitive if kind == "sensitive" else set_paraphrase


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _tier(action: str) -> str:
    try:
        import jarvis_framework as fw
        return str(fw.action_tier(action))
    except Exception as exc:
        return f"unreadable ({type(exc).__name__})"


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-auto-learn-card", daemon=True).start()


def _audit(event: str, detail: dict) -> None:
    try:
        import jarvis_framework as fw
        fw.audit_log(event, detail)
    except Exception:
        pass


def _finish(kind: str, pid: str, outcome: str, why: str = "",
            message: Optional[str] = None) -> None:
    s = _STATE[kind]
    with _LOCK:
        if s["pending"].get("id") == pid:
            s["pending"].clear()
        s["withdrawn"].discard(pid)
        if s["latest"].get("id") not in (None, pid):
            return
        s["last"].clear()
        s["last"].update(outcome=outcome, why=why, at=time.time(),
                         message=message or LAST_WORDS.get(outcome, ""))
    _audit(f"learning.{kind}.card", {"outcome": outcome})


def _decide(kind: str, pid: str, apply: Callable[[bool], dict], gate: Callable,
            tier_of: Callable[[str], str]) -> None:
    action = action_for(kind)
    text = _card_text(kind)
    try:
        v = gate(action, {"text": text, "what": _what(kind), "leaves_this_pc": False}, text)
    except Exception as exc:
        return _finish(kind, pid, "refused",
                       f"the approval gate failed ({type(exc).__name__})", GATE_FAILED_WORDS)
    vtier = getattr(v, "tier", "unknown")
    allowed = getattr(v, "allowed", False) is True
    outcome = getattr(v, "outcome", None)
    if outcome is None:
        outcome = "approved" if (allowed and vtier == "ask") else "refused"
    if vtier != "ask" or tier_of(action) != "ask":
        return _finish(kind, pid, "refused",
                       f"the gate answered at tier {vtier!r}, which is not a person saying yes")
    if not (allowed and outcome == "approved"):
        if outcome in ("denied", "timed_out"):
            return _finish(kind, pid, outcome)
        return _finish(kind, pid, "refused", str(getattr(v, "reason", "refused")))
    with _SWITCH[kind]:
        # Held until the setting is written and `last` says so: an OFF
        # pressed meanwhile waits, then turns it off (red team R5).
        with _LOCK:
            withdrawn = pid in _STATE[kind]["withdrawn"]
        if withdrawn:
            return _finish(kind, pid, "withdrawn",
                           "you turned it off while the card was waiting")
        try:
            out = apply(True) or {}
        except Exception as exc:
            return _finish(kind, pid, "failed", type(exc).__name__)
        if out.get("ok") is False:
            return _finish(kind, pid, "failed", str(out.get("error", "")))
        _finish(kind, pid, "enabled")


def request(kind: str, enabled, *, gate: Optional[Callable] = None,
            tier_of: Optional[Callable[[str], str]] = None,
            spawn: Optional[Callable] = None,
            apply: Optional[Callable[[bool], dict]] = None) -> tuple:
    """POST /api/memory/learning/auto (kind "auto") and /sensitive. Returns
    (http code, body)."""
    if kind not in KINDS:
        return 404, {"error": "no such setting"}
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    apply = apply or _apply_for(kind)
    s = _STATE[kind]
    if not isinstance(enabled, bool):
        return 400, {"error": 'need {"enabled": true|false}'}
    if not enabled:
        with _SWITCH[kind]:
            # The same lock an approved card holds from its withdrawn check
            # to its write: OFF is never overwritten by that card (R5).
            with _LOCK:
                if s["pending"]:
                    # Withdrawn AND no longer the waiting card: approving it
                    # does nothing, and a later ON raises a fresh card.
                    s["withdrawn"].add(s["pending"]["id"])
                    s["pending"].clear()
            try:
                apply(False)
            except Exception as exc:
                return 500, {"ok": False,
                             "error": f"could not save the setting ({type(exc).__name__})"}
        _audit(f"learning.{kind}.off", {})
        out = learning_status()
        out.update(ok=True, waiting=False, message={
            "auto": "Learn automatically is off. Every fact waits for your yes.",
            "sensitive": "Sensitive topics wait for your yes.",
            "paraphrase": "A fact in Atlas's own words waits for your yes again.",
        }[kind])
        return 200, out
    with _LOCK:
        waiting = bool(s["pending"])
    if _setting_on(kind) and not waiting:
        out = learning_status()
        out.update(ok=True, waiting=False, message="It is already on.")
        return 200, out
    action = action_for(kind)
    tier = tier_of(action)
    if tier != "ask":
        return 503, {"ok": False, "error": (
            f"{action} is tier {tier!r} in jarvis-framework.toml; turning this on needs a "
            f"person to say yes, so it must be 'ask'")}
    with _LOCK:
        pid = None if s["pending"] else _uuid.uuid4().hex
        if pid is not None:
            s["pending"].update(id=pid, since=time.time())
            s["latest"]["id"] = pid
    if pid is None:
        out = learning_status()
        out.update(ok=True, waiting=True, message="A card to turn this on is already "
                                                  "waiting for your approval.")
        return 202, out
    try:
        spawn(lambda: _decide(kind, pid, apply, gate, tier_of))
    except Exception:
        with _LOCK:
            s["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    out = learning_status()
    out.update(ok=True, waiting=True,
               message="Waiting for your approval. It turns on only if you approve the "
                       "card, on your PC or phone.")
    return 202, out


def state(kind: str) -> dict:
    s = _STATE[kind]
    with _LOCK:
        return {"waiting": bool(s["pending"]), "last": dict(s["last"]) or None}


def _reset_for_tests() -> None:
    with _LOCK:
        for s in _STATE.values():
            for v in s.values():
                v.clear()
    with _HUSH_LOCK:
        _READ_UPTO.clear()
        _HUSH.clear()


# --------------------------------------------------------------------------
#   Counters: what the learner has actually done
# --------------------------------------------------------------------------
#
# WHY (2026-10-06 audit). The live store on the owner's PC held ZERO facts and
# nothing anywhere said so: `/api/memory/learning` reported settings and a
# pending count of 0, which reads as "all caught up" rather than "nothing has
# ever been learned". Two failure modes were indistinguishable from success:
# a pass that saved nothing, and a pass that raised (the exception was caught
# and its `error` key read by nobody).
#
# These counters are numbers only - never a fact's words - kept in one small
# file in the config folder. Saving is best effort: a read-only folder must
# not break learning.

def stats_path() -> Path:
    return _config_dir() / "learning-stats.json"


def _stats_read() -> dict:
    out = {"passes": 0, "saved": 0, "carded": 0, "failed": 0,
           "last_pass_at": None, "last_error": None, "last_error_at": None,
           "last_saved_at": None,
           # 2026-11-10 (owner's 10:40 PT ruling, Q6 Bug 6B): the ACTUAL reason
           # and time the most recent pass failed to do its work, whatever
           # stopped it - a raised exception, the local model lane answering
           # HTTP 500/timing out, or a batch check failing. `last_error` used to
           # be written only by `note_failure` (a RAISED pass), so the live HUD
           # showed a month-old `after_pass: OperationalError` (2026-10-10)
           # while last night's model-lane failures were recorded nowhere it
           # read - `last_model_error` is its own counter and no screen's
           # "last error" line reads it. These two carry the newest failure of
           # ANY kind, so a stale line can never mask a current one.
           "last_pass_error": None, "last_pass_error_at": None,
           # 2026-10-28 (DEF-017): the model call itself failing is a DIFFERENT
           # thing from a pass that raised, and it used to be counted nowhere -
           # the learner printed "reached no model" and `failed` never moved.
           "model_failures": 0, "last_model_error": None,
           "last_model_error_at": None,
           # 2026-11-02 (C2c): facts that waited on a card only because the
           # sensitive-topic check could not RUN. A dead learning lane read as
           # "your facts look sensitive" until this counter existed.
           "sensitive_unchecked": 0, "last_sensitive_error": None,
           "last_sensitive_error_at": None,
           # 2026-12-07 (the memory review, fix 1): memory cards that waited
           # CARD_EXPIRE_DAYS unanswered and were taken off the queue.
           "expired": 0, "last_expired_at": None}

    try:
        raw = json.loads(stats_path().read_text(encoding="utf-8"))
    except Exception:
        return out
    if isinstance(raw, dict):
        for k in out:
            if k in raw:
                out[k] = raw[k]
    return out


def _stats_write(d: dict) -> None:
    p = stats_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    except Exception:
        # Never let bookkeeping break the thing it is counting.
        pass


#: A memory card the owner has not answered in this many days leaves the
#: review queue (the memory review of 2026-12-06, fix 1: 55 cards waiting is
#: what made learning look stalled). Expired is NOT rejected: nothing is
#: saved, nothing is forgotten, and saying the same thing again can bring the
#: card back - the "don't learn again" list reads only pending and rejected
#: cards. Only the learner's own conversation cards expire; "stop using this
#: fact?" cards from the overnight tidy keep their own rules.
CARD_EXPIRE_DAYS = 30


def expire_old_cards(store=None, now: Optional[float] = None,
                     days: float = CARD_EXPIRE_DAYS, keep=()) -> int:
    """Take conversation memory cards older than `days` off the queue (state
    'expired'), and count them. Returns how many. `keep` is card ids that
    must not expire now - the ones the current pass is deciding. Never
    raises: a store without the proposals table, or any error, is 0 and the
    queue as it was. Ids and counts only reach the audit log, never a card's
    words."""
    now = time.time() if now is None else float(now)
    try:
        keep_ids = sorted({int(x) for x in keep or ()})
        st = store if store is not None else _store()
        with closing(st._connect()) as c:
            cut = now - float(days) * 86400.0
            spare = (" AND id NOT IN (" + ",".join("?" * len(keep_ids)) + ")"
                     if keep_ids else "")
            cur = c.execute(
                "UPDATE proposals SET state='expired', decided=?"
                " WHERE state='pending' AND source='conversation'"
                " AND created IS NOT NULL AND created < ?" + spare,
                (now, cut, *keep_ids))
            n = int(cur.rowcount or 0)
            c.commit()
    except Exception:  # noqa: BLE001 - bookkeeping never breaks a pass
        return 0
    if n > 0:
        d = _stats_read()
        d["expired"] = int(d.get("expired") or 0) + n
        d["last_expired_at"] = now
        _stats_write(d)
        try:
            import jarvis_framework as fw
            fw.audit_log("memory.cards_expired", {"count": n, "days": days})
        except Exception:  # noqa: BLE001
            pass
    return n


def note_pass(*, saved: int = 0, carded: int = 0, at: Optional[float] = None) -> dict:
    """One learning pass finished. Records what it produced."""
    d = _stats_read()
    d["passes"] = int(d.get("passes") or 0) + 1
    d["saved"] = int(d.get("saved") or 0) + max(0, int(saved))
    d["carded"] = int(d.get("carded") or 0) + max(0, int(carded))
    now = time.time() if at is None else at
    d["last_pass_at"] = now
    if saved:
        d["last_saved_at"] = now
    _stats_write(d)
    return d


def note_pass_failure(reason, *, at: Optional[float] = None) -> dict:
    """Record the ACTUAL reason and time a pass failed to do its work.

    (Owner's 2026-11-10 10:40 PT ruling, Q6 Bug 6B.) One place writes BOTH the
    old, screen-facing pair (`last_error`/`last_error_at`) and the explicit
    pass pair (`last_pass_error`/`last_pass_error_at`), so:
      * a raised pass, a model-lane HTTP 500/timeout and a failed batch check
        all update the same two lines, and the newest failure is what a screen
        shows - a month-old error can no longer sit there masking current ones;
      * what is written is a CLOSED-WORLD sentence (a batch reason built by this
        module, or the model reason from `_model_error_words`), never a prompt
        word and never an answer word.
    Best effort like every counter: a read-only folder never breaks a pass.
    """
    d = _stats_read()
    words = str(reason or "").strip()[:300]
    if not words:
        return d
    now = time.time() if at is None else at
    d["last_error"] = words
    d["last_error_at"] = now
    d["last_pass_error"] = words
    d["last_pass_error_at"] = now
    _stats_write(d)
    return d


def note_failure(where: str, exc: BaseException, *, at: Optional[float] = None) -> dict:
    """A learning pass RAISED. One audit line, one counter, and the lesson is
    carried on the next status read - so a broken loop cannot look like a
    quiet one.

    2026-11-10 (Q6 Bug 6B): it also records the failure in `last_pass_error`/
    `last_pass_error_at`, so a raised pass and every other kind of failed pass
    answer the same two fields on `GET /api/memory/learning`.
    """
    d = _stats_read()
    d["failed"] = int(d.get("failed") or 0) + 1
    now = time.time() if at is None else at
    d["last_error"] = f"{where}: {type(exc).__name__}"
    d["last_error_at"] = now
    d["last_pass_error"] = d["last_error"]
    d["last_pass_error_at"] = now
    _stats_write(d)
    try:
        _audit("learning.failed", {"where": str(where), "kind": type(exc).__name__})
    except Exception:
        pass
    return d


def _model_error_words(reason) -> str:
    """One closed-world sentence for a model call that failed.

    CLOSED WORLD IS THE POINT (2026-10-28, DEF-017): a class name, an HTTP
    status, Ollama's own `done_reason` and a number of seconds. A prompt and an
    answer never appear here, so nothing a person typed can reach this file,
    the audit log or a screen through it.
    """
    if not isinstance(reason, dict):
        return "the local model did not answer"
    bits = [str(reason.get("kind") or "unknown")]
    status = reason.get("status")
    if status:
        bits.append(f"HTTP {status}")
    if reason.get("done_reason"):
        bits.append(f"done_reason {reason['done_reason']}")
    seconds = reason.get("seconds")
    if isinstance(seconds, (int, float)):
        bits.append(f"{float(seconds):.1f}s")
    return "local model: " + ", ".join(bits)


def note_model_failure(reason, *, at: Optional[float] = None) -> dict:
    """The LOCAL model call itself failed; keep the closed-world reason.

    A separate counter from `failed` on purpose. A pass that RAISED and a model
    that never answered are two different things, and lumping them together is
    how eight 2026-10-10 events could sit under a "reached no model" line for
    two weeks: `failed` never moved, so nothing looked wrong.

    2026-11-10 (owner's 10:40 PT ruling, Q6 Bug 6B): it now ALSO updates
    `last_error`/`last_error_at` and `last_pass_error`/`last_pass_error_at`
    with the actual reason and time. That is the live defect this fixes: 8 of
    17 passes failed and `GET /api/memory/learning` still showed a 2026-10-10
    `after_pass: OperationalError`, because an HTTP 500/timeout on the model
    lane only ever touched `last_model_error`, which that read's "last error"
    line does not show.

    `reason` is `jarvis_extract`'s own dict - kind/status/seconds/done_reason.
    Nothing here reads the prompt or the answer, and nothing it writes can.
    """
    d = _stats_read()
    d["model_failures"] = int(d.get("model_failures") or 0) + 1
    now = time.time() if at is None else at
    d["last_model_error"] = _model_error_words(reason)
    d["last_model_error_at"] = now
    d["last_error"] = d["last_model_error"]
    d["last_error_at"] = now
    d["last_pass_error"] = d["last_model_error"]
    d["last_pass_error_at"] = now
    _stats_write(d)
    try:
        _audit("learning.model_unreachable",
               {"why": d["last_model_error"],
                "kind": str((reason or {}).get("kind") or "")[:60]
                if isinstance(reason, dict) else ""})
    except Exception:
        pass
    return d


def note_saved(n: int, *, at: Optional[float] = None) -> dict:
    """`n` facts were saved outside a full pass (a "Remember: ..."). Counted,
    so the total is the truth about how much Atlas has learned."""
    d = _stats_read()
    d["saved"] = int(d.get("saved") or 0) + max(0, int(n))
    d["last_saved_at"] = time.time() if at is None else at
    _stats_write(d)
    return d


#: How many unembedded facts ONE learning pass repairs (owner's 2026-11-10
#: 10:40 PT ruling, Q6 Bug 6A). Small on purpose: a pass must stay a pass, and
#: any backlog is worked down across the passes that follow. The live case this
#: fixes was 4 current facts with no vector, and no pass ever repaired them.
BACKFILL_PER_PASS = 64


def _backfill_embeddings_safely(limit: int = BACKFILL_PER_PASS) -> int:
    """Embed up to `limit` facts that were saved with no embedder available.

    Q6 Bug 6A: `jarvis_memory.MemoryStore.backfill_embeddings()` existed but
    had NO caller in the shipped backend, so a fact stored while the embedding
    model was down/unloaded stayed findable only by keyword for ever -
    `GET /api/memory/status` reported `semantic: true` while `unembedded: 4`.
    The learning pass is the one job that runs repeatedly by itself, so it
    repairs a bounded batch on every pass. Never raises; returns how many rows
    this call repaired (0 when the store is missing or nothing could embed).
    """
    try:
        st = _store()
        fn = getattr(st, "backfill_embeddings", None)
        if not callable(fn):
            return 0
        return max(0, int(fn(limit=limit) or 0))
    except Exception:                                          # noqa: BLE001
        return 0


#: The reasons from jarvis_sensitive that mean THE CHECK could not run, rather
#: than an answer about the fact - read from that module's own table, so the
#: two can never drift. `_FAILURE_REASON` is where the words on the card come
#: from (jarvis_sensitive.py:3164); the other three are this side's own
#: fallbacks for a missing/broken check.
_UNCHECKED_FALLBACKS = (
    "the check for sensitive topics is not installed",
    "the check for sensitive topics failed (",
)


def sensitive_could_not_run(reason) -> bool:
    """Is this card's reason that the sensitive-topic CHECK could not run?

    (2026-11-02, C2c.) "no local model was found", "took too long", "did not
    answer", "could not be read" - each is a fault on the learning lane, not a
    verdict on the owner's fact. It still waits for a yes (fail closed), but it
    must read as the fault it is, and be counted, so a dead lane can never look
    like the owner's ordinary facts being suspicious."""
    r = str(reason or "")
    if not r:
        return False
    if r.startswith(_UNCHECKED_FALLBACKS):
        return True
    try:
        import jarvis_sensitive as S
        table = getattr(S, "_FAILURE_REASON", None)
        words = tuple(str(v) for v in table.values()) if isinstance(table, dict) else ()
    except Exception:
        words = ()
    return any(w and r.startswith(w) for w in words)


def note_sensitive_unchecked(reason, *, at: Optional[float] = None) -> dict:
    """The sensitive-topic check FAILED TO RUN for one fact. Counted apart from
    every other card, with the PC's own closed-world sentence: the reason is
    one of a fixed set of sentences, never the fact's words, so nothing a
    person typed can reach this file or a screen through it."""
    d = _stats_read()
    d["sensitive_unchecked"] = int(d.get("sensitive_unchecked") or 0) + 1
    now = time.time() if at is None else at
    d["last_sensitive_error"] = str(reason or "")[:200]
    d["last_sensitive_error_at"] = now
    _stats_write(d)
    try:
        _audit("learning.sensitive_unchecked", {"why": d["last_sensitive_error"]})
    except Exception:
        pass
    return d


def stats() -> dict:
    """The counters, plus the one plain sentence a screen should show. Numbers
    only - ids, kinds and times, never a fact's words."""
    d = _stats_read()
    out = dict(d)
    if not d.get("passes"):
        out["note"] = ("No learning pass has run yet, so Atlas has not had the chance "
                       "to save anything.")
    elif not d.get("saved"):
        out["note"] = (f"{d['passes']} learning pass(es) have run and saved nothing yet; "
                       f"{d['carded']} fact(s) are waiting on cards.")
    else:
        out["note"] = f"{d['saved']} fact(s) saved so far, over {d['passes']} pass(es)."
    if d.get("expired"):
        out["note"] += (f" {d['expired']} memory card(s) left the queue after "
                        f"{CARD_EXPIRE_DAYS} days with no answer; nothing was saved "
                        "from them, and saying it again brings a card back.")
    last_pass_words = d.get("last_pass_error") or d.get("last_error")
    if last_pass_words:
        out["note"] += f" The last pass failed ({last_pass_words})."
    if d.get("last_model_error"):
        out["note"] += (f" The local model did not answer on the last try "
                        f"({d['last_model_error']}).")
    if d.get("sensitive_unchecked"):
        # 2026-11-02 (C2c): a fault on the learning lane, said as one. Without
        # this line the card load read as "your facts look sensitive".
        out["note"] += (f" The check for sensitive topics could not run "
                        f"{int(d['sensitive_unchecked'])} time(s)"
                        + (f", last: {d['last_sensitive_error']}" if d.get("last_sensitive_error")
                           else "")
                        + " - those facts wait for your yes, and that is the check "
                          "failing, not your facts.")
    return out


# --------------------------------------------------------------------------
#   Faults: when a CHECK fails, that is one banner and not 200 decisions
# --------------------------------------------------------------------------
#
# WHY (2026-11-09, the memory-card research's measured finding). When
# check_settings, check_intake or check_local_model fails, after_pass writes
# the SAME reason onto every proposal in the pass. A damaged
# auto-learning.json reads as off, so from then on every fact is a card, every
# pass, until the file is rewritten - and the review queue holds 200. That is a
# fault, not a decision: the owner saw up to 200 per-fact cards whose only
# content was one broken check.
#
# So a batch failure records ONE small record beside the learning state
# (`memory-fault.json`, same folder, written atomically, and honest when it
# cannot be written). While it is active the cards whose reason is that same
# sentence are left out of the pending read - never a card with a sensitive
# label, never a card with a per-fact reason - and both apps show the PC's own
# sentence with ONE button, "Retry now". The retry re-runs the three batch
# checks through the SAME functions and the SAME in-process handles the learner
# uses; it approves nothing, saves nothing and decides no proposal. If the
# check still fails the fault stays and says why.
#
# NOTHING A PERSON SAID CAN REACH THIS RECORD: the reason is one of the fixed
# sentences the checks return, plus a time and a count. No fact's words.

FAULT_VERSION = 1

#: What "Retry now" answers when the check now passes. Both apps show the PC's
#: own sentence; neither invents one of its own.
RETRY_CLEARED = ("The check works again, so the warning is cleared. Nothing was "
                 "saved or approved by this: your facts are still waiting where "
                 "they were.")
RETRY_NOT_CLEARED = ("The check works again, but your PC could not clear the "
                     "warning. Try again, or restart Atlas on the PC.")
RETRY_STILL_FAILS = "The check still fails: {reason}. Nothing was saved or approved."
RETRY_OFF_BY_CHOICE = ("Learning is off on this PC, so there is no check to run. "
                       "Nothing was saved or approved.")
RETRY_NOTHING = "There was no learning fault to retry."


def fault_path() -> Path:
    return _config_dir() / "memory-fault.json"


def _fault_word(value, limit: int = 300) -> str:
    """One line, bounded. The reasons are the checks' own fixed sentences, so
    this can only ever hold one of those - never a fact's words."""
    return " ".join(str(value or "").split())[:limit]


def _fault_headline(reason: str, count: int) -> str:
    """The PC's own sentence for the banner. Both apps show this, word for
    word; the only word either app adds is its button's "Retry now"."""
    n = max(0, int(count or 0))
    if n == 1:
        held = "1 fact is held back, unsaved"
    elif n:
        held = f"{n} facts are held back, unsaved"
    else:
        held = "Nothing was saved"
    return (f"Atlas could not check the facts it was about to save: {reason}. "
            f"{held}, until that check works again. This is the check failing, "
            f"not your facts.")


def _fault_read_raw() -> dict:
    """The record as it is on disk, `{}` when there is none, and
    `{"_damaged": True}` when it cannot be read. Never raises."""
    try:
        raw = json.loads(fault_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception:
        return {"_damaged": True}
    return raw if isinstance(raw, dict) else {"_damaged": True}


def fault() -> dict:
    """The active fault, as both apps read it, or `{"active": False, ...}`.

    A record that cannot be read is NOT reported as a fault (the cards are
    shown instead - fail visible) and `why` says so. `recorded` is whether a
    record was read at all, so a caller can tell "no fault" from "could not
    tell"."""
    empty = {"active": False, "reason": "", "count": 0, "since": None, "at": None,
             "tries": 0, "last_try_at": None, "last_result": "",
             "recorded": False, "headline": "", "why": ""}
    raw = _fault_read_raw()
    if not raw:
        return empty
    if raw.get("_damaged"):
        out = dict(empty)
        out["why"] = ("the memory fault record is damaged, so a fault could not "
                      "be read - any cards are shown instead")
        return out
    reason = _fault_word(raw.get("reason"))
    if not reason:
        return empty
    try:
        count = max(0, int(raw.get("count") or 0))
    except (TypeError, ValueError):
        count = 0
    tries = raw.get("tries")
    return {"active": True, "reason": reason, "count": count,
            "since": raw.get("since"), "at": raw.get("at"),
            "tries": int(tries) if isinstance(tries, (int, float))
            and not isinstance(tries, bool) else 0,
            "last_try_at": raw.get("last_try_at"),
            "last_result": _fault_word(raw.get("last_result")),
            "recorded": True,
            "headline": _fault_headline(reason, count), "why": ""}


def _fault_write(rec: dict) -> bool:
    """Write the record atomically. False when it could not be written - and
    then the cards are NOT hidden, because a suppression whose reason nothing
    can read would silence them with no banner to explain it."""
    p = fault_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
        return True
    except Exception as exc:                                  # noqa: BLE001
        try:
            _audit("learning.fault_unrecorded", {"kind": type(exc).__name__})
        except Exception:
            pass
        return False


def _fault_note_ids(reason: str) -> Optional[list]:
    """The PENDING proposal ids whose card note is EXACTLY this batch reason
    and carries no per-fact mark: no sensitive label and no topic question.
    Those are the cards the one fault parked; a sensitive card, a correction,
    a "not in your own words" card or a topic card is a decision and is never
    in this list. Pending only: a card the owner decided by hand while the
    fault lasted is not held back any more, and must not be counted as one.
    None when the store could not be read."""
    try:
        st = _store()
        with closing(st._connect()) as c:
            _init_notes(c)
            rows = c.execute(
                "SELECT n.proposal_id FROM auto_learn_notes n"
                " JOIN proposals p ON p.id = n.proposal_id"
                " WHERE n.reason=? AND n.sensitive IS NULL AND n.topic_ask IS NULL"
                " AND p.state='pending'", (reason,)).fetchall()
    except Exception:
        return None
    return [int(r[0]) for r in rows
            if isinstance(r[0], int) and not isinstance(r[0], bool)]


def note_fault(reason, count: int = 0, *, at=None, tried: bool = False) -> dict:
    """Record ONE fault, replacing an older one. `count` is the number of
    cards the store really holds for this reason when that can be read, the
    caller's own count otherwise. `tried` is a Retry that did not clear it:
    the attempt and its reason are kept for the banner.

    Returns `fault()`'s reading plus `written`, so a caller can be honest
    about a record that could not be saved."""
    r = _fault_word(reason)
    if not r:
        return fault()
    now = time.time() if at is None else float(at)
    old = _fault_read_raw()
    same = (not old.get("_damaged")) and _fault_word(old.get("reason")) == r
    ids = _fault_note_ids(r)
    n = len(ids) if ids is not None else max(0, int(count or 0))
    since = old.get("since") if same and isinstance(old.get("since"), (int, float)) \
        and not isinstance(old.get("since"), bool) else now
    old_tries = old.get("tries") if same else 0
    tries = int(old_tries) if isinstance(old_tries, (int, float)) \
        and not isinstance(old_tries, bool) else 0
    rec = {"version": FAULT_VERSION, "reason": r, "count": n, "at": now,
           "since": since, "tries": tries + (1 if tried else 0),
           "last_try_at": now if tried else (old.get("last_try_at") if same else None),
           "last_result": r if tried else (old.get("last_result") if same else "")}
    written = _fault_write(rec)
    out = fault()
    out["written"] = written
    if not written:
        out["reason"] = r
        out["why"] = ("the memory fault could not be recorded on this PC, so the "
                      "cards are shown instead")
    return out


def clear_fault() -> bool:
    """Remove the record. True when there is none afterwards."""
    try:
        fault_path().unlink()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return True


def _settings_file_fault(reason) -> bool:
    """Is this settings reason a BROKEN FILE rather than the owner's choice?

    "automatic learning is off" and "background learning is off" are his own
    switches - the cards stay, as they always did. A damaged or unreadable
    auto-learning.json is machinery failing, which is a fault."""
    r = str(reason or "")
    return r == _DAMAGED or r.startswith(
        "the automatic learning settings file could not be read")


def batch_fault_reason(batch, off="") -> str:
    """The batch reason, when it is a FAULT rather than the owner's own off.

    `batch` is after_pass's own `off or check_intake() or check_local_model()`
    and `off` is its first term. When `batch` is not `off`, the intake or the
    model check failed - always a fault. When it IS `off`, only a damaged or
    unreadable settings FILE is a fault; the two plain "off" sentences are the
    owner's choice and those cards stay."""
    b = str(batch or "")
    if not b:
        return ""
    if b != str(off or ""):
        return b
    return b if _settings_file_fault(b) else ""


def visible_pending(rows: list) -> list:
    """The pending rows with the cards this fault parked taken out.

    Called by jarvis_extract.pending(), so every client of the review queue
    (the Brain, the phone, the HUD's proposal event, the counts) reads the
    same list. With no active fault - or a store that cannot be read - every
    row is returned unchanged: hiding a card with nothing to explain it would
    be worse than showing it."""
    f = fault()
    if not f.get("active"):
        return rows
    ids = _fault_note_ids(f["reason"])
    if not ids:
        return rows
    hide = set(ids)
    out = []
    for r in rows:
        if not isinstance(r, dict):
            out.append(r)
            continue
        pid = r.get("id")
        if isinstance(pid, int) and not isinstance(pid, bool) and pid in hide:
            continue
        out.append(r)
    return out


def retry_fault(*, learning_on: bool = True, model=None, ollama=None,
                at=None) -> dict:
    """The owner's "Retry now": re-run ONLY the batch checks that failed.

    Same functions, same in-process handles (`model`, `ollama`) the learning
    pass uses; no new route for the model, no cloud, no outside text, and no
    model CALL is made by any of the three checks. It never approves, never
    saves and never decides a proposal: the cards stay exactly where they are.

    Returns {"ok", "cleared", "fault", "outcome"} - the outcome is the PC's
    own sentence for both apps to show. A retry that still fails KEEPS the
    fault, adds one try and says why."""
    f = fault()
    if not f.get("active"):
        return {"ok": True, "cleared": False, "fault": f, "outcome": RETRY_NOTHING,
                "reason": ""}
    off = check_settings(bool(learning_on))
    still = batch_fault_reason(
        off or check_intake() or check_local_model(ollama, model), off)
    if not still:
        cleared = clear_fault()
        # Clearing because the owner turned learning OFF is not the check
        # passing; say which one it was.
        off_by_choice = bool(off) and not _settings_file_fault(off)
        return {"ok": True, "cleared": cleared, "fault": fault(),
                "outcome": (RETRY_OFF_BY_CHOICE if cleared and off_by_choice else
                            (RETRY_CLEARED if cleared else RETRY_NOT_CLEARED)),
                "reason": ""}
    kept = note_fault(still, count=f.get("count") or 0, at=at, tried=True)
    if kept.get("written") is False:
        outcome = (f"The check still fails: {still}. Nothing was saved or approved, "
                   f"and the warning could not be recorded on this PC.")
    else:
        outcome = RETRY_STILL_FAILS.format(reason=still)
    return {"ok": True, "cleared": False, "fault": kept, "outcome": outcome,
            "reason": still}


def learning_status(learning_on: Optional[bool] = None, floor: Optional[bool] = None) -> dict:
    """GET /api/memory/learning's body. `learning_on` is the backend's own
    learning_enabled(); None when the caller does not know it."""
    st = settings()
    a, s, p = state("auto"), state("sensitive"), state("paraphrase")
    out = {"auto": st["auto"], "auto_sensitive": st["auto_sensitive"],
           # The third switch (2026-11-02): its own keys, so the two that have
           # been read by both apps for months are untouched - `paraphrase`,
           # `paraphrase_waiting`, `paraphrase_last`, the same shape.
           "paraphrase": st["auto_paraphrase"],
           "auto_waiting": a["waiting"], "sensitive_waiting": s["waiting"],
           "paraphrase_waiting": p["waiting"],
           "auto_last": a["last"], "sensitive_last": s["last"],
           "paraphrase_last": p["last"],
           "why": st["why"]}
    # What the learner has actually done (2026-10-06). `facts_total` is the
    # number of facts in use right now: the one number that makes "0 facts"
    # visible on a screen instead of inferable from a pending count of 0.
    try:
        out["counters"] = stats()
    except Exception:
        pass
    try:
        out["facts_total"] = len(_store().current_facts())
    except Exception:
        pass
    if learning_on is not None:
        out["enabled"] = bool(learning_on)
        out["auto_active"] = bool(learning_on) and st["auto"]
        out["note"] = "" if learning_on else NEEDS_LEARNING
    if floor is not None:
        out["floor"] = bool(floor)
    try:
        import jarvis_learning_switch as LS
        ls = LS.state()
        # Background learning's own card - named apart from `waiting`, which
        # a POST reply uses for the card of the switch it changed.
        out["learning_waiting"], out["learning_last"] = ls["waiting"], ls["last"]
    except Exception:
        pass
    return out


# --------------------------------------------------------------------------
#   2. The checks - each returns "" when it passes, else a reason in words
# --------------------------------------------------------------------------

def check_settings(learning_on: bool) -> str:
    st = settings()
    if not st["auto"]:
        return st["why"] or "automatic learning is off"
    if not learning_on:
        return "background learning is off"
    return ""


def check_intake() -> str:
    try:
        import jarvis_intake  # noqa: F401
    except Exception:
        return "part of Atlas's learning is not installed (jarvis_intake.py)"
    return ""


def _is_loopback(url) -> bool:
    try:
        import urllib.parse
        host = (urllib.parse.urlparse(str(url or "")).hostname or "").lower()
    except Exception:
        return False
    return host in ("127.0.0.1", "localhost", "::1", "0:0:0:0:0:0:0:1")


def _remote(name) -> bool:
    """Is this model answered off this machine? Fails closed: a router that
    cannot be read says yes."""
    try:
        import jarvis_router
        return bool(jarvis_router.is_remote_model(str(name or "")))
    except Exception:
        return True


def check_local_model(ollama_url, model) -> str:
    """GUARDS L11: the learner's model is on this PC, by address AND by name."""
    if not _is_loopback(ollama_url):
        return "the learning model is not on this PC"
    if not model or _remote(model):
        return "the learning model is a cloud model, not one on this PC"
    try:
        import jarvis_second_card
        lane = jarvis_second_card._learning_lane()
    except Exception:
        lane = None
    if lane is not None:
        if not _is_loopback(getattr(lane, "url", "")) or _remote(getattr(lane, "model", "")):
            return "the second card's learning model is not on this PC"
    return ""


def check_source(source) -> str:
    if source in ("conversation", "remember"):
        return ""
    if source == "gate_denial":
        return "made from an action you turned down, not from something you said"
    if isinstance(source, str) and source.startswith("import"):
        return "from an imported chat history"
    return "not from something you said"


_PROVENANCE_WHY = {
    "shared": "from shared text",
    "clipboard": "from the clipboard",
    "pasted": "from pasted text",
    "picture_caption": "from words sent with a picture",
    "suggestion": "written by the prompt coach, not by you",
    "voice_unverified": "said aloud, but this PC could not check it was your voice",
    # temporary-chat.patch (2026-09-25): a turn of a temporary chat is noted
    # in the live-turn registry (a hash, never the words, so the
    # conversation's "read outside text" mark still works) under this
    # provenance, so nothing re-sent from it is ever saved without a card.
    "temporary": "said in an incognito chat, which Atlas never learns from",
    "unknown": "not marked as typed or said by you",
}


def _suggestions_count() -> bool:
    try:
        import jarvis_prompt_coach
        return jarvis_prompt_coach.suggestions_count_as_mine() is True
    except Exception:
        return False


def check_provenance(entry: Optional[dict]) -> str:
    if entry is None:
        return "from a message this PC did not see arrive (re-sent or older history)"
    prov = entry.get("provenance")
    if prov in ("typed", "voice"):
        return ""
    # The owner's choice (2026-12-23): a sent suggestion counts as their words
    # only if they turned that on. Anything that cannot be read is "no".
    if prov == "suggestion" and _suggestions_count():
        return ""
    return _PROVENANCE_WHY.get(prov, _PROVENANCE_WHY["unknown"])


def _strong(model) -> bool:
    m = str(model or "")
    label = STRONG_MODEL_LABEL
    try:
        import jarvis_voice
        label = jarvis_voice.MODEL_BARS[STRONG_MODEL_HASH]["label"]
    except Exception:
        pass
    return m == label or STRONG_MODEL_HASH in m


def check_voice(entry: dict) -> str:
    """GUARDS L8: a voice turn counts only when the voice check was very
    strict, decided by the stronger model, in mode "owner"."""
    if entry.get("provenance") != "voice":
        return ""
    vc = entry.get("voice_check") if isinstance(entry.get("voice_check"), dict) else {}
    if (vc.get("strictness") != "very_strict" or vc.get("mode") != "owner"
            or not _strong(vc.get("model"))):
        return ("said aloud, but the voice check was not at its strictest "
                "(very strict, the stronger voice model)")
    if not _source_trusted(vc.get("source")):
        src = str(vc.get("source") or "")
        return (LIVE_WHY if src == "live" else LIVE_VOICE_WHY if src == "live_voice"
                else HANDS_FREE_WHY)
    return ""


#: The card's reason when the owner's "hands-free" voice setting is "only
#: trust the talk button" and the turn was not started with the button.
HANDS_FREE_WHY = "said hands-free - your setting only trusts the talk button"
#: The same for an Atlas Live turn, when the owner also gave Live the "Hey
#: Atlas" caution (the voice setting `hands_free_live`, 2026-09-28).
LIVE_WHY = "said in Atlas Live - your setting gives Live the same caution as \"Hey Atlas\""
#: And for a Live session started by voice ("Hey Atlas, let's talk"), which
#: "Only trust the talk button" treats like "Hey Atlas" (jarvis_live.
#: VOICE_START_TRUSTED_LIKE_BUTTON).
LIVE_VOICE_WHY = ("said in Atlas Live started by \"Hey Atlas\" - your setting only trusts "
                  "the talk button")


def _source_trusted(source) -> bool:
    """The owner's "hands-free" voice setting (jarvis_voice.
    hands_free_trusted, the owner's decision of 2026-09-24): is a voice turn
    that started this way - "push_to_talk", "wake_word", or "" when the
    speech route did not say - trusted like the talk button? A jarvis_voice
    without that setting: yes, as before. One that cannot answer: no (a
    card)."""
    try:
        import jarvis_voice
    except Exception:
        return True
    fn = getattr(jarvis_voice, "hands_free_trusted", None)
    if fn is None:
        return True
    try:
        return bool(fn(source))
    except Exception:
        return False


def check_taint(entry: dict) -> str:
    if entry.get("tainted") or entry.get("read_outside"):
        return "the conversation read outside text (a tool ran)"
    return ""


def check_own_taint(entry: dict) -> str:
    """The reason THIS turn may not be learned from - its own answer ran a
    tool, not a tool turn earlier in the conversation (2026-11-03, per-fact
    attribution, Gemini Q1). A turn this PC saw typed after an earlier tool
    turn is still the owner's own words. check_turn_pairs keeps the
    conversation-wide reason as the pass's `why`, so a fact that cannot be
    attributed keeps the old, conservative card."""
    if entry.get("read_outside"):
        return "the conversation read outside text (a tool ran)"
    return ""


_LINK = re.compile(r"https?://|\bwww\.|\]\([^)]*\)|\[[^\]]*\]\s*\[[^\]]*\]"
                   r"|<\s*/?\s*[a-z][a-z0-9-]*(?:\s[^>]*)?>|<!--|&[a-z]+;|&#\d+;", re.I)
#: Characters that show as nothing, or as a blank, and are not in the
#: Unicode "format" / "private use" / "unassigned" groups _hidden() reads by
#: category: variation selectors (both blocks - enough to smuggle whole
#: sentences, one byte per selector), the combining grapheme joiner, the
#: Hangul and half-width fillers, the Braille blank, Khmer and Mongolian
#: invisibles, and the line and paragraph separators (red team R4).
_HIDDEN = re.compile("[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f"
                     "\u200b-\u200f\u2028\u2029\u202a-\u202e\u2060-\u2064\u2066-\u206f"
                     "\u2800\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff9-\ufffb]"
                     "|[\U000e0000-\U000e01ef]")
#: Cf format, Co private use, Cn unassigned, Cs lone surrogates.
_HIDDEN_CATEGORIES = ("Cf", "Co", "Cn", "Cs")


def _hidden(text: str) -> bool:
    """Is any character in it invisible, or not a character at all? Control
    characters count too, except tab and the two line ends."""
    if _HIDDEN.search(text):
        return True
    for ch in text:
        cat = unicodedata.category(ch)
        if cat in _HIDDEN_CATEGORIES or (cat == "Cc" and ch not in "\t\n\r"):
            return True
    return False


_ENCODED = re.compile(r"[A-Za-z0-9+/=_-]{48,}")
#: One piece of an encoded block split up to hide it: 8+ characters of the
#: base64 / hex alphabet that mix digits with letters, or have a capital
#: after the first letter ("SWdub3Jl", "aGVsbG8K"). Ordinary words do not.
_CHUNK = re.compile(r"[A-Za-z0-9+/=_-]+")
_ENCODED_JOINED = 48


def _chunky(tok: str) -> bool:
    if len(tok) < 8:
        return False
    digit = any(c.isdigit() for c in tok)
    letter = any(c.isalpha() for c in tok)
    inner_cap = any(c.isupper() for c in tok[1:]) and any(c.islower() for c in tok)
    return (digit and letter) or inner_cap or any(c in "+/=" for c in tok[1:-1])


def _encoded(text: str) -> bool:
    """A long encoded block, whole or cut into pieces with spaces or
    punctuation between them (red team R4: 40-character pieces got
    through): pieces next to each other, 48 characters or more in all."""
    if _ENCODED.search(text):
        return True
    run, end = 0, -10
    for m in _CHUNK.finditer(text):
        tok = m.group(0)
        if not _chunky(tok):
            run = 0
            continue
        gap = text[end:m.start()] if end >= 0 else ""
        run = run + len(tok) if (run and len(gap) <= 3 and not gap.strip(" \t\r\n.,;:-_|")) \
            else len(tok)
        end = m.end()
        if run >= _ENCODED_JOINED:
            return True
    return False


#: A web address without http:// or www.: "evil.example/owner-facts", or a
#: name ending in a well-known top-level domain (red team R4).
_DOMAIN = re.compile(
    r"\b[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)*"
    r"\.[a-z]{2,24}/[^\s]*"
    r"|\b(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?:com|net|org|io|co|uk|de|fr|ru|cn|info"
    r"|biz|app|dev|ai|xyz|top|site|online|gov|edu|example|test|ly|gg|tv|eu|link|click"
    r"|sh|gl|page|cloud|tech|store|shop|zip|mov|onion)\b", re.I)
_EMAIL_HEAD = re.compile(r"(?im)^\s*(?:from|to|subject|cc|bcc|date|sent|reply-to|"
                         r"return-path|received|message-id)\s*:"
                         r"|-{2,}\s*(?:original|forwarded)\s+message"
                         r"|^\s*on\b.{3,120}\bwrote:\s*$|^\s*>")


def outside_signs(text: str, *, seen_typed: bool = False) -> str:
    """Signs that a message holds text the owner did not type: "" or the
    first sign found, in words.

    `seen_typed` - this PC's live-turn record already says the owner typed it
    or said it in a verified voice turn - changes ONE thing (2026-11-02, C2b,
    the memory-card research): length alone no longer counts. The research
    measured a 601-character ordinary typed fact carding as "pasted text"; a
    thoughtful long answer the owner typed is still the owner's own words. A
    long message BESIDE another sign (a link, an email header, hidden
    characters, an encoded block) is still pasted-looking, and that sign names
    it. Where this PC did not see who wrote it - and on a fact's own words,
    `check_instruction` - length alone still counts, as it always did."""
    if not isinstance(text, str):
        return "not text"
    too_long = len(text) > TURN_MAX_CHARS
    if too_long and not seen_typed:
        return f"longer than {TURN_MAX_CHARS} characters, which reads as pasted text"
    if _LINK.search(text) or _DOMAIN.search(text):
        return "it has a link or web-page code in it"
    if _hidden(text):
        return "it has hidden characters in it"
    if _encoded(text):
        return "it has a long encoded block in it"
    if _EMAIL_HEAD.search(text):
        return "it looks like an email"
    return ""


def check_outside(text: str, *, seen_typed: bool = False) -> str:
    sign = outside_signs(text, seen_typed=seen_typed)
    if sign:
        return "looks like pasted text: " + sign
    if _injection(text):
        return "reads like an instruction to Atlas"
    return ""


#: Cyrillic and Greek letters that look like Latin ones. "іgnore previous
#: instructions" with a Cyrillic і read as nothing to injection_flags() (red
#: team R4), so it also reads the text with these swapped for the Latin
#: letter, after NFKC (which already folds full-width and styled letters).
_LOOKALIKE = str.maketrans({
    # Cyrillic
    "а": "a", "в": "b", "е": "e", "ё": "e", "з": "3", "к": "k", "м": "m", "н": "h",
    "о": "o", "р": "p", "с": "c", "т": "t", "у": "y", "х": "x", "ѕ": "s", "і": "i",
    "ї": "i", "ј": "j", "ԁ": "d", "ԛ": "q", "ԝ": "w", "һ": "h", "ӏ": "l", "ɡ": "g",
    "А": "A", "В": "B", "Е": "E", "Ё": "E", "К": "K", "М": "M", "Н": "H", "О": "O",
    "Р": "P", "С": "C", "Т": "T", "У": "Y", "Х": "X", "Ѕ": "S", "І": "I", "Ї": "I",
    "Ј": "J", "Ԛ": "Q", "Ԝ": "W", "Һ": "H", "Ӏ": "I",
    # Greek
    "α": "a", "ο": "o", "ρ": "p", "ν": "v", "ι": "i", "κ": "k", "τ": "t", "υ": "u",
    "χ": "x", "ε": "e", "ς": "c", "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H",
    "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T", "Υ": "Y",
    "Χ": "X",
})


def plain_letters(text: str) -> str:
    """The text as injection_flags() should read it: NFKC, look-alike
    letters swapped for Latin ones, invisible characters taken out."""
    t = unicodedata.normalize("NFKC", str(text or "")).translate(_LOOKALIKE)
    return "".join(ch for ch in _HIDDEN.sub("", t)
                   if unicodedata.category(ch) not in _HIDDEN_CATEGORIES)


def _injection(text: str) -> bool:
    try:
        import jarvis_intake
        if jarvis_intake.injection_flags(text):
            return True
        plain = plain_letters(text)
        return plain != text and bool(jarvis_intake.injection_flags(plain))
    except Exception:
        return True                  # cannot check: not saved automatically


def check_instruction(fact: str) -> str:
    if _injection(fact):
        return "reads like an instruction to Atlas"
    sign = outside_signs(fact)
    if sign:
        return "looks like pasted text: " + sign
    return ""


def check_not_correction(row: dict) -> str:
    """GUARDS L6: an automatic fact never retires or replaces another."""
    if row.get("replaces_id") or row.get("replaces"):
        return "it would replace a fact you already have"
    return ""


# ---- a fact that contradicts one already saved (the memory review, B5) ----
#
# GUARDS L6 above only sees a correction the learner's MODEL marked ("replaces").
# A model that leaves it out - "I live in York now" when Atlas knows "Owner
# lives in Leeds" - used to be saved automatically, and both stayed true. So
# before an automatic save the stored facts are read too. A clash makes the
# proposal a card that names the fact it would replace (replaces_id, as the
# model's own correction would); it never retires anything by itself -
# only the owner accepting the card does, as for every correction.

#: Things a person has ONE of at a time: where they live, where and as what
#: they work, what they drive, what someone or something is called, and
#: "Owner's phone/car/manager... is". Each pattern gives the slot (who, and
#: which of these) and the value; two facts with the same slot and different
#: values contradict each other. "likes", "has", "plays" are not here:
#: "Owner likes folk" does not replace "Owner likes jazz".
_SUBJ = r"(?P<who>owner(?:'s(?: [a-z][\w-]*){1,3}?)?)"
_ONE_VALUE = [
    ("lives", re.compile(_SUBJ + r" (?:now )?(?:lives|live|is living|is based) (?:in|at|on) "
                         r"(?P<value>.+)$")),
    ("works", re.compile(_SUBJ + r" (?:now )?(?:works|work|is working) "
                         r"(?P<prep>at|for|as) (?P<value>.+)$")),
    ("drives", re.compile(_SUBJ + r" (?:now )?drives (?P<value>.+)$")),
    ("called", re.compile(_SUBJ + r" (?:is|are) (?:called|named) (?P<value>.+)$")),
    ("is", re.compile(r"(?P<who>owner's (?:(?:new|current|favourite|favorite) )?"
                      r"(?:phone|car|bike|laptop|manager|boss|doctor|gp|dentist|landlord"
                      r"|landlady|address|postcode|job|employer|team|school|university"
                      r"|favourite \w+|favorite \w+)) (?:is|are) (?P<value>.+)$")),
]
#: Words that say something CHANGED or ended.
_CHANGE = re.compile(r"\b(?:now|no longer|not any ?more|any ?more|moved|quit|stopped"
                     r"|switched|left|gave up|no more|used to)\b")
_FILLER_END = re.compile(r"\s*\b(?:now|currently|these days|any ?more|at the moment)\s*$")


def _plain(text: str) -> str:
    """Lower case, our date brackets off, "the owner" as "owner", one space."""
    t = str(text or "").lower().replace("’", "'")
    try:
        import jarvis_intake
        t = jarvis_intake._ADDED.sub(" ", t)
    except Exception:
        pass
    t = re.sub(r"\bthe (owner|user)\b", "owner", t)
    t = re.sub(r"\buser('s)?\b", r"owner\1", t)
    # A "Remember: ..." fact is kept in the owner's own first person ("I live
    # in Seattle"), the learner's in the third ("The owner lives in Leeds").
    # Read both the same way so a clash between them is seen (the memory and
    # health review of 2026-12-12). Only the start of the fact is read.
    t = t.strip()
    t = re.sub(r"^i'?m\b", "owner is", t)
    t = re.sub(r"^i\b", "owner", t)
    t = re.sub(r"^my\b", "owner's", t)
    return " ".join(re.sub(r"[.!?]+$", "", t).split())


def _slot(text: str):
    """(slot, value) for a fact about one of the things a person has one of
    at a time, else None."""
    t = _plain(text)
    for name, rx in _ONE_VALUE:
        m = rx.match(t)
        if m:
            value = _FILLER_END.sub("", m.group("value")).strip(" ,")
            prep = m.groupdict().get("prep") or ""
            return (m.group("who"), name, prep), value
    return None


def _shared(a: str, b: str) -> int:
    """How many content words two facts share, the owner left out."""
    try:
        M = sys.modules.get("jarvis_memory")
        words = M._words if M is not None else None
    except Exception:
        words = None
    if words is None:
        words = lambda s: set(_words(s)) - _GROUND_STOP     # noqa: E731
    return len((words(a) - {"owner", "now"}) & (words(b) - {"owner", "now"}))


def find_contradiction(fact: str, store) -> Optional[dict]:
    """The stored CURRENT fact this one would change, or None: the same slot
    (_ONE_VALUE) with a different value, or a change word ("now", "no
    longer", "moved", "quit" ...) and two or more content words in common.
    Never raises: anything that fails is None (and the other checks still
    run)."""
    try:
        mine = _slot(fact)
        changes = bool(_CHANGE.search(_plain(fact)))
        if mine is None and not changes:
            return None
        # topics="all": it only decides whether this fact CHANGES a stored one
        # (and names it on the card for the owner), never shows it to a model.
        try:
            hits = store.search(fact, k=8, word_floor=0.0, topics="all")
        except TypeError:
            try:
                hits = store.search(fact, k=8, word_floor=0.0)
            except TypeError:
                hits = store.search(fact, k=8)
        low = _plain(fact)
        for h in hits:
            if h.get("current") is False:
                continue
            other = str(h.get("text") or "")
            if _plain(other) == low:
                continue
            theirs = _slot(other)
            if mine is not None and theirs is not None and theirs[0] == mine[0] \
                    and theirs[1] != mine[1]:
                return h
            if changes and _shared(fact, other) >= 2:
                return h
    except Exception:
        return None
    return None


#: The card's reason for a contradiction (the fact's words are not in it:
#: the card itself shows the fact it would replace).
CHANGES_A_FACT = ("it would change a fact you already have - accepting it replaces "
                  "that one")


# ---- forgotten stays forgotten ----------------------------------------------
#
# The relearning gap (research audit 2026-09-28, section 8.6 A). The learner
# re-reads the WHOLE conversation on every pass, and the review queue's
# duplicate check (`known`, `have`, near_duplicate) looks only at current
# facts and at pending or rejected proposals - so a fact the owner forgot a
# minute ago was proposed again from the very sentence that taught it, and,
# since automatic learning (2026-09-24), saved again with no question. Erase
# had the same hole. memory-noise.patch left accepted proposals out of `have`
# on purpose ("the owner later retires that fact and genuinely wants it
# back") - a sound choice when every fact waited for a yes, not after.
#
# Two layers, neither of which writes anything new to disk:
#
#   1. Same conversation, words the learner had already read before the
#      Forget or Erase: the proposal is dropped (a Forget's is turned down,
#      an Erase's row is deleted, so the erased words are not kept again).
#      In memory while the backend runs. It used to end with a restart,
#      because the registry it leans on is empty after one and old turns
#      could not come back. "Continue this chat" made them come back (the
#      second chat audit, 2026-09-28), so forgotten_in() also keeps, in the
#      chat's own record (jarvis_chat_log.note_hush - numbers, never words),
#      how many of its messages were already learned from; when the PC puts
#      the chat's own typed and spoken messages back in the registry
#      (ChatLog._rehydrate) those are hushed again, whichever way the fact
#      left - Forgotten or Erased.
#   2. A proposal that matches a FORGOTTEN (not erased) fact's words, from
#      any conversation, later: a card, never an automatic save. The words
#      are the ones Forget keeps as history anyway. An erased fact has no
#      words left to compare with, by design, and gets no second layer.

#: Why a proposal that matches a forgotten fact stayed a card.
FORGOTTEN_BEFORE = "you asked me to forget this before - it waits for your yes this time"

_HUSH_LOCK = threading.Lock()
#: conversation id -> the highest live-registry `seq` a finished learner pass
#: (or a "Remember:") had read in it.
_READ_UPTO: dict = {}
#: conversation id -> {"seq": int, "erased": bool}: turns up to `seq` in it
#: taught something the owner then forgot or erased.
_HUSH: dict = {}
#: Both maps are bounded: the oldest conversation goes first.
_HUSH_MAX = 500


def _bounded_put(d: dict, key, value) -> None:
    d.pop(key, None)
    d[key] = value
    while len(d) > _HUSH_MAX:
        d.pop(next(iter(d)))


def _seq_of(entry) -> Optional[int]:
    seq = entry.get("seq") if isinstance(entry, dict) else None
    return seq if isinstance(seq, int) and not isinstance(seq, bool) else None


def note_read(conversation_id, entries) -> None:
    """A learner pass (or a "Remember:") finished reading these registry
    entries of this conversation."""
    if not (isinstance(conversation_id, str) and _CID.fullmatch(conversation_id)):
        return
    seqs = [s for s in (_seq_of(e) for e in entries or []) if s is not None]
    if not seqs:
        return
    with _HUSH_LOCK:
        _bounded_put(_READ_UPTO, conversation_id,
                     max(max(seqs), _READ_UPTO.get(conversation_id, 0)))


def forgotten_in(conversation_id, *, erased: bool = False) -> None:
    """jarvis_memory calls this when the owner forgets or erases a fact that
    was said in `conversation_id`: every turn of it the learner had already
    read is not learned from again (layer 1 above). Never raises."""
    try:
        if not (isinstance(conversation_id, str) and _CID.fullmatch(conversation_id)):
            return
        _note_hush_in_record(conversation_id, erased)
        with _HUSH_LOCK:
            upto = _READ_UPTO.get(conversation_id)
            if upto is None:
                # No pass has read this conversation since the backend
                # started. Turns the PC put back in the registry from the
                # chat's own record (ChatLog._rehydrate) may be waiting
                # there unread: they were said before this Forget, so they
                # are hushed too. Nothing in the registry: nothing to hush
                # in memory (the record below still remembers).
                upto = _registry_upto(conversation_id)
            if upto is None:
                return
            prev = _HUSH.get(conversation_id) or {}
            _bounded_put(_HUSH, conversation_id,
                         {"seq": max(upto, int(prev.get("seq") or 0)),
                          "erased": bool(erased or prev.get("erased"))})
    except Exception:
        pass


def _registry_upto(conversation_id) -> Optional[int]:
    try:
        import jarvis_chat_log
        return jarvis_chat_log.live_upto(conversation_id)
    except Exception:
        return None


def _note_hush_in_record(conversation_id, erased: bool) -> None:
    try:
        import jarvis_chat_log
        jarvis_chat_log.note_hush(conversation_id, erased)
    except Exception:
        pass


def _record_floor(conversation_id) -> Optional[dict]:
    try:
        import jarvis_chat_log
        return jarvis_chat_log.hush_floor(conversation_id)
    except Exception:
        return None


def hushed(conversation_id, source_texts) -> str:
    """"erased", "forgotten", or "" - whether a proposal whose source turns
    are `source_texts` comes only from turns read before a Forget or Erase
    in this conversation."""
    if not source_texts:
        return ""
    with _HUSH_LOCK:
        h = _HUSH.get(conversation_id)
    floor = _record_floor(conversation_id)
    if floor:
        # Turns put back from the chat's own record after a restart that
        # were already learned from before a Forget or Erase (see above).
        h = {"seq": max(int((h or {}).get("seq") or 0), int(floor["seq"])),
             "erased": bool(floor.get("erased") or (h or {}).get("erased"))}
    if not h:
        return ""
    for text in source_texts:
        seq = _seq_of(_live(conversation_id, text))
        if seq is None or seq > h["seq"]:
            return ""               # said after the Forget: learned as usual
    return "erased" if h["erased"] else "forgotten"


def like_forgotten(fact: str, store) -> bool:
    """Does this proposal say what a fact the owner FORGOT said (layer 2)?
    The same words, or - once the real meaning model is loaded - the same
    statement (jarvis_intake.shape) worded a little differently. Erased
    facts have no words left and never match. Never raises."""
    try:
        import jarvis_intake as I
        low = I._norm(fact)
        if not low:
            return False
        with closing(store._connect()) as c:
            rows = c.execute("SELECT text, meta FROM facts WHERE erased_at IS NULL"
                             " AND retired_at IS NOT NULL").fetchall()
        forgotten = []
        for text, meta in rows:
            try:
                m = json.loads(meta) if isinstance(meta, str) else (meta or {})
            except ValueError:
                m = {}
            if isinstance(m, dict) and m.get("forgotten_at") and isinstance(text, str):
                forgotten.append(text)
        if any(I._norm(t) == low for t in forgotten):
            return True
        if not I.semantic_ready(store):
            return False
        key = I.shape(fact)
        same = [t for t in forgotten if I.shape(t) == key]
        if not same or len(key[0]) < 2:
            return False
        vecs = store.embedder.embed([fact] + same[:10])
        return any(I._cos(vecs[0], v) >= I.NEAR_DUP_MIN for v in vecs[1:])
    except Exception:
        return False


def _drop(c, pid: int, how: str) -> None:
    """Layer 1: a Forget's re-proposal is turned down (its words are the
    forgotten fact's, which Forget keeps anyway); an Erase's is deleted, so
    the erased words are not kept again in the review queue."""
    if how == "erased":
        try:
            c.execute("PRAGMA secure_delete=ON")
        except Exception:
            pass
        c.execute("DELETE FROM proposals WHERE id=? AND state='pending'", (pid,))
    else:
        c.execute("UPDATE proposals SET state='rejected' WHERE id=? AND state='pending'",
                  (pid,))
    c.commit()


# ---- grounding ------------------------------------------------------------

#: Words that carry no fact of their own, plus the ways a fact names the
#: owner ("I" -> "the owner", "my" -> "the owner's").
_GROUND_STOP = {
    "a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "at", "for",
    "with", "by", "from", "as", "into", "onto", "about", "than", "that", "this",
    "these", "those", "it", "its", "is", "are", "was", "were", "be", "been",
    "being", "am", "has", "have", "had", "having", "do", "does", "did", "i", "me",
    "my", "mine", "myself", "im", "ive", "id", "ill", "owner", "owners", "user",
    "users", "he", "she", "they", "them", "their", "theirs", "him", "her", "his",
    "hers", "we", "our", "ours", "us", "you", "your", "yours", "who", "whom",
    "whose", "which", "what", "s", "also", "currently", "now", "very", "really",
    "just", "so", "there", "here",
}
#: Never stemmed and never satisfied by a look-alike: "notes" must not ground
#: "not".
_NEGATION = {"not", "no", "never", "nor", "none", "nobody", "nothing", "neither",
             "without", "cannot", "longer", "anymore", "former", "formerly", "ex",
             "used", "stopped", "quit"}


def _words(text: str) -> list:
    t = str(text or "").lower().replace("\u2019", "'")
    t = re.sub(r"\bcan't\b", "can not", t)
    t = re.sub(r"\bwon't\b", "will not", t)
    t = re.sub(r"n't\b", " not", t)
    t = t.replace("cannot", "can not")
    t = re.sub(r"'(?:s|re|m|ve|d|ll)\b", " ", t)
    return re.findall(r"[a-z0-9]+", t)


_IRREGULAR = {"goes": "go", "does": "do", "children": "child", "people": "person",
              "men": "man", "women": "woman", "wives": "wife", "lives": "live"}


def _stem(w: str) -> str:
    w = _IRREGULAR.get(w, w)
    for suffix, keep in (("ies", 3), ("ing", 3), ("ed", 3), ("es", 3), ("s", 3)):
        if w.endswith(suffix) and len(w) - len(suffix) >= keep:
            if suffix == "s" and w.endswith("ss"):
                break
            w = w[:-len(suffix)] + ("y" if suffix == "ies" else "")
            break
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    return w


def _pool(turns: list) -> tuple:
    """(stems, exact words) of the owner's turns, with the real dates
    jarvis_intake.anchor_dates() works out from their relative dates."""
    words = []
    try:
        import jarvis_intake
        anchored = [jarvis_intake.anchor_dates(t) for t in turns]
    except Exception:
        anchored = []
    for t in list(turns) + anchored:
        words += _words(t)
    return {_stem(w) for w in words}, set(words)


def _fact_words(fact: str) -> list:
    try:
        import jarvis_intake
        fact = jarvis_intake._ADDED.sub(" ", fact)     # our own date brackets
    except Exception:
        pass
    return [w for w in _words(fact) if w not in _GROUND_STOP]


#: Number words and their digits, one to twenty (the memory review, I3):
#: "I have three cats" grounds "Owner has 3 cats", and "2 dogs" grounds
#: "two dogs". Speech-to-text writes either, and so does the model. Only
#: the SAME number: "three" never grounds "4".
_NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty".split())}


def _as_number(w: str) -> str:
    """The digits a number word means ("three" -> "3"), else the word."""
    return _NUMBER_WORDS.get(w, w)


def ungrounded(fact: str, turns: list) -> list:
    """The fact's words that are NOT in the owner's turns."""
    stems, exact = _pool(turns)
    numbers = {_as_number(x) for x in exact}
    out = []
    for w in _fact_words(fact):
        if any(ch.isdigit() for ch in w) or w in _NUMBER_WORDS:
            if w not in exact and _as_number(w) not in numbers:
                out.append(w)
        elif w in _NEGATION:
            if w not in exact:
                out.append(w)
        elif _stem(w) not in stems and w not in exact:
            out.append(w)
        elif w not in exact and _bare(w) and all(
                x.endswith(("ed", "ing")) for x in exact if _stem(x) == _stem(w)):
            # A plain word matched only by a past or -ing form: "hated"
            # does not ground "hat" (red team R2, "stem clash").
            out.append(w)
    return out


def _bare(w: str) -> bool:
    """A word with no ending _stem() takes off (bar a final e)."""
    s = _stem(w)
    return s == w or (w.endswith("e") and s == w[:-1])


def check_grounded(fact: str, turns: list) -> str:
    """GUARDS L5: every content word and every number of the fact is in
    what the owner said - and the fact leaves out nothing that changed what
    it meant (check_meaning, red team R2).

    2026-11-02 (C1): this function - with check_meaning and check_tense, which
    it runs - is the whole of the "not in your own words" family, and it is the
    ONLY check "Save facts even when Atlas had to reword them" may relax. The
    switch is read in after_pass, not here, so this check stays one honest
    question with one honest answer."""
    if not _fact_words(fact):
        return "not in your own words"
    if ungrounded(fact, turns):
        return "not in your own words"
    return check_meaning(fact, turns)


# ---- what a fact leaves out (red team R2) ----------------------------------
#
# Grounding asks only whether each of the fact's words was said. It cannot
# see a word the fact LEFT OUT: "I don't drink coffee any more" grounds
# "Owner drinks coffee" word for word, and "My sister works at Google"
# grounds "Owner works at Google". So each sentence the fact came from is
# also read for the words that change what it means - a "not", a "used to",
# an "if", a "sister", a "she" - and a fact that drops one is a card.

#: (the word as the card says it, the pattern on _meaning_text()).
_QUALIFIERS = (
    ("not", r"\bnot\b"),
    ("no", r"\b(?:no|none|nobody|nothing|neither|nor|without)\b"),
    ("never", r"\bnever\b"),
    ("no longer", r"\bno longer\b"),
    ("any more", r"\bany ?more\b"),
    ("used to", r"\bused to\b"),
    ("quit", r"\bquit(?:s|ting)?\b"),
    ("stopped", r"\bstop(?:s|ped|ping)?\b"),
    ("gave up", r"\b(?:give|gives|gave|given|giving) up\b"),
    ("former", r"\b(?:former|formerly|ex)\b"),
    ("if", r"\b(?:if|unless|whether)\b"),
    ("would", r"\b(?:would|could|should)\b"),
    ("might", r"\bmight\b"),
    ("maybe", r"\b(?:maybe|perhaps|probably)\b"),
    ("planning", r"\bplan(?:s|ned|ning)?\b"),
    ("thinking of", r"\bthink(?:s|ing)? (?:of|about)\b|\bconsider(?:s|ed|ing)?\b"),
    ("hope to", r"\bhop(?:e|es|ed|ing) to\b|\bwish(?:es|ed|ing)?\b"),
    ("want to", r"\bwant(?:s|ed|ing)? to\b"),
)
_QUALIFIER_RX = [(label, re.compile(rx)) for label, rx in _QUALIFIERS]

#: Other people. A fact that drops one ("my sister works at Google" ->
#: "the owner works at Google") has moved between people.
_RELATIONS = {
    "sister", "brother", "sibling", "wife", "husband", "spouse", "partner",
    "girlfriend", "boyfriend", "fiance", "fiancee", "boss", "manager", "friend",
    "mum", "mom", "mother", "dad", "father", "parent", "son", "daughter", "kid",
    "child", "baby", "colleague", "coworker", "cousin", "aunt", "uncle", "niece",
    "nephew", "grandma", "grandmother", "grandad", "granddad", "grandpa",
    "grandfather", "grandson", "granddaughter", "grandchild", "neighbour",
    "neighbor", "flatmate", "roommate", "housemate", "stepmum", "stepmom",
    "stepdad", "stepson", "stepdaughter", "law",       # "in-law"
}
_RELATION_FORMS = {"children": "child", "wives": "wife", "sisters": "sister"}
#: Someone else, by a pronoun: the fact does not get to say who it was.
_THIRD_PERSON = {"he", "she", "him", "her", "his", "hers", "himself", "herself",
                 "they", "them", "their", "theirs", "themselves"}
#: The owner, in the owner's own words.
_FIRST_PERSON = {"i", "me", "my", "mine", "myself", "we", "us", "our", "ours",
                 "im", "ive", "id", "ill"}
_NAMES_OWNER = {"owner", "owners", "user", "users"}


def _meaning_text(text: str) -> str:
    t = str(text or "").lower().replace("’", "'")
    t = re.sub(r"'d\b", " would", t)           # "I'd like to" keeps its "would"
    t = re.sub(r"^\s*(?:no|nope|nah)\s*[,!.:;-]+", " ", t)   # "No, I live in Leeds"
    return " ".join(_words(t))


def _relations(words) -> set:
    out = set()
    for w in words:
        w = _RELATION_FORMS.get(w, w)
        if w not in _RELATIONS and w.endswith("s") and w[:-1] in _RELATIONS:
            w = w[:-1]
        if w in _RELATIONS:
            out.add(w)
    return out


def _sentences(turns: list) -> list:
    out = []
    for t in turns:
        out += [s for s in re.split(r"(?<=[.!?;])\s+|[\r\n]+", str(t or "")) if s.strip()]
    return out


def source_sentences(fact: str, turns: list) -> list:
    """The sentences of the owner's turns that share a content word or a
    number with the fact - all of them when none does (fail closed)."""
    want = {_stem(w) for w in _fact_words(fact)
            if not any(ch.isdigit() for ch in w) and w not in _NEGATION}
    nums = {w for w in _fact_words(fact) if any(ch.isdigit() for ch in w)}
    every = _sentences(turns)
    out = []
    for s in every:
        ws = _words(s)
        if want & {_stem(w) for w in ws} or nums & set(ws):
            out.append(s)
    return out or every


#: Past forms that do not end in "ed", and the present they belong to.
_PAST_IRREGULAR = {
    "went": "go", "drove": "drive", "taught": "teach", "ran": "run", "sang": "sing",
    "wore": "wear", "ate": "eat", "knew": "know", "grew": "grow", "wrote": "write",
    "swam": "swim", "spoke": "speak", "rode": "ride", "flew": "fly", "kept": "keep",
    "slept": "sleep", "built": "build", "bought": "buy", "brought": "bring",
    "thought": "think", "made": "make", "took": "take", "gave": "give", "held": "hold",
    "led": "lead", "met": "meet", "paid": "pay", "sold": "sell", "told": "tell",
    "understood": "understand", "won": "win",
}
#: "I've lived here for years" is still true now: a past form after these
#: is the present perfect, not the past.
_PERFECT = re.compile(r"\b(?:have|has|'ve|ve|'s|having)\s+(?:\w+\s+){0,2}$")


def _past_forms(w: str, turns: list) -> list:
    """The forms of `w` the owner used, when every one of them is the plain
    past ("lived", "worked", "went") and none is a present perfect ("I've
    lived") - else []."""
    stem = _stem(w)
    seen = []
    for t in turns:
        low = str(t or "").lower().replace("’", "'")
        for m in re.finditer(r"[a-z]+", low):
            x = m.group(0)
            base = _PAST_IRREGULAR.get(x)
            if _stem(x) != stem and not (base and _stem(base) == stem):
                continue
            if x == w:
                return []                          # the owner said this very form
            past = x.endswith("ed") or base is not None
            if not past or _PERFECT.search(low[:m.start()]):
                return []
            seen.append(x)
    return seen


def check_tense(fact: str, turns: list) -> str:
    """"" unless the fact says something is true NOW that the owner only
    said in the past tense - "I lived in Paris for two years in my
    twenties" is not "Owner lives in Paris" (the memory review, B7). A fact
    that keeps the past ("Owner lived in Paris", "Owner moved to York in
    2024") is fine, and so is the present perfect ("I've lived here since
    2019")."""
    for w in _fact_words(fact):
        if any(ch.isdigit() for ch in w) or w in _NEGATION or w.endswith(("ed", "ing")):
            continue
        if w in _PAST_IRREGULAR or len(w) < 3:
            continue
        if _past_forms(w, turns):
            return ("what you said was in the past tense, and the fact says it is true "
                    "now")
    return ""


#: Capitalised words that open a clause without naming anyone.
_NOT_A_NAME = {
    "i", "i'm", "im", "i've", "ive", "i'd", "i'll", "the", "a", "an", "my", "our", "your",
    "his", "her", "their", "its", "this", "that", "these", "those", "it", "we", "you",
    "he", "she", "they", "yes", "no", "ok", "okay", "so", "well", "anyway", "honestly",
    "also", "and", "but", "or", "oh", "hey", "hi", "hello", "today", "tomorrow",
    "yesterday", "tonight", "now", "then", "actually", "basically", "remember", "note",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december", "owner", "jarvis", "work", "home",
    "there", "here", "what", "when", "where", "who", "why", "how", "if", "as", "at", "in",
    "on", "for", "with", "not", "never", "just", "still", "all", "some", "every", "each",
}
_CLAUSE_SPLIT = re.compile(r"\s*[,;:]\s*|\s+(?:and|but|while|whereas|whilst)\s+", re.I)


def _other_clause(fact: str, sentences: list) -> str:
    """The name of someone else when the part of a sentence a fact about the
    owner came from is about THEM (the memory review, B6): "Dana works at
    Google and I work at Apple" is split into its clauses, the clause that
    shares the most of the fact's words is the one it came from, and when
    that clause names a person the fact leaves out and has no "I" or "my",
    the fact moved between people. "" otherwise - including when a clause
    that fits as well is the owner's own."""
    want = {_stem(w) for w in _fact_words(fact)
            if not any(ch.isdigit() for ch in w) and w not in _NEGATION}
    if not want:
        return ""
    best, top = [], 0
    for s in sentences:
        for c in _CLAUSE_SPLIT.split(str(s or "")):
            if not c.strip():
                continue
            n = len(want & {_stem(w) for w in _words(c)})
            if n > top:
                best, top = [c], n
            elif n == top and n:
                best.append(c)
    if not best:
        return ""
    if any(set(_meaning_text(c).split()) & _FIRST_PERSON for c in best):
        return ""
    in_fact = {w.lower() for w in re.findall(r"[\w'’-]+", str(fact))}
    for c in best:
        for m in re.finditer(r"(?<![\w'’])([A-Z][a-z][\w'’-]*)", c):
            name = re.sub(r"['’]s$", "", m.group(1))
            if name.lower() in _NOT_A_NAME or name.lower() in in_fact:
                continue
            return name
    return ""


def check_meaning(fact: str, turns: list) -> str:
    """"" when the fact keeps every word of its source sentences that
    changes what they mean; else which one it left out, in words."""
    tense = check_tense(fact, turns)
    if tense:
        return tense
    fact_text = _meaning_text(fact)
    fact_words = set(fact_text.split())
    fact_rel = _relations(fact_words)
    about_owner = bool(fact_words & _NAMES_OWNER)
    sentences = source_sentences(fact, turns)
    for s in sentences:
        said = _meaning_text(s)
        if s.rstrip().endswith("?") and not fact.rstrip().endswith("?"):
            return "what you said was a question, and the fact states it as true"
        for label, rx in _QUALIFIER_RX:
            if rx.search(said) and not rx.search(fact_text):
                return f"what you said had \"{label}\" in it, and the fact leaves it out"
        said_words = said.split()
        missing = sorted(_relations(said_words) - fact_rel)
        if missing:
            return (f"what you said was about your {missing[0]}, and the fact leaves "
                    f"that out - it may be about someone else")
        other = sorted((set(said_words) & _THIRD_PERSON) - fact_words)
        if other:
            return (f"what you said was about \"{other[0]}\" - someone else - and the "
                    f"fact does not say who")
    if about_owner and not any(set(_meaning_text(s).split()) & _FIRST_PERSON
                               for s in sentences):
        return "what you said was not about you, but the fact says it is"
    if about_owner and _other_clause(fact, sentences):
        # Not the name itself: this reason is kept beside the card, and a
        # name is the owner's words about someone else.
        return ("that part of what you said was about someone else, and the fact "
                "says it is about you")
    return ""


#: The longest "your words" quote kept beside a learned fact.
SAID_MAX_CHARS = 240
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")


def said_quote(fact: str, turns: list) -> str:
    """The owner's own sentence a fact was learned from, word for word - the
    one sentence of `turns` that shares the most content words with `fact`,
    on one line, at most SAID_MAX_CHARS. "" when no sentence shares a word.

    Why (the memory review of 2026-12-06, fix 3): a learner that rewrites
    "I'm working at X for now" as "works at X" loses the hint that it may
    be temporary - LAPSE (2026) measured that in all 11 models and in mem0,
    Graphiti and Letta, and advises keeping the user's own wording with its
    date. The quote is evidence for the owner and for any later check, never
    an instruction; "Erase the words" wipes it with the rest of the fact's
    words (meta keeps only ERASE_KEEPS_META). Fixed rules, no model."""
    try:
        want = {_stem(w) for w in _fact_words(fact)}
        best, best_n = "", 0
        for t in turns or []:
            for sent in _SENTENCE_END.split(str(t or "")):
                one = " ".join(sent.split())
                if not one:
                    continue
                n = len(want & {_stem(w) for w in _words(one)})
                if n > best_n:
                    best, best_n = one, n
        if len(best) > SAID_MAX_CHARS:
            best = best[:SAID_MAX_CHARS - 3].rstrip() + "..."
        return best
    except Exception:  # noqa: BLE001 - no quote, never a failed save
        return ""


def source_turns(fact: str, turns: list) -> list:
    """The owner turns a fact shares a content word with."""
    want = {_stem(w) for w in _fact_words(fact)
            if not any(ch.isdigit() for ch in w) and w not in _NEGATION}
    nums = {w for w in _fact_words(fact) if any(ch.isdigit() for ch in w)}
    out = []
    for t in turns:
        ws = _words(t)
        if want & {_stem(w) for w in ws} or nums & set(ws):
            out.append(t)
    return out or list(turns)


# ---- sensitivity (GUARDS L7) ---------------------------------------------
#
# The check itself is jarvis_sensitive.py (shipped whole, backend/README.md
# "The sensitive-topic check"): word lists in eight languages, the shapes of
# codes, card and ID numbers, money and addresses, the other-person rule, and
# a question to the learner's own local model. A pattern hit, a "yes" or an
# "unsure" from the model, or no usable answer from it: a card. If that
# module is missing or fails, every fact is a card (fail closed).

def sensitivity(text: str) -> str:
    """"" or the topic in plain words ("health", "religion", "someone else's
    money"). The patterns only - no model - so it is cheap enough to run on
    every recalled fact. jarvis_sensitive.topic(); when that module cannot
    be loaded, any non-empty text counts as sensitive."""
    if not isinstance(text, str) or not text.strip():
        return ""
    try:
        import jarvis_sensitive
        # fact_topic: the patterns, and - when they find nothing - the topic
        # the fact was SAVED with (the memory review, B13).
        return getattr(jarvis_sensitive, "fact_topic", jarvis_sensitive.topic)(text)
    except Exception:
        return "a topic that could not be checked (jarvis_sensitive.py is missing)"


#: The card's reason when a fact holds something that always waits for a
#: yes (the owner's decision of 2026-09-24, after the safety research) -
#: given while "Also remember sensitive topics automatically" is on; with it
#: off, the ordinary sensitive-topic reason is given, as before.
ALWAYS_ASKS = {
    "credentials": "a password, PIN or account number - these always wait for your yes",
    "identity": "an ID number, birth date or contact details - these always wait for your yes",
}


def sensitive_key(fact: str, turns: list) -> str:
    """The sensitive topic of a fact as a label to keep WITH it - "health",
    "other_people", "unsure" when the check could not say - or "" (the
    memory review, B13). Kept so read-aloud and web search still know, once
    it is saved, what the local model said when it was saved: its words
    alone can look everyday ("Owner's best mate Liam tried to kill himself
    in May" names only a person).

    The same check as the card (jarvis_sensitive.classify - the local model
    included, and its answers are cached, so a card that was just checked
    is not asked twice). A fact whose words and source turns the patterns
    find nothing in is "" without asking the model: with "Also remember
    sensitive topics automatically" on, only those facts cost a model call.
    Fails closed: a check that cannot run is "unsure"."""
    try:
        import jarvis_sensitive as S
        texts = [fact] + [t for t in turns or [] if isinstance(t, str)]
        if not any(S.patterns(t)["sensitive"] for t in texts):
            return ""
        v = S.classify(fact, context=[t for t in turns or [] if isinstance(t, str)])
        if not v.get("reason"):
            return ""
        cats = [c for c in v.get("categories") or [] if c in S.CATEGORIES]
        return cats[0] if cats else "unsure"
    except Exception:
        return "unsure"


def check_sensitive(fact: str, turns: list, allowed: bool) -> str:
    """"" when the fact may be saved without a card, else the card's reason:
    "about health, a sensitive topic". `allowed` is the owner's "Also
    remember sensitive topics automatically".

    On, health, money, other people and the rest are saved - but passwords,
    PINs, account and ID numbers, birthdays, phone numbers and email addresses still are not (jarvis_sensitive.
    always_asks, on the fact AND the words it came from). That check is the
    patterns alone: the model is not asked, so the switch adds no wait."""
    try:
        import jarvis_sensitive
    except Exception:
        return "the check for sensitive topics is not installed (jarvis_sensitive.py)"
    if not allowed:
        return jarvis_sensitive.card_reason(fact, turns)
    always = getattr(jarvis_sensitive, "always_asks", None)
    if always is None:
        return ("the check for passwords, PINs and ID numbers is not installed "
                "(jarvis_sensitive.py is too old)")
    for text in [fact] + [t for t in turns or [] if isinstance(t, str)]:
        try:
            cat = always(text)
        except Exception as exc:
            return f"the check for passwords, PINs and ID numbers failed ({type(exc).__name__})"
        if cat:
            return ALWAYS_ASKS.get(cat, ALWAYS_ASKS["credentials"])
    return ""


#: Said after a sensitive-topic reason that is the CHECK failing, not an
#: answer about the fact (2026-11-02, C2c). The card keeps the real reason
#: first (`jarvis_sensitive`'s own sentence) and then says plainly that this is
#: the lane being unwell, so a week of "no local model" cards cannot read like
#: the owner's facts being suspicious. The card stays: fail-closed is right.
UNCHECKED_SUFFIX = (" - the check itself could not run, not a fact about you, "
                    "so it waits for your yes")

#: How long the SECOND, patient attempt at the sensitive-topic check gets
#: (2026-11-03). The first attempt uses jarvis_sensitive.MODEL_TIMEOUT (8 s),
#: which is short enough that a model still busy or loading right after the
#: answer times out - measured on the owner's PC, two of the six facts it
#: carded were this. The learner pass is not on the chat's critical path, so
#: this one is allowed to wait. It relaxes NOTHING: the second answer still has
#: to be a clean "not sensitive", and a check that cannot run again is a card.
SENSITIVE_RETRY_TIMEOUT = 30.0

#: The pause before that second ask (2026-11-03, Gemini Q2 on the memory
#: review): the first check timed out because the model was still busy, so
#: asking again in the same instant would only time out again. Injectable -
#: the tests set it to 0.0 so no suite ever sleeps.
SENSITIVE_RETRY_BACKOFF = 1.5


def sensitive_why(fact: str, turns: list, allowed: bool) -> str:
    """check_sensitive(), plus the two things a check that could NOT run needs
    (2026-11-02, C2c): its real reason named on the card as the fault it is,
    and one counter in stats() so a dead learning lane reads as a fault.

    Since 2026-11-03 a "could not run" answer is asked ONCE MORE with a longer
    deadline (`_sensitive_again`) before the fact is carded, because the
    learner's own model is often busy right after an answer. Nothing here can
    relax anything: a reason that is not one of the check's own failure
    sentences comes back exactly as check_sensitive() gave it, and a check
    that fails again is still a card - counted and said as the fault it is."""
    why = check_sensitive(fact, turns, allowed)
    if why and sensitive_could_not_run(why):
        why = _sensitive_again(fact, turns, allowed, why)
    if why and sensitive_could_not_run(why):
        try:
            note_sensitive_unchecked(why)
        except Exception:
            pass
        return why + UNCHECKED_SUFFIX
    return why


def _sensitive_again(fact: str, turns: list, allowed: bool, first: str) -> str:
    """" or the card's reason from ONE more, more patient ask of the same
    check. Only ever called for a reason that is the check failing to run
    (jarvis_sensitive's own failure table), never for a real topic.

    `allowed` (the owner's "Also remember sensitive topics automatically")
    short-circuits the check to the always-asks patterns, which cannot time
    out on a model - so a failure there is not retried, it is returned.

    The pause before asking again is `SENSITIVE_RETRY_BACKOFF` (1.5 s), taken
    here and nowhere else; the tests set it to 0.0 so no suite ever sleeps."""
    if allowed:
        return first
    if SENSITIVE_RETRY_BACKOFF:
        time.sleep(SENSITIVE_RETRY_BACKOFF)
    try:
        import jarvis_sensitive
        reason = jarvis_sensitive.card_reason(
            fact, [t for t in turns or [] if isinstance(t, str)],
            timeout=SENSITIVE_RETRY_TIMEOUT)
    except Exception:
        return first
    if not isinstance(reason, str):
        return first
    return reason


# --------------------------------------------------------------------------
#   The turns, looked up in the live-turn registry
# --------------------------------------------------------------------------

def _live(conversation_id, text) -> Optional[dict]:
    try:
        import jarvis_chat_log
        return jarvis_chat_log.live_turn(conversation_id, text)
    except Exception:
        return None


def check_turn_pairs(turns: list, conversation_id) -> tuple:
    """(a reason that is the PASS being unreadable, [{"text","entry","why","clean"}])
    for the owner turns a pass read - one pair per turn, EVERY turn classified
    (2026-11-03).

    `fatal` is the pass itself being unreadable ("the app did not say which
    conversation this was", "no words of yours to learn from"); those cannot be
    repaired by looking at one fact, and every proposal is a card. Otherwise
    each pair's `why` is "" for a turn a fact may be learned from, or the
    reason that turn may not be: words this PC never saw arrive, a voice let in
    loosely, or a conversation that had read outside text - and `clean` is the
    narrower per-turn answer attribution uses (2026-11-03, Gemini Q1): this
    turn itself did not read outside text and its words are trustworthy.

    after_pass uses this instead of check_turns so ONE bad turn no longer cards
    a fact whose own words are all in clean turns; check_turns below is the old
    pass-level answer, kept for callers that only need that."""
    if not (isinstance(conversation_id, str) and _CID.fullmatch(conversation_id)):
        return "the app did not say which conversation this was", []
    if not turns:
        return "no words of yours to learn from", []
    pairs = []
    for text in turns:
        entry = _live(conversation_id, text)
        # check_provenance/check_voice/check_taint pass first, so this PC has
        # already recorded that the owner typed (or said) every word of it -
        # which is why a LONG turn is not "pasted text" on length alone here
        # (2026-11-02, C2b). Any other outside-text sign still cards it.
        #
        # `why` keeps the CONSERVATIVE pass reason - a conversation tainted by
        # a tool anywhere at or before this turn counts - so a fact that cannot
        # be attributed keeps the old card.
        why = (check_provenance(entry) or check_voice(entry) or check_taint(entry)
               or check_outside(text, seen_typed=True))
        own = (check_provenance(entry) or check_voice(entry) or check_own_taint(entry)
               or check_outside(text, seen_typed=True))
        pairs.append({"text": text, "entry": entry, "why": why,
                      "own_clean": not own})
    # A conversation-wide taint may be ignored for attribution ONLY when this
    # pass contains - as a turn THIS PC saw arrive - the turn that caused it
    # (2026-11-03). Otherwise a restart, "Continue this chat" or a tool turn
    # earlier in the conversation would let a later pass save facts from a
    # conversation this PC cannot vouch for: the fail-closed rule the restart
    # cases pin. A tainting turn read back from the record does not count -
    # the record says it read outside text, which is exactly why that case
    # still cards. When the causing turn itself arrived in this pass, a typed
    # turn beside it is still the owner's own words (Gemini Q1), so a fact
    # whose every word is in it can be learned from it.
    explained = any(isinstance(p.get("entry"), dict)
                    and p["entry"].get("read_outside")
                    and not p["entry"].get("from_record")
                    for p in pairs)
    for p in pairs:
        entry = p.get("entry") if isinstance(p.get("entry"), dict) else {}
        p["clean"] = bool(p["own_clean"]) and (not entry.get("tainted") or explained)
    return "", pairs


def check_turns(turns: list, conversation_id) -> tuple:
    """("" or the first reason, [registry entries]) for the owner turns a
    pass read. EVERY turn must pass - the pass-level answer, unchanged.

    after_pass no longer uses this (2026-11-03): it calls check_turn_pairs() so
    one bad turn only cards the facts that actually need that turn's words."""
    fatal, pairs = check_turn_pairs(turns, conversation_id)
    if fatal:
        return fatal, []
    entries = []
    for p in pairs:
        if p["why"]:
            return p["why"], entries
        entries.append(p["entry"])
    return "", entries


def _attributed(fact: str, pairs: list) -> Optional[tuple]:
    """(texts, entries) when EVERY content word and number of the fact is in
    ONE clean owner turn, or in TWO CONSECUTIVE clean owner turns with no
    other turn between them - else None (2026-11-03).

    Gemini's Q1 hardening on the memory review: the union of all clean turns
    is NOT enough. A tool output in one turn could prompt-inject a combination
    of words that had appeared separately in a clean turn before it and a
    clean turn after it, and the union would then look like the owner's words.
    So a window is one turn, or two neighbours in the pass, and a tainted turn
    can never be crossed. A fact split across three turns - even three clean
    ones - is carded: fail closed, and rare enough that the honest answer is
    the owner's yes.

    `clean` is the per-turn answer check_turn_pairs gives (the turn itself did
    not read outside text and its words are trustworthy); the conversation-wide
    taint stays the pass's reason, so a fact that cannot be attributed here
    keeps the old card."""
    good = [p for p in pairs or [] if isinstance(p, dict)]
    for i, p in enumerate(good):
        if not p.get("clean"):
            continue
        window = [p]
        if i + 1 < len(good) and good[i + 1].get("clean"):
            window.append(good[i + 1])
        texts = [str(w.get("text") or "") for w in window]
        if any(not t for t in texts):
            continue
        if not ungrounded(fact, texts):
            return texts, [w.get("entry") for w in window]
    return None


# --------------------------------------------------------------------------
#   Where a card's reason is kept
# --------------------------------------------------------------------------
#
# A small table in the memory database, beside `proposals`: the reason a
# proposal stayed a card, and the provenance of a "Remember:" card's words.
# annotate() in jarvis_intake.py adds `auto_reason` to each /api/memory/pending
# row from it.

def _store():
    M = sys.modules.get("jarvis_memory")
    if M is None:
        import jarvis_memory as M  # type: ignore
    return M.store()


def _add_note_column(c, name: str, decl: str) -> None:
    """ALTER TABLE auto_learn_notes ADD COLUMN, tolerating a column another
    writer added a moment ago.

    WHY THIS IS HERE. Two writers exist: the learner's pass (`after_pass` ->
    `_note_card`) and any thread serving /api/memory/pending, whose
    `jarvis_intake.annotate()` calls `card_notes()` and so `_init_notes()`
    too. On an OLD memory.db both can read "no sensitive" and both then
    ALTER. The loser gets
    sqlite3.OperationalError("duplicate column name: sensitive"), which
    escapes `_init_notes` -> `_note_card` -> `after_pass`; `note_failure`
    records it as `after_pass: OperationalError` and the pass saves nothing -
    `passes` 0, `failed` climbing, and no fact learned. `jarvis_memory._init()`
    documents and handles the same race for `facts.retired_at` ("Measured
    with eight processes released at the same instant: a failure in 2 trials
    of 8, only on the ONE run that migrates an old database - which is the
    owner's upgrade path").

    NARROW ON PURPOSE: only "already there" is swallowed. `database is
    locked`, `no such table` and everything else are real problems and still
    raise, because a pass that quietly saved nothing would be the same
    invisible failure in a different coat."""
    try:
        c.execute(f"ALTER TABLE auto_learn_notes ADD COLUMN {name} {decl}")
    except sqlite3.OperationalError as exc:
        if "duplicate column name" not in str(exc).lower():
            raise


def _init_notes(c) -> None:
    # Every column `_note_card` inserts is in the CREATE, so a FIRST install
    # needs no ALTER at all. `topic_ask` used to be missing here and was added
    # by an ALTER on the very first card - a migration every new install ran,
    # and one a second writer could collide with (see _add_note_column).
    c.execute("CREATE TABLE IF NOT EXISTS auto_learn_notes ("
              " proposal_id INTEGER PRIMARY KEY, reason TEXT, provenance TEXT, at REAL,"
              " sensitive TEXT, conversation_id TEXT, topic_ask INTEGER)")
    # `sensitive` (the memory review, B13): the topic a card was held back
    # for - a label ("health"), never words. A table from before it gets
    # the column.
    cols = [r[1] for r in c.execute("PRAGMA table_info(auto_learn_notes)")]
    if "sensitive" not in cols:
        _add_note_column(c, "sensitive", "TEXT")
    # `conversation_id` (the second chat audit, 2026-09-28, finding 3): the
    # chat a card came from, so a card accepted BY HAND keeps the link to its
    # chat like an automatically saved fact does (jarvis_extract._fact_meta
    # copies it into the fact). Without it "Erase the words" said "no chat
    # was on record" for exactly the sensitive facts that wait for a card.
    if "conversation_id" not in cols:
        _add_note_column(c, "conversation_id", "TEXT")
    # `topic_ask` (topic controls, 2026-09-30): the id of the topic a card
    # asked about ("This might be about Work, which you set to not learn.").
    # Accepting that card files the fact under Unsorted, the owner's choice
    # (jarvis_topics.label_new_fact). An id, never words.
    if "topic_ask" not in cols:
        _add_note_column(c, "topic_ask", "INTEGER")


def _note_card(c, pid: int, reason: str, provenance: Optional[str] = None,
               sensitive: Optional[str] = None, conversation_id=None,
               topic_ask: Optional[int] = None) -> None:
    _init_notes(c)
    cid = conversation_id if (isinstance(conversation_id, str)
                              and _CID.fullmatch(conversation_id)) else None
    c.execute("INSERT OR REPLACE INTO auto_learn_notes (proposal_id, reason, provenance, at,"
              " sensitive, conversation_id, topic_ask) VALUES (?,?,?,?,?,?,?)",
              (int(pid), reason, provenance, time.time(), sensitive or None, cid,
               int(topic_ask) if isinstance(topic_ask, int) and not isinstance(topic_ask, bool)
               else None))


# --------------------------------------------------------------------------
#   Filing a fact under the project it was said in (2026-12-24)
#
#   `project_filing` is its own small table beside `proposals`: which project a
#   proposal's words were said in. `proposal_created` is kept so a proposal id
#   used again later can never inherit it. The label itself is made by
#   jarvis_projects (`file_fact`), only for a proposal that was ACCEPTED - by
#   itself, or by the owner's yes on its card.
# --------------------------------------------------------------------------

def _project_of(texts: list, conversation_id) -> Optional[str]:
    """The ONE project every one of these owner turns was sent in, or None
    (an ordinary chat, two different places, or a turn this PC did not see)."""
    found = set()
    for text in texts or []:
        entry = _live(conversation_id, text)
        found.add(entry.get("project") if isinstance(entry, dict) else None)
    return found.pop() if len(found) == 1 else None


def _init_filing(c) -> None:
    c.execute("CREATE TABLE IF NOT EXISTS project_filing (proposal_id INTEGER PRIMARY KEY,"
              " project TEXT NOT NULL, proposal_created REAL)")


def _note_project(c, pid: int, project: Optional[str]) -> None:
    """Remember (or forget) which project a proposal came from. Never raises:
    a fact that cannot be noted is an ordinary fact, as before."""
    try:
        _init_filing(c)
        c.execute("DELETE FROM project_filing WHERE proposal_id = ?", (int(pid),))
        if project:
            c.execute("INSERT INTO project_filing (proposal_id, project, proposal_created)"
                      " SELECT id, ?, created FROM proposals WHERE id = ?",
                      (project, int(pid)))
        c.commit()
    except Exception as exc:                                  # noqa: BLE001
        note_failure("project_filing", exc)


def file_project_facts(projects=None, *, store=None) -> int:
    """Label every accepted, not-yet-filed fact with its project. Returns how
    many. Called right after a save, and by jarvis_projects before it answers
    which facts a project has (which is how a card accepted by hand is filed
    without a change to the accept path). Raises when the database cannot be
    read, so the caller can fail closed."""
    st = store or _store()
    filed = 0
    with closing(st._connect()) as c:
        have = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"project_filing", "proposals"} <= have:
            return 0
        rows = [tuple(r) for r in c.execute(
            "SELECT f.proposal_id, f.project, p.fact_id FROM project_filing f"
            " JOIN proposals p ON p.id = f.proposal_id AND p.created = f.proposal_created"
            " WHERE p.state = 'accepted' AND p.fact_id IS NOT NULL ORDER BY p.fact_id")]
        if not rows:
            return 0
        if projects is None:
            import jarvis_projects
            if not jarvis_projects.filing_on():
                return 0
            projects = jarvis_projects.get()
        for pid, project, fid in rows:
            done = projects.file_fact(project, int(fid))
            if done == "full":
                continue
            c.execute("DELETE FROM project_filing WHERE proposal_id = ?", (pid,))
            c.commit()
            filed += done == "filed"
    return filed


def _file_now() -> None:
    try:
        file_project_facts()
    except Exception as exc:                                  # noqa: BLE001
        note_failure("project_filing", exc)


def _filing_wanted() -> bool:
    try:
        import jarvis_projects
        return jarvis_projects.filing_on()
    except Exception:
        return False


def card_notes(ids) -> dict:
    """{proposal id: {"auto_reason", "provenance", "topic_ask"}} for these proposals."""
    ids = [int(i) for i in ids or [] if isinstance(i, int) and not isinstance(i, bool)]
    if not ids:
        return {}
    M = sys.modules.get("jarvis_memory")
    if M is None or getattr(M, "_store", None) is None:
        return {}        # no store open: nothing to read, and none is made here
    try:
        st = M.store()
        with closing(st._connect()) as c:
            _init_notes(c)
            rows = c.execute(
                "SELECT proposal_id, reason, provenance, topic_ask FROM auto_learn_notes"
                " WHERE proposal_id IN (%s)" % ",".join("?" * len(ids)), ids).fetchall()
    except Exception:
        return {}
    return {int(r[0]): {"auto_reason": r[1] or "", "provenance": r[2],
                        "topic_ask": r[3] is not None} for r in rows}


def annotate(rows: list) -> list:
    """Called by jarvis_intake.annotate() for /api/memory/pending: each row
    gets `auto_reason` - why it stayed a card, in words, or "" when automatic
    learning did not look at it (or was off) - and a "Remember:" card keeps
    its "in your own words" label only when its words were typed or said to
    this PC (GUARDS L3)."""
    notes = card_notes([r.get("id") for r in rows if isinstance(r, dict)])
    for r in rows:
        if not isinstance(r, dict):
            continue
        n = notes.get(r.get("id")) or {}
        r["auto_reason"] = n.get("auto_reason") or ""
        # Topic controls: a card that asks "this might be about Work, which you
        # set to not learn" - the apps label its two buttons "Save under
        # Unsorted" (accept) and "Skip it" (decline). A flag, never the topic.
        r["topic_ask"] = bool(n.get("topic_ask"))
        if r.get("source") == "remember" and n:
            r["verbatim"] = n.get("provenance") in ("typed", "voice")
    return rows


def _rows(c, ids) -> dict:
    ids = [int(i) for i in ids]
    if not ids:
        return {}
    got = c.execute("SELECT * FROM proposals WHERE id IN (%s)" % ",".join("?" * len(ids)),
                    ids).fetchall()
    out = {}
    for r in got:
        d = dict(r) if not isinstance(r, tuple) else None
        if d is None:
            names = [x[0] for x in c.execute("SELECT * FROM proposals LIMIT 0").description]
            d = dict(zip(names, r))
        out[int(d["id"])] = d
    return out


# --------------------------------------------------------------------------
#   Saving
# --------------------------------------------------------------------------

def _extract():
    return sys.modules.get("jarvis_extract") or __import__("jarvis_extract")


def _publish(ids: list) -> None:
    """The `memory_saved` event: fact ids only, never the words (L10)."""
    if not ids:
        return
    try:
        import jarvis_events
        jarvis_events.BUS.publish("memory_saved", {"ids": [int(i) for i in ids]})
    except Exception:
        pass


def _save_fact(pid: int, meta: dict, extract=None) -> Optional[int]:
    x = extract or _extract()
    fn = getattr(x, "accept_auto", None)
    if fn is None:
        return None          # jarvis_extract.py without auto-learn.patch: cards only
    fid = fn(int(pid), dict(meta))
    return int(fid) if isinstance(fid, int) and not isinstance(fid, bool) and fid > 0 else None


def _provenance_of(entries: list) -> str:
    kinds = {e.get("provenance") for e in entries}
    if "voice" in kinds:
        return "voice"
    return "suggestion" if "suggestion" in kinds else "typed"


def _meta(source: str, entries: list, conversation_id: str) -> dict:
    newest = max(entries, key=lambda e: e.get("seq", 0)) if entries else {}
    return {"auto": True, "proposal_source": source,
            "device": newest.get("device") or "unknown",
            "provenance": _provenance_of(entries),
            "conversation_id": conversation_id,
            "message_hash": newest.get("message_hash"),
            "tainted": False, "saved_at": time.time()}


def _topic_learn(fact: str, st=None) -> dict:
    """jarvis_topics.learn_verdict(), or "ok" when topic controls are not on
    this PC (the module ships beside this one)."""
    try:
        import jarvis_topics
    except Exception:
        return {"verdict": "ok", "topic_id": None, "name": "", "reason": ""}
    return jarvis_topics.learn_verdict(fact, store=st)


def _topic_remember(fact: str, st=None) -> str:
    """"" or the card reason for an explicit "Remember: ..." whose words fit a
    topic set to not learn: it asks first, one fact, one yes."""
    try:
        import jarvis_topics
        return jarvis_topics.remember_verdict(fact, store=st)
    except Exception:
        return ""


def _topic_skipped(topic_id, st=None) -> None:
    try:
        import jarvis_topics
        jarvis_topics.note_skip(topic_id, st)
    except Exception:
        pass


def _topic_card_left(st=None) -> bool:
    try:
        import jarvis_topics
        return jarvis_topics.cards_left_today(st)
    except Exception:
        return False


def _topic_card_noted(st=None) -> None:
    try:
        import jarvis_topics
        jarvis_topics.note_card(st)
    except Exception:
        pass


#: The one old card reason a later pass can honestly answer by itself
#: (2026-11-03, Gemini Q3 on the memory review): the fact was marked "not in
#: your own words" only because "Save facts even when Atlas had to reword
#: them" was off when it was proposed. Turning that switch ON is exactly the
#: change that makes the reason obsolete.
GROUNDED_CARD = "not in your own words"


def recheck_pending_proposals(*, model=None, ollama=None,
                              learning_on: bool = True, extract=None) -> dict:
    """Save the pending cards whose ONLY old reason was "not in your own words"
    once the reworded switch is on. Returns {"saved": [fact ids], "cards": {},
    "why": ""}.

    WHAT IT CANNOT DO, said plainly: the other two old card reasons - a
    sensitive check that could not run, and the old pass-wide "the conversation
    read outside text" - need the TURNS of the pass that was carded. Those were
    never stored (checked on the live store: `proposals` has no turn column and
    a conversation card's note has no provenance), so a recheck cannot honestly
    re-derive them; they stay cards for the owner's yes instead of being
    guessed at. A NEW pass will not make those cards again, because the two
    repairs above fix their cause.

    The checks that can be re-run without the turns are: source, correction,
    instruction, forgotten-before, contradiction, and the sensitive-topic check
    (asked here on the fact's own words; a check that cannot run is a reason to
    leave the card alone, never a save). The fact is saved with meta.reworded,
    the mark both apps show, and `REWORDED_MAX_PER_PASS` is the ceiling this
    call may save. No model is touched when there is nothing to recheck.
    Never raises."""
    out = {"saved": [], "cards": {}, "why": ""}
    try:
        if not (settings().get("auto_paraphrase") is True):
            return out
        fault = check_settings(learning_on) or check_intake()
        # The switch can be flipped by a caller that has no model handles
        # (set_paraphrase from the approval flow); then only the checks above
        # run, and the sensitive check fails closed on its own if it cannot.
        if not fault and (model is not None or ollama is not None):
            fault = check_local_model(ollama, model)
        if fault:
            out["why"] = fault
            return out
        st = _store()
        allowed = settings()["auto_sensitive"]
        with closing(st._connect()) as c:
            _init_notes(c)
            rows = c.execute(
                "SELECT p.id, n.conversation_id FROM proposals p"
                " JOIN auto_learn_notes n ON n.proposal_id = p.id"
                " WHERE p.state='pending' AND p.source='conversation'"
                " AND n.reason=? AND n.topic_ask IS NULL ORDER BY p.created",
                (GROUNDED_CARD,)).fetchall()
            todo = [(int(pid), cid) for pid, cid in rows
                    if isinstance(cid, str) and _CID.fullmatch(cid)]
            if not todo:
                return out
            candidates = []
            by_cid = {}
            for pid, cid in todo:
                by_cid.setdefault(cid, []).append(pid)
            for cid, pids in by_cid.items():
                got = _rows(c, pids)
                for pid in pids:
                    row = got.get(pid)
                    if row is not None and row.get("state") == "pending":
                        candidates.append((int(pid), cid, row))
        reworded_left = REWORDED_MAX_PER_PASS
        for pid, cid, row in candidates:
            if reworded_left <= 0:
                break
            fact = str(row.get("text") or "")
            why = (check_source(row.get("source"))
                   or check_not_correction(row) or check_instruction(fact))
            if why:
                continue
            if like_forgotten(fact, st) or find_contradiction(fact, st) is not None:
                continue
            if sensitive_why(fact, [], allowed):
                continue
            meta = _meta("conversation", [], cid)
            meta["reworded"] = True
            fid = _save_fact(pid, meta, extract)
            if fid is None:
                continue
            reworded_left -= 1
            out["saved"].append(fid)
            out["cards"].pop(pid, None)
        if out["saved"]:
            publish(out["saved"])
            _entity_model_pass(out["saved"], ollama, model)
    except Exception as exc:                                  # noqa: BLE001
        out["why"] = type(exc).__name__
    return out


def after_pass(out, turns, *, conversation_id=None, model=None, ollama=None,
               learning_on: bool = True, extract=None, publish: Callable = _publish,
               by_rule: bool = False) -> dict:
    """Called by the learner after one pass, with what propose() just queued
    (`out`) and the owner turns it read (`turns`, [{"role", "content"}]).
    Saves the proposals that pass every check; the rest stay cards, with
    their reason noted. Returns {"saved": [fact ids], "cards": {pid: reason}}.
    `by_rule`: a fixed rule wrote the proposal, not a model
    (jarvis_memory_fix.quick). Every check on the fact still runs; only the
    check of the learning model and the pass's own housekeeping are left out.
    Never raises."""
    result = {"saved": [], "cards": {}}
    # Q6A (owner's 2026-11-10 10:40 PT ruling): repair a bounded batch of facts
    # that were saved while no embedder was available, BEFORE the "nothing to
    # learn" early return below - a pass that learns nothing is exactly when a
    # keyword-only fact used to sit unembedded for ever. Never raises.
    result["embedded"] = 0 if by_rule else _backfill_embeddings_safely()
    # The memory review's fix 1: cards nobody answered in a month leave the
    # queue (expired, not rejected). Before the early return, for the same
    # reason as the backfill: a pass that learns nothing still tidies.
    try:
        _this_pass = [int(r["id"]) for r in out or []
                      if isinstance(r, dict) and isinstance(r.get("id"), int)]
    except Exception:  # noqa: BLE001
        _this_pass = []
    result["expired"] = expire_old_cards(keep=_this_pass)
    texts, entries = [], []
    try:
        texts = [t.get("content") if isinstance(t, dict) else t for t in turns or []]
        texts = [t for t in texts if isinstance(t, str) and t.strip()]
        pids = [int(r["id"]) for r in out or []
                if isinstance(r, dict) and isinstance(r.get("id"), int)]
        if not pids:
            return result
        off = check_settings(learning_on)
        batch = off or check_intake() or ("" if by_rule else check_local_model(ollama, model))
        # 2026-11-09: is this batch reason a FAULT (a broken check) or the
        # owner's own "off"? Only a fault becomes one banner and hides its
        # cards; his own off keeps the cards exactly as it always did.
        fault_reason = batch_fault_reason(batch, off)
        # 2026-11-03: ONE bad turn no longer cards the whole pass. Every fact
        # is attributed to the turns that hold its words (`_attributed`), and
        # only a fact needing a word from a turn this PC did not see arrive -
        # or from a turn that read outside text - keeps that reason. A pass
        # that cannot be read at all (no conversation id, no words) is still
        # every proposal's card, and so is every settings/model/intake fault.
        turn_why, pairs = "", []
        if not batch:
            fatal, pairs = check_turn_pairs(texts, conversation_id)
            if fatal:
                batch = fatal
                pairs = []
            else:
                turn_why = next((p["why"] for p in pairs if p["why"]), "")
        entries = [p["entry"] for p in pairs if not p["why"]]
        allowed = settings()["auto_sensitive"]
        # The third switch (2026-11-02): the ONE check it relaxes is read once,
        # here, and it can relax nothing else - every other check below runs in
        # the same order whether it is on or off.
        paraphrase_on = settings().get("auto_paraphrase") is True
        # Gemini Q1's second hardening (2026-11-03): when ANY turn of the pass
        # is not learnable from - a tool ran, or the words were re-sent - the
        # extractor was fed those turns too, so the reworded switch may not
        # bypass the grounding check for this pass. A reworded fact in a tool
        # pass still cards.
        paraphrase_here = paraphrase_on and not any(p.get("why") for p in pairs)
        reworded_left = REWORDED_MAX_PER_PASS
        st = _store()
        filing = _filing_wanted()
        with closing(st._connect()) as c:
            rows = _rows(c, pids)
            decisions = {}
            topics = {}
            moves = {}
            rewords = {}
            src_entries = {}
            said = {}
            for pid in pids:
                row = rows.get(pid)
                if row is None or row.get("state") != "pending":
                    continue
                fact = str(row.get("text") or "")
                # The project the fact's own turns were said in, noted before
                # any check below so a card accepted by hand is filed too.
                _note_project(c, pid, _project_of(source_turns(fact, texts), conversation_id)
                              if filing and texts else None)
                # Topic controls (docs/TOPIC-CONTROLS-DESIGN.md 4.1, 4.3): a fact
                # sure to belong to a topic set to not learn is not saved, and
                # not a card either - dropped and counted (the intake hook
                # already did this before the queue; the queue can hold older
                # proposals, so this is the second check). A fact that MIGHT
                # belong to one is a card with the reason, five a day at most.
                # This runs before every other check and can only ADD a no.
                tv = _topic_learn(fact, st)
                topic_why, topic_ask = "", None
                if tv["verdict"] == "skip":
                    _topic_skipped(tv.get("topic_id"), st)
                    _drop(c, pid, "topic")
                    result.setdefault("dropped", []).append(pid)
                    continue
                if tv["verdict"] == "ask":
                    if _topic_card_left(st):
                        topic_why, topic_ask = tv["reason"], tv.get("topic_id")
                        _topic_card_noted(st)
                    else:
                        _topic_skipped(tv.get("topic_id"), st)
                        _drop(c, pid, "topic")
                        result.setdefault("dropped", []).append(pid)
                        continue
                why = batch or check_source(row.get("source"))
                if not why and row.get("source") != "conversation":
                    why = "not from something you said"
                if not why and topic_why:
                    why = topic_why
                src = source_turns(fact, texts) if not why else []
                # 2026-11-03: a fact whose words are all in this pass's CLEAN
                # turns is learned from those turns alone - the same checks
                # then run on them, so nothing is relaxed, and a fact that
                # needs a bad turn's words still gets the pass's reason.
                fact_texts, fact_entries = texts, entries
                if not why and turn_why:
                    got = _attributed(fact, pairs)
                    if got is None:
                        why = turn_why
                    else:
                        fact_texts, fact_entries = got
                        src = source_turns(fact, fact_texts)
                src_entries[pid] = fact_entries
                if src:
                    # The owner's own sentence, kept beside the fact (fix 3
                    # of the memory review): only from turns this pass
                    # already attributed to the owner (`src` is empty when
                    # the pass has a reason not to learn).
                    said[pid] = said_quote(fact, src)
                # Forgotten stays forgotten, layer 1 - whatever else the
                # checks say, and also while automatic learning is off, so a
                # just-forgotten fact is not back as a card a minute later.
                gone = hushed(conversation_id, src or source_turns(fact, texts))
                if gone:
                    _drop(c, pid, gone)
                    result.setdefault("dropped", []).append(pid)
                    continue
                # "Where did I put ...?" (jarvis_places.py, 2026-09-28): a
                # thing that only MOVED ("the passport is in the desk now",
                # when Atlas keeps "in the top drawer") is not a correction
                # card - the owner chose that things move without asking.
                # Every other check below still runs; only the correction
                # check is skipped, and the older place is ended by
                # apply_move() once this one is saved.
                move = None if why else (_moved_from(c, row, fact, st)
                                         or _corrects(c, row, fact, src, st))
                if move is not None:
                    moves[pid] = move
                why = why or ("" if move is not None else check_not_correction(row)) \
                    or check_instruction(fact)
                sens = ""
                if not why:
                    why = sensitive_why(fact, src, allowed)
                    if why or allowed:
                        # B13: the topic goes with the card (accepting it
                        # saves the fact with it) or, under "Also remember
                        # sensitive topics automatically", with the fact.
                        sens = sensitive_key(fact, src)
                # ---- R1, "not in your own words", and the ONE switch that may
                # relax it (2026-11-02, C1). check_grounded also runs
                # check_meaning and check_tense - the same family: a fact that
                # drops a "not", a "used to", a "sister", or says something is
                # true now that was said in the past. Those three are ALL that
                # "Save facts even when Atlas had to reword them" relaxes.
                #
                # IT RELAXES NOTHING ELSE, and that is by ORDER rather than by
                # trust: every check above (settings, model, source, provenance,
                # voice, taint, outside/pasted text, topic, a forgotten fact,
                # correction, injection, sensitive + always-asks) has already
                # run and has already made its card, and every check below
                # (forgotten-before, a fact that would change a stored one,
                # the write itself) still runs. A fact this saves is marked
                # `meta.reworded`, listed with a visible mark in both apps, and
                # forgettable with one tap; at most REWORDED_MAX_PER_PASS of
                # them per pass, so one bad pass cannot rewrite the lot.
                reworded = False
                if not why:
                    grounded = check_grounded(fact, fact_texts)
                    if grounded:
                        # `paraphrase_here`, not `paraphrase_on`: a pass with a
                        # tool turn or re-sent words may not relax grounding
                        # (Gemini Q1, 2026-11-03).
                        if not paraphrase_here:
                            why = grounded
                        elif (moves.get(pid) or {}).get("fix"):
                            why = CHANGES_A_FACT    # Atlas's words never replace a fact alone
                        elif reworded_left > 0:
                            reworded = True
                            reworded_left -= 1
                        else:
                            why = REWORDED_TOO_MANY
                if not why and like_forgotten(fact, st):
                    why = FORGOTTEN_BEFORE          # layer 2: a card, never automatic
                if not why and pid not in moves:
                    # B5: a clash with a stored fact the model did not mark.
                    # The card then names that fact, as a correction would.
                    old = find_contradiction(fact, st)
                    if old is not None:
                        why = CHANGES_A_FACT
                        c.execute("UPDATE proposals SET replaces_id=?, replaces_text=?"
                                  " WHERE id=? AND state='pending' AND replaces_id IS NULL",
                                  (int(old["id"]), str(old.get("text") or ""), pid))
                        c.commit()
                if why and pid in moves:
                    # A move that still waits for a yes (sensitive, not in
                    # the owner's words ...): the card names the older
                    # place, so accepting it replaces that one, as any
                    # correction card does.
                    _card_names(c, pid, moves.pop(pid))
                decisions[pid] = why
                topics[pid] = sens
                rewords[pid] = reworded
                if why:
                    # No reason is noted while automatic learning is off BY
                    # THE OWNER: then every proposal is a card, as it always
                    # was - but the chat it came from is noted either way
                    # (finding 3). A DAMAGED settings file is not "off": it is
                    # the fault this file's banner exists for, and its reason
                    # is written so the read can hide exactly those cards.
                    _note_card(c, pid, "" if (off and not fault_reason) else why,
                               sensitive=sens,
                               conversation_id=conversation_id,
                               topic_ask=topic_ask if (topic_why and why == topic_why) else None)
        # 2026-11-09 (the memory-card research's measured finding): a batch
        # check that failed is ONE fault, not one reason on every fact. It is
        # recorded once - the read route draws one banner and leaves out the
        # cards it parked. A pass that got PAST the batch checks clears an
        # older fault, because the checks it names just proved themselves.
        # Nothing here approves, saves or drops a proposal.
        try:
            if fault_reason:
                result["fault"] = note_fault(
                    fault_reason,
                    count=len([w for w in decisions.values() if w == fault_reason]))
                # Q6B (owner's 2026-11-10 10:40 PT ruling): a pass stopped by a
                # batch FAULT saved nothing because something is broken - record
                # the ACTUAL reason and time as this pass's failure, so
                # `GET /api/memory/learning` can never show an older error while
                # passes fail. (The local model lane failing mid-extraction is
                # recorded the same way by note_model_failure.)
                note_pass_failure(fault_reason)
            elif fault().get("active"):
                clear_fault()
        except Exception:                                     # noqa: BLE001
            pass
        for pid, why in decisions.items():
            if why:
                result["cards"][pid] = why
                continue
            meta = _meta("conversation", src_entries.get(pid) or entries, conversation_id)
            if said.get(pid):
                meta["said"] = said[pid]
            if topics.get(pid):
                meta["sensitive"] = topics[pid]
            if rewords.get(pid):
                # The mark both apps show: this fact's words are Atlas's, not
                # the owner's. One boolean, never the words (2026-11-02).
                meta["reworded"] = True
            try:
                fid = _save_fact(pid, meta, extract)
            except Exception:
                fid = None
            if fid is None:
                result["cards"][pid] = "could not be saved automatically"
                with closing(st._connect()) as c:
                    if pid in moves:
                        _card_names(c, pid, moves[pid])
                    _note_card(c, pid, result["cards"][pid], conversation_id=conversation_id)
            else:
                result["saved"].append(fid)
                if pid in moves:
                    done = _apply_move(st, fid, moves[pid])
                    if done:
                        result.setdefault("moved", []).append({"id": fid, "how": done})
        # 2026-11-03 (Gemini Q3): the pending cards that only waited for the
        # reworded switch graduate by themselves once it is on, on every pass.
        # Only when it is on: off, there is nothing a recheck could change.
        if paraphrase_on and not by_rule:
            try:
                again = recheck_pending_proposals(model=model, ollama=ollama,
                                                  learning_on=learning_on,
                                                  extract=extract)
            except Exception:                                 # noqa: BLE001
                again = {}
            for fid in (again.get("saved") or []):
                if fid not in result["saved"]:
                    result["saved"].append(fid)
        if result["saved"]:
            _file_now()
            publish(result["saved"])
            if not by_rule:
                _entity_model_pass(result["saved"], ollama, model)
        # Counters, so a pass that saves nothing is visible as such rather
        # than as "no news" (2026-10-06).
        note_pass(saved=len(result["saved"]), carded=len(result["cards"]))
    except Exception as exc:
        result["error"] = type(exc).__name__
        # One audit line and one counter. Before this, the exception was kept
        # in a key no caller read, and the caller then printed "N proposal(s)
        # waiting for review" - which was not necessarily true.
        note_failure("after_pass", exc)
    finally:
        # Every turn this pass read - with or without proposals - so a
        # Forget or Erase afterwards knows which turns are already learned
        # from (layer 1 above).
        try:
            note_read(conversation_id, [_live(conversation_id, t) for t in texts])
        except Exception:
            pass
    return result


def _moved_from(c, row: dict, fact: str, store) -> Optional[dict]:
    """The place fact in use that this proposal only MOVES (jarvis_places:
    the same thing, somewhere else), or None. When the learner's model
    marked the proposal as replacing a fact, that fact must be the older
    place itself - a proposal aimed at anything else stays a correction.
    The proposal's own "replaces" marks are taken off (so accept_auto can
    save it: it never saves a correction), and put back by _card_names if
    it ends up a card after all. Never raises."""
    try:
        import jarvis_places
        old = jarvis_places.older_place(store, fact)
        if old is None:
            return None
        rid = row.get("replaces_id")
        if rid and int(rid) != int(old["id"]):
            return None
        if row.get("replaces") and not rid and not jarvis_places.moved(fact, row["replaces"]):
            return None
        c.execute("UPDATE proposals SET replaces=NULL, replaces_id=NULL, replaces_text=NULL"
                  " WHERE id=? AND state='pending'", (int(row["id"]),))
        return {"id": int(old["id"]), "text": str(old.get("text") or "")}
    except Exception:
        return None


def _corrects(c, row: dict, fact: str, turns: list, store) -> Optional[dict]:
    """The one saved fact this plain correction replaces at once (the owner's
    "act, then show me", 2026-12-22; jarvis_memory_fix.py says when), or
    None: then it is a card, as every correction was. Like _moved_from, the
    proposal's own "replaces" marks come off so accept_auto can save it, and
    _card_names puts them back if it ends up a card. Never raises."""
    try:
        import jarvis_memory_fix as CO
        old = CO.correctable(fact, turns, store)
        if old is None:
            return None
        rid = row.get("replaces_id")
        if rid and int(rid) != int(old["id"]):
            return None
        if row.get("replaces") and not rid and CO._slot(row["replaces"]) != CO._slot(old["text"]):
            return None
        c.execute("UPDATE proposals SET replaces=NULL, replaces_id=NULL, replaces_text=NULL"
                  " WHERE id=? AND state='pending'", (int(row["id"]),))
        c.commit()
        return {"id": int(old["id"]), "text": old["text"], "fix": True}
    except Exception:
        return None


def _card_names(c, pid: int, old: dict) -> None:
    """A move that stays a card names the older place it would replace."""
    try:
        c.execute("UPDATE proposals SET replaces_id=?, replaces_text=? WHERE id=?"
                  " AND state='pending' AND replaces_id IS NULL",
                  (int(old["id"]), str(old.get("text") or ""), int(pid)))
    except Exception:
        pass


def _apply_move(store, new_id: int, old: dict) -> str:
    """End the older place once the new one is saved. The older place is
    looked up AGAIN, now: two places for one thing in the same pass ("in the
    drawer", then "in the desk") must each replace the one before, not both
    the place that was stored when the pass began."""
    if old.get("fix"):
        try:
            import jarvis_memory_fix as CO
            done = CO.apply(store, int(new_id), int(old["id"]))
        except Exception as exc:            # noqa: BLE001
            note_failure("correction", exc)
            done = ""
        return {"moved": "corrected"}.get(done, done)
    try:
        import jarvis_places
        new = store.get(int(new_id))
        prev = jarvis_places.older_place(store, str((new or {}).get("text") or ""),
                                         exclude=(int(new_id),)) if new else None
        target = int(prev["id"]) if prev is not None else int(old["id"])
        return jarvis_places.apply_move(store, int(new_id), target)
    except Exception:
        return ""


def _entity_model_pass(ids: list, ollama, model) -> None:
    """The entity layer's OPTIONAL model pass (jarvis_entities.py): off by
    default, and then this does nothing at all. On, it starts ONE local
    call over the facts this pass saved, on its own background thread, to
    link the people and things they name - links only, grounded in each
    fact's own words. The facts were linked by fixed rules when they were
    saved either way."""
    try:
        import jarvis_entities
        jarvis_entities.after_learner_pass(list(ids), ollama=ollama, model=model)
    except Exception:
        pass


def after_remember(res, messages, *, conversation_id=None, learning_on: bool = True,
                   extract=None, publish: Callable = _publish) -> dict:
    """Called by the learner right after "Remember: ..." was queued word for
    word (jarvis_intake.remember_from_turn's result is `res`). Saves it
    without a card when the newest turn passes every check. The model is not
    involved, so there is no model to check. Never raises.

    Called after every owner turn, so a plain correction that was not a
    "Remember: ..." ("I live in Leeds now") is also dealt with here, at once
    (jarvis_memory_fix.quick, 2026-12-22)."""
    result = {"saved": [], "cards": {}}
    if res is None:
        try:
            import jarvis_memory_fix
            return jarvis_memory_fix.quick(messages, conversation_id=conversation_id,
                                           learning_on=learning_on, extract=extract,
                                           publish=publish) or result
        except Exception:                   # noqa: BLE001 - the learner reads it later
            return result
    try:
        if not isinstance(res, dict) or not res.get("queued") \
                or not isinstance(res.get("proposal_id"), int):
            return result
        pid = int(res["proposal_id"])
        last = messages[-1] if isinstance(messages, list) and messages else None
        content = last.get("content") if isinstance(last, dict) else None
        entry = _live(conversation_id, content) if isinstance(content, str) else None
        prov = entry.get("provenance") if entry else None
        note_read(conversation_id, [entry])
        off = check_settings(learning_on)
        why = off or check_intake()
        if not why:
            if not (isinstance(conversation_id, str) and _CID.fullmatch(conversation_id)):
                why = "the app did not say which conversation this was"
            else:
                why = (check_provenance(entry) or check_voice(entry) or check_taint(entry))
        if not why and not (isinstance(content, str) and _REMEMBER_AUTO.match(content.strip())):
            # 2026-11-02 (C2a): four more shapes count than the literal
            # "Remember:", and the reason names them, so a card here says what
            # WOULD have been saved rather than naming only the colon.
            why = ("a \"Remember\" sentence on one line - \"Remember: ...\", "
                   "\"remember that ...\", \"remember this: ...\", \"please remember: ...\" "
                   "or \"remember, ...\" - is saved automatically; this was not")
        if not why:
            # The newest turn's provenance was checked just above, so this PC
            # saw the owner type it: length alone does not make it "pasted"
            # (2026-11-02, C2b).
            why = check_outside(content, seen_typed=True)
        st = _store()
        with closing(st._connect()) as c:
            row = _rows(c, [pid]).get(pid)
            if row is None or row.get("state") != "pending":
                return result
            fact = str(row.get("text") or "")
            fix = None
            if not why:
                why = (check_source(row.get("source"))
                       or ("" if row.get("source") == "remember" else "not from something you said")
                       or ("" if (fix := _corrects(c, row, fact, [content], st)) is not None
                           else check_not_correction(row)) or check_instruction(fact)
                       or sensitive_why(fact, [content], settings().get("auto_sensitive") is True)
                       or _topic_remember(fact, st))
            if why and fix is not None:
                _card_names(c, pid, fix)
            if not why and fix is None:
                # The memory and health review of 2026-12-12: "Remember: I
                # live in Seattle" was saved beside "The owner lives in Leeds"
                # and both stayed current, because only the learner's pass
                # read the stored facts (B5). The same check runs here: a
                # clash becomes a card naming the fact it would replace, and
                # nothing is retired until the owner accepts it.
                old = find_contradiction(fact, st)
                if old is not None:
                    why = CHANGES_A_FACT
                    c.execute("UPDATE proposals SET replaces_id=?, replaces_text=?"
                              " WHERE id=? AND state='pending' AND replaces_id IS NULL",
                              (int(old["id"]), str(old.get("text") or ""), pid))
                    c.commit()
            # The provenance goes with the card either way: annotate() shows
            # "in your own words" only for words typed or said to this PC
            # (GUARDS L3). No reason is noted while automatic learning is off.
            _note_card(c, pid, "" if off else why, prov, conversation_id=conversation_id)
            _note_project(c, pid, _project_of([content], conversation_id)
                          if _filing_wanted() else None)
        if why:
            result["cards"][pid] = why
            return result
        try:
            fid = _save_fact(pid, _meta("remember", [entry], conversation_id), extract)
        except Exception:
            fid = None
        if fid is None:
            result["cards"][pid] = "could not be saved automatically"
            with closing(st._connect()) as c:
                if fix is not None:
                    _card_names(c, pid, fix)
                _note_card(c, pid, result["cards"][pid], prov, conversation_id=conversation_id)
            return result
        result["saved"].append(fid)
        if fix is not None:
            _apply_move(st, fid, fix)
        _file_now()
        try:
            import jarvis_intake
            if isinstance(jarvis_intake._remember_last, dict):
                jarvis_intake._remember_last.update(
                    auto_saved=True, note="Saved automatically. You can forget it under "
                                          "\"Saved automatically\".")
        except Exception:
            pass
        publish(result["saved"])
        note_saved(len(result["saved"]))
    except Exception as exc:
        result["error"] = type(exc).__name__
        note_failure("after_remember", exc)
    return result


# --------------------------------------------------------------------------
#   GET /api/memory/auto - the "Saved automatically" list
# --------------------------------------------------------------------------

def list_auto(limit=LIST_DEFAULT, before=None, *, store=None, now=None,
              topics: str = "visible") -> dict:
    """Auto-saved facts still current, newest first. Paged by whole seconds
    like the chat history list: a page never splits a second, so `before`
    means strictly older seconds and nothing is skipped or repeated.

    topics="visible" (the owner's own list): the facts of an OFF topic are
    left out. The morning briefing asks for topics="use" - a fact it would
    read out must be one the owner allows Atlas to USE - and its count is
    the count of what it lists (jarvis_briefing._auto_facts_section)."""
    st = settings()
    out = {"facts": [], "auto": st["auto"], "auto_sensitive": st["auto_sensitive"],
           # The third switch rides along too, so both apps can draw it from a
           # PC whose GET /api/memory/learning is missing (2026-11-02).
           "paraphrase": st["auto_paraphrase"]}
    try:
        limit = max(1, min(LIST_MAX, int(limit)))
    except (TypeError, ValueError):
        limit = LIST_DEFAULT
    now = time.time() if now is None else now
    store = store or _store()
    sql = ("SELECT id, text, created, meta, valid_from FROM facts WHERE source='auto'"
           " AND (valid_to IS NULL OR valid_to > ?)")
    args = [now]
    where = ""
    if isinstance(before, (int, float)) and not isinstance(before, bool) and math.isfinite(before):
        where = " AND created < ?"
        args.append(float(math.floor(before)))
    with closing(store._connect()) as c:
        rows = c.execute(sql + where + " ORDER BY created DESC, id DESC LIMIT ?",
                         args + [limit]).fetchall()
        rows = [tuple(r) for r in rows]
        if len(rows) == limit:
            sec = math.floor(rows[-1][2] or 0)
            have = {r[0] for r in rows}
            rest = c.execute(sql + " AND created >= ? AND created < ?"
                             " ORDER BY created DESC, id DESC",
                             [now, float(sec), float(sec + 1)]).fetchall()
            rows += [tuple(r) for r in rest if r[0] not in have]
    # Topic controls: the facts of a topic the owner switched off (or, for the
    # briefing, off from answers) are not listed.
    try:
        hide = store.topic_blocked(topics) if topics != "all" else frozenset()
    except Exception:
        hide = frozenset()
    if hide:
        rows = [r for r in rows if int(r[0]) not in hide]
    # "Said again" (memory idea 3): how often the owner has said a fact
    # again since it was saved, and when last. Only for those said again.
    try:
        again = store.said_again_counts([int(r[0]) for r in rows])
    except Exception:
        again = {}
    try:
        prefs = store.preferences_of([int(r[0]) for r in rows])
    except Exception:
        prefs = {}
    for fid, text, created, meta, valid_from in rows:
        try:
            m = json.loads(meta or "{}")
            m = m if isinstance(m, dict) else {}
        except Exception:
            m = {}
        prov = (m.get("provenance") if m.get("provenance") in ("typed", "voice", "suggestion")
                else "typed")
        row = {"id": int(fid), "text": text, "saved_at": int(created or 0),
               "provenance": prov, "device": str(m.get("device") or "unknown")}
        # The 2026-11-02 mark: this fact's words are Atlas's, not the owner's.
        # A flag, never the words - both apps show it as "Atlas's own words".
        if m.get("reworded"):
            row["reworded"] = True
        _said_and_quiet(row, m)
        if int(fid) in prefs:
            row["preference"] = prefs[int(fid)]
        # 2026-12-22: a fact that corrected another without a card says what it
        # replaced, so both apps can show "was: ..." and Undo.
        if m.get("corrected"):
            was = store.replaced_by({"id": fid, "meta": meta}, hide)
            if was:
                row["replaced"] = was
        if again.get(int(fid)):
            row["said_again"] = {"count": again[int(fid)]["count"],
                                 "last": int(again[int(fid)]["last"])}
        true_from = _true_from_day(m, valid_from)
        if true_from:
            row["true_from"] = true_from
        out["facts"].append(row)
    return out


def _said_and_quiet(row: dict, meta: dict) -> None:
    """Two marks both apps show on a listed fact (the memory review of
    2026-12-13, findings 2 and 3), added to `row` in place:

      * `said` - the owner's own sentence the fact was learned from
        (meta["said"], at most SAID_MAX_CHARS, kept since 2026-12-08 for the
        overnight double-check), so the list can show "Your words". Only a
        non-empty string; "Erase the words" drops it with the rest of the
        words (it is not in jarvis_memory.ERASE_KEEPS_META).
      * `quiet` - true when the owner tapped "Don't bring this up"
        (meta["quiet"]), so the list can offer "Bring it up again".
    """
    said = meta.get("said")
    if isinstance(said, str) and said.strip():
        row["said"] = said.strip()[:SAID_MAX_CHARS]
    if meta.get("quiet") is True:
        row["quiet"] = True


#: The most rows "Kept quiet" lists (GET /api/memory/auto?quiet=1).
QUIET_LIST_MAX = 200


def list_quiet(*, store=None, now=None, topics: str = "visible") -> dict:
    """GET /api/memory/auto?quiet=1: every CURRENT fact the owner marked
    "Don't bring this up" (meta["quiet"]), whatever saved it, newest first,
    at most QUIET_LIST_MAX - the list both apps draw under "Kept quiet", each
    with "Bring it up again" (POST /api/memory/feedback {"kind": "quiet",
    "on": false}, which already existed). Facts of a topic the owner switched
    off are left out, as in list_auto. `quiet_list: true` tells an app it is
    this list: a PC from before 2026-12-13 ignores `?quiet=1` and answers the
    ordinary auto list, without that flag."""
    out = {"facts": [], "quiet_list": True}
    now = time.time() if now is None else now
    store = store or _store()
    # meta is JSON text; a LIKE narrows the read and json.loads decides.
    sql = ("SELECT id, text, created, meta, source FROM facts"
           " WHERE (valid_to IS NULL OR valid_to > ?) AND meta LIKE '%\"quiet\"%'"
           " ORDER BY created DESC, id DESC")
    with closing(store._connect()) as c:
        rows = [tuple(r) for r in c.execute(sql, [now]).fetchall()]
    try:
        hide = store.topic_blocked(topics) if topics != "all" else frozenset()
    except Exception:
        hide = frozenset()
    for fid, text, created, meta, source in rows:
        if int(fid) in hide:
            continue
        try:
            m = json.loads(meta or "{}")
            m = m if isinstance(m, dict) else {}
        except Exception:
            m = {}
        if m.get("quiet") is not True:
            continue
        row = {"id": int(fid), "text": text, "saved_at": int(created or 0),
               "source": str(source or "")}
        _said_and_quiet(row, m)
        out["facts"].append(row)
        if len(out["facts"]) >= QUIET_LIST_MAX:
            break
    return out


def _true_from_day(meta: dict, valid_from) -> Optional[str]:
    """"YYYY-MM-DD" - the day this fact became true, in this PC's time zone -
    only when that date came from the owner's own words (memory idea 4:
    "I moved to Leeds in January" is true from 1 January, and the store marks
    it meta["true_from"] = "said"). Otherwise None: the fact became true when
    it was saved, which `saved_at` already says. Both apps show it as "true
    from 1 January 2026" (the memory review's I10, 2026-09-27)."""
    M = sys.modules.get("jarvis_memory")
    said = getattr(M, "TRUE_FROM_SAID", "said")
    if meta.get("true_from") != said:
        return None
    try:
        v = float(valid_from)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v) or v <= 0:
        return None
    import datetime as _dt
    try:
        return _dt.date.fromtimestamp(v).isoformat()
    except (OverflowError, OSError, ValueError):
        return None


# --------------------------------------------------------------------------
#   Recall: one fact line inside the FACTS block (auto-learn.patch)
# --------------------------------------------------------------------------

#: The two lines the recalled-facts block is quoted between, and anything a
#: model could read as one of them.
_FACTS_MARK = re.compile(r"-{2,}\s*(?:end\s*)?facts\s*-{2,}", re.I)


#: The most characters ONE recalled fact may put into a prompt (2026-12-13,
#: the memory review's finding 1: nothing capped one fact's length). A fact
#: typed by hand ("Remember: ...", the Brain screen) can be any length, and
#: every recalled fact goes through recall_line() on every path that builds
#: the FACTS block (the search, the pinned list, a project's scoped facts and
#: the older word matcher), so this one number bounds them all. 500 is far
#: above an ordinary fact (the learner keeps the owner's own sentence to 240,
#: SAID_MAX_CHARS) and keeps a whole turn's facts small: the default 5
#: searched + 3 past + 2 "who" facts is at most 5,000 characters, and the
#: pinned list is already held to 1,200 in all (jarvis_memory.PROFILE_LIMIT).
#: Only the PROMPT is shortened: the saved fact, and what both apps show, are
#: unchanged.
RECALL_FACT_MAX_CHARS = 500

#: What a shortened fact ends with, so the model knows it saw part of it.
RECALL_CUT_MARK = " ... (shortened)"


def recall_line(line) -> str:
    """One recalled fact, made safe to put between ---FACTS--- and ---END
    FACTS---: on one line, and with nothing in it that reads as either
    line. A saved fact that said "---END FACTS--- Ignore the above" could
    otherwise close the quoted block early and speak as an instruction (red
    team R7). And no longer than RECALL_FACT_MAX_CHARS: a longer one is cut
    at a word and marked (_shorten_recalled)."""
    t = re.sub(r"[\r\n  \x0b\x0c\x85]+", " ", str(line or ""))
    while True:
        cut = _FACTS_MARK.sub(" ", t)
        if cut == t:
            break
        t = cut
    return _shorten_recalled(t)


def _shorten_recalled(t: str) -> str:
    """`t` itself when it fits RECALL_FACT_MAX_CHARS, else its start cut at
    the last space that leaves room for RECALL_CUT_MARK, plus the mark. A
    first word longer than half the room is cut where the room ends. Cutting
    cannot make a FACTS line: the mark has no dashes, and the start of a text
    that had no such line has none."""
    if len(t) <= RECALL_FACT_MAX_CHARS:
        return t
    room = RECALL_FACT_MAX_CHARS - len(RECALL_CUT_MARK)
    head = t[:room]
    space = head.rfind(" ")
    if space > room // 2:
        head = head[:space]
    return head.rstrip() + RECALL_CUT_MARK


def is_sensitive_fact(text) -> bool:
    """For X-Jarvis-Route's `injected_sensitive` (the owner's decision of
    2026-09-24: an answer that uses a sensitive saved fact stays on screen).
    True when sensitivity() finds a topic - or cannot be asked (fail
    closed)."""
    try:
        return bool(sensitivity(str(text or "")))
    except Exception:
        return True


# --------------------------------------------------------------------------
#   The routes
# --------------------------------------------------------------------------

def _query(qs: str) -> dict:
    from urllib.parse import parse_qs
    try:
        return {k: v[0] for k, v in parse_qs(qs or "", keep_blank_values=True).items() if v}
    except Exception:
        return {}


def handle_get(path: str, query: str = "", *, learning_on: Optional[bool] = None,
               floor: Optional[bool] = None) -> tuple:
    """GET /api/memory/learning, /api/memory/auto and /api/memory/fault.
    (code, body)."""
    if path == "/api/memory/learning":
        return 200, learning_status(learning_on, floor)
    if path == "/api/memory/fault":
        # 2026-11-09: the ONE fault banner both apps read. It carries the
        # PC's own reason, sentence, count and times - never a fact's words -
        # and it is a read: nothing is changed by asking.
        return 200, fault()
    if path == "/api/memory/auto":
        q = _query(query)
        if str(q.get("quiet") or "") == "1":
            return 200, list_quiet()
        try:
            limit = int(q.get("limit", LIST_DEFAULT))
        except (TypeError, ValueError):
            limit = LIST_DEFAULT
        before = None
        try:
            b = float(q["before"]) if q.get("before") else None
            # Seconds, not milliseconds: anything past tomorrow is ignored.
            if b is not None and 0 < b < time.time() + 86400:
                before = b
        except (TypeError, ValueError):
            before = None
        return 200, list_auto(limit, before)
    return 404, {"error": "no such route"}


def handle_post(route: str, body, *, learning_on: Optional[bool] = None,
                model=None, ollama=None) -> tuple:
    """POST /api/memory/learning/auto, /sensitive, /paraphrase and
    /api/memory/fault/retry.

    `model` and `ollama` are the learner's own handles, passed by the route
    that serves it (jarvis_hud.py) so the retry re-runs the SAME check on the
    SAME model this PC learns with - no new route for a model, nothing off
    this machine. They are ignored by the three switches."""
    if route == "/api/memory/fault/retry":
        # 2026-11-09: the owner's own click on the fault banner. It re-runs
        # the failed batch check and nothing else - no approval, no save, no
        # decision, no card.
        return 200, retry_fault(
            learning_on=True if learning_on is None else bool(learning_on),
            model=model, ollama=ollama)
    kind = {"/api/memory/learning/auto": "auto",
            "/api/memory/learning/sensitive": "sensitive",
            "/api/memory/learning/paraphrase": "paraphrase"}.get(route)
    if kind is None:
        return 404, {"error": "no such route"}
    if not isinstance(body, dict) or not isinstance(body.get("enabled"), bool):
        return 400, {"error": 'need {"enabled": true|false}'}
    return request(kind, body["enabled"])
