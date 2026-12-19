"""test_pr_worker_chat.py - the PR worker's chat lanes: status and priority.

    python -B backend/test_pr_worker_chat.py

The chat follow-up to PR #2192 (2026-12-18). No pytest, no network, no model:
`jarvis_quick` is the real matcher/answerer and `jarvis_pr_worker` is the real
worker module, with its settings file a throwaway TOML under this suite's temp
folder. No gate exists in this path: the test replaces the worker's gate and
`request_enabled` with guards that raise if a priority command ever tries to
raise an approval card.

WHAT IS PROVEN HERE:
  * `_pr_worker_status_intent` is CASE-INSENSITIVE: "What is the PR worker
    doing right now?" reaches pr_worker_status directly and through Q.match.
  * "what is the pr worker waiting on?" and "what's the PR worker waiting on?"
    reach pr_worker_status (shape status), as does "... working on?"; the old
    blanket `on|off` ending guard used to swallow those and Q.match returned
    None, handing the sentence to the model / scan cards. The real answer
    names the wait ("Waiting on: backend-windows for #2162 (12 min)"). A
    question naming one PR ("... working on #2162?") and "is the pull request
    worker on?" keep their old lanes.
  * The cardless priority command parses ONLY PR numbers, in the order written:
    "prioritise #2162, #2165", "prioritize PR 2162 ahead of 2165", "put #2162
    before #2165", "prioritize the pr worker #2165 then #2162", "pr worker
    priority: 2162, 2165" -> `pr_worker_priority` action set.
  * "clear the pr worker priority" and "reset the pr worker's priority order"
    -> action clear.
  * "what is the pr worker priority?", "what's the PR worker priority order?",
    "show the pr worker priority", "pr worker priority" and "where does the pr
    worker go first?" -> the existing READ-ONLY, private-chat-safe
    `pr_worker_status` lane with shape "priority"; the reply is the saved order
    from `get_priority()`, not the full record.
  * Conservative: "prioritize #2162" (one number, no PR/worker/github-queue
    context), "prioritize the todo #2162", "prioritise my tasks", "clear the
    priority", "put the pr worker on hold" and how-to/advice questions stay
    with the model; with the context present ("prioritize PR 2162", "for the pr
    worker") a single number works.
  * Set, clear and list go through the chat answerer end to end: the settings
    file really gains `priority = [2162, 2165]`, re-ordering replaces it,
    clearing writes `[]`, the list reads it back, and NO approval card is
    raised (the gate guards above are never reached; `_PENDING` stays empty;
    the write intent is not in READ_ONLY_INTENTS).
  * Refusals: no numbers says so and writes nothing; a missing settings file
    and an unreadable one return the worker's own plain SwitchRefused sentence
    and leave the file alone.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import tomllib
import traceback
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py", "jarvis_pr_worker.py")

_BASE = Path(tempfile.gettempdir()) / "jarvis-pr-worker-chat-suite"
os.makedirs(_BASE, exist_ok=True)
_WORK = Path(tempfile.mkdtemp(dir=str(_BASE), prefix="run-"))
os.environ["JARVIS_PR_WORKER_DIR"] = str(_WORK / "state")

import jarvis_pr_worker as W  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []


def check(label, ok, detail=""):
    if ok:
        PASSED.append(label)
        print(f"  ok   {label}")
    else:
        FAILED.append(label)
        print(f"  FAIL {label} {detail}")


#: The throwaway settings file the fake framework reads and `set_priority`
#: writes. `set_priority` calls `framework_path()` -> `_fw().config_path()`.
_CONFIG = {"path": None}
#: Any attempt by a priority command to reach the approval gate lands here.
_CARD_ATTEMPTS: list = []


class FakeFW:
    """The worker's `jarvis_framework` stand-in, reading the temp TOML."""

    @staticmethod
    def load_framework():
        return tomllib.loads(Path(_CONFIG["path"]).read_text(encoding="utf-8"))

    @staticmethod
    def config_path():
        return str(_CONFIG["path"])

    @staticmethod
    def reload_framework():
        return None


def fresh_settings(name="jarvis-framework.toml"):
    path = _WORK / name
    path.write_text("[pr_worker]\nenabled = false\n", encoding="utf-8")
    return path


