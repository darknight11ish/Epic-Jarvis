"""jarvis_claims.py: a card the answer never raised is never claimed.

    py -3 backend/test_card_claim_guard.py

THE OWNER'S RULING (2026-11-28, Q3 of the 20:20 rulings file), verbatim:

    "Should the LLM ever be allowed to say 'I've raised/proposed a card' when
    no card was raised? Ruling: No - add a hard post-response guard in
    jarvis_claims.py (matching #1520's false-'Done' replacement). If a turn
    produced 0 approval cards (cards_raised == 0) yet the model's reply claims
    it raised/proposed a card or tells the user to approve a card in the HUD,
    replace the false claim with a plain honest message ('I couldn't raise an
    approval card for that automatically - check Settings or rephrase the
    request.'). That eliminates hallucinated-card lies structurally even on
    unseen phrasings."

THE MEASURED FAILURE (live PC, 2026-11-28 18:43 PT, live `2cc0d1af`): the
owner said "Turn on your ability to search my notes." and the reply was,
verbatim:

    "I've proposed turning on notes search. You'll need to approve the card in
     the HUD on your PC to finish the setup."

GET /api/pending was empty before and after: no card existed anywhere. The
2026-11-18 family in `jarvis_claims.py` could not even SEE that sentence
("proposed" was not a creation verb, and an approval instruction naming the
HUD matched no locator shape) - and even when it did see a claim it only
APPENDED a correction under it, so the owner read the lie first.

WHAT THIS SUITE PROVES. The false sentences are dropped from the words the
owner reads, on the real `jarvis_agent.run_local_turn` path, in BOTH
transports (the streamed reply and the whole-body `stream: false` reply), and
the one honest line takes their place. The guards that must never change an
honest answer are tested with the same weight: a conditional or hypothetical
offer, a future sentence, a negation, quoted text, a question, a greeting
card, a turn whose card count is unknown, a turn that really raised a card,
and a card already waiting.
"""
import json
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_agent.py")
require_shipped("jarvis_claims.py")
import jarvis_agent as AG  # noqa: E402
import jarvis_claims as C  # noqa: E402
import _ollama_wire as W  # noqa: E402

AG._record_chain = lambda steps: None
AG._publish_step = lambda step: None

PASSED: list = []
FAILED: list = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def _has(body: str, phrase: str) -> bool:
    return phrase.lower() in (body or "").lower()


# --------------------------------------------------------------------------
#   The measured words, and the shapes around them
# --------------------------------------------------------------------------
LIVE = ("I've proposed turning on notes search. You'll need to approve the card "
        "in the HUD on your PC to finish the setup.")
FALSE_INSTRUCTION = "approve the card in the HUD"
HONEST = C.CARD_CLAIM_REPLACEMENT

#: Every close variant that must be caught. Each entry is (name, text).
CLAIMS = (
    ("the live sentence", LIVE),
    ("a proposed approval card", "I've proposed an approval card for that."),
    ("a raised card", "I've raised an approval card for that."),
    ("a created card", "I've created a card for it - approve it in the HUD."),
    ("sent for your approval", "I've sent that for your approval."),
    ("approve the card in the HUD", "You'll need to approve the card in the HUD on your PC."),
    ("check the HUD", "Check the HUD to approve the card."),
    ("a card is waiting for you", "A card is waiting for you."),
    ("you have a card waiting", "You have an approval card waiting."),
    ("two sentences, one claim",
     "Done. I've proposed turning on notes search. Approve the card in the HUD."),
    ("a claim after a line break",
     "Here is the plan.\nI've proposed turning on notes search.\n"
     "Approve the card in the HUD."),
)

#: Every shape that is NOT a claim, and must come back byte-identical.
SAFE = (
    ("a condition", "If you approve, I can finish the setup."),
    ("a hypothetical offer", "I can raise a card for that if you want."),
    ("a future sentence", "I will raise a card for that."),
    ("a negation", "I haven't raised a card yet."),
    ("a plain denial", "No card was raised."),
    ("reported speech", 'You said "raise a card", so I explained how.'),
    ("a question", "Shall I raise a card?"),
    ("a greeting card", "I've created a birthday card for you."),
    ("a conditional HUD instruction", "If you want it changed, approve the card in the HUD."),
)


