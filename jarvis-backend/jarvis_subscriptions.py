"""jarvis_subscriptions.py - the owner's own list of subscriptions: what each
costs, when it renews, how to cancel it, and whether signing in worked last
time (the owner's "All of the above", 2026-12-26).

NEW MODULE, shipped whole. NO ROUTE, NO PATCH, NO NEW SCREEN: the owner works
it by talking or typing to Atlas, so both apps have it at once (the same shape
as "how much did I spend", which answers in the chat). Every sentence is read
by code (`parse`) and answered by code (`run`) - no model is asked, so a
price or a date can never be invented.

WHAT THE OWNER CAN SAY
    add a subscription: Netflix, £10.99 a month, renews on the 5th
    add my Gym subscription, £30 monthly, renews 12 January, website gym.example,
        to cancel: ring the front desk
    what subscriptions do I have / what do my subscriptions cost
    when does Netflix renew / show my Netflix subscription
    Netflix is now £12.99 / my Netflix subscription renews on 3 February
    remind me 7 days before Netflix renews
    remind me 5 days before subscriptions renew      (all of them, and new ones)
    stop reminding me about Netflix / remind me about Netflix renewal again
    rename my Netflix subscription to Netflix Premium
    change the price of Netflix to £12 / change the Netflix renewal date to 3 May
    note on my Netflix subscription: cancel from the account page
    I cancelled Netflix / remove the Netflix subscription
    I couldn't sign in to Netflix because the password was wrong
    did the Netflix sign-in work?

RENEWAL REMINDERS are ordinary repeating reminders on the one scheduler
(Kind.plain_repeat: no card, deleted at once), so both apps already list them
under Coming up and nothing new has to fire them. Their words name the
subscription and the day, never the price: a notification or a spoken
reminder is not a place for money.

SIGN-IN PROBLEMS are one of a FIXED set of reasons (`REASONS`), never free
words, so a password, a code or anything else secret cannot be written down
here however the sentence is said. `record_signin` is the one door for any
other part of Atlas that signs in (the automatic sign-in being built
separately): a site or a name, whether it worked, and one reason.

WHAT IS KEPT: `subscriptions.db` in the Jarvis settings folder, beside
habits.db (JARVIS_SUBSCRIPTIONS_DB overrides it for the tests). Nothing is
sent anywhere, nothing is learned as memory, and the chat answers are marked
private. Atlas cannot cancel a subscription at the company; "I cancelled it"
only updates this list and stops the reminder.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import sqlite3
import threading
import time
import uuid
from fractions import Fraction
from pathlib import Path
from typing import Optional

import jarvis_sqlite

try:
    import jarvis_framework as fw
except Exception:                                            # noqa: BLE001
    fw = None

MAX_SUBS = 80
MAX_NAME = 60
MAX_CANCEL = 240
DEFAULT_LEAD = 3
MAX_LEAD = 60
REMIND_AT = "09:00"

#: The only reasons a failed sign-in can be filed under. Fixed words on
#: purpose: nothing the owner or a website says is copied into the file.
REASONS = {
    "password": "the password was refused",
    "code": "it asked for a code",
    "human_check": "it showed an \"are you human\" check",
    "locked": "the account was locked",
    "site": "the site did not load or showed an error",
    "other": "something else went wrong",
}

_SYMBOL = {"GBP": "£", "USD": "$", "EUR": "€"}
_CURRENCY = {"£": "GBP", "$": "USD", "€": "EUR", "pound": "GBP", "pounds": "GBP",
             "quid": "GBP", "gbp": "GBP", "dollar": "USD", "dollars": "USD",
             "buck": "USD", "bucks": "USD", "usd": "USD", "euro": "EUR",
             "euros": "EUR", "eur": "EUR"}
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday",
             "saturday", "sunday")
_MONTHS = ("January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December")

_LOCK = threading.RLock()


# --------------------------------------------------------------------------
#   Where
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:                                    # noqa: BLE001
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def db_path() -> Path:
    env = os.environ.get("JARVIS_SUBSCRIPTIONS_DB")
    return Path(env) if env else _config_dir() / "subscriptions.db"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS subs (
    id         TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    cents      INTEGER,
    currency   TEXT NOT NULL DEFAULT '',
    every      TEXT NOT NULL DEFAULT '',
    n          INTEGER NOT NULL DEFAULT 1,
    anchor     TEXT NOT NULL DEFAULT '',
    ends       TEXT NOT NULL DEFAULT '',
    lead       INTEGER NOT NULL DEFAULT 3,
    website    TEXT NOT NULL DEFAULT '',
    cancel     TEXT NOT NULL DEFAULT '',
    status     TEXT NOT NULL DEFAULT 'active',
    job        TEXT NOT NULL DEFAULT '',
    created    REAL NOT NULL,
    changed    REAL NOT NULL,
    signin_at  REAL,
    signin_ok  INTEGER,
    signin_why TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
"""


def _migrate(c) -> None:
    c.executescript(_SCHEMA)


def _connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    jarvis_sqlite.ensure_schema(path, _migrate)
    c = jarvis_sqlite.connect(path, timeout=30)
    c.row_factory = sqlite3.Row
    return c


def _audit(event: str, detail: dict) -> None:
    """Ids and counts only - never a name, a price or a website."""
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:                                        # noqa: BLE001
        pass


def _scheduler(sched=None):
    if sched is not None:
        return sched
    try:
        import jarvis_schedule
        return jarvis_schedule.get()
    except Exception:                                        # noqa: BLE001
        return None


# --------------------------------------------------------------------------
#   Dates and money
# --------------------------------------------------------------------------

def _today(now: float) -> _dt.date:
    lt = time.localtime(now)
    return _dt.date(lt.tm_year, lt.tm_mon, lt.tm_mday)


def _add_months(anchor: _dt.date, months: int) -> _dt.date:
    """`months` after `anchor`, on the anchor's own day, or the month's last
    day when it has none (31 January, then 28 February, then 31 March)."""
    idx = anchor.year * 12 + anchor.month - 1 + months
    y, m = idx // 12, idx % 12 + 1
    last = (_dt.date(y + (m == 12), m % 12 + 1, 1) - _dt.timedelta(days=1)).day
    return _dt.date(y, m, min(anchor.day, last))


