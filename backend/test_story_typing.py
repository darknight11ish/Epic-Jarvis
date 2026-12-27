"""test_story_typing.py - "Type out this page" (jarvis_story_typing.py).

    python3 backend/test_story_typing.py

No network and no model: the readers and the safety door are stand-ins, and every person and
page in here is made up.
"""
from __future__ import annotations

import io
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="story-typing-"))
os.environ["JARVIS_CONFIG_DIR"] = os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
from _where import BACKEND  # noqa: E402

sys.path.insert(0, str(BACKEND))
import jarvis_story_desk as D  # noqa: E402
import jarvis_story_typing as Y  # noqa: E402

PASS = FAIL = 0
BOX = TMP / "Documents"
BOX.mkdir()


def check(what: str, ok, got="") -> None:
    global PASS, FAIL
    if ok:
        PASS += 1
    else:
        FAIL += 1
        print(f"  FAIL  {what}: {got!r}")


def in_box(path: str):
    real = os.path.realpath(path)
    return (real, str(BOX)) if real.startswith(os.path.realpath(BOX)) else None


D.configure(allowed=in_box, folders=lambda: [str(BOX)], snapshot=lambda p, w: {"ok": True})


def post(body: dict) -> tuple:
    return D.handle_post(body)


# ---- marking what to check (no files, no model) ----------------------------

got = Y.mark_up("We moved to Tulsa in the spring.\nMother cried.",
                "We moved to Talca in the spring.\nMother cried.")
check("a disagreement shows both readings, in the first one's lines",
      got == "We moved to Tulsa [? or: Talca] in the spring.\nMother cried.", got)
got = Y.mark_up("The barn burned [?] that year.", "the barn burned that year")
check("the model's own doubt is kept; capitals and punctuation are not a disagreement",
      got == "The barn burned [?] that year.", got)
got = Y.mark_up("The barn burned that year.", "The barn burned [?] that year.")
check("a doubt only the second reading had is marked too", got == "The barn burned [?] that year.", got)
got = Y.mark_up("Dear Ann, love.", "Dear Ann, with all my love.")
check("words only the second reading saw are offered", "[? maybe missing: with all my]" in got, got)
got = Y.mark_up("Dear Ann, we are well.", "Dear Ann, are well.")
check("words only the first reading saw are marked", got == "Dear Ann, we [?] are well.", got)
check("a code fence around the answer is dropped", Y.tidy("```text\nHello [ ?]\n```") == "Hello[?]",
      Y.tidy("```text\nHello [ ?]\n```"))
check("marks are counted", Y.marks("a [?] b [? or: c] [unreadable] d") == 3)

# ---- the desk ---------------------------------------------------------------

try:
    from PIL import Image
except ImportError:
    print("  SKIP  the desk half needs Pillow")
    Image = None

