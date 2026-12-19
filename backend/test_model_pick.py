"""Model auto-pick and suggest-only: the 9B for quick requests, the 26B for
multi-step tasks, with the owner's override.

    python3 test_model_pick.py

Pins `jarvis_model_pick.py`, its four `[model_pick]` Limits rows, the preset
road it switches through (`jarvis_presets.apply_for_model_pick`), the agent's
pending switch (`jarvis_agent._model_pick_choice` / `_model_pick_switch`) and
the chat question's answers (`jarvis_quick._run_model_pick`). The owner's ask,
2026-12-13: "I want both of these options picked ... Both options built".

Everything runs on a temp copy of the shipped settings file and stand-in
presets; no model is loaded and nothing of the owner's is read.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

os.environ.setdefault("JARVIS_TEST_UNSEALED_FIXTURES", "1")
require_shipped("jarvis_model_pick.py", "jarvis_limits.py", "jarvis_presets.py",
                "jarvis_agent.py", "jarvis_quick.py")
sys.path.append(str(HERE / "rebuilt"))

TMP = Path(tempfile.mkdtemp(prefix="jarvis-model-pick-"))
os.environ["JARVIS_FRAMEWORK_TOML"] = str(TMP / "jarvis-framework.toml")
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(TMP)

import jarvis_limits as L  # noqa: E402
import jarvis_model_pick as MP  # noqa: E402

SHIPPED = REPO / "backend" / "rebuilt" / "jarvis-framework.toml"
FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed, outcome, tier="ask"):
        self.allowed, self.outcome, self.tier = allowed, outcome, tier


def settings(**over):
    """The shipped file, with `[model_pick]` values replaced."""
    text = SHIPPED.read_text(encoding="utf-8")
    # 2026-12-19: suggest and auto became ONE setting, `mode` (0 never, 1 always
    # ask, 2 suggest only, 3 pick by itself). The old flags still read well in
    # a test, so they are turned into the mode here.
    if "suggest" in over or "auto" in over:
        sug, auto = over.pop("suggest", None), over.pop("auto", None)
        if auto:
            over["mode"] = MP.MODE_AUTO
        elif sug:
            over["mode"] = MP.MODE_SUGGEST
        elif sug is False:
            over["mode"] = MP.MODE_OFF
    for key, value in over.items():
        lines = text.split("\n")
        start = lines.index("[model_pick]")
        for i in range(start + 1, len(lines)):
            if lines[i].startswith("["):
                raise AssertionError(f"no {key} in [model_pick]")
            if lines[i].split("=")[0].strip() == key:
                v = ("true" if value else "false") if isinstance(value, bool) else str(value)
                lines[i] = f"{key} = {v}"
                break
        text = "\n".join(lines)
    (TMP / "jarvis-framework.toml").write_bytes(text.encode("utf-8"))
    L._reload()
    MP.forget()


MODELS = {MP.EVERYDAY: "qwen3.5:9b", MP.BIG: "gemma4:26b-a4b-it-qat"}
ACTIVE = {"id": MP.EVERYDAY}
MP.active_preset = lambda: ACTIVE["id"]
MP.preset_model = lambda pid: MODELS.get(pid, "")
MP.preset_window = lambda pid: {MP.EVERYDAY: 16384, MP.BIG: 32768}.get(pid, 0)
MP.load_words = lambda pid: "about 50 seconds" if pid == MP.BIG else ""

QUICK = "what time is it in Tokyo"
MULTI = "find the cheapest flight to Lisbon, then add it to my calendar, then email Sam"


# --- the classifier -----------------------------------------------------------
def t_classify():
    check("a one-tool request is quick", MP.classify(QUICK).kind == "quick", MP.classify(QUICK))
    check("several asks in one message are multi-step",
          MP.classify(MULTI).kind == "multi_step", MP.classify(MULTI))
    for text in ("walk me through it step by step", "research the best laptops",
                 "make a plan for my week", "fill out the form on that page"):
        check(f"'{text}' is multi-step", MP.classify(text).kind == "multi_step",
              MP.classify(text))
    long = " ".join(["word"] * (MP.LONG_WORDS + 1))
    check("a message over the word limit is multi-step", MP.classify(long).kind == "multi_step")
    check("an empty message is quick and never raises", MP.classify(None).kind == "quick")
    check("every verdict carries a plain reason", all(
        MP.classify(t).why for t in (QUICK, MULTI, "")))


# --- the settings and what the shipped file says ------------------------------
def t_shipped_defaults():
    settings()
    o = MP.overview()
    check("one setting ships at suggest only (the owner's pick, 2026-12-19)",
          o["mode"] == MP.MODE_SUGGEST and o["suggest"] is True and o["auto"] is False, o)
    check("no pin, and back to the 9B after 10 quiet minutes",
          o["pin"] == 0 and o["idle_minutes"] == 10, o)
    check("the status line says Atlas asks now and then", "now and then" in o["said"],
          o["said"])
    check("switch every time ships OFF", o["every_time"] is False, o)
    for key in (MP.KEY_MODE, MP.KEY_EVERY, MP.KEY_PIN, MP.KEY_IDLE, MP.KEY_MOVE_UP):
        row = L.find(key)
        check(f"{key} is a Limits row on BOTH apps", row is not None and row.app == "both", row)
    check("the old two switches are gone", L.find("model_pick_suggest") is None
          and L.find("model_pick_auto") is None)
    settings(mode=MP.MODE_OFF)
    check("never: no suggestions, no switching, and the status line says so",
          MP.suggest_on() is False and MP.auto_on() is False
          and "both off" in MP.overview()["said"], MP.overview())
    settings(mode=MP.MODE_ASK)
    check("always ask: suggestions on, the status line says every time",
          MP.always_ask_on() and MP.suggest_on() and "every time" in MP.overview()["said"],
          MP.overview())


def t_turning_auto_on_is_one_card_and_off_is_at_once():
    settings()
    cards = []

    def gate(action, detail, prompt):
        cards.append((action, prompt))
        return Verdict(True, "approved")

    L.configure(gate=gate, tier_of=lambda action: "ask")
    try:
        code, out = L.change({"key": MP.KEY_MODE, "value": MP.MODE_AUTO})
        check("pick by itself goes through with his yes", code == 200 and out.get("ok"), (code, out))
        check("...and that took exactly one card", len(cards) == 1, cards)
        check("the card says the answer pauses while the model loads",
              cards and "pauses the answer while the model loads" in cards[0][1],
              cards)
        check("auto-pick reads as on", MP.auto_on() is True)
        code, out = L.change({"key": MP.KEY_MODE, "value": MP.MODE_SUGGEST})
        check("back to suggest only is at once, with no card", code == 200 and len(cards) == 1,
              (code, out, cards))
        code, out = L.change({"key": MP.KEY_EVERY, "value": True})
        check("switch every time needs no card (auto-pick's card covers its switches)",
              code == 200 and len(cards) == 1 and MP.every_time_on(), (code, out, cards))
        for v in (MP.MODE_ASK, MP.MODE_OFF, MP.MODE_SUGGEST):
            code, out = L.change({"key": MP.KEY_MODE, "value": v})
            check(f"choosing {v} needs no card (it only asks, or does nothing)",
                  code == 200 and len(cards) == 1, (code, out, cards))
        code, out = L.change({"key": MP.KEY_MODE, "value": 7})
        check("a value outside the four choices is refused", code != 200, (code, out))
        cards.clear()
        L.configure(gate=lambda a, d, p: Verdict(False, "denied"), tier_of=lambda a: "ask")
        code, out = L.change({"key": MP.KEY_MODE, "value": MP.MODE_AUTO})
        check("a no on the card leaves auto-pick off", code != 200 and MP.auto_on() is False,
              (code, out))
    finally:
        L.configure(gate=None, tier_of=None)


# --- auto-pick: where it moves, and where it never does -----------------------
def t_plan():
    settings(auto=False)
    ACTIVE["id"] = MP.EVERYDAY
    check("auto-pick off: never a move", MP.plan(MULTI, now=1000) is None)

    settings(auto=True)
    ACTIVE["id"] = MP.EVERYDAY
    check("on the 9B, a quick request stays", MP.plan(QUICK, now=1000) is None)
    got = MP.plan(MULTI, now=1001)
    check("on the 9B, a multi-step task moves up to the 26B",
          got is not None and got.target == MP.BIG, got)
    check("a Live turn is never moved", MP.plan(MULTI, now=1002, live=True) is None)
    ACTIVE["id"] = "coding"
    check("a preset outside the pair is never moved", MP.plan(MULTI, now=1003) is None)

    settings(auto=True, idle_minutes=10)
    ACTIVE["id"] = MP.BIG
    MP.plan(MULTI, now=5000)
    check("on the 26B, a multi-step task stays", MP.plan(MULTI, now=5010) is None)
    check("a quick request soon after stays on the 26B",
          MP.plan(QUICK, now=5100) is None)
    got = MP.plan(QUICK, now=5100 + 10 * 60)
    check("a quick request after ten quiet minutes goes back to the 9B",
          got is not None and got.target == MP.EVERYDAY, got)

    settings(auto=True, idle_minutes=0)
    ACTIVE["id"] = MP.BIG
    MP.plan(MULTI, now=7000)
    got = MP.plan(QUICK, now=7001)
    check("return time 0: the very next quick request goes back to the 9B",
          got is not None and got.target == MP.EVERYDAY, got)

    settings(auto=True, idle_minutes=60, every_time=True)
    ACTIVE["id"] = MP.BIG
    MP.plan(MULTI, now=7500)
    got = MP.plan(QUICK, now=7501)
    check("switch every time: the next quick request goes back to the 9B, "
          "whatever the return time says", got is not None and got.target == MP.EVERYDAY, got)
    check("...and the status line says so", "every quick request" in MP.status_words(),
          MP.status_words())
    ACTIVE["id"] = MP.EVERYDAY
    got = MP.plan(MULTI, now=7502)
    check("...and a multi-step task still moves up", got is not None and got.target == MP.BIG,
          got)

    settings(auto=True, pin=26)
    ACTIVE["id"] = MP.EVERYDAY
    got = MP.plan(QUICK, now=8000)
    check("pinned to the 26B: even a quick request moves there",
          got is not None and got.target == MP.BIG, got)
    ACTIVE["id"] = MP.BIG
    check("...and it never moves away from the pin", MP.plan(QUICK, now=9000) is None)
    settings(auto=True, pin=9)
    ACTIVE["id"] = MP.EVERYDAY
    check("pinned to the 9B: a multi-step task stays", MP.plan(MULTI, now=9100) is None)


def t_switch():
    calls = []

    def ok(target):
        calls.append(target)
        return 200, {"ok": True}

    settings(auto=False)
    ACTIVE["id"] = MP.EVERYDAY
    good, said = MP.switch(MP.BIG, apply=ok)
    check("switch refuses while auto-pick is off, and touches nothing",
          good is False and not calls and "off" in said, (good, said, calls))
    settings(auto=True)
    good, said = MP.switch("coding", apply=ok)
    check("switch refuses any preset outside the pair", good is False and not calls, said)
    good, said = MP.switch(MP.BIG, apply=ok)
    check("switch goes through the preset road when on", good and calls == [MP.BIG],
          (good, said, calls))
    good, said = MP.switch(MP.BIG, apply=lambda t: (409, {"ok": False, "error": "busy"}))
    check("a refused switch says so and keeps the loaded model",
          good is False and "busy" in said and "already loaded answers" in said, said)

    def boom(target):
        raise RuntimeError("no")

    good, said = MP.switch(MP.BIG, apply=boom)
    check("a switch that raises is answered in words, never raised",
          good is False and "RuntimeError" in said, said)


def t_preset_road_checks_again():
    import jarvis_presets as JP
    seen = []
    real_body, real_choice = JP._apply_body, JP.choice
    JP._apply_body = lambda body, owner_ui=False: (seen.append((body, owner_ui))
                                                   or (200, {"ok": True}))
    try:
        settings(auto=False)
        JP.choice = lambda: MP.EVERYDAY
        code, out = JP.apply_for_model_pick(MP.BIG)
        check("the preset road refuses while auto-pick is off", code == 409 and not seen,
              (code, out))
        settings(auto=True)
        JP.choice = lambda: "coding"
        code, out = JP.apply_for_model_pick(MP.BIG)
        check("...and refuses when the chosen preset is outside the pair",
              code == 409 and not seen, (code, out))
        JP.choice = lambda: MP.EVERYDAY
        code, out = JP.apply_for_model_pick("medical")
        check("...and refuses a target outside the pair", code == 409 and not seen, (code, out))
        code, out = JP.apply_for_model_pick(MP.BIG)
        check("on, inside the pair: the click's own road, uncarded",
              code == 200 and seen == [({"preset": MP.BIG}, True)], (code, seen))
    finally:
        JP._apply_body, JP.choice = real_body, real_choice


# --- suggest only -------------------------------------------------------------
def t_suggest_gating():
    settings(suggest=False)
    ACTIVE["id"] = MP.EVERYDAY
    check("suggestions off: no question", MP.should_suggest(MULTI, "c1", now=100) is None)
    settings(suggest=True, auto=True)
    check("auto-pick on: it switches, so it never also asks",
          MP.should_suggest(MULTI, "c1", now=100) is None)
    settings(suggest=True)
    check("a quick request: no question", MP.should_suggest(QUICK, "c1", now=100) is None)
    ACTIVE["id"] = MP.BIG
    check("already on the 26B: no question", MP.should_suggest(MULTI, "c1", now=100) is None)
    ACTIVE["id"] = "coding"
    check("on another preset: no question", MP.should_suggest(MULTI, "c1", now=100) is None)
    ACTIVE["id"] = MP.EVERYDAY
    check("on the 9B, a multi-step task: the question",
          MP.should_suggest(MULTI, "c1", now=100) is not None)
    MP.asked("c1", {"role": "user", "content": MULTI}, now=100)
    check("never twice inside the spacing",
          MP.should_suggest(MULTI, "c2", now=100 + MP.SPACING_SECONDS - 1) is None)
    check("...and again once it has passed",
          MP.should_suggest(MULTI, "c2", now=100 + MP.SPACING_SECONDS) is not None)
    MP.arm_replay("c1", now=150, stay=True)
    check("after 'answer on the 9B', that conversation is not asked again for a while",
          MP.should_suggest(MULTI, "c1", now=150 + MP.SPACING_SECONDS) is None)
    settings(mode=MP.MODE_ASK)
    MP.asked("c3", {"role": "user", "content": MULTI}, now=100)
    check("always ask: asked again at once, with no spacing",
          MP.should_suggest(MULTI, "c4", now=101) is not None)
    settings(suggest=True)
    labels = [label for label, _d in MP.options_text()]
    check("three plain answers", labels == ["Switch to the 26B", "Answer on the 9B",
                                             "Stop suggesting this"], labels)
    check("the switch answer says it loads and asks on a card",
          "about 50 seconds" in MP.options_text()[0][1]
          and "card" in MP.options_text()[0][1], MP.options_text()[0])
    check("the question is the owner's own wording", MP.question() ==
          "This looks like a job for the 26B. Switch?")


def t_follows_the_presets_models():
    """The owner picked Gemma 4 12B as auto-pick's quick model (2026-12-13).
    Auto-pick moves by PRESET, so it follows whatever the Everyday preset runs;
    every sentence names the size from that preset's own model tag."""
    check("size from a plain tag", MP.size_of("qwen3.5:9b") == "9B")
    check("size from a tag with more after it",
          MP.size_of("gemma4:26b-a4b-it-qat") == "26B"
          and MP.size_of("gemma4:12b-it-qat") == "12B")
    check("a family number is never taken for the size",
          MP.size_of("qwen3.5:4b") == "4B" and MP.size_of("gemma4:e4b") == "")
    check("a tag with no colon", MP.size_of("qwen3-coder-30b-a3b-ud-q3-k-xl") == "30B")
    check("no size: ''", MP.size_of("") == "" and MP.size_of("mystery") == "")
    check("today: the 9B and the 26B, from the presets themselves",
          (MP.quick_name(), MP.big_name()) == ("the 9B", "the 26B"),
          (MP.quick_name(), MP.big_name()))
    real = MP.preset_model
    try:
        MP.preset_model = lambda pid: {MP.EVERYDAY: "gemma4:12b-it-qat",
                                       MP.BIG: "gemma4:26b-a4b-it-qat"}.get(pid, "")
        labels = [label for label, _d in MP.options_text()]
        check("Everyday on Gemma 4 12B: the answers say the 12B",
              labels[1] == "Answer on the 12B", labels)
        check("...the pin and the return time too",
              MP.pin_words(9) == "always the 12B (Everyday)"
              and MP.idle_words(10) == "back to the 12B after 10 minutes with no requests",
              (MP.pin_words(9), MP.idle_words(10)))
        settings(auto=True)
        check("...and the status line", "back to the 12B" in MP.status_words(),
              MP.status_words())
        settings()
        check("...and the Limits row's own words follow it",
              LIM_says("model_pick_pin", 9) == "always the 12B (Everyday)",
              LIM_says("model_pick_pin", 9))
        MP.preset_model = lambda pid: ""
        check("no model known: plain words, never a wrong size",
              (MP.quick_name(), MP.big_name()) == ("the quick model", "the big model"))
    finally:
        MP.preset_model = real
    check("the move itself is by preset: the quick target is Everyday's id",
          MP.PIN_PRESET[9] == MP.EVERYDAY and MP.PIN_PRESET[26] == MP.BIG)


