"""jarvis_roundup.py - the daily roundup: one short notice that says what the
day held, put together on this PC WITHOUT the AI model.

NEW MODULE, shipped whole (2026-12-13).

THE OWNER'S ASK. The notification review of 2026-12-12 found there was no
"here is what happened" summary that arrives by itself - "What did I miss?"
exists, but only when it is asked for. Offered "a daily roundup", the owner
said yes. This is that: at a time the owner picks, ONE notification with the
day's counts.

WHY IT IS A KIND ON THE ONE SCHEDULER (the morning briefing's shape and the
quote's, jarvis_briefing.py / jarvis_quotes.py). The owner's standing rule is
ONE scheduler, so the roundup is a job kind (`register_kind`), not a loop of its
own. That gives it, with nothing new built:
  * the same clock, the same missed-while-the-PC-was-off rule, and the same
    `schedule` event both apps already turn into a notification;
  * the same Coming up list in both apps, where it is paused or deleted;
  * a repeating roundup ("every day at 8 pm") asks ONCE, with the scheduler's
    own `schedule_repeat` card listing the next three times - the same card a
    repeating reminder raises. A one-off needs none.
So it is set up and stopped by chat (and Atlas Live, which uses the same
chat path), and listed and controlled in Coming up in both apps.

WHAT IT SAYS - counts, never contents. `say(job_id)` builds the words for
THIS firing (the scheduler's `say` hook, as a quote does), from what this PC
already keeps, since local midnight on the scheduler's own clock:
  * how many things went off (timers, reminders, alarms, to-dos, the
    briefing, quotes) - `Scheduler.fired_since`, the same read "What did I
    miss?" uses, minus the roundup itself;
  * how many "tell me when" watches really matched;
  * how many approval cards timed out with nobody there;
  * how many facts were saved automatically;
  * how many decisions are waiting for the owner's yes now.
Each is a NUMBER. No fact's words, no card's details, no email - this reads no
mailbox and asks the gate for nothing, so it can never raise a card at 8 pm.
A day with nothing in it says so in one line rather than sending nothing, so
the owner can tell a quiet day from a roundup that did not run.

WHAT A LOCKED PHONE SEES. Only `LOCK_SCREEN`. The counts are in the
notification body, which both apps already hide on a locked screen.

Rule 1 holds: nothing is sent anywhere and no model is asked for the words.
"""
from __future__ import annotations

import time
from typing import Optional

try:
    import jarvis_schedule as S
except Exception:  # pragma: no cover - an older backend without the scheduler
    S = None

KIND = "roundup"
NOUN = "daily roundup"
#: All a locked phone, or a toast while App lock is on, may show.
LOCK_SCREEN = "Atlas: your daily roundup is ready."
CARD_NOTE = (
    "Each time, Atlas counts what your day held on your PC - what went off, "
    "watches that matched, cards that timed out, facts saved automatically and "
    "decisions waiting for you - and sends those numbers in one notification.",
    "Only the numbers are sent: no fact's words, no card's details and no email. "
    "Nothing leaves your PC and phone, and no AI model is asked for the words.",
)

#: When nothing happened, the roundup still says so.
NOTHING = "A quiet day: nothing went off and nothing is waiting for you."


def _plural(n: int, one: str, many: Optional[str] = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _join(parts: list) -> str:
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def day_start(now: float) -> float:
    """Local midnight of the day `now` falls on."""
    t = time.localtime(now)
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))


def _count_fired(sched, start: float, now: float) -> Optional[int]:
    try:
        went = sched.fired_since(start, now)
    except Exception:
        return None
    return sum(1 for j in went if j.get("kind") != KIND)


def _section_count(sec: Optional[dict]) -> Optional[int]:
    """The leading number of one of "What did I miss?"'s own sections, or
    None when it could not be read. Its summary always opens with the count
    ("3 facts saved automatically."), and an empty one is state "empty"."""
    if not isinstance(sec, dict):
        return None
    if sec.get("state") == "empty":
        return 0
    if sec.get("state") != "ok":
        return None
    head = str(sec.get("summary") or "").split(" ", 1)[0]
    return int(head) if head.isdigit() else None


def counts(sched=None, now: Optional[float] = None) -> dict:
    """The day's numbers, each an int or None when that source could not be
    read. Reads only; changes nothing; asks the gate for nothing."""
    out = {"went_off": None, "matched": None, "timed_out": None, "facts": None, "waiting": None}
    if sched is None and S is not None:
        try:
            sched = S.get()
        except Exception:
            sched = None
    if now is None:
        now = sched.now() if sched is not None and callable(getattr(sched, "now", None)) else time.time()
    start = day_start(now)
    if sched is not None:
        out["went_off"] = _count_fired(sched, start, now)
    try:
        import jarvis_briefing as B
    except Exception:
        return out
    deps = B.Deps()
    for key, fn in (("matched", lambda: B._tellme_matches_section(sched, start, now)),
                    ("timed_out", lambda: B._timed_out_section(deps, start, now)),
                    ("facts", lambda: B._auto_facts_section(start, now))):
        try:
            out[key] = _section_count(fn())
        except Exception:
            out[key] = None
    try:
        n = deps.pending_count()
        out["waiting"] = int(n) if isinstance(n, int) and not isinstance(n, bool) else None
    except Exception:
        out["waiting"] = None
    return out


def words(c: dict) -> str:
    """The notification body: plain counts, one short paragraph."""
    parts = []
    if c.get("went_off"):
        parts.append(_plural(c["went_off"], "thing") + " went off")
    if c.get("matched"):
        parts.append(_plural(c["matched"], "watch", "watches") + " matched")
    if c.get("timed_out"):
        parts.append(_plural(c["timed_out"], "approval card") + " timed out")
    if c.get("facts"):
        parts.append(_plural(c["facts"], "fact") + " saved automatically")
    lines = []
    if parts:
        p = _join(parts)
        lines.append("Today: " + p + ".")
    waiting = c.get("waiting")
    if waiting:
        lines.append(("1 decision is" if waiting == 1 else f"{waiting} decisions are")
                     + " waiting for your yes.")
    if not lines:
        return NOTHING
    return " ".join(lines)


def _say(job_id: str) -> str:
    """The words for one firing, on the scheduler's own clock."""
    sched, now = None, None
    try:
        sched = S.get() if S is not None else None
        if sched is not None and callable(getattr(sched, "now", None)):
            now = sched.now()
    except Exception:
        sched, now = None, None
    return words(counts(sched, now))


def setups(sched=None) -> list:
    """The roundup jobs on the list (active, paused or waiting for a card) -
    the same shape jarvis_quotes.setups returns."""
    sched = sched or (S.get() if S is not None else None)
    if sched is None:
        return []
    return [j for j in sched.listed() if j.get("kind") == KIND]


if S is not None:
    S.register_kind(KIND, NOUN, LOCK_SCREEN, has_text=False, owner_listed=True,
                    repeatable=True, card_note=CARD_NOTE, say=_say,
                    about=("A roundup arrives as one notification with the day's "
                           "numbers in it, on your phone and your PC.",
                           "It counts; it never lists a fact, a card or an email."))
