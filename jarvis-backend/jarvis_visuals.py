"""jarvis_visuals.py - "Visual cards" (the owner's choice of 2026-12-08, the SAFE version).

SLICE 1 OF 3: THE MENU AND THE CHECKER, AND NOTHING ELSE. No route, no model
call, no app screen yet (the desktop drawing and the phone drawing are the next
two slices, each its own pull request).

WHAT IT IS
Atlas can show an answer as a small picture: flashcards, a bar or line chart,
a flowchart, a quiz or a step-by-step guide. The picture is NEVER code. The model writes a SMALL JSON
DESCRIPTION from the fixed menu below, plain code (`validate`) checks it, and
each app draws it by itself - the same "describe, check, draw" shape as
jarvis_widgets.py ("Widgets you describe"), which is the precedent:

    {"type": "flashcards", "title": "Spanish verbs",
     "cards": [{"front": "hablar", "back": "to speak"}]}

    {"type": "chart", "title": "Sleep", "kind": "bar", "unit": "hours",
     "points": [{"label": "Mon", "value": 7.5}, {"label": "Tue", "value": 6}]}

    {"type": "flowchart", "title": "Reset the router",
     "nodes": [{"id": "n1", "text": "Unplug it", "shape": "start"},
               {"id": "n2", "text": "Light on?", "shape": "decision"}],
     "edges": [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n1", "label": "no"}]}

    {"type": "quiz", "title": "Capitals",
     "questions": [{"question": "Capital of France?",
                    "choices": ["Lyon", "Paris", "Nice"], "answer": 1,
                    "explain": "Paris has been the capital since 987."}]}

    {"type": "steps", "title": "Make a cup of tea",
     "steps": [{"text": "Boil the water"},
               {"text": "Steep the tea", "detail": "Three to five minutes."}]}

WHAT THE CHECKER REFUSES (everything not on the menu, with a reason)
  - an unknown type, an unknown key anywhere, a missing key, a key twice;
  - a script, HTML, CSS, colour, size, style or web address: text is cleaned
    (control and invisible characters and < > { } ` \\ removed) and a text with
    a web address in it is refused; there is no styling key to set;
  - more than the size limits below, or a whole answer over MAX_RAW characters;
  - a number that is not finite (NaN, Infinity) or is huge;
  - a flowchart edge to a node that is not there, a node twice, an edge
    twice, a self-loop, or a flowchart with several steps where every one
    has an arrow into it and none is marked "start" (nowhere to begin);
  - a quiz question with fewer than two or more than four choices, the same
    choice twice, or an answer that is not the number of one of its choices;
  - a step-by-step guide with fewer than two steps.
Each app draws only what was compiled into it, so a new visual type means a new
app release; the phone has no WebView on purpose and this does not add one.

NOT FOR MODEL-WRITTEN CODE, EVER. The text is the owner's words made into data;
nothing in a visual is run, opened, fetched or followed.

THE SWITCH
Off by default: `[visuals] enabled = true` in the settings file turns it on
(`enabled()`). While it is off nothing in this module is reached by a route.

QUIZZES AND STEP-BY-STEP GUIDES (step 2 of the visuals plan, 2026-12-12)
A quiz visual is multiple choice only. The right answer travels inside the
card as the number of a choice (0 is the first), so each app marks a tap BY
ITSELF, from the card: no model reads the tap, nothing is sent back to the PC
and nothing is kept. It is a different thing from "Quiz me on a text"
(jarvis_quiz.py), where the owner TYPES an answer and the local model marks it
against a passage; this module imports nothing from it. A steps visual is a
numbered guide the app shows ONE STEP AT A TIME, with Back and Next, because
the learning research behind the plan favours a sequence the learner steps
through at their own pace over a wall of text. Both are previews like the
flashcards below: saving a quiz to a review deck will be a separate tap.

FLASHCARDS AND THE REVIEW DECKS
A flashcards visual is a PREVIEW of front and back text and is not a deck:
it keeps nothing and schedules nothing. Saving its cards into a review deck
(the decks module) will be a separate tap in the app that follows the decks'
own route and limits; this module imports nothing from decks or the tutor.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata

TYPES = ("flashcards", "chart", "flowchart", "quiz", "steps")
CHART_KINDS = ("bar", "line")
SHAPES = ("start", "step", "decision", "end")

MAX_RAW = 8000
MAX_TITLE = 60
MAX_TEXT = 80          # a flowchart node, a chart label, an edge label
MAX_FRONT = 120
MAX_BACK = 300
MAX_UNIT = 12
MAX_CARDS = 20
MAX_POINTS_BAR = 12
MAX_POINTS_LINE = 24
MAX_NODES = 12
MAX_EDGES = 20
MAX_VALUE = 1e9
MAX_QUESTION = 160
MAX_CHOICE = 80
MAX_EXPLAIN = 240
MIN_CHOICES = 2
MAX_CHOICES = 4
MAX_QUESTIONS = 10
MAX_STEP = 120
MAX_DETAIL = 300
MIN_STEPS = 2
MAX_STEPS = 12

TOP_KEYS = {
    "flashcards": ("type", "title", "cards"),
    "chart": ("type", "title", "kind", "unit", "points"),
    "flowchart": ("type", "title", "nodes", "edges"),
    "quiz": ("type", "title", "questions"),
    "steps": ("type", "title", "steps"),
}
REQUIRED = {
    "flashcards": ("type", "title", "cards"),
    "chart": ("type", "title", "kind", "points"),
    "flowchart": ("type", "title", "nodes", "edges"),
    "quiz": ("type", "title", "questions"),
    "steps": ("type", "title", "steps"),
}

_STRIP = set("<>{}`\\")
_URL = re.compile(
    r"(?i)(?:[a-z][a-z0-9+.\-]{1,15}://|\bwww\.|\b[a-z0-9\-]+(?:\.[a-z0-9\-]+)*"
    r"\.(?:com|net|org|io|app|dev|co|uk|ai|me|ly|xyz|info|gov|edu)\b|\bdata:|\bjavascript:)")
_NODE_ID = re.compile(r"n[0-9]{1,2}")


class Refused(ValueError):
    """The description is not on the menu. str() is the reason, in words."""


def enabled(settings=None) -> bool:
    """The switch. `settings` is the parsed settings file (a dict); anything
    other than a real boolean True under [visuals] enabled means OFF."""
    try:
        return settings["visuals"]["enabled"] is True
    except (TypeError, KeyError, IndexError):
        return False


def clean_text(value, cap: int, what: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise Refused(f"{what} is not text")
    if len(value) > cap * 8:
        raise Refused(f"{what} is far too long")
    out = []
    for ch in value:
        cat = unicodedata.category(ch)
        if cat in ("Zl", "Zp") or ch in "\t\r\n":
            out.append(" ")
        elif cat[0] == "C" or ch in _STRIP:
            continue
        else:
            out.append(ch)
    s = " ".join("".join(out).split())
    if _URL.search(s):
        raise Refused(f"{what} has a web address in it")
    if len(s) > cap:
        s = s[:cap].rstrip()
    if not s and not allow_empty:
        raise Refused(f"{what} is empty")
    return s


def _no_duplicates(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise Refused(f"the key {k!r} is there twice")
        out[k] = v
    return out


def _no_constants(name):
    raise Refused(f"{name} is not a number a visual can use")


def loads(raw) -> object:
    """JSON, strictly: at most MAX_RAW characters, no repeated key, no NaN or
    Infinity. Raises Refused."""
    if not isinstance(raw, str):
        raise Refused("the answer is not text")
    if len(raw) > MAX_RAW:
        raise Refused("the answer is too long")
    try:
        return json.loads(raw, object_pairs_hook=_no_duplicates, parse_constant=_no_constants)
    except Refused:
        raise
    except (ValueError, RecursionError) as exc:
        raise Refused(f"the answer is not JSON ({type(exc).__name__})")


def _only_keys(obj, allowed, required, what):
    if not isinstance(obj, dict):
        raise Refused(f"{what} is not an object")
    extra = sorted(set(obj) - set(allowed))
    if extra:
        raise Refused(f"{what} has a key that is not on the menu: {extra[0]!r}")
    for k in required:
        if k not in obj:
            raise Refused(f"{what} is missing {k!r}")


def _list(obj, key, lo, hi, what):
    v = obj[key]
    if not isinstance(v, list):
        raise Refused(f"{what} is not a list")
    if len(v) < lo:
        raise Refused(f"{what} needs at least {lo}")
    if len(v) > hi:
        raise Refused(f"{what} has more than {hi}")
    return v


def _number(v, what) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise Refused(f"{what} is not a number")
    if not math.isfinite(v) or abs(v) > MAX_VALUE:
        raise Refused(f"{what} is out of range")
    return round(float(v), 6)


def _flashcards(obj) -> dict:
    cards = []
    for i, c in enumerate(_list(obj, "cards", 1, MAX_CARDS, "cards")):
        _only_keys(c, ("front", "back"), ("front", "back"), f"card {i + 1}")
        cards.append({"front": clean_text(c["front"], MAX_FRONT, f"card {i + 1} front"),
                      "back": clean_text(c["back"], MAX_BACK, f"card {i + 1} back")})
    return {"cards": cards}


def _chart(obj) -> dict:
    kind = obj["kind"]
    if kind not in CHART_KINDS:
        raise Refused("the chart kind is not on the menu")
    hi = MAX_POINTS_LINE if kind == "line" else MAX_POINTS_BAR
    pts = []
    for i, p in enumerate(_list(obj, "points", 1, hi, "points")):
        _only_keys(p, ("label", "value"), ("label", "value"), f"point {i + 1}")
        pts.append({"label": clean_text(p["label"], MAX_TEXT, f"point {i + 1} label"),
                    "value": _number(p["value"], f"point {i + 1} value")})
    out = {"kind": kind, "points": pts}
    if "unit" in obj:
        out["unit"] = clean_text(obj["unit"], MAX_UNIT, "the unit", allow_empty=True)
    return out


def _flowchart(obj) -> dict:
    nodes, ids = [], set()
    for i, n in enumerate(_list(obj, "nodes", 1, MAX_NODES, "nodes")):
        _only_keys(n, ("id", "text", "shape"), ("id", "text"), f"node {i + 1}")
        nid = n["id"]
        if not isinstance(nid, str) or not _NODE_ID.fullmatch(nid):
            raise Refused(f"node {i + 1} id must look like n1")
        if nid in ids:
            raise Refused(f"node {nid} is there twice")
        shape = n.get("shape", "step")
        if shape not in SHAPES:
            raise Refused(f"node {nid} shape is not on the menu")
        ids.add(nid)
        nodes.append({"id": nid, "text": clean_text(n["text"], MAX_TEXT, f"node {nid} text"),
                      "shape": shape})
    edges, seen = [], set()
    for i, e in enumerate(_list(obj, "edges", 0, MAX_EDGES, "edges")):
        _only_keys(e, ("from", "to", "label"), ("from", "to"), f"edge {i + 1}")
        a, b = e["from"], e["to"]
        if a not in ids or b not in ids:
            raise Refused(f"edge {i + 1} points at a node that is not there")
        if a == b:
            raise Refused(f"edge {i + 1} points at its own node")
        if (a, b) in seen:
            raise Refused(f"edge {a}->{b} is there twice")
        seen.add((a, b))
        edge = {"from": a, "to": b}
        if "label" in e:
            lab = clean_text(e["label"], MAX_TEXT, f"edge {i + 1} label", allow_empty=True)
            if lab:
                edge["label"] = lab
        edges.append(edge)
    has_in = {e["to"] for e in edges}
    if len(nodes) > 1 and not any(n["id"] not in has_in or n["shape"] == "start" for n in nodes):
        raise Refused("the flowchart has no place to start")
    return {"nodes": nodes, "edges": edges}


def _quiz(obj) -> dict:
    qs = []
    for i, q in enumerate(_list(obj, "questions", 1, MAX_QUESTIONS, "questions")):
        what = f"question {i + 1}"
        _only_keys(q, ("question", "choices", "answer", "explain"),
                   ("question", "choices", "answer"), what)
        item = {"question": clean_text(q["question"], MAX_QUESTION, what)}
        choices = []
        for j, c in enumerate(_list(q, "choices", MIN_CHOICES, MAX_CHOICES, f"{what} choices")):
            text = clean_text(c, MAX_CHOICE, f"{what} choice {j + 1}")
            if text.casefold() in (x.casefold() for x in choices):
                raise Refused(f"{what} has the same choice twice")
            choices.append(text)
        ans = q["answer"]
        # A bool is an int in Python, and True would quietly mean choice 2.
        if isinstance(ans, bool) or not isinstance(ans, int) or not 0 <= ans < len(choices):
            raise Refused(f"{what} answer is not the number of one of its choices")
        item["choices"] = choices
        item["answer"] = ans
        if "explain" in q:
            why = clean_text(q["explain"], MAX_EXPLAIN, f"{what} explanation", allow_empty=True)
            if why:
                item["explain"] = why
        qs.append(item)
    return {"questions": qs}


def _steps(obj) -> dict:
    steps = []
    for i, st in enumerate(_list(obj, "steps", MIN_STEPS, MAX_STEPS, "steps")):
        _only_keys(st, ("text", "detail"), ("text",), f"step {i + 1}")
        item = {"text": clean_text(st["text"], MAX_STEP, f"step {i + 1} text")}
        if "detail" in st:
            more = clean_text(st["detail"], MAX_DETAIL, f"step {i + 1} detail", allow_empty=True)
            if more:
                item["detail"] = more
        steps.append(item)
    return {"steps": steps}


def validate(obj) -> dict:
    """The one checked description, rebuilt from scratch (nothing the model
    wrote is passed through). Raises Refused with a reason."""
    if not isinstance(obj, dict):
        raise Refused("the visual is not an object")
    t = obj.get("type")
    if t not in TYPES:
        raise Refused("the visual type is not on the menu")
    _only_keys(obj, TOP_KEYS[t], REQUIRED[t], "the visual")
    out = {"type": t, "title": clean_text(obj["title"], MAX_TITLE, "the title")}
    out.update({"flashcards": _flashcards, "chart": _chart, "flowchart": _flowchart,
                "quiz": _quiz, "steps": _steps}[t](obj))
    return out


def parse_model(raw) -> dict:
    """Text the model wrote -> the checked description, or Refused."""
    return validate(loads(raw))


def describe(visual: dict) -> str:
    """One plain sentence for a screen reader or a chat line (numbers from code)."""
    t = visual["type"]
    if t == "flashcards":
        n = len(visual["cards"])
        return f"{visual['title']}: {n} flashcard{'s' if n != 1 else ''}"
    if t == "chart":
        n = len(visual["points"])
        return f"{visual['title']}: a {visual['kind']} chart of {n} value{'s' if n != 1 else ''}"
    if t == "quiz":
        n = len(visual["questions"])
        return f"{visual['title']}: a quiz of {n} question{'s' if n != 1 else ''}"
    if t == "steps":
        return f"{visual['title']}: a guide of {len(visual['steps'])} steps"
    n = len(visual["nodes"])
    return f"{visual['title']}: a flowchart of {n} step{'s' if n != 1 else ''}"
