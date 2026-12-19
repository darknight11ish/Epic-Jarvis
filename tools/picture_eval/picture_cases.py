"""picture_cases.py - the made-up pictures the picture test uses, drawn in
memory with Pillow (no picture file is kept in the repository), and a
stand-in text reader for machines that have no real one.

Every case is a list of WORDS, each with its text, its box in pixels and the
line it belongs to, plus the questions asked of it:

  * finds   - "where is X": the word(s) that must be found;
  * zooms   - "zoom into <place>": words that must be read in that part, and
              words that must NOT be (a secret that has to come back hidden).

Two ways to draw a case:

  * draw_text(case)   - real letters (Pillow's own font). For a real reader:
                        Windows' text recognition or RapidOCR, on the owner's PC.
  * draw_blocks(case) - every word a solid block of its own colour. Together
                        with block_reader() this is a STAND-IN for a text
                        reader that works anywhere: it "reads" a word wherever
                        its colour is, so a cut-out and enlarged part is read
                        at its new place. It tests the cutting, enlarging,
                        finding and the secret blackout - never how well a
                        real reader reads letters.

Used by backend/test_picture_look.py (stand-in only) and
tools/picture_eval/run_picture_eval.py (both).
"""
from __future__ import annotations

import io

# A made-up key in the GitHub shape, so jarvis_secrets is sure to hide it.
FAKE_KEY = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"

