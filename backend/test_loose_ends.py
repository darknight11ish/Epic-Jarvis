"""test_loose_ends.py - the quiet "Loose ends" list (jarvis_loose_ends.py,
GET/POST /api/loose-ends).

Proves, with made-up records, a temporary file and a hand-set clock:
* sure things only by default: no chat is read and no guess is shown;
* the four sure sources list what they should, a card by its title only;
* "also include guesses" adds a chat that stops on a question, and leaves out
  a polite goodbye, a fresh chat and a sensitive one;
* fading and deleting follow the two periods; a kept line does neither; a
  deleted line does not come back when the period is made longer;
* a shorter delete time asks first and changes nothing until confirmed;
* drop stays dropped; two drops in a row ask whether to switch the type off;
* hidden private lists hand out no lines; a damaged file shows nothing;
* the sentences chat and Atlas Live understand.

Run: python -B backend/test_loose_ends.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_loose_ends.py", "jarvis_quick.py")

PASSED: list = []
FAILED: list = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


TMP = tempfile.mkdtemp(prefix="loose-ends-")
FILE = Path(TMP) / "loose_ends.json"
os.environ["JARVIS_LOOSE_ENDS_FILE"] = str(FILE)
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", TMP)

import jarvis_loose_ends as L  # noqa: E402

NOW = 1_800_000_000.0
DAY = L.DAY
RECORDS = {"cards": [], "jobs": [], "setups": [], "goals": [], "asked": []}
READ: list = []


def _fake(tid, now, st):
    READ.append(tid)
    return [dict(r) for r in RECORDS[tid]]


REAL_SOURCE = L._source
L._source = _fake


def _row(key, days_old, title="Thing"):
    return {"key": key, "title": title, "why": "Still open.", "at": NOW - days_old * DAY,
            "say": "", "where": ""}


def _reset():
    if FILE.exists():
        FILE.unlink()
    for v in RECORDS.values():
        v.clear()
    READ.clear()


def _keys(now=NOW, older=None):
    return sorted(i["key"] for i in L.status(now)["items"]
                  if older is None or i["older"] is older)


def test_default_and_guesses():
    _reset()
    RECORDS["cards"].append(_row("cards:1", 1))
    RECORDS["asked"].append(_row("asked:c:1", 1))
    st = L.status(NOW)
    check("sure things only by default", st["show"] == "sure" and _keys() == ["cards:1"])
    check("the default never reads a chat", "asked" not in READ)
    check("2 weeks and 90 days by default", (st["fade_days"], st["delete_days"]) == (14, 90))
    code, out = L.handle_post({"set": {"show": "guesses"}}, NOW)
    check("guesses turn on at once and warn", code == 200 and L.GUESS_WARNING in out["said"])
    st = L.status(NOW)
    check("a guess is marked and listed last",
          [i["guess"] for i in st["items"]] == [False, True])
    check("a guess is not counted", st["count"] == 1, str(st["count"]))


def test_periods():
    _reset()
    RECORDS["jobs"] += [_row("jobs:new", 1), _row("jobs:mid", 20), _row("jobs:old", 100)]
    check("older than 14 days fades", _keys(older=True) == ["jobs:mid"], str(_keys(older=True)))
    check("older than 90 days is deleted", _keys() == ["jobs:mid", "jobs:new"], str(_keys()))
    L.handle_post({"set": {"delete_days": 365}}, NOW)
    check("a longer time does not bring a deleted line back", "jobs:old" not in _keys())
    L.handle_post({"set": {"fade_days": 30}}, NOW)
    check("a longer fade moves it back up", _keys(older=True) == [])
    L.handle_post({"set": {"fade_days": 7, "delete_days": 90}}, NOW)
    L.handle_post({"do": "keep", "key": "jobs:mid"}, NOW)
    check("a kept line neither fades nor is deleted",
          _keys(NOW + 500 * DAY, older=False) == ["jobs:mid"])


def test_shorter_delete_asks():
    _reset()
    RECORDS["jobs"] += [_row("jobs:new", 1), _row("jobs:mid", 40)]
    L.status(NOW)
    code, out = L.handle_post({"set": {"delete_days": 30}}, NOW)
    check("shortening asks first", code == 409 and out["needs_confirm"] and out["count"] == 1, str(out))
    check("and changes nothing", L.status(NOW)["delete_days"] == 90 and "jobs:mid" in _keys())
    code, out = L.handle_post({"set": {"delete_days": 30}, "confirm": True}, NOW)
    check("confirmed, it removes exactly that line", code == 200 and _keys() == ["jobs:new"])


def test_drop():
    _reset()
    RECORDS["goals"] += [_row("goals:a:1", 20), _row("goals:b:1", 20)]
    L.status(NOW)
    code, out = L.handle_post({"do": "drop", "key": "goals:a:1"}, NOW)
    check("dropped stays dropped", code == 200 and _keys() == ["goals:b:1"])
    code, out = L.handle_post({"do": "drop", "key": "goals:b:1"}, NOW)
    check("two drops in a row ask about the type",
          (out.get("ask_off") or {}).get("type") == "goals", str(out))
    L.handle_post({"set": {"types": {"goals": False}}}, NOW)
    READ.clear()
    L.status(NOW)
    check("a switched-off type is not read", "goals" not in READ)
    check("an unknown line is refused", L.handle_post({"do": "drop", "key": "x:1"}, NOW)[0] == 404)


def test_hidden_and_damaged():
    _reset()
    RECORDS["cards"].append(_row("cards:1", 1, "Send an email"))
    st = L.status(NOW, hidden=True)
    check("hidden lists hand out no lines", st["hidden"] and st["items"] == [] and st["count"] == 1)
    check("the file holds no title", "Send an email" not in FILE.read_text(encoding="utf-8"))
    FILE.write_text("{not json", encoding="utf-8")
    st = L.status(NOW)
    check("a damaged file shows nothing and says why", st["items"] == [] and st["why"] != "")
    check("and is not written over", L.handle_post({"set": {"on": True}}, NOW)[0] == 503
          and FILE.read_text(encoding="utf-8") == "{not json")


def test_asked_source():
    _reset()
    import types
    chats = [{"id": "a", "title": "Folders", "at": NOW - DAY, "text": "Which folder should I use?"},
             {"id": "b", "title": "Bye", "at": NOW - DAY, "text": "Done. Anything else?"},
             {"id": "c", "title": "Fresh", "at": NOW - 60, "text": "Which one?"},
             {"id": "d", "title": "Secret", "at": NOW - DAY, "text": "Which one?"},
             {"id": "e", "title": "Told", "at": NOW - DAY, "text": "It is done."}]
    saved = {n: sys.modules.get(n) for n in ("jarvis_chat_log", "jarvis_sensitive")}
    log = types.ModuleType("jarvis_chat_log")
    log.last_answers = lambda limit=20, days=14: {"chats": chats, "why": "", "hidden": False}
    sens = types.ModuleType("jarvis_sensitive")
    sens.classify = lambda text, **kw: {"sensitive": text.startswith("Secret")}
    sys.modules["jarvis_chat_log"], sys.modules["jarvis_sensitive"] = log, sens
    try:
        got = [r["key"].split(":")[1] for r in REAL_SOURCE("asked", NOW, L._blank())]
    finally:
        for n, m in saved.items():
            if m is None:
                sys.modules.pop(n, None)
            else:
                sys.modules[n] = m
    check("only the unanswered question is a guess", got == ["a"], str(got))


def test_sentences():
    check("asking for the list", L.parse("What are my loose ends?") == {"do": "list"})
    check("including guesses",
          L.parse("include guesses on loose ends") == {"do": "set", "set": {"show": "guesses"}})
    check("keeping for a year",
          L.parse("keep loose ends for a year") == {"do": "set", "set": {"delete_days": 365},
                                                     "confirm": False})
    check("fading after a month",
          L.parse("fade loose ends after a month") == {"do": "set", "set": {"fade_days": 30}})
    check("other talk is left alone", L.parse("tie up the loose ends in this story") is None)
    import jarvis_quick as Q
    got = Q.match("what are my loose ends", NOW)
    check("chat understands it", got is not None and got.name == "loose_ends_read", str(got))
    for words in ("include guesses on loose ends", "turn loose ends off",
                  "keep loose ends for a year", "never fade loose ends"):
        got = Q.match(words, NOW)
        check(f"chat changes it: {words}", got is not None and got.name == "loose_ends", str(got))


if __name__ == "__main__":
    for t in (test_default_and_guesses, test_periods, test_shorter_delete_asks, test_drop,
              test_hidden_and_damaged, test_asked_source, test_sentences):
        t()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)
