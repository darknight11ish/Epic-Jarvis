"""Where the backend actually is, so the tests run on the owner's machine too.

THE PROBLEM THIS SOLVES

Every test in this directory was written assuming the backend modules sit
beside it:

    HERE = Path(__file__).resolve().parent
    sys.path.insert(0, str(HERE))
    import jarvis_memory          # only works if jarvis_memory.py is HERE

That is true in the development container, where the modules are symlinked
into this folder. It is false on the machine that actually runs Atlas, where
the backend lives somewhere like

    C:\\Users\\alex\\Documents\\Claude\\Open jarvis files\\Desktop program

and this repository is cloned somewhere else entirely. So the suites could be
run by one person in one place, which is the opposite of what a test is for —
and `apply-patches.ps1` offered to run them straight after patching, which
would have produced eighteen import errors that look exactly like the patches
having broken something.

TWO ROOTS, NOT ONE

The tests need two different places and were using `HERE` for both:

    BACKEND   the Python modules being tested. Elsewhere, on a real install.
    REPO      this repository: the patches, and the desktop client source
              that several tests read to check a route has a caller.

`REPO` is always the parent of this file's directory — the tests live in the
repo, so that cannot be wrong. `BACKEND` is `JARVIS_BACKEND` if it is set,
and otherwise this directory, which keeps the container working exactly as
before with no flag.

USAGE

    from _where import BACKEND, REPO

    HUD = BACKEND / "jarvis_hud.py"          # a backend source file
    BRAIN_JS = REPO / "jarvis-desktop" / "src" / "brain.js"

Importing this module also puts `BACKEND` on `sys.path`, so `import
jarvis_memory` works without each test repeating it.
"""
from __future__ import annotations

import inspect as _inspect
import os
import sys
from pathlib import Path

# Python < 3.10 compatibility: Path.write_text did not accept newline.
#
# The probe used to be `Path("").write_text("", newline="\n")`, which asks the
# filesystem rather than the signature: `Path("")` is the current directory,
# so opening it for writing raises IsADirectoryError or PermissionError, never
# the TypeError being tested for. On a Python 3.9 machine the shim therefore
# never installed, and all 84 `write_text(..., newline=...)` call sites raised
# TypeError. Asking the signature directly cannot be defeated by a permission
# or a path, and it never touches a file.
if "newline" in _inspect.signature(Path.write_text).parameters:
    pass
else:
    _orig_write_text = Path.write_text

    def _compat_write_text(self, data, encoding=None, errors=None, newline=None):
        if newline is not None:
            with self.open(mode="w", encoding=encoding, errors=errors, newline=newline) as f:
                return f.write(data)
        return _orig_write_text(self, data, encoding=encoding, errors=errors)

    Path.write_text = _compat_write_text

# A SUITE'S OWN OUTPUT, CARRIED BY A WINDOWS CONSOLE TOO.
#
# A Windows console - and a pipe - defaults Python's stdout to the machine's
# ANSI code page (cp1252 here), and 56 suites print a character it cannot
# encode: a curly quote from a fixture, an em dash, the Cyrillic host
# test_youtube.py refuses. The print raises UnicodeEncodeError INSIDE the
# suite, so a check that passed is reported as a failing suite. run_suites.py
# sets PYTHONIOENCODING for its children for exactly this reason (its own
# docstring documents the class) and scripts/apply-patches.ps1 asks for it
# too - but a bare `python backend\test_wakeword.py`, which is how one suite
# gets run by hand, has neither.
#
# Measured 2026-10-10, test_wakeword.py direct in this checkout: 101 passed,
# 1 failed, exit 1 without this, and 121 passed, 0 failed, 1 skipped with
# PYTHONIOENCODING=utf-8 - the exception abandoned one check twenty checks
# early. Every suite imports this module, so the fix belongs here once rather
# than in each of the 56 files, which is how such a line gets rediscovered one
# suite at a time. tools/check_tutorial_places.py sets its two streams the
# same way for the same reason; there the check IS the process, so nobody can
# set the variable for it. A character the console cannot draw is replaced
# rather than fatal.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError, ValueError):
        # Not a text stream (a suite's own capture, a closed pipe): nothing to
        # reconfigure, and never a reason for an import to fail.
        pass
del _stream

_HERE = Path(__file__).resolve().parent

#: This repository. The tests are in it, so its location is never in doubt.
REPO = _HERE.parent

#: The folder holding jarvis_hud.py, jarvis_memory.py and the rest.
#:
#: Set JARVIS_BACKEND to run the suites against a real install:
#:
#:     $env:JARVIS_BACKEND = "C:\\...\\Desktop program"; python backend\\test_memory_safety.py
#:
#: Unset, it is this directory - which is where the dev container symlinks
#: them, so nothing there needs the variable.
BACKEND = Path(os.environ.get("JARVIS_BACKEND") or _HERE).resolve()


# --------------------------------------------------------------------------
#   ONE STAGING ROOT FOR A DIRECT RUN (2026-10-11)
# --------------------------------------------------------------------------
#
# THE HALF OF THE LEAK #261 LEFT. That work closed the SWEEP path: a run of
# `backend/run_suites.py` stages one `jarvis-sweep-<rand>` root, points
# TMPDIR/TEMP/TMP into it, and removes it in a `finally`. But suites are run
# DIRECTLY too - `python backend/<suite>.py`, which is how every teammate works
# and what the briefs instruct - and then nothing owns their scratch. Nearly
# every suite in this folder makes its own `jarvis-<suite>-<rand>` at import
# time with `tempfile.mkdtemp` and never removes it: one folder per suite per
# run. Measured 2026-10-11: 1,663 `jarvis-*` folders under %TEMP% and growing
# (581 at 02:20 the same night), against 20,633 reaching 123.6 GB the night
# this started.
#
# WHAT THIS DOES, and it is deliberately the SAME machinery, not a second one:
# a direct run claims ONE `jarvis-direct-<rand>` root with run_suites.claim()
# (so it carries `_owner.json` and an exclusive lock, and a killed run's root
# is recognisable and reapable by run_suites.reap_orphans), points
# TMPDIR/TEMP/TMP - and `tempfile.tempdir`, which is cached on first use - into
# `<root>/tmp`, and removes the whole root from an `atexit` handler that closes
# the lock FIRST (on Windows a file this process still holds open cannot be
# deleted, which is how a folder gets left behind whole).
#
# WHY IT DOES NOT REAP. Reaping here would delete the folders that are already
# on the machine - most of the 1,663 carry no marker and are over a day old -
# and cleaning %TEMP% while agents run is how tonight's damage happened. The
# reaper stays where #261 put it, on the sweep path, and a killed direct run's
# marked root is collected there.
#
# INSIDE A SWEEP IT DOES NOTHING: the sweep owns the root already, and TMPDIR
# is `<sweep>/tmp`.
def _stage_a_direct_run() -> None:
    """Never raises: a suite must still run if this cannot. A failure here
    leaves the old behaviour (folders under %TEMP%), not a broken suite."""
    try:
        if str(os.environ.get("JARVIS_NO_DIRECT_STAGE") or "") == "1":
            return
        import atexit
        import tempfile

        here = Path(tempfile.gettempdir())
        try:
            import run_suites as _R
        except Exception:
            return
        # Already inside a sweep: `<sweep>/tmp`, or `<sweep>/state-K/tmp` for
        # a `--jobs` worker. Its root owns this already.
        owner = here.parent
        if owner.name.startswith(_R.STATE_NAME + "-"):
            owner = owner.parent
        if here.name == _R.SUITE_TEMP_NAME and _R.REAPABLE.match(owner.name or ""):
            return
        root = Path(tempfile.mkdtemp(prefix=_R.DIRECT_PREFIX, dir=str(here)))
        lock = _R.claim(root, "direct")
        if lock is None:
            return
        inner = root / _R.SUITE_TEMP_NAME
        inner.mkdir(parents=True, exist_ok=True)
        for _k in ("TMPDIR", "TEMP", "TMP"):
            os.environ[_k] = str(inner)
        # tempfile caches the answer on its first use, and a suite's own
        # mkdtemp may already have run by now in an odd import order.
        tempfile.tempdir = str(inner)

        def _done() -> None:
            try:
                os.close(lock)
            except Exception:
                pass
            try:
                _R.remove_tree(root, "direct suite run")
            except Exception:
                pass

        atexit.register(_done)
    except Exception:
        return


_stage_a_direct_run()

#: Every suite imports this file. A suite run on the owner's PC (with
#: JARVIS_BACKEND set, or by apply-patches.ps1) must never write the made-up
#: conversations it runs into the owner's real chat history: the modules that
#: keep a finished conversation there on their own (jarvis_chatbot's
#: keep_in_history) keep nothing while this is set. A suite that tests the
#: keeping hands in its own ChatLog.
os.environ["JARVIS_SUITE_RUNNING"] = "1"

# Prepended, not appended: if a stale copy of a module is ever left in this
# folder, the one in BACKEND is the one under test and must win.
_b = str(BACKEND)
if _b in sys.path:
    sys.path.remove(_b)
sys.path.insert(0, _b)

#: The ten modules this repository ships WHOLE, as this checkout holds them:
#: `backend/rebuilt/`. APPENDED, never prepended - a copy in BACKEND is the one
#: under test and must win (see `_b` above).
_REBUILT = _HERE / "rebuilt"

# WHY THIS LINE IS HERE, AND WHY IT IS NOT IN EVERY SUITE.
# On the owner's PC, apply-patches.ps1 flattens these ten BESIDE jarvis_hud.py;
# run_suites.py flattens them into the staged backend it hands every suite. In
# both of those `import jarvis_memory` just works. A suite run straight out of a
# clone (JARVIS_BACKEND unset - `python backend/test_x.py`, which is how the
# owner runs them) has neither: this folder holds the patches and the tests, and
# `rebuilt/` holds the ONLY copy of those ten modules that exists anywhere. So
# 110 suites already carry the same line themselves, in FOUR spellings
# (`append(str(HERE / "rebuilt"))` x51, `insert(0, ...)` x32, `insert(1, ...)`
# x14, `append(str(REPO / "backend" / "rebuilt"))` x14). The six that forgot it
# died at `ModuleNotFoundError: No module named 'jarvis_memory'` before a single
# check could run - which is how this drift is found: one suite at a time, by
# whoever runs the next one. This module already owns sys.path (its docstring
# above says putting `BACKEND` on it is so "`import jarvis_memory` works without
# each test repeating it"), so the missing half lives here too, once. A suite
# that needs these modules FIRST still says so itself - `test_rebuilt.py` tests
# the rebuilt copies and puts them at the front - and for everyone else BACKEND's
# copy still wins.
if _REBUILT.is_dir() and str(_REBUILT) not in sys.path:
    sys.path.append(str(_REBUILT))

#: `jarvis_models.py` is one of the owner's own files: it lives in the published
#: base (`jarvis-backend/`) and in his backend folder, and this folder has never
#: carried it (`backend/.gitignore` refuses it). Shipped modules now ask
#: `jarvis_models.ollama_url_on_this_pc()` for the ONE address the chat uses
#: (2026-11-18), so a suite that imports one of them needs that module
#: importable even in a bare checkout.
#:
#: ONE FILE IS EXPOSED, NOT THE BASE FOLDER, and that is deliberate. Appending
#: `jarvis-backend/` would make `jarvis_gate.py` and the other owner files
#: importable in every suite, and `backend/test_decision_lab.py` proves
#: `jarvis_gate` is NOT in `sys.modules` in a run with no owner files; measured
#: on 2026-11-18, that append made its taint check fail. Nor is the module
#: imported here: `jarvis_models` runs `import jarvis_framework`, which fixes its
#: config folder at import time, and suites set `OPENJARVIS_CONFIG_DIR` after
#: this module is imported - the eager version made
#: `backend/test_approval_sign.py` fail five device checks. So a throwaway folder
#: holding just `jarvis_models.py` is appended, created inside this run's own
#: staging root (`_stage_a_direct_run` above points `tempfile` there), so the
#: folder goes when the run does and the import happens where it is needed.
_ONE_MODULE = Path(_b) / "jarvis_models.py"
if not _ONE_MODULE.is_file():
    _BASE_MODELS = REPO / "jarvis-backend" / "jarvis_models.py"
    if _BASE_MODELS.is_file():
        try:
            import shutil as _shutil
            import tempfile as _tempfile
            _models_dir = Path(_tempfile.mkdtemp(prefix="jarvis-models-"))
            _shutil.copy2(_BASE_MODELS, _models_dir / "jarvis_models.py")
            sys.path.append(str(_models_dir))
        except Exception:                                    # noqa: BLE001
            pass


def missing(*names: str) -> list[str]:
    """Which of these backend files are not where BACKEND says they are.

    Tests call this to skip honestly rather than fail. A suite reporting
    "jarvis_hud.py is not in <path>" is a configuration problem; the same
    suite reporting nine assertion failures looks like the patches broke the
    product, which is the wrong thing to be told after applying them.
    """
    return [n for n in names if not (BACKEND / n).is_file()]


def explain() -> str:
    """One line a person can act on, for when a file is not there."""
    where = "JARVIS_BACKEND" if os.environ.get("JARVIS_BACKEND") else "this folder"
    return (f"Backend modules were looked for in {BACKEND} ({where}). "
            f"Set JARVIS_BACKEND to the folder holding jarvis_hud.py.")


def hud_block(start: str, end: str) -> tuple:
    """(the text between `start` and `end` in the patched jarvis_hud.py, where
    it came from) - or (None, why this run cannot have it).

    WHY THIS IS HERE AND NOT IN ONE SUITE. jarvis_hud.py is the entry point
    scripts/apply-patches.ps1 edits IN PLACE (it is never copied), so a clone's
    backend/ does not hold it and `SRC = BACKEND / "jarvis_hud.py"` died as a
    FileNotFoundError before a single check. Seven suites read it; one of them,
    test_appearance.py, only ever looks at ONE self-contained block of it, and
    that block is the text the patch stack itself writes. So the block is what
    this returns, from whichever of the two this run can honestly use:

      * BACKEND's own jarvis_hud.py when it is there - the file the backend
        runs, and the only thing a check that reads the SURROUNDING file may
        use. Anything asking "is this route still wired up in main()" needs
        the owner's own lines, which no stand-in holds; those suites say so
        and skip instead (a stand-in that made such a check pass would be the
        patch grading itself).
      * otherwise, in repo mode only (no JARVIS_BACKEND), the patch stack's
        own text for it (`_stack.stand_in`, which walks every patch
        apply-patches.ps1 applies, in order). Ten suites already lift real
        code out of that stand-in - test_chat_log.py, test_temporary_chat.py,
        test_tidy.py, eval_learner.py and the rest - so this is the project's
        own way of driving patch-written code in a clone, not a new one.

    IT REFUSES A BLOCK THE STACK COULD NOT REBUILD WHOLE. `_stack` leaves a
    "# gap" where the owner's own lines between two hunks are missing, so a
    block with a gap in it is part real, part absent, and a suite that drove
    it would be testing a fragment. The block must also compile. Both are
    returned as the reason, so the caller skips saying which and why - never a
    pass, and never a traceback.
    """
    path = BACKEND / "jarvis_hud.py"
    if path.is_file():
        src, where = path.read_text(encoding="utf-8"), str(path)
    elif os.environ.get("JARVIS_BACKEND"):
        # A run that NAMES a backend: a file missing from it is that install's
        # problem and is said so, not papered over with the stack's text.
        return None, (f"jarvis_hud.py is not in {BACKEND}, which JARVIS_BACKEND "
                      f"names, and the patcher edits it in place. {explain()}")
    else:
        import _stack                                   # beside this file
        src, log = _stack.stand_in("jarvis_hud.py")
        if src is None:
            return None, ("the patch stack could not build jarvis_hud.py: "
                          + "; ".join(log[-2:]))
        where = "the patch stack's own text for it, from backend/_stack.py"
    try:
        block = src[src.index(start):src.index(end)]
    except ValueError:
        return None, (f"jarvis_hud.py ({where}) does not hold both `{start}` and "
                      f"`{end}`")
    if any(line.startswith("# gap") for line in block.splitlines()):
        return None, (f"the stand-in has a gap between `{start}` and `{end}`: the "
                      f"owner's own lines are missing there, so this block is not "
                      f"all real and a check that drove it would prove nothing")
    try:
        compile(block, f"<jarvis_hud.py {start!r}>", "exec")
    except SyntaxError as exc:
        return None, (f"the block from `{start}` to `{end}` in jarvis_hud.py "
                      f"({where}) does not compile: {exc.msg} (line {exc.lineno})")
    return block, where


