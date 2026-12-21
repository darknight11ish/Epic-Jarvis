#!/usr/bin/env python3
"""test_expired_notice.py - DEF-114: one expired-card notice on the next answer.

MEASURED ON THE OWNER'S LIVE BUILD (96dea1227, 2026-11-29 20:53-21:06 PT): the
card `139bb54d5c67` (enable_reading_tool) was left unanswered and expired
(pending 1 -> 0 by 21:01); the next question named it, but a following neutral
turn returned no `jarvis_card_words.TIMED_OUT` notice at all. Expiry was
correct - the promised owner-readable sentence was the gap.

ROOT CAUSE THIS SUITE PINS. The one sentence existed only in the answer whose
own turn was waiting on the card (`_Out.card_answered`). When that answer could
not carry it - the app's stream was already gone, so the write failed - the
sentence went nowhere and nothing recorded that the owner still owed it. The
fix keeps a bounded, in-memory record of expiries that happened while this
backend was running; `take_expired_notice()` claims it for the NEXT answer,
once; `mark_expired_notices_told()` is called when a waiting turn really said
it; `say_owed_expired_notice()` is the seam `run_local_turn` uses.

Run: py -3 -B backend/test_expired_notice.py   (with JARVIS_BACKEND cleared)
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
_BASE = HERE.parent / "jarvis-backend"
if _BASE.is_dir() and str(_BASE) not in sys.path:
    sys.path.append(str(_BASE))

_CFG = tempfile.TemporaryDirectory(prefix="expired-notice-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name

PASSED, FAILED = [], []


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print(f"ok   {name}")
    else:
        FAILED.append(name)
        print(f"FAIL {name}  {detail}")


try:
    import jarvis_agent as AG
    import jarvis_card_words as W
except Exception as exc:                                       # noqa: BLE001
    print(f"FAIL the modules could not be imported: {type(exc).__name__}: {exc}")
    raise SystemExit(1)


class FakeGate(types.ModuleType):
    """A stand-in for jarvis_gate with one read: history()."""

    def __init__(self, rows):
        super().__init__("jarvis_gate")
        self.rows = list(rows)

    def history(self, limit=50):
        return list(self.rows)


def _row(card_id, decided):
    return {"id": card_id, "action": "enable_reading_tool", "tier": "ask",
            "state": "expired", "created": decided - 60.0, "decided": decided,
            "decided_by": None}


def _verdict(outcome):
    return types.SimpleNamespace(outcome=outcome, allowed=False)


def _with_gate(rows):
    old = sys.modules.get("jarvis_gate")
    sys.modules["jarvis_gate"] = FakeGate(rows)
    return old


def _restore(old):
    if old is None:
        sys.modules.pop("jarvis_gate", None)
    else:
        sys.modules["jarvis_gate"] = old


def t_one_expiry_is_owed_once_to_the_next_answer():
    """The measured shape: the expiry happened while this backend ran, and the
    waiting answer could not carry the line - so the next answer says it once."""
    # Make sure the module's every "seen" memory is clean for this case.
    AG._EXPIRED_SEEN.clear()
    now = time.time()
    old = _with_gate([_row("139bb54d5c67", now)])
    try:
        line = AG.take_expired_notice()
        check("the next answer is owed the TIMED_OUT sentence",
              line == W.TIMED_OUT, repr(line))
        check("... and it is the card words module's own sentence",
              line == AG.expired_card_line())
        check("the same card is never announced twice",
              AG.take_expired_notice() == "")
    finally:
        _restore(old)
    AG._EXPIRED_SEEN.clear()


def t_an_expiry_from_before_this_process_is_not_announced():
    AG._EXPIRED_SEEN.clear()
    old = _with_gate([_row("old-card", AG._AGENT_STARTED_AT - 3600.0)])
    try:
        check("a card that expired before this backend started is not announced",
              AG.take_expired_notice() == "")
    finally:
        _restore(old)


def t_a_waiting_turn_that_really_said_it_owes_nothing():
    AG._EXPIRED_SEEN.clear()
    now = time.time()
    said = []
    old = _with_gate([_row("card-a", now)])
    try:
        out = AG._Out(lambda _b: None, sse=False)
        out.owner_line = said.append
        out.card_answered(_verdict("timed_out"))
        check("the waiting answer says the sentence itself",
              said == [W.TIMED_OUT], repr(said))
        check("... and the next answer owes nothing", AG.take_expired_notice() == "")
    finally:
        _restore(old)
    AG._EXPIRED_SEEN.clear()


def t_a_waiting_turn_whose_stream_is_gone_leaves_the_notice_owed():
    AG._EXPIRED_SEEN.clear()
    now = time.time()
    said = []
    old = _with_gate([_row("card-b", now)])
    try:
        out = AG._Out(lambda _b: None, sse=False)
        out.owner_line = said.append
        out.gone = True                     # the app's stream had already ended
        out.card_answered(_verdict("timed_out"))
        check("nothing could be said on the gone stream", said == [], repr(said))
        check("... so the next answer is owed the sentence",
              AG.take_expired_notice() == W.TIMED_OUT)
    finally:
        _restore(old)
    AG._EXPIRED_SEEN.clear()


def t_a_turn_with_no_way_to_say_it_leaves_the_notice_owed():
    AG._EXPIRED_SEEN.clear()
    old = _with_gate([_row("card-c", time.time())])
    try:
        out = AG._Out(lambda _b: None, sse=False)     # owner_line stays None
        out.card_answered(_verdict("timed_out"))
        check("an answer with no owner line still records the debt",
              AG.take_expired_notice() == W.TIMED_OUT)
    finally:
        _restore(old)
    AG._EXPIRED_SEEN.clear()


def t_the_owed_line_is_the_one_seam_run_local_turn_calls():
    AG._EXPIRED_SEEN.clear()
    old = _with_gate([_row("card-d", time.time())])
    try:
        said = []
        check("say_owed_expired_notice says it once",
              AG.say_owed_expired_notice(said.append) is True)
        check("... the answer got the sentence", said == [W.TIMED_OUT], repr(said))
        check("... and a second call says nothing else",
              AG.say_owed_expired_notice(said.append) is False)
    finally:
        _restore(old)
    AG._EXPIRED_SEEN.clear()


def t_two_expired_cards_are_one_sentence_not_two():
    AG._EXPIRED_SEEN.clear()
    now = time.time()
    old = _with_gate([_row("card-e1", now), _row("card-e2", now)])
    try:
        check("two lapsed cards still make one sentence",
              AG.take_expired_notice() == W.TIMED_OUT)
        check("... and no second one follows",
              AG.take_expired_notice() == "")
    finally:
        _restore(old)
    AG._EXPIRED_SEEN.clear()


def t_no_expiry_says_nothing():
    AG._EXPIRED_SEEN.clear()
    old = _with_gate([])
    try:
        check("no expired card, no sentence", AG.take_expired_notice() == "")
    finally:
        _restore(old)
    old = _with_gate([{"id": "approved-card", "state": "approved",
                       "decided": time.time()}])
    try:
        check("an approved card is not an expiry", AG.take_expired_notice() == "")
    finally:
        _restore(old)


def t_a_spoken_turn_does_not_say_it_and_the_answer_starts_a_new_paragraph():
    """The field test of 2026-12-12: a stale "Timed out: ..." was glued with no
    space onto a fresh Atlas Live answer and read aloud. run_local_turn now
    asks for the owed line only in a typed turn, and starts the model's own
    words on a new paragraph after it. A source pin: the turn itself needs a
    model to run."""
    import inspect
    src = inspect.getsource(AG.run_local_turn)
    check("run_local_turn asks for the owed line only when the turn is not spoken",
          "if not watch.spoken and say_owed_expired_notice(tell_owner):" in src)
    at = src.find("if not watch.spoken and say_owed_expired_notice(tell_owner):")
    check("... and the words after it start a new paragraph",
          at >= 0 and 'said["gap"] = True' in src[at:at + 200])
    check("... and nothing else calls it unguarded",
          src.count("say_owed_expired_notice(") == 1)


def main():
    t_one_expiry_is_owed_once_to_the_next_answer()
    t_an_expiry_from_before_this_process_is_not_announced()
    t_a_waiting_turn_that_really_said_it_owes_nothing()
    t_a_waiting_turn_whose_stream_is_gone_leaves_the_notice_owed()
    t_a_turn_with_no_way_to_say_it_leaves_the_notice_owed()
    t_the_owed_line_is_the_one_seam_run_local_turn_calls()
    t_two_expired_cards_are_one_sentence_not_two()
    t_no_expiry_says_nothing()
    t_a_spoken_turn_does_not_say_it_and_the_answer_starts_a_new_paragraph()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