def t_move_up_preference():
    """The owner's "with flexibility and preferences I can choose" (2026-12-14):
    he picks what counts as hard enough to move up. 2 is the shipped rule."""
    write = "write me an email to Sam about Friday"
    research = "research flights to Tokyo"
    settings()
    check("ships at 2, the usual", MP.move_up() == 2 and MP.overview()["move_up"] == 2)
    check("2: research moves up, a writing ask does not",
          MP.classify(research).kind == "multi_step" and MP.classify(write).kind == "quick")
    settings(move_up=1)
    check("1: research stays on the quick model", MP.classify(research).kind == "quick",
          MP.classify(research))
    check("1: a plainly several-step task still moves up",
          MP.classify(MULTI).kind == "multi_step"
          and MP.classify("do it step by step").kind == "multi_step")
    check("1: a long message alone does not move up",
          MP.classify("tell me " + "very " * 70 + "much").kind == "quick")
    settings(move_up=3)
    check("3: a writing ask moves up", MP.classify(write).kind == "multi_step",
          MP.classify(write))
    check("3: so does a summary or a message over 30 words",
          MP.classify("summarize this article").kind == "multi_step"
          and MP.classify("tell me " + "very " * 30 + "much").kind == "multi_step")
    check("3: a quick question is still quick", MP.classify(QUICK).kind == "quick")
    ACTIVE["id"] = MP.EVERYDAY
    settings(auto=True, move_up=3)
    check("auto-pick uses his rule", MP.plan(write, now=10, note=False) is not None
          and MP.plan(write, now=10, note=False).target == MP.BIG)
    check("...and the status line says it",
          "multi-step tasks and longer writing" in MP.status_words(), MP.status_words())
    settings(suggest=True, move_up=1)
    check("suggestions use the same rule",
          MP.should_suggest(research, "c9", now=5000) is None
          and MP.should_suggest(MULTI, "c9", now=5000) is not None)
    settings(move_up=7)
    check("a value outside 1, 2 and 3 reads as the usual",
          MP.move_up() == 2 and MP.classify(research).kind == "multi_step")
    check("the Limits row's own words",
          LIM_says("model_pick_move_up", 1) == "only clear multi-step tasks"
          and LIM_says("model_pick_move_up", 2) == "the usual multi-step tasks")
    settings()


