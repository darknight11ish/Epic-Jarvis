"""jarvis_story_book.py - "See it as a book": one person's pages laid out as real book pages,
and a PDF of them.

NEW MODULE, shipped whole (2026-12-27), part of the Story desk (jarvis_story_desk.py owns the
route). The owner's ask: see what a person's story would look like in a real book, and save it
as a PDF to print or share.

THE RULES IT KEEPS (tests: test_story_book.py)
  * The book holds the owner's own pages, word for word. It adds no story of its own.
  * Looking reads only. "Save as PDF" writes ONE new file beside the pages and never writes over one.
  * It sends, orders and pays for nothing.
  * The warnings about people who have not agreed come WITH the book; they are not printed in it.

No new library: the PDF is written here, with a serif font already on this PC (Times New Roman or
Georgia on Windows), put inside the file so it prints the same anywhere. With no such font it uses
the PDF's built-in Courier.

The apps draw the preview from the SAME lines the PDF is written from, so both show the same pages.

    python3 backend/test_story_book.py
"""
from __future__ import annotations

import base64
import os
import re
import struct
import zlib
from pathlib import Path

import jarvis_story_desk as D
import jarvis_story_publish as P
import jarvis_story_people as W

#: size id (jarvis_story_publish.SIZES) -> (width, height, type, side, top, bottom), in points.
SHAPES = {"digest": (396, 612, 11.0, 52, 56, 60),
          "trade": (432, 648, 11.5, 56, 60, 64),
          "letter": (612, 792, 13.0, 76, 72, 78)}
REGULAR, BOLD, ITALIC, BOTH = 0, 1, 2, 3
_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufeff\ufffe\uffff\ud800-\udfff]")
_MARKS = re.compile(r"(\*\*[^*]+\*\*|\*[^*\s][^*]*\*)")

# --------------------------------------------------------------------------
#   Fonts
# --------------------------------------------------------------------------

