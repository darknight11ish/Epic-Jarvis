#!/usr/bin/env python3
"""Check every claim in docs/CLAIMS.tsv against the code, in both directions.

    python3 tools/check_claims.py [--list] [-v] [--use-env-backend] [register.tsv]

The register is `docs/CLAIMS.tsv` unless a path is given; the argument is how
`backend/test_claims.py` points this check at one broken row at a time.

THE MACHINE'S OWN `JARVIS_BACKEND` IS IGNORED (2026-10-25), exactly as
`backend/run_suites.py:881-884` ignores it. That variable is set for the owner's
Windows account on this PC and names the LIVE backend folder, and
`backend/_where.py` puts that folder first on `sys.path` - so a `test:` row used
to run its suite against live code without anybody typing anything. On
2026-10-25 that made this checker report claim MED-01 as no longer holding
(`backend/test_medical_advocate.py exited 1: AssertionError:
MedicalStoreUnavailable not raised`) against a suite that is 95/95 green with the
variable removed: a red register, and a `main` that was never red. A check run is
about THIS CHECKOUT unless a person says otherwise. So each suite is started with
the variable removed (`_suite_env`), one line names the value that was ignored,
and `--use-env-backend` passes it through on purpose. That environment is passed
to `subprocess.run(env=...)` explicitly, so nothing inherited from a parent
process can put the value back.

AND EVERY SUITE IS STARTED OFFLINE (2026-11-13), with the same six switches
`backend/run_suites.py` forces (`OFFLINE_ENVS`). The runner's rule is that a model
download is never something a hermetic suite run may opt into, and this checker
did not hold it: on the owner's PC the Live settings parity suite (claim C101)
fetched five model files inside one turn and created an empty `memory.db`, which
tripped a check that a carded change writes no settings file - a desk red that CI,
where the runner forces the switches, never saw. With them the same suite runs
1042 checks green and fetches nothing.

AND A SUITE RUN LEAVES NO BYTECODE IN THE TREE (2026-11-13), for the same
reason and from the same place: `backend/run_suites.py:1452-1453` starts every
suite with `PYTHONDONTWRITEBYTECODE=1`. Without it, the desk's SECOND register
run was red on D06 - the first run's suites imported base-only modules and left
`jarvis-backend/__pycache__`, which `backend/test_base_matches_repo.py` refuses.
A check must not make the tree it is checking dirty for the next check.

WHY THIS EXISTS. This project writes down what it knows in prose - a decision
log, audit reports, design docs - and for a long time nothing checked any of
it. On 2026-10-05 five false statements reached the owner in one day, and every
one of them was a sentence somebody had trusted instead of re-checking:

  * `CLAUDE.md`'s "Owner decisions recorded, not yet built" queue listed
    tap-to-talk on the phone, which had been built on 2026-10-01 (`eabca34d`);
  * the owner was told the phone's read-only past-approvals list did not exist,
    which `docs/audit-reports-2026-09-29-30/49-audit-a1ef1de0.md:53` had
    already recorded as *"It is built. It is only reachable via Inbox."*;
  * docs and product strings said the second graphics card "is not installed",
    which `nvidia-smi` on the owner's PC contradicts (an RTX 2060 12 GB);
  * a design doc promised a phone screen that appears nowhere in the tree.

The knowledge was in the repository. Nothing surfaced it. This is what
surfaces it: one row per claim, each with a check a machine can run.

WHAT A ROW MEANS. Five tab-separated columns - id, claim, check, state,
source. The `check` is evidence FOR the statement the row makes, so:

  * `state` is `built` and the check PASSES - the claim still holds;
  * `state` is `open` and the check FAILS - a real gap, still open;
  * `state` is `unverifiable` - no definite check exists, and the `check`
    column carries the reason instead. Nothing is guessed.

IT FAILS IN TWO DIRECTIONS, and the second is the whole point:

  1. a `built` row whose check now FAILS - the thing regressed, or the claim
     was wrong when it was written;
  2. an `open` row whose check now PASSES - the gap CLOSED and this register is
     stale, so the row must be updated (usually to `built`).

Without the second direction the register rots exactly like the prose it
replaced: a row that says "not built" outlives the build, and the next reader
trusts it. That is how tap-to-talk was reported as missing on 2026-10-05.

A `check` is written the way it should read when the claim is TRUE, which is
why an `open` row often carries a `grep` for the thing that does not exist yet,
and a row about stale prose carries an `absent` for the wrong sentence. When
somebody fixes that prose the `absent` starts passing, and rule 2 above tells
the next reader to flip the row.

THE EIGHT KINDS, each with a definite answer:

  * `file:<path>` - this file exists (repo-relative, `/` separators);
  * `no-file:<path>` - this file is NOT there. `file:`'s mirror, and it was
    added on 2026-10-05 for a real claim the first register could not write
    down: `docs/README.md` records `docs/SOURCE-BUNDLE.md` as "Removed
    2026-10-05" while the file is still in the tree, tracked. `absent:` cannot
    carry that row, because it needs the path to exist in order to look inside
    it - so a claim that something was deleted had no kind at all, and a
    finding with no kind is a finding that gets dropped;
  * `grep:<path>:<pattern>` - this text is present. `<path>` may be a
    file or a directory (then every text file under it is read);
  * `absent:<path>:<pattern>` - this text is NOT present;
  * `test:<suite>` - running this suite exits 0, it PASSED at least one check
    (or its whole body skipped for a limit of this machine named in
    `ENVIRONMENT_SKIPS`; the zero-check rule is the paragraph after the next
    one), AND it printed no skip that is about the code rather than this
    machine (a bare `backend/...` name, a repo-relative `*.py`, or a bare file
    name resolved under `backend/`; the skip rule is the next paragraph);
  * `number:<doc>:<path>:<value>` - the figure `<value>` is written in `<doc>`
    AND the same number appears in `<path>`, comparing digits only so
    `7,680` and `7680` and `60_000` are the same figure;
  * `symbol:<path>::<name>` or `symbol:<path>#<heading>` - the file exists AND
    contains that named declaration or that markdown heading (architect
    ruling A, 2026-11-25). `::` names a DECLARATION - a Python `def`/`class`,
    a Rust `fn`/`struct`/`const`, a JS `function`/`const`, a Kotlin
    `fun`/`val`/`class`/`object` - matched case-sensitively after the keyword
    that declares it, never a mention in prose. `#` names a markdown heading,
    matched case-insensitively on its text with whitespace collapsed. This is
    the kind that does not rot when a file grows above the place it names.
  * `changelog:"<bold title>"` - `CHANGELOG.md` carries a bullet whose own
    bold title is exactly this text (2026-11-25). A rolled changelog bullet has
    no markdown heading and no declaration, so neither `doc.md#heading` nor
    `path::symbol` can name it; its bold title is the part that survives an
    edit above it. Matched case-sensitively on the title's text with whitespace
    collapsed, so a title that wraps across a line break still matches and a
    reworded title fails. The title is QUOTED because a real one carries
    punctuation a bare form could not (`:`, `,`, backticks, even a `#`).

A CLAIM'S `source` MAY USE THE SAME DURABLE FORMS (2026-11-25). Beside
`path:line` - which is still accepted, and still rots as soon as an edit lands
above it - a source may be `path::symbol`, `doc.md#heading` or
`changelog:"<bold title>"`. `read_register` verifies every source: the file
must be in the tree, a `:line` must be inside the file, and a
symbol/heading/changelog title must really be present. So a renamed function, a
reworded heading or a reworded changelog title turns the register red the day
it moves, instead of leaving a citation that points at a sentence the document
no longer has. The migration of the worst-rotted rows is why this exists; the
source comment in `docs/CLAIMS.tsv` says which form to use.

A claim that needs judgement goes in as `unverifiable` with the reason in the
`check` column - never as a guess. A reason that begins with one of the kinds
above is refused, because a row that names a definite check cannot be
unverifiable.

A SKIP IS NOT PROOF. `test:` used to read success from the exit code alone, and
a suite can exit 0 having deliberately not run a check.
`backend/test_data_backup.py` prints `skip  ...` and returns 0 when
`refuse_write_into_a_locker` is absent from the tool, so removing that safety
guard left claim F11 printed as built. This check therefore reads the skip
lines a suite prints and, unless the reason is a limitation of THIS MACHINE,
withholds proof from every row that names the suite.

Why not "any skip is a failure": `backend/test_data_backup.py` prints one
unconditionally - the fixture that needs `icacls` - so that rule would turn its
four green rows (F06, F08, F10, F11) red on every platform, not because a claim
stopped holding but because this machine cannot build the fixture. So the skip
reasons that are about the machine are listed per suite in
`ENVIRONMENT_SKIPS`, and anything else - including the missing-guard reason
this rule exists for - is unproven. Two limits, written down rather than hoped
away: a skip in a suite withholds proof from every row naming that suite (a row
names the suite as its evidence, not one check inside it), and a new
environmental skip with a new wording makes its row red until its reason is
added to that list - loud, never silent. A suite that skips in a convention it
never prints, and prints no summary this check can read, can still hide one;
nothing can read what a suite does not say.

AN ACCEPTED SKIP IS STILL PRINTED (2026-11-13). Being a limit of this machine
buys the row its proof; it does not buy silence. A row proven through
`ENVIRONMENT_SKIPS` was NOT looked at by the check that suite skipped, so every
run names the suite, quotes the skip line and counts the rows that rest on it -
whether or not `-v` was typed. That is the same rule as `docs/FIELD-TEST`'s
"BLOCKED and NOT-TESTABLE are never counted as passes", applied to a suite: the
row may stay proven, but the skip never reads as a pass.

A SUITE THAT PASSED NOTHING IS NOT PROOF (2026-11-18, external review). The
skip rule above reads the skips a suite PRINTS, so it cannot see the one shape
that prints nothing at all: a suite that exits 0 having executed zero checks -
a loop over an empty list, a guard that can never be true, a `main()` that
returns before the first check. That suite is indistinguishable from one that
verified the claim, which is the exact hole the whole register exists to keep
shut. `backend/run_suites.py` has failed this shape since 2026-10-27
(`suite_result`: "ANY suite that exits 0 having PASSED NOTHING is a FAILURE",
`passed == 0`, no allowlist) - but that rule does not run in the `audit` job,
which is where this register is checked, so the hole stayed open here. This
check now holds the runner's rule too: it takes the suite's pass/fail/skip
counts from THE RUNNER'S OWN PARSER (`backend/run_suites.py:counts`, imported,
never re-written - two parsers would drift, and the drift would decide a
claim) and withholds proof when `passed == 0`.

ONE EXEMPTION, and it is the ruling's own: a suite whose whole body is skipped
for a documented limit of this machine. That is the `ENVIRONMENT_SKIPS` case,
not a hole - but it needs BOTH halves to be one. The suite's own path must be
keyed there, AND the suite must have printed a skip this check accepts: an
entry records why a skip happened, it cannot document a skip that never
happened, so a silent suite cannot buy its silence back with an entry. A row
proven this way is still named on every run, the way every accepted skip is.

WHAT COUNTS AS "THERE". Every path a row names is judged against the TRACKED
tree - `git ls-files` - and not against the folder this happens to run in. A
working copy carries files no clone has: agent scratch, build output, a
gitignored copy of a real file. Judging those answers a question about one
machine while reading as a claim about the repository, and it is how this check
went red at a desk while CI stayed green - an untracked file with the name a
`no-file:` row names is "still there" here and absent everywhere else. Outside
a git repository there is nothing to ask but the folder, so that fallback
exists, and it is the only one.

THE DECISION RECORD IS TWO PLACES SINCE 2026-10-28. A new owner decision is
written as ONE file under `decisions.d/` and rolled into `docs/DECISIONS.md`
later by `tools/roll_decisions.py` (`decisions.d/README.md` says how), so a row
that names the record reads BOTH: the rolled file and the fragments not yet
rolled. Without that, a claim added beside its own decision could not be checked
until somebody ran a roll - and an `absent:` row would stop seeing a sentence
the moment it came back as a fragment, which is the direction that must never go
quiet. The fragments are read through the same tracked-tree rule as everything
else: a scratch copy under `decisions.d/` is not evidence about the repository.

`--repo PATH` points this check at a copy of the repository, the same reason the
register path is an argument: `backend/test_claims.py` uses both to prove what a
`grep:` row does when the sentence lives only in a fragment, without writing a
fragment into the real tree.

`--list` prints every row it checked, so "nothing is wrong" can be told apart
from "nothing was looked at" (the lesson `check-tokens.py` writes down about
its own missing files). The summary line prints the counts either way.

Exit code is non-zero only for a real violation: a broken direction above, or
a register this check cannot read (a missing column, an unknown kind or state,
a duplicate id, a row whose `check` is a kind it does not know). A malformed
register is never a silent skip - a row nobody can evaluate is a row nobody
checked.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

#: The checkout THIS FILE lives in, fixed for the whole run. `REPO` below is not
#: always this: `--repo` repoints it at a copy of the repository to judge paths
#: against, and a path fixed by the checker's own location -
#: `backend/run_suites.py`, whose count parser this check imports - must keep
#: pointing at the real checkout even then. A throwaway `--repo` has no
#: `backend/run_suites.py`, and importing one from it would be a different parser
#: than the runner's.
CHECKOUT = Path(__file__).resolve().parent.parent

#: What every path a row names is judged against: the checkout above, unless
#: `--repo` points the run at a copy of it.
REPO = CHECKOUT
REGISTER = CHECKOUT / "docs" / "CLAIMS.tsv"

#: The decision record, repo-relative, as a row spells it - and the folder the
#: fragments not yet rolled into it live in. A `grep:`/`absent:` naming the
#: record reads both (see THE DECISION RECORD IS TWO PLACES in the docstring).
DECISION_RECORD = "docs/DECISIONS.md"
DECISION_FRAGMENTS = "decisions.d"

#: The one file a `changelog:` citation names. A rolled bullet there carries a
#: bold title but no heading and no declaration, which is why it needed a form
#: of its own; there is deliberately no path in the form, because there is only
#: one changelog to cite.
CHANGELOG = "CHANGELOG.md"

#: Columns, in order. A row with any other number is refused rather than
#: guessed at, because a register whose shape is uncertain cannot be checked.
COLUMNS = ("id", "claim", "check", "state", "source")

#: The eight kinds a `check` may be, each with a definite answer. `symbol` was
#: added 2026-11-25 (architect ruling A) so a claim can name a declaration or a
#: heading that survives normal edits, instead of a `grep:` for a sentence that
#: may be reworded - and so a row's `source` can use the same durable forms.
#: `changelog` joined the same day for the changelog bullets no heading and no
#: declaration can name, and it is the same two roles: a `changelog:` check row,
#: and a `changelog:` `source` cell.
KINDS = ("file", "no-file", "grep", "absent", "test", "number", "symbol",
         "changelog")

#: The ambient variables that name state OUTSIDE this checkout - the review
#: gates' repository and the defect register file. They are set at USER level on
#: the owner's PC and absent in CI, so a `test:` row's suite that reads them
#: judges a different tree at the desk than on a runner (architect ruling B,
#: 2026-11-25). `_suite_env` removes them unless `--repo` names a repository.
AMBIENT_REPO_ENVS = ("JARVIS_REVIEW_REPO", "JARVIS_DEFECT_REGISTER")

#: The three states a row may carry.
STATES = ("built", "open", "unverifiable")

#: Directories a directory-wide `grep`/`absent` never reads: build output,
#: caches, vendored packages and the audit pass's own scratch. The last is
#: gitignored and holds whole copies of backend files, so reading it would
#: make this check answer a question about files no clone carries.
SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", "target",
        "dist", "build", ".mypy_cache", ".pytest_cache", ".ruff_cache",
        "dshwork"}

#: A file larger than this is not read, and SAYS SO rather than passing. The
#: repository's biggest text file is 13.5 MB; a pattern that only matches
#: inside one of those is not a check anyone can rely on.
MAX_BYTES = 8 * 1024 * 1024

#: How long a `test:` row may run before it is a failure. The ceiling is for a
#: hang, not for a slow machine.
#:
#: RAISED 600 -> 900 s on the owner's 2026-11-10 00:05 PT Gemini ruling (Q2).
#: `backend/test_live_settings_parity.py` passed all 935 of its checks in
#: 606.6 s - 6.6 s over the old cap - because Jarvis grew to 62 switchable
#: tools and 180+ features across waves 8-14. The ruling's other half is that
#: the suite caches its repeated static reads to get back well under this
#: ceiling; the two changes together make the desk timeout permanent without
#: splitting claim row C101 or inventing an "environment-dependent" category.
TEST_TIMEOUT = 900

#: The explicit opt-in to run each `test:` row's suite against the backend folder
#: `JARVIS_BACKEND` names - the owner's LIVE folder on this PC. The same flag,
#: spelled the same way, as `backend/run_suites.py:830`: one word for one thing,
#: so nobody has to learn a second name for the choice they already made once.
USE_ENV_BACKEND_FLAG = "--use-env-backend"

#: The model loaders are OFFLINE in every suite's environment, with the same six
#: switches and the same values `backend/run_suites.py` forces on every run it
#: starts (`OFFLINE_ENVS`, added 2026-10-18). A claims check starts suites the
#: way the runner does; without this it did not, and on 2026-11-13 that was not
#: theoretical. Claim C101's Live settings parity suite imports the memory store,
#: and that store fetches its five model files from Hugging Face on a cold cache:
#: at the owner's desk it spent about two and a half minutes inside one turn and
#: created an empty `memory.db` in the suite's own config folder - which tripped a
#: check that a carded change writes no settings file. With the runner's own
#: offline switches the same suite is 1042 checks green and fetches nothing.
#: Forced, not defaulted: `run_suites.py`'s rule is that a download is never
#: something a hermetic suite run may opt into, so a caller's `HF_HUB_OFFLINE=0`
#: cannot switch it back on in a claims run either.
OFFLINE_ENVS = {
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "HF_DATASETS_OFFLINE": "1",
    "HF_HUB_DISABLE_TELEMETRY": "1",
    "DO_NOT_TRACK": "1",
    "ANONYMIZED_TELEMETRY": "False",
}

#: The runner also starts every suite with bytecode writing OFF
#: (`PYTHONDONTWRITEBYTECODE=1`, `backend/run_suites.py:1452-1453`), so a suite
#: run leaves no `.pyc` anywhere in the checkout it is checking. This checker did
#: not hold that rule either, and on 2026-11-13 it was measurable: the desk's
#: SECOND register run was red on D06, because the first run's suites had
#: imported base-only modules and left `jarvis-backend/__pycache__`, which
#: `backend/test_base_matches_repo.py` correctly refuses. Nothing a `test:` row
#: does may leave a file in the tree it is checking.
NO_BYTECODE_ENVS = {"PYTHONDONTWRITEBYTECODE": "1"}

#: How the shipped suites print a skip. Three shapes are real in this tree
#: (measured 2026-10-24): `skip  <why>` (test_api_doc, test_media_index,
#: test_fault_probes, ...), `skip  <name> - <why>` (test_data_backup) and
#: `SKIP  <name>` followed by an indented reason (test_settings_tool). The word
#: boundary is `backend/run_suites.py`'s own (`_LINE["skipped"]`), so a check
#: named "skipped-this-week ..." is not read as a skip: the word has to end
#: there or be followed by a space, a tab or a colon. Matched at column 0 on
#: purpose - `check()`'s failure detail is indented by eight spaces, and a
#: detail that begins with the word "skip" is not a skip marker.
SKIP_MARKER = re.compile(r"^skip(ped)?(?=[ \t:]|$)", re.IGNORECASE)

#: The skip reasons that are a limitation of THIS MACHINE, keyed by the suite's
#: repo-relative path, so a skip carrying one of them leaves its row PROVEN.
#: Each was read off the suite that prints it (2026-10-24) and matched
#: case-insensitively against the skip line and any indented reason under it:
#:
#: * test_data_backup - "is not installed": the `cryptography` package, whose
#:   absence the suite itself tests the fallback for; "needs icacls": the ACL
#:   fixture cannot be built without Windows' icacls and the account's own name,
#:   and it is printed UNCONDITIONALLY - without this entry four green rows go
#:   red on every platform; "is not nt": a Windows-only question asked on
#:   another OS; "this is not windows" and "does not enforce it": the two
#:   Windows-only probes the 2026-11-04 long-path backup fix added - one can
#:   only run on Windows at all, the other needs a filesystem that enforces the
#:   Windows path limit. Both are machine limits, not missing guards, and the
#:   Linux backend job prints them; the suite itself still counts them as skips,
#:   never as passes.
#: * test_settings_tool - "not importable in this environment": a setter's
#:   module is not installed in this interpreter; the suite prints the count and
#:   never counts it as a pass.
#:
#: Everything else - including the `refuse_write_into_a_locker` skip this rule
#: exists for ("this build of the tool has no ...", "the guard is not in this
#: tree") - withholds proof. A new environmental skip needs its reason added
#: here; until it is, its row is red, which is the honest direction.
#:
#: SINCE 2026-11-18 an entry here is also the ONLY thing that exempts a suite
#: that passed nothing from the zero-check rule (see A SUITE THAT PASSED NOTHING
#: IS NOT PROOF in the module docstring) - and even then only when the suite
#: really printed the skip the entry covers. An entry cannot make an empty,
#: silent suite a pass; it records why a skip happened, not that one happened.
ENVIRONMENT_SKIPS = {
    "backend/test_data_backup.py": (
        "is not installed", "needs icacls", "is not nt",
        "this is not windows", "does not enforce it"),
    "backend/test_settings_tool.py": ("not importable in this environment",),
    # `backend/test_feedback_migration.py` used to need an entry here: it
    # copied the owner's live feedback.db and, on a CI runner with no such
    # file, printed "does not exist on this machine". Owner ruling Q9
    # (2026-11-09) replaced that with an explicit pre-v2 fixture built in
    # scratch, so the suite now runs in full everywhere and skips nothing -
    # there is no environmental skip left to allow.
    # The drag-and-drop suite (Wave 12, 2026-11-09) drives the REAL MarkItDown
    # converter in a child process when it can, and says so plainly when the
    # Python running the claims check has no MarkItDown installed. That is a
    # limitation of that Python environment, not a missing guard: the rest of
    # the suite still proves the one-file attachment path, the cap and the
    # refusals. Measured in the REQUIRED backend job's own environment on
    # 2026-11-09, where the optional package is absent.
    "backend/test_attached_file.py": ("markitdown is not installed",),
    # `backend/test_owner_check.py` (2026-11-13). On Windows the check that
    # would prove "off Windows there is no Windows Hello, so a risky approval
    # fails closed" cannot run: exercising the REAL path would raise a real
    # Windows Hello prompt, and no test may do that. The suite skips it and says
    # so in its own summary - a limit of the machine the suite is running on,
    # not a missing guard, because the same check runs in full on a machine that
    # is not Windows. Before this entry the skip withheld proof from claim C163
    # (the tool-switch approval card), so the register read red at the owner's
    # desk while nothing was wrong with the code. The skip is still printed by
    # every run, never counted as a pass (see ACCEPTED_ENVIRONMENT_SKIPS).
    "backend/test_owner_check.py": (
        "on windows the real check would raise a real prompt",),
}

#: The environment skips THIS RUN accepted: `(suite, line)` pairs, appended by
#: `check_test` and printed by `main`. A row proven through `ENVIRONMENT_SKIPS`
#: was NOT looked at by the check its suite skipped, so the skip is named on
#: every run - a skip that only shows with `-v` is a skip a reader of the plain
#: run never sees. Reset at the start of `main` (2026-11-13).
ACCEPTED_ENVIRONMENT_SKIPS: list[tuple[str, str]] = []

#: The counts every `test:` row's suite reported THIS RUN, appended by
#: `check_test` and summed by `main` into one line. Two reasons it is printed:
#: the zero-check rule reads these counts, so "N passed nothing" must be visible
#: in the run's own words rather than only in a failure; and a green run that
#: says how many checks it watched cannot be read as one that watched nothing
#: (the same "nothing is wrong vs nothing was looked at" rule `--list` follows).
#: Reset at the start of `main`, like the skip list above (2026-11-18).
TEST_ROW_COUNTS: list[dict[str, int]] = []

#: The summary line a suite may print for itself - `N passed, M skipped,
#: K failed` in any order (test_media_index prints the skipped count last).
#: `SUMMARY_LINE` is `backend/run_suites.py`'s own shape, so a sentence that
#: merely contains those words is not read as a suite's totals. Only used to
#: catch a suite that says it skipped more checks than it printed a readable
#: reason for: that row is unproven too.
SUMMARY_LINE = re.compile(r"^\s*\d+\s+(?:passed|failed)\b", re.IGNORECASE)
SKIP_SUMMARY = re.compile(r"\b(\d+)\s+skipped\b", re.IGNORECASE)

#: The line a Python traceback ENDS on, at column 0 where Python writes it -
#: `PermissionError: [WinError 5] Access is denied: ...`,
#: `jarvis_backup.RestoreError: could not replace a file (PermissionError)`.
#: See `exception_lines`: this is the half of a failure that a check reading
#: only `stdout` never saw.
TRACEBACK_EXCEPTION = re.compile(
    r"^[A-Za-z_][\w.]*(?:Error|Exception|Interrupt|Exit)\b.*$")


def relative(path: Path) -> str:
    try:
        return path.relative_to(REPO).as_posix()
    except ValueError:
        return path.as_posix()


# ---------------------------------------------------------------------------
#   What this check judges: the TRACKED tree, not the folder it is sitting in
# ---------------------------------------------------------------------------
# A working copy carries files no clone has: agent scratch, build output, a
# gitignored copy of a real file. Judging those answers a question about THIS
# folder while reading as a claim about the repository, and it is how this
# checker went red at a desk while CI stayed green - an untracked file with the
# name a `no-file:` row names is "still there" here and absent everywhere else.
# (It is how `dshwork/` and `.dsh-scratch/` made this file's sibling checkers
# red too; see `.gitignore`'s note on both.)
#
# So a path is judged by what `git ls-files` reports. The fallback is the whole
# folder walk, and it happens ONLY where there is no tracked tree to ask about:
# outside a git repository, or for an absolute path that is not inside this one.
# A plain copy of the files is a shape this check has to keep working in - a
# register is a list of repo-relative paths, and nothing about reading one needs
# git - and when git will not answer, the run SAYS SO rather than passing
# quietly on a judgement it never made.
_TRACKED: set[str] | None = None
_TRACKED_ASKED = False


def tracked_paths() -> set[str] | None:
    """Every repo-relative path `git ls-files` reports, or None when there is no
    repository here to ask.

    Asked once per run. `-z` rather than newline-separated output: a path with a
    space or a quote in it comes back quoted and unparseable without it, and a
    path this check cannot name is a path it cannot judge.
    """
    global _TRACKED, _TRACKED_ASKED
    if not _TRACKED_ASKED:
        _TRACKED_ASKED = True
        try:
            done = subprocess.run(
                ["git", "ls-files", "-z"], cwd=str(REPO), capture_output=True,
                text=True, encoding="utf-8", errors="replace")
            if done.returncode == 0:
                _TRACKED = {p for p in done.stdout.split("\0") if p}
        except OSError:
            _TRACKED = None
    return _TRACKED


def tracked_entry(where: str) -> str | None:
    """"file", "dir" or None - how the tree holds `where`.

    "dir" is a folder that carries tracked files: `file:docs` is a directory,
    not a file, and the old `is_file()`/`exists()` pair said so. A path the
    tracked tree does not hold at all is None, whatever is lying on the disk
    under that name.

    Outside a git repository the filesystem answers instead, which is the only
    thing there is to ask.
    """
    name = where.replace("\\", "/").strip("/")
    paths = tracked_paths()
    if paths is None or Path(where).is_absolute():
        # No repository to ask, or a path that is not inside this one at all.
        # The filesystem is then the only thing that can answer, and it is what
        # this check asked before the tracked tree was consulted.
        path = REPO / where
        if path.is_file():
            return "file"
        return "dir" if path.is_dir() else None
    if not name:
        return "dir"
    if name in paths:
        return "file"
    if any(p.startswith(name + "/") for p in paths):
        return "dir"
    return None


def in_the_tree(where: str) -> bool:
    """Is `where` part of the tracked tree at all (either kind of entry)?"""
    return tracked_entry(where) is not None


def tracked_files_under(path: Path) -> list[Path] | None:
    """The tracked files under `path`, or None when the folder must be walked.

    Same filters as the folder walk below - SKIP, MAX_BYTES, and files that are
    not on disk here - so the two answer alike; what differs is which files
    they are asked about.

    None means "there is no tracked tree to ask": no repository here at all
    (`--repo` on a plain copy, or this checker run outside git), or a path that
    is not inside this repository. The old version answered `[]` in the first
    case, which made a directory `grep:` in a plain copy report "nothing
    readable under ..." instead of walking the folder - a silent no rather than
    the documented fallback. Fixed 2026-10-28, the day `--repo` made it
    reachable.
    """
    paths = tracked_paths()
    if paths is None:
        return None
    try:
        rel = path.relative_to(REPO).as_posix()
    except ValueError:
        return None
    prefix = "" if rel in ("", ".") else rel.rstrip("/") + "/"
    out = []
    for name in sorted(paths):
        if not name.startswith(prefix):
            continue
        if any(part in SKIP for part in name.split("/")[:-1]):
            continue
        candidate = REPO / name
        try:
            if not candidate.is_file() or candidate.stat().st_size > MAX_BYTES:
                continue
        except OSError:
            continue
        out.append(candidate)
    return out


def text_files_under(path: Path):
    """Every file a directory `grep` reads, skipping SKIP and the oversized.

    Inside a repository this is the TRACKED files under `path`, so a pattern
    that only a scratch copy carries is not read as evidence about the
    repository, and neither is one a scratch copy has made `absent:` fail on.
    """
    if path.is_file():
        yield path
        return
    tracked = tracked_files_under(path)
    if tracked is not None:
        yield from tracked
        return
    for candidate in sorted(path.rglob("*")):
        try:
            rel = candidate.relative_to(REPO)
        except ValueError:
            rel = candidate
        if any(part in SKIP for part in rel.parts[:-1]) or not candidate.is_file():
            continue
        try:
            if candidate.stat().st_size > MAX_BYTES:
                continue
        except OSError:
            continue
        yield candidate


def read_text(path: Path):
    """(text, why-not) for one file. Binary files answer "not text"."""
    try:
        head = path.open("rb").read(4096)
    except OSError as err:
        return None, f"could not be read ({err})"
    if b"\x00" in head:
        return None, None                      # binary: silently not a match
    try:
        return path.read_text(encoding="utf-8", errors="replace"), None
    except OSError as err:
        return None, f"could not be read ({err})"


def is_decision_record(where: str) -> bool:
    """Does `where` name the decision record, in any spelling (separators, slashes)?"""
    return where.replace("\\", "/").strip("/") == DECISION_RECORD


def search(pattern: str, where: str):
    """(found at "path:line", why-not) for `pattern` under `where`.

    Plain substring, never a regular expression: a claim's check is written by
    hand from the sentence the claim came from, and a stray `.` or `(` in one
    silently matching something else is exactly the class of quiet wrongness
    this register exists to remove.

    `where` naming the decision record reads TWO places, because the record is
    two places since 2026-10-28: `docs/DECISIONS.md` and the fragments under
    `decisions.d/` not yet rolled into it. Both go through the tracked-tree
    rule, so neither a scratch copy nor an untracked one is evidence.
    """
    path = REPO / where
    if not in_the_tree(where):
        return None, f"no such path: {where}"
    candidates = list(text_files_under(path))
    if is_decision_record(where):
        candidates.extend(text_files_under(REPO / DECISION_FRAGMENTS))
    read_any = False
    for candidate in candidates:
        text, why = read_text(candidate)
        if why:
            return None, f"{relative(candidate)} {why}"
        if text is None:
            continue
        read_any = True
        at = text.find(pattern)
        if at >= 0:
            line = text.count("\n", 0, at) + 1
            return f"{relative(candidate)}:{line}", ""
    if not read_any:
        return None, f"nothing readable under {where}"
    return None, ""


def check_file(where: str):
    """Is this file in the TRACKED tree? The message is unchanged; what changed
    is who is asked (`git ls-files`, not the folder - see `tracked_entry`).

    One deliberate consequence: a tracked file whose deletion is not staged in
    the copy in front of this run still counts as present, because a clone gets
    it. The alternative reads as a claim about the repository and answers a
    question about one working copy, which is the defect this fixes.
    """
    kind = tracked_entry(where)
    if kind == "file":
        return True, f"{where} exists"
    if kind == "dir":
        return False, f"{where} is a directory, not a file"
    return False, f"{where} does not exist"


def check_no_file(where: str):
    """The mirror of `check_file`: this file (or directory) is gone FROM THE TREE.

    Both kinds of entry count on purpose - a claim that something was removed is
    not satisfied by leaving a folder of the same name behind. Nothing here
    confirms the removal was *wanted*; that is the claim's business, not this
    check's.

    A file that is only on this disk - agent scratch, a gitignored copy - is
    NOT the file: it is not in a clone, so a `no-file:` row about it is honest
    and this check says the claim holds. That was the whole report: a scratch
    file made a green register red on the machine that had the scratch.
    """
    if tracked_entry(where) is None:
        return True, f"{where} is gone"
    return False, f"{where} is still there"


def check_grep(where: str, pattern: str, want: bool):
    found, why = search(pattern, where)
    if why:
        return False, why
    if want:
        if found:
            return True, f"{pattern!r} is at {found}"
        searched = (f"{where} or {DECISION_FRAGMENTS}/"
                    if is_decision_record(where) else where)
        return False, f"{pattern!r} is not in {searched}"
    if found:
        return False, f"{pattern!r} is still at {found}"
    return True, f"{pattern!r} is gone from {where}"


def check_number(doc: str, path: str, value: str):
    """The figure in a document against the same figure where it is used.

    Digits only, so the thousands separator, the underscore and the unit a
    writer chose do not decide whether two places agree - `7,680`, `7680` and
    `60_000` are the same figure. What is compared is a number, not a spelling.
    """
    digits = re.sub(r"[,_]", "", value)
    if not digits.isdigit():
        return False, f"{value!r} is not a number this check can compare"
    doc_path = REPO / doc
    if not doc_path.is_file():
        return False, f"{doc} does not exist"
    doc_text, why = read_text(doc_path)
    if why:
        return False, f"{doc} {why}"
    if value not in doc_text:
        return False, f"{value!r} is not written in {doc}"
    where = REPO / path
    if not where.is_file():
        return False, f"{path} does not exist"
    text, why = read_text(where)
    if why:
        return False, f"{path} {why}"
    if digits not in re.sub(r"[,_]", "", text):
        return False, f"{digits} is not in {path}"
    return True, f"{value} in {doc} agrees with {digits} in {path}"


#: A symbol is a DECLARATION, not a mention (architect ruling A, 2026-11-25).
#: The name must follow a keyword that declares it, anchored at the start of a
#: line, with any run of MODIFIERS in front (`pub async fn`, `pub(crate) fn`,
#: `private suspend fun`, `export const`, `static mut`, an annotation such as
#: `@Composable`, an `extern "C"` block). The languages the ruling names -
#: Python `def`/`class`, Rust `fn`/`struct`/`const`, JS `function`/`const` - and
#: the Kotlin declarations this repository also cites (`fun`, `val`/`var`,
#: `class`, `object`) all read the same way. Case-sensitive: `faceSerious` is not
#: `FaceSerious`. A name in a comment or a docstring does not count as a
#: declaration (a plain word is not a modifier, so prose cannot slip through); a
#: `grep:` is the kind for a text mention.
SYMBOL_MODIFIERS = (
    "export", "default", "declare", "pub", "async", "unsafe", "const", "static",
    "public", "private", "internal", "protected", "override", "suspend", "inline",
    "operator", "open", "final", "abstract", "data", "sealed", "annotation",
    "value", "external", "extern", "tailrec", "infix", "lateinit", "actual",
    "expect", "readonly")

SYMBOL_DECLARATION = (
    r"(?m)^[ \t]*(?:(?:(?:" + "|".join(SYMBOL_MODIFIERS) + r")(?:\([^)\n]*\))?"
    r"|@[A-Za-z_][\w]*(?:\([^)\n]*\))?"
    r"|\"[^\"\n]*\")[ \t]+)*"
    r"(?:def|class|fn|struct|const|static(?:[ \t]+mut)?|function|fun|val|var|let|"
    r"object|interface|trait|enum|type)[ \t]+(?:<[^>\n]*>[ \t]*)?")

#: One markdown ATX heading - `# Title` to `###### Title`, indented at most
#: three spaces, with any run of closing `#`s ignored (CommonMark).
HEADING_LINE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$")


def symbol_present(text: str, name: str) -> bool:
    """Does `text` declare `name`? A declaration, not a mention - see above."""
    if not name:
        return False
    pattern = SYMBOL_DECLARATION + re.escape(name) + r"(?=[\s(:<{,=]|$)"
    return re.search(pattern, text) is not None


def heading_present(text: str, heading: str) -> bool:
    """Does `text` carry a markdown heading whose TEXT is `heading`?

    Case-insensitive, whitespace collapsed, matched on the heading's text
    (never its level, and never a substring of a longer heading) - the form
    `docs/FILE.md#section-heading` names. The heading's punctuation is part of
    it, so a reworded heading fails instead of quietly pointing at a nearby
    section.
    """
    want = " ".join(heading.split()).casefold()
    if not want:
        return False
    for line in text.splitlines():
        match = HEADING_LINE.match(line)
        if match and " ".join(match.group(1).split()).casefold() == want:
            return True
    return False


#: One changelog bullet and the bold title it OPENS with - `- **Title**`, or a
#: nested `  - **Title**`. The body may cross a line break, because the rolled
#: entries' titles wrap (`... not for` / `its own lane name (2026-10-06).**`);
#: it may NOT cross the start of another bullet. A bold phrase in the middle of
#: a bullet's prose is not a title, and proving the bullet still exists is the
#: whole point, so it does not count.
CHANGELOG_BULLET_TITLE = re.compile(
    r"(?ms)^[ \t]*[-*][ \t]+\*\*((?:(?!\n[ \t]*[-*][ \t]).)+?)\*\*")


def changelog_title_present(text: str, title: str) -> bool:
    """Does `CHANGELOG.md`'s `text` carry a bullet whose bold title is `title`?

    Case-SENSITIVE and whitespace collapsed: "the exact bold title" is the
    ruling's own words, so a title reworded in any letter fails. Whitespace is
    collapsed on both sides because a wrapped title must still match - the
    line break is not part of the title.
    """
    want = " ".join((title or "").split())
    if not want:
        return False
    for match in CHANGELOG_BULLET_TITLE.finditer(text or ""):
        if " ".join(match.group(1).split()) == want:
            return True
    return False


def quoted_title(rest: str):
    """(title, why-not) for the `"<bold title>"` half of a `changelog:` form.

    The title is quoted so it can carry the punctuation real titles carry - a
    colon, a comma, backticks, even a `#` (`... the serve decision #814 landed
    on the server`). A leading and trailing `"` are required; everything
    between them is the title, so a title that itself contains a quote still
    names itself exactly. An empty title is refused rather than matched.
    """
    text = (rest or "").strip()
    if len(text) < 2 or not text.startswith('"') or not text.endswith('"'):
        return None, ("changelog: needs a QUOTED bold title, e.g. "
                      'changelog:"The exact bold title text"')
    title = text[1:-1]
    if not " ".join(title.split()):
        return None, "changelog: names an empty bold title"
    return title, ""


def check_symbol(where: str, form: str, target: str):
    """(passed, detail) for a `symbol:` check: the file exists AND names it.

    `form` is "symbol" (`path::name`) or "heading" (`path#heading`). The file is
    judged by the TRACKED tree, like every other path in this checker, so a
    scratch copy is not evidence - and a binary file cannot hide a symbol.
    """
    kind = tracked_entry(where)
    if kind is None:
        return False, f"no such path: {where}"
    if kind != "file":
        return False, f"{where} is a directory, not a file"
    text, why = read_text(REPO / where)
    if why:
        return False, f"{where} {why}"
    if text is None:
        return False, f"{where} is not a text file, so no {form} can be read in it"
    if form == "symbol":
        if symbol_present(text, target):
            return True, f"{target!r} is declared in {where}"
        return False, (f"{target!r} is not declared in {where} (no def, class, "
                       f"fn, struct, const, function, fun, val or object names it)")
    if heading_present(text, target):
        return True, f"the heading {target!r} is in {where}"
    return False, f"no heading {target!r} in {where}"


def check_changelog(title: str):
    """(passed, detail) for a `changelog:` check: the bold title is there.

    `CHANGELOG.md` is judged by the TRACKED tree, like every other path in this
    checker, so a scratch copy of the changelog is not evidence - and a binary
    file cannot hide a title.
    """
    kind = tracked_entry(CHANGELOG)
    if kind is None:
        return False, f"no such path: {CHANGELOG}"
    if kind != "file":
        return False, f"{CHANGELOG} is a directory, not a file"
    text, why = read_text(REPO / CHANGELOG)
    if why:
        return False, f"{CHANGELOG} {why}"
    if text is None:
        return False, (f"{CHANGELOG} is not a text file, so no bold title can "
                       f"be read in it")
    if changelog_title_present(text, title):
        return True, f"the bold title {title!r} is in {CHANGELOG}"
    return False, (f"no bullet in {CHANGELOG} carries the bold title "
                   f"{title!r} - a bullet reworded above it, or removed, makes "
                   f"this citation lie")


def _read_source_text(path: Path) -> str | None:
    """The file's text, or None when it cannot be read (the caller says why)."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _source_text(path: Path, texts: dict | None = None) -> str | None:
    """`path`'s text, cached per run when `texts` is given (None if unreadable)."""
    key = str(path)
    if texts is not None and key in texts:
        return texts[key]
    text = _read_source_text(path)
    if texts is not None:
        texts[key] = text
    return text


