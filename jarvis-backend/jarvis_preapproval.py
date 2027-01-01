"""jarvis_preapproval.py - a yes given when a task is scheduled, not when it runs.

NEW MODULE, shipped whole. It holds the RULES only; jarvis_schedule.py raises
the cards and runs things, jarvis_scheduled_modes.py uses it for its Internet
steps, and jarvis_owner_check.py decides which cards need the phone's signature.

THE OWNER'S WORDS (2026-12-27, decisions.d)
    "Tasks that require my yes, or approval with a finger print or windows
    hello that are being scheduled will have atlas get that permission before
    actually scheduling the task. And if there are deviations prior to the task
    being started or while the task is running, it will pause. I also want the
    user to be able to set up acceptable deviations for tasks so there's
    flexibility and not every task will run into a problem and essentially
    freeze until the user gets to it."

THE SHAPE
  * ONE card when the task is scheduled. It says exactly what will happen,
    what is pinned (which program, which signed version), what makes it pause,
    what may differ, and when the approval runs out. A yes covers that and
    nothing else. No means nothing is scheduled.
  * At its time the task is checked against that record. Nothing changed (or
    only in ways he said are fine): it runs, with no new card. Otherwise it
    does NOT run; it says why and asks again.
  * One-off: the approval ends with the task. Repeating: it lasts 30 days,
    then asks again.
  * NEVER fine, whatever he picked: a different program, different words or
    time (an edit), different news feeds or weather source, an older version,
    Lockdown on. Nothing in this file can approve a card.

WHAT CAN BE APPROVED AHEAD (a closed list, `WHAT`): opening a program,
closing apps on the phone from the owner's close list (2026-12-31), a reminder's own task (your briefing, or an update), a job in your own words
that has no card of its own, routine parts that run one of those, and a
scheduled mode's Internet steps. Nothing that pays, sends to someone, deletes
or changes a security setting is on it.

WHERE IT IS KEPT: one JSON column (`approval`) on the job's own row in
schedule.db, so deleting the job deletes the approval. Like the rest of that
file it is plain data on this PC: a program already running as the owner could
edit it (docs/APPROVAL-GAP-DESIGN.md says why that cannot be stopped here).
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Optional

#: The kinds of thing a record can cover.
WHAT = ("open-app", "close-apps", "task", "job", "update", "steps", "mode")

#: Minutes late that are fine unless he says otherwise. -1 is "any time".
DEFAULT_LATE_MINUTES = 15
ANY_TIME = -1
LATE_CHOICES = (15, 60, 360, 1440, ANY_TIME)
MAX_LATE_MINUTES = 7 * 24 * 60
#: A repeating task's approval lasts this long, then it asks again.
REPEAT_DAYS = 30
#: A one-off allowed "any time" still ends this long after its time.
ANY_TIME_KEEP = 7 * 86400.0
#: Never stricter than the scheduler's own "late" (jarvis_schedule.LATE_AFTER).
GRACE = 120.0

BOOL_KEYS = ("newer_version", "keep_going")


class Refused(ValueError):
    """An allowance that cannot be set, in words."""


def default_allow() -> dict:
    return {"late_minutes": DEFAULT_LATE_MINUTES, "newer_version": False,
            "keep_going": False}


def allow_keys(what: str) -> tuple:
    """Which allowances mean something for this kind of task."""
    if what == "update":
        return ("late_minutes", "newer_version")
    if what == "mode":
        # A mode's late time is skipped, never run (jarvis_scheduled_modes).
        return ("keep_going",)
    return ("late_minutes",)


def clean_allow(raw, what: str, base: Optional[dict] = None) -> dict:
    """`base` (or the defaults) with the allowances in `raw` applied. Refused,
    in one sentence, for anything that is not one of this task's own."""
    out = dict(default_allow())
    if base:
        out.update({k: base[k] for k in out if k in base})
    if raw is None:
        return out
    if not isinstance(raw, dict):
        raise Refused("What may differ is a list of named allowances.")
    keys = allow_keys(what)
    for key, value in raw.items():
        if key not in keys:
            raise Refused("That kind of task has no allowance called \u201c{0}\u201d."
                          .format(str(key)[:40]))
        if key in BOOL_KEYS:
            if not isinstance(value, bool):
                raise Refused("That allowance is on or off.")
            out[key] = value
        else:
            if isinstance(value, bool) or not isinstance(value, int):
                raise Refused("How late is a whole number of minutes.")
            if value != ANY_TIME and not 0 <= value <= MAX_LATE_MINUTES:
                raise Refused("How late is 0 minutes to 7 days, or any time.")
            out[key] = value
    return out


