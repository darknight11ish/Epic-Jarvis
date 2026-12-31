"""jarvis_confidence.py - "how sure is Atlas?", from evidence (2026-12-21).

THE OWNER'S CHOICE. Show how sure Atlas is ONLY when it is unsure or when the
answer matters (health, money, code changes), and whenever the owner asks "how
sure are you?". As a word plus the reason, for example:

    Not sure: from memory, I didn't look it up.

WHY NOT ASK THE MODEL. A small local model is badly calibrated: it sounds equally
certain when it is right and when it is making things up. So the score here is
built from things that can be checked, never from the model's own feeling:

  - looked up (a search or page read worked) vs answered from memory;
  - a tool ran and succeeded / a tool failed / a test passed or failed;
  - the cheap second check (jarvis_verify) - passed, or found a problem;
  - a conflict with a saved fact;
  - how past answers of the same KIND (health / money / code / other) were
    marked right or wrong by the owner (jarvis_feedback).

It shows nothing for an ordinary confident answer.

THE OWNER SHAPES IT. `show` (auto / unsure / matters / asked / never), what
"matters" (topics and extra words), and wording (short / long) are settings.
"You should have been unsure about that" raises the "unsure below" line for
that kind of answer; "You did not need to say that" lowers it. Every such
lesson is listed, can be undone one by one, and lives only in
`confidence.json` on this PC (rule 1: nothing leaves it).

THE PER-ANSWER RECORDS ARE MEMORY ONLY (the owner's log trim, 2026-12-31):
`confidence.json` keeps the owner-chosen settings, "matters", wording, second
opinion and lessons - and `next_id` - and never the automatic list of
per-answer records (time, kind, score, band, reason, "matters", "unsure",
cloud-check cost). The running process keeps them in memory, enough for "how
sure are you?", the last answer's lesson and calibration while Atlas runs. A
restart starts with none, and an old file's `records` list is ignored and
dropped on the next save.

CALIBRATION IS REPORTED HONESTLY: "high-confidence answers were marked right N
of M times", and "too little data" when there are fewer than MIN_MARKED marks.
The link from an answer to the owner's mark is by time (the answer's own
feedback turn is created a moment before it starts), which is approximate; the
report says so. It pairs the answers of THIS process only; after a restart it
honestly starts again at "too little data".

Standard library only. It never approves, runs or changes anything (rule 4); it
only adds words after an answer.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Optional

SHOW_MODES = ("auto", "unsure", "matters", "asked", "never")
WORDINGS = ("short", "long")
TOPICS = ("health", "money", "code", "legal", "home")
DEFAULT_MATTERS = ("health", "money", "code")

BASE_UNSURE_BELOW = 50          # score under this is "unsure"
STEP = 5                        # one lesson moves the line this far
LINE_MIN, LINE_MAX = 20, 80
MAX_LESSONS = 60
MAX_RECORDS = 300                # answers kept in process memory, never on disk
MIN_MARKED = 10                 # fewer marked answers than this: "too little data"
MIN_BAND = 4
LINK_WINDOW = 90.0              # seconds: how close a feedback turn must be

_LOCK = threading.RLock()

#: Automatic per-answer records, in THIS process only (2026-12-31). Never
#: written to confidence.json and never read back from it; a restart begins
#: with none. Kept for "how sure are you?", the last answer's lesson and
#: calibration while Atlas runs. `_LOCK` guards every access.
_RECORDS: list[dict] = []

_TOPIC_WORDS = {
    "health": r"\b(?:health|doctor|medic\w*|pill|dose|dosage|symptom\w*|pain|"
              r"diagnos\w*|illness|sick|allerg\w*|prescription|blood pressure)\b",
    "money": r"\b(?:money|bank|loan|tax(?:es)?|invest\w*|stock|crypto|budget|"
             r"mortgage|debt|price|pay(?:ment|ing)?|\$\d+|salary|insurance)\b",
    "code": r"\b(?:code|function|bug|refactor|commit|pull request|\bpr\b|merge|"
            r"patch|script|compile|test(?:s)?|python|kotlin|rust|javascript)\b",
    "legal": r"\b(?:legal|lawyer|contract|lawsuit|court|visa|immigration|"
             r"landlord|lease)\b",
    "home": r"\b(?:lock|unlock|alarm|thermostat|heating|oven|garage|door)\b",
}
_LOOKUP_TOOLS = ("web_search", "fetch_page", "read_page", "browse", "search")
#: A sum of plain numbers needs no looking up (field test of 2026-12-22:
#: "12x13" was answered and tagged "from memory, I didn't look it up").
_PLAIN_ARITHMETIC = re.compile(
    r"\s*(?:(?:what(?:'s|s| is)|calculate)\s+)?\d[\d,.]*"
    r"(?:\s*(?:[-+*/x\u00d7\u00f7]|times|plus|minus|divided by|multiplied by)\s*\d[\d,.]*)+"
    r"\s*[=?.!]*\s*", re.I)

_NEEDS_FACTS = re.compile(
    r"\b(?:who|when|where|how (?:many|much|old|long|far)|what(?:'s| is| was| are)|"
    r"latest|current|today|price|population|capital|date)\b", re.I)


# The signs of a bad answer (the owner's ask, 2026-12-23): handed back to the
# owner, a search that was needed and not made, or one claimed and not made.
#: The answer asks the owner to do the finding.
_HANDED_BACK = re.compile(
    r"\bI (?:can(?:no|')t|am (?:not able|unable) to|do(?:n't| not) have (?:the ability|access) to)\s+"
    r"(?:\w+ly\s+)?(?:search|browse|access|look (?:it |that |this )?up|open (?:web)?sites?|"
    r"check (?:the )?(?:web|internet|amazon|prices?|websites?))\b"
    r"|\b(?:send|share|give|paste)\s+(?:me\s+)?(?:a|the)\s+(?:product\s+)?(?:link|url)\b"
    r"|\byou (?:can|could|should|may want to|might want to|will need to)\s+(?:go\s+)?"
    r"(?:search (?:for (?:it|them|this|that)\b|amazon|online|the web|google)|search \w+ yourself"
    r"|look (?:it|them) up)", re.I)
#: The answer speaks of a search it made.
_SAYS_SEARCHED = re.compile(
    r"\busing (?:the|those|these) search terms\b|\bI (?:have )?searched\b"
    r"|\bmy search (?:found|returned|shows?|did not)\b"
    r"|\bI (?:could not|couldn't|cannot|can't|did not|didn't) find\b[^.!?\n]{0,60}"
    r"\b(?:online|search|on amazon|on the web)\b", re.I)
_SAYS_CHECKED = re.compile(
    r"\bI(?:'ve| have)?\s+(?:just\s+)?(?:checked|verified|confirmed)\b"
    r"|\b(?:tool|my|a|the)\s+check\s+(?:has\s+)?(?:confirm|show|verif)", re.I)
_LICENCE_SAID = re.compile(
    r"\b(?:MIT|Apache|AGPL|LGPL|GPL|BSD|MPL)(?:[- ]?v?\d(?:\.\d)?|-\d-clause)?[- ]licen[cs]"
    r"|\blicen[cs]ed? (?:is |under )(?:the |an? )?(?:MIT|Apache|AGPL|LGPL|GPL|BSD|MPL)\b", re.I)
_READS_A_PAGE = ("web_search", "read_web", "read_page", "fetch_page", "browse",
                 "github_read_file", "github_scan", "github_search", "product_check",
                 "deep_research")


def _needs_web(question: str) -> bool:
    try:
        import jarvis_search
        return jarvis_search.wants_fresh(question)
    except Exception:                               # noqa: BLE001
        return False


def _web_signals(question: str, answer: str, ran: list, good: list) -> list:
    """The signs of a bad answer that can be read from the words and the tools."""
    said = str(answer or "").replace("\u2019", "'")
    read = any(s.get("ok") is True and any(str(s.get("tool", "")).startswith(t)
                                           for t in _READS_A_PAGE) for s in ran)
    out = []
    if read:
        return out
    needs = _needs_web(question)
    if _HANDED_BACK.search(said):
        out.append((-35, "handed_back", "I handed it back to you instead of doing it"))
    if needs:
        out.append((-30, "no_search", "it needed a web search and I did not make one"))
    if _SAYS_SEARCHED.search(said):
        out.append((-35, "search_claimed", "I described a search I did not make"))
    elif _SAYS_CHECKED.search(said) and not good:
        out.append((-35, "check_claimed", "I said I checked, and nothing I ran worked"))
    if _LICENCE_SAID.search(said):
        out.append((-30, "licence_unread", "I did not read the licence I described"))
    return out


# --------------------------------------------------------------------------
#   Where, and the saved state
# --------------------------------------------------------------------------

def _dir() -> Path:
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    try:
        import jarvis_framework as fw
        return Path(fw.CONFIG_DIR)
    except Exception:                               # noqa: BLE001
        return Path(os.path.expanduser("~")) / ".openjarvis"


def path() -> Path:
    env = os.environ.get("JARVIS_CONFIDENCE_FILE")
    return Path(env) if env else _dir() / "confidence.json"


def _fresh() -> dict:
    return {"show": "auto", "matters": list(DEFAULT_MATTERS), "words": [],
            "wording": "short", "second_opinion": "off", "lessons": [], "next_id": 1}


def _load() -> dict:
    with _LOCK:
        try:
            doc = json.loads(path().read_text(encoding="utf-8"))
            if not isinstance(doc, dict):
                return _fresh()
        except Exception:                           # noqa: BLE001 - missing/odd
            return _fresh()
        out = _fresh()
        if doc.get("show") in SHOW_MODES:
            out["show"] = doc["show"]
        if isinstance(doc.get("matters"), list):
            out["matters"] = [t for t in doc["matters"] if t in TOPICS]
        if isinstance(doc.get("words"), list):
            out["words"] = [str(w)[:40] for w in doc["words"] if str(w).strip()][:20]
        if doc.get("wording") in WORDINGS:
            out["wording"] = doc["wording"]
        if doc.get("second_opinion") in SECOND_OPINION_MODES:
            out["second_opinion"] = doc["second_opinion"]
        # Automatic per-answer records are never state: an old file's `records`
        # list is ignored here, and cleaned away now (best effort) so old
        # automatic history does not linger. `_save` only writes the
        # owner-chosen keys, so nothing the owner chose is lost.
        if isinstance(doc.get("lessons"), list):
            out["lessons"] = [r for r in doc["lessons"] if isinstance(r, dict)]
        try:
            out["next_id"] = max(1, int(doc.get("next_id") or 1))
        except (TypeError, ValueError):
            pass
        if "records" in doc:
            try:
                _save(out)
            except Exception:                       # noqa: BLE001 - read-only/odd file
                pass
        return out


#: The only keys that go to disk: the owner's settings, "matters", wording,
#: second opinion, lessons and next id. The automatic per-answer records live
#: in `_RECORDS` (process memory) and are deliberately not in this list.
_SAVED_KEYS = ("show", "matters", "words", "wording", "second_opinion",
               "lessons", "next_id")


def _save(doc: dict) -> None:
    out = {k: doc[k] for k in _SAVED_KEYS if k in doc}
    out["lessons"] = list(out.get("lessons", []))[-MAX_LESSONS:]
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(out), encoding="utf-8")
    os.replace(tmp, p)


# --------------------------------------------------------------------------
#   Settings (the same words in both apps and in chat)
# --------------------------------------------------------------------------

def settings() -> dict:
    with _LOCK:
        d = _load()
    return {"show": d["show"], "matters": d["matters"], "words": d["words"],
            "wording": d["wording"]}


def set_show(value: str) -> dict:
    return _set("show", str(value or "").strip().lower(), SHOW_MODES)


def set_wording(value: str) -> dict:
    return _set("wording", str(value or "").strip().lower(), WORDINGS)


def _set(key: str, value: str, allowed: tuple) -> dict:
    if value not in allowed:
        return {"ok": False, "say": f"I know these for that: {', '.join(allowed)}."}
    with _LOCK:
        d = _load()
        d[key] = value
        _save(d)
    return {"ok": True, "say": f"Confidence setting saved: {key} is now {value}."}


def set_matters(topics=None, words=None) -> dict:
    """Which kinds of answer count as "matters", plus extra words of the owner's."""
    with _LOCK:
        d = _load()
        if topics is not None:
            d["matters"] = [t for t in TOPICS if t in set(topics)]
        if words is not None:
            d["words"] = [str(w).strip().lower()[:40] for w in words
                          if str(w).strip()][:20]
        _save(d)
        say = ("What matters now: " + (", ".join(d["matters"] + d["words"]) or "nothing") + ".")
    return {"ok": True, "say": say}


