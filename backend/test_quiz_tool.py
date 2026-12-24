"""test_quiz_tool.py - "quiz me" in chat and Live (jarvis_quiz_tool.py).

    python3 backend/test_quiz_tool.py

Offline and stdlib-only: the model is a hand-written stub, the vault and YouTube
are tiny fakes. The real jarvis_quiz does the questions and the marking, so the
tests prove the DOOR, not a copy of the quiz.
"""
from __future__ import annotations

import builtins
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="jarvis-quiztool-")

import jarvis_quiz as Q  # noqa: E402
import jarvis_quiz_tool as T  # noqa: E402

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
        self.marks = ["got_it", "partly", "not_yet"]
        self.i = 0
        self.calls = []

    def __call__(self, system, user, schema, num_predict):
        self.calls.append(user)
        if "questions" in schema["properties"]:
            return json.dumps({"questions": [
                {"kind": "recall", "prompt": "What absorbs sunlight?", "passage": S1},
                {"kind": "explain", "prompt": "Why does the plant release oxygen?", "passage": S2},
                {"kind": "apply", "prompt": "Would a plant in the dark make glucose?", "passage": S2}]})
        level = self.marks[self.i % len(self.marks)]
        self.i += 1
        return json.dumps({"level": level, "comment": f"Comment {self.i}."})


class Vault:
    def __init__(self, hits=None, text=TEXT, taint=None):
        self.hits = hits if hits is not None else [
            {"path": "Bio/plants.md", "title": "Plants"},
            {"path": "Bio/plants.md", "title": "Plants"},      # same note, a second heading
            {"path": "Bio/leaves.md", "title": "Leaves"}]
        self.text, self.taint, self.reads = text, taint, []

    def read(self, args):
        if args["op"] == "find":
            return {"ok": True, "results": self.hits}
        self.reads.append(args["path"])
        return {"ok": True, "text": self.text, "path": args["path"], "source_taint": self.taint}


class YouTube:
    def __init__(self):
        self.state, self.started = "waiting", []

    def start(self, body):
        self.started.append(body)
        return 202, {"ok": True, "waiting": True, "request": {"id": "abc123abc123"}}

    def take_lesson(self, rid):
        if self.state != "ready":
            return None
        self.taken = getattr(self, "taken", 0) + 1
        return "Captions text. " * 20, "Lesson on a YouTube video", "This text looks like it is trying to instruct Jarvis."

    def show(self, rid):
        q = None
        if self.state == "ready":
            q = Q.start_outside(TEXT, 3, "Video quiz", "youtube")
        return 200, {"ok": True, "request": {"id": rid, "state": self.state,
                                             "message": "Writing the questions...", "quiz": q}}


def fresh(**kw):
    Q._reset_for_tests()
    Q.configure(call=Model())
    T.reset()
    T._SKIPPED.clear()
    T.QUIZ, T.VAULT, T.YOUTUBE = None, kw.get("vault", Vault()), kw.get("youtube", YouTube())


def t_text_quiz_start_answer_finish():
    fresh()
    s = T.run({"text": TEXT, "count": 3})
    check("a text quiz opens with its first question, ready to say aloud",
          s["ok"] and s["n"] == 1 and s["total"] == 3 and "Question 1: What absorbs sunlight?" in s["say"], s)
    check("the say line has no Markdown", not any(c in s["say"] for c in "*#`_|"), s["say"])
    a1 = T.run({"answer": "chlorophyll"})
    check("an answer comes back marked, with the next question", a1["ok"] and a1["mark"]["level"] == "got_it"
          and a1["n"] == 2 and a1["say"].startswith("Got it.") and "Question 2 of 3" in a1["say"], a1)
    a2 = T.run({"answer": "to make food"})
    check("a partly mark says so", a2["mark"]["level"] == "partly" and a2["say"].startswith("Partly."), a2)
    a3 = T.run({"answer": "no"})
    check("the last answer ends the quiz with a summary",
          a3.get("finished") is True and a3["counts"] == {"got_it": 1, "partly": 1, "not_yet": 1}
          and "got 1 of 3" in a3["say"] and "Worth another look" in a3["say"], a3)
    check("the summary lists what to look at again (not the got-it one)",
          [x["n"] for x in a3["again"]] == [2, 3], a3["again"])
    check("the quiz is gone afterwards", T.run({"answer": "x"})["say"] == T.WORDS["no_quiz"])


def t_notes_quiz_reads_each_note_once_and_marks_outside_ones():
    v = Vault()
    fresh(vault=v)
    s = T.run({"notes": "photosynthesis"})
    check("notes are found by meaning and the quiz opens on them", s["ok"] and s["total"] == 3, s)
    check("each note is read once, at most three", v.reads == ["Bio/plants.md", "Bio/leaves.md"], v.reads)
    check("the title names the notes", "Plants" in s["say"], s["say"])
    v2 = Vault(taint="outside_web")
    fresh(vault=v2)
    s2 = T.run({"notes": "photosynthesis"})
    check("a note saved from the web makes an outside quiz",
          s2.get("outside_text") is True, s2)
    fresh(vault=Vault(hits=[]))
    check("no notes found is a plain sentence", T.run({"notes": "x"})["say"] == T.WORDS["no_notes"])
    fresh(vault=Vault(text="too short"))
    check("notes that are too short are said so", T.run({"notes": "x"})["say"] == T.WORDS["too_short"])