def loosens(old: dict, new: dict) -> bool:
    """True when `new` lets more through than `old`. Loosening raises a card;
    tightening is at once."""
    for key in BOOL_KEYS:
        if new.get(key) and not old.get(key):
            return True
    a = old.get("late_minutes", DEFAULT_LATE_MINUTES)
    b = new.get("late_minutes", DEFAULT_LATE_MINUTES)
    if b == ANY_TIME:
        return a != ANY_TIME
    return a != ANY_TIME and b > a


def fingerprint(kind: str, text: str, action, rule, due, steps) -> str:
    """What the task WAS when he said yes. Any edit changes it. A repeat is
    fixed by its rule; a one-off by its time."""
    body = [str(kind or ""), str(text or ""), action or None,
            {k: v for k, v in rule.items() if k != "ends"} if rule else None,
            None if rule or due is None else round(float(due), 1), steps or None]
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode("utf-8")).hexdigest()


def new_record(what: str, pin: dict, fp: str, allow: dict) -> dict:
    return {"v": 1, "status": "waiting", "what": what, "pin": pin, "fp": fp,
            "allow": allow, "approved_at": None, "until": None, "held": None}


def approved(record: dict, *, now: float, due: Optional[float], repeats: bool) -> dict:
    """The record after a person's yes: dated, and with its end."""
    out = dict(record)
    out.update(status="approved", approved_at=now, held=None)
    if repeats:
        out["until"] = now + REPEAT_DAYS * 86400.0
    else:
        late = out["allow"].get("late_minutes", DEFAULT_LATE_MINUTES)
        span = ANY_TIME_KEEP if late == ANY_TIME else max(GRACE, late * 60.0)
        out["until"] = max(now, float(due or now)) + span + GRACE
    return out


def decode(raw) -> dict:
    """A stored record, or {} for none. A damaged one reads as
    {"damaged": True}, which never runs anything on its own."""
    if not raw:
        return {}
    try:
        got = json.loads(raw) if isinstance(raw, str) else raw
        ok = (isinstance(got, dict) and got.get("v") == 1 and got.get("what") in WHAT
              and got.get("status") in ("waiting", "approved", "held")
              and isinstance(got.get("pin"), dict) and isinstance(got.get("fp"), str)
              and isinstance(got.get("allow"), dict))
        if ok:
            got["allow"] = clean_allow(
                {k: v for k, v in got["allow"].items() if k in allow_keys(got["what"])},
                got["what"])
            return got
    except Exception:                                   # noqa: BLE001
        pass
    return {"damaged": True}


def lateness_words(minutes: int) -> str:
    if minutes == ANY_TIME:
        return "any time"
    if minutes % 1440 == 0 and minutes:
        n = minutes // 1440
        return "{0} day{1}".format(n, "" if n == 1 else "s")
    if minutes % 60 == 0 and minutes:
        n = minutes // 60
        return "{0} hour{1}".format(n, "" if n == 1 else "s")
    return "{0} minute{1}".format(minutes, "" if minutes == 1 else "s")


#: ---- what differs ----------------------------------------------------------

