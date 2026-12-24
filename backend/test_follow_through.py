#!/usr/bin/env python3
"""test_follow_through.py - "Follow-through" (the owner's "All of the above",
2026-12-12): "you mention 'interview Thursday', and on Friday it asks how it
went".

    python3 -B backend/test_follow_through.py   (with JARVIS_BACKEND cleared)

WHAT THE OWNER ASKED FOR. Gentle, an easy off switch, and never a sensitive
topic raised unprompted - with the switch in Settings on both apps, by chat,
and by voice in Atlas Live.

WHAT THIS PROVES, without the owner's PC:

  1. What is noted: one plain upcoming event in the owner's own words with a
     day ("my interview is Thursday"); never a question, a verb ("I'll test it
     tomorrow"), someone else's event, or anything about health, money, legal
     or private matters.
  2. When it is asked: only after the day, ONCE, and an item a week past its
     day is dropped unasked. The switch: on by default, listed in `touches`;
     off, nothing is noted or asked, and what was waiting is forgotten.
  3. The turn: the event is noted from a real turn; the "how did it go?" line
     is the last line of a later answer, once; never in a private or temporary
     chat, never on a crisis turn, never on the turn that already said what it
     learned from a correction. Nothing of it reaches the model.
  4. The doors: "turn off asking how things went" typed and in Live.

WHAT IT DOES NOT PROVE: how the line feels in a real week. That is a field
test on the owner's PC.
"""
import atexit
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

_CFG = tempfile.TemporaryDirectory(prefix="follow-thru-cfg-")
_LOG = tempfile.TemporaryDirectory(prefix="follow-thru-log-")
_HOME = tempfile.TemporaryDirectory(prefix="follow-thru-home-")
_SAVED = {k: os.environ.get(k) for k in
          ("OPENJARVIS_CONFIG_DIR", "JARVIS_LOG_DIR", "OPENJARVIS_HOME", "JARVIS_HOME")}
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name
os.environ["JARVIS_LOG_DIR"] = _LOG.name
os.environ["OPENJARVIS_HOME"] = _HOME.name
os.environ["JARVIS_HOME"] = _HOME.name


def _restore_env():
    for key, was in _SAVED.items():
        if was is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = was
    for folder in (_CFG, _LOG, _HOME):
        folder.cleanup()


atexit.register(_restore_env)

from _where import require_shipped  # noqa: E402
require_shipped("jarvis_manner.py")
require_shipped("jarvis_agent.py")
require_shipped("jarvis_quick.py")
import jarvis_manner as M  # noqa: E402
import jarvis_agent as AG  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as SR  # noqa: E402

# A switch changed by chat shows a card first
# (decisions.d/2026-12-15-setting-change-cards.md); here the card says yes.
SR.CHAT_CARD_GATE = lambda action, detail, prompt: None

M._config_dir = lambda: Path(_CFG.name)

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + ("" if cond or detail == "" else f"  {detail!r}"))



import datetime as _dt  # noqa: E402

SAT = _dt.date(2026, 12, 12)  # a Saturday


def t_what_is_noted():
    yes = {
        "I have an interview Thursday": ("interview", "2026-12-17"),
        "my interview is on Thursday": ("interview", "2026-12-17"),
        "I've got a job interview tomorrow": ("interview", "2026-12-13"),
        "we have the game tonight": ("game", "2026-12-12"),
        "Thursday's presentation is mine and I'm nervous": ("presentation", "2026-12-17"),
        "my exam is next saturday": ("exam", "2026-12-19"),
        "our trip is on friday": ("trip", "2026-12-18"),
    }
    for text, (what, due) in yes.items():
        got = M.follow_up_of(text, SAT)
        check(f"noted: {text!r}", got == {"what": what, "due": due}, got)
    no = ["I'll test it tomorrow", "is my interview thursday?",
          "the interview is thursday",  # whose? not the owner's own words
          "my doctor appointment is thursday", "I have a test tomorrow for my blood results",
          "my court hearing is on friday", "I have a date friday",
          "my mortgage meeting is monday", "plan my week", "",
          "my interview " + "really " * 100 + "is thursday"]
    for text in no:
        check(f"not noted: {text[:60]!r}", M.follow_up_of(text, SAT) is None,
              M.follow_up_of(text, SAT))


