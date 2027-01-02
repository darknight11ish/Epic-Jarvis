#!/usr/bin/env python3
"""reconcile_live_backend.py - deploy the repository's backend onto a live Atlas folder, safely.

WHY THIS EXISTS
    The 2026-10-20 deploy was done by two hand-written throwaway scripts
    (`.dsh-scratch/reconcile-hud-2026-10-20.py`, `reconcile-setup-2026-10-20.py`). This
    is that work made reusable, and it answers Gemini's review: sync what the repository
    ships, add only the HUD deltas that are genuinely missing, rehearse before swapping,
    back up everything it overwrites, clear stale bytecode, add the ready plug-ins, then
    prove the routes with the live server.

    It is DRY-RUN BY DEFAULT. `--apply` is the only thing that writes.

WHAT IT DOES, IN ORDER (see --help and the summary it prints)

    0. REF GUARD. Refuses (exit 2) when the working tree's HEAD is not the commit
       `--ref` names, and prints both SHAs and the fix. An empty `--ref` is refused
       too: it is the one value that would read the file list from this tree and the
       module bytes from the git index. Every module's bytes AND the
       `$SHIPPED`/`$PATCHES` lists come from `--ref`, but the ready plug-ins
       and `scripts/add-plugin.ps1` still come from the checkout, so running from
       another commit would deploy half of one tree and half of another. A checkout
       behind `origin/main` once planned 251 shipped files while the ref carried 253,
       silently hiding the two modules #790 had added; the dry run stops after that
       plan, and an `--apply` from the same checkout still ended `RESULT: PASS`
       (TOOL-1, 2026-10-24). `--allow-worktree-mismatch` is the explicit override for
       tests and exotic checkouts.

    0b. LANE LAUNCHER PREFLIGHT. Before anything is planned, the run calls
       `tools/check_lane_launcher.py`: the repository's tracked copy of the lane
       launcher against the file this PC's logon tasks really run, the tracked
       logon task table against Task Scheduler, the tracked GPU block against
       `nvidia-smi -L`, and the repository's lane table
       (`backend/jarvis_presets.py`'s `LANES`) against the cards the tracked
       tasks grant. A DISAGREEMENT REFUSES THE RUN (exit 2, nothing written) and
       prints "2-step deploy: update the lane task" with the exact task and the
       exact `-GpuUuid` value it should carry. This is the 2026-11-18 failure:
       a pull request changed the everyday lane's card to "all three cards", CI
       was green, and the machine's logon task passed ONE `-GpuUuid`, so loading
       on 11436 grew one card and the other two by nothing. A one-step deploy
       that leaves the machine unable to serve the model the repository names is
       the thing this refuses. An ABSENT live launcher (a fresh machine, a CI
       runner) is NOT CHECKED - neither a pass nor a failure - and does not
       refuse; `--allow-lane-launcher-mismatch` is the explicit override.

    1. SHIPPED SYNC. Reads the authoritative `$SHIPPED` and `$PATCHES` lists out of
       `scripts/apply-patches.ps1` **at `--ref`**
       (`git show <ref>:scripts/apply-patches.ps1`), never the working tree's copy,
       so a stale checkout cannot plan from its old list. Then flattens
       `rebuilt/<name>` to the live base name, compares each file with
       `<ref>:backend/<path>` BY BYTES, and copies only changed or missing files.
       Every file it overwrites is first copied into
       `<live>/_jarvis-deploy-backup-tool-<stamp>/`. It writes the repository's bytes
       exactly, so LF stays LF and no line-ending rewriting happens.
       `jarvis-backend/*` is NEVER copied over live: that folder is a stale 2026-10-14
       snapshot (`.dsh-scratch/LINEAGE-CORRECTION-2026-10-20.md`), not a runtime tree.

    A failed APPLY is fail-closed and journaled. The backup folder and its
    `_journal.json` are created and PRINTED before the first live write; a write
    failure or a failed ready plug-in restores every overwritten file and removes
    every path this run created, then exits non-zero. A route-probe failure is
    different by design: it happens only after a COMPLETE write, so the new files
    are kept and the report prints the backup/journal plus the exact
    `--rollback <backup folder>` command (a running server is not un-deployed
    underneath the operator). `--rollback` restores a backup folder's journal
    without deploying anything.
    2. HUD DELTAS for the five patched base files (`jarvis_hud.py`, `jarvis_gate.py`,
       `jarvis_extract.py`, `jarvis_models.py`, `jarvis_skills.py`). Those files are
       never replaced, because the live copies are newer than the published base. For
       every `.patch` in `$PATCHES` that touches one of them, the tool first decides
       whether the patch is ALREADY PRESENT - and only from evidence that can tell the
       two files apart. An "added" line that is ALREADY IN THE PATCH'S OWN PRE-IMAGE
       proves NOTHING: a patch that re-writes a signature or an indentation lists that
       line on both its `-` and its `+` side, so a rule of "any added line is present"
       calls a file that has none of the patch's hunks ALREADY_PRESENT. That is exactly
       what happened to `cloud-escalate.patch` (measured 2026-10-27): its added side
       carries `_says = _api.CloudAnswer(` and `def _lane_names() -> list:`, both of
       which its own hunks show in the old text, while all three of its hunks were
       missing from the live file - so `--apply` would have called the deploy a success
       with the patch still absent. Presence is therefore decided only from added lines
       that appear NOWHERE in that patch's pre-image for that file, plus the explicit
       probes of a `DELTA_TABLE` entry. When the tool can prove neither presence nor
       absence - every line the patch adds is a re-written line - the patch is REFUSED
       by name, never skipped and never guessed at.
       The published base is deliberately NOT that reference, and that is a measured
       correction (2026-10-28): `jarvis-backend/` is a snapshot of the owner's LIVE
       folder, which already carries the whole patch stack, so **132 of the 160 patches
       in `$PATCHES` have every one of their added lines in it** (e.g. `_PUMP =
       _ev.Pump(engine=_ENGINE)`, added by `events-pump.patch`, is at
       `jarvis-backend/jarvis_hud.py:6307`). Excluding base lines would refuse 132
       patches on ANY live file and the tool could never deploy again. The pre-image is
       the file the patch was cut against, which is the thing "unchanged" actually
       means.
       When the patch is provably absent it inserts the patch's own added lines at
       the logical anchor the stack uses, or replays the patch's own hunks in order
       (a patch that changes several disjoint regions of one file). Where the live
       file's shape no longer matches a hunk's own pre-image, that ONE hunk is
       carried as an `adapted_hunks` OLD -> NEW pair of literal blocks
       (local-model-guard.patch, 2026-11-18: a one-line HUD rewrite whose context
       holds cloud-honesty's absent block; and cloud-honesty.patch's own crisis
       block, whose pre-image holds the line local-model-guard rewrites). The
       anchors are a
       small data table (`DELTA_TABLE`) - today app-control's route block before
       `if route == "/api/memory/decide":`, setup's install block and plugin-loader's
       block in their stack order, and the four 2026-10-27 patches (cloud-escalate,
       f01-manual-lane-gate, reminder-actions, update-in-chat) as their own hunks. A
       patch that is absent, touches a patched file, and has no rule is REFUSED
       loudly: the tool changes nothing and names the patch, the file and what it
       would need - and says how to apply it by hand instead
       (`scripts/apply-patches.ps1 -BackendPath <live>`). A missing or ambiguous
       anchor is refused the same way - it never guesses. A delta that has no safe
       anchor at all is
       recorded in `BLOCKED_DELTAS` with its evidence, printed as BLOCKED LIVE
       DELTAS, and never staged: blocked is reported, not guessed. That table is
       EMPTY on purpose since 2026-10-23: its one entry (F10 `traces.db` retention,
       Q2) was RETIRED after #673 gave the cap to the SHIPPED modules
       (`jarvis_sqlite.trim_table` / `idle_maintenance`, called from
       `jarvis_initiative.sqlite_maintenance`), which deploy step 1 carries; the
       live HUD never owned `traces.db`, so there is no anchor to attach a
       live-HUD delta to, and a HUD-side prune would delete a database this
       program does not own (RA-5; the history is in the comment on the table).
       Fixes that live in the published base files but in NO `.patch` of their own
       are literal deltas too: the entry carries the exact block bytes in
       `tools/hud-deltas/` and either inserts them at an anchor or REPLACES an old
       block that must appear exactly once. Ruling 5.1's phone listener is the
       newest of these and is a good five-entry example: the helper block, the
       route's compute lines, the payload keys, the call that records the bound
       socket, and the clean-exit removal - all in the base `jarvis_hud.py`, none
       in a `.patch`, and each entry names its own post-image probes so a second
       deploy is a no-op. The literal loop is not HUD-only - it
       iterates whatever file an entry names, so any of the five patched files can
       be carried this way (the 2026-10-14 HUD fixes do it for `jarvis_hud.py`;
       review ruling 8.2's guard change does it for `jarvis_gate.py` in four
       entries, because `gate-touches.patch` is already in the live patch list and
       its new hunks would otherwise be reported ALREADY_PRESENT and never deploy).
       The 2026-11-06 approval-card work (PR 2) is the same class again, and this
       one was a SILENT miss rather than a refusal: its four pieces landed in the
       published base files and in no patch of their own, so without a literal
       entry the owner's live HUD would simply never get them - the deploy would
       print "already present" for every patch and finish looking clean. They are
       four literal entries: the `/api/deny` owner-note hand-off (two regions of
       `jarvis_hud.py`, OLD -> NEW pairs) and the card's hidden-byte/cost fields
       (the module-level detectors inserted in front of the `# Strictness order`
       comment, and the two fields `pending()` attaches, inserted in front of its
       own `out.append(d)` - the position the PR's final revision puts them in,
       BELOW the `raised` block, because three later stacked patches rewrite the
       lines above it). The last core patch, `activity-turn-guard.patch` (PR #1198),
       needs no anchor: it is carried by its own six hunks (`"hunks": True`) with
       one probe each, at its stack position immediately before
       `plugin-loader.patch`; four of those hunks read lines only the owner's own
       `jarvis_hud.py` holds, so a single anchor insert cannot express it.

    2b. RELEASE MARKERS (VERSION, SOURCE-COMMIT and the backend's beside-files). The live backend
        reads files beside itself without importing them - today `requirements.lock`,
        `quiz_grader_cases.json` and `privacy_broker_registry.json` - and none
        of them is in `$SHIPPED`, so step 1 cannot carry them. WHICH FILES THOSE
        ARE is not a list kept in this file: it is the `deploy` rows of the one
        canonical table, `backend/_where.py`'s `BESIDE_SHIPPED`, which the base
        generator imports for its half too. The bytes are copied here from
        `--ref:backend/<name>`, and reported on their own `BESIDE:` lines. The shared release
        marker is `VERSION`, the file the in-app updater writes and the desktop
        HUD compares against: its value is the installed desktop exe's
        `FileVersion` (read-only, overridable with `JARVIS_DESKTOP_EXE`), NEVER
        this repository's root `VERSION` (that one says 0.2.0 and is not the
        release). A missing exe is reported as `VERSION: skipped (no installed
        desktop)` and guessed at nowhere. These copies ARE counted: `PLANNED
        CHANGES` and `wrote N` both include every release-marker write the run
        performs - each beside file whose bytes differ, plus the VERSION when it
        differs from the installed desktop's FileVersion, and 0 when they are all
        unchanged - so the runbook's formula is
        `add + update + insert + beside + version` (plus the stale `.pyc`
        purges and the deploy manifest, step 6a). Their own `VERSION:` /
        `BESIDE:` lines say what changed, and the
        `RELEASE MARKERS (N in the formula: ...)` header states N. A second run
        on an already-current folder plans none of them. A dry run prints
        `VERSION: would write ...` / `BESIDE: would write ...` and writes nothing.

        `SOURCE-COMMIT` is written here too (Gemini's ruling Q8, 2026-11-15): the
        full commit `--ref` names, beside `VERSION`, so the backend can say which
        commit its bytes came from without a network fetch. It is NOT inside
        `VERSION`, because that file is the shared release marker the desktop HUD
        compares character for character and every other reader parses as a bare
        version number. It has its own `SOURCE-COMMIT:` line, is counted in the
        same formula, and is planned "unchanged" when the record already names
        the same commit, ref and version - the bytes carry no timestamp, so a
        second run really does plan nothing.

    2c. CROSS-FILE CHECK - the pieces must fit together on the TARGET folder.
        The five PATCHED_FILES are never carried (the patch stack owns them), so
        every shipped module can be byte-current while a call it makes into one
        of them raises. That is the 2026-11-18 live failure: the deploy at
        `b8de6ef15` printed `RESULT: PASS - backend reconciled`, then
        `GET /api/presets` answered 503 with `AttributeError: module
        'jarvis_models' has no attribute 'ollama_url_on_this_pc'` - the live
        `jarvis_models.py` (a patched base file dating from 2026-10-19) never
        gained the function the newly shipped modules call. So for every name in
        `CROSS_FILE_DEPENDENCIES`, plus every unguarded cross-file name derived
        from the ref's shipped `.py` bytes, this step proves the target folder's
        copy of the patched file BINDS that name. The check is a static
        `hasattr`: the target source is parsed (`module_level_names`), never
        imported, because importing a module from the live folder executes it and
        a dry run must not do that. A call inside `try/except Exception` or under
        a `getattr()` fallback is the shipped module's own fallback and is not
        required. A missing name - or a target file whose namespace cannot be
        proved - REFUSES the run with exit 2 BEFORE any write, naming the module,
        the function and the patch stack entries that own the file, and saying
        the two ways out: apply the stack
        (`scripts/apply-patches.ps1 -BackendPath <live>`), or refresh that one
        live file from the published base with
        `tools/refresh_patched_base.py --backend-path <live> --file <name>
        --apply`. That refresh is the clean path the review ruling of
        2026-11-19 requires: the two hand shims appended to the live
        `jarvis_models.py` on 2026-11-18/19 are TEMPORARY DEBT TO CLEAR, and NO
        THIRD SHIM MAY BE ADDED. The refresh tool proves the target is an older
        published base plus a replayable patch set before it writes, backs the
        file up, and replaces an appended gap-repair block with the base's own
        definitions. The deploy still never carries a
        patched base file - a bigger copy list is NOT the fix, because copying
        the published base over the live copy would lose the patches' hunks, and
        this deploy has no whole-file proof to know which case it is in.
        A second run on a correct folder passes the same check again, so the PASS
        line means the pieces were proved to fit.

    3. REHEARSAL. Every staged Python file is compiled with `py_compile` before any live
       file is touched. If compilation fails, nothing is written.

    4. PYCACHE PURGE. `__pycache__/*.pyc` in the live folder is deleted after the write,
       so a changed module cannot run from stale bytecode (the `jarvis_speech` trap).

    5. READY PLUG-INS. Every `plugins/ready/<name>/plugin.json` that is not already in
       `<live>/jarvis_plugins/<name>` is added by running
       `scripts/add-plugin.ps1 -BackendPath <live> -Name <name>` non-interactively.
       One safety guard: if the live `jarvis_hud.py` already calls that module's own
       `install()` (the patch stack wired the feature), the folder is NOT added - a
       second call would double-wire the same feature - and the run says SKIP, with the
       module named. Only genuinely unwired ready plug-ins are added. `--skip-plugins`
       leaves this step out.

    6. ROUTE PROBES. With the HUD token read by `python jarvis_token_store.py show` in
       the live folder (never printed), it sends `X-Jarvis-Client: hud` and probes:
         GET  /api/setup            -> 200
         GET  /api/media-index      -> 200, only when the media-index plug-in is present
         POST /api/app-control/run  -> 409 while `[app_control]` is absent (it may be)
         GET  /api/voice/status     -> 200 and `gate.training` present
       It prints PASS / FAIL / SKIP per probe and exits non-zero if an expected probe
       fails.

    6a. THE CONTENT-HASH DEPLOY MANIFEST - written LAST (Gemini's ruling 4,
        2026-11-21). `<live>/DEPLOY-MANIFEST` is a JSON record of this deploy,
        beside `VERSION`:

            {"commit": "<sha>", "version": "<VERSION>",
             "files": {"<leaf>": {"size": N, "sha256": "<hex>"}, ...},
             "manifest_sha256": "<sha256 of the canonical pairing string>"}

        It covers every live file the deploy manages - every `$SHIPPED` leaf,
        every file the HUD deltas touch, and the release markers `VERSION`,
        `SOURCE-COMMIT` and the beside-files - so the folder can answer "which
        bytes was this deployed with?" and not merely "which commit". The
        canonical pairing string is the file map sorted by leaf name, one
        `<leaf> <sha256> <size>` line per file (newline-terminated);
        `manifest_sha256` is the sha256 of that string, so a reader can
        recompute the seal from the manifest's own `files` map and any edited
        hash, size or leaf list changes it - the record is TAMPER-EVIDENT. No
        timestamp and no path goes into it, so a second apply over the same
        bytes plans "unchanged" and two runs over the same bytes produce the
        same manifest.
        It is planned with the release markers (and counts as one more write in
        `PLANNED CHANGES` / `wrote N`), but it is WRITTEN only here, after
        every live file is written and the deploy proved them: the managed
        leaves are re-read and re-hashed now, the rebuilt manifest must be
        exactly the planned bytes, and the write is read back. A run whose
        probes failed never reaches this step, so a failed deploy can never
        leave a record claiming it passed. The old manifest (when there is one)
        is backed up first. When the deploy cannot state what it deployed - no
        readable commit, or no installed desktop's `VERSION` - no manifest is
        written and its own line says so, never a guessed record.
        `tools/update_backend.py` reads it as the STRONGEST deploy evidence and
        verifies every listed live file's size+sha256 against it; a malformed
        one, or one whose seal does not recompute, is a refusal there - never a
        fallback.

    A second `--apply` on an already-current tree changes nothing and all probes pass.

WHAT IT DOES NOT DO
    * It never runs the patch script and never edits `scripts/apply-patches.ps1`.
    * It never copies `jarvis-backend/*` over live and has no code path that reads it.
    * It never writes a token, prints one, or puts one in the report.
    * It does not restart Atlas; restart after it and read the start-up banner.
    * It carries only the backend beside-files named by `BESIDE_DEPLOY_FILES`,
      which is the `deploy` view of the one canonical table (`requirements.lock`,
      `quiz_grader_cases.json`, `privacy_broker_registry.json` today). It
      deliberately NEVER touches `jarvis-framework.toml` (the OWNER'S settings -
      a deploy must not overwrite his choices), `_where.py` (derived for the
      base as this repository's copy plus `BASE_WHERE_TRAILER`, never carried by
      a deploy; the base's `import_history.py` falls back to its own folder when
      it is absent), `jarvis-visual-spec.json` (re-taken from the live folder;
      this repository holds no copy to compare against) or
      `jarvis-desktop/src-tauri/Cargo.lock` (the desktop's lockfile, not the
      backend's).

USAGE
    py -3 tools/reconcile_live_backend.py --backend-path "<live backend>"            # dry run
    py -3 tools/reconcile_live_backend.py --backend-path "<live backend>" --apply
    py -3 tools/reconcile_live_backend.py --backend-path ... --apply --skip-plugins

    Run it from a worktree checked out at `--ref` (the default `origin/main`). If
    HEAD is another commit it refuses and says so; `--allow-worktree-mismatch`
    overrides that for tests and exotic checkouts, and `--ref <commit>` chooses a
    different commit to deploy. The working checkout is usually NOT at `origin/main`
    (it is a feature branch, or behind it), so the exact procedure is to make a
    second copy at the commit being deployed - a `git worktree`, which is a second
    checkout of the same repository on another branch - and run the tool from there:

        git worktree add --detach "<repo>\\.dsh-scratch\\reconcile-wt" origin/main
        cd "<repo>\\.dsh-scratch\\reconcile-wt"
        py -3 tools/reconcile_live_backend.py --backend-path "<live backend>"   # dry run
        py -3 tools/reconcile_live_backend.py --backend-path "<live backend>" --apply

    The dry run prints `to add` / `to update` / `unchanged`, then every refusal it
    found, and writes nothing; `--apply` is a no-op pass only once the dry run is
    clean.

EXIT CODES
    0 success (dry run planned cleanly, or apply + all probes PASS)
    1 a plugin add, a route probe or the deploy manifest write failed
    2 refused before writing (bad arguments, working tree not at --ref, unknown HUD
      delta, missing anchor, a patch whose presence cannot be proved, a shipped
      module calling a name the target folder's patched base file does not bind,
      rehearsal)
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable, Optional

# ---------------------------------------------------------------------------
#   Constants that describe the repository's deploy contract
# ---------------------------------------------------------------------------

#: The five patched base files: the live copies are newer, so they are never replaced.
PATCHED_FILES = ("jarvis_hud.py", "jarvis_gate.py", "jarvis_extract.py",
                 "jarvis_models.py", "jarvis_skills.py")

#: The installed desktop app - the source of the shared release marker. Its
#: `FileVersion` is what the in-app updater writes into the live `VERSION` file
#: beside the backend, and what the desktop HUD compares itself against; when the
#: deploy leaves `VERSION` behind, the HUD says "MISMATCH: the backend 0.2.421,
#: but this HUD expects 0.2.433" (measured 2026-11-06, wave 6). The repository
#: root's own `VERSION` is a different thing (a 0.2.0 project-format marker) and
#: is NEVER the value deployed. `JARVIS_DESKTOP_EXE` overrides the path for a
#: test or a non-default install; a missing file is reported, never guessed at.
DEFAULT_DESKTOP_EXE = Path.home() / r"AppData\Local\Jarvis Desktop\jarvis-desktop.exe"
DESKTOP_EXE_ENV = "JARVIS_DESKTOP_EXE"

#: The one canonical beside-file table lives in `backend/_where.py`, beside the
#: SHIPPED tuple it belongs to: this tool must not keep a second list that can
#: drift from the base generator's, and `tools/gen_base_from_backend.py` imports
#: the same tuple for its half (2026-11-29). Loaded BY PATH from this
#: repository's own backend folder, computed from `__file__` and never from the
#: caller's working directory - this tool runs as a standalone script with no
#: package around it.
def _load_beside_where():
    """`backend/_where.py`, from THIS checkout: the one canonical beside table.

    An `_where` the importing process already loaded from the same file is
    reused, so the tools and the suites share one object rather than executing
    the module twice. Any failure is raised: a list that cannot be read is a
    refusal, never an empty one.
    """
    import importlib.util
    path = Path(__file__).resolve().parent.parent / "backend" / "_where.py"
    loaded = sys.modules.get("_where")
    if loaded is not None and Path(getattr(loaded, "__file__", "") or "").resolve() == path:
        return loaded
    spec = importlib.util.spec_from_file_location("_where", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"the beside-files table is {path}, and it could not be loaded")
    module = importlib.util.module_from_spec(spec)
    previous = sys.modules.get("_where")
    sys.modules["_where"] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        if previous is None:
            sys.modules.pop("_where", None)
        else:
            sys.modules["_where"] = previous
        raise
    return module


_BESIDE_WHERE = _load_beside_where()

BESIDE_SHIPPED = _BESIDE_WHERE.BESIDE_SHIPPED

#: The backend beside-files a deploy must carry itself, derived from the one
#: canonical table: the rows whose route is `BESIDE_ROUTE_DEPLOY` - the files
#: that are NOT in `$SHIPPED`, so step 1 cannot carry them. This is a VIEW, not
#: a second list, and `backend/test_beside_shipped_one_list.py` proves it equals
#: the canonical rows in both directions.
#:
#: `quotes_corpus.json` and `jarvis-self-code.json` are correctly absent: they
#: are IN `$SHIPPED`, so step 1 already carries them. The rows whose route
#: is `BESIDE_ROUTE_NEVER` - the owner's `jarvis-framework.toml` and the live-only
#: `jarvis-visual-spec.json` - are excluded on purpose, and
#: `plan_release_files` says why for each.
#:
#: `privacy_broker_registry.json` JOINED THE DEPLOY LIST on 2026-11-28, and only
#: after a deploy proved it had to. The generator's table had it, so the
#: PUBLISHED BASE carried it and every base/regen check passed - but this tool
#: kept its OWN list, so the deployed PC got the module and not its data:
#: measured on the owner's machine, `privacy_broker_registry.json` was absent
#: after a PASS deploy, `broker_count()` therefore answered zeros, and the chat
#: answer truthfully said the broker list was not beside the module. A data file
#: is not shipped by being in the base; it is shipped when the deploy carries
#: it. That is why the two lists are one table now.
BESIDE_DEPLOY_FILES = tuple(name for name, _source, _why, route in BESIDE_SHIPPED
                            if route == _BESIDE_WHERE.BESIDE_ROUTE_DEPLOY)

#: Deploy rows that live outside `backend/` in the repository (the desktop's
#: Cargo.lock, carried as rust-crates.lock), for `git_show`.
BESIDE_ELSEWHERE = {name: source[len("{repo}/"):]
                    for name, source, _why, route in BESIDE_SHIPPED
                    if route == _BESIDE_WHERE.BESIDE_ROUTE_DEPLOY
                    and source != f"{{repo}}/backend/{name}"}

#: The commit record written BESIDE `VERSION` (Gemini's ruling Q8, 2026-11-15).
#: It says which commit the bytes this run deployed came from, so the owner's
#: PC can answer "which commit is each piece on?" without a network fetch: the
#: desktop's own log line and the APK's `client-latest.json` answer for their
#: pieces, and this answers for the backend. BESIDE, never inside `VERSION`:
#: that file is the shared release marker the desktop HUD compares character
#: for character, and every other reader of it parses a bare version number.
SOURCE_COMMIT = "SOURCE-COMMIT"

#: The one format this tool writes and the preflight (`backend/selftest.py`)
#: reads. An unknown schema is "does not say", never a guess at a file another
#: writer produced.
SOURCE_COMMIT_SCHEMA = "jarvis-source-commit/1"

#: A commit as this record may name it. Lower-case hex only: this is an
#: identity a program compares, not a place to echo whatever an environment
#: variable happens to hold.
_SOURCE_SHA = re.compile(r"^[0-9a-f]{7,40}$")

#: The content-hash deploy manifest, written BESIDE `VERSION` (Gemini's ruling 4,
#: 2026-11-21). It records the deploy itself: which commit and `VERSION` this
#: folder was deployed at, and the size + sha256 of every live file the deploy
#: manages, sealed with one `manifest_sha256` over the sorted map. It is
#: tamper-evident: a reader can recompute the seal from the manifest's own
#: `files` map without trusting any other field, and `tools/update_backend.py`
#: verifies every listed live file's size and hash against it - a partial or
#: manual edit fails that comparison. Written LAST, on a run that finished and
#: passed (or whose probes were skipped for a stated reason), never before the
#: deploy has written the bytes it describes.
DEPLOY_MANIFEST = "DEPLOY-MANIFEST"

#: The one digest shape a manifest may carry (both per-file and the seal).
_MANIFEST_SHA = re.compile(r"^[0-9a-f]{64}$")

#: Where the stack puts the setup block: before the plugin-loader block, which is LAST.
PLUGIN_LOADER_MARKER = "    # plugin-loader.patch (this branch)."

#: The POST route-dispatch line app-control's route block goes in front of.
APP_CONTROL_ANCHOR = '        if route == "/api/memory/decide":'

#: The line plugin-loader's install block goes in front of.
BEFORE_SOCKET = "    # Before the main socket, so the banner lists every address together."

#: The HUD fixes that live in the published base HUD but in NO `.patch` - so
#: `$PATCHES` never carries them - are literal deltas below: DEF-002's status
#: cache (its block, its start call and the route that reads it) and the
#: 2026-10-14 reasoning fallback. The block text is read from
#: `tools/hud-deltas/`, extracted from the base and the live file, so this tool
#: carries bytes rather than a paraphrase.
_DELTA_DIR = Path(__file__).resolve().parent / "hud-deltas"


#: The sibling check that refuses a one-step deploy when the repository's lane
#: table and this PC's logon tasks disagree about which cards a lane may use.
LANE_GUARD = "check_lane_launcher.py"


def load_lane_guard():
    """The sibling lane-launcher checker module, or None when it is not here.

    Loaded by path, not imported: `tools/` is not a package, and a checkout from
    before this guard existed must be reported ("not checked"), not crash the
    deploy. The module is registered in sys.modules because its `@dataclass`
    definitions look their own module up there.
    """
    path = Path(__file__).resolve().parent / LANE_GUARD
    if not path.is_file():
        return None
    import importlib.util
    spec = importlib.util.spec_from_file_location("jarvis_lane_launcher_guard", path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def lane_launcher_preflight(repo: Path):
    """(verdict or None, why-none). A broken checker is "not checked", never a pass."""
    guard = load_lane_guard()
    if guard is None:
        return None, (f"tools/{LANE_GUARD} is not in this checkout - a checkout older "
                      f"than 2026-11-18 cannot run the lane-launcher check")
    try:
        return guard.preflight(repo_root=repo), ""
    except Exception as exc:  # noqa: BLE001 - a checker crash must not hide
        return None, f"the checker could not run ({exc})"


def _delta_lines(name: str) -> tuple:
    """The exact lines of one literal delta block, newline-style normalised."""
    text = (_DELTA_DIR / name).read_text(encoding="utf-8", errors="replace")
    return tuple(text.replace("\r\n", "\n").splitlines())


#: DEF-002: insert the cache + poller block immediately before the Brain graph
#: section, and start the poller from main() before the engine globals.
STATUS_CACHE_ANCHOR = "# Brain graph"
STATUS_START_ANCHOR = "    global _ENGINE, _PUMP"
STATUS_CACHE_FILE = "status-cache.txt"
STATUS_START_FILE = "status-start.txt"

#: reasoning-fallback: replace the old inline relay loop with the wrapped one
#: that shows a reasoning-only cloud answer instead of a blank card.
REASONING_OLD_FILE = "reasoning-old.txt"
REASONING_NEW_FILE = "reasoning-new.txt"

#: DEF-002's third piece: the /api/status ROUTE itself, replaced by the base's
#: cached one. #668's deltas inserted only the cache block and its start call, so
#: the live route still probed upstream inline - measured 3094/3117 ms plain and
#: 3084/3097 ms with `?force=1` (2026-10-20), i.e. the flag was ignored because
#: the old route has no force handling. The old block must appear exactly once.
STATUS_ROUTE_OLD_FILE = "status-route-old.txt"
STATUS_ROUTE_NEW_FILE = "status-route-new.txt"

#: A4 (2026-10-23): the session taint/rush latch in /api/status. A CHANGE to an
#: already-carried route, so it CHAINS: this old block is the text the
#: hud-status-route entry above leaves in the live file (the cached route with
#: no latch read), and the new block is the published base's route with the two
#: read-only fields. In DELTA_TABLE it is ordered AFTER hud-status-route, so a
#: fresh live folder sees the route replace first and this second, while this PC
#: (route already present) gets the latch fields added. The old block must
#: appear EXACTLY once or the deploy is refused, never guessed at; `status-latches-old.txt`
#: is byte-identical to `status-route-new.txt` on purpose (proved by a test), so
#: the chain cannot drift apart.
STATUS_LATCHES_OLD_FILE = "status-latches-old.txt"
STATUS_LATCHES_NEW_FILE = "status-latches-new.txt"

#: Ruling 5.1 (2026-11-20): the phone-facing listener, visible and honest in
#: `/api/status`. `jarvis_hud.py` is a patched-base file, and this change lives
#: in the published base and in NO `.patch` - so it reaches the owner's live HUD
#: as five literal deltas, the same route DEF-002 and the A4 latches took:
#:
#:   * the helper block, inserted before `_token_ok` (one anchor, no patch);
#:   * the two route lines that build the field before the A4 latch read;
#:   * the two payload keys, REPLACING the tail of the payload dict;
#:   * the record call, after the socket has really bound;
#:   * the clean-exit removal, registered beside `_release_gpu`.
#:
#: The helper and route NEW blocks are the published base's own text. The two
#: `-old` blocks are the OWNER'S LIVE text, measured exactly once: main() there
#: builds `_HudServer((bind, HUD_PORT), RequestHandler)` where the base calls
#: `ThreadingHTTPServer`/`Handler`, which is why the start pair names those.
#: The keys delta is ordered AFTER `activity-turn-guard.patch`, whose last hunk
#: writes the `busy_reason` line its old block ends on.
PHONE_LISTENER_HELPERS_FILE = "phone-listener-helpers.txt"
PHONE_LISTENER_ROUTE_FILE = "phone-listener-route.txt"
PHONE_LISTENER_KEYS_OLD_FILE = "phone-listener-keys-old.txt"
PHONE_LISTENER_KEYS_NEW_FILE = "phone-listener-keys-new.txt"
PHONE_LISTENER_START_OLD_FILE = "phone-listener-start-old.txt"
PHONE_LISTENER_START_NEW_FILE = "phone-listener-start-new.txt"
PHONE_LISTENER_ATEXIT_OLD_FILE = "phone-listener-atexit-old.txt"
PHONE_LISTENER_ATEXIT_NEW_FILE = "phone-listener-atexit-new.txt"

#: The line `def _token_ok(...)` is in front of: no patch writes it.
PHONE_LISTENER_HELPERS_ANCHOR = "def _token_ok(handler) -> bool:"
#: The route's own budget line: the `phone_listener` lines go immediately before
#: it, so they run before the payload dict is built, in both the pre-cache and
#: the cached route, and after the config read they do not depend on.
PHONE_LISTENER_ROUTE_ANCHOR = "            budget = jarvis_router.Budget.load().status() if ROUTING else {}"

#: Post-image probes, one per delta: all must be in the live file to count as
#: present, so a second deploy stages nothing and a half-applied file refuses.
PHONE_LISTENER_PROBES = ("PHONE_LISTENER_FILE = CONFIG_DIR",
                         "def _phone_listener_status() -> dict:",
                         "_PHONE_PROBE_TIMEOUT = 0.5")
PHONE_LISTENER_ROUTE_PROBES = ("phone_listener = _phone_listener_status()",
                               "degraded = _phone_listener_degraded(phone_listener)")
PHONE_LISTENER_KEYS_PROBES = ('"phone_listener": phone_listener,',
                              '"degraded": degraded,')
PHONE_LISTENER_START_PROBES = ("    _phone_listener_write(bind)",)
PHONE_LISTENER_ATEXIT_PROBES = ("atexit.register(_phone_listener_clear)",)

#: 2026-12-25 (Tailscale): a phone address that is not on this PC yet (the
#: private network off, logged out, or still starting) no longer stops the whole
#: program. In the published base and in NO `.patch`, so two literal deltas: the
#: helper block, and the main socket's one line.
PHONE_WAIT_HELPERS_FILE = "phone-wait-helpers.txt"
PHONE_WAIT_START_OLD_FILE = "phone-wait-start-old.txt"
PHONE_WAIT_START_NEW_FILE = "phone-wait-start-new.txt"
PHONE_WAIT_PROBES = ("class _PhoneListenerLater:",
                     "def _serve_or_wait_for_phone(build, bind):")
PHONE_WAIT_START_PROBES = ("    httpd = _serve_or_wait_for_phone(",)

#: cloud-turn-identity (2026-11-22, external review ruling 5.3): every request to
#: a lane that is not the local model carries ONE fixed sentence saying what that
#: lane is, because it has no identity, no tools and no private files. Measured on
#: this PC: a cloud turn answered "I don't have a GitHub repository of my own" and
#: called itself "Me (OpenAI model via API/ChatGPT)" on a machine whose provider is
#: deepseek_api. The change lives in the published base `jarvis_hud.py` and in NO
#: `.patch` - so without these literal deltas the owner's live HUD keeps guessing
#: and the deploy would look clean (the same silent-miss class as the 2026-11-06
#: card work). TWO regions, in this order, because a literal entry carries ONE
#: block: the `_open` prologue (the fixed message is BUILT before the request) and
#: the cloud cut (it is PREPENDED after `said[-1:]`, so the cut cannot drop it).
#: The OLD blocks are the owner's LIVE text, measured exactly once each; the NEW
#: blocks are the published base's own text byte for byte, so after both deltas
#: the live file holds the base's regions. Each entry's probes are post-image only,
#: so a second deploy says ALREADY and a half-applied file is refused, not guessed.
CLOUD_IDENTITY_OPEN_OLD_FILE = "cloud-turn-identity-open-old.txt"
CLOUD_IDENTITY_OPEN_NEW_FILE = "cloud-turn-identity-open-new.txt"
CLOUD_IDENTITY_CUT_OLD_FILE = "cloud-turn-identity-cut-old.txt"
CLOUD_IDENTITY_CUT_NEW_FILE = "cloud-turn-identity-cut-new.txt"
CLOUD_IDENTITY_OPEN_PROBES = (
    'cloud_identity = {"role": "system", "content": (',
    '"You are Atlas, answering an escalated complex question via "',
)
CLOUD_IDENTITY_CUT_PROBES = (
    "# cloud-turn-identity: the fixed sentence above is the ONLY",
    'body["messages"] = [cloud_identity] + said[-1:]',
)

#: cloud-own-words (2026-11-30, the owner's decision): the history privacy check
#: in `jarvis_hud._history_tainted` passes over the words a cloud lane wrote.
#: The change is in the published base and in NO `.patch`, so it travels as one
#: literal delta. The rule that says WHICH words those are is in the shipped
#: jarvis_chatbot_api.py; without that function the new block reads everything,
#: as the old one did.
CLOUD_OWN_WORDS_OLD_FILE = "cloud-own-words-old.txt"
CLOUD_OWN_WORDS_NEW_FILE = "cloud-own-words-new.txt"
#: no-key-refuse (2027-01-01): with jarvis_token_store.py missing and no
#: HUD_TOKEN the backend used to start with no key at all. In the published base
#: and in no `.patch`, so it travels as one literal block, put before main().
NO_KEY_FILE = "no-key-refuse.txt"
NO_KEY_ANCHOR = "def main() -> None:\n"
NO_KEY_PROBES = ("def _refuse_without_a_key() -> None:",)

CLOUD_OWN_WORDS_PROBES = (
    "scanned = _api.history_without_cloud_answers(messages)",
    'joined = " ".join(_all_text(scanned))',
)

#: D12 (2026-10-23): the 0.20 s loopback CONNECT cap. #752 changed the
#: published base HUD, but NO patch carries this change and no DELTA_TABLE
#: entry shipped it - so the owner's live `_http_json`/`_reachable` are still
#: the older pair that waits the full 1.5 s HTTP timeout on a dead local port
#: (measured about 3.1 s for `?force=1` across two dead services). The fix
#: existed on paper only. This is a literal REPLACE of the live pair with the
#: published base's helpers + wrapped functions; no earlier delta has ever
#: touched this region, so the OLD block is the live file's own untouched text
#: (extracted from it, not from a previous delta) and the NEW block is the
#: base's own text byte for byte. Ordered after A4's entries in DELTA_TABLE.
LOOPBACK_OLD_FILE = "hud-loopback-connect-old.txt"
LOOPBACK_NEW_FILE = "hud-loopback-connect-new.txt"

#: 2026-11-16 (`taint-latch-2`): THE OWNER'S OWN MEMORY IS NOT OUTSIDE TEXT.
#: The published base HUD stopped calling
#: `jarvis_gate.latch_taint(why="memory_injected")` when it injects the
#: owner's recalled facts, and it stopped handing `jarvis_agent.run_local_turn`
#: a request whose system messages include that recalled block (`_TurnWatch`
#: reads one there as "text the APP sent", which refused setting changes). NO
#: `.patch` carries either change - the code is older than the base snapshot -
#: so without these literal deltas the owner's live HUD keeps the bug and the
#: deploy would look clean. Four disjoint regions of `jarvis_hud.py`, in this
#: order: the latch block is replaced by the no-latch one, the `server_block`
#: marker is inserted in front of the attach-memory `if`, the module-level
#: `_request_for_agent` helper is inserted in front of the Origin comment, and
#: the `run_local_turn` call site is replaced. The OLD block of each replace
#: must appear in the live file exactly once; each entry carries post-image
#: probes only the NEW side holds, so a second deploy says ALREADY and a
#: half-applied file is refused rather than guessed at. Extracted from the
#: owner's live HUD and the published base, and the four applied in order
#: reconstruct the published base byte for byte in their regions
#: (`backend/test_reconcile_live_backend.py` proves it).
HUD_MEMORY_LATCH_OLD_FILE = "hud-memory-latch-old.txt"
HUD_MEMORY_LATCH_NEW_FILE = "hud-memory-latch-new.txt"
HUD_MEMORY_SERVER_BLOCK_FILE = "hud-memory-server-block-new.txt"
HUD_REQUEST_FOR_AGENT_FILE = "hud-request-for-agent-new.txt"
HUD_AGENT_REQUEST_OLD_FILE = "hud-agent-request-old.txt"
HUD_AGENT_REQUEST_NEW_FILE = "hud-agent-request-new.txt"
#: The line the `server_block = None` marker goes in front of, and the comment
#: the helper goes in front of. Both appear exactly once in the live HUD.
HUD_MEMORY_ATTACH_ANCHOR = \
    "        if decision.inject_memory and ROUTING and not jarvis_side_memory:"
HUD_REQUEST_FOR_AGENT_ANCHOR = \
    "# Browsers attach Origin to every cross-origin POST, so an unexpected value is"

#: Review ruling 8.2's guard change (PR #680) reaches the live PC the same way
#: the two HUD fixes do, and for a reason that reads like a silent trap:
#: `gate-touches.patch` is ALREADY in the live `_jarvis-state.json` patch list,
#: so the stack walk reports it ALREADY_PRESENT - and its new hunks (the
#: pending-card dedup guard and the `replaces` flag) would never be deployed.
#: So the change is carried as literal deltas, one per disjoint region of
#: `jarvis_gate.py`; each old block is the text the owner's live gate holds and
#: must appear there EXACTLY once (a half-applied file is refused, never
#: guessed). The bytes were extracted from the published base gate before and
#: after PR #680; the four deltas together reconstruct the published file byte
#: for byte (`backend/test_reconcile_live_backend.py` proves it).
GATE_GUARDS_IMPORT_OLD_FILE = "gate-guards-import-old.txt"
GATE_GUARDS_IMPORT_NEW_FILE = "gate-guards-import-new.txt"
GATE_GUARDS_HELPERS_NEW_FILE = "gate-guards-helpers-new.txt"
GATE_GUARDS_DEDUP_OLD_FILE = "gate-guards-dedup-old.txt"
GATE_GUARDS_DEDUP_NEW_FILE = "gate-guards-dedup-new.txt"
GATE_GUARDS_REPLACES_OLD_FILE = "gate-guards-replaces-old.txt"
GATE_GUARDS_REPLACES_NEW_FILE = "gate-guards-replaces-new.txt"

#: F-680-2 (2026-10-21 pre-merge audit): the long-detail dedupe fix, carried to
#: the live `jarvis_gate.py` as three more literal deltas. Their OLD blocks are
#: the POST-#688 gate - what the four guard deltas above leave in the staged
#: text - so these entries are ordered after theirs in `DELTA_TABLE` and see
#: the same staged copy. Extracted from the published base gate before and
#: after this fix; together they reconstruct the published file byte for byte
#: (`backend/test_reconcile_live_backend.py` proves it, and a real-live dry run
#: plans exactly these inserts with no refusal).
GATE_DIGEST_INIT_OLD_FILE = "gate-digest-init-old.txt"
GATE_DIGEST_INIT_NEW_FILE = "gate-digest-init-new.txt"
GATE_DIGEST_PENDING_OLD_FILE = "gate-digest-pending-old.txt"
GATE_DIGEST_PENDING_NEW_FILE = "gate-digest-pending-new.txt"
GATE_DIGEST_INSERT_OLD_FILE = "gate-digest-insert-old.txt"
GATE_DIGEST_INSERT_NEW_FILE = "gate-digest-insert-new.txt"
GATE_FINAL_HELPERS_OLD_FILE = "gate-final-helpers-old.txt"
GATE_FINAL_HELPERS_NEW_FILE = "gate-final-helpers-new.txt"
GATE_FINAL_PENDING_OLD_FILE = "gate-final-pending-old.txt"
GATE_FINAL_PENDING_NEW_FILE = "gate-final-pending-new.txt"

#: no-expiry-cards.patch (PR #773, the owner's 2026-10-23 card-expiry ruling)
#: edits `jarvis_gate.py` in EIGHT disjoint regions - its own module docstring,
#: the APPROVAL_NEVER_EXPIRES set and its timeout_for() helper, and five call
#: sites - so it cannot be carried by one anchor insert. DELTA_TABLE lists it as
#: an ordered set of OLD-block -> NEW-block pairs (the "regions" branch of
#: `plan_deltas`). The block bytes are the patch's own post-image bytes; hunk 2's
#: context was adapted to THIS PC, whose `approval_timeout_seconds` default is
#: still 180 while the patch was cut against a tree that says 900 - the region
#: changes that context line not at all. Each region's probe appears only in the
#: post-image, so a second deploy skips it instead of replacing twice.
#:
#: #965 (`640a16a7f`, 2026-10-28) then REWROTE the same patch in place: it added
#: `_expire_overdue()` (the read-time sweep), called it from `_init()` and from
#: `pending()`, changed the docstring, and moved `expires_in` onto `timeout_for()`.
#: The eight regions above still carried the #773 spelling, so the tool called the
#: patch ALREADY_PRESENT on the owner's live gate (all eight probes were present)
#: while `_expire_overdue` was nowhere in it - the measured silent skip this entry
#: exists to prevent, and exactly the trap `cloud-escalate.patch` hit. The facts,
#: measured read-only on 2026-10-28 against the live `jarvis_gate.py`:
#:   * all eight old probes present, `_expire_overdue` 0 times;
#:   * region 7's OLD block still present and its NEW block absent, i.e. #773's
#:     `expires_in` change never deployed at all - its probe
#:     ("Sent as seconds LEFT...") is a line the patch RE-WRITES, so it is in the
#:     pre-image too and could never prove anything. Region 7 now probes
#:     `left = timeout_for(...)`, which only the post-image contains.
#: So the chain below has two halves, in this order:
#:   * regions 1-8 carry a folder that has none of the patch from the base to the
#:     #773 state (they are unchanged except region 7's probe);
#:   * regions 9-12 carry the #773 state #965's post-image. Three of them (d1, d2,
#:     d3) REWRITE a region #773 already wrote, so their OLD side is that #773
#:     post-image (a fresh base reaches it through regions 1-3 first, and this PC
#:     already has it); d4 inserts the new read-time sweep, whose pre-image is the
#:     base's own `pending()` opening and is in both. Order matters and is checked:
#:     `backend/test_reconcile_live_backend.py` proves that the twelve regions, applied
#:     in order to the published base gate, reproduce `no-expiry-cards.patch`'s own
#:     nine hunks BYTE FOR BYTE - and that a second pass changes nothing.
#: Region 2 and 7's context/new bytes keep THIS PC's 180-second
#: `approval_timeout_seconds` fallback, never the patch's 900: a hunk's context
#: must not quietly change a number the owner's file already chose.
NOEXPIRY_REGIONS = (
    {"file": "gate-noexpiry-h1-new.txt", "replace_file": "gate-noexpiry-h1-old.txt",
     "probes": ("silence stops being an answer",)},
    {"file": "gate-noexpiry-h2-new.txt", "replace_file": "gate-noexpiry-h2-old.txt",
     "probes": ("APPROVAL_NEVER_EXPIRES = frozenset({",
                "def timeout_for(action: Any) -> Optional[float]:")},
    {"file": "gate-noexpiry-h3-new.txt", "replace_file": "gate-noexpiry-h3-old.txt",
     "probes": ("sweeping it on age would expire by the back door",)},
    {"file": "gate-noexpiry-h4-new.txt", "replace_file": "gate-noexpiry-h4-old.txt",
     "probes": ("the action decides, and None means the owner",)},
    {"file": "gate-noexpiry-h5-new.txt", "replace_file": "gate-noexpiry-h5-old.txt",
     "probes": ("while deadline is None or time.time() < deadline:",)},
    {"file": "gate-noexpiry-h6-new.txt", "replace_file": "gate-noexpiry-h6-old.txt",
     "probes": ("would keep polling a row that",)},
    {"file": "gate-noexpiry-h7-new.txt", "replace_file": "gate-noexpiry-h7-old.txt",
     "probes": ('left = timeout_for(d.get("action"))',)},
    {"file": "gate-noexpiry-h8-new.txt", "replace_file": "gate-noexpiry-h8-old.txt",
     "probes": ("the waiter it wakes reports timed_out",)},
    # Regions 9-12: the #965 half. Each OLD block is what the live gate holds at
    # that spot today (#773's post-image for d1-d3, the base's own pending() opening
    # for d4), each NEW block is #965's post-image. The probes are lines only the
    # NEW side contains - which is what makes a second deploy skip instead of
    # replacing twice, and what makes a half-applied gate refuse rather than guess.
    {"file": "gate-noexpiry-d1-new.txt", "replace_file": "gate-noexpiry-d1-old.txt",
     "probes": ("A card whose window HAS passed is settled by _expire_overdue(): "
                "at start-up",)},
    {"file": "gate-noexpiry-d2-new.txt", "replace_file": "gate-noexpiry-d2-old.txt",
     "probes": ("def _expire_overdue(c: sqlite3.Connection) -> int:",)},
    {"file": "gate-noexpiry-d3-new.txt", "replace_file": "gate-noexpiry-d3-old.txt",
     "probes": ("            # before - and `pending()` runs the same sweep on every "
                "read, so a",)},
    {"file": "gate-noexpiry-d4-new.txt", "replace_file": "gate-noexpiry-d4-old.txt",
     "probes": ("# A card past its deadline is not waiting for anybody, even while "
                "its",)},
)

#: no-deadline-cards.patch's hunk 9 - the one hunk of its sixteen that is NOT a
#: literal replay of the patch. The other fifteen are carried from the patch's
#: own bytes; this pair is carried as an explicit OLD -> NEW block instead,
#: because the hunk's pre-image does not exist in the live file (measured
#: 2026-10-30):
#:
#:   * the patch was cut (2026-10-28) against a gate that still had the six-line
#:     "`raised` is stored WHOLE ..." comment and stored `json.dumps(raised)`
#:     UNCAPPED - gate-touches.patch's post-image. This PC's live gate holds
#:     neither: the comment is gone and the `[:1000]` cap is back, while the
#:     `target_digest` column IS there (so the gate-digest-insert entry is
#:     already present and never rewrites this block).
#:   * so the hunk's 12-line pre-image appears 0 times in the live file (and
#:     exactly 1 time in the published base). `apply-patches.ps1` fails the same
#:     hunk on this folder, so no replay of the stack can carry it either.
#:   * the pair below adds ONLY the `waited_until` column and its value. It
#:     deliberately keeps live's `[:1000]` cap and does not re-add the comment:
#:     a deploy must not quietly undo a choice the live file already made (the
#:     same rule the no-expiry region 2/7 context follows for its 180 seconds).
#:
#: Either block missing, or appearing anywhere but exactly once, refuses the
#: whole file rather than guessing. The new block's column line is the hunk-9
#: override's own probe, so a second deploy skips it instead of replacing twice.
NODEADLINE_H9_OLD_FILE = "gate-nodeadline-h9-old.txt"
NODEADLINE_H9_NEW_FILE = "gate-nodeadline-h9-new.txt"

#: The six lines `no-deadline-cards.patch`'s own entry proves presence with, one
#: from each of six different regions. Declared once because TWO entries use
#: them: its own, and `no-expiry-cards.patch`'s `or_probes` (that patch's regions
#: are rewritten by this one - see the entry). None of the six exists in the
#: published base or in the patch's own pre-image.
NODEADLINE_PROBES = (
    "NO TIMER IS DRAWN ON A CARD, AND A CARD WHOSE REQUEST HAS FINISHED LEAVES",
    "SINCE 2026-10-28 THIS IS THE REQUEST'S PATIENCE, NOT THE CARD'S LIFETIME.",
    "def _wait_open(row: Any) -> bool:",
    '"created,raised,target_digest,waited_until)"',
    '_audit("gate.wait_finished"',
    "def still_waiting(request_id: str) -> bool:",
)

#: PWA Slice 3a (2026-10-23): the browser's own files. The page at "/" was the
#: only file the server could answer, so every stylesheet, font and module the
#: page loads was a 404 in a normal browser - a half-dressed HUD whose shell
#: modules never mounted. The fix is a CLOSED-WORLD whitelist (`STATIC_ASSETS`)
#: plus one handler that reads each named file from beside the server; the two
#: live in DISJOINT regions of `jarvis_hud.py`, so they are TWO literal inserts.
#: The block bytes are the published base HUD's own text
#: (`jarvis-backend/jarvis_hud.py`), and
#: `backend/test_reconcile_live_backend.py` proves that removing the two blocks
#: and re-inserting them at their anchors reconstructs the base file byte for
#: byte - and that each anchor appears exactly once in the real live HUD.
HUD_STATIC_ASSETS_FILE = "hud-static-assets.txt"
HUD_STATIC_ROUTE_FILE = "hud-static-route.txt"

#: The two anchors the static blocks go in front of: the class that serves
#: requests, and the page route inside its GET dispatch. Both are checked to
#: appear exactly once in the live file; a missing or ambiguous anchor is a
#: refusal, never a guess.
HUD_STATIC_ASSETS_ANCHOR = "class Handler(BaseHTTPRequestHandler):"
HUD_STATIC_ROUTE_ANCHOR = '        if path in ("/", "/index.html"):'

#: jobs-routes.patch (2026-10-30, PR #1000): Long Fuse's way IN
#: (`POST /api/jobs`) and its way OUT of a parked grant
#: (`POST /api/jobs/answer`), FOUR hunks in `jarvis_hud.py`. Three of their
#: pre-images still match the published base AND the owner's live HUD exactly
#: once; the POST route TUPLE's does not, because the live tuple carries two
#: later routes of its own (`/api/limits/settings` and
#: `/api/attention/settings`, measured read-only on the live HUD 2026-10-30).
#: So that one hunk is carried as an adapted OLD -> NEW pair instead. The pair is
#: deliberately the smallest sentence both shapes share -
#: `"/api/jobs/cancel", "/api/holds/cancel",` - and the NEW side splits that line
#: and puts the two new routes immediately before `"/api/holds/cancel"`, which is
#: EXACTLY where the patch itself puts them. So the pair equals the patch's own
#: hunk-3 output when applied to the pre-image, and it is usable on the owner's
#: live tuple as it stands today. The two block files are:
JOBS_ROUTES_H3_OLD_FILE = "jobs-routes-h3-old.txt"
JOBS_ROUTES_H3_NEW_FILE = "jobs-routes-h3-new.txt"

#: The line the two guard helpers are inserted in front of. `check()` is
#: defined once in `jarvis_gate.py`; the tool refuses if that is not true in
#: the live file.
GATE_GUARDS_CHECK_ANCHOR = "def check(action: str,"

#: THE THREE 2026-11-03/04 ADDITIONS THE DEPLOY COULD NOT SEE, carried as three
#: literal OLD -> NEW region pairs (measured on a copy of the live folder,
#: 2026-11-04; the numbers are in `.dsh-scratch/PATCH-REPAIR-2026-11-04/REPORT.md`).
#:
#: `e7a461ba9` (2026-11-03 13:09) added new lines to three patches that the live
#: install had already been deployed at 11:49 that morning - the 2026-11-03 field
#: test's own fixes: `cloud_request_cap` for a DeepSeek reply that came back blank
#: (`ollama-direct.patch`, 17 lines), the ordinary-turn cloud-lane decision and its
#: comment (`cloud-say-yes.patch`), and `storage_cleanup` in the gate's
#: `_NO_RULE_FROM_DENIAL` set (`update-in-chat.patch`, one line). A dry run of this
#: tool afterwards reported `HUD DELTAS (221 patch/file delta(s) checked): already
#: present: 221, to insert: none` and planned nothing - the SILENT SKIP DEF-018
#: names, for the second time: two of the three have no table entry at all, so the
#: fallback rule saw their older lines in the live file and called them present,
#: and the third's probes were lines the OLD version also carried.
#:
#: Why a region pair and not the patch's own hunks. `ollama-direct.patch`'s hunk 4
#: is already applied on this PC but a LATER patch rewrote four of its message
#: lines, so "every added line present" is false and its pre-image is gone (0
#: times): the hunk rule would refuse the file. `cloud-say-yes.patch`'s single hunk
#: rewrites a block whose every line a later revision changed, and
#: `update-in-chat.patch`'s hunk pre-image ends at the set's `})`, which the
#: deployed `desktop_update` line now sits in front of. So each is carried as the
#: one measured region that is still missing, taken BYTES FROM A REAL FILE: the
#: NEW side is the patch's own post-image slice at the deployed ref, the OLD side
#: is the same slice as the live file holds it. Each old block appears exactly once
#: and its new block is absent, so a second deploy stages nothing and a
#: half-applied edit refuses rather than duplicating anything.
OLLAMA_DIRECT_CAP_OLD_FILE = "hud-ollama-direct-cap-old.txt"
OLLAMA_DIRECT_CAP_NEW_FILE = "hud-ollama-direct-cap-new.txt"
CLOUD_SAY_YES_LANES_OLD_FILE = "hud-cloud-say-yes-lanes-old.txt"
CLOUD_SAY_YES_LANES_NEW_FILE = "hud-cloud-say-yes-lanes-new.txt"
UPDATE_IN_CHAT_OLD_FILE = "gate-update-in-chat-old.txt"
UPDATE_IN_CHAT_NEW_FILE = "gate-update-in-chat-new.txt"

#: bench.patch (2026-11-04, the self-benchmark's controls screen): the two regions
#: its two hunks insert - the three GET branches (and their handler bodies) in front
#: of the `/api/search` dispatch, and the POST pair in front of the search route
#: tuple. Each OLD block is deliberately the ONE live line the hunk inserts before
#: (it must appear exactly once; a missing or duplicated anchor refuses the file),
#: and each NEW block is the hunk's own 68/38 `+` lines followed by that same line,
#: so the pair is the patch's own hunk with only its context trimmed. Both anchors
#: were measured exactly once in the published base HUD and in a copy of the owner's
#: live HUD, 2026-11-04. See the entry's comment for why this is `regions` and not
#: `hunks` or `anchor`.
BENCH_ROUTES_OLD_FILE = "hud-bench-routes-old.txt"
BENCH_ROUTES_NEW_FILE = "hud-bench-routes-new.txt"
BENCH_RUN_OLD_FILE = "hud-bench-run-old.txt"
BENCH_RUN_NEW_FILE = "hud-bench-run-new.txt"

#: The four 2026-11-04/05 wave-6 patches that write a patched base file, and the
#: `call_notes` risk row that has NO patch of its own at all. All five were measured
#: on a COPY of the owner's live folder, 2026-11-05
#: (`.dsh-scratch/DEPLOY-WAVE-2026-11-04/wave6-run-2026-11-05/DRYRUN-REHEARSAL-CORE.md`
#: sections 5, 6 and 10a; the readings are repeated in each entry's comment below).
#:
#: WHY THEY NEED ENTRIES AT ALL, and it is the DEF-035 shape a third time. Without a
#: table entry `patch_presence` falls back to "at least ONE of the patch's added lines
#: that is absent from its own pre-image is present". Every one of these patches adds a
#: `# ----------` separator line and `_RISK.update({`, and jarvis_hud.py's install
#: block ends with `token_ok=_token_ok, read_body=_read_body))`. Those lines are ALREADY
#: in the live files from unrelated, long-deployed code - 24 occurrences of the
#: separator and one `_RISK.update({` in the live gate, 47 occurrences of the install
#: tail in the live HUD - so one match called all four patches PRESENT. The rehearsal's
#: dry run printed `to insert: none` while `reseal_live_install.py` counted `0/53`,
#: `0/31`, `0/27` and `0/13` applied rows in the same folder, i.e. FOUR features about to
#: ship with their gate/HUD regions missing.
#:
#: Each entry's probes are one line from EVERY `update` block the patch adds (two for
#: github-tools, three each for handsfree and product-check) or from the install block
#: (history-purge), so only a file carrying the whole post-image counts as present.
#: At the 2026-11-05 measurement none of them existed in the live files (0 occurrences
#: each). That stopped being true for github-tools on 2026-11-10, when the patch was
#: EXTENDED in place - see GITHUB_TOOLS_PROBES for the 2026-11-13 measurement and what
#: "one line from every update block" was still missing.
GITHUB_TOOLS_OLD_FILE = "gate-github-tools-old.txt"
GITHUB_TOOLS_NEW_FILE = "gate-github-tools-new.txt"
#: github-tools.patch went through FOUR revisions after the live gate last received it,
#: and the 2026-11-13 defect is DEF-035's shape again inside this one entry: the two
#: probes below were written on 2026-11-05 for the ten-tool block and are in EVERY
#: revision, so a live gate carrying only the OLD block satisfied both of them while 82
#: of the patch's 174 added lines were provably absent (measured on the owner's live
#: `jarvis_gate.py`, 2026-11-13):
#:
#:   * the live gate was 223,701 bytes (the wave-17 0H image) and held the block from
#:     the 2026-11-10-morning revision (the ten tools / six actions). Both probes,
#:     `"github_list": "github_inspect",` and `"github_comment": ("no", "outbound",`,
#:     are rows of THAT block - so `patch_presence` answered PRESENT and this tool
#:     printed `HUD DELTAS (234 patch/file delta(s) checked): already present: 234;
#:     to insert: none`. On that file `action_for_tool("github_open_pr")` returned
#:     `("unclassified_tool", False)`: the card for every new write tool had
#:     `approve_ok:false` and could not be approved at all.
#:   * the patch's own hunk pre-image occurs 0 times on that gate (the OLD block sits
#:     between its context lines), so fixing the probes alone turns a silent skip into
#:     a refusal, never into the insert this entry promises.
#:
#: THE RULE THIS ENTRY NOW FOLLOWS: a probe set must name a line from EVERY generation
#: of the patch, not one per `update` block, because an EXTENDED patch appends its new
#: rows inside a block whose older rows are already on the live file. The ten probes
#: below cover the read additions (github_pr_detail, github_search_run), wave 16B's
#: `github_fix_write`, the 22:30 ruling's writes (`github_open_pr` is the measured
#: one) and the 23:00 issue state, the two local review gates, and a new `_RISK` row -
#: so a gate carrying only the OLD block is ABSENT. GITHUB_TOOLS_OLD_FILE /
#: GITHUB_TOOLS_NEW_FILE then carry the OLD block -> the whole current block, which is
#: the `adapted_hunks` rule in DELTA_TABLE: replace the old block in place, never a
#: second copy. `plan_deltas` also replays the patch's own hunk when the OLD block is
#: absent and the patch's pre-image is still pristine (an install older than the whole
#: patch), so both live shapes are carried and the pristine one is not refused.
GITHUB_TOOLS_PROBES = (
    # --- the original ten-tool block: still the first proof a github block is there
    '    "github_list": "github_inspect",',
    '    "github_comment": ("no", "outbound",',
    # --- the 22:30 Step 2 read addition (a middle insert; the OLD block has neither)
    '    "github_pr_detail": "github_inspect",',
    # --- github_search's own actions (Q3/Q4, 2026-11-11)
    '    "github_search_run": "github_search_run",',
    # --- wave 16B's write stage: the FIRST row the measured live block lacked
    '    "github_fix_write": "github_fix_write",',
    # --- the 22:30 Step 2 carded writes: the measured unclassified tool is here
    '    "github_open_pr": "github_open_pr",',
    # --- the 23:00 issue state: the LAST `_TOOL_ACTIONS` row the patch adds
    '    "github_issue_state": "github_issue_state",',
    # --- one new `_RISK` row from the same writes, and the two review gates at the
    # block's end: `check_records` is the LAST `_RISK` row the patch adds
    '    "github_open_pr": ("no", "outbound",',
    '    "review_changes": ("yes", "local",',
    '    "check_records": ("yes", "local",',
)
HANDSFREE_PROBES = (
    '    "send_text_message": "send_text_message",',
    '    "send_text_message",  # jarvis_handsfree.py acts only on tier "ask"',
    '    "handsfree_enable": ("no", "local",',
)

#: product-check.patch cannot be carried by its own hunk, and the reason is measured
#: rather than preferred: its hunk's three context lines are ONE SPACE short of the real
#: file (`           print(f"  {r['id']} ...")` against live's 12-space copy), so the
#: hunk's pre-image appears 0 times in a copy of the owner's live `jarvis_gate.py`
#: (2026-11-05) and `git apply --check` fails on it there - the patch cannot be replayed
#: by `apply-patches.ps1` either. So the entry is an ANCHOR insert instead: the patch's
#: own 40 added lines go in front of web-search-grant.patch's block header, which is
#: exactly where the stack puts them (both file lines appear exactly once in the live
#: gate and once in the published base). The two-line anchor is deliberate: the bare
#: `# ----------` separator under it is one of the generic lines that false-greened
#: these patches, so it may never be an anchor on its own.
PRODUCT_CHECK_PROBES = (
    '#   The product check\'s gate rows (jarvis_product_check.py, 2026-11-04)',
    '    "product_check": "product_check",',
    '    "product_check",  # jarvis_product_check.py acts only on tier "ask"',
)
PRODUCT_CHECK_ANCHOR = (
    "# --------------------------------------------------------------------------\n"
    "#   Two risk rows for the conversation-scoped web-search approval"
)
HISTORY_PURGE_PROBES = (
    "        import jarvis_history_purge",
    "        print(jarvis_history_purge.install(Handler, origin_ok=_origin_ok,",
    '        print(f"  purge      NOT ON ({type(exc).__name__}) - clearing old '
    'chats by date is off")',
)

#: Distinctive lines of packs-tamper-on-load.patch; all are absent before the
#: patch and present exactly once after it (measured on the live jarvis_skills.py,
#: 2026-11-06).
PACKS_TAMPER_PROBES = (
    "import jarvis_packs as _packs",
    "_pack_check = _packs.verify_pack(name)",
    '_pack_check.get("tampered")',
)

#: skill-scan-wiring.patch (2026-11-09) - the F5 DELIVERY GAP, and the reason it
#: is a table entry rather than "just another patch in the list".
#:
#: Wave 12 (DEF-049 + Gemini's Q3) put the four extra scan checks into
#: `jarvis_skills.vet()` and gave an install a `skills.lock` row, in the
#: PUBLISHED BASE only (`jarvis-backend/jarvis_skills.py`) and in no `.patch`.
#: `jarvis_skills.py` is one of the FIVE patched base files, so `plan_shipped`
#: never copies it and `plan_deltas` is the only door that can carry it. With no
#: entry here a correct wave-12 deploy reports every patch ALREADY PRESENT,
#: copies the shipped hub (which does carry the four checks), and leaves the
#: live `vet()` judging with `_RULES` alone - measured read-only on the owner's
#: folder 2026-11-09: `extra_findings` 0, `skills.lock` 0, `_lock_after_install`
#: 0 in a 2026-11-06 `jarvis_skills.py` of 42,416 B. That is the
#: `cloud-escalate.patch` shape again (DEF-018): green deploy, absent feature.
#:
#: The patch is cut against the LIVE file's own text and its `+` lines are the
#: published base's bytes, so its five hunks replay exactly on the live file and
#: the five regions come out byte-identical to the base. `"hunks": True` is the
#: right shape because the change lands in FOUR disjoint places (a new block in
#: front of `vet()`, one line inside `vet()`, one field in its report, one call
#: in `install()`, the two helpers after `_pin_skill()`, and one call in
#: `uninstall()`) - one anchor insert would put unrelated code in one place.
#: Every probe is a post-image line that appears nowhere in the patch's own
#: pre-image, so a second deploy reports ALREADY PRESENT and a half-applied file
#: is refused rather than duplicated.
SKILL_SCAN_WIRING_PROBES = (
    "EXTRA_CHECKS_VERSION = 1",
    "def _extra_findings(skill) -> list:",
    "    findings += _extra_findings(skill)",
    '"extra_checks": EXTRA_CHECKS_VERSION if _hub_present() else 0,',
    "    _lock_after_install(skill, report)",
    "    _unlock_after_remove(name)",
    "def _lock_after_install(skill, report) -> None:",
)

#: skill-header-nesting.patch (2026-12-15) - the same delivery shape as
#: skill-scan-wiring.patch above, for the same reason: `jarvis_skills.py` is one
#: of the five patched base files, so only a delta can carry a change to it. Its
#: six hunks rewrite `_parse_frontmatter` (only an unindented line names a
#: field; an indented block stays nested data) and the field reads in
#: `parse_skill`, and add the description to what `vet()` scans. The `+` lines are the published base's bytes and the context
#: is the owner's own parser text, which no earlier patch writes. Every probe is
#: a post-image line absent from the patch's pre-image and present once after.
SKILL_HEADER_NESTING_PROBES = (
    '_BLOCK_SCALARS = ("|", "|-", "|+", ">", ">-", ">+")',
    "def _nested(lines: list, depth: int = 0):",
    "            out[key] = _nested(block)",
    '    _text = lambda v: v if isinstance(v, str) else ""',
    "    elif not isinstance(tools, list):",
    '        findings += scan_text(skill.description, "SKILL.md description")',
)

#: `record_call` (jarvis_call_notes.py, the owner's request of 2026-11-04) HAS a `_RISK`
#: row, and jarvis_call_notes.py:207-214 says so: it was added 2026-11-05 by the privacy
#: audit's D8 fix, because without it `risk_for()` fell back to `_UNKNOWN_RISK` and the
#: approval card told the owner the action was "able to leave this PC" - false, the audio
#: never leaves the machine. On the owner's live install that row reaches NOTHING:
#: measured 2026-11-05, the live `jarvis_gate.py` holds 0 occurrences of `record_call`,
#: none of the 177 patches in `$PATCHES` carries it, and the only copy in the repository
#: is `jarvis-backend/jarvis_gate.py` (the published base, which the deploy NEVER copies
#: over live). So the same card would still say the wrong sentence after wave 6.
#:
#: A LITERAL DELTA is the honest carrier, and the tool's own docstring names the class:
#: a fix that lives in the published base files but in NO `.patch` of its own. The block
#: is the base's own text (the 13 comment lines and the row, byte for byte from
#: `jarvis-backend/jarvis_gate.py`), and it is inserted inside the live gate's
#: `_RISK.update({ ... })` block at the end of the file - the live file's own comment
#: there says why rows live at the end, and `_RISK.update` runs at import, before any
#: `check()`, so the gate sees the row exactly as if it sat inside the `_RISK` literal.
#: THE ANCHOR is the first line of the comment above the NEXT row (`revoke_web_search_grant`),
#: so the new comment stays attached to the new row and no existing comment is split.
#: Measured on the live copy: that anchor appears exactly once, and the block and the row
#: appear 0 times (once each in the published base, where the probe makes a fresh install
#: a no-op).
RECORD_CALL_FILE = "gate-record-call.txt"
RECORD_CALL_ANCHOR = (
    '    # The instant stop, under its own action and tier line "auto": no card, and')

#: `desktop_update`'s `_RISK` row (field test 2026-12-25). The row is in the
#: published base and in the repair tool's `unrated-actions`, but the repair tool
#: only runs from `scripts/apply-patches.ps1`, which a deploy-managed install never
#: runs. So the owner's gate had no rating, the update card read "Unclassified
#: action" and Windows Hello was asked. This carries THIS ONE ROW and nothing else:
#: the other missing ratings still go through their own approval card.
DESKTOP_UPDATE_RISK_FILE = "gate-desktop-update-risk.txt"

#: PR 2 (2026-11-06, the owner's next-sprint approval-card work): four pieces
#: landed in the PUBLISHED BASE files and in NO `.patch` of their own, so the
#: deploy's stack walk cannot see them at all - every patch is reported already
#: present and the run finishes clean while the owner's live HUD lacks the whole
#: change. They are literal deltas, extracted from the real files before and after
#: the merge (never retyped):
#:
#:   * `jarvis_hud.py`, the `/api/deny` route: a DENY may carry the owner's own
#:     note saying what to do instead, and it is kept against THAT card before the
#:     gate is told, so the waiting turn reads it with the answer; the reply body
#:     gains `note_kept`/`note_why`. TWO disjoint regions, each an OLD -> NEW
#:     replace pair.
#:   * `jarvis_gate.py`, the card's extra fields: the hidden-byte/padding detector
#:     and the cloud-cost helpers at module level (inserted in front of the
#:     `# Strictness order` comment, where the base has them) and the
#:     `hidden_bytes`/`cost` fields `pending()` attaches to every row (inserted in
#:     front of its own `out.append(d)`). The position is the PR's FINAL one: the
#:     block sits BELOW the `raised` block, because three later stacked patches
#:     (no-expiry-cards, no-deadline-cards and show-card-timer) rewrite the lines
#:     directly above it and each of their hunks ENDS on the "# Why this is being
#:     asked" comment - a block inserted between that comment and the
#:     `expires_in` lines breaks all three when their suites apply them with
#:     `git apply`.
#:
#: Measured read-only on the owner's live folder, 2026-11-06: every old block
#: appears EXACTLY ONCE in the live `jarvis_hud.py` / `jarvis_gate.py` and every
#: post-image probe 0 times. The new block bytes are the published base's own
#: text (PR 2's final revision), so an applied live file matches the base in
#: these regions byte for byte; `backend/test_reconcile_live_backend.py` proves
#: the four entries reproduce PR 2's base files from the pre-PR-2 base, and that
#: a live file which already carries the cards plans nothing.
HUD_DENY_NOTE_OLD_FILE = "hud-deny-note-old.txt"
HUD_DENY_NOTE_NEW_FILE = "hud-deny-note-new.txt"
HUD_DENY_REPLY_OLD_FILE = "hud-deny-reply-old.txt"
HUD_DENY_REPLY_NEW_FILE = "hud-deny-reply-new.txt"
GATE_CARD_HELPERS_FILE = "gate-card-helpers.txt"
GATE_CARD_PENDING_FILE = "gate-card-pending.txt"
#: The exact line the helpers go in front of: the base puts them after
#: `notice_for` and before the strictness-order comment, and the owner's live gate
#: holds that comment line exactly once.
GATE_CARD_HELPERS_ANCHOR = (
    "# Strictness order. A prompt that matches several patterns is judged by the")
#: The line the two `pending()` fields go in front of: the live `pending()` ends
#: with this one append (measured 2026-11-06: exactly once in the live gate).
GATE_CARD_PENDING_ANCHOR = "        out.append(d)"
DENY_NOTE_PROBES = (
    'note_kept, note_why = False, ""',
    'note, note_why = _tc.deny_note(',
)
DENY_REPLY_PROBES = (
    '"note_kept": bool(note_kept),',
    '"note_why": str(note_why or ""),',
)
CARD_HELPERS_PROBES = (
    "def hidden_bytes(text: Any) -> list:",
    "def cloud_cost(action: str, detail: Any) -> Optional[dict]:",
    "PADDING_MIN = 20",
)
CARD_PENDING_PROBES = (
    '_rows = hidden_bytes(card_text(d.get("detail"), d.get("prompt")))',
    'd["hidden_bytes"] = _rows[:MAX_HIDDEN_ROWS]',
    '_cost = cloud_cost(d.get("action", ""), d.get("detail"))',
)

#: activity-turn-guard.patch (2026-11-06, PR #1198) - the last core patch,
#: immediately before `plugin-loader.patch` in `$PATCHES`. A finished chat turn
#: could leave the event bus saying Atlas is still "thinking": the answer path's
#: own `finally` is never reached when a quick answer returns early or a raise
#: happens while the lane is being chosen, so the benchmark refused with "Atlas
#: is answering" for over four hours until the backend was restarted. SIX hunks,
#: all in `jarvis_hud.py`: the `_activity_*` helpers, the /api/status payload
#: fields, the one `do_POST` wrapper every /api/chat request passes through, the
#: local stream lambda, the cloud relay's chunk loop and the boot reset. FOUR of
#: the hunks read lines only the owner's own file holds (no earlier patch writes
#: them), so a single anchor insert cannot express it - `"hunks": True` replays
#: the patch's own six hunks in file order. The probes are one post-image line
#: from EACH hunk, so only a file carrying the whole patch counts as present and
#: a partly applied file is finished hunk by hunk, never replaced twice; none of
#: them exists in the patch's pre-image and none was in the owner's live HUD
#: (measured read-only, 2026-11-06: all six pre-image blocks exactly once, all
#: six probes 0 times).
ACTIVITY_TURN_GUARD_PROBES = (
    "def _activity_status() -> dict:",
    '"activity": str(_activity_status().get("state") or ""),',
    '"""Run one POST. A /api/chat turn cannot leave "thinking" behind.',
    "_activity_touch(),",
    "activity-turn-guard.patch (2026-11-06): bytes are",
    "_ev.reset_activity()",
)

