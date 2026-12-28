"""The one search box (jarvis_unified_search.py) and meaning search for old
chats (jarvis_chat_meaning.py), 2026-12-27."""
import json
import os
import sys
import tempfile
import time
import traceback
from contextlib import closing
from pathlib import Path

import _where  # noqa: F401  (puts the backend on the path)

_TMP = Path(tempfile.mkdtemp(prefix="unified-search-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP)

_where.require_shipped("jarvis_unified_search.py")
_where.require_shipped("jarvis_chat_meaning.py")
import jarvis_chat_log as CL        # noqa: E402
import jarvis_chat_meaning as CM    # noqa: E402
import jarvis_search_everywhere as SE  # noqa: E402
import jarvis_unified_search as US  # noqa: E402

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"\n        {detail}"))


class Toy:
    """A stand-in meaning model: three "topics", so a test can say what is
    close in meaning without a real model."""
    semantic = True
    name = "toy-1"
    TOPICS = (("heating", "boiler", "warm", "radiator", "energy"),
              ("car", "engine", "tyre", "van", "drive"),
              ("cake", "chat-bake-0001", "flour", "oven", "recipe"))

    def embed(self, texts):
        out = []
        for t in texts:
            low = t.lower()
            v = [float(sum(low.count(w) for w in topic)) for topic in self.TOPICS]
            out.append(v + [0.05])
        return out

    embed_query = embed


def make_log(folder: Path):
    log = CL.ChatLog(folder / "chat-history.db", folder / "chat-history.json",
                     lambda: b"k" * 32)
    return log


def add_chat(log, cid, title, rows):
    aead = log._cipher()
    with closing(log._connect()) as c:
        with c:
            c.execute("INSERT INTO conversations (id, title, started, updated, kind)"
                      " VALUES (?,?,?,?, 'chat')",
                      (cid, log._seal(aead, title.encode(), log._aad(cid, "title")),
                       time.time(), time.time()))
            for idx, (role, text) in enumerate(rows):
                c.execute("INSERT INTO turns (conversation_id, idx, at, role, text)"
                          " VALUES (?,?,?,?,?)",
                          (cid, idx, time.time(), role,
                           log._seal(aead, text.encode(), log._aad(cid, idx))))


def vector_rows(log):
    with closing(log._connect()) as c:
        return c.execute("SELECT conversation_id, idx, v FROM chat_vectors").fetchall()


def fresh(name):
    folder = _TMP / name
    folder.mkdir(parents=True, exist_ok=True)
    log = make_log(folder)
    add_chat(log, "chat-house-0001", "Winter plans",
             [("user", "how can I keep the house warm and spend less on energy"),
              ("assistant", "bleed each radiator and service the boiler")])
    add_chat(log, "chat-bake-0001", "Birthday", [("user", "a recipe for a cake, how long in the oven")])
    CM.settings_path().unlink(missing_ok=True)
    return log


def only(kind):
    return {"types": [kind], "hidden": False, "files_tier": "auto", "memory_on": True}


def t_meaning_finds_an_idea():
    log = fresh("a")
    got = US.search("heating ideas", context={"chat_log": log, "embedder": Toy()}, **only("chats"))
    ids = [r["id"] for r in got["results"]]
    check("a chat that never says the words is found by meaning", ids == ["chat-house-0001"], got)
    r = got["results"][0]
    check("it says it matched by meaning", r["why"] == "meaning", r)
    check("it shows the closest passage",
          "warm" in r["snippet"] or "radiator" in r["snippet"], r)
    check("progress is reported", got["meaning"]["ready"] == got["meaning"]["total"] == 3,
          got["meaning"])


def t_words_and_meaning_together():
    log = fresh("b")
    got = US.search("cake recipe", context={"chat_log": log, "embedder": Toy()}, **only("chats"))
    r = got["results"][0]
    check("a word match that is also close in meaning says both", r["why"] == "both", r)
    check("the matched words are listed", set(r["matched"]) == {"cake", "recipe"}, r)


def t_fingerprints_are_sealed():
    log = fresh("c")
    CM.index(log, Toy())
    raw = log.db_path.read_bytes()
    rows = vector_rows(log)
    check("a fingerprint per message", len(rows) == 3, rows)
    check("none holds plain numbers",
          all(CM._unpack(bytes(v)[:16]) != CM._unpack(b"") for _, _, v in rows)
          and b"radiator" not in raw, "")
    wrong = make_log(log.db_path.parent)
    wrong._provider = lambda: b"z" * 32
    try:
        opened = CM.scores(wrong, Toy(), [1.0, 0.0, 0.0, 0.0])
    except Exception:
        opened = {}
    check("another key opens nothing", opened == {}, opened)


def t_deleting_drops_fingerprints():
    log = fresh("d")
    CM.index(log, Toy())
    with closing(log._connect()) as c:
        with c:
            c.execute("DELETE FROM turns WHERE conversation_id='chat-house-0001' AND idx=0")
    check("deleting a message drops its fingerprint",
          sorted((r[0], r[1]) for r in vector_rows(log)) == [("chat-bake-0001", 0), ("chat-house-0001", 1)],
          vector_rows(log))
    with closing(log._connect()) as c:
        with c:
            c.execute("UPDATE turns SET text=? WHERE conversation_id='chat-bake-0001' AND idx=0", (b"x",))
    check("rewriting a message drops its fingerprint",
          [(r[0], r[1]) for r in vector_rows(log)] == [("chat-house-0001", 1)], vector_rows(log))
    log.delete("chat-house-0001")
    check("deleting the chat drops the rest", vector_rows(log) == [], vector_rows(log))


