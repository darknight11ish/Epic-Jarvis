"""test_cloud_log.py - the cloud log (the owner's "A log screen", 2026-12-27):
each send or block with time, company, why and cost, and no words stored.

    python3 -B backend/test_cloud_log.py

No network, no model: a temporary settings folder.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="jarvis-cloud-log-"))
for _k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[_k] = str(TMP)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
os.environ["JARVIS_NTFY_TOPIC"] = ""
os.environ["JARVIS_NTFY_SERVER"] = ""
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))

import jarvis_chatbot_api as API  # noqa: E402
import jarvis_cloud_kinds as CK  # noqa: E402
import jarvis_cloud_log as CL  # noqa: E402
import jarvis_presets as P  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_router as RT  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name
          + (f"\n        {detail}" if detail and not cond else ""))


def clean():
    for child in TMP.iterdir():
        if child.is_file():
            child.unlink()
    (TMP / P.CLOUD_CHOICE_FILE).write_text(json.dumps({"provider": "deepseek_api"}),
                                           encoding="utf-8")
    (TMP / CK.HELP_FILE).write_text(json.dumps({"mode": "each_time"}), encoding="utf-8")


def stored():
    p = TMP / CL.LOG_FILE
    return p.read_text(encoding="utf-8") if p.exists() else ""


def choose(q, **kw):
    return RT.choose(q, local_model="qwen3.5:9b", lanes=[P.CLOUD_LANE],
                     budget=RT.Budget(path=None), **kw)


def t_blocks():
    clean()
    CK.never_add(["Zed"])
    choose("why is Zed late", owner_said_yes=True)
    check("a refused tap is a line", "your never-send list" in stored(), stored())
    check("without a word of the message", "Zed" not in stored() and "late" not in stored(),
          stored())
    clean()
    choose("my password is hunter2, why is the sky blue")
    check("an ordinary private turn that asked for no cloud is not logged", stored() == "",
          stored())
    choose("send this to the cloud: my password is hunter2")
    check("asking and being refused is", "stopped" in CL.words() and "hunter2" not in stored(),
          CL.words())


def t_sends():
    clean()
    preset = API.PRESETS["deepseek_api"]
    with CL.purpose("quiz grading"):
        bot = API.ApiChatbot(preset, preset.model)
    bot._count_money({}, {"prompt_tokens": 100, "completion_tokens": 50}, [], "hello")
    lines = CL.state()["lines"]
    check("a paid send says who, why and cost",
          len(lines) == 1 and "DeepSeek for quiz grading" in lines[0] and "$" in lines[0], lines)
    check("and no words", "hello" not in stored(), stored())
    CL.record("sent", "anything typed by someone", "X", 0)
    check("a why that is not one of the fixed phrases is replaced",
          "anything typed" not in stored())
    for n in range(CL.KEEP + 5):
        CL.record("blocked", "lockdown")
    check("the file stays small", len(json.loads(stored())["entries"]) == CL.KEEP)
    CL.record("blocked", "lockdown", now=time.time() - (CL.KEEP_DAYS + 1) * 86400)
    CL.record("blocked", "lockdown")
    old = [e for e in json.loads(stored())["entries"]
           if e["at"] < time.time() - CL.KEEP_DAYS * 86400]
    check("older than 90 days is dropped", old == [], old)


def t_screens():
    clean()
    i = Q.match("what did you send to the cloud?")
    check("asked in chat", i is not None and i.f.get("shape") == "log", i)
    check("the settings card gets the lines", CK.help_state()["log"] == {"lines": []},
          CK.help_state().get("log"))


def main():
    for t in (t_blocks, t_sends, t_screens):
        t()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("FAILED: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