@contextmanager
def worker_settings(path):
    """The worker reads/writes `path`, and any attempt to raise a card explodes."""
    _CONFIG["path"] = str(path)
    real_fw, real_gate, real_request = W._fw, W._gate, W.request_enabled

    def no_card(*_a, **_k):
        _CARD_ATTEMPTS.append("card")
        raise AssertionError("a priority command must not raise an approval card")

    W._fw = lambda: FakeFW
    W._gate = no_card
    W.request_enabled = no_card
    try:
        yield path
    finally:
        W._fw = real_fw
        W._gate = real_gate
        W.request_enabled = real_request


def say(text, **kw):
    return Q.answer_turn({"messages": [{"role": "user", "content": text,
                                        "provenance": "typed"}]}, **kw)


def reply_of(out) -> str:
    return str(getattr(out, "reply", "") or "")


def intent_of(out) -> str:
    return str(getattr(out, "intent", "") or "")


# ==========================================================================

def t_status_intent_is_case_insensitive():
    for phrase in ("What is the PR worker doing right now?",
                   "WHAT IS THE PR WORKER DOING RIGHT NOW?",
                   "What is the Pull Request worker doing right now?",
                   "What's the PR worker doing?"):
        got = Q._pr_worker_status_intent(phrase)
        check(f"{phrase!r} reaches _pr_worker_status_intent directly",
              got is not None and got.name == "pr_worker_status"
              and got.f.get("shape") == "status", str(got))
    for phrase in ("What is the PR worker doing right now?",
                   "What is the PR worker doing?",
                   "WHAT IS THE PR WORKER DOING RIGHT NOW?"):
        got = Q.match(phrase)
        check(f"{phrase!r} reaches pr_worker_status through Q.match",
              got is not None and got.name == "pr_worker_status"
              and got.f.get("shape") == "status", str(got))


def t_waiting_on_questions_reach_status_not_the_model():
    for phrase in ("what is the pr worker waiting on?",
                   "what's the PR worker waiting on?",
                   "What is the PR worker waiting on right now?",
                   "what is the pull request worker working on?",
                   "What's the pull request worker working on?"):
        got = Q.match(phrase)
        check(f"{phrase!r} reaches pr_worker_status, not a scan/card lane",
              got is not None and got.name == "pr_worker_status"
              and got.f.get("shape") == "status", str(got))
    real_status = W.status
    try:
        W.status = lambda: {
            "enabled": True, "running": False, "finished_at": 1797612843.0,
            "counts": {"running": 1},
            "waiting_on": [{"number": 2162, "word": "running",
                            "checks": ["backend-windows"], "minutes": 12,
                            "overrun": False}],
            "doing": "watching 1 running pull request",
            "watch": {"numbers": [2162], "interval_seconds": 60},
            "interval_minutes": 20, "rows": []}
        out = say("what is the pr worker waiting on?")
        reply = reply_of(out)
        check("... the real answer is the worker status, naming the wait",
              intent_of(out) == "pr_worker_status"
              and "Waiting on:" in reply
              and "backend-windows for #2162 (12 min)" in reply
              and "scan" not in reply.lower() and "approval" not in reply.lower(),
              reply)
    finally:
        W.status = real_status


def t_status_questions_keep_their_old_guards():
    state = Q.match("is the pull request worker on?")
    check("the is-it-on question keeps its setting-state lane",
          state is not None and state.name == "feature_state_setting", str(state))
    check("a question naming one PR is still not worker-wide status",
          Q.match("what did the PR worker do with #2041?") is None
          and Q.match("is the PR worker working on #2162?") is None,
          (Q.match("what did the PR worker do with #2041?"),
           Q.match("is the PR worker working on #2162?")))
    for phrase in ("turn the pull request worker off", "turn on the pull request worker",
                   "stop the pull request worker", "start the pull request worker"):
        got = Q.match(phrase)
        check(f"{phrase!r} keeps its switch lane",
              got is not None and got.name == "settings_bool"
              and got.f.get("key") == "pr_worker", str(got))


