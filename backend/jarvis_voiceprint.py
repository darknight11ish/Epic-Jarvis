"""jarvis_voiceprint.py - "Write Like Me": sound like the owner, on his own PC.

WHAT THIS IS

Jarvis writes a lot of prose *as* the owner: email drafts, notes, messages.
This module is the engine that makes those drafts sound like him. It does that
in three steps, all of them local, all of them plain code:

  1. FIND how he has written about something similar before (an exemplar);
  2. STRIP the names, addresses and numbers out of that exemplar, so the shape
     of the sentences survives but nothing private does;
  3. MEASURE the result against a voiceprint - a small set of numbers worked
     out from his own writing - and score how closely a draft matches.

Nothing is sent anywhere. No weights are changed. The model is shown examples
at generation time, which is the one approach that both fits on this PC and can
be undone.

WHERE THIS MODULE CAME FROM, AND WHY IT IS NOT jarvis_style.py

`jarvis-backend/jarvis_style.py` already contains an earlier version of steps
1 and 2 - its `strip_entities`, `exemplars` and `prompt_block`. It is NOT
delivered to the owner's PC: it is in no patch the installer applies and in no
`$SHIPPED` entry, so `scripts/apply-patches.ps1` never writes it. Measured, the
repository holds exactly ONE copy of it:

    backend/jarvis_style.py          absent
    backend/rebuilt/jarvis_style.py  absent
    jarvis-backend/jarvis_style.py   present     <- the only copy

An edit there reaches nobody, and - measured - it has no call site at all: only
`rebuilt/jarvis_events.py` probes it by name for the "persona" capability and
`selftest.py` names it in a list. Nothing runs it.

The owner's decision (2026-10-15, from the review of the original plan) is the
one recorded in `docs/ARCHITECTURE.md` section 8: leave `jarvis_style.py`
exactly as it is - editing it would reach nobody, and promoting it into
`$SHIPPED` would make the installer start overwriting a file it has never
managed - and build the engine here, where it ships.

So this module is deliberately SELF-CONTAINED and does NOT import
`jarvis_style`. That is a rule, not an accident: on the owner's PC
`jarvis_style.py` IS present, so a `try: import jarvis_style` fallback would
silently run the OLD code on the one machine that matters. The stripping below
is this module's own, and its coverage is stated in the table further down.

Since this version a sample is stored the way it is shown to the model: names
and numbers are taken out BEFORE it is written (`prepared`), and rows stored
earlier are cleaned once.

WHAT IT STRIPS, MEASURED (2026-10-15, the system Python 3.12, no network)

The earlier engine carried eight regular expressions and a proper-noun walk,
and this one keeps all eight, byte for byte. It also closes the gaps that a
read-only probe of the earlier engine measured - cases where a number survived
into the text that is handed to a model. Every line below is a measured output
of `strip_entities` in THIS module, and the invariant is absolute: **no digit
survives**.

    input                                  output
    -------------------------------------- -----------------------------------
    'due 14/03/2026 today'                 'due [date] today'
    'due 03/14/2026 today'                 'due [date] today'
    'due 1/2/26 today'                     'due [date] today'
    'due 14-03-2026 today'                 'due [date] today'
    'due 2026-03-14 today'                 'due [number] today'
    'Meeting moved to 9:30 on Friday.'     'Meeting moved to [time] on Friday.'
    'the file is /home/user/notes.txt'     'the file is [path]'
    'Send it to john.smith@example.com'    'Send it to [email]'
    'ping me @mario on https://x.example'  'ping me [handle] on [link]'
    'The budget is $12,500.'               'The budget is [amount].'
    'The invoice for Acme Ltd is 89.99.'   'The invoice for [name] [name] is [amount].'
    'I paid 1,200 for the boiler.'         'I paid [amount] for the boiler.'
    'I paid 4500 for the boiler.'          'I paid [number] for the boiler.'
    'The PIN is 4821.'                     'The PIN is [number].'
    'Order 55123 arrived.'                 'Order [number] arrived.'
    'My postcode is CB1 2AB.'              'My postcode is [postcode].'
    'Ring the dentist on 01223 456789.'    'Ring the dentist on [number].'
    "Priya's number is 07700 900123."      "[name] number is [number]."
    'Account 44332211 with Barclays.'      'Account [number] with [name].'
    'Send it to 12 Oak Street, Cambridge.'  'Send it to [number] [name] [name], [name].'

Two of those were real leaks in the earlier engine and are worth naming, because
both are the same mistake - a pattern eating part of a value and leaving the
front of it behind:

  * `_PATH` ran BEFORE `_DATE`, and `_PATH` matches a sub-span INSIDE a
    slash-date: for 'due 14/03/2026 today' it matched '/03/2026' at (6,14)
    while `_DATE` would have matched (4,14), so the day survived as
    'due 14[path] today'. `_DATE` now runs first.
  * `_PHONE` required a 3-4 digit group first, so for '01223 456789' it matched
    only '456789' and the area code survived. It now accepts a leading 0.

The last line of defence, after every pattern above and the proper-noun walk,
replaces any remaining run of digits with `[number]`. That is what makes "no
digit survives" a property of the code rather than a hope, and
`backend/test_voiceprint.py` asserts it for every row of the table and then for
every line of this module's own docstring.

SENTENCE-OPENING NAMES (fixed 2026-10-20, Area 5 audit). The proper-noun walk
used to skip every capitalised word that OPENS a sentence, so "Priya's number
is ..." kept the name. Four rules now replace an opening name while leaving
ordinary openers alone: a possessive whose base is not a grammar contraction
("Priya's" -> "[name]"), a direct-address vocative such as "Sam," or "Hi Sam,"
("[name],"), an honorific ("Dr. Patel" -> "[name]"), and a name repeated at the
start of two sentences. Closed sets keep "It's ready.", "Thanks, I'll check."
and the usual conversational openers intact, and the no-digit guarantee is
unchanged.

WHAT IT IS NOT

- It is not a fine-tune. A LoRA adapter for an 8B model needs 7.5-9 GB and this
  card has 8 GB with a desktop compositor on it; more importantly, rolling back
  a retrieval index is free and rolling back weights is not.
- It does not learn from anything but the owner's own words. Nothing is read
  from a web page or a tool result, and nothing learns by itself. A document,
  a sent mail or an old chat is read only when the owner picks that file
  ("Bringing in writing", below), and a piece is kept only when he says so.
- It does not weaken the memory store. Retrieval goes THROUGH
  `jarvis_memory`, so it trips the same taint latch every other memory read
  trips, and the turn stays on the local model.

THE PERMISSION MODEL, SAID PLAINLY

`POST /api/voiceprint/sample` and `POST /api/voiceprint/learn_edit` write the
owner's OWN words into a store on his OWN PC. They raise NO approval card, and
that matches the owner's decision of 2026-09-24 ("Jarvis learns automatically
by default ... facts ... learned from the owner's own words only ... are saved
without a per-fact yes"). Nothing leaves the PC: this is a memory write, not an
action on the world.

`POST /api/voiceprint/forget` is different, and it is deliberately harder. The
owner kept the question - 2026-09-24: every learned thing "is listed in both
apps with a Forget (it asks 'are you sure?' first ... because forgetting cannot
be undone)". So the route REFUSES a forget that does not carry
`"confirm": true`, and says so in plain words. That is the question, enforced
in the place that cannot be skipped by a different client.

Every write is guarded by `jarvis_scrub` and FAILS CLOSED - with no scrubber
nothing is written at all. The pattern is `jarvis_receipts.py`'s, copied
deliberately: its `_scrubber()` at `jarvis_receipts.py:289-295` and its refusal
at `:443-449`.

ROUTES

    GET  /api/voiceprint            the list of learned samples, the voiceprint
                                    numbers, and what the engine is doing
    POST /api/voiceprint/sample     one piece of the owner's own writing
    POST /api/voiceprint/learn_edit his final version of a draft, as a gold sample
    POST /api/voiceprint/forget     delete one sample; needs "confirm": true
    POST /api/voiceprint/forget_all delete every sample; needs "confirm": true
    GET  /api/voiceprint/import     the piece waiting for Keep or Skip
    POST /api/voiceprint/import/scan|keep|skip|stop   all this PC only

They arrive with no patch at all: `plugins/ready/voiceprint/plugin.json` names
this module and `backend/jarvis_plugins.py` makes the call the patch would have
made. Standard library only - no network, no subprocess, no third-party package.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import statistics
import threading
import time
import uuid
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional

try:
    import jarvis_framework as fw
except Exception:                                    # pragma: no cover
    fw = None


ENABLED_PATH = "/api/voiceprint/enabled"
ENABLED_FILE = "voiceprint.json"


def _enabled_file() -> Path:
    return _config_dir() / ENABLED_FILE


def _enabled_override() -> Optional[bool]:
    """The owner's ON/OFF switch, when this module's own file has it. Never raises."""
    try:
        doc = json.loads(_enabled_file().read_text(encoding="utf-8"))
        value = doc.get("enabled") if isinstance(doc, dict) else None
        return value if isinstance(value, bool) else None
    except Exception:
        return None


def set_enabled(on: bool) -> dict:
    """Write the ON/OFF switch. No card, no network, this PC only.

    One small JSON file beside the settings (the same pattern receipts use);
    written to a .tmp then os.replace so a crash cannot leave half a file."""
    if not isinstance(on, bool):
        return {"ok": False, "error": "bad_body",
                "message": "enabled must be true or false"}
    path = _enabled_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"enabled": on}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except Exception as exc:                                # noqa: BLE001
        return {"ok": False, "error": "not_written",
                "message": f"could not save the switch ({type(exc).__name__})"}
    _audit("voiceprint.enabled", {"on": on})
    return {"ok": True, "enabled": on}


def _cfg(key: str, default):
    """This module's settings, from `[voiceprint]` in jarvis-framework.toml.

    The three keys the earlier engine had (`enabled`, `exemplars`,
    `min_words`) also fall back to `[style]`, so a setting the owner already
    has keeps meaning what it meant.
    """
    if key == "enabled":
        own = _enabled_override()
        if own is not None:
            return own
    try:
        got = fw.load_framework()
    except Exception:
        return default
    for table in ("voiceprint", "style"):
        try:
            value = (got.get(table) or {}).get(key)
        except Exception:
            continue
        if value is not None:
            return value
    return default


def _audit(event: str, detail: dict) -> None:
    try:
        fw.audit_log(event, detail)
    except Exception:
        pass


# --------------------------------------------------------------------------
#   Stripping
# --------------------------------------------------------------------------
# Deliberately blunt. A clever entity recogniser would miss a different set of
# things and would be a dependency and a model; these patterns are the ones
# whose presence in a colleague-facing note would actually matter, and a false
# positive costs a placeholder in a sample nobody reads directly.
#
# The first eight are the earlier engine's, carried unchanged
# (jarvis-backend/jarvis_style.py:76-84). The rest close gaps that a probe
# measured, and the LAST one is the guarantee.

_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_URL = re.compile(r"\bhttps?://\S+", re.I)
_PHONE = re.compile(r"(?<!\w)(?:\+\d{1,3}[\s-]?)?(?:\(\d{2,4}\)[\s-]?)?"
                    r"(?:0\d{2,4}|\d{3,4})[\s-]?\d{3,4}(?:[\s-]?\d{2,4})?(?!\w)")
_MONEY = re.compile(r"[$£€]\s?\d[\d,]*(?:\.\d+)?(?:\s?[kKmMbB])?")
_LONGNUM = re.compile(r"(?<!\w)\d[\d\s-]{5,}\d(?!\w)")
_PATH = re.compile(r"(?:[A-Za-z]:\\[^\s\"']+|(?:/[\w.-]+){2,})")
_DATE = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b")
_HANDLE = re.compile(r"(?<![\w/])@[A-Za-z][\w.-]{2,}")

# Added 2026-10-15 (the owner's decision, from the review of the first plan).
_TIME = re.compile(r"(?<!\w)\d{1,2}:\d{2}(?::\d{2})?(?:\s?[ap]\.?m\.?)?(?!\w)", re.I)
_POSTCODE = re.compile(r"(?<!\w)[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}(?!\w)")
_DECIMAL = re.compile(r"(?<!\w)\d{1,3}(?:,\d{3})+(?:\.\d+)?(?!\w)"
                      r"|(?<!\w)\d+\.\d+(?!\w)")
# The guarantee. After every pattern above has had its turn, any run of digits
# that is still here becomes [number]. Without this, "no digit survives" is a
# claim about the patterns; with it, it is a property of the function.
_ANY_DIGITS = re.compile(r"\d+")

# A capitalised word that is not at the start of a sentence and is not one of
# the ordinary ones. Crude, and that is the point: it over-strips rather than
# leaving a surname in. (Unchanged from jarvis_style.py:89-95.)
_COMMON = frozenset("""
i a an the and or but if then so because while when where what who why how
monday tuesday wednesday thursday friday saturday sunday january february
march april may june july august september october november december
i'm i'll i've it's that's there's here's we're they're you're don't can't
ok okay yes no thanks hi hello dear regards best cheers
""".split())

#: Every substitution, in order, as (pattern, label). Exposed as data rather
#: than buried in the function so a test can assert the order is what it says
#: - the date-before-path bug was an ORDER bug, and order is the thing that
#: must not silently change.
#: Sentence-openers whose possessive form is grammar, not a person.
_KEEP_CONTRACTIONS = frozenset({
    "it", "that", "what", "there", "here", "let", "who", "how", "where", "when",
    "why", "today", "tomorrow", "yesterday", "monday", "tuesday", "wednesday",
    "thursday", "friday", "saturday", "sunday",
})

#: Openers that are not vocatives even when followed by a comma.
_VOCATIVE_OPENERS = frozenset({
    "cheers", "best", "regards", "love", "sincerely", "yours", "ta", "warmly",
    "morning", "hiya", "heya", "yo", "sorry", "great", "good", "please", "so",
    "hi", "hey", "hello", "dear", "thanks", "thank", "yes", "no", "sure", "well",
    "ok", "okay", "first", "second", "third", "finally", "also", "however",
    "meanwhile", "honestly", "frankly", "basically", "personally", "fortunately",
    "unfortunately", "actually", "overall", "anyway", "besides", "still", "plus",
})

SUBSTITUTIONS = (
    (_URL, "[link]"),
    (_EMAIL, "[email]"),
    (_DATE, "[date]"),        # BEFORE _PATH: _PATH matches inside a slash-date
    (_TIME, "[time]"),
    (_POSTCODE, "[postcode]"),
    (_PATH, "[path]"),
    (_HANDLE, "[handle]"),
    (_MONEY, "[amount]"),
    (_DECIMAL, "[amount]"),
    (_PHONE, "[number]"),
    (_LONGNUM, "[number]"),
)


@dataclass
class Exemplar:
    """One piece of the owner's own writing, with its private parts removed."""
    text: str
    source: str
    when: Optional[float] = None
    stripped: int = 0

    def as_dict(self) -> dict:
        return asdict(self)


