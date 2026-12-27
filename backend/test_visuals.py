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

# the file-only off switch: on unless [visuals] enabled is there and not True
# (the owner's switch is the show_visual row under "What asks first")
check("on with nothing said", V.enabled() is True and V.enabled({}) is True)
check("off only when the file says so", V.enabled({"visuals": {"enabled": False}}) is False
      and V.enabled({"visuals": {"enabled": "true"}}) is False
      and V.enabled({"visuals": {"enabled": True}}) is True)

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
check("the menu lists the seven types",
      V.TYPES == ("flashcards", "chart", "flowchart", "quiz", "steps", "checklist", "plan"))

# checklist and plan (2026-12-26): lists and day plans as tappable cards
CL = {"type": "checklist", "title": "Packing",
      "items": [{"text": "Passport"}, {"text": "Charger", "detail": "The white one."}]}
PL = {"type": "plan", "title": "Saturday",
      "items": [{"when": "9:00", "text": "Gym"}, {"when": "Afternoon", "text": "=HYPERLINK(1)"}]}
cl, pl = V.validate(CL), V.validate(PL)
check("a checklist is accepted", len(cl["items"]) == 2 and "when" not in cl["items"][0]
      and V.describe(cl) == "Packing: a checklist of 2 items")
check("a plan is accepted", pl["items"][0]["when"] == "9:00"
      and V.describe(pl) == "Saturday: a plan of 2 items")
check("a plan item needs a when", refused({**PL, "items": [{"text": "Gym"}]}))
check("a checklist item takes no when", refused({**CL, "items": [{"text": "a", "when": "9"}]}))
check("no items refused", refused({**CL, "items": []}))
check("21 items refused", refused({**CL, "items": [{"text": "a"}] * 21}))
check("20 items ok", refused({**CL, "items": [{"text": "a"}] * 20}) is None)
check("a web address in an item refused", refused({**CL, "items": [{"text": "see https://x.test"}]}))
for v in (cl, pl):
    check(f"{v['type']} saves as page, spreadsheet and text",
          V.FORMATS[v["type"]] == ("page", "table", "text")
          and all(V.export(v, f)["text"] for f in V.FORMATS[v["type"]]))
check("a plan's spreadsheet cannot start a formula",
      "'=HYPERLINK(1)" in V.export(pl, "table")["text"])
check("a checklist's text has empty boxes", "[ ] Passport" in V.export(cl, "text")["text"])
check("a small model's args with a list as text are read",
      V.from_tool_args({"type": "checklist", "title": "x", "items": '[{"text": "a"}]',
                        "steps": [], "cards": ""})["items"] == [{"text": "a"}])

# --------------------------------------------------------------------------
# Connected to chat, and saving (2026-12-26)
# --------------------------------------------------------------------------
import csv  # noqa: E402
import io  # noqa: E402
import xml.dom.minidom  # noqa: E402

cases = json.loads((HERE.parent / "jarvis-desktop" / "tests" / "fixtures"
                    / "visual-cards-cases.json").read_text(encoding="utf-8"))
made = 0
for case in cases["accepted"]:
    v = case["checked"]
    for fmt in V.FORMATS[v["type"]]:
        out = V.export(v, fmt)
        made += 1
        assert out["text"].strip() and out["filename"].endswith((".html", ".svg", ".csv", ".txt"))
        if fmt == "picture":
            xml.dom.minidom.parseString(out["text"])
        if fmt == "page":
            assert "<script" not in out["text"] and "default-src 'none'" in out["text"]
check("every accepted card exports in every format it offers", made >= 30, str(made))
check("an arrow that is not a node's name is a plain refusal, not a crash",
      V.handle_post({"visual": {**FL, "edges": [{"from": ["n1"], "to": "n2"}]},
                     "format": "page"})[0] == 400)
check("a format the type does not offer is refused",
      all(V.handle_post({"visual": FC, "format": f})[0] == 400 for f in ("picture", "pdf", None, 3)))
bad = {**FC, "cards": [{"front": "<script>", "back": "x", "extra": 1}]}
check("export checks the card again", V.handle_post({"visual": bad, "format": "page"})[0] == 400
      and V.handle_post({"visual": None, "format": "page"})[0] == 400
      and V.handle_post(None)[0] == 400)