_WIN = Path(os.environ.get("WINDIR") or "C:/Windows") / "Fonts"
_NIX = Path("/usr/share/fonts/truetype")
#: (name, [regular, bold, italic, bold italic]). The first whose letters cover the whole book wins.
FAMILIES = [
    ("Times New Roman", [_WIN / f for f in ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf")]),
    ("Georgia", [_WIN / f for f in ("georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf")]),
    ("Liberation Serif", [_NIX / "liberation" / f"LiberationSerif-{s}.ttf"
                          for s in ("Regular", "Bold", "Italic", "BoldItalic")]),
    ("DejaVu Serif", [_NIX / "dejavu" / f"DejaVuSerif{s}.ttf" for s in ("", "-Bold", "-Italic", "-BoldItalic")]),
]
_LOADED: dict = {}


class TrueType:
    """Just enough of a .ttf to measure words and put the font inside a PDF."""

    def __init__(self, path: Path):
        data = path.read_bytes()
        tables = {}
        for i in range(struct.unpack_from(">H", data, 4)[0]):
            tag, _sum, at, length = struct.unpack_from(">4sIII", data, 12 + 16 * i)
            tables[tag.decode("latin-1")] = (at, length)
        head, hhea, hmtx, cmap = (tables[t][0] for t in ("head", "hhea", "hmtx", "cmap"))
        if "OS/2" in tables and struct.unpack_from(">H", data, tables["OS/2"][0] + 8)[0] & 0x000F == 2:
            raise ValueError("this font may not be put inside a file")
        em = struct.unpack_from(">H", data, head + 18)[0]
        self.data, self.scale = data, 1000.0 / em
        self.box = [round(v * self.scale) for v in struct.unpack_from(">4h", data, head + 36)]
        self.ascent, self.descent = (round(v * self.scale) for v in struct.unpack_from(">2h", data, hhea + 4))
        count = struct.unpack_from(">H", data, hhea + 34)[0]
        self.advances = [struct.unpack_from(">H", data, hmtx + 4 * i)[0] * self.scale for i in range(count)]
        self.glyphs = self._cmap(data, cmap)

    @staticmethod
    def _cmap(data: bytes, cmap: int) -> dict:
        subs = {}
        for i in range(struct.unpack_from(">H", data, cmap + 2)[0]):
            platform, encoding, at = struct.unpack_from(">HHI", data, cmap + 4 + 8 * i)
            fmt = struct.unpack_from(">H", data, cmap + at)[0]
            if platform in (0, 3) and fmt in (4, 12) and not (platform == 3 and encoding == 0):
                subs[fmt] = cmap + at
        out: dict = {}
        if 12 in subs:
            at = subs[12]
            for i in range(struct.unpack_from(">I", data, at + 12)[0]):
                first, last, glyph = struct.unpack_from(">III", data, at + 16 + 12 * i)
                for c in range(first, min(last, 0x2FFFF) + 1):
                    out[c] = glyph + c - first
            return out
        at = subs[4]
        wide = struct.unpack_from(">H", data, at + 6)[0]
        for seg in range(0, wide, 2):
            last = struct.unpack_from(">H", data, at + 14 + seg)[0]
            first = struct.unpack_from(">H", data, at + 16 + wide + seg)[0]
            delta = struct.unpack_from(">H", data, at + 16 + 2 * wide + seg)[0]
            where = at + 16 + 3 * wide + seg
            offset = struct.unpack_from(">H", data, where)[0]
            for c in range(first, min(last, 0xFFFE) + 1):
                if offset:
                    glyph = struct.unpack_from(">H", data, where + offset + 2 * (c - first))[0]
                    glyph = (glyph + delta) & 0xFFFF if glyph else 0
                else:
                    glyph = (c + delta) & 0xFFFF
                if glyph:
                    out[c] = glyph
        return out

    def has(self, ch: str) -> bool:
        return ord(ch) in self.glyphs

    def advance(self, glyph: int) -> float:
        return self.advances[min(glyph, len(self.advances) - 1)]

    def width(self, text: str) -> float:
        return sum(self.advance(self.glyphs.get(ord(c), 0)) for c in text)


class Courier:
    """The PDF's built-in typewriter font: every letter is the same width."""

    def has(self, ch: str) -> bool:
        return bool(ch.encode("cp1252", "ignore"))

    def width(self, text: str) -> float:
        return 600.0 * len(text)


def _load(path: Path) -> TrueType:
    key = str(path)
    if key not in _LOADED:
        _LOADED[key] = TrueType(path)
    return _LOADED[key]


def fonts_named(name: str) -> list:
    """The four fonts of one family by name (Courier when it is not one of the files)."""
    for family, paths in FAMILIES:
        if family == name:
            return [_load(p) for p in paths]
    return [Courier()] * 4


def family_for(text: str) -> tuple:
    """(name, [four fonts], letters it cannot draw)."""
    letters = {c for c in text if not c.isspace()}
    best = None
    for name, paths in FAMILIES:
        if not all(p.is_file() for p in paths):
            continue
        try:
            first = _load(paths[0])
            missing = sum(1 for c in letters if not first.has(c))
            if best is None or missing < best[2]:
                best = (name, paths, missing)
            if not missing:
                break
        except (OSError, ValueError, KeyError, struct.error):
            continue
    if best:
        try:
            return best[0], [_load(p) for p in best[1]], best[2]
        except (OSError, ValueError, KeyError, struct.error):
            pass
    plain = Courier()
    return "Courier", [plain] * 4, sum(1 for c in letters if not plain.has(c))


# --------------------------------------------------------------------------
#   Laying the pages out
# --------------------------------------------------------------------------

def words_of(text: str, style: int = REGULAR) -> list:
    """Words, each a list of (text, style): **bold** and *italic* as the Word copy reads them."""
    words, word = [], []
    for piece in _MARKS.split(_BAD.sub("", text)):
        mark = style
        if piece.startswith("**") and len(piece) > 4 and piece.endswith("**"):
            piece, mark = piece[2:-2], style | BOLD
        elif len(piece) > 2 and re.fullmatch(r"\*[^*]+\*", piece):
            piece, mark = piece[1:-1], style | ITALIC
        for bit in re.split(r"(\s+)", piece):
            if bit.isspace():
                if word:
                    words.append(word)
                    word = []
            elif bit:
                word.append((bit, mark))
    if word:
        words.append(word)
    return words


class Setter:
    def __init__(self, size_id: str, fonts: list):
        self.width, self.height, self.size, self.side, self.top, self.bottom = SHAPES[size_id]
        self.fonts = fonts
        self.lead = round(self.size * 1.42, 2)
        self.room = self.width - 2 * self.side
        self.foot = self.height - self.bottom

    def measure(self, word: list, size: float) -> float:
        return sum(self.fonts[s].width(t) for t, s in word) * size / 1000.0

    def _cut(self, word: list, size: float, room: float) -> list:
        """A word wider than the line, cut into pieces that fit."""
        if self.measure(word, size) <= room:
            return [word]
        out, now = [], []
        for text, style in word:
            for ch in text:
                if now and self.measure(now + [(ch, style)], size) > room:
                    out.append(now)
                    now = []
                if now and now[-1][1] == style:
                    now[-1] = (now[-1][0] + ch, style)
                else:
                    now.append((ch, style))
        return out + [now] if now else out

    def lines(self, words: list, size: float, *, indent: float = 0.0, align: str = "justify") -> list:
        """[[x, w, style, text], ...] for each line."""
        space = self.fonts[REGULAR].width(" ") * size / 1000.0
        rows, row, used = [], [], indent
        for word in (bit for w in words for bit in self._cut(w, size, self.room - indent)):
            wide = self.measure(word, size)
            if row and used + space + wide > self.room:
                rows.append((row, used))
                row, used = [], 0.0
            used += (space if row else 0.0) + wide
            row.append(word)
        if row:
            rows.append((row, used))
        out = []
        for n, (row, used) in enumerate(rows):
            gap = space
            lead_in = indent if n == 0 else 0.0
            if align == "justify" and n < len(rows) - 1 and len(row) > 1:
                wider = space + (self.room - used) / (len(row) - 1)
                gap = wider if wider <= space * 3.2 else space
            x = self.side + lead_in
            if align == "center":
                x = (self.width - used) / 2
            runs = []
            for word in row:
                for text, style in word:
                    wide = self.fonts[style].width(text) * size / 1000.0
                    runs.append([round(x, 2), round(wide, 2), style, text])
                    x += wide
                x += gap
            out.append(runs)
        return out


class Pages:
    def __init__(self, setter: Setter):
        self.s = setter
        self.pages: list = []
        self.y = 0.0

    def new(self, kind: str) -> None:
        self.pages.append({"kind": kind, "n": "", "lines": []})
        self.y = self.s.top + self.s.size

    def put(self, runs: list, size: float, y: float = None) -> None:
        at = self.y if y is None else y
        self.pages[-1]["lines"].append({"y": round(at, 2), "s": round(size, 2), "r": runs})

    def fit(self) -> int:
        """How many more body lines this page takes."""
        return int((self.s.foot - self.y) // self.s.lead) + 1 if self.y <= self.s.foot else 0

    def block(self, rows: list, size: float) -> None:
        """A paragraph, without leaving one line of it alone at the foot or the head of a page."""
        kind = self.pages[-1]["kind"]
        while rows:
            take, room = len(rows), self.fit()
            if take > room:
                take = room
                if len(rows) - take == 1:
                    take -= 1
                if take == 1 and self.pages[-1]["lines"]:
                    take = 0
                take = max(take, 0)
            for runs in rows[:take]:
                self.put(runs, size)
                self.y += self.s.lead
            rows = rows[take:]
            if rows:
                self.new(kind)


def _chapters(pages: list) -> list:
    """(heading, [blocks]) for each page file, read the way the Word copy reads it."""
    out = []
    for name, text in pages:
        blocks = [b.strip() for b in re.split(r"\n\s*\n", D.apart(text)) if b.strip()]
        head = name
        if blocks and re.match(r"#\s+", blocks[0]):
            first, _, rest = blocks[0].partition("\n")
            head = first.lstrip("# ").strip() or name
            blocks[:1] = [rest.strip()] if rest.strip() else []
        out.append((head, blocks))
    return out


def layout(name: str, cover: dict, pages: list, size_id: str) -> dict:
    """The whole book. `pages` is [(file name without ending, its words)] in the owner's order."""
    size_id = size_id if size_id in SHAPES else "digest"
    title = str(cover.get("title") or "").strip() or f"The stories of {name}"
    subtitle = str(cover.get("subtitle") or "").strip()
    author = str(cover.get("author") or "").strip()
    everything = " ".join([title, subtitle, author, "Contents", *(f"{a}\n{b}" for a, b in pages)])
    everything = re.sub(r"[*#]", " ", _BAD.sub("", everything)) + "*0123456789"
    family, fonts, missing = family_for(everything)
    s = Setter(size_id, fonts)
    body, size = Pages(s), s.size
    starts = []
    for head, blocks in _chapters(pages):
        body.new("text")
        starts.append((head, len(body.pages)))
        body.y = s.top + (s.foot - s.top) * 0.12
        for runs in s.lines(words_of(head, BOLD), size * 1.6, align="center"):
            body.put(runs, size * 1.6)
            body.y += size * 1.6 * 1.3
        body.y += s.lead * 1.5
        fresh = True                                        # no indent after a heading or a break
        for block in blocks:
            if re.fullmatch(r"[\s*#_\-~]+", block):
                if body.fit() < 3:
                    body.new("text")
                for runs in s.lines(words_of("* * *"), size, align="center"):
                    body.y += s.lead * 0.5
                    body.put(runs, size)
                    body.y += s.lead * 1.5
                fresh = True
            elif re.match(r"#{1,6}\s+", block):
                rows = s.lines(words_of(re.sub(r"^#{1,6}\s+", "", " ".join(block.split())), BOLD), size * 1.1,
                               align="left")
                if body.fit() < len(rows) + 3:
                    body.new("text")
                elif body.pages[-1]["lines"]:
                    body.y += s.lead * 0.6
                body.block(rows, size * 1.1)
                body.y += s.lead * 0.2
                fresh = True
            else:
                body.block(s.lines(words_of(block), size, indent=0.0 if fresh else size * 1.6), size)
                fresh = False
    for n, page in enumerate(body.pages, 1):
        page["n"] = str(n)

    front = Pages(s)

    def centred(words, style, big, y):
        for runs in s.lines(words_of(words, style), big, align="center"):
            front.put(runs, big, y)
            y += big * 1.3
        return y

    front.new("cover")
    y = centred(title, BOLD, size * 2.4, s.height * 0.3)
    if subtitle:
        centred(subtitle, ITALIC, size * 1.35, y + size)
    if author:
        centred(author, REGULAR, size * 1.3, s.height * 0.82)
    front.new("title")
    y = centred(title, BOLD, size * 1.8, s.height * 0.33)
    if subtitle:
        y = centred(subtitle, ITALIC, size * 1.2, y + size)
    if author:
        centred(author, REGULAR, size * 1.15, y + size * 3)
    if len(starts) > 1:
        front.new("contents")
        for runs in s.lines(words_of("Contents", BOLD), size * 1.4, align="center"):
            front.put(runs, size * 1.4)
        front.y += s.lead * 2.5
        for head, page_no in starts:
            if front.fit() < 1:
                front.new("contents")
            text = " ".join(head.split())
            number = str(page_no)
            wide = fonts[REGULAR].width(number) * size / 1000.0
            room = s.room - wide - size * 2
            if fonts[REGULAR].width(text) * size / 1000.0 > room:
                while text and fonts[REGULAR].width(text + "...") * size / 1000.0 > room:
                    text = text[:-1]
                text = text.rstrip() + "..."
            front.put([[round(s.side, 2), round(fonts[REGULAR].width(text) * size / 1000.0, 2), REGULAR, text],
                       [round(s.width - s.side - wide, 2), round(wide, 2), REGULAR, number]], size)
            front.y += s.lead * 1.25
    for page in body.pages:
        wide = fonts[REGULAR].width(page["n"]) * size * 0.9 / 1000.0
        page["lines"].append({"y": round(s.height - s.bottom / 2.4, 2), "s": round(size * 0.9, 2),
                              "r": [[round((s.width - wide) / 2, 2), round(wide, 2), REGULAR, page["n"]]]})
    out = front.pages + body.pages
    if (len(out) - 1) % 2:                                   # the inside of a book has an even count
        out.append({"kind": "blank", "n": "", "lines": []})
    return {"title": title, "author": author, "size": size_id, "width": s.width, "height": s.height,
            "font": family, "missing": missing, "pages": out, "inside": len(out) - 1}


# --------------------------------------------------------------------------
#   The PDF
# --------------------------------------------------------------------------

def _pdf_text(words: str) -> str:
    return "<" + (b"\xfe\xff" + words.encode("utf-16-be", "replace")).hex() + ">"


def pdf(book: dict) -> bytes:
    """The laid-out book as a PDF, one sheet for each page."""
    fonts = fonts_named(book["font"])
    objects: list = [b"", b""]                              # 1 catalog, 2 page tree

    def add(body) -> int:
        objects.append(body if isinstance(body, bytes) else body.encode("latin-1"))
        return len(objects)

    def stream(data: bytes, extra: str = "") -> int:
        packed = zlib.compress(data, 6)
        return add(f"<< /Length {len(packed)} /Filter /FlateDecode{extra} >>\nstream\n".encode("latin-1")
                   + packed + b"\nendstream")

    used: dict = {}
    for page in book["pages"]:
        for line in page["lines"]:
            for run in line["r"]:
                used.setdefault(run[2], set()).update(run[3])
    names = []
    for style in sorted(used):
        font = fonts[style]
        if isinstance(font, Courier):
            base = ("Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique")[style]
            names.append((style, add(f"<< /Type /Font /Subtype /Type1 /BaseFont /{base} "
                                     f"/Encoding /WinAnsiEncoding >>")))
            continue
        glyphs = {}
        for ch in sorted(used[style]):
            glyphs.setdefault(font.glyphs.get(ord(ch), 0), ch)
        base = f"AAAAA{'ABCD'[style]}+AtlasBook{style}"
        file_no = stream(font.data, f" /Length1 {len(font.data)}")
        box = " ".join(str(v) for v in font.box)
        desc = add(f"<< /Type /FontDescriptor /FontName /{base} /Flags {70 if style & ITALIC else 6} "
                   f"/FontBBox [{box}] /ItalicAngle {-12 if style & ITALIC else 0} /Ascent {font.ascent} "
                   f"/Descent {font.descent} /CapHeight {font.ascent} /StemV {120 if style & BOLD else 80} "
                   f"/FontFile2 {file_no} 0 R >>")
        widths = " ".join(f"{g} [{round(font.advance(g))}]" for g in sorted(glyphs))
        child = add(f"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /{base} /CIDSystemInfo << /Registry (Adobe) "
                    f"/Ordering (Identity) /Supplement 0 >> /FontDescriptor {desc} 0 R /CIDToGIDMap /Identity "
                    f"/W [{widths}] >>")
        rows = [f"<{g:04x}> <{ch.encode('utf-16-be').hex()}>" for g, ch in sorted(glyphs.items()) if g]
        chunks = "".join(f"{len(rows[i:i + 100])} beginbfchar\n" + "\n".join(rows[i:i + 100]) + "\nendbfchar\n"
                         for i in range(0, len(rows), 100))
        back = stream(("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n/CMapName /Adobe-Identity-UCS "
                       "def\n/CMapType 2 def\n1 begincodespacerange\n<0000> <ffff>\nendcodespacerange\n" + chunks +
                       "endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend").encode("latin-1"))
        names.append((style, add(f"<< /Type /Font /Subtype /Type0 /BaseFont /{base} /Encoding /Identity-H "
                                 f"/DescendantFonts [{child} 0 R] /ToUnicode {back} 0 R >>")))
    resources = "<< /Font << " + " ".join(f"/F{style} {n} 0 R" for style, n in names) + " >> >>"

    def shown(style: int, text: str) -> str:
        font = fonts[style]
        if isinstance(font, Courier):
            return text.encode("cp1252", "replace").hex()
        return "".join(f"{font.glyphs.get(ord(c), 0):04x}" for c in text)

    kids = []
    for page in book["pages"]:
        ops = []
        for line in page["lines"]:
            for x, _w, style, text in line["r"]:
                ops.append(f"BT /F{style} {line['s']} Tf 1 0 0 1 {x} {round(book['height'] - line['y'], 2)} Tm "
                           f"<{shown(style, text)}> Tj ET")
        content = stream("\n".join(ops).encode("latin-1"))
        kids.append(add(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {book['width']} {book['height']}] "
                        f"/Resources {resources} /Contents {content} 0 R >>"))
    info = add(f"<< /Title {_pdf_text(book['title'])} /Author {_pdf_text(book['author'])} /Producer (Atlas) >>")
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = (f"<< /Type /Pages /Count {len(kids)} /Kids [" + " ".join(f"{k} 0 R" for k in kids)
                  + "] >>").encode("latin-1")
    out = bytearray(b"%PDF-1.6\n%\xe2\xe3\xcf\xd3\n")
    spots = []
    for number, body in enumerate(objects, 1):
        spots.append(len(out))
        out += f"{number} 0 obj\n".encode("latin-1") + body + b"\nendobj\n"
    table = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("latin-1")
    out += "".join(f"{at:010d} 00000 n \n" for at in spots).encode("latin-1")
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info {info} 0 R >>\n"
            f"startxref\n{table}\n%%EOF\n").encode("latin-1")
    return bytes(out)


# --------------------------------------------------------------------------
#   What the Story desk asks for
# --------------------------------------------------------------------------

def of(folder: Path, notes: dict) -> tuple:
    """(the laid-out book, the warnings that go with it) for one person."""
    files = D._in_order(folder, notes)
    if not files:
        raise D.Refused("There are no pages yet. Write one first, on the Write tab.", 409)
    pages = [(p.stem, D._page_text(D._inside(p))[0]) for p in files]
    name = str(notes["profile"].get("called") or "").strip() or folder.name
    book = layout(name, D._cover()._saved(notes), pages, P._kept(notes)["size"])
    warn = []
    left = W.not_agreed(notes, files) if notes["share"] != "us" else 0
    if left:
        warn.append(f"{left} page{' is' if left == 1 else 's are'} not marked as agreed yet. Read "
                    f"{'it' if left == 1 else 'them'} to {name} before you share this.")
    answers = P._kept(notes)["people"]
    text = "\n\n".join(t for _n, t in pages)
    waiting = [r["name"] for r in D.people_named(text, D._all_said(folder)) if answers.get(r["name"], "") in ("", "change")]
    if waiting:
        warn.append("Atlas noticed these names, and they are not sorted out yet: " + ", ".join(waiting[:8])
                    + ". Answer for each under \"Print family copies\". The list may include places, and can miss a name.")
    warn.extend(D.left_out_warning(folder, notes, files))
    if book["missing"]:
        warn.append(f"{book['missing']} letter{'s' if book['missing'] != 1 else ''} in these pages can't be drawn "
                    f"in the {book['font']} font, so check those words.")
    return book, warn


def book_view(pid) -> dict:
    folder = D._person(pid)
    book, warn = of(folder, D._notes(folder))
    sizes = P.SIZES[book["size"]]
    return {"ok": True, **book, "warnings": warn, "size_name": sizes[0],
            "said": f"{book['inside']} pages inside, plus the cover, at {sizes[0]}."}


def book_pdf(body: dict) -> dict:
    """The owner's press: ONE new PDF of the book, beside their pages."""
    folder, notes = W._open(body)
    book, warn = of(folder, notes)
    stem = D._clean_name(book["title"], 80) or f"{folder.name} - book"
    target = D._free_path(folder, stem, ".pdf")
    data = pdf(book)
    with open(target, "xb") as handle:
        handle.write(data)
    said = (f"Saved {target.name} in {folder.name}'s folder: {book['inside']} pages and a cover, "
            f"{P.SIZES[book['size']][0]}. Nothing was sent anywhere.")
    # The warnings are already on the screen, so they are not said twice.
    if warn:
        said += " Check the warnings on screen before you print."
    return {"said": said, "file": target.name, "bytes": len(data)}


def pdf_piece(pid, name, start) -> dict:
    """One piece of a saved book, so the phone can keep a copy. Only a PDF in that person's folder."""
    folder = D._person(pid)
    wanted = Path(str(name or "")).name
    path = folder / wanted
    if not wanted.lower().endswith(".pdf") or path.is_symlink() or not path.is_file():
        raise D.Refused("That file is not there any more.", 404)
    path = D._inside(path)
    size = path.stat().st_size
    try:
        at = max(0, int(start or 0))
    except (TypeError, ValueError):
        at = 0
    with open(path, "rb") as handle:
        handle.seek(at)
        data = handle.read(W.FILE_PIECE)
    after = at + len(data)
    return {"ok": True, "name": wanted, "size": size, "data": base64.b64encode(data).decode("ascii"),
            "next": after if data and after < size else 0}


DOS = {"book_pdf": book_pdf}