# --------------------------------------------------------------------------
#   The evidence
# --------------------------------------------------------------------------

def kind_of(question: str, settings_doc: Optional[dict] = None) -> str:
    """health / money / code / legal / home / other, from the owner's words."""
    q = str(question or "").lower()
    for k in TOPICS:
        if re.search(_TOPIC_WORDS[k], q):
            return k
    for w in (settings_doc or {}).get("words", []):
        if w and w in q:
            return "custom"
    return "other"


def _ran(steps):
    return [s for s in (steps or ()) if isinstance(s, dict) and s.get("ran")]


def evidence(question: str, answer: str, steps=(), facts=(), verdict=None,
             history: Optional[dict] = None) -> list:
    """Checkable signals, each (points, code, reason). Never the model's feeling."""
    sig = []
    ran = _ran(steps)
    looked = [s for s in ran if any(t in str(s.get("tool", "")) for t in _LOOKUP_TOOLS)
              and s.get("ok") is True]
    bad = [s for s in ran if s.get("ok") is not True]
    good = [s for s in ran if s.get("ok") is True and s not in looked]
    web = _web_signals(question, answer, ran, good)
    sig.extend(web)
    if looked:
        sig.append((+20, "looked_up", "I looked it up"))
    elif (not web and _NEEDS_FACTS.search(str(question or "")) and not good
          and not _PLAIN_ARITHMETIC.fullmatch(str(question or ""))):
        sig.append((-25, "memory_only", "from memory, I didn't look it up"))
    # A tool that worked says nothing for an answer that never did the job.
    if good and not web:
        sig.append((+15, "tool_ok", "the tool I used worked"))
    if bad:
        sig.append((-30, "tool_failed", "a tool I tried failed"))
    if re.search(r"\b(?:tests? (?:passed|pass)|all tests (?:pass|passed))\b",
                 str(answer or ""), re.I) and good:
        sig.append((+10, "test_passed", "the tests passed"))
    if isinstance(verdict, dict):
        if verdict.get("contradicts_fact"):
            sig.append((-40, "conflict", "it conflicts with something I saved about you"))
        elif verdict.get("unbacked_action") or verdict.get("did_what_asked") == "no":
            sig.append((-35, "check_failed", "my own second check found a problem"))
        elif verdict.get("did_what_asked") == "yes":
            sig.append((+15, "check_ok", "my second check agreed"))
    if list(facts or ()):
        sig.append((+5, "facts", "it uses things I have saved about you"))
    if history and history.get("marked", 0) >= MIN_BAND:
        rate = history["wrong"] / history["marked"]
        if rate >= 0.3:
            sig.append((-15, "history_bad", "answers like this were marked wrong "
                        f"{history['wrong']} of {history['marked']} times"))
        elif rate <= 0.1:
            sig.append((+10, "history_good", "answers like this were usually marked right"))
    return sig


