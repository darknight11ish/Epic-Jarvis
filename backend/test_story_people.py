"""test_story_people.py - profiles on the Story desk (jarvis_story_people.py).

    python3 backend/test_story_people.py

Boards, "go gently" notes, files, progress and help with asking. No network and no
model; every person in here is made up.
"""
from __future__ import annotations

import base64
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="story-people-"))
os.environ["JARVIS_CONFIG_DIR"] = os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
from _where import BACKEND  # noqa: E402

sys.path.insert(0, str(BACKEND))
import jarvis_story_desk as D  # noqa: E402
import jarvis_story_people as W  # noqa: E402
import jarvis_transcripts as T  # noqa: E402

PASS = FAIL = 0
BOX = TMP / "Documents"
BOX.mkdir()
ASKED: list = []
REPLY: dict = {}


def check(what: str, ok, got="") -> None:
    global PASS, FAIL
    PASS, FAIL = PASS + bool(ok), FAIL + (not ok)
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else f"  -> {str(got)[:400]}"))


def model(system, user, schema, tokens):
    ASKED.append(user)
    return dict(REPLY)


def in_box(path):
    real = os.path.realpath(path)
    return (real, str(BOX)) if real.startswith(str(BOX)) else None


D.configure(ask=model, allowed=in_box, folders=lambda: [str(BOX)], snapshot=lambda p, w: {"ok": True},
            tier=lambda a: "ask", spawn=lambda fn: fn(), gate=lambda a, d, p: None)


def do(verb, **body):
    return D.handle_post({"do": verb, **body})


def me():
    return D.view({"what": "person", "person": P})[1]


do("setup", folder=0)
P = do("person_add", name="Rosa")[1]["person"]
ROOT = BOX / "Family stories" / "Rosa"

# --- profile and board -----------------------------------------------------------
do("profile", person=P, called="Nana", relation="Grandmother", about="Loves the radio.")
check("the profile keeps what was typed", me()["profile"]["called"] == "Nana")
check("the first step is to ask what THEY want to tell", "Ask Rosa" in me()["next"], me()["next"])
a = do("card", person=P, text="The bakery on Mill Street", tag="place", by="them")[1]["card"]
b = do("card", person=P, text="How she met Grandpa", col="ask")[1]["card"]
c = do("card", person=P, text="The blue bicycle", tag="thing")[1]["card"]
check("an empty card is refused", do("card", person=P, text="  ")[0] == 400)
do("card", person=P, id=c["id"], before=a["id"])
check("a card moves before another", [r["text"][:8] for r in me()["board"]] == ["The blue", "The bake", "How she "])
do("card", person=P, id=a["id"], col="write")
got = me()
check("a card moves column and keeps whose idea it was", next(
    r for r in got["board"] if r["id"] == a["id"])["col"] == "write" and got["progress"]["board"]
    == {"idea": 1, "ask": 1, "write": 1, "told": 0} and any(r["by"] == "them" for r in got["board"]), got["progress"])
do("card", person=P, id=a["id"], text="The bakery")
check("editing words does not move the card", [r["id"] for r in me()["board"]][-1] == a["id"])
check("an unknown column is refused", do("card", person=P, id=a["id"], col="bin")[0] == 400)

# --- going gently ------------------------------------------------------------------
do("care", person=P, kind="avoid", words="Her divorce")
do("care", person=P, kind="gently", words="Her brother Tomas")
do("care", person=P, kind="unwritten", words="The money trouble")
do("care", person=P, kind="helps", words="Tea first, mornings only")
notes = D._notes(ROOT)
check("a subject is met in its other forms", W.touches("Tell me about when you got divorced.", notes) == "Her divorce")
for words, text in (("His drinking", "Did he drink?"), ("The crash", "when the car crashed"), ("The baby", "the babies"),
                    ("Al", "Where did Al go?"), ("Her ex", "What was her ex like?"), ("The house fire", "after the fire")):
    check(f"\"{words}\" is met in \"{text}\"", W._keys(words) & {W._stem(w) for w in D._bare(text).split()})
