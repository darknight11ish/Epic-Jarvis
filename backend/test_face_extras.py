"""jarvis_face_extras.py: what the face wears, where it is and where it goes.

Run: python3 backend/test_face_extras.py
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _where  # noqa: E402,F401

import jarvis_animal as AN  # noqa: E402
import jarvis_face_extras as FE  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILS: list = []
ROOT = Path(__file__).resolve().parent.parent


def check(name, ok, got=None):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"   got: {got!r}"))
    if not ok:
        FAILS.append(name)


TMP = tempfile.TemporaryDirectory()
RINGS: list = []
NOW = [dt.datetime(2026, 12, 22, 12, 0).timestamp()]


def fresh(when=dt.datetime(2026, 12, 22, 12, 0), weather=""):
    AN._config_dir = lambda: Path(TMP.name)
    for f in ("face_extras.json", "animal.json"):
        (Path(TMP.name) / f).unlink(missing_ok=True)
    NOW[0] = when.timestamp()
    FE.clock = lambda: NOW[0]
    FE.ring = lambda: RINGS.append(1)
    FE._weather = lambda: weather
    FE._focus_on = lambda: False
    FE._NOW.update(work="", work_at=0.0, trick=0, trick_at=0.0, move=-1, shown=None, asked=None, no=None)
    FE._WATCH["last"] = None
    RINGS.clear()


def go(sentence):
    """Said the way the owner says it, through the real chat grammar."""
    i = Q.match(sentence)
    if i is None or i.name != "face_extra":
        return None
    return Q.run(i, None, NOW[0])


# ---- the table ----
fresh()
check("ids are unique", len({o.id for o in FE.OPTIONS}) == len(FE.OPTIONS))
check("every default is a value its option takes", all(FE.valid(o, o.default) for o in FE.OPTIONS))
check("every option is in a section that exists", {o.section for o in FE.OPTIONS} <= {s[0] for s in FE.SECTIONS})
names = [n for o in FE.OPTIONS if o.kind == "switch" for n in o.names]
check("no two switches answer to one name", len(names) == len(set(names)), [n for n in names if names.count(n) > 1])
check("every switch has words for on and for off", all(len(o.said) == 2 for o in FE.OPTIONS if o.kind == "switch"))
check("the owner's defaults: holidays on, nothing worn, one helper, leaves when it helps, not hanging out",
      (FE.DEFAULTS["holidays"], FE.DEFAULTS["item"], FE.DEFAULTS["place"], FE.DEFAULTS["helpers"], FE.DEFAULTS["roam"],
       FE.DEFAULTS["hang"]) == (True, "none", "none", "1", "helps", False))
text = json.dumps(FE.view())
check("no screen words say Jarvis", "jarvis" not in text.lower())

# ---- every option, in Settings and by asking ----
for o in FE.OPTIONS:
    fresh()
    if o.kind == "switch":
        for want in (not o.default, o.default):
            r = go(f"turn {'on' if want else 'off'} {o.names[0]}")
            check(f"by asking: {o.names[0]} {'on' if want else 'off'}", FE.options()[o.id] is want, r and r.reply)
        code, out = FE.handle_post({o.id: not o.default})
        check(f"in Settings: {o.id}", code == 200 and FE.options()[o.id] is (not o.default), out)
    elif o.kind == "choice":
        for cid, label, _ in o.choices:
            fresh()
            go(f"set {o.label.lower()} to {label.lower()}")
            check(f"by asking: {o.label} to {label}", FE.options()[o.id] == cid, FE.options()[o.id])
            check(f"in Settings: {o.id} = {cid}", FE.handle_post({o.id: cid})[0] == 200 and FE.options()[o.id] == cid)
go("celebrate my birthday on May 4")
check("by asking: the birthday", FE.options()["birthday"] == "05-04")

# ---- the owner's own sentences ----
SAID = {
    "hang out on my screen": ("hang", True), "put on a beanie": ("item", "beanie"), "wear your crown": ("item", "own"),
    "put the party hat on the monkey": ("item", "party"), "give the penguin a scarf": ("item", "scarf"),
    "take off the hat": ("item", "none"), "take the scarf off": ("item", "none"),
    "change the background to the beach": ("place", "beach"), "put the cat in the library": ("place", "library"),
    "change the background on the face model of the monkey to space": ("place", "space"),
    "remove the background": ("place", "none"), "stay in your corner": ("hang_where", "corner"),
    "stay in the top left corner": ("hang_corner", "tl"), "roam freely": ("roam", "often"), "stay put": ("roam", "never"),
    "move more gently": ("movement", "gentle"), "make the axolotl move less": ("movement", "gentle"),
    "don't move so much": ("movement", "gentle"), "set your movement to gentle": ("movement", "gentle"),
    "show two helpers": ("helpers", "2"), "no helpers": ("helpers", "0"), "make the helpers foxes": ("helper_kind", "fox"),
    "hide the mini agents": ("agents", "off"), "I don't want to see the mini agents": ("agents", "off"),
    "stop showing the mini agents on my screen": ("agents", "off"), "calm down the mini agents": ("agents", "gentle"),
    "make the mini agents calmer": ("agents", "gentle"), "make the mini agents move more": ("agents", "full"),
    "no more christmas decorations": ("hol_christmas", False), "turn off the halloween theme": ("hol_halloween", False),
    "turn off holiday themes": ("holidays", False), "you choose the background": ("place", "atlas"),
    "pick what to wear": ("item", "atlas"), "remove the pet round the send button": ("send_pet", False),
}
for s, (k, want) in SAID.items():
    fresh()
    if want == "none":
        FE.set_option(k, "scarf" if k == "item" else "beach")
    r = go(s)
    check(f'"{s}"', FE.options()[k] == want, (r and r.reply, FE.options()[k]))
fresh()
go("change the background on the monkey")
check("a new background nobody named: another place", FE.options()["place"] == "home")
go("let atlas choose the look")
check("the whole look", (FE.options()["place"], FE.options()["item"]) == ("atlas", "atlas"))
go("go away for an hour")
check("away for an hour", FE.public()["away_until"] == NOW[0] + 3600, FE.public()["away_until"])
NOW[0] += 3601
check("... and back by itself", FE.public()["away_until"] == 0.0)
go("go away for half an hour")
check("half an hour", FE.public()["away_until"] == NOW[0] + 1800)
go("come back")
check("come back", FE.public()["away_until"] == 0.0)
go("do a trick")
check("a trick, once", FE.public()["trick"]["n"] == 1)
go("turn off all the extras")
v = FE.options()
check("all the extras off", all(v[k] == x for k, x in FE.EXTRAS_OFF.items()))
go("reset the face options")
check("back to how it came", FE.options() == FE.DEFAULTS)
for s in ("put on some music", "change the background of my slides", "go to the beach", "take off work on friday",
          "remind me to put on a scarf", "stop the timer", "turn off the lights", "put milk on the list", "no",
          "set a timer for the party", "take the train to work", "show me the news", "hide the taskbar",
          "what is the weather at the beach", "show easter", "no christmas", "put the meeting in the calendar", "get the car washed"):
    check(f'not ours: "{s}"', FE.hear(s) is None, FE.hear(s))

# ---- what POST refuses ----
fresh()
go("hide the mini agents")
go("bring back the mini agents")
check("the mini agents come back", FE.options()["agents"] == "full")
check("they start on, and 'turn off all the extras' hides them too", (FE.DEFAULTS["agents"], FE.EXTRAS_OFF["agents"]) == ("full", "off"))
for s in ("stop the mini agents", "how are the mini agents doing?", "use mini agents to compare three quiet keyboards"):
    got = Q.match(s)
    check(f'the work, not the picture: "{s}"', FE.hear(s) is None and got is not None and got.name == "helpers", got)
fresh()
for bad in ({}, [], {"item": "sword"}, {"item": True}, {"holidays": "yes"}, {"nothing": 1}, {"item": "beanie", "place": "beach"},
            {"birthday": "02-30"}, {"birthday": "4 May"}, {"away_minutes": -1}, {"away_minutes": True}, {"trick": False}, {"reset": "all"}):
    check(f"refused: {bad}", FE.handle_post(bad)[0] == 400 and not FE.settings_path().exists())
FE.settings_path().write_text('{"values": {"item": "sword", "helpers": 3, "hang": true}}', encoding="utf-8")
check("a damaged value is its default, the sound one is kept", FE.options() == {**FE.DEFAULTS, "hang": True})

# ---- the holidays ----
fresh()
WHEN = {"new_year": "2027-01-01", "lunar_new_year": "2027-02-06", "valentines": "2027-02-14", "st_patricks": "2027-03-17",
        "easter": "2027-03-28", "mothers_day": "2027-05-09", "fathers_day": "2027-06-20", "independence_day": "2027-07-04",
        "halloween": "2027-10-31", "thanksgiving": "2027-11-25", "christmas": "2027-12-25", "new_years_eve": "2027-12-31"}
check("twelve holidays", list(WHEN) == list(FE.HOLIDAYS))
for k, day in WHEN.items():
    d = dt.date.fromisoformat(day)
    fresh(dt.datetime(d.year, d.month, d.day, 9))
    check(f"{k} on {day}, by itself, on that day only",
          FE.now()["holiday"] == k and k not in (FE.holiday(d - dt.timedelta(1), FE.DEFAULTS), FE.holiday(d + dt.timedelta(1), FE.DEFAULTS)))
    FE.set_option("hol_" + k, False)
    check(f"{k}: one switch turns it off", FE.now()["holiday"] == "" and k not in FE.public()["coming"].values())
check("Easter, known years", [FE.easter(y) for y in (2024, 2025, 2026, 2038)] == [(3, 31), (4, 20), (4, 5), (4, 25)])
fresh()
check("the coming year has all twelve, in order", len(FE.public()["coming"]) == 12
      and list(FE.public()["coming"])[0] == "2026-12-25", FE.public()["coming"])
FE.set_option("holidays", False)
check("the one switch over all twelve", FE.public()["coming"] == {})

# ---- let Atlas choose ----
fresh(weather="rain")
FE.set_option("place", "atlas")
FE.set_option("item", "atlas")
check("rain", (FE.now()["place"], FE.now()["item"], FE.now()["why"]) == ("rain", "scarf", "it's raining in your town"), FE.now())
FE.tick()
RINGS.clear()
FE.note_tool("file_read")
check("reading beats the weather, and the faces hear of it", (FE.now()["place"], FE.now()["item"]) == ("library", "glasses") and RINGS)
FE.set_option("first", "weather")
check("unless the weather counts most", FE.now()["place"] == "rain")
FE.set_option("by_weather", False)
check("the weather not used at all", FE.now()["place"] == "library")
NOW[0] += FE.WORK_KEEP_S + 1
check("the work is over: home, in its own thing", (FE.now()["place"], FE.now()["item"]) == ("home", "own"))
FE.set_option("say_why", False)
FE.set_option("by_weather", True)
check("no reason said when asked not to", FE.now()["place"] == "rain" and FE.now()["why"] == "")
FE.note_tool("send_email")
check("a tool that is no kind of work changes nothing", FE._NOW["work"] in ("", "read"))
fresh(weather="snow")
FE.set_option("place", "atlas")
FE.set_option("ask_first", True)
n = FE.now()
check("ask first: nothing changes until yes", n["place"] == "home" and n["ask"]["place"] == "snow", n)
FE.handle_post({"answer": False})
check("no: left alone, not asked again", FE.now()["place"] == "home" and "ask" not in FE.now(), FE.now())
FE.set_option("place", "atlas")
fresh(weather="snow")
FE.set_option("place", "atlas"), FE.set_option("ask_first", True), FE.now()
FE.handle_post({"answer": True})
check("yes: it changes", FE.now()["place"] == "snow" and "ask" not in FE.now(), FE.now())

# ---- the document both apps read ----
fresh()
check("it rides in the animal options", AN.values()["extras"]["v"] == FE.DEFAULTS)
check("one change rings once", FE.set_option("item", "beanie")[0] == 200 and len(RINGS) == 1)
check("the same again rings nothing", FE.set_option("item", "beanie")[1]["changed"] is False and len(RINGS) == 1)
scene = (ROOT / "jarvis-desktop/src/face-scene.js").read_text(encoding="utf-8")
wear = (ROOT / "jarvis-desktop/src/critters-wear-gen.js").read_text(encoding="utf-8")
check("every place is painted", all(f"P.{p} = " in scene for p in FE.PLACES if p not in ("none", "home", "atlas")))
check("every holiday is drawn, wearing what it wears here",
      all(f'H.{h} = {{ name: "{v[0]}", wear: "{v[2]}"' in scene for h, v in FE.HOLIDAYS.items()))
check("everything worn is modelled", all(f'"{i}": ' in wear for i in [w for w in FE.WEAR if w not in ("none", "own", "atlas")] + [o[0] for o in FE.OWN.values()]))
sys.path.insert(0, str(ROOT / "tools"))
import gen_critters as G  # noqa: E402
check("each animal's own thing is the generator's", {a: o[0] for a, o in FE.OWN.items()} == G.OWN)

# "Take off the hat" on a holiday, when the day put it there: it really comes off.
fresh(dt.datetime(2026, 12, 25, 12, 0))
r = go("take off the hat")
check("a holiday's clothes come off when asked, and it says how to have them back",
      FE.options()["hol_christmas"] is False and FE.now()["holiday"] == "" and "Christmas look" in r.reply, (r and r.reply, FE.now()))
fresh(dt.datetime(2026, 12, 25, 12, 0))
FE.set_option("item", "beanie")
go("take off the hat")
check("... but what you put on yourself is all that goes", FE.options()["item"] == "none" and FE.options()["hol_christmas"] is True)

# The sentences both studios offer as examples all work.
for said, want in (("go to your home", ("place", "home")), ("wear your own thing", ("item", "own")),
                   ("move more gently", ("movement", "gentle")), ("move more", ("movement", "full"))):
    fresh()
    r = go(said)
    check(f"the studio's own example '{said}' works", r is not None and FE.options()[want[0]] == want[1], (r and r.reply, FE.options()[want[0]]))

# ---- Movement: Full or Gentle (the owner, 2026-12-24: "I want options for both full and gentle") ----
fresh()
check("movement starts on Full, for every face, and carries no words about one face only",
      FE.DEFAULTS["movement"] == "full" and "faces" not in {o["id"]: o for o in FE.view()["options"]}["movement"])
FE.set_option("movement", "gentle")
r = go("move more")
check("... and back to Full by asking", FE.options()["movement"] == "full" and r is not None and "fully" in r.reply, r and r.reply)
check("a face that may roam is another option", FE.hear("move when it helps") == {"roam": "helps"} and FE.hear("move my meeting") is None)
FE.set_option("movement", "gentle"); go("turn off all the extras")
check("taking the extras off keeps the movement picked", FE.options()["movement"] == "gentle", FE.options()["movement"])

# ---- the fifteen characters (2026-12-24) ----
fresh()
check("all fifteen are listed, each with a home, a thing of its own and a place that exists",
      len(FE.CHARACTERS) == 15 and all(f in FE.OWN and FE.HOME[f] in FE.PLACES for f in FE.CHARACTERS))
check("the orb starts off, and every skin tone starts as they were drawn",
      FE.DEFAULTS["orb"] is False and all(FE.DEFAULTS["skin_" + f] == "own" for f in FE.PEOPLE) and len(FE.PEOPLE) == 7)
rows = {o["id"]: o for o in FE.view()["options"]}
check("an app is told which faces those options are for",
      rows["orb"]["faces"] == list(FE.CHARACTERS) and rows["skin_whiz"]["faces"] == ["whiz"] and "faces" not in rows["item"])
check("thirty tones, each with a swatch of its own",
      len({c["swatch"] for c in rows["skin_whiz"]["choices"][1:]}) == 30
      and all(len(c["swatch"]) == 7 for c in rows["skin_whiz"]["choices"][1:]) and rows["skin_whiz"]["choices"][0]["swatch"] == "")
FE.shown_face = lambda: "steward"
for said, want in (("hold your orb", ("orb", True)), ("put the orb away", ("orb", False)), ("turn on the orb", ("orb", True)),
                   ("hide your orb", ("orb", False)),
                   ("make your skin darker", ("skin_steward", "5n")), ("make your skin a little lighter", ("skin_steward", "3n")),
                   ("change the archivist's skin tone to deep warm", ("skin_archivist", "8w")),
                   ("give the whiz a medium skin tone", ("skin_whiz", "5n")),
                   ("set your skin color to very light, cool", ("skin_steward", "1c")),
                   ("put the knight in the castle", ("place", "hall")), ("change the background to the sea of clouds", ("place", "cloudsea"))):
    fresh()
    FE.set_option(want[0], True if want == ("orb", False) else FE.DEFAULTS[want[0]])
    r = go(said)
    check(f"by asking: {said}", r is not None and FE.options()[want[0]] == want[1], r and r.reply)
fresh()
go("change your skin tone to deep warm"); go("make your skin tone lighter")
check("lighter goes one step from the tone it has", FE.options()["skin_steward"] == "7w", FE.options()["skin_steward"])
go("turn off all the extras")
check("taking the extras off keeps a chosen skin tone", FE.options()["skin_steward"] == "7w")
go("use your own skin tone")
check("and back to their own", FE.options()["skin_steward"] == "own")
FE.shown_face = lambda: "knight"
r = go("make your skin darker")
check("a face with no skin says so, and nothing changes", r is not None and "no skin" in r.reply
      and FE.options() == {**FE.DEFAULTS, **{k: v for k, v in FE.EXTRAS_OFF.items()}}, r and r.reply)
check("skin care is not ours", FE.hear("give me a skin care routine") is None and FE.hear("change my skin care routine") is None)
# ---- everyday words for the characters, typed and in Atlas Live (2026-12-24) ----
# The owner: "me being able to adjust Atlas through chat and Atlas live are very important".


Q._awareness_note = lambda *a, **k: ""      # what else is going on: slow to gather, and not asked here


def door(sentence, live, said=""):
    """One request the way the apps send it: typed chat, or Atlas Live's marks."""
    msg = {"role": "user", "content": sentence, "provenance": "voice" if live else "typed", **({"live": True} if live else {})}
    before = [{"role": "assistant", "content": said}] if said else []
    return Q.answer_turn({"messages": [*before, msg], "model": "m", "stream": False})