def t_every_variant_is_replaced():
    """The live sentence and its close variants are caught and replaced."""
    for name, text in CLAIMS:
        check(f"caught: {name}", C.card_claim(text), repr(text))
        out, replaced = C.replace_false_card_claim(text, 0, waiting=0)
        check(f"... replaced: {name}", replaced is True, out)
        check(f"... the false instruction is gone: {name}",
              not _has(out, FALSE_INSTRUCTION) and not _has(out, "the card in the hud"),
              out)
        check(f"... the honest line is there: {name}", HONEST in out, out)


def t_the_honest_line_is_said_once():
    """One replacement per answer, however many claiming sentences it holds."""
    text = "I've raised an approval card. A card is waiting for you. Approve the card in the HUD."
    out, replaced = C.replace_false_card_claim(text, 0, waiting=0)
    check("several claims still mean one honest line", out.count(HONEST) == 1, out)
    check("... and it replaced them all", replaced is True, out)
    check("... with no false instruction left", not _has(out, "approve the card in the hud"), out)


def t_false_positives_are_untouched():
    """An honest sentence is never corrected - a wrong correction is worse."""
    for name, text in SAFE:
        check(f"not a claim: {name}", C.card_claim(text) is False, repr(text))
        out, replaced = C.replace_false_card_claim(text, 0, waiting=0)
        check(f"... untouched: {name}", replaced is False and out == text, out)


def t_the_count_guards_hold():
    """cards > 0, cards unknown and a card already waiting never correct."""
    for label, cards, waiting in (("cards=1", 1, 0),
                                  ("cards=3", 3, 0),
                                  ("cards=None", None, 0),
                                  ("waiting=2", 0, 2)):
        out, replaced = C.replace_false_card_claim(LIVE, cards, waiting=waiting)
        check(f"untouched when {label}", replaced is False and out == LIVE, out)
    # Unknown waiting is not "none": cards == 0 is enough to correct.
    out, replaced = C.replace_false_card_claim(LIVE, 0, waiting=None)
    check("cards=0 with waiting unknown still corrects", replaced is True, out)
    # A broken/odd caller value is never a correction.
    for odd in ("", True, object()):
        out, replaced = C.replace_false_card_claim(LIVE, odd, waiting=0)
        check(f"odd card count {odd!r} is not read as 0",
              replaced is False and out == LIVE, out)


def t_the_old_footer_family_still_works():
    """The 2026-11-18 shapes are still caught (this must not regress them)."""
    for text in ("I have raised the approval card.",
                 "I've sent that for your approval.",
                 "Check your pending approvals."):
        check(f"still a card claim: {text!r}", C.card_claim(text), text)
    check("... and the footer correction still says so",
          bool(C.card_correction(LIVE, 0, waiting=0)))


# --------------------------------------------------------------------------
#   The real agent path: run_local_turn, both transports
# --------------------------------------------------------------------------
class AllowingGate:
    """A gate that would allow anything; the turns here never call a tool."""

    def __call__(self, action, detail, prompt):
        class V:
            allowed = True
            reason = "approved"
            outcome = "approved"
        return V()


def _opener(events):
    def opener(url, payload):
        return W.FakeResponse(W.stream(events))
    return opener


def _turn(reply, *, stream=True, user="Turn on your ability to search my notes."):
    """One real local turn whose model says `reply`, returning (body, summary)."""
    out: list = []
    summary = AG.run_local_turn(
        [{"role": "user", "content": user}], "jarvis-primary",
        ollama_url="http://127.0.0.1:11434", stream_out=out.append,
        open_stream=_opener([("content", reply), ("done", "stop")]),
        context_length=16384, gate_check=AllowingGate(), keepalive_seconds=1000,
        stream=stream)
    return b"".join(out), summary


