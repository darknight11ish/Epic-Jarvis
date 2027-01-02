"""tools/update_backend.py - the owner's one backend update, at a chosen pace.

    python -B tools/update_backend.py --repo <clone> --backend <backend folder> --mode responsive

WHY THIS EXISTS

The desktop's "Update both halves" button used to run
`scripts/apply-patches.ps1` and let that script run the test suites too, one at
a time. That works, and it is slow: every check waits for the one before it,
so an update that could be finished while the owner makes a coffee instead
sits there for the length of the whole list. This tool keeps the patcher
exactly as it is - it is the one program allowed to change the backend folder -
and adds the missing piece: **apply the patches with `-SkipTests`, then run the
same suite list from `backend/run_suites.py` with a chosen number of workers.**

Three paces, and all three run the SAME checks:

    mode        workers   what it means
    max_speed   20 - 22   nearly the whole PC while it checks: quickest
    responsive  12 - 16   about half the PC: quick, and the PC stays usable
    safe         1        one check at a time: slowest, safest on a busy PC

`responsive` (14 workers) is the default and the recommended one. `max_speed`
is clamped to 20-22 and `responsive` to 12-16, so a caller cannot ask for more
than the mode promises; `safe` is clamped to 1 and can never run in parallel.
An unknown mode is refused before anything runs.

WHICH CODE IT DEPLOYS (the owner's ruling Q5, 2026-11-27)

The update deploys a COMMIT, not the program folder's HEAD. It resolves the
published desktop release's own `commit` from `latest.json` (the file the
app's updater already downloads), and reads the whole run from a clean detached
worktree at that commit - so the backend half and the desktop half come from
one release. A PATCH-ONLY install (no deploy evidence) may additionally fall
back to `origin/main` after a READ-ONLY `git fetch origin` when the manifest
records no commit or the feed cannot be read; a DEPLOY-MANAGED install does
not (see below and `resolve_deploy_commit`).
THE MANIFEST IS NOT TRUSTED BY ITSELF (security audit H-1, 2026-12-30): a
commit named by `latest.json` is used only when its `source_signature` verifies
with the pinned minisign key (`RELEASE_PUBKEY` below, a copy of the desktop's
`plugins.updater.pubkey`) over the SAME signed text the desktop app and the
phone route check - `atlas-source-v1`, the version and the full 40-character
commit. A manifest whose commit was changed without re-signing, or whose
signature is missing, malformed or made with another key, is refused before any
checkout, patcher or suite runs; nothing is deployed in its place. A manifest
that records no commit at all is the older writer's "not recorded" shape and
falls through to `origin/main` ONLY on a patch-only install. On a deploy-managed
install - the shape that carries `DEPLOY-MANIFEST` beside `VERSION` (or the
older `SOURCE-COMMIT` marker) - a missing signed commit, a feed that cannot be
read, or a signed commit this checkout cannot resolve is a REFUSAL, never a
fall through to `origin/main` (security audit H-1, fail-closed).

When the app or phone starts the run it names the release it chose
(`JARVIS_UPDATE_RELEASE_COMMIT`, `JARVIS_UPDATE_RELEASE_VERSION`). That pin is
never a way round the check: when the parent also hands over the signed record
(`JARVIS_UPDATE_RELEASE_SOURCE_SIGNATURE`) it is verified here again, and a pin
without one must match a manifest THIS tool verifies itself. An inherited or
forged environment value therefore cannot choose unreviewed code. A signed
record that is present and wrong is a refusal, not a reason to ignore the pin.
The installed app's real build commit is 12 characters (`build.rs` records
`--short=12`), so an unsigned pin matches the verified manifest's full commit
as a PREFIX, with the version matching exactly; the code deployed is still the
manifest's full signed commit.
`git fetch` writes no working-tree file, so the owner's checkout is left exactly
as they left it, and the throwaway worktree is removed on every exit path.
`--ref HEAD` / `--ref <branch>` / `--ref <commit>` is the developer's own
override and the ONLY way to deploy code other than the verified release (or
`origin/main` on a patch-only install): the app and the manual wrapper never
pass it. It is documented as a developer checkout, not a release-managed
update.
A run that cannot be pinned does NOT fall back to the working tree - a
deploy-managed install refuses with a sentence, and a patch-only install says
out loud that it is using the folder it always used. (DEF-099: the stale local
checkout was deployed while the desktop half was the published release.)

WHAT IT DOES, IN ORDER

1. `scripts/apply-patches.ps1 -BackendPath <backend> -SkipTests` - the same
   script, the same backups (`_jarvis-backup-<stamp>`), the same rehearsal
   rule. This tool never patches a file itself.
2. **Verifies the live files.** Every module the repository ships whole is
   compared, byte for byte (line endings normalised), with the copy in
   `jarvis-backend/`. A mismatch is a failed update, not a warning: it is the
   state where the folder on this PC is not the code this repository says it
   is.
2b. **Delivers the release's look spec, once the file half is proved.** The
   desktop bundles `jarvis-desktop/src/jarvis-visual-spec.json`; the live
   backend folder serves its own copy at `GET /api/visual-spec`, and comparing
   the two on every start must not warn. That delivery is CONTENT, not proof:
   it belongs to the release and it happens HERE, before the suites, because a
   suite phase that runs long (measured: ~57+ minutes on the owner's PC,
   2026-11-21) must not leave a successful file half with the old spec - which
   is exactly what the desktop's one-hour bound did that day. It is atomic,
   backed up and read back; its `BESIDE:` line says what was written or the
   exact read that failed, and it can never fail the update.
2c. **The two model servers' windows follow the owner's choice (2026-12-14).**
   Right after the look spec, `scripts/hide-lane-window.ps1` is run from the
   release's own checkout with `-Apply` (the two `Jarvis Ollama*` logon tasks
   start their PowerShell with no window) or, when the desktop's "Show the model
   servers' windows" switch is on (`JARVIS_MODEL_WINDOWS=shown`), `-Show`. Its
   one `MODEL WINDOWS:` line says what the script did; it can never fail the
   update, and off Windows it prints nothing.
3. **PROVES IT, ON A BOUNDED SUBSET (Gemini ruling 5.1, 2026-11-21).** The app
   path - the desktop's "Update everything" press AND its automatic finish, which
   both run this tool - used to run the same suite list CI runs. On the owner's
   PC that list takes ~48-65 minutes, and an end-user update must finish in
   minutes. So the default proof stage is the **bounded post-update proof**: a
   few minutes that checks module imports and `py_compile` for every module this
   repository ships whole, the live HUD's instant answers (`/api/version`,
   `/api/status`, `/api/presets`), cheap core invariant checks that already
   exist (`tools/check_egress_gate.py`, `backend/test_gate_egress.py`,
   `backend/test_reconcile_live_backend.py`, `backend/test_projects.py`), and
   the look spec and config the release owns. The full 48-65 minute sweep is
   still run - by a developer, by hand, with **`--full-proof`** - and only that
   run's ending words claim the full check. A bounded pass is always reported as
   a claim about the subset: *"ALL DONE - the backend is patched and proven by
   the bounded checks (9 of 9): a subset, not the full suite."* The file half
   (bytes + release markers) is proved exactly as it always was, before this.
   The bounded proof runs against the LIVE folder this update just patched,
   explicitly, with the same rule as the suites: the backend is named, so no
   environment variable can redirect it.
3a. **The proof stage says it is alive.** One long check can print nothing for
   minutes (measured on the owner's PC, 2026-11-21: the desktop's 15-minute
   silence bound ended a HEALTHY full-sweep run at 48m 10s), so while a proof
   child is quiet this tool prints a `PROOF:` line of its own at least every
   five minutes. The bounded proof itself finishes well inside those five
   minutes, so a healthy bounded run never depends on the heartbeat; it stays
   for the `--full-proof` sweep and for a genuinely slow check. The heartbeat is
   the fix; the app's bound is not raised. Real child output still flows through
   unchanged.
3b. **The owner's everyday model lane is recorded and put back.** The proof
   runs against the live folder, and at least one of the full suite's checks
   loads a different model on the everyday lane without putting the owner's back
   (measured 2026-11-21: lane 11436 was left on `jarvis-primary:latest` at
   16,384 instead of `qwen3.5:9b` at 196,608, and the field battery's PRESETS
   row failed). Before the proof this tool reads the lane's resident
   model+context from `GET /api/ps` (`OLLAMA_URL`, loopback only) and writes
   that record into `<backend>/_jarvis-logs/`; after it warms the recorded
   model at the recorded context when the proof left a different one. One
   `LANE:` line says which happened, or that the lane could not be read and
   nothing was restored. The record is left behind only when a restore failed
   or could not be checked, and the desktop's `--restore-lane` retries it after
   a run its own bound ended - which is what makes the timeout ending restore
   the lane too. (The bounded proof starts the live HUD on a spare port for its
   instant-answers check, so this bracket covers it exactly as it covers the
   full sweep.)
3c. **The progress line the Updates card shows (ruling 5.2).** While the bounded
   proof runs it prints exactly `PROOF: Step N/4 - <phase> - x of y`, with the
   four phases named in `BOUNDED_PROOF_PHASES`: module imports, instant API
   answers, core invariants, look spec & config. `N` is the phase, `4` the
   number of phases, and `x of y` is the checks done in that phase - so the card
   never shows a made-up percentage.
4. Records each suite's own time in `<backend>/_jarvis-logs/update-timings.json`
   **per pace** - the same suites take different wall time at 22 workers and at
   1, so a `safe` run is not evidence for `max_speed`. A pace that has not
   completed a run yet says "unmeasured for this pace" and shows a wide range;
   the first run of each pace measures it.
5. **The release's new tool defaults reach the owner's own config.** ONCE THE
   UPDATE HAS PROVED ITSELF (a run that is merely unproven returns before this),
   the tools a release NEWLY ships ON are added to the owner's
   `jarvis-framework.toml` through `tools/enable_new_tools.py`'s explicit,
   backup-first, additive write. "New" means shipped ON now and not shipped ON
   at the desktop build the owner had before this update (`--previous-release`);
   a tool the owner turned off was shipped at that baseline and is never
   re-enabled, and a tool that is merely absent from the live list is never
   added on that evidence. Every decision, the baseline commit and the writer's
   own lines are printed under `TOOL DEFAULTS:`, so the desktop's log and card
   say what happened verbatim. The step can never fail the backend update; a
   release whose program folder has no `tools/enable_new_tools.py` says exactly
   that and adds nothing. Its honest limit is written above
   `enable_new_tool_defaults`: tools that shipped ON before the previous build
   are a one-time explicit migration, not a fact the automatic rule may infer.

THE UPDATE LOCK (exclusive update, one PC)

Before a file is patched, this tool takes `update-in-progress.lock` in the
folder Atlas keeps its own data in (`OPENJARVIS_CONFIG_DIR`, then
`JARVIS_CONFIG_DIR`, then `~/.openjarvis`), holding
`{pid, started_at, updated_at, pace}`. The take is atomic (one winner; an
existing live file is never overwritten). The suites this update starts are told
to ignore it (`--ignore-update-lock`); everything else on the PC is not:
`backend/run_suites.py` refuses while a valid lock is held - once at the start
and again just before the first suite - and the desktop's backend watchdog, its
`update_both` press and every backend start path obey it (`sidecar.rs`,
`update.rs`). Validity is: the pid is really running, the heartbeat
(`updated_at`) is less than 30 minutes old. The heartbeat is refreshed as each
suite finishes AND through the patch phase's progress lines (at most every five
minutes), so a long patch or a two-hour `safe` run never expires its own lock.
The 3-hour `started_at` window is a PID-REUSE guard only: a live run renews it
while it keeps heartbeating, so a legitimately long run is not treated as
stale; a dead pid is stale at once, so a crashed update never keeps the next one
out. Non-finite or future timestamps mean the PC's clock moved and are read as
stale, the same rule the Rust reader applies.

THE SAFE FALLBACK (mandatory)

A quick mode is an optimisation, never a promise. Any failed or ambiguous
suite, a worker that crashes, or a live-file mismatch in `max_speed` or
`responsive` means the quick result is not trusted: the tool restores every
file from the newest `_jarvis-backup-*` folder (copying back; the backup is
never deleted), then runs the whole thing again as `safe` - one check at a
time. The card says "quick check hit a problem - re-running the safe way, new
ETA", and the safe pass is what the update is judged by. A failure in `safe`
mode itself is reported and not re-run, because re-running the same checks the
same way is not a second opinion.

STEP 1's ROUTE IS CHOSEN WITH EVIDENCE (2026-11-21; ruling 5.5)

`scripts/apply-patches.ps1` is the route for a legacy patch-only install, and it
stays the first route for one. But some installs are DEPLOY-MANAGED: their live
files come from `tools/reconcile_live_backend.py` (the published base plus the
HUD deltas), so the full patch stack rejects a few dozen of its hunks. Measured
on the owner's own PC at 2026-11-21 00:25-00:28 PT: the automatic finish ran, the
stack rehearsed on a copy and printed "51 patch(es) will not apply to your files
as they are" / "None of your backend files were changed by this run.", and the
backend half was reported as failed even though the deploy tool - run by hand -
finished the same update with 0 refusals.

**Since ruling 5.5 the install type is checked UP FRONT, before any program
runs.** `deploy_managed_evidence` reads only things the deploy tool itself
writes and nothing else does: a valid `DEPLOY-MANIFEST` beside `VERSION` (the
deploy's own content-hash record of the release it wrote - Gemini's ruling 4,
2026-11-21 - the STRONGEST evidence and preferred when present), `SOURCE-COMMIT`
sitting beside `VERSION` (the fallback for an install deployed before the
manifest existed), and/or a `_jarvis-deploy-backup-tool-*` folder. When that
evidence is there the deploy tool's own `--apply` (`deploy_route`) is the
PRIMARY route - the ~three-minute 51-hunk refusal is skipped, not paid. Only an
install with NEITHER evidence (a legacy patch-only install) starts with the
patch stack; if that stack then refuses in the measured shape, the same run
continues with the deploy route - the measured fallback is unchanged. A
deploy-tool refusal is printed verbatim and never becomes a claim, and a
detected deploy route does NOT fall back to a patch stack that refuses by
construction. A manifest that is THERE but unusable (malformed, edited so its
seal no longer recomputes, or without its `VERSION`) refuses the whole update in
the corrupt marker's own words: that is not a fallback either, it is a state
neither route may guess about. The ONE `ROUTE:` line says which route carried
the update and why: either the evidence that chose the deploy route, or the
refusal that switched to it.

CHECKS THAT RUN AFTER ATLAS IS BACK (2026-12-27, deploy route only)

The extra checks picked from what changed no longer hold the update open: this
tool starts them in their own process as it ends (`--later-checks`), unless the
owner chose to undo updates on a failed check. See `run_later_checks`. Each
stage also prints a `TIME  ` line, so a slow update shows where it was slow.

UNDO, AND WHICH CHECKS RUN (2026-12-24, deploy route only)

Every update is recorded in `_jarvis-logs/update-record.json`
(`tools/update_rollback.py`). If the new files cannot all be written, a safety
check fails, or the backend is stopped for the update and no new one answers,
the program files are put back from the deploy tool's own backup and the lines
starting `UNDO: ` say so. Databases, settings and logs are never restored over;
a file changed after the update is left alone; replaced files are moved aside,
not deleted. `--rollback` does the same by hand and `--confirm` is how the
desktop app, which starts the backend itself, asks "did it come back?".
The desktop app cannot be rolled back, and the lines say that too.

Which checks run is chosen from the files the update changed
(`tools/update_checks.py`): a floor that always runs, plus suites for what
changed. Anything unknown gets the wider set. A failed extra check keeps the
update and reports it as not fully proven. Old deploy backups are pruned to the
newest ten after a successful update.

WHAT IT WRITES, AND WHAT IT DOES NOT

- Writes: the patcher's own `_jarvis-backup-*` folders (by the patcher), its
  own logs (by the patcher), `update-timings.json` beside them, the pre-proof
  model-lane record beside them (`lane-before-proof-suites.json`, removed once
  the lane is back), and the `update-in-progress.lock` in the folder Atlas
  keeps its own data in (it is removed when the update ends; a crash leaves it
  to the dead-pid rule).
  On the deploy route the write is the deploy tool's own: its
  `_jarvis-deploy-backup-tool-*` folders and journal, the `$SHIPPED` modules,
  the HUD deltas and the release markers `VERSION`, `SOURCE-COMMIT` and, last of
  all, the content-hash `DEPLOY-MANIFEST` that records the release and every
  managed live file's size+sha256 (Gemini's ruling 4, 2026-11-21).
  The bounded proof writes nothing into the install: it compiles the live
  modules to a throwaway folder and imports them in a child process. It does
  start the LIVE folder's `jarvis_hud.py` on a spare loopback port for its
  instant-answers check, for a few seconds and then stops it - the HUD's own
  normal start-up (its logs, its read-only config reads) is all it does, and no
  route is written, no card raised and no approval given.
  On Windows, the two `Jarvis Ollama*` logon tasks' action, through
  `scripts/hide-lane-window.ps1`'s own backup-first, read-back write (step 2c),
  and that script's dated backups under
  `%LOCALAPPDATA%/JarvisOllama/lane-window-backup/` when a task changes.
  Nothing else, nowhere else.
- Does NOT write: `scripts/apply-patches.ps1` or any other repository file,
  the desktop app's settings, or anything else in the owner's
  `~/.openjarvis`.
- Talks to the owner's own Ollama lane at `OLLAMA_URL` (loopback only; a
  non-loopback value is refused and nothing is restored), to read `/api/ps` and
  warm back the recorded model - plus the bounded proof's own three GETs, on a
  loopback port of its own making, to the live HUD it just started. No proxy is
  used for any of those. IT MAKES EXACTLY ONE REQUEST THAT LEAVES THIS PC (the
  owner's ruling Q5, 2026-11-27): one HTTPS GET of the desktop release feed the
  app's own updater already reads, to learn the commit the published desktop was
  built from. That URL is READ from `jarvis-desktop/src-tauri/tauri.conf.json`'s
  `plugins.updater.endpoints`, so no second host is ever asked and there is no
  second copy of it to drift, and the request carries no token and no identifier.
  The only processes it starts are
  PowerShell (the patcher, the deploy tool's own read of the installed
  desktop's FileVersion, and `scripts/hide-lane-window.ps1`, with no window), Python (`run_suites.py`, the bounded proof's
  import-all child and the live HUD it starts, and its own `--restore-lane` mode
  for the desktop), `tools/check_egress_gate.py` as a Python child, and `git`
  (a read-only fetch, a clean checkout of one commit, and that checkout's
  removal).

THE EVENTS

The desktop card is already event-driven: it tails this tool's output and
`update_progress.rs` reads it. So besides plain lines for the log, this tool
prints one `JARVIS-EVENT {json}` line per progress change - phase, counts, the
refined ETA (full proof only; the bounded proof has no hour-scale ETA to refine,
so it sends none), the mode, and whether the safe fallback is now running. The
desktop shows those; a terminal shows them too, and they are the only machine
interface. The bounded proof's own progress is the `PROOF: Step N/4 - <phase> -
x of y` lines (ruling 5.2), which the card shows while it runs.

`--modes-json` prints the three modes and their current ETA ranges as one JSON
object (that is what the desktop's Updates card reads before the owner picks a
pace). It runs nothing.
"""
from __future__ import annotations

import ast
import base64
import concurrent.futures
import hashlib
import json
import math
import ntpath
import os
import py_compile
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import update_checks as checks_lib      # noqa: E402 - this tool's own folder
import update_rollback as undo_lib      # noqa: E402 - this tool's own folder

KIND = "update_backend"
EVENT_PREFIX = "JARVIS-EVENT "
TIMINGS_NAME = "update-timings.json"
LOG_DIR = "_jarvis-logs"
BACKUP_PREFIX = "_jarvis-backup-"
PATCHER_REL = Path("scripts") / "apply-patches.ps1"
SUITES_REL = Path("backend") / "run_suites.py"
WHERE_REL = Path("backend") / "_where.py"
BASE_REL = Path("jarvis-backend")
#: The report prefix for the line that names WHICH route carried the backend
#: half's files and WHY (2026-11-21). Rust keeps these lines verbatim and shows
#: them on the card, so the owner is never told a route he cannot check.
ROUTE_PREFIX = "ROUTE: "
#: The deploy tool that is the route on a deploy-managed install. It is in the
#: same folder as this tool, and is called in-process rather than reimplemented.
DEPLOY_TOOL_REL = Path("tools") / "reconcile_live_backend.py"
#: The deploy tool's content-hash manifest, written BESIDE `VERSION` (Gemini's
#: ruling 4, 2026-11-21). A valid one is the STRONGEST deploy evidence; a corrupt
#: one is a refusal, never silently ignored. The deploy tool owns its shape and
#: its seal, so this tool validates it through that tool's own reader.
DEPLOY_MANIFEST_NAME = "DEPLOY-MANIFEST"

# ---------------------------------------------------------------------------
#   The owner's everyday model lane - recorded before the proof suites
# ---------------------------------------------------------------------------
#
# WHY THIS EXISTS (measured 2026-11-21, the same auto-finish run this file's
# progress bound was fixed for). The proof suites run against the LIVE backend
# folder, and at least one of them loads a different model on the everyday lane
# and never puts the owner's model back. Measured after that run: lane 11436 -
# the everyday lane, whose preset-table row is `qwen3.5:9b` at 196,608 tokens -
# was left resident on `jarvis-primary:latest` at 16,384, and the field
# battery's PRESETS row then failed ("the everyday lane is on a model its own
# preset table declares for it" / "on its one-card model at 196,608"). The owner
# restored it by hand.
#
# So the suites are bracketed: the lane's resident model+context is read before
# they start, and put back - warmed at the RECORDED context, nothing invented -
# when they leave a different one. The one `LANE:` line says which of those
# happened, or that the lane could not be read and nothing was restored.
#
# THE TIMEOUT CASE. The desktop owns the run's bound and can end this tool at
# any moment, so a `finally` here is not enough: the record is written to
# `LANE_STATE_NAME` BEFORE the suites, and the desktop runs `--restore-lane`
# after a run that ended without this tool putting the lane back. That is what
# makes a timeout ending (or a crash) still restore it. The record is removed
# once the lane is back or already matched; a failed restore leaves it for the
# desktop's one retry, which always removes it (so a stale record can never
# override a model the owner picked later).
#
# NEVER A GUESS. The lane is `OLLAMA_URL` - the one address the chat uses - and
# only when it names THIS PC: the update's lane hygiene never reaches another
# machine, and it sends only a model name and the context the lane itself
# reported. When the lane could not be read, nothing is restored.

#: The model lane the chat uses when `OLLAMA_URL` is unset: the live backend's
#: own default (`jarvis_models.DEFAULT_OLLAMA_URL`), so the two cannot disagree.
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
#: The only host names that mean "the model on this PC".
LANE_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
#: Where the pre-suite lane record lives, inside the backend's own log folder.
LANE_STATE_NAME = "lane-before-proof-suites.json"
#: The report prefix for the lane's one line.
LANE_PREFIX = "LANE: "
#: `/api/ps` is a read; five seconds is generous for a loopback answer.
LANE_READ_TIMEOUT = 5.0
#: Warming a 9B at 196,608 tokens can take a while; this is the bound the live
#: backend's own preload uses (`jarvis_power_switch.EverydayOllama.load`).
LANE_WARM_TIMEOUT = 180.0
#: A record older than this is not trusted: a model the owner picked long after
#: a crashed run must never be overwritten by an old restore.
LANE_RECORD_MAX_AGE_SECONDS = 6 * 60 * 60

#: The opt-in the four visible-browser suites and run_suites.py share. It is
#: named in the skip note so an intentional opt-out is never described as a
#: file the owner's PC is missing (the opposite of what is really going on).
VISIBLE_BROWSER_ENV = "JARVIS_ALLOW_VISIBLE_BROWSER_TESTS"
#: How run_suites.py phrases that reason on its `skip` line. Matched, never
#: imported: this tool must not import the runner (and its `_where`) to read a
#: sentence. Only `test_chatbot_sites.py`'s runner line is pinned, and only the
#: shorter phrase `VISIBLE browser` (backend/test_browser_test_guard.py), so all
#: four reasons must keep the whole phrase or their skips fall back to the
#: missing-file note below.
VISIBLE_BROWSER_SKIP_WORDS = "VISIBLE browser window"

#: How a shell is looked for. An indirection (not a direct `shutil.which` call
#: inside `shell_choice`) so the suite can drive every update flow on a machine
#: with no PowerShell at all - it supplies a fake name here, exactly as it
#: supplies a fake runner; the real preference order is tested by passing
#: `which=` explicitly to `shell_choice`.
SHELL_WHICH = shutil.which

#: The three paces. `plain` is what the owner reads on the card; `effect` is
#: the one-line honest description of what the PC will feel like.
MODES = {
    "max_speed": {
        "workers_low": 20, "workers_high": 22, "workers": 22,
        "label": "Fastest",
        "plain": "It uses nearly the whole PC while it checks. Quickest, but "
                 "the PC will be busy until it is done.",
        "recommended": False,
    },
    "responsive": {
        "workers_low": 12, "workers_high": 16, "workers": 14,
        "label": "Balanced",
        "plain": "It uses about half the PC while it checks. Still quick, and "
                 "the PC stays usable.",
        "recommended": True,
    },
    "safe": {
        "workers_low": 1, "workers_high": 1, "workers": 1,
        "label": "Safest",
        "plain": "One check at a time. Slowest, and nothing else on the PC is "
                 "competing with it.",
        "recommended": False,
    },
}
MODE_ORDER = ("max_speed", "responsive", "safe")
DEFAULT_MODE = "responsive"

#: First-run placeholders: this project treats every number picked before it
#: was measured as `N_placeholder`. A suite averages a couple of seconds and
#: the patch phase is the script's own work; both are replaced by the recorded
#: timings after the first real run.
PLACEHOLDER_SUITE_SECONDS = 1.5
PLACEHOLDER_PATCH_SECONDS = 120.0
#: Parallel work is never perfectly free: process start-up, the GIL-free parts
#: of the runner and the disk all cost something. Added as a fraction of the
#: one-at-a-time work so `safe` stays the honest worst case.
PARALLEL_OVERHEAD = 0.02
#: How wide the first-run range is, and how much a measured estimate still
#: moves. Deliberately wide when nothing has been measured: a narrow number
#: invented before the first run is exactly the sort of claim this project
#: does not make.
UNMEASURED_LOW, UNMEASURED_HIGH = 0.5, 2.5
MEASURED_LOW, MEASURED_HIGH = 0.85, 1.15
#: A timing set counts as measured when this much of the suite list has a time
#: AND the patch phase has one too. Below it, the estimate still says so.
MEASURED_COVERAGE = 0.8

MODES_WORD = "max_speed, responsive, safe"


class UpdateRefused(Exception):
    """A refusal that is the caller's or the PC's state, not a crash.

    `code` is a stable word (what tests and the card key on); `message` is the
    plain sentence the owner would read.
    """

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------------------
#   The update lock - one update at a time, on this PC
# ---------------------------------------------------------------------------
#
# WHY IT EXISTS. An update patches the backend and then runs several hundred
# suites against it. Two things must not happen at once: a second update (it
# would patch files the first is proving), and a test run or the desktop's
# watchdog starting the backend in the middle of it (the watchdog restarted the
# backend twice during a real 2h8m update, and the restarted process refused the
# port while the first one still held it).
#
# THE FILE. `update-in-progress.lock` in the folder Atlas keeps its own data
# in: OPENJARVIS_CONFIG_DIR, then JARVIS_CONFIG_DIR, then `~/.openjarvis` - the
# same order `jarvis_framework._config_dir`, `backup.rs` and every other reader
# uses. It holds one JSON object:
#
#     {"pid": 12345, "started_at": 1760000000.0,
#      "updated_at": 1760000300.0, "pace": "responsive"}
#
# WHAT MAKES IT VALID. The lock is trusted only while its writer is really
# running AND it is being kept fresh:
#   * a DEAD pid is stale immediately - no waiting after a crash;
#   * otherwise stale when `now - updated_at > LOCK_HEARTBEAT_SECONDS` (the
#     writer refreshes it as each suite finishes and, bounded, as the patcher
#     makes progress), or when `now - started_at > LOCK_CEILING_SECONDS`.
#   * the ceiling is a PID-REUSE guard only: a live writer renews `started_at`
#     as it heartbeats, so a real long run is never stale by accident;
#   * non-finite or future timestamps mean the clock moved - stale, and the
#     same rule in Rust so both readers agree about one file.
# THE TAKE is ATOMIC: the new file is published whole and an existing file is
# never overwritten (unique temp + hard-link/`O_EXCL`), so two updates starting
# at the same instant have exactly one winner and the other is refused.
# It is advisory, and it says so: a lock that cannot be written or read is
# reported, never enforced by pretending.
LOCK_NAME = "update-in-progress.lock"
#: Stale when no suite has finished for this long. `N_placeholder` (design
#: section: 30 minutes), calibrated against a real `safe` run later.
LOCK_HEARTBEAT_SECONDS = 1800.0
#: Stale when the run started longer ago than this, whatever the heartbeat
#: says - a ceiling above the longest measured run (`N_placeholder`). Since the
#: S2 review it is a PID-REUSE guard only: a live run that keeps heartbeating
#: renews its own `started_at` before this can lapse (see `refresh_lock`), so
#: this can only end a lock whose writer has stopped proving it is alive.
LOCK_CEILING_SECONDS = 10800.0
#: The patch phase refreshes the lock through its own progress lines, at most
#: once per this many seconds (S1): the patcher can run for a long time before
#: the first suite finishes, and "no finished suite" must not mean "abandoned".
LOCK_PATCH_HEARTBEAT_SECONDS = 300.0
#: Reading a lock recorded more than this far in the future means the PC's
#: clock moved (S6); Python and Rust both reject it, so they agree about a file
#: written before a clock correction.
LOCK_CLOCK_SKEW_SECONDS = 60.0
#: A lock file larger than this is not a lock (S7): bounded so a corrupt or
#: hostile file can never make the desktop's watchdog or a test run read a
#: whole disk's worth of bytes.
LOCK_MAX_BYTES = 64 * 1024
#: How many read/replace attempts `acquire_lock` makes when another updater
#: publishes at the same instant (S3). Each attempt either wins or sees the
#: winner's complete file; four is far more than a real race needs.
LOCK_ACQUIRE_ATTEMPTS = 4
#: The bypass for the update's OWN child suite run (its suites are supposed to
#: run while the lock is held - they are what the lock protects).
LOCK_BYPASS_ENV = "JARVIS_INSIDE_PATCHER"
LOCK_BYPASS_FLAG = "--ignore-update-lock"


def settings_dir() -> Path:
    """The folder Atlas keeps its own data in - the repository's real rule.

    `OPENJARVIS_CONFIG_DIR`, then `JARVIS_CONFIG_DIR`, then `~/.openjarvis`.
    The lock lives here, not in the clone or the backend folder: it is about
    this PC, and the desktop app, the update tool and `run_suites.py` all have
    to find the same file.
    """
    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
        value = os.environ.get(name)
        if value:
            return Path(os.path.expanduser(value))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def lock_path(settings=None) -> Path:
    """The lock file's path: `settings` when a caller names one (the tests),
    else the folder rule above."""
    return (Path(settings) if settings else settings_dir()) / LOCK_NAME


def pid_alive(pid) -> bool:
    """Is `pid` a running process on THIS machine? Never raises.

    Windows answers through OpenProcess/GetExitCodeProcess rather than
    `os.kill(pid, 0)`: on Windows `os.kill` is not an existence probe - it ends
    processes - and the wrong signal here would kill the update it is checking.
    POSIX uses `kill(pid, 0)`, the documented existence probe.
    """
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            kernel32 = ctypes.windll.kernel32
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL,
                                             wintypes.DWORD]
            kernel32.GetExitCodeProcess.restype = wintypes.BOOL
            kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE,
                                                    ctypes.POINTER(wintypes.DWORD)]
            kernel32.CloseHandle.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            # PROCESS_QUERY_LIMITED_INFORMATION (0x1000) is enough to ask about
            # the process; SYNCHRONIZE (0x00100000) is kept because it was the
            # pair the design named. A pid that has ended gives no handle.
            handle = kernel32.OpenProcess(0x1000 | 0x00100000, False, pid)
            if not handle:
                return False
            try:
                code = wintypes.DWORD()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return True        # it exists; we just cannot read its code
                return code.value == 259      # STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        except Exception:                  # noqa: BLE001 - never a crash
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True                        # it exists, we cannot signal it
    except OSError:
        return False


def parent_pids() -> dict:
    """{pid: parent pid} for the processes running now; {} when it cannot be
    read. Never raises."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class Entry(ctypes.Structure):
                _fields_ = [("dwSize", wintypes.DWORD),
                            ("cntUsage", wintypes.DWORD),
                            ("th32ProcessID", wintypes.DWORD),
                            ("th32DefaultHeapID", ctypes.c_size_t),
                            ("th32ModuleID", wintypes.DWORD),
                            ("cntThreads", wintypes.DWORD),
                            ("th32ParentProcessID", wintypes.DWORD),
                            ("pcPriClassBase", wintypes.LONG),
                            ("dwFlags", wintypes.DWORD),
                            ("szExeFile", ctypes.c_wchar * 260)]

            kernel32 = ctypes.WinDLL("kernel32")
            kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
            kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD,
                                                          wintypes.DWORD]
            for name in ("Process32FirstW", "Process32NextW"):
                fn = getattr(kernel32, name)
                fn.restype = wintypes.BOOL
                fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)   # processes
            if snap in (None, wintypes.HANDLE(-1).value):
                return {}
            try:
                entry = Entry()
                entry.dwSize = ctypes.sizeof(Entry)
                found = {}
                more = kernel32.Process32FirstW(snap, ctypes.byref(entry))
                while more:
                    found[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
                    more = kernel32.Process32NextW(snap, ctypes.byref(entry))
                return found
            finally:
                kernel32.CloseHandle(snap)
        except Exception:                  # noqa: BLE001 - never a crash
            return {}
    found = {}
    try:
        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            try:
                with open(f"/proc/{entry}/stat", "rb") as handle:
                    # "pid (name) state ppid ..." - the name may hold spaces.
                    after = handle.read().rsplit(b")", 1)[1].split()
                found[int(entry)] = int(after[1])
            except (OSError, IndexError, ValueError):
                continue
    except OSError:
        return {}
    return found


def is_ancestor(holder, pid=None, *, parents=None) -> bool:
    """Is `holder` a parent, grandparent, ... of `pid` (this process)?"""
    table = parent_pids() if parents is None else parents
    current = os.getpid() if pid is None else int(pid)
    seen = {current}
    while True:
        current = table.get(current)
        if not current or current in seen:   # the top, unknown, or a loop
            return False
        if current == holder:
            return True
        seen.add(current)


def started_by_lock_holder(lock: dict, *, parents=None, pid=None) -> bool:
    """True only for the update's OWN child: `LOCK_BYPASS_ENV=1` is set AND the
    live lock's holder is one of this process's ancestors.

    The variable alone is not enough, on purpose: it is inherited by anything a
    running update starts and can be set by hand, so a process carrying it must
    still wait for a lock that some OTHER update holds.
    """
    if os.environ.get(LOCK_BYPASS_ENV) != "1":
        return False
    holder = (lock or {}).get("pid")
    if not isinstance(holder, int):
        return False
    return is_ancestor(holder, pid, parents=parents)


def _lock_blank(path: Path) -> dict:
    return {"path": str(path), "present": False, "valid": False, "stale": False,
            "pid": None, "started_at": None, "updated_at": None,
            "pace": "", "why": "no backend update is running"}


def _lock_words(time_value) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(time_value)))
    except (TypeError, ValueError, OSError):
        return "an unreadable time"


def lock_words(lock: dict) -> str:
    """The plain sentence naming a HELD lock: pid, pace and when it started."""
    pace = str((lock or {}).get("pace") or "")
    if pace in MODES:
        pace = f"{pace} ({MODES[pace]['label']})"
    return (f"An Atlas backend update is already running (pid "
            f"{(lock or {}).get('pid')}, pace {pace or 'unknown'}, started "
            f"{_lock_words((lock or {}).get('started_at'))}).")


def lock_refusal_words(lock: dict) -> str:
    """The same sentence, plus what the reader can do about it."""
    return (lock_words(lock)
            + " Wait for it to finish. Pass `--ignore-update-lock` (or set "
              f"{LOCK_BYPASS_ENV}=1) only when this run is that update's own "
              "suite phase.")


def _read_lock_bytes(target: Path):
    """The lock file's first `LOCK_MAX_BYTES + 1` bytes, or None. Never raises."""
    try:
        with target.open("rb") as handle:
            return handle.read(LOCK_MAX_BYTES + 1)
    except OSError:
        return None


