"""jarvis_visuals.py - "Visual cards" (the owner's choice of 2026-12-08, the SAFE version).

CONNECTED TO CHAT (the owner approved it; built 2026-12-26). The model has one
tool, `show_visual` (jarvis_agent.py), which hands a description to the checker
below. A checked card is kept in memory under a random id, the chat stream says
`: jarvis-visual <id>`, and the app fetches it with GET /api/chat/visual?id=
and draws it. POST /api/chat/visual/export turns a card the app is holding
into a file to save or share (a web page, a picture, a spreadsheet or text).

WHAT IT IS
Atlas can show an answer as a small picture: flashcards, a bar or line chart,
a flowchart, a quiz, a step-by-step guide, a checklist or a plan. The picture is NEVER code. The model writes a SMALL JSON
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

    {"type": "checklist", "title": "Packing",
     "items": [{"text": "Passport"}, {"text": "Charger", "detail": "The white one."}]}

    {"type": "plan", "title": "Saturday",
     "items": [{"when": "9:00", "text": "Gym"}, {"when": "Afternoon", "text": "Shopping"}]}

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
  - a step-by-step guide with fewer than two steps;
  - a checklist or plan with no items or more than twenty, or a plan item with
    no time or day ("when").
Each app draws only what was compiled into it, so a new visual type means a new
app release; the phone has no WebView on purpose and this does not add one.

NOT FOR MODEL-WRITTEN CODE, EVER. The text is the owner's words made into data;
nothing in a visual is run, opened, fetched or followed.

THE SWITCH
The owner's switch is the `show_visual` row under Settings, "What asks first"
(`[tools].enabled`): with it off the model is not offered the tool, so no new
card is ever made. `[visuals] enabled = false` in the settings file is a second,
file-only off switch (`enabled()`).

EXPORT
Code writes the file from the checked card, never the model. The app sends the
card back and it is checked again from scratch, so export works for as long as
the card is on screen (a PC restart does not matter) and nothing else can be
smuggled into a file. The web page holds no script and loads nothing; a
spreadsheet cell that could start a formula gets a leading apostrophe. Nothing
is written to the PC's disk here: the app saves or shares the text itself.

CHECKLISTS AND PLANS (the owner's pick of 2026-12-26, "nicer answers": lists
and day plans as tappable cards)
A tap ticks an item on that screen. Ticks are not saved and nothing is sent to
the PC: a plan here is a picture of an answer, not the calendar, and a
checklist is not a to-do list Atlas keeps. A saved file has empty boxes.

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

import csv
import io
import json
import math
import re
import secrets
import threading
import time
import unicodedata
from collections import OrderedDict
from typing import Optional
from urllib.parse import parse_qs, urlsplit
from xml.sax.saxutils import escape

TYPES = ("flashcards", "chart", "flowchart", "quiz", "steps", "checklist", "plan")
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
MAX_ITEMS = 20           # a checklist or a plan
MAX_WHEN = 24            # "9:00", "Saturday morning"

TOP_KEYS = {
    "flashcards": ("type", "title", "cards"),
    "chart": ("type", "title", "kind", "unit", "points"),
    "flowchart": ("type", "title", "nodes", "edges"),
    "quiz": ("type", "title", "questions"),
    "steps": ("type", "title", "steps"),
    "checklist": ("type", "title", "items"),
    "plan": ("type", "title", "items"),
}
REQUIRED = {
    "flashcards": ("type", "title", "cards"),
    "chart": ("type", "title", "kind", "points"),
    "flowchart": ("type", "title", "nodes", "edges"),
    "quiz": ("type", "title", "questions"),
    "steps": ("type", "title", "steps"),
    "checklist": ("type", "title", "items"),
    "plan": ("type", "title", "items"),
}

_STRIP = set("<>{}`\\")
_URL = re.compile(
    r"(?i)(?:[a-z][a-z0-9+.\-]{1,15}://|\bwww\.|\b[a-z0-9\-]+(?:\.[a-z0-9\-]+)*"
    r"\.(?:com|net|org|io|app|dev|co|uk|ai|me|ly|xyz|info|gov|edu)\b|\bdata:|\bjavascript:)")
_NODE_ID = re.compile(r"n[0-9]{1,2}")


class Refused(ValueError):
    """The description is not on the menu. str() is the reason, in words."""


def enabled(settings=None) -> bool:
    """The file-only off switch. `settings` is the parsed settings file (a
    dict). On unless [visuals] enabled is there and is not a real True."""
    try:
        section = settings["visuals"]
        return "enabled" not in section or section["enabled"] is True
    except (TypeError, KeyError, IndexError):
        return True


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
        if not isinstance(a, str) or not isinstance(b, str) or a not in ids or b not in ids:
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


def _items(obj, timed: bool) -> dict:
    """A checklist's items, or a plan's (which must each say when)."""
    keys = ("when", "text", "detail") if timed else ("text", "detail")
    items = []
    for i, it in enumerate(_list(obj, "items", 1, MAX_ITEMS, "items")):
        what = f"item {i + 1}"
        _only_keys(it, keys, keys[:-1], what)
        item = {}
        if timed:
            item["when"] = clean_text(it["when"], MAX_WHEN, f"{what} when")
        item["text"] = clean_text(it["text"], MAX_STEP, f"{what} text")
        if "detail" in it:
            more = clean_text(it["detail"], MAX_DETAIL, f"{what} detail", allow_empty=True)
            if more:
                item["detail"] = more
        items.append(item)
    return {"items": items}


def _checklist(obj) -> dict:
    return _items(obj, timed=False)


def _plan(obj) -> dict:
    return _items(obj, timed=True)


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
                "quiz": _quiz, "steps": _steps, "checklist": _checklist, "plan": _plan}[t](obj))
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
    if t in ("checklist", "plan"):
        n = len(visual["items"])
        return f"{visual['title']}: a {t} of {n} item{'s' if n != 1 else ''}"
    n = len(visual["nodes"])
    return f"{visual['title']}: a flowchart of {n} step{'s' if n != 1 else ''}"


# --------------------------------------------------------------------------
#   The chat tool's arguments
# --------------------------------------------------------------------------

_LIST_KEYS = ("cards", "points", "nodes", "edges", "questions", "steps", "items")


def from_tool_args(args) -> dict:
    """The model's `show_visual` arguments -> the checked description, or
    Refused. A small model often fills in every field of a tool, or writes a
    list as a string of JSON: an EMPTY field that belongs to another type is
    dropped and such a list is read, and then everything goes through the same
    strict checker as before."""
    if not isinstance(args, dict):
        raise Refused("the visual is not an object")
    if set(args) == {"visual"} and isinstance(args["visual"], dict):
        args = args["visual"]
    got = dict(args)
    for key in _LIST_KEYS:
        if isinstance(got.get(key), str) and got[key].strip().startswith("["):
            got[key] = loads(got[key])
    kind = got.get("type")
    if isinstance(kind, str) and kind in TOP_KEYS:
        for key in list(got):
            if key not in TOP_KEYS[kind] and got[key] in (None, "", [], {}):
                del got[key]
    try:
        size = len(json.dumps(got, ensure_ascii=False))
    except (TypeError, ValueError, RecursionError):
        raise Refused("the visual is not plain data")
    if size > MAX_RAW:
        raise Refused("the visual is too long")
    return validate(got)


# --------------------------------------------------------------------------
#   Cards kept for the apps to fetch (memory only; a restart forgets them)
# --------------------------------------------------------------------------

STREAM_MARK = ": jarvis-visual "
FETCH_PATH = "/api/chat/visual"
EXPORT_PATH = "/api/chat/visual/export"
MAX_KEEP = 100
GONE = "This picture is no longer kept on the PC. Ask Atlas to make it again."

_ID = re.compile(r"^[0-9a-f]{32}$")
_LOCK = threading.Lock()
_KEPT: "OrderedDict[str, dict]" = OrderedDict()


def keep(visual: dict) -> str:
    """Keep one CHECKED card and return its id. The oldest goes past MAX_KEEP."""
    vid = secrets.token_hex(16)
    with _LOCK:
        _KEPT[vid] = visual
        while len(_KEPT) > MAX_KEEP:
            _KEPT.popitem(last=False)
    return vid


def fetch(vid) -> Optional[dict]:
    if not isinstance(vid, str) or not _ID.match(vid):
        return None
    with _LOCK:
        return _KEPT.get(vid)


def forget() -> None:
    with _LOCK:
        _KEPT.clear()
        _BY_CHAT.clear()


# --------------------------------------------------------------------------
#   "Make it a line chart": changing the card this chat just showed
# --------------------------------------------------------------------------
#: How long a chat's last card can be changed by asking, and how many chats
#: are remembered. In memory only, like the cards.
CHANGE_SECONDS = 3600
MAX_CHATS = 50
_BY_CHAT: "OrderedDict[str, tuple]" = OrderedDict()

#: The words that name a card on their own. "card" and "step" are NOT here:
#: they also name the phone's Home cards and other things.
_CARD_NOUN = (r"\b(?:flash ?cards?|charts?|graphs?|flow ?charts?|diagrams?|"
              r"quiz(?:zes)?|step[- ]by[- ]step|guide)\b")
_POINTS_BACK = (r"\b(?:it|that|this|them|those|these|cards?|steps?|questions?|"
                r"bars?|points?|box(?:es)?|arrows?|ones?|more|instead)\b")
_CHANGE_VERB = (r"\b(?:make|change|turn|add|remove|delete|drop|rename|retitle|sort|"
                r"reorder|swap|fix|redo|update|shorten|simplify|expand|replace|put|use)\b")
#: "Turn off ..." is a switch, never a change to a picture.
_SWITCH_WORDS = r"\b(?:turn|switch) (?:on|off)\b"


def wants_change(words) -> bool:
    """Do these words ask to change something that was just shown? Loose on
    purpose: it only decides whether the model is told what the card says."""
    s = " ".join(str(words or "").lower().split())
    if not s or len(s) > 300 or re.search(_SWITCH_WORDS, s):
        return False
    if not re.search(_CHANGE_VERB, s):
        return False
    return bool(re.search(_CARD_NOUN, s) or re.search(_POINTS_BACK, s))


def names_card(words) -> bool:
    """A change that names the picture itself ("make the quiz shorter"), so no
    other sentence handled in code should take it."""
    return wants_change(words) and bool(re.search(_CARD_NOUN, str(words).lower()))


def remember(conversation_id, vid, outside=False, now=None) -> None:
    """This chat's newest card. `outside`: the turn that made it had read
    something from outside, so its words stay outside text."""
    if not isinstance(conversation_id, str) or not conversation_id or fetch(vid) is None:
        return
    with _LOCK:
        _BY_CHAT.pop(conversation_id, None)
        _BY_CHAT[conversation_id] = (vid, bool(outside), time.time() if now is None else now)
        while len(_BY_CHAT) > MAX_CHATS:
            _BY_CHAT.popitem(last=False)


def last(conversation_id, now=None) -> Optional[tuple]:
    """(card, outside) for this chat's newest card, or None."""
    if not isinstance(conversation_id, str) or not conversation_id:
        return None
    with _LOCK:
        row = _BY_CHAT.get(conversation_id)
    if row is None or (time.time() if now is None else now) - row[2] > CHANGE_SECONDS:
        return None
    card = fetch(row[0])
    return None if card is None else (card, row[1])


