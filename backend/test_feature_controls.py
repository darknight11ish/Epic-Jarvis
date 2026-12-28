#!/usr/bin/env python3
"""test_feature_controls.py - the bite test for the feature-controls matrix.

The owner's requirement is only real if the matrix can FAIL. This suite proves
that for `tools/check_feature_controls.py`:

1. the real tree passes (the matrix agrees with the real sources);
2. a deliberately removed typed phrase makes it fail;
3. a deliberately removed feature row makes it fail (no silent omission);
4. an unknown feature row makes it fail (a new catalogue entry must be added);
5. a deliberately removed settings row makes it fail;
6. a Settings page that lost a toggle row makes it fail;
7. `--strict` prints the known gaps and still exits 0 on a clean tree;
8. a note the desktop's all-features list PRINTS that only LOOKS planned makes it
   fail (DEF-038): the promise "typed path still being wired" may stand only on a
   row whose own sentence does not resolve, asked through the generator's own
   `_resolves()`.

It copies only the files the checker reads into a temporary tree, so nothing
outside this test's own directory is touched. Run: python -B backend/test_feature_controls.py
"""
import json
import os
import contextlib
import importlib.util
import io
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECK = ROOT / "tools" / "check_feature_controls.py"
DIRECTORY_REL = "jarvis-desktop/src/feature-directory.js"
SOURCES = [
    "backend/jarvis_feature_catalogue.py",
    "backend/jarvis_settings_registry.py",
    "backend/jarvis_quick.py",
    "contract/feature-controls.json",
    # The desktop's all-features list and the generator that writes its notes:
    # the checker reads the printed note back (DEF-038), so a bite case that
    # changes a note needs both in the tree it copies.
    DIRECTORY_REL,
    "tools/gen_feature_directory.py",
    "jarvis-desktop/src/settings.html",
    "jarvis-desktop/src/settings-catalog.js",
    # The faces feature's typed values are the visual spec's own ids and
    # display names (2026-10-26), and the registry reads the spec to build
    # them in a process with no server. Without it in this copied tree the
    # faces phrases cannot resolve and this suite fails on a sentence that
    # works in the real tree.
    "jarvis-desktop/src/jarvis-visual-spec.json",
    "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/SettingsScreen.kt",
    "jarvis-client/app/src/main/java/com/jarvis/client/ui/SettingsSearch.kt",
    "jarvis-client/app/src/main/java/com/jarvis/client/net/SettingsCatalog.kt",
    "jarvis-client/app/src/main/java/com/jarvis/client/ui/SettingsJump.kt",
]


def copy_tree(tmp):
    """The surface/source files, plus the importable backend modules.

    The backend tree holds ~640 files, 410 of them tests. Copying all of them
    for every bite case made the CI backend job exceed its 40-minute limit, so
    (a) only the ~230 importable modules are copied, and (b) the temporary
    tree is built ONCE; each case restores just the mutated surface files.
    """
    for rel in SOURCES:
        dest = tmp / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, dest)
    (tmp / "backend").mkdir(parents=True, exist_ok=True)
    for src in (ROOT / "backend").glob("*.py"):
        if src.name.startswith("test_") or src.name == "run_suites.py":
            continue
        shutil.copyfile(src, tmp / "backend" / src.name)
    return tmp


def reset_surfaces(tmp):
    """Undo any mutation from the previous bite case (backend never changes)."""
    shutil.copyfile(ROOT / "contract/feature-controls.json", tmp / "contract/feature-controls.json")
    shutil.copyfile(ROOT / "jarvis-desktop/src/settings.html", tmp / "jarvis-desktop/src/settings.html")
    shutil.copyfile(ROOT / DIRECTORY_REL, tmp / DIRECTORY_REL)


def write_directory(tmp, doc):
    """Rewrite the page's own generated copy in the exact shape the writer emits.

    `tools/gen_feature_directory.py` writes the JSON body with a trailing
    newline, so the object closes on its own line (`}\\n;`) - the shape the
    checker's reader slices. Anything else would be a differently formatted
    file, and a test that mutates a file differently from its writer is testing
    its own formatting rather than the checker.
    """
    body = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    (tmp / DIRECTORY_REL).write_text(
        "export const FEATURE_DIRECTORY = %s;\n\nexport default FEATURE_DIRECTORY;\n" % body,
        encoding="utf-8", newline="\n")