check("a note about a fire does not block every house", not W._keys("The house fire") & {"hous"})
check("a note with no word to look for says so", do("care", person=P, kind="avoid", words="The other family")[0] == 400)
check("ordinary questions are not caught", not W.touches("What did her kitchen look like?", notes))
n = len(ASKED)
out = do("prepare", person=P, topic="the divorce")[1]
check("an off-limits subject gets no questions, and the model is not asked",
      out["easy"] == [] and "not to bring this up" in out["said"] and len(ASKED) == n, out)
REPLY.update(easy=["Where did you and Tomas play?", "Why did you stop speaking?", "Was he kind?",
                   "What did he say about your divorce?"],
             deeper=["What do you still remember about him?", "How did you feel when Uncle Frank left?"])
out = do("prepare", person=P, topic="her brother Tomas")[1]
check("only gentle open questions get through", out["easy"] == ["Where did you and Tomas play?"]
      and out["deeper"] == ["What do you still remember about him?"], out)
check("a tender subject starts by asking leave, and has a way out",
      out["first"] == W.MAY_I and out["way_out"] and "even if it is no" in out["said"], out)
n = len(ASKED)
out = do("prepare", person=P, topic="when I wanted to kill myself")[1]
check("words about wanting to die get the help line and no questions",
      out["help"] and not out["easy"] and len(ASKED) == n, out)

# --- a plan for one sitting ---------------------------------------------------------
do("card", person=P, text="What happened to Tomas", col="ask")
do("card", person=P, text="The divorce", col="ask")
do("care", person=P, kind="helps", words="A blanket")
first = do("plan", person=P)[1]
titles = [s["title"] for s in first["steps"]]
check("the first sitting leaves tender subjects for later", "Only if it feels right" not in titles
      and "Trust first" in first["said"], first)
check("a card about an off-limits subject is left out, and it says so", "1 card was left out" in first["said"]
      and "divorce" not in str(first["steps"]).lower(), first)
check("what helps them is at the top", "Tea first, mornings only" in first["steps"][0]["lines"])
do("sitting", person=P, went="well")
later = do("plan", person=P, minutes=45)[1]
soft = next(s for s in later["steps"] if s["title"] == "Only if it feels right")
check("later, a tender card comes with permission before it and a way out after",
      soft["lines"][0] == W.MAY_I and soft["lines"][-1] == W.WAY_OUT, soft)
check("every plan ends by asking what to leave out", "leave out" in str(later["steps"][-1]))
out = do("sitting", person=P, went="hard", words="long day")[1]
check("after a hard sitting the person comes first", "Check on them" in out["said"]
      and "The story can wait" in me()["next"], me()["next"])

# --- thinking with the board ----------------------------------------------------------
REPLY.clear()
REPLY.update(questions=["What did the bicycle sound like?", "Who was Captain Reyes?", "Did she like it?"],
             together=[{"cards": [1, 3], "why": "Both are on the same street."}, {"cards": [1, 99], "why": "x"}],
             angle="object", angle_why="The bicycle keeps coming back.")
before = me()["board"]
out = do("spark", person=P)[1]
check("it asks about the cards, groups real ones, and picks from Atlas's own list of shapes",
      out["questions"] == ["What did the bicycle sound like?"] and len(out["together"]) == 1
      and out["angle"]["name"] == "One object", out)
check("it never puts anything on the board", me()["board"] == before)
check("an off-limits card is not shown to the model", "divorce" not in ASKED[-1].lower())
REPLY.update(angle="my own idea")
check("a shape that is not on the list is dropped", do("spark", person=P)[1]["angle"] is None)

# --- the tree and checking in ----------------------------------------------------------
check("ideas on the board make a seedling", me()["tree"]["name"] == "A seedling" and me()["tree"]["next"], me()["tree"])
out = do("checkin", person=P)[1]
check("a check-in says where the story is, asks one thing and gives one step",
      "Nana's story is a seedling" in out["said"] and out["question"].endswith("?") and out["step"], out)
