#!/usr/bin/env python3
"""test_card_wait_answer.py - "what happens if I miss a card?" tells the truth.

Found live 2026-12-06 (field test row 39): Atlas said approval cards never
expire. They do: a card waits `approval_timeout_seconds` (15 minutes as shipped,
5 minutes to an hour in Settings) and is then refused, and only four setup cards
wait for the owner. The answer is now fixed words over the real setting.

Run: py -3 -B backend/test_card_wait_answer.py   (with JARVIS_BACKEND cleared)
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

PASSED, FAILED = [], []


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print(f"ok   {name}")
    else:
        FAILED.append(name)
        print(f"FAIL {name}  {detail}")


try:
    import jarvis_quick as Q
    import jarvis_limits as L
except Exception as exc:  # noqa: BLE001
    print(f"FAIL import: {type(exc).__name__}: {exc}")
    sys.exit(1)


def t_matches():
    yes = ["what happens if I miss a card", "What happens if I miss an approval card?",
           "what if I ignore the card", "what happens when I forget to answer a card",
           "do cards expire", "do approval cards expire?", "does a card time out",
           "how long do approval cards wait", "how long does a card stay open",
           "does a card have a time limit"]
    no = ["what is a card", "approve the card", "how do I answer a card", "deny that card",
          "what cards are waiting", "set a timer for ten minutes", "do reminders expire"]
    for t in yes:
        r = Q.match(t)
        check(f"matches: {t}", r is not None and r.name == "card_wait", repr(r))
    for t in no:
        r = Q.match(t)
        check(f"does not match: {t}", r is None or r.name != "card_wait", repr(r))


def t_answer_is_true():
    r = Q._run_card_wait()
    text = r.reply
    check("intent name", r.intent == "card_wait")
    check("says 15 minutes by default", "about 15 minutes" in text, text)
    check("says it is refused, not approved", "refused" in text and "Nothing is ever approved by waiting" in text)
    low = text.lower()
    for false_claim in ("never expire", "do not expire", "don't expire", "no deadline", "no time limit"):
        check(f"never claims: {false_claim}", false_claim not in low)
    for four in ("pairing a device", "unretiring a shared key", "approval key", "restoring a backup"):
        check(f"names the exception: {four}", four in text)
    check("no old product name", "jarvis" not in low)


def t_reads_the_real_setting():
    real = L.value_of
    try:
        for secs, words in ((300, "5 minutes"), (1800, "half an hour"), (3600, "an hour")):
            L.value_of = lambda row, s=secs: s
            check(f"{secs}s reads as {words}", f"about {words}." in Q._run_card_wait().reply)
        for bad in (0, -5, 99999999, "x"):
            L.value_of = lambda row, b=bad: b
            check(f"bad value {bad!r} falls back to 15 minutes", "about 15 minutes." in Q._run_card_wait().reply)
    finally:
        L.value_of = real


def t_reads_only():
    check("card_wait is a read-only intent", "card_wait" in Q.READ_ONLY_INTENTS)
    check("a private chat may answer it", "card_wait" in Q._PRIVATE_DETERMINISTIC_READS)


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
