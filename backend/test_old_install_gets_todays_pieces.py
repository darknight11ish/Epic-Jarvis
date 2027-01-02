"""test_old_install_gets_todays_pieces.py - an OLD install plus today's update is today's.

The update never copies five big files whole. A change to them arrives by a
patch rule or by tools/repair_live_backend_gaps.py, and until 2026-12-30 nothing
checked that one of the two existed: the memory learner's time-out fix, the
About-you card in chats, project chats, "Try the cloud" after a failed short
answer, pinned "how I like things done" notes and three cloud cards never
reached a PC, while the update said it had finished (the audit of that date).

This takes published copies from October to December out of git, puts them in the
state a PC of that day had, runs today's deploy rules and repairs over them, and
compares the result with a new install of today, function by function.

IF THIS FAILS because you changed one of the five files in `jarvis-backend/`: a
PC in use will not get your change. Add a `Repair` for it (CLAUDE.md, "Do NOT add
a patch to carry new gate rows").

WHAT IT CANNOT SAY. The owner's own files are not in this repository. Each old
file here is worked out: today's finished file with everything the published
copy gained since then taken out again. The commits it needs are missing from a
shallow clone; that part then says "skip", which is not a pass.

Run: python -B backend/test_old_install_gets_todays_pieces.py
"""
import ast
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import finish_new_install as N  # noqa: E402
import reconcile_live_backend as DEPLOY  # noqa: E402
import repair_live_backend_gaps as GAPS  # noqa: E402

FAILED, PASSED, SKIPPED = [], [], []

#: (day, commit). The gate's request timer reached every PC as a patch in
#: October and the published copy only on 26 November, so an earlier gate is
#: taken from that commit: an older one never had the shape a PC had.
GATE_FROM = "e719ccbf4"
OLD = (("28 October", "f2ca0088a", GATE_FROM), ("18 November", "91dba31e2", GATE_FROM),
       ("21 November", "7c3343547", GATE_FROM), ("5 December", "9442847a4", "9442847a4"))

#: Project chats were published on 19 November.
HAD_PROJECTS = ("21 November", "5 December")

#: Not carried, on purpose: (file, function) -> why.
NOT_CARRIED = {
    ("jarvis_models.py", "_write_state"):
        "a guard for test runs only; the deploy's cross-file check covers this file",
}
#: jarvis_models.py is brought up to date whole (tools/refresh_patched_base.py)
#: when the deploy's cross-file check finds a function missing, as in October's.
WHOLE_FILE = {("28 October", "jarvis_models.py")}

#: One line per audit finding: text that must be in the updated file.
FINDINGS = {
    "the learner waits for its model": ("jarvis_extract.py", "_win, _loaded = _lane_window("),
    "chats read the About-you card": ("jarvis_hud.py", "import jarvis_about_card as _about"),
    "Try the cloud passes on the failed answer": ("jarvis_hud.py", 'local_answer=(body.get("local_answer")'),
    "how-I-like-things notes are pinned": ("jarvis_extract.py", '"feedback_manner"'),
    "a project chat keeps to its own facts": ("jarvis_hud.py", "_jq.recall_for_project("),
    "Gemini voice has its own card": ("jarvis_gate.py", '"live_cloud_voice": ("no", "outbound",'),
    "a tool result for Live has its own card": ("jarvis_gate.py", '"live_cloud_tool_result": ("no", "outbound",'),
    "a cloud review has its own card": ("jarvis_gate.py", '"cloud_review": ("no", "outbound",'),
    "the voice card says what it is": ("jarvis_gate.py", "Atlas wants to change the voice it listens for"),
    "Lockdown stops the push message": ("jarvis_gate.py", "_asks_first.lockdown_on()"),
}


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print(("ok    " if ok else "FAIL  ") + name + (f"\n        {detail}" if detail and not ok else ""))


#: The chat turn reads top to bottom, so these must stay in this order.
CHAT_ORDER = ("_project = _projects.chat_scope(body)", "_scoped = _jq.recall_for_project(",
              "            if chosen_facts:\n", "payload = _build_payload(decision.lane)",
              'route_header["project_context"] = (', "import jarvis_about_card as _about\n",
              "def _completions_url(")


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True)