#: Modules this repository ships WHOLE, for the owner's backend folder:
#: apply-patches.ps1 copies each one beside jarvis_hud.py (a "rebuilt/" entry
#: lands there too, by file name). Every import of one of these is wrapped,
#: so a backend without the file runs - with that feature quietly off.
#:
#: The SAME list, in the same order, as `$SHIPPED` in scripts/apply-patches.ps1.
#: test_shipped_modules.py fails if they differ, and if any module a shipped
#: file or a patch imports is in neither this list nor its exemptions. This
#: tuple once lagged the script by seven modules and the script once lagged
#: jarvis_agent.py by seven more.
SHIPPED = (
    # the ten rebuilt modules
    "rebuilt/jarvis_compute.py", "rebuilt/jarvis_events.py",
    "rebuilt/jarvis_framework.py", "rebuilt/jarvis_initiative.py",
    "rebuilt/jarvis_memory.py", "rebuilt/jarvis_power.py",
    "rebuilt/jarvis_recall.py", "rebuilt/jarvis_router.py",
    "rebuilt/jarvis_sleep.py", "rebuilt/jarvis_voice.py",
    # modules the patches call
    "jarvis_intake.py", "jarvis_feedback.py", "jarvis_skill_discovery.py",
    "jarvis_speed.py", "jarvis_owned_tables.py", "jarvis_agent.py",
    "jarvis_voice_enroll.py",
    # The private corrections notebook (2026-12-08): off unless
    # `[learning] keep_corrections` is "on"; nothing calls it yet - no patch
    "jarvis_corrections.py",
    # The Trigger, Instruction, Pitfall playbook (2026-12-12): notes from the
    # owner's corrections, proposed by the overnight tidy behind `[learning]
    # playbook` (off), live only after the owner keeps one and a regression run
    # passes; its notes live in corrections.db - no patch
    "jarvis_playbook.py",
    # Private add-ons (2026-12-15): where the owner's own skills, plug-ins and
    # files live, backed up and never on GitHub; a read-only listing and the
    # chat answer; jarvis_plugins.py and jarvis_backup.py ask it - no patch
    "jarvis_private_addons.py",
    # "Teach me" tutor core (2026-12-09): off unless `[tutor] enabled` is "on"; nothing
    # calls it yet - no patch
    "jarvis_tutor.py",
    # The three "teach me" choices the owner sets once (chunk size, hints, depth), kept
    # in tutor-prefs.json; GET/POST /api/tutor-settings come from its own install(),
    # called by plugins/ready/tutor-settings - no patch. Cardless; changes no marking.
    "jarvis_tutor_prefs.py",
    # Draft-only messaging core (2026-12-09): off unless `[messaging] enabled` is "on"; nothing
    # calls it yet - no patch
    "jarvis_messaging.py",
    # Job-search helper core (2026-12-09): off unless `[jobs] enabled` is "on"; vault, truth guard, posting scan,
    # tracker; nothing calls it yet - no patch
    "jarvis_job_hunt.py",
    # Job shortlist (2026-12-10): paste mode ranks pasted postings, feeds mode has parsers only;
    # off unless `[jobs] shortlist` is set
    "jarvis_job_shortlist.py",
    # Job page reading (2026-12-11): ONE approval card per page, then one guarded GET and a
    # plain-words check; reached by the chat door in jarvis_quick - no patch
    "jarvis_job_read.py",
    # Cover letter and Word files for the job helper (2026-12-11): local model, truth guard, then the
    # office module's own card; reached by the chat door in jarvis_quick - no patch
    "jarvis_job_files.py",
    # Progress updates to the phone (2026-12-11): short fixed lines through the owner's own ntfy server,
    # Tailscale-only, off unless `[progress_push] enabled`; reached by jarvis_tasks and the chat door - no patch
    "jarvis_phone_updates.py",
    # Deep research (2026-12-12): a report with sources behind TWO approval cards (search words, then
    # pages); the local model writes it and every quote is checked; reached by the chat door - no patch
    "jarvis_deep_research.py",
    # Helpers (2026-12-19): Atlas splits one long job into a few pieces behind ONE approval card;
    # each helper only reads, runs one after another on the loaded model; reached by the chat door - no patch
    "jarvis_helpers.py",
    # Photo search (2026-12-12): descriptions of the owner's own photos folder, written by the Pictures
    # lane after the screen-safety door, searched on this PC; off by default; chat door - no patch
    "jarvis_photo_search.py",
    "jarvis_reading_log.py",
    "jarvis_chat_notes.py",
    "jarvis_mail_notes.py",
    # Audio episodes (2026-12-12): a script written by the everyday model and read by Atlas's own
    # voice, saved as a new .wav and .txt on this PC; chat door - no patch
    "jarvis_audio_episode.py",
    # Wake my PC (2026-12-12): reads this PC's own network card address for the phone's wake-up
    # signal and says the setup steps; changes nothing; chat door - no patch
    "jarvis_wake_pc.py",
    # Tailscale by chat (2026-12-25): reads Tailscale's state and the phone address; changes
    # nothing; chat door - no patch
    "jarvis_private_link.py",
    # Booking and buying (2026-12-12): four ways of paying, each with its own switch; one card per
    # purchase; Atlas hands over the shop's link and pays nothing itself yet; chat door - no patch
    "jarvis_payments.py",
    # The right fact at the right moment (2026-12-12): saved facts on the morning brief's 2-minute
    # prep cards; reads saved facts only, no model, no write; jarvis_briefing.live_deps - no patch
    "jarvis_prep_facts.py",
    # Screen history (2026-12-12): off by default, words only, encrypted on this PC.
    "jarvis_screen_history.py",
    # Model comparison (2026-12-10): speed, context-size accuracy, plain answers and tool use for several
    # local models, saved dated; nothing calls it yet - no patch
    "jarvis_model_compare.py",
    # Office helpers core (2026-12-09): new .xlsx/.docx/.pptx from text, preview then approved write; off
    # unless `[office] enabled` is "on"; nothing calls it yet - no patch
    "jarvis_office.py",
    # Recording transcripts (2026-12-12): one recording in a listed folder into ONE new transcript
    # file beside it, after one card; reached through my_files' `transcribe` - no patch
    "jarvis_transcripts.py",
    "jarvis_file_cleaner.py",
    "jarvis_screenshot_words.py",
    # Screenshots never go to a cloud model (2026-12-27): fingerprints of screenshot words, asked by the
    # outgoing check, the router and Live before anything leaves - no patch
    "jarvis_screenshot_lock.py",
    # Atlas's trash bin (2026-12-13): anything Atlas deletes waits there for the owner's keep time
    # (default, per type, per item), then goes for good; GET/POST /api/trash from its own install(),
    # called by plugins/ready/trash - no patch; hourly look on jarvis_schedule
    "jarvis_trash.py",
    # The roadmap (2026-12-16): ideas from docs/roadmap, chat and both apps,
    # plugins/ready/roadmap, no patch
    "jarvis_roadmap.py",
    # Memory lock (2026-12-11, DEF-055): memory.db can be locked as a whole file (SQLCipher); off unless
    # `[memory] encrypt` is on; jarvis_memory.py opens through it - no patch
    "jarvis_sealed_db.py",
    # Check-ins you write yourself (2026-12-12): GET/POST /api/checkin-list from its own install(), called by
    # plugins/ready/checkin-list - no patch. Off by default; one "ask" card to turn it on, off at once.
    "jarvis_checkin_list.py",

    # Promise reminders (2026-12-13): GET/POST /api/promise from its own install(), called by plugins/ready/promise-offer
    # - no patch. OFFERS a reminder when the owner promises something on a day in chat; only the owner's tap sets one.
    "jarvis_promise.py",
    # When Atlas speaks up by itself (2026-12-24): GET/POST /api/offers from its own install(), called by
    # plugins/ready/offers - no patch. One offer a day for everything; a button only types words for the owner.
    "jarvis_offers.py",
    # Loose ends (2026-12-24): GET/POST /api/loose-ends from its own install(), called by
    # plugins/ready/loose-ends - no patch. One quiet list; nothing on it runs or approves anything.
    "jarvis_loose_ends.py",
    # "Catch me up on this chat" (2026-12-26): answered by the fast path, no route and no patch. The model on this PC
    # sums up one saved chat, only when asked.
    "jarvis_catch_up.py",
    # The lock card (2026-12-11): GET/POST /api/lock from its own install(), called by plugins/ready/lock-settings
    # - no patch. One "ask" card per change; the change is made when Atlas next starts.
    "jarvis_lock_card.py",
    # Job-application prefill core (2026-12-09): Greenhouse only, needs `[jobs] prefill` "on" too; types, never submits;
    # nothing calls it yet - no patch
    "jarvis_job_prefill.py",
    # --- 2026-10-18: the voice-training redesign (phrases, condition rounds,
    # live adaptation rules, per-condition measured thresholds, held-out
    # EER/FRR). Local numbers only; the apps' training screens read it via
    # jarvis_voice_enroll.state()["training"].
    "jarvis_voice_training.py",
    "jarvis_speech.py",
    "jarvis_task_control.py", "jarvis_note_capture.py", "jarvis_power_switch.py",
    "jarvis_wakeword.py",
    "jarvis_token_store.py",
    "jarvis_second_card.py",
    "jarvis_wiki.py",
    "jarvis_big_model.py",
    "jarvis_turn.py", "jarvis_wakebank.py", "jarvis_stopword.py",
    "jarvis_local_http.py", "jarvis_child_env.py",
    # the price radar's source readers (2026-10-21, F2 scaffold): local
    # SearXNG price mentions + the dual-persona steering probe. No route yet;
    # jarvis_price_radar.py installs it (lazily, switch on) as its F2 sources.
    "jarvis_price_sources.py",
    # "Track the price of X" (2026-12-15): one product, several shops, a price
    # history in price-radar.db and one alert per drop - a "tell me when" of
    # its own source, imported by jarvis_tellme.py; one card per watch - no patch
    "jarvis_price_watch.py",
    "jarvis_voices.py", "jarvis_f5_worker.py",
    # the VoiceStudio sidecar CLIENT: HTTP to 127.0.0.1:11439 only, stdlib
    # plus this repository's proxy-free opener. No AGPL code, no route, no
    # import of its program, no weights; OFF by default behind
    # [voicestudio] enabled = false. Nothing calls it yet - the speaking
    # voice is the next slice (docs/VOICESTUDIO.md).
    "jarvis_voicestudio.py",
    # which Kokoro voice pack is installed, its voices by name, the pinned
    # v1.0 download: jarvis_voices.py imports it (no patch)
    "jarvis_kokoro.py",
    "jarvis_bakeoff.py",
    "jarvis_learning_switch.py",
    "jarvis_voicebank.py",
    "jarvis_voice_flow.py",
    "jarvis_polish.py",                  # Talk-to-type, polished: jarvis_speech.hear() calls it (2026-12-02)
    # "Write Like Me": how the owner writes, measured from his own words, with
    # names and numbers stripped before anything reaches a model. Its own
    # voiceprint.db, every write guarded by jarvis_scrub, and its routes come
    # from plugins/ready/voiceprint - no patch
    "jarvis_voiceprint.py",
    # the animals' mouths timed by Kokoro itself: jarvis_speech.py calls it
    "jarvis_mouth.py",
    "jarvis_chat_log.py",
    # "Paste guard" (feasibility I115): masks a pasted password, PIN or
    # one-time code before jarvis_chat_log.py writes a message to the
    # encrypted database - reuses jarvis_sensitive.py's and
    # jarvis_mail_mask.py's own pattern shapes, its own small variant
    "jarvis_paste_guard.py",
    "jarvis_auto_learn.py",
    "jarvis_sensitive.py",
    "jarvis_past.py",
    "jarvis_entities.py",
    "jarvis_profiles.py", "jarvis_hardware.py",
    # the five work setups - combinations of local models for a kind of work,
    # each explained in plain words before the owner starts, and the pure
    # offer that reads the owner's own words (work.patch). It switches
    # nothing: every model change is still the existing card.
    "jarvis_work.py",
    "jarvis_scrub.py",
    # The one connection class that CLOSES when its `with` block ends, shared
    # by jarvis_schedule.py, jarvis_goals.py and jarvis_projects.py
    # (2026-10-08: the WinError 32 "schedule.json is being used by another
    # process" failure, fixed by hand three times before it was shared).
    "jarvis_sqlite.py",
    # The ONE careful read and save for small settings files: a damaged one is
    # kept and never saved over, and every writer of the main settings file
    # shares its lock (2027-01-01).
    "jarvis_safe_file.py",
    "jarvis_schedule.py", "jarvis_quick.py",
    # The ONE "Coming up" read both apps use (jarvis_schedule_upcoming.py,
    # 2026-11-30, PR-S2): today / tomorrow / this week / overdue, behind
    # GET /api/schedule/upcoming (schedule-upcoming.patch). Read-only; no
    # card, no write, and it imports the scheduler lazily.
    "jarvis_schedule_upcoming.py",
    # "what changed in your last update?" answered from the record (2026-11-07):
    # generated from CHANGELOG.md + changelog.d/ by tools/gen_recent_changes.py,
    # because the live backend folder carries neither file. jarvis_quick.py's
    # chat fast path and jarvis_agent.py's self portrait read it; no route.
    "jarvis_recent_changes.py",
    # The facts a question about Atlas is about, handed to the model
    # (jarvis_agent.py) and the dated "what is new" list (jarvis_quick.py).
    "jarvis_atlas_facts.py",
    # The dated "What's new" log: Atlas's own changes plus the skills and
    # plug-ins the owner added. jarvis_brain_reads.py and
    # jarvis_atlas_facts.py read it; no route and no patch of its own.
    "jarvis_changelog.py",
    # "open"/"adjust" any setting by voice or chat (2026-09-27): jarvis_quick.py
    # (already SHIPPED, above) is the only importer - no patch of its own.
    "jarvis_settings_registry.py",
    # The setup questionnaire (owner, 2026-10-20; design
    # .dsh-scratch/DESIGN-SETUP-QUESTIONNAIRE-2026-10-20.md): a guided path
    # through the settings that already exist - GET /api/setup,
    # POST /api/setup/plan, POST /api/setup/apply (setup.patch). It calls the
    # registry's own setters and writes one answers file.
    "jarvis_setup.py",
    "jarvis_standby_schedule.py",
    "jarvis_backoff.py", "jarvis_briefing.py",
    "jarvis_reach.py",
    "jarvis_owner_check.py",
    "jarvis_manner.py",
    # Chat co-creation of a personality (2026-10-25): "make me a personality
    # like ..." drafts it with the LOCAL model inside the conversation and
    # "save it" stores it through jarvis_manner's own save path. Called from
    # jarvis_quick.py's chat fast path; no route of its own, no patch.
    "jarvis_personality_creator.py",
    # The Anti-Slop filter (2026-10-28): `miqdadbadjuber/anti-slop` v3.2.23
    # (MIT) distilled into one shipped module - a compact prompt block scoped by
    # the owner's copy/code/ui switches, a deterministic em-dash and
    # code-comment scrub, and a HIGH/MEDIUM/LOW auditor for R-02, R-10, R-13,
    # R-15, R-16, R-25 (unrounded), R-26, R-32 and antislop-code. Its routes
    # (GET/POST /api/antislop, POST /api/antislop/audit) come from its own
    # install(), called by plugins/ready/antislop - no patch of its own. A
    # cardless preference either way, like the prompt coach.
    "jarvis_antislop.py",
    # The typed answer's layout (2026-11-25): auto / bullets / prose in one
    # file beside manner.json, changed from the desktop's Settings picker or
    # from a chat sentence, and a note jarvis_agent.py puts just before the
    # newest question on a TYPED turn (never a spoken one, whose note forbids
    # lists). GET/POST /api/answer-style come from its own install(), called by
    # the ready plug-in plugins/ready/answer-style - no patch of its own, the
    # same shape the read-aloud switch took. A cardless preference either way.
    "jarvis_answer_style.py",
    # The coaching dial and pause (2026-12-12): off / gentle / firm, and a
    # pause, for the owner's own habit and goal nudges - one file beside
    # manner.json. GET/POST /api/coaching come from its own install(), called
    # by the ready plug-in plugins/ready/coaching - no patch of its own.
    # jarvis_schedule.py and jarvis_goals.py read it lazily. Cardless.
    "jarvis_coaching.py",
    # Watching a YouTube video together (2026-12-23): follows the captions in
    # step with the video, answers about it, and hands a part of it to the quiz,
    # the lesson or the study notes. GET/POST /api/watch-along come from its own
    # install(), called by plugins/ready/watch-along - no patch of its own.
    # jarvis_agent.py and jarvis_quick.py read it lazily.
    "jarvis_watch_along.py",
    # The Story desk (2026-12-25): a family's recordings, transcripts, profiles and
    # pages, on this PC only. GET/POST /api/stories come from jarvis_story_desk's own
    # install(), called by plugins/ready/story-desk - no patch of its own.
    # jarvis_story_people.py is its other half (profiles and help with asking), and
    # jarvis_story_cover.py builds a book cover prompt the person copies; it sends nothing.
    # jarvis_story_publish.py is help getting family copies printed; it orders nothing.
    # jarvis_story_book.py is "See it as a book": the pages laid out, and a PDF of them.
    # View copy (2026-12-26): one locked file of what was ticked, behind one card.
    # GET/POST /api/view_copy come from its own install(), called by
    # plugins/ready/view-copy - no patch of its own.
    "jarvis_view_copy.py",
    # The PC card for the subscription list and Facebook drafts (2026-12-26):
    # GET/POST /api/my_lists from its own install(), called by plugins/ready/my-lists.
    "jarvis_my_lists.py",
    # jarvis_story_typing.py (2026-12-26) types out a photo of a handwritten page with a
    # model on this PC, and saves the words beside the photo.
    "jarvis_story_desk.py",
    "jarvis_story_people.py",
    "jarvis_story_cover.py",
    "jarvis_story_publish.py",
    "jarvis_story_book.py",
    "jarvis_story_typing.py",
    # The face reacting to what you talk about (2026-12-24): reads Atlas's own
    # finished answer by fixed rules and sends one word, "laugh", "cheer" or
    # "soft". No route, no patch, no model, nothing kept. jarvis_agent.py and
    # jarvis_face_extras.py read it lazily.
    "jarvis_chat_react.py",
    "jarvis_emoji.py",        # emojis in chats: marks, reply emojis, reactions (2026-12-26)
    # The "About you" card and the style card (2026-12-06, design: the project
    # doc about-you-card-design-2026-12-06): plain lines built by fixed rules
    # from facts the owner approved, kept in about-card.json, off until the
    # owner turns it on, each draft waiting for their yes. Not yet read by
    # the chat (that is the next pull request), so nothing the model sees
    # changes. No patch, no card of its own, no model call.
    "jarvis_about_card.py",
    # The learn-you self-check (2026-12-06, "Measure it on you first"): up to 40
    # questions made from the owner's own facts, the memory asked what it would
    # hand the model for each, a numbers-only score file. Run from
    # tools/self_check.py; no route, no screen, no model call, writes nothing
    # to memory or chat history.
    "jarvis_self_check.py",
    # The cloud answer check and "what leaves" preview (2026-12-11): pure functions, no socket, no file.
    "jarvis_cloud_check.py",
    # A cloud setting for each kind of help, and "yes for this session" (2026-12-19).
    "jarvis_cloud_kinds.py",
    "jarvis_job_check.py",
    "jarvis_repo_rating.py",
    # The automatic read-aloud switch (2026-11-07): ON by default, so the big
    # HUD window reads finished answers aloud exactly as before; OFF at once,
    # by the Settings switch or by saying "stop reading your replies out loud"
    # in chat or Atlas Live. GET/POST /api/read-aloud come from its own
    # install(), called by plugins/ready/read-aloud - no patch of its own. No
    # card either way: OFF removes speech and ON restores the shipped default,
    # and the private-speech rule still keeps a private answer on screen. A
    # model answer can never toggle it: there is no model tool and no route the
    # model reaches.
    "jarvis_read_aloud.py",
    "jarvis_mic_press.py",
    # The Atlas-owned local calendar (2026-10-29): the owner's own events in
    # `calendar.db`, ON when no settings file says otherwise, OFF keeps every
    # row. GET /api/calendar and the three writes come from its own install(),
    # called by plugins/ready/jarvis-calendar - no patch of its own. The three
    # writes are cardless by the owner's 2026-10-29 ruling (one event, no bulk,
    # ids-only audit), recorded in decisions.d/ and ARCHITECTURE's cardless
    # table.
    "jarvis_local_calendar.py",
    "jarvis_card_words.py",
    # The approval card's short summary and the "Start short" / "Always show
    # everything" choice (the owner's request of 2026-10-09, card-prefs.patch):
    # GET/POST /api/card-prefs, kept in card-prefs.json so BOTH apps read the
    # one setting, and the "what one card shows" rule they both follow.
    # Cosmetic, so no card either way.
    "jarvis_card_summary.py",
    # The Low / Medium / High rating on every approval card, and the local AI
    # note that can only raise it (2026-12-27). Installed by
    # jarvis_card_summary.install.
    "jarvis_card_risk.py",
    # the tools jarvis_agent.py offers
    "jarvis_research.py", "jarvis_ui_control.py", "jarvis_android_control.py",
    # app-control.patch (2026-10-19): the PC side of the phone's accessibility
    # option - one allow-list, ONE plan of one atomic step, ONE
    # change_own_config card, and the phone gets the approved step only after
    # the card says yes (a changed screen stops the run). OFF by default
    # ([app_control] enabled = false); the Android service and screens are the
    # next slice, and the routes just answer "switched off" until then.
    "jarvis_app_control.py",
    "jarvis_browser_control.py", "jarvis_calendar.py", "jarvis_email.py",
    "jarvis_mail_mask.py",
    "jarvis_email_send.py",
    "jarvis_email_draft.py",
    "jarvis_inbox_tidy.py",
    "jarvis_energy.py", "jarvis_injection.py",
    "jarvis_notes.py", "jarvis_home.py",
    "jarvis_search.py",
    # the ADDRESSES of the owner's accounts - the mail server, its port and
    # mailbox, the sending server, its port and how the email is encrypted, the
    # Home Assistant address and the calendar's CalDAV address - in
    # accounts.json beside web-search.json (accounts.patch, the owner's
    # decision of 2026-10-06). ADDRESSES ONLY: the four secrets stay in
    # Windows Credential Manager and this file refuses to carry one.
    "jarvis_accounts.py",
    # Stop everything (stop-all.patch)
    "jarvis_stop_all.py",
    # "tell me when ..." - a kind of job on the one scheduler (not a tool)
    "jarvis_tellme.py",
    # focus sessions (focus.patch): a kind of job on the one scheduler
    # what is in front on this PC: the one reader focus sessions and
    # "Watch with me" share (split out of jarvis_focus.py, no patch)
    "jarvis_front.py",
    "jarvis_focus.py",
    # "What asks first" and "Lights, plugs and fans without a card" (asks-first.patch)
    "jarvis_asks_first.py",
    # What needs a card, a second yes or Windows Hello, changed by talking to
    # Atlas, one action and one thing at a time (2026-11-05, the owner's ask;
    # no patch of its own - the enforcement lives in jarvis_owner_check.py,
    # which owner-check.patch already installs). Kept beside the page it is
    # read on, so the table and the row cannot disagree.
    "jarvis_approval_policy.py",
    # "Folders Atlas may look in" and the my_files tool (documents.patch)
    "jarvis_documents.py",
    # the words in a picture, read on this PC and marked as outside text (no patch)
    "jarvis_ocr.py",
    # screen safety (2026-09-29): secrets in a picture of the screen are painted
    # black before anything reads it (no patch)
    "jarvis_secret_rules.py", "jarvis_secrets.py", "jarvis_picture.py",
    # the pictures the owner attaches to a chat get the same treatment, before any model (no patch)
    "jarvis_chat_picture.py",
    # plug-in programs (MCP): read-only tools from programs on this PC, through more_tools
    "jarvis_mcp.py",
    # the crisis help line: the word check, the fixed US help message, the note to the model
    "jarvis_wellbeing.py",
    # the smartwatch notifications setting (watch-notifications.patch)
    "jarvis_watch_notify.py",
    # "Things you can say": the fixed list of real sentences answered without
    # the model (sayable.patch)
    "jarvis_sayable.py",
    # Backups: one locked backup file, a recovery code shown once, restore
    # with a card plus Windows Hello (backup.patch)
    "jarvis_backup.py",
    "jarvis_backup_auto.py",
    # music and video control on this PC: play/pause/next/previous and
    # "what's playing", never a card, never a model tool (media.patch)
    "jarvis_media.py",
    # "play this, then that, then pause": the PC's play queue, read by
    # jarvis_quick.py; no route, no card, no patch (2026-12-27)
    "jarvis_play_queue.py",
    # news headlines in the morning briefing: RSS/Atom feed addresses the
    # owner adds, headlines only, one card per feed (news.patch)
    "jarvis_news.py",
    # data health in the preflight: do the databases open, is there disk
    # space, do the settings files parse - read-only, WARN never fix
    # (feasibility I97, data-health.patch)
    "jarvis_data_health.py",
    # "Check for tool updates": outdated Python packages, Rust crates and
    # pinned GitHub tools, report only, one card ever (tool-updates.patch)
    "jarvis_tool_updates.py",
    "jarvis_identity.py",
    # "Where this came from" and the quote check: each reading tool's own
    # result this turn, by reference; GET /api/chat/sources
    # (feasibility I42/I132, answer-sources.patch)
    "jarvis_sources.py",
    # the app builder's workspace: app projects, a separate copy per task, one
    # card showing the full diff before anything reaches the app; runs nothing
    # (docs/APP-BUILDER-DESIGN.md, milestone A - no patch, no tool yet)
    "jarvis_app_workspace.py",
    # an app inside Projects: its tasks, a task's whole change, and the ONE
    # merge card; routes installed by apps-in-projects.patch (2026-09-29,
    # docs/APPS-IN-PROJECTS-DESIGN.md - screens, merge card and a change
    # pasted in on the PC; no model tool, nothing runs)
    "jarvis_apps.py",
    # "Goals with one card per step" (the owner's "build it now",
    # 2026-09-27; goals.patch): a goal's own plan and weekly check-in.
    "jarvis_goals.py",
    # "One card, several steps" (the owner's own words, 2026-09-28;
    # plan-gate.patch): SWITCHED OFF until tools/tool_eval clears the bar.
    "jarvis_plan.py",
    # Reading phone notifications (2026-09-26 decision, built 2026-09-28;
    # phone-notifications.patch): off by default, ON is one approval card,
    # OFF is instant; never sees a notification's own text - that lives on
    # the phone.
    "jarvis_phone_notifications.py",
    # The Brain upgrades (2026-09-28, brain-reads.patch): GET
    # /api/history/search and /api/memory/fact-history, for the apps only
    # (and, since the memory dates group, /api/memory/conversation-facts)
    "jarvis_brain_reads.py",
    # The one read-only App lock / hidden-lists hook (Q1, 2026-10-20): the
    # three private-view reads (guardian snapshots|diff, person dossier, action
    # receipts) merge caller flags with it; a flag can only ADD withholding.
    "jarvis_private_view.py",
    # "remind me next time I talk about X": a kind on the one scheduler,
    # brought up beside the question by jarvis_agent.py - no patch
    "jarvis_next_time.py",
    # "ring my phone": ONE ring_phone event the phone rings for - no patch
    "jarvis_find_phone.py",
    # "Where did I put ...?" (2026-09-28): the places the owner said,
    # answered without the model; jarvis_quick.py and jarvis_auto_learn.py
    # call it, no patch
    "jarvis_places.py",
    # The overnight tidy (2026-09-28): "Still true?" and "Which is true
    # now?" review cards only, a kind of job on the one scheduler, no patch
    "jarvis_tidy.py",
    # Today cards (2026-09-28): the owner's own words shown on the Today
    # part of both apps at a time, on chosen days - a kind of job on the one
    # scheduler, no card, no patch
    "jarvis_today.py",
    # "Photo to reminder" (2026-09-28, photo-reminder.patch): POST
    # /api/photo/scan reads a picture's dates with plain code and PROPOSES a
    # reminder; it sets nothing up itself
    "jarvis_photo_remind.py",
    # A date seen in an email or picture, offered for the calendar
    # (2026-12-26); jarvis_agent.py calls it, nothing is written there
    "jarvis_spotted.py",
    # "PC help" (2026-09-28): why is my PC slow, how full is my disk, what is
    # using the graphics card - read-only, answered without the model;
    # jarvis_quick.py and jarvis_brain_reads.py (GET /api/pc/help) call it
    "jarvis_pc_help.py",
    # Read-only PC facts (2026-10-31): the same readers as PC help, put
    # together for the chat answers about disk/RAM/CPU/GPU/uptime/current model.
    "jarvis_pc_facts.py",
    # Tutorials and the FAQ (owner, 2026-10-05; docs/TUTORIALS-DESIGN.md): one
    # catalogue and the owner's reading progress, read by both apps -
    # GET /api/tutorials, POST /api/tutorials/progress, GET /api/faq
    "jarvis_tutorials.py",
    # "Smarter answers" (2026-09-28): the "I've done it" check at the end of
    # an answer; jarvis_agent.py calls it, and the tool test shares its
    # pattern - no patch
    "jarvis_claims.py",
    # The post-answer check-and-retry (2026-12-08): one local-model look at an
    # answer after the phrase checks above, off unless `[verify] post_answer`
    # says "shadow" or "on"; jarvis_agent.py calls it - no patch
    "jarvis_verify.py",
    # "Bring in chats from ChatGPT, Claude, Gemini or DeepSeek" (2026-09-28,
    # history-import.patch): the importer itself, and the Brain button's
    # background run of it - every fact it finds waits for a yes
    "import_history.py",
    "jarvis_history_import.py",
    # "Widgets you describe" (2026-09-28): a small checked description (never
    # code) of what a home-screen / desktop widget shows; switched on by
    # jarvis_brain_reads.install(), no patch of its own
    "jarvis_widgets.py",
    # "Visual cards" (2026-12-08), slice 1: the closed menu and checker for a
    # flashcards / chart / flowchart / quiz / steps description the model writes
    # (quiz and steps added 2026-12-12); no route or app yet, off behind
    # [visuals] enabled - no patch
    "jarvis_visuals.py",
    # "Notification styles you describe" (2026-10-30): a CLOSED style spec -
    # colour, figure, animation, speed, which notification kinds - that the
    # owner describes in their own words, checked by plain code, and drawn by
    # the phone's own notification layout; switched on by
    # jarvis_brain_reads.install(), no patch of its own
    "jarvis_notification_styles.py",
    # A conversation with an AI chatbot for the owner: the driver, the last
    # check, one card per conversation
    "jarvis_chatbot.py",
    # Projects, build steps 1 and 2: projects, life benchmarks and their
    # numbers in projects.db; GET/POST /api/projects (projects.patch)
    "jarvis_projects.py",
    # A READ-ONLY repository map of a project's folder (2026-11-05): the files,
    # classes, functions and imports inside "Folders Atlas may look in",
    # ranked for a question and packed to a token budget. Writes nothing, runs
    # no model, opens no socket; GET /api/projects/<id>/map and the `my_files`
    # action `map`.
    "jarvis_repomap.py",
    # "about N to M weeks": the pure finish-time range jarvis_projects.py
    # and jarvis_goals.py read (2026-09-30, JARVIS-API section 101)
    "jarvis_forecast.py",
    # ... and its Gemini website adapter: a visible browser window,
    # stopping at any captcha or sign-in page (chatbot.patch gives
    # the gate its _RISK line)
    "jarvis_chatbot_gemini.py",
    # ...and its routes, /api/chatbot/* (chatbot-routes.patch)
    "jarvis_chatbot_routes.py",
    # ... what every chatbot website adapter shares (the visible window, the
    # typing, the host lock, every "needs the owner" page, sign-in and
    # self-check), and the other chatbot websites, each a thin site file
    # in a visible window the same way (2026-09-28, "the chatbot driver becomes
    # versatile")
    "jarvis_chatbot_web.py",
    "jarvis_chatbot_chatgpt.py",
    "jarvis_chatbot_claude.py",
    "jarvis_chatbot_copilot.py",
    "jarvis_chatbot_perplexity.py",
    "jarvis_chatbot_deepseek.py",
    "jarvis_chatbot_grok.py",
    "jarvis_chatbot_lechat.py",
    "jarvis_chatbot_metaai.py",
    # ... the terms-warning switch, the websites the owner teaches, "Sign in
    # with ChatGPT", and "ask Gemini ..." from chat (2026-12-26). No patch of
    # their own: jarvis_chatbot.py and jarvis_quick.py load them.
    "jarvis_chatbot_terms.py",
    "jarvis_chatbot_taught.py",
    "jarvis_chatbot_chatgpt_plan.py",
    "jarvis_chatbot_ask.py",
    # ... its API adapters (OpenAI-style Chat Completions: OpenAI, DeepSeek,
    # Mistral, xAI, OpenRouter, Groq; keys in Credential Manager) and "a
    # second AI on this PC" (another Ollama model, loopback only). No patch
    # of their own: jarvis_chatbot.py loads both.
    "jarvis_chatbot_api.py",
    # The monthly money limits and the price list, set from the PC's own app
    # (chatbot-limits.patch; docs/ACCOUNT-KEYS-DESIGN.md decisions 1 and 3):
    # GET /api/chatbot/money, on both apps since 2026-10-12 (the phone reads
    # it in Brain -> Money and time; the WRITE half is still the PC's).
    # A raise is ONE card, answered with Windows Hello on the PC or with the
    # asking phone's own fingerprint or PIN; a lowering, a removal and a price
    # correction are not.
    "jarvis_chatbot_limits.py",
    "jarvis_chatbot_local.py",
    # The hybrid/cloud settings, answered and changed from chat (2026-11-18,
    # shipped whole; jarvis_quick.py's fast path calls it): which cloud service
    # is chosen, the standing escalation switch and the monthly cap are read
    # from the PC's own three files and named with the file and its date; the
    # changes go through jarvis_presets.apply_cloud / cloud_escalate and
    # jarvis_chatbot_limits.change - the doors that already exist - so this
    # module adds no route, no file writer and no second mechanism.
    "jarvis_cloud_settings.py",
    # Cloud answers kept as lessons (2026-12-08, shipped whole; jarvis_quick.py's
    # fast path calls it): OFF by default, its own switch (ON raises one card),
    # a cleaned copy of a cloud question and answer kept on this PC only, never
    # from a private or outside-text chat, looked up later as a hint so the
    # cloud is needed less. Sends nothing anywhere.
    "jarvis_cloud_lessons.py",
    # Cloud review for complex changes (2026-12-18, shipped whole): the one
    # bounded, per-review carded review of a complex or risky change. The cloud
    # gets ONLY the redacted diff, changed-file list, test results and review
    # question the card shows, never memory, credentials, chat history or
    # unrelated files; it returns findings only and the local model applies
    # every edit and runs every test. No route, no key store, no new gate row.
    "jarvis_cloud_review.py",
    # "Look at this" and "Watch with me": the session rules, pause rules,
    # caps, the Never look at list and the routes (screen.patch installs
    # them); jarvis_screen_win.py is the Windows half - what is in front,
    # the picture, the window's own text (2026-09-29)
    "jarvis_screen_win.py",
    "jarvis_screen.py",
    # ... and its slow picture mode for a PC with one graphics card (2026-09-29):
    # a small picture model on the processor, off by default, ON is one card
    # (screen-picture.patch adds the gate lines); the routes are jarvis_screen.py's
    "jarvis_screen_picture.py",
    # ... and a look handing its CLEANED picture to the question box: "look at
    # this" with a chart or an error message, the one key, nothing saved (the
    # owner's decision of 2026-10-07, .dsh-scratch/SCREEN-ATTACH-DESIGN.md;
    # screen-attach.patch installs its wrapper round jarvis_screen.py's own
    # route). No second cleaner: the picture handed on is
    # jarvis_picture.clean(..., want_png=True)'s own output, never the capture.
    "jarvis_screen_attach.py",
    # The headless browser, Obscura (2026-09-29): the driver (started over
    # standard input/output, --stealth always, no port, no proxy) and the
    # engine choice, the switch (off by default, ON is one card) and its
    # routes (browser-engine.patch adds the gate lines and the install block)
    "jarvis_obscura.py",
    "jarvis_browser_engine.py",
    # "Fill in the form, show me, then send it" (2026-09-30): the second card
    # of a browser plan's final click, and the picture that rides on it,
    # held in memory only (form-review.patch adds the gate lines and the
    # install block)
    "jarvis_form_review.py",
    # Jobs on a website, start to finish (2026-12-20): the rules behind each
    # [web_tasks] switch - search then book, per-site logins and the rest.
    # Library only, no route and no patch: jarvis_agent imports it.
    "jarvis_web_tasks.py",
    # Ads and trackers blocked in Atlas's browser, with a per-site switch and a
    # self-fix for a site that breaks (2026-12-27). Library only: its switch
    # shares /api/browser/engine, and jarvis_browser_control imports it.
    "jarvis_adblock.py",
    # "Ask several and compare": several of the conversations above, ONE
    # card, ONE summary. No patch of its own: jarvis_chatbot.py loads it and
    # chatbot-routes.patch already installs the routes that reach it.
    "jarvis_chatbot_compare.py",
    # Atlas Live (2026-09-28): the session and the rules jarvis_speech
    # follows for `source=live`; GET/POST /api/voice/live (live.patch)
    "jarvis_live.py",
    # ... and the camera's photo test, run once when the second card is in
    # (no patch: the owner runs it by hand)
    "jarvis_live_photo_test.py",
    # The phone's persistent Live stream, Slice G/G2 (2026-10-23): a minimal
    # RFC 6455 transport behind `[live] stream` (OFF by default), and the
    # frozen /api/live/stream route jarvis_live.py already answers a 501 stub
    # on. No audio is read while the switch is off.
    "jarvis_live_stream.py",
    # ... and one whole turn over it, Slice G/G2b (2026-10-23): one WAV in ->
    # the one-shot hear() check -> the PC's own /api/chat over loopback ->
    # say() -> 16 kHz PCM frames out (whole-WAV hand-off for now).
    "jarvis_live_turn.py",
    # Live errands (2026-12-19): a job asked for in Live keeps running after
    # the owner stops talking; no patch - jarvis_live.install answers its four
    # `do` values on POST /api/voice/live.
    "jarvis_live_errands.py",
    # Atlas Live's cloud and speak-up options (2026-12-19): the settings, the
    # card rule, the free-brain service order and what leaves the PC. Routes
    # installed by jarvis_live.install; Live turns do not call it yet.
    "jarvis_live_cloud.py",
    "jarvis_live_gemini.py",
    "jarvis_live_speak_up.py",
    "jarvis_live_cloud_tools.py",
    # "Forget a time frame" (2026-09-28): a checked list, ONE card, 10
    # minutes to undo; GET/POST /api/memory/forget_range (forget-range.patch)
    "jarvis_forget_range.py",
    # "Chat with customer support for me" (2026-09-28): the support chat's
    # rules and its window on the chatbot websites' shared base. No route
    # patch: chatbot-routes.patch already installs jarvis_chatbot_routes.py,
    # which reaches it; the gate's risk lines are support-chat.patch.
    "jarvis_support.py",
    "jarvis_support_widget.py",
    # "Solve it here" (2026-09-28): a captcha or sign-in page handed to the
    # owner's phone. No patch: jarvis_chatbot_routes.py answers its routes.
    "jarvis_handoff.py",
    # how long that hand-off stays on offer (the owner's setting of
    # 2026-10-08: "Stop early" by default, or keep offering it for the full
    # 15 minutes). No patch: jarvis_chatbot_routes.py answers its one route,
    # and jarvis_handoff.py reads it.
    "jarvis_handoff_mode.py",
    # what a captcha does about its browser window (the owner's setting of
    # 2026-10-09: "1 by default with the option for 2 in the settings of
    # Atlas": leave it exactly where it is, or bring it to the front). No
    # patch: jarvis_chatbot_routes.py answers its one route, and
    # jarvis_handoff.py reads it.
    "jarvis_handoff_front.py",
    # The first Docker integration (the owner's request of 2026-10-09,
    # docs/DOCKER-INTEGRATION-DESIGN.md): the containers on Atlas's OWN list
    # (today SearXNG, the default search provider) and start/stop for one. It
    # deliberately cannot create or pull - a start is refused unless the pinned
    # image is already on this PC - and it never touches a container that is
    # not ours (wrong image, a port beyond loopback, or privileged). Start is
    # one card, stop is instant; docker.patch installs its routes.
    "jarvis_docker.py",
    # the sun, the moon and the weather behind the animal faces, and the
    # town list it finds a place in without going online (sky.patch)
    "jarvis_sky.py", "jarvis_sky_places.py",
    # every animal option in one place: "Keep the animal still" and the
    # behaviour switches, shared by both apps (animal.patch)
    "jarvis_animal.py",
    # the Face studio: what the face wears, its place, the holidays, hanging
    # out and the helpers, shared by both apps (jarvis_animal's own routes)
    "jarvis_face_extras.py",
    # changing and reading all of it in everyday words, typed and in Atlas Live
    "jarvis_face_ask.py",
    # pairing a phone by QR code, with a key per device (devices.patch,
    # docs/PAIRING-DESIGN.md phase 1): the check on every request's key,
    # the registry of key hashes, the pairing session and its card
    "jarvis_devices.py",
    # a browser with no app (an iPad): sign-in page, mesh names, optional https
    "jarvis_browser.py",
    # "Share a copy" of one thing and "Paste a reply" (2026-12-26): GET/POST
    # /api/share/*, its own install(), called by plugins/ready/send-copy
    "jarvis_send_copy.py",
    # "Quiz me on a text" (2026-09-30; quiz.patch): questions from a pasted
    # text, marked by the local model, in memory only.
    "jarvis_quiz.py",
    # Study P1 (2026-12-02): code-verified study notes and deterministic chapters.
    # The engine only; the routes and tools that call it come with PR-ST2.
    "jarvis_study_notes.py",
    # "Quiz me" in chat and Live (2026-12-02): the door the model will call to start,
    # answer and finish a quiz on notes, a video or a text. Engine only until its tool is wired.
    "jarvis_quiz_tool.py",
    # Notes and study (2026-12-02): reads an Obsidian vault as plain files and knows
    # how its notes link. Read-only; the search and the tools that call it come later.
    "jarvis_vault_graph.py",
    # ... and the first thing built on it (2026-12-02): finds notes by meaning as well as
    # words, through the existing local meaning model. Read-only; nothing leaves the PC.
    "jarvis_vault_find.py",
    # The to-dos inside the owner's notes (2026-12-22).
    "jarvis_note_tasks.py",
    # ... and the script that checks the quiz's marking against the real local
    # model (quiz_grader_cases.json is copied beside it, apply-patches.ps1 step 3b)
    "eval_quiz_grader.py",
    # "Review decks" (2026-09-30; decks.patch): kept quiz questions, spaced
    # review with py-fsrs, sealed in study.db.
    "jarvis_decks.py",
    "jarvis_study_record.py",
    # "Spending summaries" (2026-09-30; spending.patch): totals from a bank
    # export, and the money/date reader it and the retirement what-if share.
    "jarvis_spending.py",
    "jarvis_money_parse.py",
    # "Subscription list" (2026-12-26): the owner's own subscriptions, their
    # renewal reminders and whether signing in worked. No patch, no route.
    "jarvis_subscriptions.py",
    # "Facebook draft and reminder" (2026-12-26): a post kept ready and an
    # ordinary reminder to make it. Atlas posts nothing. No patch, no route.
    "jarvis_post_drafts.py",
    # "Retirement what-if" (2026-09-30; retirement.patch): a simplified
    # what-if from numbers the owner typed, answered only as ranges.
    "jarvis_retirement.py",
    # "Activity heatmap and balance chart" (2026-09-30; progress.patch): the
    # heatmap and the owner's balance chart. Not reachable from any model.
    "jarvis_progress.py",
    # "Which card draws the pictures" (2026-10-10; picture-card.patch): the
    # three ways of running a picture-maker beside the everyday chat, each its
    # own switch, all off until the owner turns one on. It draws nothing
    # itself - asking for a picture is jarvis_pictures.py's route - and it is
    # not reachable from any model. Not a tool, no card: it only moves which
    # card a local program runs on and unloads/reloads the owner's own chat.
    "jarvis_picture_card.py",
    # "Topic controls" (2026-09-30; topics.patch): a mode per topic (learn /
    # use), the sorting, the one card. The search filter is in the rebuilt
    # jarvis_memory.py; test_topics_leaks.py lists every reader of facts.
    "jarvis_topics.py",
    # "Referee suggestions" (2026-09-30; referee.patch): the propose-only
    # "This looks done - tick it?" card. No route, no tool, no model.
    "jarvis_referee.py",
    # "Suggest tags overnight" (2026-09-30; tag-suggest.patch): cards only.
    "jarvis_tag_suggest.py",
    # "Quiz me on a YouTube video" (2026-09-30; youtube.patch): one card per
    # link, caption text only, quizzed on as outside text.
    "jarvis_youtube.py",
    # "Grade this better" (2026-09-30; quiz-cloud.patch): one card per request,
    # the whole message shown, the cheapest set-up cloud service; never private.
    "jarvis_quiz_cloud.py",
    # "Read one web page out loud" (2026-10-05; readpage.patch, JARVIS-API
    # section 115): the model's read_web_page tool - ONE card per address, then
    # one plain GET and the words a reader would see, handed back as outside
    # text; no new dependency.
    "jarvis_readpage.py",
    "jarvis_shared_chat.py",  # shared AI chats: a Gemini, ChatGPT or Claude share link read once, so Atlas carries on from it (2026-12-15)
    # "Read these few pages" (2026-12-02): the model's read_web_pages tool - up
    # to three addresses a search found behind ONE card, the same guarded fetch.
    "jarvis_readpages.py",
    # An old or deleted page from the Wayback Machine: ONE card per lookup.
    "jarvis_webarchive.py",
    # "Show or hide menus" (2026-09-30): the list of menus, the groups, the
    # never-hideable list and the words; jarvis_quick.py calls it (no patch, no route).
    "jarvis_menus.py",
    # "close that", "go back", "scroll down", "type ...", "press ..." on Atlas's
    # own screens (2026-12-30). jarvis_quick.py calls it; no route, no model tool.
    "jarvis_own_screen.py",
    # "open Notion", "open settings", "open Atlas settings" (2026-10-10, the
    # owner's request): which app, Windows panel or Atlas Settings section the
    # owner's own words name. jarvis_quick.py calls it. No patch, no route, NO
    # card and no model tool - the same shape as jarvis_media.py.
    "jarvis_open.py",
    # Per-model thinking levels (2026-10-01, Section 5.5): setting per model,
    # capabilities check, voice fast override, plain words (no card).
    "jarvis_thinking.py",
    # The page this server hands to a browser at `GET /` (2026-10-07).
    #
    # Found while debugging a desktop app that had NEVER connected: the backend
    # answered `GET /` with 500 "jarvis_hud.html is missing from this folder",
    # because the file was in the published base but in neither SHIPPED list and
    # in no patch - so the patcher never copied it. The app lost the connection
    # menu and fell back to its demo data, which reads as "Atlas is not
    # connected" however healthy the backend is.
    #
    # This is not a module: it is a resource the shipped `jarvis_hud.py` reads
    # from `HERE` at request time, so it has to sit beside the server. Adding it
    # here is all that is needed - `test_shipped_modules.py` requires a shipped
    # entry to be a file in `backend/` as well as in the base, which is why it is
    # copied there too.
    "jarvis_hud.html",
    # The page's own files (2026-10-23, PWA Slice 3a): the stylesheet, the
    # fonts and the modules a browser asks for after GET "/". Not modules
    # either - jarvis_hud.py's STATIC_ASSETS whitelist reads each from its own
    # folder at request time - so a deploy has to put them beside the server.
    # `static/` is where this repository keeps them (the page's real copies
    # live in jarvis-desktop/src/, and backend/test_hud_static.py fails if they
    # drift); every entry lands as its leaf name beside jarvis_hud.py, which is
    # the name the whitelist reads.
    "static/theme.css",
    "static/fonts.css",
    "static/chakra-petch-400.woff2",
    "static/chakra-petch-500.woff2",
    "static/chakra-petch-600.woff2",
    "static/chakra-petch-700.woff2",
    "static/ibm-plex-mono-400.woff2",
    "static/ibm-plex-mono-500.woff2",
    "static/ibm-plex-sans-400.woff2",
    "static/lane-warning.js",
    "static/hud-actions.js",
    "static/hud-safety.js",
    "static/hud-edit.js",
    "static/hud-chat-layout.js",
    "static/hud-presets.js",
    # The History sidebar (2026-10-27): the page loads it with a plain
    # `<script src="hud-history.js" defer>`, so a browser HUD needs it beside
    # the server like the other files the page asks for. It imports
    # history-actions.js (the row-action table it shares with the Brain's
    # History tab), which that browser fetches too, so that file ships for the
    # same reason.
    "static/hud-history.js",
    "static/history-actions.js",
    # The shared invoke budget (2026-10-28): hud-presets.js imports it, so
    # the page's closed whitelist has to serve it beside the server.
    "static/invoke-budget.js",
    # The Galaxy's looks (2026-10-27): the HUD's look switcher loads this module
    # with a dynamic import(), so the page's closed whitelist has to serve it
    # from beside the server like the modules above.
    "static/galaxy-presets.js",
    # The Galaxy's 3D cosmos (2026-10-27): the engine the page imports when it
    # draws a look in 3D, served beside the server like the modules above.
    "static/galaxy-cosmos.js",
    "static/private-speech.js",
    "static/face-voice.js",
    "static/face-moments.js",
    "static/face-music.js",
    "static/face-life.js",
    "static/face-life.css",
    "static/face-tuning.js",
    "static/animal-shared.js",
    "static/hud-layout.js",
    "static/hud-layout-store.js",
    # PWA Slice 2 (2026-10-23): the browser bridge the HUD page loads with a
    # <script src>. It ships with the page's other files and lands flattened
    # beside jarvis_hud.py, which serves it at /hud-web-bridge.js.
    "static/hud-web-bridge.js",
    # PWA Slice 3b (2026-10-23): the manifest the page head links, the
    # service worker the bridge registers in a secure context, and the
    # home-screen icons the manifest names. Served beside jarvis_hud.py
    # like the files above.
    "static/manifest.webmanifest",
    "static/sw.js",
    "static/jarvis-180.png",
    "static/jarvis-192.png",
    "static/jarvis-512.png",
    # The browser HUD's face (2026-10-25, the owner's decision: serve it). The
    # HUD page's #reactor iframe asks for faces.html, which the server used to
    # 404; the page and the eleven scripts it loads ship beside jarvis_hud.py
    # now, read by the STATIC_ASSETS whitelist like the files above.
    # backend/test_hud_static.py pins each to its desktop copy.
    "static/faces.html",
    "static/faces-spec.js",
    "static/face-pace.js",
    "static/critter-pose.js",
    "static/critter-owl.js",
    "static/critter-otter.js",
    "static/critter-monkey.js",
    "static/critter-robot.js",
    "static/critter-cubs.js",
    "static/critter-council.js",
    "static/critter-music.js",
    "static/face-scene.js",
    "static/critters-wear-gen.js",
    "static/face-studio.js",
    "static/face-studio.css",
    "static/critters-gen.js",
    "static/critters-council-gen.js",
    "static/lipsync.js",
    "static/sky.js",
    "static/season.js",
    "static/face-words.js",
    "static/jarvis-link.js",
    "static/card-words.js",
    "static/replace-confirm.js",
    "static/card-risk.js",
    "static/status-art.js",
    "static/motion.js",
    # The answer formatter the page imports (2026-12-01).
    "static/markdown.js",
    # The HUD's offline 3D library (2026-10-27): three.js r128, the official
    # MIT build the owner-approved "exact Gemini cosmos" port draws with, so
    # the HUD never loads a CDN. Vendored NOW and served LATER: it is not a
    # STATIC_ASSETS key yet and no page loads it - the port PR adds the page's
    # <script> and the key together, because backend/test_hud_static.py
    # refuses a whitelist entry nothing loads. Shipping it now is the asset
    # plumbing only; backend/test_vendored_three.py pins its bytes.
    "static/three.min.js",
    # The owner's trained "Hey Atlas" wake-word head (2026-11-25). Not a module:
    # jarvis_wakeword.py reads it from its own folder, so a live install needs it
    # beside the server - and the patcher flattens this entry to `hey_atlas.onnx`
    # for exactly that reason. `[voice] wake_phrase = "hey_atlas"` is the shipped
    # default since 2026-11-25, so a fresh PC uses it; `hey_jarvis` is still
    # accepted, so a PC left on the old phrase keeps waking. That one line is the
    # per-PC switch.
    "wakeword/hey_atlas.onnx",
    # --- the five the base already carried but SHIPPED did not list (2026-10-07) ---
    # Found by comparing a working backend against this list: all five were
    # already IN jarvis-backend/, and a SHIPPED module imports each of them, but
    # none was in SHIPPED and no patch delivered any of them. So a backend
    # assembled from the published base imported a shipped module which imported
    # a file this repository never handed over - an import error for anyone
    # building from scratch, and their tests could not run in CI either.
    # `docs/audit-2026-10-07/` and .dsh-scratch/UNSHIPPED-MODULES-REPORT.md carry
    # the evidence. Listing them changes nothing about what each does; it makes
    # the delivery match what the code already assumes.
    #
    # The one place that decides whether to interrupt the owner: nothing
    # unsolicited reaches a client directly, it holds an attention budget and
    # drains the overflow into one daily digest. jarvis_hud.py and jarvis_watch.py
    # import it.
    "jarvis_arbiter.py",
    # A tamper-evident record of what the assistant did, and a "why did you do
    # that" view over it: append-only, hashing metadata only so the integrity
    # feature and forgetting do not cancel each other out. jarvis_hud.py imports it.
    "jarvis_ledger.py",
    # "Tell me what's new on GitHub for the things I care about": pull, never
    # push, results handed over when asked, and a repo page treated as text from
    # a stranger. jarvis_hud.py and jarvis_settings_registry.py import it.
    "jarvis_watch.py",
    # A smoke test for a model swap, and deliberately not an eval suite: the
    # header explains why a judge-scored corpus from real transcripts was
    # rejected (noise floor, and a second copy of the owner's life that
    # forgetting cannot reach). jarvis_models.py imports it.
    "jarvis_tripwire.py",
    # Makes a malformed tool call structurally impossible: builds the JSON
    # Schema Ollama's `format` field constrains decoding to, instead of retrying
    # until bad JSON parses. jarvis_extract.py imports it.
    "jarvis_structured.py",
    # These two are pulled in by the five above (jarvis_arbiter and jarvis_watch
    # import jarvis_jobs; jarvis_watch imports jarvis_content_risk). Adding them
    # is not optional: test_shipped_modules.py fails a shipped file that imports
    # an unshipped module, which is what caught the first five in the first place.
    #
    # Long Fuse: work that outlives the conversation.
    "jarvis_jobs.py",
    # The limits and frequencies the owner can change: one table, one route.
    "jarvis_limits.py",
    # One pipeline for text that arrived from outside.
    "jarvis_content_risk.py",
    # The job list (2026-10-08, tasks.patch, JARVIS-API section 118): work that
    # outlives one chat turn - a task is a named job with steps, each step still
    # goes through the one gate, and the list remembers where it got to through a
    # restart. Copied in shape from OpenMuse's task worker
    # (docs/COMPETITORS-OPENMUSE-2026-10-08.md, including a correction: the report
    # first called the address check a gap, and Atlas already had it).
    # A lease so a crashed job is picked up again and never run twice at once, a
    # checkpoint after every step, `outcome_unknown` for an interrupted send, an
    # idempotency key so one request makes one action, and a card whose decision
    # must carry the hash of the words that were shown. Local SQLite only,
    # standard library only, no network, no child process, approves nothing.
    "jarvis_tasks.py",
    # The prompt coach (2026-10-08, prompt-coach.patch, JARVIS-API section
    # 119): checks ONE prompt the owner is about to send and returns what is
    # missing - a score, up to four gaps and a rewritten version. Advice only:
    # it sends nothing, runs no tool, raises no card, keeps nothing, and the
    # address it sends to is checked with jarvis_auto_learn.check_local_model
    # before the request is built. Off until the owner turns it on.
    "jarvis_prompt_coach.py",
    # This PC's own notification choices - which of its toasts fire and the
    # quiet hours around them - in the OWNER'S SETTINGS FILE instead of one
    # webview's localStorage, so the phone can change them too (the owner's
    # decision of 2026-10-08). jarvis_limits.py rides the same seven values as
    # rows and calls this module's check_time for the two clock times, which is
    # why it is shipped whole. No patch, no route of its own.
    "jarvis_notify_prefs.py",
    # Drop-in modules (feat/plug-and-play-modules): the loader that replaces a
    # feature's one startup patch by calling each module's own install() from
    # a folder. plugins/loader/plugin-loader.patch adds the single call;
    # plugins/registry.json says which features fit and why the rest do not.
    # Standard library only, no network, no child process, writes nothing.
    "jarvis_plugins.py",
    # The pack manager (2026-11-05): add a prompt-only skill from a local
    # folder or a local .zip, after a FULL pre-install scan report (safety,
    # compatibility, effectiveness), and remove it completely. Adds no route:
    # the four doors are chat tools in jarvis_agent.py (pack_list, pack_inspect,
    # pack_install, pack_remove), which is why this ships whole and needs no
    # patch. Reuses jarvis_skills.install() and jarvis_skill_menu for the
    # scanner, the ONE card and the skills-off move - it re-implements neither.
    # Standard library only, no network, no child process, imports no pack.
    "jarvis_packs.py",
    # One skill from an outside skill market (2026-12-19, shipped whole; the
    # owner's "Start all 5", item 3): ClawHub or the official Hermes skills.
    # ONE card before each download (skill_market_fetch), the same pack scan,
    # the exact version and the archive's SHA-256 pinned, installed only
    # through jarvis_packs.install_pack's existing card and turned OFF. Never
    # runs, updates or bulk-imports anything. No route and no patch: the doors
    # are the pack_inspect / pack_install chat tools.
    "jarvis_skill_import.py",
    # "Is this add-on safe, and will it work here?" (jarvis_addon_check.py,
    # 2026-12-26, the owner's "Fixed rules"): a plain-words check of a skill,
    # and the adapted copy the market import installs - code left out, other
    # apps' tool names swapped. Its routes ride on jarvis_skill_menu's.
    "jarvis_addon_check.py",
    # The owner's uncensored opt-ins, both halves (2026-10-10, Decision 5):
    # ONE clearly-labelled opt-in for fiction and role-play that is never the
    # everyday assistant and never a default, AND the abliterated models
    # already on disk offered as opt-in choices with no new download, each
    # carrying the measured cost on its label. Two switches, off on a machine
    # that has never run it, in their own JSON beside hardware-choice.json.
    # Uses Ollama's own import of a local .gguf path and the existing switch;
    # no route, no tool, and it never writes jarvis-framework.toml.
    "jarvis_optin_models.py",
    # What this machine can hold, and what may be offered on it (2026-10-10,
    # the owner's Decision 6): free space on the drive models live on, card
    # count and video memory, then the Lean / Comfortable / Generous tiers with
    # their size on disk, what each is for, which card it uses and what it
    # leaves free. may_download() is the one gate every download passes: never
    # a silent download, and never one leaving under MIN_FREE_AFTER_DOWNLOAD -
    # the night C: hit 5.7 GB free and every build broke. Reads no network,
    # starts nothing, downloads nothing; the work setups use it rather than
    # building a second chooser.
    "jarvis_storage.py",
    # "Ask for a picture, and keep it" (2026-10-11, the owner's decision of
    # 2026-09-27; pictures.patch, docs/JARVIS-API.md section 129). A prompt the
    # owner typed, drawn by a program ON THIS PC (ComfyUI or
    # stable-diffusion.cpp - a setting with named values, never guessed at),
    # saved in a folder on this PC with a sidecar holding the prompt, the seed,
    # the model and the settings. Nothing leaves the PC and no route sends a
    # picture anywhere, so making one needs NO approval card - the same shape as
    # a timer or a note. The switch ("Making pictures") is OFF by default, and
    # with nothing configured the owner gets ONE plain sentence naming both
    # programs. Not a tool in jarvis_agent.py.
    "jarvis_pictures.py",
    # The 30B coder: both cards, with Atlas paused (2026-10-11, the owner asked
    # for it by name). One model that needs BOTH cards - so it is an OPT-IN mode,
    # off by default, that pauses the two live lanes (proved from /api/ps), loads
    # at the largest zero-spill context measured (28,672), announces the pause
    # BEFORE it starts, and puts both lanes back exactly as they were, proved
    # again. big-coder.patch wires its two routes; nothing downloads, every
    # call is loopback, and turning it on is one approval card.
    "jarvis_big_coder.py",
    # "Start the local model" (2026-10-13, the owner's decision; model-lanes.patch):
    # the button on the standing "the local model isn't running" line both apps
    # draw. It runs HIS OWN Windows logon task - found on this PC with
    # `schtasks`, matched by the stable half of its name - and then watches that
    # lane's /api/tags until it answers, so "starting" is never reported as
    # "up". One lane, the one Atlas talks to (OLLAMA_URL's port), never both.
    # No approval card: his own logon task already runs this command unattended.
    "jarvis_model_lanes.py",
    "jarvis_presets.py",
    # Action receipts and one-click undo (2026-10-14; the owner's brief,
    # borrowed from BasedHardware/omi). Every action that CHANGES something
    # leaves a receipt saying what changed, with one button to put it back:
    # `action_receipts` in its own receipts.db (WAL, a connection per call -
    # never a table in approvals.db, which the gate must stay the only writer
    # of). record() is called BEFORE the change and never raises into it, and
    # never writes an unscrubbed word (no scrubber, nothing written). undo()
    # reverses exactly once - the claim is one conditional UPDATE, so a second
    # call refuses with "this was already undone" - and falls back to the
    # before snapshot when the in-memory callable is gone, saying which path
    # it took. Its two routes come from install(), which the drop-in folder
    # plugins\ready\receipts calls: no patch of its own. Undo is a mutating
    # action, so it raises ONE card (undo_action, tier ask) and a denied card
    # changes nothing. jarvis_goals.py records a receipt for every step tick.
    "jarvis_receipts.py",
    "jarvis_auto_router.py",
    # The skill library's other doors (2026-10-15): a reference manual read
    # only when it is asked for, leading /skill and /bundle chains that stop at
    # the first name they do not know, a trusted project's own skills at
    # <folder>/.jarvis/skills with anything that fails the scan quarantined,
    # and /learn - a four-section distillation scrubbed through jarvis_scrub,
    # writing NOTHING when the scrubber is absent. It re-implements none of
    # jarvis_skills.py: the index, the body, the list, the removal and
    # write_skill() are all CALLED, and every save goes through write_skill()
    # so its scanner and its modify_own_code card run where they always have.
    # Its four routes come from its own install(), called by the
    # plugins\ready\skill-hub drop-in folder: no patch of its own.
    "jarvis_skill_hub.py",
    # The blind credential vault (2026-10-14; the owner's brief,
    # feat/blind-credential-vault): a secret is stored in Windows Credential
    # Manager - the SAME store and the same ctypes calls jarvis_token_store
    # already uses, never a second mechanism - and every other part of the
    # system carries an opaque handle, `{{vault:github}}`, never the value.
    # `resolve()` puts the real value in exactly once, at the point of use, and
    # only for the host the value is bound to; `redact()` puts anything that
    # comes back through jarvis_scrub. No patch and no core change:
    # `plugins/ready/vault/plugin.json` names this module and the loader calls
    # its install(). `install()` wraps the Handler for GET /api/vault/handles
    # (names and last use - never a value, never a prefix of one) and
    # POST /api/vault/put (ONE approval card at tier ask; a denied, timed-out
    # or refused card stores nothing). The names, their host binding and their
    # times live in vault.json; NO VALUE IS EVER IN THAT FILE.
    "jarvis_vault.py",
    # The schema a skill's `format` may carry, and the guard around it
    # (2026-10-15, Upgrade 3A; wired into the tool loop 2026-10-18, Part III.1
    # item 4). A skill's own format is validated against a declared schema
    # BEFORE anything uses it, so a malformed one is refused in plain words
    # rather than acted on. It validates only: no route, no card, no file
    # written, nothing downloaded. Standard library only, and no patch. It IS
    # wired now: `jarvis_agent.py` imports it on BOTH sides of a tool call -
    # `_schemas_for()` sends a tool's parameters only after `sanitise_schema()`
    # (REFUSE) and `guard_tool_schemas()` pass, and `check_call()` validates
    # the parsed arguments against the SAME returned schema before prepare() or
    # the gate. A tool whose shape cannot pass is left out, never sent
    # weakened, and a call to it gets one plain refusal that names it and says
    # nothing ran. docs/JARVIS-API.md section 136 says the same. Its own
    # docstring still records why a SKILL's schema belongs in `format` only on
    # a call that offers no `tools` - that rule is unchanged; what is wired is
    # the schema OF a tool, not a schema in `format`.
    "jarvis_tool_schema.py",
    # One bounded, revocable lease over a run of steps (the task-lease work
    # order, Slice 1): what a lease is, who may open one - `jarvis_gate.check()`
    # at tier "ask", failing CLOSED when the gate cannot be reached - and the
    # deterministic check that answers "is this step inside it?". A lease names
    # one surface, the sites or the (pid, hwnd) windows it may touch, the
    # actions it may take, a TTL (300 seconds by default, 900 hard, longer
    # requests CLAMPED) and a step budget; and it refuses with `step_up_ask`
    # on Atlas's own window or HUD page, a password field, a card or file
    # control, a high-consequence verb on the target, the TTL, the budget or
    # revocation. Leases live in memory and die with the process: no route, no
    # patch, no file, no database. It IS wired on the consumer side -
    # `jarvis_browser_control.py` imports it in its one integration point, and
    # `run_steps()` checks each step against it when a caller names a lease -
    # but no production caller opens one yet: `create()` is called only from
    # `test_task_lease.py`. Standard library only, and `jarvis_gate` is
    # imported lazily inside one function.
    "jarvis_task_lease.py",
    # The Ollama compatibility probe (2026-10-15, self-improvement phase 1).
    # One read-only POST /api/show, at start-up and on every model change,
    # sorted into exactly three outcomes: understood; a capability name Atlas
    # has never heard of (logged ONCE, never an error, because an extra name
    # cannot take tools or vision away); or a capability Atlas uses that the
    # model's own answer plainly shows it has while the capabilities list does
    # not name it, reported flatly as Atlas about to under-use the model.
    # Ollama not answering is none of the three - it is no verdict at all,
    # logged once, so it can never read as understood. No version is read or
    # compared anywhere (jarvis_hardware.py:912). Writes nothing, loads
    # nothing, opens no route, and has no call site yet.
    "jarvis_ollama_contract.py",
    # Verify a GGUF by its LISTING, before any download (2026-10-15, 3B
    # piece 2). It answers four questions from the repo's file list alone:
    # what is in it by name and size, with the vision projector reported
    # SEPARATELY from the model GGUF; the exact quant labels the repo uses,
    # verbatim; the KV cache a hybrid model really grows, counted only over
    # the layers that grow one; and what is missing. ONE HTTPS GET to
    # huggingface.co/api/models/<owner>/<name>/tree/main?recursive=true - the
    # repo id is the whole request, with no token, cookie, key, local file
    # name or chat word in it, and no weight is ever fetched. It writes
    # nothing at all: no file, no cache, no state, no audit row, no timer and
    # no background job. Standard library only, no patch, no call site yet.
    "jarvis_hf_inspect.py",
    # Read-only self-diagnosis, and drafting with no way to apply it
    # (2026-10-16, self-improvement phases 3 and 4). Retrieval over the
    # program's own text files selects the lines that answer a question; the
    # local model explains them, and every answer either cites a real
    # file:line - re-read from disk - or says plainly that it could not
    # establish it, so a paraphrase can never be reported as a fact. `draft()`
    # produces a code diff and a separate new-file test diff for the OWNER to
    # apply by hand, and refuses any diff touching jarvis_gate.py, a tier or
    # risk table, a test file or the three SHIPPED lists. It applies nothing,
    # writes nothing, opens no route, reaches no network but the loopback
    # model, and fails closed when jarvis_scrub is absent. Standard library
    # only.
    "jarvis_self_improve.py",
    # A Notion export, tidied into an Obsidian vault (2026-10-16): ids off the
    # file and folder names with collisions decided deterministically, page
    # properties lifted into YAML frontmatter (notion_id kept, so a second
    # import is idempotent), each exported CSV database merged into its rows'
    # notes with an index note of [[wikilinks]] and a .base beside it, HTML
    # turned into Markdown (callouts, toggles, checklists, fenced code with
    # its language, pipe tables), Notion's relative links rewritten through
    # the cleaned-name map, and pictures and documents moved into the vault's
    # attachments folder. Plan -> describe -> gate -> run, one atomic move,
    # and one reversible entry in jarvis_receipts so Undo takes it back off.
    # It writes only inside the vault it is pointed at. It does NOT unpack a
    # zip with a guard of its own: it imports jarvis_documents.safe_parts,
    # .protected and .ImportRefused, because that module already refuses
    # zip-slip, caps the size, unpacks Part-N.zip and moves the result into
    # place in one step - and a second extractor is the duplicate feature
    # this project's audits look for. Standard library only, and no patch:
    # plugins/ready/notion-obsidian calls its install().
    "jarvis_notion_obsidian.py",
    # A read-only plan for an Obsidian vault (2026-10-20, the owner's
    # "Full Part II now"): the Phase-2 organizer whose DEFAULT is the
    # least destructive scheme, mocs_only - no file moves, only tags
    # merged without erasing the owner's, an up: [[_MOC - Topic]] link
    # per note, _MOC - <Topic>.md hubs and 00 - Vault Home.md. The plan
    # is a genuine dry run (reads the vault, writes nothing anywhere,
    # raises no card, calls no model, embeds nothing), the switch is
    # OFF by default behind [vault_organizer] enabled = false, and the
    # routes are PC-only. topic_folders and para preview their moves;
    # the writer (ONE card + guardian snapshots + one-click Undo) is
    # the follow-up slice and is NOT claimed here. It reuses
    # jarvis_notes for the vault resolution and the inside-the-vault
    # rule, and jarvis_documents/jarvis_file_guardian are untouched.
    # Standard library only, and no patch: plugins/ready/vault-organizer
    # calls its install().
    "jarvis_vault_organizer.py",
    # Smart memory's five switches (2026-12-13, the owner's "build all of them
    # with the ability to turn them off"): GET/POST /api/memory/smart, one
    # small settings file, no card either way. Standard library only, and no
    # patch: plugins/ready/smart-memory calls its install().
    "jarvis_smart_memory.py",
    # Atlas's self-review (2026-12-21): a step runner and its steps. It only
    # suggests; GET/POST /api/self_review from plugins/ready/self-review.
    "jarvis_review_runner.py",
    "jarvis_review_steps.py",
    "jarvis_review_modes.py",
    "jarvis_test_with_me.py",
    # Two-stage context compaction (2026-10-16, the owner's "have Atlas keep
    # the thread"). Phase 1: a cleared older tool result becomes a small exact
    # stub - the tool, what it was aimed at, an outcome that says
    # denied_by_owner when the gate refused it, and up to three anchors - all
    # through jarvis_scrub, failing closed without it. Phase 2: the turns
    # fit_messages evicts are folded into ONE bounded digest carrying the
    # owner's own constraints word for word and a table of exact anchors by
    # turn, plus a bounded recall of the evicted turns nearest the question,
    # placed AFTER the cached prefix. The digest is a pure function of the
    # evicted turns, so a turn that evicts nothing leaves the prompt
    # byte-identical and Ollama's KV prefix survives. Pure functions over the
    # messages it is given: reads nothing, writes nothing, opens no route, and
    # the only optional model call is off by default and off the hot path.
    # Standard library only.
    "jarvis_compaction.py",
    # --- Pillar 15, 2026-10-17: the hermetic Python data/maths sandbox ---
    # A local model may one day write a small Python script for the owner (add
    # up a CSV, take an average). That script is untrusted text; this module is
    # the one place it runs - AST allowlist, then a `python -B -I` child with a
    # scrubbed environment, a hard wall clock and output cap, then a
    # nonce-verified JSON envelope. Called by nothing yet: this is the module
    # and its 85-check suite, and the chat tool that uses it is a later,
    # separately-approved slice. No model call, no route, no file written.
    "jarvis_sandbox_exec.py",
    # --- F5 S1, 2026-10-18: read the words in ONE audio/video file ---
    # A read-only read of a file already inside "Folders Atlas may look in",
    # under the existing read_files_readonly action (the my_files tool's
    # action `read_media`). Reuses the local Parakeet speech model and Windows
    # OCR; the only new prerequisite is the local ffmpeg, run as a bounded
    # child with -protocol_whitelist file,pipe. It STORES NOTHING: no index, no
    # memory fact, no file. Its suite is backend/test_media_read.py.
    "jarvis_media_read.py",
    # --- F5 S2, 2026-10-19: the searchable index of recordings and videos ---
    # The owner chose to keep READABLE transcript text, shipped ON by that
    # decision; only the listed folders, never the audio/video itself, and the
    # index file is excluded from backups so the one Delete really deletes.
    "jarvis_media_index.py",
    # --- Pillar 18, 2026-10-17: the local "time machine" for files Atlas changes ---
    # Before anything writes over a file in a folder Atlas is allowed to
    # change (the owner's "Folders Atlas may look in", or the Obsidian vault),
    # this stores a gzip copy of the file's CURRENT bytes named by the sha256
    # of those bytes - one copy per distinct content - and records the snapshot
    # in guardian.jsonl with a receipt from the EXISTING jarvis_receipts.py.
    # A bounded unified diff and a one-click restore: the restore raises the
    # EXISTING undo_action card (a person's yes and nothing less), refuses a
    # link or a path outside the allowed folders, and leaves a NEW receipt so
    # Undo puts the restore back. The store prunes its oldest unpinned blobs to
    # 250 MB and never removes a pinned one. It IS wired on the consumer side:
    # `jarvis_notes.py` imports it for the vault's pre-write copy (the vault
    # append calls it first and writes nothing if the copy fails), and
    # `jarvis_projects.py` imports it before Project Mode's pointer file is
    # replaced (best-effort, so a broken store never blocks Project Mode).
    # Two READ-ONLY routes expose its history since 2026-10-18 (LM-2A): GET
    # /api/guardian/snapshots (the journal, newest first and bounded) and GET
    # /api/guardian/diff (the bounded unified diff this module already works
    # out), answered by jarvis_brain_reads.py and documented in JARVIS-API
    # section 140. They read the store and nothing else; a request from
    # another device is refused BEFORE anything is read; neither writes.
    # ONE gated restore route exists too since 2026-10-18 (LM-2B):
    # POST /api/guardian/restore calls restore_version() with the EXISTING
    # undo_action card through the real jarvis_gate.check() - no new tier. It
    # is POST-only (there is no GET form), the only route here that writes,
    # and a request from another device is refused before the body is read.
    # There is still no chat tool: no model can reach any of this. Nothing it
    # does leaves this PC.
    "jarvis_file_guardian.py",
    # A red-team / pre-mortem decision simulator, on this PC only (2026-10-17,
    # Pillar 21): takes one-sentence decision and returns a 1-3-1 decision
    # brief checked by jarvis_card_words, counter-arguments, failure modes with
    # a closed-world likelihood/impact (and a deterministic score), and one
    # plain-English recommendation sentence. Deterministic mode needs no model
    # at all; one_pass asks the LOCAL model exactly once and refuses a reply
    # that breaks any rule rather than showing it. Grounds financial options in
    # whole cents read-only from jarvis_spending.audit_subscriptions and
    # jarvis_retirement.run, counts open goals read-only from jarvis_goals, and
    # latches jarvis_gate.latch_taint(why="decision_lab") whenever it reads any
    # of them. Writes nothing, opens no route, reads no clock, and is
    # loopback-only: no cloud lane exists in the file. Deliberately unwired -
    # no route, no chat tool, no approval card, no UI in either app.
    "jarvis_decision_lab.py",
    # --- Pillar 14 slice 14A, 2026-10-17: the opt-in, RAM-only clipboard
    # time machine ---
    # One in-memory deque of recent copied texts, OFF until the owner turns
    # it on, wiped on lock, refusing password managers, one-time codes,
    # private keys and card numbers, with three pure transforms (CSV/TSV
    # to a pipe table, pretty JSON, tracking parameters stripped from
    # links). No file, no database, no route and no caller yet: this is
    # the module and its 141-check suite, and the desktop wiring (Pillar
    # 14B) is a later slice after the commands.rs hand-off. Nothing it
    # does leaves this PC.
    "jarvis_clipboard.py",
    # Pillar 16 (2026-10-17): the pre-meeting person dossier - ONE person's
    # facts split current/retired, the kept chat turns that mention them, the
    # newest mail headers/snippets, the open to-dos that name them and the
    # next calendar event whose own words name them, read only through the
    # modules that already own those records (jarvis_memory.py is base-only
    # and is NEVER edited: its public reads are called from here). The whole
    # dossier is withheld before any read when "Hide memory lists and chat
    # history" or App lock is on, and reading facts latches the conversation
    # private (jarvis_gate.latch_taint). No route, no chat tool and no UI in
    # this slice: like jarvis_compaction.py it is a library, and the one
    # surface it adds is one line in the morning briefing (jarvis_briefing.py)
    # for a person Atlas already knows who is named in today's calendar.
    "jarvis_people_crm.py",
    # "What is this feature?" and "is it on?" (2026-10-20): the guide answers
    # from the owner's own feature list - a GENERATED copy of
    # features/features.json, because that file lives in this repository and is
    # NOT copied to the PC's backend folder - plus each switch's owning module
    # for its current on/off. No route, no card: the fixed phrases in
    # jarvis_quick.py answer without a model, and the read-only feature_guide
    # tool lets the model reword the same facts.
    "jarvis_feature_guide.py", "jarvis_feature_catalogue.py",
    # Reverse engineering (REA, 2026-10-20): ONE compact rea_investigate tool over a
    # curated read-only action list, driven by the pinned LOCAL npm install over the
    # existing MCP bridge. [rea] enabled = false by default; no route of its own.
    "jarvis_rea.py",
    # What a spoken Atlas Live question may READ off this PC (2026-10-21,
    # task-39, the audit's V7): "what's on my screen?" and "read this
    # selection" are routed through the EXISTING primitives - jarvis_screen's
    # "Look at this" and jarvis_ui_control.read_selection() - as OUTSIDE TEXT
    # in that one request, and nowhere else. NO new capture code, permission,
    # gate row, tool or switch; a phone Live session reads nothing (the screen
    # is this PC's). Actions that change things stay on the existing
    # control_computer tool and its ONE physical-tap approval card.
    "jarvis_voice_ui.py",
    # Barge-in with echo cancellation, Voice Slice F (2026-10-21): PHASE 1
    # prototype only - docs/DESIGN-VOICE-BARGE-IN.md, [voice] aec_barge_in = false,
    # no live module imports it and nothing wires it yet.
    "jarvis_barge_in.py",
    # The price/flight radar, F1 (owner-approved 2026-10-21): a read-only
    # flight engine + price history. [price_radar] enabled = false; no route,
    # no app surface, no booking path - docs/DESIGN-PRICE-RADAR.md.
    "jarvis_price_radar.py",
    # The Daily Pulse's money / study / PC-health / watched-price summaries
    # (2026-10-23, P3 seam B5-c): READ-ONLY reads of the four modules above,
    # wired into the briefing by jarvis_briefing.live_deps(). No route, no
    # card, no network; a source it cannot read is reported "not checked".
    "jarvis_pulse_sources.py",
    # The owner's medical record, kept apart, on this PC only (2026-10-24):
    # its own store file, a 30-minute health latch on every read and write,
    # the local MedGemma 1.5 4B lane client (127.0.0.1:11435, loopback only),
    # and the offline FHIR R4 structural checker. A library nothing imports
    # yet: no route, no app surface, no patch of its own, so a backend without
    # it runs exactly as before. docs/MEDICAL-STORE.md says what is built and
    # what is not.
    "jarvis_medical_advocate.py",
    # The fail-closed read-only gate for a private chat (`"private": true` on
    # /api/chat; the architect's H10 ruling of 2026-10-25). jarvis_quick.py
    # asks it before a mutating fast-path intent runs, and private-chat.patch
    # asks it at every writer in the hud's chat turn. Shipped whole so the
    # gate and the refusal sentence are the same text on every PC; a backend
    # without it ignores the flag and behaves exactly as before.
    "jarvis_private_chat.py",
    # The owner-secret hand-off and the 15-minute secret-page read taint
    # (2026-10-26: the architect's ruling, the cindy evaluation, and the
    # owner's reversal of the order so the taint ships inside the flow it
    # protects). A pure rule engine: the taint table, the hand-off card state
    # machine and the abort conditions. It IS imported now, by the host half
    # (jarvis_secret_handoff_wiring.py) and by jarvis_ui_control.py for the
    # desktop flow; the browser path is deliberately NOT wired (ARCHITECTURE
    # section 8), so a backend without the wiring module runs exactly as before.
    # docs/DESIGN-SECRET-HANDOFF.md is the record.
    "jarvis_secret_handoff.py",
    # The host half: measures a password-masked control with UI Automation,
    # raises the owner's card through the engine, and serves the host-only
    # create/pending/fill/cancel routes. No browser session, no secret storage;
    # the browser path is NOT wired (ARCHITECTURE section 8).
    "jarvis_secret_handoff_wiring.py",
    # The offline product-check engine, slice 1 (2026-10-25, the owner's
    # product-research request; docs/DESIGN-PRODUCT-RESEARCH.md): tolerant
    # review records, evidence-only signals, validation of the local model's
    # aspects/quotes and a reasons-based report. PURE - no network, no
    # subprocess, no route, no tool and no app surface. Its own read half
    # (jarvis_product_read.py) imports it; no route, tool or app screen calls
    # either of them yet, so a backend without it runs exactly as before.
    "jarvis_product_research.py",
    # The product-check READ path, slice 2 (2026-10-26): page HTML captured
    # from the owner's own browser -> tolerant review records in the engine's
    # schema + honest warnings + assemble_report(). PURE - html.parser, re and
    # the engine module only; no network, no browser import, no subprocess, no
    # storage, no route, no tool and no app surface. Nothing imports it yet, so
    # a backend without it runs exactly as before.
    "jarvis_product_read.py",
    # The product-check CAPTURE SEAM (2026-10-26): classifies a supplied page
    # string into product / owner-login / challenge / not-a-product and names
    # the injected driver point; it never opens a browser or fetches a page.
    # Standard library plus the read half only. Nothing imports it yet and no
    # route/app surface exists, so a backend without it runs exactly as before.
    "jarvis_product_capture.py",
    # Model/preset recommendations (2026-10-28, the owner's request): one cached
    # check of the public model catalogues, a bounded benchmark of an INSTALLED
    # model on this PC, and preset changes justified only by measured numbers.
    # Seven PC-only routes; approves, downloads and applies nothing (the existing
    # /api/models/install and /api/work/apply cards remain the only ways to act).
    # model-recommendations.patch adds the ONE install block; no gate row, no
    # tier line, no timer. The same entry is at the end of the script's $SHIPPED.
    "jarvis_model_recommendations.py",
    # What is loaded right now, and what it costs (2026-11-09, the owner's ask):
    # the chat lane's model with its real context size and spill, the cards
    # carrying it, every card's free memory, and Atlas's own RAM/CPU. A READ
    # served by the recommendation module's already-installed PC-only wrapper at
    # GET /api/models/resources - no new permission, no new install call, and
    # nothing here loads, switches, applies or writes. It also serves the
    # Brain's "Measured results" card at GET /api/models/measured: the speed
    # runs and five-suite scorecards ALREADY in `jarvis_bench`'s two stores, read
    # and never written (docs/JARVIS-API.md section 160.2). The same entry
    # follows the recommendations one in the script's $SHIPPED.
    "jarvis_model_resources.py",
    # Model disk space and removal (2026-12-21): the list of installed models
    # with their size, and ONE card to delete some. Served by chaining from the
    # recommendation module's install(), so no new patch.
    "jarvis_model_disk.py",
    # Keep the next model ready in memory (2026-12-14, the owner's pick): after
    # a preset loads, the next likely model's FILE is read into the OS file
    # cache, never loaded, so only one model runs. Same position as its entry
    # in the script's $SHIPPED.
    "jarvis_swap_warm.py",
    # A real two-way Google Calendar (2026-10-28, the owner chose "both at
    # once"): the private iCal link (read-only) or a Google sign-in over a
    # LOOPBACK redirect with PKCE and a checked `state` (read/write), one
    # active at a time. Its routes come from its own install(), called by
    # plugins/ready/google-calendar - no patch. The refresh token is in
    # Windows Credential Manager, access tokens are in memory only, and
    # every create/change/delete waits on its own approval card.
    "jarvis_google_calendar.py",
    # Google Tasks, stage 1 (2026-12-09, read-only): its own Google sign-in
    # (Calendar's token has no Tasks scope) and a card-free read of the open
    # tasks. OFF until the owner switches it on. Routes come from its own
    # install(), called by plugins/ready/google-tasks - no patch. Same
    # position as its entry in scripts/apply-patches.ps1's $SHIPPED.
    "jarvis_google_tasks.py",
    # The preset advisor (2026-12-10): "this task would suit another preset" -
    # ONE suggestion with the recorded numbers, never a switch (the Switch tap is
    # the ordinary preset card). Reached through jarvis_quick's chat door; no
    # patch. Same position as its entry in scripts/apply-patches.ps1's $SHIPPED.
    "jarvis_preset_advisor.py",
    # Model auto-pick (2026-12-13): the 9B for quick requests, the 26B for
    # multi-step tasks, as a suggestion or by itself (one card turns that on).
    # Reached through jarvis_agent.choose_lane and jarvis_quick; no patch. Same
    # position as its entry in scripts/apply-patches.ps1's $SHIPPED.
    "jarvis_model_pick.py",
    # The welcome setup (2026-12-26, the owner's five picks): ask to scan, scan
    # every Windows card, presets as jobs in job-presets.json, downloads and each
    # job's own tests, each on its existing card. Its routes ride on
    # jarvis_setup.install() - the ONE call setup.patch already makes - so no
    # patch. Same position as its entry in scripts/apply-patches.ps1's $SHIPPED.
    "jarvis_welcome.py",
    # Phone and PC version check (2026-12-27): rides on jarvis_setup.install().
    "jarvis_match.py",
    # Connecting an account by talking to Atlas (2026-10-28, the owner's ask:
    # "it should be able to connect all features just through me talking to
    # jarvis"). jarvis_connect_account.py is the service table, the ONE card
    # state machine, the real test per service and the status the chat reads;
    # jarvis_connect_account_wiring.py serves its host-only pending/save/cancel
    # routes, installed by jarvis_secret_handoff_wiring.install() - the ONE call
    # secret-handoff.patch already makes, so this feature adds no patch. Every
    # value is typed on this PC and saved into Windows Credential Manager, and
    # nowhere else. The same two entries are at the end of the script's $SHIPPED.
    "jarvis_connect_account.py",
    "jarvis_connect_account_wiring.py",
    # The app builder's last two steps (2026-10-30, the owner's question "can
    # jarvis build android apps? that i can sideload into my phone?"): a FIXED
    # Android project written into one task's copy, then `gradlew.bat
    # assembleDebug` and `adb install -r <apk>`, each behind its own risky card.
    # Routes come from its own install(), called by the drop-in folder
    # plugins/ready/android-builder, so it adds no patch. The same three entries
    # are at the end of the script's $SHIPPED; this list and that one are one
    # list, in the same order (test_shipped_modules.py).
    "jarvis_android_builder.py",
    # Not modules, and listed here for the same reason: Gradle's OWN wrapper
    # script and wrapper jar, copied BYTE FOR BYTE from jarvis-client/ and
    # carried the same way, because the owner's PC has no Gradle installed and
    # a generated app cannot be built without them (Apache-2.0, credited in
    # THIRD-PARTY-NOTICES.txt; backend/test_android_builder.py pins both).
    "jarvis-android-gradlew.bat",
    "jarvis-android-wrapper.jar",
    # A file the owner ATTACHED to a chat (2026-10-29; the owner chose "both
    # apps at once" and the design's recommended defaults). Validation by kind,
    # magic bytes and size, the never-read names, the zip-bomb refusal, the
    # converter over a STREAM (jarvis_documents' new stdin mode - nothing is
    # written to disk), the 12,000-character cap, the chat-marker strip and the
    # outside-text sentence. jarvis_agent.with_file_text calls it,
    # jarvis_router.choose(has_file=...) answers gate "file", and
    # attached-file.patch adds the ONE line to the HUD's router call plus the
    # relay belt. No route of its own, no new switch, no new permission.
    # The same entry is at the end of the script's $SHIPPED.
    "jarvis_attached_file.py",
    # What a parking stay costs, minute by minute (2026-10-30, the parking
    # blueprint of 2026-10-29): the piecewise time-window integrator that gets
    # the legal tail-end overlap right, the two public-data adapters (Seattle's
    # Blockface layer and OpenStreetMap's Overpass), a local SQLite cache, and
    # the per-device words. It answers through jarvis_quick.py's own sentence
    # grammar - no model tool, no route, no card, and no requirement beyond the
    # standard library, so requirements.lock does not move.
    "jarvis_parking.py",
    # "Send a file to the phone" (2026-10-31, the owner's ask; Gemini Q7):
    # ONE card per file, exact name/folder/size in its words, a ten-minute
    # single-use opaque id the phone fetches, never a path. The two routes
    # are installed by the drop-in folder plugins/ready/send-file; the model
    # tool is SEND_FILE_TOOL in jarvis_agent.py. Reads only inside the
    # "Folders Atlas may look in" allow-list, minus anything the optional
    # jarvis_protection check refuses. No new permission scheme and no
    # network of its own.
    "jarvis_send_file.py",
    # "Protected from Atlas" (jarvis_protection.py, 2026-10-31; the owner's
    # request: a list of folders, files and programs that blocks Atlas, or
    # makes it read-only). The drop-in folder plugins/ready/protected-items
    # calls its install(), so it adds no patch. Every covered entry point calls
    # the module's ONE check before it reads, writes, opens or controls
    # anything; the chat add and every removal are ONE ordinary approval card,
    # a Settings add is the owner's own direct act, and a damaged store is
    # empty and safe. The same entry is at the end of the script's $SHIPPED.
    "jarvis_protection.py",
    # Browse, read and save ANY note in the owner's Obsidian vault
    # (jarvis_notes_edit.py, 2026-10-31; the owner's "the whole vault, both
    # apps"): four routes added by its own install(), called by the drop-in
    # folder plugins/ready/notes-edit, so it adds no patch. Every save is ONE
    # ordinary approval card (edit_vault_note, tier ask in both copies of
    # jarvis-framework.toml), the File Guardian keeps the old bytes first, the
    # edit carries the sha256 it started from, and a path outside the vault -
    # or through a link - is refused before any card. The same entry is at the
    # end of the script's $SHIPPED.
    "jarvis_notes_edit.py",
    # Which app the owner is talking from (jarvis_surface.py, 2026-10-31; the
    # owner's requirement that Atlas knows whether it is the Android app or the
    # desktop program and tailors its answers): shipped whole, no patch of its
    # own. The shipped origin gate (jarvis_owner_check.origin_ok) reads the
    # `X-Jarvis-Surface` header once per request and keeps it on that request's
    # thread; jarvis_quick, jarvis_feature_guide and jarvis_agent use it. It is
    # NOT authentication, never a secret, and a missing header is `unknown` -
    # exactly the old behaviour. The same entry is at the end of the script's
    # $SHIPPED.
    "jarvis_surface.py",
    # What Atlas is running and what it could run (jarvis_model_knowledge.py,
    # 2026-10-31): the current model and preset, the other local models, their
    # measured speeds and honest limits, and the ONE-card switch and preset-apply
    # doors - the same jarvis_models.switch_to and jarvis_presets.apply_from_body
    # the Models page and the preset card already use. Shipped whole, no route.
    "jarvis_model_knowledge.py",
    # Reading the owner's own GitHub, and three small actions on it (2026-11-03,
    # the owner's decision: "Read + actions"; JARVIS-API section 185). Fixed
    # api.github.com addresses only - there is no arbitrary-URL path at all -
    # the token in the request header and never in a result, and every read and
    # every action asks a person first. No code write of any kind: it cannot
    # merge, push, commit, delete or close anything.
    # It sits above the ORDER MATTERS note on purpose: jarvis_phone_apps.py must
    # stay last (and so never scanned), and this one must carry a trailing comma
    # or tools/check_zero_jargon.py would not read it - a new user-facing module
    # that the jargon ratchet never measured would be the worse deal. Placing it
    # here also keeps the list clear of the entries other branches append at the
    # bottom, so two PRs adding a module do not fight over the same lines. The
    # same entry, in the same position, is in $SHIPPED in apply-patches.ps1.
    "jarvis_github.py",
    # ORDER MATTERS TO ONE READER: tools/check_zero_jargon.py walks this tuple
    # and only matches an entry that ends with a comma, so the LAST entry is
    # never scanned. jarvis_phone_apps.py therefore stays last: appending
    # after it would newly expose an untouched module to the jargon ratchet
    # it was never measured against.
    # The skills menu's PC doors (jarvis_skill_menu.py, 2026-11-02; the owner's
    # Hermes-skills scope B): install a skill from a folder or a .zip, import
    # one from %USERPROFILE%\.hermes\skills, turn an installed one off and back
    # on, and edit its SKILL.md. Shipped whole, no patch of its own - its five
    # routes come from plugins/ready/skill-menu, the same way jarvis_skill_hub's
    # do. It re-implements none of jarvis_skills.py: the scanner, the ONE
    # modify_own_code card, the quarantine and the index are all CALLED. The
    # same entry is at the end of the script's $SHIPPED.
    "jarvis_skill_menu.py",
    "jarvis_habits.py",
    # Day counters (jarvis_day_counters.py, 2026-12-12; the owner's ask "can
    # atlas keep track of days with a day counter?"): count-up and countdown
    # counters in day_counters.json beside the settings, with a quiet milestone
    # note now and then. No score or streak word, no card, no model tool, and
    # never learned from. GET/POST /api/counters come from its own install(),
    # called by plugins/ready/day-counters: NO patch. The same entry, in the
    # same position, is in $SHIPPED in scripts/apply-patches.ps1.
    "jarvis_day_counters.py",
    # The owner's own mood log (jarvis_mood.py, the same 2026-11-02 decision
    # D1): one 1-5 tap a day with optional words in mood.db, an upsert per day,
    # no card for logging, and EXCLUDED FROM LEARNING ENTIRELY by construction
    # (D2 - no learner module names it and it names none; backend/
    # test_learning_exclusion.py proves both directions). GET/POST /api/mood
    # come from its own install(), called by plugins/ready/mood: no patch.
    # The same entry, in the same position, is in $SHIPPED in
    # scripts/apply-patches.ps1.
    "jarvis_mood.py",
    # What Atlas is made of on this PC (jarvis_self_portrait.py, 2026-11-03;
    # the owner's ask that it be aware of every setting, function and ability
    # it has): the places it can open (imported from jarvis_settings_registry's
    # SECTIONS and jarvis_menus' MENUS, never a hand-written list), its settings
    # with their live values, what asks first, its abilities, its drop-in
    # plugins, its stores' counts, and the installer's recorded identity - all
    # fixed registry data and live state, never a secret, a path, a word of chat
    # or a model sentence. GET /api/self, /api/self/version and /api/conversations
    # come from its own install(), called by plugins/ready/self-portrait: NO
    # patch, which is what the loader is for. The same entry, in the same
    # position, is in $SHIPPED in scripts/apply-patches.ps1.
    "jarvis_self_portrait.py",
    # What the two apps have - faces, voices, themes, screens - for "do you
    # have a monkey face?" and "quiz yourself" (2026-12-21). Read by
    # jarvis_quick.py and jarvis_feature_guide.py; no patch.
    "jarvis_self_catalogue.py",
    "jarvis_self_catalogue_data.py",
    # "What can't you do yet?" - Atlas tries its own example sentences after an
    # update (jarvis_ability_check.py, 2026-12-31). No patch.
    "jarvis_ability_check.py",
    # Default apps and directions (jarvis_default_apps.py, 2026-12-31). No
    # patch: jarvis_answer_style.install() adds its route.
    "jarvis_default_apps.py",
    # The phone's app allow-list, managed (jarvis_phone_apps.py, 2026-11-02;
    # JARVIS-API section 176): reads and writes ONE table of the owner's
    # settings file, [phone_apps], one line at a time - card first, through
    # the same atomic section writer the other settings use. Shipped whole,
    # no patch of its own; phone-apps.patch is the two routes that reach it.
    # The same entry is at the end of $SHIPPED in scripts/apply-patches.ps1.
    "jarvis_phone_apps.py",
    # The storage self-scan and the safe temporary-file cleanup
    # (jarvis_storage_health.py, 2026-11-03; the owner's own request: "take
    # inventory of storage and ... clear any temporary files up safely"): a
    # read-only, bounded inventory (disks, the folders Atlas uses, and the
    # pycache / log / old-deploy-snapshot / %TEMP% candidates), a dry-run plan
    # built only from an explicit allowlist, and ONE approval card before
    # anything is deleted or moved. ~/.openjarvis is refused; logs and old
    # deploy snapshots are quarantined, never deleted. Standard library only,
    # no network, no elevation. The same entry is at the end of $SHIPPED in
    # scripts/apply-patches.ps1.
    "jarvis_storage_health.py",

    # Recording a phone call (jarvis_call_notes.py, 2026-11-04; the owner's own
    # request: "record a call if I tell it a keyword 'record call' ... transcribe
    # it, put a date and identify the speakers ... store all of it in a new
    # obsidian note labeled with the date and time"). The phone records through
    # its microphone with the call on speaker (Android reserves the call's own
    # audio stream), uploads 16 kHz mono PCM in order, and this PC makes the
    # WAV, transcribes it with the EXISTING sherpa-onnx reader, labels who spoke
    # from the owner's own voice print plus clustering, and creates ONE new
    # Obsidian note named for the date and time through the notes editor's own
    # create path. OFF BY DEFAULT ([call_recording] enabled = false); starting
    # is ONE `record_call` card. Its routes (start, chunk, finish, the PC-only
    # list and the PC-only delete) come from its own install(),
    # called by plugins/ready/call-notes - no patch. Its suite is
    # backend/test_call_notes.py. The same entry, in the same position, is in
    # $SHIPPED in scripts/apply-patches.ps1. It sits BEFORE jarvis_bench.py
    # because backend/test_bench.py pins that entry as the last one.
    "jarvis_call_notes.py",
    # Clear old chats by date (jarvis_history_purge.py, 2026-11-04; the owner's
    # own request: "how long does it take for you to clear old chats if i
    # batched a lot of them together?", then "clear the ones i don't have
    # pinned ... including facts ... a card ... double confirmation ... windows
    # pin or fingerprint"). A preview, two separate yeses and a platform
    # ticket; pinned chats kept unless asked for; the facts those chats taught
    # erased by their recorded provenance; every deletion in
    # ~/.openjarvis/purge-audit.jsonl. `history-purge.patch` is the install
    # block that reaches it. Standard library only, local only, no model.
    # The same entry is just after `jarvis_storage_health.py` in
    # scripts/apply-patches.ps1's $SHIPPED, which keeps `jarvis_bench.py` LAST.
    "jarvis_history_purge.py",
    # Every tool's full, code-verified dossier (jarvis_tool_profiles.py,
    # 2026-11-04; the owner's ask: Atlas should be able to hold a full detailed
    # conversation about any of its tools). ONE entry per name in
    # jarvis_agent.TOOLS plus one per capability family: what the thing is in
    # beginner words, what it really lets the owner do, what it touches, what it
    # refuses, what it pairs with, which switch turns it on, and the source
    # files that prove each claim - with the pure functions that turn a question
    # into a deterministic answer or a short context block for the model. Pure
    # data and stdlib only: it opens nothing, changes nothing, and runs no tool.
    # The same entry is at the end of $SHIPPED in scripts/apply-patches.ps1.
    "jarvis_tool_profiles.py",
    # --- The attention budget for watchers (2026-11-04; the owner-forwarded
    # dsh-superagent spec, Part II patterns 1, 2, 3 and 5B). The same three
    # entries, in the same order, are at the end of $SHIPPED in
    # scripts/apply-patches.ps1.
    #
    # jarvis_watch_policy.py is stage one of the two-stage gate and imports
    # NOTHING from Atlas - no disk, no network, no model - so "a filtered event
    # never reaches the stage that can cost anything" is structural rather than
    # promised. jarvis_watch_ci.py is the watch_pr_checks job body plus the
    # decisions ring buffer and the receipts, and it answers
    # GET /api/watch/decisions from its own install(), called by
    # plugins/ready/watch-decisions (no patch: jarvis_hud.py is not shipped and
    # a new route there would need a hunk in its dispatch tuple).
    # jarvis_outbox.py is the durable (kind, key) outbox jarvis_jobs.py writes
    # a parked card and a completion notice to BEFORE publishing them, and
    # re-announces on startup - the fix for the restart card loss.
    "jarvis_watch_policy.py",
    "jarvis_watch_ci.py",
    "jarvis_outbox.py",    # Per-source independence evidence (jarvis_source_independence.py,
    # 2026-11-04; the owner's clickable-card answer to "filter out products
    # that have been sponsored"): ONE supplied page -> disclosure wording,
    # affiliate and tracking links, urgency wording, a closed per-source
    # verdict with its evidence, and a plain "what could not be checked"
    # list. The link and urgency patterns are a Python port of
    # dakidarts/dark-radar (MIT, credited in THIRD-PARTY-NOTICES.txt); no
    # JavaScript is vendored. PURE - re and html.parser only; no network, no
    # browser, no file, no subprocess, no route, no tool and no app surface.
    # Nothing imports it yet, so a backend without it runs exactly as
    # before. It sits before the last entry on purpose: the zero-jargon
    # checker never scans an entry with no trailing comma.
    "jarvis_source_independence.py",
    # Hands-free mode (jarvis_handsfree.py, 2026-11-04; the owner's own
    # request): `[handsfree] enabled` OFF by default, one ask-tier card to turn
    # it on and an instant, cardless OFF; every waiting approval card read out
    # to the phone as a `handsfree_card` event carrying the card's own notice
    # words; ONE card answered from one spoken clip - verified against the
    # owner's voice print BEFORE any words are made, decided only by a closed
    # yes/no vocabulary inside a 60-second window, through the same
    # `jarvis_gate.decide()` a touch-approve uses; and one approved text
    # message handed to the phone (`phone_command`), which resolves the contact
    # and sends it - this PC never stores a number and never claims a text was
    # sent until the phone says so. Its routes come from the drop-in folder
    # `plugins/ready/handsfree` (its own install()), so it adds no patch to
    # `jarvis_hud.py`; the gate's own rows are `backend/handsfree.patch`.
    # Standard library only, no network, no audio device: the clip arrives in
    # the request body. The same entry is at the end of $SHIPPED in
    # scripts/apply-patches.ps1.
    "jarvis_handsfree.py",
    # The product check WIRED (jarvis_product_check.py, 2026-11-04; the
    # owner's choice "wire the existing product check"): the ONE model tool,
    # the ONE PC-only route POST /api/product/check, the card's words and the
    # plain-words answer, over the engine/read/capture modules that shipped
    # unwired on 2026-10-25/26. OFF by default ([product_check] enabled =
    # false in both settings copies); the tool is not even offered while it is
    # off. Its routes come from its own install(), called by the drop-in folder
    # plugins/ready/product-check; product-check.patch is the gate's
    # _TOOL_ACTIONS/_RISK rows for the action, and the browser read is the
    # public read_page_html seam in jarvis_browser_control.py. Nothing about a
    # page is stored; the report has no trust score and no per-review verdict.
    # It sits BEFORE jarvis_bench.py on purpose: that entry is the LAST one,
    # where a new module is appended, so a new module goes above it. The same
    # entry, in the same position, is in scripts/apply-patches.ps1's $SHIPPED
    # list.
    "jarvis_product_check.py",
    # A document from the owner's phone (jarvis_upload.py, 2026-11-05; the
    # owner's ask: "upload any documents through the jarvis app ... fully
    # processed as if I was uploading it to the jarvis desktop"). Three routes -
    # POST /api/upload/begin, /chunk and /finish - added by its own install(),
    # called by the drop-in folder plugins/ready/upload, so it adds no patch.
    # ONE card per file (receive_uploaded_document, tier ask, in HARD_LIMITS and
    # MUST_ASK) before a byte is written; 1 MiB chunks because the server's
    # request-body cap is 4 MiB; sha256 and size checked at finish; staging in a
    # dot-prefixed folder no reader may open, and for a Notion export in
    # %LOCALAPPDATA%\Jarvis\uploads rather than ~/.openjarvis, which the
    # importer refuses. The landed file is processed by the EXISTING documents
    # path - nothing here indexes, converts or reads it.
    # It sits BEFORE jarvis_bench.py on purpose: check_zero_jargon never scans
    # the last entry of this tuple (no trailing comma), and that is bench's
    # today. The same entry, in the same position, is in $SHIPPED in
    # scripts/apply-patches.ps1.
    "jarvis_upload.py",
    # The local quotation corpus and its picker (jarvis_quotes.py, 2026-11-05;
    # the owner's ask: "a quote generator with real insightful quotes that can
    # send me one whenever i ask or if i set a schedule"). A list of real
    # public-domain quotations kept on this PC in `quotes_corpus.json` beside
    # it (BESIDE in tools/gen_base_from_backend.py, so the published base
    # carries its own copy), a `quote` KIND of job on the one scheduler, and
    # the model-free "send me a quote" fast path in the SHIPPED
    # `jarvis_quick.py`. NO patch of its own: its routes come from the
    # registry and its kind from `jarvis_schedule.register_kind`, so nothing
    # under `jarvis_hud.py` changes, and it adds no model tool, no gate action
    # and no permission. Standard library only, reads one file, opens no
    # socket and asks no model. The same entry, in the same position, is in
    # scripts/apply-patches.ps1's $SHIPPED. It sits BEFORE `jarvis_bench.py`
    # on purpose: that entry is the LAST one.
    "jarvis_quotes.py",
    # The corpus file jarvis_quotes.py reads at import (2026-11-05): a data file
    # shipped beside the module, so staging (run_suites.py stage()) and the
    # published base carry it too. It is NOT a module; it is in this list
    # because _where.SHIPPED is everything apply-patches.ps1 puts in the folder.
    "quotes_corpus.json",
    # The self-code map (2026-11-07): the reader for the generated map of this
    # repository's own code, and the map itself - a data file shipped beside the
    # module exactly as quotes_corpus.json is shipped beside jarvis_quotes.py.
    # `tools/gen_self_code_map.py` writes the JSON from the deployed tree; the
    # reader only reads it beside itself (no git, no socket, no write, no model),
    # so there is nothing to patch and no route to add. The same two entries, in
    # the same position, are at the end of $SHIPPED in scripts/apply-patches.ps1.
    # They sit BEFORE jarvis_bench.py, which stays LAST.
    "jarvis_self_code.py",
    "jarvis-self-code.json",
    # The hardware-aware model recommender (jarvis_model_recommender.py,
    # 2026-11-07, Wave-9 Lane 3; the owner's Q6 ruling): "what model should
    # THIS PC run?" for ANY PC, from the detected cards/VRAM/RAM and this PC's
    # own scorecard store, every row labelled MEASURED ON THIS PC or ESTIMATED
    # FIT (run benchmark to verify). Read-only: loads no model, starts no
    # server, writes no file, raises no card. Its deterministic chat hook is
    # `jarvis_model_recommender.chat_hook(question, *, hardware=None,
    # scores=None) -> Optional[str]`, for jarvis_quick to wire.
    "jarvis_model_recommender.py",
    # The auto Wi-Fi reconnect (jarvis_wifi.py, 2026-11-08; the owner's own
    # words: a feature that defaults on, changeable in Settings or chat, that
    # every 2 hours while this desktop has no internet asks Windows to connect
    # to a saved password-protected network it has already used - never an open
    # or new network, never a password prompt, never a key read or printed, never
    # while a chat/voice turn is streaming, and every attempt reported in one
    # calm line. Route GET/POST /api/wifi-reconnect comes from its own
    # install(), loaded by plugins/ready/wifi-reconnect - no patch.
    "jarvis_wifi.py",
    # Offline mode (2026-12-22): the switch and the block that holds it.
    "jarvis_offline.py",
    # The manual-click rule's ONE allow-list (jarvis_reversible_ui.py,
    # 2026-11-09; Gemini's Q2 ruling on the owner's "if i manually choose
    # anything in the jarvis app or deskstop program, and its something that i
    # can easily click and change back right away, it shouldnt need a card").
    # One explicit table of the choices that are one click back, the ONE route
    # the two apps' own model list already uses (the trusted-UI signal is the
    # route, never a body/header field), and the honest audit of the everyday
    # settings that were already cardless. It decides nothing else: every
    # model/chat path still asks, and the tier table is untouched. Standard
    # library only, no card and no model at import. The same entry, in the same
    # position, is in scripts/apply-patches.ps1's $SHIPPED - above
    # jarvis_bench.py, which stays last.
    "jarvis_reversible_ui.py",
    # Creator mode (jarvis_creator.py, 2026-11-09, Wave 13; the owner's ruling
    # that its scope is "Plug-ins and skills"): ONE waiting folder on this PC
    # where a creator puts a skill folder (a SKILL.md) or a plug-in folder (a
    # plugin.json), a read-only scan when the Settings card is opened, and ONE
    # modify_own_code card a thing. A skill is installed by the pack manager's
    # own install_pack() - its own scanner, its own card - and lands TURNED
    # OFF, so installing is not enabling; turning one on stays the ordinary ON
    # control. A plug-in is code and is refused in the pack manager's own words
    # before a card: this slice has no code-install path. Both routes refuse
    # every device but this PC. No network, no watcher, no second scanner.
    # The same entry, in the same position, is in $SHIPPED in
    # scripts/apply-patches.ps1.
    "jarvis_creator.py",
    # Reading ONE file inside a folder the owner listed (jarvis_project_read.py,
    # 2026-11-09; the read half of the plan the owner approved for Atlas to
    # help with development work). It adds one model tool and no route, and it
    # adds no approval card: a read is decided under the same line file_read
    # uses. It reuses two things that already exist rather than writing a third
    # - the folder boundary in jarvis_documents.allowed_path, and the
    # .gitignore-aware walk and per-file size limit in jarvis_repomap - so it
    # cannot disagree with the repository map about the same file. Standard
    # library only, writes nothing, opens no socket. The same entry, in the
    # same position, is in scripts/apply-patches.ps1's $SHIPPED, above
    # jarvis_bench.py, which stays last.
    "jarvis_project_read.py",
    # The two pre-push review gates (jarvis_review.py, 2026-11-10, wave 16E):
    # the review packet - what changed, by area, with the risk flags and the
    # evidence - and the repository record check that says READY or
    # NEEDS-RECORDS before a push. Both READ ONLY: no file, no log, no socket,
    # no GitHub token; every command is a fixed read-only git command or one of
    # this repository's own twelve checkers, from a closed list. Neither raises
    # a card, both ship off behind their own switch. The same entry, in the same
    # position, is in scripts/apply-patches.ps1's $SHIPPED - above
    # jarvis_bench.py, which stays last.
    "jarvis_review.py",
    # The desktop companion's settings and its honest chat answers
    # (jarvis_companion.py, 2026-11-12; a Roamies-inspired design): guidance and
    # 3D-card description shapers, and the saved preferences behind the
    # companion chat answers. The avatar's geometry and its wave formula are
    # deliberately NOT here - AGPL-3.0-derived code this MIT project may not
    # carry (deleted 2026-11-13). It draws nothing, reads no screen and controls
    # no window - see its own docstring.
    # The same entry, in the same position, is in scripts/apply-patches.ps1's $SHIPPED.
    "jarvis_companion.py",
    # The code-protection tool check (2026-11-12): reports which obfuscator and
    # hardening programs are installed on this PC, and says plainly that it does
    # not run them. Read-only: no project file is read, copied or changed, no
    # approval card exists, and it is not a gate action or a tool Atlas offers.
    # The same entry, in the same position, is in scripts/apply-patches.ps1's $SHIPPED.
    "jarvis_obfuscation.py",
    # The grant engine behind "one plan card per job" and trusted mode
    # (2026-11-15; docs/PLAN-CARD-AND-TRUSTED-MODE.md): the plan grant, the
    # trusted window, the per-action cap, the expiry and the three audit events
    # (called from jarvis_gate, never copied). Pure logic with an injectable
    # clock; wired to nothing yet - the card, the gate's one call and both apps'
    # bar are a later pull request. The same entry, in the same position, is in
    # scripts/apply-patches.ps1's $SHIPPED, above jarvis_bench.py, which stays
    # last.
    "jarvis_grants.py",
    "jarvis_trusted.py",
    # The one egress decision (jarvis_egress_gate.py, 2026-11-16): may a cloud
    # request leave this PC? A loopback address is always allowed; anything
    # else needs the standing cloud switch ON, Lockdown OFF and the monthly
    # money cap not reached, and every unreadable setting is a refusal.
    # "Closed" means refused. jarvis_chatbot_api.py and jarvis_quiz_cloud.py
    # ask it before their socket opens; the other senders are the second lane.
    # It sits BEFORE jarvis_bench.py, which stays LAST.
    "jarvis_egress_gate.py",
    # The phone asking for a desktop update, and ONE card deciding
    # (jarvis_update.py, 2026-11-18; the owner's ask: "the desktop program can
    # update itself, but only at the PC, and only after Windows Hello there. The
    # owner wants the phone to be able to ask for that same update, with the
    # phone's own fingerprint"). It raises the SAME card the chat does -
    # `desktop_update`, tier "ask", `jarvis_quick.UPDATE_ACTION` - reads back the
    # installed and published versions, and runs ONE program after the yes:
    # scripts/update-jarvis.ps1, the same updater the owner runs by hand, in a
    # detached helper that holds the PC's own update lock so the desktop's
    # updater and this one cannot patch the machine at once. Its two routes come
    # from plugins/ready/update, so it adds no patch and no core line. The same
    # entry, in the same position, is in scripts/apply-patches.ps1's $SHIPPED,
    # above jarvis_bench.py, which stays LAST.
    "jarvis_update.py",
    # Picture conversion (jarvis_image_convert.py, 2026-11-18; the owner's "to
    # pdf from an image and so forth", settled by the research lane's report).
    # TWO jobs in one module, each writing ONE NEW file after ONE approval card:
    # pictures into one PDF, and one picture into another format. The PDF half
    # uses img2pdf, which copies a JPEG's own compressed bytes into the PDF -
    # nothing is re-encoded, and that losslessness is the point; Pillow's own
    # PDF writer would re-encode through its JPEG encoder. The picture half uses
    # Pillow and calls JPEG, WebP and AVIF lossy in the sentence the owner
    # reads. The work runs in a bounded child program with a scrubbed
    # environment, and the destination is opened with O_EXCL so no existing
    # file can be replaced. Its suite is backend/test_image_convert.py.
    "jarvis_image_convert.py",
    # The self-benchmark's measurement engine (jarvis_bench.py, 2026-11-04;
    # the owner's own request: measure Atlas's own token speed across the
    # local models, the layer placement and the context sizes, keep a separate
    # history, and explain the results in plain words). Phase 1 is the engine
    # and its store: one run = one model + one setup + N repeats on one lane,
    # the prefill correction (`prompt_eval_count - prompt_eval_cached_count`,
    # never the naive division that inflates by the cache-hit ratio), per-card
    # VRAM and utilisation from nvidia-smi, and its own `bench.jsonl` - it
    # never opens `speed.jsonl`. `bench.patch` is the five routes that reach
    # it. Standard library only, loopback only, no card and no model at import.
    # The same entry is at the end of $SHIPPED in scripts/apply-patches.ps1.
    # It is the LAST entry, and it stays last: a new module goes above it, so
    # the two lists cannot disagree about any other module's position.
    # The homework loop (jarvis_homework.py, 2026-11-26; the owner's "do
    # homework with Atlas to fix these things"): point at an exchange in the
    # encrypted history, replay its routing through the REAL matcher, explain
    # the code location through jarvis_self_improve, and stop wherever a card
    # has to answer. It edits nothing, pushes nothing and merges nothing - the
    # acting is github_fix_and_push, github_open_pr and github_merge_pr, which
    # this module never calls. Read-only, so its lane is in
    # jarvis_quick.READ_ONLY_INTENTS and a private chat hands it to the model
    # instead. Its suite is backend/test_homework_loop.py. The same entry, in
    # the same position, is in scripts/apply-patches.ps1 $SHIPPED, above
    # jarvis_bench.py, which stays LAST.
    # The personal data removal tool (jarvis_privacy_removal.py, 2026-11-26 and
    # SHIPPED on 2026-11-27): find where the owner's name, address, phone and
    # email are listed by data brokers, ask those brokers to delete the
    # listings through the owner's own Gmail App Password, and check afterwards
    # whether they really went. Local by default; the two cloud modes raise ONE
    # consent card that says his details would leave the PC. Its suite is
    # backend/test_privacy_removal.py (316 checks).
    #
    # SHIPPED LATE, ON THE OWNER'S OWN RULING. PR 1 and PR 2 deliberately left
    # it out of this tuple - "only the pull request that wires a live caller may
    # ship a module whole" - and the chat grammar, the settings-registry row and
    # the Privacy tool group were all written as GUARDED imports so an install
    # without it behaved exactly as before. That caller is wired (the five
    # `_PRIVACY_TOOL_INTENTS` in jarvis_quick.py), the owner asked for it to be
    # usable on 2026-11-27, and this entry is what makes the deploy carry it.
    # The same entry, in the same position, is in scripts/apply-patches.ps1
    # $SHIPPED, above jarvis_bench.py, which stays LAST.
    "jarvis_privacy_removal.py",
    # The model lab (jarvis_model_lab.py, 2026-11-28; the owner's own ask: "find
    # one for me through hugging face and download it and benchmark test it,
    # then give me the results and i can set it as a new preset"). It is a LANE,
    # not a second model manager: ONE keyless public search GET to
    # huggingface.co behind the EXISTING `browse_model_catalog` gate action, the
    # file list through `jarvis_hf_inspect`, the cards through
    # `jarvis_bench.read_cards` (EVERY card nvidia-smi reports; measured
    # 2026-11-28, the Hardware reader saw one while nvidia-smi saw three) with
    # `jarvis_model_recommendations.measured_gpus` as the fallback, the download
    # through
    # `jarvis_models.install` (its own `download_model` card, tier "ask"), the
    # benchmark through `jarvis_bench`'s speed suite on its own throwaway server
    # with `pause_for_run`/`warm_back` around it, and the preset as a PROPOSAL
    # only - it never writes the preset table and never switches. The same
    # entry, in the same position, is in scripts/apply-patches.ps1 $SHIPPED,
    # above jarvis_bench.py, which stays LAST.
    "jarvis_model_lab.py",
    # The Live Capability Truth Card (jarvis_capability_card.py, 2026-11-29;
    # PR1 of the owner-approved Capability Truth Card and Dynamic Top-K Tool
    # Loading plan): a deterministic, registry-generated DATA system message
    # that names every one of Atlas's built-in tools, split into what this turn
    # OFFERS and what is built in but not offered, with one marker that can
    # only ever say "may ask". It goes immediately after the rules block
    # (LANE_SYSTEM, untouched) and before any volatile context - the same
    # post-rules slot jarvis_manner.py and jarvis_answer_style.py use - so
    # Ollama's cached prefix stays a prefix. SHIPS OFF: `[tools]
    # dynamic_tool_routing` missing or "off" means no message is built and the
    # request is byte-identical to before it existed; "on" sends it; "shadow"
    # is accepted for the next stage. A registry, settings file or gate that
    # cannot be read sends ONE honest UNREADABLE line, never a partial card.
    # Its suite is backend/test_capability_card.py. The same entry, in the same
    # position, is in scripts/apply-patches.ps1 $SHIPPED, above jarvis_bench.py,
    # which stays LAST.
    "jarvis_capability_card.py",
    # The in-place tool router (jarvis_tool_router.py, 2026-11-29; PR2 of the
    # owner-approved Capability Truth Card plan): the deterministic selection
    # engine that replaces `jarvis_agent.tool_diet_selection` in place when
    # `[tools] dynamic_tool_routing` is "on" - owner-word coverage, the
    # existing hint table, display group words and BM25 over each tool's own
    # vocabulary, plus an optional embedding hook that is off unless a caller
    # supplies one. It eliminates the all-offered-schemas fallback: a question
    # whose only match is a switched-off tool gets the card's honest OFF list
    # and the minimal escape set (the settings door), never 14,500 tokens of
    # schemas. It also carries the monotonic union that keeps the tools array
    # byte-identical across a chat (test_kv_prefix.py). FLAG: default
    # "shadow" - the new selection is computed and recorded but the legacy
    # schemas are still sent; "off" is today's exact bytes; "on" sends the new
    # selection and its fallback. Its suite is backend/test_tool_router.py.
    # The same entry, in the same position, is in scripts/apply-patches.ps1
    # $SHIPPED, above jarvis_bench.py, which stays LAST.
    "jarvis_tool_router.py",
    # The whole-vault composites (jarvis_vault_tools.py, 2026-11-29;
    # PR-N1 of the 17:25 audit plan, three composites per the
    # owner's ruling of 2026-11-29 21:45).
    "jarvis_vault_tools.py",
    # Screens by chat (2026-12-06): "move the calendar card to the left", "hide
    # the Systems card", "make the conversation wider", "undo that layout
    # change". A small QUEUE of layout commands, never a layout: each app
    # fetches what waits for it, applies it through its OWN normalizeLayout
    # (the four protected cards can never be hidden there) and reports applied
    # or refused, and chat says what the apps reported. No card (the owner's
    # choice: live with one-tap Undo), no model, no new gate row, standard
    # library only, and no patch: plugins/ready/ui-layout calls its install()
    # and jarvis_quick calls its handle(). It sits BEFORE jarvis_bench.py,
    # which stays LAST.
    "jarvis_hands_off.py",    # hands off: the owner's own mouse or key pauses a job Atlas is doing in another program; Esc twice ends it (2026-12-19)

    "jarvis_chat_fullness.py",   # how full is this chat: the line under the chat, its switch and the question (2026-12-13)
    "jarvis_show_where.py",   # show me where to click: outline one control in another program, never click it (2026-12-13)
    "jarvis_ui_layout.py",
    "jarvis_search_everywhere.py",  # search everywhere: one question asked of the chats, facts, files and notes searches that already exist; names only, private (2026-12-13)
    "jarvis_unified_search.py",     # one search box over everything, with filters, why it matched and a depth toggle (2026-12-27)
    "jarvis_chat_meaning.py",       # sealed meaning fingerprints so old chats are found by what they mean (2026-12-27)
    "jarvis_setting_preview.py",  # what would this sentence change (the Settings box); reads only (2026-12-22)

    "jarvis_close_apps.py",   # closing apps on the phone: the owner's list, one card per close, the phone does it with Shizuku (2026-12-31)
    "jarvis_routines.py",   # routines you say once: a name for a few of the owner's own fast-path sentences, each run as if typed (2026-12-13)
    "jarvis_timeline.py",   # timeline: what was I doing on Tuesday, read from chats, habits and mood on request, nothing kept (2026-12-08)
    "jarvis_memory_fix.py", # corrects an everyday fact at once, with Undo, and the everyday memory sentences (2026-12-22)
    "jarvis_rules.py",      # Atlas's own rules: what each does, why, and where it came from (2026-12-22)
    "jarvis_modes.py",      # modes: one sentence for several wording and look settings, previewed first, undone in one (2026-12-08)
    "jarvis_learn_mistakes.py",  # learning from mistakes: no, I meant counts, the playbook check runs overnight by itself (2026-12-14)
    "jarvis_workout.py",    # workout coach: your own training style, kept on this PC, never learned (2026-12-12)
    "jarvis_standing_rules.py",  # standing rules: from now on rules in the owner's own words, listed and removed by chat, how to answer only (2026-12-14)
    "jarvis_big_ask.py",    # asks one question before a big task when a wrong guess would cost: which ones, how, who, how long (the owner's pick of 2026-12-16)
    "jarvis_first_use.py",  # first-use questions: the first time an important tool runs Atlas asks one quiz question about it; every tool has a first-use row (2026-12-19)
    "jarvis_chat_tidy.py",  # fewer stray chats: a continue-there offer and a weekly tidy suggestion, never automatic (2026-12-15)
    "jarvis_habit_offers.py",  # habit offers: a follow-up the owner keeps repeating becomes an offer to make it a default, nothing changes without his yes (2026-12-14)
    "jarvis_ai_news.py",  # AI news from sources the owner trusts: a weekly round-up and big stories, off by default (2026-12-21)
    "jarvis_learned_week.py",  # what I learned this week: new facts, rules and corrections in one list, each with Keep or Forget (2026-12-14)
    "jarvis_bedtime.py",  # bedtime work: safe prep, prep plus code or just a list, behind one card (2026-12-27)
    "jarvis_overnight.py",  # overnight research: ask tonight behind one card, the searches run before standby, read the answer in the morning (2026-12-15)
    "jarvis_homework.py",
    "jarvis_task_limits.py",  # what Atlas expects of a coding task, and what a check really proved (2026-12-21)
    "jarvis_code_box.py",    # the locked box code Atlas writes runs in: only the task's folder, no network, no extra powers (the owner's choice of 2026-12-14)
    "jarvis_fix_loop.py",    # the careful loop around Atlas's own fix jobs: syntax check, three tries, project notebook, trial record (2026-12-30)
    "jarvis_answer_buttons.py",   # buttons inside answers: choices, a number slider or a Do it button, read from the answer's end; a button only types words (2026-12-12)
    "jarvis_outside_log.py",   # What left this PC: a socket hook that lists every outside connection - when, which feature, which service, how big; never content, kept on this PC (2026-12-21)
    "jarvis_voice_fixes.py",   # Tap-to-fix for dictation: the owner's words and learned word fixes, encrypted on this PC (2026-12-22)
    "jarvis_trackers.py",    # trackers: gas, sleep and the like, logged by chat into schedule.db beside the named lists, never learned (2026-12-15)
    "jarvis_defender.py",  # asks Windows Defender to check a file that arrived (2026-12-21)
    "jarvis_conversation_review.py",  # review this conversation: local model, one card, one report pull request (2026-12-21)
    "jarvis_upkeep.py",  # the records chore in plain code, asked for in chat: one card (2026-12-27)
    "jarvis_pr_worker.py",  # the pull request worker: every open pull request, merged when all seven checks pass, fixed when they fail; off until one card (2026-12-15)
    "jarvis_pr_queue.py",  # which pull requests merge cleanly together: a read-only plan in small batches (the owner, 2026-12-27)
    "jarvis_ai_jobs.py",     # scheduled AI jobs (for example: every Monday at 8, summarize my week), read-only, local model, one card for a repeat (2026-12-12)
    "jarvis_scheduled_modes.py",  # scheduled modes: preset, setting and tool steps at set times under one approval card; Internet steps ask each time (2026-12-22)
    "jarvis_preapproval.py",  # a scheduled job's yes is collected when it is set up, pinned, and checked before it runs; allowances he sets (2026-12-27)
    "jarvis_model_quiz.py",  # the quiz the Test this model flow scores, with strict answer reading (2026-12-21) - no patch
    "jarvis_model_talk.py",  # choosing what to test, asking about results, the owner's own test questions (2026-12-21) - no patch
    # Model downloads survive a dropped connection (2026-12-21): arm() wraps
    # jarvis_models._pull_lines; jarvis_tool_updates calls it at start-up.
    "jarvis_download_retry.py",
    "jarvis_confidence.py",  # how sure Atlas is, from evidence: shown when unsure or when it matters; the owner shapes it (2026-12-21) - no patch
    "jarvis_model_test.py",  # the Test this model flow (2026-12-21): the window sweep, chat wording, one card - no patch
    "jarvis_picture_look.py",  # pictures: zoom into one part of an attached picture, find where something is on it, compare two; secret blackout on every part (2026-12-15)
    # Noticing and updating Ollama itself on one card (2026-12-21); started by
    # jarvis_tool_updates, reached by chat.
    "jarvis_ollama_update.py",
    # Find me an app (2026-12-26): F-Droid, GitHub and the web through the web search - no patch.
    "jarvis_app_finder.py",
    # Reading the phone's texts when asked and on a schedule (the owner's
    # decision, 2026-12-26) - no patch: its routes go through jarvis_brain_reads.
    "jarvis_texts.py",
    # The phone's notes, reminders and chats handed back to the PC (2026-12-27).
    # Routes ride on jarvis_setup.install() - no patch.
    "jarvis_phone_sync.py",
    # "Make your own": how to build an idea, or what is in the way (the owner's
    # ask, 2026-12-27) - no patch.
    "jarvis_make_your_own.py",
    "jarvis_bench.py"
)


