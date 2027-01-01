"""test_search_everywhere.py - one question asked of four places (2026-12-13).

    python3 backend/test_search_everywhere.py

Proves: the four switches are ON by default, each its own, at once in both
directions, a damaged file reads as ON and an unknown name is refused in words;
a search asks only the places that are on and lists names and titles only (a
chat's snippet, a file's snippet and a note's words never reach the answer);
App lock / hidden lists leave chats, facts and notes out, a temporary chat
leaves chats and facts out, memory off leaves facts out, and "reading files
asks first" leaves files out - each said plainly; one place failing does not
stop the others; the chat and Live phrases are whole sentences and do not take
"search the web for X" or "search my notes for X"; the answer is private and
names the facts it used; the settings route answers GET and one-switch POSTs;
the four switches are real registry rows that chat and Live can flip; and the
module is not a model tool and not a learner.
"""
from __future__ import annotations

import ast
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-search-everywhere-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_search_everywhere.py", "jarvis_quick.py",
                "jarvis_settings_registry.py")

import jarvis_search_everywhere as SE  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def reset():
    SE.settings_path().parent.mkdir(parents=True, exist_ok=True)
    try:
        SE.settings_path().unlink()
    except FileNotFoundError:
        pass


SECRET = "PRIVATE-SNIPPET-WORDS"


def fakes(calls=None):
    calls = calls if calls is not None else []

    def chats(q):
        calls.append(("chats", q))
        return {"items": [{"id": "c1", "title": "Boiler service", "when": "Dec 3"},
                          {"id": "c2", "title": "Heating quote", "when": "Nov 20"}],
                "count": 2, "more": False, "snippet": SECRET}

    def facts(q):
        calls.append(("facts", q))
        return {"items": [{"id": 7, "title": "The boiler is a Worcester 30i."}],
                "count": 1, "more": False, "sensitive": 0}

    def files(q):
        calls.append(("files", q))
        return {"items": [{"title": "boiler-manual.txt", "path": "C:/docs/boiler-manual.txt"}],
                "count": 5, "more": True, "snippet": SECRET}

    def notes(q):
        calls.append(("notes", q))
        return {"items": [{"title": "Home maintenance"}], "count": 1, "more": False}

    return {"chats": chats, "facts": facts, "files": files, "notes": notes}, calls


def t_switches():
    reset()
    check("all four ON with no file", SE.switches() == {k: True for k in SE.SOURCES},
          SE.switches())
    out = SE.set_source("chats", False)
    check("one switch off, at once", SE.switches()["chats"] is False and out["chats"] is False)
    check("the others stay on", all(SE.switches()[k] for k in ("facts", "files", "notes")))
    check("it says what changed", "leaves your old chats out" in out.get("said", ""), out)
    SE.set_source("chats", True)
    check("back on, at once, no card", SE.switches()["chats"] is True)
    SE.settings_path().write_text("{not json", encoding="utf-8")
    check("a damaged file reads as ON", all(SE.switches().values()))
    SE.settings_path().write_text(json.dumps({"files": "no"}), encoding="utf-8")
    check("a key that is not a bool reads as ON", SE.switches()["files"] is True)
    try:
        SE.set_source("email", False)
        check("an unknown place is refused", False)
    except SE.Refused as exc:
        check("an unknown place is refused in words, naming the real ones",
              "old chats" in str(exc) and "notes" in str(exc), str(exc))
    reset()


def t_search_shows_names_only():
    reset()
    run, calls = fakes()
    found = SE.search("the boiler", searchers=run, hidden=False, files_tier="auto")
    check("every place is asked", [c[0] for c in calls] == list(SE.SOURCES), calls)
    check("a lead word is dropped before searching", all(q == "boiler" for _s, q in calls), calls)
    words = SE.answer_words(found)
    check("the answer names each place", all(lbl in words for lbl in
                                              ("Old chats", "Saved facts", "Files", "Notes")), words)
    check("chat titles are listed", "\"Boiler service\" (Dec 3)" in words, words)
    check("a fact is shown as saved", "Worcester 30i" in words, words)
    check("no snippet ever reaches the answer", SECRET not in words, words)
    check("no file path reaches the answer", "C:/docs" not in words, words)
    check("the rest of a group is counted", "and 4 more" in words, words)
    check("it points at History for what was said", "Open History" in words, words)
    check("the facts it used are named", found["facts"] == [7], found["facts"])
    check("listing files marks the turn as having read files", found["read_files"] is True)


def t_switched_off_places_are_not_asked():
    reset()
    SE.set_source("chats", False)
    SE.set_source("notes", False)
    run, calls = fakes()
    found = SE.search("boiler", searchers=run, hidden=False, files_tier="auto")
    check("an off place is not asked", {c[0] for c in calls} == {"facts", "files"}, calls)
    check("...and not listed", "Old chats" not in SE.answer_words(found))
    for k in SE.SOURCES:
        SE.set_source(k, False)
    found = SE.search("boiler", searchers=run, hidden=False, files_tier="auto")
    check("all off: nothing searched, and it says how to turn one on",
          not found["ok"] and "Turn one back on" in found["why"], found)
    reset()