def t_priority_command_parses_only_pr_numbers_in_written_order():
    cases = (
        ("prioritise #2162, #2165", ["2162", "2165"]),
        ("prioritize PR 2162 ahead of 2165", ["2162", "2165"]),
        ("put #2162 before #2165", ["2162", "2165"]),
        ("prioritize the pr worker #2165 then #2162", ["2165", "2162"]),
        ("move #2165 ahead of #2162 for the pr worker", ["2165", "2162"]),
        ("prioritise the pull request worker: #2162, #2165", ["2162", "2165"]),
        ("prioritize pull request 2162 ahead of 2165", ["2162", "2165"]),
        ("put #2162 before #2165 for the pr worker", ["2162", "2165"]),
        ("pr worker priority: 2162, 2165", ["2162", "2165"]),
        ("set the pr worker priority to #2162 then #2165", ["2162", "2165"]),
        ("prioritise 2162, 2165", ["2162", "2165"]),
    )
    for phrase, want in cases:
        got = Q.match(phrase)
        check(f"{phrase!r} -> set {want}",
              got is not None and got.name == "pr_worker_priority"
              and got.f.get("action") == "set"
              and got.f.get("numbers") == want, str(got))
    got = Q.match("prioritise the pr worker #2162 and #2165, not the docs 42")
    check("... only PR numbers are parsed: words and a quantity are not",
          got is not None and got.name == "pr_worker_priority"
          and got.f.get("numbers") == ["2162", "2165"], str(got))
    for phrase in ("clear the pr worker priority",
                   "reset the pr worker's priority order",
                   "Clear the PR worker priority."):
        got = Q.match(phrase)
        check(f"{phrase!r} -> clear",
              got is not None and got.name == "pr_worker_priority"
              and got.f.get("action") == "clear" and "numbers" not in got.f,
              str(got))


def t_priority_list_is_the_read_only_status_lane():
    for phrase in ("what is the pr worker priority?",
                   "what's the PR worker priority order?",
                   "show the pr worker priority",
                   "list the pull request worker priority order",
                   "pr worker priority",
                   "what are the pr worker priorities?",
                   "where does the pr worker go first?"):
        got = Q.match(phrase)
        check(f"{phrase!r} -> the read-only priority list",
              got is not None and got.name == "pr_worker_status"
              and got.f.get("shape") == "priority", str(got))
    check("... that lane is already read-only and private-chat safe",
          "pr_worker_status" in Q.READ_ONLY_INTENTS
          and "pr_worker_status" in Q._PRIVATE_DETERMINISTIC_READS)
    check("... and the write command is NOT marked read-only (it changes a file)",
          "pr_worker_priority" not in Q.READ_ONLY_INTENTS
          and "pr_worker_priority" not in Q._PRIVATE_DETERMINISTIC_READS)


def t_bare_prioritize_without_context_is_not_hijacked():
    for phrase in ("prioritize #2162", "prioritize the todo #2162",
                   "prioritise my tasks", "clear the priority",
                   "put the pr worker on hold"):
        check(f"{phrase!r} stays with the model (not a priority command)",
              Q.match(phrase) is None, str(Q.match(phrase)))
    # A how-to or advice question, or a question about ONE PR, keeps its old
    # lane (model, the status answer, or the GitHub read) - it is never turned
    # into a refused priority command.
    for phrase in ("how do I change the pr worker priority?",
                   "what should the pr worker prioritize?",
                   "what is the pr priority for #2162?"):
        got = Q.match(phrase)
        check(f"{phrase!r} is not a priority command",
              got is None or got.name != "pr_worker_priority", str(got))
    for phrase in ("prioritize PR 2162", "prioritize pull request 2162",
                   "prioritize the pr worker #2162",
                   "put #2162 first for the pr worker"):
        got = Q.match(phrase)
        check(f"{phrase!r} is claimed once the PR/worker context is present",
              got is not None and got.name == "pr_worker_priority"
              and got.f.get("numbers") == ["2162"], str(got))


