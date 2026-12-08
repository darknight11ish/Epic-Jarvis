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
src = Path(F.__file__).read_text()
import ast
tree = ast.parse(src)
body = "\n".join(ast.get_source_segment(src, n) or "" for n in ast.walk(tree)
                 if isinstance(n, ast.FunctionDef)
                 and n.name in ("save_test_draft", "drop_test_draft", "handle_test_draft"))
check("the draft functions were found", "test_drafts" in body, body[:80])
check("never writes to memory", "memory.db" not in body and "jarvis_memory" not in body)
t4 = F.record_turn(); F.mark(t4, "wrong")
code, out = F.handle_test_draft({"turn_id": t4, "question": "why is the sky blue?"})
check("the route handler saves and never echoes the words",
      code == 200 and out == {"ok": True, "turn_id": t4, "saved": True}, (code, out))
check("an extra field is refused", F.handle_test_draft({"turn_id": t4, "question": "q", "x": 1})[0] == 400)
check("a non-object is refused", F.handle_test_draft([1])[0] == 400)
check("an unmarked answer is refused with 409",
      F.handle_test_draft({"turn_id": F.record_turn(), "question": "q"})[0] == 409)
hud = (Path(__file__).resolve().parent.parent / "jarvis-backend" / "jarvis_hud.py").read_text()
import re
m = re.search(r'route == "/api/feedback/test-draft":(.*?)route == "/api/feedback/mark"', hud, re.S)
check("the route is in the HUD", m is not None)
blk = m.group(1) if m else ""
check("the route checks origin and token and calls the handler",
      "_origin_ok(self)" in blk and "_token_ok(self)" in blk and "handle_test_draft" in blk)
print(f"\n{len(bad)} failed")
sys.exit(1 if bad else 0)