def _load_checker():
    spec = importlib.util.spec_from_file_location("check_feature_controls", CHECK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# run_suites.py runs every suite against a staged backend with a throwaway
# OPENJARVIS_HOME/config. The contract checks the SHIPPED grammar, not a run's
# isolation state; a choice phrase (custom voices) resolves differently when a
# suite inherits that throwaway config. This suite is read-only, so make the
# check hermetic and deterministic the same way a fresh process is.
for _k in ("OPENJARVIS_HOME", "JARVIS_HOME", "JARVIS_CONFIG_DIR", "OPENJARVIS_CONFIG_DIR",
           "JARVIS_FRAMEWORK_TOML", "JARVIS_LOG_DIR", "JARVIS_BACKEND"):
    os.environ.pop(_k, None)

CHECKER = _load_checker()

# Each bite case below changes a surface file (the contract, the settings page,
# the directory), never the backend - so what a typed phrase resolves to is the
# same in every case. Asking once per phrase took this suite from about 14
# minutes on CI to a small part of that; every check still runs.
_REAL_MATCH = CHECKER.match
_MATCHED: dict = {}


def _match_once(q, phrase):
    if phrase not in _MATCHED:
        _MATCHED[phrase] = _REAL_MATCH(q, phrase)
    return _MATCHED[phrase]


CHECKER.match = _match_once


class _Result:
    def __init__(self, returncode, output):
        self.returncode = returncode
        self.stdout = output
        self.stderr = ""


def run(root, *args):
    """Run the checker IN-PROCESS: one Python startup, ten bite cases.

    Fresh subprocesses each cold-import the backend and took ~8 minutes on CI,
    which pushed the 40-minute backend job over its limit. The checker is a
    pure function of the tree, so importing it once and calling main() per
    case is equivalent and takes seconds.
    """
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = CHECKER.main(["--root", str(root), *args])
    return _Result(code, buf.getvalue())


def read_json(root):
    return json.loads((root / "contract/feature-controls.json").read_text(encoding="utf-8"))


def write_json(root, doc):
    (root / "contract/feature-controls.json").write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    passed = failed = 0

    def check(name, ok, why=""):
        nonlocal passed, failed
        if ok:
            print("ok    " + name); passed += 1
        else:
            print("FAIL  " + name + (" - " + why if why else "")); failed += 1

    with tempfile.TemporaryDirectory(prefix="feature-controls-") as td:
        tmp = Path(td)
        copy_tree(tmp)

        clean = run(tmp)
        check("the real tree passes the matrix check", clean.returncode == 0, clean.stdout + clean.stderr)

        strict = run(tmp, "--strict")
        check("--strict prints the gaps and still exits 0",
              strict.returncode == 0 and "GAP" in strict.stdout and "NOT-ENFORCED" in strict.stdout, strict.stdout)

        doc = read_json(tmp)
        feature = next(f for f in doc["features"] if f["status"] == "enforced")
        feature["control"]["turn_on"] = None
        write_json(tmp, doc)
        phrase = run(tmp)
        check("a deliberately removed typed phrase fails",
              phrase.returncode == 1 and feature["id"] in phrase.stdout, phrase.stdout + phrase.stderr)

        reset_surfaces(tmp)
        doc = read_json(tmp)
        victim = doc["features"][0]["id"]
        doc["features"] = [f for f in doc["features"] if f["id"] != victim]
        write_json(tmp, doc)
        dropped = run(tmp)
        check("a deliberately removed feature row fails (no silent omission)",
              dropped.returncode == 1 and victim in dropped.stdout, dropped.stdout + dropped.stderr)

        reset_surfaces(tmp)
        doc = read_json(tmp)
        doc["features"].append({"id": "a-brand-new-feature", "name": "New", "status": "enforced",
                                "owner": "none-needed", "reason": "x", "control": {}})
        write_json(tmp, doc)
        unknown = run(tmp)
        check("an unknown new feature fails loudly",
              unknown.returncode == 1 and "a-brand-new-feature" in unknown.stdout, unknown.stdout + unknown.stderr)

        reset_surfaces(tmp)
        doc = read_json(tmp)
        victim = doc["setting_rows"][0]["id"]
        doc["setting_rows"] = [r for r in doc["setting_rows"] if r["id"] != victim]
        write_json(tmp, doc)
        row_gone = run(tmp)
        check("a deliberately removed settings row fails",
              row_gone.returncode == 1 and victim in row_gone.stdout, row_gone.stdout + row_gone.stderr)

        reset_surfaces(tmp)
        doc = read_json(tmp)
        victim = doc["multi_field"][0]["id"]
        doc["multi_field"] = [r for r in doc["multi_field"] if r["id"] != victim]
        write_json(tmp, doc)
        mf_gone = run(tmp)
        check("a deliberately removed multi-field row fails",
              mf_gone.returncode == 1 and "multi-field rows were added or removed" in mf_gone.stdout,
              mf_gone.stdout + mf_gone.stderr)

        reset_surfaces(tmp)
        doc = read_json(tmp)
        victim = doc["settings_only"][0]["feature"]
        doc["settings_only"] = [r for r in doc["settings_only"] if r["feature"] != victim]
        write_json(tmp, doc)
        so_gone = run(tmp)
        check("a deliberately removed Settings-only allowlist entry fails",
              so_gone.returncode == 1 and victim in so_gone.stdout, so_gone.stdout + so_gone.stderr)

        reset_surfaces(tmp)
        doc = read_json(tmp)
        doc["features"][0].pop("label", None)
        write_json(tmp, doc)
        no_label = run(tmp)
        check("a deliberately removed label fails",
              no_label.returncode == 1 and "label" in no_label.stdout.lower(), no_label.stdout + no_label.stderr)

        reset_surfaces(tmp)
        # Finding 4 (2026-11-13): the label-mix failure messages had the mix
        # TYPED into them (43/2/17/108/12) while the pin beside them said
        # 44/2/17/107/12, so a genuine failure printed a mix that described
        # nothing. The message is built from the pin now; this case moves one
        # row's label so the check really fails, and demands the message carry
        # the mix derived from THIS tree's own contract (the labels' order and
        # the contract's own label_counts) - never a literal in either file.
        doc = read_json(tmp)
        order = list(doc["labels"])
        moved_row = next(f for f in doc["features"] if f.get("label") == order[0])
        moved_row["label"] = order[3]
        write_json(tmp, doc)
        mix = "/".join(str(doc["label_counts"][name]) for name in order)
        moved = run(tmp)
        check("a moved label fails, and the pin's mix in the message is the "
              "contract's own",
              moved.returncode == 1 and "must be " + mix in moved.stdout,
              (mix, moved.stdout + moved.stderr))

        reset_surfaces(tmp)
        doc = read_json(tmp)
        lights = next(f for f in doc["features"] if f["id"] == "lights")
        lights["control"]["turn_on"] = "speak faster"
        write_json(tmp, doc)
        wrong_words = run(tmp)
        check("a feature phrase that changes a DIFFERENT setting fails",
              wrong_words.returncode == 1 and "lights" in wrong_words.stdout
              and "not this feature's own control" in wrong_words.stdout,
              wrong_words.stdout + wrong_words.stderr)

        reset_surfaces(tmp)
        doc = read_json(tmp)
        command = next(f for f in doc["features"] if f["id"] == "typing")
        command["name"] = "Picture mode"
        command["control"]["turn_on"] = "turn on Picture mode"
        write_json(tmp, doc)
        command_change = run(tmp)
        check("a Command-Only title that changes a setting fails",
              command_change.returncode == 1 and "typing" in command_change.stdout
              and "changes a setting" in command_change.stdout,
              command_change.stdout + command_change.stderr)

        reset_surfaces(tmp)
        doc = read_json(tmp)
        multi = doc["multi_field"][0]
        phrase = next(p for p in multi["phrases"] if p.get("resolved"))
        phrase["resolved"] = False
        write_json(tmp, doc)
        stale_multi = run(tmp)
        check("a stale multi-field resolved flag fails",
              stale_multi.returncode == 1 and multi["id"] in stale_multi.stdout
              and "resolved=" in stale_multi.stdout,
              stale_multi.stdout + stale_multi.stderr)

        reset_surfaces(tmp)
        doc = read_json(tmp)
        switchable = next(f for f in doc["features"]
                          if f["label"].startswith("Switchable") and f["id"] == "email-read")
        switchable["control"]["turn_on"] = "this sentence is not in the grammar"
        write_json(tmp, doc)
        unresolved = run(tmp)
        check("a Switchable/Adjustable phrase that does not resolve fails",
              unresolved.returncode == 1 and "email-read" in unresolved.stdout
              and "does not resolve" in unresolved.stdout,
              unresolved.stdout + unresolved.stderr)

        reset_surfaces(tmp)
        doc = read_json(tmp)
        # Still a planned Switchable row after the wake-word row became
        # `enforced` on 2026-11-13; this bite test needs one that is still
        # planned, so it moved to read-aloud rather than dropping the check.
        planned = next(f for f in doc["features"] if f["id"] == "read-aloud")
        planned.pop("label_note", None)
        write_json(tmp, doc)
        no_note = run(tmp)
        check("a planned Switchable row without a label_note fails",
              no_note.returncode == 1 and "read-aloud" in no_note.stdout
              and "label_note" in no_note.stdout,
              no_note.stdout + no_note.stderr)

        # ---- DEF-037 (2026-11-15): the planned half of this file's own
        # promise. A `planned` row says the typed path is not wired yet, and
        # the checker now re-runs the row's own displayed phrases - the same
        # instrument guard 1 uses - to catch the row when they already change
        # it. Two bites, because the ratchet has two edges: new staleness must
        # fail, and a recorded row that gets fixed must fail too, so the list
        # can only shrink.

        # 1. New staleness is caught: take a recorded id out of the set.
        reset_surfaces(tmp)
        kept = set(CHECKER.STALE_PLANNED)
        CHECKER.STALE_PLANNED.discard("manner")
        try:
            unrecorded = run(tmp)
        finally:
            CHECKER.STALE_PLANNED.clear()
            CHECKER.STALE_PLANNED.update(kept)
        check("a planned row whose typed path already works fails unless it is recorded",
              unrecorded.returncode == 1 and "manner: still planned" in unrecorded.stdout
              and "already works" in unrecorded.stdout,
              unrecorded.stdout + unrecorded.stderr)

        # 2. The recorded set can only shrink: a recorded row that stops
        # working means the row was fixed, so the set must lose it.
        reset_surfaces(tmp)
        doc = read_json(tmp)
        fixed = next(f for f in doc["features"] if f["id"] == "manner")
        fixed["control"]["turn_on"] = "this sentence is not in the grammar"
        fixed["control"]["turn_off"] = "this sentence is not in the grammar either"
        fixed["control"]["adjust"] = []
        write_json(tmp, doc)
        fixed_row = run(tmp)
        check("a recorded stale-planned row that stops working fails (the set only shrinks)",
              fixed_row.returncode == 1 and "manner: listed in STALE_PLANNED" in fixed_row.stdout,
              fixed_row.stdout + fixed_row.stderr)

        # ---- DEF-038 (2026-11-15): the sentence the page PRINTS --------------
        # The desktop's all-features list carries a planned row's note, and that
        # note promised "typed path still being wired" on rows whose own sentence
        # already changed the setting (10 of 23 when it was measured). The
        # generator now computes the note from the phrase, and the checker reads
        # the printed page back and asks the generator's own `_resolves()`.
        #
        # The bite: give a row that is NOT a planned gap - an enforced row whose
        # own sentence resolves and which prints no note today - the planned
        # note. It only LOOKS planned, and the checker must refuse it.
        reset_surfaces(tmp)
        gener = CHECKER.load_directory_generator(tmp)
        directory = CHECKER.printed_directory(tmp)
        doc = read_json(tmp)
        printed = {row["id"]: row for row in (directory or {}).get("rows") or []}
        candidates = [f["id"] for f in doc["features"]
                      if f["status"] == "enforced"
                      and f["id"] in printed
                      and not printed[f["id"]].get("note")
                      and gener is not None
                      and gener._resolves(str(printed[f["id"]].get("example") or ""))]
        if candidates:
            lookalike_row = printed[candidates[0]]
            lookalike_row["note"] = gener.PLANNED_NOTE
            write_directory(tmp, directory)
            lookalike = run(tmp)
            check("a printed planned note that only LOOKS planned fails (DEF-038)",
                  lookalike.returncode == 1 and candidates[0] in lookalike.stdout
                  and "only looks planned" in lookalike.stdout,
                  "row=%s | %s" % (candidates[0], lookalike.stdout + lookalike.stderr))
        else:
            check("a printed planned note that only LOOKS planned fails (DEF-038)", False,
                  "the fixture no longer has an enforced row with no note and a "
                  "resolving sentence - this bite case has nothing to bite")

        reset_surfaces(tmp)
        html = tmp / "jarvis-desktop/src/settings.html"
        text = html.read_text(encoding="utf-8")
        html.write_text(text.replace('id="follow-system"', 'id="not-the-row"', 1), encoding="utf-8")
        page_gone = run(tmp)
        check("a Settings page that lost a toggle row fails",
              page_gone.returncode == 1 and "follow-system" in page_gone.stdout, page_gone.stdout + page_gone.stderr)

        # Both halves of the directory are live (#748 desktop, #749 phone), so a
        # re-added " (planned)" names a screen the owner can open anyway. This
        # was the honest marker while the phone half did not exist; it is the
        # dishonest one now, and the checker must refuse it.
        reset_surfaces(tmp)
        doc = read_json(tmp)
        row = next(f for f in doc["features"]
                   if "All features and abilities" in
                   ((f.get("label_evidence") or {}).get("screen_path") or ""))
        path = row["label_evidence"]["screen_path"]
        row["label_evidence"]["screen_path"] = path.replace(
            "phone: All features and abilities", "phone: All features and abilities (planned)")
        write_json(tmp, doc)
        planned_again = run(tmp)
        check("a re-added ' (planned)' on the shipped phone directory fails",
              planned_again.returncode == 1
              and row["id"] in planned_again.stdout
              and "(planned)" in planned_again.stdout,
              planned_again.stdout + planned_again.stderr)

    print("\nfeature controls: %d passed, %d failed" % (passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
