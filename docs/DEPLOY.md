# Deploying the backend, and the checks that prove it

Three tools do the deploy-side work, and all of them are read-only until told
otherwise. This page says what each one is for, how it is run, and what was
measured on this PC on 2026-10-20 (the deploy-tooling area of the audit) and on
2026-10-30 (the reseal, below).

None of the three is part of the backend the PC runs; they live in this
repository's `tools/` folder and are run from a checkout. None of them installs
an app, edits a patch, or restarts Atlas.

## 0. If an update goes wrong (added 2026-12-24)

The update tool now puts the previous program files back by itself when the new
version cannot be written, fails a safety check or does not start. Your memory,
chats and settings are left as they are. To do it by hand: close Atlas, then run
this one line from the program folder. It prints what it put back on screen.

```powershell
py -3 -B tools\update_backend.py --rollback --backend "<your backend folder>"
```

The desktop app itself is not rolled back.

## 0b. How a change to the five big files reaches a PC (added 2026-12-30)

`jarvis_hud.py`, `jarvis_gate.py`, `jarvis_extract.py`, `jarvis_models.py` and
`jarvis_skills.py` are never copied whole onto a PC in use. So:

- **A PC in use** gets a change to them only through a patch rule or a `Repair`
  in `tools/repair_live_backend_gaps.py` (its long blocks are in
  `tools/hud-deltas/repair-*.txt`). Editing a patch that is already on does not
  carry the new lines: add a `Repair` for them too.
  `backend/test_old_install_gets_todays_pieces.py` fails when one is missing.
- **A new PC** starts from `jarvis-backend/`, and `tools/finish_new_install.py`
  adds what the patches would have added, from `backend/new-install/`.
  `backend/test_fresh_install.py` fails when a change to `jarvis-backend/` stops
  that fitting; the tool's `--refresh --from-ref <commit>` carries most changes
  across, and its header says how.

## 1. `tools/check_field_test_binaries.py` - Step 0 of every field test

A field-test row is only evidence for the build it ran on. This tool records
what is actually installed - the installed desktop and phone versions and the
commits they were built from, the commit of the live backend - and answers one
question in three ways:

- **PASS** (exit 0): the feature commit is an ancestor of every installed build
  asked about, so the installed binaries really contain the feature;
- **WAITING_FOR_RELEASE_BUILD** (exit 3): a newer build is building, or was
  published but not installed - a row in this state is not a failure;
- **REFUSED** (exit 2): the question cannot be answered honestly (bad version or
  commit, commit not in the checkout, backend unreachable). Nothing is guessed.

It never writes or installs anything; with `--github` it reads the rolling
`desktop-latest` / `client-latest` release metadata, and with `--backend-url` it
does one GET of `/api/version`.

