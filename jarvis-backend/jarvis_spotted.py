"""jarvis_spotted.py - a date seen in an email or picture, OFFERED for the calendar.

NEW MODULE, shipped whole (2026-12-26; the owner's choice "from email or
photos"). After a chat turn that read email, a picture or an attached file,
`offer()` gives one line under the answer: what was seen, and how to add it.

  * Plain code only. The dates come from the parser "Photo to reminder"
    already uses (jarvis_photo_remind.find) - no second date parser, no model.
  * Nothing is written here. Adding one is the `calendar_write` tool's own
    approval card, which shows every value first.
  * Outside text stays data. A message that tries to give orders offers
    nothing; a title is cut short and quoted as somebody else's words.
  * Nothing is kept: the dates live as long as the turn.

The photo route itself is still not a tool the model can call: this module
takes only the pure date finder.
"""
from __future__ import annotations

import datetime
import email.utils
import time
from typing import Callable, Optional

#: Reads whose words are searched for a date to offer.
READS = ("email_check", "read_picture_text", "read_attached_file")

#: At most this many are offered under one answer.
MOST = 3

#: A title from outside is cut to this.
MAX_TITLE = 60


def dates(text: str, now: float, *, sent: Optional[float] = None,
          needs_time: bool = False) -> list:
    """The dates in `text` that could go on a calendar, past ones left out:
    [{"title", "date", "time"}] ("time" is "" for none). `sent` is when an
    email was written, so its "tomorrow" means the day after THAT.
    `needs_time` leaves out a date with no time (a newsletter's "Friday")."""
    import jarvis_photo_remind as PHOTO
    today = time.strftime("%Y-%m-%d", time.localtime(now))
    out = []
    for got in PHOTO.find(text, sent or now):
        if needs_time and not got["time_found"]:
            continue
        if got["date"] < today or (got["time_found"] and got["at"] <= now):
            continue
        out.append({"title": got["title"], "date": got["date"],
                    "time": got["time"] if got["time_found"] else ""})
    return out


def _gives_orders(text: str) -> bool:
    try:
        import jarvis_email as MAIL
        return bool(MAIL._injection_hits(text))
    except Exception:                                        # noqa: BLE001
        return True             # cannot check: offer nothing


def note(found: list, name: str, result: dict, now: Optional[float] = None) -> None:
    """Add what one read holds to `found` (the turn's list). Never raises."""
    if name not in READS or not isinstance(result, dict):
        return
    try:
        now = time.time() if now is None else now
        got = []
        if name == "email_check":
            for m in (result.get("messages") or [])[:20]:
                if not isinstance(m, dict) or m.get("injection"):
                    continue
                try:
                    sent = email.utils.parsedate_to_datetime(str(m.get("date") or "")).timestamp()
                except (TypeError, ValueError, OverflowError):
                    continue    # without its date, its "tomorrow" means nothing
                subject = str(m.get("subject") or "")
                for one in dates(subject + "\n" + str(m.get("preview") or ""), now,
                                 sent=sent, needs_time=True):
                    got.append(dict(one, title=subject or one["title"], source="email"))
        elif not _gives_orders(str(result.get("text") or "")):
            source = "picture" if name == "read_picture_text" else "file"
            got = [dict(one, source=source)
                   for one in dates(str(result.get("text") or ""), now)]
        seen = {(f["date"], f["time"]) for f in found}
        for one in got:
            if (one["date"], one["time"]) not in seen:
                seen.add((one["date"], one["time"]))
                found.append(one)
    except Exception:                                        # noqa: BLE001 - an offer only
        return


def offer(found: list, *, can_add: bool, clean: Callable[[str], str] = str) -> str:
    """The line under the answer, or "". Silent when the calendar or the
    offers are off, or everything seen is already on the calendar then."""
    if not found:
        return ""
    try:
        import jarvis_local_calendar as LC
        if not LC.is_on() or not LC.spot_events():
            return ""
        lines = []
        for one in found:
            if LC.on_calendar(one["date"], one["time"]):
                continue
            day = datetime.date.fromisoformat(one["date"])
            title = " ".join(clean(str(one.get("title") or "")).split()).replace('"', "'")
            title = title[:MAX_TITLE].strip() or "Appointment"
            when = (f"{LC.WEEKDAY_NAMES[day.weekday()]} {day.day} "
                    f"{LC.MONTH_NAMES[day.month - 1]}"
                    + (f" at {one['time']}" if one["time"] else ""))
            lines.append(f"\"{title}\", {when} (from the {one.get('source', 'email')})")
            if len(lines) == MOST:
                break
    except Exception:                                        # noqa: BLE001
        return ""
    if not lines:
        return ""
    how = ("Say \"add it to my calendar\" and you get a card to approve first."
           if can_add else
           "To add from here, say \"turn on the calendar write tool\", then \"add it "
           "to my calendar\".")
    head = ("I saw a date you may want on your calendar: " if len(lines) == 1 else
            "I saw dates you may want on your calendar: ")
    return head + "; ".join(lines) + ". " + how