#: (what is said, the face on show, the option it changes, to what)
EVERYDAY = (
    ("lose the orb", "knight", "orb", False), ("ditch the orb", "knight", "orb", False), ("no more orb", "steward", "orb", False),
    ("I don't want the orb", "steward", "orb", False), ("free your hands", "diver", "orb", False),
    ("put that glowing ball away", "diver", "orb", False), ("take the orb away from the knight", "knight", "orb", False),
    ("give the knight an orb", "knight", "orb", True), ("I want the orb back", "oracle", "orb", True),
    ("bring back the orb", "oracle", "orb", True), ("can you hold an orb", "whiz", "orb", True),
    ("make your skin a bit darker", "steward", "skin_steward", "5n"), ("make the whiz a bit darker", "steward", "skin_whiz", "7n"),
    ("make her skin a touch lighter", "archivist", "skin_archivist", "7n"), ("darker skin please", "keystone", "skin_keystone", "6n"),
    ("I'd like a warmer skin tone", "navigator", "skin_navigator", "6w"), ("make yourself slightly lighter", "headliner", "skin_headliner", "3n"),
    ("give the steward deep warm skin", "steward", "skin_steward", "8w"), ("make your skin two shades darker", "steward", "skin_steward", "6n"),
    ("make your skin a lot darker", "steward", "skin_steward", "6n"),
    ("change the breakwater's skin tone to brown", "breakwater", "skin_breakwater", "6n"),
    ("put a scarf on the knight", "knight", "item", "scarf"), ("throw on some headphones", "headliner", "item", "phones"),
    ("put your beanie on", "whiz", "item", "beanie"), ("wear your crown", "knight", "item", "own"), ("give the oracle glasses", "oracle", "item", "glasses"),
    ("take the knight to the garage", "knight", "place", "garage"), ("go to the castle hall", "knight", "place", "hall"),
    ("go to your home", "prism", "place", "home"), ("put the knight back home", "knight", "place", "home"),
    ("I'd rather you didn't hold the orb", "steward", "orb", False), ("get the orb out of the way", "whiz", "orb", False),
    ("change the skin tone of the whiz to medium", "whiz", "skin_whiz", "5n"), ("make your skin tone lighter by two steps", "steward", "skin_steward", "2n"),
    ("give the knight a hat", "knight", "item", "beanie"), ("put some headphones on", "whiz", "item", "phones"), ("change your outfit", "steward", "item", "own"), ("put the olympian on the main stage", "olympian", "place", "stage"),
)
for live in (False, True):
    how = "Live" if live else "typed"
    for text, face, key, want in EVERYDAY:
        fresh()
        FE.shown_face = lambda f=face: f
        if want is False:
            FE.set_option(key, True)
        r = door(text, live)
        check(f"{how}: {text}", r is not None and r.intent == "face_extra" and FE.options()[key] == want, (r and r.reply, FE.options()[key]))

