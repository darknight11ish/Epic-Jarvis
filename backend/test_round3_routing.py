#!/usr/bin/env python3
"""Field test round 3 (2026-12-24): a quiz answer set a reminder, "add a comment to
issue 4" was read as a note, wrong "that switch is off" answers, the real reason a
website cannot be filled in, and an internal quiz error code shown to the owner."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# Never the owner's real settings or change journal, even when run directly.
_HOME = tempfile.mkdtemp()
for _key in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR", "OPENJARVIS_HOME", "JARVIS_HOME",
             "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
    os.environ[_key] = _HOME

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from _where import require_shipped  # noqa: E402
require_shipped("jarvis_quick.py", "jarvis_agent.py", "jarvis_quiz_tool.py")

import jarvis_agent as AG  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_quiz_tool as QT  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class FakeQuiz:
    """jarvis_quiz, without a model: two questions, every answer 'got it'."""

    def __init__(self):
        self.answers = []

    def view(self):
        done = len(self.answers)
        qs = [{"n": n, "prompt": p, "mark": {"level": "got_it"} if n <= done else None}
              for n, p in ((1, "How many planets come before Mars?"),
                           (2, "Which planet is red?"))]
        return {"id": "q1", "questions": qs, "answered": done}

    def show(self, qid):
        return self.view()

    def answer(self, qid, body):
        self.answers.append(body["answer"])
        return {"mark": {"level": "got_it", "comment": "Right."}, "quiz": self.view()}

    def finish(self, qid):
        return {"counts": {"got_it": len(self.answers)}, "again": []}


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    sched = S.Scheduler(tmp / "jobs.db")

    def ask(text, before=()):
        msgs = list(before) + [{"role": "user", "content": text}]
        r = Q.answer(text, sched=sched, conversation="c1", peer="127.0.0.1", local=True,
                     messages=msgs)
        return (r.intent, r.reply) if r else ("model", "")

    def jobs():
        return len(sched.list()) if hasattr(sched, "list") else 0

    def said(words):
        return [{"role": "user", "content": "quiz me"}, {"role": "assistant", "content": words}]

    # --- a number that answers a question is never a reminder ---------------
    for words in ("7", "seven", "12", "7."):
        got = Q.match(words, said="How many planets come before Mars?")
        check(f"{words!r} after a question sets no reminder", got is None, got)
    got = Q.match("7", said="**Question 1:** Name the sum of 3 and 4.")
    check("a quiz question without a question mark counts too", got is None, got)
    got = Q.match("7")
    check("out of nowhere a bare number is still a time",
          got is not None and got.name == "reminder_set", got)
    for words in ("at 7", "7pm", "7:30", "tomorrow at 7", "in 10 minutes"):
        got = Q.match(words)
        check(f"{words!r} still sets one", got is not None and got.name in ("reminder_set", "timer_set"), got)
    got = ask("7", [{"role": "assistant", "content": "What time should I remind you?"}])
    check("a bare number answers a question about the time", got[0] == "reminder_set", got)

    # --- an open quiz grades the answer --------------------------------------
    fake = FakeQuiz()
    QT.QUIZ = fake
    QT._STATE.update(qid="q1", rid=None)
    q1 = said("Here is a quiz on your text. 2 questions. Question 1: How many planets come before Mars?")
    got = ask("7", q1)
    check("a number answer is graded by the quiz", got[0] == "quiz_answer" and fake.answers == ["7"]
          and "Question 2" in got[1], (got, fake.answers))
    q2 = said("Got it. Right. Question 2 of 2: Which planet is red?")
    got = ask("what time is it?", q2)
    check("a real command still runs during a quiz", got[0] != "quiz_answer" and len(fake.answers) == 1, got)
    got = ask("what does red mean?", q2)
    check("a question about the question goes to the model", got[0] == "model" and len(fake.answers) == 1, got)
    got = ask("Mars", [{"role": "assistant", "content": "Here are your reminders."}])
    check("words in another chat are not graded", len(fake.answers) == 1, got)
    got = ask("Mars", q2)
    check("a word answer is graded", got[0] == "quiz_answer" and fake.answers == ["7", "Mars"], got)
    QT.QUIZ = None
    QT._STATE.update(qid=None, rid=None)

    # --- a quiz the model is asking itself -----------------------------------
    got = ask("7", said("**Question 1:** What is 3 plus 4?"))
    check("an answer to the model's own quiz goes to the model", got[0] == "model", got)

    # --- a GitHub comment is not a note --------------------------------------
    real = Q._find_note
    Q._find_note = lambda name, *a, **k: ("Private & Shared/Github.md", None, "Github")
    try:
        for words in ("add a comment to issue 4 in darknight11ish/jarvis-coding-field-test",
                      "add a comment saying hi to the github issue 4",
                      "add a comment to the issue number 4 on github: hi"):
            got = Q.match(words)
            check(f"not a note: {words!r}", got is None or not got.name.startswith("note_"), got)
        got = Q.match("turn on the github comment tool")
        check("the tool's own switch is still read", got is not None, got)
        got = Q.match("add to my Github note: ask about issue 4")
        check("a sentence that says note still writes the note", got is not None
              and got.name.startswith("note_"), got)
    finally:
        Q._find_note = real

    everything = set(AG.TOOLS)
    kept = AG._github_comment_tools("add a comment to issue 4 in me/repo: hi", everything)
    check("note writers are not offered for a GitHub comment",
          "vault_write" not in kept and "append_obsidian_daily" not in kept
          and "github_comment" in kept, sorted(everything - kept))
    check("other turns keep them", AG._github_comment_tools("add milk to my note", everything) == everything)

    # --- the real reason a website cannot be filled in -----------------------
    AG._second_card_lane = lambda name: None
    AG._headless_offered = lambda: False
    raw = {"web_search", "browser_control"}
    hint = AG._off_tool_hint("fill in the form", enabled=set(AG.offered_tools(raw)), raw=raw)
    check("browser on but not set up: the model is told why",
          "headless" in hint and "not set up" in hint, hint)
    hint = AG._off_tool_hint("book a haircut at the school for next Wednesday at 2pm",
                             enabled={"web_search"}, raw={"web_search"})
    check("browser off: the model is told that", "Browser control" in hint and "switched off" in hint, hint)
    check("an ordinary question gets no hint",
          "Browser" not in AG._off_tool_hint("how do I book a flight?", enabled={"web_search"},
                                             raw={"web_search"}))

    # --- a wrong "that is off" claim is corrected ----------------------------
    lines = AG._wrong_off_lines("The GitHub comment tool must first be turned on.",
                                "use the github comment tool on issue 4", {"github_comment"})
    check("a tool that is on is said to be on", lines and "is switched on" in lines[0], lines)
    check("no line when the tool really is off",
          not AG._wrong_off_lines("The GitHub comment tool must first be turned on.",
                                  "comment on issue 4", set()))
    AG._form_after_search_on = lambda: True
    lines = AG._wrong_off_lines(
        "The \"Fill in a form after a web search\" switch is not turned on.",
        "fill in the form", {"web_search"})
    check("the forms switch that is on is said to be on",
          lines and "Fill in a form after a web search" in lines[0], lines)

    # --- no internal codes ----------------------------------------------------
    line = AG.tool_failure_line("quiz_me", QT._quiz_error(type("E", (Exception,), {"code": "text_too_short"})()))
    check("the failure line has words, not a code",
          "text_too_short" not in line and "too short" in line, line)

    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
