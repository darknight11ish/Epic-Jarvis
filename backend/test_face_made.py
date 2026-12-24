"""jarvis_face_made.py: the owner's own character - its parts, its drawing's
numbers, what is kept, and changing it by asking.

Run: python3 backend/test_face_made.py
"""
from __future__ import annotations

import itertools
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _where  # noqa: E402,F401

import jarvis_animal as AN  # noqa: E402
import jarvis_face_extras as FE  # noqa: E402
import jarvis_face_made as M  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402

FAILS: list = []
ROOT = Path(__file__).resolve().parent.parent
MADE = ROOT / "jarvis-desktop" / "critters" / "made"


def check(name, ok, got=None):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"   got: {got!r}"))
    if not ok:
        FAILS.append(name)


TMP = tempfile.TemporaryDirectory()
SHOWN = ["made"]
NOW = [1_800_000_000.0]
RINGS: list = []


def fresh(shown="made", **mix):
    AN._config_dir = lambda: Path(TMP.name)
    for f in ("face_extras.json", "animal.json", "face_made.json"):
        (Path(TMP.name) / f).unlink(missing_ok=True)
    SHOWN[0] = shown
    FE.shown_face = lambda: SHOWN[0]
    FE.ring = lambda: RINGS.append(1)
    FE.clock = M.clock = lambda: NOW[0]
    FE._NOW.update(work="", work_at=0.0, trick=0, trick_at=0.0, move=-1, shown=None, asked=None, no=None)
    M._TALK.update(said="", at=0.0, last="", dir=1)
    R.set_face = lambda f, **_k: (SHOWN.__setitem__(0, f), R.Outcome(True, "ok"))[1]
    Q._face_named = lambda f: f
    if mix:
        M._put(M.whole(mix))


def flat(m):
    return {k: v for a, b in m.items() for k, v in ({f"{a}.{c}": d for c, d in b.items()} if isinstance(b, dict) else {a: b}).items()}


def diff(a, b):
    a, b = flat(a), flat(b)
    return {k: b[k] for k in a if a[k] != b[k]}


# ---- every part ----
fresh()
KINDS = {"head": [h["d"] for h in M.HEADS.values()], "hair": [h[1] for h in M.HAIR.values()], "top": list(M.TOPS), "back": [*M.BACKS, "tuft"]}
check("every part has a measured size", all(f"{k} {n}" in M.COST for k, ns in KINDS.items() for n in ns))
check("ten to start from, every one whole and a sound mix", len(M.READY) == 10 and all(diff(M.whole(p), M.whole(M.whole(p))) == {} and
      all(M.whole(p)[k] == v for k, v in p.items() if k not in ("size", "col")) for p in M.READY))
check("none of the ten breaks one of its own rules", all(not {"hair", "beard", "wear"} & set(M.rules(M.whole(p))["why"]) for p in M.READY),
      [p["name"] for p in M.READY if {"hair", "beard", "wear"} & set(M.rules(M.whole(p))["why"])])
worst, smallest = 0, 99
for head, hair, beard, top, low, back in itertools.product(M.HEADS, M.HAIR, ("none", "thick"), M.TOPS, M.LOWS, M.BACKS):
    q = M.parts({**M.BASE, "head": head, "hair": hair, "beard": beard, "top": top, "low": low, "back": back})
    n = M.steps_for(q)
    worst, smallest = max(worst, M.size_of(q, n)), min(smallest, n)
check("every mix there is fits what Android draws, with enough steps to look right", worst <= 60000 and smallest >= 26, (worst, smallest))
bad = M.whole({"head": "dragon", "hair": 7, "size": {"tall": 9, "head": float("nan"), "jaw": True}, "col": {"top": "red", "low": "#ABCDEF"}, "moves": ["wave", "wave", "fly"],
               "skin": "11n", "place": "../x", "name": "<b>Bo\nb</b>" + "x" * 40, "wear": None})
