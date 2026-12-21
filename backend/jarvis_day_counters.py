"""Day counters (2026-12-12): "days since" and "days until", several at once.

The owner asked: "can atlas keep track of days with a day counter?" Nothing in
Atlas did - habits deliberately keep no streak, and the only countdown was a
focus timer's minutes - so this is a small store of named counters:

  since   "No soda: 12 days" - counts up from a start day; Reset starts it again
          (today, or a day he names), and the run that ended is kept as a number.
  until   "Trip to Japan: 30 days to go" - counts down to a day; once the day has
          passed it says how long ago, and it is never removed by itself.

WHAT IT IS NOT
==============
No score, no "best streak" ranking and no judging word: a counter says a number
of days and nothing about whether that is good. Counters are personal logging,
like habits, and are never learned from. No approval card: a counter changes
nothing Atlas can do. Nothing leaves this PC.

THE DAY
=======
The PC's own local date decides "today" for every counter, so a phone in another
time zone can never move a count. A counter on its start day is 0 days.

MILESTONE NOTES
===============
Optional per counter, on by default when he makes one. A count-up counter notes
7, 30, 100, 200 and 365 days and every whole year after; a countdown notes 30, 7
and 1 day to go and the day itself. At most one note per counter per day, sent
once the day is past 10:00 and outside the PC's quiet hours, as a `counters`
event the phone shows quietly. A day already passed is never noted late.

ROUTES (installed by the ready plug-in `day-counters`; no patch)
======
  GET  /api/counters                        every counter with its count today
  POST /api/counters        {name, mode, date?, milestones?}   a new counter
  POST /api/counters/edit   {id, name?, date?, milestones?}
  POST /api/counters/reset  {id, date?}     a count-up counter starts again
  POST /api/counters/remove {id}
"""
from __future__ import annotations

import datetime
import json
import os
import re
import threading
import time as _time
from pathlib import Path
from typing import Optional

try:
    import jarvis_framework as fw                     # the owner's config folder
except Exception:                                    # pragma: no cover - tests
    fw = None
try:
    import jarvis_notify_prefs as NP                 # the PC's quiet hours
except Exception:                                    # pragma: no cover - tests
    NP = None

FILE_NAME = "day_counters.json"
EVENT = "counters"
MODES = ("since", "until")
MAX_COUNTERS = 50
MAX_NAME = 80
MAX_RUNS = 20                       # past runs kept per count-up counter
SINCE_MARKS = (7, 30, 100, 200, 365)
UNTIL_MARKS = (30, 7, 1, 0)
NOTE_FROM_MINUTE = 10 * 60          # milestone notes wait until 10:00
TICK = 300

TOO_MANY = f"You have {MAX_COUNTERS} day counters, which is the most Atlas keeps. Remove one first."
NO_SUCH = "There is no day counter by that name."
BROKEN_FILE = ("Your day counters file on the PC could not be read, so nothing was "
               "changed. Fix or move day_counters.json in Atlas's settings folder.")

_LOCK = threading.RLock()
_broken = False


def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def store_path() -> Path:
    env = os.environ.get("JARVIS_DAY_COUNTERS")
    return Path(env) if env else _config_dir() / FILE_NAME


def _today() -> datetime.date:
    return datetime.date.today()


def _blank() -> dict:
    return {"version": 1, "counters": [], "next_id": 1}


def _clean(c) -> Optional[dict]:
    if not isinstance(c, dict):
        return None
    try:
        cid = str(c["id"])
        name = str(c["name"]).strip()
        mode = str(c["mode"])
        datetime.date.fromisoformat(str(c["date"]))
    except Exception:
        return None
    if not re.fullmatch(r"d[0-9]{1,9}", cid) or not name or mode not in MODES:
        return None
    runs = [int(x) for x in (c.get("runs") or []) if isinstance(x, int) and not isinstance(x, bool) and x >= 0]
    noted = c.get("noted") if isinstance(c.get("noted"), dict) else {}
    return {"id": cid, "name": name[:MAX_NAME], "mode": mode, "date": str(c["date"]),
            "milestones": c.get("milestones") is not False, "runs": runs[-MAX_RUNS:],
            "created": str(c.get("created") or ""),
            "noted": {"day": str(noted.get("day") or ""),
                      "marks": [int(x) for x in (noted.get("marks") or []) if isinstance(x, int)]}}