# --------------------------------------------------------------------------
#   The drawing rules (shared with both apps through tools/gen_visual_cases.py)
# --------------------------------------------------------------------------

def flow_rows(visual) -> dict:
    """Rows of a flowchart, top to bottom, and the order Next step walks.

    Starts: every node marked "start", then every node no arrow points into, in
    the order the nodes were written; if that is none, the first node. Each
    node's row is its shortest arrow-count from a start (arrows followed in the
    order they were written). A node no arrow reaches goes on one more row after
    the last, in written order. Inside a row, nodes keep their written order.
    The step order is the rows read top to bottom, left to right."""
    ids = [n["id"] for n in visual["nodes"]]
    shape = {n["id"]: n["shape"] for n in visual["nodes"]}
    has_in = {e["to"] for e in visual["edges"]}
    starts = [i for i in ids if shape[i] == "start"]
    starts += [i for i in ids if i not in has_in and i not in starts]
    if not starts:
        starts = ids[:1]
    row = {i: 0 for i in starts}
    queue = list(starts)
    while queue:
        a = queue.pop(0)
        for e in visual["edges"]:
            if e["from"] == a and e["to"] not in row:
                row[e["to"]] = row[a] + 1
                queue.append(e["to"])
    last = max(row.values()) if row else -1
    for i in ids:
        if i not in row:
            row[i] = last + 1
    rows = []
    for r in range(max(row.values()) + 1):
        rows.append([i for i in ids if row[i] == r])
    rows = [r for r in rows if r]
    return {"rows": rows, "order": [i for r in rows for i in r]}