def source_problem(source: str, repo: Path | None = None,
                   texts: dict | None = None) -> str | None:
    """Why this `source` cell does not trace to what it names, or None.

    Four forms are accepted, and the durable three are VERIFIED here rather
    than trusted (architect ruling A, 2026-11-25; the `changelog:` form joined
    them the same day):

      * `path:line` - the file exists and the line is inside it. This is the old
        form: correct when written, and wrong the moment an edit lands above it.
        It stays accepted because not every row is migrated; a new row should
        prefer one of the forms below.
      * `path::symbol` - the file exists AND declares that symbol.
      * `doc.md#heading` - the file exists AND carries that exact heading.
      * `changelog:"<bold title>"` - `CHANGELOG.md` carries a bullet whose own
        bold title is exactly that text. A rolled changelog bullet has no
        heading and no declaration, so this is the only durable form that can
        name one; it is checked FIRST, before the `::` and `#` forms, because a
        title may itself contain a `#` (`... #814 landed on the server`).

    `repo` is the tree the path is judged against (the checker's `REPO`, or a
    throwaway repository in the tests). `texts` is an optional cache so a run
    that reads one big document 65 times reads it once.
    """
    base = Path(repo) if repo is not None else REPO
    source = (source or "").strip()
    if not source:
        return "the source names nothing"
    if source.startswith("changelog:"):
        title, why = quoted_title(source.split(":", 1)[1])
        if why:
            return why
        return _citation_problem(base, CHANGELOG, "changelog", title, texts)
    if "::" in source:
        where, _, name = source.partition("::")
        where, name = where.strip(), name.strip()
        if not where or not name:
            return f"{source!r} needs <path>::<symbol>"
        return _citation_problem(base, where, "symbol", name, texts)
    if "#" in source:
        where, _, heading = source.partition("#")
        where, heading = where.strip(), heading.strip()
        if not where or not heading:
            return f"{source!r} needs <path>#<heading>"
        return _citation_problem(base, where, "heading", heading, texts)
    path, _, line = source.rpartition(":")
    where = path.strip()
    line = line.strip()
    target = base / where
    if not where or not target.is_file():
        return f"{where or source!r} is not a file"
    if not line.isdigit():
        return f"{source!r} does not end in a line number"
    text = _source_text(target, texts)
    if text is None:
        return f"{where} could not be read"
    total = len(text.splitlines())
    if int(line) > total or int(line) < 1:
        return f"{source!r} is past the end of {where} ({total} lines)"
    return None


