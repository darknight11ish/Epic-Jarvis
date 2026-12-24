"""jarvis_face_extras.py - what the face wears, where it is and where it goes.

NEW MODULE, shipped whole. No patch: jarvis_animal.install() (already called
at start-up) answers GET and POST /api/face-extras with this module, and
jarvis_animal.values() carries public() as `extras`, so the one document both
apps re-read on every `appearance` event (GET /api/appearance) brings it to
every face.

THE OWNER, 2026-12-22: four more animals, 3D things to wear, places, "let
Atlas choose", twelve holidays, small helpers, hanging out on the screen with
no work going on, freedom to roam - and "make sure I can change any settings,
remove any extra details, and more both through chat with atlas and in
settings for all of these additions".

ONE TABLE. OPTIONS below is every one of those options: its words, its
choices, its default and the names it answers to. Both apps DRAW their screen
from it (GET /api/face-extras) and hear() reads a sentence against it, so an
option cannot exist in Settings and not by asking, or in one app only.

WHAT IT NEVER DOES
  * Goes online, or reads the screen, an email, a note or a memory. "What
    Atlas is doing" is the NAME of the tool that just started (note_tool),
    turned into one of six words at once; what it was asked is never seen.
  * Raises a card or approves one. Everything here is how the face looks.
  * Shows anything cute during an approval or an error: the apps draw none of
    this then, and "Keep the animal still" wins over every option here.

"Atlas" is the assistant's name on screen; the module keeps the file naming
every other backend module has.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

PATH = "/api/face-extras"
TITLE = "Face studio"
INTRO = ("Dress the face, give it a place, and say how free it is to move. Everything here can be "
         "changed or removed by asking too: \"put on a beanie\", \"take off the hat\", "
         "\"change the background to the beach\", \"hang out on my screen\", \"go away for an hour\".")
NOTE = ("Kept on your PC and shared with your phone. Nothing here asks first: it only changes how the "
        "face looks and moves. It all steps aside for an approval, an error and \"Keep the animal still\".")

ANIMALS = {"redpanda": "red panda", "monkey": "monkey", "pygmyowl": "pygmy owl", "seaotter": "sea otter",
           "robot": "robot", "cat": "cat", "penguin": "penguin", "axolotl": "axolotl", "dragon": "dragon"}
#: The fifteen characters (the owner, 2026-12-24: "All fifteen"). They wear the
#: same things, visit the same places and keep the same holidays; two options
#: are theirs alone: an orb to hold (off: "I don't care much for the orbs, I
#: want that as a customizable toggle") and, for the seven people, a skin tone.
CHARACTERS = {"steward": "steward", "archivist": "archivist", "navigator": "navigator", "oracle": "oracle",
              "prism": "prism", "knight": "knight", "breakwater": "breakwater", "keystone": "keystone", "diver": "diver",
              "whiz": "whiz", "moonherald": "moon herald", "rainmaker": "rainmaker", "headliner": "headliner",
              "olympian": "olympian", "vanguard": "vanguard"}
PEOPLE = ("steward", "archivist", "navigator", "breakwater", "keystone", "whiz", "headliner")

#: Skin: ten steps from very light to very deep, each warm, neutral or cool,
#: kept as "5w". The apps work out the drawing's colour from these; what is
#: here is the colour of the swatch.
DEPTHS = ("Very light", "Light", "Light to medium", "Medium light", "Medium", "Medium deep", "Rich deep", "Deep",
          "Very deep", "Deepest")
UNDERTONES = (("w", "warm", (1.03, 1.0, .91)), ("n", "neutral", (1, 1, 1)), ("c", "cool", (1.0, .955, 1.07)))
_TONES = ("f3d8c6", "ecc6ac", "e2b190", "d39b76", "bd825d", "a26b49", "855439", "69402b", "4e2f21", "382219")


def swatch(tone: str) -> str:
    """"5w" as "#rrggbb"; "" for "own" (as they were drawn)."""
    if tone == "own":
        return ""
    k, base = next(u[2] for u in UNDERTONES if u[0] == tone[-1]), _TONES[int(tone[:-1]) - 1]
    return "#" + "".join(f"{min(255, int(int(base[i * 2:i * 2 + 2], 16) * k[i] + .5)):02x}" for i in range(3))

#: What it can wear: id -> (label, the other names it answers to). "own" is
#: the one thing only that animal has (tools/gen_critters.py OWN).
WEAR = {
    "none": ("Nothing", ("nothing", "no clothes", "no hat")),
    "own": ("Its own special thing", ("its own thing", "its own special thing", "its special thing", "its own")),
    "beanie": ("Beanie", ("beanie", "woolly hat", "wooly hat", "winter hat", "knit hat")),
    "party": ("Party hat", ("party hat", "birthday hat")),
    "phones": ("Headphones", ("headphones", "headset", "earphones")),
    "glasses": ("Glasses", ("glasses", "spectacles", "reading glasses")),
    "scarf": ("Scarf", ("scarf",)),
    "atlas": ("Let Atlas choose", ()),
}
OWN = {"redpanda": ("leafcrown", "leaf crown"), "monkey": ("garland", "flower garland"),
       "pygmyowl": ("gradcap", "graduation cap"), "seaotter": ("starfish", "starfish"),
       "robot": ("propeller", "propeller cap"), "cat": ("bell", "collar and bell"),
       "penguin": ("bowtie", "bow tie"), "axolotl": ("lily", "water lily"), "dragon": ("crown", "crown"),
       "steward": ("bowtie", "black bow tie"), "archivist": ("gradcap", "scholar's cap"),
       "navigator": ("bell", "compass on a cord"), "oracle": ("garland", "ivy garland"),
       "prism": ("starfish", "evening star"), "knight": ("crown", "tourney crown"),
       "breakwater": ("crown", "storm crown"), "keystone": ("garland", "homecoming garland"),
       "diver": ("lily", "sea flower"), "whiz": ("propeller", "propeller cap"), "moonherald": ("starfish", "morning star"),
       "rainmaker": ("bell", "weather bell"), "headliner": ("bowtie", "studded bow tie"),
       "olympian": ("garland", "olive garland"), "vanguard": ("bell", "beacon collar")}

#: Where it can be: id -> (label, other names). face-scene.js paints each one.
PLACES = {
    "none": ("Nothing behind it", ("nothing", "no background", "none", "plain", "blank")),
    "home": ("Its own home", ("its own home", "its home", "home")),
    "library": ("Library", ("library", "bookshelves", "books")),
    "rain": ("Rainy window", ("rainy window", "rain", "rainy day", "window")),
    "beach": ("Beach at sunset", ("beach", "sunset", "seaside", "sunset beach", "beach at sunset")),
    "meadow": ("Spring meadow", ("meadow", "spring meadow", "field", "flowers")),
    "snow": ("Snowy cabin", ("snowy cabin", "cabin", "snow", "winter")),
    "space": ("Deep space", ("deep space", "space", "outer space", "stars", "galaxy")),
    "party": ("Celebration", ("celebration", "party")),
    "bamboo": ("Misty bamboo", ("misty bamboo", "bamboo", "bamboo forest")),
    "waterfall": ("Jungle waterfall", ("jungle waterfall", "waterfall", "jungle")),
    "oldtree": ("Moonlit old tree", ("moonlit old tree", "old tree", "moonlit tree", "forest at night")),
    "kelp": ("Kelp cove", ("kelp cove", "kelp", "cove", "ocean", "sea")),
    "station": ("Space station", ("space station",)),
    "rooftops": ("Rooftops at dusk", ("rooftops at dusk", "rooftops", "rooftop", "city")),
    "aurora": ("Northern lights", ("northern lights", "aurora", "ice", "arctic")),
    "garden": ("Underwater garden", ("underwater garden", "underwater", "coral reef", "reef")),
    "cave": ("Treasure cave", ("treasure cave", "cave", "treasure")),
    "study": ("The study", ("study",)),
    "archive": ("The great archive", ("great archive", "archive")),
    "nightsea": ("The night sea", ("night sea", "sea at night")),
    "stones": ("The standing stones", ("standing stones", "stone circle", "stones")),
    "cavern": ("The crystal cavern", ("crystal cavern", "cavern", "crystals", "crystal cave")),
    "hall": ("The castle hall", ("castle hall", "castle", "great hall")),
    "wreck": ("The old wreck", ("old wreck", "wreck", "shipwreck")),
    "seawall": ("The sea wall", ("sea wall", "seawall", "lighthouse", "storm")),
    "quarry": ("The floating quarry", ("floating quarry", "quarry")),
    "garage": ("The garage lab", ("garage lab", "garage", "lab")),
    "cloudsea": ("The sea of clouds", ("sea of clouds", "clouds")),
    "puddles": ("Puddle lane", ("puddle lane", "puddles")),
    "stage": ("The main stage", ("main stage", "stage", "concert")),
    "temple": ("The temple steps", ("temple steps", "temple")),
    "orbital": ("The orbital deck", ("orbital deck", "orbital")),
    "atlas": ("Let Atlas choose", ()),
}
HOME = {"redpanda": "bamboo", "monkey": "waterfall", "pygmyowl": "oldtree", "seaotter": "kelp", "robot": "station",
        "cat": "rooftops", "penguin": "aurora", "axolotl": "garden", "dragon": "cave",
        "steward": "study", "archivist": "archive", "navigator": "nightsea", "oracle": "stones", "prism": "cavern",
        "knight": "hall", "diver": "wreck", "breakwater": "seawall", "keystone": "quarry", "whiz": "garage",
        "moonherald": "cloudsea", "rainmaker": "puddles", "headliner": "stage", "olympian": "temple", "vanguard": "orbital"}

#: The twelve holidays: id -> (label, other names, what it wears that day).
HOLIDAYS = {
    "new_year": ("New Year's Day", ("new year", "new years", "new years day", "new year's"), "party"),
    "lunar_new_year": ("Lunar New Year", ("chinese new year",), "scarf"),
    "valentines": ("Valentine's Day", ("valentines", "valentine", "valentines day", "valentine's"), "scarf"),
    "st_patricks": ("St. Patrick's Day", ("st patricks", "st patricks day", "saint patricks day", "st patrick's",
                                          "saint patrick's day"), "party"),
    "easter": ("Easter", ("easter sunday",), "scarf"),
    "mothers_day": ("Mother's Day", ("mothers day",), "scarf"),
    "fathers_day": ("Father's Day", ("fathers day",), "beanie"),
    "independence_day": ("Independence Day", ("fourth of july", "4th of july", "july 4th", "july fourth"), "party"),
    "halloween": ("Halloween", (), "party"),
    "thanksgiving": ("Thanksgiving", ("thanksgiving day",), "scarf"),
    "christmas": ("Christmas", ("christmas day", "xmas"), "beanie"),
    "new_years_eve": ("New Year's Eve", ("new years eve",), "party"),
}
#: Lunar New Year follows the moon, so its days are listed; past the list it
#: is simply not celebrated.
LUNAR = {2026: (2, 17), 2027: (2, 6), 2028: (1, 26), 2029: (2, 13), 2030: (2, 3), 2031: (1, 23), 2032: (2, 11),
         2033: (1, 31), 2034: (2, 19), 2035: (2, 8), 2036: (1, 28), 2037: (2, 15), 2038: (2, 4), 2039: (1, 24),
         2040: (2, 12)}

HELPERS = {"mix": ("One of each", ("a mix", "mixed", "different", "one of each")),
           "fox": ("Fox", ("foxes",)), "box": ("Box", ("boxes",)), "drop": ("Drop", ("drops",)),
           "moth": ("Moth", ("moths",)), "sprout": ("Sprout", ("sprouts",)), "ghost": ("Ghost", ("ghosts",))}


@dataclass(frozen=True)
class Option:
    """One option. `kind`: "switch" (true/false), "choice" (one of `choices`,
    ((id, label, other names), ...)) or "day" ("MM-DD" or "")."""
    id: str
    section: str
    label: str
    detail: str
    kind: str
    default: object
    choices: tuple = ()
    #: What it is called in "turn on/off <name>" - lower case, whole phrases.
    names: tuple = ()
    #: What Atlas says when it changes: a switch, (on, off).
    said: tuple = ()
    #: The only faces it does anything on; empty: all that wear things. An app
    #: shows it while one of them is the face.
    faces: tuple = ()


SECTIONS = (
    ("look", "What it wears and where it is", "Pick a thing to wear and a place, or leave both to Atlas."),
    ("person", "The character itself", "Only the fifteen characters have these."),
    ("choose", "When Atlas chooses", "What it may go by when you pick \"Let Atlas choose\"."),
    ("holidays", "Holidays", "One special look for the day itself, the same on every animal. On unless you turn it off."),
    ("hang", "Hang out on my screen", "The face, or a small helper, keeps you company even when there is no work."),
    ("moves", "Freedom to move", "How much the face moves, and how far it may leave its own spot inside the app."),
    ("helpers", "Little helpers", "Small flat characters that stand for the agents Atlas is running."),
    ("touches", "Small touches", "Little extras. Turn off any you do not want."),
)


def _c(table) -> tuple:
    return tuple((k, v[0], tuple(v[1])) for k, v in table.items())


def _skin(face: str) -> Option:
    name = CHARACTERS[face]
    return Option("skin_" + face, "person", f"Skin tone: {name.title()}", "Face, ears, neck and hands. Kept for this one only.",
                  "choice", "own",
                  (("own", "Their own", ("their own", "own", "its own", "as drawn", "normal", "usual", "original")),
                   *((f"{i}{u}", f"{d}, {n}", ()) for u, n, _k in UNDERTONES for i, d in enumerate(DEPTHS, 1))),
                  (f"{name}'s skin tone", f"skin tone of the {name}", f"skin tone for the {name}"), faces=(face,))


OPTIONS = (
    Option("item", "look", "Wearing", "Fitted to each animal in 3D. Every animal also has one thing only it can wear.",
           "choice", "none", _c(WEAR), ("outfit", "clothes", "hat", "costume")),
    Option("place", "look", "Place", "Every animal has its own home, and all of them can visit the others.",
           "choice", "none", _c(PLACES), ("background", "place", "scene", "backdrop", "scenery")),
    Option("place_moves", "look", "Gentle movement in places",
           "Slow, small movement behind the face: water, leaves, snow. Off keeps the picture still.",
           "switch", True, (), ("gentle movement in places", "background movement", "movement in the background",
                                "moving backgrounds"), ("the places move gently now", "the places are still pictures now")),

    Option("orb", "person", "Hold a glowing orb",
           "In the color of what Atlas is doing, as the animals do. Off, their hands are free.",
           "switch", False, (), ("orb", "glowing orb", "holding an orb", "holding the orb", "characters orb"),
           ("the characters hold their orb now", "the orb is put away"), faces=tuple(CHARACTERS)),
    *(_skin(f) for f in PEOPLE),

    Option("by_work", "choose", "What Atlas is doing", "Reading, looking things up, code, a focus session, planning a trip.",
           "switch", True, (), ("choosing by work", "choosing by task", "outfits by task"),
           ("what I am doing counts when I choose", "what I am doing no longer counts when I choose")),
    Option("by_weather", "choose", "The weather", "Only when the weather is on under the sun, moon and weather.",
           "switch", True, (), ("choosing by weather", "outfits by weather"),
           ("the weather counts when I choose", "the weather no longer counts when I choose")),
    Option("by_hour", "choose", "The time of day", "Evenings and nights.", "switch", True, (),
           ("choosing by time of day", "choosing by the hour"),
           ("the time of day counts when I choose", "the time of day no longer counts when I choose")),
    Option("by_day", "choose", "Your birthday", "Only the day you give below.", "switch", True, (),
           ("celebrating my birthday", "my birthday look"),
           ("I will celebrate your birthday", "I will not celebrate your birthday")),
    Option("birthday", "choose", "My birthday", "Month and day, never the year. Leave it empty and nothing happens.",
           "day", ""),
    Option("first", "choose", "What counts most", "When two of them point different ways.", "choice", "work",
           (("work", "What Atlas is doing", ("work", "the task", "tasks")), ("weather", "The weather", ("weather", "the weather")))),
    Option("ask_first", "choose", "Ask me before changing", "Atlas suggests, and changes only when you say yes.",
           "switch", False, (), ("asking before changing the look", "asking before changing outfits"),
           ("I will ask before changing the look", "I will change the look without asking")),
    Option("say_why", "choose", "Say why", "A few words under the face: \"it's raining in your town\".",
           "switch", True, (), ("saying why", "the reason under the face"),
           ("I will say why I picked a look", "I will not say why any more")),

    Option("holidays", "holidays", "Holiday looks", "All twelve at once.", "switch", True, (),
           ("holiday looks", "holiday look", "holiday themes", "holiday theme", "holidays", "all holiday themes",
            "holiday decorations"),
           ("holiday looks are on", "holiday looks are off, all twelve")),
    *(Option("hol_" + k, "holidays", v[0], "", "switch", True, (),
             tuple(n + t for n in ((v[0].lower().replace(".", ""),) + v[1])
                   for t in (" look", " theme", " decorations", "")),
             (f"I will dress up for {v[0]}", f"no look for {v[0]}")) for k, v in HOLIDAYS.items()),

    Option("hang", "hang", "Hang out on my screen",
           "It stays with you while nothing is running. On the phone this needs \"Display over other apps\".",
           "switch", False, (), ("hanging out", "hanging out on my screen", "hang out", "hang out on my screen"),
           ("I'll hang out on your screen", "I'll stay in the app")),
    Option("hang_who", "hang", "Who", "", "choice", "face",
           (("face", "The face", ("the face", "you", "yourself", "atlas")), ("helper", "A little helper", ("a helper", "the helper", "a little helper")),
            ("both", "Both", ("both of you", "both")))),
    Option("hang_where", "hang", "Where", "", "choice", "corner",
           (("corner", "One corner", ("the corner", "your corner", "one corner")), ("edges", "Along the edges", ("the edges", "the edge")),
            ("wander", "Wanders now and then", ("anywhere", "wander")))),
    Option("hang_corner", "hang", "Which corner", "", "choice", "br",
           (("br", "Bottom right", ("bottom right",)), ("bl", "Bottom left", ("bottom left",)),
            ("tr", "Top right", ("top right",)), ("tl", "Top left", ("top left",)))),
    Option("hang_idle", "hang", "When nothing happens", "", "choice", "small",
           (("sit", "Just sits", ("just sit", "sit still", "sit")), ("small", "Small moves", ("small moves",)),
            ("nap", "Naps", ("nap", "sleep")))),

    Option("movement", "moves", "Movement",
           "How much its whole body breathes, sways and settles while it rests, listens, thinks and talks. Gentle is half of "
           "Full. An approval, an error, sleep, calm motion and \"Keep the animal still\" are as quiet on both.",
           "choice", "full", (("full", "Full", ("full", "more", "normal", "lively")),
                              ("gentle", "Gentle", ("gentle", "gently", "less", "half", "softer"))),
           ("movement", "body movement", "the movement", "how much you move", "how much the face moves")),
    Option("roam", "moves", "Leaving its spot", "Never during an approval, an error or anything serious.",
           "choice", "helps", (("never", "Stays put", ("stay put", "never")), ("helps", "Leaves when it helps", ("when it helps",)),
                               ("often", "Roams freely", ("freely", "often", "whenever you want")))),
    Option("move_ui", "moves", "Brings things to you",
           "It may walk over and point out a card or a button that needs you. It never presses anything.",
           "switch", True, (), ("bringing things to me", "pointing things out", "moving things"),
           ("I'll point things out", "I'll leave the screen alone")),

    Option("helpers", "helpers", "How many", "Beside the main face, at the same time.", "choice", "1",
           (("0", "None", ("no", "none", "zero")), ("1", "One", ("one", "a", "a single")), ("2", "Two", ("two",)),
            ("3", "Three", ("three",)))),
    Option("helper_kind", "helpers", "Which kind", "", "choice", "mix", _c(HELPERS)),

    Option("send_pet", "touches", "Pet round the Send button", "The face curls round Send while you type.",
           "switch", True, (), ("pet round the send button", "pet around the send button", "send button pet", "send pet",
                                "pet on the send button"),
           ("the pet is back round Send", "Send is a plain button now")),
    Option("tricks", "touches", "Tricks when tapped", "Tap the face and it does one of its own tricks. On the phone, tap twice to open the Brain.", "switch", True, (),
           ("tricks", "tricks when tapped", "tap tricks"), ("tap me for a trick", "no tricks when tapped")),
    Option("watch_face", "touches", "Show \"Watch with me\" on the face",
           "While you share your screen its orb becomes a small lens. The plain sign always stays too.",
           "switch", True, (), ("watch with me on the face", "the watching lens", "watching lens"),
           ("the face shows when I am watching with you", "only the plain sign shows when I am watching with you")),
    Option("choice_ready", "touches", "Tell me when a choice is waiting",
           "A notification on your PC and phone when Atlas needs you to pick something.", "switch", True, (),
           ("choice notifications", "telling me when a choice is waiting", "multiple choice notifications"),
           ("I'll tell you when a choice is waiting", "I won't notify you about waiting choices")),
)
_BY_ID = {o.id: o for o in OPTIONS}
DEFAULTS = {o.id: o.default for o in OPTIONS}
_DAYS_IN = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

# ---------------------------------------------------------------- the store --

_LOCK = threading.RLock()
#: Not options: what is going on now, kept in memory only.
_NOW: dict = {"work": "", "work_at": 0.0, "trick": 0, "trick_at": 0.0, "shown": None, "asked": None, "no": None}
#: How long after a tool started it still counts as what Atlas is doing.
WORK_KEEP_S = 120.0


def _config_dir() -> Path:
    import jarvis_animal
    return jarvis_animal._config_dir()


def _publish_default() -> None:
    import jarvis_animal
    jarvis_animal.publish("appearance", {"part": "animal", "animal": jarvis_animal.values()})


#: Rings the `appearance` doorbell both apps already answer. Swapped in tests.
ring: Callable[[], None] = _publish_default
clock: Callable[[], float] = time.time


def _ring() -> None:
    try:
        ring()
    except Exception:
        pass


def settings_path() -> Path:
    return _config_dir() / "face_extras.json"


def _doc() -> dict:
    try:
        d = json.loads(settings_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def valid(o: Option, value) -> bool:
    if o.kind == "switch":
        return isinstance(value, bool)
    if o.kind == "choice":
        return isinstance(value, str) and any(value == c[0] for c in o.choices)
    if value == "":
        return True
    m = re.fullmatch(r"(\d\d)-(\d\d)", value) if isinstance(value, str) else None
    return bool(m and 1 <= int(m[1]) <= 12 and 1 <= int(m[2]) <= _DAYS_IN[int(m[1]) - 1])


def options() -> dict:
    """Every option's value: what is stored if it is sound, else its default."""
    got = _doc().get("values")
    got = got if isinstance(got, dict) else {}
    return {o.id: got[o.id] if o.id in got and valid(o, got[o.id]) else o.default for o in OPTIONS}


