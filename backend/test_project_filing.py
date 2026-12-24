"""test_project_filing.py - a fact said in a project chat is filed under that
project by itself (the owner's choice of 2026-12-24, "Yes, and show them").

    python3 backend/test_project_filing.py

Uses test_auto_learn.py's world: the real memory store, chat log (its live-turn
registry), jarvis_auto_learn and jarvis_projects, and jarvis_extract's accept
functions as the patch stack writes them. No model runs; a "pass" is the list of
facts a model would have proposed.
"""
from __future__ import annotations

import shutil
import sys
import time
import traceback
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_auto_learn as T  # noqa: E402 - the world, and its require_shipped
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_projects.py", "jarvis_auto_learn.py", "jarvis_chat_log.py")
import jarvis_projects as P  # noqa: E402

A, H = T.A, T.H
PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class World(T.World):
    def __init__(self):
        super().__init__()
        self.projects = P.Projects(self.dir / "projects.db")
        P._ONE = self.projects
        self.falcon = self.project("Falcon")
        self.otter = self.project("Otter")

    def project(self, name):
        return self.projects.create({"name": name, "kind": "life"}, here=True)["id"]

    def say_in(self, text, project=None, cid=T.CID):
        """One typed message, in a project chat or (None) an ordinary one."""
        msg = {"role": "user", "content": text, "provenance": "typed"}
        msgs = list(self.history) + [msg]
        body = {"messages": msgs, "conversation_id": cid, "device": "desktop"}
        if project is not None:
            body["project"] = project
        H.record_turn(body, lane="qwen3:8b",
                      turn={"finish_reason": "stop", "answer": "ok", "tools_ran": []})
        self.history = msgs + [{"role": "assistant", "content": "ok"}]

    def ids(self, pid):
        return [f["fact"] for f in self.projects.facts(pid)]

    def accept(self, pid):
        """The owner's yes on one card, through the stack's own _accept()."""
        with closing(self.store._connect()) as c:
            row = dict(c.execute("SELECT * FROM proposals WHERE id=?", (pid,)).fetchone())
            return self.x._accept(c, self.store, row)

    def done(self):
        P._ONE = None
        super().done()


FACT = "I'm building the Falcon backup tool in Rust"
SAID = "The owner is building the Falcon backup tool in Rust"


def t_a_fact_said_in_a_project_chat_is_filed_there():
    w = World()
    try:
        w.say_in(FACT, w.falcon)
        res = w.learn([SAID])
        check("saved with no card, as before", T.saved(res), res)
        fid = res["saved"][0]
        check("... and filed under that project", w.ids(w.falcon) == [fid], w.ids(w.falcon))
        check("... not under the other one", w.ids(w.otter) == [])
        check("the other project's chats leave it out",
              P.fact_scope(w.otter, store=w.projects)["others"] == [fid])
        check("this project's chats have it",
              P.fact_scope(w.falcon, store=w.projects)["own"] == [fid])
    finally:
        w.done()


def t_an_ordinary_chat_stays_unlabelled():
    w = World()
    try:
        w.say_in(FACT)
        res = w.learn([SAID])
        check("saved", T.saved(res), res)
        check("no project labels it", w.ids(w.falcon) == [] and w.ids(w.otter) == [])
    finally:
        w.done()


def t_any_doubt_leaves_it_unlabelled():
    w = World()
    try:
        w.say_in("I'm building the Falcon tool", w.falcon)
        w.say_in("the Falcon tool is written in Rust")
        res = w.learn(["The owner is building the Falcon tool in Rust"])
        check("words from a project chat and an ordinary one: saved", T.saved(res), res)
        check("... unlabelled", w.ids(w.falcon) == [], w.ids(w.falcon))
    finally:
        w.done()
    w = World()
    try:
        w.say_in(FACT, w.falcon)
        w.say_in(FACT, w.otter)
        res = w.learn([SAID], turns=[FACT])
        check("the same words in two projects: unlabelled",
              w.ids(w.falcon) == [] and w.ids(w.otter) == [], (res, w.ids(w.falcon)))
    finally:
        w.done()
    w = World()
    try:
        w.say_in(FACT, "Falcon")           # a name, not the id the apps send
        check("a name in place of an id is not recorded",
              H.live_turn(T.CID, FACT)["project"] is None)
        w.say_in("I like tea", "0" * 32)   # an id no project has
        res = w.learn(["The owner likes tea"], turns=["I like tea"])
        check("an id with no project: saved, not filed",
              T.saved(res) and w.ids(w.falcon) == [], res)
    finally:
        w.done()


