"""The play queue on the PC (jarvis_play_queue.py): "this, then that, then pause".

Reads the shared table the phone also reads (contract/play-queue-cases.json),
then drives the queue with a fake clock and fake players - nothing is opened,
nothing is paused, no Windows needed.

    python backend/test_play_queue.py
"""
import json
import sys
from pathlib import Path

import _where  # noqa: F401  - puts the shipped modules on the path
import jarvis_play_queue as PQ

FAILS = []


def check(name, cond, detail=""):
    if not cond:
        FAILS.append(name)
        print(f"FAIL {name}\n     {detail}")


def same(name, got, want):
    check(name, got == want, f"got  {got!r}\n     want {want!r}")


def shape(items):
    return [["wait", i.seconds] if i.kind == "wait" else ["play", i.app, i.link or i.query]
            for i in items]


# --- the shared table -------------------------------------------------------
CASES = Path(__file__).resolve().parent.parent / "contract" / "play-queue-cases.json"
if CASES.is_file():
    table = json.loads(CASES.read_text(encoding="utf-8"))
    apps = tuple(table["apps"])
    for row in table["starts"]:
        got = PQ.parse(row["say"], apps)
        if got is not None:
            got = ({"problem": got["problem"], "number": got["number"]} if "problem" in got
                   else {"items": shape(got["items"])})
        same(f"start: {row['say']}", got, row["expect"])
    for row in table["targets"]:
        same(f"target: {row['say']}", PQ.target_of(row["say"])[0], row["target"])
    for row in table["controls"]:
        got = PQ.control_of(row["say"], row["running"], apps)
        if got is not None:
            got = [got[0]] if len(got) == 1 else \
                [got[0], len(got[1]) if got[0] == "add" else got[1]]
        same(f"control: {row['say']} (running={row['running']})", got, row["expect"])
    PHONE = CASES.parents[1] / "jarvis-client/app/src/test/resources/contract/play-queue-cases.json"
    if PHONE.is_file():
        same("the phone's copy of the table is the same",
              PHONE.read_text(encoding="utf-8"), CASES.read_text(encoding="utf-8"))
else:
    print("Not run: contract/play-queue-cases.json is not beside this test")


# --- the queue, with a fake world -------------------------------------------
class World:
    def __init__(self):
        self.now = 1000.0
        self.players = []
        self.opened = []
        self.paused = []
        self.deps = PQ.Deps(open=lambda a: self.opened.append(a) or True,
                            players=lambda: [dict(p) for p in self.players],
                            pause=self._pause, clock=lambda: self.now, thread=False)

    def _pause(self, app):
        self.paused.append(app)
        for p in self.players:
            if p["app"] == app:
                p["playing"] = False

    def play(self, app, title, position=0.0, duration=200.0, playing=True):
        self.players = [p for p in self.players if p["app"] != app]
        self.players.append({"app": app, "title": title, "playing": playing,
                             "position_s": position, "duration_s": duration})

    def step(self, seconds=1.0):
        self.now += seconds
        PQ.tick(self.deps)

    def say(self, words, surface="hud"):
        return PQ.answer(words, surface=surface, deps=self.deps)


def fresh(words):
    PQ._QUEUE = None
    w = World()
    said = w.say(words)
    return w, said


w, said = fresh("play https://youtu.be/abc then Yellow by Coldplay on tidal "
                "then pause for 2 minutes then play Teardrop on youtube music")
same("starts and says so", said.startswith("Started a play queue on this PC:"), True)
same("a link is opened as given", w.opened, ["https://youtu.be/abc"])
w.step(1)
w.play("chrome", "A video", position=1, duration=300)
w.step(1)
w.play("chrome", "A video", position=298.5, duration=300)
w.step(1)
same("near the end: paused, so nothing else autoplays", w.paused, ["chrome"])
same("the next is a search page", w.opened[-1],
      "https://listen.tidal.com/search?q=Yellow%20by%20Coldplay")
w.step(30)
same("waits for the click", PQ._QUEUE.phase, "waiting_you")
same("and says which", "waiting for number 2" in w.say("what's in the queue"), True)
w.play("TIDAL", "Yellow", position=0, duration=270)
w.step(1)
w.play("TIDAL", "Sparks", position=1, duration=200)      # the player moved on
w.step(1)
same("a new title ends the item", PQ._QUEUE.index, 2)
same("and that player is paused", w.paused[-1], "TIDAL")
same("then the timed pause", PQ._QUEUE.phase, "pausing")
opened = len(w.opened)
w.step(60)
same("still pausing", len(w.opened), opened)
w.step(61)
same("after the pause the last thing opens", w.opened[-1],
      "https://music.youtube.com/search?q=Teardrop")
