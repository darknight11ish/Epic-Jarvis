"""jarvis_atlas_facts.py - hand the model the facts about Atlas that a question
is about, so it can answer instead of saying it does not know.

THE GAP (the owner's field test, 2026-12-22). "What is new since last week",
"is anything out of date on my computer", "can you record a meeting" reached
the model with nothing about Atlas in front of it, and it answered "I don't
have access to a log" or "I can't check". Adding one fixed phrase per feature
cannot keep up. So this looks the question up, in code, with no model, in:

  * the feature list (jarvis_feature_catalogue.py, through
    jarvis_feature_guide.py, with each switch's live on/off state);
  * the record of changes (jarvis_recent_changes.ENTRIES, which every pull
    request's changelog line feeds) - so a new feature is known as soon as it
    is written down, with no new phrase;
  * a few live readings (model disk use, the preset in use, the last update
    check).

The result is one short system line added to the turn, typed chat and Atlas
Live alike (jarvis_agent.py, local lane only).

READS ONLY: no card, no network, no file written, nothing about the owner's
own content. A question that is not about Atlas gets nothing, so an ordinary
chat carries no extra words. Every failure means "add nothing".
"""
from __future__ import annotations

import datetime
import math
import re

#: The most entries and characters one note carries.
MAX_ENTRIES = 5
MAX_CHARS = 3200

HEAD = ("Facts about yourself (Atlas), looked up on this PC just now. They are "
        "checked facts and count as a feature_guide result: answer the question "
        "from them in plain words, without saying you cannot check or do not "
        "have access. Use only what fits the question and never add a feature "
        "or a setting that is not written here; if none of it fits, say you are "
        "not aware of that feature. To change a setting the owner can just ask, "
        "for example \"turn on <name>\".")

_STOP = frozenset("""a about after again all am an and any anything are as at be
been before being but by can could did do does doing done for from get got had
has have having he her here hers him his how i if in into is it its just let
like made make me more most my new no nor not now of off on once one only or
other our out over own please same she should so some such than that the their
them then there these they this those through to too under until up use using
very was we were what when where which while who whom why will with would you
your yours atlas jarvis feature features tell show know want thing things
explain tap press click fix help find see open say ask good best way""".split())

#: Words a person uses for what the record calls something else.
_SAME = {
    "talk": ("live", "voice", "speak"), "talking": ("live", "voice"),
    "record": ("recording", "transcribe"), "delete": ("remove",),
    "remove": ("delete",), "ai": ("model",), "todo": ("tasks",),
    "picture": ("photo", "image"), "photo": ("picture",),
    "earbud": ("headset",), "website": ("web",), "space": ("disk",),
    "storage": ("disk",), "virus": ("defender", "scan"),
    "animation": ("motion",), "glassy": ("glass",), "look": ("appearance",),
    "space-taking": ("disk",), "outdated": ("update",), "finish": ("end",),
    "clawhub": ("skill",), "moved": ("live", "corrects"), "sure": ("shaky",),
    "disturb": ("quiet",), "name": ("identity",), "connection": ("link",),
    "finished": ("beta",), "correction": ("corrects",),
}

_NEW = re.compile(
    r"\b(what('s| is| has|s)?( been)? (new|changed|added|different)\b"
    r"|any (new|recent)|new(est)? features?|(learn|learned|learnt)\b.*\b(recently|lately)"
    r"|what (was|got) (added|changed)|recent(ly)? (changes|added|updates)"
    r"|changed (recently|lately)|what have you (added|changed|learned))")
#: A question about Atlas itself, not about the world.
_ABOUT = re.compile(
    r"\b(you|your|yourself|atlas|jarvis|preset|presets|model|models|setting|"
    r"settings|widget|widgets|live|chat|chats|app|feature|features|update|"
    r"updates|screen|switch|card|cards|phone|pc|computer)\b"
    r"|\b(can|could|how do) (i|we)\b|\bis there\b")


#: Words that make a sentence a question. One that never mentions Atlas gets facts
#: only if it asks something: a long "write a function ..." request matched two
#: feature rows by chance, and reading their switches held the answer for over a
#: minute (field test 2026-12-23).
_ASKS = re.compile(r"\?\s*$|^(?:so |and |ok |hey )?(?:what|how|why|where|when|which|who|is|are|"
                   r"am|does|do|did|has|have|will|would|should|could|can)\b")