def t_remember_in_a_project_chat_is_filed():
    w = World()
    try:
        text = "Remember: the Falcon release branch is called stable"
        w.say_in(text, w.falcon)
        res = T.I.remember_from_turn([{"role": "user", "content": text}])
        out = A.after_remember(res, [{"role": "user", "content": text}],
                               conversation_id=T.CID)
        check("saved at once", bool(out.get("saved")), (res, out))
        check("... and filed", w.ids(w.falcon) == out["saved"], w.ids(w.falcon))
    finally:
        w.done()


def t_a_sensitive_fact_waits_for_a_yes_then_is_filed():
    w = World()
    try:
        w.say_in("I was diagnosed with asthma last year", w.falcon)
        res = w.learn(["The owner was diagnosed with asthma last year"])
        check("health still waits for the owner's yes", T.carded(res), res)
        check("nothing is filed while it waits",
              P.fact_scope(w.falcon, store=w.projects)["own"] == [])
        pid = next(iter(res["cards"]))
        fid = w.accept(pid)
        check("after the yes, the next project chat sees it filed",
              P.fact_scope(w.otter, store=w.projects)["others"] == [fid],
              P.fact_scope(w.otter, store=w.projects))
        check("... under the project it was said in", w.ids(w.falcon) == [fid])
        w.projects.unlabel_fact(w.falcon, fid)
        check("a label taken off is not put back",
              P.fact_scope(w.falcon, store=w.projects)["own"] == [])
    finally:
        w.done()


def t_the_switch():
    w = World()
    try:
        check("on until turned off", P.filing_on() is True)
        code, out = P.handle_post("/api/projects/filing", {"on": False}, store=w.projects)
        check("off at once, no card", code == 200 and out["on"] is False, out)
        check("the list says so",
              P.handle_get("/api/projects", store=w.projects)[1]["file_facts"] is False)
        w.say_in(FACT, w.falcon)
        res = w.learn([SAID])
        check("off: saved, not filed", T.saved(res) and w.ids(w.falcon) == [], res)
        check("a damaged switch file reads as off",
              P._filing_path().write_text("{", encoding="utf-8") and P.filing_on() is False)
        bad = P.handle_post("/api/projects/filing", {"on": "yes"}, store=w.projects)
        check("only true or false", bad[0] == 400, bad)
    finally:
        w.done()


def t_move_remove_and_forget():
    w = World()
    try:
        w.say_in(FACT, w.falcon)
        fid = w.learn([SAID])["saved"][0]
        base = f"/api/projects/{w.falcon}/facts/{fid}"
        code, out = P.handle_post(base + "/move", {"to": w.otter}, store=w.projects)
        check("moved", code == 200 and w.ids(w.falcon) == [] and w.ids(w.otter) == [fid], out)
        P.fact_scope(w.falcon, store=w.projects)
        check("... and stays moved", w.ids(w.falcon) == [])
        code, out = P.handle_post(base + "/unlabel", {}, store=w.projects)
        check("a project that does not label it says 404", code == 404, (code, out))
        base = f"/api/projects/{w.otter}/facts/{fid}"
        bad = P.handle_post(base + "/move", {"to": "0" * 32}, store=w.projects)
        check("moving to no project changes nothing",
              bad[0] == 404 and w.ids(w.otter) == [fid], bad)
        code, out = P.handle_post(base + "/unlabel", {}, store=w.projects)
        check("label removed", code == 200 and w.ids(w.otter) == [], out)
        check("... the fact itself stays", w.fact(fid)["valid_to"] is None)
        w.projects.label_fact(w.otter, fid)
        code, out = P.handle_post(base + "/forget", {}, store=w.projects)
        check("forget retires it", code == 200 and w.fact(fid)["valid_to"] is not None, out)
    finally:
        w.done()


def t_a_corrected_fact_keeps_its_label():
    w = World()
    try:
        w.say_in(FACT, w.falcon)
        fid = w.learn([SAID])["saved"][0]
        new = w.store.add_fact("The owner is building the Falcon backup tool in Go",
                               source="extracted", supersedes=fid)
        check("the newer wording takes the label",
              P.fact_scope(w.otter, store=w.projects)["others"] == [fid, new],
              P.fact_scope(w.otter, store=w.projects))
        w.projects.unlabel_fact(w.falcon, new)
        P.fact_scope(w.falcon, store=w.projects)
        check("... once: taken off, it stays off", new not in w.ids(w.falcon), w.ids(w.falcon))
    finally:
        w.done()


