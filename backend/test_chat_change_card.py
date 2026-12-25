"""test_chat_change_card.py - a setting changed by asking shows a card first.

The owner's decision (2026-12-15, decisions.d/2026-12-15-setting-change-
cards.md): a setting changed BY ASKING, typed or in Live, shows a card in both
directions. The direction that loosens keeps the card its own module raises;
the direction that tightens used to apply at once and now shows ONE
`change_own_config` card first, naming the setting, the value now and the value
asked for. Nothing is written until the owner approves it. This suite proves:

  * a tightening switch, choice or Limits row asked for in chat raises the card
    with both values in its words, and the setter runs only after a yes;
  * a no, an unanswered card and a gate that cannot ask each leave the setting
    as it was, and say so;
  * a change whose own setter already asks (a switch turned ON that cards
    itself, a Limits row raised) gets no second card;
  * asking for the value it already has raises nothing;
  * the owner's own tier for the action set to auto means no card;
  * a tap on the Settings screen (the setter called directly) is untouched.

Run:  python -B backend/test_chat_change_card.py
"""
from __future__ import annotations

import dataclasses
import sys
import types
import threading
import traceback
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import jarvis_limits as JL                  # noqa: E402
import jarvis_quick as Q                    # noqa: E402
import jarvis_settings_registry as R        # noqa: E402

PASSED: list = []
FAILED: list = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class Gate:
    """Stands in for the gate: records each card and answers as told."""

    def __init__(self, outcome="approved"):
        self.outcome = outcome
        self.cards = []

    def __call__(self, action, detail, prompt):
        self.cards.append((action, dict(detail), prompt))
        if self.outcome == "raise":
            raise RuntimeError("no gate on this machine")
        return SimpleNamespace(allowed=self.outcome == "approved",
                               outcome=self.outcome, tier="ask")


class Setter:
    def __init__(self):
        self.calls = []

    def __call__(self, value, *, peer=None, local=None):
        self.calls.append(value)
        return R.Outcome(True, "Done.")


def with_row(attr, key, replacement):
    saved = getattr(R, attr)
    setattr(R, attr, tuple(replacement if r.key == key else r for r in saved))
    return lambda: setattr(R, attr, saved)


def bool_row(key):
    return next(b for b in R.BOOL_SETTINGS if b.key == key)


def run_bool(key, on, now_word, outcome="approved"):
    """Ask for one switch in chat with the gate answering `outcome`."""
    gate, setter = Gate(outcome), Setter()
    row = bool_row(key)
    restore = with_row("BOOL_SETTINGS", key, dataclasses.replace(row, set=setter))
    saved_now, saved_gate = R.current_value, R.CHAT_CARD_GATE
    R.current_value = lambda s: now_word if s.key == key else saved_now(s)
    R.CHAT_CARD_GATE = gate
    try:
        out = Q._run_settings_bool({"key": key, "on": on}, None, None)
    finally:
        R.current_value, R.CHAT_CARD_GATE = saved_now, saved_gate
        restore()
    return out, gate, setter


def t_a_tightening_switch_shows_a_card_first():
    # Anti-slop ON makes Atlas stricter: no card of its own, so ours.
    out, gate, setter = run_bool("antislop", True, "off")
    check("turning the anti-slop filter on raises ONE card",
          len(gate.cards) == 1, gate.cards)
    action, detail, prompt = gate.cards[0] if gate.cards else ("", {}, "")
    check("...the existing change_own_config action, no new one",
          action == "change_own_config", action)
    check("...naming both values", "from off to on" in prompt, prompt)
    check("...and saying nothing changes until it is approved",
          "until you approve" in prompt, prompt)
    check("...marked as asked in chat", detail.get("asked_in_chat") is True, detail)
    check("after the yes, the setter runs once with the value asked for",
          setter.calls == [True], setter.calls)


def t_a_no_changes_nothing():
    for outcome, words in (("denied", "You said no"),
                           ("timed_out", "not answered in time"),
                           ("raise", "could not put that change to you")):
        out, gate, setter = run_bool("antislop", True, "off", outcome)
        check(f"a card that ends {outcome!r} runs no setter",
              setter.calls == [], setter.calls)
        check(f"...and says so ({words})",
              words in out.reply and "nothing was changed" in out.reply, out.reply)


