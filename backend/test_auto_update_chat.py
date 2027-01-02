"""test_auto_update_chat.py - auto-update on or off by chat, after a card
(2026-12-26, the owner's pick "Both").

    python3 -B backend/test_auto_update_chat.py

WHAT THIS PINS.
  1. "turn on auto-update", "turn off automatic updates" and "is auto-update
     on?" reach their own intent, and "update Atlas" keeps its own.
  2. With the PC app's facts, a change raises ONE `change_own_config` card whose
     detail names the app's own store key and the value, which is the only card
     the app acts on (update.rs `auto_update_card_value`).
  3. Asking for the state it is already in, or asking the state, raises nothing.
  4. With no app facts (the phone) or an app too old to report the switch,
     nothing is raised and the reply says where to change it.
  5. A tier other than "ask" raises nothing.
  6. The answer never says anything changed before a yes.

No network, no real gate: the gate and the thread starter are recorders.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-auto-update-chat-"))
for key in ("OPENJARVIS_HOME", "JARVIS_HOME"):
    os.environ[key] = str(_TMP)
os.environ["JARVIS_LOG_DIR"] = str(_TMP / "logs")
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP / "config")
(_TMP / "config").mkdir(parents=True, exist_ok=True)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py")
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def facts(on):
    return {"version": "0.2.900", "can_update": True, "auto_update": on}


def run(on, desktop, tier="ask"):
    cards, started = [], []

    def gate(action, detail, prompt):
        cards.append((action, detail, prompt))

    def spawn(fn):
        started.append(fn)
        fn()

    out = Q._run_auto_update({"on": on}, desktop, spawn=spawn,
                             tier_of=lambda a: tier, gate=gate)
    return out, cards, started


def t_the_sentences_reach_their_own_intent():
    for text, want in [("turn on auto-update", True), ("Turn on auto update please", True),
                       ("switch on automatic updates", True), ("enable quiet updates", True),
                       ("update yourself automatically", True),
                       ("turn off auto-update", False), ("turn auto updates off", False),
                       ("stop updating automatically", False), ("disable automatic updates", False),
                       ("is auto-update on", None), ("do you update automatically", None)]:
        got = Q.match(text)
        check(f"{text!r} -> auto_update {want}",
              got is not None and got.name == "auto_update" and got.f.get("on") is want,
              got)
    got = Q.match("update atlas")
    check("'update atlas' keeps its own intent",
          got is not None and got.name == "update_start", got)


def t_a_change_raises_one_card_with_the_apps_own_key():
    out, cards, _ = run(True, facts(False))
    check("one card", len(cards) == 1, cards)
    action, detail, prompt = cards[0]
    check("the everyday settings card", action == "change_own_config", action)
    check("names the app's store key", detail.get("setting") == "updates.auto_install_signed",
          detail)
    check("carries the value", detail.get("value") is True, detail)
    check("says Windows Hello asks", "Windows Hello" in prompt and "Windows Hello" in out.reply,
          out.reply)
    check("nothing changed yet", "Nothing has been changed yet" in out.reply, out.reply)
    check("a phone yes is offered", "phone" in out.reply and "does not change" not in out.reply,
          out.reply)
    out, cards, _ = run(False, facts(True))
    check("off is one card too", len(cards) == 1 and cards[0][1]["value"] is False, cards)
    check("off needs no Windows Hello", "Windows Hello" not in out.reply, out.reply)


def t_a_yes_away_from_the_pc_app_is_sent_to_it():
    class V:
        tier, allowed, outcome, request_id = "ask", True, "approved", "abc"
    sent = []

    def after(by, verdict=V(), value=True):
        sent.clear()
        Q._auto_update_after_yes(verdict, {"value": value}, who=lambda rid: by,
                                 publish=lambda name, data: sent.append((name, data)))
        return list(sent)

    got = after("phone")
    check("a phone yes sends the event", len(got) == 1 and got[0][0] == "auto_update_switch"
          and got[0][1]["value"] is True and got[0][1]["at"] > 0, got)
    check("off is sent as off", after("phone", value=False)[0][1]["value"] is False)
    check("the PC app's own Approve sends nothing", after("desktop_spotlight") == [])
    check("an unreadable answerer sends nothing", after("") == [])

    class No(V):
        allowed, outcome = False, "denied"
    check("a denial sends nothing", after("phone", No()) == [])
    check("no verdict sends nothing", after("phone", None) == [])


def t_only_turning_it_on_needs_the_phones_own_signature():
    import jarvis_owner_check as O
    row = {"action": "change_own_config",
           "detail": '{"setting": "updates.auto_install_signed", "value": true}'}
    check("turning on does", O.turns_on_auto_update(row))
    check("turning off does not", not O.turns_on_auto_update(
        {**row, "detail": {"setting": "updates.auto_install_signed", "value": False}}))
    check("another setting does not", not O.turns_on_auto_update(
        {**row, "detail": {"setting": "x", "value": True}}))
    check("an unreadable detail does not", not O.turns_on_auto_update({**row, "detail": "{"}))


def t_no_change_raises_nothing():
    for on, now in [(True, True), (False, False), (None, True), (None, False)]:
        out, cards, started = run(on, facts(now))
        check(f"on={on} with switch {now}: no card", not cards and not started, cards)
    on = run(None, facts(True))[0].reply
    check("state on is said, and that nothing installs",
          "every few hours" in on and "never installs" in on, on)
    off = run(None, facts(False))[0].reply
    check("state off is said", "is off" in off and "Nothing installs" in off, off)


def t_no_app_facts_raises_nothing_and_says_where():
    for desktop in (None, {"version": "0.2.900", "can_update": True}, {"auto_update": True}):
        out, cards, _ = run(True, desktop)
        check(f"{desktop}: no card", not cards, cards)
        check(f"{desktop}: says where", "Settings, then Updates" in out.reply, out.reply)
        check(f"{desktop}: nothing changed", "Nothing was changed" in out.reply, out.reply)


def t_a_looser_tier_raises_nothing():
    for tier in ("auto", "notify", "block"):
        out, cards, _ = run(True, facts(False), tier=tier)
        check(f"tier {tier}: no card", not cards, cards)


def t_the_whole_route_answers_without_the_model():
    import inspect
    src = inspect.getsource(Q)
    check("the route sends the intent to its runner",
          'if n == "auto_update":\n        return _run_auto_update(f, desktop)' in src)


if __name__ == "__main__":
    for fn in (t_the_sentences_reach_their_own_intent,
               t_a_change_raises_one_card_with_the_apps_own_key,
               t_a_yes_away_from_the_pc_app_is_sent_to_it,
               t_only_turning_it_on_needs_the_phones_own_signature,
               t_no_change_raises_nothing,
               t_no_app_facts_raises_nothing_and_says_where,
               t_a_looser_tier_raises_nothing,
               t_the_whole_route_answers_without_the_model):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
