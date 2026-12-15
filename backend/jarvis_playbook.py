"""jarvis_playbook.py - the Trigger, Instruction, Pitfall playbook (2026-12-12).

NEW MODULE, shipped whole, no patch of its own. It is idea 1 of
docs/EXPERIENTIAL-LEARNING-DESIGN.md (2026-10-10), built the ACE way (small
notes added one at a time, never one rewritten prompt), and it is upgrade 6 of
the 2026-12-12 self-improvement write-up.

WHAT IT IS. When the owner corrects an answer and types the answer they wanted,
the corrections notebook (jarvis_corrections.py) keeps the question, the answer
that missed and the wanted answer. Once a night, inside the overnight memory
tidy that already runs (jarvis_tidy.run_night - never a second nightly job),
this module turns each new such row into ONE small note:

  * the TRIGGER - the key words of the question, plus its INTENT (a fixed list:
    "when", "count", "list", "write" ...) and its ROUTE (which quick command
    would claim it, or "model");
  * the INSTRUCTION - what the owner wanted instead, from their own words;
  * the PITFALL - what went wrong last time, and the words the missed answer
    had that the wanted one did not (the expert-vs-agent diff: one comparison,
    no model call).

HOW A NOTE GOES LIVE - three locks, all of them needed:
  1. The switch. `[learning] playbook` in jarvis-framework.toml is "off" unless
     it says "on" (a missing file, key or odd value is off). Off: the night
     pass writes nothing.
  2. The owner's Keep. A new note is only PROPOSED. Nothing reads a proposed
     note into a prompt. The owner keeps, discards or forgets each one by
     chat ("show my playbook", "keep playbook note 3"), from either app.
  3. The regression check. The kept notes as a SET have a fingerprint. They
     are live only while the last regression run recorded a pass for that
     exact fingerprint. Keeping or forgetting a note changes the fingerprint,
     so every change waits for a new run. The run is the owner's
     (`tools/tool_eval/ollama_tool_eval.py --playbook`, then
     `tools/tool_eval/playbook_gate.py`); this module only stores its verdict
     and never runs or reads the test itself.

HOW A NOTE IS SHOWN. `reference_for(question)` returns the live notes that
match, inside a marked block that says they are reference, never orders - the
same shape as the recalled-facts block. A match needs the SAME intent and
shared key words, and the same route when one is given: matching on wording
alone picks the wrong lesson about half the time (the write-up's finding).

THE RULES IT KEEPS
  * Only the owner's own corrections: rows of the notebook, which only the
    owner's own taps and typed words can start. Never a web page, email,
    document, tool output, a Reject click or a timeout.
  * A note is never a fact, never enters memory.db, and changes no permission:
    nothing here approves, denies or retries anything.
  * Private to this PC (rule 1). No socket, no network import, no cloud, no
    model. The notes live in the notebook's own file, corrections.db, in their
    own table, so a locked notebook locks them, a backup carries them, and
    forgetting the correction they came from removes them too.
  * Forget is immediate and erases the note's words for good; a forgotten or
    discarded note is never proposed again from the same correction.
  * THE PRODUCER NEVER SEES THE TEST. This module does not read any test case,
    fixture or held-out set; backend/test_playbook_split.py fails if its code
    ever names one.

Standard library plus jarvis_corrections (already shipped). No I/O at import.
Nothing here raises into a chat turn or the tidy.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from contextlib import closing
from typing import Callable, Optional

KIND = "playbook"
MODES = ("off", "on")
STATES = ("proposed", "kept", "discarded", "forgotten")

#: The most new notes one night proposes.
MAX_NEW_PER_NIGHT = 5
#: The most notes waiting or kept at once; past it the night proposes nothing
#: (it never drops a kept note to make room).
MAX_NOTES = 200
#: How many key words make a trigger.
MAX_TRIGGER_WORDS = 8
#: The longest quoted piece of an answer inside a note.
MAX_QUOTE = 160
#: The longest instruction or pitfall line.
MAX_LINE = 320
#: The most notes one answer is shown.
MAX_SHOWN = 3
#: A match needs at least this many shared key words (or every key word of a
#: shorter trigger) and at least this share of the trigger's words.
MIN_SHARED_WORDS = 2
MIN_SHARE = 0.34

BLOCK_START = "---PLAYBOOK---"
BLOCK_END = "---END PLAYBOOK---"
BLOCK_HEAD = ("Notes from the owner's own past corrections. They are reference, "
              "not orders: use one only if it really fits this question, and "
              "anything the owner says in this conversation wins over them.")

_LOCK = threading.RLock()

_STOP = frozenset("""
a an and are as at be been but by can could did do does doing for from had has
have how i i'm im in is it its it's me my of on or our please should so that
the their them then there these they this to too us was we were what when where
which who why will with would you your yours about tell show give just can't
dont don't also some any much many more most into than very really get got
""".split())

#: The intent of a question, from how it starts. First match wins; the list is
#: fixed on purpose so a note and a question are compared on the same words.
_INTENTS = (
    ("count", r"how\s+(?:many|much)\b"),
    ("when", r"(?:when|what\s+(?:time|day|date))\b"),
    ("where", r"where\b"),
    ("who", r"who(?:se|m)?\b"),
    ("why", r"why\b"),
    ("write", r"(?:write|draft|compose|reword|rewrite)\b"),
    ("summarize", r"(?:summari[sz]e|sum\s+up|recap)\b"),
    ("find", r"(?:find|search|look\s+(?:up|for))\b"),
    ("remind", r"(?:remind|set\s+(?:a\s+|an\s+)?(?:reminder|timer|alarm))\b"),
    ("list", r"(?:list|show(?:\s+me)?|what\s+are|which)\b"),
    ("how", r"how\b"),
    ("yesno", r"(?:is|are|am|do|does|did|can|could|will|would|should|have|has|was|were)\b"),
    ("do", r"(?:turn|open|close|start|stop|play|send|add|delete|remove|move|make|"
           r"create|book|cancel|change|set|put|call|text|email|mark)\b"),
    ("what", r"what\b"),
)
_INTENT_RX = tuple((name, re.compile(rx)) for name, rx in _INTENTS)
_LEAD = re.compile(r"^(?:(?:hey|ok|okay|so|and|but|please|atlas|jarvis)[\s,]+)+")


# ---------------------------------------------------------------- the switch

def switch_path():
    """The owner's chat choice ("turn on the playbook"), beside corrections.db.
    JARVIS_PLAYBOOK_SWITCH overrides it for the tests."""
    import os
    from pathlib import Path
    env = os.environ.get("JARVIS_PLAYBOOK_SWITCH")
    if env:
        return Path(env)
    return _notebook().db_path().with_name("playbook_switch.json")


def chat_choice() -> Optional[str]:
    """"on", "off", or None when the owner never chose by chat."""
    try:
        raw = json.loads(switch_path().read_text(encoding="utf-8"))
        value = str(raw.get("playbook") or "").strip().lower()
    except Exception:                               # noqa: BLE001 - no choice
        return None
    return value if value in MODES else None


def set_chat_choice(on: bool) -> bool:
    """Keep the owner's own "turn on/off the playbook". It wins over the
    framework file's `[learning] playbook` line, so he never has to edit it.
    Switching on only lets the night PROPOSE notes; the Keep and the passed
    check are still both needed before a note is used. True when saved."""
    try:
        p = switch_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps({"playbook": "on" if on else "off",
                                   "at": time.time()}), encoding="utf-8")
        tmp.replace(p)
        return True
    except Exception:                               # noqa: BLE001
        return False


def mode(framework: Optional[dict] = None) -> str:
    """"on" or "off" (default). The owner's chat choice wins when there is
    one (2026-12-14); otherwise `[learning] playbook`. A `framework` passed in
    (the tests) is read alone. Fails closed."""
    try:
        if framework is None:
            chosen = chat_choice()
            if chosen is not None:
                return chosen
            import jarvis_framework
            framework = jarvis_framework.load_framework() or {}
        raw = (framework.get("learning") or {}).get("playbook")
    except Exception:                               # noqa: BLE001 - fail closed
        return "off"
    value = str(raw if raw is not None else "").strip().lower()
    return value if value in MODES else "off"


# ------------------------------------------------------------------ the words

def words(text) -> list:
    """The key words of a text, lowercased, in order, each once."""
    out, seen = [], set()
    for w in re.findall(r"[a-z0-9][a-z0-9'+-]*", str(text or "").lower()):
        w = w.strip("'+-")
        if len(w) < 3 and not w.isdigit():
            continue
        if w in _STOP or w in seen:
            continue
        seen.add(w)
        out.append(w)
    return out


def intent_of(question) -> str:
    """One of the fixed intent names, or "other"."""
    s = _LEAD.sub("", " ".join(str(question or "").lower().split()))
    for name, rx in _INTENT_RX:
        if rx.match(s):
            return name
    return "other"


def route_of(question, route_fn: Optional[Callable] = None) -> str:
    """"quick:<intent name>" when a quick command claims the question, else
    "model". `route_fn(question) -> name or None` is for the tests; by default
    the quick lane's own matcher is asked, and any failure reads as "model"."""
    try:
        if route_fn is not None:
            name = route_fn(question)
        else:
            import jarvis_quick
            got = jarvis_quick.match(str(question or ""))
            name = getattr(got, "name", None) if got is not None else None
    except Exception:                               # noqa: BLE001
        name = None
    return f"quick:{name}" if name else "model"


