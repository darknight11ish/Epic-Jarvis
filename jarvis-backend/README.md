# The base backend

**This folder is a copy of the Python program that is Jarvis on the owner's
PC, published as plain source.** It is here so that this repository can be
*cloned and run*, rather than only patched: `backend/` is the patch
directory, and a patch is only useful if you already have the thing it
patches.

    181 files copied from the owner's backend folder, 11,108,190 bytes (10.59 MB)
      175 top-level .py - 173 named jarvis_*.py, plus eval_quiz_grader.py and
        import_history.py, which are run as scripts rather than imported
      7 more files: jarvis_hud.html, jarvis-framework.toml, requirements.lock,
        quiz_grader_cases.json, quotes_corpus.json, jarvis-visual-spec.json,
        rust-crates.lock
    plus this README and this folder's .gitignore, which are not part of the copy

Most of it was already in this repository byte for byte: **160 of the 175
top-level modules** have an identical copy under `backend/` or
`backend/rebuilt/`. The other **15 exist nowhere else on Earth** - the five the
patcher edits (`jarvis_hud.py`, the entry point nothing runs without;
`jarvis_gate.py`, every approval; `jarvis_extract.py`, `jarvis_models.py`,
`jarvis_skills.py`) and the ten orphans (`jarvis_arbiter.py`,
`jarvis_content_risk.py`, `jarvis_jobs.py`, `jarvis_ledger.py`,
`jarvis_preview.py`, `jarvis_structured.py`, `jarvis_style.py`,
`jarvis_tripwire.py`, `jarvis_undo.py`, `jarvis_watch.py`) - until 2026-10-06,
when they were published here. The inventory's section 2 lists the same
fifteen, with what each one carries.

## Where it came from

Copied out of the owner's live backend folder (the path is `$BackendPath` in
`scripts/apply-patches.ps1`) on 2026-10-06, from the state measured file by
file in [docs/BACKEND-PUBLISH-INVENTORY-2026-10-06.md](../docs/BACKEND-PUBLISH-INVENTORY-2026-10-06.md).
**The live folder was only read. Nothing there was changed.**

Every file here has LF line endings, which is this repository's rule
(`.gitattributes`: `* text=auto eol=lf`). The owner's live copies have CRLF.
It is the same text either way - `backend/_where.py`'s `_same_text()` is the
comparison that decides this, and it ignores line endings.

### The exact rule, so it can be re-taken

```
every top-level *.py in the live backend folder, EXCEPT
    test_*.py             (12 files - see "What is not here")
    patch_openjarvis.py   (a tool for a different project)
    spike_sandbox.py      (an experiment)
plus these files:
    jarvis_hud.html          from jarvis-desktop/src/          (see below)
    jarvis-framework.toml    from backend/rebuilt/  - the TEMPLATE, never the live file
    requirements.lock        from backend/
    quiz_grader_cases.json   from backend/
    quotes_corpus.json       from backend/  - the local public-domain quote corpus (2026-11-05)
    rust-crates.lock         from jarvis-desktop/src-tauri/Cargo.lock
    jarvis-visual-spec.json  the owner's own copy, which is what /api/visual-spec reads
    plus, since 2026-10-23 (PWA Slice 3a), the browser page's own files, each
    flattened to its leaf name because jarvis_hud.py reads it beside itself:
        theme.css, fonts.css, and seven *.woff2 faces     from backend/static/
        lane-warning.js, hud-actions.js, hud-safety.js,   from backend/static/
        hud-edit.js, hud-presets.js,
        hud-history.js, history-actions.js (the History sidebar, 2026-10-27),
        invoke-budget.js (the shared invoke budget hud-presets.js
        imports, 2026-10-28),
        galaxy-presets.js (the Galaxy's looks, 2026-10-27),
        galaxy-cosmos.js (the Galaxy's 3D engine, 2026-10-27),
        private-speech.js,
        face-voice.js, face-moments.js, face-music.js, face-tuning.js,
        face-life.js, face-life.css (the face out of its box, 2026-12-22),
        animal-shared.js, hud-layout.js, hud-layout-store.js,
        hud-web-bridge.js (PWA Slice 2's browser bridge),
        manifest.webmanifest, sw.js and jarvis-180/192/512.png
        (PWA Slice 3b's home-screen files),
        faces.html and the scripts and stylesheet it loads - its <script src>s
        (critter-cubs.js, face-scene.js and critters-wear-gen.js since
        2026-12-22, critter-council.js, critter-music.js and critters-council-gen.js
        since 2026-12-24), face-studio.js and face-studio.css (its own window only),
        face-words.js and jarvis-link.js which its inline script imports, and
        card-words.js, replace-confirm.js, card-risk.js and status-art.js which
        jarvis-link.js imports, and motion.js which status-art.js imports
        (the browser HUD's face, 2026-10-25: the owner chose to serve it),
        three.min.js (three.js r128, MIT - the HUD's offline 3D library,
        vendored 2026-10-27 for the approved "exact Gemini cosmos" port; it is
        NOT served yet, because no page loads it: the port PR adds the page's
        <script> and its STATIC_ASSETS key together)
and one file this repository DERIVES rather than copies:
    _where.py                backend/_where.py, plus a trailer that says what it is
```

