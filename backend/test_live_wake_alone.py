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


def t_own_start_words_are_checked():
    good = L.check_start_words("Atlas, let's chat ;we need to talk; Hey Atlas, let's talk")
    check("kept as written, built-in ones dropped, '; ' between",
          good == "Atlas, let's chat; we need to talk", good)
    for bad, says in (("chat", "too short"), ("bye bye", "ends Atlas Live"),
                      ("give me more time", "more time"),
                      ("a b c d e f g h i", "too long"),
                      ('he said "hi" now', "character"), ("this # that", "character")):
        try:
            L.check_start_words(bad)
            check(f"{bad!r} is refused", False)
        except L.StartWordsError as exc:
            check(f"{bad!r} is refused in plain words ({says})", says in str(exc), str(exc))
    eleven = "; ".join(f"phrase number {w}" for w in
                       "one two three four five six seven eight nine ten eleven".split())
    try:
        L.check_start_words(eleven)
        check("eleven phrases are refused", False)
    except L.StartWordsError as exc:
        check("eleven phrases are refused", "more than 10" in str(exc), str(exc))
    with mock.patch.object(L, "_live_cfg",
                           lambda key, default=None: "Atlas, let's chat; we need to talk"
                           if key == "start_words" else default):
        check("an own phrase is a start phrase, however it is punctuated",
              L.phrase("Hey Atlas, let's chat.") == ("start", None)
              and L.phrase("We need to talk!") == ("start", None), L.own_start_phrases())
        check("...as the WHOLE sentence only", L.phrase("let's chat about cats") is None)
    with mock.patch.object(L, "_live_cfg",
                           lambda key, default=None: "chat" if key == "start_words" else default):
        check("a hand-edited line the check refuses counts as no phrases",
              L.own_start_phrases() == frozenset() and L.phrase("chat") is None)
    check("with none set, only the built-in phrases start Live",
          L.phrase("let's chat") is None and L.phrase("let's talk") == ("start", None))


def t_own_start_words_start_live_on_the_same_check():
    with T.Temp() as t, Woke(t) as wk, \
            mock.patch.object(L, "_live_cfg",
                              lambda key, default=None: "we need to talk"
                              if key == "start_words" else default):
        h = wk.hear(who="stranger", words="Hey Jarvis, we need to talk")
        check("a stranger saying the owner's phrase starts nothing",
              h["live"] != "started" and not wk.sp.w.engine.status().get("on"), h)
        h = wk.hear("Hey Jarvis, we need to talk")
        check("'Hey Atlas, <own phrase>' starts Live after the owner check",
              h["live"] == "started" and "owner_check" in wk.sp.calls, h)


def t_the_words_row_and_its_chat_sentences():
    import jarvis_limits as LIM
    import jarvis_settings_registry as R
    row = LIM.find("live_start_words")
    check("one Limits row of kind words, on both apps, in [live], no card",
          row is not None and row.kind == LIM.KIND_WORDS and row.app == "both"
          and row.section == "live" and row.name == "start_words" and row.default == ""
          and row.loosening == "none" and not row.always_asks, row)
    check("the file holds it as one quoted line",
          LIM._literal(row, "let's chat; we need to talk") == '"let\'s chat; we need to talk"')
    check("neither way asks a card", not LIM._must_ask(row, "", "let's chat"))
    try:
        LIM._coerced(row, "chat")
        check("the row refuses what jarvis_live refuses", False)
    except LIM.SettingsFileError as exc:
        check("the row refuses what jarvis_live refuses, in its words", "too short" in str(exc))
    check("no words yet reads as such", row.words("") == "none yet")
    try:
        import jarvis_quick as Q
    except Exception as exc:               # noqa: BLE001
        TL.skip(f"jarvis_quick could not be imported here ({type(exc).__name__})")
        return
    for text, op, words in (
            ("add \"let's chat\" to my live start words", "add", "let's chat"),
            ("add let's chat as a live start phrase", "add", "let's chat"),
            ("make \"we need to talk\" start live", "add", "we need to talk"),
            ("remove we need to talk from my live start words", "remove", "we need to talk"),
            ("stop \"let's chat\" starting live", "remove", "let's chat"),
            ("what are my live start words", "list", ""),
            ("which words start live", "list", ""),
            ("clear my live start words", "clear", "")):
        got = Q.match(text)
        check(f"chat: {text!r}",
              got is not None and got.name == "live_start_words"
              and got.f == {"op": op, "words": words}, got)
    for text in ("let me start live", "make the phone start live", "let's talk",
                 "stop hey atlas starting live"):
        got = Q.match(text)
        check(f"chat: {text!r} is NOT a start-words sentence",
              got is None or got.name != "live_start_words", got)
    stored = {"v": "let's chat"}
    posts = []

    def change(body, **k):
        posts.append(body)
        stored["v"] = body["value"]
        return 200, {"ok": True}
    with mock.patch.object(LIM, "change", change), \
            mock.patch.object(LIM, "value_of", lambda limit: stored["v"]):
        out = R.set_live_start_words("add", "we need to talk")
        check("add: written through the row's own change, after the ones there",
              posts[-1] == {"key": "live_start_words", "value": "let's chat; we need to talk"}
              and out.ok and "Hey Atlas, we need to talk" in out.said, (posts, out))
        n = len(posts)
        out = R.set_live_start_words("add", "Let's chat!")
        check("adding one already there changes nothing", len(posts) == n and out.ok, out)
        out = R.set_live_start_words("add", "let's talk")
        check("adding a built-in one changes nothing", len(posts) == n and "already" in out.said)
        out = R.set_live_start_words("remove", "LET'S CHAT")
        check("remove matches however it is written",
              posts[-1]["value"] == "we need to talk" and out.ok, (posts, out))
        out = R.set_live_start_words("remove", "nothing like it")
        check("removing one that isn't there says so, nothing written",
              not out.ok and len(posts) == n + 1, out)
        out = R.set_live_start_words("list")
        check("list names them", "we need to talk" in out.said, out)
        out = R.set_live_start_words("clear")
        check("clear empties the line", posts[-1]["value"] == "" and out.ok, out)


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