# --------------------------------------------------------------------------
#   THE BESIDE-FILES: ONE TABLE FOR BOTH ROUTES TO A LIVE PC (2026-11-29)
# --------------------------------------------------------------------------
#
# The published base carries more than the modules it copies whole: some of its
# code reads files that sit beside it without importing them. TWO tools carry
# those files, and until 2026-11-29 each kept its OWN hand-typed list of which
# files they are:
#
#   * tools/gen_base_from_backend.py - `BESIDE` / `BESIDE_BINARY` - re-takes
#     them into the published base (`jarvis-backend/`);
#   * tools/reconcile_live_backend.py - `BESIDE_DEPLOY_FILES` - carries onto the
#     owner's live PC the ones the patcher cannot.
#
# TWO LISTS FOR ONE FACT DRIFTED, ONCE, AT THE OWNER'S EXPENSE (2026-11-28).
# The broker registry was added to the generator's list, so the base carried it
# and every base/regen check passed - and the deploy tool's list did not name
# it, so the owner's live PC got `jarvis_privacy_removal.py` and not
# `privacy_broker_registry.json`. `broker_count()` answered zeros and the chat
# truthfully said the broker list was not beside the module, after a deploy
# that printed PASS. The mirror image would be as bad: a file named only to
# the deploy would reach a live PC and never the base a fresh install starts
# from.
#
# SO THERE IS NOW ONE LIST, and this tuple is it. Both tools import it and
# derive their public names from it - the generator's `BESIDE` is this table's
# (name, where, why) view, and the deploy's `BESIDE_DEPLOY_FILES` is its
# `deploy` rows - so a file added here reaches both routes with no second edit.
# The byte-for-byte copies stay in the generator's `BESIDE_BINARY` tuple: every
# one of them is in `$SHIPPED`, so both routes already carry them the same way
# they carry a module, and `backend/test_beside_shipped_one_list.py` proves it.
#
# WHAT THE FOURTH ITEM IS, and why it is still typed here: it is a CLAIM about
# how the file reaches a live PC, and that test checks every claim against the
# authoritative `$SHIPPED` list in `scripts/apply-patches.ps1`.
#
#   BESIDE_ROUTE_SHIPPED  the file is in `$SHIPPED`, so the patcher copies it
#                         and the deploy's shipped sync carries it too.
#   BESIDE_ROUTE_DEPLOY   the file is NOT in `$SHIPPED`, so a deploy has to
#                         carry it or a live PC never gets it;
#                         `tools/reconcile_live_backend.py` does, by bytes from
#                         the ref it deploys.
#   BESIDE_ROUTE_NEVER    a deploy deliberately does not carry it, and the
#                         entry says why: the owner's settings file is never
#                         overwritten, the look spec is re-taken from his own
#                         folder, and the desktop's lockfile is not the
#                         backend's.
BESIDE_ROUTE_SHIPPED = "shipped"
BESIDE_ROUTE_DEPLOY = "deploy"
BESIDE_ROUTE_NEVER = "never"

