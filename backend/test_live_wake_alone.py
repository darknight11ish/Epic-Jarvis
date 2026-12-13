"""test_live_wake_alone.py - a plain "Hey Atlas" starts Atlas Live (the owner's
choice of 2026-12-13), and the way back, in Settings and by chat.

    python3 backend/test_live_wake_alone.py

What it proves, with test_live.py's stand-ins (a loud tone is the owner, a
quiet one a stranger, and a speech-to-text that says what the test tells it):

  1. A plain "Hey Atlas", long enough for a full owner check, starts Live on
     the device that heard it, and that check is the session's one check -
     exactly what "Hey Atlas, let's talk" does.
  2. Switched off (`[live] wake_alone_starts = "off"`), it opens the old
     one-sentence window instead, and "let's talk" still starts Live.
  3. A SHORT plain "Hey Atlas" (let through as the wake path only) never
     starts Live: the bar for starting Live is not lowered.
  4. A stranger's "Hey Atlas" starts nothing.
  5. A start Live refuses (the hands-free Live setting says "button start
     only") falls back to the window, so a quick question still works.
  6. The switch: one row in jarvis_limits (both apps' Limits card, no card
     either way), its reader, and the chat sentences that reach it.
No network, no model, no microphone.
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_live as TL  # noqa: E402  (its Speech stand-in, World and Temp folder)

L, S, V, T = TL.L, TL.S, TL.V, TL.T
check = TL.check


class Woke:
    """The wake word switched on (as the owner does it, through the gate) and
    a spotter that heard "Hey Atlas" - test_live's own way of saying a clip
    came from the wake listener. Switched off and the window closed after."""

    def __init__(self, t):
        self.sp = TL.Speech(t)

    def __enter__(self):
        S.set_wake_enabled(True, gate=lambda *a: T.Verdict(True, outcome="approved"),
                           tier_of=T.ask, spawn=T.run_sync)
        return self

    def __exit__(self, *exc):
        S.set_wake_enabled(False)
        S._close_awake()

    def hear(self, words="Hey Jarvis.", seconds=2.5, who="owner", mic="phone"):
        import jarvis_wakeword as W
        S._close_awake()
        with mock.patch.object(W, "spot", return_value=W.Spot(True, heard=True, score=0.9)):
            return self.sp.hear(who=who, seconds=seconds, words=words,
                                source="wake_word", mic=mic)


def t_a_plain_wake_starts_live():
    with T.Temp() as t, Woke(t) as wk:
        h = wk.hear()
        st = wk.sp.w.engine.trust_state()
        check("a plain 'Hey Atlas' long enough for a full check starts Live",
              h["ok"] and h["live"] == "started" and h["wake_heard"] and not h["awake"], h)
        check("...on the device that heard it, started by voice, with the start line to say",
              wk.sp.w.engine.status()["device"] == "phone"
              and wk.sp.w.engine.status()["started_by"] == "voice" and h["live_say"], h)
        check("...after the owner check, and that check is the session's one check",
              "owner_check" in wk.sp.calls and st["active"] and st["checks"] == 1,
              (wk.sp.calls, st))


def t_switched_off_it_listens_for_one_sentence():
    with T.Temp() as t, Woke(t) as wk, \
            mock.patch.object(L, "wake_alone_starts", lambda: False):
        h = wk.hear()
        check("switched off: a plain 'Hey Atlas' opens the one-sentence window",
              h["ok"] and h["awake"] and h["live"] != "started"
              and not wk.sp.w.engine.status().get("on"), h)
        h = wk.hear("Hey Jarvis, let's talk")
        check("...and 'Hey Atlas, let's talk' still starts Live", h["live"] == "started", h)


def t_a_short_plain_wake_never_starts_live():
    with T.Temp() as t, Woke(t) as wk:
        h = wk.hear(seconds=1.2)
        check("a SHORT plain 'Hey Atlas' only opens the window: the bar for "
              "starting Live is the full check 'let's talk' needs",
              h["ok"] and h["awake"] and h["live"] != "started"
              and not wk.sp.w.engine.status().get("on"), h)


def t_a_stranger_starts_nothing():
    with T.Temp() as t, Woke(t) as wk:
        h = wk.hear(who="stranger")
        check("a stranger's plain 'Hey Atlas' starts nothing",
              not h["ok"] and h["live"] != "started"
              and not wk.sp.w.engine.status().get("on"), h)


def t_a_refused_start_falls_back_to_the_window():
    with T.Temp() as t, Woke(t) as wk:
        refused = {"ok": False, "error": "Atlas Live starts with the button only"}
        with mock.patch.object(wk.sp.w.engine, "start", lambda *a, **k: refused):
            h = wk.hear()
        check("Live refuses the start: the plain wake still listens for one "
              "sentence, so a quick question works",
              h["ok"] and h["awake"] and h["live"] != "started", h)


def t_the_switch_is_one_limits_row_and_a_chat_sentence():
    import jarvis_limits as LIM
    import jarvis_settings_registry as R
    import jarvis_feature_guide as FG
    row = LIM.find("live_wake_alone_starts")
    check("one Limits row, on both apps, in [live], on by default, no card",
          row is not None and row.app == "both" and row.section == "live"
          and row.name == "wake_alone_starts" and row.kind == "bool"
          and row.default is True and row.loosening == "none", row)
    for value, want in ((True, True), ("on", True), ("off", False), (False, False),
                        ("no", False), (None, True)):
        with mock.patch.object(L, "_live_cfg",
                               lambda key, default=None, v=value:
                               default if v is None else v):
            check(f"the reader: [live] wake_alone_starts = {value!r} reads {want}",
                  L.wake_alone_starts() is want, L.wake_alone_starts())
    keys = {b.key for b in R.BOOL_SETTINGS}
    check("a spoken switch the chat reaches", "live_wake_alone_starts" in keys, keys)
    check("...whose state is read through the wake path's own reader",
          "live_wake_alone_starts" in FG.STATE_READERS
          and "live_wake_alone_starts" in FG.CARD_FREE_SWITCHES)
    try:
        import jarvis_quick as Q
    except Exception as exc:               # noqa: BLE001 - said, not hidden
        TL.skip(f"jarvis_quick could not be imported here ({type(exc).__name__})")
        return
    for text, on in (("turn off hey atlas starting live", False),
                     ("turn on plain hey atlas opening live", True),
                     ("switch off starting live with just hey atlas", False)):
        got = Q.match(text)
        check(f"chat: {text!r} reaches the switch",
              got is not None and got.name == "settings_bool"
              and got.f == {"key": "live_wake_alone_starts", "on": on}, got)
    calls = []
    with mock.patch.object(LIM, "change",
                           lambda body, **k: (calls.append(body) or (200, {"ok": True}))):
        out = R.set_live_wake_alone_starts(False)
    check("the chat setter writes through the same function the Settings rows post to",
          calls == [{"key": "live_wake_alone_starts", "value": False}] and out.ok
          and "one sentence" in out.said, (calls, out))


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn) and fn.__module__ == "__main__":
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                TL.FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(TL.PASSED)} passed, {len(TL.SKIPPED)} skipped, {len(TL.FAILED)} failed")
    if TL.FAILED:
        print("failed: " + ", ".join(TL.FAILED))
    sys.exit(1 if TL.FAILED else 0)