def _citation_problem(base: Path, where: str, form: str, target: str,
                      texts: dict | None) -> str | None:
    path = base / where
    if not path.is_file():
        return f"{where} is not a file"
    text = _source_text(path, texts)
    if text is None:
        return f"{where} could not be read"
    if form == "symbol":
        if symbol_present(text, target):
            return None
        return f"{target!r} is not declared in {where}"
    if form == "changelog":
        if changelog_title_present(text, target):
            return None
        return (f"no bullet in {where} carries the bold title {target!r} - the "
                f"title was reworded or the bullet was removed")
    if heading_present(text, target):
        return None
    return f"no heading {target!r} in {where}"


def skip_blocks(output: str) -> list[str]:
    """Every skip a suite printed, one string each, marker plus its reason.

    `test_settings_tool` puts the reason on the next line and indents it, so
    indented lines after a marker belong to that marker; the lowercase shapes
    carry the reason on the same line. Matched at column 0 (see SKIP_MARKER).
    """
    lines = output.splitlines()
    blocks: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if SKIP_MARKER.match(line) is None:
            index += 1
            continue
        block = [line]
        index += 1
        while (index < len(lines) and lines[index].strip()
               and lines[index][:1].isspace()):
            block.append(lines[index])
            index += 1
        blocks.append("\n".join(block))
    return blocks