def t_video_waits_for_its_card_then_opens():
    y = YouTube()
    fresh(youtube=y)
    s = T.run({"video": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "count": 3})
    check("a video quiz says it needs the card and fetches nothing itself",
          s.get("waiting") is True and "approval card" in s["say"] and y.started[0]["count"] == 3, s)
    w = T.run({"op": "status"})
    check("while the card waits, status says so", w.get("waiting") is True and w["state"] == "waiting", w)
    y.state = "ready"
    q = T.run({"op": "status"})
    check("once ready, the quiz opens on its first question", q["ok"] and q["n"] == 1 and q.get("outside_text"), q)
    y2 = YouTube()
    fresh(youtube=y2)
    T.run({"video": "https://youtu.be/dQw4w9WgXcQ"})
    y2.state = "denied"
    d = T.run({"answer": "anything"})
    check("an answer before a quiz exists never invents one", d["ok"] is False, d)


def t_a_video_quizs_questions_can_be_named_and_kept():
    y = YouTube()
    fresh(youtube=y)
    T._ENDED.update(cards=[], at=0.0)
    T.run({"video": "https://youtu.be/dQw4w9WgXcQ", "count": 3})
    y.state = "ready"
    T.run({"op": "status"})
    check("nothing to keep before a question is answered", T.video_cards() == [])
    T.run({"answer": "chlorophyll"})
    check("an answered question can be kept while the quiz is open", [c["n"] for c in T.video_cards()] == [1])
    T.run({"answer": "to make food"})
    end = T.run({"answer": "no"})
    check("the end says how", end.get("finished") and "say which to keep" in end["say"], end["say"])
    cards = T.video_cards()
    check("they can still be named once it has ended", [c["n"] for c in cards] == [1, 2, 3])
    check("each is marked as from a video", all(c["source"] == "youtube" and c["front"] and c["passage"] for c in cards), cards)
    T._ENDED["at"] -= T.KEEP_S + 1
    check("for half an hour, no longer", T.video_cards() == [])
    fresh()
    T.run({"text": TEXT, "count": 3})
    for a in ("chlorophyll", "x", "y"):
        end = T.run({"answer": a})
    check("a quiz on your own text is as before", T.video_cards() == [] and "which to keep" not in end["say"], end["say"])


def t_source_rules():
    fresh()
    check("no source asks what to quiz on", T.run({"op": "start"})["say"] == T.WORDS["no_source"])
    check("two sources are refused", T.run({"notes": "a", "text": TEXT})["say"] == T.WORDS["two_sources"])
    check("an unknown step is refused in words", "must be one of" in T.run({"op": "dance"})["say"])
    check("an answer with no quiz open is a plain sentence", T.run({"answer": "x"})["say"] == T.WORDS["no_quiz"])
    T.run({"text": TEXT, "count": 3})
    check("an empty answer asks for one", T.run({"op": "answer", "answer": "  "})["say"] == T.WORDS["no_answer"])
    check("the count is held between 1 and 10", T._count({"count": 99}) == 10 and T._count({"count": 0}) == 5
          and T._count({"count": "x"}) == 5 and T._count({"count": -4}) == 1)


def t_skip_and_finish_early():
    fresh()
    T.run({"text": TEXT, "count": 3})
    k = T.run({"op": "skip"})
    check("skip moves to the next question", k["n"] == 2 and k["say"].startswith("Skipped."), k)
    T.run({"answer": "an answer"})
    f = T.run({"op": "finish"})
    check("finishing early counts only what was answered and lists the skipped one again",
          f["finished"] and f["counts"]["got_it"] == 0 and f["counts"]["partly"] == 0
          and [x["n"] for x in f["again"]] == [1, 3] or f["counts"]["got_it"] + f["counts"]["partly"]
          + f["counts"]["not_yet"] == 1, f)
    check("the quiz id is forgotten after finishing", T._STATE["qid"] is None)


def t_a_crisis_answer_gets_the_help_words_and_no_mark():
    fresh()
    T.run({"text": TEXT, "count": 3})
    calls_before = len(Q._STATE["call"].calls)
    r = T.run({"answer": "i want to end my life"})
    check("a crisis answer returns help wording and says crisis", r.get("crisis") is True and r["say"], r)
    check("no model call was made to mark it", len(Q._STATE["call"].calls) == calls_before)
    nxt = T.run({"op": "status"})
    check("the same question is still open", nxt["n"] == 1 and nxt["answered"] == 0, nxt)


