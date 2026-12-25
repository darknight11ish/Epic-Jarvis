"""Which checks an update runs, chosen from what the update changed.

Two layers, and a check is only ever ADDED:

  1. THE SAFETY FLOOR (`FLOOR_SUITES`, plus update_backend.py's own compile,
     import, live-answers and egress checks) runs on every update, whatever
     changed. A failure here undoes the update.
  2. EXTRA suites picked from the changed files. A changed module runs the suite
     named after it and every suite that imports it. A change this cannot map,
     or cannot even list, runs the wider set (`WIDE_SUITES`) as well. A failure
     here is reported but does not undo the update: these suites run against a
     private copy of the release's own code, which CI already ran, so a failure
     is as likely to be this PC as the release.

This is the same idea as "affected tests" in large build systems (Bazel's
reverse dependencies, pytest-testmon), done in the simplest way that fits here:
by reading each suite's import lines. It is not exact - a module reached only
indirectly is not followed - which is why anything it cannot explain widens.
"""

from __future__ import annotations

import re
from pathlib import Path

#: The approval gate and the egress fence. Never chosen away.
FLOOR_SUITES = (
    "test_gate_egress.py",
    "test_gate_unknown_risk.py",
    "test_gate_tool_actions.py",
    "test_gate_outcome.py",
    "test_approval_policy.py",
    "test_private_egress_fence.py",
)
#: Run on every update too (they did before), but a failure is only reported.
STANDING_SUITES = (
    "test_reconcile_live_backend.py",
    "test_projects.py",
)
#: The fallback for a change that cannot be mapped: one or two suites per large
#: area. The full sweep (about an hour) stays a developer run: --full-proof.
WIDE_SUITES = (
    "test_approval_guards.py",
    "test_gate_fixes.py",
    "test_gate_names.py",
    "test_action_requests_reach_the_gate.py",
    "test_tainted_tool_gates.py",
    "test_asks_first.py",
    "test_hud_server.py",
    "test_hud_request_gate.py",
    "test_memory_safety.py",
    "test_chat_log.py",
    "test_secret_rules.py",
    "test_token_store.py",
    "test_schedule.py",
    "test_phone_authorized_update.py",
)
#: Files the patch stack edits in place; nearly everything sits on them.
CORE_FILES = ("jarvis_hud.py", "jarvis_hud.html", "jarvis_gate.py",
              "jarvis_events.py", "jarvis_framework.py", "jarvis_memory.py",
              "jarvis_chatbot_api.py", "requirements.lock")
#: A module imported by more suites than this is "used everywhere": running all
#: of them would turn a minutes-long update into the full sweep.
IMPORTER_LIMIT = 12
#: The most extra suites one update runs on top of the floor.
EXTRA_LIMIT = 30


def _suite_sources(repo) -> dict:
    out = {}
    for path in sorted((Path(repo) / "backend").glob("test_*.py")):
        try:
            out[path.name] = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            out[path.name] = ""
    return out


def _importers(module: str, sources: dict) -> list:
    pattern = re.compile(
        r"^[ \t]*(?:from[ \t]+" + re.escape(module) + r"\b"
        r"|import[ \t]+(?:[\w.]+(?:[ \t]+as[ \t]+\w+)?[ \t]*,[ \t]*)*"
        + re.escape(module) + r"\b)", re.MULTILINE)
    return [name for name, text in sources.items() if pattern.search(text)]


def extras_for(rel: str, sources: dict) -> tuple:
    """(suites, wide, why) for ONE changed file. `wide` asks for the wider set."""
    path = Path(rel)
    leaf = path.name
    if rel == "jarvis_plugins" or rel.startswith("jarvis_plugins/"):
        found = [s for s in ("test_jarvis_plugins.py", "test_plugin_catalogue.py")
                 if s in sources]
        return found, not found, f"{rel} is a plug-in"
    own = "test_" + path.stem.replace("jarvis_", "", 1) + ".py"
    if leaf in CORE_FILES:
        return ([own] if own in sources else []), True, f"{leaf} is a core file"
    if path.suffix == ".py":
        found = [own] if own in sources else []
        users = _importers(path.stem, sources)
        if len(users) > IMPORTER_LIMIT:
            return found, True, f"{leaf} is used by {len(users)} suites"
        found += [s for s in users if s not in found]
        if not found:
            return [], True, f"no suite is known to cover {leaf}"
        return found, False, f"{leaf} changed"
    found = [name for name, text in sources.items() if leaf in text]
    if not found or len(found) > IMPORTER_LIMIT:
        return [], True, f"no short list of suites covers {leaf}"
    return found, False, f"{leaf} changed"