#: auto-learn.patch (2026-11-09, wave 13) - the fault banner's two dispatch lines and
#: the intake read that hides the cards a fault parked. THE MEASURED DEFECT: wave 13
#: grew the patch 23,159 -> 25,589 B, but the live HUD/extract were the OLD post-image
#: and the patch had no entry here, so the fallback rule saw 129 of its 144 distinctive
#: HUD lines and answered ALREADY_PRESENT - the run finished clean and never carried the
#: missing hunks (measured read-only: the live HUD holds 0 `/api/memory/fault` matches
#: and both routes 404'd).
#:
#: `hunks: True` is WRONG for this patch, and it is measured rather than preferred:
#: hunk 8's six-line pre-image still appears exactly once after the already-live
#: dispatch block, so replaying the hunks inserts a SECOND copy in front of the old one
#: (bench.patch's comment records the same failure, 2026-11-04). The five region pairs
#: are the gate-touches shape: each OLD block is the live pre-wave-13 text (exactly
#: once, measured 2026-11-09) and each NEW block is the patch's own `+` lines at
#: `32ba251d9`. The EOF hunk is the one exception to "the patch's own bytes": its first
#: 85 added lines are already live and only its last 16 (`_intake_fault_visible`) are
#: missing, so that pair keeps the live last two lines and appends those 16.
AUTOLEARN_HUD_GET_OLD_FILE = "auto-learn-hud-get-old.txt"
AUTOLEARN_HUD_GET_NEW_FILE = "auto-learn-hud-get-new.txt"
AUTOLEARN_HUD_POST_OLD_FILE = "auto-learn-hud-post-old.txt"
AUTOLEARN_HUD_POST_NEW_FILE = "auto-learn-hud-post-new.txt"
AUTOLEARN_HUD_POSTCALL_OLD_FILE = "auto-learn-hud-postcall-old.txt"
AUTOLEARN_HUD_POSTCALL_NEW_FILE = "auto-learn-hud-postcall-new.txt"
AUTOLEARN_EXTRACT_INTAKE_OLD_FILE = "auto-learn-extract-intake-old.txt"
AUTOLEARN_EXTRACT_INTAKE_NEW_FILE = "auto-learn-extract-intake-new.txt"
AUTOLEARN_EXTRACT_EOF_OLD_FILE = "auto-learn-extract-eof-old.txt"
AUTOLEARN_EXTRACT_EOF_NEW_FILE = "auto-learn-extract-eof-new.txt"