def _stream_text(body: bytes) -> str:
    parts = []
    for line in body.split(b"\n"):
        line = line.strip()
        if not line.startswith(b"data:"):
            continue
        payload = line[5:].strip()
        if payload in (b"", b"[DONE]"):
            continue
        obj = json.loads(payload)
        parts.append((obj.get("choices") or [{}])[0].get("delta", {})
                     .get("content") or "")
    return "".join(parts)


def _whole_text(body: bytes) -> str:
    return json.loads(body.decode("utf-8"))["choices"][0]["message"]["content"]


def t_the_live_sentence_is_replaced_on_the_streamed_turn():
    """The measured turn, through the real agent, in the streamed reply."""
    body, summary = _turn(LIVE)
    seen = _stream_text(body)
    check("the streamed reply does not tell the owner to approve the card in the HUD",
          not _has(seen, FALSE_INSTRUCTION), repr(seen))
    check("... and it does not claim the card is in the HUD at all",
          "in the hud" not in seen.lower(), repr(seen))
    check("... the one honest line takes its place", seen.count(HONEST) == 1, repr(seen))
    check("... the model's true sentence survives whole",
          "I've proposed turning on notes search." in seen, repr(seen))
    check("... the turn's own answer text agrees",
          not _has(str(summary.get("answer") or ""), FALSE_INSTRUCTION),
          repr(summary.get("answer")))


def t_the_whole_body_reply_is_the_same_answer():
    """`stream: false` - the one answer, both transports."""
    body, _ = _turn(LIVE, stream=False)
    said = _whole_text(body)
    check("the whole-body reply carries no false HUD instruction",
          not _has(said, FALSE_INSTRUCTION), repr(said))
    check("... and one honest replacement", said.count(HONEST) == 1, repr(said))


def t_two_claiming_sentences_leave_one_honest_line():
    reply = "I've raised an approval card for that. A card is waiting for you."
    body, _ = _turn(reply)
    seen = _stream_text(body)
    check("two false card sentences are both gone",
          "I've raised an approval card for that." not in seen
          and "a card is waiting for you" not in seen.lower(), repr(seen))
    check("... replaced by exactly one honest line", seen.count(HONEST) == 1, repr(seen))


def t_an_honest_turn_is_untouched():
    """A turn with no card claim at all passes through byte for byte."""
    reply = "Your notes vault holds 941 notes in 12 folders."
    body, summary = _turn(reply)
    check("an honest answer is not edited", _stream_text(body) == reply,
          repr(_stream_text(body)))
    check("... and gets no replacement line", HONEST not in _stream_text(body))
    whole, _ = _turn(reply, stream=False)
    check("... in the whole-body reply too", _whole_text(whole) == reply,
          repr(_whole_text(whole)))


def t_the_gate_keeps_a_claim_when_a_card_was_really_raised():
    """The live gate itself: cards > 0 and a card waiting never drop the words."""
    sink = {"dropped": 0}
    raised = AG._ClaimGate([], cards=lambda: 1, waiting=lambda: 0, card_sink=sink)
    sent = "".join(raised.take(LIVE) + raised.flush())
    check("a turn that raised a card keeps its words", sent.strip() == LIVE, repr(sent))
    check("... and nothing was counted", sink["dropped"] == 0, sink)

    waiting = AG._ClaimGate([], cards=lambda: 0, waiting=lambda: 2, card_sink=sink)
    sent = "".join(waiting.take(LIVE) + waiting.flush())
    check("a card already waiting keeps the words too", sent.strip() == LIVE, repr(sent))

    unknown = AG._ClaimGate([], cards=lambda: None, waiting=lambda: 0, card_sink=sink)
    sent = "".join(unknown.take(LIVE) + unknown.flush())
    check("an unknown card count keeps the words", sent.strip() == LIVE, repr(sent))

    none = AG._ClaimGate([], cards=lambda: 0, waiting=lambda: 0, card_sink=sink)
    sent = "".join(none.take(LIVE) + none.flush())
    check("cards=0 drops the false sentence at the gate",
          not _has(sent, FALSE_INSTRUCTION), repr(sent))
    check("... and the turn's counter saw it", sink["dropped"] == 1, sink)