def next_renewal(sub: dict, today: _dt.date) -> Optional[_dt.date]:
    """The next renewal on or after `today`. None when no date was given."""
    if not sub.get("anchor"):
        return None
    anchor = _dt.date.fromisoformat(sub["anchor"])
    every, n = sub.get("every") or "", max(1, int(sub.get("n") or 1))
    if anchor >= today or not every:
        return anchor
    if every == "week":
        step = 7 * n
        k = ((today - anchor).days + step - 1) // step
        return anchor + _dt.timedelta(days=k * step)
    months = n * (12 if every == "year" else 1)
    k = ((today.year - anchor.year) * 12 + today.month - anchor.month) // months
    got = _add_months(anchor, k * months)
    while got < today:
        k += 1
        got = _add_months(anchor, k * months)
    return got


def _ordinal(d: int) -> str:
    end = "th" if 11 <= d % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(d % 10, "th")
    return f"{d}{end}"


def _day_words(d: _dt.date, today: _dt.date) -> str:
    out = f"{d.day} {_MONTHS[d.month - 1]}"
    return out if d.year == today.year else f"{out} {d.year}"


def money(cents: Optional[int], currency: str = "") -> str:
    if cents is None:
        return ""
    body = f"{cents // 100:,}.{cents % 100:02d}"
    return f"{_SYMBOL.get(currency, '')}{body}"


def period_words(every: str, n: int) -> str:
    if every == "week":
        return "a week" if n == 1 else f"every {n} weeks"
    if every == "month":
        return "a month" if n == 1 else f"every {n} months"
    if every == "year":
        return "a year" if n == 1 else f"every {n} years"
    return ""


# --------------------------------------------------------------------------
#   The reminder
# --------------------------------------------------------------------------

def reminder_text(sub: dict) -> str:
    """What the reminder says. The name and the day - never the price."""
    name = sub["name"]
    if sub.get("ends"):
        ends = _dt.date.fromisoformat(sub["ends"])
        return f"{name} ends on {ends.day} {_MONTHS[ends.month - 1]}."
    anchor = _dt.date.fromisoformat(sub["anchor"])
    every = sub["every"]
    if every == "week":
        when = _WEEKDAYS[anchor.weekday()].title()
    elif every == "month":
        when = f"the {_ordinal(anchor.day)}"
    else:
        when = f"{anchor.day} {_MONTHS[anchor.month - 1]}"
    return f"{name} renews on {when}. Cancel before then if you no longer want it."


def reminder_rule(sub: dict, today: _dt.date) -> Optional[dict]:
    """The scheduler's own repeat rule for this subscription's reminder, `lead`
    days before each renewal; None when a repeat cannot say it. A first renewal
    far ahead (a free trial) gets a rule with a start, so it does not remind
    for renewals that will not happen."""
    if not sub.get("anchor") or not sub.get("every"):
        return None
    every, n, lead = sub["every"], max(1, int(sub["n"])), int(sub["lead"])
    anchor = _dt.date.fromisoformat(sub["anchor"])
    renews = next_renewal(sub, today + _dt.timedelta(days=lead))
    first = renews - _dt.timedelta(days=lead)
    if every == "week":
        lead = min(lead, 6)
        day = (anchor.weekday() - lead) % 7
        first = next_renewal(sub, today + _dt.timedelta(days=lead)) - _dt.timedelta(days=lead)
        if n == 1 and (first - today).days <= 7:
            return {"every": "week", "days": [day], "at": REMIND_AT}
        return {"every": "weeks", "weeks": n, "days": [day], "at": REMIND_AT,
                "start": first.isoformat()}
    months = n * (12 if every == "year" else 1)
    if months > 24:
        return None                  # the scheduler's longest "every N months"
    if months == 12 and (first - today).days <= 366:
        # A year without a 29 February, so the rule is a date every year has.
        ref = _dt.date(2023, anchor.month, min(anchor.day, 28) if anchor.month == 2
                       else anchor.day) - _dt.timedelta(days=lead)
        return {"every": "year", "month": ref.month, "day": ref.day, "at": REMIND_AT}
    lead = min(lead, 27)
    day = anchor.day - lead
    if day < 1:
        day = max(1, 28 + day)       # the month before: always ahead of the renewal
    if months == 1 and (first - today).days <= 31:
        return {"every": "month", "day": day, "at": REMIND_AT}
    renews = next_renewal(sub, today + _dt.timedelta(days=lead))
    start = (renews - _dt.timedelta(days=lead)).replace(day=1)
    return {"every": "months", "months": months, "day": day, "at": REMIND_AT,
            "start": start.isoformat()}


def _drop_job(sub: dict, sched) -> None:
    if sub.get("job") and sched is not None:
        try:
            sched.act(str(sub["job"]), "delete")
        except Exception:                                    # noqa: BLE001
            pass


def _set_job(sub: dict, sched, now: float) -> str:
    """Make this subscription's reminder; returns its job id, or "" when there
    is none (no date, too far ahead, or the list of jobs is full)."""
    if sched is None or sub.get("status") != "active" or int(sub.get("lead") or 0) < 0 \
            or not (sub.get("anchor") or sub.get("ends")):
        return ""
    today = _today(now)
    try:
        if sub.get("ends"):
            end = _dt.date.fromisoformat(sub["ends"])
            at = _dt.datetime.combine(end - _dt.timedelta(days=int(sub["lead"])),
                                      _dt.time(9, 0)).timestamp()
            job = sched.add_at("reminder", at, text=reminder_text(sub), source="app")
        else:
            rule = reminder_rule(sub, today)
            if rule is None:
                return ""
            job = sched.add_repeat("reminder", rule, text=reminder_text(sub), source="app")
        return str(job.get("id") or "")
    except Exception:                                        # noqa: BLE001
        return ""


def _job_of(sub: dict, sched) -> Optional[dict]:
    if not sub.get("job") or sched is None:
        return None
    try:
        return sched.job(str(sub["job"]))
    except Exception:                                        # noqa: BLE001
        return None


# --------------------------------------------------------------------------
#   The list
# --------------------------------------------------------------------------

def list_all(*, cancelled: bool = False) -> list:
    if not db_path().exists():
        return []
    with _LOCK, _connect() as c:
        rows = c.execute("SELECT * FROM subs ORDER BY name COLLATE NOCASE").fetchall()
    out = [dict(r) for r in rows]
    return out if cancelled else [s for s in out if s["status"] == "active"]


def _plain(name: str) -> str:
    out = " ".join(str(name or "").casefold().split())
    out = re.sub(r"^(?:my|the)\s+", "", out)
    return re.sub(r"\s+(?:subscription|membership|plan|account)$", "", out)


def host_of(website: str) -> str:
    text = str(website or "").strip().lower()
    text = re.sub(r"^https?://", "", text).split("/")[0].split("?")[0].split("@")[-1]
    text = text.split(":")[0].rstrip(".")
    text = text[4:] if text.startswith("www.") else text
    return text if re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", text) else ""


