"""jarvis_face_extras.py: what the face wears, where it is and where it goes.

Run: python3 backend/test_face_extras.py
"""
from __future__ import annotations

import datetime as dt
import json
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
    FE._NOW.update(work="", work_at=0.0, trick=0, trick_at=0.0, shown=None, asked=None, no=None)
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

print(f"\n{len(FAILS)} failed: {FAILS}" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