def _norm(text) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).split())


def _stem(word: str) -> str:
    for end in ("ing", "ed", "es", "s"):
        if word.endswith(end) and len(word) - len(end) >= 3:
            word = word[: -len(end)]
            break
    return word[:-1] if word.endswith("e") and len(word) > 3 else word


def _words(text) -> list:
    return [_stem(w) for w in _norm(text).split() if w not in _STOP and len(w) > 1]


_SAME_STEMMED = {_stem(k): tuple(_stem(x) for x in v) for k, v in _SAME.items()}


def _query(question: str) -> list:
    out = []
    for w in _words(question):
        out.append(w)
        out.extend(_SAME_STEMMED.get(w, ()))
    return list(dict.fromkeys(out))


# --------------------------------------------------------------------------
#   The entries searched
# --------------------------------------------------------------------------

def _changes() -> list:
    try:
        import jarvis_recent_changes as RC
        return [tuple(e) for e in RC.ENTRIES]
    except Exception:                                   # noqa: BLE001
        return []


def _features() -> list:
    try:
        import jarvis_feature_guide as FG
        return FG.features()
    except Exception:                                   # noqa: BLE001
        return []


def _state_words(row: dict) -> str:
    try:
        import jarvis_feature_guide as FG
        rows = FG._switch_state_rows(row)
        return FG._state_clause(rows, row) if rows else ""
    except Exception:                                   # noqa: BLE001
        return ""


def _feature_text(row: dict) -> str:
    parts = [f"Feature \"{row.get('title')}\": {row.get('what', '')}",
             f"Where: {row.get('where', '')}",
             str(row.get("asks") or "")]
    state = _state_words(row)
    if state:
        parts.append(state)
    if row.get("surface") and row.get("surface") != "both":
        parts.append(f"Only in: {row['surface']}.")
    return " ".join(p.strip() for p in parts if p.strip())[:700]


def _change_text(entry: tuple) -> str:
    date, title, detail = entry
    when = f"Added {date}: " if date else "Recent change: "
    return f"{when}{title}. {detail}".strip()[:600]


def _corpus() -> list:
    """(title words, body words, make-text) for every feature and change."""
    out = []
    for row in _features():
        title = _words(f"{row.get('title', '')} {' '.join(row.get('aliases') or [])}")
        body = _words(f"{row.get('what', '')} {row.get('where', '')}")
        out.append((set(title), set(body), lambda r=row: _feature_text(r)))
    for entry in _changes():
        out.append((set(_words(entry[1])), set(_words(entry[2])),
                    lambda e=entry: _change_text(e)))
    return out


def search(question: str, limit: int = MAX_ENTRIES, strict: bool = False) -> list:
    """The best matching entries' texts, best first. [] when nothing matches.

    An entry matches only when it covers at least two of the question's own
    words (one, when the question has one), so "can you explain photosynthesis"
    finds nothing. `strict` (a question that never mentions Atlas) also needs
    two of them in the entry's title."""
    own = list(dict.fromkeys(_words(question)))
    query = _query(question)
    corpus = _corpus()
    if not own or not corpus:
        return []
    total = len(corpus)
    seen = {w: sum(1 for t, b, _m in corpus if w in t or w in b) for w in query}
    weight = {w: math.log(1 + total / (1 + seen[w])) for w in query}
    scored = []
    for i, (title, body, make) in enumerate(corpus):
        hay = title | body
        covered = [w for w in own if w in hay
                   or any(x in hay for x in _SAME_STEMMED.get(w, ()))]
        if len(covered) < min(2, len(own)):
            continue
        if strict and sum(1 for w in own if w in title) < 2:
            continue
        score = (2.5 * sum(weight[w] for w in query if w in title)
                 + sum(weight[w] for w in query if w in body and w not in title))
        if score >= 4.0:
            scored.append((-score * len(covered) / len(own), i, make))
    scored.sort(key=lambda s: (s[0], s[1]))
    return [make() for _s, _i, make in scored[:limit]]


# --------------------------------------------------------------------------
#   What is new, by date
# --------------------------------------------------------------------------