def old_install(live, commit, gate_commit, today):
    """Write what a PC of that day held. Returns the names git could not give."""
    base = N.published(ROOT)
    for name in N.FILES:
        at = gate_commit if name == "jarvis_gate.py" else commit
        shown = git("show", f"{at}:jarvis-backend/{name}")
        if shown.returncode != 0:
            return name
        parts = []
        for label, text in (("today", today[name]), ("base", base[name])):
            (live / label).write_text(text, encoding="utf-8", newline="")
            parts.append(str(live / label))
        (live / "then").write_bytes(shown.stdout.replace(b"\r\n", b"\n"))
        merged = subprocess.run(["git", "merge-file", "-p", "--ours", *parts, str(live / "then")],
                                capture_output=True)
        text = merged.stdout.decode("utf-8")
        # Two pieces were added to a patch that was already on. The published
        # copy never had them, so the merge above cannot take them out.
        if name == "jarvis_hud.py":
            text = text.replace(GAPS._block("repair-short-answer-cloud.txt"), "")
        if name == "jarvis_gate.py":
            for piece in GAPS.REPAIRS["voice-card-title"].pieces:
                text = text.replace(piece.replace_with, piece.anchor)
        (live / name).write_text(text, encoding="utf-8", newline="")
    for label in ("today", "base", "then"):
        (live / label).unlink()
    return ""


