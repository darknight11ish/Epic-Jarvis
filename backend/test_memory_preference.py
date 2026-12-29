"""Facts vs preferences (the owner, 2026-12-28): a guess the owner can change.

Run: python -B backend/test_memory_preference.py
"""
import os
import sys
import tempfile

_tmp = tempfile.mkdtemp(prefix="mem-pref-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _tmp
os.environ["JARVIS_CONFIG_DIR"] = _tmp
os.environ["JARVIS_LOG_DIR"] = _tmp
import _where  # noqa: E402,F401

import jarvis_memory as M  # noqa: E402


class Emb:
    """No model: nothing is downloaded."""

    name = "fake"
    dim = 4

    def embed(self, texts):
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

PASSED = FAILED = 0


def check(name, cond, detail=""):
    global PASSED, FAILED
    PASSED, FAILED = PASSED + bool(cond), FAILED + (not cond)
    print(("ok    " if cond else "FAIL  ") + name + ("" if cond else f"   got: {detail}"))


for text in ("The owner prefers short answers", "Owner likes tea", "The owner doesn't like jazz",
             "My favourite colour is green"):
    check("preference: " + text, M.is_preference(text))
for text in ("The owner lives in Leeds", "The car looks like a van", "The dog is called Rex"):
    check("fact: " + text, not M.is_preference(text))

s = M.MemoryStore(path=os.path.join(_tmp, "memory.db"), embedder=Emb())
M.store = lambda: s
fid = s.add("The owner likes green tea", source="typed")
check("a new item is marked from its words", s.preferences_of([fid]) == {fid: True}, s.preferences_of([fid]))
code, out = M.handle_feedback({"id": fid, "kind": "preference", "on": False})
check("the owner can move it", code == 200 and out["changed"] is True
      and s.preferences_of([fid]) == {fid: False}, (code, out))
new = s.add("The owner likes mint tea", source="typed", supersedes=fid)
check("a rewording stays where the owner put it", s.preferences_of([new]) == {new: False})
check("no such fact is said", M.handle_feedback({"id": 99999, "kind": "preference"})[0] == 404)
check("on must be a yes or no",
      M.handle_feedback({"id": new, "kind": "preference", "on": "yes"})[0] == 400)

print(f"{PASSED} passed, {FAILED} failed")
sys.exit(1 if FAILED else 0)