#: local-model-guard.patch (2026-11-18, #1378) - A LOCAL TURN MUST BE ANSWERABLE.
#: ONE hunk in `jarvis_hud.py` rewrites the split `use_tools` assignment so a local
#: turn whose SAVED model cannot run on its lane (`decision.inject_memory`, the
#: router's own fallback) still answers through the agent loop instead of falling to
#: the plain relay below - and that relay resolves a lane name it does not know
#: through `jarvis_chatbot_api.lane_service()`, where an unknown name can map to a
#: CLOUD provider, so this is a privacy line and not a nicety.
#:
#: WHY HUNK 1 IS ADAPTED AND NOT REPLAYED. The patch was cut against a tree that
#: carries `cloud-honesty.patch`: the last two lines of its seven-line pre-image are
#: that patch's crisis block. The owner's live HUD does not hold that block - measured
#: read-only on 2026-11-18: `if _crisis_turn and lane != local_model` appears 0 times,
#: while cloud-honesty's three hunk pre-images each appear once and its post-images 0
#: times - and neither does the published base. So `"hunks": True` alone refuses hunk
#: 1 there ("pre-image block appears 0 time(s)"), which is the measured blocker this
#: entry removes. It is carried as `adapted_hunks` instead: the three lines BOTH
#: shapes really hold (the `_agent_ok = False` line and the split `use_tools`
#: assignment - exactly the block cloud-honesty's own hunk 2 edits) are replaced IN
#: PLACE by those two context lines with the patch's 14 comment lines and its
#: rewritten assignment between them. The OLD block is a subset of the patch's own
#: pre-image, so the pair is right for the live shape AND the stack shape; on a file
#: that really holds the pristine pre-image the rule's own fallback replays the
#: patch's bytes.
#:
#: SAFE ON BOTH STATES, and the probes are what decide: a file already carrying the
#: guard holds both post-image probes, so a second deploy is ALREADY_PRESENT and
#: stages nothing (the OLD block is gone by then, so the replace can never fire
#: again); an unpatched file is provably ABSENT and the replace lands the block
#: exactly once; a file edited into any third shape matches neither the OLD block
#: nor the patch's pre-image and is refused, never guessed at.
LOCAL_MODEL_GUARD_OLD_FILE = "local-model-guard-old.txt"
LOCAL_MODEL_GUARD_NEW_FILE = "local-model-guard-new.txt"
LOCAL_MODEL_GUARD_PROBES = (
    "local-model-guard.patch (2026-11-18): a local turn whose SAVED model",
    "use_tools = ((lane == local_model or decision.inject_memory)",
)

#: cloud-honesty.patch (2026-10-28, #937) - THE CRISIS-ROUTE REBINDING AND THE
#: HONEST POSTSCRIPT, and the one patch this PC has been running without since the
#: day it merged. THE MEASURED SILENT MISS (read-only, 2026-11-18): all three of
#: its hunk pre-images appear EXACTLY ONCE in the owner's live `jarvis_hud.py`,
#: all three post-images 0 times, and the live file matches 3 of its 87 added
#: lines - the three are bare `#` comment lines that occur in every Python file.
#: With no entry here, the fallback rule finds four of its added lines in OTHER
#: code (`route_header["lane"] = lane`, `if is_cloud:`, `messages = body.get(...)`,
#: `payload = _build_payload(lane)`) and answers ALREADY_PRESENT, so every deploy
#: since 2026-10-28 skipped the whole patch without a word. The patch's three
#: hunks:
#:   1. the /api/chat wellbeing check asks `jarvis_wellbeing.crisis_in_turn` (the
#:      NEWEST USER MESSAGE, whatever its provenance) instead of testing
#:      `messages[-1]` itself, so the calm panel and the help line agree;
#:   2. a crisis turn that was picked onto a CLOUD lane is answered HERE instead:
#:      `lane = local_model`, `route_header["cloud_refused"] = "crisis"`, the
#:      reason says so, the cloud-shaped payload is rebuilt as a local one and the
#:      agent loop runs (`use_tools = True`). 40 added lines after the `use_tools`
#:      assignment - the SAME region local-model-guard.patch rewrites, which is
#:      why this hunk is adapted below;
#:   3. the cloud stream's tail gains the local answer's honesty lines
#:      (`jarvis_agent.cloud_postscript`, through `CloudAnswer.close(tail=...)`).
#:
#: WHY HUNK 2 IS ADAPTED. Its own six-line pre-image includes the split
#: `use_tools` assignment that local-model-guard.patch (#1378) rewrites, and the
#: owner's PC gets #1378's deploy first. The pair below inserts the 40 added lines
#: after the ONE line both shapes share (`and _agent_ok)`), keeping the two
#: degrade-loop comment lines after them as the closing boundary - so it is the
#: right insertion point on the live HUD BEFORE #1378's deploy (the measured
#: state), AFTER it, and on a file that still holds the patch's own pre-image.
#: `git apply` is the oracle: the suite proves the staged bytes are exactly what
#: the real patch makes of both shapes. Hunks 1 and 3 replay their own pre-images,
#: each of which appears exactly once in the live HUD.
#:
#: SAFE ON ALL THREE STATES: the three probes (one per region) make an applied
#: file ALREADY_PRESENT with nothing staged; an absent file gets each hunk exactly
#: once; a duplicated, half-applied or differently edited file is refused, never
#: guessed at.
CLOUD_HONESTY_H2_OLD_FILE = "cloud-honesty-h2-old.txt"
CLOUD_HONESTY_H2_NEW_FILE = "cloud-honesty-h2-new.txt"
CLOUD_HONESTY_H2_PROBES = (
    "if _crisis_turn and lane != local_model and _agent_ok:",
    'route_header["cloud_refused"] = "crisis"',
)
CLOUD_HONESTY_PROBES = (
    "_crisis_turn = bool(jarvis_wellbeing.crisis_in_turn(messages))",
    'route_header["cloud_refused"] = "crisis"',
    "line for _kind, line in _cg_agent.cloud_postscript(",
)

