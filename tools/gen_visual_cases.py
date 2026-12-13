#!/usr/bin/env python3
"""Writes the visual-cards contract both apps read (the owner's choice of
2026-12-08; backend jarvis_visuals.py; slices 2 and 3 of 3, the drawing):

    jarvis-desktop/tests/fixtures/visual-cards-cases.json
    jarvis-client/app/src/test/resources/contract/visual-cards-cases.json

    python3 tools/gen_visual_cases.py            # write both
    python3 tools/gen_visual_cases.py --check    # compare only

ONE source for:
  * the menu and its limits, read from jarvis_visuals.py itself (not typed again),
    so an app can never accept a type, key or size the PC's checker would not;
  * descriptions the PC ACCEPTS, each with the checked description the checker
    rebuilt and its one plain sentence (`describe`) - both apps must draw exactly
    that and re-check it unchanged;
  * descriptions the PC REFUSES - both apps must refuse every one of them too,
    so a description that reached an app some other way is still left out;
  * the words both apps show, word for word (the desktop's visual-card.js and the
    phone's VisualCards.kt are held to them by visual-card.mjs and
    VisualCardsTest.kt);
  * worked examples of the four small drawing rules both apps run: where a
    flowchart's steps go (rows, and the order "Next step" walks them), how one
    step is said in words, the value scale a chart is drawn on, and how a value
    is said.

The apps check again what the PC already checked. That is not distrust of the
PC; it is the same rule the widgets keep (tools/gen_widget_cases.py): an app
draws only what was compiled into it, and anything else is left out with the
UNREADABLE line instead of being guessed at.

Keys are only ever added.
"""
import importlib.util
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODULE = ROOT / "backend" / "jarvis_visuals.py"

DESKTOP = ROOT / "jarvis-desktop" / "tests" / "fixtures" / "visual-cards-cases.json"
PHONE = (ROOT / "jarvis-client" / "app" / "src" / "test" / "resources" / "contract"
         / "visual-cards-cases.json")
COPIES = (DESKTOP, PHONE)


