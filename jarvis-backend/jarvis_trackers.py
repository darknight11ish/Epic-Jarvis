"""jarvis_trackers.py - the owner's own trackers: "keep track of how much I
spend on gas", "log 40 dollars of gas", "I slept 7 hours", "how much did I
spend on gas this month" (the owner's ask of 2026-12-13).

NEW MODULE, shipped whole. It has no store file of its own: its
two tables live in schedule.db, beside the named lists, so a tracker is backed
up, locked ("Reminders and to-dos" in the lock list) and moved exactly as the
lists are. The scheduler hands it a connection (`jarvis_schedule.Scheduler._db`)
and it never opens a file by itself.

WHAT IT IS, AND WHAT IT IS NOT
A tracker is a name the owner chose ("gas", "sleep"), with an optional unit
("$", "hours"), and a list of entries: a number, the day it is for, and an
optional note in the owner's own words ("road trip"). Reading a tracker gives
the entries and a plain total over a period the owner asked about. There is no
score, no streak, no goal, no "you spent too much" and no advice: a total is a
sum of the numbers the owner said, and nothing here comments on it.

It learns NOTHING and sends NOTHING. The fast path reaches it through the
scheduler's seam (`tracker_phrase_parse` / `tracker_phrase_run`), the same way
the mood log is reached, so the chat module that can learn facts never names
it; every answer that quotes a number is private. It is not a model tool.

No card is raised: logging a number is personal logging, the same class as
ticking a to-do or logging a mood. Removing ONE entry is immediate, the way
crossing one item off a list is. A whole tracker WITH entries is never deleted
by chat - the same rule the named lists follow for "clear the shopping list".

The audit log gets ids and counts only, never a name, a number or a note.

ROUTES (2026-12-15, so both apps can show and change trackers): GET and POST
/api/trackers, from this module's own install(), called by the drop-in folder
plugins/ready/trackers - no patch. The apps may do what chat does, plus two
things chat never does: remove ONE chosen entry, and delete a whole tracker
with its entries, which each app asks "are you sure?" about first (the same
shape as Clear list). Neither raises a card: it is the owner's own log.
"""
from __future__ import annotations

import datetime as _dt
import re
import time
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

# --------------------------------------------------------------------------
#   Numbers
# --------------------------------------------------------------------------

MAX_TRACKERS = 30
MAX_ENTRIES = 20000        # all trackers together
MAX_NAME = 30              # a tracker's name, like a named list's
MAX_NOTE = 300             # an entry's note, like a list item's
MAX_AMOUNT = 1_000_000_000
SHOW_ENTRIES = 7           # how many entries a chat read lists

_SCHEMA = """
CREATE TABLE IF NOT EXISTS trackers (
    key      TEXT PRIMARY KEY,
    unit     TEXT NOT NULL DEFAULT '',
    created  REAL NOT NULL,
    changed  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tracker_entries (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    tracker  TEXT NOT NULL,
    value    REAL NOT NULL,
    unit     TEXT NOT NULL DEFAULT '',
    day      TEXT NOT NULL,
    at       REAL NOT NULL,
    note     TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS tracker_entries_by_day ON tracker_entries(tracker, day);
"""

#: Units the owner says, and the one word each is kept as. Anything else that
#: is one short word ("glasses", "pages") is kept as said.
_UNITS = {
    "$": "$", "dollar": "$", "dollars": "$", "buck": "$", "bucks": "$", "usd": "$",
    "hour": "hours", "hours": "hours", "hr": "hours", "hrs": "hours", "h": "hours",
    "minute": "minutes", "minutes": "minutes", "min": "minutes", "mins": "minutes",
    "mile": "miles", "miles": "miles", "mi": "miles",
    "km": "km", "kilometer": "km", "kilometers": "km", "kilometre": "km", "kilometres": "km",
    "pound": "lb", "pounds": "lb", "lb": "lb", "lbs": "lb",
    "kg": "kg", "kilo": "kg", "kilos": "kg",
    "gallon": "gallons", "gallons": "gallons", "liter": "liters", "liters": "liters",
    "litre": "liters", "litres": "liters",
}
#: Words that end a "keep track of my ..." which is about a delivery, a device
#: or a person, never a tracker of numbers.
_NOT_A_TRACKER = {"package", "packages", "parcel", "parcels", "order", "orders",
                  "delivery", "deliveries", "flight", "flights", "phone", "keys",
                  "kids", "location", "time", "tasks", "to-dos", "todos", "list",
                  "lists", "reminders", "appointments", "calendar", "emails", "mail"}