#: The data-driven HUD-delta table. Each entry says, for one patch and one patched file:
#:   probes: distinctive post-image lines; ALL must be in the live file to count as present
#:   or_probes: a second set that proves presence when a LATER patch in the stack
#:           has rewritten this patch's own text (no-expiry's regions, rewritten
#:           by no-deadline). ALL of them must be present too; used only where
#:           that later patch's hunks were cut against this patch's output.
#:   anchor: the exact line the patch's added lines are inserted BEFORE (must appear once)
#:   file:   a literal block (a fix with no `.patch`), inserted at `anchor`
#:   replace_file: a literal block that REPLACES the named old block (must appear once)
#:   hunks:  True = carry the patch's OWN hunks (a patch that changes several
#:           disjoint regions of one file); each hunk's pre-image block is
#:           replaced by its post-image block, in file order.
#:   adapted_hunks: with `hunks`, {index: {file, replace_file, probes}} for a hunk
#:           the patch cannot replay because the live file holds a different
#:           block; that pair replaces the patch's own two blocks for the hunk.
#: A patch touching a patched file that is absent and has no entry here is refused, not
#: guessed. Adding a new HUD patch is one small entry, not new code.
DELTA_TABLE = {
    # schedule-upcoming.patch: GET /api/schedule/upcoming, the phone's "Coming
    # up". Found missing on the owner's PC on 2026-12-27: with no entry here,
    # one common added line was enough to call the patch already present.
    "schedule-upcoming.patch": {
        "jarvis_hud.py": {
            "probes": ('"/api/schedule/upcoming"',
                       "jarvis_schedule_upcoming.handle_get("),
            "hunks": True,
        },
    },
    "app-control.patch": {
        "jarvis_hud.py": {
            "probes": ('"/api/app-control/run"', '"/api/app-control/step"'),
            "anchor": APP_CONTROL_ANCHOR,
        },
    },
    "setup.patch": {
        "jarvis_hud.py": {
            "probes": ("/api/setup", "jarvis_setup.install("),
            "anchor": PLUGIN_LOADER_MARKER,
        },
    },
    "plugin-loader.patch": {
        "jarvis_hud.py": {
            "probes": ("plugin-loader.patch (this branch)", "jarvis_plugins.install("),
            "anchor": BEFORE_SOCKET,
        },
    },
    # secret-handoff.patch (2026-10-26): the owner-secret hand-off card.
    # The engine and the host layer are SHIPPED modules (copied in whole); this
    # patch's ONE HUD hunk installs the host layer's routes at the end of the
    # install chain, immediately before the loader block. The anchor is the
    # loader's first line, not the socket line: in the fully deployed live HUD
    # the loader block sits between setup.patch's block and the socket line, so
    # the patch's own pre-image is no longer contiguous there - anchoring on
    # the loader marker is what makes a re-deploy insert the block in exactly
    # the place apply-patches.ps1 puts it. `hunks` is deliberately NOT set: the
    # patch is one insertion, and a hunk's whole pre-image would not match the
    # already-loaded live file. The probes are the block's own first line and
    # its install call, so a second deployment is reported ALREADY_PRESENT.
    "secret-handoff.patch": {
        "jarvis_hud.py": {
            "probes": ("secret-handoff.patch (2026-10-26)",
                       "jarvis_secret_handoff_wiring.install(Handler"),
            "anchor": PLUGIN_LOADER_MARKER,
        },
    },
    # The HUD fixes that no .patch carries: literal, and a REPLACE entry's old
    # block must appear in the live file exactly once (a half-applied deploy is
    # refused, never guessed at).
    "hud-status-cache.patch": {
        "jarvis_hud.py": {
            "probes": ("_status_poller_daemon", "_STATUS_POLL_SECONDS"),
            "anchor": STATUS_CACHE_ANCHOR,
            "file": STATUS_CACHE_FILE,
        },
    },
    "hud-status-poll-start.patch": {
        "jarvis_hud.py": {
            "probes": ("    _status_start_poller()",),
            "anchor": STATUS_START_ANCHOR,
            "file": STATUS_START_FILE,
        },
    },
    "hud-reasoning-fallback.patch": {
        "jarvis_hud.py": {
            "probes": ("CloudAnswer", "reasoning-fallback"),
            "file": REASONING_NEW_FILE,
            "replace_file": REASONING_OLD_FILE,
        },
    },
    # DEF-002's route half: the base's cached route REPLACES the live inline one.
    # Probes are two post-image lines that only the new route contains, so an
    # inline live route cannot be mistaken for present.
    "hud-status-route.patch": {
        "jarvis_hud.py": {
            "probes": ("if force or not _STATUS_CACHE:",
                       "force = (parse_qs(urlparse(self.path).query)"),
            "file": STATUS_ROUTE_NEW_FILE,
            "replace_file": STATUS_ROUTE_OLD_FILE,
        },
    },
    # A4 (2026-10-23): the two session safety latches, read-only, on the cached
    # route the entry above leaves behind. CHAINED on purpose and ordered after
    # it: a fresh live folder gets the route replace then this; a folder that
    # already carries the cached route (this PC) gets the latch fields added.
    # The probes are the two post-image keys, so a half-applied route can never
    # be mistaken for a complete one, and the old block must appear exactly once.
    "hud-status-latches.patch": {
        "jarvis_hud.py": {
            "probes": ('"taint_latched"', '"rush_latched"'),
            "file": STATUS_LATCHES_NEW_FILE,
            "replace_file": STATUS_LATCHES_OLD_FILE,
        },
    },
    # D12 (2026-10-23): the 0.20 s loopback CONNECT cap #752 added to the
    # published base HUD. NO patch carries it, and until now no DELTA_TABLE
    # entry did either - `jarvis-backend/jarvis_hud.py` had the fix while the
    # owner's live `_http_json`/`_reachable` were still the old pair that waits
    # the full 1.5 s HTTP timeout on a dead local port. This literal delta
    # REPLACES the live pair with the base's helpers + wrapped functions; it is
    # ordered AFTER A4's entries so the chain stays one path. The probes are two
    # post-image names ONLY the new block contains; the OLD block must appear
    # exactly once, or a half-applied or differently-edited live file is refused
    # rather than guessed at.
    "hud-loopback-connect.patch": {
        "jarvis_hud.py": {
            "probes": ("_LOOPBACK_CONNECT_S", "def _loopback_connect_ok("),
            "file": LOOPBACK_NEW_FILE,
            "replace_file": LOOPBACK_OLD_FILE,
        },
    },
    # 2026-11-16 (`taint-latch-2`): the owner's own remembered facts are NOT
    # outside text. The base HUD stopped latching memory, and stopped handing
    # `run_local_turn` the server's own recalled-facts system turn. NO `.patch`
    # carries either change (the code predates the base snapshot), so the owner's
    # live HUD gets them through these four literal entries. Order: the latch
    # block, the `server_block` marker, the helper, the call site. Probes are
    # post-image lines only the NEW side holds, so a second deploy reports
    # ALREADY and a half-applied live file is refused (old block not exactly
    # once), never guessed at.
    "hud-memory-latch.patch": {
        "jarvis_hud.py": {
            "probes": ("server_block = recalled",
                       "because that latch is one boolean with a label no consumer"),
            "file": HUD_MEMORY_LATCH_NEW_FILE,
            "replace_file": HUD_MEMORY_LATCH_OLD_FILE,
        },
    },
    "hud-memory-server-block.patch": {
        "jarvis_hud.py": {
            "probes": ("server_block = None",),
            "anchor": HUD_MEMORY_ATTACH_ANCHOR,
            "file": HUD_MEMORY_SERVER_BLOCK_FILE,
        },
    },
    "hud-request-for-agent.patch": {
        "jarvis_hud.py": {
            "probes": ("def _request_for_agent(payload: dict, server_block) -> dict:",
                       "the block is not in this payload"),
            "anchor": HUD_REQUEST_FOR_AGENT_ANCHOR,
            "file": HUD_REQUEST_FOR_AGENT_FILE,
        },
    },
    "hud-agent-request.patch": {
        "jarvis_hud.py": {
            "probes": ("request=_request_for_agent(payload, server_block),",),
            "file": HUD_AGENT_REQUEST_NEW_FILE,
            "replace_file": HUD_AGENT_REQUEST_OLD_FILE,
        },
    },
    # Review ruling 8.2 (PR #680): the guard change is carried to the live
    # jarvis_gate.py as four literal deltas, ONE PER DISJOINT REGION - the
    # hashlib import, the two guard helpers before check(), the dedup ask
    # branch, and the `replaces` flag pending() puts on every waiting row.
    # EACH has two distinctive post-image probes, so a half-applied live
    # file can never be mistaken for a complete one; every old block must
    # appear exactly once in the live file or the deploy is refused.
    "gate-guards-import.patch": {
        "jarvis_gate.py": {
            "probes": ("import hashlib",),
            "file": GATE_GUARDS_IMPORT_NEW_FILE,
            "replace_file": GATE_GUARDS_IMPORT_OLD_FILE,
        },
    },
    "gate-guards-helpers.patch": {
        "jarvis_gate.py": {
            "probes": ("def _pending_target(", "def _pending_card_id("),
            "anchor": GATE_GUARDS_CHECK_ANCHOR,
            "file": GATE_GUARDS_HELPERS_NEW_FILE,
        },
    },
    "gate-guards-dedup.patch": {
        "jarvis_gate.py": {
            "probes": ("_pending_card_id(c, action, detail, prompt)",
                       "BEGIN IMMEDIATE"),
            "file": GATE_GUARDS_DEDUP_NEW_FILE,
            "replace_file": GATE_GUARDS_DEDUP_OLD_FILE,
        },
    },
    "gate-guards-replaces.patch": {
        "jarvis_gate.py": {
            "probes": ('d["replaces"] = replaces_for(',),
            "file": GATE_GUARDS_REPLACES_NEW_FILE,
            "replace_file": GATE_GUARDS_REPLACES_OLD_FILE,
        },
    },
    # F-680-2 (2026-10-21 pre-merge audit): the long-detail dedupe fix as THREE
    # literal deltas over the POST-#688 gate the four guard entries above leave
    # behind. Order matters: the old blocks exist only after those entries have
    # been applied to the staged text, so these sit after them in this dict.
    # EACH carries post-image probes, so a second deploy sees them as ALREADY
    # and a half-applied gate is refused (old block not exactly once), never
    # guessed at.
    # `no-deadline-cards.patch` (deployed after these three) rewrites the two
    # lines these entries used to probe: its hunk 12 rewrites `_pending_card_id`'s
    # SELECT (adding `action, waited_until`) and its hunk 9 adds the
    # `waited_until` column to the INSERT. A probe must be a line LATER patches
    # leave alone, or the first clean dry run after this deploy would call these
    # already-deployed entries absent and refuse. The probes below are the
    # digest's own lines, and survive every later patch: the row's digest read,
    # and the digest computed for the INSERT. Measured on the staged gate with
    # no-deadline-cards.patch applied, 2026-10-30.
    "gate-digest-init.patch": {
        "jarvis_gate.py": {
            "probes": ("ADD COLUMN target_digest TEXT",),
            "file": GATE_DIGEST_INIT_NEW_FILE,
            "replace_file": GATE_DIGEST_INIT_OLD_FILE,
        },
    },
    "gate-digest-pending.patch": {
        "jarvis_gate.py": {
            "probes": ('stored_digest = row["target_digest"]',
                       "if stored_digest:"),
            "file": GATE_DIGEST_PENDING_NEW_FILE,
            "replace_file": GATE_DIGEST_PENDING_OLD_FILE,
        },
    },
    "gate-digest-insert.patch": {
        "jarvis_gate.py": {
            "probes": ("target_digest = _pending_target(action, detail, prompt)",),
            "file": GATE_DIGEST_INSERT_NEW_FILE,
            "replace_file": GATE_DIGEST_INSERT_OLD_FILE,
        },
    },
    # The extended two-press set (#688) and review ruling 8.1's three accurate
    # labels, carried to the live gate in the SAME PR that changes it (Ruling
    # 8.2's standing rule). TWO literal deltas over what the entries above leave
    # behind: the guard entries are already present on this PC, so the digest
    # entries rewrite the old four-action text, and these two then bring the
    # live gate to the published text - the ten-action set, the kind/heading/
    # note payload and the digest-aware dedupe function in one helpers block.
    # OLD blocks were taken from `9cfe49920`'s carried blocks (what the #687
    # deploy wrote) with the digest function substituted, i.e. exactly the
    # staged text at this point in the order; NEW blocks are the published
    # gate's own text. Post-image probes make a second deploy ALREADY_PRESENT.
    "gate-final-helpers.patch": {
        "jarvis_gate.py": {
            "probes": ("_REPLACES_KINDS = {",
                       "def replaces_kind_for(action, detail=None):"),
            "file": GATE_FINAL_HELPERS_NEW_FILE,
            "replace_file": GATE_FINAL_HELPERS_OLD_FILE,
        },
    },
    "gate-final-pending.patch": {
        "jarvis_gate.py": {
            "probes": ('d["replaces_kind"] = _kinds.get("kind")',
                       'd["replaces_note"] = _kinds.get("note", "")'),
            "file": GATE_FINAL_PENDING_NEW_FILE,
            "replace_file": GATE_FINAL_PENDING_OLD_FILE,
        },
    },
    # RETIRED 2026-11-26: the entries for `no-expiry-cards.patch` and
    # `no-deadline-cards.patch` lived here. Their content - the whole
    # 2026-10-28 request-bounding machinery - is now the published base's
    # (`jarvis-backend/jarvis_gate.py`), and the patches left `$PATCHES`, so no
    # deploy plans them and a per-patch delta for them could only fire on a
    # name nothing asks for. The region tables above (`NOEXPIRY_REGIONS`,
    # `NODEADLINE_*`) are kept with their own notes as the record of what those
    # entries carried; nothing reads them through DELTA_TABLE any more.
    # PWA Slice 3a (2026-10-23): the browser's own files, as TWO literal
    # inserts - the whitelist table + its handler in front of the class, and
    # the three-line dispatch branch in front of the page route. Neither
    # replaces anything, so a second deploy sees the probes and stages
    # nothing; each anchor must appear exactly once in the live HUD (the
    # read-only dry run says they do) and a missing/duplicate one is refused,
    # never guessed.
    "hud-static-assets.patch": {
        "jarvis_hud.py": {
            "probes": ("def _serve_static(", "STATIC_ASSETS = {"),
            "anchor": HUD_STATIC_ASSETS_ANCHOR,
            "file": HUD_STATIC_ASSETS_FILE,
        },
    },
    "hud-static-route.patch": {
        "jarvis_hud.py": {
            "probes": ("if path in STATIC_ASSETS:",),
            "anchor": HUD_STATIC_ROUTE_ANCHOR,
            "file": HUD_STATIC_ROUTE_FILE,
        },
    },
    # private-chat.patch (2026-10-25, the architect's H10 ruling; merged in #836).
    # The one patch since no-expiry-cards.patch that changes `jarvis_hud.py` in
    # MANY disjoint places - 13 hunks: the private flag at the top of the turn
    # and the device sighting hold, the tool list and budget, `answer_turn`'s
    # `private=` argument, the route header (twice), the speed/route-audit/
    # feedback/sources writers, the agent's `gate_check`, the chat-log call, the
    # `_CHAT_CLIENT_FIELDS` tuple, and the helper functions plus `_temporary_chat`.
    # One anchor insert cannot carry that, so the entry says `"hunks": True` and
    # the patch's own hunks are the regions (plan_deltas replaces each pre-image
    # block with its post-image block, in file order). The probes are post-image
    # lines from several different regions, so only a FULLY applied file counts
    # as present; each hunk's own added lines let a partially deployed file
    # finish without replacing a region twice. A hunk whose pre-image block is
    # missing or not exactly once refuses the whole file rather than guessing.
    # Measured read-only on 2026-10-26: all 13 pre-image blocks appear exactly
    # once in the owner's live `jarvis_hud.py`, and once in the published base.
    "private-chat.patch": {
        "jarvis_hud.py": {
            "probes": (
                "_private = _private_chat(body)",
                "_private_turn(cfg, body)",
                'route_header["private"] = True',
                'def _private_gate(action, detail, prompt=""):',
                '_persist_ok("route_audit", body)',
                '_CHAT_CLIENT_FIELDS = ("provenance", "conversation_id", "device", '
                '"interrupted", "temporary", "private", "live", "screen")',
            ),
            "hunks": True,
        },
    },
    # cloud-escalate.patch (2026-10-27, #896): the standing cloud switch, the honest
    # lane list, and the `auto=`/`fallback=` CloudAnswer. THREE hunks in disjoint
    # regions, so `"hunks": True`: each pre-image block is replaced by its post-image
    # block, in file order, and a pre-image that is missing or not exactly once
    # refuses the whole file. This entry is also the fix for the measured silent skip
    # (2026-10-28): without it the loose "any added line is present" rule matched
    # `_says = _api.CloudAnswer(` and `def _lane_names() -> list:` - two lines that
    # are on the patch's ADDED side and already in the old file - so a live HUD with
    # none of the three hunks was reported ALREADY_PRESENT. The probes are one
    # post-image line from each region and none of them exists in the published base
    # or in the pre-image, so only a file that really carries all three regions counts
    # as present; a half-applied file finishing the job is left to the per-hunk check.
    # Region 1's probe is a line of its own COMMENT block on purpose:
    # f01-manual-lane-gate.patch rewrites the `owner_said_yes=(` code line below it (a
    # manual pick counts as the owner's yes), so that code line is GONE once F-01 is
    # deployed, while the comment above it survives both patches. A probe on the code
    # line would make a fully deployed pair look like a missing cloud-escalate and
    # re-refuse it on the second run.
    # Measured read-only against the published base: all three pre-image blocks appear
    # exactly once (`backend/test_reconcile_live_backend.py` proves the chain and that
    # applying the entry's hunks reproduces the patch byte for byte).
    "cloud-escalate.patch": {
        "jarvis_hud.py": {
            "probes": (
                "# `cloud_yes` while the PC's escalation box is on",
                'auto=bool(getattr(decision, "auto", False)),',
                "return list(jarvis_presets.cloud_lanes())",
            ),
            "hunks": True,
        },
    },
    # f01-manual-lane-gate.patch (2026-10-27, #896, F-01): BOTH lane paths go through
    # the one jarvis_router.choose() call, a manual pick stands in for the owner's yes,
    # and `_manual_lane()` is the rule. FIVE hunks in disjoint regions, so
    # `"hunks": True`. Its hunk 2 and 3 pre-images are cloud-escalate's POST-image
    # bytes, so the order in $PATCHES matters and apply-patches.ps1 already puts
    # cloud-escalate directly before it (its comment says the test suite asserts that
    # order); the tool walks the same list in order, so it sees the same staged text.
    # The probes are one post-image line from four of the five regions, so only a file
    # that carries the gate really counts as present.
    "f01-manual-lane-gate.patch": {
        "jarvis_hud.py": {
            "probes": (
                'manual_pick = not body.get("auto", True)',
                "or manual_pick),",
                'decision = _manual_decision(body.get("lane") or local_model,',
                "def _manual_lane(decide, chosen, local_model: str, lanes=None):",
                "# f01-manual-lane-gate.patch: a manual pick IS the owner's yes",
            ),
            "hunks": True,
        },
    },
    # reminder-actions.patch (2026-10-27, #894): the gate's `schedule_action` tier
    # entry and the reason-dict row that says what the card does. TWO insertions in
    # disjoint regions of `jarvis_gate.py` (the frozenset of actions with no rule from
    # a denial, and `_ACTION_REASONS`), so `"hunks": True` - one anchor insert cannot
    # express two places. The rest of the patch is `jarvis_schedule.py`, a SHIPPED
    # module that deploy step 1 copies in whole, so only the gate half is a delta.
    # Both pre-image blocks appear exactly once in the published base gate.
    "reminder-actions.patch": {
        "jarvis_gate.py": {
            "probes": (
                '    "schedule_action",        # jarvis_schedule.py acts only on tier '
                '"ask" (reminder-actions.patch)',
                '"schedule_action": ("yes", "local", "does the one thing a reminder '
                'you set asked for',
            ),
            "hunks": True,
        },
    },
    # update-in-chat.patch (2026-10-26): `desktop_update` is added to the gate's
    # `_NO_RULE_FROM_DENIAL` set, so a "no" on the update card answers that one card
    # and never becomes a standing rule. It used to be carried as the patch's own
    # hunk, and that is what silently skipped the 2026-11-03 addition: the hunk's
    # pre-image ends at the set's closing `})`, and once `desktop_update` was in
    # place on this PC that block was gone (0 times) while the OLD probe line -
    # `"desktop_update",` - was still there, so every later deploy said ALREADY
    # PRESENT and `storage_cleanup` never arrived (measured 2026-11-04: 1 of 2
    # lines). It is carried as one region pair instead, and the probe is the NEW
    # line, so only a gate that really holds both rows counts as present.
    "update-in-chat.patch": {
        "jarvis_gate.py": {
            "probes": (
                '"storage_cleanup",  # jarvis_storage_health.py',
                '"desktop_update",  # jarvis_quick.py',
            ),
            "regions": (
                {"file": UPDATE_IN_CHAT_NEW_FILE,
                 "replace_file": UPDATE_IN_CHAT_OLD_FILE,
                 "probes": ('"storage_cleanup",  # jarvis_storage_health.py',)},
            ),
        },
    },
    # ollama-direct.patch (2026-11-03, `e7a461ba9`): the blank-cloud-answer fix -
    # a lane measured as reasoning-inside is sent the cap `money_check()` priced,
    # not the relay's 2048 default that the thinking alone could spend. ONE region
    # inside `_completions_url`'s `if _state.get("url"):`; the rest of the patch is
    # already on this PC and its hunk 4 has been rewritten since (see the block
    # comment above the three file constants). 17 added lines, measured 38/52
    # before and 52/52 after.
    "ollama-direct.patch": {
        "jarvis_hud.py": {
            "probes": (
                'body["max_tokens"] = _api.cloud_request_cap(',
                '_state, int(body.get("max_tokens") or 0))',
            ),
            "regions": (
                {"file": OLLAMA_DIRECT_CAP_NEW_FILE,
                 "replace_file": OLLAMA_DIRECT_CAP_OLD_FILE,
                 "probes": ('body["max_tokens"] = _api.cloud_request_cap(',)},
            ),
        },
    },
    # cloud-say-yes.patch (2026-11-03, `e7a461ba9`): an ORDINARY turn with no
    # project active keeps its cloud lanes, and only an ACTIVE project that is not
    # Shareable zeroes them - the 2026-11-03 field test found every ordinary turn
    # answering gate "unavailable". The expression and the comment above it are the
    # missing region; everything after it (the `owner_said_yes=` line) has been
    # rewritten by `f01-manual-lane-gate.patch` on this PC, which is why the pair
    # stops at `has_image=`. Measured 21/36 before and 36/36 after.
    "cloud-say-yes.patch": {
        "jarvis_hud.py": {
            "probes": (
                "# 2026-11-03 (the owner's decision, after the field test): an",
                "lanes=[] if jarvis_side_memory else (lambda m: ([] if (not "
                'hasattr(m, "active_project_id")',
            ),
            "regions": (
                {"file": CLOUD_SAY_YES_LANES_NEW_FILE,
                 "replace_file": CLOUD_SAY_YES_LANES_OLD_FILE,
                 "probes": ("lanes=[] if jarvis_side_memory else (lambda m: ([] if "
                            '(not hasattr(m, "active_project_id")',)},
            ),
        },
    },
    # briefing.patch (2026-10-27): the morning briefing. FIVE HUD hunks in disjoint
    # regions (the three /api/briefing routes, the sleep card's "not now" write,
    # the conversation note and the tools_ran record) plus ONE gate hunk (the
    # `schedule_repeat` risk line gains the briefing words), so each file is
    # carried as its own hunks entry. Every pre-image block must appear exactly
    # once in the live file, or the whole file is refused rather than guessed at.
    "briefing.patch": {
        "jarvis_hud.py": {
            "probes": (
                'if path == "/api/briefing":',
                'if route == "/api/briefing/now":',
                'if route == "/api/briefing/senders":',
                "jarvis_backoff.note_conversation()",
                '"tools_ran": list(getattr(_quick, "read", None) or [])',
            ),
            "hunks": True,
        },
        "jarvis_gate.py": {
            # The LIVE gate is newer than this patch's pre-image: its
            # `schedule_repeat` row already names the morning briefing ("sets up a
            # morning briefing, which reads your calendar and email..."), which is
            # the whole intent of this one-line hunk. Probing the live wording
            # makes a re-deploy report it ALREADY_PRESENT instead of refusing; a
            # fresh base would still refuse, and that is the honest answer (the
            # hunk's own pre-image is not what the owner's file holds).
            "probes": ("sets up a morning briefing, which reads your calendar",),
        },
    },
    # learning-extract-reason.patch (2026-10-28, DEF-017): the extractor records
    # WHY its last local-model call failed (closed-world: kind, status, seconds,
    # done_reason - never a prompt and never an answer) and asks a hybrid
    # reasoning model to ANSWER with `think: false` so a 200 with an empty
    # `response` cannot be read as a good answer. Several hunks in
    # jarvis_extract.py, so `"hunks": True`; the probes are post-image lines from
    # different regions, so only a fully applied file counts as present.
    "learning-extract-reason.patch": {
        "jarvis_extract.py": {
            "probes": (
                "def local_llm_failure() -> Optional[dict]:",
                "LAST_LLM_FAILURE = reason",
                '"think": False',
            ),
            "hunks": True,
        },
    },
    # model-recommendations.patch (2026-10-28): the model/preset advisor's ONE
    # install block, on the owner's own lines immediately before the main socket
    # call (the same shape as picture-card.patch). The module itself is a SHIPPED
    # module carried by deploy step 1; this hunk only wires its five routes into
    # the HUD. ONE hunk with a one-line pre-image ("Before the main socket..."),
    # which must appear exactly once in the live HUD or the file is refused; the
    # probes are post-image lines from the block, so a second deploy sees them
    # and skips it instead of inserting twice.
    "model-recommendations.patch": {
        "jarvis_hud.py": {
            "probes": (
                "# model-recommendations.patch (2026-10-28",
                "jarvis_model_recommendations.install(Handler, origin_ok=_origin_ok,",
                "models     NOT ON",
            ),
            "hunks": True,
        },
    },
    # unknown-risk-approvable.patch (2026-10-30, Gemini's Q2 ruling; extended
    # 2026-10-31 with DEF-021's sixth hunk): an action with no `_RISK` row is
    # given the worst case, APPROVABLE through the human check, and forced to
    # tier "ask"; the eight reads that ran unattended get their own rows, so
    # the rule changes nothing the owner uses today. SIX hunks in
    # jarvis_gate.py and nothing else - the rows, the warning, risk_for's
    # docstring, notice_for's body, `_tiers()`/`_file_tier_names()` (DEF-021:
    # the file's own line wins) and the forced "ask" in check() - so
    # `hunks: True` carries them in file order with no hand-written anchor.
    # The probes are one ADDED line from each hunk - across all six regions -
    # so only a fully applied file counts as present and a partly applied one
    # is completed hunk by hunk.
    #
    # MEASURED ON THE OWNER'S PC (2026-10-30, read-only dry run, when that file
    # held none of the change and the patch still had five hunks): the four
    # hunks after hunk 1 each found their pre-image exactly once; hunk 1's
    # two-line one (`_RISK...{` then `    # reading anything`) did not, because
    # the earlier `gate` repair inserted the app-builder rows immediately after
    # the table's opening brace. So on THIS PC the change reached the file
    # through `tools/repair_live_backend_gaps.py`'s `unknown-risk` repair FIRST;
    # after that every probe is present and this entry reports ALREADY_PRESENT.
    # Run the other way round (reconcile first), the tool refuses hunk 1 by name
    # and writes nothing - loud, never half applied. On a folder where the patch
    # is genuinely absent and hunk 1's pre-image is intact, this entry carries
    # the whole patch itself (proved byte for byte in
    # backend/test_reconcile_live_backend.py).
    #
    # DEF-021's `_tiers()` hunk (2026-10-31) is measured the same way by the
    # same suite: the entry's own six hunks reproduce the published base from
    # the patch pre-image byte for byte, and the new probe is a line only that
    # hunk adds. That is a proof against the published base, not a re-measure of
    # the 2026-10-30 install.
    "unknown-risk-approvable.patch": {
        "jarvis_gate.py": {
            "probes": (
                '"calendar_read": ("yes", "local"',
                'UNCLASSIFIED_WARNING = ("Unclassified action - treated as '
                'permanent and able "',
                "`classified` is False when the table above has no row for `action`.",
                "nobody has written down what it does, so it is given the ",
                "out = dict(_SYNTH_TIERS)",
                "gate.unclassified_forced_ask",
            ),
            "hunks": True,
        },
    },
    # jobs-routes.patch (2026-10-30, PR #1000): Long Fuse's way IN and way OUT
    # of a parked grant. FOUR hunks in jarvis_hud.py - the /api/jobs READ gains
    # `grants` and `ticking`, `_desktop_action` gains the create/answer branch,
    # the POST route TUPLE gains the two routes, and main() registers
    # jarvis_watch's own job body - so `"hunks": True` carries them in file
    # order. The `jarvis_jobs.py` module those routes call is a SHIPPED module
    # and arrives through deploy step 1; no rule is needed for it.
    #
    # WHY AN ENTRY IS NEEDED AT ALL, measured read-only on the owner's live HUD
    # (2026-10-30): with NO entry the fallback rule says ALREADY PRESENT, because
    # the added line `import jarvis_watch` already occurs in the live HUD from
    # another context. That is a SILENT SKIP, not a deploy: once a ref contains
    # #1000 every reconcile run on that PC would report the patch present and
    # never carry the routes (recorded as DEF-018; the refusal the runbook
    # expected does not reproduce here).
    #
    # Hunk 3 is the exception: the live POST tuple carries two later routes of
    # its own, so the patch's own seven-line pre-image is gone there (0 times;
    # once in the published base). Its `adapted_hunks` pair is the smallest
    # sentence both shapes share and is the patch's own hunk-3 output when
    # applied to the pre-image - see the JOBS_ROUTES_H3_* block comment above.
    # The other three hunks are the patch's own bytes and match both files.
    "jobs-routes.patch": {
        "jarvis_hud.py": {
            "probes": (
                'if route in ("/api/jobs", "/api/jobs/answer"):',
                '"grants": jarvis_jobs.pending_grants(),',
                '"/api/jobs", "/api/jobs/answer", "/api/holds/cancel",',
                "jarvis_watch.register_job()",
            ),
            "hunks": True,
            "adapted_hunks": {
                3: {"file": JOBS_ROUTES_H3_NEW_FILE,
                    "replace_file": JOBS_ROUTES_H3_OLD_FILE,
                    "probes": ('"/api/jobs", "/api/jobs/answer", "/api/holds/cancel",',)},
            },
        },
    },
    # bench.patch (2026-11-04, the self-benchmark's controls screen): A BRAND-NEW
    # PATCH FALSE-GREENED under the loose fallback rule, which is DEF-035's shape
    # for a patch that did not exist when that defect was written. Measured
    # read-only on a COPY of the owner's live folder (2026-11-04): its
    # `jarvis_hud.py` holds ZERO occurrences of `/api/bench`, and yet
    # `patch_presence` answered PRESENT - because this patch adds 62 lines the
    # rule accepts as distinctive and TEN of them are boilerplate every other
    # route already has (`if not _origin_ok(self):`, both the 403 and the 401
    # sentences, `from urllib.parse import parse_qs`, the JSON-body parse and its
    # two errors, the dict check). ONE present line is enough for the fallback,
    # so every deploy wave from a ref carrying bench.patch would print "already
    # present" and never carry the routes. This entry is the sanctioned per-patch
    # remedy, and its FOUR probes are all dispatch lines only this patch adds:
    # all four present means the whole block is in, any one missing means the
    # block is carried.
    #
    # WHY `regions` AND NOT `anchor`/`hunks`: the patch has TWO hunks, both pure
    # insertions (the three GET branches and their handler bodies before
    # `if path == "/api/search":`, the POST pair before the search route tuple),
    # so one anchor insert cannot express it. `hunks: True` was tried FIRST and
    # MEASURED WRONG on a half-applied file: the GET hunk's inserted block ENDS
    # with the same three lines its own pre-image STARTS with (the previous
    # route's `return self._send(503, ...)` tail), so after one insert its
    # six-line pre-image still matches once, and the per-hunk "already applied"
    # test (`all(added) and old not in text`) can never fire - a file that
    # already had the GET block and lacked the POST one got the GET block a
    # SECOND time (backend/test_reconcile_live_backend.py proves it). The two
    # region pairs carry the same bytes with one anchor line each, and each
    # region's own probe (`if path == "/api/bench":` / the POST route tuple)
    # skips a region that is already there, so the block lands EXACTLY ONCE and
    # a half-applied pair is completed instead of duplicated. The block files
    # are the patch's own `+` lines followed by that anchor line - see the
    # BENCH_*_FILE comment above; measured 2026-11-04, each anchor appears
    # exactly once in the published base HUD and in a copy of the live HUD.
    "bench.patch": {
        "jarvis_hud.py": {
            "probes": (
                '        if path == "/api/bench":',
                '        if path.startswith("/api/bench/run/"):',
                '        if path == "/api/bench/history":',
                '        if route in ("/api/bench/run", "/api/bench/cancel"):',
            ),
            "regions": (
                {"file": BENCH_ROUTES_NEW_FILE,
                 "replace_file": BENCH_ROUTES_OLD_FILE,
                 "probes": ('        if path == "/api/bench":',)},
                {"file": BENCH_RUN_NEW_FILE,
                 "replace_file": BENCH_RUN_OLD_FILE,
                 "probes": ('        if route in ("/api/bench/run", '
                            '"/api/bench/cancel"):',)},
            ),
        },
    },
    # ==========================================================================
    # WAVE 6 (2026-11-04/05): the four patches that write a patched base file, plus
    # the `call_notes` risk row that no patch carries. Measured on a COPY of the
    # owner's live folder, 2026-11-05 - the numbers and the false-green mechanism
    # are in the block comment above GITHUB_TOOLS_PROBES. Without these five rules
    # the wave-6 rehearsal planned `to insert: none` while four features' gate/HUD
    # regions were provably missing (DEF-035 for the third time).
    # ==========================================================================
    # github-tools.patch -> jarvis_gate.py: ONE hunk, a pure insertion between the
    # end of `review()` and the `if __name__` block. On a PRISTINE file (the published
    # base, or an install older than the whole patch) its six-line pre-image appears
    # EXACTLY ONCE and `"hunks": True` replays it there. On the owner's live gate the
    # pre-image appears 0 times, because an older revision of this same block already
    # sits between its context lines (measured 2026-11-13, 223,701 bytes): that is why
    # the entry also carries `adapted_hunks` - the OLD block the live gate holds
    # (GITHUB_TOOLS_OLD_FILE, byte-identical to the 58446374a revision's added side)
    # is REPLACED by the current block (GITHUB_TOOLS_NEW_FILE), in place, so the new
    # rows land and no second copy of the old rows is created. A live gate with no
    # github block at all still replays the patch's own hunk; a live gate already
    # carrying the whole current block is PRESENT through the probes and stages
    # nothing. See GITHUB_TOOLS_PROBES for the measured false green this replaces.
    "github-tools.patch": {
        "jarvis_gate.py": {
            "probes": GITHUB_TOOLS_PROBES,
            "hunks": True,
            "adapted_hunks": {
                1: {"file": GITHUB_TOOLS_NEW_FILE,
                    "replace_file": GITHUB_TOOLS_OLD_FILE,
                    "probes": GITHUB_TOOLS_PROBES},
            },
        },
    },
    # handsfree.patch -> jarvis_gate.py: ONE hunk, a pure insertion at the end of the
    # `if a.pending:` loop, so `"hunks": True` again. Its three-line pre-image
    # (`print(f"  {r['id']} ...")`, `sys.exit(0)`, `sys.exit(review(a.days))`) appears
    # EXACTLY ONCE in the live gate, and the insert leaves `if __name__`'s block
    # dedented and the file compilable (the staged text is rehearsed with py_compile
    # before anything is written). Its three update blocks add `send_text_message` and
    # `handsfree_enable` to `_TOOL_ACTIONS`, `_NO_RULE_FROM_DENIAL` and `_RISK` - all
    # three names exist in the live file today, so nothing dangles.
    "handsfree.patch": {
        "jarvis_gate.py": {
            "probes": HANDSFREE_PROBES,
            "hunks": True,
        },
    },
    # product-check.patch -> jarvis_gate.py: its OWN hunk cannot be replayed (the
    # measured three-space context, see PRODUCT_CHECK_ANCHOR above), so the patch's 40
    # added lines are inserted in front of web-search-grant.patch's block header. That
    # is the position the stack gives it, and the block's own comment says so.
    "product-check.patch": {
        "jarvis_gate.py": {
            "probes": PRODUCT_CHECK_PROBES,
            "anchor": PRODUCT_CHECK_ANCHOR,
        },
    },
    # history-purge.patch -> jarvis_hud.py: ONE hunk inserting the install block after
    # the `forget` block's failure prints and before sky.patch's comment, so
    # `"hunks": True`. Its six-line pre-image appears EXACTLY ONCE in a copy of the live
    # HUD. The probes name the import, the install call and its own failure line - NOT
    # `token_ok=_token_ok, read_body=_read_body))`, which occurs 47 times in the live
    # HUD from every other install block and is one of the lines that false-greened
    # this patch in the first place.
    "history-purge.patch": {
        "jarvis_hud.py": {
            "probes": HISTORY_PURGE_PROBES,
            "hunks": True,
        },
    },
    # The `call_notes` risk row, a LITERAL delta: no `.patch` carries it, and the
    # published base (which the deploy never copies over live) is its only other home.
    # See RECORD_CALL_FILE above for the measurement and the anchor. The probe is the
    # row's own opening - present once the block lands, which makes a second deploy a
    # no-op and a fresh install (whose base gate already holds the row) a no-op too.
    "call-notes-risk.patch": {
        "jarvis_gate.py": {
            "probes": ('    "record_call": ("yes", "local",',),
            "file": RECORD_CALL_FILE,
            "anchor": RECORD_CALL_ANCHOR,
        },
    },
    # The update card's rating - see DESKTOP_UPDATE_RISK_FILE above. Same anchor as
    # the entry before it (inside the gate's end-of-file `_RISK.update` block). The
    # probe matches the row wherever it already is (the base, or a repaired gate).
    "desktop-update-risk.patch": {
        "jarvis_gate.py": {
            "probes": ('    "desktop_update": ("no", "outbound",',),
            "file": DESKTOP_UPDATE_RISK_FILE,
            "anchor": RECORD_CALL_ANCHOR,
        },
    },
    # packs-tamper-on-load.patch -> jarvis_skills.py: ONE hunk, a pure insertion
    # between the "no skill called" return and `ix = _read_index()`, so
    # "hunks": True carries the patch's own 17 added lines where the stack puts
    # them. Its pre-image appears once in the live file.
    # Without this rule the dry run refused the whole plan (measured 2026-11-06):
    # `state=absent`, `delta_table_rule=False`, `HUD DELTAS - REFUSED`, exit 2.
    "packs-tamper-on-load.patch": {
        "jarvis_skills.py": {
            "probes": PACKS_TAMPER_PROBES,
            "hunks": True,
        },
    },
    # activity-turn-guard.patch (2026-11-06, PR #1198): the last core patch,
    # immediately before `plugin-loader.patch` in the stack. SIX hunks in
    # DISJOINT regions of `jarvis_hud.py`, so `"hunks": True` carries the patch's
    # own bytes in file order; see ACTIVITY_TURN_GUARD_PROBES above for the
    # measurement and why no single anchor can express it.
    "activity-turn-guard.patch": {
        "jarvis_hud.py": {
            "probes": ACTIVITY_TURN_GUARD_PROBES,
            "hunks": True,
        },
    },
    # ==========================================================================
    # 2026-11-06, PR 2's approval-card work: FOUR LITERAL DELTAS for code that
    # landed in the published base files and in NO `.patch`, so the stack walk
    # can never carry it. Every OLD block is the owner's live text (measured
    # exactly once) and every NEW block is the published base's own text, so an
    # applied live file matches the base in these regions byte for byte. The
    # probes are post-image lines only, so a second deploy is a no-op; a file
    # holding only half a pair is finished region by region, never duplicated.
    # See the block comment above HUD_DENY_NOTE_OLD_FILE for why these are here.
    # ==========================================================================
    # The /api/deny owner note: kept against the card before the gate is told,
    # and the two reply fields that say whether it was kept.
    "hud-deny-note.patch": {
        "jarvis_hud.py": {
            "probes": DENY_NOTE_PROBES,
            "file": HUD_DENY_NOTE_NEW_FILE,
            "replace_file": HUD_DENY_NOTE_OLD_FILE,
        },
    },
    "hud-deny-note-reply.patch": {
        "jarvis_hud.py": {
            "probes": DENY_REPLY_PROBES,
            "file": HUD_DENY_REPLY_NEW_FILE,
            "replace_file": HUD_DENY_REPLY_OLD_FILE,
        },
    },
    # The gate's card fields: the hidden-byte/padding and cloud-cost helpers, and
    # the two fields `pending()` attaches (below the `raised` block - the PR's
    # final position, so the three later stacked patches still apply).
    "gate-card-fields-helpers.patch": {
        "jarvis_gate.py": {
            "probes": CARD_HELPERS_PROBES,
            "anchor": GATE_CARD_HELPERS_ANCHOR,
            "file": GATE_CARD_HELPERS_FILE,
        },
    },
    "gate-card-fields-pending.patch": {
        "jarvis_gate.py": {
            "probes": CARD_PENDING_PROBES,
            "anchor": GATE_CARD_PENDING_ANCHOR,
            "file": GATE_CARD_PENDING_FILE,
        },
    },
    # skill-scan-wiring.patch (2026-11-09): the wave-12 skill-scan work, which
    # lived in the published base only and had no route to a live install. Four
    # disjoint regions, so its own five hunks are the carrier. See the constant's
    # comment above for the measurements and for why this is not a `file` entry.
    "skill-scan-wiring.patch": {
        "jarvis_skills.py": {
            "probes": SKILL_SCAN_WIRING_PROBES,
            "hunks": True,
        },
    },
    # skill-header-nesting.patch (2026-12-15): a Hermes or OpenClaw header's
    # nested lines can no longer replace a top-level field. Its own six hunks
    # are the carrier; see SKILL_HEADER_NESTING_PROBES above.
    "skill-header-nesting.patch": {
        "jarvis_skills.py": {
            "probes": SKILL_HEADER_NESTING_PROBES,
            "hunks": True,
        },
    },
    # auto-learn.patch (2026-11-09, wave 13): the fault banner's two dispatch lines and the intake
    # read that hides the cards a fault parked. The patch was live WITHOUT them, so the loose rule
    # said ALREADY_PRESENT (129/144 distinctive HUD lines) and never carried them.
    "auto-learn.patch": {
        "jarvis_hud.py": {
            "probes": (
                '                    "/api/memory/fault"):',
                '                     "/api/memory/learning/paraphrase", "/api/memory/fault/retry"):',
                '                code, out = jarvis_auto_learn.handle_post(',
                '                    model=_extract_model(), ollama=getattr(jarvis_extract, "OLLAMA", None))',
            ),
            "regions": (
                {"file": AUTOLEARN_HUD_GET_NEW_FILE, "replace_file": AUTOLEARN_HUD_GET_OLD_FILE,
                 "probes": ('                    "/api/memory/fault"):',)},
                {"file": AUTOLEARN_HUD_POST_NEW_FILE, "replace_file": AUTOLEARN_HUD_POST_OLD_FILE,
                 "probes": ('                     "/api/memory/learning/paraphrase", "/api/memory/fault/retry"):',)},
                {"file": AUTOLEARN_HUD_POSTCALL_NEW_FILE, "replace_file": AUTOLEARN_HUD_POSTCALL_OLD_FILE,
                 "probes": ('                    model=_extract_model(), ollama=getattr(jarvis_extract, "OLLAMA", None))',)},
            ),
        },
        "jarvis_extract.py": {
            "probes": (
                "        return _intake_fault_visible(_rows)",
                "def _intake_fault_visible(rows: list) -> list:",
            ),
            "regions": (
                {"file": AUTOLEARN_EXTRACT_INTAKE_NEW_FILE,
                 "replace_file": AUTOLEARN_EXTRACT_INTAKE_OLD_FILE,
                 "probes": ("        return _intake_fault_visible(_rows)",)},
                {"file": AUTOLEARN_EXTRACT_EOF_NEW_FILE,
                 "replace_file": AUTOLEARN_EXTRACT_EOF_OLD_FILE,
                 "probes": ("def _intake_fault_visible(rows: list) -> list:",)},
            ),
        },
    },
    # cloud-honesty.patch (2026-10-28, #937): the patch the tool has silently
    # skipped since it merged. Its pre-images all appear once in the live HUD and
    # its post-images zero times, but with no entry the fallback rule found four of
    # its added lines in other code and reported ALREADY_PRESENT - so the crisis
    # turn rebinding (`cloud_refused: "crisis"`) and the honest cloud postscript
    # have never reached this PC, while every deploy said the patch was in. The
    # 3 of 87 added lines the live file does match are bare `#` comment lines
    # (recorded twice: `cloud-honesty 3/80` on 2026-10-31 and after the 2026-11-14
    # deploy). Three hunks: hunks 1 and 3 replay their own pre-images; hunk 2's
    # pre-image contains the `use_tools` assignment local-model-guard.patch
    # rewrites, so it is the adapted pair above (the same insertion point on both
    # shapes, with `git apply` as the suite's oracle). The probes are one
    # post-image line from each region, so an applied file stages nothing and a
    # half-edited or duplicated file is refused.
    "cloud-honesty.patch": {
        "jarvis_hud.py": {
            "probes": CLOUD_HONESTY_PROBES,
            "hunks": True,
            "adapted_hunks": {
                2: {"file": CLOUD_HONESTY_H2_NEW_FILE,
                    "replace_file": CLOUD_HONESTY_H2_OLD_FILE,
                    "probes": CLOUD_HONESTY_H2_PROBES},
            },
        },
    },
    # local-model-guard.patch (2026-11-18, #1378): the deploy's measured blocker -
    # absent from the live HUD with no rule, so the dry run REFUSED by name
    # ("touches jarvis_hud.py and is not present, but there is no insertion rule")
    # and the wave-21 deploy could not start. ONE hunk, and its own pre-image cannot
    # be replayed on this PC (two of its seven context lines are cloud-honesty's
    # crisis block, which the live HUD does not carry - see the constants' comment
    # above for the measurement). The adapted pair carries the block the live HUD
    # really holds; the probes make a second deploy a no-op, so the block lands at
    # most once. Its stack position is immediately before plugin-loader.patch, which
    # still writes a different region of the same file.
    "local-model-guard.patch": {
        "jarvis_hud.py": {
            "probes": LOCAL_MODEL_GUARD_PROBES,
            "hunks": True,
            "adapted_hunks": {
                1: {"file": LOCAL_MODEL_GUARD_NEW_FILE,
                    "replace_file": LOCAL_MODEL_GUARD_OLD_FILE,
                    "probes": LOCAL_MODEL_GUARD_PROBES},
            },
        },
    },
    # ==========================================================================
    # Ruling 5.1 (2026-11-20): the phone-facing listener, published honestly on
    # /api/status as `phone_listener` plus `degraded: ["phone_listener_down"]`.
    # It lives in the published base HUD and in NO `.patch`, so the owner's live
    # copy gets it through these five literal deltas - see the constants above
    # for what each one carries. Order matters in one place only: the keys delta
    # ends on the `busy_reason` line activity-turn-guard.patch's last hunk
    # writes, so it is after that entry; the other four name their own text.
    # ==========================================================================
    "hud-phone-listener.patch": {
        "jarvis_hud.py": {
            "probes": PHONE_LISTENER_PROBES,
            "anchor": PHONE_LISTENER_HELPERS_ANCHOR,
            "file": PHONE_LISTENER_HELPERS_FILE,
        },
    },
    "hud-phone-listener-route.patch": {
        "jarvis_hud.py": {
            "probes": PHONE_LISTENER_ROUTE_PROBES,
            "anchor": PHONE_LISTENER_ROUTE_ANCHOR,
            "file": PHONE_LISTENER_ROUTE_FILE,
        },
    },
    "hud-phone-listener-keys.patch": {
        "jarvis_hud.py": {
            "probes": PHONE_LISTENER_KEYS_PROBES,
            "file": PHONE_LISTENER_KEYS_NEW_FILE,
            "replace_file": PHONE_LISTENER_KEYS_OLD_FILE,
        },
    },
    "hud-phone-listener-start.patch": {
        "jarvis_hud.py": {
            "probes": PHONE_LISTENER_START_PROBES,
            "file": PHONE_LISTENER_START_NEW_FILE,
            "replace_file": PHONE_LISTENER_START_OLD_FILE,
        },
    },
    "hud-phone-listener-exit.patch": {
        "jarvis_hud.py": {
            "probes": PHONE_LISTENER_ATEXIT_PROBES,
            "file": PHONE_LISTENER_ATEXIT_NEW_FILE,
            "replace_file": PHONE_LISTENER_ATEXIT_OLD_FILE,
        },
    },
    "hud-phone-wait.patch": {
        "jarvis_hud.py": {
            "probes": PHONE_WAIT_PROBES,
            "anchor": PHONE_LISTENER_HELPERS_ANCHOR,
            "file": PHONE_WAIT_HELPERS_FILE,
        },
    },
    "hud-phone-wait-start.patch": {
        "jarvis_hud.py": {
            "probes": PHONE_WAIT_START_PROBES,
            "file": PHONE_WAIT_START_NEW_FILE,
            "replace_file": PHONE_WAIT_START_OLD_FILE,
        },
    },
    # attached-file.patch (2026-11-19, #1410): MEASURED FALSE PRESENT, 2026-11-20.
    # It has no entry, so presence fell back to "any one distinctive added line is
    # in the live file" - and its hunks add `import jarvis_agent`, a line the live
    # HUD already carries from an earlier patch in the same region. The deploy
    # therefore called the patch PRESENT and would never have carried its block,
    # even though the live HUD has NO `_file_turn` at all (measured: the helper and
    # the has_file= call line are absent). The probes below are the block's own
    # definition and call site, so presence is decided by THIS patch's text, not by
    # a coincidental neighbour. The three hunks are cut against the fully deployed
    # stack, so `hunks` carries them.
    "attached-file.patch": {
        "jarvis_hud.py": {
            "probes": ("def _file_turn(body) -> bool:",
                       "has_file=_file_turn(body),"),
            "hunks": True,
        },
    },
    # router-strikes.patch (2026-11-20, #1419): the HUD half of the 2-strike
    # coding fallback. Seven hunks, all jarvis_hud.py, and its pre-images are the
    # POST-images of earlier patches (f01/attached-file's choose() call,
    # chat-stream's 503 wording and use_tools) - which is why it sits after them
    # in the stack and its own hunks replay cleanly on the fully deployed file.
    # The probes are the two definitions it adds, so a second deploy is
    # ALREADY_PRESENT rather than a second copy.
    "router-strikes.patch": {
        "jarvis_hud.py": {
            "probes": ("def _note_local_failure(lane: str, local_model: str, conversation) -> None:",
                       "def _clear_local_failures(lane: str, local_model: str, conversation) -> None:"),
            "hunks": True,
        },
    },
    # crisis-route.patch (2026-11-20, #1421): ONE added block INSIDE
    # cloud-honesty.patch's crisis block, so it must run after that patch (it does
    # - stack order) and its pre-image is exactly the text cloud-honesty stages.
    # The probes are the two header keys it adds; nothing else in the block moved.
    "crisis-route.patch": {
        "jarvis_hud.py": {
            "probes": ('route_header["crisis"] = True',
                       'route_header["cloud_refused"] = "crisis"'),
            "hunks": True,
        },
    },
    # cloud-turn-identity (2026-11-22, review ruling 5.3): the identity sentence
    # every escalated cloud turn carries. It lives in the published base
    # `jarvis_hud.py` and in NO `.patch` (see the constants above), so it reaches
    # the owner's live HUD as TWO literal replaces, in this order. The first
    # swaps `_open`'s two-line prologue for the block that builds
    # `cloud_identity`; the second swaps the cloud cut's `said[-1:]` line for the
    # one that prepends it. Ordered by region, not by stack: both old blocks sit
    # where no patch in `$PATCHES` writes (measured on the live file: each appears
    # exactly once), and the identity block is added AFTER the cut so the cut can
    # never drop it. The probes are post-image only, so a second deploy is
    # ALREADY_PRESENT and a half-applied prologue is refused.
    "cloud-turn-identity.patch": {
        "jarvis_hud.py": {
            "probes": CLOUD_IDENTITY_OPEN_PROBES,
            "file": CLOUD_IDENTITY_OPEN_NEW_FILE,
            "replace_file": CLOUD_IDENTITY_OPEN_OLD_FILE,
        },
    },
    "cloud-turn-identity-cut.patch": {
        "jarvis_hud.py": {
            "probes": CLOUD_IDENTITY_CUT_PROBES,
            "file": CLOUD_IDENTITY_CUT_NEW_FILE,
            "replace_file": CLOUD_IDENTITY_CUT_OLD_FILE,
        },
    },
    # cloud-own-words (2026-11-30): the history privacy check no longer reads the
    # words a cloud lane wrote. One replace of two untouched lines; ALREADY on a
    # second deploy, refused if the old lines are not there exactly once.
    "cloud-own-words.patch": {
        "jarvis_hud.py": {
            "probes": CLOUD_OWN_WORDS_PROBES,
            "file": CLOUD_OWN_WORDS_NEW_FILE,
            "replace_file": CLOUD_OWN_WORDS_OLD_FILE,
        },
    },
    # no-key-refuse (2027-01-01): refuse to start unlocked. One insert before
    # main(); ALREADY on a second deploy.
    "no-key-refuse.patch": {
        "jarvis_hud.py": {
            "probes": NO_KEY_PROBES,
            "file": NO_KEY_FILE,
            "anchor": NO_KEY_ANCHOR,
        },
    },
}