def step_line(visual, node_id) -> str:
    """One step said in words: its text, then each labelled arrow out of it as
    "; <label>: <the step it goes to>" in the order the arrows were written. The
    step-through line and the list of all the steps both say this."""
    text = {n["id"]: n["text"] for n in visual["nodes"]}
    out = text[node_id]
    for e in visual["edges"]:
        if e["from"] == node_id and e.get("label"):
            out += f"; {e['label']}: {text[e['to']]}"
    return out


def chart_scale(visual) -> dict:
    """The value range a chart is drawn on: it always includes zero, so a bar's
    length is never a lie; a flat chart gets a range of one."""
    vals = [p["value"] for p in visual["points"]]
    lo, hi = min(0.0, min(vals)), max(0.0, max(vals))
    if hi == lo:
        hi = lo + 1.0
    return {"lo": lo, "hi": hi}


def value_words(value, unit="") -> str:
    """How a value is said: rounded to hundredths (half away from zero, worked in
    whole hundredths so every app gets the same digits), no trailing zeros, a
    comma between thousands, a plain minus (never on a zero), then the unit after
    a space."""
    cents = math.floor(abs(value) * 100 + 0.5)
    whole, frac = divmod(cents, 100)
    text = f"{whole:,}"
    if frac:
        text += "." + f"{frac:02d}".rstrip("0")
    if value < 0 and cents:
        text = "-" + text
    return f"{text} {unit}" if unit else text