#: Names that already have their own log: "log my mood as 4" is the mood
#: log's, and the to-do and shopping lists are lists.
_RESERVED = {"mood", "moods", "habit", "habits", "workout", "workouts", "to-do", "todo",
             "to do", "shopping", "list", "lists", "note", "notes", "chat", "chats"}

WORDS = {
    "full": f"You have {MAX_TRACKERS} trackers, the most Atlas keeps. Remove one in the apps first.",
    "full_entries": "The trackers are full. Remove some old entries first.",
    "too_big": "That number is too big to log.",
    "note_long": f"A note is at most {MAX_NOTE} characters.",
}


def _audit(event: str, detail: dict) -> None:
    """Ids and counts only - never a name, a number or a note."""
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


# --------------------------------------------------------------------------
#   Names, units, amounts
# --------------------------------------------------------------------------

def tracker_key(name) -> Optional[str]:
    """One to three plain words, lower case, without "my", "the" or a trailing
    "tracker"/"log" - or None when it is not a name."""
    t = " ".join(str(name or "").lower().replace("’", "'").split())
    t = re.sub(r"^(?:my|the|a|an|our)\s+", "", t)
    t = re.sub(r"\s+(?:tracker|log|entries)$", "", t).strip(" .,!?")
    if not t or len(t) > MAX_NAME or not re.fullmatch(r"[a-z0-9][a-z0-9' -]*", t):
        return None
    if len(t.split()) > 3:
        return None
    return t


def unit_of(word) -> str:
    w = str(word or "").strip().lower()
    if w in _UNITS:
        return _UNITS[w]
    return w if re.fullmatch(r"[a-z]{1,12}", w) else ""


def clean_note(note) -> str:
    t = " ".join(str(note or "").split()).strip(" .")
    if len(t) > MAX_NOTE:
        raise ValueError(WORDS["note_long"])
    return t


def amount_said(value: float, unit: str) -> str:
    """$40, $40.50, 7 hours, 1 hour, 3 glasses."""
    v = float(value)
    whole = abs(v - round(v)) < 1e-9
    if unit == "$":
        return f"${v:,.0f}" if whole else f"${v:,.2f}"
    num = f"{v:,.0f}" if whole else f"{v:,.2f}".rstrip("0").rstrip(".")
    if not unit:
        return num
    if whole and abs(v) == 1 and unit.endswith("s") and unit not in ("lbs",):
        return f"{num} {unit[:-1]}"
    return f"{num} {unit}"


def _to(value: float, unit: str, want: str) -> Optional[float]:
    """The value in the tracker's unit; hours and minutes convert, nothing else."""
    if unit == want or not unit or not want:
        return value
    if unit == "minutes" and want == "hours":
        return value / 60.0
    if unit == "hours" and want == "minutes":
        return value * 60.0
    return None


def _title(key: str) -> str:
    return re.sub(r"\bi\b", "I", key)


# --------------------------------------------------------------------------
#   Days and periods
# --------------------------------------------------------------------------

def _day(now: float) -> _dt.date:
    lt = time.localtime(now)
    return _dt.date(lt.tm_year, lt.tm_mon, lt.tm_mday)


def period(word: str, now: float):
    """(first day, last day, words) for "today", "this week", "this month",
    "this year", "last month", "last week" or "" (this month)."""
    d = _day(now)
    w = (word or "").strip()
    if w == "today":
        return d, d, "today"
    if w == "yesterday":
        y = d - _dt.timedelta(days=1)
        return y, y, "yesterday"
    if w == "this week":
        start = d - _dt.timedelta(days=d.weekday())
        return start, d, "this week"
    if w == "last week":
        end = d - _dt.timedelta(days=d.weekday() + 1)
        return end - _dt.timedelta(days=6), end, "last week"
    if w == "this year":
        return _dt.date(d.year, 1, 1), d, "this year"
    if w == "last month":
        end = d.replace(day=1) - _dt.timedelta(days=1)
        return end.replace(day=1), end, "last month"
    return d.replace(day=1), d, "this month"