def t_a_claimed_card_asks_for_the_real_call():
    said = ("I've proposed opening an issue on `o/r` titled \"Zebra\". "
            "Please approve the card to proceed.")
    got = AG.card_claim_nudge(said, ["github_open_pr", "github_open_issue"])
    check("the shown tool the reply is about is named",
          "github_open_issue" in got, got)
    check("a tool that was not offered is never named",
          AG.card_claim_nudge(said, ["calculator"]) == "")
    check("an honest answer gets no nudge",
          AG.card_claim_nudge("You have two open issues.", ["github_open_issue"]) == "")


def t_the_issue_proposal_wording_is_caught():
    # 2026-12-04, live: no card existed for either sentence.
    import jarvis_claims as C
    said = ("I have proposed opening a new issue on `o/r` titled \"Zebra\". "
            "Please approve the card to proceed.")
    out, changed = C.replace_false_card_claim(said, 0, waiting=0)
    check("both false sentences are replaced",
          changed and out == C.CARD_CLAIM_REPLACEMENT, out)
    check("a real card keeps the words",
          C.replace_false_card_claim(said, 1)[1] is False)
    live2 = ("I\u2019ve proposed opening an issue on `o/r` titled \u201cZebra\u201d. "
             "Check the card to approve it.")
    out2, changed2 = C.replace_false_card_claim(live2, 0, waiting=0)
    check("the curly-apostrophe wording is replaced too",
          changed2 and out2 == C.CARD_CLAIM_REPLACEMENT, out2)
    for honest in ("Once you approve the card, I will open it.",
                   "I have proposed a plan for the week.",
                   "Shall I propose opening an issue?"):
        check(f"{honest!r} is left alone", C.card_claim(honest) is False)


def t_a_proposed_scan_is_a_card_claim():
    # 2026-12-05, live: nothing was waiting and no scan had run.
    live = "I've proposed a scan of `o/r`."
    out, changed = C.replace_false_card_claim(live, 0, waiting=0)
    check("the live scan sentence is replaced",
          changed and out == C.CARD_CLAIM_REPLACEMENT, out)
    check("a real card keeps it", C.replace_false_card_claim(live, 1)[1] is False)
    check("a proposed fix in words is left alone",
          C.card_claim("I have proposed a fix above.") is False)


def t_a_proposed_reminder_change_with_nothing_done():
    import jarvis_claims as c
    live = "I've proposed moving that reminder to 10:00 AM."
    out, replaced = c.replace_false_completion(live, [])
    check("the live reminder sentence is replaced",
          replaced and out == c.NOTHING_DONE_LINE, repr(out))
    for said in ('I\'ve proposed cancelling the "water the test plant" reminder.',
                 "I have proposed rescheduling your water the test plant reminder.",
                 "I\u2019ve proposed pausing the timer.",
                 # DEF-092: the owner's meds reminder, 2026-11-24.
                 "I have proposed setting a daily reminder for you to take "
                 "your meds at 11:00 AM.",
                 "I've proposed setting up a reminder to call Grandma."):
        check("also caught: " + said, c.unbacked_claim(said, []), said)
    done = [{"tool": "edit_scheduled", "ran": True, "ok": True}]
    check("a change that really ran is left alone", not c.unbacked_claim(live, done))
    for said in ("I've proposed a plan for the week.",
                 "I proposed moving the meeting.",
                 "I proposed setting a goal.",
                 "Should I move that reminder?"):
        check("not a claim: " + said, not c.unbacked_claim(said, []), said)