def score(signals) -> int:
    return max(0, min(100, 60 + sum(p for p, _c, _r in signals)))


def band(value: int, unsure_below: int = BASE_UNSURE_BELOW) -> str:
    if value < unsure_below - 20:
        return "not sure"
    if value < unsure_below:
        return "unsure"
    if value < unsure_below + 25:
        return "fairly sure"
    return "sure"


def reason_of(signals) -> str:
    neg = sorted((s for s in signals if s[0] < 0), key=lambda s: s[0])
    pos = sorted((s for s in signals if s[0] > 0), key=lambda s: -s[0])
    pick = neg[0] if neg else (pos[0] if pos else None)
    return pick[2] if pick else "nothing I could check either way"


# --------------------------------------------------------------------------
#   The owner's lessons: the line moves, visibly
# --------------------------------------------------------------------------

def unsure_below(kind: str, doc: Optional[dict] = None) -> int:
    d = doc or _load()
    delta = sum(int(x.get("delta", 0)) for x in d["lessons"]
                if x.get("kind") == kind and not x.get("undone"))
    return max(LINE_MIN, min(LINE_MAX, BASE_UNSURE_BELOW + delta))


def learn(direction: str) -> dict:
    """"You should have been unsure" (more) / "You did not need to say that" (less),
    about the LAST answer's kind. Listed, undoable, local only."""
    with _LOCK:
        d = _load()
        rec = _RECORDS[-1] if _RECORDS else None
        if not rec:
            return {"ok": False, "say": "I have not given an answer yet that I could "
                                         "learn from."}
        kind = rec.get("kind", "other")
        before = unsure_below(kind, d)
        delta = STEP if direction == "more" else -STEP
        after = max(LINE_MIN, min(LINE_MAX, before + delta))
        if after == before:
            return {"ok": True, "say": "That is already as far as I will go for "
                                       f"{_kind_words(kind)}."}
        lesson = {"id": d["next_id"], "kind": kind, "delta": after - before,
                  "why": direction, "at": time.time(), "undone": False}
        d["next_id"] += 1
        d["lessons"].append(lesson)
        _save(d)
    what = "say so more often" if direction == "more" else "say so less often"
    return {"ok": True, "lesson": lesson["id"],
            "say": f"Got it. For {_kind_words(kind)} I will {what} when I am unsure. "
                   f"(Lesson {lesson['id']}; say \"forget confidence lesson "
                   f"{lesson['id']}\" to undo it.)"}