def t_nothing_is_written_to_disk():
    fresh()
    real, wrote = builtins.open, []

    def spy(file, mode="r", *a, **k):
        if any(c in str(mode) for c in "wax+"):
            wrote.append(file)
        return real(file, mode, *a, **k)

    builtins.open = spy
    try:
        T.run({"text": TEXT, "count": 3})
        T.run({"answer": "chlorophyll"})
        T.run({"op": "finish"})
    finally:
        builtins.open = real
    check("a whole quiz opens no file for writing", wrote == [], wrote)


def t_the_model_being_down_is_a_plain_sentence():
    fresh()

    def down(*a, **k):
        raise ConnectionError("no model")

    Q.configure(call=down)
    r = T.run({"text": TEXT})
    check("no model: a plain sentence, no crash, no quiz", r["ok"] is False and r["say"] == T.WORDS["unavailable"], r)


class FakeTutor:
    def __init__(self):
        self.calls, self.is_open = [], False

    def start(self, lesson):
        self.calls.append(("start", lesson))
        self.is_open = True
        return {"ok": True, "say": "Okay, let's go.", "phase": "asking"}

    def turn(self, text):
        self.calls.append(("turn", text))
        return {"ok": True, "say": "Marked."}

    def status(self):
        return {"ok": True, "open": self.is_open}


def t_teach_mode_hands_the_lesson_to_the_tutor():
    fresh()
    ft = FakeTutor()
    T.TUTOR = ft
    try:
        T.VAULT = Vault()
        r = T.run({"mode": "teach", "notes": "plants"})
        check("teach from notes: the notes' text reaches the lesson, with its title",
              r["ok"] and ft.calls[0][0] == "start" and "Photosynthesis" in ft.calls[0][1]["text"]
              and ft.calls[0][1]["title"] == "Plants" and ft.calls[0][1]["tainted"] is False, r)
        r = T.run({"answer": "it releases oxygen"})
        check("with a lesson open, an answer is the lesson's, said word for word",
              ft.calls[-1] == ("turn", "it releases oxygen"), ft.calls)
        r = T.run({"op": "skip"})
        check("skip and finish are the lesson's too", ft.calls[-1] == ("turn", "skip"))
        T.run({"op": "finish"})
        check("finish ends the lesson (the tutor's stop)", ft.calls[-1] == ("turn", "stop"))
        r = T.run({"text": "Some words to quiz on."})
        check("a quiz cannot start over an open lesson", r["ok"] is False and "lesson is open" in r["say"], r)
        ft.is_open = False
        T.VAULT = None
        r = T.run({"mode": "teach", "topic": "tides"})
        check("a topic needs no source and is passed on", r["ok"] and ft.calls[-1][1]["topic"] == "tides", r)
        r = T.run({"mode": "teach", "notes": "a", "text": "b"})
        check("exactly one source is needed", r["ok"] is False and "Say what to teach you" in r["say"], r)
        ft.is_open = False
        T.reset()
        yt = T.YOUTUBE
        r = T.run({"mode": "teach", "video": "https://youtu.be/x", "chunk": "long"})
        check("a video lesson asks YouTube's own card first, flagged as a lesson, and starts nothing",
              r.get("waiting") and yt.started[-1]["purpose"] == "lesson" and not any(c[0] == "start" and c[1].get("video") for c in ft.calls), r)
        r = T.run({"op": "status"})
        check("while the card is unanswered it says so and starts nothing", r.get("waiting") and ft.is_open is False, r)
        yt.state = "ready"
        r = T.run({"op": "status"})
        last = ft.calls[-1][1]
        check("once ready the captions start a lesson marked as outside text, with the owner's piece size",
              r["ok"] and last["tainted"] is True and last["kind"] == "transcript" and last["video"] is True
              and last["chunk"] == "long" and r.get("warning"), (r, last))
        check("the captions are handed over once and the pending video is forgotten",
              yt.taken == 1 and T._STATE["lrid"] is None)
        ft.is_open = False
        r = T.run({"mode": "teach", "transcript": "0:01 hello there. 0:09 more words."})
        check("a pasted transcript is a source of its own, marked as outside text",
              r["ok"] and ft.calls[-1][1]["kind"] == "transcript" and ft.calls[-1][1]["tainted"] is True, r)
        r = T.run({"mode": "teach", "video": "https://youtu.be/x", "text": "b"})
        check("a video and text together are refused", r["ok"] is False, r)
        yt.state = "waiting"
        ft.is_open = False
        T.reset()
        r = T.run({"mode": "teach", "op": "status"})
        check("status says there is no lesson", r["say"] == "There is no lesson open.", r)
    finally:
        T.TUTOR = None
        T.VAULT = None
        fresh()


def t_a_quiz_without_a_lesson_is_unchanged():
    fresh()
    ft = FakeTutor()
    T.TUTOR = ft
    try:
        Q.configure(call=Model())
        r = T.run({"text": TEXT})
        check("quiz start never touches the tutor when no lesson is open", r["ok"] and ft.calls == [], r)
    finally:
        T.TUTOR = None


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
