"""test_offers.py - when Atlas speaks up by itself, and mostly when it does not
(jarvis_offers.py, the owner's asks of 2026-12-23 and their "One a day").

    python3 -B test_offers.py

No socket, no model, no mail: a temp settings folder, the shipped settings file
and made-up clocks.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-offers-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_LOG_DIR"] = str(_TMP / "logs")
os.environ["JARVIS_NTFY_TOPIC"] = ""
os.environ["JARVIS_FRAMEWORK_TOML"] = str(_TMP / "jarvis-framework.toml")
HERE = Path(__file__).resolve().parent
TOML = (HERE / "rebuilt" / "jarvis-framework.toml").read_bytes()
(_TMP / "jarvis-framework.toml").write_bytes(TOML)
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_offers.py", "jarvis_quick.py", "jarvis_agent.py")
if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

import jarvis_animal as A  # noqa: E402
import jarvis_backoff as BO  # noqa: E402
import jarvis_face_extras as FX  # noqa: E402
import jarvis_limits as JL  # noqa: E402
import jarvis_offers as O  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []
DAY = 86400.0
#: Three on a Thursday afternoon, this PC's own clock.
T0 = time.mktime((2026, 12, 24, 15, 0, 0, 0, 0, -1))
A.publish = lambda *a, **k: None


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok    " if cond else "FAIL  ") + name + (f"\n        {detail}" if detail and not cond else ""))


def fresh(per_day=1, on=("face",), hints="ask"):
    """A new PC: nothing used, nothing said."""
    fresh.n = getattr(fresh, "n", 0) + 1
    folder = _TMP / f"config{fresh.n}"
    folder.mkdir(parents=True)
    os.environ["OPENJARVIS_CONFIG_DIR"] = str(folder)
    os.environ["JARVIS_BACKOFF_FILE"] = str(folder / "backoff.json")
    (_TMP / "jarvis-framework.toml").write_bytes(TOML)
    if per_day != 1:
        JL.change({"key": "nudges_per_day", "value": per_day})
    BO._ONE = None
    A.set_switch("still", False)
    FX.reset(False)
    O.path().unlink(missing_ok=True)
    O._reset_for_tests()
    O.set_hints(hints)          # off the daily tip, so each test sees only its own offer
    O._in_the_middle = lambda: ""
    # Not a holiday today: the clock must not change what these tests expect (it
    # failed every test on 25 December).
    O._holiday_today = lambda: False
    Q._CHOICES.clear()
    fresh.on = list(on)


def body(words, conv="chat-one", **kw):
    msg = {"role": "user", "content": words, "provenance": kw.pop("provenance", "typed")}
    if kw.pop("live", False):
        msg.update(provenance="voice", live=True)
    return {"conversation_id": conv, "messages": [msg], **kw}


def say(words, now=T0, **kw):
    """One whole turn: the fast path, or a made-up model answer after it."""
    b = body(words, **kw)
    res = Q.answer_turn(b, now=now, peer="127.0.0.1", local="127.0.0.1")
    if res is None:
        O.note_turn(b["conversation_id"], live=bool(kw.get("live")), answer="Here you go.", now=now + 1)
    return res


def pause(now=T0 + 5, conv="chat-one", **kw):
    return O.handle_post(dict({"pause": True, "conversation_id": conv, "device": "desktop", "on": fresh.on}, **kw), now)[1]


def used(fid, days=3, now=T0):
    for d in range(days, 0, -1):
        O.note_use(fid, now - d * DAY)


def glass_due(now=T0):
    used("glass", now=now)


# ---------------------------------------------------------------- the rows ---


def t_a_cold_atlas_counts_a_use():
    """A feature module never imports jarvis_offers (how-to-register.md): it looks
    in sys.modules. So a freshly started Atlas has to have it loaded already,
    before any chat - its drop-in folder does that at start-up."""
    here = _TMP / "cold"
    (here / "config").mkdir(parents=True)
    (here / "plugins").mkdir()
    shutil.copytree(HERE.parent / "plugins" / "ready" / "offers", here / "plugins" / "offers")
    code = """
import json, os, sys
sys.path[:0] = [%r, %r]
assert "jarvis_offers" not in sys.modules
import jarvis_plugins
class Handler:
    def do_GET(self): pass
    def do_POST(self): pass
