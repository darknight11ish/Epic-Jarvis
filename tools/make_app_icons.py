#!/usr/bin/env python3
"""Build Atlas's app icons - the PC program's and the phone app's - from one picture.

Source: `jarvis-desktop/src-tauri/icons/source/atlas-icon-source.jpg`, the
owner's own icon picture of 2026-12-15 (2048x2048: a frosted white rounded
tile on a white page, a ribbon "A" in indigo fading to pale blue on the tile).
This script replaces the two that cut the old emblem (`scripts/make-icons.py`
and `tools/gen_launcher_icon.py`), so nothing can regenerate the old icon over
this one by accident.

    python3 tools/make_app_icons.py            # write every icon
    python3 tools/make_app_icons.py --sheet x.png   # also a contact sheet to eye-check

Needs Pillow and numpy, only to regenerate; the PNG/ICO files are committed.

The choices that are not obvious:

* **The tile is cut with a measured rounded rectangle, not by colour.** The
  tile is near-white on a white page, so no colour key can find its edge. Its
  outer rim was measured instead: the rim's dark line runs from 234 to 1814 on
  both axes, and the corner arc fits a radius of about 350 (the rim sits 102px
  in from the box corner on the diagonal, and r(1 - 1/sqrt 2) = 102 gives 348;
  scanning rows down the arc fits 350). Outside that arc the desktop icons are
  transparent, so the icon is the tile, not a white square holding a tile.

* **The phone's "A" is found by its outline, not its colour.** The pale end of
  the ribbon is within a few levels of the tile, so a colour threshold loses
  it. The ribbon's edges are crisp, though: edge-detect, close the outline
  (dilate 7px), flood-fill the tile from outside and from inside the A's
  triangle, and what the fill cannot reach is the A. A small closing (11px)
  swallows JPEG speckle, then the mask is eroded back (7px + 11px) so it hugs
  the ribbon, and blurred and re-thresholded to straighten the outline.

* **Safe zone: the A's farthest pixel lands 31dp from the centre** of the 108dp
  adaptive layer. Launchers only promise the middle 66dp circle (33dp radius),
  so 31dp leaves 2dp clear under a circle mask - the A's two feet are the
  farthest points, which is why this is measured by radius, not by box.

* **Background colour is the tile's own frosted white**: the median of the
  tile's face, inside its rim and clear of the A and its drop shadow (the
  tile shades from about 250 at the top to 226 at the bottom; the median,
  #ECF0F4, is what the eye reads as the tile). The A's anti-aliased edge is a
  few pixels of tile colour, so it meets the flat layer with no seam.

* **The themed (monochrome) A is redrawn as straight-edged polygons**, fitted
  to the traced mask (see `a_polygon`): one flat tint shows every lump of a
  JPEG trace, and the ribbon is straight-sided anyway.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
DESKTOP_ICONS = ROOT / "jarvis-desktop" / "src-tauri" / "icons"
SOURCE = DESKTOP_ICONS / "source" / "atlas-icon-source.jpg"
RES = ROOT / "jarvis-client" / "app" / "src" / "main" / "res"
COLORS_XML = RES / "values" / "colors.xml"

# --- the tile (measured off the source, see the docstring) -------------------
TILE_BOX = (234, 234, 1815, 1815)   # left, top, right, bottom (exclusive)
TILE_RADIUS = 350
SUPERSAMPLE = 4

# --- desktop: every file that existed, at its existing size ------------------
DESKTOP_PNGS = {
    "32x32.png": 32,
    "128x128.png": 128,
    "128x128@2x.png": 256,
    "icon.png": 512,
    "StoreLogo.png": 50,
    "Square30x30Logo.png": 30,
    "Square44x44Logo.png": 44,
    "Square71x71Logo.png": 71,
    "Square89x89Logo.png": 89,
    "Square107x107Logo.png": 107,
    "Square142x142Logo.png": 142,
    "Square150x150Logo.png": 150,
    "Square284x284Logo.png": 284,
    "Square310x310Logo.png": 310,
}
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]

# --- phone: adaptive-icon layers ----------------------------------------------
LAYER_DP = 108
SAFE_RADIUS_DP = 31.0     # guaranteed-visible circle is 33dp; 2dp clearance
DENSITIES = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}

# A-mask parameters (tile-crop pixels; see the docstring).
EDGE_BLUR = 1.2
EDGE_THRESHOLD = 8
EDGE_DILATE = 7
SPECK_CLOSE = 11
EXTRA_ERODE = 11
OUTLINE_SMOOTH = 6.0
# Seeds for the flood fill, in tile-crop coordinates: the open tile left of the
# A, the A's triangular counter, and a point inside the left leg (the A itself).
SEED_OUTSIDE = (140, 790)
SEED_COUNTER = (784, 720)
SEED_LEG = (349, 1144)


def tile_crop(src: Image.Image) -> Image.Image:
    return src.crop(TILE_BOX).convert("RGB")


def rounded_mask(side: int) -> Image.Image:
    big = side * SUPERSAMPLE
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, big - 1, big - 1), radius=TILE_RADIUS * SUPERSAMPLE, fill=255
    )
    return mask.resize((side, side), Image.LANCZOS)


def desktop_master(tile: Image.Image) -> Image.Image:
    out = tile.convert("RGBA")
    out.putalpha(rounded_mask(tile.width))
    return out


def _nearest_clear(arr: np.ndarray, point: tuple[int, int]) -> tuple[int, int]:
    """The seed itself may sit on a speck of edge noise; step to clear tile."""
    x, y = point
    for r in range(0, 80):
        ys, xs = np.nonzero(arr[y - r:y + r + 1, x - r:x + r + 1] == 0)
        if len(xs):
            return (x - r + int(xs[0]), y - r + int(ys[0]))
    raise SystemExit(f"no clear pixel near seed {point}: has the source changed?")


def a_mask(tile: Image.Image) -> Image.Image:
    """Hard (0/255) mask of the letter A, same size as the tile crop."""
    blur = tile.filter(ImageFilter.GaussianBlur(EDGE_BLUR))
    r, g, b = (c.filter(ImageFilter.FIND_EDGES) for c in blur.split())
    edges = ImageChops.lighter(ImageChops.lighter(r, g), b)
    wall = edges.point(lambda v: 255 if v > EDGE_THRESHOLD else 0)
    wall = wall.filter(ImageFilter.MaxFilter(EDGE_DILATE))

    arr = np.array(wall)
    fill = wall.copy()
    for seed in (SEED_OUTSIDE, SEED_COUNTER):
        ImageDraw.floodfill(fill, _nearest_clear(arr, seed), 100)
    background = fill.point(lambda v: 255 if v == 100 else 0)
    background = background.filter(ImageFilter.MaxFilter(SPECK_CLOSE))
    background = background.filter(ImageFilter.MinFilter(SPECK_CLOSE))

    letter = ImageChops.invert(background)
    # Keep only the piece that holds the left leg: drops the tile's own rim.
    ImageDraw.floodfill(letter, SEED_LEG, 128)
    letter = letter.point(lambda v: 255 if v == 128 else 0)
    letter = letter.filter(ImageFilter.MinFilter(EDGE_DILATE))
    letter = letter.filter(ImageFilter.MinFilter(EXTRA_ERODE))
    letter = letter.filter(ImageFilter.GaussianBlur(OUTLINE_SMOOTH))
    letter = letter.point(lambda v: 255 if v >= 128 else 0)

    box = letter.getbbox()
    if not box or (box[2] - box[0]) < tile.width * 0.5:
        raise SystemExit(f"the A mask looks wrong (bbox {box}): has the source changed?")
    return letter


def _runs(mask: np.ndarray) -> dict[int, list[tuple[int, int]]]:
    runs = {}
    for y in range(mask.shape[0]):
        d = np.diff(np.r_[0, mask[y].astype(int), 0])
        starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
        if len(starts):
            runs[y] = list(zip(starts.tolist(), ends.tolist()))
    return runs


def _blocks(rows: list[int]) -> list[list[int]]:
    out = [[rows[0]]]
    for y in rows[1:]:
        if y - out[-1][-1] == 1:
            out[-1].append(y)
        else:
            out.append([y])
    return out


#: The A's two outlines from the last a_polygon() call, for the vector icon.
POLYGONS: list = []


def a_polygon(letter: Image.Image) -> Image.Image:
    """The A redrawn as straight-edged polygons fitted to `letter`.

    For the themed (monochrome) icon only. A raster mask traced off a JPEG
    has a lumpy outline that a single flat tint shows up mercilessly; the A is
    in fact built from straight ribbon edges, so each edge is fitted as a line
    to the mask's row runs. The two legs share one slope each (the ribbon is
    parallel-sided), fitted on their outer edges, with each inner edge's
    offset taken as the median - robust to the lumps.
    """
    a = np.array(letter) > 0
    runs = _runs(a)
    ys = sorted(runs)
    yt, yb = ys[0], ys[-1]
    mid = (yt + yb) // 2
    blocks = _blocks([y for y in ys if len(runs[y]) == 2])
    # Rows cut in two by the counter (above the bar) and by the gap between
    # the feet (below it).
    upper = max((b for b in blocks if b[0] < mid), key=len)
    lower = max((b for b in blocks if b[0] > mid), key=len)

    def fit(rows, pick):
        rows = np.array(rows)
        return np.polyfit(rows, np.array([pick(y) for y in rows]), 1)

    def offset(rows, pick, slope):
        return np.array([slope, float(np.median([pick(y) - slope * y for y in rows]))])

    band = [y for y in ys if yt + 40 <= y <= yb - 15]
    left_out = fit(band, lambda y: runs[y][0][0])
    right_out = fit([y for y in ys if yt + 40 <= y <= upper[0] + 150], lambda y: runs[y][-1][1])
    up, lo = upper[5:-35], lower[10:-10]
    left_in_up = offset(up, lambda y: runs[y][0][1], left_out[0])
    left_in_lo = offset(lo, lambda y: runs[y][0][1], left_out[0])
    counter_r = offset(up, lambda y: runs[y][1][0], right_out[0])
    right_in = offset(lo, lambda y: runs[y][1][0], right_out[0])
    bar_top = next((
        y for y in upper
        if runs[y][0][1] - np.polyval(left_in_up, y) > 25
    ), upper[-1] + 1)  # a sliver of crack below the counter can extend the block
    bar_bottom = lower[0]
    curl_x = max(runs[y][-1][1] for y in ys if bar_top <= y <= yb)

    def x(line, y):
        return float(np.polyval(line, y))

    # The bar's right end runs past the leg and curls under: a rounded top
    # corner, its far edge, then back to the leg's outer edge below the bar.
    outline = [
        (x(left_out, yb), yb), (x(left_out, yt), yt),
        (x(right_out, yt), yt), (x(right_out, bar_top), bar_top),
        (curl_x - 60, bar_top), (curl_x, bar_top + 60),
        (curl_x, bar_bottom + 40),
        (x(right_out, bar_bottom + 110), bar_bottom + 110),
        (x(right_out, yb), yb), (x(right_in, yb), yb),
        (x(right_in, bar_bottom), bar_bottom), (x(left_in_lo, bar_bottom), bar_bottom),
        (x(left_in_lo, yb), yb),
    ]
    apex_y = (counter_r[1] - left_in_up[1]) / (left_in_up[0] - counter_r[0])
    counter = [
        (x(left_in_up, bar_top), bar_top),
        (x(left_in_up, apex_y), apex_y),
        (x(counter_r, bar_top), bar_top),
    ]
    POLYGONS[:] = [outline, counter]
    big = Image.new("L", (a.shape[1] * SUPERSAMPLE, a.shape[0] * SUPERSAMPLE), 0)
    draw = ImageDraw.Draw(big)
    draw.polygon([(px * SUPERSAMPLE, py * SUPERSAMPLE) for px, py in outline], fill=255)
    draw.polygon([(px * SUPERSAMPLE, py * SUPERSAMPLE) for px, py in counter], fill=0)
    shape = big.resize(letter.size, Image.LANCZOS)
    # Softens the corners a touch, as the ribbon's own folds are.
    return shape.filter(ImageFilter.GaussianBlur(6)).point(lambda v: 255 if v >= 128 else 0)


def tile_colour(tile: Image.Image, letter: Image.Image) -> tuple[int, int, int]:
    """Median of the tile's own face: inside its rim (80px in) and at least
    60px clear of the A, so neither the rim's line nor the A's drop shadow
    pulls it grey."""
    clear = np.array(letter.filter(ImageFilter.MaxFilter(121))) == 0
    face = np.zeros(clear.shape, bool)
    face[80:-80, 80:-80] = True
    px = np.array(tile)[face & clear]
    return tuple(int(v) for v in np.median(px, axis=0))


def placement(letter: Image.Image) -> tuple[float, float, float]:
    """Centre of the A's box, and the radius of its farthest pixel."""
    x0, y0, x1, y1 = letter.getbbox()
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    ys, xs = np.nonzero(np.array(letter) > 0)
    radius = float(np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2).max())
    return cx, cy, radius