formula = {"type": "flashcards", "title": "a & \"b\"", "cards": [{"front": "=1+1", "back": "@x"}]}
rows = list(csv.reader(io.StringIO(V.export(formula, "table")["text"].lstrip("\ufeff"))))
check("a spreadsheet cell cannot be a formula, and flashcards get no header row",
      rows == [["'=1+1", "'@x"]], repr(rows))
neg = {"type": "chart", "title": "Money", "kind": "line", "unit": "$",
       "points": [{"label": "Jan", "value": -120}, {"label": "Feb", "value": 40.5}]}
rows = list(csv.reader(io.StringIO(V.export(neg, "table")["text"].lstrip("\ufeff"))))
check("a number stays a number in the spreadsheet",
      rows == [["Label", "Value ($)"], ["Jan", "-120"], ["Feb", "40.5"]], repr(rows))
check("the file name is safe", V.file_name('a/b:c*?"<>|..', "page") == "a b c.html"
      and V.file_name("CON", "text") == "Atlas picture.txt"
      and V.file_name("***", "table") == "Atlas picture.csv")

# the model's arguments: empty fields of other types dropped, a list as text read
got = V.from_tool_args({**FC, "points": [], "unit": "", "cards": json.dumps(FC["cards"])})
check("tool arguments are tidied and then checked", got == V.validate(FC), repr(got))
check("...and {visual: {...}} is read", V.from_tool_args({"visual": FC}) == V.validate(FC))
for name, args in (("a filled field of another type", {**FC, "points": CH["points"]}),
                   ("an unknown key", {**FC, "colour": "red"}),
                   ("not an object", ["flashcards"]),
                   ("far too long", {**FC, "cards": [{"front": "a" * 100, "back": "b" * 300}] * 40})):
    try:
        V.from_tool_args(args)
        check(f"tool arguments with {name} are refused", False)
    except V.Refused:
        check(f"tool arguments with {name} are refused", True)

# kept cards and the two routes
V.forget()
vid = V.keep(V.validate(CH))
code, out = V.handle_get(f"id={vid}")
check("GET returns the kept card and what it can be saved as",
      code == 200 and out["visual"] == V.validate(CH) and out["formats"] == list(V.FORMATS["chart"]))
check("GET for an unknown or bad id is a plain 404",
      V.handle_get("id=" + "0" * 32)[0] == 404 and V.handle_get("id=../x")[0] == 404
      and V.handle_get("")[0] == 404)
first = V.keep(V.validate(FC))
for _ in range(V.MAX_KEEP):
    V.keep(V.validate(FC))
check("only the newest cards are kept", V.fetch(first) is None and V.fetch(vid) is None)


class _H:
    sent = None
    auth = True
    body = b""

    def __init__(self, path, body=b""):
        self.path, self.body = path, body

    def _send(self, code, out):
        self.sent = (code, out)

    def do_GET(self):
        self.sent = ("original", None)

    do_POST = do_GET


V.install(_H, origin_ok=lambda h: True, token_ok=lambda h: h.auth, read_body=lambda h: h.body)
V.install(_H, origin_ok=lambda h: True, token_ok=lambda h: h.auth, read_body=lambda h: h.body)
vid = V.keep(V.validate(FC))
h = _H(f"/api/chat/visual?id={vid}"); h.do_GET()
check("the installed GET answers", h.sent[0] == 200)
h = _H("/api/chat/table?id=1"); h.do_GET()
check("another path is passed on", h.sent[0] == "original")
h = _H(V.EXPORT_PATH, json.dumps({"visual": FC, "format": "text"}).encode()); h.do_POST()
check("the installed POST exports", h.sent[0] == 200 and h.sent[1]["filename"] == "Spanish.txt",
      repr(h.sent))
for path, meth in ((f"/api/chat/visual?id={vid}", "do_GET"), (V.EXPORT_PATH, "do_POST")):
    h = _H(path, b"{}"); h.auth = False; getattr(h, meth)()
    check(f"{meth} needs the token", h.sent[0] == 401)