check("a damaged mix comes out whole", bad["head"] == "person" and bad["size"]["tall"] == 1 and bad["size"]["head"] == .35 and bad["size"]["jaw"] == .5 and bad["col"]["low"] == "#abcdef"
      and len(set(bad["moves"])) == 3 and bad["skin"] == "5n" and bad["place"] == "study" and len(bad["name"]) <= 24 and "<" not in bad["name"], bad)
check("and so does no mix at all", all(M.whole(x) == M.whole({}) for x in (None, [], "x", 3)))
if (MADE / "cost.json").is_file():
    check("the sizes are the measured ones (tools/made_cost.py)", {k: tuple(v) for k, v in json.loads((MADE / "cost.json").read_text()).items()} == M.COST)

# ---- what the apps are given ----
d = M.drawing(M.whole(M.READY[1]))
check("numbers for the drawing, and no drawing code", all(isinstance(x, (int, float)) for v in d["u"].values() for x in v) and "{" not in json.dumps(d["parts"])[1:-1])
v = FE.view()
rows = {o["id"]: o for o in v["options"]}
made = [o for o in v["options"] if o["id"].startswith("made_")]
check("every part, color, size and move is a row in the one table", len(made) >= 20 and {o["section"] for o in made} <= {s[0] for s in M.SECTIONS})
check("and every row belongs to this face alone", all(o["faces"] == ["made"] for o in made))
check("the wardrobe's own row steps aside for the character's", "item" not in rows and rows["made_wear"]["value"] == "none")
SHOWN[0] = "cat"
check("and is back for any other face", "item" in {o["id"] for o in FE.view()["options"]})
SHOWN[0] = "made"
check("no words of it say Jarvis, and none has a dash or an emoji", not re.search(r"jarvis|[\u2013\u2014\U0001f300-\U0001faff]", json.dumps([made, v["maker"]], ensure_ascii=False), re.I))
for o in made:
    vals = [c["id"] for c in o["choices"] if "off" not in c] if o["kind"] != "slider" else [0, .5, 1.0]
    for x in vals[:3] + vals[-1:]:
        fresh()
        code, out = FE.handle_post({o["id"]: x})
        got = next((r["value"] for r in out["view"]["options"] if r["id"] == o["id"]), None) if code == 200 else None
        check(f"by tapping: {o['id']} = {x}", code == 200 and got == x, (code, out.get("error"), got))
print(f"      ({len(made)} rows)")
fresh()
for body in ({"made_top": "toga"}, {"made_size_tall": 2}, {"made_size_tall": True}, {"made_color_top": "red"}, {"made_color_x": "#112233"}, {"made_move4": "wave"},
             {"made": "explode"}, {"made_set": 99}, {"made_open": "nobody"}, {"made_delete": "nobody"}, {"made_mix": "{"}, {"made_mix": "[]"}, {"made_play": "fly"}, {"made_": 1}):
    check(f"refused, and nothing changed: {body}", FE.handle_post(body)[0] == 400 and M.mix() == M.whole(M.READY[0]))

# ---- keeping them ----
fresh()
RINGS.clear()
FE.handle_post({"made_top": "suit"})
check("a change rings both apps", len(RINGS) == 1)
check("one of the ten that was changed is not that one any more", M.mix()["name"] == "")
FE.handle_post({"made": "back"})
check("a step back", M.mix() == M.whole(M.READY[0]))
FE.handle_post({"made": "again"})
check("and forward again", M.mix()["top"] == "suit")
FE.handle_post({"made_save": "Juno"})
FE.handle_post({"made_color_top": "#112233"})
check("a saved one that is changed keeps its name", M.mix()["name"] == "Juno")
FE.handle_post({"made_save": ""})
check("and saving again updates it", [(r["name"], r["mix"]["col"]["top"]) for r in M._load()["saved"]] == [("Juno", "#112233")])
FE.handle_post({"made_ready": "Pip"})
check("starting from another leaves the saved one alone", M.mix()["name"] == "Pip" and M._load()["saved"][0]["mix"]["col"]["top"] == "#112233")
key = M._load()["saved"][0]["id"]
FE.handle_post({"made_open": key})
check("open a saved one", M.mix()["name"] == "Juno")
for i in range(M.SAVED_MAX + 3):
    code, out = FE.handle_post({"made_save": f"Number {i}"})