def find(name: str, *, cancelled: bool = False) -> Optional[dict]:
    """The one subscription a name or a website means, or None. An exact name
    wins; otherwise the words must match exactly one, never a guess."""
    want = _plain(name)
    if not want:
        return None
    subs = list_all(cancelled=cancelled)
    exact = [s for s in subs if _plain(s["name"]) == want]
    if exact:
        return sorted(exact, key=lambda s: s["status"] != "active")[0]
    host = host_of(name)
    if host:
        by_site = [s for s in subs if s["website"] == host]
        if len(by_site) == 1:
            return by_site[0]
    part = [s for s in subs
            if re.search(rf"(?<!\w){re.escape(want)}(?!\w)", _plain(s["name"]))]
    return part[0] if len(part) == 1 else None


def _save(sub: dict) -> None:
    keys = list(sub)
    with _LOCK, _connect() as c:
        c.execute(f"INSERT OR REPLACE INTO subs ({', '.join(keys)}) "
                  f"VALUES ({', '.join('?' for _ in keys)})", [sub[k] for k in keys])
        c.commit()


def add(fields: dict, *, sched=None, now: Optional[float] = None) -> dict:
    now = time.time() if now is None else now
    name = " ".join(str(fields.get("name") or "").split())[:MAX_NAME]
    if not name:
        raise ValueError("a subscription needs a name")
    with _LOCK:
        if len(list_all(cancelled=True)) >= MAX_SUBS:
            raise OverflowError(f"the list is full at {MAX_SUBS} - remove one first")
        sub = {"id": uuid.uuid4().hex[:12], "name": name, "cents": fields.get("cents"),
               "currency": fields.get("currency") or "", "every": fields.get("every") or "",
               "n": int(fields.get("n") or 1), "anchor": fields.get("anchor") or "",
               "ends": fields.get("ends") or "",
               "lead": min(MAX_LEAD, max(0, int(fields["lead"]))) if "lead" in fields else default_lead(),
               "website": host_of(fields.get("website", "")),
               "cancel": " ".join(str(fields.get("cancel") or "").split())[:MAX_CANCEL],
               "status": "active", "job": "", "created": now, "changed": now,
               "signin_at": None, "signin_ok": None, "signin_why": ""}
        sched = _scheduler(sched)
        sub["job"] = _set_job(sub, sched, now)
        try:
            _save(sub)
        except Exception:
            _drop_job(sub, sched)
            raise
    _audit("subscriptions.add", {"id": sub["id"]})
    return sub


def update(sub: dict, changes: dict, *, sched=None, now: Optional[float] = None) -> dict:
    """Change one entry. The reminder is made again only when something it
    says or counts from changed."""
    now = time.time() if now is None else now
    new = dict(sub, **changes, changed=now)
    if "website" in changes:
        new["website"] = host_of(changes["website"])
    if "cancel" in changes:
        new["cancel"] = " ".join(str(changes["cancel"]).split())[:MAX_CANCEL]
    if any(new[k] != sub[k] for k in ("name", "every", "n", "anchor", "ends", "lead",
                                      "status")):
        sched = _scheduler(sched)
        _drop_job(sub, sched)
        new["job"] = _set_job(new, sched, now)
    _save(new)
    _audit("subscriptions.update", {"id": new["id"]})
    return new


def remove(sub: dict, *, sched=None) -> None:
    _drop_job(sub, _scheduler(sched))
    with _LOCK, _connect() as c:
        c.execute("DELETE FROM subs WHERE id = ?", (sub["id"],))
        c.commit()
    _audit("subscriptions.remove", {"id": sub["id"]})


def record_signin(name_or_site: str, ok: bool, reason: str = "other",
                  *, now: Optional[float] = None) -> Optional[dict]:
    """The one door for "signing in worked / did not work". Returns the
    subscription it was filed on, or None when none matches. `reason` is one of
    REASONS; anything else is filed as "other", so no caller can write words."""
    sub = find(name_or_site, cancelled=True)
    if sub is None:
        return None
    sub = dict(sub, signin_at=time.time() if now is None else now,
               signin_ok=1 if ok else 0,
               signin_why="" if ok else (reason if reason in REASONS else "other"))
    _save(sub)
    _audit("subscriptions.signin", {"id": sub["id"], "ok": bool(ok)})
    return sub


def signin_words(sub: dict, today: _dt.date) -> str:
    if sub.get("signin_at") is None:
        return ""
    day = _day_words(_today(sub["signin_at"]), today)
    if sub.get("signin_ok"):
        return f"Signing in worked on {day}."
    return f"Sign-in failed on {day}: {REASONS.get(sub['signin_why'], REASONS['other'])}."


def reason_from(words: str) -> str:
    """Which of the fixed reasons a person's own words mean."""
    low = str(words or "").lower()
    for reason, pattern in (
            ("locked", r"\block(?:ed)?\b|suspended|disabled"),
            ("human_check", r"captcha|are you (?:a )?human|robot|human check"),
            ("code", r"\bcode\b|two.?step|two.?factor|2fa|verification|authenticator"),
            ("password", r"password|passcode|\bpin\b|credentials|wrong (?:email|login)"),
            ("site", r"site|page|server|load|error|down|timed? ?out")):
        if re.search(pattern, low):
            return reason
    return "other"


# --------------------------------------------------------------------------
#   Reading a sentence
# --------------------------------------------------------------------------

_MON = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
        r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_ORD = r"(?:[12]?\d|3[01])(?:st|nd|rd|th)"
_DATE = (rf"(?:(?:\d{{1,2}}(?:st|nd|rd|th)?(?:\s+of)?\s+{_MON}|{_MON}\s+(?:the\s+)?"
         rf"\d{{1,2}}(?:st|nd|rd|th)?)(?:,?\s+\d{{4}})?|\d{{4}}-\d{{2}}-\d{{2}}|"
         rf"\d{{1,2}}/\d{{1,2}}(?:/\d{{2,4}})?)(?![\w/])")
_WEEKDAY = r"(?:" + "|".join(_WEEKDAYS) + r")s?"
_WHEN = (rf"(?:{_DATE}|{_ORD}(?:\s+of\s+(?:the|each|every)\s+month)?(?!\w)|{_WEEKDAY}\b|"
         rf"tomorrow\b|today\b)")
_RENEWS = re.compile(rf"\b(?:and\s+)?(?:it\s+)?(?:renews?|renewing|renewal(?:\s+date)?|"
                     rf"next\s+(?:payment|bill|charge)|billed|charged|due)\s*(?:is\s+|:\s*)?"
                     rf"(?:on\s+)?(?:the\s+)?(?P<when>{_WHEN})", re.I)