def LIM_says(key, value):
    import jarvis_limits as LIM
    row = next(r for r in LIM.LIMITS if r.key == key)
    return row.says(value)


def t_replay():
    settings(suggest=True)
    MP.asked("r1", {"role": "user", "content": MULTI, "provenance": "pasted"}, now=1000)
    convo = [{"role": "user", "content": MULTI}, {"role": "assistant", "content": "q"},
             {"role": "user", "content": "2", "provenance": "voice", "live": True}]
    check("nothing is replayed before he answers",
          MP.take_replay(convo, "r1", now=1001) == convo)
    check("his answer arms the replay", MP.arm_replay("r1", now=1010))
    got = MP.take_replay(convo, "r1", now=1011)
    check("the next turn answers the ORIGINAL message, not '2'",
          got[-1]["content"] == MULTI, got[-1])
    check("...keeping the answer's own Live marks and the pasted mark",
          got[-1].get("live") is True and got[-1].get("provenance") == "pasted", got[-1])
    check("...and the conversation he sent is not changed in place", convo[-1]["content"] == "2")
    check("a replay is used once", MP.take_replay(convo, "r1", now=1012) == convo)
    MP.asked("r2", {"role": "user", "content": MULTI}, now=2000)
    check("an answer more than five minutes late arms nothing",
          MP.arm_replay("r2", now=2000 + MP.REPLAY_SECONDS + 1) is False)


