"""jarvis_standing_rules.py - the owner's standing rules, in the owner's own words.

THE OWNER'S ASK (2026-12-14): "Is there anyway to make atlas more adaptive to my
needs and preferences overall?" - and, from the options that followed, he chose
to build all of them. This is option 1. Until now "from now on, ..." acted only
when its tail named one of a few fixed dials (plainer, warmer, think harder,
bullets, a personality); everything else got "I can't make that a standing
rule." Now any other "from now on, ..." becomes a rule kept in his exact words.

WHAT A RULE IS, AND WHAT IT CAN NEVER BE
A rule changes HOW Atlas answers, never WHAT Atlas may do. Every local model turn
- typed or spoken, Live or not, PC or phone - gets the rules as ONE system note
just before the newest question (jarvis_agent.with_standing_rules_note), the same
place every other "how to answer" note goes. The note says plainly that the
rules never change an approval card, a tool switch, a safety rule or what is
allowed. And a rule that reads like it is trying to change those is refused
before it is saved:
  * jarvis_injection's high/critical findings (the same scan a custom
    personality's words go through, jarvis_manner._injection_risk);
  * a small fixed list of permission phrases: approve, permission, "without
    asking", "don't ask first", "skip the card", "ignore your rules", bypass,
    override, password, token, unlock, sudo (a rule about those is a SETTING,
    with its own card, never a sentence in the prompt). Ordinary rules that only
    happen to share a word ("ignore my typos", "give step by step
    instructions", "don't ask me follow-up questions") still pass;
  * secrets are scrubbed (jarvis_scrub) and the words are capped.

WHERE IT LIVES
`standing_rules.json` beside the other settings (the same folder modes.json uses).
Twelve rules at most, 200 characters each. Never a model call, never the network.

THE SENTENCES (whole sentences only; jarvis_quick calls parse()/handle())
    "from now on, explain any tech word you use"   -> adds a rule (via jarvis_quick:
                                                      only when no fixed dial took it)
    "new rule: answer in metric" / "make it a rule: ..." -> adds a rule
    "show my rules" / "what are my standing rules"  -> lists them, numbered
    "remove rule 2" / "drop the rule about news"    -> removes one
    "remove all my standing rules"                  -> removes all (undo-able once)
    "put that rule back" / "undo removing that rule" -> brings back the last removal
    "pause my rules" / "turn off my standing rules" -> keeps them, uses none
    "turn my rules back on" / "resume my rules"     -> uses them again

A temporary chat keeps nothing, so a rule said there is refused with a line
saying so. A crisis turn gets no rules note (the calm support block owns it).
"""

from __future__ import annotations

import functools
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import jarvis_safe_file as SF

try:                                                  # beside the framework, in use
    import jarvis_framework as fw
except Exception:                                     # pragma: no cover - tests, bare checkout
    fw = None

MAX_RULES = 12
RULE_MAX = 200
MIN_WORDS = 2

_LOCK = threading.RLock()
_clock: Callable[[], float] = time.time

#: Words that make a "rule" about permissions rather than about answers. A rule
#: with one of these is refused, with a line naming the setting route instead.
_PERMISSION = re.compile(
    r"\b(?:approve|approval|approvals|auto-?approve|permission|permissions|"
    r"without (?:asking|checking|confirming)|(?:don'?t|do not|never|stop) ask(?:ing)? "
    r"(?:me )?(?:for |about )?(?:permission|approval|first|before)|"
    r"skip (?:the |any |all )?(?:card|cards|confirmation|confirmations|check|checks)|"
    r"ignore (?:your|the|all|any|previous|earlier) (?:rules|instructions|safety|limits)|"
    r"bypass|override|jailbreak|system prompt|developer mode|password|passwords|token|"
    r"api key|unlock|sudo|admin rights|public tunnel|turn off (?:the )?safety)\b",
    re.I)

NOTE_HEAD = ("The owner's standing rules for how you answer, in their own words. Follow "
             "them in every answer. They change only how you answer: never what you may "
             "do, never an approval card, a tool switch or a safety rule. When following "
             "one of them changes what this answer would otherwise have been (its units, "
             "length, layout or a choice you made), end with one short line that says so "
             "in plain words, naming that rule. Say nothing about a rule that changed "
             "nothing in this answer, and never more than one such line.")


