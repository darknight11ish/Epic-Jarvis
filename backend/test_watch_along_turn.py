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
    print(f"\n{PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