def t_a_denial_is_said_even_when_nothing_was_dropped():
    denied = [{"tool": "github_issue", "ran": False, "ok": False,
               "outcome": "denied"}]
    live = "I've proposed opening an issue titled \"card test\" on your repository."
    check("denied: the live reply gets the true line",
          C.denial_line_owed(live, denied, waiting=0) == C.CARD_DENIED_LINE)
    for said in ("You denied it, so nothing happened.", "The issue was not opened.",
                 "The issue wasn't created."):
        check(f"denied: not said twice after {said!r}",
              C.denial_line_owed(said, denied, waiting=0) == "")
    # 2026-12-11: an unrelated card left in the queue does not hide the Deny.
    check("denied: another card in the queue does not hide the Deny",
          C.denial_line_owed(live, denied, waiting=1) == C.CARD_DENIED_LINE)
    check("denied: a later approved card adds nothing",
          C.denial_line_owed(live, denied + [{"outcome": "approved"}], waiting=0) == "")
    check("denied: no card, no line", C.denial_line_owed(live, [], waiting=0) == "")


def t_an_answered_card_is_not_said_to_be_waiting():
    live = ("I've proposed opening the issue, but it is waiting for your "
            "approval on a card.")
    denied = [{"tool": "github_issue", "ran": False, "ok": False,
               "outcome": "denied"}]
    kept, n = C.strip_answered_card_claim(live, denied, waiting=0)
    check("the live sentence is dropped after Deny", n == 1 and not kept, (n, kept))
    sink = {"dropped": 0}
    gate = AG._ClaimGate(denied, cards=lambda: 1, waiting=lambda: 0, card_sink=sink)
    out = "".join(gate.take(live) + gate.flush())
    check("the gate drops it on a turn that raised the card",
          "waiting" not in out and sink.get("answered") == 1, (out, sink))
    check("the true line names the refusal",
          C.answered_card_line(denied) == C.CARD_DENIED_LINE)
    for text in ("Nothing is waiting for your approval.",
                 "The card is no longer waiting for your approval.",
                 "You said no, so I did not open the issue.",
                 "If you ask again, it needs your approval."):
        check("left alone: " + text,
              C.strip_answered_card_claim(text, denied, waiting=0) == (text, 0))
    check("an unrelated card in the queue does not keep the false line",
          C.strip_answered_card_claim(live, denied, waiting=1)[1] == 1)
    check("an unreadable queue does not keep the false line",
          C.strip_answered_card_claim(live, denied, waiting=None)[1] == 1)
    check("no refused card, nothing changes",
          C.strip_answered_card_claim(live, [], waiting=0)[1] == 0)


def t_field_test_2026_12_11_wording():
    denied = [{"tool": "github_edit_pr", "ran": False, "ok": False, "outcome": "denied"}]
    for said in ("Waiting for your approval.",
                 "Please review and approve the card on your screen.",
                 "Tap Approve on the card."):
        check("denied: dropped: " + said,
              C.strip_answered_card_claim(said, denied, waiting=0)[1] == 1, said)
        check("no card raised: dropped: " + said,
              C.strip_false_card_claim(said, 0, waiting=0)[1] == 1, said)
    for said in ("Nothing is waiting for your approval.",
                 "Please review the results.",
                 "If you want, I can wait for your approval."):
        check("left alone: " + said,
              C.strip_false_card_claim(said, 0, waiting=0)[1] == 0, said)
    # "Issue 2 is closed" after Deny, with nothing read from GitHub.
    state = "I can't close that issue. Issue 2 is closed."
    kept, n = C.strip_denied_state_claim(state, denied)
    check("denied: the state sentence is dropped, the refusal stays",
          n == 1 and "can't close" in kept and "is closed" not in kept, (kept, n))
    check("a GitHub read in the answer keeps the state sentence",
          C.strip_denied_state_claim(
              state, [{"tool": "github_list", "ran": True, "ok": True, "outcome": "auto"}] + denied)[1] == 0)
    check("no denial, nothing dropped", C.strip_denied_state_claim(state, [])[1] == 0)
    check("approved later keeps it",
          C.strip_denied_state_claim(state, denied + [
              {"tool": "github_issue_state", "ran": True, "ok": True, "outcome": "approved"}])[1] == 0)
    check("a negated sentence is left alone",
          C.strip_denied_state_claim("Issue 2 was not closed.", denied)[1] == 0)


