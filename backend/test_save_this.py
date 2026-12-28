"""Tests for "add this to my preferences" (jarvis_quick._ask_save_this).

The owner's ask of 2026-12-27: Atlas asks, in the chat, what to keep. Nothing
is saved until a pick. No model and no network.
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="save-this-")
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py", "jarvis_standing_rules.py")

import jarvis_quick as Q  # noqa: E402
import jarvis_standing_rules as R  # noqa: E402

passed = failed = 0


def check(name, ok):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print(("ok    " if ok else "FAIL  ") + name)


chat = [{"role": "user", "content": "use metric units when you answer"},
        {"role": "assistant", "content": "Sure."},
        {"role": "user", "content": "add this to my preferences"}]

out = Q.answer("add this to my preferences", conversation="c1", messages=chat)
check("it asks, quoting the previous message",
      out is not None and "use metric units" in out.reply and out.reply.count("?") == 1)
check("... with two choices", out is not None and len(out.choices or []) == 2)
check("... and nothing is saved yet", not R.rules())

picked = Q.answer("1", conversation="c1", messages=chat)
check("the pick saves it as a standing rule",
      picked is not None and [r["words"].lower() for r in R.rules()] == ["use metric units when you answer"])

out = Q.answer("save that preference", conversation="c2",
               messages=[{"role": "user", "content": "save that preference"}])
check("with nothing before it, it asks what to keep",
      out is not None and out.reply.startswith("What should I keep?"))

out = Q.answer("add this to my preferences", conversation="c3", messages=chat, temporary=True)
check("a temporary chat keeps nothing", out is not None and "temporary" in out.reply
      and len(R.rules()) == 1)

check("another sentence is left alone",
      Q._ask_save_this("add milk to my list", chat, "c4", 0.0, False) is None)

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
