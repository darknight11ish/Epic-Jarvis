"""test_story_book.py - "See it as a book" and its PDF (jarvis_story_book.py).

    python3 backend/test_story_book.py
"""
from __future__ import annotations

import base64
import os
import re
import shutil
import sys
import tempfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="story-book-"))
os.environ["JARVIS_CONFIG_DIR"] = os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
from _where import BACKEND  # noqa: E402

sys.path.insert(0, str(BACKEND))
import jarvis_story_book as B  # noqa: E402
import jarvis_story_desk as D  # noqa: E402
import jarvis_story_people as W  # noqa: E402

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


def words(book) -> str:
    return " ".join(r[3] for p in book["pages"] for line in p["lines"] for r in line["r"])


def readable(data: bytes) -> bool:
    """The cross-reference table points at every object, and every packed stream unpacks."""
    table = int(re.search(rb"startxref\n(\d+)\n%%EOF", data).group(1))
    if data[table:table + 4] != b"xref":
        return False
    spots = re.findall(rb"(\d{10}) 00000 n ", data[table:])
    if any(not data[int(at):].startswith(f"{n} 0 obj".encode()) for n, at in enumerate(spots, 1)):
        return False
    for m in re.finditer(rb"/Length (\d+) /Filter /FlateDecode[^\n]*>>\nstream\n", data):
        zlib.decompress(data[m.end():m.end() + int(m.group(1))])
    return data.startswith(b"%PDF-")


do("setup", folder=0)
P = do("person_add", name="Rosa")[1]["person"]
check("with no pages it says to write first", D.view({"what": "book", "person": P})[0] == 409
      and do("book_pdf", person=P)[0] == 409)


def page(title, text):
    g = do("page_new", person=P, title=title)[1]["page"]
    sha = D.view({"what": "page", "person": P, "page": g})[1]["sha"]
    do("page_save", person=P, page=g, was=sha, text=text)


BODY = "Then **Tomas** hid under the *table* with Rosa. " + "The bread was warm and the night was long. " * 60
page("Bakery", "# The bakery\n\n" + BODY + "\n\n***\n\n## Later\n\n" + BODY)
page("River", BODY + "\n\n" + "x" * 400)

code, book = D.view({"what": "book", "person": P})
check("it answers with the pages", code == 200 and book["pages"][0]["kind"] == "cover", book.get("said"))
check("cover, title, contents, then the story", [p["kind"] for p in book["pages"][:4]]
      == ["cover", "title", "contents", "text"], [p["kind"] for p in book["pages"]])
check("the inside has an even number of pages", book["inside"] % 2 == 0 and book["inside"] == len(book["pages"]) - 1)
check("story pages are numbered from 1", [p["n"] for p in book["pages"] if p["kind"] == "text"][:2] == ["1", "2"])
check("their words, bold and italic marks read, not printed", "Tomas" in words(book) and "**" not in words(book)
      and "bakery" in words(book) and any(r[2] == B.BOLD and r[3] == "Tomas" for p in book["pages"]
                                          for line in p["lines"] for r in line["r"]))
check("nothing runs off the page", all(r[0] >= 0 and r[0] + r[1] <= book["width"] + 0.5 and 0 < line["y"] <= book["height"]
                                       for p in book["pages"] for line in p["lines"] for r in line["r"]))
check("a named person not asked yet is said beside the book", any("Tomas" in w for w in book["warnings"]), book["warnings"])
check("the warning is not printed inside", "sort out" not in words(book))
do("person_set", person=P, share="family")
check("pages not agreed are said once the story is for others",
      any("not marked as agreed" in w for w in D.view({"what": "book", "person": P})[1]["warnings"]))

check("looking writes nothing", not list((BOX / D.DESK_FOLDER / "Rosa").glob("*.pdf")))
do("cover", person=P, title="Bread and River", subtitle="As she told it", author="Alex")
small = book["inside"]
do("publish_set", person=P, size="letter")
big = D.view({"what": "book", "person": P})[1]
check("the chosen size and the cover words are used", big["width"] == 612 and big["inside"] <= small
      and "Bread" in words(big) and "Alex" in words(big), (big["width"], big["inside"], small))
check("the print check counts the same pages", do("publish_check", person=P)[1]["pages"] == big["inside"])

code, out = do("book_pdf", person=P)
made = BOX / D.DESK_FOLDER / "Rosa" / out.get("file", "?")
check("Save writes a PDF beside their pages", code == 200 and made.name == "Bread and River.pdf" and made.is_file(), out)
data = made.read_bytes()
check("the PDF holds together", readable(data))
check("one sheet for each page", f"/Count {big['inside'] + 1} ".encode() in data)
check("the answer says where, and points at the warnings on screen", "Rosa's folder" in out["said"]
      and "warnings on screen" in out["said"] and "Tomas" not in out["said"]
      and "Tomas" in " ".join(D.view({"what": "book", "person": P})[1]["warnings"]), out["said"])
second = do("book_pdf", person=P)[1]["file"]
check("a second save never writes over the first", second == "Bread and River (2).pdf" and made.read_bytes() == data)

got, at = b"", 0
while True:
    piece = D.view({"what": "book_pdf", "person": P, "file": made.name, "from": str(at)})[1]
    got += base64.b64decode(piece["data"])
    at = piece["next"]
    if not at:
        break
check("the phone can fetch it in pieces", got == data)
for bad in ("../story-notes.json", "story-notes.json", "nothing.pdf", ""):
    check(f"only a saved book is handed out: {bad!r}", D.view({"what": "book_pdf", "person": P, "file": bad})[0] == 404)

# with no font on the PC at all, the built-in Courier still makes a readable file
kept, B.FAMILIES = B.FAMILIES, []
plain = B.layout("Rosa", {}, [("One", "Plain words, “quoted”. Łódź.")], "digest")
check("without a font it uses Courier and says which letters it cannot draw", plain["font"] == "Courier"
      and plain["missing"] == 2 and readable(B.pdf(plain)), (plain["font"], plain["missing"]))
B.FAMILIES = kept
check("a serif font is put inside when the PC has one", B.layout("Rosa", {}, [("One", "Hi")], "digest")["font"] == "Courier"
      or b"/FontFile2" in data)

# the chat sentences
for said, what in (("show me Rosa's story as a book", "book"), ("what would Rosa's story look like in a real book", "book"),
                   ("turn Rosas story into a book", "book"), ("save Rosa's story as a PDF", "pdf"),
                   ("can you make a pdf of Rosa's story please", "pdf")):
    heard = W.hear(said)
    check(f"chat: {said!r}", heard and heard.get("book") == what and W.opens_book(heard) == P, heard)
check("chat: a stranger's story is left to the model", W.hear("show me Harry Potter's story as a book") is None)
check("chat: the answer is code's own words", W.answer(W.hear("show me Rosa's story as a book")).startswith("Opening Rosa"))

import jarvis_quick as Q  # noqa: E402
route = Q.route_fields(Q._run_story_checkin(W.hear("show me Rosa's story as a book")))
check("chat: the app that asked is told which book to open", route.get("story_book") == P
      and route.get("open_brain") == "stories" and route.get("gate") == "private", route)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