def _read() -> dict:
    """The file, or a blank one. A file that cannot be read is never replaced on
    the next write (`_write` refuses while `_broken` is set)."""
    global _broken
    p = store_path()
    if not p.exists():
        _broken = False
        return _blank()
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("not an object")
    except Exception:
        _broken = True
        return _blank()
    _broken = False
    out = _blank()
    out["counters"] = [c for c in (_clean(x) for x in (raw.get("counters") or [])) if c]
    nid = raw.get("next_id")
    out["next_id"] = nid if isinstance(nid, int) and not isinstance(nid, bool) and nid > 0 else len(out["counters"]) + 1
    return out


def _write(state: dict) -> None:
    if _broken:
        raise ValueError(BROKEN_FILE)
    p = store_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


# --------------------------------------------------------------------------
#   Counting and the words for it
# --------------------------------------------------------------------------

def _plural(n: int, word: str = "day") -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def days_of(c: dict, today: Optional[datetime.date] = None) -> int:
    """Signed days: for `since`, today minus the start (negative before it starts);
    for `until`, the day minus today (negative once it has passed)."""
    today = today or _today()
    day = datetime.date.fromisoformat(c["date"])
    return (today - day).days if c["mode"] == "since" else (day - today).days


def said_of(c: dict, today: Optional[datetime.date] = None) -> str:
    n = days_of(c, today)
    name = c["name"]
    if c["mode"] == "since":
        if n < 0:
            return f"{name}: starts in {_plural(-n)}."
        return f"{name}: {_plural(n)}."
    if n > 0:
        return f"{name}: {_plural(n)} to go."
    if n == 0:
        return f"{name}: today."
    return f"{name}: {_plural(-n)} ago."


def view_of(c: dict, today: Optional[datetime.date] = None) -> dict:
    return {"id": c["id"], "name": c["name"], "mode": c["mode"], "date": c["date"],
            "days": days_of(c, today), "said": said_of(c, today),
            "milestones": c["milestones"], "runs": list(c["runs"])}


def status(today: Optional[datetime.date] = None) -> dict:
    with _LOCK:
        state = _read()
    today = today or _today()
    return {"ok": True, "today": today.isoformat(),
            "counters": [view_of(c, today) for c in state["counters"]],
            "file_unreadable": bool(_broken),
            "limits": {"counters": MAX_COUNTERS, "name": MAX_NAME}}


# --------------------------------------------------------------------------
#   Changes
# --------------------------------------------------------------------------

def _check_name(name) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Give the counter a name, like \"no soda\" or \"trip to Japan\".")
    return re.sub(r"\s+", " ", name.strip())[:MAX_NAME]


def _check_date(date, mode: str, today: datetime.date) -> str:
    if date in (None, ""):
        if mode == "until":
            raise ValueError("A countdown needs the day it counts down to.")
        return today.isoformat()
    try:
        return datetime.date.fromisoformat(str(date)).isoformat()
    except ValueError:
        raise ValueError("Write the day as YYYY-MM-DD, like 2027-03-05.") from None


def _find(state: dict, key: str) -> Optional[dict]:
    """By id, else by name (case and spacing ignored), else by a unique name start."""
    key = str(key or "").strip()
    if not key:
        return None
    for c in state["counters"]:
        if c["id"] == key:
            return c
    low = re.sub(r"\s+", " ", key.lower())
    for c in state["counters"]:
        if c["name"].lower() == low:
            return c
    hits = [c for c in state["counters"] if low in c["name"].lower()]
    return hits[0] if len(hits) == 1 else None


