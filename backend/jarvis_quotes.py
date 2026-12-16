"""Quotes (2026-11-05): a local corpus of public-domain quotations, a `quote`
kind on the one scheduler, and the words "send me a quote" answers with.

WHAT THIS IS, AND WHAT IT IS NOT
================================
A quotation is a short excerpt from a work that is out of copyright. The
corpus is a JSON file beside this module (`quotes_corpus.json`), read once at
import. Nothing is fetched, no model is called, nothing leaves this PC, and
nothing is written: the picker below is pure arithmetic on the day number, so
the same day gives the same quote on every run and on every copy of this file.

THE LICENCES
============
Every entry carries a `licence` from `LICENCES`. Only two are allowed, and
neither asks anything of a reader:

  public-domain   the work was first published in or before 1929, so it is out
                  of copyright in the United States (works published through
                  1929 entered the public domain on 2025-01-01), and the text
                  is taken from a public-domain edition or transcription.
  cc0-1.0         the same, from a Standard Ebooks edition, which dedicates
                  its own editorial work to the public domain (CC0 1.0).

Every entry also carries who said it, in what work, and in what year. Those
three are required fields: a quotation that cannot be attributed is refused at
load time, because "someone wise once said" is a rumour with a font. A quote
from a model would be the worst failure this feature could have - a confident,
well-formed sentence attributed to somebody who never said it - so no model
ever writes one of these.

WHERE THE TEXT COMES FROM
=========================
`source_id` is "<scheme>:<work-slug>". The scheme names the kind of edition the
words were taken from; the slug names the work. The schemes are:

  se        Standard Ebooks (CC0 edition)
  pg        Project Gutenberg (the public-domain body text, with every
            Gutenberg header, footer, licence paragraph and trademark
            reference removed - see `GUTENBERG_MARKS`, which the loader
            refuses)
  ws        a Wikisource page that states the work is public domain
  bartlett  a nineteenth-century edition of Bartlett's Familiar Quotations

Wikiquote, ZenQuotes, quotable and the general quote websites are deliberately
NOT used: Wikiquote's selection is CC BY-SA and much of it is fair use,
ZenQuotes is all rights reserved, and quotable publishes no data licence. The
reasoning is in docs/ARCHITECTURE.md, "Quotes".

THE PICKER
==========
`pick(day)` is `(day * STEP + OFFSET) % SIZE`. STEP shares no factor with the
corpus size (`math.gcd(STEP, SIZE) == 1`), so walking day by day visits every
entry exactly once before any entry repeats - with no state file, no "last
quote" record, and nothing to keep in step between the PC and the phone. A
plain `day % SIZE` was refused: it makes consecutive days adjacent entries,
which reads as a pattern.

THE SCHEDULER
=============
`quote` is a KIND of job on jarvis_schedule's one clock (register_kind), so a
scheduled quote has the same missed-while-off rule, the same `schedule` event
and the same Coming up list as a reminder. A REPEATING quote asks ONE
`schedule_repeat` card (repeatable=True, plain_repeat left off), the same card
the morning briefing raises; a one-off needs none. When it goes off, the
scheduler publishes its usual state:"fired" event, and this kind's `say` adds
the words for that firing - one event, no "ready" step, because unlike a
briefing there is nothing to assemble.
"""
from __future__ import annotations

import datetime
import json
import math
from pathlib import Path
from typing import Optional

try:
    import jarvis_schedule as S
except Exception:                                    # pragma: no cover - tests
    S = None

#: The file beside this module. It travels with the module (BESIDE in
#: tools/gen_base_from_backend.py), so a fresh install finds it too.
CORPUS_NAME = "quotes_corpus.json"

#: The only licences an entry may carry. Both ask nothing of a reader.
LICENCES = frozenset({"public-domain", "cc0-1.0"})

#: The edition families a source_id may name. See the module docstring.
SOURCES = {
    "se": "Standard Ebooks, CC0 edition",
    "pg": "Project Gutenberg public-domain text, Gutenberg marks removed",
    "ws": "Wikisource page stating the work is public domain",
    "bartlett": "Bartlett's Familiar Quotations, nineteenth-century edition",
}

#: The newest year a work may have been published in and still be in here:
#: works published through 1929 are out of copyright in the United States.
MAX_YEAR = 1929

#: The required fields, in the order the file holds them.
FIELDS = ("text", "author", "work", "year", "source_id", "licence")

#: A Gutenberg ebook is the public-domain text PLUS a trademark and licence
#: wrapper. The wrapper must never travel with a quotation, so the loader
#: refuses any entry whose words carry a trace of it.
GUTENBERG_MARKS = ("project gutenberg", "gutenberg-tm", "gutenberg.org",
                   "gutenberg literary", "*** start of", "*** end of")

#: How long one answer may be. A quote is short; anything longer is a mistake.
MAX_TEXT = 300
MAX_AUTHOR = 80
MAX_WORK = 120

#: A day, in seconds (the scheduler's own clock, not used by the picker).
DAY = 86400

#: The picker's fixed step and offset. STEP is chosen at load so that it shares
#: no factor with the corpus size; see `_step`.
OFFSET = 11


def _step(size: int) -> int:
    """A step that shares no factor with `size`, so day by day walks the whole
    corpus before repeating. 17 first (a prime, so it only fails on a size
    divisible by 17), then smaller primes, then 1 - which is coprime with
    everything and is the honest last resort."""
    for step in (17, 13, 11, 7, 5, 3, 1):
        if math.gcd(step, size) == 1:
            return step
    return 1


def _clean(text: str) -> str:
    return " ".join(str(text).split())