#: Moves by name: only the face on show has them, and the apps are told which.
for live in (False, True):
    for text, face, k in (("take a bow", "steward", 1), ("check your watch", "steward", 0), ("salute", "knight", 1), ("do the knight's salute", "knight", 1),
                          ("raise your shield", "knight", 0), ("show me your solo", "headliner", 0), ("open your umbrella", "rainmaker", 0),
                          ("tap the glass", "diver", 1), ("do a loaf", "cat", 6), ("scan the room move", "whiz", 0),
                          ("make the knight salute", "knight", 1), ("play a solo", "headliner", 0), ("do the solo", "headliner", 0)):
        fresh()
        FE.shown_face = lambda f=face: f
        r = door(text, live)
        check(f"{'Live' if live else 'typed'}: {text}", r is not None and FE.public()["trick"].get("move") == k and FE.public()["trick"]["n"] == 1, r and r.reply)
fresh()
go("do a trick")
check("\"do a trick\" is still the next in turn", "move" not in FE.public()["trick"])

#: What does not apply is said, and changes nothing.
for text, face, words in (
        ("make the oracle's skin darker", "oracle", "The oracle has no skin to change"), ("make the prism a bit darker", "steward", "no skin"),
        ("can the oracle change its skin", "knight", "no skin tone"), ("does the vanguard have a skin tone", "steward", "no skin tone"),
        ("do the knight's salute", "steward", "one of the knight's moves"), ("wear your crown", "steward", "My own special thing is the black bow tie")):
    fresh()
    FE.shown_face = lambda f=face: f
    r = door(text, True)
    check(f"said plainly: {text}", r is not None and words in r.reply and FE.options() == FE.DEFAULTS and FE.public()["trick"]["n"] == 0, r and r.reply)