# --------------------------------------------------------------------------
#   The store (schedule.db, through the scheduler's own connection)
# --------------------------------------------------------------------------

def ensure(c) -> None:
    c.executescript(_SCHEMA)


def _tracker(c, key: str):
    return c.execute("SELECT * FROM trackers WHERE key = ?", (key,)).fetchone()


def all_trackers(db: Callable) -> list:
    """Every tracker with its unit and entry count, by name."""
    with db() as c:
        ensure(c)
        rows = c.execute(
            "SELECT t.key, t.unit, COUNT(e.id) AS n FROM trackers t "
            "LEFT JOIN tracker_entries e ON e.tracker = t.key "
            "GROUP BY t.key ORDER BY t.key").fetchall()
    return [{"key": r["key"], "title": _title(r["key"]), "unit": r["unit"],
             "entries": int(r["n"])} for r in rows]


def create(db: Callable, key: str, unit: str = "", now: Optional[float] = None) -> dict:
    now = time.time() if now is None else float(now)
    with db() as c:
        ensure(c)
        row = _tracker(c, key)
        if row is not None:
            if unit and not row["unit"]:
                c.execute("UPDATE trackers SET unit = ?, changed = ? WHERE key = ?",
                          (unit, now, key))
            return {"ok": True, "already": True, "key": key}
        n = c.execute("SELECT COUNT(*) FROM trackers").fetchone()[0]
        if n >= MAX_TRACKERS:
            raise ValueError(WORDS["full"])
        c.execute("INSERT INTO trackers (key, unit, created, changed) VALUES (?,?,?,?)",
                  (key, unit, now, now))
    _audit("tracker.create", {"count": int(n) + 1})
    return {"ok": True, "already": False, "key": key}


def log(db: Callable, key: str, value, unit: str = "", note: str = "",
        now: Optional[float] = None, day: Optional[str] = None) -> dict:
    """ONE entry. The tracker is made on first use; its unit is the first one
    said, and a later entry in another unit is refused unless it converts."""
    now = time.time() if now is None else float(now)
    v = float(value)
    if v != v or abs(v) > MAX_AMOUNT:
        raise ValueError(WORDS["too_big"])
    note = clean_note(note)
    made = create(db, key, unit, now=now)
    with db() as c:
        row = _tracker(c, key)
        have = str(row["unit"] or "")
        kept = _to(v, unit, have)
        if kept is None:
            raise ValueError(f"Your {_title(key)} tracker counts {have}, not {unit}.")
        total = c.execute("SELECT COUNT(*) FROM tracker_entries").fetchone()[0]
        if total >= MAX_ENTRIES:
            raise ValueError(WORDS["full_entries"])
        when = day or _day(now).isoformat()
        cur = c.execute("INSERT INTO tracker_entries (tracker, value, unit, day, at, note) "
                        "VALUES (?,?,?,?,?,?)", (key, kept, have or unit, when, now, note))
        eid = int(cur.lastrowid)
        c.execute("UPDATE trackers SET changed = ? WHERE key = ?", (now, key))
    _audit("tracker.log", {"entry": eid})
    return {"ok": True, "id": eid, "value": kept, "unit": have or unit,
            "new_tracker": not made["already"]}


def entries(db: Callable, key: str, first=None, last=None, limit: int = 0) -> list:
    q = "SELECT * FROM tracker_entries WHERE tracker = ?"
    args = [key]
    if first is not None:
        q += " AND day >= ?"
        args.append(first.isoformat())
    if last is not None:
        q += " AND day <= ?"
        args.append(last.isoformat())
    q += " ORDER BY day DESC, at DESC, id DESC"
    if limit:
        q += f" LIMIT {int(limit)}"
    with db() as c:
        ensure(c)
        rows = c.execute(q, args).fetchall()
    return [{"id": int(r["id"]), "value": float(r["value"]), "unit": r["unit"],
             "day": r["day"], "note": r["note"]} for r in rows]