def away_until() -> float:
    try:
        return max(0.0, float(_doc().get("away_until") or 0.0))
    except (TypeError, ValueError):
        return 0.0


def _write(**parts) -> None:
    with _LOCK:
        d = _doc()
        d.update(parts)
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        os.replace(tmp, p)


# --------------------------------------------------------------- the calendar --

def _nth(y: int, m: int, weekday: int, n: int) -> tuple:
    """The nth `weekday` (0 = Monday) of a month."""
    first = _dt.date(y, m, 1).weekday()
    return m, 1 + (weekday - first) % 7 + (n - 1) * 7


def easter(y: int) -> tuple:
    """Easter Sunday, as (month, day): the Gregorian computus."""
    a, b, c = y % 19, y // 100, y % 100
    d, e, f = b // 4, b % 4, (b + 8) // 25
    h = (19 * a + b - d - (b - f + 1) // 3 + 15) % 30
    i, j = c // 4, c % 4
    k = (32 + 2 * e + 2 * i - h - j) % 7
    n = h + k - 7 * ((a + 11 * h + 22 * k) // 451) + 114
    return n // 31, n % 31 + 1


def date_of(hol: str, y: int) -> Optional[tuple]:
    """When a holiday falls in year `y`: (month, day), or None."""
    fixed = {"new_year": (1, 1), "valentines": (2, 14), "st_patricks": (3, 17), "independence_day": (7, 4),
             "halloween": (10, 31), "christmas": (12, 25), "new_years_eve": (12, 31)}
    if hol in fixed:
        return fixed[hol]
    return {"lunar_new_year": lambda: LUNAR.get(y), "easter": lambda: easter(y),
            "mothers_day": lambda: _nth(y, 5, 6, 2), "fathers_day": lambda: _nth(y, 6, 6, 3),
            "thanksgiving": lambda: _nth(y, 11, 3, 4)}.get(hol, lambda: None)()


def holiday(day: _dt.date, v: dict) -> str:
    """The holiday on `day` that is switched on, or ""."""
    if not v["holidays"]:
        return ""
    for k in HOLIDAYS:
        if v["hol_" + k] and date_of(k, day.year) == (day.month, day.day):
            return k
    return ""


def coming(day: _dt.date, v: dict) -> dict:
    """{"YYYY-MM-DD": holiday} for the next year, switched-on ones only: what
    a phone that cannot reach the PC goes by, from its own date."""
    out = {}
    if v["holidays"]:
        for y in (day.year, day.year + 1):
            for k in HOLIDAYS:
                d = date_of(k, y) if v["hol_" + k] else None
                if d and day <= _dt.date(y, *d) <= day + _dt.timedelta(days=366):
                    out[_dt.date(y, *d).isoformat()] = k
    return dict(sorted(out.items()))


# --------------------------------------------------------- let Atlas choose --

#: Fixed rules, nothing guessed: what is going on -> (place, item, why); ""
#: leaves that part to the next thing down.
RULES = {
    "day": {"birthday": ("party", "party", "it's your birthday")},
    "work": {"read": ("library", "glasses", "it's reading for you"), "web": ("", "glasses", "it's looking things up"),
             "code": ("space", "phones", "it's deep in some code"),
             "focus": ("library", "phones", "you're in a focus session"),
             "music": ("", "phones", "music is playing"), "trip": ("beach", "", "it's planning your trip")},
    "weather": {"rain": ("rain", "scarf", "it's raining in your town"), "snow": ("snow", "beanie", "it's snowing in your town"),
                "clear": ("meadow", "", "the sky is clear in your town")},
    "hour": {"night": ("space", "", "it's late"), "evening": ("beach", "", "the sun is going down")},
}

#: A tool's NAME, as the kind of work it is. First match wins; no match, no kind.
_WORK = (("trip", re.compile(r"flight|hotel|trip|travel")), ("music", re.compile(r"music|spotify|playlist")),
         ("code", re.compile(r"^github|^shell_exec$|^run_data_script$|^review_changes$|code")),
         ("web", re.compile(r"web|browser|search|product_check|archive")),
         ("read", re.compile(r"file_read|project_read|vault_read|pack_inspect|my_files|read")))


def work_of(tool) -> str:
    name = str(tool or "").lower()
    return next((k for k, rx in _WORK if rx.search(name)), "")


def note_tool(tool) -> None:
    """jarvis_agent says a tool started. Only its kind is kept, and only for
    WORK_KEEP_S; the faces hear of it only if it changes what they show."""
    kind = work_of(tool)
    if not kind:
        return
    with _LOCK:
        _NOW["work"], _NOW["work_at"] = kind, clock()
    tick()


def _focus_on() -> bool:
    try:
        import jarvis_focus
        return bool(jarvis_focus.is_active())
    except Exception:
        return False


def _weather() -> str:
    """What the sky's own reading says, if the owner turned the weather on."""
    try:
        import jarvis_sky as SK
        now = (SK.weather_view(SK.load()) or {}).get("now")
    except Exception:
        return ""
    if not isinstance(now, dict):
        return ""
    if now.get("snow", 0) >= 0.2:
        return "snow"
    if now.get("rain", 0) >= 0.2:
        return "rain"
    return "clear" if now.get("cloud", 0) < 0.35 and now.get("fog", 0) < 0.2 else ""


def context(v: dict) -> dict:
    """What is going on, each a word or ""."""
    t = clock()
    here = _dt.datetime.fromtimestamp(t)
    with _LOCK:
        work = _NOW["work"] if t - _NOW["work_at"] < WORK_KEEP_S else ""
    h = here.hour
    return {"work": work or ("focus" if v["by_work"] and _focus_on() else ""),
            "weather": _weather() if v["by_weather"] else "",
            "hour": "night" if h >= 21 or h < 6 else "evening" if h >= 17 else "day",
            "day": "birthday" if v["birthday"] and v["birthday"] == here.strftime("%m-%d") else ""}


def pick(c: dict, v: dict) -> dict:
    """The rules, in the owner's order: {"place": (id, why), "item": (id, why)}."""
    order = ["day", "weather", "work", "hour"] if v["first"] == "weather" else ["day", "work", "weather", "hour"]
    out = {}
    for k in order:
        rule = RULES[k].get(c[k]) if v["by_" + k] else None
        if rule:
            if rule[0]:
                out.setdefault("place", (rule[0], rule[2]))
            if rule[1]:
                out.setdefault("item", (rule[1], rule[2]))
    out.setdefault("place", ("home", ""))
    out.setdefault("item", ("own", ""))
    return out


def now(v: Optional[dict] = None) -> dict:
    """What the face shows at this moment: {"place", "item", "why",
    "holiday", "ask"?}. On its day a holiday dresses the face and decorates
    the place, whichever that is; a thing the owner picked to wear stays on
    and takes the holiday's colours. The apps put all of it aside for an
    approval, an error or a serious moment."""
    v = v or options()
    c = context(v)
    got = pick(c, v)
    place = got["place"][0] if v["place"] == "atlas" else v["place"]
    item = got["item"][0] if v["item"] == "atlas" else v["item"]
    why = got["place"][1] if v["place"] == "atlas" else ""
    why = why or (got["item"][1] if v["item"] == "atlas" else "")
    out = {"place": place, "item": item, "why": why, "holiday": holiday(_dt.date.fromtimestamp(clock()), v)}
    if v["ask_first"] and "atlas" in (v["place"], v["item"]):
        want = (place, item)
        with _LOCK:
            shown = _NOW["shown"] or ("home" if v["place"] == "atlas" else place, "own" if v["item"] == "atlas" else item)
            # A part the owner picks themselves is never held back.
            shown = (shown[0] if v["place"] == "atlas" else place, shown[1] if v["item"] == "atlas" else item)
            _NOW["shown"] = shown
            _NOW["asked"] = want if want != shown and want != _NOW["no"] else None
            if want == shown:
                _NOW["no"] = None
            ask = _NOW["asked"]
        if want != shown:
            out.update(place=shown[0], item=shown[1], why="")
        if ask:
            out["ask"] = {"place": ask[0], "item": ask[1], "why": why,
                          "question": "Change the look" + (f" - {why}" if why else "") + "?"}
    if not v["say_why"]:
        out["why"] = ""
    return out


def answer(yes: bool) -> tuple:
    """The owner answers "Change the look?"."""
    now()
    with _LOCK:
        want = _NOW["asked"]
        if want is None:
            return 200, {"ok": True, "said": "Nothing is waiting for an answer.", "changed": False, "view": view()}
        _NOW["shown" if yes else "no"] = want
        _NOW["asked"] = None
    _ring()
    return 200, {"ok": True, "said": "Done." if yes else "Okay, I'll leave it.", "changed": True, "view": view()}


def public() -> dict:
    """What rides in the appearance document's `animal` as `extras`."""
    v = options()
    until = away_until()
    with _LOCK:
        trick = {"n": _NOW["trick"], "at": round(_NOW["trick_at"], 3)}
    return {"v": v, "now": now(v), "coming": coming(_dt.date.fromtimestamp(clock()), v),
            "away_until": until if until > clock() else 0.0, "trick": trick}


_WATCH: dict = {"thread": None, "last": None}


def choice_waiting(n: int) -> bool:
    """An answer ended with `n` things to pick from (0: it did not, so an
    earlier question has been answered). The `choice` event says only whether
    and how many - never the question, the options or the chat: a notification
    can be read by anyone. jarvis_agent calls it once per kept answer. True
    when something was sent."""
    n = max(0, min(9, int(n or 0)))
    with _LOCK:
        was, _NOW["choice"] = _NOW.get("choice", 0), n
    if n and not options()["choice_ready"] or not n and not was:
        return False
    try:
        import jarvis_events
        jarvis_events.BUS.publish("choice", {"state": "waiting" if n else "gone", "n": n})
        return True
    except Exception:                                      # noqa: BLE001 - never costs the answer
        return False


def tick() -> bool:
    """Ring the doorbell if what the face shows has changed by itself: the
    weather, the hour, the work, a holiday starting, "go away" running out."""
    p = public()
    key = json.dumps([p["now"], bool(p["away_until"])], sort_keys=True)
    with _LOCK:
        last, _WATCH["last"] = _WATCH["last"], key
    if last is None or last == key:
        return False
    _ring()
    return True


def start_watch(interval: float = 20.0) -> bool:
    with _LOCK:
        if _WATCH["thread"] is not None:
            return False

        def loop() -> None:
            while True:
                try:
                    tick()
                except Exception:
                    pass
                time.sleep(interval)

        _WATCH["thread"] = threading.Thread(target=loop, name="jarvis-face-extras", daemon=True)
    _WATCH["thread"].start()
    return True


# ------------------------------------------------------------ what apps call --

def view() -> dict:
    """GET /api/face-extras: the values, with every word the screens show."""
    v = options()
    return {"available": True, "title": TITLE, "intro": INTRO, "note": NOTE,
            "sections": [{"id": i, "title": t, "detail": d} for i, t, d in SECTIONS],
            "options": [{"id": o.id, "section": o.section, "label": o.label, "detail": o.detail, "kind": o.kind,
                         "default": o.default, "value": v[o.id],
                         **({"faces": list(o.faces)} if o.faces else {}),
                         **({"choices": [{"id": c[0], "label": c[1],
                                          **({"swatch": swatch(c[0])} if o.id.startswith("skin_") else {})}
                                         for c in o.choices]} if o.choices else {})}
                        for o in OPTIONS],
            "own": {a: {"id": i, "label": w[0].upper() + w[1:]} for a, (i, w) in OWN.items()},
            "extras": public()}


def _label(o: Option, value) -> str:
    if o.kind == "switch":
        return "on" if value else "off"
    if o.kind == "day":
        return _dt.date(2000, int(value[:2]), int(value[3:])).strftime("%B ") + str(int(value[3:])) if value else "not set"
    return next(c[1] for c in o.choices if c[0] == value)


def _said(o: Option, value) -> str:
    if o.kind == "switch" and o.said:
        s = o.said[0 if value else 1]
        return s[0].upper() + s[1:] + "."
    if o.id == "item":
        return {"none": "Took it off.", "atlas": "I'll pick what to wear.", "own": "Wearing my own special thing."}.get(
            value, f"Wearing the {_label(o, value).lower()}.")
    if o.id.startswith("skin_"):
        return "Back to my own skin tone." if value == "own" else f"My skin tone is {_label(o, value).lower()} now."
    if o.id == "movement":
        return "I'll move more gently now." if value == "gentle" else "I'll move fully now."
    if o.id == "place":
        return {"none": "Nothing behind me now.", "atlas": "I'll pick the place.", "home": "Home it is."}.get(
            value, f"Off to {_label(o, value).lower()}." if value in ("space", "aurora", "bamboo", "puddles")
            or _label(o, value).startswith("The ") else f"Off to the {_label(o, value).lower()}.")
    return f"{o.label}: {_label(o, value).lower()}."


def set_option(key, value) -> tuple:
    """ONE option, at once - what POST /api/face-extras and a sentence both call."""
    o = _BY_ID.get(key) if isinstance(key, str) else None
    if o is None:
        return 400, {"ok": False, "error": f"{str(key)[:40]!r} is not a face option."}
    if not valid(o, value):
        return 400, {"ok": False, "error": f"That is not a choice for {o.label}."}
    v = options()
    if v[key] == value:
        return 200, {"ok": True, "said": f"{o.label}: already {_label(o, value).lower()}.", "changed": False, "view": view()}
    v[key] = value
    try:
        # Only what differs from the default is kept, so a better default later still reaches it.
        _write(values={k: x for k, x in v.items() if x != DEFAULTS[k]})
    except Exception as exc:
        return 500, {"ok": False, "error": f"could not save ({type(exc).__name__})"}
    if key in ("place", "item"):
        with _LOCK:
            _NOW.update(shown=None, asked=None, no=None)
    said = _said(o, value)
    if key.startswith("hol_") and value and not v["holidays"]:
        said += " Holiday looks are off altogether, so turn those on too."
    _ring()
    return 200, {"ok": True, "said": said, "changed": True, "view": view()}


def go_away(minutes) -> tuple:
    """Off the screen for a while (0: come back now)."""
    if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or not 0 <= minutes <= 7 * 24 * 60:
        return 400, {"ok": False, "error": "Say how long: up to a week."}
    _write(away_until=clock() + minutes * 60 if minutes else 0.0)
    _ring()
    if not minutes:
        return 200, {"ok": True, "said": "I'm back.", "changed": True, "view": view()}
    n, unit = (int(minutes // 60), "hour") if minutes % 60 == 0 else (int(minutes), "minute")
    return 200, {"ok": True, "said": f"Okay. I'll be off your screen for {'an hour' if minutes == 60 else f'{n} {unit}' + ('s' if n != 1 else '')}. "
                 "Say \"come back\" any time.", "changed": True, "view": view()}


def do_trick() -> tuple:
    with _LOCK:
        _NOW["trick"] += 1
        _NOW["trick_at"] = clock()
    _ring()
    return 200, {"ok": True, "said": "Watch this.", "changed": True, "view": view()}


#: What "remove all the extras" turns off: everything ADDED round the face.
EXTRAS_OFF = {"orb": False, "item": "none", "place": "none", "holidays": False, "hang": False, "roam": "never", "move_ui": False,
              "helpers": "0", "send_pet": False, "tricks": False, "watch_face": False}


def reset(plain: bool) -> tuple:
    """Everything back as it came, or (plain) every extra off. The birthday is
    the owner's own, so it is kept either way; so are a skin tone and how much
    it moves when only the extras go: they are how it is, not something added."""
    v = options()
    keep = {"birthday": v["birthday"]} if v["birthday"] else {}
    if plain:
        keep.update({k: x for k, x in v.items() if k.startswith("skin_") and x != "own" or k == "movement"})
    _write(values={**(EXTRAS_OFF if plain else {}), **keep}, away_until=0.0)
    with _LOCK:
        _NOW.update(shown=None, asked=None, no=None)
    _ring()
    return 200, {"ok": True, "said": "All the extras are off. Just the face now." if plain else
                 "The face options are back to how they came.", "changed": True, "view": view()}


def handle_get() -> tuple:
    return 200, view()


def handle_post(body) -> tuple:
    """ONE thing per request: {<option id>: value}, {"away_minutes": n},
    {"trick": true}, {"answer": true|false} or {"reset": "plain"|"default"}."""
    if not isinstance(body, dict) or len(body) != 1:
        return 400, {"ok": False, "error": "Send one change at a time."}
    (key, value), = body.items()
    if key == "away_minutes":
        return go_away(value)
    if key == "trick" and value is True:
        return do_trick()
    if key == "answer" and isinstance(value, bool):
        return answer(value)
    if key == "reset" and value in ("plain", "default"):
        return reset(value == "plain")
    return set_option(key, value)


# ------------------------------------------------------------- what is heard --

_BEAST = (r"(?:(?:the|my|your)\s+)?(?:" + "|".join([*ANIMALS.values(), *CHARACTERS.values()] + ["panda", "owl", "otter", "animal", "face"])
          + r")|yourself|you|atlas")
_ART = r"(?:(?:a|an|the|your|its|my|some|on)\s+)*"
_NUM = {"an": 1, "a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10, "fifteen": 15, "twenty": 20,
        "thirty": 30, "half an": .5, "a couple of": 2}
_MONTHS = {m.lower(): i + 1 for i, m in enumerate(("January", "February", "March", "April", "May", "June", "July",
                                                   "August", "September", "October", "November", "December"))}
_ONOFF = re.compile(r"(?:turn|switch)\s+(?P<a>on|off)\s+(?P<x>.+)|(?:turn|switch)\s+(?P<y>.+?)\s+(?P<b>on|off)"
                    r"|(?P<c>enable|show|bring\s+back|disable|hide|stop|remove|no\s+more|no|get\s+rid\s+of)\s+(?P<z>.+)")
_WEAR_ON = re.compile(r"(?:put\s+on|wear|try\s+on)\s+" + _ART + r"(?P<x>.+?)(?:\s+on\s+(?:" + _BEAST + r"))?"
                      r"|(?:put|give)\s+(?:" + _BEAST + r")\s+(?:in\s+)?" + _ART + r"(?P<y>.+)"
                      r"|put\s+" + _ART + r"(?P<z>.+?)\s+on\s+(?:" + _BEAST + r")"
                      r"|(?:dress|change)\s+(?:" + _BEAST + r")\s+(?:up\s+)?(?:in|into)\s+" + _ART + r"(?P<w>.+)")
_WEAR_OFF = re.compile(r"(?:take|get)\s+(?:off\s+)?" + _ART + r"(?P<x>.+?)(?:\s+off)?(?:\s+(?:of\s+)?(?:" + _BEAST + r"))?"
                       r"|(?:remove|lose|no\s+more|no)\s+" + _ART + r"(?P<y>.+?)(?:\s+(?:from|on)\s+(?:" + _BEAST + r"))?")
_BACK = (r"(?:(?:" + _BEAST + r")(?:'s)?\s+)?" + _ART + r"(?:new\s+)?(?:background|backdrop|scenery|scene)"
         r"(?:\s+(?:on|of|for|behind)\s+(?:the\s+face\s+(?:model\s+)?(?:of\s+)?)?(?:" + _BEAST + r")?)?")
_PLACE_TO = re.compile(r"(?:change|set|switch|make)\s+" + _BACK + r"\s+(?:to\s+)?" + _ART + r"(?P<x>.+)"
                       r"|(?:put|take|send|move)\s+(?:" + _BEAST + r")\s+(?:in(?:to)?|at|to|on|by|under|behind)\s+" + _ART + r"(?P<y>.+)"
                       r"|(?:use|show)\s+" + _ART + r"(?P<z>.+?)\s+(?:background|backdrop|scene)")
_PLACE_ANY = re.compile(r"(?:change|switch|(?:give\s+me|pick|try|put\s+up))\s+" + _BACK)
_PLACE_NONE = re.compile(r"(?:remove|clear|take\s+(?:away|off)|turn\s+off|get\s+rid\s+of|no(?:\s+more)?|hide)\s+" + _BACK)
_CHOOSE = re.compile(r"(?:you\s+(?:can\s+)?|let\s+(?:atlas|yourself)\s+|atlas\s+(?:can\s+)?)?(?:choose|pick)\s+(?:your\s+own\s+|the\s+|a\s+|what\s+)?"
                     r"(?P<x>background|place|scene|outfit|clothes|to\s+wear|you\s+wear|look|outfit\s+and\s+(?:the\s+)?(?:background|place)"
                     r"|background\s+and\s+(?:the\s+)?outfit)(?:\s+(?:yourself|for\s+me))?")
_AWAY = re.compile(r"(?:go\s+away|hide\s+yourself|leave\s+me\s+alone|get\s+off\s+my\s+screen|take\s+a\s+break)"
                   r"(?:\s+for\s+(?:(?P<n>\d{1,3}|" + "|".join(sorted(_NUM, key=len, reverse=True))
                   + r")\s+)?(?P<u>minutes?|mins?|hours?|while|bit|today)|\s+(?P<t>until\s+tomorrow))?")
_BACK_AGAIN = re.compile(r"come\s+back(?:\s+(?:now|to\s+(?:my|the)\s+screen))?|you\s+can\s+come\s+back")
_HANG = re.compile(r"(?:(?:you\s+can\s+)?(?:just\s+)?hang\s+out(?:\s+(?:on\s+(?:my|the)\s+screen|with\s+me|here))?|keep\s+me\s+company)")
_CORNER = re.compile(r"(?:stay|sit|go|move|hang\s+out|live)\s+(?:in|to|on)\s+(?:the|your|my)\s+(?:(?P<c>(?:bottom|top)\s+(?:right|left))\s*)?"
                     r"(?P<w>corner|edges?)?(?:\s+of\s+(?:my|the)\s+screen)?")
_WANDER = re.compile(r"(?:you\s+can\s+)?wander(?:\s+(?:around|about))?(?:\s+(?:my|the)\s+screen)?")
_ROAM = re.compile(r"(?P<often>(?:you\s+can\s+|let\s+(?:" + _BEAST + r")\s+)?roam(?:\s+(?:free|freely|around|anywhere))?)"
                   r"|(?P<never>stay\s+(?:put|in\s+your\s+(?:box|spot|place|square))|stop\s+(?:roaming|moving\s+around\s+the\s+app))"
                   r"|(?P<helps>(?:only\s+)?(?:roam|move|leave)\s+(?:only\s+)?when\s+it\s+helps)")
_MOVE = re.compile(r"(?:(?:you\s+can\s+)?|(?:make|let)\s+(?:" + _BEAST + r")\s+)move\s+(?:"
                   r"(?P<less>(?:(?:(?:a\s+)?(?:little|bit)|much)\s+)*(?:less|gently|more\s+gently))"
                   r"|(?:(?:(?:a\s+)?(?:little|bit)|much|a\s+lot)\s+)*(?:more|fully|more\s+fully))"
                   r"|(?P<not>(?:don't|do\s+not)\s+move\s+so\s+much)")
_HELPERS = re.compile(r"(?:(?:show|use|have|give\s+me|i\s+want|only)\s+)?(?:only\s+|just\s+)?(?P<n>no|zero|one|two|three|0|1|2|3)\s+(?:little\s+)?helpers?")
_HELPER_KIND = re.compile(r"(?:make|use|change|turn)\s+(?:(?:the|my|your)\s+)?(?:little\s+)?helpers?\s+(?:(?:to|into|as|be)\s+)?" + _ART + r"(?P<x>.+)"
                          r"|use\s+(?:the\s+)?(?P<y>\w+)\s+(?:as\s+(?:the\s+|a\s+)?)?helpers?")
_BDAY = re.compile(r"(?:celebrate|remember\s+to\s+celebrate)\s+my\s+birthday\s+on\s+(?:the\s+)?(?:(?P<d1>\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m1>[a-z]+)"
                   r"|(?P<m2>[a-z]+)\s+(?:the\s+)?(?P<d2>\d{1,2})(?:st|nd|rd|th)?)")
_TRICK = re.compile(r"(?:do|show\s+me|perform)\s+(?:a|another|your|one\s+of\s+your)\s+tricks?")
_PLAIN = re.compile(r"(?:remove|turn\s+off|take\s+away|get\s+rid\s+of|no)\s+(?:all\s+)?(?:of\s+)?(?:the\s+|your\s+)?(?:face\s+)?extras"
                    r"|just\s+the\s+face(?:\s+please)?")
_RESET = re.compile(r"(?:reset|put\s+back)\s+(?:all\s+)?(?:the\s+|your\s+)?face\s+(?:options|settings|extras|studio)")
_WHY = re.compile(r"(?:why\s+are\s+you\s+(?:wearing\s+(?:that|this|a\s+.+|the\s+.+)|(?:at|in|on)\s+the\s+.+|dressed\s+(?:like\s+that|up))"
                  r"|what\s+are\s+you\s+wearing|where\s+are\s+you\s+(?:sitting|standing)\s+(?:now|right\s+now))")
_WHO = r"(?:(?:the\s+)?(?P<who>" + "|".join(CHARACTERS.values()) + r")(?:'s)?|your|my|its|their|the)"
_SKIN = re.compile(r"(?:make|change|set|turn|switch|give)\s+" + _WHO + r"\s+(?:skin(?:\s+(?:tone|colou?r))?\s+)?(?:to\s+|into\s+)?"
                   r"(?:be\s+)?(?:a\s+|an\s+)?(?P<x>[a-z' ,]+?)(?:\s+skin(?:\s+(?:tone|colou?r))?)?")
_SKIN_OWN = re.compile(r"(?:reset|go\s+back\s+to|use)\s+" + _WHO + r"\s+(?:own\s+|usual\s+|normal\s+|original\s+)?skin(?:\s+(?:tone|colou?r))?")
_ORB = re.compile(r"(?P<on>(?:hold|pick\s+up|take)\s+(?:up\s+)?(?:the|your|an|a)\s+(?:glowing\s+)?orb)"
                  r"|(?P<off>put\s+(?:the|your)\s+orb\s+(?:away|down)|put\s+(?:away|down)\s+(?:the|your)\s+orb|(?:drop|lose)\s+(?:the|your)\s+orb)")
_ANSWER = re.compile(r"(?P<y>yes\s+)?change\s+(?:the|your)\s+look|(?P<n>keep\s+(?:the|this|your)\s+look)")


def _bare(s: str) -> str:
    s = re.sub(r"^(?:the|my|a|an|your|any|all\s+the|all)\s+", "", " ".join(s.split()))
    return re.sub(r"\s+(?:again|please|now|for\s+me)$", "", s)


def _choice(o: Option, words: str) -> Optional[str]:
    w = _bare(words.replace("\u2019", "'"))
    if not w:
        return None
    for i, label, names in o.choices:
        if w in (_bare(label.lower()), *map(_bare, names)):
            return i
    return None


def _wear_word(words: str) -> Optional[str]:
    w = _bare(words)
    if w in ("own thing", "own special thing", "your own thing", "your own special thing"):
        return "own"
    got = _choice(_BY_ID["item"], w)
    if got:
        return got
    # "Put on the crown": that animal's own thing, by its name.
    if any(w in (i, name) for i, name in OWN.values()):
        return "own"
    return "atlas" if w in ("something", "something nice", "whatever you like", "something warm") else None


def _tone(words: str) -> Optional[str]:
    """"deep and warm" as "8w", "darker" as "+1"; None: not a skin tone."""
    w = re.sub(r"\s+", " ", re.sub(r"\band\b|,|\btone\b", " ", words)).strip()
    m = re.fullmatch(r"(?:(?:a\s+)?(?:bit|little|touch|shade)\s+|much\s+)?(darker|deeper|lighter|paler|fairer)", w)
    if m:
        return ("+" if m[1] in ("darker", "deeper") else "-") + ("2" if w.startswith("much") else "1")
    m = re.fullmatch(r"(?:(?:a\s+)?(?:bit|little|touch)\s+)?(warmer|cooler)", w)
    if m:
        return m[1][0]
    under = "n"
    for u, n, _k in UNDERTONES:
        if re.search(rf"\b{n}\b", w):
            under, w = u, " ".join(re.sub(rf"\b{n}\b", " ", w).split())
    depth = {d.lower(): i for i, d in enumerate(DEPTHS, 1)}
    depth.update({"lightest": 1, "very pale": 1, "pale": 1, "fair": 2, "olive": 4, "tan": 4, "tanned": 4, "brown": 6, "medium dark": 7,
                  "dark": 8, "very dark": 9, "darkest": 10})
    return f"{depth[w]}{under}" if w in depth else None


def _skin_said(who: str, tone: str) -> Optional[dict]:
    """One person's tone as a body. `who` is the name said, or "" for the face
    on show; "darker" and "warmer" go from the tone it has."""
    face = next((f for f, n in CHARACTERS.items() if n == who), "") if who else shown_face()
    if face not in PEOPLE:
        return {"no_skin": face or "face"}
    if tone[0] in "+-wc" and len(tone) <= 2:
        cur = options()["skin_" + face]
        step, under = (int(cur[:-1]), cur[-1]) if cur != "own" else (_OWN_DEPTH[face], "n")
        tone = f"{max(1, min(10, step + int(tone)))}{under}" if tone[0] in "+-" else f"{step}{tone}"
    return {"skin_" + face: tone}


#: The step nearest to how each was drawn: where "darker" starts from.
_OWN_DEPTH = {"steward": 4, "archivist": 8, "navigator": 6, "breakwater": 8, "keystone": 5, "whiz": 6, "headliner": 4}


def shown_face() -> str:
    """The face both apps wear, or ""."""
    try:
        import jarvis_voices
        return jarvis_voices.appearance_face()
    except Exception:
        return ""


def _switch_named(words: str) -> Optional[str]:
    w = _bare(words.replace("\u2019", "'").replace(".", ""))
    return next((o.id for o in OPTIONS if o.kind == "switch" and w in o.names), None)


def hear(sentence: str) -> Optional[dict]:
    """A whole sentence, as ONE body for handle_post, {"why": true}, or None
    when it is not about any of this. Whole sentences only: "put on some
    music" and "change the background of my slides" are not ours."""
    s = " ".join(str(sentence or "").lower().replace("\u2019", "'").split()).strip(" .!?")
    s = re.sub(r"^(?:(?:please|can\s+you|could\s+you|hey\s+atlas,?|atlas,)\s+)+", "", s)
    s = re.sub(r",?\s+(?:please|thanks|thank\s+you)$", "", s)
    if not s or len(s) > 120:
        return None
    if _RESET.fullmatch(s):
        return {"reset": "default"}
    if _PLAIN.fullmatch(s):
        return {"reset": "plain"}
    if _TRICK.fullmatch(s):
        return {"trick": True}
    if _WHY.fullmatch(s):
        return {"why": True}
    m = _ORB.fullmatch(s)
    if m:
        return {"orb": bool(m["on"])}
    m = _SKIN_OWN.fullmatch(s)
    if m and ("own" in s or "usual" in s or "normal" in s or "original" in s or s.startswith("reset")):
        return _skin_said(m["who"] or "", "own")
    m = _SKIN.fullmatch(s)
    if m and re.search(r"\bskin\b", s):
        tone = _tone(m["x"])
        if tone:
            return _skin_said(m["who"] or "", tone)
    m = _ANSWER.fullmatch(s)
    if m and _NOW["asked"]:
        return {"answer": not m["n"]}
    m = _AWAY.fullmatch(s)
    if m:
        if m["t"] or m["u"] == "today":
            t = _dt.datetime.fromtimestamp(clock())
            end = (t + _dt.timedelta(days=1)).replace(hour=6, minute=0, second=0, microsecond=0)
            return {"away_minutes": max(1, int((end - t).total_seconds() // 60))}
        if not m["u"] or m["u"] in ("while", "bit"):
            return {"away_minutes": 60}
        n = _NUM.get(m["n"] or "a") or float(m["n"])
        return {"away_minutes": min(7 * 24 * 60, int(n * (60 if m["u"].startswith("h") else 1)))} if n else None
    if _BACK_AGAIN.fullmatch(s):
        return {"away_minutes": 0}
    if _HANG.fullmatch(s):
        return {"hang": True}
    if re.fullmatch(r"stop\s+hanging\s+out|stay\s+in\s+the\s+app", s):
        return {"hang": False}
    m = _CORNER.fullmatch(s)
    if m and (m["c"] or m["w"]):
        if m["c"]:
            return {"hang_corner": "".join(p[0] for p in m["c"].split())}
        return {"hang_where": "corner" if m["w"] == "corner" else "edges"}
    if _WANDER.fullmatch(s):
        return {"hang_where": "wander"}
    m = _ROAM.fullmatch(s)
    if m:
        return {"roam": next(k for k in ("often", "never", "helps") if m[k])}
    m = _MOVE.fullmatch(s)
    if m:
        return {"movement": "gentle" if m["less"] or m["not"] else "full"}
    m = _HELPERS.fullmatch(s)
    if m:
        return {"helpers": {"no": "0", "zero": "0", "one": "1", "two": "2", "three": "3"}.get(m["n"], m["n"])}
    m = _HELPER_KIND.fullmatch(s)
    if m:
        got = _choice(_BY_ID["helper_kind"], m["x"] or m["y"])
        if got:
            return {"helper_kind": got}
    m = _BDAY.fullmatch(s)
    if m:
        month, day = _MONTHS.get(m["m1"] or m["m2"]), int(m["d1"] or m["d2"])
        value = f"{month:02d}-{day:02d}" if month else ""
        return {"birthday": value} if value and valid(_BY_ID["birthday"], value) else None
    m = _CHOOSE.fullmatch(s)
    if m:
        x = m["x"]
        if "and" in x or x == "look":
            return {"both": "atlas"}
        return {"place" if x in ("background", "place", "scene") else "item": "atlas"}
    if re.fullmatch(r"go\s+(?:back\s+)?to\s+your\s+(?:own\s+)?home", s):
        return {"place": "home"}
    if _PLACE_NONE.fullmatch(s):
        return {"place": "none"}
    if _PLACE_ANY.fullmatch(s):
        return {"place": "next"}
    m = _PLACE_TO.fullmatch(s)
    if m:
        got = _choice(_BY_ID["place"], m["x"] or m["y"] or m["z"])
        if got:
            return {"place": got}
    m = _WEAR_ON.fullmatch(s)
    if m:
        got = _wear_word(m["x"] or m["y"] or m["z"] or m["w"])
        if got:
            return {"item": got}
    m = _ONOFF.fullmatch(s)
    if m:
        verb = re.sub(r"\s+", " ", m["c"] or "")
        key = _switch_named(m["x"] or m["y"] or m["z"])
        # "Show Easter" is a question about the day; "turn off Easter" is ours.
        bare_day = verb and key and key.startswith("hol_") and not re.search(r"(look|theme|decorations)$", _bare(m["z"]))
        if key and not bare_day:
            return {key: (m["a"] or m["b"]) == "on" if not verb else verb in ("enable", "show", "bring back")}
    m = _WEAR_OFF.fullmatch(s)
    if m:
        w = _bare(m["x"] or m["y"])
        if w in ("hat", "outfit", "clothes", "costume", "everything", "cap", "crown", "that") and "off" in s.split() \
                or w in ("hat", "outfit", "costume") or _wear_word(w) not in (None, "none", "atlas"):
            return {"item": "none"}
    # "Set <option> to <choice>", for every choice there is.
    m = re.fullmatch(r"(?:set|change|switch|put)\s+(.+?)\s+to\s+(.+)", s)
    if m:
        for o in OPTIONS:
            if o.kind == "choice" and _bare(m[1]) in (o.label.lower(), *o.names):
                got = _choice(o, m[2])
                if got:
                    return {o.id: got}
    return None


def label_of(key: str, value) -> str:
    """"Wearing: Beanie" - for the receipt a change by asking leaves."""
    o = _BY_ID.get(key)
    return f"{o.label}: {_label(o, value)}" if o and valid(o, value) else str(key)


def act(body: dict) -> tuple:
    """hear()'s answer, done. The three shapes POST does not take: "next" (a
    place nobody named: the one after the one showing), "both", and "no_skin"
    (a skin tone asked of a face that has none)."""
    if body == {"why": True}:
        n = now()
        v = options()
        o, w = _BY_ID["place"], _BY_ID["item"]
        if n["holiday"]:
            return 200, {"ok": True, "changed": False, "said": f"It's {HOLIDAYS[n['holiday']][0]}, so I dressed up."}
        got = pick(context(v), v)
        why = (got["place"][1] if v["place"] == "atlas" else "") or (got["item"][1] if v["item"] == "atlas" else "")
        return 200, {"ok": True, "changed": False,
                     "said": f"Wearing: {_label(w, n['item']).lower()}. Place: {_label(o, n['place']).lower()}. "
                             + (f"I picked that because {why}." if why else "You picked that."
                                if "atlas" not in (v["place"], v["item"]) else "Nothing special is going on, so I'm at home.")}
    if "no_skin" in body:
        return 200, {"ok": True, "changed": False, "said":
                     f"The {CHARACTERS[body['no_skin']]} has no skin to change. " * (body["no_skin"] in CHARACTERS)
                     + "Skin tones are for the " + ", ".join(CHARACTERS[f] for f in PEOPLE[:-1])
                     + f" and {CHARACTERS[PEOPLE[-1]]}. Pick one of them first, or name them."}
    if body == {"place": "next"}:
        ids = [i for i in PLACES if i not in ("none", "atlas")]
        cur = options()["place"]
        body = {"place": ids[(ids.index(cur) + 1) % len(ids)] if cur in ids else "home"}
    if body == {"both": "atlas"}:
        set_option("place", "atlas")
        code, out = set_option("item", "atlas")
        return code, {**out, "said": "I'll pick the place and what to wear.", "changed": True} if out.get("ok") else out
    day = now()["holiday"]
    if body == {"item": "none"} and day and options()["item"] in ("none", "atlas"):
        # What it wears today came with the holiday, not from "Wearing".
        set_option("item", "none")
        code, out = set_option(f"hol_{day}", False)
        name = HOLIDAYS[day][0]
        return code, {**out, "said": f"Took it off. The {name} look is off now; say \"turn on the {name} look\" "
                                     "to have it back."} if out.get("ok") else out
    return handle_post(body)