for text, face, words in (("lose the orb", "cat", "The cat always has its own"), ("put a scarf on the knight", "steward", "say \"be the knight\""),
                          ("make the whiz a bit darker", "knight", "The whiz is not the face right now")):
    fresh()
    FE.shown_face = lambda f=face: f
    FE.set_option("orb", True)
    r = door(text, False)
    check(f"done, and what it will not show yet is said: {text}", r is not None and words in r.reply, r and r.reply)

#: "What can I change on the knight?" - from the same tables the options are.
# The staged copy run_suites.py runs has no face list beside it: this repository's.
import jarvis_settings_registry as R  # noqa: E402
if not R._face_rows():
    SPEC = json.loads((ROOT / "jarvis-desktop" / "src" / "jarvis-visual-spec.json").read_text(encoding="utf-8"))
    R._faces_from_repo_spec = lambda: [{"id": str(f["id"]), "name": str(f.get("name") or f["id"])} for f in SPEC["faces"]]
FE.shown_face = lambda: "steward"
fresh()
for face, name in {**FE.CHARACTERS, **FE.ANIMALS}.items():
    r = door(f"what can I change on the {name}?", True)
    said = r.reply if r else ""
    check(f"what the {name} offers: its own thing, its home, its moves, and a skin tone only if it has one",
          FE.OWN[face][1] in said and FE.PLACES[FE.HOME[face]][0].lower().removeprefix("the ") in said
          and all(label[1:] in said for label, _w in FE.MOVES[face])
          and ("its skin tone" in said) == (face in FE.PEOPLE) and ("glowing orb" in said) == (face in FE.CHARACTERS), said)