def _load():
    """jarvis_visuals.py is standard library only, so it is imported straight from
    the file - not through _where.py, which would test the live install."""
    spec = importlib.util.spec_from_file_location("jarvis_visuals_for_cases", MODULE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


V = _load()

ABOUT = ("Visual cards (the owner's choice of 2026-12-08): the menu and limits of the PC's "
         "checker (backend/jarvis_visuals.py), descriptions it accepts with the checked "
         "description it rebuilds, descriptions it refuses, the words both apps show, and "
         "worked examples of the four drawing rules (flowchart rows and step order, how a "
         "step is said, the chart's value scale, how a value is said). Written by tools/gen_visual_cases.py: "
         "the desktop's visual-card.js and the phone's VisualCards.kt are tested against it.")

WORDS = {
    "card_of": "Card {n} of {total}",
    "front": "Front",
    "back": "Back",
    "turn_over": "Turn over",
    "previous_card": "Previous card",
    "next_card": "Next card",
    "step_of": "Step {n} of {total}",
    "previous_step": "Previous step",
    "next_step": "Next step",
    "all_steps": "All the steps",
    "table_caption": "The numbers in this chart",
    "table_label": "Label",
    "table_value": "Value",
    "tap_a_bar": "Tap a bar to see its value.",
    "tap_a_point": "Tap a point to see its value.",
    "model_numbers": ("These numbers came from the model's answer, not from your own data. "
                      "Check them before you rely on them."),
    "unreadable": "This picture could not be drawn, so it was left out.",
}

# ── The three drawing rules, in Python, so the worked examples have ONE author ──


def flow_rows(visual):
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


def step_line(visual, node_id):
    """One step said in words: its text, then each labelled arrow out of it as
    "; <label>: <the step it goes to>" in the order the arrows were written. The
    step-through line and the list of all the steps both say this."""
    text = {n["id"]: n["text"] for n in visual["nodes"]}
    out = text[node_id]
    for e in visual["edges"]:
        if e["from"] == node_id and e.get("label"):
            out += f"; {e['label']}: {text[e['to']]}"
    return out


def chart_scale(visual):
    """The value range a chart is drawn on: it always includes zero, so a bar's
    length is never a lie; a flat chart gets a range of one."""
    vals = [p["value"] for p in visual["points"]]
    lo, hi = min(0.0, min(vals)), max(0.0, max(vals))
    if hi == lo:
        hi = lo + 1.0
    return {"lo": lo, "hi": hi}


def value_words(value, unit=""):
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


# ── The cases ──────────────────────────────────────────────────────────────

FC = {"type": "flashcards", "title": "Spanish verbs",
      "cards": [{"front": "hablar", "back": "to speak"}, {"front": "comer", "back": "to eat"},
                {"front": "vivir", "back": "to live"}]}
BAR = {"type": "chart", "title": "Sleep this week", "kind": "bar", "unit": "hours",
       "points": [{"label": "Mon", "value": 7.5}, {"label": "Tue", "value": 6},
                  {"label": "Wed", "value": 8.25}]}
LINE = {"type": "chart", "title": "Savings", "kind": "line",
        "points": [{"label": "Jan", "value": -120}, {"label": "Feb", "value": 40.5},
                   {"label": "Mar", "value": 1250}, {"label": "Apr", "value": 980}]}
FLAT = {"type": "chart", "title": "No change", "kind": "bar", "unit": "",
        "points": [{"label": "a", "value": 0}, {"label": "b", "value": 0}]}
FLOW = {"type": "flowchart", "title": "Reset the router",
        "nodes": [{"id": "n1", "text": "Unplug it", "shape": "start"},
                  {"id": "n2", "text": "Wait ten seconds"},
                  {"id": "n3", "text": "Light on?", "shape": "decision"},
                  {"id": "n4", "text": "Call the provider"},
                  {"id": "n5", "text": "Done", "shape": "end"}],
        "edges": [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n3"},
                  {"from": "n3", "to": "n5", "label": "yes"},
                  {"from": "n3", "to": "n4", "label": "no"},
                  {"from": "n4", "to": "n1", "label": "try again"}]}
BRANCHY = {"type": "flowchart", "title": "Two ways in",
           "nodes": [{"id": "n1", "text": "Phone"}, {"id": "n2", "text": "Desktop"},
                     {"id": "n3", "text": "Ask Atlas"}, {"id": "n7", "text": "On its own"},
                     {"id": "n8", "text": "Loop a"}, {"id": "n9", "text": "Loop b"}],
           "edges": [{"from": "n1", "to": "n3"}, {"from": "n2", "to": "n3"},
                     {"from": "n8", "to": "n9"}, {"from": "n9", "to": "n8"}]}
ONE = {"type": "flowchart", "title": "Just one", "nodes": [{"id": "n1", "text": "Breathe"}], "edges": []}
CLEANED = {"type": "flashcards", "title": "  a<b>  title  with\tspaces  ",
           "cards": [{"front": "x" * 200, "back": "line one\nline two"}]}

ACCEPTED = (("flashcards", FC), ("bar chart", BAR), ("line chart with a negative", LINE),
            ("flat chart", FLAT), ("flowchart with a loop back", FLOW),
            ("flowchart with two starts and a loop nothing reaches", BRANCHY),
            ("one-step flowchart", ONE), ("text the checker cleans and cuts", CLEANED))

REFUSED = (
    ("an unknown type", {**FC, "type": "html"}),
    ("an unknown top key", {**FC, "color": "red"}),
    ("an unknown card key", {**FC, "cards": [{"front": "a", "back": "b", "style": "x"}]}),
    ("a missing key", {"type": "flashcards", "title": "x"}),
    ("a web address", {**FC, "cards": [{"front": "see https://evil.test", "back": "b"}]}),
    ("a bare domain", {**FC, "title": "go to evil.com"}),
    ("javascript:", {**FC, "title": "javascript:alert(1)"}),
    ("an empty title", {**FC, "title": "   "}),
    ("a huge number", {**BAR, "points": [{"label": "a", "value": 1e12}]}),
    ("a true for a number", {**BAR, "points": [{"label": "a", "value": True}]}),
    ("a number as text", {**BAR, "points": [{"label": "a", "value": "7"}]}),
    ("no cards", {**FC, "cards": []}),
    ("21 cards", {**FC, "cards": [{"front": "a", "back": "b"}] * 21}),
    ("13 bars", {**BAR, "points": [{"label": "a", "value": 1}] * 13}),
    ("25 line points", {**LINE, "points": [{"label": "a", "value": 1}] * 25}),
    ("a pie chart", {**BAR, "kind": "pie"}),
    ("an edge to a missing step", {**FLOW, "edges": [{"from": "n1", "to": "n9"}]}),
    ("an edge to its own step", {**FLOW, "edges": [{"from": "n1", "to": "n1"}]}),
    ("a step twice", {**ONE, "nodes": [ONE["nodes"][0], ONE["nodes"][0]]}),
    ("an edge twice", {**FLOW, "edges": [{"from": "n1", "to": "n2"}] * 2}),
    ("a bad step id", {**ONE, "nodes": [{"id": "x; drop", "text": "a"}]}),
    ("a shape not on the menu", {**ONE, "nodes": [{"id": "n1", "text": "a", "shape": "star"}]}),
    ("13 steps", {**ONE, "nodes": [{"id": f"n{i}", "text": "a"} for i in range(13)]}),
    ("a loop with nowhere to start",
     {**ONE, "nodes": [{"id": "n1", "text": "a"}, {"id": "n2", "text": "b"}],
      "edges": [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n1"}]}),
    ("not an object", [1]),
)

VALUE_EXAMPLES = ((7.5, "hours"), (6, "hours"), (8.25, ""), (-120, ""), (1250, "steps"),
                  (1234567.891, ""), (0.004, ""), (-0.001, "kg"), (1000000000, ""), (0.1, "%"),
                  (-2.5, ""), (0.125, ""), (99.999, ""))


def render() -> str:
    accepted = []
    for name, obj in ACCEPTED:
        checked = V.parse_model(json.dumps(obj))
        row = {"name": name, "input": obj, "checked": checked, "describe": V.describe(checked)}
        if checked["type"] == "flowchart":
            row["flow"] = flow_rows(checked)
            row["step_lines"] = {n["id"]: step_line(checked, n["id"]) for n in checked["nodes"]}
        if checked["type"] == "chart":
            row["scale"] = chart_scale(checked)
            row["value_words"] = [value_words(p["value"], checked.get("unit", ""))
                                  for p in checked["points"]]
        accepted.append(row)
    refused = []
    for name, obj in REFUSED:
        try:
            V.validate(obj)
        except V.Refused as exc:
            refused.append({"name": name, "input": obj, "why": str(exc)})
        else:
            raise SystemExit(f"the PC's checker accepted the refused case {name!r}")
    data = {
        "about": ABOUT,
        "menu": {
            "types": list(V.TYPES),
            "chart_kinds": list(V.CHART_KINDS),
            "shapes": list(V.SHAPES),
            "top_keys": {k: list(v) for k, v in V.TOP_KEYS.items()},
            "required": {k: list(v) for k, v in V.REQUIRED.items()},
            "limits": {
                "title": V.MAX_TITLE, "text": V.MAX_TEXT, "front": V.MAX_FRONT,
                "back": V.MAX_BACK, "unit": V.MAX_UNIT, "cards": V.MAX_CARDS,
                "points_bar": V.MAX_POINTS_BAR, "points_line": V.MAX_POINTS_LINE,
                "nodes": V.MAX_NODES, "edges": V.MAX_EDGES, "value": V.MAX_VALUE,
            },
        },
        "words": WORDS,
        "accepted": accepted,
        "refused": refused,
        "value_words": [{"value": v, "unit": u, "words": value_words(v, u)}
                        for v, u in VALUE_EXAMPLES],
    }
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def main(argv) -> int:
    text = render()
    if "--check" in argv:
        stale = []
        for path in COPIES:
            have = path.read_text(encoding="utf-8") if path.is_file() else ""
            if have.replace("\r\n", "\n") != text:
                stale.append(path)
        for path in stale:
            print(f"{path.relative_to(ROOT)} is out of date: run python3 tools/gen_visual_cases.py")
        if stale:
            return 1
        print("visual-cards-cases.json matches the producer (desktop and phone copies).")
        return 0
    for path in COPIES:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
