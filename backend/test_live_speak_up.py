"""Atlas speaking up on its own during Live (jarvis_live_speak_up.py).

    python3 backend/test_live_speak_up.py

PROVES (the owner's pick of 2026-12-19):
  1. "never" and Gemini's voice are silent; "finished" turns are left to the
     ordinary answer; a short pause is not a pause;
  2. "pauses": the judge is asked only with something new said, its answer is
     said once, then nothing again inside the cooldown, and never more than
     the cap in the window;
  3. the judge's answer: only one short sentence in the JSON shape is said;
     quiet, junk, two sentences, a list, a link or too many words are quiet;
     a judge that raises or is too slow is quiet;
  4. urgent PC things: "urgent" cuts in at once with the PC's own words;
     "pauses" holds them for the next pause; anything not on the urgent list,
     or with no words, is nothing;
  5. the arbiter's "not now" (Quiet, Standby, a locked session) silences it;
  6. the judge reads only the tail of what was said;
  7. status says the choice in plain words and that it is not wired yet;
  8. the twins are identical.

Hermetic: a stand-in setting reader, judge and clock.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-live-speak-up-"))
for k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[k] = str(SCRATCH)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import jarvis_live_speak_up as SU  # noqa: E402

FAILED, PASSED = [], []
WORDS20 = " ".join(f"w{i}" for i in range(20))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Judge:
    def __init__(self, answer='{"say": "Friday is the 20th, not the 21st."}', clock=None, slow=0.0):
        self.answer, self.calls, self.clock, self.slow = answer, [], clock, slow

    def __call__(self, prompt):
        self.calls.append(prompt)
        if self.clock is not None:
            self.clock.t += self.slow
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def make(speak_up="pauses", voice="local", judge=None, quiet="", clock=None):
    c = clock or Clock()
    rows = {"speak_up": speak_up, "voice": voice}
    return SU.SpeakUp(setting=lambda n: rows[n], judge=judge or Judge(),
                      quiet_reason=lambda: quiet, clock=c), c


def test_silent_cases():
    s, _ = make("never")
    check("1. never: silent at a pause", s.on_pause(WORDS20, paused_ms=900, finished=False) is None)
    j = Judge()
    s, _ = make("pauses", voice="gemini_free", judge=j)
    check("1. Gemini's voice: Atlas's own stays silent",
          s.on_pause(WORDS20, paused_ms=900, finished=False) is None and not j.calls)
    j = Judge()
    s, _ = make(judge=j)
    check("1. a finished turn is left to the ordinary answer",
          s.on_pause(WORDS20, paused_ms=900, finished=True) is None and not j.calls)
    check("1. a short pause is not a pause",
          s.on_pause(WORDS20, paused_ms=300, finished=False) is None and not j.calls)


def test_pauses():
    j = Judge()
    s, c = make(judge=j)
    got = s.on_pause(WORDS20, paused_ms=900, finished=False)
    check("2. the judge's one sentence is said, as feedback, without cutting in",
          got == {"say": "Friday is the 20th, not the 21st.", "kind": "feedback", "interrupt": False})
    c.t += 10
    more = WORDS20 + " " + WORDS20
    check("2. nothing again inside the cooldown",
          s.on_pause(more, paused_ms=900, finished=False) is None and len(j.calls) == 1)
    c.t += SU.COOLDOWN_S
    check("2. nothing without something new said",
          s.on_pause(more[:len(WORDS20) + 3], paused_ms=900, finished=False) is None)
    said = 1
    text = more
    for _ in range(10):
        c.t += SU.COOLDOWN_S + 1
        text += " " + WORDS20
        if s.on_pause(text, paused_ms=900, finished=False):
            said += 1
    check("2. never more than the cap in the window", said == SU.MAX_PER_WINDOW, said)
    c.t += SU.WINDOW_S
    text += " " + WORDS20
    check("2. the window rolls over", s.on_pause(text, paused_ms=900, finished=False) is not None)


def test_judge_answers():
    cases = {
        '{"say": ""}': "",
        '{"say": "NONE"}': "",
        "not json": "",
        '["x"]': "",
        '{"say": 5}': "",
        '{"say": "One. Two."}': "",
        '{"say": "See https://x.example now"}': "",
        '{"say": "' + " ".join(["word"] * 30) + '"}': "",
        '{"say": "  You skipped the backup step.  "}': "You skipped the backup step.",
    }
    for text, want in cases.items():
        check(f"3. judge answer {text[:30]!r} -> {want!r}", SU.parse_judge(text) == want)
    s, _ = make(judge=Judge(RuntimeError("model down")))
    check("3. a judge that raises is quiet", s.on_pause(WORDS20, paused_ms=900, finished=False) is None)
    c = Clock()
    s, _ = make(judge=Judge(clock=c, slow=SU.JUDGE_DEADLINE_S + 1), clock=c)
    check("3. a judge that is too slow is quiet", s.on_pause(WORDS20, paused_ms=900, finished=False) is None)


def test_urgent():
    ev = {"kind": "timer", "title": "Your 10-minute pasta timer is done."}
    s, _ = make("urgent")
    check("4. urgent: cuts in at once with the PC's own words",
          s.on_urgent(ev) == {"say": ev["title"], "kind": "urgent", "interrupt": True})
    s, _ = make("pauses")
    check("4. pauses: held, not said", s.on_urgent(ev) is None)
    got = s.on_pause("hm", paused_ms=900, finished=False)
    check("4. pauses: said at the next pause, without cutting in",
          got == {"say": ev["title"], "kind": "urgent", "interrupt": False})
    s, _ = make("urgent")
    check("4. not on the urgent list: nothing", s.on_urgent({"kind": "finding", "title": "x"}) is None)
    check("4. no words: nothing", s.on_urgent({"kind": "alarm", "title": "  "}) is None)
    check("4. junk: nothing", s.on_urgent("timer") is None)
    s, _ = make("never")
    check("4. never: urgent things are not spoken either", s.on_urgent(ev) is None)
    long = {"kind": "alarm", "title": "x" * 500}
    s, _ = make("urgent")
    check("4. the PC's words are bounded", len(s.on_urgent(long)["say"]) == SU.URGENT_MAX_CHARS)


def test_not_now():
    j = Judge()
    s, _ = make(judge=j, quiet="power mode is quiet")
    check("5. Quiet / Standby / a locked session silence pauses",
          s.on_pause(WORDS20, paused_ms=900, finished=False) is None and not j.calls)
    s, _ = make("urgent", quiet="the session is locked")
    check("5. ... and urgent things", s.on_urgent({"kind": "timer", "title": "Done."}) is None)


def test_tail():
    j = Judge('{"say": ""}')
    s, _ = make(judge=j)
    heard = "START " + "x " * 2000 + "END"
    s.on_pause(heard, paused_ms=900, finished=False)
    sent = j.calls[0]
    check("6. the judge reads only the tail of what was said",
          sent.startswith(SU.JUDGE_PROMPT) and sent.endswith("END")
          and "START" not in sent and len(sent) - len(SU.JUDGE_PROMPT) == SU.TAIL_CHARS)
    check("6. the judge prompt asks for JSON and allows quiet",
          '{"say": ""}' in SU.JUDGE_PROMPT and str(SU.MAX_WORDS) in SU.JUDGE_PROMPT)


def test_status():
    st = SU.status(setting=lambda n: {"speak_up": "never", "voice": "local"}[n])
    check("7. never: Atlas only answers when you finish", st["why"] == SU.WORDS["never"])
    st = SU.status(setting=lambda n: {"speak_up": "pauses", "voice": "local"}[n])
    check("7. pauses: plain words and not wired yet",
          st["wired"] is False and SU.WORDS["pauses"] in st["why"] and SU.WORDS["not_wired"] in st["why"])
    st = SU.status(setting=lambda n: {"speak_up": "urgent", "voice": "gemini_free"}[n])
    check("7. Gemini's voice: says Gemini's own speaking up is used", SU.WORDS["gemini"] in st["why"])
    json.dumps(st)


def test_twins():
    a = (HERE / "jarvis_live_speak_up.py").read_bytes()
    b = (HERE.parent / "jarvis-backend" / "jarvis_live_speak_up.py").read_bytes()
    check("8. jarvis_live_speak_up.py and its twin are identical",
          hashlib.sha256(a).digest() == hashlib.sha256(b).digest())


def main():
    for t in (test_silent_cases, test_pauses, test_judge_answers, test_urgent, test_not_now,
              test_tail, test_status, test_twins):
        try:
            t()
        except Exception:                                       # noqa: BLE001
            FAILED.append(t.__name__)
            print(f"FAIL  {t.__name__} raised\n{traceback.format_exc()}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