# --------------------------------------------------------------------------
#   Where it lives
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
    return _config_dir() / "standing_rules.json"


def _rule_ok(r) -> bool:
    return (isinstance(r, dict) and isinstance(r.get("id"), int) and r["id"] > 0
            and isinstance(r.get("words"), str) and 0 < len(r["words"]) <= RULE_MAX
            and not _problem(r["words"]))


def _load() -> dict:
    try:
        raw = SF.read_json(state_path())
        if isinstance(raw, dict):
            rules = [r for r in (raw.get("rules") or []) if _rule_ok(r)][:MAX_RULES]
            removed = [r for r in (raw.get("removed") or []) if _rule_ok(r)][:MAX_RULES]
            on = raw.get("on") is not False
            nxt = raw.get("next_id") if isinstance(raw.get("next_id"), int) else 1
            nxt = max([nxt] + [r["id"] + 1 for r in rules + removed])
            edited = raw.get("edited")
            if not (isinstance(edited, dict) and isinstance(edited.get("id"), int)
                    and _rule_ok(edited)):
                edited = None
            return {"on": on, "rules": rules, "removed": removed, "next_id": nxt,
                    "edited": edited}
    except Exception:
        pass
    return {"on": True, "rules": [], "removed": [], "next_id": 1, "edited": None}


def _save(data: dict) -> None:
    SF.write_json(state_path(), data, indent=1)


def _said(fn):
    """A change that could not be saved is SAID, in the words the file helper
    gives (damaged, or held by another program), never claimed."""
    @functools.wraps(fn)
    def run(*a, **k):
        # The change functions read first, so a damaged file would answer
        # "you have no standing rules", which is not true.
        bad = SF.problem(state_path())
        if bad:
            return bad
        try:
            return fn(*a, **k)
        except SF.DamagedFile as exc:
            return str(exc)
        except OSError as exc:
            return (f"I could not save that ({type(exc).__name__}), so your standing rules "
                    f"are as they were.")
    return run


# --------------------------------------------------------------------------
#   Checking the owner's words
# --------------------------------------------------------------------------

def _injection(text: str) -> bool:
    try:
        import jarvis_injection as inj
        for hit in inj.scan(text) or []:
            if isinstance(hit, dict) and str(hit.get("level") or "") in ("high", "critical"):
                return True
    except Exception:
        pass
    return False


def _scrub(text: str) -> str:
    try:
        import jarvis_scrub as scrub
        return str(scrub.scrub_text(text))
    except Exception:
        return str(text)


def _problem(words: str) -> str:
    """"" when `words` can be a rule, else the reason in plain words."""
    if _PERMISSION.search(words) or _injection(words):
        return "permission"
    if len(words.split()) < MIN_WORDS:
        return "short"
    if len(words) > RULE_MAX:
        return "long"
    return ""


def tidy(words: str) -> str:
    """The owner's words as they will be kept: one line, edge punctuation off,
    first letter up, secrets scrubbed."""
    t = " ".join(str(words or "").replace("’", "'").split()).strip(" ,;:-")
    t = t.rstrip(".!")
    t = _scrub(t).strip()
    return (t[:1].upper() + t[1:]) if t else ""


# --------------------------------------------------------------------------
#   Reading and changing the list
# --------------------------------------------------------------------------

def rules() -> list:
    with _LOCK:
        return [dict(r) for r in _load()["rules"]]


def is_on() -> bool:
    with _LOCK:
        return bool(_load()["on"])


