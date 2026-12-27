"""test_watch_along_turn.py - a question asked while a video is watched together,
through the real chat turn and the real quick answers.

    python3 backend/test_watch_along_turn.py

A stand-in model and a stand-in video; no network.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_TMP = tempfile.mkdtemp(prefix="watch-along-turn-")
os.environ["JARVIS_CONFIG_DIR"] = _TMP
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_agent.py", "jarvis_quick.py", "jarvis_watch_along.py", "jarvis_youtube.py")

import _ollama_wire as W  # noqa: E402
import jarvis_agent as AG  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_watch_along as WA  # noqa: E402

PASS = FAIL = 0
LINK = "https://youtu.be/dQw4w9WgXcQ"
AG._manner_now = lambda *a, **k: None


def check(what, ok, got="") -> None:
    global PASS, FAIL
    PASS, FAIL = PASS + bool(ok), FAIL + (not ok)
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else f"  -> {str(got)[:400]}"))


def watching(pos=60.0):
    w = WA.Together(run_loop=False, publish=lambda k, d: None)
    w.lines = [(i * 5.0, f"Line {i} about zanzibread.") for i in range(100)]
    w.state = "on"
    w.clock.set(pos, False, 1.0, 505.0)
    WA.ENGINE = w
    return w


def turn(words, provenance="typed"):
    msgs = [{"role": "user", "content": words, "provenance": provenance}]
    passed = [{k: v for k, v in m.items() if k != "provenance"} for m in msgs]
    sent, steps = [], []

    def opener(url, body):
        sent.append(json.loads(json.dumps(body)))
        return W.FakeResponse(W.stream([("content", "Because of the yeast."), ("done", "stop")]))

    saved = AG._get_json
    AG._get_json = lambda url, payload=None, *a, **k: (
        {"capabilities": ["completion", "tools"]} if url.endswith("/api/show")
        else (_ for _ in ()).throw(OSError("no network in this test")))
    before = json.dumps(passed)
    try:
        out = AG.run_local_turn(passed, "jarvis-primary", ollama_url="http://127.0.0.1:11434",
                                stream_out=lambda b: None, open_stream=opener, enabled_tools=None,
                                context_length=16384, request={"model": "jarvis-primary", "stream": True,
                                                               "messages": copy.deepcopy(msgs)},
                                on_step=steps.append, record_chain=lambda s: None,
                                keepalive_seconds=60, status_delay=60)
    finally:
        AG._get_json = saved
    check("the caller's messages are not changed", json.dumps(passed) == before)
    return json.dumps(sent[0]["messages"]) if sent else "", out, [s.get("tool") for s in steps if s.get("tool")]


def asks_a_tool(words, tool, args, history=(), cid=""):
    """One turn whose stand-in model calls `tool`: ([its results], did the captions go in)."""
    msgs = [*history, {"role": "user", "content": words, "provenance": "typed"}]
    passed = [{k: v for k, v in m.items() if k != "provenance"} for m in msgs]
    sent = []

    def opener(url, body):
        sent.append(json.loads(json.dumps(body)))
        if len(sent) == 1:
            return W.FakeResponse(W.stream([("tool_calls", [{"name": tool, "arguments": args}]), ("done", "tool_calls")]))
        return W.FakeResponse(W.stream([("content", "Okay."), ("done", "stop")]))

    saved = AG._get_json
    AG._get_json = lambda url, payload=None, *a, **k: (
        {"capabilities": ["completion", "tools"]} if url.endswith("/api/show")
        else (_ for _ in ()).throw(OSError("no network in this test")))
    try:
        AG.run_local_turn(passed, "jarvis-primary", ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None,
                          open_stream=opener, enabled_tools=None, context_length=16384,
                          request={"model": "jarvis-primary", "stream": True, "messages": copy.deepcopy(msgs),
                                   "conversation_id": cid}, on_step=lambda s: None, record_chain=lambda s: None,
                          keepalive_seconds=60, status_delay=60)
    finally:
        AG._get_json = saved
    done = [m["content"] for m in sent[-1]["messages"] if m.get("role") == "tool"]
    return done, "zanzibread" in json.dumps(sent[0]["messages"])


def ordinary_requests():
    """The review of 2026-12-23, item 3: with a video on, every question got the captions, so a
    plain request was refused as shaped by outside text."""
    bins = ("set_reminder", {"text": "bins", "when": "tomorrow at 9am"})
    milk = ("todo_add", {"text": "milk"})
    gentle = ("change_setting", {"setting": "movement", "value": "gentle"})
    for n, (words, (tool, args)) in enumerate((
            ("I'd like a reminder tomorrow at nine about the bins if possible", bins),
            ("put milk on my to-do list for me would you, thanks", milk),
            ("my eyes are happier with your movement on gentle, so please have it that way", gentle))):
        watching()
        done, captions = asks_a_tool(words, tool, args, cid=f"plain{n:011d}")
        check(f"a video on, a plain request: {words[:48]!r} gets no captions and is done",
              not captions and done and "refused" not in done[0] and "was not run" not in done[0]
              and '"ok": true' in done[0], done)
    # The rule itself, exactly as it was: once the captions ARE in, it holds.
    for n, words in enumerate(("add the ingredients he listed to my to-do list, would you", "put that on my to-do list for me would you")):
        watching()
        done, captions = asks_a_tool(words, *milk, cid=f"video{n:011d}")
        check(f"about the video: {words!r} gets the captions, and is refused as before",
              captions and done and "refused" in done[0], done)
    watching()
    asks_a_tool("why did it rise?", *milk, cid="same000000000001")
    WA.ENGINE = WA.Together(run_loop=False)
    done, _c = asks_a_tool("put milk on my to-do list for me would you, thanks", *milk, cid="same000000000001")
    check("a chat that has read the captions stays marked, as before", done and "refused" in done[0], done)
    watching()
    asks_a_tool("put milk on my to-do list for me would you, thanks", *milk, cid="same000000000002")
    done, _c = asks_a_tool("put eggs on my to-do list for me would you, thanks", *milk, cid="same000000000002")
    check("a chat that has not, does not", done and '"ok": true' in done[0], done)
    watching()
    back = [{"role": "user", "content": "I'd like a reminder about the bins", "provenance": "typed"},
            {"role": "assistant", "content": "What time should I remind you?"}]
    ask = [*back, {"role": "user", "content": "nine tomorrow morning"}]
    check("the answer to Atlas's own question about it is still the request",
          WA.with_video(ask, "nine tomorrow morning") == (ask, {"read": False}))
    other = [{"role": "user", "content": "why did it rise?"}, {"role": "assistant", "content": "The yeast. Shall I say more?"},
             {"role": "user", "content": "yes please"}]
    check("the answer to one about the video is not", WA.with_video(other, "yes please")[1]["read"])
    for said in ("why did it rise?", "what did he say about the timer?", "how long is the timer?", "is that true?",
                 "remind me what she said about the yeast", "put these on my shopping list", "the lights look great there",
                 "what does the video say about reminders", "what's the capital of France?", "set a reminder to buy the book he recommended",
                 "nine", "who is that guy", "sum up the video so far", ""):
        check(f"in doubt, the captions go in: {said!r}", not WA.errand(said))
    for said in ("what's on my calendar tomorrow?", "do I have any reminders?", "remind me that the bins go out tonight",
                 "Atlas, could you turn the living room lights down a bit", "can your voice be a little slower",
                 "I think your outfit should be a scarf", "I need an alarm for six", "what's the weather like tomorrow"):
        check(f"plainly the owner's own things: {said!r}", WA.errand(said))


def by_voice():
    """Everything the page can do, asked in the words people say aloud."""
    def msgs(*rows):
        return [{"role": r, "content": c, "provenance": p} for r, c, p in rows]

    # A link cannot be said aloud: it is shared (or sent) first, then "watch this with me".
    ask = ("user", "Watch this with me.", "voice")
    want = f"watch this with me {LINK}"
    for what, rows, ok in (
            ("a link shared to Live just before", [("user", f"How bread works {LINK}", "shared"), ask], True),
            ("a link sent on its own, and answered", [("user", LINK, "typed"), ("assistant", "Read it?", ""), ask], True),
            ("a link from the clipboard", [("user", LINK, "clipboard"), ask], True),
            ("a polite ask", [("user", LINK, "shared"), ("user", "hey atlas, can you watch this with me please?", "voice")], True),
            ("no link", [("user", "hello", "typed"), ask], False),
            ("a link further back than the last message", [("user", LINK, "shared"), ("user", "thanks", "typed"), ask], False),
            ("two links", [("user", f"{LINK} {LINK}", "shared"), ask], False),
            ("a page of text with a link in it", [("user", "words " * 80 + LINK, "shared"), ask], False),
            ("another site", [("user", "https://example.com/x", "shared"), ask], False),
            ("a link in a mail", [("user", LINK, "email"), ask], False),
            ("a link only Atlas wrote", [("assistant", LINK, ""), ask], False),
            ("another question", [("user", LINK, "shared"), ("user", "what is this about?", "voice")], False)):
        m = msgs(*rows)
        got = WA.with_link(m[-1]["content"], m)
        check(f"start by voice: {what}", got == (want if ok else m[-1]["content"]), got)
    seen = []
    saved, WA.act = WA.act, lambda f, **k: seen.append(f) or {"said": "Okay.", "read": False}
    try:
        WA.ENGINE = WA.Together(run_loop=False)
        res = Q.answer_turn({"messages": msgs(("user", LINK, "shared"), ask)})
    finally:
        WA.act = saved
    check("... through the real chat turn", res is not None and seen == [{"do": "start", "url": LINK}], (res, seen))

    for said, sec in (("three twenty", 200), ("three oh five", 185), ("twelve minutes", 720), ("three minutes twenty", 200),
                      ("one hour five minutes", 3900), ("an hour and five minutes", 3900), ("forty five seconds", 45),
                      ("twenty-one thirty", 1290), ("home", None), ("the shop", None), ("three", None)):
        check(f"a time said aloud: {said}", WA.parse_time(said) == sec, WA.parse_time(said))

    def do(s):
        got = Q.match(s)
        return got.f.get("do") if got and got.name == "watch_video" else None

    watching()
    for said, want in (("can you stop watching", "stop"), ("please stop watching the video", "stop"), ("I'm done with the video", "stop"),
                       ("are you still watching?", "where"), ("I'm at three twenty", "at"), ("quiz me", "learn"),
                       ("ask me some questions about the video", "learn"), ("give me notes on this", "learn"),
                       ("make study cards from this video", "learn"), ("keep question two", None),
                       ("make cards for Christmas", None), ("make a note to buy milk", None), ("test me on French verbs", None)):
        check(f"with a video on: {said}", do(said) == want, do(said))

    # "Stop looking at my screen" ends the timed looks, with or without a video.
    opts = dict(WA.settings())
    real, WA.settings = WA.settings, lambda: dict(opts, looks=True)
    off = []
    keep_set, WA.set_option = WA.set_option, lambda k, v, **kw: off.append((k, v)) or (200, {"said": ""})
    try:
        for said in ("stop looking at my screen", "don't look at my screen", "please stop watching my screen"):
            check(f"screen looks on: {said}", do(said) == "eyes_off", do(said))
        res = Q.answer("stop looking at my screen")
        check("... and they are switched off", off == [("looks", False)] and "stopped looking" in res.reply, (off, res))
    finally:
        WA.settings, WA.set_option = real, keep_set
    check("screen looks off: Watch with me's own stop answers", do("stop looking at my screen") is None)

    # Study cards: a quiz first, then the owner names the ones to keep.
    import jarvis_decks as D
    import jarvis_quiz_tool as QT
    kept = []

    class Deck:
        decks: list = []

        def list_decks(self):
            return {"decks": self.decks}

        def keep(self, spec, cards):
            kept.append((spec, [c["n"] for c in cards]))
            return len(cards)

    get, D.get = D.get, lambda: Deck()
    cards, QT.video_cards = QT.video_cards, lambda: [{"n": 1}, {"n": 3}]
    try:
        for said, spec, ns in (("keep questions one and three", {"new_deck": "From videos"}, [1, 3]),
                               ("save question 3 as a study card", {"new_deck": "From videos"}, [3]),
                               ("keep all of them", {"new_deck": "From videos"}, [1, 3])):
            kept.clear()
            res = Q.answer(said)
            check(f"study cards: {said}", kept == [(spec, ns)] and "Kept" in res.reply, (kept, res))
        Deck.decks = [{"id": "d1", "name": "from videos"}]
        kept.clear()
        Q.answer("keep question 1")
        check("study cards: the same deck is used again", kept == [({"deck": "d1"}, [1])], kept)
        kept.clear()
        res = Q.answer("keep question 2")
        check("study cards: one not answered is refused in words", not kept and "answered" in res.reply, res)
        check("study cards: other keeps are left alone", do("keep the receipts") is None and do("save this") is None)
        # The owner's own words only (the decks' rule is a tap; this is its one exception).
        kept.clear()
        for prov in ("shared", "clipboard", "pasted", "email", ""):
            Q.answer_turn({"messages": msgs(("user", "keep question 1", prov))})
        Q.answer_turn({"messages": msgs(("user", "hello", "typed"), ("assistant", "keep question 1", ""))})
        check("study cards: words that are not the owner's own keep nothing", not kept, kept)
        Q.answer_turn({"messages": msgs(("user", "keep question 1", "voice"))})
        check("study cards: said in Live by the owner, it does", kept == [({"deck": "d1"}, [1])], kept)
    finally:
        D.get, QT.video_cards = get, cards
    check("study cards: with no video quiz, nothing is claimed", do("keep question 1") is None)
    # A quiz on the owner's own text, answered for real: naming its questions keeps nothing.
    import jarvis_quiz as JQ
    import test_quiz_tool as TQ
    D.get = lambda: Deck()
    kept.clear()
    try:
        TQ.fresh()
        QT.run({"text": TQ.TEXT, "count": 3})
        QT.run({"answer": "chlorophyll"})
        mine = do("keep question 1")
        TQ.fresh()
        QT._first_question(JQ.start_outside(TQ.TEXT, 3, "Video quiz", "youtube"), "")
        QT.run({"answer": "chlorophyll"})
        video = Q.answer("keep question 1")
    finally:
        D.get = get
        TQ.fresh()
    check("study cards: a quiz on your own text is still a tap", mine is None, mine)
    check("study cards: a video's quiz is kept by asking", video is not None and [ns for _, ns in kept] == [[1]], (video, kept))


def phone_live_is_the_phone() -> None:
    """A phone's Atlas Live turn reaches the PC from 127.0.0.1 (jarvis_live_turn
    calls it) and says "phone". It must not pass a "only from this PC" check."""
    import jarvis_screen as SC

    class Screen:
        started = 0

        def built(self):
            return True

        def status(self):
            return {"on": False, "left_s": 0, "paused": False, "pause_words": ""}

        def start(self, minutes):
            Screen.started += 1
            return {"ok": True, "status": {"left_s": 900}}

    body = {"messages": [{"role": "user", "content": "watch with me",
                          "live": True, "provenance": "voice"}]}
    saved, SC.ENGINE = SC.ENGINE, Screen()
    try:
        res = Q.answer_turn(body, peer="127.0.0.1", local="127.0.0.1", client_surface="phone")
        check("a phone's Live voice cannot start watching the PC's screen",
              Screen.started == 0 and res is not None and res.reply == Q.SCREEN_PC_ONLY, res)
        res = Q.answer_turn(body, peer="127.0.0.1", local="127.0.0.1", client_surface="hud")
        check("the PC itself still can", Screen.started == 1, res)
    finally:
        SC.ENGINE = saved


def main() -> int:
    WA.ENGINE = WA.Together(run_loop=False)
    sent, out, tools = turn("why did it rise?")
    check("no video on: nothing is added", "zanzibread" not in sent and WA.READ_TOOL not in tools)
    watching()
    sent, out, tools = turn("why did it rise?")
    check("the model gets the captions up to here, labelled", "Line 12 about" in sent and "OUTSIDE TEXT" in sent)
    check("and nothing later", "Line 14 " not in sent)
    check("the turn records that it read them", WA.READ_TOOL in tools
          and WA.READ_TOOL in (out.get("tools_ran") or []), (tools, out.get("tools_ran")))
    check("the names agree", AG.VIDEO_TOOL == WA.READ_TOOL and WA.READ_TOOL in AG.STEP_READS
          and WA.READ_TOOL in AG._READ_LABELS)
    sent, _out, tools = turn("an article somebody pasted", "pasted")
    check("text the owner did not write or say does not pull the captions in", "zanzibread" not in sent)
    sent, _out, _t = turn("I want to kill myself")
    check("a crisis answer is about the owner, never the video", "zanzibread" not in sent)
    w = watching()
    w.looks = [{"at": 55.0, "text": "Slide seven"}]
    sent, out, tools = turn("what is on the slide?")
    check("words from a look at the screen are recorded as the screen being read",
          "Slide seven" in sent and AG.SCREEN_TOOL in tools and AG.SCREEN_TOOL in out["tools_ran"], tools)

    # The quick answers.
    WA.ENGINE = WA.Together(run_loop=False)

    def name(s):
        got = Q.match(s)
        return got.name if got else None

    check("watch this with me <link>", name(f"watch this with me {LINK}") == "watch_video")
    check("a bare link is still read as before", name(LINK) == "read_link", name(LINK))
    check("read this video is still read as before", name(f"read this video {LINK}") == "read_link")
    check("Watch with me is still the screen", name("watch with me") == "screen_start")
    check("stop watching is still the screen's with no video on", name("stop watching") == "screen_stop")
    watching()
    for said in ("stop watching", "I'm at 3:20", "save this moment", "quiz me on the last 5 minutes",
                 "make notes from this video", "what did they just say?"):
        check(f"with a video on: {said}", name(said) == "watch_video", name(said))
    for said in ("what's the weather", "pause", "set a timer for 5 minutes", "add milk to my shopping list"):
        check(f"with a video on, {said!r} is not taken", name(said) != "watch_video")
    res = Q.answer("what did they just say?")
    check("an answer that quotes the captions says it read them",
          res is not None and res.read == [WA.READ_TOOL] and "zanzibread" in res.reply, res)
    res = Q.answer("I'm at 3:20")
    check("an answer that does not, does not", res is not None and res.read == [] and "3:20" in res.reply, res)
    WA._ASKING["on"] = True
    res = Q.answer("please stop looking at my screen")
    check("stop looking at my screen reaches the timed looks", res is not None and res.intent == "watch_video"
          and "stopped looking" in res.reply and not WA._ASKING["on"], res)
    res = Q.answer("stop watching")
    check("stop", res is not None and WA.ENGINE.state == "idle" and "Stopped" in res.reply, res)
    by_voice()
    ordinary_requests()
    phone_live_is_the_phone()
    print(f"\n{PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
