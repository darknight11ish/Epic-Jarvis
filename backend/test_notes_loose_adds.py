"""test_notes_loose_adds.py - the looser ways people say "add this to a note".

    python -B backend/test_notes_loose_adds.py

WHY (the owner, 2026-12-09: "I want Atlas to understand all the nuance of adding
details to notes in certain ways, and more"): the exact note grammar wanted "my"
or "the" before the note's name and the verb "add". People also say "append eggs
to Shopping", "jot down eggs in Shopping", "add a to-do call mum to Shopping",
"log in Ideas that I tried the app", "add oat milk to the milk line in
Shopping", "tag Shopping with groceries" - and those fell to the model, or to
the CALENDAR ("add a to-do ..." was read as an event). `_note_loose_rewrite`
reads them, but ONLY when the note named really exists, and hands the exact
lane the same sentence or the same intent, so every write still raises the one
`edit_vault_note` card, keeps the File Guardian copy and can be undone.

EACH ROW drives the REAL fast path against a throwaway vault and asserts what
landed in the note, not only the intent name. Rows at the end prove what must
NOT be claimed (a timer, a missing note) and the two backend pieces: the
"end of one line" insert mode and a list item joining the list the note ends on.

RUNS ANYWHERE: temp vault, no model, no network, fixed clock (Tuesday
2026-11-24, 21:30).
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import sys
import tempfile
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_notes_edit.py", "jarvis_notes.py", "jarvis_quick.py")

_TMP = Path(tempfile.gettempdir()) / ("jarvis-note-corpus-" + secrets.token_hex(6))
_TMP.mkdir(parents=True, exist_ok=True)
VAULT = _TMP / "vault"
(VAULT / ".obsidian").mkdir(parents=True, exist_ok=True)
CONF = _TMP / "config"
CONF.mkdir(exist_ok=True)
os.environ["OPENJARVIS_HOME"] = str(_TMP / "home")
os.environ["OPENJARVIS_CONFIG_DIR"] = str(CONF)
os.environ["JARVIS_RECEIPTS_DB"] = str(_TMP / "receipts.db")
os.environ["JARVIS_OBSIDIAN_VAULT"] = str(VAULT)
os.environ.pop("JARVIS_BACKEND", None)

#: A fixed local clock: Tuesday 2026-11-24, 21:30. Every date row is read
#: against this, so "last friday" is 2026-11-20 and never depends on the day the
#: suite happens to run. `DECEMBER_3RD` is the month-named phrase the dateutil
#: fallback has to compute; "friday at 5" on this Tuesday is the phrase that must
#: NOT become a date (2026-11-05 is a Wednesday in the past).
NOW = time.mktime(time.strptime("2026-11-24 21:30:00", "%Y-%m-%d %H:%M:%S"))
TODAY, YESTERDAY, TOMORROW, LAST_FRIDAY = (
    "2026-11-24", "2026-11-23", "2026-11-25", "2026-11-20")
DECEMBER_3RD = "2026-12-03"

FW = types.ModuleType("jarvis_framework")
FW.CONFIG_DIR = CONF
FW.LOG_DIR = _TMP / "log"
FW_STATE = {"notes": {"obsidian": {"vault_directory": str(VAULT)}}}
FW.load_framework = lambda: json.loads(json.dumps(FW_STATE))
FW.action_tier = lambda action: "ask"
FW.audit_log = lambda event, detail: None
sys.modules["jarvis_framework"] = FW


class _Verdict:
    allowed = True
    outcome = "approved"
    tier = "ask"
    reason = ""


GATE = {"calls": [], "cards": []}


def gate_check(action, detail=None, prompt="", **kwargs):
    GATE["calls"].append(action)
    GATE["cards"].append((action, detail, prompt))
    return _Verdict()


GATE_MODULE = types.ModuleType("jarvis_gate")
GATE_MODULE.check = gate_check
GATE_MODULE.taint_active = lambda: False
GATE_MODULE.pending = lambda: []
sys.modules["jarvis_gate"] = GATE_MODULE

import jarvis_notes as N  # noqa: E402
import jarvis_notes_edit as E  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


class Stub:
    """The scheduler stand-in `answer()` wants; the note lane never uses it."""

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: []

    def mark_command(self, text):
        pass

    def forget_set(self, conversation):
        pass

    def note_set(self, *a, **k):
        pass

    def last_set(self, *a, **k):
        return None


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def put(rel: str, text: str = "the note's own words\n") -> Path:
    full = VAULT / rel
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_bytes(text.encode("utf-8"))
    return full


def here(rel: str) -> bool:
    return (VAULT / rel).is_file()


def read(rel: str) -> str:
    return (VAULT / rel).read_text(encoding="utf-8", errors="surrogatepass")


def reset_all() -> None:
    for child in list(VAULT.iterdir()):
        if child.name == ".obsidian":
            continue
        if child.is_dir():
            shutil.rmtree(child, ignore_errors=True)
        else:
            child.unlink(missing_ok=True)
    try:
        E._reset_for_tests()
    except Exception:                       # noqa: BLE001 - not in every build
        pass
    GATE["calls"], GATE["cards"] = [], []


def seed() -> None:
    """The same small vault before every sentence."""
    reset_all()
    put("Shopping.md", "# Shopping\n\nmilk\n\n#work\n")
    put("mood log.md", "---\nfavorite: true\n---\n\n")
    put("Ideas.md", "# Ideas\n\n")
    put("draft.md", "# draft\n\n")
    put("Trip 2026.md", "# Trip\n\n")
    put("Exercise.md", "---\nfavorite: true\n---\n\n# Exercise\n")
    put("Workout.md", "# Workout\n\n")
    # A title that really ends in "notes" (it must resolve by its own name) and
    # a note literally called Everything (it must be deletable like any other).
    put("Release notes.md", "# Release notes\n\nv1.0\n")
    put("Everything.md", "# Everything\n\n")
    (VAULT / "Archive").mkdir(exist_ok=True)


def ask(text: str):
    return Q.answer(text, sched=Stub(), now=NOW, peer="127.0.0.1", local=True)



def intent_of(res):
    return getattr(res, "intent", "") or ""


def said(res):
    return getattr(res, "reply", "") or ""


def snapshot():
    return {str(p.relative_to(VAULT)).replace("\\", "/"): p.read_bytes()
            for p in VAULT.rglob("*.md")}


def row(sentence, intent, rel=None, has=(), lacks=(), cards=1):
    seed()
    before = snapshot()
    GATE["calls"], GATE["cards"] = [], []
    try:
        res = ask(sentence)
    except Exception as exc:                # noqa: BLE001
        check(sentence, False, f"raised {exc!r}")
        return None
    got = intent_of(res)
    why = []
    if got != intent:
        why.append(f"intent {got!r} not {intent!r}: {said(res)[:120]}")
    if rel is not None:
        text = read(rel) if here(rel) else ""
        for h in has:
            if h not in text:
                why.append(f"{rel} lacks {h!r}: {text[:200]!r}")
        for l in lacks:
            if l in text:
                why.append(f"{rel} wrongly has {l!r}")
    if cards is not None and len(GATE["calls"]) != cards:
        why.append(f"cards {GATE['calls']} (wanted {cards})")
    check(sentence, not why, "; ".join(why))
    return res, before


def untouched(sentence, not_intent_prefix="note_"):
    """Not claimed by the note lane, and nothing written."""
    seed()
    before = snapshot()
    GATE["calls"], GATE["cards"] = [], []
    try:
        res = ask(sentence)
    except Exception:                       # noqa: BLE001 - another lane's stub
        res = None
    got = intent_of(res) if res is not None else ""
    ok = not got.startswith(not_intent_prefix) and snapshot() == before and not GATE["calls"]
    check("not ours: " + sentence, ok, f"intent={got!r} cards={GATE['calls']}")


def main():
    E._reset_for_tests() if hasattr(E, "_reset_for_tests") else None
    # --- a plain line, whatever the verb or the little words -------------------
    for s in ("append eggs to Shopping", "note down eggs in Shopping",
              "jot down eggs in Shopping", "put eggs on my Shopping note",
              "write down eggs in my Shopping note", "stick eggs in Shopping",
              "add eggs in Shopping", "add eggs to Shopping"):
        row(s, "note_appended", "Shopping.md", has=("eggs",))
    row("add Call Mum to Shopping", "note_appended", "Shopping.md", has=("Call Mum",))
    # --- colon / "in <note>," forms -------------------------------------------
    row("add to Shopping: tea", "note_appended", "Shopping.md", has=("tea",))
    row("add one more thing to Shopping: tea", "note_appended", "Shopping.md",
        has=("tea",), lacks=("one more thing",))
    row("in Shopping, add bread", "note_appended", "Shopping.md", has=("bread",))
    # --- list items: to-do, bullet, quote, numbered ----------------------------
    row("add a to-do call mum to Shopping", "note_appended", "Shopping.md",
        has=("- [ ] call mum",))
    row("add a checkbox call mum to Shopping", "note_appended", "Shopping.md",
        has=("- [ ] call mum",))
    row("add a task to Shopping to call mum", "note_appended", "Shopping.md",
        has=("- [ ] call mum",))
    row("add a to-do to my Shopping note to buy stamps", "note_appended", "Shopping.md",
        has=("- [ ] buy stamps",))
    row("add a task buy stamps to my Shopping note", "note_appended", "Shopping.md",
        has=("- [ ] buy stamps",))
    row("add eggs as a bullet to Shopping", "note_appended", "Shopping.md", has=("- eggs",))
    row("add a quote to Ideas: be brave", "note_appended", "Ideas.md", has=("> be brave",))
    row("add a numbered list to Ideas: one, two, three", "note_appended", "Ideas.md",
        has=("1. one", "2. two", "3. three"))
    row("add a checklist to Ideas: wash car, buy gas", "note_appended", "Ideas.md",
        has=("- [ ] wash car", "- [ ] buy gas"))
    # --- dated and time-stamped entries ---------------------------------------
    row("add a timestamped entry to Ideas: Met Sam in Paris", "note_appended", "Ideas.md",
        has=("## 2026-11-24", "- 21:30 Met Sam in Paris"))
    row("add a dated entry to Ideas saying met Sam", "note_appended", "Ideas.md",
        has=("## 2026-11-24", "- met Sam"), lacks=("21:30",))
    row("log in Ideas that I tried the new app", "note_appended", "Ideas.md",
        has=("## 2026-11-24", "tried the new app"))
    row("log tried the new app in Ideas", "note_appended", "Ideas.md",
        has=("## 2026-11-24", "tried the new app"))
    row("add tried the new app to Ideas with a timestamp", "note_appended", "Ideas.md",
        has=("## 2026-11-24", "21:30 tried the new app"))
    # --- a section with its first lines ---------------------------------------
    row("in my Ideas note, add a section called Later with buy a boat", "note_appended",
        "Ideas.md", has=("## Later", "buy a boat"), lacks=("Later with",))
    row("add a heading Plans to Ideas", "note_customized", "Ideas.md", has=("## Plans",))
    # --- a position: heading, before/after, top - note named bare --------------
    seed()
    put("Ideas.md", "# Ideas\n\n## Later\n\nbuy a boat\n\n## Now\n\nnap\n")
    res = ask("add buy oars under the Later heading in Ideas")
    check("under a heading, note named bare",
          intent_of(res) == "note_inserted" and "buy a boat\nbuy oars" in read("Ideas.md"),
          f"{intent_of(res)} {read('Ideas.md')!r}")
    seed()
    put("Ideas.md", "# Ideas\n\n## Later\n\nbuy a boat\n\n## Now\n\nnap\n")
    res = ask("add buy oars to the Later section of my Ideas note")
    check("section of my <name> note (the word 'note' is not part of the name)",
          intent_of(res) == "note_inserted" and "buy oars" in read("Ideas.md"),
          f"{intent_of(res)} {said(res)[:120]}")
    row("add after milk in Shopping: eggs", "note_inserted", "Shopping.md",
        has=("milk\neggs",))
    row("add before milk in Shopping: eggs", "note_inserted", "Shopping.md",
        has=("eggs\nmilk",))
    row("add eggs after milk in Shopping", "note_inserted", "Shopping.md", has=("milk\neggs",))
    row("add eggs to the top of Shopping", "note_inserted", "Shopping.md", has=("eggs\n",))
    # --- a detail on one existing line ---------------------------------------
    row("add more detail to the milk line in Shopping: oat milk", "note_inserted",
        "Shopping.md", has=("milk oat milk",))
    row("add oat milk to the end of the milk line in Shopping", "note_inserted",
        "Shopping.md", has=("milk oat milk",))
    row("update the milk line in Shopping with oat", "note_inserted", "Shopping.md",
        has=("milk oat",))
    # a line that is on two lines is refused, nothing written
    seed()
    put("Shopping.md", "# Shopping\n\nmilk\nmilk chocolate\n")
    before = snapshot()
    res = ask("add oat to the milk line in Shopping")
    check("two matching lines: refused, nothing written",
          snapshot() == before and "2 lines" in said(res), said(res)[:160])
    # a title with a colon is made safe and the reply says so (2026-12-10 field test)
    row("make a note named zz test: buy birdseed", "note_created", "zz test - buy birdseed.md",
        cards=None)
    seed()
    res = ask("create a note called Plans: Spring saying buy seeds")
    check("a colon in a title is swapped and said",
          here("Plans - Spring.md") and "changed the title" in said(res), said(res)[:200])
    # --- update vs add: replace, tag, link ------------------------------------
    row("change milk to oat milk in Shopping", "note_replaced", "Shopping.md",
        has=("oat milk",))
    row("update my Shopping note: milk is now oat milk", "note_replaced", "Shopping.md",
        has=("oat milk",))
    row("update milk to oat milk in Shopping", "note_replaced", "Shopping.md",
        has=("oat milk",))
    row("tag Shopping with groceries", "note_tagged", "Shopping.md", has=("#groceries",))
    row("link Shopping to Ideas", "note_customized", "Shopping.md", has=("[[Ideas]]",))
    row("add a link to Ideas in Shopping", "note_customized", "Shopping.md",
        has=("[[Ideas]]",))
    # --- "that note": the note I last changed ----------------------------------
    seed()
    ask("add eggs to Ideas")
    GATE["calls"] = []
    res = ask("add to that note: remember the milk")
    check("'that note' is the note I just changed",
          intent_of(res) == "note_appended" and "remember the milk" in read("Ideas.md"),
          f"{intent_of(res)} {said(res)[:120]}")
    # --- a missing heading is made, with the line under it ------------------------
    row("add tea under the Drinks heading in Shopping", "note_inserted", "Shopping.md",
        has=("## Drinks\n\ntea", "milk"))
    row("add buy a boat to the Later section of my Ideas note", "note_inserted", "Ideas.md",
        has=("## Later\n\nbuy a boat",))
    seed()
    res = ask("add oars under the Nope heading in Ideas")
    check("chat's reply says the heading was added", "added it" in said(res), said(res)[:160])
    # --- today's date / the time in front of the words -------------------------------
    row("add today's date and eggs to Shopping", "note_appended", "Shopping.md",
        has=("2026-11-24 eggs",), lacks=("today's date",))
    row("add yesterday's date and eggs to my Shopping note", "note_appended", "Shopping.md",
        has=("2026-11-23 eggs",))
    row("add the time and call Sam to Shopping", "note_appended", "Shopping.md",
        has=("21:30 call Sam",))
    row("add a timestamp and met Sam to Ideas", "note_appended", "Ideas.md",
        has=("2026-11-24 21:30 met Sam",))
    # --- "it" / "that": only the note just changed, only while fresh ------------------
    seed()
    ask("add milk to Ideas")
    GATE["calls"] = []
    res = ask("also add eggs to it")
    check("'add eggs to it' means the note I just changed",
          intent_of(res) == "note_appended" and "eggs" in read("Ideas.md"),
          f"{intent_of(res)} {said(res)[:100]}")
    res = ask("add to it: tea")
    check("'add to it: tea'", intent_of(res) == "note_appended" and "tea" in read("Ideas.md"),
          f"{intent_of(res)} {said(res)[:100]}")
    before = snapshot()
    GATE["calls"] = []
    try:
        res = ask("add 5 minutes to it")
    except Exception:                       # noqa: BLE001
        res = None
    check("'add 5 minutes to it' is never a note", snapshot() == before and not GATE["calls"])
    Q._NOTE_RECENT["at"] = time.time() - 3600
    before = snapshot()
    GATE["calls"] = []
    try:
        res = ask("add eggs to it")
    except Exception:                       # noqa: BLE001
        res = None
    check("a stale note is not 'it'", snapshot() == before and not GATE["calls"])
    # --- what must NOT be claimed ---------------------------------------------
    untouched("add 5 minutes to the timer")
    untouched("add a meeting to calendar Tuesday 3pm")
    seed()
    before = snapshot()
    res = ask("append eggs to NoSuchNote")
    check("a note that does not exist is not invented",
          snapshot() == before and not GATE["calls"], said(res)[:120])
    # --- the module's own pieces -----------------------------------------------
    got = E._append_block(b"# T\n\n- a\n- b\n", "- c")
    check("a list item joins the list the note ends on", got == b"- c\n", repr(got))
    got = E._append_block(b"# T\n\nsome words\n", "- c")
    check("a list item after a paragraph keeps its blank line", got == b"\n- c\n", repr(got))
    got = E._append_block(b"# T\n\n- a\n", "plain words")
    check("plain words after a list keep their blank line", got == b"\nplain words\n", repr(got))
    new, prev, why = E._append_to_line("# T\n\nmilk\n", "milk", "oat")
    check("_append_to_line keeps the line's own words", new == "# T\n\nmilk oat\n" and not why, repr(new))
    new, prev, why = E._append_to_line("milk", "milk", "oat")
    new, prev, why = E._append_to_line("# T\n\nmilk\n", "milk", ", 2 litres")
    check("_append_to_line joins leading punctuation without a space", new == "# T\n\nmilk, 2 litres\n", repr(new))
    new, prev, why = E._append_to_line("milk", "milk", "oat")
    check("_append_to_line on a last line with no newline", new == "milk oat" and not why, repr(new))
    new, prev, why = E._append_to_line("# T\n\nmilk\n", "bread", "x")
    check("_append_to_line says when the line is missing", new == "# T\n\nmilk\n" and "could not find" in why, why)
    code, out = E.handle_insert({"path": "x.md", "text": "a", "mode": "nope"})
    check("handle_insert refuses an unknown mode", code == 400, str(out)[:100])
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("FAILED:", *FAILED, sep="\n  ")
        sys.exit(1)


if __name__ == "__main__":
    main()