def strip_entities(text: str) -> tuple:
    """Return (text, count): the text with names and numbers taken out.

    Every replacement keeps its shape as a lowercase label, so a sentence reads
    as a sentence rather than collapsing. The count is how many substitutions
    were made, which the audit line records.

    The invariant, asserted for every row of this module's docstring table by
    backend/test_voiceprint.py: **the returned text contains no digit.**
    """
    n = 0

    def sub(rx, label, s):
        nonlocal n
        out, k = rx.subn(label, s)
        n += k
        return out

    s = text or ""
    for rx, label in SUBSTITUTIONS:
        s = sub(rx, label, s)

    # Area 5/Write-Like-Me audit (2026-10-20): names OPEN a sentence all the time,
    # and the old rule skipped every sentence-opening token. Four conditions now
    # replace one, while the closed sets keep "It's", "Thanks," and ordinary
    # conversational openers intact.
    first = r"(^|(?<=[.!?]\s)|\n)"

    def possessive(m):
        nonlocal n
        if m.group(2).lower() in _KEEP_CONTRACTIONS:
            return m.group(0)
        n += 1
        return m.group(1) + "[name]"

    s = re.sub(first + r"([A-Z][a-z]{1,20})['\u2019]s\b", possessive, s)

    def vocative(m):
        nonlocal n
        if m.group(3).lower() in _VOCATIVE_OPENERS:
            return m.group(0)
        n += 1
        greeting = (m.group(2) or "")
        return m.group(1) + greeting + "[name]," + m.group(4)

    s = re.sub(first + r"((?:Hi|Hey|Hello|Dear)[ ,]+)?([A-Z][a-z]{1,20}),(\s)",
               vocative, s)

    def honorific(m):
        nonlocal n
        n += 1
        return m.group(1) + "[name]"

    s = re.sub(first + r"((?:Dr|Mr|Mrs|Ms|Prof)\.\s+[A-Z][a-z]+(?: [A-Z][a-z]+)?)",
               honorific, s)

    # A name repeated at the start of two sentences is certainly a name, not a
    # one-off opener; replace every such start before the mid-sentence check.
    starts = re.findall(r"(?:^|(?<=[.!?]\s)|\n)([A-Z][a-z]{1,20})\b", s)
    repeated_starts = {w for w in starts if starts.count(w) >= 2}

    def repeated_start(m):
        nonlocal n
        if m.group(2) in repeated_starts:
            n += 1
            return m.group(1) + "[name]"
        return m.group(0)

    s = re.sub(r"(^|(?<=[.!?]\s)|\n)([A-Z][a-z]{1,20})\b", repeated_start, s)

    # A capitalized word that also appears capitalized mid-sentence is a person
    # (or a brand) the writing keeps naming; replace it where it opens a sentence.
    mid_names = set(re.findall(r"(?<=[a-z0-9,;][ \t])([A-Z][a-z]{1,20})\b", s))

    def repeated(m):
        nonlocal n
        if m.group(2) in mid_names:
            n += 1
            return m.group(1) + "[name]"
        return m.group(0)

    s = re.sub(first + r"([A-Z][a-z]{1,20})\b", repeated, s)

    # Proper nouns last, so the patterns above have already taken their pieces.
    # A token that is already a placeholder ("[name]") is skipped.
    # A new line starts a sentence too ("Hi Sam,\nJust checking"), except a
    # short line down at the signature, which is where a name sits alone.
    out, start = [], True
    tokens = re.split(r"(\s+)", s)
    signature = _signature_starts(s)
    offset = 0
    for token in tokens:
        here, offset = offset, offset + len(token)
        if not token.strip():
            out.append(token)
            if "\n" in token:
                # A line of three or more words reads as a sentence. A shorter
                # one keeps the old rule, so a list of names is still stripped.
                if offset in signature:
                    start = False
                elif len(s[offset:].split("\n", 1)[0].split()) >= 3:
                    start = True
            continue
        bare = token.strip(".,;:!?()[]\"'")
        if (not start and bare and bare[0].isupper() and bare.lower() not in _COMMON
                and not re.match(r"(?i)^i['\u2019]", bare)
                and not bare.isupper() and "[" not in token):
            out.append(token.replace(bare, "[name]"))
            n += 1
        else:
            out.append(token)
        start = token.rstrip().endswith((".", "!", "?", ":"))
    s = "".join(out)

    # The guarantee, last of all.
    s = sub(_ANY_DIGITS, "[number]", s)
    return s, n


def _signature_starts(text: str) -> set:
    """Where a signature-like line begins: one or two words, among the last two
    non-empty lines, and not a greeting or a sign-off phrase."""
    lines, at = [], 0
    for line in text.split("\n"):
        bare = line.strip()
        if bare:
            lines.append((at + len(line) - len(line.lstrip()), bare))
        at += len(line) + 1
    found = set()
    for index, (pos, bare) in enumerate(lines):
        if index == 0 or index < len(lines) - 2:
            continue
        words = re.sub(r"[^A-Za-z' ]", " ", bare).lower().split()
        phrase = " ".join(words)
        if len(words) <= 2 and phrase not in _SIGNOFFS and phrase not in _GREETINGS:
            found.add(pos)
    return found


def has_digits(text: str) -> bool:
    """True when a stripped text still has a digit in it. Used by the suite as
    the spine assertion, and cheap enough to leave in the module."""
    return any(ch.isdigit() for ch in (text or ""))


# --------------------------------------------------------------------------
#   Retrieval
# --------------------------------------------------------------------------

def _stored_exemplars(about: str, register: str = "") -> list:
    """The owner's OWN saved samples, most relevant first, from voiceprint.db.

    Scored by plain word overlap with `about` - no embeddings, no network - and
    read from the same `voiceprint_samples` table `add()`, `samples()` and
    `profile()` write. This is the 2026-10-20 audit's catch: exemplars() used
    to consult only the memory store and never read a single stored sample.
    Each row is (sort key, text, kind, when); strip_entities runs at return.
    """
    wanted = {w for w in re.findall(r"[a-z0-9']+", str(about or "").lower())
              if len(w) > 2}
    try:
        with closing(_connect()) as c:
            rows = [dict(r) for r in c.execute(
                "SELECT created_at, kind, text, register FROM voiceprint_samples"
                " ORDER BY created_at DESC LIMIT ?", (MAX_SAMPLES,)).fetchall()]
    except Exception:
        return []
    scored = []
    for order, row in enumerate(rows):
        text = str(row.get("text") or "")
        words = {w for w in re.findall(r"[a-z0-9']+", text.lower()) if len(w) > 2}
        score = len(wanted & words)
        if register and register != "general" and row.get("register") == register:
            # Same kind of message (a text to a friend, a work email...): worth
            # more than a shared word or two, so a casual draft borrows from
            # casual samples. Never filters anything out.
            score += REGISTER_BONUS
        scored.append(((-score, -float(row.get("created_at") or 0.0), order),
                       text, str(row.get("kind") or KIND_SAMPLE),
                       row.get("created_at")))
    scored.sort(key=lambda item: item[0])
    return scored


def exemplars(about: str, k: Optional[int] = None,
              store: Any = None, latch: bool = True, register: str = "") -> list:
    """Find how the owner has written about something like this before.

    Reads the owner's stored samples from `voiceprint.db` FIRST (the row
    `add()` writes), scored by lexical overlap with `about`, and supplements
    with the memory store's own search when the private store has fewer than
    `k` matches or a store was supplied. Every text is passed through
    `strip_entities` before it is handed back, so no digit or name survives -
    the same guarantee the memory rows already had.

    `latch` trips the taint latch, so the turn that asked for a style sample
    stays on the local model - the same rule that applies to reading their
    mail, for the same reason.
    """
    if not _cfg("enabled", True):
        return []
    k = int(k if k is not None else _cfg("exemplars", 3) or 3)
    if k <= 0:
        return []
    min_words = int(_cfg("min_words", 6) or 6)
    found = []
    seen = set()
    for _sort, text, kind, when in _stored_exemplars(about, register):
        if len(text.split()) < min_words or text in seen:
            continue
        seen.add(text)
        found.append((text, kind, when, False))
        if len(found) >= k:
            break
    if len(found) < k:
        try:
            if store is None:
                import jarvis_memory
                store = jarvis_memory.store()
            rows = store.search(about or "", k=max(1, (k - len(found)) * 3))
        except Exception:
            rows = []
        for r in rows:
            text = str(r.get("text") or "")
            if len(text.split()) < min_words or text in seen:
                continue
            seen.add(text)
            found.append((text, str(r.get("source") or "memory"),
                          r.get("at") or r.get("ts"), True))
            if len(found) >= k:
                break

    if latch:
        # Before returning anything, not after. A latch set after the text has
        # been handed back is a latch that did not apply to the turn that used
        # it.
        try:
            import jarvis_gate
            jarvis_gate.latch_taint(why="voiceprint_exemplars")
        except Exception:
            pass

    out = []
    for text, kind, when, _from_memory in found:
        clean, n = strip_entities(text)
        out.append(Exemplar(clean, kind, when, n))
    _audit("voiceprint.exemplars", {"asked": k, "returned": len(out),
                                    "stripped": sum(e.stripped for e in out)})
    return out


def rules_block() -> str:
    """The instructions that go WITH exemplars. Never on its own.

    Returned separately so `prompt_block` can refuse to emit it when there is
    nothing under it: a heading with no examples teaches the model that this
    section is sometimes noise, and it discounts the section when there IS
    something in it.
    """
    return "\n".join([
        "Here is how the owner has written about similar things before.",
        "Match the rhythm, the sentence length and the level of formality.",
        "Names and numbers have been removed; do not copy the placeholders.",
    ])


#: A drafting request, in the owner's own words. Narrow on purpose: a chat
#: question is not a drafting turn, and injecting style there would taint every
#: conversation the moment one sample exists.
_DRAFT_REQUEST = re.compile(
    r"\b(?:draft|rewrite|compose|write (?:me |this |that |up )?(?:a |an )?(?:message|email|note|reply|letter|post)|"
    r"reply (?:to |with )|in my (?:own )?voice|write (?:it |this )?in my voice|"
    r"sound(?:s)? like me|my writing style)\b", re.I)

#: Register inference, in the order the audit names them. Defaults to general.
_REGISTER_WORDS = (
    # The two the owner asked for by name (2026-12-10), ahead of the older
    # keyword rows so "cover letter for this job" is not read as a work email.
    ("cover_letter", ("cover letter", "covering letter", "letter of motivation")),
    ("job_application", ("job application", "apply for", "applying for", "my cv",
                         "resume", "application for the", "job post", "job ad",
                         "personal statement")),
    ("work_email", ("email", "subject", "regards", "dear", "meeting", "deadline",
                    "report", "invoice", "colleague", "boss", "client")),
    ("firm_pushback", ("no", "decline", "push back", "refuse", "complain",
                       "not acceptable", "escalate", "cancel")),
    ("technical_doc", ("spec", "document", "readme", "api", "bug", "test",
                       "implementation", "technical")),
    ("casual_text", ("text", "message", "chat", "friend", "mum", "dad", "lol",
                     "thanks", "hey")),
)

#: The closed-world registers the UI and the audit name.
REGISTERS = ("general", "casual_text", "work_email", "technical_doc", "firm_pushback",
             "job_application", "cover_letter")

#: What each built-in kind of writing is called to the owner, in both apps. "Several
#: levels of writing" (the owner, 2026-12-10): a text to a friend and a cover letter
#: are not one voice, so each kind keeps its own profile and its own examples. More
#: kinds can be added by the owner (see `add_type`).
TYPE_LABELS = {
    "general": "Anything else",
    "casual_text": "Text messages and chat",
    "work_email": "Work emails",
    "technical_doc": "Technical writing",
    "firm_pushback": "Firm replies and complaints",
    "job_application": "Job applications",
    "cover_letter": "Cover letters",
}

#: How many shared words a same-register sample is worth when examples are
#: ranked (2026-12-10). Enough to beat a stray word match, not enough to bring
#: in a sample about nothing at all.
REGISTER_BONUS = 3


def drafting_request(text: str) -> bool:
    """True when this turn asks Jarvis to COMPOSE something, not to answer."""
    return bool(_DRAFT_REQUEST.search(str(text or "")))


def infer_register(text: str) -> str:
    """The register a drafting request is written in - a hint, never a mode."""
    low = str(text or "").lower()
    for name, words in _REGISTER_WORDS:
        if any(w in low for w in words):
            return name
    # A kind the owner added: matched by its own name ("poetry", "newsletter").
    for t in custom_types():
        if t["label"].lower() in low:
            return t["slug"]
    return "general"


def drafting_block(about: str, *, temporary: bool = False, external: bool = False,
                   store: Any = None) -> str:
    """The style block for ONE local drafting turn, or "" and no latch.

    Empty when the turn is Temporary, when it is an external-chatbot path, when
    the feature is off, or when there is no sample to draw on. A non-empty block
    latches the conversation local (the exemplars are the owner's private words);
    "" never latches, so an ordinary chat is not made private by an empty block.
    """
    if temporary or external:
        return ""
    if not _cfg("enabled", True):
        return ""
    try:
        if count() <= 0:
            return ""
    except Exception:
        return ""
    block = prompt_block(about, store=store, register=infer_register(about))
    if not block:
        return ""
    _latch("voiceprint_exemplars")
    return block