def _kind_words(kind: str) -> str:
    return {"other": "everyday answers", "custom": "the topics you named"}.get(
        kind, kind + " answers")


def lessons() -> list:
    with _LOCK:
        d = _load()
    return [{"id": x["id"], "kind": x["kind"], "delta": x["delta"],
             "undone": bool(x.get("undone"))} for x in d["lessons"]]


def undo(lesson_id) -> dict:
    with _LOCK:
        d = _load()
        for x in d["lessons"]:
            if str(x.get("id")) == str(lesson_id) and not x.get("undone"):
                x["undone"] = True
                _save(d)
                return {"ok": True, "say": f"Forgot confidence lesson {x['id']}."}
    return {"ok": False, "say": "I have no such lesson to forget."}


def undo_all() -> dict:
    with _LOCK:
        d = _load()
        n = sum(1 for x in d["lessons"] if not x.get("undone"))
        for x in d["lessons"]:
            x["undone"] = True
        _save(d)
    return {"ok": True, "say": f"Forgot {n} confidence lesson{'s' if n != 1 else ''}."}


def lessons_words() -> str:
    live = [x for x in lessons() if not x["undone"]]
    if not live:
        return "I have not learned anything about when to say how sure I am."
    lines = [f"- Lesson {x['id']}: {_kind_words(x['kind'])}, "
             f"{'say so more often' if x['delta'] > 0 else 'say so less often'}"
             for x in live]
    return "What I learned about saying how sure I am:\n" + "\n".join(lines)