check("as many as fit, then it says so", code == 400 and "Delete one first" in out["error"] and len(M._load()["saved"]) == M.SAVED_MAX)
FE.handle_post({"made_delete": key})
check("a deleted one is gone, and the one on show stays", len(M._load()["saved"]) == M.SAVED_MAX - 1 and M.mix()["top"] == "suit")
for i in range(40):
    M._put({**M.mix(), "size": {**M.mix()["size"], "tall": i / 40}})
check("the steps back are capped", len(M._load()["past"]) == M.PAST_MAX)
M.path().write_text("{broken", encoding="utf-8")
check("a broken file is a fresh start, not an error", FE.handle_get()[0] == 200 and M.mix()["name"] == "Juniper")

fresh()
seen = set()
import random  # noqa: E402
M.dice = random.Random(5).random
for _ in range(300):
    m = M._surprise(M.whole({}), "all")
    seen.add(json.dumps(M.parts(m), sort_keys=True))
    if set(M.rules(m)["why"]) & {"hair", "beard", "wear"} or M.whole(m) != m:
        check("a surprise is always one that can be made", False, m)
        break
check("surprises differ", len(seen) > 150, len(seen))
one = M.whole(M.READY[4])
check("new colors change only colors, a new outfit no body",
      all(k.startswith("col.") for k in diff(one, M._surprise(one, "colors"))) and not {k for k in diff(one, M._surprise(one, "outfit"))} - {"top", "low", "pattern", "back", "wear"})

# ---- asked in words: (said, what changes, about whom, what was meant by "it") ----
P: dict = {}
ASKED = (
    ("give him a red cape", {"back": "cape", "col.back": "#b8322e"}), ("make it a fox in a green coat", {"head": "fox", "top": "coat", "col.top": "#3b7d4a"}),
    ("a knight with a dark blue cape and gold boots", {"head": "knight", "back": "cape", "low": "boots", "col.shoe": "#c9a24a"}),
    ("longer hair", {"hair": "bob"}), ("long red hair", {"hair": "long", "col.hair": "#b8322e"}), ("shorter hair", {"hair": "bob"}, {"hair": "long"}),
    ("more hair", {"size.hairSize": .74}), ("taller", {"size.tall": .74}), ("a bit shorter", {"size.tall": .38}), ("make the head much bigger", {"size.head": .77}),
    ("broader shoulders", {"size.chest": .74}), ("make him less broad", {"size.chest": .26}), ("smaller nose", {"size.nose": .11}), ("pointy ears", {"size.ears": 1.0}),
    ("take off the cape", {"back": "none"}, {"back": "cape"}), ("no hat", {"wear": "none"}, {"wear": "beanie"}), ("remove the beard", {"beard": "none"}, {"beard": "thick"}),
    ("bald", {"hair": "none"}), ("darker skin", {"skin": "7n"}), ("make the skin a bit lighter", {"skin": "4n"}), ("a bit darker", {"skin": "6n"}, P, {"last": "skin"}),
    ("arms crossed", {"stance": "crossed"}), ("hands on hips", {"stance": "proud"}), ("stand with your hands behind your back", {"stance": "formal"}),
    ("put them on the beach", {"place": "beach"}), ("take him to space", {"place": "space"}), ("striped shirt", {"pattern": "stripes"}),
    ("put a star on the front", {"pattern": "star"}), ("make the stripes white", {"col.trim": "#efece6"}, {"pattern": "stripes"}),
    ("a robot wearing headphones and a yellow hoodie", {"head": "robot", "wear": "phones", "top": "hoodie", "col.top": "#e3c22f"}),
    ("make the coat red", {"col.top": "#b8322e"}, {"top": "coat"}), ("make it blue", {"col.back": "#2f62a8"}, {"back": "cape"}, {"last": "back"}),
    ("green eyes", {"col.eye": "#3b7d4a"}), ("big cartoon eyes", {"eyes": "cartoon"}), ("blue tips on the hair", {"col.tip": "#2f62a8"}),
    ("glasses and a thick grey beard", {"wear": "glasses", "beard": "thick", "col.hair": "#7d838a"}), ("shorts please", {"low": "shorts"}),
    ("slimmer and taller with a long black coat", {"size.waist": .16, "size.tall": .74, "top": "coat", "col.top": "#1f1f23"}),
    ("more", {"size.tall": .74}, P, {"last": "size:tall", "dir": 1}), ("purple robe with stars", {"top": "robe", "col.top": "#6a4594", "pattern": "star"}),
    ("white sneakers", {"col.shoe": "#efece6"}), ("smaller head", {"size.head": .11}), ("orange fur", {"col.fur": "#dd7a2c"}, {"head": "cat"}),
    ("teach her to dance", {"moves": ["dance", "wave", "stretch"]}), ("bow tie", {"wear": "bowtie"}))
