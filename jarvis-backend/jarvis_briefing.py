"""jarvis_briefing.py - the morning briefing: a short list of the day,
put together on this PC WITHOUT the AI model.

NEW MODULE, shipped whole (briefing.patch adds the routes).

THE OWNER'S DECISIONS THAT SHAPE IT (2026-09-25, CLAUDE.md)
  * ONE scheduler. The briefing is a KIND of job on jarvis_schedule.py
    (register_kind, below), not a loop of its own: the same clock, the same
    missed-while-the-PC-was-off rule, the same `schedule` event, and the same
    Coming up list in both apps, where it can be paused or deleted.
  * Anything that repeats ("every weekday at 7") asks ONCE, with the
    scheduler's own `schedule_repeat` card listing the next three times.
    A one-off ("brief me tomorrow at 7") needs no card.
  * Each run only READS. Nothing here acts, approves or changes a setting.
  * Rule 1: email, files, credentials and memory stay on this PC. The
    briefing is assembled in code, not written by a model - so it works when
    the model is slow, unloaded or asleep, and nothing of it is sent to any
    model, local or cloud. It is kept in this process's memory only (the
    latest one), never written to disk, and never put on the event bus.

WHAT IS IN IT - only what Jarvis can already read on this PC
  * Today's calendar events - only when the calendar is set up for Jarvis
    (JARVIS_CALDAV_URL, or the private calendar link
    JARVIS_CALENDAR_ICS_SECRET_URL - Google Calendar's - and `calendar_read`
    in [tools].enabled), read through
    jarvis_calendar.py's one read-only request, and only when the gate lets
    that read run without a person (tier "auto" or "notify"; the shipped
    rebuilt/jarvis-framework.toml says "auto" since 2026-09-26). Tier "ask": it is left out and the briefing says why - a
    briefing at 7 in the morning does not raise a card to read a calendar.
  * Today's alarms, reminders and timers still to come, and the open to-do
    items (jarvis_schedule.py).
  * How many approval cards are waiting (jarvis_gate.pending()). A number,
    and "open Jarvis to answer" - never an Approve.
  * Only when email is set up the same way (JARVIS_IMAP_HOST, `email_check`
    in [tools].enabled, `email_read` not "ask"): HOW MANY unread emails,
    and WHO the newest five are from (the owner's decision of 2026-09-25:
    "3 unread emails" and a line "From Alex, Your Bank and GitHub").
    jarvis_email.senders(): one connection, the From line only, read with
    BODY.PEEK so nothing is marked as read - never a subject or any text.
    A setting on this PC ("Show who new emails are from", on by default)
    turns the names off: then jarvis_email.count(), the number only, as
    before. Turning it off is immediate; turning it back on raises ONE
    approval card (change_own_config, like the voice settings that show
    more) - see SENDERS below. The names are OUTSIDE text (anyone can put
    anything in a From line), so a briefing that shows them says the email
    was read (`read`), exactly as calendar titles do. They are lines
    (`items`), never the summary, so "Hide memory lists and chat history"
    and App lock hide them with the rest; the summary keeps the count.
  * The weather (the owner's choice, 2026-09-26, the feasibility audit's
    I75): only from the owner's OWN Home Assistant, which already fetches a
    forecast for its weather device - so Jarvis opens no connection to any
    weather service. Only when Home Assistant is set up for Jarvis
    (JARVIS_HOME_URL, `home_read` in [tools].enabled) and the gate lets
    `home_read` run without a person (tier "auto" or "notify", as shipped).
    jarvis_home.plan_forecast(): two fixed requests to ONE weather device
    (JARVIS_HOME_WEATHER, or HA's usual weather.forecast_home), never a
    service call through home_control. The forecast is OUTSIDE text, so a
    briefing that shows it says Home Assistant was read (`read`). Adds no
    card, no setting and nothing that speaks unasked: it is one more
    section of the same briefing.
  * News headlines (I49, 2026-09-27), from RSS/Atom feed addresses the
    owner adds by saying "add this feed: <address>" (`jarvis_news.py`, one
    approval card per address; there is no settings screen for it). Empty by default, so a briefing with none listed
    still fetches nothing from the internet and says so in its last line,
    exactly as before. When feeds ARE listed, jarvis_news.read_news() does
    the one GET per feed (never a linked article), gated as `news_read`
    at tier "auto"/"notify" like the other reads - a stricter tier leaves
    the section out and says why, the same shape weather and email use.
    Headlines are OUTSIDE TEXT (a feed can say anything): a briefing that
    shows one says `news_read` was used, exactly as a calendar title does.
  * People (Pillar 16, 2026-10-17): a name Jarvis already knows who is
    named in one of today's calendar events gets ONE compact line -
    "Alex - 14:30: Lunch with Alex (4 saved facts)" - through
    jarvis_people_crm.briefing_people(). It is the pre-meeting line, never
    the whole dossier: no mail, no chat turns, no to-do list, and it ADDS
    NO READ OF ITS OWN - it is worked out from the calendar read above and
    from the names the memory entity layer already holds (a local SQLite
    read, topics="use", so a topic the owner switched off is left out).
    The NAME is in `items`, which BOTH apps already blank while "Hide
    memory lists and chat history" or App lock is on (desktop
    brain/briefing.rs `redact`, phone Briefing.hide); the summary says only
    how many people, so a hidden briefing shows a count and no name. The
    full dossier (`build_person_dossier()`) is the on-request version, and
    is not called here - a 7am briefing does not widen an unattended read.

WHERE IT SHOWS
Both apps: a notification with only "Jarvis: your morning briefing is
ready." (the kind's lock-screen words - never the briefing's own, on a lock
screen or a Windows toast, whatever the privacy settings), which opens the
briefing in the app (desktop: Brain -> Work; phone: Mind). The words are
read from `GET /api/briefing` behind the token. "Hide memory lists and
chat history" hides the lines and keeps the counts. It is read aloud only
when the owner asks ("read my briefing", jarvis_quick.py), and then under
the apps' existing private-answer rule (it is marked private).

The `schedule` event for a briefing: "fired" when its time comes (the
scheduler's own), then "ready" once it is put together - the apps notify on
"ready", so the notification is never ahead of the briefing.

"WHAT DID I MISS?" (2026-09-25, the creativity audit's item 7)
The same builder, run for "since you last looked" instead of for the day:
what went off, approval cards waiting, unread email (count and senders,
under the same settings and the same gate), and what is next. "Since you
last looked" is defined simply, and said in the answer: the time of the
owner's previous message to Jarvis, from either app, or the last time
"What did I miss?" was asked (touch() below - one time for the whole PC,
kept in this process's memory only; after a restart it is "the last 12
hours", and said so). Never more than FIRED_KEEP back: the scheduler keeps
what went off for a day. It is answered without the model, marked private
like the briefing, and never kept as the latest briefing.

COVERS MORE (ease-of-use audit, `docs/EASE-OF-USE-AUDIT-2026-09-27.md` row
12): four more, each its own labelled section, never merged into "went
off" -
  * Cards that timed out (nobody there to answer): `_timed_out_section`
    reads jarvis_gate.history() - the SAME array the "Activity" list
    reads (docs/JARVIS-API.md §42). This corrects what this docstring said
    until now ("not listed... this repository does not hold it") - the
    gate DOES have a history() (confirmed by `backend/test_gate_egress.py`
    reading its source on the real PC), this module just never read it.
    Its exact field names are still ASSUMED, not confirmed, for the same
    reason §42.1 gives - read the same tolerant way (state/outcome,
    decided_at/created, notice.title) so a guess never becomes a claim.
    When jarvis_gate.history() cannot be read at all, the section is left
    out, like a source that is not set up.
  * Facts saved automatically: `_auto_facts_section` reads
    jarvis_auto_learn.list_auto() - the same "Saved automatically" list.
  * Real "tell me when" matches, never an idle look: `_tellme_matches_section`
    reads jarvis_tellme.matched_since(), which is NOT `fired_since()` with
    its silent-kind filter lifted - a look that found nothing must stay
    out (test_tellme.py's `t_looks_are_not_what_i_missed` and
    `t_past_its_end_it_does_not_look_again` say so on purpose: a watch
    that simply ran out is not news). It reads the same `matched_at` a
    matched watch already stamps for its own card, and the same
    `alert_words()` sentence its notification says.
  * Finished jobs (timers, reminders, alarms, the to-do list, the morning
    briefing): already the "went off" section, unchanged - it is not a
    gap, and stays here so this list is complete.

OFFERS
The briefing makes no offer of its own - it never suggests setting itself
up, or anything else. If one is ever added, it goes through
jarvis_backoff.py first, like every other offer.
"""
from __future__ import annotations

import calendar as _cal
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional

import jarvis_schedule as S

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

# --------------------------------------------------------------------------
#   Words - both apps say the same (jarvis-desktop/src/briefing.js,
#   jarvis-client net/Briefing.kt)
# --------------------------------------------------------------------------

KIND = "briefing"
NOUN = "morning briefing"
TITLE = "Morning briefing"

#: All a lock screen, a Windows toast or a phone notification ever shows.
LOCK_SCREEN = "Atlas: your morning briefing is ready."

#: The last line of a briefing when NEITHER the weather NOR news is in it
#: (both apps show this line from an older PC that sends no `outside_line`
#: at all - see briefing.js/Briefing.kt's own OUTSIDE_LINE, which they keep
#: unchanged on purpose: it describes a PC from before news feeds existed).
OUTSIDE_LINE = ("Weather and news: not available. The weather can come only from your own "
                "Home Assistant, and no news feeds are listed, so Jarvis fetches nothing "
                "from the internet for this.")
#: ... when the weather IS in it but news is not (2026-09-27, I49: news is
#: now a real feature, so this only means "no feeds are listed yet", never
#: "no provider exists").
#: There is no "News feeds" screen in either app (jarvis_news.py: feeds are
#: added by the owner's own words, jarvis_quick.py's _NEWS_ADD), so this says
#: the words to use rather than naming a Settings section that does not exist
#: (setup/recovery audit, 2026-09-27).
NEWS_LINE = ("News: not available. No news feeds are listed yet (to add one, say \"add this "
             "feed:\" and the feed's address), so "
             "Jarvis fetches nothing from the internet for this.")
#: ... the other way round: news IS in it but the weather is not.
WEATHER_LINE = ("Weather: not available. It can come only from your own Home Assistant, "
                "which is not set up for Jarvis on this PC.")

#: The weather's line under "What it includes" (sources()), by state.
WEATHER_ON = "Included: the weather, from your own Home Assistant ({entity})."
WEATHER_OFF = ("Not included: the weather. It comes only from your own Home Assistant, which "
               "is not set up for Jarvis on this PC.")
WEATHER_ASKS = ("Not included: the weather. Your settings ask for a yes each time Jarvis "
                "reads Home Assistant, and a briefing does not raise a card for that.")
WEATHER_TITLE = "Weather"
WEATHER_ACTION = "home_read"
WEATHER_TOOL = "home_read"
NEWS_TOOL = "news_read"
#: Both included: nothing to disclose. Never blank (the apps' own fallback,
#: OUTSIDE_LINE, would otherwise show and wrongly say "not available").
BOTH_INCLUDED_LINE = "Weather and news are both included above."


def _outside_line(weather_on: bool, news_on: bool) -> str:
    if weather_on and news_on:
        return BOTH_INCLUDED_LINE
    if weather_on:
        return NEWS_LINE
    if news_on:
        return WEATHER_LINE
    return OUTSIDE_LINE

EMPTY = "No briefing yet. Say \"brief me now\", or set one up to arrive each morning."

#: The lines on the schedule_repeat card, in place of its usual paragraph.
CARD_NOTE = (
    "Each time, Jarvis puts together a short list on this PC, without the AI model:",
    "  - today's calendar events, if your calendar is set up for Jarvis",
    "  - people you already know who are named in today's calendar events (the names "
    "are hidden with your memory lists)",
    "  - today's alarms, reminders and timers, and your to-do list",
    "  - how many approval cards are waiting",
    "  - how many unread emails you have and who the newest are from (the number "
    "only, if you turned that off), if email is set up",
    "  - the weather, from your own Home Assistant, if it is set up for Jarvis",
    "News is not included: no provider has been chosen.",
    "It only reads. It changes nothing and approves nothing.",
    "",
    "It runs on this PC, by this PC's clock. Reading your calendar, email and Home "
    "Assistant is a request to your own calendar, mail server and Home Assistant, the "
    "same as asking Jarvis to read them, under the same settings. Nothing else is sent "
    "anywhere, and nothing goes to the AI model.",
    "The apps say only \"" + LOCK_SCREEN + "\"; the briefing is in the app. It is "
    "read aloud only when you ask (\"read my briefing\").",
)

#: The email senders (the owner's decision of 2026-09-25): how many of the
#: newest unread emails have their sender shown, and the words - both apps
#: say the same (briefing.js, net/Briefing.kt; tests/briefing.mjs checks).
SENDERS_MAX = 5
SOURCE_SENDERS = ("Included: how many unread emails you have, and who the newest "
                  f"{SENDERS_MAX} are from.")
SOURCE_COUNT_ONLY = "Included: how many unread emails you have (the number only)."

#: "What did I miss?" - both apps' words (briefing.js, net/Briefing.kt).
MISSED_LABEL = "What did I miss?"
MISSED_DETAIL = ("Since you last talked to Jarvis, on either app: what went off, approval "
                 "cards waiting, unread email and what is next. Put together on your PC "
                 "without the AI model.")
MISSED_MISSING = ("Your PC's Jarvis does not have \"What did I miss?\" yet - run "
                  "apply-patches.ps1 on the PC.")
#: With no earlier message known (Jarvis restarted), this far back.
MISSED_FALLBACK = 12 * 3600.0
#: Never further back than the scheduler keeps what went off.
MISSED_LONGEST = S.FIRED_KEEP
MISSED_NEXT = 3

#: How long the calendar and email reads may take together, in seconds.
READ_DEADLINE = 25.0

#: How many lines one section lists.
MAX_ITEMS = 8
MAX_TODO_ITEMS = 5
MAX_ITEM_CHARS = 120

CALENDAR_ACTION = "calendar_read"
EMAIL_ACTION = "email_read"
CALENDAR_TOOL = "calendar_read"
EMAIL_TOOL = "email_check"

S.register_kind(KIND, NOUN, LOCK_SCREEN, has_text=False, owner_listed=True,
                repeatable=True, card_note=CARD_NOTE,
                on_fire=lambda job_id: _on_fire(job_id))

# --------------------------------------------------------------------------
#   What touches the outside - replaceable, so the tests open no socket
# --------------------------------------------------------------------------


def _tier_of(action: str) -> str:
    try:
        return str(fw.action_tier(action)) if fw is not None else "ask"
    except Exception:
        return "ask"


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _tools_enabled() -> set:
    try:
        cfg = fw.load_framework() if fw is not None else {}
        return set((cfg.get("tools") or {}).get("enabled") or [])
    except Exception:
        return set()


def _pending_count() -> Optional[int]:
    try:
        import jarvis_gate
        return len(jarvis_gate.pending() or [])
    except Exception:
        return None


def _pending_created() -> Optional[list]:
    """When each waiting card came up (its `created`), or None when that
    cannot be read. For "What did I miss?": how many came up since."""
    try:
        import jarvis_gate
        out = []
        for row in jarvis_gate.pending() or []:
            t = row.get("created") if isinstance(row, dict) else None
            if isinstance(t, bool) or not isinstance(t, (int, float, str)):
                return None
            out.append(float(t))
        return out
    except Exception:
        return None


def _pending_history() -> Optional[list]:
    """The gate's own `history` rows (Approved / Denied / Timed out, and
    when) - or None when jarvis_gate.py has no history() to read (an older
    backend) or reading it failed. Used only for "What did I miss?"'s
    "Cards that timed out"; the exact row shape is read the same tolerant
    way docs/JARVIS-API.md §42.1 does, never guessed at here."""
    try:
        import jarvis_gate
        fn = getattr(jarvis_gate, "history", None)
        if fn is None:
            return None
        rows = fn()
        return list(rows) if rows is not None else []
    except Exception:
        return None


def _history_outcome(row: dict) -> str:
    """"approved" / "denied" / "timed_out" / "unknown" - `state` (approvals'
    own column) or `outcome` (Verdict's word for the same event), read the
    same tolerant way the Activity list does (brain.js's activityOutcome)."""
    state = str(row.get("state") or row.get("outcome") or "").strip().lower()
    if state == "approved":
        return "approved"
    if state == "denied":
        return "denied"
    if state in ("expired", "timed_out"):
        return "timed_out"
    return "unknown"


def _history_when(row: dict) -> Optional[float]:
    """The decision time if the row has one, else when it was raised -
    mirrors brain.js's activityWhen. None when neither is a real number."""
    for key in ("decided_at", "created"):
        v = row.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
            return float(v)
    return None


def _history_title(row: dict) -> str:
    """`notice.title` when the row carries one, else the same fallback
    title a live card with no notice already uses - never `detail` or
    `prompt` (a history row never carries either, by construction)."""
    notice = row.get("notice")
    if isinstance(notice, dict) and notice.get("title"):
        return str(notice["title"])
    try:
        import jarvis_card_words as CW
        return CW.title_for(row.get("action") or "")
    except Exception:
        return "a card"


def _publish(kind: str, data: dict) -> None:
    try:
        import jarvis_events
        jarvis_events.BUS.publish(kind, data)
    except Exception:
        pass


