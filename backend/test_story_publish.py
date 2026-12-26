"""test_story_publish.py - family copies (jarvis_story_publish.py).

    python3 backend/test_story_publish.py
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="story-publish-"))
os.environ["JARVIS_CONFIG_DIR"] = os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
from _where import BACKEND  # noqa: E402

sys.path.insert(0, str(BACKEND))
import jarvis_story_desk as D  # noqa: E402

PASS = FAIL = 0
BOX = TMP / "Documents"
BOX.mkdir()


def check(what: str, ok, got="") -> None:
    global PASS, FAIL
    PASS, FAIL = PASS + bool(ok), FAIL + (not ok)
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else f"  -> {str(got)[:500]}"))


D.configure(folders=lambda: [str(BOX)], snapshot=lambda p, w: {"ok": True},
            allowed=lambda p: (os.path.realpath(p), str(BOX)) if os.path.realpath(p).startswith(str(BOX)) else None)


def do(verb, **body):
    return D.handle_post({"do": verb, **body})


do("setup", folder=0)
P = do("person_add", name="Rosa")[1]["person"]
check("with no pages it says to write first", do("publish_check", person=P)[0] == 409)
G = do("page_new", person=P, title="Bakery")[1]["page"]
sha = D.view({"what": "page", "person": P, "page": G})[1]["sha"]
do("page_save", person=P, page=G, was=sha, text="# Bakery\n\nThen Tomas hid under the table with Rosa. " + "The bread was warm. " * 150)
out = do("publish_check", person=P)[1]
check("it lists what is still open, and ticks nothing for anyone", not out["ready"] and [r["ok"] for r in out["rows"]] == [False, False, True, False, False]
      and all(p["answer"] == "" for p in out["people"]), out["rows"])
check("the people named are listed", "Tomas" in [p["name"] for p in out["people"]], out["people"])
check("a printer message with size and pages, and no price", "about" in out["quote"] and "$" not in str(out)
      and "5.5 x 8.5" in out["quote"], out["quote"])
check("it says it is not legal advice and orders nothing", "not legal advice" in out["said"] and "orders nothing" in out["said"])
for name in [p["name"] for p in out["people"]]:
    do("publish_set", person=P, name=name, answer="yes")
do("publish_set", person=P, own_words=True, art="ai", size="letter", binding="staple", copies=1)
out = do("publish_check", person=P)[1]
check("an AI cover gets a plain note, and sizes change the page count",
      any("AI" in n for n in out["notices"]) and "8.5 x 11" in out["quote"] and "1 copy" in out["quote"], out)
check("only the finished copy is left", [r["ok"] for r in out["rows"]] == [False, True, True, True, True], out["rows"])
for bad in ({"size": "A0"}, {"copies": 0}, {"copies": "5"}, {"name": "Tomas", "answer": "perhaps"}):
    check(f"refused: {bad}", do("publish_set", person=P, **bad)[0] == 400)
check("a name's answer can be taken back", do("publish_set", person=P, name="Tomas", answer="")[0] == 200
      and do("publish_check", person=P)[1]["rows"][1]["ok"] is False)
view = D.desk()
check("the choices are on the desk", view["print_sizes"] and view["bindings"] and view["cover_art_from"])
shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