def plan(repo, changed, *, unknown: str = "", never=()) -> dict:
    """Choose the suites for one update.

    `changed` is the list of files the update changed; `unknown` is the reason
    that list cannot be trusted or had. `never` names suites that cannot run
    here (they open a window, or need a file this PC does not have).
    """
    sources = _suite_sources(repo)
    always = set(FLOOR_SUITES) | set(STANDING_SUITES)
    direct: dict = {}
    wide_reasons = []
    if unknown:
        wide_reasons.append(unknown)
    else:
        for rel in changed:
            suites, wide, why = extras_for(rel, sources)
            if wide:
                wide_reasons.append(why)
            for suite in suites:
                if suite not in always and suite not in never:
                    direct.setdefault(suite, why)
    extra: dict = {}

    def widen(reason: str) -> None:
        for suite in WIDE_SUITES:
            if suite in sources and suite not in never and suite not in extra:
                extra[suite] = "wider set, because " + reason

    if wide_reasons:
        more = len(wide_reasons) - 1
        widen(wide_reasons[0] + (f" (and {more} more like it)" if more else ""))
    dropped = []
    for suite, why in direct.items():
        if suite in extra:
            continue
        if len(extra) < EXTRA_LIMIT:
            extra[suite] = why
        else:
            dropped.append(suite)
    if dropped and not wide_reasons:
        # Too much to run one by one is itself a reason to widen.
        widen("this update changed too much to list")
    return {"floor": list(FLOOR_SUITES), "standing": list(STANDING_SUITES),
            "extra": extra, "wide": wide_reasons, "dropped": dropped,
            "total_suites": len(sources), "unknown": unknown}


def report_lines(chosen: dict, changed) -> list:
    """The plain-words account: what runs, why, and what does not."""
    changed = list(changed or [])
    if chosen["unknown"]:
        lines = [f"CHECKS: what changed is not known ({chosen['unknown']}), so the "
                 "wider set runs."]
    else:
        names = ", ".join(changed[:10]) + (" and more" if len(changed) > 10 else "")
        lines = [f"CHECKS: this update changed {len(changed)} program file(s)"
                 + (": " + names if changed else "") + "."]
    lines.append("CHECKS: always run, and a failure undoes the update: compile, "
                 "imports, live answers, egress list, "
                 + ", ".join(chosen["floor"]) + ".")
    lines.append("CHECKS: always run, a failure is reported: "
                 + ", ".join(chosen["standing"]) + ", look spec, settings file.")
    if chosen["extra"]:
        by_why: dict = {}
        for suite, why in chosen["extra"].items():
            by_why.setdefault(why, []).append(suite)
        for why, suites in by_why.items():
            lines.append(f"CHECKS: added ({why}): {', '.join(suites)}.")
    else:
        lines.append("CHECKS: nothing extra; the changed files need no more than "
                     "the checks above.")
    ran = len(chosen["floor"]) + len(chosen["standing"]) + len(chosen["extra"])
    lines.append(f"CHECKS: skipped: the other {max(0, chosen['total_suites'] - ran)} of "
                 f"{chosen['total_suites']} suites, which cover parts this update is not "
                 "known to have changed. --full-proof runs them all.")
    if chosen["dropped"]:
        lines.append(f"CHECKS: also not run, past the limit of {EXTRA_LIMIT} extra: "
                     + ", ".join(chosen["dropped"]) + ".")
    return lines