# --------------------------------------------------------------------------
#   Export: a checked card -> a file's words
# --------------------------------------------------------------------------

#: What each type can be saved as, best first (the apps offer exactly these).
FORMATS = {
    "flashcards": ("page", "table", "text"),
    "chart": ("page", "picture", "table", "text"),
    "flowchart": ("page", "picture", "text"),
    "quiz": ("page", "table", "text"),
    "steps": ("page", "text"),
    "checklist": ("page", "table", "text"),
    "plan": ("page", "table", "text"),
}
FORMAT_WORDS = {"page": "Web page", "picture": "Picture (SVG)",
                "table": "Spreadsheet (CSV)", "text": "Plain text"}
_FILE = {"page": (".html", "text/html"), "picture": (".svg", "image/svg+xml"),
         "table": (".csv", "text/csv"), "text": (".txt", "text/plain")}
MODEL_NUMBERS = ("These numbers came from the model's answer, not from your own data. "
                 "Check them before you rely on them.")
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
             *(f"lpt{i}" for i in range(1, 10))}


def file_name(title: str, fmt: str) -> str:
    """A file name from the title: letters, numbers, spaces, - and _ only."""
    kept = "".join(c if c.isalnum() or c in " -_" else " " for c in title)
    base = " ".join(kept.split())[:40].strip(" -_")
    if not base or base.lower() in _RESERVED:
        base = "Atlas picture"
    return base + _FILE[fmt][0]


def _x(s) -> str:
    return escape(str(s), {'"': "&quot;", "'": "&#39;"})


def _n(v) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def _short(text: str, chars: int) -> str:
    if len(text) <= chars:
        return text
    return text[:max(1, chars - 1)].rstrip() + "\u2026"


_SVG_FONT = "font-family='Segoe UI, Roboto, sans-serif' fill='#1a1a1a'"