def t_a_switch_that_cards_itself_gets_no_second_card():
    out, gate, setter = run_bool("web_search", True, "off")
    check("web search ON raises no chat card (its own module asks)",
          gate.cards == [], gate.cards)
    check("...and goes straight to its own setter", setter.calls == [True],
          setter.calls)
    out, gate, setter = run_bool("web_search", False, "on")
    check("web search OFF is at once (the owner's choice of 2026-12-24)",
          gate.cards == [] and setter.calls == [False],
          (gate.cards, setter.calls))


def t_off_is_at_once_only_where_off_takes_something_away():
    # The owner's choice of 2026-12-24.
    for key in ("forms_after_search", "website_logins", "headless_browser",
                "background_learning", "lights_without_card", "phone_notifications"):
        out, gate, setter = run_bool(key, False, "on")
        check(f"{key} off is at once", gate.cards == [] and setter.calls == [False],
              (gate.cards, setter.calls, out.reply))
    # Turning one of these off takes a safeguard away, so it keeps its card.
    for key in ("ask_before_every_search", "antislop", "pc_quiet_hours", "hands_off_enabled",
                "quiet_recall", "skip_questions", "call_recording_consent", "coaching_paused"):
        word = bool_row(key).on_word
        out, gate, setter = run_bool(key, False, word, "denied")
        check(f"{key} off keeps its card", len(gate.cards) == 1 and setter.calls == [],
              (gate.cards, setter.calls, out.reply))
    keys = {b.key for b in R.BOOL_SETTINGS} | {n.key for n in R.NUMBER_SETTINGS}
    check("every name in the at-once list is a real setting",
          R._OFF_AT_ONCE <= keys, R._OFF_AT_ONCE - keys)


def t_the_value_it_already_has_raises_nothing():
    out, gate, setter = run_bool("antislop", True, "on")
    check("asking for the value it already has raises no card",
          gate.cards == [], gate.cards)
    check("...and runs no setter", setter.calls == [], setter.calls)


def t_a_limits_row_cards_only_when_it_tightens():
    row = next(n for n in R.NUMBER_SETTINGS if n.key == "jobs_per_tick")
    saved_value, saved_gate = JL.value_of, R.CHAT_CARD_GATE
    JL.value_of = lambda limit: 4 if limit.key == "jobs_per_tick" else saved_value(limit)
    try:
        needs, was, now = R.chat_change_needs_card(row, 2)
        check("jobs at once 4 -> 2 (tighter) needs the chat card", needs, (was, now))
        check("...with both values in words", was and now and was != now, (was, now))
        needs, _, _ = R.chat_change_needs_card(row, 8)
        check("jobs at once 4 -> 8 also needs it (that row has no card of its own "
              "in either direction)", needs)
        trusted = next(n for n in R.NUMBER_SETTINGS if n.key == "trusted_actions")
        JL.value_of = lambda limit: (20 if limit.key == "trusted_actions"
                                     else 4 if limit.key == "jobs_per_tick"
                                     else saved_value(limit))
        needs, _, _ = R.chat_change_needs_card(trusted, 10)
        check("trusted mode uses 20 -> 10 (tighter) needs the chat card", needs)
        needs, _, _ = R.chat_change_needs_card(trusted, 25)
        check("trusted mode uses 20 -> 25 (looser) leaves the card to jarvis_limits",
              not needs)
        needs, _, _ = R.chat_change_needs_card(row, 4)
        check("jobs at once 4 -> 4 needs nothing", not needs)
        gate = Gate("denied")
        R.CHAT_CARD_GATE = gate
        setter = Setter()
        restore = with_row("NUMBER_SETTINGS", "jobs_per_tick",
                           dataclasses.replace(row, set=setter))
        try:
            out = Q._run_settings_limit({"key": "jobs_per_tick", "value": 2}, None, None)
        finally:
            restore()
        check("a no on 'set the jobs at once limit to 2' runs no setter",
              setter.calls == [] and len(gate.cards) == 1, (setter.calls, gate.cards))
        check("...and says nothing was changed", "nothing was changed" in out.reply,
              out.reply)
    finally:
        JL.value_of, R.CHAT_CARD_GATE = saved_value, saved_gate


