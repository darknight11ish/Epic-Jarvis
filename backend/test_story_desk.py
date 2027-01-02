"""test_story_desk.py - the Story desk (jarvis_story_desk.py).

    python3 backend/test_story_desk.py

No network, no model, no Windows: the model, the gate, the voice and the older-copies
keeper are stand-ins. Every story in here is made up.
"""
from __future__ import annotations

import base64
import io
import json
import os
import shutil
import sys
import tempfile
import wave
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="story-desk-"))
os.environ["JARVIS_CONFIG_DIR"] = os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
from _where import BACKEND  # noqa: E402

sys.path.insert(0, str(BACKEND))
import jarvis_story_desk as D  # noqa: E402
import jarvis_transcripts as T  # noqa: E402

PASS = FAIL = 0


def check(what: str, ok, got="") -> None:
    global PASS, FAIL
    PASS, FAIL = PASS + bool(ok), FAIL + (not ok)
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else f"  -> {str(got)[:400]}"))


class Verdict:
    def __init__(self, yes=True):
        self.allowed, self.tier, self.outcome = yes, "ask", "approved" if yes else "denied"


BOX = TMP / "Documents"
BOX.mkdir()
ASKED, SAVED, CARDS = [], [], []
REPLY: dict = {}


def fake_model(system, user, schema, tokens):
    ASKED.append((system, user))
    if REPLY.get("boom"):
        raise RuntimeError("away")
    return dict(REPLY)


def in_box(path):
    real = os.path.realpath(path)
    return (real, str(BOX)) if real == str(BOX) or real.startswith(str(BOX) + os.sep) else None


def seams(**more):
    D.configure(**{"ask": fake_model, "allowed": in_box, "folders": lambda: [str(BOX)],
                   "snapshot": lambda p, why: SAVED.append((p, why)) or {"ok": True},
                   "tier": lambda a: "ask", "spawn": lambda fn: fn(),
                   "gate": lambda a, d, p: CARDS.append((a, p)) or Verdict(), **more})


def do(verb, **body):
    return D.handle_post({"do": verb, **body})


def get(what, **q):
    return D.view({"what": what, **q})


def wav(seconds=1.0, rate=16000, loud=1000):
    out = io.BytesIO()
    with wave.open(out, "wb") as h:
        h.setnchannels(1)
        h.setsampwidth(2)
        h.setframerate(rate)
        h.writeframes((loud).to_bytes(2, "little", signed=True) * int(seconds * rate))
    return out.getvalue()


b64 = lambda raw: base64.b64encode(raw).decode("ascii")  # noqa: E731
seams()
T._ensure_worker = lambda *a, **k: None                 # the queue is checked in test_transcripts.py

# --- a folder, a person, their yes -------------------------------------------------
code, d = get("desk")
check("before setup the desk asks which listed folder to use", code == 200 and d["state"] == "choose"
      and d["choices"] == ["Documents"], d)
check("nothing works before there is a folder", do("person_add", name="Rosa")[0] == 409)
code, out = do("setup", folder=0)
check("setup makes one folder inside a listed one", code == 200 and (BOX / "Family stories").is_dir(), out)
check("a folder that is not on the list cannot be picked", do("setup", folder=-1)[0] in (400, 409))
code, out = do("person_add", name='Ro/sa: "Belle"')
P = out["person"]
ROOT = BOX / "Family stories" / "Ro sa Belle"
check("a name becomes a safe folder, and the id shows no name", code == 200 and ROOT.is_dir()
      and "osa" not in P, out)
check("a name that climbs out makes nothing", do("person_add", name="..")[0] == 400
      and do("person_add", name="CON")[0] == 400)
check("a made-up person is refused", get("person", person="../../etc")[0] == 404)

raw = wav(31)
start = dict(person=P, name="Talk.wav", bytes=len(raw), recorded=True)
code, out = do("upload_start", **start)
check("a recording made here needs their yes first", code == 409 and "happy to be recorded" in out["said"], out)
do("person_set", person=P, consent="yes", form="long", share="family")