def remove_last(db: Callable, key: str) -> Optional[dict]:
    got = entries(db, key, limit=1)
    if not got:
        return None
    with db() as c:
        c.execute("DELETE FROM tracker_entries WHERE id = ?", (got[0]["id"],))
    _audit("tracker.remove_entry", {"entry": got[0]["id"]})
    return got[0]


def rename(db: Callable, key: str, new: str, now: Optional[float] = None) -> None:
    now = time.time() if now is None else float(now)
    with db() as c:
        ensure(c)
        if _tracker(c, new) is not None:
            raise ValueError(f"You already have a {_title(new)} tracker.")
        c.execute("UPDATE trackers SET key = ?, changed = ? WHERE key = ?", (new, now, key))
        c.execute("UPDATE tracker_entries SET tracker = ? WHERE tracker = ?", (new, key))
    _audit("tracker.rename", {})


def delete_empty(db: Callable, key: str) -> bool:
    """Delete a tracker that holds NO entries. One with entries is left alone."""
    with db() as c:
        ensure(c)
        n = c.execute("SELECT COUNT(*) FROM tracker_entries WHERE tracker = ?",
                      (key,)).fetchone()[0]
        if n:
            return False
        c.execute("DELETE FROM trackers WHERE key = ?", (key,))
    _audit("tracker.delete", {})
    return True


def remove_entry(db: Callable, entry_id) -> Optional[dict]:
    """Remove ONE entry, chosen by its id (the apps' Remove button)."""
    try:
        eid = int(entry_id)
    except (TypeError, ValueError):
        return None
    with db() as c:
        ensure(c)
        row = c.execute("SELECT * FROM tracker_entries WHERE id = ?", (eid,)).fetchone()
        if row is None:
            return None
        c.execute("DELETE FROM tracker_entries WHERE id = ?", (eid,))
    _audit("tracker.remove_entry", {"entry": eid})
    return {"id": eid, "tracker": row["tracker"]}


def delete(db: Callable, key: str) -> int:
    """Delete a tracker AND its entries. Only the apps reach this, after their
    own "are you sure?"; chat never does. Returns how many entries went."""
    with db() as c:
        ensure(c)
        if _tracker(c, key) is None:
            return -1
        n = c.execute("DELETE FROM tracker_entries WHERE tracker = ?", (key,)).rowcount
        c.execute("DELETE FROM trackers WHERE key = ?", (key,))
    _audit("tracker.delete", {"entries": int(n or 0)})
    return int(n or 0)


# --------------------------------------------------------------------------
#   Chat
# --------------------------------------------------------------------------# --------------------------------------------------------------------------
#   Chat
# --------------------------------------------------------------------------
# Every sentence must be WHOLLY a tracker command, or it is not one: anything
# else falls through to the rest of the fast path and then the model.

_NUM = r"(?P<num>\d{1,9}(?:,\d{3})*(?:\.\d+)?)"
_AMT = (r"(?:\$\s*" + _NUM.replace("num", "n1") + r"|" + _NUM.replace("num", "n2")
        + r"\s*(?P<unit>\$|[a-z]{1,12})?)")
_NAME = r"(?P<name>[a-z0-9][a-z0-9' -]{0,40}?)"
_NOTE = (r"(?:\s*[,;:-]?\s*(?:because|'cause|cause|cos|with\s+(?:the|a)\s+note"
         r"|note\s*[:-])\s*(?P<note>.+))?")
_PERIOD = (r"(?:\s+(?:for\s+|in\s+|so\s+far\s+)?(?P<period>today|yesterday|this\s+week|"
           r"last\s+week|this\s+month|last\s+month|this\s+year)(?:\s+so\s+far)?)?")
_OWN = r"(?:my\s+|the\s+|our\s+)?"
_SUFFIX = r"(?:\s+(?:tracker|log))?"

_P_LOG = re.compile(
    r"(?:log|record|track|note\s+down|put\s+down|enter)\s+" + _AMT
    + r"\s+(?:of|for|on|in|to)\s+" + _OWN + _NAME + _SUFFIX + _NOTE)