#: Every TEXT file the published base carries beside the modules it copies
#: whole: (name in the base, where it comes from, why, how a live PC gets it).
#: The rows keep the generator's long-standing order, and the comments that
#: used to sit in its table are here with the rows they explain.
#: `{repo}` is this repository and `{source}` is the backend folder being
#: re-taken; no other placeholder is used.
BESIDE_SHIPPED = (
    ("jarvis_hud.html", "{repo}/jarvis-desktop/src/jarvis_hud.html",
     "jarvis_hud.py serves HERE/jarvis_hud.html at \"/\", and it was never in "
     "the backend folder",
     BESIDE_ROUTE_SHIPPED),
    ("jarvis-framework.toml", "{repo}/backend/rebuilt/jarvis-framework.toml",
     "the TEMPLATE a new user needs, never the owner's live settings file",
     BESIDE_ROUTE_NEVER),
    ("requirements.lock", "{repo}/backend/requirements.lock",
     "jarvis_tool_updates.py, jarvis_backup.py, jarvis_pc_help.py read it",
     BESIDE_ROUTE_DEPLOY),
    ("quiz_grader_cases.json", "{repo}/backend/quiz_grader_cases.json",
     "eval_quiz_grader.py reads it",
     BESIDE_ROUTE_DEPLOY),
    # The broker registry (2026-11-28): jarvis_privacy_removal.py reads it
    # beside itself, and it is the file that keeps the personal-data removal
    # tool from fetching a registry at request time - a base without it has no
    # brokers, so the deploy has to carry it. The bytes are the point: the
    # registry is checked against the copy committed beside the module, SHA-256
    # and all.
    ("privacy_broker_registry.json", "{repo}/backend/privacy_broker_registry.json",
     "jarvis_privacy_removal.py reads it beside itself, and a base without it "
     "has no broker list at all",
     BESIDE_ROUTE_DEPLOY),
    # The quote corpus (2026-11-05): jarvis_quotes.py reads it beside itself, so
    # a fresh copy of the base has to carry it or its first quote fails.
    ("quotes_corpus.json", "{repo}/backend/quotes_corpus.json",
     "jarvis_quotes.py reads it beside itself",
     BESIDE_ROUTE_SHIPPED),
    # The self-code map (2026-11-07): jarvis_self_code.py reads it beside itself
    # too, so a base without it answers every question about its own code with
    # "the map was not installed with this build".
    ("jarvis-self-code.json", "{repo}/backend/jarvis-self-code.json",
     "jarvis_self_code.py reads it beside itself",
     BESIDE_ROUTE_SHIPPED),
    ("rust-crates.lock", "{repo}/jarvis-desktop/src-tauri/Cargo.lock",
     "jarvis_tool_updates.py reads it, and a stale copy reports old Rust versions",
     BESIDE_ROUTE_DEPLOY),
    ("jarvis-visual-spec.json", "{source}/jarvis-visual-spec.json",
     "the owner's own copy, which is what /api/visual-spec reads",
     BESIDE_ROUTE_NEVER),
    # --- The browser's own files (2026-10-23, PWA Slice 3a) -----------------
    # `jarvis_hud.py`'s STATIC_ASSETS whitelist serves each of these from
    # beside itself at the URL the page asks for, so a fresh copy of the base
    # has to carry them or the page loads half-dressed (no theme, no fonts,
    # every module a 404). This repository keeps them under backend/static/,
    # flattened to the single names the whitelist reads; the page's real
    # copies are in jarvis-desktop/src/, and backend/test_hud_static.py fails
    # if the two ever differ.
    ("theme.css", "{repo}/backend/static/theme.css",
     "the page's stylesheet: jarvis_hud.py serves it at /theme.css",
     BESIDE_ROUTE_SHIPPED),
    ("fonts.css", "{repo}/backend/static/fonts.css",
     "the @font-face declarations the page loads at /fonts/fonts.css",
     BESIDE_ROUTE_SHIPPED),
    ("lane-warning.js", "{repo}/backend/static/lane-warning.js",
     "a module the page imports; served at /lane-warning.js",
     BESIDE_ROUTE_SHIPPED),
    ("hud-actions.js", "{repo}/backend/static/hud-actions.js",
     "a module the page imports; served at /hud-actions.js",
     BESIDE_ROUTE_SHIPPED),
    ("hud-safety.js", "{repo}/backend/static/hud-safety.js",
     "a module the page imports; served at /hud-safety.js",
     BESIDE_ROUTE_SHIPPED),
    ("hud-edit.js", "{repo}/backend/static/hud-edit.js",
     "a module the page imports; served at /hud-edit.js",
     BESIDE_ROUTE_SHIPPED),
    ("hud-chat-layout.js", "{repo}/backend/static/hud-chat-layout.js",
     "a module the page imports; served at /hud-chat-layout.js",
     BESIDE_ROUTE_SHIPPED),
    ("hud-presets.js", "{repo}/backend/static/hud-presets.js",
     "a module the page imports; served at /hud-presets.js",
     BESIDE_ROUTE_SHIPPED),
    # The History sidebar (2026-10-27): the page loads it with a plain
    # `<script src="hud-history.js" defer>`, so the browser HUD needs it
    # beside the server as well - a deploy that leaves it out hands a browser
    # a page whose History button never appears, silently.
    ("hud-history.js", "{repo}/backend/static/hud-history.js",
     "the History sidebar the page loads at /hud-history.js (2026-10-27)",
     BESIDE_ROUTE_SHIPPED),
    ("history-actions.js", "{repo}/backend/static/history-actions.js",
     "the row-action table the History sidebar imports at "
     "/history-actions.js, shared with the Brain (2026-10-27)",
     BESIDE_ROUTE_SHIPPED),
    ("invoke-budget.js", "{repo}/backend/static/invoke-budget.js",
     "a module hud-presets.js imports; served at /invoke-budget.js",
     BESIDE_ROUTE_SHIPPED),
    ("galaxy-presets.js", "{repo}/backend/static/galaxy-presets.js",
     "the module the Galaxy's look switcher imports; served at "
     "/galaxy-presets.js",
     BESIDE_ROUTE_SHIPPED),
    ("galaxy-cosmos.js", "{repo}/backend/static/galaxy-cosmos.js",
     "the module the Galaxy's 3D engine imports; served at "
     "/galaxy-cosmos.js",
     BESIDE_ROUTE_SHIPPED),
    ("private-speech.js", "{repo}/backend/static/private-speech.js",
     "the page's speech rule; served at /private-speech.js",
     BESIDE_ROUTE_SHIPPED),
    ("face-voice.js", "{repo}/backend/static/face-voice.js",
     "a module the page imports; served at /face-voice.js",
     BESIDE_ROUTE_SHIPPED),
    ("face-moments.js", "{repo}/backend/static/face-moments.js",
     "a module the page imports; served at /face-moments.js",
     BESIDE_ROUTE_SHIPPED),
    ("face-music.js", "{repo}/backend/static/face-music.js",
     "a module the page imports; served at /face-music.js",
     BESIDE_ROUTE_SHIPPED),
    ("face-life.js", "{repo}/backend/static/face-life.js",
     "a module the page imports; served at /face-life.js",
     BESIDE_ROUTE_SHIPPED),
    ("face-life.css", "{repo}/backend/static/face-life.css",
     "a stylesheet the page links; served at /face-life.css",
     BESIDE_ROUTE_SHIPPED),
    ("face-tuning.js", "{repo}/backend/static/face-tuning.js",
     "a module the page imports; served at /face-tuning.js",
     BESIDE_ROUTE_SHIPPED),
    ("animal-shared.js", "{repo}/backend/static/animal-shared.js",
     "a module the page imports; served at /animal-shared.js",
     BESIDE_ROUTE_SHIPPED),
    ("hud-layout.js", "{repo}/backend/static/hud-layout.js",
     "a module hud-edit.js/hud-presets.js import; served at /hud-layout.js",
     BESIDE_ROUTE_SHIPPED),
    ("hud-layout-store.js", "{repo}/backend/static/hud-layout-store.js",
     "a module hud-edit.js imports; served at /hud-layout-store.js",
     BESIDE_ROUTE_SHIPPED),
    # PWA Slice 2 (2026-10-23): the page's external browser bridge. It is not a
    # front-end module the page imports, but the page loads it with a <script
    # src>, so the closed-world whitelist has to serve it from beside the
    # server too - and a deploy that leaves it out hands a browser a page whose
    # bridge 404s (the F1 cross-slice blocker the independent review found).
    ("hud-web-bridge.js", "{repo}/backend/static/hud-web-bridge.js",
     "the browser bridge the page loads at /hud-web-bridge.js (PWA Slice 2)",
     BESIDE_ROUTE_SHIPPED),
    # PWA Slice 3b (2026-10-23): the home-screen manifest the page head links,
    # and the service worker the bridge registers in a secure context. Both are
    # text files served beside the server.
    ("manifest.webmanifest", "{repo}/backend/static/manifest.webmanifest",
     "the home-screen manifest the page links at /manifest.webmanifest",
     BESIDE_ROUTE_SHIPPED),
    ("sw.js", "{repo}/backend/static/sw.js",
     "the privacy-safe service worker the bridge registers at /sw.js",
     BESIDE_ROUTE_SHIPPED),
    # The browser HUD's face (2026-10-25, the owner's decision: serve it). The
    # HUD page's #reactor iframe asks for faces.html; the page and the scripts
    # it loads are served by the closed whitelist from beside the server, so
    # the published base has to carry them or a fresh copy of the base answers
    # the face with the server's own 404 again.
    ("faces.html", "{repo}/backend/static/faces.html",
     "the HUD's face page; served at /faces.html",
     BESIDE_ROUTE_SHIPPED),
    ("faces-spec.js", "{repo}/backend/static/faces-spec.js",
     "a script faces.html loads; served at /faces-spec.js",
     BESIDE_ROUTE_SHIPPED),
    ("face-pace.js", "{repo}/backend/static/face-pace.js",
     "a script faces.html loads; served at /face-pace.js",
     BESIDE_ROUTE_SHIPPED),
    ("critter-pose.js", "{repo}/backend/static/critter-pose.js",
     "a script faces.html loads; served at /critter-pose.js",
     BESIDE_ROUTE_SHIPPED),
    ("critter-owl.js", "{repo}/backend/static/critter-owl.js",
     "a script faces.html loads; served at /critter-owl.js",
     BESIDE_ROUTE_SHIPPED),
    ("critter-otter.js", "{repo}/backend/static/critter-otter.js",
     "a script faces.html loads; served at /critter-otter.js",
     BESIDE_ROUTE_SHIPPED),
    ("critter-monkey.js", "{repo}/backend/static/critter-monkey.js",
     "a script faces.html loads; served at /critter-monkey.js",
     BESIDE_ROUTE_SHIPPED),
    ("critter-robot.js", "{repo}/backend/static/critter-robot.js",
     "a script faces.html loads; served at /critter-robot.js",
     BESIDE_ROUTE_SHIPPED),
    ("critter-cubs.js", "{repo}/backend/static/critter-cubs.js",
     "a script faces.html loads; served at /critter-cubs.js",
     BESIDE_ROUTE_SHIPPED),
    ("critter-council.js", "{repo}/backend/static/critter-council.js",
     "a script faces.html loads; served at /critter-council.js",
     BESIDE_ROUTE_SHIPPED),
    ("critter-music.js", "{repo}/backend/static/critter-music.js",
     "a script faces.html loads; served at /critter-music.js",
     BESIDE_ROUTE_SHIPPED),
    ("face-scene.js", "{repo}/backend/static/face-scene.js",
     "a script faces.html loads; served at /face-scene.js",
     BESIDE_ROUTE_SHIPPED),
    ("critters-wear-gen.js", "{repo}/backend/static/critters-wear-gen.js",
     "a script faces.html loads; served at /critters-wear-gen.js",
     BESIDE_ROUTE_SHIPPED),
    ("face-studio.js", "{repo}/backend/static/face-studio.js",
     "a script faces.html loads; served at /face-studio.js",
     BESIDE_ROUTE_SHIPPED),
    ("face-studio.css", "{repo}/backend/static/face-studio.css",
     "a stylesheet faces.html loads; served at /face-studio.css",
     BESIDE_ROUTE_SHIPPED),
    ("critters-gen.js", "{repo}/backend/static/critters-gen.js",
     "a script faces.html loads (generated critters); served at "
     "/critters-gen.js",
     BESIDE_ROUTE_SHIPPED),
    ("critters-council-gen.js", "{repo}/backend/static/critters-council-gen.js",
     "a script faces.html loads (the fifteen characters, generated); served at "
     "/critters-council-gen.js",
     BESIDE_ROUTE_SHIPPED),
    ("lipsync.js", "{repo}/backend/static/lipsync.js",
     "a script faces.html loads; served at /lipsync.js",
     BESIDE_ROUTE_SHIPPED),
    ("sky.js", "{repo}/backend/static/sky.js",
     "a script faces.html loads; served at /sky.js",
     BESIDE_ROUTE_SHIPPED),
    ("season.js", "{repo}/backend/static/season.js",
     "a script faces.html loads; served at /season.js",
     BESIDE_ROUTE_SHIPPED),
    ("face-words.js", "{repo}/backend/static/face-words.js",
     "a module faces.html imports; served at /face-words.js",
     BESIDE_ROUTE_SHIPPED),
    ("jarvis-link.js", "{repo}/backend/static/jarvis-link.js",
     "a module faces.html imports (the face signal); served at /jarvis-link.js",
     BESIDE_ROUTE_SHIPPED),
    ("card-words.js", "{repo}/backend/static/card-words.js",
     "a module jarvis-link.js imports; served at /card-words.js",
     BESIDE_ROUTE_SHIPPED),
    ("replace-confirm.js", "{repo}/backend/static/replace-confirm.js",
     "a module jarvis-link.js imports; served at /replace-confirm.js",
     BESIDE_ROUTE_SHIPPED),
    ("card-risk.js", "{repo}/backend/static/card-risk.js",
     "a module jarvis-link.js imports (the risk rating); served at /card-risk.js",
     BESIDE_ROUTE_SHIPPED),
    ("status-art.js", "{repo}/backend/static/status-art.js",
     "a module jarvis-link.js imports (the status moments); served at /status-art.js",
     BESIDE_ROUTE_SHIPPED),
    ("motion.js", "{repo}/backend/static/motion.js",
     "a module status-art.js imports (the Motion setting); served at /motion.js",
     BESIDE_ROUTE_SHIPPED),
    ("markdown.js", "{repo}/backend/static/markdown.js",
     "the answer formatter the page imports; served at /markdown.js (2026-12-01)",
     BESIDE_ROUTE_SHIPPED),
    # The HUD's offline 3D library (2026-10-27): three.js r128, the official
    # MIT build the approved "exact Gemini cosmos" port draws with. It is
    # carried like the files above but deliberately NOT a whitelist key yet,
    # and no page loads it - the port PR adds both together. It is plain ASCII
    # with LF endings, so the text copy is byte for byte the official build;
    # backend/test_vendored_three.py pins its SHA-256 in every copy.
    ("three.min.js", "{repo}/backend/static/three.min.js",
     "the vendored three.js r128 the HUD's 3D port will load; served at "
     "/three.min.js",
     BESIDE_ROUTE_SHIPPED),
)