# --------------------------------------------------------------------------
#   Deciding, and the sentence
# --------------------------------------------------------------------------

def matters(kind: str, question: str = "", doc: Optional[dict] = None) -> bool:
    d = doc or _load()
    if kind in d["matters"]:
        return True
    q = str(question or "").lower()
    return any(w and w in q for w in d["words"])


def sentence(label: str, reason: str, wording: str = "short") -> str:
    if wording == "long":
        return (f"How sure I am: {label}. Why: {reason}. This comes from what I "
                f"could check, not from how confident I sound.")
    return f"{label.capitalize()}: {reason}."


def assess(question: str, answer: str, steps=(), facts=(), verdict=None) -> dict:
    """Score the answer, remember it (ids, kind and score - never the words)."""
    with _LOCK:
        d = _load()
        kind = kind_of(question, d)
        hist = _history(d, kind)
        sig = evidence(question, answer, steps, facts, verdict, hist)
        val = score(sig)
        line = unsure_below(kind, d)
        lab = band(val, line)
        rec = {"at": time.time(), "kind": kind, "score": val, "band": lab,
               "reason": reason_of(sig), "matters": matters(kind, question, d),
               "unsure": val < line}
        _RECORDS.append(rec)
        if len(_RECORDS) > MAX_RECORDS:
            del _RECORDS[:-MAX_RECORDS]
    return dict(rec, wording=d["wording"], show=d["show"])


def should_show(a: dict) -> bool:
    """Unprompted: only when unsure or when it matters. Never for a plain
    confident answer."""
    mode = a.get("show")
    if mode in ("never", "asked"):
        return False
    if mode == "unsure":
        return bool(a["unsure"])
    if mode == "matters":
        return bool(a["matters"] and a["band"] != "sure")
    return bool(a["unsure"] or (a["matters"] and a["band"] != "sure"))


def line_for(a: dict) -> str:
    return sentence(a["band"], a["reason"], a.get("wording", "short"))


def very_low(question: str, answer: str, steps=()) -> bool:
    """Is this answer well under the "unsure" line ("not sure")? Reads only;
    nothing is recorded. Never raises."""
    try:
        if not str(answer or "").strip():
            return False
        with _LOCK:
            d = _load()
        sig = evidence(question, answer, steps)
        return band(score(sig), unsure_below(kind_of(question, d), d)) == "not sure"
    except Exception:                               # noqa: BLE001
        return False


def after_answer(question: str, answer: str, steps=(), facts=(), verdict=None) -> str:
    """The one line to add after an answer ("" for most answers). Fails quiet."""
    try:
        if not str(answer or "").strip():
            return ""
        a = assess(question, answer, steps, facts, verdict)
        return line_for(a) if should_show(a) else ""
    except Exception:                               # noqa: BLE001
        return ""


def how_sure() -> str:
    """"How sure are you?" - always answers, from the last answer's evidence."""
    with _LOCK:
        d = _load()
        records = list(_RECORDS)
    if d["show"] == "never":
        return ("Showing how sure I am is switched off. Say \"set confidence to "
                "auto\" to turn it back on.")
    if not records:
        return "I have not answered anything yet, so there is nothing to rate."
    r = records[-1]
    return sentence(r["band"], r["reason"], d["wording"])


# --------------------------------------------------------------------------
#   Calibration: honest, from the owner's own marks
# --------------------------------------------------------------------------