def seed(*items):
    M._write_follow([{"what": w, "due": d} for w, d in items])


def t_when_it_is_asked():
    M.handle_set({"follow_through": True})
    check("on by default (an empty settings file)", M.TOUCHES["follow_through"]["default"] is True)
    rows = [t for t in M.view().get("touches", []) if t.get("id") == "follow_through"]
    check("GET /api/manner lists it", len(rows) == 1
          and rows[0]["title"] == "Ask how things went", rows)
    seed(("interview", "2026-12-17"))
    check("not before the day", M.due_follow_up(_dt.date(2026, 12, 16)) is None)
    check("not on the day itself", M.due_follow_up(_dt.date(2026, 12, 17)) is None)
    line = M.due_follow_up(_dt.date(2026, 12, 18))
    check("the day after: one gentle line", line == "By the way, how did your interview go?", line)
    check("...asked ONCE", M.due_follow_up(_dt.date(2026, 12, 19)) is None)
    seed(("exam", "2026-12-01"), ("trip", "2026-12-16"))
    line = M.due_follow_up(_dt.date(2026, 12, 18))
    check("a week past its day is dropped unasked; the next one is asked",
          line == "By the way, how did your trip go?", line)
    check("...and the list is empty after", M._read_follow() == [], M._read_follow())
    seed(("game", "2026-12-14"), ("exam", "2026-12-15"))
    first = M.due_follow_up(_dt.date(2026, 12, 18))
    check("two due: one line per answer, the oldest first",
          first == "By the way, how did your game go?" and len(M._read_follow()) == 1, first)
    M.note_follow_up("my interview is thursday", SAT)
    M.note_follow_up("my interview is friday", SAT)
    check("the same event said again replaces the old day, not a second ask",
          [i for i in M._read_follow() if i["what"] == "interview"]
          == [{"what": "interview", "due": "2026-12-18"}], M._read_follow())
    M.handle_set({"follow_through": False})
    check("off: what was waiting is forgotten", M._read_follow() == []
          and not M.follow_path().exists())
    check("off: nothing is noted", M.note_follow_up("my interview is thursday", SAT) is None
          and M._read_follow() == [])
    seed(("interview", "2026-12-10"))
    check("off: nothing is asked", M.due_follow_up(SAT) is None)
    M.handle_set({"follow_through": True})
    M.forget_follow_ups()


def convo(*texts):
    msgs = []
    for i, t in enumerate(texts):
        msgs.append({"role": "user", "content": t, "provenance": "typed"})
        if i < len(texts) - 1:
            msgs.append({"role": "assistant", "content": "Sounds good."})
    return msgs


def _turn(messages, request_extra=None, *, private=False):
    import _ollama_wire as W
    out, bodies = [], []

    def opener(url, body):
        bodies.append(body)
        return W.FakeResponse(W.stream([("content", "Here you go."), ("done", "stop")]))

    request = {"conversation_id": "follow-chat-1", "messages": messages}
    request.update(request_extra or {})
    AG.run_local_turn(list(messages), "jarvis-primary",
                      ollama_url="http://127.0.0.1:11434",
                      stream_out=lambda b: out.append(bytes(b)), open_stream=opener,
                      enabled_tools=set(), context_length=16384,
                      on_step=lambda s: None, record_chain=lambda s: None,
                      keepalive_seconds=60, status_delay=60, lane_choice=None,
                      request=request, private=private)
    return _words(b"".join(out).decode("utf-8", "replace")), bodies


def _words(sse: str) -> str:
    """The answer's own words, joined from the stream's content deltas."""
    words = []
    for line in sse.splitlines():
        if not line.startswith("data: ") or line == "data: [DONE]":
            continue
        try:
            delta = json.loads(line[6:])["choices"][0].get("delta") or {}
        except Exception:
            continue
        if isinstance(delta.get("content"), str):
            words.append(delta["content"])
    return "".join(words)


def yesterday():
    return (_dt.date.today() - _dt.timedelta(days=1)).isoformat()