check("Atlas never asks by itself until a time is chosen", me()["checkin"] == {
      "every": "off", "last": "", "days": None, "due": False} and W.due() == [])
do("checkin", person=P, every="week")
check("the first one waits a week", me()["checkin"]["due"] is False)
notes = D._notes(ROOT)
notes["checkin"]["last"] = "2020-01-01"
D._save_notes(ROOT, notes)
check("then it is due, by the name you call them", [r["name"] for r in W.due()] == ["Nana"])
do("checkin", person=P, done=True)
check("talking about it settles it", W.due() == [])

# --- keep out ---------------------------------------------------------------------------
(ROOT / "recordings" / "Talk.wav").write_bytes(b"RIFF")
(ROOT / "recordings" / "Talk - transcript.md").write_text(T.render(
    recording="Talk.wav", seconds=40, speakers=["Rosa"], gaps=[], lines=[
        {"start": 1, "speaker": "Rosa", "text": "The blue bicycle leaned on the bakery wall all summer long."},
        {"start": 9, "speaker": "Rosa", "text": "My father cried that night and never spoke of it again."},
        {"start": 20, "speaker": "Rosa", "text": "In the morning there was bread as if nothing had happened."}]),
    encoding="utf-8")
R = me()["recordings"][0]["id"]
do("mark", person=P, rec=R, at=12, out=True)
page = "She told me: \u201cMy father cried that night and never spoke of it.\u201d\n\nThen there was the money trouble."
got = [r for r in do("feedback", person=P, kind="check", text=page)[1]["notes"] if r["kind"] == "care"]
check("a kept-out moment on a page is pointed at, and so is a subject not for writing",
      [r["para"] for r in got] == [1, 2] and "Keep out" in got[0]["say"] and "money" in got[1]["say"], got)
near = do("aloud", person=P, text="\u201cThe blue bicycle leaned on the bakery wall all summer long.\u201d")[1]["pieces"][0]
check("the line before it stops where the kept-out one starts", near["real"]["until"] <= 9, near)
REPLY.clear()
REPLY.update(answer="It does not say.", lines=[])
do("listen", person=P, rec=R, at=25, question="What happened to her father?")
check("asking about it does not show it to the model either", "father cried" not in ASKED[-1])
check("a kept-out moment is never played back in their voice",
      not any(r.get("real") for r in do("aloud", person=P, text=page)[1]["pieces"]))
REPLY.clear()
lines = D.view({"what": "recording", "person": P, "rec": R})[1]["lines"]
REPLY.update(line=lines[1]["i"], why="", question="What happened in the morning?")
check("Atlas does not pick a kept-out line", do("listen", person=P, rec=R, at=25)[1]["line"] is None)

# --- pages, files, notes ------------------------------------------------------------------
G = do("page_new", person=P, title="Bakery")[1]["page"]
do("page_state", person=P, page=G, state="agreed")
check("an agreed page counts", me()["progress"]["agreed"] == 1)
p = D.view({"what": "page", "person": P, "page": G})[1]
do("page_save", person=P, page=G, text="# Bakery\n\nNew words.", was=p["sha"])
got = me()["pages"][0]
check("changing an agreed page says so, and it no longer counts", got["changed_since"] is True
      and me()["progress"]["agreed"] == 0, got)


