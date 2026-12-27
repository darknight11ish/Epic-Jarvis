"""jarvis_schedule_upcoming.py - the ONE "Coming up" read both apps use.

WHY THIS EXISTS (PR-S2, the owner's 2026-11-29 21:45 PT ruling). The phone can
read the whole scheduler (`GET /api/schedule`) - every row, the to-do list, the
repeat rules - and that is the right read for a screen that edits. It is the
wrong read for a screen that only says what is coming: the Android app was
re-implementing the scheduler's own grouping ("today", "tomorrow", "this
week") in Kotlin, and two copies of that arithmetic drift. This module is the
ONE place that arithmetic lives; the phone and the desktop both read its
answer.

WHAT IT RETURNS. ONE JSON document, read-only, no card:

  available, now, tz, generated_at, limit, count, truncated
  today      - jobs due between now and the end of the PC's own day
  tomorrow   - jobs due on the PC's next day
  this_week  - jobs due in the six days after that (the window is seven days)
  overdue    - everything that went off in the last FIRED_KEEP (a day) and
               could still be snoozed, plus an active job whose time has
               already passed (the PC was asleep); `overdue: true`

Each entry carries the fields both apps already draw - id, kind, text, state,
due (ISO local time), due_ts, repeats, source, when (the PC's own words),
next (the next runs of a repeating job, the PC's words) - and, for an
overdue one, fired_at, went_off_at, age_s, late and missed. A repeating job that
went off is in `overdue` for that; `next_group` on it (2026-12-27) says which
group its NEXT time falls in, so a list with one row per job can put it under
the right day. The `text` is the
owner's own words, exactly as `GET /api/schedule` hands them over; nothing
here reads a note, a file or the network, and nothing writes.

BOUNDED ON PURPOSE. At most MAX_ENTRIES rows in the whole document (overdue
first, then today, tomorrow, this week), and `truncated` says so - a phone
that has been away from the PC for a while must not be handed an unbounded
payload by a list it does not need.

The scheduler is the PC's one clock (`jarvis_schedule.Scheduler.now()`); this
module only sorts what that clock already says. Standard library only.
"""
from __future__ import annotations

import time
from datetime import date, datetime

#: The window the read covers, in days, ending at the end of day 6.
DEFAULT_DAYS = 7

#: Most entries in the whole document.
MAX_ENTRIES = 40

#: The keys a client may rely on for EVERY entry.
ENTRY_KEYS = ("id", "kind", "text", "state", "due", "due_iso", "repeats",
              "source", "when", "next")

#: The extra keys an overdue entry carries.
OVERDUE_KEYS = ("fired_at", "went_off_at", "age_s", "late", "missed")


def _iso(ts) -> str:
    """The PC's own local time, ISO 8601, to the second (no timezone maths:
    the client reads the PC's clock, never its own)."""
    try:
        return datetime.fromtimestamp(float(ts)).isoformat(timespec="seconds")
    except (TypeError, ValueError, OSError, OverflowError):
        return ""


def _day(ts) -> date:
    return datetime.fromtimestamp(float(ts)).date()


def _entry(v: dict, *, overdue: bool = False) -> dict:
    """One job, reduced to the fields a list draws. Never raises: a field an
    older scheduler does not carry is simply absent."""
    out = {}
    for key in ENTRY_KEYS:
        if key == "due_iso":
            continue
        if key in v and v[key] is not None:
            out[key] = v[key]
    due = v.get("due")
    if due is not None:
        try:
            out["due_ts"] = float(due)
            out["due_iso"] = _iso(due)
        except (TypeError, ValueError):
            pass
    out["overdue"] = bool(overdue)
    if overdue:
        for key in OVERDUE_KEYS:
            if key in v and v[key] is not None:
                out[key] = v[key]
        out["overdue"] = True
    return out


def upcoming(now=None, days: int = DEFAULT_DAYS) -> dict:
    """The whole read. `now` is injectable for tests; production uses the
    scheduler's own clock, so the phone and the PC are never compared."""
    import jarvis_schedule as S
    s = S.get()
    now = s.now() if now is None else float(now)
    try:
        days = max(1, int(days))
    except (TypeError, ValueError):
        days = DEFAULT_DAYS

    today = _day(now)
    tomorrow = today.fromordinal(today.toordinal() + 1)
    week_end = today.fromordinal(today.toordinal() + days)   # exclusive

    listed = list(s.listed() or [])
    went = list(s.went_off(now) or [])

    groups = {"today": [], "tomorrow": [], "this_week": [], }
    overdue = []
    seen = set()

    def _group(due) -> str:
        day = _day(due)
        if day <= today:
            return "today"
        if day == tomorrow:
            return "tomorrow"
        return "this_week" if day < week_end else ""

    def _next_group(v) -> str:
        """Where a job that went off and repeats comes up next, or ""."""
        try:
            due = float(v["due"])
            return _group(due) if v.get("state") == "active" and due >= now else ""
        except (KeyError, TypeError, ValueError, OSError, OverflowError):
            return ""

    for v in went:
        jid = str(v.get("id") or "")
        if jid and jid in seen:
            continue
        seen.add(jid)
        entry = _entry(v, overdue=True)
        following = _next_group(v)
        if following:
            entry["next_group"] = following
        overdue.append(entry)

    for v in listed:
        due = v.get("due")
        if due is None:
            continue
        try:
            due = float(due)
        except (TypeError, ValueError):
            continue
        jid = str(v.get("id") or "")
        if jid and jid in seen:
            continue
        if due < now:
            # An active job whose time has passed (the PC was asleep, or its
            # clock jumped): the owner has missed it, so it is flagged rather
            # than quietly filed under "today".
            if jid:
                seen.add(jid)
            overdue.append(_entry(v, overdue=True))
            continue
        key = _group(due)
        if key:
            groups[key].append(_entry(v))

    def _ts(e):
        return (0.0 if e.get("overdue") else e.get("due_ts") or 0.0)
    overdue.sort(key=_ts)
    for key in groups:
        groups[key].sort(key=_ts)

    # Overdue first, then the nearest groups - and a hard cap on the document.
    flat = overdue + groups["today"] + groups["tomorrow"] + groups["this_week"]
    truncated = len(flat) > MAX_ENTRIES
    if truncated:
        flat = flat[:MAX_ENTRIES]

    def _keep(rows):
        return [r for r in rows if r in flat]

    return {
        "available": True,
        "now": now,
        "tz": _safe(lambda: S._tz_name(now), ""),
        "generated_at": _iso(now),
        "days": days,
        "limit": MAX_ENTRIES,
        "count": len(flat),
        "truncated": truncated,
        "overdue": _keep(overdue),
        "today": _keep(groups["today"]),
        "tomorrow": _keep(groups["tomorrow"]),
        "this_week": _keep(groups["this_week"]),
    }


def _safe(fn, default):
    try:
        return fn()
    except Exception:                                  # noqa: BLE001 - a name
        return default


def handle_get(query="") -> tuple:
    """GET /api/schedule/upcoming - the read above, behind the HUD's own
    origin/token checks (jarvis_hud.py's route). No query is needed; an
    unknown one is ignored, so an older app cannot be broken by it."""
    try:
        return 200, upcoming()
    except Exception as exc:                           # noqa: BLE001 - name only
        return 503, {"available": False, "error": type(exc).__name__}