def t_quick_answers():
    import jarvis_presets as JP
    import jarvis_quick as Q
    settings(suggest=True)
    MP.asked("q1", {"role": "user", "content": MULTI}, now=100)
    check("'answer on the 9B' lets the model answer the original message",
          Q._run_model_pick("model_pick_stay", "q1", 110) is None)
    check("...and the replay is armed for it",
          MP.take_replay([{"role": "user", "content": "2"}], "q1", now=111)[-1]["content"]
          == MULTI)
    MP.asked("q2", {"role": "user", "content": MULTI}, now=200)
    check("'stop suggesting this' answers the message too",
          Q._run_model_pick("model_pick_never", "q2", 210) is None)
    check("...and turns suggestions off in his file", MP.suggest_on() is False)

    real = JP.apply_from_body
    try:
        settings(suggest=True)
        JP.apply_from_body = lambda body: (403, {"ok": False, "error": "you said no"})
        MP.asked("q3", {"role": "user", "content": MULTI}, now=300)
        res = Q._run_model_pick("model_pick_switch", "q3", 310)
        check("a refused switch says so and offers only the 9B and stop",
              res is not None and "you said no" in res.reply
              and [c["label"] for c in res.choices] == ["Answer on the 9B",
                                                        "Stop suggesting this"],
              None if res is None else (res.reply, res.choices))
        asked_for = []
        JP.apply_from_body = lambda body: (asked_for.append(body) or (200, {"ok": True}))
        MP.asked("q4", {"role": "user", "content": MULTI}, now=400)
        check("an approved switch lets the 26B answer the original message",
              Q._run_model_pick("model_pick_switch", "q4", 410) is None)
        check("...through the CARDED preset road, for General",
              asked_for == [{"preset": MP.BIG}], asked_for)
    finally:
        JP.apply_from_body = real