def reported_skips(output: str) -> int | None:
    """The skip count in the suite's own last summary line, or None.

    A suite with no summary (or an unreadable one) answers None, and the skip
    lines it printed are then the only evidence there is. Requiring the line to
    START like a summary keeps a sentence about skipped rows from being read as
    a total of skipped checks.
    """
    found = None
    for line in output.splitlines():
        if SUMMARY_LINE.match(line) is None:
            continue
        match = SKIP_SUMMARY.search(line)
        if match is not None:
            found = int(match.group(1))
    return found


def skip_that_withholds_proof(suite: str, output: str) -> str | None:
    """Why this suite's output leaves its row unproven, or None if it does not.

    `suite` is the repo-relative path, which is what `ENVIRONMENT_SKIPS` is
    keyed by; a suite outside the repository has no entry and is judged
    strictly (the bite tests in `backend/test_claims.py` point this check at a
    throwaway one). Returns the skip line to print, or a sentence about skips
    the suite counted for itself but never itemised with a reason this check
    can read.
    """
    allowed = ENVIRONMENT_SKIPS.get(suite, ())
    blocks = skip_blocks(output)
    for block in blocks:
        flat = " ".join(block.lower().split())
        if not any(reason in flat for reason in allowed):
            return block.splitlines()[0].strip()
    reported = reported_skips(output)
    if reported is not None and reported > len(blocks):
        return (f"{reported} skipped check(s) according to its own summary, and "
                f"only {len(blocks)} printed a reason this check can read")
    return None


