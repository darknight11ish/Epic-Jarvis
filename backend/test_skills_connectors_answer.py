"""test_skills_connectors_answer.py - "what skills and connectors do you have?"
(2026-12-11): the installed skills and the connectors in [mcp], said in plain
words by jarvis_quick.py with no model, and added under "what can you do?".

    python3 backend/test_skills_connectors_answer.py

No network, no model, no card. The skills and connector readers are replaced
by fixed lists so the test never depends on the PC it runs on.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py")

import jarvis_quick as Q  # noqa: E402

FAILED = []


def check(name, cond):
    print(("ok    " if cond else "FAIL  ") + name)
    if not cond:
        FAILED.append(name)


def main() -> int:
    for sentence in ("what skills and connectors do you have", "list my skills",
                     "what connectors do you have", "show me my connectors"):
        got = Q.match(sentence)
        check(f"{sentence!r} -> skills_connectors", got is not None and got.name == "skills_connectors")
    for sentence in ("what skills do I need for a job", "what connectors do I need for my tv"):
        got = Q.match(sentence)
        check(f"{sentence!r} is NOT answered here", got is None or got.name != "skills_connectors")

    real = Q._installed_skills_connectors
    try:
        Q._installed_skills_connectors = lambda: (
            [("weekly-review", "Plan the week"), ("study-plan", "")],
            [("trip-planning", "Plans trips")],
            ["gitlog"], "")
        words = Q._skills_connectors_words(when_empty=True)
        check("lists a skill with its description", "weekly-review: Plan the week" in words)
        check("lists a skill with no description by name", "study-plan" in words)
        check("lists the turned-off skill and says turning on asks first",
              "Turned off" in words and "trip-planning" in words and "asks you first" in words)
        check("lists the connector and says every use asks", "gitlog" in words and "every use asks you first" in words)
        check("says where the switch is on both apps", "Settings on the PC" in words and "Mind on the phone" in words)

        Q._installed_skills_connectors = lambda: ([], [], [], "")
        check("nothing installed: empty text when not asked", Q._skills_connectors_words(when_empty=False) == "")
        said = Q._skills_connectors_words(when_empty=True)
        check("nothing installed: says so plainly", "none installed yet" in said and "none set up" in said)

        Q._installed_skills_connectors = lambda: ([], [], [], "the [mcp] settings could not be read (X)")
        check("a connector problem is said, not hidden", "could not be read" in Q._skills_connectors_words(when_empty=True))

        # B16 (field run 2026-12-11): "what skills do you have" (the Skills-menu door)
        # and "what connectors do you have" must tell the same installed facts.
        Q._installed_skills_connectors = lambda: ([], [], [], "")
        menu = Q._run_skill_menu_info().reply
        both = Q._run_skills_connectors(Q.Intent("skills_connectors")).reply
        check("the Skills-menu answer also says no skills are installed", "none installed yet" in menu)
        check("... and both doors say the same thing about skills",
              ("none installed yet" in menu) == ("none installed yet" in both))
        Q._installed_skills_connectors = lambda: ([("weekly-review", "Plan the week")], [], [], "")
        menu = Q._run_skill_menu_info().reply
        both = Q._run_skills_connectors(Q.Intent("skills_connectors")).reply
        check("with a skill installed, both doors name it and neither says none installed",
              "weekly-review" in menu and "weekly-review" in both
              and "none installed yet" not in menu and "none installed yet" not in both)
    finally:
        Q._installed_skills_connectors = real

    print(f"\n{'FAILED: ' + ', '.join(FAILED) if FAILED else 'all passed'}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
