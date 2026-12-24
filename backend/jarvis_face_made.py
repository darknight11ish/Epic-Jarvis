"""jarvis_face_made.py - the owner's own character: a face put together from parts.

NEW MODULE, shipped whole. No patch and no route of its own: jarvis_face_extras
carries it. view() there adds rows() to the options both apps draw their screens
from, public() carries drawing() to every face, handle_post() hands on what
starts with "made", and hear() asks this module first.

THE OWNER, 2026-12-24, on a preview page of this: "Build it into Atlas". Before
that: "you'd mix a body, face, hair, outfit, colors and moves into a character of
your own, by tapping or by asking Atlas", and "Me being able to adjust Atlas
through chat and Atlas live are very important".

WHAT IS WHERE. A character is a MIX: which head, hair, outfit and so on, its
colors, sizes and moves. The mix, the ones saved and the steps back are kept in
one file here. What a mix is DRAWN with is worked out here too (drawing()): the
names of the parts and the numbers they take. Each app joins those parts from its
own copy of the drawing (jarvis-desktop/critters/made/kit.sksl) - no drawing code
ever travels, only names it knows and numbers.

WHY ONE DRAWING FOR EACH MIX. Android refuses a drawing over a set size. One that
held every part would be many times that, so only the chosen parts are joined, and
steps_for() gives each mix as fine a drawing as still fits. A new color, size,
pattern or move is a number and shows at once; a new shape is built first.

ORIGINALS ONLY. Every part is drawn for Atlas. Asked for a known character or a
real person, it says so and changes nothing.
"""
from __future__ import annotations

import json
import math
import os
import random
import re
import sys
import threading
import time
from typing import Callable, Optional

FACE = "made"
TITLE = "Your character"

# ------------------------------------------------------------------ the parts --
# "d" is the block of kit.sksl that draws it; the rest are numbers it takes.
HEADS = {
    "person": {"n": "Person", "d": "person", "skin": 1, "hair": 1, "beard": 1, "eyes": 1, "shape": 1},
    "cartoon": {"n": "Cartoon", "d": "toon", "skin": 1, "hair": 1, "beard": 1, "shape": 1},
    "fox": {"n": "Fox", "d": "beast", "hair": 1, "snout": (.092, .058), "beast": (.165, .118, .062, .098), "tail": "bushy", "col": ("#c8602a", "#f4e6d2")},
    "cat": {"n": "Cat", "d": "beast", "hair": 1, "snout": (.098, .066), "beast": (.066, .092, .066, .100), "tail": "thin", "col": ("#5d6470", "#e9e4dc")},
    "bear": {"n": "Bear", "d": "beast", "hair": 1, "snout": (.118, .084), "beast": (.100, .052, .058, .122), "tail": "tuft", "col": ("#7a4c2c", "#d9b48c")},
    "rabbit": {"n": "Rabbit", "d": "beast", "hair": 1, "snout": (.108, .064), "beast": (.064, .200, .044, .066), "tail": "tuft", "col": ("#b9a48e", "#f6ece0")},
    "robot": {"n": "Robot", "d": "robot", "col": ("#9fb0bd", "#33424f")},
    "knight": {"n": "Knight helmet", "d": "helm", "visor": .004, "col": ("#8b96a3", "#c9a24a")},
    "visor": {"n": "Space helmet", "d": "helm", "visor": .062, "col": ("#e6e9ec", "#e07a3a")},
}
#: (label, block, paint). Only a hood goes over a robot or a helmet.
HAIR = {"none": ("None", "none", "strands"), "short": ("Short, parted", "short", "strands"), "swept": ("Swept back", "swept", "strands"),
        "spikes": ("Spiky", "spikes", "strands"), "crest": ("Crest", "crest", "strands"), "curls": ("Curls", "curls", "curls"),
        "bob": ("Bob", "bob", "strands"), "long": ("Long", "long", "strands"), "pony": ("Ponytail", "pony", "strands"),
        "bun": ("Bun", "bun", "strands"), "braids": ("Braids", "braids", "strands"), "hood": ("Hood up", "hood", "cloth")}
BEARDS = {"none": "None", "stubble": "Stubble", "moustache": "Moustache", "close": "Close beard", "thick": "Thick beard"}
EYES = {"natural": "Natural", "cartoon": "Cartoon"}
#: (label, whether it has a lower half of its own to pick)
TOPS = {"tee": ("T-shirt", 1), "jumper": ("Sweater", 1), "hoodie": ("Hoodie", 1), "jacket": ("Jacket", 1), "suit": ("Suit", 1),
        "coat": ("Long coat", 1), "dungarees": ("Dungarees", 1), "armour": ("Armor", 1), "dress": ("Dress", 0), "robe": ("Robe", 0)}
LOWS = {"trousers": "Pants", "shorts": "Shorts", "boots": "Tall boots", "skirt": "Skirt", "plates": "Leg armor"}
BACKS = {"none": ("Nothing", "cloth"), "cape": ("Cape", "cloth"), "wings": ("Wings", "feather"), "pack": ("Backpack", "canvas"), "tail": ("Tail", "fur")}
PATTERNS = {"plain": "Plain", "stripes": "Stripes", "checks": "Checks", "dots": "Dots", "zigzag": "Zigzag", "star": "Star", "moon": "Moon", "leaf": "Leaf"}
WEARS = {"none": "Nothing", "beanie": "Beanie", "party": "Party hat", "crown": "Crown", "gradcap": "Graduation cap", "propeller": "Propeller cap",
         "leafcrown": "Leaf crown", "phones": "Headphones", "glasses": "Glasses", "scarf": "Scarf", "bowtie": "Bow tie", "garland": "Garland",
         "bell": "Bell collar"}
_HATS = ("beanie", "party", "crown", "gradcap", "propeller")
#: Worn at the neck, so a hood or a helmet is no matter.
_NECK = ("scarf", "bowtie", "garland", "bell")
STANCES = {"easy": "Relaxed", "calm": "Calm", "proud": "Proud", "formal": "Formal", "crossed": "Arms crossed", "shy": "Shy"}
SIZES = (("tall", "Height", "Short", "Tall"), ("chest", "Shoulders", "Narrow", "Broad"), ("waist", "Middle", "Slim", "Round"),
         ("head", "Head", "Small", "Big"), ("hairSize", "Hair", "Less", "More"), ("jaw", "Jaw", "Narrow", "Wide"),
         ("chin", "Chin", "Short", "Long"), ("nose", "Nose", "Small", "Big"), ("ears", "Ears", "Round", "Pointed"))
#: Every move there is, in the order both apps keep them (critter-made.js and
#: MadePose.kt, held to this by test_face_made): (what it does, words for it).
MOVES = {"wave": "Waves", "bow": "Takes a bow", "salute": "Salutes", "stretch": "Has a stretch", "look": "Looks around", "shrug": "Shrugs",
         "dance": "Has a little dance", "hop": "Hops", "spin": "Turns around", "heart": "Hand on heart", "think": "Thinks it over",
         "clap": "Claps", "flex": "Shows its muscles", "nod": "Nods"}
COLOR_NAMES = {"top": "Outfit", "trim": "Second color", "low": "Lower half", "shoe": "Shoes", "hair": "Hair", "tip": "Hair tips", "eye": "Eyes",
               "fur": "Main color", "mark": "Markings", "back": "Back"}
SETS = {"head": HEADS, "hair": HAIR, "beard": BEARDS, "eyes": EYES, "top": TOPS, "pattern": PATTERNS, "low": LOWS, "back": BACKS,
        "wear": WEARS, "stance": STANCES}

BASE = {"name": "", "head": "person", "hair": "short", "beard": "none", "eyes": "natural", "top": "jumper", "pattern": "plain",
        "low": "trousers", "back": "none", "wear": "none", "stance": "easy", "moves": ["wave", "stretch", "look"], "place": "study", "skin": "5n",
        "size": {"tall": .5, "chest": .5, "waist": .4, "head": .35, "hairSize": .5, "jaw": .5, "chin": .3, "nose": .35, "ears": 0.0},
        "col": {"top": "#2f6f8f", "trim": "#e8d9b8", "low": "#2b3340", "shoe": "#5a3a28", "hair": "#3a241a", "tip": "#3a241a", "eye": "#4a7a5a",
                "fur": "#c8602a", "mark": "#f4e6d2", "back": "#8a2f3a"}}

#: Ten to start from, all of them originals.
READY = (
    {"name": "Juniper", "head": "fox", "hair": "none", "top": "dungarees", "pattern": "stripes", "back": "tail", "moves": ["hop", "wave", "look"],
     "place": "oldtree", "size": {"tall": .30, "head": .62, "waist": .42, "chest": .4},
     "col": {"top": "#e8dcc0", "trim": "#a8402e", "low": "#35506e", "shoe": "#5a3a28", "fur": "#c8602a", "mark": "#f4e6d2", "eye": "#5a8a4a", "back": "#c8602a"}},
    {"name": "Marlow", "skin": "4n", "hair": "swept", "beard": "close", "top": "coat", "low": "boots", "stance": "formal",
     "moves": ["look", "salute", "think"], "place": "nightsea",
     "size": {"tall": .72, "chest": .58, "waist": .42, "head": .26, "jaw": .62, "hairSize": .6},
     "col": {"top": "#2c4152", "trim": "#c79a4b", "low": "#2a2622", "shoe": "#3b2619", "hair": "#5b5a5c", "tip": "#a7a7ab", "eye": "#4f7f92"}},
    {"name": "Pip", "head": "robot", "hair": "none", "top": "hoodie", "pattern": "moon", "wear": "phones", "moves": ["dance", "wave", "spin"],
     "place": "garage", "size": {"tall": .28, "head": .70, "chest": .42, "waist": .45},
     "col": {"top": "#d99a2b", "trim": "#2b3642", "low": "#33424f", "shoe": "#e4e7ea", "fur": "#c9d2d8", "mark": "#33424f", "eye": "#7fe3ff"}},
    {"name": "Ines", "skin": "7w", "hair": "bun", "top": "suit", "stance": "calm", "moves": ["bow", "nod", "think"], "place": "library", "wear": "glasses",
     "size": {"tall": .58, "chest": .30, "waist": .22, "head": .32, "jaw": .35, "nose": .28, "chin": .25, "hairSize": .7},
     "col": {"top": "#1f4a43", "trim": "#c98a4b", "low": "#1f4a43", "shoe": "#2a1c16", "hair": "#1c1312", "tip": "#1c1312", "eye": "#5b3a22"}},
    {"name": "Bramble", "head": "bear", "hair": "none", "pattern": "zigzag", "wear": "scarf", "stance": "calm", "moves": ["stretch", "clap", "heart"],
     "place": "snow", "size": {"tall": .22, "chest": .78, "waist": .88, "head": .55},
     "col": {"top": "#38604f", "trim": "#eadfc6", "low": "#4a3a2e", "shoe": "#2c221c", "fur": "#7a4c2c", "mark": "#d9b48c", "eye": "#5b3a22"}},
    {"name": "Sir Alder", "head": "knight", "hair": "none", "top": "armour", "pattern": "leaf", "low": "plates", "back": "cape", "stance": "proud",
     "moves": ["salute", "bow", "flex"], "place": "hall", "size": {"tall": .66, "chest": .62, "waist": .34, "head": .30},
     "col": {"top": "#8b96a3", "trim": "#c9a24a", "low": "#2b3038", "shoe": "#6a727b", "fur": "#8b96a3", "mark": "#c9a24a", "eye": "#a9e07a", "back": "#2f5a3c"}},
    {"name": "Nova", "head": "visor", "hair": "none", "top": "jacket", "pattern": "stripes", "low": "boots", "back": "pack", "stance": "proud",
     "moves": ["wave", "look", "spin"], "place": "orbital", "size": {"tall": .55, "chest": .48, "waist": .34, "head": .42},
     "col": {"top": "#e6e4de", "trim": "#e0703a", "low": "#3a4654", "shoe": "#d9d6ce", "fur": "#e9ebec", "mark": "#e0703a", "eye": "#ffd08a", "back": "#5b6a78"}},
    {"name": "Wren", "head": "cartoon", "skin": "9n", "hair": "curls", "top": "robe", "pattern": "leaf", "back": "wings", "stance": "shy",
     "moves": ["heart", "clap", "hop"], "place": "garden",
     "size": {"tall": .35, "chest": .25, "waist": .25, "head": .66, "hairSize": .8, "nose": .3, "ears": 1},
     "col": {"top": "#5a4a8a", "trim": "#e2c25a", "shoe": "#6b4a2e", "hair": "#2a1814", "tip": "#9a5a30", "eye": "#b07a2a", "back": "#7fb0b8"}},
    {"name": "Tansy", "head": "rabbit", "hair": "none", "top": "dress", "pattern": "dots", "back": "tail", "wear": "garland", "stance": "shy",
     "moves": ["hop", "wave", "bow"], "place": "meadow", "size": {"tall": .30, "chest": .28, "waist": .32, "head": .60},
     "col": {"top": "#a8455a", "trim": "#f4ead8", "shoe": "#5a3a28", "fur": "#b9a48e", "mark": "#f6ece0", "eye": "#6a4a7a", "low": "#a8455a", "back": "#b9a48e"}},
    {"name": "Dez", "eyes": "cartoon", "skin": "6c", "hair": "crest", "beard": "stubble", "top": "jacket", "pattern": "checks", "stance": "crossed",
     "moves": ["dance", "flex", "shrug"], "place": "stage",
     "size": {"tall": .60, "chest": .58, "waist": .28, "head": .46, "jaw": .55, "hairSize": .8},
     "col": {"top": "#26222c", "trim": "#c23a5a", "low": "#3a3f52", "shoe": "#d9d4c8", "hair": "#1a1518", "tip": "#3aa7a0", "eye": "#3aa7a0"}},
)
#: Colors that sit well together: main, second, lower half, shoes, back.
COLOR_SETS = (("#2f6f8f", "#e8d9b8", "#2b3340", "#5a3a28", "#8a2f3a"), ("#8a2f3a", "#e6c48a", "#2c2a33", "#3b2619", "#2f3d5a"),
              ("#38604f", "#eadfc6", "#4a3a2e", "#2c221c", "#a8602e"), ("#26304a", "#c98a4b", "#26304a", "#2a1c16", "#7a2430"),
              ("#d99a2b", "#2b3642", "#33424f", "#e4e7ea", "#2f6f8f"), ("#5a4a8a", "#e2c25a", "#2e2a44", "#6b4a2e", "#7fb0b8"),
              ("#e6e4de", "#e0703a", "#3a4654", "#8a8378", "#5b6a78"), ("#26222c", "#c23a5a", "#3a3f52", "#d9d4c8", "#3aa7a0"),
              ("#6b4a2e", "#d9c39a", "#3a4636", "#2f2018", "#38604f"), ("#3aa39a", "#f2e6c9", "#5a4632", "#e8e2d4", "#d9704a"),
              ("#a8455a", "#f4ead8", "#4b3a5a", "#5a3a28", "#5a4a8a"), ("#7d8f56", "#f0e4c4", "#5b4a3a", "#3a2a20", "#c79a4b"))
