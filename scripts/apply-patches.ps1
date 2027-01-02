<#
.SYNOPSIS
  Bring your backend folder fully up to date: patches, the modules this
  repository ships, the settings file if you have none, Python packages -
  then run the tests.

.DESCRIPTION
  backend/README.md used to say "git apply this, then this, ... and so on, in
  table order" - twenty patches, in a required order, with a backup step you
  had to remember. That is a bad thing to ask of anyone, and the failure mode
  is the worst kind: patch eleven fails and you are left half-applied, with no
  record of which half.

  This does the whole thing, and it will not leave you half-applied:

    1. DRY-RUNS the whole list of patches first, on a copy. If it would fail,
       it stops and changes nothing at all.
    2. Backs up every file that is about to be touched, into a timestamped
       folder (_jarvis-backup-<date> inside the backend folder), then applies
       the patches in order.
    3. Copies in every module this repository ships whole - the ten rebuilt
       ones (backend/rebuilt/), the tools jarvis_agent.py offers, and the new
       modules the patches call - backing up any older copy first.
    4. Puts jarvis-framework.toml (the settings file) in place ONLY if there
       is none yet. Yours is never overwritten; if it differs from this
       repository's copy, the differences are listed for you to decide on.
    5. Installs the Python packages from the hash-locked
       backend/requirements.lock into the real Python (not the Microsoft Store
       shortcut that is also called `python`).
    6. Runs the test suites and prints a summary.

  Safe to run again. Four starting points work:
    - nothing applied yet: the whole list goes on;
    - everything applied already: it says so and changes nothing;
    - SOME applied, by an earlier run with an older list: those are taken
      off, newest first, and the whole list is put back on in the current
      order - rehearsed on a copy first like everything else;
    - an OLDER VERSION of a patch applied, from before that patch was edited
      here: it is recognised (backend/patch-history keeps every earlier
      committed version), taken off, and the current version put on in its
      place - rehearsed on a copy first, and named in what the script prints.

.PARAMETER BackendPath
  The folder holding jarvis_hud.py. Defaults to the path in backend/README.md.

.PARAMETER Revert
  Undo: take every applied patch back off, newest first.

.PARAMETER SkipTests
  Apply, but do not run the test suites afterwards.

.PARAMETER FixLineEndings
  Your backend's own .py files (the ones the patches change) have Windows
  line endings (CRLF), and the patches are written with LF, so nearly every
  patch reports "not onto the files as they are". With this switch, each such
  file is first copied into _jarvis-backup-<date>-endings inside the backend
  folder, then rewritten with LF endings - nothing else about it changes, and
  Python reads both. The rewrite happens only AFTER the rehearsal (on a copy
  that is converted the same way) has succeeded and every other check has
  passed, so a run that stops early has not touched your files. Without the
  switch nothing of yours is rewritten and the script only says which files
  are affected and the command to run.

.PARAMETER Force
  By default the script refuses to change anything while the Atlas that runs
  THIS backend folder is still running - a Python program whose command line
  names this folder's own jarvis_hud.py (see Test-NamesThisBackendsHud for the
  exact rule, and for what it cannot see). It has to: a running Atlas has the
  files open and would go on running the old code. A Python program that is
  not this folder's Atlas - another backend folder's, or a test suite - is not
  a reason to refuse. Close Atlas and run again; -Force skips that check.

.PARAMETER SkipPackages
  Do not run pip. The packages in the hash-locked backend/requirements.lock are
  then yours to install; the features that need them stay off until you do.

.PARAMETER SkipMissing
  Leave out any patch that needs a backend file which is not there, and apply
  the rest. A PARTIAL install: the features those patches carry will not be
  present. Only use it once you have looked for the missing files and they
  really are gone - the script prints the command to search for them.

.PARAMETER StateJson
  Write what the rehearsal decided about each patch to this file, as JSON, and
  carry on exactly as before. Give it a path:
  `-StateJson "C:\somewhere\jarvis-state.json"`. One entry per patch: "taken-off"
  (the run found its work and took it off, to put the current text back on),
  "taken-off-older-text" (the same, but what came off was an older committed
  version of the patch), "on-but-unstrippable" (its work is there and no text of
  it can take it off these files) or "not-recognised" (neither). Off unless
  given: without it nothing is written and the run is unchanged. The file is
  written even when the run then refuses - a refusal is when the record matters
  most. No behaviour depends on it yet; it is the classification step 1 of
  docs/UPDATER-REDESIGN.md section 5 asks for, and the manifest, the drift check
  and the backup decision are built on top of it.

.PARAMETER Manifest
  Where the record of a finished run goes. Defaults to `_jarvis-state.json`
  beside the backend, which is what this script reads on a later run to know
  what the files are supposed to hold. Off with `-Manifest none`. The record is
  written only after a run that finished with no problem at all: a run that
  refused, or that stopped part way, leaves any earlier record exactly as it
  was, so the baseline it holds is never quietly replaced. See the note under
  step 2 in this script, and docs/UPDATER-REDESIGN.md sections 4.1 and 5.

  A COPY THAT CARRIES THIS FILE CANNOT BE REHEARSED, AND THE RESULT IS NOT A
  FALSE PASS (measured 2026-10-15, after a session lost real time to it). When
  the record is present AND every file hash in it still agrees, this script
  takes the fast path in step 2, skips the rehearsal, and says "All N patches
  are already on your backend (recorded by the last run)". That answer is
  EARNED rather than assumed: `Test-ManifestCurrent` must pass and
  `Test-ManifestDrift` must find nothing, so a record that disagrees with the
  files on disk is not believed - it prints the drifted file names and runs the
  rehearsal anyway.

  What it means in practice is narrower than "a stale record fakes a pass": a
  copy of `jarvis-backend/` has NO record (`jarvis-backend/` does not ship one),
  so rehearsing against a fresh copy always rehearses. The trap is reusing a
  directory an earlier run already recorded - including `$env:TEMP\hudstack`
  from the handoff's own instructions, which a previous run leaves a record in.
  Point the rehearsal at a NEWLY COPIED directory and the fast path cannot
  trigger. If you are unsure, `Remove-Item` the `_jarvis-state.json` in the copy
  first, or use `-Manifest none`.

.EXAMPLE
  From the folder this repository is cloned into. -ExecutionPolicy Bypass
  lets Windows run a script file for this one command, without changing any
  setting:

  powershell -ExecutionPolicy Bypass -File .\scripts\apply-patches.ps1
  powershell -ExecutionPolicy Bypass -File .\scripts\apply-patches.ps1 -BackendPath "D:\jarvis"
  powershell -ExecutionPolicy Bypass -File .\scripts\apply-patches.ps1 -Revert
#>

[CmdletBinding()]
param(
    [string] $BackendPath = "$env:USERPROFILE\Documents\Claude\Open jarvis files\Desktop program",
    [switch] $Revert,
    [switch] $SkipTests,
    [switch] $SkipMissing,
    [switch] $SkipPackages,
    [switch] $FixLineEndings,
    [switch] $Force,
    [string] $StateJson = '',
    [string] $Manifest = ''
)

$ErrorActionPreference = 'Stop'

# The order is the one in backend/README.md, and it is not arbitrary.
# memory-safety must land before anything makes the extractor run, or the
# first accepted proposal retires a roughly-matching unrelated fact,
# permanently. bitemporal edits code memory-safety wrote and a route
# memory-pane added, so it is also a TEXTUAL dependency and must go last.
$PATCHES = @(
    'memory-safety.patch'
    'events-pump.patch'
    'appearance.patch'
    'gate-push.patch'
    'skill-notes.patch'
    'documents-honesty.patch'
    'memory-prefix.patch'
    'extraction-wiring.patch'
    'voice-503.patch'
    'degrade-filter.patch'
    'vram-estimate.patch'
    'memory-pane.patch'
    'token-file.patch'
    'bitemporal.patch'
    'embedding-guard.patch'
    'gpu-offload.patch'
    'gate-outcome.patch'
    'no-auto-approve.patch'
    'memory-noise.patch'
    # After memory-noise: its context is that patch's dedupe rewrite (the
    # 'pending','rejected' query) and memory-safety's queue_full() field.
    'decide-once.patch'
    'event-allowlist.patch'
    # Last: it rewrites `pending()` and `_push` in jarvis_gate.py, which
    # gate-outcome and no-auto-approve have already edited, and the
    # doorbell copy in jarvis_events.py that event-allowlist wrote. Its
    # context lines are their output, so it cannot go earlier.
    'approval-notice.patch'
    # Textually independent of everything above - it only ADDS new entries
    # to two dictionaries in jarvis_gate.py, touching no line any other
    # patch here touches. Listed last for readability, not because order
    # matters for this one.
    'ui-control-wiring.patch'
    # The tool->action gaps (2026-10-03). Eleven names jarvis_agent.py's
    # TOOLS have always put to jarvis_gate had no _TOOL_ACTIONS entry, so
    # action_for_tool() fell through to "unclassified_tool" and every call
    # asked. It only ADDS entries, at the very END of the _TOOL_ACTIONS dict
    # (after "persona_write"), so it touches no line any other patch edits -
    # not the entries ui-control-wiring, plan-gate, email-send, draft-email
    # or inbox-tidy add near the top of that dict, and not the closing brace
    # the _RANK and _NO_RULE_FROM_DENIAL blocks further down are built on.
    # It still goes right after ui-control-wiring because that is the last
    # patch in this list that puts lines into _TOOL_ACTIONS above this one's
    # own region - the table this patch completes.
    'gate-entries.patch'
    # Also independent - touches jarvis_hud.py's /api/chat, but a different
    # few lines than degrade-filter or any other patch that lands there.
    'ollama-direct.patch'
    # Textually independent of ollama-direct too, but listed right after it:
    # a tool-enabled local turn only makes sense once the local lane is
    # actually reaching Ollama.
    'tool-calling-wiring.patch'
    # Its context lines are token-file's output (the token banner and the
    # line above HUD_TOKEN), which nothing after token-file touches. Last so
    # a backend that already has everything above takes only this.
    'loopback-too.patch'
    # After all of these. Its context lines are other patches' output:
    # memory-safety's _accept() and the end of propose() in jarvis_extract.py
    # (with memory-noise and decide-once already above it), memory-pane's
    # GET and POST memory routes, and tool-calling-wiring's `if use_tools:`
    # split in /api/chat. So it cannot go earlier than tool-calling-wiring.
    'feedback.patch'
    # After feedback.patch, and it MUST stay after it: feedback's POST hunk
    # ends on the memory-route tuple line ("/api/memory/learning",
    # "/api/memory/sleep_time"):) that this patch rewrites to add keep_both,
    # so the other way round feedback fails to apply (checked with git apply
    # on a rebuilt jarvis_hud.py). Its jarvis_extract.py context is the output of
    # memory-safety, memory-noise and decide-once (the dedupe lines, the
    # full-queue counter, setup_status's dropped_full block and the file's
    # last function), and its jarvis_hud.py context is the learner and call
    # site extraction-wiring wrote and the memory block memory-pane wrote.
    # It needs backend\jarvis_intake.py copied into the backend folder too;
    # without it every hook falls back to the old behaviour.
    'memory-intake.patch'
    # Needs appearance.patch: both of its hunks sit inside lines appearance
    # wrote (the /api/visual-spec entry in the GET list, and the end of the
    # /api/visual-spec branch). Nothing else here touches those lines. It
    # also needs jarvis_skill_discovery.py copied beside jarvis_hud.py, or
    # the route answers "available": false - it never fails the request.
    'skill-suggest.patch'
    # Its context lines are documents-honesty's output (the three
    # _has_table(DOCS_DB, "documents") checks and the _has_table function),
    # so it must come after that one. Needs jarvis_owned_tables.py copied
    # into the backend folder; without it the documents are simply never
    # read, which is the safe side.
    'documents-owned.patch'
    # Its context lines are gpu-offload's output (the "offload" line in
    # _models_view) and tool-calling-wiring's (both answer branches of
    # /api/chat), so it must come after both. Needs jarvis_speed.py copied
    # into the backend folder; without it nothing is timed and every
    # answer works exactly as before.
    'speed-record.patch'
    # "Train my voice". Its context lines are voice-503's output (the end of
    # the /api/voice/say branch) and appearance's (the "/api/appearance" line
    # in the models tuple right after it), which nothing later touches - so
    # it only has to come after those two; last is simplest. Needs
    # jarvis_voice_enroll.py copied in; without it the new route answers 503
    # "voice training is not installed on this PC".
    'voice-enroll.patch'
    # Its context is ollama-direct's `_completions_url(lane),` line inside
    # `_open`, so it must come after that one; nothing else touches `_open`.
    # A cloud lane then gets the newest question alone, never the
    # conversation the clients now send with it.
    'cloud-one-turn.patch'
    # --- task controls, notes, power (2026-09-23) ---------------------------
    # Pause/Resume/Stop, a note for what runs next, and a note on one approval
    # card. Its context lines are feedback's and memory-intake's output (the
    # end of the /api/feedback/mark block, the memory-route tuple) and
    # extraction-wiring's (_activity), so it goes after all of them. Needs
    # jarvis_task_control.py copied in; without it the routes answer 503.
    'task-control.patch'
    # Logseq/Joplin notes that are really filed. Its jarvis_hud.py context is
    # task-control's output (it sits right after those routes), and its
    # jarvis_gate.py context is ui-control-wiring's. Needs
    # jarvis_note_capture.py copied in; without it the route answers 503.
    'note-capture.patch'
    # Active / Quiet / Standby from either app. Its context is note-capture's
    # output (it sits right after that route). Needs jarvis_power_switch.py
    # copied in; without it the route answers 503.
    'power-mode.patch'
    # --- end task controls ---------------------------------------------------
    # How long each approval card has left (`expires_in` on /api/pending).
    # Its context is approval-notice's output in jarvis_gate.pending() (the
    # `d["notice"]` line); ui-control-wiring and note-capture only add lines
    # above it, so anywhere after approval-notice works - last is simplest.
    'approval-expiry.patch'
    # RETIRED 2026-11-26: `no-expiry-cards.patch`, `no-deadline-cards.patch` and
    # `show-card-timer.patch` used to sit here (positions 36-38). Their content
    # is now IN the published base (`jarvis-backend/jarvis_gate.py`), so
    # applying them to a file brought to that base would refuse - the 2026-10-28
    # request-bounding machinery and the 2026-10-30 card timer are base content,
    # not patch content. See
    # decisions.d/2026-11-26-the-base-gate-carries-the-request-bounding.md.
    # Refuses every spelling of "every network interface" ("0", "0x0", ...)
    # as the bind address. Its context is loopback-too's output (the
    # _loopback_companion function and its call in main()), so it goes
    # after that one; nothing else touches those lines.
    'bind-wildcard.patch'
    # Every local chat turn through jarvis_agent: streamed once, the right
    # Content-Type, keepalives while an approval card waits, thinking off,
    # plain error messages. Its context is tool-calling-wiring's and
    # speed-record's lines (the tool branch) and ollama-direct's (the 503
    # message), so it goes after all three; last is simplest. Needs the
    # jarvis_agent.py from the same commit - an older one has no
    # content_type(), and the patched code then falls back to the plain
    # relay exactly as before.
    'chat-stream.patch'
    # Smart Turn ("finished, or only paused?"): adds POST /api/voice/turn
    # right after voice-enroll's route, and its context is voice-enroll's
    # last lines, so it comes after that one; nothing else touches them.
    # Needs jarvis_turn.py copied in; without it the route answers 503.
    'voice-turn.patch'
    # One voice print per microphone: hands `?mic=phone|desktop` from
    # /api/voice/utterance to jarvis_speech.hear(). Its context is
    # voice-503's lines in that route, which nothing later touches. Passes
    # it only to a jarvis_speech.py that says TAKES_MIC.
    'voice-mic.patch'
    # The pairing token moves out of the plain file token-file.patch wrote,
    # into Windows Credential Manager (CLAUDE.md rule 3). Its context is
    # token-file's _resolve_token and banner, with loopback-too's and
    # bind-wildcard's lines around them, so it goes after all three; nothing
    # else touches those lines. Needs jarvis_token_store.py copied in; without
    # it the backend runs with no token (this PC only) and says so.
    'token-store.patch'
    # The second graphics card: GET and POST /api/second-card, the chat
    # turn's route header saying when the second card answered, the
    # learner's quiet wait, and the approval notice's words for
    # second_card_enable in jarvis_gate.py. Its context is power-mode's and
    # note-capture's route blocks, chat-stream's route-header lines,
    # extraction-wiring's learner loop, and note-capture's jarvis_gate.py
    # lines, so it goes after all of them; last is simplest. Needs
    # jarvis_second_card.py copied in; without it every hook does exactly
    # what it did before and the route answers 503.
    'second-card.patch'
    # The wiki builder: GET /api/wiki, GET and POST /api/wiki/ingest, and
    # the approval notice's words for wiki_update in jarvis_gate.py. Its
    # context is second-card's own GET and POST route blocks and its
    # jarvis_gate.py line, so it goes after second-card. Needs jarvis_wiki.py
    # copied in; without it the routes answer 503.
    'wiki.patch'
    # The big model (slow), run by colibri on this PC for background jobs:
    # GET and POST /api/big-model, GET /api/deep, POST /api/deep/ask, and
    # the approval notice's words for big_model_enable in jarvis_gate.py.
    # Its context is wiki's own GET and POST route blocks and its
    # jarvis_gate.py line, so it goes after wiki. Needs jarvis_big_model.py
    # copied in; without it the routes answer 503 and the wiki keeps using
    # the second card only.
    'big-model.patch'
    # Custom voices: GET /api/voice/voices and POST /api/voice/voices/create,
    # /active, /delete and /better, and the approval notice's words for
    # custom_voice and better_voice_enable in jarvis_gate.py. Its context is
    # big-model's own GET and POST route blocks and its jarvis_gate.py line,
    # so it goes after big-model. Needs jarvis_voices.py (and, for the better
    # voice, jarvis_f5_worker.py) copied in; without it the routes answer 503
    # and Atlas speaks in its built-in voice as before.
    'voices.patch'
    # Turning background learning ON raises an approval card (the owner's
    # decision, 2026-09-24); OFF stays immediate. One line of memory-pane's
    # /api/memory/learning route; its context is that route, so it goes after
    # memory-pane - last, like every new patch. Needs jarvis_learning_switch.py
    # copied in; without it the route answers 503 rather than switching on
    # with no card.
    'learning-asks.patch'
    # Interrupting Atlas by talking (?source=barge_in on /api/voice/utterance:
    # "stop or not", never transcribed), the app's own wait (?waited_ms=) for
    # the delay's numbers, and GET /api/voice/moment (the "One moment." clip).
    # Its context is voice-mic's lines in the utterance route and voices'
    # GET route, so it goes after both - last, like every new patch. Needs
    # jarvis_voice_flow.py copied in; without it barge_in answers "do not
    # stop" and the clip route answers 503.
    'voice-flow.patch'
    # Chat history kept on this PC, encrypted (the owner's decision,
    # 2026-09-24): /api/chat records each turn, the apps' bookkeeping fields
    # are taken off before any model sees them, and GET /api/history,
    # /api/history/conversation, POST /api/history/delete and
    # /api/history/settings are added, with the approval notice's words for
    # history_enable in jarvis_gate.py. Its context is voices' route blocks
    # and jarvis_gate.py line, chat-stream's and speed-record's /api/chat
    # lines and memory-intake's learner call - last, like every new patch.
    # Needs jarvis_chat_log.py copied in; without it the history routes
    # answer 503 and chat works as before, keeping nothing.
    'chat-history.patch'
    # Automatic learning (the owner's decision, 2026-09-24): a fact from the
    # owner's own words - typed, or said to this PC and checked very
    # strictly - is saved without a card when every check in
    # jarvis_auto_learn.py passes; everything else stays a card, with the
    # reason on it. Adds GET /api/memory/learning and /api/memory/auto and
    # POST /api/memory/learning/auto and /sensitive, jarvis_extract's
    # accept_auto() (the facts keep their proposal's source), the learner's
    # refusal of an Ollama cloud model, quote marks round the recalled facts,
    # and the approval notice's words for learning_auto_enable and
    # learning_sensitive_enable in jarvis_gate.py. Its context is
    # chat-history's lines (the learner call it moves after the history
    # record, both route blocks, _NO_CHAT_LOG and the gate line),
    # memory-intake's learner and propose(), memory-safety's _accept() and
    # memory-noise's recalled-facts block - last, like every new patch.
    # Needs jarvis_auto_learn.py copied in; without it every fact waits for
    # the owner's yes, as before, and the new routes answer 503.
    'auto-learn.patch'
    # "Erase the words" (the owner's decision, 2026-09-24): POST
    # /api/memory/erase wipes ONE fact's words for good and keeps its dates.
    # One route block, added right above memory-pane's forget/edit route; its
    # context is auto-learn's /api/memory/learning/auto block and that route
    # tuple, so it goes after auto-learn - last, like every new patch. The
    # work is in the shipped rebuilt\jarvis_memory.py (erase(),
    # handle_erase()); with an older copy the route answers 501.
    'memory-erase.patch'
    # A question about the past ("where did I live before?", "what did I
    # believe in June?") also gets the RETIRED facts that match, each
    # labelled "(no longer true since <date>)"; every other question gets
    # exactly the search it got before. One line of the chat turn's recall:
    # its context is memory-prefix's search call and memory-noise's
    # `created` lines, which nothing later touches - last, like every new
    # patch. Needs jarvis_past.py copied in; without it the old search runs.
    'past-recall.patch'
    # "Always keep in mind" (the owner's decision, 2026-09-24): a short list
    # of facts the owner pins, read with every local chat question, word for
    # word, first in the recalled-facts block; a pinned fact the search also
    # found is not repeated. Adds GET and POST /api/memory/profile. Its
    # context is auto-learn's /api/memory/auto and /learning/auto route
    # blocks, memory-erase's route line, past-recall's search lines and
    # auto-learn's recalled-facts lines, so it goes after past-recall - last,
    # like every new patch. The work is in the shipped
    # rebuilt\jarvis_memory.py (pin(), profile(), with_profile()); with an
    # older copy the routes answer 501 and chat recalls exactly as before.
    'memory-profile.patch'
    # Temporary chat and "Used in this answer" (the owner's decisions,
    # 2026-09-25): a request with "temporary": true recalls no facts (no
    # pinned list either), learns nothing (no "Remember:" either) and is not
    # kept in the chat history; X-Jarvis-Route says "temporary": true. Adds
    # GET /api/memory/used?ids=, the words of the facts an answer used. Its
    # context is memory-profile's GET route and search lines, past-recall's,
    # memory-prefix's placement, feedback's header lines and chat-history's
    # and auto-learn's record and learner lines - last, like every new
    # patch. The work is in the shipped rebuilt\jarvis_memory.py
    # (used_view) and jarvis_chat_log.py (TEMPORARY_CHAT); with older copies
    # the route answers 501 and a temporary chat is not recorded at all.
    'temporary-chat.patch'
    # Presets for any graphics cards (docs/HARDWARE-PROFILES.md): GET
    # /api/hardware (the cards, what runs now, three setups) and POST
    # /api/hardware/apply, /create (one approval card, models_create) and
    # /measure. Two route blocks, each right after second-card's - their
    # context is second-card's and wiki's blocks - and models_create's lines
    # in jarvis_gate.py after auto-learn's. Last, like every new patch.
    # Needs jarvis_hardware.py and jarvis_profiles.py copied in; without
    # them the routes answer 503.
    'hardware.patch'
    # The log scrubber (docs/EXTRACTION-RESEARCH-2026-09-23.md, Module 1):
    # right after HUD_TOKEN is resolved, jarvis_scrub.install(HUD_TOKEN)
    # takes passwords, keys and the pairing token out of everything the
    # backend prints or logs - backend.log - and the banner says so. Its
    # context is loopback-too's and bind-wildcard's lines; last, like every
    # new patch. Needs jarvis_scrub.py copied in; without it the log is
    # written as before and the banner line is not printed.
    'log-scrub.patch'
    # Timers, alarms, reminders and the to-do list, with ONE scheduler (the
    # owner's decisions, 2026-09-25): GET /api/schedule and POST
    # /api/schedule/add and /act, the scheduler started at boot, the fast
    # path in /api/chat that answers "set a timer for 10 minutes" WITHOUT
    # the model, and the approval notice's words for schedule_repeat in
    # jarvis_gate.py. Its context is hardware's route blocks and gate line,
    # chat-history's lines at the top of the answering part of /api/chat and
    # extraction-wiring's start-up banner - last, like every new patch. Needs
    # jarvis_schedule.py and jarvis_quick.py copied in; without them the
    # routes answer 503 and chat works exactly as before.
    'schedule.patch'
    # "Who is my sister?" - the entity layer (memory wave 3, 2026-09-25):
    # GET /api/memory/entities (the people and things facts are linked to,
    # for the desktop's "About <name>"), the "are these the same?" card
    # left out of /api/memory/pending unless asked for with ?merge_cards=1,
    # and jarvis_extract's propose_merge() / _accept_merge() - accepting that
    # card joins two entries and adds no fact. Its context is
    # temporary-chat's /api/memory/used route, memory-profile's GET line,
    # and feedback's pending filter and _accept() lines, so it goes after
    # temporary-chat - last, like every new patch. The work is in the
    # shipped rebuilt\jarvis_memory.py (the entity layer; recall uses it
    # through jarvis_past.py); with an older copy the route answers 501.
    'memory-entities.patch'
    # The morning briefing and the back-off for offers (2026-09-25): GET
    # /api/briefing and POST /api/briefing/now, "not now" on the
    # overnight-tidy card as a real answer (quiet for 1 day, then 7, then
    # 30), the conversation clock and a briefing's calendar read in
    # /api/chat, and the approval notice's words for schedule_repeat. Its
    # context is schedule's route blocks, its /api/chat block and its gate
    # line, and learning-asks' sleep_time lines - last, like every new
    # patch. Needs jarvis_briefing.py and jarvis_backoff.py copied in;
    # without them the routes answer 503 and chat works exactly as before.
    'briefing.patch'
    # Web search with a choice of six providers (the owner's decisions of
    # 2026-09-25; DeepSeek added as an opt-in sixth, 2026-10-23): GET /api/search and POST /api/search/settings and /test,
    # and the approval notice's words for web_search (one search's card)
    # and stop_asking_before_every_web_search in jarvis_gate.py. Its context is hardware's
    # and schedule's route blocks and gate lines, so it goes after both.
    # Needs jarvis_search.py copied in; without it the routes answer 503 and
    # the model is never offered web_search's settings.
    'web-search.patch'
    # "What Atlas can reach" (the Muse audit, 2026-09-25): GET /api/reach,
    # the list both apps show, written by jarvis_reach.py from the PC's own
    # settings. Its context is the end of web-search's GET /api/search block
    # and schedule's GET /api/schedule line, so it goes after web-search.
    # Needs jarvis_reach.py copied in; without it the route answers 503.
    'reach.patch'
    # The approval gap, step 1 (docs/APPROVAL-GAP-DESIGN.md, the owner's
    # decision of 2026-09-25): POST /api/approve asks Windows Hello itself
    # for a risky card approved from this PC, and the gate believes no
    # "approved" that this running backend did not stamp. Its context is
    # gate-outcome's approved branches in jarvis_gate.py and log-scrub's
    # banner line in jarvis_hud.py, so it goes after both. Needs
    # jarvis_owner_check.py copied in; without it EVERY approval is refused
    # (the gate fails closed), and the start-up banner says so.
    'owner-check.patch'
    # Sending email, one approval card per email (the owner's decision of
    # 2026-09-25, after the Muse audit): GET /api/email/sending (whether it
    # is set up - the Settings line in both apps), and in jarvis_gate.py the
    # notice's words for send_email, send_email in _TOOL_ACTIONS, and "no
    # memory rule from a no" (each email is its own card). Its context is
    # web-search's GET route block and _NO_RULE_FROM_DENIAL / _RISK lines, and
    # note-capture's _TOOL_ACTIONS lines, so it goes after web-search - last,
    # like every new patch. Needs jarvis_email_send.py copied in; without it
    # the route answers 503 and the send_email tool says it is unavailable.
    'email-send.patch'
    # How Atlas words things - warm and brief (the default) or plain (the
    # owner's decision of 2026-09-25): GET and POST /api/manner, no card
    # either way. Its context is web-search's GET and POST route blocks, so
    # it goes after web-search - last, like every new patch. Needs
    # jarvis_manner.py copied in; without it the routes answer 503 and
    # answers are worded as before.
    'manner.patch'
    # "Stop everything" (the owner's decision of 2026-09-25): POST
    # /api/stop_all halts a running task, the tools of the answer being
    # written, and anything registered with jarvis_stop_all; it never
    # approves or starts anything. Its context is owner-check's banner
    # lines, so it goes after it. Needs jarvis_stop_all.py copied in;
    # without it the route is not there and the banner says so.
    'stop-all.patch'
    # Focus sessions (the owner's decision of 2026-09-25): GET /api/focus,
    # /api/focus/diag and /api/focus/callout (this PC only), POST
    # /api/focus/start and /api/focus/act. Its context is manner's GET block
    # and power-mode's POST block, so it goes after both. Needs
    # jarvis_focus.py copied in; without it the routes answer 503.
    'focus.patch'
    # Per-model thinking levels (2026-10-01, Section 5.5): GET and POST
    # /api/thinking, no approval card either way. It goes AFTER focus.patch:
    # its first hunk's trailing context is focus's own
    # `if path in ("/api/focus", ...)` block, which does not exist in the file
    # until focus.patch has inserted it. Applying it first makes `git apply`
    # fail on that hunk (no fuzz, no --3way), which stops the WHOLE run with
    # "N patch(es) will not apply" and leaves the backend unchanged. Needs
    # jarvis_thinking.py copied in.
    'thinking.patch'
    # "What asks first" (the owner's decisions of 2026-09-26, after the
    # approvals audit): GET /api/asks_first (every action and whether it
    # asks, from this PC's own settings), POST /api/asks_first/tier (stricter
    # at once from either app; looser only from this PC, one card plus
    # Windows Hello, and only for a short safe list) and POST
    # /api/asks_first/lights ("Lights, plugs and fans without a card"), and in
    # jarvis_gate.py the words for loosen_what_asks_first and schedule_repeat
    # (plain repeats no longer have a card). Its context is focus's GET and
    # POST blocks and briefing's and email-send's jarvis_gate.py lines, so it
    # goes after focus - last, like every new patch. Needs
    # jarvis_asks_first.py copied in; without it the routes answer 503 and
    # every change in the home still asks.
    'asks-first.patch'
    # "Folders Atlas may look in" (the owner's decisions of 2026-09-26:
    # asking about PDFs and Word files, and bringing in a Notion export):
    # GET /api/folders, POST /api/folders/add (this PC only, one approval
    # card), /remove (at once) and /import (a Notion export, this PC only),
    # wrapped round the server's handler at start-up like stop-all. Its
    # context is stop-all's banner lines, so it goes after it - last, like
    # every new patch. Needs jarvis_documents.py copied in; without it the
    # banner says so and the routes are not there.
    'documents.patch'
    # The crisis help line's ONE cosmetic flag (the owner's decision of
    # 2026-09-27): route_header["wellbeing"] = "crisis", so both apps can
    # draw a calm panel instead of an ordinary chat bubble. The safety
    # behaviour itself - no tools on a crisis turn, the note to the model,
    # the help message appended or sent alone on failure, never learned -
    # is complete without this patch, in jarvis_agent.py and
    # jarvis_intake.py below, which this script always copies in. UNLIKE
    # every other patch here, this one was written with no real
    # jarvis_hud.py to check it against (see backend/README.md's own
    # section, "The crisis help line", for exactly what that means and
    # why); if the rehearsal above says it will not apply, that almost
    # certainly means this file has moved since it was written - send the
    # reason back rather than editing it by hand.
    'wellbeing.patch'
    # Games and role-play run in a temporary chat automatically (the
    # owner's decision, 2026-09-27, CLAUDE.md / Q19): a game or made-up
    # scenario, once started by the owner's own words, is put through
    # _temporary_chat() too, so it recalls no facts, is never kept and is
    # never learned from - the same as a manually-started temporary chat.
    # Its context is temporary-chat's _temporary_chat() function and the
    # two lines in the chat turn's `finally` block that check
    # body.get("temporary") directly, so it goes after temporary-chat -
    # last, like every new patch. The detection itself is in the shipped
    # jarvis_intake.py (game_or_roleplay()); without that module, or on any
    # error, nothing is detected and chat works exactly as before.
    'games-temporary.patch'
    # Smartwatch notifications (the owner's decision, 2026-09-25;
    # reconfirmed 2026-09-27, Q17): GET and POST /api/notifications/watch -
    # off by default (every notification stays on the phone), ON is one
    # approval card (watch_notifications_enable), OFF is instant. Wrapped
    # round the server's handler at start-up like folders. Its context is
    # documents's banner lines, so it goes after it - last, like every new
    # patch. Needs jarvis_watch_notify.py copied in; without it the banner
    # says so and the route is not there.
    'watch-notifications.patch'
    # Email drafts (the owner's decision, 2026-09-27, "a card every time,
    # showing the full draft"): GET /api/email/drafting (the Settings line,
    # same shape as email-send's), and in jarvis_gate.py the words for
    # draft_email, draft_email in _TOOL_ACTIONS, and "a no proposes no
    # memory rule" for it - all right beside send_email's own lines. Its
    # jarvis_hud.py context is web-search's route block (the same one
    # email-send.patch built on); its jarvis_gate.py context is
    # email-send.patch's three blocks, so it goes after email-send - last,
    # like every new patch. Needs jarvis_email_draft.py copied in; without
    # it, or on any error, the route says so.
    'draft-email.patch'
    # "Things you can say" (already approved as feasibility I116; the
    # ease-of-use audit's do-first table, row 4, 2026-09-27): GET
    # /api/sayable - the fixed list of real sentences Atlas answers
    # without the model, read by the empty Atlas bar/Home screen, the
    # walkthrough and Help in both apps. Fixed text, not a setting, so no
    # approval card either way, the same shape as reach.patch and
    # manner.patch. Its context is draft-email's own new route block, so it
    # goes after it - last, like every new patch. Needs jarvis_sayable.py
    # copied in; without it, or on any error, the route says so.
    'sayable.patch'
    # Offering a reading tool to the AI model at all, from the PC (the
    # owner's answer, 2026-09-27): POST /api/asks_first/tools - a DIFFERENT
    # thing from asks-first.patch's /api/asks_first/tier (whether a tool is
    # offered at all, [tools].enabled, never whether it asks first). Its
    # jarvis_hud.py context is asks-first.patch's own tier/lights route
    # block, so it goes after asks-first.patch; its jarvis_gate.py context
    # is asks-first.patch's two blocks too. Needs jarvis_asks_first.py -
    # already needed by asks-first.patch, so nothing new to copy in.
    'tools-enable.patch'
    # Backups (the owner's decision, 2026-09-27): GET /api/backup and
    # /api/backup/list, POST /api/backup/folder ("Back up into this folder?",
    # one approval card, change_own_config - jarvis_documents.check_folder's
    # own refusal list), /api/backup/now (this PC only, no card),
    # /api/backup/restore/preview and /api/backup/restore (this PC only, ONE
    # approval card that always needs Windows Hello - a new jarvis_gate.py
    # _RISK entry and jarvis_owner_check.PC_ONLY_ACTIONS). Its jarvis_hud.py
    # context is watch-notifications.patch's own install block, and its
    # jarvis_gate.py context is tools-enable.patch's two blocks, so it goes
    # after both - last, like every new patch. Needs jarvis_backup.py copied
    # in; without it, or on any error, the routes say so.
    'backup.patch'
    # Music and video control on this PC (the owner's decision, 2026-09-27,
    # feasibility I91: "no card, only from the owner's own words"): GET
    # /api/media ("what's playing") and POST /api/media/control - never a
    # card, never jarvis_gate, for either route; the fast path itself is in
    # the shipped jarvis_quick.py, not this patch. Its jarvis_hud.py context
    # is backup.patch's own install block (merged in after it, 2026-09-27),
    # so it goes after it - last, like every new patch. Needs
    # jarvis_media.py copied in; without it, or on any error, the banner
    # says so and the routes answer 503.
    'media.patch'
    # News headlines in the morning briefing (the owner's decision,
    # 2026-09-27, feasibility I49: "one card per address the owner adds,
    # read-only, never follows links elsewhere, never acts on what it
    # reads"): GET /api/news, POST /api/news/add (ONE approval card, from
    # either app) and /api/news/remove (at once). Its context is media's
    # own banner block, so it goes after it - last, like every new patch.
    # Needs jarvis_news.py copied in; without it, or on any error, the
    # banner says so and the routes answer 503.
    'news.patch'
    # "Between us" (the owner's decision, 2026-09-27): GET and POST
    # /api/memory/shared - tag or untag ONE fact as a shared joke or
    # nickname (meta.kind = "shared"), the owner's own tap only, no approval
    # card, the same shape as memory-profile.patch. Its jarvis_hud.py
    # context is the route-dispatch chain right after /api/memory/status
    # (original line ~1964) - a different part of the file from the
    # startup install() block every backup/media/news-shaped patch touches,
    # so its place in this list is only about order, not about finding its
    # own anchor text. The work is in the shipped
    # rebuilt\jarvis_memory.py (shared(), is_shared(), shared_facts(),
    # without_shared_in_plain(), with_profile()'s new `manner` argument);
    # with an older copy the routes answer 501 and nothing is filtered.
    'memory-shared.patch'
    # "Data health in the preflight" (feasibility I97, docs/FEASIBILITY-AUDIT-
    # 2026-09-26.md: "Small, read-only" / "WARN, never fix"): GET
    # /api/data-health, read by --preflight's own "Is Atlas's own data
    # healthy?" check. Its jarvis_hud.py context is the route-dispatch chain
    # near /api/reach (original line ~1626), a completely different part of
    # the file from every patch above it in this list (they all touch the
    # startup install() block) - so its place in this list is only about
    # order, not about finding its own anchor text. Needs
    # jarvis_data_health.py copied in; without it the route answers 503.
    'data-health.patch'
    # "Check for tool updates" (the owner's request, made directly): GET
    # /api/tool_updates (the report, read-only) and POST
    # /api/tool_updates/check (ONE approval card, ever - then never again;
    # it never installs or changes a file itself). Its jarvis_hud.py
    # context is news.patch's own install block, so it goes after it -
    # last, like every new patch. memory-shared.patch and
    # data-health.patch, above it in this list, both touch a different,
    # unrelated part of the file (the route-dispatch chain, not this
    # startup install() block), so neither changes what this patch's own
    # hunk actually finds. Needs jarvis_tool_updates.py copied in, and the two files step 3b
    # below copies (requirements.lock, rust-crates.lock); without any of
    # the three, or on any error, the banner says so and the routes answer
    # 503 or say plainly what could not be read.
    'tool-updates.patch'
    # "Where this came from" and the quote check (feasibility I42/I132,
    # docs/CUTTING-EDGE-2026-09-26-round3-knowledge.md detail 1): GET
    # /api/chat/sources?turn_id=<id> - each reading tool's own result this
    # turn, by reference (a note's ref, a wiki page's path, a web result's
    # url, a file's path), plus which quoted phrases in the answer were not
    # found in any of them. Two hunks: its startup install() block, whose
    # context is tool-updates.patch's own (so it goes after it, like every
    # new patch); and its jarvis_hud.py hunk right after chat-history.patch's
    # `_history["turn"] = _turn` line (nothing later in this list touches
    # `_turn`), where `route_header["turn_id"]` - set before this loop ever
    # ran, since the header goes out before jarvis_agent even starts - is
    # already in scope. Needs jarvis_sources.py copied in; without it, or on
    # any error, the banner says so and the route answers 503, and nothing
    # about an ordinary chat turn changes.
    'answer-sources.patch'
    # Noticing a conversation could use the bigger model (CLAUDE.md
    # 2026-09-27's "Both, with a setting" answer): one small hunk, right
    # after feedback.patch's own POST /api/feedback/mark block (so it goes
    # after it, like every new patch), passing an optional
    # `conversation_id` on to jarvis_second_card.py's per-conversation
    # correction count. jarvis_agent.py and jarvis_second_card.py carry the
    # rest of this feature as ordinary code, needing no patch (they are
    # whole shipped modules, copied in like every other one in this list).
    'second-card-suggest.patch'
    # The Atlas rules stay first on a turn with no tools enabled, too: one
    # hunk in the relay's _open(), right after chat-history.patch's
    # _chat_client_fields_off lines (so it goes after it, like every new
    # patch), calling jarvis_agent.keep_rules_first() - the same call the
    # tool loop already makes - for the local model only. Needs nothing new
    # copied in: jarvis_agent.py is already in this list.
    'rules-first-relay.patch'
    # The owner's yes for one question, to the cloud lane
    # jarvis_router.choose() already offers but never uses on its own
    # (docs/ARCHITECTURE.md "Cloud / API keys", "the owner chose 'ask each
    # time'"). One line added to the ALREADY-EXISTING choose() call this
    # repository had never patched before 2026-09-27 - real, verified
    # against the owner's own file by hand, not a stand-in, because no
    # earlier patch's hunk touches this call at all (see the patch's own
    # comment for why that matters). Every privacy gate above it in
    # choose() still runs first and in the same order; this can only ever
    # turn an "offer" into an "escalate" for a question that had already
    # cleared every other gate on its own.
    'cloud-say-yes.patch'
    # "Goals with one card per step" (the owner's "build it now",
    # 2026-09-27, after the Atlas evaluation; design:
    # docs/creativity-2026-09-25/future.md idea 3). One try/except block,
    # append-only, right after answer-sources.patch's own new route block -
    # jarvis_goals.py is a brand-new whole module, so this adds a route the
    # same way news.patch and tool-updates.patch each did. Never batches an
    # approval: every acting step still gets its own separate card through
    # ordinary chat tool use, exactly as today - this is NOT the "plan
    # card" (docs/FEASIBILITY-AUDIT-2026-09-26.md I61) still gated behind
    # the multi-step safety tests; see jarvis_goals.py's own docstring for
    # why the two are different and why this one was never waiting on that.
    'goals.patch'
    # "One card, several steps" (feasibility I61, "the plan card"; the
    # owner's own words, 2026-09-28). Two small hunks against jarvis_gate.py
    # only: a risk entry for run_plan and a tier line for propose_plan/
    # run_plan, both append-only next to their own kind's existing entries
    # (control_computer's own risk line; draft_email's own tier line).
    # jarvis_plan.py itself is SWITCHED OFF until tools/tool_eval's real
    # results clear the bar - see that module's own docstring - so this
    # patch alone changes nothing the model can reach yet; it only teaches
    # the gate the two new action names for when it is turned on.
    'plan-gate.patch'
    # Reading phone notifications (the owner's decision, 2026-09-26; built
    # 2026-09-28, CLAUDE.md): GET and POST /api/notifications/phone - OFF by
    # default (Atlas never reads a phone notification), ON is one approval
    # card (phone_notifications_read), OFF is instant. Three hunks: its
    # jarvis_gate.py "acts only on tier ask" line (context is backup.patch's
    # own restore_backup line, so it goes after it) and its jarvis_gate.py
    # _RISK entry (context is plan-gate.patch's own run_plan entry, so it
    # goes after it); and its jarvis_hud.py install() block (context is
    # goals.patch's own block, so it goes after it - last, like every new
    # patch touching that block). Needs jarvis_phone_notifications.py copied
    # in; without it, or on any error, the banner says so and the route is
    # not there. Everything else (which apps, the one-time-code redaction,
    # never SMS, the allow list) lives entirely on the phone
    # (jarvis-client/), proved by that app's own tests - this patch and its
    # module never see a notification's text.
    'phone-notifications.patch'
    # The Brain upgrades (the owner's choice, 2026-09-28; docs/JARVIS-API.md
    # section 71): GET /api/history/search ("search what was said in old
    # chats" - each kept turn opened in memory for that one search, no
    # index, nothing written) and GET /api/memory/fact-history ("history of
    # this fact" - an erased version never with its words). Reads for the
    # apps only; nothing here reaches the AI model. Its jarvis_hud.py
    # context was answer-sources.patch's own install block; since GitHub's
    # main was merged with the research branch (2026-09-28) it is
    # forget-range.patch's install block, the last of that branch's chain
    # (projects -> chatbot-routes -> live -> forget-range), so it goes after
    # it. second-card-suggest.patch touches a different part of the file
    # (the POST route chain). Needs jarvis_brain_reads.py copied in; without it the banner
    # says so and the two routes are simply not there (404).
    'brain-reads.patch'
    # Warm-up with words, after a learning pass (speed fix, 2026-09-28): one
    # hunk in the learner thread's _loop, whose lines are extraction-
    # wiring.patch's own (nothing after it in this list touches them), so
    # it goes last, like every new patch. After each pass that asked a
    # model it calls jarvis_agent.warm_after_learning(), which re-reads the
    # start every question shares only on a one-card PC and never while a
    # question is being answered. Needs nothing new copied in: jarvis_agent.py
    # is already in this list; without it, nothing changes.
    'warm-prefix.patch'
    # "Photo to reminder" (the owner's choice, 2026-09-28; docs/JARVIS-API.md
    # section 83): POST /api/photo/scan reads the words in a picture with
    # Windows' own text recognition (jarvis_ocr.py), finds a date and time
    # with jarvis_quick.py's own parser, and PROPOSES a reminder - it sets
    # nothing up; the owner's tap adds it through /api/schedule/add. Its
    # jarvis_hud.py context is brain-reads.patch's own install block, so it
    # goes after it - last, like every new patch; warm-prefix.patch, above,
    # touches the learner thread, not these lines. Needs
    # jarvis_photo_remind.py copied in; without it the banner says so and the
    # route is simply not there (404).
    'photo-reminder.patch'
    # "Bring in chats from ChatGPT, Claude or Gemini" (the owner's choice,
    # 2026-09-28; docs/JARVIS-API.md section 85): GET /api/memory/import_chats
    # and POST /api/memory/import_chats/start (this PC only, no card - it
    # only PROPOSES; every fact waits for the owner's yes) and /cancel. Its
    # jarvis_hud.py context is photo-reminder.patch's own install block, so
    # it goes after it - last, like every new patch. Needs
    # jarvis_history_import.py and import_history.py copied in; without them
    # the banner says so and the routes are simply not there (404).
    'history-import.patch'
    # Projects, build steps 1 and 2 (the owner's decision of 2026-09-28,
    # docs/PROJECTS-DESIGN.md): GET and POST /api/projects and its
    # benchmarks. One hunk, the startup install() block; its context is
    # answer-sources.patch's own install block (second-card-suggest.patch,
    # just above, touches a different part of the file), so it goes after
    # both - last, like every new patch. Needs jarvis_projects.py copied
    # in; without it, or on any error, the banner says so and the routes
    # are not there. goals.patch (continuation branch) anchors on the SAME
    # lines: whichever of the two lands second is re-anchored on the
    # other's block when that branch merges.
    'projects.patch'
    # Talking to an AI chatbot for the owner (jarvis_chatbot.py and its
    # Gemini adapter, jarvis_chatbot_gemini.py, both shipped whole): the
    # gate's _RISK line for `chatbot_session` (it leaves this PC and cannot
    # be taken back, so its approval is a risky one), and its line in the
    # "a no is not a standing rule" list. Two hunks in jarvis_gate.py, whose
    # context is backup.patch's own lines (so it goes after it, like every
    # new patch). No route yet: the feature is still not reachable from
    # either app.
    'chatbot.patch'
    # "Talk to a chatbot for me" (the owner's decisions of 2026-09-27 and
    # 2026-09-28; docs/CHATBOT-DRIVER-DESIGN.md, JARVIS-API section 87): GET
    # /api/chatbot/status, POST /api/chatbot/start (ONE approval card per
    # conversation; nothing is sent before a person's yes), /api/chatbot/stop
    # (never a card) and /api/chatbot/limits (a NEW card). Its jarvis_hud.py
    # context is projects.patch's own install block (which itself follows
    # answer-sources.patch's), so it goes after it - last, like every new
    # patch. Needs jarvis_chatbot.py and jarvis_chatbot_routes.py copied in;
    # without them, or on any error, the banner says so and the routes are
    # simply not there.
    'chatbot-routes.patch'
    # Atlas Live (the owner's decision and answers of 2026-09-28;
    # docs/LIVE-DESIGN.md, JARVIS-API section 63): GET and POST
    # /api/voice/live - start, stop, extend and resume a Live conversation
    # (no card: the owner's own act). Its jarvis_hud.py context is
    # chatbot-routes.patch's own install block, so it goes after it - last,
    # like every new patch. Needs jarvis_live.py copied in; without it, or
    # on any error, the banner says so and the route is simply not there.
    'live.patch'
    # "Forget a time frame" (the owner's decision of 2026-09-28; JARVIS-API
    # section 64): GET /api/memory/forget_range and /preview, POST
    # /api/memory/forget_range (ONE approval card listing every fact and
    # chat; nothing changes before a person approves) and /undo (10
    # minutes, no card). Three hunks: two in jarvis_gate.py, whose context
    # is chatbot.patch's own lines (the "a no is not a standing rule" list
    # and the risk table), and the startup install() block in jarvis_hud.py,
    # whose context is live.patch's own block - so it goes after both, last,
    # like every new patch. Needs jarvis_forget_range.py copied in; without
    # it, or on any error, the banner says so and the routes are simply not
    # there.
    'forget-range.patch'
    # The sun, the moon and the weather behind the animal faces (the owner's
    # decisions of 2026-09-28): GET /api/sky and POST /api/sky. Its
    # jarvis_hud.py context is answer-sources.patch's own startup install()
    # block (second-card-suggest.patch, just above, touches a different part
    # of the file), so it goes last, like every new patch. Needs jarvis_sky.py
    # and jarvis_sky_places.py copied in; without them, or on any error, the
    # banner says so and the route answers 503 - the faces are drawn as before.
    'sky.patch'
    # Animal options (the owner's decisions of 2026-09-28): GET /api/animal
    # and POST /api/animal - "Keep the animal still" and the animal's
    # behaviour switches, shared by both apps, at once and with no card - and
    # the same values in GET /api/appearance as "animal". Two hunks: one in
    # appearance.patch's _appearance_view, one right after sky.patch's own
    # startup install() block (so it goes after it, like every new patch).
    # Needs jarvis_animal.py copied in; without it, or on any error, the
    # banner says so, the route answers 503 and the faces are drawn as before.
    'animal.patch'
    # "Chat with customer support for me" (the owner's decisions of
    # 2026-09-28; JARVIS-API section 65): the gate's _RISK lines for
    # `support_chat` (ONE card per support chat, listing every detail
    # Atlas may give) and `support_offer` (ONE card per offer; nothing is
    # accepted without it) - both leave this PC and cannot be taken back,
    # so their approvals are risky ones - and their lines in the "a no is
    # not a standing rule" list. Two hunks in jarvis_gate.py whose context
    # is forget-range.patch's own lines, so it goes after it - last, like
    # every new patch, but before devices.patch, which must stay the very last
    # (its hunk in jarvis_hud.py has to come before every install() block, and
    # backend/test_devices.py checks it is last); devices.patch's gate hunks
    # are at other lines. No route of its own: chatbot-routes.patch already
    # installs jarvis_chatbot_routes.py, which reaches jarvis_support.py.
    'support-chat.patch'
    # Pairing a phone by QR code, with a key per device (the owner's
    # decisions of 2026-09-24 and 2026-09-28; docs/PAIRING-DESIGN.md phase 1,
    # docs/JARVIS-API.md section 90). Three hunks: two in jarvis_gate.py - the
    # two new cards (pair_device, unretire_shared_key) join the "a no is not
    # a standing rule" list right after its opening line (gate-outcome.patch's
    # own lines), and their _RISK lines go after phone-notifications.patch's
    # own entry - and ONE block in jarvis_hud.py, right after
    # `_refuse_every_interface(bind)` and BEFORE owner-check.patch's block,
    # because every module's install() keeps the _token_ok it is handed: the
    # device-key check must replace it before the first of them. It goes last
    # in this list because its context is other patches' lines; its block
    # still lands before theirs in the file. Needs jarvis_devices.py copied
    # in; without it, or on any error, nothing is replaced - only the shared
    # key works, exactly as before - and the banner says so.
    'devices.patch'
    # An app inside an Atlas project (the owner's decisions of 2026-09-28 and
    # 2026-09-29; docs/APPS-IN-PROJECTS-DESIGN.md, docs/JARVIS-API.md section
    # 92): an app's tasks, a task's whole change, and ONE risky approval card
    # (app_merge_change) before a change is added to the app; a change is
    # pasted in on the PC only. Three hunks: the startup install() block in
    # jarvis_hud.py, right after projects.patch's own block (and before
    # chatbot-routes.patch's, whose first lines are its context); and two in
    # jarvis_gate.py - the "a no is not a standing rule" list, after
    # forget-range.patch's own last line, and the _RISK entry, after
    # devices.patch's register_approval_key line. So it goes after
    # projects.patch, chatbot-routes.patch, forget-range.patch and
    # devices.patch - last, like every new patch. Needs jarvis_apps.py (and
    # jarvis_app_workspace.py, jarvis_projects.py) copied in; without it, or
    # on any error, the banner says so and the app routes are simply not
    # there.
    'apps-in-projects.patch'
    # "Inbox tidy by voice" (the owner's decision of 2026-09-28; JARVIS-API
    # section 95): archive, star, mark as read or move to Trash a checked list
    # of emails, ONE approval card listing every one, 10 minutes to Undo.
    # Four hunks: in jarvis_gate.py the new action joins the "a no is not a
    # standing rule" list (right after support-chat.patch's own last line),
    # gets its _RISK line (after support-chat.patch's last entry - an
    # outbound one: it changes the owner's mailbox on the provider's server,
    # so its approval is a risky one) and its _TOOL_ACTIONS line (after
    # draft-email.patch's); in jarvis_hud.py ONE install block after
    # sky.patch's (GET /api/email/tidy and POST /api/email/tidy/undo). Its
    # context is other patches' lines, so it goes after them - last, like
    # every new patch (after devices.patch and apps-in-projects.patch, whose
    # own hunks use the same gate lists as context and must see them before
    # this one adds its lines). Needs jarvis_inbox_tidy.py copied in; without it, or on any error,
    # the banner says so and the routes are simply not there.
    'inbox-tidy.patch'
    # "Look at this" and "Watch with me" (the owner's decision of 2026-09-28;
    # docs/SCREEN-DESIGN.md, JARVIS-API sections 62 and 96): GET/POST
    # /api/screen and /api/screen/never-look. Three hunks in jarvis_hud.py:
    # the startup install() block (context: inbox-tidy.patch's own block, the
    # last one before `_loopback_companion`, so it goes after it - last, like
    # every new patch), a small `_screen_turn` helper (context:
    # games-temporary.patch's own lines), and `has_screen=` in the router
    # call, so a turn carrying the owner's screen never leaves this PC
    # (context: cloud-say-yes.patch's own lines). The message field `screen`
    # comes off before the model in temporary-chat.patch's own list. Needs
    # jarvis_screen.py and jarvis_screen_win.py copied in; without them, or
    # on any error, the banner says so and the routes are simply not there.
    'screen.patch'
    # Picture mode for "Look at this" and "Watch with me" on a PC with one
    # graphics card (the owner's decision of 2026-09-29; JARVIS-API section
    # 96.1): ONE card to turn it on (screen_picture_enable, tier ask). Two
    # hunks in jarvis_gate.py, both right after inbox-tidy.patch's own last
    # lines (the "acts only on tier ask" list and the _RISK table), so it goes
    # after everything else - last, like every new patch. Needs
    # jarvis_screen_picture.py copied in; the routes are answered by
    # jarvis_screen.py, which screen.patch already installs.
    'screen-picture.patch'
    # The headless browser, Obscura (the owner's decision of 2026-09-29;
    # JARVIS-API section 97): ONE card to turn it on (obscura_enable, tier
    # ask) and GET/POST /api/browser/engine. Three hunks: in jarvis_gate.py the
    # new action joins the "a no is not a standing rule" list and gets its
    # _RISK line - both right after screen-picture.patch's own last lines, so
    # it goes after it - and in jarvis_hud.py ONE install block right after
    # screen.patch's own, the last one before `_loopback_companion` (last,
    # like every new patch). Needs jarvis_browser_engine.py and
    # jarvis_obscura.py copied in; without them, or on any error, the banner
    # says so and the route is simply not there - the visible browser is
    # unchanged.
    'browser-engine.patch'
    # "Fill in the form, show me, then send it" (the owner's decision of
    # 2026-09-30; docs/FORM-REVIEW-DESIGN.md): a browser plan's last click may
    # be marked final; Atlas stops before it and raises a SECOND card
    # (browser_form_submit, tier ask, a risky approval) with the site, every
    # word typed and a picture of the page, and GET /api/form-review/picture
    # serves that picture while the card waits. Three hunks: in jarvis_gate.py
    # the new action joins the "acts only on tier ask" list and gets its _RISK
    # line - both right after browser-engine.patch's own last lines - and in
    # jarvis_hud.py ONE install block right after browser-engine's, the last
    # before `_loopback_companion`. So it goes last. Needs
    # jarvis_form_review.py copied in; without it the banner says so and the
    # plan card still says its last step waits for a second card that cannot
    # be raised - so nothing is sent.
    'form-review.patch'
    # The web search on/off switch (the settings audit of 2026-09-30): turning
    # web search back ON after the owner switched it off is ONE card
    # (web_search_enable, tier ask); turning it off is instant. Two gate hunks
    # only - the new action joins the "a no is not a standing rule" list and
    # gets its _RISK line - both right after browser-engine.patch's own last
    # lines, so it goes after it (last, like every new patch). It touches no
    # route: POST /api/search/settings already exists (web-search.patch) and
    # jarvis_search.py answers the new {"enabled": ...} body.
    'web-search-switch.patch'
    # "Quiz me on a text" (the owner's decision of 2026-09-30; docs/STUDY-FROM-TEXT-DESIGN.md,
    # JARVIS-API section 98): POST /api/quiz and GET /api/quiz/<id>, .../answer, .../finish,
    # .../stop. ONE hunk in jarvis_hud.py, an install block right after form-review.patch's
    # own (the last one before `_loopback_companion`), so it goes last, like every new patch.
    # No card: the owner's own pasted words, the local model only, kept in memory only. Needs
    # jarvis_quiz.py copied in; without it, or on any error, the banner says so and the routes
    # are simply not there.
    'quiz.patch'
    # "Review decks" (the owner's decision of 2026-09-30; docs/QUIZ-DECKS-DESIGN.md, JARVIS-API section
    # 102): GET/POST /api/decks, /api/decks/<id>/act|cards, /api/decks/settings, GET /api/review and
    # POST /api/review/reveal|rate|more, and the function the quiz calls to keep chosen questions in a
    # deck. ONE hunk in jarvis_hud.py, an install block right after quiz.patch's own, so it goes after
    # it. No card: the owner's own tap saves the owner's own words, sealed in study.db under a key of
    # their own. Needs jarvis_decks.py copied in (and the py-fsrs package from requirements.txt);
    # without it, or on any error, the banner says so and the routes are simply not there.
    'decks.patch'
    # "Spending summaries" (the owner's decision of 2026-09-30; docs/FINANCE-DESIGN.md part A, JARVIS-API
    # section 100): GET /api/spending, GET/POST /api/spending/profile, POST /api/spending/profile/delete,
    # /categories and /suggest (this PC only) and GET /api/chat/table?id=<id>. ONE hunk in jarvis_hud.py,
    # an install block right after decks.patch's own (the last one before `_loopback_companion`), so it goes
    # last, like every new patch. No card and no gate line: the my_spending tool is decided under file_read's
    # action, and it reads a file in a folder the owner already listed. Needs jarvis_spending.py and
    # jarvis_money_parse.py copied in; without them, or on any error, the banner says so and the routes are
    # simply not there.
    'spending.patch'
    # "Retirement what-if" (the owner's decision of 2026-09-30; docs/FINANCE-DESIGN.md part B, JARVIS-API
    # section 103): GET /api/retirement/defaults and POST /api/retirement/run. ONE hunk in jarvis_hud.py, an
    # install block right after spending.patch's own, so it goes after it. A pure calculation on numbers the
    # owner typed: no file, no network, nothing stored, no card and no gate line. Needs jarvis_retirement.py
    # (and jarvis_money_parse.py) copied in; without them, or on any error, the banner says so and the routes
    # are simply not there.
    'retirement.patch'
    # "Activity heatmap and balance chart" (the owner's decision of 2026-09-30; docs/GOALS-PROGRESS-DESIGN.md
    # part C, JARVIS-API section 105): GET /api/progress/activity and GET/POST /api/progress/balance. ONE hunk
    # in jarvis_hud.py, an install block right after retirement.patch's own, so it goes after it. It only reads
    # the owner's ticked steps and logged numbers; the owner's choice of chart areas is a display setting (no
    # card, no gate line). Not a model tool. Needs jarvis_progress.py (and jarvis_projects.py, jarvis_goals.py)
    # copied in; without them, or on any error, the banner says so and the routes are simply not there.
    'progress.patch'
    # "Topic controls" (the owner's decision of 2026-09-30; docs/TOPIC-CONTROLS-DESIGN.md, JARVIS-API section
    # 107): GET/POST /api/topics, /api/topics/mode|file|settings, GET /api/topics/preview|review|hidden, the
    # owner's memory lists with the topic filter applied, and the count `topics_left_out` in the chat route's
    # header. THREE hunks: in jarvis_gate.py the new action `topic_loosen` joins the "acts only on tier ask"
    # set and gets its _RISK line (both right after browser-engine.patch's own last lines, so it goes after it);
    # in jarvis_hud.py ONE install block right after progress.patch's own (the last one before
    # `_loopback_companion`) and ONE line after auto-learn.patch's `injected_sensitive` line. Needs
    # jarvis_topics.py copied in, and the rebuilt jarvis_memory.py (its tables and the search filter); without
    # them, or on any error, the banner says so and the routes are simply not there - and with every topic on
    # "Learn and use" nothing about learning or answers changes at all.
    'topics.patch'
    # "Referee suggestions" and "Study helper" (the owner's decisions of 2026-09-30; JARVIS-API section 108;
    # two more switches on the second graphics card, both built OFF until the card is installed and
    # measured). THREE hunks: in jarvis_gate.py the new action `referee_tick` joins the "acts only on tier ask"
    # set and gets its _RISK line (both right after topics.patch's own last lines, so it goes after it); in
    # jarvis_hud.py ONE block right after topics.patch's own (the last one before `_loopback_companion`) that
    # installs the quiet hourly "This looks done - tick it?" look and hands the quiz its model call, so the
    # quiz uses the second card while "Study helper" is on. It adds no route and no tool. Needs jarvis_referee.py
    # copied in (and the rebuilt jarvis-framework.toml's `referee_tick = "ask"` line); without it, or on any
    # error, the banner says so and both switches simply do nothing.
    'referee.patch'
    # "Suggest tags overnight" (the owner's decision of 2026-09-30; docs/OVERNIGHT-TAGS-DESIGN.md, JARVIS-API
    # section 104): once a night the LOCAL model may suggest a tag for a few untagged chats, each one a card,
    # filed only on a tap. THREE hunks: in jarvis_gate.py the two actions `chat_tags_suggest_on` and
    # `chat_tag_suggest` join the "acts only on tier ask" set and get their _RISK lines (both right after
    # referee.patch's own, so it goes after it); in jarvis_hud.py ONE block right after referee.patch's
    # own (the last one before `_loopback_companion`) that keeps the quiet hourly look in step with the
    # switch. It adds no tool; the two routes are in chat-history.patch. Needs jarvis_tag_suggest.py copied
    # in (and the rebuilt jarvis-framework.toml's two `ask` lines); without it, or on any error, the banner
    # says so and the switch simply does nothing.
    'tag-suggest.patch'
    # "Quiz me on a YouTube video" (the owner's decision of 2026-09-30; docs/STUDY-FROM-TEXT-DESIGN.md
    # section 5 and 14, JARVIS-API section 112): ONE card per YouTube link, then the video's CAPTION TEXT
    # only is fetched and quizzed on as outside text. It breaks YouTube's terms and may be blocked; the card
    # says so. TWO files: in jarvis_gate.py the new action `youtube_captions_read` joins the "acts only on
    # tier ask" set and gets its _RISK line (both right after tag-suggest.patch's own, so it goes after it);
    # in jarvis_hud.py ONE install block after tag-suggest.patch's own (the last one before
    # `_loopback_companion`). Needs jarvis_youtube.py copied in, the youtube-transcript-api package from
    # requirements.txt, and the rebuilt jarvis-framework.toml's `youtube_captions_read = "ask"` line; without
    # them, or on any error, the banner says so and the routes are simply not there.
    'youtube.patch'
    # "Grade this better" on a quiz (the owner's decision of 2026-09-30; docs/STUDY-FROM-TEXT-DESIGN.md
    # section 7 and 15, JARVIS-API section 113): ONE card per request that lists exactly what would leave the
    # PC (the quiz's questions, the owner's answers and the passages), then that one message goes to the
    # cheapest cloud service the chatbot driver has set up (a saved key AND a monthly limit). Never for a
    # quiz that looks private or had a crisis answer. TWO files: in jarvis_gate.py the new action
    # `quiz_cloud_grade` joins the "acts only on tier ask" set and gets its _RISK line (both right after
    # youtube.patch's own, so it goes after it); in jarvis_hud.py ONE install block after youtube.patch's
    # own (the last one before `_loopback_companion`). Needs jarvis_quiz_cloud.py copied in, chatbot.patch's
    # jarvis_chatbot_api.py, and the rebuilt jarvis-framework.toml's `quiz_cloud_grade = "ask"` line; without
    # them, or on any error, the banner says so and the routes are simply not there.
    'quiz-cloud.patch'
    # "Chatbot money limits" - the INSTALL BLOCK half (the owner's approval of
    # 2026-10-06; docs/ACCOUNT-KEYS-DESIGN.md decisions 1 and 3, JARVIS-API
    # section 87.4.1). ONE block in jarvis_hud.py, wrapped round Handler right
    # after quiz-cloud.patch's own, before anything listens.
    #
    # This is a SEPARATE PATCH from chatbot-limits.patch below, and that is
    # load-bearing rather than tidiness: the two halves need different positions
    # in this list. This hunk's context is quiz-cloud.patch's own printed lines,
    # so it must run straight after quiz-cloud; put later, the tutorials.patch
    # and readpage.patch blocks land between its anchor and that context, so it
    # is materialised at the END of the file instead - which duplicates the
    # `_loopback_companion(bind, HUD_PORT, Handler)` line it uses as trailing
    # context (test_installed_stand_in.py, test_bind_wildcard.py,
    # test_loopback_too.py). The gate half must run after readpage.patch, for
    # its own reason. One patch cannot sit in two places, so there are two.
    #
    # Needs jarvis_chatbot_limits.py copied in (it is in SHIPPED below) and
    # chatbot.patch's jarvis_chatbot_api.py; without them, or on any error, the
    # banner says so and the route is simply not there.
    'chatbot-limits-hud.patch'
    # The gate renamed an action on its way out (2026-10-03). For the 58
    # _TOOL_ACTIONS entries whose value is a TIER literal ("calculator": "auto"),
    # action_for_tool() returned f"tool:{name}" as the action name. That string
    # is what goes to the checker, into the audit log, and onto the "What can
    # Atlas reach" page (jarvis_reach.action_of) - and no config file, page or
    # suite has ever used it. Three suites expected "calculator" and got
    # "tool:calculator". It now returns the bare name.
    #
    # The entry is still REGISTERED in _SYNTH_TIERS under that bare name: a
    # tier literal is not a key of [autonomy.tiers], so _tiers()'s
    # tiers.get(action, UNKNOWN_TIER) would otherwise resolve "calculator" to
    # "ask" instead of "auto". That registration is load-bearing and stays.
    #
    # One hunk, in action_for_tool, which no other patch touches - so it can go
    # last, like every new patch, with no ordering constraint.
    'gate-action-name.patch'
    # "Tutorials and the FAQ" (the owner's request of 2026-10-05; docs/TUTORIALS-DESIGN.md,
    # JARVIS-API section 114): GET /api/tutorials, POST /api/tutorials/progress and GET
    # /api/faq. ONE hunk in jarvis_hud.py, an install block at the END of the
    # chain before `_loopback_companion` - right after chatbot-limits-hud.patch's
    # own block, which is what its context names. (It said "right after
    # retirement.patch's own" until 2026-10-09 and that had been wrong since
    # 2026-10-04, when the patch was rebuilt onto quiz-cloud; the note was left
    # behind and the anchor drifted again with it. The anchor it names now is
    # the one it is written against, and that is worth keeping true: it is how
    # the next person sees which earlier patch this one's context belongs to.)
    # One catalogue and the owner's reading progress, kept on the
    # PC and shared by both apps: it writes its own one JSON file in the config folder,
    # raises no card and calls nothing out. Needs jarvis_tutorials.py copied in (it is in
    # SHIPPED below); without it, or on any error, the banner says so and the routes are
    # simply not there.
    'tutorials.patch'
    # "Read this page out loud" (the owner's request of 2026-10-05; JARVIS-API section 115):
    # ONE approval card per address the owner hands over, raised BEFORE any fetch, then ONE
    # plain GET of that one page and its words read out as outside text. THREE hunks in
    # jarvis_gate.py: the action name in _NO_RULE_FROM_DENIAL, its own risk row, and its
    # _TOOL_ACTIONS line (2026-10-06 - without the third, action_for_tool() fell through to
    # "unclassified_tool" and the card the owner was shown was never the one this tool
    # raises). The first two hunks' context is quiz-cloud.patch's own added lines, so it goes
    # after quiz-cloud; the third sits right after inbox-tidy.patch's own _TOOL_ACTIONS line.
    # It needs jarvis_readpage.py and jarvis_agent.py copied in (both are in SHIPPED below);
    # without them the tool is simply not offered to the model and the gate row is never used.
    'readpage.patch'
    # "Chatbot money limits" - the GATE half (the owner's approval of
    # 2026-10-06; docs/ACCOUNT-KEYS-DESIGN.md decisions 1 and 3, JARVIS-API
    # section 87.4.1). Raising a limit is a loosening, so it raises ONE
    # approval card (`raise_api_limit`) plus Windows Hello on the PC, and is
    # refused from any other device. Lowering one, removing one, correcting a
    # price and resetting one tighten or correct, so they need no card - the
    # reason there are TWO action names, since the owner-check attaches Windows
    # Hello to the action and not to the direction. TWO hunks in jarvis_gate.py:
    # the names join the "acts only on tier ask" set and get their _RISK lines.
    # Each of the two goes at the END of its list, right after readpage.patch's
    # own last entry there (`read_web_page`), which is where readpage.patch and
    # quiz-cloud.patch each put theirs. Both hunks first named the entry that was
    # last when this patch was written - `quiz_cloud_grade` in the set,
    # `youtube_captions_read` in _RISK - and neither was last any more, so
    # `_stack.py` could not match them and materialised a pre-image at the end of
    # the file instead: that re-emitted the context lines and gave
    # `youtube_captions_read` a second _RISK row, of which only the last is ever
    # read (test_gate_risk_words.py's duplicate check is what caught it). Both
    # hunks now apply to real context - `_stack.py`'s RATCHET for jarvis_gate.py
    # came down from 25 to 23 with the fix.
    #
    # It sits HERE, after readpage.patch, and that position is load-bearing:
    # written straight after quiz-cloud.patch it stopped readpage.patch applying
    # at all, because readpage's own jarvis_gate.py hunks anchor on the same two
    # lists these two names join. test_readpage.py and
    # test_installed_stand_in.py are what prove the order is right. The install
    # block half is chatbot-limits-hud.patch above, which must stay where it is.
    #
    # Needs jarvis_chatbot_limits.py copied in (it is in SHIPPED below) and
    # chatbot.patch's jarvis_chatbot_api.py; without them, or on any error, the
    # banner says so and the route is simply not there.
    'chatbot-limits.patch'
    # The ADDRESSES of the owner's accounts (the owner's decision of 2026-10-06,
    # CLAUDE.md: "anything needing a key or a sign-in should be settable in the
    # Atlas app itself, desktop only, stored under rule 3"): GET and POST
    # /api/accounts/addresses - the mail server, its port and mailbox, the
    # sending server, its port and how the email is encrypted, the Home
    # Assistant address and the calendar's CalDAV address. TWO hunks in
    # jarvis_hud.py, each sitting on a line web-search.patch wrote (its own GET
    # block's 503 return, and its POST block's own return), so it goes after
    # web-search.patch and touches nothing any later patch rewrites. It carries
    # ADDRESSES ONLY: POST refuses every name but the eight, so no route here
    # can put a key, a password, a token or the private calendar link in a
    # plain-text file (rule 3). Needs jarvis_accounts.py copied in (it is in
    # SHIPPED below); without it the routes answer 503 and carry on.
    'accounts.patch'
    # The gate's risk table held draft_email TWICE: the owner's own original
    # line ("a draft is not a sent message", rated local) and draft-email.patch's
    # row ("saves the draft ... to your own Drafts folder", rated outbound -
    # which is right, because saving a draft goes to the mail server). Python
    # keeps the LAST of two equal keys, so outbound won today; but only by luck
    # of ordering, and the natural cleanup - deleting the later line - would
    # have made an email draft swipe-approvable with nobody noticing, because
    # the two had already collapsed into one key in the file. This removes the
    # stale original line, so there is one row, the right one, on any reading.
    # Tested by test_gate_risk_rows.py; the apply itself is proven by this
    # script's dry run, as for every patch here.
    'gate-risk-rows.patch'
    # --- The job list (2026-10-08, JARVIS-API section 118) ---
    # tasks.patch: GET /api/tasks (counted only - ids, tool names, states and step
    # counts, never the text of a note) plus POST /api/tasks/act (pause, resume,
    # cancel, retry) and POST /api/tasks/input (answer a question a job stopped on).
    # Two hunks in jarvis_hud.py whose context is task-control.patch's own added
    # lines, so it goes after task-control. It needs jarvis_tasks.py copied in (in
    # SHIPPED below); without it both routes answer 503 and nothing enqueues a job.
    # No gate hunk: this module approves nothing, and the rehearsal in
    # test_tasks.py asserts that no steering route reaches the gate at all.
    'tasks.patch'
    # This one MUST stay last but for the patches written after it:
    # test_screen_attach.py asserts that, because its wrapper reads the request
    # body once and every later patch would be applied behind its back.
    # retrieve-count.patch (2026-10-08) is the one written after it, and it is
    # safe there: it adds `_retrieve_counts()` and the `count=1` branch of the
    # /api/retrieve handler, and touches the screen route not at all.
    # The interruption budget the Brain shows (2026-10-08): ONE route in
    # jarvis_hud.py, POST /api/attention/settings, whose context is the
    # attention routes already there (/api/attention/mute and /unmute), so it
    # only has to come after attention.patch - and it touches nothing
    # screen-attach.patch also touches, so it goes just before that one, like
    # every new patch. It is three lines: the rule that lowering the budget is
    # immediate and RAISING it needs one approval card lives in
    # jarvis_arbiter.py (a module this repository ships whole), not here.
    'attention-settings.patch'
    # The limits and frequencies the owner can change (2026-10-08): ONE route in
    # jarvis_hud.py, POST /api/limits/settings, right after the interruption
    # budget's own route, so it only has to come after attention-settings.patch -
    # and it touches nothing screen-attach.patch touches, so it goes just before
    # that one too. The whole table and the card a loosening needs live in
    # jarvis_limits.py (a module this repository ships whole), so every limit
    # after this one is a line in that table and no patch at all.
    'limits-settings.patch'
    # The limits' READ route (2026-10-08): GET /api/limits, which answers the
    # seven limits with the owner's words for each one, so a screen can show
    # what the numbers are before changing one. It joins the HUD's read-only
    # route set (the one that refuses cross-origin and bad-token requests) and
    # changes nothing on its own - the write is still /api/limits/settings. It
    # goes right after limits-settings.patch, whose table it reads.
    'limits-read.patch'
    # "Look at this" can hand the owner the CLEANED picture of the look, for the
    # question box (the owner's decision of 2026-10-07;
    # .dsh-scratch/SCREEN-ATTACH-DESIGN.md): ONE install block in jarvis_hud.py,
    # whose context is tutorials.patch's own block (the last one before
    # `_loopback_companion`), so it goes last, like every new patch. Its wrapper
    # takes over POST /api/screen so the request body is read once, and hands
    # every other verb to jarvis_screen.handle_post - so it MUST come after
    # screen.patch, whose route it wraps. Needs jarvis_screen_attach.py copied
    # in; without it, or on any error, the banner says so and a look is exactly
    # what it was before (the words only, no picture).
    # prompt-coach.patch (2026-10-08, JARVIS-API section 120): "Coach this" and
    # the switch that turns it on. Two hunks in jarvis_hud.py - one GET route
    # and one POST block - anchored on routes that predate it. It goes BEFORE
    # screen-attach.patch, which must stay last (test_screen_attach.py asserts
    # it), and it touches jarvis_gate.py not at all: it approves nothing.
    'prompt-coach.patch'
    # More Docker integration, slice 1's missing half (the owner's request of
    # 2026-10-09; docs/DOCKER-INTEGRATION-DESIGN.md sections 3, 4 and 7a): the
    # containers on Atlas's OWN list (today SearXNG, the default web-search
    # provider) get their two routes. ONE install block in jarvis_hud.py -
    # `jarvis_docker.install(Handler, ...)` - wiring GET /api/docker/containers
    # (the list) and POST /api/docker/service (start or stop one) into the
    # server, which is what makes jarvis_docker.py reachable at all. A start is
    # ONE approval card (docker_service_start, tier ask) and a stop goes through
    # the same gate; the module itself refuses a start unless the pinned image is
    # ALREADY on this PC, so nothing here ever pulls, and it refuses a container
    # that is not ours, one that publishes beyond loopback and one that is
    # privileged. Its context is chatbot-limits-hud.patch's own block and
    # tutorials.patch's first two lines, so it goes BEFORE screen-attach.patch,
    # which must stay last (test_screen_attach.py asserts it): a block inserted
    # between tutorials' block and the socket comment would break that patch's
    # anchor. Needs jarvis_docker.py copied in; without it, or on any error, the
    # banner says "docker NOT ON" and neither route is there.
    'docker.patch'
    'screen-attach.patch'
    # The count-only retrieval trace (the owner's decision of 2026-10-08,
    # "Just the number"; docs/RETRIEVE-PORT-BRIEF.md, option B; JARVIS-API
    # section 120): `count=1` on GET /api/retrieve answers with four keys and
    # no words at all - how many were recalled, how many were near misses -
    # so the phone can show "3 recalled - 2 near" without ever being sent a
    # saved fact, a document or a Logseq page. Two hunks in jarvis_hud.py:
    # `_retrieve_counts()` beside retrieve(), and the handler's own
    # `count=1` branch. Nothing else in the file changes, and the desktop's
    # trace is untouched (no `count` on its own request). No new module.
    'retrieve-count.patch'
    # How long "Solve it here" stays on offer (the owner's OWN decision of
    # 2026-10-08, his words: "make this a setting for both options with 1 as
    # the default"; backend/jarvis_handoff_mode.py; docs/CAPTCHA-HANDOFF-DESIGN.md
    # section 5; JARVIS-API section 87.8). TWO hunks in jarvis_gate.py ONLY -
    # the new action joins the "acts only on tier ask" list and gets its _RISK
    # line, both right after the last patch that wrote those two tables, so it
    # goes last, like every new patch - and NO jarvis_hud.py hunk at all: the
    # route is answered by jarvis_chatbot_routes.py, which
    # chatbot-routes.patch already installs. Needs jarvis_handoff_mode.py
    # copied in; without it, or on any error, the route answers 503 in plain
    # words and the hand-off keeps stopping early - the safe direction. The
    # hand-off's own picture and input routes are untouched, and the desktop
    # still names none of them (tests/handoff.mjs).
    'handoff-mode.patch'
    # What a captcha does about the browser window it is blocking (the owner's
    # OWN decision of 2026-10-09, his words: "1 by default with the option for 2
    # in the settings of Atlas"; backend/jarvis_handoff_front.py). TWO hunks in
    # jarvis_gate.py ONLY - the new action joins the "acts only on tier ask" list
    # and gets its _RISK line, both right after the last patch that wrote those
    # two tables, so it goes last, like every new patch - and NO jarvis_hud.py
    # hunk at all: the route is answered by jarvis_chatbot_routes.py, which
    # chatbot-routes.patch already installs. Needs jarvis_handoff_front.py copied
    # in; without it, or on any error, the route answers 503 in plain words and
    # the window is left exactly where it is - the safe direction. The hand-off's
    # own picture and input routes are untouched, and the desktop still names
    # none of them (tests/handoff.mjs and tests/handoff-front.mjs).
    'handoff-front.patch'
    # The last two actions with no row in the gate's own tables (2026-10-09;
    # ported onto current main 2026-10-13 as a rescue). `raise_a_limit`
    # (jarvis_limits.py) and `raise_attention_budget` (jarvis_arbiter.py) each
    # had their own [autonomy.tiers] line and no row in `_NO_RULE_FROM_DENIAL`
    # or `_RISK`, so risk_for() fell back to _UNKNOWN_RISK: the card called each
    # one unclassified, irreversible and outbound. All three are untrue - each
    # sends nothing anywhere (both put "leaves_this_pc": False on their own
    # card) and each writes ONE number into the owner's own settings file. It is
    # ONE patch, not a hunk added to limits-settings.patch and
    # attention-settings.patch, because those two own one ROUTE each in
    # jarvis_hud.py; and because the rows cannot go at the END of either table -
    # handoff-mode.patch's and handoff-front.patch's own rows end `_RISK` in
    # this stack, so a patch anchored there would land in a different place here
    # than in the published base.
    #
    # WHERE IT SITS, and why it is not simply appended last. Three constraints,
    # and every one of them was measured rather than reasoned about - the first
    # two attempts at placing this patch were wrong, each in a different way:
    #
    #   * AFTER quiz-cloud.patch - its `_RISK` hunk anchors on that patch's own
    #     `quiz_cloud_grade` row and the comment above it.
    #   * AFTER readpage.patch - its `_NO_RULE_FROM_DENIAL` hunk has
    #     `read_web_page` as TRAILING context, and readpage.patch writes that
    #     row. Placed after quiz-cloud.patch but BEFORE readpage.patch, both
    #     hunks still apply to the owner's real file, but in this repository's
    #     whole-stack stand-in (backend/_stack.py) `read_web_page` is not there
    #     yet: the hunk is materialised at the END of the file and `_RISK` ends
    #     up holding `quiz_cloud_grade` TWICE - dead code, which
    #     test_gate_risk_words.py caught.
    #   * AFTER handoff-front.patch - handoff-mode.patch's own
    #     `_NO_RULE_FROM_DENIAL` hunk anchors on that same `quiz_cloud_grade`
    #     row. Placing this patch BEFORE the handoff pair pushes handoff-mode's
    #     context out of reach, so its hunk is materialised at the end of the
    #     file too, past `_NO_RULE_FROM_DENIAL`'s closing brace - and then
    #     `handoff_keep_offering` and `handoff_bring_to_front` are not in the
    #     set at all, which test_gate_denial_rule.py caught.
    #
    #   * AND BEFORE gate-touches.patch. Both patches write jarvis_gate.py, and
    #     test_gate_touches.py checks that gate-touches.patch is the LAST such
    #     patch in this list.
    #
    # Here - between the handoff pair and the money-limits gate half - both
    # hunks apply to real context, this patch materialises nothing, and no
    # earlier patch's hunk is disturbed.
    'gate-raise-rows.patch'
    # The work setups (the owner asked, 2026-10-10): five combinations of
    # local models, each chosen for a kind of work - building an Android app,
    # admin and paperwork, long conversations and big documents, quick
    # everyday use, and a coding specialist - each explaining in plain words
    # what it is for, what it costs and what it is honestly worse at, before
    # the owner starts. Atlas offers the matching one when the owner talks
    # about work they want to do. Needs jarvis_work.py copied in; without it
    # the two routes answer 503 in plain words and nothing else changes.
    #
    # It OFFERS and it REMEMBERS, and that is all: choosing a setup changes no
    # model and no setting, and every switch or download is still the existing
    # /api/models/switch and /api/models/install card, tier "ask". No new gate
    # action, no new tier, and no route of its own that could start a model.
    # It sits after hardware.patch because it adds its routes beside that
    # patch's, and after second-card-suggest.patch because the POST block it
    # appends to is the one that patch last rewrote.
    'work.patch'
    # --- the owner's uncensored opt-ins, BOTH halves -------------------------
    # jarvis_optin_models.py, the owner's OWN decision of 2026-10-10 (Decision
    # 5): (a) one clearly-labelled opt-in for fiction and role-play, never the
    # everyday assistant and never a default, and (b) the abliterated models
    # already on disk offered as opt-in choices with no new download. TWO hunks
    # in jarvis_gate.py - each switch's action joins the "acts only on tier
    # ask" list and gets its _RISK line, both right after handoff-front.patch's
    # own last entry in those two tables, so it goes after that patch - and ONE
    # hunk in jarvis_hud.py, whose context is screen-attach.patch's own last
    # printed line, calling jarvis_optin_models.install().
    #
    # It sits HERE, immediately BEFORE plugin-loader.patch, and that position
    # is load-bearing in both directions: plugin-loader.patch must stay the
    # LAST entry in this list (the repository's own rule for the loader -
    # everything after it must be a drop-in folder, never another core patch,
    # and tools/check_plugins.py fails if it is not last), so a new CORE patch
    # goes in front of it and the loader's own hunk is re-anchored onto this
    # block's last two printed lines. That re-anchor is exactly what
    # tools/check_plugins.py derives and checks.
    #
    # Why it is a patch and not a drop-in folder: it needs a line in the core
    # it does not own - the gate's tier tables, where "turning it on raises an
    # approval card" is actually expressed. Its two [autonomy.tiers] lines are
    # in backend/rebuilt/jarvis-framework.toml, which this script merges into
    # the owner's own file ONLY when the line is missing, so a value they set
    # themselves is never overwritten.
    #
    # Nothing here leaves the PC. Nothing is downloaded: the import names a
    # local .gguf PATH through the EXISTING models_create route, and the module
    # itself refuses to offer - or to import anything into - a model store that
    # is not on this PC (rule 1). OFF, for either switch, is instant and needs
    # no card, and the everyday assistant is never changed by either one.
    'uncensored-optins.patch'
    # --- drop-in modules (feat/plug-and-play-modules) ------------------------
    # Last, like every new patch, and its context is uncensored-optins.patch's
    # own last two printed lines - the last install block before
    # `_loopback_companion` (it was screen-attach.patch's printed lines until
    # that block landed in front of it, in the same change). It adds ONE more
    # block of the same shape, calling jarvis_plugins.install(), which loads
    # every folder in jarvis_plugins\ beside jarvis_hud.py and calls that
    # folder's module's own install(). Nothing else about the core changes, and
    # nothing about the 18 features it can carry changes: each still ships its
    # own module and each module still wraps the Handler itself.
    #
    # This patch is applied ONCE, and it is the only core change the whole
    # plug-in system needs. After it, adding or removing one of those features
    # is a folder - scripts\add-plugin.ps1 and remove-plugin.ps1 - and never
    # another patch. plugins/registry.json says which features those are, and
    # for every other patch in this list, in plain words, what it does that
    # stops it being one (a gate entry, a route in the core, an edit to a line
    # the core already has).
    #
    # It cannot be applied on its own: its context is the output of the stack
    # above it, so it needs that stack, which is what this script rehearses
    # and enforces. If your tree differs, the dry run stops and nothing at all
    # is changed - the safe failure this script already has. A tree that
    # differs on purpose can skip the patch and paste the four lines by hand;
    # plugins/loader/README.md prints them.
    # --- updates in chat (2026-10-26, update-in-chat.patch) -------------------
    # "Is there an update?", "what changed in the update?" and "update Atlas"
    # (the owner's request; docs/JARVIS-API.md section 158). The two questions
    # are answered from the same release manifest the app's own updater reads,
    # and starting one raises ONE card (`desktop_update`, tier "ask", PC only
    # with Windows Hello in jarvis_owner_check.PC_ONLY_ACTIONS) that the desktop
    # shell's own update.rs then runs - nothing is downloaded before the yes.
    # ONE hunk in jarvis_gate.py: the action joins the "a no is not a standing
    # rule" set, at the END of the list, right after uncensored-optins.patch's
    # own last entry, which is where every patch that adds an entry puts it (see
    # the note on chatbot-limits.patch above). So it goes after
    # uncensored-optins.patch and BEFORE gate-touches.patch, which
    # backend/test_gate_touches.py requires to be the last patch writing
    # jarvis_gate.py. No route, no new module and no settings line: the module
    # (jarvis_quick.py) and the action's [autonomy.tiers] line are shipped whole
    # in this repository, so this patch only puts the action's name in the
    # gate's own table, where a "no" on that one card stops proposing a rule.
    'update-in-chat.patch'
    # gate-touches.patch (2026-10-10). THE GATE READ THE CARD, NOT THE ACTION.
    # Its first rule - the one above the tier table, that stops anything
    # rewriting the policy or the gate itself - searched the whole PROMPT it
    # was handed for its own _PROTECTED file names. For a card raised by a
    # route, that prompt IS the card's own text, so a card that merely
    # DESCRIBED jarvis-framework.toml or jarvis_hud.py was refused at tier
    # "never" before any card existed: no card, no Windows Hello, nobody
    # asked, for anybody, ever. The owner's own log holds 45 of them
    # (2026-10-03 .. 2026-10-10) - enable_reading_tool 21,
    # loosen_what_asks_first 21, restore_backup 3 - and three features had
    # never once worked. It now reads what the action TOUCHES: the
    # parameters it was handed, and the model's own tool call (the JSON
    # object inside the prompt). Card prose is not a target. Widened
    # 2026-10-11: _gate_prompt cuts the model's arguments at 1500
    # characters for its audit-log line, and a JSON object cut in half does
    # not parse, so that argument block used to be dropped entirely - a tool
    # action whose target was the gate's own file came back as an ordinary
    # "ask" card. The project's tool-call prompt shapes are now matched end
    # to end and their raw argument text is read as it stands; anchored at
    # both ends, so a card's own words still never reach the rule. ONE hunk
    # pair, in jarvis_gate.py alone; see backend/README.md's own section.
    'gate-touches.patch'
    # --- approval cards read short (the owner's request of 2026-10-09) -------
    # "for approval cards, there should be a more simple summary, with an
    # explain more button that expands the approval card total word length and
    # explains the details more. and approval card preferences such as this
    # should be changeable in the settings"
    #
    # ONE more install block of the same shape as animal.patch's, calling
    # jarvis_card_summary.install() - GET/POST /api/card-prefs, the "Start
    # short" or "Always show everything" choice, kept in card-prefs.json beside
    # appearance.json and animal.json so both apps read the one setting.
    # Nothing else in the core changes: the words the summary is built from are
    # jarvis_card_words.py's (shipped whole, no patch), the two extra keys on a
    # card's notice are approval-notice.patch's, and both are already in the
    # stack above. Cosmetic, so it is at once with no card, either way.
    #
    # Its ONE hunk is that block, straight after animal.patch's own block in
    # jarvis_hud.py's install chain - it removes no line and touches
    # jarvis_gate.py not at all. It sits here, after gate-touches.patch and
    # before picture-card.patch, and so before plugin-loader.patch, which MUST
    # stay last of all (see backend/test_gate_touches.py).
    'card-prefs.patch'
    # "Which card draws the pictures" (the owner's decision of 2026-10-10; docs/PICTURE-CARDS-DESIGN.md,
    # JARVIS-API section 124): GET and POST /api/picture-card. ONE hunk in jarvis_hud.py, an install block
    # on the OWNER's own lines just before the main socket is built, NOT inside the chain of install
    # blocks above it. That chain ends at the owner's `# Before the main socket` line and every block in
    # it anchors on the block the patch before wrote, so a block inserted in the middle of the chain
    # leaves the next patch's hunk without its context. This one was first written between progress.patch
    # and topics.patch, on progress.patch's block with topics.patch's OWN banner as its trailing context -
    # a patch that runs AFTER it - so it applied to the finished file and not to the file as it stands at
    # its own turn (measured 2026-10-11: the stack's walk had to invent its pre-image, 51 hunks against a
    # pin of 50, and this script's own strip-and-re-apply rehearsal would have refused the whole run with
    # "will not apply"). It sits immediately before plugin-loader.patch, which MUST be last of all (see
    # backend/test_gate_touches.py), as well as after devices.patch.
    # The three ways of running a picture-maker
    # beside the everyday chat (pictures on the 12 GB card with the chat stepping aside; on the 12 GB card
    # with the chat moved to the 8 GB card; small pictures on the 8 GB card with the chat untouched), each
    # its own switch, ALL OFF until the owner turns one on. It draws nothing (asking for a picture is
    # jarvis_pictures.py's route, section 129), starts nothing (D:\Jarvis\ImageGen\Start-Pictures.ps1 does
    # that, reading these settings) and needs no gate line and no card: it only chooses a card for a local
    # program and unloads/reloads the owner's own chat. Needs jarvis_picture_card.py copied in; without it,
    # or on any error, the banner says so and the routes are simply not there.
    'picture-card.patch'
    # The 30B coder: both cards, with Atlas paused (2026-10-11). It only ADDS two
    # new route blocks to jarvis_hud.py - a GET and a POST on /api/big-coder -
    # anchored on handler lines no other patch here writes, so its position is
    # order-independent; it sits here, before plugin-loader.patch, because that one
    # must stay last of all (test_gate_touches.py). It touches no gate list, adds
    # no tier row and no _RISK row, and wires no startup call.
    'big-coder.patch'
    # "Ask for a picture, and keep it" (the owner's decision of 2026-09-27:
    # "12 GB card: longer conversations with picture understanding first, and
    # making pictures too (swapped in when asked, since both cannot sit on the
    # card at once)"; docs/JARVIS-API.md section 129).
    #
    # It sits immediately BEFORE plugin-loader.patch, which must stay LAST OF
    # ALL (test_gate_touches.py, test_uncensored_optins.py): every core patch
    # goes above the loader, and only drop-in folders come after it. Its own
    # context is the install block progress.patch wrote, so it needs the whole
    # stack above it. It adds ONE more block of the same shape, calling
    # jarvis_pictures.install(), and touches no other line of jarvis_hud.py. It
    # cannot be applied on its own, and the dry run rehearses that before
    # anything is changed.
    #
    # No gate file is touched, on purpose: a picture is a new file in a folder
    # on this PC, drawn by a program on this PC, so making one needs no
    # approval card (the same shape as a timer or a note). Sending a picture
    # anywhere would be a new named way out of the PC, and no route here does.
    'pictures.patch'
    # "Start the local model" (the owner's decision of 2026-10-13, after both
    # of his Ollama lanes were dead for about five hours and PR #409 made the
    # apps say so but do nothing about it): GET /api/model-lanes and
    # POST /api/model-lanes/start. It runs HIS OWN Windows logon task, looked
    # up on this PC by the stable half of its name, and then watches the
    # lane's own /api/tags until it answers - "starting" is never reported as
    # "up", and a lane that does not come up leaves the warning standing.
    # One lane, the one Atlas talks to (OLLAMA_URL's port), never both.
    #
    # It is no longer the ONLY patch above plugin-loader.patch: the merge of
    # 2026-10-16 kept initiative-payload.patch (2026-10-15) as well, and the
    # older entry stays first - the same rule the rest of this stack follows.
    # The order the loader itself requires is unchanged: every core patch goes
    # above the loader, and only drop-in folders come after it
    # (tools/check_plugins.py checks both halves of that). Its own context is
    # the install block pictures.patch wrote, and plugin-loader.patch's hunk
    # still anchors on THIS block's last two lines - that is a fact about the
    # TEXT, not about the list, so a core patch may sit after this one. It
    # adds ONE block of the same shape, calling jarvis_model_lanes.install(),
    # and touches no other line of jarvis_hud.py. It cannot be applied on its
    # own.
    #
    # No gate file is touched, on purpose: it starts the same task the owner's
    # own logon already runs unattended, with no card and no question, so a
    # card here would only be stricter than the thing it duplicates (see
    # jarvis_model_lanes.py's "PERMISSION" section, and docs/ARCHITECTURE.md
    # section 3).
    'model-lanes.patch'
    # The two payload mismatches on /api/initiative - the half that needs the
    # ROUTE's own body changed (2026-10-15). The phone's "Findings" note reads
    # a `checks` count out of that body (jarvis-client BrainScreen.kt:2503-2509,
    # top-level or under "status"), and the route never sent one, so it said
    # "no background checks have been built" whether the engine had a check
    # registered or none. ONE hunk in jarvis_hud.py, on the route's own return
    # line, and no other line: it adds `"checks": len(_ENGINE.watchers) if
    # _ENGINE else 0` beside the `available` and `items` that route already
    # sends. The other half of the same pair is in rebuilt/jarvis_initiative.py
    # (drain() mirrors level/check/message flat onto each row), which is
    # $SHIPPED, so that half needs no patch.
    #
    # WHY A PATCH AT ALL: jarvis_hud.py is NOT in $SHIPPED - it is one of the
    # files this stack delivers - so an edit to the copy in the repository
    # (jarvis-backend/jarvis_hud.py, the published base) would never reach the
    # owner's install.
    #
    # Its context is the /api/initiative route block, which no patch in this
    # list writes (memory-pane.patch edits the path-LIST line above it, not
    # this block), so it is order-independent among the core patches; it sits
    # immediately BEFORE plugin-loader.patch, which must stay LAST OF ALL
    # (test_gate_touches.py, test_uncensored_optins.py): every core patch goes
    # above the loader, and only drop-in folders come after it. It ships no
    # module (so no $SHIPPED entry), adds no route, touches no gate list and
    # wires no startup call. backend/test_jobs.py rehearses it against
    # jarvis-backend/jarvis_hud.py: apply, reverse, byte for byte.
    'initiative-payload.patch'
'hud-origin-module.patch'
'hud-exclusive-bind.patch'
'hud-request-gate.patch'
    # presets.patch (2026-10-18, the preset model selector): active-lane
    # resolution, and the ONE switch_model-ask POST /api/work/apply (lane start
    # on demand, switch, persist, rollback). Its install block is the chain's
    # last; plugin-loader.patch is re-anchored onto it and stays LAST of all.
    'presets.patch'
    # app-control.patch (2026-10-19) - the backend half of the owner's "fuller
    # automation inside other apps": the PC is the brain and the gate, the
    # phone is the hands (the Android AccessibilityService and the app's screen
    # are the NEXT slice; this patch ships on its own and does nothing until
    # they arrive). TWO new POST routes in jarvis_hud.py, /api/app-control/run
    # and /api/app-control/step, whose rules are entirely in the shipped
    # jarvis_app_control.py: one allow-list, ONE plan of one atomic step, ONE
    # change_own_config card, and the phone receives the approved step only
    # after the card says yes - a changed screen stops the run.
    #
    # It adds NO install block, touches no gate file, adds no tier row and
    # writes no other line of jarvis_hud.py. Its context is big-coder.patch's
    # own last three printed lines plus the /api/memory/decide block that patch
    # already anchors on, so it applies to real text rather than a materialised
    # pre-image (_stack.py's RATCHET for jarvis_hud.py reads the same 56 after
    # this patch, measured). It sits after presets.patch and before
    # setup.patch and plugin-loader.patch, which must stay LAST of all; because
    # it adds nothing to the install chain the loader's own anchor is
    # setup.patch's last two printed lines now, untouched by this patch.
    #
    # The feature is OFF by default: the framework template carries
    # [app_control] enabled = false, a missing section reads as off, and this
    # patch adds no way to switch it on. Nothing here approves anything by
    # itself: the ONE card jarvis_gate.check() raises is the only yes, and
    # every refusal (empty allow-list, unlisted app, password field, money,
    # send/delete/2FA, a protected file, a changed screen) is a plain sentence.
    'app-control.patch'
    # setup.patch (2026-10-20, the owner's setup questionnaire): ONE route
    # install block for GET /api/setup, POST /api/setup/plan and POST
    # /api/setup/apply, whose rules are entirely in the shipped
    # jarvis_setup.py: a guided path through the settings that already exist.
    # Every option calls the existing setter - the same tier check and the same
    # ONE card per loosening setting - and nothing applies before confirm: true.
    # It adds no gate tier/action, no model switch, no latch and no preset
    # apply; the preset answer is a recommendation only.
    #
    # It adds the chain's new last install block, so it sits immediately before
    # plugin-loader.patch (which must stay LAST of all) and the loader's hunk is
    # re-anchored onto this patch's last two printed lines. Its context is
    # presets.patch's own last two printed lines plus the "# Before the main
    # socket" line that was already there, so it applies to real text rather
    # than a materialised pre-image.
    #
    # If another held PR adds a patch in this position (e.g. F5 S2's
    # media-index.patch), the two meet by construction: whichever merges
    # second rebases its hunk and the loader's anchor onto the other's block.
    'setup.patch'
    # private-chat.patch (2026-10-25, the architect's H10 ruling): a PRIVATE
    # chat (`"private": true` on /api/chat) is strictly reads-only - it recalls
    # no memory, learns nothing, and writes NOTHING to disk (no chat history,
    # feedback row, speed record, route audit line, budget, approval, receipt
    # or device last_seen). A request to change something is answered with one
    # plain sentence before any state change. An ordinary chat, and the
    # temporary chat, are unchanged.
    #
    # It adds one refusal sentence and one strict flag reading, both in the
    # shipped jarvis_private_chat.py; the hud hunks only ask it at each writer
    # and switch the tool list off. It sits immediately BEFORE
    # plugin-loader.patch, which must stay LAST OF ALL, and its context is the
    # final printed text of the stack above it (no install block, no gate row,
    # no tier change), so the loader's own anchor is untouched.
    'private-chat.patch'
    # secret-handoff.patch (2026-10-26): the owner-secret hand-off card. The
    # agent's UI-control plan can no longer type into a password-masked control;
    # instead the HOST measures that control with UI Automation, raises one card
    # for the owner (the agent's note is labelled unverified), and the owner's
    # secret is typed by the host through the existing UI-control path. The rule
    # engine (jarvis_secret_handoff.py, shipped whole) owns every void and the
    # 15-minute read taint; jarvis_secret_handoff_wiring.py is the host layer and
    # serves GET /api/secret-handoff/pending plus POST create/fill/cancel, token
    # and loopback only, body never logged. Its install block goes at the end of
    # the chain, immediately before plugin-loader.patch, whose hunk is
    # re-anchored onto this block's last two printed lines (tools/check_plugins.py
    # checks that). The browser path is deliberately NOT wired (ARCHITECTURE 8).
    'secret-handoff.patch'
    # 2026-10-27 merge note (#894 and #896): both PRs appended their new patch
    # here, immediately before plugin-loader.patch. #896's
    # f01-manual-lane-gate.patch must stay the LAST code patch and directly after
    # cloud-escalate.patch - backend/test_hud_manual_lane_gate.py asserts both - so
    # #894's reminder-actions.patch goes first of the three. All three add no
    # install block and no route, so the loader's own anchor is untouched.
    # reminder-actions.patch (2026-10-27, the owner's request): a reminder may
    # carry ONE action - show a note, open a web page, open a file, or ask to
    # put the morning briefing together. The whole feature is in the SHIPPED
    # jarvis_schedule.py (the column, the two checks, the fire-time card); this
    # patch adds only the ONE gate action a reminder that ACTS raises
    # (`schedule_action`), in the gate's own words: a risk row saying plainly
    # that it acts only on this PC and sends nothing, and a
    # `_NO_RULE_FROM_DENIAL` line so denying it proposes no standing rule. No
    # install block and no route. Its tier line (`schedule_action = "ask"`) is
    # in the framework template, so it sits before plugin-loader.patch (which
    # must stay LAST OF ALL) and changes nothing that patch anchors on.
    'reminder-actions.patch'

    # model-recommendations.patch (2026-10-28, the owner's request): ONE click
    # that looks through the public model catalogues, a bounded benchmark of a
    # model ALREADY on this PC, and preset changes justified only by measured
    # numbers. Five PC-only routes, all in the shipped
    # jarvis_model_recommendations.py, wired by ONE install block on the OWNER's
    # own lines just before the socket (the same shape as picture-card.patch) -
    # NOT in the install-block chain, so plugin-loader.patch's own anchor is
    # untouched. It approves nothing, downloads nothing and applies nothing: a
    # download is the EXISTING /api/models/install card and applying a preset is
    # the EXISTING /api/work/apply card. No gate row and no tier line. It sits
    # BEFORE cloud-escalate.patch on purpose: f01-manual-lane-gate.patch must
    # stay directly after cloud-escalate and directly before plugin-loader
    # (backend/test_hud_manual_lane_gate.py asserts both).
    'model-recommendations.patch'
    # cloud-honesty.patch (2026-10-28, the owner's fix for the AI-safety
    # audit's H1 and M1): the honesty lines every LOCAL answer already carries
    # now reach the CLOUD lane too - and a crisis turn is never answered by a
    # cloud lane at all. Three hunks in jarvis_hud.py, NO install block and no
    # route:
    #
    #   1. the route header's crisis flag comes from
    #      `jarvis_wellbeing.crisis_in_turn`, the SAME rule the answering turn
    #      uses, so the calm panel both apps draw and the help line the answer
    #      carries cannot be decided from different words. It used to test
    #      `messages[-1]` here while the turn tested the owner's own words only
    #      (typed/voice), so a distress message pasted, shared, captioning a
    #      picture or said with a failed voice print showed the panel and no
    #      help line. Its context is wellbeing.patch's own block, in the
    #      published base and on the owner's PC.
    #   2. a crisis turn on a cloud lane is answered on THIS PC: the lane is
    #      rebound to the local model, the payload rebuilt as a local turn's,
    #      and `X-Jarvis-Route` says so (`cloud_refused: "crisis"`, `lane`,
    #      `where: "local"`). Its context is the `use_tools` assignment
    #      chat-stream.patch writes.
    #   3. the cloud relay asks `jarvis_agent.cloud_postscript` for the lines
    #      the answer cannot back - `postscript_lines` with an empty step list,
    #      the same function the local answer uses - and writes them through
    #      `CloudAnswer.close(tail=...)`, after the model's words and BEFORE
    #      the events that end the stream. Its context is the reasoning
    #      fallback that arrived by a re-take (PR #424), in the published base
    #      and on the owner's PC.
    # It sits here, before cloud-escalate.patch, because that one rewrites the
    # `_says = _api.CloudAnswer(...)` line whose continuation this patch's
    # third hunk is, and because f01-manual-lane-gate.patch must stay the LAST
    # code patch directly after cloud-escalate (test_hud_manual_lane_gate
    # asserts both).
    'cloud-honesty.patch'

    # cloud-escalate.patch (2026-10-27, the owner's decision): ONE cloud lane,
    # and a standing "escalate when the work is too complex" switch that no
    # client can fake. Three hunks, NO install block and no route of its own -
    # `POST /api/work/cloud-escalate` is presets.patch's own
    # jarvis_presets.install() chain and the one card it raises is
    # jarvis_gate's change_own_config, so the plugin loader's anchor above is
    # untouched.
    #
    #   1. the HUD page's `cloud_yes` counts only while THIS PC's own
    #      escalation file says on - a stale page cannot turn a switch that has
    #      been turned off into a yes for one question. Another client's
    #      `cloud_yes` (the phone's "Try the cloud model", the desktop
    #      window's strip) is the per-question tap it always was. Its context
    #      is cloud-say-yes.patch's own comment block and screen.patch's
    #      `has_screen` line, so it goes after both - and after presets.patch,
    #      whose `active_ollama_url()` the second hunk uses.
    #   2. the cloud reply's reader is told when a turn was escalated with no
    #      click, so a reply with nothing usable in it (the measured
    #      `finish_reason: "length"` with empty `content`) is answered HERE,
    #      under one honest line, instead of showing the model's private
    #      working-out to somebody who did not ask for it. Its context is the
    #      reasoning fallback that arrived by a re-take (PR #424), which is in
    #      the published base and on the owner's PC.
    #   3. `_lane_names()` stops reading `litellm-proxy.yaml` - the config of a
    #      proxy that is not installed and never was - and asks
    #      `jarvis_presets.cloud_lanes()` instead: the one lane when the owner
    #      has chosen a cloud provider, none when he has not (gate
    #      "unavailable", not three names that do not exist). This is the one
    #      hunk whose context is text only the owner's PC holds, and
    #      backend/_stack.py's RATCHET records it (58 -> 60, with hunk 2).
    'cloud-escalate.patch'

    # f01-manual-lane-gate.patch (2026-10-27, F-01): a lane the owner picks by
    # hand (`{"lane": "<cloud lane>", "auto": false}`) used to reach a cloud
    # model with private memory text, a tainted conversation, a picture or the
    # owner's screen attached, because the manual path built its decision
    # itself and ran NO privacy gate. Both paths now come through the ONE
    # jarvis_router.choose() call, the pick stands in for the owner's yes, and
    # a pick the router would not have escalated stays on the local model with
    # a plain reason (`_manual_lane()`, in the same `X-Jarvis-Route` field a
    # refused automatic decision already uses). It touches the chat turn's
    # lane-picking block and `_manual_decision` only - no install block, no
    # gate row, no tier line - so it sits last of the code patches, immediately
    # before plugin-loader.patch, whose anchor ("Before the main socket") is
    # untouched by it.
    'f01-manual-lane-gate.patch'

    # learning-extract-reason.patch (2026-10-28, DEF-017): `jarvis_extract.py`'s
    # `_local_llm()` swallowed EVERY failure into `None` - the exception class,
    # the HTTP status and the body all thrown away - so the learner could only
    # print "reached no model at ... Is it pulled?" while Ollama had
    # qwen3.5:9b loaded and answered a one-token POST in 1.969 s (measured on
    # the owner's PC, 2026-10-28). It now records a CLOSED-WORLD reason - the
    # class or an empty answer, the HTTP status, the wall duration and
    # Ollama's own done_reason, never a prompt word and never an answer word -
    # keeps returning None as before, and hands the reason to
    # jarvis_auto_learn.note_model_failure, which /api/memory/learning already
    # reads back; that is why there is NO jarvis_hud.py hunk here.
    # ONE file, one hunk pair: no install block, no route, no gate row, no tier
    # row, and it does not touch jarvis_hud.py at all - so it is appended
    # immediately before plugin-loader.patch (which must stay LAST of all),
    # after f01-manual-lane-gate.patch, and its context is the `_local_llm`
    # block of the owner's own file, which no patch before it writes.
    'learning-extract-reason.patch'

    # attached-file.patch (2026-10-29, the owner's "file attachment in chat",
    # both apps at once; the design is .dsh-scratch/
    # FILE-UPLOAD-FEASIBILITY-2026-10-29/REPORT.md sections 7-8): the file the
    # owner attaches rides in the NEWEST user message of the /api/chat request
    # that already exists, and this PC turns it into text before any model sees
    # it - no route, no upload, no temporary store, nothing written to disk.
    # TWO hunks, both in jarvis_hud.py:
    #   1. `_file_turn`, beside screen.patch's `_screen_turn` (its context is
    #      that patch's own lines), and `has_file=_file_turn(body),` in the ONE
    #      jarvis_router.choose() call - context: cloud-escalate.patch's
    #      `has_screen=` line and f01-manual-lane-gate's own call shape, so it
    #      goes after both and after screen.patch.
    #   2. the relay belt in `_open()`, on chat-history.patch's own
    #      `_chat_client_fields_off` lines: the `attachment` field comes off
    #      every message of every relay request, unconditionally, whatever route
    #      got the turn there. The router's gate "file" is the brace; this is
    #      the belt, and it is why the file's words cannot be in a cloud request
    #      even when a client forgot its `has_file` flag.
    # The `attachment` field is NOT put in _CHAT_CLIENT_FIELDS, and that is not
    # an oversight: that list is applied to the messages BEFORE the local
    # answering loop is handed them, so a field on it would be gone before
    # jarvis_agent.with_file_text could read it. The relay's own copy is what
    # needs stripping, and hunk 2 strips it there.
    # The reader itself is jarvis_attached_file.py (shipped whole, no patch):
    # jarvis_agent.with_file_text replaces the field with a text part and
    # jarvis_router.choose() answers gate "file". Needs jarvis_attached_file.py
    # copied in (the $SHIPPED list above does it); without it every attachment
    # is refused in plain words and nothing is read.
    'attached-file.patch'


    # gate-tool-actions-gap.patch (2026-11-01) - four tools jarvis_agent.py
    # offers the model had NO entry in jarvis_gate.py's `_TOOL_ACTIONS`, so
    # action_for_tool() fell through to "unclassified_tool" for every one of
    # them: send_file_to_phone, protect_from_jarvis, connect_account and
    # rea_investigate. No patch in this list named any of the four, so no run
    # of this script could ever have added them. ONE hunk, four ADDED lines at
    # the END of the table, and each maps to an action that ALREADY exists and
    # already owns its tier and its card words - send_file_to_phone itself,
    # protect_item, change_own_config, run_shell_on_host - so this invents no
    # new action, no new tier and no new card wording.
    #
    # WHY IT IS HERE, BEFORE unknown-risk-approvable.patch
    # (moved 2026-11-02): that patch's own guard - backend/test_gate_unknown_
    # risk.py - requires it to stay the LAST patch that writes jarvis_gate.py,
    # and this patch writes one too, so a required CI job went red while this
    # sat after it. The two do not interact: unknown-risk's eight rows go at
    # the TOP of `_RISK`, these four lines at the END of `_TOOL_ACTIONS`, and
    # the file state this hunk sees is identical before or after it (neither
    # unknown-risk nor anything else between them touches the table's end).
    # It is still appended after every patch whose context it could move - it
    # comes after gate-entries.patch and readpage.patch - so no earlier
    # patch's context lines move. Its context is gate-entries.patch's own
    # last `_TOOL_ACTIONS` line (`change_setting`) plus the closing brace that
    # patch's hunk already carries, so the stack walk invents no pre-image for
    # it and _stack.py's jarvis_gate.py RATCHET does not move. Every suite
    # that enumerates "the patches written after me" (test_devices.py,
    # test_gate_risk_rows.py, test_gate_touches.py, test_referee.py,
    # test_screen_attach.py, test_hud_manual_lane_gate.py) still sees its
    # name. backend/test_gate_tool_actions.py is the proof: it reads THIS
    # list, then every patch's added lines, and fails if any tool
    # jarvis_agent.py offers still resolves to no real gate action in CI,
    # where jarvis_gate.py itself cannot be imported.
    'gate-tool-actions-gap.patch'
    # The product check's gate rows (product-check.patch, 2026-11-04; the
    # owner's choice "wire the existing product check"). ONE `_TOOL_ACTIONS`
    # entry and, at the end of the file, the action's `_RISK` row and its "a
    # denial is not a standing rule" entry, in ONE `_TOOL_ACTIONS.update` /
    # `_NO_RULE_FROM_DENIAL` / `_RISK.update` block. It touches jarvis_gate.py
    # only: the module itself is a drop-in (plugins/ready/product-check) and
    # its tier line is in both shipped settings copies.
    #
    # IT IS APPLIED BEFORE web-search-grant.patch, and that is measured rather
    # than chosen: unknown-risk-approvable.patch must stay the LAST patch that
    # writes jarvis_gate.py (backend/test_gate_unknown_risk.py pins it with no
    # whitelist) and web-search-grant.patch must stay immediately before it
    # (backend/test_web_search_grant.py pins that), so a new writer can only go
    # earlier. Its rows sit at the END OF THE FILE, the one place no earlier
    # patch's hunk reaches; web-search-grant.patch's own end-of-file block is
    # then inserted above it, exactly as the published base has them.
    #
    # IT COMES BEFORE handsfree.patch, and that order is pinned, not chosen
    # (2026-11-05): backend/test_phone_app_allowlist.py requires handsfree.patch
    # to be the patch IMMEDIATELY before web-search-grant.patch, so the other
    # new end-of-file writer can only sit on the near side of it. Both append
    # at the same end-of-file anchor, so whichever is applied second has to
    # materialise a pre-image - measured at 61 hunks for jarvis_gate.py, which
    # is why backend/_stack.py's RATCHET moved 60 -> 61 and says so there.
    'product-check.patch'
    # handsfree.patch (2026-11-04) - hands-free mode's gate rows, and nothing
    # else: TWO `_RISK` rows (`send_text_message`, `handsfree_enable`), ONE
    # `_TOOL_ACTIONS` line, and TWO `_NO_RULE_FROM_DENIAL` lines, in ONE
    # `_TOOL_ACTIONS.update` / `_NO_RULE_FROM_DENIAL` / `_RISK.update` block at
    # the END OF THE FILE. The routes come from the drop-in folder
    # plugins/ready/handsfree and the logic lives in the shipped
    # jarvis_handsfree.py. It is applied immediately before
    # web-search-grant.patch - backend/test_phone_app_allowlist.py pins that
    # adjacency, and it is the reason product-check.patch sits above it.
    'handsfree.patch'
    # "You have full approval to search the web in this conversation" (the
    # owner's ask of 2026-11-01; docs/JARVIS-API.md section 175). ONE card,
    # once, that stands in for the `search_the_web` card for the rest of ONE
    # chat - search only, revocable instantly, capped at 8 hours, and every
    # search it covers is logged with the grant's id. Its FOUR hunks are all in
    # jarvis_gate.py: one `_RISK.update({...})` at the END OF THE FILE (two risk
    # rows; the end of the file is the only place no earlier patch's hunk
    # reaches, in the published base and in backend/_stack.py's walk alike - see
    # the RATCHET note there and tools/check_patch_original_text.py's pin for the
    # two placements that were tried and broke a real suite), the word "grant"
    # added to `_SAFE_KEYS` so the id survives redaction, the three audit
    # writers (grant_made / granted / grant_ended) after `_audit`, and the two
    # `_TOOL_ACTIONS` entries the two tools need (approve_web_search_for_
    # conversation -> grant_web_search_conversation, stop_web_search_approval ->
    # revoke_web_search_grant; added 2026-11-02 after main's
    # gate-tool-actions-gap.patch merged, because without them action_for_tool()
    # answers "unclassified_tool" and backend/test_gate_tool_actions.py fails -
    # that hunk's context is gate-tool-actions-gap.patch's own four lines, so it
    # must stay applied AFTER it). The rest of
    # the feature is in the SHIPPED jarvis_agent.py (the two tools, the in-memory
    # store, and the one place a grant is read).
    #
    # WHY IT IS HERE, BEFORE unknown-risk-approvable.patch (moved 2026-11-02 -
    # the same move main made for gate-tool-actions-gap.patch in #1065): a patch
    # that writes jarvis_gate.py and sits AFTER that one defeats its guard -
    # backend/test_gate_unknown_risk.py requires it to stay the LAST patch that
    # writes jarvis_gate.py, because its own lines are what its hunks anchor on.
    # This patch's four hunks touch none of them: the `_RISK.update` at the end
    # of the file, the `_SAFE_KEYS` line, `_audit`'s tail and the `_TOOL_ACTIONS`
    # entries are the owner's own
    # text and no patch writes any of it. Before it is therefore where it
    # belongs, and the guard is left exactly as strict as it was - no whitelist.
    # Every patch that enumerates "the patches written after me"
    # (test_devices.py, test_gate_risk_rows.py, test_gate_touches.py,
    # test_referee.py, test_screen_attach.py, test_hud_manual_lane_gate.py,
    # tools/check_patch_original_text.py) has had its name added there.
    # backend/test_web_search_grant.py rehearses it against
    # jarvis-backend/jarvis_gate.py: apply, reverse, byte for byte.
    'web-search-grant.patch'
    # github-tools.patch (2026-11-03) - the four gate actions the six GitHub
    # tools are decided under. The owner's decision: "Read + actions" - Atlas
    # may read his GitHub (repositories, open pull requests, issues, CI status,
    # one file) and may comment, open an issue and re-run a workflow, each one
    # behind its own card; it may never merge, push, commit, delete or close.
    #
    # ONE hunk, immediately AFTER web-search-grant.patch and ABOVE the
    # `if __name__` block: `_TOOL_ACTIONS.update` with the six tool names (or
    # `action_for_tool` answers "unclassified_tool"), and `_RISK.update` with
    # the four actions.
    #
    # WHY THERE, AND NOT AT THE END OF THE FILE (moved there and back 2026-11-03,
    # measured rather than chosen):
    #   * web-search-grant.patch's last hunk ends at EOF, and `git apply -R`
    #     needs its whole post-image to be contiguous and to end at the last
    #     byte - anything inserted after its three context lines makes the
    #     reversal fail (backend/test_web_search_grant.py said so), and the
    #     published base could no longer be reversed and re-applied byte for
    #     byte.
    #   * unknown-risk-approvable.patch must stay the LAST writer of
    #     jarvis_gate.py so its own reversal cannot be disturbed
    #     (backend/test_gate_unknown_risk.py enforces it, with no whitelist), so
    #     a new gate patch has to sit before it. This one sits between the two.
    #
    # It anchors on the owner's own text (the end of `review()` and the opening
    # of the `if __name__` block), which no patch writes, so
    # backend/_stack.py's walk materialises those six lines - recorded in that
    # file's RATCHET (59 -> 60) and in tools/check_patch_original_text.py's PIN.
    #
    # WHY IT NEEDS A PATCH AT ALL: jarvis_gate.py is not in $SHIPPED, so a fresh
    # base never reaches the owner's own gate - only a patch does (the gap
    # backend/test_gate_tool_actions.py exists to catch). Every test that
    # enumerates "the patches written after me" has had its name added there
    # (test_devices.py, test_gate_risk_rows.py, test_gate_touches.py,
    # test_referee.py, test_screen_attach.py, test_hud_manual_lane_gate.py).
    # backend/test_github_tools.py rehearses it against
    # jarvis-backend/jarvis_gate.py: reverse, apply, byte for byte.
    'github-tools.patch'
    # unknown-risk-approvable.patch (2026-10-30, Gemini's Q2 ruling:
    # .dsh-scratch/UNKNOWN-RISK-2026-10-30/REPORT.md). An action the gate has
    # no risk row for is no longer a dead end: it is given the worst case
    # (permanent, outbound), forced to tier "ask", and its card carries the
    # warning line "Unclassified action - treated as permanent and able to
    # leave this PC" (the published base REWORDS that line at the end of the file
    # on 2026-11-17, because it is this patch's own hunk); the owner may still
    # approve it with the human check every risky card already needs (Windows
    # Hello here, the phone's own lock). It
    # also gives the EIGHT actions that had an "auto" line and no row their rows
    # (calendar_read, email_read, notes_search, home_read, news_read,
    # page_read, github_read, docker_service_stop), so the forced "ask" changes
    # nothing anybody uses today. The NINTH of that shape, `lower_api_limit`,
    # is deliberately left alone: chatbot-limits.patch already gives it a row,
    # so it was never unclassified at runtime and a second row would be dead
    # code (the LAST one wins) - which test_gate_risk_words.py fails.
    # FIVE hunks in jarvis_gate.py: the eight rows at the TOP of `_RISK` (with
    # the other reads), the UNCLASSIFIED_WARNING sentence and the new
    # _UNKNOWN_RISK at the table's end, risk_for()'s docstring, notice_for()'s
    # body, and check()'s tier resolution.
    # IT IS APPENDED LAST among the patches that write jarvis_gate.py, and that
    # is measured rather than chosen. The rows go at the TOP of the table
    # because the table's END is different on a PC whose stack has run
    # (chatbot-limits.patch writes rows there) and on one where it has not,
    # while the table's opening is the same in both - so the hunk carries the
    # opening line and `# reading anything` and nothing else. Placed last, it
    # breaks no other patch: no patch after it writes jarvis_gate.py at all,
    # and `backend/test_gate_unknown_risk.py` pins both facts.
    # A branch that adds a patch after no-deadline-cards.patch (show-card-timer)
    # and this one do not meet in the list at all: no conflict, and the order
    # between the two is irrelevant.
    'unknown-risk-approvable.patch'

    # jobs-routes.patch (2026-10-30) - the way IN to Long Fuse and the way OUT
    # of a parked grant: POST /api/jobs creates ONE job from the owner's own
    # words (the capabilities he names are frozen onto the row; nothing is
    # approved by it, so a job that needs more parks), and POST
    # /api/jobs/answer answers ONE pending grant for ONE job (one shot, no
    # standing rule, and a No stops that job at once). It also adds the two
    # facts the Work pane needs to offer those - `grants` and `ticking` - to
    # the GET /api/jobs body it already reads, and registers jarvis_watch's own
    # job body at start-up, which had no caller at all. The logic lives in
    # jarvis_jobs.py ($SHIPPED); the patch is the four lines that reach it.
    #
    # WHY IT IS LAST OF THE CORE PATCHES, immediately before plugin-loader.patch
    # (which must stay last of all): it is the newest patch, and every patch
    # that enumerates "the patches written after me" (test_devices.py,
    # test_gate_risk_rows.py, test_gate_touches.py, test_referee.py,
    # test_screen_attach.py, test_hud_manual_lane_gate.py) has had its name
    # added there. It rewrites none of their lines: its four hunks are the
    # /api/jobs read, the _desktop_action branch beside /api/jobs/cancel, the
    # POST route TUPLE, and the initiative start-up block. Appending it rather
    # than inserting it anywhere is also what keeps every other patch's own
    # context untouched - measured, not assumed: backend/test_app_control.py
    # pins that ITS hunk invents no pre-image, and an earlier draft of this
    # change that sat in the middle of the list broke exactly that.
    # backend/test_jobs.py rehearses this patch against
    # jarvis-backend/jarvis_hud.py: apply, reverse, byte for byte.
    'jobs-routes.patch'
    # Clearing old chats by date (history-purge.patch, 2026-11-04; the owner's
    # own request: "how long does it take for you to clear old chats if i
    # batched a lot of them together?", then "clear the ones i don't have
    # pinned ... including facts ... a card ... double confirmation ... windows
    # pin or fingerprint"). FIVE hunks and NO route branches in jarvis_hud.py:
    # ONE install block, right after forget-range.patch's own, that wraps
    # Handler for the three routes (POST /api/history/purge/preview, /confirm
    # and /cancel - every rule is in the shipped jarvis_history_purge.py); and
    # FOUR rows in jarvis_gate.py that give the action its tier ("ask", only
    # ever "ask"), its words, and the two-press guard's category - the action
    # raises no card of its own (its two yeses and the platform ticket are
    # stricter than one), so those rows are what keep it honest for anything
    # that reads the gate's tables.
    #
    # WHY IT IS HERE AND NOT NEXT TO THE LOADER (moved 2026-11-05). It was
    # appended immediately before plugin-loader.patch, which put it between
    # bench.patch and the loader - and backend/test_phone_app_allowlist.py pins
    # phone-apps.patch -> bench.patch -> plugin-loader.patch as the last three,
    # so that suite went red on the combined tree. Its jarvis_hud.py hunk sits
    # far above the loader's own anchor (the loader anchors on
    # secret-handoff.patch's block, which is what it still does), so its PLACE
    # IN THE LIST never mattered to the loader - only the last three did. It
    # goes here, before phone-apps.patch, because it is the first free index
    # after forget-range.patch (whose install block it follows) that collides
    # with no drop-in folder's number: its own folder's stack_order IS the
    # patch index, and 170 is free, while 171 protected-items, 172 send-file
    # and 174 call-notes keep their hand numbers. The stack walk still invents
    # no line of the owner's original file. Every patch that enumerates "the
    # patches written after me" has had its name added there (test_devices.py,
    # test_gate_risk_rows.py, test_gate_touches.py, test_referee.py,
    # test_screen_attach.py, test_hud_manual_lane_gate.py).
    'history-purge.patch'
    # A skill's ONE install card can now carry a line the caller wrote
    # (`jarvis_skills.install(..., note=...)`), and the card is only a card on
    # the tiers where a person really answers: `jarvis_gate.check` returns
    # allowed=True on `notify` and `auto`, so before this the install path
    # could have gone through with nobody asked, if a config listed
    # `modify_own_code` that way. `refine()` already re-checks the tier for
    # exactly this reason; `install()` did not, because nothing called it
    # until the skills menu did. Additive: with no `note` the card's words are
    # unchanged. Appended last (before the loader) so every other patch's
    # context is untouched; backend/test_skill_menu.py rehearses it against
    # jarvis-backend/jarvis_skills.py, apply and reverse.
    'skill-install-note.patch'

    # phone-apps.patch (2026-11-02) - the management of the owner's phone app
    # allow-list, so filling `[phone_apps]` is not a hand edit of
    # jarvis-framework.toml any more. THREE hunks in jarvis_hud.py and NO
    # install block: the GET /api/phone/apps read, the _desktop_action branch
    # beside /api/limits/settings, and the POST route TUPLE. The rules live in
    # the shipped jarvis_phone_apps.py; the patch is the route that reaches it.
    #
    # It appends immediately before plugin-loader.patch (which must stay LAST
    # of all) and adds no install block, so the loader's own anchor is
    # untouched. Its three hunks anchor on text earlier patches write (the
    # /api/reach block, the /api/limits/settings branch, and that patch's own
    # line in the POST tuple), so the stack walk materialises no pre-image and
    # backend/_stack.py's jarvis_hud.py RATCHET does not move. Every patch
    # that enumerates "the patches written after me" has had its name added
    # there (test_devices.py, test_gate_risk_rows.py, test_gate_touches.py,
    # test_referee.py, test_screen_attach.py, test_hud_manual_lane_gate.py).
    'phone-apps.patch'
    # The self-benchmark's routes (bench.patch, 2026-11-04; DESIGN.md section 6
    # and phase 1). FIVE route branches in jarvis_hud.py and no install block:
    # GET /api/bench, GET /api/bench/run/<id>, GET /api/bench/history,
    # POST /api/bench/run and POST /api/bench/cancel - every one of them a
    # 12-line call into a shipped module, so the logic stays in
    # backend/jarvis_bench.py where its test can drive it with fake replies.
    #
    # It appends immediately before plugin-loader.patch (which must stay LAST
    # of all) and adds no install block, so the loader's own anchor is
    # untouched. Its two hunks anchor INSIDE hardware.patch's own added blocks
    # (the GET /api/hardware body and the POST /api/hardware/apply body), so the
    # stack walk invents no line of the owner's original file:
    # tools/check_patch_original_text.py measures 0 hunks / 0 lines for it. Every
    # patch that enumerates "the patches written after me" has had its name
    # added there (test_devices.py, test_gate_risk_rows.py, test_gate_touches.py,
    # test_referee.py, test_screen_attach.py, test_hud_manual_lane_gate.py).
    'bench.patch'

    # packs-tamper-on-load.patch (2026-11-05) - the pack manager's immutability
    # rule reaches the SKILL BODY loader. `jarvis_packs.py` pins every file's
    # SHA-256 at install in jarvis-packs.json; this patch adds the one check in
    # `jarvis_skills.load()` that re-hashes that manifest before the body
    # becomes instructions, and refuses a pack that no longer matches (the
    # module marks it `tampered`). A skill the pack manager did not install is
    # not in its ledger and is untouched, and with the module absent the door
    # is exactly as it was. It sits immediately BEFORE plugin-loader.patch,
    # which MUST stay the last entry of all (tools/check_plugins.py): it is a
    # core patch, and only drop-in folders follow the loader.
    'packs-tamper-on-load.patch'
    # skill-scan-wiring.patch (2026-11-09) - THE DELIVERY ROUTE for the wave-12
    # skill-scan work (DEF-049 and Gemini's Q3). Those two changes landed in the
    # PUBLISHED BASE only - `jarvis-backend/jarvis_skills.py` - and in NO patch,
    # so a correct deploy of wave 12 left the owner's live `jarvis_skills.py`
    # exactly as it was: the four extra checks were defined and called by
    # nothing, and `skills.lock` was a file no install ever wrote. Five hunks,
    # all in jarvis_skills.py: the constants + `_hub_present()` +
    # `_extra_findings()`, the `findings += _extra_findings(skill)` caller
    # inside `vet()` (the ONE scan the menu, the install card, the pack door and
    # a project skill all use), the report's `extra_checks` field,
    # `_lock_after_install(skill, report)` after an approved install, the two
    # helpers that write and forget a `skills.lock` row, and the
    # `_unlock_after_remove(name)` call in `uninstall()`. Its `+` lines are the
    # published base's own bytes, so the live file's regions come out the same
    # as `jarvis-backend/jarvis_skills.py`; its context is the live file's
    # bytes, so it applies to the owner's folder. It sits here because it is the
    # LAST writer of jarvis_skills.py in this stack (skill-notes.patch,
    # skill-install-note.patch and packs-tamper-on-load.patch all come earlier
    # and their output is part of this patch's context). Deliberately BEFORE
    # activity-turn-guard.patch rather than after it: that patch is the last
    # core patch before plugin-loader.patch, which MUST stay the last entry of
    # all, and `backend/test_reconcile_live_backend.py` pins it there. The two
    # touch different files (jarvis_hud.py against jarvis_skills.py), so their
    # order relative to each other changes no context.
    'skill-scan-wiring.patch'
    # skill-header-nesting.patch (2026-12-15) - a SKILL.md header from Hermes
    # or OpenClaw is read the way it is written. `_parse_frontmatter` took
    # every `key: value` line as a top-level field wherever it stood, so an
    # OpenClaw `envVars` item's `description: ...` replaced the skill's own
    # description on the install card, and a nested `name:` broke the
    # folder-name check. Now only an unindented line names a field; an
    # indented block stays nested data under its key, and `vet()` scans the
    # description too (the one header field the model reads every turn). SIX
    # hunks, all in jarvis_skills.py (the parser, the field reads in
    # `parse_skill`, one line in `vet()`); its `+` lines are the published
    # base's own bytes. It sits immediately after
    # skill-scan-wiring.patch because it is now the LAST writer of
    # jarvis_skills.py, and before activity-turn-guard.patch, which touches a
    # different file. No scan rule is loosened.
    'skill-header-nesting.patch'
    # activity-turn-guard.patch (2026-11-06) - a finished chat turn can no
    # longer leave the event bus saying Atlas is still "thinking". FOUR hunks,
    # all in jarvis_hud.py: the one wrapper do_POST every /api/chat request
    # passes through now clears the activity mark and jarvis_bench's exact
    # in-process answer count on every exit (the quick-answer early return and
    # a raise while the lane is being chosen both used to bypass the answer
    # path's own finally); `_do_post` is the old handler, unchanged; the boot
    # sequence resets the mark explicitly; and /api/status gains its state and
    # age, read-only and additive. Measured 2026-11-06: a quick-answered chat
    # turn left "thinking" behind and /api/bench/run refused for over four
    # hours until the desktop app - and with it this backend - was restarted.
    # It sits immediately BEFORE plugin-loader.patch, which MUST stay the last
    # entry of all. Every patch that enumerates "the patches written after me"
    # has had its name added there (test_devices.py, test_gate_risk_rows.py,
    # test_gate_touches.py, test_referee.py, test_screen_attach.py,
    # test_hud_manual_lane_gate.py).
    'activity-turn-guard.patch'
    # local-model-guard.patch (2026-11-18) - A LOCAL TURN MUST BE ANSWERABLE.
    # The measured defect (the owner's own PC, the night of 2026-11-17/18):
    # `model-state.json` said the everyday model was the Coding preset's pooled
    # three-card model, `jarvis_router.choose()` trusted it for a PRIVATE turn,
    # and the turn was then refused by `jarvis_agent.local_model_refusal` - the
    # honest spill refusal - so a private question got NO answer at all while
    # staying correctly on this PC. The fix is in TWO places:
    #   * the shipped `backend/rebuilt/jarvis_router.py` (and its
    #     `jarvis-backend/` twin) validates the chosen model against the lane
    #     the turn will really use BEFORE deciding, and when the saved model
    #     cannot run there it answers with the model that lane is configured
    #     for, saying so in the route detail under `degraded_from`;
    #   * this patch is the ONE line that makes the HUD run that fallback
    #     LOCALLY: `use_tools` becomes true for a local decision carrying
    #     `inject_memory`. Without it the turn would fall to the plain relay
    #     below, which resolves a lane name it does not know through
    #     `jarvis_chatbot_api.lane_service()` - an unknown name maps to a
    #     CLOUD provider - and a private prompt could have left the PC. That
    #     hazard is why a router-only change must never ship.
    # ONE hunk in jarvis_hud.py, rewriting ONE line. It sits immediately before
    # plugin-loader.patch (which MUST stay the last entry, tools/check_plugins.py)
    # and its context is chat-stream.patch's own added `use_tools` lines and
    # cloud-honesty.patch's crisis block below them, so it goes after both and
    # adds no install block. It rewrites no
    # jarvis_gate.py line and no table row; every suite that enumerates "the
    # patches written after me" has had its name added (test_devices.py,
    # test_gate_risk_rows.py, test_gate_touches.py, test_referee.py,
    # test_screen_attach.py, test_hud_manual_lane_gate.py).
    'local-model-guard.patch'
    # router-strikes.patch (2026-11-20, external review ruling 6.1's other
    # half): the 2-strike local-failure fallback that #1408 gave the router a
    # caller for. `jarvis_router.note_local_failure()` and
    # `choose(conversation=, coding=)` shipped in #1408 and NOTHING CALLED
    # THEM, so the third attempt at a coding turn could not escalate after two
    # local failures. This patch is the HUD half, and nothing else:
    #   * the recorder at the relay's own local-failure point - the two
    #     `except` handlers that end a turn when the local lane produced no
    #     usable answer (the generic one, and the HTTP refusal that cannot step
    #     down), plus the local answering loop's returned summary with no
    #     `finish_reason` - never on a cloud lane, and never a word of the
    #     conversation: the router keeps a count keyed by conversation id;
    #   * the clear at the two points a local turn really produced an answer
    #     (a finished plain relay, and a local turn that returned a
    #     `finish_reason`) - so a new conversation starts at zero and a chat
    #     that recovers does too;
    #   * `conversation=` handed to the ONE `jarvis_router.choose()` call, so
    #     the count the router reads is this chat's.
    # SEVEN hunks, all in jarvis_hud.py: two module-level helpers and five
    # call points. No install block, no route, no gate row, no tier line, and
    # no jarvis_gate.py or shipped module touched. Its context is text earlier
    # patches write (attached-file.patch's `has_file=`, chat-stream.patch's
    # failure wording, cloud-honesty.patch's block, chat-stream's `use_tools`
    # lines), so it is appended after every patch before it, immediately
    # before plugin-loader.patch (which MUST stay the last entry,
    # tools/check_plugins.py). The `choose()` fallback itself is unchanged:
    # every safety gate still runs, in the same order, and the cloud lane still
    # needs the owner's yes / this PC's standing switch.
    'router-strikes.patch'
    # crisis-route.patch (2026-11-20, the external review's ruling 5.2): a
    # crisis turn now SAYS WHY it stayed local. The taint gate already keeps a
    # crisis turn on this PC (`jarvis_router._PRIVATE` carries the same crisis
    # terms), so `cloud_refused: "crisis"` could never be observed on the
    # automatic path - the header just said `gate: "taint"`. This patch adds
    # TWO route-header keys in the one place the crisis rule is evaluated
    # (`jarvis_wellbeing.crisis_in_turn`, cloud-honesty.patch's own block):
    # `crisis: true` whenever a crisis turn is detected, even when taint also
    # fired, and `cloud_refused: "crisis"` whenever a cloud lane was in play
    # (a manual pick) or the taint gate is what held the turn local. NOTHING is
    # weakened: the decision, its gate and the lane are untouched, no gate is
    # skipped or loosened, and nothing is sent to a cloud lane on this path -
    # it is a route-header change only. ONE hunk in jarvis_hud.py, no install
    # block, no route, no gate row, no tier line; it sits immediately before
    # plugin-loader.patch (which must stay the last entry).
    'crisis-route.patch'
    # schedule-upcoming.patch (2026-11-30, PR-S2): ONE read for both
    # apps' "Coming up" (jarvis_schedule_upcoming.py). The phone and the
    # desktop both read this ONE grouping - today / tomorrow / this week /
    # overdue - instead of re-implementing the scheduler's arithmetic in
    # two languages. Read-only, behind the same origin and token checks
    # as /api/schedule, no card and no write. ONE hunk in jarvis_hud.py and
    # no gate row, no tier line; it sits immediately before
    # plugin-loader.patch (which must stay the last entry).
    'schedule-upcoming.patch'
    'plugin-loader.patch'
)

# --- every module this repository ships WHOLE ------------------------------
#
# Copied beside jarvis_hud.py by step 3 below, every run, by content: a copy
# that already matches is left alone, an older one is backed up and replaced.
# backend\_where.py has the same list (SHIPPED) and
# backend\test_shipped_modules.py fails if the two differ, or if any module a
# shipped file or a patch imports is neither here nor explicitly accounted
# for. That test exists because this list fell behind twice: jarvis_agent.py
# was shipped while the seven tool modules it imports were not, so every tool
# quietly said "unavailable"; and the rebuilt modules were shipped by nothing
# at all, so fixes made to them here never reached the PC.
#
# No patch touches any file in this list (the test checks that too), so the
# order of copying and patching does not matter.
$SHIPPED = @(
    # --- the ten rebuilt modules (backend\rebuilt\) ---
    # The originals were lost; these were rebuilt from the patches, the API
    # document and the config. Forward slashes: a path on Windows and Linux
    # alike. Each lands beside jarvis_hud.py, never in a "rebuilt" folder.
    'rebuilt/jarvis_compute.py'
    'rebuilt/jarvis_events.py'
    'rebuilt/jarvis_framework.py'
    'rebuilt/jarvis_initiative.py'
    'rebuilt/jarvis_memory.py'
    'rebuilt/jarvis_power.py'
    'rebuilt/jarvis_recall.py'
    'rebuilt/jarvis_router.py'
    'rebuilt/jarvis_sleep.py'
    'rebuilt/jarvis_voice.py'    # also needed by "Train my voice" (voice-enroll.patch)
    # --- modules the patches call ---
    'jarvis_intake.py'           # memory-intake.patch
    'jarvis_feedback.py'         # feedback.patch
    'jarvis_skill_discovery.py'  # skill-suggest.patch
    'jarvis_speed.py'            # speed-record.patch
    'jarvis_owned_tables.py'     # documents-owned.patch
    'jarvis_agent.py'            # tool-calling-wiring.patch; updated for skill-suggest
    'jarvis_voice_enroll.py'     # voice-enroll.patch ("Train my voice")
    'jarvis_corrections.py'      # the private corrections notebook (2026-12-08): off unless [learning] keep_corrections is on; nothing calls it yet
    'jarvis_playbook.py'         # the Trigger, Instruction, Pitfall playbook (2026-12-12): proposed by the overnight tidy, off unless [learning] playbook is on; live only after the owner keeps a note and a regression run passes
    'jarvis_private_addons.py'   # private add-ons (2026-12-15): where the owner's own skills, plug-ins and files live, backed up and never on GitHub; a read-only listing and the chat answer; jarvis_plugins.py and jarvis_backup.py ask it, so no patch
    'jarvis_tutor.py'            # "teach me" tutor core (2026-12-09): off unless [tutor] enabled is on; nothing calls it yet
    'jarvis_tutor_prefs.py'      # the teaching choices (2026-12-09): piece size, hints, depth in tutor-prefs.json; GET/POST /api/tutor-settings come from its own install(), called by plugins/ready/tutor-settings, so no patch. Shipped whole and in backend/_where.SHIPPED
    'jarvis_messaging.py'        # draft-only messaging core (2026-12-09): off unless [messaging] enabled is on; nothing calls it yet
    'jarvis_job_hunt.py'         # job-search helper core (2026-12-09): off unless [jobs] enabled is on; nothing calls it yet
    'jarvis_job_shortlist.py'    # job shortlist (2026-12-10): ranks pasted postings; feed parsers only; off unless [jobs] shortlist is set
    'jarvis_job_read.py'         # job page reading (2026-12-11): ONE approval card per page, one guarded GET, a plain-words check; off unless [jobs] enabled is on
    'jarvis_job_files.py'        # job cover letter + Word files (2026-12-11): local model, truth guard, the office card; off unless [jobs] enabled is on
    'jarvis_phone_updates.py'    # progress updates to the phone (2026-12-11): fixed short lines via the owner's own ntfy over Tailscale; off unless [progress_push] enabled is on
    'jarvis_deep_research.py'    # deep research (2026-12-12): a report with sources behind two cards (search words, then pages); local model; on unless [deep_research] enabled is off
    'jarvis_helpers.py'          # helpers (2026-12-19): one long job split into read-only helpers behind ONE card; one after another on the loaded model; on unless [helpers] enabled is off
    'jarvis_photo_search.py'     # photo search (2026-12-12): descriptions of one owner-named photos folder, written on this PC; off unless [photo_search] enabled is on
    'jarvis_reading_log.py'      # what Atlas has already read (2026-12-26): only new or changed things are read; sealed reading-log.db
    'jarvis_chat_notes.py'       # topic notes from saved chats (2026-12-26): off until the owner switches it on (a card)
    'jarvis_mail_notes.py'       # short notes about new email (2026-12-26): off until switched on (a card)
    'jarvis_audio_episode.py'    # audio episodes (2026-12-12): a script and a spoken .wav made on this PC; nothing leaves it
    'jarvis_wake_pc.py'          # wake my PC (2026-12-12): says this PC's network card address for the phone; changes nothing
    'jarvis_private_link.py'     # Tailscale by chat (2026-12-25): says whether it is on and this PC's name; changes nothing
    'jarvis_payments.py'         # booking and buying (2026-12-12): payment switches, the cap, one card per purchase
    'jarvis_prep_facts.py'       # the right fact at the right moment (2026-12-12): saved facts on the 2-minute prep cards
    'jarvis_screen_history.py'   # screen history (2026-12-12): off by default, words only, encrypted, pause and delete
    'jarvis_model_compare.py'    # model comparison (2026-12-10): speed, context accuracy, plain answers, tool use; saved dated; nothing calls it yet
    'jarvis_office.py'           # office helpers core (2026-12-09): off unless [office] enabled is on; nothing calls it yet
    'jarvis_transcripts.py'      # recording transcripts (2026-12-12): one recording into ONE new transcript file beside it, one ask card each; my_files `transcribe`
    'jarvis_file_cleaner.py'     # old screenshots to the Recycle Bin, details kept first; one ask card a lot (2026-12-26)
    'jarvis_screenshot_words.py' # search the words in your screenshots (2026-12-26): a reading-log source, off by default
    'jarvis_screenshot_lock.py'  # screenshots never go to a cloud model (2026-12-27)
    'jarvis_trash.py'            # Atlas's trash bin (2026-12-13): deleted things wait for the owner's keep time; GET/POST /api/trash from its own install(), called by plugins/ready/trash - no patch
    'jarvis_roadmap.py'          # The roadmap (2026-12-16): docs/roadmap in chat and GET /api/roadmap, called by plugins/ready/roadmap - no patch
    'jarvis_sealed_db.py'        # memory lock (2026-12-11, DEF-055): whole-file lock for memory.db; off unless [memory] encrypt is on
    'jarvis_checkin_list.py'     # check-ins you write yourself (2026-12-12): GET/POST /api/checkin-list from its own install(), called by plugins/ready/checkin-list - no patch; off by default, one card to turn on

    'jarvis_promise.py'          # promise reminders (2026-12-13): GET/POST /api/promise from its own install(), called by plugins/ready/promise-offer - no patch; offers a reminder for a promise in chat, only the owner's tap sets one
    'jarvis_offers.py'           # when Atlas speaks up by itself (2026-12-24): GET/POST /api/offers from its own install(), called by plugins/ready/offers - no patch; one offer a day, and a button only types words for the owner
    'jarvis_loose_ends.py'       # loose ends (2026-12-24): GET/POST /api/loose-ends from its own install(), called by plugins/ready/loose-ends - no patch; a quiet list, nothing on it runs or approves anything
    'jarvis_catch_up.py'         # "catch me up on this chat" (2026-12-26): answered in chat and Atlas Live, no route and no patch; the model on this PC, only when asked
    'jarvis_lock_card.py'        # lock private files (2026-12-11): GET/POST /api/lock from its own install(), called by plugins/ready/lock-settings - no patch; one ask card per change
    'jarvis_job_prefill.py'      # job-form prefill core (2026-12-09): Greenhouse only, types never submits; nothing calls it yet
# --- 2026-10-18: the voice-training redesign's one backend module:
# diverse phrases + free speech prompts, four condition rounds,
# live-adaptation rules/caps/re-anchor, per-condition measured
# thresholds and the held-out EER/FRR report. Local numbers only;
# the training screens read state()['training'].
'jarvis_voice_training.py'
    'jarvis_speech.py'           # voice-503.patch; sends the status shape the phone reads
    # --- task controls, notes, power (2026-09-23) ---
    'jarvis_task_control.py'     # task-control.patch
    'jarvis_note_capture.py'     # note-capture.patch
    'jarvis_power_switch.py'     # power-mode.patch
    # --- end task controls ---
    'jarvis_wakeword.py'         # "hey Atlas": jarvis_speech.py calls it for wake-word clips
    'jarvis_token_store.py'      # token-store.patch; the pairing token in Credential Manager
    'jarvis_second_card.py'      # second-card.patch; the second graphics card's switches
    'jarvis_wiki.py'             # wiki.patch; the wiki builder (the second card, or the big model)
    'jarvis_big_model.py'        # big-model.patch; the big model (slow) with colibri, background jobs only
    'jarvis_turn.py'             # voice-turn.patch: Smart Turn, "finished, or only paused?"
    'jarvis_wakebank.py'         # other voices' "hey Atlas" (numbers): the owner's wake-word verifier trains against it
    'jarvis_stopword.py'         # the "stop" word's numbers: jarvis_wakeword.spot_stop, to interrupt Atlas while it talks
    'jarvis_local_http.py'       # HTTP to this PC's own services (Ollama, Joplin, the second card) never through a proxy
    'jarvis_child_env.py'        # what the second Ollama and colibri inherit: an allowlist, so no token or key goes with them
    'jarvis_price_sources.py'    # price radar F2: local SearXNG price mentions + dual-persona steering probe (no route yet)
    'jarvis_price_watch.py'      # "track the price of X" (2026-12-15): one product, several shops, a price history, one alert per drop; a "tell me when" source, one card per watch
    'jarvis_voices.py'           # voices.patch: custom voices (ZipVoice on the processor); jarvis_speech.say() asks it first
    'jarvis_f5_worker.py'        # the better voice (F5-TTS) as its own program on the second card; jarvis_voices.py starts it
    'jarvis_voicestudio.py'      # the VoiceStudio sidecar CLIENT: HTTP to 127.0.0.1:11439 only, stdlib plus this repository's proxy-free opener. No AGPL code, no route, no import of its program, no weights; OFF by default ([voicestudio] enabled = false) and nothing calls it yet - the speaking voice is the next slice. docs/VOICESTUDIO.md
    'jarvis_kokoro.py'           # which Kokoro voice pack is installed (v0.19 or v1.0), its voices BY NAME, the pinned v1.0 download; jarvis_voices.py imports it, no patch. Upgrade: backend\README.md "Upgrade the voice pack to Kokoro v1.0"
    'jarvis_bakeoff.py'          # the voice upgrades' bake-off: the owner runs it by hand (py -3 jarvis_bakeoff.py); nothing imports it
    'jarvis_learning_switch.py'  # learning-asks.patch: turning learning on raises an approval card
    'jarvis_voicebank.py'        # other people's voices (numbers only): the voice check's comparison step, jarvis_voice.cohort_for
    'jarvis_voice_flow.py'       # voice-flow.patch: interrupting by talking, the delay in numbers, the "One moment." clip; jarvis_speech.py calls it
    'jarvis_polish.py'           # Talk-to-type, polished (2026-12-02): this PC's own model tidies what was said, and a spoken "make it shorter" rewrites the last text; jarvis_speech.py calls it, no patch
    'jarvis_voiceprint.py'       # "Write Like Me": how the owner WRITES, measured from his own words, with names and numbers stripped before anything reaches a model. Its own voiceprint.db, every write guarded by jarvis_scrub. plugins\ready\voiceprint names it - NO patch
    'jarvis_mouth.py'            # the animals' mouths timed by Kokoro itself (a "jmth" chunk in say()'s WAV); jarvis_speech.py calls it, no patch. One-time step: backend\README.md "Mouths that match the words"
    'jarvis_chat_log.py'         # chat-history.patch: chat history kept on this PC, encrypted
    'jarvis_paste_guard.py'      # feasibility I115, "Paste guard": masks a pasted password, PIN or one-time code before it is written to the encrypted database
    'jarvis_auto_learn.py'       # auto-learn.patch: facts from the owner's own words saved without a card
    'jarvis_sensitive.py'        # the sensitive-topic check jarvis_auto_learn.py asks: word lists, shapes, the local model
    'jarvis_past.py'             # past-recall.patch: questions about the past also get retired facts, labelled
    'jarvis_entities.py'         # the entity layer's optional local-model pass (off by default); jarvis_auto_learn.py calls it
    'jarvis_profiles.py'         # hardware.patch: the three setups' arithmetic, words and one-line command (no I/O)
    'jarvis_hardware.py'         # hardware.patch: finding the cards, the steps, making a tuned model, measuring
    'jarvis_work.py'             # work.patch: the five work setups, their plain words, and which one to offer (no I/O of its own)
    'jarvis_scrub.py'            # log-scrub.patch: passwords, keys and the token kept out of backend.log
    'jarvis_sqlite.py'           # the one connection class that CLOSES when its `with` block ends, shared by
                                 # jarvis_schedule.py, jarvis_goals.py and jarvis_projects.py (2026-10-08; the
                                 # WinError 32 "schedule.json is in use" failure, fixed by hand three times)
    'jarvis_safe_file.py'        # the one careful read and save for small settings files: a damaged one is kept, never saved over (2027-01-01)
    'jarvis_schedule.py'         # schedule.patch: the one scheduler - timers, alarms, reminders, the to-do list
    'jarvis_quick.py'            # schedule.patch: timers and reminders answered without the AI model
    # PR-S2 (2026-11-30): the ONE "Coming up" read (schedule-upcoming.patch)
    'jarvis_schedule_upcoming.py'
    'jarvis_recent_changes.py'   # "what changed in your last update?" answered from the shipped record (2026-11-07) - generated from CHANGELOG.md + changelog.d/ because the live folder has no CHANGELOG.md; jarvis_quick.py and jarvis_agent.py read it, no patch
    'jarvis_atlas_facts.py'      # the facts a question about Atlas is about (features, changes, live readings), for the model and "what is new since ..."; no patch
    'jarvis_changelog.py'        # the dated "What's new" log both apps show, plus the owner's added skills and plug-ins (jarvis_brain_reads.py, jarvis_atlas_facts.py; no patch)
    'jarvis_settings_registry.py' # "open"/"adjust" any setting by voice or chat, 2026-09-27; jarvis_quick.py (above) calls it, no patch of its own
    'jarvis_setup.py'            # the owner's setup questionnaire (2026-10-20): a guided path through the settings that already exist, through the registry's own setters; setup.patch adds the three routes, nothing new is on by itself
    'jarvis_standby_schedule.py' # the standby schedule ("standby from 01:00 to 07:00"): a kind of job on the one scheduler, no patch
    'jarvis_backoff.py'          # briefing.patch: offers nobody asked for - a few at most, not mid-chat, a "no" heard
    'jarvis_briefing.py'         # briefing.patch: the morning briefing, a kind of job on the one scheduler
    'jarvis_reach.py'            # reach.patch: "What Atlas can reach", written from the settings, never by the model
    'jarvis_owner_check.py'      # owner-check.patch: Windows Hello for risky approvals from this PC, and the approval stamp
    'jarvis_manner.py'           # manner.patch: warm and brief, or plain - the wording of answers only
    'jarvis_personality_creator.py' # chat co-creation of a personality (2026-10-25): drafts with the LOCAL model in the conversation and saves through jarvis_manner; called from jarvis_quick.py, no patch
    'jarvis_antislop.py'         # the Anti-Slop filter (2026-10-28): miqdadbadjuber/anti-slop v3.2.23 (MIT) distilled into one module - a prompt block scoped by the copy/code/ui switches, a deterministic em-dash and code-comment scrub, and a HIGH/MEDIUM/LOW auditor. GET/POST /api/antislop and POST /api/antislop/audit come from its own install(), called by plugins/ready/antislop, so it needs no patch of its own. A cardless preference either way, like the prompt coach
    'jarvis_answer_style.py'     # how a TYPED answer is laid out (2026-11-25, the owner's "if atlas has a long response can it be put with bullet points"): auto / bullets / prose, one file beside manner.json, changed from Settings or through chat, and a note jarvis_agent.py puts just before the newest question - never on a spoken turn. GET/POST /api/answer-style come from its own install(), called by plugins/ready/answer-style, so it needs no patch. Shipped whole and in backend/_where.SHIPPED; the PS 5.1 apply test reports 'jarvis_answer_style.py was not copied in' without this line
    'jarvis_coaching.py'         # the coaching dial and pause (2026-12-12, the owner's self-improvement pick): off / gentle / firm, and a pause for a few days or until resumed, for habit and goal nudges only. GET/POST /api/coaching come from its own install(), called by plugins/ready/coaching, so it needs no patch. jarvis_schedule.py and jarvis_goals.py read it lazily. Cardless either way
    'jarvis_watch_along.py'      # watch a YouTube video together (2026-12-23): follows the captions in step with the video after jarvis_youtube.py's ONE card per link, in memory only. GET/POST /api/watch-along come from its own install(), called by plugins/ready/watch-along - no patch
    'jarvis_view_copy.py'       # view copy (2026-12-26): one locked file of what was ticked, behind one card. GET/POST /api/view_copy come from its own install(), called by plugins/ready/view-copy - no patch
    'jarvis_my_lists.py'        # the PC card for subscriptions and Facebook drafts (2026-12-26). GET/POST /api/my_lists come from its own install(), called by plugins/ready/my-lists - no patch
    'jarvis_story_desk.py'       # the Story desk (2026-12-25): family recordings, transcripts, pages, on this PC only. GET/POST /api/stories come from its own install(), called by plugins/ready/story-desk - no patch
    'jarvis_story_people.py'     # the Story desk's other half: profiles, board, go gently notes, help with asking, the last check
    'jarvis_story_cover.py'      # the Story desk's book cover help: a prompt built from the teller's answers, which the person copies; sends nothing
    'jarvis_story_publish.py'    # the Story desk's print help: a list and a message the owner copies; orders, pays and sends nothing
    'jarvis_story_book.py'       # the Story desk's "See it as a book": the pages laid out as a book, and a PDF saved beside them; sends nothing
    'jarvis_story_typing.py'     # the Story desk's "Type out this page" (2026-12-26): a photo of a handwritten page read by a model on this PC only; nothing is sent
    'jarvis_chat_react.py'       # the face reacting to what you talk about (2026-12-24): reads Atlas's own finished answer by fixed rules and sends one word on the event stream - no route, no patch, no model, nothing kept. jarvis_agent.py and jarvis_face_extras.py read it lazily
    'jarvis_emoji.py'            # emojis in chats (2026-12-26): Atlas's mark, the reply limit and your reaction - fixed rules, nothing kept on disk
    'jarvis_about_card.py'     # the owner-approved "About you" card and the owner-typed style card (2026-12-06): one file beside the memory store, off by default, and not read by any chat yet. Shipped whole and in backend/_where.SHIPPED; the PS 5.1 apply test reports 'jarvis_about_card.py was not copied in' without this line
    'jarvis_self_check.py'     # the learn-you self-check (2026-12-06): up to 40 questions made from the owner's own facts, the memory asked what it would hand the model for each, a numbers-only score file. Run by tools/self_check.py; no route, no screen, no model.
    'jarvis_cloud_check.py'    # the cloud answer check and the what-leaves preview (2026-12-11): pure, no socket. Shipped whole and in backend/_where.SHIPPED; the PS 5.1 apply test reports it was not copied in without this line
    'jarvis_cloud_kinds.py'    # a cloud setting for each kind of help, and "yes for this session" (2026-12-19). Its four /api/cloud/ routes come from install(), called by jarvis_presets.install, so no patch. Shipped whole and in backend/_where.SHIPPED; the PS 5.1 apply test reports it was not copied in without this line
    'jarvis_job_check.py'      # the "is this job real?" check (2026-12-06): pure, no network. Shipped whole and in backend/_where.SHIPPED; the PS 5.1 apply test reports it was not copied in without this line
    'jarvis_repo_rating.py'    # 1-10 ratings for a scanned repo (2026-12-08): pure, no network. Shipped whole and in backend/_where.SHIPPED
    'jarvis_read_aloud.py'       # the automatic read-aloud switch (2026-11-07): ON by default so the big HUD window reads finished answers aloud as before, OFF at once by the Settings switch or by saying "stop reading your replies out loud" in chat or Atlas Live. GET/POST /api/read-aloud come from its own install(), called by plugins/ready/read-aloud, so it needs no patch of its own. No card either way, and a model answer can never toggle it; the private-speech rule still keeps a private answer on screen
    'jarvis_mic_press.py'        # what the mic button does while Atlas is busy (2026-12-21): GET/POST /api/mic-press, installed by plugins/ready/mic-press. A chat change raises one card either way
    'jarvis_local_calendar.py'   # the Atlas-owned local calendar (2026-10-29): the owner's own events in calendar.db, ON when no settings file says otherwise, OFF keeps every row. GET /api/calendar and the three writes come from its own install(), called by plugins/ready/jarvis-calendar, so it needs no patch. The writes are cardless by the owner's 2026-10-29 ruling (one event, no bulk, ids-only audit)
    'jarvis_card_words.py'       # approval-notice.patch: every approval card's plain title, and what Atlas says aloud about a card
    'jarvis_card_summary.py'     # card-prefs.patch (the owner's request of 2026-10-09): the "Start short" / "Always show everything" choice for approval cards - GET/POST /api/card-prefs, kept in card-prefs.json so BOTH apps read the one setting. Cosmetic, so no card either way. The summary's words are jarvis_card_words.py's; this owns the preference and the "what one card shows" rule both apps follow
    'jarvis_card_risk.py'        # the Low/Medium/High rating on every approval card, and the local AI note that can only raise it (2026-12-27); installed by jarvis_card_summary.py
    # --- the tools jarvis_agent.py offers the model ---
    # Each is imported inside a try, so a missing one never stops anything:
    # the tool just answers "unavailable". Copying one in does not switch it
    # on: the model is offered a tool only when [tools].enabled in
    # jarvis-framework.toml names it, and every action it takes still goes
    # through the approval gate.
    'jarvis_research.py'         # tool "github_search": is there already a library for this?
    'jarvis_ui_control.py'       # tool "control_computer": reading and clicking other windows
    'jarvis_android_control.py'  # tool "control_phone": the phone over adb
    'jarvis_app_control.py'      # app-control.patch: the PC side of the phone's accessibility option - one allow-list, ONE plan of one atomic step, ONE change_own_config card, approved step only after the card; OFF by default ([app_control] enabled = false); the two routes answer "switched off" until the Android slice arrives
    'jarvis_browser_control.py'  # tool "browser_control": a real browser, via Playwright
    'jarvis_calendar.py'         # tool "calendar_read"
    'jarvis_email.py'            # tool "email_check"
    'jarvis_mail_mask.py'        # hides one-time codes and sign-in links in everything jarvis_email.py reads
    'jarvis_email_send.py'       # tool "send_email": ONE email per approval card; email-send.patch
    'jarvis_email_draft.py'      # tool "draft_email": ONE draft per approval card, saved to Drafts only, never sent; draft-email.patch
    'jarvis_inbox_tidy.py'       # tool "tidy_inbox": archive, star, mark as read or move to Trash, ONE card listing every email, 10 minutes to Undo, no permanent delete; inbox-tidy.patch
    'jarvis_energy.py'           # what one answer cost the card (jarvis_agent.py records a row at the end of a turn; off by default)
    'jarvis_injection.py'        # the "sneaky instruction" table (jarvis_agent._TurnWatch.took_in turns a hit into a card flag; advisory only)
    'jarvis_notes.py'            # tool "notes_search"; carries the token-in-an-error fix
    'jarvis_home.py'             # tools "home_read" and "home_control": Home Assistant
    'jarvis_search.py'           # tool "web_search" (SearXNG, DuckDuckGo, Exa, Tavily, Brave or DeepSeek) and its settings; web-search.patch
    'jarvis_accounts.py'         # the ADDRESSES of the owner's accounts (mail server, sending server, Home Assistant, CalDAV) in accounts.json beside web-search.json; accounts.patch. ADDRESSES ONLY - never a key, password or token (rule 3)
    # --- Stop everything (2026-09-25) ---
    'jarvis_stop_all.py'         # stop-all.patch: POST /api/stop_all, and the hook other features register with
    'jarvis_tellme.py'           # "tell me when ..." (an email from someone, a device changing): a kind of job on the one scheduler, no patch; NOT a model tool
    # --- focus sessions (focus.patch) ---
    'jarvis_front.py'            # what is in front on this PC: the one front-window reader focus sessions and "Watch with me" share (split out of jarvis_focus.py, 2026-09-28); no patch
    'jarvis_focus.py'            # focus sessions: a timer plus Quiet, drifts named out loud on this PC, counts only
    # --- what asks first (asks-first.patch) ---
    'jarvis_asks_first.py'       # "What asks first": every action and whether it asks; stricter from either app, looser on the PC only; lights without a card
    'jarvis_approval_policy.py'  # 2026-11-05: what needs a card, a second yes or Windows Hello, changed by talking to Atlas, one action and one thing at a time; no patch (jarvis_owner_check.py enforces the extra dimensions)
    # --- folders Atlas may look in (documents.patch) ---
    'jarvis_documents.py'        # "Folders Atlas may look in": the list, the my_files tool (find, search, read PDFs and Word files in parts), the Notion import
    # --- the words in a picture (2026-09-26) ---
    'jarvis_ocr.py'              # reads the words in a picture (and where each one sits) with Windows' own text recognition, on this PC, inside Atlas through the pywinrt packages or else through PowerShell; jarvis_agent.py marks them as outside text; no patch
    # --- screen safety (2026-09-29): secrets in a picture of the screen are painted black before anything reads it ---
    'jarvis_secret_rules.py'     # GENERATED (tools/gen_secret_rules.py): gitleaks's rule data (MIT), what a key, token or password looks like; no patch
    'jarvis_secrets.py'          # finds secrets in the words read from a picture (gitleaks + Presidio patterns, a card must pass the check digit) and works out the black boxes; no patch
    'jarvis_picture.py'          # paints SOLID BLACK boxes on a picture and hands on only a checked one; jarvis_screen.clean_picture is the door; no patch
    'jarvis_chat_picture.py'     # the pictures the owner ATTACHES to a chat get the same black-out (jarvis_screen.clean_picture) before any model sees them; one that cannot be checked is withheld and the answer says so; jarvis_agent.py calls it, no patch
    # --- plug-in programs (MCP), reached only through more_tools("plugins") ---
    'jarvis_mcp.py'              # read-only tools from programs on this PC you list under [mcp]; stdio only; every call asks
    # --- the crisis help line (2026-09-27) ---
    'jarvis_wellbeing.py'        # the word check, the fixed US help message, the note to the model; jarvis_agent.py and jarvis_intake.py call it, no patch needed for the safety behaviour itself
    # --- the smartwatch notifications setting (2026-09-27) ---
    'jarvis_watch_notify.py'     # off by default; ON is one approval card, watch_notifications_enable; OFF is instant
    # --- "Things you can say" (2026-09-27, sayable.patch) ---
    'jarvis_sayable.py'          # sayable.patch: the fixed list of real sentences Atlas answers without the model
    # --- Backups (2026-09-27, backup.patch) ---
    'jarvis_backup.py'           # one locked backup file with a recovery code shown once; restore is one card plus Windows Hello
    'jarvis_backup_auto.py'      # beside jarvis_backup.py: one recovery code, daily backups, extra places (no patch; jarvis_backup wires it)
    # --- music and video control (2026-09-27, media.patch) ---
    'jarvis_media.py'            # media.patch: play/pause/next/previous and "what's playing", no card, no model tool
    'jarvis_play_queue.py'       # "play this, then that, then pause": the PC's play queue; no route, no card
    # --- "tell me when this page changes" (a source of jarvis_tellme.py, no patch of its own) is IN jarvis_tellme.py above
    # --- news headlines in the morning briefing (2026-09-27, news.patch) ---
    'jarvis_news.py'             # news.patch: RSS/Atom feed addresses the owner adds, headlines only, one card per feed
    # --- data health in the preflight (feasibility I97, data-health.patch) ---
    'jarvis_data_health.py'      # do the chat history and memory databases open, is there disk space, do the settings files parse - read-only, WARN never fix
    # --- "Check for tool updates" (tool-updates.patch) ---
    'jarvis_tool_updates.py'     # tool-updates.patch: reports outdated Python packages, Rust crates and pinned GitHub tools; one card ever, never installs anything
    # --- "Who are you?" fixed answers (feasibility I131, 2026-09-27) ---
    'jarvis_identity.py'         # fixed text, no model, no romance; jarvis_quick.py (already SHIPPED, above) calls it - no patch of its own
    # --- "Where this came from" and the quote check (answer-sources.patch) ---
    'jarvis_sources.py'          # answer-sources.patch: each reading tool's own result this turn, by reference; the quote check; GET /api/chat/sources
    # --- the app builder's workspace (2026-09-28, docs/APP-BUILDER-DESIGN.md milestone A) ---
    'jarvis_app_workspace.py'    # app projects, a separate copy per task, one card with the full diff before a merge; runs nothing; no tool yet
    'jarvis_apps.py'             # apps-in-projects.patch: an app inside Projects - its tasks, a task's whole change, Merge (ONE risky card) and Discard; a change is pasted in on the PC only; runs nothing
    # --- "Goals with one card per step" (goals.patch) ---
    'jarvis_goals.py'            # goals.patch: a goal's own plan and weekly check-in; accepting sets up the check-in with no card (a plain repeat); every acting step still asks through ordinary chat
    # --- "One card, several steps" (plan-gate.patch) ---
    'jarvis_plan.py'             # plan-gate.patch: the plan card's own module - SWITCHED OFF until tools/tool_eval's real results clear the bar; see its own docstring
    # --- reading phone notifications (2026-09-28, phone-notifications.patch) ---
    'jarvis_phone_notifications.py'  # off by default; ON is one approval card, phone_notifications_read; OFF is instant; never sees a notification's own text
    # --- the Brain upgrades (2026-09-28, brain-reads.patch) ---
    'jarvis_brain_reads.py'      # brain-reads.patch: GET /api/history/search, /api/memory/fact-history, /api/memory/conversation-facts and /api/pc/help, reads for the apps only
    # --- the read-only App lock / hidden-lists hook (Q1, 2026-10-20) ---
    'jarvis_private_view.py'     # the one hook the three private-view reads merge with: a request's app_locked/hide_memory_lists can only ADD withholding, never unlock; absent means unlocked in-process; the live HUD must eventually pass its state
    # --- "remind me next time I talk about X" and "ring my phone" (2026-09-28) ---
    'jarvis_next_time.py'        # a reminder with no time of its own, brought up beside the question; a kind on jarvis_schedule.py, no patch
    'jarvis_find_phone.py'       # "ring my phone": ONE ring_phone event the phone rings for, no card, no patch
    # --- smarter memory dates, "Where did I put ...?" (2026-09-28) ---
    'jarvis_places.py'           # "where is my passport?" answered from the places the owner said, no model; jarvis_quick.py and jarvis_auto_learn.py call it, no patch
    'jarvis_tidy.py'             # the overnight tidy: "Still true?" / "Which is true now?" review cards only, on the one scheduler, only while its switch is on; no patch
    # --- Today cards (2026-09-28) ---
    'jarvis_today.py'            # the owner's own words on the Today part of both apps, at a time on chosen days; a kind on jarvis_schedule.py, no card, no patch
    'jarvis_photo_remind.py'     # "Photo to reminder": the dates in a picture, read on this PC and PROPOSED, never set by itself (photo-reminder.patch)
    'jarvis_spotted.py'          # a date seen in an email or picture, offered for the calendar (2026-12-26); jarvis_agent.py calls it, no patch
    # --- "PC help" (2026-09-28, no patch of its own) ---
    'jarvis_pc_help.py'          # "why is my PC slow?", "how full is my disk?" and three more, read-only, no model; GET /api/pc/help through jarvis_brain_reads.py
    # --- Read-only PC facts (2026-10-31, no patch of its own) ---
    'jarvis_pc_facts.py'         # the same readers as PC help, put together for the chat answers about disk/RAM/CPU/GPU/uptime/current model; jarvis_agent.py calls it (wave-2 PC-stats lane; the same entry is in backend/_where.py's SHIPPED list)
    # --- Tutorials and the FAQ (2026-10-05) ---
    'jarvis_tutorials.py'        # the owner's own request: one catalogue for both apps and the reading progress kept on the PC (tutorials.patch); no gate line, no card, no tool
    # --- "Smarter answers" (2026-09-28, no patch of its own) ---
    'jarvis_claims.py'           # "I've done it" when nothing was done: one plain line at the end of the answer; jarvis_agent.py calls it
    'jarvis_verify.py'           # the post-answer check-and-retry (2026-12-08): one local-model look at an answer, off unless [verify] post_answer is shadow or on; jarvis_agent.py calls it
    # --- "Bring in chats from ChatGPT, Claude or Gemini" (2026-09-28) ---
    'import_history.py'          # the old-chats importer itself; still runs from this repository on the command line too
    'jarvis_history_import.py'   # history-import.patch: the Brain's button runs import_history.run() in the background; every fact waits for a yes
    # --- "Widgets you describe" (2026-09-28, no patch of its own) ---
    'jarvis_widgets.py'          # a widget as a small checked description (never code): the model's JSON from a fixed menu; /api/widgets routes, switched on by jarvis_brain_reads.py
    'jarvis_visuals.py'          # visual cards, step 1: the closed menu and checker for a flashcards / chart / flowchart / quiz / steps description the model writes (never code); no route or screen yet, off behind [visuals] enabled
    # --- "Notification styles you describe" (2026-10-30, no patch of its own) ---
    'jarvis_notification_styles.py'  # a CLOSED look for the phone's notifications (never a layout or a colour value): the model's JSON from a fixed menu; /api/notification-styles routes, switched on by jarvis_brain_reads.py
    # --- talking to an AI chatbot for the owner (2026-09-28): the core and the Gemini adapter; routes in chatbot-routes.patch, the gate's _RISK line in chatbot.patch ---
    'jarvis_chatbot.py'          # the driver, the last check before every message, one card per conversation
    # --- Projects, build steps 1 and 2 (projects.patch, 2026-09-28) ---
    'jarvis_projects.py'         # projects.patch: projects, life benchmarks and their numbers, projects.db; jarvis_quick.py (already SHIPPED) calls it for "log 5 km run"
    'jarvis_repomap.py'          # a READ-ONLY repository map of a project's folder (2026-11-05): names and signatures ranked for a question, packed to a token budget; no patch, no route of its own (the project store's table answers GET /api/projects/<id>/map), no model, no write
    'jarvis_forecast.py'         # the pure finish-time range ("about 6 to 9 weeks") jarvis_projects.py and jarvis_goals.py read; no patch (JARVIS-API section 101)
    'jarvis_chatbot_gemini.py'   # the Gemini website adapter: a visible browser window, typed at a person's pace, stops at any captcha or sign-in page; needs Playwright (not installed by this script)
    'jarvis_chatbot_routes.py'   # chatbot-routes.patch: GET /api/chatbot/status, POST /api/chatbot/start (ONE card), /stop and /limits (a new card)
    # --- more chatbot websites, in a visible window the same way (2026-09-28, "the chatbot driver becomes versatile"); reached through chatbot-routes.patch ---
    'jarvis_chatbot_web.py'      # what every website adapter shares: the visible window, the typing, the host lock, every "needs you" page, sign-in and self-check; jarvis_chatbot.py loads it, and it loads the site files below
    'jarvis_chatbot_chatgpt.py'  # ChatGPT (chatgpt.com): a thin site file - its selectors, host and words; its own profile and spare account
    'jarvis_chatbot_claude.py'   # Claude (claude.ai): a thin site file
    'jarvis_chatbot_copilot.py'  # Microsoft Copilot (copilot.microsoft.com): a thin site file
    'jarvis_chatbot_perplexity.py' # Perplexity (www.perplexity.ai): a thin site file; its listed sources are read as text, never opened
    'jarvis_chatbot_deepseek.py' # DeepSeek (chat.deepseek.com): a thin site file
    'jarvis_chatbot_grok.py'     # Grok (grok.com): a thin site file
    'jarvis_chatbot_lechat.py'   # Le Chat by Mistral AI (chat.mistral.ai): a thin site file
    'jarvis_chatbot_metaai.py'   # Meta AI (www.meta.ai): a thin site file
    'jarvis_chatbot_terms.py'    # what each chatbot's terms say, and the warning switch on its card
    'jarvis_chatbot_taught.py'   # websites the owner teaches Atlas by clicking in the window (py -3 jarvis_chatbot_taught.py teach <address>)
    'jarvis_chatbot_chatgpt_plan.py' # Sign in with ChatGPT: the chatbot driver on the owner's own Plus or Pro plan
    'jarvis_chatbot_ask.py'      # "ask Gemini what ..." from chat or Live: the same one card
    'jarvis_chatbot_api.py'      # the API adapters (OpenAI, DeepSeek, Mistral, xAI, OpenRouter, Groq): a key from Credential Manager, sent to that one host only; no key, no conversation
    'jarvis_chatbot_limits.py'   # chatbot-limits.patch: the monthly money limits and the price list, set from the PC's app - a raise is ONE card plus Windows Hello, a lowering and a price correction are not; GET/POST /api/chatbot/money, PC only
    'jarvis_chatbot_local.py'    # "a second AI on this PC": another Ollama model, loopback only, never a cloud model; one card allows only the everyday model, two cards any model on the second card
    'jarvis_cloud_settings.py'   # the hybrid/cloud settings from chat (2026-11-18): the chosen service, the standing escalation switch and the monthly cap are read from the PC's own files (cloud-choice.json, escalate-cloud.json, chatbot\api-money.json) and answered with the file and its date; a change goes through jarvis_presets.apply_cloud / cloud_escalate or jarvis_chatbot_limits.change - the same cards the Presets menu and the money route raise - so no route and no write of its own; jarvis_quick.py calls it
    'jarvis_cloud_lessons.py'    # cloud answers kept as lessons (2026-12-08): off by default, its own switch (ON raises one card); a cleaned copy of a cloud question and answer kept on this PC only, never from a private or outside-text chat; looked up later as a hint; sends nothing; jarvis_quick.py calls it
    'jarvis_cloud_review.py'     # cloud review for complex changes (2026-12-18): one bounded, per-review carded review of a complex or risky change; the cloud gets only the redacted diff, changed-file list, test results and review question the card shows and returns findings only; the local model applies every edit and runs every test; no route, no key store, no new gate row
    # --- looking at the screen (2026-09-28/29): the session rules, the Windows readers and the routes (screen.patch) ---
    'jarvis_screen_win.py'       # the Windows half of "Look at this" and "Watch with me": what is in front (password box, capture protection, lock), the picture (in memory, never on disk) and the window's own text; copied before jarvis_screen.py
    'jarvis_screen.py'           # "Look at this" and "Watch with me": session states, pause rules, caps, the Never look at list, GET/POST /api/screen and /api/screen/never-look (screen.patch)
    'jarvis_screen_picture.py'   # slow picture mode for one graphics card: a small picture model on the PROCESSOR in its own copy of Ollama; off by default, ON is one card, OFF is instant; secrets blacked out first or no picture; GET/POST /api/screen/picture (routes in jarvis_screen.py, gate lines in screen-picture.patch)
    # "look at this" can hand back the CLEANED picture of the look, for the question box
    # (the owner's decision of 2026-10-07, .dsh-scratch/SCREEN-ATTACH-DESIGN.md;
    # screen-attach.patch installs its wrapper round jarvis_screen.py's route). It takes
    # no picture of its own: the look is jarvis_screen.Screen._grab's, in its one order,
    # and the bytes handed on are jarvis_picture.clean's own output - never the capture.
    'jarvis_screen_attach.py'
    # --- the headless browser, Obscura (2026-09-29, browser-engine.patch) ---
    'jarvis_obscura.py'          # the driver for Obscura, a browser with no window: started over standard input/output (no port), --stealth always, no proxy, allow-listed tools only, one program at a time, hard limits; the owner's install line and check
    'jarvis_browser_engine.py'   # which browser Atlas uses (visible or headless), the switch (off by default, ON is one card), the mode rule, GET/POST /api/browser/engine (browser-engine.patch)
    'jarvis_form_review.py'      # "fill in the form, show me, then send it": the second card (browser_form_submit), the picture of the page held in memory only while that card waits, GET /api/form-review/picture (form-review.patch)
    'jarvis_web_tasks.py'        # jobs on a website, start to finish (2026-12-20): search then book, logins for named websites, tools turned on for a request - each its own [web_tasks] switch, off by default
    'jarvis_adblock.py'          # ads and trackers blocked in Atlas's browser (2026-12-27): per-site switch, reload-without-blocking when a site breaks; shares /api/browser/engine
    'jarvis_chatbot_compare.py'  # "Ask several and compare": 2 or more chatbots, ONE card listing every one, one after another, ONE summary; routes in jarvis_chatbot_routes.py
    # --- Atlas Live (2026-09-28): talking back and forth; the camera off until the second card passes the photo test ---
    'jarvis_live.py'             # the Live session (start, stop, time limit, quiet, pauses), the source=live rules jarvis_speech follows, GET/POST /api/voice/live (live.patch)
    'jarvis_live_photo_test.py'  # the camera's photo test: run once, when the 12 GB card is in; a pass is what lets the camera switch appear on the phone
    'jarvis_live_stream.py'      # the phone's persistent Live stream (Slice G/G2): the minimal RFC 6455 transport behind `[live] stream` (OFF by default) on the frozen /api/live/stream route; no audio is read while the switch is off
    'jarvis_live_turn.py'        # one whole turn over that stream (Slice G/G2b): one WAV in -> the one-shot hear() check -> the PC's own /api/chat over 127.0.0.1 (message marked live) -> say() -> 16 kHz PCM frames out; the speech hand-off is whole-WAV for now (first-fragment TTS streaming is a later phase)
    'jarvis_live_errands.py'     # Live errands (2026-12-19): "in the background, ..." in Live starts a job that keeps running after the owner stops talking - the PC's own /api/chat over 127.0.0.1 with the app's token, its status (working / waiting for your tap / done) in GET /api/voice/live; no patch, jarvis_live.install answers its `do` values
    'jarvis_live_cloud.py'       # Atlas Live's cloud and speak-up options (2026-12-19): four settings, the one card toward more cloud, the free-brain service order, what leaves the PC; routes via jarvis_live.install; Live turns do not call it yet
    'jarvis_live_gemini.py'      # Gemini's free Live voice relayed through the PC (2026-12-19): the hand-rolled TLS WebSocket client to the one pinned Google host, the key in Credential Manager (command line only), the one live_cloud_voice card, the privacy guard on what Google heard; Live turns do not open it yet
    'jarvis_live_speak_up.py'    # Atlas speaking up on its own in Live (2026-12-19): one short JSON judge on the PC's loaded model at a mid-thought pause, cooldown and per-window cap, the PC's own urgent things only for cutting in; Live turns do not call it yet
    'jarvis_live_cloud_tools.py' # "the cloud asks, this PC runs" for Live (2026-12-19): the clean round request to Live's free service, the tools its results setting allows, the per-result card in "any result, after a card"
    # --- "Forget a time frame" (2026-09-28): a checked list, ONE card, 10 minutes to undo ---
    'jarvis_forget_range.py'     # forget-range.patch: GET/POST /api/memory/forget_range, /preview and /undo; jarvis_quick.py (already SHIPPED) calls it for "forget what you learned last week"
    # --- "Chat with customer support for me" (2026-09-28): Groupon first; the details card, an offer card per offer, identity checks and "are you a bot?" handed to the owner ---
    'jarvis_support.py'          # the support chat's rules: the details card, the last check before every message, offers, the transcript; routes in jarvis_chatbot_routes.py, risk lines in support-chat.patch
    'jarvis_support_widget.py'   # the support window on the chatbot websites' shared base: the company's help page, its chat widget (Zendesk, Intercom, LivePerson, Gorgias, Freshchat, Salesforce, unbranded); needs Playwright (not installed by this script)
    # --- "Solve it here" (2026-09-28): a captcha or sign-in page handed to the owner's phone ---
    'jarvis_handoff.py'          # one picture at a time of the ONE paused browser window, and the owner's own taps and typing to it, only while paused there; routes in jarvis_chatbot_routes.py
    'jarvis_handoff_mode.py'     # how long that hand-off stays on offer (the owner's OWN setting of 2026-10-08): "Stop early" by default, or keep offering it for the full 15 minutes - choosing THAT is one card on the PC with Windows Hello; route in jarvis_chatbot_routes.py, gate lines in handoff-mode.patch
    'jarvis_handoff_front.py'    # what a captcha does about its browser window (the owner's OWN setting of 2026-10-09): leave it exactly where it is by default, or bring it to the front - choosing THAT is one card on the PC with Windows Hello; route in jarvis_chatbot_routes.py, gate lines in handoff-mode.patch
    'jarvis_docker.py'           # the first Docker integration (the owner's request of 2026-10-09, docs/DOCKER-INTEGRATION-DESIGN.md): list the containers on Atlas's OWN list (today SearXNG, the default search provider) and start or stop one. It cannot create or pull: a start is refused unless the pinned image is ALREADY on this PC, and a container that is not ours (wrong image, a port beyond loopback, or privileged) is never touched. Start is one card; stop is instant. Its routes are installed by docker.patch
    # --- the sun, the moon and the weather behind the animals (2026-09-28, sky.patch) ---
    'jarvis_sky.py'              # sky.patch: GET/POST /api/sky - show the sun and moon, the town (PC only), the weather source (Open-Meteo ON is one card)
    'jarvis_sky_places.py'       # the towns jarvis_sky.py finds a place in, carried on this PC (GeoNames, CC BY 4.0) - never looked up online
    # --- Animal options (2026-09-28, animal.patch) ---
    'jarvis_animal.py'           # animal.patch: GET/POST /api/animal - "Keep the animal still" and the behaviour switches, shared by both apps, no card
    'jarvis_face_extras.py'      # the Face studio (2026-12-22): GET/POST /api/face-extras - what the face wears, its place, the holidays, hanging out, the helpers; installed by jarvis_animal.py's own routes (animal.patch), no card
    'jarvis_face_ask.py'         # the Face studio in everyday words (2026-12-24): changes and reads every face option, the animal switches and the calm colors, typed and in Atlas Live; no route, no card
    # --- pairing a phone by QR code, a key per device (2026-09-28, devices.patch) ---
    'jarvis_devices.py'          # devices.patch: every request's key checked (a device key never falls back to the shared one), the registry of key hashes, ONE pairing at a time, the pair_device card (PC only, Windows Hello), Remove and Retire
    'jarvis_browser.py'          # a browser with no app (an iPad): the sign-in page, mesh names, and https only if the owner made a certificate
    # --- "Share a copy" (2026-12-26) ---
    'jarvis_send_copy.py'        # one chat, note, project summary or story page, line by line with private things marked, saved or copied by the owner; pasted replies kept encrypted. GET/POST /api/share/*, its own install(), called by plugins/ready/send-copy - no patch, no card, nothing sent
    # --- "Quiz me on a text" (2026-09-30, quiz.patch) ---
    'jarvis_quiz.py'             # quiz.patch: questions written from a pasted text and answers marked against the passage, by the local model only; in memory only, no card, never learned from
    # --- Study P1 (2026-12-02) ---
    'jarvis_study_notes.py'      # code-verified study notes and deterministic chapters; engine only until PR-ST2 wires the routes; no network, no model call, no file written
    'jarvis_quiz_tool.py'        # "quiz me" in chat and Live: starts, marks and finishes a quiz on notes, a video or a text through jarvis_quiz; engine only until its tool is wired; no file written, nothing learned
    'jarvis_vault_graph.py'      # reads an Obsidian vault as plain files and knows how its notes link (backlinks, orphans, broken links); read-only, no network, no model call, no file written
    'jarvis_vault_find.py'       # finds notes in an Obsidian vault by meaning as well as words, using the existing local meaning model (words alone when it is missing); read-only, no network, keeps derived numbers in vault-meaning.db
    'jarvis_note_tasks.py'       # the to-dos in your Obsidian notes (unticked boxes, and suggested ones read by the model on this PC); read-only
    'eval_quiz_grader.py'        # run by hand on the PC: checks the quiz's marking against the real local model and writes quiz_grader_results.json beside jarvis_quiz.py (quiz_grader_cases.json is copied in step 3b)
    # --- "Review decks" (2026-09-30, decks.patch) ---
    'jarvis_decks.py'            # decks.patch: kept quiz questions studied again on a spaced schedule (py-fsrs), sealed in study.db under their own key; the owner rates each card, no model is called; the one quiet `review` scheduler kind
    'jarvis_study_record.py'     # the Study tab's sealed record of finished quizzes (day, source, right out of total, questions missed); advice is plain code; no network, no model call
    # --- "Spending summaries" (2026-09-30, spending.patch) ---
    'jarvis_spending.py'         # spending.patch: totals from a bank CSV/Excel export the owner dropped in a listed folder (the my_spending tool), a table shown on screen only, the layout box (PC only) and the categories; every number from code, the model's one sentence checked against the table
    'jarvis_money_parse.py'      # money, dates and bank-file headers read exactly (Decimal, whole cents); shared by jarvis_spending.py and the retirement what-if to come
    # --- "Subscription list" (2026-12-26) ---
    'jarvis_subscriptions.py'    # the owner's own list of subscriptions, said in chat: price, renewal date, how to cancel, whether signing in worked; renewal reminders are ordinary repeating reminders. No patch, no route, no network
    # --- "Facebook draft and reminder" (2026-12-26) ---
    'jarvis_post_drafts.py'      # a Facebook post kept ready and an ordinary reminder to make it; Atlas posts nothing. No patch, no route, no network
    # --- "Retirement what-if" (2026-09-30, retirement.patch) ---
    'jarvis_retirement.py'       # retirement.patch: a simplified what-if from numbers the owner typed - 10,000 made-up futures with a fixed seed, answered only as ranges, the disclaimer added by code; plain Python, no numpy; screen-only money
    # --- "Activity heatmap and balance chart" (2026-09-30, progress.patch) ---
    'jarvis_progress.py'         # progress.patch: 12 weeks of days shaded by steps ticked and numbers logged, and a 3-to-8 area balance chart the owner picks; every number from code, no streak, no total score; NOT a model tool (a test fails if anything imports it)
    # --- "Which card draws the pictures" (2026-10-10, picture-card.patch) ---
    'jarvis_picture_card.py'     # picture-card.patch: the three ways of running a picture-maker beside the everyday chat (pictures on the 12 GB card with the chat stepping aside; on the 12 GB card with the chat moved to the 8 GB card; small pictures on the 8 GB card with the chat untouched) - each its own switch, ALL OFF until the owner turns one on; it draws nothing, starts nothing and is not a model tool; the card is pinned by UUID from nvidia-smi and never by index
    # --- "Topic controls" (2026-09-30, topics.patch) ---
    'jarvis_topics.py'           # topics.patch: per-topic mode (Learn and use / Use but don't learn / Learn but don't use / Off) - tables in memory.db, sorting by fixed rules with the local model only as an opt-in suggestion, one card (topic_loosen) for turning a private topic back on; the filter itself lives in the rebuilt jarvis_memory.py
    'jarvis_referee.py'          # referee.patch: "This looks done - tick it?" - one card per goal step whose number reached its target, at most three a day, no model, only the owner's tap ticks; a second-card switch (id referee)
    'jarvis_tag_suggest.py'      # tag-suggest.patch: "Suggest tags overnight" - the local model may suggest a tag for a few untagged chats a night, each a card (chat_tag_suggest), filed only on a tap; off by default, turning it on is one card (chat_tags_suggest_on)
    # --- "Quiz me on a YouTube video" (2026-09-30, youtube.patch) ---
    'jarvis_youtube.py'          # youtube.patch: ONE card per YouTube link (youtube_captions_read), then the caption text only is fetched (youtube-transcript-api) and quizzed on as outside text; breaks YouTube's terms, may be blocked; never video or audio
    # --- "Grade this better" (2026-09-30, quiz-cloud.patch) ---
    'jarvis_quiz_cloud.py'       # quiz-cloud.patch: ONE card per request (quiz_cloud_grade) listing exactly what leaves the PC, then one message to the cheapest set-up cloud service (jarvis_chatbot_api.py); never for a private quiz or after a crisis answer
    # --- "Read this page out loud" (2026-10-05, readpage.patch) ---
    'jarvis_readpage.py'         # readpage.patch: the model's read_web_page tool - ONE card per address (read_web_page, tier ask, risky: the PC contacts that one site), then ONE plain GET and the words a reader would see, handed back as outside text; never a link on the page, never a second page, no new dependency
    'jarvis_shared_chat.py'      # shared AI chats: a Gemini, ChatGPT or Claude share link read once through the page reader's own card and GET, its turns shown so Atlas carries on from it (2026-12-15)
    'jarvis_readpages.py'        # the model's read_web_pages tool - up to three addresses behind ONE card (read_web_pages, tier ask, risky), the same guarded fetch as read_web_page; never a link on a page, never a fourth page, no new dependency
    'jarvis_webarchive.py'       # the model's web_archive tool: an old or deleted page from the Wayback Machine, ONE card per lookup (web_archive, tier ask), archive.org only, no new dependency
    # --- "Show or hide menus" (2026-09-30, no patch) ---
    'jarvis_menus.py'            # the menus both apps may hide or fold, the feature groups, the never-hideable list and the words; jarvis_quick.py (already SHIPPED) calls it for "hide the finance menu" - no patch, no route, no card
    # --- Voice and chat control of Atlas's own screens (2026-12-30, no patch) ---
    'jarvis_own_screen.py'       # "close that", "scroll down", "type ...", "press History" on Atlas's own screens; jarvis_quick.py (already SHIPPED) calls it - no patch, no route, no card, no model tool
    # --- "open Notion", "open settings", "open Atlas settings" (2026-10-10, the owner's request; no patch) ---
    'jarvis_open.py'             # which app, Windows panel or Atlas Settings section the owner's own words name; jarvis_quick.py (already SHIPPED) calls it - no patch, no route, NO card, and no model tool, like jarvis_media.py
    # --- Per-model thinking levels (2026-10-01, Section 5.5) ---
    'jarvis_thinking.py'         # thinking.patch: setting per model (everyday, second, third), capabilities check, voice fast override, plain words (no card)
    # --- The page `GET /` serves (2026-10-07) ---
    # Not a module: jarvis_hud.py reads it from its own folder at request time,
    # so it has to sit beside the server. It was in the base and in neither
    # SHIPPED list, so the patcher never copied it and the backend answered
    # `GET /` with 500 "jarvis_hud.html is missing from this folder" - which is
    # why the desktop app had never connected on the owner's PC and fell back to
    # its demo data. test_shipped_modules.py keeps this list and _where.py's
    # SHIPPED in step.
    'jarvis_hud.html'            # the HUD page itself: the server hands it to a browser at GET / - no patch, no route of its own
    # --- The page's own files: the stylesheet, the fonts and the modules (2026-10-23, PWA Slice 3a) ---
    # Not modules either: jarvis_hud.py's STATIC_ASSETS whitelist (a closed
    # world, no directory serving) reads each from its own folder at request
    # time, so each has to sit beside the server. Until they did, the page
    # loaded in a browser and every stylesheet, font and module behind it was
    # a 404 - the HUD was half-dressed and its shell modules never mounted.
    # `static/` is where this repository keeps them; the patcher flattens each
    # entry to its leaf name (static/theme.css -> theme.css beside
    # jarvis_hud.py), which is exactly the name the whitelist reads. The page's
    # real copies live in jarvis-desktop/src/, and backend/test_hud_static.py
    # fails if these copies drift from them.
    'static/theme.css'
    'static/fonts.css'
    'static/chakra-petch-400.woff2'
    'static/chakra-petch-500.woff2'
    'static/chakra-petch-600.woff2'
    'static/chakra-petch-700.woff2'
    'static/ibm-plex-mono-400.woff2'
    'static/ibm-plex-mono-500.woff2'
    'static/ibm-plex-sans-400.woff2'
    'static/lane-warning.js'
    'static/hud-actions.js'
    'static/hud-safety.js'
    'static/hud-edit.js'
    'static/hud-chat-layout.js'
    'static/hud-presets.js'
    # The History sidebar (2026-10-27): the page loads it with a plain
    # `<script src="hud-history.js" defer>`, so it has to sit beside the
    # server too (served at /hud-history.js) or a browser HUD loses the
    # button silently. backend/test_hud_static.py fails if this copy drifts
    # from jarvis-desktop/src/hud-history.js.
    'static/hud-history.js'
    # ... and the one module it imports (2026-10-27): the row-action table it
    # shares with the Brain's History tab. A browser HUD fetches it from beside
    # the server too, so a deploy that left it out would load the sidebar's
    # script and then fail to load the module it needs - no panel at all.
    'static/history-actions.js'
    # The shared invoke budget (2026-10-28): hud-presets.js imports it, so it
    # has to sit beside the server (served at /invoke-budget.js).
    'static/invoke-budget.js'
    # The Galaxy's looks (2026-10-27): the HUD's look switcher loads this module
    # with a dynamic import(), so it has to sit beside the server (served at
    # /galaxy-presets.js) like the modules above. backend/test_hud_static.py
    # fails if this copy drifts from jarvis-desktop/src/galaxy-presets.js.
    'static/galaxy-presets.js'
    # The Galaxy's 3D cosmos (2026-10-27): the engine the page imports when it
    # draws a look in 3D, served at /galaxy-cosmos.js beside the server like the
    # modules above. backend/test_hud_static.py fails if this copy drifts from
    # jarvis-desktop/src/galaxy-cosmos.js.
    'static/galaxy-cosmos.js'
    'static/private-speech.js'
    'static/face-voice.js'
    'static/face-moments.js'
    'static/face-music.js'
    'static/face-life.js'
    'static/face-life.css'
    'static/face-tuning.js'
    'static/animal-shared.js'
    'static/hud-layout.js'
    'static/hud-layout-store.js'
    # PWA Slice 2 (2026-10-23): the browser bridge the HUD page loads with a
    # <script src>. It lives with the page's other files, so it ships with them
    # and lands flattened beside jarvis_hud.py, which serves it at
    # /hud-web-bridge.js. backend/test_hud_static.py fails if it drifts.
    'static/hud-web-bridge.js'
    # PWA Slice 3b (2026-10-23): the manifest the page head links, the
    # service worker the bridge registers in a secure context, and the
    # home-screen icons the manifest names. All five are read beside
    # jarvis_hud.py by the STATIC_ASSETS whitelist, like the files above.
    'static/manifest.webmanifest'
    'static/sw.js'
    'static/jarvis-180.png'
    'static/jarvis-192.png'
    'static/jarvis-512.png'
    # The browser HUD's face (2026-10-25, the owner's decision: serve it). The
    # HUD page's #reactor iframe asks for faces.html, which this server used to
    # 404; the page and the eleven scripts it loads are shipped beside
    # jarvis_hud.py now, read by the STATIC_ASSETS whitelist like the files
    # above. backend/test_hud_static.py pins each to its desktop copy.
    'static/faces.html'
    'static/faces-spec.js'
    'static/face-pace.js'
    'static/critter-pose.js'
    'static/critter-owl.js'
    'static/critter-otter.js'
    'static/critter-monkey.js'
    'static/critter-robot.js'
    'static/critter-cubs.js'
    'static/critter-council.js'
    'static/critter-music.js'
    'static/face-scene.js'
    'static/critters-wear-gen.js'
    'static/face-studio.js'
    'static/face-studio.css'
    'static/critters-gen.js'
    'static/critters-council-gen.js'
    'static/lipsync.js'
    'static/sky.js'
    'static/season.js'
    'static/face-words.js'
    'static/jarvis-link.js'
    'static/card-words.js'
    'static/replace-confirm.js'
    'static/card-risk.js'
    'static/status-art.js'
    'static/motion.js'
    # The answer formatter the page imports (2026-12-01).
    'static/markdown.js'
    # The HUD's offline 3D library (2026-10-27): three.js r128, the official
    # MIT build the owner-approved "exact Gemini cosmos" port draws with, so
    # the HUD never loads a CDN. Vendored NOW and served LATER: it is not a
    # STATIC_ASSETS key yet and no page loads it - the port PR adds the page's
    # <script> and the key together, because backend/test_hud_static.py
    # refuses a whitelist entry nothing loads. Shipping it now is the asset
    # plumbing only; backend/test_vendored_three.py pins its bytes.
    'static/three.min.js'
    # The owner's trained "Hey Atlas" wake-word head (2026-11-25). Not a
    # module either: `jarvis_wakeword.py` reads it from its OWN folder at load
    # time (`shipped_model_dir()`), so it has to sit beside the server for a
    # PC to hear "Hey Atlas" without downloading anything. Flattened to its
    # leaf name like the static files, which is the name the module reads.
    # `[voice] wake_phrase = "hey_atlas"` is the shipped default in
    # `rebuilt/jarvis-framework.toml`, so a fresh install uses it. An existing
    # PC's own file is never overwritten (step 4 above), so an update never
    # re-points a working PC; moving it is that one line, by hand.
    'wakeword/hey_atlas.onnx'
    # --- The five the base carried but this list did not (2026-10-07) ---
    # All five were already in jarvis-backend/ and a SHIPPED module imports each,
    # but none was listed here and no patch delivered any of them - so a backend
    # built from the published base imported a shipped module that imported a
    # file the repository never handed over. test_shipped_modules.py keeps this
    # list and _where.py's SHIPPED in step. See .dsh-scratch/UNSHIPPED-MODULES-REPORT.md.
    'jarvis_arbiter.py'          # the one place that decides whether to interrupt the owner: an attention budget, overflow drained into one daily digest; jarvis_hud.py and jarvis_watch.py import it - no patch
    'jarvis_ledger.py'           # a tamper-evident append-only record of what the assistant did, hashing metadata only so integrity and forgetting do not cancel out; jarvis_hud.py imports it - no patch
    'jarvis_watch.py'            # "tell me what's new on GitHub for the things I care about": pull not push, a repo page treated as text from a stranger; jarvis_hud.py and jarvis_settings_registry.py import it - no patch
    'jarvis_tripwire.py'         # a smoke test for a model swap, deliberately not an eval suite; jarvis_models.py imports it - no patch
    'jarvis_structured.py'       # makes a malformed tool call structurally impossible via Ollama's `format` JSON Schema; jarvis_extract.py imports it - no patch
    # Pulled in by the five above: jarvis_arbiter and jarvis_watch import
    # jarvis_jobs, and jarvis_watch imports jarvis_content_risk.
    'jarvis_jobs.py'             # Long Fuse: work that outlives the conversation; imported by jarvis_arbiter.py and jarvis_watch.py - no patch
    'jarvis_limits.py'           # The limits and frequencies the owner can change: ONE table and ONE route (limits-settings.patch) for the numbers that were readable and unchangeable - the undo window, jobs at once, what counts as news from a watched project, study questions a day, the new-conversation window, and whether a model looks for people and things in what the owner saves. Writes ONE line of jarvis-framework.toml, atomically, keeping its comments; raising a number that lets Atlas do more raises ONE approval card first, and turning one down is instant - no patch
    'jarvis_content_risk.py'     # one pipeline for text that arrived from outside; imported by jarvis_watch.py - no patch
    # --- The job list (2026-10-08, tasks.patch, JARVIS-API section 118) ---
    'jarvis_tasks.py'            # Work that outlives one chat turn. tasks.db holds tasks, runs, run-events, actions and a memo; a lease makes a crashed job be picked up again and never run twice at once, a checkpoint follows every step, an interrupted send becomes outcome_unknown rather than a failure to retry, an idempotency key makes one request make one action, and a card's decision must carry the hash of the words that were shown. Local SQLite, standard library only, no network, no child process, approves nothing
    'jarvis_prompt_coach.py'  # "Coach this": what is missing from a prompt the owner is about to send. Advice only - it sends nothing, runs no tool, raises no card, keeps nothing, and checks the model is on this PC before building the request; prompt-coach.patch wires its one route
    'jarvis_notify_prefs.py'  # This PC's own notification choices - which of ITS toasts fire and the quiet hours around them - in the OWNER'S SETTINGS FILE instead of one webview's localStorage, so the phone can change them too (the owner's decision, 2026-10-08). Owns the [notifications] table: five switches and two clock times, refused in plain words, written one line at a time and atomically, never logged. jarvis_limits.py rides the same seven values as rows and calls its check_time for the two times - no patch and no route of its own
    # --- Drop-in modules (feat/plug-and-play-modules) ---
    'jarvis_plugins.py'          # plugin-loader.patch adds the ONE startup call; after that a feature whose only wiring was such a call is a folder in jarvis_plugins\ beside jarvis_hud.py - added, removed or switched off without touching the core. Calls each module's own install(); approves nothing, reaches nothing, writes nothing. plugins/README.md has the list
    'jarvis_packs.py'            # The pack manager (2026-11-05): add a prompt-only skill from a local folder or a local .zip after a FULL pre-install scan report (safety, compatibility, effectiveness), and remove exactly the files it wrote. The ledger beside the config records every file and its hash; a receipt is saved on every install. Adds no patch and no route: the four doors are chat tools in jarvis_agent.py (pack_list, pack_inspect, pack_install, pack_remove), and it reuses jarvis_skills.install() and jarvis_skill_menu rather than re-implementing the scanner, the ONE card or the skills-off move. Standard library only, no network, no child process, imports no pack
    'jarvis_skill_import.py'     # one skill from an outside skill market (2026-12-19): ClawHub or the official Hermes skills, ONE card before each download (skill_market_fetch), scanned by jarvis_packs, pinned to the exact version and the archive's SHA-256, installed only through install_pack's existing card and turned OFF; never runs, updates or bulk-imports anything; no route, no patch
    'jarvis_addon_check.py'      # is this add-on safe and will it work here (2026-12-26): plain-words check of a skill, and the copy the market import installs (code left out, tool names swapped); runs nothing; routes ride on jarvis_skill_menu
    # --- The owner's uncensored opt-ins, both halves (2026-10-10, Decision 5) ---
    'jarvis_optin_models.py'     # The owner chose BOTH halves: one clearly-labelled opt-in for fiction/role-play, never the everyday assistant and never a default, AND the abliterated models already on disk made usable as opt-in choices with no new download. TWO switches, each off on a machine that has never run it, in their own optin-models.json beside hardware-choice.json; the labelled list carries the measured cost in plain words (TruthfulQA -5.8 to -6.9 points on this family, MMLU about noise, the only fitting build 7 months old against a 5-day-old official one). Uses Ollama's own import - a local .gguf PATH, so nothing is downloaded - and the EXISTING switch the model screen already calls; adds no route, no tool, and never writes jarvis-framework.toml - no patch
    # --- What this machine can hold (2026-10-10, the owner's Decision 6) ---
    'jarvis_storage.py'          # the machine decides what may be offered: free space on the drive models live on, card count and video memory, then the Lean / Comfortable / Generous tiers, each labelled with its size on disk, what it is for, which card it uses and what it leaves free. may_download() is BUILT as the intended ONE gate for every download - never a silent download, and never one that would leave less than 25 GB free (the night C: hit 5.7 GB free and every build on this PC broke) - but the model chooser/download path does not consult may_download() (checked 2026-10-26), so do not describe downloads as gated until a wiring PR makes that true. backend/jarvis_pc_facts.py imports the module, but only to read MIN_FREE_AFTER_DOWNLOAD for the PC-stats answers. Reads no network, starts nothing, downloads nothing. The work setups were meant to use it rather than building a second chooser - no patch, no route
    # --- Ask for a picture, and keep it (2026-10-11, pictures.patch, JARVIS-API section 129) ---
    'jarvis_pictures.py'         # /api/pictures, /api/pictures/file and POST /api/pictures: a prompt the owner typed, drawn by a program ON THIS PC (ComfyUI or stable-diffusion.cpp, a setting with named values, never guessed at), saved as a PNG in a folder on this PC (Pictures\Jarvis by default, PC-only) with a sidecar holding the prompt, the seed, the model and the settings so it can be made again. Nothing leaves the PC; no route sends a picture anywhere, so making one needs NO approval card. Nothing is deleted on a timer. The switch ("Making pictures") is OFF by default - the second card is shared with the everyday model - and with nothing configured the owner gets ONE plain sentence naming both programs to install, never a crash. Not a tool in jarvis_agent.py, so no model turn can fill in a prompt
    # --- The 30B coder, both cards (2026-10-11) ---
    'jarvis_big_coder.py'        # One model the owner asked for by name (qwen3-coder-30b-a3b-ud-q3-k-xl): the best coder and the fastest writer measured on this PC (10/10 coding, ~101/76.5/76.3 tok/s, no thinking mode), and the only model here that needs BOTH cards - it cannot sit beside anything. An OPT-IN mode, off by default, that pauses the two live lanes, proves from /api/ps that both went, loads at the largest zero-spill context measured (28,672), announces the pause BEFORE it starts, and puts both lanes back exactly as they were, proved again. Turning it on is ONE card (change_own_config, ask); the pause goes through power_manage. Nothing downloads; every call is loopback. big-coder.patch wires its two routes
    # --- Start the local model (2026-10-13, the owner's decision; model-lanes.patch) ---
    'jarvis_model_lanes.py'      # GET /api/model-lanes and POST /api/model-lanes/start: the button on the standing "the local model isn't running" line both apps already draw (PR #409). The one action runs HIS OWN Windows logon task - found on this PC with `schtasks`, matched by the stable half of its name, never a name typed from memory and never `ollama serve` - and then watches that lane's `/api/tags` every few seconds for up to 90 s, so "starting" is never reported as "up": a lane that does not come up leaves the warning standing, in plain words. One lane, the one Atlas talks to (OLLAMA_URL's port - 11436 on his PC), never both, and nothing is started twice: not while it answers, not while a watched start is in flight, not while the PC's own Task Scheduler says that task is running. No approval card, on purpose - his own logon task already runs this command unattended, so a card would only be stricter than the thing it duplicates (see the module's PERMISSION section). Standard library only, no shell, one external program (`schtasks`), no network beyond 127.0.0.1
    'jarvis_presets.py'          # presets.patch/PR #603: the four focus presets, their plain words, lane/context/helper, hardware questionnaire and 1/2/3-GPU recommendations, and the one asked apply action; pure data + helpers, reads/writes/switches nothing by itself. Shipped whole and in backend/_where.SHIPPED; without the copy the PS 5.1 apply test reports 'jarvis_presets.py was not copied in'
    # --- Action receipts and one-click undo (2026-10-14) ---
    'jarvis_receipts.py'         # a receipt for every action that CHANGES something: what changed, the before and after snapshots, and the code that can put it back, in its own receipts.db (WAL, one connection per call). record() must never raise into the action it records from and never writes an unscrubbed word; undo() is idempotent - a second call refuses with "this was already undone" - and falls back to the before snapshot when the in-memory callable is gone, saying plainly which path it took. GET /api/receipts and POST /api/receipts/<id>/undo come from its install(), called by the plugins\ready\receipts folder: NO patch, which is what the loader is for. Undo raises ONE card (undo_action, tier ask) and a denied card changes nothing. jarvis_goals.py records a receipt for every step tick
    # --- Cost advice, and the four gates that bound it (2026-10-14) ---
    'jarvis_auto_router.py'      # estimates what a turn will COST on this PC - the measured token rate jarvis_speed.py keeps, the size of the conversation, and the work jarvis_work.match() reads - and ADVISES jarvis-escalate when the wait looks long (it was two lanes until 2026-10-27, when jarvis-critic went with the owner's decision to keep one). It DECIDES NOTHING: jarvis_router.choose() is the one authority on which lane answers a turn, and this module asks it directly, so the advice can never name a lane choose() would refuse. Four gates bound it - the mode switch (off by default in general chat), the ONE taint latch (jarvis_gate.taint_active(), reason taint_latched_local_only) plus a project not marked shareable, the on-disk budget and jarvis_chatbot_api.money_check() (an exhausted OR unconfigured cap is a no), and jarvis_scrub.scrub_text() (absent means refuse, and a recommendation always carries the scrubbed text). Sends nothing, writes nothing, approves nothing, logs nothing, reaches no network and serves no route - plugins\ready\auto-router has install "none" - no patch
    # --- The skill library's other doors (2026-10-15) ---
    'jarvis_skill_hub.py'        # A reference manual read only when it is asked for (parse_skill collected references/<file>.md into the file list and nothing ever read one), leading /skill and /bundle tokens that stop dead at the first name they do not know - so /path/to/file survives whole - a trusted project's own skills at <folder>/.jarvis/skills with anything that fails the scan QUARANTINED rather than loaded, and /learn: a four-section distillation (When to Use / Procedure / Pitfalls / Verification) scrubbed through jarvis_scrub, writing NOTHING AT ALL when the scrubber is absent. It re-implements none of jarvis_skills.py - the index, the full body, the list, the removal and write_skill() are all CALLED - and every save goes through write_skill(), whose scanner runs first and whose modify_own_code card is raised BEFORE the write, so no client can reach a write around either. learn() re-checks the TIER itself, the way jarvis_skill_discovery.offer() does, so a config that listed modify_own_code as notify cannot turn the card into a rubber stamp. Its FOUR routes (GET /api/skills/hub/references, GET /api/skills/hub/projects, POST /api/skills/chain, POST /api/skills/learn) come from its own install(), called by the plugins\ready\skill-hub folder: NO patch. It adds no route that already existed - GET /api/skills and POST /api/skills/decide, with the "are you sure?" before them, stay where they are, on both apps
    # --- The blind credential vault (2026-10-14) ---
    'jarvis_vault.py'            # A secret is kept in Windows Credential Manager - the SAME store and the same ctypes calls jarvis_token_store already uses, not a second mechanism - and everything else carries an opaque handle ({{vault:github}}) instead of the value. resolve() puts the real value in exactly once, at the point of use, and only for the host the value is bound to, so one service's key cannot be substituted into another's request; redact() runs anything that comes back through jarvis_scrub, so a service that echoes the key back cannot leak it. No patch and no core change: plugins/ready/vault/plugin.json names this module and the loader calls install(), which answers GET /api/vault/handles (names and when each was last used - never a value, never a mask or a prefix of one) and POST /api/vault/put (ONE approval card at tier ask; a denied, timed-out or refused card stores nothing, and nothing is stored before the answer). The names, their host binding and their times are in vault.json; NO VALUE IS EVER IN THAT FILE. jarvis_search.py uses it for the Exa, Tavily, Brave and DeepSeek keys
    # --- The schema a skill's `format` may carry (2026-10-15, Upgrade 3A) ---
    'jarvis_tool_schema.py'      # The schema a `format` field may carry, and the guard around it: a skill's own format is validated against a declared schema BEFORE anything uses it, so a malformed one is refused in plain words rather than acted on. It validates only - no route, no card, no file written, nothing downloaded. Standard library only, no patch. It IS wired now: jarvis_agent.py imports it on BOTH sides of a tool call - _schemas_for() sends a tool's parameters only after sanitise_schema() (REFUSE) and guard_tool_schemas() pass, and check_call() validates the parsed arguments against the SAME returned schema before prepare() or the gate; a tool whose shape cannot pass is left out, never sent weakened, and a call to it gets one plain refusal that names it. docs/JARVIS-API.md section 136 says the same. test_tool_schema.py proves it
    # --- One bounded, revocable lease over a run of steps (the task-lease work order, Slice 1) ---
    'jarvis_task_lease.py'       # A lease is not an "approve all": it names ONE surface (browser, desktop or android), the sites or the (pid, hwnd) windows it may touch, the actions it may take, a TTL and a step budget, and it is checked step by step by a deterministic circuit-breaker. OPENING one needs a person: jarvis_gate.check() at tier ask, and anything but a real ask-tier "approved" - denied, timed out, notify, auto - opens nothing; with no jarvis_gate importable it fails CLOSED. Every step then comes back either allow_under_lease or step_up_ask, never "no" and never a quiet allow: a host outside the allowed sites, a window nobody named, Atlas's OWN window, HUD page or com.jarvis.* package, a password field, a card or payment field, a file upload/download control, a high-consequence verb on the target (submit, pay, checkout, delete, publish, send email, ...), the 900-second ceiling (a longer TTL is CLAMPED, not honoured), the step budget, or revocation. Leases live in memory and die with the process - no route, no patch, no file, no database. It IS wired on the consumer side: jarvis_browser_control.py imports it in its one integration point, and run_steps() checks each step against it when a caller names a lease. But no production caller opens one yet - create() is called only from test_task_lease.py. Standard library only, and jarvis_gate is imported lazily inside one function, so the module loads on a machine with no gate and then refuses to open anything
    # --- The Ollama compatibility probe (2026-10-15, self-improvement phase 1) ---
    'jarvis_ollama_contract.py'  # One read-only POST /api/show at start-up and on every model change, sorted into exactly three outcomes: understood; a capability name Atlas has never heard of, logged ONCE and never an error, because an extra name cannot take tools or vision away; or a capability Atlas uses that the model's own answer plainly shows it has while the capabilities list does not name it, reported flatly as Atlas about to under-use the owner's model. Ollama not answering is NOT one of the three - it is reported as no verdict and logged once, so an unreadable answer can never read as understood. No version is read or compared anywhere (jarvis_hardware.py:912). It downloads, loads, unloads and writes nothing, opens no route, raises no card, and has no call site yet. Standard library only - no patch
    # --- Verify a GGUF by its listing, before any download (2026-10-15, Upgrade 3B piece 2) ---
    'jarvis_hf_inspect.py'       # Answers four questions from the file LISTING of a Hugging Face repo and nothing else: what is in it by name and size, with the vision projector reported separately from the model GGUF; the exact quant labels the repo uses, verbatim; the KV cache a hybrid model really grows, counted only over the layers that grow one; and what is missing. ONE HTTPS GET to huggingface.co/api/models/<owner>/<name>/tree/main?recursive=true - the repo id is the whole request, with no token, cookie, key or local file name in it, and no weight is ever fetched. It writes nothing at all: no file, no cache, no state, no audit row, no timer, no job. Standard library only, no patch, no call site yet
# --- Read-only self-diagnosis and drafting, phases 3 and 4 of the
# self-improvement design (2026-10-16). Retrieval over the program's own text
# files picks the lines that answer a question, and the local model explains
# them; every answer cites a real file:line, re-read from disk, or says plainly
# it could not establish it. draft() produces a code diff and a separate
# new-file test diff for the OWNER to apply by hand, and refuses any diff
# touching jarvis_gate.py, a tier/risk table, a test file or the three SHIPPED
# lists. It applies nothing, writes nothing, opens no route, reaches no network
# but the loopback model, and fails closed when jarvis_scrub is absent.
'jarvis_self_improve.py'     # Diagnosis with citations; drafts a diff, applies nothing
    # --- A Notion export into an Obsidian vault (2026-10-16) ---
    'jarvis_notion_obsidian.py'  # An exported Notion workspace, tidied into an Obsidian vault: Notion's ids come off the file and folder names (collisions decided the same way every time), page properties become YAML frontmatter with notion_id kept so a second import is idempotent, each exported CSV database is merged into its rows' notes and gets an index note of [[wikilinks]] and a .base, HTML becomes Markdown (callouts, toggles, checklists, fenced code with its language, pipe tables), its relative links are rewritten through the cleaned-name map, and pictures and documents move into the vault's attachments folder. Plan -> describe -> gate -> run: one atomic move, and one reversible entry in jarvis_receipts so Undo takes the import back off. It writes only inside the vault it was pointed at, never in ~/.openjarvis. No new extractor: it imports jarvis_documents.safe_parts/.protected/.ImportRefused, the guards that already refuse zip-slip and cap a Notion zip. No patch - plugins/ready/notion-obsidian calls its install() - and standard library only
# --- A read-only plan for an Obsidian vault (2026-10-20, the owner's
# "Full Part II now"). Phase-2 organizer, DEFAULT scheme mocs_only: no file
# moves, only tags merged without erasing the owner's own, one
# up: [[_MOC - Topic]] link per note, _MOC - <Topic>.md hubs and
# 00 - Vault Home.md. The plan is a genuine dry run - reads the vault,
# writes nothing anywhere, raises no card, calls no model, embeds
# nothing, and its determinism/read-only/caps are checked. The switch is
# OFF by default behind [vault_organizer] enabled = false in the template
# and turning it on is ONE change_own_config card; the routes are PC-only.
# topic_folders and para preview their moves; the writer (ONE card +
# guardian snapshots + one-click Undo) is the follow-up slice and is NOT
# claimed here. Reuses jarvis_notes for vault resolution and the
# inside-the-vault rule. Standard library only, no patch -
# plugins/ready/vault-organizer calls install().
'jarvis_vault_organizer.py'
# --- Smart memory's five switches (2026-12-13): GET/POST /api/memory/smart,
# one small settings file, no card either way. Standard library only, no
# patch - plugins/ready/smart-memory calls install().
'jarvis_smart_memory.py'
    # Atlas's self-review (2026-12-21): suggestions only, no patch -
    # plugins/ready/self-review calls install().
    'jarvis_review_runner.py'
    'jarvis_review_steps.py'
    'jarvis_review_modes.py'
    'jarvis_test_with_me.py'
# --- Two-stage context compaction (2026-10-16, the owner's "keep the thread").
# A cleared older tool result becomes a small exact stub (tool, target, an
# outcome that reads denied_by_owner when the gate refused it, up to three
# anchors), scrubbed, failing closed without the scrubber. The turns trimming
# evicts are folded into ONE bounded digest of the owner's own constraints,
# exact anchors by turn and one-line outcomes, plus a bounded recall of the
# evicted turns nearest the question, after the cached prefix. The digest is a
# pure function of the evicted turns, so a turn that evicts nothing leaves the
# prompt byte-identical and the KV prefix intact. Reads nothing, writes
# nothing, opens no route; the optional model condensation is off by default.
'jarvis_compaction.py'       # What a long conversation keeps, exactly
# --- Pillar 15: the hermetic Python data/maths sandbox (2026-10-17).
# A local model may one day write a small Python script for the owner; that
# script is untrusted text, and this module is the one place it runs. Called
# by nothing yet - the module and its 85-check suite ship first, and the chat
# tool that will use it is a later, separately-approved slice. No model call,
# no route, no file written.
'jarvis_sandbox_exec.py'
# --- F5 S1 (2026-10-18): read the words in ONE audio/video file.
# A read inside "Folders Atlas may look in" (my_files action read_media),
# reusing the local Parakeet speech model and Windows OCR. The local ffmpeg
# is a bounded child with -protocol_whitelist file,pipe; it stores NOTHING.
'jarvis_media_read.py'
# --- F5 S2, 2026-10-19: the searchable index of recordings and videos ---
# The owner chose to keep READABLE transcript text, shipped ON by that
# decision; only the listed folders, never the audio/video itself, and the
# index file is excluded from backups so the one Delete really deletes.
'jarvis_media_index.py'
# --- Pillar 18: the local "time machine" for files Atlas changes (2026-10-17).
# Before anything writes over a file in a folder Atlas may change, this keeps a
# gzip copy of the file's current bytes named by the sha256 of those bytes, and
# records it in guardian.jsonl with a receipt from the EXISTING jarvis_receipts.
# A bounded diff and a one-click restore raise the EXISTING undo_action card and
# leave a NEW Undo receipt for the restore. Prunes the oldest UNPINNED blobs to
# 250 MB and never removes a pinned one; refuses a link or a path outside the
# allowed folders. It IS wired on the consumer side: jarvis_notes.py imports it
# for the vault's pre-write copy (the vault append writes nothing if the copy
# fails), and jarvis_projects.py imports it before Project Mode's pointer file
# is replaced (best-effort, so a broken store never blocks Project Mode). No
# Two READ-ONLY routes expose its history since 2026-10-18 (LM-2A): GET
# /api/guardian/snapshots and GET /api/guardian/diff, answered by
# jarvis_brain_reads.py (JARVIS-API section 140). They read the store only, a
# request from another device is refused before reading, and neither writes.
# ONE gated restore route exists too since 2026-10-18 (LM-2B): POST
# /api/guardian/restore calls restore_version() with the EXISTING undo_action
# card through the real jarvis_gate.check() - no new tier. POST-only, the one
# route here that writes, and another device is refused before the body read.
# There is still no chat tool.
'jarvis_file_guardian.py'
# --- A red-team / pre-mortem decision simulator, on this PC only (2026-10-17) ---
# Takes a one-sentence decision and returns a 1-3-1 decision brief (checked by
# jarvis_card_words), counter-arguments, failure modes with a closed-world
# likelihood and impact, and one plain-English recommendation sentence. The
# deterministic mode asks no model; the one-pass mode asks the LOCAL model
# exactly once and refuses a reply that breaks any rule. Figures are whole
# cents read-only from jarvis_spending and jarvis_retirement, open goals from
# jarvis_goals; reading any of them latches jarvis_gate.latch_taint. Nothing is
# written, no route is opened, there is no cloud lane, and it is deliberately
# unwired: no route, no chat tool, no approval card, no UI in either app.
'jarvis_decision_lab.py'     # Red-team and pre-mortem: 1-3-1 brief, failure modes, local only
# --- Pillar 14 slice 14A: the opt-in, RAM-only clipboard time machine (2026-10-17).
# One in-memory deque of recent copied texts, OFF until the owner turns it on,
# wiped on lock, refusing password managers, one-time codes, private keys and card
# numbers; three pure transforms (CSV/TSV -> pipe table, pretty JSON, tracking
# parameters off links). No file, no database, no route and no caller yet: the
# desktop wiring is a later slice.
'jarvis_clipboard.py'
    # --- Pillar 16 (2026-10-17): the pre-meeting person dossier ---
    # ONE person's facts split current/retired, the kept chat turns that mention
    # them, the newest mail headers/snippets, the open to-dos that name them and
    # the next calendar event whose own words name them - each through the
    # module that already owns that record (jarvis_memory.py is base-only and is
    # never edited; its public reads are called from here). Withheld completely,
    # before any read, when "Hide memory lists and chat history" or App lock is
    # on; reading facts latches the conversation private. No route and no chat
    # tool: its one surface is one line in the morning briefing (jarvis_briefing.py)
    # for a person Atlas already knows who is named in today's calendar.
    'jarvis_people_crm.py'
    # --- "What is this feature?", "is it on?", "how do I turn it on?" (2026-10-20) ---
    # The guide reads the owner's own feature list (features/features.json,
    # shipped as a GENERATED module because that file is not copied to the PC
    # folder) and the owning module's own on/off for each switch. No route, no
    # card: fixed phrases in jarvis_quick.py answer without a model, and the
    # read-only feature_guide tool lets the model reword the same facts.
    'jarvis_feature_guide.py'
    'jarvis_feature_catalogue.py'
    # Reverse engineering (REA, 2026-10-20): ONE compact rea_investigate tool over a
    # curated read-only action list, driven by the pinned LOCAL npm install over the
    # existing MCP bridge. [rea] enabled = false by default; no route of its own.
    'jarvis_rea.py'
    # What a spoken Atlas Live question may READ off this PC (2026-10-21,
    # task-39): "what's on my screen?" and "read this selection" go
    # through the EXISTING jarvis_screen "Look at this" and
    # jarvis_ui_control.read_selection() as OUTSIDE TEXT in that one
    # request only. No new capture code, permission, route, gate row, tool
    # or switch; a phone Live session reads nothing. Changes stay on the
    # existing control_computer tool and its ONE physical-tap card.
    'jarvis_voice_ui.py'
'jarvis_barge_in.py'       # Voice Slice F phase-1 prototype: no live import,
# [voice] aec_barge_in = false, nothing wired (docs/DESIGN-VOICE-BARGE-IN.md)
'jarvis_price_radar.py'       # F1 price/flight radar (read-only, off; docs/DESIGN-PRICE-RADAR.md)
# The Daily Pulse's money / study / PC-health / watched-price summaries
# (2026-10-23, P3 seam B5-c): READ-ONLY reads of the four modules above,
# wired into the briefing by jarvis_briefing.live_deps(). No route, no card,
# no network; a source it cannot read is reported "not checked".
'jarvis_pulse_sources.py'
# The owner's medical record, kept apart, on this PC only (2026-10-24): its
# own store file, a 30-minute health latch on every read and write, the local
# MedGemma 1.5 4B lane client (127.0.0.1:11435, loopback only), and the
# offline FHIR R4 structural checker. A library nothing imports yet: no
# route, no app surface, no patch of its own, so a backend without it runs
# exactly as before (docs/MEDICAL-STORE.md).
'jarvis_medical_advocate.py'
# The fail-closed read-only gate for a private chat (`"private": true` on
# /api/chat; the architect's H10 ruling of 2026-10-25). jarvis_quick.py asks
# it before a mutating fast-path intent runs, and private-chat.patch asks it
# at every writer in the hud's chat turn. Shipped whole, like every module a
# patch calls; a backend without it ignores the flag and behaves exactly as
# before (backend/_where.py's SHIPPED list has the same entry, and
# backend/test_shipped_modules.py fails if the two disagree).
'jarvis_private_chat.py'
# The owner-secret hand-off's rule engine and its host half (2026-10-26):
# the 15-minute secret-page read taint, the hand-off card state machine, the
# host measurement/typing layer and the host-only create/pending/fill/cancel
# routes. The host half imports the engine and installs the routes through the
# secret-handoff.patch startup call; the browser path is deliberately NOT wired
# (docs/ARCHITECTURE.md section 8). docs/DESIGN-SECRET-HANDOFF.md is the record.
'jarvis_secret_handoff.py'
# The host half of the same hand-off (2026-10-26): measures a password-masked
# control with UI Automation, raises the owner's card through the engine, and
# serves the host-only create/pending/fill/cancel routes. No browser session
# and no secret storage; the browser path is NOT wired (ARCHITECTURE section 8).
'jarvis_secret_handoff_wiring.py'
# The offline product-check engine, slice 1 (2026-10-25, the owner's
# product-research request; docs/DESIGN-PRODUCT-RESEARCH.md): tolerant review
# records, evidence-only signals, validation of the local model's aspects and
# quotes, and a reasons-based report. PURE - no network, no subprocess, no
# route, no tool and no app surface. Its own read half (jarvis_product_read.py)
# imports it; no route, tool or app screen calls either of them yet, so a
# backend without it runs exactly as before (backend/_where.py's SHIPPED list
# has the same entry, and backend/test_shipped_modules.py fails if the two
# disagree).
'jarvis_product_research.py'
# The product-check READ path, slice 2 (2026-10-26): page HTML captured from
# the owner's own browser -> tolerant review records in the engine's schema +
# honest warnings + assemble_report(). PURE - html.parser, re and the engine
# module only; no network, no browser import, no subprocess, no storage, no
# route, no tool and no app surface. Nothing imports it yet, so a backend
# without it runs exactly as before (backend/_where.py's SHIPPED list has the
# same entry, and backend/test_shipped_modules.py fails if the two disagree).
'jarvis_product_read.py'
# The product-check CAPTURE SEAM (2026-10-26): classifies supplied page HTML
# into product / owner-login / challenge / not-a-product and names the injected
# driver point; it never opens a browser or fetches a page. Standard library
# plus the read half only. Nothing imports it yet and no route/app surface
# exists, so a backend without it runs exactly as before (backend/_where.py's
# SHIPPED list has the same entry; test_shipped_modules fails if they disagree).
'jarvis_product_capture.py'
# Model/preset recommendations (2026-10-28, the owner's request): one cached
# check of the public model catalogues, a bounded benchmark of an INSTALLED
# model on this PC, and preset changes justified only by measured numbers. Seven
# PC-only routes; approves, downloads and applies nothing (the existing
# /api/models/install and /api/work/apply cards remain the only ways to act).
# backend/_where.py's SHIPPED list has the same entry, at the end too.
'jarvis_model_recommendations.py'
# What is loaded right now, and what it costs (2026-11-09, the owner's ask):
# the chat lane's model with its real context size and spill, the cards carrying
# it, every card's free memory, and Atlas's own RAM/CPU. A READ served by the
# recommendation module's already-installed PC-only wrapper at
# GET /api/models/resources; it loads nothing, switches nothing and writes
# nothing. It also serves the Brain's "Measured results" card at
# GET /api/models/measured, reading the speed runs and five-suite scorecards
# `jarvis_bench` already stored and starting no run. Same position as its entry
# in backend/_where.py's SHIPPED.
'jarvis_model_resources.py'
# Model disk space and removal (2026-12-21): the installed models' sizes, and
# ONE card to delete some. Same position as its entry in backend/_where.py.
'jarvis_model_disk.py'
# Keep the next model ready in memory (2026-12-14): reads the next likely
# model's file into the OS file cache and never loads it. Same position as
# its entry in backend/_where.py's SHIPPED.
'jarvis_swap_warm.py'
# A real two-way Google Calendar (2026-10-28, the owner chose "both at once"):
# the private iCal link (read-only) or a Google sign-in over a LOOPBACK redirect
# with PKCE and a checked state (read/write), one active at a time. Its routes
# come from its own install(), called by plugins/ready/google-calendar, so no
# patch of its own. The refresh token is in Windows Credential Manager, access
# tokens are in memory only, and every create/change/delete waits on its own
# approval card.
'jarvis_google_calendar.py'
# Google Tasks, stage 1 (2026-12-09, read-only): its own Google sign-in and a
# card-free read of the open tasks, off until the owner switches it on. Its
# routes come from its own install(), called by plugins/ready/google-tasks, so
# no patch of its own.
'jarvis_google_tasks.py'
# The preset advisor (2026-12-10): one suggestion that another preset would
# suit the task better, with the recorded numbers; never a switch. Reached
# through jarvis_quick's chat door, so no patch of its own.
'jarvis_preset_advisor.py'
# Model auto-pick (2026-12-13): the 9B for quick requests, the 26B for
# multi-step tasks. Reached through jarvis_agent and jarvis_quick; no patch.
'jarvis_model_pick.py'
# The welcome setup (2026-12-26): scan, presets as jobs, downloads and each job's
# own tests. Its routes ride on jarvis_setup.install(), so no patch of its own.
'jarvis_welcome.py'
# Phone and PC version check (2026-12-27): GET/POST /api/match. Rides on
# jarvis_setup.install() as well, so no patch of its own.
'jarvis_match.py'
    # Connecting an account by talking to Atlas (2026-10-28, the owner's ask:
    # "it should be able to connect all features just through me talking to
    # jarvis"). The service table, the ONE card, the real test per service and
    # the status the chat reads; and the host-only routes the HUD card posts to
    # - installed by jarvis_secret_handoff_wiring.install(), the ONE call
    # secret-handoff.patch already makes, so this feature adds no patch. Every
    # value is typed on this PC and saved into Windows Credential Manager, and
    # nowhere else. The same two entries are at the end of backend/_where.py's
    # SHIPPED list.
    'jarvis_connect_account.py'
    'jarvis_connect_account_wiring.py'
    # The app builder's last two steps (2026-10-30, the owner's question "can
    # jarvis build android apps? that i can sideload into my phone?"): a fixed
    # Android project written into one task's copy, then a Gradle build and an
    # adb install, each behind its own risky card. Its routes come from its own
    # install(), called by the drop-in folder plugins/ready/android-builder, so
    # it adds no patch. The two files after it are Gradle's OWN wrapper script
    # and wrapper jar, copied BYTE FOR BYTE from jarvis-client/ (Apache-2.0,
    # credited in THIRD-PARTY-NOTICES.txt): they are what makes a build
    # possible on a PC with no Gradle installed, which this one is (measured
    # 2026-10-30). Every one of the three is at the end of backend/_where.py's
    # SHIPPED list too, and in tools/gen_base_from_backend.py's BESIDE tables.
    'jarvis_android_builder.py'
    'jarvis-android-gradlew.bat'
    'jarvis-android-wrapper.jar'
    # A file the owner ATTACHED to a chat (2026-10-29, the owner chose "both
    # apps at once"; the design is .dsh-scratch/FILE-UPLOAD-FEASIBILITY-2026-10-29/
    # REPORT.md): validation by kind, magic bytes and size, the never-read
    # names, the zip-bomb refusal, the converter over a STREAM (jarvis_documents'
    # new stdin mode, so nothing is written to disk), the 12,000-character cap,
    # the chat-marker strip and the outside-text sentence.
    # jarvis_agent.with_file_text calls it and jarvis_router.choose(has_file=...)
    # answers gate "file"; attached-file.patch adds the ONE line to the HUD's
    # router call and the relay belt. No route of its own, no new switch and no
    # new permission on either app. The same entry is at the end of
    # backend/_where.py's SHIPPED list.
    'jarvis_attached_file.py'
    # What a parking stay costs, minute by minute (2026-10-30, the parking
    # blueprint of 2026-10-29). Its sentences are answered by jarvis_quick.py
    # (already shipped above), so this adds no patch, no route, no gate list
    # and no tool. Standard library only, so requirements.lock does not move.
    'jarvis_parking.py'
    # "Send a file to the phone" (2026-10-31, the owner's ask; Gemini Q7):
    # ONE card per file, exact name/folder/size in its words, a ten-minute
    # single-use opaque id the phone fetches, never a path. The two routes
    # are installed by the drop-in folder plugins/ready/send-file; the model
    # tool is SEND_FILE_TOOL in jarvis_agent.py. Reads only inside the
    # "Folders Atlas may look in" allow-list, minus anything the optional
    # jarvis_protection check refuses. No new permission scheme and no
    # network of its own.
    'jarvis_send_file.py'
    # "Protected from Atlas" (jarvis_protection.py, 2026-10-31; the owner's
    # request: a list of folders, files and programs that blocks Atlas, or
    # makes it read-only). Its routes come from its own install(), called by
    # the drop-in folder plugins/ready/protected-items, so this adds no patch.
    # Every covered entry point calls its ONE check first; the chat add and
    # every removal are ONE approval card, and a damaged store is empty and
    # safe. The same entry is at the end of backend/_where.py's SHIPPED list.
    'jarvis_protection.py'
    # Browse, read and save ANY note in the owner's Obsidian vault
    # (jarvis_notes_edit.py, 2026-10-31; the owner's "the whole vault, both
    # apps"): the four routes come from its own install(), called by the
    # drop-in folder plugins/ready/notes-edit, so this adds no patch. Every
    # save is ONE ordinary approval card (edit_vault_note, tier ask in both
    # copies of jarvis-framework.toml) and the File Guardian keeps the old
    # bytes first; a denied or expired card writes nothing. The module also
    # carries the vault path sandbox, the sha256 conflict, the 2 MiB bound and
    # the "no vault configured" 503. The same entry is at the end of
    # backend/_where.py's SHIPPED list.
    'jarvis_notes_edit.py'
    # Which app the owner is talking from (jarvis_surface.py, 2026-10-31; the
    # owner's requirement that Atlas knows the Android app from the desktop
    # program and tailors its answers): shipped whole, no patch of its own. The
    # shipped origin gate (jarvis_owner_check.origin_ok) reads the
    # `X-Jarvis-Surface` header once per request; jarvis_quick,
    # jarvis_feature_guide and jarvis_agent use it. Not authentication, never a
    # secret, and a missing header is `unknown` - the old behaviour. The same
    # entry is at the end of backend/_where.py's SHIPPED list.
    'jarvis_surface.py'
    # What Atlas is running and what it could run (jarvis_model_knowledge.py,
    # 2026-10-31): shipped whole, no patch; reads the model/preset and the
    # measured rows, and asks the EXISTING switch/apply cards.
    'jarvis_model_knowledge.py'
    # Reading the owner's own GitHub, and three small actions on it (2026-11-03,
    # the owner's decision: "Read + actions"; JARVIS-API section 185). Fixed
    # api.github.com addresses only, the token in the header and never in a
    # result; every read and every action asks a person first, and it cannot
    # merge, push, commit, delete or close. github-tools.patch gives the gate
    # its four actions. It sits above the ORDER MATTERS note on purpose:
    # jarvis_phone_apps.py must stay last (and so never scanned), and this one
    # is read by the jargon ratchet as the new user-facing module it is. Placing
    # it here also keeps the list clear of the bottom, where other branches
    # append, so two PRs adding a module do not fight over the same lines. The
    # same entry, in the same position, is in backend/_where.py's SHIPPED list.
    'jarvis_github.py'
    # ORDER MATTERS TO ONE READER: backend/_where.py's list is read by
    # tools/check_zero_jargon.py, which only matches a comma-terminated entry,
    # so jarvis_phone_apps.py stays LAST - appending after it would newly
    # expose an untouched module to the jargon ratchet it was never measured
    # against. Both lists keep the same order (test_shipped_modules.py).
    # The skills menu's PC doors (jarvis_skill_menu.py, 2026-11-02; owner's
    # Hermes-skills scope B): install a skill from a folder or a .zip, import
    # one from %USERPROFILE%\.hermes\skills, turn an installed one off and back
    # on, and edit its SKILL.md. Shipped whole, no patch of its own - its five
    # routes come from plugins\ready\skill-menu. Every install, every turn-on
    # and every edit is ONE modify_own_code card raised by the EXISTING
    # jarvis_skills.install(), whose scanner refuses (and never asks) on a
    # block finding. Nothing here re-implements the scanner, the card, the
    # quarantine or the skill index. The same entry is at the end of
    # backend/_where.py's SHIPPED list.
    'jarvis_skill_menu.py'
    # Habit check-ins (jarvis_habits.py, 2026-11-02; JARVIS-API section 180,
    # the owner's life-coach decision D1-D4): habits.db beside goals.db, one
    # row per habit per DAY, the plain_repeat path on the one scheduler so a
    # tick and a new habit raise no card, and no score, streak or percentage
    # anywhere in it. GET/POST /api/habits come from its own install(), called
    # by the drop-in folder plugins\ready\habits: NO patch, which is what the
    # loader is for. The same entry, in the same position, is in
    # backend/_where.py's SHIPPED list.
    'jarvis_habits.py'
    # Day counters (jarvis_day_counters.py, 2026-12-12): count-up and countdown
    # counters in day_counters.json, a quiet milestone note now and then, no
    # score or streak word, no card. GET/POST /api/counters come from its own
    # install(), called by plugins\ready\day-counters: NO patch. The same
    # entry, in the same position, is in backend/_where.py's SHIPPED list.
    'jarvis_day_counters.py'
    # The owner's own mood log (jarvis_mood.py, the same 2026-11-02 decision
    # D1): one 1-5 tap a day with optional words in mood.db, an upsert per day,
    # no card for logging, and EXCLUDED FROM LEARNING ENTIRELY by construction
    # (D2 - no learner module names it and it names none;
    # backend/test_learning_exclusion.py proves both directions). GET/POST
    # /api/mood come from its own install(), called by plugins\ready\mood: NO
    # patch. The same entry, in the same position, is in backend/_where.py's
    # SHIPPED list.
    'jarvis_mood.py'
    # What Atlas is made of on this PC (jarvis_self_portrait.py, 2026-11-03;
    # the owner's ask that it be aware of every setting, function and ability
    # it has): the places it can open (imported from jarvis_settings_registry's
    # SECTIONS and jarvis_menus' MENUS, never a hand-written list), its settings
    # with their live values, what asks first, its abilities, its drop-in
    # plugins, its stores' counts, and the installer's recorded identity - all
    # fixed registry data and live state, never a secret, a path, a word of chat
    # or a model sentence. GET /api/self, /api/self/version and /api/conversations
    # come from its own install(), called by plugins\ready\self-portrait: NO
    # patch, which is what the loader is for. The same entry, in the same
    # position, is in backend/_where.py's SHIPPED list.
    'jarvis_self_portrait.py'
    # What the two apps have (faces, voices, themes, screens) for "do you have a
    # monkey face?" and "quiz yourself" (2026-12-21) - no patch.
    'jarvis_self_catalogue.py'
    'jarvis_self_catalogue_data.py'
    # "What can't you do yet?" (jarvis_ability_check.py, 2026-12-31) - no patch.
    'jarvis_ability_check.py'
    # Default apps and directions (2026-12-31): no patch, no model tool.
    'jarvis_default_apps.py'
'jarvis_phone_apps.py'
    # The storage self-scan and the safe temporary-file cleanup
    # (jarvis_storage_health.py, 2026-11-03; the owner's own request: "take
    # inventory of storage and ... clear any temporary files up safely"). A
    # read-only bounded inventory, a dry-run plan from an explicit allowlist,
    # and ONE approval card before anything is deleted or moved; ~/.openjarvis
    # is refused and logs/old deploy snapshots are quarantined, never deleted.
    # Standard library only, no network. The same entry, in the same position,
    # is in backend/_where.py's SHIPPED list.
    'jarvis_storage_health.py'

    # Recording a phone call (jarvis_call_notes.py, 2026-11-04; the owner's own
    # request: "record a call if I tell it a keyword 'record call' ... transcribe
    # it, put a date and identify the speakers ... store all of it in a new
    # obsidian note labeled with the date and time"). The phone records through
    # its microphone with the call on speaker (Android reserves the call's own
    # audio stream), uploads 16 kHz mono PCM in order, and this PC makes the WAV,
    # transcribes it with the existing sherpa-onnx reader, labels who spoke from
    # the owner's own voice print plus clustering, and creates ONE new Obsidian
    # note named for the date and time through the notes editor's own create
    # path. OFF BY DEFAULT ([call_recording] enabled = false); starting is ONE
    # record_call card. Four routes from its own install(), called by
    # plugins/ready/call-notes - no patch. The same entry, in the same position,
    # is in backend/_where.py's SHIPPED list. It sits BEFORE jarvis_bench.py
    # because backend/test_bench.py pins that entry as the last one.
    'jarvis_call_notes.py'
    # Clear old chats by date (jarvis_history_purge.py, 2026-11-04; the owner's
    # own request: "how long does it take for you to clear old chats if i
    # batched a lot of them together?", then "clear the ones i don't have
    # pinned ... including facts ... a card ... double confirmation ... windows
    # pin or fingerprint"). A preview, two separate yeses and a platform
    # ticket; pinned chats kept unless asked for; the facts those chats taught
    # erased by their recorded provenance; every deletion in
    # ~/.openjarvis/purge-audit.jsonl. `history-purge.patch` is the install
    # block that reaches it. Standard library only, local only, no model. The
    # same entry, in the same position, is in backend/_where.py's SHIPPED list,
    # and `jarvis_bench.py` stays LAST in both.
    'jarvis_history_purge.py'
    # Every tool's full, code-verified dossier (jarvis_tool_profiles.py,
    # 2026-11-04; the owner's ask: Atlas should be able to hold a full detailed
    # conversation about any of its tools). One entry per name in
    # jarvis_agent.TOOLS plus one per capability family, with the pure functions
    # that turn a question into a plain answer or a short context block. Pure
    # data and stdlib only: it opens nothing, changes nothing, runs no tool. The
    # same entry, in the same position, is in backend/_where.py's SHIPPED list.
    'jarvis_tool_profiles.py'
    # --- The attention budget for watchers (2026-11-04; the owner-forwarded
    # dsh-superagent spec, Part II patterns 1, 2, 3 and 5B). Three modules and
    # ONE drop-in folder, plugins\ready\watch-decisions, which calls
    # jarvis_watch_ci.install() for GET /api/watch/decisions - NO patch, because
    # jarvis_hud.py is not in $SHIPPED and a new route there would need a hunk
    # in its dispatch tuple.
    'jarvis_watch_policy.py'     # Stage one of the two-stage gate, and it is PURE: the seven REQUIRED checks vs the two informational ones, one batch per (pr, head_sha), the settle rules, the closed reason codes. Imports nothing from Atlas - no disk, no network, no model - so "filtered events never reach the costly stage" is structural. Imported by jarvis_watch_ci.py; no route of its own
    'jarvis_watch_ci.py'         # The watch_pr_checks job body: polls ONE pull request through gh, folds the seven checks into one thread, writes a decision row (observe) or notifies (active), and holds the decisions ring buffer + watch-receipts.json so twenty polls of one commit alert once. Starts no polling of its own - a job created through POST /api/jobs is the only caller. Its install() answers GET /api/watch/decisions, so the owner can read what it would have said before promoting it from observe to active
    'jarvis_outbox.py'           # What Atlas still owes the owner, written down BEFORE it is said: a deterministic (kind, key) outbox in outbox.json (temp file, fsync, rename) for parked approval cards, job-completion notices and CI notices. jarvis_jobs.py re-announces whatever is still owed on startup, which is what closes the restart card loss; settled entries are pruned, an owed one never is. Approves nothing, widens nothing, writes one file    # Per-source independence evidence (jarvis_source_independence.py,
    # 2026-11-04; the owner's clickable-card answer to "filter out products
    # that have been sponsored"). ONE supplied page -> disclosure wording,
    # affiliate and tracking links, urgency wording, a closed per-source
    # verdict with its evidence, and a plain "what could not be checked"
    # list. The link and urgency patterns are a Python port of
    # dakidarts/dark-radar (MIT, credited in THIRD-PARTY-NOTICES.txt); no
    # JavaScript is vendored. PURE - re and html.parser only; no network, no
    # browser, no file, no subprocess, no route, no tool and no app surface.
    # Nothing imports it yet, so a backend without it runs exactly as
    # before. The same entry, in the same position, is in
    # backend/_where.py's SHIPPED list.
    'jarvis_source_independence.py'
    # Hands-free mode (jarvis_handsfree.py, 2026-11-04; the owner's own
    # request): the `[handsfree] enabled` switch, the card read-out, the one
    # spoken answer through the existing gate decision, and the text message
    # handed to the phone. Its routes come from the drop-in folder
    # plugins/ready/handsfree (the module's own install()), so it adds no patch
    # to jarvis_hud.py; the gate's own rows are backend/handsfree.patch. The
    # same entry, in the same position, is in backend/_where.py's SHIPPED list.
    'jarvis_handsfree.py'
    # The product check WIRED (jarvis_product_check.py, 2026-11-04; the
    # owner's choice "wire the existing product check"): the ONE model tool,
    # the ONE PC-only route POST /api/product/check, the card's words and the
    # plain-words answer, over the engine/read/capture modules that shipped
    # unwired on 2026-10-25/26. OFF by default ([product_check] enabled =
    # false in both settings copies), and the tool is not even offered while it
    # is off. Its route comes from its own install(), called by the drop-in
    # folder plugins\ready\product-check; product-check.patch is the gate's
    # _TOOL_ACTIONS/_RISK rows for the action, and the browser read is the
    # public read_page_html seam in jarvis_browser_control.py. Nothing about a
    # page is stored; the report has no trust score and no per-review verdict.
    # It sits BEFORE jarvis_bench.py on purpose: that entry is the LAST one,
    # where a new module is appended, so a new module goes above it. The same
    # entry, in the same position, is in backend/_where.py's SHIPPED list.
    'jarvis_product_check.py'
    # A document from the owner's phone (jarvis_upload.py, 2026-11-05; the
    # owner's ask: "upload any documents through the jarvis app ... fully
    # processed as if I was uploading it to the jarvis desktop"). Three routes -
    # POST /api/upload/begin, /chunk and /finish - added by its own install(),
    # called by the drop-in folder plugins\ready\upload, so it adds no patch.
    # ONE card per file, 1 MiB chunks, sha256 and size checked at finish, and
    # the landed file is processed by the EXISTING documents path. The same
    # entry, in the same position, is in backend/_where.py's SHIPPED list.
    'jarvis_upload.py'
    # The local quotation corpus and its picker (jarvis_quotes.py, 2026-11-05;
    # the owner's ask for a quote generator that can send one on request or on
    # a schedule). A list of real public-domain quotations kept on this PC in
    # quotes_corpus.json beside it (BESIDE in tools/gen_base_from_backend.py),
    # a quote KIND of job on the one scheduler, and the model-free "send me a
    # quote" fast path in the shipped jarvis_quick.py. NO patch of its own:
    # its kind comes from jarvis_schedule.register_kind and its routes are the
    # existing ones, so nothing under jarvis_hud.py changes. Standard library
    # only. The same entry, in the same position, is in backend/_where.py's
    # SHIPPED list. It sits BEFORE jarvis_bench.py, which stays LAST.
    'jarvis_quotes.py'
    # The corpus file jarvis_quotes.py reads at import (2026-11-05): a data file
    # shipped beside the module, so the base carries it too.
    'quotes_corpus.json'
    # The self-code map (jarvis_self_code.py and jarvis-self-code.json,
    # 2026-11-07; the owner's ask: "jarvis should understand every major part of
    # its own code that can be viewed on the jarvis github main branch"). A
    # READER shipped whole plus the JSON map beside it (BESIDE in
    # tools/gen_base_from_backend.py), generated from the deployed tree by
    # tools/gen_self_code_map.py. The reader reads that one file beside itself:
    # no git, no network, no write, no model, no route and no gate action. The
    # four chat intents are the shipped jarvis_quick.py's, so this adds no patch
    # to jarvis_hud.py. The same two entries, in the same position, are in
    # backend/_where.py's SHIPPED list. They sit BEFORE jarvis_bench.py, which
    # stays LAST.
    'jarvis_self_code.py'
    'jarvis-self-code.json'
    # The hardware-aware model recommender (jarvis_model_recommender.py,
    # 2026-11-07, Wave-9 Lane 3; the owner's Q6 ruling): what model should THIS
    # PC run? for any PC, from the detected cards/VRAM/RAM and this PC's own
    # scorecards, every row labelled MEASURED ON THIS PC or ESTIMATED FIT.
    # Read-only, no card, no model call; its chat hook is documented in its
    # docstring for jarvis_quick. The same entry, in the same position, is in
    # backend/_where.py's SHIPPED list.
    'jarvis_model_recommender.py'
    # The auto Wi-Fi reconnect (jarvis_wifi.py, 2026-11-08; the owner's ask
    # that it default on and be changeable in Settings or chat): every 2 hours
    # while this PC has no internet, try a saved password-protected Wi-Fi
    # network it already knows. Bounded, idle-only, dry-run switchable, every
    # attempt logged and reported. Its route is a drop-in plugin, so no patch.
    # The same entry, in the same position, is in backend/_where.py's SHIPPED.
    'jarvis_wifi.py'
    # Offline mode (2026-12-22): Atlas stops its own internet use.
    'jarvis_offline.py'
    # The manual-click rule's ONE allow-list (jarvis_reversible_ui.py,
    # 2026-11-09; Gemini's Q2 ruling on the owner's "if i manually choose
    # anything ... and its something that i can easily click and change back
    # right away, it shouldnt need a card"). One explicit table of reversible
    # choices, the ONE route the two apps' own model list already uses (the
    # trusted-UI signal is the route, never a body/header field), and the
    # honest audit of the everyday settings. Every model/chat path still asks.
    # The same entry, in the same position, is in backend/_where.py's SHIPPED.
    'jarvis_reversible_ui.py'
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
    # The same entry, in the same position, is in backend/_where.py's SHIPPED.
    'jarvis_creator.py'
    # Reading ONE file inside a folder the owner listed (jarvis_project_read.py,
    # 2026-11-09; the read half of the plan the owner approved for Atlas to
    # help with development work). One model tool, no route, and no approval
    # card: a read is decided under the same line file_read uses. It reuses the
    # folder boundary in jarvis_documents.allowed_path and the .gitignore-aware
    # walk and per-file size limit in jarvis_repomap, so it cannot disagree with
    # the repository map about the same file. Standard library only, writes
    # nothing, opens no socket. The same entry, in the same position, is in
    # backend/_where.py's SHIPPED, above jarvis_bench.py, which stays last.
    'jarvis_project_read.py'
    # The two pre-push review gates (jarvis_review.py, 2026-11-10, wave 16E):
    # the review packet (what changed, by area, with the risk flags and the
    # evidence) and the record check (READY / NEEDS-RECORDS before a push). Both
    # READ ONLY - no file, no log, no socket, no GitHub token - and neither
    # raises a card; both ship off behind their own switch. The same entry, in
    # the same position, is in backend/_where.py's SHIPPED, above
    # jarvis_bench.py, which stays last.
    'jarvis_review.py'
    # The desktop companion's settings and its honest chat answers
    # (jarvis_companion.py, 2026-11-12; a Roamies-inspired design): guidance and
    # 3D-card description shapers, and the saved preferences behind the
    # companion chat answers. The avatar's geometry and its wave formula are
    # deliberately NOT here - AGPL-3.0-derived code this MIT project may not
    # carry (deleted 2026-11-13). It draws nothing, reads no screen and controls
    # no window - see its own docstring.
    # The same entry, in the same position, is in backend/_where.py's SHIPPED list.
    'jarvis_companion.py'
    # The code-protection tool check (2026-11-12): reports which obfuscator and
    # hardening programs are installed on this PC, and says plainly that it does
    # not run them. Read-only: no project file is read, copied or changed, no
    # approval card exists, and it is not a gate action or a tool Atlas offers.
    # The same entry, in the same position, is in backend/_where.py's SHIPPED list.
    'jarvis_obfuscation.py'
    # The grant engine behind "one plan card per job" and trusted mode
    # (jarvis_grants.py, 2026-11-15; docs/PLAN-CARD-AND-TRUSTED-MODE.md): the
    # plan grant, the trusted window, the per-action cap, the expiry and the
    # three audit events (called from jarvis_gate, never copied). Pure logic
    # with an injectable clock; wired to nothing yet - the card, the gate's one
    # call and both apps' bar are a later pull request. The same entry, in the
    # same position, is in backend/_where.py's SHIPPED, above jarvis_bench.py,
    # which stays last.
    'jarvis_grants.py'
    'jarvis_trusted.py'          # 2026-12-23: the plan card and trusted mode, wired to jarvis_grants (docs/PLAN-CARD-AND-TRUSTED-MODE.md)
    # The one egress decision (jarvis_egress_gate.py, 2026-11-16): may a cloud
    # request leave this PC? A loopback address is always allowed; anything
    # else needs the standing cloud switch ON, Lockdown OFF and the monthly
    # money cap not reached, and every unreadable setting is a refusal.
    # "Closed" means refused. jarvis_chatbot_api.py and jarvis_quiz_cloud.py
    # ask it before their socket opens; the other senders are the second lane.
    # The same entry, in the same position, is in backend/_where.py's SHIPPED,
    # above jarvis_bench.py, which stays LAST.
    'jarvis_egress_gate.py'
    # The phone asking for a desktop update, and ONE card deciding
    # (jarvis_update.py, 2026-11-18; the owner's ask: "the desktop program can
    # update itself, but only at the PC ... I want the phone to be able to ask
    # for that same update, with the phone's own fingerprint"). It raises the
    # SAME card the chat does - `desktop_update`, tier "ask",
    # jarvis_quick.UPDATE_ACTION - reads back the installed and published
    # versions, and runs ONE program after the yes: scripts/update-jarvis.ps1,
    # the same updater the owner runs by hand, in a detached helper that holds
    # the PC's own update lock so the desktop's updater and this one cannot
    # patch the machine at once. Its two routes come from
    # plugins/ready/update, so it adds no patch and no core line. The same
    # entry, in the same position, is in backend/_where.py's SHIPPED, above
    # jarvis_bench.py, which stays LAST.
    'jarvis_update.py'
    # Picture conversion (jarvis_image_convert.py, 2026-11-18; the owner's "to
    # pdf from an image and so forth"). Pictures into ONE PDF (img2pdf copies
    # a JPEG's own compressed bytes in - nothing is re-encoded), or one picture
    # into another format (Pillow; JPEG/WebP/AVIF are called lossy in the
    # sentence the owner reads). The work is a bounded child program with a
    # scrubbed environment, and no existing file is ever overwritten. The same
    # entry, in the same position, is in backend/_where.py's SHIPPED list.
    'jarvis_image_convert.py'
    # The self-benchmark's measurement engine (jarvis_bench.py, 2026-11-04; the
    # owner's own request: measure Atlas's own token speed across the local
    # models, the layer placement and the context sizes, keep a separate
    # history, and explain the results in plain words). Phase 1 is the engine
    # and its store: one run = one model + one setup + N repeats on one lane,
    # the prefill correction, per-card VRAM and utilisation from nvidia-smi,
    # and its own `bench.jsonl` (never `speed.jsonl`). `bench.patch` is the
    # routes that reach it. Standard library only, loopback only. The same
    # entry, in the same position, is in backend/_where.py's SHIPPED list.
    # It is the LAST entry, and it stays last.
    # The homework loop (jarvis_homework.py, 2026-11-26): replay a sentence the
    # owner complained about through the REAL matcher, say which route claimed
    # it or that none did, explain the code location through
    # jarvis_self_improve, and stop wherever a card has to answer. It edits
    # nothing, pushes nothing and merges nothing. Read-only, so a private chat
    # hands it to the model instead. Its suite is backend/test_homework_loop.py.
    # The personal data removal tool (jarvis_privacy_removal.py, 2026-11-26,
    # SHIPPED 2026-11-27): find the owner's listings in a cached directory of
    # data brokers, ask those brokers to delete them through his own Gmail App
    # Password, and check afterwards whether they went. Local by default; the
    # two cloud modes raise ONE consent card. The same entry, in the same
    # position, is in backend/_where.py's SHIPPED list. It sits BEFORE
    # jarvis_bench.py, which stays LAST.
    'jarvis_privacy_removal.py'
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
    # only - it never writes the preset table and never switches. Standard
    # library only. The same entry, in the same position, is in
    # backend/_where.py's SHIPPED, above jarvis_bench.py, which stays LAST.
    'jarvis_model_lab.py'
    # The Live Capability Truth Card (jarvis_capability_card.py, 2026-11-29;
    # PR1 of the owner-approved Capability Truth Card plan): a deterministic
    # DATA system message naming every built-in tool, split into offered now /
    # built in but not offered, with one marker that can only say "may ask".
    # Injected directly after the rules block and before any volatile context,
    # so the cached prefix stays a prefix. SHIPS OFF: `[tools]
    # dynamic_tool_routing` missing or "off" builds no message and the request
    # is byte-identical to before. A registry or settings file that cannot be
    # read sends ONE honest UNREADABLE line, never a partial card. The same
    # entry, in the same position, is in backend/_where.py's SHIPPED, above
    # jarvis_bench.py, which stays LAST.
    'jarvis_capability_card.py'
    # The in-place tool router (jarvis_tool_router.py, 2026-11-29; PR2 of the
    # owner-approved Capability Truth Card plan): deterministic selection
    # behind `[tools] dynamic_tool_routing`, replacing the legacy diet in
    # place when "on", carrying the monotonic tool union, and eliminating the
    # full-list fallback in favour of the minimal escape set. Default
    # "shadow" computes and records but still sends the legacy schemas; "off"
    # is today's exact bytes. Its suite is backend/test_tool_router.py. The
    # same entry, in the same position, is in backend/_where.py's SHIPPED,
    # above jarvis_bench.py, which stays LAST.
    'jarvis_tool_router.py'
    # The whole-vault composites (jarvis_vault_tools.py, 2026-11-29;
    # three composites per the owner's ruling of 2026-11-29 21:45).
    'jarvis_vault_tools.py'
    'jarvis_hands_off.py'        # hands off: the owner's own mouse or key pauses a job Atlas is doing in another program; Esc twice ends it (2026-12-19)

    'jarvis_chat_fullness.py'    # how full is this chat: the line under the chat, its switch and the question (2026-12-13)
    'jarvis_show_where.py'       # show me where to click: outline one control in another program, never click it (2026-12-13)
    'jarvis_ui_layout.py'        # screens by chat: a queue of layout commands the apps apply through their own normalizeLayout and answer; chat says what they said (2026-12-06)
    'jarvis_search_everywhere.py' # search everywhere: one question asked of the chats, facts, files and notes searches that already exist; names only, private (2026-12-13)
    'jarvis_unified_search.py'   # "Search my stuff" in Find anything (/api/find); no patch, results are only shown
    'jarvis_chat_meaning.py'     # "find old chats by meaning": sealed fingerprints of kept chats, on this PC only
    'jarvis_setting_preview.py'  # what would this sentence change (the Settings search box); reads only (2026-12-22)

    'jarvis_close_apps.py'       # closing apps on the phone the owner listed, one card per close; no patch
    'jarvis_routines.py'         # routines you say once: a name for a few of the owner's own fast-path sentences, each run as if typed (2026-12-13)
    'jarvis_timeline.py'         # timeline: what was I doing on Tuesday, read on request from chats, habits and mood, nothing kept (2026-12-08)
    'jarvis_memory_fix.py'       # corrects an everyday fact at once, with Undo, and the everyday memory sentences (2026-12-22)
    'jarvis_rules.py'            # Atlas's own rules: what each does, why, and where it came from; read-only (2026-12-22)
    'jarvis_modes.py'            # modes: one sentence for several wording and look settings, previewed first, undone in one (2026-12-08)
    'jarvis_learn_mistakes.py'   # learning from mistakes: no, I meant counts, the playbook check runs overnight by itself (2026-12-14)
    'jarvis_workout.py'          # workout coach: your own training style, kept on this PC, never learned (2026-12-12)
    'jarvis_standing_rules.py'   # standing rules: from now on rules in the owner's own words, listed and removed by chat, how to answer only (2026-12-14)
    'jarvis_big_ask.py'          # asks one question before a big task when a wrong guess would cost: which ones, how, who, how long (the owner's pick of 2026-12-16)
    'jarvis_first_use.py'        # first-use questions: the first time an important tool runs Atlas asks one quiz question about it; every tool has a first-use row (2026-12-19)
    'jarvis_chat_tidy.py'        # fewer stray chats: a continue-there offer and a weekly tidy suggestion, never automatic (2026-12-15)
    'jarvis_habit_offers.py'     # habit offers: a follow-up the owner keeps repeating becomes an offer to make it a default, nothing changes without his yes (2026-12-14)
    'jarvis_ai_news.py'          # AI news from sources the owner trusts (2026-12-21); off by default
    'jarvis_learned_week.py'     # what I learned this week: new facts, rules and corrections in one list, each with Keep or Forget (2026-12-14)
    'jarvis_bedtime.py'          # bedtime work: safe prep, prep plus code or just a list, behind one card (2026-12-27)
    'jarvis_overnight.py'        # overnight research: ask tonight behind one card, the searches run before standby, read the answer in the morning (2026-12-15)
    'jarvis_homework.py'         # the homework loop: the routing replay, the honest explanation, the merge gate that names the seven checks
    'jarvis_task_limits.py'      # what Atlas expects of a coding task, and what a check really proved
    'jarvis_code_box.py'         # the locked box code Atlas writes runs in: only the task's folder, no network, no extra powers (the owner's choice of 2026-12-14); Android app builds use it when it is ready
    'jarvis_fix_loop.py'         # the careful loop around Atlas's own fix jobs: syntax check, three tries, project notebook, trial record (2026-12-30)
    'jarvis_answer_buttons.py'   # buttons inside answers: choices, a number slider or a Do it button, read from the answer's end; a button only types words (2026-12-12)
    'jarvis_outside_log.py'      # What left this PC: the list of outside connections, kept on this PC (2026-12-21)
    'jarvis_voice_fixes.py'      # tap-to-fix for dictation: the owner's words and learned word fixes, encrypted on this PC (2026-12-22)
    'jarvis_trackers.py'         # trackers: gas, sleep and the like, logged by chat into schedule.db beside the named lists, never learned (2026-12-15)
    'jarvis_defender.py'         # asks Windows Defender to check a file that arrived (2026-12-21)
    'jarvis_conversation_review.py'  # review this conversation: local model, one card, one report pull request (2026-12-21)
    'jarvis_upkeep.py'           # the records chore in plain code, asked for in chat: one card, one pull request (2026-12-27)
    'jarvis_pr_worker.py'        # the pull request worker: every open pull request, merged when all seven checks pass, fixed when they fail; off until one card (2026-12-15)
    'jarvis_pr_queue.py'         # which pull requests merge cleanly together: a read-only plan in small batches (the owner, 2026-12-27)
    'jarvis_ai_jobs.py'          # scheduled AI jobs: read-only, the local model, one card for a repeat (2026-12-12)
    'jarvis_scheduled_modes.py'  # scheduled modes: preset, setting and tool steps at set times under one approval card; Internet steps ask each time (2026-12-22)
    'jarvis_preapproval.py'      # a scheduled job's yes is collected when it is set up, pinned, and checked before it runs; allowances you set (2026-12-27)
    'jarvis_model_quiz.py'       # the quiz "test this model" scores, with strict answer reading (2026-12-21)
    'jarvis_model_talk.py'       # choosing what to test, asking about results, the owner's own test questions (2026-12-21)
    'jarvis_download_retry.py'    # model downloads: a dropped connection is retried with backoff under the one card already approved, then says it stopped (2026-12-21)
    'jarvis_confidence.py'       # how sure Atlas is, from evidence (2026-12-21)
    'jarvis_model_test.py'       # "test this model" (2026-12-21): one model at bigger and bigger windows; one ask card
    'jarvis_picture_look.py'     # pictures: zoom into one part of an attached picture, find where something is on it, compare two; secret blackout on every part (2026-12-15)
    'jarvis_ollama_update.py'     # notices a newer Ollama (GitHub, read only) and installs the official signed installer on one card; reached by chat, started by jarvis_tool_updates (2026-12-21)
    'jarvis_app_finder.py'       # "find me an app": F-Droid, GitHub and the web through your web search; installs nothing (2026-12-26)
    'jarvis_texts.py'            # reading the phone's texts when asked and on a schedule you set; the phone's switch is off by default (2026-12-26)
    'jarvis_phone_sync.py'       # phone notes, reminders and chats handed back to the PC (2026-12-27); routes ride on jarvis_setup, no patch
    'jarvis_make_your_own.py'    # "make your own": how to build an idea, or what is in the way (2026-12-27)
    'jarvis_bench.py'
)

# The settings file. Installed only where none exists; never overwritten.
$CONFIG_SRC  = 'rebuilt/jarvis-framework.toml'
$CONFIG_NAME = 'jarvis-framework.toml'

# --- the six patches whose fixes are already IN the rebuilt modules --------
#
# Ten of the backend's twenty-six modules were rebuilt after the originals were
# found to exist nowhere, and two of them - jarvis_memory and jarvis_events -
# were rebuilt WITH the fixes these patches make. So on a backend carrying the
# rebuilt modules, six patches cannot apply: their context lines are the
# unfixed code, which no longer exists.
#
# That is correct and expected, and the script still refused the whole run over
# it, applying none of the other fifteen. The owner was blocked by a state this
# repository created.
#
# Four of the six ALSO patch a surviving file, and that half is still needed.
# backend/rebuilt-patches/ holds those halves, split by target file. The other
# two touch only a rebuilt module and are skipped entirely.
$REBUILT_SUPERSEDES = @{
    'memory-safety.patch'     = 'jarvis_memory.py, already in the rebuild'
    'extraction-wiring.patch' = 'jarvis_events.py, already in the rebuild'
    'bitemporal.patch'        = 'jarvis_memory.py, already in the rebuild'
    'embedding-guard.patch'   = 'jarvis_memory.py only - nothing else to apply'
    'event-allowlist.patch'   = 'jarvis_events.py only - nothing else to apply'
    'approval-notice.patch'   = 'jarvis_events.py, already in the rebuild'
}

$RepoRoot   = Split-Path -Parent $PSScriptRoot
$PatchDir   = Join-Path $RepoRoot 'backend'
$Stamp      = Get-Date -Format 'yyyy-MM-dd-HHmmss'
# The name every throwaway folder under %TEMP% is built from - and it is NOT
# $Stamp above (2026-10-09, the staging race several agents hit on this PC).
#
# $Stamp is a clock reading to the second, and on Windows the clock only moves
# on the system timer tick, so a second run started inside the same second as
# the first reads the SAME value. Five folders under %TEMP% were named from it:
# jarvis-patches-lf-, jarvis-rehearsal-, jarvis-result-check-,
# jarvis-undo-check- and - the one that cost the time - jarvis-suite-state-,
# which is handed to `run_suites.py --state-env`. Every one of them is then
# created with -Force, and removed with Remove-Item -Force at the end of the
# run, so two runs in one second do not merely share a folder: whichever ends
# first DELETES it underneath the other. `remove` (the patcher) then reports
# spurious patch failures, and the suites that `update` started report spurious
# test failures against a config folder that has been deleted mid-run - which
# is why "run it alone again" always made them pass. A name that cannot collide
# is the fix, so it comes from the operating system rather than from a clock.
# `update-jarvis.ps1` names its source folder this way for the same reason.
$RunId      = $([Guid]::NewGuid().ToString('N').Substring(0, 12))
$TempName   = "$Stamp-$RunId"

# The list above is hand-ordered because the order matters, which means it can
# fall behind the directory - and it did: event-allowlist.patch was written,
# documented in backend/README.md, and never added here, so it silently did
# not get applied. A missing patch produces no error anywhere; it just is not
# there. Checked on every run.
#
# Which list applies: the full patches, or the split halves for a backend
# carrying the rebuilt jarvis_memory.py and jarvis_events.py?
#
# Applying: ALWAYS the split halves, because step 3 below copies the rebuilt
# modules in on every run. This used to be decided by looking at the
# backend's jarvis_memory.py, which went wrong two ways: nothing ever copied
# the rebuilt modules in, so a backend without them got the full list and
# patches aimed at a jarvis_memory.py it did not have; and only jarvis_memory
# was looked at, while two of the six skipped patches are about
# jarvis_events.py.
#
# Reverting: whatever is actually there, told by a marker the rebuild puts in
# its own docstring - in either of the two files, not just one.
$SplitDir = Join-Path $PatchDir 'rebuilt-patches'
$UsingRebuilt = -not $Revert
if ($Revert) {
    foreach ($probeName in @('jarvis_memory.py', 'jarvis_events.py')) {
        $probePath = Join-Path $BackendPath $probeName
        if (-not (Test-Path -LiteralPath $probePath)) { continue }
        $head = Get-Content -LiteralPath $probePath -TotalCount 12 -ErrorAction SilentlyContinue
        if ($head -join "`n" -match 'PART RECOVERED, PART REBUILT') { $UsingRebuilt = $true }
    }
}

$onDisk = @(Get-ChildItem -LiteralPath $PatchDir -Filter '*.patch' -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty Name)
$unlisted = @($onDisk | Where-Object { $PATCHES -notcontains $_ })
if ($unlisted.Count -gt 0) {
    Write-Host "  FAIL  $($unlisted.Count) patch file(s) exist but are not in this script's list:" -ForegroundColor Red
    foreach ($u in $unlisted) { Write-Host "          $u" -ForegroundColor Red }
    Write-Host "        Add them to `$PATCHES, in the right place - the order is a" -ForegroundColor Cyan
    Write-Host "        dependency order, not alphabetical. See backend/README.md." -ForegroundColor Cyan
    exit 1
}

function Say($msg, $colour = 'Gray') { Write-Host $msg -ForegroundColor $colour }
function Ok($msg)   { Write-Host "  ok    $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "  skip  $msg" -ForegroundColor Yellow }
function Bad($msg)  { Write-Host "  FAIL  $msg" -ForegroundColor Red }

# --- what this run did, and how it ends --------------------------------------
#
# Audit 2026-09-30 found runs that ended looking like success after something
# failed (a missing module printed FAIL and carried on, -SkipTests said "Done"
# whatever had happened, no exit code was set at the end), and a message that
# said "NOTHING HAS BEEN CHANGED" after the line endings had been rewritten.
# So: every real problem goes in $script:Problems, everything that touched the
# owner's files is recorded in $script:State, and the run ends in ONE place
# (Finish-Run) that says plainly whether it worked and what to do next.
$script:Problems = New-Object System.Collections.ArrayList
$script:Notes    = New-Object System.Collections.ArrayList
$script:State    = @{
    Changed          = $false   # any real file of the owner's touched yet
    Patching         = $false   # in the middle of changing the patched files (not yet safe to stop)
    Damaged          = $false   # the patched files may be HALF changed right now
    Backup           = $null    # _jarvis-backup-<stamp>
    EndingsBackup    = $null    # _jarvis-backup-<stamp>-endings
    EndingsConverted = $false
    Proven           = $false   # the test suites ran, none failed, none skipped
    StartLine        = $null
}
# --- what this run left out, and why ------------------------------------------
#
# Written into the record the run already keeps (`leftOut`, `notInstalled`,
# `summary`) AND said on the screen when the run ends. Until 2026-10-11 a run
# that left patches out recorded one word - `run: partial` - and the owner had no
# way to find out WHAT was missing or WHY: the five patches his own record was
# missing were only found by comparing the manifest against the patch list by
# hand. A record that says "partial" and nothing else reads like a finished
# install, which is the false green this project hunts.
$script:LeftOut = New-Object System.Collections.Generic.List[object]

function Add-LeftOut {
    param([string] $Patch, [string] $Why)
    if (-not $Patch) { return }
    foreach ($e in $script:LeftOut) { if ($e.patch -eq $Patch) { return } }
    [void]$script:LeftOut.Add([ordered]@{ patch = [string]$Patch; why = [string]$Why })
}

# The owner-facing words for one patch. `backend\README.md` is where this script
# already sends the owner ("backend/README.md says what each one was for", in the
# PARTIAL note below), so the record quotes that rather than inventing a second
# description to drift from it. A patch the README does not name is reported by
# its own file name - it is never dropped out of the sentence.
function Get-PatchWords {
    param([string] $Patch)
    $leaf = ($Patch -replace '\.patch$', '')
    $leaf = Split-Path -Leaf $leaf
    $readme = ''
    if ($PatchDir) { $readme = Join-Path $PatchDir 'README.md' }
    if ($readme -and (Test-Path -LiteralPath $readme)) {
        foreach ($line in @(Get-Content -LiteralPath $readme -ErrorAction SilentlyContinue)) {
            if ($line -match [regex]::Escape($leaf)) {
                $t = ($line -replace '^\s*[-*#]+\s*', '').Trim()
                if ($t.Length -gt 0) { return $t }
            }
        }
    }
    return $Patch
}

# The sentence a person reads. One per run, naming every feature that is not
# there, so "run: partial" cannot be the whole story.
function Get-LeftOutSummary {
    param($LeftOut)
    $recs = @([object[]] $LeftOut)
    if ($recs.Count -eq 0) { return '' }
    $words = @()
    foreach ($e in $recs) { $words += (Get-PatchWords ([string]$e.patch)) }
    return "NOT FULLY INSTALLED: $($recs.Count) patch(es) were left out, so these are NOT " +
           "there: " + ($words -join '; ') + "."
}
function Add-Problem($msg, [switch] $Damaged) {
    [void]$script:Problems.Add([string]$msg)
    if ($Damaged) { $script:State.Damaged = $true }
}
function Add-Note($msg)    { [void]$script:Notes.Add([string]$msg) }

# One PowerShell line that puts every file this run backed up back where it
# was. The patch backup goes first and the line-endings backup second, so the
# oldest copy (the owner's own, CRLF) wins where a file is in both.
function Get-RestoreCommand {
    $dirs = @()
    foreach ($d in @($script:State.Backup, $script:State.EndingsBackup)) {
        if ($d -and (Test-Path -LiteralPath $d)) { $dirs += ("'" + ($d -replace "'", "''") + "'") }
    }
    if ($dirs.Count -eq 0) { return $null }
    $dest = "'" + ($BackendPath -replace "'", "''") + "'"
    return ('foreach ($d in ' + ($dirs -join ',') + ') { Get-ChildItem -LiteralPath $d | Copy-Item -Destination ' + $dest + ' -Recurse -Force }')
}

# The end of every run. Never returns.
function Finish-Run {
    param([string] $Kind = 'apply')
    $bar = ('=' * 68)
    Write-Host ""
    if ($script:Problems.Count -gt 0) {
        Write-Host $bar -ForegroundColor Red
        Write-Host " DONE WITH PROBLEMS - do not trust this update yet" -ForegroundColor Red
        Write-Host $bar -ForegroundColor Red
        $n = 0
        foreach ($p in $script:Problems) {
            $n++
            Write-Host "  $n. $p" -ForegroundColor Red
        }
        Write-Host ""
        $restore = Get-RestoreCommand
        if ($script:State.Damaged) {
            Write-Host "Some of your backend files WERE changed before this went wrong, and the" -ForegroundColor Yellow
            Write-Host "patched files may be HALF updated." -ForegroundColor Yellow
            if ($script:State.EndingsConverted) {
                Write-Host "That includes their line endings (CRLF to LF)." -ForegroundColor Yellow
            }
            Write-Host "Atlas may not start correctly until that is fixed. Do NOT start it yet." -ForegroundColor Yellow
            if ($restore) {
                Write-Host "To put every file back exactly as it was, paste this one line:" -ForegroundColor Cyan
                Write-Host "    $restore" -ForegroundColor Cyan
                Write-Host "Then, if Atlas is running, close it and start it again." -ForegroundColor Cyan
            }
        } elseif ($script:State.Changed) {
            Write-Host "Your backend files WERE changed by this run, and the patches themselves are on;" -ForegroundColor Yellow
            Write-Host "the problems above are about the rest. Close Atlas and start it again only" -ForegroundColor Yellow
            Write-Host "once you have read them." -ForegroundColor Yellow
            if ($restore) {
                Write-Host "To undo the whole update instead, paste this one line:" -ForegroundColor Cyan
                Write-Host "    $restore" -ForegroundColor Cyan
            }
        } else {
            Write-Host "None of your backend files were changed by this run." -ForegroundColor Green
        }
        if ($script:Notes.Count -gt 0) {
            foreach ($t in $script:Notes) { Write-Host "  note: $t" -ForegroundColor Yellow }
        }
        Write-Host ""
        Write-Host "What to do: read the problem list above, fix the first one, run the" -ForegroundColor Cyan
        Write-Host "same command again. If it is not clear, send back the log file." -ForegroundColor Cyan
        if ($script:RunLog) { Write-Host "Log: $($script:RunLog)" -ForegroundColor Cyan }
        exit 1
    }
    Write-Host $bar -ForegroundColor Green
    if ($Kind -eq 'revert')            { Write-Host " FINISHED - the patches were taken off" -ForegroundColor Green }
    elseif ($script:State.Proven)      { Write-Host " ALL DONE - the backend is patched and proven" -ForegroundColor Green }
    else                               { Write-Host " DONE - no problems, but NOT fully proven (see below)" -ForegroundColor Yellow }
    Write-Host $bar -ForegroundColor Green
    foreach ($t in $script:Notes) { Write-Host "  note: $t" -ForegroundColor Yellow }
    Write-Host ""
    if ($script:State.Changed) {
        Write-Host "Restart Atlas (close it and start it again) so it uses the new files." -ForegroundColor Cyan
    }
    if ($script:State.StartLine) {
        Write-Host "Start it (one line), and watch its 'token' line - it should say Windows Credential Manager:" -ForegroundColor Cyan
        Write-Host "    $($script:State.StartLine)" -ForegroundColor Cyan
    }
    if ($script:State.Backup -and (Test-Path -LiteralPath $script:State.Backup)) {
        Write-Host "Your files from before this run are in:  $($script:State.Backup)" -ForegroundColor Gray
    }
    if ($script:State.EndingsBackup -and (Test-Path -LiteralPath $script:State.EndingsBackup)) {
        Write-Host "Your files from before the line-endings change:  $($script:State.EndingsBackup)" -ForegroundColor Gray
    }
    Write-Host 'Nothing deletes old _jarvis-backup-* folders on its own. To clear old ones, tell Atlas' -ForegroundColor Gray
    Write-Host '"clear old update backups": it lists them, keeps the newest 3 updates, and waits for your yes.' -ForegroundColor Gray
    # Say what was left out, in the same words the record now carries, whenever
    # the run ends and something was (2026-10-11). This is the screen the owner
    # actually reads at the end of an install.
    if ($script:LeftOut -and $script:LeftOut.Count -gt 0) {
        Write-Host ""
        Write-Host "  NOT FULLY INSTALLED - these were left out of this run:" -ForegroundColor Yellow
        foreach ($e in $script:LeftOut) {
            Write-Host "    $($e.patch) - $($e.why)" -ForegroundColor Yellow
        }
        Write-Host "    $((Get-LeftOutSummary -LeftOut ([object[]] $script:LeftOut)))" -ForegroundColor Yellow
    }    if ($script:RunLog) { Write-Host "Log: $($script:RunLog)" -ForegroundColor Gray }
    exit 0
}

# Any error nobody planned for (a locked file, a full disk) lands here instead
# of scrolling past as a red block with no hint what state the files are in.
trap {
    Write-Host ""
    Write-Host "  FAIL  The script stopped unexpectedly: $($_.Exception.Message)" -ForegroundColor Red
    if ($script:State.Patching) {
        Add-Problem "The script stopped unexpectedly: $($_.Exception.Message)" -Damaged
    } else {
        Add-Problem "The script stopped unexpectedly: $($_.Exception.Message)"
    }
    Finish-Run
}

# --- which Python ------------------------------------------------------------
#
# NOT simply `python`. On a fresh Windows 11 that name is a Microsoft Store
# shortcut (an "App Execution Alias" in ...\WindowsApps\) that does not run
# Python at all: it prints "Python was not found" and exits 9009. This script
# used to run the tests with whatever `python` was, so on such a PC every
# suite would have "failed", and the summary said a failure is a real
# finding - when all it meant was "Python is not installed".
#
# So each candidate is actually RUN, and must print its own real path. `py -3`
# first: the launcher the python.org installer puts in C:\Windows is never the
# Store shortcut. Returns $null when there is no working Python.
function Find-Python {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        foreach ($cand in @('py -3', 'python', 'python3')) {
            $parts = $cand -split ' '
            $cmd = Get-Command $parts[0] -CommandType Application -ErrorAction SilentlyContinue |
                   Select-Object -First 1
            if (-not $cmd) { continue }
            $pre = @()
            if ($parts.Count -gt 1) { $pre = @($parts[1..($parts.Count - 1)]) }
            $out = @(& $cmd.Source @pre -c "import sys; print(sys.executable); print('%d.%d' % sys.version_info[:2])" 2>$null)
            if ($LASTEXITCODE -ne 0 -or $out.Count -lt 2) {
                if ($cmd.Source -match '\\WindowsApps\\') {
                    $script:PythonStubSeen = $cmd.Source
                }
                continue
            }
            $exe = "$($out[0])".Trim()
            if (-not $exe -or -not (Test-Path -LiteralPath $exe)) { continue }
            return @{ Exe = $exe; Version = "$($out[1])".Trim(); Via = $cand }
        }
    } finally {
        $ErrorActionPreference = $prev
    }
    return $null
}

# Why there is no Python, in words a person can act on.
function Explain-NoPython {
    if ($script:PythonStubSeen) {
        Say "  The only 'python' on this PC is the Microsoft Store shortcut:" Yellow
        Say "    $($script:PythonStubSeen)" Yellow
        Say "  It is not Python. Install the real one (one line, then open a NEW" Cyan
        Say "  PowerShell window so it is found):" Cyan
    } else {
        Say "  No Python was found on this PC. Install it (one line, then open a" Cyan
        Say "  NEW PowerShell window so it is found):" Cyan
    }
    Say "    winget install Python.Python.3.12" Cyan
    Say "  Then run this script again." Cyan
}
$script:PythonStubSeen = $null

# --- where is everything -----------------------------------------------------

if (-not (Test-Path -LiteralPath $BackendPath)) {
    Bad "No folder at: $BackendPath"
    Say ""
    Say "Point it at the folder holding jarvis_hud.py:" Cyan
    Say "    powershell -ExecutionPolicy Bypass -File .\scripts\apply-patches.ps1 -BackendPath `"D:\your\path`"" Cyan
    exit 1
}
if (-not (Test-Path -LiteralPath (Join-Path $BackendPath 'jarvis_hud.py'))) {
    Bad "That folder exists but has no jarvis_hud.py in it: $BackendPath"
    Say "  Point it at your own Atlas backend folder - the one with jarvis_hud.py in it -" Yellow
    Say "  not at this repository, and not at OpenJarvis (an unrelated project with a similar name)." Yellow
    Say "  docs\INSTALL.md, step 1.3, says where the backend files come from." Yellow
    exit 1
}

# `patch` is not on a stock Windows box; `git apply` is, if Git is installed.
$UseGit = $null -ne (Get-Command git -ErrorAction SilentlyContinue)
if (-not $UseGit -and -not (Get-Command patch -ErrorAction SilentlyContinue)) {
    Bad 'Neither git nor patch is on PATH, and one of them is needed.'
    Say "  Install Git for Windows: https://git-scm.com/download/win" Cyan
    exit 1
}

# --- a log of this run -------------------------------------------------------
#
# Everything this script prints also goes to a file (ease-of-use audit
# 2026-09-27, #8i: the only record of a run used to be a window that was
# closed afterwards). One file per run, in _jarvis-logs inside the backend
# folder, beside the _jarvis-backup-<date> folders. It holds what is printed
# here and nothing else - no token or key is ever printed by this script.
# The transcript ends when this PowerShell process does (the INSTALL line
# runs the script in a process of its own, with -File).
$RunLog = $null
try {
    $logDir = Join-Path $BackendPath '_jarvis-logs'
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $RunLog = Join-Path $logDir "apply-patches-$Stamp.txt"
    Start-Transcript -LiteralPath $RunLog -Append | Out-Null
} catch {
    $RunLog = $null
}

Say ""
Say "Backend : $BackendPath"
Say "Patches : $PatchDir"
Say "Tool    : $(if ($UseGit) { 'git apply' } else { 'patch' })"
if ($RunLog) { Say "Log     : $RunLog (a copy of everything printed here)" }
else { Say "Log     : none - the log file could not be started, so copy this window if you need a record" Yellow }

# --- where the classification of this run is written (docs/UPDATER-REDESIGN section 5
# step 1) ---------------------------------------------------------------------
#
# Resolved HERE, before the script changes directory: a relative name is then
# relative to the folder the command was run from, not to whatever folder the
# rehearsal is standing in when the file is written.
$StateJsonPath = ''
if ($StateJson) {
    $StateJsonPath = $StateJson
    if (-not [IO.Path]::IsPathRooted($StateJsonPath)) {
        $StateJsonPath = Join-Path (Get-Location).Path $StateJsonPath
    }
}

# --- where the record of a finished run is kept (docs/UPDATER-REDESIGN section 5
# step 2) ----------------------------------------------------------------------
#
# Beside the backend, which is what section 4.1 asks for ("a file the owner's
# folder carries"), and only ever a HASH of a backend file: nothing of the
# owner's own text is copied into it. `-Manifest none` turns the whole step off,
# exactly as -StateJson's absence turns step 1 off. -Manifest <path> puts it
# somewhere else (used by the tests to keep two records apart).
$ManifestPath = Join-Path $BackendPath '_jarvis-state.json'
if ($Manifest -eq 'none') { $ManifestPath = '' }
elseif ($Manifest) { $ManifestPath = $Manifest }
# No record of an earlier run beside this backend: this is the first run on it,
# as on a new PC. Looked at HERE, before anything writes one. Step "new PC" near
# the end uses it.
$FirstRunHere = -not ($ManifestPath -and (Test-Path -LiteralPath $ManifestPath))
# The record this run reads at the start, once it is known to be usable, and the
# files whose hashes this run could NOT tie to a patch verdict.
$script:ManifestCurrent = $null
$script:ManifestUnmatched = @()
$script:ManifestKeep = @()
# Set when a recorded file has changed since the last good run: a run that found
# drift must not replace the record it found the drift against (see the write
# step near the end).
$script:ManifestDrifted = $false

# --- a backend folder inside ANOTHER git repository --------------------------
#
# `git apply` behaves differently inside a repository than outside one: it
# applies the repository's own line-ending rules (.gitattributes, autocrlf) to
# the files it reads. The rehearsal runs on a copy in %TEMP% - outside any
# repository - so a real run inside one could behave differently from the
# rehearsal that was meant to predict it (reproduced 2026-09-30 with a
# `*.py text eol=crlf` attribute: the same patch applied inside the repository
# and was refused outside it). So every git call here is told to stop looking
# for a repository at the folder ABOVE the backend (GIT_CEILING_DIRECTORIES):
# rehearsal and real run then behave the same. And after the real run the
# result is checked again (Test-StackReverses).
$script:GitCeiling = $null
if ($UseGit) {
    $resolvedBackend = (Resolve-Path -LiteralPath $BackendPath).Path
    $ceil = Split-Path -Parent $resolvedBackend
    if ($ceil) { $script:GitCeiling = $ceil }
    $prevEapG = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $topOk = $false
    $topOut = @()
    try {
        $topOut = @(& git -C $resolvedBackend rev-parse --show-toplevel 2>$null)
        $topOk = ($LASTEXITCODE -eq 0)
    } catch { $topOk = $false } finally { $ErrorActionPreference = $prevEapG }
    if ($topOk -and $topOut.Count -gt 0) {
        $top = "$($topOut[0])".Trim().Replace('/', [IO.Path]::DirectorySeparatorChar)
        $sameTop = $false
        try { $sameTop = ((Resolve-Path -LiteralPath $top).Path.TrimEnd('\', '/') -eq $resolvedBackend.TrimEnd('\', '/')) } catch { $sameTop = $false }
        if (-not $sameTop) {
            Say "Git     : this backend folder sits inside another git repository ($top)." Yellow
            Say "          git is told to ignore that repository for this run, so the rehearsal and" Yellow
            Say "          the real run behave the same." Yellow
            Add-Note "the backend folder sits inside the git repository at $top; git was told to ignore it for this run"
        }
    }
}

# --- substitute the split patches, if the rebuilt modules are installed ------
if ($UsingRebuilt) {
    $swapped = @()
    foreach ($name in $PATCHES) {
        if (-not $REBUILT_SUPERSEDES.ContainsKey($name)) { $swapped += $name; continue }
        $half = Join-Path $SplitDir $name
        if (Test-Path -LiteralPath $half) {
            $swapped += "rebuilt-patches\$name"
        }
        else {
            # The whole patch is superseded AND it has no surviving half, so it
            # is left out. SAID OUT LOUD, not dropped quietly (2026-10-11):
            # this branch used to be a silent omission, and "a patch that was
            # never applied and nothing said so" is the shape that has cost
            # this project several merges. The property that makes leaving it
            # out safe - that such a patch edits ONLY files a rebuilt module
            # replaces, so no surviving half is lost - is asserted by
            # backend/test_shipped_modules.py, which turns a patch that starts
            # touching a live file into a failure instead of a silence.
            # NOT recorded as left out (2026-12-30): its changes ARE installed, by
            # the rebuilt module. Recording it ended every run on such a PC with
            # "NOT FULLY INSTALLED ... these are NOT there", naming two safety
            # fixes that were there.
            Say "          $name - nothing to apply: already in the rebuilt modules ($($REBUILT_SUPERSEDES[$name]))" Gray
        }
    }
    $PATCHES = $swapped
}

# --- line endings ------------------------------------------------------------
#
# A unified diff's context lines must match the target byte for byte, so CRLF
# on either side breaks every hunk of every patch at once. `git apply` reports
# it as "patch does not apply", which sends you looking for a wrong patch.
# There are two sides and they are handled differently.
#
# THE PATCH FILES - fixed here, silently, every run.
#
# This cost a whole run of twenty. The patches are LF in the repository, but a
# Windows clone with the default `core.autocrlf=true` writes them to disk as
# CRLF, and `.gitattributes` (which says `*.patch -text`) does NOT retroactively
# rewrite files that were already checked out before it existed. So a clone
# made last week still has CRLF patches today, `git checkout -- .` does not
# touch them, and all twenty fail with an error that names none of this.
#
# Rather than ask anyone to fix their working tree, every patch is copied to a
# temp folder with its endings forced to LF and the copy is what gets applied.
# Nothing in the repository or the backend is rewritten. It is correct on a
# machine where the files were already LF, so there is no case to detect.
#
# THE FILES THE PATCHES WRITE - the other side, and not fixed here. `git apply`
# writes its result through git's own conversion too, so `core.autocrlf=true`
# turns an LF patch on an LF target into a CRLF file however clean the patch
# is. That half is pinned at the one call that writes anything (Invoke-Patch,
# with `-c core.autocrlf=false -c core.eol=lf`); the comment there has the
# measured bytes.
$LfDir = Join-Path ([IO.Path]::GetTempPath()) "jarvis-patches-lf-$TempName"
New-Item -ItemType Directory -Path $LfDir -Force | Out-Null

# Copies $Src to $Dest with every CRLF made LF. Returns how many it changed.
function Copy-AsLf {
    param([string] $Src, [string] $Dest)
    # Byte-level. Get-Content/Set-Content would re-encode, and a patch can
    # carry any bytes its target carries.
    $raw = [IO.File]::ReadAllBytes($Src)
    $buf = New-Object 'System.Collections.Generic.List[byte]'
    $dropped = 0
    for ($i = 0; $i -lt $raw.Length; $i++) {
        # Drop a CR only when it is part of CRLF. A bare CR inside a line is
        # content and stays.
        if ($raw[$i] -eq 13 -and $i + 1 -lt $raw.Length -and $raw[$i + 1] -eq 10) {
            $dropped++
            continue
        }
        $buf.Add($raw[$i])
    }
    [IO.File]::WriteAllBytes($Dest, $buf.ToArray())
    return $dropped
}

$crlfPatches = 0
foreach ($name in $PATCHES) {
    $src = Join-Path $PatchDir $name
    if (-not (Test-Path -LiteralPath $src)) { continue }
    $flat = Split-Path -Leaf $name
    $crlfPatches += (Copy-AsLf -Src $src -Dest (Join-Path $LfDir $flat))
}
# Everything that applies a patch reads from here, never from $PatchDir.
$PatchSrc = $LfDir
if ($crlfPatches -gt 0) {
    Say "Endings : normalised $crlfPatches CRLF line(s) to LF in a temp copy of" Yellow
    Say "          the patches (your files are untouched - that is git's" Yellow
    Say "          autocrlf having written them that way, not anything you did)" Yellow
}

# --- earlier versions of each patch ------------------------------------------
#
# Whether a patch is on is found out by taking it off (git apply --reverse),
# and that only works with the EXACT text that went on. Several patches were
# edited after they were first published. A backend that got the older text
# could not take it off with the newer one, so the run stopped with "will
# not apply" and there was nothing the owner could do about it.
#
# backend/patch-history holds every earlier committed text of every patch
# (tools/build_patch_history.py writes it; backend/test_patch_history.py
# fails if it falls behind). index.tsv lists them newest first per patch,
# tab-separated: patch, file, commit, date, subject. When the current text
# of a patch will not come off, step (c) below tries these, newest first.
$HistDir = Join-Path $PatchDir 'patch-history'
$History = @{}
$histIndex = Join-Path $HistDir 'index.tsv'
if (Test-Path -LiteralPath $histIndex) {
    foreach ($line in [IO.File]::ReadAllLines($histIndex)) {
        if (-not $line -or $line.StartsWith('#')) { continue }
        $cols = $line.Split([char]9)
        if ($cols.Count -lt 4) { continue }
        $subject = ''
        if ($cols.Count -gt 4) { $subject = $cols[4] }
        if (-not $History.ContainsKey($cols[0])) { $History[$cols[0]] = @() }
        $History[$cols[0]] += @{ File = $cols[1]; Commit = $cols[2]; Date = $cols[3]; Subject = $subject }
    }
}

# The older texts to try for one entry of $PATCHES, newest first, each an
# LF copy in $LfDir: @{ File = <LF copy>; Label = <plain words> }. Written to
# the pipeline one by one - call it inside @( ) to get a list.
#
# For a split half (rebuilt-patches\x.patch) the FULL x.patch is tried too,
# as it is now and then its older texts: runs before the split existed put
# the whole patch on, and the half alone may not match what they left.
function Get-OlderVersions {
    param([string] $Name)
    $key = $Name -replace '\\', '/'
    $keys = @($key)
    $leaf = ($key -split '/')[-1]
    if ($key -ne $leaf) { $keys += $leaf }
    foreach ($k in $keys) {
        if ($k -ne $key) {
            $whole = Join-Path $PatchDir $k
            if (Test-Path -LiteralPath $whole) {
                $dest = Join-Path $LfDir ('older__whole__' + $leaf)
                [void](Copy-AsLf -Src $whole -Dest $dest)
                @{ File = $dest; Label = "the whole $k, as it is now (from before the split into rebuilt-patches)" }
            }
        }
        if (-not $History.ContainsKey($k)) { continue }
        foreach ($h in $History[$k]) {
            # index.tsv writes '/', which Windows reads as '\'.
            $src = Join-Path $HistDir $h.File
            if (-not (Test-Path -LiteralPath $src)) { continue }
            $dest = Join-Path $LfDir ('older__' + ($h.File -replace '[\\/]', '__'))
            [void](Copy-AsLf -Src $src -Dest $dest)
            $short = $h.Commit
            if ($short.Length -gt 7) { $short = $short.Substring(0, 7) }
            $day = $h.Date
            if ($day.Length -gt 10) { $day = $day.Substring(0, 10) }
            @{ File = $dest; Label = "the older $k from $day (commit $short)" }
        }
    }
}

# THE BACKEND FILES - reported, never fixed. Rewriting someone's source to
# make a patch fit is a much bigger thing to do silently than it looks.
$probe = Join-Path $BackendPath 'jarvis_hud.py'
if (Test-Path -LiteralPath $probe) {
    $bytes = [IO.File]::ReadAllBytes($probe)
    $crlf = 0
    for ($i = 1; $i -lt $bytes.Length; $i++) {
        if ($bytes[$i] -eq 10 -and $bytes[$i - 1] -eq 13) { $crlf++ }
    }
    $lf = 0
    foreach ($b in $bytes) { if ($b -eq 10) { $lf++ } }
    if ($crlf -gt 0) {
        Say "Endings : jarvis_hud.py has $crlf CRLF line(s) of $lf" Yellow
        Say "          The patches are LF. If they will not apply, THIS is why," Yellow
        Say "          not a wrong patch. Say so and it gets handled properly." Yellow
    } else {
        Say "Endings : LF, which is what the patches expect"
    }
}

# --- backend files with Windows line endings (CRLF) ------------------------------
#
# The patches are LF. A backend .py file that has CRLF lines can take none of
# their hunks: the patch tool compares context byte for byte, so the run said
# "will not apply" for nearly every patch (seen 2026-09-30: jarvis_hud.py had
# 3375 CRLF lines of 3375, and the script's own warning above was the whole
# answer). Rewriting someone's source is not done silently: it needs
# -FixLineEndings, and every file it changes is copied to
# _jarvis-backup-<date>-endings first.
#
# WHEN the rewrite happens matters (audit 2026-09-30). It used to run right
# here, before the missing-file check and before the rehearsal, so a run that
# then stopped with "NOTHING HAS BEEN CHANGED" had in fact rewritten the
# owner's files. Now this section only FINDS the CRLF files. The rehearsal
# runs on a copy converted the same way (Reset-Rehearsal), and the real files
# are converted (Convert-BackendEndings) only after the rehearsal succeeded
# and every other check has passed.
function Get-CrlfFiles {
    $endTargets = @{}
    foreach ($pname in $PATCHES) {
        $pf = Join-Path $PatchSrc (Split-Path -Leaf $pname)
        if (-not (Test-Path -LiteralPath $pf)) { continue }
        foreach ($pl in [IO.File]::ReadAllLines($pf)) {
            if ($pl.StartsWith('+++ b/')) {
                # Up to a tab: diff -u writes the file's date after one.
                $endTargets[($pl.Substring(6) -split "`t")[0].Trim()] = $true
            }
        }
    }
    $found = @()
    foreach ($tname in ($endTargets.Keys | Sort-Object)) {
        $tp = Join-Path $BackendPath $tname
        if (-not (Test-Path -LiteralPath $tp)) { continue }
        $tb = [IO.File]::ReadAllBytes($tp)
        $tc = 0
        for ($ti = 1; $ti -lt $tb.Length; $ti++) {
            if ($tb[$ti] -eq 10 -and $tb[$ti - 1] -eq 13) { $tc++ }
        }
        if ($tc -gt 0) { $found += [pscustomobject]@{ Name = $tname; Path = $tp; Count = $tc } }
    }
    return $found
}

# Rewrites each CRLF file with LF, one file at a time (temp file, then
# replace), after copying it to the endings backup. If any file cannot be
# replaced - the usual reason is Atlas still running and holding it open -
# every file already converted is put back from the backup, the temp files
# are removed, and the run stops saying which file it was. Only called once
# nothing else can stop the run first.
function Convert-BackendEndings {
    param($Files)
    $endBackup = Join-Path $BackendPath "_jarvis-backup-$Stamp-endings"
    New-Item -ItemType Directory -Force -Path $endBackup | Out-Null
    $script:State.EndingsBackup = $endBackup
    $script:State.Changed = $true
    $script:State.Patching = $true
    Say "Endings : -FixLineEndings: $($Files.Count) backend file(s) have CRLF. Each is copied to" Yellow
    Say "          $endBackup" Yellow
    Say "          first, then rewritten with LF (nothing else about it changes)." Yellow
    $done = @()
    foreach ($cf in $Files) {
        $tmpLf = $cf.Path + ".lf-tmp"
        try {
            Copy-Item -LiteralPath $cf.Path -Destination (Join-Path $endBackup $cf.Name) -Force
            $changed = Copy-AsLf -Src $cf.Path -Dest $tmpLf
            Move-Item -LiteralPath $tmpLf -Destination $cf.Path -Force
            $done += $cf
            $script:State.EndingsConverted = $true
            Say "          $($cf.Name): $changed line(s) now LF"
        } catch {
            $why = $_.Exception.Message
            Bad "$($cf.Name) could not be rewritten: $why"
            $undone = @()
            $stuck = @()
            foreach ($d in $done) {
                try {
                    Copy-Item -LiteralPath (Join-Path $endBackup $d.Name) -Destination $d.Path -Force
                    $undone += $d.Name
                } catch { $stuck += $d.Name }
            }
            Get-ChildItem -LiteralPath $BackendPath -Filter '*.lf-tmp' -File -ErrorAction SilentlyContinue |
                Remove-Item -Force -ErrorAction SilentlyContinue
            if ($stuck.Count -eq 0) {
                # Everything is as it was. Say so - and only then.
                $script:State.EndingsConverted = $false
                $script:State.Changed = $false
                $script:State.Patching = $false
                Add-Problem "$($cf.Name) is locked or could not be replaced ($why). Close Atlas (and anything else that has that file open), then run this again. Files already converted ($($undone.Count)) were put back from $endBackup; nothing of yours is changed."
            } else {
                Add-Problem "$($cf.Name) is locked or could not be replaced ($why), and $($stuck -join ', ') could not be put back either. Close Atlas, then paste the restore line below." -Damaged
            }
            Finish-Run
        }
    }
    $script:State.Patching = $false
}

$crlfFiles = @(Get-CrlfFiles)
if ($crlfFiles.Count -gt 0) {
    if ($FixLineEndings) {
        Say "Endings : -FixLineEndings: $($crlfFiles.Count) backend file(s) have CRLF. They are rehearsed on a" Yellow
        Say "          converted copy first. Only if the whole rehearsal works are the real files" Yellow
        Say "          converted - each copied to a _jarvis-backup-$Stamp-endings folder first." Yellow
        Say "          Until then nothing of yours is touched." Yellow
    } else {
        Say "Endings : $($crlfFiles.Count) backend file(s) the patches change have Windows line endings:" Yellow
        foreach ($cf in $crlfFiles) { Say "          $($cf.Name) ($($cf.Count) CRLF lines)" Yellow }
        Say "          That is why patches say 'not onto the files as they are'. To fix it, run" Yellow
        Say "          this same command again with  -FixLineEndings  on the end: each file is" Yellow
        Say "          copied to a backup folder first, then only its line endings change." Yellow
    }
}
Say ""

# Is this Python process the Atlas that runs THIS backend folder?
#
# WHAT THIS REPLACED, AND WHY (2026-10-08). The rule used to be: a Python
# process whose command line contains the backend folder, OR contains
# "jarvis_hud.py". Neither half was anchored to the folder being patched:
#
#   * the second half matched the owner's own app in ITS folder while this
#     script was rehearsing on a copy, so a run refused over a folder nothing
#     was using. On the owner's PC that was 37 checks red in
#     backend/test_apply_outcomes.py, and the process the refusal named
#     (pid 34612) was the owner's live backend, which that run never touched.
#     It had been read twice before as something else: once as "the owner's app
#     is up" (true - but not the folder being patched) and once as a race.
#   * the first half matched ANY file inside the folder, so
#     `python.exe <backend folder>\test_x.py` - how run_suites.py starts every
#     suite, and how a person runs one by hand - counted as Atlas running too.
#
# A PORT PROBE WAS CONSIDERED AND REJECTED. jarvis_hud.py's port is a
# machine-wide fact and the owner's app holds it while this script rehearses on
# a copy, so probing it would refuse exactly the rehearsals the incident was
# about - and it still could not say WHICH folder the answering program runs
# from. The question here is per-folder, and only the command line carries the
# folder. So: no port probe.
#
# WHAT THIS STILL CANNOT DO, PLAINLY. Windows will not let one process read
# another's working directory, so a command line that names jarvis_hud.py with
# no folder at all - `py -3 jarvis_hud.py`, the line setup-jarvis.ps1 gives the
# owner - cannot be tied to a folder; it is read as a hit, the refusing side.
# A process whose command line cannot be read at all (an elevated one) is
# invisible to any of this, and Get-RunningBackend says how many of those there
# were rather than pretending there were none.
#
# update-jarvis.ps1 carries the same rule, verbatim, and the two are checked
# against each other - see backend/test_apply_outcomes.py.
function Test-NamesThisBackendsHud {
    param([string] $Cmd, [string] $Backend)

    if (-not $Cmd) { return $false }
    $bp = ([string]$Backend).TrimEnd('\', '/')
    if (-not $bp) { return $false }

    # 1. The shape the desktop app starts it with - the whole path:
    #    python.exe "C:\...\Desktop program\jarvis_hud.py"
    if ($Cmd.IndexOf($bp + '\jarvis_hud.py', [StringComparison]::OrdinalIgnoreCase) -ge 0) { return $true }
    if ($Cmd.IndexOf($bp + '/jarvis_hud.py', [StringComparison]::OrdinalIgnoreCase) -ge 0) { return $true }

    # 2. A launch that names no folder: `py -3 jarvis_hud.py` from inside the
    #    backend folder, or `python -m jarvis_hud`. See "cannot do" above.
    if ($Cmd -match '(^|[\s"''=])jarvis_hud\.py([\s"'']|$)') { return $true }
    if ($Cmd -match '-m\s+jarvis_hud([\s"''=]|$)') { return $true }

    # 3. The same file spelled another way: an 8.3 short name, ./.., a forward
    #    slash. Resolve each candidate's folder and compare it with the folder
    #    being patched. Reached only when the command line already names
    #    jarvis_hud.py somewhere, so the common path above stays cheap.
    foreach ($m in [regex]::Matches($Cmd, '(?i)[^\s"'']*jarvis_hud\.py')) {
        $t = $m.Value.Trim('"', "'")
        $dir = Split-Path -Path $t -Parent
        if (-not $dir) { continue }
        $cand = $dir
        # A relative one is read against the folder being patched, the only
        # folder whose Atlas this check is about.
        if (-not [System.IO.Path]::IsPathRooted($dir)) { $cand = Join-Path $bp $dir }
        try {
            $full = (Get-Item -LiteralPath $cand -ErrorAction Stop).FullName.TrimEnd('\', '/')
            if ($full -eq $bp) { return $true }
        } catch { }
    }
    return $false
}

# A running Atlas has its files open (Windows will not let a locked file be
# replaced) and keeps running the OLD code from memory after they change. Best
# effort: a Python program whose command line names THIS backend's own
# jarvis_hud.py - see Test-NamesThisBackendsHud above for what that means and
# what it cannot see. -Force skips it. Returns a list of short descriptions.
function Get-RunningBackend {
    $found = @()
    $script:UnreadablePython = @()
    try {
        $bp = (Resolve-Path -LiteralPath $BackendPath).Path
        $rows = @()
        if (Get-Command Get-CimInstance -ErrorAction SilentlyContinue) {
            foreach ($p in @(Get-CimInstance -ClassName Win32_Process -ErrorAction Stop)) {
                $rows += @{ Id = [int]$p.ProcessId; Name = "$($p.Name)"; Cmd = "$($p.CommandLine)" }
            }
        } else {
            # Not Windows (this is how the tests reach the check).
            foreach ($l in @(& ps -eo 'pid=,comm=,args=' 2>$null)) {
                $m = [regex]::Match("$l", '^\s*(\d+)\s+(\S+)\s+(.*)$')
                if ($m.Success) { $rows += @{ Id = [int]$m.Groups[1].Value; Name = $m.Groups[2].Value; Cmd = $m.Groups[3].Value } }
            }
        }
        foreach ($r in $rows) {
            if ($r.Id -eq $PID) { continue }
            if ($r.Name -notmatch '^(py|pyw|python[0-9.]*|pythonw[0-9.]*)(\.exe)?$') { continue }
            if (-not $r.Cmd) {
                # A Python program that will not say what it is running (an
                # elevated one). Named below, never silently counted as "not
                # Atlas".
                $script:UnreadablePython += "$($r.Id)"
                continue
            }
            if (Test-NamesThisBackendsHud -Cmd $r.Cmd -Backend $bp) {
                $found += "process $($r.Id): $($r.Name)"
            }
        }
    } catch { }
    return $found
}

function Assert-JarvisClosed {
    if ($Force) { return }
    $running = @(Get-RunningBackend)
    if ($script:UnreadablePython.Count -gt 0) {
        Warn "$($script:UnreadablePython.Count) Python program(s) would not say what they are running (pid $($script:UnreadablePython -join ', ')). If one of them is Atlas, this check cannot see it - close Atlas by hand first."
    }
    if ($running.Count -eq 0) { return }
    Say ""
    Bad "Atlas (or something else using this backend folder) looks like it is still running:"
    foreach ($r in $running) { Say "          $r" Red }
    Say "  Close Atlas first (quit the desktop app from the tray, or close the PowerShell" Cyan
    Say "  window it runs in), then run this again. To go ahead anyway, add  -Force." Cyan
    Say "  NOTHING HAS BEEN CHANGED." Yellow
    Add-Problem "Atlas looks like it is still running ($($running -join '; ')). Close it, then run this again (or add -Force)."
    Finish-Run
}

# --- how to run one patch ----------------------------------------------------

function Invoke-Patch {
    param([string] $File, [switch] $Check, [switch] $Reverse)

    # `$ErrorActionPreference = 'Stop'` at the top of this file turns ANY
    # stderr output from a native program into a terminating error - even when
    # the program succeeded. `git apply --verbose` writes "Checking patch
    # jarvis_memory.py..." to stderr on every single call, so the first check
    # killed the script with a NativeCommandError and nineteen patches never
    # got looked at.
    #
    # Relaxed here and restored in the finally, rather than globally: the Stop
    # preference is doing real work elsewhere in this file, where a failed
    # Copy-Item must not be shrugged off before the backup is complete.
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $prevCeiling = $env:GIT_CEILING_DIRECTORIES
    if ($UseGit -and $script:GitCeiling) { $env:GIT_CEILING_DIRECTORIES = $script:GitCeiling }
    try {

    # NOT $args - that is an automatic variable in PowerShell, and writing to
    # it inside a function is a way to lose an afternoon.
    if ($UseGit) {
        # THE ENDINGS OF THE FILE THIS WRITES (2026-10-05). `git apply` does
        # not write the patch's bytes: it writes them through git's own
        # line-ending conversion, so on a machine whose `core.autocrlf` is
        # true - this PC's system config sets exactly that - an LF target and
        # an LF patch still land as a CRLF file. Normalising the PATCHES (see
        # the section above) cannot help with this half: the conversion
        # happens on the way OUT. Measured here with three lines of Python
        # and a three-line patch, in a scratch repo with
        # `core.autocrlf=true`: plain `git apply` left
        # `6f 6e 65 0d 0a 54 57 4f 0d 0a 74 68 72 65 65 0d 0a` (3 CRLF,
        # bytes=17), and the same call with the pins below left
        # `6f 6e 65 0a 54 57 4f 0a 74 68 72 65 65 0a` (no CR at all,
        # bytes=14). That drift is what the .gitattributes comment calls an
        # afternoon, and on the owner's PC it would be every run.
        #
        # Pinned per call with -c, the way the GIT_CEILING_DIRECTORIES above
        # is pinned per call: nothing global and nothing in a repository is
        # changed, and nothing about which patch is chosen or in what order
        # changes. core.autocrlf=false is the measured half. core.eol=lf is
        # the other half of the same conversion, and it is not decoration:
        # if the backend folder is itself a git repository then the ceiling
        # above cannot hide its .gitattributes, and a `* text=auto` attribute
        # with autocrlf=false still writes CRLF unless core.eol says lf
        # (measured: CR=3 without it, CR=0 with it). An explicit `eol=crlf`
        # attribute beats both - only the ceiling stops that one, which is
        # why the ceiling is not optional either.
        #
        # --3way is deliberately absent. It can leave conflict markers in a
        # working Python file, which turns "the patch did not apply" into
        # "the backend will not start and the error is a syntax error on
        # line 900".
        $gitArgs = @('-c', 'core.autocrlf=false', '-c', 'core.eol=lf', 'apply', '--verbose')
        if ($Check)   { $gitArgs += '--check' }
        if ($Reverse) { $gitArgs += '--reverse' }
        $gitArgs += $File
        $out = & git @gitArgs 2>&1
    } else {
        $patchArgs = @('-p1')
        if ($Reverse) { $patchArgs += '-R' } else { $patchArgs += '--forward' }
        if ($Check)   { $patchArgs += '--dry-run' }
        $patchArgs += @('-i', $File)
        $out = & patch @patchArgs 2>&1
    }

    } finally {
        $ErrorActionPreference = $prev
        if ($null -eq $prevCeiling) { Remove-Item Env:GIT_CEILING_DIRECTORIES -ErrorAction SilentlyContinue }
        else { $env:GIT_CEILING_DIRECTORIES = $prevCeiling }
    }
    return @{ Ok = ($LASTEXITCODE -eq 0); Output = ($out | Out-String).Trim() }
}

# --- a new PC: the published copy is finished, not patched (2026-12-30) --------
#
# On a fresh copy of jarvis-backend\ this list cannot go on: that copy has moved
# past what many patches expect, and 55 were refused, so setup stopped here on
# every new PC. tools\finish_new_install.py builds the same result from this
# folder's own files and checks it first. It only touches a folder whose five
# patched files are exactly a published copy, or exactly what it left there last
# time; any other folder (exit 3) goes through the patch list as before.
$finishTool = Join-Path (Join-Path $RepoRoot 'tools') 'finish_new_install.py'
$finishPy = $null
if (-not $Revert -and (Test-Path -LiteralPath $finishTool -PathType Leaf)) { $finishPy = Find-Python }
if ($finishPy) {
    function Invoke-Finish {
        param([switch] $Apply)
        $finishArgs = @('-B', $finishTool, '--backend-path', $BackendPath)
        if ($Apply) { $finishArgs += '--apply' }
        $eapWas = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            $lines = @(& $finishPy.Exe @finishArgs 2>&1)
            return @{ Code = $LASTEXITCODE; Lines = $lines }
        } finally { $ErrorActionPreference = $eapWas }
    }
    $finish = Invoke-Finish
    if ($finish.Code -eq 1) {
        Assert-JarvisClosed
        $finish = Invoke-Finish -Apply
    }
    if ($finish.Code -ne 3) {
        Say ""
        Say "New PC  : this folder started as this repository's own published copy." Cyan
        foreach ($line in $finish.Lines) { Say "          $line" }
        if ($finish.Code -ne 0) {
            Bad "The published copy could not be finished."
            Say "  NOTHING HAS BEEN CHANGED." Yellow
            Add-Problem "The new backend folder could not be finished (tools\finish_new_install.py, above). None of your files were changed. Download Atlas again, or send this log back."
            Finish-Run
        }
        Ok "The five main files are finished and up to date. No patches are needed here."
        # Not written as @(...): CI empties the list above by matching that shape.
        $PATCHES = [string[]]@()
    }
}

# --- does the backend actually have the files the patches name? --------------
#
# `git apply` answers a missing target with "error: <name>: No such file or
# directory", one line, inside the output of the patch that wanted it. With
# twenty patches failing for a different reason at the same time, that line is
# unfindable - and it is the only one that is not about line endings. Asked
# once, up front, in words.
$wanted = @{}
foreach ($name in $PATCHES) {
    $src = Join-Path $PatchSrc $name
    if (-not (Test-Path -LiteralPath $src)) { continue }
    foreach ($line in (Get-Content -LiteralPath $src)) {
        # Up to a tab, not to the end of the line: `diff -u` writes the
        # file's date after a tab ("+++ b/jarvis_hud.py<TAB>2026-09-18 ..."),
        # and three patches here have one. Read to the end of the line, the
        # name carried the date, no such file existed, and this check stopped
        # every run with "jarvis_hud.py 2026-09-18 ... is not in your backend
        # folder" - even with every file present. Found 2026-09-23.
        if ($line -match '^\+\+\+ b/([^\t]+)') {
            $t = $Matches[1].Trim()
            if (-not $wanted.ContainsKey($t)) { $wanted[$t] = @() }
            $wanted[$t] += $name
        }
    }
}
$absent = @($wanted.Keys | Where-Object {
    -not (Test-Path -LiteralPath (Join-Path $BackendPath $_))
} | Sort-Object)

if ($absent.Count -gt 0) {
    # Which patches are actually stopped by this, and which are not. A patch
    # is blocked if ANY file it touches is missing - there is no applying half
    # of one. Worth separating, because "two files are missing" reads like the
    # whole run is lost when in fact most of it is fine.
    $blocked = @{}
    foreach ($a in $absent) { foreach ($n in $wanted[$a]) { $blocked[$n] = $true } }
    $clear = @($PATCHES | Where-Object { -not $blocked.ContainsKey($_) })
    # Which file each left-out patch was stopped by (2026-10-11): the record has
    # to name the file, not only say that something was missing.
    $blockedWhy = @{}
    foreach ($a in $absent) {
        foreach ($n in $wanted[$a]) {
            if (-not $blockedWhy.ContainsKey($n)) { $blockedWhy[$n] = New-Object System.Collections.Generic.List[string] }
            if (-not $blockedWhy[$n].Contains($a)) { [void]$blockedWhy[$n].Add($a) }
        }
    }
    foreach ($n in @($blockedWhy.Keys | Sort-Object)) {
        Add-LeftOut $n ("a file it needs is not in your backend folder: " + (($blockedWhy[$n] | Sort-Object -Unique) -join ', '))
    }

    Say ""
    Bad "$($absent.Count) file(s) the patches expect are not in your backend folder:"
    foreach ($a in $absent) {
        Say "          $a   (wanted by $($wanted[$a] -join ', '))" Red
    }
    Say ""
    Say "That folder is: $BackendPath" Cyan
    Say ""
    Say "$($blocked.Count) patch(es) are stopped by this. $($clear.Count) are not." Cyan
    Say ""
    Say "Find the missing files first - this searches your whole user folder:" Cyan
    foreach ($a in $absent) {
        Say "    Get-ChildItem `$env:USERPROFILE -Filter $a -Recurse -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName" Cyan
    }
    Say ""
    Say "If they turn up somewhere else, that folder is your backend - pass it" Cyan
    Say "with -BackendPath. If they are genuinely gone, you can apply the" Cyan
    Say "$($clear.Count) that do not need them:" Cyan
    Say "    powershell -ExecutionPolicy Bypass -File .\scripts\apply-patches.ps1 -BackendPath `"$BackendPath`" -SkipMissing" Cyan

    if (-not $SkipMissing) {
        Say ""
        Say "NOTHING HAS BEEN CHANGED." Yellow
        Add-Problem "$($absent.Count) file(s) the patches expect are not in your backend folder ($($absent -join ', ')). Find them (commands above) or add -SkipMissing."
        Finish-Run
    }

    # -SkipMissing is safe to offer because it changes nothing about how the
    # decision is made: the shortened stack still has to apply cleanly to a
    # throwaway copy before a real file is opened. If dropping these six
    # breaks the ones below them - and it may, because several share a file
    # and so share context - the rehearsal says so and the run stops there.
    Say ""
    Say "-SkipMissing: leaving out $($blocked.Count), rehearsing the other $($clear.Count)." Yellow
    Say "  Left out:" Yellow
    foreach ($n in $PATCHES) { if ($blocked.ContainsKey($n)) { Say "    $n" Yellow } }
    Say ""
    Say "  This is a PARTIAL install. The features those patches carry will not" Yellow
    Say "  be there, and backend/README.md says what each one was for." Yellow
    $PATCHES = $clear
    if ($PATCHES.Count -eq 0) {
        Bad "Nothing is left to apply."
        Add-Problem "Every patch needs a file that is missing; nothing is left to apply."
        Finish-Run
    }
    Add-Note "PARTIAL install (-SkipMissing): $($blocked.Count) patch(es) were left out; the features they carry are not there."
    $script:State.Partial = $true
    # Only the files the remaining patches touch are converted.
    $crlfFiles = @(Get-CrlfFiles)
}

Push-Location -LiteralPath $BackendPath
try {

    # --- what the rehearsal decided about each patch, for -StateJson ---------
    #
    # docs/UPDATER-REDESIGN.md section 5, build step 1: the verdict the run
    # reaches is written down per patch, in a form a program can read, instead
    # of only in prose. Nothing here decides anything - every verdict is
    # recorded at a decision the run was already making - and with no switch
    # `$classify` is never read. Built on top of this and not here: the
    # manifest (step 2), the drift check, and the backup-and-overwrite the owner
    # chose on 2026-10-08 (step 4).
    $classify = @{}
    $classifyRound = @{}
    function Set-PatchClass {
        param([string] $Name, [string] $Verdict, [string] $Older = '', [int] $Round = 1)
        # ONE ANSWER FROM THREE SOURCES (2026-10-08; every claim below measured on
        # a copy of the owner's backend, and each one got the first version of
        # this function wrong).
        #
        # Three phases of one run learn something about a patch, and they must be
        # ranked, because "last one wins" is wrong in both directions:
        #
        #   0 - the first rehearsal. "This patch went on a clean copy", which is
        #       the ONLY thing that ever says so: the strip below never runs when
        #       the first rehearsal leaves nothing broken (measured - a backend
        #       with its patches already on gets `found=0 alreadyOn=0` there, and
        #       with this recorded nowhere, every verdict came out the default
        #       "not-recognised").
        #   1 - the re-apply, after the strip. What the state the run would leave
        #       actually carries: it re-applies every patch and says so per patch.
        #   2 - the strip. What was FOUND on the files, which is the only thing
        #       that can say "an older committed text of this patch was what was
        #       on them" - cloud-one-turn and ollama-direct, measured.
        #
        # A later, higher round overrides an earlier one - EXCEPT that the two
        # stronger statements below outrank a round as well, because they are
        # about what the RUN'S OWN RESULT carries rather than about what was
        # found:
        #
        #   - "on-but-unstrippable" is worth more than "taken-off", in any round:
        #     it says the work is on the files AND that this run cannot put the
        #     current text there. Measured on the owner's state, tutorials.patch
        #     and screen-attach.patch come off the strip (round 2, "taken off")
        #     and then will NOT go back on (round 1, "on but unstrippable") - and
        #     it is the second that the result gate refuses over.
        #   - "not-recognised" is worth more than everything: it says the state
        #     the run would leave does not carry that patch at all.
        #
        # Nothing else overrides round 2, so a "taken-off-older-text" is never
        # replaced by a plain "taken-off" (cloud-one-turn and ollama-direct,
        # measured: the first version of this threw away the only record that
        # what the files carried was an older committed text).
        if ($script:classifyRound.ContainsKey($Name)) {
            $prevRound = $script:classifyRound[$Name]
            $prev = $script:classify[$Name].Verdict
            if ($Verdict -eq 'not-recognised') {
                # upgraded only: never downgrade it back
            } elseif ($Verdict -eq 'on-but-unstrippable' -and $prev -ne 'not-recognised') {
                # upgraded only
            } else {
                if ($Round -lt $prevRound) { return }
                if ($Round -eq $prevRound) {
                    if ($prev -eq $Verdict) { return }
                    if ($prev -eq 'taken-off-older-text' -and $Verdict -eq 'taken-off') { return }
                    if ($prev -eq 'not-recognised') { return }
                }
            }
        }
        $script:classify[$Name] = @{ Verdict = $Verdict; Older = $Older }
        $script:classifyRound[$Name] = $Round
    }

    # --- the manifest: what the files held after a run that finished ----------
    #
    # docs/UPDATER-REDESIGN.md section 5, build step 2 (built 2026-10-09). After
    # a run that finishes, this writes _jarvis-state.json beside the backend:
    # each patch's own text hash, and the hash of every .py this run left in
    # place. On a later run it is read FIRST, and if nothing it records has
    # changed the rehearsal is not run at all - "what is on?" becomes a read.
    # That is the whole of step 2, and it is why it is worth having: the
    # rehearsal cannot agree with itself on a stack where any patch came off and
    # would not go back on (section 1).
    #
    # It does NOT relax the result gate. The gate still runs, unchanged, on every
    # run where the manifest is absent, does not cover this list, or disagrees
    # with the files (sections 8 and 9: the gate is the only thing catching the
    # four patches that re-apply on top of themselves, and step 5 is what fixes
    # the underlying verdict - not this).
    #
    # The owner's answers of 2026-10-09, recorded in section 6 of that note and
    # honoured here:
    #   * question 2 - the FIRST run takes the owner's current files as the
    #     starting baseline (hashes only; nothing of his is modified) and then
    #     names whatever it could not tie to a patch. See Write-Manifest: a file
    #     whose patch has no verdict is recorded "unverified" and LISTED, because
    #     a baseline that silently said "all good" about a file the patches
    #     cannot reproduce is exactly the silence section 8 warns about.
    #   * question 4 - still open, and deliberately not answered here: a run that
    #     had to skip patches reports exactly what it reported before.
    #
    # A file the patches DO produce but that the owner edited by hand does not
    # silently become the new baseline either: drift is named and the record is
    # left alone (see Test-ManifestDrift and the note on Write-Manifest).
    if ($ManifestPath) {

        function Get-Sha256Hex {
            param([string] $Path, [switch] $AsLf)
            if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return '' }
            # -AsLf: on a backend whose files carry Windows line endings, the
            # ending is not what "the same file" means (section 7 of the design
            # note measured that LF and CRLF have both been the state at
            # different times), so the text is normalised the way
            # test_apply_line_endings.py compares it. In memory only.
            if ($AsLf) {
                try { $t = [IO.File]::ReadAllText($Path) -replace "`r`n", "`n" } catch { return '' }
            } else {
                try { $t = [IO.File]::ReadAllText($Path) } catch { return '' }
            }
            $sha = [Security.Cryptography.SHA256]::Create()
            try {
                $h = $sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($t))
            } finally {
                $sha.Dispose()
            }
            return (($h | ForEach-Object { $_.ToString('x2') }) -join '')
        }

        function Read-Manifest {
            if (-not (Test-Path -LiteralPath $ManifestPath -PathType Leaf)) { return $null }
            try { return ([IO.File]::ReadAllText($ManifestPath) | ConvertFrom-Json) } catch { return $null }
        }

        # Is a record usable for the list this run is about to work on? It has to
        # name this run's own list, in order, and it has to name every patch of
        # that list as the thing some file's hash came from.
        function Test-ManifestCurrent {
            param($Doc)
            if (-not $Doc) { return $false }
            $listed = @($Doc.patchList)
            if ($listed.Count -ne $PATCHES.Count) { return $false }
            for ($i = 0; $i -lt $PATCHES.Count; $i++) {
                if ($listed[$i] -ne $PATCHES[$i]) { return $false }
            }
            $named = @()
            if ($Doc.files) {
                foreach ($p in $Doc.files.PSObject.Properties) {
                    if ($p.Value.patch) { $named += $p.Value.patch }
                }
            }
            foreach ($n in $PATCHES) { if ($named -notcontains $n) { return $false } }
            return $true
        }

        # What this run's OWN rehearsal decided about one patch, in the words
        # Write-StateJson uses, so the two files cannot disagree about a backend.
        function Get-PatchVerdict {
            param([string] $Name)
            if ($script:classify.ContainsKey($Name)) { return $script:classify[$Name].Verdict }
            return 'not-recognised'
        }

        # Where a patch's text is (the run's own LF copy, or the directory it
        # came from). Both are tried: in a repository that ships no patches of
        # its own, the LF copy has none of them, and the hash and the file a
        # patch names have to be read from wherever the text really is.
        function Get-PatchFile {
            param([string] $Name)
            $leaf = $Name
            try { $leaf = Split-Path -Leaf $Name } catch { $leaf = $Name }
            foreach ($d in @($PatchSrc, $PatchDir)) {
                $p = Join-Path $d $leaf
                if (Test-Path -LiteralPath $p -PathType Leaf) { return $p }
            }
            return ''
        }

        # Every file a patch of this list names, tied to that patch's own name.
        function Get-TargetOwners {
            $own = [ordered]@{}
            foreach ($n in $PATCHES) {
                $full = Get-PatchFile -Name $n
                if (-not $full) { continue }
                $leaf = Split-Path -Leaf $full
                foreach ($line in [IO.File]::ReadAllLines($full)) {
                    if ($line -match '^\+\+\+ b/([^\t]+)') { $own[$Matches[1].Trim()] = $leaf }
                }
            }
            return $own        }

        # A file two patches of this list both write is never called verified:
        # its hash cannot say which of the two put the text there, so a hand-edit
        # in it would read as a clean record. It is named instead.
        function Get-SharedFiles {
            $owner = [ordered]@{}
            foreach ($n in $PATCHES) {
                $full = Get-PatchFile -Name $n
                if (-not $full) { continue }
                $leaf = Split-Path -Leaf $full
                foreach ($line in [IO.File]::ReadAllLines($full)) {
                    if ($line -match '^\+\+\+ b/([^\t]+)') {
                        $f = $Matches[1].Trim()
                        if ($owner.Contains($f)) { $owner[$f] = $owner[$f] + ' ' + $leaf }
                        else { $owner[$f] = $leaf }
                    }
                }
            }
            $shared = New-Object System.Collections.Generic.List[string]
            foreach ($k in $owner.Keys) {
                # A patch's own name cannot contain a space, so MORE THAN ONE
                # word here is exactly "more than one patch writes this file".
                # (@($s -split ' ').Count is 1 for every string - measured
                # 2026-10-09, and it made every file read as shared.)
                if (($owner[$k] -split ' ').Count -gt 1) { $shared.Add([string]$k) }
            }
            return $shared.ToArray()
        }

        # What the record says about the files as they are RIGHT NOW. A file it
        # cannot speak for is named, never silently called fine.
        function Test-ManifestDrift {
            param($Doc)
            # A real list, added to one name at a time and handed back with
            # `return ,$bad.ToArray()`: a plain `@()` that a caller wraps again
            # comes back as a LIST INSIDE A LIST, and "$($drift.Count)" then
            # prints the file name as "System.Object[]" (measured 2026-10-09).
            # An empty string cannot be a file name, so one is never added.
            $bad = New-Object System.Collections.Generic.List[string]
            foreach ($f in @($Doc.files.PSObject.Properties)) {
                $rel = [string]$f.Name
                if (-not $rel) { continue }
                $rec = $f.Value
                if ($rec.verified -eq $false -or $script:ManifestShared -contains $rel) {
                    $script:ManifestUnmatched += $rel
                    continue
                }
                $now = Get-Sha256Hex -Path (Join-Path $BackendPath $rel) -AsLf
                if (-not $now -or $now -ne [string]$rec.sha256) { $bad.Add($rel) }
            }
            # No comma before the array: PowerShell unrolls what a function
            # returns, and the caller's @() puts it back together. With the comma
            # the caller gets a LIST INSIDE A LIST - measured 2026-10-09, where
            # the run then printed one "file" whose name was "System.Object[]".
            return $bad.ToArray()        }

        # The one moment the record is written. It preserves any file it cannot
        # speak for this run, so the baseline the owner's own files were first
        # recorded with is never quietly replaced.
        function Write-Manifest {
            param($Doc, [array] $Entries, [string] $State, [string[]] $NameList, [hashtable] $Verified, $Owners, [array] $LeftOut = @())
            # `$patchRecs`, never `$patches`: PowerShell compares variable names
            # case-insensitively, so a local `$patches` inside a function that
            # also reads the run's `$PATCHES` is the SAME variable (measured
            # 2026-10-09 - the record's patch list came out as the patch objects
            # instead of their names, which made the record unusable to the run
            # that read it). The list and the verified map are parameters for the
            # same reason: the function is given what it records, not left to
            # find it by name in whatever scope happens to be above it.
            $files = [ordered]@{}
            $oldSha = @{}
            if ($script:ManifestCurrent -and $script:ManifestCurrent.patches) {
                foreach ($p in $script:ManifestCurrent.patches) { $oldSha[[string]$p.Patch] = [string]$p.Sha256 }
            }
            $patchRecs = @()
            $unmatched = @()
            foreach ($e in $Entries) {
                if ($e.Verified) {
                    $full = Get-PatchFile -Name $e.Patch
                    $sha = ''
                    if ($full) { $sha = Get-Sha256Hex -Path $full }
                    if (-not $sha -and $oldSha.ContainsKey($e.Patch)) { $sha = $oldSha[$e.Patch] }
                    $patchRecs += [ordered]@{
                        Patch   = [string]$e.Patch
                        Sha256  = $sha
                        Verdict = [string]$e.Verdict
                    }
                } else {
                    $script:ManifestKeep += [string]$e.Name
                    $unmatched += [ordered]@{
                        Patch   = [string]$e.Name
                        Verdict = [string]$e.Verdict
                    }
                }
            }
            # Carry forward what an earlier record said about a file this run
            # does not hash itself (the modules step 3 copies), so the record
            # does not lose what it knows. A file this run HAS produced is
            # written fresh below and always wins; a carried entry is kept only
            # while its hash is still the one on disk AND it was verified.
            if ($script:ManifestCurrent -and $script:ManifestCurrent.files -and $Doc.Count -gt 0) {
                foreach ($p in $script:ManifestCurrent.files.PSObject.Properties) {
                    if ($p.Value.verified -ne $true) { continue }
                    if ($files.Contains($p.Name)) { continue }
                    $nowSha = Get-Sha256Hex -Path (Join-Path $BackendPath $p.Name) -AsLf
                    if ($nowSha -and $nowSha -eq [string]$p.Value.sha256) { $files[$p.Name] = $p.Value }
                }
            }
            # $Verified and $Owners are the CALLER's, given to this function by
            # name, so this function never reaches for a variable it does not
            # own (see the note at the top of it).
            foreach ($rel in @($Doc.Keys | Sort-Object)) {
                if ($Verified[$rel]) {
                    $files[$rel] = [ordered]@{
                        sha256   = [string]$Doc[$rel]
                        patch    = [string]$Owners[$rel]
                        verified = $true
                    }
                } else {
                    $files[$rel] = [ordered]@{
                        sha256   = [string]$Doc[$rel]
                        patch    = ''
                        verified = $false
                    }
                    if ($script:ManifestUnmatched -notcontains $rel) { $script:ManifestUnmatched += $rel }
                }
            }
            $out = [ordered]@{}
            $out['schema']    = 'jarvis-updater-manifest/1'
            # Where the repository is, so "test this model" can run the tool
            # test that ships with it (jarvis_model_test.tool_test_folder).
            $out['repo']      = [string]$RepoRoot
            $out['written']   = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ss')
            $out['backend']   = (Resolve-Path -LiteralPath $BackendPath).Path
            $out['run']       = $State
            $out['patches']   = @($patchRecs)
            $out['patchList'] = [string[]]$NameList
            $out['unmatched'] = @($unmatched)
            # What was left out, and why (2026-10-11). `summary` is the sentence
            # for a person - a beginner should not have to read `run: partial` and
            # guess - and `leftOut` is the same thing a program can read: one
            # entry per patch, with the reason it was left out and, where the run
            # knew it, the file that stopped it.
            $leftOutRecs = @([object[]] $LeftOut)
            $out['leftOut']      = $leftOutRecs
            $out['notInstalled'] = @($leftOutRecs | ForEach-Object { Get-PatchWords ([string]$_.patch) })
            $out['summary']      = [string](Get-LeftOutSummary -LeftOut @($leftOutRecs))
            $out['files']     = $files
            $why = ''
            $wrote = $false
            $attempt = 0
            while (-not $wrote -and $attempt -lt 3) {
                $attempt = $attempt + 1
                try {
                    $json = $out | ConvertTo-Json -Depth 6
                    # No byte-order mark: Python and PowerShell both read this
                    # file, and plain UTF-8 keeps the first byte an honest one.
                    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
                    [IO.File]::WriteAllText($ManifestPath, $json, $utf8NoBom)
                    $wrote = $true
                } catch {
                    $why = $_.Exception.Message
                    Start-Sleep -Milliseconds 200
                }
            }
            if (-not $wrote) {
                Warn "could not write the record of this run ($ManifestPath): $why"
                return $false
            }
            Say "Record  : wrote what the backend holds to $ManifestPath" Cyan
            Say "          $($files.Count) file hash(es), $($patchRecs.Count) patch(es) named by their own text" Cyan
            if ($unmatched.Count -gt 0) {
                Say "          could not be tied to a patch (recorded, not overwritten):" Yellow
                foreach ($u in $unmatched) { Say "            $($u.Patch) ($($u.Verdict))" Yellow }
            }
            return $true
        }

        # --- read it, and need no rehearsal at all if nothing has moved --------
        #
        # Everything above is definitions; this is the one decision, and it is
        # taken BEFORE the rehearsal: "the files are still the ones the last
        # successful run left" makes the strip, the re-apply and the result gate
        # unnecessary work. Nothing here applies a patch - the $already flag
        # further down is what stops the real files being touched, and it is
        # only ever set here after every hash has agreed.
        $script:ManifestOwner = @{}
        $script:ManifestExisting = $null
        $script:ManifestShared = @()
        if ($ManifestPath) {
            $script:ManifestExisting = Read-Manifest
        }
        if ($script:ManifestExisting -and (Test-ManifestCurrent $script:ManifestExisting)) {
            $script:ManifestOwner = Get-TargetOwners
            $script:ManifestShared = @(Get-SharedFiles)
            $script:ManifestCurrent = $script:ManifestExisting
            $script:ManifestUnmatched = @()
            $drift = @(Test-ManifestDrift $script:ManifestExisting)
            if ($drift.Count -gt 0) {
                Say ""
                Bad "$($drift.Count) file(s) have changed since this backend was last recorded:"
                foreach ($d in $drift) { Say "        $d" Red }
                Say "        That is drift: an edit by hand, or a patch that was not put on" Cyan
                Say "        by this tool. The record of the last good run is left exactly as it" Cyan
                Say "        was, so the next run says this again rather than forgetting it." Cyan
                Say "        Each file above is backed up and then OVERWRITTEN by this run, as" Cyan
                Say "        you asked - the copy of your own file goes into the backup folder" Cyan
                Say "        and the patched version goes in its place. Named again at the end." Cyan
                $mfDriftList = ($drift -join ', ')
                Add-Note "$($drift.Count) file(s) have changed since the last recorded run and are NOT recorded by a patch of this list: $mfDriftList. Each one is backed up and overwritten by this run, as you asked; your own copy is in the run's backup folder and the patched version is in place."
                $script:ManifestCurrent = $null
                $script:ManifestDrifted = $true
            } else {
                $already = $true
                # No rehearsal ran, so nothing filled the classification in.
                # Leaving it empty would say "not-recognised" about every patch
                # in a run that has just proved they are all on - in the record
                # this run is about to write, and in -StateJson. The record says
                # what this run established: every patch of the list is on the
                # files (that is what every hash agreeing means), so that is the
                # verdict, in the same words step 1 already uses.
                foreach ($n in $PATCHES) { Set-PatchClass -Name $n -Verdict 'taken-off' -Round 0 }
                # ... and the same for the list the record names each file with:
                # this run established that every patch of it is on, so every
                # file of theirs may be tied to its patch in the record this run
                # writes. Without this, a fast-path run's own record called its
                # files unverified, and the run AFTER it could not use the record
                # at all (measured 2026-10-09).
                $verifiedPatches = @($PATCHES)
                # A new PC has no patch list (finished from the published copy), so
                # "All 0 patches" and every file named as unspoken-for is noise.
                if ($PATCHES.Count -gt 0) {
                    Say ""
                    Ok "All $($PATCHES.Count) patches are already on your backend (recorded by the last run)."
                    Say "          No rehearsal was needed: the record of that run says what these files hold." Cyan
                    if ($script:ManifestUnmatched.Count -gt 0) {
                        Say "          $($script:ManifestUnmatched.Count) file(s) this record cannot speak for - a patch of this" Yellow
                        Say "          list was not found on them when it was written:" Yellow
                        foreach ($u in $script:ManifestUnmatched) { Say "            $u" Yellow }
                    }
                }
            }
        } elseif ($script:ManifestExisting) {
            Say ""
            Say "Note    : $ManifestPath is from a different patch list, so it cannot be" Cyan
            Say "          used for this one. Rehearsing as usual; it is not replaced" Cyan
            Say "          unless this run finishes cleanly." Cyan
        }
    }


    function Write-StateJson {
        param([string] $Path)
        $order = @('taken-off', 'taken-off-older-text', 'on-but-unstrippable', 'not-recognised')
        $counts = [ordered]@{}
        foreach ($v in $order) { $counts[$v] = 0 }
        $entries = @()
        foreach ($n in $PATCHES) {
            $v = 'not-recognised'; $older = ''
            if ($script:classify.ContainsKey($n)) {
                $v = $script:classify[$n].Verdict
                $older = $script:classify[$n].Older
            }
            if ($counts.Contains($v)) { $counts[$v] = $counts[$v] + 1 }
            $entries += [ordered]@{ Patch = $n; Verdict = $v; Older = $older }
        }
        $resolved = $BackendPath
        try { $resolved = (Resolve-Path -LiteralPath $BackendPath).Path } catch { }
        $doc = [ordered]@{
            schema      = 'jarvis-updater-state/1'
            backend     = $resolved
            patches     = $entries
            totals      = $counts
        }
        $why = ''
        for ($try = 1; $try -le 3; $try++) {
            try {
                ($doc | ConvertTo-Json -Depth 5) | Set-Content -LiteralPath $Path -Encoding UTF8
                Say "State   : wrote what this run decided about $($entries.Count) patch(es) to $Path" Cyan
                Say ("          " + (@($order | ForEach-Object { "$_ $($counts[$_])" }) -join ', ')) Cyan
                return $true
            } catch {
                $why = $_.Exception.Message
                Start-Sleep -Milliseconds 200
            }
        }
        Warn "could not write the classification file ($Path): $why"
        return $false
    }

    # --- revert ---------------------------------------------------------------
    if ($Revert) {
        Assert-JarvisClosed
        if ($FixLineEndings -and $crlfFiles.Count -gt 0) { Convert-BackendEndings -Files $crlfFiles }
        Say "Removing patches, newest first." Cyan
        $script:State.Patching = $true
        $removed = 0
        $backwards = @($PATCHES); [array]::Reverse($backwards)
        foreach ($name in $backwards) {
            $full = Join-Path $PatchSrc (Split-Path -Leaf $name)
            if (-not (Test-Path -LiteralPath $full)) { continue }
            if ((Invoke-Patch -File $full -Check -Reverse).Ok) {
                $r = Invoke-Patch -File $full -Reverse
                if ($r.Ok) { Ok $name; $removed++; $script:State.Changed = $true } else { Bad "$name`n$($r.Output)"; Add-Problem "$name could not be taken off." -Damaged }
                continue
            }
            # Not the current text. An older one, from before it was edited?
            $older = $null
            foreach ($o in @(Get-OlderVersions -Name $name)) {
                if ((Invoke-Patch -File $o.File -Check -Reverse).Ok) { $older = $o; break }
            }
            if ($older) {
                $r = Invoke-Patch -File $older.File -Reverse
                if ($r.Ok) { Ok "$name - $($older.Label)"; $removed++; $script:State.Changed = $true } else { Bad "$name`n$($r.Output)"; Add-Problem "$name (older version) could not be taken off." -Damaged }
            } else {
                Warn "$name (was not applied)"
            }
        }
        Say ""
        Say "Removed $removed." Cyan
        Say "(Modules this script copied in - jarvis_intake.py, the rebuilt modules" Cyan
        Say " and the rest - and your jarvis-framework.toml are left where they are." Cyan
        Say " Any older copy a run replaced is in a _jarvis-backup-<date> folder in" Cyan
        Say " the backend folder.)" Cyan
        $script:State.Patching = $false
        Finish-Run -Kind revert
    }

    # --- 1. rehearse the WHOLE STACK on a copy -------------------------------
    #
    # Two earlier versions of this got it wrong in the same way, from opposite
    # directions, and both times the cause was treating a STACK as a SET.
    #
    # v1 ran `git apply --check` on each patch against the unpatched tree and
    # refused to start if any failed. bitemporal edits code memory-safety
    # wrote, so it cannot apply to a pristine backend and never could: the
    # check could only ever report failures that were not real.
    #
    # v2 applied them in order to a copy - right - but decided "already
    # applied?" per patch, by reverse-checking it alone. That fails too:
    # memory-safety cannot be reversed out of a tree that has bitemporal on
    # top of it, because bitemporal rewrote its context. Running the script
    # twice reported six phantom failures.
    #
    # So the question is asked about the whole stack, never about one patch:
    #
    #   Does the ENTIRE stack reverse cleanly?  -> already applied, nothing to do
    #   Does the ENTIRE stack apply cleanly?    -> go ahead for real
    #   Take off what IS applied, newest first
    #   (current text, or an older one),
    #   then does the ENTIRE stack apply?       -> go ahead: undo those, then all
    #   None of these                           -> say so and touch nothing
    #
    # Both rehearsals run on a throwaway copy, so the real files are not
    # opened until an answer is known.
    $rehearsal = Join-Path ([IO.Path]::GetTempPath()) "jarvis-rehearsal-$TempName"
    $broken    = @()
    $already   = $false
    # Set only by (c): the patches an earlier run left on, newest first,
    # which come off the real files before the whole list goes on.
    $undoFirst = @()
    # Set only by (c): the patches an earlier run left on that this rehearsal
    # cannot take off and put back on. They are on the real files already, so
    # the real run leaves them alone - see Test-PatchOnBackend.
    $alreadyOn = @()
    # For the manifest (step 2), both set by the branch that actually applied the
    # list. Empty means "this run did not get to the point of applying", which is
    # what keeps a run that refused from recording anything about the files.
    $verifiedPatches = @()
    $targetFiles     = @()

    function Reset-Rehearsal {
        if (Test-Path -LiteralPath $rehearsal) {
            Remove-Item -LiteralPath $rehearsal -Recurse -Force
        }
        New-Item -ItemType Directory -Path $rehearsal -Force | Out-Null
        Copy-Item -Path (Join-Path $BackendPath '*.py') -Destination $rehearsal -Force
        # With -FixLineEndings the real files will be converted only AFTER
        # this rehearsal succeeds, so the rehearsal must see them already
        # converted - the same files, the same conversion (Copy-AsLf).
        if ($FixLineEndings) {
            foreach ($cf in $crlfFiles) {
                $rdest = Join-Path $rehearsal $cf.Name
                $rdir = Split-Path -Parent $rdest
                if ($rdir -and (Test-Path -LiteralPath $rdir)) {
                    [void](Copy-AsLf -Src $cf.Path -Dest $rdest)
                }
            }
        }
    }

    # Does the WHOLE stack reverse cleanly on a fresh copy of the backend as
    # it is right now? True means every patch in the list is on. Used for
    # the "already applied?" question, and again after the real run: a real
    # run that reported success is checked against the files themselves.
    #
    # -Accept holds the patches (c) found to be on already and could not put
    # back on top of themselves - name and file, the same shape the strip loop
    # builds. A reverse that fails for one of those is EXPECTED, not a
    # problem, so the check carries on past it; every other patch still has to
    # come off, and the answer is False the moment one of those will not.
    function Test-StackReverses {
        param([array] $Accept = @())
        Reset-Rehearsal
        Push-Location -LiteralPath $rehearsal
        $all = $true
        try {
            $bw = @($PATCHES); [array]::Reverse($bw)
            foreach ($nm in $bw) {
                $fp = Join-Path $PatchSrc (Split-Path -Leaf $nm)
                if (-not (Test-Path -LiteralPath $fp)) { $all = $false; break }
                if ($Accept -contains $nm) {
                    # Leaves the tree in the shape the file really is in.
                    [void](Invoke-Patch -File $fp -Reverse)
                    continue
                }
                if (-not (Invoke-Patch -File $fp -Reverse).Ok) { $all = $false; break }
            }
        } finally { Pop-Location }
        return $all
    }

    # Is this patch PROVABLY on the backend's own files, as they are right
    # now? Two questions, asked of the real backend folder and of no other
    # copy of it. Either one answering yes is enough.
    #
    # WHY THIS EXISTS (2026-10-08). The run of 2026-10-07 refused to do
    # anything on the owner's PC: "2 patch(es) will not apply. NOTHING HAS
    # BEEN CHANGED." Both were already on their backend. (c) below takes off
    # what is applied and puts the whole list back on, and a patch that is on
    # can be one it cannot do that with:
    #
    #   * tutorials.patch - on the backend, but the file has moved on around
    #     its context (a hand-edit of two lines' indents is enough), so no
    #     copy of the patch text comes off it cleanly. It is on; it just
    #     cannot be taken off and put back on.
    #   * screen-attach.patch - written to sit on tutorials.patch's own block,
    #     as the last one before `_loopback_companion`. Take tutorials off and
    #     put the whole list back on, and tutorials is materialised exactly in
    #     the place screen-attach's own context expects to find itself: the
    #     two are nested, so one of them cannot be put back on in that
    #     rehearsal however the taking-off went.
    #
    # Either way the patch is on the backend, so putting it on again is not
    # work that needs doing - and refusing the whole run over it is what left
    # the owner with no way to update at all.
    #
    # 1. `git apply --reverse --check` against those real files. This is the
    #    maker's canonical evidence and the answer when the patch is the top
    #    of the stack on the backend. It is not enough on its own: a patch
    #    with another patch sitting directly under it can never reverse, so
    #    it answers "not on" for a patch that IS on (measured 2026-10-08:
    #    screen-attach answers yes, tutorials answers no, and both are on).
    #
    # 2. Then the patch's own bytes, read out of the .patch file itself and
    #    from no other copy of it: EVERY line the patch ADDS is in the target
    #    file, verbatim, AND THE HUNK IT BELONGS TO IS IN THE SHAPE THE PATCH
    #    WRITES IT - each added line after the one before it in the patch's own
    #    order, and no further from it than the patch itself puts it, plus
    #    $Tolerance for what later patches inserted between them. And every
    #    line the patch takes out is gone. Every hunk of every file it names,
    #    or a patch only half on would pass - and a half-applied backend is
    #    the worst outcome this script exists to prevent, so that one MUST
    #    still refuse. A patch that adds nothing at all is not evidence of
    #    anything and answers no.
    #
    #    WHERE, and not just WHETHER, is load-bearing (2026-10-08). A patch's
    #    added lines are ordinary code, and lines identical to them are
    #    elsewhere in a long file: a later patch in the same list may even add
    #    the same line. Measured here before the position was asked for: a
    #    three-patch stack whose middle patch was NOT on the backend answered
    #    "already on" for it, its added line being repeated further down by the
    #    patch above it, and the run then refused anyway - the very refusal
    #    this fallback exists to remove. So a hunk that adds only ONE line is
    #    not answered by that line being somewhere in the file: it also needs a
    #    NEIGHBOUR out of its own hunk - a line the patch prints around it -
    #    found as near to it as the patch puts it.
    #
    #    AND THE POSITION IS NOT AN ABSOLUTE LINE NUMBER (the correction of
    #    2026-10-08, the same day as the first attempt at this rule). The first
    #    version asked for each added line within $Tolerance lines of the line
    #    its HUNK HEADER names. That line is where the patch was WRITTEN. A
    #    real backend has other patches applied above it, and they push the
    #    work down, so the number means nothing: measured on the owner's own
    #    files, the hunks' work sat 593 to 3,673 lines below the line its
    #    header named, and the rule answered "not on" for 112 patches that ARE
    #    on - proof: on a copy of that same backend with jarvis_hud.py in LF,
    #    the strip loop above takes 122 of them off cleanly. Order and shape
    #    survive that drift; a line number does not.
    #
    #    This is weaker than taking the patch off, and it is meant to be: it
    #    answers "the work is in the file", not "the file is exactly the
    #    patch's output". It is only ever asked about a patch the rehearsal has
    #    already failed to put on, and only to decide that the patch may be
    #    LEFT ALONE - never to decide that a patch may be left off.
    function Test-PatchOnBackend {
        # $Tolerance is no longer a distance from the hunk header's line: it is
        # the slack allowed BETWEEN the added lines of one hunk, over and above
        # the gap the patch itself writes. 200 lines is generous for a later
        # patch that inserted into the middle of a block.
        param([string] $File, [int] $Tolerance = 200)
        $here = (Get-Location).Path
        try {
            Set-Location -LiteralPath $BackendPath
            if ((Invoke-Patch -File $File -Check -Reverse).Ok) { return $true }

            # What the patch adds (with the line each one should be at) and
            # takes out, per target file. A header names the file as
            # `b/<name>`; the date some of these patches carry sits after a
            # tab, exactly as in the missing-file check at the top of this
            # script. Every line also carries the HUNK it belongs to, because a
            # hunk is the unit the patch writes and the unit the rule below
            # judges; a context line is kept too, as the neighbour a one-line
            # hunk has to have.
            $adds = @{}
            $dels = @{}
            $ctxs = @{}
            $cur = $null
            $rem = 0
            $addLeft = 0
            $at = 0
            $hunk = 0
            foreach ($line in (Get-Content -LiteralPath $File)) {
                if ($rem -gt 0 -or $addLeft -gt 0) {
                    # The body of a patch line, whatever its prefix. An empty
                    # line is an empty context line: git accepts it, and an
                    # editor that strips trailing spaces writes it.
                    $body = ''
                    if ($line.Length -gt 1) { $body = $line.Substring(1) }
                    if ($line.StartsWith('+')) {
                        $adds[$cur] += , @{ Line = $body; At = $at; Hunk = $hunk }
                        $addLeft--
                        $at++
                    }
                    elseif ($line.StartsWith('-')) { $dels[$cur] += , $body; $rem-- }
                    else {
                        $ctxs[$cur] += , @{ Line = $body; At = $at; Hunk = $hunk }
                        $rem--; $addLeft--; $at++
                    }
                    continue
                }
                if ($line.StartsWith('+++ ')) {
                    $cur = $line.Substring(4).Split("`t")[0].Trim()
                    if ($cur.StartsWith('b/')) { $cur = $cur.Substring(2) }
                    if (-not $adds.ContainsKey($cur)) {
                        $adds[$cur] = @(); $dels[$cur] = @(); $ctxs[$cur] = @()
                    }
                    continue
                }
                if ($line -match '^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@') {
                    $rem     = if ($Matches[1]) { [int]$Matches[1] } else { 1 }
                    $addLeft = if ($Matches[3]) { [int]$Matches[3] } else { 1 }
                    $at      = [int]$Matches[2]
                    $hunk++
                }
            }

            $anyAdded = $false
            $seen = @{}
            $where = @{}
            foreach ($name in $adds.Keys) {
                # Every file it names must be there, or this cannot be answered
                # about it.
                if (-not (Test-Path -LiteralPath (Join-Path (Get-Location).Path $name))) { return $false }
                # Read once per file: a patch may name the same file in several
                # headers (the first screen.patch did), and re-reading it for
                # every line is what makes this slow on a 6,500-line file. The
                # line numbers each distinct line sits at are indexed beside it,
                # so a hunk can be followed down the file without walking it
                # once per added line.
                if (-not $seen.ContainsKey($name)) {
                    $text = @(Get-Content -LiteralPath (Join-Path $BackendPath $name))
                    $seen[$name] = $text
                    $index = @{}
                    for ($i = 0; $i -lt $text.Count; $i++) {
                        $key = $text[$i]
                        if (-not $index.ContainsKey($key)) {
                            $index[$key] = [System.Collections.Generic.List[int]]::new()
                        }
                        $index[$key].Add($i + 1)
                    }
                    $where[$name] = $index
                }
                $lines = $seen[$name]
                $index = $where[$name]
                # One hunk at a time, in the order the patch writes them.
                $list = @($adds[$name])
                $k = 0
                while ($k -lt $list.Count) {
                    $h = $list[$k].Hunk
                    $run = @()
                    while ($k -lt $list.Count -and $list[$k].Hunk -eq $h) {
                        $run += $list[$k]; $k++
                    }
                    # Follow the hunk's added lines down the file: each one
                    # there, after the line before it in the patch's own order,
                    # no further from it than the patch itself puts it (plus
                    # $Tolerance for what a later patch inserted in between).
                    # A line missing, or out of order, or on the far side of the
                    # file, means the work is not there in the shape the patch
                    # writes it.
                    $prev = 0
                    for ($j = 0; $j -lt $run.Count; $j++) {
                        $gap = $Tolerance
                        if ($j -gt 0) {
                            $gap = $Tolerance + [Math]::Abs($run[$j].At - $run[$j - 1].At)
                        }
                        if (-not $index.ContainsKey($run[$j].Line)) { return $false }
                        $spots = $index[$run[$j].Line]
                        $idx = $spots.BinarySearch($prev)
                        if ($idx -lt 0) { $idx = -$idx - 1 }
                        else { while ($idx -lt $spots.Count -and $spots[$idx] -le $prev) { $idx++ } }
                        if ($idx -ge $spots.Count) { return $false }
                        $spot = $spots[$idx]
                        if ($prev -gt 0 -and ($spot - $prev) -gt $gap) { return $false }
                        $prev = $spot
                    }
                    # A hunk of ONE added line has no order to prove anything
                    # with: the line being somewhere in the file is what a later
                    # patch repeating it looks like too (measured 2026-10-08).
                    # So it needs a neighbour out of its own hunk - a context
                    # line the patch prints around it - and that neighbour has to
                    # be as near to it as the patch puts it.
                    if ($run.Count -lt 2) {
                        $anchored = $false
                        foreach ($c in @($ctxs[$name])) {
                            if ($c.Hunk -ne $h) { continue }
                            if ($c.Line.Trim().Length -lt 3) { continue }
                            if (-not $index.ContainsKey($c.Line)) { continue }
                            $near = [Math]::Abs($c.At - $run[0].At) + $Tolerance
                            foreach ($p in $index[$c.Line]) {
                                if ([Math]::Abs($p - $prev) -le $near) { $anchored = $true; break }
                            }
                            if ($anchored) { break }
                        }
                        if (-not $anchored) { return $false }
                    }
                    $anyAdded = $true
                }
                # And the lines it takes out are gone. Only the distinctive
                # ones (three characters or more once trimmed): a one- or
                # two-character snip is far more likely to be some other line
                # that happens to match.
                foreach ($d in @($dels[$name])) {
                    if ($d.Trim().Length -lt 3) { continue }
                    if (@($lines) -ccontains $d) { return $false }
                }
            }
            return $anyAdded
        } finally { Set-Location -LiteralPath $here }
    }

    try {
        # (a) is it already patched? Reverse the stack, newest first.
        $reversedAll = Test-StackReverses

        if ($reversedAll) {
            $already = $true
            if ($PATCHES.Count -gt 0) {
                Say ""
                Ok "All $($PATCHES.Count) patches are already applied. Nothing to do."
            }
        }
        else {
            # (b) will the stack apply? Forward, in order.
            Say "Rehearsing all $($PATCHES.Count) on a copy first." Cyan
            Reset-Rehearsal
            Push-Location -LiteralPath $rehearsal
            foreach ($name in $PATCHES) {
                $full = Join-Path $PatchSrc (Split-Path -Leaf $name)
                if (-not (Test-Path -LiteralPath $full)) {
                    $broken += @{ Name = $name; Why = "missing from $PatchDir" }
                    Bad "$name - not found"
                    continue
                }
                $r = Invoke-Patch -File $full
                if ($r.Ok) {
                    Say "  ok           $name"
                    # Round 0: it goes on a clean copy from the text in this
                    # list. Overridden later by anything the strip or the
                    # re-apply learns.
                    Set-PatchClass -Name $name -Verdict 'taken-off' -Round 0
                }
                else {
                    $broken += @{ Name = $name; Why = $r.Output }
                    # Not "FAIL" yet: on a backend an earlier run patched,
                    # this is expected, and (c) below may still succeed.
                    Say "  not onto the files as they are   $name" Yellow
                }
            }
            Pop-Location

            # (c) PART of the stack is already on. The usual case on a real
            # machine: an earlier run applied the list as it was then, and
            # since then patches were added - at the end, and at least one
            # (decide-once) in the MIDDLE. (a) fails because the newest
            # patches are not on; (b) fails because the old ones cannot go
            # on twice. Neither is a broken patch.
            #
            # So: on a fresh copy, take off every patch that IS on, newest
            # first, each one tested on its own the way -Revert does it; then
            # put the whole list back on in order. Not a search for "the
            # first N are applied": decide-once sits in the middle and is not
            # on the owner's machine, so the applied ones are not an unbroken
            # run from the top.
            #
            # And a patch that is on may be an OLDER TEXT of it: several were
            # edited after they were published, and the current text cannot
            # take off the old one. So when the current text will not come
            # off, every earlier committed text of that patch is tried,
            # newest first (backend/patch-history, read above). The one that
            # comes off cleanly is the one that is there; it is taken off
            # here on the copy, and later from the real files, and the
            # current text goes on in its place with everything else.
            if ($broken.Count -gt 0) {
                Reset-Rehearsal
                Push-Location -LiteralPath $rehearsal
                # Each: @{ Name = <list entry>; File = <the text that came
                # off>; Older = <plain words, or $null for the current text> }
                $found = @()
                # The ones that are on but could not be taken off AND put back
                # on by this rehearsal (Test-PatchOnBackend). Named and left
                # exactly as they are - on both the copy and the real files.
                $alreadyOn = @()
                $backwards = @($PATCHES); [array]::Reverse($backwards)
                foreach ($name in $backwards) {
                    $full = Join-Path $PatchSrc (Split-Path -Leaf $name)
                    if (-not (Test-Path -LiteralPath $full)) { continue }
                    if ((Invoke-Patch -File $full -Check -Reverse).Ok) {
                        if ((Invoke-Patch -File $full -Reverse).Ok) {
                            $found += @{ Name = $name; File = $full; Older = $null }
                            Set-PatchClass -Name $name -Verdict 'taken-off' -Round 2
                        }
                        continue
                    }
                    # Not the current text. An older one, from before it was
                    # edited? (The same order -Revert uses.)
                    $older = $null
                    foreach ($o in @(Get-OlderVersions -Name $name)) {
                        if ((Invoke-Patch -File $o.File -Check -Reverse).Ok) { $older = $o; break }
                    }
                    if ($older) {
                        if ((Invoke-Patch -File $older.File -Reverse).Ok) {
                            $found += @{ Name = $name; File = $older.File; Older = $older.Label }
                            Set-PatchClass -Name $name -Verdict 'taken-off-older-text' -Older $older.Label -Round 2
                        }
                        continue
                    }
                    # Nothing comes off: this patch is either already on in a
                    # form no text of it can take off, or it is not on at all.
                    # The strip above is the ONLY question that needs the whole
                    # copy, so it is the only place the weaker one is asked.
                    # Answering yes takes this patch out of both the strip and
                    # the re-apply - on the copy and on the real files - so the
                    # two stay the same shape (see Test-PatchOnBackend).
                    if (Test-PatchOnBackend -File $full) {
                        $alreadyOn += @{ Name = $name; File = $full }
                        Set-PatchClass -Name $name -Verdict 'on-but-unstrippable' -Round 2
                    }
                }
                if ($found.Count -gt 0 -or $alreadyOn.Count -gt 0) {
                    $olderFound = @($found | Where-Object { $_.Older })
                    Say ""
                    if ($found.Count -gt 0) {
                        Say "$($found.Count) of these are already on your backend from an earlier run." Cyan
                        if ($olderFound.Count -gt 0) {
                            Say "$($olderFound.Count) of those are an OLDER version of the patch, from before it" Cyan
                            Say "was changed here. Each is taken off and the current version put on:" Cyan
                            foreach ($f in $olderFound) { Say "  older        $($f.Name)  -  $($f.Older)" Yellow }
                        }
                    }
                    if ($alreadyOn.Count -gt 0) {
                        # Said plainly, because the patch does NOT come off and
                        # go back on: this run leaves it exactly as it is.
                        Say "$($alreadyOn.Count) more are already on your backend and cannot be taken off and" Cyan
                        Say "put back on: the file has moved on around them. They are LEFT AS THEY" Cyan
                        Say "ARE - not taken off, not applied again - and the run carries on:" Cyan
                        foreach ($f in $alreadyOn) { Say "  already on   $($f.Name)" Yellow }
                    }
                    Say "Rehearsing again: take those off, newest first, then put all" Cyan
                    Say "$($PATCHES.Count) back on in order. Still on the copy." Cyan
                    $again = @()
                    # The patches this strip took off this copy, by name - read
                    # once, because the loop below asks about every patch in the
                    # list. See the note under the apply for what asking it about
                    # one of these cost.
                    $stripped = @($found | ForEach-Object { $_.Name })
                    foreach ($name in $PATCHES) {
                        $full = Join-Path $PatchSrc (Split-Path -Leaf $name)
                        if (-not (Test-Path -LiteralPath $full)) {
                            $again += @{ Name = $name; Why = "missing from $PatchDir" }
                            continue
                        }
                        # Already on, and left exactly as it is: the strip could
                        # not take it off, so this rehearsal cannot put it back
                        # on either. The real run leaves it alone for the same
                        # reason (see Test-PatchOnBackend).
                        if (@($alreadyOn | ForEach-Object { $_.Name }) -contains $name) { continue }
                        # A PATCH THE STRIP TOOK OFF THIS COPY IS NOT ON THIS
                        # COPY ANY MORE, so putting it back on IS this loop's
                        # job for it (2026-10-10).
                        #
                        # Why the question below must not be asked about one of
                        # those. Test-PatchOnBackend reads the REAL backend
                        # folder. Every patch the strip took off came off that
                        # folder, so the answer there is "yes, already on" for
                        # all of them - correctly. Skipping them on that answer
                        # leaves the rehearsal copy WITHOUT their work, and the
                        # copy is then not the tree the real run builds: the real
                        # run keeps only the patches it could not take off, and
                        # puts every one of these back.
                        #
                        # What that cost, measured. The owner's run of
                        # 2026-10-10 16:22 (the log this branch was opened for)
                        # stripped 134, skipped 101 of them here, and named 16
                        # "will not apply" - and all 16 are patches whose context
                        # lines are other patches' own output, so they cannot
                        # apply to a copy missing those 101:
                        # schedule.patch's hunk wants wiki.patch's comment,
                        # token-store.patch's wants bind-wildcard.patch's
                        # `_binds_every_interface`, docker.patch's wants
                        # tutorials.patch's block, and so on. Measured on a copy
                        # of that same backend (2026-10-10): strip what reverses
                        # and put ALL 135 back on, and 135 of 135 apply, and the
                        # copy comes out byte for byte the owner's own files plus
                        # docker.patch's install block - the one patch that was
                        # genuinely not on them. Nothing about those 16 patches
                        # was wrong.
                        #
                        # And the question cannot be moved earlier to avoid this:
                        # asked of the 34 the strip would otherwise re-apply,
                        # while the 101 above them are still on the files, NONE
                        # of the 34 reverses at all, and 33 of the 34 then cannot
                        # be applied either (measured 2026-10-10) - they are only
                        # reversible from the top of the stack down. So the strip
                        # takes the whole stack off, and this loop puts the whole
                        # stack back on; the one question left is about a patch
                        # the strip did NOT take off, which is what it was built
                        # for.
                        # (docs/UPDATER-REDESIGN.md section 5, build step 5.)
                        #
                        # THE "LEFT ALONE" VERDICT IS OBTAINED HERE, BEFORE THE
                        # APPLY, AND NOT FROM THE APPLY FAILING (2026-10-11).
                        # Until now the only way this loop learned that a patch
                        # was already on was `Invoke-Patch` failing first and
                        # Test-PatchOnBackend explaining it afterwards - "the
                        # verdict was obtained by failing to put it on", which is
                        # not proof that the work is there. That is a real
                        # distinction and not a cosmetic one: on 2026-10-09 a
                        # patch that IS on the owner's files was treated as a
                        # patch this run had PUT on (`taken-off`, the same word a
                        # genuine apply gets), and the strip/undo step then took
                        # it back OFF the real files while `$todo` dropped it from
                        # the re-apply - tutorials.patch and screen-attach.patch
                        # were deleted, silently, and the run still said every
                        # patch was on (commit ba344211 closed that half).
                        #
                        # Asking first cannot change WHERE the work ends up,
                        # because Test-PatchOnBackend reads the real backend
                        # folder and never the rehearsal copy: the question and
                        # its answer are the same before and after the apply. It
                        # also cannot turn a patch that used to go on into one
                        # that is skipped: a patch whose work is genuinely absent
                        # still answers no here and is applied exactly as before,
                        # and one whose apply would have SUCCEEDED -- the case
                        # the design note's own acceptance test names, "a test
                        # whose expected answer is 'left alone' must answer the
                        # same way whether the patch would have applied or not"
                        # -- is now answered from the file instead of from
                        # whichever way the text happened to land on it.
                        if (Test-PatchOnBackend -File $full) {
                            # ... AND A PATCH THE STRIP TOOK OFF THIS COPY IS ONE
                            # THIS LOOP HAS TO PUT BACK ON IT (2026-10-10).
                            #
                            # Test-PatchOnBackend reads the REAL backend folder,
                            # and every patch the strip took off came off that
                            # folder - so the answer above is "yes, already on"
                            # for all of them, correctly. Leaving them there
                            # leaves the rehearsal COPY without their work, and
                            # the copy is then not the tree the real run builds:
                            # the real run keeps only the patches it could not
                            # take off, and puts every one of these back.
                            #
                            # What that cost, measured. The owner's run of
                            # 2026-10-10 16:22 (the log this branch answers)
                            # stripped 134, left 101 of them here, and named 16
                            # "will not apply" - and all 16 are patches whose
                            # CONTEXT LINES ARE OTHER PATCHES' OWN OUTPUT, so
                            # they cannot apply to a copy those 101 are missing
                            # from: schedule.patch's hunk wants wiki.patch's
                            # comment, token-store.patch's wants bind-wildcard's
                            # `_binds_every_interface`, docker.patch's wants
                            # tutorials.patch's own block, and so on. Measured on
                            # a copy of that backend: strip what reverses and put
                            # ALL 135 back on, and 135 of 135 apply, and the copy
                            # comes out byte for byte the owner's files PLUS
                            # docker.patch's install block - the one patch
                            # genuinely not on them. Nothing about those 16 was
                            # wrong.
                            #
                            # And the answer above cannot simply be ignored: a
                            # patch the strip took off can still be one this copy
                            # cannot carry. The miniature state in
                            # backend/test_apply_outcomes.py's
                            # t_a_patch_answered_already_on_is_never_reversed_off
                            # is exactly that - another patch that is NOT on the
                            # files has to go on first, and its line breaks the
                            # older patch's own context. So the COPY is asked
                            # whether it will take it, with `--check`, which
                            # changes nothing: yes -> it goes on below like any
                            # other patch, and the copy is left whole; no -> it is
                            # what "left alone" was built for, and the verdict is
                            # still reached from a question asked before the
                            # apply, never from an apply that failed.
                            $copyTakesIt = ($stripped -contains $name) -and
                                           (Invoke-Patch -File $full -Check).Ok
                            if (-not $copyTakesIt) {
                                # On the backend already, and this rehearsal is
                                # the thing that cannot put it back on without
                                # changing the state it is asked to build (see
                                # Test-PatchOnBackend). It leaves the copy alone
                                # from here, and the real run leaves the real
                                # files alone too - $todo below drops it. Round 2,
                                # the round the strip records in: this is what was
                                # FOUND on the files, which outranks round 0's
                                # "it went on a clean copy".
                                $alreadyOn += @{ Name = $name; File = $full }
                                Set-PatchClass -Name $name -Verdict 'on-but-unstrippable' -Round 2
                                Say "  already on   $name  (left as it is - not put on this run)" Cyan
                                continue
                            }
                        }
                        $r = Invoke-Patch -File $full
                        if ($r.Ok) {
                            Say "  ok           $name"
                            Set-PatchClass -Name $name -Verdict 'taken-off'
                        }
                        else {
                            $again += @{ Name = $name; Why = $r.Output }
                            # The final answer for this patch, and it overrides
                            # the strip's: after re-applying, this patch is not
                            # on the state the run would leave, whatever the
                            # strip thought of it. Written as "not recognised"
                            # rather than left as its earlier verdict, so the
                            # file never says a patch is on a backend that would
                            # not carry it.
                            Set-PatchClass -Name $name -Verdict 'not-recognised'
                            Bad "$name - will not apply"
                        }
                    }
                    # The second answer is the one that means something: the
                    # first was measured against files half-way through.
                    $broken = $again
                    if ($broken.Count -eq 0) {
                        # THE RESULT IS CHECKED BEFORE ANYTHING OF THE OWNER'S IS
                        # TOUCHED (2026-10-08). "Take off what is applied, put the
                        # whole list back on" only produces the state it promises
                        # if every patch that goes on can be taken off again from
                        # where it lands. One that cannot (measured 2026-10-08:
                        # screen-attach.patch sits after tutorials.patch's block
                        # on the real files, and re-applying tutorials puts that
                        # block back exactly where screen-attach's own context
                        # expects to find itself) is dropped from the list by the
                        # branch above and never applied - so the copy ends up
                        # WITHOUT work the real files already had, and the run
                        # would report success on a backend missing a patch. That
                        # is the half-applied backend this script exists to
                        # prevent, so it is refused here, on the copy, while
                        # nothing of the owner's has been changed.
                        $check = Join-Path ([IO.Path]::GetTempPath()) "jarvis-result-check-$TempName"
                        $intact = $true
                        $why = ""
                        try {
                            if (Test-Path -LiteralPath $check) { Remove-Item -LiteralPath $check -Recurse -Force }
                            New-Item -ItemType Directory -Path $check -Force | Out-Null
                            Copy-Item -Path (Join-Path $rehearsal '*.py') -Destination $check -Force
                            $was = (Get-Location).Path
                            Set-Location -LiteralPath $check
                            $bw2 = @($PATCHES); [array]::Reverse($bw2)
                            foreach ($nm in $bw2) {
                                $fp = Join-Path $PatchSrc (Split-Path -Leaf $nm)
                                if (-not (Test-Path -LiteralPath $fp)) { continue }
                                # A patch in $alreadyOn is ON the real files and is left
                                # exactly as it is: the re-apply step below skips it for the
                                # same reason (see the $todo filter further down). Asking this
                                # loop to take it off the rehearsal copy asks for the one thing
                                # it cannot do - screen-attach.patch is nested on
                                # tutorials.patch's own block, so one of the two can never come
                                # off that state however the taking-off went. Refusing the whole
                                # run over it is what left the owner with no way to update at
                                # all (2026-10-09: four runs, every one of them
                                # "NOTHING HAS BEEN CHANGED", the owner still on the build from
                                # the morning of 2026-10-08). It is not the half-applied backend
                                # this check exists to prevent: those patches are not being
                                # re-applied, they are staying on the owner's files untouched.
                                if (@($alreadyOn | ForEach-Object { $_.Name }) -contains $nm) { continue }
                                $r2 = Invoke-Patch -File $fp -Reverse
                                if (-not $r2.Ok) {
                                    $intact = $false
                                    $why = "$nm cannot be taken off the state this run would leave"
                                    break
                                }
                            }
                            Set-Location -LiteralPath $was
                        } finally {
                            Set-Location -LiteralPath $rehearsal
                            Remove-Item -LiteralPath $check -Recurse -Force -ErrorAction SilentlyContinue
                        }
                        if (-not $intact) {
                            $script:ResultRefused = $why
                            $broken += @{ Name = "the state this run would leave"; Why = $why }
                        }
                        # NOT everything the strip found: a patch in BOTH lists
                        # is one the strip took off the copy and the re-apply
                        # above could not put back on, so it was answered
                        # "already on" and this run leaves it alone - $todo
                        # drops it, and so does the result check above. Reversing
                        # it off the owner's real files and then skipping it is
                        # how tutorials.patch and screen-attach.patch were
                        # switched off silently by the run of 2026-10-09 09:40:
                        # "already on ... (left as it is)" in its own log, then
                        # "ok off tutorials.patch" two screens later, then "all
                        # 131 patches are on" - with both features gone.
                        $undoFirst = @($found | Where-Object {
                            -not (@($alreadyOn | ForEach-Object { $_.Name }) -contains $_.Name)
                        })
                    }
                }
                Pop-Location
            }
        }
    } finally {
        Remove-Item -LiteralPath $rehearsal -Recurse -Force -ErrorAction SilentlyContinue
    }

    # The rehearsal is over, so every verdict is in - including the ones from
    # the re-apply, and including a refusal. Written here, before the refusal is
    # printed and before anything of the owner's is touched: a run that refuses
    # is exactly the run whose classification is worth having on disk.
    if ($StateJsonPath) { [void](Write-StateJson -Path $StateJsonPath) }

    if ($broken.Count -gt 0) {
        Say ""
        Bad "$($broken.Count) patch(es) will not apply. NOTHING HAS BEEN CHANGED."
        Say "(The rehearsal ran on a copy. Your backend files were not changed - not even their line endings.)" Cyan
        Say ""
        foreach ($b in $broken) {
            Say "--- $($b.Name) ---" Yellow
            Say $b.Why
        }
        Say ""
        if ($script:ResultRefused) {
            # Not a patch that has drifted: the state this run would leave does
            # not carry every patch, so it is refused before anything is
            # touched. What to do is different, and said plainly.
            Say "This is not a patch that has drifted. Taking the applied ones off and" Cyan
            Say "putting the whole list back on would leave a backend that does not carry" Cyan
            Say "every patch in this list - and a backend missing part of a feature is" Cyan
            Say "worse than one waiting to be updated. So nothing was changed, on" Cyan
            Say "purpose. The patch named above is the one already on your files that" Cyan
            Say "cannot survive that. Send this whole window back, with the line under" Cyan
            Say "its name, and this script gets the case added." Cyan
        }
        else {
            # THE LINE ENDINGS COME FIRST, when they are there (2026-10-08).
            # The owner's run of that day ended with 112 patch names and the
            # message below, on a backend whose jarvis_hud.py had Windows line
            # endings throughout: a patch written with LF can neither go on nor
            # come off a file like that, so the rehearsal cannot tell "on"
            # from "drifted" and blames 112 patches for one file's endings. The
            # check at the top of this script already knows which files they
            # are; saying it here is the difference between an afternoon of
            # regenerating patches and one command.
            if ($crlfFiles.Count -gt 0) {
                Say "START HERE: $($crlfFiles.Count) of the files these patches change have" Cyan
                Say "Windows line endings, and the patches are written with LF. A patch" Cyan
                Say "cannot go on or come off a file like that, so the list above is mostly" Cyan
                Say "that one thing, not $($broken.Count) broken patches:" Cyan
                foreach ($cf in $crlfFiles) { Say "  $($cf.Name) ($($cf.Count) CRLF lines)" Yellow }
                Say "Run this same command again with  -FixLineEndings  on the end: each file" Cyan
                Say "is copied into _jarvis-backup-<date>-endings first, then only its line" Cyan
                Say "endings change. Nothing else about it is touched." Cyan
                Say ""
            }
            Say "Usually this means the backend file has moved on since the patch was" Cyan
            Say "written, or was edited by hand. (Older versions of these patches that" Cyan
            Say "this repository ever published were already tried and would have" Cyan
            Say "been recognised.) Send the block above back and the patch gets" Cyan
            Say "regenerated." Cyan
        }
        Add-Problem "$($broken.Count) patch(es) will not apply to your files as they are: $(($broken | ForEach-Object { $_.Name }) -join ', '). Nothing was changed."
        Finish-Run
    }

    # The rehearsal worked. From here on the owner's real files are touched,
    # so a running Atlas has to be closed first (Windows locks open files,
    # and a running Atlas would keep the old code in memory anyway).
    Assert-JarvisClosed

    # -FixLineEndings: only now, with everything else known to be fine.
    if ($FixLineEndings -and $crlfFiles.Count -gt 0) { Convert-BackendEndings -Files $crlfFiles }

    # No early exit here even with -SkipTests: step 3 (the modules) still
    # has to run on a backend whose patches are all on already.
    if ($already) { Say "" }

    # --- 2. back up, then apply ----------------------------------------------
    # One backup folder for the whole run: the patched files below, and any
    # older copy of a module that step 3 replaces.
    $backup = Join-Path $BackendPath "_jarvis-backup-$Stamp"
    $script:State.Backup = $backup
    if (-not $already) {
        # The patches this run puts on. (c) already knows which ones must NOT
        # be: the ones it found on the backend and could not put back on, which
        # stay on the real files - applying those again is the one thing that
        # cannot work (see Test-PatchOnBackend). Everything else goes on,
        # whether it was taken off above or was never on at all.
        $todo = @($PATCHES | Where-Object {
            $n = $_
            -not (@($alreadyOn | ForEach-Object { $_.Name }) -contains $n)
        } | ForEach-Object { Join-Path $PatchSrc (Split-Path -Leaf $_) })
        New-Item -ItemType Directory -Path $backup -Force | Out-Null

        # Every file named in any patch header, so a revert is always possible
        # even if this script is never run again.
        # That includes the files an OLDER text being taken off names: it may
        # touch a file the current list does not.
        $touched = @{}
        $headerSources = @($todo) + @($undoFirst | ForEach-Object { $_.File })
        foreach ($full in $headerSources) {
            foreach ($line in (Get-Content -LiteralPath $full)) {
                # Up to a tab, for the same reason as the missing-file check.
                if ($line -match '^\+\+\+ b/([^\t]+)') { $touched[$Matches[1].Trim()] = $true }
            }
        }
        foreach ($f in $touched.Keys) {
            if (Test-Path -LiteralPath $f) {
                $dest = Join-Path $backup $f
                # Every current patch touches a top-level .py, but a future one
                # might not, and a backup that silently skipped a file would be
                # discovered at the worst possible moment.
                $destDir = Split-Path -Parent $dest
                if ($destDir -and -not (Test-Path -LiteralPath $destDir)) {
                    New-Item -ItemType Directory -Path $destDir -Force | Out-Null
                }
                Copy-Item -LiteralPath $f -Destination $dest
            }
        }
        Say ""
        Ok "Backed up $($touched.Count) file(s) to $backup"
        # For the manifest (step 2), written below: the files this list's own
        # patch headers name.
        $targetFiles = @($touched.Keys)

        # From (c): what an earlier run left on, taken off newest first -
        # exactly what the rehearsal did before the whole list applied, with
        # the same text (the current one, or the older one it found).
        if ($undoFirst.Count -gt 0) {
            Say ""
            # ASK FIRST, ON A COPY (2026-10-08). Taking patches off the real
            # files and putting them back on only works if the WHOLE undo can
            # be done. (c) proved that on a copy of a copy: its strip went
            # through the rehearsal tree, and a patch that is on the real files
            # but cannot come off there can stop the undo in the middle - after
            # the earlier ones are already off. That leaves a half-updated
            # backend, which is the one outcome this script exists to prevent.
            # So the same strip is done once more on a throwaway copy of the
            # real files first; if it cannot finish, nothing of the owner's has
            # been touched.
            $undoTest = Join-Path ([IO.Path]::GetTempPath()) "jarvis-undo-check-$TempName"
            $undoOk = $false
            $why = ""
            try {
                if (Test-Path -LiteralPath $undoTest) { Remove-Item -LiteralPath $undoTest -Recurse -Force }
                New-Item -ItemType Directory -Path $undoTest -Force | Out-Null
                Copy-Item -Path (Join-Path $BackendPath '*.py') -Destination $undoTest -Force
                $was = (Get-Location).Path
                Set-Location -LiteralPath $undoTest
                $undoOk = $true
                foreach ($u in $undoFirst) {
                    $r = Invoke-Patch -File $u.File -Reverse
                    if (-not $r.Ok) {
                        $undoOk = $false
                        $why = "$($u.Name): " + (($r.Output -split "`n")[0])
                        break
                    }
                }
                Set-Location -LiteralPath $was
            } finally {
                Set-Location -LiteralPath $BackendPath
                Remove-Item -LiteralPath $undoTest -Recurse -Force -ErrorAction SilentlyContinue
            }
            if (-not $undoOk) {
                Bad "The patches an earlier run applied cannot all be taken off your files."
                Say "          $why" Red
                Say ""
                Say "Putting the whole list back on needs every one of them off first, so this" Cyan
                Say "run stops HERE, before anything of yours is touched. NOTHING HAS BEEN" Cyan
                Say "CHANGED." Cyan
                Add-Problem "Taking the patches off would stop part-way ($why), so nothing was changed. The backend is exactly as it was."
                Finish-Run
            }
            Say "Taking off $($undoFirst.Count) patch(es) an earlier run applied, newest first." Cyan
            $script:State.Changed = $true
            $script:State.Patching = $true
            foreach ($u in $undoFirst) {
                $r = Invoke-Patch -File $u.File -Reverse
                if ($r.Ok) {
                    if ($u.Older) { Ok "off  $($u.Name)  ($($u.Older) - the current version goes on below)" }
                    else          { Ok "off  $($u.Name)" }
                }
                else {
                    Bad "$($u.Name)`n$($r.Output)"
                    Say ""
                    Bad "Stopped part-way: your backend is only PARTLY updated."
                    Add-Problem "Taking off $($u.Name) failed part-way, so your backend is only partly updated. Atlas may not start until it is restored." -Damaged
                    Finish-Run
                }
            }
        }
        # The patches (c) found to be on and unable to put back on are NOT in
        # $todo: the rehearsal applied every one of them that could go on, and
        # the rest are on the files already.
        Say ""
        Say "Applying $($todo.Count)." Cyan
        $script:State.Changed = $true
        $script:State.Patching = $true

        foreach ($full in $todo) {
            $name = Split-Path -Leaf $full
            $r = Invoke-Patch -File $full
            if ($r.Ok) { Ok $name }
            else {
                Bad "$name`n$($r.Output)"
                Say ""
                Bad "Stopped part-way: your backend is only PARTLY updated."
                Add-Problem "$name failed part-way through applying, so your backend is only partly updated. Atlas may not start until it is restored." -Damaged
                Finish-Run
            }
        }

        # Every patch said "ok" - now look at the files themselves. The whole
        # stack must take off cleanly from a fresh copy of what is on disk
        # now; if it cannot, the tool reported success on files that do not
        # carry the patches (which is what a git that skipped or reshaped
        # the work would look like).
        #
        # A patch (c) left alone is handed to the check as accepted: it is on
        # the backend and this run never touched it, so a reverse that fails
        # for it is the state the owner started from, not a fault. Every other
        # patch still has to come off.
        $verified = $false
        try { $verified = Test-StackReverses -Accept @($alreadyOn | ForEach-Object { $_.Name }) }
        finally { Remove-Item -LiteralPath $rehearsal -Recurse -Force -ErrorAction SilentlyContinue }
        if ($verified) {
            Ok "Checked again on the real files: all $($PATCHES.Count) patches are on."
            if ($alreadyOn.Count -gt 0) {
                Say "  $($alreadyOn.Count) of them were on already and were left as they were:" Cyan
                foreach ($a in $alreadyOn) { Say "    $($a.Name)" Cyan }
            }
            # The whole list really is on the files, so every patch of it can be
            # named in the manifest as the thing this file's text came from.
            $verifiedPatches = @($PATCHES)
            $script:State.Patching = $false
        } else {
            Bad "Every patch said ok, but the real files do not show them all."
            Add-Problem "The patches reported success, but a second check of the real files does not find them all on. Treat the backend as NOT updated." -Damaged
            Finish-Run
        }
    }

# --- 4. what this run could not reproduce: backed up, overwritten, NAMED ----
#
# docs/UPDATER-REDESIGN.md section 5, build step 4, and the owner's answer to
# section 6 question 1 (2026-10-08, "back it up and overwrite"), widened by his
# own words of 2026-10-11: a file the run could NOT reproduce triggers the
# backup-and-overwrite ON THE RUN THAT NOTICED IT, and Atlas says what it
# replaced, BY NAME. Nothing here may be silent.
#
# WHERE THIS SITS, AND WHY IT IS *BEFORE* STEP 3. Both halves of the owner's
# answer are already carried out by the two steps above and below this one, and
# this block is their one honest voice - it writes no file itself:
#
#   * the files a patch of this list names are rewritten by applying the patch
#     (step 2), and step 2 copied each of them into `_jarvis-backup-$Stamp`
#     BEFORE anything touched it;
#   * the modules this repository ships whole are copied over by step 3, which
#     backs the old copy up first ("replaced an older copy (the old one is in
#     ...)" is its own line).
#
# It has to run BEFORE step 3 and not after, and that is the whole reason it is
# here rather than beside the record. Measured 2026-10-11: run after step 3, the
# evidence is already gone - step 3 has replaced the owner's hand-edited module
# with this repository's copy, so the file on disk matches the source, the
# detection finds nothing, and a hand-edit that WAS just overwritten is reported
# nowhere. Before step 3 the owner's own bytes are still on the disk and the
# question can be answered.
#
# WHAT "COULD NOT REPRODUCE" MEANS, in one rule. The record of the last run that
# finished wrote a hash for every `.py` file it left. A file whose hash is no
# longer that one is a file whose bytes this run did not produce - the record
# cannot speak for it. That is the owner's `verified: false` and his "a hash that
# has moved" in a single test, and it needs no separate vocabulary:
#
#   * a hash that has moved  -> the record cannot speak for it (its bytes are
#     not the ones the last good run produced);
#   * `verified: false`      -> the record never could speak for it.
#
# Both end the same way, which is what the owner asked for: the copy of HIS file
# goes into the backup folder and the version this run produces - the patch's
# output, or this repository's own copy - goes in its place, and the run says so
# by name.
#
# WHAT A FILE WITH NO SOURCE IS, AND WHY IT IS NAMED RATHER THAN REPLACED.
# Measured (read only) on the owner's folder 2026-10-11, of its 201 `.py` files:
# 7 are named by a patch header, 180 are shipped by this repository, and 17 have
# no version anywhere in this repository at all - `jarvis_preview.py`,
# `jarvis_style.py`, `jarvis_undo.py`, `patch_openjarvis.py`,
# `spike_sandbox.py` and twelve `test_*.py`. There is nothing to write for
# those. Overwriting them from the published base is not possible (they are not
# in it) and would in any case move files BACKWARDS: section 11 measures
# `jarvis-backend/` differing from the owner's folder in both directions, and
# `test_base_matches_repo.py` exists to refuse exactly that. So they are NAMED,
# in the run's own words, and left alone. Nothing about them is silent and
# nothing of the owner's is destroyed with nothing to restore it from.
#
# IT RUNS ON THE FAST PATH TOO. A hand-edited module this repository ships whole
# does not make the record unusable - `Test-ManifestCurrent` checks the patch
# list and every file a PATCH names, and a shipped module is in neither - so the
# next run prints "No rehearsal was needed" and goes straight to step 3. A
# report that only existed after a rehearsal would be missing for exactly the
# file that needs it (measured 2026-10-11), so this runs on both paths. On the
# first run there is no record at all, so there is nothing for it to compare
# against and nothing for it to claim.
if ($ManifestPath -and $script:ManifestExisting -and $script:ManifestExisting.files) {
    $script:Replaced = @()
    $script:ReplacedWhy = @{}
    $script:NoSource = @()

    # What the last run that finished said about each file.
    $hadRecord = @{}
    foreach ($p in $script:ManifestExisting.files.PSObject.Properties) {
        $hadRecord[[string]$p.Name] = $p.Value
    }

    foreach ($f in @(Get-ChildItem -LiteralPath $BackendPath -Filter '*.py' -File -ErrorAction SilentlyContinue)) {
        $rel = $f.Name
        if (-not $hadRecord.ContainsKey($rel)) { continue }
        $rec = $hadRecord[$rel]

        # The source this run owns for the file, if any: a patch of this list
        # that names it, or a module this repository ships whole. Both are
        # byte-exact, which is what makes an overwrite honest rather than a
        # guess. A file with neither is named and left alone (see above).
        $srcPatch = ''
        if ($rec -and [string]$rec.patch) { $srcPatch = [string]$rec.patch }
        # The full $SHIPPED entry, not just the leaf: ten of them live under
        # `rebuilt/`, so joining the leaf onto the backend folder would look for
        # a source that is not there (measured 2026-10-11).
        $srcShipped = ''
        foreach ($m in $SHIPPED) {
            if ((Split-Path -Leaf $m) -eq $rel) { $srcShipped = $m; break }
        }
        $hasSource = ($srcPatch -ne '' -or $srcShipped -ne '')
        if (-not $hasSource) {
            $script:NoSource += $rel
            Add-Note "$rel is a file the patches do not produce and this repository does not ship whole. The record cannot speak for it, and there is nothing this tool could restore it from, so nothing in it was changed - it is named here so that is not a silent gap."
            continue
        }

        # THE QUESTION, asked against the bytes of the SOURCE this run owns -
        # not against the record's `verified` flag, and this distinction was
        # measured the hard way (2026-10-11).
        #
        # `verified` alone is not the answer. On the owner's folder the first run
        # that finishes records EVERY module this repository ships whole as
        # `verified: false`, because no patch of the list names one - so reading
        # `verified: false` as "this run could not reproduce it" made a run name
        # 180 modules, when in truth step 3 had reproduced every one of them
        # perfectly from this repository, and the one file that had really been
        # missed was lost in the middle of the list.
        #
        # So ask the source. For a module this repository ships whole the source
        # is a file in this checkout and the answer is exact: are the bytes on
        # the disk the ones this repository holds? For a file a patch of the list
        # names the source is the patch output the record wrote down, and the
        # record's hash is the only thing that can say what that was.
        $srcPath = ''
        if ($srcShipped -ne '') { $srcPath = Join-Path $PatchDir $srcShipped }
        $nowSha = Get-Sha256Hex -Path $f.FullName -AsLf
        $wasSha = [string]$rec.sha256

        $unreproduced = $false
        $why = ''
        if ($srcPath -and (Test-Path -LiteralPath $srcPath -PathType Leaf)) {
            $srcSha = Get-Sha256Hex -Path $srcPath -AsLf
            if ($nowSha -and $srcSha -and $nowSha -eq $srcSha) {
                # The bytes on the disk are exactly what this repository holds,
                # so this run reproduced the file perfectly - whether the record
                # could speak for it or not. Nothing was missed and nothing is
                # reported.
                continue
            }
            $unreproduced = $true
            if ($srcPatch -ne '') {
                $why = 'this run replaced it with the version the patches and this repository produce'
            } else {
                $why = 'this run replaced it with this repository''s own copy'
            }
        } elseif ($srcPatch -ne '' -and $rec) {
            if ($rec.verified -ne $true) {
                # The record could never tie this file to the patch that was
                # supposed to produce it. That is the owner's case - the half
                # that did nothing until now.
                $unreproduced = $true
                $why = 'the last finished run could not tie it to the patch that produces it'
            } elseif ($nowSha -and $wasSha -and $nowSha -ne $wasSha) {
                $unreproduced = $true
                $why = 'its hash has moved past the one the last finished run produced'
            }
        }
        if ($unreproduced) {
            $script:Replaced += $rel
            $script:ReplacedWhy[$rel] = $why
        }
    }

# --- 4b. the report, AFTER step 3 has actually replaced them --------------------
#
# The DETECTION above runs before step 3 because that is the only moment the
# owner's own bytes are still on the disk to be compared against. The REPORT
# runs here, after step 3, because until step 3 has run the overwrite has not
# happened - and a run that says it replaced something it did not replace is
# the same class of untruth this whole step exists to remove. Here the claim
# is also true of the backup folder, which steps 2 and 3 have created by now.

    if ($script:Replaced.Count -gt 0) {
        Say ""
        Say "Replaced: $($script:Replaced.Count) file(s) this run could not reproduce have been" Cyan
        Say "          backed up and overwritten, exactly as you asked. By name:" Cyan
        foreach ($r in ($script:Replaced | Sort-Object)) {
            Say "            $r  -  $($script:ReplacedWhy[$r])" Yellow
        }
        if ($script:State.Backup) {
            Say "          Your own copy of each one, byte for byte, is in:" Cyan
            Say "            $($script:State.Backup)" Cyan
        } else {
            Say "          Each one is backed up by the step that replaces it; see the" Cyan
            Say "          _jarvis-backup-* folder in the backend folder." Cyan
        }
        Say "          The version this run produces is in place. Anything you added by hand to" Yellow
        Say "          those files is NO LONGER in the live ones until you put it back from the" Yellow
        Say "          backup folder." Yellow
        $mfBackupSaid = '_jarvis-backup-<date>'
        if ($script:State.Backup) { $mfBackupSaid = $script:State.Backup }
        Add-Note "$($script:Replaced.Count) file(s) were backed up and overwritten because this run could not reproduce them: $(($script:Replaced | Sort-Object) -join ', '). Your copies are in $mfBackupSaid. Any hand-edit in them is no longer in the live files until it is put back."
    }
    if ($script:NoSource.Count -gt 0) {
        Say ""
        Say "Left alone: $($script:NoSource.Count) file(s) have no version in this repository to" Yellow
        Say "          write, so nothing in them was changed. By name:" Yellow
        foreach ($r in ($script:NoSource | Sort-Object)) { Say "            $r" Yellow }
    }
}

    # --- 3. every module this repository ships whole -------------------------
    #
    # $SHIPPED, at the top of this file. Several patches only add a call into
    # a module that ships whole in backend\ (there is nothing on the PC to
    # patch for it), jarvis_agent.py's tools are whole modules, and the ten
    # rebuilt modules are fixed HERE and have to reach the PC somehow. Every
    # one of those imports quietly falls back when the module is missing. So
    # a run that stopped at step 2 could say "patched and proven" with every
    # new feature switched off. Checked here, by content, every run -
    # including the "already applied" one.
    $copied = 0
    $absentSrc = @()
    foreach ($m in $SHIPPED) {
        $src = Join-Path $PatchDir $m
        if (-not (Test-Path -LiteralPath $src)) { $absentSrc += $m; continue }
        # By file name: 'rebuilt/jarvis_voice.py' lands beside jarvis_hud.py,
        # not in a rebuilt folder the backend never looks in.
        $leaf = Split-Path -Leaf $m
        # The rebuilt event bus only replaces a rebuilt one: an original
        # jarvis_events.py carries patches (event-allowlist and friends) that
        # the next run would then fail to find.
        if ($leaf -eq 'jarvis_events.py' -and -not $UsingRebuilt) {
            Say "  skipped      $m (this backend does not use the rebuilt modules)" Yellow
            continue
        }
        $dst = Join-Path $BackendPath $leaf
        $had = Test-Path -LiteralPath $dst
        if ($had -and (Get-FileHash -LiteralPath $dst).Hash -eq (Get-FileHash -LiteralPath $src).Hash) {
            continue
        }
        if ($had) {
            if (-not (Test-Path -LiteralPath $backup)) {
                New-Item -ItemType Directory -Path $backup -Force | Out-Null
            }
            Copy-Item -LiteralPath $dst -Destination (Join-Path $backup $leaf) -Force
        }
        $script:State.Changed = $true
        Copy-Item -LiteralPath $src -Destination $dst -Force
        $copied++
        if ($had) { Ok "$leaf - replaced an older copy (the old one is in $backup)" }
        else      { Ok "$leaf - copied in (it was not there, so what it does was off)" }
    }
    if ($absentSrc.Count -gt 0) {
        # Not silently skipped: this is a broken checkout of this repository,
        # not a problem with the backend.
        Bad "$($absentSrc.Count) module(s) this script ships are missing from this repository's backend folder:"
        foreach ($a in $absentSrc) { Say "          $a" Red }
        Say "        Get a fresh copy of the repository (git pull) and run this again." Cyan
        Add-Problem "$($absentSrc.Count) module(s) this script ships are missing from this repository ($($absentSrc -join ', ')), so the features they carry are OFF. Get a fresh copy (git pull) and run again."
    }
    if ($copied -eq 0 -and $absentSrc.Count -eq 0) {
        Ok "All $($SHIPPED.Count) modules this repository ships are there and up to date."
    }

} finally {
    Pop-Location
    # The LF copies were only ever an intermediate. Leaving twenty patch files
    # in %TEMP% after every run is the kind of litter nobody notices until a
    # disk is full.
    Remove-Item -LiteralPath $LfDir -Recurse -Force -ErrorAction SilentlyContinue
}

# --- 3b. the two files "Check for tool updates" reads -----------------------
#
# jarvis_tool_updates.py has no other way to reach backend\requirements.lock
# or jarvis-desktop\src-tauri\Cargo.lock on the owner's PC - the real backend
# folder is not this checkout. Copied by content, every run, the same
# "already matches: leave it; an older one: back it up first" rule step 3
# uses for the modules themselves - NOT part of $SHIPPED, because neither
# file is Python (quiz_grader_cases.json, for eval_quiz_grader.py, rides here too; test_shipped_modules.py parses every $SHIPPED entry as a
# module's source). Cargo.lock lands under a different name (rust-crates.lock)
# so it is never mistaken for an active Rust project sitting in a Python
# backend folder.
Say ""
$toolManifests = @(
    @{ Src = (Join-Path $PatchDir 'requirements.lock'); Dst = 'requirements.lock' }
    @{ Src = (Join-Path $RepoRoot 'jarvis-desktop\src-tauri\Cargo.lock'); Dst = 'rust-crates.lock' }
    @{ Src = (Join-Path $PatchDir 'quiz_grader_cases.json'); Dst = 'quiz_grader_cases.json' }
)
$manifestsCopied = 0
$manifestsAbsent = @()
foreach ($m in $toolManifests) {
    if (-not (Test-Path -LiteralPath $m.Src)) { $manifestsAbsent += $m.Src; continue }
    $dst = Join-Path $BackendPath $m.Dst
    $had = Test-Path -LiteralPath $dst
    if ($had -and (Get-FileHash -LiteralPath $dst).Hash -eq (Get-FileHash -LiteralPath $m.Src).Hash) {
        continue
    }
    if ($had) {
        if (-not (Test-Path -LiteralPath $backup)) {
            New-Item -ItemType Directory -Path $backup -Force | Out-Null
        }
        Copy-Item -LiteralPath $dst -Destination (Join-Path $backup $m.Dst) -Force
    }
    $script:State.Changed = $true
    Copy-Item -LiteralPath $m.Src -Destination $dst -Force
    $manifestsCopied++
    if ($had) { Ok "$($m.Dst) - replaced an older copy (the old one is in $backup)" }
    else      { Ok "$($m.Dst) - copied in (Check for tool updates was off until now)" }
}
if ($manifestsAbsent.Count -gt 0) {
    Bad "$($manifestsAbsent.Count) file(s) 'Check for tool updates' reads are missing from this repository:"
    foreach ($a in $manifestsAbsent) { Say "          $a" Red }
    Say "        Get a fresh copy of the repository (git pull) and run this again." Cyan
    Add-Problem "$($manifestsAbsent.Count) file(s) 'Check for tool updates' reads are missing from this repository ($($manifestsAbsent -join ', ')). Get a fresh copy (git pull) and run again."
} elseif ($manifestsCopied -eq 0) {
    Ok "requirements.lock and rust-crates.lock (for 'Check for tool updates') are there and up to date."
}

# The real Python, or $null. Needed by steps 4 to 6.
$py = Find-Python
if ($py) {
    Say ""
    Say "Python  : $($py.Exe)  ($($py.Version), found as '$($py.Via)')"
    $pyVer = [version]$py.Version
    if ($pyVer -lt [version]'3.11') {
        Warn "Python $($py.Version) is older than 3.11. The backend is written for 3.11 or"
        Say "        newer; install 3.12 with: winget install Python.Python.3.12" Cyan
    }
}

# --- 4. the settings file: put in place if absent, NEVER overwritten -----------
#
# jarvis-framework.toml holds decisions only the owner makes - which actions
# ask first, which tools are on, where the notes live. Overwriting it would
# undo them without a word. So: if the backend would find no settings file
# at all, this repository's copy is put beside jarvis_hud.py. If there is
# one, EVERY LINE OF IT IS KEPT, and the differences are printed below.
#
# THE ONE EXCEPTION, AND WHY IT HAS TO BE ONE (found 2026-10-06)
#
# A patch adds an ACTION, and that action's tier is a line in [autonomy.tiers].
# A line is something a fresh install gets and an existing file never did -
# and this step used to print the difference and stop there. So a new action
# arrived WITHOUT its tier line, the gate resolved it through
# unknown_action_tier ("ask" - fail-safe, but not the tier it was written
# for), and two suites on the owner's PC failed with
# "every action in the repository's shipped [autonomy.tiers] has a line in
# the live one" - four red checks on a repository that was entirely correct.
# The tests were right. The config had simply never caught up.
#
# So the missing TIER lines are added now, by backend\_apply_toml_tiers.py,
# which is deliberately the least it can do:
#
#   * only keys that are MISSING, only inside [autonomy.tiers];
#   * the SHIPPED value, spelled out - never "auto" unless the shipped file
#     says "auto", so nothing can be loosened: a missing tier is already
#     "ask", and the only other shipped value ("never", "notify") is
#     stricter, not looser;
#   * a key that is already in the file is never touched, whatever it says -
#     an owner may always choose to be asked more, and a live value that is
#     LOOSER than the shipped one stays tools/sync-framework-tiers.py's
#     decision to report, not this script's to make;
#   * THE ONE EXCEPTION, added 2026-11-18: a `[budget] degrade_chain` line
#     that names a cloud lane this PC does not have. That is not a choice -
#     the lane does not exist in the code any more (the owner's 2026-10-27
#     decision collapsed three cloud lanes into ONE), and a fresh install gets
#     the corrected line while an existing file keeps the stale one forever.
#     The merger replaces exactly that one line with the shipped chain, and
#     only when a name in it is neither a shipped chain name nor the configured
#     local model. A chain the owner shortened, or an absent key, is left alone.
#     `jarvis_router.degrade()` already drops a name it cannot serve, so this
#     is the file being made honest, not the safety; the router carries the
#     safety to the PC on the same update;
#   * it refuses to write at all unless the result parses, every added line
#     reads back, every existing tier is unchanged and no other section moved;
#   * it keeps a dated copy of the file first, and prints its path.
#
# Anything else the two files disagree about ([tools].enabled, a notes
# folder, which voice) is still only printed: those are the owner's own
# choices, and nothing here can know which of the two values he meant.
#
# Looked for where rebuilt\jarvis_framework.py's config_path() looks, in the
# same order, so "the one in use" here is the one the backend reads.
Say ""
$cfgSrc = Join-Path $PatchDir $CONFIG_SRC
$cfgDir = $env:OPENJARVIS_CONFIG_DIR
if (-not $cfgDir) { $cfgDir = $env:JARVIS_CONFIG_DIR }
if (-not $cfgDir) { $cfgDir = Join-Path $HOME '.openjarvis' }
$cfgCandidates = @()
if ($env:JARVIS_FRAMEWORK_TOML) { $cfgCandidates += $env:JARVIS_FRAMEWORK_TOML }
$cfgCandidates += (Join-Path $cfgDir $CONFIG_NAME)
$cfgCandidates += (Join-Path $BackendPath $CONFIG_NAME)
$cfgParent = Split-Path -Parent $BackendPath
if ($cfgParent) { $cfgCandidates += (Join-Path (Split-Path -Parent $BackendPath) $CONFIG_NAME) }
$cfgInUse = $null
foreach ($c in $cfgCandidates) {
    if ($c -and (Test-Path -LiteralPath $c -PathType Leaf)) { $cfgInUse = $c; break }
}
if (-not (Test-Path -LiteralPath $cfgSrc)) {
    Bad "This repository has no $CONFIG_SRC - get a fresh copy (git pull)."
    Add-Problem "This repository has no $CONFIG_SRC (the settings file), so none was put in place. Get a fresh copy (git pull) and run again."
} elseif (-not $cfgInUse) {
    $cfgDst = Join-Path $BackendPath $CONFIG_NAME
    Copy-Item -LiteralPath $cfgSrc -Destination $cfgDst
    $script:State.Changed = $true
    Ok "$CONFIG_NAME - you had none, so this repository's copy is now at $cfgDst"
    Say "        It is yours from now on: this script will never overwrite it." Cyan
} else {
    $mine = [IO.File]::ReadAllText($cfgInUse) -replace "`r`n", "`n"
    $ours = [IO.File]::ReadAllText($cfgSrc) -replace "`r`n", "`n"
    if ($mine -eq $ours) {
        Ok "$CONFIG_NAME - yours ($cfgInUse) is the same as this repository's."
    } else {
        Say "  note  $CONFIG_NAME - yours is kept: $cfgInUse" Cyan
        Say "        It differs from this repository's copy ($cfgSrc)." Cyan
        $missingCount = 0
        if ($py) {
            $prevEap = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            try {
                $diffOut = @(& $py.Exe (Join-Path $PatchDir '_config_diff.py') $cfgInUse $cfgSrc 2>&1)
            } finally {
                $ErrorActionPreference = $prevEap
            }
            $shown = 0
            $missingCount = 0
            foreach ($line in $diffOut) {
                if ($shown -ge 60) { Say "        ... and more. Run it yourself for the whole list:" Cyan; break }
                Say "        $line"
                $shown++
            }
            # `_config_diff.py`'s own summary line: "In this repository's copy
            # but NOT in yours (23)." Used for one honest sentence at the end -
            # a difference nobody is told about is how this whole step failed
            # the owner on 2026-10-06.
            foreach ($line in @($diffOut)) {
                if ($line -match 'NOT in yours \((\d+)\)') { $missingCount = [int]$Matches[1] }
            }
        }
        Say "        Every line of yours is kept. Anything below that is only in this" Cyan
        Say "        repository's copy stays yours to add - except the [autonomy.tiers]" Cyan
        Say "        lines, which are added for you now (shown in full):" Cyan
        # See the top of this step. Only ever ADDS missing tier lines, with the
        # shipped value, and refuses to write anything unless the result parses
        # and every other line is unchanged.
        $tierMerger = Join-Path $PatchDir '_apply_toml_tiers.py'
        if ($py -and (Test-Path -LiteralPath $tierMerger)) {
            $prevEap = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            try {
                $tierOut = @(& $py.Exe $tierMerger --apply $cfgInUse 2>&1)
                $tierMerged = ($LASTEXITCODE -eq 0)
            } finally {
                $ErrorActionPreference = $prevEap
            }
            foreach ($line in $tierOut) { Say "        $line" }
            # What is still missing, read back from the REAL file every run:
            # the script says what it did, and this does not take its word.
            $stillMissing = @()
            $checker = "import sys, tomllib`n" +
                       "cfg = tomllib.loads(open(sys.argv[1], encoding='utf-8-sig').read())`n" +
                       "tiers = (cfg.get('autonomy') or {}).get('tiers') or {}`n" +
                       "sys.exit(0 if sys.argv[2] in tiers else 1)"
            foreach ($line in @($diffOut)) {
                if ($line -match '^\s*\[autonomy\.tiers\]\s+([a-z][a-z0-9_]*)\s*=') {
                    $key = $Matches[1]
                    $prevEap = $ErrorActionPreference
                    $ErrorActionPreference = 'Continue'
                    try {
                        $null = @(& $py.Exe -c $checker $cfgInUse $key 2>&1)
                        if ($LASTEXITCODE -ne 0) { $stillMissing += $key }
                    } finally {
                        $ErrorActionPreference = $prevEap
                    }
                }
            }
            if ($tierMerged -and $stillMissing.Count -eq 0) {
                if ("$tierOut" -match 'Nothing to add') {
                    Ok "$CONFIG_NAME - no [autonomy.tiers] line was missing."
                } else {
                    Ok "$CONFIG_NAME - the missing [autonomy.tiers] lines are now in your file (a copy from before is kept beside it)."
                    $script:State.Changed = $true
                }
            } elseif ($stillMissing.Count -gt 0) {
                Bad "$CONFIG_NAME - these tier lines are STILL missing from $cfgInUse`: $($stillMissing -join ', ')"
                Say "        The actions they name resolve to unknown_action_tier instead, and the" Cyan
                Say "        gate-name suites fail on this. Add them by hand, or run:" Cyan
                Say "          py -3 `"$tierMerger`" --apply `"$cfgInUse`"" Cyan
                Add-Problem "$CONFIG_NAME is missing the [autonomy.tiers] line(s) $($stillMissing -join ', '), so those actions take unknown_action_tier instead of their own tier. Add them to $cfgInUse by hand, or run: py -3 `"$tierMerger`" --apply `"$cfgInUse`""
            } else {
                Warn "the missing [autonomy.tiers] lines could not be added to $CONFIG_NAME."
                Say "        Your backend is patched and running; until those lines are there" Cyan
                Say "        those actions take 'ask' (unknown_action_tier) instead of their own" Cyan
                Say "        tier, and the gate-name suites will say so. Run this, then restart" Cyan
                Say "        the backend:" Cyan
                Say "          py -3 `"$tierMerger`" --apply `"$cfgInUse`"" Cyan
                Add-Note "$CONFIG_NAME is missing [autonomy.tiers] line(s) that this repository's copy has; the update did NOT add them, so those actions take unknown_action_tier ('ask') instead of their own tier. To add them: py -3 `"$tierMerger`" --apply `"$cfgInUse`""
            }
            # 2026-11-18: the merge has ONE other job - a [budget] degrade_chain
            # that names a cloud lane this PC does not have (the stale
            # three-lane list from before the 2026-10-27 decision). Said out
            # loud because it is a line of the owner's own settings file that
            # changed, even though it is a correction rather than a choice.
            if ("$tierOut" -match 'Fixed the stale \[budget\] degrade_chain line in:') {
                Ok "$CONFIG_NAME - [budget] degrade_chain named a cloud lane this PC does not have; it now names the shipped lane(s) only."
                $script:State.Changed = $true
            } elseif ("$tierOut" -match 'degrade_chain names a lane this PC does not have') {
                Warn "$CONFIG_NAME - [budget] degrade_chain names a cloud lane this PC does not have, and the line could not be corrected automatically."
                Say "        Nothing was changed. The router ignores the name, so a rate-limited turn cannot reach it; the file can be edited by hand to the line shown by:" Cyan
                Say "          py -3 `"$(Join-Path $PatchDir '_config_diff.py')`" `"$cfgInUse`" `"$cfgSrc`"" Cyan
            }
        } elseif (-not (Test-Path -LiteralPath $tierMerger)) {
            Warn "'$tierMerger' is missing from this repository, so the missing [autonomy.tiers] lines were not added."
            Say "        Get a fresh copy (git pull) and run again, or add them by hand:" Cyan
            Say "          py -3 `"$tierMerger`" --apply `"$cfgInUse`"" Cyan
            Add-Note "backend\_apply_toml_tiers.py is missing from this repository, so the [autonomy.tiers] lines a new patch needs were NOT added to $cfgInUse; the actions they name take unknown_action_tier ('ask') instead. Get a fresh copy (git pull) and run again."
        }
        Say "        To see the whole difference any time:" Cyan
        Say "          py -3 `"$(Join-Path $PatchDir '_config_diff.py')`" `"$cfgInUse`" `"$cfgSrc`"" Cyan
        if ($missingCount -gt 0) {
            Say "        $missingCount setting(s) this repository has and yours does not - the tier" Cyan
            Say "        lines above were added for you; everything else is yours to add." Cyan
        }
    }
}

# --- the base-file pieces no patch carries (2026-12-04) --------------------------
#
# New gate rows reach a live install only through the repair tool (the owner's
# ruling of 2026-11-14), and nothing ran it: the undo card on the owner's PC
# still said "permanent" after the fix had shipped. Each repair is anchored,
# backed up and compile-checked by the tool itself. One that refuses is
# reported and the run carries on. HERE, before the record is written, so the
# record holds the repaired files.
$repairTool = Join-Path (Join-Path $RepoRoot 'tools') 'repair_live_backend_gaps.py'
if ($py -and (Test-Path -LiteralPath $repairTool -PathType Leaf)) {
    Say ""
    Say "Repairs : adding the pieces no patch carries (each file is backed up first)." Cyan
    $eapWas = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $repairOut = @(& $py.Exe $repairTool --backend-path $BackendPath --apply --each 2>&1)
        $repairCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $eapWas
    }
    foreach ($line in $repairOut) { Say "          $line" }
    if ($repairCode -ne 0) {
        Warn "some repairs could not be made; those files were left as they were."
        Add-Note "Some repairs (tools\repair_live_backend_gaps.py) could not be made. The lines starting REFUSED above say which; those files were not changed."
    }
}

# --- new PC: every drop-in feature added, switched off (2026-12-26) -------------
#
# Step 3 copied the modules in, but a drop-in feature also needs its folder in
# jarvis_plugins\, and nothing here made one. The owner's choice: add them all,
# switched off except modes, jarvis-calendar, read-aloud and update (2026-12-30). The tool does nothing on a PC that is already in use (see its
# own notes for the test), so this is safe on every run.
$addOnTool = Join-Path (Join-Path $RepoRoot 'tools') 'add_new_pc_plugins.py'
if ($py -and (Test-Path -LiteralPath $addOnTool -PathType Leaf)) {
    $addArgs = @($addOnTool, '--backend-path', $BackendPath)
    if ($FirstRunHere) { $addArgs += '--first-run' }
    $eapWas = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $addOut = @(& $py.Exe @addArgs 2>&1)
        $addCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $eapWas
    }
    if ($addOut.Count -gt 0) {
        Say ""
        foreach ($line in $addOut) { Say "$line" }
    }
    if ($addCode -ne 0) {
        Warn "some drop-in features could not be added."
        Add-Note "Some drop-in features (tools\add_new_pc_plugins.py) could not be added. The lines starting 'Add-ons : NOT added' above say which and why."
    }
}

# --- write the record of this run (docs/UPDATER-REDESIGN.md section 5 step 2) ----
#
# Here, and not earlier, on purpose: the patches are on, every module this
# repository ships has been copied in, and the settings file is as settled as it
# gets. What is hashed is therefore the state the rest of this run proved, not a
# state it is about to change. The tests below cannot change a .py file, so the
# record is still true when they have finished.
#
# The record is written on EVERY run that gets here, not only where no record
# existed, and that is the point of "run it twice": the second run reads it,
# finds the files unchanged, and needs no rehearsal at all - while still
# re-checking the modules and the settings, which no hash of a .py file covers.
#
# What it records about a file it could not tie to a patch (see Write-Manifest)
# is decided by the verdicts above, never assumed. On a refusal this line is
# never reached, so the baseline an earlier good run wrote is left exactly as it
# was - the one thing that would make a hand-edit invisible on the next run.
if ($ManifestPath) {
    # Built here as well as on the fast path: a run whose record was unusable
    # still has to write down which patch produced which file, or the next run
    # could never tie a hash to a patch and the record would never become usable.
    $script:ManifestOwner = Get-TargetOwners
    if (-not $already) {
        $script:ManifestShared = @(Get-SharedFiles)
    }
    # This line is only reached by a run that got here with the whole list on the
    # files - either the rehearsal applied it and checked it again, or the record
    # said so and every hash agreed. So the patch list of this run is the list
    # this run can speak for, and a file only one patch of it writes may be tied
    # to that patch. (Setting this only on the fast path left the record written
    # by a drift run calling its own files unverified - measured 2026-10-09.)
    $verifiedPatches = @($PATCHES)
    $mfEntries = @()
    # $script:ManifestDrifted is set when a recorded file has changed since the
    # last good run. A run that found drift does NOT rewrite the record: writing
    # it would bless the hand-edit as the new baseline, and the next run would
    # then whistle past it - the one failure mode section 8 of the design note
    # warns about. Measured 2026-10-09: the first version of this wrote anyway,
    # and the run after a drift reported no drift at all.
    if ($script:ManifestDrifted) {
        Say "Record  : left as it was - this run found drift, so the record of the last" Cyan
        Say "          good run is not replaced (that is what makes the next run say so again)." Cyan
    } else {
    foreach ($n in $PATCHES) {
        $mfEntries += @{
            Name     = Split-Path -Leaf $n
            Patch    = $n
            Verdict  = Get-PatchVerdict -Name $n
            Verified = (@($verifiedPatches) -contains $n)
        }
    }
    $mfDoc = [ordered]@{}
    $mfDocVerified = [ordered]@{}
    # The files a patch of THIS list names, taken from the patch headers rather
    # than from what the apply branch happened to touch: on the fast path that
    # branch never runs, so its list is empty - and a record written there with
    # no verified file in it cannot be used by the run after it (measured
    # 2026-10-09).
    foreach ($rel in @($script:ManifestOwner.Keys)) {
        $full = Join-Path $BackendPath $rel
        if (-not (Test-Path -LiteralPath $full -PathType Leaf)) { continue }
        $mfDoc[$rel] = Get-Sha256Hex -Path $full -AsLf
        # A file is tied to a patch only when exactly one patch of this list
        # names it AND that patch was applied by this run. Everything else - a
        # file two patches write, a file no patch of the list names - is recorded
        # as a hash the record cannot speak for, and is LISTED by the run's own
        # words. That is the owner's answer of 2026-10-09 (question 2): the first
        # run snapshots what his files hold, and then tells him what it could not
        # match. Without this, a file no patch can reproduce would be blessed as
        # verified on the very first run - the silence section 8 warns about.
        $mfOwner = [string]$script:ManifestOwner[$rel]
        $mfDocVerified[$rel] = ($mfOwner -ne '' -and (@($verifiedPatches) -contains $mfOwner))
    }
    foreach ($f in @(Get-ChildItem -LiteralPath $BackendPath -Filter '*.py' -File -ErrorAction SilentlyContinue)) {
        $rel = $f.Name
        if ($mfDoc.Contains($rel)) { continue }
        $mfDoc[$rel] = Get-Sha256Hex -Path $f.FullName -AsLf
        $mfDocVerified[$rel] = $false
    }
    # The first run has no record at all, so every file it names is what the
    # owner's files hold RIGHT NOW - the baseline he chose on 2026-10-09
    # (question 2: "snapshot first, then tell me what it could not match").
    # Nothing of his is modified by this: it is a hash, written beside the
    # backend, and the run's own words name whatever it could not tie to a patch.
    $mfNames = New-Object System.Collections.Generic.List[string]
    foreach ($pn in $PATCHES) { $mfNames.Add([string]$pn) }
    $runState = 'baseline'
    if ($script:ManifestCurrent) { $runState = 'checked' }
    elseif ($script:ManifestExisting) { $runState = 'partial' }
    [void](Write-Manifest -Doc $mfDoc -Entries $mfEntries -State $runState -NameList $mfNames.ToArray() -Verified $mfDocVerified -Owners $script:ManifestOwner -LeftOut $script:LeftOut)
    }
}

# --- 5. Python packages ---------------------------------------------------------
#
# The backend starts without any of these - every import is guarded - but
# memory search by meaning, the voice features and the window-reading tool
# are off until they are installed. backend\requirements.txt says which
# package carries what. pip leaves a package that is already installed alone.
#
# What gets INSTALLED is requirements.lock, not requirements.txt: pip's
# --require-hashes mode refuses any package whose bytes do not match the
# SHA-256 recorded here, and refuses a lock that does not fit this Python.
# Installing the loose requirements.txt would let a newer upload inside a
# range run without the hashes this repository audited (security audit,
# 2026-10-18: supply chain H-3).
$reqs = Join-Path $PatchDir 'requirements.txt'
$lock = Join-Path $PatchDir 'requirements.lock'
if ($SkipPackages) {
    Say ""
    Warn "Python packages (-SkipPackages). To install them yourself:"
    Say "          py -3 -m pip install --require-hashes -r `"$lock`"" Cyan
    Add-Note "Python packages were not installed (-SkipPackages); the features that need them stay off until you install them."
} elseif (-not $py) {
    Say ""
    Bad "Python packages were not installed, because there is no working Python."
    Explain-NoPython
    Add-Problem "Python packages were not installed, because there is no working Python (winget install Python.Python.3.12, then open a NEW PowerShell window and run again)."
} else {
    Say ""
    Say "Installing the Python packages in backend\requirements.lock (hash-checked; a minute or two the first time)." Cyan
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $pipOut = @(& $py.Exe -m pip install --disable-pip-version-check --require-hashes -r $lock 2>&1)
        $pipOk = ($LASTEXITCODE -eq 0)
    } finally {
        $ErrorActionPreference = $prevEap
    }
    if ($pipOk) {
        Ok "Python packages are installed, every one from the hash-locked list."
    } else {
        Bad "pip could not install everything from the hash-locked list. The last lines it printed:"
        Say (($pipOut | Select-Object -Last 15 | ForEach-Object { "        $_" }) -join "`n")
        Say "        Nothing was installed from the loose requirements.txt: a missing or wrong hash is refused." Cyan
        Say "        The backend still starts; the features those packages carry stay off." Cyan
        Say "        Send the lines above back if the reason is not clear." Cyan
        Add-Problem "pip could not install everything from backend\requirements.lock (hash-checked); the features those packages carry stay off. The last lines pip printed are above."
    }
}

# --- 6. prove it -----------------------------------------------------------------

if ($SkipTests) {
    Say ""
    Warn "Tests skipped (-SkipTests). Nothing here has been proven to work."
    Add-Note "The test suites were not run (-SkipTests), so this update is applied but NOT proven."
    Finish-Run
}

if (-not $py) {
    Say ""
    Bad "The patches and modules are in place, but the tests were NOT run: there is no working Python."
    if ($SkipPackages) { Explain-NoPython } else { Say "  (What to do about it is just above.)" Cyan }
    Add-Problem "The tests were NOT run: there is no working Python."
    Finish-Run
}

Say ""
Say "Running the test suites against the patched backend." Cyan
Say ""

# THE ONE THING THAT MAKES THESE RUNNABLE HERE AT ALL.
#
# The suites live in this repository; the modules they test live in the
# owner's backend folder. Until _where.py existed they used one path for both,
# so they only ran in the dev container where the modules are symlinked in -
# and this script would have run them anyway and produced eighteen import
# errors that look exactly like the patches having broken something.
#
# _where.py reads JARVIS_BACKEND for the modules and derives the repo from its
# own location, so both roots are right at once.
$env:JARVIS_BACKEND = (Resolve-Path -LiteralPath $BackendPath).Path

# WHAT A FAILING SUITE'S REASON LOOKS LIKE. This used to keep the LAST 25 LINES
# and nothing else, and that is what cost the owner a diagnosis on 2026-10-05.
#
# test_gate_push.py printed six sections. The failing check is in the second
# one, so its `FAIL` line and the detail beside it were lines 7 and 8 of the
# 54 the suite printed. Only the last 25 lines were shown, and the two sections
# that ran LAST - both of them entirely passing - filled every one of them. The
# log showed a section header, eighteen `ok` lines and nothing else: the
# assertion, the detail and any traceback were gone, and the failure survived
# only as the bare name in "failed: a redacted body reaches the broker
# unchanged".
#
# A check that DIES is worse than one that fails. The suite catches it and
# prints the traceback WHERE THE CHECK RAN - in the middle of the output, never
# the end - so a tail-only view hides exactly the thing a person needs to read.
#
# So `ok` lines are the only kind dropped: they are the one kind that carries
# no reason, and a suite prints them by the hundred. Every other line stays,
# tracebacks included, which is the whole promise. If that is still enormous
# the middle is cut - and the cut says so, so a clipped traceback is never
# mistaken for a whole one.
function Show-SuiteFailure($out) {
    $lines = @("$out" -split "`r?`n")
    $kept = @($lines | Where-Object { $_ -notmatch '^[ \t]*ok[ \t]' })
    $hidden = $lines.Count - $kept.Count
    $note = "      ($hidden passing line(s) hidden - every other line of this suite is below)"
    if (@($kept | Where-Object { $_.Trim() }).Count -eq 0) {
        # Non-zero exit, and nothing but passing checks (or nothing at all):
        # it stopped before it could say why. Say that, rather than printing a
        # blank block that reads like the harness losing the output.
        return "$note`n      (and there is no other line: it stopped before it could say what went wrong)"
    }
    if ($kept.Count -gt 200) {
        $cut = $kept.Count - 200
        $kept = @($kept[0..79]) + @("... $cut line(s) cut here ...") + @($kept[($kept.Count - 120)..($kept.Count - 1)])
    }
    $note + "`n" + (($kept | ForEach-Object { "      $_" }) -join "`n")
}

# WHY A SUITE FAILED, ON THE SAME LINE (2026-10-16). This line used to be a bare
# "FAIL  test_x.py", and that is all the update screen's reader
# (jarvis-desktop\src-tauri\src\update_progress.rs) gets: it tells "this PC
# refused the check" from "the check failed" by reading the reason, so with no
# reason every failure read as a real one. Three of the owner's four failures on
# 2026-10-16 were the PC refusing, and the screen called all four real.
#
# The reason is the suite's own first failing check, and the line UNDER that
# check is where the cause usually is: test_base_matches_repo failed on this
# script's own __pycache__, and those bytes are in the detail, never in the
# check's name. So the detail is joined on - it is what makes the difference
# visible - and the whole thing is capped, because one detail line in that run
# was a two-thousand character list of file names.
#
# The shape is the one the patch path above already prints
# ("FAIL  <name> - will not apply"), reused rather than invented: one shape,
# already read by the parser, instead of a second one to keep in step.
$script:WhyMax = 160

function Get-FirstFailureReason($out) {
    $lines = @("$out" -split "`r?`n")
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -notmatch '^[ \t]*FAIL[ \t]') { continue }
        $said = ($lines[$i] -replace '^[ \t]*FAIL[ \t]+', '').Trim()
        for ($j = $i + 1; $j -lt $lines.Count; $j++) {
            $next = $lines[$j].Trim()
            if (-not $next) { continue }
            # A section header or the next failure ends the detail this check
            # owns; a suite prints one check after another.
            if ($next -match '^(---|=+$)' -or $next -match '^FAIL[ \t]') { break }
            if ($said) { $said = "$said - $next" }
            break
        }
        if ($said.Length -gt $script:WhyMax) {
            $said = $said.Substring(0, $script:WhyMax) + ' ...'
        }
        return $said
    }
    # A suite that died before printing any check has no failing check to name,
    # and the bare name is the honest line. Guessing here would be the dangerous
    # direction: a real failure read as "the PC refused it".
    return ''
}

$tests = @(Get-ChildItem -LiteralPath $PatchDir -Filter 'test_*.py' | Sort-Object Name)
$pass = 0; $fail = @()
# A suite that exits 0 is not necessarily a suite that tested anything: many
# print "SKIP - <reason>" (as a pass) when a file, a package or a machine
# feature they need is absent, and _where.missing() skips a whole suite when a
# backend file is not there. The output is read, and a suite that skipped
# anything is counted and named, never folded into "passed".
$skipped = @()
# A WHOLE-SUITE OPT-OUT IS NOT A MISSING FILE (2026-10-26, review of #861).
# Four suites open a real, VISIBLE browser window and print one SKIPPED
# sentence unless JARVIS_ALLOW_VISIBLE_BROWSER_TESTS=1 is set; they read that
# themselves, and the CI jobs set it so those suites' code-only checks still
# run. What stops a window there is the suites' OWN second switch,
# JARVIS_RUN_REAL_BROWSER, which no CI job sets - not the absence of a
# browser: the Ubuntu backend job installed Playwright's Chromium for another
# suite from 2026-10-27 to 2026-11-17 (it no longer does - a required job must
# not launch a browser), and these four really drove it until the second switch
# existed.
# Counting that as "a backend file or a package is not there" printed a false
# reason on every update, so the two are kept apart and reported in their own
# words.
# Proven/Unproven is unchanged: either kind of skip still means NOT fully
# proven.
$skippedVisible = @()
$visibleBrowserEnv = 'JARVIS_ALLOW_VISIBLE_BROWSER_TESTS'

# Same trap as Invoke-Patch: a test that prints anything to stderr - which a
# failing one does, and several passing ones do too - would terminate the run
# rather than be reported as a failure.
$prev = $ErrorActionPreference
$ErrorActionPreference = 'Continue'

# The suites run real code that writes - the audit log, approval queues,
# switch files. Without this, one run put 131 fake events into your real
# audit log in .openjarvis\logs. So for this run the config folder and the
# audit log are a temporary folder, deleted afterwards. run_suites.py works
# out the variables (the same ones CI's runner uses), one KEY=VALUE a line.
$stateDir = Join-Path ([System.IO.Path]::GetTempPath()) ("jarvis-suite-state-" + $TempName)
$savedEnv = @{}
$stateLines = & $py.Exe (Join-Path $PatchDir 'run_suites.py') --state-env $stateDir 2>$null
foreach ($line in @($stateLines)) {
    $parts = "$line" -split '=', 2
    if ($parts.Count -eq 2 -and $parts[0] -and $parts[1]) {
        $savedEnv[$parts[0]] = [Environment]::GetEnvironmentVariable($parts[0], 'Process')
        [Environment]::SetEnvironmentVariable($parts[0], $parts[1], 'Process')
    }
}
if ($savedEnv.Count -eq 0) {
    Say "  (Could not move the tests' state to a temporary folder; they may write to your real audit log.)" Yellow
}

try {
    foreach ($t in $tests) {
        $out = & $py.Exe $t.FullName 2>&1
        $exitCode = $LASTEXITCODE
        $txt = ($out | Out-String)
        if ($exitCode -eq 0) {
            # A check a suite could not run now prints "skip  <why>" (each
            # suite's own skip() helper, beside its check()), and a handful of
            # older harnesses still print "SKIP  <name>" themselves. Both are
            # read here, case-insensitively. The word has to be a whole word
            # followed by a space, a colon or the end of the line: test_topics.py
            # has a real check named "skipped-this-week is a number per topic",
            # and counting that as a skip would be the same mistake in reverse.
            $skipN = ([regex]::Matches($txt, '(?mi)^[ \t]*(ok[ \t]+)?skip(ped)?(?=[ \t:]|$)')).Count
            $sm = [regex]::Match($txt, '(?i)\b(\d+) skipped\b')
            if ($sm.Success -and [int]$sm.Groups[1].Value -gt $skipN) { $skipN = [int]$sm.Groups[1].Value }
            $pass++
            if ($skipN -gt 0) {
                # Read the suite's OWN sentence, not just its name: a skip to
                # avoid a visible window is an intentional opt-out and must not
                # be reported as a file, a package or a machine feature that is
                # not there.
                if ($txt -match '(?im)^\s*SKIPPED\s+.*VISIBLE browser window') {
                    Warn "$($t.Name) - passed, but its checks were SKIPPED (not proven): it starts a real, VISIBLE browser window. Set $visibleBrowserEnv=1 to run it."
                    $skippedVisible += $t.Name
                } else {
                    Warn "$($t.Name) - passed, but $skipN part(s) were SKIPPED (not proven)"
                    $skipped += "$($t.Name) ($skipN)"
                }
            } else { Ok $t.Name }
        }
        else {
            # The reason rides on the same line, so the update screen can tell a
            # real failure from a check this PC refused - see
            # Get-FirstFailureReason above. `$fail` keeps the bare suite name:
            # the detail blocks below are headed by it.
            $why = Get-FirstFailureReason $txt
            if ($why) { Bad "$($t.Name) - $why" } else { Bad $t.Name }
            $fail += @{ Name = $t.Name; Output = $txt.Trim() }
        }
    }
} finally {
    foreach ($k in @($savedEnv.Keys)) {
        [Environment]::SetEnvironmentVariable($k, $savedEnv[$k], 'Process')
    }
    Remove-Item -LiteralPath $stateDir -Recurse -Force -ErrorAction SilentlyContinue
}

$ErrorActionPreference = $prev

$hudPath = Join-Path $env:JARVIS_BACKEND 'jarvis_hud.py'
Say ""
$ran = $pass + $fail.Count
if ($ran -eq 0) {
    Bad "No test suites were found to run in $PatchDir - nothing has been proven."
    Add-Problem "No test suites ran (none found in $PatchDir), so nothing is proven. Get a fresh copy of the repository (git pull) and run again."
}
if ($fail.Count -gt 0) {
    Bad "$pass passed, $($fail.Count) failed."
    Say ""
    foreach ($f in $fail) {
        Say "===== $($f.Name) =====" Yellow
        # Not the last 25 lines: see Show-SuiteFailure above for what that
        # cost, and why the reason is usually in the MIDDLE of a suite's
        # output rather than the end of it.
        Say (Show-SuiteFailure $f.Output)
    }
    Say "Send the block above back. A failing suite here is a real finding." Cyan
    Say ""
    Say "CI runs these suites too, but only against this repository: about" Cyan
    Say "twenty of them need your jarvis_hud.py, jarvis_gate.py and the other" Cyan
    Say "files that live only on your PC, so CI skips those. Your machine is" Cyan
    Say "the first place they meet the real modules. A failure means the" Cyan
    Say "backend here differs from the one the patches were written against," Cyan
    Say "or that a rebuilt module is wrong - and the second one has happened." Cyan
    Add-Problem "$($fail.Count) test suite(s) FAILED: $(($fail | ForEach-Object { $_.Name }) -join ', '). The output is above."
} elseif ($ran -gt 0) {
    $skippedTotal = $skipped.Count + $skippedVisible.Count
    if ($skippedTotal -eq 0) {
        Ok "$pass suites passed, none skipped."
        if (-not $script:State.Partial) { $script:State.Proven = $true }
    } else {
        Warn "$pass suites passed, but $skippedTotal of them skipped part or all of their checks."
        $names = @($skipped) + @($skippedVisible)
        $why = @()
        if ($skippedVisible.Count -gt 0) {
            $why += "Skipped on purpose, because each one starts a real, VISIBLE browser window: $($skippedVisible -join ', '); set $visibleBrowserEnv=1 to run them"
        }
        if ($skipped.Count -gt 0) {
            if ($skippedVisible.Count -gt 0) {
                $why += "The other skips usually mean a backend file, a Python package or a machine feature the suite needs is not there"
            } else {
                $why += "A skip here usually means a backend file, a Python package or a machine feature the suite needs is not there"
            }
        }
        Add-Note "Patched, but $($skippedTotal) of the $pass suites could not fully run, so this is NOT fully proven: $($names -join ', '). $($why -join '. ')."
    }
}
if ($py) { $script:State.StartLine = "& `"$($py.Exe)`" `"$hudPath`"" }
Finish-Run