_P_ADD = re.compile(
    r"add\s+" + _AMT + r"\s+(?:to|for|on)\s+" + _OWN + _NAME + r"\s+(?:tracker|log)" + _NOTE)
_P_MY = re.compile(
    r"(?:log|record|enter)\s+(?:my\s+|today's\s+)" + _NAME + _SUFFIX
    + r"\s+(?:as|at|is|of|:)?\s*" + _AMT + _NOTE)
_P_SPENT = re.compile(
    r"(?:i\s+)?(?:spent|paid)\s+" + _AMT + r"\s+(?:on|for)\s+" + _OWN + _NAME + _NOTE)
_P_SLEPT = re.compile(
    r"i\s+slept\s+(?:for\s+)?" + _AMT + r"(?:\s+(?:last\s+night|today))?" + _NOTE)

_P_CREATE = re.compile(
    r"(?:keep\s+track\s+of|track|start\s+tracking|start\s+keeping\s+track\s+of)\s+"
    r"(?:how\s+much\s+(?:i\s+)?(?P<spend>spend|spent|pay)\s+(?:on|for)\s+" + _OWN
    + r"(?P<name1>[a-z0-9][a-z0-9' -]{0,40}?)|my\s+(?P<name2>[a-z0-9][a-z0-9' -]{0,40}?))"
    r"(?:\s+(?:each|every)\s+(?:day|night|week|month|morning|evening))?"
    r"|(?:start|make|create|set\s+up)\s+(?:a|an|my)\s+(?P<name3>[a-z0-9][a-z0-9' -]{0,40}?)"
    r"\s+tracker"
    r"|(?:create|make|start|set\s+up)\s+a\s+tracker\s+for\s+" + _OWN
    + r"(?P<name4>[a-z0-9][a-z0-9' -]{0,40}?)"
    r"|(?:log|track)\s+my\s+(?P<name5>[a-z0-9][a-z0-9' -]{0,40}?)\s+"
    r"(?:each|every)\s+(?:day|night|week|month|morning|evening)")
_P_LIST = re.compile(
    r"(?:what|which)\s+trackers\s+(?:do\s+i\s+have|are\s+there)|"
    r"(?:show|list)\s+(?:me\s+)?(?:all\s+)?(?:of\s+)?my\s+trackers|my\s+trackers")


def _n(g: str) -> str:
    """A tracker name, captured under its own group name (Python allows a
    group name once per pattern, even across alternatives)."""
    return _NAME.replace("?P<name>", f"?P<{g}>")


def _p(g: str) -> str:
    return _PERIOD.replace("?P<period>", f"?P<{g}>")


_P_SHOW = re.compile(
    r"(?:show|open|read)\s+(?:me\s+)?" + _OWN + _n("name") + r"\s+(?:tracker|log|entries)"
    + _p("period") + r"|what'?s\s+(?:on|in)\s+" + _OWN + _n("name_b") + r"\s+(?:tracker|log)"
    + _p("period_b"))
_P_TOTAL = re.compile(
    r"how\s+much\s+(?:did|have|do)\s+i\s+(?:spend|spent|pay|paid)\s+(?:on|for)\s+" + _OWN
    + _n("name") + _p("period")
    + r"|how\s+(?:much|long)\s+(?:did|have|do)\s+i\s+(?P<sleep>sleep|slept)" + _p("period_b")
    + r"|how\s+(?:much|many)\s+" + _n("name_b")
    + r"\s+(?:did|have)\s+i\s+(?:log|logged|had|have\s+had)" + _p("period_c"))
_P_UNDO = re.compile(
    r"(?:remove|delete|undo|take\s+back|cancel)\s+(?:the|my)\s+last\s+" + _n("name")
    + r"\s+(?:entry|log|one)|(?:remove|delete|undo)\s+(?:the|my)\s+last\s+entry\s+"
    r"(?:on|from|in)\s+" + _OWN + _n("name_b") + _SUFFIX)
_P_RENAME = re.compile(
    r"rename\s+" + _OWN + _n("name") + r"\s+tracker\s+to\s+(?P<new>[a-z0-9][a-z0-9' -]{0,40}?)"
    + r"(?:\s+tracker)?")
