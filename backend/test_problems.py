"""test_problems.py - Atlas reads its own logs and says what went wrong.

The owner's ask of 2026-12-23. jarvis_problems reads a FAKE log folder made
here, never the real one.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import _where  # noqa: E402
import jarvis_problems as P  # noqa: E402
import jarvis_quick as Q  # noqa: E402

_where.require_shipped("jarvis_problems.py", "jarvis_quick.py")

passed, failed = 0, []


def check(name, ok, got=None):
    global passed
    if ok:
        passed += 1
        print("ok   ", name)
    else:
        failed.append(name)
        print("FAIL ", name, "" if got is None else repr(got)[:400])


TRACE = '''2026-12-23 10:00:00 [jarvis] starting the backend
Traceback (most recent call last):
  File "C:\\\\Users\\\\someone\\\\backend\\\\jarvis_fake.py", line 4, in run
    boom()
  File "C:\\\\Users\\\\someone\\\\backend\\\\jarvis_fake.py", line 6, in boom
    raise KeyError("total")
KeyError: 'total'
'''

with tempfile.TemporaryDirectory() as tmp:
    logs = Path(tmp) / "logs"
    code = Path(tmp) / "code"
    logs.mkdir()
    code.mkdir()
    (code / "jarvis_fake.py").write_text(
        "# one\n# two\ndef run():\n    boom()\ndef boom():\n    raise KeyError('total')\n",
        encoding="utf-8")
    (logs / "backend.log").write_text(
        TRACE + "token=ghp_" + "a" * 36 + "\n" + TRACE, encoding="utf-8")
    (logs / "crash-notes.json").write_text(json.dumps(
        [{"when": 1_800_000_000, "source": "backend", "kind": "hang",
          "detail": "stopped answering"}]), encoding="utf-8")

    got = P.gather(str(logs))
    check("two copies of one error are one problem, counted",
          got[0].count == 2 and got[0].title == "KeyError in jarvis_fake.py line 6",
          [(p.title, p.count) for p in got])
    check("a crash note is listed too", got[-1].kind == "hang")

    said = P.report(str(logs))
    check("the list is numbered and says what to say next",
          "1. KeyError in jarvis_fake.py line 6" in said and "explain problem 1" in said, said)
    check("the list shows no key and no user folder",
          "ghp_" not in said and "someone" not in said, said)

    said = P.explain(1, str(logs), root=code)
    check("explaining shows the line the error names",
          "> 6:     raise KeyError('total')" in said, said)
    check("... and the caller's line", "> 4:     boom()" in said, said)
    check("no problem 9", "no problem 9" in P.explain(9, str(logs), root=code))

    evil = TRACE.replace("jarvis_fake.py", "..\\\\code\\\\secret.txt")
    (logs / "backend.log").write_text(evil, encoding="utf-8")
    (code / "secret.txt").write_text("\n" * 3 + "PRIVATE\n\n\n", encoding="utf-8")
    check("a log line cannot make it open a file that is not its own code",
          "PRIVATE" not in P.explain(1, str(logs), root=code))

    (logs / "backend.log").write_text("all fine\n", encoding="utf-8")
    (logs / "crash-notes.json").unlink()
    check("nothing wrong is said as such", "no printed errors" in P.report(str(logs)))

os.environ["JARVIS_DESKTOP_LOG_DIR"] = os.path.join(HERE, "no-such-folder")
check("an unreadable folder is not called healthy", "can't read" in P.report())

for said, name in (("Look at your logs", "problems_list"),
                   ("check your logs for errors", "problems_list"),
                   ("What broke?", "problems_list"),
                   ("debug yourself", "problems_list"),
                   ("explain problem 2", "problems_explain"),
                   ("what caused the last error", "problems_explain")):
    got = Q.match(said)
    check(f"{said!r} -> {name}", got is not None and got.name == name, got)
for said in ("check the logs of my server", "what broke up the band",
             "explain problem 2 of my homework", "open a pull request to fix problem 1"):
    got = Q.match(said)
    check(f"{said!r} is not taken", got is None or not got.name.startswith("problems_"), got)
check("a private chat goes to the model", Q._run_problems(None, True) is None)
check("both are read-only",
      {"problems_list", "problems_explain"} <= set(Q.READ_ONLY_INTENTS))

print(f"\n{passed} passed, {len(failed)} failed")
sys.exit(1 if failed else 0)