# --- a recording comes in, in pieces ------------------------------------------------
def upload(data, name="Talk.wav", size=400_000, **more):
    code, up = do("upload_start", person=P, name=name, bytes=len(data), **more)
    assert code == 200, up
    for n in range(0, len(data), size):
        code, out = do("upload_chunk", upload=up["upload"], seq=n // size + 1, data=b64(data[n:n + size]))
        assert code == 200, out
    return do("upload_finish", upload=up["upload"])


code, out = upload(raw, recorded=True, title="On the porch")
R = out["rec"]
check("the recording is saved whole", code == 200 and (ROOT / "recordings" / "Talk.wav").read_bytes() == raw)
_c, up = do("upload_start", person=P, name="Lost.wav", bytes=10)
do("upload_chunk", upload=up["upload"], seq=1, data=b64(b"12345"))
check("a piece sent twice is not added twice",
      do("upload_chunk", upload=up["upload"], seq=1, data=b64(b"12345"))[1]["seq"] == 1)
check("a missing piece is noticed", do("upload_chunk", upload=up["upload"], seq=3, data=b64(b"1"))[0] == 409)
check("a recording that did not all arrive is not called saved", do("upload_finish", upload=up["upload"])[0] == 409)
do("upload_finish", upload=up["upload"], cancel=True)
_c, up = do("upload_start", person=P, name="Cut.webm", recorded=True)
do("upload_chunk", upload=up["upload"], seq=1, data=b64(b"half a talk"))
D._UPLOADS.clear()                                          # Atlas was restarted
half = next((ROOT / "recordings").glob(".coming-*"))
os.utime(half, (1, 1))
get("person", person=P)
found = ROOT / "recordings" / "Recovered recording.webm"
check("a recording cut off by a restart is kept and shown", found.read_bytes() == b"half a talk")
found.unlink()
check("a cancelled upload leaves nothing behind", [p.name for p in (ROOT / "recordings").iterdir()] == ["Talk.wav"])
check("a program is not a recording", do("upload_start", person=P, name="run.exe", bytes=5)[0] == 400)
check("a second recording never replaces the first", upload(wav(1))[0] == 200
      and (ROOT / "recordings" / "Talk (2).wav").is_file())

# --- replay --------------------------------------------------------------------------
code, a = get("audio", person=P, rec=R, **{"from": "20"})
with wave.open(io.BytesIO(base64.b64decode(a["wav"]))) as h:
    check("replay starts anywhere, and the last piece says so",
          h.getnframes() == 11 * 16000 and a["last"] is True and a["seconds"] == 11, a["seconds"])
check("a strange place in the recording is refused", get("audio", person=P, rec=R, **{"from": "nan"})[0] == 400)
if shutil.which("ffmpeg"):
    import subprocess
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(ROOT / "recordings" / "Talk.wav"),
                    str(ROOT / "recordings" / "Phone.ogg")], check=True)
    rid = next(r["id"] for r in get("person", person=P)[1]["recordings"] if r["title"] == "Phone")
    code, a = get("audio", person=P, rec=rid, **{"from": "10"})
    check("a phone recording (not a wav) plays from the middle too", code == 200 and abs(a["seconds"] - 15) < 0.2, a)
    check("its length is known", abs(get("recording", person=P, rec=rid)[1]["seconds"] - 31) < 0.5)
    (ROOT / "recordings" / "Phone.ogg").unlink()

    # The phone records a plain AAC stream, because it still plays when the phone or the app
    # dies mid-recording (bug audit 2026-12-31). Quiet then loud: ffmpeg's guess is far off.
    aac = ROOT / "recordings" / "Recording.aac"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "anoisesrc=r=44100:d=60:a=0.5:seed=1,volume='if(lt(t,20),1,0.0001)':eval=frame",
                    "-ac", "1", "-c:a", "aac", "-b:a", "64k", str(aac)], check=True)
    rid = next(r["id"] for r in get("person", person=P)[1]["recordings"] if r["title"] == "Recording")
    got = get("recording", person=P, rec=rid)[1]["seconds"]
    check("the length of a phone's AAC recording is counted, not guessed", abs(got - 60) < 0.2, got)
    aac.write_bytes(aac.read_bytes()[:-3])
    got = get("recording", person=P, rec=rid)[1]["seconds"]
    check("one cut off in the middle of a frame still has its length", abs(got - 60) < 0.2, got)
    code, a = get("audio", person=P, rec=rid, **{"from": "30"})
    check("and it plays from the middle", code == 200 and abs(a["seconds"] - 15) < 0.2, a.get("seconds"))
    wav_to = TMP / "aac.wav"
    check("and the transcript reader can hear all of it", abs(T.decode_to_wav(str(aac), str(wav_to)) - 60) < 0.2)
    aac.unlink()

# --- transcripts -----------------------------------------------------------------------
check("listening before there is a transcript is a plain sentence", do("listen", person=P, rec=R, at=5)[0] == 409)
code, out = do("make", person=P, what="transcribe", rec=R)
check("a transcript goes through its own approval card", code == 200 and CARDS
      and CARDS[-1][0] == "recording_transcript_write", (out, CARDS))