def _check(entry: dict, where: str) -> dict:
    """One entry, validated. A missing author or work is a load-time error,
    never a quote that says "Unknown"."""
    if not isinstance(entry, dict):
        raise ValueError(f"{where}: an entry must be an object")
    missing = [key for key in FIELDS if key not in entry]
    if missing:
        raise ValueError(f"{where}: missing {', '.join(missing)}")
    extra = [key for key in entry if key not in FIELDS]
    if extra:
        raise ValueError(f"{where}: unexpected {', '.join(sorted(extra))}")
    for key in ("text", "author", "work", "source_id", "licence"):
        if not isinstance(entry[key], str) or not _clean(entry[key]):
            raise ValueError(f"{where}: {key} must be words")
        if entry[key] != _clean(entry[key]):
            raise ValueError(f"{where}: {key} has stray spaces")
    if len(entry["text"]) > MAX_TEXT:
        raise ValueError(f"{where}: the quote is longer than {MAX_TEXT} characters")
    if len(entry["author"]) > MAX_AUTHOR:
        raise ValueError(f"{where}: the author is longer than {MAX_AUTHOR} characters")
    if len(entry["work"]) > MAX_WORK:
        raise ValueError(f"{where}: the work is longer than {MAX_WORK} characters")
    year = entry["year"]
    if isinstance(year, bool) or not isinstance(year, int):
        raise ValueError(f"{where}: year must be a whole number")
    if not 1 <= year <= MAX_YEAR:
        raise ValueError(f"{where}: {year} is not a public-domain year (1-{MAX_YEAR})")
    licence = entry["licence"]
    if licence not in LICENCES:
        raise ValueError(f"{where}: {licence!r} is not one of {sorted(LICENCES)}")
    scheme = str(entry["source_id"]).split(":", 1)[0]
    if ":" not in entry["source_id"] or scheme not in SOURCES:
        raise ValueError(f"{where}: source_id must be <{'|'.join(SOURCES)}>:<work>")
    folded = _clean(entry["text"]).lower()
    for mark in GUTENBERG_MARKS:
        if mark in folded:
            raise ValueError(f"{where}: the words still carry {mark!r}")
    return dict(entry)