_ENDS = re.compile(rf"\b(?:and\s+)?(?:it\s+)?(?:ends|ending|expires|runs\s+out|until)\s+"
                   rf"(?:on\s+)?(?:the\s+)?(?P<when>{_DATE})", re.I)
_PERIOD = re.compile(
    r"(?:\b(?:billed\s+|paid\s+|charged\s+)?(?:every\s+(?P<n>\d{1,2}|two|three|four|six|other)\s+"
    r"(?P<unit>week|month|year)s?\b|(?:a|per|every|each)\s+(?P<one>week|month|year)\b|"
    r"(?P<adv>weekly|fortnightly|monthly|quarterly|yearly|annually|annual)\b)"
    r"|/\s*(?P<slash>week|month|year|wk|mo|yr)\b)", re.I)
#: "1,200" and "1,200.50" (thousands), else "1200", "9.99" or "9,99".
_NUM = r"(?:\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d{1,6}(?:[.,]\d{1,2})?)"
_AMOUNT = re.compile(
    rf"(?:\b(?:at|for|costs?|costing|price(?:\s+is)?|is)\s+)?"
    rf"(?:(?P<g>\d{{1,6}})\s?(?P<gcur>pounds?|quid|dollars?|euros?)\s+(?:and\s+)?"
    rf"(?P<gp>\d{{2}})(?:\s?(?:pence|cents)\b)?(?!\s*(?:days?|weeks?|months?|/|st\b|nd\b|rd\b|th\b))|"
    rf"(?P<sym>[£$€])\s?(?P<a>{_NUM})|"
    rf"(?P<b>{_NUM})\s?(?P<cur>pounds?|quid|dollars?|bucks?|euros?|gbp|usd|eur)\b|"
    rf"(?<=\bat\s)(?P<c>{_NUM})|(?<=\bfor\s)(?P<d>{_NUM})|(?<=\bcosts\s)(?P<e>{_NUM})|"
    rf"(?P<f>\d{{1,6}}[.]\d{{2}}))(?!\d|[.,]\d)", re.I)
_CANCEL = re.compile(r"[,;.]?\s*\b(?:and\s+)?(?:to\s+cancel(?:\s+it)?|cancell?ation|how\s+to\s+cancel)"
                     r"\s*[:,-]\s*(?P<how>.+)$", re.I)
_WEBSITE = re.compile(r"\b(?:web\s?site|site)\s*(?:is\s+|:\s*)?(?P<site>(?:https?://)?"
                      r"[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/\S*?)?)(?=[,;\s]|\.?$)", re.I)
_LEAD = re.compile(r"\b(?:and\s+)?remind(?:\s+me)?\s+(?P<n>\d{1,2}|a|one|two)\s+(?P<unit>day|week)s?"
                   r"\s+(?:before(?:hand)?(?:\s+it(?:\s+renews)?)?|ahead|early)\b", re.I)

_WORD_N = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "six": 6, "other": 2}


def _when_date(when: str, today: _dt.date) -> tuple:
    """(date, shape) for a "renews on ..." phrase; shape is "date", "ordinal",
    "weekday" or "" when it is not a real day."""
    low = " ".join(when.lower().replace(",", " ").split())
    if low in ("today", "tomorrow"):
        return today + _dt.timedelta(days=low == "tomorrow"), "date"
    m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)(?:\s+of\s+(?:the|each|every)\s+month)?", low)
    if m:
        day = int(m.group(1))
        for k in range(0, 3):
            first = _add_months(today.replace(day=1), k)
            try:
                got = first.replace(day=day)
            except ValueError:
                continue
            if got >= today:
                return got, "ordinal"
        return None, ""
    if low.rstrip("s") in _WEEKDAYS:
        ahead = (_WEEKDAYS.index(low.rstrip("s")) - today.weekday()) % 7
        return today + _dt.timedelta(days=ahead), "weekday"
    try:
        import jarvis_quick                      # the one calendar-date reader
        got = jarvis_quick._calendar_day(low.replace("sept ", "sep "))
    except Exception:                                        # noqa: BLE001
        got = None
    if got is None:
        return None, ""
    _, year, month, day = got
    try:
        if year is not None:
            return _dt.date(year, month, day), "date"
        date = _dt.date(today.year, month, day)
        return (date if date >= today else _dt.date(today.year + 1, month, day)), "date"
    except ValueError:
        return None, ""


def _cut(text: str, m) -> str:
    return (text[:m.start()] + " \x00 " + text[m.end():]).strip()


_DAY_WORDS = ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth "
              "thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth").split()
_DAY_NUMBER = {w: n for n, w in enumerate(_DAY_WORDS, 1)}
_DAY_NUMBER.update({"twenty " + w: 20 + n for n, w in enumerate(_DAY_WORDS[:9], 1)})
_DAY_NUMBER.update({"thirtieth": 30, "thirty first": 31})
_SPOKEN_DAY = re.compile(r"(\b(?:on\s+the|renews\s+(?:on\s+)?the|due\s+(?:on\s+)?the)\s+)"
                         r"((?:twenty|thirty)[\s-](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)|"
                         r"first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|"
                         r"thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|"
                         r"twentieth|thirtieth)\b", re.I)


def _spoken_days(text: str) -> str:
    """A day said as a word ("renews on the third"), as Atlas Live hears it."""
    def digits(m):
        n = _DAY_NUMBER[re.sub(r"[\s-]+", " ", m.group(2).lower())]
        return m.group(1) + _ordinal(n)
    return _SPOKEN_DAY.sub(digits, text)