def accepted_environment_skips(suite: str, output: str) -> list[str]:
    """Every skip this machine's allow-list accepted, flattened to one line each.

    `skip_that_withholds_proof` answers "may this row be proven at all"; this
    answers "which skips did this machine have to accept", so the one place that
    decides can also be the one place that says it out loud. Returns [] when any
    skip withholds proof - that reason is `skip_that_withholds_proof`'s own, and
    it is printed as the row's failure instead.
    """
    if skip_that_withholds_proof(suite, output) is not None:
        return []
    return [" ".join(block.split()) for block in skip_blocks(output)]


#: `backend/run_suites.py`'s own count parser, loaded on first use and cached.
#: THE SAME PARSER, IMPORTED - never a second one written here (see
#: `suite_counts`). None until the first `test:` row needs it, so a register
#: with no `test:` row never pays for importing the runner (and the tools that
#: load this file by path just to call `read_register`, like
#: `tools/gen_about_claims.py`, keep doing exactly what they did).
_RUNNER_COUNTS = None


def suite_counts(output: str) -> dict[str, int]:
    """{'passed': n, 'skipped': n, 'failed': n} for one suite's output.

    THE RUNNER'S OWN PARSER, IMPORTED RATHER THAN RE-WRITTEN (2026-11-18). The
    zero-check rule this file now holds is `backend/run_suites.py`'s own
    (`suite_result`: `passed == 0` is a failure), and the count parser is
    `run_suites.counts` - it reads the suite's own "N passed, M skipped, K
    failed" summary, falls back to unittest's summary, and only then counts the
    suite's own `ok`/`skip`/`FAIL` lines. A copy of that here would be a second
    definition of "how many checks passed", and the day the two disagreed a
    claim would be red (or green) because of a regex rather than because of the
    code. So the module is imported and its function kept, with the runner's
    rule beside it.

    The import happens on FIRST USE, not at the top of this file: importing
    `run_suites` imports `backend/_where.py`, which stages a direct suite run,
    so it is the wrong thing for a comparison tool that only reads the register,
    and for a `--repo` pointed at a scratch copy it must still be the real
    checkout's runner (`CHECKOUT`, not the mutable `REPO`).
    """
    global _RUNNER_COUNTS
    if _RUNNER_COUNTS is None:
        backend = str(CHECKOUT / "backend")
        if backend not in sys.path:
            sys.path.insert(0, backend)
        import run_suites
        _RUNNER_COUNTS = run_suites.counts
    return _RUNNER_COUNTS(output)