def has(key) -> bool:
    """Whether a counter answers to `key`. The chat matcher asks before it takes
    "how many days until christmas": with no such counter the question is an
    ordinary one and is left to the rest of Atlas."""
    with _LOCK:
        return _find(_read(), key) is not None


def create(name, mode: str = "since", date=None, milestones: bool = True,
           today: Optional[datetime.date] = None) -> dict:
    today = today or _today()
    if mode not in MODES:
        raise ValueError("A counter counts days since something or days until something.")
    name = _check_name(name)
    day = _check_date(date, mode, today)
    with _LOCK:
        state = _read()
        if any(c["name"].lower() == name.lower() for c in state["counters"]):
            raise ValueError(f"You already have a counter called \"{name}\".")
        if len(state["counters"]) >= MAX_COUNTERS:
            raise ValueError(TOO_MANY)
        c = {"id": f"d{state['next_id']}", "name": name, "mode": mode, "date": day,
             "milestones": milestones is not False, "runs": [], "created": today.isoformat(),
             "noted": {"day": "", "marks": []}}
        state["next_id"] += 1
        state["counters"].append(c)
        _write(state)
    _audit("counters.created", {"mode": mode})
    v = view_of(c, today)
    lead = "Started" if mode == "since" else "Counting down"
    return dict(v, ok=True, said=f"{lead}. {v['said']}")


def edit(key, *, name=None, date=None, milestones=None, today: Optional[datetime.date] = None) -> dict:
    today = today or _today()
    with _LOCK:
        state = _read()
        c = _find(state, key)
        if c is None:
            raise ValueError(NO_SUCH)
        if name is not None:
            new = _check_name(name)
            if any(o is not c and o["name"].lower() == new.lower() for o in state["counters"]):
                raise ValueError(f"You already have a counter called \"{new}\".")
            c["name"] = new
        if date is not None:
            c["date"] = _check_date(date, c["mode"], today)
            c["noted"] = {"day": "", "marks": []}
        if milestones is not None:
            if not isinstance(milestones, bool):
                raise ValueError("\"milestones\" is true or false.")
            c["milestones"] = milestones
        _write(state)
    v = view_of(c, today)
    return dict(v, ok=True, said=f"Saved. {v['said']}")


def reset(key, date=None, today: Optional[datetime.date] = None) -> dict:
    """A count-up counter starts again. The run that ended is kept as a number."""
    today = today or _today()
    with _LOCK:
        state = _read()
        c = _find(state, key)
        if c is None:
            raise ValueError(NO_SUCH)
        if c["mode"] != "since":
            raise ValueError("Only a \"days since\" counter can be started again. Change a countdown's day instead.")
        ended = max(0, days_of(c, today))
        c["runs"] = (c["runs"] + [ended])[-MAX_RUNS:]
        c["date"] = _check_date(date, "since", today)
        c["noted"] = {"day": "", "marks": []}
        _write(state)
    _audit("counters.reset", {})
    v = view_of(c, today)
    return dict(v, ok=True, ended=ended,
                said=f"Started again. The last run was {_plural(ended)}. {v['said']}")


def remove(key) -> dict:
    with _LOCK:
        state = _read()
        c = _find(state, key)
        if c is None:
            raise ValueError(NO_SUCH)
        state["counters"] = [o for o in state["counters"] if o is not c]
        _write(state)
    _audit("counters.removed", {})
    return {"ok": True, "id": c["id"], "said": f"Removed the \"{c['name']}\" counter."}


# --------------------------------------------------------------------------
#   Milestone notes
# --------------------------------------------------------------------------

def milestone(c: dict, today: Optional[datetime.date] = None) -> Optional[int]:
    """The mark today is, or None."""
    n = days_of(c, today)
    if c["mode"] == "since":
        if n in SINCE_MARKS or (n > 365 and n % 365 == 0):
            return n
        return None
    return n if n in UNTIL_MARKS else None