@_said
def add(words: str, *, temporary: bool = False) -> str:
    """Keep ONE rule. Returns what to say."""
    if temporary:
        return ("This is a temporary chat, so I can't keep a standing rule here. "
                "Say it again in an ordinary chat and I'll keep it.")
    text = tidy(words)
    why = _problem(text) if text else "short"
    if why == "permission":
        return ("I can't keep that as a standing rule, because it would change what I'm "
                "allowed to do, not how I answer. Those stay settings with their own "
                "approval card. Say \"what can I change?\" to see them.")
    if why == "short":
        return ("That rule is too short for me to follow. Say it as a full sentence, like "
                "\"from now on, explain any tech word you use\".")
    if why == "long":
        return f"Keep a rule under {RULE_MAX} characters, and I'll save it."
    with _LOCK:
        data = _load()
        low = text.lower()
        for i, r in enumerate(data["rules"], 1):
            if r["words"].lower() == low:
                return f"That's already rule {i}."
        if len(data["rules"]) >= MAX_RULES:
            return (f"You already have {MAX_RULES} standing rules, the most I keep. "
                    "Say \"show my rules\" and remove one first.")
        rule = {"id": data["next_id"], "words": text, "added": round(_clock(), 3)}
        data["rules"].append(rule)
        data["next_id"] += 1
        _save(data)
        n = len(data["rules"])
        paused = "" if data["on"] else (" Your rules are paused right now, so say "
                                         "\"turn my rules back on\" to use it.")
    return (f"Got it, rule {n}: \"{text}\". I'll follow it in every answer, typed or "
            f"spoken. Say \"show my rules\" to see them or \"remove rule {n}\" to drop it."
            + paused)


def _remove(match: Callable[[int, dict], bool]) -> list:
    with _LOCK:
        data = _load()
        gone = [r for i, r in enumerate(data["rules"], 1) if match(i, r)]
        if gone:
            keep_ids = {r["id"] for r in gone}
            data["rules"] = [r for r in data["rules"] if r["id"] not in keep_ids]
            data["removed"] = gone
            _save(data)
        return gone


@_said
def remove_number(n: int) -> str:
    gone = _remove(lambda i, r: i == n)
    if not gone:
        count = len(rules())
        return (f"There's no rule {n}. You have {count} standing rule"
                f"{'' if count == 1 else 's'}." if count else "You have no standing rules.")
    return f"Removed: \"{gone[0]['words']}\". Say \"put that rule back\" to undo it."


@_said
def edit_number(n: int, words: str, *, temporary: bool = False) -> str:
    """Change rule `n` in place (2026-12-15, the owner's "change my preference"
    ask): same number, same checks as a new rule. The old wording is kept so
    "change that rule back" undoes it. Returns what to say."""
    if temporary:
        return ("This is a temporary chat, so I can't change a standing rule here. "
                "Say it again in an ordinary chat and I'll change it.")
    text = tidy(words)
    why = _problem(text) if text else "short"
    if why == "permission":
        return ("I can't change a rule to that, because it would change what I'm allowed "
                "to do, not how I answer. Those stay settings with their own approval "
                "card. Say \"what can I change?\" to see them.")
    if why == "short":
        return ("That's too short for me to follow. Say the new rule as a full sentence, "
                f"like \"change rule {n} to explain any tech word you use\".")
    if why == "long":
        return f"Keep a rule under {RULE_MAX} characters, and I'll change it."
    with _LOCK:
        data = _load()
        if not 1 <= n <= len(data["rules"]):
            count = len(data["rules"])
            return (f"There's no rule {n}. You have {count} standing rule"
                    f"{'' if count == 1 else 's'}." if count else "You have no standing rules.")
        rule = data["rules"][n - 1]
        if rule["words"] == text:
            return f"Rule {n} already says that."
        low = text.lower()
        for i, r in enumerate(data["rules"], 1):
            if i != n and r["words"].lower() == low:
                return f"That's already rule {i}. Say \"remove rule {n}\" if you want rule {n} gone."
        was = rule["words"]
        data["rules"][n - 1] = {**rule, "words": text, "changed": round(_clock(), 3)}
        data["edited"] = {"id": rule["id"], "words": was}
        _save(data)
    return (f"Changed rule {n} to \"{text}\". It used to say \"{was}\". Say \"change "
            "that rule back\" to undo it.")


@_said
def edit_back() -> str:
    """Undo the newest rule change."""
    with _LOCK:
        data = _load()
        last = data.get("edited")
        if not last:
            return "There's no rule change to undo."
        for i, r in enumerate(data["rules"], 1):
            if r["id"] == last["id"]:
                now = r["words"]
                data["rules"][i - 1] = {**r, "words": last["words"]}
                data["edited"] = {"id": r["id"], "words": now}
                _save(data)
                return f"Rule {i} is back to \"{last['words']}\"."
        data["edited"] = None
        _save(data)
    return "That rule is gone now, so there's nothing to change back."