def t_the_turn():
    M.handle_set({"follow_through": True})
    M.forget_follow_ups()
    _turn(convo("hi", "I have an interview tomorrow"))
    got = M._read_follow()
    check("a real turn notes the event from the owner's own words",
          [i["what"] for i in got] == ["interview"], got)
    M.forget_follow_ups()
    _turn(convo("hi", "I have an interview tomorrow"), {"temporary": True})
    check("a temporary chat notes nothing", M._read_follow() == [])
    _turn(convo("hi", "I have an interview tomorrow"), private=True)
    check("a private chat notes nothing", M._read_follow() == [])
    seed(("interview", yesterday()))
    said, bodies = _turn(convo("hi", "what's for dinner"))
    check("a later answer ends with the line", said.rstrip().endswith(
        "By the way, how did your interview go?"), said[-200:])
    check("...said once", said.count("how did your") == 1)
    check("nothing of it reaches the model", not any(
        "how did your" in json.dumps(b) or "interview" in json.dumps(b) for b in bodies))
    again, _ = _turn(convo("hi", "what's for dinner", "thanks"))
    check("the next answer does not ask again", "how did your" not in again, again[-200:])
    seed(("interview", yesterday()))
    tmp, _ = _turn(convo("hi", "what's for dinner"), {"temporary": True})
    check("a temporary chat never asks", "how did your" not in tmp
          and len(M._read_follow()) == 1)
    prv, _ = _turn(convo("hi", "what's for dinner"), private=True)
    check("a private chat never asks", "how did your" not in prv
          and len(M._read_follow()) == 1)
    M._merge_setting({"dials": {}})
    corr, _ = _turn(convo("plan my week", "too long"))
    check("the turn that said what it learned adds no second line",
          "from now on" in corr and "how did your" not in corr, corr[-300:])
    check("...so the question waits for the next answer", len(M._read_follow()) == 1)
    M._merge_setting({"dials": {}})
    M.forget_follow_ups()


def t_gate():
    ok = AG.follow_through_allowed
    check("a typed turn may note and ask", ok(own_words="hi") is True)
    check("no own words (a scheduled or relayed turn): never", ok(own_words=None) is False)
    check("private: never", ok(own_words="hi", private=True) is False)
    check("temporary: never", ok(own_words="hi", temporary=True) is False)
    check("crisis: never", ok(own_words="hi", crisis=True) is False)


def turn(text, live):
    msg = {"role": "user", "content": text, "provenance": "voice"}
    if live:
        msg["live"] = True
    return Q.answer_turn({"messages": [msg], "model": "m", "stream": False})


def t_chat_and_live():
    # A chat or Live change shows a card both ways (the owner, 2026-12-15;
    # test_chat_change_card.py proves the card). This checks the wiring only, so
    # the card is approved: the stub answers None, "go on".
    import jarvis_settings_registry as SR
    real_gate = SR.CHAT_CARD_GATE
    SR.CHAT_CARD_GATE = lambda action, detail, prompt: None
    M.handle_set({"follow_through": True})
    typed = turn("turn off asking how things went", False)
    check("typed: 'turn off asking how things went' is understood",
          typed is not None and M.touch_enabled("follow_through") is False,
          None if typed is None else typed.reply)
    M.handle_set({"follow_through": True})
    live = turn("turn off asking how things went", True)
    check("Live: the same words turn it off too",
          live is not None and M.touch_enabled("follow_through") is False,
          None if live is None else live.reply)
    check("...and both doors say the same sentence",
          typed is not None and live is not None and typed.reply == live.reply)
    on = turn("turn on follow-through", False)
    check("'turn on follow-through' turns it back on",
          on is not None and M.touch_enabled("follow_through") is True,
          None if on is None else on.reply)
    SR.CHAT_CARD_GATE = real_gate


def main() -> int:
    for fn in (t_what_is_noted, t_when_it_is_asked, t_the_turn, t_gate, t_chat_and_live):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - a crash is a failure, said plainly
            import traceback
            traceback.print_exc()
            check(f"{fn.__name__} ran to the end", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