#: Live-HUD deltas that are RECORDED BUT DELIBERATELY NOT APPLIED. They are kept
#: as data so the decision is visible, testable and not lost; run_deploy prints
#: them and never stages them. A blocked entry is NOT a small patch waiting for
#: an anchor - it is the evidence that no safe anchor exists today.
#:
#: EMPTY ON PURPOSE SINCE 2026-10-23, and the one entry it held is RETIRED, not
#: lost. Its history is kept here so the decision cannot be re-litigated:
#:
#:   * 2026-10-20 16:17, #669 (`e3457cc4c`) recorded F10 `traces.db` retention as
#:     `traces-retention` after the Q2 reading of the live HUD found no writer, no
#:     schema and no insert/startup anchor for the store. A standalone prune in
#:     the HUD would have deleted a database this program does not own, so it was
#:     BLOCKED rather than guessed.
#:   * 2026-10-20 20:00, #673 (`0d29e8c50`) implemented the cap the safe way, in
#:     SHIPPED modules rather than in the HUD: `jarvis_sqlite.trim_table` /
#:     `idle_maintenance` caps any `traces.db`'s `traces` table at the newest
#:     10,000 rows, and `jarvis_initiative.sqlite_maintenance` calls it from the
#:     30-minute heartbeat. Deploy step 1 (the SHIPPED sync) carries both files:
#:     measured 2026-10-23, the live `jarvis_sqlite.py` and `jarvis_initiative.py`
#:     are byte-identical to `origin/main:backend/...`, the live `jarvis_hud.py`
#:     still has zero `traces.db` matches, and no `traces.db` exists in the live
#:     folder or in `~/.openjarvis`.
#:   * So the HUD delta was obsolete by design, not waiting for an anchor: the HUD
#:     never owned `traces.db`, there is no post-image line to probe and no insert
#:     to anchor to, and "re-anchoring" it would mean inventing a writer the
#:     program does not have. RA-5 retired it on 2026-10-23: the dry run reports
#:     0 blocked deltas, and the retention stays where it is shipped and tested
#:     (`backend/test_sqlite_perf.py`).
#:
#: A future delta with no safe anchor is still recorded here - name -> file/why/
#: evidence - printed as BLOCKED, and never staged. `blocked_delta_lines()` is
#: kept for it.
BLOCKED_DELTAS = {}


def blocked_delta_lines() -> list:
    """Plain one-line summaries of BLOCKED_DELTAS, for the dry-run summary.

    These are REPORTED, never staged: the deploy summary says BLOCKED and the
    exit code is not changed by them (they are not a failed required step)."""
    out = []
    for name, entry in sorted(BLOCKED_DELTAS.items()):
        out.append(f"{name} -> {entry.get('file', '')}: "
                   f"{entry.get('why', 'recorded blocked')}")
    return out


#: Lines too generic to prove a patch is present.
_GENERIC_PROBES = frozenset({
    "try:", "except Exception:", "except Exception as exc:", "pass", "return True",
    "return False", "import os", "import sys", "import json", "else:", "endif",
})

#: The three answers a presence decision may give. ONLY "present" is allowed to mean
#: "already there"; "absent" may be carried by a DELTA_TABLE rule; "unproven" is
#: refused, because a guess in either direction is a silent skip in one direction and
#: a duplicated block in the other (see `patch_presence`).
PRESENT = "present"
ABSENT = "absent"
UNPROVEN = "unproven"

#: What a human can do when the tool refuses a patch it cannot carry itself. The
#: patch stack script is the route that carries a patch AND the beside-files; the
#: deploy must then be re-planned to prove the result.
APPLY_HINT = (
    "Apply the stack by hand instead: powershell -ExecutionPolicy Bypass -File "
    "scripts/apply-patches.ps1 -BackendPath <live> (then restart Atlas), and re-run "
    "this tool's --dry-run - it must then report 0 refusals.")

#: A file that must never be sourced from the base folder (stale snapshot).
_NEVER_FROM_BASE = ("jarvis-backend/",)

#: The script whose $SHIPPED / $PATCHES lists are the deploy's own contract. A
#: deploy reads it from --ref (see `read_patch_lists`), never from the working tree.
PATCH_SCRIPT = "scripts/apply-patches.ps1"

BACKUP_PREFIX = "_jarvis-deploy-backup-tool-"
JOURNAL_NAME = "_journal.json"
#: Waits between tries when Windows briefly refuses a rename (an antivirus or
#: indexer holding the file). About three seconds in all, then the error stands.
REPLACE_WAITS = (0.05, 0.1, 0.2, 0.4, 0.8, 1.5)


def _replace(source: Path, target: Path) -> None:
    """``os.replace`` that waits out a brief Windows lock (field test, 2026-12-28:
    one refused rename of the journal rolled back a whole update)."""
    for wait in REPLACE_WAITS:
        try:
            os.replace(source, target)
            return
        except PermissionError:
            time.sleep(wait)
    os.replace(source, target)

CLIENT_HEADER = "X-Jarvis-Client"
TOKEN_HEADER = "X-Jarvis-Token"
CLIENT_VALUE = "hud"


class Refused(Exception):
    """The deploy will not start or will not continue; nothing has been written."""


@dataclass
class ShippedAction:
    repo_path: str          # e.g. "rebuilt/jarvis_compute.py"
    live_name: str          # e.g. "jarvis_compute.py"
    status: str             # "add" | "update" | "unchanged"
    blob: Optional[bytes] = None


@dataclass
class DeltaAction:
    patch: str
    file: str
    status: str             # "already" | "insert"
    lines: tuple = ()
    anchor: str = ""


@dataclass
class ReleaseAction:
    """One file beside the backend: the shared VERSION, SOURCE-COMMIT, or a BESIDE file."""
    name: str               # "VERSION" | "SOURCE-COMMIT" | "requirements.lock" | ...
    status: str             # "write" | "unchanged" | "skip"
    blob: Optional[bytes] = None
    old: str = ""           # VERSION / SOURCE-COMMIT: what the live file held
    detail: str = ""        # skip reason ("no installed desktop")
    commit: str = ""        # SOURCE-COMMIT only: the commit this record names


@dataclass
class ManifestAction:
    """The content-hash deploy manifest planned for this run (ruling 4).

    `status` is `write` when this run must create/replace `DEPLOY-MANIFEST`,
    `unchanged` when the live file's bytes are already exactly the planned ones
    (so a second apply plans and writes nothing), and `skip` when the run cannot
    state what it deployed (no readable commit or no `VERSION`) - never a
    manifest from a guess. `names` is the managed leaf list the manifest covers;
    the writer re-reads those files at the end so the recorded bytes are the
    ones that are really there, not the ones the plan hoped for.
    """
    status: str             # "write" | "unchanged" | "skip"
    blob: Optional[bytes] = None
    detail: str = ""        # skip reason
    files: int = 0          # how many leaves the manifest covers
    digest: str = ""        # the manifest_sha256 it carries
    names: tuple = ()       # the managed leaves, sorted
    commit: str = ""        # the commit it names
    version: str = ""       # the VERSION it names


@dataclass
class Plan:
    shipped: list = field(default_factory=list)
    deltas: list = field(default_factory=list)
    staged: dict = field(default_factory=dict)   # file -> new text, only for changed files
    release: list = field(default_factory=list)  # VERSION + BESIDE, reported apart
    manifest: Optional[ManifestAction] = None    # the deploy manifest, written LAST
    refusals: list = field(default_factory=list)
    pycache: list = field(default_factory=list)
    plugins_missing: list = field(default_factory=list)
    plugins_present: list = field(default_factory=list)
    plugins_wired: list = field(default_factory=list)
    broken_plugins: list = field(default_factory=list)


# ---------------------------------------------------------------------------
#   Reading the authoritative lists out of apply-patches.ps1
# ---------------------------------------------------------------------------

_LIST_START = re.compile(r"^\s*\$([A-Za-z_][A-Za-z0-9_]*)\s*=\s*@\(\s*$")
_QUOTED = re.compile(r"""^\s*['"]([^'"]+)['"]""")


def parse_powershell_list(text: str, variable: str) -> list:
    """The quoted first item of every non-comment line of `$<variable> = @( ... )`.

    This is the same extraction apply-patches.ps1's own `$SHIPPED` consumers use: one
    quoted file name per line, comments and blank lines ignored, a trailing comment
    after the quote ignored. It refuses a variable that is not there or an unterminated
    block, because silently reading an empty list would skip the whole sync."""
    marker = f"${variable} = @("
    start = text.find(marker)
    if start < 0:
        raise Refused(f"scripts/apply-patches.ps1 has no ${variable} = @( block")
    start += len(marker)
    end = text.find("\n)", start)
    if end < 0:
        raise Refused(f"the ${variable} list is not closed with a line containing only ')'")
    out = []
    for line in text[start:end].splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        match = _QUOTED.match(s)
        if match:
            out.append(match.group(1))
    if not out:
        raise Refused(f"the ${variable} list parsed as empty")
    return out


def read_patch_lists(repo: Path, ref: Optional[str] = None,
                     show: Optional[Callable] = None) -> tuple:
    """The authoritative ($SHIPPED, $PATCHES) lists, from `ref` when one is given.

    The deploy takes every module's BYTES from `git show <ref>:backend/...`, so the
    list that says WHICH modules to ship must come from the same commit. Reading the
    working tree's copy instead is TOOL-1 (2026-10-24): a stale checkout planned 251
    files while the ref carried 253, printed "to add: none" for the two modules the
    ref had just added, and an --apply from it still finished PASS.

    `ref=None` reads the working tree's `scripts/apply-patches.ps1`. That is the
    test / no-git path; `run_deploy` always passes its `--ref`, so a deploy never
    takes it. `show` is the same `(repo, ref, repo_path)` seam `plan_shipped` uses,
    so a fixture with no git object store can supply the ref's script bytes."""
    if not ref:
        script = Path(repo) / PATCH_SCRIPT
        if not script.is_file():
            raise Refused(f"no {PATCH_SCRIPT} under {repo}")
        text = script.read_text(encoding="utf-8")
    else:
        raw = (show or git_show_path)(Path(repo), ref, PATCH_SCRIPT)
        text = raw.decode("utf-8", "replace")
    return parse_powershell_list(text, "SHIPPED"), parse_powershell_list(text, "PATCHES")


def flatten_shipped(entries: Iterable[str]) -> list:
    """[(repo_path, live_name)] for the $SHIPPED entries.

    `rebuilt/<name>` lands as `<name>` beside jarvis_hud.py on the live PC. Every other
    entry is already a bare name. Absolute paths, `..` and duplicates are refused."""
    out = []
    seen = set()
    for entry in entries:
        repo_path = str(entry).replace("\\", "/")
        if repo_path.startswith(_NEVER_FROM_BASE):
            raise Refused(f"the $SHIPPED list names {repo_path!r}; the base folder must "
                          f"never be deployed over live")
        posix = PurePosixPath(repo_path)
        if (repo_path.startswith("/") or ":" in repo_path or posix.is_absolute()
                or ".." in posix.parts or not posix.name):
            raise Refused(f"the $SHIPPED entry {entry!r} is not a safe relative path")
        live_name = posix.name
        if live_name in seen:
            raise Refused(f"the $SHIPPED list names {live_name!r} twice")
        seen.add(live_name)
        out.append((repo_path, live_name))
    return out


# ---------------------------------------------------------------------------
#   Git and the shipped-byte comparison
# ---------------------------------------------------------------------------

def git_show_path(repo: Path, ref: str, path: str) -> bytes:
    """`git show <ref>:<path>` as bytes - the exact blob, no checkout.

    `path` is relative to the repository root, unlike `git_show` which is the
    backend-blob shorthand. This is how the deploy reads its own contract
    (`scripts/apply-patches.ps1`) from the commit it is deploying."""
    full = f"{ref}:{path}"
    try:
        proc = subprocess.run(["git", "-C", str(repo), "show", full],
                              capture_output=True, timeout=120)
    except Exception as exc:                                  # noqa: BLE001
        raise Refused(f"could not run git show {full} ({type(exc).__name__})") from exc
    if proc.returncode != 0:
        msg = (proc.stderr or b"").decode("utf-8", "replace").strip()
        raise Refused(f"git show {full} failed: {msg or 'no such blob'}")
    return proc.stdout


def git_show(repo: Path, ref: str, repo_path: str) -> bytes:
    """`git show <ref>:backend/<repo_path>` as bytes - the exact blob, no checkout."""
    return git_show_path(repo, ref, BESIDE_ELSEWHERE.get(repo_path, f"backend/{repo_path}"))


def git_rev_parse(repo: Path, revision: str) -> str:
    """The full commit SHA `revision` names, or a Refused carrying git's own reason."""
    try:
        proc = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", revision],
                              capture_output=True, timeout=60)
    except Exception as exc:                                  # noqa: BLE001
        raise Refused(f"could not run git rev-parse {revision} "
                      f"({type(exc).__name__})") from exc
    if proc.returncode != 0:
        msg = (proc.stderr or b"").decode("utf-8", "replace").strip()
        raise Refused(f"git rev-parse {revision} failed: {msg or 'no such revision'}")
    return proc.stdout.decode("ascii", "replace").strip()


def worktree_and_ref_shas(repo: Path, ref: str) -> tuple:
    """(HEAD's commit, the commit `ref` names) - the two SHAs the ref guard compares."""
    head_sha = git_rev_parse(repo, "HEAD")
    try:
        ref_sha = git_rev_parse(repo, f"{ref}^{{commit}}")
    except Refused as exc:
        raise Refused(
            f"{exc}. This checkout is at {head_sha}; fetch {ref} (git fetch origin) or "
            f"pass --ref <commit> to deploy a commit this checkout already knows") from exc
    return head_sha, ref_sha


def check_worktree_at_ref(repo: Path, ref: str,
                          resolve: Optional[Callable] = None) -> None:
    """Raise Refused unless the working tree's HEAD is the commit `ref` names.

    The deploy takes every module's bytes AND its `$SHIPPED`/`$PATCHES` list from
    `ref`; the ready plug-ins and `scripts/add-plugin.ps1` still come from the
    checkout, so a checkout at another commit deploys half of one tree and half of
    another. The stale-checkout dry run that hid #790's two new modules is the
    measured case (TOOL-1, 2026-10-24). `resolve` is the test seam: it returns the
    `(head_sha, ref_sha)` pair, so a temporary fixture repository needs no real git
    object store."""
    head_sha, ref_sha = (resolve or worktree_and_ref_shas)(Path(repo), ref)
    if head_sha == ref_sha:
        return
    raise Refused(
        f"the working tree is at HEAD {head_sha} but --ref {ref} is {ref_sha}. "
        f"This tool deploys the files at --ref, so it will not run from a different "
        f"commit: the modules and their file list would come from {ref_sha}, while the "
        f"ready plug-ins and every other working-tree read come from {head_sha}. "
        f"Check {ref} out in this worktree (git checkout {ref}), or run the tool from a "
        f"worktree already at {ref}; pass --allow-worktree-mismatch only when you really "
        f"mean to use this checkout. The exact command for a separate copy at {ref} is: "
        f'git worktree add --detach "<repo>\\.dsh-scratch\\reconcile-wt" {ref} ; then run '
        f"this tool from that folder (py -3 tools/reconcile_live_backend.py "
        f'--backend-path "<live backend>").')


def source_commit_of(repo: Path, ref: str,
                     resolve: Optional[Callable] = None) -> tuple:
    """(the full commit `ref` names, "") - or ("", why it could not be read).

    The ref guard resolves this same pair, so a normal run costs nothing extra.
    It NEVER raises: a deploy that would otherwise work must not be refused
    because the record it wants to write cannot be written. It says so on its
    own `SOURCE-COMMIT: skipped (...)` line and carries on, and the preflight
    then reports the backend as not saying which commit it came from - the
    honest answer, never a guess.
    """
    try:
        _head, ref_sha = (resolve or worktree_and_ref_shas)(Path(repo), ref)
    except Refused as exc:
        return "", f"the commit could not be read ({exc})"
    sha = str(ref_sha or "").strip().lower()
    if not _SOURCE_SHA.match(sha):
        return "", f"{ref!r} did not resolve to a commit"
    return sha, ""


def plan_shipped(repo: Path, ref: str, live: Path, shipped: list,
                 show: Optional[Callable] = None) -> list:
    """Compare every shipped file's bytes with the ref; copy only changed/missing."""
    show = show or git_show
    actions = []
    for repo_path, live_name in flatten_shipped(shipped):
        blob = show(repo, ref, repo_path)
        target = Path(live) / live_name
        if not target.is_file():
            actions.append(ShippedAction(repo_path, live_name, "add", blob))
            continue
        current = target.read_bytes()
        status = "unchanged" if current == blob else "update"
        actions.append(ShippedAction(repo_path, live_name, status, blob))
    return actions


# ---------------------------------------------------------------------------
#   Unified-diff parsing and the HUD-delta decision
# ---------------------------------------------------------------------------

_FILE_HEADER = re.compile(r"^--- a/(\S+)\s*$")


def parse_patch_files(patch_text: str) -> dict:
    """{file: {"added": [...], "removed": [...]}} from one unified diff.

    Only `+`/`-` body lines are collected (the `+++ b/...` and `--- a/...` headers are
    not body lines). A patch that touches several files is handled section by section."""
    files = {}
    current = None
    for line in str(patch_text).splitlines():
        header = _FILE_HEADER.match(line)
        if header:
            current = header.group(1)
            files.setdefault(current, {"added": [], "removed": []})
            continue
        if current is None:
            continue
        if line.startswith("+") and not line.startswith("+++"):
            files[current]["added"].append(line[1:])
        elif line.startswith("-") and not line.startswith("---"):
            files[current]["removed"].append(line[1:])
    return files


_HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def patch_hunks(patch_text: str, target: str) -> list:
    """[{old, new, added}] for ONE file's hunks, in file order. Reads only.

    Each hunk carries its whole pre-image block (`old`) and its whole post-image
    block (`new`): context lines are in both, so replacing `old` with `new` in a
    file that holds the pre-image leaves every other byte untouched. A patch
    that changes several disjoint regions of one file cannot be carried by one
    anchor insert - the no-expiry-cards.patch regions solve that with literal
    block files, and a patch that is IN the stack can carry its own blocks
    instead: a DELTA_TABLE entry says `"hunks": True` and `plan_deltas` replaces
    each hunk's pre-image block with its post-image block. `added` is the hunk's
    own `+` lines, used to recognise a region that is already applied on a
    partially deployed file.
    """
    hunks = []
    current = None
    in_hunk = False
    for line in str(patch_text).splitlines():
        header = _FILE_HEADER.match(line)
        if header:
            current = header.group(1)
            in_hunk = False
            continue
        if current != target:
            continue
        if _HUNK_HEADER.match(line):
            hunks.append({"old": [], "new": [], "added": []})
            in_hunk = True
            continue
        if not in_hunk:
            continue
        if line.startswith("\\"):
            continue                      # "\ No newline at end of file"
        if not line:                      # a blank context line whose space was stripped
            prefix, body = " ", ""
        else:
            prefix, body = line[0], line[1:]
        if prefix == " ":
            hunks[-1]["old"].append(body)
            hunks[-1]["new"].append(body)
        elif prefix == "-":
            hunks[-1]["old"].append(body)
        elif prefix == "+":
            hunks[-1]["new"].append(body)
            hunks[-1]["added"].append(body)
    return hunks


def probe_candidates(added: Iterable[str], limit: int = 3) -> tuple:
    """The most distinctive added lines of one patch/file, best first.

    A line is distinctive when it is long enough to mean something and is not one of the
    generic Python shapes every patch contains. Routes and install() calls rank highest.
    NOTE: "distinctive" here is about wording only. Whether a line can PROVE a patch is
    applied is a different question, answered by `distinctive_added_lines` against the
    published base - see the cloud-escalate trap described there."""
    scored = []
    seen = set()
    for raw in added:
        s = str(raw).strip()
        if len(s) < 12 or s in _GENERIC_PROBES or s in seen:
            continue
        seen.add(s)
        score = 0
        if "/api/" in s:
            score += 4
        if "install(" in s:
            score += 3
        if s.startswith(("def ", "class ")):
            score += 2
        if '"' in s or "'" in s:
            score += 1
        score += min(len(s), 120) / 200.0
        scored.append((score, s))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return tuple(s for _score, s in scored[:limit])


def patch_pre_image(patch_text: str, target: str) -> str:
    """The text one patch's hunks expect for `target`: every `-` and context line.

    This is the file the patch was cut against, as far as this patch is concerned, and
    it is the reference a presence probe is proved against: an "added" line that also
    appears here is a RE-WRITTEN line (the same text on both sides of a hunk), so it is
    present whether or not the patch was applied. A patch with no hunks for the file
    falls back to its `-` lines, which is the same thing without the context.

    The published base is NOT this reference, and that is measured rather than
    preferred: `jarvis-backend/` is a snapshot of the owner's live folder, so it
    already carries the whole patch stack applied up to 2026-10-14 - **132 of the 160
    patches in `$PATCHES` have every one of their added lines in it** (checked
    2026-10-28; `_PUMP = _ev.Pump(engine=_ENGINE)`, added by `events-pump.patch`, sits
    at `jarvis-backend/jarvis_hud.py:6307`). A rule of "absent from the base" would
    therefore call 132 patches unprovable on ANY live file and refuse the whole
    deploy. The patch's own pre-image is both stricter and correct: it is exactly the
    text "unchanged" means for that patch.
    """
    hunks = patch_hunks(patch_text, target)
    if hunks:
        return "\n".join(line for hunk in hunks for line in hunk["old"])
    removed = (parse_patch_files(patch_text).get(target) or {}).get("removed") or []
    return "\n".join(str(line) for line in removed)


def distinctive_added_lines(added: Iterable[str],
                            pre_image: Optional[str]) -> tuple:
    """The added lines that can tell an applied patch from a re-written one.

    A patch's "added" side is not only new code. A patch that re-writes a signature, a
    block of comments or an indentation lists the SAME line on its `-` and its `+` side,
    so some of its added lines are already in the file the patch was cut against. Such
    a line proves nothing: it is present whether or not the patch was applied.

    `cloud-escalate.patch` is the measured case (2026-10-28). Its added side carries
    `_says = _api.CloudAnswer(` and `def _lane_names() -> list:`, and its OWN hunks show
    both in the old text (the first inside `_says = _api.CloudAnswer("event-stream" in
    str(`, the second as a whole line of the function it rewrites). A live HUD with
    NONE of its three hunks matched one of them, so the old rule reported the patch
    ALREADY_PRESENT and `--apply` would have finished `RESULT: PASS` with the
    cloud-escalation hunks absent.

    So only lines that appear NOWHERE in the patch's pre-image are returned, and only
    those may be used as probes. An empty tuple means "this patch cannot be proved
    either way from its own lines" - the caller refuses it rather than guessing. A
    `pre_image` of None or "" means the same unprovable state, not a licence to match
    anything.
    """
    out, seen = [], set()
    for raw in added:
        s = str(raw).strip()
        if len(s) < 12 or s in _GENERIC_PROBES or s in seen:
            continue
        if pre_image is not None and s in pre_image:
            continue          # a re-written line: present with or without the patch
        seen.add(s)
        out.append(s)
    return tuple(out)