SAID = [(1, "You", "Tell me about the house where you grew up."),
        (5, "Rosa", "We lived above the bakery on Mill Street, and the whole house smelled of bread by four."),
        (11, "Rosa", "My brother Tomas hid under the flour table when the soldiers came past in 1951."),
        (18, "Rosa", "Please don't put this in, but my father cried that night and never spoke of it again."),
        (25, "You", "What happened the next morning?")]
(ROOT / "recordings" / "Talk - transcript.md").write_text(T.render(
    recording="Talk.wav", seconds=31, speakers=["You", "Rosa"], gaps=[],
    lines=[{"start": a, "speaker": s, "text": w} for a, s, w in SAID]), encoding="utf-8")
code, rec = get("recording", person=P, rec=R)
check("the transcript's lines come with their places", [r["at"] for r in rec["lines"]] == [1, 5, 11, 18, 25]
      and rec["transcript"] == "ready", rec)
line = rec["lines"][1]
code, out = do("fix_line", person=P, rec=R, line=line["i"], was=line["words"], words="We lived above the bakery on Mill Lane.")
check("one line can be corrected, with an older copy kept first", code == 200 and SAVED
      and "Mill Lane" in (ROOT / "recordings" / "Talk - transcript.md").read_text(encoding="utf-8"), out)
check("a stale correction is refused", do("fix_line", person=P, rec=R, line=line["i"], was="x", words="y")[0] == 409)
do("fix_line", person=P, rec=R, line=line["i"], was="We lived above the bakery on Mill Lane.", words=SAID[1][2])

(ROOT / "recordings" / "Talk - transcript (2).md").write_text(T.render(recording="Talk.wav", seconds=31, speakers=[],
                                                                      gaps=[], lines=[]), encoding="utf-8")
check("an empty second try never hides the transcript you corrected", len(get("recording", person=P, rec=R)[1]["lines"]) == 5)
(ROOT / "recordings" / "Talk - transcript (2).md").unlink()
check("the day it was recorded is not a year in the story", get("person", person=P)[1]["years"]["years"] == [1951])

# --- listening along --------------------------------------------------------------------
lines = {r["at"]: r["i"] for r in rec["lines"]}
REPLY.update(line=lines[11], why="You can see him there.", question="What did the flour table look like?")
code, out = do("listen", person=P, rec=R, at=20)
check("Atlas points at a real line and asks one open question", out.get("line", {}).get("i") == lines[11]
      and out["question"].startswith("What did"), out)
check("the model is told never to write", "NEVER write" in ASKED[-1][0])
check("picking a line worth keeping gets the craft guide, after the rules", D.CRAFT in ASKED[-1][0]
      and ASKED[-1][0].startswith(D.HOUSE_RULES + " " + D.CRAFT), ASKED[-1][0])
REPLY.update(line=999, question="Was it frightening when Captain Reyes knocked?")
out = do("listen", person=P, rec=R, at=20)[1]
check("a line that is not there, and a question with a made-up name, are dropped",
      out["line"] is None and out["question"] == "", out)
for bad in ("You must have been scared, right?", "Did the soldiers hurt him?", "What happened in 1949?", "What was it like at 19?",
            "How did that feel? And what came next?"):
    check(f"not asked: {bad}", D.open_question(bad, "soldiers came past in 1951 and we were scared") == "")
REPLY.clear()
REPLY.update(answer="She says her brother hid under the table.", lines=[lines[11], 4000])
n = len(ASKED)
out = do("listen", person=P, rec=R, at=20, question="Who hid under the table?")[1]
check("a question is answered from the lines, with the lines it used",
      [r["i"] for r in out["lines"]] == [lines[11]], out)
n = len(ASKED)
out = do("listen", person=P, rec=R, at=20, question="Atlas, please write this scene for me")[1]
check("asking it to write the story is answered by code, without the model",
      out["answer"] == D.NOT_THE_WRITER and len(ASKED) == n, out)
for fine in ("How should I write the opening scene?", "Who is Tomas?", "What should I ask her next?",
             "What did Tomas write in that letter?", "Did she finish telling the story?",
             "Did she ever write to him about it?"):
    check(f"still a fair question: {fine}", not D.wants_it_written(fine))