def _svg(width, height, body, title) -> str:
    return (f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' "
            f"viewBox='0 0 {width} {height}' role='img' aria-label='{_x(title)}'>\n"
            f"<rect width='{width}' height='{height}' fill='#ffffff'/>\n{body}</svg>\n")


def _wrap(text: str, chars: int) -> list:
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > chars:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return lines + ([line] if line else [])


def _chart_svg(v: dict) -> str:
    width, top, bottom, pad = 640, 56, 270, 16
    unit = v.get("unit", "")
    scale = chart_scale(v)
    lo, hi = scale["lo"], scale["hi"]

    def y(value):
        return bottom - ((value - lo) / (hi - lo)) * (bottom - top)

    out = [f"<text x='{pad}' y='28' font-size='20' font-weight='600' {_SVG_FONT}>"
           f"{_x(v['title'])}</text>\n",
           f"<line x1='0' x2='{width}' y1='{_n(y(0))}' y2='{_n(y(0))}' stroke='#888888'/>\n"]
    band = (width - 2 * pad) / len(v["points"])
    marks = [(pad + band * (i + 0.5), y(p["value"]), p) for i, p in enumerate(v["points"])]
    if v["kind"] == "line":
        line = " ".join(f"{_n(cx)},{_n(cy)}" for cx, cy, _ in marks)
        out.append(f"<polyline points='{line}' fill='none' stroke='#2563eb' stroke-width='2'/>\n")
    chars = max(3, int(band // 7))
    for cx, cy, p in marks:
        if v["kind"] == "bar":
            height = max(1.0, abs(y(0) - cy))
            out.append(f"<rect x='{_n(cx - band * 0.35)}' y='{_n(min(y(0), cy))}' "
                       f"width='{_n(band * 0.7)}' height='{_n(height)}' rx='3' fill='#2563eb'/>\n")
        else:
            out.append(f"<circle cx='{_n(cx)}' cy='{_n(cy)}' r='4' fill='#2563eb'/>\n")
        above = cy - 6 if p["value"] >= 0 else cy + 14
        out.append(f"<text x='{_n(cx)}' y='{_n(above)}' font-size='11' text-anchor='middle' "
                   f"{_SVG_FONT}>{_x(_short(value_words(p['value']), chars + 2))}</text>\n")
        out.append(f"<text x='{_n(cx)}' y='{bottom + 20}' font-size='11' text-anchor='middle' "
                   f"{_SVG_FONT}>{_x(_short(p['label'], chars))}</text>\n")
    foot = ([f"Values in {unit}."] if unit else []) + _wrap(MODEL_NUMBERS, 100)
    for i, line in enumerate(foot):
        out.append(f"<text x='{pad}' y='{bottom + 46 + 16 * i}' font-size='11' {_SVG_FONT}>"
                   f"{_x(line)}</text>\n")
    return _svg(width, bottom + 46 + 16 * len(foot), "".join(out), v["title"])


def _flow_svg(v: dict) -> str:
    """Boxes in rows, with every word of every step (wrapped, never cut)."""
    width, side, gap, line_h = 640, 40, 40, 15
    rows = flow_rows(v)["rows"]
    node = {n["id"]: n for n in v["nodes"]}
    inner = width - 2 * side
    pos, out, top = {}, [], 48
    for row_no, ids in enumerate(rows):
        slot = inner / len(ids)
        bw = min(200.0, slot - 12)
        chars = max(3, int((bw - 8) // 7))
        # A single word too long for its box is cut, so it never spills out.
        wrapped = {i: [_short(x, chars) for x in _wrap(node[i]["text"], chars)] for i in ids}
        bh = 16 + line_h * max(len(lines) for lines in wrapped.values())
        for n, i in enumerate(ids):
            cx = side + slot * (n + 0.5)
            pos[i] = (cx - bw / 2, top, bw, bh, cx, wrapped[i], row_no)
        top += bh + gap
    height = top - gap + 16
    for e in v["edges"]:
        a, b = pos[e["from"]], pos[e["to"]]
        if b[6] > a[6]:
            path = f"M{_n(a[4])} {_n(a[1] + a[3])} L{_n(b[4])} {_n(b[1])}"
            tip, tail = (b[4], b[1]), (a[4], a[1] + a[3])
            label_at, anchor = ((a[4] + b[4]) / 2 + 4, (a[1] + a[3] + b[1]) / 2), "start"
        else:
            # Back or sideways arrows go round the right-hand side.
            edge = width - 8
            y1, y2 = a[1] + a[3] / 2, b[1] + b[3] / 2
            path = (f"M{_n(a[0] + a[2])} {_n(y1)} L{edge} {_n(y1)} L{edge} {_n(y2)} "
                    f"L{_n(b[0] + b[2])} {_n(y2)}")
            tip, tail = (b[0] + b[2], y2), (edge, y2)
            label_at, anchor = (edge - 4, (y1 + y2) / 2), "end"
        dx, dy = tip[0] - tail[0], tip[1] - tail[1]
        length = math.hypot(dx, dy) or 1.0
        ux, uy = dx / length, dy / length
        bx, by = tip[0] - ux * 8, tip[1] - uy * 8
        head = (f"{_n(tip[0])},{_n(tip[1])} {_n(bx - uy * 5)},{_n(by + ux * 5)} "
                f"{_n(bx + uy * 5)},{_n(by - ux * 5)}")
        out.append(f"<path d='{path}' fill='none' stroke='#555555'/>\n"
                   f"<polygon points='{head}' fill='#555555'/>\n")
        if e.get("label"):
            out.append(f"<text x='{_n(label_at[0])}' y='{_n(label_at[1])}' font-size='11' "
                       f"text-anchor='{anchor}' {_SVG_FONT}>{_x(_short(e['label'], 24))}</text>\n")
    for i, (x, y, w, h, cx, lines, _row) in pos.items():
        shape = node[i]["shape"]
        if shape == "decision":
            c = 10
            points = [(x + c, y), (x + w - c, y), (x + w, y + h / 2), (x + w - c, y + h),
                      (x + c, y + h), (x, y + h / 2)]
            out.append("<polygon points='" + " ".join(f"{_n(a)},{_n(b)}" for a, b in points)
                       + "' fill='#fef3c7' stroke='#92400e'/>\n")
        else:
            rx = h / 2 if shape in ("start", "end") else 4
            out.append(f"<rect x='{_n(x)}' y='{_n(y)}' width='{_n(w)}' height='{_n(h)}' "
                       f"rx='{_n(min(rx, 16))}' fill='#eff6ff' stroke='#1d4ed8'/>\n")
        first = y + h / 2 - line_h * (len(lines) - 1) / 2 + 4
        for n, line in enumerate(lines):
            out.append(f"<text x='{_n(cx)}' y='{_n(first + line_h * n)}' font-size='12' "
                       f"text-anchor='middle' {_SVG_FONT}>{_x(line)}</text>\n")
    title = (f"<text x='16' y='28' font-size='20' font-weight='600' {_SVG_FONT}>"
             f"{_x(v['title'])}</text>\n")
    return _svg(width, int(math.ceil(height)), title + "".join(out), v["title"])


def _picture(v: dict) -> str:
    return _chart_svg(v) if v["type"] == "chart" else _flow_svg(v)


def _page_body(v: dict) -> str:
    t = v["type"]
    if t == "flashcards":
        rows = "".join(f"<tr><td>{_x(c['front'])}</td><td>{_x(c['back'])}</td></tr>"
                       for c in v["cards"])
        return f"<table><tr><th>Front</th><th>Back</th></tr>{rows}</table>"
    if t == "chart":
        unit = v.get("unit", "")
        rows = "".join(f"<tr><td>{_x(p['label'])}</td>"
                       f"<td>{_x(value_words(p['value'], unit))}</td></tr>" for p in v["points"])
        return (f"{_picture(v)}<table><tr><th>Label</th><th>Value</th></tr>{rows}</table>"
                f"<p>{_x(MODEL_NUMBERS)}</p>")
    if t == "flowchart":
        items = "".join(f"<li>{_x(step_line(v, i))}</li>" for i in flow_rows(v)["order"])
        return f"{_picture(v)}<h2>All the steps</h2><ol>{items}</ol>"
    if t == "quiz":
        asked, answers = [], []
        for q in v["questions"]:
            choices = "".join(f"<li>{_x(c)}</li>" for c in q["choices"])
            asked.append(f"<li><p>{_x(q['question'])}</p><ol type='a'>{choices}</ol></li>")
            why = f" {_x(q['explain'])}" if q.get("explain") else ""
            answers.append(f"<li>{_x(q['choices'][q['answer']])}.{why}</li>")
        return (f"<ol>{''.join(asked)}</ol><details><summary>Show the answers</summary>"
                f"<ol>{''.join(answers)}</ol></details>")
    if t == "checklist":
        rows = "".join(f"<tr><td>\u2610</td><td>{_x(i['text'])}</td>"
                       f"<td>{_x(i.get('detail', ''))}</td></tr>" for i in v["items"])
        return f"<table><tr><th>Done</th><th>Item</th><th>Note</th></tr>{rows}</table>"
    if t == "plan":
        rows = "".join(f"<tr><td>{_x(i['when'])}</td><td>{_x(i['text'])}</td>"
                       f"<td>{_x(i.get('detail', ''))}</td></tr>" for i in v["items"])
        return f"<table><tr><th>When</th><th>What</th><th>Note</th></tr>{rows}</table>"
    items = "".join(f"<li><p>{_x(s['text'])}</p>"
                    + (f"<p>{_x(s['detail'])}</p>" if s.get("detail") else "") + "</li>"
                    for s in v["steps"])
    return f"<ol>{items}</ol>"


def _page(v: dict) -> str:
    return ("<!doctype html>\n<html lang='en'><head><meta charset='utf-8'>\n"
            "<meta http-equiv='Content-Security-Policy' "
            "content=\"default-src 'none'; style-src 'unsafe-inline'\">\n"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>\n"
            f"<title>{_x(v['title'])}</title>\n"
            "<style>body{font-family:Segoe UI,Roboto,sans-serif;max-width:44rem;margin:2rem auto;"
            "padding:0 1rem;color:#1a1a1a;background:#fff}table{border-collapse:collapse;"
            "width:100%;margin:1rem 0}td,th{border:1px solid #ccc;padding:.4rem .6rem;"
            "text-align:left;vertical-align:top}svg{max-width:100%;height:auto}"
            "li{margin:.4rem 0}</style></head>\n"
            f"<body><h1>{_x(v['title'])}</h1>\n{_page_body(v)}\n</body></html>\n")


def _cell(value) -> str:
    """A spreadsheet must never read a cell of words as a formula."""
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def _table(v: dict) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    t = v["type"]
    if t == "flashcards":
        # No header row: card apps (Anki and others) would read it as a card.
        for c in v["cards"]:
            w.writerow([_cell(c["front"]), _cell(c["back"])])
    elif t == "chart":
        unit = v.get("unit", "")
        w.writerow(["Label", _cell(f"Value ({unit})" if unit else "Value")])
        for p in v["points"]:
            value = p["value"]
            w.writerow([_cell(p["label"]), int(value) if value == int(value) else value])
    elif t == "checklist":
        w.writerow(["Item", "Note"])
        for i in v["items"]:
            w.writerow([_cell(i["text"]), _cell(i.get("detail", ""))])
    elif t == "plan":
        w.writerow(["When", "What", "Note"])
        for i in v["items"]:
            w.writerow([_cell(i["when"]), _cell(i["text"]), _cell(i.get("detail", ""))])
    else:
        w.writerow(["Question", *(f"Choice {i + 1}" for i in range(MAX_CHOICES)),
                    "Right answer", "Why"])
        for q in v["questions"]:
            choices = [_cell(c) for c in q["choices"]]
            choices += [""] * (MAX_CHOICES - len(choices))
            w.writerow([_cell(q["question"]), *choices, _cell(q["choices"][q["answer"]]),
                        _cell(q.get("explain", ""))])
    return "\ufeff" + out.getvalue()


def _text(v: dict) -> str:
    t = v["type"]
    lines = [v["title"], ""]
    if t == "flashcards":
        for i, c in enumerate(v["cards"], 1):
            lines += [f"{i}. {c['front']}", f"   {c['back']}"]
    elif t == "chart":
        unit = v.get("unit", "")
        lines += [f"{p['label']}: {value_words(p['value'], unit)}" for p in v["points"]]
        lines += ["", MODEL_NUMBERS]
    elif t == "flowchart":
        lines += [f"{i}. {step_line(v, n)}" for i, n in enumerate(flow_rows(v)["order"], 1)]
    elif t == "quiz":
        for i, q in enumerate(v["questions"], 1):
            lines.append(f"{i}. {q['question']}")
            lines += [f"   {'abcd'[j]}) {c}" for j, c in enumerate(q["choices"])]
        lines += ["", "Answers"]
        for i, q in enumerate(v["questions"], 1):
            why = f" {q['explain']}" if q.get("explain") else ""
            lines.append(f"{i}. {'abcd'[q['answer']]}) {q['choices'][q['answer']]}{why}")
    elif t in ("checklist", "plan"):
        for i in v["items"]:
            lines.append(f"{i['when']}: {i['text']}" if t == "plan" else f"[ ] {i['text']}")
            if i.get("detail"):
                lines.append(f"    {i['detail']}")
    else:
        for i, s in enumerate(v["steps"], 1):
            lines.append(f"{i}. {s['text']}")
            if s.get("detail"):
                lines.append(f"   {s['detail']}")
    return "\n".join(lines) + "\n"


def export(visual, fmt) -> dict:
    """{"filename", "mime", "text"} for a card in one format. The card is checked
    again from scratch. Raises Refused."""
    v = validate(visual)
    if fmt not in FORMATS[v["type"]]:
        raise Refused("that picture cannot be saved that way")
    text = {"page": _page, "picture": _picture, "table": _table, "text": _text}[fmt](v)
    return {"filename": file_name(v["title"], fmt), "mime": _FILE[fmt][1], "text": text}


# --------------------------------------------------------------------------
#   GET /api/chat/visual?id=   and   POST /api/chat/visual/export
# --------------------------------------------------------------------------

def handle_get(query: str) -> tuple:
    try:
        vid = (parse_qs(query or "").get("id") or [""])[0]
    except ValueError:
        vid = ""
    visual = fetch(vid)
    if visual is None:
        return 404, {"ok": False, "error": "gone", "message": GONE}
    return 200, {"ok": True, "visual": visual, "description": describe(visual),
                 "formats": list(FORMATS[visual["type"]])}


def handle_post(body) -> tuple:
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "need a JSON object"}
    try:
        out = export(body.get("visual"), body.get("format"))
    except Refused as exc:
        return 400, {"ok": False, "error": str(exc)}
    except TypeError:
        return 400, {"ok": False, "error": "that is not a picture Atlas made"}
    return 200, {"ok": True, **out}


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `do_GET` and `do_POST` so the two routes above are answered here,
    after the server's own origin and token checks; every other request goes
    straight to the original. jarvis_brain_reads.py calls this, the way it
    installs the widget routes, so no new patch is needed."""
    if handler_cls.__dict__.get("_jarvis_visuals_on"):
        return "  visuals    Picture cards (already on)"
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:                                    # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        parsed = urlsplit(str(getattr(self, "path", "") or ""))
        if parsed.path.rstrip("/") != FETCH_PATH:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get(parsed.query)
        except Exception as exc:                             # noqa: BLE001
            code, out = 500, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != EXPORT_PATH:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            raw = read_body(self) or b"{}"
            body = json.loads(raw) if len(raw) <= 4 * MAX_RAW else None
            code, out = handle_post(body)
        except ValueError:
            code, out = 400, {"ok": False, "error": "need a JSON object"}
        except Exception as exc:                             # noqa: BLE001
            code, out = 500, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    handler_cls.do_GET, handler_cls.do_POST = do_GET, do_POST
    handler_cls._jarvis_visuals_on = True
    return "  visuals    Picture cards in chat, and saving them: on"