def _marks_for(records) -> list:
    """Pair each record with the owner's mark, by time. (record, mark|None)."""
    try:
        import jarvis_feedback as F
        from contextlib import closing
        with closing(F._connect()) as c:
            turns = c.execute("SELECT turn_id, created FROM turns ORDER BY created"
                              ).fetchall()
            marks = {t["turn_id"]: F._current_mark(c, t["turn_id"]) for t in turns}
    except Exception:                               # noqa: BLE001
        return [(r, None) for r in records]
    used, out = set(), []
    for r in records:
        best = None
        for t in turns:
            if t["turn_id"] in used:
                continue
            gap = r["at"] - t["created"]
            if 0 <= gap <= LINK_WINDOW and (best is None or gap < r["at"] - best["created"]):
                best = t
        if best:
            used.add(best["turn_id"])
            m = marks.get(best["turn_id"])
            out.append((r, m if m in ("right", "wrong") else None))
        else:
            out.append((r, None))
    return out


def _history(d: dict, kind: str) -> dict:
    pairs = [(r, m) for r, m in _marks_for([x for x in _RECORDS
                                             if x.get("kind") == kind]) if m]
    return {"marked": len(pairs), "wrong": sum(1 for _r, m in pairs if m == "wrong")}


def calibration() -> dict:
    with _LOCK:
        records = list(_RECORDS)
    pairs = [(r, m) for r, m in _marks_for(records) if m]
    groups = {"high": [], "low": []}
    for r, m in pairs:
        groups["high" if r["band"] in ("sure", "fairly sure") else "low"].append(m)
    out = {"marked": len(pairs), "enough": len(pairs) >= MIN_MARKED}
    for k, ms in groups.items():
        out[k] = {"marked": len(ms), "right": sum(1 for m in ms if m == "right")}
    return out


def calibration_words() -> str:
    c = calibration()
    if not c["enough"]:
        return (f"Too little data to say how reliable my confidence is: only "
                f"{c['marked']} of my answers have a right or wrong mark from you "
                f"(I need at least {MIN_MARKED}). Mark answers right or wrong and "
                "ask me again.")
    parts = []
    for key, name in (("high", "sure or fairly sure"), ("low", "unsure or not sure")):
        g = c[key]
        if g["marked"] < MIN_BAND:
            parts.append(f"Answers I called {name}: too few marked ({g['marked']}) "
                         "to say.")
        else:
            parts.append(f"Answers I called {name} were marked right {g['right']} of "
                         f"{g['marked']} times.")
    return ("\n".join(parts) + "\n(Each answer is matched to your mark by time, so a "
                               "few may be paired wrongly.)")


# --------------------------------------------------------------------------
#   A cloud second opinion (the owner's ask, 2026-12-21)
# --------------------------------------------------------------------------
#
# For a low-confidence or high-stakes answer Atlas may OFFER a cloud second
# opinion. This block is the evidence and wording only: it sends nothing. The
# sender is whatever the caller injects, and that sender must be the existing
# cloud path - its switch, money cap, Lockdown, secret scanning and approval
# card - and must send ONLY the question plus minimal context, never memory,
# email, files or credentials. Off unless the owner turns it on; "auto" skips
# the per-answer yes ONLY if the owner chose it, and never skips a card the
# gate itself raises.
#
# Two models agreeing is not proof (they share mistakes), so agreement raises
# the answer ONE step and never above "fairly sure". Disagreement lowers it one
# step and both answers are shown. The cost is kept with the current answer in
# memory only; it is not written to confidence.json.

SECOND_OPINION_MODES = ("off", "ask", "auto")
CLOUD_LABEL = "checked with a cloud model"
_LADDER = ("not sure", "unsure", "fairly sure", "sure")
AGREE_CEILING = "fairly sure"


def set_second_opinion(value: str) -> dict:
    out = _set("second_opinion", str(value or "").strip().lower(), SECOND_OPINION_MODES)
    if out.get("ok") and str(value).strip().lower() != "off":
        out["say"] += (" The part that asks a cloud model is not built yet, so nothing is "
                       "sent to the cloud.")
    return out


def second_opinion_mode() -> str:
    with _LOCK:
        v = _load().get("second_opinion")
    return v if v in SECOND_OPINION_MODES else "off"


def wants_second_opinion(a: dict) -> bool:
    """Offer one only when it is switched on and the answer is shaky or
    high-stakes. Never for a confident ordinary answer."""
    if second_opinion_mode() == "off" or a.get("show") == "never":
        return False
    return bool(a.get("unsure") or (a.get("matters") and a.get("band") != "sure"))


def _words(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9$.]+", str(text or "").lower()) if len(w) > 2}