def milestone_words(c: dict, mark: int) -> str:
    if c["mode"] == "since":
        if mark >= 365 and mark % 365 == 0:
            years = mark // 365
            return f"{c['name']}: {_plural(years, 'year')} today."
        return f"{c['name']}: {_plural(mark)} today."
    if mark == 0:
        return f"{c['name']}: it's today."
    return f"{c['name']}: {_plural(mark)} to go."


def _hhmm(s) -> int:
    h, m = str(s).split(":")
    return int(h) * 60 + int(m)


def _quiet() -> Optional[tuple]:
    if NP is None:
        return None
    try:
        prefs = NP.read()
        if not prefs.get("quiet_enabled"):
            return None
        return _hhmm(prefs.get("quiet_start")), _hhmm(prefs.get("quiet_end"))
    except Exception:
        return None


def _in_quiet(minute: int, quiet: Optional[tuple]) -> bool:
    if quiet is None:
        return False
    a, b = quiet
    if a == b:
        return False
    return a <= minute < b if a < b else (minute >= a or minute < b)


def _publish(data: dict) -> None:
    try:
        import jarvis_events
        jarvis_events.BUS.publish(EVENT, data)
    except Exception:
        pass


def tick(now: Optional[float] = None) -> int:
    """Send today's milestone notes that are due. Returns how many went out."""
    now = float(now if now is not None else _time.time())
    local = datetime.datetime.fromtimestamp(now)
    today = local.date()
    minute = local.hour * 60 + local.minute
    if minute < NOTE_FROM_MINUTE or _in_quiet(minute, _quiet()):
        return 0
    notes = []
    with _LOCK:
        state = _read()
        if _broken:
            return 0
        changed = False
        for c in state["counters"]:
            if not c["milestones"]:
                continue
            mark = milestone(c, today)
            if mark is None:
                continue
            if c["noted"]["day"] == today.isoformat() and mark in c["noted"]["marks"]:
                continue
            c["noted"] = {"day": today.isoformat(), "marks": [mark]}
            changed = True
            notes.append({"state": "milestone", "id": c["id"], "days": mark,
                          "text": milestone_words(c, mark), "at": now})
        if changed:
            _write(state)
    for n in notes:
        _publish(n)
    return len(notes)


_ticker = None


def start_ticker() -> bool:
    global _ticker
    if _ticker is not None and _ticker.is_alive():
        return False

    def loop():
        while True:
            try:
                tick()
            except Exception:
                pass
            _time.sleep(TICK)

    _ticker = threading.Thread(target=loop, name="atlas-day-counters", daemon=True)
    _ticker.start()
    return True


def _audit(event: str, detail: dict) -> None:
    """Never a counter's name."""
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


# --------------------------------------------------------------------------
#   Chat (and Atlas Live, which asks the same chat route)
# --------------------------------------------------------------------------

_MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], start=1)}
_MONTHS.update({m[:3]: i for m, i in list(_MONTHS.items())})
_MONTHS["sept"] = 9