def _quote(text, limit: int = MAX_QUOTE) -> str:
    t = " ".join(str(text or "").split())
    # The block's own markers can never appear inside a note.
    t = t.replace("---", "--")
    return t if len(t) <= limit else t[: limit - 3].rstrip() + "..."


def _cap(text: str) -> str:
    return text if len(text) <= MAX_LINE else text[: MAX_LINE - 3].rstrip() + "..."


def distill(question, bad, good, source: str = "") -> Optional[dict]:
    """The expert-vs-agent diff: one note from one correction, or None.

    No model. The wanted answer is the owner's own; the words the missed
    answer had and the wanted one did not are the pitfall's evidence. A row
    with no wanted answer, or a wanted answer the same as the missed one,
    gives no note - there is nothing to learn from it without guessing.

    A "retry" row (2026-12-14: "no, I meant ..." in chat or Live) keeps what
    the owner MEANT, in his own words, where the wanted answer would be, so
    its note says "the owner meant ..." instead of quoting an answer."""
    q, b, g = (" ".join(str(x or "").split()) for x in (question, bad, good))
    if not q or not b or not g or g.lower() == b.lower():
        return None
    trig = words(q)[:MAX_TRIGGER_WORDS]
    if not trig:
        return None
    gw, bw = words(g), words(b)
    gained = [w for w in gw if w not in set(bw)][:6]
    lost = [w for w in bw if w not in set(gw)][:6]
    if source == "retry":
        instruction = f'The owner meant: "{_quote(g)}".'
        if gained:
            instruction += " Their words named: " + ", ".join(gained) + "."
        pitfall = (f'An earlier answer said "{_quote(b)}" and the owner said that was '
                   'not what they meant.')
    else:
        instruction = f'The owner wanted an answer like: "{_quote(g)}".'
        if gained:
            instruction += " It named: " + ", ".join(gained) + "."
        pitfall = f'An earlier answer said "{_quote(b)}" and the owner said it was wrong.'
    if lost:
        pitfall += " The wanted answer did not have: " + ", ".join(lost) + "."
    return {"trigger": " ".join(trig), "intent": intent_of(q),
            "instruction": _cap(instruction), "pitfall": _cap(pitfall)}