def layer(art: Image.Image, cx: float, cy: float, radius: float, size: int) -> Image.Image:
    """Place `art` (tile-crop space) on a size x size layer, the A centred and
    its farthest pixel at SAFE_RADIUS_DP."""
    scale = (SAFE_RADIUS_DP / LAYER_DP) * size / radius
    # Crop a square of the art around the A's centre that maps to the whole
    # layer, then resize it straight to the layer: no resize of a resize.
    half = int(round((size / 2.0) / scale))
    x, y = int(round(cx)), int(round(cy))
    # crop() pads past the art's edge with transparent pixels.
    square = art.crop((x - half, y - half, x + half, y + half))
    return square.resize((size, size), Image.LANCZOS)


def foreground_art(tile: Image.Image, letter: Image.Image) -> Image.Image:
    """The A in its own colours. The mask is grown 3px and softened so the
    ribbon keeps its own anti-aliased edge; those few edge pixels are tile
    coloured, which is the background layer's colour, so they vanish."""
    alpha = letter.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(2))
    out = tile.convert("RGBA")
    out.putalpha(alpha)
    return out


def monochrome_art(letter: Image.Image) -> Image.Image:
    out = Image.new("RGBA", letter.size, (255, 255, 255, 0))
    out.putalpha(letter.filter(ImageFilter.GaussianBlur(1.5)))
    return out