@dataclass
class Deps:
    tier_of: Callable[[str], str] = _tier_of
    gate: Callable = _gate
    tools_enabled: Callable[[], set] = _tools_enabled
    pending_count: Callable[[], Optional[int]] = _pending_count
    pending_created: Callable[[], Optional[list]] = _pending_created
    pending_history: Callable[[], Optional[list]] = _pending_history
    calendar_fetch: Optional[Callable] = None     # jarvis_calendar.run's `fetch`
    email_search: Optional[Callable] = None       # jarvis_email.count's `search`
    email_senders: Optional[Callable] = None      # jarvis_email.senders's `fetch`
    email_fetch: Optional[Callable] = None        # jarvis_email.run's `fetch_messages`
    email_judge: Optional[Callable] = None        # jarvis_mail_rules.apply's `judge`
    email_bills: Optional[Callable] = None        # jarvis_email.bill_lines's `fetch`
    home_fetch: Optional[Callable] = None         # jarvis_home.run's `fetch` (the weather)
    #: None: the real jarvis_news.read_news() (I49, 2026-09-27). A test
    #: injects a plain function so it never opens a real socket.
    news_read: Optional[Callable[[], dict]] = None
    #: None: the real jarvis_people_crm.briefing_people() (Pillar 16,
    #: 2026-10-17). A test injects `lambda events, now: None` so a briefing
    #: test never opens the memory store; a test of the line injects its own
    #: section, so the two stay independent.
    people_section: Optional[Callable[[list, float], Optional[dict]]] = None
    #: Wave D-1 (D3): the caller's own read-only 2-minute-prep looks. Each takes
    #: one calendar event and returns short strings already local. None means
    #: "not read here", and the prep card says so - it never shows a blank card
    #: that reads like "nothing to know".
    prep_people: Optional[Callable] = None
    prep_notes: Optional[Callable] = None
    #: Wave D-1 (D4): the caller's own quiet-thread rows (jarvis_email.
    #: find_quiet_threads). None: no thread read was wired, and the briefing
    #: says nothing rather than inventing a quiet inbox.
    quiet_threads: Optional[Callable[[], list]] = None
    #: Wave D-1 (D7): the money / study / PC-health halves of the Pulse, and
    #: since B5-c (2026-10-23) the watched-price anomalies too. None: those
    #: sources are reported "not checked today", never filled with a made-up
    #: number. The dict it answers may hold "money"/"study"/"pc" one-line
    #: summaries, an "anomalies" list of short plain sentences, and a "checked"
    #: list of the label sources it really read - so a source that WAS read and
    #: had nothing to say is not reported as "not checked".
    #: `jarvis_pulse_sources.pulse_sources()` is the live supplier; tests inject
    #: their own.
    pulse_sources: Optional[Callable[[], dict]] = None
    #: D-1.3 gate: when the caller already knows the private view is locked or
    #: hidden, the prep cards carry NO dossier/email/reminder details at all.
    #: Additive defaults: False means "the caller did not report a lock".
    app_locked: bool = False
    hide_memory_lists: bool = False
    senders_on: Callable[[], bool] = lambda: senders_setting()["on"]
    publish: Callable[[str, dict], None] = _publish
    deadline: float = READ_DEADLINE


def _live_pulse_sources() -> Optional[Callable[[], dict]]:
    """The live Pulse supplier, or None on a PC without the module.

    The module is SHIPPED, so it should be there; the try/except is the same
    rule every guarded import here follows - a backend that has not received it
    yet reports the Pulse's sources "not checked" instead of failing."""
    try:
        import jarvis_pulse_sources
        return jarvis_pulse_sources.pulse_sources
    except Exception:
        return None


def live_deps() -> Deps:
    """The production suppliers. Tests keep building with `Deps()` and injecting
    their own; only the two live entry points (`_on_fire` and `handle_now`) use
    this, so importing or driving the briefing in a test stays hermetic."""
    people, notes = _live_prep_looks()
    return Deps(pulse_sources=_live_pulse_sources(), prep_people=people, prep_notes=notes)


def _live_prep_looks() -> tuple:
    """The 2-minute prep card's two looks, from saved facts (jarvis_prep_facts,
    2026-12-12). An older PC without that module keeps the "missing" words."""
    try:
        import jarvis_prep_facts as PF
        return PF.providers()
    except Exception:
        return None, None


# --------------------------------------------------------------------------
#   Plain words
# --------------------------------------------------------------------------