The 58 files above that are in the whitelist are the closed-world
`STATIC_ASSETS` `jarvis_hud.py` serves at `GET /theme.css`, `/fonts/*`,
`/<module>.js`, `/faces.html`, `/manifest.webmanifest`, `/sw.js` and `/icons/*`:
without them the page loads in a browser and every file it
then asks for is a 404, so the HUD arrives half-dressed with no theme, no
fonts and every shell module off. `three.min.js` (the 49th, three.js r128) is
served with them since the cosmos port added the page's own `<script>` and this
whitelist key in one change (2026-10-27) - the rule `backend/test_hud_static.py`
enforces: it refuses a whitelist entry nothing loads, and a load with no key. The browser HUD's face is the newest of the served ones:
until 2026-10-25 the page's `#reactor` iframe asked for `faces.html` and the
server's own 404 answered, so a browser painted `{"error": "not found"}` where
the red panda belongs; the owner chose to SERVE it (Option A of the HUD screen
walk) rather than drop it. This repository keeps them in
`backend/static/`; the page's real copies are in `jarvis-desktop/src/`, and
`backend/test_hud_static.py` fails if the two ever differ. They are re-taken
from `backend/static/` by this same rule (the `BESIDE` table in
`tools/gen_base_from_backend.py`), never from the live folder - a browser's
CSS and modules are this repository's, not something the owner edits.

`jarvis_hud.html` is the one file that was missing **everywhere**.
`jarvis_hud.py:2226` serves `HERE / "jarvis_hud.html"` at
`http://localhost:<port>/` and answers HTTP 500 without it, and the file was
never in the backend folder - the desktop app loaded its own bundled copy.
The copy here is `jarvis-desktop/src/jarvis_hud.html`, so a fresh clone's
front page works.

`_where.py` is not a copy of anything on the owner's PC. It is here because
`import_history.py` - which this folder carries, and which has to run from a
clone with no repository around it - imports `BACKEND` and `explain` from it.
It was kept here by hand until 2026-10-10, and by then it had gone stale: 77
lines of `SHIPPED` entries `backend/_where.py` had gained and this folder's
copy had not, with nothing to notice and nothing that would have said so. It is
now **derived**: `tools/gen_base_from_backend.py` writes it as
`backend/_where.py` followed by a trailer naming this folder as the base, and
`backend/test_base_regeneration.py` fails if the two differ by anything else.
Re-taking the folder refreshes it, so it cannot drift again.

## Re-taking the folder, and checking it is current (2026-10-11)

The rule above was followed by hand on 2026-10-06. It is now a script, so the
copy can be re-taken and can be *checked*, which is build step 3 of
[`docs/UPDATER-REDESIGN.md`](../docs/UPDATER-REDESIGN.md) section 5:

```powershell
# does this repository's jarvis-backend/ still hold what that folder produces?
py -3 tools\gen_base_from_backend.py --source "C:\path\to\the backend folder" --check

# re-take it (reads the folder above, writes only inside this repository)
py -3 tools\gen_base_from_backend.py --source "C:\path\to\the backend folder"
```

