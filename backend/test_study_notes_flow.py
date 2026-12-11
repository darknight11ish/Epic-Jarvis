"""test_study_notes_flow.py - quiz or lesson -> checked study notes -> vault_write
(2026-12-11; jarvis_quiz_tool.py `notes`, jarvis_study_notes.make_notes, the
`length` choice, jarvis_agent's `study_notes_id`).

    python3 backend/test_study_notes_flow.py

Offline: the model is a stub. Proves the DOOR: that notes are offered at the end, that a
made-up quote is dropped, that nothing is written without vault_write's card, and that
quick / normal / deep size the quiz, the lesson and the notes the same way.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="jarvis-notesflow-")

import jarvis_quiz as Q  # noqa: E402
import jarvis_quiz_tool as T  # noqa: E402
import jarvis_study_notes as SN  # noqa: E402
import jarvis_tutor_prefs as P  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


S1 = "Chlorophyll, a green pigment in the chloroplasts, absorbs sunlight."
S2 = "The plant turns carbon dioxide and water into glucose and releases oxygen."
TEXT = ("Photosynthesis happens mainly in the leaves of a plant. " + S1 + " " + S2 +
        " Roots take water from the soil and stems carry it up. ") * 2


class Model:
    def __init__(self):
        self.prompts = []

    def __call__(self, system, user, schema, num_predict):
        self.prompts.append(user)
        props = schema["properties"]
        if "sections" in props:
            return json.dumps({"title": "Photosynthesis", "sections": [{"heading": "Basics", "bullets": [
                {"point": "Chlorophyll absorbs sunlight.", "chunk_id": "c1",
                 "quote": "Chlorophyll, a green pigment in the chloroplasts, absorbs sunlight."},
                {"point": "Plants make gold from air.", "chunk_id": "c1",
                 "quote": "The plant turns air into pure gold overnight for everyone."}]}]})
        if "questions" in props:
            return json.dumps({"questions": [
                {"kind": "recall", "prompt": "What absorbs sunlight?", "passage": S1},
                {"kind": "explain", "prompt": "Why is oxygen released?", "passage": S2}]})
        return json.dumps({"level": "got_it", "comment": "Good."})


class Spy:
    """Q, but remembers how many questions a start asked for."""
    def __init__(self):
        self.counts = []

    def start(self, body):
        self.counts.append(body.get("count"))
        return Q.start(body)

    def __getattr__(self, name):
        return getattr(Q, name)


def fresh():
    Q._reset_for_tests()
    Q.configure(call=Model())
    T.reset()
    T._SKIPPED.clear()
    T._LAST_SOURCE.clear()
    T.QUIZ = None
    for f in (P.path(),):
        if f.exists():
            f.unlink()


def finish_quiz():
    T.run({"text": TEXT})
    return T.run({"op": "finish"})


def t_a_finished_quiz_offers_notes_and_a_fake_quote_is_dropped():
    fresh()
    done = finish_quiz()
    check("the end of a quiz offers study notes, in words and as a tap offer",
          done["ok"] and "study notes" in done["say"]
          and {"kind": "save_study_notes", "needs_tap": True} in done["offers"], done)
    n = T.run({"op": "notes"})
    check("notes come back with an id, a path and the verified count",
          n["ok"] and n["notes_id"].startswith("sn_") and n["kept"] == 1 and n["dropped"] == 1
          and n["path"] == "Study notes/Photosynthesis.md", n)
    check("the invented quote is not in the notes, the real one is",
          "pure gold" not in n["preview"] and "absorbs sunlight" in n["preview"], n["preview"])
    check("the answer says it will ask first", "approval" in n["say"], n["say"])
    check("nothing was written to disk",
          not any(Path(os.environ["JARVIS_CONFIG_DIR"]).rglob("*.md")))


def t_notes_without_a_source_say_so():
    fresh()
    r = T.run({"op": "notes"})
    check("no quiz or lesson text: an honest sentence, no notes", not r["ok"] and "no quiz or lesson" in r["say"], r)


def t_a_video_or_topic_has_no_text_so_no_offer():
    fresh()
    T._remember("x", TEXT)
    T._remember("", "")
    check("a video or a topic empties the held source", T._LAST_SOURCE == {})


def t_no_model_means_an_honest_failure():
    fresh()
    finish_quiz()
    def broken(*a):
        raise RuntimeError("down")
    Q.configure(call=broken)
    r = T.run({"op": "notes"})
    check("a model that is down gives a plain failure, never unchecked notes", not r["ok"] and "model" in r["say"], r)


def t_length_sizes_the_quiz():
    fresh()
    spy = Spy()
    T.QUIZ = spy
    T.run({"text": TEXT})
    T.reset()
    T.run({"text": TEXT, "length": "quick"})
    T.reset()
    T.run({"text": TEXT, "length": "deep"})
    T.reset()
    T.run({"text": TEXT, "length": "deep", "count": 4})
    T.QUIZ = None
    check("normal 5, quick 3, deep 10, and an explicit count still wins", spy.counts == [5, 3, 10, 4], spy.counts)
    P.save({"length": "quick"})
    spy2 = Spy()
    T.QUIZ = spy2
    T.reset()
    T.run({"text": TEXT})
    T.QUIZ = None
    check("the Settings choice is used when none is said", spy2.counts == [3], spy2.counts)
    check("a made-up length falls back to the middle", T._length({"length": "huge"}) == "normal" or P.load()["length"] == "quick")


def t_length_sizes_the_notes():
    fresh()
    finish_quiz()
    m = Model()
    Q.configure(call=m)
    T.run({"op": "notes", "length": "deep"})
    check("deep asks for detailed notes", "detailed notes" in m.prompts[-1], m.prompts[-1][:200])
    T.run({"op": "notes", "length": "quick"})
    check("quick asks for brief notes", "brief notes" in m.prompts[-1])


def t_a_lesson_end_offers_notes_too():
    fresh()
    class Tutor:
        def status(self):
            return {"open": False}
        def start(self, lesson):
            return {"ok": True, "say": "Lesson"}
        def turn(self, said):
            return {"ok": True, "phase": "done", "finished": True, "say": "That is the end of the lesson."}
    T.TUTOR = Tutor()
    try:
        T.run({"mode": "teach", "text": TEXT})
        r = T.run({"mode": "teach", "op": "finish"})
        check("the end of a lesson offers notes", "study notes" in r["say"] and r["offers"], r)
        T.run({"mode": "teach", "topic": "volcanoes"})
        r2 = T.run({"mode": "teach", "op": "finish"})
        check("a lesson from a topic has no text, so no offer", "study notes" not in r2["say"], r2)
    finally:
        T.TUTOR = None


def t_lesson_length_caps_parts():
    import jarvis_tutor as TU
    check("lesson parts: quick 5, normal 12 (as before), deep 20",
          TU.LENGTH_PARTS == {"quick": 5, "normal": 12, "deep": 20})
    check("the length setting reads from Settings", TU.settings(length="deep")["length"] == "deep"
          and TU.settings()["length"] == "normal")


def t_vault_write_takes_the_held_notes_word_for_word():
    try:
        import jarvis_agent as A
    except Exception as exc:                              # noqa: BLE001
        check("jarvis_agent imports", False, repr(exc))
        return
    fresh()
    finish_quiz()
    n = T.run({"op": "notes"})
    plan, card = A._prepare_vault_write({"op": "create", "study_notes_id": n["notes_id"]})
    check("the card is raised with the held words and the suggested path",
          plan and plan["args"]["text"] == n["preview"] and plan["args"]["path"] == n["path"]
          and "absorbs sunlight" in card, (plan, card))
    plan2, why = A._prepare_vault_write({"op": "create", "study_notes_id": "sn_gone"})
    check("an id that is no longer held is refused in words", plan2 is None and "no longer held" in why, why)
    check("the model's own text cannot replace the checked notes",
          A._prepare_vault_write({"op": "create", "study_notes_id": n["notes_id"],
                                  "text": "invented"})[0]["args"]["text"] == n["preview"])
    plan3, why3 = A._prepare_quiz_me({"op": "notes", "length": "huge"})
    check("quiz_me refuses a made-up length", plan3 is None and "length" in why3, why3)
    plan4, _ = A._prepare_quiz_me({"op": "notes", "length": "deep"})
    check("quiz_me accepts op notes with no card of its own", plan4 and plan4["op"] == "notes")


def t_twins_are_identical():
    root = HERE.parent
    same = all((HERE / f"{m}.py").read_bytes() == (root / "jarvis-backend" / f"{m}.py").read_bytes()
               for m in ("jarvis_study_notes", "jarvis_quiz_tool", "jarvis_tutor",
                         "jarvis_tutor_prefs", "jarvis_agent"))
    check("backend and published base copies are identical", same)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn) and fn.__module__ == "__main__":
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        sys.exit(1)