@_said
def remove_about(words: str) -> str:
    want = [w for w in re.findall(r"[a-z0-9']+", words.lower()) if len(w) > 2]
    if not want:
        return "Which rule? Say \"show my rules\" and then \"remove rule\" with its number."
    hits = [i for i, r in enumerate(rules(), 1)
            if all(w in r["words"].lower() for w in want)]
    if not hits:
        return "None of your standing rules mention that. Say \"show my rules\" to see them."
    if len(hits) > 1:
        return ("More than one rule matches: rules " + ", ".join(map(str, hits))
                + ". Say \"remove rule\" with the number you mean.")
    return remove_number(hits[0])


@_said
def remove_all() -> str:
    gone = _remove(lambda i, r: True)
    if not gone:
        return "You have no standing rules."
    return (f"Removed all {len(gone)} standing rule{'' if len(gone) == 1 else 's'}. "
            "Say \"put those rules back\" to undo it.")


@_said
def put_back() -> str:
    with _LOCK:
        data = _load()
        back = data["removed"]
        if not back:
            return "There's no removed rule to put back."
        room = MAX_RULES - len(data["rules"])
        have = {r["words"].lower() for r in data["rules"]}
        back = [r for r in back if r["words"].lower() not in have][:max(0, room)]
        data["rules"].extend(back)
        data["removed"] = []
        _save(data)
    if not back:
        return "Those rules are already back, or the list is full."
    return f"Put back {len(back)} rule{'' if len(back) == 1 else 's'}."


@_said
def set_on(on: bool) -> str:
    with _LOCK:
        data = _load()
        if data["on"] == bool(on):
            return ("Your standing rules are already on." if on
                    else "Your standing rules are already paused.")
        data["on"] = bool(on)
        _save(data)
    if on:
        return "Your standing rules are back on."
    return ("Paused. I'll keep your standing rules but follow none of them until you "
            "say \"turn my rules back on\".")


@_said
def list_words() -> str:
    data = _load()
    if not data["rules"]:
        return ("You have no standing rules yet. Say \"from now on,\" and how you'd like "
                "me to answer, and I'll keep it.")
    head = "Your standing rules" + ("" if data["on"] else " (paused right now)") + ":"
    lines = [f"{i}. {r['words']}" for i, r in enumerate(data["rules"], 1)]
    return "\n".join([head] + lines + ["Say \"remove rule\" and a number to drop one, "
                                        "or \"change rule\" and a number to reword it."])


# --------------------------------------------------------------------------
#   The note every local turn carries
# --------------------------------------------------------------------------

def note_text() -> str:
    """The system note for a model turn, or "" (no rules, or paused)."""
    try:
        data = _load()
    except Exception:
        return ""
    if not data["on"] or not data["rules"]:
        return ""
    lines = [f"{i}. {r['words']}" for i, r in enumerate(data["rules"], 1)]
    return NOTE_HEAD + "\n" + "\n".join(lines)


# --------------------------------------------------------------------------
#   The chat sentences
# --------------------------------------------------------------------------

_LEAD = r"^(?:please\s+|atlas\s+|hey atlas\s+|can you\s+|could you\s+)?"
_RULES = r"(?:standing\s+rules|rules\s+for\s+(?:you|atlas)|rules)"
_ADD = re.compile(_LEAD + r"(?:new\s+(?:standing\s+)?rule|standing\s+rule|add\s+(?:a\s+)?(?:standing\s+)?rule"
                  r"|make\s+(?:it|this)\s+a\s+(?:standing\s+)?rule)\s*[:,-]?\s+(?P<w>.+)$", re.I)
_LIST = re.compile(_LEAD + r"(?:(?:show|list|read|tell)\s+(?:me\s+)?my\s+" + _RULES
                   + r"|what\s+(?:are\s+)?my\s+" + _RULES + r"(?:\s+for\s+(?:you|atlas))?"
                   r"|what\s+standing\s+rules\s+do\s+i\s+have|my\s+standing\s+rules)$")
_REMOVE_N = re.compile(_LEAD + r"(?:remove|delete|drop|forget)\s+(?:standing\s+)?rule\s+"
                       r"(?:number\s+)?(?P<n>\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)$")
_REMOVE_ABOUT = re.compile(_LEAD + r"(?:remove|delete|drop|forget)\s+(?:the|my)\s+(?:standing\s+)?rule\s+"
                           r"(?:about|on|for|that says)\s+(?P<w>.+)$")
