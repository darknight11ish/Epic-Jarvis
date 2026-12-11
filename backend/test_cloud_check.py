"""test_cloud_check.py - the local answer check and the "what leaves" preview.

    python3 backend/test_cloud_check.py

PROVES (the owner's choices of 2026-12-11): the cloud is offered when the LOCAL
ANSWER failed, not merely because the question was long; and the exact words
are shown before any automatic send. Pure functions plus the real
`jarvis_router.choose()` with a scratch settings folder; no socket, no model.
Callers that pass neither new argument are untouched (checked below).
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-cloud-check-"))
for k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[k] = str(SCRATCH)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import jarvis_router as RT  # noqa: E402
import jarvis_cloud_check as CC  # noqa: E402

FAILED, PASSED = [], []
LOCAL, CLOUD = "qwen3.5:9b", RT.CLOUD_LANE
EASY = "What is a semicolon?"
HARD = ("Explain in detail how the three-body problem differs from the two-body "
        "problem, and why the difference matters for predicting orbits.")
VARIED = ("Orbits bend because gravity pulls on the moving body, and the pull changes with distance. "
          "With two bodies the path is a clean ellipse that repeats forever. Add a third body and "
          "each one tugs on the others, so the shape keeps shifting. There is no tidy formula for "
          "that case, which is why people use computers to step the motion forward in small pieces. "
          "Small errors grow over time, so long forecasts get shaky quickly.")
GOOD = "A semicolon joins two related clauses. " * 3


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def choose(q, **kw):
    a = dict(local_model=LOCAL, lanes=[CLOUD])
    a.update(kw)
    return RT.choose(q, **a)


class Stub:
    def __init__(self, **fns): self.fns = fns
    def __enter__(self):
        self.old = {k: getattr(RT, k) for k in self.fns}
        for k, v in self.fns.items(): setattr(RT, k, v)
    def __exit__(self, *e):
        for k, v in self.old.items(): setattr(RT, k, v)


def t_verdicts():
    v = CC.answer_verdict
    check("a good answer is ok", v(EASY, GOOD, "stop").ok)
    check("blank is empty", v(EASY, "  ").reason == "empty")
    check("None is empty", v(EASY, None).reason == "empty")
    check("finish_reason length is cut off", v(EASY, GOOD, "length").reason == "cut_off")
    check("repeating lines is a loop", v(EASY, "same line here\n" * 6).reason == "loop")
    check("repeating phrase is a loop", v(EASY, "the answer is the answer " * 20).reason == "loop")
    check("short give-up is gave_up", v(EASY, "I'm sorry, but I can't help with that.").reason == "gave_up")
    check("give-up at the start of a long answer counts",
          v(EASY, "I don't know exactly. " + VARIED).reason == "gave_up")
    check("a long answer with one late hedge passes",
          v(EASY, VARIED + " I'm not sure about the date.").ok)
    check("verdict never raises on junk", v(object(), object()).ok in (True, False))


def t_what_leaves():
    w = CC.what_leaves(HARD, CLOUD)
    check("the words are the question unchanged", w["words"] == HARD and w["chars"] == len(HARD))
    check("it can be sent and lists what is not sent", w["can_send"] and len(w["not_sent"]) >= 5)
    check("a private question cannot be sent", not CC.what_leaves("what is my password")["can_send"])
    check("a pasted secret cannot be sent",
          not CC.what_leaves("fix this key AKIAIOSFODNN7EXAMPLE")["can_send"])
    check("blank cannot be sent", not CC.what_leaves("   ")["can_send"])


def t_router_self_check():
    with Stub(lockdown_on=lambda: False, standing_escalation=lambda: False):
        d = choose(HARD)
        check("no local_answer: old behaviour (offer)", d.gate == "offer", d.gate)
        d = choose(HARD, local_answer=GOOD, local_finish="stop")
        check("a long question with a GOOD local answer stays local", d.gate == "checked" and d.lane == LOCAL, d.gate)
        d = choose(HARD, local_answer="", local_finish="stop")
        check("a blank local answer offers the cloud", d.gate == "offer" and d.offer == CLOUD, (d.gate, d.reason))
        d = choose(EASY, local_answer="I don't know.", local_finish="stop")
        check("an EASY question whose answer failed is offered too", d.gate == "offer" and d.offer == CLOUD, d.gate)
        check("the reason says why", "could not answer" in d.reason, d.reason)
        d = choose("what is my password", local_answer="", local_finish="")
        check("a failed answer cannot lift a privacy gate", d.gate == "private" and d.lane == LOCAL, d.gate)
        d = choose(HARD, local_answer="", local_finish="", has_image=True)
        check("nor a picture", d.gate == "image", d.gate)
        d = choose(HARD, local_answer="", local_finish="", owner_said_yes=True)
        check("a click after a failed answer escalates", d.gate == "escalate" and d.lane == CLOUD, d.gate)


def t_words_first():
    with Stub(lockdown_on=lambda: False, standing_escalation=lambda: True):
        d = choose(HARD)
        check("standing switch, caller silent (None): held too, the owner's ruling is 'always'",
              d.gate == "offer" and d.show_words, d.gate)
        d = choose(HARD, words_shown=False)
        check("standing switch, words NOT yet shown: held as an offer", d.gate == "offer" and d.show_words and d.lane == LOCAL, d.gate)
        check("route detail carries show_words only then", d.as_dict().get("show_words") is True
              and "show_words" not in choose(EASY).as_dict())
        d = choose(HARD, words_shown=True)
        check("words shown: the standing yes sends", d.gate == "escalate", d.gate)
        d = choose(HARD, words_shown=False, owner_said_yes=True)
        check("a tap (cloud_yes) is the owner's own click and sends", d.gate == "escalate" and not d.auto, d.gate)
        d = choose("send this to the cloud: " + EASY, words_shown=False)
        check("typing 'send this to the cloud' also waits for the words", d.gate == "offer" and d.show_words, d.gate)


def t_config_can_turn_the_hold_off():
    real = RT._cfg
    RT._cfg = lambda sec, key, default=None: False if (sec, key) == ("routing", "show_words_first") else real(sec, key, default)
    try:
        with Stub(lockdown_on=lambda: False, standing_escalation=lambda: True):
            d = choose(HARD)
            check("[routing] show_words_first = false: the old automatic send", d.gate == "escalate" and d.auto, d.gate)
    finally:
        RT._cfg = real


def t_twins():
    root = HERE.parent
    for a, b in (("backend/rebuilt/jarvis_router.py", "jarvis-backend/jarvis_router.py"),
                 ("backend/jarvis_cloud_check.py", "jarvis-backend/jarvis_cloud_check.py")):
        check(f"{a} and its twin are identical", (root / a).read_bytes() == (root / b).read_bytes())


def t_loop_is_fast_and_unchanged():
    import time
    def old(text):  # the original quadratic rule, kept here as the yardstick
        lines = [ln.strip().lower() for ln in text.splitlines() if len(ln.strip()) >= 8]
        if len(lines) >= 4 and max(lines.count(x) for x in set(lines)) >= 4:
            return True
        words = text.lower().split()
        if len(words) >= 40:
            for size in (3, 4, 5):
                grams = [" ".join(words[i:i + size]) for i in range(len(words) - size + 1)]
                if grams and max(grams.count(g) for g in set(grams)) >= 8:
                    return True
        return False
    samples = [VARIED, GOOD * 20, "same line here\n" * 6, "the answer is " * 30, "a b c " * 3,
               "x " * 39, " ".join(f"w{i}" for i in range(300)), ("so " * 7 + "end ") * 6]
    check("new loop rule agrees with the old one on every sample",
          all(CC._loops(t) == old(t) for t in samples))
    big = " ".join(f"word{i}" for i in range(20000))
    t0 = time.perf_counter(); res = CC._loops(big); dt = time.perf_counter() - t0
    check("a 20,000-word answer with no repeats is checked quickly (under 1 s; was ~12 s)",
          res is False and dt < 1.0, f"took {dt:.2f}s, result {res}")


TESTS = [t_loop_is_fast_and_unchanged, t_verdicts, t_what_leaves, t_router_self_check, t_words_first, t_config_can_turn_the_hold_off, t_twins]


def main() -> int:
    for fn in TESTS:
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(f"{fn.__name__} raised"); traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