def patch_presence(patch: str, target: str, added: Iterable[str], live_text: str,
                   table: Optional[dict] = None,
                   state_patches: Optional[Iterable[str]] = None,
                   pre_image: Optional[str] = None) -> tuple:
    """(state, why): is this patch's delta proved PRESENT, proved ABSENT, or neither?

    Three answers, never two, because the two wrong answers cost differently:

    * A table entry has explicit probes, chosen from several regions of the patch, and
      ALL of them must be present - so a half-inserted block is not mistaken for a
      complete one. Absent probes mean ABSENT (there is a rule to carry it). An entry
      may also carry `or_probes`: a later patch in the same stack can rewrite this
      patch's own text, and where that later patch's hunks were cut against THIS
      patch's output, its complete post-image proves this one too. ALL of `or_probes`
      must then be present; a partial set proves nothing.
    * A patch with no entry is PRESENT when at least one of its added lines that is
      absent from its OWN pre-image is present. Later patches legitimately rewrite
      neighbouring lines, so any one such line is enough; but a line that is also on
      the `-` side (or in the hunks' context) is not evidence and is never used (see
      `distinctive_added_lines`).
    * When every added line is a re-written line, the answer is UNPROVEN and the caller
      refuses it by name. It is NOT "absent": inserting a block that may already be
      there would duplicate it. And it is not "present": that is the silent skip this
      whole decision exists to prevent.

    `state_patches` (the live `_jarvis-state.json` patch list) is NOT proof. It records
    what a patcher ran once, not what the live bytes hold now - on this PC the live tree
    is a hybrid of an old patch run and newer module deploys - so it is used only to
    make a refusal's message more useful. `why` is that message.
    """
    table = DELTA_TABLE if table is None else table
    entry = ((table.get(patch) or {}).get(target) or {})
    probes = tuple(entry.get("probes") or ())
    if probes:
        missing = [str(p) for p in probes if str(p) not in live_text]
        if not missing:
            return PRESENT, ""
        # A LATER patch in the same stack can rewrite this patch's own text: every
        # no-expiry region is rewritten by no-deadline-cards.patch, whose hunks were
        # cut against no-expiry's output. Where that is true, the later patch's
        # complete post-image is the second proof of presence, and `or_probes` names
        # it. A partial set proves nothing, exactly like `probes`.
        also = tuple(entry.get("or_probes") or ())
        if also and all(str(p) in live_text for p in also):
            return PRESENT, ""
        return ABSENT, (f"{len(missing)} of its {len(probes)} probe(s) are absent from "
                        f"the live file")
    unique = distinctive_added_lines(added, pre_image)
    if unique:
        present = [line for line in unique if line in live_text]
        if present:
            return PRESENT, ""
        return ABSENT, (f"none of its {len(unique)} distinctive added line(s) is in the "
                        f"live file")
    state = {str(s).replace("\\", "/").split("/")[-1] for s in (state_patches or ())}
    recorded = patch.split("/")[-1] in state
    why = ("every line it adds also appears in the patch's own pre-image (the `-` and "
           "context lines of its hunks for this file), so it cannot be proved either "
           "way - each one is a re-written line, present with the patch or without it")
    sample = probe_candidates(added, limit=1)
    if sample:
        why += f" (its likeliest probe, {sample[0]!r}, is one of those re-written lines)"
    if recorded:
        why += (". The live deploy's own patch list records it as applied, but that "
                "list is a record of a past run, not of the bytes now in the file")
    return UNPROVEN, why


def patch_present(patch: str, target: str, added: Iterable[str], live_text: str,
                  table: Optional[dict] = None,
                  state_patches: Optional[Iterable[str]] = None,
                  pre_image: Optional[str] = None) -> bool:
    """True only when `patch_presence` PROVED the patch is already in the live file.

    Kept as the boolean face of the decision for callers that only need "is it done";
    anything that has to act on "not present" must use `patch_presence`, because
    UNPROVEN is not the same answer as ABSENT (see its docstring)."""
    state, _why = patch_presence(patch, target, added, live_text, table=table,
                                 state_patches=state_patches, pre_image=pre_image)
    return state == PRESENT


def insert_before_anchor(text: str, block_lines: Iterable[str], anchor: str,
                         *, where: str = "") -> str:
    """Insert one patch's added lines immediately before `anchor`, exactly once.

    The anchor must appear exactly once; zero or several occurrences is a refusal (a
    deploy that guesses is how a route lands in the wrong dispatch chain). The block
    keeps the patch's own bytes and gets a newline before it if the file lacks one."""
    anchor = str(anchor)
    if not anchor:
        raise Refused(f"{where}: no anchor text is configured")
    count = text.count(anchor)
    if count != 1:
        raise Refused(f"{where}: the anchor {anchor!r} appears {count} time(s) in the "
                      f"live file; expected exactly 1. Refusing rather than guessing.")
    block = "\n".join(str(l) for l in block_lines) + "\n"
    at = text.index(anchor)
    prefix = text[:at]
    if prefix and not prefix.endswith("\n"):
        prefix += "\n"
    return prefix + block + text[at:]


def _live_state_patches(live: Path) -> list:
    state = Path(live) / "_jarvis-state.json"
    try:
        doc = json.loads(state.read_text(encoding="utf-8"))
        items = doc.get("patchList") or []
        return [str(i if isinstance(i, str) else (i or {}).get("name") or "")
                for i in items if i]
    except Exception:                                         # noqa: BLE001
        return []


def plan_deltas(live: Path, patches: Iterable[str], *,
                show: Optional[Callable] = None, repo: Optional[Path] = None,
                ref: str = "origin/main", table: Optional[dict] = None,
                state_patches: Optional[Iterable[str]] = None,
                literals: bool = False) -> tuple:
    """(deltas, staged_texts, refusals) for the five patched files. Reads only.

    `show(repo, ref, "<patch>")` supplies the patch text (tests inject it).
    Each patch's presence is proved against its OWN pre-image (`patch_pre_image`), the
    text its hunks expect for the file - see `distinctive_added_lines` for why the
    published base cannot be that reference.
    The staged_texts dict holds a new copy for each changed file; nothing is written."""
    show = show or git_show
    repo = Path(repo) if repo is not None else Path(__file__).resolve().parent.parent
    table = DELTA_TABLE if table is None else table
    state = list(state_patches) if state_patches is not None else _live_state_patches(live)
    live_text = {}
    staged = {}

    for name in PATCHED_FILES:
        path = Path(live) / name
        if path.is_file():
            live_text[name] = path.read_text(encoding="utf-8", errors="surrogateescape")
        else:
            live_text[name] = ""
            staged[name] = ""       # recorded so a "missing patched file" is seen below

    deltas = []
    refusals = []
    missing_files = [n for n in PATCHED_FILES if not (Path(live) / n).is_file()]
    if missing_files:
        refusals.append("the live folder has no " + ", ".join(missing_files))
        return deltas, staged, refusals

    for patch in patches:
        raw = show(repo, ref, patch)          # patch text lives at backend/<patch>
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", errors="replace")
        files = parse_patch_files(raw)
        for target in PATCHED_FILES:
            added = (files.get(target) or {}).get("added") or []
            if not added:
                continue
            text = staged.get(target) or live_text[target]
            pre_image = patch_pre_image(raw, target)
            state_name, why = patch_presence(patch, target, added, text, table=table,
                                             state_patches=state, pre_image=pre_image)
            if state_name == PRESENT:
                deltas.append(DeltaAction(patch, target, "already"))
                continue
            if state_name == UNPROVEN:
                # NEVER applied on a guess. Inserting a block that may already be
                # there duplicates it; reporting "already" is the silent skip that
                # let cloud-escalate.patch pass a live file that had none of its
                # hunks. Neither answer is allowed, so nothing is staged and the
                # patch is named.
                refusals.append(
                    f"{patch} -> {target}: its presence cannot be proved either way - "
                    f"{why}. Refusing rather than guessing. Add a DELTA_TABLE entry "
                    f"(hunks/anchor + probes) for it, or check the live file by hand. "
                    f"{APPLY_HINT}")
                continue
            entry = (table.get(patch) or {}).get(target) or {}
            regions = entry.get("regions") or ()
            if regions:
                # A patch that changes SEVERAL disjoint regions of one file - the
                # 2026-10-23 card-expiry ruling's own docstring, the never-expires
                # set and its helper, and five call sites - cannot be carried by one
                # anchor insert: one block at one anchor would put unrelated code in
                # the wrong place. It is carried instead as an ordered list of region
                # pairs: each OLD block must appear in the file exactly once and is
                # replaced by that region's NEW block. A region whose own probes are
                # already there is skipped, so a second deploy is clean; any other
                # shape refuses the whole file rather than guessing.
                region_error = ""
                changed = False
                for region in regions:
                    try:
                        new_lines = _delta_lines(str(region.get("file") or ""))
                        old_lines = (_delta_lines(str(region.get("replace_file") or ""))
                                     if region.get("replace_file") else ())
                        r_probes = tuple(str(p) for p in (region.get("probes") or ()))
                    except Exception as exc:                      # noqa: BLE001
                        region_error = (f"{patch} -> {target}: the block file for "
                                        f"region {region.get('file')!r} could not be "
                                        f"read ({type(exc).__name__})")
                        break
                    if r_probes and all(p in text for p in r_probes):
                        continue
                    if not old_lines:
                        region_error = (f"{patch} -> {target}: region "
                                        f"{region.get('file')!r} has no old block; only "
                                        f"replace-shaped regions are supported here")
                        break
                    old = "\n".join(old_lines)
                    count = text.count(old)
                    if count != 1:
                        region_error = (
                            f"{patch} -> {target}: region {region.get('file')!r} "
                            f"(replacing {region.get('replace_file')!r}) has an old "
                            f"block that appears {count} time(s) in the live file; "
                            f"expected exactly 1. Refusing rather than guessing.")
                        break
                    text = text.replace(old, "\n".join(new_lines), 1)
                    changed = True
                if region_error:
                    refusals.append(region_error)
                    continue
                if changed and text != (staged.get(target) or live_text[target]):
                    staged[target] = text
                    deltas.append(DeltaAction(patch, target, "insert", (),
                                              f"{len(regions)} region(s)"))
                continue
            if entry.get("hunks"):
                # A patch that changes several disjoint regions of one file: its
                # own hunks ARE the regions. Each hunk's whole pre-image block is
                # replaced by its post-image block, in order; a hunk whose own
                # added lines are already in the file is skipped, so a second
                # deploy is clean and a partially deployed file finishes. Any
                # hunk whose pre-image block is missing or not exactly once
                # refuses the whole file - a shifted live HUD is never guessed at.
                # `adapted_hunks` is the one exception (no-deadline-cards.patch's
                # hunk 9): for a hunk whose live block the patch cannot match, its
                # own OLD -> NEW pair replaces the patch's two blocks. The pair's
                # `probes` decide "already there"; a block that is not exactly
                # once refuses the file, and an index the patch does not have
                # refuses it too rather than leaving the rule silently unused.
                hunks = patch_hunks(raw, target)
                if not hunks:
                    refusals.append(
                        f"{patch} -> {target}: its entry says hunks, but the patch "
                        f"has no hunk for this file; refusing to guess.")
                    continue
                adapted = entry.get("adapted_hunks") or {}
                unknown = sorted(set(adapted) - set(range(1, len(hunks) + 1)))
                if unknown:
                    refusals.append(
                        f"{patch} -> {target}: its entry adapts hunk(s) "
                        f"{', '.join(str(i) for i in unknown)} but the patch has "
                        f"{len(hunks)} hunk(s); refusing to guess.")
                    continue
                region_error = ""
                changed = False
                for index, hunk in enumerate(hunks, 1):
                    override = adapted.get(index) or {}
                    if override:
                        try:
                            new_lines = _delta_lines(str(override.get("file") or ""))
                            old_lines = _delta_lines(
                                str(override.get("replace_file") or ""))
                            own_probes = tuple(str(p) for p in
                                               (override.get("probes") or ()))
                        except Exception as exc:                  # noqa: BLE001
                            region_error = (
                                f"{patch} -> {target}: the block file for hunk "
                                f"{index} could not be read "
                                f"({type(exc).__name__}); refusing to guess.")
                            break
                        if own_probes and all(p in text for p in own_probes):
                            continue
                        old = "\n".join(old_lines)
                        new = "\n".join(new_lines)
                        label = (f"hunk {index}'s adapted pre-image block "
                                 f"(replacing {override.get('replace_file')!r})")
                        if old not in text:
                            # A live file OLDER than any copy of this block still
                            # holds the pristine pre-image the patch was cut
                            # against (the published base, or an install that
                            # predates the whole patch). There the patch's own
                            # hunk is the correct carrier, and taking it is not a
                            # guess: the adapted block must appear ZERO times and
                            # the patch's own pre-image EXACTLY once. The 2026-11-13
                            # github-tools case is the other shape (old block
                            # present once), and a half-edited file matches
                            # neither, so it still falls through to the refusal.
                            hunk_old = "\n".join(hunk["old"])
                            hunk_new = "\n".join(hunk["new"])
                            if (hunk_old and hunk_old != hunk_new
                                    and text.count(hunk_old) == 1):
                                text = text.replace(hunk_old, hunk_new, 1)
                                changed = True
                                continue
                    else:
                        old = "\n".join(hunk["old"])
                        new = "\n".join(hunk["new"])
                        added = [a for a in hunk["added"] if str(a).strip()]
                        # Already applied: every one of this hunk's OWN added lines
                        # is in the file AND its pre-image block is gone. Both
                        # halves are needed: a removal can re-add a line at a
                        # different indentation (feedback's `record_turn` call), so
                        # an added line may also appear in the pre-image - only a
                        # gone pre-image block proves the hunk was applied.
                        if added and all(a in text for a in added) and old not in text:
                            continue
                        label = f"hunk {index}'s pre-image block"
                    if not old or old == new:
                        region_error = (f"{patch} -> {target}: {label} has no "
                                        f"pre-image block to replace; refusing to guess.")
                        break
                    count = text.count(old)
                    if count != 1:
                        region_error = (
                            f"{patch} -> {target}: {label} appears {count} time(s) "
                            f"in the live file; expected exactly 1. Refusing rather "
                            f"than guessing. {APPLY_HINT}")
                        break
                    text = text.replace(old, new, 1)
                    changed = True
                if region_error:
                    refusals.append(region_error)
                    continue
                if changed and text != (staged.get(target) or live_text[target]):
                    staged[target] = text
                    deltas.append(DeltaAction(patch, target, "insert", (),
                                              f"{len(hunks)} hunk(s)"))
                continue
            anchor = entry.get("anchor") or ""
            if not anchor:
                refusals.append(
                    f"{patch} touches {target} and is not present, but there is no "
                    f"insertion rule for it. Add one to DELTA_TABLE (anchor + probes) "
                    f"after reading the patch; refusing to guess. {APPLY_HINT}")
                continue
            try:
                text = insert_before_anchor(text, added, anchor,
                                            where=f"{patch} -> {target}")
            except Refused as exc:
                refusals.append(str(exc))
                continue
            if text != (staged.get(target) or live_text[target]):
                staged[target] = text
                deltas.append(DeltaAction(patch, target, "insert", tuple(added), anchor))
    # Literal deltas: fixes that have no .patch of their own - the 2026-10-14
    # HUD fixes, and review ruling 8.2's guard change carried to jarvis_gate.py
    # (see DELTA_TABLE). They are processed after the stack so their anchors see
    # the same staged text, and only when the pick was not already made by a
    # patch of the same name. ANY of the five patched files may be named: a
    # literal entry is ONE block in ONE file, which is what keeps a change
    # touching two base files from needing new code (the HUD entries behave
    # exactly as they did before this loop was generalised).
    known = set(patches)
    literal_items = list(table.items()) if literals else ()
    for patch, targets in literal_items:
        if patch in known:
            continue
        for target, entry in targets.items():
            if target not in PATCHED_FILES:
                refusals.append(
                    f"{patch} -> {target}: a literal delta must name one of the "
                    f"five patched base files ({', '.join(PATCHED_FILES)}); "
                    f"refusing to guess.")
                continue
            lines = tuple(entry.get("lines") or ())
            if not lines and entry.get("file"):
                try:
                    lines = _delta_lines(str(entry["file"]))
                except Exception as exc:                      # noqa: BLE001
                    refusals.append(f"{patch} -> {target}: its block file could "
                                    f"not be read ({type(exc).__name__})")
                    continue
            if not lines:
                continue
            text = staged.get(target) or live_text.get(target, "")
            # A literal entry has no patch text, so there is no pre-image to prove
            # against: it MUST carry `probes` (all of them present = already there),
            # and an entry without them is refused below rather than matched loosely.
            literal_state, literal_why = patch_presence(
                patch, target, (), text, table=table, state_patches=state,
                pre_image=None)
            if literal_state == PRESENT:
                deltas.append(DeltaAction(patch, target, "already"))
                continue
            if literal_state == UNPROVEN:
                refusals.append(
                    f"{patch} -> {target}: its presence cannot be proved either way - "
                    f"{literal_why}. Refusing rather than guessing. Give the entry "
                    f"`probes` (post-image lines only it contains) so presence is "
                    f"proved. {APPLY_HINT}")
                continue
            old = str(entry.get("replace") or "")
            if not old and entry.get("replace_file"):
                try:
                    old = "\n".join(_delta_lines(str(entry["replace_file"])))
                except Exception as exc:                      # noqa: BLE001
                    refusals.append(f"{patch} -> {target}: its old block file "
                                    f"could not be read ({type(exc).__name__})")
                    continue
            try:
                if old:
                    count = text.count(old)
                    if count != 1:
                        raise Refused(
                            f"{patch} -> {target}: its old block appears "
                            f"{count} time(s) in the live file; expected exactly 1. "
                            f"Refusing rather than guessing.")
                    text = text.replace(old, "\n".join(lines), 1)
                else:
                    text = insert_before_anchor(text, lines, entry.get("anchor") or "",
                                                where=f"{patch} -> {target}")
            except Refused as exc:
                refusals.append(str(exc))
                continue
            if text != (staged.get(target) or live_text.get(target, "")):
                staged[target] = text
                deltas.append(DeltaAction(patch, target, "insert", tuple(lines),
                                          str(entry.get("anchor")
                                              or entry.get("replace_file") or "")))
    # Only files that really changed need staging/swapping.
    staged = {name: text for name, text in staged.items()
              if text != live_text.get(name, "")}
    if refusals:
        return deltas, {}, refusals
    return deltas, staged, []


# ---------------------------------------------------------------------------
#   The cross-file check: the pieces must fit together on the TARGET folder
# ---------------------------------------------------------------------------
#
# WHY THIS EXISTS (2026-11-18). The deploy at b8de6ef15 reported
# `RESULT: PASS - backend reconciled`, and minutes later the live app answered
# GET /api/presets with 503:
#
#     {"available": false, "error": "AttributeError: module 'jarvis_models'
#      has no attribute 'ollama_url_on_this_pc'"}
#
# Every shipped module imported fine; the CALL raised. The deploy had written
# `jarvis_router.py`, `jarvis_agent.py` and others, all byte-current - but they
# call `jarvis_models.ollama_url_on_this_pc()`, a function the published base
# gained in #1360, and the live `jarvis_models.py` is one of the five PATCHED
# base files this tool deliberately NEVER carries. Its live copy dated from
# 2026-10-19 (before #1360), so the call raised and the presets route died. "Every
# shipped file's bytes are current" is true and useless when the code calls
# across a file boundary the deploy does not own.
#
# So this step proves the pieces fit: for every module-level name a shipped
# Python module calls on one of the five `PATCHED_FILES`, the TARGET folder's copy
# of that patched file must bind the name. That is a static `hasattr`: the source
# is parsed and its module-level bindings collected, NEVER imported, because
# importing a module from the live folder is not a read - it executes the file
# (bytecode, config, background work) and a dry run must not do that.
#
# Only UNGUARDED calls are required. A call inside `try: ... except Exception:`
# or under a `getattr(...)` fallback is a dependency the shipped module itself
# handles - e.g. `jarvis_arbiter.py` calls `jarvis_gate.tier_of()` but falls back
# to `jarvis_gate._tiers()` - so a target that lacks it is not broken. Refusing
# on those would block every deploy for no live failure.
#
# The declared table is a checked-in snapshot of the derivation at this commit,
# pinned by `backend/test_reconcile_live_backend.py`. Every deploy ALSO derives
# from the ref's shipped bytes, so a new call in a future module is checked even
# if nobody remembers this file; the declaration is the floor that survives a
# failed/empty derivation and the place the 2026-11-18 incident is written down.

#: The five patched base files, as module stems. `PurePosixPath` keeps this honest
#: for a name with a dot in it that is not the extension.
_PATCHED_MODULE_STEMS = {PurePosixPath(name).stem: name for name in PATCHED_FILES}

#: Exception types that make a call a FALLBACK the shipped module owns, not a
#: requirement on the patched base file. A bare `except:` counts too (its handler
#: type is None).
_FALLBACK_HANDLERS = frozenset({
    "AttributeError", "Exception", "BaseException", "ImportError",
})


@dataclass(frozen=True)
class CrossFileDependency:
    """One module-level name a shipped module needs from a patched base file."""
    file: str                 # a PATCHED_FILES entry, e.g. "jarvis_models.py"
    name: str                 # e.g. "ollama_url_on_this_pc"
    callers: tuple = ()       # the $SHIPPED modules that call it without a fallback


@dataclass(frozen=True)
class CrossFileGap:
    """One required name the target folder's patched base file does not bind."""
    file: str
    name: str
    callers: tuple


#: The declared floor. Every entry was DERIVED from the shipped modules at this
#: commit (see `derive_cross_file_dependencies`); `ollama_url_on_this_pc` is first
#: because it is the measured 2026-11-18 incident. The pinning test in
#: `backend/test_reconcile_live_backend.py` fails, naming this table, when the
#: repository's shipped modules and this list stop agreeing - that is the reminder
#: to add a new dependency here. The deploy's own derivation would still check it,
#: but the pin keeps this table describing the repository instead of drifting.
#:
#: This is a floor, not an exhaustive inventory. A reference reached through a
#: module PASSED IN as a function parameter (e.g. `jarvis_intake.propose(extract,
#: ...)`, called with `jarvis_extract`) is not attributed to a patched file by a
#: static scan, and is deliberately not guessed at: a wrong requirement blocks a
#: deploy, and the ordinary call shape - which is the one the 2026-11-18 failure
#: had - is what this covers.
CROSS_FILE_DEPENDENCIES = (
    CrossFileDependency("jarvis_models.py", "ollama_url_on_this_pc"),
    CrossFileDependency("jarvis_gate.py", "check"),
    CrossFileDependency("jarvis_gate.py", "pending"),
    CrossFileDependency("jarvis_gate.py", "history"),
    CrossFileDependency("jarvis_models.py", "discover"),
    CrossFileDependency("jarvis_models.py", "probe_refusal"),
    CrossFileDependency("jarvis_models.py", "rollback"),
    CrossFileDependency("jarvis_models.py", "safe_ref"),
    CrossFileDependency("jarvis_models.py", "switch_to"),
    CrossFileDependency("jarvis_models.py", "OLLAMA"),
    CrossFileDependency("jarvis_models.py", "_get"),
    CrossFileDependency("jarvis_models.py", "_pull_lines"),
    CrossFileDependency("jarvis_models.py", "is_installed"),
    # 2026-12-26 (#2524): the welcome setup's model downloads go through the
    # existing download card, jarvis_models.install(ref).
    CrossFileDependency("jarvis_models.py", "install"),
)

#: One sentence appended to a cross-file refusal: the deploy is fail-closed here.
CROSS_FILE_RULE = (
    "A refusal, not a warning: a deploy that carries on ships a live "
    "AttributeError.")


def _module_bindings(tree: ast.Module) -> dict:
    """{local name: set of what it is bound to} for one module's source.

    A module imported (`import jarvis_models`, `import jarvis_models as M`) records
    the module root; anything else that binds a name (a variable, a function, a
    parameter, a loop target...) records `"<other>"`. Resolution only trusts a
    name whose WHOLE binding set is one patched module root, so a file that reuses
    `M` for `jarvis_models` in one function and `jarvis_memory` in another is
    skipped rather than guessed at - a false requirement is a deploy blocker, and
    this check is a floor, not the only line of defence.
    """
    bindings = {}

    def add(name, what):
        if name:
            bindings.setdefault(name, set()).add(what)

    def add_target(target):
        if isinstance(target, ast.Name):
            add(target.id, "<other>")
        elif isinstance(target, (ast.Tuple, ast.List)):
            for element in target.elts:
                add_target(element)
        elif isinstance(target, ast.Starred):
            add_target(target.value)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                add(alias.asname or root, root)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    add(alias.asname or alias.name, "<other>")
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                add_target(target)
        elif isinstance(node, ast.AugAssign):
            add_target(node.target)
        elif isinstance(node, ast.AnnAssign):
            add_target(node.target)
        elif isinstance(node, ast.NamedExpr):
            add_target(node.target)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            add(node.name, "<other>")
            arguments = node.args
            for argument in (list(arguments.posonlyargs) + list(arguments.args)
                             + list(arguments.kwonlyargs)):
                add(argument.arg, "<other>")
            if arguments.vararg:
                add(arguments.vararg.arg, "<other>")
            if arguments.kwarg:
                add(arguments.kwarg.arg, "<other>")
        elif isinstance(node, ast.ClassDef):
            add(node.name, "<other>")
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            add_target(node.target)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars is not None:
                    add_target(item.optional_vars)
        elif isinstance(node, ast.comprehension):
            add_target(node.target)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            add(node.name, "<other>")
    return bindings


def _handler_names(handler_type) -> tuple:
    """The exception names one `except` clause names, or ("",) for a bare except."""
    if handler_type is None:
        return ("",)
    if isinstance(handler_type, ast.Name):
        return (handler_type.id,)
    if isinstance(handler_type, ast.Tuple):
        names = tuple(element.id for element in handler_type.elts
                      if isinstance(element, ast.Name))
        return names or ("",)
    if isinstance(handler_type, ast.Attribute):
        return (handler_type.attr,)
    return ("",)


def _is_guarded(node, parents: dict) -> bool:
    """True when the shipped module itself handles this call's failure.

    An enclosing `try` whose handler catches AttributeError/Exception/BaseException
    (or a bare except), or an enclosing `getattr(...)`/`hasattr(...)` call, means
    the module owns the fallback: a target missing the name is not a failure there.
    """
    current = node
    while current in parents:
        parent = parents[current]
        if isinstance(parent, (getattr(ast, "TryStar", ast.Try), ast.Try)):
            for handler in parent.handlers:
                if any(name in _FALLBACK_HANDLERS or not name
                       for name in _handler_names(handler.type)):
                    return True
        if (isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name)
                and parent.func.id in ("getattr", "hasattr")):
            return True
        current = parent
    return False


def _resolved_patched_module(local: str, bindings: dict) -> str:
    """The PATCHED_FILES entry `local` names, or "" when it safely cannot be one."""
    roots = bindings.get(local) or set()
    if len(roots) != 1:
        return ""
    return _PATCHED_MODULE_STEMS.get(next(iter(roots)), "")