def _days_asked(s: str) -> int:
    if re.search(r"\b(today|yesterday|last day|past day)\b", s):
        return 1
    if re.search(r"\b(few|couple of) days\b", s):
        return 4
    if re.search(r"\b(month|30 days)\b", s):
        return 31
    return 8


def whats_new(question: str, today: datetime.date | None = None,
              limit: int = 12) -> str:
    """The changes of the asked period, newest first, or "" when the question is
    not about what is new or the record has no dated entry."""
    s = str(question or "").lower().replace("’", "'")
    if not _NEW.search(s) or re.search(r"\b(ai|news|world|ollama|walk|test)\b", s):
        return ""
    dated = [e for e in _changes() if e[0]]
    if not dated:
        return ""
    today = today or datetime.date.today()
    since = today - datetime.timedelta(days=_days_asked(s))
    got = [e for e in dated if e[0] >= since.isoformat()]
    if "phone" in s:
        got = [e for e in got if "phone" in (e[1] + e[2]).lower()]
    lead = f"Changes since {since:%d %b}"
    if not got:
        got, lead = dated[:5], "Nothing is recorded in that time. The newest changes"
    listed = "\n".join(f"- {e[1]} ({e[0]})" for e in got[:limit])
    more = len(got) - limit
    tail = f"\n...and {more} more. Ask about any of them." if more > 0 else ""
    return f"{lead}, {len(got)} in all:\n{listed}{tail}"


# --------------------------------------------------------------------------
#   Live readings
# --------------------------------------------------------------------------

def _quick_reading(name: str) -> str:
    try:
        import jarvis_quick as Q
        return str(getattr(Q, name)().reply)
    except Exception:                                   # noqa: BLE001
        return ""


def _update_reading() -> str:
    """What the last update check found. Never starts one."""
    try:
        import jarvis_tool_updates as TU
        report = TU.last_report()
    except Exception:                                   # noqa: BLE001
        return ""
    if not report:
        return ("No update check has been run yet. The owner can say \"check for "
                "tool updates\" (Ollama, its models and Atlas's tools) or \"update "
                "atlas\"; the first asks with a card.")
    old = [f"{i.get('name')} ({g.get('ecosystem')})"
           for g in report.get("groups") or () for i in g.get("items") or ()
           if i.get("outdated")]
    found = ("newer versions are out for: " + ", ".join(old[:8])
             if old else "everything it checked was current")
    when = report.get("checked_at")
    day = (datetime.date.fromtimestamp(float(when)).isoformat() if when else "an unknown date")
    return (f"The last update check ({day}) found that {found}. The owner can say "
            "\"check for tool updates\" for a fresh one, or \"update atlas\".")


#: (what the question must mention, how to read it)
_READINGS = (
    (r"(?=.*\b(disk|space|storage|big|gigabytes?|gb)\b)(?=.*\bmodels?\b)",
     lambda: _quick_reading("_run_model_disk")),
    (r"\b(preset|which model|what model)\b", lambda: _quick_reading("_run_model_current")),
    (r"\b(out ?of ?date|up ?to ?date|outdated|newer version|needs? updating|updates?)\b",
     _update_reading),
)


def note_for(question: str) -> str:
    """The system line for this question, or "" for none."""
    s = " ".join(str(question or "").lower().replace("’", "'").split())
    if not s or len(s) > 400 or "\n" in str(question or "").strip():
        return ""
    try:
        import jarvis_rules as RULES
        rules = RULES.note_for(s)
    except Exception:                                   # noqa: BLE001 - absent: no rules
        rules = ""
    if rules:
        return (HEAD + "\n- " + rules)[:MAX_CHARS]
    new = whats_new(s)
    about = bool(_ABOUT.search(s))
    if not (new or about or _ASKS.search(s)):
        return ""
    parts = []
    for wanted, read in _READINGS if (new or about) else ():
        if re.search(wanted, s):
            said = read()
            if said:
                parts.append("Read just now: " + said)
    if new:
        parts.append(new)
    else:
        parts.extend(search(s, strict=not about))
    if not parts:
        return ""
    body = HEAD
    for part in parts:
        if len(body) + len(part) + 3 > MAX_CHARS:
            continue
        body += "\n- " + part
    return body if body != HEAD else ""
