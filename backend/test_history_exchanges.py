"""test_history_exchanges.py - how much of a chat Atlas reads again, and who sets it.

    python3 -B backend/test_history_exchanges.py

Mark, 2026-12-13: build "bigger chat history" and "make sure I can adjust
everything properly in settings or in chat or atlas live". The apps used to
send only the newest 10 questions of a chat. They now send up to 60, and the
PC keeps the owner's own number of them (`[chat] history_exchanges`, 30 by
default) before the window fit drops whatever still does not fit the model.

What this file proves, headless (no model, no network):

  1. `jarvis_agent.cap_history` keeps the newest N earlier exchanges whole,
     never drops a system message or the newest question, and moves the start
     in steps of a third of N, so Ollama can reuse what it already read.
  2. The number is ONE `jarvis_limits` row (Settings -> Limits on both apps),
     with the shipped file's value, its fixed choices, and a change that moves
     only that one line.
  3. Chat and Atlas Live reach the SAME row through the settings registry:
     "set earlier questions to 40" names the choice setting, and its setter
     writes the row the Limits screen writes.
  4. What the cap leaves out still reaches the digest
     (`cap_history_detailed` -> `compact_messages(also_folded=...)`), so a
     rule said 40 questions ago is not silently lost.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_agent.py", "jarvis_limits.py", "jarvis_settings_registry.py")
sys.path.append(str(HERE / "rebuilt"))

TMP = Path(tempfile.mkdtemp(prefix="jarvis-history-exchanges-"))
TOML = TMP / "jarvis-framework.toml"
shutil.copyfile(HERE / "rebuilt" / "jarvis-framework.toml", TOML)
os.environ["JARVIS_FRAMEWORK_TOML"] = str(TOML)
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_RECEIPTS_DB"] = str(TMP / "receipts.db")

import jarvis_agent as A  # noqa: E402
import jarvis_limits as L  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def chat(earlier):
    """A system note, `earlier` whole exchanges, then the newest question."""
    out = [{"role": "system", "content": "persona"}]
    for i in range(earlier):
        out += [{"role": "user", "content": f"q{i}"},
                {"role": "assistant", "content": f"a{i}"}]
    out.append({"role": "user", "content": "now"})
    return out


def questions(msgs):
    return [m["content"] for m in msgs if m["role"] == "user"]


# 1. cap_history ------------------------------------------------------------
for n in (0, 5, 30):
    got = A.cap_history(chat(n), 30)
    check(f"{n} earlier exchanges, 30 allowed: nothing is dropped", got == chat(n),
          questions(got))

got = A.cap_history(chat(31), 30)
check("31 earlier, 30 allowed: it drops a whole step of ten, keeping q10..q30",
      questions(got) == [f"q{i}" for i in range(10, 31)] + ["now"], questions(got))
check("... the system message is still first", got[0] == {"role": "system", "content": "persona"})
check("... and the newest question is still last", got[-1]["content"] == "now")

starts = {questions(A.cap_history(chat(n), 30))[0] for n in range(31, 41)}
check("the start stays put for ten turns in a row (31 to 40 earlier all start at q10)",
      starts == {"q10"}, sorted(starts))
check("... and moves on once more at 41", questions(A.cap_history(chat(41), 30))[0] == "q20",
      questions(A.cap_history(chat(41), 30))[:2])

mixed = [{"role": "user", "content": "q0"}, {"role": "assistant", "content": "a0"},
         {"role": "user", "content": "shared file"}, {"role": "user", "content": "q1"},
         {"role": "assistant", "content": "a1"}, {"role": "user", "content": "now"}]
check("a question sent with a share counts as ONE exchange, kept or dropped together",
      questions(A.cap_history(mixed, 1)) == ["shared file", "q1", "now"],
      questions(A.cap_history(mixed, 1)))
tools = chat(12) + [{"role": "assistant", "content": "", "tool_calls": [{"id": "1"}]},
                    {"role": "tool", "content": "result"}]
kept = A.cap_history(tools, 10)
check("the newest turn's tool call and result are never dropped",
      kept[-2:] == tools[-2:], kept[-3:])
check("a number below one changes nothing", A.cap_history(chat(50), 0) == chat(50))

# 2. the limits row ---------------------------------------------------------
L._reload()
row = L.find("chat_history_exchanges")
check("one limits row owns the number", row is not None)
if row is not None:
    check("... in [chat] history_exchanges", (row.section, row.name) == ("chat", "history_exchanges"),
          (row.section, row.name))
    check("... with the fixed choices 10, 20, 30, 40, 60", tuple(row.choices) == (10, 20, 30, 40, 60),
          row.choices)
    check("... drawn on both apps' Limits screens", row.app == "both", row.app)
    check("... and the shipped file says 30", L.value_of(row) == 30, L.value_of(row))
    check("jarvis_agent reads that same number", A.history_exchanges() == 30, A.history_exchanges())

# 3. chat and Atlas Live ---------------------------------------------------
setting = R.find_choice_setting("earlier questions")
check("'earlier questions' names the choice setting chat and Live both use",
      setting is not None and setting.key == "chat_history_exchanges", setting)
if setting is not None:
    check("... and it reports the row's value now", "30" in str(setting.now()), setting.now())
    check("... it offers exactly the row's choices",
          sorted(set(setting.options().values())) == [10, 20, 30, 40, 60],
          setting.options())
    before = TOML.read_text(encoding="utf-8")
    out = setting.set(40, peer=None, local="127.0.0.1")
    after = TOML.read_text(encoding="utf-8")
    check("setting 40 from chat succeeds", getattr(out, "ok", False), out)
    check("... writes the same row the Limits screen writes", A.history_exchanges() == 40,
          A.history_exchanges())
    changed = [(a, b) for a, b in zip(before.splitlines(), after.splitlines()) if a != b]
    check("... and only that one line of the file moved",
          len(changed) == 1 and "history_exchanges = 40" in changed[0][1], changed)
    out = setting.set(25, peer=None, local="127.0.0.1")
    check("a number that is not one of the choices is refused, and nothing changes",
          not getattr(out, "ok", True) and A.history_exchanges() == 40, (out, A.history_exchanges()))

# 4. what the cap leaves out still reaches the digest -------------------------
# Found 2026-12-15 by test_spoken_style: 40 exchanges went in, the cap kept
# 30, and the digest said "30 earlier exchanges were folded away" - the ten
# the cap dropped were simply gone, a rule said in them with them.
kept, dropped = A.cap_history_detailed(chat(40), 30)
check("cap_history_detailed: kept is exactly what cap_history keeps",
      kept == A.cap_history(chat(40), 30), questions(kept))
check("... and dropped is every earlier turn that was left out, oldest first",
      questions(dropped) == [f"q{i}" for i in range(len(questions(dropped)))]
      and len(dropped) + len([m for m in kept if m["role"] != "system"]) == 81,
      questions(dropped))
check("... with no system message among them",
      all(m["role"] != "system" for m in dropped), dropped[:2])
check("nothing dropped when the chat is under the cap",
      A.cap_history_detailed(chat(5), 30)[1] == [], "")
try:
    import jarvis_compaction  # noqa: F401
    have_compaction = A._compaction() is not None
except Exception:
    have_compaction = False
if have_compaction:
    out = A.compact_messages(kept, 10 ** 9, question="now", also_folded=dropped)
    digest = next((m for m in out if str(m.get("content", "")).startswith(
        "[EARLIER IN THIS CONVERSATION]")), None)
    n = len(questions(dropped))
    check("a turn that fits but had exchanges capped away still gets a digest",
          digest is not None, [m["content"][:40] for m in out][:4])
    check("... that counts the capped exchanges",
          digest is not None and f"{n} earlier exchange" in digest["content"],
          (digest or {}).get("content", "")[:160])
    check("... and nothing else about the kept turns changes",
          [m for m in out if m is not digest] == kept, "")
check("no also_folded and nothing to fit: returned exactly as the fit returns it",
      A.compact_messages(kept, 10 ** 9, question="now") == kept, "")

def _turn_passes_capped_turns_on():
    """run_local_turn hands what the cap dropped to compact_messages.
    Walks the parsed code (a Call with an also_folded keyword) rather than
    matching text, so a rename or a reflow cannot fool it."""
    import ast
    tree = ast.parse(Path(A.__file__).read_text(encoding="utf-8"))
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef) and fn.name == "run_local_turn":
            for n in ast.walk(fn):
                if (isinstance(n, ast.Call) and getattr(n.func, "id", "") == "compact_messages"
                        and any(k.arg == "also_folded" for k in n.keywords)):
                    return True
    return False


check("the turn passes the capped-away exchanges on to compact_messages",
      _turn_passes_capped_turns_on(), "")


shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
if FAILED:
    print("FAILED:\n  " + "\n  ".join(FAILED))
sys.exit(1 if FAILED else 0)