def read_details(text: str, today: _dt.date) -> dict:
    """The price, period, dates, website and notes in a run of words, and
    `rest`: what is left before the first of them (the name, when adding)."""
    out: dict = {}
    rest = _spoken_days(" ".join(str(text).split()))
    m = _CANCEL.search(rest)
    if m:
        out["cancel"] = m.group("how").strip(" .")
        rest = _cut(rest, m)
    m = _WEBSITE.search(rest)
    if m and host_of(m.group("site")):
        out["website"] = host_of(m.group("site"))
        rest = _cut(rest, m)
    m = _LEAD.search(rest)
    if m:
        n = _WORD_N.get(m.group("n").lower()) or int(m.group("n"))
        out["lead"] = min(MAX_LEAD, n * (7 if m.group("unit").lower() == "week" else 1))
        rest = _cut(rest, m)
    for pattern, ends in ((_ENDS, True), (_RENEWS, False)):
        m = pattern.search(rest)
        if not m:
            continue
        date, shape = _when_date(m.group("when"), today)
        if date is None:
            out["bad_date"] = m.group("when")
        elif ends:
            out["ends"] = date.isoformat()
        else:
            out["anchor"], out["shape"] = date.isoformat(), shape
        rest = _cut(rest, m)
    m = _PERIOD.search(rest)
    if m:
        if m.group("unit"):
            n = m.group("n").lower()
            out["every"], out["n"] = m.group("unit").lower(), _WORD_N.get(n) or int(n)
        elif m.group("adv"):
            out["every"], out["n"] = {"weekly": ("week", 1), "fortnightly": ("week", 2),
                                      "monthly": ("month", 1), "quarterly": ("month", 3),
                                      "yearly": ("year", 1), "annually": ("year", 1),
                                      "annual": ("year", 1)}[m.group("adv").lower()]
        else:
            unit = (m.group("one") or m.group("slash")).lower()
            out["every"] = {"wk": "week", "mo": "month", "yr": "year"}.get(unit, unit)
            out["n"] = 1
        rest = _cut(rest, m)
    m = _AMOUNT.search(rest)
    if m and m.group("g"):
        out["cents"] = int(m.group("g")) * 100 + int(m.group("gp"))
        out["currency"] = _CURRENCY[m.group("gcur").lower()]
        rest = _cut(rest, m)
    elif m:
        num = next(m.group(g) for g in ("a", "b", "c", "d", "e", "f") if m.group(g))
        num = re.sub(r",(?=\d{3}(?!\d))", "", num)      # thousands
        whole, _, part = num.replace(",", ".").partition(".")
        out["cents"] = int(whole) * 100 + int(part.ljust(2, "0") or 0)
        word = (m.group("sym") or m.group("cur") or "").lower()
        if word:
            out["currency"] = _CURRENCY[word]
        rest = _cut(rest, m)
    name = rest.split("\x00")[0]
    name = re.sub(r"(?:[\s,;:.\-]+|\b(?:at|for|costs?|costing|is|which|and|it)\b)+$", "",
                  name.strip(), flags=re.I)
    out["rest"] = re.sub(r"^(?:(?:called|named|to|for)\b|[\s,;:.\-])+", "", name, flags=re.I).strip()
    if "every" not in out and out.get("shape") == "ordinal":
        out["every"], out["n"], out["assumed"] = "month", 1, True
    elif "every" not in out and out.get("shape") == "weekday":
        out["every"], out["n"], out["assumed"] = "week", 1, True
    return out


_LEADIN = re.compile(r"^(?:(?:hey\s+)?(?:atlas|jarvis)[,:]?\s+|(?:please|can you|could you|"
                     r"would you|ok|okay)[,]?\s+)+", re.I)
_NAME = r"(?P<name>[^,:;?!]{1,60}?)"
_SUB = r"(?:\s+(?:subscription|membership))"


def _rx(pattern: str):
    return re.compile(pattern, re.I)