_P_DELETE = re.compile(
    r"(?:delete|remove|clear|stop)\s+" + _OWN + _n("name") + r"\s+tracker"
    + r"|stop\s+(?:keeping\s+track\s+of|tracking)\s+" + _OWN + _n("name_b"))


def _amount(m) -> tuple:
    raw = m.group("n1") or m.group("n2")
    unit = "$" if m.group("n1") else unit_of(m.groupdict().get("unit") or "")
    return float(raw.replace(",", "")), unit


def _period_of(m) -> str:
    d = m.groupdict()
    return next((d[k] for k in ("period", "period_b", "period_c") if d.get(k)), "")


def _name(m, *groups) -> Optional[str]:
    for g in groups:
        v = m.groupdict().get(g)
        if v:
            return tracker_key(v)
    return None


def parse_phrase(s: str, known=None):
    """(kind, fields) when the whole sentence is a tracker command, else None.

    `known` is the set of tracker names that exist; reads, "I spent X on Y" and
    a log with no unit only match a name in it, so "how much did I spend on
    food last month" still reaches the bank-export answer when there is no
    "food" tracker. With `known=None` (the chat matcher, which has no store in
    hand) those matches are kept and marked `"check": True`, and the runner
    asks the store before it does anything (`still_known`)."""
    s = " ".join(str(s or "").lower().replace("\u2019", "'").split()).rstrip(".!?")
    if not s or len(s) > 400:
        return None
    asked = []

    class _Known:
        def __contains__(self, name):
            if known is None:
                asked.append(name)
                return True
            return name in known

    got = _parse_with(s, _Known())
    if got is None:
        return None
    if got[1].get("name") in _RESERVED or got[1].get("new") in _RESERVED:
        return None
    if asked:
        got[1]["check"] = True
        if re.search(r"\btracker\b", s):
            got[1]["said_tracker"] = True
    return got


def still_known(fields: dict, known) -> bool:
    """False when a match that needed an existing tracker has none."""
    return not fields.get("check") or fields.get("name") in set(known)


def _parse_with(s: str, known):
    for pat, verb in ((_P_LOG, "log"), (_P_ADD, "log"), (_P_SPENT, "log"),
                      (_P_MY, "log"), (_P_SLEPT, "log")):
        m = pat.fullmatch(s)
        if not m:
            continue
        value, unit = _amount(m)
        if pat is _P_SLEPT:
            if unit not in ("", "hours", "minutes"):
                return None
            name, unit = "sleep", unit or "hours"
        else:
            name = _name(m, "name")
        if not name:
            return None
        if pat is _P_SPENT:
            # "I spent 40 dollars on gas" is a log only for a tracker that
            # exists: it reads like a remark otherwise, and "how much did I
            # spend" questions belong to the bank-export answer.
            if unit not in ("", "$") or name not in known:
                return None
            unit = "$"
        if not unit and pat is not _P_MY and name not in known:
            # "log 3 of the reports" is not a number to keep.
            return None
        return "log", {"name": name, "value": value, "unit": unit,
                       "note": m.groupdict().get("note") or ""}
    if _P_LIST.fullmatch(s):
        return "list", {}
    m = _P_CREATE.fullmatch(s)
    if m:
        name = _name(m, "name1", "name2", "name3", "name4", "name5")
        if not name or name.split()[-1] in _NOT_A_TRACKER:
            return None
        return "create", {"name": name, "unit": "$" if m.group("spend") else ""}
    m = _P_TOTAL.fullmatch(s)
    if m:
        name = "sleep" if m.group("sleep") else _name(m, "name", "name_b")
        if name in known:
            return "show", {"name": name, "period": _period_of(m),
                            "total": True}
        return None
    m = _P_SHOW.fullmatch(s)
    if m:
        name = _name(m, "name", "name_b")
        if name in known:
            return "show", {"name": name, "period": _period_of(m)}
        return None
    m = _P_UNDO.fullmatch(s)
    if m:
        name = _name(m, "name", "name_b")
        return ("undo", {"name": name}) if name in known else None
    m = _P_RENAME.fullmatch(s)
    if m:
        name, new = _name(m, "name"), tracker_key(m.group("new"))
        return ("rename", {"name": name, "new": new}) if name in known and new else None
    m = _P_DELETE.fullmatch(s)
    if m:
        name = _name(m, "name", "name_b")
        return ("delete", {"name": name}) if name in known else None
    return None