def load(path: Optional[Path] = None) -> tuple:
    """The corpus, validated. Raises ValueError on anything that would make a
    quotation unattributable, unlicensed or not public domain."""
    where = Path(path) if path is not None else Path(__file__).resolve().with_name(CORPUS_NAME)
    raw = json.loads(where.read_text(encoding="utf-8"))
    rows = raw.get("quotes") if isinstance(raw, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{where.name}: no quotes")
    seen = set()
    out = []
    for index, row in enumerate(rows, 1):
        entry = _check(row, f"{where.name} #{index}")
        key = _clean(entry["text"]).lower()
        if key in seen:
            raise ValueError(f"{where.name} #{index}: the same words are already in the corpus")
        seen.add(key)
        out.append(entry)
    return tuple(out)


CORPUS = load()
SIZE = len(CORPUS)
STEP = _step(SIZE)
assert math.gcd(STEP, SIZE) == 1, "the picker would not visit every quote"


def day_index(now: Optional[float] = None) -> int:
    """The PC's local day, as one whole number, so the same calendar day gives
    the same quote from midnight to midnight (the picker is stateless)."""
    if now is None:
        return datetime.date.today().toordinal()
    return datetime.date.fromtimestamp(float(now)).toordinal()


def pick(day: int) -> dict:
    """The quote for one day number - the same one every time, everywhere."""
    return CORPUS[(int(day) * STEP + OFFSET) % SIZE]


def for_now(now: Optional[float] = None) -> dict:
    """The quote for right now."""
    return pick(day_index(now))


def byline(entry: dict) -> str:
    """"Author - Work (Year)", the line that makes it a quote and not a
    sentence somebody made up."""
    return f"{entry['author']} - {entry['work']} ({entry['year']})"


def line(entry: dict) -> str:
    """The words and the attribution as one string - what a chat answer, a
    notification body and a coming-up row all show."""
    return f"{entry['text']} - {byline(entry)}"


def today_line(now: Optional[float] = None) -> str:
    return line(for_now(now))


# --------------------------------------------------------------------------
#   The schedule kind
# --------------------------------------------------------------------------
# The shape is the morning briefing's (jarvis_briefing.py): owner-listed, one
# kind on the one clock, repeatable through the ONE schedule_repeat card. The
# one addition is `say`: the words for THIS firing. A quote is different every
# day, so the job's own text would be the first day's quote forever; the
# scheduler puts `say`'s words on the fired event instead, as an additive key
# an older client ignores, and both apps read it before the job's text.

KIND = "quote"
NOUN = "quote of the day"
#: All a locked phone, or a toast while App lock is on, may show.
LOCK_SCREEN = "Jarvis: a quote is ready."
CARD_NOTE = (
    "Each time, Jarvis picks a quote from a list kept on your PC - real, "
    "public-domain quotations with the author, the work and the year. The same "
    "day always gives the same quote, and nothing is written down to remember it.",
    "Nothing is sent anywhere, no AI model is asked for the words, and the "
    "list is never downloaded or updated by itself.",
)


def _say(job_id: str) -> str:
    """The words for one firing: the quote for the day the SCHEDULER says it is.

    Never `time.time()` directly: a job missed while the PC was off goes off
    late, and the words belong to the day it actually went off on, which is the
    scheduler's own clock. The same clock both apps read the row's "next" from.
    """
    now = None
    try:
        sched = S.get() if S is not None else None
        if sched is not None and callable(getattr(sched, "now", None)):
            now = sched.now()
    except Exception:
        now = None
    return today_line(now)


def setups(sched=None) -> list:
    """The quote jobs on the list (active, paused, or waiting for a card) -
    the same shape jarvis_briefing.setups returns."""
    sched = sched or (S.get() if S is not None else None)
    if sched is None:
        return []
    return [j for j in sched.listed() if j.get("kind") == KIND]


if S is not None:
    S.register_kind(KIND, NOUN, LOCK_SCREEN, has_text=False, owner_listed=True,
                    repeatable=True, card_note=CARD_NOTE, say=_say,
                    about=("A quote arrives as one notification with the words in it - "
                           "there is nothing to put together, so it does not wait.",
                           "A quote in a chat is word for word from the same list; "
                           "no AI model writes one."))


# ==========================================================================
#   YOUR OWN LIST, AND HOW OFTEN (2026-12-12)
# ==========================================================================
# THE OWNER'S REQUEST, 2026-12-12, in his own words: "I also like insightful
# quotes and would like atlas to randomly choose one and present it in a
# notification on my phone. I have a huge list", then "Id like to choose the
# quote frequency".
#
# So three things are added beside the built-in list above, and nothing above
# changes:
#
#   1. HIS OWN LIST. Pasted, sent as a text or CSV file, or said one at a time
#      in chat. It is kept in `my_quotes.json` in the same folder as memory.db,
#      on this PC only. When it holds anything, every quote this section sends
#      comes from it; while it is empty, the built-in list above is used.
#
#   2. NO REPEATS UNTIL THE LIST HAS CYCLED. A shuffled "bag" of every quote:
#      each one sent is taken out of the bag, and only when the bag is empty is
#      it refilled - in a new random order, never starting with the one that was
#      sent last. That is a random choice that cannot show the same quote twice
#      in a row or twice in one pass.
#
#   3. HOW OFTEN, CHOSEN BY HIM. Off until he turns it on, and there is NO
#      default frequency: turning it on with no plan is refused with the
#      question, so both apps and chat ask "how often?" at that moment. A plan
#      is set times, or a number of random times inside a window, or a number
#      a week - on the days he picks. The PC's quiet hours ([notifications]
#      quiet_start/quiet_end, while quiet_enabled is on) are respected: a set
#      time inside them is skipped, and random times are only drawn outside
#      them.
#
# WHY A PLAN AND NOT SCHEDULER JOBS. The scheduler's repeats are whole days or
# weeks at one time, and each repeat asks a card. "Three random times between 9
# and 9 on weekdays" is neither, and a card for a quote would be a card that
# says "Atlas wants to do more" over a sentence nobody needs to approve. The
# older "send me a quote every morning at 8" still makes a scheduler job and
# still works exactly as before; this plan sits beside it.
#
# HOW IT REACHES THE PHONE. One `quotes` event, `{"state": "sent", "id",
# "text", "favorite", "at"}`, published when a planned time comes or when he
# asks for another. The phone's always-on link turns it into one notification
# with two buttons, Another and Favorite. The words are his own (or the
# public-domain list's), so they travel over the same private link everything
# else does; nothing is sent anywhere else, and no AI model writes a quote.

import os
import random
import re
import threading
import time as _time

try:
    import jarvis_framework as fw                     # the owner's config folder
except Exception:                                    # pragma: no cover - tests
    fw = None

try:
    import jarvis_notify_prefs as NP                 # the PC's quiet hours
except Exception:                                    # pragma: no cover - tests
    NP = None

MINE_NAME = "my_quotes.json"
#: The event both apps listen for.
EVENT = "quotes"

#: How big his list may be. A "huge list" of a few thousand fits many times.
MAX_MINE = 20000
#: One quote of his own, and its author.
MAX_MINE_TEXT = 600
MAX_MINE_AUTHOR = 120
#: The most text one import may carry (a pasted list or a file), in characters.
MAX_IMPORT_CHARS = 4_000_000

#: The plan's limits.
MAX_PER_DAY = 12
MAX_PER_WEEK = 50
MAX_TIMES = 12
#: Two quotes are never closer together than this, in minutes.
MIN_GAP = 20
#: A planned time missed while the PC was off is still sent if it is this
#: recent, in minutes; an older one is dropped, never sent late in a burst.
GRACE = 30
#: How often the ticker looks, in seconds.
TICK = 30

MODES = ("times", "random", "week")
MODE_WORDS = {
    "times": "at set times",
    "random": "at random times in a window",
    "week": "a few times a week, at random times in a window",
}
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

NEEDS_PLAN = ("Pick how often first: set times each day, a number of random "
              "times in a window each day, or a number of times a week.")
EMPTY_IMPORT = ("No quotes were found in that. Put one quote on each line, like: "
                "The best way out is always through. - Robert Frost")

_LOCK = threading.RLock()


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


def mine_path() -> Path:
    env = os.environ.get("JARVIS_MY_QUOTES")
    return Path(env) if env else _config_dir() / MINE_NAME


def _blank() -> dict:
    return {"version": 1, "quotes": [], "next_id": 1, "bag": [], "last": "",
            "favorites": [], "enabled": False, "plan": None,
            "fired": {"day": "", "done": []}, "sent": 0}


def _read() -> dict:
    """His file, or a blank one. A file that cannot be read is NEVER replaced
    by a blank one on the next write: `_write` refuses while `_broken` is set,
    so a hand edit gone wrong cannot cost him his list."""
    global _broken
    p = mine_path()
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
    out.update({k: raw[k] for k in out if k in raw})
    if not isinstance(out["quotes"], list):
        out["quotes"] = []
    out["quotes"] = [q for q in out["quotes"]
                     if isinstance(q, dict) and isinstance(q.get("id"), str)
                     and isinstance(q.get("text"), str) and q["text"].strip()]
    for key in ("bag", "favorites"):
        if not isinstance(out[key], list):
            out[key] = []
        out[key] = [str(x) for x in out[key] if isinstance(x, str)]
    if not isinstance(out["fired"], dict):
        out["fired"] = {"day": "", "done": []}
    out["enabled"] = out["enabled"] is True
    if out["plan"] is not None:
        try:
            out["plan"] = check_plan(out["plan"])
        except ValueError:
            out["plan"] = None
            out["enabled"] = False
    if not isinstance(out["next_id"], int) or isinstance(out["next_id"], bool):
        out["next_id"] = len(out["quotes"]) + 1
    return out


_broken = False

BROKEN_FILE = ("Your quote list file on the PC could not be read, so nothing was "
               "changed. Fix or move my_quotes.json in Atlas's settings folder.")


def _write(state: dict) -> None:
    if _broken:
        raise ValueError(BROKEN_FILE)
    p = mine_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


# --------------------------------------------------------------------------
#   Reading a list he pasted or sent as a file
# --------------------------------------------------------------------------

#: "- Author", "— Author", "– Author", "~ Author" at the end of a line.
_BYLINE = re.compile(r"^(?P<text>.+?)\s+(?:[-–—~]{1,2}|―)\s*(?P<author>[^-–—~]{1,%d})$"
                     % MAX_MINE_AUTHOR)
_NUMBERED = re.compile(r"^\s*(?:\d{1,6}[.)]|[*•])\s+")
_QUOTE_MARKS = "\"'“”‘’«»"


def _one_line(text: str) -> str:
    return " ".join(str(text or "").split())


def _strip_marks(text: str) -> str:
    text = text.strip()
    while len(text) >= 2 and text[0] in _QUOTE_MARKS and text[-1] in _QUOTE_MARKS:
        text = text[1:-1].strip()
    return text


def parse_line(line: str) -> Optional[dict]:
    """One line of a list -> {"text", "author"} or None. The author is optional:
    a line with no "- Name" at the end is kept with no author, never with a
    made-up one."""
    line = _one_line(_NUMBERED.sub("", str(line or ""), count=1))
    if not line or line.startswith("#"):
        return None
    author = ""
    m = _BYLINE.match(line)
    if m:
        text, author = m.group("text"), m.group("author").strip()
        # "Name, Book Title" stays as written; only quote marks are taken off.
        author = _strip_marks(author).strip(" ,;")
    else:
        text = line
    text = _strip_marks(text).strip()
    if not text:
        return None
    if len(text) > MAX_MINE_TEXT:
        return None
    if any(ord(c) < 32 for c in text + author):
        return None
    return {"text": text, "author": author[:MAX_MINE_AUTHOR]}


def _csv_rows(text: str) -> Optional[list]:
    """A CSV file with a header naming a quote column ("quote" or "text") and,
    optionally, an author column. None when it is not that shape, so the same
    text is read line by line instead."""
    import csv
    import io
    first = text.lstrip("﻿").split("\n", 1)[0].strip().lower()
    if "," not in first and "\t" not in first:
        return None
    delim = "\t" if "\t" in first and "," not in first else ","
    head = [h.strip().strip(_QUOTE_MARKS).lower() for h in first.split(delim)]
    quote_col = next((i for i, h in enumerate(head) if h in ("quote", "quotes", "text")), None)
    if quote_col is None:
        return None
    author_col = next((i for i, h in enumerate(head) if h in ("author", "by", "who", "source")),
                      None)
    reader = csv.reader(io.StringIO(text.lstrip("﻿")), delimiter=delim)
    rows = []
    for index, row in enumerate(reader):
        if index == 0:
            continue
        if quote_col >= len(row):
            rows.append(None)
            continue
        words = _strip_marks(_one_line(row[quote_col]))
        who = _one_line(row[author_col]) if author_col is not None and author_col < len(row) else ""
        if not words or len(words) > MAX_MINE_TEXT:
            rows.append(None)
            continue
        rows.append({"text": words, "author": _strip_marks(who)[:MAX_MINE_AUTHOR]})
    return rows


def parse_list(text: str) -> tuple:
    """A whole pasted list or file -> (quotes, unreadable_lines)."""
    text = str(text or "")
    if len(text) > MAX_IMPORT_CHARS:
        raise ValueError(f"That is more than {MAX_IMPORT_CHARS:,} characters. "
                         "Split it into smaller pieces.")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    rows = _csv_rows(text)
    if rows is not None:
        got = [r for r in rows if r is not None]
        return got, sum(1 for r in rows if r is None)
    got, bad = [], 0
    for raw in text.split("\n"):
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        one = parse_line(raw)
        if one is None:
            bad += 1
        else:
            got.append(one)
    return got, bad


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def import_list(text: str, *, replace: bool = False) -> dict:
    """Add a pasted list or a file's text to his list. Exact repeats (the same
    words, ignoring case and punctuation) are skipped, never added twice.
    `replace=True` puts the new list in place of the old one - the caller asks
    "are you sure?" first, because that cannot be undone."""
    got, bad = parse_list(text)
    with _LOCK:
        state = _read()
        if replace:
            if not got:
                raise ValueError(EMPTY_IMPORT)
            state["quotes"], state["bag"], state["favorites"], state["last"] = [], [], [], ""
        seen = {_key(q["text"]) for q in state["quotes"]}
        added = dupes = 0
        for q in got:
            k = _key(q["text"])
            if not k or k in seen:
                dupes += 1
                continue
            if len(state["quotes"]) >= MAX_MINE:
                raise ValueError(f"Your list can hold up to {MAX_MINE:,} quotes; "
                                 f"{added} were added before it was full.")
            qid = f"m{state['next_id']}"
            state["next_id"] += 1
            state["quotes"].append({"id": qid, "text": q["text"], "author": q["author"]})
            seen.add(k)
            added += 1
        if added == 0 and not got:
            raise ValueError(EMPTY_IMPORT)
        if added:
            # New quotes join the bag at random places, so they come up in this
            # pass instead of waiting for the whole list to cycle.
            fresh = [q["id"] for q in state["quotes"][-added:]]
            bag = list(state["bag"]) + fresh
            random.shuffle(bag)
            state["bag"] = bag
        _write(state)
        total = len(state["quotes"])
    said = f"Added {added} quote{'s' if added != 1 else ''}"
    extra = []
    if dupes:
        extra.append(f"{dupes} already on your list")
    if bad:
        extra.append(f"{bad} line{'s' if bad != 1 else ''} could not be read")
    if extra:
        said += " (" + ", ".join(extra) + ")"
    said += f". You have {total} of your own now."
    return {"ok": True, "added": added, "duplicates": dupes, "unreadable": bad,
            "total": total, "said": said}


def remove_quote(qid: str) -> dict:
    with _LOCK:
        state = _read()
        before = len(state["quotes"])
        state["quotes"] = [q for q in state["quotes"] if q["id"] != qid]
        if len(state["quotes"]) == before:
            raise ValueError("That quote is not on your list any more.")
        state["bag"] = [x for x in state["bag"] if x != qid]
        state["favorites"] = [x for x in state["favorites"] if x != qid]
        _write(state)
        return {"ok": True, "total": len(state["quotes"]), "said": "Removed that quote."}


def clear_list() -> dict:
    """Every quote of his own, gone. Both apps ask "are you sure?" first."""
    with _LOCK:
        state = _read()
        n = len(state["quotes"])
        state["quotes"], state["bag"], state["favorites"], state["last"] = [], [], [], ""
        _write(state)
    return {"ok": True, "total": 0,
            "said": f"Removed all {n} of your quotes. The built-in list is used until you add more."}


# --------------------------------------------------------------------------
#   Choosing one: the shuffled bag
# --------------------------------------------------------------------------

def _corpus_entry(index: int) -> dict:
    e = CORPUS[index % SIZE]
    return {"id": f"c{index % SIZE}", "text": e["text"], "author": e["author"],
            "work": e.get("work", ""), "year": e.get("year")}


def _entry(state: dict, qid: str) -> Optional[dict]:
    if qid.startswith("c") and qid[1:].isdigit():
        return _corpus_entry(int(qid[1:])) if int(qid[1:]) < SIZE else None
    for q in state["quotes"]:
        if q["id"] == qid:
            return dict(q)
    return None


def entry_line(entry: dict) -> str:
    """The words and who said them, as one string."""
    if entry.get("work"):
        return line(entry)
    who = str(entry.get("author") or "").strip()
    return f"{entry['text']} - {who}" if who else str(entry["text"])


def _all_ids(state: dict) -> list:
    if state["quotes"]:
        return [q["id"] for q in state["quotes"]]
    return [f"c{i}" for i in range(SIZE)]


def _draw(state: dict) -> Optional[dict]:
    """Take the next quote out of the bag, refilling it in a new random order
    when it is empty. Never the same quote twice in a row, and none twice in
    one pass through the list."""
    ids = _all_ids(state)
    if not ids:
        return None
    valid = set(ids)
    bag = [x for x in state["bag"] if x in valid]
    if not bag:
        bag = list(ids)
        random.shuffle(bag)
        if len(bag) > 1 and bag[-1] == state.get("last"):
            bag[0], bag[-1] = bag[-1], bag[0]
    qid = bag.pop()
    state["bag"] = bag
    state["last"] = qid
    return _entry(state, qid)


def next_quote() -> dict:
    """The next quote, taken out of the bag and remembered as the last one."""
    with _LOCK:
        state = _read()
        entry = _draw(state)
        if entry is None:
            raise ValueError("There are no quotes to choose from.")
        state["sent"] = int(state.get("sent") or 0) + 1
        _write(state)
        return dict(entry, favorite=entry["id"] in state["favorites"])


def favorite(qid: Optional[str] = None, on: Optional[bool] = None) -> dict:
    """Mark a quote as a favourite (or take the mark off). With no id, the
    quote sent last. `on=None` flips it."""
    with _LOCK:
        state = _read()
        qid = str(qid or state.get("last") or "")
        entry = _entry(state, qid) if qid else None
        if entry is None:
            raise ValueError("There is no quote to mark yet - ask for one first.")
        now_on = (qid not in state["favorites"]) if on is None else bool(on)
        favs = [x for x in state["favorites"] if x != qid]
        if now_on:
            favs.append(qid)
        state["favorites"] = favs
        _write(state)
    said = ("Saved to your favorite quotes." if now_on
            else "Taken off your favorite quotes.")
    return {"ok": True, "id": qid, "favorite": now_on, "said": said,
            "text": entry_line(entry)}


def favorites() -> list:
    with _LOCK:
        state = _read()
        out = []
        for qid in reversed(state["favorites"]):
            e = _entry(state, qid)
            if e is not None:
                out.append({"id": qid, "text": e["text"], "author": e.get("author", ""),
                            "line": entry_line(e)})
        return out


# --------------------------------------------------------------------------
#   How often: the plan
# --------------------------------------------------------------------------

def _hhmm(value) -> int:
    """"07:30" -> 450 minutes. ValueError in one sentence otherwise."""
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", str(value or "").strip())
    if not m:
        raise ValueError(f"{value!r} is not a time like 08:00.")
    return int(m.group(1)) * 60 + int(m.group(2))


def _fmt(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def check_plan(raw) -> dict:
    """A plan, checked and normalised. ValueError in one plain sentence."""
    if not isinstance(raw, dict):
        raise ValueError(NEEDS_PLAN)
    mode = str(raw.get("mode") or "").strip().lower()
    if mode not in MODES:
        raise ValueError(NEEDS_PLAN)
    days = raw.get("days", list(range(7)))
    if not isinstance(days, list) or not days:
        raise ValueError("Pick at least one day.")
    clean_days = sorted({int(d) for d in days
                         if isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 6})
    if not clean_days or len(clean_days) != len(set(days)):
        raise ValueError("Days are 0 (Monday) to 6 (Sunday).")
    out = {"mode": mode, "days": clean_days}
    if mode == "times":
        times = raw.get("times")
        if not isinstance(times, list) or not times:
            raise ValueError("Add at least one time, like 08:00.")
        if len(times) > MAX_TIMES:
            raise ValueError(f"Up to {MAX_TIMES} set times a day.")
        mins = sorted({_hhmm(t) for t in times})
        out["times"] = [_fmt(m) for m in mins]
        return out
    count = raw.get("count")
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("How many is a whole number, 1 or more.")
    ceiling = MAX_PER_DAY if mode == "random" else MAX_PER_WEEK
    if count > ceiling:
        raise ValueError(f"Up to {ceiling} " + ("a day." if mode == "random" else "a week."))
    start = _hhmm(raw.get("start", "09:00"))
    end = _hhmm(raw.get("end", "21:00"))
    if end <= start:
        raise ValueError("The window has to end after it starts, on the same day.")
    per_day = count if mode == "random" else -(-count // len(clean_days))
    if (end - start) < (per_day - 1) * MIN_GAP:
        raise ValueError("That window is too short to fit that many quotes "
                         f"{MIN_GAP} minutes apart.")
    out.update({"count": count, "start": _fmt(start), "end": _fmt(end)})
    return out


def _days_words(days: list) -> str:
    if days == list(range(7)):
        return "every day"
    if days == [0, 1, 2, 3, 4]:
        return "on weekdays"
    if days == [5, 6]:
        return "on weekends"
    names = [DAY_NAMES[d] for d in days]
    return "on " + (", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0])


def plan_words(plan: Optional[dict]) -> str:
    """The plan in one short plain phrase: "3 at random times between 09:00 and
    21:00, every day"."""
    if not plan:
        return "not chosen yet"
    days = _days_words(plan["days"])
    if plan["mode"] == "times":
        t = plan["times"]
        when = t[0] if len(t) == 1 else ", ".join(t[:-1]) + " and " + t[-1]
        return f"at {when}, {days}"
    n = plan["count"]
    span = f"between {plan['start']} and {plan['end']}"
    if plan["mode"] == "random":
        return f"{n} a day at random times {span}, {days}"
    return f"{n} a week at random times {span}, {days}"


def _quiet() -> Optional[tuple]:
    """(start, end) minutes of the PC's quiet hours, or None when they are off."""
    if NP is None:
        return None
    try:
        prefs = NP.read()
    except Exception:
        return None
    if not prefs.get("quiet_enabled"):
        return None
    try:
        return _hhmm(prefs.get("quiet_start")), _hhmm(prefs.get("quiet_end"))
    except ValueError:
        return None


def _in_quiet(minute: int, quiet: Optional[tuple]) -> bool:
    if quiet is None:
        return False
    a, b = quiet
    if a == b:
        return False
    return a <= minute < b if a < b else (minute >= a or minute < b)


def _spread(rng: random.Random, allowed: list, count: int) -> list:
    """`count` minutes drawn from `allowed` at random, at least MIN_GAP apart
    where the window allows it."""
    picked: list = []
    pool = list(allowed)
    rng.shuffle(pool)
    for m in pool:
        if len(picked) >= count:
            break
        if all(abs(m - p) >= MIN_GAP for p in picked):
            picked.append(m)
    return sorted(picked)


def slots_for(plan: Optional[dict], day: datetime.date, quiet: Optional[tuple] = None) -> list:
    """The minutes of the day a quote goes out on `day` - the same answer every
    time it is asked for that day and plan, so a restart never re-rolls them."""
    if not plan or day.weekday() not in plan["days"]:
        return []
    if plan["mode"] == "times":
        return [m for m in (_hhmm(t) for t in plan["times"]) if not _in_quiet(m, quiet)]
    seed = f"{day.isoformat()}|{json.dumps(plan, sort_keys=True)}"
    rng = random.Random(seed)
    start, end = _hhmm(plan["start"]), _hhmm(plan["end"])
    allowed = [m for m in range(start, end) if not _in_quiet(m, quiet)]
    if not allowed:
        return []
    if plan["mode"] == "random":
        return _spread(rng, allowed, plan["count"])
    # "week": the week's count shared over the chosen days, the extra ones on
    # days picked at random for THAT week (seeded by the week, so every day of
    # the week agrees about which days got one).
    iso = day.isocalendar()
    week_rng = random.Random(f"{iso[0]}-W{iso[1]}|{json.dumps(plan, sort_keys=True)}")
    days = list(plan["days"])
    base, extra = divmod(plan["count"], len(days))
    lucky = set(week_rng.sample(days, extra)) if extra else set()
    n = base + (1 if day.weekday() in lucky else 0)
    return _spread(rng, allowed, n) if n else []


def set_plan(plan=None, *, enabled: Optional[bool] = None) -> dict:
    """Change the plan and/or the switch. Turning it on with no plan is refused
    with the question, so there is never a frequency he did not choose."""
    with _LOCK:
        state = _read()
        if plan is not None:
            state["plan"] = check_plan(plan)
            # A new plan starts fresh for today: times already past are not
            # sent in a burst.
            state["fired"] = {"day": "", "done": []}
        if enabled is True and not state["plan"]:
            raise ValueError(NEEDS_PLAN)
        if enabled is not None:
            state["enabled"] = bool(enabled)
        _write(state)
        out = status_of(state)
    if enabled is False:
        out["said"] = "Quote notifications are off."
    elif out["enabled"]:
        out["said"] = f"Quote notifications are on: {plan_words(out['plan'])}."
    else:
        out["said"] = f"Saved: {plan_words(out['plan'])}. Quote notifications are still off."
    return out


def status_of(state: dict) -> dict:
    quiet = _quiet()
    today = datetime.date.today()
    slots = slots_for(state["plan"], today, quiet) if state["enabled"] else []
    last = _entry(state, state["last"]) if state.get("last") else None
    return {
        "ok": True,
        "enabled": bool(state["enabled"]),
        "plan": state["plan"],
        "plan_words": plan_words(state["plan"]),
        "needs_plan": state["plan"] is None,
        "mine": len(state["quotes"]),
        "using": "mine" if state["quotes"] else "built_in",
        "built_in": SIZE,
        "left_in_pass": len([x for x in state["bag"] if x in set(_all_ids(state))]),
        "favorites": len(state["favorites"]),
        "today": [_fmt(m) for m in slots],
        "quiet_hours": ({"start": _fmt(quiet[0]), "end": _fmt(quiet[1])} if quiet else None),
        "last": ({"id": last["id"], "line": entry_line(last),
                  "favorite": last["id"] in state["favorites"]} if last else None),
        "file_unreadable": bool(_broken),
        "limits": {"per_day": MAX_PER_DAY, "per_week": MAX_PER_WEEK, "times": MAX_TIMES,
                   "list": MAX_MINE, "text": MAX_MINE_TEXT, "gap_minutes": MIN_GAP},
        "modes": dict(MODE_WORDS),
    }


def status() -> dict:
    with _LOCK:
        return status_of(_read())


def list_page(offset: int = 0, limit: int = 50, query: str = "") -> dict:
    """A page of his own list, newest last, for the apps' list view."""
    with _LOCK:
        state = _read()
        rows = state["quotes"]
        if query:
            k = _key(query)
            rows = [q for q in rows if k in _key(q["text"] + " " + q.get("author", ""))]
        favs = set(state["favorites"])
        offset = max(0, int(offset))
        limit = max(1, min(int(limit), 200))
        page = [dict(q, favorite=q["id"] in favs) for q in rows[offset:offset + limit]]
        return {"ok": True, "total": len(rows), "offset": offset, "quotes": page}


# --------------------------------------------------------------------------
#   Sending one, and the ticker that sends them on the plan
# --------------------------------------------------------------------------

def _publish(data: dict) -> None:
    try:
        import jarvis_events
        jarvis_events.BUS.publish(EVENT, data)
    except Exception:
        pass


def send_one(*, asked: bool = False, now: Optional[float] = None) -> dict:
    """Take the next quote and send it to both apps as one `quotes` event."""
    entry = next_quote()
    data = {"state": "sent", "id": entry["id"], "text": entry_line(entry),
            "favorite": bool(entry.get("favorite")), "asked": bool(asked),
            "at": float(now if now is not None else _time.time())}
    _publish(data)
    _audit("quotes.sent", {"asked": bool(asked), "own": entry["id"].startswith("m")})
    return dict(data, ok=True)


def tick(now: Optional[float] = None) -> int:
    """Send any planned quote whose time has come. Returns how many went out
    (0 or 1: two times that are both due after a pause send ONE quote)."""
    now = float(now if now is not None else _time.time())
    local = datetime.datetime.fromtimestamp(now)
    today = local.date()
    minute = local.hour * 60 + local.minute
    with _LOCK:
        state = _read()
        if not state["enabled"] or not state["plan"] or _broken:
            return 0
        fired = state["fired"]
        if fired.get("day") != today.isoformat():
            fired = {"day": today.isoformat(), "done": []}
        done = set(int(x) for x in fired.get("done") or [] if isinstance(x, int))
        due = [m for m in slots_for(state["plan"], today, _quiet())
               if m <= minute and m not in done]
        if not due:
            if state["fired"] != fired:
                state["fired"] = fired
                _write(state)
            return 0
        fresh = [m for m in due if minute - m <= GRACE]
        fired["done"] = sorted(done | set(due))
        state["fired"] = fired
        _write(state)
    if not fresh:
        return 0
    try:
        send_one(now=now)
    except ValueError:
        return 0
    return 1


_ticker = None


def start_ticker() -> bool:
    """The one background thread that sends planned quotes. Started once, by
    the route install; it does nothing while the plan is off."""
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

    _ticker = threading.Thread(target=loop, name="atlas-quotes", daemon=True)
    _ticker.start()
    return True


def _audit(event: str, detail: dict) -> None:
    """Counts and switches only - never a quote's words."""
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


# --------------------------------------------------------------------------
#   Chat (and Atlas Live, which asks the same chat route)
# --------------------------------------------------------------------------

_NUM = {"one": 1, "once": 1, "a": 1, "an": 1, "two": 2, "twice": 2, "three": 3,
        "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "eleven": 11, "twelve": 12}
_N = r"(\d{1,2}|one|once|a|an|two|twice|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_Q = r"(?:quotes?|quote\s+notifications?)"
_WEEKDAYS = r"(?:\s+(?:on\s+)?(?P<scope>weekdays|weekends|every\s+day|daily))?"

ASK_HOW_OFTEN = (
    "How often would you like a quote?\n"
    "1. A few times a day at random times (say \"send me quotes 3 times a day\")\n"
    "2. At set times (say \"send me quotes at 8am and 6pm\")\n"
    "3. A few times a week (say \"send me quotes 4 times a week\")\n"
    "You can also pick in Settings, Quotes, on either app.")


def _n(word: str) -> int:
    word = word.lower()
    return int(word) if word.isdigit() else _NUM[word]


def _scope_days(scope: Optional[str]) -> list:
    if scope == "weekdays":
        return [0, 1, 2, 3, 4]
    if scope == "weekends":
        return [5, 6]
    return list(range(7))


def _clock(word: str) -> Optional[str]:
    """"8", "8am", "6 pm", "18:30" -> "HH:MM", or None."""
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?", word.strip())
    if not m:
        return None
    h, mins, half = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").replace(".", "")
    if mins > 59 or h > 23:
        return None
    if half == "pm" and h < 12:
        h += 12
    elif half == "am" and h == 12:
        h = 0
    elif not half and h > 23:
        return None
    return f"{h:02d}:{mins:02d}"


def parse_phrase(s: str):
    """(kind, fields) when the whole sentence is one of these, else None.

    The sentences the older quote grammar in jarvis_quick.py answers ("send me
    a quote", "send me a quote every morning at 8", "stop my quote") are NOT
    matched here, so they keep doing exactly what they did."""
    s = _one_line(str(s or "").lower()).rstrip(".!?")
    if not s or len(s) > 400:
        return None
    if re.fullmatch(r"(?:turn|switch)\s+on\s+(?:my\s+|the\s+)?" + _Q
                    + r"|(?:start|begin)\s+(?:sending\s+(?:me\s+)?)?" + _Q
                    + r"|(?:enable|resume)\s+(?:my\s+|the\s+)?" + _Q, s):
        return "on", {}
    if re.fullmatch(r"(?:turn|switch)\s+off\s+(?:my\s+|the\s+)?" + _Q
                    + r"|(?:disable|pause)\s+(?:my\s+|the\s+)?" + _Q
                    + r"|stop\s+sending\s+(?:me\s+)?" + _Q, s):
        return "off", {}
    m = (re.fullmatch(r"(?:send|give)\s+me\s+(?:a\s+)?" + _Q + r"\s+" + _N
                      + r"(?:\s+times?)?\s+(?:a|per|each)\s+(?P<per>day|week)" + _WEEKDAYS, s)
         or re.fullmatch(r"(?:send|give)\s+me\s+" + _N + r"\s+" + _Q
                         + r"\s+(?:a|per|each)\s+(?P<per>day|week)" + _WEEKDAYS, s))
    if m:
        n = _n(m.group(1))
        per = m.group("per")
        return "plan", {"plan": {"mode": "random" if per == "day" else "week", "count": n,
                                 "days": _scope_days(m.group("scope")),
                                 "start": "09:00", "end": "21:00"}}
    # Plural only: "send me a quote at 8am" is the older one-off, left alone.
    m = re.fullmatch(r"(?:send|give)\s+me\s+(?:quotes|quote\s+notifications)\s+at\s+(?P<times>.+?)"
                     + _WEEKDAYS, s)
    if m:
        bits = re.split(r"\s*(?:,|\band\b)\s*", m.group("times"))
        times = [_clock(b) for b in bits if b.strip()]
        if times and all(times):
            return "plan", {"plan": {"mode": "times", "times": times,
                                     "days": _scope_days(m.group("scope"))}}
    m = re.fullmatch(r"(?:only\s+)?(?:send\s+)?" + _Q + r"\s+(?:only\s+)?between\s+(?P<a>\S+(?:\s*[ap]\.?m\.?)?)"
                     r"\s+and\s+(?P<b>\S+(?:\s*[ap]\.?m\.?)?)", s)
    if m and _clock(m.group("a")) and _clock(m.group("b")):
        return "window", {"start": _clock(m.group("a")), "end": _clock(m.group("b"))}
    if re.fullmatch(r"how\s+often\s+(?:do|will)\s+i\s+get\s+" + _Q
                    + r"|(?:are|is)\s+(?:my\s+)?" + _Q + r"\s+on"
                    + r"|how\s+many\s+quotes\s+(?:do\s+i\s+have|are\s+on\s+my\s+list)", s):
        return "status", {}
    if re.fullmatch(r"(?:another|one\s+more|a\s+different|next)\s+quote(?:\s+please)?"
                    r"|(?:show|send|give)\s+(?:me\s+)?(?:another|one\s+more|a\s+different|the\s+next)\s+quote", s):
        return "another", {}
    if re.fullmatch(r"(?:favou?rite|save|star|keep)\s+(?:that|this|the\s+last)\s+quote"
                    r"|i\s+(?:love|like)\s+(?:that|this)\s+quote", s):
        return "favorite", {}
    if re.fullmatch(r"(?:show|list|read)\s+(?:me\s+)?my\s+favou?rite\s+quotes", s):
        return "favorites", {}
    m = re.fullmatch(r"add\s+(?:a\s+|this\s+)?quote\s*:?\s+(?P<q>.+)", s)
    if m:
        return "add", {}
    return None


def _original_text(s: str) -> str:
    """For "add a quote: ..." the words are kept in his own case."""
    m = re.match(r"\s*add\s+(?:a\s+|this\s+)?quote\s*:?\s+", s, flags=re.I)
    return s[m.end():] if m else s


def run_phrase(kind: str, f: dict, original: str = "") -> str:
    """Do what a tap would do and answer in one or two plain sentences."""
    try:
        if kind == "on":
            st = status()
            if st["needs_plan"]:
                return ASK_HOW_OFTEN
            return set_plan(enabled=True)["said"]
        if kind == "off":
            return set_plan(enabled=False)["said"]
        if kind == "plan":
            return set_plan(f["plan"], enabled=True)["said"]
        if kind == "window":
            st = status()
            plan = dict(st["plan"] or {})
            if not plan or plan.get("mode") == "times":
                return ("A window is for random times. Say \"send me quotes 3 times a day\" "
                        "first, then the window.")
            plan.update(start=f["start"], end=f["end"])
            return set_plan(plan)["said"]
        if kind == "status":
            st = status()
            own = (f"{st['mine']} of your own" if st["mine"]
                   else f"none of your own yet, so the {st['built_in']} built-in ones are used")
            if not st["enabled"]:
                return f"Quote notifications are off. You have {own}."
            return (f"Quote notifications are on: {st['plan_words']}. "
                    f"You have {own}.")
        if kind == "another":
            out = send_one(asked=True)
            return out["text"]
        if kind == "favorite":
            return favorite()["said"]
        if kind == "favorites":
            favs = favorites()
            if not favs:
                return "No favorite quotes yet. Tap Favorite on a quote's notification to save one."
            head = favs[:10]
            more = f"\n...and {len(favs) - 10} more in Settings, Quotes." if len(favs) > 10 else ""
            return "Your favorite quotes, newest first:\n" + "\n".join(
                f"- {q['line']}" for q in head) + more
        if kind == "add":
            got = import_list(_original_text(original))
            return got["said"] if got["added"] else "That quote is already on your list."
    except ValueError as exc:
        return str(exc)
    except Exception as exc:                                     # noqa: BLE001
        return f"That quote step could not be done ({type(exc).__name__})."
    return "I did not understand that quote step."


# --------------------------------------------------------------------------
#   The routes both apps call
# --------------------------------------------------------------------------

PATH = "/api/quotes"
ROUTES = (PATH, PATH + "/list", PATH + "/favorites", PATH + "/import", PATH + "/plan",
          PATH + "/next", PATH + "/favorite", PATH + "/remove", PATH + "/clear")


def handle_get(route: str, query: str = "") -> tuple:
    from urllib.parse import parse_qs
    q = parse_qs(query or "")
    if route == PATH:
        return 200, status()
    if route == PATH + "/list":
        try:
            offset = int((q.get("offset") or ["0"])[0])
            limit = int((q.get("limit") or ["50"])[0])
        except ValueError:
            offset, limit = 0, 50
        return 200, list_page(offset, limit, (q.get("q") or [""])[0])
    if route == PATH + "/favorites":
        return 200, {"ok": True, "favorites": favorites()}
    return 404, {"ok": False, "error": "That address is not part of quotes on this PC."}


def handle_post(route: str, body) -> tuple:
    if route not in ROUTES or route in (PATH + "/list", PATH + "/favorites"):
        return 404, {"ok": False, "error": "That address is not part of quotes on this PC."}
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "need a JSON object"}
    try:
        if route == PATH + "/import":
            text = body.get("text")
            if not isinstance(text, str):
                return 400, {"ok": False, "error": "Send the list as text."}
            return 200, import_list(text, replace=body.get("replace") is True)
        if route == PATH + "/plan" or route == PATH:
            enabled = body.get("enabled")
            if enabled is not None and not isinstance(enabled, bool):
                return 400, {"ok": False, "error": "\"enabled\" is true or false."}
            return 200, set_plan(body.get("plan"), enabled=enabled)
        if route == PATH + "/next":
            return 200, send_one(asked=True)
        if route == PATH + "/favorite":
            on = body.get("favorite")
            if on is not None and not isinstance(on, bool):
                return 400, {"ok": False, "error": "\"favorite\" is true or false."}
            return 200, favorite(body.get("id"), on)
        if route == PATH + "/remove":
            return 200, remove_quote(str(body.get("id") or ""))
        if route == PATH + "/clear":
            if body.get("confirm") is not True:
                return 400, {"ok": False, "error": "Clearing your list needs confirm: true."}
            return 200, clear_list()
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc),
                     "needs_plan": str(exc) == NEEDS_PLAN}
    except Exception as exc:
        return 503, {"ok": False, "error": type(exc).__name__}
    return 404, {"ok": False, "error": "That address is not part of quotes on this PC."}


_ARMED = False


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET`/`do_POST` so /api/quotes... is answered here,
    after the server's own origin and token checks, and start the one ticker.
    Every other request goes straight to the original."""
    global _ARMED
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_quotes", False):
        _ARMED = True
        return "  quotes     Quote notifications (already on)"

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

    do_GET._jarvis_quotes = True
    do_POST._jarvis_quotes = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    _ARMED = True
    start_ticker()
    try:
        st = status()
        n = st["mine"]
        on = "on" if st["enabled"] else "off"
    except Exception:
        n, on = 0, "off"
    return f"  quotes     Quote notifications: {on}, {n} of your own (GET/POST /api/quotes)"


def _reset_for_tests() -> None:
    global _ARMED, _broken
    _ARMED = False
    _broken = False
