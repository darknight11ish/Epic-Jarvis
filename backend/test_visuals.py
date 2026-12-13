"""jarvis_visuals.py: the menu and checker for visual cards. No model, no network.

    python3 backend/test_visuals.py
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_visuals.py")
import jarvis_visuals as V  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def refused(obj_or_raw):
    try:
        V.parse_model(obj_or_raw if isinstance(obj_or_raw, str) else json.dumps(obj_or_raw))
    except V.Refused as e:
        return str(e)
    return None


FC = {"type": "flashcards", "title": "Spanish", "cards": [{"front": "hablar", "back": "to speak"}]}
CH = {"type": "chart", "title": "Sleep", "kind": "bar", "unit": "hours",
      "points": [{"label": "Mon", "value": 7.5}, {"label": "Tue", "value": 6}]}
FL = {"type": "flowchart", "title": "Router",
      "nodes": [{"id": "n1", "text": "Unplug", "shape": "start"}, {"id": "n2", "text": "Light on?", "shape": "decision"}],
      "edges": [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n1", "label": "no"}]}

# the switch is off unless a real True
check("off by default", V.enabled() is False and V.enabled({}) is False)
check("on only for a real true", V.enabled({"visuals": {"enabled": True}}) is True
      and V.enabled({"visuals": {"enabled": "true"}}) is False
      and V.enabled({"visuals": {"enabled": 1}}) is False)

# the three first types pass and are rebuilt
for name, o in (("flashcards", FC), ("chart", CH), ("flowchart", FL)):
    v = V.parse_model(json.dumps(o))
    check(f"{name} is accepted", v["type"] == name and V.describe(v))
check("flowchart shape defaults to step",
      V.validate({**FL, "nodes": [{"id": "n1", "text": "a"}], "edges": []})["nodes"][0]["shape"] == "step")

# nothing off the menu
check("unknown type refused", refused({**FC, "type": "html"}))
check("unknown top key refused", refused({**FC, "color": "red"}))
check("unknown card key refused", refused({**FC, "cards": [{"front": "a", "back": "b", "style": "x"}]}))
check("missing key refused", refused({"type": "flashcards", "title": "x"}))
check("script characters stripped", V.validate({**FC, "title": "a<script>{x}`b\\"})["title"] == "ascriptxb")
check("web address refused", refused({**FC, "cards": [{"front": "see https://evil.test", "back": "b"}]}))
check("bare domain refused", refused({**FC, "title": "go to evil.com"}))
check("javascript: refused", refused({**FC, "title": "javascript:alert(1)"}))
check("control chars removed", V.validate({**FC, "title": "a‮b​c\x00d"})["title"] == "abcd")
check("empty text refused", refused({**FC, "title": "   "}))
check("repeated key refused", refused('{"type":"flashcards","type":"chart","title":"a","cards":[]}'))
check("NaN refused", refused('{"type":"chart","title":"a","kind":"bar","points":[{"label":"a","value":NaN}]}'))
check("Infinity refused", refused('{"type":"chart","title":"a","kind":"bar","points":[{"label":"a","value":Infinity}]}'))
check("huge number refused", refused({**CH, "points": [{"label": "a", "value": 1e12}]}))
check("bool is not a number", refused({**CH, "points": [{"label": "a", "value": True}]}))
check("not JSON refused", refused("<html>"))
check("too long refused", refused("x" * (V.MAX_RAW + 1)))
check("deep nesting refused", refused("[" * 5000))
check("not an object refused", refused("[1]"))

# size limits
check("21 cards refused", refused({**FC, "cards": [{"front": "a", "back": "b"}] * 21}))
check("0 cards refused", refused({**FC, "cards": []}))
check("13 bars refused", refused({**CH, "points": [{"label": "a", "value": 1}] * 13}))
check("24 line points ok", refused({**CH, "kind": "line", "points": [{"label": "a", "value": 1}] * 24}) is None)
check("25 line points refused", refused({**CH, "kind": "line", "points": [{"label": "a", "value": 1}] * 25}))
check("bad chart kind refused", refused({**CH, "kind": "pie"}))
check("long text is cut, not passed", len(V.validate({**FC, "title": "a" * 100})["title"]) == V.MAX_TITLE)

# flowchart rules
nodes = [{"id": "n1", "text": "a"}, {"id": "n2", "text": "b"}]
check("edge to missing node refused", refused({**FL, "edges": [{"from": "n1", "to": "n9"}]}))
check("self loop refused", refused({**FL, "edges": [{"from": "n1", "to": "n1"}]}))
check("duplicate node refused", refused({**FL, "nodes": [nodes[0], nodes[0]], "edges": []}))
check("duplicate edge refused", refused({**FL, "nodes": nodes, "edges": [{"from": "n1", "to": "n2"}] * 2}))
check("bad node id refused", refused({**FL, "nodes": [{"id": "x; drop", "text": "a"}], "edges": []}))
check("bad shape refused", refused({**FL, "nodes": [{"id": "n1", "text": "a", "shape": "star"}], "edges": []}))
check("13 nodes refused", refused({**FL, "nodes": [{"id": f"n{i}", "text": "a"} for i in range(13)], "edges": []}))
check("21 edges refused", refused({**FL, "nodes": [{"id": f"n{i}", "text": "a"} for i in range(1, 6)],
                                 "edges": [{"from": "n1", "to": "n2"}] * 21}))
check("a cycle with no start refused", refused({**FL, "nodes": [{"id": "n1", "text": "a"}, {"id": "n2", "text": "b"}],
                                               "edges": [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n1"}]}))

check("one step is said as one step",
      V.describe(V.validate({**FL, "nodes": [{"id": "n1", "text": "a"}], "edges": []})).endswith("1 step"))

# quiz (step 2 of the visuals plan): multiple choice, the answer is a choice number
QZ = {"type": "quiz", "title": "Capitals",
      "questions": [{"question": "Capital of France?", "choices": ["Lyon", "Paris", "Nice"],
                     "answer": 1, "explain": "Since 987."}]}
q = V.parse_model(json.dumps(QZ))
check("quiz is accepted", q["type"] == "quiz" and q["questions"][0]["answer"] == 1
      and q["questions"][0]["choices"] == ["Lyon", "Paris", "Nice"] and V.describe(q))
check("quiz explain is optional", "explain" not in V.validate(
    {**QZ, "questions": [{"question": "a?", "choices": ["x", "y"], "answer": 0}]})["questions"][0])
check("empty explain is dropped", "explain" not in V.validate(
    {**QZ, "questions": [{"question": "a?", "choices": ["x", "y"], "answer": 0, "explain": "  "}]})["questions"][0])
qq = dict(QZ["questions"][0])
check("quiz with one choice refused", refused({**QZ, "questions": [{**qq, "choices": ["x"], "answer": 0}]}))
check("quiz with five choices refused", refused({**QZ, "questions": [{**qq, "choices": list("abcde"), "answer": 0}]}))
check("quiz with the same choice twice refused",
      refused({**QZ, "questions": [{**qq, "choices": ["Paris", "paris "], "answer": 0}]}))
check("quiz answer past the last choice refused", refused({**QZ, "questions": [{**qq, "answer": 3}]}))
check("quiz negative answer refused", refused({**QZ, "questions": [{**qq, "answer": -1}]}))
check("quiz answer true refused", refused({**QZ, "questions": [{**qq, "answer": True}]}))
check("quiz answer as text refused", refused({**QZ, "questions": [{**qq, "answer": "Paris"}]}))
check("quiz answer 1.0 refused", refused('{"type":"quiz","title":"a","questions":[{"question":"q?",'
                                         '"choices":["x","y"],"answer":1.0}]}'))
check("quiz unknown key refused", refused({**QZ, "questions": [{**qq, "points": 5}]}))
check("quiz missing answer refused", refused({**QZ, "questions": [{"question": "a?", "choices": ["x", "y"]}]}))
check("quiz choice that is not text refused", refused({**QZ, "questions": [{**qq, "choices": [1, 2], "answer": 0}]}))
check("quiz choice with a web address refused",
      refused({**QZ, "questions": [{**qq, "choices": ["x", "go to evil.com"], "answer": 0}]}))
check("quiz with no questions refused", refused({**QZ, "questions": []}))
check("11 questions refused", refused({**QZ, "questions": [qq] * 11}))
check("10 questions ok", refused({**QZ, "questions": [qq] * 10}) is None)
check("quiz text is cleaned", V.validate({**QZ, "questions": [{**qq, "question": "<b>Capital</b>?"}]})
      ["questions"][0]["question"] == "bCapital/b?")

# steps (a step-by-step guide): two to twelve steps, each a line and an optional detail
ST = {"type": "steps", "title": "Tea",
      "steps": [{"text": "Boil the water"}, {"text": "Steep the tea", "detail": "Three to five minutes."}]}
st = V.parse_model(json.dumps(ST))
check("steps is accepted", st["type"] == "steps" and len(st["steps"]) == 2
      and st["steps"][1]["detail"] == "Three to five minutes." and "detail" not in st["steps"][0]
      and V.describe(st))
check("one step refused", refused({**ST, "steps": [{"text": "a"}]}))
check("13 steps refused", refused({**ST, "steps": [{"text": "a"}] * 13}))
check("12 steps ok", refused({**ST, "steps": [{"text": "a"}] * 12}) is None)
check("empty step refused", refused({**ST, "steps": [{"text": " "}, {"text": "b"}]}))
check("unknown step key refused", refused({**ST, "steps": [{"text": "a", "image": "x"}, {"text": "b"}]}))
check("step with a web address refused",
      refused({**ST, "steps": [{"text": "open https://x.test"}, {"text": "b"}]}))
check("a step that is not an object refused", refused({**ST, "steps": ["a", "b"]}))
check("the menu lists the five types", V.TYPES == ("flashcards", "chart", "flowchart", "quiz", "steps"))

# both apps draw from ONE contract written from this module (slices 2 and 3)
import subprocess  # noqa: E402
r = subprocess.run([sys.executable, "-B", str(HERE.parent / "tools" / "gen_visual_cases.py"), "--check"],
                   capture_output=True, text=True)
check("tools/gen_visual_cases.py --check: both apps' visual-cards-cases.json are current "
      "(python3 tools/gen_visual_cases.py)", r.returncode == 0, r.stdout + r.stderr)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