def _total(rows: list, unit: str) -> str:
    return amount_said(sum(r["value"] for r in rows), unit)


def run_phrase(db: Callable, kind: str, f: dict, now: Optional[float] = None) -> str:
    """Do what the sentence says and answer in plain words: the numbers as
    said, and a total when one was asked for - never a comment on them."""
    now = time.time() if now is None else float(now)
    try:
        if kind == "list":
            got = all_trackers(db)
            if not got:
                return ('You have no trackers yet. Say "keep track of how much I spend on '
                        'gas" or "log 7 hours of sleep" to start one.')
            parts = [f'{t["title"]} ({t["entries"]} entr{"y" if t["entries"] == 1 else "ies"})'
                     for t in got]
            return "Your trackers: " + ", ".join(parts) + "."
        name = f.get("name") or ""
        title = _title(name)
        if kind == "create":
            out = create(db, name, f.get("unit") or ("hours" if name == "sleep" else ""),
                         now=now)
            if out["already"]:
                return f"You already have a {title} tracker."
            if f.get("unit") == "$":
                eg = f'Say "log 40 dollars of {title}" to add an entry.'
            elif name == "sleep":
                eg = 'Say "I slept 7 hours" to add an entry.'
            else:
                eg = f'Say "log my {title} as" and a number to add an entry.'
            return f"Started your {title} tracker. {eg}"
        if kind == "log":
            out = log(db, name, f["value"], f.get("unit") or "", f.get("note") or "", now=now)
            said = amount_said(out["value"], out["unit"])
            first, last, words = period("", now)
            month = entries(db, name, first, last)
            line = f"Logged {said} on your {title} tracker"
            if f.get("note"):
                line += ", with your note"
            line += "."
            if out["new_tracker"]:
                line += " That started the tracker."
            elif len(month) > 1:
                line += f" {words.capitalize()}: {_total(month, out['unit'])} over {len(month)} entries."
            return line
        if kind == "show":
            t = next((x for x in all_trackers(db) if x["key"] == name), None)
            if t is None:
                return f"You have no {title} tracker."
            first, last, words = period(f.get("period") or "", now)
            rows = entries(db, name, first, last)
            if f.get("total"):
                if not rows:
                    return f"Nothing is logged on your {title} tracker {words}."
                return (f"You logged {_total(rows, t['unit'])} on your {title} tracker {words}, "
                        f"over {len(rows)} entr{'y' if len(rows) == 1 else 'ies'}.")
            recent = entries(db, name, limit=SHOW_ENTRIES)
            if not recent:
                return f"Your {title} tracker has no entries yet."
            lines = []
            for r in recent:
                line = f'{r["day"]}: {amount_said(r["value"], r["unit"])}'
                if r["note"]:
                    line += f' - {r["note"]}'
                lines.append(line)
            head = f"Your {title} tracker, newest first:\n" + "\n".join(lines)
            if rows:
                head += f"\n{words.capitalize()}: {_total(rows, t['unit'])} over {len(rows)} entries."
            return head
        if kind == "undo":
            gone = remove_last(db, name)
            if gone is None:
                return f"Your {title} tracker has no entries to remove."
            return (f'Removed the last {title} entry ({amount_said(gone["value"], gone["unit"])} '
                    f'on {gone["day"]}).')
        if kind == "rename":
            rename(db, name, f["new"], now=now)
            return f"Renamed your {title} tracker to {_title(f['new'])}."
        if kind == "delete":
            if delete_empty(db, name):
                return f"Deleted your {title} tracker. It had no entries."
            return (f"Your {title} tracker still has entries, so I left it. You can remove "
                    f'entries one at a time with "remove the last {title} entry".')
    except ValueError as exc:
        return str(exc)
    return "I did not understand that tracker step."


# --------------------------------------------------------------------------
#   The routes both apps call
# --------------------------------------------------------------------------

PATH = "/api/trackers"
SHOW_IN_APPS = 5           # the newest entries each tracker shows in the apps