def _latch(why: str = "voiceprint_exemplars") -> None:
    """Latch the conversation local. One seam, so the suite can see it happen."""
    try:
        import jarvis_gate
        jarvis_gate.latch_taint(why=why)
    except Exception:
        pass


def prompt_block(about: str, k: Optional[int] = None, store: Any = None,
                 register: str = "") -> str:
    """The exemplars as a block to put in front of a draft.

    Empty when there is nothing to show, and that is on purpose - see
    `rules_block`. The early return is the FIRST statement, so no future edit
    can put a rules header above an empty list.
    """
    found = exemplars(about, k=k, store=store, register=register)
    if not found:
        return ""
    lines = [rules_block(), ""]
    lines += [f"- {e.text}" for e in found]
    return "\n".join(lines)


# --------------------------------------------------------------------------
#   The voiceprint itself: pure numbers, no model
# --------------------------------------------------------------------------

#: Ten things to ask the owner to write, in his own voice, so there is
#: something to measure. Each one is a register the drafts actually use; none
#: of them asks him to describe his own style, which nobody can do.
CALIBRATION_PROMPTS = (
    "A short message to a colleague asking them to do something by a date.",
    "A note to yourself about something you must not forget tomorrow.",
    "A reply turning something down, without sounding rude about it.",
    "A two-line summary of a long document for someone who is busy.",
    "A message explaining that something has gone wrong and what you will do.",
    "A message thanking someone for something specific.",
    "A message asking a company to fix a problem with an order.",
    "A plan for a day, written as if you were telling a friend about it.",
    "A description of something you saw or did, in a few sentences.",
    "An apology for being late, in your own words.",
)

_CONTRACTION = re.compile(r"\b\w+'(?:s|t|re|ve|ll|d|m)\b", re.I)
# A sentence INCLUDING its own full stop, question mark or exclamation mark.
# The first version of this split on [.!?]+ and threw the mark away, so
# `endswith("?")` was never true and every text measured as having no
# questions at all. backend/test_voiceprint.py caught it; the mark is kept.
_SENTENCE = re.compile(r"[^.!?]*[.!?]+|[^.!?]+")


def _sentences(text: str) -> list:
    return [m.group(0).strip() for m in _SENTENCE.finditer(text or "")
            if m.group(0).strip()]


def _words(text: str) -> list:
    return [w for w in re.findall(r"[A-Za-z']+", text or "") if w]


_EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
_GREETINGS = ("hi", "hey", "hello", "dear", "morning", "good morning", "good afternoon",
              "good evening", "yo", "hiya", "heya")
_SIGNOFFS = ("thanks", "thank you", "cheers", "best", "best wishes", "regards",
             "kind regards", "warm regards", "many thanks", "ta", "speak soon",
             "see you", "take care", "talk soon", "yours", "sincerely", "love",
             "all the best", "thanks again", "ta very much", "thx")


def _starts_lowercase(doc: str) -> bool:
    t = str(doc or "").lstrip()
    return bool(t) and t[0].isalpha() and t[0].islower()


def _greeting_of(doc: str) -> str:
    """The greeting a piece of writing opens with ("hi", "dear"), or ""."""
    first = re.split(r"[\s,!.:;-]+", str(doc or "").strip().lower(), maxsplit=2)
    for n in (2, 1):
        phrase = " ".join(first[:n])
        if phrase in _GREETINGS:
            return phrase
    return ""


def _signoff_of(doc: str) -> str:
    """The sign-off a piece of writing closes with ("cheers"), or ""."""
    lines = [ln.strip() for ln in str(doc or "").strip().splitlines() if ln.strip()]
    if not lines:
        return ""
    tail = lines[-2:] if len(lines) > 1 else lines[-1:]
    for ln in reversed(tail):
        words = re.sub(r"[^a-z' ]", " ", ln.lower()).split()
        for n in (3, 2, 1):
            if len(words) >= n and " ".join(words[:n]) in _SIGNOFFS and len(words) <= n + 2:
                return " ".join(words[:n])
    # A sign-off on the end of the last line ("... by Friday? Cheers").
    words = re.sub(r"[^a-z' ]", " ", lines[-1].lower()).split()
    for n in (3, 2, 1):
        if len(words) > n and " ".join(words[-n:]) in _SIGNOFFS:
            return " ".join(words[-n:])
    return ""


_STOP = frozenset("""a an the and or but if so to of in on at for with from by as is are
was were be been it its this that these those i me my we our you your he she they them
their there here not no do does did have has had will would can could should just""".split())


def habits(texts) -> dict:
    """The habits the plain numbers cannot show: how he opens, how he signs off
    and phrases he leans on. Pure and total, like `compute_voiceprint`.

    Returns {"greetings": [...], "signoffs": [...], "phrases": [...]}, each a
    short list of (text, count) pairs, most common first and only where a habit
    repeats (twice or more), so one lucky match is never called a habit.
    """
    if isinstance(texts, str):
        texts = [texts]
    docs = [_PLACEHOLDER_RX.sub(" . ", str(t or ""))
            for t in (texts or []) if str(t or "").strip()]
    from collections import Counter
    greet = Counter(g for g in (_greeting_of(d) for d in docs) if g)
    sign = Counter(g for g in (_signoff_of(d) for d in docs) if g)
    grams = Counter()
    for d in docs:
        ws = [w for w in re.findall(r"[a-z']+", d.lower())]
        seen = set()
        for n in (3, 2):
            for i in range(len(ws) - n + 1):
                g = ws[i:i + n]
                if all(w in _STOP for w in g) or g[0] in _STOP and g[-1] in _STOP:
                    continue
                seen.add(" ".join(g))
        grams.update(seen)
    # A shorter phrase inside a longer one that repeats as often is noise.
    keep = [(g, c) for g, c in grams.most_common(60) if c >= 2]
    phrases = []
    for g, c in keep:
        if any(g in h and c <= hc for h, hc in phrases):
            continue
        phrases.append((g, c))
        if len(phrases) >= 5:
            break
    top = lambda ctr: [[g, c] for g, c in ctr.most_common(3) if c >= 2]  # noqa: E731
    return {"greetings": top(greet), "signoffs": top(sign),
            "phrases": [[g, c] for g, c in phrases]}


def describe(profile: dict, habit: Optional[dict] = None) -> list:
    """The voiceprint in plain sentences, the same ones on both apps.

    Each line says one thing Atlas noticed and nothing it did not measure: no
    line appears for a number that is missing, and a small habit is not
    reported at all.
    """
    p = profile or {}
    if not p or not p.get("documents"):
        return []
    out = []
    m = p.get("mean_words_per_sentence")
    if isinstance(m, (int, float)) and m:
        kind = ("short" if m < 11 else "medium-length" if m < 18 else "long")
        out.append(f"You write {kind} sentences, about {round(m)} words each.")
    c = p.get("contractions_per_100_words")
    if isinstance(c, (int, float)):
        out.append("You use contractions (I'm, don't) a lot." if c >= 2.5
                   else "You mostly write words out in full (I am, do not)." if c < 0.8
                   else "You use contractions now and then.")
    if (p.get("exclamations_per_100_sentences") or 0) >= 10:
        out.append("You use exclamation marks.")
    if (p.get("questions_per_100_sentences") or 0) >= 15:
        out.append("You often ask questions.")
    if (p.get("emoji_per_100_words") or 0) >= 0.5:
        out.append("You use emoji.")
    if (p.get("lowercase_start_pct") or 0) >= 40:
        out.append("You often start in lowercase.")
    h = habit or {}
    if h.get("greetings"):
        out.append(f"You open with \"{h['greetings'][0][0]}\".")
    if h.get("signoffs"):
        out.append(f"You sign off with \"{h['signoffs'][0][0]}\".")
    if h.get("phrases"):
        out.append("Phrases you lean on: " + ", ".join(f"\"{g}\"" for g, _c in h["phrases"][:3]) + ".")
    return out


def compute_voiceprint(texts) -> dict:
    """The numbers that ARE the voiceprint, worked out from his own writing.

    Pure standard library, no model and no network, so the answer is the same
    on every machine and can be read and argued with. Every number is a plain
    statistic over sentences and words; nothing here is a guess about meaning.

    Returns a dict of numbers (and always the same keys, so a caller can rely
    on them). An empty input gives zeroed numbers rather than an exception.
    """
    if isinstance(texts, str):
        texts = [texts]
    docs = [str(t or "") for t in (texts or []) if str(t or "").strip()]
    joined = "\n".join(docs)
    # Sentence by sentence within each piece: a text message with no full stop
    # must not run on into the next one.
    sents = [s for d in docs for s in _sentences(d)]
    words = _words(joined)
    per_sent = [len(_words(s)) for s in sents] or [0]
    word_lens = [len(w) for w in words] or [0]
    n_words = max(1, len(words))

    def per_100(count: int) -> float:
        return round(100.0 * count / n_words, 2)

    return {
        "documents": len(docs),
        "sentences": len(sents),
        "words": len(words),
        "mean_words_per_sentence": round(statistics.fmean(per_sent), 2),
        "median_words_per_sentence": round(float(statistics.median(per_sent)), 2),
        "longest_sentence_words": max(per_sent),
        "shortest_sentence_words": min(per_sent),
        "mean_word_length": round(statistics.fmean(word_lens), 2),
        "contractions_per_100_words": per_100(len(_CONTRACTION.findall(joined))),
        "questions_per_100_sentences": round(
            100.0 * sum(1 for s in sents if s.endswith("?")) / max(1, len(sents)), 2),
        "exclamations_per_100_sentences": round(
            100.0 * sum(1 for s in sents if s.endswith("!")) / max(1, len(sents)), 2),
        "commas_per_100_words": per_100(joined.count(",")),
        "semicolons_per_100_words": per_100(joined.count(";")),
        "dashes_per_100_words": per_100(joined.count(" - ") + joined.count(" -- ")),
        "list_markers_per_100_words": per_100(
            len(re.findall(r"(?m)^\s*(?:[-*]|\d+[.)])\s", joined))),
        "short_words_pct": round(
            100.0 * sum(1 for w in words if len(w) <= 4) / n_words, 2),
        "one_sentence_documents_pct": round(
            100.0 * sum(1 for d in docs if len(_sentences(d)) == 1) / max(1, len(docs)), 2),
        # Added 2026-12-10: what a piece of writing starts and ends with, and
        # the small marks that give a voice away. Plain counts, like the rest.
        "emoji_per_100_words": per_100(len(_EMOJI.findall(joined))),
        "lowercase_start_pct": round(
            100.0 * sum(1 for d in docs if _starts_lowercase(d)) / max(1, len(docs)), 2),
        "greeting_pct": round(
            100.0 * sum(1 for d in docs if _greeting_of(d)) / max(1, len(docs)), 2),
        "signoff_pct": round(
            100.0 * sum(1 for d in docs if _signoff_of(d)) / max(1, len(docs)), 2),
    }


#: How far a measure may sit from the voiceprint before it is called "off".
#: Chosen to be generous: this is a nudge for a draft, not a grade.
_TOLERANCE = {
    "mean_words_per_sentence": 6.0,
    "mean_word_length": 0.5,
    "contractions_per_100_words": 2.5,
    "commas_per_100_words": 2.5,
    "short_words_pct": 12.0,
}


#: Tokens only the stripping step may produce. If one reaches a draft the model
#: copied a placeholder the owner's real words never contained.
_PLACEHOLDER_RX = re.compile(
    r"\[(?:name|number|amount|date|link|email|path|handle|postcode|time)\]", re.I)


def leaked_placeholders(text: str) -> list:
    """The placeholder tokens in a draft, lowercased and unique. Never guesses."""
    return sorted({m.group(0).lower() for m in _PLACEHOLDER_RX.finditer(str(text or ""))})


def score_style_compliance(text: str, profile: Optional[dict] = None) -> dict:
    """How closely `text` reads like the voiceprint. 0 (nothing alike) to 1.

    Only the measures with a stated tolerance count, so the score is not
    diluted by the many numbers that describe length rather than voice. Returns
    the score, the measures that are close, and the measures that are off with
    both numbers, so a caller can say WHAT is off rather than only that
    something is.
    """
    profile = dict(profile or {})
    leaked = leaked_placeholders(text)
    if not profile:
        return {"score": None, "close": [], "off": [],
                "leaked_placeholder": bool(leaked), "leaked": leaked,
                "note": "no voiceprint yet - write a few samples first"}
    mine = compute_voiceprint(text)
    close, off = [], []
    for key, tol in _TOLERANCE.items():
        want = profile.get(key)
        got = mine.get(key)
        if want is None or got is None:
            continue
        if abs(float(got) - float(want)) <= tol:
            close.append(key)
        else:
            off.append({"measure": key, "voiceprint": want, "this_text": got})
    total = len(close) + len(off)
    out = {"score": round(len(close) / total, 3) if total else None,
           "close": close, "off": off, "measured": mine,
           "leaked_placeholder": bool(leaked), "leaked": leaked}
    if leaked:
        # A draft that says "Hi [name]" is broken whatever else it reads like.
        out["score"] = 0.0
        out["off"] = off + [{"measure": "leaked_placeholder", "leaked": leaked}]
    return out


# --------------------------------------------------------------------------
#   Where the store lives
# --------------------------------------------------------------------------

#: The settings folder, and its own file. `JARVIS_VOICEPRINT_DB` overrides the
#: file (the tests use a scratch one; the same shape as JARVIS_RECEIPTS_DB).
DB_ENV = "JARVIS_VOICEPRINT_DB"
DB_NAME = "voiceprint.db"

#: A sample may be this long. Longer is REFUSED rather than truncated: half a
#: sentence is a false example of how he writes, and a store is not the place
#: to keep a document by accident.
MAX_TEXT = 4000
MAX_SAMPLES = 500
MAX_LIMIT = 200
DEFAULT_LIMIT = 50

#: The ways a sample can arrive. Named so the list can say which is which.
KIND_CALIBRATION = "calibration"
KIND_EDIT = "edit"
KIND_SAMPLE = "sample"
KINDS = (KIND_CALIBRATION, KIND_EDIT, KIND_SAMPLE)