def deviations(record: dict, *, now: float, due: Optional[float], fp: str,
               facts: dict, lockdown: bool = False) -> list:
    """Every reason this run is not what was approved, as (code, sentence).
    [] means run it. `facts` is what is true now, in the same shape as the pin
    (`update` also carries "installed", "published" and "newer(a, b)" results:
    see `update_problems`)."""
    if not record or record.get("damaged") or record.get("status") == "waiting":
        return [("record", "The saved approval could not be read.")]
    out = []
    if lockdown:
        out.append(("lockdown", "Lockdown is on."))
    if record.get("until") is not None and now > float(record["until"]):
        out.append(("expired", "The approval has run out."))
    if fp != record.get("fp"):
        out.append(("changed", "The task was changed after you approved it."))
    allow = record.get("allow") or default_allow()
    if due is not None and record.get("what") != "mode":
        # An approval given after the time had passed starts the clock then.
        since = max(float(due), float(record.get("approved_at") or 0.0))
        late = now - since
        limit = allow.get("late_minutes", DEFAULT_LATE_MINUTES)
        if limit != ANY_TIME and late > max(GRACE, limit * 60.0):
            out.append(("late", "It is {0} late; you allowed {1}.".format(
                lateness_words(max(1, int(late // 60))), lateness_words(limit))))
    pin, what = record.get("pin") or {}, record.get("what")
    if what == "open-app":
        if facts.get("problem"):
            out.append(("program", facts["problem"]))
        elif facts.get("target") != pin.get("target"):
            out.append(("program", "\u201c{0}\u201d now opens something different."
                        .format(pin.get("app", "That program"))))
    elif what == "close-apps":
        if facts.get("problem"):
            out.append(("apps", facts["problem"]))
        elif facts.get("apps") != pin.get("apps"):
            out.append(("apps", "Your list of apps to close changed."))
    elif what == "job":
        if facts.get("problem"):
            out.append(("job", facts["problem"]))
        elif facts.get("intent") != pin.get("intent"):
            out.append(("job", "Atlas now reads your words as a different job."))
    elif what == "update":
        out.extend(update_problems(pin, allow, facts))
    elif what == "mode":
        if facts.get("news") != pin.get("news"):
            out.append(("news", "Your list of news feeds changed."))
        if facts.get("weather") != pin.get("weather"):
            out.append(("weather", "Where the weather comes from changed."))
    elif what == "steps":
        pinned = pin.get("parts") or {}
        now_parts = facts.get("parts") or {}
        for key, part_pin in pinned.items():
            inner = dict(record, what=part_pin.get("what"), pin=part_pin,
                         status="approved", until=None, fp=fp)
            got = now_parts.get(key)
            if got is None:
                continue
            out.extend(deviations(inner, now=now, due=None, fp=fp, facts=got))
    return out


def update_problems(pin: dict, allow: dict, facts: dict) -> list:
    """An update's own checks. `facts`: {"published": str|None,
    "older_than_pin": bool, "newer_than_pin": bool, "problem": str}."""
    if facts.get("problem"):
        return [("update", facts["problem"])]
    published = facts.get("published")
    if not published:
        return [("update", "Atlas could not read the release page.")]
    to = pin.get("to")
    if to is None:
        return []           # "whatever newer signed release is out then"
    if facts.get("older_than_pin"):
        return [("older", "The published release is now {0}, older than the {1} you "
                          "approved.".format(published, to))]
    if facts.get("newer_than_pin") and not allow.get("newer_version"):
        return [("newer", "A newer version ({0}) came out after you approved {1}."
                 .format(published, to))]
    return []


#: ---- the words -------------------------------------------------------------

def pauses_words(record: dict) -> list:
    what = record.get("what")
    allow = record.get("allow") or default_allow()
    out = []
    if what == "open-app":
        out.append("the program it opens is not the one shown here")
    elif what == "close-apps":
        out.append("the apps it would close are not the ones shown here, or closing is "
                   "switched off")
    elif what == "job":
        out.append("Atlas would read your words as a different job")
    elif what == "update":
        if not allow.get("newer_version") and (record.get("pin") or {}).get("to"):
            out.append("a newer version than the one shown comes out first")
        out.append("the release is older than shown, or cannot be read")
    elif what == "mode":
        out.append("your news feeds or weather source change")
        if not allow.get("keep_going"):
            out.append("a step does not work (the rest wait for you)")
    limit = allow.get("late_minutes", DEFAULT_LATE_MINUTES)
    if what != "mode" and limit != ANY_TIME:
        out.append("it would run more than {0} late".format(lateness_words(limit)))
    if what != "mode":
        out.append("you change it, or Lockdown is on")
    else:
        out.append("Lockdown is on")
    return out


def allowed_words(record: dict) -> list:
    what = record.get("what")
    allow = record.get("allow") or default_allow()
    out = []
    if "late_minutes" in allow_keys(what):
        limit = allow.get("late_minutes", DEFAULT_LATE_MINUTES)
        out.append("It may run {0}".format(
            "at any later time" if limit == ANY_TIME
            else "up to {0} late".format(lateness_words(limit))))
    if what == "update" and allow.get("newer_version"):
        out.append("It may install a newer signed version than the one shown")
    if what == "mode" and allow.get("keep_going"):
        out.append("It carries on when a step does not work")
    return out


def options(record: dict) -> list:
    """The allowances as an app draws them: generic, so a new one needs no new
    app screen."""
    what = record.get("what")
    allow = record.get("allow") or default_allow()
    out = []
    for key in allow_keys(what):
        if key == "late_minutes":
            choices = list(LATE_CHOICES)
            if allow[key] not in choices:
                choices.insert(0, allow[key])
            out.append({"key": key, "label": "May run late", "value": allow[key],
                        "choices": [{"value": c, "label": lateness_words(c)}
                                    for c in choices]})
        else:
            out.append({"key": key, "value": bool(allow.get(key)),
                        "label": {"newer_version": "A newer version is fine",
                                  "keep_going": "Carry on past a failed step"}[key]})
    return out


#: ---- allowances said in a sentence ----------------------------------------

_AMOUNT = (r"(?P<n>\d{1,3}|an?|one|two|three|four|five|six|half an)\s+"
           r"(?P<unit>minutes?|mins?|hours?|hrs?|days?)")
_NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
_LATE = re.compile(
    r"(?:\s*[,;.]\s*|\s+(?:and\s+|but\s+)?)"
    r"(?:(?:it(?:'s| is)\s+(?:ok(?:ay)?|fine)\s+(?:if\s+it(?:'s| is| runs)\s+)?)|"
    r"(?:it\s+(?:can|may)\s+(?:run|be)\s+))"
    r"(?:up\s+to\s+" + _AMOUNT + r"\s+late|(?P<any>late|at\s+any\s+(?:later\s+)?time))\s*$")
_NEWER = re.compile(
    r"(?:\s*[,;.]\s*|\s+)(?:(?:even\s+)?if\s+(?:there(?:'s| is)\s+)?a\s+newer\s+"
    r"(?:one|version)\s+(?:comes?\s+out|is\s+out)(?:\s+(?:first|by\s+then))?|"
    r"even\s+if\s+there(?:'s| is)\s+a\s+newer\s+(?:one|version)(?:\s+by\s+then)?|"
    r"(?:with\s+)?whatever(?:'s| is)\s+(?:the\s+)?newest(?:\s+then|\s+by\s+then)?|"
    r"newer\s+versions?\s+(?:is|are)\s+(?:ok(?:ay)?|fine))\s*$")


def _minutes(m: re.Match) -> int:
    if m.group("any"):
        return ANY_TIME
    n, unit = m.group("n"), m.group("unit")
    if n == "half an":
        return 30 if unit.startswith(("hour", "hr")) else 1
    count = _NUM.get(n) or int(n)
    per = 60 if unit.startswith(("hour", "hr")) else 1440 if unit.startswith("day") else 1
    return min(count * per, MAX_LATE_MINUTES)


def lateness_from(amount: Optional[str]) -> Optional[int]:
    """"2 hours", "an hour", "any time" -> minutes, or None."""
    text = " ".join(str(amount or "").lower().split())
    if text in ("any time", "anytime", "whenever"):
        return ANY_TIME
    m = re.fullmatch(r"(?P<any>(?!))?" + _AMOUNT, text)
    return _minutes(m) if m else None


def split_allow(sentence: str) -> tuple:
    """(sentence without its allowances, {allowances}). The allowances are
    only ever read from the END of the owner's own sentence."""
    text, allow = str(sentence or "").strip(" .!?"), {}
    while True:
        m = _NEWER.search(text)
        if m:
            allow["newer_version"] = True
            text = text[:m.start()].strip(" ,;.")
            continue
        m = _LATE.search(text)
        if m:
            allow["late_minutes"] = _minutes(m)
            text = text[:m.start()].strip(" ,;.")
            continue
        return text, allow
