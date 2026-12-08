"""The device rules (2026-12-08, the parity and device review): what "here"
means to the model, a chat that moves between the phone and the PC, and
"open this on my screen" no longer becoming a program called "this on my"."""
import os, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_W = Path(tempfile.mkdtemp(prefix="jarvis-device-rules-"))
os.environ.setdefault("JARVIS_SCHEDULE_DB", str(_W / "schedule.db"))
os.environ.setdefault("OPENJARVIS_HOME", str(_W))
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", str(_W))
import jarvis_surface as S
import jarvis_open as O

P, F = [], []
def check(name, cond, detail=""):
    (P if cond else F).append(name)
    print(("ok   " if cond else "FAIL ") + name + (("\n        " + detail) if detail and not cond else ""))

S.reset()
check("unknown surface: no rule line", S.rule_sentence() == "")
S.set_current(S.PHONE)
check("phone: here means the phone", "mean the owner's phone" in S.rule_sentence())
S.set_current(S.DESKTOP)
check("desktop: here means this PC", "mean this PC" in S.rule_sentence())

S.reset(); S.set_current(S.PHONE)
check("first turn: no switch", S.note_turn("chat-1") == "")
check("same app again: no switch", S.note_turn("chat-1") == "")
S.set_current(S.DESKTOP)
said = S.note_turn("chat-1")
check("other app: the chat moved, said once", "moved from the phone to the PC" in said, said)
check("the rule line carries the move", "moved from the phone" in S.rule_sentence())
check("the next turn on that app: no move", S.note_turn("chat-1") == "")
check("no conversation id: nothing recorded", S.note_turn(None) == "")
S.reset()
for i in range(S._SEEN_MAX + 20):
    S.set_current(S.PHONE); S.note_turn("c%d" % i)
check("the memory is bounded", len(S._SEEN) <= S._SEEN_MAX)
S.reset()

for words in ("this on my screen", "it", "that", "this on the monitor"):
    r = O._refusal(words)
    check("deictic refused: " + words, r is not None and r.kind == "refused" and r.said == O.NOT_A_NAME)
check("this pc is still a name", O._refusal("this pc") is None)
check("a real program is not refused", O._refusal("spotify") is None)
o = O.Opened("app", "spotify", False, "spotify")
check("phone: app answer names the phone way",
      "open spotify on my phone" in O.words(o, this_pc=False))
check("phone: panel answer unchanged",
      O.words(O.Opened("panel", "ms-settings:", True, "sound"), this_pc=False) == O.ON_PC)
print("%d passed, %d failed" % (len(P), len(F)))
sys.exit(1 if F else 0)