h = _H(V.EXPORT_PATH, b"not json"); h.do_POST()
check("a body that is not JSON is a 400", h.sent[0] == 400)

# one whole chat turn: the model calls show_visual, the stream names the card
try:
    require_shipped("jarvis_agent.py")
    import test_agent as TA  # noqa: E402  (its helpers; it runs nothing on import)
    AG = TA.AG


    def _turn(calls_made, **kw):
        rounds = [{"choices": [{"message": {"role": "assistant", "tool_calls": [
            {"id": f"c{i}", "function": {"name": "show_visual", "arguments": json.dumps(a)}}
            for i, a in enumerate(calls_made)]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "Here it is."}}]}]
        opener, calls = TA.scripted_stream(rounds)
        streamed = []
        with TA.NoRealIO():
            done = AG.run_local_turn(
                [{"role": "user", "content": "make me flashcards of one Spanish word"}],
                "qwen3:8b", ollama_url="http://127.0.0.1:11434", stream_out=streamed.append,
                gate_check=TA.allow, open_stream=opener, enabled_tools={"show_visual"}, **kw)
        return b"".join(streamed).decode("utf-8"), calls, done

    V.forget()
    wire, calls, done = _turn([FC, CH])
    marks = [ln.split()[-1] for ln in wire.splitlines() if ln.startswith(V.STREAM_MARK)]
    check("the stream names the card", len(marks) == 1 and V.fetch(marks[0]) == V.validate(FC),
          wire[-400:])
    told = [m["content"] for m in calls[-1]["messages"] if m.get("role") == "tool"]
    check("the model is never given the id", marks and all(marks[0] not in t for t in told))
    check("one card per answer", any("already on the owner's screen" in t for t in told),
          repr(told))
    wire, calls, done = _turn([{**FC, "cards": []}])
    told = [m["content"] for m in calls[-1]["messages"] if m.get("role") == "tool"]
    check("a bad card comes back to the model in words, and nothing is shown",
          V.STREAM_MARK not in wire and any("could not be drawn" in t for t in told), repr(told))
except Exception as exc:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    check("the chat turn test ran", False, repr(exc))

# --------------------------------------------------------------------------
#   "Make it a line chart": changing the card this chat just showed
# --------------------------------------------------------------------------
V.forget()
for words in ("make it a line chart", "add two more flashcards", "remove the last step",
              "make the quiz shorter", "turn it into a quiz", "redo it as a flowchart"):
    check(f"{words!r} asks to change a card", V.wants_change(words))
for words in ("turn off picture cards", "switch on the flashcards", "what time is it",
              "show me the weather", ""):
    check(f"{words!r} does not", not V.wants_change(words))
check("only a named picture takes a sentence from code",
      V.names_card("make the quiz shorter") and not V.names_card("add that to my list"))
kept = V.keep(V.validate(FC))
V.remember("chat-a", kept, False, now=1000)
check("this chat's card is found again", V.last("chat-a", now=1001) == (V.validate(FC), False))
check("another chat has none", V.last("chat-b", now=1001) is None)
check("an old card is left alone", V.last("chat-a", now=1000 + V.CHANGE_SECONDS + 1) is None)
V.remember("", kept); V.remember(None, kept); V.remember("chat-c", "0" * 32)
check("no chat id, or no card, keeps nothing", V.last("") is None and V.last("chat-c") is None)

