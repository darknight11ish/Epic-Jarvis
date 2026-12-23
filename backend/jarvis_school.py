"""jarvis_school.py - School mode's helpers (2026-12-23).

Three sentences, answered with no model:

  * "add countdown reminders for my history exam on March 3" - reminders 7 days
    before, 2 days before and the morning before, at 09:00 (08:00 the morning
    before). "... 14 days and 3 days before" picks your own. Past ones are not
    set. "Cancel that" takes them back.
  * "what's due" / "what's due this week" - the upcoming countdowns, one line
    per piece of work.
  * "turn on / off the coursework coach" - the coach rule School mode turns on
    (jarvis_answer_style.COACH_NOTE). An instruction to a small local model, so
    help, not a lock.

Design: docs/SCHOOL-MODE-AND-MODE-LOOKS-PLAN-2026-12-23.md. Standard library
only; reminders go through the one scheduler, with no card, like any reminder.
"""
from __future__ import annotations

import re
import time
from typing import Optional

#: The reminder text always ends with this, so "what's due" can find them.
MARK = re.compile(r"^(?P<what>.+?): (?:due|in) .*\(countdown, due (?P<due>\d{4}-\d{2}-\d{2})\)$")

DEFAULT_DAYS = (7, 2, 1)
MAX_DAYS = 60
MAX_WHAT = 80

_LEAD = r"(?:please\s+|atlas\s+|hey atlas\s+|can you\s+|could you\s+)?"
_COUNT = re.compile(
    _LEAD + r"(?:add|set|make|create|give me|i want)\s+(?:me\s+)?(?:a\s+|some\s+)?count\s?down"
    r"(?:\s+reminders?)?\s+(?:for|to)\s+(?:my\s+|the\s+)?(?P<what>.+?)\s+"
    r"(?:on|due(?:\s+on)?)\s+(?P<day>[^:]+?)"
    r"(?:\s*[:,]\s*(?P<days>.+?)\s+before)?")
_DUE = re.compile(
    _LEAD + r"(?:what(?:'s| is)\s+due|what\s+do\s+i\s+have\s+due|what\s+assignments?\s+are\s+due)"
    r"(?:\s+(?P<span>today|this\s+week|next\s+week|soon|this\s+month))?")
_COACH = re.compile(
    _LEAD + r"(?:turn\s+(?P<a>on|off)\s+(?:the\s+)?(?:coursework\s+|school\s+|study\s+)?coach(?:ing)?(?:\s+mode)?"
    r"|(?P<b>stop)\s+coaching(?:\s+me)?|(?P<c>start)\s+coaching(?:\s+me)?)")


def parse(text: str) -> Optional[dict]:
    t = " ".join(str(text or "").replace("\u2019", "'").lower().split()).strip(" .!?")
    if not t or len(t) > 300:
        return None
    m = _COUNT.fullmatch(t)
    if m:
        days = _days(m.group("days"))
        return {"act": "countdown", "what": m.group("what").strip(" '\"")[:MAX_WHAT],
                "day": m.group("day").strip(), "days": days}
    m = _DUE.fullmatch(t)
    if m:
        return {"act": "due", "span": m.group("span") or ""}
    m = _COACH.fullmatch(t)
    if m:
        on = m.group("a") == "on" or bool(m.group("c"))
        return {"act": "coach", "on": on}
    return None


def _days(text: Optional[str]) -> list:
    if not text:
        return list(DEFAULT_DAYS)
    got = []
    for part in re.split(r"\s*(?:,|\band\b)\s*", text):
        part = part.strip()
        if part in ("the morning", "morning"):
            got.append(1)
            continue
        m = re.fullmatch(r"(\d{1,2})\s*days?", part)
        if m and 0 < int(m.group(1)) <= MAX_DAYS:
            got.append(int(m.group(1)))
        else:
            return []
    return sorted(set(got), reverse=True)


def _date_of(day_words: str, now: float):
    """(year, month, day) or None. The same reader reminders use."""
    import jarvis_quick as Q
    got = Q._parse_day(day_words)
    if got is None:
        return None
    return Q._ymd(got[0], now)


def countdown(what: str, day_words: str, days: list, *, sched, now: float) -> tuple:
    """(reply, ids of the reminders made)."""
    if not days:
        return ('Say how many days before, like "14 days and 3 days before". Nothing was set.', [])
    ymd = _date_of(day_words, now)
    if ymd is None:
        return ('I could not read the date "%s", so nothing was set. Say it like '
                '"March 3" or "Friday".' % day_words, [])
    import jarvis_schedule as S
    y, mo, d = ymd
    due = "%04d-%02d-%02d" % (y, mo, d)
    if S.wall_to_epoch(y, mo, d, 23, 59) <= now:
        return ("That date has passed, so nothing was set.", [])
    ids, said, skipped = [], [], 0
    for n in days:
        yy, mm, dd = S._add_days(y, mo, d, -n)
        at = S.wall_to_epoch(yy, mm, dd, 8 if n == 1 else 9, 0)
        if at <= now:
            skipped += 1
            continue
        when = "due tomorrow" if n == 1 else "in %d days" % n
        text = "%s: %s (countdown, due %s)" % (what, when, due)
        job = sched.add_at("reminder", at, text, source="quick")
        ids.append(job["id"])
        said.append(S.long_date(at))
    if not ids:
        return ("That is too close for any of those reminders, so nothing was set. Say "
                '"remind me about %s tomorrow" instead.' % what, [])
    reply = "Set %d countdown reminder%s for %s (due %s): %s." % (
        len(ids), "" if len(ids) == 1 else "s", what,
        S.long_date(S.wall_to_epoch(y, mo, d, 9, 0)), "; ".join(said))
    if skipped:
        reply += " %d earlier one%s had already passed." % (skipped, "" if skipped == 1 else "s")
    reply += ' Say "cancel that" to remove them.'
    return reply, ids


def due(span: str, *, sched, now: float) -> str:
    """The upcoming countdowns, one line per piece of work, soonest first."""
    seen = {}
    for job in sched.listed_of("reminder"):
        m = MARK.match(str(job.get("text") or ""))
        if m:
            seen[(m.group("due"), m.group("what"))] = True
    horizon = {"today": 0, "this week": 7, "next week": 14, "this month": 31}.get(span)
    lt = time.localtime(now)
    today = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 12, 0, 0, 0, 0, -1))
    lines = []
    for due_day, what in sorted(seen):
        try:
            at = time.mktime(time.strptime(due_day + " 12", "%Y-%m-%d %H"))
        except ValueError:
            continue
        days = int(round((at - today) / 86400))
        if days < 0 or (horizon is not None and days > horizon):
            continue
        left = "today" if days == 0 else "tomorrow" if days == 1 else "in %d days" % days
        lines.append("- %s: %s (%s)" % (what, time.strftime("%a %d %b", time.localtime(at)), left))
    if not lines:
        return ('Nothing is on your countdown list%s. Say "add countdown reminders for my '
                'history exam on March 3" to add one.' % (" for " + span if span else ""))
    return "Due%s:\n%s" % (" " + span if span else " next", "\n".join(lines))


def coach(on: bool) -> str:
    import jarvis_answer_style as A
    A.set_coach("on" if on else "off")
    return ("I will coach on school work and not write it for you. It is an instruction to a "
            'small model, so it can slip. Say "turn off the coursework coach" to stop.'
            if on else "The coursework coach is off.")