def t_a_deleted_project_and_a_reused_card_number():
    w = World()
    try:
        w.say_in("I was diagnosed with asthma last year", w.falcon)
        res = w.learn(["The owner was diagnosed with asthma last year"])
        pid = next(iter(res["cards"]))
        w.projects.delete(w.falcon)
        w.accept(pid)
        check("its project is gone: not filed anywhere",
              P.fact_scope(w.otter, store=w.projects)["others"] == [])
        with closing(w.store._connect()) as c:
            left = c.execute("SELECT COUNT(*) FROM project_filing").fetchone()[0]
        check("... and not tried again", left == 0, left)
        with closing(w.store._connect()) as c:
            c.execute("INSERT INTO project_filing VALUES (?,?,?)", (900, w.otter, 1.0))
            c.execute("INSERT INTO proposals (id, text, source, created, state, fact_id)"
                      " VALUES (900,'x','conversation',?,'accepted',?)", (time.time(), 1))
        A.file_project_facts(w.projects)
        check("a note left by an earlier card with the same number files nothing",
              w.ids(w.otter) == [], w.ids(w.otter))
    finally:
        w.done()


def t_labels_that_cannot_be_proved_use_no_facts():
    w = World()
    original = A.file_project_facts
    try:
        def broken(*a, **k):
            raise OSError("locked")
        A.file_project_facts = broken
        got = P.fact_scope(w.falcon, store=w.projects)
        check("a failed catch-up fails closed", got["ok"] is False and got["own"] == [], got)
    finally:
        A.file_project_facts = original
        w.done()


def _texts(rows):
    return [r.get("text") for r in rows]


def t_project_facts_can_be_kept_inside_their_project():
    import jarvis_memory as M
    w = World()
    try:
        w.say_in(FACT, w.falcon)
        fid = w.learn([SAID])["saved"][0]
        q = "Falcon backup tool Rust"
        check("as shipped, ordinary chats use project facts", P.outside_on() is True)
        P.chat_scope({})
        check("... and recall finds it", SAID in _texts(w.store.search(q)))
        w.store.pin(fid)
        P.set_outside(False)
        check("turning it off leaves filing alone", P.filing_on() and not P.outside_on())
        P.chat_scope({})
        check("an ordinary chat no longer recalls it", SAID not in _texts(w.store.search(q)))
        check("... not even pinned", SAID not in _texts(w.store.profile(topics="use")))
        check("... nor from the older fact file",
              __import__("jarvis_recall").select_facts(q, [{"text": SAID}]) == [])
        check("the owner's own lists still have it",
              SAID in _texts(w.store.search(q, every_project=True))
              and SAID in _texts(w.store.profile()))
        P.chat_scope({"project": w.otter})
        check("another project's chat does not", SAID not in _texts(w.store.search(q)))
        P.chat_scope({"project": w.falcon})
        check("its own project's chat does", SAID in _texts(w.store.search(q)))
        check("... pinned too", SAID in _texts(w.store.profile(topics="use")))
        P.chat_scope({})
        real = P.Projects._catch_up
        P.Projects._catch_up = lambda self: (_ for _ in ()).throw(OSError("locked"))
        try:
            check("labels that cannot be proved: no facts at all",
                  M.project_hidden() is None and w.store.search(q) == []
                  and w.store.profile(topics="use") == [])
        finally:
            P.Projects._catch_up = real
        P._filing_path().write_text("{oops", encoding="utf-8")
        check("a damaged switch file keeps them inside", P.outside_on() is False)
    finally:
        try:
            P._filing_path().unlink()
        except OSError:
            pass
        P.chat_scope({})
        w.done()


def t_the_switches_change_by_asking():
    import jarvis_quick as Q
    w = World()
    now = time.time()
    try:
        for said, switch, on in (
                ("keep project facts inside their project", "outside", False),
                ("don't use project facts in ordinary chats", "outside", False),
                ("use project facts in ordinary chats again", "outside", True),
                ("let ordinary chats use my project facts", "outside", True),
                ("stop filing facts under projects", "on", False),
                ("file facts under projects", "on", True),
                ("do ordinary chats use project facts?", "status", None)):
            it = Q.match(said, now)
            check(f"{said!r} is understood",
                  it is not None and it.name == "project_memory"
                  and it.f == {"switch": switch, "on": on},
                  (getattr(it, "name", None), getattr(it, "f", None)))
        Q._run_project_memory({"switch": "outside", "on": False})
        check("by asking, the switch moves", P.outside_on() is False)
        Q._run_project_memory({"switch": "outside", "on": True})
        check("... and back", P.outside_on() is True)
    finally:
        try:
            P._filing_path().unlink()
        except OSError:
            pass
        w.done()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    shutil.rmtree(T._TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
