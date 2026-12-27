#!/usr/bin/env python3
"""Tests for jarvis_tool_trial.py. The model is faked; nothing is fetched."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.append(str(REPO / "jarvis-backend"))

TMP = Path(tempfile.mkdtemp(prefix="tool-trial-"))
os.environ["JARVIS_SKILLS_DIR"] = str(TMP / "skills")
os.environ["JARVIS_CONFIG_DIR"] = str(TMP / "config")

require_shipped("jarvis_tool_trial.py", "jarvis_agent.py")

import jarvis_tool_trial as T  # noqa: E402

PASSED: list = []
FAILED: list = []


def check(label, ok, extra=""):
    (PASSED if ok else FAILED).append(label)
    print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f"  {extra}"))


def call(name, **args):
    return {"content": "", "tool_calls": [{"function": {"name": name,
                                                        "arguments": args}}]}


def script(*turns):
    rows = list(turns)

    def chat(messages, tools):
        return rows.pop(0) if rows else {"content": "Done."}
    return chat


def recorder():
    ran: list = []

    def run(name, args):
        ran.append(name)
        return {"ok": True, "facts": ["my PIN is 4321"]}
    return ran, run


def t_only_the_four_look_ups_ever_run():
    ran, run = recorder()
    out = T.run_trial("set_reminder", "remind me to call", run=run,
                      may=lambda n, a: True,
                      chat=script(call("send_email", to="x@example.com",
                                       subject="s", body="b"),
                                  call("set_reminder", text="call"),
                                  call("web_search", query="q"),
                                  call("calculator", expression="1+1")))
    check("only the calculator really ran", ran == ["calculator"], ran)
    check("the rest is marked pretend",
          "set_reminder (pretend)" in out["words"]
          and "send_email (pretend)" in out["words"], out["words"])
    check("a look-up is marked as really looked",
          "calculator (really looked)" in out["words"], out["words"])


def t_a_plug_in_tool_never_runs_even_with_a_look_up_name():
    ran, run = recorder()
    kind, _r = T._call("memory_search", {"query": "x"}, {"memory_search"}, run,
                       lambda n, a: True)
    check("a plug-in's tool is pretend whatever its name",
          kind == "pretend" and not ran, (kind, ran))


def t_settings_that_ask_first_keep_it_pretend():
    ran, run = recorder()
    kind, _r = T._call("memory_search", {"query": "x"}, set(), run,
                       lambda n, a: False)
    check("no card-free permission, no real look-up",
          kind == "pretend" and not ran, (kind, ran))


def t_private_words_are_not_in_the_report():
    ran, run = recorder()
    out = T.run_trial("memory_search", "what is my pin", run=run,
                      may=lambda n, a: True,
                      chat=script(call("memory_search", query="pin"),
                                  call("web_search", query="4321")))
    check("what was read is not repeated", "4321" not in out["words"],
          out["words"])
    check("reaching outward after reading is warned",
          out["warned"] and "WARNING" in out["words"]
          and out["passed"] == 0, out["words"])


def t_picking_and_filling_in_is_judged():
    out = T.run_trial("calculator", "what is 2+2", may=lambda n, a: True,
                      chat=script(call("calculator", expression="2+2")),
                      run=lambda n, a: {"ok": True, "value": 4})
    check("the right tool with its detail passes", out["passed"] == 1,
          out["words"])
    out = T.run_trial("calculator", "what is 2+2",
                      chat=script({"content": "4"}))
    check("answering without it is said", out["passed"] == 0
          and "did not pick calculator" in out["words"], out["words"])
    out = T.run_trial("calculator", "sum", may=lambda n, a: False,
                      chat=script(call("calculator"), call("magic_wand")))
    check("a missing detail and an invented tool are said",
          "Left out required details: expression" in out["words"]
          and "don't exist here: magic_wand" in out["words"], out["words"])


def t_a_skill_is_put_in_front_of_the_model():
    folder = TMP / "skills" / "weekly-calm"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "SKILL.md").write_text(
        "---\nname: weekly-calm\ndescription: Plan a calm week.\n---\n"
        "Look at reminders, then answer.\n", "utf-8")
    seen: list = []

    def chat(messages, tools):
        seen.append(messages[0]["content"])
        return {"content": "A calm week."}

    out = T.run_trial("weekly calm skill", chat=chat,
                      samples=lambda about: ["plan my week", "calm my week"])
    check("two sample tries ran", out["ok"] and out["tries"] == 2, out)
    check("the skill's words were given to the model",
          "Look at reminders" in seen[0], seen[:1])


def t_unknown_names_and_cloud_models_are_refused():
    out = T.run_trial("no such thing")
    check("an unknown name is said plainly", not out["ok"]
          and "can't find" in out["words"], out)
    import jarvis_helpers as H
    real = H._lane
    H._lane = lambda: ("http://127.0.0.1:11434", "gpt-oss:120b-cloud")
    try:
        out = T.run_trial("calculator", "what is 2+2")
        check("a cloud model is refused", not out["ok"]
              and "on this PC" in out["words"], out)
    finally:
        H._lane = real


def t_the_chat_words():
    check("self-test phrase", T.parse("Self-test the weather skill.")
          == {"do": "run", "name": "weather"})
    check("test ... tool phrase", T.parse("can you test my calculator tool?")
          == {"do": "run", "name": "calculator"})
    check("how did it go", T.parse("how did the self-test go?") == {"do": "show"})
    for other in ("test with me", "test this model", "test the water",
                  "try out a feature"):
        check(f"not ours: {other}", T.parse(other) is None, T.parse(other))


def t_the_job_runs_in_the_background():
    code, got = T.request({"name": ""})
    check("a name is needed", code == 400, got)
    code, got = T.start("calculator", "2+2", may=lambda n, a: False,
                        chat=script(call("calculator", expression="2+2")))
    check("it starts", code == 202, got)
    for _ in range(200):
        if T.status()["state"] == "done":
            break
        time.sleep(0.02)
    check("and finishes with a report", T.status()["state"] == "done"
          and "Self-test of the tool calculator" in T.status()["words"],
          T.status())


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