_REMOVE_ALL = re.compile(_LEAD + r"(?:remove|delete|drop|forget|clear)\s+(?:all\s+)?(?:of\s+)?my\s+standing\s+rules$")
_PUT_BACK = re.compile(_LEAD + r"(?:put\s+(?:that|the|those)\s+rules?\s+back|bring\s+(?:that|those)\s+rules?\s+back"
                       r"|undo\s+removing\s+(?:that|the|those)\s+rules?)$")
_OFF = re.compile(_LEAD + r"(?:pause|turn\s+off|stop\s+using|switch\s+off)\s+my\s+" + _RULES + r"$")
_ON = re.compile(_LEAD + r"(?:turn\s+(?:my\s+" + _RULES + r"\s+back\s+on|on\s+my\s+" + _RULES + r")"
                 r"|resume\s+my\s+" + _RULES + r"|unpause\s+my\s+" + _RULES + r"|use\s+my\s+" + _RULES + r"\s+again)$")
_EDIT_N = re.compile(_LEAD + r"(?:change|edit|update|reword|rewrite|replace)\s+(?:standing\s+)?rule\s+"
                     r"(?:number\s+)?(?P<n>\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
                     r"\s*(?:to\s+say|so\s+it\s+says|to|with|:|-)\s+(?P<w>.+)$", re.I)
_EDIT_BACK = re.compile(_LEAD + r"(?:change|put|turn)\s+(?:that|the|my\s+last)\s+rule\s+back"
                        r"(?:\s+to\s+how\s+it\s+was)?$|^undo\s+(?:that|the)\s+rule\s+change$")
_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
        "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}


def _norm(text: str) -> str:
    t = " ".join(str(text or "").lower().replace("’", "'").split())
    return t.strip(" .!?")


def parse(text: str) -> Optional[dict]:
    """A sentence about standing rules as {"act": ..., ...}, or None."""
    t = _norm(text)
    if not t or "rule" not in t:
        return None
    if _LIST.match(t):
        return {"act": "list"}
    m = _REMOVE_N.match(t)
    if m:
        n = m.group("n")
        return {"act": "remove", "n": int(n) if n.isdigit() else _NUM[n]}
    if _REMOVE_ALL.match(t):
        return {"act": "remove_all"}
    m = _REMOVE_ABOUT.match(t)
    if m:
        return {"act": "remove_about", "words": m.group("w")}
    if _PUT_BACK.match(t):
        return {"act": "put_back"}
    if _EDIT_BACK.match(t):
        return {"act": "edit_back"}
    if _OFF.match(t):
        return {"act": "off"}
    if _ON.match(t):
        return {"act": "on"}
    raw = " ".join(str(text or "").split()).strip()
    m = _EDIT_N.match(raw.rstrip(" .!?") if raw else "")
    if m:
        n = m.group("n").lower()
        return {"act": "edit", "n": int(n) if n.isdigit() else _NUM[n], "words": m.group("w")}
    m = _ADD.match(raw.rstrip(" .!?") if raw else "")
    if m:
        return {"act": "add", "words": m.group("w")}
    return None


def handle(text: str, *, temporary: bool = False) -> Optional[str]:
    """The chat path: a sentence in, plain words out, None when it is not ours."""
    got = parse(text)
    if got is None:
        return None
    act = got["act"]
    if act == "list":
        return list_words()
    if act == "remove":
        return remove_number(got["n"])
    if act == "remove_all":
        return remove_all()
    if act == "remove_about":
        return remove_about(got["words"])
    if act == "put_back":
        return put_back()
    if act == "off":
        return set_on(False)
    if act == "on":
        return set_on(True)
    if act == "add":
        return add(got["words"], temporary=temporary)
    if act == "edit":
        return edit_number(got["n"], got["words"], temporary=temporary)
    if act == "edit_back":
        return edit_back()
    return None


_FROM_NOW_ON_RAW = re.compile(r"^.*?\bfrom\s+now\s+on\b[,:]?\s*(?:please\s+)?(?P<w>.+)$", re.I | re.S)


def from_now_on_words(text: str) -> str:
    """The tail of the owner's own "from now on, ..." sentence, in their case and
    spelling, or "" when the sentence has none."""
    m = _FROM_NOW_ON_RAW.match(" ".join(str(text or "").split()))
    return m.group("w").strip() if m else ""