#: (op, pattern). Tried in order, on the whole sentence.
_PHRASES = (
    ("add", _rx(r"(?:add|track|keep\s+track\s+of)\s+(?:a\s+|an\s+|my\s+)?(?:new\s+)?"
                r"subscription(?:\s+(?:to|for|called)\b)?\s*[:,]?\s+(?P<rest>.+)")),
    ("add_named", _rx(rf"(?:add|track|keep\s+track\s+of)\s+(?:a\s+|an\s+|my\s+|the\s+)?"
                      rf"{_NAME}{_SUB}\b\s*(?P<more>.*)")),
    ("list", _rx(r"(?:what|which)\s+subscriptions\s+(?:do\s+i\s+have|am\s+i\s+paying\s+for|"
                 r"are\s+on\s+my\s+list)")),
    ("list", _rx(r"(?:(?:show|list)(?:\s+me)?\s+)?(?:all\s+)?my\s+subscriptions(?:\s+list)?")),
    ("list", _rx(r"what\s+am\s+i\s+subscribed\s+to")),
    ("list", _rx(r"(?:what|how\s+much)\s+(?:do|are)\s+(?:all\s+)?my\s+subscriptions\s+"
                 r"(?:cost(?:ing)?(?:\s+me)?|add\s+up\s+to)(?:\s+(?:a|per|each)\s+(?:month|year))?")),
    ("when", _rx(rf"when\s+(?:does|will|is)\s+(?:my\s+|the\s+)?{_NAME}(?:{_SUB})?\s+"
                 rf"(?:renew|end|expire|due(?:\s+to\s+renew)?)(?:ing)?(?:\s+again|\s+next)?")),
    ("when", _rx(rf"(?:what(?:'s|\s+is)\s+)(?:my\s+|the\s+)?{_NAME}(?:{_SUB})?\s+"
                 rf"renewal\s+date")),
    ("signin_ask", _rx(rf"(?:did|was)\s+(?:the\s+|my\s+)?{_NAME}\s+(?:sign|log)[\s-]?in\s+"
                       rf"(?:work(?:ing)?|fail(?:ed)?|ok(?:ay)?)(?:\s+last\s+time)?")),
    ("signin_ask", _rx(rf"did\s+(?:i|you)\s+have\s+(?:any\s+)?(?:problems?|trouble)\s+"
                       rf"(?:signing|logging)\s+in\s*(?:to|on|at)\s+(?:my\s+|the\s+)?{_NAME}"
                       rf"(?:\s+last\s+time)?")),
    ("signin_ok", _rx(rf"(?:i\s+)?(?:signed|logged)\s+in\s*(?:to|on|at)\s+(?:my\s+|the\s+)?{_NAME}"
                      rf"(?:\s+(?:fine|ok(?:ay)?|successfully|with\s+no\s+problems?))?")),
    ("signin_ok", _rx(rf"(?:the\s+|my\s+)?{_NAME}\s+(?:sign|log)[\s-]?in\s+(?:worked|is\s+fine)")),
    ("signin_bad", _rx(rf"(?:i\s+|you\s+|atlas\s+)?(?:couldn'?t|could\s+not|was\s*n'?o?t\s+able\s+to|"
                       rf"failed\s+to)\s+(?:sign|log)[\s-]?in\s*(?:to|on|at)\s+(?:my\s+|the\s+)?"
                       rf"(?P<name>[^,:;?!]{{1,60}}?)(?P<why>(?:\s+because\b|\s*[,:;-]\s+).*)?")),
    ("signin_bad", _rx(rf"(?:the\s+|my\s+)?{_NAME}\s+(?:sign|log)[\s-]?in\s+(?:failed|did\s*n'?o?t\s+work)"
                       rf"(?P<why>(?:\s+because\b|\s*[,:;-]\s+).*)?")),
    ("signin_bad", _rx(rf"(?:signing|logging)\s+in\s*(?:to|on|at)\s+(?:my\s+|the\s+)?{_NAME}\s+"
                       rf"(?:failed|did\s*n'?o?t\s+work)(?P<why>(?:\s+because\b|\s*[,:;-]\s+).*)?")),
    ("rename", _rx(rf"rename\s+(?:my\s+|the\s+)?{_NAME}(?:{_SUB})?\s+(?:to|as)\s+(?P<new>[^,:;?!]{{1,60}})")),
    ("price", _rx(rf"(?:change|set|update)\s+the\s+(?:price|cost)\s+(?:of|for)\s+(?:my\s+|the\s+)?{_NAME}"
                  rf"(?:{_SUB})?\s+to\s+(?P<more>.+)")),
    ("date", _rx(rf"(?:change|set|update|move)\s+(?:my\s+|the\s+)?{_NAME}(?:{_SUB})?(?:'s)?\s+"
                 rf"renewal(?:\s+date|\s+day)?\s+to\s+(?P<more>.+)")),
    ("default_lead", _rx(r"(?:always\s+)?remind\s+me\s+(?P<n>\d{1,2}|a|one|two|three|five|seven)\s+"
                         r"(?P<unit>day|week)s?\s+before\s+(?:(?:any|each|every|all(?:\s+of)?(?:\s+my)?|my)\s+)?"
                         r"subscriptions?\s+(?:renews?|ends?)")),
    ("mute", _rx(rf"(?:stop\s+reminding\s+me|don'?t\s+remind\s+me)\s+about\s+(?:my\s+|the\s+)?{_NAME}"
                 rf"(?:{_SUB})?(?:\s+(?:renewing|renewal))?")),
    ("mute", _rx(rf"turn\s+off\s+(?:the\s+)?(?:renewal\s+)?reminders?\s+for\s+(?:my\s+|the\s+)?"
                 rf"{_NAME}(?:{_SUB})?")),
    ("unmute", _rx(rf"(?:start\s+reminding\s+me|remind\s+me)\s+about\s+(?:my\s+|the\s+)?{_NAME}"
                   rf"(?:{_SUB}|\s+renewal)\s+again")),
    ("unmute", _rx(rf"turn\s+(?:back\s+)?on\s+(?:the\s+)?(?:renewal\s+)?reminders?\s+for\s+"
                   rf"(?:my\s+|the\s+)?{_NAME}(?:{_SUB})?")),
    ("note", _rx(rf"(?:add\s+a\s+)?cancel(?:lation)?\s+note\s+(?:on|for|to)\s+(?:my\s+|the\s+)?{_NAME}"
                 rf"(?:{_SUB})?\s+(?:saying|that\s+says)\s+(?P<how>.+)")),
    ("note", _rx(rf"(?:add\s+a\s+)?note\s+(?:on|for|to)\s+(?:my\s+|the\s+)?{_NAME}{_SUB}\s+"
                 rf"(?:saying|that\s+says)\s+(?P<how>.+)")),
    ("note", _rx(rf"(?:add\s+a\s+)?(?:cancel(?:lation)?\s+)?note\s+(?:on|for|to)\s+(?:my\s+|the\s+)?"
                 rf"{_NAME}{_SUB}\s*[:,-]\s*(?P<how>.+)")),
    ("note", _rx(rf"to\s+cancel\s+(?:my\s+|the\s+)?{_NAME}{_SUB}\s*[:,-]\s*(?P<how>.+)")),
    ("site", _rx(rf"(?:the\s+)?(?:web\s?site|site)\s+for\s+(?:my\s+|the\s+)?{_NAME}(?:{_SUB})?"
                 rf"\s+is\s+(?P<site>\S+)")),
    ("lead", _rx(rf"remind\s+me\s+(?P<n>\d{{1,2}}|a|one|two)\s+(?P<unit>day|week)s?\s+before\s+"
                 rf"(?:my\s+|the\s+)?{_NAME}(?:{_SUB})?\s+(?:renews|ends|renewal)")),
    ("cancelled", _rx(rf"i(?:'ve|\s+have)?\s+(?:just\s+)?cancell?ed\s+(?:my\s+|the\s+)?{_NAME}"
                      rf"(?:{_SUB})?")),
    ("cancelled", _rx(rf"mark\s+(?:my\s+|the\s+)?{_NAME}(?:{_SUB})?\s+(?:as\s+)?cancell?ed")),
    ("remove", _rx(rf"(?:remove|delete|stop\s+tracking)\s+(?:my\s+|the\s+)?{_NAME}{_SUB}")),
    ("remove", _rx(rf"(?:remove|delete)\s+(?:my\s+|the\s+)?{_NAME}\s+from\s+(?:my\s+)?subscriptions")),
    ("show", _rx(rf"(?:show|tell)(?:\s+me)?(?:\s+about)?\s+(?:my\s+|the\s+)?{_NAME}{_SUB}"
                 rf"(?:\s+details)?")),
    ("how", _rx(rf"how\s+do\s+i\s+cancel\s+(?:my\s+|the\s+)?{_NAME}(?:{_SUB})?")),
    ("change", _rx(rf"(?:change|set|update)\s+(?:my\s+|the\s+)?{_NAME}{_SUB}\s*(?:to\b|[:,])?"
                   rf"\s*(?P<more>.+)")),
    ("change", _rx(rf"(?:my\s+|the\s+)?{_NAME}(?:{_SUB})?\s+(?P<more>(?:is\s+now|now\s+costs|"
                   rf"has\s+gone\s+up\s+to|went\s+up\s+to|costs|renews|ends|is\s+billed)\b.+)")),
)


def parse(text) -> Optional[dict]:
    """The sentence as {"op", ...} when it is one of ours, else None. Reads no
    file, so it is safe to try on every message."""
    said = " ".join(str(text or "").split())
    said = _LEADIN.sub("", said).strip().rstrip(" .!?")
    if not said or len(said) > 600:
        return None
    for op, pattern in _PHRASES:
        m = pattern.fullmatch(said)
        if m:
            got = {k: (v or "").strip() for k, v in m.groupdict().items()}
            return dict(got, op=op)
    return None


#: "add my gym subscription renewal to my calendar" is the calendar's, and "add
#: a subscription box to my shopping list" the list's: never taken as adding one.
_ELSEWHERE = re.compile(r"\b(?:calendar|reminders?|shopping|to.?do|timers?|alarms?|list|event|"
                        r"notes?)\b", re.I)