`--check` reads and writes nothing outside its own memory: exit 0 means every
file here is exactly what that folder produces, and exit 1 names every file
that is not, in both directions - a copy edited here, and a live file this
repository has never seen. The source folder is only ever read. On a machine
without the owner's folder, `backend/test_base_regeneration.py` checks the
script's *rule* against this README, on folders built for the purpose.

**A re-take is not free. Read "What a re-take costs today" below before taking
this folder again** - four things in this repository need it to be the state
*before* the newest patches, not the state after them.

### What a re-take costs today, measured (2026-10-10)

This folder is the state the patch stack leaves **at the moment it was taken**
(2026-10-06). Four things in this repository need it to be the state *before*
the newest patches, and cannot use the state after them:

* `tools/gen_tasks_patch.py` builds `backend/tasks.patch` out of this file's own
  context lines (`REAL` in that script);
* `backend/test_tasks.py` rehearses `tasks.patch` by applying it to this file;
* `backend/test_retrieve_count.py` rehearses `retrieve-count.patch` the same way;
* `backend/test_limits_settings_route.py` rehearses `limits-settings.patch` the
  same way.

Measured on 2026-10-10, by re-taking this folder from the owner's live folder
and then following the rule to the letter:

* **9 checks fail** across those three suites (`test_limits_settings_route.py` 5,
  `test_retrieve_count.py` 3, `test_tasks.py` 1). Every one is "the patch applies
  to this file", and a re-taken file already carries the patch.
* `tools/gen_tasks_patch.py` then writes a `tasks.patch` whose second hunk
  anchors on `code, out = jarvis_prompt_coach.handle_post(body)` - a line
  `prompt-coach.patch` **adds**, and that patch runs at position 128 of
  `scripts/apply-patches.ps1`'s list while `tasks.patch` runs at 124. On a fresh
  backend the line is not there yet and the patch does not apply
  (`error: patch failed: jarvis_hud.py:3684`); applied to the re-taken file it
  "succeeds" at an offset and puts a **second copy of both `/api/tasks` blocks**
  in the file (+58 lines, `Hunk #2 succeeded at 3703 (offset 19 lines)`).