for said, want, *more in ASKED:
    m = M.whole(more[0] if more else {})
    p = M.plan(said, m, more[1] if len(more) > 1 else {})
    got = diff(m, p.get("mix") or m)
    check(f"asked: {said}", p["sure"] and all(got.get(k) == x or isinstance(x, float) and abs(got.get(k, 9) - x) < .001 for k, x in want.items()), (got, p["say"]))
for said, words, mix in (("make him look like Batman", "originals", P), ("turn it into Mario", "originals", P), ("blue skin", "natural skin tones", P),
                         ("give the robot curly hair", "A hood does", {"head": "robot"}), ("a red beard", "Beards go on", {"head": "fox"}),
                         ("put on headphones", "helmet is in the way", {"head": "knight"}), ("skin a bit darker", "no skin tone", {"head": "cat"}),
                         ("no beard", "wasn't one", P), ("what is it wearing", "wearing a sweater and pants", P)):
    p = M.plan(said, M.whole(mix), {})
    check(f"nothing changes, and it says why: {said}", "mix" not in p and words in p["say"], p)
check("one thing at a time to wear, and it says so", (lambda p: p["mix"]["wear"] == "bowtie" and "one thing at a time" in p["say"] and "glasses" not in p["say"])(
    M.plan("glasses and a bow tie", M.whole({}), {})))


# ---- through the real chat ----
LIVE = [False]


def door(sentence, said=""):
    """Said to Atlas the way the apps send it: typed chat, or Atlas Live's marks."""
    msg = {"role": "user", "content": sentence, "provenance": "voice" if LIVE[0] else "typed", **({"live": True} if LIVE[0] else {})}
    r = Q.answer_turn({"messages": [*([{"role": "assistant", "content": said}] if said else []), msg], "model": "m", "stream": False})
    return r.reply if r is not None and r.intent == "face_extra" else None


for LIVE[0] in (False, True):
    print("      (Atlas Live)" if LIVE[0] else "      (typed)")
    for shown in ("made", "cat"):
        for said, want in (("give your character longer hair", ("hair", "bob")), ("make your character a robot in a yellow hoodie", ("head", "robot")),
                           ("make my character's boots red", ("low", "boots")), ("put your character in a suit", ("top", "suit")), ("make your character taller", ("size", None))):
            fresh(shown, hair="short", low="trousers")
            was, r = M.mix(), door(said)
            check(f"in chat, with {shown} on show: {said}", r and M.mix() != was and (want[1] is None or M.mix()[want[0]] == want[1]), r)
    fresh("cat")
    r = door("make me a character: a fox in a green coat with glasses")
    check("built whole from one sentence, and put on", M.mix()["head"] == "fox" and M.mix()["wear"] == "glasses" and SHOWN[0] == "made" and "I'm wearing it now." in r, r)
    r = door("make the coat blue", r)
    check("the next sentence is still about it", M.mix()["col"]["top"] == M._COL["blue"], r)
    r = door("a bit darker", r)
    check("and the one after that", r and "arker" in r and M.mix()["col"]["top"] != M._COL["blue"], r)
    r = door("save it as juno", r)
    check("saved by name, as a name is written", [x["name"] for x in M._load()["saved"]] == ["Juno"] and "Saved as Juno." in r, r)
    door("surprise me with a new character")
    r = door("switch to my character juno")
    check("and opened by name", M.mix()["name"] == "Juno" and M.mix()["head"] == "fox", r)
    check("be my character: the face itself", (lambda i: i and (i.name, i.f))(Q.match("switch to my character")) == ("settings_choice", {"key": "face", "value": "made"}))
    check("what have I saved", "Juno" in (door("list my characters") or ""))
    for said in ("make your hair longer", "give yourself green eyes", "put on a beanie", "give yourself a red cape", "cross your arms", "make your boots red", "add dots to your outfit"):
        fresh(hair="short")
        was, r = M.mix(), door(said)
        check(f"with it on show: {said}", r and M.mix() != was, r)
    fresh(wear="beanie")
    r = door("take off the hat")
    check("take off the hat: its own hat", M.mix()["wear"] == "none" and FE.options()["item"] == "none", r)
    fresh()
    r = door("take a bow")
    check("any of its moves by name", "bow" in r and FE.public()["trick"]["move"] == M.move_number("bow"), r)
    AN_values = AN.values
    AN.values = lambda: {"still": True}
    r = door("do a spin")
    check("and none while it is kept still", "kept still" in r.lower() or "still" in r, r)
    AN.values = AN_values
