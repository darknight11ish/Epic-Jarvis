"""The right fact at the right moment: saved facts on the 2-minute prep cards.

The second item of the owner's second "add everything" list (2026-12-12,
"Build all of them"). The morning brief already builds a "2-minute prep" card
for each meeting with a place on the day (`jarvis_calendar.meeting_prep`,
`jarvis_briefing.build_meeting_prep_cards`), but nothing ever filled its two
looks, so every card said "missing: notes, people". This fills them from what
Atlas has already saved, at the moment it matters:

  * **people**: someone Atlas knows who is named in the event's title or place,
    with up to two of their newest saved facts ("Sam: prefers mornings");
  * **notes**: up to three other saved facts that share a telling word with
    the event ("dentist" -> "my dentist is Dr. Lee on 5th Avenue").

What it reads and what it does not:

  * Saved facts only, through the memory store's own public read, opened light
    (no meaning model on the morning path). No mail, no chat, no notes vault,
    no web, no model, no card and no write.
  * A fact marked sensitive is never shown here.
  * The event's words are outside text (an invite can come from anyone): they
    are only used to pick which saved facts to show, never shown as facts.
  * The prep cards are already withheld whole while App lock or "Hide memory
    lists and chat history" is on (`build_meeting_prep_cards` checks that FIRST
    and fails closed), so nothing here is shown on a hidden screen.
  * Everything stays on this PC; the brief reaches only the owner's own apps.
"""
from __future__ import annotations

import re
from typing import Callable, Optional

MAX_FACTS_PER_PERSON = 2
MAX_NOTES = 3
MAX_CHARS = 140
MAX_ROWS = 400

#: Words too common to tie a fact to an event.
_STOP = frozenset("""
    about after again also among around away back been before being call calls
    catch chat check daily does done each even every from have here into just
    like make many meet meeting meetings more most much must next only other
    over plan quick review same should since some sync team than that their
    them then there these they this those through time today tomorrow under
    until very want weekly were what when where which while will with would
    your yours mine monthly session update call sync standup stand online zoom
    teams google room office home
""".split())

_WORD = re.compile(r"[a-z][a-z0-9']{3,}")


def _clean(text, cap: int = MAX_CHARS) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= cap else s[:cap - 1].rstrip() + "…"


def words(text) -> set:
    """The telling words of a text: four letters or more, not a common word."""
    return {w.strip("'") for w in _WORD.findall(str(text or "").casefold())
            if w.strip("'") not in _STOP and len(w.strip("'")) >= 4}


def event_text(event) -> str:
    if not isinstance(event, dict):
        return ""
    return _clean(f"{event.get('summary') or ''} {event.get('location') or ''}", 400)


def usable_rows(rows) -> list:
    """Saved facts that may be shown: with words, and never one marked sensitive."""
    out = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        if r.get("sensitive") or str(r.get("topic") or "").casefold() == "sensitive":
            continue
        text = _clean(r.get("text"))
        if text:
            out.append({"id": r.get("id"), "text": text})
    return out


def read_rows(store) -> list:
    """The current saved facts through the store's public read, or none."""
    try:
        try:
            rows = store.current_facts(limit=MAX_ROWS, topics="use")
        except TypeError:                                   # an older store
            rows = store.current_facts(limit=MAX_ROWS)
    except Exception:                                       # noqa: BLE001
        return []
    return usable_rows(rows)


def _sort_key(row) -> tuple:
    try:
        return (-int(row.get("id") or 0),)
    except (TypeError, ValueError):
        return (0,)


def people_for(event, rows: list, people: list) -> list:
    """`"Name: fact"` lines for each known person named in the event, newest facts first."""
    import jarvis_people_crm as PC
    hay = event_text(event)
    if not hay:
        return []
    out = []
    for person in people or []:
        if not isinstance(person, dict):
            continue
        name = PC.clean_name(person.get("name"))
        if not name:
            continue
        forms = PC.name_forms(name, person.get("aliases"))
        if not PC.mentions(hay, forms):
            continue
        theirs = sorted((r for r in rows if PC.mentions(r["text"], forms)), key=_sort_key)
        if theirs:
            out.extend(_clean(f"{name}: {r['text']}") for r in theirs[:MAX_FACTS_PER_PERSON])
        else:
            out.append(name)
    return out


def notes_for(event, rows: list, skip: Optional[set] = None) -> list:
    """Up to MAX_NOTES saved facts that share a telling word with the event."""
    want = words(event_text(event))
    if not want:
        return []
    skip = skip or set()
    scored = []
    for r in rows:
        if r["text"] in skip:
            continue
        shared = len(want & words(r["text"]))
        if shared:
            scored.append((-shared, _sort_key(r), r["text"]))
    scored.sort()
    return [t for _s, _k, t in scored[:MAX_NOTES]]


def providers(open_store: Optional[Callable] = None,
              known_people: Optional[Callable] = None) -> tuple:
    """`(prep_people, prep_notes)` for `jarvis_briefing.Deps`.

    The store is opened once, on the first card, and its facts are read once for
    the whole brief. A store that cannot be opened makes both looks answer None,
    which the card shows as "missing" rather than as "nothing to know".
    """
    cache: dict = {}

    def _load() -> bool:
        if "rows" in cache:
            return cache["rows"] is not None
        try:
            import jarvis_people_crm as PC
            store = (open_store or (lambda: PC._memory_store(light=True)))()
            cache["rows"] = read_rows(store)
            cache["people"] = (known_people() if known_people is not None
                               else PC._read_known_people(store=store))
        except Exception:                                   # noqa: BLE001
            cache["rows"] = None
            cache["people"] = []
        return cache["rows"] is not None

    def prep_people(event):
        if not _load():
            return None
        return people_for(event, cache["rows"], cache["people"])

    def prep_notes(event):
        if not _load():
            return None
        used = {line.split(": ", 1)[-1] for line in people_for(event, cache["rows"], cache["people"])}
        return notes_for(event, cache["rows"], skip=used)

    return prep_people, prep_notes