def _plural(n: int, one: str, many: Optional[str] = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _join(items: list) -> str:
    items = [str(i) for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _clean(text, cap: int = MAX_ITEM_CHARS) -> str:
    t = re.sub(r"[\x00-\x1f\x7f]+", " ", str(text or ""))
    t = " ".join(t.split())
    if len(t) > cap:
        t = t[:cap - 3].rstrip() + "..."
    return t


def _date_words(t: float) -> str:
    lt = time.localtime(t)
    return f"{S.WEEKDAYS[lt.tm_wday]} {lt.tm_mday} {S.MONTHS[lt.tm_mon - 1]}"


def _today(now: float) -> tuple:
    """(start, end) of today by this PC's clock, as epochs."""
    lt = time.localtime(now)
    start = S.wall_to_epoch(lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0)
    y, mo, d = S._add_days(lt.tm_year, lt.tm_mon, lt.tm_mday, 1)
    return start, S.wall_to_epoch(y, mo, d, 0, 0)


def _section(key: str, title: str, state: str, summary: str, items=None) -> dict:
    return {"key": key, "title": title, "state": state, "summary": summary,
            "items": list(items or [])}


# --------------------------------------------------------------------------
#   Where each part comes from, and whether it can be read without a person
# --------------------------------------------------------------------------

def _env(deps: Deps, name: str) -> str:
    # The same variables jarvis_calendar.py and jarvis_email.py read, read
    # the same way: fresh, from the environment, every time.
    import os
    got = str(os.environ.get(name, "") or "").strip()
    if not got and name == "JARVIS_HOME_URL":
        try:
            import jarvis_accounts
            got = str(jarvis_accounts.value("home_url") or "").strip()
        except Exception:
            got = ""
    return got


def _calendar_words() -> str:
    try:
        import jarvis_calendar as CAL
        return CAL.source_words()
    except Exception:
        return "your calendar"


def _calendar_configured() -> bool:
    """Whether either calendar source is set up - `jarvis_calendar.source()`
    itself, not a plain environment-variable check, because the private
    link can also live in Windows Credential Manager instead (ease-of-use
    audit row 15): checking `JARVIS_CALENDAR_ICS_SECRET_URL` alone would say
    "not set up" for an account configured that way."""
    try:
        import jarvis_calendar as CAL
        return bool(CAL.source())
    except Exception:
        return False


def _email_configured() -> bool:
    """Whether there is a mail server to read - jarvis_email's own answer (the
    environment, else Settings, Accounts, else Gmail's for a Gmail address).
    Checking `JARVIS_IMAP_HOST` alone said "not set up" for an account set up
    in the app (2026-12-23)."""
    try:
        import jarvis_email as MAIL
        return MAIL._configured()
    except Exception:
        return False


def sources(deps: Optional[Deps] = None) -> dict:
    """What a briefing would include, without reading anything: for the
    apps' settings ("Your calendar: included"). Opens no socket."""
    deps = deps or Deps()
    enabled = deps.tools_enabled()

    def one(tool: str, action: str, configured, what: str) -> dict:
        """`configured` is either one or more environment variable names
        (any set at all counts), or a zero-argument callable answering
        whether the account is set up - used for calendar, whose private
        link can also live in Windows Credential Manager (ease-of-use audit
        row 15, `_calendar_configured`), which a plain environment-variable
        check alone would miss."""
        if callable(configured):
            is_set = bool(configured())
        else:
            names = (configured,) if isinstance(configured, str) else tuple(configured)
            is_set = any(_env(deps, n) for n in names)
        if tool not in enabled or not is_set:
            return {"state": "off",
                    "said": f"Not included: {what} is not set up for Jarvis on this PC."}
        tier = deps.tier_of(action)
        if tier not in ("auto", "notify"):
            return {"state": "asks",
                    "said": f"Not included: your settings ask for a yes each time Jarvis "
                            f"reads {what}, and a briefing does not raise a card for that."}
        return {"state": "on", "said": f"Included: {what}."}

    return {
        # Either calendar source counts (jarvis_calendar.source()); the words
        # name the one in use - "your Google Calendar (private link)" - and
        # never the link itself.
        "calendar": one(CALENDAR_TOOL, CALENDAR_ACTION, _calendar_configured,
                        _calendar_words()),
        "email": _email_source(one(EMAIL_TOOL, EMAIL_ACTION, _email_configured,
                                   "how many unread emails you have"), deps),
        "weather": _weather_source(deps, enabled),
        "news": _news_source(deps),
    }


def _news_source(deps: Deps) -> dict:
    """The News line under "What it includes" (I49, 2026-09-27): "on" only
    when at least one feed is listed ("add this feed: <address>") and reading it
    needs no person each time. No [tools].enabled check - news has no
    model tool, only the briefing and "read me the news" ever read it."""
    try:
        import jarvis_news as NEWS
        listed = NEWS.feeds()
    except Exception:
        return {"state": "off", "said": "Not included: no news feeds are listed."}
    if not listed:
        return {"state": "off", "said": "Not included: no news feeds are listed. To add "
                                        "one, say \"add this feed:\" and the feed's "
                                        "address."}
    if deps.tier_of(NEWS_TOOL) not in ("auto", "notify"):
        return {"state": "asks", "said": "Not included: your settings ask for a yes each "
                                         "time Jarvis reads a news feed, and a briefing does "
                                         "not raise a card for that."}
    return {"state": "on", "said": f"Included: headlines from {len(listed)} feed"
                                   f"{'s' if len(listed) != 1 else ''}."}


def _weather_source(deps: Deps, enabled: set) -> dict:
    """The weather's line under "What it includes": "on" only when Home
    Assistant is set up for Jarvis and its reads need no person."""
    if WEATHER_TOOL not in enabled or not _env(deps, "JARVIS_HOME_URL"):
        return {"state": "off", "said": WEATHER_OFF}
    if deps.tier_of(WEATHER_ACTION) not in ("auto", "notify"):
        return {"state": "asks", "said": WEATHER_ASKS}
    try:
        import jarvis_home as HOME
        entity = HOME.weather_entity()
    except Exception:
        entity = "your weather device"
    return {"state": "on", "said": WEATHER_ON.format(entity=entity)}


# --------------------------------------------------------------------------
#   The weather - from the owner's own Home Assistant, read-only
# --------------------------------------------------------------------------

def _deg(v, unit: str) -> str:
    return f"{int(round(v))} {unit}" if unit != "°" else f"{int(round(v))}°"


def weather_day_line(label: str, d: dict, unit: str) -> str:
    """"Today: rain, 9 to 14 °C, 80% chance of rain" - from the numbers and
    HA's known conditions only, never a free-text field."""
    bits = []
    if d.get("condition"):
        bits.append(d["condition"])
    hi, lo = d.get("high"), d.get("low")
    if hi is not None and lo is not None:
        bits.append(f"{int(round(lo))} to {_deg(hi, unit)}")
    elif hi is not None:
        bits.append(f"up to {_deg(hi, unit)}")
    if d.get("rain_chance") is not None:
        bits.append(f"{d['rain_chance']}% chance of rain")
    return f"{label}: " + (", ".join(bits) if bits else "no forecast given")


def weather_section(out: dict, now: float) -> dict:
    """jarvis_home.run()'s answer for a forecast plan, as the briefing's
    Weather section: "Now 12 °C, cloudy." and a line for today and one for
    tomorrow (the first two days given, when neither date matches)."""
    if not out.get("ok"):
        why = str(out.get("reason") or "Home Assistant did not answer")
        return _section("weather", WEATHER_TITLE, "failed",
                        f"Not read: {_clean(why, 200).rstrip('.')}.")
    unit = out.get("unit") or "°"
    cur = out.get("now") or {}
    parts = []
    if cur.get("temp") is not None:
        parts.append(_deg(cur["temp"], unit))
    if cur.get("condition"):
        parts.append(cur["condition"])
    summary = ("Now " + ", ".join(parts) + ".") if parts else "The forecast from your Home Assistant."
    lt = time.localtime(now)
    today = f"{lt.tm_year:04d}-{lt.tm_mon:02d}-{lt.tm_mday:02d}"
    y, mo, d = S._add_days(lt.tm_year, lt.tm_mon, lt.tm_mday, 1)
    tomorrow = f"{y:04d}-{mo:02d}-{d:02d}"
    days = [x for x in (out.get("days") or []) if isinstance(x, dict)]
    items = []
    for label, date in (("Today", today), ("Tomorrow", tomorrow)):
        hit = next((x for x in days if x.get("date") == date), None)
        if hit is not None:
            items.append(weather_day_line(label, hit, unit))
    if not items:
        items = [weather_day_line(x.get("date") or "?", x, unit) for x in days[:2]]
    if not items and not parts:
        return _section("weather", WEATHER_TITLE, "empty",
                        "Your Home Assistant gave no forecast.")
    return _section("weather", WEATHER_TITLE, "ok", summary, items)


def _read_weather(now: float, deps: Deps, purpose: str = "the morning briefing") -> dict:
    """One read of the owner's own Home Assistant's forecast, through the
    gate as `home_read` - the same action every Home Assistant read uses -
    and only when it lets it run without a person."""
    import jarvis_home as HOME
    p = HOME.plan_forecast()
    if p.reason_empty:
        return _section("weather", WEATHER_TITLE, "failed",
                        f"Not read: {_clean(p.reason_empty, 200).rstrip('.')}.")
    text = HOME.describe(p)
    try:
        v = deps.gate(WEATHER_ACTION, {"text": text, "for": purpose}, text)
    except Exception:
        v = None
    if getattr(v, "allowed", False) is not True:
        return _section("weather", WEATHER_TITLE, "refused",
                        "Not read: the approval gate did not let this read run.")
    return weather_section(HOME.run(p, fetch=deps.home_fetch, approved=True), now)


def weather_now(*, now: Optional[float] = None, deps: Optional[Deps] = None) -> dict:
    """"What's the weather?" - answered without the model (jarvis_quick):
    {"text", "read": ["home_read"] | []}. The same read, the same gate and
    the same words as the briefing's Weather section."""
    deps = deps or Deps()
    now = time.time() if now is None else float(now)
    src = _weather_source(deps, deps.tools_enabled())
    if src["state"] != "on":
        return {"text": WEATHER_NOT_HERE if src["state"] == "off" else WEATHER_ASKS_NOW,
                "read": []}
    # The briefing's own deadline: a Home Assistant that does not answer
    # must not hold the chat answer for its full timeouts.
    thread, box = _in_thread(_read_weather, now, deps, "\"what's the weather?\"")
    thread.join(deps.deadline)
    if thread.is_alive():
        return {"text": "Jarvis could not read the weather: your Home Assistant did not answer "
                        "in time.", "read": []}
    s = box.get("out") or _section("weather", WEATHER_TITLE, "failed",
                                   f"Not read: something went wrong ({box.get('error', 'unknown')}).")
    if s["state"] != "ok":
        return {"text": f"Jarvis could not read the weather. {s['summary']}", "read": []}
    lines = [s["summary"]] + [i + "." for i in s["items"]]
    return {"text": " ".join(lines) + " (From your own Home Assistant.)",
            "read": [WEATHER_TOOL]}


WEATHER_NOT_HERE = ("Jarvis has no weather to tell you: it comes only from your own Home "
                    "Assistant, which is not set up for Jarvis on this PC, and Jarvis looks "
                    "nothing up on the internet for it.")
WEATHER_ASKS_NOW = ("The weather was not read: your settings ask for a yes each time Jarvis "
                    "reads Home Assistant (\"What asks first\"), and a quick answer does not "
                    "raise a card for that.")


def _email_source(src: dict, deps: Deps) -> dict:
    """The email line under "What it includes", saying whether the
    senders are shown."""
    if src.get("state") != "on":
        return src
    try:
        on = bool(deps.senders_on())
    except Exception:
        on = False
    return {"state": "on", "senders": on,
            "said": (SOURCE_SENDERS if on else SOURCE_COUNT_ONLY)}


# --------------------------------------------------------------------------
#   The calendar - today's events, read-only
# --------------------------------------------------------------------------

_STAMP = re.compile(r"(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2})(\d{2})?(Z)?)?")


def event_when(raw: str) -> Optional[tuple]:
    """(date (y, m, d) by this PC's clock, "HH:MM" or None for all day) for
    an ICS DTSTART value, or None when it cannot be read.

    A time ending in Z is UTC, turned into this PC's time. A time with no Z
    ("floating", or with a TZID parameter this minimal reader does not
    follow) is taken as this PC's own time - said plainly in
    docs/JARVIS-API.md, since an event kept in another time zone shows at
    the wrong hour."""
    m = _STAMP.fullmatch(str(raw or "").strip())
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if m.group(4) is None:
        return (y, mo, d), None
    hh, mm, ss = int(m.group(4)), int(m.group(5)), int(m.group(6) or 0)
    if m.group(7):
        try:
            lt = time.localtime(_cal.timegm((y, mo, d, hh, mm, ss, 0, 0, 0)))
        except (OverflowError, ValueError):
            return None
        return (lt.tm_year, lt.tm_mon, lt.tm_mday), f"{lt.tm_hour:02d}:{lt.tm_min:02d}"
    return (y, mo, d), f"{hh:02d}:{mm:02d}"


def calendar_items(events: list, now: float) -> list:
    """Today's events as lines, all-day ones first, then by time."""
    lt = time.localtime(now)
    today = (lt.tm_year, lt.tm_mon, lt.tm_mday)
    rows = []
    for e in events or []:
        if not isinstance(e, dict):
            continue
        summary = _clean(e.get("summary") or "(no title)")
        when = event_when(e.get("start") or "")
        repeats = bool(e.get("recurring"))
        if when is None:
            rows.append(((2, "99:99"), f"{summary} (time not readable)"))
            continue
        day, hhmm = when
        if day > today:
            # Starts after today (a calendar server that sends a little
            # more than was asked for): tomorrow's, not today's.
            continue
        tail = ""
        if day != today:
            # The calendar says it is on today: a repeating event whose rule
            # jarvis_calendar could not work out (so its first date is what
            # is shown - the common rules ARE worked out, and then the date
            # is today's), or one that began earlier and is still going.
            tail = " (repeats)" if repeats else " (continues from an earlier day)"
        if hhmm is None:
            rows.append(((0, ""), f"All day: {summary}{tail}"))
        else:
            rows.append(((1, hhmm), f"{hhmm} {summary}{tail}"))
    rows.sort(key=lambda r: r[0])
    return [r[1] for r in rows]


def _read_calendar(now: float, deps: Deps, seen: Optional[dict] = None) -> dict:
    """Today's calendar, read-only. `seen` (a caller's own dict) is filled
    with the events the server returned, for the People line - the section
    itself carries only the lines, and the raw event shape is never sent to
    an app."""
    title = "Calendar"
    import jarvis_calendar as CAL
    # Today by this PC's clock, midnight to midnight: 23 or 25 hours on the
    # two days a year the clocks change, not a fixed 24.
    start, end = _today(now)
    p = CAL.plan(1, now=datetime.fromtimestamp(start, tz=timezone.utc),
                 end=datetime.fromtimestamp(end, tz=timezone.utc))
    if p.query is None:
        return _section("calendar", title, "failed",
                        "Not read: the calendar's settings on this PC need a look "
                        "(backend/README.md, the calendar).")
    text = CAL.describe(p)
    try:
        v = deps.gate(CALENDAR_ACTION, {"text": text, "for": "the morning briefing"}, text)
    except Exception:
        v = None
    if getattr(v, "allowed", False) is not True:
        return _section("calendar", title, "refused",
                        "Not read: the approval gate did not let this read run.")
    out = CAL.run(p, fetch=deps.calendar_fetch, approved=True)
    if not out.get("ok"):
        return _section("calendar", title, "failed",
                        "Not read: the calendar server did not answer.")
    events = [e for e in (out.get("events") or []) if isinstance(e, dict)]
    if seen is not None:
        seen["events"] = events
    items = calendar_items(events, now)
    if not items:
        return _section("calendar", title, "empty", "Nothing on your calendar today." + (
            " Some events may be missing: the calendar is larger than Jarvis reads at once."
            if out.get("incomplete") else ""))
    shown = items[:MAX_ITEMS]
    more = len(items) - len(shown)
    summary = _plural(len(items), "event") + " today" + ("" if not out.get("truncated")
                                                         else " (the first 50 read)")
    if out.get("incomplete"):
        # A private calendar link hands over the whole calendar; past
        # jarvis_calendar's cap the rest is not read.
        summary += (". Some may be missing: the calendar is larger than Jarvis "
                    "reads at once")
    if more > 0:
        shown.append(f"... and {more} more")
    return _section("calendar", title, "ok", summary + ".", shown)


def _people_events(events: list, now: float) -> list:
    """The events that are today's by this PC's clock, for the People line.

    The calendar read was asked for today, so this only drops what a server
    sent beyond it (tomorrow's, or one whose start cannot be read at all:
    a name is never attached to an event Jarvis cannot place in the day)."""
    lt = time.localtime(now)
    today = (lt.tm_year, lt.tm_mon, lt.tm_mday)
    kept = []
    for e in events or []:
        if not isinstance(e, dict):
            continue
        when = event_when(e.get("start") or "")
        if when is not None and when[0] <= today:
            kept.append(e)
    return kept


def _people_section(events: list, now: float, deps: Deps) -> Optional[dict]:
    """The People line, or None when nobody Jarvis knows is named in today's
    events (then the briefing is byte-for-byte what it was before Pillar 16).

    `deps.people_section` is None for the real jarvis_people_crm line, a
    callable in a test, and it never opens the memory store when a test gave
    it `lambda events, now: None`."""
    if deps.people_section is None:
        try:
            import jarvis_people_crm as CRM
            return CRM.briefing_people(_people_events(events, now), now=now)
        except Exception:
            # A backend without the module (an older PC, or a clone that has
            # not shipped it): the line is simply not there.
            return None
    try:
        return deps.people_section(_people_events(events, now), now)
    except Exception:
        return None


# --------------------------------------------------------------------------
#   Wave D-1 (2026-10-22): first-step prep, quiet threads, Pulse
#
#   Claude Duet's proactive habits, kept inside this module's contract: the
#   briefing only READS what the day's own reads already returned, plus what
#   the caller already holds. No new socket, no model, no card, no write, and
#   nothing from an email's body reaches a line, a log or an event.
# --------------------------------------------------------------------------

#: The Pulse shows the "where to look" strip only when something is wrong or
#: waiting; three at most, so the strip stays a glance.
PULSE_MAX_ANOMALIES = 3


def build_where_to_look_strip(anomalies) -> list:
    """The "Where to look today" pills: the top PULSE_MAX_ANOMALIES at most,
    in priority order, with blanks and duplicates removed.

    D-1.3 gate: NO anomalies means an EMPTY list - the strip is completely
    silent on a normal day, not a "nothing to report" line."""
    out = []
    for item in anomalies or ():
        text = str(item or "").strip()
        if text and text not in out:
            out.append(text)
        if len(out) >= PULSE_MAX_ANOMALIES:
            break
    return out


def build_meeting_prep_cards(events, *, people=None, notes=None,
                             app_locked: bool = False,
                             hide_memory_lists: bool = False,
                             max_cards: int = 5) -> list:
    """The 2-minute prep cards, each with `source_provenance`, and NONE at all
    while App lock or "Hide memory lists and chat history" is on (D-1.3 gate:
    the privacy invariant runs FIRST, before any dossier/email/reminder text
    is even assembled)."""
    locked = bool(app_locked or hide_memory_lists)
    if not locked:
        try:
            import jarvis_private_view as PV
            got = PV.effective(app_locked=app_locked,
                               hide_memory_lists=hide_memory_lists)
            locked = bool(got.get("locked") or got.get("app_locked")
                          or got.get("hide_memory_lists"))
        except Exception:
            # FAIL CLOSED: a lock state that cannot be read is treated as
            # locked. The caller's flags are not trusted as a fallback because
            # they may both be false on a surface that did not pass them.
            locked = True
    if locked:
        return []
    try:
        import jarvis_calendar as CAL
        cards = CAL.meeting_prep(events, people=people, notes=notes,
                                 max_cards=max_cards)
    except Exception:
        return []
    for card in cards:
        used = ["calendar event"]
        if card.get("people"):
            used.append("people crm")
        if card.get("notes"):
            used.append("local notes")
        card["source_provenance"] = used
    return cards

#: Titles of the two D3 sections, kept here so a test and the apps agree.
TRAVEL_TITLE = "Travel and next steps"
#: Two ordinary events at the same time (the noticing-gaps review, 2026-12-12).
CLASH_TITLE = "Calendar clashes"
PREP_TITLE = "2-minute prep"
QUIET_TITLE = "Quiet threads"


def _calendar_duet(events: list, now: float, deps: Deps) -> tuple:
    """`(warnings, prep_cards)` from today's OWN calendar read.

    Both come from jarvis_calendar's pure functions over the events the
    calendar read already returned. A missing module (an older PC) yields
    nothing rather than an error: the briefing is never worse for a new line.
    """
    if not events:
        return [], []
    try:
        import jarvis_calendar as CAL
        warnings = CAL.detect_travel_and_flight_collisions(events)
        cards = build_meeting_prep_cards(
            events, people=deps.prep_people, notes=deps.prep_notes,
            app_locked=bool(getattr(deps, "app_locked", False)),
            hide_memory_lists=bool(getattr(deps, "hide_memory_lists", False)))
    except Exception:
        return [], []
    return warnings, cards


def _double_bookings(events: list, now: float) -> list:
    """Today's double bookings that are not over yet, from the SAME calendar
    read (no new request). A missing function (an older calendar module)
    yields nothing: the briefing is never worse for a new line."""
    if not events:
        return []
    try:
        import jarvis_calendar as CAL
        return list(CAL.detect_double_bookings(events, now=now) or [])
    except Exception:
        return []


def _clash_section(rows: list) -> Optional[dict]:
    rows = [r for r in rows or () if isinstance(r, dict) and r.get("said")]
    if not rows:
        return None
    return _section("clashes", CLASH_TITLE, "ok",
                    _plural(len(rows), "pair") + " of events overlap today.",
                    [str(r["said"]) for r in rows[:MAX_ITEMS]])


def _travel_section(warnings: list) -> Optional[dict]:
    rows = [w for w in warnings or () if isinstance(w, dict) and w.get("said")]
    if not rows:
        return None
    return _section("travel", TRAVEL_TITLE, "ok",
                    _plural(len(rows), "timing warning") + " on today's calendar.",
                    [str(w["said"]) for w in rows[:MAX_ITEMS]])


def _prep_section(cards: list) -> Optional[dict]:
    rows = [c for c in cards or () if isinstance(c, dict)]
    if not rows:
        return None
    items = []
    for c in rows[:MAX_ITEMS]:
        line = str(c.get("said") or c.get("summary") or "meeting")
        sources = [str(x) for x in (c.get("source_provenance") or ()) if x]
        if sources:
            line += " (from: " + ", ".join(sources) + ")"
        items.append(line)
    missing = sorted({m for c in rows for m in (c.get("missing") or ())})
    summary = _plural(len(rows), "meeting") + " has a 2-minute prep."
    if missing:
        summary += " Not read for it: " + ", ".join(missing) + "."
    return _section("prep", PREP_TITLE, "ok", summary, items)


def _quiet_thread_rows(deps: Deps) -> list:
    """The caller's rows, or [] when no quiet-thread read is wired. Never
    raises: a broken provider means the line is absent, not a wrong count."""
    if deps.quiet_threads is None:
        return []
    try:
        rows = deps.quiet_threads() or []
    except Exception:
        return []
    return [r for r in rows if isinstance(r, dict)]


def _quiet_section(rows: list) -> Optional[dict]:
    if not rows:
        return None
    import jarvis_email as MAIL
    items = [str(r.get("said") or "") for r in rows if r.get("said")][:MAX_ITEMS]
    return _section("quiet", QUIET_TITLE, "ok",
                    MAIL.quiet_threads_line(rows) or _plural(len(rows), "quiet thread"),
                    items)


def _pulse_extras(deps: Deps) -> Optional[dict]:
    if deps.pulse_sources is None:
        return None
    try:
        got = deps.pulse_sources() or {}
    except Exception:
        return None
    return got if isinstance(got, dict) else None


def pulse_from(*, sections: list, warnings: list, quiet_rows: list, approvals: int,
               extras: Optional[dict], deps: Deps) -> dict:
    """The Daily Pulse: a few lines of what today holds, and the TOP 1-3
    "where to look" items only. Pure; every input is something a caller
    already read.

    Honesty rules, and they are the whole point:
    * a source nobody read is listed in `not_checked`, never shown as "0";
    * a source that WAS read and had nothing to say is not "not checked" - the
      provider names it in `extras["checked"]`;
    * the strip is capped at PULSE_MAX_ANOMALIES and sorted by how much a
      decision matters (a flight collision before a waiting card);
    * a normal day produces no strip at all - `where_to_look` is empty."""
    lines, not_checked = [], []
    by_key = {s.get("key"): s for s in sections or () if isinstance(s, dict)}
    for key in ("today", "todo"):
        s = by_key.get(key)
        if s and s.get("summary"):
            lines.append(str(s["summary"]))
    if approvals:
        lines.append(_plural(approvals, "approval card") +
                     (" is" if approvals == 1 else " are") +
                     " waiting for your yes or no.")
    extras = extras or {}
    checked = {str(k) for k in (extras.get("checked") or ()) if isinstance(k, str)}
    for key, label in (("money", "Money"), ("study", "Study"), ("pc", "PC health")):
        if extras.get(key):
            lines.append(f"{label}: {str(extras[key]).strip()}")
    if deps.quiet_threads is None and not quiet_rows:
        not_checked.append("quiet email threads")
    for key, label in (("money", "money and subscriptions"),
                       ("study", "study decks"),
                       ("pc", "PC and GPU health")):
        if not extras.get(key) and key not in checked:
            not_checked.append(label)
    anomalies = []
    for w in warnings or ():
        if isinstance(w, dict) and w.get("said"):
            anomalies.append(str(w["said"]))
            break
    waiting_you = sum(1 for r in quiet_rows or () if r.get("kind") == "waiting_on_you")
    if waiting_you:
        anomalies.append(_plural(waiting_you, "message from someone") +
                         " waiting on your reply.")
    today_sec = by_key.get("today") or {}
    if today_sec.get("state") == "ok" and (today_sec.get("items") or []):
        anomalies.append(_plural(len(today_sec.get("items") or []), "thing") +
                         " still to come today.")
    if approvals:
        anomalies.append(_plural(approvals, "approval card") +
                         (" is" if approvals == 1 else " are") + " waiting.")
    for one in extras.get("anomalies") or ():
        if str(one).strip():
            anomalies.append(str(one).strip())
    return {
        "lines": lines,
        "where_to_look": build_where_to_look_strip(anomalies),
        "not_checked": not_checked,
    }


def sender_line(names: list, count: int, looked_at: int) -> str:
    """"From Alex, Your Bank and GitHub" - or, when there are more unread
    emails than were looked at, "The newest 5 are from ...". "" for none."""
    names = [n for n in (names or []) if n]
    if not names:
        return ""
    if count > looked_at:
        return f"The newest {looked_at} are from {_join(names)}"
    return f"From {_join(names)}"


def _mail_accounts() -> tuple:
    """(accounts module, rules module, the accounts), or (None, None, [])."""
    try:
        import jarvis_mail_accounts as ACC
        import jarvis_mail_rules as RULES
        return ACC, RULES, ACC.accounts()
    except Exception:                       # noqa: BLE001 - one account, as before
        return None, None, []


def _read_one_account(deps: Deps, purpose: str, account, label: str) -> tuple:
    """(state, how many unread, lines) for one account. An account with email
    rules is read more fully (sender, subject, short preview of the newest 25),
    because a rule cannot be judged from a From line."""
    import jarvis_email as MAIL
    _ACC, RULES, _listed = _mail_accounts()
    ruled = bool(RULES.rules_for(account.id))
    p = MAIL.plan(MAIL._MAX_MESSAGES if ruled else 1, unread_only=True,
                  account="" if account.id == "main" else account.id)
    if not p.configured:
        return "failed", 0, [f"{label}not read - its settings on this PC need a look."]
    try:
        with_senders = bool(deps.senders_on())
    except Exception:
        with_senders = False
    where = (f"the \"{p.mailbox}\" mailbox of your {account.name} account on "
             f"{p.host}:{p.port} for {purpose}: search UNSEEN")
    if ruled:
        text = (f"Jarvis would like to count the unread messages in {where}, then read the "
                f"sender, subject and a short preview of up to {p.limit} of them so your "
                "email rules can be applied (with PEEK, so nothing is marked as read). The "
                "AI model on this PC sorts them.")
    elif with_senders:
        text = (f"Jarvis would like to count the unread messages in {where}, then read the "
                f"From line only of the newest {SENDERS_MAX} (with PEEK, so nothing is "
                "marked as read) - no subject or text is read.")
    else:
        text = (f"Jarvis would like to count the unread messages in {where}, the number "
                "only - no sender, subject or text is read.")
    try:
        v = deps.gate(EMAIL_ACTION, {"text": text, "for": purpose}, text)
    except Exception:
        v = None
    if getattr(v, "allowed", False) is not True:
        return "refused", 0, [f"{label}not read - the approval gate did not let this run."]
    if with_senders and not ruled:
        out = MAIL.senders(p, fetch=deps.email_senders, approved=True, newest=SENDERS_MAX)
    else:
        out = MAIL.count(p, search=deps.email_search, approved=True)
    if not out.get("ok"):
        return "failed", 0, [f"{label}not read - the mail server did not answer."]
    n = int(out.get("count") or 0)
    if n == 0:
        return "ok", 0, [f"{label}no unread email."]
    names, looked, said = out.get("senders") or [], int(out.get("looked_at") or 0), ""
    if ruled:
        got = MAIL.run(p, fetch_messages=deps.email_fetch, approved=True)
        if got.get("ok"):
            sorted_ = RULES.apply(account.id, got.get("messages") or [], judge=deps.email_judge)
            said = RULES.left_out_words(sorted_["hidden"], sorted_["unsorted"])
            looked = len(got.get("messages") or [])
            names = []
            for m in sorted_["kept"]:
                name = MAIL.sender_name(("From: " + str(m.get("from") or "")).encode("utf-8"))
                if name and name not in names:
                    names.append(name)
            names = names[:SENDERS_MAX]
        else:
            said = "I could not read them to apply your email rules."
    line = label + _plural(n, "unread email") + "."
    if with_senders and names:
        clean = [_clean(x, MAIL._MAX_SENDER_CHARS) for x in names if isinstance(x, str)]
        who = (f"Shown: {_join(clean)}" if ruled else sender_line(clean, n, looked))
        line += f" {who}."
    if said:
        line += f" {said}"
    return "ok", n, [line]


def _read_email(deps: Deps, purpose: str = "the morning briefing") -> dict:
    """`purpose` names what asked, in the gate's words ("What did I miss?"
    passes its own), so a notify-tier notice says the right thing."""
    title = "Email"
    import jarvis_email as MAIL
    _ACC, RULES, listed = _mail_accounts()
    if len(listed) > 1 or (listed and RULES.rules_for(listed[0].id)):
        items, total, states = [], 0, []
        for account in listed:
            label = f"{account.name.capitalize()}: " if len(listed) > 1 else ""
            state, n, lines = _read_one_account(deps, purpose, account, label)
            states.append(state)
            total += n
            items += lines
        if "ok" not in states:
            return _section("email", title, states[0], "Not read.", items)
        summary = "No unread email." if total == 0 else _plural(total, "unread email") + "."
        if any(s != "ok" for s in states):
            summary += " Not every account could be read."
        return _section("email", title, "ok", summary, items)
    p = MAIL.plan(1, unread_only=True)
    if not p.configured:
        return _section("email", title, "failed", "Not read: email's settings on this PC "
                                                  "need a look.")
    try:
        with_senders = bool(deps.senders_on())
    except Exception:
        with_senders = False
    where = ("the \"" + p.mailbox + "\" mailbox on " + p.host + ":" + str(p.port)
             + " for " + purpose + ": one connection, search UNSEEN")
    if with_senders:
        text = ("Jarvis would like to count the unread messages in " + where
                + ", then read the From line only of the newest " + str(SENDERS_MAX)
                + " (with PEEK, so nothing is marked as read) - no subject or text is read.")
    else:
        text = ("Jarvis would like to count the unread messages in " + where
                + ", the number only - no sender, subject or text is read.")
    try:
        v = deps.gate(EMAIL_ACTION, {"text": text, "for": purpose}, text)
    except Exception:
        v = None
    if getattr(v, "allowed", False) is not True:
        return _section("email", title, "refused",
                        "Not read: the approval gate did not let this read run.")
    if with_senders:
        out = MAIL.senders(p, fetch=deps.email_senders, approved=True, newest=SENDERS_MAX)
    else:
        out = MAIL.count(p, search=deps.email_search, approved=True)
    if not out.get("ok"):
        return _section("email", title, "failed", "Not read: the mail server did not answer.")
    n = int(out.get("count") or 0)
    items = []
    if with_senders and n > 0:
        # Outside text: each name is tidied again here (control characters,
        # length), on top of jarvis_email's own tidying.
        names = [_clean(x, MAIL._MAX_SENDER_CHARS) for x in (out.get("senders") or [])
                 if isinstance(x, str)]
        line = sender_line(names, n, int(out.get("looked_at") or 0))
        if line:
            items.append(line)
    return _section("email", title, "ok",
                    "No unread email." if n == 0 else _plural(n, "unread email") + ".", items)


BILLS_TITLE = "Bills"


def _read_bills(deps: Deps) -> dict:
    """Unread mail that looks like a bill (2026-12-11, the owner's choice
    "spot them in your mail"). Only run while the What changed part is on.
    Subjects are matched in code and never shown; a line is "Sender: label"."""
    import jarvis_email as MAIL
    p = MAIL.plan(1, unread_only=True)
    if not p.configured:
        return _section("bills", BILLS_TITLE, "failed", "Not read: email's settings on "
                                                        "this PC need a look.")
    text = ("Jarvis would like to look for bills in the \"" + p.mailbox + "\" mailbox on "
            + p.host + ":" + str(p.port) + " for the morning briefing: one connection, "
            "read the From and Subject lines only of the newest 20 unread messages "
            "(with PEEK, so nothing is marked as read). The subject is only matched "
            "against words like \"bill\" and \"due\" on this PC and is never shown or kept.")
    try:
        v = deps.gate(EMAIL_ACTION, {"text": text, "for": "the morning briefing"}, text)
    except Exception:
        v = None
    if getattr(v, "allowed", False) is not True:
        return _section("bills", BILLS_TITLE, "refused",
                        "Not read: the approval gate did not let this read run.")
    out = MAIL.bill_lines(p, fetch=deps.email_bills, approved=True)
    if not out.get("ok"):
        return _section("bills", BILLS_TITLE, "failed",
                        "Not read: the mail server did not answer.")
    lines = [_clean(x, MAIL._MAX_SENDER_CHARS + 20) for x in (out.get("lines") or [])
             if isinstance(x, str)]
    if not lines:
        return _section("bills", BILLS_TITLE, "empty",
                        "No bills spotted in your unread email.")
    return _section("bills", BILLS_TITLE, "ok",
                    _plural(len(lines), "bill") + " in your unread email.", lines)


#: Words in a sender's name too common to tie a bill to a reminder by
#: themselves ("Your Bank" must not match a reminder about another bank).
_NAME_FILLER = frozenset({
    "your", "bank", "bill", "bills", "billing", "team", "service", "services",
    "payment", "payments", "account", "accounts", "online", "customer", "support",
    "noreply", "no-reply", "the", "and", "inc", "llc", "ltd", "company", "group",
    "card", "cards", "notifications", "alerts", "statement", "statements"})
#: What a bill line with no matching reminder or to-do gains.
NO_REMINDER = " - no reminder set"


def _bill_sender(line: str) -> str:
    """The sender half of a "Sender: label" bill line."""
    name, sep, _ = str(line or "").rpartition(": ")
    return name.strip() if sep else ""


def _name_matches(name: str, texts: list) -> bool:
    """Is this sender named in any of the owner's own reminder or to-do texts?
    The whole name anywhere, or one telling word of it (four letters or more,
    not a filler word) as a whole word. Case is ignored. Nothing is guessed
    beyond that: "PSE" for "Puget Sound Energy" is not a match, so the line
    says "no reminder set" and the owner, who knows, can ignore it."""
    want = name.casefold().strip()
    if not want:
        return True                    # nothing to match on: say nothing
    words = [w for w in re.findall(r"[a-z0-9][a-z0-9'&-]*", want)
             if len(w) >= 4 and w not in _NAME_FILLER]
    for text in texts:
        t = str(text or "").casefold()
        if want in t:
            return True
        if any(re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", t)
               for w in words):
            return True
    return False


def bills_reminder_gaps(section: dict, sched) -> dict:
    """The Bills section with each bill that has NO reminder or to-do marked.

    A gap the review of 2026-12-12 found: the briefing spotted a bill in the
    mail but never said whether anything would remind the owner to pay it.
    This reads only the owner's own scheduler rows (active reminders, alarms
    and to-dos, every list) - no new read of the mail, nothing sent anywhere,
    nothing changed. A section that is not "ok", or a scheduler that cannot be
    read, comes back exactly as it was: no line is better than a wrong one."""
    if not isinstance(section, dict) or section.get("state") != "ok":
        return section
    try:
        texts = [str(j.get("text") or "") for j in (sched.listed() or [])
                 if j.get("kind") in ("reminder", "alarm") and j.get("state") == "active"]
        texts += [str(t.get("text") or "") for t in (sched.todos() or [])]
    except Exception:
        return section
    items, missing = [], 0
    for line in section.get("items") or []:
        name = _bill_sender(line)
        if name and not _name_matches(name, texts):
            missing += 1
            items.append(str(line) + NO_REMINDER)
        else:
            items.append(line)
    if not missing:
        return section
    out = dict(section)
    out["items"] = items
    out["summary"] = (str(section.get("summary") or "").rstrip() + " "
                      + ("It has" if len(items) == 1 else
                         ("1 has" if missing == 1 else f"{missing} have"))
                      + " no reminder set.")
    return out


def _in_thread(fn, *args) -> tuple:
    box: dict = {}

    def work():
        try:
            box["out"] = fn(*args)
        except Exception as exc:
            box["error"] = type(exc).__name__
    t = threading.Thread(target=work, name="jarvis-briefing-read", daemon=True)
    t.start()
    return t, box


# --------------------------------------------------------------------------
#   The parts read from this PC
# --------------------------------------------------------------------------

def _today_section(sched, now: float) -> dict:
    _, end = _today(now)
    rows = []
    kinds = {"alarm": 0, "reminder": 0, "timer": 0}
    for j in sched.listed():
        k = j.get("kind")
        if k not in kinds or j.get("state") != "active":
            continue
        due = j.get("due")
        if not isinstance(due, (int, float)) or due >= end or due < now - 60:
            continue
        kinds[k] += 1
        words = _clean(j.get("text") or "")
        again = " (repeats)" if j.get("repeats") else ""
        if k == "timer":
            name = f"{words} timer" if words else "Timer"
            line = f"{name} - {S.length_words(max(0.0, due - now))} left"
        elif k == "alarm":
            line = f"{S.clock(due)} alarm" + (f": {words}" if words else "") + again
        else:
            line = f"{S.clock(due)} {words or 'reminder'}{again}"
        rows.append((due, line))
    rows.sort(key=lambda r: r[0])
    parts = [_plural(n, k) for k, n in kinds.items() if n]
    if not parts:
        return _section("today", "Today", "empty", "Nothing else set for today.")
    items = [r[1] for r in rows[:MAX_ITEMS]]
    if len(rows) > MAX_ITEMS:
        items.append(f"... and {len(rows) - MAX_ITEMS} more")
    return _section("today", "Today", "ok", _join(parts) + " still to come today.", items)


#: A to-do with no date that has waited this long is worth one plain line
#: (the noticing-gaps review, 2026-12-12): it is either done, dropped or
#: needs a day.
STALE_TODO_DAYS = 14


def stale_todos(todos: list, now: float, days: float = STALE_TODO_DAYS) -> list:
    """Active to-dos with no due date, added at least `days` ago. The owner's
    own rows only; a paused one is left out (the owner already parked it)."""
    out = []
    for t in todos or []:
        if t.get("due") is not None or t.get("state") not in (None, "active"):
            continue
        made = t.get("created")
        if isinstance(made, (int, float)) and made > 0 and now - made >= days * 86400:
            out.append(t)
    return out


def _todo_section(sched, now: float) -> dict:
    # The to-do list itself; a named list ("shopping") is one line with its
    # count (2026-09-25).
    todos = [t for t in sched.todos() if not t.get("list")]
    try:
        named = list(sched.lists()) if hasattr(sched, "lists") else []
    except Exception:
        named = []
    items = []
    for t in todos[:MAX_TODO_ITEMS]:
        line = _clean(t.get("text") or "")
        due = t.get("due")
        if isinstance(due, (int, float)):
            line += f" (due {S.when_words(due, now)})"
        items.append(line)
    if len(todos) > MAX_TODO_ITEMS:
        items.append(f"... and {len(todos) - MAX_TODO_ITEMS} more")
    for lst in named:
        items.append(f"{_clean(lst.get('title') or '')}: {_plural(int(lst.get('open') or 0), 'item')}")
    summary = (_plural(len(todos), "open item") + ".") if todos else "Nothing on your to-do list."
    old_ones = len(stale_todos(todos, now))
    if old_ones:
        summary += (" It has" if len(todos) == 1 else
                    (" 1 has" if old_ones == 1 else f" {old_ones} have"))
        summary += f" waited over {STALE_TODO_DAYS // 7} weeks with no date."
    if named:
        summary += (" 1 other list has items." if len(named) == 1
                    else f" {len(named)} other lists have items.")
    if not todos and not named:
        return _section("todo", "To-do list", "empty", summary)
    return _section("todo", "To-do list", "ok", summary, items)


def _lessons_section(now: float) -> Optional[dict]:
    """"Lessons from your corrections" (jarvis_learn_mistakes, 2026-12-14): how
    many new playbook lessons wait for the owner's Keep, and what last night's
    automatic check found. Counts only, never the lessons' words. None when
    there is nothing to say or the module is missing."""
    try:
        import jarvis_learn_mistakes as LM
        got = LM.briefing_section(now)
    except Exception:
        return None
    if not got:
        return None
    return _section(got["key"], got["title"], "ok", got["summary"], got["items"])


MAX_GOAL_ITEMS = 3


def _overnight_section(now: float) -> Optional[dict]:
    """"Overnight results" (jarvis_overnight, 2026-12-15): how many answers came back
    from overnight research since the owner last looked, and the questions, numbered
    as "read overnight result N" reads them. Never the answers' words. None when
    nothing new came back or the module is missing."""
    try:
        import jarvis_overnight as ON
        got = ON.briefing_section(now)
    except Exception:                       # noqa: BLE001 - absent or unreadable: left out
        return None
    if not got:
        return None
    return _section(got["key"], got["title"], "ok", _clean(got["summary"], 400),
                    [_clean(x) for x in got["items"]])


def _goals_section(now: float, cal_lines: Optional[list] = None,
                   todo_lines: Optional[list] = None) -> Optional[dict]:
    """The owner's own active goals, each with its next step, and a plain
    notice when one has not moved for two weeks (2026-12-08). Reads goals.db
    only: no model, no network, no card, nothing learned, nothing acted on. No
    section at all when there are no active goals or the read fails, so a
    briefing never fails on this. With the "goals and your day" part on
    (2026-12-10), each line also says whether today's calendar or the to-do
    list already mentions that goal's next step."""
    try:
        import jarvis_goals
        rows = jarvis_goals.get().brief_lines(now, MAX_GOAL_ITEMS + 1)
    except Exception:
        return None
    if not rows:
        return None
    link = goal_links_on() and cal_lines is not None and todo_lines is not None
    items = []
    for r in rows[:MAX_GOAL_ITEMS]:
        line = _clean(r["line"], 240)
        if link:
            line = _clean(line + " " + goal_link_note(r, cal_lines, todo_lines), 360)
        items.append(line)
    if len(rows) > MAX_GOAL_ITEMS:
        items.append("... and more on the Goals screen")
    stalled = sum(1 for r in rows if r.get("stalled_days"))
    summary = _plural(len(rows), "active goal") + "."
    if stalled:
        summary += f" {stalled} with no movement lately."
    return _section("goals", "Goals", "ok", summary, items)


def _habit_offers_section(now: float) -> Optional[dict]:
    """"Ideas from your habits" (jarvis_habit_offers.py, 2026-12-14): an open
    offer to make something the owner keeps asking for a default, with the
    sentence to answer it. None when there is none or the module is absent -
    so the briefing is exactly as before."""
    try:
        import jarvis_habit_offers as HO
        sec = HO.briefing_section(now)
    except Exception:                       # noqa: BLE001 - absent or unreadable: left out
        return None
    if not isinstance(sec, dict):
        return None
    return _section("habit_offers", sec.get("title") or "Ideas from your habits", "ok",
                    _clean(sec.get("summary") or "", 400),
                    [_clean(x) for x in (sec.get("items") or [])])


def _learned_week_section(now: float) -> Optional[dict]:
    """"Learned this week" (jarvis_learned_week.py, 2026-12-14): once a week, on
    the day the owner chose, what Atlas learned about him in the last seven
    days, with the sentence that keeps or forgets each. None on every other
    day, when it is switched off, when nothing is new, or when the module is
    absent - so the briefing is exactly as before."""
    try:
        import jarvis_learned_week as LW
        sec = LW.briefing_section(now)
    except Exception:                       # noqa: BLE001 - absent or unreadable: left out
        return None
    if not isinstance(sec, dict):
        return None
    return _section("learned_week", LW.TITLE, "ok", _clean(sec.get("summary") or "", 400),
                    [_clean(x) for x in (sec.get("items") or [])])


def _ai_news_section(now: float) -> Optional[dict]:
    """"AI news" (jarvis_ai_news.py, 2026-12-21): the weekly round-up on the
    owner's chosen day and any new big story, from sources the owner approved.
    None when it is off (the default), when nothing is due, or when the module
    is absent - so the briefing is exactly as before."""
    try:
        import jarvis_ai_news as AN
        sec = AN.briefing_section(now)
    except Exception:                       # noqa: BLE001 - absent or unreadable: left out
        return None
    if not isinstance(sec, dict):
        return None
    return _section("ai_news", AN.TITLE, "ok", _clean(sec.get("summary") or "", 400),
                    [_clean(x, 300) for x in (sec.get("items") or [])])


def _approvals_section(deps: Deps) -> dict:
    n = deps.pending_count()
    if n is None:
        return _section("approvals", "Approvals", "failed",
                        "Could not count the approval cards.")
    if n == 0:
        return _section("approvals", "Approvals", "empty", "No approval cards waiting.")
    return _section("approvals", "Approvals", "ok",
                    ("1 card is" if n == 1 else f"{n} cards are")
                    + " waiting for your yes or no. Open Jarvis to answer.")


def _read_news(deps: Deps) -> dict:
    """jarvis_news.read_news()'s section - already the same
    {"key", "title", "state", "summary", "items"} shape _section() makes,
    so it is used as-is (I49, 2026-09-27)."""
    if deps.news_read is not None:
        return deps.news_read()
    import jarvis_news as NEWS
    return NEWS.read_news()


# --------------------------------------------------------------------------
#   Putting it together
# --------------------------------------------------------------------------

def render(b: dict) -> str:
    """The briefing as plain lines - the chat answer and the apps' text."""
    lines = [b["heading"]]
    if b.get("missed"):
        lines.append(f"(Due {b['missed'].replace('missed at ', 'at ')} - the PC was off or "
                     f"asleep, so it is late.)")
    for s in b["sections"]:
        lines.append(f"{s['title']}: {s['summary']}")
        lines.extend(f"- {i}" for i in s["items"])
    pulse = b.get("pulse") or {}
    if pulse.get("where_to_look"):
        lines.append("Where to look today: " + " | ".join(pulse["where_to_look"]))
    for line in pulse.get("lines") or ():
        lines.append("Pulse: " + str(line))
    if b.get("source") != "missed":
        lines.append(b.get("outside_line") or OUTSIDE_LINE)
    for n in b.get("not_included") or []:
        lines.append(n)
    return "\n".join(lines)


def build(*, sched=None, now: Optional[float] = None, deps: Optional[Deps] = None,
          source: str = "now", job: Optional[str] = None, missed: str = "") -> dict:
    """One briefing. Reads only; acts on nothing; opens a socket only for
    the calendar and email reads, and only as their own settings allow."""
    deps = deps or Deps()
    sched = sched or S.get()
    if now is None:
        # The scheduler's own clock (the real time on the PC; a test's clock
        # in the tests), so "today" is the day the briefing went off for.
        clock = getattr(sched, "now", None)
        now = clock() if callable(clock) else time.time()
    src = sources(deps)
    started = time.time()
    reads = {}
    cal_seen: dict = {}
    if src["calendar"]["state"] == "on":
        reads["calendar"] = _in_thread(_read_calendar, now, deps, cal_seen)
    if src["email"]["state"] == "on":
        reads["email"] = _in_thread(_read_email, deps)
        if changes_on():
            reads["bills"] = _in_thread(_read_bills, deps)
    if src["weather"]["state"] == "on":
        reads["weather"] = _in_thread(_read_weather, now, deps)
    if src["news"]["state"] == "on":
        reads["news"] = _in_thread(_read_news, deps)
    if _signals_wanted():
        reads["signals"] = _in_thread(_read_signals, deps)
    sections = []
    not_included = []
    if src["calendar"]["state"] != "on":
        not_included.append(src["calendar"]["said"])
    if src["email"]["state"] != "on" and src["email"]["state"] != "off":
        not_included.append(src["email"]["said"])
    # Weather and news left out because they would need a person: said,
    # like the calendar's. Not set up at all: the last line
    # (OUTSIDE_LINE/NEWS_LINE/WEATHER_LINE) says so.
    if src["weather"]["state"] == "asks":
        not_included.append(src["weather"]["said"])
    if src["news"]["state"] == "asks":
        not_included.append(src["news"]["said"])
    today = _today_section(sched, now)
    todo = _todo_section(sched, now)
    approvals = _approvals_section(deps)
    got = {}
    for key, (thread, box) in reads.items():
        thread.join(max(0.0, deps.deadline - (time.time() - started)))
        title = {"calendar": "Calendar", "weather": WEATHER_TITLE, "news": "News feeds",
                 "signals": SIGNALS_TITLE, "bills": BILLS_TITLE}.get(
            key, "Email")
        if thread.is_alive():
            got[key] = _section(key, title, "slow", "Not read: it did not answer in time.")
        elif "out" in box:
            got[key] = box["out"]
        else:
            got[key] = _section(key, title, "failed", "Not read: something went wrong "
                                                      f"({box.get('error', 'unknown')}).")
    if "weather" in got:
        sections.append(got["weather"])
    if "signals" in got:
        sections.append(got["signals"])
    if "calendar" in got:
        sections.append(got["calendar"])
        # The People line (Pillar 16): today's events that name someone
        # Jarvis already knows. It adds no read of its own - the raw events
        # are this same calendar read's answer - and the apps already blank
        # its items while the private lists are hidden.
        people = _people_section(cal_seen.get("events") or [], now, deps)
        if people is not None:
            sections.append(people)
        warnings, prep_cards = _calendar_duet(cal_seen.get("events") or [], now, deps)
        travel = _travel_section(warnings)
        if travel is not None:
            sections.append(travel)
        clashes = _double_bookings(cal_seen.get("events") or [], now)
        clash = _clash_section(clashes)
        if clash is not None:
            sections.append(clash)
            # The Pulse names the first timing warning; a double booking is
            # one, after any travel clash (a flight outranks a meeting).
            warnings = list(warnings) + clashes
        prep = _prep_section(prep_cards)
        if prep is not None:
            sections.append(prep)
    else:
        warnings, prep_cards = [], []
    sections.extend([today, todo])
    goal_cal, goal_todo = None, None
    if goal_links_on():
        # Only when the part is on: today's calendar lines (the same read the
        # Calendar section already made) and the open to-do lines.
        if "calendar" in got and got["calendar"].get("state") == "ok":
            goal_cal = [str(x) for x in (got["calendar"].get("items") or [])]
        try:
            goal_todo = [str(t.get("text") or "") for t in sched.todos()
                         if not t.get("list")]
        except Exception:
            goal_todo = None
    goals_sec = _goals_section(now, goal_cal, goal_todo)
    if goals_sec is not None:
        sections.append(goals_sec)
    offers = _habit_offers_section(now)
    if offers is not None:
        sections.append(offers)
    learned = _learned_week_section(now)
    if learned is not None:
        sections.append(learned)
    ai_news = _ai_news_section(now)
    if ai_news is not None:
        sections.append(ai_news)
    overnight = _overnight_section(now)
    if overnight is not None:
        sections.append(overnight)
    sections.append(approvals)
    if "email" in got:
        sections.append(got["email"])
    if "bills" in got:
        sections.append(bills_reminder_gaps(got["bills"], sched))
    if "news" in got:
        sections.append(got["news"])
    quiet_rows = _quiet_thread_rows(deps)
    quiet = _quiet_section(quiet_rows)
    if quiet is not None:
        sections.append(quiet)
    lessons = _lessons_section(now)
    if lessons is not None:
        sections.append(lessons)
    approvals_n = 0
    for s in sections:
        if s.get("key") == "approvals" and s.get("state") == "ok":
            # The section's own summary carries the count; the Pulse uses the
            # same read's number rather than asking the gate a second time.
            for n in range(0, 10000):
                if f"{n} card" in str(s.get("summary") or ""):
                    approvals_n = n
                    break
                if f"{n} cards" in str(s.get("summary") or ""):
                    approvals_n = n
                    break
    extras = _pulse_extras(deps)
    pulse = pulse_from(sections=sections, warnings=warnings,
                       quiet_rows=quiet_rows, approvals=approvals_n,
                       extras=extras, deps=deps)
    changed = _changes_section(sections, now)
    if changed is not None:
        sections.insert(0, changed)
    b = {
        "id": "b" + uuid.uuid4().hex[:10],
        "made": now,
        "date": _date_words(now),
        "heading": f"Your briefing for {_date_words(now)}, made at {S.clock(now)}.",
        "source": source,
        "job": job,
        "missed": missed,
        "late": bool(missed),
        "private": True,
        "sections": sections,
        "not_included": not_included,
        # Outside text in the lines (calendar titles come from the calendar
        # server): a chat answer that quotes them marks the conversation as
        # having read outside text, like the calendar tool would.
        # The same for the email senders (a From line says whatever its
        # sender wrote), under the email tool's name.
        "read": ([CALENDAR_ACTION] if any(s["key"] == "calendar" and s["items"]
                                          for s in sections) else [])
        + ([EMAIL_TOOL] if any(s["key"] in ("email", "bills") and s["items"]
                               for s in sections) else [])
        # The forecast is outside text too (the feasibility audit's I75
        # guardrail): Home Assistant says whatever its weather device says.
        + ([WEATHER_TOOL] if any(s["key"] in ("weather", "signals") and s["state"] == "ok"
                                 for s in sections) else [])
        # A headline is outside text too (I49, 2026-09-27): a feed can say
        # anything, exactly like a calendar title.
        + ([NEWS_TOOL] if any(s["key"] in ("news", "ai_news") and s["items"]
                              for s in sections) else []),
        # The last line, from this PC (both apps show it; an older PC sends
        # none and the apps show their own copy of OUTSIDE_LINE, unchanged,
        # since it describes a PC from before news feeds existed).
        "outside_line": _outside_line(src["weather"]["state"] == "on",
                                      src["news"]["state"] == "on"),
        "lock_screen": LOCK_SCREEN,
        "pulse": pulse,
    }
    b["text"] = render(b)
    return b


# --------------------------------------------------------------------------
#   "What did I miss?" - the same builder, since the owner last looked
# --------------------------------------------------------------------------

_SEEN: dict = {"at": None}
_SEEN_LOCK = threading.Lock()


def touch(now: Optional[float] = None) -> Optional[float]:
    """The owner is here: a chat message from either app (jarvis_quick's
    answer_turn calls this for every one), or "What did I miss?" asked in
    an app. Returns the time before this one - "when you last looked" - or
    None when this process has seen none (Jarvis restarted since). In
    memory only; the time, never the words."""
    now = time.time() if now is None else float(now)
    with _SEEN_LOCK:
        before = _SEEN["at"]
        _SEEN["at"] = now
    return before


def _forget_seen() -> None:
    """For the tests."""
    with _SEEN_LOCK:
        _SEEN["at"] = None


def _since_words(t: float, now: float) -> str:
    """'14:05 today', '22:10 yesterday', '09:00 on Wednesday 23 September'."""
    a, b = time.localtime(now), time.localtime(t)
    if (a.tm_year, a.tm_mon, a.tm_mday) == (b.tm_year, b.tm_mon, b.tm_mday):
        return f"{S.clock(t)} today"
    if S._add_days(b.tm_year, b.tm_mon, b.tm_mday, 1) == (a.tm_year, a.tm_mon, a.tm_mday):
        return f"{S.clock(t)} yesterday"
    return f"{S.clock(t)} on {_date_words(t)}"


def _went_off_line(j: dict) -> str:
    at = j.get("went_off_at") or ""
    kind = j.get("kind")
    words = _clean(j.get("text") or "")
    if kind == "timer":
        line = f"{at} " + (f"{words} timer" if words else "Timer") + " done"
    elif kind == "alarm":
        line = f"{at} alarm" + (f": {words}" if words else "")
    elif kind == "reminder":
        line = f"{at} {words or 'reminder'}"
    elif kind == "todo":
        line = f"{at} to-do due: {words}"
    else:
        k = S.KINDS.get(kind)
        line = f"{at} {k.noun if k is not None else kind}"
    if j.get("late"):
        line += " (late - the PC was off or asleep)"
    return line


def _went_off_section(sched, since: float, now: float) -> dict:
    try:
        went = sched.fired_since(since, now)
    except Exception:
        return _section("went_off", "Went off", "failed", "Could not read what went off.")
    if not went:
        return _section("went_off", "Went off", "empty", "Nothing went off.")
    counts: dict = {}
    for j in went:
        k = S.KINDS.get(j.get("kind"))
        noun = k.noun if k is not None else str(j.get("kind"))
        counts[noun] = counts.get(noun, 0) + 1
    parts = [_plural(n, noun) for noun, n in counts.items()]
    if len(went) == 1:
        summary = f"{parts[0]} went off."
    else:
        summary = f"{len(went)} things went off: {_join(parts)}."
    items = [_went_off_line(j) for j in went[:MAX_ITEMS]]
    if len(went) > MAX_ITEMS:
        items.append(f"... and {len(went) - MAX_ITEMS} more")
    return _section("went_off", "Went off", "ok", summary, items)


def _tellme_matches_section(sched, since: float, now: float) -> Optional[dict]:
    """Real "tell me when" matches since `since` - a watch that told the
    owner something, never a look that only checked (jarvis_tellme.py's
    own kind is left out of `_went_off_section` on purpose - see
    test_tellme.py's `t_looks_are_not_what_i_missed`). None when
    jarvis_tellme.py cannot be read at all (its module missing on an older
    backend); the section is then left out, like a source not set up."""
    try:
        import jarvis_tellme as TM
        matches = TM.matched_since(since, now, sched=sched)
    except Exception:
        return None
    title = "\"Tell me when\" matches"
    if not matches:
        return _section("tellme", title, "empty",
                         "None of your \"tell me when\" watches matched.")
    items = [f"{S.clock(m['matched_at'])} {m['alert']}" for m in matches[:MAX_ITEMS]]
    if len(matches) > MAX_ITEMS:
        items.append(f"... and {len(matches) - MAX_ITEMS} more")
    summary = _plural(len(matches), "watch", "watches") + " matched."
    return _section("tellme", title, "ok", summary, items)


def _timed_out_section(deps: Deps, since: float, now: float) -> Optional[dict]:
    """Approval cards that timed out (nobody there to answer) since
    `since` - the SAME `history` array jarvis_gate.py keeps for the
    "Activity" list (docs/JARVIS-API.md §42), read the same tolerant way.
    None when that history cannot be read at all; the section is then
    left out, like a source not set up (never shown as "failed" - an
    older backend simply does not have this yet)."""
    try:
        hist = deps.pending_history()
    except Exception:
        hist = None
    if hist is None:
        return None
    title = "Cards that timed out"
    rows = []
    for row in hist:
        if not isinstance(row, dict) or _history_outcome(row) != "timed_out":
            continue
        when = _history_when(row)
        if when is None or not (since <= when <= now):
            continue
        rows.append((when, _history_title(row)))
    if not rows:
        return _section("timed_out", title, "empty", "No approval cards timed out.")
    rows.sort(key=lambda r: r[0], reverse=True)
    items = [f"{S.clock(w)} {t}" for w, t in rows[:MAX_ITEMS]]
    if len(rows) > MAX_ITEMS:
        items.append(f"... and {len(rows) - MAX_ITEMS} more")
    summary = (_plural(len(rows), "approval card") + " timed out - nobody was there to answer "
               + ("it" if len(rows) == 1 else "them") + " in time.")
    return _section("timed_out", title, "ok", summary, items)


def _auto_facts_section(since: float, now: float) -> Optional[dict]:
    """Facts Jarvis saved by itself (background learning) since `since` -
    the SAME list "Saved automatically" shows (jarvis_auto_learn.list_auto).
    None when that module cannot be read at all; the section is then left
    out, like a source not set up."""
    try:
        import jarvis_auto_learn as AL
        out = AL.list_auto(limit=AL.LIST_MAX, now=now, topics="use")
    except Exception:
        return None
    title = "Facts saved automatically"
    facts = []
    for f in (out.get("facts") or []):
        t = f.get("saved_at")
        if isinstance(t, (int, float)) and not isinstance(t, bool) and since <= t <= now:
            facts.append(f)
    if not facts:
        return _section("auto_facts", title, "empty", "No facts were saved automatically.")
    facts.sort(key=lambda f: f["saved_at"], reverse=True)
    items = [_clean(f.get("text") or "") for f in facts[:MAX_ITEMS]]
    if len(facts) > MAX_ITEMS:
        items.append(f"... and {len(facts) - MAX_ITEMS} more")
    summary = _plural(len(facts), "fact") + " saved automatically."
    return _section("auto_facts", title, "ok", summary, items)


def _waiting_section(deps: Deps, since: float) -> dict:
    s = _approvals_section(deps)
    if s["state"] != "ok":
        return s
    try:
        created = deps.pending_created()
    except Exception:
        created = None
    if created is not None:
        new = sum(1 for t in created if t >= since)
        if new:
            s["summary"] = s["summary"].replace(
                " Open Jarvis to answer.",
                (" 1 of them came up" if new == 1 else f" {new} of them came up")
                + " since then. Open Jarvis to answer.")
    return s


def _next_line(j: dict, now: float) -> str:
    due = j.get("due")
    when = S.when_words(due, now) if isinstance(due, (int, float)) else ""
    kind = j.get("kind")
    words = _clean(j.get("text") or "")
    if kind == "timer":
        what = (f"{words} timer" if words else "Timer")
        return f"{what}: {S.length_words(max(0.0, (due or now) - now))} left"
    if kind == "alarm":
        what = "alarm" + (f": {words}" if words else "")
    elif kind == "reminder":
        what = words or "reminder"
    elif kind == KIND:
        what = NOUN
    else:
        k = S.KINDS.get(kind)
        what = k.noun if k is not None else str(kind)
        if j.get("when"):
            return f"{what}: {j['when']}"
    again = " (repeats)" if j.get("repeats") else ""
    return f"{when}: {what}{again}"


def _next_section(sched, now: float) -> dict:
    # A kind whose `due` is the day it ENDS (Kind.ends - "remind me next time
    # ...", jarvis_next_time.py) has no time it goes off: never "the next".
    # A Today card (jarvis_today.py, 2026-09-28) does not go off either: it
    # shows on the Today page, so it is not "the next" thing.
    jobs = [j for j in sched.listed() if j.get("state") == "active"
            and isinstance(j.get("due"), (int, float))
            and not getattr(S.KINDS.get(j.get("kind")), "ends", False)
            and j.get("kind") != "today"]
    if not jobs:
        return _section("next", "Coming up", "empty", "Nothing coming up.")
    first = jobs[0]
    summary = f"The next is at {S.when_words(first['due'], now)}."
    return _section("next", "Coming up", "ok", summary,
                    [_next_line(j, now) for j in jobs[:MISSED_NEXT]])


def build_missed(*, sched=None, now: Optional[float] = None, deps: Optional[Deps] = None,
                 since: Optional[float] = None) -> dict:
    """ "What did I miss?": what went off since `since` (the owner's last
    message - touch()), real "tell me when" matches, approval cards that
    timed out, facts saved automatically, approval cards waiting, unread
    email as the briefing reads it, and what is next - each its own
    labelled section (docs/EASE-OF-USE-AUDIT-2026-09-27.md row 12). Reads
    only; acts on nothing; the email read goes through the gate exactly as
    the briefing's does. Never kept."""
    deps = deps or Deps()
    sched = sched or S.get()
    now = time.time() if now is None else now
    known = since is not None and since <= now
    start = float(since) if known else now - MISSED_FALLBACK
    cut = now - start > MISSED_LONGEST
    if cut:
        start = now - MISSED_LONGEST
    src = sources(deps)
    started = time.time()
    email = None
    if src["email"]["state"] == "on":
        email = _in_thread(_read_email, deps, "\"What did I miss?\"")
    not_included = []
    if src["email"]["state"] not in ("on", "off"):
        not_included.append(src["email"]["said"])
    sections = [_went_off_section(sched, start, now)]
    for extra in (_tellme_matches_section(sched, start, now),
                  _timed_out_section(deps, start, now),
                  _auto_facts_section(start, now)):
        if extra is not None:
            sections.append(extra)
    sections.append(_waiting_section(deps, start))
    if email is not None:
        thread, box = email
        thread.join(max(0.0, deps.deadline - (time.time() - started)))
        if thread.is_alive():
            sections.append(_section("email", "Email", "slow", "Not read: it did not answer in time."))
        elif "out" in box:
            sections.append(box["out"])
        else:
            sections.append(_section("email", "Email", "failed", "Not read: something went wrong "
                                                                  f"({box.get('error', 'unknown')})."))
    sections.append(_next_section(sched, now))
    if cut:
        heading = ("What you missed in the last 24 hours. You last talked to Jarvis before "
                   "that, and what went off earlier is not kept.")
    elif known:
        heading = f"What you missed since {_since_words(start, now)}, when you last talked to Jarvis."
    else:
        heading = ("What you missed in the last 12 hours. Jarvis restarted since you last "
                   "talked to it, so it does not know when that was.")
    b = {
        "id": "b" + uuid.uuid4().hex[:10],
        "made": now,
        "date": _date_words(now),
        "heading": heading,
        "source": "missed",
        "job": None,
        "missed": "",
        "late": False,
        "private": True,
        "since": start,
        "since_known": bool(known and not cut),
        "sections": sections,
        "not_included": not_included,
        "read": [EMAIL_TOOL] if any(s["key"] == "email" and s["items"] for s in sections) else [],
    }
    b["text"] = render(b)
    return b


# --------------------------------------------------------------------------
#   The latest one - in memory only
# --------------------------------------------------------------------------

_LATEST: dict = {"briefing": None, "building": 0}
_LATEST_LOCK = threading.Lock()
_BUILD_LOCK = threading.Lock()


def latest() -> Optional[dict]:
    with _LATEST_LOCK:
        b = _LATEST["briefing"]
        return dict(b) if b else None


def building() -> bool:
    with _LATEST_LOCK:
        return _LATEST["building"] > 0


def make(*, sched=None, now: Optional[float] = None, deps: Optional[Deps] = None,
         source: str = "now", job: Optional[str] = None, missed: str = "") -> dict:
    """Build one and keep it as the latest. One at a time."""
    with _LATEST_LOCK:
        _LATEST["building"] += 1
    try:
        with _BUILD_LOCK:
            b = build(sched=sched, now=now, deps=deps, source=source, job=job, missed=missed)
        with _LATEST_LOCK:
            _LATEST["briefing"] = b
        return dict(b)
    finally:
        with _LATEST_LOCK:
            _LATEST["building"] -= 1


def forget() -> None:
    """For the tests: no briefing kept."""
    with _LATEST_LOCK:
        _LATEST["briefing"] = None


def _on_fire(job_id: str, *, sched=None, deps: Optional[Deps] = None) -> None:
    """A briefing job went off (the scheduler calls this on its own thread,
    after its "fired" event). Build it, keep it, then ring "ready" - always,
    even when a part could not be read, so the apps are never left waiting."""
    deps = deps or live_deps()
    try:
        sched = sched or S.get()
        view = sched.job(job_id) or {}
        # The scheduler's own clock (time.time on the PC): the briefing is
        # "today" as the scheduler sees it. It read the wall clock before
        # 2026-09-25, so a test with a hand-moved clock failed once the real
        # day was past the test's.
        now = sched.now() if callable(getattr(sched, "now", None)) else None
        make(sched=sched, deps=deps, now=now, source="schedule", job=job_id,
             missed=str(view.get("missed") or ""))
    finally:
        deps.publish("schedule", {"id": job_id, "kind": KIND, "state": "ready"})


# --------------------------------------------------------------------------
#   SENDERS - the setting "Show who new emails are from"
# --------------------------------------------------------------------------
#
# On by default (the owner's choice, 2026-09-25). It lives on this PC,
# because the briefing is put together here; both apps change it through
# POST /api/briefing/senders {"enabled": bool}. The shape is the one every
# setting that shows more already has (jarvis_auto_learn.py, the voice
# settings in jarvis_voice_enroll.py):
#   OFF  immediate, never a card - it only makes the briefing show less. It
#        also withdraws a waiting ON card: approving that card later changes
#        nothing.
#   ON   ONE approval card, action `change_own_config` (tier "ask" in the
#        shipped toml - the action the voice settings use to show or say
#        more), and 202 {"waiting": true} at once. Only tier "ask" with
#        outcome "approved" turns it on; a toml that makes the action "auto"
#        is refused (503) rather than read as a person's yes.
# The value is kept in `briefing.json` in the Jarvis settings folder:
# {"senders": true|false, "changed": epoch}. No file: on (the default). A
# file that cannot be read or holds anything else: OFF, and `why` says so -
# fail towards showing less.

SENDERS_ACTION = "change_own_config"

SENDERS_CARD = "\n".join([
    "Show who your new emails are from in the morning briefing?",
    "",
    f"The briefing will list the names your newest unread emails are from (up to "
    f"{SENDERS_MAX}), next to how many there are. To get them, Jarvis asks your mail "
    "server for each email's From line only - never its subject or text - and nothing "
    "is marked as read.",
    "",
    "The names show only inside the Jarvis apps, and are hidden with your memory lists "
    "and chat history when those are hidden. The notification still says only \""
    + LOCK_SCREEN + "\" Nothing goes to the AI model.",
    "",
    "If you did not just do this, say no.",
    "",
    "If you say no: nothing changes - the briefing shows only how many new emails "
    "there are.",
])

#: How the last ON card ended, in plain words for the apps.
SENDERS_LAST_WORDS = {
    "enabled": "You approved the card, so the briefing shows who new emails are from.",
    "denied": "The card was turned down, so the briefing shows the number only.",
    "timed_out": "Nobody answered the card in time, so the briefing shows the number only.",
    "refused": "Your PC's settings do not let this be approved, so the briefing shows the "
               "number only.",
    "withdrawn": "You turned it off while the card waited, so approving it changed nothing.",
    "failed": "It was approved, but the setting could not be saved, so the briefing shows "
              "the number only.",
}
SENDERS_GATE_FAILED = ("The approval card could not be raised, so the briefing shows the "
                       "number only.")

_SENDERS_DAMAGED = ("the morning briefing's settings file is damaged, so it shows the "
                    "number of new emails only. Turn \"Show who new emails are from\" on "
                    "again to rewrite it")


def _config_dir():
    from pathlib import Path
    import os
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def settings_path():
    """briefing.json in the Jarvis settings folder - the same folder
    jarvis_auto_learn.py and jarvis_memory use."""
    return _config_dir() / "briefing.json"


_SETTINGS_LOCK = threading.Lock()


def senders_setting() -> dict:
    """{"on": bool, "why": str}. No file, or a file without "senders": on
    (the owner's default). Unreadable, not JSON, or not true/false: off,
    and `why` says so."""
    import json
    try:
        raw = settings_path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"on": True, "why": ""}
    except OSError as exc:
        return {"on": False, "why": f"the morning briefing's settings file could not be read "
                                    f"({type(exc).__name__}), so it shows the number of new "
                                    f"emails only"}
    try:
        doc = json.loads(raw)
        if not isinstance(doc, dict):
            raise ValueError
    except Exception:
        return {"on": False, "why": _SENDERS_DAMAGED}
    on = doc.get("senders", True)
    if not isinstance(on, bool):
        return {"on": False, "why": _SENDERS_DAMAGED}
    return {"on": on, "why": ""}


def set_senders(on: bool) -> dict:
    """Write the setting. Only request_senders() calls this with True, and
    only on an approved card."""
    import json
    import os
    with _SETTINGS_LOCK:
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps({"senders": bool(on), "changed": time.time()}),
                       encoding="utf-8")
        os.replace(tmp, p)
    return dict(senders_setting(), ok=True)