def passed_nothing(suite: str, output: str,
                   counts: dict[str, int] | None = None) -> str | None:
    """Why a suite that exited 0 having PASSED NOTHING does not prove its row.

    The skip rule reads what a suite PRINTS; this reads what its own counts say
    it DID, and it exists because those are not the same set. A suite that
    exits 0 having executed zero checks - the loop over an empty list, the guard
    that can never be true, the `main()` that returns before the first check -
    prints no skip either, so `skip_that_withholds_proof` has nothing to read
    and the row used to be counted as proven. That is the one place a skip (or a
    suite that has quietly lost every check it owns) could still hide, and this
    is `backend/run_suites.py`'s own answer to it: `passed == 0` is a failure,
    whatever was skipped and whether or not the reason is legitimate.

    ONE EXEMPTION, the external ruling's own: a suite whose whole body is
    skipped for a documented limit of THIS MACHINE. That is the
    `ENVIRONMENT_SKIPS` case, and both halves must be there - the suite's own
    path keyed in `ENVIRONMENT_SKIPS`, AND a skip the suite really printed that
    `skip_that_withholds_proof` accepts. An entry records why a skip happened;
    it cannot document a skip that never happened, so it must not turn silence
    back into proof.

    `counts` is the parser's answer when the caller already has it; None asks
    for it here. Returns the failure sentence (naming the suite, its counts, and
    the two legitimate fixes) or None.
    """
    counts = suite_counts(output) if counts is None else counts
    if counts["passed"] > 0:
        return None
    if ENVIRONMENT_SKIPS.get(suite, ()) and accepted_environment_skips(suite, output):
        return None
    return (
        f"{suite} exited 0 but PASSED NOTHING "
        f"({counts['passed']} passed, {counts['skipped']} skipped, "
        f"{counts['failed']} failed) - no check of it ran, so it proves no "
        f"claim, and a skip is not a pass. Either make the suite run a check, "
        f"or, if this machine genuinely cannot run it, record the environment "
        f"skip - its reason and the date it was measured - under "
        f"ENVIRONMENT_SKIPS for {suite}. `backend/run_suites.py` fails the same "
        f"shape (`passed == 0`) everywhere else it runs a suite.")


def exception_lines(text: str, limit: int = 2) -> list[str]:
    """The line(s) a Python traceback ENDS on, from a suite's stderr.

    `PermissionError: [WinError 5] Access is denied: '...'`,
    `jarvis_backup.RestoreError: could not replace a file (PermissionError)`.
    Python writes these to STDERR, and this check used to read `stdout` only, so
    a failed suite was reported as `exited 1: Traceback (most recent call last):`
    - the header, never the reason (2026-10-25). Matched at column 0, where
    Python writes them; `limit` keeps the detail one readable line.
    """
    found: list[str] = []
    for line in (text or "").splitlines():
        if TRACEBACK_EXCEPTION.match(line) and line.strip() not in found:
            found.append(line.strip())
    return found[-limit:]


def _suite_env(use_env_backend: bool = False,
               repo: Path | None = None) -> dict[str, str]:
    """The environment every `test:` row's suite is started with.

    THE DEFAULT IS HERMETIC, the contract `backend/run_suites.py:881-884` holds
    and this check did not. `JARVIS_BACKEND` is set for the owner's Windows
    account on this PC, pointing at the LIVE backend folder, and
    `backend/_where.py` puts that folder first on `sys.path` - so a `test:` row
    used to run its suite against live code without anyone typing anything. On
    2026-10-25 that reported claim MED-01 as no longer holding while the suite
    is 95/95 green against this checkout. So the ambient value is popped from
    the copy this returns and NEVER reaches a suite; `--use-env-backend` puts it
    back on purpose.

    AND AMBIENT REPOSITORY OVERRIDES ARE IGNORED TOO (architect ruling B,
    2026-11-25). `JARVIS_REVIEW_REPO` and `JARVIS_DEFECT_REGISTER` are set at
    USER level on this PC - the first names the MAIN checkout, the second a file
    inside it - and CI sets neither. A `test:` row's suite that reads them
    therefore judges a different tree at the desk than on a runner: measured
    before this fix, a probe suite started by this checker printed
    `SEEN=C:\\Users\\alex\\Documents\\Jarvis github\\Epic-Jarvis-main` from
    inside a worktree whose own tree it was supposed to test. They are removed
    unless `--repo` names the repository to judge, in which case they are set to
    THAT repository (and its `docs/defect-register.tsv`) so a suite reading them
    reads what the checker is judging. One line names what was ignored.

    THE MODEL LOADERS ARE OFFLINE IN EVERY RUN, the same six switches and values
    `backend/run_suites.py` forces (`OFFLINE_ENVS`, 2026-10-18). Without them a
    suite that imports the memory store could fetch a model from Hugging Face
    mid-run: on 2026-11-13 that spent two and a half minutes inside one turn of
    the Live settings parity suite and created an empty `memory.db`, which
    reddened claim C101 at the desk for something a suite run must never do.
    Forced, not defaulted - a download is not a choice a hermetic run gets.

    AND BYTECODE WRITING IS OFF (`NO_BYTECODE_ENVS`), the runner's own
    `PYTHONDONTWRITEBYTECODE=1` (run_suites.py:1452-1453). Without it a suite
    that imports a base-only module leaves `jarvis-backend/__pycache__`, and the
    very next check in the same sweep - `backend/test_base_matches_repo.py` -
    refuses a base carrying generated files. That was the desk's second register
    run red on D06 (2026-11-13): running the checks twice in a row must not make
    the second one fail.

    A line says which value was ignored, because silently ignoring a setting is
    its own surprise (the same sentence `run_suites.py` prints, adapted to this
    checker). Nothing here mutates `os.environ`: the caller passes the result to
    `subprocess.run(env=...)` for every suite, so a parent process cannot put the
    value back behind this function's own back.
    """
    env = dict(os.environ)
    env.update(OFFLINE_ENVS)
    env.update(NO_BYTECODE_ENVS)
    ignored: list[str] = []
    if repo is not None:
        # The operator explicitly named the repository with --repo: every suite
        # that reads a repository override is told the SAME one.
        env["JARVIS_REVIEW_REPO"] = str(repo)
        env["JARVIS_DEFECT_REGISTER"] = str(Path(repo) / "docs" / "defect-register.tsv")
    else:
        for name in AMBIENT_REPO_ENVS:
            value = env.pop(name, None)
            if value:
                ignored.append(f'{name}="{value}"')
    if ignored:
        print(f"[check_claims] Note: ignoring ambient {', '.join(ignored)} "
              f"(a suite judges THIS checkout; pass --repo to name another one)")
    if use_env_backend:
        return env
    ambient = env.pop("JARVIS_BACKEND", None)
    if ambient:
        print(f"[check_claims] Note: ignoring ambient JARVIS_BACKEND=\"{ambient}\" "
              f"(running every test: row against this checkout; pass "
              f"{USE_ENV_BACKEND_FLAG} to test the live folder)")
    return env


#: One answer per suite file per run (2026-12-12). 87 suites back 109 `test:`
#: rows - backend/test_github_tools.py alone backs seven - and the checker used
#: to start a suite again for every row naming it: about two of the register's
#: nine minutes in CI. A suite run twice in one run, with the same environment,
#: gives the same answer, so the second row reuses the first run's verdict, its
#: counts and its accepted skip. Nothing a row proves changes; it is only not
#: proved twice. Keyed by the suite's file and the environment's identity, and
#: cleared by `main` like the two lists above.
_SUITE_VERDICTS: dict = {}


def check_test(suite: str, env: dict[str, str] | None = None):
    """Run one suite (once per run: see _SUITE_VERDICTS) and judge it."""
    candidates = [REPO / suite, REPO / "backend" / suite]
    if not suite.endswith(".py"):
        candidates = [REPO / "backend" / (suite + ".py")] + candidates
    chosen = next((p for p in candidates if p.is_file()), None)
    key = (str(chosen), id(env))
    if chosen is not None and key in _SUITE_VERDICTS:
        verdict, counts, accepted = _SUITE_VERDICTS[key]
        TEST_ROW_COUNTS.append(counts)
        if accepted is not None:
            ACCEPTED_ENVIRONMENT_SKIPS.append(accepted)
        return verdict
    before_counts = len(TEST_ROW_COUNTS)
    before_accepted = len(ACCEPTED_ENVIRONMENT_SKIPS)
    verdict = _run_and_judge_suite(suite, env)
    if chosen is not None:
        counts = (TEST_ROW_COUNTS[-1] if len(TEST_ROW_COUNTS) > before_counts
                  else None)
        accepted = (ACCEPTED_ENVIRONMENT_SKIPS[-1]
                    if len(ACCEPTED_ENVIRONMENT_SKIPS) > before_accepted else None)
        # A suite that never produced counts (missing, timed out, could not
        # start) is not cached: its row says why, and so will the next one.
        if counts is not None:
            _SUITE_VERDICTS[key] = (verdict, counts, accepted)
    return verdict