for text, words in (("what can the oracle wear", "ivy garland"), ("where can the knight go", "castle hall"), ("what moves does the diver have", "taps the glass"),
                    ("what skin tones does the whiz have", "ten steps"), ("who has a skin tone", "headliner"), ("does the knight have an orb", "off now"),
                    ("what can I change on you", "skin tone"), ("who can you be", "vanguard"), ("what characters are there", "moon herald"),
                    ("how can I customize the olympian", "olive garland"), ("what are my options for the knight", "tourney crown"),
                    ("what's your skin tone", "as drawn"), ("is the orb on", "off now"), ("can the knight wear a scarf", "a scarf"),
                    ("how do I turn on ultra", "Say \"use ultra\"")):
    r = door(text, False)
    check(f"answered: {text}", r is not None and words in r.reply and FE.options() == FE.DEFAULTS, r and r.reply)

#: Small steps after one: "a bit darker" means the skin only just after it changed.
fresh()
r = door("make your skin a bit darker", True)
for text, want in (("a bit darker", "6n"), ("even darker", "7n"), ("too dark", "6n"), ("make it warmer", "6w"), ("back to normal", "own")):
    r = door(text, True, r.reply)
    check(f"right after: {text}", r is not None and FE.options()["skin_steward"] == want, (r and r.reply, FE.options()["skin_steward"]))
