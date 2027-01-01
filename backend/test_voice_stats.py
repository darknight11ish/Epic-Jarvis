"""The voice and Live stats page (2026-12-31): the timing history in
speed.jsonl, what may go into it, the totals a screen reads, and the delete.

    python3 test_voice_stats.py

No pytest, no network, no microphone, no model files: everything runs in a
temporary settings folder. What it proves:

  1. A spoken turn is written to disk only when the chat turn that answers it
     allowed it (chat_started(keep=True)), once, with numbers and closed words
     only; a private or Incognito turn writes nothing, and neither does the
     phone's report about it.
  2. The speed row of a private or Incognito answer is not written.
  3. Speech that became no question is counted by reason; a clip that was not
     for Atlas, or a stop, is not.
  4. stats() gives totals only: no rows, no ids; the faster/slower sentence
     needs ten spoken turns in each week.
  5. clear() removes the whole history.
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))
require_shipped("jarvis_speed.py", "jarvis_voice_flow.py", "jarvis_speech.py",
                "jarvis_brain_reads.py")
TMP = tempfile.mkdtemp(prefix="jarvis-voice-stats-")
os.environ["OPENJARVIS_CONFIG_DIR"] = TMP

import jarvis_speed as SP  # noqa: E402
import jarvis_speech as S  # noqa: E402
import jarvis_voice_flow as F  # noqa: E402
import jarvis_brain_reads as B  # noqa: E402

SP._config_dir = lambda: Path(TMP)        # never the real settings folder
SP.set_recording(True)                    # opt-in; section 6 tests it off

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def rows():
    try:
        return [json.loads(x) for x in SP.default_path().read_text("utf-8").splitlines()]
    except FileNotFoundError:
        return []


def fresh():
    F._reset_for_tests()
    SP.clear()


def spoken(source="live", mic="phone"):
    F.note_heard(time.monotonic(), {"stt": 300, "owner_check": 40}, source=source,
                 mic=mic, waited_ms=500)


# 1. what may be written ------------------------------------------------------
fresh()
spoken()
mark = F.chat_started(keep=True)
mark.first_token()
check("nothing written before the sound", rows() == [])
F.say_started().audio_ready(120)
got = rows()
check("one voice row once the sound is ready",
      len(got) == 1 and got[0]["kind"] == "voice" and got[0]["live"] is True, got)
check("it has the totals", got and got[0].get("total_ms", 0) >= 500)
check("numbers and closed words only",
      got and all(isinstance(v, (int, float, bool)) or v in ("voice", "live", "phone")
                  for v in got[0].values()), got)
mark.audio_ready(5)
check("written once", len(rows()) == 1)

code, out = F.phone_timing({"total_ms": 2100, "hearing_ms": 600, "thinking_ms": 900,
                            "speaking_ms": 100, "waited_ms": 500, "text": "secret words"})
got = rows()
check("the phone's own numbers are kept",
      code == 200 and out["kept"] and got[-1]["kind"] == "phone" and got[-1]["total_ms"] == 2100)
check("and no words with them", "secret" not in SP.default_path().read_text("utf-8"))
check("only once per turn", F.phone_timing({"total_ms": 1})[1]["kept"] is False)

fresh()
spoken()
F.chat_started()                     # the default: a private or Incognito turn
F.say_started().audio_ready(120)
check("a private turn writes nothing", rows() == [])
check("and the phone's report about it is dropped",
      F.phone_timing({"total_ms": 900})[1]["kept"] is False and rows() == [])

fresh()
spoken()
F.chat_started(keep=True)
old = time.monotonic() - F.SAY_WINDOW - 1
F._KEEP.update({k: (old, row) for k, (t, row) in F._KEEP.items()})
F.flush_kept()
check("a turn with no sound is written later", len(rows()) == 1)

fresh()
spoken()
F.chat_started(keep=True)
F.say_started().audio_ready(120)
spoken()                             # the next clip; this turn is private
F.chat_started()
check("a later turn's report never fills an earlier one",
      F.phone_timing({"total_ms": 900})[1]["kept"] is False)

# 2. the speed row ------------------------------------------------------------
fresh()


def answer(private=False, spoken_turn=None, tools=False):
    m = SP.start("m:1", tools=tools)
    m.feed(b'data: {"choices":[{"delta":{"content":"two words"}}]}\n')
    if private:
        SP.do_not_record()
    elif spoken_turn is not None:
        SP.note_voice(spoken_turn, live=spoken_turn)
    m.finish(gpu=lambda _m: None, background=False)


answer(private=True)
check("a private or Incognito answer leaves no speed row", rows() == [])
answer(spoken_turn=True)
answer(spoken_turn=False)
got = rows()
check("spoken and typed are told apart",
      [r.get("spoken") for r in got] == [True, False] and got[0].get("live") is True, got)

# 3. speech that became no question ------------------------------------------
H = S.Heard
for name, heard, source, want in (
        ("a stranger", H(False, score=0.2, reason="not you"), "live", "not_owner"),
        ("too short", H(False, too_short=True, reason="say more"), "push_to_talk", "too_short"),
        ("no speech", H(False, reason="no speech in that recording"), "live", "no_speech"),
        ("a deaf mic", H(False, silent=True, reason="x"), "live", "mic_silent"),
        ("not for Atlas", H(False, reason='no "hey Atlas" in that recording'), "wake_word", ""),
        ("a stop", H(False, stop=True, reason="stop"), "live", ""),
        ("a barge-in clip", H(False, reason="no speech in that recording"), "barge_in", ""),
        ("a transcription failure", H(True, reason="transcription failed (X)"), "live", "failed"),
        ("empty words", H(True), "push_to_talk", "no_words"),
        ("a real question", H(True, text="hello"), "push_to_talk", "")):
    got = S._missed_reason(heard, source)
    check(f"missed speech: {name}", got == want, f"{got!r} != {want!r}")
fresh()
F.note_missed("not_owner", "live", "phone")
check("a miss is a reason and a time, nothing else",
      set(rows()[0]) == {"kind", "reason", "source", "mic", "at", "v"}, rows())
check("hear() is still counted through its wrapper",
      "waited_ms" in __import__("inspect").signature(S.hear).parameters)

# 4. totals -------------------------------------------------------------------
fresh()
now = time.time()
log = SP.SpeedLog()
for week, ms in ((1, 3000), (0, 1000)):
    for i in range(12):
        at = int(now - week * 7 * 86400 - i * 60)
        log.append({"kind": "voice", "at": at, "first_audio_ms": ms, "live": True})
        log.append({"kind": "answer", "at": at, "model": "m:1", "total_ms": 2000,
                    "first_word_ms": 500, "spoken": True, "conversation": "abc123"})
s = SP.stats(now=now)
check("this week against the week before",
      s["this"]["answers"] == 12 and s["before"]["answers"] == 12
      and s["this"]["first_sound_ms"] == 1000 and "faster" in s["sentence"], s["sentence"])
check("seven days, today marked", len(s["by_day"]) == 7 and s["by_day"][-1]["today"])
text = json.dumps(s)
check("no rows and no chat ids leave", "abc123" not in text and '"at"' not in text)
check("records start date", bool(s["records_start"]))
SP.clear()
log.append({"kind": "voice", "first_audio_ms": 900})
check("no verdict from too few", "Not enough" in SP.stats()["sentence"])

# 5. delete, and the routes ---------------------------------------------------
code, out = B.handle_get(B.VOICE_STATS_PATH)
check("GET answers totals", code == 200 and out["available"], out)
code, out = B.handle_post(B.VOICE_STATS_DELETE_PATH, {})
check("POST delete removes the file",
      code == 200 and out["ok"] and not SP.default_path().exists(), out)
check("deleting nothing is fine", SP.clear()[0] == 200)
check("the paths the server listens on",
      B.VOICE_STATS_PATH in B.PATHS and B.VOICE_STATS_DELETE_PATH in B.POST_PATHS
      and B.VOICE_STATS_PHONE_PATH in B.POST_PATHS)

# 6. opt-in: off writes nothing, on takes one card ------------------------------
SP.consent_path().unlink()
fresh()
log = SP.SpeedLog()
check("off by default", SP.recording_on() is False)
check("off writes nothing, not even the file",
      log.append({"kind": "voice", "first_audio_ms": 900}) is False
      and not SP.default_path().exists())
spoken()
F.chat_started(keep=True)
F.say_started().audio_ready(120)
F.note_missed("too_short", "talk", "phone")
check("off: a spoken turn and missed speech leave no file", not SP.default_path().exists())
check("the page says it is off and what would be kept",
      SP.stats()["recording"]["on"] is False and "unless you turn this on" in SP.EXPLAIN)

cards = []


def card(outcome):
    def gate(action, detail, prompt):
        cards.append((action, prompt))
        return {"tier": "ask", "allowed": outcome == "approved", "outcome": outcome}
    return gate


now_run = dict(tier_of=lambda a: "ask", spawn=lambda fn: fn(), lockdown=lambda: False)
SP.request_recording(True, gate=card("denied"), **now_run)
check("a denied card leaves it off", SP.recording_on() is False and len(cards) == 1)
code, out = SP.request_recording(True, gate=card("approved"), **now_run)
check("an approved card turns it on", SP.recording_on() is True and cards[-1][0] == SP.ACTION_ON)
check("the card carries the plain words", SP.EXPLAIN in cards[-1][1])
log.append({"kind": "voice", "first_audio_ms": 900})
code, out = SP.request_recording(False)
check("off at once, no card, history kept",
      code == 200 and out["on"] is False and len(cards) == 2 and len(rows()) == 1)
waiting = []
SP.request_recording(True, gate=card("approved"), tier_of=lambda a: "ask",
                     spawn=waiting.append, lockdown=lambda: False)
SP.request_recording(False)
waiting[0]()
check("approving a withdrawn card does nothing", SP.recording_on() is False)
check("not a yes-or-no is refused", SP.request_recording("yes")[0] == 400)
check("refused unless the tier is ask",
      SP.request_recording(True, tier_of=lambda a: "auto", lockdown=lambda: False)[0] == 503)
check("Lockdown refuses", SP.request_recording(True, lockdown=lambda: True)[0] == 409)
SP.consent_path().write_text("not json", encoding="utf-8")
check("a damaged file reads as off", SP.recording_on() is False)
code, out = B.handle_post(B.VOICE_STATS_RECORDING_PATH, {"enabled": False})
check("the route answers", code == 200 and out["on"] is False
      and B.VOICE_STATS_RECORDING_PATH in B.POST_PATHS, out)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