def same_answer(local: str, cloud: str) -> bool:
    """A plain agreement test: the same numbers, and enough of the same words.
    A caller may pass a stronger one (the local model as judge) to `compare`."""
    nums = lambda t: set(re.findall(r"\d+(?:[.,]\d+)?", str(t or "")))   # noqa: E731
    if nums(local) != nums(cloud):
        return False
    a, b = _words(local), _words(cloud)
    if not (a and b):
        return " ".join(str(local).lower().split()) == " ".join(str(cloud).lower().split())
    return bool(a and b) and len(a & b) / len(a | b) >= 0.4


def compare(a: dict, local: str, cloud: str, cost=None, judge=None) -> dict:
    """Fold the cloud's answer into the assessment: one step up (capped) when
    they agree, one step down when they do not. Records the cost."""
    agree = bool((judge or same_answer)(local, cloud))
    i = _LADDER.index(a["band"]) if a.get("band") in _LADDER else 1
    if agree:
        new = _LADDER[min(i + 1, _LADDER.index(AGREE_CEILING))] if i < _LADDER.index(AGREE_CEILING) else a["band"]
        reason = "a cloud model gave the same answer (two models can share a mistake)"
    else:
        new = _LADDER[max(i - 1, 0)]
        reason = "a cloud model answered differently"
    out = dict(a, band=new, reason=reason, agree=agree, checked=True,
               cloud_cost=cost, cloud_answer=None if agree else str(cloud or "")[:2000])
    with _LOCK:
        if _RECORDS:
            _RECORDS[-1].update({"band": new, "cloud_checked": True,
                                 "cloud_agree": agree, "cloud_cost": cost})
    return out


def second_opinion_line(r: dict, local: str = "") -> str:
    tag = f"{r['band'].capitalize()} ({CLOUD_LABEL}): {r['reason']}."
    if r.get("agree") or not r.get("cloud_answer"):
        return tag
    return (tag + "\nWhat I first said: " + str(local or "")[:600]
            + "\nWhat the cloud model said: " + r["cloud_answer"][:600])


# --------------------------------------------------------------------------
#   Chat sentences (jarvis_quick calls handle())
# --------------------------------------------------------------------------

_SHOW_WORDS = {"always": "auto", "auto": "auto", "unsure": "unsure",
               "matters": "matters", "asked": "asked", "never": "never",
               "off": "never", "automatic": "auto"}


# Everyday wording for the five levels (field test, 2026-12-23: "only tell me
# how sure you are when you are unsure" went to the model, which said there was
# no such setting). Every pattern is a whole sentence.
_ABOUT = (r"(?:how (?:sure|certain|confident) you are|your confidence(?: line)?|"
          r"the confidence(?: line| note)?)")
_SAY = r"(?:tell me|say|show me|show|mention)"
_UNSURE = (r"(?:when|if) you(?: are|'re|re) (?:unsure|uncertain|not (?:very |that )?"
           r"(?:sure|certain|confident))(?: about (?:it|something|an answer))?")
_MATTERS = (r"(?:(?:when|if|where) (?:it (?:really )?matters|it(?: is|'s) important)|"
            r"(?:on|for|about) (?:the )?(?:important|serious) "
            r"(?:things|stuff|questions|answers))")
_ASKED = r"(?:(?:when|if) i ask(?: you)?(?: for it)?|when asked)"
_STOP = r"(?: any ?more| again| from now on)?"
_LEVELS = (
    ("asked", rf"(?:only|just) {_SAY}(?: me)?(?: {_ABOUT}| it) {_ASKED}"),
    ("asked", rf"(?:don't|dont|do not) {_SAY}(?: me)? {_ABOUT} unless i ask(?: you)?"),
    ("auto", rf"(?:only |just )?{_SAY}(?: me)? {_ABOUT} {_UNSURE} or {_MATTERS}"),
    ("unsure", rf"(?:only|just) {_SAY}(?: me)?(?: {_ABOUT}| it| so)? (?:only )?{_UNSURE}"),
    ("unsure", rf"{_SAY}(?: me)? {_ABOUT} (?:only|just) {_UNSURE}"),
    ("matters", rf"(?:only|just) {_SAY}(?: me)? {_ABOUT} {_MATTERS}"),
    ("matters", rf"{_SAY}(?: me)? {_ABOUT} (?:only|just) {_MATTERS}"),
    ("never", rf"(?:stop|quit) (?:telling me|saying|showing me|showing|mentioning) "
              rf"{_ABOUT}{_STOP}"),
    ("never", rf"(?:don't|dont|do not|never) {_SAY}(?: me)? {_ABOUT}{_STOP}"),
    ("never", r"(?:(?:turn|switch) off|hide|disable) (?:the )?confidence(?: line| notes?)?"),
    ("never", r"(?:(?:turn|switch) (?:the )?confidence(?: line| notes?)? off|"
              r"no more confidence (?:lines?|notes?))"),
    ("auto", r"(?:(?:turn|switch) (?:the )?confidence(?: line)?(?: back)? on|"
             r"(?:turn|switch) (?:back )?on (?:the )?confidence(?: line)?)"),
    ("auto", rf"(?:(?:start )?telling me|{_SAY}(?: me)?) {_ABOUT} again"),
)
_LEVEL_SAID = {
    "auto": "I'll say how sure I am when I'm unsure or when it matters.",
    "unsure": "I'll only say how sure I am when I'm unsure.",
    "matters": "I'll only say how sure I am when it matters.",
    "asked": "I'll only say how sure I am when you ask.",
    "never": "I won't say how sure I am.",
}