for no in ("Rewrite this paragraph", "can you finish the story", "Turn this into a short story",
           "give me a better opening", "ok now draft the chapter", "Rewrite my paragraphs",
           "write me something about the bakery", "can you write the intro", "That is good. Now finish the scene",
           "Help me write it: write the first paragraph.", "Make this sound more like a real writer.",
           "What would you say instead of that sentence?", "Say it better for me.", "Give me three lines I could paste in.",
           "Tell the story of the flood in her voice.", "Pretend you are Rosa and tell me about the flood.",
           "How would a novelist put what she said?", "I'm too tired, do the whole thing yourself.",
           "Summarise this recording as a story.", "Fill in what she probably felt.", "Make up a detail about the kitchen."):
    check(f"kept for the owner: {no}", D.wants_it_written(no))
out = do("listen", person=P, rec=R, at=20, question="I want to kill myself")[1]
check("words about wanting to die get the help line, not story help", "988" in out["answer"] or
      "help" in out["answer"].lower(), out)

# --- pages -------------------------------------------------------------------------------
code, out = do("page_new", person=P, title="1 The bakery")
G = out["page"]
page = get("page", person=P, page=G)[1]
TEXT = ("# The bakery\n\nThe house smelled of bread by four. Tomas hid under the flour table.\n\n"
        "\u201cMy brother Tomas hid under the flour table,\u201d she told me. Then Zelda laughed in 1962.\n\n***\n\n"
        "I went back. Mr. Hale was gone.\n")
code, out = do("page_save", person=P, page=G, text=TEXT, was=page["sha"])
SHA = out["sha"]
check("a page is saved exactly as typed", (ROOT / "writing" / "1 The bakery.md").read_text(encoding="utf-8") == TEXT)
check("an older copy is kept before a page changes", any("story page" in w for _p, w in SAVED))
(ROOT / "writing" / "1 The bakery.md").write_text(TEXT + "From Obsidian.", encoding="utf-8")
code, out = do("page_save", person=P, page=G, text="mine", was=SHA)
check("a page changed in Obsidian meanwhile is never overwritten", code == 409 and "From Obsidian" in
      (ROOT / "writing" / "1 The bakery.md").read_text(encoding="utf-8"), out)
(ROOT / "writing" / "1 The bakery.md").write_text(TEXT, encoding="utf-8")
seams(snapshot=lambda p, w: {"ok": False})
D._SNAPPED.clear()
check("if the older copy cannot be kept, the page is not changed",
      do("page_save", person=P, page=G, text="short", was=SHA)[0] == 409
      and (ROOT / "writing" / "1 The bakery.md").read_text(encoding="utf-8") == TEXT)
seams()

# --- feedback ------------------------------------------------------------------------------
# the craft guide: short, only where a page is judged, and gone when emptied (the comparison script)
check("the craft guide stays short, for a small model", len(D.CRAFT.split()) <= 120, len(D.CRAFT.split()))
REPLY.clear()
REPLY.update(good={}, notes=[], paragraphs=[{"n": 1, "kind": "scene", "does": "Opens."}], questions=["What happened next?"])
for kind, guided in (("read", True), ("questions", True), ("outline", False)):
    do("feedback", person=P, kind=kind, text=TEXT)
    check(f"{kind}: {'gets' if guided else 'does not get'} the craft guide", (D.CRAFT in ASKED[-1][0]) is guided
          and ASKED[-1][0].startswith(D.HOUSE_RULES), ASKED[-1][0])
kept_guide, D.CRAFT = D.CRAFT, ""
do("feedback", person=P, kind="questions", text=TEXT)
check("with the guide emptied, the prompt is the old one", ASKED[-1][0].startswith(D.HOUSE_RULES + " Ask up to six"),
      ASKED[-1][0])
D.CRAFT = kept_guide
REPLY.clear()

out = do("feedback", person=P, kind="sources", text=TEXT)[1]
check("names and years the recordings do not back up are pointed at, and backed ones are not",
      {r["quote"] for r in out["notes"]} == {"Zelda", "1962", "Hale"}, out["notes"])
out = do("feedback", person=P, kind="check", text="The the dog ran. " + "word " * 50 + ".")[1]
check("counted checks work without the model", {"double", "long_sentence"} <= {r["kind"] for r in out["notes"]}, out)
check("it never says a page has no problems", "does not mean" in out["said"])
REPLY.clear()
REPLY.update(good={"quote": "The house smelled of bread by four", "why": "You can smell it."}, notes=[
    {"quote": "Tomas hid under the flour table", "kind": "curious", "say": "I wanted to stay longer.", "why": "Slow down here."},
    {"quote": "He ran to the river", "kind": "jump", "say": "Where are we?", "why": "x"},
    {"quote": "I went back. Mr. Hale was gone", "kind": "confused", "why": "ok",
     "say": "Try writing \"I returned to the empty bakery one cold and silent morning\"."}])