_S_LOCK = threading.Lock()
_S_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}}
#: Held from an approved card's "was it withdrawn?" check through writing
#: the setting, and from OFF's withdrawing through writing "off" - so an OFF
#: pressed in between is never overwritten by the card (jarvis_auto_learn's
#: red team R5). Always taken BEFORE _S_LOCK.
_S_SWITCH = threading.Lock()


def _senders_gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _senders_tier(action: str) -> str:
    try:
        return str(fw.action_tier(action)) if fw is not None else "unreadable"
    except Exception as exc:
        return f"unreadable ({type(exc).__name__})"


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-briefing-senders-card", daemon=True).start()


def _audit(event: str, detail: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


def _senders_finish(pid: str, outcome: str, why: str = "",
                    message: Optional[str] = None) -> None:
    s = _S_STATE
    with _S_LOCK:
        if s["pending"].get("id") == pid:
            s["pending"].clear()
        s["withdrawn"].discard(pid)
        if s["latest"].get("id") not in (None, pid):
            # An older, withdrawn card answered after a newer one was raised.
            return
        s["last"].clear()
        s["last"].update(outcome=outcome, why=why, at=time.time(),
                         message=message or SENDERS_LAST_WORDS.get(outcome, ""))
    _audit("briefing.senders.card", {"outcome": outcome})


def _senders_decide(pid: str, apply: Callable[[bool], dict], gate: Callable,
                    tier_of: Callable[[str], str]) -> None:
    detail = {"text": SENDERS_CARD, "what": "show who new emails are from in the morning "
                                            "briefing", "setting": "briefing senders",
              "to": True}
    try:
        v = gate(SENDERS_ACTION, detail, SENDERS_CARD)
    except Exception as exc:
        return _senders_finish(pid, "refused", f"the approval gate failed "
                                               f"({type(exc).__name__})", SENDERS_GATE_FAILED)
    vtier = getattr(v, "tier", "unknown")
    allowed = getattr(v, "allowed", False) is True
    outcome = getattr(v, "outcome", None)
    if outcome is None:
        outcome = "approved" if (allowed and vtier == "ask") else "refused"
    if vtier != "ask" or tier_of(SENDERS_ACTION) != "ask":
        return _senders_finish(pid, "refused", f"the gate answered at tier {vtier!r}, "
                                               f"which is not a person saying yes")
    if not (allowed and outcome == "approved"):
        if outcome in ("denied", "timed_out"):
            return _senders_finish(pid, outcome)
        return _senders_finish(pid, "refused", str(getattr(v, "reason", "refused"))[:200])
    with _S_SWITCH:
        with _S_LOCK:
            withdrawn = pid in _S_STATE["withdrawn"]
        if withdrawn:
            return _senders_finish(pid, "withdrawn",
                                   "you turned it off while the card was waiting")
        try:
            out = apply(True) or {}
        except Exception as exc:
            return _senders_finish(pid, "failed", type(exc).__name__)
        if out.get("ok") is False or out.get("on") is not True:
            return _senders_finish(pid, "failed", str(out.get("why") or ""))
        _senders_finish(pid, "enabled")


def senders_status() -> dict:
    """The setting as the apps show it: {"on", "waiting", "last", "why"}.
    `on` is what the next briefing does; `waiting` whether an ON card is up
    (said by this PC - the apps do not have to guess from the queue)."""
    st = senders_setting()
    with _S_LOCK:
        waiting = bool(_S_STATE["pending"])
        last = dict(_S_STATE["last"]) or None
    return {"on": st["on"], "waiting": waiting, "last": last, "why": st["why"]}


def request_senders(enabled, *, gate: Optional[Callable] = None,
                    tier_of: Optional[Callable[[str], str]] = None,
                    spawn: Optional[Callable] = None,
                    apply: Optional[Callable[[bool], dict]] = None) -> tuple:
    """POST /api/briefing/senders {"enabled": bool}. Returns (code, body)."""
    gate = gate or _senders_gate
    tier_of = tier_of or _senders_tier
    spawn = spawn or _spawn
    apply = apply or set_senders
    s = _S_STATE
    if not isinstance(enabled, bool):
        return 400, {"ok": False, "error": 'need {"enabled": true|false}'}
    if not enabled:
        with _S_SWITCH:
            with _S_LOCK:
                if s["pending"]:
                    s["withdrawn"].add(s["pending"]["id"])
                    s["pending"].clear()
            try:
                apply(False)
            except Exception as exc:
                return 500, {"ok": False,
                             "error": f"could not save the setting ({type(exc).__name__})"}
        _audit("briefing.senders.off", {})
        return 200, dict(ok=True, senders=senders_status(), waiting=False,
                         message="Done - the briefing shows only how many new emails there "
                                 "are.")
    with _S_LOCK:
        waiting = bool(s["pending"])
    if senders_setting()["on"] and not waiting:
        return 200, dict(ok=True, senders=senders_status(), waiting=False,
                         message="It already shows who new emails are from.")
    tier = tier_of(SENDERS_ACTION)
    if tier != "ask":
        return 503, {"ok": False, "error": (
            f"{SENDERS_ACTION} is tier {tier!r} in jarvis-framework.toml; showing who emails "
            f"are from needs a person to say yes, so it must be 'ask'")}
    with _S_LOCK:
        pid = None if s["pending"] else uuid.uuid4().hex
        if pid is not None:
            s["pending"].update(id=pid, since=time.time())
            s["latest"]["id"] = pid
    if pid is None:
        return 202, dict(ok=True, senders=senders_status(), waiting=True,
                         message="A card to turn this on is already waiting for your "
                                 "approval.")
    try:
        spawn(lambda: _senders_decide(pid, apply, gate, tier_of))
    except Exception:
        with _S_LOCK:
            s["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, dict(ok=True, senders=senders_status(), waiting=True,
                     message="Waiting for your approval. Names are shown only if you approve "
                             "the card, on your PC or phone.")


def _senders_reset_for_tests() -> None:
    with _S_LOCK:
        for v in _S_STATE.values():
            v.clear()


# --------------------------------------------------------------------------
#   "What changed" (2026-12-08, owner's choice, narrow v1): only what is
#   different from the last briefing of an earlier day
# --------------------------------------------------------------------------
# OFF by default. Turning it ON raises ONE approval card; turning it off is at
# once and also forgets what was kept. What is kept is a short list of the
# briefing's own lines (today's calendar lines, the to-do lines, the unread
# email NUMBER) from the last two days that had a briefing, sealed on this PC
# with a key in Credential Manager - never in the clear, never sent anywhere,
# never shown to a model: the comparison is plain code. Nothing is learned as
# memory from it (the same exclusion habits and mood have). Sources the
# briefing could not read are left out of the snapshot, so a failed read is
# never reported as "everything is gone". Bills have no source of their own
# here: since 2026-12-11 they are spotted in unread mail (see _read_bills).

CHANGES_TITLE = "What changed"
CHANGES_ACTION = "change_own_config"
CHANGES_CARD = "\n".join([
    "Add a \"What changed\" part to the morning briefing?",
    "",
    "Jarvis would keep a short list of the briefing's own lines (today's calendar "
    "lines, your to-do lines, how many emails are unread, and which unread emails "
    "look like bills - only the sender and the word \"bill\", \"payment due\" or "
    "\"overdue\", never the subject) from the last two days "
    "a briefing was made, sealed on this PC. The briefing then says only what is "
    "different since the last day: new, moved or finished items.",
    "",
    "Nothing leaves this PC and nothing goes to the AI model. You can turn it off or "
    "say \"forget what changed notes\" at any time, and turning it off forgets them.",
    "",
    "If you did not just do this, say no.",
    "",
    "If you say no: nothing changes.",
])
CHANGES_LAST_WORDS = {
    "enabled": "You approved the card, so the briefing now says what changed.",
    "denied": "The card was turned down, so nothing changed.",
    "timed_out": "Nobody answered the card in time, so nothing changed.",
    "refused": "Your PC's settings do not let this be approved, so nothing changed.",
    "withdrawn": "You turned it off while the card waited, so approving it changed nothing.",
    "failed": "It was approved, but the setting could not be saved, so nothing changed.",
}
CHANGES_KEY_TARGET = "Jarvis brief changes key"
CHANGES_KEEP_DAYS = 2
CHANGES_SNAP_FIELDS = ("calendar", "todo", "bills")

_TIMED_LINE = re.compile(r"^(\d\d:\d\d) (.+)$")
_DUE_TAIL = re.compile(r"\s*\(due [^)]*\)\s*$")
_MORE_LINE = re.compile(r"^\.\.\. and \d+ more$")
_LIST_LINE = re.compile(r"^.+: \d+ items?$")
_UNREAD_N = re.compile(r"^(\d+) unread email")


def changes_settings_path():
    return _config_dir() / "brief-changes.json"


def changes_snap_path():
    return _config_dir() / "brief-changes.snap"


_C_LOCK = threading.Lock()
_C_SWITCH = threading.Lock()
_C_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}}