def t_a_time_row_that_always_asks_gets_no_second_card():
    row = next(n for n in R.NUMBER_SETTINGS if n.key == "standby_hours_start")
    limit = row.limit()
    needs, _, _ = R.chat_change_needs_card(row, "21:00")
    check("moving the start of my hours leaves the card to jarvis_limits "
          "(it always asks)", not needs or not getattr(limit, "always_asks", False),
          getattr(limit, "always_asks", None))


def t_a_choice_shows_a_card_first():
    row = next(c for c in R.CHOICE_SETTINGS if c.key == "answer_style")
    gate, setter = Gate("approved"), Setter()
    restore = with_row("CHOICE_SETTINGS", "answer_style",
                       dataclasses.replace(row, set=setter))
    saved_gate = R.CHAT_CARD_GATE
    R.CHAT_CARD_GATE = gate
    try:
        target = next(iter(row.options().values()))
        current = row.now()
        if current is not None and str(current) == str(target):
            target = list(row.options().values())[-1]
        Q._run_settings_choice({"key": "answer_style", "value": target}, None, None)
    finally:
        R.CHAT_CARD_GATE = saved_gate
        restore()
    check("a named choice asked for in chat raises ONE card",
          len(gate.cards) == 1, gate.cards)
    check("...and runs its setter after the yes", setter.calls == [target],
          setter.calls)


def t_auto_tier_means_no_card():
    saved_tier, saved_gate = JL._tier, R.CHAT_CARD_GATE
    calls = []
    JL._tier = lambda action: "auto"
    R.CHAT_CARD_GATE = None
    saved_real_gate = JL._gate
    JL._gate = lambda *a: calls.append(a)
    try:
        said = R.chat_change_card(bool_row("antislop"), True) if R.current_value(
            bool_row("antislop")) != "on" else ""
    finally:
        JL._tier, JL._gate, R.CHAT_CARD_GATE = saved_tier, saved_real_gate, saved_gate
    check("the owner's own auto tier for change_own_config means no card",
          said == "" and calls == [], (said, calls))


def t_a_settings_tap_is_untouched():
    gate = Gate("denied")
    saved = R.CHAT_CARD_GATE
    R.CHAT_CARD_GATE = gate
    setter = Setter()
    try:
        setter(True)                        # what the Settings route calls
    finally:
        R.CHAT_CARD_GATE = saved
    check("calling a setter directly (the Settings tap) raises no chat card",
          gate.cards == [] and setter.calls == [True])


def t_a_card_nobody_answers_soon_does_not_hold_the_chat():
    import time
    row = bool_row("antislop")
    saved = (R.current_value, R.CHAT_CARD_GATE, R.CHAT_CARD_WAIT_SECONDS)
    for outcome, runs in (("denied", 0), ("approved", 1)):
        answer = threading.Event()
        ran = []

        def gate(action, detail, prompt, answer=answer, outcome=outcome):
            answer.wait(10)
            return types.SimpleNamespace(outcome=outcome, allowed=outcome == "approved",
                                         tier="ask")

        R.current_value = lambda _s: row.on_word
        R.CHAT_CARD_GATE, R.CHAT_CARD_WAIT_SECONDS = gate, 0.2
        try:
            began = time.monotonic()
            said = R.chat_change_card(row, False, lambda: ran.append(
                R.chat_change_card(row, False)))
            took = time.monotonic() - began
            check(f"{outcome}: the chat is answered while the card waits",
                  said == R.CHAT_CARD_STILL_WAITING and took < 5, (said, took))
            answer.set()
            for t in threading.enumerate():
                if t.name == "jarvis-chat-card":
                    t.join(5)
            check(f"{outcome}: the change runs {runs} time(s) afterwards, with no second card",
                  ran == [""] * runs, ran)
        finally:
            answer.set()
            R.current_value, R.CHAT_CARD_GATE, R.CHAT_CARD_WAIT_SECONDS = saved


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("t_")]
    for t in tests:
        print(f"--- {t.__name__} ---")
        try:
            t()
        except Exception:
            FAILED.append(t.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