def update(live):
    """Today's update route over `live`: the deploy's rules, then every repair."""
    patches = DEPLOY.parse_powershell_list(
        (ROOT / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8"), "PATCHES")
    _deltas, staged, refused = DEPLOY.plan_deltas(
        live, patches, repo=ROOT, state_patches=(), literals=True,
        show=lambda _r, _ref, p: (ROOT / "backend" / p).read_bytes())
    for name, text in staged.items():
        (live / name).write_text(text, encoding="utf-8", newline="")
    for repair in GAPS.REPAIRS.values():
        try:
            GAPS.apply_one(live, repair, stamp="old")
        except GAPS.Refused as exc:
            refused.append(str(exc))
    return refused


def functions(text):
    """{name: its statements, no comments or docstrings} for every function and method.

    Sorted: a repair may put a route before or after its neighbours, and each
    answers its own address. The chat turn, where order matters, has CHAT_ORDER."""
    found = {}

    def walk(body, inside):
        for node in body:
            if isinstance(node, ast.ClassDef):
                walk(node.body, inside + node.name + ".")
            elif isinstance(node, ast.FunctionDef):
                for part in ast.walk(node):
                    if (isinstance(part, ast.FunctionDef) and ast.get_docstring(part) is not None):
                        part.body = part.body[1:] or [ast.Pass()]
                found[inside + node.name] = sorted(ast.dump(part) for part in node.body)
    walk(ast.parse(text).body, "")
    return found


TABLES = """
import importlib.util, json, sys
sys.path.insert(0, sys.argv[2])
spec = importlib.util.spec_from_file_location("gate_under_test", sys.argv[1])
gate = importlib.util.module_from_spec(spec); sys.modules["gate_under_test"] = gate
spec.loader.exec_module(gate)
print(json.dumps({t: sorted(getattr(gate, t)) for t in (
    "_RISK", "_TOOL_ACTIONS", "_NO_RULE_FROM_DENIAL", "_REPLACES_ACTIONS", "_REPLACES_KINDS")}
    | {"levels": {k: list(v[:2]) for k, v in gate._RISK.items()}}))
"""


def tables(path):
    with tempfile.TemporaryDirectory() as home:
        run = subprocess.run(
            [sys.executable, "-B", "-c", TABLES, str(path), str(ROOT / "jarvis-backend")],
            capture_output=True, text=True, env={**os.environ, "OPENJARVIS_CONFIG_DIR": home})
    if run.returncode != 0:
        return {"error": run.stderr[-400:]}
    return json.loads(run.stdout.splitlines()[-1])


def t_old_copies():
    today = N.build(ROOT)
    with tempfile.TemporaryDirectory() as tmp:
        new = Path(tmp) / "jarvis_gate.py"
        new.write_text(today["jarvis_gate.py"], encoding="utf-8", newline="")
        want = tables(new)
    check("today's permission tables can be read", "error" not in want, str(want.get("error")))
    for day, commit, gate_commit in OLD:
        with tempfile.TemporaryDirectory() as tmp:
            live = Path(tmp)
            missing = old_install(live, commit, gate_commit, today)
            if missing:
                SKIPPED.append(day)
                print(f"skip  {day}: this clone has no history ({commit}); "
                      "run git fetch --unshallow origin")
                continue
            before = {n: (live / n).read_text(encoding="utf-8") for n in N.FILES}
            there = [k for k, (n, text) in FINDINGS.items() if text in before[n]]
            check(f"{day}: the old install really lacks the pieces", there == (
                ["a project chat keeps to its own facts"] if day in HAD_PROJECTS else []), str(there))
            refused = update(live)
            check(f"{day}: the update refuses nothing", not refused, str(refused)[:800])
            after = {n: (live / n).read_text(encoding="utf-8") for n in N.FILES}
            for what, (name, text) in FINDINGS.items():
                check(f"{day}: {what}", after[name].count(text) == 1)
            places = [after["jarvis_hud.py"].find(mark) for mark in CHAT_ORDER]
            check(f"{day}: a chat puts its pieces together in the right order",
                  places[0] > 0 and places == sorted(places), str(places))
            for name in N.FILES:
                if (day, name) in WHOLE_FILE:
                    continue
                have, need = functions(after[name]), functions(today[name])
                lost = sorted(f for f, code in need.items()
                              if have.get(f) != code and (name, f) not in NOT_CARRIED)
                check(f"{day}: every function of {name} is today's", not lost, str(lost))
            got = tables(live / "jarvis_gate.py")
            check(f"{day}: every row of the permission tables is today's", got == want, str(
                {t: sorted(set(map(str, want.get(t, ()))) ^ set(map(str, got.get(t, ()))))
                 for t in want if got.get(t) != want.get(t)})[:800])


def t_new_rows_loosen_nothing():
    """The rows this repair set adds are the strictest kind the table has."""
    for name in ("live_cloud_voice", "live_cloud_tool_result", "cloud_review"):
        row = GAPS.REPAIRS[name.replace("_", "-") + "-risk"].replace_with
        check(f"{name} is a risky card", f'"{name}": ("no", "outbound",' in row)


def t_page_files():
    """Every file the browser page may ask for has a carrier to an older PC."""
    base = N.published(ROOT)["jarvis_hud.py"]
    table = base[base.index("STATIC_ASSETS = {"):]
    table = table[:table.index("\n}")]
    first = GAPS._block("hud-static-assets.txt")
    lost = [line.split('"')[1] for line in table.split("\n") if line.startswith('    "/')
            and line not in first and f"page-{line.split(chr(34))[3].replace('.', '-')}" not in GAPS.REPAIRS]
    check("every page file has a carrier", not lost, f"add these to PAGE_FILES: {lost}")


def t_old_tool_switch_rating():
    """An install still rating the tool-switch card as undoable is corrected."""
    repair = GAPS.REPAIRS["tool-switch-risk"]
    with tempfile.TemporaryDirectory() as tmp:
        live = Path(tmp)
        gate = N.build(ROOT)["jarvis_gate.py"]
        check("today's gate needs no tool-switch repair",
              gate.count(repair.replace_with) == 1)
        (live / "jarvis_gate.py").write_text(
            gate.replace(repair.replace_with, repair.anchor), encoding="utf-8", newline="")
        check("the old rating is reported missing", GAPS.check_one(live, repair) == "missing")
        GAPS.apply_one(live, repair, stamp="test")
        got = tables(live / "jarvis_gate.py")
        check("the repaired row says it cannot be undone",
              got.get("levels", {}).get("enable_reading_tool") == ["no", "local"],
              str(got.get("error") or got.get("levels", {}).get("enable_reading_tool")))
        check("a second run changes nothing", GAPS.apply_one(live, repair, stamp="test") == "already")


def main():
    t_new_rows_loosen_nothing()
    t_page_files()
    t_old_tool_switch_rating()
    t_old_copies()
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