fresh()
for said in ("make the header red", "write a story about my character's cape", "make me a character for my novel", "put on some music", "what color is a fox", "order red boots",
             "make it darker", "make it blue", "make your answers longer", "give your opinion on black suits", "add a red coat to my shopping list", "change your name to juno",
             "think it over", "save it", "go back", "more", "stretch the timer by ten minutes", "look around for a plumber", "remove your last message", "help", "undo",
             "make your text bigger", "make your voice deeper", "open the garage", "take a note", "jump to the next song"):
    check(f"not ours: {said}", M.hear(said) is None, M.hear(said))
SHOWN[0] = "cat"
for said in ("make your hair longer", "wave", "cross your arms", "what are you wearing"):
    check(f"not ours while another face is on show: {said}", M.hear(said) is None, M.hear(said))
NOW[0] += 1000
check("nor is \"make it blue\" long after", M.hear("make it blue", M._TALK["said"]) is None)

# ---- undo, and the AI model's way in ----
fresh("cat")
was = M.state()
M.ask("make me a character: a bear in a red dress")
check("undo has the whole of it, the face too", FE.snapshot()["made_mix"] != was and FE.handle_post({"made_mix": was})[0] == 200 and M.state() == was, (M.state(), was))
for name, value, want in (("character", "a fox in a green coat", ("head", "fox")), ("character hair", "long", ("hair", "long")), ("my character", "taller", ("size", None)),
                          ("character outfit", "a red robe", ("top", "robe")), ("your character's hair", "curly", ("hair", "curls"))):
    fresh("cat")
    was, body = M.mix(), FE.from_setting(name, value)
    if body:
        FE.act(body)
    check(f"the model: {name} = {value}", body and M.mix() != was and (want[1] is None or M.mix()[want[0]] == want[1]), body)
check("and nothing else is taken for it", FE.from_setting("theme", "dark") is None and FE.from_setting("hair", "long") is None)
fresh()
FE.set_option("item", "atlas")
FE._NOW.update(work="web", work_at=NOW[0])
check("let Atlas choose still dresses it", FE.public()["made"]["wear"] == "glasses")
fresh(head="knight")
FE.set_option("item", "atlas")
FE._NOW.update(work="web", work_at=NOW[0])
check("but never with what its helmet has no room for", FE.public()["made"]["wear"] == "none")
for what in ("item", "place", "moves", "skin", "orb", "all"):
    check(f"it can say what it has: {what}", 10 < len(FE.about(what, "")) < 700, FE.about(what, ""))

# ---- the new-feature question ----
for row in M.CHECK_INS:
    check("the check-in asks in at most fourteen words", len(row["ask"].split()) <= 14)
    for said in (row["off"], *(t[2] for t in row["tweaks"])):
        fresh()
        check(f"and its answer works: {said}", Q.match(said) is not None, said)

print(f"\n{len(FAILS)} failed: {FAILS}" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
