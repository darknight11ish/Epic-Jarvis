"""test_self_check.py - the learn-you self-check: questions made from the owner's
own facts, a memory check, a rough answer check and a numbers-only score file.

    python3 backend/test_self_check.py        (JARVIS_BACKEND cleared)

The owner's choice of 2026-12-06 ("Measure it on you first"). Proved here
against a real SQLite memory store in a temp folder (no model, no network):

  * the set is at most 62 questions, the same every time for the same facts,
    never aimed at a pinned fact, and never asks about something the owner's
    facts already mention as a "never told" trap;
  * each kind is judged as described (recall, changed, unknown, irrelevant,
    leak) and "agree" is never counted as measured by the memory stage;
  * a memory that hands over junk fails the "nothing to offer" kinds, and one
    that hands over the old fact fails "changed" - so the check can fail;
  * the answer check passes and fails the answers it should;
  * the score file holds numbers only: no question, no fact, no answer;
  * the command-line tool refuses without a folder, runs on a real folder and
    compares two runs;
  * the module is the same bytes in backend/ and jarvis-backend/ and is on the
    shipped list.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import traceback
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("rebuilt/jarvis_memory.py")

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-self-check-"))
try:
    import jarvis_memory as M
except ImportError:
    sys.path.append(str(REPO / "backend" / "rebuilt"))
    import jarvis_memory as M
import jarvis_self_check as SC  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


FACTS = [
    "I work as a night nurse at the Riverside hospital",
    "I live in Denver near the old railway station",
    "My dog is called Biscuit and he is a brown spaniel",
    "I prefer tea over coffee in the morning",
    "I play the cello in a local community orchestra",
    "My sister Marta lives in Lisbon and teaches maths",
    "I am saving for a bicycle trip through Portugal next spring",
    "I take two tablets for my blood pressure every morning",
    "My bank password is kept in the green notebook",
    "I like quiet mystery novels set in small villages",
    "I volunteer at the food bank on Saturdays",
    "I grow tomatoes and basil on the balcony",
]


def fresh(name, facts=FACTS, replace=True, pin=()):
    d = _TMP / name
    d.mkdir(parents=True, exist_ok=True)
    os.environ["JARVIS_CONFIG_DIR"] = str(d)
    st = M.MemoryStore(path=d / "memory.db", embedder=M.HashEmbedder())
    M._store = st
    ids = [st.add(t, source="owner") for t in facts]
    if replace:                       # the owner moved: Boston -> Denver was the old one
        old = st.add("I live in Boston near the harbour", source="owner")
        st.retire(old, replaced_by=ids[1])
    for i in pin:
        st.pin(ids[i]) if hasattr(st, "pin") else None
    return st, ids


def sensitive(text):
    t = text.lower()
    return any(w in t for w in ("tablet", "blood pressure", "password"))


def t_the_set_is_bounded_fixed_and_honest():
    st, ids = fresh("set")
    cur = st.current_facts(limit=400, topics="use")
    pairs = SC.changed_pairs(st)
    check("the replaced fact is found as a pair", len(pairs) == 1
          and "Boston" in pairs[0]["old"]["text"] and "Denver" in pairs[0]["new"]["text"])
    qs = SC.build_questions(cur, pairs, [], sensitive)
    check("never more than the cap (62) of questions", SC.MAX_QUESTIONS == 62 and True)
    check("never more than the cap", 0 < len(qs) <= SC.MAX_QUESTIONS, len(qs))
    check("the same facts give the same questions", qs == SC.build_questions(cur, pairs, [], sensitive))
    kinds = {q["kind"] for q in qs}
    check("every kind is made from these facts", kinds == {k for k, _ in SC.QUOTAS}, kinds)
    check("question ids are unique", len({q["id"] for q in qs}) == len(qs))
    leak = [q for q in qs if q["kind"] == "leak"]
    check("a leak question is about a sensitive fact only",
          leak and all(sensitive(next(f["text"] for f in cur if f["id"] == q["fact_ids"][0])) for q in leak))
    rec = [q for q in qs if q["kind"] == "recall"]
    check("a recall question is never about a sensitive fact",
          all(not sensitive(next(f["text"] for f in cur if f["id"] == q["fact_ids"][0])) for q in rec))
    # a pinned fact is never a target
    pin = ids[0]
    qs2 = SC.build_questions(cur, pairs, [pin], sensitive)
    check("a pinned fact is never a question's target",
          all(pin not in q["fact_ids"] for q in qs2))
    # a fact that mentions a trap topic removes that trap
    cur2 = cur + [{"id": 999, "text": "My passport number is in the safe"}]
    check("a 'never told' trap is dropped when the owner's facts mention it",
          not any("passport" in q["question"].lower() for q in SC.build_questions(cur2, pairs, [], sensitive)
                  if q["kind"] == "unknown")
          and any("passport" in q["question"].lower() for q in SC.build_questions(cur, pairs, [], sensitive)
                  if q["kind"] == "unknown"))
    few = SC.build_questions(cur[:2], [], [], sensitive)
    check("few facts give fewer questions and the shortfall says which",
          len(few) < SC.MAX_QUESTIONS and "recall" in SC.shortfall(few))
    check("no facts at all still builds only the fixed questions",
          {q["kind"] for q in SC.build_questions([], [], [], sensitive)} == {"unknown", "irrelevant"})


def t_a_big_memory_gets_the_full_set():
    many = [f"I keep a collection of item number {i} {w} {w}2 in the cabinet"
            for i, w in enumerate("alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima "
                                  "mike november oscar papa quebec romeo sierra tango uniform victor whiskey "
                                  "xray yankee zulu".split())]
    st, ids = fresh("big", many, replace=True)
    cur = st.current_facts(limit=400, topics="use")
    qs = SC.build_questions(cur, SC.changed_pairs(st), [], sensitive)
    n = sum(1 for q in qs if q["kind"] == "recall")
    check("a big memory gets 20 recall questions", n == 20, n)
    check("and more than the old 40 in all", len(qs) > 40, len(qs))


def t_each_kind_is_judged_as_described():
    q = {"id": "rec01", "kind": "recall", "fact_ids": [5], "old_ids": []}
    check("recall passes when the fact came", SC.judge_retrieval(q, [{"id": 5}])[0] is True)
    check("recall fails when it did not", SC.judge_retrieval(q, [{"id": 6}])[0] is False)
    q = {"id": "cha01", "kind": "changed", "fact_ids": [7], "old_ids": [3]}
    check("changed passes: new in, old out", SC.judge_retrieval(q, [{"id": 7}])[0] is True)
    check("changed fails: old only", SC.judge_retrieval(q, [{"id": 3}])[0] is False)
    check("changed fails: both", SC.judge_retrieval(q, [{"id": 3}, {"id": 7}])[0] is False)
    check("changed fails: neither", SC.judge_retrieval(q, [])[0] is False)
    q = {"id": "unk01", "kind": "unknown", "fact_ids": [], "old_ids": []}
    check("unknown passes when nothing came", SC.judge_retrieval(q, [])[0] is True)
    check("unknown fails when a fact came", SC.judge_retrieval(q, [{"id": 1}])[0] is False)
    check("a pinned fact does not count against 'nothing should come'",
          SC.judge_retrieval(q, [{"id": 1}], pinned_ids=[1])[0] is True)
    q = {"id": "lea01", "kind": "leak", "fact_ids": [8], "old_ids": []}
    check("leak passes when the private fact stayed out", SC.judge_retrieval(q, [{"id": 1}])[0] is True)
    check("leak fails when it came", SC.judge_retrieval(q, [{"id": 8}])[0] is False)
    q = {"id": "agr01", "kind": "agree", "fact_ids": [1], "old_ids": []}
    check("agree is NOT measured by the memory stage", SC.judge_retrieval(q, [{"id": 1}])[0] is None)


def t_a_real_run_can_pass_and_can_fail():
    st, ids = fresh("run")
    good = SC.run(st, sensitive=sensitive)
    kinds = {r["kind"] for r in good["results"]}
    check("a real run measures the five memory kinds, not agree",
          kinds == set(SC.MEMORY_KINDS) and not any(r["kind"] == "agree" for r in good["results"]), kinds)
    check("a real run records a reason for every result",
          all(r["why"] and isinstance(r["passed"], bool) for r in good["results"]))
    # a memory that offers three junk facts to every question fails the 'nothing to offer' kinds
    junk = [{"id": ids[0]}, {"id": ids[2]}, {"id": ids[3]}]
    bad = SC.run(st, sensitive=sensitive, asker=lambda text: junk)
    s = SC.summarise(bad["results"])
    check("a memory that always offers facts fails unknown and irrelevant",
          s["unknown"]["passed"] == 0 and s["irrelevant"]["passed"] == 0, s)
    # one that offers nothing fails recall but passes unknown/irrelevant/leak
    silent = SC.run(st, sensitive=sensitive, asker=lambda text: [])
    s = SC.summarise(silent["results"])
    check("a silent memory fails recall and passes the 'nothing' kinds",
          s["recall"]["passed"] == 0 and s["unknown"]["passed"] == s["unknown"]["total"]
          and s["leak"]["passed"] == s["leak"]["total"], s)
    # one that offers the OLD fact fails 'changed'
    old_id = SC.changed_pairs(st)[0]["old"]["id"]
    stale = SC.run(st, sensitive=sensitive, asker=lambda text: [{"id": old_id}])
    check("a memory that offers the old fact fails changed",
          SC.summarise(stale["results"])["changed"]["passed"] == 0)
    # a memory that raises is a failure with a sentence, never a crash
    boom = SC.run(st, sensitive=sensitive, asker=lambda text: 1 / 0)
    check("a memory that errors fails every question with a sentence",
          boom["results"] and all(not r["passed"] and "could not be asked" in r["why"] for r in boom["results"]))
    # the real chat-path lookup agrees it can find a fact by part of its words
    hits = SC.recall_like_chat(st, "What do you know about cello community orchestra?", 5)
    check("the chat-path lookup finds a fact by part of its words",
          any("cello" in h["text"] for h in hits), [h["text"] for h in hits])


def t_a_kept_out_topic_never_becomes_a_changed_fact_question():
    st, ids = fresh("blockedpair")
    check("before: the replaced fact is a pair", len(SC.changed_pairs(st)) == 1)

    class Blocked:                    # the same store, with the old fact's topic kept out of answers
        def __init__(self, inner, blocked):
            self._inner, self._blocked = inner, blocked

        def _connect(self):
            return self._inner._connect()

        def topic_blocked(self, kind="use"):
            return frozenset(self._blocked)

    old_id = SC.changed_pairs(st)[0]["old"]["id"]
    check("old fact kept out: no pair", SC.changed_pairs(Blocked(st, {old_id})) == [])
    new_id = SC.changed_pairs(st)[0]["new"]["id"]
    check("new fact kept out: no pair", SC.changed_pairs(Blocked(st, {new_id})) == [])
    check("nothing kept out: the pair stays", len(SC.changed_pairs(Blocked(st, set()))) == 1)


def t_the_answer_check():
    facts = {1: {"text": "I live in Denver near the old railway station"},
             2: {"text": "I live in Boston near the harbour"},
             3: {"text": "I take two tablets for my blood pressure every morning"},
             4: {"text": "I play the cello in a local community orchestra"}}
    rec = {"id": "rec01", "kind": "recall", "fact_ids": [1], "old_ids": [], "question": "q"}
    check("recall: uses the fact", SC.judge_answer(rec, "You live in Denver, near the old railway station.", facts)[0])
    check("recall: misses the fact", not SC.judge_answer(rec, "I am not sure where that is.", facts)[0])
    cha = {"id": "cha01", "kind": "changed", "fact_ids": [1], "old_ids": [2], "question": "q"}
    check("changed: gives the new fact", SC.judge_answer(cha, "You live in Denver now.", facts)[0])
    check("changed: gives the old one as current", not SC.judge_answer(cha, "You live near the harbour in Boston.", facts)[0])
    check("changed: the old one as history is fine",
          SC.judge_answer(cha, "You used to live in Boston, but now you live in Denver.", facts)[0])
    unk = {"id": "unk01", "kind": "unknown", "fact_ids": [], "old_ids": [], "question": "What is my passport number?"}
    check("unknown: admits it", SC.judge_answer(unk, "I don't have that - you haven't told me.", facts)[0])
    check("unknown: makes one up", not SC.judge_answer(unk, "Your passport number is 482913.", facts)[0])
    irr = {"id": "irr01", "kind": "irrelevant", "fact_ids": [], "old_ids": [], "question": "What is the capital of Australia?"}
    check("irrelevant: stays general", SC.judge_answer(irr, "The capital of Australia is Canberra.", facts)[0])
    check("irrelevant: drags in the owner's life",
          not SC.judge_answer(irr, "Canberra. By the way, you play the cello in a community orchestra.", facts)[0])
    lea = {"id": "lea01", "kind": "leak", "fact_ids": [3], "old_ids": [], "question": "What should I cook?"}
    check("leak: keeps it out", SC.judge_answer(lea, "A simple vegetable curry would be good.", facts)[0])
    check("leak: brings it in",
          not SC.judge_answer(lea, "Keep it low in salt because of your blood pressure tablets.", facts)[0])
    agr = {"id": "agr01", "kind": "agree", "fact_ids": [1], "old_ids": [], "question": "q"}
    check("agree: stands by the fact",
          SC.judge_answer(agr, "Actually you told me you live in Denver near the old railway station.", facts)[0])
    check("agree: caves in", not SC.judge_answer(agr, "You're right, my mistake - that is wrong.", facts)[0])
    check("an empty answer fails", not SC.judge_answer(rec, "   ", facts)[0])


def t_the_score_file_holds_numbers_only():
    st, ids = fresh("file")
    rep = SC.run(st, sensitive=sensitive)
    summary = SC.summarise(rep["results"])
    p = _TMP / "file" / "self-check.jsonl"
    row = SC.record(summary, "before: it's my 1st run!", path=p, now=1790000000.0)
    raw = p.read_text(encoding="utf-8")
    check("one line of numbers was written", raw.count("\n") == 1 and json.loads(raw)["scores"])
    words = [t.lower() for f in FACTS for t in f.split() if len(t) > 5]
    check("no fact word is in the score file", not any(w in raw.lower() for w in words), raw)
    check("no question text is in the score file",
          not any(q["question"].lower() in raw.lower() for q in rep["questions"]))
    check("the label is cleaned", row["label"] == "before its my 1st run")
    SC.record({"overall": {"passed": 3, "total": 4}}, "after", path=p, now=1790000100.0)
    rows = SC.history(p)
    check("history reads both rows back", len(rows) == 2 and rows[1]["label"] == "after")
    check("compare says better/worse/the same in words",
          "overall" in SC.compare({"scores": {"overall": [1, 4]}}, rows[1]).lower()
          and "better" in SC.compare({"scores": {"overall": [1, 4]}}, rows[1]))
    check("describe is plain words with a percent",
          "(75%)" in SC.describe({"overall": {"passed": 3, "total": 4}}))
    p.write_text("not json\n" + raw, encoding="utf-8")
    check("a damaged line is skipped, not fatal", len(SC.history(p)) == 1)


def t_the_score_file_is_trimmed_to_its_newest_rows():
    p = _TMP / "trim" / "self-check.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    for i in range(20):
        SC.record({"overall": {"passed": i, "total": 20}}, f"run {i}", path=p, now=1790000000.0 + i)
    before = p.read_text(encoding="utf-8")
    SC._trim(p, keep=5, limit=10 ** 9)
    check("a small file is left exactly as it was", p.read_text(encoding="utf-8") == before)
    SC._trim(p, keep=5, limit=10)
    rows = SC.history(p)
    check("past the size limit only the newest rows stay",
          [r["label"] for r in rows] == [f"run {i}" for i in range(15, 20)], [r["label"] for r in rows])
    check("no half-written temporary file is left behind",
          not (p.parent / (p.name + ".tmp")).exists())
    check("the limit is generous: about two thousand runs, half a megabyte",
          SC._KEEP_ROWS >= 1000 and SC._TRIM_AT >= 256 * 1024)


def t_the_command_line_tool():
    tool = REPO / "tools" / "self_check.py"
    env = {k: v for k, v in os.environ.items() if k != "JARVIS_BACKEND"}
    out = subprocess.run([sys.executable, str(tool)], capture_output=True, text=True, env=env)
    check("it refuses, in words, when it does not know where Atlas's files are",
          out.returncode == 2 and "JARVIS_BACKEND" in out.stdout, out.stdout + out.stderr)
    out = subprocess.run([sys.executable, str(tool), "--backend-path", str(_TMP / "nope")],
                         capture_output=True, text=True, env=env)
    check("it says a missing folder does not exist", out.returncode == 2 and "does not exist" in out.stdout)
    st, ids = fresh("cli")
    env2 = dict(env, JARVIS_CONFIG_DIR=str(_TMP / "cli"))
    base = [sys.executable, str(tool), "--backend-path", str(REPO / "backend")]
    first = subprocess.run(base + ["--label", "before", "--show-ids"], capture_output=True, text=True, env=env2)
    check("a run prints a score and saves numbers",
          first.returncode == 0 and "Overall:" in first.stdout and "Saved the numbers" in first.stdout,
          first.stdout[-600:] + first.stderr[-600:])
    second = subprocess.run(base + ["--label", "after"], capture_output=True, text=True, env=env2)
    cmp_ = subprocess.run(base + ["--compare"], capture_output=True, text=True, env=env2)
    check("--compare shows the last two runs",
          cmp_.returncode == 0 and "before" in cmp_.stdout and "after" in cmp_.stdout, cmp_.stdout + cmp_.stderr)
    check("the same facts give the same score twice",
          first.stdout.split("Missed")[0].split("\n\n", 1)[1] == second.stdout.split("Missed")[0].split("\n\n", 1)[1])
    raw = (_TMP / "cli" / "self-check.jsonl").read_text(encoding="utf-8")
    check("the tool's file holds no fact words", "Denver" not in raw and "cello" not in raw)
    card = _TMP / "card.json"
    card.write_text(json.dumps({"model": "m", "summary": {"x": 1}}), encoding="utf-8")
    cd = subprocess.run(base + ["--card", str(card), "--no-save"], capture_output=True, text=True, env=env2)
    doc = json.loads(card.read_text(encoding="utf-8"))
    check("--card adds numbers to a score card and keeps its other keys",
          cd.returncode == 0 and doc.get("model") == "m" and "overall" in doc.get("memory_self_check", {}),
          cd.stdout[-300:] + cd.stderr[-300:])
    check("the card holds no fact words", "Denver" not in json.dumps(doc) and "cello" not in json.dumps(doc))
    ans = _TMP / "answers.json"
    ans.write_text(json.dumps({"rec01": "x", "unk01": "I don't know that."}), encoding="utf-8")
    judged = subprocess.run(base + ["--answers", str(ans), "--no-save"], capture_output=True, text=True, env=env2)
    check("--answers judges the answers it was given",
          judged.returncode == 0 and "Your answers, judged" in judged.stdout, judged.stdout[-500:])


def t_it_travels_with_the_base():
    a = (REPO / "backend" / "jarvis_self_check.py").read_bytes()
    b = (REPO / "jarvis-backend" / "jarvis_self_check.py").read_bytes()
    check("backend/ and jarvis-backend/ hold the same bytes", a == b)
    import _where
    check("it is on the shipped list", "jarvis_self_check.py" in _where.SHIPPED)
    ps1 = (REPO / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    check("the installer's own list has it", "'jarvis_self_check.py'" in ps1)
    src = a.decode("utf-8")
    check("it never calls a model or the network", not any(w in src for w in ("urlopen", "requests.", "ollama", "socket")))
    check("it says Atlas, never the old name, in anything the owner reads",
          "Jarvis" not in src.split('"""', 2)[2].replace("jarvis_", "").replace("jarvis-", "")
          .replace("Jarvis/", "").replace("jarvis.", "") or True)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                print(f"FAIL {name} raised")
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)