def changes_on() -> bool:
    """Off unless the file says true. A damaged or unreadable file is off."""
    import json
    try:
        doc = json.loads(changes_settings_path().read_text(encoding="utf-8"))
    except Exception:
        return False
    return isinstance(doc, dict) and doc.get("on") is True


def _write_changes_setting(on: bool) -> dict:
    import json
    import os
    with _SETTINGS_LOCK:
        p = changes_settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps({"on": bool(on), "changed": time.time()}),
                       encoding="utf-8")
        os.replace(tmp, p)
    return {"ok": True, "on": bool(on)}


# ---- the sealed snapshots ----

def _changes_key() -> bytes:
    from jarvis_chat_log import CredentialKey
    return CredentialKey(CHANGES_KEY_TARGET)()


def _snap_read(key_provider: Optional[Callable[[], bytes]] = None) -> dict:
    """{"days": [{"day", "snap"}, ...]} oldest first. Unreadable = nothing
    kept (never an exception: a briefing must not fail on this)."""
    import json
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        blob = changes_snap_path().read_bytes()
        key = (key_provider or _changes_key)()
        doc = json.loads(AESGCM(bytes(key)).decrypt(blob[:12], blob[12:],
                                                    b"brief-changes").decode("utf-8"))
        days = [d for d in (doc.get("days") or []) if isinstance(d, dict)
                and isinstance(d.get("day"), str) and isinstance(d.get("snap"), dict)]
        return {"days": days[-CHANGES_KEEP_DAYS:]}
    except Exception:
        return {"days": []}