**The HUD header (fixed 2026-10-20, PR #646).** The backend probe sends
`X-Jarvis-Client: hud`. The HUD's origin rule accepts an Origin-less request only
from the HUD's own client name; the gate used to send `field-test-gate`, so
`/api/version` answered 403 and the build-SHA gate could never record the live
backend. It now records it.

**Token.** When the live backend has a HUD token set, the probe needs it. Read
it from the live folder with `py -3 jarvis_token_store.py show` (that command
prints only the token, on stdout, so it can be piped or held in a shell
variable) and pass it with `--backend-token`. Treat the value as a secret: never
type it into a saved command file, a report, a commit, or a log, and do not
paste it into an agent transcript.

**Verified on 2026-10-20 (Area 12, read-only).** Run against the live backend
`http://127.0.0.1:4719` (token read from the live folder, kept in memory), with
`--feature-sha 4c8d81c8`, installed desktop `0.2.236` built from `4c8d81c8`,
installed APK `0.2.2127` built from `dee94c8f`, and live backend `935c5a83`:

```
live backend: http://127.0.0.1:4719 reachable - server=jarvis-hud api=1
- backend: PASS - 4c8d81c8 is in the live backend (merge-base exits 0)
- desktop: PASS - 4c8d81c8 is in the installed build (merge-base exits 0)
- phone: PASS - 4c8d81c8 is in the installed build (merge-base exits 0)
VERDICT: PASS
```

Exit code 0. Before #646 the same probe ended with `403` and the row was
recorded BLOCKED. Its own suite, `backend/test_field_test_binaries.py`, passes
(34 checks, no network and no real app; it drives the tool's `main()` with a
fake repository and a fake HTTP function).

## 2. `tools/reconcile_live_backend.py` - the backend deploy itself

**Dry-run by default; `--apply` is the only thing that writes.** It is what
replaced the two hand-written scripts used for the 2026-10-20 deploy:

- it syncs every module in `scripts/apply-patches.ps1`'s `$SHIPPED` list into the
  live folder byte-for-byte (no line-ending rewriting), backing up every file it
  overwrites;
- for the five patched base files it adds only the HUD deltas a patch really
  needs, and **refuses** when an anchor is missing, when a patch has no rule, or
  when it cannot prove the patch is absent (see "A patch is PROVED applied or
  absent" below) - it never guesses. It never CARRIES one of those five files,
  because the live copy is normally newer than the base; a file whose live copy
  is *behind* the base is fixed by section 2b, not by this deploy;
- it also carries the HUD fixes that live in the published base but in **no**
  `.patch` as literal deltas (DEF-002's status cache, its start call and the
  cached `/api/status` route, and the reasoning fallback); a REPLACE delta's old
  block must appear in the live file exactly once, or the run refuses. **Ruling
  5.1's phone listener (2026-11-20) is the same class and the current example:**
  five literal deltas carry the `phone_listener`/`degraded` field into the live
  HUD - the helper block, the route's two compute lines, the two payload keys,
  the record call after the socket binds, and the clean-exit removal. No
  `.patch` carries it, so the base file alone would never reach the owner's PC;
- it rehearses every staged file with `py_compile` before anything is swapped,
  clears stale `__pycache__/*.pyc`, and adds ready plug-ins that the running HUD
  does not already wire;
- it writes the live folder's **release markers**: `VERSION` (the installed
  desktop exe's `FileVersion`, never this repository's 0.2.0 root marker) and,
  since 2026-11-15, `SOURCE-COMMIT` beside it - the full commit `--ref` names,
  which is the commit those bytes came from. **Beside, not inside `VERSION`**:
  that file is the shared release marker the desktop HUD compares character for
  character, and every other reader parses it as a bare version number. Neither
  is guessed: a missing desktop is `VERSION: skipped (no installed desktop)` and
  an unreadable commit is `SOURCE-COMMIT: skipped (...)`;
- it writes the live folder's **content-hash deploy manifest**,
  `DEPLOY-MANIFEST`, beside `VERSION` (Gemini's ruling 4, 2026-11-21) - **last
  of all**, only after every file is written and the deploy has re-read and
  re-hashed the managed leaves it is about to record, so it describes the live
  bytes at write time. The route probes are among the proofs it waits for **when
  this run runs them**; the in-app backend half runs with the server stopped and
  passes `skip_probes` with that reason, and the run prints `SKIP  ...` plus
  **"This is NOT a route pass"** instead of counting the skip as one - the
  manifest is still written, because the files are the deploy's own checked
  bytes.
  It records the commit, the `VERSION`, and every live file the deploy manages
  (every `$SHIPPED` leaf, every file the HUD deltas touch, and the markers
  themselves) as `{"size": N, "sha256": "<hex>"}`, sealed with a
  `manifest_sha256` over the sorted `leaf sha256 size` lines:

  ```json
  {"commit": "<sha>", "version": "<VERSION>",
   "files": {"<leaf>": {"size": 1234, "sha256": "<64 hex>"}},
   "manifest_sha256": "<sha256 of the canonical pairing string>"}
  ```

  It is **tamper-evident**: the seal is recomputed from the record's own `files`
  map, so an edited hash, size or leaf list stops validating - and the update
  tool must not trust it. No timestamp and no path goes into it, so a second
  apply over the same bytes plans "unchanged", and two runs over the same bytes
  produce the same manifest. This is what lets `tools/update_backend.py` prove
  the installed **bytes**, not only the commit: a hand edit after a deploy
  fails its check, and a corrupt manifest is a refusal there - never a
  fallback. When the deploy cannot state a commit or the installed desktop's
  `VERSION` (a machine with no installed desktop), it writes no manifest and
  its own `DEPLOY-MANIFEST: skipped (...)` line says why, never a guessed
  record;
- with `--apply` it then probes the live routes (`/api/setup`,
  `/api/media-index`, `/api/app-control/run` while app control is off, and
  `/api/voice/status`), reading the token itself from the live folder and never
  printing or logging it. A dry run does not run the probes - it says so.

```
py -3 tools/reconcile_live_backend.py --backend-path "<live backend folder>"           # dry run
py -3 tools/reconcile_live_backend.py --backend-path "<live backend folder>" --apply   # after reviewing
```

Exit codes: 0 success, 1 a plug-in or route probe failed, 2 refused before
writing.

**The lane-launcher preflight (2026-11-18) - the two-step deploy.** Before it
plans anything, the deploy compares the repository's lane table
(`backend/jarvis_presets.py`'s `LANES`) with the cards this PC's logon tasks
really grant, and the repository's tracked copy of the launcher
(`scripts/start-lane.ps1`) with the file those tasks run. A disagreement
**refuses the run, exit 2, in the dry run too** - a plan this machine cannot
serve is not a plan - and prints **"2-step deploy: update the lane task"** with
the exact task (for example `Jarvis Ollama - Everyday model (RTX 2060)`) and
the exact `-GpuUuid` value it should carry (for a three-card lane, the three
card UUIDs, comma-separated). That is the failure the 2026-11-18 change
produced: the repository said the everyday lane ran across all three cards, CI
was green, and the machine's logon task passes **one** `-GpuUuid`, so loading on
11436 grew the RTX 2060 and the other two cards by nothing. Step 1 is the
backend deploy; step 2 is updating that task in Task Scheduler and restarting
Atlas - the preflight never changes the task itself. An absent live launcher (a
fresh machine, a CI runner) is reported as **"not checked: no live launcher on
this machine"**, which is neither a pass nor a failure;
`--allow-lane-launcher-mismatch` is the explicit override that deploys the
backend and says out loud that the disagreement is NOT fixed.
`tools/check_lane_launcher.py` is the same check on its own: a bare run does all
four comparisons, `--repo-only` is the half CI can prove (the lane table against
the tracked logon tasks, no machine read), and a drift found by a bare run prints
both files, both line numbers and both lines. `backend/test_check_lane_launcher.py`
proves the checks can fail; `backend/test_reconcile_live_backend.py` proves the
deploy refuses on a disagreement and continues on "not checked".

**Verified on 2026-10-20 (Area 12, no `--apply`).** Dry run against the live
backend folder: exit 0, **0 refusals**, `$SHIPPED` 218 files all unchanged, 188
of 189 HUD patch/file deltas already present (the one to insert is DEF-002's
route, below), 9 ready plug-ins present and 0 to add, planned changes 153 (1 HUD
route insert + 152 stale `.pyc` files; "DRY RUN, nothing written"). A second dry
run half an hour later planned 168 for the same two reasons (the running server
keeps writing `.pyc`, so only the 1 HUD route insert is stable). Its own
suite, `backend/test_reconcile_live_backend.py`, passes (144 checks on
2026-10-20; **375 checks on 2026-10-28**, all on temporary folders). As an
extra read-only check (Area 12), its `run_probes()`
was called directly against `http://127.0.0.1:4719` - no `--apply`, nothing
written - and all four probes PASS (setup 200, media-index 200, app-control 409
while off, voice 200).

**DEF-002's missing route delta (2026-10-20).** The two #668 deltas inserted the
status cache and its start call, but not the route: the live `/api/status` still
probed upstream inline (measured 3094/3117 ms plain and 3084/3097 ms with
`?force=1`, which the old route ignored; the same ten keys either way).
`tools/hud-deltas/` now carries the base's cached route as a literal REPLACE:
`status-route-old.txt` is the live block (starts at
`        if path == "/api/status":`, ends at the `            })` that closes
`_send(200, {...})`, and appears in the live HUD exactly once) and
`status-route-new.txt` is the same block from `jarvis-backend/jarvis_hud.py`.
The dry run above stages exactly that one block (40 lines) and refuses instead
of writing if the old block is absent or present twice. After `--apply` and a
restart, a plain `GET /api/status` answers from the cache (no upstream probe) and
`?force=1` deliberately re-probes on the caller's thread (about 3.1 s on this PC
while the dead :8000/:4000 endpoints time out), with the same ten keys.

**A RETIRED blocked record: `traces.db` retention (F10 / Q2, retired
2026-10-23).** Gemini's Q2 ruling asked for the trace store's retention to be a
small live-HUD/reconcile delta, not a fake backend module. The live HUD was read
read-only and has **no `traces.db` writer, schema or insert/startup anchor**:
`jarvis_hud.py` has zero `traces.db` matches, its `sqlite3` use is the read-only
memory readers, the live folder has no writer, and `~/.openjarvis` has no
`traces.db` today. A standalone prune in the HUD would delete a database this
program does not own, so the tool recorded the decision as
**`BLOCKED_DELTAS["traces-retention"]`** (PR #669, with that evidence) and every
run printed **BLOCKED LIVE DELTAS** - it was never staged.

**That record is retired, not applied (RA-5, 2026-10-23).** Four hours after
#669, **#673** shipped the cap the safe way, in SHIPPED modules rather than in
the HUD: `jarvis_sqlite.trim_table` / `idle_maintenance` caps any `traces.db`'s
`traces` table at the newest 10,000 rows, and
`jarvis_initiative.sqlite_maintenance` calls it from the 30-minute heartbeat.
Deploy step 1 (the SHIPPED sync) carries both files, and on this PC (measured
2026-10-23) the live `jarvis_sqlite.py` and `jarvis_initiative.py` are
byte-identical to `origin/main:backend/...`, while the live `jarvis_hud.py`
still has zero `traces.db` matches and no `traces.db` exists in the live folder
or `~/.openjarvis`. The HUD never owned the store, so there is no anchor a
live-HUD delta could attach to - "re-anchoring" it would mean inventing a writer
the program does not have. `BLOCKED_DELTAS` is now empty, the dry run reports
**0 blocked deltas**, and the retention remains tested where it ships
(`backend/test_sqlite_perf.py`). This is not a claim that a writer exists: the
cap acts only if a store from an older build or a backup restore appears.

## 2b. `tools/refresh_patched_base.py` - bringing ONE patched-base file up to date

**Dry-run by default; `--apply --file <name>` is the only thing that writes,
and it writes one file.** Added 2026-11-19 on the review ruling that the two
hand-written shims appended to the live `jarvis_models.py` (2026-11-18:
`ollama_url_on_this_pc`; 2026-11-19: `is_pooled_model` + `probe_refusal`) are
**temporary debt to clear**, that **no third shim may be added**, and that the
deploy's cross-file guard stays absolute.

What happened: the live `jarvis_models.py` is one of the five patched base
files, and its bytes date from a 2026-10-06 published base - so the shipped
modules that call `jarvis_models.ollama_url_on_this_pc()` raised
`AttributeError`, `GET /api/presets` answered 503, and the deploy's cross-file
guard (`reconcile_live_backend.py`, #1400) correctly refused to go on. The
published base has every one of those functions; the deploy must not copy it
over the live file, because for the other four of the five the live copy is
NEWER than the base (it carries applied patches), and a blind copy would lose
them.

This tool is the clean path for the other direction. It proves what the target
is before it writes anything:

- the target must be exactly an **older published base version** - a real blob
  from `jarvis-backend/<file>`'s own history at `--ref` - optionally plus the
  `$PATCHES` entries that write that file, replayed hunk by hunk in stack order;
- a patch that no longer applies because it was REWRITTEN after the base version
  is recognised by `backend/patch-history`'s recorded older version: the old
  shape being in the target is "baked in", not an unexplained edit
  (`gpu-offload.patch` on the live `jarvis_models.py` is the real case);
- a contiguous SUFFIX of module-level definitions appended after the published
  bytes - **the hand-shim shape** - is accepted only when every name it binds is
  absent from the published bytes (a gap repair, not a redefinition) and bound
  by the CURRENT base. Only `def`/`class`/assignment/`import` statements may be
  in it: a top-level call would be an effect, and dropping it would drop that
  effect. The dry run names every appended definition and says it will be
  **replaced by the published base's own**.

The new file is the current published base (plus any patch the target carries
that the base does not yet), and the tool REFUSES rather than writes when the
refresh would lose a module-level name, drop a patch the base cannot take, fail
to bind one of the deploy's declared cross-file names, or not compile. Anything
else - an edit no published base and no patch explains, e.g. the deploy's own
DELTA_TABLE literal repairs - is refused with its reason and nothing is
written: those files belong to the deploy's delta path.

```
py -3 tools/refresh_patched_base.py --backend-path "<live backend>"                                  # check all five
py -3 tools/refresh_patched_base.py --backend-path "<live backend>" --file jarvis_models.py         # check one
py -3 tools/refresh_patched_base.py --backend-path "<live backend>" --file jarvis_models.py --apply # write it
```

`--apply` keeps `<file>.before-refresh-<stamp>` beside the file, writes a
temporary copy, compiles it, swaps it in, and then re-plans the written file -
a second check that is not "current" restores the backup and refuses. Exit
codes: 0 every examined file is already the current base, 1 a refresh is
available and nothing was written, 2 REFUSED (nothing was left half-written).

**After a refresh**, restart Atlas and run the deploy again: the cross-file
guard must pass, and the deploy is still what proves the whole folder fits
together. `backend/test_patched_base_refresh.py` proves all of the above on
temporary fixtures (including a real temporary git repository) and, when the
full git history is available, on a fixture built from the REAL
`jarvis-backend/jarvis_models.py` history plus the three shim names - the two
hand shims are replaced, and the deploy's guard passes on the result and still
refuses when `probe_refusal` is taken back out.

## 3. `tools/reseal_live_install.py` - the half the deploy must not write

The deploy above moves `$SHIPPED` files but never writes the installer's own
record, `_jarvis-state.json` (written beside the backend by
`scripts/apply-patches.ps1`), and the patcher cannot replay its stack on a
folder whose five patched base files sit on an older intermediate state. That
leaves two halves of one gap, and they are what the preflight reports: files
older than this repository's `backend/rebuilt/*`, and record rows holding the
hashes of that older state ("changed since the installer wrote it" - measured
on 2026-10-30 as 93 FAIL rows). Gemini's Q3 ruling chose `(b')`: on a quiet
`main`, put the folder back on this repository's bytes directly.

**Dry-run by default; `--apply` is the only thing that writes.**

- `$SHIPPED` and every module's bytes come from `--ref` (`git show
  <ref>:scripts/apply-patches.ps1` and `<ref>:backend/<path>`), never the
  working tree, and each entry is compared with the live folder **by bytes**;
- `--apply` copies the repository's exact bytes, keeps every replaced file as
  `<name>.before-reseal-<stamp>` beside it, compiles the file that is **now in
  the folder** (its bytecode goes to a temporary file, so none is left behind),
  purges stale `__pycache__/*.pyc`, and runs the same comparison again as its
  convergence proof. A write or compile failure restores every file it wrote and
  removes every file it created;
- it then rewrites **only** the record rows it can prove: a row whose file this
  repository ships gets the repository's hash. `written`, `patches`,
  `patchList` and every untouched row stay exactly as the installer left them,
  and a `resealed` key records the tool, the commit and the row names;
- a row for a file this repository does **not** ship (the five patched base
  files) is never re-hashed: it is printed with both hashes and the run exits 1.
  `--rebaseline-unprovable` records the folder's own bytes for exactly those
  rows - the patcher's own "take the current files as the baseline" rule for a
  run with no usable record - and it is off by default.

```
py -3 tools\reseal_live_install.py --backend-path "<live backend>"            # dry run
py -3 tools\reseal_live_install.py --backend-path "<live backend>" --apply    # after review
py -3 tools\reseal_live_install.py --backend-path "<live backend>" --apply --rebaseline-unprovable
```

Exit codes: 0 converged, 1 repaired but rows this tool will not invent remain,
2 refused before writing (nothing written, or everything written was rolled
back). Unlike the deploy, it has no worktree guard: every byte comes from
`--ref`, so it runs from the branch that carries it, and it prints both commits
when the checkout and `--ref` differ.

**It cannot reach 0 FAIL on its own, and the tool says so out loud.** The
preflight's *patch* check is about `.patch` text in the five base files this
repository does not ship; only `scripts/apply-patches.ps1` (when it can run) or
a targeted repair moves those rows - `tools/repair_live_backend_gaps.py` (#997)
carried the two pieces it could. The dry run prints both halves: the module rows
it will fix, and the patch rows it counts now and after, through
`backend/selftest.py`'s own `patch_states` (its own `read` seam, so the "after"
list is the same rules over this repository's bytes). Its own suite,
`backend/test_reseal_live_install.py`, proves 92 checks on synthetic live
folders - including the real `pf_modules` going from three FAIL rows to one, the
row for the file the repository does not ship. **Not run against the owner's
live folder when it was written:** the dry run is the first thing to read, and
it writes nothing.

**The authoritative live preflight baseline after the 2026-10-31 DEF-021 repair is `35 pass / 4 fail /
3 warn (5 skipped)` — measured on the owner's own install, not inferred (Gemini ruling (f), 2026-10-31;
the run's output is `.dsh-scratch/DEPLOY-2026-10-31/logs/21-preflight-after-gate-fix.txt`).**
Only these four rows are expected to stay `FAIL`, and all four are `PARTIAL` patch rows:
`appearance.patch 216/334`, `show-card-timer.patch 10/60`, `cloud-honesty.patch 3/80`, and
`attached-file.patch 0/30` (`attached-file.patch is not in jarvis_hud.py`). **The three base-file hash rows
(`jarvis_extract.py`, `jarvis_gate.py`, `jarvis_hud.py`) and `unknown-risk-approvable.patch` must now
`PASS`** — the DEF-021 gate delta repair (`jarvis_gate.py = 39a0c407…`) plus `--rebaseline-unprovable`
moved those rows and the reseal re-hashed them. Those four patches stay `PARTIAL` only because this
install's lineage can no longer replay their pre-images through the patch stack; the features are live
through reconcile and the repair tools, so the row records lineage, not missing function. **Any new FAIL
row is a real change, not the baseline.**

**Order matters.** Run it after a deploy and after `repair_live_backend_gaps.py`,
not before: each of those writes files, and a later write is a later drift the
record has not seen. The safe sequence is `reconcile_live_backend.py` (dry run,
then `--apply`), `repair_live_backend_gaps.py --apply`, this tool (dry run,
then `--apply`), a restart, then `selftest.py --preflight`, whose patch check is
the one thing left that says whether the patcher still has work to do.

## 3b. `tools/field_battery.py` - the proof that the deployed build works

Merged code is not a working feature: only a run against the build that is
actually on the PC proves it. After the backend is reconciled, Atlas is
restarted and the install is resealed, run:

```powershell
py -3 tools/field_battery.py
```

It drives the deployed build itself - the routes, the chats, the lanes, the
cards - and prints one PASS / FAIL / SKIP line per section plus a final table.
**Exit code 0 means every section is PASS or SKIP; a FAIL is never hidden.** It
refuses to report a green run for a build that is not the commit under test
(the stale-build guard), it says which sections spend money before it spends
it, and every row it cannot reach says SKIP with the reason - a skipped row is
never a pass.

Two rows exist because of real outages:

- **PREFLIGHT's phone-listener check.** The phone reaches the PC through a
  SECOND HUD process (`JARVIS_HUD_BIND`); a restart that lost it left localhost
  healthy while both phones were offline, twice. Since ruling 5.1 (2026-11-20)
  `/api/status` publishes `phone_listener` (`configured`, `listening`,
  `bind_address`) and a `degraded` list, and the battery reads THAT field
  first because the listener is started in the desktop's environment where the
  battery cannot see it: a configured listener that does not answer is a FAIL
  that names the address, one that answers is a PASS, and an install with no
  listener configured (or an older HUD with no field) SKIPs and says which it
  is. When a fieldless HUD is configured through the settings the battery can
  read, it falls back to probing both addresses and names the one that did not
  answer.
- **PROJECT-ANSWERS / PROJECT-CHAT / CLOUD-BOUND.** The project store's three
  answers, a chat scoped to a project, and the bounded cloud answer are on the
  machine because of features merged on 2026-11-19/20; these rows are the
  repeatable form of the hand checks that proved them.

`--self-test` runs the battery's own assertion cases offline (no HUD, no
network, no token) and is what `backend/test_field_battery.py` runs in CI;
`--section NAME` re-runs one section, e.g. `--section section_project_chat`.

## 4. The old one-off scripts are superseded

The 2026-10-20 deploy used two throwaway scripts kept in scratch:

- `.dsh-scratch/reconcile-hud-2026-10-20.py` (insert the HUD deltas);
- `.dsh-scratch/reconcile-setup-2026-10-20.py` (insert the setup install block).

`tools/reconcile_live_backend.py`'s own docstring names both as the work it
replaces, and its dry run above proves the live HUD already has those deltas.
**Do not run or copy them**; use the tool. They are untracked scratch files, so
nothing in the repository depends on them and no tracked file was deleted.

**A patch is PROVED applied or absent, never inferred (2026-10-28, measured bug).**
The live-drift audit of 2026-10-27 (`.dsh-scratch/AUDITS-NEXT-2026-10-28/LIVE-DRIFT.md`
§4.3) found that this tool would have **silently skipped `cloud-escalate.patch`** and
still finished `RESULT: PASS`. Its presence rule was "any one distinctive added line is
already in the live file", and two of that patch's *added* lines are lines its own hunks
show in the old text - `_says = _api.CloudAnswer(` and `def _lane_names() -> list:` - so
a live HUD with none of its three hunks read as `ALREADY_PRESENT`. The rule is now:

- a probe is an added line that appears **nowhere in that patch's own pre-image** (the
  `-` and context lines of its hunks for that file: a line on both sides is a re-written
  line, present with or without the patch), plus the explicit `probes` of a
  `DELTA_TABLE` entry, where **every** probe must be present;
- a patch that can be proved neither way - every line it adds is a re-written line - is
  **REFUSED by name**, with what it would need and how to apply it by hand. It is never
  inserted on a guess (a second copy of a block) and never called already-there (the
  silent skip);
- the live `_jarvis-state.json` patch list is **not** proof. It records what a patcher
  ran once, not what the live bytes hold now, so it only appears in a refusal's message.

**Why the pre-image and not `jarvis-backend/`, measured 2026-10-28.** The published
base was the first candidate for "the old file", and it is the wrong one: that folder is
a snapshot of the owner's **live** folder, which already carries the whole patch stack,
so 132 of the 160 patches in `$PATCHES` have every one of their added lines in it
(`_PUMP = _ev.Pump(engine=_ENGINE)`, from `events-pump.patch`, is at
`jarvis-backend/jarvis_hud.py:6307`). "Absent from the base" would refuse 132 patches on
any live file and the tool could never deploy again. The patch's own pre-image is the
text "unchanged" actually means, and both lines the audit named are in it.

The four 2026-10-27 patches now have exact rules, each carried as its own hunks
(`"hunks": True`) because each changes several disjoint regions of one file:
`cloud-escalate.patch` and `f01-manual-lane-gate.patch` on `jarvis_hud.py`,
`reminder-actions.patch` (`schedule_action` in both gate places) and
`update-in-chat.patch` (`desktop_update` in the never-a-standing-rule set) on
`jarvis_gate.py`. The suite proves each rule's staged text is **byte-for-byte** what
`git apply` makes of the same patch on the published base, that a second run reports
`ALREADY_PRESENT`, and that a shifted live file is refused. Order matters for one pair:
F-01's hunks 2 and 3 rewrite cloud-escalate's post-image, so `cloud-escalate` must be
applied first - `$PATCHES` already puts it immediately before F-01, and the tool walks
that list in order.

**The exact procedure for a future live sync** (measured safe order; the tool is
dry-run by default and refuses rather than planning a partial deploy):

```powershell
# 0. The checkout is usually NOT at origin/main (a feature branch, or behind it), and the
#    tool refuses to run from another commit BY DESIGN. Make a second copy of the repo at
#    that commit (a "worktree") and run from there - do not switch your own checkout.
git worktree add --detach "<repo>\.dsh-scratch\reconcile-wt" origin/main
cd "<repo>\.dsh-scratch\reconcile-wt"

# 1. DRY RUN. Writes nothing. Expect to add / to update / unchanged, then EVERY refusal.
py -3 tools\reconcile_live_backend.py --backend-path "<live backend>"

# 2. While the dry run refuses anything, the patcher is the route that carries the patch
#    stack AND the beside-files (it backs up first, and appends only missing TOML keys).
powershell -ExecutionPolicy Bypass -File .\scripts\apply-patches.ps1 -BackendPath "<live backend>"

# 3. RESTART Atlas yourself (neither tool restarts it) and read the start-up banner.

# 4. DRY RUN AGAIN. It must say to add 0 / to update 0 and 0 refusals. Only then is
#    --apply a no-op safety pass rather than a change.
py -3 tools\reconcile_live_backend.py --backend-path "<live backend>"
```

A dry run that reports refusals is **not** a partial success: it plans no delta for the
refused patches and exits 2, so nothing is written. That is the point - `--apply` can no
longer claim a reconcile over a patch whose hunks are absent.

## 5. Limits worth knowing

- The reconcile tool writes only that repository's `$SHIPPED` Python modules and
  the HUD deltas; it does not handle the non-Python beside-files
  (`requirements.lock`, `quiz_grader_cases.json`, the plugin catalogue) that
  `apply-patches.ps1` carries. Those stay that script's job.
- The reseal tool moves the **whole** `$SHIPPED` list, which includes the
  non-Python files that list names (`jarvis_hud.html`, `static/*`), and it does
  still not handle the beside-files either - `requirements.lock`,
  `quiz_grader_cases.json` and the Cargo lock are copied under their own names
  by `apply-patches.ps1` step 3b, not from `$SHIPPED`. They stay that script's
  job, and the reseal does not claim otherwise.
- Neither the deploy nor the reseal repairs a patch. `jarvis_hud.py`,
  `jarvis_gate.py`, `jarvis_extract.py`, `jarvis_models.py` and
  `jarvis_skills.py` are produced by the stack; no copy in this repository is
  their bytes, so their record rows stay red until the patcher runs (or
  `--rebaseline-unprovable` records them deliberately).
- **Editing a patched base file regenerates `backend/tasks.patch` (2026-11-20,
  measured).** That patch's hunk LINE NUMBERS are generated from
  `jarvis-backend/jarvis_hud.py` (`tools/gen_tasks_patch.py`), so any edit to
  that file before the `/api/tasks` blocks - a helper at the top, a line in the
  `/api/status` route - shifts them. Each backend CI shard runs
  `py -3 tools/gen_tasks_patch.py --check` BEFORE the suites and fails on a
  stale patch. After such an edit run
  `py -3 tools/gen_tasks_patch.py`, then `py -3 tools/build_patch_history.py`
  (the patch changed, so its old version must be recorded), and commit both.
  `gen_picture_card_patch.py --check` tolerates a line-number shift when the
  context still matches; the tasks generator does not.
- It never restarts Atlas. After `--apply`, restart and read the start-up
  banner; the probes only prove the routes answer while the new code is running.
- **The in-app backend half now carries three things this page's deploy also
  writes, and they are not a second deploy** (2026-11-21): after the patcher
  proves itself, the Updates card's own backend half may (a) write the shared
  `VERSION` marker when git proves the program folder holds the running
  desktop's build commit or later, (b) carry the release's
  `jarvis-visual-spec.json` into the live backend folder (backed up, atomic,
  read back, reported as one `BESIDE:` line), and (c) add the tools the release
  NEWLY ships ON to the owner's `jarvis-framework.toml` through
  `tools/enable_new_tools.py`'s explicit additive write (never a tool the owner
  turned off; reported as `TOOL DEFAULTS:` lines). None of them touches
  `SOURCE-COMMIT`, which stays this deploy's record, and none of them replaces
  a step here: the deploy is still the route that carries the repo's bytes and
  writes the source commit, and a `VERSION` the in-app half moved without a
  matching `SOURCE-COMMIT` is what the preflight's WARN is for.
- **The in-app backend half now falls back to THIS deploy on a deploy-managed
  install (2026-11-21, measured).** The owner's PC is one: its live files came
  from this tool, so the patch stack's hunks refuse them - measured
  2026-11-21 00:25 PT as "51 patch(es) will not apply to your files as they are"
  with nothing changed. When `tools/update_backend.py` sees exactly that
  transcript (and never on a guess: the stack must say the patches will not
  apply AND that no file was changed, and there must be no half-updated
  warning), it calls this tool's `run_deploy(..., apply=True)` in-process on the
  same backend folder, at this checkout's `HEAD`, instead of stopping the
  backend half. It then proves the result itself: the live files against the
  repository, and `VERSION` against the installed desktop's FileVersion. It
  passes a `skip_probes` reason - the desktop stops the supervised backend
  before the half runs, so the routes cannot answer, and the app restarts it and
  reads both versions back afterwards - and this tool prints that skip as a
  NOT-a-pass line. This tool's own refusal is reported verbatim by the in-app
  half; the app never picks this route on the hope that it will work. See
  `docs/ONE-UPDATE-FOR-BOTH.md` section 9.
- **`DEPLOY-MANIFEST` is the deploy's own content-hash record, and it is the
  strongest install evidence (2026-11-21).** `tools/update_backend.py` detects a
  deploy-managed install before anything runs; a valid manifest beside `VERSION`
  (its seal recomputing from its own `files` map) is preferred over the older
  `SOURCE-COMMIT` marker, which stays the fallback on installs deployed before
  the manifest existed. Its `verify_live_files` step also checks every listed
  live file's size+sha256 against the manifest before the usual
  `jarvis-backend/` twin compare, so a file edited or deleted after a deploy -
  including a patched base file this repository has no copy of - is a failed
  update instead of a silent claim. A manifest that is there but unreadable
  (malformed, seal no longer recomputing, or `VERSION` missing beside it) makes
  the update **refuse**: neither the patch stack (which rejects a deploy-managed
  install by construction) nor the deploy route (over a record nobody can check)
  is guessed at, and the refusal names the corrupt marker and the command that
  rewrites it (`reconcile_live_backend.py --apply`).
- `jarvis-backend/` is never copied over the live folder - it is a snapshot of
  the published base, not the runtime tree.
- A patch with **no** `DELTA_TABLE` entry is still judged by "any one pre-image-absent
  added line is present". That is strong enough to reject a re-written line, but it is
  not a byte-exact proof: a half-applied patch whose surviving lines happen to include
  one of them would read as present. The patches that must be provable - the four
  2026-10-27 ones - are carried as their own hunks with all-of-several-regions probes,
  so they are not in that class. Adding an entry is one small table edit, not new code.
- **Not measured against the owner's live folder by this change.** The new rule is
  stricter than the old one, so a dry run against the PC may now name patches that the
  old state-file fallback used to wave through; each is either genuinely absent (run
  `apply-patches.ps1`, then step 4 above) or present-but-rewritten (add a rule). The
  tests prove the decisions on temporary folders and the published base only.

## 5. The phone app's signing key: an accepted boundary, and a one-command rotation

**This is not a backend deploy step.** It is here because this is the operations
page, and because the key is the one part of the phone app's release that is a
decision rather than a build step.

**Decided 2026-10-30 (Gemini's Q4 ruling): the app keeps the shared debug
signing key while it is sideloaded onto the owner's own phone only.** It is
signed with one shared key held in the `DEBUG_KEYSTORE_B64` repository secret
(`keystore/README.md` is the key's own page), and it is never listed on Play. Its
one update path is the in-app check and download from this repository's
`client-latest` release: https only, GitHub's own hosts, and the APK's signing
certificate must match `UpdateCheck.SIGNER_SHA256` before Android's installer is
offered anything (`docs/ARCHITECTURE.md`). So the update path does not expose the
key - and it is still a shared debug key, not a release key. That is the
accepted boundary, written down rather than left implied.

**When it must be revisited** - any one of these, and "keep it" is no longer the
answer:

- the APK is distributed publicly, or handed to anyone other than the owner;
- this repository is made public together with its release assets;
- the key or the `DEBUG_KEYSTORE_B64` secret leaks. The certificate pin does not
  make a leaked key harmless: an APK signed with the same key carries the same
  pin.

**The rotation, in one command:**

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\rotate-android-signing-key.ps1 -Rotate
```

It does the key half and stops. It makes a new keystore **outside this
repository** (default `%USERPROFILE%\.jarvis\keys\debug.keystore`), reads the
alias and the password from `jarvis-client/app/build.gradle.kts` instead of
carrying them, reads the new certificate's SHA-256 back out of the new key,
writes the base64 text for the secret beside it, and prints the remaining steps
with the new fingerprint. It refuses to run without `-Rotate`, refuses to
overwrite an existing key, and refuses an output folder inside a repository. It
does not touch the secret, CI, the phone or the backend, and it publishes
nothing. `-SelfTest` runs its safety checks and makes no key; CI's
`powershell-5` job runs that.

**What the re-pair ceremony costs, exactly.** Android refuses a build signed
with a different certificate over an installed app, so the phone's copy has to
be uninstalled once - and that deletes the app's data:

- the pairing token, and the device id it carries (Keystore alias
  `jarvis_token_key`, encrypted blob in the `jarvis_secure` preferences);
- the fingerprint/PIN approval key (Keystore alias `jarvis_approval_key_v1`), so
  signed approvals are registered again on the next pairing;
- the three home-screen widget slots' saved choices (`home_widget_*` in the
  `jarvis_client` preferences); a widget already on the home screen becomes a
  dead tile to remove;
- the captured-notifications key and its preferences;
- every local preference: the saved address, appearance, menu order, the
  notification watch list, update settings and so on.

Nothing on the PC is deleted by the uninstall: memory, notes, chat history and
approvals stay, and pairing again is enough.

**One trap worth knowing before the ceremony.** The app already on the phone
pins the **old** fingerprint, so its own Download button will refuse the new
APK - that is the pin working, not a fault. Download the new APK in the phone's
browser from the release page instead, then uninstall, install it, and pair
again. The release that carries it should also carry the checked-in
`jarvis-client/RELEASE-KEY-ROTATION` flag, which makes the workflow put a
one-time-uninstall banner at the top of the release notes; delete the flag in a
later PR, after that release is out. The script prints the same steps.

**What only the owner's phone can prove:** that the new APK installs after the
uninstall, that the app starts, and that pairing again succeeds. Nothing on this
PC can prove those three, and no test can.
