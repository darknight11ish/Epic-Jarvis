"""Batch 1 of the fix plan: the coding tests run model-written code, so they
ask first.

    python3 test_batch1_coding_card.py
"""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jarvis_bench as B

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def reply(*_a, **_k):
    return {"response": "```python\ndef f():\n    return 1\n```", "done_reason": "stop"}


def t_no_code_runs_without_a_yes():
    ran, asked = [], []
    real_run, real_generate, real_may = B.subprocess.run, B._generate, B._may_run_code
    B.subprocess.run = lambda *a, **k: ran.append(a) or real_run(*a, **k)
    B._generate = reply
    try:
        for suite in (B.run_coding_suite, B.run_coding_real_suite):
            B._forget_code_answer()
            B._may_run_code = lambda m, gate=None: real_may(
                m, gate=lambda a, d, p: asked.append((a, p)) or {"allowed": False})
            out = suite("http://127.0.0.1:1", "some-model", None)
            check(f"{suite.__name__}: skipped, in words, never a pass",
                  out["skipped"] and not out["passed"] and "not approved" in out["why"], out)
    finally:
        B.subprocess.run, B._generate, B._may_run_code = real_run, real_generate, real_may
    check("nothing was run", not ran, ran)
    check("the card is a tier-ask one and says the code runs on this PC",
          asked and asked[0][0] == "run_shell_on_host" and "Windows user" in asked[0][1], asked)


def t_one_card_for_a_run():
    asked = []
    B._forget_code_answer()
    gate = lambda a, d, p: asked.append(a) or {"allowed": True}
    check("yes is a yes", B._may_run_code("m", gate=gate) and B._may_run_code("m", gate=gate))
    check("asked once", len(asked) == 1, asked)


def t_a_gate_that_cannot_answer_is_a_no():
    B._forget_code_answer()
    def broken(*_):
        raise RuntimeError("no gate")
    check("no", not B._may_run_code("m2", gate=broken))


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n{name}")
            try:
                fn()
            except Exception:
                traceback.print_exc()
                FAILED.append(name)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