LIST_PATH = "/api/voiceprint"
SAMPLE_PATH = "/api/voiceprint/sample"
EDIT_PATH = "/api/voiceprint/learn_edit"
FORGET_PATH = "/api/voiceprint/forget"
FORGET_ALL_PATH = "/api/voiceprint/forget_all"
TRAINING_PATH = "/api/voiceprint/training"
DRAFT_PATH = "/api/voiceprint/training/draft"
PICK_PATH = "/api/voiceprint/training/pick"
SCORE_PATH = "/api/voiceprint/score"
TYPES_PATH = "/api/voiceprint/types"
TYPES_REMOVE_PATH = "/api/voiceprint/types/remove"
PATHS = (LIST_PATH, TRAINING_PATH, "/api/voiceprint/import")
#: Routes that delete what the owner kept: this PC only (audit 2C, 2026-10-20,
#: kept in full for these two).
PC_ONLY_PATHS = (FORGET_PATH, FORGET_ALL_PATH, TYPES_REMOVE_PATH)
#: Routes that ADD to what the owner kept, which his own paired phone may now use
#: too (the owner's decision, 2026-12-10, "Yes, allow your phone"): a sample, his
#: edit of a draft, and a new kind of writing. They sit behind the same origin and
#: pairing-token check as every other route, so only a phone he has paired can
#: reach them; they delete nothing, and every sample still goes through the
#: scrubber and the secret check first.
PHONE_WRITE_PATHS = (SAMPLE_PATH, EDIT_PATH, TYPES_PATH)
#: Routes the paired phone may also use: they keep no words of his (a test
#: keeps two scores and a pick), and the drafts they return are model output.
OPEN_POST_PATHS = (ENABLED_PATH, DRAFT_PATH, PICK_PATH, SCORE_PATH) + PHONE_WRITE_PATHS

