"""Every integration has a line in jarvis_tool_updates, so the update report
never silently leaves one out; plus the chat questions and Rust command rule.

    python3 test_tool_updates_tracked.py
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

os.environ["OPENJARVIS_CONFIG_DIR"] = tempfile.mkdtemp()
HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import _where  # noqa: E402
_where.require_shipped("jarvis_tool_updates.py", "jarvis_quick.py")
import jarvis_tool_updates as TU  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED = []


def check(name, cond, detail=""):
    print(("ok    " if cond else "FAIL  ") + name)
    if not cond:
        FAILED.append(name)
        print("        " + str(detail)[-800:])


def read(rel):
    return (REPO / rel).read_text(encoding="utf-8")


repos = {re.sub(r"(\.git)?\.?$", "", m) for m in re.findall(
    r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", read("THIRD-PARTY-NOTICES.txt"))}
missing = sorted(repos - set(TU.GITHUB_PROJECTS))
check("every credited GitHub project is in GITHUB_PROJECTS", not missing, missing)

pkg = json.loads(read("jarvis-desktop/package.json"))
missing = sorted({*pkg.get("dependencies", {}), *pkg.get("devDependencies", {})}
                 - set(TU.DESKTOP_LIBRARIES))
check("every desktop library is in DESKTOP_LIBRARIES", not missing, missing)

gradle = read("jarvis-client/app/build.gradle.kts")
missing = sorted({m for m in re.findall(
    r'^\s*(?:implementation|api|ksp|kapt)\((?:platform\()?"([^":]+:[^":]+)', gradle, re.M)}
    - set(TU.PHONE_LIBRARIES))
check("every phone library is in PHONE_LIBRARIES", not missing, missing)

check("a skill added later is listed without a table edit",
      TU.not_checked(lambda: [{"name": "new-skill", "kind": "skill"}])[0]["name"] == "new-skill")

for old, new, ok in (("1.2.3", "1.9.0", True), ("1.3.2", "2.0.0", False),
                     ("0.3.1", "0.3.9", True), ("0.3.1", "0.4.0", False),
                     ("0.0.3", "0.0.4", False)):
    check(f"cargo update can move {old} -> {new}: {ok}", TU._cargo_can_move(old, new) is ok)


def name_of(sentence):
    hit = Q.match(sentence)
    return getattr(hit, "name", None)


for sentence, want in (
        ("which tools are outdated", "tool_updates_run"),
        ("list the outdated tools", "tool_updates_run"),
        ("what versions of your tools do you have", "tool_updates_list"),
        ("what github projects are you built from", "tool_updates_list"),
        ("list your integrations", "tool_updates_list"),
        ("are your plugins up to date", "tool_updates_list"),
        ("check for skill updates", "tool_updates_list"),
        ("check my models for updates", "tool_updates_models"),
        ("update all tools", "tool_updates_apply"),
        ("check for updates", "update_ask")):
    got = name_of(sentence)
    check(f"{sentence!r} -> {want}", got == want, got)

sys.exit(1 if FAILED else 0)
