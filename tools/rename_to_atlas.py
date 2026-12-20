#!/usr/bin/env python3
"""Change the assistant's visible name from "Jarvis" to "Atlas", file by file.

The owner's ask of 2026-12-20: "Change all Jarvis references to Atlas", and the
same minute: "I don't want the term Jarvis to still work." This tool is the
mechanical half of that: it rewrites the WORD "Jarvis" (and "Jarvis's") to
"Atlas" wherever it is the assistant's name in text a person reads or hears,
and in the tests that pin that text, so both change together.

It is deterministic and safe to run again: a second run changes nothing. That
matters because about sixty pull requests are open at once - this can be re-run
on the newest main right before a merge, and an open pull request that adds a
new "Jarvis" sentence can run it on its own branch.

What it deliberately does NOT touch, and why:

* Identifiers - jarvis_*.py, JarvisRuntime, com.jarvis.client, JARVIS_* - only
  the whole capitalised word is matched. The 2026-11-18 ruling: nobody renames a
  module chasing the display name.
* Names Windows or the phone has already stored: Credential Manager targets
  ("Jarvis Backend/...", "Jarvis Desktop/pairing token"), scheduled task names
  ("Jarvis Ollama - ...", "Jarvis Personal Data Backup"), folders on disk
  ("Jarvis Wiki", "Jarvis Backups", "...\\Jarvis\\..."), the local root
  certificate's name, and the installed product name "Jarvis Desktop". Renaming
  any of these in code without a migration loses saved keys or data, so each
  moves later with its own read-old-write-new step.
* Dated records (CHANGELOG.md, docs/DECISIONS.md, changelog.d/, decisions.d/,
  any file or folder with a date in its name, field-test-archive/, videos/):
  they say what was true when they were written.
* Backend patches and the published base files they apply to
  (jarvis-backend/jarvis_gate.py, jarvis_hud.py and five more). A patch's
  context lines must match the owner's own file and the stand-in the patch
  tests rebuild, so changing their words here breaks the update of a live PC.
  Those words move separately, through the base and the repair tool.
* The old wake model's own lines (`hey_jarvis`: its file, its id and its title
  in the phrase table), which leave with that model and a settings migration,
  the bare name on its own as a literal ("Jarvis", /Jarvis/), and
  lines that mention both names (a guard that Jarvis is NOT in some text, a list
  that refuses both window titles): those are changed by hand, because a blind
  swap would turn `"Jarvis" not in X` into `"Atlas" not in X`.

Usage:
    python3 tools/rename_to_atlas.py            # rewrite the tree
    python3 tools/rename_to_atlas.py --check    # exit 1 if anything is left to change
    python3 tools/rename_to_atlas.py --list     # print every line it would change
    python3 tools/rename_to_atlas.py --skipped  # print the lines left for a person
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: The capitalised word on its own. A slash before it is allowed only where it
#: opens a JavaScript pattern (`/Jarvis wants .../`), never inside a path, and
#: right after a written line break (`\\nJarvis: hello`).
WORD = re.compile(
    r"(?:(?<![A-Za-z0-9_.\-/\\#])|(?<=[\s(,=!]/)|(?<=\\[ntbsW]))Jarvis"
    r"(?![A-Za-z0-9_#])(?!\\(?![sbwdSBWD.,?!'\"]))"
)

#: Names already stored outside the code, or a product/repository name.
#: The word stays where one of these covers it.
PROTECTED = re.compile(
    r"Jarvis (?:Backend|Desktop|Big Model)\\?/"
    r"|Jarvis brief changes key"
    r"|Jarvis Ollama"
    r"|Jarvis Personal Data Backup"
    r"|Jarvis Wiki"
    r"|Jarvis Backups"
    r"|Jarvis Copy"
    r"|Jarvis Local Mesh"
    r"|Jarvis Desktop"
    r"|Jarvis Models"
    r"|Jarvis pictures"
    r"|Jarvis github"
    r"|[Ee]pic Jarvis"
)

#: A line like these needs a person: a swap would change what it means.
NEEDS_A_PERSON = re.compile(
    r"(?i:hey_jarvis)"
    r"|\bAtlas\b"
    r"|['\"`/]Jarvis['\"`/](?!s\b)"
    r"|Jarvis\|"
    r"|\|Jarvis"
)

#: A line that carries this mark is never touched: test data whose bytes are
#: fixed elsewhere (a base64 blob, a signature, a quoted file from the PC).
KEEP_MARK = "atlas-rename: keep"

#: The wake-word machinery matches spoken names and describes the real old
#: model ("openWakeWord's pre-trained hey jarvis model"). These files change by
#: hand, together with that model's removal and a settings migration.
WAKE_FILE = re.compile(
    r"(?:^|/)(?:jarvis_(?:wakeword|microwake|wakebank|speech|voice_enroll|bakeoff)\.py"
    r"|test_(?:wakeword|voice_enroll|voice_strict|wake_follow_up_timing|better_voice)\.py"
    r"|gen_wakebank\.py|train_wakeword\.py|voice-training[^/]*|wake-(?:copy|switch)\.mjs)$"
)

#: Whole files that are records, generated snapshots, or not shipped.
RECORD_FILES = {
    "CHANGELOG.md",
    "docs/DECISIONS.md",
    "THIRD-PARTY-NOTICES.txt",
    # Registers that quote the changelog and the record word for word.
    "docs/CLAIMS.tsv",
    "docs/defect-register.tsv",
    "docs/DEFECT-REGISTER.md",
    "CLAUDE.md",
    "backend/jarvis-self-code.json",
    "jarvis-backend/jarvis-self-code.json",
    "backend/jarvis_recent_changes.py",
    "jarvis-backend/jarvis_recent_changes.py",
    "tools/rename_to_atlas.py",
    # Signed test vectors: the signature covers these exact words, and the test
    # key's private half is not in the repository, so the words cannot move.
    # Written by backend/test_approval_contract.py --write from the gate's own
    # words (jarvis_gate.py and its patches, which this tool leaves alone).
    "jarvis-client/app/src/test/resources/contract/pending-rows.json",
    "jarvis-desktop/tests/fixtures/pending-rows.json",
    # Written by tools/gen_projects_cases.py from a sample project named
    # "Jarvis Desktop" (an owner's own project name, not the assistant's).
    "jarvis-desktop/tests/fixtures/projects-cases.json",
    "jarvis-client/app/src/test/resources/contract/projects-cases.json",
    # Written by tools/gen_card_words_cases.py, partly from the gate's words.
    "jarvis-desktop/tests/fixtures/card-words-cases.json",
    "jarvis-client/app/src/test/resources/contract/card-words-cases.json",
    # Quotes the owner's real jarvis_hud.py word for word, as the patch's pre-image.
    "backend/test_cloud_say_yes.py",
    "tools/gen_approval_sign_cases.py",
    "backend/test_approval_sign.py",
    "jarvis-desktop/tests/fixtures/approval-sign-cases.json",
    "jarvis-client/app/src/test/resources/contract/approval-sign-cases.json",
    # Written by tools/gen_voice_status_cases.py, gen_voice_training_cases.py
    # and gen_phone_voice_cases.py, partly from the wake-word modules, whose
    # sentences change with the wake model in their own change. Rebuilt from
    # a fresh run, never by this tool.
    "jarvis-desktop/tests/fixtures/voice-status-cases.json",
    "jarvis-desktop/tests/fixtures/voice-training-cases.json",
    "jarvis-client/app/src/test/resources/contract/phone-voice-cases.json",
}
RECORD_PREFIXES = (
    "changelog.d/",
    "decisions.d/",
    "field-test-archive/",
    "backend/patch-history/",
    "videos/",
    "jarvis-android/",
    ".dsh-scratch/",
    # Blocks quoted from the owner's live jarvis_hud.py / jarvis_gate.py, which
    # the deploy tool finds in that file word for word.
    "tools/hud-deltas/",
)
#: The published base files backend patches apply to (their `+++ b/...` targets).
PATCHED_BASE = {
    "jarvis-backend/jarvis_hud.py",
    "jarvis-backend/jarvis_gate.py",
    "jarvis-backend/jarvis_extract.py",
    "jarvis-backend/jarvis_skills.py",
    "jarvis-backend/jarvis_models.py",
    "jarvis-backend/jarvis_memory.py",
    "jarvis-backend/jarvis_events.py",
    # ...and the repository's own copies of two of them, which must stay byte
    # for byte the same as the base's (tools/check_stale_twins.py).
    "backend/rebuilt/jarvis_events.py",
    "backend/rebuilt/jarvis_memory.py",
}
DATED = re.compile(r"20\d\d-\d\d-\d\d")


def in_scope(path: str) -> bool:
    if path in RECORD_FILES or path in PATCHED_BASE:
        return False
    if path.startswith(RECORD_PREFIXES) or path.endswith(".patch"):
        return False
    if DATED.search(path) or WAKE_FILE.search(path):
        return False
    return True


#: Generators whose committed output copies words from the sources above. Run
#: in this order after a rewrite (`--regen`); each one's own check names it.
REGEN = (
    ["tools/gen_feature_guide_catalogue.py"],
    ["tools/gen_tool_targets.py"],
    ["tools/gen_history_cases.py"],
    ["tools/gen_hardware_cases.py"],
    ["tools/gen_menu_cases.py"],
    ["tools/gen_card_words_cases.py"],
    ["tools/gen_personalities.py"],
    ["tools/gen_projects_cases.py"],
    ["tools/gen_approval_sign_cases.py"],
    ["tools/gen_settings_cases.py"],
    ["tools/gen_feature_directory.py"],
    ["tools/gen_plugin_catalogue.py"],
    # THIRD-PARTY-NOTICES.txt is a record this tool leaves alone, but its
    # opening paragraphs are written by this generator from its own words.
    ["tools/gen_notices.py"],
    ["backend/test_approval_contract.py", "--write"],
)


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "grep", "-Il", "-P", "-i", "jarvis"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    ).stdout
    return [p for p in out.splitlines() if p and in_scope(p)]


def swap_line(line: str) -> str:
    keep = [m.span() for m in PROTECTED.finditer(line)]

    def repl(m: re.Match) -> str:
        s = m.start()
        if any(a <= s < b for a, b in keep):
            return m.group(0)
        return "Atlas"

    out = WORD.sub(repl, line)
    if out != line:
        # "a Jarvis section" becomes "an Atlas section": the article follows the vowel.
        out = re.sub(r"\b([Aa]) Atlas\b", r"\1n Atlas", out)
    return out


#: The lower-case word, as Atlas's own phrase matching and phrase lists spell
#: it ("open jarvis settings", r"\bjarvis\b"). The owner's ruling: "I don't
#: want the term Jarvis to still work", so these become "atlas" - never an
#: added alias. A data key ("jarvis": true), an event name ("jarvis:open"), a
#: log prefix ("[jarvis]"), a byte string that is checked against stored data
#: (b"jarvis chat history") and file or module names are left alone: only a
#: string with a space in it, or a pattern, counts as words.
LOWER = re.compile(
    r"(?:(?<![A-Za-z0-9_.\-/\\@\[#])|(?<=\\[bsW]))jarvis"
    r"(?![A-Za-z0-9_\-./@\]:#])(?!\\(?![sbwdSBWD,?!'\"]))"
)
PATTERNISH = re.compile(r"\\b|\(\?:|\(\?i|\|")
STR_LIT = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'')
#: Lower-case names that are not Atlas's words: the repository's name, the
#: film character asked about by name, the owner's real folder
#: ("Open jarvis files"), the installed product as Windows lists it ("jarvis
#: desktop"), and the separate OpenJarvis project's own commands.
LOWER_PROTECTED = re.compile(
    r"(?i:open jarvis files)|jarvis desktop|openjarvis|jarvis (?:serve|doctor)\b"
    # The owner's repository is still named Epic-Jarvis, and "are you JARVIS
    # from Iron Man" is a question about the film, answered as Atlas.
    r"|epic.{0,10}jarvis|jarvis.{0,12}from.{0,8}iron"
)
#: Prompt-injection detection keeps catching text addressed to the old name as
#: well as the new one: those patterns are widened by hand, never narrowed.
LOWER_SKIP = ("jarvis_injection.py",)
CODE_EXT = (".py", ".kt", ".kts", ".rs", ".js", ".mjs", ".ts", ".json", ".html")


#: A line that guards AGAINST the old word, or names it as a key, keeps it.
LOWER_GUARD = re.compile(
    r"doesNotMatch|assertFalse|assertNotEquals|NotContain|\bnot\s+in\b|\.not\."
    r"|[\"'`]jarvis[\"'`](?!s\b)|\\\"jarvis\\\"|\\'jarvis\\'"
)


def _wordy(content: str) -> bool:
    return bool(re.search(r"\s", content)) or bool(PATTERNISH.search(content))


def swap_lower_in_strings(line: str, path: str = "") -> str:
    """Swap the lower-case word inside string literals that hold words."""
    stripped = line.lstrip()
    if stripped.startswith(("#", "//", "*", "/*", "<!--")) or "OpenJarvis" in line:
        return line
    if LOWER_GUARD.search(line):
        return line

    def lit(m: re.Match) -> str:
        body = m.group(0)
        start = m.start()
        # b"..." byte strings are compared with stored bytes: never touched.
        if start > 0 and line[start - 1] in "bB":
            return body
        if not LOWER.search(body) or not _wordy(body[1:-1]):
            return body
        if LOWER_PROTECTED.search(body):
            return body
        return _dedupe(LOWER.sub("atlas", body))

    out = STR_LIT.sub(lit, line)
    # A JavaScript pattern literal: /\bjarvis\b/ or /(?:atlas|jarvis)/.
    if out == line and path.endswith((".js", ".mjs", ".html", ".ts")) and not LOWER_PROTECTED.search(line) and re.search(
        r"/[^/\n]*(?:\\b|\\s|\(\?:|\|)[^/\n]*jarvis|/[^/\n]*jarvis[^/\n]*(?:\\b|\\s|\||\))", line
    ):
        out = _dedupe(LOWER.sub("atlas", line))
    return out


def _dedupe(text: str) -> str:
    """`(?:atlas|atlas)` reads as a typo: keep one."""
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"(?<=[(|:])atlas\|atlas(?=[|)])", "atlas", text)
    return text


def process(path: str, write: bool, report_changed, report_skipped) -> bool:
    p = ROOT / path
    try:
        text = p.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return False
    lines = text.splitlines(keepends=True)
    changed = False
    lower_ok = path.endswith(CODE_EXT) and not path.endswith(LOWER_SKIP)
    for i, line in enumerate(lines):
        has_cap = bool(WORD.search(line))
        has_low = lower_ok and bool(LOWER.search(line))
        if not (has_cap or has_low):
            continue
        if KEEP_MARK in line:
            continue
        if NEEDS_A_PERSON.search(line):
            if report_skipped and has_cap:
                report_skipped(path, i + 1, line)
            continue
        new = swap_line(line) if has_cap else line
        if has_low:
            new = swap_lower_in_strings(new, path)
        if new != line:
            changed = True
            if report_changed:
                report_changed(path, i + 1, line, new)
            lines[i] = new
    if changed and write:
        p.write_text("".join(lines), encoding="utf-8", newline="")
    return changed


def claims_anchors(write: bool) -> bool:
    """docs/CLAIMS.tsv cites document headings. A heading this tool renamed is
    cited by its new words; a changelog or decision title stays as it was."""
    p = ROOT / "docs" / "CLAIMS.tsv"
    if not p.exists():
        return False
    text = p.read_text(encoding="utf-8")

    def fix(m: re.Match) -> str:
        path, head = m.group(1), m.group(2)
        if not in_scope(path):
            return m.group(0)
        return path + "#" + WORD.sub("Atlas", head)

    new = re.sub(r"((?:docs|backend|jarvis-[a-z]+)/[^\s#\t\"]+\.md)#([^\t\"]+)", fix, text)
    if new != text and write:
        p.write_text(new, encoding="utf-8", newline="")
    return new != text


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true")
    g.add_argument("--list", action="store_true")
    g.add_argument("--skipped", action="store_true")
    ap.add_argument("--regen", action="store_true",
                    help="after the rewrite, re-run the generators whose output copies the words")
    a = ap.parse_args(argv)

    def show_changed(path, n, old, new):
        print(f"{path}:{n}: {new.rstrip()}")

    def show_skipped(path, n, line):
        print(f"{path}:{n}: {line.rstrip()}")

    files = tracked_files()
    n_changed = 0
    for path in files:
        if process(
            path,
            write=not (a.check or a.list or a.skipped),
            report_changed=show_changed if a.list else None,
            report_skipped=show_skipped if a.skipped else None,
        ):
            n_changed += 1
    if claims_anchors(write=not (a.check or a.list or a.skipped)):
        n_changed += 1
    if a.check:
        if n_changed:
            print(f"{n_changed} file(s) still say Jarvis where a person reads it. "
                  "Run: python3 tools/rename_to_atlas.py")
            return 1
        print("No file left to change.")
    elif not (a.list or a.skipped):
        print(f"Changed {n_changed} file(s).")
        if a.regen:
            for cmd in REGEN:
                print("+", " ".join(cmd))
                r = subprocess.run([sys.executable, "-B", *cmd], cwd=ROOT)
                if r.returncode:
                    print(f"FAILED: {' '.join(cmd)}")
                    return r.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