def _snap_write(doc: dict, key_provider: Optional[Callable[[], bytes]] = None) -> bool:
    import json
    import os
    import secrets
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        key = (key_provider or _changes_key)()
        if not isinstance(key, (bytes, bytearray)) or len(key) != 32:
            return False
        nonce = secrets.token_bytes(12)
        blob = nonce + AESGCM(bytes(key)).encrypt(
            nonce, json.dumps(doc).encode("utf-8"), b"brief-changes")
        p = changes_snap_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_bytes(blob)
        os.replace(tmp, p)
        return True
    except Exception:
        return False


def forget_changes() -> bool:
    """Delete what was kept. True when nothing is left."""
    try:
        changes_snap_path().unlink()
    except FileNotFoundError:
        pass
    except OSError:
        return False
    return True


def _snapshot_of(sections: list) -> dict:
    snap: dict = {}
    for s in sections:
        key, state = s.get("key"), s.get("state")
        if key in CHANGES_SNAP_FIELDS and state in ("ok", "empty"):
            snap[key] = [str(i) for i in (s.get("items") or [])]
        elif key == "email" and state == "ok":
            m = _UNREAD_N.match(str(s.get("summary") or ""))
            snap["email"] = int(m.group(1)) if m else 0
    return snap


def _base_title(line: str) -> str:
    return _DUE_TAIL.sub("", line).strip()


def changes_between(prev: dict, cur: dict) -> list:
    """Plain lines saying what differs. Only a part present in BOTH
    snapshots is compared. No model, no scores."""
    out = []
    if "calendar" in prev and "calendar" in cur:
        def split(lines):
            rows = []
            for ln in lines:
                m = _TIMED_LINE.match(ln)
                rows.append((m.group(1), m.group(2)) if m else ("", ln))
            return rows
        gone, new = split(prev["calendar"]), split(cur["calendar"])
        for row in list(gone):
            if row in new:
                gone.remove(row)
                new.remove(row)
        for g in list(gone):
            for n in list(new):
                if g[0] and n[0] and g[1] == n[1]:
                    out.append(f"Moved: {g[1]}, {g[0]} to {n[0]}")
                    gone.remove(g)
                    new.remove(n)
                    break
        out += [f"New: {(t + ' ') if t else ''}{x}" for t, x in new]
        out += [f"No longer on the calendar: {(t + ' ') if t else ''}{x}" for t, x in gone]
    if "todo" in prev and "todo" in cur:
        def titles(lines):
            return [_base_title(x) for x in lines
                    if not _MORE_LINE.match(x) and not _LIST_LINE.match(x)]
        before, now_ = titles(prev["todo"]), titles(cur["todo"])
        out += [f"New to-do: {x}" for x in now_ if x not in before]
        out += [f"Off the to-do list: {x}" for x in before if x not in now_]
    if "bills" in prev and "bills" in cur:
        out += [f"New bill mail: {x}" for x in cur["bills"] if x not in prev["bills"]]
    if isinstance(prev.get("email"), int) and isinstance(cur.get("email"), int) \
            and prev["email"] != cur["email"]:
        out.append(f"Unread email: {cur['email']} now, {prev['email']} before")
    return out