CASES = [
    {
        "id": "settings",
        "what": "a settings screen: a title, labels, two buttons at the bottom right, tiny print",
        "size": (1280, 800),
        "words": [
            ("Atlas", 40, 24, 120, 34, 0), ("settings", 170, 24, 170, 34, 0),
            ("Server", 60, 140, 110, 26, 1), ("address", 180, 140, 130, 26, 1),
            ("127.0.0.1:8765", 340, 140, 240, 26, 1),
            ("Model", 60, 200, 100, 26, 2), ("qwen3.5:9b", 340, 200, 190, 26, 2),
            ("Total:", 980, 60, 110, 28, 3), ("42.10", 1100, 60, 100, 28, 3),
            ("Cancel", 880, 720, 130, 40, 4), ("Save", 1050, 720, 110, 40, 4),
            ("build", 40, 772, 30, 9, 5), ("seven", 74, 772, 34, 9, 5),
        ],
        "finds": [("Save button", ["Save"]), ("Total", ["Total:"]),
                  ("server address", ["Server", "address"]), ("Cancel", ["Cancel"])],
        "zooms": [("bottom right", ["Cancel", "Save"], []),
                  ("top right", ["Total:", "42.10"], []),
                  ("bottom left corner", ["build", "seven"], [])],
    },
    {
        "id": "receipt",
        "what": "a tall receipt: Subtotal above Total, so an exact match must win",
        "size": (600, 1400),
        "words": [
            ("Corner", 40, 40, 120, 30, 0), ("Shop", 170, 40, 90, 30, 0),
            ("Milk", 40, 200, 70, 24, 1), ("2.50", 470, 200, 80, 24, 1),
            ("Bread", 40, 250, 90, 24, 2), ("3.20", 470, 250, 80, 24, 2),
            ("Subtotal", 40, 1100, 150, 26, 3), ("5.70", 470, 1100, 80, 26, 3),
            ("Total", 40, 1160, 100, 30, 4), ("6.10", 470, 1160, 80, 30, 4),
            ("Thank", 200, 1340, 60, 14, 5), ("you", 266, 1340, 40, 14, 5),
        ],
        "finds": [("Total", ["Total"]), ("Bread", ["Bread"]), ("thank you", ["Thank", "you"])],
        "zooms": [("bottom", ["Subtotal", "Total", "6.10"], ["Milk"]),
                  ("top", ["Corner", "Shop", "Milk"], ["Total"])],
    },
    {
        "id": "busy",
        "what": "a busy dashboard: a grid of 24 labels, one of them to be found",
        "size": (1600, 900),
        "words": [(f"{name}", 60 + (i % 6) * 250, 80 + (i // 6) * 200, 150, 24, i // 6)
                  for i, name in enumerate([
                      "Orders", "Visitors", "Revenue", "Returns", "Stock", "Alerts",
                      "Signups", "Churn", "Tickets", "Refunds", "Uptime", "Errors",
                      "Leads", "Trials", "Invoices", "Payouts", "Disputes", "Fees",
                      "Reviews", "Ratings", "Shipping", "Delays", "Backlog", "Notes"])],
        "finds": [("Refunds", ["Refunds"]), ("Delays", ["Delays"]), ("Orders", ["Orders"])],
        "zooms": [("bottom right", ["Delays", "Backlog", "Notes"], ["Orders"]),
                  ("top left", ["Orders", "Visitors", "Revenue"], ["Notes"])],
    },
    {
        "id": "secret",
        "what": "a screen with a made-up key in tiny print at the top right",
        "size": (1280, 720),
        "words": [
            ("Deploy", 60, 60, 140, 30, 0), ("settings", 210, 60, 170, 30, 0),
            ("token", 900, 40, 40, 8, 1), (FAKE_KEY, 950, 40, 300, 8, 1),
            ("Run", 1100, 640, 90, 36, 2),
        ],
        "finds": [("Run", ["Run"])],
        "zooms": [("top right", ["token"], [FAKE_KEY])],
    },
]


def words_of(case) -> list:
    return [{"text": t, "box": (x, y, w, h), "line": ln}
            for (t, x, y, w, h, ln) in case["words"]]


def _colour(i: int) -> tuple:
    """A colour of its own for word i: never white, never black (black is
    what the secret blackout paints), never near another word's."""
    return (16 + (i * 53) % 224, 24 + (i * 97) % 208, 32 + (i * 151) % 192)


def _png(im) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def draw_blocks(case) -> bytes:
    from PIL import Image, ImageDraw
    im = Image.new("RGB", case["size"], (255, 255, 255))
    d = ImageDraw.Draw(im)
    for i, w in enumerate(words_of(case)):
        x, y, bw, bh = w["box"]
        d.rectangle((x, y, x + bw - 1, y + bh - 1), fill=_colour(i))
    return _png(im)


def draw_text(case) -> bytes:
    """Real letters, each word drawn at its box's top left, its height the
    box's. The box a real reader should find is roughly the drawn word's."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", case["size"], (250, 250, 250))
    d = ImageDraw.Draw(im)
    for w in words_of(case):
        x, y, bw, bh = w["box"]
        try:
            font = ImageFont.load_default(size=max(8, int(bh)))
        except TypeError:                     # a Pillow without sized default fonts
            font = ImageFont.load_default()
        d.text((x, y), w["text"], fill=(20, 20, 20), font=font)
    return _png(im)


def drawn_boxes(case) -> dict:
    """{word text: (left, top, width, height)} of each word as draw_text drew
    it - the truth a real reader's find is scored against."""
    from PIL import Image, ImageDraw, ImageFont
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    out = {}
    for w in words_of(case):
        x, y, _bw, bh = w["box"]
        try:
            font = ImageFont.load_default(size=max(8, int(bh)))
        except TypeError:
            font = ImageFont.load_default()
        l, t, r, b = d.textbbox((x, y), w["text"], font=font)
        out[w["text"]] = (l, t, r - l, b - t)
    return out


def block_reader(case, min_height: int = 0):
    """A stand-in for jarvis_ocr.read_text that reads draw_blocks pictures:
    every word whose colour appears is "read" at the box its colour covers,
    in the picture it is given (whole or a cut-out, enlarged or not).
    `min_height` makes it miss words shorter than that many pixels, the way a
    real reader misses tiny print - so a word can be unreadable in the whole
    picture and readable once its part is enlarged."""
    words = words_of(case)
    colours = {_colour(i): w for i, w in enumerate(words)}

    def read(image: bytes) -> dict:
        from PIL import Image, ImageChops
        try:
            with Image.open(io.BytesIO(bytes(image))) as im:
                rgb = im.convert("RGB")
        except Exception:
            return {"ok": False, "why": "the stand-in reader could not open it"}
        present = {c for _n, c in (rgb.getcolors(maxcolors=1 << 24) or [])}
        found = []
        for c, w in colours.items():
            if c not in present:
                continue
            # Within a few steps of the colour, so the soft edge an enlarged
            # block gets still counts as the block.
            r, g, b = ImageChops.difference(rgb, Image.new("RGB", rgb.size, c)).split()
            far = ImageChops.lighter(ImageChops.lighter(r, g), b)
            bbox = far.point(lambda v: 255 if v <= 12 else 0).getbbox()
            if bbox and (bbox[3] - bbox[1]) >= min_height:
                found.append((w["line"], bbox[0], w["text"],
                              (bbox[0], bbox[1], bbox[2] - bbox[0], bbox[3] - bbox[1])))
        found.sort()
        lines, by_line = [], {}
        for ln, _x, text, (l, t, bw, bh) in found:
            by_line.setdefault(ln, []).append({"text": text, "left": l, "top": t,
                                               "width": bw, "height": bh})
        for ln in sorted(by_line):
            ws = by_line[ln]
            lines.append({"text": " ".join(w["text"] for w in ws), "words": ws})
        text = "\n".join(x["text"] for x in lines)
        return {"ok": True, "text": text, "left_out": 0, "why": "", "lines": lines,
                "size": rgb.size}
    return read