def t_switch_off_deletes_all():
    log = fresh("e")
    CM.index(log, Toy())
    out = CM.set_enabled(False, log=log)
    check("off deletes every fingerprint at once", vector_rows(log) == [], out)
    got = US.search("heating ideas", context={"chat_log": log, "embedder": Toy()}, **only("chats"))
    check("and nothing is found by meaning", got["results"] == [] and vector_rows(log) == [], got)
    CM.set_enabled(True, log=log)
    check("on again", CM.enabled() is True)
    CM.settings_path().write_text("{broken", encoding="utf-8")
    check("a damaged switch file reads as off", CM.enabled() is False)
    CM.settings_path().unlink()


def t_places_left_out():
    calls = []

    def fake(kind):
        def run(q, words, ctx):
            calls.append((kind, ctx["depth"]))
            return [US._item(kind, kind, "boiler " + kind, "", 100, None, words, {"kind": kind})]
        return run
    run = {k: fake(k) for k, _, _ in US.KINDS}
    ask = dict(searchers=run, context={"embedder": None}, files_tier="auto", memory_on=True)
    got = US.search("boiler", hidden=False, **ask)
    check("quick skips the deep places",
          [k for k, _ in calls] == ["chats", "facts", "notes", "files"], calls)
    calls.clear()
    got = US.search("boiler", depth="deep", hidden=False, **ask)
    check("deep asks every place", [k for k, _ in calls] == [k for k, _, _ in US.KINDS], calls)
    calls.clear()
    got = US.search("boiler", depth="deep", hidden=True, **ask)
    check("hidden leaves only file names", calls == [("files", "quick")], calls)
    why = {r["id"]: r["why_not"] for r in got["types"]}
    check("and says why", "hidden" in why["chats"] and "hidden" in why["email"], why)
    calls.clear()
    US.search("boiler", depth="deep", hidden=False, **dict(ask, files_tier="ask"))
    check("reading files asks first: files and recordings out",
          "files" not in [k for k, _ in calls] and "recordings" not in [k for k, _ in calls], calls)
    calls.clear()
    US.search("boiler", hidden=False, **dict(ask, memory_on=False))
    check("memory off leaves facts out", "facts" not in [k for k, _ in calls], calls)
    calls.clear()
    SE.set_source("notes", False)
    US.search("boiler", hidden=False, **ask)
    check("a place off in Search everywhere is off here", "notes" not in [k for k, _ in calls],
          calls)
    SE.set_source("notes", True)
    calls.clear()
    US.search("boiler", types=["facts"], hidden=False, **ask)
    check("the type filter asks only those", [k for k, _ in calls] == ["facts"], calls)
    got = US.search("boiler", since=200, hidden=False, **ask)
    check("the date filter drops older results", got["results"] == [], got["results"])
    got = US.search("boiler", until=200, hidden=False, **ask)
    check("and keeps ones inside it", len(got["results"]) == 4, got["results"])


def t_a_broken_place():
    def boom(q, words, ctx):
        raise RuntimeError("secret words here")
    got = US.search("boiler", searchers={"chats": boom, "facts": lambda *a: [],
                                          "notes": lambda *a: [], "files": lambda *a: []},
                    hidden=False, files_tier="auto", memory_on=True, context={"embedder": None})
    row = got["types"][0]
    check("a place that fails says so and the rest answer",
          got["ok"] and "could not be searched" in row["why_not"]
          and "secret" not in row["why_not"], row)


def t_routes():
    code, body = US.handle_get("/api/find")
    check("GET lists the places", code == 200 and body["chats_by_meaning"] is True
          and [t["id"] for t in body["types"]][:2] == ["chats", "facts"], body)
    code, body = US.handle_post("/api/find", {"q": "a"})
    check("a one-letter search is refused in words", code == 200 and body["ok"] is False, body)
    code, body = US.handle_post("/api/find", {"q": 5})
    check("q must be words", code == 400, body)
    code, body = US.handle_post("/api/find/settings", {"chats_by_meaning": "no"})
    check("the switch must be true or false", code == 400, body)
    code, body = US.handle_post("/api/nope", {})
    check("an unknown route is 404", code == 404, body)


def t_ascii_and_twin():
    for name in ("jarvis_unified_search.py", "jarvis_chat_meaning.py"):
        here = Path(_where.__file__).parent / name
        check(f"{name} is ASCII only", here.read_bytes().isascii())
        twin = Path(_where.__file__).parent.parent / "jarvis-backend" / name
        if twin.exists():
            check(f"{name} twin is byte-identical", twin.read_bytes() == here.read_bytes())


def main() -> int:
    for t in (t_meaning_finds_an_idea, t_words_and_meaning_together, t_fingerprints_are_sealed,
              t_deleting_drops_fingerprints, t_switch_off_deletes_all, t_places_left_out,
              t_a_broken_place, t_routes, t_ascii_and_twin):
        try:
            t()
        except Exception:
            FAILED.append(t.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