def parse_day(s: str, today: Optional[datetime.date] = None,
              future: bool = False) -> Optional[datetime.date]:
    """A day in plain words: today, yesterday, tomorrow, 2027-03-05, march 5,
    5 march, march 5 2027, 3/5 (month/day), 3 days ago, in 3 weeks. A month and
    day with no year is this year's, or, with `future` (a countdown), the next
    one that has not passed; without it (a count-up start), the last one that
    has."""
    today = today or _today()
    s = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", (s or "").strip().lower().rstrip(".?!"))
    s = re.sub(r"^(on|from|since|until|till|to)\s+", "", s).replace(",", " ")
    s = re.sub(r"\s+", " ", s).strip()
    if s in ("today", "now"):
        return today
    if s == "yesterday":
        return today - datetime.timedelta(days=1)
    if s == "tomorrow":
        return today + datetime.timedelta(days=1)
    m = re.fullmatch(r"(\d+|a|an|one) (day|week|month|year)s? ago", s) or \
        re.fullmatch(r"in (\d+|a|an|one) (day|week|month|year)s?", s)
    if m:
        n = 1 if m.group(1) in ("a", "an", "one") else int(m.group(1))
        days = n * {"day": 1, "week": 7, "month": 30, "year": 365}[m.group(2)]
        return today - datetime.timedelta(days=days) if s.endswith("ago") else today + datetime.timedelta(days=days)
    try:
        return datetime.date.fromisoformat(s)
    except ValueError:
        pass
    year = None
    m = re.fullmatch(r"(.+?) (\d{4})", s)
    if m:
        s, year = m.group(1), int(m.group(2))
    m = re.fullmatch(r"([a-z]+) (\d{1,2})", s) or re.fullmatch(r"(\d{1,2}) ([a-z]+)", s)
    month = day = None
    if m:
        a, b = m.group(1), m.group(2)
        if a.isdigit():
            a, b = b, a
        month, day = _MONTHS.get(a), int(b)
    else:
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", s)
        if m:
            month, day = int(m.group(1)), int(m.group(2))
            if m.group(3):
                y = int(m.group(3))
                year = y + 2000 if y < 100 else y
    if not month or not day:
        return None
    try:
        if year is not None:
            return datetime.date(year, month, day)
        got = datetime.date(today.year, month, day)
    except ValueError:
        return None
    try:
        if future and got < today:
            return got.replace(year=today.year + 1)
        if not future and got > today:
            return got.replace(year=today.year - 1)
    except ValueError:                               # 29 February
        return None
    return got


_NAME = r"(?:(?:a|the|my)\s+)?(?P<name>.+?)"
_DAY = r"(?P<day>.+)"


def parse_phrase(s: str, today: Optional[datetime.date] = None):
    """(kind, fields) or None. Kinds: start, countdown, ask, reset, remove, list."""
    today = today or _today()
    t = re.sub(r"\s+", " ", (s or "").strip().lower()).rstrip(".!?")
    t = re.sub(r"^(?:atlas|hey atlas)[, ]+", "", t)
    t = re.sub(r"^(?:please|can you|could you)\s+", "", t)
    if re.fullmatch(r"(?:show|list|what are)(?: me)? (?:all )?my (?:day )?counters|my day counters|"
                    r"how are my (?:day )?counters", t):
        return "list", {}
    m = re.fullmatch(r"(?:start|make|create|add|set up) (?:a |an )?(?:new )?(?:day counter|days? since counter|counter)"
                     r" (?:for|called|named) " + _NAME + r"(?: (?:from|since|starting) " + _DAY + r")?", t)
    if m:
        day = parse_day(m.group("day"), today) if m.group("day") else today
        if day is None:
            return None
        return "start", {"name": m.group("name"), "date": day.isoformat()}
    m = re.fullmatch(r"(?:start a |make a |create a |add a |set up a )?count ?down (?:to|until|till|for) "
                     + _NAME + r" (?:on|in|at) " + _DAY, t) or \
        re.fullmatch(r"(?:start|make|create|add|set up) (?:a )?countdown (?:to|until|till|for) "
                     + _NAME + r" (?:on|in|at) " + _DAY, t)
    if m:
        raw = m.group("day")
        day = parse_day(("in " + raw) if re.match(r"\d+ (day|week|month|year)", raw) else raw, today, future=True)
        if day is None:
            return None
        return "countdown", {"name": m.group("name"), "date": day.isoformat()}
    m = re.fullmatch(r"how many days (?:since|until|till|to|left until|left till) " + _NAME, t) or \
        re.fullmatch(r"how (?:long|many days) (?:has it been )?since " + _NAME, t)
    if m:
        return "ask", {"name": m.group("name")}
    m = re.fullmatch(r"(?:reset|restart|start over|start again) (?:on )?" + _NAME
                     + r"(?: counter)?(?: (?:from|on) " + _DAY + r")?", t)
    if m and ("counter" in t or m.group("day")):
        day = parse_day(m.group("day"), today) if m.group("day") else today
        if day is None:
            return None
        return "reset", {"name": re.sub(r"\s+counter$", "", m.group("name")), "date": day.isoformat()}
    m = re.fullmatch(r"(?:remove|delete|stop|end) " + _NAME + r" (?:day )?counter", t) or \
        re.fullmatch(r"(?:remove|delete|stop|end) (?:the |my )?(?:day )?counter (?:for|called) " + _NAME, t) or \
        re.fullmatch(r"(?:remove|delete|stop|end) (?:the |my )?countdown (?:to|for) " + _NAME, t)
    if m:
        return "remove", {"name": m.group("name")}
    return None