try:
    def _ask(words, calls_made, conversation="chat-change", **request):
        rounds = [{"choices": [{"message": {"role": "assistant", "tool_calls": [
            {"id": f"c{i}", "function": {"name": "show_visual", "arguments": json.dumps(a)}}
            for i, a in enumerate(calls_made)]}}]}] if calls_made else []
        rounds.append({"choices": [{"message": {"role": "assistant", "content": "Done."}}]})
        opener, calls = TA.scripted_stream(rounds)
        streamed = []
        with TA.NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": words, "provenance": "typed"}], "qwen3:8b",
                ollama_url="http://127.0.0.1:11434", stream_out=streamed.append,
                gate_check=TA.allow, open_stream=opener, enabled_tools={"show_visual"},
                request={"conversation_id": conversation, **request})
        notes = [m["content"] for m in calls[0]["messages"]
                 if m.get("role") == "system" and m["content"].startswith(AG.CARD_CHANGE_NOTE)]
        return notes, calls

    V.forget()
    _ask("make me flashcards of one Spanish word", [FC])
    notes, calls = _ask("make it say adios instead", [])
    check("a change request is told what the card says",
          len(notes) == 1 and V.validate(FC)["cards"][0]["front"] in notes[0], repr(notes))
    check("... just before the owner's words",
          calls[0]["messages"][-1]["role"] == "user"
          and calls[0]["messages"][-2]["content"] == notes[0])
    check("... and the tool is offered",
          any(t["function"]["name"] == "show_visual" for t in calls[0].get("tools") or []))
    check("... pasted words are not the owner asking",
          AG._card_to_change("chat-change", "") is None)
    notes, _c = _ask("what is the capital of France", [])
    check("another question is not", notes == [])
    notes, _c = _ask("make it shorter", [], conversation="chat-other")
    check("nor another chat", notes == [])
    _ask("make me flashcards of one Spanish word", [FC], conversation="chat-temp", temporary=True)
    check("a temporary chat keeps no card", V.last("chat-temp") is None)
except Exception as exc:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    check("the change turn test ran", False, repr(exc))

try:
    import jarvis_claims as CL
    drawn = [{"tool": "show_visual", "ran": True, "ok": True}]
    for words in ("Done.", "I've made the flashcards.", "I've changed it to a line chart.",
                  "I've added two more cards."):
        check(f"a drawn card backs {words!r}",
              CL.strip_false_completion(words, drawn)[1] == 0
              and not CL.unbacked_claim(words, drawn))
    for words in ("I've saved the chart to your files.", "I've sent the flashcards to Sam.",
                  "I've added the chart to your calendar.", "I've turned off the lights."):
        check(f"... but not {words!r}",
              CL.strip_false_completion(words, drawn)[1] == 1 and CL.unbacked_claim(words, drawn))
    check("... and without a card nothing is backed",
          CL.unbacked_claim("I've added two more cards.", []))
except Exception as exc:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    check("the claims test ran", False, repr(exc))

# the fast path: a change that names the card goes to the model, and the
# switch is the tool's own card
try:
    import jarvis_quick as Q

    def _quick(words, conversation="chat-q"):
        r = Q.answer(words, conversation=conversation, peer="127.0.0.1", local=True,
                     messages=[{"role": "user", "content": words}])
        return r.intent if r else "model"

    V.forget()
    V.remember("chat-q", V.keep(V.validate(FC)))
    check("'make the quiz shorter' goes to the model while a card is up",
          _quick("make the quiz shorter") == "model", _quick("make the quiz shorter"))
    check("... and stays with the phone's layout words without one",
          _quick("make the quiz shorter", "chat-none") != "model")
    check("asking for picture cards is not asking for a picture to be made",
          Q._PICTURES.fullmatch("make me picture cards about space") is None
          and Q._PICTURES.fullmatch("make me a picture of a cat") is not None)
    for words in ("turn on picture cards", "turn off picture cards"):
        got = Q.match(words)
        check(f"{words!r} is the tool's own switch",
              got is not None and got.name == "tool_switch_offer"
              and got.f.get("tool") == "show_visual", repr(got))
    got = Q.match("what does the picture cards tool do?")
    check("asking about the tool answers from its own description",
          got is not None and got.name == "tool_profile", repr(got))
except Exception as exc:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    check("the fast path test ran", False, repr(exc))

# both apps draw from ONE contract written from this module (slices 2 and 3)
import subprocess  # noqa: E402
r = subprocess.run([sys.executable, "-B", str(HERE.parent / "tools" / "gen_visual_cases.py"), "--check"],
                   capture_output=True, text=True)
check("tools/gen_visual_cases.py --check: both apps' visual-cards-cases.json are current "
      "(python3 tools/gen_visual_cases.py)", r.returncode == 0, r.stdout + r.stderr)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