w.say("skip")
same("skipping the last one ends the queue", PQ.running(), False)

w, _ = fresh("play https://youtu.be/abc then Teardrop on tidal")
w.play("chrome", "Buy this thing", position=0, duration=15)     # an advert
w.step(1)
w.play("chrome", "Buy this thing", position=14, duration=15)
w.step(1)
w.play("chrome", "The real video", position=0, duration=600)
w.step(1)
same("an advert is not mistaken for the video", PQ._QUEUE.index, 0)
w.play("chrome", "The real video", position=50, duration=600, playing=False)
w.step(30)
same("paused by the owner: the queue waits", PQ._QUEUE.index, 0)
w.play("chrome", "The real video", position=599, duration=600, playing=False)
w.step(1)
w.step(3)
same("stopped at the end counts as finished", PQ._QUEUE.index, 1)

w, _ = fresh("play https://youtu.be/abc then Teardrop on tidal then Sparks on tidal")
w.play("chrome", "A video", position=1, duration=300)
w.step(1)
same("remove one still to come", w.say("remove number 3 from the queue").startswith("Removed."),
      True)
same("and it is gone", len(PQ._QUEUE.items), 2)
same("no such number", w.say("remove number 7 from the queue"),
      "There is no number 7 in the queue.")
w.say("add pause for 5 minutes to the queue")
same("add one", len(PQ._QUEUE.items), 3)
same("stop says so", w.say("stop the queue"), "Stopped the play queue.")
same("stop pauses what it started", w.paused, ["chrome"])
same("then skip is not ours", w.say("skip"), None)

w, _ = fresh("play https://youtu.be/abc then Teardrop on tidal")
w.step(PQ.MAX_AGE_S + 1)
same("a queue expires by itself", PQ.running(), False)

# Who is asking, and where.
PQ._QUEUE = None
w = World()
same("a phone without its own queue is told", w.say(
    "play Teardrop on tidal then Sparks on tidal", surface="phone"), PQ.NEED_PHONE)
same("nothing was opened for it", w.opened, [])
same("unless it asks for the PC", w.say(
    "play Teardrop on tidal then Sparks on tidal on my pc", surface="phone")
    .startswith("Started"), True)
PQ._QUEUE = None
same("nor does a phone's add start one here", w.say(
    "add Teardrop on tidal to the play queue", surface="phone"), PQ.NEED_PHONE)
same("a long paste is not a queue", PQ.parse("play x on tidal then " * 100), None)
w2 = World()
w2.play("chrome", "Already on", position=5)
PQ._QUEUE = None
w2.say("play https://youtu.be/abc then Teardrop on tidal")
same("what was already playing is paused first", w2.paused, ["chrome"])
w2.step(1)
same("and its paused session is not taken for the video", PQ._QUEUE.phase, "starting")
PQ._QUEUE = None
same("the PC does not play on the phone", w.say(
    "play Teardrop on tidal then Sparks on tidal on my phone"), PQ.SAY_ON_PHONE)
same("a missing name is asked for", "number 1, the video" in w.say(
    "play this youtube video then Sparks on tidal"), True)
same("an unknown site is refused", "I can only queue" in w.say(
    "play https://example.com/x then Sparks on tidal"), True)
same("an ordinary sentence is left alone", w.say("play some music then tell me the news"), None)

# --- through the chat's own fast path ---------------------------------------
try:
    import jarvis_quick
except Exception as exc:                                  # pragma: no cover
    print(f"Not run: jarvis_quick could not be imported ({type(exc).__name__})")
else:
    PQ._QUEUE = None
    w = World()
    PQ.DEPS, kept = w.deps, PQ.DEPS
    try:
        got = jarvis_quick.answer("play https://youtu.be/abc then Teardrop on tidal",
                                  client_surface="hud")
        same("the chat answers it without the model", got is not None and got.text
              .startswith("Started a play queue") if hasattr(got, "text") else got is not None,
              True)
        same("and it really started", w.opened, ["https://youtu.be/abc"])
        PQ._QUEUE = None
        w.opened.clear()
        jarvis_quick.answer("play https://youtu.be/abc then Teardrop on tidal",
                            client_surface="hud", private=True)
        same("a private chat starts nothing", w.opened, [])
    finally:
        PQ.DEPS = kept
        PQ._QUEUE = None

if FAILS:
    print(f"\n{len(FAILS)} failed")
    sys.exit(1)
print("ok")