# --- the agent: the pending switch happens after the keepalives start ---------
def t_agent():
    import jarvis_agent as A
    import jarvis_models
    import jarvis_presets as JP
    real_current, real_url = jarvis_models.current_model, JP.active_chat_url
    jarvis_models.current_model = lambda: MODELS[ACTIVE["id"]]
    JP.active_chat_url = lambda fallback=None: "http://lane-" + ACTIVE["id"]
    try:
        settings(auto=True)
        ACTIVE["id"] = MP.EVERYDAY
        msgs = [{"role": "user", "content": MULTI}]
        got = A._model_pick_choice(msgs, MODELS[MP.EVERYDAY], "http://chat",
                                   {"messages": msgs})
        check("choose_lane's helper returns a PENDING move to the 26B",
              got is not None and getattr(got, "pending", None) == MP.BIG
              and got.feature == "model_pick", got)
        live = [{"role": "user", "content": MULTI, "provenance": "voice", "live": True}]
        check("a Live turn gets no move",
              A._model_pick_choice(live, MODELS[MP.EVERYDAY], "http://chat",
                                   {"messages": live}) is None)

        cur = {"url": "http://chat", "model": MODELS[MP.EVERYDAY], "ctx": None,
               "feature": None}
        said = []

        def fake_switch(target):
            ACTIVE["id"] = target
            return True, "Switched."

        A._model_pick_switch(got, cur, announce=said.append, switch=fake_switch)
        check("the switch is announced with how long it takes",
              said and "26B" in said[0] and "about 50 seconds" in said[0], said)
        check("after the switch the turn goes to the 26B's own lane",
              cur["model"] == MODELS[MP.BIG] and cur["url"] == "http://lane-general"
              and cur["ctx"] == 32768, cur)

        ACTIVE["id"] = MP.EVERYDAY
        for name, kw in (("a crisis turn", {"crisis": True}), ("a Live turn", {"live": True})):
            cur = {"url": "http://chat", "model": MODELS[MP.EVERYDAY], "ctx": None,
                   "feature": None}
            A._model_pick_switch(got, cur, switch=fake_switch, **kw)
            check(f"{name} never switches", cur["model"] == MODELS[MP.EVERYDAY]
                  and ACTIVE["id"] == MP.EVERYDAY, cur)
        cur = {"url": "http://chat", "model": MODELS[MP.EVERYDAY], "ctx": None,
               "feature": None}
        said = []
        A._model_pick_switch(got, cur, announce=said.append,
                             switch=lambda t: (False, "Atlas could not switch."))
        check("a failed switch keeps the loaded model and says why",
              cur["model"] == MODELS[MP.EVERYDAY] and said[-1] == "Atlas could not switch.",
              (cur, said))

        settings(auto=False)
        ACTIVE["id"] = MP.BIG
        got = A._model_pick_choice(msgs, MODELS[MP.EVERYDAY], "http://chat",
                                   {"messages": msgs})
        check("after a suggest-mode switch, the turn goes to the model really loaded",
              got is not None and got.model == MODELS[MP.BIG]
              and got.url == "http://lane-general"
              and getattr(got, "pending", None) is None, got)
        ACTIVE["id"] = MP.EVERYDAY
        check("auto-pick off and nothing switched: no lane change at all",
              A._model_pick_choice(msgs, MODELS[MP.EVERYDAY], "http://chat",
                                   {"messages": msgs}) is None)
    finally:
        jarvis_models.current_model, JP.active_chat_url = real_current, real_url


def main() -> int:
    for t in (t_classify, t_shipped_defaults,
              t_turning_auto_on_is_one_card_and_off_is_at_once, t_plan, t_switch,
              t_preset_road_checks_again, t_suggest_gating, t_replay, t_quick_answers,
              t_agent, t_follows_the_presets_models, t_move_up_preference):
        try:
            t()
        except Exception as exc:                        # noqa: BLE001 - reported
            import traceback
            traceback.print_exc()
            check(f"{t.__name__} ran to the end", False, repr(exc))
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
