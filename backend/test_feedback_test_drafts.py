"""A wrong-marked answer the owner chose to keep as a draft test case.

    python3 backend/test_feedback_test_drafts.py

Pins: only an answer whose current mark is wrong can be kept; the question is
required; text is refused, never cut; one draft per answer; nothing is written
by a mark alone; a draft can be listed and dropped. Real sqlite in a temp dir.
"""
import os, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _where  # noqa: F401
os.environ["JARVIS_FEEDBACK_DB"] = str(Path(tempfile.mkdtemp()) / "fb.db")
import jarvis_feedback as F

bad = []
def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        bad.append(name)

t = F.record_turn()
check("a mark alone writes no draft", F.mark(t, "wrong")["ok"] and F.test_drafts() == [])
check("needs a question", F.save_test_draft(t, "  ")["status"] == 400)
check("refuses over-long text, never cuts",
      F.save_test_draft(t, "q", "x" * (F.MAX_DRAFT_TEXT + 1))["status"] == 400)
check("a bad turn id is refused", F.save_test_draft("nope", "q")["status"] == 400)
check("an unknown turn is 404", F.save_test_draft("0" * 32, "q")["status"] == 404)
r = F.save_test_draft(t, " what is 2+2? ", "5", "4")
check("a wrong answer can be kept", r["ok"] and r["saved"], r)
d = F.test_drafts()
check("trimmed and listed", len(d) == 1 and d[0]["question"] == "what is 2+2?"
      and d[0]["answer"] == "5" and d[0]["wanted"] == "4", d)
F.save_test_draft(t, "what is 2+2 again?")
check("one draft per answer", len(F.test_drafts()) == 1
      and F.test_drafts()[0]["question"] == "what is 2+2 again?")
t2 = F.record_turn(); F.mark(t2, "right")
check("a right answer cannot be kept", F.save_test_draft(t2, "q")["status"] == 409)
t3 = F.record_turn()
check("an unmarked answer cannot be kept", F.save_test_draft(t3, "q")["status"] == 409)
F.mark(t, "right")
check("taking the mark back does not lose a kept draft, nor allow a new one",
      F.save_test_draft(t, "q")["status"] == 409 and len(F.test_drafts()) == 1)
check("a draft can be dropped", F.drop_test_draft(t) and F.test_drafts() == []
      and not F.drop_test_draft(t))
folder = Path(os.environ["JARVIS_FEEDBACK_DB"]).parent
names = sorted(p.name for p in folder.iterdir())
check("it wrote only to its own feedback file - nothing else appeared beside it",
      all(n.startswith("fb.db") for n in names), names)
t4 = F.record_turn(); F.mark(t4, "wrong")
code, out = F.handle_test_draft({"turn_id": t4, "question": "why is the sky blue?"})
check("the route handler saves and never echoes the words",
      code == 200 and out == {"ok": True, "turn_id": t4, "saved": True}, (code, out))
check("an extra field is refused", F.handle_test_draft({"turn_id": t4, "question": "q", "x": 1})[0] == 400)
check("a non-object is refused", F.handle_test_draft([1])[0] == 400)
check("an unmarked answer is refused with 409",
      F.handle_test_draft({"turn_id": F.record_turn(), "question": "q"})[0] == 409)
import ast
hud_path = Path(__file__).resolve().parent.parent / "jarvis-backend" / "jarvis_hud.py"
tree = ast.parse(hud_path.read_bytes().decode("utf-8"))
called = None
for node in ast.walk(tree):
    if isinstance(node, ast.If) and isinstance(node.test, ast.Compare) \
            and any(isinstance(c, ast.Constant) and c.value == "/api/feedback/test-draft"
                    for c in node.test.comparators):
        called = {(n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", ""))
                  for n in ast.walk(node) if isinstance(n, ast.Call)}
check("the route is in the HUD", called is not None)
check("the route checks origin and token and calls the handler",
      bool(called) and {"_origin_ok", "_token_ok", "handle_test_draft"} <= called, called)

# --- corrections notebook: a kept wrong answer is also a labelled example ---
import tempfile as _tf
os.environ["JARVIS_CORRECTIONS_DB"] = str(Path(_tf.mkdtemp()) / "c.db")
import jarvis_corrections as C
_real_mode = C.mode
tc = F.record_turn(); F.mark(tc, "wrong", reason=None, correction="It is 4")
C.mode = lambda framework=None: "off"
F.save_test_draft(tc, "what is 2+2?", "5", "")
check("switch off: the draft is kept, the notebook is not", len(F.test_drafts()) >= 1 and C.count() == 0)
C.mode = lambda framework=None: "on"
r = F.save_test_draft(tc, "what is 2+2?", "5", "")
ex = C.examples()
check("switch on: question, bad answer and typed correction are kept",
      r["ok"] and len(ex) == 1 and ex[0]["bad"] == "5"
      and ex[0]["good"] == "It is 4" and ex[0]["source"] == "owner_words", ex)
tw = F.record_turn(); F.mark(tw, "wrong")
F.save_test_draft(tw, "capital of France?", "Lyon", "")
check("no words typed: kept as a plain wrong mark with no wanted answer",
      any(e["source"] == "wrong_mark" and e["good"] == "" for e in C.examples()))
n = C.count()
F.save_test_draft(tw, "capital of France?")
check("an answer-less draft adds no row", C.count() == n)
C.record = lambda *a, **k: 1 / 0
check("a notebook failure never loses the draft", F.save_test_draft(tw, "q2", "a2")["ok"])
C.mode = _real_mode
print("FAILED:" if bad else "all ok", bad)
sys.exit(1 if bad else 0)
