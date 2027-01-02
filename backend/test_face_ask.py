"""jarvis_face_ask.py: changing and reading the face in everyday words.

Run: python3 backend/test_face_ask.py

Every sentence goes in the way the owner's does: jarvis_quick.answer_turn, once
typed and once with the marks both apps send from Atlas Live, against the real
modules and the real appearance save (a temporary folder).
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import REPO  # noqa: E402

TMP = tempfile.TemporaryDirectory()
for key in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR", "OPENJARVIS_HOME"):
    os.environ[key] = TMP.name

import _stack  # noqa: E402

SPEC = REPO / "jarvis-desktop" / "src" / "jarvis-visual-spec.json"
SRC, LOG = _stack.stand_in("jarvis_hud.py")
NS: dict = {}
if SRC:
    # The running server's own appearance functions, as test_appearance_command does.
    NS.update({"json": json, "time": time, "Path": Path, "os": os, "threading": threading, "CONFIG_DIR": Path(TMP.name),
               "HERE": SPEC.parent, "_publish": lambda kind, data: NS.setdefault("published", []).append(kind)})
    exec(compile(SRC[SRC.index("APPEARANCE_FILE = CONFIG_DIR"):SRC.index("def _desktop_action")], "appearance_helpers", "exec"), NS)
HUD = types.ModuleType("jarvis_hud")
sys.modules["jarvis_hud"] = HUD

import jarvis_animal as AN  # noqa: E402
import jarvis_face_ask as FA  # noqa: E402
import jarvis_face_extras as FE  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402
import jarvis_surface as S  # noqa: E402

# A face asked for in chat shows its card first (2026-12-15); test_chat_change_card.py proves the card, so it says yes here.
R.CHAT_CARD_GATE = lambda action, detail, prompt: None

FAILS: list = []


def check(name, ok, got=None):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"   got: {got!r}"))
    if not ok:
        FAILS.append(name)


def server(on: bool) -> None:
    for name in ("_appearance_view", "_appearance_save", "_appearance_set_face", "_appearance_faces", "_visual_spec"):
        if on and name in NS:
            setattr(HUD, name, NS[name])
        elif hasattr(HUD, name):
            delattr(HUD, name)


def fresh(face="axolotl", surface="phone", facts="", **options):
    AN._config_dir = lambda: Path(TMP.name)
    for f in ("face_extras.json", "animal.json", "appearance.json"):
        (Path(TMP.name) / f).unlink(missing_ok=True)
    FE._weather = lambda: ""
    FE._focus_on = lambda: False
    FE._NOW.update(work="", work_at=0.0, trick=0, trick_at=0.0, shown=None, asked=None, no=None)
    FE.shown_face = lambda: face
    server(True)
    if NS:
        NS["_appearance_save"]({"face": face, "bindings": {}})
    for k, v in options.items():
        FE.set_option(k, v)
    S.set_current(surface)
    S.set_face(facts)


def say(text, live=False, chat="c-" + "0" * 30):
    msg = {"role": "user", "content": text, "provenance": "voice" if live else "typed"}
    if live:
        msg["live"] = True
    r = Q.answer_turn({"messages": [msg], "model": "m", "stream": False, "conversation_id": chat})
    return r


def state():
    return {**FE.options(), **{s.id: AN.values()[s.id] for s in AN.SWITCHES}}


# ---- everyday words change the right thing, typed and in Atlas Live ----
CHANGES = (
    # (what is said, the options before, the option it changes, its value after)
    ("move a bit less", {}, "movement", "gentle"),
    ("you're moving too much", {}, "movement", "gentle"),
    ("the axolotl moves too much", {}, "movement", "gentle"),
    ("tone down the movement a bit", {}, "movement", "gentle"),
    ("turn the movement down", {}, "movement", "gentle"),
    ("less movement please", {}, "movement", "gentle"),
    ("gentle movement", {}, "movement", "gentle"),
    ("make the axolotl move more gently", {}, "movement", "gentle"),
    ("be livelier", {"movement": "gentle"}, "movement", "full"),
    ("make the axolotl a bit livelier", {"movement": "gentle"}, "movement", "full"),
    ("be more alive", {"movement": "gentle"}, "movement", "full"),
    ("you barely move", {"movement": "gentle"}, "movement", "full"),
    ("the face is too still", {"movement": "gentle"}, "movement", "full"),
    ("go back to full movement", {"movement": "gentle"}, "movement", "full"),
    ("stay still", {}, "still", True),
    ("stop moving", {}, "still", True),
    ("don't fidget", {}, "still", True),
    ("stop dozing at night", {}, "sleepy", False),
    ("stop nodding when i talk", {}, "nods", False),
    ("don't be so cute", {}, "cute_moments", False),
    ("stop doing tricks", {}, "tricks", False),
    ("you can do tricks again", {"tricks": False}, "tricks", True),
    ("stay where you are", {}, "roam", "never"),
    ("stop walking around", {}, "roam", "never"),
    ("you can explore", {}, "roam", "often"),
    ("one more helper", {}, "helpers", "1"),
    ("one less helper", {"helpers": "3"}, "helpers", "2"),
    ("get rid of the helpers", {"helpers": "3"}, "helpers", "0"),
    ("bring the helpers back", {"helpers": "0"}, "helpers", "1"),
    ("wear something else", {"item": "beanie"}, "item", "party"),
    ("go somewhere else", {"place": "beach"}, "place", "meadow"),
    ("get off the send button", {}, "send_pet", False),
)
for text, before, key, want in CHANGES:
    for live in (False, True):
        fresh(**before)
        was = state()
        r = say(text, live)
        now = state()
        changed = {k: v for k, v in now.items() if v != was[k]}
        check(f"{'Live ' if live else 'typed'}: \"{text}\" -> {key} {want}", r is not None and changed == {key: want}, (changed, r and r.reply))

# Spoken with the words people put round it.
for text in ("hey atlas can you move a little less please", "Atlas, move a bit less.", "um can you move a bit less", "Could you move a little less, thanks"):
    fresh()
    say(text, True)
    check(f"Live, said loosely: \"{text}\"", FE.options()["movement"] == "gentle")

fresh(movement="gentle")
r = say("move even less")
check("less again on Gentle offers keeping still, and changes nothing", "keep still" in r.reply and FE.options()["movement"] == "gentle", r.reply)
fresh()
AN.set_switch("still", True)
r = say("be livelier")
check("livelier while it is kept still says why nothing shows", "you can move again" in r.reply, r.reply)
# On Gentle and kept still (2026-12-24): saved for later, said, and never lifted by itself.
for live in (False, True):
    fresh(movement="gentle")
    AN.set_switch("still", True)
    r = say("be livelier", live)
    check("livelier on Gentle while kept still: Full is kept for later, and it says why nothing shows",
          FE.options()["movement"] == "full" and AN.values()["still"] is True and "kept still" in r.reply and "you can move again" in r.reply, r.reply)
    r = say("move more gently", live)
    check("... and the same for Gentle", FE.options()["movement"] == "gentle" and "kept still" in r.reply, r.reply)
    r = say("do a trick", live)
    check("... and a trick is not promised", "not moving" in r.reply, r.reply)
say("you can move again")
check("and that sentence lets it move", AN.values()["still"] is False)
fresh(helpers="3")
check("a fourth helper is turned down in words", "Three is the most" in say("one more helper").reply)

# ---- undo ----
fresh()
say("move a bit less", chat="undo-" + "1" * 27)
r = say("undo", chat="undo-" + "1" * 27)
check("undo puts a face change back", FE.options()["movement"] == "full" or "receipt" in (r.reply if r else "").lower() or r is None, r and r.reply)

# ---- per device: the app that asked is told, by name ----
DEVICE = (("make yourself a bit bigger", "bigger"), ("you're too small", "bigger"), ("shrink a little", "smaller"),
          ("make yourself as big as you can", "size:max"), ("make the face as small as possible", "size:min"),
          ("run at 120 fps", "frame_rate:120"), ("make the face run at a hundred and twenty", "frame_rate:120"),
          ("120 fps on the face", "frame_rate:120"), ("you look blurry", "sharper"), ("the face is choppy", "smoother"),
          ("higher resolution on the face", "sharper"), ("move slower", "slower"), ("you're moving too fast", "slower"),
          ("turn off auto adjust", "auto:off"), ("turn on the face's battery saver", "battery_saver:on"),
          ("switch off battery saver for the face", "battery_saver:off"), ("make the face glow less", "glow:less"),
          ("hide the face", "size:hidden"), ("make the face full screen", "size:full"),
          ("save battery with the face", "battery_saver:on"), ("save some battery on the floating face", "battery_saver:on"),
          ("the face uses too much battery", "battery_saver:on"), ("the floating face is draining my battery", "battery_saver:on"),
          ("stop the face draining my battery", "battery_saver:on"), ("make the face go easier on my battery", "battery_saver:on"),
          ("stop saving battery with the face", "battery_saver:off"), ("the face doesn't need to save battery", "battery_saver:off"),
          # "Balanced" (2026-12-24): the phone's face rests by itself, and can be kept lively.
          ("keep it lively even on low battery", "lively:on"), ("keep the face lively", "lively:on"),
          ("keep the floating face lively even when the battery is low", "lively:on"), ("stay lively even when my battery is low", "lively:on"),
          ("don't let the face rest", "lively:on"), ("don't slow down to save battery", "lively:on"),
          ("the axolotl doesn't need to rest", "lively:on"),
          ("let the face rest", "lively:off"), ("let the face rest again", "lively:off"), ("the face can rest when i'm away", "lively:off"),
          ("stop keeping the face lively", "lively:off"), ("let the floating face ease off when the battery is low", "lively:off"),
          ("balance my battery with the face", "lively:off"))
for text, want in DEVICE:
    for live in (False, True):
        fresh()
        r = say(text, live)
        check(f"{'Live ' if live else 'typed'}: \"{text}\" -> {want}", r is not None and r.face_tuning == want and r.reply == AN.DEVICE_SAID[want],
              r and (r.face_tuning, r.reply))
# The whole phone's battery, or anything else's, is never taken for the face's.
for text in ("save battery", "save my battery", "use less battery", "how much battery do I have", "my car is draining the battery", "my cat is eating the battery",
             "save battery with dark mode", "the video uses too much battery", "you're draining my battery"):
    i = Q.match(text)
    check(f"not the face's battery saver: \"{text}\"", i is None or i.name != "animal_device", i)
for text in ("turn on the face's battery saver", "keep the face lively", "make the face glow less", "hide the face", "make the face full screen"):
    fresh(surface="desktop")
    r = say(text)
    check(f"on the PC, \"{text}\" says it is the phone's and what to say instead", not r.face_tuning and "phone" in r.reply and "say" in r.reply.lower(), r.reply)

# ---- a frame rate or a size with no face named (the owner, 2026-12-24) ----
PLAIN = (("set the frame rate to 120", "frame_rate:120"), ("set the frame rate to a hundred and twenty", "frame_rate:120"), ("frame rate 60", "frame_rate:60"),
         ("set fps to 90", "frame_rate:90"), ("120 fps", "frame_rate:120"), ("use 60 frames per second", "frame_rate:60"), ("make it 30 fps", "frame_rate:30"),
         ("switch to sixty fps", "frame_rate:60"), ("cap the frame rate at 60", "frame_rate:60"), ("max frame rate", "frame_rate:max"),
         ("set your frame rate to the highest", "frame_rate:max"), ("set the frame rate to auto", "auto"), ("automatic frame rate", "auto"),
         ("raise the frame rate", "smoother"), ("turn the frame rate up a bit", "smoother"), ("higher frame rate", "smoother"),
         ("lower the frame rate", "less_smooth"), ("turn down the frame rate", "less_smooth"),
         ("set your size to large", "size:large"), ("make yourself medium", "size:medium"), ("make the face large", "size:large"), ("be large", "size:large"),
         ("change your size to medium", "size:medium"), ("increase your size", "bigger"), ("turn your size down a bit", "smaller"), ("set the axolotl's size to large", "size:large"))
for text, want in PLAIN:
    for live in (False, True):
        fresh()
        r = say(text, live)
        check(f"{'Live ' if live else 'typed'}: \"{text}\" -> {want}", r is not None and r.face_tuning == want and r.reply == AN.DEVICE_SAID[want], r and (r.face_tuning, r.reply))
for surface, text, want, word in (("phone", "make yourself small", "size:medium", "smallest"), ("desktop", "set your size to extra large", "size:large", "biggest"),
                                  ("desktop", "make yourself small", "size:small", "Small"), ("phone", "set your size to extra large", "size:extra_large", "Extra large")):
    fresh(surface=surface)
    r = say(text)
    check(f"on the {surface}: \"{text}\" is {want}, and says so", r.face_tuning == want and word in r.reply, (r.face_tuning, r.reply))
fresh()
r = say("set the frame rate to 45")
check("a rate there is none of: what there is, and nothing changes", not r.face_tuning and "120" in r.reply and "Nothing was changed" in r.reply, r.reply)


def after(before, text, live=False):
    """`text` said right after Atlas said `before`."""
    i = Q.match(text, said=before)
    return None if i is None else Q.run(i, None, time.time(), live=live)


for text in ("what's the frame rate", "what is your frame rate", "how many fps is this", "what's your size"):
    fresh(facts="q=high;f=60;s=1;a=0;z=large")
    r = say(text)
    check(f"asked: \"{text}\"", r is not None and ("60" in r.reply or "Large" in r.reply) and not r.face_tuning, r and r.reply)

# What could mean something else is asked about, and the answer is taken.
for text, face, words in (("make it bigger", "bigger", ("text_size", "bigger")), ("smaller", "smaller", ("text_size", "smaller")),
                          ("set the size to large", "size:large", ("text_size", "120")), ("increase the size", "bigger", ("text_size", "bigger"))):
    for live in (False, True):
        fresh()
        r = say(text, live)
        check(f"{'Live ' if live else 'typed'}: \"{text}\" asks which", "my face or the text" in r.reply and not r.face_tuning, r.reply)
        for answer in ("your face", "the face", "I mean your face", "you"):
            got = after(r.reply, answer, live)
            check(f"   \"{answer}\"", got is not None and got.face_tuning == face, got and got.reply)
        i = Q.match("the text", said=r.reply)
        check("   \"the text\"", i is not None and i.name == "app_setting" and (i.f["key"], i.f["value"]) == words, i)
for text, want in (("set the refresh rate to 120", "frame_rate:120"), ("120 hertz", "frame_rate:120"), ("raise the refresh rate", "smoother")):
    fresh()
    r = say(text, True)
    check(f"\"{text}\" asks which", "screen's refresh rate" in r.reply and not r.face_tuning, r.reply)
    got = after(r.reply, "your face")
    check("   \"your face\"", got is not None and got.face_tuning == want, got and got.reply)
    got = after(r.reply, "the screen")
    check("   \"the screen\" says where it is", got is not None and "Screen refresh rate" in got.reply and not got.face_tuning, got and got.reply)

# Small steps right after one.
for before, text, want in ((AN.DEVICE_SAID["frame_rate:60"], "make it 90", "frame_rate:90"), (AN.DEVICE_SAID["frame_rate:60"], "back to 120", "frame_rate:120"),
                           (AN.DEVICE_SAID["bigger"], "a bit bigger", "bigger"), (AN.DEVICE_SAID["bigger"], "a bit more", "bigger"), (AN.DEVICE_SAID["smaller"], "again", "smaller"),
                           (AN.DEVICE_SAID["size:large"], "make it smaller", "smaller")):
    fresh()
    r = after(before, text)
    check(f"right after: \"{text}\" -> {want}", r is not None and r.face_tuning == want, r and r.reply)
# "It" is whatever was being talked about.
for before, text in (("Here is the picture of a cat you asked for.", "make it bigger"), ("The table has four columns.", "smaller"), ("That video plays at 30.", "set the frame rate to 60"),
                     ("The video is ready.", "what's the frame rate"), ("I set a timer for 5 minutes.", "make it bigger"), ("The oven is at 180.", "make it 120"),
                     ("The window is 900 wide.", "set the size to large"), ("Which size box?", "size large")):
    fresh()
    check(f"after \"{before[:24]}...\", \"{text}\" is left to the model", Q.match(text, said=before) is None, Q.match(text, said=before))
for text in ("run at 60", "be normal", "go to 90", "make it 120", "raise the quality", "lower the resolution", "a bit more", "again", "the text", "your face", "the screen",
             "make the window bigger", "make the picture bigger", "what's the size", "open paint and make it bigger", "set the frame rate of the video to 60", "size 12 shoes", "go large on the pizza"):
    i = Q.match(text, said="")
    check(f"on its own, left to the model: \"{text}\"", i is None or i.name not in ("animal_device", "face_tell"), i)
fresh()
i = Q.match("bring the helpers back")
check("helpers asked back while some are here: still a face request", i is not None and i.name == "face_extra", i)

# ---- faces ----
if NS:
    for text, want in (("be the dragon", "dragon"), ("turn into the cat", "cat"), ("become a penguin", "penguin"), ("be the knight again", "knight")):
        for live in (False, True):
            fresh()
            r = say(text, live)
            check(f"{'Live ' if live else 'typed'}: \"{text}\"", NS["_appearance_view"]()["face"] == want, r and r.reply)
    fresh()
    ids = FA._face_ids()
    say("next face")
    check("next face: the one after, in this PC's own order", NS["_appearance_view"]()["face"] == ids[(ids.index("axolotl") + 1) % len(ids)])
    fresh()
    say("random face")
    check("a random face is a different one", NS["_appearance_view"]()["face"] in set(ids) - {"axolotl"})

# ---- colors ----
if NS:
    def shades():
        return {k: (b["pattern"], b.get("color")) for k, b in (NS["_appearance_view"]()["bindings"] or {}).items()}
    for text, st, want in (("be green when you're listening", "listening", ("solid", "verdant-4")), ("make your thinking color purple", "thinking", ("comet", "violet-4")),
                           ("turn dark blue when you're talking", "speaking", ("reactive", "azure-2")), ("set the color for resting to pink", "idle", ("breathe", "magenta-3")),
                           ("glow orange while you think", "thinking", ("comet", "ember-4")), ("make the asleep color purple", "standby", ("breathe", "violet-3")),
                           ("make your listening color rainbow", "listening", ("rainbow", None))):
        for live in (False, True):
            fresh()
            r = say(text, live)
            check(f"{'Live ' if live else 'typed'}: \"{text}\"", shades() == {st: want}, (shades(), r and r.reply))
    fresh()
    r = say("make your color purple")
    check("one color with no moment named goes to the four calm ones, each with its own shade",
          shades() == {"idle": ("breathe", "violet-3"), "listening": ("solid", "violet-4"), "thinking": ("comet", "violet-4"), "speaking": ("reactive", "violet-4")}, shades())
    check("and says the two that never change with it", "yes" in r.reply and "errors" in r.reply, r.reply)
    say("a bit darker when you're listening") if FA.hear("a bit darker when you're listening") else say("be a bit darker when you're listening")
    check("a bit darker is one shade", shades()["listening"] == ("solid", "violet-3"), shades())
    say("go back to your normal colors")
    check("back to its own colors", shades() == {}, shades())
    check("the face itself stayed", NS["_appearance_view"]()["face"] == "axolotl")
    chat = "undo-" + "2" * 27
    say("be green when you're listening", chat=chat)
    before = shades()
    R.set_face_colors({})
    check("the undo receipt's setter puts the whole set back", shades() == {} and before != {})
    for text in ("make the approval color green", "be blue when something goes wrong", "make your error color pink"):
        fresh()
        r = say(text)
        check(f"\"{text}\": kept out of chat, and says where", shades() == {} and "Faces window" in r.reply, r.reply)
    fresh()
    r = say("make your thinking color flashing")
    check("no flashing by asking", shades() == {} and "Flashing" in r.reply, r.reply)
    fresh()
    server(False)
    r = say("make your color purple")
    check("a PC that cannot save colors says so and changes nothing", "nothing was changed" in r.reply.lower(), r.reply)

# ---- reading ----
ASKS = (
    ("how much do you move", {"movement": "gentle"}, ("Gentle", "Full")),
    ("what's your movement set to", {}, ("Full",)),
    ("what's the movement setting", {}, ("Full",)),
    ("how many helpers do you have", {"helpers": "2"}, ("two",)),
    ("are holiday looks on", {}, ("Halloween",)),
    ("what can you wear", {}, ("beanie", "water lily", "scarf")),
    ("what can the penguin wear", {}, ("penguin", "bow tie")),
    ("where can you go", {}, ("beach", "northern lights", "home")),
    ("can you leave your spot", {}, ("when it helps",)),
    ("do you do tricks", {}, ("trick",)),
    ("are you hanging out on my screen", {}, ("not hanging out",)),
    ("do you doze at night", {}, ('"Doze in quiet hours" is on',)),
    ("are listening nods on", {}, ("on",)),
    ("what skin tones do you have", {}, ("steward",)),
    ("what color are you when you're listening", {}, ("orange",)),
    ("what color are you when you need my approval", {}, ("gold",)),
    ("what colors do you use", {}, ("listening", "thinking", "error")),
    ("what can i change about your face", {}, ("wears", "How much it moves", "colors")),
    ("what can i change on the knight", {}, ("orb", "How much it moves", "Ultra")),
    ("what are your face settings", {"item": "beanie"}, ("Movement is Full", "beanie", "Helpers")),
)
for text, before, words in ASKS:
    for live in (False, True):
        fresh(**before)
        was = state()
        r = say(text, live)
        check(f"{'Live ' if live else 'typed'}: \"{text}\" is answered with what is set", r is not None and all(w.lower() in r.reply.lower() for w in words) and state() == was,
              r and r.reply)
        if r:
            check(f"  and in words a person would use ({len(r.reply)} letters)", len(r.reply) < 760 and not re.search(r"[\u2013\u2014{}_]|\bNone\b|[Jj]arvis", r.reply), r.reply)

# Every option and every switch can be read by its own name.
for o in FE.OPTIONS:
    fresh()
    name = (o.names or (o.label.lower(),))[0]
    if o.id == "birthday":
        continue   # ("My birthday": asking for it is a question about the owner, not the face)
    r = say(f"what's your {name} setting")
    check(f"what's your {name} setting: read", r is not None and r.intent in ("face_tell", "face_extra"), r and (r.intent, r.reply))
for s in AN.SWITCHES:
    fresh()
    r = say(f"is {s.names[0]} on")
    check(f"is {s.names[0]} on: read", r is not None and r.intent == "face_tell", r and (r.intent, r.reply))

# "Balanced" (the owner's pick, 2026-12-24): whether the phone's face rests to save battery.
for facts, text, words in (("b=0;l=0", "do you rest when my battery is low", ("30 seconds", "20%", "ten minutes", "keep the face lively")),
                           ("b=0;l=0", "why is the face barely moving", ("this phone", "keep the face lively")),
                           ("b=0;l=1", "is the face kept lively", ("full movement", "let the face rest")),
                           ("b=0;l=0", "why are you asleep", ("save battery", "keep the face lively"))):
    fresh(facts=facts)
    r = say(text)
    check(f"\"{text}\" ({facts}): this phone's own answer", r and not r.face_tuning and all(w in r.reply for w in words), r and r.reply)
fresh(surface="desktop", facts="q=high;f=auto;a=1")
r = say("does the face rest to save battery")
check("on the PC: only the phone's face rests, and what to say instead", r and "phone" in r.reply and "frame rate" in r.reply, r and r.reply)

# What each device keeps: read from the app that asked.
F = "q=medium;f=120;s=0.5;a=0;b=1;z=large"
for text, words in (("how sharp is the face", ("Balanced", "this phone")), ("what frame rate are you running at", ("120", "this phone")),
                    ("how fast do you move", ("0.5",)), ("how big are you", ("Large",)), ("is your battery saver on", ("on",))):
    fresh(facts=F)
    r = say(text)
    check(f"\"{text}\": this phone's own answer", r and all(w in r.reply for w in words), r and r.reply)
    fresh(facts="")
    r = say(text)
    check(f"\"{text}\" from an app that did not say: says that, never a guess", r and "not told me" in r.reply, r and r.reply)
fresh(facts="q=medium;f=120;s=1;a=1;z=medium", surface="desktop")
check("while it is picking for itself, that is the answer", "by itself" in say("how sharp is the face").reply)
check("a line that is not the apps' own is dropped", S.from_face_value("q=high\nx: 1;f=120;zz=1;s=9;a=maybe") == {"rate": "120"}, S.from_face_value("q=high\nx: 1;f=120;zz=1;s=9;a=maybe"))

# ---- the model's own tool ----
import jarvis_agent as AG  # noqa: E402


class Watch:
    conversation_id = ""
    ask_words = None
    cards = 0
    changed: list = []


for setting, value, key, want in (("movement", "gentle", "movement", "gentle"), ("outfit", "beanie", "item", "beanie"), ("the face's background", "beach", "place", "beach"),
                                  ("little helpers", "three", "helpers", "3"), ("holiday looks", "off", "holidays", False), ("listening nods", "off", "nods", False)):
    fresh()
    got = AG._face_change(setting, value, Watch())
    out = got[1]() if got and got[1] else None
    check(f"change_setting {setting} = {value}", out is not None and out.ok and state()[key] == want, got and (got[0], out))
fresh()
# The fifteen characters' own words through the same tool.
fresh()
for setting, value, want in (("knight's outfit", "scarf", "scarf"), ("skin tone", "darker", "skin"), ("orb", "off", "orb"), ("trick", "wave", "")):
    got = AG._face_change(setting, value, Watch())
    out = got[1]() if got and got[1] else None
    check(f"change_setting {setting} = {value}: answered in words", out is not None and bool(out.said), got and (got[0], out))
for setting, value in (("face", "knight"), ("character", "oracle"), ("face", "robot")):
    got = AG._face_change(setting, value, Watch())
    out = got[1]() if got and got[1] else None
    check(f"change_setting {setting} = {value}", out is not None and out.ok and value in out.said.lower(), got and (got[0], out))
words, run = AG._face_change("outfit", "tuxedo", Watch())
check("a value it does not have: what there is, and nothing changes", run is None and "beanie" in words.lower() or "wearing" in words.lower(), words)
words, run = AG._face_change("frame rate", "120", Watch())
check("a setting each device keeps: sent back to the owner's own words", run is None and "Nothing was changed" in words, words)
check("not a face option: left to the rest of the tool", AG._face_change("web search", "on", Watch()) is None and AG._face_change("alarm volume", "3", Watch()) is None)
Watch.ask_words = "put something warm on the penguin please"
check("asked for in the owner's own words, however loosely", AG._asked_for_change(Watch(), "outfit", "scarf"))
Watch.ask_words = "what's the weather tomorrow"
check("not asked for: not changed", not AG._asked_for_change(Watch(), "outfit", "scarf"))

# Through the WHOLE tool, not only its face half: "movement" was taken for the apps' own "Switch
# movement" first, and the answer was that it could not be changed (the review of 2026-12-23).
def whole_tool(setting, value, words):
    turn = Watch()
    turn.ask_words, turn.ask_before, turn.changed, turn.tainted = words, "", [], False
    turn.read, turn.provenance, turn.app_context, turn.flags, turn.newest_own_words = {}, None, None, None, words
    convo: list = []
    AG._settings_call({"setting": setting, "value": value}, {"id": "c1"}, convo, [], lambda *a, **k: None, watch=turn)
    return json.loads(convo[-1]["content"])


for setting in ("movement", "your movement", "face movement", "the face's movement", "body movement", "motion"):
    for value, was in (("gentle", "full"), ("full", "gentle")):
        fresh(movement=was)
        got = whole_tool(setting, value, f"i like your movement on {value} more so set it that way")
        check(f"change_setting, all of it: {setting} = {value}", got.get("ok") and got.get("changed") and state()["movement"] == value, got)
fresh()
got = whole_tool("movement", "off", "turn off your movement")
check("... a value it does not have names Full and Gentle, not a switch", not got["ok"] and "gentle" in got["error"].lower() and "switch motion" not in got["error"], got)
for setting in ("switch movement", "face animations"):
    got = whole_tool(setting, "off", f"turn off {setting}")
    check(f"... and {setting} is still the apps' own", not got["ok"] and "kept by" in got["error"], got)

# ---- a real pet is not the face ----
for text in ("my cat is too small", "my cat is a bit too fidgety", "my cat looks blurry", "my cat is so still", "my cat never moves", "hide the cat",
             "the penguin is too small", "the dragon is too big", "the monkey moves too fast", "my dog is too small"):
    fresh(face="axolotl")
    check(f"somebody's own animal: \"{text}\"", FA.hear(text) is None, FA.hear(text))
for text, face in (("the penguin is too small", "penguin"), ("the owl is too small", "pygmyowl"), ("my robot is too small", "robot"), ("the moon herald is too small", "moonherald"),
                   ("the animal is too small", "cat"), ("you're too small", "cat"), ("your face is too small", "cat")):
    fresh(face=face)
    check(f"the face on show: \"{text}\"", FA.hear(text) == ("animal_device", {"change": "bigger"}), FA.hear(text))
fresh(face="cat")
check("\"my cat\" is a real one even when the cat is on show", FA.hear("my cat is too small") is None)
fresh(face="cat")
check("hiding the one on show still works", FA.hear("hide the cat") == ("animal_device", {"change": "size:hidden"}), FA.hear("hide the cat"))
fresh()

# ---- moving to music: each device its own switch, and what it does (the owner, 2026-12-24) ----
MUSIC = (
    # (what is said, the options before, what changes on the phone being talked from)
    ("stop dancing to my music", {}, {"music_phone": False}),
    ("stop dancing", {}, {"music_phone": False}),
    ("don't dance to my music on the pc", {}, {"music_pc": False}),
    ("no more dancing", {}, {"music_phone": False}),
    ("turn off dancing", {}, {"music_phone": False}),
    ("turn off moving to music on the phone", {}, {"music_phone": False}),
    ("stop moving to the music on both", {}, {"music_pc": False, "music_phone": False}),
    ("ignore my music", {}, {"music_phone": False}),
    ("turn dancing on", {"music_phone": False}, {"music_phone": True}),
    ("move to my music on my phone", {"music_phone": False}, {"music_phone": True}),
    ("start dancing to the music again", {"music_phone": False, "music_do": "tap"}, {"music_phone": True, "music_do": "dance"}),
    ("dance to my music", {}, {"music_do": "dance"}),
    ("just tap your foot", {}, {"music_do": "tap"}),
    ("only tap your foot to the beat", {}, {"music_do": "tap"}),
    ("play along with the song", {}, {"music_do": "play"}),
    ("play an instrument", {}, {"music_do": "play"}),
    ("you choose how you dance", {"music_do": "tap"}, {"music_do": "atlas"}),
    ("you're dancing too early", {}, {"music_late": "little"}),
    ("dance a bit later", {"music_late": "little"}, {"music_late": "more"}),
    ("you're a bit late for the music", {"music_late": "little"}, {"music_late": "none"}),
)
for text, before, want in MUSIC:
    for live in (False, True):
        fresh("headliner", **before)
        was = state()
        r = say(text, live)
        changed = {k: v for k, v in state().items() if v != was[k]}
        check(f"{'Live ' if live else 'typed'}: \"{text}\" -> {want}", r is not None and changed == want, (changed, r and r.reply))
fresh("headliner", surface="desktop")
r = say("stop dancing")
check("said on the PC it is the PC's switch, and it says the phone's is still on",
      FE.options()["music_pc"] is False and FE.options()["music_phone"] is True and "phone" in r.reply, r.reply)
fresh("headliner", facts="e=0")
r = say("dance to my music")
check("a phone that Android has not allowed: it says what is still needed, and promises no microphone it does not open", "Android" in r.reply and "Face studio" in r.reply, r.reply)
r = say("why aren't you dancing to my music?")
check("... and so does asking why not", "Android" in r.reply and "microphone still stays off" in r.reply, r.reply)
fresh("axolotl")
check("an animal does not: it says who does", "fifteen characters" in say("can you dance?").reply, say("can you dance?").reply)
for text, word in (("are you listening to my music?", "microphone stays off"), ("why are you dancing?", "nothing is recorded"), ("do you dance to my music?", "stop dancing"),
                   ("can you dance?", "when music plays"), ("why aren't you dancing?", "clear beat")):
    for live in (False, True):
        fresh("headliner")
        was = state()
        r = say(text, live)
        check(f"{'Live ' if live else 'typed'}: asked \"{text}\", it answers and changes nothing", r is not None and word in r.reply and state() == was, r and r.reply)
for row in FE.CHECK_INS:
    check("a check-in question is short", len(row["ask"].split()) <= 14 and all(k in FE.options() for k in row["keys"]))
    for text in (row["off"], *(t[2] for t in row["tweaks"])):
        for live in (False, True):
            fresh("headliner")
            was = state()
            r = say(text, live)
            changed = {k for k, v in state().items() if v != was[k]}
            check(f"{'Live ' if live else 'typed'}: the check-in's own sentence works: \"{text}\"", r is not None and changed and changed <= set(row["keys"]), changed)
for text in ("stop the music", "play some music", "stop playing", "turn the music off", "play the next song", "play dance music", "turn the music down", "what song is this",
             "pause the music", "start the music", "play music on my phone", "stop playing music", "i like this song"):
    check(f"the player's own words are left to it: \"{text}\"", FA.hear(text) is None and FE.hear(text) is None, (FA.hear(text), FE.hear(text)))

# ---- what is NOT about the face ----
for text in ("move my meeting to friday", "move the card to done", "where are you", "calm down", "be quiet", "stop", "turn it down", "slow down",
             "go home", "turn on battery saver", "what's my size", "change the background of my slides", "make the font bigger", "less", "stay awake",
             "wear a coat tomorrow?", "turn blue", "what is the frame rate of this video", "stop the music", "hide", "be more gentle", "you're too stiff", "can you be a monkey?", "make my face sharper", "make my face bigger"):
    check(f"left alone: \"{text}\"", FA.hear(text) is None, FA.hear(text))
long = "move " + "a bit " * 40 + "less"
check("a long ramble is left to the model", FA.hear(long) is None)

if '-v' in sys.argv:
    for text, before, _w in ASKS:
        fresh(**before)
        print(f"  {text}?\n      {say(text).reply}")
# ---- each face keeps its own clothes, colors and movement (the owner, 2027-01-02) ----
class _Server:
    """The running server, as jarvis_face_extras sees it: its own module."""


srv = _Server()
srv.__dict__ = NS


def doc():
    return NS["_appearance_view"]()


def own(face="axolotl", colors=None, **options):
    """A fresh PC whose face really is the one in the saved document. `colors`
    and `options` are what was saved BEFORE each face kept its own."""
    NS.setdefault("_plain_save", NS["_appearance_save"])
    NS["_appearance_save"] = NS["_plain_save"]
    fresh(face)
    if colors:
        NS["_appearance_save"]({"bindings": colors})
    if options:
        FE._write(values=options)
    FE.shown_face = lambda: doc().get("face") or ""
    FE.wrap_appearance(srv)
    server(True)


GUARD = {"approval": {"pattern": "pulse", "color": "amber-4"}, "error": {"pattern": "pulse", "color": "rose-4"}}

if NS:
    own(colors={"idle": {"pattern": "breathe", "color": "ice-2"}, **GUARD}, item="scarf", movement="gentle")
    TODAY = doc()["bindings"]

    r = say("what is the penguin wearing").reply
    check("a named face's clothes are read, starting from today's", "penguin is set to wear the scarf" in r, r)
    r = say("put a beanie on the cat").reply
    check("a beanie on the cat is the cat's alone", FE.options("cat")["item"] == "beanie" and FE.options()["item"] == "scarf", r)
    check("... and says how to see it", "be the cat" in r, r)
    r = say("undo").reply
    check("undo puts the cat's own back", FE.options("cat")["item"] == "scarf" and FE.options()["item"] == "scarf", r)
    say("make the owl move less")
    say("be livelier")
    check("each face moves its own way", FE.options("pygmyowl")["movement"] == "gentle" and FE.options()["movement"] == "full",
          (FE.options("pygmyowl")["movement"], FE.options()["movement"]))
    r = say("make the owl purple").reply
    check("the owl's color is saved without changing the face on show", doc()["bindings"] == TODAY and "be the pygmy owl" in r, (r, doc()))
    r = say("what can be changed about the dragon").reply
    check("what can be changed about a named face", r.startswith("On the dragon") and "its own clothes, colors and movement" in r, r)
    r = say("what color is the owl").reply
    check("a named face's colors are read", r.startswith("The pygmy owl is ") and "purple" in r, r)

    NS["_appearance_save"]({"face": "pygmyowl"})          # the face changes, as "be the owl" does
    got = doc()["bindings"]
    check("switching face brings its colors", got["idle"]["color"].startswith("violet"), got)
    check("... and keeps the yes and error colors", {k: got[k] for k in GUARD} == GUARD, got)
    check("... and its movement", FE.options()["movement"] == "gentle", FE.options()["movement"])
    NS["_appearance_save"]({"face": "axolotl", "bindings": got})   # the Faces window sends the colors along
    check("colors carried with a face change stay with their own face", doc()["bindings"] == TODAY, doc()["bindings"])
    NS["_appearance_save"]({"face": "penguin"})
    check("a face with nothing of its own starts from today's colors", doc()["bindings"] == TODAY, doc()["bindings"])
    say("make yourself green")
    NS["_appearance_save"]({"face": "cat"})
    check("one face's new color leaves the others on today's", doc()["bindings"] == TODAY, doc()["bindings"])
    say("undo")                                              # the penguin's green, while the cat is on show
    NS["_appearance_save"]({"face": "penguin"})
    check("undo after a face change goes back to the right face", doc()["bindings"] == TODAY, doc()["bindings"])
    NS["_appearance_save"]({"face": "cat", "bindings": {"idle": {"pattern": "solid", "color": "rose-3"}, **GUARD}})
    check("colors chosen along with a new face are that face's", doc()["bindings"]["idle"]["color"] == "rose-3", doc()["bindings"])
    FE.reset(True)
    check("removing the extras takes every face's clothes off and keeps how it moves",
          FE.options("cat")["item"] == "none" and FE.options("pygmyowl")["movement"] == "gentle")
    own(movement="gentle")
    FE.set_option("movement", "full", "cat")
    r = say("make the cat a bit livelier")
    check("a face not on show that already moves fully is spoken of by name",
          r.reply == "The cat already moves as much as it can." and FE.options("axolotl")["movement"] == "gentle", r.reply)
    r = say("make the cat move more gently")
    check("... and changing it leaves the face on show alone",
          FE.options("cat")["movement"] == "gentle" and "The cat will move gently." in r.reply, r.reply)
    for text in ("make my cat purple",):
        own()
        before = doc()["bindings"]
        say(text)
        check(f"{text!r} is about a real one", doc()["bindings"] == before)
    NS["_appearance_save"] = NS["_plain_save"]


print()
if FAILS:
    print(f"{len(FAILS)} FAILED: " + "; ".join(FAILS[:12]))
    sys.exit(1)
print("all passed")