def claims(op: Optional[dict]) -> bool:
    """True when this list should answer it. Everything about one entry is
    claimed only when that entry exists, and "what subscriptions do I have"
    only when the list has something - otherwise the sentence goes on to
    whoever would have had it (the bank-file finder, the calendar, the model)."""
    if op is None:
        return False
    kind = op["op"]
    if kind in ("add", "add_named"):
        said = " ".join(op.get(k, "") for k in ("name", "rest", "more"))
        return not _ELSEWHERE.search(_CANCEL.sub("", said))
    if kind == "list":
        return bool(list_all(cancelled=True))
    if kind == "default_lead":
        return True
    sub = find(op.get("name", ""), cancelled=True)
    if sub is None:
        return False
    if kind == "how":
        return bool(sub["cancel"])      # no note of the owner's: the model's job
    if kind == "change":
        got = read_details(op["more"], _today(time.time()))
        return any(k in got for k in ("cents", "every", "anchor", "ends", "lead",
                                      "website", "cancel", "bad_date"))
    return True


# --------------------------------------------------------------------------
#   Answering
# --------------------------------------------------------------------------

def _price(sub: dict) -> str:
    bits = [b for b in (money(sub["cents"], sub["currency"]),
                        period_words(sub["every"], sub["n"])) if b]
    return " ".join(bits)


def _line(sub: dict, today: _dt.date) -> str:
    bits = [_price(sub) or "price not given"]
    date = next_renewal(sub, today)
    if sub.get("ends"):
        ends = _dt.date.fromisoformat(sub["ends"])
        bits.append(f"{'ended' if ends < today else 'ends'} {_day_words(ends, today)}")
    elif date is not None:
        bits.append(f"renews {_day_words(date, today)}")
    return f"- {sub['name']}: {', '.join(bits)}"


def _reminder_words(sub: dict, sched, now: float) -> str:
    today = _today(now)
    if int(sub.get("lead") or 0) < 0 and sub["status"] == "active":
        return "The renewal reminder for it is off."
    job = _job_of(sub, sched)
    if job is None or job.get("state") not in (None, "active", "paused", "waiting", "ringing"):
        if sub["status"] != "active":
            return ""
        return "No reminder is set for it."
    due = job.get("due")
    if not isinstance(due, (int, float)):
        return "I'll remind you before it renews. It is under Coming up."
    on = _today(due)
    if sub.get("ends"):
        date, verb = _dt.date.fromisoformat(sub["ends"]), "ends"
    else:
        date, verb = next_renewal(sub, on), "renews"
    gap = (date - on).days
    ahead = "the day it " + verb if gap == 0 else \
        f"{gap} day{'s' if gap != 1 else ''} before it {verb}"
    out = f"I'll remind you on {_day_words(on, today)}, {ahead}. It is under Coming up."
    soonest = None if sub.get("ends") else next_renewal(sub, today)
    if soonest is not None and soonest < on:
        out = f"{_day_words(soonest, today)} is too soon for a reminder. " + out
    return out


def _totals(subs: list) -> str:
    """Per month and per year, a currency at a time, for the ones with a price
    and a repeating period."""
    year: dict = {}
    left = 0
    for s in subs:
        per = {"week": 52, "month": 12, "year": 1}.get(s["every"])
        if s["cents"] is None or per is None:
            left += 1
            continue
        year[s["currency"]] = year.get(s["currency"], 0) + Fraction(s["cents"] * per,
                                                                    max(1, s["n"]))
    out = [f"About {money(round(v / 12), cur)} a month, {money(round(v), cur)} a year"
           + (" (no currency given)." if not cur and len(year) > 1 else ".")
           for cur, v in sorted(year.items())]
    if out and left:
        out.append(f"{left} without a price or period {'is' if left == 1 else 'are'} not counted.")
    return "\n".join(out)


def _list_words(now: float) -> str:
    today = _today(now)
    subs = list_all()
    gone = [s for s in list_all(cancelled=True) if s["status"] != "active"]
    if not subs:
        out = ["You have no current subscriptions on your list."]
    else:
        out = [f"Your subscriptions ({len(subs)}):"]
        for s in subs:
            failed = s["signin_at"] is not None and not s["signin_ok"]
            out.append(_line(s, today) + (f". {signin_words(s, today)}" if failed else ""))
        total = _totals(subs)
        if total:
            out.append(total)
    if gone:
        out.append("Cancelled: " + ", ".join(s["name"] for s in gone) + ".")
    out.append("This is the list you gave me. To find charges in a bank export, ask me to "
               "find subscriptions in your bank file.")
    return "\n".join(out)


def _add_words(fields: dict, sched, now: float) -> str:
    name = fields.get("rest", "")
    if not name:
        return ("What is it called? Say it like this: add a subscription: Netflix, "
                "£10.99 a month, renews on the 5th.")
    if fields.get("bad_date"):
        return (f"I could not read the date \"{fields['bad_date']}\", so I added nothing. "
                "Say it like \"renews on 5 January\".")
    old = find(name)
    if old is not None and _plain(old["name"]) == _plain(name):
        return (f"{old['name']} is already on your list. To change it, say "
                f"\"{old['name']} is now £12.99\" or \"my {old['name']} subscription renews "
                "on 5 January\".")
    try:
        sub = add(dict(fields, name=name), sched=sched, now=now)
    except (ValueError, OverflowError) as exc:
        return f"I did not add it: {exc}."
    today = _today(now)
    out = [f"Added {sub['name']} to your subscriptions.", _line(sub, today)[2:] + "."]
    if fields.get("assumed"):
        out.append(f"I took it as billed {period_words(sub['every'], sub['n'])}.")
    if not (sub["anchor"] or sub["ends"]):
        out.append("No reminder yet: tell me when it renews.")
    elif not (sub["every"] or sub["ends"]):
        out.append("No reminder yet: tell me how often it bills.")
    else:
        out.append(_reminder_words(sub, sched, now))
    return " ".join(out)


def _lead_days(op: dict) -> int:
    word = op["n"].lower()
    n = _WORD_N.get(word) or {"five": 5, "seven": 7}.get(word) or int(word)
    return min(MAX_LEAD, n * (7 if op["unit"].lower() == "week" else 1))


def default_lead() -> int:
    """How many days ahead a new subscription reminds, unless the owner said for that one."""
    if not db_path().exists():
        return DEFAULT_LEAD
    with _LOCK, _connect() as c:
        row = c.execute("SELECT v FROM meta WHERE k = 'lead'").fetchone()
    try:
        return min(MAX_LEAD, max(0, int(row[0])))
    except (TypeError, ValueError, IndexError):
        return DEFAULT_LEAD