r = door("make the whiz a bit darker", True)
check("somebody else's tone is said as theirs", r.reply.startswith("The whiz's skin tone is"), r.reply)
door("a bit lighter", True, r.reply)
check("and the next small step is still theirs", (FE.options()["skin_whiz"], FE.options()["skin_steward"]) == ("6n", "own"))
check("on its own, \"a bit darker\" could be the lights or the screen", FE.hear("a bit darker") is None and FE.hear("make it darker") is None)

# The faces this PC has. Beside the repository the reader finds the spec by
# itself; run_suites' staged folder holds none, and there every "be the knight"
# went unanswered (2026-12-24).
import jarvis_settings_registry as SR  # noqa: E402
SR._faces_from_repo_spec = lambda: [
    {"id": f["id"], "name": f.get("name") or f["id"]}
    for f in json.loads((_where.REPO / "jarvis-desktop" / "src" / "jarvis-visual-spec.json").read_text(encoding="utf-8"))["faces"]]

#: Everyday words that are about something else (2026-12-24, from the full run).
for text in ("hands free", "what settings do you have", "what choices do you have", "what are the choices for the face", "what can I do with you", "how do I change it"):
    i = Q.match(text)
    check(f"not only the face: {text}", i is None or not i.name.startswith("face_"), i)

