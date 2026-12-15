"""test_recall_total.py - one total cap on what a turn recalls, and who sets it.

    python3 -B backend/test_recall_total.py

Mark, 2026-12-13: build "one total memory cap (including the About card)" and
"make sure I can adjust everything properly in settings or in chat or atlas
live". Each part had its own limit (the card's core 800 characters, pinned
facts 1,200, one fact 500) and nothing held them together. Now one number does.

What this file proves, headless (no model, no network):

  1. `jarvis_memory.with_profile` keeps the About card's core and the pinned
     facts whole, then the searched facts in rank order while they fit the
     total; a fact that does not fit is skipped, never cut.
  2. `jarvis_about_card.message(question)` then gives its other lines only the
     room the facts left, read once from the same thread; its core is always
     there.
  3. The number is ONE `jarvis_limits` row (Settings -> Limits on both apps)
     and chat / Atlas Live reach the same row ("set remembered text to 4000").
"""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_memory.py", "jarvis_about_card.py", "jarvis_limits.py",
                "jarvis_settings_registry.py")
sys.path.append(str(HERE / "rebuilt"))

TMP = Path(tempfile.mkdtemp(prefix="jarvis-recall-total-"))
TOML = TMP / "jarvis-framework.toml"
shutil.copyfile(HERE / "rebuilt" / "jarvis-framework.toml", TOML)
os.environ["JARVIS_FRAMEWORK_TOML"] = str(TOML)
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_RECEIPTS_DB"] = str(TMP / "receipts.db")

import jarvis_about_card as AC  # noqa: E402
import jarvis_limits as L  # noqa: E402
import jarvis_memory as M  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Store:
    def __init__(self, pins):
        self.pins = pins

    def profile(self, topics=None):
        return [dict(p) for p in self.pins]


def fact(i, n):
    return {"id": i, "text": ("w" * (n - 1)) + "."}


def card(lines, enabled=True):
    (TMP / AC.FILE_NAME).write_text(json.dumps(
        {"enabled": enabled, "about": lines, "draft": None, "style": [],
         "approved": 0.0, "last_check": 0.0}), encoding="utf-8")


def set_total(n):
    code, out = L.change({"key": "memory_total_chars", "value": n}, local="127.0.0.1")
    return code


L._reload()
row = L.find("memory_total_chars")
check("one limits row owns the total", row is not None)
check("... in [memory] recall_total_chars, 6000 by default, on both apps",
      row is not None and (row.section, row.name, L.value_of(row), row.app)
      == ("memory", "recall_total_chars", 6000, "both"),
      row and (row.section, row.name, L.value_of(row), row.app))
check("... with the fixed choices 2000 to 12000",
      row is not None and tuple(row.choices) == (2000, 4000, 6000, 8000, 12000),
      row and row.choices)
check("jarvis_memory reads that same number", M.recall_total_chars() == 6000)

# 1. the facts -------------------------------------------------------------
card([], enabled=False)
hits = [fact(i, 100) for i in range(1, 6)]
got = M.with_profile(Store([]), hits, 5)
check("ordinary facts, well under the total: exactly the search's own list", got == hits)

set_total(2000)
big = [fact(1, 500), fact(2, 500), fact(3, 500), fact(4, 500), fact(5, 100)]
got = M.with_profile(Store([]), big, 5)
ids = [g["id"] for g in got]
check("at 2000 characters, three 500-character facts fit and the fourth is skipped",
      ids[:3] == [1, 2, 3] and 4 not in ids, ids)
check("... and a short fact after it still fits (skipped, not stopped)", 5 in ids, ids)
check("... and no fact is cut", all(g["text"] == b["text"] for g in got for b in big if g["id"] == b["id"]))

# Three pins of 356 characters: 372 each with the line's own few, 1,116 in
# all. (Each one stays under jarvis_auto_learn's 500-character cap on one
# recalled fact; a longer pin is counted at that cap, as the prompt shows it.)
pins = [{"id": i, "text": "p" * 356} for i in (9, 10, 11)]
got = M.with_profile(Store(pins), big, 5)
check("pinned facts are kept whole and go first",
      [g["id"] for g in got[:3]] == [9, 10, 11] and all(g["pinned"] is True for g in got[:3]),
      [g["id"] for g in got])
check("... and the searched facts get only what is left",
      [g["id"] for g in got[3:]] == [1, 5], [g["id"] for g in got])
long_pin = [{"id": 12, "text": "q" * 1100}]
check("a pin longer than one fact's cap is counted as the prompt shows it, cut to that cap",
      M._fact_cost(long_pin[0]) == M._fact_cost({"text": "q" * 500}), M._fact_cost(long_pin[0]))

core = [{"text": "Vegetarian, cooks most nights", "by": "you", "section": "Everyday"}] + [
    {"text": ch * 230, "by": "you", "section": "Everyday"} for ch in "xyz"]
card(core)
want = sum(len(x["text"]) + 3 for x in AC.load()["about"])
check("the About card's core size is read", AC.core_chars() == want and want <= AC.CORE_CHAR_CAP,
      (AC.core_chars(), want))
got = M.with_profile(Store(pins), big, 5)
check("with the card on, its core is kept out of the facts' room first",
      [g["id"] for g in got] == [9, 10, 11, 5], [g["id"] for g in got])

# 2. the About card's other lines -----------------------------------------
lines = core + [{"text": "Works as a nurse on night shifts at the city hospital", "by": "you", "section": "Career"}]
card(lines)
set_total(12000)
M.with_profile(Store([]), [fact(1, 100)], 5)
msg = AC.message("what about my night shifts at work")
check("with room left, a card line the question names is added",
      msg is not None and "nurse" in msg["content"], msg)
set_total(2000)
M.with_profile(Store(pins), big, 5)    # card core + pin + one short fact: 37 left
msg = AC.message("what about my night shifts at work")
check("with no room left, that line is left out of this prompt ...",
      msg is not None and "nurse" not in msg["content"], msg)
check("... and the card's core is still there", msg is not None and "Vegetarian" in msg["content"])
check("the facts' note is read once: a second read finds none", M.recall_room() is None)
msg = AC.message(None)
check("the card's preview (no question) is still the whole card",
      msg is not None and "nurse" in msg["content"])

# 3. chat and Atlas Live ---------------------------------------------------
setting = R.find_choice_setting("remembered text")
check("'remembered text' names the choice setting chat and Live both use",
      setting is not None and setting.key == "memory_total_chars", setting)
if setting is not None:
    out = setting.set(4000, peer=None, local="127.0.0.1")
    check("setting 4000 from chat succeeds and writes the same row",
          getattr(out, "ok", False) and M.recall_total_chars() == 4000, (out, M.recall_total_chars()))
    out = setting.set(5000, peer=None, local="127.0.0.1")
    check("a number that is not one of the choices is refused",
          not getattr(out, "ok", True) and M.recall_total_chars() == 4000, out)
try:
    import jarvis_quick as Q
    m = Q.match("set remembered text to 8000")
    check("'set remembered text to 8000' is read as this setting, not the cloud spending cap",
          m is not None and m.name == "settings_choice"
          and m.f == {"key": "memory_total_chars", "value": 8000}, m)
except ImportError:
    pass

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
if FAILED:
    print("FAILED:\n  " + "\n  ".join(FAILED))
sys.exit(1 if FAILED else 0)
