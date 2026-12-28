#!/usr/bin/env python3
"""test_settings_wording.py - a setting answers to everyday wording, not one phrase.

    python3 backend/test_settings_wording.py

WHY (2026-12-20, the settings review). `test_live_settings_parity.py` proves
every setting changes the same way in typed chat and Live - but it asks each
one in ONE shape, "turn on <first name>" or "set <first name> to <value>". The
review ran 2,000+ everyday sentences through the real matcher and found that
one shape was most of what worked: "turn X off" reached 11 of 54 switches,
"make X Y" and "use Y for X" none of the 24 named choices, a Live length could
not be made "longer", twelve settings knew "Jarvis ..." but not "Atlas ...",
and four sentences changed the wrong thing or launched an "app".
`jarvis_quick._settings_rephrase_match` closed that; this suite keeps it closed.

FOUR LISTS:

  * EVERY SETTING, SEVERAL WORDINGS - each switch, choice, Live length and
    app-kept setting is asked in several shapes, built from its own first name,
    and each must reach the SAME intent the plain sentence reaches. A setting
    added later is covered automatically.
  * THE WRONG TURNS - the sentences that used to change the wrong setting, or
    nothing, now reach the right one (or the model, never the wrong one).
  * THE ATLAS NAME - every name the registry spells "jarvis" also works as
    "atlas".
  * STAYS WHERE IT WAS - sentences that are NOT a setting change must keep
    their own answer: "stop the music", "make dinner", "start spotify".

No network, no model, nothing written: only `jarvis_quick.match` is called.
"""
from __future__ import annotations

import re
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py", "jarvis_settings_registry.py", "jarvis_limits.py")

import jarvis_quick as Q                    # noqa: E402
import jarvis_settings_registry as R        # noqa: E402

PASSED: list = []
FAILED: list = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def key_of(intent):
    """What a settings intent changes, comparable across intent names."""
    if intent is None:
        return None
    f = dict(intent.f or {})
    if intent.name == "live_idle_set":
        return ("limit", "live_idle_seconds", f.get("seconds"))
    if intent.name in ("settings_bool", "feature_switch", "feature_change_apply"):
        return ("switch", f.get("key"), f.get("on"))
    if intent.name in ("settings_choice", "control_set"):
        return ("choice", f.get("key"), f.get("value"))
    if intent.name == "settings_limit":
        return ("limit", f.get("key"), f.get("value"))
    if intent.name == "app_setting":
        return ("app", f.get("key"), f.get("value"))
    return (intent.name, tuple(sorted((k, str(v)) for k, v in f.items())))


def bare(name):
    return R._bare(name).lower()


# ------------------------------------------------------------- every setting

SWITCH_SHAPES = {
    True: ("switch {n} on", "please turn {n} on", "turn {n} on", "start {n}",
           "activate {n}", "can you turn on {n}", "hey atlas, turn {n} on"),
    False: ("switch {n} off", "turn {n} off", "{n} off please", "stop {n}",
            "no more {n}", "i don't want {n}", "disable {n}"),
}


def t_every_switch_answers_to_everyday_wording():
    """Each on/off switch: the same switch, the same way, in every shape."""
    #: Switches whose plain sentence is owned by an older lane on purpose, so a
    #: different (still correct) intent answers some shapes.
    for b in R.BOOL_SETTINGS:
        n = bare(b.names[0])
        for on, shapes in SWITCH_SHAPES.items():
            want = key_of(Q.match(("turn on " if on else "turn off ") + n))
            if want is None:
                continue
            for shape in shapes:
                said = shape.format(n=n)
                got = Q.match(said)
                # Two sentences main already reads as a command of their own,
                # which do the same job: they keep it.
                if said in _OWN_COMMAND:
                    check(f"{said!r} keeps its own command",
                          got is not None and (got.name, got.f) == _OWN_COMMAND[said],
                          (got and (got.name, got.f)))
                    continue
                check(f"{said!r} reaches {b.key} {'on' if on else 'off'}",
                      got is not None and key_of(got)[:3] == want[:3]
                      or (got is not None and got.name == "wifi_reconnect_set"
                          and b.key == "wifi_auto_reconnect"),
                      (got and (got.name, got.f), want))


#: "start call recording" starts recording now; "stop coaching pause" is resume.
_OWN_COMMAND = {
    "start call recording": ("call_record", {"action": "arm"}),
    "stop call recording": ("call_record", {"action": "stop"}),
    "stop coaching pause": ("coaching_resume", {}),
}

CHOICE_SHAPES = ("make {n} {v}", "use {v} for {n}", "i want {n} to be {v}",
                 "{n} should be {v}", "change {n} to {v}")


def t_every_choice_answers_to_everyday_wording():
    for c in R.CHOICE_SETTINGS:
        options = c.options() or {}
        if not options:
            continue
        n = bare(c.names[0])
        value = sorted(options)[-1]
        want = Q.match(f"set {n} to {value}")
        if want is None:
            continue
        for shape in CHOICE_SHAPES:
            said = shape.format(n=n, v=value)
            got = Q.match(said)
            check(f"{said!r} reaches {c.key}",
                  got is not None and got.name == want.name and got.f == want.f,
                  (got and (got.name, got.f), (want.name, want.f)))