So a re-take comes with a companion change: each of those four needs the text
*before* its patch, and the honest way to get it from a re-taken base is to
**reverse the patch out of the base** (a reverse that applies is itself the
proof that the base holds exactly that patch's lines) rather than to apply the
patch to it. `gen_tasks_patch.py` additionally needs its anchors chosen from the
text the stack has *at its own position*, not from the final text.

Until that is done, this folder stays the 2026-10-06 snapshot and `--check` stays
red on a machine with the owner's folder. That is why the newest routes
(`/api/attention/settings`, `/api/limits/settings`, 2026-10-08) are not in
`jarvis_hud.py` here: they reach a fresh install through the patches, which is
what this folder is for.

The one deliberate difference below is applied by the script rather than
described to it: inside one dict literal, a key written more than once keeps
its last line (which is the line CPython already keeps) and the dead earlier
lines are dropped. Every drop is printed, with its line number. That is how
this folder's `jarvis_gate.py` was made, generalised so it is not four line
numbers that mean nothing once the file has moved.

## What is NOT here, and why

* **The owner's data.** Memory, chat history, approvals, the voice print,
  cloud keys and every model file live in `~/.openjarvis`, which is outside
  the backend folder and outside this repository. The backend folder contains
  no `.db`, `.wav`, `.npy`, `.png` or `.jpg` file at all.
* **The pairing token, and any other credential.** The token is in Windows
  Credential Manager (`jarvis_token_store.py`), and `token-file.patch` writes
  it to `~/.openjarvis/token` - not to the backend folder. A scan of all 487
  files in the live folder found no real key, token, private key, personal
  email address, tailnet address, chat record, approval record, voice print
  or face image; the only hits were test literals and the name `alex`,
  which this repository already publishes.
* **The owner's live settings file.** The `jarvis-framework.toml` here is the
  template from `backend/rebuilt/`. His live one is smaller and is **missing
  23 settings the template has** - a new user given it would run with
  `[tools] enabled`, all seven `[second_card]` keys and five `[big_model]`
  keys absent, so features would be off and nothing would say why.
* **12 tests, the patcher's `_jarvis-backup-*` folders, `_jarvis-logs/`, the
  stale `.bak` and `.before-loopback` copies, the superseded Reactor Kit
  pages and the six legacy `.md` guides.** The backup folders are
  superseded revisions of security-relevant files; the log transcripts name
  the owner's absolute path 231 times; the Reactor Kit pages are read by no
  module. See the inventory's §3 and §4.

## The one deliberate difference from the author's file

Publishing this folder found a real defect in the approval gate within minutes.
`tools/check_literal_keys.py` reads every Python file in the tree for a dict
literal that writes the same key twice — silent in CPython, which keeps the
**last** one — and it had never been able to see `jarvis_gate.py`, because that
file was not in this repository. Against this folder it reported four:

| key | first written | written again | the two tiers |
|---|---|---|---|
| `draft_email` | line 265 | line 464 | `("yes", "local")` then `("yes", "outbound")` |
| `create_joplin_note` | line 268 | line 365 | both `("yes", "local")` |
| `append_logseq_journal` | line 270 | line 364 | both `("yes", "local")` |
| `send_email` | line 285 | line 458 | both `("no", "outbound")` |

**Nothing was weakened: the surviving values are the same or stricter.** For
`draft_email` the gate already treated saving a draft as `outbound` — it leaves
the PC for the owner's own mail server — which is what
[docs/INSTALL.md](../docs/INSTALL.md) and `draft-email.patch` describe; it was
the *earlier* `local` line that was dead and misleading.

**What this folder does about it:** the four dead earlier lines are removed.
Every dict literal in the file was parsed before and after and compared key by
key and value by value — all 47 of them identical — so this changes no
behaviour at all, and it is the only place this folder differs from the author's
copy.

**What still has to happen:** the author's live `jarvis_gate.py` and the
patches that add the later entries (`note-capture.patch`, `email-send.patch`,
`draft-email.patch`) still carry the duplicates, so a fresh snapshot taken from
his PC would bring them back. The real fix is to make those patches *update*
the existing entry rather than add a second one — a change to the patch stack,
deliberately not attempted here. Remove the four lines from his file first, or
re-take the snapshot after the patches are corrected.

## How it is kept true

**[backend/test_base_matches_repo.py](../backend/test_base_matches_repo.py)**
- it compares this folder file by file against `backend/` and
  `backend/rebuilt/` (the copies `apply-patches.ps1` installs), checks that the
  base's own import graph closes with nothing missing, checks the non-Python
  files are beside the code, and fails if a database, a token, a
  `__pycache__`, a patcher backup folder or the owner's live settings file is
  ever dropped in here.

That test is the point of the exercise. Without it there are two copies of
160 modules and nothing keeping them in step - and `apply-patches.ps1`
step 3 copies the repository's copy over the published one's, on the owner's
machine, every run, silently.

## What this folder is NOT - read this before trusting it

* **It is not the owner's install, and it does not change it.** The patches in
  `backend/` remain the description of *his* backend, applied by
  `apply-patches.ps1` to *his* folder. This folder is a snapshot for everyone
  else.
* **It is not proven to be the state the patch stack describes.** Reversing
  the stack off this base stops at `approval-notice.patch`, because
  `backend/rebuilt/jarvis_events.py` already contains the code that patch
  adds (inventory §1). `test_base_matches_repo.py` proves only that this
  folder matches **this repository's** copies.
* **It is not a complete install.** The AI model (Ollama) and about 64 MB of
  model and voice assets under `~/.openjarvis/models` are not here.
  [docs/INSTALL.md](../docs/INSTALL.md) covers both, and
  `backend/README.md`'s "Voice that works" covers the voice files.

## Running it, and what the patcher does to it

**`apply-patches.ps1` changes nothing here, and that is the correct result.**
Measured on 2026-10-06 against a copy of this folder: exit 0, `jarvis_hud.py`'s
SHA-256 identical before and after (`5B98F24B…A88E1D1`), and its own report
said `Checked again on the real files: all 120 patches are on` and `All 160
modules this repository ships are there and up to date`. This folder is the
state *after* the patches, so a fresh copy never needs them applied. The script
is still worth running once: it installs the Python packages, puts the settings
file in place, and runs the test suites. (It made a `_jarvis-backup-*` folder
and an `_jarvis-logs/` transcript on that run even though it changed no code —
both are in this folder's `.gitignore`, which is why they are.)

## Known follow-ups, not done in this commit

0. **`jarvis_gate.py` still carries the four duplicate dict entries on the
   author's PC and in the patches that add them** - see "The one deliberate
   difference from the author's file" above. This folder has the dead lines
   removed; the file it was copied from does not, so a fresh snapshot would
   bring them back.
1. **Three files hardcode the owner's working folder** - `jarvis_kokoro.py:576`
   (`MAKE_LINE`), `jarvis_mouth.py:267` (`PREPARE_LINE`) and
   `jarvis_live_photo_test.py:13` (a docstring) all name
   `C:\Users\alex\Documents\Claude\Open jarvis files\Desktop program`. It is
   not a credential and not a secret filename, but it is new structural
   exposure, it is broken for a stranger, and it contradicts `jarvis_scrub.py`,
   which exists in the same folder to redact exactly that string. **The fix has
   to land in `backend/jarvis_kokoro.py` and `backend/jarvis_mouth.py` first**
   and then be copied here, or `test_base_matches_repo.py` will fail on the two
   it compares.
2. **`backend/_where.py`'s `require_shipped()` and the rest of
   `backend/test_shipped_modules.py` still treat `backend/` as the only
   authority.** Now that a base exists, they should compare against it too, or
   they check this repository against itself while the base drifts.
3. **`scripts/check-backend.ps1`'s MISSING branch** still says "this repository
   does not have them either" - true of `backend/`, no longer true of the
   repository.
4. **`apply-patches.ps1` step 2 asks "already patched?" by reversing the whole
   stack**, which does not reverse off the owner's tree (inventory §7). It
   behaved correctly on this copy of the base, but the owner's own folder is the
   case that still matters, and it is worth fixing independently of this folder.
5. **Documents that still say the backend "is not in this repository"**:
   `CLAUDE.md:1112`, about fourteen lines in `backend/README.md`, and six in
   `docs/JARVIS-API.md`. `README.md` and `docs/INSTALL.md` §1.3-§1.5 were
   brought up to date with this folder.
6. **`jarvis-visual-spec.json` exists in three revisions in this repository** -
   this folder's 61,301 B (the owner's), `jarvis-desktop/src`'s 73,121 B and
   `jarvis-client/app/src/test/resources`' 75,171 B. Which one is current is a
   separate question.
7. **The 12 tests beside the owner's backend are not published.** Nothing in
   this repository runs them, and one of them (`test_speech.py`) is older and
   smaller than the copy in `backend/`.
8. **The base is not regenerated by a script.** The rule is in "The exact rule,
   so it can be re-taken" above and was followed by hand; one script that
   re-takes it and fails on a difference would be the next step. **Built
   2026-10-11: `tools/gen_base_from_backend.py` and `backend/test_base_regeneration.py`.**
   The rule above is now the script's own rule, checked against this README by
   the suite, and `--check` re-derives the folder and fails naming every file
   that differs - see "Re-taking the folder" above. **A re-take is not free,
   though:** "What a re-take costs today, measured (2026-10-10)" above names the
   four things that need this folder to be the state *before* the newest
   patches, and the 9 failing checks and one unusable `tasks.patch` a re-take
   produces until they are updated with it.
9. **`_where.py` is derived, not copied (fixed 2026-10-10).** It was kept here by
   hand, and by then it was 77 lines of `SHIPPED` entries behind
   `backend/_where.py` with nothing to notice. `tools/gen_base_from_backend.py`
   now writes it as that file plus a trailer naming this folder as the base, and
   `backend/test_base_regeneration.py` fails if the two differ by anything else.

## Licence

Covered by this repository's licence (MIT - [LICENSE](../LICENSE)), like
everything else here. Third-party components and their licences are listed in
[THIRD-PARTY-NOTICES.txt](../THIRD-PARTY-NOTICES.txt).