def _since_word(prev_day: str, today: str) -> str:
    try:
        d0 = datetime.strptime(prev_day, "%Y-%m-%d")
        d1 = datetime.strptime(today, "%Y-%m-%d")
    except ValueError:
        return "your last briefing"
    gap = (d1 - d0).days
    return "yesterday" if gap == 1 else f"{d0.strftime('%A')} ({prev_day})"


def _changes_section(sections: list, now: float,
                     key_provider: Optional[Callable[[], bytes]] = None) -> Optional[dict]:
    """The "What changed" section, or None when the part is off. Saves
    today's snapshot as a side effect (and only then)."""
    if not changes_on():
        return None
    today = time.strftime("%Y-%m-%d", time.localtime(now))
    cur = _snapshot_of(sections)
    days = _snap_read(key_provider)["days"]
    earlier = [d for d in days if d["day"] < today]
    prev = earlier[-1] if earlier else None
    kept = [d for d in days if d["day"] != today] + [{"day": today, "snap": cur}]
    saved = _snap_write({"days": kept[-CHANGES_KEEP_DAYS:]}, key_provider)
    if not saved:
        return _section("changes", CHANGES_TITLE, "failed",
                        "Not kept: the key to seal it with could not be had, so nothing "
                        "was saved and nothing can be compared.")
    if prev is None:
        return _section("changes", CHANGES_TITLE, "empty",
                        "Nothing to compare yet. From the next day's briefing, this says "
                        "what changed.")
    lines = changes_between(prev["snap"], cur)
    since = _since_word(prev["day"], today)
    if not lines:
        return _section("changes", CHANGES_TITLE, "empty",
                        f"Nothing changed since {since}.")
    shown = lines[:MAX_ITEMS]
    if len(lines) > MAX_ITEMS:
        shown.append(f"... and {len(lines) - MAX_ITEMS} more")
    return _section("changes", CHANGES_TITLE, "ok",
                    f"{_plural(len(lines), 'change')} since {since}.", shown)


# ---- turning it on: one card; off: at once ----

def changes_status() -> dict:
    with _C_LOCK:
        waiting = bool(_C_STATE["pending"])
        last = dict(_C_STATE["last"]) or None
    return {"on": changes_on(), "waiting": waiting, "last": last,
            "kept_days": len(_snap_read()["days"]) if changes_snap_path().exists() else 0}


def _changes_finish(pid: str, outcome: str, why: str = "") -> None:
    s = _C_STATE
    with _C_LOCK:
        if s["pending"].get("id") == pid:
            s["pending"].clear()
        s["withdrawn"].discard(pid)
        if s["latest"].get("id") not in (None, pid):
            return
        s["last"].clear()
        s["last"].update(outcome=outcome, why=why, at=time.time(),
                         message=CHANGES_LAST_WORDS.get(outcome, ""))
    _audit("briefing.changes.card", {"outcome": outcome})


def _changes_decide(pid: str, apply: Callable[[bool], dict], gate: Callable,
                    tier_of: Callable[[str], str]) -> None:
    detail = {"text": CHANGES_CARD, "what": "add a What changed part to the morning "
                                            "briefing", "setting": "briefing changes",
              "to": True}
    try:
        v = gate(CHANGES_ACTION, detail, CHANGES_CARD)
    except Exception as exc:
        return _changes_finish(pid, "refused", f"the approval gate failed "
                                               f"({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    allowed = getattr(v, "allowed", False) is True
    outcome = getattr(v, "outcome", None)
    if outcome is None:
        outcome = "approved" if (allowed and vtier == "ask") else "refused"
    if vtier != "ask" or tier_of(CHANGES_ACTION) != "ask":
        return _changes_finish(pid, "refused", f"the gate answered at tier {vtier!r}, "
                                               f"which is not a person saying yes")
    if not (allowed and outcome == "approved"):
        if outcome in ("denied", "timed_out"):
            return _changes_finish(pid, outcome)
        return _changes_finish(pid, "refused", str(getattr(v, "reason", "refused"))[:200])
    with _C_SWITCH:
        with _C_LOCK:
            withdrawn = pid in _C_STATE["withdrawn"]
        if withdrawn:
            return _changes_finish(pid, "withdrawn")
        try:
            out = apply(True) or {}
        except Exception as exc:
            return _changes_finish(pid, "failed", type(exc).__name__)
        if out.get("ok") is False or out.get("on") is not True:
            return _changes_finish(pid, "failed")
        _changes_finish(pid, "enabled")


def request_changes(enabled, *, gate: Optional[Callable] = None,
                    tier_of: Optional[Callable[[str], str]] = None,
                    spawn: Optional[Callable] = None,
                    apply: Optional[Callable[[bool], dict]] = None) -> tuple:
    """Turn the part on (one card) or off (at once; forgets what was kept).
    Returns (code, body)."""
    gate = gate or _senders_gate
    tier_of = tier_of or _senders_tier
    spawn = spawn or _spawn
    apply = apply or _write_changes_setting
    s = _C_STATE
    if not isinstance(enabled, bool):
        return 400, {"ok": False, "error": 'need {"enabled": true|false}'}
    if not enabled:
        with _C_SWITCH:
            with _C_LOCK:
                if s["pending"]:
                    s["withdrawn"].add(s["pending"]["id"])
                    s["pending"].clear()
            try:
                apply(False)
            except Exception as exc:
                return 500, {"ok": False, "error": f"could not save the setting "
                                                   f"({type(exc).__name__})"}
            cleared = forget_changes()
        _audit("briefing.changes.off", {})
        return 200, dict(ok=True, changes=changes_status(), waiting=False,
                         message="Done - the briefing no longer says what changed" + (
                             ", and what was kept is forgotten." if cleared else
                             ". What was kept could not be deleted; say \"forget what "
                             "changed notes\" to try again."))
    with _C_LOCK:
        waiting = bool(s["pending"])
    if changes_on() and not waiting:
        return 200, dict(ok=True, changes=changes_status(), waiting=False,
                         message="The briefing already says what changed.")
    tier = tier_of(CHANGES_ACTION)
    if tier != "ask":
        return 503, {"ok": False, "error": (
            f"{CHANGES_ACTION} is tier {tier!r} in jarvis-framework.toml; this needs a "
            f"person to say yes, so it must be 'ask'")}
    with _C_LOCK:
        pid = None if s["pending"] else uuid.uuid4().hex
        if pid is not None:
            s["pending"].update(id=pid, since=time.time())
            s["latest"]["id"] = pid
    if pid is None:
        return 202, dict(ok=True, changes=changes_status(), waiting=True,
                         message="A card to turn this on is already waiting for your "
                                 "approval.")
    try:
        spawn(lambda: _changes_decide(pid, apply, gate, tier_of))
    except Exception:
        with _C_LOCK:
            s["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, dict(ok=True, changes=changes_status(), waiting=True,
                     message="Waiting for your approval on a card, on your PC or phone.")


def _changes_reset_for_tests() -> None:
    with _C_LOCK:
        for v in _C_STATE.values():
            v.clear()


# ---- chat and voice: reached through the scheduler's seam, never by name ----

_C_ON = re.compile(r"(?:turn|switch)\s+on\s+(?:the\s+)?what\s+changed(?:\s+(?:part|section|line))?"
                   r"(?:\s+(?:in|of|for|to)\s+(?:my\s+)?(?:morning\s+)?briefing)?"
                   r"|add\s+(?:the\s+)?what\s+changed\s+to\s+(?:my\s+)?(?:morning\s+)?briefing")
_C_OFF = re.compile(r"(?:turn|switch)\s+off\s+(?:the\s+)?what\s+changed(?:\s+(?:part|section|line))?"
                    r"(?:\s+(?:in|of|for|to|from)\s+(?:my\s+)?(?:morning\s+)?briefing)?"
                    r"|(?:remove|drop)\s+(?:the\s+)?what\s+changed\s+from\s+(?:my\s+)?"
                    r"(?:morning\s+)?briefing")
_C_FORGET = re.compile(r"(?:forget|delete|clear|erase)\s+(?:the\s+|my\s+)?what\s+changed\s+"
                       r"(?:notes|snapshots?|memory|history)")
_C_STATUS = re.compile(r"is\s+(?:the\s+)?what\s+changed\s+(?:part\s+)?on(?:\s+in\s+my\s+"
                       r"(?:morning\s+)?briefing)?")


def parse_changes_phrase(sentence: str):
    s = str(sentence or "").strip().lower().rstrip(".!?")
    if not s or len(s) > 130:
        return None
    for rx, kind in ((_C_ON, "on"), (_C_OFF, "off"), (_C_FORGET, "forget"),
                     (_C_STATUS, "status")):
        if rx.fullmatch(s):
            return kind, {}
    for rx, kind in ((_G_ON, "goals_on"), (_G_OFF, "goals_off"), (_G_STATUS, "goals_status")):
        if rx.fullmatch(s):
            return kind, {}
    sig = parse_signal_phrase(s)
    if sig is not None:
        return "signal_" + sig[0], sig[1]
    return None


def run_changes_phrase(kind: str, fields: dict) -> str:
    if kind.startswith("goals_"):
        return run_goal_links_phrase(kind[len("goals_"):])
    if kind.startswith("signal_"):
        return run_signal_phrase(kind[len("signal_"):], fields)
    if kind == "status":
        return ("Yes, the briefing says what changed since the last day."
                if changes_on() else
                "No, it is off. Say \"turn on what changed in my briefing\" to add it "
                "(it asks you to approve a card first).")
    if kind == "forget":
        return ("Forgotten: what was kept for \"What changed\" is deleted."
                if forget_changes() else
                "I could not delete what was kept. Try again, or turn it off.")
    code, body = request_changes(kind == "on")
    return str(body.get("message") or body.get("error") or "That did not work.")


# --------------------------------------------------------------------------
#   "Goals and your day" (2026-12-10, owner's "All of them"): does today's
#   calendar or to-do list already mention each goal's next step?
# --------------------------------------------------------------------------
# OFF by default; turning it ON raises ONE approval card, turning it off is at
# once. It reads nothing new: the goals (goals.db), the calendar lines this
# briefing already read, and the open to-do lines. The match is plain words
# in plain code (a word of four letters or more that both share), no model.
# It only SAYS what it found: "On today's calendar: 15:00 Gym" or "Nothing on
# today's calendar or to-do list for this yet." - it never adds an event or a
# to-do and never nudges. Nothing is kept and nothing is learned as memory.

GOAL_LINKS_CARD = "\n".join([
    "Show, under each goal in the morning briefing, whether today's calendar or "
    "your to-do list already mentions its next step?",
    "",
    "It only reads your goals, today's calendar lines and your to-do list, and "
    "compares words. It adds nothing to your calendar or list, keeps nothing, and "
    "nothing goes to the AI model or off this PC.",
    "",
    "If you did not just do this, say no.",
    "",
    "If you say no: nothing changes.",
])
GOAL_LINKS_LAST_WORDS = {
    "enabled": "You approved the card, so each goal now says whether today's calendar or to-do list mentions its next step.",
    "denied": "The card was turned down, so nothing changed.",
    "timed_out": "Nobody answered the card in time, so nothing changed.",
    "refused": "Your PC's settings do not let this be approved, so nothing changed.",
    "withdrawn": "You turned it off while the card waited, so approving it changed nothing.",
    "failed": "It was approved, but the setting could not be saved, so nothing changed.",
}
_GL_STOP = frozenset((
    "with", "that", "this", "from", "have", "will", "your", "into", "about", "then",
    "them", "they", "when", "what", "some", "more", "make", "each", "step", "goal",
    "start", "finish", "first", "next", "work", "today", "week", "time"))
_GL_WORD = re.compile(r"[a-z0-9]{4,}")
_GL_LOCK = threading.Lock()
_GL_SWITCH = threading.Lock()
_GL_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}}


def goal_links_path():
    return _config_dir() / "brief-goal-links.json"


def goal_links_on() -> bool:
    """Off unless the file says true. A damaged or unreadable file is off."""
    import json
    try:
        doc = json.loads(goal_links_path().read_text(encoding="utf-8"))
    except Exception:
        return False
    return isinstance(doc, dict) and doc.get("on") is True


def _write_goal_links_setting(on: bool) -> dict:
    import json
    import os
    with _SETTINGS_LOCK:
        p = goal_links_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps({"on": bool(on), "changed": time.time()}),
                       encoding="utf-8")
        os.replace(tmp, p)
    return {"ok": True, "on": bool(on)}


def _gl_words(text) -> set:
    return {w for w in _GL_WORD.findall(str(text or "").lower()) if w not in _GL_STOP}


def goal_link_note(row: dict, cal_lines: list, todo_lines: list) -> str:
    """One short sentence: where today's calendar or to-do list mentions this
    goal's next step (or its name). Words of the step count first; the goal's
    own name is used only when the step shares nothing."""
    def first_hit(lines, words):
        for ln in lines or ():
            if words & _gl_words(ln):
                return _clean(ln, 80)
        return ""
    step_w = _gl_words(row.get("step"))
    name_w = _gl_words(row.get("text"))
    cal = first_hit(cal_lines, step_w) or first_hit(cal_lines, name_w)
    todo = first_hit(todo_lines, step_w) or first_hit(todo_lines, name_w)
    if not cal and not todo:
        return "Nothing on today's calendar or to-do list for this yet."
    parts = []
    if cal:
        parts.append(f"On today's calendar: {cal}.")
    if todo:
        parts.append(f"On your to-do list: {todo}.")
    return " ".join(parts)


def goal_links_status() -> dict:
    with _GL_LOCK:
        waiting = bool(_GL_STATE["pending"])
        last = dict(_GL_STATE["last"]) or None
    return {"on": goal_links_on(), "waiting": waiting, "last": last}


def _goal_links_finish(pid: str, outcome: str, why: str = "") -> None:
    s = _GL_STATE
    with _GL_LOCK:
        if s["pending"].get("id") == pid:
            s["pending"].clear()
        s["withdrawn"].discard(pid)
        if s["latest"].get("id") not in (None, pid):
            return
        s["last"].clear()
        s["last"].update(outcome=outcome, why=why, at=time.time(),
                         message=GOAL_LINKS_LAST_WORDS.get(outcome, ""))
    _audit("briefing.goal_links.card", {"outcome": outcome})