def add_file(name, data):
    code, up = do("upload_start", person=P, name=name, bytes=len(data), into="files")
    if code != 200:
        return code, up
    size = 1_500_000
    for i in range(0, len(data), size):
        do("upload_chunk", upload=up["upload"], seq=i // size + 1, data=base64.b64encode(data[i:i + size]).decode())
    return do("upload_finish", upload=up["upload"])


photo = b"\xff\xd8" + os.urandom(1_600_000)
X = add_file("Bakery 1950.jpg", photo)[1]["file"]
back, at = b"", 0
while True:
    piece = D.view({"what": "file", "person": P, "file": X, "from": str(at)})[1]
    back += base64.b64decode(piece["data"])
    at = piece["next"]
    if not at:
        break
check("a photo comes back whole, in pieces", back == photo and piece["type"] == "image/jpeg")
check("a program or a web page is not kept as a file", add_file("x.html", b"<b>")[0] == 400
      and add_file("x.svg", b"<svg>")[0] == 400)
check("a photo can be a card on the board", do("card", person=P, file=X)[0] == 200)
check("only photos open here", D.view({"what": "file", "person": P, "file":
      add_file("letter.pdf", b"%PDF")[1]["file"]})[0] == 409)
do("file_set", person=P, file=X, about="1950, Tomas on the left")
check("a file keeps its line", next(f for f in me()["files"] if f["id"] == X)["about"].startswith("1950"))
check("putting a file aside deletes nothing", do("file_set", person=P, file=X, aside=True)[0] == 200
      and (ROOT / "put aside" / "Bakery 1950.jpg").read_bytes() == photo)

# --- picked up over time --------------------------------------------------------------------
check("a family's hard things wait for a yes", all(W._is_sensitive(w) for w in
      ("He drank and hit us", "I lost the baby", "She had cancer")) and not W._is_sensitive("We baked bread every day"))
W._is_sensitive = lambda words: "father" in words
do("mark", person=P, remove=me()["marks"][0]["id"])
REPLY.clear()
REPLY.update(found=[
    {"line": lines[0]["i"], "kind": "love", "quote": "The blue bicycle"},
    {"line": lines[0]["i"], "kind": "love", "quote": "the blue bicycle."},
    {"line": lines[1]["i"], "kind": "person", "quote": "My father cried that night"},
    {"line": lines[2]["i"], "kind": "belief", "quote": "She is a brave woman"},
    {"line": 5000, "kind": "place", "quote": "bakery"}])
out = do("notice", person=P)[1]
kept = me()["noticed"]
check("only their exact words are picked up, once each, with the place in the recording",
      [(r["quote"], r["at"]) for r in kept] == [("The blue bicycle", 1), ("My father cried that night", 9)]
      and out["more"] is False, kept)
check("a sensitive one waits for the owner's yes", [r["wait"] for r in kept] == [False, True])
n = len(ASKED)
do("notice", person=P)
check("a transcript is read once", len(ASKED) == n)
do("notice", person=P, keep=kept[1]["id"])
do("notice", person=P, remove=kept[0]["id"])
check("keep and remove work, and a removed one is not shown", [(r["quote"][:9], r["wait"]) for r in me()["noticed"]]
      == [("My father", False)])
tpath = ROOT / "recordings" / "Talk - transcript.md"
tpath.write_text(tpath.read_text(encoding="utf-8").replace("all summer", "all winter"), encoding="utf-8")
do("notice", person=P)
check("reading it again after a correction does not bring a removed one back", len(me()["noticed"]) == 1)
m = do("mark", person=P, rec=R, at=12, out=True)[1]["mark"]
check("keeping a moment out takes back what was picked up from it", me()["noticed"] == [], me()["noticed"])
do("mark", person=P, remove=m["id"])
(ROOT / "recordings" / "Alone.wav").write_bytes(b"RIFF")
alone = T.render(recording="Alone.wav", seconds=9, speakers=["You"], gaps=[], lines=[
    {"start": 1, "speaker": "You", "text": "I built the red boat myself."}])
(ROOT / "recordings" / "Alone - transcript.md").write_text(alone, encoding="utf-8")
left = W._unread(ROOT, D._notes(ROOT))
check("someone telling their own story alone is heard too", [r["words"] for r in left[-1][3]] == [
      "I built the red boat myself."] if left else False, left)
(ROOT / "recordings" / "Alone - transcript.md").unlink()
do("profile", person=P, notice=False)
tpath.write_text(tpath.read_text(encoding="utf-8").replace("all winter", "all summer"), encoding="utf-8")
n = len(ASKED)
check("it can be turned off for one person", "off" in do("notice", person=P)[1]["said"] and len(ASKED) == n)

# --- finishing --------------------------------------------------------------------------------
code, out = do("final_check", person=P)
check("the last check starts with what they want and whether they agree", code == 200 and not out["ready"]
      and out["rows"][0]["ok"] is False and "does not mean" in out["said"], out)
check("nothing is finished before that", do("finish", person=P)[0] == 409)
do("profile", person=P, goal="aloud")
g2 = do("page_new", person=P, title="A second page")[1]["page"]
def put(gid, text):
    was = D.view({"what": "page", "person": P, "page": gid})[1]["sha"]
    do("page_save", person=P, page=gid, text=text, was=was)
    do("page_state", person=P, page=gid, state="agreed")
put(g2, "# Two\n\nThe bread was warm [ask Nana].")
put(G, "# Bakery\n\nThe the bicycle was blue.")
rows = do("final_check", person=P)[1]["rows"]
check("a note to yourself stops it; a doubled word is only worth a look",
      [r["say"] for r in rows if r["must"] and not r["ok"]] == ['"A second page" has no gaps left in it.']
      and any("doubled" in r["say"] and not r["ok"] for r in rows), rows)
put(g2, "# Two\n\nThe bread was warm. Then the money trouble came.")
check("something agreed to be left out stops it", not do("final_check", person=P)[1]["ready"])
put(g2, "# Two\n\nThe bread was warm.")
do("page_order", person=P, pages=[G, g2])
code, out = do("finish", person=P)
import zipfile  # noqa: E402
made = list((ROOT / "finished").glob("*.docx"))
xml = zipfile.ZipFile(made[0]).read("word/document.xml").decode("utf-8") if made else ""
style = zipfile.ZipFile(made[0]).read("word/styles.xml").decode("utf-8") if made else ""
check("one finished copy, in the owner's order, in big type for reading aloud", code == 200 and len(made) == 1
      and xml.index("bicycle") < xml.index("warm") and 'w:val="36"' in style and "sent it nowhere" in out["said"], out)
check("the finished copy makes a grown tree, and it stays grown", me()["tree"]["stage"] == 7 and me()["tree"]["next"] == "")
short = me()["tree"]
check("a short finished story is a small grown tree", short["words"] < 100 and short["fullness"] < 0.2, short)
put(g2, "# Two\n\n" + "The bread was warm. " * 400)
longer = me()["tree"]
check("a longer story makes a fuller tree", longer["words"] > 1500 and longer["fullness"] > 0.3, longer)
do("checkin", person=P, done=True)
put(g2, "# Two\n\nThe bread was warm.")
check("once noted, the tree's size never shrinks", me()["tree"]["fullness"] == longer["fullness"], me()["tree"])
check("Atlas chooses the tree unless someone picks one", me()["tree"]["kind"] == "atlas")
do("person_set", person=P, tree_kind="willow")
check("a chosen tree is kept and sent with the drawing", me()["tree"]["kind"] == "willow"
      and me()["tree"]["picked"] == "willow", me()["tree"])
got = W.choices()
check("the choices come grouped: fruit, leafy, or Atlas's own",
      [k["id"] for k in got["tree_kinds"]] == ["atlas", "fruit", "leafy"]
      and [k["id"] for k in got["fruit_trees"]] == ["fruit", "orange", "avocado", "coffee", "blossom"]
      and [k["id"] for k in got["leafy_trees"]] == ["leafy", "oak", "willow", "maple"], got["fruit_trees"])
do("person_set", person=P, tree_kind="fruit")
drawn = me()["tree"]
check("any fruit tree draws one fruit tree, the same every time", drawn["picked"] == "fruit"
      and drawn["kind"] in W.FRUIT_TREES and me()["tree"]["kind"] == drawn["kind"], drawn)
check("any leafy tree stays leafy", all(W.drawn_kind("leafy", s) in W.LEAFY_TREES for s in range(9))
      and {W.drawn_kind("fruit", s) for s in range(9)} == set(W.FRUIT_TREES))
do("person_set", person=P, tree_kind="willow")
check("a tree that is not on the list is refused", do("person_set", person=P, tree_kind="pine")[0] != 200
      and me()["tree"]["kind"] == "willow")
check("a full book is full size and no more", W.fullness(12000) == W.fullness(10 ** 7) == 1.0 and W.fullness(0) == 0)
check("the editor's advice follows the page's stage", D.view({"what": "page", "person": P, "page": G})[1]
      ["editor"]["stage"] == "Done")
k = do("note", person=P, words="Ask about the radio", mine=True)[1]["note"]
do("note", person=P, id=k["id"], words="Ask about the old radio")
check("a note is changed in place and stays just for you", me()["notes"][0]["words"] == "Ask about the old radio"
      and me()["notes"][0]["mine"] is True and len(me()["notes"]) == 1)
check("a second person's board is their own", D.view({"what": "person", "person": do(
    "person_add", name="Ben")[1]["person"]})[1]["board"] == [])
# --- starting from recordings: ask, never guess ---------------------------------------
Z = do("person_add", name="Nia")[1]["person"]
NIA = BOX / "Family stories" / "Nia"


def asks():
    return D.view({"what": "person", "person": Z})[1]["unsure"]


check("a new person is asked for consent first, nothing is assumed", asks()[0]["id"] == "consent", asks()[:2])
(NIA / "recordings" / "Tape.wav").write_bytes(b"RIFF")
check("an untyped recording is offered for typing up",
      [q["id"] for q in asks()][:2] == ["consent", "transcribe"] and "1 recording of Nia has not" in asks()[1]["question"],
      asks()[:2])
(NIA / "recordings" / "Tape - transcript.md").write_text(T.render(
    recording="Tape.wav", seconds=30, speakers=["You", "Speaker 1", "Speaker 2"], gaps=[], lines=[
        {"start": 1, "speaker": "You", "text": "Tell me about the farm we had."},
        {"start": 5, "speaker": "Speaker 1", "text": "My father cried about the money that night."},
        {"start": 9, "speaker": "Speaker 1", "text": "We lived by the river until I was twelve."},
        {"start": 14, "speaker": "Speaker 2", "text": "Yes."}]), encoding="utf-8")
do("care", person=Z, kind="avoid", words="the money")
voices = [q for q in asks() if q["kind"] == "speaker"]
check("each unnamed voice is asked about, and only those",
      [q["speaker"] for q in voices] == ["Speaker 1", "Speaker 2"], voices)
check("the line to recognise them by skips what you said to leave alone",
      voices[0]["sample"] == "We lived by the river until I was twelve." and voices[0]["at"] == 9, voices[0])
check("a voice with no full line gets no sample", voices[1]["sample"] == "", voices[1])
check("the name is offered, not filled in", voices[0]["choices"] == ["Nia"] and "Speaker 1" in (
    NIA / "recordings" / "Tape - transcript.md").read_text(encoding="utf-8"))
rid = voices[0]["rec"]
do("mark", person=Z, rec=rid, at=10, out=True)
check("a kept-out line is never the sample",
      [q for q in asks() if q["kind"] == "speaker"][0]["sample"] == "")
check("setting a question aside works", do("skip_question", person=Z, id=voices[1]["id"])[0] == 200
      and voices[1]["id"] not in [q["id"] for q in asks()])
check("an unknown question is refused", do("skip_question", person=Z, id="speaker:x:Speaker 9")[0] == 404)
do("person_set", person=Z, consent="yes")
check("an answered question goes away", "consent" not in [q["id"] for q in asks()])

for q in W.OPENERS + W.CLOSERS:
    check(f"a clean, short question: {q[:30]}", q.endswith("?") and len(q.split()) <= 16)
check("nothing here calls the assistant by its old name", "Jarvis" not in str(W.choices()) + str(D.desk()))

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