def _same_text(a: Path, b: Path) -> bool:
    # Line endings do not count: a Windows clone may hold CRLF copies of
    # files that are LF here, and Python reads both the same.
    return (a.read_bytes().replace(b"\r\n", b"\n")
            == b.read_bytes().replace(b"\r\n", b"\n"))


def require_shipped(*names: str) -> None:
    """Stop the suite, plainly, if the backend's copy of a shipped module is
    missing or is not the one in this repository.

    Only when JARVIS_BACKEND is set - that is, when the suite is being run
    against a real install. Without this, the suite imported THIS folder's
    copy whenever the backend had none (every suite also puts this folder on
    sys.path), passed, and said nothing about the copy the backend actually
    runs. In the dev container BACKEND is this folder, so there is nothing
    to compare and nothing happens.
    """
    if not os.environ.get("JARVIS_BACKEND") or BACKEND == _HERE:
        return
    problems = []
    for n in names:
        # "rebuilt/jarvis_memory.py" is this repository's path; on the PC the
        # file sits beside jarvis_hud.py under its own name.
        leaf = n.rsplit("/", 1)[-1]
        theirs, ours = BACKEND / leaf, _HERE / n
        shown = "backend\\" + n.replace("/", "\\")
        if not theirs.is_file():
            problems.append(f"{leaf} is not in {BACKEND}, so the feature it carries "
                            f"is switched off there. Copy {shown} into the "
                            f"backend folder (apply-patches.ps1 does this for you).")
        elif ours.is_file() and not _same_text(theirs, ours):
            problems.append(f"{leaf} in {BACKEND} is not the copy in this repository "
                            f"(an older one, most likely). Copy {shown} into "
                            f"the backend folder (apply-patches.ps1 does this for you).")
    if problems:
        for p in problems:
            print("FAIL  " + p)
        print("\nNot run: this suite would have tested this repository's copy "
              "instead of the one your backend uses.")
        sys.exit(1)