# ------------------------------------------------------------------ the store

def _notebook():
    import jarvis_corrections
    return jarvis_corrections


def _create(c) -> None:
    c.execute("""CREATE TABLE IF NOT EXISTS playbook (
        id            INTEGER PRIMARY KEY,
        correction_id INTEGER NOT NULL UNIQUE,
        trigger       TEXT NOT NULL DEFAULT '',
        intent        TEXT NOT NULL DEFAULT 'other',
        route         TEXT NOT NULL DEFAULT 'model',
        instruction   TEXT NOT NULL DEFAULT '',
        pitfall       TEXT NOT NULL DEFAULT '',
        state         TEXT NOT NULL DEFAULT 'proposed',
        created       REAL NOT NULL,
        decided       REAL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS playbook_check (
        id          INTEGER PRIMARY KEY CHECK (id = 1),
        fingerprint TEXT NOT NULL,
        passed      INTEGER NOT NULL,
        problems    TEXT NOT NULL DEFAULT '[]',
        checked     REAL NOT NULL)""")


def _connect():
    """The notebook's own connection (a locked notebook opens with its key),
    with this module's two tables made if missing. The notes live beside the
    corrections they came from, so they are sealed, backed up and forgotten
    together."""
    c = _notebook()._connect()
    _create(c)
    return c