#: A move with a ring in it is a move, and a sound is still a sound (2026-12-24).
_shown = FE.shown_face
for face, text, move in (("navigator", "turn the rings", 2), ("prism", "unfold your ring", 0), ("vanguard", "open your ring", 1), ("vanguard", "spin your ring", 2),
                         ("vanguard", "can you spin your ring please", 2)):
    for on in (face, "axolotl"):
        FE.shown_face = lambda f=on: f
        for live in (False, True):
            r = door(text, live)
            want = "Watch this" if on == face else f"Say \"be the {face}\""
            check(f"on the {on}, {'Live' if live else 'typed'}: {text}", r is not None and want in r.reply, r and r.reply)
FE.shown_face = lambda: "vanguard"
for text in ("change the ring", "change your ring", "set the ring to chimes", "change the alarm sound", "what sound does the alarm make", "will it ring", "does the timer ring",
             "make the alarm ring louder", "what will the reminder sound like"):
    i = Q.match(text)
    check(f"still about sounds: {text}", i is None or i.name != "face_extra", i)
check("... and the reminder family still answers", Q.match("will it ring").name == "reminder_sound", Q.match("will it ring"))
#: Every move of every face, by each of its own words, reaches that move.
for face, rows in FE.MOVES.items():
    FE.shown_face = lambda f=face: f
    missed = [w for k, (_label, says) in enumerate(rows) for w in says
              if (lambda i: i is None or i.name != "face_extra" or i.f["body"].get("move") != [face, k])(Q.match(("do the " if w[0] == "~" else "") + w.strip("~")))]
    check(f"every move of the {face} by its own words", not missed, missed)