def run_phrase(kind: str, f: dict, today: Optional[datetime.date] = None) -> str:
    today = today or _today()
    try:
        if kind == "list":
            st = status(today)
            if not st["counters"]:
                return ("You have no day counters yet. Say \"start a day counter for no soda\" "
                        "or \"count down to my trip on June 5\".")
            return " ".join(c["said"] for c in st["counters"])
        if kind == "start":
            return create(f["name"], "since", f.get("date"), today=today)["said"]
        if kind == "countdown":
            return create(f["name"], "until", f.get("date"), today=today)["said"]
        if kind == "ask":
            with _LOCK:
                c = _find(_read(), f["name"])
            if c is None:
                return (f"You have no day counter for \"{f['name']}\". Say \"start a day counter "
                        f"for {f['name']}\" to make one.")
            return said_of(c, today)
        if kind == "reset":
            return reset(f["name"], f.get("date"), today=today)["said"]
        if kind == "remove":
            return remove(f["name"])["said"]
    except ValueError as exc:
        return str(exc)
    return "I could not do that with your day counters."


# --------------------------------------------------------------------------
#   Routes
# --------------------------------------------------------------------------

PATH = "/api/counters"
ROUTES = (PATH, PATH + "/edit", PATH + "/reset", PATH + "/remove")
_MISSING = "That address is not part of day counters on this PC."


def handle_get(route: str, query: str = "") -> tuple:
    if route == PATH:
        return 200, status()
    return 404, {"ok": False, "error": _MISSING}


def handle_post(route: str, body) -> tuple:
    if route not in ROUTES:
        return 404, {"ok": False, "error": _MISSING}
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "need a JSON object"}
    try:
        if route == PATH:
            ms = body.get("milestones", True)
            if not isinstance(ms, bool):
                return 400, {"ok": False, "error": "\"milestones\" is true or false."}
            return 200, create(body.get("name"), str(body.get("mode") or "since"), body.get("date"), ms)
        if route == PATH + "/edit":
            return 200, edit(body.get("id"), name=body.get("name"), date=body.get("date"),
                             milestones=body.get("milestones"))
        if route == PATH + "/reset":
            return 200, reset(body.get("id"), body.get("date"))
        if route == PATH + "/remove":
            return 200, remove(body.get("id"))
    except ValueError as exc:
        code = 404 if str(exc) == NO_SUCH else 400
        return code, {"ok": False, "error": str(exc)}
    except Exception as exc:
        return 503, {"ok": False, "error": type(exc).__name__}
    return 404, {"ok": False, "error": _MISSING}


_ARMED = False


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap do_GET/do_POST so /api/counters... is answered here, after the
    server's own origin and token checks, and start the milestone ticker."""
    global _ARMED
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_day_counters", False):
        _ARMED = True
        return "  counters   Day counters (already on)"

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
        if route not in ROUTES:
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
        if route not in ROUTES:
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

    do_GET._jarvis_day_counters = True
    do_POST._jarvis_day_counters = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    _ARMED = True
    start_ticker()
    try:
        n = len(status()["counters"])
    except Exception:
        n = 0
    return f"  counters   Day counters: {n} (GET/POST /api/counters)"


def _reset_for_tests() -> None:
    global _ARMED, _broken
    _ARMED = False
    _broken = False