def _db() -> Callable:
    import jarvis_schedule
    return jarvis_schedule.get()._db


def view(db: Callable, now: Optional[float] = None) -> dict:
    """Every tracker for the apps: its unit, its newest entries, and this
    month's plain total - a sum, never a comment."""
    now = time.time() if now is None else float(now)
    first, last, _words = period("", now)
    out = []
    for t in all_trackers(db):
        month = entries(db, t["key"], first, last)
        recent = [dict(e, said=amount_said(e["value"], e["unit"]))
                  for e in entries(db, t["key"], limit=SHOW_IN_APPS)]
        out.append(dict(t, recent=recent,
                        month_total=sum(r["value"] for r in month),
                        month_count=len(month),
                        month_said=amount_said(sum(r["value"] for r in month), t["unit"])))
    return {"ok": True, "trackers": out,
            "limits": {"trackers": MAX_TRACKERS, "name": MAX_NAME, "note": MAX_NOTE}}


def _name_of(body: dict, field: str = "name") -> str:
    key = tracker_key(body.get(field))
    if not key:
        raise ValueError("Give the tracker a short name, like gas or sleep.")
    return key


def act(db: Callable, body, now: Optional[float] = None) -> tuple:
    """ONE change from an app. (status, answer)."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "need a JSON object"}
    do = body.get("do")
    try:
        if do == "create":
            key = _name_of(body)
            out = create(db, key, unit_of(body.get("unit") or ""), now=now)
            said = (f"You already have a {_title(key)} tracker." if out["already"]
                    else f"Started your {_title(key)} tracker.")
        elif do == "log":
            key = _name_of(body)
            value = body.get("value")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("Type the number to log.")
            out = log(db, key, value, unit_of(body.get("unit") or ""),
                      body.get("note") or "", now=now)
            said = f"Logged {amount_said(out['value'], out['unit'])} on your {_title(key)} tracker."
        elif do == "remove":
            gone = remove_entry(db, body.get("id"))
            if gone is None:
                return 404, {"ok": False, "error": "That entry is not there any more."}
            said = "Removed that entry."
        elif do == "rename":
            key, new = _name_of(body), _name_of(body, "to")
            if not any(t["key"] == key for t in all_trackers(db)):
                return 404, {"ok": False, "error": f"You have no {_title(key)} tracker."}
            if new != key:
                rename(db, key, new, now=now)
            said = f"Renamed your {_title(key)} tracker to {_title(new)}."
        elif do == "delete":
            key = _name_of(body)
            n = delete(db, key)
            if n < 0:
                return 404, {"ok": False, "error": f"You have no {_title(key)} tracker."}
            said = f"Deleted your {_title(key)} tracker and its {n} entr{'y' if n == 1 else 'ies'}."
        else:
            return 400, {"ok": False, "error": "That is not something a tracker can do."}
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}
    return 200, dict(view(db, now=now), said=said)


def handle_get(route: str, query: str = "") -> tuple:
    if route != PATH:
        return 404, {"ok": False, "error": "That address is not a tracker on this PC."}
    return 200, view(_db())


def handle_post(route: str, body) -> tuple:
    if route != PATH:
        return 404, {"ok": False, "error": "That address is not a tracker on this PC."}
    return act(_db(), body)


_ARMED = False


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET`/`do_POST` so /api/trackers is answered here,
    after the server's own origin and token checks - the same shape as
    jarvis_mood.install(). Every other request goes straight to the original."""
    global _ARMED
    import json
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_trackers", False):
        _ARMED = True
        return "  trackers   Trackers (already on)"

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def _parts(self):
        from urllib.parse import urlsplit
        p = urlsplit(str(getattr(self, "path", "") or ""))
        return p.path.rstrip("/"), p.query

    def do_GET(self):
        route, query = _parts(self)
        if route != PATH:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get(route, query)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route, _query = _parts(self)
        if route != PATH:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:
            body = None
        try:
            code, out = handle_post(route, body)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_trackers = True
    do_POST._jarvis_trackers = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    _ARMED = True
    return "  trackers   Trackers (GET/POST /api/trackers)"