def _set_default_lead(lead: int, sched, now: float) -> str:
    """One setting for every subscription: new ones, and the ones already listed
    that have their reminder on."""
    with _LOCK, _connect() as c:
        c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('lead', ?)", (str(lead),))
        c.commit()
    changed = 0
    for sub in list_all():
        if sub["lead"] >= 0 and sub["lead"] != lead:
            update(sub, {"lead": lead}, sched=sched, now=now)
            changed += 1
    days = f"{lead} day{'s' if lead != 1 else ''}"
    also = f" I moved {changed} reminder{'s' if changed != 1 else ''} to match." if changed else ""
    return f"Done. I'll remind you {days} before a subscription renews.{also}"


def run(op: dict, *, sched=None, now: Optional[float] = None) -> str:
    """The answer to a sentence `claims` said is ours."""
    now = time.time() if now is None else now
    today = _today(now)
    sched = _scheduler(sched)
    kind = op["op"]
    if kind == "add":
        return _add_words(read_details(op["rest"], today), sched, now)
    if kind == "add_named":
        return _add_words(dict(read_details(op["more"], today), rest=op["name"]), sched, now)
    if kind == "list":
        return _list_words(now)
    if kind == "default_lead":
        return _set_default_lead(_lead_days(op), sched, now)
    sub = find(op["name"], cancelled=True)
    if sub is None:
        return "That is not on your subscription list."
    name = sub["name"]
    if kind == "when":
        if sub["status"] != "active":
            return f"You marked {name} as cancelled."
        if sub["ends"]:
            date = _dt.date.fromisoformat(sub["ends"])
            verb = "ended on" if date < today else "ends on"
        else:
            date, verb = next_renewal(sub, today), "renews on"
        if date is None:
            return f"I don't have a renewal date for {name}. Tell me when it renews."
        price = _price(sub)
        return f"{name} {verb} {_day_words(date, today)}" + (f" ({price})." if price else ".")
    if kind == "how":
        site = f" Website: {sub['website']}." if sub["website"] else ""
        return f"Your note on cancelling {name}: {sub['cancel']}.{site}"
    if kind == "show":
        out = [_line(sub, today)[2:] + "."]
        if sub["status"] != "active":
            out.append("You marked it as cancelled.")
        if sub["website"]:
            out.append(f"Website: {sub['website']}.")
        out.append(f"To cancel: {sub['cancel']}." if sub["cancel"]
                   else "I have no note on how to cancel it.")
        out.append(signin_words(sub, today))
        if sub["status"] == "active" and (sub["anchor"] or sub["ends"]):
            out.append(_reminder_words(sub, sched, now))
        return "\n".join(w for w in out if w)
    if kind == "rename":
        new_name = " ".join(op["new"].split())[:MAX_NAME]
        other = find(new_name, cancelled=True)
        if other is not None and other["id"] != sub["id"] and _plain(other["name"]) == _plain(new_name):
            return f"You already have {other['name']} on your list, so I changed nothing."
        update(sub, {"name": new_name}, sched=sched, now=now)
        return f"Renamed {name} to {new_name}."
    if kind in ("mute", "unmute"):
        new = update(sub, {"lead": -1 if kind == "mute" else default_lead()}, sched=sched, now=now)
        if kind == "mute":
            return (f"Turned off the renewal reminder for {name}. Say \"remind me about {name} "
                    "renewal again\" to turn it back on.")
        if not (new["anchor"] or new["ends"]):
            return f"Noted for {name}. Tell me when it renews and I'll set the reminder."
        return f"Turned it back on for {name}. {_reminder_words(new, sched, now)}"
    if kind in ("price", "date"):
        said = op["more"]
        # A bare number after "to" is the price; a bare date is the renewal day.
        lead_word = "costs " if kind == "price" else "renews on "
        got = read_details(lead_word + said, today)
        if kind == "price" and "cents" not in got:
            return "I could not read a price there, so I changed nothing. Say it like \"£12.99\"."
        if kind == "date" and "anchor" not in got:
            return "I could not read a date there, so I changed nothing. Say it like \"5 January\"."
        op = dict(op, op="change", more=lead_word + said)
        return run(op, sched=sched, now=now)
    if kind == "change":
        got = read_details(op["more"], today)
        if got.get("bad_date"):
            return (f"I could not read the date \"{got['bad_date']}\", so I changed nothing. "
                    "Say it like \"5 January\".")
        changes = {k: got[k] for k in ("cents", "currency", "anchor", "ends", "lead",
                                       "website", "cancel") if k in got}
        if "anchor" in changes:
            changes["ends"] = ""
        if "every" in got and not (got.get("assumed") and sub["every"]):
            changes["every"], changes["n"] = got["every"], got["n"]
        if sub["status"] != "active" and any(k in changes for k in ("cents", "anchor", "ends")):
            changes["status"] = "active"
        new = update(sub, changes, sched=sched, now=now)
        out = f"Updated {name}: {_line(new, today).split(': ', 1)[1]}."
        if any(k in changes for k in ("anchor", "ends", "every", "lead", "status")) \
                and (new["anchor"] or new["ends"]):
            out += " " + _reminder_words(new, sched, now)
        return out
    if kind == "note":
        update(sub, {"cancel": op["how"]}, sched=sched, now=now)
        return f"Saved how to cancel {name}."
    if kind == "site":
        if not host_of(op["site"]):
            return "That does not look like a website address, so I changed nothing."
        update(sub, {"website": op["site"]}, sched=sched, now=now)
        return f"Saved the website for {name}: {host_of(op['site'])}."
    if kind == "lead":
        lead = _lead_days(op)
        new = update(sub, {"lead": lead}, sched=sched, now=now)
        if not (new["anchor"] or new["ends"]):
            return f"Noted for {name}. Tell me when it renews and I'll set the reminder."
        return f"Done for {name}. {_reminder_words(new, sched, now)}"
    if kind == "cancelled":
        update(sub, {"status": "cancelled"}, sched=sched, now=now)
        return (f"Marked {name} as cancelled and stopped its reminder. I only updated your "
                "list: I did not contact the company.")
    if kind == "remove":
        remove(sub, sched=sched)
        return f"Removed {name} from your list and stopped its reminder."
    if kind == "signin_ok":
        record_signin(name, True, now=now)
        return f"Noted: signing in to {name} worked."
    if kind == "signin_bad":
        reason = reason_from(op.get("why", ""))
        record_signin(name, False, reason, now=now)
        return (f"Noted for {name}: the sign-in failed ({REASONS[reason]}). I keep the reason "
                "only, never a password or a code.")
    if kind == "signin_ask":
        return signin_words(sub, today) or f"I have no record of signing in to {name}."
    return "That is not something I can do with your subscriptions yet."