def t_priority_set_list_clear_through_chat_with_no_card():
    path = fresh_settings()
    with worker_settings(path):
        out = say("prioritise #2162, #2165")
        reply = reply_of(out)
        text = path.read_text(encoding="utf-8")
        doc = tomllib.loads(text)
        check("chat set writes the priority list and names the new order",
              intent_of(out) == "pr_worker_priority"
              and doc["pr_worker"]["priority"] == [2162, 2165]
              and "#2162, then #2165" in reply
              and "Priority order set" in reply, (reply, text))
        check("... keeping the rest of the settings file",
              "enabled = false" in text)
        out = say("what is the pr worker priority?")
        reply = reply_of(out)
        check("chat list reads that saved order back, and not the whole record",
              intent_of(out) == "pr_worker_status"
              and "#2162, then #2165" in reply
              and "Last look" not in reply and "Priority order for" in reply, reply)
        out = say("prioritize PR 2165 ahead of 2162")
        reply = reply_of(out)
        check("re-ordering replaces the list with the new order",
              tomllib.loads(path.read_text(encoding="utf-8"))["pr_worker"]["priority"]
              == [2165, 2162] and "#2165, then #2162" in reply, reply)
        out = say("clear the pr worker priority")
        reply = reply_of(out)
        doc = tomllib.loads(path.read_text(encoding="utf-8"))
        check("chat clear writes an empty list and says so",
              doc["pr_worker"].get("priority") == []
              and intent_of(out) == "pr_worker_priority"
              and "Cleared the pull request worker's priority order" in reply,
              (reply, doc))
        out = say("what is the pr worker priority?")
        reply = reply_of(out)
        check("... and the list says no order is set",
              intent_of(out) == "pr_worker_status"
              and "No priority order is set for the pull request worker" in reply,
              reply)
        out = say("pr worker priority: 2162")
        reply = reply_of(out)
        check("a single PR with the worker in context sets just that one",
              tomllib.loads(path.read_text(encoding="utf-8"))["pr_worker"]["priority"]
              == [2162] and "#2162" in reply, reply)
        check("no approval card was raised or queued while setting, listing or clearing",
              not getattr(W, "_PENDING", {}) and _CARD_ATTEMPTS == [],
              (getattr(W, "_PENDING", {}), _CARD_ATTEMPTS))
        check("... and no card was withdrawn or recorded as last",
              not getattr(W, "_WITHDRAWN", set()) and not getattr(W, "_LAST", {}))


def t_priority_command_refuses_no_numbers_and_bad_settings():
    path = fresh_settings()
    with worker_settings(path):
        before = path.read_text(encoding="utf-8")
        for phrase in ("set the pr worker priority", "prioritise the pr worker",
                       "prioritize the pr worker"):
            got = Q.match(phrase)
            check(f"{phrase!r} is our command, so it can refuse instead of the model",
                  got is not None and got.name == "pr_worker_priority"
                  and got.f.get("numbers") == [], str(got))
            out = say(phrase)
            reply = reply_of(out)
            check(f"... it refuses clearly and writes nothing ({phrase!r})",
                  intent_of(out) == "pr_worker_priority"
                  and "could not find a pull request number" in reply
                  and "not changed" in reply
                  and path.read_text(encoding="utf-8") == before, reply)
        real_path = _CONFIG["path"]
        try:
            missing = _WORK / "missing-framework.toml"
            _CONFIG["path"] = str(missing)
            out = say("clear the pr worker priority")
            reply = reply_of(out)
            check("a missing settings file is refused in plain words, nothing written",
                  intent_of(out) == "pr_worker_priority"
                  and "could not find your settings file" in reply
                  and "not changed" in reply and not missing.exists(), reply)
            bad = _WORK / "broken-framework.toml"
            bad.write_bytes(b"\xff\xfe[pr_worker]\n")
            _CONFIG["path"] = str(bad)
            out = say("prioritise the pr worker #2162")
            reply = reply_of(out)
            check("an unreadable settings file is refused, the file is untouched",
                  intent_of(out) == "pr_worker_priority"
                  and "could not be read" in reply and "not changed" in reply
                  and bad.read_bytes() == b"\xff\xfe[pr_worker]\n", reply)
        finally:
            _CONFIG["path"] = real_path


# ==========================================================================

def main() -> int:
    tests = [(n, f) for n, f in list(globals().items())
             if n.startswith("t_") and callable(f)]
    for name, fn in tests:
        print(f"--- {name} ---")
        try:
            fn()
        except Exception as exc:                    # pragma: no cover
            traceback.print_exc()
            check(f"{name} ran without crashing", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    print(f"      ({len(tests)} t_ function(s) were found by name and run)")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
    shutil.rmtree(_WORK, ignore_errors=True)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