def t_what_is_left_out_and_why():
    reset()
    run, calls = fakes()
    found = SE.search("boiler", searchers=run, hidden=True, files_tier="auto")
    check("hidden lists: only files are asked", [c[0] for c in calls] == ["files"], calls)
    check("...and it says why", SE.HIDDEN_LEFT_OUT in found["left_out"], found["left_out"])
    run, calls = fakes()
    found = SE.search("boiler", searchers=run, hidden=False, temporary=True, files_tier="auto")
    check("temporary chat: chats and facts left out",
          [c[0] for c in calls] == ["files", "notes"], calls)
    check("...and it says why", SE.TEMPORARY_LEFT_OUT in found["left_out"])
    run, calls = fakes()
    found = SE.search("boiler", searchers=run, hidden=False, memory_on=False, files_tier="auto")
    check("memory off: facts left out", "facts" not in [c[0] for c in calls], calls)
    run, calls = fakes()
    found = SE.search("boiler", searchers=run, hidden=False, files_tier="ask")
    check("reading files asks first: files left out", "files" not in [c[0] for c in calls])
    check("...and it says how to ask for them", any("find my files about boiler" in x
                                                    for x in found["left_out"]), found)

    def broken(q):
        raise RuntimeError("boom")
    run, calls = fakes()
    run["facts"] = broken
    found = SE.search("boiler", searchers=run, hidden=False, files_tier="auto")
    check("one place failing does not stop the others",
          [g["source"] for g in found["groups"]] == ["chats", "files", "notes"], found)
    check("...and the failure is named", any("Saved facts could not be searched" in x
                                             for x in found["left_out"]), found["left_out"])


def t_query_limits():
    check("one letter is refused", SE.query_problem("a") != "")
    check("too long is refused", SE.query_problem("x" * 101) != "")
    check("two letters are fine", SE.query_problem("tv") == "")
    found = SE.search("?")
    check("a refused query searches nothing", not found["ok"] and not found["groups"])


def t_notes_match_every_word():
    """"boiler service" finds a note that says "the service for the boiler":
    each word anywhere, the way old chats are matched."""
    import jarvis_notes_edit as NE
    saved = NE._chat_notes_meta, NE._chat_read
    texts = {"house.md": "Book the service for the boiler in March.",
             "van.md": "The van needs a service."}
    NE._chat_notes_meta = lambda limit=None: ([{"path": "house.md", "title": "House"},
                                    {"path": "van.md", "title": "Van"}], "")
    NE._chat_read = lambda path: (200, {"text": texts[path]})
    try:
        got = [i["title"] for i in SE._search_notes("boiler service")["items"]]
        check("two words in any order find the note", got == ["House"], got)
        got = [i["title"] for i in SE._search_notes("van service")["items"]]
        check("a word in the title counts", got == ["Van"], got)
        got = NE.chat_search_notes("boiler service")[1]["titles"]
        check("\"which notes mention\" still matches the exact phrase", got == [], got)
    finally:
        NE._chat_notes_meta, NE._chat_read = saved


def t_nothing_found():
    reset()
    empty = {k: (lambda q: {"items": [], "count": 0, "more": False}) for k in SE.SOURCES}
    words = SE.answer_words(SE.search("zebra", searchers=empty, hidden=False, files_tier="auto"))
    check("nothing found says where it looked", words.startswith("I found nothing for \"zebra\"")
          and "old chats" in words and "notes" in words, words)


def t_phrases():
    now = time.time()
    finds = {
        "search everywhere for the boiler": "the boiler",
        "search everything for tax forms": "tax forms",
        "find my passport anywhere": "my passport",
        "look everywhere for the dentist": "the dentist",
        "search all my stuff for kayak": "kayak",
        "can you search everywhere for flights": "flights",
    }
    for said, q in finds.items():
        it = Q.match(said, now)
        check(f"{said!r} is a search everywhere",
              it is not None and it.name == "search_everywhere" and it.f.get("query") == q,
              (getattr(it, "name", None), getattr(it, "f", None)))
    for said, do, src in (("leave old chats out of search everywhere", "off", "chats"),
                          ("stop searching my notes in search everywhere", "off", "notes"),
                          ("include files in search everywhere", "on", "files"),
                          ("put saved facts back in search everywhere", "on", "facts")):
        it = Q.match(said, now)
        check(f"{said!r} flips {src} {do}",
              it is not None and it.name == "search_everywhere"
              and it.f == {"do": do, "source": src}, getattr(it, "f", None))
    it = Q.match("what does search everywhere look in", now)
    check("the status question", it is not None and it.f == {"do": "status"})
    for said in ("search the web for boilers", "search my notes for boiler",
                 "find my keys", "search everywhere"):
        it = Q.match(said, now)
        check(f"{said!r} is not taken", it is None or it.name != "search_everywhere",
              getattr(it, "name", None))


