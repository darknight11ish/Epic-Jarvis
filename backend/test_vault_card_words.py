"""The AI's note card shows the WORDS, not a count (the owner's ruling "1A 2A",
2026-11-30: the AI may help write notes; it shows the exact text before saving).

Until then `vault_write`'s card said only "Add 412 characters to X.md", so the
owner said yes to words nobody could see. Proven here against the real note
editor on a made-up vault and the real agent loop with a scripted model:

  1. create and append cards carry every new word; an edit card carries every
     line taken out and put in;
  2. while the owner's hidden lists hide words, only counts are shown;
  3. a change that cannot be made (a stale sha256, a missing note, a missing
     argument) is refused with NO card, and nothing is written;
  4. a change too long to show in full is refused with NO card, and the model
     is told to save it in parts;
  5. saying no writes nothing; saying yes writes exactly the words shown.

    python3 test_vault_card_words.py
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_agent.py", "jarvis_vault_tools.py", "jarvis_notes_edit.py")

TMP = Path(tempfile.mkdtemp(prefix="vaultcard_"))
VAULT = TMP / "vault"
(VAULT / ".obsidian").mkdir(parents=True)
os.environ["JARVIS_CONFIG_DIR"] = str(TMP / "config")
os.environ["JARVIS_VAULT_PATH"] = str(VAULT)

import jarvis_agent as AG  # noqa: E402
import jarvis_notes_edit as E  # noqa: E402
import jarvis_vault_tools as V  # noqa: E402
from test_agent import NoRealIO, FakeStream, scripted_post  # noqa: E402

AG._manner_now = lambda *a, **k: None
AG._record_chain = lambda steps: None
AG._publish_step = lambda step: None
E._vault = lambda: (VAULT, "")
E._protection = lambda: None
E._snapshot = lambda full, rel: {"ok": True}

HIDDEN = {"on": False}
E._hidden_lists = lambda: HIDDEN["on"]

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def reset(**notes):
    for child in list(VAULT.iterdir()):
        if child.name == ".obsidian":
            continue
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    E._reset_for_tests()
    HIDDEN["on"] = False
    for name, text in notes.items():
        (VAULT / f"{name}.md").write_bytes(text.encode("utf-8"))


def sha(name):
    return hashlib.sha256((VAULT / f"{name}.md").read_bytes()).hexdigest()


class Verdict:
    def __init__(self, allowed):
        self.allowed = allowed
        self.tier = "ask"
        self.reason = "approved" if allowed else "denied"
        self.outcome = "approved" if allowed else "denied"
        self.request_id = None


def turn(args, *, allowed):
    """One real agent turn: the model asks for vault_write(args)."""
    post, calls = scripted_post([
        {"choices": [{"message": {"role": "assistant", "tool_calls": [
            {"id": "1", "function": {"name": "vault_write",
                                     "arguments": json.dumps(args)}}]}}]},
        {"choices": [{"message": {"role": "assistant", "content": "ok"}}]},
    ])
    cards = []

    def checker(action, detail, prompt):
        cards.append((action, detail, prompt))
        return Verdict(allowed)

    with NoRealIO():
        AG.run_local_turn(
            [{"role": "user", "content": "make me a note", "provenance": "typed"}],
            "qwen3:8b", ollama_url="http://127.0.0.1:11434",
            stream_out=lambda b: None, post=post, gate_check=checker,
            enabled_tools=["vault_read", "vault_write"],
            open_stream=lambda url, payload: FakeStream([b'{"done":true}\n']))
    msg = calls[1]["messages"][-1]
    result = json.loads(msg["content"]) if msg.get("role") == "tool" else {}
    return cards, result


BODY = "# Camping\n\n- [ ] tent\n- [ ] stove\n- [ ] headlamp"


def t_create_card_shows_every_word():
    reset()
    cards, _ = turn({"op": "create", "path": "Camping.md", "text": BODY}, allowed=False)
    check("one card is raised", len(cards) == 1, repr(cards))
    text = cards[0][1].get("text", "") if cards else ""
    check("the card names the note", "Create the note Camping.md with these words" in text, text)
    check("the card carries every new line",
          all(line in text for line in BODY.splitlines()), text)
    check("the card marks where the words end", V.WORDS_END in text, text)
    check("saying no writes nothing", not (VAULT / "Camping.md").exists())


def t_create_approved_writes_exactly_those_words():
    reset()
    turn({"op": "create", "path": "Camping.md", "text": BODY}, allowed=True)
    path = VAULT / "Camping.md"
    check("saying yes writes the note", path.exists())
    check("the saved words are the shown words",
          path.exists() and path.read_text(encoding="utf-8").rstrip("\n") == BODY)


def t_append_card_shows_the_added_words():
    reset(Trip="# Trip\n\nfirst\n")
    cards, _ = turn({"op": "append", "path": "Trip.md", "text": "- pack socks",
                     "expected_sha256": sha("Trip")}, allowed=False)
    text = cards[0][1].get("text", "") if cards else ""
    check("append card shows the words", "Add these words to the end of Trip.md" in text
          and "- pack socks" in text, text)


def t_edit_card_shows_what_goes_and_what_comes():
    old = "# Plan\n\nkeep me\ndrop me\nalso keep\n"
    reset(Plan=old)
    new = "# Plan\n\nkeep me\nnew line\nalso keep\n"
    cards, _ = turn({"op": "edit", "path": "Plan.md", "text": new,
                     "expected_sha256": sha("Plan")}, allowed=False)
    text = cards[0][1].get("text", "") if cards else ""
    check("edit card shows the removed line", "- drop me" in text, text)
    check("edit card shows the new line", "+ new line" in text, text)
    check("edit card does not repeat unchanged lines", "keep me" not in text, text)
    check("saying no leaves the note alone",
          (VAULT / "Plan.md").read_text(encoding="utf-8") == old)


def t_a_long_note_with_a_small_edit_still_fits():
    old = "".join(f"line number {i}\n" for i in range(1000))
    reset(Long=old)
    new = old.replace("line number 500\n", "line five hundred\n")
    cards, _ = turn({"op": "edit", "path": "Long.md", "text": new,
                     "expected_sha256": sha("Long")}, allowed=False)
    text = cards[0][1].get("text", "") if cards else ""
    check("only the changed line is on the card",
          "+ line five hundred" in text and "line number 499" not in text, text[:200])


def t_hidden_lists_show_counts_only():
    reset(Secret="# S\n\nold private words\n")
    HIDDEN["on"] = True
    for args in ({"op": "create", "path": "New.md", "text": "very private words"},
                 {"op": "append", "path": "Secret.md", "text": "very private words",
                  "expected_sha256": sha("Secret")},
                 {"op": "edit", "path": "Secret.md", "text": "# S\n\nvery private words\n",
                  "expected_sha256": sha("Secret")}):
        E._reset_for_tests()
        cards, _ = turn(args, allowed=False)
        text = cards[0][1].get("text", "") if cards else ""
        check(f"hidden {args['op']} card shows no words",
              "private words" not in text and "not shown because your lists are hidden" in text,
              text)


def t_no_card_for_a_change_that_cannot_be_made():
    reset(Plan="# Plan\n")
    for label, args in (
            ("a stale sha256", {"op": "edit", "path": "Plan.md", "text": "x",
                                "expected_sha256": "0" * 64}),
            ("a missing note", {"op": "edit", "path": "Nope.md", "text": "x",
                                "expected_sha256": "0" * 64}),
            ("a missing sha256", {"op": "append", "path": "Plan.md", "text": "x"}),
            ("no change", {"op": "edit", "path": "Plan.md", "text": "# Plan\n",
                           "expected_sha256": sha("Plan")})):
        cards, result = turn(args, allowed=True)
        check(f"{label}: no card", cards == [], repr(cards))
        check(f"{label}: the model is told nobody was asked",
              result.get("ok") is False and "nobody was asked" in str(result.get("error")),
              repr(result))
    check("the note is untouched", (VAULT / "Plan.md").read_text(encoding="utf-8") == "# Plan\n")


def t_a_change_too_long_to_show_is_refused_before_any_card():
    reset()
    cards, result = turn({"op": "create", "path": "Big.md", "text": "word " * 1500},
                         allowed=True)
    check("no card", cards == [], repr(cards)[:200])
    check("the model is told to save it in parts",
          "save it in parts" in str(result.get("error")), repr(result))
    check("nothing written", not (VAULT / "Big.md").exists())


def t_one_line_operations_keep_their_own_words():
    reset(Old="# Old\n")
    cards, _ = turn({"op": "rename", "path": "Old.md", "title": "New name"}, allowed=False)
    text = cards[0][1].get("text", "") if cards else ""
    check("rename card still says what moves", "Rename Old.md to New name." in text, text)


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            try:
                fn()
            except Exception as exc:  # noqa: BLE001
                FAILED.append(name)
                print(f"FAIL  {name}: {type(exc).__name__}: {exc}")
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    shutil.rmtree(TMP, ignore_errors=True)
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        sys.exit(1)


if __name__ == "__main__":
    main()