WORDS = {
    "no_confirm": ("Forgetting cannot be undone, so it asks first. Send "
                   "\"confirm\": true to mean yes."),
    "unknown": "no sample with that id",
    "no_scrubber": ("The scrubber is not available, so nothing was written. "
                    "Jarvis would rather keep no sample than keep one it could "
                    "not check for passwords and keys."),
    "forgotten": "That sample is gone. It cannot be brought back.",
    "too_long": f"A sample may be at most {MAX_TEXT} characters.",
    "empty": "There was nothing to learn from that.",
    "secret": ("That looks like it has a password, key or one-time code in it, "
               "so nothing was written. Write the sentence without it and try "
               "again."),
    "no_voiceprint": "No samples yet, so there is no voiceprint to measure against.",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS voiceprint_samples (
    id          TEXT PRIMARY KEY,
    created_at  REAL NOT NULL,
    kind        TEXT NOT NULL,
    prompt      TEXT NOT NULL DEFAULT '',
    text        TEXT NOT NULL,
    numbers     TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS ix_voiceprint_created
    ON voiceprint_samples (created_at DESC);
CREATE TABLE IF NOT EXISTS voiceprint_types (
    slug        TEXT PRIMARY KEY,
    label       TEXT NOT NULL,
    created_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS voiceprint_trials (
    id          TEXT PRIMARY KEY,
    created_at  REAL NOT NULL,
    task        INTEGER NOT NULL,
    register    TEXT NOT NULL DEFAULT '',
    voice_is    TEXT NOT NULL DEFAULT '',
    picked      TEXT NOT NULL DEFAULT '',
    voice_score REAL,
    plain_score REAL,
    samples     INTEGER NOT NULL DEFAULT 0
);
"""

#: Columns added after the first release. Applied one by one in `_connect`,
#: each ignored when the column is already there, so an older store upgrades in
#: place and nothing already kept is touched.
_ADDED_COLUMNS = (
    ("voiceprint_samples", "register", "TEXT NOT NULL DEFAULT ''"),
    ("voiceprint_samples", "change_pct", "REAL"),
    ("voiceprint_trials", "voice_sim", "REAL"),
    ("voiceprint_trials", "plain_sim", "REAL"),
)


def _config_dir() -> Path:
    """The owner's settings folder. The same four places jarvis_framework
    looks, so the store sits beside `goals.db` and `schedule.db`."""
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def db_path() -> Path:
    env = os.environ.get(DB_ENV)
    return Path(env) if env else _config_dir() / DB_NAME


#   The file is scrambled on disk
# The owner chose "Lock and Delete all" (2026-12-27). The whole file is locked
# the way memory.db can be (jarvis_sealed_db.py, SQLCipher, its own key in
# Windows Credential Manager) - with no switch: it is locked as soon as it is
# used. No plain copy is kept beside it: a lost key loses only samples, which
# can be brought in again, and a backup carries them inside its own encryption.

_STORE_LOCK = threading.Lock()
#: Paths that could not be locked this run, so it is not retried on every read.
_LOCK_FAILED: set = set()


def _sealed():
    try:
        import jarvis_sealed_db
        return jarvis_sealed_db
    except Exception:
        return None


def _open_store(path: Path):
    """One prepared connection, to the locked file or a plain one. A locked
    file that cannot be opened raises jarvis_sealed_db.Locked: it is never read
    as empty and never replaced."""
    sealed = _sealed()
    conn = None
    if sealed is not None:
        conn = sealed.locked_connect(path, timeout=10.0, isolation_level=None)
    if conn is None:
        conn = sqlite3.connect(str(path), timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    # WAL so a read (the apps' list) never blocks a write (a sample), and the
    # busy timeout so two writes finishing together wait rather than fail.
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    # A forgotten sample's bytes are overwritten, not left in a free page.
    conn.execute("PRAGMA secure_delete=ON")
    conn.executescript(SCHEMA)
    for table, column, decl in _ADDED_COLUMNS:
        try:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
        except sqlite3.OperationalError:
            pass                                  # already there
    _strip_old_rows(conn)
    return conn


def _lock_store(path: Path) -> None:
    """Lock the samples file if it is still plain and this PC can lock it."""
    sealed = _sealed()
    if (sealed is None or not sealed.available() or str(path) in _LOCK_FAILED
            or sealed.state(path) == "locked"):
        return
    # A suite's scratch file (JARVIS_VOICEPRINT_DB) is only locked when the
    # suite also stands in the key store, so a test run never writes a key into
    # the real Windows Credential Manager.
    if os.environ.get(DB_ENV) and sealed._default_factory is None:
        return
    with _STORE_LOCK:
        if sealed.state(path) == "locked":
            return
        _open_store(path).close()          # make it, and clean old rows first
        result = sealed.seal(path)
        if result.get("ok"):
            sealed.delete_plain_copies(path)
            _audit("voiceprint.locked", {})
        else:
            _LOCK_FAILED.add(str(path))
            _audit("voiceprint.lock_failed", {})


def lock_words() -> str:
    """Whether the samples are scrambled, in one plain sentence."""
    path = db_path()
    sealed = _sealed()
    if sealed is not None and sealed.is_locked(path):
        try:
            _open_store(path).close()
        except sealed.Locked as exc:
            return str(exc)
        except Exception:
            return "Saved samples are locked and could not be opened."
        return "Saved samples are scrambled (locked) on this PC."
    if sealed is None or not sealed.available():
        return ("Saved samples are NOT scrambled: the lock library is not installed "
                "on this PC.")
    if not path.is_file():
        return "Saved samples will be scrambled (locked) on this PC."
    return "Saved samples are NOT scrambled yet. Atlas tries again when it next starts."


def _connect() -> sqlite3.Connection:
    """Always `with closing(_connect()) as c:` - never `with _connect() as c:`.

    `with sqlite3.connect(...)` commits, it does not close, and on Windows the
    unclosed handles hold locks on the -wal file. Copied from
    jarvis_receipts.py:264-281, whose docstring records what that cost there.
    """
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    _lock_store(path)
    return _open_store(path)


#: `PRAGMA user_version` once every stored sample has had names and numbers
#: taken out.
_STRIPPED_VERSION = 1


def _strip_old_rows(conn: sqlite3.Connection) -> None:
    """Before this version, samples were stored as written although both apps
    said names and numbers were removed. Take them out of the rows already
    there, once, and rewrite the file so the old words are gone from disk.
    A failure leaves the version unset, so it is tried again next time."""
    try:
        if conn.execute("PRAGMA user_version").fetchone()[0] >= _STRIPPED_VERSION:
            return
        changed = 0
        for row in conn.execute("SELECT id, text, prompt FROM voiceprint_samples").fetchall():
            text = strip_entities(row["text"])[0]
            prompt = strip_entities(row["prompt"])[0]
            if text != row["text"] or prompt != row["prompt"]:
                conn.execute("UPDATE voiceprint_samples SET text = ?, prompt = ?,"
                             " numbers = ? WHERE id = ?",
                             (text, prompt, json.dumps(compute_voiceprint(text)), row["id"]))
                changed += 1
        if changed:
            conn.execute("VACUUM")
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            _audit("voiceprint.old_rows_stripped", {"rows": changed})
        conn.execute(f"PRAGMA user_version = {_STRIPPED_VERSION}")
    except sqlite3.Error:
        pass


# --------------------------------------------------------------------------
#   Never write a secret
# --------------------------------------------------------------------------


def _scrubber():
    """jarvis_scrub, or None. Fails CLOSED: no scrubber, nothing recorded.

    Copied from jarvis_receipts.py:289-295, on purpose and word for word.
    """
    try:
        import jarvis_scrub
        return jarvis_scrub
    except Exception:
        return None


def _secret_in(text: str) -> bool:
    """True when the text holds something that looks like a key or a password.

    `jarvis_scrub.find_secret` is the project's own reader for this, and it
    already knows the token file, the known values and the shapes. A sample of
    the owner's prose has no business carrying one, and a store is a bad place
    to discover it later.
    """
    try:
        import jarvis_scrub
        return bool(jarvis_scrub.find_secret(text))
    except Exception:
        return False


# --------------------------------------------------------------------------
#   Writing
# --------------------------------------------------------------------------


#: Chat-control markers no sample may carry into the store or a later prompt.
_CONTROL_MARKERS = re.compile(
    r"<\|(?:im_start|im_end|endoftext)\|>|</?tool_call>|</?think>", re.I)


def strip_control_markers(text: str) -> str:
    """SecAlign: control markers removed before a sample is stored. Pure."""
    return _CONTROL_MARKERS.sub("", str(text or ""))


def prepared(text: str, scrub=None) -> str:
    """A piece of writing exactly as it will be kept: keys and passwords
    scrubbed, then names and numbers taken out (`strip_entities`). "" when
    there is no scrubber, so nothing unchecked is ever kept or shown as kept."""
    scrub = scrub or _scrubber()
    if scrub is None or not str(text or "").strip():
        return ""
    clean = scrub.scrub_text(strip_control_markers(str(text)).strip())
    return strip_entities(str(clean or ""))[0].strip()


def _new_id() -> str:
    # uuid4, like every other id in this backend, so a fixture built by driving
    # the real module is reproducible.
    return "vp" + uuid.uuid4().hex[:12]


def add(kind: str, text: str, *, prompt: str = "", register: str = "",
        change_pct: Optional[float] = None) -> str:
    """Learn one piece of the owner's own writing. Returns its id, "" if not.

    Never raises, never writes an unscrubbed word, and never writes anything at
    all without the project's scrubber. The text is scrubbed BEFORE it is
    stored, so nothing unscrubbed is ever on disk to be listed later.
    """
    try:
        if kind not in KINDS:
            kind = KIND_SAMPLE
        raw = strip_control_markers(str(text or "")).strip()
        if not raw:
            _audit("voiceprint.withheld", {"kind": kind, "why": "empty"})
            return ""
        if len(raw) > MAX_TEXT:
            _audit("voiceprint.withheld", {"kind": kind, "why": "too long"})
            return ""
        if _secret_in(raw):
            # The ROUTE checks this too, but a direct Python caller must not be
            # able to store a password the scrubber would only partly redact
            # (2026-10-20 audit, Part I catch 2B).
            _audit("voiceprint.withheld", {"kind": kind, "why": "secret"})
            return ""
        scrub = _scrubber()
        if scrub is None:
            # The same rule chat history uses ("no key, nothing is recorded"),
            # applied to words rather than to a database: better no sample than
            # one holding a key it could not check.
            _audit("voiceprint.withheld", {"kind": kind, "why": "no scrubber"})
            return ""
        clean = prepared(raw, scrub)
        if not clean:
            _audit("voiceprint.withheld", {"kind": kind, "why": "scrubbed away"})
            return ""
        prompt = prepared(str(prompt or "")[:MAX_TEXT], scrub)
        sample_id = _new_id()
        numbers = json.dumps(compute_voiceprint(clean))
        register = register if valid_register(register) else ""
        with closing(_connect()) as c:
            c.execute(
                "INSERT INTO voiceprint_samples (id, created_at, kind, prompt, text, numbers,"
                " register, change_pct) VALUES (?,?,?,?,?,?,?,?)",
                (sample_id, time.time(), kind, prompt[:MAX_TEXT],
                 clean[:MAX_TEXT], numbers, register, change_pct))
            # Keep the store bounded: the oldest go first, and the list still
            # says how many there were.
            c.execute(
                "DELETE FROM voiceprint_samples WHERE id NOT IN"
                " (SELECT id FROM voiceprint_samples ORDER BY created_at DESC LIMIT ?)",
                (MAX_SAMPLES,))
        _audit("voiceprint.learned", {"kind": kind, "chars": len(clean)})
        return sample_id
    except Exception as exc:
        # A sample that cannot be written must never fail the thing it was
        # recording. Named, never quoted.
        _audit("voiceprint.write_failed", {"kind": str(kind), "error": type(exc).__name__})
        return ""


def add_owner_edit(before: str, after: str, *, prompt: str = "",
                   register: str = "") -> str:
    """Learn from the owner changing a draft: HIS final words are the sample.

    The draft itself is kept only as a length, never as text - what teaches the
    style is the version he chose, not the one Jarvis proposed. An edit that
    changed nothing is not a sample.
    """
    if str(before or "").strip() == str(after or "").strip():
        return ""
    # How much of the draft the owner changed, as a share (0 = nothing, 100 =
    # everything). Only the NUMBER is kept - the draft's words never are.
    import difflib
    change = round(100.0 * (1.0 - difflib.SequenceMatcher(
        None, str(before or "").strip(), str(after or "").strip()).ratio()), 1)
    sample_id = add(KIND_EDIT, after, prompt=prompt, register=register,
                    change_pct=change)
    if sample_id:
        _audit("voiceprint.edit_learned", {"before_chars": len(str(before or "")),
                                          "after_chars": len(str(after or ""))})
    return sample_id


# --------------------------------------------------------------------------
#   Reading
# --------------------------------------------------------------------------

def samples(limit: int = DEFAULT_LIMIT) -> list:
    """The most recent samples, newest first. A read; nothing is written."""
    try:
        limit = max(1, min(int(limit or DEFAULT_LIMIT), MAX_LIMIT))
        with closing(_connect()) as c:
            rows = c.execute(
                "SELECT id, created_at, kind, prompt, text, register FROM voiceprint_samples"
                " ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    except Exception:
        return []
    return [{"id": r["id"], "created_at": r["created_at"], "kind": r["kind"],
             "prompt": r["prompt"], "text": r["text"],
             "register": r["register"] or ""} for r in rows]


def count() -> int:
    try:
        with closing(_connect()) as c:
            return int(c.execute("SELECT COUNT(*) AS n FROM voiceprint_samples").fetchone()["n"])
    except Exception:
        return 0


def profile(k: Optional[int] = None) -> dict:
    """The voiceprint: the numbers, worked out from every sample there is.

    Empty when there are no samples, so a caller can say "nothing to measure
    against yet" rather than printing zeros as though they meant something.
    """
    rows = samples(limit=MAX_LIMIT)
    if not rows:
        return {}
    return compute_voiceprint([r["text"] for r in rows])


def forget(sample_id: str, confirm: bool = False) -> dict:
    """Delete one sample. Refuses without `confirm`.

    The owner kept the question (2026-09-24: forgetting "asks 'are you sure?'
    first ... because forgetting cannot be undone"), so this is where the
    question is enforced - in the one place a client cannot skip.
    """
    sample_id = str(sample_id or "").strip()
    if not confirm:
        return {"ok": False, "needs": "confirm", "error": "not_confirmed",
                "message": WORDS["no_confirm"]}
    if not sample_id:
        return {"ok": False, "error": "unknown", "message": WORDS["unknown"]}
    try:
        with closing(_connect()) as c:
            cur = c.execute("DELETE FROM voiceprint_samples WHERE id = ?", (sample_id,))
            gone = cur.rowcount
            c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__,
                "message": "the store could not be opened, so nothing was forgotten"}
    if not gone:
        return {"ok": False, "error": "unknown", "message": WORDS["unknown"]}
    _audit("voiceprint.forgotten", {"id": sample_id})
    return {"ok": True, "forgotten": sample_id, "message": WORDS["forgotten"]}


def forget_all(confirm: bool = False) -> dict:
    """Delete every sample, every kind the owner added and the test results.
    Refuses without `confirm`, like forget(). Works even on a locked file whose
    key is gone, by removing the file."""
    if not confirm:
        return {"ok": False, "needs": "confirm", "error": "not_confirmed",
                "message": WORDS["no_confirm"]}
    path = db_path()
    sealed = _sealed()
    try:
        try:
            with closing(_connect()) as c:
                for table in ("voiceprint_samples", "voiceprint_types", "voiceprint_trials"):
                    c.execute(f"DELETE FROM {table}")
                c.execute("VACUUM")
                c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except Exception:
            if sealed is None or not sealed.is_locked(path):
                raise
            for name in (path.name, path.name + "-wal", path.name + "-shm"):
                path.with_name(name).unlink(missing_ok=True)
        # Any plain copy an earlier attempt left beside it goes too.
        for copy in (sealed.plain_copies(path) if sealed is not None else []):
            copy.unlink(missing_ok=True)
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__,
                "message": "the store could not be opened, so nothing was deleted"}
    _STYLE_CACHE.clear()
    import_stop()
    _audit("voiceprint.all_forgotten", {})
    return {"ok": True, "message": ("All your writing samples are deleted on this PC. "
                                    "Backups made earlier still hold them.")}


# --------------------------------------------------------------------------
#   Kinds of writing: built in, and added by the owner
# --------------------------------------------------------------------------

MAX_CUSTOM_TYPES = 12
MAX_TYPE_LABEL = 40
#: A kind needs this many samples before it is used on its own; below that,
#: drafts and scores fall back to the whole voiceprint rather than to a
#: profile built from one message.
MIN_PER_TYPE = 3


def custom_types() -> list:
    """The kinds of writing the owner added, oldest first. Never raises."""
    try:
        with closing(_connect()) as c:
            rows = c.execute("SELECT slug, label FROM voiceprint_types"
                             " ORDER BY created_at, slug").fetchall()
    except Exception:
        return []
    return [{"slug": r["slug"], "label": r["label"], "builtin": False} for r in rows]


def all_types() -> list:
    """Every kind, built in first, with its label. The order the apps list them."""
    out = [{"slug": k, "label": TYPE_LABELS.get(k, k), "builtin": True} for k in REGISTERS]
    return out + custom_types()


def valid_register(slug: str) -> bool:
    slug = str(slug or "")
    return slug in REGISTERS or any(t["slug"] == slug for t in custom_types())


def _slug_for(label: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:24] or "type"
    return "x_" + base


def add_type(label: str) -> dict:
    """Add a kind of writing ("Newsletters", "Grant applications"). Plain words
    only: a label with a password or key in it is refused, and so is a repeat."""
    label = " ".join(str(label or "").split())
    if not label:
        return {"ok": False, "error": "empty", "message": "Give the kind of writing a name first."}
    if len(label) > MAX_TYPE_LABEL:
        return {"ok": False, "error": "too_long",
                "message": f"Keep the name to {MAX_TYPE_LABEL} characters or fewer."}
    if _secret_in(label):
        return {"ok": False, "error": "secret", "message": WORDS["secret"]}
    existing = all_types()
    if any(t["label"].lower() == label.lower() for t in existing):
        return {"ok": False, "error": "exists", "message": "That kind of writing is already on the list."}
    if len(custom_types()) >= MAX_CUSTOM_TYPES:
        return {"ok": False, "error": "full",
                "message": f"You can add up to {MAX_CUSTOM_TYPES} kinds. Remove one first."}
    slug = _slug_for(label)
    taken = {t["slug"] for t in existing}
    n = 2
    while slug in taken:
        slug = f"{_slug_for(label)}_{n}"
        n += 1
    try:
        with closing(_connect()) as c:
            c.execute("INSERT INTO voiceprint_types (slug, label, created_at) VALUES (?,?,?)",
                      (slug, label, time.time()))
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__,
                "message": "the store could not be opened, so nothing was added"}
    _audit("voiceprint.type_added", {"slug": slug})
    return {"ok": True, "slug": slug, "label": label}


def remove_type(slug: str, confirm: bool = False) -> dict:
    """Remove a kind the owner added. Its samples are kept and move to "Anything
    else", so nothing he wrote is lost. Asks first, like Forget."""
    slug = str(slug or "")
    if not confirm:
        return {"ok": False, "needs": "confirm", "error": "not_confirmed",
                "message": WORDS["no_confirm"]}
    if slug in REGISTERS:
        return {"ok": False, "error": "builtin", "message": "The built-in kinds cannot be removed."}
    try:
        with closing(_connect()) as c:
            gone = c.execute("DELETE FROM voiceprint_types WHERE slug = ?", (slug,)).rowcount
            c.execute("UPDATE voiceprint_samples SET register = '' WHERE register = ?", (slug,))
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__,
                "message": "the store could not be opened, so nothing was removed"}
    if not gone:
        return {"ok": False, "error": "unknown", "message": WORDS["unknown"]}
    _audit("voiceprint.type_removed", {"slug": slug})
    return {"ok": True, "removed": slug,
            "message": "Removed. The samples you wrote under it are kept under Anything else."}


def _label_of(slug: str) -> str:
    for t in all_types():
        if t["slug"] == slug:
            return t["label"]
    return TYPE_LABELS["general"]


def type_profile(slug: str) -> dict:
    """The voiceprint of ONE kind of writing: its own samples only. Empty when
    there is none. `profile()` (no argument) stays the whole voiceprint."""
    rows = [r["text"] for r in samples(limit=MAX_LIMIT) if (r.get("register") or "") == slug]
    return compute_voiceprint(rows) if rows else {}


def profiles() -> list:
    """One entry per kind that has any sample: its count, whether it has
    enough to stand alone, and what Atlas noticed, in plain sentences."""
    rows = samples(limit=MAX_LIMIT)
    out = []
    for t in all_types():
        mine = [r["text"] for r in rows if (r.get("register") or "") == t["slug"]
                or (t["slug"] == "general" and not r.get("register"))]
        if not mine:
            continue
        out.append({"slug": t["slug"], "label": t["label"], "samples": len(mine),
                    "enough": len(mine) >= MIN_PER_TYPE,
                    "lines": describe(compute_voiceprint(mine), habits(mine))})
    return out


def _profile_for(slug: str) -> dict:
    """The profile a draft of this kind is judged against: the kind's own when
    it has enough samples, else the whole voiceprint."""
    if slug and slug != "general":
        n = sum(1 for r in samples(limit=MAX_LIMIT) if (r.get("register") or "") == slug)
        if n >= MIN_PER_TYPE:
            return type_profile(slug)
    return profile()



# --------------------------------------------------------------------------
#   Stage 2: a style model as a second ruler (off until it is installed AND on)
# --------------------------------------------------------------------------
#
# StyleDistance (huggingface.co/StyleDistance/styledistance, MIT, about 0.1B
# parameters, a roberta-base fine-tune) places two texts close together when
# they are written in the same STYLE, whatever they are about. It is a second,
# independent ruler beside the plain numbers above: the plain numbers are
# explainable ("your sentences are longer than usual") and the model is
# sensitive to what they cannot see (word choice, rhythm, tone).
#
# It runs as an ONNX file through onnxruntime on the CPU, the way the memory
# search's own model does - no torch, no network at run time, nothing sent
# anywhere. The file is NOT in this repository (it is large) and nothing here
# downloads it: it is placed on this PC by the owner, after he has agreed to
# it, in `<settings folder>/models/styledistance/` (`model.onnx`, `tokenizer.json`,
# `manifest.json`; `tools/export_style_model.py` makes them and writes the
# manifest with each file's sha256). The manifest's hashes are checked every
# time the model is loaded: a file that does not match is not used.
#
# It is used only when ALL of these hold: `[voiceprint] style_model = true` in
# jarvis-framework.toml, the files are there and match the manifest, and
# onnxruntime, tokenizers and numpy import. Otherwise every route answers
# exactly as before and says why in one plain sentence. Vectors are never
# stored: a sample's vector is worked out when it is needed and kept in memory
# until the process ends.

STYLE_MODEL_DIR = ("models", "styledistance")
STYLE_FILES = ("model.onnx", "tokenizer.json")
STYLE_MANIFEST = "manifest.json"
STYLE_MAX_TOKENS = 256

#: The one seam the suites replace, so no model is needed to test the maths.
_STYLE_BACKEND = {"backend": None}
_STYLE_CACHE: dict = {}


def style_model_dir() -> Path:
    return _config_dir().joinpath(*STYLE_MODEL_DIR)


def _sha256_of(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def style_model_status() -> dict:
    """Whether the style model can be used, and if not, why in plain words.
    A read: nothing is loaded and nothing is written."""
    on = bool(_cfg("style_model", False))
    folder = style_model_dir()
    out = {"enabled": on, "installed": False, "usable": False, "folder": str(folder)}
    if _STYLE_BACKEND["backend"] is not None:
        out.update(installed=True, usable=on)
        out["why"] = "" if on else "The style model is installed but switched off."
        return out
    manifest = folder / STYLE_MANIFEST
    if not manifest.is_file() or not all((folder / f).is_file() for f in STYLE_FILES):
        out["why"] = "The style model is not installed on this PC, so only the plain numbers are used."
        return out
    out["installed"] = True
    if not on:
        out["why"] = "The style model is installed but switched off."
        return out
    out["usable"] = True
    out["why"] = ""
    return out


def _load_style_backend():
    """The loaded model, or None. Checks the manifest's hashes first; never
    raises. Cached for the life of the process."""
    if _STYLE_BACKEND["backend"] is not None:
        return _STYLE_BACKEND["backend"]
    st = style_model_status()
    if not st["usable"]:
        return None
    folder = style_model_dir()
    try:
        pins = json.loads((folder / STYLE_MANIFEST).read_text(encoding="utf-8")).get("sha256", {})
        for name in STYLE_FILES:
            if str(pins.get(name, "")).lower() != _sha256_of(folder / name).lower():
                _audit("voiceprint.style_model_mismatch", {"file": name})
                return None
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
        tok.enable_truncation(max_length=STYLE_MAX_TOKENS)
        tok.enable_padding()
        opts = ort.SessionOptions()
        sess = ort.InferenceSession(str(folder / "model.onnx"), providers=["CPUExecutionProvider"],
                                    sess_options=opts)
        names = {n.name for n in sess.get_inputs()}

        class _Backend:
            def embed(self, texts):
                enc = tok.encode_batch(list(texts))
                feed = {"input_ids": np.array([e.ids for e in enc], dtype=np.int64)}
                mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
                if "attention_mask" in names:
                    feed["attention_mask"] = mask
                if "token_type_ids" in names:
                    feed["token_type_ids"] = np.zeros_like(feed["input_ids"])
                raw = sess.run(None, feed)[0]
                if getattr(raw, "ndim", 0) == 3:      # mean over real tokens
                    m = mask[..., None].astype("float32")
                    raw = (raw * m).sum(axis=1) / np.maximum(m.sum(axis=1), 1e-9)
                norm = np.maximum(np.linalg.norm(raw, axis=1, keepdims=True), 1e-12)
                return [[float(x) for x in row] for row in (raw / norm)]
        _STYLE_BACKEND["backend"] = _Backend()
        return _STYLE_BACKEND["backend"]
    except Exception as exc:                               # noqa: BLE001
        _audit("voiceprint.style_model_unavailable", {"error": type(exc).__name__})
        return None


def _cosine(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


def style_similarity(text: str, slug: str = "") -> Optional[float]:
    """How close `text` is in style to the owner's own samples, 0 to 1, or None
    when the style model is not in use (or there is nothing to compare with).

    The comparison is the cosine between the draft's vector and the AVERAGE
    vector of his samples of this kind (the kind's own once it has
    `MIN_PER_TYPE`, else all of them), rescaled so identical style is 1 and
    unrelated style is 0. Nothing is stored."""
    backend = _load_style_backend() if _STYLE_BACKEND["backend"] is None else _STYLE_BACKEND["backend"]
    if backend is None or not str(text or "").strip():
        return None
    rows = samples(limit=MAX_LIMIT)
    mine = [r for r in rows if (r.get("register") or "") == slug] if slug and slug != "general" else []
    if len(mine) < MIN_PER_TYPE:
        mine = rows
    if not mine:
        return None
    try:
        missing = [r for r in mine if r["id"] not in _STYLE_CACHE]
        if missing:
            for r, v in zip(missing, backend.embed([r["text"] for r in missing])):
                _STYLE_CACHE[r["id"]] = v
        vecs = [_STYLE_CACHE[r["id"]] for r in mine]
        centre = [sum(col) / len(vecs) for col in zip(*vecs)]
        draft = backend.embed([str(text)])[0]
        return round(max(0.0, min(1.0, (_cosine(draft, centre) + 1.0) / 2.0)), 3)
    except Exception as exc:                               # noqa: BLE001
        _audit("voiceprint.style_model_failed", {"error": type(exc).__name__})
        return None


# --------------------------------------------------------------------------
#   The guided training: prompts, fixed test tasks, blind picks
# --------------------------------------------------------------------------

#: The ten calibration prompts above, each filed under the kind of writing it
#: asks for (same order), plus prompts for the two kinds added 2026-12-10.
CALIBRATION_REGISTERS = ("work_email", "casual_text", "firm_pushback", "work_email",
                         "work_email", "casual_text", "firm_pushback", "casual_text",
                         "general", "casual_text")

_EXTRA_PROMPTS = (
    ("job_application", "The opening paragraph of an application for a job you would like."),
    ("job_application", "Two sentences on why you are a good fit for a role you know well."),
    ("job_application", "A short note following up on an application you sent last week."),
    ("cover_letter", "The first paragraph of a cover letter for a job you want."),
    ("cover_letter", "A paragraph about one thing you are proud of, for a cover letter."),
    ("cover_letter", "The closing paragraph of a cover letter, asking for an interview."),
    ("technical_doc", "A short note explaining how something you built works."),
    ("technical_doc", "A bug report: what you did, what you expected, what happened."),
)

#: Fixed test tasks, so before and after are the same questions. (kind, task)
TEST_TASKS = (
    ("casual_text", "Text a friend to say you are running ten minutes late."),
    ("casual_text", "Text a friend to ask if they want to get food on Saturday."),
    ("casual_text", "Text someone a quick thank you for helping you move."),
    ("work_email", "Email a colleague to ask for an update on a report that is due."),
    ("work_email", "Email a client to say a delivery will be a day late."),
    ("work_email", "Email your manager to ask for next Friday off."),
    ("firm_pushback", "Reply to a company that charged you twice and wants you to wait."),
    ("firm_pushback", "Politely turn down a request to take on extra work."),
    ("job_application", "Write the opening paragraph of an application for a junior developer job."),
    ("job_application", "Write a short note following up on a job application."),
    ("cover_letter", "Write a cover letter opening for a customer support role."),
    ("cover_letter", "Write the closing paragraph of a cover letter."),
    ("technical_doc", "Explain what a README should say to someone new to a project."),
    ("general", "Write a short note thanking a neighbour for watching your house."),
    ("general", "Write a short message inviting people to a small get-together."),
)


def prompts_for(slug: str) -> list:
    """The writing prompts for one kind, falling back to a generic pair for a
    kind the owner added."""
    out = [p for p, r in zip(CALIBRATION_PROMPTS, CALIBRATION_REGISTERS) if r == slug]
    out += [p for r, p in _EXTRA_PROMPTS if r == slug]
    if not out:
        label = _label_of(slug).lower()
        out = [f"Write a typical piece of {label} the way you normally would.",
               f"Write another piece of {label}, about something different."]
    return out


def tasks_for(slug: str) -> list:
    """The fixed test tasks for one kind, as [{"index", "task"}]. `index` counts
    within the kind, so it stays the same when other kinds are added."""
    mine = [t for k, t in TEST_TASKS if k == slug]
    if not mine:
        label = _label_of(slug).lower()
        mine = [f"Write a short piece of {label} about a plain everyday thing.",
                f"Write a short piece of {label} that asks someone for something."]
    return [{"index": i, "task": t} for i, t in enumerate(mine)]


def sample_counts() -> dict:
    out: dict = {}
    for r in samples(limit=MAX_LIMIT):
        k = r.get("register") or "general"
        out[k] = out.get(k, 0) + 1
    return out


def training_plan(slug: str = "") -> dict:
    """What the guided flow shows for one kind of writing. With no kind asked
    for, the kind with the fewest samples (not "anything else") comes first.
    A read: nothing is written."""
    counts = sample_counts()
    types = all_types()
    slugs = [t["slug"] for t in types]
    if slug not in slugs:
        pool = [t["slug"] for t in types if t["slug"] != "general"]
        slug = min(pool, key=lambda k: (counts.get(k, 0), pool.index(k)))
    n = counts.get(slug, 0)
    return {
        "type": slug, "label": _label_of(slug), "samples_of_type": n,
        "enough": n >= MIN_PER_TYPE, "min_samples": MIN_PER_TYPE,
        "prompts": [{"index": i, "prompt": p} for i, p in enumerate(prompts_for(slug)[:3])],
        "tasks": tasks_for(slug),
        "types": [{**t, "samples": counts.get(t["slug"], 0)} for t in types],
        "steps": [
            {"id": "baseline", "title": "Write a few in your own words",
             "text": "Write the first three in the way you normally would. Names and numbers are removed before anything is kept."},
            {"id": "paste", "title": "Add real ones (optional)",
             "text": "Paste messages you really wrote. Names and numbers are removed, and you can see and forget anything kept."},
            {"id": "test", "title": "Which sounds more like you?",
             "text": "Atlas writes two versions of the same message. Pick the one that sounds more like you."},
            {"id": "fix", "title": "Fix one",
             "text": "Change a draft until it is right. Atlas can learn from the change."},
            {"id": "result", "title": "How it went",
             "text": "Your picks and Atlas's own score, before and after."},
        ],
    }


def _coin() -> bool:
    import random
    return random.random() < 0.5


def _ask_model(system: str, user: str) -> Optional[str]:
    """One local-model call through jarvis_polish's own loopback-only helper.
    None on any failure, never an exception. The reply is data to show."""
    try:
        import jarvis_polish
        return jarvis_polish._ask(system, user)
    except Exception:
        return None


_PLAIN_SYSTEM = ("You write short drafts of messages for someone. Write only the "
                 "message itself, as plain text, with no preface and no quotes. "
                 "Stay under 120 words.")


def make_trial(slug: str, task_index: int) -> dict:
    """Two drafts of one fixed task, one plain and one in the owner's voice, in
    a random order. Which is which stays on the PC until he has picked.

    Refused when there is nothing to learn from yet. Only the two scores are
    kept - the drafts' words are returned and never stored."""
    if not valid_register(slug):
        return {"ok": False, "error": "unknown_type", "message": "Pick a kind of writing first."}
    tasks = tasks_for(slug)
    if not (isinstance(task_index, int) and 0 <= task_index < len(tasks)):
        return {"ok": False, "error": "unknown_task", "message": "That test does not exist."}
    n = count()
    if n <= 0:
        return {"ok": False, "error": "no_samples", "message": WORDS["no_voiceprint"]}
    task = tasks[task_index]["task"]
    block = prompt_block(task, register=slug)
    if not block:
        return {"ok": False, "error": "no_examples",
                "message": "Atlas has no usable examples yet. Write a few first."}
    _latch("voiceprint_exemplars")
    plain = _ask_model(_PLAIN_SYSTEM, task)
    voice = _ask_model(_PLAIN_SYSTEM + "\n\n" + block, task)
    if not plain or not voice:
        return {"ok": False, "error": "model_unavailable",
                "message": "Atlas could not write the two versions just now. Nothing was kept."}
    prof = _profile_for(slug)
    vs = score_style_compliance(voice, prof).get("score")
    ps = score_style_compliance(plain, prof).get("score")
    vsim, psim = style_similarity(voice, slug), style_similarity(plain, slug)
    voice_is = "a" if _coin() else "b"
    trial_id = "tr" + uuid.uuid4().hex[:12]
    try:
        with closing(_connect()) as c:
            c.execute("INSERT INTO voiceprint_trials (id, created_at, task, register, voice_is,"
                      " voice_score, plain_score, samples, voice_sim, plain_sim)"
                      " VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (trial_id, time.time(), task_index, slug, voice_is, vs, ps, n, vsim, psim))
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__, "message": "nothing was kept"}
    a, b = (voice, plain) if voice_is == "a" else (plain, voice)
    return {"ok": True, "trial": trial_id, "task": task, "type": slug, "a": a, "b": b}


def pick_trial(trial_id: str, pick: str) -> dict:
    """Record which draft he picked ("a", "b" or "neither") and reveal which
    was the voice one. A trial can be picked once."""
    pick = str(pick or "").lower()
    if pick not in ("a", "b", "neither"):
        return {"ok": False, "error": "bad_pick", "message": "Pick a, b or neither."}
    try:
        with closing(_connect()) as c:
            row = c.execute("SELECT * FROM voiceprint_trials WHERE id = ?",
                            (str(trial_id or ""),)).fetchone()
            if row is None:
                return {"ok": False, "error": "unknown", "message": "That test is not there any more."}
            if row["picked"]:
                return {"ok": False, "error": "already", "message": "You already picked for that one."}
            c.execute("UPDATE voiceprint_trials SET picked = ? WHERE id = ?", (pick, row["id"]))
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__, "message": "nothing was kept"}
    won = None if pick == "neither" else (pick == row["voice_is"])
    _audit("voiceprint.trial", {"voice_picked": won})
    return {"ok": True, "voice_is": row["voice_is"], "picked_voice": won,
            "voice_score": row["voice_score"], "plain_score": row["plain_score"],
            "voice_similarity": row["voice_sim"], "plain_similarity": row["plain_sim"]}


def _batch(rows: list) -> dict:
    n = len(rows)
    return {"rounds": n, "voice_picked": sum(1 for r in rows if r["picked"] == r["voice_is"])}


def trial_summary(slug: str = "") -> dict:
    """The before-and-after, from his own picks: the first five rounds against
    the latest five, his edits getting smaller, and Atlas's own scores. Empty
    numbers, not zeros, when there is nothing to compare yet."""
    try:
        with closing(_connect()) as c:
            q = "SELECT * FROM voiceprint_trials WHERE picked != ''"
            args: tuple = ()
            if slug:
                q += " AND register = ?"
                args = (slug,)
            rows = [dict(r) for r in c.execute(q + " ORDER BY created_at", args).fetchall()]
            eq = ("SELECT change_pct FROM voiceprint_samples WHERE kind = 'edit'"
                  " AND change_pct IS NOT NULL")
            eargs: tuple = ()
            if slug:
                eq += " AND register = ?"
                eargs = (slug,)
            edits = [r["change_pct"] for r in c.execute(eq + " ORDER BY created_at", eargs).fetchall()]
    except Exception:
        rows, edits = [], []
    out: dict = {"rounds": len(rows), "voice_picked": _batch(rows)["voice_picked"]}
    if len(rows) >= 4:
        half = min(5, len(rows) // 2)
        out["first"], out["latest"] = _batch(rows[:half]), _batch(rows[-half:])
    vs = [r["voice_score"] for r in rows if r["voice_score"] is not None]
    ps = [r["plain_score"] for r in rows if r["plain_score"] is not None]
    out["avg_voice_score"] = round(sum(vs) / len(vs), 3) if vs else None
    out["avg_plain_score"] = round(sum(ps) / len(ps), 3) if ps else None
    vsm = [r["voice_sim"] for r in rows if r.get("voice_sim") is not None]
    psm = [r["plain_sim"] for r in rows if r.get("plain_sim") is not None]
    out["avg_voice_similarity"] = round(sum(vsm) / len(vsm), 3) if vsm else None
    out["avg_plain_similarity"] = round(sum(psm) / len(psm), 3) if psm else None
    out["edits"] = {"count": len(edits)}
    if len(edits) >= 4:
        half = min(5, len(edits) // 2)
        out["edits"]["first_avg_change_pct"] = round(sum(edits[:half]) / half, 1)
        out["edits"]["latest_avg_change_pct"] = round(sum(edits[-half:]) / half, 1)
    out["line"] = _summary_line(out)
    return out


def _summary_line(s: dict) -> str:
    if not s.get("rounds"):
        return "No side-by-side tests yet."
    first, latest = s.get("first"), s.get("latest")
    if first and latest:
        return (f"Early on you picked Atlas's voice draft {first['voice_picked']} of "
                f"{first['rounds']} times. Lately it is {latest['voice_picked']} of {latest['rounds']}.")
    return f"You picked Atlas's voice draft {s['voice_picked']} of {s['rounds']} times so far."


def score_text(text: str, slug: str = "") -> dict:
    """How closely a piece of writing reads like the owner, against the kind
    of writing named (or the whole voiceprint). Pure; stores nothing."""
    text = str(text or "")
    if not text.strip():
        return {"ok": False, "error": "empty", "message": WORDS["empty"]}
    if len(text) > MAX_TEXT:
        return {"ok": False, "error": "too_long", "message": WORDS["too_long"]}
    out = score_style_compliance(text, _profile_for(slug))
    out["ok"] = True
    out["style_similarity"] = style_similarity(text, slug)
    out["style_model"] = style_model_status()["why"] or "in use"
    return out


# --------------------------------------------------------------------------
#   How far along each kind of writing is
# --------------------------------------------------------------------------
#
# There is no clock in this: a kind moves only when a sample is added. "Settled"
# is measured, not a fixed count - the numbers with the newest few samples and
# without them are compared.


def _steady(texts_newest_first: list) -> bool:
    """True when the newest MIN_PER_TYPE samples barely moved any measure."""
    if len(texts_newest_first) < 2 * MIN_PER_TYPE:
        return False
    with_them = compute_voiceprint(texts_newest_first)
    without = compute_voiceprint(texts_newest_first[MIN_PER_TYPE:])
    return all(abs(with_them[key] - without[key]) <= tol / 2
               for key, tol in _TOLERANCE.items())


def progress() -> dict:
    """One line and one bar per kind of writing, and what to add next."""
    rows = samples(limit=MAX_LIMIT)
    kinds = []
    for t in all_types():
        mine = [r["text"] for r in rows if (r.get("register") or "general") == t["slug"]]
        n = len(mine)
        if n == 0:
            level, line, fill = "none", "No samples yet.", 0.0
        elif n < MIN_PER_TYPE:
            need = MIN_PER_TYPE - n
            level, fill = "start", n / (2 * MIN_PER_TYPE)
            line = f"{need} more and it gets its own style."
        elif _steady(mine):
            level, fill = "steady", 1.0
            line = "Settled. More samples will change little."
        else:
            level = "growing"
            fill = min(0.9, n / (2 * MIN_PER_TYPE))
            line = "Has its own style. It is still changing as you add more."
        kinds.append({"slug": t["slug"], "label": t["label"], "samples": n,
                      "level": level, "line": line, "fill": round(fill, 2)})
    named = [k for k in kinds if k["slug"] != "general"]
    started = [k for k in named if k["level"] == "start"]
    empty = [k for k in named if k["level"] == "none"]
    if started:
        pick = max(started, key=lambda k: k["samples"])
        nxt = (f"Next: {MIN_PER_TYPE - pick['samples']} more of "
               f"{pick['label'].lower()}.")
    elif empty:
        nxt = f"Next: {MIN_PER_TYPE} of {empty[0]['label'].lower()}, if you write those."
    elif any(k["level"] == "growing" for k in named):
        slow = min((k for k in named if k["level"] == "growing"), key=lambda k: k["samples"])
        nxt = f"Next: a few more of {slow['label'].lower()}."
    else:
        nxt = "Every kind is settled. There is nothing more you need to add."
    return {"kinds": kinds, "next": nxt}


# --------------------------------------------------------------------------
#   Bringing in writing from files and old chats
# --------------------------------------------------------------------------
#
# The owner picks files on this PC. What Atlas finds in them is held in memory,
# shown one piece at a time EXACTLY as it would be kept (keys scrubbed, names
# and numbers out), and nothing is written until he says Keep for that piece.
# There is no keep-all. Only his own words are offered: mail from the address
# he types, with quoted and forwarded text and the signature cut; from a chat
# export, only his own messages, without code or pasted-looking blocks.

IMPORT_PATH = "/api/voiceprint/import"
IMPORT_SCAN_PATH = "/api/voiceprint/import/scan"
IMPORT_KEEP_PATH = "/api/voiceprint/import/keep"
IMPORT_SKIP_PATH = "/api/voiceprint/import/skip"
IMPORT_STOP_PATH = "/api/voiceprint/import/stop"
IMPORT_POST_PATHS = (IMPORT_SCAN_PATH, IMPORT_KEEP_PATH, IMPORT_SKIP_PATH, IMPORT_STOP_PATH)

TEXT_SUFFIXES = (".txt", ".md", ".docx")
MAIL_SUFFIXES = (".eml", ".mbox")
CHAT_SUFFIXES = (".zip", ".json")
#: A single document (not a mailbox or an export) bigger than this is skipped.
MAX_DOCUMENT_BYTES = 20 * 1024 * 1024
MAX_FILES = 200
#: Paragraphs of a document are joined up to about this many characters, so a
#: sample is a passage rather than a whole report.
CHUNK_TEXT = MAX_TEXT // 4

_IMPORT_LOCK = threading.Lock()
_IMPORT: dict = {}


def _fresh_import() -> dict:
    return {"state": "idle", "queue": [], "total": 0, "kept": 0, "skipped": 0,
            "notes": [], "scan": 0}


_IMPORT.update(_fresh_import())


def _min_words() -> int:
    return int(_cfg("min_words", 6) or 6)


def _chunks(text: str) -> list:
    """A long text as passages: paragraphs joined up to CHUNK_TEXT, and a very
    long paragraph cut at sentence ends."""
    parts = []
    for para in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        para = para.strip()
        if not para:
            continue
        if len(para) <= CHUNK_TEXT:
            parts.append(para)
            continue
        current = ""
        for sentence in _sentences(para):
            if current and len(current) + len(sentence) + 1 > CHUNK_TEXT:
                parts.append(current)
                current = ""
            current = f"{current} {sentence}".strip()
        if current:
            parts.append(current[:MAX_TEXT])
    out, current = [], ""
    for part in parts:
        if current and len(current) + len(part) + 2 > CHUNK_TEXT:
            out.append(current)
            current = ""
        current = f"{current}\n\n{part}".strip()
    if current:
        out.append(current)
    return out


def _docx_text(path: Path) -> str:
    """The paragraphs of a Word file. Standard library: a .docx is a zip."""
    import zipfile
    from xml.etree import ElementTree
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(path) as z:
        info = z.getinfo("word/document.xml")
        if info.file_size > MAX_DOCUMENT_BYTES:
            raise ValueError("too big")
        root = ElementTree.fromstring(z.read(info))
    lines = []
    for para in root.iter(f"{ns}p"):
        lines.append("".join(
            (node.text or "") if node.tag == f"{ns}t" else "\t" if node.tag == f"{ns}tab" else "\n"
            for node in para.iter() if node.tag in (f"{ns}t", f"{ns}tab", f"{ns}br")))
    return "\n\n".join(lines)


#: Where someone else's words begin in a mail. Everything from here down goes.
_QUOTE_STARTS = re.compile(
    r"^(?:On\b[^\n]{0,200}(?:\n[^\n]{0,200})?\bwrote:\s*$"
    r"|-{2,}\s*(?:Original Message|Forwarded message)\s*-{2,}.*$"
    r"|Begin forwarded message:.*$"
    r"|_{10,}\s*$"
    r"|From:[ \t].+\n(?:(?:Sent|To|Date):.*$)"
    r"|--[ \t]*$"
    r"|Sent from my .{0,40}$"
    r"|Get Outlook for .{0,40}$)",
    re.M | re.I)


def own_mail_text(body: str) -> str:
    """Only the words the sender typed: quoted lines, the earlier messages
    below, forwards and the signature block are cut."""
    body = str(body or "").replace("\r\n", "\n")
    found = _QUOTE_STARTS.search(body)
    if found:
        body = body[:found.start()]
    return "\n".join(line for line in body.split("\n")
                     if not line.lstrip().startswith(">")).strip()


def _html_to_text(html: str) -> str:
    """The text of an HTML mail, without quoted blocks."""
    from html.parser import HTMLParser

    class _Text(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.out, self.stack, self.hidden = [], [], 0

        def handle_starttag(self, tag, attrs):
            if tag == "br":
                self.out.append("\n")
                return
            if tag in ("img", "hr", "meta", "link", "input"):
                return
            marks = " ".join(str(v or "") for k, v in attrs if k in ("class", "id"))
            hide = (tag in ("blockquote", "style", "script", "head")
                    or re.search(r"gmail_quote|gmail_signature|divRplyFwdMsg|appendonsend"
                                 r"|yahoo_quoted", marks))
            self.stack.append((tag, bool(hide)))
            self.hidden += bool(hide)

        def handle_endtag(self, tag):
            if tag in ("p", "div", "li", "tr"):
                self.out.append("\n")
            for i in range(len(self.stack) - 1, -1, -1):
                if self.stack[i][0] == tag:
                    for _name, hide in self.stack[i:]:
                        self.hidden -= hide
                    del self.stack[i:]
                    break

        def handle_data(self, data):
            if not self.hidden:
                self.out.append(data)

    parser = _Text()
    parser.feed(html)
    return "".join(parser.out)


def _mail_body(message) -> str:
    part = None
    try:
        part = message.get_body(preferencelist=("plain", "html"))
    except Exception:
        part = None
    if part is None:
        return ""
    try:
        text = part.get_content()
    except Exception:
        return ""
    return _html_to_text(text) if part.get_content_subtype() == "html" else str(text)


def _is_own_mail(message, addresses: set) -> bool:
    from email.utils import getaddresses
    try:
        senders = getaddresses([str(h) for h in message.get_all("from", [])])
        auto = str(message.get("auto-submitted", "no")).strip().lower()
    except Exception:
        return False
    return auto in ("", "no") and any(a.strip().lower() in addresses for _n, a in senders)


def _mail_messages(path: Path):
    """Every message of one .eml or .mbox file."""
    import email
    import mailbox
    from email import policy
    if path.suffix.lower() == ".eml":
        with open(path, "rb") as fh:
            yield email.message_from_binary_file(fh, policy=policy.default)
        return
    box = mailbox.mbox(str(path), create=False,
                       factory=lambda fh: email.message_from_binary_file(
                           fh, policy=policy.default))
    try:
        for key in reversed(box.keys()):      # newest first
            yield box[key]
    finally:
        box.close()


def _file_pieces(paths: list, addresses: set, notes: dict):
    """(text, kind of writing, where from) for every picked document or mail."""
    for path in paths:
        suffix = path.suffix.lower()
        try:
            if suffix in MAIL_SUFFIXES:
                if not addresses:
                    notes["mail_needs_address"] += 1
                    continue
                for message in _mail_messages(path):
                    if not _is_own_mail(message, addresses):
                        notes["not_yours"] += 1
                        continue
                    for piece in _chunks(own_mail_text(_mail_body(message))):
                        yield piece, "work_email", "email"
                continue
            if path.stat().st_size > MAX_DOCUMENT_BYTES:
                notes["unreadable"] += 1
                continue
            text = (_docx_text(path) if suffix == ".docx"
                    else path.read_text(encoding="utf-8-sig", errors="replace"))
            for piece in _chunks(text):
                yield piece, "general", path.name
        except Exception:
            notes["unreadable"] += 1


_FENCE = re.compile(r"```.*?(?:```|\Z)", re.S)


def _chat_messages(path: Path, notes: dict) -> list:
    """The owner's own typed messages from one chat export, newest export order
    kept: no replies, no code, nothing that looks pasted in."""
    import import_history as H
    kind = H.detect_kind(path)
    if not kind:
        notes["not_export"] += 1
        return []
    parsers = {"claude": H.claude_conversations, "gemini": H.gemini_conversations,
               "chatgpt": H.chatgpt_conversations, "deepseek": H.deepseek_conversations}
    label = {"claude": "Claude", "chatgpt": "ChatGPT", "gemini": "Gemini",
             "deepseek": "DeepSeek"}[kind]
    said, H._say = H._say, (lambda _line: None)
    try:
        texts = []
        for _conv, turns in parsers[kind](path):
            for turn in H.owner_words(turns):
                text = _FENCE.sub(" ", turn["content"]).strip()
                text = "\n".join(line for line in text.split("\n")
                                 if not line.lstrip().startswith(">")).strip()
                if text:
                    texts.append(text)
    finally:
        H._say = said
    if not texts:
        return []
    # A message far longer than what he usually types was probably pasted in.
    limit = max(CHUNK_TEXT, 6 * statistics.median_low([len(t) for t in texts]))
    typed = [t for t in texts if len(t) <= limit]
    notes["pasted"] += len(texts) - len(typed)
    return [(t, "general", label) for t in typed]


def _candidates(source: str, paths: list, addresses: set, scrub) -> tuple:
    """(queue, notes): what could be kept, each exactly as it would be kept."""
    notes = {"not_yours": 0, "mail_needs_address": 0, "unreadable": 0, "not_export": 0,
             "secret": 0, "short": 0, "already": 0, "pasted": 0}
    seen = set()
    try:
        with closing(_connect()) as c:
            seen = {r["text"] for r in c.execute("SELECT text FROM voiceprint_samples")}
    except Exception:
        pass
    if source == "chats":
        found = []
        for path in paths:
            try:
                found += _chat_messages(path, notes)
            except Exception:
                notes["unreadable"] += 1
        # Questions to an assistant are not how he writes to people, so his
        # other messages are offered first.
        found.sort(key=lambda item: item[0].rstrip().endswith("?"))
    else:
        found = _file_pieces(paths, addresses, notes)
    queue = []
    for text, register, where in found:
        if _secret_in(text):
            notes["secret"] += 1
            continue
        clean = prepared(text, scrub)[:MAX_TEXT]
        if len(clean.split()) < _min_words():
            notes["short"] += 1
            continue
        if clean in seen:
            notes["already"] += 1
            continue
        seen.add(clean)
        queue.append({"id": f"c{len(queue)}", "text": clean, "register": register,
                      "from": where})
        if len(queue) >= MAX_SAMPLES:
            break
    return queue, notes


def _note_lines(notes: dict) -> list:
    words = {
        "mail_needs_address": "{n} mail file(s) skipped: type your email address, so only "
                              "mail you sent is used.",
        "not_yours": "{n} mail(s) from other people, or automatic ones, left out.",
        "unreadable": "{n} file(s) could not be read.",
        "not_export": "{n} file(s) were not a chat export Atlas can read.",
        "secret": "{n} piece(s) left out: they hold a password, key or code.",
        "pasted": "{n} very long message(s) left out as probably pasted in.",
        "short": "{n} too short to learn from.",
        "already": "{n} you have already kept.",
    }
    return [line.format(n=notes[key]) for key, line in words.items() if notes.get(key)]


def import_view() -> dict:
    """Where an import is: the one piece waiting for Keep or Skip."""
    with _IMPORT_LOCK:
        st = dict(_IMPORT)
        queue = list(st["queue"])
    item = queue[0] if st["state"] == "review" and queue else None
    if st["state"] == "reading":
        words = "Reading your files on this PC..."
    elif item:
        words = (f"{len(queue)} to look at. {st['kept']} kept so far. This is exactly what "
                 f"would be saved.")
    elif st["state"] == "done":
        words = (f"Finished: {st['kept']} kept, {st['skipped']} skipped." if st["total"]
                 else "Nothing to keep was found.")
    else:
        words = ("Bring in your own writing from files or old chats. You see each piece "
                 "before it is kept, and only what you keep is saved, on this PC.")
    return {"ok": True, "state": st["state"], "item": item, "left": len(queue),
            "kept": st["kept"], "skipped": st["skipped"], "notes": st["notes"],
            "words": words, "types": all_types()}


def _run_scan(scan: int, source: str, paths: list, addresses: set, scrub) -> None:
    queue, lines = [], []
    try:
        queue, notes = _candidates(source, paths, addresses, scrub)
        lines = _note_lines(notes)
    except Exception as exc:                                    # noqa: BLE001
        lines = [f"The files could not be read ({type(exc).__name__})."]
    with _IMPORT_LOCK:
        if _IMPORT["scan"] != scan or _IMPORT["state"] != "reading":
            return                       # stopped, or a newer scan took over
        _IMPORT.update(queue=queue, total=len(queue), notes=lines,
                       state="review" if queue else "done")
    _audit("voiceprint.import_read", {"source": source, "found": len(queue)})


def _spawn(job) -> None:
    threading.Thread(target=job, name="jarvis-voice-import", daemon=True).start()


def import_scan(body: dict, spawn=None) -> tuple:
    source = str(body.get("source") or "")
    if source not in ("files", "chats"):
        return 400, {"ok": False, "error": "bad_source", "message": "Pick files or chats."}
    raw = body.get("paths")
    if not isinstance(raw, list) or not raw or len(raw) > MAX_FILES:
        return 400, {"ok": False, "error": "no_files",
                     "message": f"Pick between 1 and {MAX_FILES} files."}
    allowed = CHAT_SUFFIXES if source == "chats" else TEXT_SUFFIXES + MAIL_SUFFIXES
    paths = []
    for entry in raw:
        path = Path(str(entry or "").strip())
        if not path.is_absolute() or path.suffix.lower() not in allowed or not path.is_file():
            return 400, {"ok": False, "error": "bad_file",
                         "message": f"Each file must be one of: {', '.join(allowed)}."}
        paths.append(path)
    scrub = _scrubber()
    if scrub is None:
        return 503, {"ok": False, "error": "no_scrubber", "message": WORDS["no_scrubber"]}
    addresses = {a.lower() for a in re.findall(r"[^\s,;<>]+@[^\s,;<>]+",
                                               str(body.get("address") or ""))}
    with _IMPORT_LOCK:
        if _IMPORT["state"] == "reading":
            return 409, {"ok": False, "error": "busy",
                         "message": "Atlas is still reading the last files."}
        scan = _IMPORT["scan"] + 1
        _IMPORT.update(_fresh_import())
        _IMPORT.update(state="reading", scan=scan)
    (spawn or _spawn)(lambda: _run_scan(scan, source, paths, addresses, scrub))
    return 202, import_view()


def _take(item_id: str) -> Optional[dict]:
    """The piece on screen, removed from the queue; None when it is not that one."""
    with _IMPORT_LOCK:
        queue = _IMPORT["queue"]
        if _IMPORT["state"] != "review" or not queue or queue[0]["id"] != item_id:
            return None
        item = queue.pop(0)
        if not queue:
            _IMPORT["state"] = "done"
        return item


def import_keep(body: dict) -> tuple:
    """Keep the ONE piece on screen. One call, one sample."""
    item_id = str(body.get("id") or "")
    register = str(body.get("register") or "")
    if register and not valid_register(register):
        return 400, {"ok": False, "error": "unknown_type",
                     "message": "That kind of writing is not on the list."}
    item = _take(item_id)
    if item is None:
        return 409, {"ok": False, "error": "gone", "message": "That one is not waiting any more."}
    register = register or item["register"]
    if not add(KIND_SAMPLE, item["text"], register=register):
        with _IMPORT_LOCK:
            _IMPORT["queue"].insert(0, item)
            _IMPORT["state"] = "review"
        return 503, {"ok": False, "error": "not_written", "message": "It could not be kept."}
    with _IMPORT_LOCK:
        _IMPORT["kept"] += 1
    return 200, import_view()


def import_skip(body: dict) -> tuple:
    if _take(str(body.get("id") or "")) is None:
        return 409, {"ok": False, "error": "gone", "message": "That one is not waiting any more."}
    with _IMPORT_LOCK:
        _IMPORT["skipped"] += 1
    return 200, import_view()


def import_stop() -> tuple:
    """Drop everything that has not been kept."""
    with _IMPORT_LOCK:
        scan = _IMPORT["scan"] + 1
        _IMPORT.update(_fresh_import())
        _IMPORT["scan"] = scan
    return 200, import_view()


# --------------------------------------------------------------------------
#   Routes
# --------------------------------------------------------------------------


def _status() -> dict:
    """What the engine is doing, in words a client can print."""
    n = count()
    return {
        "available": True,
        "enabled": bool(_cfg("enabled", True)),
        "samples": n,
        "scrubber": _scrubber() is not None,
        "store": str(db_path()),
        "note": ("Retrieved at generation time through the memory store, so it "
                 "taints the turn local. No weights are changed and nothing is "
                 "learned in the background."),
        "calibration_prompts": list(CALIBRATION_PROMPTS),
        "types": all_types(),
        "style_model": style_model_status(),
    }


def handle_get(route: str, query: str = "") -> tuple:
    """GET /api/voiceprint -> (200, {...}). A read; nothing is written."""
    if route == LIST_PATH:
        rows = samples()
        prof = profile()
        every = [r["text"] for r in samples(limit=MAX_LIMIT)]
        out = {"ok": True, "samples": rows, "count": len(rows),
               "voiceprint": prof, "status": _status(),
               "habits": habits(every), "lines": describe(prof, habits(every)),
               "types": all_types(), "profiles": profiles(),
               "summary": trial_summary(), "progress": progress(), "lock": lock_words()}
        if not prof:
            out["message"] = WORDS["no_voiceprint"]
        return 200, out
    if route == IMPORT_PATH:
        return 200, import_view()
    if route == TRAINING_PATH:
        from urllib.parse import parse_qs
        slug = (parse_qs(query or "").get("type") or [""])[0]
        out = training_plan(slug)
        out["ok"] = True
        out["summary"] = trial_summary(out["type"])
        return 200, out
    return 404, {"ok": False, "error": "not_found"}


def handle_post(route: str, body: Optional[dict]) -> tuple:
    """The three mutating routes -> (status, {...}).

    A body that is not an object is refused rather than guessed at, and a
    denied forget changes nothing.
    """
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "bad_body",
                     "message": "the request body must be a JSON object"}
    if route == SAMPLE_PATH:
        text = str(body.get("text") or "")
        if not text.strip():
            return 400, {"ok": False, "error": "empty", "message": WORDS["empty"]}
        if len(text) > MAX_TEXT:
            return 400, {"ok": False, "error": "too_long", "message": WORDS["too_long"]}
        if _secret_in(text):
            return 400, {"ok": False, "error": "secret", "message": WORDS["secret"]}
        if _scrubber() is None:
            return 503, {"ok": False, "error": "no_scrubber", "message": WORDS["no_scrubber"]}
        reg = str(body.get("register") or "")
        if reg and not valid_register(reg):
            return 400, {"ok": False, "error": "unknown_type",
                         "message": "That kind of writing is not on the list."}
        sample_id = add(KIND_SAMPLE, text, prompt=str(body.get("prompt") or ""), register=reg)
        if not sample_id:
            return 503, {"ok": False, "error": "not_written",
                         "message": f"It could not be saved. {lock_words()}"}
        return 200, {"ok": True, "id": sample_id, "count": count()}
    if route == EDIT_PATH:
        before, after = str(body.get("before") or ""), str(body.get("after") or "")
        if not after.strip() or before.strip() == after.strip():
            return 200, {"ok": True, "id": "", "learned": False,
                         "message": "nothing changed, so there was nothing to learn"}
        if _secret_in(after):
            return 400, {"ok": False, "error": "secret", "message": WORDS["secret"]}
        if _scrubber() is None:
            return 503, {"ok": False, "error": "no_scrubber", "message": WORDS["no_scrubber"]}
        reg = str(body.get("register") or "")
        sample_id = add_owner_edit(before, after, prompt=str(body.get("prompt") or ""),
                                   register=reg if valid_register(reg) else "")
        return 200, {"ok": True, "id": sample_id, "learned": bool(sample_id)}
    if route == IMPORT_SCAN_PATH:
        return import_scan(body)
    if route == IMPORT_KEEP_PATH:
        return import_keep(body)
    if route == IMPORT_SKIP_PATH:
        return import_skip(body)
    if route == IMPORT_STOP_PATH:
        return import_stop()
    if route == ENABLED_PATH:
        # The ruling's field name is "enabled"; "on" stays as an alias so a
        # client written against the earlier draft keeps working.
        value = body["enabled"] if "enabled" in body else body.get("on")
        return 200, set_enabled(value)
    if route == FORGET_ALL_PATH:
        return 200, forget_all(body.get("confirm") is True)
    if route == FORGET_PATH:
        return 200, forget(str(body.get("id") or ""), bool(body.get("confirm")))
    if route == TYPES_PATH:
        out = add_type(body.get("label"))
        return (200 if out.get("ok") else 400), out
    if route == TYPES_REMOVE_PATH:
        return 200, remove_type(str(body.get("slug") or ""), bool(body.get("confirm")))
    if route == DRAFT_PATH:
        try:
            idx = int(body.get("task"))
        except (TypeError, ValueError):
            idx = -1
        out = make_trial(str(body.get("type") or ""), idx)
        return (200 if out.get("ok") else 400), out
    if route == PICK_PATH:
        out = pick_trial(str(body.get("trial") or ""), str(body.get("pick") or ""))
        return (200 if out.get("ok") else 400), out
    if route == SCORE_PATH:
        out = score_text(str(body.get("text") or ""), str(body.get("type") or ""))
        return (200 if out.get("ok") else 400), out
    return 404, {"ok": False, "error": "not_found"}


NOT_THIS_PC = ("Forgetting your own writing samples, or removing a kind of "
               "writing, is for this PC only, so nothing was changed.")
IMPORT_NOT_THIS_PC = ("Bringing in writing from files is for this PC only, where the "
                      "files are, so nothing was read.")


def _peer_local(handler) -> tuple:
    """(peer, local) for one request, best effort; a missing pair fails closed."""
    peer = local = None
    try:
        peer = handler.client_address[0]
    except Exception:
        pass
    try:
        local = handler.connection.getsockname()[0]
    except Exception:
        pass
    return peer, local


def _from_this_pc(peer, local) -> bool:
    """Is this request from this PC? Fails CLOSED.

    2026-10-20 audit, Part I catch 2C: a phone on the same private network
    could add or forget the owner's writing samples with its bearer token.
    `jarvis_owner_check` is the project's one answer; when it is not beside
    this module, loopback (and ONLY loopback) is still accepted, so a suite or
    a checkout without the helper keeps working while a remote peer does not.
    """
    try:
        import jarvis_owner_check
        return bool(jarvis_owner_check.from_this_pc(peer, local))
    except Exception:
        if peer is None:
            return False
        try:
            host = str(peer).strip("[]").lower()
        except Exception:
            return False
        return host in ("127.0.0.1", "::1", "localhost")


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET` and `do_POST` so the four routes above are
    answered here, after the server's own origin and token checks.

    Every other request goes straight to the original, untouched - the same
    shape `jarvis_receipts.install()` uses (its :858-915), and the reason this
    feature needs no patch: `plugins/ready/voiceprint/plugin.json` names this
    module and `jarvis_plugins.py` makes the call the patch would have made.
    """
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_voiceprint", False):
        return "  voiceprint Write Like Me (already on)"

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

    def do_GET(self):
        from urllib.parse import urlsplit
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        route = parts.path.rstrip("/")
        if route not in PATHS:
            return get0(self)
        if not _allowed(self):
            return None
        # What an import is showing is the owner's own mail and files.
        if route == IMPORT_PATH and not _from_this_pc(*_peer_local(self)):
            return self._send(403, {"ok": False, "error": "not_this_pc",
                                    "message": IMPORT_NOT_THIS_PC})
        try:
            code, out = handle_get(route, parts.query)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        from urllib.parse import urlsplit
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route not in PC_ONLY_PATHS + IMPORT_POST_PATHS + OPEN_POST_PATHS:
            return post0(self)
        if not _allowed(self):
            return None
        # 2026-10-20 audit, Part I catch 2C: adding, learning an edit or
        # forgetting the owner's OWN WRITING SAMPLES is for this PC only, so
        # another device is refused BEFORE the body is read. Reads (GET) stay a
        # token-guarded read, as before.
        #
        # The local ON/OFF switch is EXEMPT on the owner's decision of
        # 2026-10-20: it carries none of the owner's words, it is an ordinary
        # client setting like "How Jarvis talks" (which the paired phone may
        # also change), and the phone plate's switch has to keep working -
        # turning it off is instant, and neither direction raises a card.
        if route in PC_ONLY_PATHS + IMPORT_POST_PATHS:
            peer, local = _peer_local(self)
            if not _from_this_pc(peer, local):
                return self._send(403, {
                    "ok": False, "error": "not_this_pc",
                    "message": (IMPORT_NOT_THIS_PC if route in IMPORT_POST_PATHS
                                else NOT_THIS_PC)})
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:
            body = None
        try:
            code, out = handle_post(route, body)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_voiceprint = True
    do_POST._jarvis_voiceprint = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "  voiceprint Write Like Me: on"


def status() -> dict:
    """What the engine is doing. The shape the apps read."""
    return {"available": True, "enabled": bool(_cfg("enabled", True)), "samples": count(),
            "scrubber": _scrubber() is not None,
            "exemplars": int(_cfg("exemplars", 3) or 3),
            "note": ("Retrieved at generation time through the memory store, so "
                     "it taints the turn local. No weights are changed and "
                     "nothing is learned in the background.")}


# --------------------------------------------------------------------------
#   For the suites
# --------------------------------------------------------------------------


def _reset_for_tests() -> None:
    """Forget nothing on disk: only the module-level caches a RESTART would
    clear. There are none today, and this exists so a suite can call it
    unconditionally, the way the other modules' suites do."""
    return None