_HAIR_COLORS = (("#1c1312", "#1c1312"), ("#3a241a", "#3a241a"), ("#6b3f22", "#9a6a3a"), ("#b8863e", "#d9b872"), ("#8a3a1e", "#c8682e"),
                ("#5b5a5c", "#a7a7ab"), ("#d8d5cf", "#f0eee9"), ("#1a1518", "#3aa7a0"), ("#2a1a30", "#8a4aa0"), ("#22324a", "#4a8ac0"))
_FURS = {"fox": (("#c8602a", "#f4e6d2"), ("#6b6f78", "#e9e4dc"), ("#e9e2d6", "#fbf6ec"), ("#3a2f2c", "#c8a27a")),
         "cat": (("#5d6470", "#e9e4dc"), ("#c98a4b", "#f6e8d0"), ("#2a2728", "#8f8a88"), ("#e6d9c4", "#7a5a44")),
         "bear": (("#7a4c2c", "#d9b48c"), ("#2e2826", "#a88a68"), ("#e8e4da", "#fbf8f0"), ("#a8744a", "#e8cfa8")),
         "rabbit": (("#b9a48e", "#f6ece0"), ("#8a8d94", "#eceae6"), ("#f0ebe2", "#e0b8b0"), ("#6b4a36", "#d8bd9e")),
         "robot": (("#c9d2d8", "#33424f"), ("#d97a3a", "#3a2f2c"), ("#5a7f8a", "#1f2c33"), ("#e6d9b8", "#7a4a2e")),
         "knight": (("#8b96a3", "#c9a24a"), ("#3a3f48", "#a83a3a"), ("#b08a4a", "#4a3420")),
         "visor": (("#e9ebec", "#e0703a"), ("#2f3a48", "#7fd0e0"), ("#c9a24a", "#3a2f2c"))}
#: The little squares to tap, for any part.
PALETTE = ("#efece6", "#d3bf9c", "#c4cad0", "#7d838a", "#34373d", "#1f1f23", "#6b442a", "#a84a22", "#dd7a2c", "#d99a2b", "#e3c22f", "#9cc23a",
           "#3b7d4a", "#1f4a43", "#3aa9a5", "#79b0d8", "#2f62a8", "#1f2c4c", "#6a4594", "#a99ad0", "#dd7f9e", "#b83280", "#b8322e", "#6d2233")

_HEX = re.compile(r"#[0-9a-f]{6}")
NAME_MAX = 24
SAVED_MAX = 24
PAST_MAX = 30


def _extras():
    import jarvis_face_extras as FE
    return FE


def _cl(x: float) -> float:
    return max(0.0, min(1.0, x))


def _name(words) -> str:
    """A name as it is kept: one line, letters, digits and plain marks."""
    s = " ".join(re.sub(r"[^\w' .-]+", " ", str(words or ""), flags=re.U).replace("_", " ").split())
    return s[:NAME_MAX].strip()


def whole(m) -> dict:
    """Any half-finished, old or damaged mix as a sound one."""
    m = m if isinstance(m, dict) else {}
    o = json.loads(json.dumps(BASE))
    for k, table in SETS.items():
        if isinstance(m.get(k), str) and m[k] in table:
            o[k] = m[k]
    if isinstance(m.get("name"), str):
        o["name"] = _name(m["name"])
    if isinstance(m.get("place"), str) and m["place"] in _places():
        o["place"] = m["place"]
    if isinstance(m.get("skin"), str) and re.fullmatch(r"(?:[1-9]|10)[wnc]", m["skin"]):
        o["skin"] = m["skin"]
    size, col = m.get("size"), m.get("col")
    for k in o["size"]:
        v = size.get(k) if isinstance(size, dict) else None
        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
            o["size"][k] = _cl(float(v))
    for k in o["col"]:
        v = col.get(k) if isinstance(col, dict) else None
        if isinstance(v, str) and _HEX.fullmatch(v.lower()):
            o["col"][k] = v.lower()
    if isinstance(m.get("moves"), list):
        q = list(dict.fromkeys(x for x in m["moves"] if isinstance(x, str) and x in MOVES))[:3]
        o["moves"] = (q + [x for x in (*BASE["moves"], *MOVES) if x not in q])[:3] if len(q) < 3 else q
        o["moves"] = list(dict.fromkeys(o["moves"]))
        for x in MOVES:
            if len(o["moves"]) < 3 and x not in o["moves"]:
                o["moves"].append(x)
    return o


def _places() -> tuple:
    return tuple(k for k in _extras().PLACES if k not in ("none", "home", "atlas", "party"))


def rules(m: dict) -> dict:
    """What is really drawn: the few choices that cannot stand together give way, and say why."""
    h, out, why = HEADS[m["head"]], {k: m[k] for k in ("hair", "beard", "low", "eyes", "wear")}, {}
    if not h.get("hair") and m["hair"] not in ("none", "hood"):
        out["hair"], why["hair"] = "none", f"Hair doesn't sit on a {h['n'].lower()}. A hood does."
    if not h.get("beard") and m["beard"] != "none":
        out["beard"], why["beard"] = "none", "Beards go on the person and the cartoon."
    if not h.get("eyes"):
        out["eyes"], why["eyes"] = "cartoon", "This head brings its own eyes. Their color is yours."
    if not TOPS[m["top"]][1]:
        why["low"] = f"The {TOPS[m['top']][0].lower()} covers the lower half. Shoes still show."
    no = cannot_wear(m)
    if m["wear"] in no:
        out["wear"], why["wear"] = "none", no[m["wear"]]
    return {**out, "why": why}


def cannot_wear(m: dict) -> dict:
    """What this one cannot have on, and why."""
    h, out = HEADS[m["head"]], {}
    hood = m["hair"] == "hood"
    for w in WEARS:
        if w == "none":
            continue
        if (hood or h["d"] == "helm") and w not in _NECK:
            out[w] = "The hood is in the way of anything on the head." if hood else "The helmet is in the way of anything on the head."
        elif h["d"] == "beast" and w in ("leafcrown", "phones"):
            out[w] = "It would go through the ears."
    return out


# ---------------------------------------------------------------- the drawing --

#: What each part adds to the drawing, as Android counts it: (for each step of
#: the march, once). Made by tools/made_cost.py from kit.sksl; test_face_made
#: holds this copy to critters/made/cost.json.
COST = {
    "base": (1079, 8620), "head person": (0, 0), "head toon": (0, -832), "head beast": (99, -543), "head robot": (-79, -1728),
    "head helm": (-31, -1633), "hair none": (0, 0), "hair short": (88, 88), "hair swept": (96, 96), "hair curls": (118, 98), "hair bob": (143, 143),
    "hair long": (205, 205), "hair pony": (151, 151), "hair bun": (135, 135), "hair braids": (142, 142), "hair crest": (131, 131),
    "hair spikes": (131, 131), "hair hood": (158, 142), "whiskers none": (0, 0), "whiskers thick": (113, 226), "top tee": (0, 0),
    "top jumper": (41, 43), "top hoodie": (106, 237), "top jacket": (63, 189), "top suit": (85, 86), "top coat": (135, 134), "top robe": (81, 197),
    "top armour": (46, 155), "top dress": (101, 188), "top dungarees": (13, 338), "low none": (-121, -121), "low legs": (0, 0), "low skirt": (23, 99),
    "low feet": (-90, -90), "back none": (0, 0), "back cape": (113, 113), "back wings": (108, 108), "back pack": (85, 97), "back tail": (78, 59),
    "back tuft": (22, 3)}
#: tools/shader_size.py's budget is 60,000 (Android's own limit is 100,000).
LIMIT, MOST_STEPS = 59500, 44
_KINDS = ("head", "hair", "whiskers", "top", "low", "back")


def parts(m: dict) -> dict:
    """Which blocks of kit.sksl are joined for this mix."""
    r, h, top = rules(m), HEADS[m["head"]], m["top"]
    tail = (h.get("tail") or "thin") if m["back"] == "tail" else ""
    return {"head": h["d"], "hair": HAIR[r["hair"]][1], "hairpaint": HAIR[r["hair"]][2], "whiskers": "thick" if r["beard"] == "thick" else "none",
            "top": top, "low": "feet" if top == "robe" else "legs" if top in ("dress", "coat") or m["low"] != "skirt" else "skirt",
            "back": "tuft" if tail == "tuft" else m["back"], "backpaint": BACKS[m["back"]][1]}


def size_of(q: dict, steps: int) -> int:
    """How big Android will count this drawing, marched in `steps` steps."""
    each, once = COST["base"]
    for k in _KINDS:
        a, b = COST[f"{k} {q[k]}"]
        each, once = each + a, once + b
    return each * (steps + 3) + once