def derive_cross_file_dependencies(sources) -> tuple:
    """({(file, name): callers}, notes) from the shipped modules' own source.

    `sources` maps a shipped live name (e.g. "jarvis_agent.py") to its text or
    bytes. Only a `.py` file can call across a module boundary, and only an
    UNGUARDED reference becomes a requirement (see `_is_guarded`). A file that
    cannot be parsed is a NOTE, not a refusal: the declared floor is still checked,
    and this suite's pin fails on a shipped module that does not parse anyway.
    """
    found = {}
    notes = []
    for live_name in sorted(sources):
        if not str(live_name).endswith(".py"):
            continue
        text = sources[live_name]
        if isinstance(text, bytes):
            text = text.decode("utf-8", "replace")
        try:
            tree = ast.parse(text)
        except SyntaxError as exc:
            notes.append(f"{live_name}: not scanned ({exc.msg}); the declared "
                         f"dependencies are still checked")
            continue
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node
        bindings = _module_bindings(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                module_file = _resolved_patched_module(node.value.id, bindings)
                if not module_file or _is_guarded(node, parents):
                    continue
                found.setdefault((module_file, node.attr), set()).add(live_name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                module_file = _PATCHED_MODULE_STEMS.get(
                    node.module.split(".")[0], "")
                if not module_file or _is_guarded(node, parents):
                    continue
                for alias in node.names:
                    if alias.name != "*":
                        found.setdefault((module_file, alias.name),
                                         set()).add(live_name)
    return ({key: tuple(sorted(callers)) for key, callers in found.items()}, notes)


def cross_file_needs(ship_actions) -> tuple:
    """(requirements, notes) for a deploy: the declared floor + the ref's derivation.

    `ship_actions` are the plan's ShippedActions, whose `blob` is the ref's byte
    content for every shipped file - so this asks what the target folder will
    contain AFTER the deploy, not what the checkout says.
    """
    sources = {}
    for action in ship_actions:
        name = str(getattr(action, "live_name", ""))
        blob = getattr(action, "blob", None)
        if name.endswith(".py") and blob:
            sources[name] = blob
    derived, notes = derive_cross_file_dependencies(sources)
    needs = []
    seen = set()
    for declared in CROSS_FILE_DEPENDENCIES:
        callers = derived.get((declared.file, declared.name), ())
        needs.append(CrossFileDependency(declared.file, declared.name,
                                         tuple(sorted(callers))))
        seen.add((declared.file, declared.name))
    for key in sorted(derived):
        if key not in seen:
            needs.append(CrossFileDependency(key[0], key[1],
                                             tuple(sorted(derived[key]))))
    return needs, notes


def module_level_names(source: str) -> tuple:
    """(every name `hasattr(module, name)` can answer True for, why unprovable).

    Static, no import. Module-level bindings are collected from `def`/`class`,
    assignments (including inside a module-level `if`/`try`/`with`/loop), imports
    and `from`-imports. A module whose namespace is built dynamically - a
    `from ... import *`, a module-level `__getattr__`, a module-level
    `exec()`/`setattr()`/`globals()` call - cannot be proved to lack a name, and
    says so instead of guessing either way.
    """
    tree = ast.parse(source)
    names = set()
    unproven = ""

    def target_names(target):
        if isinstance(target, ast.Name):
            names.add(target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for element in target.elts:
                target_names(element)
        elif isinstance(target, ast.Starred):
            target_names(target.value)

    def book(body):
        nonlocal unproven
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.ClassDef)):
                names.add(node.name)
                if node.name == "__getattr__":
                    unproven = unproven or ("it defines a module-level "
                                            "__getattr__")
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    target_names(target)
            elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
                target_names(node.target)
            elif isinstance(node, ast.NamedExpr):
                target_names(node.target)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    names.add(alias.asname or alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name == "*":
                        unproven = unproven or ("it has a 'from ... import *'")
                    else:
                        names.add(alias.asname or alias.name)
            elif isinstance(node, (ast.If, ast.Try, ast.With, ast.For,
                                   ast.While, ast.AsyncWith, ast.AsyncFor,
                                   getattr(ast, "TryStar", ast.Try))):
                book(node.body)
                book(getattr(node, "orelse", ()) or ())
                book(getattr(node, "finalbody", ()) or ())
                for handler in getattr(node, "handlers", ()) or ():
                    book(handler.body)
            elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                func = node.value.func
                called = getattr(func, "id", "") or getattr(func, "attr", "")
                owner = getattr(getattr(func, "value", None), "id", "")
                if called in ("exec", "setattr") or owner == "globals":
                    unproven = unproven or ("it calls "
                                            "exec()/setattr()/globals() at "
                                            "module level")
    book(tree.body)
    return frozenset(names), unproven


def target_module_bindings(target: Path, file: str) -> tuple:
    """(the target folder's `file` names, "" or why they cannot be proved)."""
    path = Path(target) / file
    if not path.is_file():
        return frozenset(), f"the target folder has no {file}"
    try:
        source = path.read_text(encoding="utf-8", errors="surrogateescape")
    except OSError as exc:
        return frozenset(), f"{file} could not be read ({exc})"
    try:
        return module_level_names(source)
    except SyntaxError as exc:
        return frozenset(), (f"{file} is not valid Python "
                             f"({exc.msg}, line {exc.lineno})")


def cross_file_gaps(target: Path, needs) -> tuple:
    """(gaps, unproven) - required names the target folder cannot back.

    `unproven` is one line per patched file whose names could not be established;
    it is a refusal too, because a deploy that cannot prove the fit has no business
    printing PASS - the very lie this check exists to stop.
    """
    cache = {}
    gaps = []
    unproven = []
    unproven_files = set()
    for need in needs:
        if need.file not in cache:
            cache[need.file] = target_module_bindings(Path(target), need.file)
        names, why = cache[need.file]
        if need.name in names:
            continue
        if why:
            if need.file not in unproven_files:
                unproven.append(f"{need.file}: {why}")
                unproven_files.add(need.file)
            continue
        gaps.append(CrossFileGap(need.file, need.name, tuple(need.callers)))
    return gaps, unproven


def patches_writing_file(file: str, patches, *, repo: Path, ref: str,
                         show=None) -> tuple:
    """(the $PATCHES entries whose diff writes `file`, "" or why it was not read).

    Asked only when a refusal needs to name the patch that OWNS the file, so the
    cost of walking the patch stack lands on the failure path, not every run.
    """
    show = show or git_show
    owners = []
    try:
        for patch in patches:
            raw = show(Path(repo), ref, str(patch))
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", errors="replace")
            if file in parse_patch_files(raw):
                owners.append(str(patch))
    except Refused as exc:
        return [], str(exc)
    return owners, ""


def cross_file_refusal_lines(target: Path, gaps, unproven, *,
                             patches=(), repo: Optional[Path] = None,
                             ref: str = "", show=None) -> list:
    """The operator-facing refusal: the module, the function, the owning patch.

    One block, printed in full (never summarised away): every missing name with
    its unguarded callers, the patch stack entries that own each file, and the two
    documented ways out - apply the stack, or record the gap deliberately.
    """
    repo = Path(repo) if repo is not None else Path(__file__).resolve().parent.parent
    lines = [
        "CROSS-FILE CHECK - REFUSED (nothing has been written):",
        "  the target folder cannot back what this deploy ships, and this tool "
        "never",
        "  carries a patched base file - the patch stack owns them:",
    ]
    for gap in gaps:
        if gap.callers:
            lines.append(f"    {gap.file}: no module-level {gap.name!r} - called "
                         f"without a fallback by {len(gap.callers)} shipped "
                         f"module(s): {', '.join(gap.callers[:6])}"
                         + (" ..." if len(gap.callers) > 6 else ""))
        else:
            lines.append(f"    {gap.file}: no module-level {gap.name!r} - a "
                         f"declared cross-file dependency of the shipped modules")
    seen = set()
    for gap in gaps:
        if gap.file in seen:
            continue
        seen.add(gap.file)
        owners, why = patches_writing_file(gap.file, patches, repo=repo, ref=ref,
                                           show=show)
        if owners:
            lines.append(f"      the patch(es) that own {gap.file} in $PATCHES: "
                         + ", ".join(owners))
        elif why:
            lines.append(f"      the patch stack could not be read to name "
                         f"{gap.file}'s owner ({why})")
        else:
            lines.append(f"      no patch in $PATCHES writes {gap.file}; the "
                         f"published base owns it")
    for note in unproven:
        lines.append(f"    cannot prove: {note}")
    lines += [
        "  This is the 2026-11-18 live failure shape: every shipped file was",
        "  byte-current, the call raised AttributeError, and a route died. That",
        "  incident's own message was: module 'jarvis_models' has no attribute",
        "  'ollama_url_on_this_pc'. This run would deploy the same shape again.",
        "  What to do, then re-run this tool:",
        "    * apply the patch stack that owns the file: "
        "powershell -ExecutionPolicy Bypass",
        "      -File scripts/apply-patches.ps1 -BackendPath "
        f"\"{target}\" (then restart Atlas), or",
        "    * refresh that ONE file from the published base - the clean path:",
        "      py -3 tools/refresh_patched_base.py --backend-path "
        f"\"{target}\" --file <name> --apply",
        "      It proves the target is an older published base plus a replayable",
        "      patch set before it writes, backs the file up, refuses an edit it",
        "      cannot prove, and REPLACES an appended gap-repair block with the",
        "      published base's own definitions. A hand-written shim is NOT a way",
        "      out any more (review ruling, 2026-11-19): the two shims appended to",
        "      the live jarvis_models.py are temporary debt to clear, and no third",
        "      shim may be added.",
        "      Never make this deploy carry a patched-base file: copying the "
        "published base",
        "      over it would lose the patches' applied hunks. The refresh tool is",
        "      not this deploy - it rebuilds and proves the whole file first.",
        f"  {CROSS_FILE_RULE}",
    ]
    return lines


# ---------------------------------------------------------------------------
#   Rehearsal, backup and writing
# ---------------------------------------------------------------------------

def rehearse(staged: dict) -> list:
    """Compile every staged Python file with py_compile. Returns plain error sentences."""
    errors = []
    if not staged:
        return errors
    tmp = Path(tempfile.mkdtemp(prefix="reconcile-rehearsal-"))
    try:
        for name, text in sorted(staged.items()):
            if not name.endswith(".py"):
                continue
            path = tmp / name
            path.write_text(text, encoding="utf-8", errors="surrogateescape")
            try:
                py_compile.compile(str(path), doraise=True)
            except py_compile.PyCompileError as exc:
                errors.append(f"{name}: {exc.msg}")
            except Exception as exc:                          # noqa: BLE001
                errors.append(f"{name}: {type(exc).__name__}: {exc}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return errors


def _restore_entries(live: Path, root: Path, entries: list) -> tuple:
    """Restore one journal's entries, newest first. Returns (restored, removed, failures).

    The journal is the failure half of the deploy: every overwritten file has a
    copy under `backup_root`, every newly created file/dir has `existed: false`,
    and the live path is re-checked to stay under the live folder. A failed
    restore is reported per path; it never raises into the caller's report.
    """
    live = Path(live).resolve()
    root = Path(root)
    restored = removed = 0
    failures = []
    for entry in reversed(list(entries or [])):
        rel = str(entry.get("path") or "")
        try:
            target = (live / rel).resolve()
            if target != live and live not in target.parents:
                raise ValueError("journal path leaves the live folder")
            if entry.get("existed"):
                backup_rel = str(entry.get("backup") or "")
                if not backup_rel:
                    raise ValueError("journal entry has no backup copy")
                src = (root / backup_rel).resolve()
                if root.resolve() not in src.parents and src != root.resolve():
                    raise ValueError("journal backup path leaves the backup folder")
                if not src.exists():
                    raise FileNotFoundError(f"backup copy is missing: {backup_rel}")
                target.parent.mkdir(parents=True, exist_ok=True)
                if entry.get("kind") == "dir":
                    shutil.copytree(src, target, dirs_exist_ok=True)
                else:
                    shutil.copy2(src, target)
                restored += 1
            else:
                if target.exists():
                    if entry.get("kind") == "dir":
                        shutil.rmtree(target)
                    else:
                        target.unlink()
                    removed += 1
        except (OSError, ValueError) as exc:
            failures.append(f"{rel}: {exc}")
    return restored, removed, failures


def load_journal(backup_root: Path) -> dict:
    """Read one deploy journal. Raises Refused on anything unsafe or unreadable."""
    path = Path(backup_root) / JOURNAL_NAME
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise Refused(f"cannot read the deploy journal {path}: {exc}") from exc
    except ValueError as exc:
        raise Refused(f"the deploy journal {path} is not valid JSON: {exc}") from exc
    if not isinstance(doc, dict) or doc.get("version") != 1 \
            or not isinstance(doc.get("entries"), list):
        raise Refused(f"{path} is not a version-1 deploy journal")
    return doc


def rollback_backup(live: Path, backup_root: Path, out: Optional[Callable] = None) -> int:
    """Restore a finished/partial deploy from its journal. No live write planning."""
    out = out or print
    doc = load_journal(backup_root)
    expected = str(Path(doc.get("live") or ""))
    if expected and Path(expected).resolve() != Path(live).resolve():
        out(f"REFUSED: the journal was written for {expected}, not {Path(live).resolve()}")
        return 2
    restored, removed, failures = _restore_entries(live, Path(backup_root), doc["entries"])
    out(f"ROLLBACK: restored {restored} overwritten path(s), removed {removed} new path(s)")
    for failure in failures:
        out(f"FAIL  {failure}")
    if failures:
        out(f"ROLLBACK INCOMPLETE - {len(failures)} path(s) need attention; the backup "
            f"folder is still at {Path(backup_root)}")
        return 1
    out(f"ROLLBACK OK - the live folder is back to its pre-deploy state; journal at "
        f"{Path(backup_root) / JOURNAL_NAME}")
    return 0


class Backup:
    """One timestamped folder under the live backend: every overwritten byte kept,
    and a journal that can put the live folder back after a failed write.

    `start()` is called before the first live write (the deploy prints it); a
    direct `save()` still works for the unit tests and creates the folder lazily.
    """

    def __init__(self, live: Path, stamp: Optional[str] = None):
        self.live = Path(live)
        stamp = stamp or time.strftime("%Y%m%d-%H%M%S")
        self.root = self.live / f"{BACKUP_PREFIX}{stamp}"
        self.saved = []
        self.entries = []
        self.journal = self.root / JOURNAL_NAME
        self.started = False

    def start(self) -> Path:
        """Create the backup folder and an empty journal BEFORE any live write."""
        self.root.mkdir(parents=True, exist_ok=True)
        self.started = True
        self._flush()
        return self.root

    def _rel(self, path: Path) -> str:
        return Path(path).relative_to(self.live).as_posix()

    def _flush(self) -> None:
        if not self.started:
            self.root.mkdir(parents=True, exist_ok=True)
            self.started = True
        doc = {"version": 1, "live": str(self.live.resolve()), "entries": self.entries}
        tmp = self.journal.with_name(self.journal.name + ".tmp")
        tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        _replace(tmp, self.journal)

    def _remember(self, entry: dict) -> None:
        self.entries.append(entry)
        self._flush()

    def save(self, path: Path) -> Path:
        path = Path(path)
        rel = self._rel(path)
        dest = self.root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
        if rel not in self.saved:
            self.saved.append(rel)
        if not any(e.get("path") == rel and e.get("backup") for e in self.entries):
            self._remember({"path": rel, "existed": True, "backup": rel, "kind": "file"})
        return dest

    def save_dir(self, path: Path) -> Path:
        """Back up an existing directory before a plugin step overwrites/adds inside it."""
        path = Path(path)
        rel = self._rel(path)
        dest = self.root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(path, dest, dirs_exist_ok=True)
        if rel not in self.saved:
            self.saved.append(rel)
        self._remember({"path": rel, "existed": True, "backup": rel, "kind": "dir"})
        return dest

    def record_new(self, target: Path, *, directory: bool = False) -> None:
        """Record a path this run will CREATE (rollback removes it)."""
        rel = self._rel(target)
        if any(e.get("path") == rel for e in self.entries):
            return
        self._remember({"path": rel, "existed": False, "backup": None,
                        "kind": "dir" if directory else "file"})

    def rollback(self, out: Optional[Callable] = None) -> int:
        out = out or print
        restored, removed, failures = _restore_entries(self.live, self.root, self.entries)
        out(f"ROLLBACK: restored {restored} overwritten path(s), removed {removed} new path(s)")
        for failure in failures:
            out(f"FAIL  {failure}")
        if failures:
            out(f"ROLLBACK INCOMPLETE - the backup folder is {self.root}")
            return 1
        return 0


def apply_shipped(actions: Iterable[ShippedAction], live: Path,
                  backup: Backup, *, write: bool = True) -> tuple:
    """Write the add/update actions (bytes exact). Returns (written, names)."""
    written = []
    for action in actions:
        if action.status == "unchanged":
            continue
        target = Path(live) / action.live_name
        if not write:
            written.append(action.live_name)
            continue
        if target.exists():
            backup.save(target)          # back up what is being overwritten
        else:
            backup.record_new(target)    # a failed later step removes this file
        target.write_bytes(action.blob or b"")
        written.append(action.live_name)
    return written


def apply_deltas(staged: dict, live: Path, backup: Backup, *, write: bool = True) -> list:
    written = []
    for name, text in sorted(staged.items()):
        target = Path(live) / name
        if not write:
            written.append(name)
            continue
        backup.save(target)
        target.write_text(text, encoding="utf-8", errors="surrogateescape", newline="")
        written.append(name)
    return written


# ---------------------------------------------------------------------------
#   Pycache purge
# ---------------------------------------------------------------------------

def plan_pycache(live: Path) -> list:
    folder = Path(live) / "__pycache__"
    if not folder.is_dir():
        return []
    return sorted(folder.glob("*.pyc"))


def purge_pycache(live: Path, backup: Optional["Backup"] = None) -> list:
    deleted = []
    for path in plan_pycache(live):
        try:
            if backup is not None:
                backup.save(path)        # a rollback restores the bytecode too
            path.unlink()
            deleted.append(path.name)
        except OSError:
            pass
    return deleted


# ---------------------------------------------------------------------------
#   Ready plug-ins
# ---------------------------------------------------------------------------

def ready_plugins(repo: Path) -> tuple:
    """([names], [broken]) for plugins/ready/<name>/plugin.json; never raises."""
    root = Path(repo) / "plugins" / "ready"
    names, broken = [], []
    if not root.is_dir():
        return names, broken
    for child in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        manifest = child / "plugin.json"
        if not manifest.is_file():
            continue
        try:
            doc = json.loads(manifest.read_text(encoding="utf-8"))
        except Exception as exc:                              # noqa: BLE001
            broken.append(f"{child.name}: plugin.json will not parse ({type(exc).__name__})")
            continue
        if not isinstance(doc, dict) or not doc.get("module"):
            broken.append(f"{child.name}: plugin.json names no module")
            continue
        names.append(str(doc.get("name") or child.name))
    return names, broken


def plan_plugins(live: Path, repo: Path) -> tuple:
    """(missing, present, broken, hud_wired). `hud_wired` is the safety guard.

    A ready folder is skipped when the live HUD already calls `<module>.install(...)`:
    the patch stack wired that feature, and letting jarvis_plugins.install() call the
    same module a second time would double-wire it for no gain."""
    names, broken = ready_plugins(repo)
    present, hud_wired = [], []
    live_hud = ""
    try:
        live_hud = (Path(live) / "jarvis_hud.py").read_text(encoding="utf-8",
                                                            errors="surrogateescape")
    except Exception:                                         # noqa: BLE001
        live_hud = ""
    manifest_module = {}
    for name in names:
        manifest = Path(repo) / "plugins" / "ready" / name / "plugin.json"
        try:
            manifest_module[name] = str(json.loads(
                manifest.read_text(encoding="utf-8")).get("module") or "")
        except Exception:                                     # noqa: BLE001
            manifest_module[name] = ""
        if (Path(live) / "jarvis_plugins" / name).is_dir():
            present.append(name)
        elif manifest_module[name] and f"{manifest_module[name]}.install(" in live_hud:
            hud_wired.append(name)
    missing = [n for n in names if n not in present and n not in hud_wired]
    return missing, present, broken, hud_wired


def _powershell() -> str:
    for exe in ("powershell", "powershell.exe", "pwsh", "pwsh.exe"):
        found = shutil.which(exe)
        if found:
            return found
    return ""


def add_plugin(repo: Path, live: Path, name: str,
               runner: Optional[Callable] = None) -> tuple:
    """Run scripts/add-plugin.ps1 for one ready plug-in. Returns (ok, one-line why)."""
    runner = runner or (lambda argv, cwd=None: subprocess.run(
        argv, cwd=str(cwd) if cwd else None, capture_output=True, text=True, timeout=180))
    exe = _powershell()
    if not exe:
        return False, "no PowerShell found (scripts/add-plugin.ps1 needs it)"
    script = Path(repo) / "scripts" / "add-plugin.ps1"
    if not script.is_file():
        return False, "scripts/add-plugin.ps1 is not in this repository"
    argv = [exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", str(script), "-BackendPath", str(live), "-Name", name]
    try:
        proc = runner(argv, cwd=repo)
    except Exception as exc:                                  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"
    out = ((getattr(proc, "stdout", "") or "") + (getattr(proc, "stderr", "") or "")).strip()
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    # Check the script's own status line, not these words anywhere in the text:
    # a plug-in's one-line summary is printed after it is added and may use
    # them in prose. `smart-memory` says "skip passing questions" - a substring
    # test marked its successful add as FAILED and rolled the whole update
    # back (measured 2026-12-16). add-plugin.ps1 starts its status lines with
    # `added`, `replaced`, `SKIP` or `FAIL`; the anchored first word is the
    # verdict, and a non-zero exit is a failure even if its words do not say so.
    status = next((line for line in lines
                   if line.split(None, 1)[0].upper() in ("SKIP", "FAIL")), "")
    code = int(getattr(proc, "returncode", 1) or 0)
    if code != 0:
        return False, status or (lines[-1] if lines else f"exit {code}")
    if status:
        return False, status
    return True, (lines[0] if lines else "added")


# ---------------------------------------------------------------------------
#   Route probes (read-only; the token is never printed)
# ---------------------------------------------------------------------------

class ProbeError(Exception):
    pass


def read_token(live: Path, runner: Optional[Callable] = None) -> str:
    """`python jarvis_token_store.py show` in the live folder. Never printed or logged."""
    runner = runner or (lambda argv, cwd=None: subprocess.run(
        argv, cwd=str(cwd) if cwd else None, capture_output=True, text=True, timeout=30))
    script = Path(live) / "jarvis_token_store.py"
    if not script.is_file():
        raise ProbeError("jarvis_token_store.py is not in the live folder")
    try:
        proc = runner([sys.executable or "python", "jarvis_token_store.py", "show"],
                      cwd=live)
    except Exception as exc:                                  # noqa: BLE001
        raise ProbeError(f"could not read the token ({type(exc).__name__})") from exc
    if int(getattr(proc, "returncode", 1) or 0) != 0:
        raise ProbeError("jarvis_token_store.py show did not succeed")
    token = (getattr(proc, "stdout", "") or "").strip()
    if not token:
        raise ProbeError("jarvis_token_store.py show printed no token")
    return token


def probe_http(url: str, method: str = "GET", body: Optional[dict] = None,
               token: str = "", timeout: float = 10.0) -> tuple:
    """(status, payload). Raises ProbeError only when no HTTP answer arrived."""
    import urllib.error
    import urllib.request
    data = None
    headers = {CLIENT_HEADER: CLIENT_VALUE, "Accept": "application/json"}
    if token:
        headers[TOKEN_HEADER] = token
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method=str(method).upper())
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            raw = answer.read()
            status = int(answer.status)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        status = int(exc.code)
    except Exception as exc:                                  # noqa: BLE001
        raise ProbeError(f"no answer from {url} ({type(exc).__name__})") from exc
    try:
        payload = json.loads(raw.decode("utf-8", "replace") or "{}")
    except ValueError:
        payload = (raw or b"").decode("utf-8", "replace")
    return status, payload


def _hud_port(live: Path) -> int:
    try:
        text = (Path(live) / "jarvis_hud.py").read_text(encoding="utf-8",
                                                        errors="surrogateescape")
        match = re.search(r'JARVIS_HUD_PORT"\s*,\s*"(\d+)"', text)
        if match:
            return int(match.group(1))
    except Exception:                                         # noqa: BLE001
        pass
    return 4719


def _app_control_absent(live: Path) -> bool:
    try:
        text = (Path(live) / "jarvis-framework.toml").read_text(encoding="utf-8")
        return re.search(r"(?m)^\s*\[app_control\]\s*$", text) is None
    except Exception:                                         # noqa: BLE001
        return True


def run_probes(live: Path, base_url: str = "", *,
               client: Optional[Callable] = None,
               token_reader: Optional[Callable] = None,
               out: Optional[Callable] = None) -> int:
    """PASS/FAIL/SKIP per probe. Returns the number of FAILED expected probes."""
    client = client or probe_http
    token_reader = token_reader or read_token
    out = out or print
    base = (base_url or f"http://127.0.0.1:{_hud_port(live)}").rstrip("/")
    try:
        token = token_reader(live)
    except ProbeError as exc:
        out(f"FAIL  token: {exc}")
        return 1

    probes = []   # (name, method, path, body, expected status, extra check or None)
    probes.append(("setup", "GET", "/api/setup", None, 200, None))
    media_index = Path(live) / "jarvis_plugins" / "media-index"
    if media_index.is_dir() and not (media_index / "disabled").exists():
        probes.append(("media-index", "GET", "/api/media-index", None, 200, None))
    else:
        probes.append(("media-index", "", "", None, None,
                       "the media-index plug-in is not installed or is switched off"))
    if _app_control_absent(live):
        probes.append(("app-control", "POST", "/api/app-control/run", {}, 409, None))
    else:
        probes.append(("app-control", "", "", None, None,
                       "[app_control] is present, so 409-when-off is not the expectation"))

    def voice_ok(payload) -> bool:
        return (isinstance(payload, dict) and isinstance(payload.get("gate"), dict)
                and "training" in payload["gate"])

    probes.append(("voice", "GET", "/api/voice/status", None, 200, voice_ok))

    failed = 0
    for name, method, path, body, expected, extra in probes:
        if not method:
            out(f"SKIP  {name}: {extra}")
            continue
        url = base + path
        try:
            status, payload = client(url, method, body, token)
        except ProbeError as exc:
            out(f"FAIL  {name}: {exc}")
            failed += 1
            continue
        ok = status == expected and (extra is None or extra(payload))
        detail = f"{method} {path} -> {status} (expected {expected})"
        if extra is not None and status == expected and not ok:
            detail += "; response shape did not match"
        out(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed += 1
    return failed


# ---------------------------------------------------------------------------
#   The deploy itself
# ---------------------------------------------------------------------------

def _summ(out, label, items, limit=12):
    if not items:
        out(f"  {label}: none")
        return
    out(f"  {label}: {len(items)}")
    for item in items[:limit]:
        out(f"      {item}")
    if len(items) > limit:
        out(f"      ... and {len(items) - limit} more")


# ---------------------------------------------------------------------------
#   Release markers: the shared VERSION and the backend's beside-files
# ---------------------------------------------------------------------------

def desktop_exe_path(override=None) -> Path:
    """An explicit override, else JARVIS_DESKTOP_EXE, else the installed default."""
    if override:
        return Path(override)
    env = os.environ.get(DESKTOP_EXE_ENV, "").strip()
    return Path(env) if env else DEFAULT_DESKTOP_EXE


def read_desktop_version(path) -> Optional[str]:
    """The installed desktop's FileVersion, read-only, or None when it is not there.

    This is the value the in-app updater writes into the live `VERSION`, so it is
    the same value the desktop HUD compares against. Windows only; on any other
    host, or when the file/field is absent, it returns None and the caller reports
    `VERSION: skipped (no installed desktop)` rather than guessing."""
    path = Path(path)
    if os.name != "nt" or not path.is_file():
        return None
    exe = _powershell()
    if not exe:
        return None
    quoted = str(path).replace("'", "''")
    script = f"(Get-Item -LiteralPath '{quoted}').VersionInfo.FileVersion"
    try:
        proc = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", script],
                              capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    value = (proc.stdout or "").strip()
    return value or None


def source_commit_blob(commit: str, ref: str, *, version: str = "") -> bytes:
    """The `SOURCE-COMMIT` bytes for one deploy: the commit, its ref, and VERSION.

    Deterministic, because the tool's second run must plan nothing: the same
    commit, ref and version always produce the same bytes, so a repeated apply
    sees the file "unchanged". No timestamp - the commit is the fact, and a
    clock would only make every run write again.

    `version` is the `VERSION` value this same run wrote, so the reader can
    tell a record left behind by an older deploy from the current one.
    """
    commit = str(commit or "").strip().lower()
    if not _SOURCE_SHA.match(commit):
        raise Refused(f"the source commit {commit!r} is not a commit this record may name")
    doc = {"schema": SOURCE_COMMIT_SCHEMA, "commit": commit,
           "ref": str(ref or "").strip(), "version": str(version or "").strip()}
    return (json.dumps(doc, sort_keys=True, indent=2) + "\n").encode("utf-8")


# ---------------------------------------------------------------------------
#   The deploy manifest: a content-hash record of what a deploy wrote (ruling 4)
# ---------------------------------------------------------------------------

def manifest_canonical(files: dict) -> str:
    """The canonical pairing string a manifest's `manifest_sha256` is built from.

    Deterministic ON PURPOSE: the file map sorted by leaf name, one
    `<leaf> <sha256> <size>` line per file, each line newline-terminated. Two
    runs over the same bytes produce the same `manifest_sha256`, and a reader can
    recompute the seal from the manifest's own `files` map alone - which is what
    makes the marker tamper-evident (a changed hash, size or leaf list changes
    the canonical string and the recomputed digest with it).
    """
    return "".join(f"{leaf} {files[leaf]['sha256']} {files[leaf]['size']}\n"
                   for leaf in sorted(files))


def manifest_digest(files: dict) -> str:
    """sha256 of the canonical pairing string - the manifest's own seal."""
    return hashlib.sha256(manifest_canonical(files).encode("utf-8")).hexdigest()


def file_fingerprint(data: bytes) -> dict:
    """One live file's `{"size", "sha256"}`, the only shape the files map holds."""
    data = bytes(data or b"")
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def build_deploy_manifest(commit: str, version: str, files: dict) -> bytes:
    """The manifest's bytes for one deploy: deterministic, no timestamp.

    The shape is ruling 4's: `{"commit", "version", "files", "manifest_sha256"}`,
    where `files` maps each managed live leaf to `{"size", "sha256"}` and
    `manifest_sha256` is `manifest_digest(files)`. The fields are written in that
    order and the leaves are inserted sorted, so the same commit, version and
    bytes always produce the same file - a second apply plans "unchanged" and a
    timestamped record is exactly what this is NOT.

    Refuses rather than writing a record it cannot stand behind: a non-commit, an
    empty version, a non-integer size or a non-sha256 digest.
    """
    commit = str(commit or "").strip().lower()
    if not _SOURCE_SHA.match(commit):
        raise Refused(f"the manifest will not name {commit!r} as the commit")
    version = str(version or "").strip()
    if not version:
        raise Refused("the manifest will not name an empty VERSION")
    clean = {}
    for leaf in sorted(files):
        entry = files[leaf] or {}
        size = entry.get("size")
        digest = str(entry.get("sha256") or "").lower()
        if not isinstance(leaf, str) or not leaf or "/" in leaf or "\\" in leaf:
            raise Refused(f"the manifest will not list {leaf!r} - a managed file "
                          "is named by its leaf name and nothing else")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise Refused(f"the manifest has no usable size for {leaf!r}")
        if not _MANIFEST_SHA.match(digest):
            raise Refused(f"the manifest has no usable sha256 for {leaf!r}")
        clean[leaf] = {"size": size, "sha256": digest}
    if not clean:
        raise Refused("the manifest would list no managed file")
    doc = {"commit": commit, "version": version, "files": clean,
           "manifest_sha256": manifest_digest(clean)}
    return (json.dumps(doc, indent=2) + "\n").encode("utf-8")


def read_deploy_manifest(live) -> dict:
    """Read and validate `<live>/DEPLOY-MANIFEST`; never raise, never guess.

    Returns `{"present": bool, "ok": bool, "why": str, "doc": dict or None,
    "files": {leaf: {"size", "sha256"}}}`. `ok` is True only when the file IS
    this tool's own shape AND its `manifest_sha256` recomputes from its own
    `files` map; every other state is `present: True, ok: False` with its own
    words in `why` (a corrupt marker is named, never treated as "no manifest").
    A missing file is `present: False` and is not an error: an install from
    before this ruling has no manifest, and `SOURCE-COMMIT` stays its evidence.

    "NEVER RAISE" includes bytes that are not UTF-8: a file whose bytes cannot
    be decoded is a corrupt marker with its own `why`, not an exception (it is
    named the same way as a manifest that is not JSON - a `UnicodeDecodeError`
    is a `ValueError`, and the read itself is caught here rather than left to
    the caller).

    `files` is returned even when `ok` is False if it could be read, so a caller
    can say how much of the record was usable; it is only trusted when `ok`.
    """
    path = Path(live) / DEPLOY_MANIFEST
    if not path.is_file():
        return {"present": False, "ok": False, "why": "", "doc": None, "files": {}}
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return {"present": True, "ok": False,
                "why": f"{DEPLOY_MANIFEST} cannot be read ({exc})",
                "doc": None, "files": {}}
    try:
        doc = json.loads(raw)
    except ValueError as exc:
        return {"present": True, "ok": False,
                "why": f"{DEPLOY_MANIFEST} is not JSON ({exc})",
                "doc": None, "files": {}}
    if not isinstance(doc, dict):
        return {"present": True, "ok": False,
                "why": f"{DEPLOY_MANIFEST} is not a JSON object",
                "doc": None, "files": {}}
    files = doc.get("files")
    checked, why = {}, ""
    if not isinstance(files, dict) or not files:
        why = f"{DEPLOY_MANIFEST} has no 'files' map"
    else:
        for leaf, entry in files.items():
            if not isinstance(leaf, str) or not leaf or "/" in leaf or "\\" in leaf:
                why = (f"{DEPLOY_MANIFEST}'s files map names {leaf!r}, which is not "
                       "a leaf name beside the backend")
                break
            if not isinstance(entry, dict):
                why = f"{DEPLOY_MANIFEST} has no size/hash record for {leaf!r}"
                break
            size = entry.get("size")
            digest = entry.get("sha256")
            if not isinstance(size, int) or isinstance(size, bool) or size < 0:
                why = f"{DEPLOY_MANIFEST}'s size for {leaf!r} is not a byte count"
                break
            if not isinstance(digest, str) or not _MANIFEST_SHA.match(digest.lower()):
                why = f"{DEPLOY_MANIFEST}'s sha256 for {leaf!r} is not a sha256"
                break
            checked[leaf] = {"size": size, "sha256": digest.lower()}
    commit = doc.get("commit")
    version = doc.get("version")
    sealed = doc.get("manifest_sha256")
    if not why and (not isinstance(commit, str)
                    or not _SOURCE_SHA.match(commit.strip().lower())):
        why = f"{DEPLOY_MANIFEST}'s commit is not a commit"
    if not why and (not isinstance(version, str) or not version.strip()):
        why = f"{DEPLOY_MANIFEST} names no VERSION"
    if not why and (not isinstance(sealed, str)
                    or not _MANIFEST_SHA.match(sealed.lower())):
        why = f"{DEPLOY_MANIFEST} carries no manifest_sha256"
    if not why and sealed.lower() != manifest_digest(checked):
        why = (f"{DEPLOY_MANIFEST}'s manifest_sha256 does not recompute from its "
               "own files map - the record has been altered")
    return {"present": True, "ok": bool(checked) and not why, "why": why,
            "doc": doc, "files": checked}


def plan_release_files(repo: Path, ref: str, live: Path, *, desktop_exe=None,
                       version_reader: Optional[Callable] = None,
                       show: Optional[Callable] = None,
                       source_sha: str = "", source_why: str = "") -> list:
    """Plan the VERSION marker, the source commit, and the non-`$SHIPPED` beside-files.

    The VERSION value comes ONLY from the installed desktop's FileVersion. The
    repository's own root `VERSION` (0.2.0) is a different marker and is never
    read. The beside bytes come from `--ref:backend/<name>`, the same ref every
    shipped module comes from, so a deploy cannot mix two trees.

    `source_sha` is the commit `--ref` names, resolved by the caller (it already
    resolves it for the ref guard). It is written beside `VERSION` so the
    backend can say which commit it came from; an empty one is reported as
    "skipped" with `source_why` and nothing is written - never a guessed sha.

    WHY THE OTHER BESIDE ENTRIES ARE NOT HERE, one line each (they are the
    `BESIDE_ROUTE_NEVER` rows of `backend/_where.py`'s `BESIDE_SHIPPED`):
      * `jarvis-framework.toml` - the OWNER'S settings; the base carries a
        TEMPLATE, and a deploy must not overwrite his choices.
      * `_where.py` - derived for the base as this repository's copy plus
        `BASE_WHERE_TRAILER`, and never carried by a deploy: the patcher does
        not ship it, and the base's `import_history.py` falls back to its own
        folder when it is absent, so copying it here would only drop the trailer.
      * `jarvis-visual-spec.json` - re-taken from the owner's live folder, so this
        repository holds no copy to compare against.
"""
    show = show or git_show
    read_version = version_reader or read_desktop_version
    actions = []
    version = read_version(desktop_exe_path(desktop_exe))
    version = str(version).strip() if version else ""
    target = Path(live) / "VERSION"
    if not version:
        actions.append(ReleaseAction("VERSION", "skip", detail="no installed desktop"))
    else:
        old = ""
        if target.is_file():
            old = target.read_text(encoding="utf-8", errors="replace").strip()
        if old == version:
            actions.append(ReleaseAction("VERSION", "unchanged", old=old))
        else:
            # No trailing newline: the updater's file and the HUD's read are the
            # bare version, and the owner's live file is 7 bytes for "0.2.433".
            actions.append(ReleaseAction("VERSION", "write",
                                         version.encode("utf-8"), old=old))
    # The commit the bytes came from, beside the version, for the same reason
    # the version is written at all: a deploy that leaves the pieces unable to
    # say which commit they are is how three pieces came to sit at three
    # commits with nothing saying so (Q8, 2026-11-15).
    target = Path(live) / SOURCE_COMMIT
    sha = str(source_sha or "").strip().lower()
    if not _SOURCE_SHA.match(sha):
        actions.append(ReleaseAction(SOURCE_COMMIT, "skip",
                                     detail=source_why or "the commit could not be read"))
    else:
        blob = source_commit_blob(sha, ref, version=version)
        if target.is_file() and target.read_bytes() == blob:
            actions.append(ReleaseAction(SOURCE_COMMIT, "unchanged", old=sha, commit=sha))
        else:
            old = ""
            if target.is_file():
                try:
                    # For the report only: what the old record named, if it did.
                    old = str(json.loads(target.read_text(encoding="utf-8")).get("commit") or "")
                except (OSError, ValueError, AttributeError):
                    old = ""
            actions.append(ReleaseAction(SOURCE_COMMIT, "write", blob, old=old, commit=sha))
    for name in BESIDE_DEPLOY_FILES:
        blob = show(repo, ref, name)
        target = Path(live) / name
        if target.is_file() and target.read_bytes() == blob:
            actions.append(ReleaseAction(name, "unchanged"))
        else:
            actions.append(ReleaseAction(name, "write", blob))
    return actions


def release_lines(actions: Iterable[ReleaseAction], *, done: bool = False) -> list:
    """The separately-reported lines; `done` says a real apply finished the writes."""
    lines = []
    for action in actions:
        if action.name == "VERSION":
            if action.status == "skip":
                lines.append(f"VERSION: skipped ({action.detail})")
            elif action.status == "unchanged":
                lines.append(f"VERSION: unchanged {action.old}")
            elif done:
                lines.append(f"VERSION: wrote {action.blob.decode('utf-8')} "
                             f"(was {action.old or 'nothing'}, from the installed desktop)")
            else:
                lines.append(f"VERSION: would write {action.blob.decode('utf-8')} "
                             f"(now {action.old or 'nothing'})")
        elif action.name == SOURCE_COMMIT:
            short = action.commit[:12]
            if action.status == "skip":
                lines.append(f"SOURCE-COMMIT: skipped ({action.detail})")
            elif action.status == "unchanged":
                lines.append(f"SOURCE-COMMIT: unchanged {short}")
            elif done:
                lines.append(f"SOURCE-COMMIT: wrote {short} (the commit these bytes came "
                             f"from, beside VERSION)")
            else:
                lines.append(f"SOURCE-COMMIT: would write {short} (the commit these bytes "
                             f"come from)")
        elif action.status == "unchanged":
            lines.append(f"BESIDE: unchanged {action.name}")
        elif done:
            lines.append(f"BESIDE: wrote {action.name}")
        else:
            lines.append(f"BESIDE: would write {action.name}")
    return lines


def release_write_count(actions: Iterable[ReleaseAction]) -> int:
    """How many release-marker files this run would write, for the formula.

    One per beside file whose bytes differ from the ref's, plus `SOURCE-COMMIT`
    when it is not already the commit/ref/version record this run would write,
    plus the VERSION when it differs from the installed desktop's FileVersion -
    and 0 when they are all unchanged. These are the `beside + version` terms of
    the runbook's `add + update + insert + beside + version` count: a skipped
    VERSION (no installed desktop) or a skipped SOURCE-COMMIT (no readable
    commit) writes nothing and counts 0, never 1."""
    return sum(1 for action in actions if action.status == "write")


def planned_managed_bytes(plan: Plan, live) -> dict:
    """The post-write bytes of every live file this deploy manages, by leaf name.

    The manifest's coverage, exactly: every `$SHIPPED` leaf, every live file the
    HUD deltas touch (the patched base files, when this run manages them - the
    owner's first live manifest, 2026-11-21, listed all five), and the release
    markers this run writes or leaves in place (`VERSION`, `SOURCE-COMMIT`, the
    beside-files). A patched base file the run manages nothing in is not a leaf
    of that run's manifest, so a hermetic fixture without the delta lists four.
    The owner's own `jarvis-framework.toml`, the live-only look spec and the
    plug-in folders are deliberately NOT in it (this tool does not manage them).
    Raises `OSError` when a file the plan says is unchanged cannot be read - the
    manifest may never describe a file it could not see.
    """
    live = Path(live)
    files = {}
    # The bytes the INSTALL copies there - `action.blob`, the source this deploy
    # would put in the live folder - never a re-read of whatever the live folder
    # holds now. "unchanged" was decided by comparing the live file with
    # `action.blob` byte for byte (`plan_shipped`), so the source blob is the
    # honest hash; re-reading the live file would let one that drifted after that
    # comparison have its own stale bytes blessed by the record.
    for action in plan.shipped:
        files[action.live_name] = action.blob or b""
    for delta in plan.deltas:
        name = str(delta.file)
        if name in plan.staged:
            files[name] = plan.staged[name].encode("utf-8", "surrogateescape")
        else:
            files[name] = (live / name).read_bytes()
    for action in plan.release:
        if action.status == "skip":
            continue
        if action.status == "unchanged":
            files[action.name] = (live / action.name).read_bytes()
        else:
            files[action.name] = action.blob or b""
    return files


def plan_deploy_manifest(plan: Plan, live) -> ManifestAction:
    """Plan the content-hash manifest this run will write LAST (ruling 4).

    The bytes are PLANNED here, before the writes, so `PLANNED CHANGES` and a
    dry run can report them and a second apply sees them unchanged - but the
    write itself happens only after the deploy has written and proved the live
    files (`apply_deploy_manifest`). The plan is built from the post-write bytes
    the plan itself names: the source blob every `$SHIPPED` and `write` action
    carries, the staged HUD text, or - for a release marker or delta file this run
    leaves untouched, where no other copy exists - the live bytes.

    No manifest is planned when the deploy cannot state what it deployed - no
    readable commit (`SOURCE-COMMIT` skipped) or no installed desktop's `VERSION`
    - because a manifest's whole value is that pairing, and an invented one is
    exactly the guess this tool never makes. It says so on its own line instead.
    """
    live = Path(live)
    commit = ""
    for action in plan.release:
        if action.name == SOURCE_COMMIT and action.status != "skip":
            commit = str(action.commit or "").strip().lower()
    version = ""
    version_known = False
    for action in plan.release:
        if action.name != "VERSION" or action.status == "skip":
            continue
        version_known = True
        if action.status == "write":
            version = (action.blob or b"").decode("utf-8", "replace").strip()
        else:
            version = str(action.old or "").strip()
    if not commit:
        return ManifestAction("skip", detail="no readable commit "
                              "(the deploy's SOURCE-COMMIT was skipped)")
    if not version:
        return ManifestAction("skip", detail="no readable VERSION "
                              "(the installed desktop's version was not available)")
    try:
        files = {leaf: file_fingerprint(data)
                 for leaf, data in planned_managed_bytes(plan, live).items()}
        blob = build_deploy_manifest(commit, version, files)
    except (OSError, Refused) as exc:
        return ManifestAction("skip",
                              detail=f"the managed live files could not be read ({exc})")
    unchanged = False
    try:
        target = live / DEPLOY_MANIFEST
        unchanged = target.is_file() and target.read_bytes() == blob
    except OSError:
        unchanged = False
    return ManifestAction("unchanged" if unchanged else "write", blob=blob,
                          files=len(files), digest=manifest_digest(files),
                          names=tuple(sorted(files)), commit=commit, version=version)


def manifest_write_count(plan: Plan) -> int:
    """1 when this run must write `DEPLOY-MANIFEST`, 0 when it is already there."""
    manifest = getattr(plan, "manifest", None)
    return 1 if manifest is not None and manifest.status == "write" else 0


def manifest_lines(action: Optional[ManifestAction], *, done: bool = False) -> list:
    """The one `DEPLOY-MANIFEST:` line, in the same shape as the marker lines."""
    if action is None:
        return []
    if action.status == "skip":
        return [f"{DEPLOY_MANIFEST}: skipped ({action.detail})"]
    shape = (f"{action.files} file(s) hashed, manifest_sha256 "
             f"{action.digest[:12]}")
    if action.status == "unchanged":
        return [f"{DEPLOY_MANIFEST}: unchanged ({shape})"]
    if done:
        return [f"{DEPLOY_MANIFEST}: wrote ({shape})"]
    return [f"{DEPLOY_MANIFEST}: would write ({shape})"]


def apply_deploy_manifest(action: ManifestAction, live, backup: Backup) -> dict:
    """Write the planned manifest LAST, after proving the bytes it records.

    The record was built from the bytes the install copies there (the plan's own
    source blobs), so it is never re-derived from the live folder - that would let
    a stale live file have its own stale hash blessed. Every managed leaf is
    re-read and compared with the planned record instead: a file that is not
    those bytes is a failure that NAMES it, with its live size and modified time,
    and says it is not installed. The old manifest (when there is one) is backed up
    first, the new bytes go to a sibling temp file that is renamed into place, and
    the write is read back before it is claimed. Returns `{"ok": bool, "why": str}`.
    """
    live = Path(live)
    try:
        planned = json.loads(action.blob.decode("utf-8"))["files"]
    except (AttributeError, KeyError, TypeError, UnicodeDecodeError, ValueError):
        return {"ok": False, "why": "the planned record is not the manifest this "
                                    "run built"}
    stale = []
    try:
        for leaf in action.names:
            target = live / leaf
            data = target.read_bytes()
            want = planned.get(leaf) or {}
            if (file_fingerprint(data)
                    != {"size": want.get("size"), "sha256": want.get("sha256")}):
                modified = time.strftime("%Y-%m-%d %H:%M:%S",
                                         time.localtime(target.stat().st_mtime))
                stale.append(f"{leaf} is {len(data)} bytes, modified {modified}")
    except (OSError, Refused) as exc:
        return {"ok": False, "why": f"the live files could not be re-read ({exc})"}
    if stale:
        return {"ok": False,
                "why": f"not installed: {', '.join(stale)} - these are not the "
                       "bytes this deploy's source holds, and the manifest records "
                       "the source, so it will not bless them as installed"}
    blob = action.blob
    target = live / DEPLOY_MANIFEST
    try:
        if target.exists():
            backup.save(target)          # the old record is kept for a rollback
        else:
            backup.record_new(target)    # a new record is removed by a rollback
        # ATOMIC: the whole JSON goes to a sibling temp file and is renamed over
        # the target, so a kill during the write leaves either the old valid
        # record or the new valid record - never a truncated one to refuse.
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_bytes(blob)
        _replace(tmp, target)
    except OSError as exc:
        return {"ok": False, "why": f"{DEPLOY_MANIFEST} could not be written ({exc})"}
    try:
        read_back = target.read_bytes()
    except OSError as exc:
        return {"ok": False, "why": f"{DEPLOY_MANIFEST} could not be read back ({exc})"}
    if read_back != blob:
        return {"ok": False, "why": f"{DEPLOY_MANIFEST} did not read back as written"}
    return {"ok": True, "why": ""}


def apply_release_files(actions: Iterable[ReleaseAction], live: Path,
                        backup: Backup, *, write: bool = True) -> list:
    """Write the planned release markers, backing up every overwritten byte."""
    written = []
    for action in actions:
        if action.status != "write":
            continue
        target = Path(live) / action.name
        if not write:
            written.append(action.name)
            continue
        if target.exists():
            backup.save(target)
        else:
            backup.record_new(target)
        target.write_bytes(action.blob or b"")
        written.append(action.name)
    return written


def run_deploy(repo: Path, live: Path, *, apply: bool = False, ref: str = "origin/main",
               skip_plugins: bool = False, base_url: str = "",
               allow_worktree_mismatch: bool = False,
               desktop_exe=None, version_reader: Optional[Callable] = None,
               show: Optional[Callable] = None, out: Optional[Callable] = None,
               resolve_shas: Optional[Callable] = None,
               probe_client: Optional[Callable] = None,
               token_reader: Optional[Callable] = None,
               plugin_runner: Optional[Callable] = None,
               stamp: Optional[str] = None,
               allow_lane_launcher_mismatch: bool = False,
               lane_preflight: Optional[Callable] = None,
               skip_probes: Optional[str] = None) -> int:
    """Deploy the ref's backend onto `live`; returns 0 only when it passed.

    `skip_probes` is the caller's own reason for not running the route probes:
    `None` runs them (the default, and the only behaviour the CLI has), while a
    non-empty string SKIPS them and prints that reason verbatim. The in-app
    backend half is the case: the desktop stops the supervised backend before
    the half runs, so there is no server for the routes to answer, and the app
    restarts it and reads both versions back itself. The skip is printed as a
    NOT-a-pass line - a caller that skips the probes must prove the result by
    its own means, and the in-app half does (the live files' bytes against the
    repository, and `VERSION` against the installed desktop).
    """
    out = out or print
    repo = Path(repo)
    live = Path(live)
    mode = "APPLY" if apply else "DRY RUN"
    out(f"Atlas live-backend reconcile - {mode}")
    out(f"  repo: {repo}")
    out(f"  live: {live}")
    out(f"  ref : {ref}")
    out("")
    if not (live / "jarvis_hud.py").is_file():
        raise Refused(f"no jarvis_hud.py in {live} - is this the live backend folder?")
    if not (repo / "scripts" / "apply-patches.ps1").is_file():
        raise Refused(f"no scripts/apply-patches.ps1 under {repo}")
    if apply and not (repo / ".git").exists() and not (repo / ".git").is_file():
        raise Refused(f"{repo} is not a git repository")

    # 0. REF GUARD. First the ref itself: an empty --ref is not a ref. The lists
    #    would come from THIS tree's script, `git show ":backend/..."` resolves to
    #    the git INDEX, and the guard below is skipped by `elif ref`. Reachable by
    #    accident: `--ref $sha` with $sha unset in PowerShell is "".
    if not str(ref or "").strip():
        out("REFUSED: --ref must not be empty. An empty ref would read the file list "
            "from this working tree and the bytes from the git index (git show :path), "
            "which is the mixed-tree deploy this tool refuses. Pass --ref <commit>; "
            "the default is origin/main.")
        return 2

    #    Then the checkout: it must be the tree being deployed (TOOL-1's other
    #    half). The lists come from --ref now, but the ready plug-ins and
    #    add-plugin.ps1 still come from HEAD, so a checkout at another commit is
    #    refused rather than deploying half of one tree and half of another.
    if allow_worktree_mismatch:
        out("  NOTE: --allow-worktree-mismatch is set; HEAD is not checked against "
            "--ref.")
    elif ref:
        try:
            check_worktree_at_ref(repo, ref, resolve=resolve_shas)
        except Refused as exc:
            out(f"REFUSED: {exc}")
            return 2

    # 0b. LANE LAUNCHER PREFLIGHT. The repository's lane table must agree with the
    #     cards this PC's logon tasks really grant, and the tracked launcher must
    #     agree with the live file. This runs BEFORE the plan so a disagreement
    #     refuses both the dry run and the apply: a plan the machine cannot serve
    #     is not a plan. An absent live launcher is NOT CHECKED (fresh machine, CI
    #     runner) and does not refuse; the override is explicit and loud.
    verdict, verdict_why = (None, "")
    if lane_preflight is not None:
        verdict = lane_preflight()
        out("")
        out("LANE LAUNCHER PREFLIGHT (injected for this run - read-only):")
    else:
        verdict, verdict_why = lane_launcher_preflight(repo)
        if verdict is None:
            out("")
            out(f"LANE LAUNCHER PREFLIGHT: not checked - {verdict_why}")
            out("        This is NOT a pass: the lane launcher on this PC was not "
                "compared with the repository.")
        else:
            out("")
            out("LANE LAUNCHER PREFLIGHT (read-only: tracked copy vs this PC, "
                "lane table vs the logon tasks):")
    if verdict is not None:
        for line in verdict.lines():
            out(line)
        if verdict.failed:
            out("")
            for line in verdict.two_step_lines():
                out(line)
            out("")
            if allow_lane_launcher_mismatch:
                out("--allow-lane-launcher-mismatch is set: continuing, and the "
                    "disagreement above is NOT fixed.")
            else:
                out("REFUSED: the repository describes a lane this PC's logon task "
                    "cannot start, so a one-step deploy would leave the machine "
                    "unable to serve what the repository names.")
                out("Nothing was written. Do step 2 above (update the lane task), "
                    "restart Atlas, and run this deploy again - or pass "
                    "--allow-lane-launcher-mismatch to deploy the backend without "
                    "changing the task.")
                return 2

    # 1. Plan the shipped sync. The lists come from the ref, like every module's bytes.
    try:
        shipped, patches = read_patch_lists(repo, ref, show=show)
    except Refused as exc:
        out(f"REFUSED: {exc}")
        return 2
    plan = Plan()
    try:
        plan.shipped = plan_shipped(repo, ref, live, shipped, show=show)
    except Refused as exc:
        out(f"REFUSED: {exc}")
        return 2
    adds = [a for a in plan.shipped if a.status == "add"]
    updates = [a for a in plan.shipped if a.status == "update"]
    unchanged = [a for a in plan.shipped if a.status == "unchanged"]
    out(f"SHIPPED ({len(plan.shipped)} files in $SHIPPED, flattened):")
    _summ(out, "to add", [a.live_name for a in adds])
    _summ(out, "to update", [a.live_name for a in updates])
    out(f"  unchanged: {len(unchanged)}")

    # 2. Plan the HUD deltas.
    try:
        deltas, staged, refusals = plan_deltas(live, patches, show=show, repo=repo,
                                               ref=ref, literals=True)
    except Refused as exc:
        out(f"REFUSED: {exc}")
        return 2
    plan.deltas = deltas
    plan.staged = staged
    if refusals:
        # EVERY refusal is printed, never summarised away: this list is the reason
        # the deploy writes nothing, and a truncated list is a list a human cannot
        # act on. Each line says what the tool would need or how to apply the patch
        # by hand, and the last line says what to do next.
        out("HUD DELTAS - REFUSED (nothing has been written):")
        out(f"  refusals: {len(refusals)}")
        for line in refusals:
            out(f"      {line}")
        out("")
        out("Nothing was planned for these patches, so nothing may be applied: a "
            "patch the tool cannot prove is absent could already be there, and a "
            "second copy of a block is worse than a refusal.")
        out("Next: add the DELTA_TABLE rule each refusal names, or apply the stack "
            "with scripts/apply-patches.ps1 -BackendPath <live>, restart Atlas, and "
            "re-run this dry run until it reports 0 refusals.")
        return 2
    already = [d for d in deltas if d.status == "already"]
    inserts = [d for d in deltas if d.status == "insert"]
    out("")
    out(f"HUD DELTAS ({len(deltas)} patch/file delta(s) checked):")
    out(f"  already present: {len(already)}")
    _summ(out, "to insert",
          [f"{d.patch} -> {d.file} "
           f"({len(d.lines)} lines)" if d.lines else
           f"{d.patch} -> {d.file} ({d.anchor or 'one block'})"
           for d in inserts])
    # The runbook's formula and `wrote N` count the DISTINCT files the inserts
    # touch, not the number of delta actions: several entries chain onto one
    # file. Printed on its own line so the count does not depend on the list
    # above being short enough to print in full (2026-11-16, four more HUD
    # entries pushed the second file past `_summ`'s limit and a test that
    # re-counted the printed lines started undercounting).
    out(f"  insert files: {len({d.file for d in inserts})}")
    blocked = blocked_delta_lines()
    if blocked:
        out("")
        out(f"BLOCKED LIVE DELTAS ({len(blocked)} recorded, NOT applied):")
        for line in blocked:
            out(f"  {line}")

    # 2b. Plan the release markers (the shared VERSION and the non-$SHIPPED
    #     beside-files). Their writes ARE part of the run's formula - `PLANNED
    #     CHANGES` and `wrote N` both count them (`add + update + insert + beside
    #     + version`, plus the pycache purge) - because a "2 file(s) changed" run
    #     that also fixed the version banner is not 2 changes. The dry run says
    #     "would write" and writes nothing; an apply reports after the writes.
    try:
        release_sha, release_why = source_commit_of(repo, ref, resolve=resolve_shas)
        plan.release = plan_release_files(repo, ref, live, desktop_exe=desktop_exe,
                                          version_reader=version_reader, show=show,
                                          source_sha=release_sha,
                                          source_why=release_why)
    except Refused as exc:
        out(f"REFUSED: {exc}")
        return 2
    release_count = release_write_count(plan.release)
    # The deploy manifest is planned here, with the release markers, but written
    # LAST - only once the files it describes have been written and proved.
    plan.manifest = plan_deploy_manifest(plan, live)
    manifest_count = manifest_write_count(plan)
    if not apply:
        out("")
        out(f"RELEASE MARKERS ({release_count + manifest_count} in the formula: "
            f"VERSION, SOURCE-COMMIT, the beside-files and the deploy manifest):")
        for line in release_lines(plan.release):
            out(line)
        for line in manifest_lines(plan.manifest):
            out(line)

    # 2c. CROSS-FILE CHECK. The pieces must fit on the TARGET folder, not merely be
    #     byte-current: the five PATCHED_FILES are never carried (the patch stack
    #     owns them), so a shipped module can be exactly right and still call a
    #     name the target's older patched copy does not bind - the 2026-11-18 live
    #     AttributeError. This runs in BOTH modes and BEFORE anything is written,
    #     so a refusal leaves the live folder untouched. What it checks is the
    #     POST-deploy state: the ref's shipped bytes against the target's patched
    #     files, which this run never changes.
    out("")
    try:
        needs, derivation_notes = cross_file_needs(plan.shipped)
    except Exception as exc:                                  # noqa: BLE001
        out(f"REFUSED: the cross-file check could not be prepared "
            f"({type(exc).__name__}: {exc}); nothing has been written.")
        return 2
    gaps, unproven = cross_file_gaps(live, needs)
    if gaps or unproven:
        for line in cross_file_refusal_lines(live, gaps, unproven,
                                             patches=patches, repo=repo, ref=ref,
                                             show=show):
            out(line)
        return 2
    out(f"CROSS-FILE CHECK ({len(needs)} name(s) the shipped modules call on the "
        f"five patched base files):")
    out("  PASS - every one is bound by the target folder's own copy")
    for note in derivation_notes:
        out(f"  NOT CHECKED: {note}")

    # 3. Rehearse before anything is swapped.
    errors = rehearse(staged)
    if errors:
        out("REHEARSAL FAILED (nothing has been written):")
        _summ(out, "errors", errors, limit=20)
        return 2
    if staged:
        out(f"  rehearsal: py_compile OK for {', '.join(sorted(staged))}")

    # 4. Pycache and plug-ins plans.
    plan.pycache = plan_pycache(live)
    out("")
    out(f"PYCACHE: {len(plan.pycache)} stale .pyc file(s)")
    if not skip_plugins:
        (plan.plugins_missing, plan.plugins_present, plan.broken_plugins,
         plan.plugins_wired) = plan_plugins(live, repo)
        out(f"READY PLUG-INS: {len(plan.plugins_present)} present, "
            f"{len(plan.plugins_missing)} to add, {len(plan.plugins_wired)} already "
            f"wired by the HUD")
        _summ(out, "to add", plan.plugins_missing)
        _summ(out, "skipped (the HUD already calls their install())", plan.plugins_wired)
        _summ(out, "broken manifests", plan.broken_plugins)
    else:
        out("READY PLUG-INS: skipped (--skip-plugins)")

    changes = (len(adds) + len(updates) + len(inserts) + release_count
               + manifest_count + len(plan.pycache))
    out("")
    out(f"PLANNED CHANGES: {changes} file-level change(s) = "
        f"add {len(adds)} + update {len(updates)} + insert {len(inserts)} + "
        f"beside+version {release_count} + manifest {manifest_count} + "
        f"pycache {len(plan.pycache)}"
        + ("" if apply else " - DRY RUN, nothing written"))
    if not apply:
        out("Probes are not run in a dry run; use --apply after reviewing this plan.")
        return 0

    # 5. Write: shipped bytes, then the staged HUD files. The backup folder and
    # its journal are created and PRINTED before the first live write, so a
    # failure half-way through always has a named recovery point.
    has_writes = bool(adds or updates or inserts or plan.pycache or release_count
                      or manifest_count
                      or (not skip_plugins and plan.plugins_missing))
    backup = Backup(live, stamp=stamp)
    written = []
    released = []
    try:
        if has_writes:
            backup.start()
            out(f"BACKUP: {backup.root} (journal: {backup.journal.name})")
        else:
            out("BACKUP: nothing to overwrite or add; no backup folder needed")
        written += apply_shipped(plan.shipped, live, backup, write=True)
        written += apply_deltas(staged, live, backup, write=True)
        released = apply_release_files(plan.release, live, backup, write=True)
        written += released
    except OSError as exc:
        out(f"FAIL  writing the backend: {exc}")
        if has_writes:
            out(f"RESTORING from the backup printed above: {backup.root}")
            backup.rollback(out=out)
            out(f"RESULT: FAIL - the live folder was rolled back; the backup and "
                f"journal are at {backup.root}")
        else:
            out("RESULT: FAIL - nothing had been written yet")
        return 2

    # 6. Purge stale bytecode (backed up first when this is a real apply).
    out("")
    out(f"RELEASE MARKERS ({release_count + manifest_count} in the formula: "
        f"VERSION, SOURCE-COMMIT, the beside-files and the deploy manifest):")
    for line in release_lines(plan.release, done=True):
        out(line)
    purged = purge_pycache(live, backup if has_writes else None)
    out(f"PYCACHE: purged {len(purged)} stale .pyc file(s)")

    # 7. Ready plug-ins. A new folder is journaled before the step runs.
    plugin_failures = 0
    if not skip_plugins:
        for name in plan.plugins_missing:
            target = Path(live) / "jarvis_plugins" / name
            try:
                if target.exists():
                    backup.save_dir(target)
                else:
                    backup.record_new(target, directory=True)
            except OSError as exc:
                out(f"FAIL  plugin {name}: could not journal {target}: {exc}")
                plugin_failures += 1
                break
            ok, why = add_plugin(repo, live, name, runner=plugin_runner)
            out(f"{'PASS' if ok else 'FAIL'}  plugin {name}: {why}")
            if not ok:
                plugin_failures += 1
                break

    if plugin_failures:
        out("")
        out(f"RESTORING from the backup printed above: {backup.root}")
        backup.rollback(out=out)
        out(f"RESULT: FAIL - a ready plug-in could not be added; the live folder was "
            f"rolled back. Backup/journal: {backup.root}")
        return 1

    # 8. Route probes against the live server. The probe runs only after a
    # COMPLETE write; a probe failure keeps the new files and names the recovery
    # point instead of pretending the deploy is atomic with a running server.
    # `skip_probes` is a caller's stated reason, never a silent pass (see the
    # docstring): the in-app backend half runs with the server stopped.
    out("")
    probe_failures = 0
    out("ROUTE PROBES:")
    if skip_probes:
        out(f"SKIP  {skip_probes}")
        out("      This is NOT a route pass: whoever skipped them must prove the "
            "result by its own means.")
    else:
        probe_failures = run_probes(live, base_url, client=probe_client,
                                    token_reader=token_reader, out=out)
    out("")
    if probe_failures:
        if has_writes:
            out(f"RESULT: FAIL ({probe_failures} expected probe failure(s)). The files "
                f"were all written; this run did NOT roll them back.")
            out(f"BACKUP: {backup.root} (journal: {backup.journal.name})")
            if written:
                out(f"        wrote {len(written)} file(s); full write, partial deploy "
                    f"verification")
            if released:
                out(f"        release markers: {len(released)} written (included in "
                    f"`wrote N`)")
            out("        Restart Atlas, re-check, or run --rollback <the backup folder> "
                "to put the files back.")
        else:
            out(f"RESULT: FAIL ({probe_failures} expected probe failure(s)). Nothing "
                "was written in this run, so there is nothing to restore.")
        return 1

    # 9. THE CONTENT-HASH MANIFEST - written LAST (Gemini's ruling 4, 2026-11-21).
    #    It is the deploy's own record of what it wrote, so it is written only
    #    after every live file is written and the deploy has proved them: the
    #    managed leaves are re-read and re-hashed NOW, and the rebuilt manifest
    #    must be exactly the planned bytes. A run that failed above never gets
    #    here, so a failed deploy can never leave a record claiming it passed.
    #    A report failure here is an honest FAIL (the bytes are written; nothing
    #    is rolled back) - the one thing that must not happen is a silent claim.
    out("")
    if plan.manifest is not None and plan.manifest.status == "write":
        outcome = apply_deploy_manifest(plan.manifest, live, backup)
        if not outcome["ok"]:
            out(f"FAIL  {DEPLOY_MANIFEST} was not written: {outcome['why']}")
            if has_writes:
                out(f"RESULT: FAIL. The files were all written; this run did NOT "
                    f"roll them back.")
                out(f"BACKUP: {backup.root} (journal: {backup.journal.name})")
                out("        Restart Atlas, re-check, or run --rollback <the backup "
                    "folder> to put the files back.")
            else:
                out("RESULT: FAIL. No file changed in this run, so there is nothing "
                    "to restore.")
            return 1
        written.append(DEPLOY_MANIFEST)
        released.append(DEPLOY_MANIFEST)
    for line in manifest_lines(plan.manifest, done=True):
        out(line)
    out("")
    out("RESULT: PASS - backend reconciled; restart Atlas and read the start-up banner.")
    if written:
        out(f"        wrote {len(written)} file(s)"
            + (f" ({len(released)} of them release markers: {', '.join(released)})"
               if released else "")
            + f"; backup in {backup.root}")
    else:
        out("        no file changed (already current)")
    return 0


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deploy the repository's backend onto the live Atlas folder safely "
                    "(dry run by default).")
    parser.add_argument("--backend-path", required=True,
                        help="the folder holding the live jarvis_hud.py")
    parser.add_argument("--repo", default="",
                        help="the repository checkout (default: this tool's parent folder)")
    parser.add_argument("--ref", default="origin/main",
                        help="git ref whose backend/ blobs are the source (default: origin/main)")
    parser.add_argument("--apply", action="store_true", help="write; without it, dry run")
    parser.add_argument("--dry-run", action="store_true", help="explicit dry run (the default)")
    parser.add_argument("--skip-plugins", action="store_true",
                        help="do not add ready plug-ins")
    parser.add_argument("--allow-worktree-mismatch", action="store_true",
                        help="run even when HEAD is not the commit --ref names "
                             "(tests and exotic checkouts; the default refuses)")
    parser.add_argument("--allow-lane-launcher-mismatch", action="store_true",
                        help="deploy the backend even when the repository's lane "
                             "table and this PC's logon task disagree about a lane's "
                             "cards (the default refuses with the '2-step deploy' "
                             "message; the disagreement is NOT fixed by this)")
    parser.add_argument("--base-url", default="",
                        help="live server base URL for the probes (default: from HUD_PORT)")
    parser.add_argument("--rollback", default="",
                        help="restore a previous backup folder's journal and exit "
                             "(does not deploy)")
    ns = parser.parse_args(argv)
    if ns.rollback:
        return rollback_backup(Path(ns.backend_path).expanduser(), Path(ns.rollback))
    if ns.apply and ns.dry_run:
        print("Choose one: --apply or --dry-run (dry run is the default).")
        return 2
    repo = Path(ns.repo) if ns.repo else Path(__file__).resolve().parent.parent
    try:
        return run_deploy(repo, Path(ns.backend_path).expanduser(), apply=bool(ns.apply),
                          ref=ns.ref, skip_plugins=bool(ns.skip_plugins),
                          base_url=ns.base_url,
                          allow_worktree_mismatch=bool(ns.allow_worktree_mismatch),
                          allow_lane_launcher_mismatch=bool(
                              ns.allow_lane_launcher_mismatch))
    except Refused as exc:
        print(f"REFUSED: {exc}")
        return 2
    except KeyboardInterrupt:
        print("Stopped.")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