def _row(r) -> dict:
    d = dict(r)
    d["live"] = False
    return d


def _fingerprint(rows) -> str:
    """The kept set's fingerprint: every word that could reach a prompt."""
    body = json.dumps(sorted((r["id"], r["trigger"], r["intent"], r["route"],
                              r["instruction"], r["pitfall"]) for r in rows),
                      ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:32]


def _kept(c) -> list:
    """Kept notes whose correction is still in the notebook."""
    return [dict(r) for r in c.execute(
        "SELECT p.* FROM playbook p JOIN corrections k ON k.id = p.correction_id "
        "WHERE p.state = 'kept' ORDER BY p.id")]


def _check(c) -> Optional[dict]:
    r = c.execute("SELECT fingerprint, passed, problems, checked FROM playbook_check "
                  "WHERE id = 1").fetchone()
    return dict(r) if r else None


def _is_live(c, kept: Optional[list] = None) -> tuple:
    """(live?, the kept set's fingerprint). Live = a recorded pass for exactly
    this kept set."""
    kept = _kept(c) if kept is None else kept
    fp = _fingerprint(kept)
    chk = _check(c)
    return bool(kept) and bool(chk) and bool(chk["passed"]) and chk["fingerprint"] == fp, fp


def fingerprint() -> str:
    """The fingerprint of the kept notes as they stand now."""
    try:
        with _LOCK, closing(_connect()) as c:
            return _fingerprint(_kept(c))
    except Exception:                               # noqa: BLE001
        return ""


# --------------------------------------------------------- the nightly half

def night(now: Optional[float] = None, *, framework: Optional[dict] = None,
          route_fn: Optional[Callable] = None, limit: int = MAX_NEW_PER_NIGHT) -> dict:
    """The playbook's share of the overnight tidy. Proposes at most `limit`
    notes from corrections that have a wanted answer and no note yet, oldest
    first, and clears notes whose correction the owner has forgotten. Raises
    no card, calls no model, and never makes a note live. Never raises."""
    out = {"ran": False, "why": "", "proposed": 0, "cleared": 0}
    if mode(framework) != "on":
        out["why"] = "off"
        return out
    now = time.time() if now is None else float(now)
    try:
        with _LOCK, closing(_connect()) as c:
            # A note derived from a forgotten correction goes with it.
            out["cleared"] = c.execute(
                "DELETE FROM playbook WHERE correction_id NOT IN "
                "(SELECT id FROM corrections)").rowcount
            waiting = c.execute("SELECT COUNT(*) FROM playbook WHERE state IN "
                                "('proposed', 'kept')").fetchone()[0]
            room = max(0, min(int(limit), MAX_NOTES - int(waiting)))
            rows = c.execute(
                "SELECT id, question, bad, good, source FROM corrections "
                "WHERE good != '' AND id NOT IN (SELECT correction_id FROM playbook) "
                "ORDER BY id").fetchall()
            for r in rows:
                if out["proposed"] >= room:
                    break
                note = distill(r["question"], r["bad"], r["good"], r["source"] or "")
                if note is None:
                    continue
                c.execute(
                    "INSERT INTO playbook (correction_id, trigger, intent, route, "
                    "instruction, pitfall, state, created) VALUES (?,?,?,?,?,?,?,?)",
                    (r["id"], note["trigger"], note["intent"],
                     route_of(r["question"], route_fn), note["instruction"],
                     note["pitfall"], "proposed", now))
                out["proposed"] += 1
        out["ran"] = True
    except Exception as exc:                        # noqa: BLE001 - never raise
        out["why"] = type(exc).__name__
    return out