def steps_for(q: dict) -> int:
    once = size_of(q, 0)
    return min(MOST_STEPS, (LIMIT - once) // (size_of(q, 1) - once))


_TONES = ("#f3d8c6", "#ecc6ac", "#e2b190", "#d39b76", "#bd825d", "#a26b49", "#855439", "#69402b", "#4e2f21", "#382219")
_UNDER = {"w": (1.03, 1, .91), "n": (1, 1, 1), "c": (1, .955, 1.07)}


def _rgb(h: str) -> list:
    return [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def _lin(h: str) -> list:
    return [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in _rgb(h)]


def _cloth(h: str) -> list:
    """A cloth's color as the drawing's light wants it: it looks like the one picked, not brighter."""
    return [v * .62 + .0015 for v in _lin(h)]


def swatch(k: str) -> str:
    n, u = _TONES[int(k[:-1]) - 1], _UNDER[k[-1]]
    return "#" + "".join(f"{int(max(0, min(255, int(n[i:i + 2], 16) * u[j])) + .5):02x}" for j, i in enumerate((1, 3, 5)))


def _skin(m: dict) -> dict:
    if not HEADS[m["head"]].get("skin"):
        s = _cloth(m["col"]["fur"])
        return {"uSkin": s, "uLip": s, "uPalmSkin": _cloth(m["col"]["mark"])}
    n = int(m["skin"][:-1])
    s = [v * (.46 + .56 * (n - 1) / 9) * ((1.04, .97, .88)[i] if n < 4 else 1) for i, v in enumerate(_lin(swatch(m["skin"])))]
    d = _cl(1 - s[0] / .5)
    return {"uSkin": s, "uLip": [s[0] * (.80 + .22 * d) + .035, s[1] * (.52 + .10 * d) + .006, s[2] * (.62 + .22 * d) + .010],
            "uPalmSkin": [v + ((.42, .215, .150)[i] - v) * (.10 + .42 * d) for i, v in enumerate(s)]}


def _mix(a: float, b: float, k: float) -> float:
    return a + (b - a) * k


def build(m: dict) -> list:
    """How wide the chest is, the middle, how long the legs are, how big the head is."""
    s = m["size"]
    return [_mix(.84, 1.24, s["chest"]), _mix(.86, 1.32, s["waist"]), _mix(.80, 1.18, s["tall"]), _mix(.88, 1.22, s["head"])]


def drawing(m: dict) -> dict:
    """Everything an app needs to draw this mix and stand it up: the parts by
    name, the numbers they take, how it stands and moves, and what it wears."""
    r, h, s, c, b, q = rules(m), HEADS[m["head"]], m["size"], m["col"], build(m), parts(m)
    top, back, hair = m["top"], q["back"], q["hair"]
    leg = {"trousers": (.063, .060, 0, 0), "shorts": (.069, .044, .37, 1), "boots": (.061, .070, .34, 2), "skirt": (.046, .044, .60, 1),
           "plates": (.063, .072, .40, 3)}[m["low"] if TOPS[top][1] else "skirt"]
    u = {**_skin(m), "uBuild": b, "uShape": [_mix(.82, 1.20, s["jaw"]), _mix(-.012, .040, s["chin"]), _mix(.78, 1.26, s["nose"]), s["ears"]],
         "uBeast": h.get("beast") or (0, 0, 0, 0), "uSnout": h.get("snout") or (1, 1), "uLeg": (*leg[:3], 0),
         "uMode": [list(PATTERNS).index(m["pattern"]), list(BEARDS).index(r["beard"]) % 4, 1 if r["wear"] in _HATS else 0, 0 if r["eyes"] == "natural" else 1],
         "uMode2": [leg[3], .074 if h.get("tail") == "bushy" else .028, h.get("visor") or 0, s["hairSize"]],
         **{"c" + k[0].upper() + k[1:]: _cloth(c[k]) for k in ("top", "trim", "low", "shoe", "hair", "tip", "eye", "mark", "back")}}
    # How far the parts reach (so nothing is cut off), and the shadow under it.
    big = {"long": .46, "pony": .44, "curls": .40, "bun": .38, "braids": .42, "crest": .36, "hood": .40}.get(hair, .33)
    behind = {"wings": (.62, .12), "cape": (.50, .10), "pack": (.47, .08), "tail": (.56, .20)}.get(back, (.42, 0))
    wide = q["low"] == "skirt" or top in ("dress", "coat")
    span = [max(big, .42 if q["head"] == "beast" else .36 if q["head"] == "robot" else 0), *behind,
            .50 if top == "robe" or back == "cape" else .44 if wide else .40]
    # The picture is pulled back or in, so a tall or a short one still fills it.
    ear = .14 if m["head"] == "rabbit" else .05 if m["head"] in ("fox", "cat") or m["wear"] in _HATS or m["hair"] == "bun" else 0
    high = -.93 + .6 * (b[2] - 1) + 1.165 + (.24 + .27 + ear) * b[3]
    out = max(0, b[1] - 1) * .15 + max(0, b[0] - 1) * .12 + (.055 if top == "robe" else .03 if top == "dress" or m["low"] == "skirt" else
                                                            .012 if top in ("jumper", "hoodie", "coat") else 0)
    skin = swatch(m["skin"]) if h.get("skin") else c["fur"]
    return {"name": m["name"], "parts": q, "steps": steps_for(q), "span": [round(v, 4) for v in span],
            "shadow": .46 if top == "robe" else .42 if back == "cape" else .36, "glove": 1 if top == "armour" else 0,
            "u": {k: [round(float(x), 5) for x in v] for k, v in u.items()}, "build": [round(v, 5) for v in b], "out": round(out, 5),
            "stance": m["stance"], "moves": list(m["moves"]), "frame": [round(1 / max((high + .93) / 1.80, .92), 5), round((high - .93) / 2 + .07, 5)],
            "wear": r["wear"], "cannot": sorted(cannot_wear(m)), "home": m["place"],
            # For the flat drawing a PC with no working graphics card shows.
            "flat": {"f": c["top"], "d": c["trim"], "m": skin, "b": skin, "h": c["hair"] if h.get("skin") and r["hair"] != "none" else "", "e": c["eye"]}}


# ------------------------------------------------------------------ the store --

_LOCK = threading.RLock()
#: Swapped in tests.
dice: Callable[[], float] = random.random
clock: Callable[[], float] = time.time
#: What was last said by a change asked for in words, and what "it" then means.
_TALK: dict = {"said": "", "at": 0.0, "last": "", "dir": 1}
#: How long "a bit more" and "make it blue" are still about the last change.
TALK_KEEP_S = 180.0


def path():
    return _extras()._config_dir() / "face_made.json"


def _load() -> dict:
    try:
        d = json.loads(path().read_text(encoding="utf-8"))
        d = d if isinstance(d, dict) else {}
    except Exception:
        d = {}
    rows = [r for r in d.get("saved") or [] if isinstance(r, dict) and isinstance(r.get("id"), str) and _name(r.get("name"))] if isinstance(d.get("saved"), list) else []
    past, after = ([whole(x) for x in d.get(k) or [] if isinstance(x, dict)][-PAST_MAX:] if isinstance(d.get(k), list) else [] for k in ("past", "next"))
    saved = [{"id": r["id"][:24], "name": _name(r["name"]), "mix": whole({**(r.get("mix") if isinstance(r.get("mix"), dict) else {}), "name": r["name"]})}
             for r in rows][:SAVED_MAX]
    return {"mix": whole(d["mix"]) if isinstance(d.get("mix"), dict) else whole(READY[0]), "saved": saved, "past": past, "next": after}


def _store(d: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def mix() -> dict:
    """The one being worn or worked on."""
    return _load()["mix"]


def _ready_names() -> tuple:
    return tuple(p["name"] for p in READY)


def _put(new: dict, d: Optional[dict] = None) -> bool:
    """`new` is the mix now, with a step back to the one before. False: it is the same."""
    with _LOCK:
        d = d or _load()
        new = whole(new)
        if new == d["mix"]:
            return False
        # A ready-made one that has been changed is not that one any more; a saved
        # one keeps its name, and saving again updates it.
        same = {k: v for k, v in new.items() if k != "name"} == {k: v for k, v in d["mix"].items() if k != "name"}
        if not same and new["name"] == d["mix"]["name"] and new["name"] in _ready_names() and not any(r["name"] == new["name"] for r in d["saved"]):
            new["name"] = ""
        d["past"] = (d["past"] + [d["mix"]])[-PAST_MAX:]
        d["mix"], d["next"] = new, []
        _store(d)
    _used()
    return True


def _used() -> None:
    if not _shown():
        return
    offers = sys.modules.get("jarvis_offers")   # (the check-ins, where this PC has them)
    try:
        if offers:
            offers.note_use("face-made")
    except Exception:
        pass


def public() -> dict:
    """What rides to every face (jarvis_face_extras.public, as `made`)."""
    return drawing(mix())


def summary(m: Optional[dict] = None) -> str:
    """"A fox with a tail, wearing dungarees" - the line under its name."""
    words = tell({**(m or mix()), "name": ""}).split(". ")[0].split(" is ", 1)[1].rstrip(".")
    return words[0].upper() + words[1:] + "."


# ------------------------------------------------------------- what apps draw --

SECTIONS = (
    ("made_start", "Start from one that's ready", "Then change anything you like. All ten are originals."),
    ("made_face", "Head and hair", ""),
    ("made_outfit", "Outfit", ""),
    ("made_extra", "Extras", "One thing on the back and one thing to wear."),
    ("made_color", "Colors", ""),
    ("made_size", "Size and shape", ""),
    ("made_move", "How it stands and moves", "It does its three moves by itself now and then, and when you tap it."),
    ("made_saved", "Saved characters", "Open one to go on with it. Saving again under the same name updates it."),
)
SAY = {"made_start": "\"Surprise me with a new character\", \"make me a character: a fox in a green coat\".",
       "made_face": "\"Give your character longer hair\", \"make it a robot\", \"add a thick gray beard\".",
       "made_outfit": "\"Put your character in a yellow hoodie\", \"add stripes to your outfit\".",
       "made_extra": "\"Give your character a red cape\", \"put on glasses\", \"take off the hat\".",
       "made_color": "\"Make your boots red\", \"make your outfit darker\", \"give your character green eyes\".",
       "made_size": "\"Make your character taller\", \"a bit broader shoulders\", \"smaller nose\".",
       "made_move": "\"Take a bow\", \"teach your character to dance\", \"stand with your arms crossed\".",
       "made_saved": "\"Save your character as Juno\", \"switch to Juno\", \"list my characters\"."}


def rows() -> list:
    """The builder's options, as jarvis_face_extras.view lists its own. Three
    kinds are new to an app: "slider" (0..1), "color" ("#rrggbb"), and a choice
    whose `pics` names the strip of small pictures its choices are in."""
    m = mix()
    r, why = rules(m), rules(m)["why"]
    h, out = HEADS[m["head"]], []

    def choice(key, section, label, table, value, detail="", pics="", skip=()):
        out.append({"id": "made_" + key, "section": section, "label": label, "detail": detail, "kind": "choice", "default": BASE.get(key), "value": value,
                    "faces": [FACE], **({"pics": pics} if pics else {}),
                    "choices": [{"id": k, "label": v if isinstance(v, str) else v["n"] if isinstance(v, dict) else v[0],
                                 **({"off": skip[k]} if k in skip else {})} for k, v in table.items()]})

    choice("head", "made_face", "Head", HEADS, m["head"], pics="head")
    no_hair = {} if h.get("hair") else {k: why.get("hair") or f"Hair doesn't sit on a {h['n'].lower()}. A hood does." for k in HAIR if k not in ("none", "hood")}
    choice("hair", "made_face", "Hair", HAIR, r["hair"], why.get("hair", ""), "hair", no_hair)
    if h.get("beard"):
        choice("beard", "made_face", "Beard", BEARDS, r["beard"], "", "beard")
    if h.get("eyes"):
        choice("eyes", "made_face", "Eyes", EYES, r["eyes"], "", "eyes")
    choice("top", "made_outfit", "Outfit", TOPS, m["top"], pics="top")
    choice("pattern", "made_outfit", "Pattern", PATTERNS, m["pattern"], "In the second color.", "pattern")
    if TOPS[m["top"]][1]:
        choice("low", "made_outfit", "Lower half", LOWS, m["low"], "", "low")
    choice("back", "made_extra", "On the back", BACKS, m["back"], pics="back")
    choice("wear", "made_extra", "To wear", WEARS, r["wear"], why.get("wear", ""), "wear", cannot_wear(m))
    FE = _extras()
    choice("place", "made_extra", "Its home", {k: FE.PLACES[k][0] for k in _places()}, m["place"], "Where it is when its place is \"Its own home\".")
    for k in color_keys(m):
        out.append({"id": "made_color_" + k, "section": "made_color", "label": _color_label(m, k), "detail": "", "kind": "color",
                    "default": BASE["col"][k], "value": m["col"][k], "faces": [FACE], "choices": [{"id": x, "label": color_word(x), "swatch": x} for x in PALETTE]})
    if h.get("skin"):
        tones = next(o for o in FE.OPTIONS if o.id.startswith("skin_")).choices[1:]
        out.append({"id": "made_skin", "section": "made_color", "label": "Skin tone", "detail": "", "kind": "choice", "default": BASE["skin"], "value": m["skin"],
                    "faces": [FACE], "choices": [{"id": c[0], "label": c[1], "swatch": FE.swatch(c[0])} for c in tones]})
    for k, label, low, high in SIZES:
        if k in ("jaw", "chin", "nose", "ears") and not h.get("shape") or k == "hairSize" and r["hair"] in ("none", "hood"):
            continue
        out.append({"id": "made_size_" + k, "section": "made_size", "label": label, "detail": "", "kind": "slider", "default": BASE["size"][k],
                    "value": round(m["size"][k], 3), "low": low, "high": high, "faces": [FACE], "choices": []})
    choice("stance", "made_move", "How it stands", STANCES, m["stance"], pics="stance")
    for i, n in enumerate(("First", "Second", "Third")):
        choice(f"move{i + 1}", "made_move", f"{n} move", MOVES, m["moves"][i], pics="moves")
    return out


def color_keys(m: dict) -> list:
    """The colors that show on this one."""
    r, h = rules(m), HEADS[m["head"]]
    out = ["top", "trim"] + (["low"] if TOPS[m["top"]][1] else []) + ["shoe"]
    if h.get("skin"):
        out += ["hair"] + (["tip"] if r["hair"] not in ("none", "hood") else [])
    elif r["hair"] not in ("none", "hood"):
        out += ["hair", "tip"]
    return out + ["eye"] + ([] if h.get("skin") else ["fur", "mark"]) + ([] if m["back"] in ("none", "tail") else ["back"])


def _color_label(m: dict, k: str) -> str:
    h = HEADS[m["head"]]
    if k == "back":
        return BACKS[m["back"]][0]
    if k == "fur":
        return "Fur" if h["d"] == "beast" else "Metal"
    if k == "hair" and rules(m)["hair"] == "none":
        return "Brows"
    return COLOR_NAMES[k]


def panel() -> dict:
    """The builder's own part of the document: its screens' order and words, the
    ones to start from, the ones saved, and whether there is a step back."""
    d = _load()
    m = d["mix"]
    return {"face": FACE, "name": m["name"], "about": summary(m), "sections": [{"id": i, "title": t, "detail": x, "say": SAY[i]} for i, t, x in SECTIONS],
            "ready": [p["name"] for p in READY], "sets": [list(s[:4]) for s in COLOR_SETS],
            "saved": [{"id": r["id"], "name": r["name"], "open": r["name"] == m["name"], "about": summary(r["mix"]),
                       "colors": [swatch(r["mix"]["skin"]) if HEADS[r["mix"]["head"]].get("skin") else r["mix"]["col"]["fur"], *(r["mix"]["col"][k] for k in ("top", "trim", "low"))]}
                      for r in d["saved"]],
            "back": bool(d["past"]), "again": bool(d["next"]), "full": len(d["saved"]) >= SAVED_MAX}


# --------------------------------------------------------------- one change --

def _ok(said: str, changed: bool = True) -> tuple:
    return 200, {"ok": True, "said": said, "changed": changed}


def _no(why: str) -> tuple:
    return 400, {"ok": False, "error": why}


def step_back(again: bool = False) -> tuple:
    a, b = ("next", "past") if again else ("past", "next")
    with _LOCK:
        d = _load()
        if not d[a]:
            return _ok("There's nothing to put back." if again else "That's as far back as it goes.", False)
        d[b] = (d[b] + [d["mix"]])[-PAST_MAX:]
        d["mix"] = d[a].pop()
        _store(d)
    return _ok("Put back." if again else "Back a step.")


def save(name: str = "") -> tuple:
    """Keep it under a name; the same name again updates that one."""
    with _LOCK:
        d = _load()
        name = _name(name) or d["mix"]["name"]
        if not name:
            return _no("Give it a name first.")
        new = whole({**d["mix"], "name": name})
        at = next((r for r in d["saved"] if r["name"].lower() == name.lower()), None)
        if at is None and len(d["saved"]) >= SAVED_MAX:
            return _no(f"That's {SAVED_MAX} saved, which is as many as fit. Delete one first.")
        if at is None:
            used = {r["id"] for r in d["saved"]}
            n = int(clock() * 1000)
            while f"c{n}" in used:
                n += 1
            d["saved"].insert(0, {"id": f"c{n}", "name": name, "mix": new})
        else:
            at.update(name=name, mix=new)
        d["mix"] = new
        _store(d)
    _used()
    return _ok(f"Saved as {name}." if at is None else f"{name} is updated.")


def open_saved(key: str) -> tuple:
    """One saved, by its id or its name; or one of the ten."""
    d, w = _load(), str(key or "").lower()
    got = next((r["mix"] for r in d["saved"] if w in (r["id"].lower(), r["name"].lower())), None) \
        or next((whole(p) for p in READY if p["name"].lower() == w), None)
    if got is None:
        return _no("There is no character saved under that name.")
    return _ok(f"Here's {got['name']}.", _put(got, d))


def delete(key: str) -> tuple:
    with _LOCK:
        d = _load()
        at = next((r for r in d["saved"] if r["id"] == key), None)
        if at is None:
            return _no("There is no character saved under that name.")
        d["saved"].remove(at)
        _store(d)
    return _ok(f"{at['name']} is deleted. The character on show stays as it is.")


def surprise(what: str = "all") -> tuple:
    m = _surprise(mix(), what)
    _put(m)
    return _ok({"all": "How about this one? Say \"go back\" if you liked the last one better.", "outfit": "Here's a new outfit.",
                "colors": "Here are some new colors."}[what])


def _surprise(now: dict, what: str) -> dict:
    """A new mix by chance that still looks chosen."""
    def one(a):
        a = list(a)
        return a[min(len(a) - 1, int(dice() * len(a)))]

    def near(v, k):
        return _cl(v + (dice() - .5) * k)

    m, every = whole(now), what == "all"
    if every:
        m["name"] = ""
        m["head"] = one(("person", "person", "person", "cartoon", "cartoon", "fox", "cat", "bear", "rabbit", "robot", "knight", "visor"))
        h = HEADS[m["head"]]
        m["skin"] = f"{1 + min(9, int(dice() * 10))}{one('wnc')}"
        m["hair"] = one([k for k in HAIR if k != "none"]) if h.get("skin") else "hood" if dice() < .15 else "none"
        m["beard"] = one(("stubble", "moustache", "close", "thick")) if h.get("beard") and m["hair"] not in ("bob", "long", "pony", "braids") and dice() < .4 else "none"
        m["eyes"], m["stance"] = "cartoon" if dice() < .3 else "natural", one(STANCES)
        rest = list(MOVES)
        m["moves"] = [rest.pop(min(len(rest) - 1, int(dice() * len(rest)))) for _ in range(3)]
        for k in m["size"]:
            m["size"][k] = near(BASE["size"][k], .8)
        m["size"]["ears"] = 1.0 if h.get("skin") and dice() < .15 else 0.0
        if not h.get("skin") or m["head"] == "cartoon":
            m["size"]["head"] = near(.58, .3)
        m["place"] = one(_places())
        m["col"]["eye"] = one(("#7fe3ff", "#ffd08a", "#a9e07a", "#ff9ab0") if h["d"] in ("robot", "helm") else
                              ("#4a7a5a", "#5b3a22", "#4f7f92", "#7a6a2a", "#6a4a7a", "#3a2a20"))
    h = HEADS[m["head"]]
    if every or what == "outfit":
        m["top"] = one(("armour", "coat", "jacket")) if h["d"] == "helm" and dice() < .5 else one(TOPS)
        m["low"] = one(("plates", "boots")) if m["top"] == "armour" else one(("trousers", "trousers", "shorts", "boots", "skirt"))
        m["pattern"] = "plain" if dice() < .45 else one(PATTERNS)
        m["back"] = "tail" if h.get("tail") and dice() < .7 else "none" if dice() < .55 else one(("cape", "wings", "pack"))
        m["wear"] = "none" if dice() < .6 else one(WEARS)
        if m["wear"] in cannot_wear(m):
            m["wear"] = "none"
    if every or what == "colors":
        s, turn = one(COLOR_SETS), dice() < .25
        m["col"].update(top=s[1 if turn else 0], trim=s[0 if turn else 1], low=s[2], shoe=s[3], back=s[4])
        m["col"]["hair"], m["col"]["tip"] = one(_HAIR_COLORS)
        if m["head"] in _FURS:
            m["col"]["fur"], m["col"]["mark"] = one(_FURS[m["head"]])
    return whole(m)


def handle(key: str, value) -> Optional[tuple]:
    """ONE change from an app or a sentence, or None when `key` is not this
    module's: "made_<part>" and its value, or one of "made": surprise, outfit,
    colors, back, again, new, use (put it on show); "made_ready", "made_open", "made_delete",
    "made_save", "made_set", "made_mix" (undo's own) and "made_say"."""
    if not isinstance(key, str) or key != "made" and not key.startswith("made_"):
        return None
    if key == "made":
        if value in ("surprise", "outfit", "colors"):
            return surprise({"surprise": "all"}.get(value, value))
        if value in ("back", "again"):
            return step_back(value == "again")
        if value == "use":
            said = "It's on show already." if _shown() else _wear_it()
            return _ok(said, said.startswith("I'm"))
        if value == "new":
            return _ok("A plain one to start from.", _put(BASE))
        return _no("That is not something the character builder does.")
    if key == "made_say":
        return ask(str(value))
    if key == "made_play":
        return (200, {"ok": True, "said": f"Watch this: {_low(MOVES[value])}.", "changed": False, "play": value}) if value in MOVES else _no("It has no move like that.")
    if key == "made_save":
        return save(str(value))
    if key in ("made_open", "made_ready"):
        return open_saved(str(value))
    if key == "made_delete":
        return delete(str(value))
    if key == "made_mix":
        return put_back(value)
    m, part = mix(), key[5:]
    if part == "set" and isinstance(value, int) and not isinstance(value, bool) and 0 <= value < len(COLOR_SETS):
        s = COLOR_SETS[value]
        m["col"].update(top=s[0], trim=s[1], low=s[2], shoe=s[3], back=s[4])
        return _ok("New colors.", _put(m))
    if part in SETS and isinstance(value, str) and value in SETS[part]:
        return _pick(m, part, value)
    if part == "place" and value in _places():
        m["place"] = value
        return _ok(f"Its home is {_place_words(value)} now.", _put(m))
    if part == "skin" and isinstance(value, str) and re.fullmatch(r"(?:[1-9]|10)[wnc]", value):
        m["skin"] = value
        return _ok("New skin tone.", _put(m))
    if part.startswith("color_") and part[6:] in m["col"] and isinstance(value, str) and _HEX.fullmatch(value.lower()):
        k = part[6:]
        if k == "hair" and m["col"]["tip"] == m["col"]["hair"]:
            m["col"]["tip"] = value.lower()
        m["col"][k] = value.lower()
        return _ok(f"{_color_label(m, k)}: {color_word(value.lower())}.", _put(m))
    if part.startswith("size_") and part[5:] in m["size"] and isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1:
        m["size"][part[5:]] = float(value)
        return _ok(f"{next(x[1] for x in SIZES if x[0] == part[5:])} changed.", _put(m))
    if re.fullmatch(r"move[123]", part) and value in MOVES:
        i = int(part[4]) - 1
        if value in m["moves"]:                 # already one of the three: the two change places
            m["moves"][m["moves"].index(value)] = m["moves"][i]
        m["moves"][i] = value
        return _ok(f"New move: {_low(MOVES[value])}.", _put(m))
    return _no("That is not a choice for your character.")


def _pick(m: dict, part: str, value: str) -> tuple:
    if part == "head" and value != m["head"]:
        _new_head(m, value)
    m[part] = value
    said = _label(part, value)
    r = rules(m)
    changed = _put(m)
    words = f"{ {'head': 'Head', 'hair': 'Hair', 'beard': 'Beard', 'eyes': 'Eyes', 'top': 'Outfit', 'pattern': 'Pattern', 'low': 'Lower half', 'back': 'On the back', 'wear': 'Wearing', 'stance': 'Stands'}[part]}: {said}."
    return _ok(words + (" " + r["why"][part] if part in r["why"] and part != "low" and r[part] != value else ""), changed)


def _new_head(m: dict, head: str, colored: bool = False) -> None:
    """A new head brings its own fur or metal, and drops what cannot stay."""
    h = HEADS[head]
    if h.get("col") and not colored:
        m["col"]["fur"], m["col"]["mark"] = h["col"]
    if not h.get("hair") and m["hair"] != "hood":
        m["hair"] = "none"
    if h["d"] in ("robot", "helm"):
        m["col"]["eye"] = "#7fe3ff"
    elif _hsl(m["col"]["eye"])[2] > .7:
        m["col"]["eye"] = "#4a7a5a"
    if h.get("tail") and m["back"] == "none":
        m["back"] = "tail"
    if not h.get("tail") and m["back"] == "tail":
        m["back"] = "none"


def _low(s: str) -> str:
    return s[:1].lower() + s[1:]


def _label(slot: str, i: str) -> str:
    v = SETS[slot][i]
    return (v if isinstance(v, str) else v["n"] if isinstance(v, dict) else v[0]).lower()


def _place_words(k: str) -> str:
    n = _extras().PLACES[k][0]
    return _low(n) if n.startswith("The ") or k in ("space", "aurora", "bamboo", "puddles") else "the " + _low(n)


# ------------------------------------------------------------ asked in words --
#
# plan() reads a request and changes a COPY; ask() does it. hear() is the strict
# door for a sentence out of a chat: it lets one in only when it is about this
# character and every word of it was understood, so "make the header red" and
# "write a story about my character's cape" go where they always went.

_COL = {"black": "#1f1f23", "charcoal": "#34373d", "grey": "#7d838a", "gray": "#7d838a", "silver": "#c4cad0", "white": "#efece6", "cream": "#eadfc6",
        "ivory": "#eee6d2", "beige": "#d3bf9c", "tan": "#c19a6b", "sand": "#d2b98a", "brown": "#6b442a", "chocolate": "#4a2c1c", "copper": "#b06a3a",
        "bronze": "#8f6a35", "gold": "#c9a24a", "golden": "#c9a24a", "yellow": "#e3c22f", "mustard": "#c79a2b", "orange": "#dd7a2c", "rust": "#a84a22",
        "red": "#b8322e", "scarlet": "#c42a22", "crimson": "#96202f", "maroon": "#651f2a", "burgundy": "#6d2233", "pink": "#dd7f9e", "rose": "#c4586f",
        "magenta": "#b83280", "purple": "#6a4594", "violet": "#7a55b0", "lavender": "#a99ad0", "lilac": "#b8a2d2", "plum": "#5b2f57", "indigo": "#3b3a86",
        "navy": "#1f2c4c", "blue": "#2f62a8", "sky": "#79b0d8", "turquoise": "#3aa9a5", "teal": "#21706f", "cyan": "#3fb6cf", "aqua": "#5cc0c4",
        "mint": "#93cfae", "green": "#3b7d4a", "emerald": "#1f7a56", "olive": "#6f7238", "lime": "#9cc23a", "forest": "#2c5238", "blonde": "#c99c50",
        "blond": "#c99c50", "ginger": "#b05a26", "auburn": "#7a3320", "brunette": "#3a241a"}


def _w(words: str):
    return re.compile(r"\b(?:" + words + r")\b")


#: (part, option, words for it). The longer, surer words first.
_PARTS = tuple((a, b, _w(c)) for a, b, c in (
    ("head", "visor", r"space ?helmet|astronaut|visor|space ?suit"), ("head", "knight", r"knight|helmet|helm"), ("head", "robot", r"robot|android|bot"),
    ("head", "cartoon", r"cartoon(?:y)?(?: head| face)?(?! (?:\w+ )?eyes)|toon"), ("head", "person", r"person|human|man|woman|guy|girl|boy|lady"),
    ("head", "fox", r"fox"), ("head", "cat", r"cat|kitty|kitten"), ("head", "bear", r"bear"), ("head", "rabbit", r"rabbit|bunny|hare"),
    ("hair", "none", r"bald|no hair|shaved head"), ("hair", "hood", r"hood up|hood on|hood"), ("hair", "pony", r"pony ?tail"),
    ("hair", "braids", r"braids?|plaits?|pigtails?"), ("hair", "bun", r"(?:hair )?bun|top ?knot"), ("hair", "bob", r"bob"),
    ("hair", "curls", r"curls|curly(?: hair)?|afro"), ("hair", "crest", r"mohawk|crest"), ("hair", "spikes", r"spikes|spiky(?: hair)?|spiked hair"),
    ("hair", "swept", r"swept(?: back)?(?: hair)?|slicked(?: back)?(?: hair)?"), ("hair", "long", r"long(?:,? \w+)? hair"),
    ("hair", "short", r"short(?:,? \w+)? hair|parted hair|side part(?:ing)?"),
    ("beard", "none", r"clean ?shaven|no beard|no moustache|no mustache"), ("beard", "stubble", r"stubble|five o'?clock shadow"),
    ("beard", "moustache", r"moustache|mustache|tache"), ("beard", "thick", r"(?:thick|big|bushy|long|full)(?: \w+)? beard"),
    ("beard", "close", r"(?:close|short|trimmed)(?: \w+)? beard|goatee|beard"),
    ("eyes", "cartoon", r"(?:big )?cartoon(?: \w+)? eyes|big(?: \w+)? eyes"), ("eyes", "natural", r"(?:natural|normal|real)(?: \w+)? eyes"),
    ("top", "tee", r"t-? ?shirt|tee"), ("top", "jumper", r"sweater|jumper|pullover"), ("top", "hoodie", r"hoodie|hoody|sweatshirt"),
    ("top", "suit", r"suit|tuxedo|tux|blazer"), ("top", "coat", r"(?:long |trench ?|over)?coat"), ("top", "jacket", r"(?:leather )?jacket|bomber"),
    ("top", "dungarees", r"dungarees|overalls"), ("top", "armour", r"(?<!leg )armou?r"), ("top", "dress", r"dress|gown"), ("top", "robe", r"(?:wizard )?robes?|kimono"),
    ("low", "skirt", r"skirt|kilt"), ("low", "shorts", r"shorts"), ("low", "plates", r"leg armou?r|greaves"), ("low", "boots", r"(?:tall |high |long )?boots"),
    ("low", "trousers", r"trousers|pants|jeans|slacks|leggings"),
    ("back", "cape", r"cape|cloak"), ("back", "wings", r"wings"), ("back", "pack", r"back ?pack|rucksack|bag"), ("back", "tail", r"tail"),
    ("wear", "beanie", r"beanie|woolly hat|wooly hat|bobble hat"), ("wear", "party", r"party hat"), ("wear", "crown", r"crown"),
    ("wear", "gradcap", r"graduation (?:cap|hat)|mortar ?board"), ("wear", "propeller", r"propeller (?:cap|hat)"),
    ("wear", "leafcrown", r"leaf crown|laurels?|wreath"), ("wear", "phones", r"headphones|headset"), ("wear", "glasses", r"glasses|spectacles|specs"),
    ("wear", "scarf", r"scarf"), ("wear", "bowtie", r"bow ?tie"), ("wear", "garland", r"garland|flower necklace|flowers"), ("wear", "bell", r"bell(?: collar)?|collar"),
    ("pattern", "stripes", r"stripes|striped|stripy"), ("pattern", "checks", r"checks|checked|checkered|plaid|tartan"),
    ("pattern", "dots", r"(?:polka )?dots|spots|spotted|dotted"), ("pattern", "zigzag", r"zig ?-?zags?"), ("pattern", "star", r"stars?"),
    ("pattern", "moon", r"moons?"), ("pattern", "leaf", r"leaf"), ("pattern", "plain", r"plain|no pattern"),
    ("stance", "crossed", r"cross(?:ed)? (?:\w+ )?arms|(?:\w+ )?arms (?:crossed|folded)|fold (?:\w+ )?arms"),
    ("stance", "proud", r"hands on (?:\w+ )?hips|proud(?:ly)?|confident(?:ly)?|heroic(?:ally)?"), ("stance", "formal", r"hands behind(?: \w+)? back|formal(?:ly)?"),
    ("stance", "calm", r"hands (?:together|clasped)|calm(?:ly)?"), ("stance", "shy", r"shy(?:ly)?|bashful(?:ly)?|nervous(?:ly)?"),
    ("stance", "easy", r"relax(?:ed)?|casual(?:ly)?|at ease|arms down|arms at (?:\w+ )?sides?")))
_MOVE_WORDS = tuple((a, _w(b)) for a, b in (
    ("spin", r"spin(?: around)?|turn around|twirl"), ("look", r"look around|look about"), ("wave", r"wave(?: at me)?|say (?:hi|hello)"),
    ("bow", r"(?:take a |do a |give (?:me |us )?a )?bow(?! ?tie)|curtsy"), ("salute", r"salute"), ("stretch", r"stretch"), ("shrug", r"shrug"),
    ("dance", r"(?:little )?dance|boogie"), ("hop", r"hop|jump"), ("heart", r"hand on (?:\w+ )?heart"), ("think", r"think(?: it over)?"),
    ("clap", r"clap|applaud"), ("flex", r"flex|show (?:\w+ )?muscles"), ("nod", r"nod")))
_UP = _w(r"bigger|larger|wider|broader|longer|more|higher|taller|fuller|thicker")
_DOWN = _w(r"smaller|narrower|shorter|slimmer|less|lower|thinner|littler|tinier")
_BIG, _SMALL = _w(r"big|long|wide|broad|huge"), _w(r"small|short|narrow|tiny")
#: (size, words for it, how it is called, does it stand in the plural)
_SIZED = tuple((a, _w(b), c, d) for a, b, c, d in (
    ("head", "head", "head", 0), ("jaw", "jaw", "jaw", 0), ("chin", "chin", "chin", 0), ("nose", "nose", "nose", 0), ("chest", "shoulders?|chest", "shoulders", 1),
    ("waist", "waist|middle|belly|tummy|stomach", "middle", 0), ("tall", "legs?|height", "legs", 1),
    ("hairSize", r"hair|curls|afro|crest|mohawk|braids|bun|pony ?tail", "hair", 0)))
#: Said of all of it, with no part named.
_ALL_OF_IT = tuple((a, b, _w(c), d) for a, b, c, d in (
    ("tall", 1, "taller|tall", "taller"), ("tall", -1, "shorter|short", "shorter"), ("waist", 1, "fatter|heavier|rounder|chubbier|chubby|stout|plump", "rounder"),
    ("waist", -1, "slimmer|thinner|skinnier|skinny|slim|thin|leaner", "slimmer"), ("chest", 1, "stronger|muscular|beefier|broader|strong|burly", "broader"),
    ("chest", -1, "narrower", "narrower")))
#: What a color is for; the first that is named wins.
_TARGET = tuple((a, _w(b)) for a, b in (
    ("tip", r"(?:hair )?tips|highlights|streaks"), ("hair", r"hair|beard|moustache|mustache|eyebrows|brows|stubble|curls|braids|bun|pony ?tail|mohawk|crest|spikes|bob"),
    ("eye", "eyes?"), ("shoe", "shoes?|boots|trainers|sneakers|feet"), ("back", r"cape|cloak|wings|back ?pack|rucksack|bag"),
    ("low", "trousers|pants|jeans|slacks|shorts|skirt|leggings|legs|lower half|dungarees|overalls"), ("mark", "markings?|muzzle|snout|ears?|belly"),
    ("trim", r"second colou?r|trim|cuffs?|stripes|dots|spots|checks|pattern|zig ?-?zags?|tie|star|moon|leaf|belt|hem|lining"),
    ("fur", "fur|helmet|head|metal|body"), ("skin", "skin"),
    ("top", r"outfit|clothes|top|shirt|t-? ?shirt|tee|sweater|jumper|hoodie|suit|coat|jacket|armou?r|dress|robes?|gown|sleeves")))
#: Whose color a part's is, when only the part was named.
_COLOR_OF = {"hair": "hair", "beard": "hair", "back": "back", "top": "top", "low": "low", "pattern": "trim", "head": "fur", "eyes": "eye", "wear": ""}
#: Other people's characters, and real people. Every part here is an original.
_KNOWN = _w(r"spider-? ?man|bat-? ?man|super-? ?man|iron ?man|hulk|thor|captain america|wonder woman|wolverine|deadpool|joker|omni-? ?man|invincible|goku|naruto"
            r"|pikachu|pokemon|mario|luigi|sonic|zelda|link|master chief|kratos|minion|shrek|elsa|mickey(?: mouse)?|minnie(?: mouse)?|donald duck|bugs bunny|spongebob"
            r"|homer simpson|bart simpson|darth vader|yoda|baby yoda|grogu|chewbacca|r2-? ?d2|c-? ?3po|harry potter|hermione|gandalf|frodo|jack sparrow|indiana jones"
            r"|james bond|john wick|terminator|optimus prime|groot|baymax|wall-?e|totoro|barbie|taylor swift|elon musk|beyonce|the rock|trump|obama|biden")
_OFF = _w("no|remove|without|lose|take off|take away|get rid of|drop|delete|ditch|turn off|off")
_SKIN = _w("skin")
_SKIN_HOW = _w("very dark|deepest|darkest|very pale|palest|lightest|darker|deeper|lighter|paler|fairer|dark|deep|pale|fair|light|medium|warmer|warm|cooler|cool|neutral")
_AMOUNT = _w("a (?:little|bit|touch|tad)|slightly|much|a lot|way|loads|really|far|little|bit|even")
_EARS = _w("(?:point(?:ed|y)|elf|round(?:ed)?) ears")
_DARKER = _w("darker|lighter|brighter|paler|dark|deep|light|pale|pastel|bright")
_AGAIN = _w("more|again|keep going|even more|further")
#: Words that carry nothing of their own here: with these and the ones above
#: there must be nothing left over before a chat's sentence counts as ours.
_FILL = frozenset("""a an the your my its his her their you yourself him them it this that these those one ones some and with in on of to for into as but also too then plus
    please now just make making made give giving given put putting add adding change turn set switch swap wear wearing dress dressed try have having has get use grow shave teach
    learn know how do can could would will like let let's lets want i i'd be is are look looking bit more less character face head clothes outfit color colors colour colours
    style instead from up down off take remove lose no without get rid drop ditch hold stand standing front side atlas hey okay ok all new different own atlas's what who
    build create design me us another only really very so much again hat cap by at someone somebody something kind sort shaped tone hands trick move moves""".split())
_HELP = ("You can ask for a look (\"make me a character: a fox in a green coat\"), one change (\"give your character longer hair\", \"red boots\"), "
         "a size (\"make your character taller\"), a move (\"take a bow\"), or say \"surprise me with a new character\" or \"save your character as Juno\".")
_BITS = re.compile(r"\s*(?:,|:|\bthen\b|\band\b|\bwith\b|\bplus\b|\bbut\b|\bin (?=an? |\w+ ))\s*")


def _lower(s) -> str:
    return " " + " ".join(re.sub(r"[^a-z0-9'#,:\- ]+", " ", str(s or "").lower().replace("\u2019", "'")).split()) + " "


def _hsl(h: str) -> tuple:
    r, g, b = _rgb(h)
    a, z = max(r, g, b), min(r, g, b)
    d, li = a - z, (a + z) / 2
    hue = 0.0 if not d else ((g - b) / d) % 6 if a == r else (b - r) / d + 2 if a == g else (r - g) / d + 4
    return hue * 60, d / (1 - abs(2 * li - 1)) if d else 0.0, li


def _hex(hue: float, s: float, li: float) -> str:
    c = (1 - abs(2 * li - 1)) * s
    x, m = c * (1 - abs((hue / 60) % 2 - 1)), li - c / 2
    q = ((c, x, 0), (x, c, 0), (0, c, x), (0, x, c), (x, 0, c), (c, 0, x))[int(hue / 60) % 6]
    return "#" + "".join(f"{int(255 * _cl(v + m) + .5):02x}" for v in q)


def _shade(h: str, k: float) -> str:
    hue, s, li = _hsl(h)
    return _hex(hue, s, max(.05, min(.94, li + k)))


def color_word(h: str) -> str:
    """The nearest color with a name, for "Shoes: red"."""
    a = _rgb(h)
    return min(_COL, key=lambda k: sum((p - q) ** 2 for p, q in zip(a, _rgb(_COL[k]))))


def _color_in(t: str) -> Optional[tuple]:
    """(#rrggbb, what it was called) for the first color in the words."""
    m = re.search(r"#[0-9a-f]{6}\b", t)
    if m:
        return m[0], m[0]
    at = min(((m.start(), k) for k in _COL for m in [re.search(r"\b" + k + r"\b", t)] if m), default=None)
    if at is None:
        return None
    word, before = at[1], t[:at[0]].split()[-1:]
    h = _COL[word]
    if before and before[0] in ("dark", "deep"):
        return _shade(h, -.13), "dark " + word
    if before and before[0] in ("light", "pale", "pastel"):
        return _shade(h, .18), "light " + word
    if before and before[0] == "bright":
        hue, s, li = _hsl(h)
        return _hex(hue, min(1, s + .25), min(.6, li + .08)), "bright " + word
    return h, word


def _called(slot: str, i: str) -> str:
    """A part as it is said: "a red cape", "curls", "standing proud"."""
    n = {"coat": "coat", "boots": "boots", "close": "beard"}.get(i) or _label(slot, i).split(",")[0]
    if slot == "hair":
        return {"none": "no hair", "hood": "a hood", "pony": "a ponytail", "bun": "a bun", "bob": "a bob", "crest": "a crest", "curls": "curls", "braids": "braids"}.get(i, n + " hair")
    if slot == "beard":
        return {"none": "no beard", "stubble": "stubble"}.get(i, "a " + n)
    if slot == "stance":
        return "arms crossed" if i == "crossed" else "standing " + n
    if slot == "pattern":
        return "no pattern" if i == "plain" else f"a {n} on the front" if i in ("star", "moon", "leaf") else n
    if slot == "eyes":
        return n + " eyes"
    return n if n.endswith("s") and n != "dress" or i in ("armour", "plates") else "a " + n


def _and(a: list) -> str:
    return "".join(a) if len(a) < 2 else ", ".join(a[:-1]) + " and " + a[-1]


def _one(t: str, m: dict, c: dict, did: list) -> bool:
    """One piece of what was asked ("a red cape"): changes `m`, adds what it did
    to `did`, keeps in `c` what "it" now means. True: understood."""
    amount = .12 if re.search(r"\b(?:a (?:little|bit|touch|tad)|slightly)\b", t) else .42 if re.search(r"\b(?:much|a lot|way|loads|really|far)\b", t) else .24
    off, col, h = bool(_OFF.search(t)), _color_in(t), HEADS[m["head"]]
    human = bool(h.get("skin"))

    mv = next((k for k, rx in _MOVE_WORDS if rx.search(t)), None)
    if mv and not re.search(r"\bhands? on\b.*\bhips\b", t):
        c["play"] = mv
        if re.search(r"\b(?:learn|teach|add|give (?:it|him|her|them|you)|know|swap)\b", t) and not off:
            if mv not in m["moves"]:
                m["moves"] = [mv, *m["moves"]][:3]
            did.append(f"a new move, \"{_low(MOVES[mv])}\"")
        else:
            c["shown"] = MOVES[mv]
        return True

    if _SKIN.search(t) or c.get("last") == "skin" and re.search(r"\b(?:darker|lighter|paler|deeper|warmer|cooler)\b", t) and not any(rx.search(t) for _k, rx in _TARGET):
        c["last"] = "skin"
        if not human:
            c["why"] = f"A {h['n'].lower()} has no skin tone, but its {'fur' if h['d'] == 'beast' else 'main color'} can be any color."
            return True
        n, u, st = int(m["skin"][:-1]), m["skin"][-1], 1 if amount < .2 else 3 if amount > .4 else 2
        how = next((v for p, v in (("darker|deeper", n + st), ("lighter|paler|fairer", n - st), ("very dark|deepest|darkest", 10), ("dark|deep|black", 9),
                                   ("very pale|palest|lightest", 1), ("pale|fair|light|white", 2), ("brown", 7), ("medium|tan|olive", 5)) if re.search(rf"\b(?:{p})\b", t)), None)
        u = "w" if re.search(r"\bwarm(?:er)?\b", t) else "c" if re.search(r"\bcool(?:er)?\b", t) else "n" if re.search(r"\bneutral\b", t) else u
        if how is None and u == m["skin"][-1]:
            c["why"] = "People and cartoons come in ten natural skin tones. Robots, helmets and animals take any color." if col else \
                "Say darker, lighter, warmer or cooler."
            return True
        m["skin"] = f"{max(1, min(10, n if how is None else how))}{u}"
        did.append(f"skin tone {m['skin'][:-1]} of 10")
        return True
    e = _EARS.search(t)
    if e:
        m["size"]["ears"] = 0.0 if off or e[0].startswith("round") else 1.0
        did.append("pointed ears" if m["size"]["ears"] else "round ears")
        return True

    hit = False
    up, down = bool(_UP.search(t)), bool(_DOWN.search(t))
    part = next((q for q in _SIZED if q[1].search(t)), None)
    plain_big = bool(_BIG.search(t)) and not down
    if part and (up or down or (_BIG.search(t) or _SMALL.search(t)) and part[0] != "hairSize"):
        k, _rx, name, many = part
        big = up and not down or not up and plain_big
        c.update(last="size:" + k, dir=1 if big else -1)
        hit = True
        if k == "hairSize" and re.search(r"\blonger\b", t) and m["hair"] in ("short", "swept", "none"):
            m["hair"] = "short" if m["hair"] == "none" else "bob"
            did.append(_called("hair", m["hair"]))
        elif k == "hairSize" and re.search(r"\bshorter\b", t) and m["hair"] in ("bob", "long"):
            m["hair"] = "bob" if m["hair"] == "long" else "short"
            did.append(_called("hair", m["hair"]))
        else:
            was = m["size"][k]
            m["size"][k] = _cl(was + (amount if big else -amount)) if up or down else .82 if big else .18
            if abs(m["size"][k] - was) < .01:
                c["why"] = f"That's as {'big' if big else 'small'} as the {name} {'go' if many else 'goes'}."
            else:
                word = {"tall": ("longer", "shorter"), "chin": ("a longer", "a shorter"), "jaw": ("a wider", "a narrower"), "waist": ("a wider", "a narrower"),
                        "chest": ("broader", "narrower"), "hairSize": ("fuller", "less")}.get(k, ("a bigger", "a smaller"))[0 if big else 1]
                did.append(f"{word} {name}")
        if not col:
            return True
    elif not col and not any(p[0] in ("hair", "beard") and p[2].search(t) for p in _PARTS) and not re.search(r"\bshort(?:s| beard| coat)\b", t):
        q = next((z for z in _ALL_OF_IT if z[2].search(t)), None)
        if q:
            was = m["size"][q[0]]
            m["size"][q[0]] = _cl(was + q[1] * amount)
            c.update(last="size:" + q[0], dir=q[1])
            hit = True
            if abs(was - m["size"][q[0]]) < .01:
                c["why"] = f"I can't make it any {q[3]}."
            else:
                did.append(q[3])
    if not hit and not col and _AGAIN.search(t) and str(c.get("last") or "").startswith("size:"):
        k = c["last"][5:]
        m["size"][k] = _cl(m["size"][k] + (c.get("dir") or 1) * amount)
        did.append("a bit further")
        return True

    found = []
    for slot, i, rx in _PARTS:
        w = rx.search(t)
        if w and not any(f[0] == slot or w.start() < f[2][1] and f[2][0] < w.end() for f in found):
            found.append((slot, i, w.span()))
    joined = None                           # the part whose color is about to be said with it
    for slot, i, _span in found:
        if off:
            if i in ("none", "plain") and m[slot] == i:
                c["why"] = "There wasn't one on."
            elif i in ("none", "plain"):
                m[slot] = i
                did.append(_called(slot, i))
            elif slot in ("hair", "beard", "back", "wear"):
                if m[slot] == "none":
                    c["why"] = "There wasn't one on."
                else:
                    m[slot] = "none"
                    did.append(f"no {slot if slot in ('beard', 'hair') and i != 'hood' else _label(slot, i)}")
            elif slot == "pattern":
                m["pattern"] = "plain"
                did.append("no pattern")
            else:
                c["why"] = "It always has clothes and a head on, but you can swap them: ask for another."
            hit = True
            continue
        if slot == "eyes" and not HEADS[m["head"]].get("eyes"):
            c["why"], hit = "This head brings its own eyes, but their color is yours.", True
            continue
        c["last"] = slot
        if m[slot] == i:
            hit = True
            if not col:
                c["why"] = f"It has that already: {_called(slot, i)}."
            continue
        if slot == "head":
            m["head"] = i
            _new_head(m, i, bool(col))
        else:
            if slot == "wear" and c.get("worn"):
                did[:] = [x for x in did if not x.endswith(_label("wear", c["worn"]))]
                c["why"] = "It wears one thing at a time, so I took the last one you said."
            m[slot] = i
            if slot == "wear":
                c["worn"] = i
        # A new top asked for by name comes plain, unless a pattern was named with it.
        if slot == "top" and not any(f[0] == "pattern" for f in found):
            m["pattern"] = "plain"
        did.append(_called(slot, i))
        joined, hit = slot, True
    if off and not hit and re.search(r"\b(?:hat|cap|accessory)\b", t):
        c["why"], hit = "There's nothing on its head.", True
        if m["wear"] in (*_HATS, "leafcrown", "phones"):
            c.pop("why")
            did.append(f"no {_label('wear', m['wear'])}")
            m["wear"] = "none"
    elif not off and not hit and re.search(r"\b(?:hat|cap)\b", t):
        m["wear"], hit, c["last"], joined = "beanie", True, "wear", "wear"
        did.append("a beanie")

    human = bool(HEADS[m["head"]].get("skin"))
    if col and not off:
        k = next((k for k, rx in _TARGET if rx.search(t) and not (human and k in ("fur", "mark")) and not (k == "top" and not re.search(r"\btop\b", t) and False)), None)
        if k is None:
            k = _COLOR_OF[found[-1][0]] if found and found[-1][0] in _COLOR_OF else c["last"] if c.get("last") in m["col"] else _COLOR_OF.get(str(c.get("last")), "top") or "top"
            if found and found[-1][0] == "wear":
                k = ""
        if any(f[1] == "dungarees" for f in found) and k in ("low", "top"):
            k = "low"
        if k == "back" and m["back"] == "tail":
            k = "fur"
        if k == "":
            c["why"] = "Hats, glasses and scarves keep their own colors for now."
            return True
        if k == "fur" and human:
            k = "top"
        m["col"][k] = col[0]
        if k == "hair":
            m["col"]["tip"] = col[0]
        c.pop("why", None)
        if joined and _COLOR_OF.get(joined) == k and did or joined == "low" and k == "shoe":
            did[-1] = did[-1][:-4] + col[1] + " hair" if did[-1].endswith(" hair") else re.sub(r"^(a )?", lambda x: (x[1] or "") + col[1] + " ", did[-1], count=1)
        else:
            what = {"top": "a {} " + _label("top", m["top"]), "trim": "a {} second color", "low": "a {} lower half", "fur": "{} " + _color_label(m, "fur").lower()}.get(k)
            if k == "top" and m["top"] == "armour":
                what = "{} armor"
            if k == "back":
                what = "{} " + _label("back", m["back"]) if m["back"] != "none" else None
                if what is None:
                    c["why"] = "There's nothing on its back to color yet."
            did.append((what or "{} " + COLOR_NAMES[k].lower()).format(col[1]))
        c["last"] = k
        return True
    dk = -1 if re.search(r"\bdarker\b", t) else 1 if re.search(r"\b(?:lighter|brighter|paler)\b", t) else 0
    if dk and not hit:
        k = next((k for k, rx in _TARGET if k in m["col"] and rx.search(t) and not (human and k in ("fur", "mark"))), None) or \
            (c["last"] if c.get("last") in m["col"] else _COLOR_OF.get(str(c.get("last"))) or "top")
        m["col"][k] = _shade(m["col"][k], dk * (.05 if amount < .2 else .18 if amount > .4 else .10))
        if k == "hair":
            m["col"]["tip"] = m["col"]["hair"]
        c["last"] = k
        did.append(f"{'darker' if dk < 0 else 'lighter'} {_color_label(m, k).lower()}")
        return True
    return hit


_BUILD = re.compile(r"^ (?:(?:please|can you|could you|i want you to|i'd like you to) )?(?:build|make|create|design|draw) (?:me |us )(?:a|an|another|my) (?:(?:new|own|custom|original|different) )*"
                    r"(?:atlas )?character(?: that's| that is| who is| who's| of)?\b(?P<x>.*)$")
_NAMED = _w(r"(?:my|your|the|this|our) (?:(?:own|new|made|custom) )*character(?:'s)?")
_SAVE = re.compile(r"\b(?:save|keep)\b(?:.*?\b(?:as|called|named)\s+)(.{1,24})$|\b(?:call (?:him|her|them|it|(?:your|my|the) character)|name (?:him|her|them|it|(?:your|my|the) character)"
                   r"|rename (?:him|her|them|it|(?:your|my|the) character)(?: to)?|(?:his|her|their|its|(?:your|my|the) character's) name is)\s+(.{1,24})$", re.I)


_OTHER_WAY = {"broad": "narrower", "wide": "narrower", "muscular": "narrower", "tall": "shorter", "short": "taller", "round": "slimmer", "fat": "slimmer", "slim": "rounder",
              "thin": "rounder", "big": "smaller", "small": "bigger", "long": "shorter", "dark": "lighter", "light": "darker", "bright": "darker"}
_NOT_SO = re.compile(r"\b(?:less|not (?:so|too|as)|(?:is |are |it's |that's )?too) (" + "|".join(_OTHER_WAY) + r")\b")


def plan(text, now: Optional[dict] = None, ctx: Optional[dict] = None) -> dict:
    """What a request comes to, with nothing changed: {"say", "mix"?, "act"?,
    "arg"?, "play"?, "last", "dir", "sure"}. `sure`: every word was understood."""
    ctx = ctx or {}
    raw, t = " ".join(str(text or "").split()), _lower(text)
    built = _BUILD.match(t)
    m = whole(BASE if built else now or mix())
    t = _NOT_SO.sub(lambda x: _OTHER_WAY[x[1]], t)
    if built:
        t = " " + built["x"].strip(" ,:") + " "
    c: dict = {"last": ctx.get("last") or "", "dir": ctx.get("dir") or 1}
    names, did = list(ctx.get("names") or ()), []

    def out(say="", sure=True, **more):
        return {"say": say, "sure": sure, "last": c.get("last", ""), "dir": c.get("dir", 1), "play": c.get("play", ""), "new": bool(built), **more}

    if built and not t.strip():
        return out(act="surprise", arg="all")
    if not t.strip() or re.search(r"\b(?:what can (?:i|you)|help|how does this work|what do i say|options)\b", t):
        return out(_HELP)
    known = _KNOWN.search(t)
    if known and known[0] not in (n.lower() for n in names):
        return out(f"I only make originals, so I won't copy {known[0].title()}. Tell me a color, an outfit or a mood and I'll build you someone new.")
    if re.search(r"\b(?:undo|go back|(?:change|put) (?:it|that) back|previous(?: one)?)\b", t):
        return out(act="back")
    if re.search(r"\bredo\b", t):
        return out(act="again")
    if re.search(r"\b(?:start (?:over|again|fresh)|reset|from scratch)\b", t):
        return out(act="new")
    if re.search(r"\b(?:surprise|random|randomi[sz]e|shuffle)\b", t):
        return out(act="surprise", arg="colors" if re.search(r"\bcolou?rs?\b", t) else "outfit" if re.search(r"\b(?:outfit|clothes)\b", t) else "all")
    q = _SAVE.search(raw)
    if q:
        n = _name((q[1] or q[2]).strip(" .\"'!?"))
        n = " ".join(w[:1].upper() + w[1:] for w in n.split()) if n.islower() else n      # a chat hands on lower case
        return out(act="save" if re.search(r"\b(?:save|keep)\b", raw, re.I) else "name", arg=n)
    if re.fullmatch(r" (?:please )?(?:save|keep)(?: (?:this|it|him|her|them|that|(?:your|my|the) character))?(?: one)?(?: please)? ", t):
        return out(act="save", arg="")
    if re.search(r"\b(?:list|what|which|show me)\b.*\bcharacters\b", t):
        return out(_saved_words())
    q = next((n for n in (*names, *_ready_names()) if re.search(r"\b" + re.escape(_lower(n).strip()) + r"\b", t)), None)
    if q and re.search(r"\b(?:be|open|load|show|switch|back to|bring|use|start (?:from|with)|turn into)\b", t):
        return out(act="open", arg=q)
    if re.search(r"\b(?:what|who)\b.*\b(?:is|are|does|do)\b|\bdescribe\b", t):
        return out(tell(m))
    place = re.search(r"\b(?:in|on|at|to|by|under|near|inside|into|onto) " + _PLACE_WORDS.pattern, t)
    if place and not re.search(r"\b(?:colou?r|pattern|coat of)\b", t):
        k = _PLACES_SAID[place["p"]]
        m["place"] = k
        did.append(f"its home is {_place_words(k)}")
        c["place"] = k
        t = " " + (t[:place.start()] + " " + t[place.end():]).strip() + " "
    missed = []
    for b in (b for b in _BITS.split(t.strip()) if b.strip()):
        if not _one(" " + b + " ", m, c, did) and _left(" " + b + " "):
            missed.append(b.strip())
    if not did and not c.get("why") and not c.get("shown"):
        return out("I don't know that look by name, and I only make originals. Tell me its colors, clothes or head and I'll build it."
                   if built or re.search(r"\b(?:look like|like|as|be|into)\b", t) else f"I didn't catch that one. {_HELP}", sure=False)
    r, was = rules(m), whole(now or mix())
    why = [c.get("why", "")]
    for k in ("hair", "beard", "wear"):
        if k in r["why"] and was[k] != m[k]:     # it can't have that, so it isn't done
            why.append(r["why"][k])
            gone = _called(k, m[k]).removeprefix("a ").split()[-1]
            did, m[k] = [x for x in did if x.split()[-1] != gone], was[k] if was[k] not in ("none",) and k not in rules(was)["why"] and k not in rules({**m, k: was[k]})["why"] else "none"
    if "low" in r["why"] and was["low"] != m["low"]:
        why.append(r["why"]["low"])
    why = [w for w in why if w]
    say = " ".join(x for x in (f"{c['shown']}." if c.get("shown") and not did else "", (("Here you go: " if built else "Done: ") + _and(did) + ".") if did else "",
                               *(w for w in why if not (w.startswith("It has that already") and (did or len(why) > 1))),
                               f"I didn't catch \"{missed[0]}\"." if missed else "") if x)
    say = re.sub(r"\ba (?=[aeio])", "an ", say)
    return out(say, sure=not missed and not _left(t), tried=bool(c.get("why")), **({"mix": m} if did else {}), **({"place": c["place"]} if c.get("place") else {}))


_PLACES_SAID = {"beach": "beach", "snow": "snow", "cabin": "snow", "space": "space", "library": "library", "study": "study", "stage": "stage", "garage": "garage",
                "castle": "hall", "castle hall": "hall", "meadow": "meadow", "forest": "oldtree", "old tree": "oldtree", "woods": "oldtree", "bamboo": "bamboo",
                "waterfall": "waterfall", "jungle": "waterfall", "rooftops": "rooftops", "rooftop": "rooftops", "city": "rooftops", "northern lights": "aurora",
                "aurora": "aurora", "garden": "garden", "cave": "cave", "rain": "rain", "sea wall": "seawall", "quarry": "quarry", "temple": "temple",
                "space station": "station", "clouds": "cloudsea", "puddles": "puddles", "wreck": "wreck", "shipwreck": "wreck", "sea": "nightsea", "ocean": "kelp",
                "archive": "archive", "standing stones": "stones", "cavern": "cavern", "crystal cavern": "cavern"}
_PLACE_WORDS = re.compile(r"(?:(?:the|a|an|your|its|deep|snowy) )*(?P<p>" + "|".join(sorted(_PLACES_SAID, key=len, reverse=True)) + r")\b")
_ALL_KNOWN = [rx for _a, _b, rx in _PARTS] + [rx for _a, rx in _MOVE_WORDS] + [_UP, _DOWN, _BIG, _SMALL, _AMOUNT, _SKIN_HOW, _EARS, _DARKER, _AGAIN, _w("|".join(_COL))] + \
    [q[1] for q in _SIZED] + [q[2] for q in _ALL_OF_IT] + [rx for _a, rx in _TARGET]


def _left(t: str) -> list:
    """The words of `t` that mean nothing here."""
    t = re.sub(r"'s\b", "", t)
    for rx in _ALL_KNOWN:
        t = rx.sub(" ", t)
    return [w for w in re.sub(r"[^a-z' ]", " ", t).split() if w not in _FILL]


def _saved_words() -> str:
    names = [r["name"] for r in _load()["saved"]]
    if not names:
        return "None are saved yet. Say \"save your character as Juno\", or start from one of the ten: " + _and(list(_ready_names())) + "."
    return f"You've saved {_and(names)}. Say \"switch to my character {names[0]}\"."


def tell(m: dict) -> str:
    """What a character is, in a sentence or two."""
    r, h = rules(m), HEADS[m["head"]]
    s = f"{m['name'] or 'This one'} is a {h['n'].lower()}"
    if r["hair"] != "none":
        s += " with a hood up" if r["hair"] == "hood" else " with " + _called("hair", r["hair"])
    if r["beard"] != "none":
        s += (" and " if r["hair"] != "none" else " with ") + _called("beard", r["beard"])
    if m["back"] == "tail":
        s += " with a tail" if r["hair"] == "none" else " and a tail"
    wear = [_called("top", m["top"])] + ([_called("low", m["low"])] if TOPS[m["top"]][1] and m["top"] != "dungarees" else []) + \
        ([_called("back", m["back"])] if m["back"] not in ("none", "tail") else []) + ([_called("wear", r["wear"])] if r["wear"] != "none" else [])
    moves = _and(["\"" + _low(MOVES[k]) + "\"" for k in m["moves"]])
    return re.sub(r"\ba (?=[aeio])", "an ", f"{s}, wearing {_and(wear)}. The moves are {moves}.")


def about(what: str) -> str:
    """jarvis_face_extras.about, for this one: what it offers, short enough to be said aloud."""
    m = mix()
    if what == "skin":
        return ("Its skin tone has ten steps, each warm, neutral or cool: say \"darker skin\" or \"warmer skin\"." if HEADS[m["head"]].get("skin") else
                "This head has no skin tone, but its color is yours: say \"make your fur gray\"." if HEADS[m["head"]]["d"] == "beast" else
                "This head has no skin tone, but its color is yours: say \"make your helmet blue\".")
    if what == "orb":
        on = _extras().options()["orb"]
        return f"It can hold a glowing orb. It is {'on' if on else 'off'} now. Say \"{'lose the orb' if on else 'hold the orb'}\"."
    if what == "item":
        no = cannot_wear(m)
        return "It can wear " + _and([_called("wear", w) for w in WEARS if w != "none" and w not in no]) + "." + (" " + next(iter(no.values())) if no else "")
    if what == "place":
        return f"Its home is {_place_words(m['place'])}, and it can visit anywhere else: say \"go to the beach\"."
    if what == "moves":
        return f"It does {_and([_low(MOVES[k]) for k in m['moves']])} by itself, and knows all of these: {_and([_low(v) for v in MOVES.values()])}. Ask for any of them."
    return tell(m) + " You can change its head, hair, outfit, pattern, colors, sizes, what it wears, how it stands and its moves. " + _HELP


def _shown() -> bool:
    return _extras().shown_face() == FACE


def _talking(said: str) -> bool:
    """Atlas's last words were about a change made here."""
    return bool(_TALK["said"]) and _TALK["said"] in " ".join(str(said or "").split()) and clock() - _TALK["at"] < TALK_KEEP_S


def _ctx() -> dict:
    return {"last": _TALK["last"], "dir": _TALK["dir"], "names": [r["name"] for r in _load()["saved"]]} if clock() - _TALK["at"] < TALK_KEEP_S else \
        {"names": [r["name"] for r in _load()["saved"]]}


_ADDRESSED = _w("your|yourself|you")
_VERB = re.compile(r"^ (?:(?:please|can you|could you|now|ok|okay|hey|atlas|also|and) )*(?:make|give|put|add|change|wear|take|remove|lose|get rid|no|teach|turn|stand|try|let's|have|grow|shave|swap"
                   r"|set|use|dress|cross|fold|color|colour)\b")
_BE_IT = re.compile(r"(?:be|become|turn into|change into|switch to|go back to(?: being)?|use|show me|show|wear) (?:my|your|the one i|the character i) (?:(?:own|custom|made) )*(?:character|made|built)"
                    r"(?: (?:i made|i built|face|again|now))*")


def hear(sentence: str, said: str = "") -> Optional[dict]:
    """A chat's sentence as jarvis_face_extras.hear answers one: {"face": "made"},
    {"made_say": the sentence}, {"made_play": a move}, or None: not about this."""
    t = _lower(sentence)
    s = re.sub(r"^(?:(?:please|can you|could you|hey|atlas|ok|okay|now),? )+", "", t.strip())
    s = re.sub(r",? (?:please|thanks|thank you|now)$", "", s)
    if not s or len(s) > 160:
        return None
    if _BE_IT.fullmatch(s):
        return {"face": FACE}
    shown, named, built = _shown(), bool(_NAMED.search(t)), _BUILD.match(t)
    names = [r["name"].lower() for r in _load()["saved"]]
    q = re.fullmatch(r"(?:be|become|turn into|open|load|show me|switch to|bring back|go back to|use)(?: (?P<c>my|the|your) (?:saved )?character)? (?P<n>.{1,24})", s)
    if q and q["n"] in names and (q["c"] or shown or s.startswith(("be ", "become ", "turn into "))):
        return {"made_open": q["n"]}
    if q and q["c"] and q["n"] in (n.lower() for n in _ready_names()):
        return {"made_open": q["n"]}
    if re.fullmatch(r"(?:list|what are|which are|show me|what) (?:(?:my|your|the|saved|own) )*characters(?: (?:have i|did i|are|i) (?:saved?|made|made up))", s) or \
            re.fullmatch(r"(?:list|what are|show me) (?:my )(?:own |saved )*characters", s):
        return {"made_say": s}
    if re.search(r"\bsurprise me with a (?:new|different|random) character\b|\brandom character\b", t):
        return {"made_say": s}
    talking = _talking(said)
    if shown and re.fullmatch(r"(?:what|who) (?:are you wearing|do you look like|are you (?:right )?now)", s):
        return {"made_say": "describe yourself"}
    if not (named or built or talking or shown):
        return None
    if talking and re.match(r"(?:undo|never ?mind)\b", s):
        return None                         # the general undo has this very change on its list
    p = plan(sentence, ctx=_ctx())
    if not p["sure"]:
        return None
    if p.get("act") == "back" and not (talking or named):
        return None
    acts = bool(p.get("act") or p.get("mix"))
    if p["play"] and not p.get("mix"):
        # ("Think it over" is said to Atlas, not to its hands.)
        return {"made_play": p["play"]} if shown and len(s.split()) <= 8 and (p["play"] != "think" or re.match(r"do|show", s)) else None
    if built or talking and (acts or p.get("tried") or len(s.split()) <= 8 and not re.match(r"(?:what|who|how|why|when|where|is|are|do|does|help)\b", s)):
        return {"made_say": sentence}
    if named and (acts or _VERB.match(t) or re.match(r"(?:what|who|describe)\b", s)) or shown and (p.get("mix") or p.get("tried")) and _VERB.match(t) and _ADDRESSED.search(t):
        return {"made_say": sentence}
    return None


def from_setting(name: str, value: str) -> Optional[dict]:
    """The model's way in: "character" and what was asked for, or "character
    hair" and "long". Only when it comes to something."""
    if "character" not in name.split() and not (_shown() and name in ("hair", "beard", "head", "shoes", "boots", "cape", "eyes", "fur", "stance", "pose", "pattern")):
        return None
    part = " ".join(w for w in name.split() if w not in ("character", "your", "my", "the", "made", "own", "custom", "builder", "s"))
    for words in ((f"{value} {part}", f"{part} {value}") if part else (value,)):
        p = plan(words, ctx=_ctx())
        if p.get("act") or p.get("mix") or p.get("tried") or p["play"] or "originals" in p["say"]:
            return {"made_say": words}
    return None


def ask(text: str) -> tuple:
    """Do what a request says, now."""
    p = plan(text, ctx=_ctx())
    act, arg = p.get("act"), p.get("arg")
    if act in ("back", "again"):
        code, out = step_back(act == "again")
    elif act == "new":
        code, out = handle("made", "new")
    elif act == "surprise":
        code, out = surprise(arg)
    elif act == "save":
        code, out = save(arg)
        if code == 400 and not arg:
            code, out = _ok("What should I call it? Say \"save it as\" and a name.", False)
    elif act == "name":
        m = mix()
        m["name"] = arg
        code, out = _ok(f"{arg} it is. Say \"save it\" to keep {arg}.", _put(m))
    elif act == "open":
        code, out = open_saved(arg)
    elif p.get("mix"):
        code, out = _ok(p["say"], _put(p["mix"]))
        if p.get("place") and _extras().options()["place"] != "home":
            out["said"] += " Say \"go home\" to see it there."
    else:
        code, out = _ok(p["say"] or "Watch this.", False)
    if code == 200:
        if (act in ("open", "surprise") and arg != "colors" or p["new"]) and out["changed"] and not _shown():
            out["said"] += " " + _wear_it()
        with _LOCK:
            _TALK.update(said=" ".join(out["said"].split()), at=clock(), last=p["last"], dir=p["dir"])
        if p["play"]:
            out["play"] = p["play"]
    elif not p.get("act"):
        pass
    return code, out


def _wear_it() -> str:
    """Put the made character on show, as "use the made face" would."""
    try:
        import jarvis_settings_registry as R
        if R.set_face(FACE).ok:
            return "I'm wearing it now."
    except Exception:
        pass
    return "Pick \"Your character\" as the face to see it."


def state() -> str:
    """What "undo" puts back after a change made here: the mix, and the face on show."""
    return json.dumps({"mix": mix(), "face": _extras().shown_face()}, sort_keys=True)


def put_back(value) -> tuple:
    try:
        old = json.loads(value)
        new, face = whole(old["mix"]), str(old.get("face") or "")
    except Exception:
        return _no("That is not a character.")
    changed = _put(new)
    if face and face != _extras().shown_face():
        try:
            import jarvis_settings_registry as R
            changed = bool(R.set_face(face).ok) or changed
        except Exception:
            pass
    return _ok("Your character is back to how it was.", changed)


def move_number(name: str) -> int:
    """Which of its tricks a move is: its own three come first, then all of them."""
    return 3 + list(MOVES).index(name)


# ------------------------------------------------------- the new-feature row --

CHECK_INS = ({
    "id": "face-made", "family": "character", "since": "2026-12-24",
    "ask": "Enjoying the character you built?",
    "keys": ("made_mix",), "words": ("my character", "your character", "the character builder"),
    "keep": "Keep it", "off": "use the steward face",
    "tweaks": (("New outfit", "outfit|clothes|different", "surprise me with a new outfit for your character"),
               ("New colors", "colors|color", "surprise me with new colors for your character")),
},)
