"""test_live_settings_by_asking.py - Live's timings and switches, by asking.

The owner's ask (2026-12-12): "I also want everything throughout atlas
adjustable in settings and through the chat or atlas live". Every Live timing
and switch already had a row in `jarvis_limits.LIMITS`, drawn by both Settings
screens, but only the quiet timeout could be changed by asking. This suite
proves the other six can be, through the same door:

  * each row is in `jarvis_settings_registry.NUMBER_SETTINGS` with ONE generic
    setter that calls `jarvis_limits.change` - the function both Settings
    screens POST to - converting seconds to the row's own unit once;
  * the typed / Live grammar ("set <name> to <length>", "turn on <name>")
    reaches it by one of the row's own names exactly, and nothing else does;
  * the chat's settings tool reads "1.5 seconds", "1500 ms" and "on"/"off";
  * a longer name wins over a shorter one it contains, and nothing else is
    guessed at;
  * an undo receipt holds the value in the setter's own unit.

Run:  python -B backend/test_live_settings_by_asking.py
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import jarvis_agent as AG                   # noqa: E402
import jarvis_limits as JL                  # noqa: E402
import jarvis_quick as Q                    # noqa: E402
import jarvis_settings_registry as R        # noqa: E402

PASSED: list = []
FAILED: list = []

NEW_ROWS = ("live_finish_pause_ms", "live_hold_seconds", "live_think_hold_seconds",
            "live_hold_words", "live_say_failures", "voice_on_graphics_card",
            # Live speed, 2026-12-19.
            "live_goes_first", "live_sentence_end_ms")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def row(key):
    return next((n for n in R.NUMBER_SETTINGS if n.key == key), None)


class FakeChange:
    """Stands in for `jarvis_limits.change` and records every body."""

    def __init__(self):
        self.bodies = []

    def __call__(self, body, *, peer=None, local=None):
        self.bodies.append(dict(body))
        return 200, {"ok": True, "said": "Done."}


def with_fake_change(fn):
    fake = FakeChange()
    saved = JL.change
    JL.change = fake
    try:
        fn(fake)
    finally:
        JL.change = saved


# --------------------------------------------------------------- the table

def t_every_live_row_is_in_the_table():
    check("the quiet timeout is still the first number row",
          R.NUMBER_SETTINGS and R.NUMBER_SETTINGS[0].key == "live_idle_seconds",
          [n.key for n in R.NUMBER_SETTINGS])
    for key in NEW_ROWS:
        setting = row(key)
        check(f"{key} is a number-table row", setting is not None)
        if setting is None:
            continue
        check(f"{key} names a real limits row", setting.limit() is not None)
        check(f"{key} has a 'the ...' name for the example sentence",
              any(str(n).startswith("the ") for n in setting.names), setting.names)
    for key in ("live_hold_words", "live_say_failures", "voice_on_graphics_card",
                "live_goes_first"):
        check(f"{key} is a switch", row(key).is_switch())
        check(f"{key} has no range", row(key).range_words() == "")
    for key in ("live_finish_pause_ms", "live_hold_seconds", "live_think_hold_seconds",
                "live_sentence_end_ms"):
        check(f"{key} is a length", not row(key).is_switch())
    owners: dict = {}
    for s in R.NUMBER_SETTINGS:
        for n in s.names:
            owners.setdefault(R._setting_words(n), set()).add(s.key)
    check("no name belongs to two rows",
          all(len(keys) == 1 for keys in owners.values()),
          {k: v for k, v in owners.items() if len(v) > 1})


# --------------------------------------------------------------- the setter

def t_the_setter_is_the_limits_route_in_the_rows_own_unit():
    def run(fake):
        out = row("live_finish_pause_ms").set(2.5)
        check("2.5 seconds is written as 2500 milliseconds",
              fake.bodies[-1] == {"key": "live_finish_pause_ms", "value": 2500},
              fake.bodies)
        check("...and the route's own sentence comes back", out.ok and out.said == "Done.")
        row("live_hold_seconds").set(180)
        check("3 minutes is written as 180 seconds",
              fake.bodies[-1] == {"key": "live_hold_seconds", "value": 180})
        row("live_think_hold_seconds").set(0)
        check("0 is written as 0",
              fake.bodies[-1] == {"key": "live_think_hold_seconds", "value": 0})
        row("voice_on_graphics_card").set(True)
        check("a switch is written as True",
              fake.bodies[-1] == {"key": "voice_on_graphics_card", "value": True})
        before = len(fake.bodies)
        wrong = row("live_say_failures").set(3)
        check("a number for a switch is refused and nothing is written",
              not wrong.ok and len(fake.bodies) == before, wrong)
        wrong = row("live_hold_seconds").set(True)
        check("on/off for a length is refused and nothing is written",
              not wrong.ok and len(fake.bodies) == before, wrong)
        check("...in plain words", "Nothing was changed" in wrong.said, wrong.said)
    with_fake_change(run)


def t_the_real_route_still_owns_the_range():
    out = row("live_finish_pause_ms").set(9)
    check("9 seconds is refused by the route's own range, not here", not out.ok, out)


def t_the_undo_value_is_in_the_setters_unit():
    check("1500 ms is 1.5 seconds", R.limit_setter_value(row("live_finish_pause_ms"), 1500) == 1.5)
    check("2000 ms is 2 seconds, whole",
          R.limit_setter_value(row("live_finish_pause_ms"), 2000) == 2
          and isinstance(R.limit_setter_value(row("live_finish_pause_ms"), 2000), int))
    check("seconds stay seconds", R.limit_setter_value(row("live_hold_seconds"), 120) == 120)
    check("a switch stays a switch",
          R.limit_setter_value(row("live_hold_words"), True) is True)


# --------------------------------------------------------------- the grammar

def t_the_grammar_reaches_each_row_by_its_own_name():
    cases = [
        ("set the live finish pause to 2 seconds", "live_finish_pause_ms", 2),
        ("set the live finish pause to 1500 milliseconds", "live_finish_pause_ms", 1.5),
        ("change how long live waits for me to finish talking to 2.5 seconds",
         "live_finish_pause_ms", 2.5),
        ("set the live hold time to 3 minutes", "live_hold_seconds", 180),
        ("set how long hold on waits in live to 1 minute", "live_hold_seconds", 60),
        ("set the live thinking hold to 0", "live_think_hold_seconds", 0),
        ("turn on the live hold on words", "live_hold_words", True),
        ("turn off the live failure line", "live_say_failures", False),
        ("turn on the voice on the graphics card", "voice_on_graphics_card", True),
        ("set the gpu voice to off", "voice_on_graphics_card", False),
        ("turn off live goes first", "live_goes_first", False),
        ("turn on the live goes first switch", "live_goes_first", True),
        ("set the live sentence wait to 0.8 seconds", "live_sentence_end_ms", 0.8),
        ("set the live end of sentence wait to 500 milliseconds", "live_sentence_end_ms", 0.5),
    ]
    for phrase, key, value in cases:
        got = Q.match(phrase)
        check(f"{phrase!r} -> {key} = {value!r}",
              got is not None and got.name == "settings_limit"
              and got.f.get("key") == key and got.f.get("value") == value, got)


def t_the_grammar_claims_nothing_else():
    for phrase in ("set a timer to 3 minutes", "set the oven to 200",
                   "set the live finish pause to banana",
                   "set the live hold time to on", "turn on the live hold time"):
        got = Q.match(phrase)
        check(f"{phrase!r} is not a Live row change",
              got is None or got.name != "settings_limit", got)
    got = Q.match("set the live timeout to 3 minutes")
    check("the quiet timeout keeps its own runner",
          got is not None and got.name == "live_idle_set", got)


# --------------------------------------------------------------- the matcher

def t_the_longer_name_wins_and_nothing_else_is_guessed():
    got = R.find_number_setting_words("how long live waits for me to finish talking")
    check("'... for me to finish talking' is the finish pause, not the quiet timeout",
          got is not None and got.key == "live_finish_pause_ms", got)
    got = R.find_number_setting_words("how long live waits before it turns off")
    check("the quiet timeout's own name still finds it",
          got is not None and got.key == "live_idle_seconds", got)
    got = R.find_number_setting_words("how long atlas live waits")
    check("'atlas' is filler the way 'jarvis' is",
          got is not None and got.key == "live_idle_seconds", got)
    got = R.find_number_setting_words("the live hold time and the live finish pause")
    check("two rows named at once is refused", got is None, got)


# --------------------------------------------------------------- the chat tool

def t_the_chat_tool_reads_lengths_and_switches():
    cases = {"1.5 seconds": 1.5, "1500 ms": 1.5, "2000 milliseconds": 2,
             "3 minutes": 180, "90s": 90, "zero seconds": 0, "a minute": 60,
             "on": True, "off": False, "banana": None}
    for text, want in cases.items():
        got = AG._number_setting_seconds(text)
        check(f"{text!r} reads as {want!r}", got == want and type(got) is type(want),
              repr(got))


def t_the_chat_tool_changes_a_live_row():
    real_receipt = getattr(Q, "_settings_receipt", None)
    Q._settings_receipt = lambda *a, **k: None

    class _Watch:
        cards = 0
        read = None
        provenance = None
        app_context = None
        flags = None
        newest_own_words = ""

    def run(fake):
        for setting, value, body in (
                ("the live finish pause", "2.5 seconds",
                 {"key": "live_finish_pause_ms", "value": 2500}),
                ("the voice on the graphics card", "on",
                 {"key": "voice_on_graphics_card", "value": True})):
            convo, steps = [], []
            AG._settings_call({"setting": setting, "value": value}, {"id": "c1"},
                              convo, steps, lambda *a, **k: None, watch=_Watch())
            check(f"the chat tool sets {setting!r} through the limits route",
                  fake.bodies and fake.bodies[-1] == body, fake.bodies)
        before = len(fake.bodies)
        convo, steps = [], []
        AG._settings_call({"setting": "the live failure line", "value": "3 seconds"},
                          {"id": "c2"}, convo, steps, lambda *a, **k: None,
                          watch=_Watch())
        check("a length for a switch changes nothing", len(fake.bodies) == before,
              fake.bodies)
    try:
        with_fake_change(run)
    finally:
        if real_receipt is not None:
            Q._settings_receipt = real_receipt


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn) and fn.__module__ == "__main__":
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