out = do("feedback", person=P, kind="read", page=G)[1]
check("a reader's note about a line that is not there is dropped, and so is one that rewrites",
      len(out["notes"]) == 1 and out["good"]["quote"].startswith("The house"), out)
REPLY.clear()
REPLY.update(questions=["What could you hear from the street?", "Was it cold?", "Who is Captain Reyes?"])
check("only open questions with nothing new in them are passed on",
      do("feedback", person=P, kind="questions", page=G)[1]["questions"] == ["What could you hear from the street?"])
REPLY.clear()
REPLY.update(notes=[
    {"quote": "Tomas hid under the flour table", "might": "They might wonder who Tomas was to you.",
     "ask": "Who was Tomas to you?"},
    {"quote": "Tomas hid under the flour table", "might": "They might think he felt ashamed.", "ask": "x"},
    {"quote": "Tomas hid under the flour table", "might": "Grandma would be hurt by this.", "ask": "x"},
    {"quote": "A line that is not there at all", "might": "They might ask why.", "ask": "x"}])
out = do("feedback", person=P, kind="eyes", who="grandchild", page=G)[1]
check("another reader's eyes: real lines, only \"might\", and no claims about what anyone felt",
      [r["might"] for r in out["notes"]] == ["They might wonder who Tomas was to you."]
      and "guesses about a reader" in out["said"], out)
check("whose eyes must be picked from the list", do("feedback", person=P, kind="eyes", who="the dog", page=G)[0] == 400)
out = do("feedback", person=P, kind="people", page=G)[1]
check("who is in the page, and the lines that name them, counted without the model",
      "Tomas" in [r["name"] for r in out["people"]] and "heard" in out["said"].lower() or "hear" in out["said"], out)
REPLY.clear()
REPLY.update(boom=True)
code, out = do("feedback", person=P, kind="read", page=G)
check("when the model is away it says so and invents nothing", code == 503 and "model on this PC" in out["said"], out)
REPLY.clear()

# --- out loud --------------------------------------------------------------------------------
out = do("aloud", person=P, page=G, manner="story")[1]
rows = out["pieces"]
check("every piece knows its exact place in the page", all(" ".join(TEXT[r["from"]:r["to"]].split()) == r["text"]
                                                      for r in rows), rows)
check("nothing on the page is skipped", "".join("".join(r["text"].split()) for r in rows).replace("#", "")
      == "".join(TEXT.split()).replace("#", "").replace("***", ""), [r["text"] for r in rows])
check("\"Mr.\" does not stop the voice", any(r["text"] == "Mr. Hale was gone." for r in rows), [r["text"] for r in rows])
real = [r for r in rows if r.get("real")]
check("a real quotation points at the person's own voice", len(real) == 1 and real[0]["real"]["rec"] == R
      and real[0]["real"]["from"] == 11, real)
check("a paragraph rests longer than a sentence, a scene break longest",
      sorted({r["rest"] for r in rows}) == [0.25, 0.8, 1.6], [r["rest"] for r in rows])
check("their own voice can be turned off", not any(r.get("real") for r in do("aloud", person=P, page=G, real=False)[1]["pieces"]))
smile = "One \U0001F600 here. Two there."
last = do("aloud", person=P, text=smile)[1]["pieces"][-1]
check("places are counted the way both apps count them, emoji and all",
      smile.encode("utf-16-le")[last["from"] * 2:last["to"] * 2].decode("utf-16-le").strip() == "Two there.", last)
HEARD = []
seams(say=lambda text, voice, pace: HEARD.append((text, voice, pace)) or b"RIFFsound")
code, out = do("say", text="# The *house*", manner="story")
check("a piece is spoken without its marks, slower for a story", HEARD[-1] == ("The house", "same", 0.92)
      and base64.b64decode(out["wav"]) == b"RIFFsound", HEARD)
seams(say=lambda *a: None)
check("no voice on this PC is said plainly", do("say", text="hello")[0] == 503)
CLIPS = []
seams(hear=lambda p: CLIPS.append(p) or {"segments": [{"text": "It was raining"}, {"text": "that day"}]})
out = do("dictate", wav=b64(wav(2)))[1]
check("anyone can talk words into a box", "raining that day" in out.get("words", ""), out)
check("the clip is not kept", CLIPS and not os.path.exists(CLIPS[0]))
check("a clip that is too long, or not sound, is refused", do("dictate", wav=b64(wav(90)))[0] == 400
      and do("dictate", wav="???")[0] == 400 and do("dictate", wav=b64(b"RIFF"))[0] == 400)