def write_colour(rgb: tuple[int, int, int]) -> None:
    text = COLORS_XML.read_text(encoding="utf-8")
    value = "#FF%02X%02X%02X" % rgb
    new, n = re.subn(
        r'(<color name="ic_launcher_background">)#[0-9A-Fa-f]{8}(</color>)',
        rf"\g<1>{value}\g<2>",
        text,
    )
    if n != 1:
        raise SystemExit("colors.xml has no single ic_launcher_background to update")
    COLORS_XML.write_text(new, encoding="utf-8")
    print(f"  values/colors.xml ic_launcher_background = {value}")


def contact_sheet(path: Path, master: Image.Image, bg: tuple[int, int, int]) -> None:
    """Desktop icon at a few sizes, then the phone icon composited under a
    circle, a squircle-ish rounded square and a full square, then the themed
    silhouette. For eyes only - never committed."""
    cells = []
    for s in (16, 32, 48, 128, 256):
        cells.append(master.resize((s, s), Image.LANCZOS))
    px = int(LAYER_DP * 4)
    fg = Image.open(RES / "mipmap-xxxhdpi" / "ic_launcher_foreground.png")
    mono = Image.open(RES / "mipmap-xxxhdpi" / "ic_launcher_monochrome.png")
    full = Image.new("RGBA", (px, px), bg + (255,))
    full.alpha_composite(fg)
    visible = int(px * 72 / LAYER_DP)
    off = (px - visible) // 2
    shown = full.crop((off, off, off + visible, off + visible))
    for shape in ("circle", "rounded", "square"):
        m = Image.new("L", (visible, visible), 0)
        d = ImageDraw.Draw(m)
        if shape == "circle":
            d.ellipse((0, 0, visible - 1, visible - 1), fill=255)
        elif shape == "rounded":
            d.rounded_rectangle((0, 0, visible - 1, visible - 1), radius=visible // 4, fill=255)
        else:
            d.rectangle((0, 0, visible - 1, visible - 1), fill=255)
        cell = Image.new("RGBA", (visible, visible), (0, 0, 0, 0))
        cell.paste(shown, (0, 0), m)
        # The guaranteed 66dp circle, for checking clearance.
        ring = ImageDraw.Draw(cell)
        safe = visible * 66 / 72
        o = (visible - safe) / 2
        ring.ellipse((o, o, o + safe, o + safe), outline=(255, 0, 0, 160), width=2)
        cells.append(cell)
    themed = Image.new("RGBA", (px, px), (40, 60, 90, 255))
    themed.alpha_composite(mono)
    cells.append(themed.crop((off, off, off + visible, off + visible)))
    pad = 16
    width = sum(c.width for c in cells) + pad * (len(cells) + 1)
    height = max(c.height for c in cells) + 2 * pad
    sheet = Image.new("RGBA", (width, height), (128, 128, 128, 255))
    x = pad
    for c in cells:
        sheet.alpha_composite(c, (x, pad))
        x += c.width + pad
    sheet.save(path)
    print(f"contact sheet: {path}")


def write_notification_icon(cx: float, cy: float, radius: float) -> None:
    """The same A as a 24dp status-bar icon (res/drawable/ic_notification.xml).
    Android draws it in one colour, so only the shape matters. Its farthest
    point sits 11 of 12 units from the middle."""
    scale = 11.0 / radius

    def path(points) -> str:
        at = [f"{12 + (px - cx) * scale:.2f},{12 + (py - cy) * scale:.2f}" for px, py in points]
        return "M" + " L".join(at) + " Z"

    data = " ".join(path(points) for points in POLYGONS)
    (RES / "drawable" / "ic_notification.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<!-- The app icon's A as a single-colour status-bar mask. The platform tints it.\n"
        "     Written by tools/make_app_icons.py. -->\n"
        '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
        '    android:width="24dp"\n'
        '    android:height="24dp"\n'
        '    android:viewportWidth="24"\n'
        '    android:viewportHeight="24"\n'
        '    android:tint="#FFFFFFFF">\n'
        "    <path\n"
        '        android:fillColor="#FFFFFFFF"\n'
        '        android:fillType="evenOdd"\n'
        f'        android:pathData="{data}" />\n'
        "</vector>\n",
        encoding="utf-8",
        newline="\n",
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sheet", type=Path, help="also write an eye-check contact sheet here")
    args = ap.parse_args()
    if not SOURCE.exists():
        raise SystemExit(f"the source picture is missing: {SOURCE}")
    src = Image.open(SOURCE)
    tile = tile_crop(src)

    # Desktop.
    master = desktop_master(tile)
    for name, size in DESKTOP_PNGS.items():
        master.resize((size, size), Image.LANCZOS).save(DESKTOP_ICONS / name, optimize=True)
    master.resize((256, 256), Image.LANCZOS).save(
        DESKTOP_ICONS / "icon.ico", format="ICO", sizes=ICO_SIZES
    )
    check = Image.open(DESKTOP_ICONS / "32x32.png").convert("RGBA")
    if check.getpixel((0, 0))[3] != 0:
        raise SystemExit("the rounded mask did not apply: 32x32 has an opaque corner")
    print(f"desktop: {len(DESKTOP_PNGS)} PNGs and icon.ico -> {DESKTOP_ICONS}")

    # Phone.
    letter = a_mask(tile)
    shape = a_polygon(letter)
    # Placed by both outlines, so neither layer can reach past the safe circle.
    cx, cy, radius = placement(ImageChops.lighter(letter, shape))
    bg = tile_colour(tile, letter)
    fg_art = foreground_art(tile, letter)
    mono_art = monochrome_art(shape)
    for density, scale in DENSITIES.items():
        size = int(LAYER_DP * scale)
        target = RES / f"mipmap-{density}"
        target.mkdir(parents=True, exist_ok=True)
        layer(fg_art, cx, cy, radius, size).save(target / "ic_launcher_foreground.png", optimize=True)
        layer(mono_art, cx, cy, radius, size).save(target / "ic_launcher_monochrome.png", optimize=True)
        print(f"  mipmap-{density}: foreground + monochrome {size}x{size}")
    write_colour(bg)
    write_notification_icon(cx, cy, radius)

    if args.sheet:
        contact_sheet(args.sheet, master, bg)


if __name__ == "__main__":
    main()
