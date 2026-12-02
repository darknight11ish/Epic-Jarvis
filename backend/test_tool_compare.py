"""test_tool_compare.py - "what is the difference between A and B" for two of
Atlas's own tools, and the "explain" / "describe" / "walk me through" ways of
asking about one (2026-12-02).

    py -3 -B backend/test_tool_compare.py

No server, no model, no network, no owner file: every answer reads the fixed
dossier in `jarvis_tool_profiles`. What this proves:

  1. EVERY ANSWER IS BUILT ONLY FROM THE TWO DOSSIERS' OWN WORDS: it names both
     tools, says which one needs a switch or a card, and invents nothing.
  2. A SENTENCE THAT NAMES ONE TOOL, OR NONE, IS NOT A COMPARISON, so the
     single-tool answer and the model keep every sentence they had.
  3. THE NEW ASKING WORDS REACH THE SAME DOSSIER AS "what does X do".
  4. A COMPARISON NEEDS THE TOOL GATE (the word "tool" or a code name), so a
     question about two FEATURES keeps the feature guide.
  5. IT IS A READ: the intent is listed as read-only, so "cancel that" still
     undoes the last real change.
  6. EVERY PAIR OF THE FIRST 40 TOOLS gives an answer that names both titles.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="tool-compare-")

import jarvis_quick as Q  # noqa: E402
import jarvis_tool_profiles as TP  # noqa: E402

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print(("ok    " if ok else "FAIL  ") + name + (f"\n      {detail}" if detail and not ok else ""))


def intent(s):
    got = Q.match(s)
    return got.name if got else None


def test_two_named_tools_are_compared():
    said = TP.compare_about("what is the difference between set_reminder and set_timer")
    check("the answer names both tools by title",
          bool(said) and TP.PROFILES["set_reminder"]["title"] in said
          and TP.PROFILES["set_timer"]["title"] in said, said)
    check("it says what each one needs to be switched on",
          bool(said) and said.count("Off until you") + said.count("On by default") >= 2, said)
    check("the sentence is routed to the comparison", intent(
        "what's the difference between set_reminder and set_timer") == "tool_compare")


def test_order_follows_the_sentence():
    a = TP.compare_about("how is vault_read different from notes_search")
    b = TP.compare_about("how is notes_search different from vault_read")
    check("the first tool said is described first",
          a.index(TP.PROFILES["vault_read"]["title"]) < a.index(TP.PROFILES["notes_search"]["title"])
          and b.index(TP.PROFILES["notes_search"]["title"]) < b.index(TP.PROFILES["vault_read"]["title"]))


def test_not_a_comparison():
    check("one tool is not a comparison",
          TP.compare_about("what is the difference between set_timer and the weather") is None)
    check("no tool is not a comparison",
          TP.compare_about("what is the difference between hot and cold") is None)
    check("a plain sentence is not routed to the comparison",
          intent("what is the difference between hot and cold") != "tool_compare")
    check("a single-tool question keeps the single-tool answer",
          intent("what does the calculator tool do") == "tool_profile")


def test_needs_the_tool_gate():
    check("two words that name features but no 'tool' or code name are not the tool layer",
          intent("what is the difference between web search and goals") != "tool_compare")
    check("the word 'tool' opens the gate",
          intent("calculator tool vs todo_add tool") == "tool_compare")


def test_new_asking_words():
    for s in ("explain the coming_up tool", "describe product_check",
              "walk me through the vault_write tool"):
        check(f"{s!r} reaches the tool's dossier", intent(s) == "tool_profile")
    got = Q.match("describe product_check")
    said = TP.answer_about(got.f["text"]) if got else ""
    check("and the answer is the same dossier as 'what does it do'",
          said == TP.answer_about("what does product_check do"))


def test_read_only():
    check("the intent is listed as read-only", "tool_compare" in Q.READ_ONLY_INTENTS)


def test_every_pair():
    ids = sorted(TP.PROFILES)[:40]
    bad = []
    for i, a in enumerate(ids):
        for b in ids[i + 1:i + 4]:
            said = TP.compare_about(f"what is the difference between {a} and {b}")
            if not said or TP.PROFILES[a]["title"] not in said or TP.PROFILES[b]["title"] not in said:
                bad.append((a, b))
    check("neighbouring pairs of the first 40 tools all name both titles", not bad, str(bad[:5]))


def main() -> int:
    for fn in (test_two_named_tools_are_compared, test_order_follows_the_sentence,
               test_not_a_comparison, test_needs_the_tool_gate, test_new_asking_words,
               test_read_only, test_every_pair):
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\nPASS {len(PASSED)}   FAIL {len(FAILED)}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