FE.shown_face = _shown

#: Being one of them, by everyday words.
for text, face in (("be the knight", "knight"), ("turn into the oracle", "oracle"), ("can you turn into the moon herald", "moonherald"), ("I want the whiz", "whiz"),
                   ("show me the rainmaker", "rainmaker"), ("let me see the headliner", "headliner"), ("switch to the diver", "diver"),
                   ("become a dragon", "dragon"), ("change your face to the vanguard", "vanguard"),
                   ("next character", "archivist"), ("switch characters", "archivist")):
    i = Q.match(text)
    check(f"becomes the {face}: {text}", i is not None and i.f.get("key") == "face" and i.f.get("value") == face, i)

#: Ultra: the PC's, by its name.
for text in ("use ultra", "turn on ultra", "ultra quality", "set the sharpness to ultra", "make the face ultra sharp", "make the knight ultra"):
    r = door(text, True)
    check(f"Ultra on the PC: {text}", r is not None and r.face_tuning == "sharpness:ultra", r and r.reply)
    r = Q.run(Q.match(text), None, NOW[0], client_surface="phone")
    check(f"on the phone it says where Ultra is: {text}", r.face_tuning is None and "only on the PC" in r.reply, r.reply)
check("Ultra off goes to Maximum", door("turn off ultra", False).face_tuning == "sharpness:max")

#: The moves are the ones both apps draw, in their order.
JS = "".join((ROOT / "jarvis-desktop" / "src" / f).read_text(encoding="utf-8") for f in sorted(p.name for p in (ROOT / "jarvis-desktop" / "src").glob("critter-*.js")))
flat = re.sub(r"\s+", " ", JS)
for face, moves in FE.MOVES.items():
    check(f"the {face}'s moves are the drawing's own", json.dumps([m[0] for m in moves], ensure_ascii=False) in flat
          or json.dumps([m[0] for m in moves], ensure_ascii=False).replace("[", "[ ") in flat, [m[0] for m in moves])
check("every face has moves", set(FE.MOVES) == set(FE.OWN))

#: And when the AI model does it (change_setting): the same changes.
for name, value, key, want in (("orb", "off", "orb", False), ("orb", "on", "orb", True), ("skin tone", "darker", "skin_steward", "5n"),
                               ("the whiz's skin tone", "deep warm", "skin_whiz", "8w"), ("outfit", "scarf", "item", "scarf"),
                               ("background", "beach", "place", "beach"), ("outfit", "none", "item", "none"), ("holiday looks", "off", "holidays", False)):
    fresh()
    FE.shown_face = lambda: "steward"
    body = FE.from_setting(name, value)
    if body:
        FE.act(body)
    check(f"the model's {name} = {value}", body is not None and FE.options()[key] == want, body)
check("the model's own words for anything else are not ours", FE.from_setting("web search", "off") is None and FE.from_setting("theme", "dark") is None)
for s in ("show me the dragon", "show me the cat", "i want a cat", "be a good listener", "turn into a pdf", "go to the study", "scan the room", "find the line",
          "take a solo trip", "take a solo", "raise the shield", "what is ultra", "what settings do you have", "what options do you have", "what can i do with you", "how do i change it", "what does it have",
          "what can i change", "what can it do", "where can it go", "change the outfit for the wedding", "get changed", "what can you do", "what can i change", "what can i wear", "where can we go", "make dinner darker", "make the screen darker",
          "make it lighter", "give me a lighter version", "no orbs in the garden", "wash the car", "open the record for alice", "salute the flag",
          "tap the glass"):
    check(f'not ours: "{s}"', FE.hear(s) is None, FE.hear(s))


print(f"\n{len(FAILS)} failed: {FAILS}" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