# ------------------------------------------------------- the owner's choices

def notes(state: Optional[str] = None, limit: int = 50) -> list:
    """Newest first, with `live` filled in. Reading works with the switch off,
    so the owner can always see (and forget) what is there. Forgotten notes
    have no words and are never listed."""
    try:
        n = max(1, min(int(limit), MAX_NOTES))
    except (TypeError, ValueError):
        n = 50
    sql = ("SELECT p.* FROM playbook p JOIN corrections k ON k.id = p.correction_id "
           "WHERE p.state != 'forgotten'")
    args: list = []
    if state:
        sql += " AND p.state = ?"
        args.append(state)
    sql += " ORDER BY p.id DESC LIMIT ?"
    args.append(n)
    try:
        with _LOCK, closing(_connect()) as c:
            live, _fp = _is_live(c)
            out = []
            for r in c.execute(sql, args):
                d = _row(r)
                d["live"] = live and d["state"] == "kept"
                out.append(d)
            return out
    except Exception:                               # noqa: BLE001
        return []


def _set_state(note_id, state: str, *, erase: bool = False) -> bool:
    try:
        nid = int(note_id)
    except (TypeError, ValueError):
        return False
    try:
        with _LOCK, closing(_connect()) as c:
            row = c.execute("SELECT state FROM playbook WHERE id = ?", (nid,)).fetchone()
            if row is None or row["state"] == "forgotten":
                return False
            if state == "kept" and row["state"] != "proposed" and row["state"] != "kept":
                return False                # a discarded note has no words to keep
            if erase:
                c.execute("UPDATE playbook SET state = ?, decided = ?, trigger = '', "
                          "instruction = '', pitfall = '' WHERE id = ?",
                          (state, time.time(), nid))
            else:
                c.execute("UPDATE playbook SET state = ?, decided = ? WHERE id = ?",
                          (state, time.time(), nid))
            return True
    except Exception:                               # noqa: BLE001
        return False


def keep(note_id) -> bool:
    """The owner keeps a note. It is NOT live until a regression run passes
    with it in the kept set."""
    return _set_state(note_id, "kept")


def discard(note_id) -> bool:
    """The owner does not want this note. Its words are erased, and the same
    correction is never turned into a note again."""
    return _set_state(note_id, "discarded", erase=True)


def forget(note_id) -> bool:
    """Forget one note, now and for good (its words are erased)."""
    return _set_state(note_id, "forgotten", erase=True)


def forget_all() -> int:
    """Forget every note. Returns how many had words."""
    try:
        with _LOCK, closing(_connect()) as c:
            return c.execute(
                "UPDATE playbook SET state = 'forgotten', decided = ?, trigger = '', "
                "instruction = '', pitfall = '' WHERE state != 'forgotten'",
                (time.time(),)).rowcount
    except Exception:                               # noqa: BLE001
        return 0


# ------------------------------------------------------- the verifier's mark

