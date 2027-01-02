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
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import jarvis_safe_file as SF

PATH = "/api/face-extras"
TITLE = "Face studio"
INTRO = ("Dress the face, give it a place, and say how free it is to move. Everything here can be "
         "changed or removed by asking too: \"put on a beanie\", \"take off the hat\", "
         "\"change the background to the beach\", \"hang out on my screen\", \"go away for an hour\".")
NOTE = ("Kept on your PC and shared with your phone. Each face keeps its own clothes, colors and movement. "
        "Nothing here asks first: it only changes how the "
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

#: The animals that hold an orb and can put it away (the owner, 2026-12-24:
#: "there are no orb settings for the animals compared to the new
#: characters"). The monkey's is its banana and the robot has none, so
#: neither is here. Both apps keep this list too (ORB_ANIMALS in faces.html,
#: OrbAway.kt), held to it by test_face_extras.
ORB_ANIMALS = ("redpanda", "pygmyowl", "seaotter", "cat", "penguin", "axolotl", "dragon")
#: The move of each that plays with the orb (counted from 0 in MOVES): the orb
#: comes out for it even when it is put away.
ORB_MOVES = {"redpanda": 1, "seaotter": 1, "cat": 2, "penguin": 3, "axolotl": 3, "dragon": 2}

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

#: Every face's own moves, in the order both apps keep them (`tricks` in
#: critter-*.js, held to them by test_face_extras): (what it does, the words
#: that ask for it). Words with a "~" in front only count with "do" or "show
#: me", since on their own they could mean something else ("scan the room").
MOVES = {
    "redpanda": (("Hug its tail", ("hug tail", "~hug")), ("Toss the orb", ("toss orb", "~toss"))),
    "pygmyowl": (("Look right round", ("look right round", "look all way round", "turn head right round")), ("Little hop", ("hop", "little hop"))),
    "seaotter": (("Roll over", ("roll over", "~roll")), ("Juggle the pebble", ("juggle pebble", "juggle"))),
    "monkey": (("Sniff the banana", ("sniff banana",)), ("Twirl the banana", ("twirl banana", "~twirl"))),
    "robot": (("Wave", ("wave", "wave at me")), ("Polish its visor", ("polish visor", "~polish"))),
    "cat": (("Wash", ("~wash", "wash face")), ("Knead", ("knead", "make biscuits")), ("Bat the orb", ("bat orb",)), ("Tail question", ("~tail question",)),
            ("Slow blink", ("slow blink", "blink slowly")), ("Pounce", ("pounce",)), ("Loaf", ("loaf",))),
    "penguin": (("Waddle", ("waddle",)), ("Flap and hop", ("flap and hop", "flap wings", "flap")), ("Shake dry", ("shake dry", "shake yourself dry")),
                ("Rock the egg", ("rock egg",)), ("Bow", ("bow", "take bow", "give bow")), ("Belly slide", ("belly slide", "slide on belly")),
                ("Slow turn", ("slow turn", "turn slowly"))),
    "axolotl": (("Gill flutter", ("gill flutter", "flutter gills")), ("Wave", ("wave", "wave at me")), ("Wriggle", ("wriggle",)),
                ("Bubble", ("blow bubble", "~bubble")), ("Peek", ("~peek",)), ("Loop the loop", ("loop loop", "do loop")), ("Swim a lap", ("swim lap",))),
    "dragon": (("Stretch wings", ("stretch wings", "spread wings")), ("Puff a ring", ("puff ring", "puff smoke ring", "blow smoke ring")),
               ("Guard the orb", ("guard orb",)), ("Sneeze", ("sneeze",)), ("Wing shrug", ("wing shrug", "shrug wings", "shrug")), ("Fly", ("~fly", "~flight")),
               ("Chase its tail", ("chase tail",))),
    "steward": (("Checks the hour", ("check hour", "check watch", "look at watch", "check pocket watch")), ("Gives a small bow", ("bow", "take bow", "give bow", "small bow")),
                ("Straightens a cuff", ("straighten cuff", "straighten cuffs", "fix cuffs", "adjust cuffs"))),
    "archivist": (("Opens the record", ("open record", "open book")), ("Finds the line", ("find line", "~line")),
                  ("Looks over the glasses", ("look over glasses", "look at me over glasses"))),
    "navigator": (("Charts the whole sky", ("chart whole sky", "chart sky", "~chart")), ("Watches the horizon", ("watch horizon", "~horizon")),
                  ("Turns the rings", ("turn rings", "~rings"))),
    "oracle": (("Turns its stones", ("turn stones", "~stones")), ("Weighs two answers", ("weigh two answers", "weigh answers")),
               ("Settles its weight", ("settle weight",))),
    "prism": (("Unfolds its ring", ("unfold ring", "unfold")), ("Sends light through", ("send light through", "~light")),
              ("Lines up its facets", ("line up facets", "align facets"))),
    "knight": (("Raises the shield", ("raise shield", "shield up", "~shield")), ("Salutes", ("salute", "salute me", "give salute")),
               ("Checks the hall", ("check hall",))),
    "breakwater": (("Draws an arc", ("draw arc", "~arc", "make lightning", "~lightning")), ("Grounds the bolt", ("ground bolt", "~bolt")),
                   ("Braces for it", ("brace", "brace for it"))),
    "keystone": (("Lifts the stones", ("lift stones", "lift rocks", "~lift")), ("Turns down into up", ("turn down into up", "turn gravity over", "flip gravity")),
                 ("Lets them fall", ("let them fall", "drop stones", "slam stones", "~slam"))),
    "diver": (("Raises the lantern", ("raise lantern", "hold up lantern", "~lantern")), ("Taps the glass", ("tap glass", "knock on glass")),
              ("Lets go some air", ("let go some air", "let out some air", "blow bubbles", "~bubbles"))),
    "whiz": (("Scans the room", ("~scan room", "~scan")), ("Has an idea", ("have idea", "~idea", "eureka")), ("Gives it a tap", ("give it tap", "~tap", "~tinker"))),
    "moonherald": (("Goes through its phases", ("go through phases", "~phases", "show me phases")), ("Lights its robe", ("light robe", "light up robe", "~stars")),
                   ("Turns the crescent", ("turn crescent", "~crescent"))),
    "rainmaker": (("Opens the umbrella", ("open umbrella", "~umbrella")), ("Has a small storm", ("have storm", "have small storm", "make it storm", "~storm")),
                  ("Clears right up", ("clear up", "clear right up"))),
    "headliner": (("Takes a solo", ("take solo", "play solo", "guitar solo", "~solo")), ("One big chord", ("one big chord", "play chord", "play big chord", "~chord")),
                  ("Shakes the crest", ("shake crest", "shake hair", "headbang"))),
    "olympian": (("Raises the fire", ("raise fire", "~fire")), ("Grounds the staff", ("ground staff", "strike staff", "bang staff", "~staff")),
                 ("Shows its mending", ("show mending", "~mending"))),
    "vanguard": (("Reads the room", ("~read room",)), ("Opens its ring", ("open ring", "~ring")), ("Spins its ring", ("spin ring", "~spin"))),
}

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
    ("person", "The orb and skin", "An orb to hold, and a skin tone for the seven people."),
    ("day", "Follow the day and weather", "The outfit and the place change by themselves with the time of day and your weather, a few times a day at most."),
    ("music", "Moving to your music", "The fifteen characters tap, play or dance to whatever you put on, each in its own way. "
     "With no music playing it does nothing. It rests for an approval, an error, sleep, a video you watch together and battery saver."),
    ("choose", "When Atlas chooses", "What it may go by when you pick \"Let Atlas choose\"."),
    ("holidays", "Holidays", "One special look for the day itself, the same on every animal. On unless you turn it off."),
    ("hang", "Hang out on my screen", "The face, or a small helper, keeps you company even when there is no work."),
    ("moves", "Freedom to move", "How much the face moves, and how far it may leave its own spot inside the app."),
    ("helpers", "Mini agents and little helpers",
     "Mini agents do real work on a job you gave them. Little helpers only keep the face company."),
    ("touches", "Small touches", "Little extras. Turn off any you do not want."),
    ("emoji", "Emojis in chats", "Each emoji means one thing. None on anything serious, and none is ever read aloud."),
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


#: How far following goes, for what it wears and where it is, each by itself.
_FOLLOW_HOW = (("unless", "Follows, unless I picked one", ("unless i picked one", "unless i pick one", "follow", "follows", "yes", "on")),
               ("over", "Follows, even over my pick", ("even over my pick", "over my pick", "always")),
               ("no", "Stays as it is", ("stays as it is", "stay as it is", "no", "off", "never", "leave it alone")))

OPTIONS = (
    Option("item", "look", "Wearing", "Fitted to each animal in 3D. Every animal also has one thing only it can wear. Each face keeps its own.",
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
    Option("orb_animals", "person", "Hold a glowing orb",
           "In the color of what Atlas is doing. Off, it is put away, and only comes out for a trick that plays with it.",
           "switch", True, (), ("animals orb", "animal orb", "animals holding their orb"),
           ("the animals hold their orb now", "the animals' orb is put away"), faces=ORB_ANIMALS),
    *(_skin(f) for f in PEOPLE),

    Option("follow", "day", "Follow the day and weather",
           "A scarf when it is cold, a meadow in the morning, a quiet night scene late. Your own look is back when you turn it off. "
           "The weather counts only while it is on under the sun, moon and weather.",
           "switch", True, (), ("follow the day and weather", "following the day and weather", "follow the weather", "following the weather",
                                 "day and weather", "the day and weather look", "day and weather looks", "weather outfits", "weather looks",
                                 "dressing for the weather", "following the day", "following the time of day"),
           ("I'll follow the day and weather now", "I've stopped following the day and weather, and your own look is back")),
    Option("follow_item", "day", "What it wears", "", "choice", "unless", _FOLLOW_HOW,
           ("outfit and the weather", "weather outfit", "what follows the weather to wear")),
    Option("follow_place", "day", "Where it is", "", "choice", "unless", _FOLLOW_HOW,
           ("place and the weather", "weather place", "weather background")),
    # Moving to music (the owner, 2026-12-24: "make it a toggle that is
    # defaulted to on"; on the phone he picked "Phone's own sound"). One switch
    # for each device, because each hears only itself. Neither opens a
    # microphone (the PC's music.rs, the phone's MusicEar.kt).
    Option("music_pc", "music", "Move to music on the PC",
           "Follows the beat of the sound this PC plays. The microphone stays off, and nothing is recorded, saved or sent.",
           "switch", True, (), ("moving to music on the pc", "dancing on the pc", "music moves on the pc"),
           ("I'll move to the music your PC plays", "I won't move to music on the PC any more"), faces=tuple(CHARACTERS)),
    Option("music_phone", "music", "Move to music on the phone",
           "Follows the beat of the sound the phone plays, in headphones too. Android puts this under the microphone permission "
           "Atlas already has for voice, but the microphone is never opened, and nothing is recorded, saved or sent. "
           "Some protected songs read as silent, and then nothing moves.",
           "switch", True, (), ("moving to music on the phone", "dancing on the phone", "music moves on the phone"),
           ("I'll move to the music your phone plays", "I won't move to music on the phone any more"), faces=tuple(CHARACTERS)),
    Option("music_do", "music", "When music plays", "Left to Atlas, a lively song is danced to and a calm one is played along with or tapped.",
           "choice", "atlas", (("atlas", "Let Atlas choose", ("atlas", "you choose", "whatever you like", "anything", "everything", "all of them", "a mix")),
                               ("tap", "Tap along", ("tap", "tapping", "just tap", "tap your foot", "foot tapping", "tapping your foot", "nod along")),
                               ("play", "Play along", ("play", "playing", "playing along", "play an instrument", "instruments", "your instrument")),
                               ("dance", "Dance", ("dancing", "always dance"))),
           ("music moves", "how you move to music", "what you do to music", "how you dance", "dance style", "dancing style", "music style"),
           faces=tuple(CHARACTERS)),
    Option("music_late", "music", "Music timing", "Wireless headphones and speakers play a little late. If it moves too early, let it wait.",
           "choice", "none", (("none", "On the beat", ("on the beat", "not late", "none", "normal", "no delay")), ("little", "Wait a little", ("a little", "a little later", "later")),
                              ("more", "Wait more", ("more", "a lot", "a lot later", "much later"))),
           ("music timing", "dance timing", "beat timing", "beat delay", "music delay", "dancing delay"), faces=tuple(CHARACTERS)),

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
           "Full. An approval, an error, sleep, calm motion and \"Keep the animal still\" are as quiet on both. Each face keeps its own.",
           "choice", "full", (("full", "Full", ("full", "more", "normal", "lively")),
                              ("gentle", "Gentle", ("gentle", "gently", "less", "half", "softer"))),
           ("movement", "body movement", "the movement", "how much you move", "how much the face moves")),
    # (What it reacts to and what it never does: jarvis_chat_react.py.)
    Option("chat_react", "moves", "React to what you talk about",
           "A small laugh at a joke, a cheer for your good news, a softer look on a hard day. It goes by Atlas's own answers "
           "and keeps nothing. In anything serious the face stays calm.",
           "switch", True, (), ("reacting to our chats", "chat reactions", "reactions to our chats", "conversation reactions",
                                "react to what you talk about", "react to what i talk about", "reacting to what i say"),
           ("I'll react to our chats", "I'll keep a calm face while we talk")),
    Option("chat_small", "moves", "Keep those reactions small", "Only the face moves, and less. The hands stay where they are.",
           "switch", False, (), ("small chat reactions", "softer chat reactions", "smaller chat reactions", "keep those reactions small"),
           ("I'll keep my reactions to our chats small", "I'll react to our chats in full again")),
    Option("roam", "moves", "Leaving its spot", "Never during an approval, an error or anything serious.",
           "choice", "helps", (("never", "Stays put", ("stay put", "never")), ("helps", "Leaves when it helps", ("when it helps",)),
                               ("often", "Roams freely", ("freely", "often", "whenever you want")))),
    Option("move_ui", "moves", "Brings things to you",
           "It may walk over and point out a card or a button that needs you. It never presses anything.",
           "switch", True, (), ("bringing things to me", "pointing things out", "moving things"),
           ("I'll point things out", "I'll leave the screen alone")),

    Option("agents", "helpers", "Mini agents at work",
           "While mini agents work on your job, each one stands in front of the face and shows what it is really doing. "
           "Calm keeps them still.",
           "choice", "full", (("full", "Lively", ("lively", "on", "full", "moving")),
                              ("gentle", "Calm", ("calm", "calmer", "gentle", "still", "quiet")),
                              ("off", "Off", ("off", "none", "hidden"))),
           ("mini agents at work", "mini agents", "mini agent visuals", "mini agent pictures")),
    Option("helpers", "helpers", "Little helpers", "Company beside the face while Atlas works. They stand aside for mini agents.",
           "choice", "0",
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

    # (The rules for all four: jarvis_emoji.py.)
    Option("emoji_marks", "emoji", "Atlas marks your messages",
           "A party popper for good news, a laughing face for something funny, a smile for a thank-you, a light bulb for an idea.",
           "switch", True, (), ("emoji marks", "emoji on my messages", "emojis on my messages", "marking my messages"),
           ("I'll mark your messages with an emoji when it means something", "I won't mark your messages any more")),
    Option("emoji_replies", "emoji", "Emojis in Atlas's replies", "Typed answers only.",
           "choice", "few", (("off", "None", ("off", "none", "no", "never")), ("few", "One now and then", ("few", "a few", "some", "one", "fewer", "less")),
                             ("more", "A few more", ("more", "lots", "a lot"))),
           ("emojis in replies", "emojis in your replies", "emoji replies", "reply emojis")),
    Option("emoji_react", "emoji", "React to Atlas's answers",
           "A small row of emoji under an answer. A reaction is never a yes to anything.",
           "switch", True, (), ("emoji reactions", "emoji buttons", "reaction buttons", "emoji reaction buttons"),
           ("you can react to my answers with an emoji", "the reaction buttons are off")),
    Option("emoji_notice", "emoji", "Atlas notices your reaction",
           "Your next message's answer takes it into account. Nothing is saved.",
           "switch", True, (), ("noticing my reactions", "noticing my emoji reactions"),
           ("I'll notice your reactions", "I'll leave your reactions alone")),
)
_BY_ID = {o.id: o for o in OPTIONS}
#: Moving to music with no device named: the one being talked from.
MUSIC_NAMES = ("moving to music", "moving to my music", "moving to the music", "moving with the music", "dancing", "dancing to music", "dancing to my music",
               "dancing to the music", "music dancing", "music reactions", "music movement", "move to music", "dance to music", "dance mode")
DEFAULTS = {o.id: o.default for o in OPTIONS}
_DAYS_IN = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

# ---------------------------------------------------------------- the store --

_LOCK = threading.RLock()
#: Not options: what is going on now, kept in memory only.
_NOW: dict = {"work": "", "work_at": 0.0, "trick": 0, "trick_at": 0.0, "move": -1, "shown": None, "asked": None, "no": None, "look": {}}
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
        d = SF.read_json(settings_path())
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


#: Each face keeps its own of these (the owner, 2027-01-02: "each face keeps
#: its own clothes, colors and movement"); every other option is one for all.
PER_FACE = ("item", "movement")
#: The state colors that are how a card or a fault is noticed: one set for
#: every face, never swapped with it.
GUARDED = ("approval", "error")


def options(face: Optional[str] = None) -> dict:
    """Every option's value: what is stored if it is sound, else its default.
    `face`: whose PER_FACE values (None: the face on show, "": the shared ones,
    which a face starts from until it has its own - so today's values carry
    over to every face)."""
    got = _doc().get("values")
    got = got if isinstance(got, dict) else {}
    v = {o.id: got[o.id] if o.id in got and valid(o, got[o.id]) else o.default for o in OPTIONS}
    face = shown_face() if face is None else face
    if face:
        v.update(_per_face().get(face, {}))
    return v


def _per_face() -> dict:
    """{face: {"item": ..., "movement": ...}}, only what is sound."""
    got = _doc().get("faces")
    got = got if isinstance(got, dict) else {}
    return {f: {k: x for k, x in kept.items() if k in PER_FACE and valid(_BY_ID[k], x)}
            for f, kept in got.items() if isinstance(kept, dict)}


# ------------------------------------------------------- each face's colors --
#
# appearance.json (the server's) holds the colors of the face ON SHOW, so both
# apps keep reading one document. The others' are kept here and swapped in when
# the face changes. GUARDED never moves.

def personal(bindings) -> dict:
    """The colors a face keeps as its own: all but the guarded two."""
    return {k: v for k, v in (bindings or {}).items() if k not in GUARDED}


def _color_store() -> dict:
    got = _doc().get("colors")
    got = got if isinstance(got, dict) else {}
    faces = got.get("faces")
    out = {"faces": {f: b for f, b in faces.items() if isinstance(b, dict)} if isinstance(faces, dict) else {}}
    if isinstance(got.get("base"), dict):
        out["base"] = got["base"]          # what a face with none of its own starts from
    return out


def colors_of(face: str, current) -> dict:
    """The kept colors of a face that is not on show. `current`: the document's
    bindings now, the starting point when nothing has been kept yet."""
    s = _color_store()
    return dict(s["faces"].get(face, s.get("base", personal(current))))


def keep_colors(face: str, bindings, current) -> None:
    """Keep `bindings` as `face`'s own ("": the starting point)."""
    with _LOCK:
        s = _color_store()
        s.setdefault("base", personal(current))
        if face:
            s["faces"][face] = personal(bindings)
        else:
            s["base"] = personal(bindings)
        _write(colors=s)


def swap_on_save(old: dict, body: dict, save) -> tuple:
    """One save of the appearance document, through `save` (the server's own),
    with each face's colors kept apart: `old` is the document before it."""
    with _LOCK:
        if not isinstance(body, dict) or not isinstance(old, dict) or old.get("error") or old.get("available") is False:
            return save(body)
        old_face = old.get("face") if isinstance(old.get("face"), str) else ""
        current = old.get("bindings") if isinstance(old.get("bindings"), dict) else {}
        new_face = old_face
        if "face" in body and (body["face"] is None or isinstance(body["face"], str)):
            new_face = body["face"] or ""
        asked = body.get("bindings")
        if "bindings" in body and not isinstance(asked, dict):
            return save(body)                      # the server's own check refuses it
        s = _color_store()
        s.setdefault("base", personal(current))    # today's colors, the first time
        if new_face == old_face:
            wanted = personal(asked) if asked is not None else None
        else:
            if old_face:
                s["faces"][old_face] = personal(current)
            wanted = personal(asked) if asked is not None else None
            # The old face's colors, sent along with the new face, were carried, not chosen.
            if wanted is None or wanted == personal(current):
                wanted = dict(s["faces"].get(new_face, s["base"]))
            body = {**body, "bindings": {**wanted, **{k: v for k, v in (current if asked is None else asked).items()
                                                      if k in GUARDED}}}
        code, out = save(body)
        if code < 400:
            if wanted is not None:
                if new_face:
                    s["faces"][new_face] = wanted
                else:
                    s["base"] = wanted
            try:
                _write(colors=s)
            except Exception:                      # noqa: BLE001 - the save itself went through
                pass
            if new_face != old_face:
                _NOW.update(shown=None, asked=None, no=None, look={})
        return code, out


def wrap_appearance(server) -> bool:
    """Put swap_on_save round the running server's `_appearance_save`, once.
    jarvis_animal.install calls it; False when there is nothing to wrap."""
    save, view = getattr(server, "_appearance_save", None), getattr(server, "_appearance_view", None)
    if not callable(save) or not callable(view) or getattr(save, "_jarvis_faces", False):
        return False

    def _appearance_save(body):
        with _LOCK:                      # read and write as one step
            return swap_on_save(view(), body, save)

    _appearance_save._jarvis_faces = True
    server._appearance_save = _appearance_save
    return True


def away_until() -> float:
    try:
        return max(0.0, float(_doc().get("away_until") or 0.0))
    except (TypeError, ValueError):
        return 0.0


def _write(**parts) -> None:
    with _LOCK:
        d = _doc()
        d.update(parts)
        SF.write_json(settings_path(), d, indent=1)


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
    now = _outside()
    if not now:
        return ""
    if now.get("snow", 0) >= 0.2:
        return "snow"
    if now.get("rain", 0) >= 0.2:
        return "rain"
    return "clear" if now.get("cloud", 0) < 0.35 and now.get("fog", 0) < 0.2 else ""


# ----------------------------------------------- follow the day and weather --
#
# The owner, 2026-12-24, of three offers ("the face's outfit and place could
# follow the time of day and your weather, like a scarf when it's cold. It
# would start off, with a switch"): "All of them". Then, the same evening, on
# features one can do without: "can we integrate them being default as on
# (especially the visual)". So it starts on, and it can only fill in what the
# owner has not picked. The weather joins in only where they already switched
# the sky's weather on: this never turns that on.
#
# It is not a second "Let Atlas choose": it is the switch for somebody who
# picked nothing, or who wants their own pick back afterwards. What the owner
# picked (`item`, `place`) is never written over; following only decides what
# SHOWS, so turning it off shows the pick again. Every reading is one the
# sky already makes (jarvis_sky.outside): nothing here asks for the weather.

#: What each hour and each weather wears and where it goes; "" leaves that part
#: to the next thing down: the hour, then the owner's own pick.
FOLLOW = {
    "weather": {"storm": ("seawall", "scarf", "it's pouring in your town"), "rain": ("rain", "scarf", "it's raining in your town"),
                "snow": ("snow", "beanie", "it's snowing in your town"), "fog": ("bamboo", "", "it's foggy in your town"),
                "clear": ("meadow", "", "the sky is clear in your town")},
    "air": {"freezing": ("", "beanie", "it's freezing in your town"), "cold": ("", "scarf", "it's cold in your town"),
            "hot": ("waterfall", "", "it's hot in your town"), "wind": ("", "scarf", "it's windy in your town")},
    "hour": {"morning": ("meadow", "", "it's morning"), "day": ("home", "", ""), "evening": ("beach", "", "it's evening"),
             "night": ("oldtree", "", "it's late")},
}
#: Celsius. A scarf from 8 down (46 F), a beanie from 0 (32 F), somewhere cool from 30 (86 F).
COLD_C, FREEZING_C, HOT_C = 8.0, 0.0, 30.0
#: When each part of the day starts; the phone keeps the same four (FaceExtras.kt).
HOURS = (("night", 0), ("morning", 6), ("day", 11), ("evening", 17), ("night", 21))
#: Once a thing changed it stays at least this long, so showers that come and
#: go do not have the face changing clothes all afternoon.
FOLLOW_KEEP_S = 90 * 60


def part_of_day(hour: int) -> str:
    return [name for name, start in HOURS if hour >= start][-1]


def _outside() -> dict:
    """jarvis_sky's last reading, if the owner turned the weather on: {} else."""
    try:
        import jarvis_sky as SK
        return SK.outside(clock) or {}
    except Exception:
        return {}


def _weather_on() -> bool:
    """Whether a source for the weather is switched on at all."""
    try:
        import jarvis_sky as SK
        return SK.load()["weather"] != "off"
    except Exception:
        return False


def _air(w: dict, day: str) -> tuple:
    """(the sky, the air), each a word of FOLLOW or ""."""
    if not w:
        return "", ""
    rain, snow = w.get("rain", 0), w.get("snow", 0)
    light = day in ("morning", "day")       # a clear sky or a hot day is a daytime place; at night the night has its own
    sky = ("snow" if snow >= 0.2 else "storm" if rain >= 0.75 else "rain" if rain >= 0.2 else "fog" if w.get("fog", 0) > 0.3
           else "clear" if light and w.get("cloud", 0) < 0.35 else "")
    t = w.get("temp_c")
    air = ("freezing" if t <= FREEZING_C else "cold" if t <= COLD_C else "hot" if t >= HOT_C and light else "") if t is not None else ""
    return sky, air or ("wind" if w.get("wind", 0) >= 0.5 and (t is None or t < 18) else "")


def follow_wants(v: dict) -> dict:
    """What the hour and the weather say right now: {"place": (id, why),
    "item": (id, why)}, a part left out when nothing speaks for it."""
    day = part_of_day(_dt.datetime.fromtimestamp(clock()).hour)
    sky, air = _air(_outside() if v["by_weather"] else {}, day)
    out: dict = {}
    # Freezing beats a shower for what is worn; the sky decides the place.
    for kind, word in (("air", air if air == "freezing" and sky != "snow" else ""), ("weather", sky), ("air", air), ("hour", day if v["by_hour"] else "")):
        place, item, why = FOLLOW[kind].get(word, ("", "", ""))
        if place:
            out.setdefault("place", (place, why))
        if item:
            out.setdefault("item", (item, why))
    return out


def follows(v: dict, part: str) -> bool:
    """Whether `part` ("item" or "place") follows the day and weather."""
    how = v["follow_" + part]
    return bool(v["follow"]) and (how == "over" or how == "unless" and v[part] in ("none", "atlas"))


def _steady(part: str, want: tuple) -> tuple:
    """`want`, or what it shows still if the outfit or the place changed less
    than FOLLOW_KEEP_S ago. The two change together or wait together. The
    reason is said only while it is true. The first weather after there was
    none (the PC just started, or it was just turned on) shows at once."""
    t, known = clock(), bool(_outside())
    with _LOCK:
        look = _NOW["look"]
        had, since = look.get(part), t - look.get("at", 0.0)
        # (Under 2 seconds: the other part, changed in this same answer.)
        if had is None or want[0] == had[0] or known and not had[1] or not 2 <= since < FOLLOW_KEEP_S:
            if had is None or want[0] != had[0]:
                look["at"] = t
            look[part] = (want[0], known)
            return want
        return had[0], ""


def _part(part: str, v: dict, chosen: tuple, wants: dict) -> tuple:
    """(id, why) for one part. `chosen`: what "Let Atlas choose" says. With
    both on, a birthday and the work it is doing come before the weather
    ("What counts most" can put the weather before the work)."""
    mine = chosen if v[part] == "atlas" else (v[part], "")
    if not follows(v, part):
        return mine
    if v[part] == "atlas":
        by_sky = part in wants and wants[part][1] not in {rule[2] for rule in FOLLOW["hour"].values()}
        kinds = ("day",) if v["first"] == "weather" and by_sky else ("day", "work")
        if chosen[1] in {rule[2] for k in kinds for rule in RULES[k].values()}:
            return mine
        mine = ("own" if part == "item" else "home", "")
    return _steady(part, wants.get(part, mine))


def by_the_clock(v: dict) -> dict:
    """{"morning": [place, item], ...} for a phone that cannot reach the PC: the
    hour alone, since what it last heard of the weather goes stale. {} while
    nothing follows."""
    if not any(follows(v, p) for p in ("item", "place")):
        return {}
    place = "home" if v["place"] == "atlas" else v["place"]
    item = "own" if v["item"] == "atlas" else v["item"]
    return {day: [rule[0] if v["by_hour"] and follows(v, "place") else place, item] for day, rule in FOLLOW["hour"].items()}


def _shown_values(v: dict) -> dict:
    """The options as the faces read them: a part that follows is one Atlas
    chooses, so a holiday dresses it as it does with "Let Atlas choose"."""
    return {**v, **{p: "atlas" for p in ("item", "place") if follows(v, p)}}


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
    auto = {p for p in ("place", "item") if v[p] == "atlas" or follows(v, p)}
    wants = follow_wants(v) if any(follows(v, p) for p in auto) else {}
    shows = {p: _part(p, v, got[p], wants) for p in ("place", "item")}
    place, item = shows["place"][0], shows["item"][0]
    # What it put on for the weather is the thing to explain; else the place.
    why = (shows["item"][1] if follows(v, "item") else "") or shows["place"][1] or shows["item"][1]
    out = {"place": place, "item": item, "why": why, "holiday": holiday(_dt.date.fromtimestamp(clock()), v)}
    if v["ask_first"] and auto:
        want = (place, item)
        with _LOCK:
            shown = _NOW["shown"] or tuple((("home" if p == "place" else "own") if v[p] == "atlas" else v[p]) if p in auto else shows[p][0] for p in ("place", "item"))
            # A part the owner picks themselves is never held back.
            shown = (shown[0] if "place" in auto else place, shown[1] if "item" in auto else item)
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
        if _NOW["move"] >= 0:
            trick["move"] = _NOW["move"]            # one asked for by name; without it, the next in turn
    clocked = by_the_clock(v)
    return {"v": _shown_values(v), "now": now(v), **({"clock": clocked} if clocked else {}), "coming": coming(_dt.date.fromtimestamp(clock()), v),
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


def _own_pick(v: dict, key: str, value) -> dict:
    """What else changes when the owner picks an outfit or a place while the
    face follows the day and weather: a thing they picked just now always
    wins, and "Nothing" when nothing was picked means leave that part alone."""
    how = f"follow_{key}"
    if key not in ("item", "place") or not v["follow"]:
        return {}
    if value == "none":
        return {how: "no"} if v[key] == "none" and follows(v, key) else {}
    if value == "atlas":
        return {how: "unless"} if v[how] == "no" else {}
    return {how: "unless"} if v[how] == "over" else {}


_PART = {"item": "outfit", "place": "background"}


def _pick_said(v: dict, key: str, value, followed: dict) -> str:
    """The end of the answer to such a pick: whether it still follows."""
    if key not in _PART or not v["follow"] or not (followed[key] or follows(v, key)):
        return ""
    if value not in ("none", "atlas"):
        return " It stays, whatever the weather."
    return " It follows the day and weather again." if follows(v, key) and value == "none" else "" if value == "atlas" else (
        f" I'll leave it like that, whatever the weather. Say \"let your {_PART[key]} follow the weather\" to start again.")


def follow_said(v: dict) -> str:
    """What following does as it is set now: said when it changes, and when asked."""
    if not v["follow"]:
        return "I'm not following the day and weather. Say \"follow the day and weather\" and I will."
    on = [p for p in ("item", "place") if follows(v, p)]
    kept = [p for p in ("item", "place") if p not in on and v["follow_" + p] != "no"]
    if not on:
        return ("I'm set to follow the day and weather, but you picked " + ("both the outfit and the background" if len(kept) == 2 else f"the {_PART[kept[0]]}" if kept else "to leave both alone")
                + ", so nothing changes. Say \"let your outfit follow the weather too\" to hand it over.")
    said = f"My {' and '.join(_PART[p] for p in on)} {'follow' if len(on) == 2 else 'follows'} the day and weather now."
    if kept:
        said += f" The {_PART[kept[0]]} you picked stays. Say \"let your {_PART[kept[0]]} follow the weather too\" to change that."
    if not v["by_weather"] or not _weather_on():
        said += (" The weather is not counted, so I go by the time of day." if _weather_on() else
                 " The weather is off, so I go by the time of day. Say \"turn on the weather\" to add it.")
    return said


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
    if o.id == "agents":
        return {"off": "Mini agents are hidden now. They still work when you ask for them.",
                "gentle": "Mini agents stand still now, and still show what they are doing."}.get(
                    value, "You'll see mini agents at work in front of me.")
    if o.id == "music_do":
        return {"atlas": "I'll choose: tap, play or dance, whichever suits the song.", "tap": "I'll just tap along to music.",
                "play": "I'll play along with music.", "dance": "I'll dance to music."}[value]
    if o.id == "music_late":
        return {"none": "I'll move right on the beat I hear.", "little": "I'll wait a little for the sound.",
                "more": "I'll wait longer for the sound, as long as I can."}[value]
    if o.id == "place":
        return {"none": "Nothing behind me now.", "atlas": "I'll pick the place.", "home": "Home it is."}.get(
            value, f"Off to {_label(o, value).lower()}." if value in ("space", "aurora", "bamboo", "puddles")
            or _label(o, value).startswith("The ") else f"Off to the {_label(o, value).lower()}.")
    return f"{o.label}: {_label(o, value).lower()}."


def _changed_by_hand(*keys) -> None:
    """The owner has found this setting, so Atlas need not ask whether they like
    what it does (jarvis_offers.py)."""
    try:
        import jarvis_offers
        jarvis_offers.changed(keys)
    except Exception:
        pass


def set_option(key, value, face: str = "") -> tuple:
    """ONE option, at once - what POST /api/face-extras and a sentence both
    call. A PER_FACE one is kept for `face`, else for the face on show."""
    o = _BY_ID.get(key) if isinstance(key, str) else None
    if o is None:
        return 400, {"ok": False, "error": f"{str(key)[:40]!r} is not a face option."}
    if not valid(o, value):
        return 400, {"ok": False, "error": f"That is not a choice for {o.label}."}
    target = (face or shown_face()) if key in PER_FACE else ""
    v = options(target if key in PER_FACE else None)
    bad = SF.doubt(settings_path())        # never "already so", or defaults saved, from a failed read
    if bad:
        return 500, {"ok": False, "error": bad}
    also = _own_pick(v, key, value)
    if v[key] == value and not also:
        return 200, {"ok": True, "said": f"{o.label}: already {_label(o, value).lower()}.", "changed": False, "view": view()}
    followed = {p: follows(v, p) for p in ("item", "place")}
    v.update({**also, key: value})
    shared = {**options(""), **also}
    parts = {}
    if target:
        faces = _per_face()
        faces.setdefault(target, {})[key] = value
        parts["faces"] = faces
    else:
        shared[key] = value
    try:
        # Only what differs from the default is kept, so a better default later still reaches it.
        _write(values={k: x for k, x in shared.items() if x != DEFAULTS[k]}, **parts)
        _forget_hidden(key, *also)             # a newer choice beats what was put away
    except Exception as exc:
        return 500, {"ok": False, "error": SF.why(exc)}
    if key in ("place", "item", "by_weather", "by_hour") or key.startswith("follow"):
        with _LOCK:                         # asked for, so it shows at once
            _NOW.update(shown=None, asked=None, no=None, look={})
    _changed_by_hand(key)
    said = _said(o, value) + _pick_said(v, key, value, followed)
    if key == "follow" and value or key in ("follow_item", "follow_place"):
        said = follow_said(v)
    if key.startswith("hol_") and value and not v["holidays"]:
        said += " Holiday looks are off altogether, so turn those on too."
    if key == "chat_small" and not v["chat_react"]:
        said += " They are off just now. Say \"react to our chats\" to turn them on."
    if key == "movement" and _still():
        # Being kept still is the owner's own setting, so a change of how much it
        # moves never lifts it: it is saved for when it moves again, and says so.
        said = ("I'll move more gently" if value == "gentle" else "I'll move fully") + \
            " once I can move again. I'm being kept still now: say \"you can move again\" to stop that."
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


def do_trick(move: int = -1) -> tuple:
    """The next of its tricks, or `move`: which one, counted from 0."""
    with _LOCK:
        _NOW["move"] = move
        _NOW["trick"] += 1
        _NOW["trick_at"] = clock()
    _ring()
    return 200, {"ok": True, "said": "Watch this.", "changed": True, "view": view()}


#: What "remove all the extras" turns off: everything ADDED round the face.
EXTRAS_OFF = {"orb": False, "music_pc": False, "music_phone": False, "item": "none", "place": "none", "follow": False, "holidays": False, "hang": False, "chat_react": False, "roam": "never", "move_ui": False,
              "agents": "off", "helpers": "0", "send_pet": False, "tricks": False, "watch_face": False}


def reset(plain: bool) -> tuple:
    """Everything back as it came, or (plain) every extra off. The birthday is
    the owner's own, so it is kept either way; so are a skin tone and how much
    it moves when only the extras go: they are how it is, not something added."""
    v = options()
    keep = {"birthday": v["birthday"]} if v["birthday"] else {}
    if plain:
        keep.update({k: x for k, x in v.items() if k.startswith("skin_") and x != "own" or k == "movement"})
    kept = {f: {"movement": x["movement"]} for f, x in _per_face().items() if "movement" in x} if plain else {}
    _write(values={**(EXTRAS_OFF if plain else {}), **keep}, faces=kept, away_until=0.0)
    if plain:
        _changed_by_hand(*EXTRAS_OFF)
    with _LOCK:
        _NOW.update(shown=None, asked=None, no=None, look={})
    _ring()
    return 200, {"ok": True, "said": "All the extras are off. Just the face now." if plain else
                 "The face options are back to how they came.", "changed": True, "view": view()}


def all_emoji(on: bool) -> tuple:
    """"Turn off emojis" / "turn on emojis": all four of jarvis_emoji's switches."""
    for key, value in (("emoji_marks", on), ("emoji_replies", "few" if on else "off"),
                       ("emoji_react", on), ("emoji_notice", on)):
        code, out = set_option(key, value)
        if code != 200:
            return code, out
    return 200, {"ok": True, "changed": True, "view": view(), "said":
                 "Emojis are back on." if on else "No more emojis: none on your messages, none in my replies, and no reaction buttons."}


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
    if key == "emoji_all" and isinstance(value, bool):
        return all_emoji(value)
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
_WEAR_ON = re.compile(r"(?:put\s+on|wear|try\s+on|throw\s+on|pop\s+on|slip\s+on|change\s+into)\s+" + _ART + r"(?P<x>.+?)(?:\s+on\s+(?:" + _BEAST + r"))?"
                      r"|(?:put|give)\s+(?:" + _BEAST + r")\s+(?:in\s+)?" + _ART + r"(?P<y>.+)"
                      r"|put\s+" + _ART + r"(?P<z>.+?)\s+on\s+(?:" + _BEAST + r")"
                      r"|(?:dress|change)\s+(?:" + _BEAST + r")\s+(?:up\s+)?(?:in|into)\s+" + _ART + r"(?P<w>.+)"
                      r"|put\s+(?:your|the|its|his|her|their|a|an|some)\s+(?P<v>.+?)\s+(?:back\s+)?on")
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
# Following the day and weather: "follow the weather", "dress for the weather",
# "let your outfit change with the weather too", "stop following the weather".
_DAYW = (r"(?:the\s+|my\s+)?(?:(?:time\s+of\s+(?:the\s+)?day|day|hour|clock)(?:\s+and\s+(?:the\s+|my\s+)?weather)?"
         r"|weather(?:\s+outside)?(?:\s+and\s+(?:the\s+)?(?:time(?:\s+of\s+(?:the\s+)?day)?|day|hour))?)")
_BODY = r"(?:outfits?|clothes|costume|hat)"
_SCENE = r"(?:background|backdrop|place|scene|scenery)"
_PARTS = r"(?:(?:the|your|its)\s+)?(?:(?P<i{0}>" + _BODY + r")|(?P<p{0}>" + _SCENE + r")|looks?|" + _BODY + r"\s+and\s+(?:the\s+|your\s+)?" + _SCENE + r"|yourself|the\s+face)"
_TOO = r"(?:\s+(?P<over{0}>too|as\s+well|also|even\s+(?:over\s+my\s+(?:own\s+)?pick|if\s+i(?:'ve)?\s+picked\s+(?:one|something))|whatever\s+i\s+picked))?"
_ONLY = r"(?P<only{0}>only\s+|just\s+)?"
_FOLLOW_ON = re.compile("|".join((
    r"(?:start\s+)?follow(?:ing)?\s+" + _DAYW + r"(?:\s+" + _ONLY.format(1) + r"with\s+" + _PARTS.format(1) + r")?" + _TOO.format(1) + r"(?:\s+again)?",
    r"(?:start\s+)?(?:dress(?:ing)?|get\s+dressed)(?:\s+(?:up|yourself))?\s+(?:for|to\s+match|to\s+suit|according\s+to|by|with)\s+" + _DAYW + r"(?:\s+again)?",
    r"(?:match|suit|fit|adapt\s+to|go\s+with|keep\s+up\s+with)\s+(?:" + _PARTS.format(2) + r"\s+(?:to|with)\s+)?" + _DAYW,
    _ONLY.format(3) + r"(?:change|switch|swap)\s+(?:" + _PARTS.format(3) + r"\s+)?(?:with|for|to\s+match|to\s+suit|to\s+fit|by|depending\s+on|based\s+on)\s+" + _DAYW + _TOO.format(3),
    r"(?:(?:let|make|have|i\s+want|i'd\s+like|i\s+would\s+like)\s+)?" + _ONLY.format(4) + _PARTS.format(4)
    + r"\s+(?:to\s+|should\s+|can\s+)?(?:follow|match|suit|fit|adapt\s+to|(?:change|go)\s+with|depend\s+on)\s+" + _DAYW + _TOO.format(4) + r"(?:\s+again)?",
    r"let\s+" + _DAYW + r"\s+(?:change|pick|choose|decide)\s+(?:on\s+)?" + _ONLY.format(5) + _PARTS.format(5) + _TOO.format(5),
    r"(?:wear|put\s+on)\s+(?:something|what(?:ever)?)\s+(?:for|that\s+(?:fits|suits|matches)|fits|suits|matches|to\s+match)\s+" + _DAYW)))
_FOLLOW_OFF = re.compile(
    r"(?:stop|quit|don't|do\s+not|no\s+more|never)\s+(?:follow(?:ing)?|dress(?:ing)?(?:\s+up)?|match(?:ing)?|chang(?:e|ing)|let(?:ting)?)\s+(?:" + _PARTS.format(6)
    + r"\s+)?(?:(?:for|with|to|by|because\s+of|follow|match|change\s+with)\s+)?" + _DAYW
    + r"|(?:go|change|switch)\s+back\s+to\s+(?:my\s+(?:own\s+)?|the\s+)(?:look|pick|outfit)(?:\s+(?:i|that\s+i)\s+(?:picked|chose))?|(?:give|put)\s+(?:me\s+)?(?:my\s+own|my)\s+look\s+back(?:\s+on)?")
#: Said while it follows, these are about following too.
_FOLLOW_LEAVE = re.compile(r"(?:leave|keep)\s+" + _PARTS.format(7) + r"\s+(?:alone|as\s+(?:it|they)\s+(?:is|are)|the\s+same)|(?:stop|quit)\s+changing\s+" + _PARTS.format(8))
#: "Wear a scarf when it's cold": the same switch, when that is what it does.
_FOLLOW_WHEN = re.compile(r"(?:wear|put(?:\s+on)?|have)\s+(?:a\s+|your\s+|the\s+)?(?P<x>[a-z ]+?)\s+(?:on\s+)?when(?:ever)?\s+(?:it's|it\s+is|it\s+gets|it|the\s+weather\s+is|it's\s+getting)\s+"
                          r"(?P<w>cold|chilly|cool|freezing|icy|snows?|snowing|snowy|rains?|raining|rainy|wet|windy|pouring)(?:\s+(?:out|outside))?")
_WHEN_WORD = {"cold": ("air", "cold"), "chil": ("air", "cold"), "cool": ("air", "cold"), "free": ("air", "freezing"), "icy": ("air", "freezing"), "snow": ("weather", "snow"),
              "rain": ("weather", "rain"), "wet": ("weather", "rain"), "wind": ("air", "wind"), "pour": ("weather", "storm")}


def _hear_follow(s: str) -> Optional[dict]:
    """{"follow": bool}, or {"follows": [part, how]} for one part named."""
    m = _FOLLOW_WHEN.fullmatch(s)
    if m:
        kind, word = _WHEN_WORD[next(k for k in _WHEN_WORD if m["w"].startswith(k))]
        return {"follow": True} if _wear_word(m["x"]) == FOLLOW[kind][word][1] else None
    m = _FOLLOW_OFF.fullmatch(s) or options()["follow"] and _FOLLOW_LEAVE.fullmatch(s) or None
    on = None if m else _FOLLOW_ON.fullmatch(s)
    g = {k.rstrip("0123456789"): x for k, x in (m or on).groupdict().items() if x} if m or on else {}
    part = "item" if g.get("i") else "place" if g.get("p") else ""
    if m:
        return {"follows": [part, "no"]} if part else {"follow": False}
    if on:
        if part or g.get("over"):
            return {"follows": [part, "only" if g.get("only") else "yes"]}
        return {"follow": True}
    return None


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
#: The mini agents' PICTURES only: "stop the mini agents" is the work itself (jarvis_quick.py).
_MINI = r"(?:(?:the|my|your|any|all\s+the)\s+)?mini[\s-]*agents?"
_MINI_PIC = r"(?:\s+(?:at\s+work|visuals?|pictures?|characters?|animations?|(?:on|from)\s+(?:the|my|your)\s+(?:face|screen)))?"
_AGENTS = re.compile(
    r"(?P<off>hide\s+" + _MINI + _MINI_PIC + r"|(?:turn|switch)\s+(?:off\s+" + _MINI + _MINI_PIC + r"|" + _MINI + _MINI_PIC + r"\s+off)"
    r"|(?:don't|do\s+not|stop)\s+show(?:ing)?\s+(?:me\s+)?" + _MINI + _MINI_PIC
    + r"|i\s+(?:don't|do\s+not)\s+(?:want|like)\s+(?:to\s+see\s+)?" + _MINI + _MINI_PIC + r")"
    r"|(?P<calm>calm(?:\s+down)?\s+" + _MINI + _MINI_PIC + r"(?:\s+down)?|(?:make|keep)\s+" + _MINI + _MINI_PIC + r"\s+(?:calm(?:er)?|gentler?|still|quieter?|less\s+(?:busy|lively|distracting)|move\s+less))"
    r"|(?P<on>(?:show(?:\s+me)?|bring\s+back|unhide)\s+" + _MINI + _MINI_PIC + r"|(?:turn|switch)\s+(?:(?:back\s+)?on\s+" + _MINI + _MINI_PIC +
    r"|" + _MINI + _MINI_PIC + r"\s+(?:back\s+)?on)|(?:make|let)\s+" + _MINI + _MINI_PIC + r"\s+(?:livel(?:y|ier)|move(?:\s+(?:more|again))?))")
# The floating figure's asks (the owner, 2026-12-25). "The mini agent" he sees
# is the little orange company: its picture only, never the work.
_ONE_MINI = r"(?:(?:the|my|your|that|this)\s+)?mini[\s-]*agent"
_ORANGE = r"(?:(?:the|my|your|that|this)\s+)?(?:(?:little\s+)?orange\s+(?:little\s+)?(?:helper|guy|one|thing)|little\s+helper)"
_LITTLE_OFF = re.compile(r"(?:(?:get\s+rid\s+of|remove)\s+(?:" + _ONE_MINI + r"|" + _ORANGE + r")"
                         r"|(?:hide|no(?:\s+more)?)\s+(?:" + _ORANGE + r"))")
_LITTLE_ON = re.compile(r"(?:(?:bring\s+back|show(?:\s+me)?)\s+(?:" + _ONE_MINI + r"|" + _ORANGE + r")"
                        r"|bring\s+(?:" + _ONE_MINI + r"|" + _ORANGE + r")\s+back)")
_SCENERY_THINGS = r"(?:(?:christmas|holiday|the)\s+)*(?:christmas\s+tree|holiday\s+tree|christmas\s+lights|holiday\s+lights|presents|snow)"
_SCENERY_OFF = re.compile(r"(?:remove|get\s+rid\s+of|take\s+(?:away|down)|turn\s+off|hide|no(?:\s+more)?)\s+" + _SCENERY_THINGS)
_SCENERY_ON = re.compile(r"(?:bring\s+back\s+(?:the\s+|my\s+|your\s+)?(?:background|backdrop|scenery)"
                         r"|(?:bring|put)\s+(?:the\s+|my\s+|your\s+)?(?:background|backdrop|scenery)\s+back"
                         r"|turn\s+(?:the\s+|my\s+|your\s+)?(?:background|scenery)\s+(?:back\s+on|on\s+again)"
                         r"|turn\s+(?:back\s+)?on\s+(?:the\s+)?scenery"
                         r"|(?:bring|put)\s+back\s+(?:(?:my|your)\s+)?" + _SCENERY_THINGS +
                         r"|(?:bring|put)\s+(?:(?:my|your)\s+)?" + _SCENERY_THINGS + r"\s+back)")
_BDAY = re.compile(r"(?:celebrate|remember\s+to\s+celebrate)\s+my\s+birthday\s+on\s+(?:the\s+)?(?:(?P<d1>\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m1>[a-z]+)"
                   r"|(?P<m2>[a-z]+)\s+(?:the\s+)?(?P<d2>\d{1,2})(?:st|nd|rd|th)?)")
_TRICK = re.compile(r"(?:do|show\s+me|perform)\s+(?:a|another|your|one\s+of\s+your)\s+tricks?")
_PLAIN = re.compile(r"(?:remove|turn\s+off|take\s+away|get\s+rid\s+of|no)\s+(?:all\s+)?(?:of\s+)?(?:the\s+|your\s+)?(?:face\s+)?extras"
                    r"|just\s+the\s+face(?:\s+please)?")
_RESET = re.compile(r"(?:reset|put\s+back)\s+(?:all\s+)?(?:the\s+|your\s+)?face\s+(?:options|settings|extras|studio)")
_WHY = re.compile(r"(?:why\s+are\s+you\s+(?:wearing\s+(?:that|this|a\s+.+|the\s+.+)|(?:at|in|on)\s+the\s+.+|dressed\s+(?:like\s+that|up))"
                  r"|what\s+are\s+you\s+wearing|where\s+are\s+you\s+(?:sitting|standing)\s+(?:now|right\s+now))")
#: Every face by the names it is asked for: "owl" and "panda" too.
_FACES = {**{n: f for f, n in (*ANIMALS.items(), *CHARACTERS.items())}, "panda": "redpanda", "owl": "pygmyowl", "otter": "seaotter",
          "moonherald": "moonherald", "wizz": "whiz", "wiz": "whiz", "whizz": "whiz", "rain maker": "rainmaker",
          "head liner": "headliner", "break water": "breakwater", "key stone": "keystone", "knight in armor": "knight",
          "knight in armour": "knight", "olympic": "olympian"}
_NAMES = "|".join(sorted(_FACES, key=len, reverse=True))
_WHO = r"(?:(?:the\s+)?(?P<who>" + _NAMES + r")(?:'s)?|your|my|its|his|her|their|the)"
#: Whom a request is about: a face by name, or the one on show.
_WHOM = r"(?:(?:the\s+)?(?P<whom>" + _NAMES + r")|yourself|you|him|her|them|it|atlas)"
_SKIN = re.compile(r"(?:make|change|set|turn|switch|give)\s+" + _WHO + r"\s+(?:skin(?:\s+(?:tone|colou?r))?\s+)?(?:to\s+|into\s+)?"
                   r"(?:be\s+)?(?:a\s+|an\s+)?(?P<x>[a-z' ,]+?)(?:\s+skin(?:\s+(?:tone|colou?r))?)?")
#: The same with no "skin tone" after whose it is: "give the whiz darker skin",
#: "I'd like a warmer skin tone", "darker skin, please".
_SKIN_GIVE = re.compile(r"(?:(?:give|make|try|use|choose|pick|go\s+with|go\s+for|i\s+want|i'd\s+like|i\s+would\s+like|let's\s+(?:try|have|go\s+with))\s+)?(?:"
                        + _WHOM + r"\s+(?:(?:to\s+)?(?:have|with)\s+)?)?(?:a\s+|an\s+|some\s+)?(?P<x>[a-z' ,]+?)\s+skin(?:\s+(?:tone|colou?r))?"
                        r"(?:\s+(?:on|for)\s+(?:the\s+)?(?P<on>" + _NAMES + r"|you|yourself|him|her|them))?")
#: And with no "skin" at all, for somebody named: "make the whiz a bit darker".
_SKIN_BARE = re.compile(r"(?:make|turn)\s+" + _WHOM + r"\s+(?:look\s+)?(?P<x>[a-z' ,]+)")
_SKIN_OWN = re.compile(r"(?:reset|go\s+back\s+to|use|give\s+(?:me\s+)?back|restore|undo|change\s+back)\s+(?:to\s+)?" + _WHO
                       + r"\s+(?:own\s+|usual\s+|normal\s+|original\s+|old\s+)?skin(?:\s+(?:tone|colou?r))?")
_ITS_ANY = r"(?:the|your|his|her|their|its)\s+"
_ITS = r"(?:the|your|his|her|their|its|that|this|an|a|any)\s+"
_BALL = r"(?:(?:little|glowing|shiny|light)\s+)*(?:orb|ball\s+of\s+light|glowing\s+ball)s?"
_ORB = re.compile(
    r"(?P<off>(?:put|take|give)\s+" + _ITS + _BALL + r"\s+(?:away|down|out\s+of\s+(?:your|his|her|their|its)\s+hands?)"
    r"(?:\s+from\s+" + _WHOM.replace("whom", "f1") + r")?"
    r"|(?:put|take)\s+(?:away|down)\s+(?:" + _ITS + r")?" + _BALL
    + r"|(?:drop|lose|ditch|dump|hide|remove|scrap|skip|forget|(?:get\s+)?rid(?:\s+of)?|get\s+rid\s+of|let\s+go\s+of|stop\s+(?:holding|carrying)"
    r"|no\s+more|no|without|be\s+without)\s+(?:" + _ITS + r")?" + _BALL + r"(?:\s+(?:on|from|for)\s+" + _WHOM.replace("whom", "f2") + r")?"
    r"|(?:get|move)\s+" + _ITS + _BALL + r"\s+out\s+of\s+(?:the|my|your)\s+(?:way|hands?|sight)"
    r"|(?:i'd|i\s+would)\s+(?:rather|prefer(?:\s+(?:it\s+)?if)?)\s+you\s+(?:didn't|did\s+not|don't)\s+(?:hold|have|carry|show)\s+(?:" + _ITS + r")?" + _BALL
    + r"|(?:i\s+)?(?:don't|do\s+not)\s+(?:want|like|need|hold|show)\s+(?:" + _ITS + r")?" + _BALL
    + r"|(?:free|empty)\s+(?:your|his|her|their|its)\s+hands|(?:keep\s+)?(?:your|his|her|their|its)\s+hands\s+free)"
    r"|(?P<on>(?:hold|pick\s+up|grab|take|carry|bring\s+back|add|show|use|start\s+holding)\s+(?:up\s+)?(?:" + _ITS + r")?" + _BALL
    + r"(?:\s+(?:again|back|out))?"
    r"|(?:give|hand)\s+" + _WHOM.replace("whom", "n1") + r"\s+(?:back\s+)?" + _ITS + _BALL + r"(?:\s+(?:back|again|to\s+hold))?"
    r"|(?:let|have|make)\s+" + _WHOM.replace("whom", "n2") + r"\s+(?:hold|carry)\s+" + _ITS + _BALL + r"(?:\s+again)?"
    r"|(?:i\s+want|i'd\s+like|i\s+would\s+like|bring|get|put)\s+(?:" + _ITS + r")?" + _BALL + r"\s+(?:back|in\s+(?:your|his|her|their|its)\s+hands?)"
    r"(?:\s+again)?)")
#: "Be the knight", "turn into the oracle"; "show me the whiz" only for the
#: characters, whose names mean nothing else here.
_BECOME = re.compile(r"(?:(?:be|become|turn\s+(?:yourself\s+)?into|change\s+(?:yourself\s+)?into|transform\s+into|morph\s+into|switch\s+yourself\s+to"
                     r"|go\s+back\s+to\s+(?:being|using))\s+(?:the|a|an)\s+(?P<a>" + _NAMES + r")"
                     r"|(?:(?:i\s+want|i'd\s+like|i\s+would\s+like)(?:\s+(?:to\s+(?:see|use|have|try)|you\s+to\s+be(?:come)?))?|let\s+me\s+see|let's\s+(?:have|see|try|use|go\s+with)"
                     r"|show\s+me|show|bring\s+(?:back|out|in|on|up)|give\s+me|try|use|pick|choose|go\s+with|go\s+back\s+to)\s+the\s+(?P<b>"
                     + "|".join(sorted((n for n, f in _FACES.items() if f in CHARACTERS), key=len, reverse=True)) + r"))"
                     r"(?:\s+(?:face|character|one|model|now|again|instead|back|on))*")
#: "Change the skin tone of the whiz to medium".
_SKIN_OF = re.compile(r"(?:make|change|set|turn|switch)\s+the\s+skin(?:\s+(?:tone|colou?r))?\s+(?:of|on|for)\s+(?:the\s+)?(?P<who>" + _NAMES
                      + r"|him|her|them|you|yourself)\s+(?:to\s+(?:be\s+)?|into\s+)?(?:a\s+|an\s+)?(?P<x>[a-z' ,]+)")
_ANOTHER = re.compile(r"(?:(?:switch|change)\s+(?:to\s+)?(?:(?:the|your)\s+)?|(?:be|try|use|show\s+me|give\s+me|pick|switch\s+to|change\s+to)\s+)?"
                      r"(?P<x>(?:the\s+)?next\s+character|another\s+(?:one\s+of\s+the\s+)?characters?|a\s+different\s+character)|(?:switch|change|swap)\s+(?:your\s+)?characters?")
_NEW_OUTFIT = re.compile(r"(?:change|switch|swap)\s+(?:" + _ITS_ANY + r")?(?:outfits?|clothes|costume)|(?:try|wear|put\s+on|show\s+me|give\s+me)\s+"
                         r"(?:something\s+(?:else|different)|(?:a|an)?\s*(?:another|different|new|other)\s+(?:outfit|costume|hat|clothes))")
_GO_HOME = re.compile(r"(?:put)\s+" + _WHOM.replace("whom", "whom0") + r"\s+(?:back\s+)?(?:at\s+|in\s+)?(?:(?:his|her|its|their|your)\s+)?(?:own\s+)?home|go\s+(?:back\s+)?(?:to\s+your\s+(?:own\s+)?(?:home|place)|home)|(?:take|bring|send)\s+" + _WHOM + r"\s+(?:back\s+)?home")
_GO_TO = re.compile(r"(?:let's\s+)?(?:(?:go|head|travel|move|hop)\s+(?:back\s+|over\s+)?(?:in)?to|visit)\s+the\s+(?P<x>[a-z' ]+)")
#: Where "go to the ..." can only mean the picture behind the face. "Go to the
#: beach" and "go to the library" are a trip, so those need the face or the
#: background named.
_ONLY_HERE = tuple(k for k, p in PLACES.items() if " " in p[0].removeprefix("The ") and k not in (
    "none", "home", "atlas", "beach", "meadow", "snow", "rain", "rooftops", "aurora", "stage", "seawall", "temple"))
_ON_SHOW = r"(?:you|yourself|your\s+face|your\s+looks?|your\s+appearance|this\s+(?:face|character)|the\s+face)"


def _asks(pattern: str):
    """The pattern with each WHO the face asked about, and each NAME one said
    by name; every one under a group name of its own (w1, w2, ...)."""
    n = iter(range(1, 20))
    who = r"(?:(?:the\s+)?(?P<w{}>" + _NAMES + ")|" + _ON_SHOW + ")"
    return re.compile(re.sub("WHO|NAME", lambda m: (who if m[0] == "WHO" else "(?P<w{}>" + _NAMES + ")").replace("{}", str(next(n))), pattern))


_ASKS = tuple((k, _asks(p)) for k, p in (
    ("all", r"(?:what|which\s+things|what\s+things|what\s+all|what\s+else)\s+(?:can|could|may)\s+(?:i|we|you)\s+(?:change|adjust|customi[sz]e|edit|tweak|alter)\s+(?:on|about|with|for)\s+WHO"
            r"|what\s+(?:options|settings|choices|things\s+to\s+change)\s+(?:(?:does|do)\s+(?:(?:the\s+)?NAME|this\s+character)\s+have|are\s+there\s+for\s+(?:the\s+)?NAME)"
            r"|what\s+does\s+(?:the\s+)?NAME\s+(?:have|offer|come\s+with)"
            r"|how\s+(?:can|do|could)\s+i\s+(?:change|customi[sz]e|adjust|edit|tweak)\s+WHO"
            r"|what\s+are\s+(?:my|the)\s+(?:options|choices|settings)\s+(?:for|on|with)\s+(?:the\s+)?NAME"
            r"|(?:tell|show)\s+me\s+(?:everything|what|all)\s+(?:that\s+)?i\s+can\s+(?:change|adjust|customi[sz]e|edit|tweak)\s+(?:on|about|with|for)\s+WHO"),
    ("item", r"can\s+(?:the\s+)?NAME\s+wear\s+[a-z' ]+|what\s+(?:can|could)\s+WHO\s+(?:wear|put\s+on)|what\s+(?:outfits?|clothes|hats|costumes|things\s+to\s+wear)\s+(?:(?:does|do|can)\s+WHO\s+(?:have|wear|put\s+on|own)|are\s+there)"),
    ("place", r"where\s+(?:can|could)\s+WHO\s+(?:go|be|stand)|what\s+(?:places|backgrounds|backdrops|scenes)\s+(?:(?:can|does|do)\s+WHO\s+(?:go(?:\s+to)?|have|visit)|are\s+there|can\s+i\s+(?:pick|choose|use))"),
    ("moves", r"what\s+(?:moves|tricks|gestures)\s+(?:can|does|do)\s+WHO\s+(?:do|have|know)|what\s+can\s+(?:the\s+)?NAME\s+do"),
    ("skin", r"(?:what|which)\s+skin\s+(?:tones?|colou?rs?)\s+(?:(?:does|do|can)\s+WHO\s+(?:have|use|wear|be)|are\s+there|can\s+i\s+(?:pick|choose|use))"
             r"|(?:does|do)\s+WHO\s+have\s+(?:a\s+|any\s+)?skin(?:\s+(?:tones?|colou?rs?))?"
             r"|can\s+(?:i|you)\s+(?:change|adjust)\s+(?:(?:the\s+)?NAME(?:'s)?|your|his|her|their|its)\s+skin(?:\s+(?:tone|colou?r))?"
             r"|(?:can\s+)?(?:the\s+)?NAME\s+(?:change(?:\s+(?:its|his|her|their))?|have\s+a\s+different)\s+skin(?:\s+(?:tone|colou?r))?"
             ),
    ("skin", r"what(?:'s|\s+is)\s+(?:your|(?:the\s+)?NAME(?:'s)?)\s+skin(?:\s+(?:tone|colou?r))?"),
    ("orb", r"is\s+(?:the|your|(?:the\s+)?NAME(?:'s)?)\s+orb\s+(?:on|off|out|showing)"),
    ("ultra", r"is\s+ultra\s+(?:on|off)|(?:what\s+is|what's|what\s+does)\s+(?:the\s+)?ultra\s+(?:quality|sharpness|level|detail)(?:\s+do)?"
              r"|how\s+(?:do|can)\s+i\s+(?:use|turn\s+on|get|switch\s+to|enable)\s+ultra(?:\s+(?:quality|sharpness|level|detail))?"),
    ("people", r"(?:who|which\s+(?:ones|characters|faces)|which\s+of\s+you)\s+(?:all\s+)?(?:has|have|can\s+have)\s+(?:a\s+)?skin\s+tones?"),
    ("orb", r"(?:does|do|can)\s+(?:the\s+)?NAME\s+(?:have|hold|carry)\s+(?:an?|the)\s+orb|(?:do|are)\s+you\s+(?:have|holding|hold)\s+(?:an?|the|your)\s+orb"
            r"|(?:who|which\s+(?:ones|characters|faces))\s+(?:has|have|can\s+hold|holds?)\s+(?:an?|the)\s+orb"),
    ("cast", r"(?:what|which|who)\s+(?:are\s+(?:the|your|all\s+the)\s+)?(?:new\s+)?characters(?:\s+(?:are\s+there|do\s+you\s+have|can\s+you\s+be|can\s+i\s+(?:pick|choose|use)))?"
             r"|who\s+(?:else\s+)?can\s+you\s+be(?:come)?|(?:list|name|show\s+me)\s+(?:all\s+)?(?:the|your)\s+(?:new\s+)?characters"),
))
#: What Atlas has just said when a skin tone changed.
_AFTER_SKIN = re.compile(r"(?:\bmy skin tone is|\b[Tt]he (?P<who>" + _NAMES + r")'s skin tone is|\bback to (?:my|the (?P<own>[a-z ]+)'s) own skin tone|\bskin tone:.* already)", re.I)
_MOVE_ASK = re.compile(r"(?:(?P<do>do|show\s+me|show|perform|give\s+me|let\s+me\s+see|try|have|make|let)\s+)?(?:(?:the\s+)?(?P<who>" + _NAMES + r")(?:'s)?\s+)?"
                       r"(?P<x>[a-z ]+?)(?P<move>\s+(?:move|trick|thing))?")


def _chat(call: str, *args):
    """jarvis_chat_react.<call>: reacting to what is being talked about."""
    try:
        import jarvis_chat_react
        return getattr(jarvis_chat_react, call)(*args)
    except Exception:
        return None


_ANSWER = re.compile(r"(?P<y>yes\s+)?change\s+(?:the|your)\s+look|(?P<n>keep\s+(?:the|this|your)\s+look)")


def _bare(s: str) -> str:
    s = re.sub(r"^(?:the|my|a|an|your|any|all\s+the|all)\s+", "", " ".join(s.split()))
    return re.sub(r"\s+(?:again|please|now|for\s+me)$", "", s)


def _next(ids, cur) -> str:
    ids = list(ids)
    return ids[(ids.index(cur) + 1) % len(ids)] if cur in ids else ids[0]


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
    if w == "hat":
        return "beanie"
    # "Put on the crown": that animal's own thing, by its name.
    if any(w in (i, name) for i, name in OWN.values()):
        return "own"
    return "atlas" if w in ("something", "something nice", "whatever you like", "something warm") else None


_A_BIT = r"(?:(?:just\s+|only\s+)?(?:a\s+)?(?:tiny\s+|little\s+|wee\s+)?(?:bit|little|touch|shade|tad|step|notch|hair)\s+|one\s+(?:shade|step|notch)\s+|slightly\s+|just\s+|even\s+|still\s+|some\s+)?"
_A_LOT = r"(?P<lot>(?:much|way|far|(?:a\s+)?lot|lots|two\s+(?:shades|steps|notches)|quite\s+a\s+bit)\s+)?"
_STEP = re.compile(_A_BIT + _A_LOT + r"(?:(?P<dark>darker|deeper|browner|more\s+tan(?:ned)?|tanner|less\s+(?:light|pale|fair))"
                   r"|(?P<light>lighter|paler|fairer|less\s+(?:dark|deep|tan(?:ned)?))|(?P<warm>warmer|more\s+golden|less\s+cool)|(?P<cool>cooler|rosier|less\s+warm))")


def _tone(words: str) -> Optional[str]:
    """"deep and warm" as "8w", "darker" as "+1"; None: not a skin tone."""
    w = re.sub(r"\s+", " ", re.sub(r"\band\b|,|\btone\b", " ", words)).strip()
    # "Lighter by two steps", "darker by a bit": the size of the step last.
    w = re.sub(r"^(\w+) (?:by )?(two (?:steps|shades|notches)|a (?:bit|little|touch|lot)|one (?:step|shade|notch))$", r"\2 \1", w)
    m = _STEP.fullmatch(w)
    if m:
        if m["warm"] or m["cool"]:
            return "w" if m["warm"] else "c"
        return ("+" if m["dark"] else "-") + ("2" if m["lot"] else "1")
    under = "n"
    for u, n, _k in UNDERTONES:
        if re.search(rf"\b{n}\b", w):
            under, w = u, " ".join(re.sub(rf"\b{n}\b", " ", w).split())
    depth = {d.lower(): i for i, d in enumerate(DEPTHS, 1)}
    depth.update({"lightest": 1, "very pale": 1, "pale": 1, "fair": 2, "white": 2, "light brown": 5, "olive": 4, "tan": 4, "tanned": 4, "brown": 6,
                  "medium brown": 6, "dark brown": 8, "medium dark": 7, "black": 8, "dark": 8, "very dark": 9, "darkest": 10,
                  "as dark as possible": 10, "as light as possible": 1})
    return f"{depth[w]}{under}" if w in depth else None


def _skin_said(who: str, tone: str) -> Optional[dict]:
    """One person's tone as a body. `who` is the name said, or "" for the face
    on show; "darker" and "warmer" go from the tone it has."""
    face = next((f for f, n in CHARACTERS.items() if n == who), "") if who else shown_face()
    if face not in PEOPLE:
        return {"no_skin": face or "face"}
    if tone[0] in "+-wc":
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


def _for(s: str, body: dict) -> dict:
    """The body, and whom it was said about when that is not the face on show."""
    named = re.search(r"\b(" + _NAMES + r")\b", s)
    face = _FACES[named[1]] if named and not _real_one(s) else ""
    return {**body, "for": face} if face and shown_face() and face != shown_face() else body


def _real_one(s: str) -> bool:
    """"My cat" may be a real one, not the face."""
    return bool(re.search(r"\bmy\s+(?:red\s+panda|panda|pygmy\s+owl|owl|sea\s+otter|otter|monkey|cat|penguin|axolotl)\b", s))


def _not_its_own(words: str, got: str, who: str = "") -> Optional[dict]:
    """"Wear the crown" said to a face whose own thing is something else."""
    w, face = _bare(words), who or shown_face()
    if got != "own" or face not in OWN or w in OWN[face]:
        return None
    thing = next((i for i, name in OWN.values() if w in (i, name)), None)
    return {"not_mine": thing, **({"for": who} if who else {})} if thing and thing != OWN[face][0] else None


def _hear_move(s: str) -> Optional[dict]:
    """One of its moves by name: "take a bow", "do the knight's salute"."""
    if re.search(r"\b(?:of|my)\b", s):
        return None
    m = _MOVE_ASK.fullmatch(s.replace(" at your watch", " at watch"))
    if not m:
        return None
    x = " ".join(w for w in m["x"].split() if w not in ("the", "your", "its", "his", "her", "their", "a", "an", "that"))
    shown = shown_face()
    named = _FACES.get(m["who"] or "")
    whole = f"{m['do']} {x}" if m["do"] else x      # "make it storm": there the "make" is part of the move
    for face in ([named] if named else [shown, *(f for f in MOVES if f != shown)]):
        for k, (label, says) in enumerate(MOVES.get(face) or ()):
            if whole in says and (named or face == shown):
                return {"move": [face, k]}
            sure = x in says or x == label.lower()
            if sure and (m["do"] or named or face == shown) or (m["do"] or m["move"]) and "~" + x in says and (named or face == shown or m["move"]):
                return {"move": [face, k]}
    return None


def hear_ring_move(sentence: str) -> Optional[dict]:
    """"Spin your ring", "turn the rings": a move with a ring in it. Nothing
    else does that to a ring, so it is a move whoever is on show (the answer
    then says whose it is). "Change the ring" and the like are a sound's."""
    s = " ".join(str(sentence or "").lower().split()).strip(" .!?,")
    if not re.search(r"\brings?\b", s):
        return None
    got = _hear_move(s)
    if got:
        return got
    m = re.fullmatch(r"(?:(?:please|can\s+you|could\s+you)\s+)?(?P<v>turn|unfold|open|spin)\s+(?:the|your|its|his|her|their)\s+(?P<r>rings?)(?:\s+(?:please|again|for\s+me|around|up\s+wide))?", s)
    if not m:
        return None
    x = f"{m['v']} {m['r']}"
    return next(({"move": [face, k]} for face in (shown_face(), *MOVES) for k, (_label_, says) in enumerate(MOVES.get(face) or ()) if x in says), None)


def hear(sentence: str, said: str = "") -> Optional[dict]:
    """A whole sentence, as ONE body for handle_post, {"why": true}, or None
    when it is not about any of this. Whole sentences only: "put on some
    music" and "change the background of my slides" are not ours. `said` is
    what Atlas said just before: right after a skin tone changed, "a bit
    darker" is about that and nothing else is."""
    s = " ".join(str(sentence or "").lower().replace("\u2019", "'").split()).strip(" .!?")
    s = re.sub(r"^(?:(?:please|can\s+you|could\s+you|hey\s+atlas,?|atlas,)\s+)+", "", s)
    s = re.sub(r",?\s+(?:please|thanks|thank\s+you)$", "", s)
    if not s or len(s) > 120:
        return None
    got = _chat("hear", s)
    if got:
        return got
    try:
        import jarvis_emoji
        got = jarvis_emoji.hear(s)
    except Exception:
        got = None
    if got:
        return got
    if _RESET.fullmatch(s):
        return {"reset": "default"}
    if _PLAIN.fullmatch(s):
        return {"reset": "plain"}
    if _TRICK.fullmatch(s):
        return {"trick": True}
    got = _hear_follow(s)
    if got:
        return got
    if _WHY.fullmatch(s):
        return {"why": True}
    m = _BECOME.fullmatch(s)
    if m:
        return {"face": _FACES[m["a"] or m["b"]]}
    if _ANOTHER.fullmatch(s):
        return {"face": _next(CHARACTERS, shown_face())}
    if _NEW_OUTFIT.fullmatch(s):
        return {"item": "next"}
    for what, pattern in _ASKS:
        m = pattern.fullmatch(s)
        if m:
            named = next((n for k, n in m.groupdict().items() if n), None)
            return {"about": [what, _FACES[named] if named else ""]}
    m = _ORB.fullmatch(s)
    if m:
        return _for(s, {"orb": bool(m["on"])})
    m = _SKIN_OWN.fullmatch(s)
    if m and (re.search(r"\b(?:own|usual|normal|original|old)\b", s) or re.match(r"reset|restore|undo|change\s+back|give", s)):
        return _skin_said(m["who"] or "", "own")
    m = _SKIN.fullmatch(s)
    if m and re.search(r"\bskin\b", s):
        tone = _tone(m["x"])
        if tone:
            return _skin_said(m["who"] or "", tone)
    m = _SKIN_OF.fullmatch(s)
    if m:
        tone = _tone(m["x"])
        if tone:
            return _skin_said(m["who"] if m["who"] in _FACES else "", tone)
    m = _SKIN_GIVE.fullmatch(s)
    if m:
        tone = _tone(m["x"])
        if tone:
            return _skin_said(m["whom"] or (m["on"] if m["on"] in _FACES else "") or "", tone)
    m = _SKIN_BARE.fullmatch(s)
    if m:
        # "Make yourself darker" could be the screen, so only for a face that has skin.
        tone = _tone(m["x"])
        if tone and (_FACES.get(m["whom"]) in CHARACTERS or not m["whom"] and shown_face() in PEOPLE and "it" not in s.split()):
            return _skin_said(m["whom"] or "", tone)
    after = _AFTER_SKIN.search(str(said or ""))
    if after:
        who = (after["who"] or after["own"] or "").lower()
        if re.fullmatch(r"(?:back\s+to\s+normal|(?:go\s+)?back\s+to\s+(?:how\s+(?:it\s+was|you\s+were)\s+drawn|your\s+own)|put\s+it\s+back\s+to\s+normal)", s):
            return _skin_said(who, "own")
        x = re.sub(r"^(?:(?:now|ok|okay|no|hmm|and|go|make\s+(?:it|that)|try)\s*,?\s+)+", "", s)
        too = re.fullmatch(r"(?:that's\s+|it's\s+|still\s+)*(?:a\s+(?:bit|little)\s+)?too\s+(dark|deep|light|pale|warm|cool)", x)
        if too:
            x = {"dark": "lighter", "deep": "lighter", "light": "darker", "pale": "darker", "warm": "cooler", "cool": "warmer"}[too[1]]
        tone = _tone(x)
        if tone:
            return _skin_said(who, tone)
    got = _hear_move(s)
    if got:
        return got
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
        return _for(s, {"movement": "gentle" if m["less"] or m["not"] else "full"})
    if _LITTLE_OFF.fullmatch(s):
        return {"little": False}
    if _LITTLE_ON.fullmatch(s):
        return {"little": True}
    if _SCENERY_OFF.fullmatch(s):
        return {"scenery": False}
    if _SCENERY_ON.fullmatch(s):
        return {"scenery": True}
    m = _AGENTS.fullmatch(s)
    if m:
        return {"agents": "off" if m["off"] else "gentle" if m["calm"] else "full"}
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
    if _GO_HOME.fullmatch(s) and ("your" in s or options()["place"] != "none" or re.search(r"\b(?:" + _NAMES + r")\b", s)):
        return _for(s, {"place": "home"})
    m = _GO_TO.fullmatch(s)
    if m:
        got = _choice(_BY_ID["place"], m["x"])
        if got in _ONLY_HERE and " " in _bare(m["x"]):
            return {"place": got}
    if _PLACE_NONE.fullmatch(s):
        return {"place": "none"}
    if _PLACE_ANY.fullmatch(s):
        return {"place": "next"}
    m = _PLACE_TO.fullmatch(s)
    if m:
        got = _choice(_BY_ID["place"], m["x"] or m["y"] or m["z"])
        if got:
            return _for(s, {"place": got})
    m = _WEAR_ON.fullmatch(s)
    if m:
        words = m["x"] or m["y"] or m["z"] or m["w"] or m["v"]
        got = _wear_word(words)
        if got:
            body = _for(s, {"item": got})
            return _not_its_own(words, got, str(body.get("for") or "")) or body
    m = _ONOFF.fullmatch(s)
    if m:
        verb = re.sub(r"\s+", " ", m["c"] or "")
        key = _switch_named(m["x"] or m["y"] or m["z"])
        # "Show Easter" is a question about the day; "turn off Easter" is ours.
        bare_day = verb and key and key.startswith("hol_") and not re.search(r"(look|theme|decorations)$", _bare(m["z"]))
        if not key and _bare(m["x"] or m["y"] or m["z"]) in MUSIC_NAMES:
            return {"music": [(m["a"] or m["b"]) == "on" if not verb else verb in ("enable", "show", "bring back"), ""]}
        if key and not bare_day:
            return {key: (m["a"] or m["b"]) == "on" if not verb else verb in ("enable", "show", "bring back")}
    m = _WEAR_OFF.fullmatch(s)
    if m:
        w = _bare(m["x"] or m["y"])
        if w in ("hat", "outfit", "clothes", "costume", "everything", "cap", "crown", "that") and "off" in s.split() \
                or w in ("hat", "outfit", "costume") or _wear_word(w) not in (None, "none", "atlas"):
            return _for(s, {"item": "none"})
    # "Set <option> to <choice>", for every choice there is.
    m = re.fullmatch(r"(?:set|change|switch|put)\s+(.+?)\s+to\s+(.+)", s)
    if m:
        for o in OPTIONS:
            if o.kind == "choice" and _bare(m[1]) in (o.label.lower(), *o.names):
                got = _choice(o, m[2])
                if got:
                    return {o.id: got}
    if s.startswith("start "):
        # "Start dancing to my music": left to its own reader (jarvis_face_ask),
        # a sentence that starts so would be a program to open.
        import jarvis_face_ask as FA
        got = FA._music(s, "")
        return got[1]["body"] if got and got[0] == "face_extra" else None
    return None


def label_of(key: str, value) -> str:
    """"Wearing: Beanie" - for the receipt a change by asking leaves."""
    o = _BY_ID.get(key)
    return f"{o.label}: {_label(o, value)}" if o and valid(o, value) else str(key)


def _title(face: str) -> str:
    """"the knight", or "this face" for one of the classic ones."""
    return "the " + (CHARACTERS.get(face) or ANIMALS[face]) if face in CHARACTERS or face in ANIMALS else "this face"


def _and(words) -> str:
    words = list(words)
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _moves_words(face: str) -> str:
    return _and(label[0].lower() + label[1:] for label, _w in MOVES[face])


def about(what: str, face: str) -> str:
    """What one face offers, in words short enough to be said aloud."""
    here = not face or face == shown_face()
    face = face or shown_face()
    name = _title(face)
    Name = name[0].upper() + name[1:]
    v = options()
    known = face in MOVES
    if what == "cast":
        return ("The fifteen characters are the " + _and(CHARACTERS.values()) + ". The animals are the " + _and(ANIMALS.values())
                + ". Say \"be the knight\", or any other name.")
    if what == "ultra":
        return ("Ultra is the PC's level above Maximum, for the fifteen characters: real shadows from hands and hair, at three to five times the work. "
                "Say \"use ultra\" on the PC. Each device keeps its own, so I can't see from here whether it is on: Settings, Appearance shows it.")
    if what == "people" or what == "skin" and face not in PEOPLE:
        lead = f"{Name} has no skin tone. " if known and what == "skin" else ""
        return lead + "The people have one: the " + _and(CHARACTERS[f] for f in PEOPLE) + "."
    if what == "skin":
        cur = v["skin_" + face]
        return (f"{Name} has ten steps from very light to deepest, each warm, neutral or cool. "
                + ("It is as drawn now. " if cur == "own" else f"It is {_label(_BY_ID['skin_' + face], cur).lower()} now. ")
                + "Say \"a bit darker skin\", \"warmer skin\" or \"deep, warm skin\".")
    if what == "orb":
        if face == "monkey":
            return "The monkey holds a banana, not an orb."
        if face == "robot":
            return "The robot has no orb."
        if face in ORB_ANIMALS:
            on = v["orb_animals"]
            return (f"{_title(face)[0].upper() + _title(face)[1:]} can hold a glowing orb. It is {'on' if on else 'off'} now. "
                    f"Say \"{'lose the orb' if on else 'hold the orb'}\".")
        return (f"{_title(face)[0].upper() + _title(face)[1:] if face in CHARACTERS else 'Each of the fifteen characters'} can hold a glowing orb. "
                f"It is {'on' if v['orb'] else 'off'} now. Say \"{'lose the orb' if v['orb'] else 'hold the orb'}\".")
    if not known:
        return ("This face has no clothes, places or moves of its own. The nine animals and the fifteen characters do: say \"be the knight\", "
                "or ask \"what characters are there?\"")
    wear = [w[0].lower() for k, w in WEAR.items() if k not in ("none", "own", "atlas")]
    home = PLACES[HOME[face]][0].lower().removeprefix("the ")
    if what == "item":
        return f"{Name} can wear a {_and(wear[:1] + [w if w in ('headphones', 'glasses') else 'a ' + w for w in wear[1:]] + ['the ' + OWN[face][1] + ', which only ' + name + ' has'])}."
    if what == "place":
        return (f"{Name} is at home in the {home} and can visit anywhere else: the "
                + _and([p[0].lower().removeprefix("the ") for k, p in PLACES.items() if k not in ("none", "home", "atlas", HOME[face])]) + ".")
    if what == "moves":
        return f"{Name} has {len(MOVES[face])} moves: {_moves_words(face)}. Ask for one by name, or say \"do a trick\"."
    skin = "its skin tone, " if face in PEOPLE else ""
    held = v["orb"] if face in CHARACTERS else v["orb_animals"] if face in ORB_ANIMALS else None
    orb = "" if held is None else f"the glowing orb, {'on' if held else 'off'} now, "
    tail = "" if face not in CHARACTERS or face in PEOPLE else " It has no skin tone."
    return (f"On {name} you can change {skin}{orb}what it wears, from a {wear[0]} to its own {OWN[face][1]}, and where it is, from its own "
            f"{home} to {len(PLACES) - 4} other places. Its moves: {_moves_words(face)}.{tail} How much it moves, its colors, holiday looks, helpers, size, speed and sharpness work too, and the PC has an Ultra level."
            + ("" if here else f" Say \"be {name}\" to switch to it."))


def _still() -> bool:
    try:
        import jarvis_animal
        return bool(jarvis_animal.values().get("still"))
    except Exception:
        return False


KEPT_STILL = "\"Keep the animal still\" is on, so I am not moving. Say \"stop keeping the animal still\" first."


def _move(face: str, k: int) -> tuple:
    """Move `k` of `face`, when that is the face on show."""
    now_on = shown_face()
    label = MOVES[face][k][0]
    if face != now_on:
        return 200, {"ok": True, "changed": False, "said":
                     f"\"{label}\" is one of {_title(face)}'s moves. " + (f"{_title(now_on)[0].upper() + _title(now_on)[1:]} can do these: {_moves_words(now_on)}. "
                                                                         if now_on in MOVES else "") + f"Say \"be {_title(face)}\" first if you want that one."}
    if _still():
        return 200, {"ok": True, "changed": False, "said": KEPT_STILL}
    code, out = do_trick(k)
    return code, {**out, "said": f"Watch this: {label[0].lower() + label[1:]}."}


def _aside(body: dict, who: str) -> str:
    """What a change needs saying beside it: it was for a face that is not on
    show, or it does nothing on the one that is."""
    face = shown_face()
    key = next(iter(body), "")
    if key.startswith("skin_") and key[5:] != face:
        who = key[5:]
    if who and who != face and who in MOVES:
        return f" {_title(who)[0].upper() + _title(who)[1:]} is not the face right now: say \"be {_title(who)}\" to see it."
    if key.startswith("music") and face and face not in CHARACTERS and body[key] is not False and not (key == "music" and body[key][0] is False):
        return f" Only the fifteen characters move to music, and {_title(face)} is not one of them. Say \"be the headliner\" to see it."
    if key == "orb" and face and face not in CHARACTERS:
        return f" That is for the fifteen characters. {_title(face)[0].upper() + _title(face)[1:]} holds none."
    if key == "orb_animals" and not who and face and face not in ORB_ANIMALS:
        return " That is for the animals with an orb."
    if (key in ("item", "place") and body[key] != "none" or key in ("follow", "follows") and body[key]) and face and face not in MOVES:
        return " It shows on the animals and the characters, and this face is neither, so pick one of those to see it."
    return ""


def from_setting(name: str, value: str) -> Optional[dict]:
    """The model's own way in (change_setting): a setting's name and a value,
    read as the sentences the owner could have said."""
    n, x = (" ".join(re.sub(r"[_/-]+", " ", str(q or "").lower()).split()) for q in (name, value))
    n = re.sub(r"\s+settings?$", "", n)
    if not n or not x:
        return None
    if re.search(r"\bfollow|\bday and weather\b|\bweather (?:outfit|look|clothes)|\b(?:outfit|clothes|background|place)s? (?:by|for|and) (?:the )?weather\b", n):
        part = "outfit " if re.search(r"\b(?:outfit|clothes|wear)", n) else "background " if re.search(r"\b(?:background|place|scene)", n) else ""
        off = x in ("off", "no", "none", "false", "never", "stop")
        return hear((f"don't let your {part}follow the weather" if off else f"let your {part}follow the weather") if part else
                    "stop following the weather" if off else "follow the weather") if off or x in ("on", "yes", "true", "both", "always", "weather", "day and weather") else None
    named = re.search(r"\b(" + _NAMES + r")\b", n)
    who = f"the {named[1]}'s" if named else "your"
    if "skin" in n:
        tries = [f"use {who} own skin tone"] if x in ("own", "normal", "reset", "original", "default") else [f"make {who} skin {x}"]
    elif re.search(r"\borb\b", n):
        tries = ["hold the orb" if x in ("on", "yes", "true", "hold") else "lose the orb" if x in ("off", "no", "false", "none") else ""]
    elif re.search(r"\b(?:outfit|wear|wearing|clothes|hat|costume|item)\b", n):
        on = f" on the {named[1]}" if named else ""
        off = f"take the hat off the {named[1]}" if named else "take off the hat"
        tries = [off if x in ("none", "nothing", "off", "no") else f"put on the {x}{on}", "pick your outfit" if "choose" in x else ""]
    elif re.search(r"\b(?:background|place|scene|backdrop|location)\b", n):
        tries = ["remove the background" if x in ("none", "nothing", "off", "no") else f"change the background to {x}"]
    elif re.search(r"\b(?:trick|move|gesture)\b", n):
        tries = [f"do the {x}", "do a trick"]
    elif x in ("on", "off"):
        tries = [f"turn {x} {n}"]
    else:
        tries = [f"set {n} to {x}"]
    return next((got for got in (hear(q) for q in tries if q) if got), None)


def act(body: dict) -> tuple:
    """hear()'s answer, done. The shapes POST does not take: "next" (a place
    or an outfit nobody named: the one after the one showing), "both", "no_skin" (a skin
    tone asked of a face that has none), "about" (a question), "move" (one of
    its moves by name), "chat" (reacting to a chat: a question, or one to see), "not_mine" (another face's own thing) and "for" (whom
    it was said about, beside a change)."""
    if body == {"why": True}:
        n = now()
        v = options()
        o, w = _BY_ID["place"], _BY_ID["item"]
        if n["holiday"]:
            return 200, {"ok": True, "changed": False, "said": f"It's {HOLIDAYS[n['holiday']][0]}, so I dressed up."}
        why = now({**v, "say_why": True})["why"]
        return 200, {"ok": True, "changed": False,
                     "said": f"Wearing: {_label(w, n['item']).lower()}. Place: {_label(o, n['place']).lower()}. "
                             + (f"I picked that because {why}." if why else "You picked that."
                                if "atlas" not in (v["place"], v["item"]) and not (follows(v, "item") or follows(v, "place")) else
                                "I'm following the day and weather, and I don't change more than about once in an hour and a half."
                                if v["follow"] and any(_NOW["look"].get(p, ("",))[0] != follow_wants(v).get(p, (v[p],))[0] for p in ("item", "place") if follows(v, p)) else "Nothing special is going on, so I'm at home.")}
    if "chat" in body:
        return 200, {"ok": True, "changed": False, "said": _chat("tell", body) or "I could not do that just now."}
    if "about" in body:
        return 200, {"ok": True, "changed": False, "said": about(*body["about"])}
    if "move" in body:
        return _move(*body["move"])
    if "not_mine" in body:
        whose = _and([CHARACTERS.get(f) or ANIMALS[f] for f, o in OWN.items() if o[0] == body["not_mine"]])
        face = str(body.get("for") or "") or shown_face()
        mine = f"My own special thing is the {OWN[face][1]}" if face == shown_face() else f"{_title(face).capitalize()} has its own {OWN[face][1]}"
        return 200, {"ok": True, "changed": False, "said":
                     f"That one belongs to the {whose}. {mine}: say \"wear your "
                     "own special thing\"."}
    body, who = {k: v for k, v in body.items() if k != "for"}, str(body.get("for") or "")
    if who in MOVES and who != shown_face() and len(body) == 1 and next(iter(body)) in PER_FACE:
        return _for_another(who, *next(iter(body.items())))
    # "Lose the orb" said of an animal is that animals' switch, not the characters'.
    if set(body) == {"orb"}:
        target = who or shown_face()
        if target in ("monkey", "robot"):                    # nothing to hold or put away
            return 200, {"ok": True, "changed": False, "said": about("orb", target)}
        if target in ORB_ANIMALS:
            body = {"orb_animals": body["orb"]}
    code, out = _act(body)
    said = str(out.get("said") or "")
    key = next(iter(body), "")
    if key.startswith("skin_") and shown_face() and key[5:] != shown_face():
        name = CHARACTERS[key[5:]]                      # not its own skin it is talking about
        said = said.replace("My skin tone is", f"The {name}'s skin tone is").replace("my own skin tone", f"the {name}'s own skin tone")
    return code, {**out, "said": said + _aside(body, who)} if out.get("ok") and out.get("said") else out


def _for_another(face: str, key: str, value) -> tuple:
    """A PER_FACE change said about a face that is not on show: kept for it."""
    if key == "item" and value == "next":
        value = _next([i for i in WEAR if i not in ("none", "atlas")], options(face)["item"])
    had = options(face)[key]
    code, out = set_option(key, value, face)
    if not out.get("ok"):
        return code, out
    name = CHARACTERS.get(face) or ANIMALS[face]
    if key == "movement":
        said = f"The {name} {'already moves' if had == value else 'will move'} {'gently' if value == 'gentle' else 'fully'}."
    else:
        said = {"none": f"Nothing is picked for the {name} to wear now.", "atlas": f"I'll pick what the {name} wears.",
                "own": f"The {name} wears its own special thing now."}.get(value) or f"The {name} wears the {_label(_BY_ID[key], value).lower()} now."
        if value == "none" and follows(options(face), "item"):
            said += " It still dresses for the day and weather."
    return code, {**out, "said": said + f" Say \"be the {name}\" to see it.", "changed": had != value}


def _follow_part(part: str, how: str) -> tuple:
    """"Let your outfit follow the weather too", "only change the background
    with the weather", "don't change your outfit with the weather". `part` "":
    both. A part named out loud follows even over a thing the owner picked."""
    v = options()
    parts = [part] if part else ["item", "place"]
    if how == "no":
        if not v["follow"]:
            return 200, {"ok": True, "changed": False, "said": follow_said(v), "view": view()}
        code, out = 200, {}
        for p in parts:
            code, out = set_option("follow_" + p, "no")
        return (code, out) if any(follows(options(), p) for p in ("item", "place")) else set_option("follow", False)
    for p in parts:
        set_option("follow_" + p, "unless" if v[p] in ("none", "atlas") else "over")
    if part and (how == "only" or not v["follow"]):
        other = "place" if part == "item" else "item"
        set_option("follow_" + other, "no")
    code, out = set_option("follow", True)
    return code, {**out, "said": follow_said(options()), "changed": options() != v} if out.get("ok") else out


_ON = {"pc": "on the PC", "phone": "on the phone"}


def device() -> str:
    """"pc" or "phone": the app being talked from; "" when it did not say."""
    try:
        import jarvis_surface
        return {"desktop": "pc", "phone": "phone"}.get(jarvis_surface.current(), "")
    except Exception:
        return ""


def _dancer_shown() -> bool:
    v = options()
    return (v["music_pc"] or v["music_phone"]) and shown_face() in CHARACTERS


#: Atlas may ask about this once, days later (jarvis_offers, where it is installed; nothing reads this otherwise).
CHECK_INS = (*globals().get("CHECK_INS", ()), {
    "id": "face-music", "family": "music", "since": "2026-12-24",
    "ask": "The characters can move to your music now. Do you like it?",
    "keys": ("music_pc", "music_phone", "music_do", "music_late"),
    "words": ("moving to music", "dancing", "dancing to music", "music"),
    "keep": "Great, it stays.", "off": "stop dancing to my music",
    "tweaks": (("Just a foot", "less|calmer|smaller|subtle|foot|feet", "just tap your foot"),),
    "in_use": _dancer_shown,
})


def _music(on: bool, where: str, do: str = "") -> tuple:
    """Moving to music, switched for one device or both, and (`do`) what it
    does. One switch each, so what was said is about the one named, else the
    one being talked from; the answer says which, and how the other stands."""
    v = options()
    where = where or device() or "pc"
    these = ("pc", "phone") if where == "both" else (where,)
    turn = [d for d in these if v["music_" + d] is not on]
    out = None
    for d in turn:
        code, out = set_option("music_" + d, on)
        if not out.get("ok"):
            return code, out
    if do and v["music_do"] != do:
        code, out = set_option("music_do", do)
        if not out.get("ok"):
            return code, out
    at = "on the PC and the phone" if where == "both" else _ON[where]
    other = {"pc": "phone", "phone": "pc"}.get(where)
    if not on:
        said = f"I {'was not moving' if out is None else 'will not move'} to music {at}{'' if out is None else ' any more'}."
        if other and v["music_" + other]:
            said += f" It is still on for the {'PC' if other == 'pc' else 'phone'}: say \"stop on both\" for that too."
    else:
        kind = {"tap": "tap my foot", "play": "play along", "dance": "dance"}.get(do or options()["music_do"], "tap, play or dance")
        said = f"When music plays {at}, I'll {kind}."
        if where != "pc" and not _hears_phone():
            said += " Android still needs your OK for that: open Face studio, More, then Music, on the phone and tap Allow."
        elif _still():
            said += " I'm being kept still now, though: say \"you can move again\" first."
    return 200, {"ok": True, "said": said, "changed": out is not None, "view": view()}


def _hears_phone() -> bool:
    """False only when the phone asking said it may not hear its own sound."""
    try:
        import jarvis_surface
        return jarvis_surface.face().get("ear") != "0"
    except Exception:
        return True


# What "no background" and "get rid of the mini agent" put away, so "bring ...
# back" restores exactly that and not the defaults.
_HIDDEN = {"scenery": {"place": "none", "holidays": False, "follow_place": "no"},
           "little": {"agents": "off", "helpers": "0"}}
_SHOWN = {"scenery": {"place": "home", "holidays": True},          # nothing saved
          "little": {"agents": "full", "helpers": "1"}}


def _hidden() -> dict:
    got = _doc().get("hidden")
    got = got if isinstance(got, dict) else {}
    return {g: {k: x for k, x in got[g].items() if k in _HIDDEN[g] and valid(_BY_ID[k], x)}
            for g in _HIDDEN if isinstance(got.get(g), dict)}


def _forget_hidden(*keys) -> None:
    old = _hidden()
    new = {g: {k: x for k, x in kept.items() if k not in keys} for g, kept in old.items()}
    if new != old:
        _write(hidden=new)


def _remember(group: str, before: dict, saved: dict, keys) -> None:
    """Keep what was there before a hide. `saved` is the record from before it:
    said twice, the second one must not save the hidden state over the first."""
    after = options()
    if all(after[k] == before[k] for k in keys):
        return
    kept = dict(saved.get(group, {}))
    for k in keys:
        if not (before[k] == _HIDDEN[group][k] and k in kept):
            kept[k] = before[k]
    _write(hidden={**_hidden(), group: kept})


def _restore(group: str, said: str) -> tuple:
    kept = _hidden().get(group, {})
    if not kept:
        v = options()
        kept = {k: x for k, x in _SHOWN[group].items() if v[k] == _HIDDEN[group][k]}
    # follow_place last: picking a place can change it.
    code, out = _set_all({k: kept[k] for k in _HIDDEN[group] if k in kept}, said)
    if out.get("ok"):
        _write(hidden={g: x for g, x in _hidden().items() if g != group})
    return code, out


def _set_all(changes: dict, said: str) -> tuple:
    """Several options for one sentence, then one short line about it."""
    before = options()
    for key, value in changes.items():
        code, out = set_option(key, value)
        if not out.get("ok"):
            return code, out
    return 200, {"ok": True, "said": said, "changed": options() != before, "view": view()}


def _scenery(on: bool) -> tuple:
    """"No background" and back: the place behind the face and the holiday
    decorations together, the same two settings as Face studio's."""
    if on:
        return _restore("scenery", "Your background and holiday decorations are as they were. "
                                   "Say \"no background\" to remove them.")
    before, saved = options(), _hidden()
    code, out = _set_all({"place": "none", "holidays": False},
                         "No background or holiday decorations now. Say \"bring back the background\" to undo.")
    if out.get("ok") and follows(options(), "place"):
        set_option("follow_place", "no")       # or the weather would put one back
    if out.get("ok"):
        _remember("scenery", before, saved, ("place", "holidays", "follow_place"))
    return code, out


def _act(body: dict) -> tuple:
    if "scenery" in body:
        return _scenery(bool(body["scenery"]))
    if "little" in body:
        if body["little"]:
            return _restore("little", "The mini agent is back. Say \"get rid of the mini agent\" to hide it.")
        before, saved = options(), _hidden()
        code, out = _set_all({"agents": "off", "helpers": "0"},
                             "The mini agent is hidden; only its picture, not any work. Say \"bring back the mini agent\" to undo.")
        if out.get("ok"):
            _remember("little", before, saved, ("agents", "helpers"))
        return code, out
    # "No background" on a holiday means its decorations too.
    if body == {"place": "none"} and now()["holiday"]:
        return _scenery(False)
    if "music" in body:
        return _music(*body["music"])
    if "no_skin" in body:
        return 200, {"ok": True, "changed": False, "said":
                     f"The {CHARACTERS.get(body['no_skin'], '')} has no skin to change. " * (body["no_skin"] in CHARACTERS)
                     + "Skin tones are for the " + ", ".join(CHARACTERS[f] for f in PEOPLE[:-1])
                     + f" and {CHARACTERS[PEOPLE[-1]]}. Pick one of them first, or name them."}
    if body == {"trick": True} and _still():
        return 200, {"ok": True, "changed": False, "said": KEPT_STILL}
    if body == {"place": "next"}:
        ids = [i for i in PLACES if i not in ("none", "atlas")]
        cur = options()["place"]
        body = {"place": ids[(ids.index(cur) + 1) % len(ids)] if cur in ids else "home"}
    if body == {"item": "next"}:
        ids = [i for i in WEAR if i not in ("none", "atlas")]
        body = {"item": _next(ids, options()["item"])}
    if "follows" in body:
        return _follow_part(*body["follows"])
    if body == {"follow": True}:            # said plainly: all of it, also a part told to stay out earlier
        for p in ("follow_item", "follow_place"):
            if options()[p] == "no":
                set_option(p, "unless")
        code, out = set_option("follow", True)
        return code, {**out, "said": follow_said(options())} if out.get("ok") else out
    put_away = (options(), _hidden()) if body == {"place": "none"} else None
    if body in ({"item": "none"}, {"place": "none"}):
        # Said, not pressed: "take it off" means off, not something else on.
        part = next(iter(body))
        v = options()
        if v["follow"] and v[part] != "none" and v["follow_" + part] != "no" and not (part == "item" and now()["holiday"]):
            set_option(part, "none")
    if body == {"both": "atlas"}:
        set_option("place", "atlas")
        code, out = set_option("item", "atlas")
        return code, {**out, "said": "I'll pick the place and what to wear.", "changed": True} if out.get("ok") else out
    day = now()["holiday"]
    if body == {"item": "none"} and day and options()["item"] in ("none", "atlas"):
        # What it wears today came with the holiday, not from "Wearing".
        set_option("item", "none")
        if follows(options(), "item"):
            set_option("follow_item", "no")
        code, out = set_option(f"hol_{day}", False)
        name = HOLIDAYS[day][0]
        return code, {**out, "said": f"Took it off. The {name} look is off now; say \"turn on the {name} look\" "
                                     "to have it back."} if out.get("ok") else out
    code, out = handle_post(body)
    if put_away and out.get("ok"):
        _remember("scenery", *put_away, ("place", "follow_place"))
    return code, out


def _checkin_in_use() -> bool:
    """Whether the day or the weather shows on the face right now: the last look
    worked out, compared with what the owner would see with following off."""
    try:
        v = options()
        plain = {"item": ("none", "own", "atlas"), "place": ("none", "home", "atlas")}
        with _LOCK:
            look = {p: _NOW["look"].get(p, ("",))[0] for p in plain}
        return shown_face() in MOVES and any(follows(v, p) and look[p] not in ("", v[p], *plain[p]) for p in plain)
    except Exception:
        return False


#: The one question Atlas may ask about following the day and weather, once it
#: has shown on a few days (jarvis_offers.py decides when, and reads this).
#: Each last item is a sentence `hear` already knows.
CHECK_INS = (*CHECK_INS, {
    "id": "face-weather", "family": "face", "since": "2026-12-24",
    "ask": "I've been dressing for the day and weather. Do you like it?",
    "keys": ("follow", "follow_item", "follow_place"),
    "words": ("weather look", "weather outfit", "day and weather", "weather"),
    "keep": "Great, it stays.",
    "off": "stop following the weather",
    "tweaks": (("Outfit only", "just the outfit|only the outfit|not the background|no background", "don't change your background with the weather"),
               ("Background only", "just the background|only the background|no outfits|not the outfit", "don't change your outfit with the weather")),
    "in_use": _checkin_in_use,
},)