def _run_and_judge_suite(suite: str, env: dict[str, str] | None = None):
    """Run one suite. Exiting 0 is necessary, never sufficient: a suite that
    printed a skip about the code (not about this machine) did not run that
    check, so it did not prove the row; and a suite that PASSED NOTHING at all
    ran no check, so it proves nothing either. See A SKIP IS NOT PROOF and A
    SUITE THAT PASSED NOTHING IS NOT PROOF in the module docstring.

    `env` is the environment to start the suite with - `main` builds it ONCE
    through `_suite_env`, so the note about the ignored ambient value is printed
    once rather than once per row. Nothing is inherited implicitly: `env=` is
    always passed, so the ambient `JARVIS_BACKEND` cannot reach a suite even
    from a parent process.
    """
    candidates = [REPO / suite, REPO / "backend" / suite]
    if not suite.endswith(".py"):
        candidates = [REPO / "backend" / (suite + ".py")] + candidates
    chosen = next((p for p in candidates if p.is_file()), None)
    if chosen is None:
        return False, f"no suite file called {suite!r}"
    if env is None:
        env = _suite_env()
    try:
        done = subprocess.run(
            [sys.executable, str(chosen)], cwd=str(REPO),
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=TEST_TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        return False, f"{suite} did not finish within {TEST_TIMEOUT}s"
    except OSError as err:
        return False, f"{suite} could not be run ({err})"
    # The suite's own counts, from the runner's own parser, kept for `main`'s
    # summary line: a run that watched no check must not read like a run that
    # watched all of them (2026-11-18).
    suite_relative = relative(chosen)
    combined = (done.stdout or "") + "\n" + (done.stderr or "")
    counts = suite_counts(combined)
    TEST_ROW_COUNTS.append(counts)
    if done.returncode == 0:
        why = skip_that_withholds_proof(suite_relative, combined)
        if why is not None:
            return False, f"{suite} exited 0 but SKIPPED: {why}"
        # `passed == 0` is the runner's own failure everywhere else (2026-10-27),
        # and this is the caller it never reached: a suite that ran nothing is
        # not proven by its exit code. One exemption - the machine-limit skip its
        # own path is keyed for AND that it really printed (2026-11-18).
        zero = passed_nothing(suite_relative, combined, counts)
        if zero is not None:
            return False, zero
        # An allowed skip is still a skip: collect it so `main` can name it and
        # count the rows that rest on it, whether or not `-v` was typed. The row
        # stays proven because the reason is a limit of this machine - but the
        # check it skipped did NOT run, and nothing here may read as a pass.
        accepted = accepted_environment_skips(suite_relative, combined)
        if accepted:
            line = " | ".join(accepted)
            ACCEPTED_ENVIRONMENT_SKIPS.append((suite_relative, line))
            return True, f"{suite} exits 0, with a skip this machine cannot run: {line}"
        return True, f"{suite} exits 0"
    tail = [line for line in (done.stdout or "").strip().splitlines()[-3:]
            if line.strip()]
    # And the reason itself, which is on stderr - `stdout` alone reports a
    # failure as `Traceback (most recent call last):` and nothing else.
    for line in exception_lines(done.stderr):
        if line not in [t.strip() for t in tail]:
            tail.append(line)
    return False, (f"{suite} exited {done.returncode}"
                   + (f": {' | '.join(tail)}" if tail else ""))


def parse_check(check: str):
    """(kind, args, why-not). A kind this check does not know is a violation."""
    kind, _, rest = check.partition(":")
    kind = kind.strip()
    if kind not in KINDS:
        return None, None, (f"{check!r} is not one of the {len(KINDS)} kinds "
                            f"({', '.join(KINDS)})")
    if kind == "file":
        if not rest.strip():
            return None, None, "file: names no path"
        return kind, (rest.strip(),), ""
    if kind == "no-file":
        if not rest.strip():
            return None, None, "no-file: names no path"
        return kind, (rest.strip(),), ""
    if kind in ("grep", "absent"):
        where, sep, pattern = rest.partition(":")
        if not sep or not where.strip() or not pattern:
            return None, None, f"{kind}: needs <path>:<pattern>"
        return kind, (where.strip(), pattern), ""
    if kind == "test":
        if not rest.strip():
            return None, None, "test: names no suite"
        return kind, (rest.strip(),), ""
    if kind == "symbol":
        # symbol:<path>::<name>  OR  symbol:<path>#<heading>
        if "::" in rest:
            where, _, name = rest.partition("::")
            if not where.strip() or not name.strip():
                return None, None, "symbol: needs <path>::<symbol> or <path>#<heading>"
            return kind, (where.strip(), "symbol", name.strip()), ""
        if "#" in rest:
            where, _, heading = rest.partition("#")
            if not where.strip() or not heading.strip():
                return None, None, "symbol: needs <path>::<symbol> or <path>#<heading>"
            return kind, (where.strip(), "heading", heading.strip()), ""
        return None, None, "symbol: needs <path>::<symbol> or <path>#<heading>"
    if kind == "changelog":
        title, why = quoted_title(rest)
        if why:
            return None, None, why
        return kind, (title,), ""
    # number:<doc>:<path>:<value>
    doc, sep, rem = rest.partition(":")
    path, sep2, value = rem.partition(":")
    if not (sep and sep2 and doc.strip() and path.strip() and value):
        return None, None, "number: needs <doc>:<path>:<value>"
    return kind, (doc.strip(), path.strip(), value), ""


def run_row(row: dict, env: dict[str, str] | None = None):
    """(passed, detail) - or (None, reason) for an unverifiable row."""
    kind, args, why = parse_check(row["check"])
    if why:
        return None, why
    if kind == "file":
        return check_file(*args)
    if kind == "no-file":
        return check_no_file(*args)
    if kind == "grep":
        return check_grep(args[0], args[1], True)
    if kind == "absent":
        return check_grep(args[0], args[1], False)
    if kind == "test":
        return check_test(*args, env=env)
    if kind == "symbol":
        return check_symbol(*args)
    if kind == "changelog":
        return check_changelog(*args)
    return check_number(*args)


def read_register(register: Path = REGISTER):
    """(rows, problems). Every problem is reported, never skipped silently.

    `register` is a parameter rather than the module constant so the test in
    `backend/test_claims.py` can point this check at a temporary file carrying
    one broken row of each kind, and prove both directions really do fail.
    """
    rows: list[dict] = []
    problems: list[str] = []
    if not register.is_file():
        return rows, [f"{relative(register)} does not exist"]
    seen: dict[str, int] = {}
    seen_bodies: dict[tuple, int] = {}
    #: One cache for this read: a 42,000-line document cited by 65 rows is
    #: opened once, not 65 times.
    source_texts: dict[str, str | None] = {}
    for number, raw in enumerate(
            register.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        parts = raw.split("\t")
        if len(parts) != len(COLUMNS):
            problems.append(
                f"{relative(register)}:{number}  has {len(parts)} column(s), "
                f"not {len(COLUMNS)} ({', '.join(COLUMNS)})")
            continue
        row = dict(zip(COLUMNS, parts))
        row["line"] = number
        for column in COLUMNS:
            if not row[column].strip():
                problems.append(f"{relative(register)}:{number}  the "
                                f"{column} column is empty")
        if row["state"] not in STATES:
            problems.append(f"{relative(register)}:{number}  {row['id']}: state "
                            f"{row['state']!r} is not one of {', '.join(STATES)}")
        if row["id"] in seen:
            problems.append(f"{relative(register)}:{number}  the id "
                            f"{row['id']!r} was already used on line "
                            f"{seen[row['id']]}")
        seen[row["id"]] = number
        # A row repeated under a DIFFERENT id is one claim counted twice, so
        # the register reads as two claims and the summary counts two - and the
        # id check just above cannot see it, because the ids differ. That is how
        # it shipped: on 2026-10-14 `a348f6e8` inserted a byte-identical copy of
        # E04 as E05 - 743 characters each, differing only in the id - and this
        # tool exited 0 while reporting one claim as two. The count it prints is
        # the number a reader trusts, so this is the more dangerous miss.
        # EVERY column must match, the id aside: a row differing only in its
        # source is still one claim counted twice.
        body = tuple(parts[1:])
        if body in seen_bodies:
            problems.append(
                f"{relative(register)}:{number}  {row['id']} repeats the claim "
                f"on line {seen_bodies[body]} - every column but the id is "
                f"identical, so the register counts one claim twice")
        else:
            seen_bodies[body] = number
        if row["state"] == "unverifiable":
            first = row["check"].split(":", 1)[0].strip()
            if first in KINDS:
                problems.append(
                    f"{relative(register)}:{number}  {row['id']}: a row is "
                    f"unverifiable only when NO definite check exists, and this "
                    f"one's reason starts with `{first}:`, which is a check")
        # THE CITATION IS VERIFIED, NOT TRUSTED (architect ruling A,
        # 2026-11-25). A `source` is how a reader traces a claim back to the
        # sentence it came from; a file:line whose line has moved points at
        # somebody else's sentence, and nothing used to say so (56 of the
        # worst-rotted rows were measured more than 10 lines off). The durable
        # forms are checked for the file AND the symbol/heading/changelog title;
        # the old line form is checked for the file and that the line is inside
        # it. This runs for every row, in one pass, with `texts` so a big
        # document read by 65 rows is read once.
        citation = source_problem(row["source"], texts=source_texts)
        if citation:
            problems.append(
                f"{relative(register)}:{number}  {row['id']}: source "
                f"{row['source']!r} cannot be traced - {citation}")
        rows.append(row)
    return rows, problems


def _parser() -> argparse.ArgumentParser:
    """The command line, in one place.

    A function rather than a few lines inside `main` so a test can ask the
    checker's OWN parser about `--use-env-backend` without running a single
    suite: the flag existing and the flag working are two different claims, and
    `backend/test_claims.py` proves both.
    """
    parser = argparse.ArgumentParser(
        prog="check_claims.py",
        description="Check every claim in docs/CLAIMS.tsv against the code, in "
                    "both directions.")
    parser.add_argument("--list", action="store_true", dest="listing",
                        help="print every row that was checked, so 'nothing is "
                             "wrong' can be told apart from 'nothing was looked "
                             "at'")
    parser.add_argument("-v", action="store_true", dest="verbose",
                        help="print one line per row (implied by --list)")
    parser.add_argument(USE_ENV_BACKEND_FLAG, action="store_true",
                        dest="use_env_backend",
                        help="run each test: row's suite against the backend "
                             "folder JARVIS_BACKEND names - the LIVE folder - "
                             "instead of this checkout. Without it that ambient "
                             "value is ignored, the way backend/run_suites.py "
                             "ignores it")
    # An optional path, defaulting to this repository's register. It exists so
    # backend/test_claims.py can point the check at a temporary file carrying
    # one broken row of each kind and prove both directions really do fail. A
    # path that is not there is a finding, never a quiet fallback to the real
    # register - that would be a green run that checked something else.
    parser.add_argument("register", nargs="?", default=None,
                        help="the register to check (default: docs/CLAIMS.tsv)")
    # A copy of the repository to judge paths against, defaulting to this
    # checkout. Added 2026-10-28 for one thing only: a temp repository where
    # `docs/DECISIONS.md` and a `decisions.d/` fragment disagree, so the rule
    # that the decision record is read in BOTH places is proved end to end
    # instead of asserted. Pointing this at the wrong folder cannot pass, only
    # fail differently - every row is then answered about that folder. Since the
    # 2026-11-25 ruling B it is also the ONE way an ambient repository override
    # reaches a `test:` row's suite: naming a repository here sets
    # `JARVIS_REVIEW_REPO` and `JARVIS_DEFECT_REGISTER` to that copy.
    parser.add_argument("--repo", default=None,
                        help="the repository to judge paths against (default: "
                             "this checkout); every suite a test: row starts is "
                             "told this repository too, instead of the machine's "
                             "ambient JARVIS_REVIEW_REPO")
    return parser


def main() -> int:
    global REPO
    args = _parser().parse_args()
    listing = args.listing
    verbose = listing or args.verbose
    if args.repo:
        REPO = Path(args.repo).resolve()
    register = (Path(args.register) if args.register
                else REPO / "docs" / "CLAIMS.tsv")
    if not register.is_absolute():
        register = (Path.cwd() / register).resolve()

    # ONE environment for every `test:` row, built before any suite runs and
    # used only through `subprocess.run(env=...)`. The ambient `JARVIS_BACKEND`
    # is gone unless `--use-env-backend` asked for it, and the ambient repository
    # overrides (`JARVIS_REVIEW_REPO`, `JARVIS_DEFECT_REGISTER`) are gone unless
    # `--repo` named a repository - one line says what was ignored. Built here,
    # once, so the note is printed once rather than once per row. The contract
    # `backend/run_suites.py:881-884` has held since 2026-10-21, which this check
    # did not (2026-10-25); the repository overrides joined it under architect
    # ruling B (2026-11-25).
    suite_env = _suite_env(args.use_env_backend,
                           REPO if args.repo else None)
    # A second `main()` in one process (a test) starts with no skips or suite
    # counts carried over from the first.
    ACCEPTED_ENVIRONMENT_SKIPS.clear()
    TEST_ROW_COUNTS.clear()
    _SUITE_VERDICTS.clear()

    rows, problems = read_register(register)
    if not rows and not problems:
        print(f"::error::{relative(register)} holds no rows at all - this check "
              f"would pass having checked nothing")
        return 1

    # Said once, and only when it is true: a run that could not ask git judged
    # the folder in front of it instead of the tracked tree, and a reader has to
    # know which question was answered. Never a silent substitution.
    if tracked_paths() is None:
        print("note: no git repository answered here, so every path was judged "
              "against THIS folder rather than the tracked tree (`git ls-files`) "
              "- the answer is about the copy in front of you, not a clone.")

    counts = {"built": 0, "open": 0, "unverifiable": 0}
    regressed: list[tuple[dict, str]] = []
    closed: list[tuple[dict, str]] = []
    unclear: list[tuple[dict, str]] = []
    rows_on_environment_skips: list[tuple[dict, str, str]] = []

    for row in rows:
        counts[row["state"]] = counts.get(row["state"], 0) + 1
        if row["state"] == "unverifiable":
            if listing:
                print(f"  {row['id']:<7} unverifiable  {row['claim']}")
                print(f"          cannot be checked: {row['check']}")
            continue
        # Which skips this row's suite had to accept, if any: `check_test` collects
        # them, and the difference is this row's own (2026-11-13).
        accepted_before = len(ACCEPTED_ENVIRONMENT_SKIPS)
        passed, detail = run_row(row, env=suite_env)
        if len(ACCEPTED_ENVIRONMENT_SKIPS) > accepted_before:
            suite, line = ACCEPTED_ENVIRONMENT_SKIPS[-1]
            rows_on_environment_skips.append((row, suite, line))
        if passed is None:
            unclear.append((row, detail))
            if listing:
                print(f"  {row['id']:<7} {row['state']:<12} UNCLEAR   {detail}")
            continue
        if verbose:
            print(f"  {row['id']:<7} {row['state']:<12} "
                  f"{'holds' if passed else 'does not hold':<12} {detail}")
        if row["state"] == "built" and not passed:
            regressed.append((row, detail))
        elif row["state"] == "open" and passed:
            closed.append((row, detail))

    # A row this check cannot evaluate is a violation in its own right: its
    # claim was NOT checked, and silence about that is how a register ends up
    # green having looked at nothing.
    for row, detail in unclear:
        problems.append(f"{row['id']} (line {row['line']}): {detail}")

    if regressed:
        print("::error::a claim written down as BUILT no longer holds - either "
              "the thing regressed, or the row was wrong when it was written. "
              "Re-check it by hand and fix the claim, the code or the row:")
        for row, detail in regressed:
            print(f"  {row['id']}  {row['claim']}")
            print(f"      check: {row['check']}")
            print(f"      says:  {detail}")
            print(f"      source: {row['source']}")
    if closed:
        print("::error::a claim written down as OPEN now PASSES - the gap closed "
              "and this register is stale. Update the row (usually to `built`, "
              "or to a check of what is left), because a row that says \"not "
              "built\" outlives the build and the next reader trusts it:")
        for row, detail in closed:
            print(f"  {row['id']}  {row['claim']}")
            print(f"      check: {row['check']}")
            print(f"      now:   {detail}")
            print(f"      source: {row['source']}")
    if problems:
        print("::error::this register could not be read whole - a row nobody can "
              "evaluate is a row nobody checked:")
        for problem in problems:
            print(f"  {problem}")

    # A skip this machine cannot avoid still buys the row its proof - but it did
    # not run, and the project's rule is that a skip is never a pass. So it is
    # named here, with its reason, and the rows that rest on it are counted, on
    # EVERY run and not only with `-v` (2026-11-13).
    if rows_on_environment_skips:
        by_suite: dict[str, tuple[str, list[str]]] = {}
        for row, suite, line in rows_on_environment_skips:
            by_suite.setdefault(suite, (line, []))[1].append(row["id"])
        print(f"{len(rows_on_environment_skips)} claim row(s) name a suite that "
              f"SKIPPED a check this machine cannot run - that check was NOT "
              f"looked at, and it is NOT counted as a pass:")
        for suite, (line, ids) in by_suite.items():
            print(f"  {suite}  (rows {', '.join(ids)})")
            print(f"      skip:  {line}")

    # HOW MUCH THE `test:` ROWS ACTUALLY WATCHED (2026-11-18). The zero-check
    # rule is decided one suite at a time; this line is the same fact at the
    # scale of the run, so a register whose suites mostly proved nothing cannot
    # read as a green run that proved everything. Printed whether the run is
    # green or red - a red run's counts say what the red was measured on - and
    # worded as what the suites REPORTED, never as what this check itself saw
    # run inside them.
    if TEST_ROW_COUNTS:
        passed = sum(n["passed"] for n in TEST_ROW_COUNTS)
        skipped = sum(n["skipped"] for n in TEST_ROW_COUNTS)
        failed = sum(n["failed"] for n in TEST_ROW_COUNTS)
        print(f"{len(TEST_ROW_COUNTS)} suite run(s) behind the `test:` rows "
              f"reported {passed + skipped + failed} check(s): {passed} passed, "
              f"{skipped} skipped, {failed} failed.")

    if regressed or closed or problems:
        return 1

    print(f"{len(rows)} claim(s) checked against the code: "
          f"{counts['built']} built, {counts['open']} still open, "
          f"{counts['unverifiable']} unverifiable (the reason is in each row).")
    print("Every `built` claim still holds, and every `open` one is still a real "
          "gap. The second half is the point: when a gap closes this check says "
          "so, so the row cannot outlive the build the way "
          "CLAUDE.md's \"not yet built\" queue outlived tap-to-talk.")
    if counts["unverifiable"]:
        print(f"{counts['unverifiable']} row(s) name no definite check and are "
              f"NOT verified by this run - they are listed in the register with "
              f"their reason, and `--list` prints every one.")
    if listing:
        print(f"\nall {len(rows)} row(s) were looked at:")
        for row in rows:
            print(f"  {row['id']:<7} {row['state']:<12} {row['check']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