def require_rebuilt(*modules: str) -> None:
    """Stop the suite, plainly, if a module this repository ships WHOLE
    (`backend/rebuilt/`) cannot be imported in this run.

    THE GUARD FOR THE LINE AT THE TOP OF THIS FILE. `_REBUILT` is put on
    sys.path above, so a suite that needs one of the ten shipped-whole modules
    imports it in every run mode. If that line is ever lost, the suite used to
    die at the next `import jarvis_memory` with a bare traceback and no checks
    at all; five suites failed exactly that way in a clone of this repository
    (`ModuleNotFoundError: No module named 'jarvis_memory'`, measured
    2026-10-10). This says so in one named line instead, and exits.

    Sibling of `require_shipped` above, with the same shape for the same
    reason: a suite that cannot import the module under test must say that,
    not look like nine assertion failures. Call it BEFORE the import:

        from _where import require_rebuilt
        require_rebuilt("jarvis_memory")
        import jarvis_memory as M

    When JARVIS_BACKEND is set, `require_shipped` is still the check that the
    backend's own copy is the one being used; this only asks whether the
    module can be imported at all.
    """
    problems = []
    for name in modules:
        try:
            __import__(name)
        except Exception as exc:                 # noqa: BLE001 - report, never raise
            problems.append(f"{name}: {type(exc).__name__}: {exc}")
    if problems:
        print("FAIL  this run cannot import the modules this repository ships "
              "whole (backend/rebuilt/):")
        for p in problems:
            print("      " + p)
        print(f"      _where.py looks in {_REBUILT} and puts it on sys.path; "
              f"BACKEND is {BACKEND}. {explain()}")
        print("\nNot run: this suite would have tested something other than the "
              "modules it is about.")
        sys.exit(1)


# ===== the published base ==================================================
#
# THIS IS jarvis-backend/'s COPY, AND IT IS NOT THIS REPOSITORY'S. Everything
# above this line is backend/_where.py, word for word. These last lines are the
# whole of the difference, and backend/test_base_regeneration.py fails if the
# two files differ by anything else.
#
# It is in the base at all because import_history.py - which the base carries,
# and which must run from a cloned folder with no repository around it - imports
# BACKEND and explain from this file. Nothing else in jarvis-backend/ imports
# it: the SHIPPED tuple above and require_shipped() below belong to the
# repository's own test runner, and the base carries none of those tests.
#
# It was kept by hand until 2026-10-10, and by then it had gone stale: 77 lines
# of SHIPPED entries this repository's copy had gained and this one had not,
# with nothing to notice. tools/gen_base_from_backend.py now DERIVES this file
# from backend/_where.py, so re-taking the base refreshes it too, and
# backend/test_base_regeneration.py is what says the two have not drifted apart
# again.