def read_lock(path=None, *, now=None, alive=None) -> dict:
    """The lock's state, read without ever raising.

    Returns a dict that always answers `present`, `valid`, `stale` and *why*.
    A missing file, a file full of binary junk, a file that is not a lock, a
    file too large to be one, a directory at that path - and a JSON document
    nested so deeply that the parser would recurse (S7) - are all "no valid
    lock", never an exception on a path the desktop's watchdog and the test
    runner both read. Times must be real numbers (NaN and Infinity are rejected,
    S6) and not in the future (a clock change is not evidence of a live update).
    """
    target = Path(path) if path is not None else lock_path()
    state = _lock_blank(target)
    raw = _read_lock_bytes(target)
    if raw is None:
        return state
    state["present"] = True
    if len(raw) > LOCK_MAX_BYTES:
        state.update(stale=True, why="the update lock file is too large to be one, "
                                      "so it is treated as stale")
        return state
    try:
        # Bytes, then a replacing decode: binary junk is "unreadable", which is
        # a stale lock - not a Unicode exception on a file two readers share.
        # The broad catch is deliberate: `json.loads` raises RecursionError on a
        # deeply nested document, and the promise here is never to raise (S7).
        data = json.loads(raw.decode("utf-8", "replace"))
    except Exception:                      # noqa: BLE001 - never a crash
        state.update(stale=True, why="the update lock file is unreadable, "
                                      "so it is treated as stale")
        return state
    if not isinstance(data, dict):
        state.update(stale=True, why="the update lock file is unreadable, "
                                      "so it is treated as stale")
        return state
    pid = data.get("pid")
    started = data.get("started_at")
    updated = data.get("updated_at")
    pace = data.get("pace")
    numbers_ok = (
        isinstance(pid, int) and not isinstance(pid, bool) and pid > 0
        and isinstance(started, (int, float)) and not isinstance(started, bool)
        and isinstance(updated, (int, float)) and not isinstance(updated, bool)
        and math.isfinite(float(started)) and math.isfinite(float(updated))
        and isinstance(pace, str)
    )
    if not numbers_ok:
        state.update(pid=pid if isinstance(pid, int) and not isinstance(pid, bool)
                     else None,
                     stale=True,
                     why="the update lock file is missing its pid, real times or "
                         "pace, so it is treated as stale")
        return state
    started, updated = float(started), float(updated)
    now = time.time() if now is None else float(now)
    state.update(pid=int(pid), started_at=started, updated_at=updated, pace=pace)
    if (started > now + LOCK_CLOCK_SKEW_SECONDS
            or updated > now + LOCK_CLOCK_SKEW_SECONDS):
        state.update(stale=True, why="the update lock records a time in the future, "
                                      "so the PC's clock has changed; it is treated "
                                      "as stale")
        return state
    check_alive = alive if callable(alive) else pid_alive
    try:
        running = bool(check_alive(int(pid)))
    except Exception:                      # noqa: BLE001 - never a crash
        running = False
    if not running:
        state.update(stale=True, why=f"the update process (pid {pid}) is no longer "
                                      "running, so the lock is stale")
        return state
    if now - updated > LOCK_HEARTBEAT_SECONDS:
        minutes = int(LOCK_HEARTBEAT_SECONDS // 60)
        state.update(stale=True, why=f"the update has not updated its lock for over "
                                      f"{minutes} minutes, so it is treated as stale")
        return state
    if now - started > LOCK_CEILING_SECONDS:
        hours = int(LOCK_CEILING_SECONDS // 3600)
        state.update(stale=True, why=f"the update started over {hours} hours ago "
                                      "without renewing that window, so the lock is "
                                      "treated as stale (the pid may have been reused)")
        return state
    state.update(valid=True, why="")
    return state


def lock_held(path=None, *, now=None, alive=None) -> bool:
    """True while a valid update lock is held. The one question every reader asks."""
    return bool(read_lock(path, now=now, alive=alive).get("valid"))


def _write_lock(target: Path, data: dict) -> bool:
    """Replace the lock atomically, with a UNIQUE temp name (S3).

    False when it cannot be written (never raises). The unique name matters on
    its own: two writers sharing one `.tmp` path made the loser fail for the
    wrong reason, and made a writable folder look unwritable.
    """
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, indent=1, sort_keys=True) + "\n"
        fd, temp_name = tempfile.mkstemp(prefix=target.name + ".",
                                         suffix=".tmp", dir=str(target.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.replace(temp_name, target)
        finally:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
        return True
    except OSError:
        return False


def _published_ours(target: Path, owner: int) -> bool:
    """Is the complete lock file at `target` the one this call published?"""
    raw = _read_lock_bytes(target)
    if raw is None:
        return False
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except Exception:                      # noqa: BLE001 - never a crash
        return False
    return isinstance(data, dict) and data.get("pid") == owner


def _publish_new_lock(target: Path, data: dict) -> bool:
    """Create the lock only if it does not exist. True = won, False = taken.

    The bytes go to a unique temp file first and `os.link` publishes THAT file:
    atomic, refuses an existing destination, and a reader never sees a
    half-written lock, so two updaters starting at the same instant cannot both
    win (S3). Filesystems without hard links fall back to an exclusive
    `O_CREAT|O_EXCL` create, which still guarantees one winner. Raises OSError
    only when the folder itself cannot be written.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(data, indent=1, sort_keys=True) + "\n").encode("utf-8")
    fd, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp",
                                     dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
        try:
            os.link(temp_name, target)
            return True
        except FileExistsError:
            return False
        except OSError:
            pass                            # no hard links here: O_EXCL fallback
        try:
            fresh = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            return False
        try:
            os.write(fresh, payload)
        finally:
            os.close(fresh)
        return True
    finally:
        try:
            os.unlink(temp_name)
        except OSError:
            pass


def acquire_lock(pace: str, *, path=None, now=None, pid=None, alive=None,
                 parents=None) -> dict:
    """Take the lock for this update, or refuse when a live one is held.

    The take is ATOMIC (S3): the file is published whole and an existing file
    can never be overwritten, so of two updaters starting at the same instant
    exactly one gets `ok: True` - the other gets `UpdateRefused` with a plain
    reason, never a false "the folder is unwritable". A STALE lock (dead pid,
    silent heartbeat, ceiling passed) is removed and replaced, so a crashed
    patcher never keeps the next update out. If the folder really cannot be
    written the update still runs with `ok` False and a `why` that says the lock
    is NOT protecting it: a lock nobody enforced is said, never pretended.

    THE ONE EXCEPTION: the lock of the update this run is a part of. The card
    helper (`backend/jarvis_update.py`) takes the lock and then starts this tool,
    so this tool must not refuse its own parent. Then `ok` is False (the lock is
    not ours to refresh or release) and `inherited` is True. See
    `started_by_lock_holder`.
    """
    target = Path(path) if path is not None else lock_path()
    now = time.time() if now is None else float(now)
    owner = os.getpid() if pid is None else int(pid)
    for _attempt in range(LOCK_ACQUIRE_ATTEMPTS):
        current = read_lock(target, now=now, alive=alive)
        if current["valid"]:
            if started_by_lock_holder(current, parents=parents, pid=owner):
                return {"ok": False, "inherited": True, "lock": current,
                        "pid": owner,
                        "why": f"the update that started this run (pid "
                               f"{current['pid']}) already holds the update lock, "
                               "so this run works under it"}
            raise UpdateRefused("update_running", lock_refusal_words(current))
        if current["present"]:
            # A stale lock is replaced, but one remover at a time: unlink, then
            # loop so a racer's just-published lock is read and respected.
            try:
                target.unlink()
            except FileNotFoundError:
                pass
            except OSError as exc:
                return {"ok": False, "lock": current, "pid": owner,
                        "why": f"the stale update lock at {target} could not be "
                               f"removed ({exc.strerror or exc}), so this update is "
                               "NOT locked: other test runs and the desktop may start "
                               "work beside it"}
            continue
        data = {"pid": owner, "started_at": now, "updated_at": now,
                "pace": str(pace)}
        try:
            created = _publish_new_lock(target, data)
        except OSError as exc:
            return {"ok": False, "lock": current, "pid": owner,
                    "why": f"the update lock could not be written to {target} "
                           f"({exc.strerror or exc}), so other test runs and the "
                           "desktop will not know this update is running"}
        if not created:
            continue                        # someone else published first
        if _published_ours(target, owner):
            return {"ok": True,
                    "lock": read_lock(target, now=now, alive=alive or pid_alive),
                    "pid": owner, "why": ""}
        # The complete file was replaced or removed in the same instant: this
        # update did not get the lock. Say so plainly and do not run beside it.
        raise UpdateRefused(
            "update_running",
            "Another Atlas backend update started at the same moment and holds "
            "the lock. Wait for it to finish; nothing was patched here.")
    raise UpdateRefused(
        "update_running",
        "Another Atlas backend update is starting at the same moment. Wait a "
        "moment and try again; nothing was patched here.")


def refresh_lock(*, path=None, now=None, pid=None) -> bool:
    """Move `updated_at` forward - the heartbeat - and renew the ceiling (S2).

    While this process is alive it also renews `started_at` one heartbeat window
    before the 3-hour PID-REUSE guard could lapse, so a legitimately long run
    (the measured 2h8m, or a quick pass plus its safe fallback) is never treated
    as stale while it is alive; a dead or reused pid cannot renew anything, so
    the guard still ends that lock. False when there is no lock to refresh, when
    the file cannot be written, or when the lock belongs to another pid. Never
    raises, so a heartbeat failure cannot take the update down.
    """
    target = Path(path) if path is not None else lock_path()
    now = time.time() if now is None else float(now)
    owner = os.getpid() if pid is None else int(pid)
    state = read_lock(target, now=now)
    if not state["present"] or state["pid"] is None:
        return False
    if int(state["pid"]) != owner:
        return False
    started = float(state["started_at"])
    if now - started > LOCK_CEILING_SECONDS - LOCK_HEARTBEAT_SECONDS:
        started = now
    data = {"pid": int(state["pid"]), "started_at": started,
            "updated_at": now, "pace": str(state["pace"] or "")}
    return _write_lock(target, data)


def release_lock(*, path=None, pid=None) -> bool:
    """Remove the lock, but only when this pid owns it. Never raises.

    A crash never reaches this line - that is what the dead-pid rule is for.
    Removing another update's lock is the one thing this must not do, so the
    owner is read back first and a mismatch leaves the file alone.
    """
    target = Path(path) if path is not None else lock_path()
    owner = os.getpid() if pid is None else int(pid)
    state = read_lock(target)
    if state["present"] and state["pid"] is not None and int(state["pid"]) != owner:
        return False
    try:
        target.unlink()
        return True
    except OSError:
        return False


# ---------------------------------------------------------------------------
#   Modes and workers - pure, and the only place a pace is decided
# ---------------------------------------------------------------------------

def mode_spec(mode: str) -> dict:
    """This mode's table entry. An unknown mode is refused, never defaulted.

    Silently treating an unknown mode as `responsive` would mean a caller that
    asked for something this build does not have got a different update than
    it asked for, with nothing said - which is the class of mistake this
    project's bite tests exist for."""
    spec = MODES.get(mode)
    if spec is None:
        raise UpdateRefused(
            "unknown_mode",
            f"There is no update pace called {mode!r}. The three are: {MODES_WORD}.",
        )
    return spec


def workers_for(mode: str, requested=None) -> int:
    """How many suites this mode may run at once. Clamped, never refused.

    `requested` is honoured only inside the mode's own band, so a caller can
    ask for fewer workers in `max_speed` (a gentler run) but can never turn
    `safe` into a parallel run or `responsive` into 24: the bands ARE the
    promise the card makes to the owner. A non-integer request is refused
    (that is a programming mistake, not a preference).
    """
    spec = mode_spec(mode)
    low, high = spec["workers_low"], spec["workers_high"]
    if requested is None:
        return int(spec["workers"])
    if isinstance(requested, bool) or not isinstance(requested, int):
        raise UpdateRefused("bad_workers",
                            "--workers needs a whole number of suites to run at once.")
    if high == 1:
        return 1                       # safe is sequential whatever is asked
    return max(low, min(high, requested))


# ---------------------------------------------------------------------------
#   Recorded timings and the ETA maths - one implementation, used by both the
#   card (through --modes-json) and the run
# ---------------------------------------------------------------------------

def timings_path_for(backend) -> Path:
    return Path(backend) / LOG_DIR / TIMINGS_NAME


def _blank_pace() -> dict:
    """One pace's own timing record: patch phase, per-suite seconds, run count."""
    return {"patch_seconds": None, "suites": {}, "runs": 0}


def _blank_timings() -> dict:
    """The v2 timing file: a record PER PACE, because a pace changes the wall
    time a suite takes and a `safe` measurement is not a `max_speed` one. A
    pace with no record says "unmeasured for this pace" (wide range), never
    inherits another pace's numbers."""
    return {"kind": KIND, "version": 2,
            "paces": {mode: _blank_pace() for mode in MODE_ORDER}, "runs": 0}


def load_timings(path) -> dict:
    """The recorded timings, per pace, or a blank set. A corrupt file is a
    blank set.

    Version 1 (the first merged tool's single shared set) is deliberately NOT
    read as a measurement: it was recorded at an unknown pace, so it cannot say
    any named pace is measured. The owner loses one estimate range and gains a
    claim that is true; the first run of each pace measures it again.

    Never raises: a broken timing file costs an estimate, not an update.
    """
    blank = _blank_timings()
    try:
        raw = Path(path).read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, ValueError):
        return blank
    if not isinstance(data, dict) or data.get("version") != 2:
        return blank
    out = _blank_timings()
    paces = data.get("paces")
    if not isinstance(paces, dict):
        return blank
    for mode in MODE_ORDER:
        got = paces.get(mode)
        if not isinstance(got, dict):
            continue
        pace = out["paces"][mode]
        patch = got.get("patch_seconds")
        if isinstance(patch, (int, float)) and patch >= 0 and not isinstance(patch, bool):
            pace["patch_seconds"] = float(patch)
        suites = got.get("suites")
        if isinstance(suites, dict):
            for name, seconds in suites.items():
                if (isinstance(name, str) and isinstance(seconds, (int, float))
                        and not isinstance(seconds, bool) and seconds >= 0):
                    pace["suites"][name] = float(seconds)
        runs = got.get("runs")
        if isinstance(runs, int) and not isinstance(runs, bool) and runs >= 0:
            pace["runs"] = runs
    runs = data.get("runs")
    if isinstance(runs, int) and not isinstance(runs, bool) and runs >= 0:
        out["runs"] = runs
    return out


def pace_timings(timings: dict, mode: str) -> dict:
    """One pace's records, in the shape `estimate`/`live_eta` take.

    This is the only bridge between the file's per-pace structure and the maths:
    every caller that asks "what would this pace take?" gets its own pace's
    numbers, so `max_speed` cannot report a `safe` measurement as its own.
    """
    paces = (timings or {}).get("paces")
    got = (paces or {}).get(mode) if isinstance(paces, dict) else None
    if not isinstance(got, dict):
        return _blank_pace()
    suites = got.get("suites")
    return {"patch_seconds": got.get("patch_seconds"),
            "suites": dict(suites) if isinstance(suites, dict) else {},
            "runs": int(got.get("runs") or 0)}


def save_timings(path, *, mode: str, patch_seconds=None, durations=None) -> dict:
    """Merge this run's times into the records FOR ITS PACE, atomically.

    `mode` is the pace that actually ran (the safe fallback records under
    `safe`, because that is the pass the numbers came from). The other paces'
    records are left exactly as they were.

    Returns the stored set. **Never raises into the update**: a timing file that
    cannot be written must not fail the update it was measuring - it only costs
    the next estimate. The file is written beside itself and moved into place,
    so a crash mid-write leaves the previous times intact rather than a half
    file.
    """
    path = Path(path)
    stored = load_timings(path)
    mode = mode if mode in MODES else DEFAULT_MODE
    pace = stored["paces"][mode]
    if isinstance(patch_seconds, (int, float)) and not isinstance(patch_seconds, bool):
        pace["patch_seconds"] = float(patch_seconds)
    for name, seconds in (durations or {}).items():
        if isinstance(name, str) and isinstance(seconds, (int, float)):
            pace["suites"][name] = float(seconds)
    pace["runs"] = int(pace.get("runs") or 0) + 1
    stored["runs"] = int(stored.get("runs") or 0) + 1
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(path.name + ".tmp")
        temp.write_text(json.dumps(stored, indent=1, sort_keys=True) + "\n",
                        encoding="utf-8")
        os.replace(temp, path)
    except OSError:
        return stored
    return stored


def suite_names(repo) -> list:
    """The exact suite list every mode runs: the same glob run_suites.py uses.

    Sorted, so the estimate is computed over a stable list and the same names
    are used regardless of the order the filesystem returns them in."""
    return sorted(p.name for p in (Path(repo) / "backend").glob("test_*.py"))


def _measured(timings: dict, names: list) -> bool:
    if timings.get("patch_seconds") is None:
        return False
    if not names:
        return False
    known = sum(1 for name in names if name in timings.get("suites", {}))
    return known / len(names) >= MEASURED_COVERAGE


def _suite_work_seconds(timings: dict, names: list) -> float:
    suites = timings.get("suites", {})
    return float(sum(float(suites.get(name, PLACEHOLDER_SUITE_SECONDS))
                     for name in names))


def _parallel_factor(workers: int) -> float:
    return 1.0 if workers <= 1 else 1.0 / workers + PARALLEL_OVERHEAD


def _range(total: float, measured: bool) -> tuple:
    low = max(1.0, total * (MEASURED_LOW if measured else UNMEASURED_LOW))
    high = max(low, total * (MEASURED_HIGH if measured else UNMEASURED_HIGH))
    return int(round(low)), int(round(high))


def estimate(mode: str, names: list, timings: dict, *, requested=None) -> dict:
    """What this mode would take, from the recorded times (or placeholders).

    The arithmetic is deliberately simple and the same for every mode:
    patch phase (one process, always) + suite work / parallel factor. The
    first run has no recorded times, so `measured` is False and the range is
    wide; after a run the recorded per-suite times narrow it.

    Monotonic by construction: more workers only lower the suite term, so
    `max_speed` <= `responsive` <= `safe` for the same inputs.
    """
    workers = workers_for(mode, requested)
    measured = _measured(timings, names)
    patch_seconds = timings.get("patch_seconds")
    if patch_seconds is None:
        patch_seconds = PLACEHOLDER_PATCH_SECONDS
    suite_seconds = _suite_work_seconds(timings, names) * _parallel_factor(workers)
    total = float(patch_seconds) + suite_seconds
    low, high = _range(total, measured)
    return {
        "mode": mode,
        "workers": workers,
        "suite_count": len(names),
        "eta_seconds": int(round(total)),
        "eta_low_seconds": low,
        "eta_high_seconds": high,
        "measured": measured,
    }


def live_eta(mode: str, names: list, timings: dict, done, durations,
             *, requested=None) -> dict:
    """The remaining time once a few suites have really finished.

    Every finished suite is a measurement, and the ratio between what actually
    took and what was predicted is applied to the ones still to come (clamped,
    so one odd suite cannot swing the answer). Returns `eta_seconds` 0 when
    nothing is left.

    This is still an estimate and says so in the same words as the first-run
    one: the card shows a range, never a fake single number.
    """
    workers = workers_for(mode, requested)
    done_set = set(done or ())
    recorded = {name: seconds for name, seconds in (durations or {}).items()
                if name in set(names)}
    predicted_done = sum(float(timings.get("suites", {}).get(name,
                                                          PLACEHOLDER_SUITE_SECONDS))
                         for name in recorded)
    actual_done = sum(float(seconds) for seconds in recorded.values())
    ratio = 1.0
    if predicted_done > 0 and actual_done > 0:
        ratio = max(0.25, min(4.0, actual_done / predicted_done))
    remaining = [name for name in names if name not in done_set]
    remaining_seconds = 0.0
    for name in remaining:
        base = timings.get("suites", {}).get(name)
        if base is None:
            base = PLACEHOLDER_SUITE_SECONDS * ratio
        remaining_seconds += float(base)
    remaining_seconds *= _parallel_factor(workers)
    total = max(0.0, remaining_seconds)
    low, high = _range(total, bool(recorded)) if remaining else (0, 0)
    return {
        "mode": mode,
        "workers": workers,
        "eta_seconds": int(round(total)),
        "eta_low_seconds": low,
        "eta_high_seconds": high,
        "done": len(done or ()),
        "total": len(names),
        "measured": bool(recorded),
    }


def mode_plan(repo, backend, *, timings_path=None, requested=None) -> dict:
    """The three modes as the choice card needs them: words, workers, ETAs.

    One implementation of the maths, called by `--modes-json` (which the
    desktop's status command runs). The card is honest about what it does not
    know: each pace's `measured` is False until THAT pace has been timed on this
    PC (a `safe` measurement is not a `max_speed` one, because the wall time a
    suite takes changes with the worker count), and the card shows a range
    either way.
    """
    names = suite_names(repo)
    whole = load_timings(timings_path or timings_path_for(backend))
    rows = []
    for mode in MODE_ORDER:
        spec = mode_spec(mode)
        row = estimate(mode, names, pace_timings(whole, mode), requested=requested)
        row["id"] = mode
        row["label"] = spec["label"]
        row["plain"] = spec["plain"]
        row["recommended"] = bool(spec["recommended"])
        rows.append(row)
    return {"kind": KIND, "version": 1, "modes": rows,
            "suite_count": len(names),
            "measured": any(bool(row["measured"]) for row in rows),
            "default": DEFAULT_MODE}


# ---------------------------------------------------------------------------
#   Real progress for the bar: weighted completed work, never a timer
# ---------------------------------------------------------------------------

def suite_weights(names: list, timings: dict) -> dict:
    """Each suite's share of the checking time: recorded seconds, else the
    first-run placeholder. The progress bar is weighted by THIS, so a few slow
    suites are worth more of the bar than many fast ones - a count of finished
    files would make the bar jump while most of the work is still ahead."""
    recorded = timings.get("suites", {})
    return {name: float(recorded.get(name, PLACEHOLDER_SUITE_SECONDS))
            for name in names}


def patch_share(timings: dict, names: list, workers: int) -> float:
    """What fraction of the total estimate belongs to the patch phase.

    The patch phase runs first and is one process, so its estimated seconds are
    its share of the whole update. Capped at 0.95: the bar must have room to
    move through the checks, and it must never touch 100% before the final
    verdict."""
    patch_seconds = timings.get("patch_seconds")
    if patch_seconds is None:
        patch_seconds = PLACEHOLDER_PATCH_SECONDS
    suite_seconds = _suite_work_seconds(timings, names) * _parallel_factor(workers)
    total = float(patch_seconds) + suite_seconds
    if total <= 0:
        return 0.0
    return max(0.0, min(0.95, float(patch_seconds) / total))


def plan_split(timings: dict, names: list, workers: int) -> tuple:
    """(patch seconds, suite seconds, patch share) for the progress bar.

    The two phases have very different lengths, and a bar that treated "patch
    finished" as "half done" would lie about a phase that is most of the wait
    on this PC. The share comes from the SAME estimate the card shows, through
    the one `patch_share` implementation, so the bar and the ETA cannot
    disagree."""
    patch_seconds = timings.get("patch_seconds")
    if patch_seconds is None:
        patch_seconds = PLACEHOLDER_PATCH_SECONDS
    suite_seconds = _suite_work_seconds(timings, names) * _parallel_factor(workers)
    return (int(round(float(patch_seconds))), int(round(suite_seconds)),
            patch_share(timings, names, workers))


def phase_fraction(phase: str, *, patch_share: float = 0.0,
                   patch_done: int = 0, patch_total=None,
                   weight_done: float = 0.0, weight_total: float = 0.0) -> float:
    """The bar's real fraction, from completed work and the estimate split.

    - patching: the patcher's own count of applied items / its own total;
    - verifying: the patch phase's share is done;
    - testing: the patch share plus the rest, scaled by the WEIGHT of finished
      suites (recorded times, else placeholders) - not by how many lines have
      been printed;
    - every phase except the final `done` is capped below 1.0, so 100% can only
      come from the tool's own verdict. Pure, so the rule is a test.
    """
    if phase == "done":
        return 1.0
    if phase in ("patching", "rehearsing", "applying"):
        done_fraction = (min(1.0, patch_done / patch_total)
                         if patch_total else 0.0)
        raw = patch_share * done_fraction
    elif phase in ("verifying", "fallback"):
        raw = patch_share
    elif phase == "testing":
        done_fraction = (min(1.0, weight_done / weight_total)
                         if weight_total > 0 else 0.0)
        raw = patch_share + (0.99 - patch_share) * done_fraction
    else:
        raw = 0.0
    return round(max(0.0, min(0.99, raw)), 4)


# ---------------------------------------------------------------------------
#   The commands this tool runs - and everything it refuses to guess
# ---------------------------------------------------------------------------

#: The shells that can run apply-patches.ps1, in the order this PC should try.
#: PowerShell 7 (`pwsh`) first: a 5.1 child launched from a pwsh-hosted process
#: can inherit a PSModulePath that points only at pwsh's own modules, and then
#: 5.1 starts unable to find Get-FileHash - the 30-second failure the field
#: test hit on 2026-10-18. Windows PowerShell is still the fallback, and its
#: child gets its own module path appended (see `_child_env`).
SHELL_PREFERENCE = ("pwsh", "powershell")


def shell_choice(which=None) -> str:
    """The shell that can actually run the patcher on this PC.

    `pwsh` when it is installed, else Windows PowerShell; when neither exists
    this is a clear refusal, never a guess. `which` is injectable (it defaults
    to `shutil.which`) so the ordering is a unit test on every machine.
    """
    find = which or SHELL_WHICH
    for name in SHELL_PREFERENCE:
        found = find(name)
        if found:
            return found
    raise UpdateRefused(
        "no_shell",
        "This PC has neither PowerShell 7 (pwsh) nor Windows PowerShell "
        "(powershell), so apply-patches.ps1 cannot run. Install PowerShell, "
        "then start the update again.")


def _is_windows_powershell_5(shell) -> bool:
    """True for Windows PowerShell 5.1 (powershell.exe), never for pwsh.

    `ntpath.basename`, not `os.path.basename`: the path being judged is a
    Windows one even when this code is exercised on the required Linux
    backend job (which runs the suite with fake paths), and a host-specific
    basename would see the whole `C:\\...\\powershell.exe` string and say no.
    """
    name = ntpath.basename(str(shell or "")).lower()
    return name.startswith("powershell")


def _windows_powershell_module_dirs(env) -> list:
    """The module directories a 5.1 child must be told about, built from the
    child's own environment rather than hard-coded for one PC.

    Windows path rules are used (`ntpath`) whatever host runs this: the child
    is a Windows PowerShell and its module list is semicolon-separated, so the
    composition is a pure function of `env` that behaves identically on the
    Windows desk and the Linux backend job.
    """
    root = env.get("SystemRoot") or env.get("windir") or r"C:\Windows"
    program_files = env.get("ProgramFiles") or r"C:\Program Files"
    user = env.get("USERPROFILE") or ""
    dirs = [
        ntpath.join(root, "System32", "WindowsPowerShell", "v1.0", "Modules"),
        ntpath.join(program_files, "WindowsPowerShell", "Modules"),
    ]
    if user:
        dirs.append(ntpath.join(user, "Documents", "WindowsPowerShell", "Modules"))
    return dirs


def _is_python_program(program) -> bool:
    """True for the Python this PC runs the suites with (`python`, `py`, ...).

    Used only to tell the child environment something it must know (line-buffered
    output); the exact executable is never guessed for starting a program - the
    commands name it from `sys.executable`/the chosen shell.
    """
    name = ntpath.basename(str(program or "")).lower()
    if name.endswith(".exe"):
        name = name[:-4]
    return name == "py" or name.startswith("python")


def _child_env(shell, base=None, *, python=False) -> dict:
    """The environment one child gets: the caller's env, never wiped.

    For the Windows PowerShell 5.1 fallback the WindowsPowerShell module
    directories are APPENDED to PSModulePath (each only when missing), because
    a child of a pwsh-hosted process can inherit a module path that hides 5.1's
    own modules. A `pwsh` child - and every non-shell child - gets the
    caller's copy unchanged.

    `python=True` marks a Python child and sets `PYTHONUNBUFFERED=1`. MEASURED
    2026-11-21: a suite sweep's result lines are printed by the suite runner and
    forwarded by this tool; Python block-buffers a pipe, so without this the
    desktop's live log (and the update's own progress bound) can see nothing for
    tens of minutes while the sweep is really working. The desktop tells a
    healthy run from a wedged one by its output, so each line must land at once.

    PSModulePath is a WINDOWS environment value, so its entries are split and
    joined with Windows' own separator (`ntpath.pathsep`, always ';'), never
    with the host's: on the Linux backend job `os.pathsep` is ':' and would
    split `C:\\Program Files\\...` into pieces.
    """
    env = dict(os.environ if base is None else base)
    if _is_windows_powershell_5(shell):
        parts = [p for p in str(env.get("PSModulePath") or "").split(ntpath.pathsep) if p]
        for path in _windows_powershell_module_dirs(env):
            if path not in parts:
                parts.append(path)
        env["PSModulePath"] = ntpath.pathsep.join(parts)
    if python:
        env["PYTHONUNBUFFERED"] = "1"
    return env


def patcher_command(repo, backend, *, which=None) -> list:
    """The patcher, exactly as the documented line runs it, plus -SkipTests.

    Nothing about patching is reimplemented here: this is the script the owner
    would paste into PowerShell himself, with the suite phase left to step 3 of
    this tool (which runs the same suites, in parallel when asked). The shell is
    chosen by `shell_choice`: pwsh when this PC has it, else Windows PowerShell
    (with its own module path passed by `_run`/`_child_env`), else a refusal.
    """
    shell = shell_choice(which)
    return [
        shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
        str(Path(repo) / PATCHER_REL), "-BackendPath", str(Path(backend)),
        "-SkipTests",
    ]


def suites_command(repo, workers: int, backend=None) -> list:
    """run_suites.py with ONLY the worker count changed. Default stays 1.

    A mode that changed which suites run would not be a pace, it would be a
    different update; the list is the same glob for all three.

    `--ignore-update-lock` is passed because this IS the update's own suite
    phase: the update holds the lock (see `acquire_lock`), and its own checks
    are exactly what the lock exists to protect. Without it, run_suites.py
    would refuse the very run that holds the lock.

    `--backend-path` is passed whenever the caller knows the folder (every
    real update does): since R1 (2026-10-21) `run_suites.py` ignores the
    ambient `JARVIS_BACKEND` by default, and the update's proof run must be the
    LIVE folder this update just patched - explicitly, so not even a changed
    environment variable can redirect it."""
    command = [sys.executable, "-B", str(Path(repo) / SUITES_REL)]
    if backend is not None:
        command += ["--backend-path", str(Path(backend).resolve())]
    return command + ["--jobs", str(int(workers)), LOCK_BYPASS_FLAG]


def preflight(repo, backend) -> None:
    """Refuse, before anything runs, when this PC does not have what an update
    needs. The same two paths the desktop card already checks, checked again
    here because this tool is also reachable by hand."""
    if os.name == "nt":
        # The patcher IS a PowerShell script. On the PC this tool runs on, a
        # machine with neither shell cannot update at all - say so before the
        # folder checks pretend the rest of the update could happen. (Off
        # Windows the suite drives the flows with a fake runner and a fake
        # shell name, so it must stay runnable there; this tool ships for
        # Windows.)
        shell_choice()
    repo = Path(repo)
    backend = Path(backend)
    if not repo.is_dir():
        raise UpdateRefused("no_repo", f"There is no folder at {repo} to update from.")
    if not (repo / PATCHER_REL).is_file():
        raise UpdateRefused(
            "no_patcher",
            f"{repo} does not contain {PATCHER_REL}, so this is not the Atlas "
            "program folder.")
    if not (repo / SUITES_REL).is_file():
        raise UpdateRefused("no_runner",
                            f"{repo / SUITES_REL} is missing, so the checks cannot run.")
    if not backend.is_dir():
        raise UpdateRefused("no_backend", f"There is no folder at {backend} to update.")
    if not (backend / "jarvis_hud.py").is_file():
        raise UpdateRefused(
            "no_backend",
            f"{backend} does not contain jarvis_hud.py, so it is not the Atlas "
            "backend folder.")


# ---------------------------------------------------------------------------
#   Live-file verification: is the folder really the code this repo says?
# ---------------------------------------------------------------------------

def _same_bytes(one: bytes, other: bytes) -> bool:
    # Line endings do not count: a Windows checkout may hold CRLF copies of
    # files that are LF in the repository, and the checks read both the same.
    return one.replace(b"\r\n", b"\n") == other.replace(b"\r\n", b"\n")


def shipped_leaves(repo) -> list:
    """The file names `backend/_where.py`'s SHIPPED tuple says reach the PC.

    Read by parsing the tuple (`ast`), never by importing `_where`: importing it
    stages a scratch folder and sets TEMP, which is a test-runner behaviour this
    update tool has no business triggering. A `_where.py` without the tuple is
    a refusal rather than an empty check that would pass everything.
    """
    source = (Path(repo) / WHERE_REL).read_text(encoding="utf-8")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise UpdateRefused("no_shipped_list",
                            f"{WHERE_REL} does not parse: {exc}") from exc
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(target, ast.Name) and target.id == "SHIPPED"
                   for target in node.targets):
            continue
        if not isinstance(node.value, (ast.Tuple, ast.List)):
            continue
        rels = [element.value for element in node.value.elts
                if isinstance(element, ast.Constant) and isinstance(element.value, str)]
        if rels:
            return [rel.rsplit("/", 1)[-1] for rel in rels]
    raise UpdateRefused("no_shipped_list",
                        f"{WHERE_REL} has no SHIPPED list, so the live files "
                        "cannot be verified.")


def bounded_proof_phrase(bounded_result: dict) -> str:
    """The `ROUTE:` half that reports the bounded proof, skips included.

    THE COUNT IS THE CLAIM (Gemini's rulings 1 and 5.3, 2026-11-21). A check can
    pass while checks INSIDE its suite were skipped for this PC (measured
    2026-11-21: 4 inside `test_reconcile_live_backend`), and the card - which
    renders this one line verbatim - shows the count and the honesty marker
    COMPACTLY: `(9 of 9, 4 skipped - a subset, not the full suite)`. Ruling 5.3
    keeps that card line scannable and puts the full explanation in the
    transcript instead, where the `ALL DONE` line above says the bounded checks
    are "a subset, not the full suite" and the skip note says those skipped
    checks "are NOT counted as proven". The no-skip sentence is byte-identical
    to what it was before ruling 1.
    """
    skipped = bounded_result.get("skipped") or 0
    count = f"{bounded_result['passed']} of {bounded_result['total']}"
    if skipped:
        return (f"and the bounded checks above passed ({count}, {skipped} skipped - "
                "a subset, not the full suite)")
    return (f"and the bounded checks above passed ({count}); they are a subset, "
            "not the full suite")


def verify_live_files(repo, backend) -> list:
    """Every shipped file on the PC against its twin in this repository.

    A shipped file is copied whole by the patcher, so after a good update the
    two are byte-identical (modulo line endings). A difference means the folder
    is not the code this repository says - which is why it is a fallback
    trigger rather than a warning. The owner-only files a patch writes
    (`jarvis_gate.py`, `jarvis_hud.py`) are not in SHIPPED and are not
    compared: this repository has no version of them to compare against.

    THE CONTENT-HASH MANIFEST IS CHECKED FIRST (Gemini's ruling 4, 2026-11-21).
    When the live folder carries a valid `DEPLOY-MANIFEST`, every file it lists
    is compared with the size and sha256 the deploy recorded - so a file edited,
    half-written or deleted after the deploy is a failure, INCLUDING the five
    patched base files this repository has no twin for. The twin comparison
    below still runs, so the shipped bytes are proved against `jarvis-backend/`
    as well. A manifest that is there but cannot be validated is a failure that
    names it - never silently ignored, and never a reason to fall back to the
    patch stack. No manifest (an install from before the ruling) keeps exactly
    today's behaviour.
    """
    repo = Path(repo)
    backend = Path(backend)
    problems = []
    compared = 0
    if (backend / DEPLOY_MANIFEST_NAME).is_file():
        record = _read_deploy_manifest(backend)
        if not record.get("ok"):
            problems.append({"file": DEPLOY_MANIFEST_NAME,
                             "why": "corrupt: " + (record.get("why")
                                                   or "it cannot be validated")})
        else:
            for leaf in sorted(record.get("files") or {}):
                entry = record["files"][leaf]
                live = backend / leaf
                if not live.is_file():
                    problems.append({"file": leaf,
                                     "why": f"missing (it is listed in "
                                            f"{DEPLOY_MANIFEST_NAME})"})
                    continue
                try:
                    data = live.read_bytes()
                except OSError:
                    problems.append({"file": leaf, "why": "unreadable"})
                    continue
                if len(data) != entry["size"]:
                    problems.append({"file": leaf,
                                     "why": "size differs from "
                                            f"{DEPLOY_MANIFEST_NAME}"})
                elif hashlib.sha256(data).hexdigest() != entry["sha256"]:
                    problems.append({"file": leaf,
                                     "why": "differs from "
                                            f"{DEPLOY_MANIFEST_NAME}"})
    for leaf in shipped_leaves(repo):
        live = backend / leaf
        twin = repo / BASE_REL / leaf
        if not twin.is_file():
            continue                       # e.g. a resource this clone lacks
        if not live.is_file():
            problems.append({"file": leaf, "why": "missing"})
            continue
        try:
            live_bytes = live.read_bytes()
            twin_bytes = twin.read_bytes()
        except OSError:
            problems.append({"file": leaf, "why": "unreadable"})
            continue
        compared += 1
        if not _same_bytes(live_bytes, twin_bytes):
            problems.append({"file": leaf, "why": "differs"})
    if not compared and not problems:
        # Nothing had a twin to compare against: an empty or broken repository
        # must not verify green and then claim the install holds this
        # repository's bytes (a cl?one with no `jarvis-backend/` copy of the
        # shipped modules is exactly that case).
        problems.append({"file": "", "why": "nothing was compared - this "
                         "repository has no copies of the shipped files to "
                         "verify against"})
    return problems


# ---------------------------------------------------------------------------
#   The backups the patcher makes: restore them, never delete them
# ---------------------------------------------------------------------------

def backup_dirs(backend) -> list:
    """The patcher's `_jarvis-backup-*` folders, newest first.

    Both kinds are included: `_jarvis-backup-<stamp>` (the files a patch
    touches) and `_jarvis-backup-<stamp>-endings` (line-ending conversions).
    The script's own restore line copies from both, and this must match it.
    """
    backend = Path(backend)
    try:
        found = [entry for entry in backend.iterdir()
                 if entry.is_dir() and entry.name.startswith(BACKUP_PREFIX)]
    except OSError:
        return []
    # Newest first. The name breaks a tie: the patcher's stamp is the date and
    # time of the run, so a later stamp is a later run even when two folders
    # were made inside the same filesystem tick (which is what a test does).
    return sorted(found, key=lambda path: (path.stat().st_mtime, path.name),
                  reverse=True)


def newest_backup_set(backend) -> list:
    """The newest backup stamp's folders: the run's own restore set, or []."""
    dirs = backup_dirs(backend)
    if not dirs:
        return []
    for candidate in dirs:
        stamp = candidate.name[len(BACKUP_PREFIX):]
        if stamp.endswith("-endings"):
            continue
        return [entry for entry in dirs
                if entry.name in (BACKUP_PREFIX + stamp,
                                  BACKUP_PREFIX + stamp + "-endings")]
    return [dirs[0]]


def restore_backup(backend) -> dict:
    """Copy the newest backup set back over the backend folder.

    Every file is copied with its own relative path, exactly the shape the
    patcher's printed restore line uses. **The backup folders are never
    deleted** - an owner may still need them by hand, and a restore that
    destroys its own evidence is the second failure. Returns what it did so the
    card can say it in words.

    The BYTES are what is put back, not the backup's metadata: copying a
    read-only backup file's mode onto the live file would hand the safe pass a
    backend it cannot patch. For the same reason a live file the owner or
    Windows has made read-only is cleared for the copy (what the patcher's own
    `Copy-Item -Force` restore line does) - the clear happens on the LIVE file
    only; the backup that supplies the bytes is never altered."""
    backend = Path(backend)
    folders = newest_backup_set(backend)
    if not folders:
        return {"ok": False, "restored": 0, "folders": [],
                "why": "there is no _jarvis-backup-* folder to restore from"}
    restored = 0
    try:
        for folder in folders:
            for source in folder.rglob("*"):
                if not source.is_file():
                    continue
                target = backend / source.relative_to(folder)
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    shutil.copyfile(source, target)
                except PermissionError:
                    # A read-only live file (Windows attribute, or a POSIX
                    # owner chmod). Make the destination writable, then copy:
                    # the backup is only ever READ.
                    os.chmod(target, 0o666)
                    shutil.copyfile(source, target)
                restored += 1
    except OSError as exc:
        return {"ok": False, "restored": restored,
                "folders": [folder.name for folder in folders],
                "why": f"a file could not be put back: {exc}"}
    return {"ok": True, "restored": restored,
            "folders": [folder.name for folder in folders], "why": ""}


# ---------------------------------------------------------------------------
#   Reading the two programs' own lines
# ---------------------------------------------------------------------------

_SUITE_LINE = re.compile(r"^(ok|FAIL)\s+(\S+)\s+([0-9]+(?:\.[0-9]+)?)s\b")
#: A suite the runner left out by name ("skip  test_x.py  needs ..."). Not a
#: pass, and not a failure either.
_SUITE_SKIP = re.compile(r"^skip\s+(test_\S+\.py)\b")
_SUMMARY = re.compile(r"^(\d+) passed, (\d+) skipped, (\d+) failed$")
_ITEM = re.compile(r"^\s+(ok|FAIL|skip)\s+(\S+\.(?:patch|py))\b")


def parse_suite_line(line: str):
    """(name, seconds) for a finished suite's line, else None."""
    match = _SUITE_LINE.match(line)
    if not match:
        return None
    return match.group(2), float(match.group(3))


def parse_summary(line: str):
    """(passed, skipped, failed) from run_suites.py's final summary, else None."""
    match = _SUMMARY.match(line.strip())
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def patcher_result(exit_code, lines) -> dict:
    """What the patcher's own last lines say. Read, never guessed.

    Same three answers the desktop already reads off its output: did it
    finish, did it prove it, and did it warn that files were changed before it
    went wrong. `-SkipTests` alone can be a clean finish and can never be
    `proven`; the suites in step 3 are what prove this update.
    """
    text = "\n".join(lines)
    lower = text.lower()
    problems = ("DONE WITH PROBLEMS" in text
                or "patch(es) will not apply" in text)
    half_updated = ("half updated" in lower
                    or "were changed before this went wrong" in lower)
    return {
        "ok": exit_code == 0 and not problems,
        "problems": problems,
        "half_updated": half_updated,
        "touched_nothing": "nothing was changed" in lower
                           or "none of your backend files were changed" in lower,
        "lines": lines,
    }


#: The patch program's own words when its rehearsal or apply refused the stack.
#: Both spellings are here because the script has used both, and a refusal is
#: only ever recognised from the program's OWN sentence.
_REFUSAL_PHRASES = ("will not apply", "does not apply")
#: `51 patch(es) will not apply to your files as they are` - the count the card
#: names. Read, never invented: a transcript without it says so.
_REFUSAL_COUNT = re.compile(r"(\d+)\s+patch\(es\)\s+will\s+not\s+apply",
                            re.IGNORECASE)


def patch_refusal(lines) -> dict:
    """What the patcher's own transcript proves about a refused patch stack.

    THE ROUTE SWITCH IS EVIDENCE, NEVER A GUESS (measured 2026-11-21 00:25 PT).
    On a deploy-managed install the live files come from
    `tools/reconcile_live_backend.py`, not from a full `apply-patches.ps1` run,
    so the 160-patch stack rehearses on a copy, refuses a few dozen hunks and
    changes nothing - and the deploy tool IS the route that works there. But
    only THAT shape switches the run to the deploy route: the transcript must
    say, in the patch program's own words, that the patches will not apply AND
    that no backend file was changed, and it must not carry the half-updated
    warning. A refusal for another reason - Atlas still running, a missing
    file, a patch that failed part-way - is not evidence that the deploy route
    is the right answer, so it keeps today's behaviour and changes nothing.
    """
    text = "\n".join(lines)
    lower = text.lower()
    half_updated = ("half updated" in lower
                    or "were changed before this went wrong" in lower)
    nothing_changed = "none of your backend files were changed" in lower
    refused = any(phrase in lower for phrase in _REFUSAL_PHRASES)
    match = _REFUSAL_COUNT.search(text)
    return {
        "refused": refused and nothing_changed and not half_updated,
        "half_updated": half_updated,
        "nothing_changed": nothing_changed,
        "count": int(match.group(1)) if match else None,
    }


def refusal_route_words(refusal: dict) -> str:
    """The half of the `ROUTE:` sentence that says which route refused.

    The measured sentence this is taken from: *"the patch stack refused 51
    hunks on a deployed install; the deploy route carried the update"*. The
    count is used only when the patch program printed one; otherwise the words
    say the stack refused without a number, never a made-up count.
    """
    count = refusal.get("count")
    if count:
        return f"the patch stack refused {count} hunk(s) on this install"
    return "the patch stack refused to apply on this install"


# ---------------------------------------------------------------------------
#   The route is detected UP FRONT on a deploy-managed install (ruling 5.5)
# ---------------------------------------------------------------------------
#
# WHY (Gemini ruling 5.5, 2026-11-21). The measured automatic finish of
# 2026-11-21 00:25 PT lost ~three minutes to a REFUSAL it could have predicted:
# the live folder is deploy-managed, so the full 160-patch stack rehearsed on a
# copy and refused 51 hunks, changed nothing, and only then did the deploy route
# carry the update. Ruling 5.5: **check the install type UP FRONT** - if the
# live folder is deploy-managed, run `tools/reconcile_live_backend.py --apply`
# DIRECTLY as the primary route and skip the guaranteed refusal; fall back to
# `scripts/apply-patches.ps1` only for a legacy patch-only install.
#
# THE DETECTION IS EVIDENCE, NEVER A GUESS. Only things on the owner's own PC
# written by the deploy tool and by nothing else are evidence (see
# `tools/reconcile_live_backend.py`'s marker, manifest and backup steps):
#   * a VALID `DEPLOY-MANIFEST` beside `VERSION` - the deploy tool's own
#     content-hash record of the commit, version and bytes it deployed (Gemini's
#     ruling 4, 2026-11-21). This is the STRONGEST evidence and is preferred;
#     its `manifest_sha256` is recomputed from its own `files` map, so a record
#     that has been altered is not evidence but a refusal.
#   * `SOURCE-COMMIT` sitting BESIDE `VERSION` in the live folder - the older
#     release marker pair the deploy writes together. This stays the FALLBACK
#     for an install deployed before the manifest existed. The patch program
#     never writes SOURCE-COMMIT, and the app's own `VERSION` marker step never
#     does either, so both files together are deploy evidence; one alone is not.
#   * at least one `_jarvis-deploy-backup-tool-*` folder in the live folder -
#     the deploy tool's own backups, named by that tool and by nothing else.
# A manifest that is there but UNUSABLE (malformed, sealed wrong, or without its
# `VERSION`) is a REFUSAL, not a fallback: the caller refuses the update in the
# corrupt marker's own words instead of quietly running a patch stack that
# refuses a deploy-managed install by construction. Any other folder shape (a
# patched install with a `VERSION` file, an older install with neither) is a
# LEGACY PATCH-ONLY install: the patch stack runs first exactly as before, and
# the measured refusal shape remains the evidence that switches the run
# mid-way (that behaviour is unchanged).
#
# A DEPLOY REFUSAL IS STILL REPORTED VERBATIM AND CLAIMS NOTHING. When the
# detected deploy route refuses, the run does NOT fall back to the patch stack:
# on a deploy-managed install that stack is the route that refuses by
# construction, so trying it would only add the ~3 minutes this ruling exists
# to avoid. The deploy tool's own words are printed, one `ROUTE:` line says
# which route ran and why, and "both or neither" is untouched.

#: The deploy tool's own backup folder prefix (`tools/reconcile_live_backend.py`
#: writes `_jarvis-deploy-backup-tool-<stamp>`). Matched, never imported.
DEPLOY_BACKUP_PREFIX = "_jarvis-deploy-backup-tool-"
#: The deploy tool's own commit marker, written BESIDE the release `VERSION`.
SOURCE_COMMIT_NAME = "SOURCE-COMMIT"


def _read_deploy_manifest(backend) -> dict:
    """Validate the live `DEPLOY-MANIFEST` through the deploy tool's own reader.

    The deploy tool owns the manifest's shape and its seal, so this tool asks it
    rather than reimplementing the canonical string - two canonicalisers that
    drift apart would be a wrong answer delivered confidently. The module is
    loaded only when a manifest is actually there, so an install from before the
    ruling (or a program folder older than the deploy tool) never pays for it.
    An unavailable or broken tool is itself a corrupt-evidence answer: the
    manifest is present and this program cannot read it, which is exactly the
    case the caller must refuse rather than guess.
    """
    try:
        return load_deploy_tool().read_deploy_manifest(backend)
    except UpdateRefused as exc:
        return {"present": True, "ok": False, "doc": None, "files": {},
                "why": f"{DEPLOY_MANIFEST_NAME} is here but the deploy tool that "
                       f"reads it is not ({exc.message})"}
    except Exception as exc:                      # noqa: BLE001 - never a crash
        return {"present": True, "ok": False, "doc": None, "files": {},
                "why": f"the deploy tool could not read {DEPLOY_MANIFEST_NAME} "
                       f"({type(exc).__name__}: {exc})"}


def deploy_managed_evidence(backend) -> dict:
    """Is this live folder DEPLOY-MANAGED, and on what evidence? Never a guess.

    Returns `{"managed": bool, "why": <the evidence in words>, "backups": [...],
    "corrupt": <a sentence naming unusable evidence, or "">}`.

    A VALID `DEPLOY-MANIFEST` BESIDE `VERSION` IS THE STRONGEST EVIDENCE
    (Gemini's ruling 4, 2026-11-21): its `manifest_sha256` recomputes from its
    own files map, so it is the deploy tool's own record of the release it
    wrote, and it alone selects the deploy route. It is named in `why` first;
    the older `SOURCE-COMMIT` marker is the FALLBACK for an install deployed
    before the manifest existed, and the backup folders CORROBORATE either -
    they never select, because the tool never deletes them and one stale folder
    would otherwise send a legacy install down the deploy route forever.

    A MANIFEST THAT IS THERE BUT UNUSABLE IS A REFUSAL, NEVER A GUESS. A
    malformed file, an edited record whose seal no longer recomputes, or a
    manifest whose `VERSION` is missing fills `corrupt` with the reason; the
    caller refuses the update with those words instead of falling back to the
    patch stack or pretending no manifest exists. Only when the file is ABSENT
    does the old `SOURCE-COMMIT` logic run unchanged.
    """
    backend = Path(backend)
    reasons = []
    corrupt = ""
    version = backend / "VERSION"
    manifest = backend / DEPLOY_MANIFEST_NAME
    if manifest.is_file():
        record = _read_deploy_manifest(backend)
        if record.get("ok"):
            if not version.is_file():
                corrupt = (f"{DEPLOY_MANIFEST_NAME} is here and self-consistent, "
                           "but VERSION is not beside it, so the record cannot say "
                           "which release it belongs to")
            else:
                doc = record.get("doc") or {}
                shown = str(doc.get("commit") or "").strip()
                reasons.append(
                    f"{DEPLOY_MANIFEST_NAME} sits beside VERSION "
                    f"({shown[:12]}, {len(record.get('files') or {})} file(s) "
                    f"hashed, manifest_sha256 "
                    f"{str(doc.get('manifest_sha256') or '')[:12]})")
        else:
            corrupt = (record.get("why")
                       or f"{DEPLOY_MANIFEST_NAME} could not be validated")
    if corrupt:
        return {"managed": False, "why": corrupt, "corrupt": corrupt,
                "backups": _deploy_backup_folders(backend)}
    source = backend / SOURCE_COMMIT_NAME
    if not reasons and version.is_file() and source.is_file():
        digest = _read_text(source)
        # The deploy tool writes SOURCE-COMMIT as JSON (`{"commit": "<sha>", ...}`),
        # so the ROUTE line names the COMMIT, not the first twelve characters of
        # a JSON document. An unreadable shape is quoted as it is, never guessed.
        try:
            parsed = json.loads(digest) if digest else None
        except ValueError:
            parsed = None
        shown = (str(parsed.get("commit") or "").strip()
                 if isinstance(parsed, dict) else "")
        if shown and re.fullmatch(r"[0-9a-fA-F]{7,40}", shown):
            reasons.append(
                f"SOURCE-COMMIT sits beside VERSION ({shown[:12]})")
        # ANYTHING ELSE IS NOT EVIDENCE (measured 2026-11-21, audit): an empty
        # file, a non-JSON payload, or `{"commit": "not-a-commit"}` used to add
        # a "SOURCE-COMMIT sits beside VERSION" reason and select the deploy
        # route on no proof at all. The marker selects only when it carries a
        # real commit; the backup folders then corroborate it.
    backups = _deploy_backup_folders(backend)
    if backups and reasons:
        # CORROBORATION ONLY. The deploy tool never deletes its backup folders,
        # so one on its own is not evidence that this install came from the
        # deploy tool - a legacy patch-only install can have one from an old
        # attempt. It is added to the words only when the real marker already
        # selected the route.
        reasons.append(
            f"{len(backups)} {DEPLOY_BACKUP_PREFIX}* backup folder(s) are here "
            f"({backups[-1]})")
    return {"managed": bool(reasons), "why": "; ".join(reasons),
            "backups": backups, "corrupt": ""}


def _deploy_backup_folders(backend) -> list:
    """The deploy tool's own backup folder names in `backend`, sorted; [] on OSError."""
    try:
        return sorted(
            entry.name for entry in Path(backend).iterdir()
            if entry.is_dir() and entry.name.startswith(DEPLOY_BACKUP_PREFIX))
    except OSError:
        return []


def deploy_primary_words(evidence: dict) -> str:
    """The `ROUTE:` sentence's first half for a DETECTED deploy-managed install.

    The measured sentence this must read like: *"this install is deploy-managed
    (SOURCE-COMMIT sits beside VERSION (d7003442e)); the deploy route carried
    the update"*. The evidence is the detector's own words, never re-invented.
    """
    why = str(evidence.get("why") or "").strip()
    if why:
        return f"this install is deploy-managed ({why}), so the deploy route is its route"
    return "this install is deploy-managed, so the deploy route is its route"



def suite_result(exit_code, lines) -> dict:
    """What the suite run says, in counts. An unreadable answer is ambiguous.

    `ambiguous` is the honest third state the caller must treat as a failure:
    a run that printed no summary, or a worker that could not be watched, did
    not prove anything - the project's BLOCKED-is-never-a-pass rule.

    A WHOLE-SUITE SKIP HAS TWO REASONS, and they are kept apart. Most skips
    mean a file this PC does not have. The four visible-browser suites are
    skipped by `run_suites.py` even on the owner's PC because running them
    would open real browser windows: their skip line says "VISIBLE browser
    window" and names the opt-in. Those are therefore listed separately, so
    the caller never tells the owner he is missing a file he is not missing.
    """
    failed_names = []
    for line in lines:
        match = re.match(r"^FAIL\s+(\S+)", line)
        if match is not None:
            failed_names.append(match.group(1))
    skipped_suites = []
    visible_browser_suites = []
    for line in lines:
        match = re.match(r"^skip\s+(\S+)", line)
        if match is not None:
            skipped_suites.append(match.group(1))
            if VISIBLE_BROWSER_SKIP_WORDS in line:
                visible_browser_suites.append(match.group(1))
    summary = None
    for line in reversed(lines):
        got = parse_summary(line)
        if got is not None:
            summary = got
            break
    ambiguous = exit_code is None or summary is None
    failed = bool(failed_names) or (summary is not None and summary[2] > 0)
    unproven = bool(skipped_suites) or (summary is not None and summary[1] > 0)
    return {
        "ok": exit_code == 0 and not failed and not ambiguous,
        "failed": failed,
        "failed_names": failed_names,
        "skipped_suites": skipped_suites,
        "visible_browser_suites": visible_browser_suites,
        "ambiguous": ambiguous,
        "unproven": unproven,
        "summary": summary,
    }


# ---------------------------------------------------------------------------
#   The deploy route: the backend half of a deploy-managed install
# ---------------------------------------------------------------------------
#
# WHY THIS EXISTS (measured on the owner's PC, 2026-11-21 00:25-00:28 PT, the
# real end-to-end test). Desktop 0.2.487 was installed by its installer; the
# next start detected BackendOlder and ran the automatic finish. The backend
# half was the patch stack - and on THAT PC the live files come from
# `tools/reconcile_live_backend.py` (the published base plus the HUD deltas),
# not from a full `apply-patches.ps1` run. The stack rehearsed on a copy,
# refused 51 of its 160 patches ("51 patch(es) will not apply to your files as
# they are"), changed nothing, and the automatic finish read that as a broken
# backend half. The owner finished the same update by hand with
# `python -B tools/reconcile_live_backend.py --backend-path <live> --apply`
# (VERSION 0.2.487 written from the installed desktop, 0 refusals), and the app
# then said IN SYNC. So the deploy tool is the route that works on that PC.
#
# THE ROUTE IS CHOSEN WITH EVIDENCE, NEVER A GUESS. `apply-patches.ps1` stays
# the default for a patched install; only `patch_refusal`'s measured shape
# switches the run. The deploy tool's own refusal is reported VERBATIM and
# nothing is claimed: this tool never picks the deploy route on a hope that it
# will work. Everything reconcile does on `--apply` is reused (its planning,
# backup, rehearsal and release markers), not reimplemented here.

#: The deploy tool, imported once. Its own module is loaded from this file's
#: folder so the import cannot pick up another copy on `sys.path` and cannot
#: depend on the caller's working directory.
_DEPLOY_MODULE = None


def load_deploy_tool():
    """This checkout's `tools/reconcile_live_backend.py`, as a module.

    A refusal rather than an exception when the file is missing: an older
    program folder still patches the backend, and a card must say what is
    missing in words rather than show a traceback.
    """
    global _DEPLOY_MODULE
    if _DEPLOY_MODULE is not None:
        return _DEPLOY_MODULE
    import importlib.util
    path = Path(__file__).resolve().parent / DEPLOY_TOOL_REL.name
    if not path.is_file():
        raise UpdateRefused(
            "no_deploy_tool",
            f"{path} is missing, so the deploy route cannot run on this PC. "
            "The patch program refused the stack and this fallback is not in "
            "this program folder (git pull gets it).")
    spec = importlib.util.spec_from_file_location("reconcile_live_backend", path)
    if spec is None or spec.loader is None:       # pragma: no cover - loader shape
        raise UpdateRefused(
            "no_deploy_tool",
            f"{path} could not be loaded as a Python module, so the deploy "
            "route cannot run on this PC.")
    module = importlib.util.module_from_spec(spec)
    # MEASURED 2026-11-21 02:52 on the owner's PC: the deploy route could never
    # start. Python 3.12's `dataclasses` resolves `KW_ONLY` through
    # `sys.modules[cls.__module__].__dict__`, and a module executed WITHOUT
    # being registered in `sys.modules` therefore raises
    # "'NoneType' object has no attribute '__dict__'" at its first `@dataclass`
    # (`ShippedAction` at reconcile line 2296) - inside this loader, where the
    # in-app auto-finish only ever saw "the deploy route itself failed". The
    # file's own CLI imports it normally, so only this dynamic path was broken.
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(spec.name, None)
        raise
    _DEPLOY_MODULE = module
    return module


def _read_text(path) -> str:
    """One small file's stripped text, or "" when it cannot be read."""
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _installed_desktop_version(module, version_reader=None, desktop_exe=None) -> str:
    """The installed desktop's FileVersion, read the same way the deploy reads it.

    This is the value `VERSION` must hold: the deploy tool's own rule is the
    installed desktop's version, never this repository's root `VERSION`. An
    unreadable one is "" (reported), never a guess.
    """
    reader = version_reader or module.read_desktop_version
    try:
        exe = module.desktop_exe_path(desktop_exe)
        return str(reader(exe) or "").strip()
    except Exception:                             # noqa: BLE001 - never a crash
        return ""


def deploy_failure_words(lines, code) -> str:
    """The deploy tool's OWN refusal/verdict line, verbatim - never paraphrased.

    A refusal is printed by the tool as `REFUSED: ...`; a write that did not
    verify ends with `RESULT: FAIL ...`. Both are quoted exactly, because the
    card's promise is that a refusal the deploy tool made is reported in the
    words that tool used. Only when neither line is there does this say which
    exit code came back.
    """
    for line in lines:
        text = str(line or "").strip()
        if text.startswith("REFUSED:"):
            return text
    for line in reversed(lines):
        text = str(line or "").strip()
        if text.startswith("RESULT: FAIL"):
            return text
    return f"the deploy tool exited with code {code} and printed no verdict"


#: The pieces no patch carries (gate rows, a few routes). apply-patches.ps1
#: runs it on the patch route; the deploy route must too, or they never arrive
#: on a deploy-managed install (field test, 2026-12-28: 30 were missing).
REPAIR_TOOL_REL = Path("tools") / "repair_live_backend_gaps.py"


def _manifest_matches(backend, module) -> dict:
    """The manifest's files that are on disk exactly as it records them."""
    record = module.read_deploy_manifest(backend)
    if not record.get("ok"):
        return {}
    same = {}
    for leaf, entry in record["files"].items():
        try:
            if module.file_fingerprint((backend / leaf).read_bytes()) == entry:
                same[leaf] = entry
        except OSError:
            pass
    return same


def reseal_manifest(backend, module, before: dict, say) -> None:
    """Record the repaired bytes in DEPLOY-MANIFEST.

    The repair tool edits files the deploy has just recorded, so without this
    the update's own file check refuses them and undoes every update (field
    test, 2026-12-28). Only a file that matched the record BEFORE the repairs
    is re-recorded: one that was already different stays a failure.
    """
    record = module.read_deploy_manifest(backend)
    if not record.get("ok"):
        return
    files = dict(record["files"])
    changed = []
    for leaf, entry in before.items():
        try:
            now = module.file_fingerprint((backend / leaf).read_bytes())
        except OSError:
            continue
        if now != entry:
            files[leaf] = now
            changed.append(leaf)
    if not changed:
        return
    doc = record["doc"]
    try:
        blob = module.build_deploy_manifest(doc["commit"], doc["version"], files)
        temp = backend / (module.DEPLOY_MANIFEST + ".tmp")
        temp.write_bytes(blob)
        os.replace(temp, backend / module.DEPLOY_MANIFEST)
    except (OSError, module.Refused) as exc:
        say(f"NOTE  the repaired files could not be recorded ({type(exc).__name__})")
        return
    say("the repaired files were recorded: " + ", ".join(sorted(changed)))


#: The files as they were before the repairs, so an undo can put them back.
#: Not named like a deploy backup folder, so it is never counted as one.
REPAIR_SAVED_NAME = "_jarvis-repair-saved"


def save_repaired(backend, old: dict, say) -> list:
    """Write each repaired file's earlier bytes aside; return their names."""
    saved = []
    for leaf, data in old.items():
        try:
            if (backend / leaf).read_bytes() == data:
                continue
            (backend / REPAIR_SAVED_NAME).mkdir(exist_ok=True)
            (backend / REPAIR_SAVED_NAME / leaf).write_bytes(data)
        except OSError as exc:
            say(f"NOTE  {leaf} could not be kept for undo ({type(exc).__name__})")
            continue
        saved.append(leaf)
    return saved


def keep_repaired(backend, record: dict, leaves) -> None:
    """Tell the undo record about the files the repairs changed.

    The deploy tool's own backup wins when it has the file: that copy is older.
    """
    rows = record.setdefault("extra", [])
    have = {row.get("path") for row in rows}
    for leaf in leaves:
        if leaf not in have:
            rows.append({"path": leaf, "existed": True, "backup": leaf,
                         "folder": REPAIR_SAVED_NAME, "kind": "file"})


def run_repairs(repo, backend, say) -> None:
    """Run the repair tool with --apply --each. Each repair backs up its file,
    compiles it and rolls back on failure; one that cannot be made is said and
    never fails the update."""
    tool = Path(repo) / REPAIR_TOOL_REL
    if not tool.is_file():
        return
    try:
        run = subprocess.run(
            [sys.executable, "-B", str(tool), "--backend-path", str(backend),
             "--apply", "--each"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            timeout=600)
    except (OSError, subprocess.SubprocessError) as exc:
        say(f"NOTE  the repairs could not be run ({type(exc).__name__})")
        return
    for line in (run.stdout + run.stderr).splitlines():
        if line.startswith(("applied", "REFUSED")):
            say(line)
    if run.returncode != 0:
        say("NOTE  some repairs could not be made; the lines starting REFUSED say which")


#: Phone steps the owner chose to run without a card (docs/DECISIONS.md, 12
#: December 2026). A settings file from before that has no line for them, and a
#: missing line means "ask". The update never writes the line: it would loosen a
#: permission rule in his own file without a card.
NO_CARD_CHOSEN = {"phone_everyday": "opening an app you named, or play and pause",
                  "phone_screen_read": "reading the screen of an app you named"}


def still_asking_note(backend) -> str:
    """One line naming the chosen phone steps this PC still asks about, or ""."""
    tomllib = _toml()
    try:
        doc = tomllib.loads((Path(backend) / FRAMEWORK_NAME).read_text(encoding="utf-8"))
        lines = (doc.get("autonomy") or {}).get("tiers") or {}
        asked = [words for name, words in NO_CARD_CHOSEN.items() if name not in lines]
    except (AttributeError, OSError, ValueError):
        return ""
    if not asked:
        return ""
    return ("NOTE  Atlas still asks before these phone steps: " + "; ".join(asked)
            + ". Nothing was changed. To stop the cards, open Settings, What asks first, "
              "Your phone.")


def deploy_route(repo, backend, *, say=print, module=None, version_reader=None,
                 desktop_exe=None, skip_plugins=False, show=None,
                 resolve_shas=None, plugin_runner=None, probe_client=None,
                 token_reader=None, stamp=None, ref=None,
                 lane_preflight=None) -> dict:
    """Run the deploy tool's own `--apply` on this folder, then prove its result.

    THE WHOLE JOB THE PATCH ROUTE DID. The update lock is already held by the
    caller; this starts nothing else and stops nothing (the desktop stopped the
    backend before the run, exactly as for the patcher). The deploy writes the
    `$SHIPPED` modules, the HUD deltas and the release markers (`VERSION` from
    the installed desktop, `SOURCE-COMMIT` from the deployed commit) itself, and
    this function verifies the marker on disk against the installed desktop
    afterwards - a marker that could not be read or does not match is a failure,
    never a claim.

    The bytes carried are this folder's `HEAD`: the patcher applies the working
    tree, a clean checkout's working tree IS `HEAD`, and `HEAD` is the only ref
    the deploy tool's own worktree guard accepts without an override. THE FOLDER
    IS WHATEVER `update()` PINNED (the owner's ruling Q5, 2026-11-27): on the app
    path that is a clean detached worktree at the published release's commit, so
    `HEAD` here is a release rather than whatever checkout the app happened to
    run from. The commit is read from git, never guessed, so `SOURCE-COMMIT`
    names a real commit.

    THE ROUTE PROBES ARE SKIPPED, FOR A STATED REASON. The desktop stops the
    supervised backend before the backend half runs, so there is no server for
    the routes to answer - the app restarts it and reads both versions back
    itself, which is the stronger end-to-end proof. The deploy tool prints the
    skip with its reason, and its own "this is NOT a route pass" rule is kept.

    Returns a dict: `ok`, `code`, `ref`, `version`, `desktop_version`, `why`,
    `lines`. `lines` are the deploy tool's own output lines; `why` is the
    deploy tool's own refusal sentence when it made one.

    `ref` is a test seam only: `None` reads this checkout's `HEAD` (the
    production path), while the suite passes a commit because its temporary
    fixture repository has no git object store.
    """
    module = module or load_deploy_tool()
    repo = Path(repo)
    backend = Path(backend)
    if not ref:
        try:
            ref = module.git_rev_parse(repo, "HEAD")
        except module.Refused as exc:
            return {"ok": False, "code": None, "ref": "", "version": "",
                    "desktop_version": "",
                    "why": f"the deploy route could not read the commit this program "
                           f"folder is on ({exc})",
                    "lines": []}
    lines = []

    def tell(line: str) -> None:
        lines.append(line)
        say(line)

    skip_reason = ("the backend is stopped for this update, so the live routes "
                   "cannot answer; the app restarts it and reads both versions "
                   "back afterwards")
    try:
        code = module.run_deploy(
            repo, backend, apply=True, ref=ref, skip_plugins=skip_plugins,
            out=tell, desktop_exe=desktop_exe, version_reader=version_reader,
            show=show, resolve_shas=resolve_shas, probe_client=probe_client,
            token_reader=token_reader, plugin_runner=plugin_runner,
            stamp=stamp, skip_probes=skip_reason, lane_preflight=lane_preflight)
    except module.Refused as exc:
        tell(f"REFUSED: {exc}")
        return {"ok": False, "code": 2, "ref": ref, "version": "",
                "desktop_version": "",
                "why": f"REFUSED: {exc}", "lines": lines}
    except Exception as exc:                      # noqa: BLE001 - never a crash
        return {"ok": False, "code": None, "ref": ref, "version": "",
                "desktop_version": "",
                "why": f"the deploy route itself failed ({type(exc).__name__}: {exc})",
                "lines": lines}

    version = _read_text(backend / "VERSION")
    desktop_version = _installed_desktop_version(module, version_reader, desktop_exe)
    report = {"ok": False, "code": code, "ref": ref, "version": version,
              "desktop_version": desktop_version,
              "why": deploy_failure_words(lines, code), "lines": lines}
    if code != 0:
        return report
    before = _manifest_matches(backend, module)
    old = {}
    for leaf in before:
        try:
            old[leaf] = (backend / leaf).read_bytes()
        except OSError:
            pass
    run_repairs(repo, backend, tell)
    note = still_asking_note(backend)
    if note:
        tell(note)
    report["repaired"] = save_repaired(backend, old, tell)
    reseal_manifest(backend, module, before, tell)
    # SUCCESS IS THE SAME PROOF AS TODAY, read back: the bytes are proved by the
    # caller's `verify_live_files`, and the shared marker must equal the version
    # of the desktop that is installed - the number the HUD compares.
    if not desktop_version:
        report["why"] = ("the deploy wrote the files, but the installed desktop's "
                         "version could not be read, so the release marker cannot be "
                         "proved and the two halves are not claimed to match")
        return report
    if version != desktop_version:
        report["why"] = (f"the deploy wrote the files, but VERSION reads {version!r} "
                         f"and the installed desktop is {desktop_version!r}, so the "
                         f"two halves are not proved to match")
        return report
    report["ok"] = True
    report["why"] = ""
    return report


# ---------------------------------------------------------------------------
#   Events - the one machine interface the desktop card reads
# ---------------------------------------------------------------------------

def emit_event(say, phase: str, **fields) -> dict:
    """Print one `JARVIS-EVENT {json}` line and return the payload.

    `None` fields are left out rather than serialised as null: the desktop's
    parser treats a missing field as "not said", and a null it has to special
    case is the kind of shape that grows a bug later.
    """
    payload = {"kind": KIND, "phase": phase}
    payload.update({key: value for key, value in fields.items() if value is not None})
    say(EVENT_PREFIX + json.dumps(payload, sort_keys=True))
    return payload


# ---------------------------------------------------------------------------
#   Running a child and reading it as it goes
# ---------------------------------------------------------------------------

# THE PROOF STAGE'S OWN SIGN OF LIFE (measured on the owner's PC, 2026-11-21).
#
# That day's automatic finish for desktop 0.2.491 started at 07:07 PT. The
# deploy route carried the file half (VERSION 0.2.491 at 07:11), delivered the
# look spec and recorded the everyday lane's model, then the proof suites ran.
# At 07:55 PT - 48m 10s in - the desktop's silence bound ended that HEALTHY run:
#
#   "The patch run was ended by the silence bound after 48m 10s (no new output
#    arrived for 15m) ... Restart Atlas and it will read IN SYNC."
#
# The backend half had genuinely succeeded (the restart logged IN SYNC), and the
# lane restore line was there. The only fault was that ONE proof suite can print
# nothing for more than 15 minutes between suite boundaries
# (`test_live_settings_parity.py` was one; the previous full run took ~48-57
# minutes), so "the child printed nothing" was read as evidence of a stall.
#
# THE FIX IS THE HEARTBEAT, NOT A WEAKER BOUND. While the suites child is quiet
# this tool prints the line below at least every five minutes, so the app's
# silence clock is reset by the tool's own real progress. The desktop's
# fifteen-minute silence bound stays exactly as it is and now means what it
# should: the heartbeat AND the child's output both stopped, a real hang. Five
# minutes is less than a third of fifteen, so the heartbeat itself can never be
# late enough to trip the bound. Real child output still flows through
# unchanged; every child line only resets this clock, it is never replaced.
PROOF_HEARTBEAT_PREFIX = "PROOF: "
#: At least this often while the suites child is silent. Must stay WELL under
#: `backend_update.rs`'s `SCRIPT_SILENCE_LIMIT` (15 minutes) - the Rust test
#: `the_proof_stage_heartbeats_well_inside_the_silence_bound` pins both numbers.
PROOF_HEARTBEAT_SECONDS = 300.0
#: What the line says the proof is doing, in the owner's words.
PROOF_HEARTBEAT_DETAIL = "checking the backend against the live folder"
#: How long one wait for the child's next line lasts before the loop looks at
#: the clock again. Small enough that a heartbeat is never visibly late, large
#: enough that a quiet hour is not a busy loop.
HEARTBEAT_POLL_SECONDS = 1.0

#: Returned by a `next_line`: the child printed nothing before the poll passed.
_QUIET = object()
#: Returned by a `next_line`: the child has closed its output.
_ENDED = object()


def elapsed_words(seconds) -> str:
    """The heartbeat's own clock: `24m 05s`, `1h 07m`, `0m 42s`.

    Whole seconds, minutes never shown as "0h", and the seconds always two
    digits so the line reads like a timestamp rather than a tally."""
    total = max(0, int(seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes:02d}m"
    return f"{minutes}m {secs:02d}s"


def proof_heartbeat_words(elapsed) -> str:
    """The one heartbeat line, exactly as the app's log and tail show it.

    Example (the measured 24-minute mark of a proof stage):
    `PROOF: still running - 24m 05s elapsed, checking the backend against the
    live folder`. Pure, so the words are a test."""
    return (f"{PROOF_HEARTBEAT_PREFIX}still running - "
            f"{elapsed_words(elapsed)} elapsed, {PROOF_HEARTBEAT_DETAIL}")


class _ProofHeartbeat:
    """Prints the proof stage's line on a quiet clock, on injected time.

    `beat(now)` prints one line when `interval` seconds have passed since the
    last thing this run said (a child line or a heartbeat), and nothing before
    then; `saw_output(now)` is a real child line, which is progress of its own
    and restarts the clock. `started` is when the suites child started, so the
    elapsed time in the line is the run's, not the interval's. Pure enough to
    drive every branch with a fake clock - no five-minute wait is ever real.
    """

    def __init__(self, say, started, *, interval=PROOF_HEARTBEAT_SECONDS):
        self.say = say
        self.started = float(started)
        self.last = float(started)
        self.interval = float(interval)
        self.printed = 0

    def beat(self, now) -> "str | None":
        """Print the heartbeat when due; return the line, else `None`."""
        now = float(now)
        if now - self.last < self.interval:
            return None
        self.last = now
        self.printed += 1
        line = proof_heartbeat_words(now - self.started)
        self.say(line)
        return line

    def saw_output(self, now) -> None:
        """A real child line is the run's own progress: restart the clock."""
        self.last = float(now)


def _is_proof_stage(argv) -> bool:
    """True when this command is the proof suite runner.

    `_run` sees the exact command it was handed, exactly as it already looks at
    `argv[0]` to decide a child's environment. This is how the proof stage is
    told from the patcher (whose own lines already arrive per patch) without
    changing the runner contract every test injects with.
    """
    return any(Path(str(part)).name == SUITES_REL.name for part in argv)


def follow_child(next_line, on_line, heartbeat=None, *, clock=time.monotonic) -> None:
    """Hand every child line to `on_line`; on a quiet poll, let the heartbeat speak.

    `next_line()` returns a line, `_QUIET` when its wait passed with nothing, or
    `_ENDED` when the child closed its output. `clock()` reads the wall clock.
    Both are injected, so the rule "a healthy proof stage must never look
    silent" is a test with a fake child and a fake clock, never a wait.
    """
    while True:
        got = next_line()
        if got is _ENDED:
            return
        now = clock()
        if got is _QUIET:
            if heartbeat is not None:
                heartbeat.beat(now)
            continue
        if heartbeat is not None:
            heartbeat.saw_output(now)
        on_line(str(got).rstrip("\r\n"))


def _follow_pipe(stream, on_line, heartbeat) -> None:
    """`follow_child` over a real pipe: a reader thread does the blocking read.

    Windows pipes have no read timeout, so a thread waits on the pipe and this
    side takes one line at a time from a queue - a queue wait that comes back
    empty is the child being quiet, which is where `follow_child` lets the
    heartbeat print. stdout and stderr are one pipe, so the order is the
    child's."""
    lines: "queue.Queue" = queue.Queue()
    errors = []

    def pump() -> None:
        try:
            for line in stream:
                lines.put(line)
        except Exception as exc:            # noqa: BLE001 - reported, not swallowed
            errors.append(exc)
        finally:
            lines.put(_ENDED)

    threading.Thread(target=pump, name="update-child-reader", daemon=True).start()

    def next_line():
        try:
            return lines.get(timeout=HEARTBEAT_POLL_SECONDS)
        except queue.Empty:
            return _QUIET

    follow_child(next_line, on_line, heartbeat)
    if errors:
        raise errors[0]


def _run(cmd, cwd, on_line) -> "int | None":
    """Run one child, hand every line to `on_line`, return its exit code.

    stdout and stderr share one pipe, so the order the programs printed in is
    the order the card shows. `None` means the child could not be watched to
    its end - the caller treats that as ambiguous, never as a pass.

    A Windows PowerShell 5.1 child gets `_child_env`'s environment (the
    caller's env with the WindowsPowerShell module dirs appended) so its own
    cmdlets are discoverable even when the parent was started by pwsh. A Python
    child gets `PYTHONUNBUFFERED=1` so each line it prints arrives at once
    (see `_child_env`); every other child inherits the caller's environment.

    THE PROOF CHILD ALSO GETS A HEARTBEAT. `backend/run_suites.py` can be quiet
    for more than fifteen minutes while one long suite runs, and the desktop
    would read that silence as a hang (measured 2026-11-21: a healthy run was
    ended at 48m 10s). So while the suites child is silent this runner prints
    its own `PROOF:` line every five minutes; every real child line still goes
    to `on_line` unchanged and restarts that clock. A patcher or deploy child
    is untouched - its own lines are already frequent and are what the app
    sees."""
    argv = [str(part) for part in cmd]
    env = None
    if argv:
        shell = _is_windows_powershell_5(argv[0])
        python = _is_python_program(argv[0])
        if shell or python:
            env = _child_env(argv[0], python=python)
    heartbeat = (_ProofHeartbeat(print, time.monotonic())
                 if _is_proof_stage(argv) else None)
    try:
        child = subprocess.Popen(
            argv, cwd=str(cwd), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
        )
    except OSError as exc:
        on_line(f"the program could not be started: {exc}")
        return None
    try:
        if child.stdout is not None:
            if heartbeat is None:
                for line in child.stdout:
                    on_line(line.rstrip("\r\n"))
            else:
                _follow_pipe(child.stdout, on_line, heartbeat)
        return child.wait()
    except Exception as exc:               # noqa: BLE001 - never a crash
        try:
            child.kill()
        except OSError:
            pass
        on_line(f"the program could not be watched to its end: {exc}")
        return None


# ---------------------------------------------------------------------------
#   The owner's everyday model lane: read, put back, report
# ---------------------------------------------------------------------------

def lane_url(env=None) -> "str | None":
    """The everyday lane's URL, or None when it does not name THIS PC.

    `OLLAMA_URL` is the backend's own setting - the one address the chat uses -
    and it is honoured only when it is loopback: this step must never reach
    another machine's models. An unset/blank value falls back to the same
    loopback default the live backend uses (`jarvis_models.DEFAULT_OLLAMA_URL`),
    because that is the address the backend itself would talk to.
    """
    raw = (os.environ.get("OLLAMA_URL") if env is None else env) or ""
    raw = raw.strip() or DEFAULT_OLLAMA_URL
    try:
        parsed = urllib.parse.urlsplit(raw)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    if parsed.hostname.lower() not in LANE_LOOPBACK_HOSTS:
        return None
    return raw.rstrip("/")


def _lane_opener():
    """An opener with NO proxy, so a configured internet proxy cannot swallow a
    127.0.0.1 request (`jarvis_local_http` exists for the same reason in the
    live backend, which this tool must not import)."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def lane_models(url=None, *, timeout=LANE_READ_TIMEOUT) -> dict:
    """The everyday lane's resident models, as `GET /api/ps` reports them.

    `{"ok": bool, "why": str, "models": [{"model": name, "context": N}]}`. The
    two numbers are the same ones the field battery's PRESETS row and
    `jarvis_power_switch` read. An answer that cannot be read is `ok=False` with
    the reason; the caller then restores nothing and says so, and no model name
    is ever invented.
    """
    target = url if url is not None else lane_url()
    if not target:
        return {"ok": False, "why": "OLLAMA_URL is not a loopback address on this PC",
                "models": []}
    request = urllib.request.Request(target + "/api/ps")
    try:
        with _lane_opener().open(request, timeout=timeout) as reply:
            body = json.loads(reply.read().decode("utf-8", "replace") or "{}")
    except Exception as exc:               # noqa: BLE001 - a read never stops an update
        return {"ok": False, "why": f"{type(exc).__name__}: {exc}"[:200], "models": []}
    models = []
    for entry in (body or {}).get("models") or []:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or entry.get("model") or "").strip()
        if not name:
            continue
        context = entry.get("context_length")
        models.append({
            "model": name,
            "context": int(context) if isinstance(context, (int, float)) and context > 0 else None,
        })
    return {"ok": True, "why": "", "models": models}


def lane_warm(model, context, url=None, *, timeout=LANE_WARM_TIMEOUT) -> dict:
    """Load `model` at `context` on the everyday lane. {"ok": bool, "why": str}.

    The request is the owner's own preload shape (`jarvis_power_switch.
    EverydayOllama.load` / `jarvis_agent.warm_everyday`): `POST /api/generate`
    with the model and `options.num_ctx`, and NO keep_alive (Ollama's own
    setting stays in charge). A body WITHOUT a context is never sent - that is
    the 2026-10-10 bug that silently reloaded the everyday lane at 2,048 instead
    of its 196,608 window.
    """
    target = url if url is not None else lane_url()
    if not target:
        return {"ok": False, "why": "OLLAMA_URL is not a loopback address on this PC"}
    if not model:
        return {"ok": False, "why": "no model was recorded"}
    try:
        num_ctx = int(context)
    except (TypeError, ValueError):
        num_ctx = 0
    if num_ctx <= 0:
        return {"ok": False, "why": "the recorded context is not a positive number"}
    body = json.dumps({"model": str(model), "options": {"num_ctx": num_ctx}}).encode("utf-8")
    request = urllib.request.Request(
        target + "/api/generate", data=body,
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with _lane_opener().open(request, timeout=timeout) as reply:
            reply.read()
    except Exception as exc:               # noqa: BLE001 - a warm never stops an update
        return {"ok": False, "why": f"{type(exc).__name__}: {exc}"[:200]}
    return {"ok": True, "why": ""}


#: The lane probes the update flow calls. Functions at module level so a test can
#: put a fake here (the same shape `SHELL_WHICH` uses at the top of the suite) -
#: the tool's suite must never touch the owner's real Ollama.
def read_lane_models() -> dict:
    """The everyday lane's resident models now. A seam: tests put a fake here."""
    return lane_models()


def warm_lane_model(model, context) -> dict:
    """Load the recorded model at the recorded context. A seam: tests replace it."""
    return lane_warm(model, context)


def lane_state_path(backend) -> Path:
    """Where the pre-suite lane record lives: inside the backend's own logs."""
    return Path(backend) / LOG_DIR / LANE_STATE_NAME


def _lane_resident(probe) -> "tuple | None":
    """(model, context) from one `lane_models`-shaped answer, or None when empty."""
    for entry in (probe or {}).get("models") or []:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("model") or "").strip()
        if not name:
            continue
        context = entry.get("context")
        if not (isinstance(context, (int, float)) and context > 0):
            context = None
        return name, context
    return None


def record_lane_state(backend, *, read=None, path=None) -> dict:
    """Read the everyday lane and WRITE the record before the proof suites.

    Returns the record (also what was written): `ok` (the read answered),
    `why` (when it did not), `model`/`context` (what was resident, either may be
    None), and `recordedAt`. A read that failed is recorded with its reason, so
    a run the desktop ends can still say why nothing was restored - and so a
    record can never be mistaken for "the lane was empty". Writing the record is
    best-effort: an unwritable log folder does not fail the backend update.
    """
    read = read or read_lane_models
    target = Path(path) if path is not None else lane_state_path(backend)
    try:
        probe = read()
    except Exception as exc:               # noqa: BLE001 - a read never stops an update
        probe = {"ok": False, "why": f"{type(exc).__name__}: {exc}", "models": []}
    resident = _lane_resident(probe) if probe.get("ok") else None
    record = {
        "recordedAt": time.time(),
        "ok": bool(probe.get("ok")),
        "why": str(probe.get("why") or ""),
        "model": resident[0] if resident else None,
        "context": resident[1] if resident else None,
    }
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f"{target.name}.tmp-{os.getpid()}")
        temporary.write_text(json.dumps(record), encoding="utf-8")
        os.replace(temporary, target)
    except OSError:
        pass                            # the update's own restoring still works
    return record


def restore_lane(record, *, read=None, warm=None, say=print) -> dict:
    """Put the recorded everyday model back if the proof suites left another one.

    One decision function over the injected `read`/`warm` calls, so the four
    cases are tests rather than hopes. It always prints exactly ONE `LANE:` line
    - the run report must say what was done - and never raises. Returns
    `{"done": bool}`: `done` is False exactly when the lane could not be
    restored or could not be checked, which is when the record is left for the
    desktop's one retry.

    NEVER A GUESS: an unreadable record restores nothing; a lane that cannot be
    read after the suites restores nothing (a blind warm could load a model
    whose name this run never recorded); a recorded model with no recorded
    context is not warmed at all (that is the 2026-10-10 2,048-token bug).
    """
    read = read or read_lane_models
    warm = warm or warm_lane_model

    def tell(line: str) -> None:
        say(LANE_PREFIX + line)

    if not record.get("ok"):
        tell("the everyday lane could not be read before the proof suites "
             f"({record.get('why') or 'no answer'}); nothing was restored.")
        return {"done": True}
    model = str(record.get("model") or "").strip()
    context = record.get("context")
    if not model:
        tell("the everyday lane had no model resident before the proof suites; "
             "nothing was restored.")
        return {"done": True}
    if not (isinstance(context, (int, float)) and context > 0):
        tell(f"the everyday lane held {model} before the proof suites but did not "
             "report a context it was loaded at - warming it without one would "
             f"reload it at a smaller window, so nothing was restored.")
        return {"done": True}

    try:
        after = read()
    except Exception as exc:               # noqa: BLE001 - never a crash
        after = {"ok": False, "why": f"{type(exc).__name__}: {exc}", "models": []}
    if not after.get("ok"):
        tell(f"the everyday lane could not be read after the proof suites "
             f"({after.get('why') or 'no answer'}), so whether {model} at "
             f"{int(context)} is still resident is not claimed; nothing was restored.")
        return {"done": False}
    resident = _lane_resident(after)
    if resident and resident[0] == model and resident[1] == int(context):
        tell(f"the everyday lane still holds {model} at {int(context)} - the proof "
             "suites left it alone.")
        return {"done": True}
    was = ("left it with no model resident" if not resident else
           f"left it on {resident[0]}"
           + (f" at {resident[1]}" if resident[1] else ""))
    try:
        warmed = warm(model, int(context))
    except Exception as exc:               # noqa: BLE001 - never a crash
        warmed = {"ok": False, "why": f"{type(exc).__name__}: {exc}"}
    if not warmed.get("ok"):
        tell(f"the proof suites {was}; warming the recorded {model} at "
             f"{int(context)} failed ({warmed.get('why') or 'no answer'}), so the "
             "lane is not claimed to be back.")
        return {"done": False}
    try:
        again = read()
    except Exception as exc:               # noqa: BLE001 - never a crash
        again = {"ok": False, "why": f"{type(exc).__name__}: {exc}", "models": []}
    back = _lane_resident(again) if again.get("ok") else None
    if back and back[0] == model and back[1] == int(context):
        tell(f"the proof suites {was}; warmed the recorded {model} at "
             f"{int(context)} again and read it back in place.")
        return {"done": True}
    if back:
        reads = f"the lane now reads {back[0]}" + (f" at {back[1]}" if back[1] else "")
    elif again.get("ok"):
        reads = "the lane now reads no model resident"
    else:
        reads = f"the lane could not be read to check ({again.get('why') or 'no answer'})"
    tell(f"the proof suites {was}; warmed the recorded {model} at {int(context)} "
         f"again, but {reads}, so it is not claimed to be back.")
    return {"done": False}


def restore_lane_after_suites(backend, record, *, read=None, warm=None,
                              say=print, path=None) -> dict:
    """`restore_lane`, then forget the record once the lane is back.

    A `done: False` restore leaves the record behind on purpose: the desktop
    runs `--restore-lane` after a run that ends before this tool can, and that
    is its retry.
    """
    result = restore_lane(record, read=read, warm=warm, say=say)
    if result.get("done"):
        target = Path(path) if path is not None else lane_state_path(backend)
        try:
            target.unlink()
        except OSError:
            pass
    return result


def restore_saved_lane(backend, *, read=None, warm=None, say=print,
                       path=None, now=None) -> int:
    """`--restore-lane`: the desktop's restore after a run it ended itself.

    Reads the record written before the proof suites and restores the lane from
    it. A missing record prints nothing (this tool's own ending already put the
    lane back). The record is ALWAYS removed after this one attempt, even when
    the restore failed or the record could not be read - so a stale record can
    never override a model the owner picks later. Returns 0 always: the update
    is over, and the one `LANE:` line is the report.
    """
    target = Path(path) if path is not None else lane_state_path(backend)
    if not target.is_file():
        return 0
    try:
        record = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(record, dict):
            record = {}
    except (OSError, ValueError):
        record = {}
    try:
        target.unlink()
    except OSError:
        pass
    if not record:
        say(LANE_PREFIX + "the record of the model lane left by the proof run is "
            "unreadable, so nothing was restored.")
        return 0
    stamp = record.get("recordedAt")
    age = (now if now is not None else time.time()) - stamp if isinstance(stamp, (int, float)) else None
    if age is None or age > LANE_RECORD_MAX_AGE_SECONDS or age < -60:
        say(LANE_PREFIX + "the record of the model lane left by the proof run is "
            f"not from this run (older than {LANE_RECORD_MAX_AGE_SECONDS // 3600} "
            "hours), so nothing was restored from it.")
        return 0
    restore_lane(record, read=read, warm=warm, say=say)
    return 0


# ---------------------------------------------------------------------------
#   The bounded post-update proof (Gemini rulings 5.1 and 5.2, 2026-11-21)
# ---------------------------------------------------------------------------
#
# WHY. The in-app auto-finish AND the "Update everything" press both run this
# tool, and both used to run the FULL suite list as their proof stage. On the
# owner's PC that list takes ~48-65 minutes (measured 2026-11-21: a healthy
# proof stage was ended by the app's bound at 48m 10s). An end-user update must
# finish in minutes, not over an hour, so the app's proof is now a BOUNDED
# post-update smoke + invariant subset of a few minutes. The full sweep is still
# there for a developer by hand: `--full-proof`.
#
# WHAT THE BOUNDED PROOF CHECKED (ruling 5.1's own list), IN FOUR REAL PHASES:
#
#   1. module imports          every module this repository ships whole is
#                              `py_compile`d from the LIVE folder, then every
#                              one of them is imported from it in one fresh
#                              Python process - a syntax error or a missing
#                              import is the whole backend down, so it goes
#                              first;
#   2. instant API answers     the LIVE folder's own `jarvis_hud.py` is started
#                              on a spare loopback port with a one-shot token,
#                              and `/api/version`, `/api/status` and
#                              `/api/presets` must each answer 200 - the three
#                              instant routes every screen reads;
#   3. core invariants         the real, cheap checks that already exist and
#                              prove the core promises this update must not
#                              break: `tools/check_egress_gate.py` (every
#                              outbound host still names the egress gate),
#                              `backend/test_gate_egress.py` (the approval gate's
#                              own egress rules), `backend/test_reconcile_live_backend.py`
#                              (the deploy tool's contract) and
#                              `backend/test_projects.py` (Projects still work);
#   4. look spec & config      the release's own content is really in place: the
#                              live `jarvis-visual-spec.json` is the release's
#                              copy (structural compare, as `spec_drift.rs`
#                              makes), and the live `jarvis-framework.toml`
#                              parses and its `[tools].enabled` list reads.
#
# THE FILE HALF IS UNCHANGED. Bytes and release markers are still proved by
# `verify_live_files` and the deploy's own read-back, before this proof starts.
# The look spec is still DELIVERED with the file half (step 2b), never by this
# proof; phase 4 only verifies it.
#
# HONEST ENDING. A bounded pass is a claim about THIS SUBSET and nothing more:
# the ending words say "proven by the bounded checks (N of N)" and name the full
# sweep as the thing that was not run. The full-sweep ending
# ("ALL DONE - the backend is patched and proven") is printed only by
# `--full-proof`. The desktop's `read_verdict` still reads "patched and proven"
# in the bounded line, because the bounded pass IS the app path's proof - but
# the line itself never pretends the full check ran.
#
# THE PROGRESS LINE (ruling 5.2). While the subset runs, the Updates card gets
# exactly one shape per check:
#
#     PROOF: Step 2/4 - instant API answers - 1 of 1
#
# (`Step <phase>/<4 phases> - <phase name> - <checks done> of <checks in phase>`;
# the phase's `0 of N` line opens it). The five-minute heartbeat from #1442 is
# unchanged and still covers a quiet child, so no app bound can fire on a
# healthy bounded run; the bounded proof itself is expected to finish in a few
# minutes, well inside it.

#: The four real phases, in order. `PROOF: Step N/4` uses the index (N) and the
#: total here (M), and the phase's `name` is printed verbatim on the card.
BOUNDED_PROOF_PHASES = (
    {"id": "imports", "name": "module imports"},
    {"id": "answers", "name": "instant API answers"},
    {"id": "invariants", "name": "core invariants"},
    {"id": "spec", "name": "look spec & config"},
)
#: The prefix and shape of the progress line the Updates card shows (ruling 5.2).
PROOF_STEP_PREFIX = "PROOF: Step "
PROOF_STEP_SHAPE = ("PROOF: Step {step}/{steps} - {phase} - {done} of {total}")
#: The checks phase 3 runs on EVERY update, each by its BARE suite name through the
#: real runner (`backend/run_suites.py <name> --jobs 1`), staged from this update's
#: own copy as CI runs them. tools/update_checks.py adds more for what changed.
BOUNDED_INVARIANT_SUITES = checks_lib.FLOOR_SUITES + checks_lib.STANDING_SUITES
#: The egress gate census, a real command that already exists.
EGRESS_CHECKER_REL = Path("tools") / "check_egress_gate.py"
#: How long the live HUD may take to answer its first request before the
#: instant-answers check is a failure. The HUD imports the whole backend at
#: start-up; selftest.py gives it 30 seconds, and this is generous without
#: letting a truly wedged start-up sit inside the bounded proof.
PROOF_HUD_START_SECONDS = 60.0
#: One HTTP read against the live HUD, once it is up. 30 s, not 10 (2026-12-26):
#: these are the FIRST reads of a brand-new process, so every cache is cold, and
#: a busy PC can take longer than 10 s over `/api/presets`, which also asks the
#: graphics cards. A wedged route still fails, it only takes longer to say so.
PROOF_HUD_READ_TIMEOUT = 30.0
#: How many times ONE instant route is read before "no answer" is the answer.
#: MEASURED 2026-11-28, on TWO CONSECUTIVE DEPLOYS: the bounded proof reported
#: `live_hud` failed with `/api/presets -> no answer` (deploy d 19:50 PT, main
#: 527f7147; deploy e 21:14 PT, main 84b3aedb7), and the SAME probe re-run by
#: hand immediately after answered 3 of 3 (version/status/presets all 200). The
#: machine had lane worktrees running both times, so `/api/presets` exceeded the
#: 10 s read. A read that did not finish is not a route failure: it is retried
#: once. An HTTP status that is not 200 is a real answer and is NEVER retried
#: into a different one - this can only turn a timeout into a pass when the
#: route really answers.
PROOF_HUD_READ_ATTEMPTS = 2
#: The pause before that one retry.
PROOF_HUD_RETRY_SECONDS = 0.5
#: How many failed module/route names a line shows before it summarises.
PROOF_SHOW_LIMIT = 8

#: The import check's child program. It imports EVERY module this repository
#: ships whole from the live folder in one fresh process, prints every failure
#: by name, and exits non-zero when any of them failed. Passed to
#: `python -B -c` as one argument, so it is an auditable command and no new
#: tracked file is invented for it.
PROOF_IMPORT_SOURCE = """\
import importlib, json, sys
live, names = sys.argv[1], json.loads(sys.argv[2])
sys.path.insert(0, live)
failed = []
for name in names:
    try:
        importlib.import_module(name)
    except BaseException as exc:
        failed.append(f"{name}: {type(exc).__name__}: {exc}")
for line in failed:
    print("FAIL import " + line)
print(f"imported {len(names) - len(failed)} of {len(names)} shipped modules from {live}")
sys.exit(1 if failed else 0)
"""


def shipped_module_names(repo) -> list:
    """Every MODULE name this repository ships whole, from `_where.py`'s SHIPPED.

    `shipped_leaves` already reads the authoritative tuple the patcher copies;
    this keeps only the `.py` entries (the beside-files such as the HUD's HTML
    are not modules) and de-duplicates, so the import check names exactly what
    this repository says it ships. Never guessed from a folder listing."""
    names = []
    for leaf in shipped_leaves(repo):
        if not leaf.endswith(".py"):
            continue
        name = leaf[:-3]
        if name and name not in names:
            names.append(name)
    return names


def choose_checks(repo, changed=None, unknown: str = "") -> dict:
    """`update_checks.plan` for this PC: what cannot run here is never chosen.

    With no `changed` list at all the answer is the wider set: not knowing is
    never a reason to check less.
    """
    if changed is None and not unknown:
        unknown = "no list of changed files was given"
    never = set()
    try:
        source = (Path(repo) / "backend" / "run_suites.py").read_text(
            encoding="utf-8", errors="replace")
    except OSError:
        source = ""
    for name in ("VISIBLE_BROWSER_SUITES", "NEEDS_OWNER"):
        block = re.search(r"^" + name + r"[^\n=]*=[^\n]*[({\[](.*?)^[)}\]]", source,
                          re.MULTILINE | re.DOTALL)
        if block:
            never.update(re.findall(r"[\"'](test_\w+\.py)[\"']\s*[:,]", block.group(1)))
    return checks_lib.plan(repo, list(changed or []), unknown=unknown, never=never)


def bounded_proof_plan(repo, backend, chosen=None) -> list:
    """The bounded proof's checks, in order, with the phase each belongs to.

    Pure: building the plan starts nothing and touches no file. Each check is a
    dict with `id` (stable, for the report and the tests), `phase` (index into
    `BOUNDED_PROOF_PHASES`), `what` (the owner words), and either `command` (the
    EXACT argv a child process is started with) or `inprocess` (the name of the
    in-process check, which never starts a program). Every program named here
    already exists in this repository or is the running Python's standard
    library - the plan invents no checker.
    """
    repo, backend = Path(repo), Path(backend)
    modules = shipped_module_names(repo)
    chosen = chosen or choose_checks(repo)
    # THE INVARIANT SUITES RUN STAGED, FROM THE UPDATE'S OWN COPY - MEASURED
    # 2026-11-21 on the owner's PC. The live folder is a PATCHED DEPLOYMENT, not
    # the repository's own tree: two of these three suites compare the code they
    # run against the words the repository's copy should carry, and in live mode
    # they fail on a healthy install (`test_gate_egress` "the row stores what is
    # being asked about" and two `test_projects` taint checks), which made a
    # bounded proof report 7/9 on an update that was genuinely installed. So the
    # suites are the CI-shaped, staged run of THIS COMMIT's code; the LIVE
    # folder is proven by the deploy route's own byte-and-marker check plus the
    # checks that read it directly (py_compile, imports, the live HUD's three
    # GETs, the look spec and the live config).
    suites = suites_command(repo, 1)
    checks = [
        {"id": "py_compile", "phase": 0, "inprocess": "compile",
         "what": "py_compile every module this repository ships whole, from "
                 "the live folder"},
        {"id": "imports", "phase": 0,
         "what": f"import every one of the {len(modules)} shipped modules from "
                 "the live folder",
         "command": [sys.executable, "-B", "-c", PROOF_IMPORT_SOURCE,
                     str(backend), json.dumps(modules)]},
        {"id": "live_hud", "phase": 1, "inprocess": "live_hud",
         "what": "the live HUD on a spare loopback port answers "
                 "/api/version, /api/status and /api/presets"},
        {"id": "egress", "phase": 2,
         "what": "the egress gate census (every outbound host names the gate)",
         "command": [sys.executable, "-B",
                     str(repo / EGRESS_CHECKER_REL)]},
    ]
    picked = ([(suite, "undo", "safety floor") for suite in chosen["floor"]]
              + [(suite, "report", "always run") for suite in chosen["standing"]]
              + [(suite, "keep", why) for suite, why in chosen["extra"].items()])
    for suite, on_fail, why in picked:
        checks.append(
            {"id": suite[len("test_"):-len(".py")], "phase": 2, "on_fail": on_fail,
             "suite": True,      # a process of its own: may run beside others
             "what": f"the {suite} checks ({why}), staged from this update's own copy",
             "command": suites + [suite]})
    checks.extend([
        {"id": "look_spec", "phase": 3, "inprocess": "look_spec",
         "what": "the live look spec is the release's copy (structural compare)"},
        {"id": "config", "phase": 3, "inprocess": "config",
         "what": "the live jarvis-framework.toml parses and its [tools].enabled "
                 "list reads"},
    ])
    # WHAT A FAILURE DOES. "undo": the update is put back. "report": it is not
    # claimed as updated. "keep": an extra, change-picked suite - said, not undone.
    for row in checks:
        row.setdefault("on_fail", "undo" if row["id"] in
                       ("py_compile", "imports", "live_hud", "egress") else "report")
    return checks


def compile_shipped_modules(repo, backend) -> dict:
    """`py_compile` every module this repository ships whole, FROM THE LIVE FOLDER.

    Compiled to a throwaway folder (`cfile=`), so the live folder gains no
    `__pycache__` from this check; the bytes compiled are the live folder's, so
    a file that arrived broken is caught here. Returns `{"ok", "checked",
    "failed"}`; a module missing from the live folder is a failure too - the
    file half should have proved it present, and this is the second witness.
    """
    leaves = [leaf for leaf in shipped_leaves(repo) if leaf.endswith(".py")]
    work = Path(tempfile.mkdtemp(prefix="jarvis-proof-compile-"))
    failed = []
    try:
        for index, leaf in enumerate(leaves):
            path = Path(backend) / leaf
            if not path.is_file():
                failed.append(f"{leaf}: missing from {Path(backend)}")
                continue
            target = work / f"{index:04d}-{leaf}"
            try:
                py_compile.compile(str(path), cfile=str(target), doraise=True)
            except py_compile.PyCompileError as exc:
                failed.append(f"{leaf}: {getattr(exc, 'msg', '') or exc}")
            except OSError as exc:
                failed.append(f"{leaf}: {type(exc).__name__}: {exc}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {"ok": not failed, "checked": len(leaves), "failed": failed}


def import_shipped_modules(repo, backend, *, run=None) -> dict:
    """Import every shipped module from the live folder, in ONE fresh process.

    The child is the exact command the plan names (`python -B -c
    <PROOF_IMPORT_SOURCE> <live> <names>`); it prints each module that failed
    and exits non-zero if any did. Kept in a child on purpose: importing 340+
    modules into this tool's own process would leak their state into an update.
    """
    run = run or _run
    names = shipped_module_names(repo)
    command = [sys.executable, "-B", "-c", PROOF_IMPORT_SOURCE,
               str(Path(backend)), json.dumps(names)]
    lines = []
    code = _call(run, command, Path(repo), lines.append)
    return {"ok": code == 0, "checked": len(names), "code": code,
            "lines": lines}


def _free_loopback_port() -> int:
    """A port free on this PC right now, for the proof's own short-lived HUD."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _proof_hud_get(base: str, path: str, token: str):
    """One token-carrying GET to the proof HUD, with NO proxy (loopback only)."""
    request = urllib.request.Request(
        base + path,
        headers={"X-Jarvis-Token": token, "X-Jarvis-Client": "hud",
                 "Origin": base})
    with _lane_opener().open(request, timeout=PROOF_HUD_READ_TIMEOUT) as reply:
        return reply.status, reply.read()


def _read_hud_route(base: str, path: str, token: str, *, get=None,
                    sleep=time.sleep,
                    attempts: int = PROOF_HUD_READ_ATTEMPTS) -> "int | None":
    """One instant route's status, retried ONCE when the READ did not finish.

    A read that timed out (or the connection dropped) says nothing about the
    route: it says this read did not finish, and the measured cause on this PC
    was other work on the machine (two deploys in a row reported
    `/api/presets -> no answer` while a hand re-run answered 200). So an
    exception is retried once. An HTTP status - 200 or anything else - is the
    route's real answer and is returned at once, never retried into another.

    `None` therefore means "no attempt got an answer", which the caller reports
    as `no answer` and counts as a failure, exactly as before.
    """
    get = get or _proof_hud_get
    tries = max(1, int(attempts))
    for attempt in range(tries):
        try:
            code, _body = get(base, path, token)
            return int(code)
        except urllib.error.HTTPError as exc:
            return int(exc.code)          # the route answered; that IS the answer
        except Exception:                 # noqa: BLE001 - a timeout is not a status
            if attempt + 1 >= tries:
                return None
            sleep(PROOF_HUD_RETRY_SECONDS)
    return None


def probe_live_hud(backend, *, say=print) -> dict:
    """Start the LIVE folder's own HUD on a spare loopback port; read three routes.

    WHY IT IS BUILT HERE. There is no existing command that starts the live
    HUD and reads exactly `/api/version`, `/api/status` and `/api/presets`;
    `backend/selftest.py` starts one but reads a different route list, so it
    cannot answer this ruling's question. This is the smallest real command that
    does: the HUD file is the LIVE folder's own (`<backend>/jarvis_hud.py`, the
    bytes the file half just proved), the port is spare so an Atlas already
    running is not disturbed, and the token is one-shot and never printed.

    READ-ONLY ROUTES ONLY. Three GETs, all to this PC's own loopback port. The
    HUD is stopped in a `finally`, including on failure. A route that does not
    answer 200 is a failure for that route, never a pass: the count is what the
    phase reports, so the card sees "2 of 3" rather than a claim.
    """
    backend = Path(backend)
    routes = ("/api/version", "/api/status", "/api/presets")
    hud = backend / "jarvis_hud.py"
    if not hud.is_file():
        return {"ok": False, "answered": 0, "total": len(routes),
                "routes": {}, "why": f"there is no jarvis_hud.py in {backend}"}
    port = _free_loopback_port()
    token = "update-proof-" + os.urandom(8).hex()
    env = dict(os.environ)
    env.update({"JARVIS_HUD_PORT": str(port), "HUD_TOKEN": token,
                "JARVIS_HUD_BIND": "127.0.0.1"})
    base = f"http://127.0.0.1:{port}"
    try:
        child = subprocess.Popen(
            [sys.executable, "-B", str(hud)], cwd=str(backend), env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as exc:
        return {"ok": False, "answered": 0, "total": len(routes), "routes": {},
                "why": f"the live HUD could not be started ({type(exc).__name__}: {exc})"}
    try:
        up = False
        deadline = time.monotonic() + PROOF_HUD_START_SECONDS
        while time.monotonic() < deadline:
            if child.poll() is not None:
                break
            try:
                _proof_hud_get(base, "/api/version", token)
                up = True
                break
            except Exception:                 # noqa: BLE001 - still starting
                time.sleep(0.5)
        if not up:
            return {"ok": False, "answered": 0, "total": len(routes),
                    "routes": {},
                    "why": f"the live HUD on {base} did not answer /api/version "
                           f"within {int(PROOF_HUD_START_SECONDS)}s"}
        answers = {}
        for path in routes:
            answers[path] = _read_hud_route(base, path, token)
        answered = sum(1 for code in answers.values() if code == 200)
        for path in routes:
            shown = "no answer" if answers[path] is None else answers[path]
            say(f"  {path} -> {shown}")
        # NAMED, because the "Atlas update problem" report keeps only `why`:
        # without this a failed update cannot say which question failed.
        missed = ", ".join(
            f"{path} -> {'no answer' if code is None else code}"
            for path, code in answers.items() if code != 200)
        return {"ok": answered == len(routes), "answered": answered,
                "total": len(routes), "routes": answers,
                "why": "" if answered == len(routes) else
                       f"not every instant route answered 200: {missed}"}
    finally:
        try:
            child.terminate()
            child.wait(timeout=10)
        except Exception:                     # noqa: BLE001 - never a crash
            try:
                child.kill()
            except Exception:                 # noqa: BLE001
                pass


def look_spec_agreement(repo, backend) -> dict:
    """The live look spec IS the release's copy, compared structurally.

    The same comparison `jarvis-desktop/src-tauri/src/spec_drift.rs` makes and
    `deliver_visual_spec` already delivers by: two files that differ only in
    whitespace or key order agree. It is a READ here - delivery belongs to the
    file half (step 2b), never to the proof. A missing or unreadable live copy
    is a failure, never a pass.
    """
    shipped_path = Path(repo) / VISUAL_SPEC_REL
    live_path = Path(backend) / VISUAL_SPEC_NAME
    try:
        shipped = shipped_path.read_bytes()
    except OSError as exc:
        return {"ok": False,
                "why": f"the release's copy could not be read at {shipped_path} "
                       f"({type(exc).__name__})"}
    shipped_doc, why = _json_structure(shipped)
    if shipped_doc is None:
        return {"ok": False, "why": f"the release's copy is {why}"}
    try:
        live = live_path.read_bytes()
    except FileNotFoundError:
        return {"ok": False,
                "why": f"the live copy is absent at {live_path}"}
    except OSError as exc:
        return {"ok": False,
                "why": f"the live copy could not be read ({type(exc).__name__})"}
    if live == shipped:
        return {"ok": True, "why": "", "same": "bytes"}
    live_doc, why = _json_structure(live)
    if live_doc is None:
        return {"ok": False, "why": f"the live copy is {why}"}
    if live_doc == shipped_doc:
        return {"ok": True, "why": "", "same": "structure"}
    return {"ok": False,
            "why": f"the live copy at {live_path} is not this release's look spec"}


def live_config_reads(backend) -> dict:
    """The live `jarvis-framework.toml` parses and its `[tools].enabled` reads.

    The owner's own config is never written by this tool (`enable_new_tools.py`
    owns that, after the proof). The bounded proof only proves the release's
    config is readable at all, through the SAME reader the tool-defaults step
    uses, so the two can never disagree about what the file says.
    """
    names, why = framework_tool_defaults_in(Path(backend) / FRAMEWORK_NAME)
    if names is None:
        return {"ok": False, "why": why}
    return {"ok": True, "why": "", "tools": len(names)}


#: The most suite checks run beside each other. Each stages its own copy of the
#: backend, so more would fight over the disk for little gain.
PROOF_PARALLEL_SUITES = 4


def _checks_as_they_finish(checks, repo, backend, *, run, say, workers, quiet):
    """(check, ok, detail) for every check, yielded as each one finishes.

    Suite checks are separate processes with their own temporary folders, so up
    to `PROOF_PARALLEL_SUITES` of them run at once (measured 2026-12-25: 23 run
    one after another took over ten minutes). One worker - the safe second
    pass - runs everything one at a time, in order. A check that only failed
    because it ran beside others is what that pass is for.
    """
    together = max(1, min(int(workers or 1), PROOF_PARALLEL_SUITES))
    alone = [c for c in checks if together == 1 or not c.get("suite")]
    for check in alone:
        ok, detail = _bounded_check_output(check, repo, backend, run=run, say=say)
        yield check, ok, detail
    rest = [c for c in checks if c not in alone]
    if not rest:
        return
    lock = threading.Lock()

    def say_one(line):
        with lock:
            say(line)

    with concurrent.futures.ThreadPoolExecutor(max_workers=together) as pool:
        pending = {pool.submit(_bounded_check_output, c, repo, backend,
                               run=run, say=say_one): c for c in rest}
        while pending:
            finished, _ = concurrent.futures.wait(
                pending, timeout=30,
                return_when=concurrent.futures.FIRST_COMPLETED)
            if not finished:
                with lock:
                    quiet()
                continue
            for future in finished:
                check = pending.pop(future)
                ok, detail = future.result()
                yield check, ok, detail


def _merge_proof(first: dict, again: dict) -> dict:
    """The first pass's result with the re-run checks' answers put in their place."""
    newer = {row["id"]: row for row in again["checks"]}
    rows = [newer.get(row["id"], row) for row in first["checks"]]
    failed = [row["id"] for row in rows if not row["ok"]]
    skipped = sum(row.get("skipped") or 0 for row in rows)
    return dict(first, checks=rows, ok=not failed, failed=failed,
                passed=len(rows) - len(failed), total=len(rows),
                skipped=skipped, unproven=bool(skipped))


def _bounded_check_output(check, repo, backend, *, run, say):
    """Run ONE check (a child command or one in-process check); (ok, detail)."""
    ident = check.get("id") or ""
    if check.get("command") is not None:
        lines = []

        def on_line(line: str) -> None:
            lines.append(line)
            say(line)

        code = _call(run, check["command"], Path(repo), on_line)
        if code == 0:
            # A suite that prints "N passed, M skipped" and exits 0 HAS skipped
            # checks. "9 of 9" is a claim about the subset, so a skip is never
            # silently folded into it: the count travels with the check and the
            # ending says it (consistency with `suite_result`, which marks a
            # skipped suite unproven rather than proven).
            skipped = 0
            for line in lines:
                match = re.search(r"(\d+) passed, (\d+) skipped", line)
                if match:
                    skipped = int(match.group(2))
            return True, (f"skipped {skipped}" if skipped else "")
        failed = [line for line in lines
                  if line.startswith("FAIL") or line.startswith("REFUSED")
                  or "not a suite name" in line]
        return False, (failed[0] if failed else f"exit {code!r}")
    # The in-process checks. Their default functions are looked up at CALL time
    # (not captured at import), so a test can put a fake on this module exactly
    # the way it fakes the lane probes - the heavy checks are never run for real
    # in the suite.
    if ident == "py_compile":
        result = (bounded_proof._checks.get("compile")
                  or compile_shipped_modules)(repo, backend)
        if result["failed"]:
            for line in result["failed"][:PROOF_SHOW_LIMIT]:
                say("  FAIL py_compile " + line)
            return False, result["failed"][0]
        say(f"  py_compile: {result['checked']} module(s) this repository ships "
            "whole compiled from the live folder")
        return True, ""
    if ident == "live_hud":
        result = (bounded_proof._checks.get("live_hud")
                  or probe_live_hud)(backend, say=say)
        if result["ok"]:
            say(f"  the live HUD answered {result['answered']} of "
                f"{result['total']} instant routes")
            return True, ""
        return False, result.get("why") or "the live HUD did not answer"
    if ident == "look_spec":
        result = (bounded_proof._checks.get("look_spec")
                  or look_spec_agreement)(repo, backend)
        if result["ok"]:
            same = result.get("same") or "bytes"
            say(f"  look spec: the live copy is the release's copy (same {same})")
            return True, ""
        return False, result.get("why") or "the look spec disagrees"
    if ident == "config":
        result = (bounded_proof._checks.get("config")
                  or live_config_reads)(backend)
        if result["ok"]:
            say(f"  config: the live {FRAMEWORK_NAME} reads "
                f"({result['tools']} tool(s) enabled)")
            return True, ""
        return False, result.get("why") or "the live config could not be read"
    return False, f"no check is registered under {ident!r}"


def bounded_proof(repo, backend, *, say=print, run=None, clock=None,
                  on_progress=None, probe=None, compile_check=None,
                  spec_check=None, config_check=None, plan=None,
                  workers=1) -> dict:
    """Run the bounded post-update proof; the app path's proof stage.

    Prints the `PROOF: Step N/4 - <phase> - x of y` lines (ruling 5.2) and the
    heartbeat from #1442, which is created here so a quiet stretch inside a
    phase is still covered. Returns `{"ok", "passed", "total", "checks",
    "phases"}`; `checks` carries each check's id, phase, words and result, so
    the caller can report exactly which subset passed instead of claiming a
    full check.

    The heavy/in-process checks are injectable (`probe`, `compile_check`,
    `spec_check`, `config_check`, and `run` for child commands), which is how
    the suite drives every branch without starting a real backend or running a
    343-module import.
    """
    run = run or _run
    clock = clock or time.monotonic
    plan = plan or bounded_proof_plan(repo, backend)
    phases = len(BOUNDED_PROOF_PHASES)
    bounded_proof._checks = {
        "compile": compile_check,
        "live_hud": probe,
        "look_spec": spec_check,
        "config": config_check,
    }
    total = len(plan)
    started = float(clock())
    heartbeat = _ProofHeartbeat(say, started)
    say(f"Bounded proof: {total} check(s) in {phases} phases - a subset of the "
        "full suite, a few minutes, not the 48-65 minute sweep.")
    say(f"  the checks are: {', '.join(check['what'] for check in plan)}")
    results = []
    done_overall = 0
    try:
        for phase_index, phase in enumerate(BOUNDED_PROOF_PHASES):
            checks = [check for check in plan if check["phase"] == phase_index]
            say(PROOF_STEP_SHAPE.format(
                step=phase_index + 1, steps=phases, phase=phase["name"],
                done=0, total=len(checks)))
            heartbeat.saw_output(clock())
            phase_start = len(results)
            done_in_phase = 0
            for check, ok, detail in _checks_as_they_finish(
                    checks, repo, backend, run=run, say=say, workers=workers,
                    quiet=lambda: heartbeat.beat(clock())):
                done_in_phase += 1
                skipped_here = 0
                if isinstance(detail, str) and detail.startswith("skipped "):
                    try:
                        skipped_here = int(detail.split(" ", 1)[1])
                    except (IndexError, ValueError):
                        skipped_here = 0
                results.append({"id": check["id"], "phase": phase["name"],
                                "what": check["what"], "ok": bool(ok),
                                "detail": detail, "skipped": skipped_here,
                                "on_fail": check.get("on_fail") or "report"})
                done_overall += 1
                if on_progress is not None:
                    on_progress(done_overall, total, results)
                # A check that ran long and printed nothing is exactly what the
                # heartbeat is for: beat BEFORE the next PROOF line, so a quiet
                # stretch is covered even when the next thing said is progress.
                heartbeat.beat(clock())
                say(PROOF_STEP_SHAPE.format(
                    step=phase_index + 1, steps=phases, phase=phase["name"],
                    done=done_in_phase, total=len(checks)))
                # The PROOF line itself is output: it restarts the heartbeat's
                # quiet clock, exactly as a real child line does.
                heartbeat.saw_output(clock())
            # The report keeps the plan's order, whichever finished first.
            order = [check["id"] for check in checks]
            results[phase_start:] = sorted(results[phase_start:],
                                           key=lambda row: order.index(row["id"]))
    finally:
        bounded_proof._checks = {}
    passed = sum(1 for row in results if row["ok"])
    skipped_inside = sum(row.get("skipped") or 0 for row in results)
    failed = [row for row in results if not row["ok"]]
    if failed:
        say(f"BOUNDED PROOF: {passed} of {total} check(s) passed; "
            f"{len(failed)} failed: " + ", ".join(row["id"] for row in failed))
    else:
        say(f"BOUNDED PROOF: all {total} check(s) passed - this is the bounded "
            "subset, not the full suite.")
    return {"ok": not failed, "passed": passed, "total": total,
            "checks": results, "phases": phases,
            "skipped": skipped_inside, "unproven": bool(skipped_inside),
            "failed": [row["id"] for row in failed]}


#: Set by `bounded_proof` while it runs; the in-process check names point at the
#: caller's injected fakes (empty between runs, so nothing leaks from one update
#: to the next). A dict, not module globals, so a failed run cannot leave a
#: fake wired in.
bounded_proof._checks = {}


# ---------------------------------------------------------------------------
#   Which code this run deploys: a pinned commit, never this folder's HEAD
# ---------------------------------------------------------------------------
#
# WHY THIS EXISTS (the owner's ruling Q5, 2026-11-27; measured the night before
# as DEF-099). The app's automatic finish for desktop 0.2.519 ran THIS tool on
# this PC from the program folder, and the tool deployed that folder's own HEAD
# - the stale local checkout `cac8a8824` - while the desktop half was the
# published release `e719ccbf4`. The program folder is a checkout a person
# updates by hand; it is not evidence about which release is being installed,
# and it must never be read as if it were.
#
# SO THE COMMIT IS RESOLVED IN THIS ORDER, AND THEN CHECKED OUT CLEANLY:
#
#   1. THE PUBLISHED DESKTOP RELEASE'S OWN COMMIT. `latest.json` - the file the
#      app's own updater downloads - carries `"commit"`, the commit the desktop
#      installer was built from (`jarvis-desktop/scripts/updater-manifest.mjs`
#      writes it, and the release workflow always passes the commit it built).
#      Deploying that commit puts both halves on ONE release, which is the whole
#      point. The field is OPTIONAL by its writer's own rule - "a run without
#      --commit writes a manifest with no commit key at all, so a reader can
#      tell 'not recorded'" - so a manifest without one is NOT RECORDED and
#      falls through to 2 on a PATCH-ONLY install; a DEPLOY-MANAGED install
#      refuses (below). This tool never invents a commit.
#      A RECORDED COMMIT IS USED ONLY WHEN `source_signature` PROVES IT. CI
#      signs `atlas-source-v1\nversion=<version>\ncommit=<full commit>\n` with
#      the updater key and writes the minisign signature into the manifest as
#      `source_signature` (security audit H-1, 2026-12-30). The check here is
#      the same one the desktop app (`release_source.rs`) and the phone route
#      (`backend/jarvis_update.py`) already do: the pinned `RELEASE_PUBKEY`
#      below - a copy of `plugins.updater.pubkey`, never a key read from the
#      manifest or from the environment - verifies BOTH the signature over the
#      signed text and the trusted-comment signature. A tampered commit with an
#      old signature, a missing/junk/wrong-key signature, and a changed version
#      are all REFUSED (`refuse` in the reader's answer): no checkout, patcher
#      or suite runs, and neither the manifest's commit nor `origin/main` is
#      quietly used instead. A signature with no commit is refused too.
#   2. `origin/main`, AFTER A READ-ONLY `git fetch origin`, FOR A PATCH-ONLY
#      INSTALL ONLY. Read-only is the whole of it: a fetch writes no
#      working-tree file, creates no branch and moves no checkout, so the
#      owner's folder is exactly as they left it. This is also what keeps an
#      offline patch-only PC updatable: a release commit this checkout does not
#      have yet, and a fetch that failed, both leave the last known
#      `origin/main` usable - and the run says which of those it did.
#      A DEPLOY-MANAGED install NEVER takes this fallback: if the manifest
#      records no commit, the feed cannot be read, or its verified commit cannot
#      be resolved, it refuses instead (security audit H-1).
#   3. NEITHER -> NOTHING IS DEPLOYED. A plain sentence says what could not be
#      read. THE LOCAL WORKING TREE IS NEVER THE FALLBACK: that silent fallback
#      is DEF-099, and it is the one mistake this section exists to prevent.
#
# THE BYTES COME FROM A CLEAN DETACHED WORKTREE at that commit, never from the
# working tree, which may hold uncommitted edits and is not a release. It shares
# this repository's object store, so it costs one checkout and no clone, and
# `--detach` means no branch is created and none is checked out twice. It is
# removed on every exit path - a leftover worktree in the owner's repository
# would be a new bug of its own - and THE WHOLE RUN READS IT: the patcher, the
# deploy, the live-file check, the proof, the look spec and the tool defaults,
# so no two steps of one update can read two different trees.
#
# ONE NETWORK READ, AND IT IS THE APP'S OWN. The manifest is one HTTPS GET of
# the release feed `jarvis-desktop/src-tauri/tauri.conf.json` already names
# (`plugins.updater.endpoints`): that URL is READ OUT OF THAT FILE and never
# typed again here, so this tool cannot ask a second host and cannot drift from
# what the app's updater reads. The GET carries no token and no identifier, is
# bounded, and a read that fails is not an error: a patch-only install falls
# through to `origin/main` and says so; a deploy-managed install refuses.
#
# `--ref HEAD` / `--ref <branch>` IS THE DEVELOPER'S OWN OVERRIDE AND NOTHING
# ELSE. The app never passes it - the desktop's command line is `tool_args` in
# `backend_update.rs`, which has no `--ref` and no field that could add one - so
# an app-triggered run always gets 1 or 2 above. A run given `--ref` deploys the
# commit that name resolves to, from the same kind of clean copy, and says so.
# `scripts/update-jarvis.ps1` never passes it either: the documented manual
# command relies on this tool's own verification before any checkout or run. A
# developer typing `--ref` is the one documented escape from the release pin.
#
# THE PARENT'S PIN CANNOT SKIP THE CHECK. `JARVIS_UPDATE_RELEASE_COMMIT` /
# `JARVIS_UPDATE_RELEASE_VERSION` are how the desktop app and the phone updater
# name the release they already chose. When the parent also passes the signed
# record (`JARVIS_UPDATE_RELEASE_SOURCE_SIGNATURE`), it is verified here with
# the same key and text; a present-but-invalid record is a refusal. Without it
# the pin is only a HINT: it must name the exact version and commit a manifest
# THIS tool verifies itself (the commit may be the installed app's real
# 12-character prefix of the manifest's full 40-character commit). An
# inherited, stale or forged environment value therefore cannot choose
# unreviewed code, and it cannot turn a refused manifest into a deployment. The
# only way to name another commit is `--ref`.

#: The app's own updater config, relative to the program folder. The manifest
#: URL is READ from it, never typed a second time here, so this tool can only
#: ever ask the one host the app's own updater already asks.
UPDATER_CONFIG_REL = Path("jarvis-desktop") / "src-tauri" / "tauri.conf.json"
#: `plugins.updater.pubkey` from the desktop's `tauri.conf.json`: the minisign
#: key the release's source record is signed with. A COPY, so nothing in the
#: manifest, the checkout or the environment decides which key is trusted.
#: `backend/test_update_backend.py` keeps it equal to the app's key and to
#: `backend/jarvis_update.py`'s `RELEASE_PUBKEY` (the phone route's copy).
RELEASE_PUBKEY = ("dW50cnVzdGVkIGNvbW1lbnQ6IG1pbmlzaWduIHB1YmxpYyBrZXk6IDMwRTM3MDZERTdGQUI0Q0UKUldU"
                  "T3RQcm5iWERqTUsxQmVreWlJWDRiYWlBR3ZXRXB3ZndRMXljR001ZUw5VDRUM0FCS2thZ2QK")
#: The signed record a parent that already verified the release hands down. It
#: is checked here AGAIN; it is not an assertion this tool takes on trust.
RELEASE_SIGNATURE_ENV = "JARVIS_UPDATE_RELEASE_SOURCE_SIGNATURE"
#: The commit and version a parent chose. Without the signature above they are
#: not trusted on their own (see `resolve_deploy_commit`).
RELEASE_COMMIT_ENV = "JARVIS_UPDATE_RELEASE_COMMIT"
RELEASE_VERSION_ENV = "JARVIS_UPDATE_RELEASE_VERSION"
#: How long one manifest read may take. Short on purpose: this runs before an
#: update, and a release page that is slow is not worth hanging for when a
#: patch-only fallback (`origin/main`) is a usable answer.
PUBLISHED_TIMEOUT_SECONDS = 6.0
#: git's own bounds. A fetch of this repository is a few seconds on the owner's
#: PC; a dead network must not hang an update, and `git` is what would hang.
FETCH_TIMEOUT_SECONDS = 180
GIT_TIMEOUT_SECONDS = 60
#: A clean checkout of the whole repository takes longer than a rev-parse.
WORKTREE_TIMEOUT_SECONDS = 300
#: The fallback: this repository's upstream branch, and the remote it is on.
PIN_BRANCH = "origin/main"
PIN_REMOTE = "origin"
#: What a pin's `from` says when the release's commit was used as it stands.
PIN_PUBLISHED_WORDS = "the published desktop release's own commit"


def _git(repo, *args, timeout: float = GIT_TIMEOUT_SECONDS):
    """(exit code, stdout, stderr) from one git command in `repo`. Never raises.

    git writes its reasons on stderr, and an update must REPORT them rather than
    crash on them, so the three things come back and nothing else. A machine
    with no git at all is (127, "", "...")-shaped and the caller says so in
    words, and a git that hangs is (124, ...) rather than a stuck update.
    """
    try:
        proc = subprocess.run(["git", "-C", str(repo)] + [str(part) for part in args],
                              capture_output=True, timeout=timeout)
    except FileNotFoundError:
        return 127, "", "git is not installed on this PC"
    except subprocess.TimeoutExpired:
        return 124, "", (f"git {args[0] if args else ''} did not finish within "
                         f"{int(timeout)} seconds")
    except Exception as exc:                            # noqa: BLE001 - never a crash
        return 1, "", f"git could not be run ({type(exc).__name__}: {exc})"
    out = (proc.stdout or b"").decode("utf-8", "replace").strip()
    err = (proc.stderr or b"").decode("utf-8", "replace").strip()
    return proc.returncode, out, err


def git_checkout_root(repo) -> str:
    """The root of the git checkout `repo` IS, or "" when it is not one.

    `--show-toplevel` and not `--git-dir`: a plain folder that happens to sit
    inside somebody else's repository is NOT a checkout of this program, and
    pinning from its parent would deploy a tree this folder never was. The
    comparison is resolved on both sides because git prints forward slashes on
    Windows, and it is case-insensitive there because Path is.
    """
    code, out, _err = _git(repo, "rev-parse", "--show-toplevel")
    if code != 0 or not out:
        return ""
    try:
        if Path(repo).resolve() != Path(out).resolve():
            return ""
    except OSError:
        return ""
    return out


def _resolve_commit(repo, want: str) -> str:
    """The full commit sha `want` names in this checkout, or "" when it names none."""
    if not want:
        return ""
    code, out, _err = _git(repo, "rev-parse", "--verify", "--quiet",
                           f"{want}^{{commit}}")
    if code != 0 or not out:
        return ""
    return out.splitlines()[-1].strip()


def _is_ancestor(repo, older: str, newer: str) -> bool:
    """Is `older` an ancestor of (or equal to) `newer`? False when unknown.

    `git merge-base --is-ancestor` exits 0 for yes, 1 for no, and anything else
    when it cannot answer - and "cannot answer" must never be read as "yes",
    because the caller uses this to decide which of two commits is NEWER.
    """
    if not older or not newer:
        return False
    code, _out, _err = _git(repo, "merge-base", "--is-ancestor", older, newer)
    return code == 0


def updater_endpoint(repo) -> str:
    """The desktop release feed's URL, read from the app's own updater config.

    Read, never typed again: the app's updater reads `plugins.updater.endpoints`
    in `tauri.conf.json`, and a second copy of that URL in Python is how the two
    drift apart. "" when this checkout has no readable config - the caller then
    falls back to `origin/main` and says why.
    """
    try:
        doc = json.loads((Path(repo) / UPDATER_CONFIG_REL).read_text(encoding="utf-8"))
        urls = doc["plugins"]["updater"]["endpoints"]
    except Exception:                                   # noqa: BLE001 - never a crash
        return ""
    if isinstance(urls, str):
        urls = [urls]
    if not isinstance(urls, list):
        return ""
    for url in urls:
        if isinstance(url, str) and url.strip().lower().startswith("https://"):
            return url.strip()
    return ""


def _open_json(url: str):
    """One small JSON document from `url`: no token, no identifier, bounded.

    The only request this tool makes that leaves this PC, and it goes to the
    release feed the app's own updater already reads (see `updater_endpoint`).
    """
    request = urllib.request.Request(
        url, headers={"User-Agent": "Atlas-backend-update/1",
                      "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=PUBLISHED_TIMEOUT_SECONDS) as answer:
        raw = answer.read(256 * 1024)
    return json.loads(raw.decode("utf-8", "replace"))


def _signed_source_text(version: str, commit: str) -> bytes:
    """What CI signs (`updater-manifest.mjs` `signedSourceText`).

    The SAME bytes as `backend/jarvis_update.py`'s `_signed_source_text` and
    `jarvis-desktop/src-tauri/src/release_source.rs`'s `signed_text`.
    """
    return f"atlas-source-v1\nversion={version}\ncommit={commit}\n".encode()


def _verify_source_record(manifest, *, pubkey=None) -> tuple:
    """(commit, why) - the full commit the signed source record proves, or "".

    Fails closed. `source_signature` is the base64 of a four-line minisign
    signature over `_signed_source_text(version, full commit)`; this is the
    same check as `backend/jarvis_update.py`'s `verified_commit` and the
    desktop's `release_source.rs`. The key is the pinned `RELEASE_PUBKEY` (tests
    may pass a throwaway one); never a key named by the manifest or environment.
    Both the signature over the signed text and the signature over the trusted
    comment must verify, and the signature's key id must match the key's.
    """
    key_b64 = RELEASE_PUBKEY if pubkey is None else pubkey
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except Exception:                                   # noqa: BLE001 - fail closed
        return "", ("the release's signed record of its code could not be checked "
                    "because Python's `cryptography` package is not installed on "
                    "this PC")
    # The same strict fields the phone's `verified_commit` and the app's
    # `release_source.rs` require: a lowercase 40-character commit, the version
    # as recorded, and the signature as recorded. Nothing is normalised here,
    # because the signature is over those exact strings.
    commit = str(manifest.get("commit") or "")
    if len(commit) != 40 or set(commit) - set("0123456789abcdef"):
        return "", "the release does not name a full 40-character commit sha"
    version = str(manifest.get("version") or "")
    signature = str(manifest.get("source_signature") or "")
    if not signature:
        return "", "the release has no signed record of its code"
    try:
        key = base64.b64decode(base64.b64decode(key_b64).decode().splitlines()[1])
        lines = base64.b64decode(signature, validate=True).decode().splitlines()
        signed = base64.b64decode(lines[1])
        trusted = lines[2].split("trusted comment: ", 1)[1]
        kind, key_id, sig = signed[:2], signed[2:10], signed[10:]
        if key[:2] != b"Ed" or key_id != key[2:10] or kind not in (b"Ed", b"ED"):
            return "", "the release's signed record of its code does not check out"
        message = _signed_source_text(version, commit)
        if kind == b"ED":
            message = hashlib.blake2b(message).digest()
        public = Ed25519PublicKey.from_public_bytes(key[10:])
        public.verify(sig, message)
        public.verify(base64.b64decode(lines[3]), sig + trusted.encode())
    except Exception:                                   # noqa: BLE001 - fail closed
        return "", "the release's signed record of its code does not check out"
    return commit, ""


def verified_source_commit(manifest, *, pubkey=None) -> str:
    """The commit the signed record proves for this version, else ""."""
    return _verify_source_record(manifest, pubkey=pubkey)[0]


def read_published_release(repo, *, opener=None, pubkey=None) -> dict:
    """{"version", "commit", "source_signature", "why", "refuse"} for the feed.

    ONE plain HTTPS GET of the desktop's release feed. `commit` is returned ONLY
    when `source_signature` proves it for this exact version and full commit
    with the pinned key (see `_verify_source_record`). It is "" otherwise, and
    `refuse` says whether that is a refusal or the older writer's harmless
    "not recorded" shape:

      * `refuse` True - the manifest names a commit or a signature that does not
        verify (tampered commit/version, missing/junk/wrong-key signature, a
        malformed commit, or a signature with no commit). Nothing may deploy.
      * `refuse` False with `commit` "" - no commit was recorded, or the feed
        could not be read. A deploy-managed caller refuses (`resolve_deploy_commit`
        turns this into `refuse`); a patch-only one falls through to
        `origin/main` as before.

    `opener` is the test seam: the suite passes a function that answers with a
    fixture document, so no test ever touches the network.
    """
    def answer(version="", commit="", source_signature="", why="", refuse=False):
        return {"version": version, "commit": commit,
                "source_signature": source_signature, "why": why,
                "refuse": bool(refuse)}

    url = updater_endpoint(repo)
    if not url:
        return answer(why=("this program folder has no readable desktop updater "
                           "config, so the published release was not read"))
    try:
        doc = (opener or _open_json)(url)
    except Exception as exc:                            # noqa: BLE001 - never a crash
        return answer(why=(f"the published release could not be read "
                           f"({type(exc).__name__}: {exc})"))
    if not isinstance(doc, dict):
        return answer(why="the published release was not a JSON object")
    version = str(doc.get("version") or "").strip()
    raw = doc.get("commit")
    commit = str(raw or "").strip()
    signature = str(doc.get("source_signature") or "")
    if commit and not re.fullmatch(r"[0-9a-f]{7,40}", commit):
        return answer(version, why=(f"the published release names a commit that is "
                                    f"not a hex sha ({raw!r})"), refuse=True)
    if not commit:
        if signature:
            return answer(version, source_signature=signature,
                          why=("the published release has a source signature but "
                               "names no commit"), refuse=True)
        return answer(version, source_signature=signature,
                      why="the published release records no commit (not recorded)")
    checked, why = _verify_source_record(
        # The signed text uses the version as recorded, not the display copy.
        {"version": str(doc.get("version") or ""), "commit": commit,
         "source_signature": signature}, pubkey=pubkey)
    if not checked:
        return answer(version, source_signature=signature, why=why, refuse=True)
    return answer(version, commit=checked, source_signature=signature)


def release_pinned_by_app(environ=None):
    """The release the desktop app or phone updater already chose, or None.

    The parent names the commit and version it chose (`JARVIS_UPDATE_RELEASE_*`,
    seen 2026-12-27) so both halves come from one release even when a newer one
    is published while this run works. That pin NEVER bypasses the signature
    check: when the parent also passes its signed record
    (`RELEASE_SIGNATURE_ENV`) it is verified here again, and a wrong one is a
    refusal; without one, `resolve_deploy_commit` requires the pin to match a
    manifest this tool verifies itself. A value that is not a hex commit is
    ignored and the feed is read as before.
    """
    env = os.environ if environ is None else environ
    commit = str(env.get(RELEASE_COMMIT_ENV) or "").strip()
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit):
        return None
    version = str(env.get(RELEASE_VERSION_ENV) or "").strip()
    signature = str(env.get(RELEASE_SIGNATURE_ENV) or "").strip()
    if not signature:
        return {"version": version, "commit": commit, "source_signature": "",
                "why": "", "refuse": False}
    checked, why = _verify_source_record(
        {"version": version, "commit": commit, "source_signature": signature})
    if not checked:
        return {"version": version, "commit": "", "source_signature": signature,
                "why": (f"the release the app named could not be checked: {why}. "
                        f"Nothing was deployed in its place"),
                "refuse": True}
    return {"version": version, "commit": checked,
            "source_signature": signature, "why": "", "refuse": False}


def installed_commit(backend) -> str:
    """The commit the live files were last deployed from, "" when no marker says."""
    for name in (DEPLOY_MANIFEST_NAME, SOURCE_COMMIT_NAME):
        try:
            doc = json.loads((Path(backend) / name).read_text(encoding="utf-8"))
            commit = str(doc.get("commit") or "").strip().lower()
        except Exception:                               # noqa: BLE001 - never a crash
            continue
        if re.fullmatch(r"[0-9a-f]{7,40}", commit):
            return commit
    return ""


def resolve_deploy_commit(repo, *, ref=None, installed="", managed=False) -> dict:
    """{"commit", "from", "why", "note", "refuse"} - what this run deploys.

    `ref` is the developer's `--ref ...`, and it is the ONLY way to deploy
    something other than the signature-verified release's commit (deploy-managed
    installs) or `origin/main` (patch-only installs). An empty `commit` means
    "could not be pinned" and `why` is the sentence that says why; `note` is
    something worth saying about a pin that DID happen.

    `refuse` True means a release record named code it could not prove (see
    `read_published_release` / `release_pinned_by_app`). The caller must stop:
    deploying the working tree or `origin/main` in its place would be exactly
    the silent bypass this check exists to prevent.

    `managed` is what `deploy_managed_evidence(backend)` said about the live
    install. A DEPLOY-MANAGED install must deploy the commit the signed release
    record proves: a manifest with no commit, an unreadable feed, or a signed
    commit this checkout cannot resolve is a REFUSAL, never a fall through to
    `origin/main` (security audit H-1, fail-closed). A PATCH-ONLY install keeps
    its old fallback to `origin/main` when the manifest records no commit or the
    feed cannot be read; that is the legacy path, not a release deployment.

    The environment pin a parent passes is verified, or must match a manifest
    this tool verifies itself; it is never accepted on its own. The installed
    app's real build commit is 12 characters (`build.rs` records `--short=12`),
    so an unsigned pin is accepted as a PREFIX of the verified manifest's full
    40-character commit when the version matches exactly. Nothing here touches
    the working tree except `git fetch`, and nothing here decides whether the
    run may continue: the two install shapes treat a plain `why` differently,
    so the caller decides (see `_update_locked`) and this function never quietly
    substitutes the folder it was given.
    """
    if ref:
        # A DEVELOPER'S RUN, and only a developer's run gets here. No fetch: the
        # ref they named is the ref they mean, and the copy is clean.
        sha = _resolve_commit(repo, ref)
        if not sha:
            return {"commit": "", "from": "", "note": "",
                    "why": (f"--ref {ref} does not name a commit in this checkout. "
                            f"Nothing was deployed from this folder's working tree "
                            f"instead.")}
        return {"commit": sha, "from": f"--ref {ref}", "note": "", "why": ""}
    if not git_checkout_root(repo):
        return {"commit": "", "from": "", "note": "",
                "why": ("this program folder is not a git checkout, so there is no "
                        "origin/main and no release commit to pin the update to")}
    note = ""
    code, _out, err = _git(repo, "fetch", "--quiet", PIN_REMOTE,
                           timeout=FETCH_TIMEOUT_SECONDS)
    fetch_failed = code != 0
    if fetch_failed:
        note = (f"the read-only git fetch did not finish ({err or code}), so this "
                f"run could only use a commit this checkout already had")
    pinned = release_pinned_by_app()
    release = None
    if pinned:
        if pinned.get("refuse"):
            # The parent shipped a signed record and it does not verify (or the
            # pin itself is malformed): a refusal, never "ignore the pin and
            # read the manifest instead".
            return {"commit": "", "from": "", "note": note,
                    "why": pinned["why"], "refuse": True}
        if pinned.get("source_signature"):
            # The parent passed the signed record and it verified above. This
            # is how the app's chosen release still wins over a newer manifest.
            release = pinned
        else:
            # No signed record from the parent: the environment value is only a
            # HINT and must name the release THIS tool's own manifest
            # verification proves: the exact version, and the commit either in
            # full or as a prefix. The desktop's real build commit is 12 chars
            # (`build.rs` uses --short=12), so full equality would refuse the
            # app's own `this_build_pin` even when it matches. The code deployed
            # is the manifest's full signed commit, never the short pin. An
            # inherited or forged pin cannot choose unreviewed code, and cannot
            # turn a bad signature into a deploy.
            manifest = read_published_release(repo)
            if manifest.get("refuse"):
                return {"commit": "", "from": "", "note": note,
                        "why": (f"the release named by the environment "
                                f"({pinned['commit'][:12]}) could not be checked "
                                f"against the published manifest: "
                                f"{manifest['why']}. Nothing was deployed in its "
                                f"place"),
                        "refuse": True}
            manifest_commit = str(manifest.get("commit") or "")
            if (pinned["version"] == str(manifest.get("version") or "")
                    and manifest_commit.startswith(pinned["commit"])
                    and manifest_commit):
                # The manifest is the verified record; use its full signed
                # commit, not the (possibly 12-character) pin that matched it.
                release = manifest
            else:
                return {"commit": "", "from": "", "note": note,
                        "why": (f"the release named by the environment "
                                f"({pinned['commit'][:12]}, version "
                                f"{pinned['version'] or 'unknown'}) is not the "
                                f"release the published manifest's signature "
                                f"proves ({(manifest.get('commit') or 'none')[:12]}, "
                                f"version {manifest.get('version') or 'unknown'}; "
                                f"version and commit prefix must match). "
                                f"Nothing was deployed in its place"),
                        "refuse": True}
    else:
        release = read_published_release(repo)
        if release.get("refuse"):
            return {"commit": "", "from": "", "note": note,
                    "why": (f"the published release was refused: {release['why']}. "
                            f"Nothing was deployed in its place"),
                    "refuse": True}
    published = ""
    release_why = release["why"]
    if release["commit"]:
        published = _resolve_commit(repo, release["commit"])
        if not published and not fetch_failed:
            # The release was cut from a commit this checkout has never fetched.
            # One read-only fetch of that commit, then look again: a tag or a
            # branch would have come with `git fetch origin`, so this is only for
            # a commit that nothing else points at.
            _git(repo, "fetch", "--quiet", "--no-tags", PIN_REMOTE, release["commit"],
                 timeout=FETCH_TIMEOUT_SECONDS)
            published = _resolve_commit(repo, release["commit"])
        if not published:
            release_why = (f"the published release names commit "
                           f"{release['commit'][:12]}, but this checkout does not "
                           f"have it")
    if pinned and not published:
        # The app checked this release's signature. Anything else, main
        # included, is unchecked code, so nothing is deployed instead.
        return {"commit": "", "from": "", "note": note,
                "why": (f"nothing could be pinned: {release_why}. Nothing else was "
                        f"deployed in its place."),
                "refuse": True}
    if managed and not published:
        # A DEPLOY-MANAGED install has no fallback to origin/main (security
        # audit H-1, fail-closed). Only a verified release commit (or the
        # developer's --ref above) may be deployed.
        why = release_why or "the published release did not prove a commit to deploy"
        return {"commit": "", "from": "", "note": note,
                "why": (f"this install is deploy-managed, so its backend half must "
                        f"come from the release's signed commit: {why}. Nothing was "
                        f"deployed in its place"),
                "refuse": True}
    origin = _resolve_commit(repo, PIN_BRANCH)
    release_words = PIN_PUBLISHED_WORDS
    if release["version"]:
        release_words = f"the published desktop release {release['version']}"

    # BOTH HALVES FROM THE SAME RELEASE, NEVER BACKWARDS (the owner,
    # 2026-12-03). The published release's commit is deployed even when
    # `origin/main` is already ahead of it. The one exception is DEF-100's
    # (2026-11-27): the live folder is never moved backwards, so a backend that
    # is already past the release stays at its own commit until a release
    # catches up. Decided by ancestry against what is INSTALLED, never by date.
    target = published or origin
    if not target:
        why_release = release_why or "the published release was not read"
        return {"commit": "", "from": "", "note": note,
                "why": (f"nothing could be pinned: {why_release}, and {PIN_BRANCH} "
                        f"could not be read either"
                        + (f" ({note})" if note else "")
                        + ". The code in this folder was NOT deployed in its place.")}
    if published:
        source = release_words
    else:
        note = note or release_why or "the published release was not read"
        source = (f"{PIN_BRANCH} after a read-only git fetch" if not fetch_failed
                  else f"the last known {PIN_BRANCH} (the fetch failed)")
    have = _resolve_commit(repo, installed)
    if have and have != target and not _is_ancestor(repo, have, target):
        return {"commit": have, "why": "",
                "from": f"the commit already installed, which {source} does not contain",
                "note": note or (
                    f"{source} names {target[:12]}, which does not contain the "
                    f"installed {have[:12]}; deploying it would have moved this PC "
                    f"backwards, so the installed commit was kept")}
    if installed and not have:
        note = note or (f"the installed commit {installed[:12]} is not in this "
                        f"checkout, so it could not be compared with {target[:12]}")
    return {"commit": target, "from": source, "why": "", "note": note,
            "release_version": release["version"] if published else ""}


def _version_key(text):
    """"0.2.605" -> (0, 2, 605); () for anything that is not dotted numbers."""
    parts = str(text or "").strip().split(".")
    return tuple(int(p) for p in parts) if all(p.isdigit() for p in parts) else ()


def release_stamp_reader(release_version, installed_reader):
    """The version to write as `VERSION` when this run deploys the published release.

    HALF-UPDATE FIX (2026-12-03). One press patches the backend FIRST and installs
    the desktop after it, so "the installed desktop's version" was the OLD app's:
    new code, old label, and every press ended on "the two halves do not match"
    until a second one. The deployed commit is the release's own, so its label is
    the release's version - unless the installed desktop is already newer. No
    installed desktop still means no label.
    """
    def read(exe):
        installed = installed_reader(exe)
        if installed and _version_key(release_version) > _version_key(installed) != ():
            return release_version
        return installed
    return read


def _detached_worktree(repo, commit: str) -> dict:
    """{"tree", "root", "why"} - a clean detached copy of `commit`, or why not.

    A `git worktree` and not an export: the deploy tool reads its own file lists
    and every module's bytes out of a git object store (`git show <ref>:<path>`)
    and refuses a folder that is not a repository, so an exported tree would be
    refused. A worktree shares this one's object store, so it costs one checkout
    and no clone, and `--detach` creates no branch to clean up.

    `tree`/`root` are None on failure, NEVER AN EMPTY PATH. `Path("")` is `"."`,
    and a cleanup helper that trusts it deletes the folder the tool was run from
    - which is exactly what happened while this function was being written
    (2026-11-27).
    """
    root = Path(tempfile.mkdtemp(prefix="jarvis-deploy-source-"))
    tree = root / "tree"
    code, _out, err = _git(repo, "worktree", "add", "--detach", str(tree), commit,
                           timeout=WORKTREE_TIMEOUT_SECONDS)
    if code != 0:
        shutil.rmtree(str(root), ignore_errors=True)
        return {"tree": None, "root": None,
                "why": (f"a clean copy of {commit[:12]} could not be made "
                        f"(git worktree add: {err or code})")}
    return {"tree": tree, "root": root, "why": ""}


def _under_temp_folder(path) -> bool:
    """True only for a path inside this PC's temporary folder.

    A DESTRUCTIVE HELPER THAT RESOLVES A CALLER'S PATH MUST NEVER ACCEPT "",
    "." OR THE REPOSITORY ROOT. Measured 2026-11-27, expensively: this driver
    was handed `Path("")` to mean "there is no worktree", `Path("")` is `"."`,
    and `shutil.rmtree(".")` set about deleting the repository it was run from.
    So the answer here is not "does this look empty" but "is this inside the
    one temporary folder this tool made its own copy in" - and anything else,
    including the folder this tool is running from, is left strictly alone.
    """
    try:
        target = Path(path).resolve()
        temp = Path(tempfile.gettempdir()).resolve()
    except (OSError, ValueError):
        return False
    if str(path).strip() in ("", ".", ".."):
        return False
    return target == temp or temp in target.parents


def _release_worktree(repo, tree=None, root=None) -> None:
    """Remove the throwaway worktree and its folder. Never raises.

    Called from `deploy_source`'s `finally`, so a refusal, an exception and a
    finished update all clean up the same way: a leftover worktree in the
    owner's repository is a new bug of its own. If `worktree remove` refuses,
    the folder is deleted outright and the metadata pruned, so `git worktree
    list` never names a tree that is not on disk.

    Both paths must be inside the temporary folder (`_under_temp_folder`), which
    is where `_detached_worktree` makes them and nowhere else; `None` means
    there was nothing to make. Nothing outside that folder is touched, whatever
    a caller passes in.
    """
    if tree and _under_temp_folder(tree):
        code, _out, _err = _git(repo, "worktree", "remove", "--force", str(tree))
        if code != 0:
            shutil.rmtree(str(tree), ignore_errors=True)
    if root and _under_temp_folder(root):
        shutil.rmtree(str(root), ignore_errors=True)
    _git(repo, "worktree", "prune")


@contextmanager
def deploy_source(repo, *, ref=None, say=print, installed="", managed=False):
    """Yield {"tree", "commit", "from", "why", "note"} - where THIS run reads code.

    `tree` is the caller's own folder ONLY when there is nothing to pin. Whenever
    a commit was resolved, `tree` is a clean detached copy at it, and that copy
    is removed however this block ends.

    A `why` is NOT raised here: a deploy-managed install must refuse on it and a
    patch-only install must carry on and say it, and this function has no
    business deciding that for them. It also never substitutes the caller's
    working tree to avoid a `why` - that silent fallback is DEF-099.

    `managed` is passed through to `resolve_deploy_commit`: a deploy-managed
    install refuses rather than falling back to `origin/main` when the release's
    signed commit is missing or cannot be read/resolved (security audit H-1).
    """
    repo = Path(repo)
    found = resolve_deploy_commit(repo, ref=ref, installed=installed,
                                  managed=managed)
    tree = root = None
    try:
        if found["commit"]:
            made = _detached_worktree(repo, found["commit"])
            if made["why"]:
                source = dict(found, tree=repo, why=made["why"])
            else:
                tree, root = made["tree"], made["root"]
                source = dict(found, tree=tree)
        else:
            source = dict(found, tree=repo)
        if source["commit"]:
            say(f"PIN  {source['from']} - this update reads and deploys "
                f"{source['commit'][:12]} from a clean detached copy, not from this "
                f"folder's own HEAD.")
            if source.get("note"):
                say(f"NOTE  {source['note']}.")
        yield source
    finally:
        _release_worktree(repo, tree, root)


# ---------------------------------------------------------------------------
#   The change-picked extra checks, after Atlas is back (2026-12-27)
# ---------------------------------------------------------------------------
#
# The owner asked for a quicker update with no check dropped. The extras
# (`on_fail == "keep"`) are the checks picked from what changed: they test a
# private copy of the release's code, never the live folder, and by default a
# failure in one keeps the update and says so. So nothing they find changes
# what the update does, and waiting for them only kept Atlas closed (one took
# over 6 minutes on the owner's PC). They now run after this tool has exited,
# in a process of their own.
#
# What does NOT move: every check that can undo an update, the standing checks,
# and - when the owner chose "undo the update when a check fails" - the extras
# too, because then they can undo.
#
# A failure is kept where kept-with-failures always was (`update-problem.json`,
# Settings > Updates), sent to the phone when progress updates are on, and the
# desktop app shows a notice from `later-checks.json`.

LATER_NAME = "later-checks.json"
LATER_LOG_NAME = "later-checks.log"
#: Few at a time: the owner is using the PC while these run.
LATER_WORKERS = 4
#: An address nothing listens on, so no late check can load a model while the
#: owner is using Atlas. CI runs these suites with no model server either.
LATER_NO_MODEL_URL = "http://127.0.0.1:9"
LATER_PREFIX = "LATER: "


def later_path(backend) -> Path:
    return Path(backend) / LOG_DIR / LATER_NAME


def read_later(backend) -> dict:
    try:
        doc = json.loads(later_path(backend).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def write_later(backend, doc: dict) -> bool:
    path = later_path(backend)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + f".tmp-{os.getpid()}")
        temporary.write_text(json.dumps(doc, indent=1), encoding="utf-8")
        os.replace(temporary, path)
    except OSError:
        return False
    return True


def drop_later(backend) -> None:
    """Forget the late checks: what they were about is not installed any more."""
    try:
        later_path(backend).unlink()
    except OSError:
        pass


def split_later(plan: list) -> tuple:
    """(checks to run now, suite names to run after Atlas is back)."""
    later = [row for row in plan if row.get("suite") and row.get("on_fail") == "keep"]
    now = [row for row in plan if row not in later]
    return now, [row["command"][-1] for row in later]


def _later_flags(breakaway: bool) -> int:
    """No window, its own group, below-normal priority, and out of the
    desktop app's job so that closing the app does not end it."""
    flags = 0x08000000 | 0x00000200 | 0x00004000
    return flags | (0x01000000 if breakaway else 0)


def start_later_checks(repo, backend, later: dict, *, say=print,
                       popen=subprocess.Popen, inline=None) -> bool:
    """Start the late checks in their own process. True when it started.

    When a process cannot be started they run here and now instead: slower, but
    no check is ever dropped.
    """
    doc = {"state": "running", "commit": later["commit"],
           "version": later.get("version") or "", "suites": later["suites"],
           "started_at": time.time()}
    argv = [sys.executable, "-B", str(Path(__file__).resolve()), "--later-checks",
            "--repo", str(repo), "--backend", str(backend), "--ref", later["commit"]]
    if write_later(backend, doc):
        kwargs = {"stdin": subprocess.DEVNULL, "stderr": subprocess.STDOUT,
                  "close_fds": True, "cwd": str(repo)}
        tries = ([{"creationflags": _later_flags(True)},
                  {"creationflags": _later_flags(False)}]
                 if os.name == "nt" else [{"start_new_session": True}])
        for extra in tries:
            try:
                with open(Path(backend) / LOG_DIR / LATER_LOG_NAME, "w",
                          encoding="utf-8") as log:
                    popen(argv, stdout=log, **kwargs, **extra)
                return True
            except OSError:
                continue
    say(LATER_PREFIX + "the extra checks could not be started on their own, so "
        "they run now, before this update ends.")
    (inline or run_later_checks)(repo, backend, later["commit"], say=say)
    return False


def _failed_suites(tree, names: list, workers: int, *, say, run,
                   skipped=None) -> list:
    """The names that failed. A run that cannot be read fails them all.

    A suite the runner skips by name did not fail; it is added to `skipped`.
    """
    failed, seen = [], set()

    def on_line(line: str) -> None:
        say(line)
        match = _SUITE_LINE.match(line)
        if match:
            seen.add(match.group(2))
            if match.group(1) == "FAIL":
                failed.append(match.group(2))
        match = _SUITE_SKIP.match(line)
        if match:
            seen.add(match.group(1))
            if skipped is not None:
                skipped.add(match.group(1))

    code = _call(run, suites_command(tree, workers) + list(names), tree, on_line)
    unread = [name for name in names if name not in seen]
    if code != 0 and not failed:
        unread = list(names)
    return [name for name in names if name in failed or name in unread]


def _tell_phone(backend) -> None:
    """The fixed "stopped with a problem" line, only if the owner set it up."""
    try:
        sys.path.append(str(backend))
        import jarvis_phone_updates as phone      # noqa: PLC0415 - optional
        phone.send("problem")
    except Exception:                             # noqa: BLE001 - never a crash
        pass


def run_later_checks(repo, backend, commit: str, *, say=print, run=_run,
                     pin=None, tell=None) -> int:
    """`--later-checks`: run the extras from a clean copy of `commit`.

    0 when they passed or no longer apply, 1 when something failed or could not
    be run. A failed check is run once more on its own before it counts.
    """
    backend = Path(backend)
    doc = read_later(backend)
    if doc.get("commit") != commit or not doc.get("suites"):
        say(LATER_PREFIX + "there is nothing to check for this version.")
        return 0
    names = [str(name) for name in doc["suites"]]
    say(LATER_PREFIX + f"running {len(names)} extra check(s): " + ", ".join(names))
    before = os.environ.get("OLLAMA_URL")
    os.environ["OLLAMA_URL"] = LATER_NO_MODEL_URL
    why = ""
    failed: list = []
    skipped: set = set()
    try:
        with (pin or deploy_source)(repo, ref=commit, say=say) as source:
            if source.get("why"):
                why = str(source["why"])
            else:
                tree = Path(source["tree"])
                failed = _failed_suites(tree, names, LATER_WORKERS, say=say, run=run,
                                        skipped=skipped)
                if failed:
                    failed = _failed_suites(tree, failed, 1, say=say, run=run,
                                            skipped=skipped)
    except Exception as exc:                      # noqa: BLE001 - say it, never crash
        why = f"{type(exc).__name__}: {exc}"
    finally:
        if before is None:
            os.environ.pop("OLLAMA_URL", None)
        else:
            os.environ["OLLAMA_URL"] = before
    now = read_later(backend)
    installed = installed_commit(backend)
    moved = bool(installed) and not (installed.startswith(commit)
                                     or commit.startswith(installed))
    if now.get("commit") != commit or moved:
        if now.get("commit") == commit:
            drop_later(backend)       # or it would sit at "running" for ever
        say(LATER_PREFIX + "a different version is installed now, so this result "
            "is not kept.")
        return 0
    if why:
        plain = ("The extra checks for the last update could not be run. The "
                 "update was kept.")
        write_later(backend, dict(now, state="failed", plain=plain))
        say(LATER_PREFIX + plain + " " + why)
        (tell or _tell_phone)(backend)
        return 1
    if not failed:
        write_later(backend, dict(now, state="passed"))
        say(LATER_PREFIX + (f"none failed; {len(skipped)} could not run here and "
                            "were skipped." if skipped else "all of them passed."))
        return 0
    ids = [name[len("test_"):-len(".py")] for name in failed]
    # A check that already failed during this same update is not forgotten.
    old = _read_text(backend / undo_lib.PROBLEM_REL)
    try:
        old = json.loads(old) if old else {}
    except ValueError:
        old = {}
    if old.get("commit") == commit and not old.get("undone"):
        ids = [str(c) for c in old.get("checks") or [] if c not in ids] + ids
    undo_lib.write_problem(backend, ids, version=str(now.get("version") or ""),
                           commit=commit, undone=False,
                           lines=[f"{name}: failed after the update" for name in failed])
    plain = (f"{len(failed)} extra check(s) failed after the update, which was "
             "kept. Settings, under Updates, says which.")
    write_later(backend, dict(now, state="failed", plain=plain))
    say(LATER_PREFIX + plain + " " + ", ".join(failed))
    (tell or _tell_phone)(backend)
    return 1


# ---------------------------------------------------------------------------
#   The update itself
# ---------------------------------------------------------------------------

class _PatchCounter:
    """Live count for the patcher's own phase, from its own lines.

    The shapes are the ones `update_progress.rs` already reads (`Rehearsing all
    N`, then one indented `ok`/`FAIL`/`skip` line per patch or module), so the
    tool and the Rust parser cannot disagree about what a line means.
    """

    def __init__(self):
        self.phase = "reading"
        self.total = None
        self.done = 0
        self.failed = 0

    def feed(self, line: str) -> None:
        trimmed = line.strip()
        if trimmed.startswith("Rehearsing all "):
            count = trimmed[len("Rehearsing all "):].split()
            if count and count[0].isdigit():
                self.phase = "rehearsing"
                self.total = int(count[0])
                self.done = 0
                self.failed = 0
        elif trimmed.startswith("Rehearsing again:") or trimmed.startswith("Taking off "):
            self.phase = "rehearsing"
            self.done = 0
            self.failed = 0
        elif trimmed.startswith("Applying "):
            self.phase = "applying"
            self.done = 0
            self.failed = 0
        match = _ITEM.match(line)
        if match is not None:
            kind, name = match.group(1), match.group(2)
            if name.endswith(".patch") or name.endswith(".py"):
                self.done += 1
                if kind == "FAIL":
                    self.failed += 1


def _fallback_words(restore: dict) -> str:
    """The card's own sentence: the exact promise the owner is shown.

    It names the NEW PASS, because the bar resets for it and a reset without
    a label would read as a backwards bar."""
    head = ("quick check hit a problem - re-running the safe way, new ETA. "
            "Second pass (safe mode) started.")
    if restore.get("ok"):
        where = restore["folders"][0] if restore["folders"] else "the backup"
        return (f"{head} Every file was put back from {where} first, so the safe "
                "pass starts from before the update.")
    return (f"{head} The backup could not be put back "
            f"({restore.get('why') or 'no backup'}), so read the log before "
            "trusting the result.")


def _deploy_safe_words() -> str:
    """The fallback sentence for the deploy route: checks again, files untouched.

    The patch route's fallback puts every file back from the backup before the
    safe pass, because a failed patch may have left a half-written file. The
    deploy route does not need that - it proved the live files are exactly this
    repository's bytes before the checks ran - and putting a backup back would
    UNDO the very deploy that carried the update. So the same safe second
    opinion (the failed checks, one worker) is run against the same, already-proven files, and the
    sentence says exactly that rather than borrowing the patch route's words.
    """
    return ("quick check hit a problem - re-running the safe way, new ETA. "
            "Second pass (safe mode) started. The deploy route already proved the "
            "live files are this repository's own bytes, so nothing is put back; "
            "only the checks that failed run again, one at a time.")


def update(repo, backend, mode: str, *, requested_workers=None, timings_path=None,
           say=print, run=_run, clock=time.time, lock_file=None,
           previous_release=None, full_proof=False,
           tool_defaults=None, beside_files=None, deploy=None, ref=None,
           pin=None, restart=None, restart_fn=None, model_windows=None,
           defer=False, later_starter=None) -> int:
    """Run one backend update at `mode`'s pace; return 0 only when it proved it.

    THE CLEAN RESTART (the owner's ruling Q1, 2026-11-28). `restart` is a
    TRI-STATE and its default is deliberately `None`, not True: a direct caller
    (the suites drive this function with fake runners, and a fixture deploy must
    never stop the owner's backend) keeps the old file-half-only behaviour
    unless it opts in. The COMMAND LINE passes True unless `--no-restart` was
    given, so the owner's own route - the CLI the desktop's Updates card runs -
    restarts by default. `restart=False` is the explicit "I was told not to
    restart" case: it prints the one warning sentence so the owner is never
    left believing the running process reads the new files.
    `restart_fn(backend, say=say)` is the seam (default
    `restart_after_deploy`) and only runs after a successful run whose file
    half really carried: `_update_locked` marks that in `outcome`, and a failed
    update returns 1 before the marker can be set. THE UPDATE LOCK IS RELEASED
    BEFORE THAT SEAM RUNS (measured root cause, deploy h): the desktop
    supervisor refuses to start a backend while a valid update lock is held, so
    a restart polled under our own lock could never see one; the release is the
    one this run acquired, nothing after it needs the lock, and nothing
    re-acquires it. A release that fails is a non-zero, honestly-worded
    outcome with no restart claimed.

    The whole state machine is in `_update_locked`, so the fallback can be
    driven end to end with a fake runner: patch, verify, test; if a quick mode
    cannot prove itself, restore the newest backup and do the same three steps
    with one worker, and judge the update by that second pass.

    WHICH CODE IT READS IS PINNED, NOT THIS FOLDER'S HEAD (the owner's ruling
    Q5, 2026-11-27). `deploy_source` wraps the whole run: it resolves the
    published release's signed commit (a patch-only install may still fall back
    to `origin/main` after a read-only fetch; a deploy-managed one refuses when
    the release's signed commit is missing, unreadable or unresolved), checks
    that commit out into a clean detached worktree, and the state machine below
    reads THAT - patcher, deploy, live-file check, proof, look spec and tool
    defaults - so no step can read the stale checkout DEF-099 deployed.
    `ref` is the developer's `--ref HEAD` / `--ref <branch>` and is the only way
    to deploy something else; the app never passes it. A run that cannot be
    pinned is decided in `_update_locked`, by the install's own shape; the
    install shape is read once here and passed to both the pin and
    `_update_locked`. A short (12-character) environment pin from the installed
    app matches the verified manifest's full commit by prefix with the same
    version.
    `pin` is the test seam for a fixture that is not a git checkout at all: it
    replaces `deploy_source` and yields the same dict, and no caller in
    production passes it.

    THE PROOF STAGE IS BOUNDED ON THE APP PATH (Gemini ruling 5.1, 2026-11-21).
    The in-app auto-finish and the "Update everything" press both run this
    tool, and both must finish in minutes: the default proof stage is the
    bounded post-update subset (`bounded_proof`) - module imports, the live
    HUD's instant answers, the cheap core invariant checks, and the look spec
    and config the release owns. `full_proof=True` (the command line's
    `--full-proof`) keeps today's full 48-65 minute suite sweep for a developer
    running it by hand, and its ending words are the only ones that claim the
    full check.

    THE ROUTE IS CHOSEN WITH EVIDENCE (Gemini ruling 5.5, 2026-11-21).
    `apply-patches.ps1` stays the route for a legacy patch-only install. A
    DEPLOY-MANAGED install is detected up front from evidence on disk
    (`deploy_managed_evidence`), and its route is `deploy_route` -
    `tools/reconcile_live_backend.py --apply` - directly, skipping the
    guaranteed 51-hunk refusal. A deploy-tool refusal is reported verbatim and
    nothing is claimed; `deploy` is injectable so both outcomes are tests
    rather than hopes. The mid-run refusal fallback is unchanged for a
    patch-only install whose stack refuses in the measured shape.

    THE EXCLUSIVE LOCK is taken HERE, before a file is patched and before the
    suites start, and released on every way out (the `finally`); the suites this
    very update starts are told about it (`suites_command` passes
    `--ignore-update-lock`), everything else on the PC is not. A live lock held
    by another update is a refusal (`UpdateRefused("update_running", ...)`)
    naming its pid, pace and start time. `lock_file` overrides the path; when
    only `timings_path` is given (a caller naming its own state folder, which is
    how the tests keep the owner's `~/.openjarvis` untouched), the lock sits
    BESIDE that file rather than in the shared settings folder.

    `previous_release` is the commit the running desktop was built from BEFORE
    this update; it is what lets `enable_new_tool_defaults` tell a tool this
    release NEWLY ships from one the owner deliberately turned off. `None` (a
    build with no recorded commit) means that step says which read it could not
    do and adds nothing - it never guesses.

    Exit codes: 0 = no problems (proven, or with skips, unproven - the words
    say which; a bounded pass says it is a subset), 1 = problems/ambiguous/
    failed. The desktop's `read_verdict` already distinguishes proven from
    unproven off the final words.
    """
    restart = None if restart is None else bool(restart)
    outcome: dict = {}
    restart_fn = restart_fn or restart_after_deploy
    repo = Path(repo)
    backend = Path(backend)
    pin = pin or deploy_source
    mode_spec(mode)                        # unknown mode: refused here, first
    requested_workers = workers_for(mode, requested_workers)
    preflight(repo, backend)
    if lock_file is not None:
        target = Path(lock_file)
    elif timings_path is not None:
        target = Path(timings_path).with_name(LOCK_NAME)
    else:
        target = lock_path()
    try:
        taken = acquire_lock(mode, path=target, now=clock())
    except UpdateRefused:
        raise
    except Exception as exc:               # noqa: BLE001 - a weird lock file must not
        # stop an update before it patches (S7): say plainly that it is NOT
        # protected, and let the patch/verify/check state machine run as before.
        taken = {"ok": False,
                 "why": f"the update lock could not be checked "
                        f"({type(exc).__name__}: {exc}), so this update is NOT "
                        "protected by it"}
    if taken.get("ok"):
        say(f"Update lock held: {target} (pid {taken['pid']}, pace {mode}). "
            "Other test runs will wait while this update is running.")
    else:
        say(f"NOTE  {taken.get('why') or 'the update lock is not held'}.")
    # The lock is still ours until it is released, and it must be released
    # BEFORE the clean restart waits for the supervisor (measured: deploy h,
    # below). `lock_outstanding` is what the `finally` releases on every path
    # that does not hand the release to the restart branch - and nothing ever
    # re-acquires it.
    lock_outstanding = bool(taken.get("ok"))
    # Read the install's shape once, before the pin is resolved. The pin needs it
    # so a deploy-managed install fails closed when the release has no signed
    # commit (or the feed cannot be read or the commit cannot be resolved);
    # _update_locked gets the same answer rather than reading it again.
    evidence = deploy_managed_evidence(backend)
    try:
        fetch_began = time.monotonic()
        with pin(repo, ref=ref, say=say,
                 installed=installed_commit(backend),
                 managed=bool(evidence.get("managed"))) as source:
            say(_time_line("getting the new code", fetch_began))
            pinned = Path(source["tree"])
            if pinned != repo:
                # THE PINNED COPY IS A WHOLE CHECKOUT and it is what the run
                # reads, so it gets the same check the caller's folder just had:
                # a release that moved one of these two programs out of the way
                # must be a plain refusal, not a crash three steps later.
                preflight(pinned, backend)
            code = _update_locked(pinned, backend, mode,
                                  requested_workers=requested_workers,
                                  timings_path=timings_path, say=say, run=run,
                                  clock=clock,
                                  previous_release=previous_release,
                                  tool_defaults=tool_defaults,
                                  beside_files=beside_files,
                                  model_windows=model_windows,
                                  deploy=deploy, full_proof=bool(full_proof),
                                  lock_file=target if taken.get("ok") else None,
                                  source=source, outcome=outcome, defer=defer,
                                  evidence=evidence)
        # THE CLEAN RESTART, AFTER the update's own verdict (ruling Q1).
        # Only a successful run whose file half really carried is restarted:
        # `_update_locked` sets `outcome["carried"]` after the file half passed
        # and before the proof, so a failed update never reaches this line with
        # the marker set (it returns 1 first, which is why `code == 0` is
        # required as well). `restart=None` is a direct caller keeping the old
        # behaviour; the command line always passes True or False.
        if code == 0 and outcome.get("carried"):
            if restart is True:
                # THE UPDATE LOCK IS RELEASED FIRST (measured root cause, deploy h,
                # 2026-11-29 03:26-03:33 PT, main aef78156d). The DESKTOP SUPERVISOR
                # REFUSES TO START A BACKEND WHILE A VALID UPDATE LOCK IS HELD
                # (`backend_update.rs`'s held_update_lock, read by sidecar.rs's
                # watchdog), so polling for a new process under our own lock could
                # never see one: with the 180 s window the tool waited the whole
                # window with nothing listening, exited 1, and the HUD came back as
                # pid 12348 at 03:33:16 - THREE SECONDS AFTER the tool exited. The
                # lock is this tool's own, nothing after this point needs it, the
                # heartbeat only ran inside `_update_locked` (finished), and nothing
                # re-acquires it. A release that fails is reported honestly and is
                # never a fake success.
                if lock_outstanding:
                    lock_outstanding = False          # this is the one release try
                    freed = release_lock(path=target)
                    if not freed:
                        say("")
                        say("NOTE  the update lock could not be removed "
                            f"({target}). The desktop supervisor refuses to start a "
                            "backend while a live update holds it, so a restart cannot "
                            "be proven in this run and is NOT claimed; it starts once "
                            "this tool exits and the lock's owner is gone. Start Atlas "
                            "(or restart the desktop app) to load the new files now.")
                        return 1
                    say("The update lock is released, so the supervisor may start the "
                        "new backend while this tool waits.")
                parent = taken.get("lock") if taken.get("inherited") else None
                if parent:
                    # THE PHONE-STARTED UPDATE (measured 2026-12-23): the card
                    # helper holds the lock in ITS pid, so nothing above was
                    # released and the desktop refused to start the backend for
                    # the whole 180 s window. Lift it for the restart only, then
                    # give it back: the script goes on to the desktop app.
                    if not release_lock(path=target, pid=parent["pid"]):
                        say("")
                        say("NOTE  the update lock held by the update that started "
                            f"this run could not be removed ({target}), so a restart "
                            "cannot be proven and is NOT claimed. Start Atlas (or "
                            "restart the desktop app) once the update has ended.")
                        return 1
                    say("The update lock is lifted while the new backend starts.")
                    try:
                        return restart_and_guard(backend, repo, restart_fn, say=say,
                                                 lock_file=target, mode=mode)
                    finally:
                        _give_lock_back(target, parent, now=clock(), say=say)
                restart_began = time.monotonic()
                restarted = restart_and_guard(backend, repo, restart_fn, say=say,
                                              lock_file=target, mode=mode)
                if restarted == 0:
                    say(_time_line("restarting Atlas", restart_began))
                return restarted
            if restart is False:
                say("")
                say("NOTE  --no-restart was given, so the backend was NOT restarted: "
                    "the files are in place, but the running process still has the "
                    "OLD code in memory. Start Atlas (or restart the desktop app) "
                    "before using it.")
        return code
    finally:
        if lock_outstanding:
            released = release_lock(path=target)
            if not released:
                say("NOTE  the update lock could not be removed. A later run will "
                    "treat it as stale once this update's process is gone.")
        # Set only by a run that succeeded. Started last, so they never slow
        # the restart; a rolled-back version makes them drop their result.
        if outcome.get("later"):
            (later_starter or start_later_checks)(repo, backend, outcome["later"],
                                                  say=say)


def _time_line(what: str, began: float) -> str:
    """One `TIME  ` line for the log: how long a stage took."""
    return f"TIME  {what}: {max(0.0, time.monotonic() - began):.0f} s"


def _give_lock_back(target, parent: dict, *, now, say=print) -> None:
    """Put the parent update's lock back. Never overwrites one taken meanwhile."""
    data = {"pid": parent["pid"], "started_at": parent["started_at"],
            "updated_at": now, "pace": str(parent.get("pace") or "")}
    try:
        back = _publish_new_lock(Path(target), data)
    except OSError:
        back = False
    if not back:
        say("NOTE  the update lock could not be put back after the restart.")


def _update_locked(repo, backend, mode: str, *, requested_workers,
                   timings_path=None, say=print, run=_run, clock=time.time,
                   lock_file=None, previous_release=None, full_proof=False,
                   tool_defaults=None, beside_files=None, deploy=None,
                   source=None, outcome=None, model_windows=None,
                   defer=False, evidence=None) -> int:
    """The update itself. The lock is already held by `update()`; `lock_file`
    is refreshed as suites finish (the heartbeat) and released by the caller.

    `full_proof` is the developer's `--full-proof`: False (the app path) runs
    the bounded subset, True keeps today's full suite sweep and its ending
    words. The route and the file half are identical either way.

    `source` is `deploy_source`'s answer for this run (which commit it pinned
    and where it read the code from). It is `None` only for a caller that drives
    this state machine directly, and then no pinning decision is made here.
    `evidence` is the install-shape answer `update()` already read for the pin;
    `None` makes this function read it itself.

    `outcome` is the one mutable fact the caller needs about how far this run
    got: `outcome["carried"]` is set to True once the FILE half has really
    carried - after the deploy route finished or the patch stack applied - and
    before the proof. `update()` uses it to decide whether a clean restart is
    owed. It is never set on a run that returns 1, so a failed update cannot
    restart anything.
    """
    outcome = outcome if outcome is not None else {}
    tool_defaults = tool_defaults or enable_new_tool_defaults
    beside_files = beside_files or deliver_visual_spec
    model_windows = model_windows or apply_model_windows
    deploy = deploy or deploy_route
    repo = Path(repo)
    backend = Path(backend)
    spec = mode_spec(mode)                 # unknown mode: refused here, first
    names = suite_names(repo)
    # Read before anything is written: the release this PC is on now.
    commit_before = installed_commit(backend)
    previous_release = previous_release or commit_before or None
    # THE APP PATH'S PROOF IS THE BOUNDED SUBSET (ruling 5.1). The plan is built
    # ONCE, before anything is patched: its checks and their exact commands are
    # what the run reports, and building it starts nothing.
    proof_plan = [] if full_proof else bounded_proof_plan(repo, backend)
    # THE ROUTE IS DETECTED BEFORE ANY PROGRAM RUNS (ruling 5.5). Evidence only:
    # a deploy-managed live folder takes the deploy tool directly; anything else
    # is the legacy patch-only install and starts with the patch stack exactly
    # as before. `evidence` is what the ROUTE line says, never a re-guess.
    evidence = (evidence if evidence is not None
                else deploy_managed_evidence(backend))
    source = source or {}
    if evidence.get("corrupt"):
        # RULING 4 (Gemini, 2026-11-21). Evidence that is THERE and unusable is a
        # refusal, never a fallback: a malformed/edited `DEPLOY-MANIFEST` (or one
        # without its `VERSION`) cannot say which install this is, and the two
        # guesses are both bad - the patch stack refuses a deploy-managed install
        # by construction, and deploying over an unreadable record claims bytes
        # nobody has checked. So neither route starts, in the marker's own words.
        say("")
        say(f"REFUSED  {evidence['corrupt']}.")
        say("This tool never guesses which kind of install this is, so neither route "
            "was started: the patch stack refuses a deploy-managed install by "
            "construction, and a deploy over an unreadable record is not a fact.")
        say(f"To repair it, run: py -3 tools\\reconcile_live_backend.py "
            f"--backend-path \"{backend}\" --apply - a successful deploy rewrites "
            f"{DEPLOY_MANIFEST_NAME}. If this install is really a legacy patch-only "
            f"one, delete {backend / DEPLOY_MANIFEST_NAME} instead. Then run the "
            "update again.")
        say("DONE WITH PROBLEMS - nothing was run and nothing is claimed as updated.")
        return 1
    if source.get("refuse"):
        # THE RELEASE RECORD NAMED CODE ITS SIGNATURE DOES NOT PROVE (security
        # audit H-1, 2026-12-30). This is a refusal for EVERY install shape: the
        # manifest's commit, `origin/main` and the folder the tool was run from
        # are all explicitly NOT deployed in its place. Nothing has been read
        # from a checkout yet; the worktree is only made after this returns.
        say("")
        say(f"REFUSED  {source['why']}.")
        say("This update only deploys code the published release's signed record "
            "proves: the version and the full commit are covered by the pinned "
            "minisign key, the same key the desktop app and the phone use. The "
            "program folder, origin/main and the manifest's own commit were NOT "
            "deployed in its place.")
        say("Nothing was changed. Install the release from the desktop app's "
            "Settings -> Updates or from the phone, or run this tool by hand with "
            "--ref <commit> only if you are a developer deploying code you chose.")
        say("DONE WITH PROBLEMS - nothing was run and nothing is claimed as updated.")
        return 1
    if source.get("why") and evidence.get("managed"):
        # THE PIN COULD NOT BE MADE ON A DEPLOY-MANAGED INSTALL (ruling Q5,
        # 2026-11-27). This is the install shape DEF-099 measured: its backend
        # half comes from the deploy tool, which deploys whatever commit it is
        # given, and the checkout's own HEAD was the stale one. A refusal is the
        # whole fix - the one thing that must never happen is falling back to the
        # working tree, because that IS the bug, and it deploys silently.
        say("")
        say(f"REFUSED  {source['why']}.")
        say("This install is deploy-managed, so its backend half has to come from a "
            "published release's signed commit. origin/main and the code in this "
            "program folder were NOT deployed in its place - deploying a checkout "
            "that is behind is exactly how the two halves came to carry different "
            "commits (DEF-099).")
        say("Nothing was changed. Check the release feed or connect this PC and run "
            "the update again; install from the desktop app's Settings -> Updates or "
            "from the phone. A developer who means to deploy a chosen commit can run "
            "this tool by hand with --ref <commit>; that is the only override.")
        say("DONE WITH PROBLEMS - nothing was run and nothing is claimed as updated.")
        return 1
    if source.get("why"):
        # A PATCH-ONLY INSTALL THAT COULD NOT BE PINNED keeps working exactly as
        # it always has: the patcher runs from the folder it sits in, and this
        # time that folder is the one the person has. Said out loud every time -
        # never silently, which is the DEF-099 rule. (When a pin IS possible this
        # branch is not reached: the whole run reads the clean copy, patcher
        # included, because the patcher takes its scripts, its patch list and the
        # desktop's Cargo.lock from the folder it sits in.)
        say(f"NOTE  {source['why']}; the code already in this folder is used, as it "
            f"always has been for a patch-only install.")
    target_commit = str(source.get("commit") or "")
    if (os.environ.get(AUTOMATIC_ENV) == "1" and target_commit
            and undo_lib.read_record(backend).get("undone_commit") == target_commit):
        say("")
        say(UNDO_PREFIX + "This release was undone here before, so it is not tried "
            "again by itself. Press Update to try it again.")
        return 1
    path = Path(timings_path) if timings_path is not None else timings_path_for(backend)
    timings = pace_timings(load_timings(path), mode)
    plan = estimate(mode, names, timings, requested=requested_workers)
    first_patch, first_suite, first_share = plan_split(timings, names, requested_workers)
    emit_event(say, "reading", mode=mode, workers=requested_workers,
               suiteCount=len(proof_plan) or len(names),
               measured=(plan["measured"] if full_proof else None),
               fraction=0.0)
    if full_proof:
        emit_event(say, "plan", mode=mode, workers=requested_workers,
                   etaSeconds=plan["eta_seconds"], etaLowSeconds=plan["eta_low_seconds"],
                   etaHighSeconds=plan["eta_high_seconds"], measured=plan["measured"],
                   suiteCount=len(names), patchSeconds=first_patch,
                   suiteSeconds=first_suite, patchShare=round(first_share, 4),
                   fraction=0.0)
    else:
        emit_event(say, "plan", mode=mode, workers=requested_workers,
                   suiteCount=len(proof_plan), fraction=0.0)
    say(f"Update pace: {spec['label']} ({mode}), {requested_workers} suite(s) at a time.")
    if full_proof:
        if plan["measured"]:
            say(f"Estimated from the times recorded on this PC: about "
                f"{_minutes(plan['eta_low_seconds'])}-{_minutes(plan['eta_high_seconds'])}.")
        else:
            say(f"First run: no times recorded on this PC yet, so this is a guess "
                f"({_minutes(plan['eta_low_seconds'])}-{_minutes(plan['eta_high_seconds'])}), "
                "not a measurement. It will be measured and refined as the checks finish.")
        say("Full proof mode: the whole suite list runs (~48-65 minutes on this PC). "
            "A manual developer run only; the app's own update runs the bounded "
            "check.")
    else:
        say(f"Proof: the bounded post-update check ({len(proof_plan)} checks in "
            f"{len(BOUNDED_PROOF_PHASES)} phases, a few minutes), not the full "
            "suite. The full sweep is a developer run only: --full-proof.")

    attempt_mode = mode
    attempt_number = 0
    fell_back = False
    #: What carried this update's files: "deploy" (detected deploy-managed, or
    #: the measured refusal fallback) or "patch" (a legacy patch-only install).
    #: The safe second pass re-runs the checks without re-running the route.
    route = "deploy" if evidence["managed"] else "patch"
    deploy_words = (deploy_primary_words(evidence) if evidence["managed"] else "")
    deploy_seconds = 0.0          # the deploy phase's own time, recorded as the
                                  # patch phase's time for the next estimate
    deployed = {}                 # the deploy report (version/ref), once it ran
    beside_done = False           # the look spec is delivered once the FILE half
                                  # is proved, before the proof (2026-11-21)
    later_names: list = []        # extra checks left to run after Atlas is back
    #: What a restore would put back. Started before anything is written, so a
    #: run that is cut off still leaves the way back.
    record = undo_lib.begin(backend, commit=target_commit)

    repaired = []      # files the repair step changed, for the undo record

    def undo(why: str) -> bool:
        """Put the previous version back because `why`; False if nothing to do."""
        undo_lib.note_new_backups(backend, record)
        keep_repaired(backend, record, repaired)
        if not record.get("backups"):
            record["state"] = undo_lib.KEPT
            undo_lib.write_record(backend, record)
            return False
        undo_update(backend, record, why, say=say, repo=repo)
        return True

    if evidence["managed"]:
        say(f"ROUTE  {deploy_words}; it is detected from evidence on disk before "
            "anything runs, so the patch stack's guaranteed refusal is skipped.")
    first_pass = None               # the deploy route's first bounded result
    while True:
        attempt_number += 1
        workers = workers_for(attempt_mode, requested_workers)
        attempt_timings = pace_timings(load_timings(path), attempt_mode)
        plan = estimate(attempt_mode, names, attempt_timings)
        patch_est, suite_est, this_share = plan_split(attempt_timings, names, workers)
        weights = suite_weights(names, attempt_timings)
        weight_total = sum(weights.values())
        weight_done = [0.0]
        pass_max = [0.0]
        pass_label = "second pass (safe mode)" if fell_back else None
        measured_now = plan["measured"]
        # The bounded proof's progress is its own completed checks, not the full
        # list's weights: the bar must not pretend the sweep is running.
        bar_share = 0.0 if not full_proof else this_share

        def emit_progress(phase: str, **fields) -> dict:
            """One progress event with the bar's real fraction clamped by the
            pass's own rule: never down, never at 100% before the final verdict.
            A new pass starts here with `pass_max` at zero and the label on."""
            fallback_flag = fields.pop("fallback", fell_back)
            raw = fields.pop("fraction", None)
            if raw is not None:
                cap = 1.0 if phase == "done" else 0.99
                pass_max[0] = max(pass_max[0], min(cap, float(raw)))
            fields["fraction"] = round(pass_max[0], 4)
            if pass_label is not None:
                fields["passLabel"] = pass_label
            return emit_event(say, phase, mode=attempt_mode, workers=workers,
                              fallback=fallback_flag, **fields)

        if full_proof:
            emit_progress("plan", etaSeconds=plan["eta_seconds"],
                          etaLowSeconds=plan["eta_low_seconds"],
                          etaHighSeconds=plan["eta_high_seconds"],
                          measured=measured_now, suiteCount=len(names),
                          patchSeconds=patch_est, suiteSeconds=suite_est,
                          patchShare=round(this_share, 4), fraction=0.0)
        else:
            emit_progress("plan", suiteCount=len(proof_plan), fraction=0.0)

        # ---- 1. the route: deploy (detected or fallback), or the patch stack
        def run_deploy_phase(words: str) -> bool:
            """Run the deploy tool on the same folder; False when it did not finish.

            Shared by the two ways this update reaches the deploy route: the
            UP-FRONT detection of a deploy-managed install (ruling 5.5) and the
            measured patch-stack refusal on a legacy install (2026-11-21). The
            deploy tool's own output flows through verbatim; on failure the ONE
            `ROUTE:` line is printed here, and on success it is printed with the
            ending, so the card always gets exactly one audit sentence.
            """
            nonlocal deploy_words, deploy_seconds, patch_seconds
            deploy_words = words
            say("")
            say(f"NOTE  {words}; the deploy route is running "
                "(tools\\reconcile_live_backend.py --apply) on the same "
                f"backend folder ({backend}).")
            emit_progress(
                "patching", done=0, total=None, failed=0,
                note="the deploy route is carrying the update",
                measured=measured_now,
                fraction=phase_fraction("patching", patch_share=bar_share,
                                        patch_done=0, patch_total=None))
            last_deploy_beat = [clock()]

            def on_deploy(line: str) -> None:
                say(line)
                if (lock_file is not None
                        and clock() - last_deploy_beat[0]
                        >= LOCK_PATCH_HEARTBEAT_SECONDS):
                    refresh_lock(path=lock_file, now=clock())
                    last_deploy_beat[0] = clock()

            deploy_start = clock()
            try:
                released = (source or {}).get("release_version") or ""
                if released and deploy is deploy_route:
                    tool = load_deploy_tool()
                    report = deploy(repo, backend, say=on_deploy, module=tool,
                                    version_reader=release_stamp_reader(
                                        released, tool.read_desktop_version))
                else:
                    report = deploy(repo, backend, say=on_deploy)
            except UpdateRefused as exc:
                report = {"ok": False, "why": exc.message, "lines": []}
            except Exception as exc:           # noqa: BLE001 - never a crash
                report = {
                    "ok": False,
                    "why": f"the deploy route itself failed "
                           f"({type(exc).__name__}: {exc})",
                    "lines": [],
                }
            deploy_seconds = max(0.0, clock() - deploy_start)
            patch_seconds = deploy_seconds
            say(f"TIME  writing the new files: {deploy_seconds:.0f} s")
            deployed.clear()
            deployed.update(report)
            repaired.extend(n for n in report.get("repaired") or []
                            if n not in repaired)
            if lock_file is not None:
                refresh_lock(path=lock_file, now=clock())
            if not deployed.get("ok"):
                why = deployed.get("why") or "it printed no verdict"
                emit_progress(
                    "done", verdict="problems", fallback=fell_back,
                    note="the deploy route did not finish either; nothing "
                         "is claimed as updated",
                    fraction=None)
                say("")
                say(ROUTE_PREFIX + f"{deploy_words}; the deploy route did not "
                    f"finish: {why}")
                if deployed.get("lines"):
                    say("  the deploy tool's own report is above, verbatim.")
                say("DONE WITH PROBLEMS - do not trust this update yet")
                return False
            # The deploy tool's own `RESULT: PASS` line is above; the ONE
            # `ROUTE:` sentence for this update is printed with the ending,
            # after the live files and the proof have proved it.
            return True

        if route == "deploy" and fell_back:
            # The safe second pass after the deploy route: the bytes were
            # already proved (the deploy's own step-1 compare, then
            # `verify_live_files`), so re-running the patch stack - which
            # refused once - would only repeat the refusal, and restoring a
            # backup would undo the deploy. Only the checks run again.
            patch_seconds = deploy_seconds
        elif route == "deploy":
            # RULING 5.5: the evidence said this install is deploy-managed, so
            # the deploy tool is the PRIMARY route and the patch stack is never
            # started - the ~3-minute 51-hunk refusal is skipped, not paid.
            if not run_deploy_phase(deploy_words):
                undo("the new files could not all be written")
                return 1
        else:
            patch_start = clock()
            counter = _PatchCounter()
            patch_lines = []
            last_patch_event = [None]
            # S1: the patch phase can run for a long time before the first suite
            # finishes, so its own progress lines heartbeat the lock (bounded, not
            # one file write per printed line).
            last_heartbeat = [patch_start]

            def on_patch(line: str) -> None:
                patch_lines.append(line)
                say(line)
                counter.feed(line)
                if (lock_file is not None
                        and clock() - last_heartbeat[0] >= LOCK_PATCH_HEARTBEAT_SECONDS):
                    refresh_lock(path=lock_file, now=clock())
                    last_heartbeat[0] = clock()
                patch_estimate = (attempt_timings.get("patch_seconds")
                                  or PLACEHOLDER_PATCH_SECONDS)
                remaining = None
                if counter.total:
                    done = min(counter.done, counter.total)
                    remaining = max(0.0, patch_estimate * (counter.total - done) / counter.total)
                key = (counter.phase, counter.done, counter.total, counter.failed)
                if key == last_patch_event[0]:
                    return                     # nothing new to say
                last_patch_event[0] = key
                emit_progress(
                    "patching", done=counter.done, total=counter.total,
                    failed=counter.failed,
                    etaSeconds=None if remaining is None else int(round(remaining)),
                    measured=attempt_timings.get("patch_seconds") is not None,
                    fraction=phase_fraction("patching", patch_share=bar_share,
                                            patch_done=counter.done,
                                            patch_total=counter.total),
                )

            exit_code = _call(run, patcher_command(repo, backend), repo, on_patch)
            patch_seconds = max(0.0, clock() - patch_start)
            if lock_file is not None:
                # The patch phase can be minutes long; put a fresh heartbeat down
                # before the suite phase so a slow patch never looks abandoned.
                refresh_lock(path=lock_file, now=clock())
            verdict = patcher_result(exit_code, patch_lines)
            if not verdict["ok"]:
                refusal = patch_refusal(patch_lines)
                if refusal["refused"]:
                    # ---- 1b. the deploy route (measured fallback) ----------
                    # The patch stack refused to APPLY and changed nothing.
                    # `patch_refusal` says why only THAT shape switches; here
                    # the same update continues with the deploy tool's own
                    # `--apply`, whose refusal (if it makes one) is reported
                    # verbatim and claims nothing. A deploy-managed install
                    # never reaches this branch: ruling 5.5 detects it up front
                    # and skips the refusal entirely.
                    route = "deploy"
                    if not run_deploy_phase(refusal_route_words(refusal)):
                        undo("the new files could not all be written")
                        return 1
                else:
                    # Any other refusal keeps today's behaviour exactly: put
                    # back what the run touched, claim nothing.
                    came_back = None
                    if verdict["half_updated"] or verdict["touched_nothing"]:
                        came_back = restore_backup(backend)
                        if came_back.get("ok"):
                            say(f"The patch program did not finish; "
                                f"{came_back['restored']} file(s) were put back from "
                                f"{came_back['folders'][0] if came_back['folders'] else 'the backup'}.")
                    emit_progress("done", verdict="problems", fallback=fell_back,
                                  note="the patch program did not finish; nothing is "
                                       "claimed as updated",
                                  restored=bool(came_back and came_back.get("ok")),
                                  fraction=None)
                    say("")
                    say("DONE WITH PROBLEMS - do not trust this update yet")
                    return 1

        # THE FILE HALF HAS CARRIED: every route that reaches this line either
        # ran the deploy tool to a PASS or had the patch stack apply cleanly.
        # A route that returned 1 above never reaches it (ruling Q1's
        # "restart only after the file half succeeded" is this one marker).
        outcome["carried"] = True
        if route == "deploy" and not beside_done:
            made = undo_lib.note_new_backups(backend, record)
            keep_repaired(backend, record, repaired)
            changed, problems_found = undo_lib.changed_files(backend, record)
            undo_lib.seal(backend, record)
            if not full_proof:
                unknown = "; ".join(problems_found)
                if (not unknown and not made and not record.get("backups")
                        and not _deploy_wrote_nothing(deployed)):
                    unknown = "the update left no list of what it wrote"
                chosen = choose_checks(repo, changed, unknown)
                for line in checks_lib.report_lines(chosen, changed):
                    say(line)
                proof_plan = bounded_proof_plan(repo, backend, chosen)
                if (defer and target_commit
                        and not undo_lib.undo_on_failed_check(backend)):
                    proof_plan, later_names = split_later(proof_plan)
                    if later_names:
                        say("CHECKS: these run after Atlas is back: "
                            + ", ".join(later_names) + ".")

        # ---- 2. verify the live files -----------------------------------
        emit_progress("verifying", measured=measured_now,
                      fraction=phase_fraction("verifying", patch_share=bar_share))
        problems = verify_live_files(repo, backend)
        if problems and route == "deploy":
            # The deploy route compared and wrote these bytes itself, so a
            # mismatch now is not a half-applied patch to restore - it is the
            # honest failure it looks like, and it is never claimed as updated.
            emit_progress("done", verdict="problems", fallback=fell_back,
                          note="the deploy route finished, but the live files do not "
                               "match this repository: "
                               + ", ".join(p["file"] for p in problems[:8]),
                          fraction=None)
            say("")
            say(ROUTE_PREFIX + f"{deploy_words}; the deploy route finished, but the "
                "live backend files still do not match this repository: "
                + ", ".join(p["file"] for p in problems[:8]))
            say("DONE WITH PROBLEMS - do not trust this update yet")
            undo("the new files on disk did not match the release")
            return 1
        if problems and attempt_mode != "safe":
            fell_back = True
            pass_label = "second pass (safe mode)"
            restore = restore_backup(backend)
            pass_max[0] = 0.0             # a visible new pass may start at zero
            emit_progress("fallback", reason="live_file_mismatch",
                          note=_fallback_words(restore),
                          files=[p["file"] for p in problems[:8]],
                          fraction=0.0)
            say(_fallback_words(restore))
            attempt_mode = "safe"
            continue
        if problems:
            emit_progress("done", verdict="problems", fallback=fell_back,
                          note="the live backend files do not match this repository: "
                               + ", ".join(p["file"] for p in problems[:8]),
                          fraction=None)
            say("")
            say("DONE WITH PROBLEMS - do not trust this update yet")
            return 1

        # ---- 2b. the release's own look spec ----------------------------
        # THE SPEC BELONGS TO THE RELEASE, NOT TO THE PROOF (measured
        # 2026-11-21). On the owner's PC the automatic finish's deploy route
        # wrote VERSION 0.2.488 and SOURCE-COMMIT d7003442e at 11:08:54Z, then
        # started the proof suites, which legitimately ran ~57+ minutes against
        # the live folder. The desktop's one-hour wall clock ended the run at
        # 12:08:54Z, before this step ever ran, so the owner was left with a
        # successful file half and the OLD look spec - every start still said
        # "the look spec DISAGREES". The file half is proved by the deploy's own
        # bytes+markers check and by `verify_live_files` above; once that has
        # passed, the spec is delivered HERE, before the suites. A suite that
        # fails, is skipped, or is ended by a bound can no longer take the
        # delivery away. Its `BESIDE:` line is the audit; it can never fail the
        # update, and it never claims the proof.
        if not beside_done:
            undo_lib.keep_look_spec(backend, record)
            _release_file_step(beside_files, BESIDE_PREFIX, repo, backend,
                               previous_release, say)
            if record.get("backups"):
                undo_lib.seal_path(backend, record, undo_lib.LOOK_SPEC_NAME)
            # The two model servers' windows (2026-12-14): the owner's choice
            # reaches the logon tasks on EVERY update, so an install that was
            # set up before this release stops showing them too. Reported in
            # its own `MODEL WINDOWS:` line; it can never fail the update.
            _release_file_step(model_windows, MODEL_WINDOWS_PREFIX, repo, backend,
                               previous_release, say)
            beside_done = True

        # ---- 2c. the owner's everyday model lane ------------------------
        # THE SUITES RUN AGAINST THE LIVE FOLDER, AND ONE OF THEM LOADS A MODEL
        # ON THE OWNER'S EVERYDAY LANE AND DOES NOT PUT IT BACK (measured
        # 2026-11-21: lane 11436 was left on `jarvis-primary:latest` at 16,384
        # instead of `qwen3.5:9b` at 196,608, and the field battery's PRESETS row
        # failed). The lane is recorded HERE - before the proof suites - and put
        # back right after them, and the record is written to disk so the
        # desktop can restore it even when this tool is ended by its bound.
        lane_record = record_lane_state(backend)

        # ---- 3. the proof: the bounded subset (app) or the full sweep (dev)
        durations = {}
        suite_lines = []
        done_names = []
        bounded_result = None
        if full_proof:
            emit_progress("testing", done=0, total=len(names), failed=0, skipped=0,
                          weightDone=0.0, weightTotal=round(weight_total, 3),
                          etaSeconds=plan["eta_seconds"],
                          measured=measured_now,
                          fraction=phase_fraction("testing", patch_share=bar_share,
                                                  weight_done=0.0,
                                                  weight_total=weight_total))

            def on_suite(line: str) -> None:
                suite_lines.append(line)
                say(line)
                got = parse_suite_line(line)
                if got is not None:
                    name, seconds = got
                    durations[name] = seconds
                    done_names.append(name)
                    if lock_file is not None:
                        # THE HEARTBEAT: every finished suite says this update is
                        # still alive, so a 2-hour safe run never expires its own
                        # lock at minute 31 (the design's one crucial refinement).
                        refresh_lock(path=lock_file, now=clock())
                    weight_done[0] += weights.get(name, PLACEHOLDER_SUITE_SECONDS)
                    eta = live_eta(attempt_mode, names, attempt_timings, done_names,
                                   durations, requested=requested_workers)
                    emit_progress(
                        "testing", done=eta["done"], total=len(names),
                        failed=_failed_count(suite_lines),
                        weightDone=round(weight_done[0], 3),
                        weightTotal=round(weight_total, 3),
                        etaSeconds=eta["eta_seconds"],
                        etaLowSeconds=eta["eta_low_seconds"],
                        etaHighSeconds=eta["eta_high_seconds"],
                        measured=eta["measured"],
                        fraction=phase_fraction("testing", patch_share=bar_share,
                                                weight_done=weight_done[0],
                                                weight_total=weight_total))

            try:
                suites_exit = _call(run, suites_command(repo, workers, backend), repo, on_suite)
            finally:
                # EVERY ending of this tool's own run puts the lane back, including
                # a failed or unproven suite phase and the safe second pass. If this
                # process is ended before it can (the desktop's bound), the record
                # written above lets the desktop's --restore-lane do it.
                restore_lane_after_suites(backend, lane_record, say=say)
            result = suite_result(suites_exit, suite_lines)

        else:
            # THE APP PATH'S PROOF (ruling 5.1): the bounded subset, whose lines
            # are already the PROOF: Step ones this module prints. The bar's
            # fraction is completed checks out of the subset's own total, so it
            # can only reach 100% from the tool's own final verdict.
            pass_plan = proof_plan
            if first_pass is not None:
                # The files have not moved since the first pass, so what passed
                # still stands: only the checks that failed are run again.
                pass_plan = [check for check in proof_plan
                             if check["id"] in first_pass["failed"]]
            emit_progress(
                "testing", done=0, total=len(pass_plan), failed=0, skipped=0,
                weightDone=0.0, weightTotal=float(len(pass_plan)),
                fraction=phase_fraction("testing", patch_share=bar_share,
                                        weight_done=0.0,
                                        weight_total=float(len(pass_plan))))

            def on_bounded_progress(done_overall, total, rows) -> None:
                emit_progress(
                    "testing", done=done_overall, total=total,
                    failed=sum(1 for row in rows if not row["ok"]),
                    weightDone=float(done_overall),
                    weightTotal=float(total),
                    fraction=phase_fraction("testing", patch_share=bar_share,
                                            weight_done=float(done_overall),
                                            weight_total=float(total)))

            checks_began = time.monotonic()
            try:
                bounded_result = bounded_proof(
                    repo, backend, say=say, run=run, clock=clock,
                    on_progress=on_bounded_progress, plan=pass_plan,
                    workers=workers)
            finally:
                # EVERY ending of this tool's own run puts the lane back: the
                # live HUD this proof starts, and the checks, read the same
                # folder the proof suites did.
                restore_lane_after_suites(backend, lane_record, say=say)
            say(_time_line("checking the update", checks_began))
            if first_pass is not None:
                bounded_result = _merge_proof(first_pass, bounded_result)
            result = {
                "ok": bounded_result["ok"],
                "failed": not bounded_result["ok"],
                "failed_names": [row["id"] for row in bounded_result["checks"]
                                 if not row["ok"]],
                "skipped_suites": [],
                "visible_browser_suites": [],
                "ambiguous": False,
                "unproven": False,      # the bounded subset never claims the full check
                "summary": None,
            }
        extras_failed = []
        if (not result["ok"] and bounded_result is not None and attempt_mode == "safe"
                and all(row.get("on_fail") == "keep"
                        for row in bounded_result["checks"] if not row["ok"])):
            # Only change-picked extras failed, twice. They test a private copy
            # of the release's code, so the update is kept and said plainly.
            extras_failed = result["failed_names"]
            result = dict(result, ok=True, failed=False, unproven=True)
        # THE OWNER'S CHOICE for a failed check that is not a safety check:
        # keep the update and say so (the default), or undo it.
        failed_rows = [row for row in (bounded_result or {}).get("checks", [])
                       if not row["ok"]]
        safety = [row["id"] for row in failed_rows if row.get("on_fail") == "undo"]
        not_safety = [row["id"] for row in failed_rows if row.get("on_fail") != "undo"]
        if (not_safety and not safety and attempt_mode == "safe" and route == "deploy"
                and undo_lib.undo_on_failed_check(backend)):
            _remember_problem(backend, not_safety, deployed, target_commit,
                              undone=True, result=bounded_result)
            say("")
            say("DONE WITH PROBLEMS - do not trust this update yet")
            undo("a check failed, and you chose to undo updates when that happens: "
                 + ", ".join(not_safety[:3]))
            return 1
        if not result["ok"]:
            if attempt_mode != "safe":
                fell_back = True
                pass_label = "second pass (safe mode)"
                reason = ("worker_ambiguous" if result["ambiguous"]
                          else ("check_failed" if bounded_result is not None
                                else "suite_failed"))
                if route == "deploy":
                    # The deploy route's safe second opinion: the files are
                    # already proved to be this repository's own bytes, so a
                    # backup restore would UNDO the deploy; only the failed
                    # checks run again, one at a time.
                    first_pass = bounded_result
                    note = _deploy_safe_words()
                else:
                    restore = restore_backup(backend)
                    note = _fallback_words(restore)
                pass_max[0] = 0.0     # the safe pass is a new, labelled pass
                emit_progress("fallback", reason=reason,
                              note=note,
                              failed=len(result["failed_names"]),
                              files=result["failed_names"][:8],
                              fraction=0.0)
                say(note)
                attempt_mode = "safe"
                continue
            save_timings(path, mode=attempt_mode, patch_seconds=patch_seconds, durations=durations)
            emit_progress("done", verdict="problems", fallback=fell_back,
                          failed=len(result["failed_names"]),
                          ambiguous=result["ambiguous"],
                          note="the safe pass did not prove this update either",
                          fraction=None)
            say("")
            if route == "deploy":
                say(ROUTE_PREFIX + f"{deploy_words}; the deploy route carried the "
                    "files, but the checks did not prove the update, so the two "
                    "halves are not claimed to match.")
            say("DONE WITH PROBLEMS - do not trust this update yet")
            bad = safety
            _remember_problem(backend, safety or not_safety or result["failed_names"],
                              deployed, target_commit,
                              undone=route == "deploy" and bool(bad or bounded_result is None),
                              result=bounded_result)
            if route == "deploy" and (bad or bounded_result is None):
                undo("a required check failed: "
                     + ", ".join(bad or result["failed_names"][:3] or ["the check run"]))
            else:
                record["state"] = undo_lib.KEPT
                undo_lib.write_record(backend, record)
                if later_names:           # kept, so the extra checks are still owed
                    outcome["later"] = {"suites": later_names,
                                        "commit": target_commit,
                                        "version": str(deployed.get("version") or "")}
            return 1

        # ---- it proved itself -------------------------------------------
        save_timings(path, mode=attempt_mode, patch_seconds=patch_seconds, durations=durations)
        unproven = result["unproven"]
        fallback_note = ("The quick check hit a problem, so it was re-run the safe "
                         "way; this result is that safe pass." if fell_back else None)
        emit_progress("done", verdict="unproven" if unproven else "ok",
                      fallback=fell_back, note=fallback_note,
                      measured=(bool(durations) if full_proof else None),
                      fraction=1.0)
        say("")
        if fell_back:
            say("The quick check hit a problem, so it was re-run the safe way, and "
                "this result is that safe pass.")
        if extras_failed:
            say("DONE - kept, but NOT fully proven: these extra checks failed: "
                + ", ".join(extras_failed[:8]))
        elif unproven:
            say("DONE - no problems, but NOT fully proven (see below)")
            if result["skipped_suites"]:
                # TWO REASONS, SAID SEPARATELY (2026-10-26). A suite skipped
                # because it would open a real, VISIBLE browser window is not a
                # suite waiting for a file the owner's PC does not have - the
                # old single sentence said that about all four and was false.
                skipped = result["skipped_suites"]
                visible = [n for n in skipped
                           if n in result.get("visible_browser_suites", ())]
                others = [n for n in skipped if n not in visible]
                if visible:
                    say(f"  note: {len(visible)} suite(s) open a real, VISIBLE browser "
                        f"window on this screen and were skipped: "
                        + ", ".join(visible[:5])
                        + f". Set {VISIBLE_BROWSER_ENV}=1 to run them.")
                if others:
                    say(f"  note: {len(others)} suite(s) need files that live only on "
                        "the owner's PC and were skipped: "
                        + ", ".join(others[:5]))
            say("  note: The checks were not all run to the end, so this update is "
                "applied but NOT proven.")
        else:
            if bounded_result is not None:
                # THE BOUNDED ENDING SAYS EXACTLY WHAT RAN (ruling 5.1). It is a
                # claim about the subset - never "the full check passed" - and
                # it names the developer flag that would run the full sweep. The
                # desktop's `read_verdict` still reads "patched and proven" from
                # the line (the bounded pass IS the app path's proof), so "both
                # or neither" is untouched, while a person reading it is told
                # the truth in the same breath.
                say("ALL DONE - the backend is patched and proven by the bounded "
                    f"checks ({bounded_result['passed']} of "
                    f"{bounded_result['total']}): a subset, not the full suite.")
                if later_names:
                    say(f"  note: {len(later_names)} more check(s) picked for this "
                        "update run after Atlas is back. A failure shows a notice, "
                        "and in Settings under Updates.")
                if bounded_result.get("skipped"):
                    say(f"  note: {bounded_result['skipped']} check(s) inside those "
                        "suites were skipped for this PC and are NOT counted as "
                        "proven - each line above says why.")
                say("  The bounded checks were: " + ", ".join(
                    BOUNDED_PROOF_PHASES[i]["name"]
                    for i in range(len(BOUNDED_PROOF_PHASES)))
                    + ". The full sweep is a developer run only: --full-proof.")
            else:
                say("ALL DONE - the backend is patched and proven")
            # The proof is in: NOW the release's new tool defaults reach the
            # owner's own config. (The look spec went EARLIER - step 2b, with the
            # file half - because its delivery is content, not proof.) The line
            # is reported verbatim - the desktop shows it on the card - and the
            # step can never fail the update.
            _release_file_step(tool_defaults, TOOL_DEFAULTS_PREFIX, repo, backend,
                               previous_release, say)
        if route == "deploy":
            # The card's audit of WHICH route ran and WHY, printed LAST so it is
            # inside the desktop's own tail window (`backend_update::route_lines`)
            # and shown verbatim. A deploy-route update is never reported in the
            # patch route's clothes: the evidence that chose it (or the refusal
            # that switched to it) is named, and so are the bytes and marker the
            # deploy actually proved.
            say("")
            if extras_failed:
                proof = ("but these extra checks failed, so it is not fully proven: "
                         + ", ".join(extras_failed[:8]))
            elif bounded_result is not None:
                proof = bounded_proof_phrase(bounded_result)
            elif not unproven:
                proof = "and the checks above are the proof"
            else:
                proof = "but the checks did not prove the whole update"
            say(ROUTE_PREFIX + f"{deploy_words}; the deploy route carried the update - "
                f"the live backend now holds this repository's bytes at commit "
                f"{str(deployed.get('ref') or '')[:12]} and VERSION "
                f"{deployed.get('version') or '(not read)'}, {proof}.")
        if record.get("backups"):
            record["state"] = undo_lib.AWAITING_START
        else:
            record["state"] = undo_lib.KEPT
        record["undone_commit"] = ""
        undo_lib.write_record(backend, record)
        if extras_failed:
            _remember_problem(backend, not_safety, deployed, target_commit,
                              undone=False, result=bounded_result)
        else:
            undo_lib.clear_problem(backend)
        drop_later(backend)                  # an older update's result is stale
        prune_old_backups(backend, say=say)
        if later_names:
            outcome["later"] = {"suites": later_names, "commit": target_commit,
                                "version": str(deployed.get("version") or "")}
        return 0


def _remember_problem(backend, checks, deployed, commit, *, undone, result) -> None:
    """Keep what failed, so the apps can explain it and a fix can be spotted."""
    lines = [f"{row.get('id')}: {row.get('detail')}" for row in
             ((result or {}).get("checks") or []) if not row.get("ok", True)]
    undo_lib.write_problem(backend, [str(c) for c in checks],
                           version=str((deployed or {}).get("version") or ""),
                           commit=commit or str((deployed or {}).get("ref") or ""),
                           undone=undone, lines=lines)


def check_fix(repo, backend, *, say=print, run=None, pin=None) -> int:
    """0 when the newest release passes the checks that failed last time.

    It runs those suites from a clean copy of that release and changes nothing.
    1 when they still fail, 2 when it cannot tell (nothing remembered, the same
    release, or a failed check that only an installed update can run).
    """
    problem = undo_lib._read_dict(Path(backend) / undo_lib.PROBLEM_REL)
    suites = [f"test_{name}.py" for name in problem.get("checks") or []]
    if not suites:
        say("CHECK FIX: nothing is remembered as failed.")
        return 2
    # SEALED CODE ONLY (2027-01-01 audit). This run has no card in front of it,
    # so it uses `managed=True` on every install: only the commit the signed
    # release record proves, never `origin/main` or this folder's own files.
    with (pin or deploy_source)(repo, say=say, managed=True) as source:
        tree = Path(source.get("tree") or repo)
        commit = str(source.get("commit") or "")
        if source.get("why"):
            say(f"CHECK FIX: nothing was run. {source['why']}")
            return 2
        if not commit or commit == problem.get("commit"):
            say("CHECK FIX: there is no newer release to look at.")
            return 2
        missing = [s for s in suites if not (tree / "backend" / s).is_file()]
        if missing:
            say("CHECK FIX: that check cannot be run before installing: "
                + ", ".join(missing))
            return 2
        for suite in suites:
            code = _call(run or _run, [sys.executable, "-B",
                                       str(tree / "backend" / "run_suites.py"), suite],
                         tree, say)
            if code != 0:
                say(f"CHECK FIX: {suite} still fails.")
                return 1
    say("CHECK FIX: the newest release passes what failed last time.")
    return 0


def _deploy_wrote_nothing(report: dict) -> bool:
    """True when the deploy tool itself said it had nothing to write."""
    return any("BACKUP: nothing to overwrite or add" in str(line)
               for line in (report or {}).get("lines") or [])


def prune_old_backups(backend, *, say=print) -> None:
    """After an update that worked: trim old backups, if the owner agreed to that.

    Without that yes nothing is deleted; the running backend asks for it with a
    card (jarvis_update.py).
    """
    if not undo_lib.trim_approved(backend):
        return
    got = undo_lib.trim_backups(backend, undo_lib.trim_plan(backend)["remove"])
    if got["deleted"]:
        say(f"BACKUPS: removed {len(got['deleted'])} old update backup folder(s), "
            f"kept the newest {got['kept']}.")
    if got["failed"]:
        say(f"BACKUPS: {len(got['failed'])} old backup folder(s) could not be removed.")


def _call(run, cmd, cwd, on_line):
    """Call the injected runner, turning its own crash into an ambiguous exit.

    A runner that raises is a worker crash; the caller treats an ambiguous
    result as a fallback trigger in a quick mode and as a failure in `safe`."""
    try:
        return run(cmd, cwd, on_line)
    except Exception as exc:               # noqa: BLE001 - never a crash
        on_line(f"the runner itself failed: {type(exc).__name__}: {exc}")
        return None


def _failed_count(lines) -> int:
    return sum(1 for line in lines if line.startswith("FAIL  "))


def _release_file_step(step, prefix, repo, backend, previous_release, say) -> None:
    """Run ONE of the release's own file steps; report it, never fail the update.

    The look spec is delivered once the FILE half is proved (step 2b, before the
    proof suites); the new tool defaults only after the whole update proved
    itself. Either step can fail to read or write, and then its own `BESIDE:` /
    `TOOL DEFAULTS:` line says exactly what failed - the backend update stands.
    A step that raises is reported in its own prefix rather than as a traceback,
    and never as a failed update.
    """
    try:
        step(repo, backend, previous_release, say=say)
    except Exception as exc:               # noqa: BLE001 - never fail a proven update
        say(prefix + "NOT DONE: the release's own files step failed "
            f"({type(exc).__name__}: {exc}); the backend update itself is unaffected")


# ---------------------------------------------------------------------------
#   The two model servers' windows (2026-12-14)
# ---------------------------------------------------------------------------
#
# THE OWNER'S WORDS: "two powershell windows always open when i restart my
# computer. i want this to not be visible". They are the two `Jarvis Ollama*`
# Windows logon tasks that run `start-lane.ps1` for the everyday lane (11436)
# and the coding lane (11435); Task Scheduler draws a console program's window
# in his session. `scripts/hide-lane-window.ps1` has been the fix since
# 2026-10-28, but only by hand - so every update now runs it, with `-Apply`
# (no window) unless the desktop's "Show the model servers' windows" switch is
# on, in which case `-Show`. The desktop passes that choice in the
# `JARVIS_MODEL_WINDOWS` variable ("hidden" or "shown"), never as an option:
# an older update tool refuses an option it does not know.
#
# WHAT IT TOUCHES: only the two `Jarvis Ollama*` tasks' action, through the
# script's own backup-first, read-back write. A lane that is running keeps
# running; the change shows at the next logon or the next lane restart. Off
# Windows (Linux lanes are systemd services with no window) it prints nothing.
# It never fails the update.

#: The prefix this step's lines carry, shown verbatim on the Updates card.
MODEL_WINDOWS_PREFIX = "MODEL WINDOWS: "
#: The variable the desktop sets on this tool's process (model_windows.rs).
MODEL_WINDOWS_ENV = "JARVIS_MODEL_WINDOWS"
#: The repository's own script, run from the pinned release's checkout.
HIDE_LANE_SCRIPT_REL = Path("scripts") / "hide-lane-window.ps1"
#: How long the script may take: it reads and writes two Task Scheduler tasks.
MODEL_WINDOWS_TIMEOUT_S = 120


def model_windows_choice(env=None) -> str:
    """"shown" only when the desktop said so; "hidden" otherwise (the default)."""
    env = os.environ if env is None else env
    value = str(env.get(MODEL_WINDOWS_ENV) or "").strip().lower()
    return "shown" if value == "shown" else "hidden"


def model_windows_command(script, choice: str, shell: str = "powershell") -> list:
    """The script's whole command line: one fixed switch, nothing else varies."""
    switch = "-Show" if choice == "shown" else "-Apply"
    return [shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", str(script), switch]


def _run_hidden(argv, timeout):
    """Run one program with no console window; (exit code, output text)."""
    flags = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW
    done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                          stdin=subprocess.DEVNULL, creationflags=flags,
                          encoding="utf-8", errors="replace")
    return done.returncode, (done.stdout or "") + (done.stderr or "")


def apply_model_windows(repo, backend, previous_release=None, *, say=print,
                        env=None, runner=None, on_windows=None) -> dict:
    """Bring the two model servers' logon tasks to the owner's choice.

    Returns {"done": bool, "choice": str, "why": str}. Prints at most two
    `MODEL WINDOWS:` lines: what was asked and what the script said it did.
    """
    on_windows = (os.name == "nt") if on_windows is None else on_windows
    choice = model_windows_choice(env)
    if not on_windows:
        return {"done": False, "choice": choice, "why": "not Windows"}
    script = Path(repo) / HIDE_LANE_SCRIPT_REL
    if not script.is_file():
        say(MODEL_WINDOWS_PREFIX + f"NOT DONE: this release has no {HIDE_LANE_SCRIPT_REL}, "
            "so the model servers' windows were left as they were.")
        return {"done": False, "choice": choice, "why": "no script"}
    shell = shutil.which("powershell") or shutil.which("powershell.exe") or "powershell"
    argv = model_windows_command(script, choice, shell)
    runner = runner or _run_hidden
    wanted = ("show their windows (the switch in Settings is on)" if choice == "shown"
              else "run with no window")
    try:
        code, text = runner(argv, MODEL_WINDOWS_TIMEOUT_S)
    except Exception as exc:               # noqa: BLE001 - never fail the update
        say(MODEL_WINDOWS_PREFIX + f"NOT DONE: the script could not be run "
            f"({type(exc).__name__}: {exc}); the model servers' windows were left as "
            "they were.")
        return {"done": False, "choice": choice, "why": "could not run"}
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
    last = lines[-1] if lines else "(the script printed nothing)"
    if code == 0:
        say(MODEL_WINDOWS_PREFIX + f"the model servers should {wanted}. {last}")
        return {"done": True, "choice": choice, "why": ""}
    say(MODEL_WINDOWS_PREFIX + f"NOT DONE (the script ended with {code}): {last} "
        "The backend update itself is unaffected.")
    return {"done": False, "choice": choice, "why": f"exit {code}"}


# ---------------------------------------------------------------------------
#   The release's NEW tool defaults, into the owner's own config
# ---------------------------------------------------------------------------
#
# WHY THIS EXISTS (measured 2026-11-21, off-peak). PM2 shipped its eight project
# tools ON in the published config (`jarvis-backend/jarvis-framework.toml`) and
# the deploy carried every module - but the owner's live
# `jarvis-framework.toml` still listed 29 tools and none of the eight, so
# `enabled_tools_for_turn()` was 29 and the model was never offered a project
# tool. `scripts/apply-patches.ps1` deliberately never overwrites that file (it
# holds the owner's vault path, bind address and every switch they chose), so a
# new release's defaults never reach an existing install by themselves.
#
# THE WRITE is `tools/enable_new_tools.py`'s. THIS is the choice of what to hand
# it, and the choice is the safety:
#   * it only ever names a tool this release NEWLY ships ON - shipped ON now and
#     NOT shipped ON at the desktop build the owner had before this update. A
#     tool the owner turned off was shipped at that baseline, so its absence from
#     the live list is the owner's decision and it is never named;
#   * a tool that is merely absent from the live list is NEVER added on that
#     evidence alone - that is how a deliberate OFF gets flipped back ON;
#   * anything it cannot read - the baseline commit is not in this clone, the
#     shipped config does not parse, the live config does not parse - is said out
#     loud and NOTHING is added. A missing baseline never becomes a silent
#     "nothing new": the line names which read failed;
#   * it never fails the backend update. The patch run has already proved
#     itself; this step is reported, not fatal, and a release without the tool
#     says exactly that.
#
# HONEST LIMIT, for the decisions fragment: shipped(now) - shipped(previous
# build) is empty for tools that shipped ON BEFORE the previous build. PM2's
# eight are exactly that, so their first delivery was one explicit `--add`
# migration by hand. The automatic rule covers FUTURE releases; it must never be
# "fixed" by adding every shipped tool that is absent from the live list.

#: The prefix every line of this step carries, so the desktop can show them
#: verbatim in the backend half's own sentence.
TOOL_DEFAULTS_PREFIX = "TOOL DEFAULTS: "
#: The explicit, auditable writer of the owner's config (its own suite:
#: backend/test_enable_new_tools.py). Gated by presence: it reaches this program
#: folder with a release, and an older folder without it says so and adds nothing.
NEW_TOOLS_TOOL_REL = Path("tools") / "enable_new_tools.py"
FRAMEWORK_NAME = "jarvis-framework.toml"


def _toml():
    """The standard library's TOML reader, or None on a Python too old for it."""
    try:
        import tomllib
    except ImportError:                    # pragma: no cover - Python < 3.11
        return None
    return tomllib


def framework_tool_defaults(text: str):
    """([tool names], "") from one `jarvis-framework.toml`'s [tools].enabled.

    `(None, why)` when it cannot be read as that document - never an empty list,
    because "no tools" and "could not read" are different answers.
    """
    tomllib = _toml()
    if tomllib is None:
        return None, "this Python cannot read TOML (tomllib is missing)"
    try:
        doc = tomllib.loads(text)
    except Exception as exc:               # noqa: BLE001 - any parse failure is a state
        return None, f"the TOML does not parse ({type(exc).__name__})"
    tools = doc.get("tools") if isinstance(doc, dict) else None
    if not isinstance(tools, dict):
        return None, "it has no [tools] table"
    names = tools.get("enabled")
    if not isinstance(names, list):
        return None, "its [tools] table has no enabled list"
    return [str(name) for name in names], ""


def framework_tool_defaults_in(path) -> "tuple":
    """[tool names] out of one config FILE, or (None, why)."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        return None, f"{path} could not be read ({type(exc).__name__})"
    return framework_tool_defaults(text)


def _git_show(repo, ref: str, path: str):
    """One file at one REF from the clone on this PC - read-only, no network."""
    argv = ["git", "-C", str(repo), "show", f"{ref}:{Path(path).as_posix()}"]
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=15)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"git could not be run ({type(exc).__name__}: {exc})"
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        tail = f" ({detail[-1]})" if detail else ""
        return None, f"git show of {ref} exited {proc.returncode}{tail}"
    return proc.stdout, ""


def new_tool_defaults(repo, backend, previous_release, *, git_show=_git_show) -> dict:
    """The release's NEW ON tools, and which of them the live config lacks.

    `ok` is False when any read failed; nothing may be added then and `why` says
    exactly which read failed. This function never writes and never guesses.
    """
    out = {"ok": False, "why": "", "shipped": [], "previous": [],
           "new": [], "to_add": []}
    shipped, why = framework_tool_defaults_in(Path(repo) / BASE_REL / FRAMEWORK_NAME)
    if shipped is None:
        out["why"] = f"this release's shipped tool defaults could not be read: {why}"
        return out
    out["shipped"] = shipped
    previous_release = str(previous_release or "").strip()
    if not previous_release:
        out["why"] = ("this desktop build does not record which commit it came from, "
                      "so the release before this update cannot be read")
        return out
    text, why = git_show(repo, previous_release,
                         f"{BASE_REL.as_posix()}/{FRAMEWORK_NAME}")
    if text is None:
        out["why"] = (f"the release before this update ({previous_release}) could not "
                      f"be read: {why}")
        return out
    previous, why = framework_tool_defaults(text)
    if previous is None:
        out["why"] = (f"the shipped tool defaults at the previous build "
                      f"({previous_release}) could not be read: {why}")
        return out
    out["previous"] = previous
    out["new"] = [name for name in shipped if name not in set(previous)]
    live, why = framework_tool_defaults_in(Path(backend) / FRAMEWORK_NAME)
    if live is None:
        out["why"] = f"the owner's config could not be read: {why}"
        return out
    out["to_add"] = [name for name in out["new"] if name not in set(live)]
    out["ok"] = True
    return out


def enable_new_tool_defaults(repo, backend, previous_release, *, say=print,
                             run=_run, git_show=_git_show) -> dict:
    """One explicit, audited step: the release's new ON tools reach the config.

    Prints every decision and the writer's own lines under
    [`TOOL_DEFAULTS_PREFIX`], so the update's log and the desktop's card can say
    what happened verbatim. Returns a dict for tests; NEVER raises and NEVER
    changes the backend update's own verdict - a failed step here is reported in
    words, not turned into a failed update.
    """
    def tell(line: str) -> None:
        say(TOOL_DEFAULTS_PREFIX + line)

    shipped_path = Path(repo) / BASE_REL / FRAMEWORK_NAME
    tell(f"this release's shipped tool defaults: {shipped_path}")
    plan = new_tool_defaults(repo, backend, previous_release, git_show=git_show)
    if not plan["ok"]:
        tell("NOT ADDED: " + plan["why"] + ". No tool defaults were added; the "
             "backend update itself is unaffected.")
        return {"ok": False, "added": [], "invoked": False, "why": plan["why"]}
    tell(f"baseline: the shipped tool defaults at {str(previous_release).strip()} "
         "(the desktop build before this update)")
    if not plan["new"]:
        tell("this release ships no tool that the release before this update did "
             "not already ship on, so there is nothing new from defaults")
    else:
        tell("this release newly ships these tools on: " + ", ".join(plan["new"]))
    if not plan["to_add"]:
        tell("nothing to add: the owner's config already lists every tool this "
             "release newly ships")
        return {"ok": True, "added": [], "invoked": False}
    utility = Path(repo) / NEW_TOOLS_TOOL_REL
    if not utility.is_file():
        tell("NOT ADDED: the config step is not in this release (no "
             f"{NEW_TOOLS_TOOL_REL.as_posix()}), so these new tools were NOT "
             "enabled: " + ", ".join(plan["to_add"]))
        return {"ok": False, "added": [], "invoked": False,
                "why": "the config step is not in this release"}
    tell("adding " + ", ".join(plan["to_add"]) + " through "
         f"{NEW_TOOLS_TOOL_REL.as_posix()} (it backs the file up first)")

    def on_line(line: str) -> None:
        tell(line)

    code = _call(run, [sys.executable, "-B", str(utility),
                       "--backend", str(backend),
                       "--add", ",".join(plan["to_add"]), "--apply"],
                 Path(repo), on_line)
    if code != 0:
        tell(f"NOT ADDED: {NEW_TOOLS_TOOL_REL.as_posix()} exited {code!r}, so the "
             "owner's config was NOT changed by this step; the backend update "
             "itself is unaffected")
        return {"ok": False, "added": [], "invoked": True,
                "why": f"the config step exited {code!r}"}
    live, why = framework_tool_defaults_in(Path(backend) / FRAMEWORK_NAME)
    missing = [name for name in plan["to_add"]
               if live is None or name not in set(live)]
    if missing:
        tell("NOT ADDED: the tool reported success but these names are still not "
             "in the owner's config: " + ", ".join(missing)
             + (f" ({why})" if why else ""))
        return {"ok": False, "added": [], "invoked": True,
                "why": "the names could not be read back"}
    tell("added and read back: " + ", ".join(plan["to_add"]))
    return {"ok": True, "added": list(plan["to_add"]), "invoked": True}


# ---------------------------------------------------------------------------
#   The release's look spec, delivered to the live backend folder
# ---------------------------------------------------------------------------
#
# WHY THIS EXISTS (measured 2026-11-21, off-peak, the owner's own startup log):
# every start warned
#
#     visual spec: the look spec DISAGREES with the server's copy
#                  (server sha256: 6b2b38d2291a...)
#
# because the desktop release bundles `jarvis-desktop/src/jarvis-visual-spec.json`
# (73,121 bytes, sha 7af57c8e...) while the live backend folder served the OLD
# copy (61,301 bytes, sha 667c4802..., dated 2026-09-13). Nothing carried the
# release's copy into the live folder - `scripts/apply-patches.ps1` copies
# modules, not the desktop's spec, and the deploy's beside-file list did not
# include it either. So the warning was permanent until somebody copied it by
# hand. It is the same gap as the tool defaults: "both halves updated" must mean
# everything the half NEEDS, not just its code.
#
# WHAT IT DOES, and what it refuses to do:
#   * reads the shipped copy from the tree this update is applying
#     (`<repo>/jarvis-desktop/src/jarvis-visual-spec.json`) and the live copy
#     (`<backend>/jarvis-visual-spec.json` - the third place `_visual_spec()`
#     looks on this PC, and the one this folder owns);
#   * the comparison is STRUCTURAL, the same one the desktop's `spec_drift.rs`
#     makes: two files that differ only in whitespace or key order already agree,
#     and are reported unchanged rather than rewritten;
#   * a real difference is written ATOMICALLY, with a timestamped copy of the old
#     file kept beside it, and read back; every failure restores the old bytes;
#   * if the shipped copy cannot be read or is not JSON, if the live copy exists
#     but cannot be read, or the write fails - it says exactly which and writes
#     nothing. It never guesses a spec, and it can never fail the backend update.

#: The release's own copy: the file the desktop client bundles.
VISUAL_SPEC_REL = Path("jarvis-desktop") / "src" / "jarvis-visual-spec.json"
#: The same file in the live backend folder - a place `jarvis_hud._visual_spec`
#: reads, served at `GET /api/visual-spec`.
VISUAL_SPEC_NAME = "jarvis-visual-spec.json"
#: The report prefix, so the desktop shows these lines verbatim (the deploy
#: tool's own word for a file carried beside the modules).
BESIDE_PREFIX = "BESIDE: "


def _json_structure(raw: bytes):
    """(parsed, why) - the desktop's own comparison, so formatting cannot lie."""
    try:
        return json.loads(raw.decode("utf-8")), ""
    except (UnicodeDecodeError, ValueError) as exc:
        return None, f"not readable JSON ({type(exc).__name__})"


def deliver_visual_spec(repo, backend, previous_release=None, *, say=print) -> dict:
    """Carry the release's look spec into the live backend folder.

    `previous_release` is accepted only so this step and
    `enable_new_tool_defaults` share one call shape; the spec is the one the
    tree this update is applying ships, and the baseline plays no part in it.

    Prints one `BESIDE:` line for the outcome (unchanged / wrote + backup / NOT
    delivered + the exact read that failed) and never raises; returns a dict for
    tests. The write is atomic and read back, and the old file is kept beside it.
    """
    def tell(line: str) -> None:
        say(BESIDE_PREFIX + line)

    shipped_path = Path(repo) / VISUAL_SPEC_REL
    live_path = Path(backend) / VISUAL_SPEC_NAME
    try:
        shipped = shipped_path.read_bytes()
    except OSError as exc:
        tell(f"{VISUAL_SPEC_NAME} NOT delivered: the release's copy could not be "
             f"read at {shipped_path} ({type(exc).__name__}); nothing was written")
        return {"ok": False, "wrote": False, "why": "the release's copy is unreadable"}
    shipped_doc, why = _json_structure(shipped)
    if shipped_doc is None:
        tell(f"{VISUAL_SPEC_NAME} NOT delivered: the release's copy at "
             f"{shipped_path} is {why}; nothing was written")
        return {"ok": False, "wrote": False, "why": "the release's copy is not JSON"}
    try:
        live = live_path.read_bytes()
    except FileNotFoundError:
        live = None
    except OSError as exc:
        tell(f"{VISUAL_SPEC_NAME} NOT delivered: the live copy at {live_path} "
             f"could not be read ({type(exc).__name__}); nothing was written")
        return {"ok": False, "wrote": False, "why": "the live copy is unreadable"}
    if live is not None:
        if live == shipped:
            tell(f"{VISUAL_SPEC_NAME} unchanged: the live copy already is this "
                 "release's copy")
            return {"ok": True, "wrote": False}
        live_doc, _why = _json_structure(live)
        if live_doc is not None and live_doc == shipped_doc:
            tell(f"{VISUAL_SPEC_NAME} unchanged: the live copy is the same look "
                 "spec (only formatting differs)")
            return {"ok": True, "wrote": False}
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = live_path.with_name(f"{live_path.name}.before-visual-spec-{stamp}")
    if live is not None:
        try:
            shutil.copy2(live_path, backup)
        except OSError as exc:
            tell(f"{VISUAL_SPEC_NAME} NOT delivered: its copy could not be backed "
                 f"up beside the live file ({type(exc).__name__}); nothing was written")
            return {"ok": False, "wrote": False, "why": "the backup could not be made"}
    temporary = live_path.with_name(f"{live_path.name}.tmp-{os.getpid()}")
    try:
        temporary.write_bytes(shipped)
        os.replace(temporary, live_path)
    except OSError as exc:
        try:
            temporary.unlink()
        except OSError:
            pass
        if live is not None:
            try:
                shutil.copy2(backup, live_path)
            except OSError:
                pass
        put_back = ("the old copy was put back" if live is not None
                    else "there was no old copy to put back")
        tell(f"{VISUAL_SPEC_NAME} NOT delivered: the live file could not be "
             f"written ({type(exc).__name__}); {put_back}")
        return {"ok": False, "wrote": False, "why": "the live file could not be written"}
    try:
        written = live_path.read_bytes()
    except OSError:
        written = b""
    if written != shipped:
        if live is not None:
            try:
                shutil.copy2(backup, live_path)
            except OSError:
                pass
        put_back = ("the old copy was put back" if live is not None
                    else "there was no old copy to put back")
        tell(f"{VISUAL_SPEC_NAME} NOT delivered: the write could not be read back "
             f"as this release's copy; {put_back}")
        return {"ok": False, "wrote": False, "why": "the write did not read back"}
    old = "absent" if live is None else f"{len(live)} bytes"
    tell(f"{VISUAL_SPEC_NAME} wrote {len(shipped)} bytes (was {old}); "
         f"backup at {backup.name if live is not None else 'none - there was no old file'}")
    return {"ok": True, "wrote": True, "backup": str(backup) if live is not None else None}


def _minutes(seconds: int) -> str:
    seconds = max(0, int(seconds))
    if seconds < 90:
        return f"{seconds} second(s)"
    return f"{max(1, int(round(seconds / 60.0)))} minute(s)"


# ---------------------------------------------------------------------------
#   The clean restart after a successful update (the owner's ruling Q1,
#   2026-11-28)
# ---------------------------------------------------------------------------
#
# WHY THIS EXISTS (DEF-112, measured 2026-11-27 ON THIS PC). A CLI deploy wrote
# the new files and exited 0, but the process already serving them kept
# executing the OLD modules from memory: the desktop supervisor only restarts
# the backend when the process EXITS. The owner read a successful update and
# then used yesterday's code. The ruling: the deploy tool must cleanly restart
# the backend by default, and must not exit 0 into a silent outage.
#
# THE RULING'S LITERAL HEALTH FIELD HAD TO BE READ CAREFULLY. It says "poll
# GET /api/status for up to 15 s until `jarvis: true`". On this PC `jarvis` is
# `_reachable("http://127.0.0.1:8000/health")` - an OPTIONAL upstream - and it
# is FALSE on a completely healthy backend (measured 2026-11-28 19:56-20:25 PT:
# `jarvis: false, models: []` while /api/version answered 200 and chat answered
# a real question in 33.8 s; `models: []` only means no model is loaded). A
# literal poll of that field would make every successful deploy on this PC
# report failure. The INTENT is "never exit 0 into a silent outage", and the
# proof that matches it here is: the HUD answers `GET /api/version` 200 from a
# DIFFERENT pid than the one that was serving before the restart.
#
# WHAT IT IS NOT. It never kills a process, never starts one, never retries a
# failed update, and never approves anything. It asks the documented clean
# route (`POST /api/shutdown`, the supervisor protocol) and then PROVES the
# supervisor started a new process. If that does not happen within the window
# it exits NON-ZERO with one plain sentence naming what to do - it never claims
# a restart it did not see. A backend that was not running before the update had
# nothing to restart: that case is reported and is not a failure of the update.
#
# THE RULING'S 15 s IS NOW TWO MEASUREMENTS BEHIND, AND THE WINDOW IS 180 s.
# The ruling said "poll ... for up to 15 s" (2026-11-28, Q1). Then this PC
# measured its own supervisor, three times, every one above 15 s:
#   * 26.6 s  - a manual stop/restart, end to end;
#   * about 60 s - deploy f (2026-11-29 01:00-01:01 PT, main d48754faa): the 15 s
#     window expired with pid 33912 still serving and a new pid 8616 appeared at
#     01:02:01 (the file half had PASSED 9 of 9);
#   * about 100 s - deploy g (2026-11-29 01:58-02:00 PT, main 0746ed743): the
#     90 s window expired with NOTHING listening on the HUD port, and the new
#     HUD (pid 32856) started at 02:00:31 (the file half had PASSED 9 of 9 again).
# The watchdog interval is evidently about 60 s plus the HUD's own start, so 90 s
# was still marginal. A window must be ABOVE every measured latency with room to
# spare or every successful deploy reports "do not trust this update yet": the
# window is therefore 180 s - nearly twice the worst measured start - still
# bounded, and every successful line reports the observed wait. This comment is
# the record; the tests pin the bound, that the measured ~100 s start fits, and
# that a real non-restart still fails.
#
# AND THE WINDOW WAS STILL NOT THE BLOCKER - THE TOOL'S OWN UPDATE LOCK WAS
# (measured root cause, deploy h, 2026-11-29 03:26-03:33 PT, main aef78156d).
# With the 180 s window the tool waited the whole window and reported "nothing
# is listening on the HUD port", exited 1, and the HUD came back as pid 12348 at
# 03:33:16 - THREE SECONDS AFTER the tool exited. The desktop supervisor's
# watchdog refuses to start a backend while a VALID UPDATE LOCK is held
# (`jarvis-desktop/src-tauri/src/backend_update.rs`'s `held_update_lock`, read
# by `sidecar.rs`'s watchdog), and this tool holds that lock for the whole run -
# so polling for a new process under it could never succeed. `update()` now
# RELEASES the lock (the one it acquired; never anyone else's) BEFORE the
# restart wait begins: nothing after that point needs it, the heartbeat only ran
# inside `_update_locked` (already finished), and nothing re-acquires it. A
# release that fails is reported honestly and is a non-zero outcome - never a
# fake success.
RESTART_SECONDS = 180.0
RESTART_POLL_SECONDS = 0.5
HUD_PORT_ENV = "JARVIS_HUD_PORT"
HUD_PORT_DEFAULT = 4719


def hud_port(environ=None) -> int:
    """The port the HUD listens on (`JARVIS_HUD_PORT`, else 4719)."""
    raw = (environ or os.environ).get(HUD_PORT_ENV)
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return HUD_PORT_DEFAULT
    return value if value > 0 else HUD_PORT_DEFAULT


def _parse_netstat_listening(text: str, port: int) -> "int | None":
    """The pid LISTENING on `port` in `netstat -ano` output, or None.

    Windows' own text, parsed as the table it is: the local address ends in
    `:<port>` and the state column reads LISTENING. Split on whitespace, never
    on fixed columns, so the IPv4/IPv6 rows and any spacing agree.
    """
    wanted = ":" + str(int(port))
    for line in str(text or "").splitlines():
        parts = line.split()
        if len(parts) < 5 or parts[0].upper() != "TCP":
            continue
        if not parts[1].endswith(wanted):
            continue
        if parts[3].upper() != "LISTENING":
            continue
        try:
            return int(parts[4])
        except (TypeError, ValueError):
            continue
    return None


def hud_listening(port: int, *, popen=subprocess.run) -> dict:
    """{"listening", "pid", "why"} for the HUD's port, read-only.

    `netstat -ano` is the dependency-free Windows answer; anywhere else this
    says it cannot read the table rather than guessing. Tests replace this
    whole function through `restart_after_deploy`'s `listening` seam.
    """
    if os.name != "nt":
        return {"listening": False, "pid": None,
                "why": f"the process table can be read only on Windows ({os.name})"}
    try:
        done = popen(["netstat", "-ano"], capture_output=True, text=True,
                     timeout=10)
    except Exception as exc:                  # noqa: BLE001 - never a crash
        return {"listening": False, "pid": None,
                "why": f"netstat could not be run ({type(exc).__name__})"}
    pid = _parse_netstat_listening(getattr(done, "stdout", "") or "", port)
    if pid is None:
        return {"listening": False, "pid": None,
                "why": f"nothing is listening on 127.0.0.1:{port}"}
    return {"listening": True, "pid": pid, "why": ""}


def _hud_http(url: str, *, token: "str | None" = None, method: str = "GET",
              timeout: float = 5.0) -> "tuple[int | None, str, str]":
    """One token-carrying LOOPBACK request. (status|None, body, error sentence).

    No proxy is used for a loopback address (urllib honours the system proxy on
    Windows, which has made a loopback probe answer for the wrong thing), the
    token is never printed, and a refusal is a status, never an exception.
    """
    headers = {"X-Jarvis-Client": "hud", "Content-Type": "application/json"}
    if token:
        headers["X-Jarvis-Token"] = token
    data = b"{}" if method.upper() == "POST" else None
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method=method.upper())
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as reply:
            return reply.status, reply.read(4096).decode("utf-8", "replace"), ""
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(4096).decode("utf-8", "replace")
        except Exception:                     # noqa: BLE001
            body = ""
        return int(exc.code), body, ""
    except Exception as exc:                  # noqa: BLE001 - not answering is the answer
        return None, "", f"{type(exc).__name__}: {exc}"


class _TokenArgs:
    """The tiny shape `check_live_awareness_sanity.token_candidates` reads."""

    def __init__(self, backend_path):
        self.backend_path = backend_path


def hud_token_candidates(backend) -> list:
    """(source, token) candidates for the LIVE HUD, in the documented order.

    READ-ONLY and never printed. The environment first (the desktop hands the
    backend its own token), then the repo's own awareness-gate discovery, which
    reads Credential Manager and the config files exactly as the phone and the
    HUD do. That module is imported lazily and optionally: a checkout without
    it still gets the environment route and says which sources it could read.
    """
    out = []
    env = (os.environ.get("HUD_TOKEN") or os.environ.get("JARVIS_HUD_TOKEN")
           or "").strip()
    if env:
        out.append(("environment HUD_TOKEN", env))
    try:
        import check_live_awareness_sanity as gate   # noqa: PLC0415 - optional
    except Exception:                                # noqa: BLE001 - optional
        gate = None
    if gate is not None:
        try:
            for source, value in gate.token_candidates(_TokenArgs(str(backend))):
                if value and all(value != seen for _s, seen in out):
                    out.append((source, value))
        except Exception:                            # noqa: BLE001 - optional
            pass
    return out


def hud_token_for(base: str, backend, *, http=None) -> "tuple[str | None, str]":
    """(token or None, where it came from). PROVED by `GET /api/version` 200.

    A token that a stale Credential Manager entry still holds is rejected by
    the HUD, so the candidate is only used once the HUD itself answered with
    it; a token the HUD never asked for (loopback with none configured) is
    reported as "no token needed" rather than being presented.
    """
    http = http or _hud_http
    code, _body, _err = http(base + "/api/version", token=None)
    if code == 200:
        return None, "no token needed on loopback"
    tried = []
    for source, value in hud_token_candidates(backend):
        code, _body, _err = http(base + "/api/version", token=value)
        if code == 200:
            return value, source
        tried.append(f"{source} was rejected ({code if code is not None else 'no answer'})")
    return None, ("; ".join(tried) or "no token is configured for this backend")


def restart_after_deploy(backend, *, say=print, port=None, listening=None,
                         http=None, token_finder=None, sleep=time.sleep,
                         clock=time.monotonic,
                         seconds: float = RESTART_SECONDS) -> int:
    """Restart the supervised backend after an update, and PROVE it happened.

    0 only when: nothing was listening before the update (nothing to restart -
    the words say the files land on the next start), or a DIFFERENT process is
    serving `GET /api/version` 200 inside `seconds` of the clean stop, or a
    final look taken immediately after that window finds such a process (then
    the words say the restart was LATE and by how long, and the exit is still 0
    only because the new process was verified). Every other outcome is 1 with
    one plain sentence naming what to do; no outcome claims a restart that was
    not seen, and this function never raises.

    THE WINDOW IS THE PC'S, NOT THE RULING'S NUMBER. The ruling said 15 s; this
    PC measured its own supervisor three times: 26.6 s by hand, about 60 s on
    deploy f (2026-11-29 01:00-01:02 PT, pid 33912 -> 8616) and about 100 s on
    deploy g (01:58-02:00 PT, pid 32856 at 02:00:31, the 90 s window just
    short). So the default is 180 s and every successful line reports the
    observed wait. A late restart is reported as late rather than described as
    "still has the OLD code" when a different pid is now verified.

    Injected seams (`listening`, `http`, `token_finder`, `sleep`, `clock`) are
    how the suite proves every outcome without opening a socket or starting
    anything on the owner's PC.
    """
    backend = Path(backend)
    port = hud_port() if port is None else int(port)
    listening = listening or hud_listening
    http = http or _hud_http
    token_finder = token_finder or (lambda base: hud_token_for(base, backend, http=http))
    base = f"http://127.0.0.1:{port}"
    say("")
    say("RESTART  checking whether the running backend must be restarted to read "
        "the new files...")
    LAST_RESTART.clear()
    try:
        before = listening(port) or {}
        if not before.get("listening"):
            why = str(before.get("why") or "nothing is listening")
            say(f"RESTART  the backend was not running before this update ({why}), so "
                "there is nothing to restart; the files are in place and the next "
                "start reads them.")
            LAST_RESTART["state"] = "nothing_running"
            return 0
        pid_before = before.get("pid")
        token, source = token_finder(base)
        code, body, err = http(base + "/api/version", token=token)
        if code != 200:
            # Name the REAL reason when the token is the problem: a 401/403
            # here means the HUD refused this tool, not that the route is
            # broken, and "check the token source" is a different instruction
            # from "restart Atlas". Both are non-zero and neither claims a
            # restart.
            why_token = (" (the token could not be used: %s)" % source
                         if token is None and code in (401, 403) else "")
            say("RESTART  the backend is listening, but it did not answer its own "
                f"/api/version ({err or f'HTTP {code}'}){why_token}, so it was NOT "
                "asked to stop. Start Atlas (or restart the desktop app) so it reads "
                "the new files.")
            return 1
        began = clock()
        code, body, err = http(base + "/api/shutdown", token=token, method="POST")
        if code != 200:
            say("RESTART  the backend did not accept the clean stop "
                f"({err or f'HTTP {code}'}); it is still serving the OLD code in memory. "
                "Start Atlas (or restart the desktop app) so it reads the new files.")
            return 1
        deadline = began + float(seconds)

        def proven(pid_now) -> bool:
            """A different pid answering /api/version 200 is the one proof."""
            if pid_now is None or pid_now == pid_before:
                return False
            vcode, _vbody, _verr = http(base + "/api/version", token=token)
            return vcode == 200

        while clock() < deadline:
            sleep(RESTART_POLL_SECONDS)
            now = listening(port) or {}
            if not now.get("listening"):
                continue
            if not proven(now.get("pid")):
                continue
            waited = clock() - began
            say(f"RESTART  the backend restarted cleanly after {waited:.1f} s: pid "
                f"{pid_before} -> {now.get('pid')}, and /api/version answers 200. The "
                f"running process is reading the new files (token from {source}).")
            LAST_RESTART["state"] = "restarted"
            return 0

        # THE WINDOW IS OVER - ONE FINAL LOOK BEFORE THE FAILURE WORDS. The
        # measured supervisor latency on this PC is up to about 60 s, so a
        # process appearing just past the window is a LATE RESTART, not a silent
        # outage: the sentence must say what actually happened, and it may not
        # say "still has the OLD code" about a pid that has been replaced.
        waited = clock() - began
        now = listening(port) or {}
        if now.get("listening") and proven(now.get("pid")):
            say(f"RESTART  the backend restarted LATE: a new process (pid "
                f"{now.get('pid')}, was {pid_before}) is serving /api/version 200 "
                f"after {waited:.1f} s, just past the {int(seconds)} s window. The "
                f"running process IS the new files (token from {source}); the "
                "window was too short for this start.")
            LAST_RESTART["state"] = "restarted"
            return 0
        if now.get("listening") and now.get("pid") == pid_before:
            state = f"pid {pid_before} (the OLD process) is still the one serving"
        elif now.get("listening"):
            state = "a process is serving but it did not answer /api/version 200"
        else:
            state = "nothing is listening on the HUD port"
        if not (now.get("listening") and now.get("pid") == pid_before):
            LAST_RESTART["state"] = "not_back"      # the old one stopped, nothing took over
        say(f"RESTART  the backend accepted the clean stop, but a new process was NOT "
            f"proven within {int(seconds)}s (waited {waited:.1f} s); {state}. The "
            "files are in place and the running code is NOT proven to be the new "
            "files. Start Atlas (or restart the desktop app) so it reads them.")
        return 1
    except Exception as exc:                  # noqa: BLE001 - never fail the file half here
        say("RESTART  the restart check itself failed "
            f"({type(exc).__name__}: {exc}), so a restart is NOT claimed. Start Atlas "
            "(or restart the desktop app) so it reads the new files.")
        return 1


# ---------------------------------------------------------------------------
#   Undo: the previous version back when the new one is not healthy
# ---------------------------------------------------------------------------
#
# What is restored, and what never is, lives in tools/update_rollback.py. This
# part decides WHEN, and says what happened. Every line the apps should show
# starts "UNDO: ", and the LAST one is a whole sentence on its own, because the
# phone's status shows the last line of the output.

UNDO_PREFIX = "UNDO: "
AFTER_PREFIX = "AFTER RESTART: "
#: Set by the desktop app on its own, unasked retry (never by a button press).
AUTOMATIC_ENV = "JARVIS_UPDATE_AUTOMATIC"
#: What the last `restart_after_deploy` saw: nothing_running | restarted |
#: not_back | "" (anything else, where nothing is known to be broken).
LAST_RESTART: dict = {}


def installed_desktop_version() -> str:
    """The installed desktop app's version, "" when it cannot be read."""
    try:
        return _installed_desktop_version(load_deploy_tool())
    except Exception:                             # noqa: BLE001 - never a crash
        return ""


def undo_update(backend, record: dict, why: str, *, say=print, repo=None) -> bool:
    """Restore the previous program files, check them, and say what happened."""
    say("")
    say(UNDO_PREFIX + f"The update is being undone because {why}.")
    report = undo_lib.restore(backend, record)
    for line in report["skipped"][:10]:
        say(UNDO_PREFIX + "left alone - " + line)
    say(UNDO_PREFIX + f"{len(report['restored'])} file(s) put back, "
        f"{len(report['removed'])} new file(s) set aside.")
    old = _read_text(Path(backend) / "VERSION") or str(record.get("version_before") or "")
    ok = report["ok"]
    # Every restored file is a byte copy of what ran before. A second look: one
    # that does not compile is said, because it did not run before either.
    for leaf in report["restored"]:
        if not leaf.endswith(".py"):
            continue
        try:
            compile((Path(backend) / leaf).read_bytes(), leaf, "exec")
        except (OSError, SyntaxError, ValueError) as exc:
            say(UNDO_PREFIX + f"NOTE  the restored {leaf} does not compile "
                f"({type(exc).__name__}); it was like that before the update.")
    for line in report["failed"][:10]:
        say(UNDO_PREFIX + "NOT put back - " + line)
    if ok or report["restored"] or report["removed"]:
        _no_longer_kept(backend, record)
    if not ok:
        saved = ", ".join(record.get("backups") or []) or "none recorded"
        say(UNDO_PREFIX + f"Saved copies are in: {saved} (inside {backend}).")
        say(UNDO_PREFIX + "UNDO DID NOT FINISH. Do not use Atlas yet. Run the update "
            "again, or: py -3 tools\\update_backend.py --rollback --backend <folder>")
        return False
    say(UNDO_PREFIX + "Your memory, chats and settings were not touched.")
    desktop = installed_desktop_version()
    if desktop and old and desktop != old:
        say(UNDO_PREFIX + f"Update undone: the backend is back on {old}. The desktop app "
            f"stays on {desktop} and cannot be rolled back.")
    else:
        say(UNDO_PREFIX + f"Update undone: Atlas is back on {old or 'the version before'}. "
            "Your data was not touched.")
    return True


def _no_longer_kept(backend, record: dict) -> None:
    """After an undo, nothing may still say that update "was kept"."""
    drop_later(backend)
    old = undo_lib._read_dict(Path(backend) / undo_lib.PROBLEM_REL)
    undone = str(record.get("commit") or "")
    commit = str(old.get("commit") or "")
    if not old or old.get("undone") or not (undone and commit) or not (
            undone.startswith(commit) or commit.startswith(undone)):
        return
    checks = [str(c) for c in old.get("checks") or []]
    undo_lib.write_problem(backend, checks, version=str(old.get("version") or ""),
                           commit=commit, undone=True,
                           lines=[f"{c}: failed after the update" for c in checks])


def wait_for_hud(backend, *, seconds: float = RESTART_SECONDS, port=None,
                 listening=None, http=None, sleep=time.sleep,
                 clock=time.monotonic) -> bool:
    """True once the HUD answers `GET /api/version` 200. Starts and stops nothing."""
    port = hud_port() if port is None else int(port)
    listening = listening or hud_listening
    http = http or _hud_http
    base = f"http://127.0.0.1:{port}"
    deadline = clock() + float(seconds)
    while True:
        if (listening(port) or {}).get("listening"):
            token, _source = hud_token_for(base, backend, http=http)
            if http(base + "/api/version", token=token)[0] == 200:
                return True
        if clock() >= deadline:
            return False
        sleep(RESTART_POLL_SECONDS)


def start_desktop_app(say=print, *, run=subprocess.run, popen=subprocess.Popen) -> bool:
    """Start the desktop app when it is not running: only it starts the backend.

    Windows only, and only the installed program the deploy tool already reads.
    False when it was already running, could not be found, or would not start.
    """
    if os.name != "nt":
        return False
    try:
        exe = Path(load_deploy_tool().desktop_exe_path(None))
        table = run(["tasklist", "/FI", f"IMAGENAME eq {exe.name}", "/NH"],
                    capture_output=True, text=True, timeout=20)
        if exe.name.lower() in (table.stdout or "").lower() or not exe.is_file():
            return False
        popen([str(exe)], close_fds=True, creationflags=(
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)))
    except Exception as exc:                      # noqa: BLE001 - never a crash
        say(UNDO_PREFIX + f"the desktop app could not be started ({type(exc).__name__}).")
        return False
    say(UNDO_PREFIX + "the desktop app was not running, so it was started.")
    return True


def prove_after_restart(repo, backend, *, say=print, run=_run) -> bool:
    """Ask the restarted Atlas for one answer, and name both versions.

    The question is selftest.py's own model check: one word, straight to the
    local model, with no size sent, so nothing is reloaded or unloaded. It never
    undoes an update: a model that will not answer is usually Ollama, not the
    new files. It is said plainly instead.
    """
    program = ("import os, sys; from pathlib import Path; "
               "os.environ['JARVIS_BACKEND'] = sys.argv[2]; "
               "sys.path.insert(0, sys.argv[1]); import selftest as t; "
               "got = t.run_preflight(t.Live(backend=sys.argv[2]), "
               "only={'backend', 'handshake', 'model'}); "
               "asked = [r for r in got[4] if r[0] == 'model' and r[1] == t.PASS "
               "and 'answered' in r[2]]; sys.exit(0 if asked else 1)")
    lines = []
    code = _call(run, [sys.executable, "-B", "-c", program,
                       str(Path(repo) / "backend"), str(backend)],
                 Path(repo), lines.append)
    for line in lines:
        say("  " + line)
    answered = code == 0
    say(AFTER_PREFIX + ("the model answered a question." if answered else
                        "NOT PROVEN that the model answers. Ask Atlas something; if "
                        "it says nothing, restart Ollama."))
    backend_version = _read_text(Path(backend) / "VERSION")
    desktop = installed_desktop_version()
    if not desktop or not backend_version:
        say(AFTER_PREFIX + "the two versions could not both be read, so a match is "
            "not claimed.")
    elif desktop == backend_version:
        say(AFTER_PREFIX + f"the backend and the desktop app are both {desktop}.")
    else:
        say(AFTER_PREFIX + f"the backend is {backend_version} and the desktop app is "
            f"{desktop}: they do not match yet.")
    return answered


def undo_after_no_start(backend, *, say=print, lock_file=None, mode="responsive",
                        wait=None, start=None, repo=None) -> int:
    """The new backend did not come back: restore, start the old one, check it.

    Returns 1 (the update did not happen). The update lock is held only while
    files move; the desktop will not start a backend while it is held.
    """
    wait = wait or wait_for_hud
    start = start or start_desktop_app
    record = undo_lib.read_record(backend)
    if not record.get("backups"):
        say(UNDO_PREFIX + "Nothing this update wrote can be put back. Start Atlas.")
        return 1
    target = Path(lock_file) if lock_file is not None else lock_path()
    try:
        taken = acquire_lock(mode, path=target)
    except UpdateRefused as exc:
        say(UNDO_PREFIX + f"Not undone yet: {exc.message}")
        return 1
    try:
        done = undo_update(backend, record,
                           "the new version did not start again", say=say, repo=repo)
    finally:
        if taken.get("ok") and not taken.get("inherited"):
            release_lock(path=target)
    if not done:
        return 1
    start(say)
    back = wait(backend)
    old = _read_text(Path(backend) / "VERSION") or "the version before"
    say(UNDO_PREFIX + (f"Update undone: {old} is back and answering. Your data was not "
                       "touched." if back else
                       f"Update undone: {old} is back on disk but has not started either, "
                       "so the update may not be the cause. Open Atlas."))
    return 1


def restart_and_guard(backend, repo, restart_fn, *, say=print, lock_file=None,
                      mode="responsive") -> int:
    """`restart_fn`, then act on what it saw: prove the new one, or undo it."""
    LAST_RESTART.clear()
    code = restart_fn(backend, say=say)
    state = LAST_RESTART.get("state")
    if state == "not_back":
        start_desktop_app(say)
        if not wait_for_hud(backend):
            return undo_after_no_start(backend, say=say, lock_file=lock_file,
                                       mode=mode, repo=repo)
        say("RESTART  the new backend did start after all, so nothing is undone.")
        code, state = 0, "restarted"
    if code == 0 and state == "restarted":
        _mark_healthy(backend)
        prove_after_restart(repo, backend, say=say)
    return code


def _mark_healthy(backend) -> None:
    record = undo_lib.read_record(backend)
    if record:
        record["state"] = undo_lib.HEALTHY
        record["undone_commit"] = ""
        undo_lib.write_record(backend, record)


def confirm_start(repo, backend, *, say=print, wait=None) -> int:
    """`--confirm`: the desktop app restarted the backend; did it come back?

    Only an update still waiting to be seen running is judged, so a backend that
    is simply stopped later is never "rolled back".
    """
    record = undo_lib.read_record(backend)
    if record.get("state") != undo_lib.AWAITING_START:
        return 0
    wait = wait or wait_for_hud
    if wait(backend):
        _mark_healthy(backend)
        prove_after_restart(repo, backend, say=say)
        return 0
    return undo_after_no_start(backend, say=say, repo=repo)


def rollback_by_hand(backend, *, say=print) -> int:
    """`--rollback`: put the version before the last update back."""
    record = undo_lib.read_record(backend)
    if not record.get("backups") or record.get("state") == undo_lib.ROLLED_BACK:
        say(UNDO_PREFIX + "There is no update here that can be undone.")
        return 1
    listening = hud_listening(hud_port())
    if listening.get("listening"):
        say(UNDO_PREFIX + "Atlas is running. Quit it first (tray icon, Quit), then run "
            "this again. Nothing was changed.")
        return 1
    taken = acquire_lock("safe")
    try:
        return 0 if undo_update(backend, record, "you asked for it", say=say) else 1
    finally:
        if taken.get("ok") and not taken.get("inherited"):
            release_lock()


# ---------------------------------------------------------------------------
#   The command line
# ---------------------------------------------------------------------------

def _usage() -> str:
    return ("usage: update_backend.py --repo <program folder> --backend <backend folder> "
            "[--mode max_speed|responsive|safe] [--workers N] [--full-proof] "
            "[--no-restart] "
            "[--ref HEAD|<branch>|<commit>] "
            "[--modes-json] [--timings PATH] [--previous-release COMMIT]; or "
            "update_backend.py --restore-lane --backend <backend folder>; or "
            "update_backend.py --rollback --backend <backend folder>; or "
            "update_backend.py --confirm --repo <program folder> --backend <folder>")


def parse_args(argv) -> dict:
    """A small hand-rolled parser: every refusal is a plain sentence.

    `argparse` would exit on its own with a usage line; this tool's refusals are
    read by the owner, so they are written like the rest of the card's words."""
    out = {"mode": DEFAULT_MODE, "workers": None, "modes_json": False,
           "restore_lane": False, "full_proof": False,
           "rollback": False, "confirm": False, "check_fix": False,
           "later_checks": False,
           "no_restart": False,
           "repo": None, "backend": None, "timings": None,
           "previous_release": None, "ref": None}
    rest = list(argv)
    while rest:
        word = rest.pop(0)
        if word in ("--help", "-h"):
            print(_usage())
            raise SystemExit(0)
        if word == "--modes-json":
            out["modes_json"] = True
            continue
        if word == "--restore-lane":
            out["restore_lane"] = True
            continue
        if word in ("--rollback", "--confirm", "--check-fix", "--later-checks"):
            out[word[2:].replace("-", "_")] = True
            continue
        if word == "--full-proof":
            out["full_proof"] = True
            continue
        if word == "--no-restart":
            # The ruling's own switch for tests and rehearsals: a run that must
            # not stop the supervisor's backend (a fixture, a demo, a CI job).
            out["no_restart"] = True
            continue
        if word in ("--repo", "--backend", "--mode", "--workers", "--timings",
                    "--previous-release", "--ref"):
            if not rest:
                raise UpdateRefused("bad_argument", f"{word} needs a value after it.")
            value = rest.pop(0)
            key = word[2:].replace("-", "_")
            out[key] = value
            continue
        if word.startswith("--"):
            raise UpdateRefused("bad_argument", f"I do not know the option {word!r}.")
        raise UpdateRefused("bad_argument", f"I do not know what to do with {word!r}.")
    if out["ref"] is not None:
        # AN EMPTY --ref IS NOT A REF, and it is reachable by accident: `--ref
        # $sha` with `$sha` unset in PowerShell is "". The deploy tool refuses it
        # too, but this tool would otherwise treat "" as "no --ref at all" and pin
        # the published release instead - a silent substitution for the tree the
        # developer named, which is the one thing --ref exists to prevent.
        if not str(out["ref"]).strip():
            raise UpdateRefused("bad_ref",
                                "--ref must not be empty. Pass a commit, a branch or "
                                "HEAD; leave --ref out entirely to deploy the published "
                                "release's commit instead.")
        out["ref"] = str(out["ref"]).strip()
    if not (out["restore_lane"] or out["rollback"]) and not out["repo"]:
        raise UpdateRefused("bad_argument", "--repo is needed: the folder that holds "
                                           "scripts\\apply-patches.ps1.")
    if not out["backend"]:
        raise UpdateRefused("bad_argument", "--backend is needed: the folder that holds "
                                           "jarvis_hud.py.")
    if out["workers"] is not None:
        try:
            out["workers"] = int(out["workers"])
        except (TypeError, ValueError):
            raise UpdateRefused("bad_workers",
                                "--workers needs a whole number of suites to run at once.")
    return out


def card_shape(plan: dict) -> dict:
    """The choice card's JSON: the same numbers, camelCase for the desktop.

    One shape, one implementation: the Rust `ModeInfo` struct and the page read
    exactly these keys, and the fields are the plan's own (no second maths).
    """
    modes = []
    for row in plan["modes"]:
        modes.append({
            "id": row["id"],
            "label": row["label"],
            "plain": row["plain"],
            "workers": row["workers"],
            "etaSeconds": row["eta_seconds"],
            "etaLowSeconds": row["eta_low_seconds"],
            "etaHighSeconds": row["eta_high_seconds"],
            "measured": row["measured"],
            "recommended": row["recommended"],
            "suiteCount": row["suite_count"],
        })
    return {"kind": plan["kind"], "version": plan["version"], "modes": modes,
            "suiteCount": plan["suite_count"], "measured": plan["measured"],
            "default": plan["default"]}


def line_buffered_stdout() -> None:
    """Make this tool's own printout arrive one line at a time.

    WHY THIS EXISTS (measured 2026-11-21). The desktop redirects this tool's
    stdout into a file and reads it as it grows: that file is how the owner sees
    the update's live progress AND how the desktop tells a healthy run (output
    still arriving) from a wedged one (nothing for 15 minutes). Python
    block-buffers stdout when it is not a terminal, so the file used to grow in
    8 KiB bursts - a working run could look dead for a long stretch. The
    measured 2026-11-21 run was ended by a wall clock, not by this buffering;
    the progress bound that replaced that wall clock depends on these lines
    arriving as they are printed.

    Never fatal: a stream that cannot be reconfigured (a test's StringIO, an
    old Python) is left exactly as it was - the worse buffering is not worth a
    crash in the middle of an update.
    """
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except (AttributeError, ValueError, OSError):
        pass


def main(argv=None, *, say=print, run=_run, restart_fn=None) -> int:
    """The command line. Restarts the backend after a successful run unless
    `--no-restart` was given (the owner's ruling Q1, 2026-11-28); `restart_fn`
    is the test seam so this wiring is proved without touching a real backend.
    """
    line_buffered_stdout()
    argv = sys.argv[1:] if argv is None else list(argv)
    try:
        args = parse_args(argv)
        if args["restore_lane"]:
            # The desktop's after-a-killed-run restore: the record was written
            # before the proof suites and the desktop ends this tool by its own
            # bound, so the lane is put back here. A run that ended normally has
            # no record left and this prints nothing.
            return restore_saved_lane(args["backend"], say=say)
        if args["rollback"]:
            return rollback_by_hand(args["backend"], say=say)
        if args["confirm"]:
            return confirm_start(args["repo"], args["backend"], say=say)
        if args["check_fix"]:
            return check_fix(args["repo"], args["backend"], say=say)
        if args["later_checks"]:
            return run_later_checks(args["repo"], args["backend"], args["ref"] or "",
                                    say=say, run=run)
        mode_spec(args["mode"])            # unknown mode refused before anything
        if args["modes_json"]:
            # A READ-ONLY question ("what modes are there, and what do they
            # cost?"): nothing is patched and nothing is restarted.
            data = mode_plan(args["repo"], args["backend"],
                             timings_path=args["timings"],
                             requested=args["workers"])
            say(json.dumps(card_shape(data), indent=1, sort_keys=True))
            return 0
        return update(args["repo"], args["backend"], args["mode"],
                      requested_workers=args["workers"],
                      timings_path=args["timings"], say=say, run=run,
                      previous_release=args["previous_release"],
                      full_proof=args["full_proof"], ref=args["ref"],
                      restart=not args["no_restart"],
                      restart_fn=restart_fn, defer=True)
    except UpdateRefused as exc:
        print(f"REFUSED  {exc.message}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