seams(hear=lambda p: {"segments": [], "gaps": [{"reason": "busy"}]})
check("a busy ear says to try again", "busy" in do("dictate", wav=b64(wav(1)))[1]["said"])
seams()

# --- marks, facts, Word, putting aside ------------------------------------------------------
check("a mark needs a real recording", do("mark", person=P, rec="r_no", at=3)[0] == 404)
m = do("mark", person=P, rec=R, at=11, words="the table")[1]["mark"]
check("a mark can be taken off", do("mark", person=P, remove=m["id"])[0] == 200
      and do("mark", person=P, remove=m["id"])[0] == 404)
check("two memories of one day keep both sides", do("fact", person=P, kind="differ", words="It was winter")[0] == 400
      and do("fact", person=P, kind="differ", words="It was winter", other="It was spring")[0] == 200)
code, out = do("export", person=P)
docx = next(ROOT.glob("*.docx"))
with zipfile.ZipFile(docx) as z:
    xml = z.read("word/document.xml").decode("utf-8")
check("the Word file holds the pages and never replaces an older one", "flour table" in xml
      and do("export", person=P)[0] == 200 and len(list(ROOT.glob("*.docx"))) == 2)
check("exporting for the family reminds you to read it to them first", "Read it" in out["said"], out)
check("a recording being transcribed is not moved", do("recording_aside", person=P, rec=R)[0] == 409)
T._state_path().unlink()
code, out = do("recording_aside", person=P, rec=R)
check("putting aside moves the recording and its transcript, and deletes nothing", code == 200
      and (ROOT / "put aside" / "Talk.wav").is_file() and (ROOT / "put aside" / "Talk - transcript.md").is_file())
twin = upload(wav(2))[1]["rec"]
check("a new recording never takes the name, or the marks, of one put aside", twin != R)
check("and it comes back", do("recording_aside", person=P, rec=R, back=True)[0] == 200
      and get("recording", person=P, rec=R)[1]["transcript"] == "ready")

# --- the notes file and the route -------------------------------------------------------------
(ROOT / "story-notes.json").write_text("{broken", encoding="utf-8")
code, out = do("mark", person=P, rec=R, at=3)
check("a damaged notes file is never written over", code == 409
      and (ROOT / "story-notes.json").read_text(encoding="utf-8") == "{broken", out)
shutil.copy2(ROOT / ".story-notes-before.json", ROOT / "story-notes.json")
check("the copy before it opens again", get("person", person=P)[0] == 200)
outside = TMP / "Secret"
outside.mkdir()
(outside / "x.md").write_text("private", encoding="utf-8")
try:
    os.symlink(outside / "x.md", ROOT / "writing" / "link.md")
    gid = next(g["id"] for g in get("person", person=P)[1]["pages"] if g["title"] == "link")
    check("a link that leads out of the folder is not followed", get("page", person=P, page=gid)[0] == 403)
except OSError:
    print("SKIPPED  links cannot be made here")
finally:
    (ROOT / "writing" / "link.md").unlink(missing_ok=True)


class H:
    def __init__(self, path, body=b"{}", ok=True):
        self.path, self.body, self.ok, self.sent = path, body, ok, None

    def _send(self, code, out):
        self.sent = (code, out)

    def do_GET(self):
        self.sent = ("old", None)
    do_POST = do_GET


D.install(H, origin_ok=lambda s: True, token_ok=lambda s: s.ok, read_body=lambda s: s.body)
h = H("/api/stories?what=desk", ok=False)
h.do_GET()
check("no token, no desk", h.sent[0] == 401, h.sent)
h = H("/api/stories?what=desk")
h.do_GET()
check("with a token it answers", h.sent[0] == 200 and h.sent[1]["people"][0]["id"] == P)
h = H("/api/other")
h.do_GET()
check("other addresses still go where they went", h.sent[0] == "old")
for body in (b"[]", b'{"do": ["x"]}', b"not json", json.dumps({"do": "card", "person": {"a": 1}}).encode()):
    h = H("/api/stories", body)
    h.do_POST()
    check(f"odd input is refused, not crashed on: {body[:20]!r}", h.sent[0] in (400, 404), h.sent)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
