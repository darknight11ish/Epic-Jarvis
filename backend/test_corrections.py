"""jarvis_corrections: the private notebook of corrections. No model, no network.

    python3 test_corrections.py
"""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_corrections.py")
TMP = Path(tempfile.mkdtemp(prefix="jarvis-corrections-"))
os.environ["JARVIS_CORRECTIONS_DB"] = str(TMP / "corrections.db")
import jarvis_corrections as C  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


ON = {"learning": {"keep_corrections": "on"}}
OFF = {"learning": {"keep_corrections": "off"}}

# the switch
check("missing key is off", C.mode({}) == "off")
check("odd value is off", C.mode({"learning": {"keep_corrections": "yes"}}) == "off")
check("on is read", C.mode({"learning": {"keep_corrections": " On "}}) == "on")

# off writes nothing
r = C.record("when is the bin day?", "Tuesday.", source="wrong_mark", framework=OFF)
check("off saves nothing", r["saved"] is False and C.count() == 0, str(r))

# on saves one row
r = C.record("when is the bin day?", "Tuesday.", source="wrong_mark", framework=ON)
check("on saves", r["saved"] is True and C.count() == 1, str(r))
rid = r["id"]

# same pair is kept once; a wanted answer fills in, never overwrites
r2 = C.record("when is the bin day?", "Tuesday.", "Thursday.", source="owner_words", framework=ON)
check("duplicate kept once, wanted filled in",
      r2["saved"] is False and C.count() == 1 and C.examples()[0]["good"] == "Thursday.")
C.record("when is the bin day?", "Tuesday.", "Friday.", source="owner_words", framework=ON)
check("wanted answer never overwritten", C.examples()[0]["good"] == "Thursday.")

# refusals
check("private chat never kept",
      C.record("q", "a", source="retry", private=True, framework=ON)["saved"] is False)
check("unknown source refused",
      C.record("q", "a", source="web_page", framework=ON)["ok"] is False)
check("missing answer is not kept",
      C.record("q", "", source="retry", framework=ON)["saved"] is False)
check("too long is refused, not cut",
      C.record("x" * (C.MAX_QUESTION + 1), "a", source="retry", framework=ON)["ok"] is False)
check("non-text is refused", C.record(["q"], "a", source="retry", framework=ON)["ok"] is False)

# reading works with the switch off; forget one, forget all
check("reading works when off", len(C.examples()) == 1)
C.record("q2", "a2", source="retry", framework=ON)
check("forget one", C.forget(rid) is True and C.count() == 1 and C.forget(rid) is False)
check("forget all", C.forget_all() == 1 and C.count() == 0)

# cap drops the oldest
old = C.MAX_ROWS
C.MAX_ROWS = 3
for i in range(5):
    C.record(f"q{i}", "a", source="retry", framework=ON)
qs = [e["question"] for e in C.examples()]
check("cap keeps the newest", qs == ["q4", "q3", "q2"], str(qs))
C.MAX_ROWS = old

# export is local and complete
out = TMP / "out.jsonl"
n = C.export_jsonl(out)
check("export writes every row", n == 3 and len(out.read_text(encoding="utf-8").splitlines()) == 3)

# nothing here opens a socket: watch a full round of calls with sockets refused
import socket
_real = socket.socket


def _refuse(*a, **k):
    raise AssertionError("a socket was opened")


socket.socket = _refuse
try:
    ok = True
    try:
        C.record("net q", "net a", source="retry", framework=ON)
        C.examples()
        C.count()
        C.export_jsonl(TMP / "net.jsonl")
        C.forget_all()
    except AssertionError:
        ok = False
finally:
    socket.socket = _real
check("no call opens a network socket", ok)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
