#!/usr/bin/env python3
"""
Builds the "Even" palette: the spec's 50 colours redone in OKLCH.

The owner's pick (2026-12-13, look choice 5A, "with the ability to be
changeable"): redo the palette in OKLCH, and keep a setting so the old one is
still there. OKLCH describes a colour by Lightness, Chroma (how colourful) and
Hue in a space built so that equal steps LOOK equal. In the classic palette
each family's steps were picked by eye, so "step 3" ran from L 0.50 (indigo)
to L 0.74 (amber): one family's core looked twice as bright as another's, and
fades between families dipped or flashed in brightness.

The recipe, the same for every colour family but neutral:
  - every colour keeps its id, name, family and step, so saved bindings keep
    working and a pick on one device still means the same slot on the other;
  - lightness comes from one ladder, the same for every family at each step
    (LADDER below, close to the classic palette's own average per step);
  - hue is the family's own, taken from its classic core (step 3), so a
    family keeps its identity and its ramp no longer wanders in hue;
  - chroma is the classic colour's own, cut down only as far as needed to
    stay inside what a screen can show (sRGB);
  - neutral is left exactly as it was: its job is grey, and its darkest steps
    are used as backgrounds where a lighter grey would be a regression.

It writes the result into every place that draws a face, and nothing else:
  - PaletteEven.kt for the phone;
  - the PALETTE_EVEN block inside the three identical faces.html copies.
The spec JSON, the tray's colours and every golden file stay on the classic
values, so this changes no contract with the PC's server.

    python3 tools/gen_oklch_palette.py           # write
    python3 tools/gen_oklch_palette.py --check   # fail if anything is stale
"""
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPEC = ROOT / "jarvis-desktop/src/jarvis-visual-spec.json"
KT = ROOT / "jarvis-client/app/src/main/java/com/jarvis/client/face/PaletteEven.kt"
PAGES = [
    ROOT / "jarvis-desktop/src/faces.html",
    ROOT / "backend/static/faces.html",
    ROOT / "jarvis-backend/faces.html",
]
BEGIN = "/* BEGIN GENERATED palette-even (tools/gen_oklch_palette.py) */"
END = "/* END GENERATED palette-even */"

# OKLCH lightness for steps 1..5: deep, shade, core, bright, mist.
LADDER = [0.30, 0.45, 0.62, 0.77, 0.89]
KEEP_AS_IS = {"neutral"}


def s2l(c):
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def l2s(c):
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def hex_to_oklch(h):
    h = h.lstrip("#")
    r, g, b = (s2l(int(h[i:i + 2], 16)) for i in (0, 2, 4))
    l_ = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m_ = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s_ = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (math.copysign(abs(x) ** (1 / 3), x) for x in (l_, m_, s_))
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    bb = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L, math.hypot(a, bb), math.degrees(math.atan2(bb, a)) % 360


def oklch_to_linear(L, C, H):
    a = C * math.cos(math.radians(H))
    b = C * math.sin(math.radians(H))
    l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (
        4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
        -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
        -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_,
    )


def in_gamut(L, C, H):
    return all(-1e-6 <= v <= 1 + 1e-6 for v in oklch_to_linear(L, C, H))


def to_hex(L, C, H):
    """The colour, chroma cut (never hue or lightness) until it fits sRGB."""
    if not in_gamut(L, C, H):
        lo, hi = 0.0, C
        for _ in range(40):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if in_gamut(L, mid, H) else (lo, mid)
        C = lo
    rgb = oklch_to_linear(L, C, H)
    return "#" + "".join(
        f"{round(max(0.0, min(1.0, l2s(max(0.0, v)))) * 255):02x}" for v in rgb
    )


def build():
    colors = json.loads(SPEC.read_text(encoding="utf-8"))["palette"]["colors"]
    core = {c["family"]: hex_to_oklch(c["hex"])[2] for c in colors if c["step"] == 3}
    out = []
    for c in colors:
        if c["family"] in KEEP_AS_IS:
            out.append((c["id"], c["hex"].lower()))
            continue
        _, chroma, _ = hex_to_oklch(c["hex"])
        out.append((c["id"], to_hex(LADDER[c["step"] - 1], chroma, core[c["family"]])))
    return out


def kotlin(pairs):
    rows = "\n".join(
        f'        "{cid}" to Color(0xFF{hx[1:].upper()}),' for cid, hx in pairs
    )
    return f"""package com.jarvis.client.face

import androidx.compose.ui.graphics.Color

/**
 * The "Even" palette: the spec's 50 colours redone in OKLCH (owner's pick
 * 5A, 2026-12-13). Same ids, families and steps as [Palette]; one lightness
 * per step for every family, each family's own hue, chroma cut only to fit
 * the screen. Neutral is unchanged.
 *
 * GENERATED by tools/gen_oklch_palette.py. Do not edit by hand:
 * `jarvis-desktop/tests/oklch-palette.mjs` holds this file, the desktop's
 * PALETTE_EVEN and the recipe to the same values.
 */
object PaletteEven {{
    val byId: Map<String, Color> = mapOf(
{rows}
    )
}}
"""


def js_block(pairs):
    body = ",\n".join(f'  "{cid}": "{hx}"' for cid, hx in pairs)
    return (f"{BEGIN}\n// The \"Even\" palette (OKLCH). Same ids as the spec's; see the tool.\n"
            f"const PALETTE_EVEN = Object.freeze({{\n{body}\n}});\n{END}")


def with_block(page, block):
    i, j = page.find(BEGIN), page.find(END)
    if i < 0 or j < i:
        raise SystemExit("faces.html has no palette-even block markers")
    return page[:i] + block + page[j + len(END):]


def main():
    check = "--check" in sys.argv[1:]
    pairs = build()
    targets = [(KT, kotlin(pairs))]
    block = js_block(pairs)
    for p in PAGES:
        targets.append((p, with_block(p.read_text(encoding="utf-8"), block)))
    stale = [p for p, text in targets if not p.exists() or p.read_text(encoding="utf-8") != text]
    if check:
        if stale:
            print("stale, re-run tools/gen_oklch_palette.py:", *(str(p.relative_to(ROOT)) for p in stale))
            return 1
        print(f"palette-even OK: {len(pairs)} colours, {len(targets)} files")
        return 0
    for p, text in targets:
        if p in stale:
            p.write_text(text, encoding="utf-8")
    print(f"palette-even: wrote {len(stale)} of {len(targets)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