yes = lambda self: True
jarvis_plugins.install(Handler, origin_ok=yes, token_ok=yes, read_body=lambda self: {})
offers = sys.modules.get("jarvis_offers")
if offers is not None:
    offers.note_use("character-video")
print(json.dumps({"loaded": offers is not None, "uses": offers and offers._read()["uses"]}))
""" % (str(HERE), str(HERE / "rebuilt"))
    env = dict(os.environ, OPENJARVIS_CONFIG_DIR=str(here / "config"), JARVIS_PLUGINS_DIR=str(here / "plugins"))
    r = subprocess.run([sys.executable, "-B", "-c", code], env=env, capture_output=True, text=True, timeout=120)
    out = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 and r.stdout.strip() else {}
    check("a cold Atlas has it loaded before any chat", out.get("loaded") is True, r.stderr[-400:] or r.stdout[-400:])
    check("... so a feature's use is counted from the first one",
          list((out.get("uses") or {}).keys()) == ["character-video"], out)


def t_every_row_is_usable_and_its_sentences_work():
    fresh()
    rows = O.features()
    check("the rows shipped here are all whole", all(O.check_row(r) == "" for r in O.FEATURES))
    for r in rows.values():
        for what, sentence in [("off", r["off"])] + [(t[0], t[2]) for t in r.get("tweaks") or ()]:
            got = Q.match(sentence, T0, "c-rows")
            check(f"{r['id']}: \"{sentence}\" ({what}) is a sentence Atlas already answers", got is not None)
    for iid, (_rx, text, button, sentence, _known, _can) in O.IDEAS.items():
        if iid == "repeat-reminder":
            sentence = "remind me every day at 09:00 to take my vitamins"
        x = "https://youtu.be/abcdefghijk" if iid == "watch-video" else "the lego set" if iid == "price-watch" else "Sam Lee"
        got = Q.match(sentence.format(x=x), T0, "c-rows")
        check(f"idea {iid}: a yes runs a sentence Atlas already answers",
              got is not None and (not _known or got.name in _known), got)
        check(f"idea {iid}: short, and a question", text.count(".") <= 2 and "?" in text and len(text.split()) <= 18, text)
    check("a row with a broken shape is skipped, not half-used",
          O.check_row(dict(O.FEATURES[0], ask="No question mark")) and O.check_row(dict(O.FEATURES[0], id="Bad Id")))


def t_a_module_can_register_its_own():
    fresh()
    import types
    m = types.ModuleType("jarvis_zz_test")
    m.CHECK_INS = ({"id": "zz-weather", "family": "face", "since": "2026-12-24",
                    "ask": "The face has been following the weather. Do you like it?", "keys": ("by_weather",),
                    "words": ("weather look",), "keep": "Great, it stays.", "off": "turn off choosing by weather",
                    "tweaks": (("Gentler", "calmer|less", "move gently"),), "in_use": lambda: True}, {"id": "broken"})
    sys.modules["jarvis_zz_test"] = m
    try:
        rows = O.features()
        check("another module's CHECK_INS is found", "zz-weather" in rows and "broken" not in rows)
        check("...and wins over the built-in row for the same setting", "by-weather" not in rows)
        FX.set_option("by_weather", False)
        check("changing its setting by hand settles it", "zz-weather" in O._read()["settled"])
    finally:
        del sys.modules["jarvis_zz_test"]


# ------------------------------------------------------- the feature question ---


def t_asked_after_three_days_once():
    fresh()
    used("glass", days=2)
    say("what time is it")
    check("two days of use: nothing yet", pause()["offer"] is None)
    fresh()
    glass_due()
    say("what time is it")
    got = pause()
    o = got["offer"] or {}
    check("three days: one short question", o.get("text") == "The app has a glass look now. Do you like it?", got)
    check("...with buttons that are ordinary words",
          [b["send"] for b in o.get("buttons", [])] == ["Keep it", "Turn off glass widgets"], o)
    check("...and spoken, it says what can be answered", "Say keep it" in o.get("say", ""))
    check("the same pause asked twice gives nothing", pause()["why"] == "asked_already")
    res = say("yeah keep it", now=T0 + 20)
    check("\"yeah keep it\" is an answer", res is not None and res.reply == "Great, the glass look stays.", res)
    for d in range(1, 60):
        O.note_use("glass", T0 + d * DAY)
        say("what time is it", now=T0 + d * DAY)
        if (pause(now=T0 + d * DAY + 5)["offer"] or {}).get("id") == "glass":
            check("never asked again after an answer", False, d)
            return
    check("never asked again after an answer", True)


def t_the_ways_he_might_answer():
    keep = ("yeah keep it", "keep it", "yes", "I like it", "love it", "it's nice", "yeah I like it, keep it", "leave it on",
            "yes please", "sure", "it's great, thanks", "I really like it", "Hey Atlas, keep it.", "looks good")
    off = ("turn that off", "turn it off", "no, turn it off", "off", "can you turn it off please", "get rid of it",
           "I don't want it", "stop it", "switch that off", "yeah turn it off")
    calmer = ("a bit calmer", "calmer", "make it calmer", "maybe a little gentler", "yes but slower", "can you make it a bit softer",
              "less", "a little less of it", "gentler please", "I'd like it calmer")
    no = ("no", "not really", "I don't like it", "nah", "I hate it", "it's distracting")
    other = ("what's the capital of France", "I like it when the sun shines", "turn off the kitchen lights", "keep the receipt safe",
             "yes the meeting is at three", "calmer music for studying please")
    for words, want in [(w, "keep") for w in keep] + [(w, "off") for w in off] + [(w, "calmer") for w in calmer] \
            + [(w, "no") for w in no] + [(w, "other") for w in other]:
        fresh()
        used("movement")
        say("what time is it")
        o = pause()["offer"]
        if not o:
            check("the movement question came up", False)
            return
        say(words, now=T0 + 20)
        state = ("off" if A.values()["still"] else "calmer" if FX.options()["movement"] == "gentle" else
                 "keep" if "kept" in O._read()["settled"].get("movement", "") else
                 "no" if O._OPEN.get("chat-one", {}).get("again") else "other")
        check(f"\"{words}\" means {want}", state == want, state)


def t_no_leads_to_one_more_question():
    fresh()
    used("movement")
    say("what time is it")
    pause()
    res = say("not really", now=T0 + 20)
    check("a plain no: calmer, or off?", res.reply == "Okay. Would you like it gentler, or off?", res.reply)
    res = say("off", now=T0 + 30)
    check("...and \"off\" then turns it off", A.values()["still"] is True, res.reply)
    check("...and that settles it", "off" in O._read()["settled"]["movement"])
    fresh()
    used("movement")
    say("what time is it")
    pause()
    say("no", now=T0 + 20)
    res = say("no", now=T0 + 30)
    check("no to that too: left as it is, and never asked again",
          "left it" in res.reply and FX.options()["movement"] == "full" and "movement" in O._read()["settled"], res.reply)


def t_ignored_once_comes_back_once():
    fresh()
    glass_due()
    say("what time is it")
    pause()
    seen = []
    for d in range(1, 90):
        say("what time is it", now=T0 + d * DAY)
        if (pause(now=T0 + d * DAY + 5)["offer"] or {}).get("id") == "glass":
            seen.append(d)
    check("ignored: it comes back once, two weeks later, and never after", seen == [14], seen)


def t_one_family_every_two_weeks():
    fresh(per_day=3, on=())
    for i in ("glass", "tab_dots", "job_card"):
        used(i)
    got = []
    for d in range(0, 40):
        say("what time is it", now=T0 + d * DAY)
        o = pause(now=T0 + d * DAY + 5)["offer"]
        if o:
            got.append((d, o["id"]))
            say("keep it", now=T0 + d * DAY + 20)
    check("three related extras are asked about two weeks apart", [d for d, _i in got] == [0, 14, 28], got)


def t_changing_it_or_saying_so_is_an_answer():
    fresh()
    used("movement")
    FX.set_option("movement", "gentle")
    say("what time is it")
    check("they changed the setting themselves: no question", pause()["offer"] is None)
    fresh()
    glass_due()
    say("I love the glass look")
    say("what time is it", now=T0 + 200)
    check("they already said they love it: no question", pause(now=T0 + 205)["offer"] is None)
    fresh(on=())
    used("movement")
    say("what time is it")
    check("a face question needs a face that is showing", pause()["offer"] is None)
    fresh()
    glass_due()
    res = say("turn off glass widgets")
    check("the app's own setting counts too", res is not None and "glass" in O._read()["settled"], O._read()["settled"])


# ---------------------------------------------------------------- tool ideas ---


def t_tools_that_fit():
    O._ready = None
    fits = (("is the price of the lego set going to drop", None),
            ("I'm waiting for the lego set to go on sale", "price-watch"),
            ("I'd buy that lamp if it goes on sale", "price-watch"),
            ("still waiting for an email from Sam Lee", "email-watch"),
            ("has Sam emailed me yet?", "email-watch"),
            ("any emails from the landlord yet", "email-watch"),
            ("did Priya reply yet", "email-watch"),
            ("I can't concentrate today", "focus-session"),
            ("I need to focus", "focus-session"),
            ("I keep getting distracted", "focus-session"),
            ("I'm about to watch https://youtu.be/abcdefghijk", "watch-video"))
    old = O._email_ready
    O.IDEAS["email-watch"] = O.IDEAS["email-watch"][:5] + (lambda: True,)
    try:
        for words, want in fits:
            fresh()
            O.new_turn("chat-one", words, now=T0)
            O.note_turn("chat-one", answer="Here you go.", now=T0 + 1)
            o = pause()["offer"]
            check(f"\"{words}\" -> {want}", (o or {}).get("id") == want, o)
        fresh()
        O.new_turn("chat-one", "has him emailed me yet", now=T0)
        O.note_turn("chat-one", answer="Yes.", now=T0 + 1)
        check("a name it cannot use is not used", pause()["offer"] is None)
    finally:
        O.IDEAS["email-watch"] = O.IDEAS["email-watch"][:5] + (old,)
    fresh()
    O.new_turn("chat-one", "still waiting for an email from Sam Lee", now=T0)
    O.note_turn("chat-one", answer="Okay.", now=T0 + 1)
    check("no mail set up: the mail idea is never offered", pause()["offer"] is None)


def t_yes_and_no_to_an_idea():
    fresh(on=())
    say("I'm waiting for the lego set to go on sale")
    o = pause()["offer"]
    check("offered in their own words", o["text"] == "Want me to watch the price of the lego set and tell you when it drops?", o)
    ran = []
    real = Q.answer
    Q.answer = lambda text, **k: ran.append(text) or Q.Result("On it.", "price_watch")
    try:
        res = say("yes please", now=T0 + 20)
    finally:
        Q.answer = real
    check("yes runs the ordinary sentence", ran == ["track the price of the lego set"] and res.reply == "On it.", ran)
    check("...and the idea has done its job for good", "price-watch" in O._read()["known"])
    fresh(on=())
    for i, (wait, want) in enumerate(((0, True), (0.5, False), (40, True), (80, False))):
        now = T0 + wait * DAY
        say("I'm waiting for the lego set to go on sale", now=now)
        o = pause(now=now + 5)["offer"]
        check(f"after a no, day {wait}: {'offered' if want else 'quiet'}", bool(o) == want, o)
        if o:
            res = say("no thanks", now=now + 20)
            check("a no is taken in a few words", res.reply == "Okay, I won't suggest that for a while.", res.reply)


def t_repeats_are_a_hash():
    fresh()
    for d in (2, 1, 0):
        now = T0 - d * DAY
        got = Q.match("remind me to water the ficus at 9pm", now, "chat-one")
        O.new_turn("chat-one", "remind me to water the ficus at 9pm", now=now)
        O.note_turn("chat-one", intent=got.name, fields=got.f, answer="Okay.", now=now + 1)
    o = pause()["offer"]
    check("the same reminder on three days: every day?", o and o["id"] == "repeat-reminder", o)
    raw = O.path().read_text(encoding="utf-8")
    check("...and not one word of it is in the file", "ficus" not in raw and "water" not in raw, raw)
    check("...a yes sets the daily one", O._OPEN["chat-one"]["run"] == "remind me every day at 21:00 to water the ficus")


# ------------------------------------------------------------- staying quiet ---


def t_one_a_day_for_everything():
    fresh()
    glass_due()
    say("what time is it")
    check("the first is said", pause()["offer"])
    say("I'm waiting for the lego set to go on sale", now=T0 + 3600)
    check("a second the same day is not, even when it fits", pause(now=T0 + 3605)["why"] == "daily_cap")
    BO._ONE = None                                           # a restart
    say("I'm waiting for the lego set to go on sale", now=T0 + 7200)
    check("...not after a restart either", pause(now=T0 + 7205)["why"] == "daily_cap")
    fresh(per_day=0)
    glass_due()
    say("what time is it")
    check("none a day means none", pause()["why"] == "nudges_off")


def t_moments_that_are_not_for_it():
    def quiet(name, why, words="what time is it", setup=None, pbody=None, **kw):
        fresh()
        glass_due()
        if setup:
            setup()
        say(words, **kw)
        got = pause(**(pbody or {}))
        check(f"quiet: {name}", got["offer"] is None and got["why"] == why, got)
    quiet("a private chat", "not_yours", private=True)
    quiet("a temporary chat", "not_yours", temporary=True)
    quiet("words that are not their own", "not_yours", provenance="pasted")
    quiet("a loss", "hard_moment", words="my dad passed away last week")
    quiet("money trouble", "hard_moment", words="my rent is overdue and I'm worried")
    quiet("suggestions switched off on this device", "off_here", pbody={"tips_off": True})
    quiet("another chat", "no_turn", pbody={"conv": "chat-two"})
    quiet("long after the answer", "no_turn", pbody={"now": T0 + 600})

    def middle(what):
        def go():
            O._in_the_middle = lambda: what
        return go
    for what in ("video", "lesson", "quiz", "focus", "card_waiting"):
        quiet(f"during: {what}", what, setup=middle(what))
    fresh()
    glass_due()
    O.new_turn("chat-one", "plan my week", now=T0)
    O.note_turn("chat-one", answer="Do you want mornings or evenings?", now=T0 + 1)
    check("quiet: Atlas just asked them something", pause()["why"] == "answer_asks")
    fresh()
    glass_due()
    O.new_turn("chat-one", "anything", now=T0)
    O.note_turn("chat-one", crisis=True, answer="...", now=T0 + 1)
    check("quiet: a crisis turn", pause()["offer"] is None)
    say("what time is it", now=T0 + 0.8 * DAY)
    check("...and the day after it", pause(now=T0 + 0.8 * DAY + 5)["why"] in ("resting", "quiet_hours"))
    fresh()
    glass_due()
    say("what time is it", now=T0 - 30)
    say("what's 5 plus 5", now=T0)
    check("quiet: in the middle of a back-and-forth", pause()["why"] == "busy", O._TURNS)


def t_three_ignored_means_a_month():
    fresh(per_day=3)
    used("glass")
    offers = []
    for d in range(0, 40):
        now = T0 + d * DAY
        used("movement", now=now)
        FX.set_option("movement", "full")
        O.hold  # (another module's offers, below)
        O.new_turn("chat-one", "hello there", now=now)
        O.hold("chat-one", "habit_offer", lambda live: "You often ask for shorter answers.", score=60)
        O.note_turn("chat-one", answer="Hi.", now=now + 1)
        if pause(now=now + 5)["offer"]:
            offers.append(d)
    check("three in a row ignored: thirty days of nothing", offers[:3] == [0, 1, 2] and 30 <= offers[3] - offers[2] <= 31, offers)


def t_no_suggestions_and_back():
    fresh()
    res = say("no suggestions")
    check("\"no suggestions\" is one sentence away", BO.daily_cap() == 0 and res is not None, res)
    res = say("more suggestions", now=T0 + 10)
    check("\"more suggestions\" starts again at one a day", BO.daily_cap() == 1, res.reply)
    say("more suggestions", now=T0 + 20)
    check("...and goes up to three", BO.daily_cap() == 3)
    say("fewer suggestions", now=T0 + 30)
    check("\"fewer suggestions\" goes back to one", BO.daily_cap() == 1)
    for off, on, key in (("stop asking about new features", "start asking about new features", "questions"),
                         ("stop suggesting tools", "start suggesting tools", "ideas")):
        say(off, now=T0 + 40)
        a = O.is_on(key)
        say(on, now=T0 + 50)
        check(f"\"{off}\" and \"{on}\"", a is False and O.is_on(key))
    glass_due()
    say("what time is it", now=T0 + 400)
    pause(now=T0 + 405)
    res = say("why did you suggest that?", now=T0 + 420)
    check("\"why did you suggest that?\" gets the reason", "hadn't asked yet" in res.reply and "no suggestions" in res.reply, res.reply)


def t_the_lines_that_used_to_be_glued_on():
    fresh()
    import jarvis_habit_offers as HO
    for d in (2, 1, 0):
        say("shorter please", now=T0 - d * DAY)
    res = say("what time is it", now=T0 + 300)
    check("a habit offer is no longer glued to an answer", "habit" not in res.reply and "By the way" not in res.reply, res.reply)
    o = pause(now=T0 + 305)["offer"]
    check("...it comes at the pause, with buttons", o and o["kind"] == "habit_offer" and len(o["buttons"]) == 2, o)
    res = say("Yes to the habit offer", now=T0 + 320)
    check("...and its own words still answer it", res is not None and not HO.open_offers(T0 + 330), res)
    text, buttons = O._parts("Which one?\n1. Ask me (how it is now)\n2. Never - asks you on one approval card first\nAnswer with 1 or 2.")
    check("a numbered question becomes buttons", text == "Which one?" and [b["send"] for b in buttons] == ["Ask me", "Never"], buttons)


def t_an_app_with_an_older_look_is_asked_not_changed():
    fresh(on=())
    say("what time is it")
    o = pause(device="phone", off=["glass", "tab_dots", "job_card"])["offer"]
    check("a phone that saved its look before: one question, nothing flipped",
          o and o["id"] == "visual-extras" and o["buttons"][0]["send"] == "Turn on the visual extras", o)
    res = say("yes please", now=T0 + 20)
    check("yes turns the three on together", res.app_setting == {"key": "visual_extras", "value": "on"}, res)
    fresh(on=())
    say("what time is it")
    pause(off=["glass", "tab_dots", "job_card"])
    say("no thanks", now=T0 + 20)
    say("what time is it", now=T0 + 90 * DAY)
    check("no means no", pause(now=T0 + 90 * DAY + 5, off=["glass", "tab_dots", "job_card"])["offer"] is None)
    got = O.handle_post({"ideas": False}, T0)
    check("the settings page's switch", got[0] == 200 and got[1]["ideas"] is False and O.is_on("ideas") is False, got)
    check("...takes only true or false", O.handle_post({"ideas": "no"}, T0)[0] == 400)


def t_live_words_are_speech():
    fresh()
    used("movement")
    say("what time is it", live=True)
    o = pause(live=True)["offer"]
    check("in Live the question says how to answer", o["say"].endswith("Say keep it, gentler, or turn it off."), o)
    res = say("a bit gentler", now=T0 + 15, live=True)
    check("...and a spoken answer changes it", FX.options()["movement"] == "gentle", res)


def t_the_old_three_a_day_becomes_one():
    fresh(per_day=3)
    check("a PC still on the old three gets one a day", O.one_a_day() and BO.daily_cap() == 1)
    JL.change({"key": "nudges_per_day", "value": 3})
    check("...once: if they set three themselves, it stays", not O.one_a_day() and BO.daily_cap() == 3)


def t_a_damaged_file_means_quiet():
    fresh()
    O.path().write_text("{broken", encoding="utf-8")
    say("I'm waiting for the lego set to go on sale")
    check("a damaged file: nothing is offered", pause()["why"] == "unreadable")
    check("...and nothing breaks", O.status()["damaged"] is True and O.changed(("glass",)) is None)


def t_the_apps_own_question_counts():
    fresh()
    check("the project question may be asked", O.handle_post({"claim": "project_offer"}, T0)[1]["may"] is True)
    check("...once, like everything else", O.handle_post({"claim": "project_offer"}, T0 + 60)[1]["may"] is False)
    check("anything else is refused", O.handle_post({"claim": "x"}, T0)[0] == 400 and O.handle_post([], T0)[0] == 400)
    fresh()
    import jarvis_promise as P
    check("a promise may still be answered after the day's one", BO.said("tool_idea", T0) is None and
          P.offer("I'll send Sam the file tomorrow at 9", T0)["offer"] is not None)
    fresh(per_day=0)
    check("...but not after \"no suggestions\"", P.offer("I'll send Sam the file tomorrow at 9", T0)["offer"] is None)


# ------------------------------------------------------- ordinary sentences ---

ORDINARY = (HERE / "offers-ordinary-sentences.txt").read_text(encoding="utf-8").splitlines()


def t_ordinary_sentences_get_nothing():
    lines = [x for x in ORDINARY if x.strip() and not x.startswith("#")]
    check("there are at least 200 ordinary sentences to hold it to", len(lines) >= 200, len(lines))
    O.IDEAS["email-watch"] = O.IDEAS["email-watch"][:5] + (lambda: True,)
    hits = []
    for s in lines:
        t = {}
        O._find_ideas(t, s)
        if t:
            hits.append((s, t["idea"]))
        if O.command(s) is not None:
            hits.append((s, "command"))
    check("not one of them brings up a tool or changes how often Atlas suggests", not hits, hits)



def after(words, now):
    say(words, now)
    return pause(now + 5)


def t_hints_one_tip_and_the_off_switches():
    fresh(hints="daily")
    offer = after("set a timer for 5 minutes", T0)["offer"]
    check("a tip when nothing else is due", offer and offer["text"].startswith("Tip: "), str(offer))
    check("with Try it and No more hints",
          offer and [b["label"] for b in offer["buttons"]] == ["Try it", "No more hints"], str(offer))
    check("No more hints keeps the ? but stops the tips",
          "?" in say("No more hints", T0 + 30).reply and O.hints_mode() == "ask")
    check("turn off hints", "off" in say("turn off hints", T0 + 60).reply and O.hints_mode() == "off")
    check("turn on hints", say("turn on hints", T0 + 90).reply and O.hints_mode() == "daily")
    check("the app can set it", O.handle_post({"hints": "ask"})[1]["hints"] == "ask")
    check("a wrong value is refused", O.handle_post({"hints": "maybe"})[0] == 400)


def t_hints_json_copies_match():
    want = json.loads(json.dumps(O.HINTS))
    for p in (HERE.parent / "jarvis-desktop" / "src" / "hints.json",
              HERE.parent / "jarvis-client" / "app" / "src" / "main" / "assets" / "hints.json"):
        if p.parent.is_dir():
            check(f"{p.name} in {p.parent.name} matches HINTS",
                  p.is_file() and json.loads(p.read_text(encoding="utf-8")) == want, str(p))


def t_busy_words_only_when_asked():
    fresh()
    got = after("I'm so stressed today, what's the time", T0)["offer"]
    check("off until turned on", got is None, str(got))
    fresh()
    say("notice when I'm busy or stressed", T0 - 600)
    check("it turned on", O.status()["notice_busy"] is True)
    got = after("I'm in a rush, what's the time", T0)["offer"]
    check("offers to quieten", got and [b["label"] for b in got["buttons"]]
          == ["Hold until tomorrow", "Keep answers short", "No thanks"], str(got))
    reply = say("Hold suggestions until tomorrow", T0 + 30).reply
    check("and holds them till morning", "tomorrow" in reply and O._read()["quiet_until"] > T0 + 30, reply)
    check("nothing of what was said is kept",
          "rush" not in O.path().read_text(encoding="utf-8"))


def t_a_reminder_pushed_back_on_three_days():
    fresh()
    import jarvis_schedule as S
    job = {"id": "j1", "kind": "reminder", "state": "active", "text": "take the bins out",
           "rule": {"every": "day", "at": "09:00"}}
    keep = S.get
    S.get = lambda: type("Fake", (), {"listed": lambda self: [job], "jobs_of": lambda self, k: ["j1"]})()
    try:
        nine = time.mktime((2026, 12, 20, 9, 0, 0, 0, 0, -1))
        for d in range(3):
            O.note_snooze("j1", nine + d * DAY, nine + d * DAY + 30 * 60)
        got = after("what time is it", T0)["offer"]
        check("offers the new time", got and got["buttons"][0]["label"] == "Move it" and "09:30" in got["text"], str(got))
        check("its button says it in words",
              got and got["buttons"][0]["send"] == "Change my take the bins out reminder to every day at 09:30", str(got))
        check("the fast path leaves those words for the usual card",
              got and O.answer(got["buttons"][0]["send"], "chat-one", T0 + 30) is None)
    finally:
        S.get = keep


def t_two_unused_suggestions_offer_fewer():
    fresh(per_day=3)
    st = O._read()
    st["skips"] = 2
    O._write(st)
    got = after("set a timer for 5 minutes", T0)["offer"]
    check("asks to speak up less", got and got["buttons"][0]["label"] == "Yes, fewer", str(got))
    say("Fewer suggestions", T0 + 30)
    check("and the usual words do it", BO.daily_cap() == 1, str(BO.daily_cap()))


TESTS = [v for k, v in list(globals().items()) if k.startswith("t_") and callable(v)]

if __name__ == "__main__":
    for fn in TESTS:
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
    sys.exit(1 if FAILED else 0)