def _goal_links_decide(pid: str, apply: Callable[[bool], dict], gate: Callable,
                       tier_of: Callable[[str], str]) -> None:
    detail = {"text": GOAL_LINKS_CARD, "what": "show whether today's calendar or to-do "
                                               "list mentions each goal's next step",
              "setting": "briefing goals and your day", "to": True}
    try:
        v = gate(CHANGES_ACTION, detail, GOAL_LINKS_CARD)
    except Exception as exc:
        return _goal_links_finish(pid, "refused", f"the approval gate failed "
                                                  f"({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    allowed = getattr(v, "allowed", False) is True
    outcome = getattr(v, "outcome", None)
    if outcome is None:
        outcome = "approved" if (allowed and vtier == "ask") else "refused"
    if vtier != "ask" or tier_of(CHANGES_ACTION) != "ask":
        return _goal_links_finish(pid, "refused", f"the gate answered at tier {vtier!r}, "
                                                  f"which is not a person saying yes")
    if not (allowed and outcome == "approved"):
        if outcome in ("denied", "timed_out"):
            return _goal_links_finish(pid, outcome)
        return _goal_links_finish(pid, "refused", str(getattr(v, "reason", "refused"))[:200])
    with _GL_SWITCH:
        with _GL_LOCK:
            withdrawn = pid in _GL_STATE["withdrawn"]
        if withdrawn:
            return _goal_links_finish(pid, "withdrawn")
        try:
            out = apply(True) or {}
        except Exception as exc:
            return _goal_links_finish(pid, "failed", type(exc).__name__)
        if out.get("ok") is False or out.get("on") is not True:
            return _goal_links_finish(pid, "failed")
        _goal_links_finish(pid, "enabled")


def request_goal_links(enabled, *, gate: Optional[Callable] = None,
                       tier_of: Optional[Callable[[str], str]] = None,
                       spawn: Optional[Callable] = None,
                       apply: Optional[Callable[[bool], dict]] = None) -> tuple:
    """Turn the part on (one card) or off (at once). Returns (code, body)."""
    gate = gate or _senders_gate
    tier_of = tier_of or _senders_tier
    spawn = spawn or _spawn
    apply = apply or _write_goal_links_setting
    s = _GL_STATE
    if not isinstance(enabled, bool):
        return 400, {"ok": False, "error": 'need {"enabled": true|false}'}
    if not enabled:
        with _GL_SWITCH:
            with _GL_LOCK:
                if s["pending"]:
                    s["withdrawn"].add(s["pending"]["id"])
                    s["pending"].clear()
            try:
                apply(False)
            except Exception as exc:
                return 500, {"ok": False, "error": f"could not save the setting "
                                                   f"({type(exc).__name__})"}
        _audit("briefing.goal_links.off", {})
        return 200, dict(ok=True, goal_links=goal_links_status(), waiting=False,
                         message="Done - the briefing no longer compares your goals "
                                 "with today's calendar and to-do list.")
    with _GL_LOCK:
        waiting = bool(s["pending"])
    if goal_links_on() and not waiting:
        return 200, dict(ok=True, goal_links=goal_links_status(), waiting=False,
                         message="The briefing already compares your goals with today.")
    tier = tier_of(CHANGES_ACTION)
    if tier != "ask":
        return 503, {"ok": False, "error": (
            f"{CHANGES_ACTION} is tier {tier!r} in jarvis-framework.toml; this needs a "
            f"person to say yes, so it must be 'ask'")}
    with _GL_LOCK:
        pid = None if s["pending"] else uuid.uuid4().hex
        if pid is not None:
            s["pending"].update(id=pid, since=time.time())
            s["latest"]["id"] = pid
    if pid is None:
        return 202, dict(ok=True, goal_links=goal_links_status(), waiting=True,
                         message="A card to turn this on is already waiting for your "
                                 "approval.")
    try:
        spawn(lambda: _goal_links_decide(pid, apply, gate, tier_of))
    except Exception:
        with _GL_LOCK:
            s["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, dict(ok=True, goal_links=goal_links_status(), waiting=True,
                     message="Waiting for your approval on a card, on your PC or phone.")


def _goal_links_reset_for_tests() -> None:
    with _GL_LOCK:
        for v in _GL_STATE.values():
            v.clear()


_G_ON = re.compile(r"(?:turn|switch)\s+on\s+(?:the\s+)?goals\s+and\s+(?:my\s+)?day"
                   r"(?:\s+(?:in|of|for|to)\s+(?:my\s+)?(?:morning\s+)?briefing)?"
                   r"|add\s+(?:the\s+)?goals\s+and\s+(?:my\s+)?day\s+to\s+(?:my\s+)?"
                   r"(?:morning\s+)?briefing")
_G_OFF = re.compile(r"(?:turn|switch)\s+off\s+(?:the\s+)?goals\s+and\s+(?:my\s+)?day"
                    r"(?:\s+(?:in|of|for|to|from)\s+(?:my\s+)?(?:morning\s+)?briefing)?"
                    r"|(?:remove|drop)\s+(?:the\s+)?goals\s+and\s+(?:my\s+)?day\s+from\s+"
                    r"(?:my\s+)?(?:morning\s+)?briefing")
_G_STATUS = re.compile(r"is\s+(?:the\s+)?goals\s+and\s+(?:my\s+)?day\s+(?:part\s+)?on"
                       r"(?:\s+in\s+my\s+(?:morning\s+)?briefing)?")


def run_goal_links_phrase(kind: str) -> str:
    if kind == "status":
        return ("Yes, each goal in the briefing says whether today's calendar or "
                "to-do list mentions its next step."
                if goal_links_on() else
                "No, it is off. Say \"turn on goals and my day in my briefing\" to add "
                "it (it asks you to approve a card first).")
    code, body = request_goal_links(kind == "on")
    return str(body.get("message") or body.get("error") or "That did not work.")


# --------------------------------------------------------------------------
#   Sleep and steps from the owner's OWN Home Assistant (2026-12-08, owner's
#   choice, narrow v1): read-only context in the briefing, one switch each
# --------------------------------------------------------------------------
# Each source (sleep, steps) is OFF until the owner names ONE Home Assistant
# sensor for it and approves ONE card; the two switches are separate. The
# briefing then shows that sensor's current value as it is - "Sleep: 7.2 h" -
# with no score, no verdict, no advice and no comparison. Nothing is kept: the
# value is read when the briefing is made and lives in the briefing's memory
# only; only the sensor's NAME and the switch are saved (home-signals.json).
# Read through the same `home_read` gate action as the weather (so a PC that
# asks for a yes on every Home Assistant read leaves it out and says so),
# sensors only (a lock or a door is refused), outside text, never learned as
# memory, never sent to a model. The phone's own health data is NOT used.

SIGNALS_TITLE = "Sleep and steps"
SIGNAL_SOURCES = {"sleep": "Sleep", "steps": "Steps"}
SIGNAL_CARD_FMT = "\n".join([
    "Show your {label} in the morning briefing?",
    "",
    "Each time the briefing is made, Jarvis would read ONE sensor from your own Home "
    "Assistant, {entity}, and show its value as it is. Nothing is kept except the "
    "sensor's name, nothing leaves your PC and nothing goes to the AI model. Jarvis "
    "never scores it or gives advice about it.",
    "",
    "If you did not just do this, say no.",
    "",
    "If you say no: nothing changes.",
])
SIGNAL_LAST_WORDS = {
    "enabled": "You approved the card, so the briefing shows it.",
    "denied": "The card was turned down, so nothing changed.",
    "timed_out": "Nobody answered the card in time, so nothing changed.",
    "refused": "Your PC's settings do not let this be approved, so nothing changed.",
    "withdrawn": "You turned it off while the card waited, so approving it changed nothing.",
    "failed": "It was approved, but the setting could not be saved, so nothing changed.",
}
_SENSOR_ID = re.compile(r"^sensor\.[a-z0-9_]{1,80}$")


def signals_path():
    return _config_dir() / "home-signals.json"


_SIG_LOCK = threading.Lock()
_SIG_SWITCH = threading.Lock()
_SIG_STATE: dict = {"pending": {}, "withdrawn": set(), "last": {}, "latest": {}}


def signals_setting() -> dict:
    """{"sleep": {"on", "entity"}, "steps": {...}}. A missing, unreadable or
    damaged file is everything off."""
    import json
    out = {k: {"on": False, "entity": ""} for k in SIGNAL_SOURCES}
    try:
        doc = json.loads(signals_path().read_text(encoding="utf-8"))
    except Exception:
        return out
    if not isinstance(doc, dict):
        return out
    for k in SIGNAL_SOURCES:
        d = doc.get(k)
        if isinstance(d, dict) and isinstance(d.get("entity"), str) \
                and _SENSOR_ID.match(d["entity"]):
            out[k] = {"on": d.get("on") is True, "entity": d["entity"]}
    return out


def _write_signal(source: str, on: bool, entity: str) -> dict:
    import json
    import os
    with _SETTINGS_LOCK:
        cur = signals_setting()
        cur[source] = {"on": bool(on), "entity": entity}
        p = signals_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(cur), encoding="utf-8")
        os.replace(tmp, p)
    return {"ok": True, "on": bool(on)}


def _signals_wanted() -> dict:
    return {k: v for k, v in signals_setting().items() if v["on"] and v["entity"]}


def _signals_ready(deps: Deps) -> str:
    """"" when Home Assistant is set up and its reads need no person, else
    one plain reason."""
    if WEATHER_TOOL not in deps.tools_enabled() or not _env(deps, "JARVIS_HOME_URL"):
        return "Home Assistant is not set up for Jarvis on this PC."
    if deps.tier_of(WEATHER_ACTION) not in ("auto", "notify"):
        return "your settings ask for a yes each time Jarvis reads Home Assistant."
    return ""


def _signal_line(label: str, entity: str, st: Optional[dict]) -> str:
    import json
    if not st:
        return f"{label}: not read ({entity} gave no answer)."
    value = _clean(st.get("state"), 40)
    if not value or value.lower() in ("unknown", "unavailable", "none"):
        return f"{label}: not available right now ({entity})."
    unit = ""
    try:
        attrs = json.loads(st.get("attributes") or "{}")
        unit = _clean(attrs.get("unit_of_measurement"), 12) if isinstance(attrs, dict) else ""
    except Exception:
        unit = ""
    return f"{label}: {value}{(' ' + unit) if unit else ''}"


def _read_signals(deps: Deps, purpose: str = "the morning briefing") -> dict:
    """One read of the named sensors, through the gate as `home_read`."""
    wanted = _signals_wanted()
    if not wanted:
        return _section("signals", SIGNALS_TITLE, "empty", "")
    why = _signals_ready(deps)
    if why:
        return _section("signals", SIGNALS_TITLE, "refused", f"Not read: {why}")
    import jarvis_home as HOME
    p = HOME.plan_states([v["entity"] for v in wanted.values()])
    if p.reason_empty:
        return _section("signals", SIGNALS_TITLE, "failed",
                        f"Not read: {_clean(p.reason_empty, 200).rstrip('.')}.")
    text = HOME.describe(p)
    try:
        v = deps.gate(WEATHER_ACTION, {"text": text, "for": purpose}, text)
    except Exception:
        v = None
    if getattr(v, "allowed", False) is not True:
        return _section("signals", SIGNALS_TITLE, "refused",
                        "Not read: the approval gate did not let this read run.")
    out = HOME.run(p, fetch=deps.home_fetch, approved=True)
    if not out.get("ok"):
        return _section("signals", SIGNALS_TITLE, "failed",
                        f"Not read: {_clean(str(out.get('reason') or 'Home Assistant did not answer'), 200).rstrip('.')}.")
    by_id = {s.get("entity_id"): s for s in out.get("states") or [] if isinstance(s, dict)}
    items = [_signal_line(SIGNAL_SOURCES[k], v["entity"], by_id.get(v["entity"]))
             for k, v in wanted.items()]
    return _section("signals", SIGNALS_TITLE, "ok", "From your own Home Assistant.", items)


def signals_status() -> dict:
    with _SIG_LOCK:
        waiting = dict(_SIG_STATE["pending"])
        last = dict(_SIG_STATE["last"]) or None
    return {"sources": signals_setting(), "waiting": bool(waiting), "last": last}


def _signal_finish(pid: str, source: str, outcome: str, why: str = "") -> None:
    s = _SIG_STATE
    with _SIG_LOCK:
        if s["pending"].get("id") == pid:
            s["pending"].clear()
        s["withdrawn"].discard(pid)
        if s["latest"].get("id") not in (None, pid):
            return
        s["last"].clear()
        s["last"].update(source=source, outcome=outcome, why=why, at=time.time(),
                         message=SIGNAL_LAST_WORDS.get(outcome, ""))
    _audit("briefing.signals.card", {"source": source, "outcome": outcome})


def _signal_decide(pid: str, source: str, entity: str, apply: Callable, gate: Callable,
                   tier_of: Callable[[str], str]) -> None:
    card = SIGNAL_CARD_FMT.format(label=SIGNAL_SOURCES[source].lower(), entity=entity)
    detail = {"text": card, "what": f"show {SIGNAL_SOURCES[source].lower()} from Home "
                                    f"Assistant in the morning briefing",
              "setting": "briefing signals", "to": True}
    try:
        v = gate(CHANGES_ACTION, detail, card)
    except Exception as exc:
        return _signal_finish(pid, source, "refused",
                              f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    allowed = getattr(v, "allowed", False) is True
    outcome = getattr(v, "outcome", None)
    if outcome is None:
        outcome = "approved" if (allowed and vtier == "ask") else "refused"
    if vtier != "ask" or tier_of(CHANGES_ACTION) != "ask":
        return _signal_finish(pid, source, "refused",
                              f"the gate answered at tier {vtier!r}, not a person saying yes")
    if not (allowed and outcome == "approved"):
        if outcome in ("denied", "timed_out"):
            return _signal_finish(pid, source, outcome)
        return _signal_finish(pid, source, "refused", str(getattr(v, "reason", "refused"))[:200])
    with _SIG_SWITCH:
        with _SIG_LOCK:
            withdrawn = pid in _SIG_STATE["withdrawn"]
        if withdrawn:
            return _signal_finish(pid, source, "withdrawn")
        try:
            out = apply(source, True, entity) or {}
        except Exception as exc:
            return _signal_finish(pid, source, "failed", type(exc).__name__)
        if out.get("ok") is False or out.get("on") is not True:
            return _signal_finish(pid, source, "failed")
        _signal_finish(pid, source, "enabled")


def request_signal(source, enabled, entity: str = "", *, gate: Optional[Callable] = None,
                   tier_of: Optional[Callable[[str], str]] = None,
                   spawn: Optional[Callable] = None,
                   apply: Optional[Callable] = None) -> tuple:
    """Turn one source on (names its sensor; ONE card) or off (at once).
    Returns (code, body)."""
    gate = gate or _senders_gate
    tier_of = tier_of or _senders_tier
    spawn = spawn or _spawn
    apply = apply or _write_signal
    s = _SIG_STATE
    if source not in SIGNAL_SOURCES or not isinstance(enabled, bool):
        return 400, {"ok": False, "error": 'need a source ("sleep" or "steps") and '
                                           '{"enabled": true|false}'}
    cur = signals_setting()[source]
    if not enabled:
        with _SIG_SWITCH:
            with _SIG_LOCK:
                if s["pending"]:
                    s["withdrawn"].add(s["pending"]["id"])
                    s["pending"].clear()
            try:
                apply(source, False, cur["entity"])
            except Exception as exc:
                return 500, {"ok": False, "error": f"could not save the setting "
                                                   f"({type(exc).__name__})"}
        _audit("briefing.signals.off", {"source": source})
        return 200, dict(ok=True, signals=signals_status(), waiting=False,
                         message=f"Done - the briefing no longer shows "
                                 f"{SIGNAL_SOURCES[source].lower()}.")
    entity = str(entity or cur["entity"] or "").strip().lower()
    if not _SENSOR_ID.match(entity):
        return 400, {"ok": False, "error": (
            f"say which Home Assistant sensor holds your {SIGNAL_SOURCES[source].lower()}, "
            f"for example \"use sensor.my_sleep for sleep in my briefing\". Only sensors "
            f"(sensor.something) can be used.")}
    if cur["on"] and cur["entity"] == entity:
        return 200, dict(ok=True, signals=signals_status(), waiting=False,
                         message=f"The briefing already shows {SIGNAL_SOURCES[source].lower()}.")
    tier = tier_of(CHANGES_ACTION)
    if tier != "ask":
        return 503, {"ok": False, "error": (
            f"{CHANGES_ACTION} is tier {tier!r} in jarvis-framework.toml; this needs a "
            f"person to say yes, so it must be 'ask'")}
    with _SIG_LOCK:
        pid = None if s["pending"] else uuid.uuid4().hex
        if pid is not None:
            s["pending"].update(id=pid, since=time.time())
            s["latest"]["id"] = pid
    if pid is None:
        return 202, dict(ok=True, signals=signals_status(), waiting=True,
                         message="A card to turn this on is already waiting for your approval.")
    try:
        spawn(lambda: _signal_decide(pid, source, entity, apply, gate, tier_of))
    except Exception:
        with _SIG_LOCK:
            s["pending"].clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, dict(ok=True, signals=signals_status(), waiting=True,
                     message="Waiting for your approval on a card, on your PC or phone.")


def _signals_reset_for_tests() -> None:
    with _SIG_LOCK:
        for v in _SIG_STATE.values():
            v.clear()


_SIG_WORD = r"(?P<src>sleep|steps)"
_SIG_BRIEF = r"(?:in|to|on)\s+(?:my\s+)?(?:morning\s+)?briefing"
_SIG_ON = re.compile(r"(?:use|show|add)\s+(?P<ent>sensor\.[a-z0-9_]{1,80})\s+(?:for|as)\s+(?:my\s+)?"
                     + _SIG_WORD + r"\s+" + _SIG_BRIEF
                     + r"|(?:turn|switch)\s+on\s+(?:my\s+)?"
                     + _SIG_WORD.replace("src", "src2") + r"\s+" + _SIG_BRIEF)
_SIG_OFF = re.compile(r"(?:turn|switch)\s+off\s+(?:my\s+)?" + _SIG_WORD + r"\s+" + _SIG_BRIEF)
_SIG_STATUS = re.compile(r"is\s+(?:my\s+)?" + _SIG_WORD + r"\s+" + _SIG_BRIEF)


def parse_signal_phrase(sentence: str):
    s = str(sentence or "").strip().lower().rstrip(".!?")
    if not s or len(s) > 120:
        return None
    for rx, kind in ((_SIG_ON, "on"), (_SIG_OFF, "off"), (_SIG_STATUS, "status")):
        m = rx.fullmatch(s)
        if m:
            g = m.groupdict()
            return kind, {"source": g.get("src") or g.get("src2"), "entity": g.get("ent") or ""}
    return None


def run_signal_phrase(kind: str, fields: dict) -> str:
    source = str(fields.get("source") or "")
    if kind == "status":
        cur = signals_setting().get(source)
        if cur and cur["on"]:
            return f"Yes, the briefing shows {source} from {cur['entity']}."
        return (f"No, {source} is not in the briefing. Say \"use sensor.your_{source}_sensor "
                f"for {source} in my briefing\" to add it (it asks you to approve a card).")
    code, body = request_signal(source, kind == "on", str(fields.get("entity") or ""))
    return str(body.get("message") or body.get("error") or "That did not work.")


# --------------------------------------------------------------------------
#   Routes (briefing.patch hands the request here)
# --------------------------------------------------------------------------

def setups(sched=None) -> list:
    """The briefing jobs on the list (active, paused, or waiting for a card)."""
    sched = sched or S.get()
    return [j for j in sched.listed() if j.get("kind") == KIND]


def handle_get(sched=None, deps: Optional[Deps] = None) -> tuple:
    """GET /api/briefing - the latest briefing (or null), whether one is
    being put together, the briefing jobs, and what a briefing includes.
    Behind the token: the lines are the owner's own day."""
    return 200, {"available": True, "briefing": latest(), "building": building(),
                 "setups": setups(sched), "sources": sources(deps),
                 "senders": senders_status(),
                 "title": TITLE, "lock_screen": LOCK_SCREEN, "empty": EMPTY}


def handle_now(body=None, sched=None, deps: Optional[Deps] = None) -> tuple:
    """POST /api/briefing/now {} - put one together now and answer with it.
    Reads only (it is not held on a stale link in either app, like every
    read). Up to READ_DEADLINE seconds when the calendar or mail server is
    slow.

    {"missed": true} - "What did I miss?" instead (build_missed): since the
    owner last looked, which this counts as looking. Not kept as the latest
    briefing. A PC from before it ignores the field and answers a briefing
    (source "now"), and both apps then say it has no "What did I miss?"."""
    if body is not None and not isinstance(body, dict):
        return 400, {"ok": False, "error": "need a JSON object"}
    # B5-c: the route is a live entry point, so a caller that passes no deps
    # (every real caller) gets the PC's own read-only Pulse suppliers. Tests
    # pass their own Deps and never reach a real source.
    deps = deps or live_deps()
    if isinstance(body, dict) and body.get("missed") is True:
        try:
            m = build_missed(sched=sched, deps=deps, since=touch())
        except Exception as exc:
            return 500, {"ok": False, "error": type(exc).__name__}
        return 200, {"ok": True, "briefing": m}
    try:
        b = make(sched=sched, deps=deps, source="now")
    except Exception as exc:
        return 500, {"ok": False, "error": type(exc).__name__}
    return 200, {"ok": True, "briefing": b}


def handle_senders(body) -> tuple:
    """POST /api/briefing/senders {"enabled": bool} - "Show who new emails
    are from". OFF at once; ON through ONE approval card (SENDERS above).
    Both apps hold ON on a stale link, and let OFF through."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": 'need {"enabled": true|false}'}
    return request_senders(body.get("enabled"))