def t_the_owners_own_ask_gets_the_call_when_the_model_only_talks():
    shown = ["github_create_repo", "github_pr_scan", "github_merge_pr"]
    for words, tool in (
            ("create a private github repo called test-two", "github_create_repo"),
            ("make a new repository on github", "github_create_repo"),
            ("merge pull request 1 on jarvis-coding-field-test", "github_merge_pr"),
            ("please merge PR #12", "github_merge_pr")):
        got = AG.owner_ask_nudge(words, "I'll scan the pull requests first.", shown)
        check(f"{words!r}: the right tool is named", tool in got, got)
        check(f"{words!r}: a question back is left alone",
              AG.owner_ask_nudge(words, "Which repository?", shown) == "")
        check(f"{words!r}: a refusal is left alone",
              AG.owner_ask_nudge(words, "I can't merge that.", shown) == "")
        check(f"{words!r}: a tool not shown is never named",
              AG.owner_ask_nudge(words, "Sure.", ["calculator"]) == "")
    for words in ("how do I create a github repo", "what does merge mean",
                  "create a note about my github repo idea",
                  "should I merge pull request 1"):
        got = AG.owner_ask_nudge(words, "Sure.", shown)
        check(f"{words!r}: not a request for either", got == "", got)


def t_field_test_2026_12_28_github():
    """Close, rename and merge got words and no card on the owner's PC, and the
    rename was offered as a rename of one of the owner's notes."""
    import jarvis_quick as Q
    shown = ["github_issue_state", "github_edit_pr", "github_merge_pr"]
    for words, tool in (
            ("close issue 2 on me/practice, it's called Old login bug", "github_issue_state"),
            ("rename pull request 4 on me/practice to Handle an empty list", "github_edit_pr"),
            ("merge pull request 4 on me/practice", "github_merge_pr")):
        got = AG.owner_ask_nudge(
            words, "I can't, I don't have access to that repository.", shown)
        check(f"{words!r}: a guessed lack of access still gets the call", tool in got, got)
    check("a rename of a pull request is not a note rename",
          Q._note_rename_move_asking("rename pull request 4 on me/practice to X") is None)
    check("a note rename still is one",
          Q._note_rename_move_asking("rename my note Ideas to Plans") is not None)


def t_field_test_2026_12_28_email_card():
    """"It's on a card for your approval" with no card and nothing sent."""
    import jarvis_claims as C
    for said in ("I've prepared the email. It's on a card for your approval.",
                 "The email is waiting for your approval on a card."):
        check(f"a card claim: {said!r}", C.card_claim(said))
    for said in ("Is it on a card?", "The ace of spades is on a card table."):
        check(f"not a claim: {said!r}", not C.card_claim(said))
    got = AG.card_claim_nudge("I've prepared the email. It's on a card for your approval.",
                              ["send_email"])
    check("the model is told to really call send_email", "send_email" in got, got)


if __name__ == "__main__":
    for fn in (t_field_test_2026_12_28_email_card,
               t_field_test_2026_12_28_github,
               t_the_owners_own_ask_gets_the_call_when_the_model_only_talks,
               t_a_claimed_card_asks_for_the_real_call,
               t_the_issue_proposal_wording_is_caught,
               t_every_variant_is_replaced, t_the_honest_line_is_said_once,
               t_false_positives_are_untouched, t_the_count_guards_hold,
               t_the_old_footer_family_still_works,
               t_the_live_sentence_is_replaced_on_the_streamed_turn,
               t_the_whole_body_reply_is_the_same_answer,
               t_two_claiming_sentences_leave_one_honest_line,
               t_an_honest_turn_is_untouched,
               t_the_gate_keeps_a_claim_when_a_card_was_really_raised,
               t_an_answered_card_is_not_said_to_be_waiting,
               t_field_test_2026_12_11_wording,
               t_a_denial_is_said_even_when_nothing_was_dropped,
               t_a_proposed_reminder_change_with_nothing_done,
               t_a_proposed_scan_is_a_card_claim):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