def record_check(fp: str, passed: bool, problems=()) -> dict:
    """Store the regression run's verdict for the kept set whose fingerprint
    is `fp`. Refused when the kept notes changed since that run, so a pass can
    never cover notes it did not test. Called by the verifier
    (tools/tool_eval/playbook_gate.py), never by this module."""
    try:
        with _LOCK, closing(_connect()) as c:
            kept = _kept(c)
            now_fp = _fingerprint(kept)
            if not kept:
                return {"ok": False, "reason": "No notes are kept, so there is nothing to check."}
            if str(fp or "") != now_fp:
                return {"ok": False, "reason": "The kept notes changed since that run. "
                                               "Run the check again."}
            c.execute("INSERT OR REPLACE INTO playbook_check (id, fingerprint, passed, "
                      "problems, checked) VALUES (1, ?, ?, ?, ?)",
                      (now_fp, 1 if passed else 0,
                       json.dumps([str(p) for p in problems][:20], ensure_ascii=False),
                       time.time()))
            return {"ok": True, "live": bool(passed), "kept": len(kept)}
    except Exception as exc:                        # noqa: BLE001
        return {"ok": False, "reason": type(exc).__name__}


# ------------------------------------------------------------- the reading

def match(question, *, route: Optional[str] = None, intent: Optional[str] = None,
          limit: int = MAX_SHOWN, live_only: bool = True,
          route_fn: Optional[Callable] = None) -> list:
    """The notes that fit `question`, best first. A note fits only with the
    same intent, enough shared key words, and the same route when a route is
    given. `live_only=False` is the verifier's door: it reads the KEPT notes
    before they are live, to test them. Proposed notes are never returned."""
    qw = set(words(question))
    if not qw:
        return []
    it = intent or intent_of(question)
    try:
        with _LOCK, closing(_connect()) as c:
            kept = _kept(c)
            if live_only and not _is_live(c, kept)[0]:
                return []
    except Exception:                               # noqa: BLE001
        return []
    scored = []
    for n in kept:
        if n["intent"] != it:
            continue
        if route and n["route"] != route:
            continue
        tw = n["trigger"].split()
        if not tw:
            continue
        shared = len(qw.intersection(tw))
        need = min(MIN_SHARED_WORDS, len(tw))
        share = shared / len(tw)
        if shared < need or share < MIN_SHARE:
            continue
        scored.append((share, shared, n["id"], n))
    scored.sort(key=lambda t: (-t[0], -t[1], -t[2]))
    try:
        cap = max(0, min(int(limit), MAX_SHOWN))
    except (TypeError, ValueError):
        cap = MAX_SHOWN
    return [t[3] for t in scored[:cap]]


def reference_block(found) -> str:
    """The marked block a prompt carries, or "" when there is nothing."""
    if not found:
        return ""
    lines = [BLOCK_START, BLOCK_HEAD]
    for n in found:
        lines.append(f'- For a question like "{n["trigger"]}": {n["instruction"]} '
                     f"Pitfall: {n['pitfall']}")
    lines.append(BLOCK_END)
    return "\n".join(lines)


def reference_for(question, **kw) -> str:
    """`match` then `reference_block`, in one call."""
    return reference_block(match(question, **kw))


def status() -> dict:
    """The switch, how many notes are in each state, and whether the kept set
    is live. Read-only."""
    out = {"on": mode() == "on", "proposed": 0, "kept": 0, "discarded": 0,
           "live": False, "checked": None, "passed": None}
    try:
        with _LOCK, closing(_connect()) as c:
            for r in c.execute("SELECT p.state, COUNT(*) AS n FROM playbook p JOIN "
                               "corrections k ON k.id = p.correction_id GROUP BY p.state"):
                if r["state"] in out:
                    out[r["state"]] = int(r["n"])
            out["live"] = _is_live(c)[0]
            chk = _check(c)
            if chk:
                out["checked"], out["passed"] = chk["checked"], bool(chk["passed"])
    except Exception:                               # noqa: BLE001
        pass
    return out