if Image is not None:
    post({"do": "setup", "folder": 0})
    code, made = post({"do": "person_add", "name": "Nana Test"})
    pid = made["person"]
    folder = D._person(pid)
    (folder / "files").mkdir(exist_ok=True)
    buf = io.BytesIO()
    page = Image.new("RGB", (3000, 2000), (230, 220, 190))
    page.paste((70, 60, 110), (200, 200, 2800, 400))
    page.save(buf, "JPEG")
    photo = folder / "files" / "letter 1.jpg"
    photo.write_bytes(buf.getvalue())
    (folder / "files" / "deed.pdf").write_bytes(b"%PDF-1.4")
    fid = D._id("x", "letter 1.jpg")

    seen: list = []

    def reader(name, words):
        def read(png):
            seen.append((name, png))
            return words, False
        return {"model": name, "read": read}

    both = [reader("first", "We moved to Tulsa."), reader("second", "We moved to Talca.")]
    Y.configure(readers=lambda: both, clean=lambda png: {"png": png}, spawn=lambda work: work())

    code, out = D.view({"what": "typed", "person": pid, "file": fid})
    check("a photo starts with nothing typed", code == 200 and out["state"] == "none", out)

    code, out = post({"do": "type_start", "person": pid, "file": fid})
    check("reading starts", code == 200 and out["state"] == "reading", out)
    code, out = D.view({"what": "typed", "person": pid, "file": fid})
    check("then the words are there, marked",
          out["state"] == "done" and out["text"] == "We moved to Tulsa. [? or: Talca]\n", out)
    check("one place to check", out["marks"] == 1, out)
    typed = folder / "files" / "letter 1 - typed.txt"
    check("saved as a text file beside the photo", typed.is_file())
    check("the photo is unchanged", photo.read_bytes() == buf.getvalue())
    check("nothing went into the story pages", not list((folder / "writing").glob("*"))
          if (folder / "writing").is_dir() else True)
    shown = Image.open(io.BytesIO(seen[0][1]))
    check("the model is shown a smaller copy", max(shown.size) == Y.SIDE and shown.format == "PNG",
          shown.size)

    code, view = D.view({"what": "person", "person": pid})
    rows = {f["name"]: f for f in view["files"]} if "files" in view else {}
    check("the file list says which photo has typed words", rows.get("letter 1.jpg", {}).get("typed") is True,
          rows)

    code, out = D.view({"what": "typed", "person": pid, "file": fid})
    code, saved = post({"do": "typed_save", "person": pid, "file": fid, "text": "We moved to Tulsa.\n",
                        "was": out["sha"]})
    check("a correction saves", code == 200 and saved["marks"] == 0, saved)
    code, again = post({"do": "typed_save", "person": pid, "file": fid, "text": "x", "was": out["sha"]})
    check("an old version cannot overwrite a newer one", code == 409, again)

    one = [reader("only", "Hello there.")]
    seen.clear()
    Y.configure(readers=lambda: one, clean=lambda png: {"png": png}, spawn=lambda work: work())
    code, out = post({"do": "type_start", "person": pid, "file": fid})
    check("one model reads twice, the second time from a different copy",
          len(seen) == 2 and seen[0][1] != seen[1][1], [s[0] for s in seen])
    check("an earlier typed file is never written over",
          typed.read_text(encoding="utf-8") == "We moved to Tulsa.\n"
          and len(list((folder / "files").glob("letter 1 - typed*.txt"))) == 2)

    Y.configure(readers=lambda: [], clean=lambda png: {"png": png}, spawn=lambda work: work())
    code, out = post({"do": "type_start", "person": pid, "file": fid})
    check("no model that can see: said plainly", code == 409 and out["said"] == Y.CANT_SEE, out)

    asked: list = []

    def never(png):
        asked.append(1)
        return "x", False

    Y.configure(readers=lambda: [{"model": "m", "read": never}], clean=lambda png: {"png": None},
                spawn=lambda work: work())
    post({"do": "type_start", "person": pid, "file": fid})
    code, out = D.view({"what": "typed", "person": pid, "file": fid})
    check("a photo that cannot be checked is shown to no model",
          out["state"] == "failed" and out["said"] == Y.NOT_CHECKED and not asked, out)

    code, out = post({"do": "type_start", "person": pid, "file": D._id("x", "deed.pdf")})
    check("only a photo is typed out", code == 409 and out["said"] == Y.NOT_A_PHOTO, out)

    held: list = []
    Y.configure(readers=lambda: one, clean=lambda png: {"png": png}, spawn=held.append)
    post({"do": "type_start", "person": pid, "file": fid})
    code, out = post({"do": "type_start", "person": pid, "file": fid})
    check("one page at a time", code == 409 and out["said"] == Y.BUSY, out)
    held[0]()

    # The real readers refuse anything that is not on this PC.
    try:
        Y._post("http://example.com/api/chat", {}, 1.0)
        check("never another computer", False)
    except ValueError:
        check("never another computer", True)

shutil.rmtree(TMP, ignore_errors=True)
print(f"{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