def t_chat_answer_is_private():
    reset()
    old = dict(SE.SEARCHERS)
    run, _calls = fakes()
    SE.SEARCHERS.update(run)
    old_hidden, old_tier = SE._hidden, SE._files_tier
    SE._hidden = lambda: False
    SE._files_tier = lambda: "auto"
    try:
        res = Q._run_search_everywhere({"do": "find", "query": "boiler"}, False)
    finally:
        SE.SEARCHERS.clear()
        SE.SEARCHERS.update(old)
        SE._hidden, SE._files_tier = old_hidden, old_tier
    check("the answer is private", res.private is True)
    check("it names the facts it used", res.facts == [7], res.facts)
    check("it marks the turn as having read files", res.read == ["my_files"], res.read)
    check("search_everywhere changes nothing 'cancel that' could take back",
          "search_everywhere" in Q.READ_ONLY_INTENTS)
    res = Q._run_search_everywhere({"do": "off", "source": "notes"}, False)
    check("a chat sentence flips one switch", SE.switches()["notes"] is False and
          "notes out" in res.reply, res.reply)
    res = Q._run_search_everywhere({"do": "status"}, False)
    check("the status answer reads the file", "leaves your notes out" in res.reply, res.reply)
    reset()


def t_registry_rows():
    reset()
    keys = {b.key for b in R.BOOL_SETTINGS}
    want = {"search_everywhere_chats", "search_everywhere_facts",
            "search_everywhere_files", "search_everywhere_notes"}
    check("the four switches are registry rows", want <= keys, want - keys)
    it = Q.match("turn off old chats in search everywhere", time.time())
    check("'turn off old chats in search everywhere' is the registry switch",
          it is not None and it.f.get("key") == "search_everywhere_chats" and it.f.get("on") is False,
          getattr(it, "f", None))
    row = next(b for b in R.BOOL_SETTINGS if b.key == "search_everywhere_files")
    out = row.set(False)
    check("the registry setter is the module's own switch, no card",
          out.ok and SE.switches()["files"] is False, out)
    row.set(True)
    check("each row sits in the search-everywhere card",
          all(b.section == "search-everywhere" for b in R.BOOL_SETTINGS if b.key in want))
    check("the card is a Settings section", R.section_by_id("search-everywhere") is not None)
    reset()


def t_route():
    reset()
    code, out = SE.handle_get(SE.PATH)
    check("GET answers the four places", code == 200 and
          [s["id"] for s in out["sources"]] == list(SE.SOURCES), out)
    code, out = SE.handle_post(SE.PATH, {"source": "facts", "on": False})
    check("POST flips one", code == 200 and out["facts"] is False and out.get("said"), out)
    code, out = SE.handle_post(SE.PATH, {"source": "facts", "on": "no"})
    check("a non-bool is refused", code == 400)
    code, out = SE.handle_post(SE.PATH, {"source": "mail", "on": True})
    check("an unknown place is refused", code == 400 and "old chats" in out["why"])
    code, out = SE.handle_post(SE.PATH, ["x"])
    check("a body that is not an object is refused", code == 400)
    reset()


def t_not_a_tool_and_not_a_learner():
    # Read as `ast` nodes, never as text (tools/check_no_source_pins.py).
    def imports(tree):
        got = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                got |= {a.name for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.module:
                got.add(n.module)
        return got
    agent = ast.parse((HERE / "jarvis_agent.py").read_text(encoding="utf-8"))
    names = {n.id for n in ast.walk(agent) if isinstance(n, ast.Name)}
    check("the model's tool loop never names it",
          "jarvis_search_everywhere" not in imports(agent) | names)
    src = (HERE / "jarvis_search_everywhere.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    top = set()
    for n in tree.body:
        if isinstance(n, ast.Import):
            top |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            top.add(n.module)
    used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
            and isinstance(n.value, ast.Name) and n.value.id == "jarvis_auto_learn"}
    check("it imports no learner", "jarvis_intake" not in imports(tree)
          and "jarvis_auto_learn" not in top and used <= {"is_sensitive_fact"}, (top, used))
    check("it is ASCII only", all(ord(c) < 128 for c in src))
    twin = HERE.parent / "jarvis-backend" / "jarvis_search_everywhere.py"
    check("its twin is byte-identical", twin.read_bytes() == (HERE / "jarvis_search_everywhere.py")
          .read_bytes())


def main() -> int:
    for t in (t_switches, t_search_shows_names_only, t_switched_off_places_are_not_asked,
              t_what_is_left_out_and_why, t_query_limits,
              t_notes_match_every_word, t_nothing_found, t_phrases,
              t_chat_answer_is_private, t_registry_rows, t_route,
              t_not_a_tool_and_not_a_learner):
        try:
            t()
        except Exception:
            FAILED.append(t.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