def t_a_live_length_can_be_longer_or_shorter():
    """"make the live timeout longer" is the same intent as a length, inside
    the row's own range, worked out from the value now - never a guess."""
    import jarvis_limits as JL
    for n in R.NUMBER_SETTINGS:
        if n.is_switch():
            continue
        row = n.limit()
        if row.kind == "time":      # a clock time has no "longer"
            continue
        name = bare(n.names[0])
        now = float(JL.value_of(row))
        for said, up in ((f"make {name} longer", True), (f"make {name} shorter", False),
                         (f"increase {name}", True), (f"reduce {name}", False)):
            got = Q.match(said)
            k = key_of(got)
            ok = k is not None and k[0] == "limit" and k[1] == n.key
            if ok:
                value = float(k[2])
                unit_value = value * 1000 if row.unit == "milliseconds" else value
                ok = float(row.low) <= unit_value <= float(row.high) and (
                    unit_value >= now if up else unit_value <= now)
            check(f"{said!r} moves {n.key} {'up' if up else 'down'} inside its range",
                  ok, (got and (got.name, got.f), now))
        said = f"make {name} 2 minutes"
        got = Q.match(said)
        check(f"{said!r} reaches {n.key}",
              key_of(got) is not None and key_of(got)[1] == n.key, got)


def t_every_app_kept_switch_answers_to_hide_and_show():
    for a in R.APP_SETTINGS:
        if a.choices:
            continue
        n = bare(a.names[0])
        for said, on in ((f"turn {n} off", False), (f"switch {n} on", True),
                         (f"hide {n}", False)):
            got = Q.match(said)
            if said.startswith("hide hide"):
                continue
            check(f"{said!r} reaches the app setting {a.key}",
                  got is not None and got.name == "app_setting"
                  and got.f.get("key") == a.key and got.f.get("value") is on,
                  got and (got.name, got.f))


# ------------------------------------------------------------- the wrong turns

def t_the_wrong_turns_are_fixed():
    got = Q.match("set how long live stays open while atlas is thinking to 30 seconds")
    check("the thinking hold's own first name changes the thinking hold, not the quiet timeout",
          key_of(got) == ("limit", "live_think_hold_seconds", 30), got)
    got = Q.match("turn on keep atlas quiet during my hours")
    check("'keep Atlas quiet during my hours' is never read as notification quiet hours",
          got is None or (got.f or {}).get("key") != "pc_quiet_hours", got)
    for said in ("start quiet hours at 10pm", "start a new chat after an hour idle"):
        got = Q.match(said)
        check(f"{said!r} is not an app to launch",
              got is None or got.name != "open_app", got)
    for said, key, on in (("turn web search off", "web_search", False),
                          ("turn quiet hours on", "pc_quiet_hours", True)):
        got = Q.match(said)
        check(f"{said!r} is not refused as 'more than one switch'",
              key_of(got) == ("switch", key, on), got)
    got = Q.match("switch alarm sounds on")
    check("'switch alarm sounds on' changes the switch instead of describing reminders",
          key_of(got) == ("switch", "pc_alarm_sounds", True), got)


# ------------------------------------------------------------- the Atlas name

def t_every_atlas_name_reaches_its_setting():
    # The old "jarvis" spellings left the registry with the 2026-12-20 rename,
    # so this holds the Atlas names to the setting their row's other names reach.
    rows = [("switch", b) for b in R.BOOL_SETTINGS]
    rows += [("choice", c) for c in R.CHOICE_SETTINGS]
    rows += [("limit", n) for n in R.NUMBER_SETTINGS]
    covered, old = 0, []
    for kind, row in rows:
        old += [n for n in row.names if "jarvis" in n.lower()]   # Atlas: the old name

        def said(name):
            if kind == "switch" or (kind == "limit" and row.is_switch()):
                return f"turn on {name}"
            if kind == "choice":
                options = row.options() or {}
                return f"set {name} to {sorted(options)[0]}" if options else ""
            return f"set {name} to 2 minutes"

        others = [Q.match(said(n)) for n in row.names if "atlas" not in n.lower() and said(n)]
        routes = [key_of(m) for m in others if m is not None]
        for name in row.names:
            if "atlas" not in name.lower() or not said(name) or not routes:
                continue
            got = Q.match(said(name))
            covered += 1
            check(f"{said(name)!r} reaches the same setting as its other names",
                  got is not None and key_of(got) in routes,
                  (got and (got.name, got.f), routes))
    check("no setting is still named after the old name", not old, old)
    check("the Atlas check covered the registry's Atlas names", covered >= 10, covered)


# ------------------------------------------------------------- stays where it was

def t_other_sentences_keep_their_own_answer():
    for said, want in (("stop the music", None), ("make dinner", None),
                       ("start spotify", "open_app"), ("open notepad", "open_app"),
                       ("start the timer for 5 minutes", "timer_set"),
                       ("does the reminder make a sound", "reminder_sound"),
                       ("turn off the kitchen light", None),
                       ("make the floating face bigger", "app_setting")):
        got = Q.match(said)
        name = None if got is None else got.name
        if want is None:
            check(f"{said!r} is not read as a setting change",
                  name is None or (name not in Q._REPHRASE_KEEPS), name)
        else:
            check(f"{said!r} keeps its own answer ({want})", name == want, name)


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("t_") and callable(v)]
    for fn in tests:
        try:
            fn()
        except Exception:                   # noqa: BLE001
            FAILED.append(fn.__name__)
            print(f"FAIL  {fn.__name__} raised:\n{traceback.format_exc()}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED[:20]))
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
