"""test_story_cover.py - the book cover prompt (jarvis_story_cover.py).

    python3 backend/test_story_cover.py

No network and no model; the family in here is made up.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="story-cover-"))
os.environ["JARVIS_CONFIG_DIR"] = os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
from _where import BACKEND  # noqa: E402

sys.path.insert(0, str(BACKEND))
import jarvis_story_cover as C  # noqa: E402
import jarvis_story_desk as D  # noqa: E402

PASS = FAIL = 0
BOX = TMP / "Documents"
BOX.mkdir()
REPLY: dict = {}
ASKED: list = []


def check(what: str, ok, got="") -> None:
    global PASS, FAIL
    PASS, FAIL = PASS + bool(ok), FAIL + (not ok)
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else f"  -> {str(got)[:500]}"))


D.configure(ask=lambda s, u, sc, t: ASKED.append(u) or dict(REPLY), folders=lambda: [str(BOX)],
            allowed=lambda p: (os.path.realpath(p), str(BOX)) if os.path.realpath(p).startswith(str(BOX)) else None,
            snapshot=lambda p, w: {"ok": True})


def do(verb, **body):
    return D.handle_post({"do": verb, **body})


do("setup", folder=0)
P = do("person_add", name="Rosa")[1]["person"]
me = lambda: D.view({"what": "person", "person": P})[1]  # noqa: E731
code, out = do("cover_prompt", person=P)
check("with no answers it asks for the first one, and makes nothing up", code == 409 and "picture question" in out["said"], out)
page = do("page_new", person=P, title="Bakery")[1]["page"]
sha = D.view({"what": "page", "person": P, "page": page})[1]["sha"]
do("page_save", person=P, page=page, was=sha, text=(
    "# Bakery\n\nThe bicycle leaned on the wall. She took the bicycle, and the wall was warm. My secret line stays here.\n\n"
    "He sold the medal. The medal was his. It was the first time in the year."))
do("fact", person=P, kind="memory", words="Her brother Tomas was nine")
do("card", person=P, text="The flour table", tag="thing")
do("care", person=P, kind="unwritten", words="The medal")
got = me()["pictures"]
check("pictures come from their own board and pages, and private ones are left out",
      [r["words"] for r in got] == ["The flour table", "bicycle", "wall"], got)
do("cover", person=P, picture="a blue bicycle against a bakery wall", feeling="wistful", look="water", colours="sea",
   letters="hand", title='The "Blue" Bicycle', author="Rosa Vale", detail="flour on the handlebars", era="a small town in the 1950s",
   never="castles")
code, out = do("cover_prompt", person=P)
want = ("blue bicycle", "wistful", "watercolour", "deep teal", "handwriting", "exactly: \"The 'Blue' Bicycle\"",
        "flour on the handlebars", "1950s", "Do not show: Castles", "2:3")
check("the prompt carries every answer, in the image tool's own kind of words", all(w.lower() in out["prompt"].lower() for w in want), out["prompt"])
check("no line of any page is in it", "secret line" not in out["prompt"] and "leaned" not in out["prompt"])
check("the version without lettering has no title or name in it", "Rosa Vale" not in out["plain"] and "No words, letters" in out["plain"])
check("before copying, it says where the words go and that the names are on it", "does not send" in out["sent"] and out["look"], out)
do("cover", person=P, scene="Tomas by the bicycle in 1951", own_feeling="like Sunday")
out = do("cover_prompt", person=P)[1]
check("a name and an exact year are pointed out", "Tomas" in " ".join(out["look"]) and "year" in " ".join(out["look"]), out["look"])
check("their own words win over a choice", "Like Sunday" in out["prompt"] and "wistful" not in out["prompt"], out["prompt"])
do("cover", person=P, scene="His medal on the table")
code, out = do("cover_prompt", person=P)
check("something they wanted kept private stops the prompt", code == 409 and "medal" in out["said"], out)
do("cover", person=P, scene="")
REPLY.update(scenes=[
    {"name": "Leaning", "scene": "A blue bicycle rests on a warm bakery wall at dawn.", "why": "It is the first thing you said."},
    {"name": "Captain", "scene": "Captain Reyes rides the bicycle.", "why": "x"},
    {"name": "Medal", "scene": "A medal hangs from the bicycle.", "why": "x"}, "nonsense"])
out = do("cover_ideas", person=P)[1]
check("ideas with a made-up name or a private subject are dropped", [r["name"] for r in out["scenes"]] == ["Leaning"], out)
check("the model saw the answers, never the pages", "secret line" not in ASKED[-1] and "bicycle" in ASKED[-1])
check("a made-up choice is refused", do("cover", person=P, look="nope")[0] == 400)
view = D.desk()
check("every question has a reason, and every choice says what it does",
      all(q["why"] and q["ask"].endswith("?") for q in view["cover_questions"])
      and all(r["about"] for rows in view["cover_choices"].values() for r in rows))
for key in C.CHOICES:
    for one in C.CHOICES[key]:
        assert do("cover", person=P, **{key: one})[0] == 200, (key, one)
check("every choice can be saved", True)
shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