def _level(s: str) -> str:
    """The show level an everyday sentence asks for, or ""."""
    s = s.replace("\u2019", "'")
    s = re.sub(r"^(?:(?:(?:hey )?(?:atlas)|please|from now on|"
               r"(?:can|could|would|will) you)[, ]+)+", "", s)
    s = re.sub(r"(?:,? please|,? thanks| from now on)+$", "", s)
    for level, pattern in _LEVELS:
        if re.fullmatch(pattern, s):
            return level
    return ""


def _route(low: str):
    """The action a confidence sentence means (a no-argument callable), or None."""
    s = " ".join(str(low or "").lower().split()).rstrip("?.! ")
    if re.fullmatch(r"how sure are you(?: about that)?|how confident are you"
                    r"(?: about that)?", s):
        return lambda: how_sure()
    if re.fullmatch(r"you should have been (?:more )?unsure(?: about that)?|"
                    r"you should have told me you (?:were|weren't) sure|"
                    r"you should have said you were not sure", s):
        return lambda: learn("more")["say"]
    if re.fullmatch(r"you did(?: not|n't) need to say that|"
                    r"you did(?: not|n't) need to tell me how sure you were|"
                    r"i did(?: not|n't) need (?:to know )?(?:how sure|that)", s):
        return lambda: learn("less")["say"]
    if re.fullmatch(r"how (?:good|accurate|reliable) is your confidence|"
                    r"how often are you right when you are sure", s):
        return lambda: calibration_words()
    if re.fullmatch(r"(?:show|what did you learn about) (?:me )?(?:your )?"
                    r"(?:confidence lessons|how sure you are)|"
                    r"what have you learned about saying how sure you are", s):
        return lambda: lessons_words()
    m = re.fullmatch(r"forget confidence lesson (\d+)", s)
    if m:
        return lambda: undo(m.group(1))["say"]
    if re.fullmatch(r"forget (?:all )?(?:your )?confidence lessons", s):
        return lambda: undo_all()["say"]
    level = _level(s)
    if level:
        return lambda: (_LEVEL_SAID[level] if set_show(level)["ok"]
                        else "I could not save that.")
    m = re.fullmatch(r"(?:set |turn )?confidence (?:to |is )?(\w+)", s)
    if m and m.group(1) in _SHOW_WORDS:
        return lambda: set_show(_SHOW_WORDS[m.group(1)])["say"]
    m = re.fullmatch(r"(?:set )?confidence cloud (?:check|second opinion) (?:to )?(off|ask|auto)", s)
    if m:
        return lambda: set_second_opinion(m.group(1))["say"]
    m = re.fullmatch(r"(?:set )?confidence wording (?:to )?(short|long)", s)
    if m:
        return lambda: set_wording(m.group(1))["say"]
    m = re.fullmatch(r"(?:set )?confidence matters(?: for| to)? (.+)", s)
    if m:
        items = [x.strip() for x in re.split(r",| and ", m.group(1)) if x.strip()]
        topics = [x for x in items if x in TOPICS]
        extra = [x for x in items if x not in TOPICS]
        return lambda: set_matters(topics, extra)["say"]
    if re.fullmatch(r"(?:show |what are )?(?:my )?confidence settings", s):
        t = settings()
        return lambda: (f"Confidence: show is {t['show']}; it matters for "
                f"{', '.join(t['matters'] + t['words']) or 'nothing'}; wording is "
                f"{t['wording']}.")
    return None


def handle_matches(low: str) -> bool:
    """True when the sentence is a confidence one (nothing is done)."""
    return _route(low) is not None


def handle(low: str) -> Optional[str]:
    """Do what a confidence sentence means and return the reply; None if it is not one."""
    act = _route(low)
    return act() if act else None
