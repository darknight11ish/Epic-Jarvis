#!/usr/bin/env python3
"""Build `backend/jarvis-self-code.json`: a map of Atlas's own code.

    py -3 tools/gen_self_code_map.py
    py -3 tools/gen_self_code_map.py --check       # main's snapshot, not a PR
    py -3 tools/gen_self_code_map.py --coherence   # the check every PR runs
    py -3 tools/gen_self_code_map.py --map-out somewhere/else.json

WHY THIS EXISTS. Asked "what is your own GitHub repository?", the live backend
answered "I don't have a public GitHub repository of my own" - it had no idea
that the code it runs IS this repository. `jarvis_repomap.py` can map a folder
the owner names; `jarvis_self_portrait.py` knows its version and its tools;
`jarvis_feature_catalogue.py` knows what features DO. None of them knows which
module implements which part of Atlas. This generator writes that down, so a
shipped reader (`backend/jarvis_self_code.py`) can answer from it with no model
and no code execution.

THE MAP IS GENERATED, NEVER TYPED. The file it writes is a product of the tree
it is run in: the paths, each key module's own docstring summary, the repo's
VERSION, the commit it was built from and that commit's date, and its newest
twenty commit subjects. `--check` re-derives all of it in memory and compares,
byte for byte, with the committed file - so a module that moved, a docstring
that changed or a subsystem whose files drifted fails loudly instead of leaving
a map that quietly describes last week.

WHICH COMMIT THE MAP NAMES, AND WHY IT IS A MERGE BASE (the owner's ruling Q1,
2026-11-28). It records the commit `git merge-base HEAD origin/main` - the
nearest commit that is already in `main`'s history - with that commit's own
committer date. Every pull request here is squash-merged, so a commit made on a
branch has no parent link from the commit the squash creates and `main` can
never reach it: a map taken at a branch's own tip made
`backend/test_self_code.py`'s strict ancestry check fail on `main` after a
records update (measured at `0de4c6a25`: four checks failed, and two unrelated
open pull requests inherited the red). A merge base is an ancestor by
construction, so the commit the map names survives the squash. On `main` itself
it IS `HEAD`, so a map taken there names the same commit as before. When the
merge base cannot be computed - no `origin/main` remote-tracking ref, a shallow
clone without the common history, no git - it falls back to `HEAD`, exactly what
it recorded before this ruling, and `provenance()` says in its own answer which
rule named the commit.

WHO RUNS WHAT, AND WHY (the owner's ruling Q1, 2026-11-15). The map is a
SNAPSHOT OF `main`, not a file a feature pull request carries. Until this
ruling every feature PR regenerated it, and because the map records every
tracked file - the changelog and decisions fragments every PR owes included -
every PR wrote the same 330 KB file: six pull requests landed one night and the
map forced a full conflict plus a fresh CI round on every one, turning eight
merges into about nine hours. So a feature PR now runs `--coherence` instead:
every tracked file belongs to exactly one subsystem and every key module, suite
and document the table names exists. That needs no map file and regenerates
nothing. `--check` is the MAIN gate: `.github/workflows/self-code-map.yml` runs
it after every merge into `main`, and when the map no longer describes main's
tree it fails and names the one command that re-takes it. The snapshot is then
one small pull request of its own, the same shape as the changelog roll
(`tools/roll_changelog.py`) and the docs size refresh (`tools/gen_docs_map.py`).
A rebuild the map does not need is a conflict everybody pays for; a map nobody
checks is worse. These are the two halves that keep both from happening.

COMPLETENESS IS THE POINT, SO IT IS CHECKED. Every file git would track is
assigned to exactly ONE subsystem by the table below. The generator exits
non-zero, naming every path, when a file belongs to none or to two - so "every
major part of its own code" is a property a machine proves rather than a claim
in a docstring. Generated, binary and vendored files are skipped by an explicit
named list (`EXCLUDED`), and the counts are printed and stored in the map so
nothing is dropped silently. The map file itself is skipped: it is the output.

WHAT IT DELIBERATELY DOES NOT DO: it does not read whole code bodies into the
map (only a module's first docstring sentence), it does not run anything it
maps, it opens no socket, it writes nothing but the map and its published base
twin (the same bytes, in the same run - ruling Q4, 2026-11-08), and it has no
absolute path anywhere in its output. It walks the INDEX - the files a commit would carry
- so a brand-new file has to be staged (`git add`, or `git add -N` to record
only its path) before it is part of the tree the map describes, exactly as a
commit requires. Untracked scratch (a suite's temporary database, an agent's
note) is not walked, because it is not part of the repository. `--check`
therefore refuses when the tree is dirty AND the committed map is clean: then
"the map still matches" would be an answer about a tree nobody committed (see
`_dirty_refusal`).

Standard library only. Runs anywhere git does.
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

#: This repository. The generator lives in it, so its location is never in doubt.
REPO = Path(__file__).resolve().parent.parent

#: Where the map lives in the repository, and the name the reader looks for
#: beside itself on the owner's PC.
MAP_REL = "backend/jarvis-self-code.json"
MAP_NAME = "jarvis-self-code.json"

#: The published base's copy of the same map. Ruling Q4 (2026-11-08): the
#: generator writes BOTH files in one run, so the twin can never fall one byte
#: behind when only the repository copy is regenerated and committed - the slip
#: #1214's audit job caught on 2026-11-09 and that cost a full CI cycle.
TWIN_REL = "jarvis-backend/jarvis-self-code.json"

#: The branch every pull request is squash-merged into, as a remote-tracking
#: ref. The map records the merge base with THIS rather than `HEAD`, because a
#: commit made on a branch is replaced by the squash and `main` can never reach
#: it (the owner's ruling Q1, 2026-11-28; see `provenance`). It is asked for by
#: this exact name, never guessed: `main` and `master` are ordinary branches a
#: local checkout may point anywhere, and only the remote-tracking ref is the
#: history the squash actually lands on.
MAIN_REF = "origin/main"

#: The public repository the map says Atlas's code lives in. This is the one
#: fact the live backend got wrong before the map existed.
OWNER_REPO = "darknight11ish/Epic-Jarvis"

SCHEMA = 1

#: How much of a module's docstring summary is kept. A map line has to stay
#: readable in a chat answer; the full docstring is one file open away.
SUMMARY_MAX = 200

#: How many commit subjects are carried. Enough to say what changed around the
#: deploy that built the map, few enough to read.
RECENT_MAX = 20

#: Files that are NOT assigned to a subsystem, and why. Every pattern here is
#: printed with its count by the generator, and stored in the map, so an
#: excluded file is a written-down decision rather than a silent drop.
#: Order matters: the first pattern that matches wins, and the reason is the
#: one stored.
EXCLUDED = (
    (f"{MAP_REL}", "this map itself - the output of this tool"),
    ("backend/patch-history/*",
     "generated by tools/build_patch_history.py from the patch files it records"),
    ("*.woff2", "binary web fonts, vendored"),
    ("*.woff", "binary web fonts, vendored"),
    ("*.png", "binary image asset"),
    ("*.jpg", "binary image asset"),
    ("*.jpeg", "binary image asset"),
    ("*.ico", "binary icon asset"),
    ("*.icns", "binary icon asset"),
    ("*.webp", "binary image asset"),
    ("*.wav", "binary audio asset"),
    ("*.mp3", "binary audio asset"),
    ("*.mp4", "binary video asset"),
    ("*.onnx", "binary model asset"),
    ("*.jar", "binary Java archive, vendored (the Gradle wrapper)"),
    ("*.apk", "binary Android package, built"),
    ("*.aab", "binary Android package, built"),
    ("*.min.js", "vendored minified JavaScript (three.js)"),
)

#: The modules and paths of one subsystem, as a plain table. `modules` are bare
#: names under backend/ (no directory, no .py); `paths` are repo-relative globs
#: or exact paths. A subsystem's `files` in the map is what these matched, and
#: the generator refuses a file matched twice.
#:
#: `tests` and `docs` are REFERENCES: they say which suites prove this part and
#: which documents describe it. The files themselves are accounted for by the
#: `tests` and `docs` subsystems, so a reference may point at a file another
#: subsystem owns - the same way a map names a road that crosses a county line.
SUBSYSTEMS = (
    {
        "id": "gate",
        "title": "Approvals and the gate",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "Every action that needs permission becomes one approval card, "
                   "decided by the owner on the PC, with a plain reason and no way to "
                   "batch a yes.",
        "modules": (
            "jarvis_approval_policy", "jarvis_asks_first", "jarvis_card_risk", "jarvis_card_summary",
            "jarvis_card_words", "jarvis_claims", "jarvis_verify", "jarvis_owner_check",
            "jarvis_limits", "jarvis_receipts", "jarvis_ledger",
            "jarvis_grants",
            "jarvis_trusted",
        ),
        "paths": (),
        "key_modules": ("jarvis_asks_first", "jarvis_approval_policy",
                        "jarvis_card_words", "jarvis_claims"),
        "tests": ("backend/test_asks_first.py", "backend/test_approval_policy.py",
                  "backend/test_approval_contract.py", "backend/test_card_words.py",
                  "backend/test_gate_risk_rows.py", "backend/test_owner_check.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/APPROVALS-AUDIT-2026-09-26.md",
                 "docs/APPROVAL-GAP-DESIGN.md"),
    },
    {
        "id": "memory",
        "title": "Memory: facts, recall and the learning that feeds them",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "What Atlas remembers about the owner, where each fact came from, "
                   "how it is recalled and how it is forgotten - learned from the "
                   "owner's own words, never from pages or tool output.",
        "modules": (
            "jarvis_intake", "jarvis_auto_learn", "jarvis_memory_fix", "jarvis_entities", "jarvis_past",
            "jarvis_topics", "jarvis_forget_range", "jarvis_learning_switch",
            "jarvis_people_crm", "jarvis_brain_reads", "jarvis_show_where", "jarvis_search_everywhere", "jarvis_unified_search", "jarvis_chat_meaning", "jarvis_setting_preview", "jarvis_routines",
            "jarvis_chat_fullness",
            "jarvis_tidy", "jarvis_smart_memory",
            "jarvis_review_runner", "jarvis_review_steps", "jarvis_review_modes", "jarvis_test_with_me",
            "jarvis_history_import", "jarvis_history_purge", "jarvis_chat_log",
            "jarvis_phone_sync",
            "jarvis_chat_tidy",
            "jarvis_decks", "jarvis_study_record", "import_history",
        ),
        "paths": ("backend/rebuilt/jarvis_memory.py", "backend/rebuilt/jarvis_recall.py"),
        "key_modules": ("jarvis_intake", "jarvis_entities", "jarvis_past",
                        "jarvis_chat_log"),
        "tests": ("backend/test_memory_safety.py", "backend/test_memory_recall.py",
                  "backend/test_memory_entities.py", "backend/test_memory_intake.py",
                  "backend/test_auto_learn.py", "backend/test_manner_card.py", "backend/test_learner_window.py",
                  "backend/test_chat_log.py",
                  "backend/test_decks.py", "backend/test_study_record.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/ADAPTIVE-MEMORY-DESIGN.md",
                 "docs/MEMORY-SCOREBOARD.md"),
    },
    {
        "id": "models",
        "title": "Models, lanes, presets and the cloud",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "Which AI model runs on which graphics card, how a preset or a "
                   "work setup chooses it, and the one honest path to a cloud model "
                   "when the owner asks for it.",
        "modules": (
            "jarvis_model_knowledge", "jarvis_model_lanes",
            "jarvis_model_recommendations", "jarvis_model_resources",
            "jarvis_model_disk",
            "jarvis_presets", "jarvis_download_retry", "jarvis_ollama_update", "jarvis_reversible_ui", "jarvis_second_card",
            "jarvis_big_model", "jarvis_big_coder", "jarvis_bench", "jarvis_bakeoff",
            "jarvis_model_recommender", "jarvis_preset_advisor", "jarvis_model_pick",
            "jarvis_welcome",
            "jarvis_swap_warm",
            "jarvis_speed", "jarvis_energy", "jarvis_hardware", "jarvis_profiles",
            "jarvis_ollama_contract", "jarvis_work", "jarvis_auto_router",
            "jarvis_thinking", "jarvis_hf_inspect", "jarvis_tripwire",
            "jarvis_model_lab",
            "jarvis_optin_models", "jarvis_chatbot", "jarvis_chatbot_api",
            "jarvis_chatbot_chatgpt", "jarvis_chatbot_claude",
            "jarvis_chatbot_compare", "jarvis_chatbot_copilot",
            "jarvis_chatbot_deepseek", "jarvis_chatbot_gemini",
            "jarvis_chatbot_grok", "jarvis_chatbot_lechat",
            "jarvis_chatbot_limits", "jarvis_chatbot_local",
            "jarvis_chatbot_metaai", "jarvis_chatbot_perplexity",
            "jarvis_chatbot_ask", "jarvis_chatbot_chatgpt_plan",
            "jarvis_chatbot_taught", "jarvis_chatbot_terms",
            "jarvis_chatbot_routes", "jarvis_chatbot_web",
            # The hybrid/cloud settings from chat (2026-11-18): the chosen
            # service, the standing switch and the monthly cap, read from this
            # PC's own three files and changed through the doors above.
            "jarvis_cloud_settings",
            # Cloud answers kept as lessons (2026-12-08): off by default.
            "jarvis_cloud_lessons",
            # Cloud review for complex changes (2026-12-18): one bounded,
            # per-review carded review; findings only, local applies edits.
            "jarvis_cloud_review",
        ),
        "paths": ("backend/rebuilt/jarvis_compute.py",
                  "backend/jarvis-primary.Modelfile"),
        "key_modules": ("jarvis_model_lanes", "jarvis_presets", "jarvis_second_card",
                        "jarvis_bench"),
        "tests": ("backend/test_model_lanes.py", "backend/test_presets.py",
                  "backend/test_second_card.py", "backend/test_bench.py",
                  "backend/test_hardware.py", "backend/test_chatbot_api.py",
                  "backend/test_cloud_honesty.py",
                  "backend/test_model_recommendations.py", "backend/test_preset_advisor.py",
                  "backend/test_model_resources.py",
                  "backend/test_model_lab.py",
                  "backend/test_cloud_settings_chat.py",
                  "backend/test_cloud_review.py"),
        "docs": ("docs/MODEL-TOPOLOGY.md", "docs/HARDWARE-PROFILES.md",
                 "docs/SECOND-CARD.md", "docs/BIG-MODEL.md"),
    },
    {
        "id": "quick",
        "title": "The quick matcher: answers with no model",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "The one grammar that recognises a sentence as a command or a "
                   "question and answers it on this PC in a second, with the model "
                   "asleep - timers, reminders, settings and the small honest answers.",
        "modules": (
            "jarvis_quick", "jarvis_sayable", "jarvis_make_your_own", "jarvis_reach",
            "jarvis_settings_registry", "jarvis_menus", "jarvis_own_screen", "jarvis_notification_styles",
            "jarvis_notify_prefs", "jarvis_surface", "jarvis_widgets", "jarvis_visuals",
            "jarvis_quotes", "jarvis_setup", "jarvis_ui_layout", "jarvis_modes",
            "jarvis_standing_rules", "jarvis_rules",
            "jarvis_habit_offers",
            "jarvis_first_use",
            "jarvis_big_ask",
            "jarvis_ai_news",
            "jarvis_learned_week",
        ),
        "paths": ("backend/quotes_corpus.json",),
        "key_modules": ("jarvis_quick", "jarvis_settings_registry", "jarvis_sayable",
                        "jarvis_quotes"),
        "tests": ("backend/test_quick_wins.py", "backend/test_sayable.py",
                  "backend/test_reach.py", "backend/test_settings_registry.py",
                  "backend/test_quotes.py", "backend/test_widgets.py", "backend/test_visuals.py",
                  "backend/test_ui_layout.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/JARVIS-API.md"),
    },
    {
        "id": "agent",
        "title": "The agent and the turn loop",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "One conversation turn end to end: what the model is told, which "
                   "tools it may call, how the answer is worded, and what a long "
                   "conversation keeps.",
        "modules": (
            "jarvis_agent", "jarvis_compaction", "jarvis_structured",
            "jarvis_tool_schema", "jarvis_tool_profiles", "jarvis_arbiter",
            "jarvis_prompt_coach", "jarvis_manner", "jarvis_antislop",
            "jarvis_answer_style", "jarvis_coaching", "jarvis_about_card", "jarvis_self_check", "jarvis_cloud_check", "jarvis_cloud_kinds", "jarvis_job_check", "jarvis_repo_rating",
            "jarvis_capability_card",
            "jarvis_tool_router", "jarvis_vault_tools",
            "jarvis_personality_creator", "jarvis_plan", "jarvis_task_control",
            "jarvis_task_lease", "jarvis_jobs", "jarvis_tasks", "jarvis_stop_all",
            "jarvis_backoff", "jarvis_offers", "jarvis_decision_lab",
        ),
        "paths": ("backend/rebuilt/jarvis_router.py",
                  "backend/rebuilt/jarvis_initiative.py"),
        "key_modules": ("jarvis_agent", "jarvis_compaction", "jarvis_manner",
                        "jarvis_structured"),
        "tests": ("backend/test_agent.py", "backend/test_safety_journey.py", "backend/test_text_tool_calls.py", "backend/test_capability_card.py",
                  "backend/test_tool_router.py",
                  "backend/test_compaction.py",
                  "backend/test_structured.py", "backend/test_tool_schema.py",
                  "backend/test_manner.py", "backend/test_jobs.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/JARVIS-API.md"),
    },
    {
        "id": "tools",
        "title": "The tools Atlas can run on the PC",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "The hands: opening programs, clicking and typing in other "
                   "windows, reading the screen, media keys, the sandbox, Home "
                   "Assistant and customer support - each behind the same gate.",
        "modules": (
            "jarvis_ui_control", "jarvis_app_control", "jarvis_app_workspace",
            "jarvis_apps", "jarvis_open", "jarvis_default_apps", "jarvis_front", "jarvis_screen",
            "jarvis_screen_win", "jarvis_screen_attach", "jarvis_screen_picture",
            "jarvis_clipboard", "jarvis_sandbox_exec", "jarvis_media", "jarvis_play_queue",
            "jarvis_pc_facts", "jarvis_pc_help", "jarvis_docker", "jarvis_code_box", "jarvis_fix_loop",
            "jarvis_task_limits",
            "jarvis_home",
            "jarvis_support", "jarvis_support_widget", "jarvis_tool_updates",
            "jarvis_repomap", "jarvis_handoff", "jarvis_handoff_front",
            "jarvis_handoff_mode", "jarvis_rea", "jarvis_form_review", "jarvis_web_tasks",
            "jarvis_companion", "jarvis_obfuscation", "jarvis_hands_off",
        ),
        "paths": (),
        "key_modules": ("jarvis_ui_control", "jarvis_screen", "jarvis_open",
                        "jarvis_repomap"),
        "tests": ("backend/test_ui_control.py", "backend/test_screen_turn.py",
                  "backend/test_app_control.py", "backend/test_sandbox_exec.py",
                  "backend/test_pc_facts.py", "backend/test_repomap.py",
                  "backend/test_companion.py", "backend/test_obfuscation.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/JARVIS-API.md"),
    },
    {
        "id": "notes",
        "title": "Notes, the vault and the wiki",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "The owner's own written material: searching and editing notes, "
                   "the Obsidian vault, the wiki built from his documents, and the "
                   "places things were put.",
        "modules": (
            "jarvis_notes", "jarvis_notes_edit", "jarvis_note_capture",
            "jarvis_wiki", "jarvis_notion_obsidian", "jarvis_vault_organizer",
            "jarvis_call_notes", "jarvis_tag_suggest", "jarvis_places",
            "jarvis_vault_graph", "jarvis_vault_find", "jarvis_note_tasks",
        ),
        "paths": ("obsidian-plugin/*",),
        "key_modules": ("jarvis_notes", "jarvis_notes_edit", "jarvis_wiki",
                        "jarvis_places"),
        "tests": ("backend/test_notes.py", "backend/test_notes_edit.py",
                  "backend/test_wiki.py", "backend/test_obsidian_notes.py",
                  "backend/test_places.py", "backend/test_vault_graph.py", "backend/test_vault_find.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/JARVIS-API.md"),
    },
    {
        "id": "files",
        "title": "Files, documents and storage",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "Finding and reading the owner's files and documents, reading one "
                   "code file inside a folder he listed, bringing one "
                   "in from the phone, sending one out, and keeping a backup of what "
                   "Atlas changes.",
        "modules": (
            "jarvis_documents", "jarvis_project_read", "jarvis_send_copy", "jarvis_story_desk", "jarvis_story_people", "jarvis_story_cover", "jarvis_story_publish", "jarvis_story_book", "jarvis_view_copy", "jarvis_my_lists", "jarvis_story_typing", "jarvis_send_file", "jarvis_upload",
            "jarvis_attached_file", "jarvis_file_guardian", "jarvis_backup", "jarvis_backup_auto",
            "jarvis_defender",
            "jarvis_storage", "jarvis_storage_health", "jarvis_data_health",
        ),
        "paths": (),
        "key_modules": ("jarvis_documents", "jarvis_upload", "jarvis_file_guardian",
                        "jarvis_backup"),
        "tests": ("backend/test_documents.py", "backend/test_upload.py",
                  "backend/test_file_guardian.py", "backend/test_backup.py",
                  "backend/test_documents_honesty.py", "backend/test_project_read.py",
                  "backend/test_story_desk.py", "backend/test_view_copy.py", "backend/test_my_lists.py", "backend/test_story_people.py",
                  "backend/test_story_cover.py",
                  "backend/test_story_checkin.py",
                  "backend/test_story_publish.py",
                  "backend/test_story_typing.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/JARVIS-API.md"),
    },
    {
        "id": "calendar",
        "title": "Calendar, accounts and the GitHub connection",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "The calendar Atlas owns and the real one it may read, plus the "
                   "accounts it can connect to and the one GitHub integration with its "
                   "four small actions.",
        "modules": (
            "jarvis_calendar", "jarvis_google_calendar", "jarvis_google_tasks",
            "jarvis_local_calendar", "jarvis_spotted",
            "jarvis_accounts", "jarvis_connect_account",
            "jarvis_connect_account_wiring", "jarvis_github", "jarvis_pr_worker", "jarvis_pr_queue",
            # The two read-only pre-push gates (2026-11-10, wave 16E): the
            # review packet and the repository record check. They sit in this
            # subsystem because they are the local half of the same GitHub work
            # the owner does here - they read a checkout on this PC, never the
            # network, and write nothing.
            "jarvis_review",
            # "Review this conversation" (2026-12-21): its report goes out as a
            # pull request, so it sits with the GitHub work; reviews/ holds
            # the reports those pull requests add.
            "jarvis_conversation_review",
            # The records chore in plain code (2026-12-27): one card, one pull
            # request with the tidied records.
            "jarvis_upkeep",
        ),
        "paths": ("reviews/*",),
        "key_modules": ("jarvis_calendar", "jarvis_local_calendar", "jarvis_github",
                        "jarvis_review", "jarvis_connect_account"),
        "tests": ("backend/test_calendar.py", "backend/test_local_calendar.py",
                  "backend/test_calendar_preference.py",
                  "backend/test_calendar_reminders.py",
                  "backend/test_calendar_ics.py",
                  "backend/test_google_calendar.py", "backend/test_google_tasks.py",
                  "backend/test_github_tools.py",
                  "backend/test_github_review.py", "backend/test_github_record.py",
                  "backend/test_connect_account.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/ACCOUNT-KEYS-DESIGN.md",
                 "docs/JARVIS-API.md"),
    },
    {
        "id": "email",
        "title": "Email and the inbox",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "Reading the owner's inbox, drafting and sending one email, and "
                   "tidying it up - each a separate ask, with the masking of codes and "
                   "sign-in links in front of the model.",
        "modules": (
            "jarvis_email", "jarvis_email_draft", "jarvis_email_send",
            "jarvis_outbox", "jarvis_inbox_tidy",
        ),
        "paths": (),
        "key_modules": ("jarvis_email", "jarvis_email_draft", "jarvis_email_send",
                        "jarvis_outbox"),
        "tests": ("backend/test_email.py", "backend/test_email_draft.py",
                  "backend/test_email_send.py", "backend/test_inbox_tidy.py",
                  "backend/test_outbox.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/JARVIS-API.md"),
    },
    {
        "id": "plugins",
        "title": "Packs, plugins, skills and MCP",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "The drop-in folders that add a feature without a patch: packs, "
                   "plugins, skills and outside tools over MCP, each scanned before it "
                   "is installed.",
        "modules": (
            "jarvis_packs", "jarvis_plugins", "jarvis_private_addons", "jarvis_skill_discovery",
            "jarvis_skill_hub", "jarvis_skill_menu", "jarvis_mcp",
            "jarvis_skill_import", "jarvis_addon_check",
        ),
        "paths": ("plugins/*", "skills/*"),
        "key_modules": ("jarvis_plugins", "jarvis_packs", "jarvis_mcp",
                        "jarvis_skill_hub"),
        "tests": ("backend/test_plugins_honesty.py", "backend/test_packs.py",
                  "backend/test_mcp.py", "backend/test_skill_hub.py",
                  "backend/test_vetted_skills.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/JARVIS-API.md", "docs/JARVIS-API.md"),
    },
    {
        "id": "schedule",
        "title": "Reminders, the scheduler, goals and projects",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "The one scheduler every timed thing uses - reminders, alarms, "
                   "briefings, watchers - plus goals, projects, habits and the Today "
                   "cards that show them.",
        "modules": (
            "jarvis_schedule", "jarvis_schedule_upcoming", "jarvis_goals",
            "jarvis_projects", "jarvis_habits", "jarvis_day_counters", "jarvis_trackers",
            "jarvis_tellme", "jarvis_watch", "jarvis_watch_ci",
            "jarvis_watch_notify", "jarvis_watch_policy", "jarvis_focus",
            "jarvis_today", "jarvis_standby_schedule", "jarvis_next_time",
            "jarvis_briefing", "jarvis_power_switch", "jarvis_wifi",
            "jarvis_offline",
            "jarvis_referee", "jarvis_ai_jobs", "jarvis_scheduled_modes", "jarvis_bedtime", "jarvis_preapproval",
            "jarvis_texts",
        ),
        "paths": ("backend/rebuilt/jarvis_power.py",
                  "backend/rebuilt/jarvis_sleep.py"),
        "key_modules": ("jarvis_schedule", "jarvis_goals", "jarvis_projects",
                        "jarvis_today"),
        "tests": ("backend/test_schedule.py", "backend/test_schedule_upcoming.py",
                  "backend/test_goals.py",
                  "backend/test_projects.py", "backend/test_briefing.py",
                  "backend/test_today.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/JARVIS-API.md",
                 "docs/JARVIS-API.md"),
    },
    {
        "id": "phone",
        "title": "The Android app and the phone bridge",
        "group": "runtime",
        "areas": ("android", "backend"),
        "purpose": "The phone: the Jetpack Compose app the owner carries, the pairing "
                   "and device keys, the bridge that reaches it over Tailscale or "
                   "NordVPN Meshnet, and the older app kept for reference.",
        "modules": (
            "jarvis_android_control", "jarvis_android_builder", "jarvis_phone_apps",
            "jarvis_phone_notifications", "jarvis_devices", "jarvis_match", "jarvis_find_phone",
            "jarvis_close_apps",
            "jarvis_token_store", "jarvis_browser",
        ),
        "paths": ("jarvis-client/*", "jarvis-android/*", "server/*",
                  "backend/jarvis-android-gradlew.bat"),
        "key_modules": ("jarvis_android_control", "jarvis_devices",
                        "jarvis_phone_notifications", "jarvis_find_phone"),
        "tests": ("backend/test_android_control.py", "backend/test_devices.py", "backend/test_idle_ping.py",
                  "backend/test_find_phone.py", "backend/test_phone_app_allowlist.py",
                  "backend/test_close_apps.py",
                  "backend/test_token_store.py", "backend/test_browser.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/JARVIS-API.md",
                 "docs/ANDROID-TOUR-2026-10-09.md"),
    },
    {
        "id": "desktop",
        "title": "The Tauri desktop shell and the HUD page",
        "group": "runtime",
        "areas": ("desktop", "backend"),
        "purpose": "The window on this PC: the Rust shell that holds the token and "
                   "talks to the backend, the HUD page - cards, Brain, History and "
                   "the animal faces - it shows, and the phone's road to asking for "
                   "the same update that shell installs.",
        "modules": ("jarvis_update", "jarvis_animal", "jarvis_face_extras", "jarvis_face_ask", "jarvis_chat_react", "jarvis_emoji", "jarvis_sky",
                    "jarvis_sky_places"),
        "paths": ("jarvis-desktop/*", "backend/static/*", "backend/jarvis_hud.html",
                  "tokens/*"),
        "key_modules": ("jarvis_update", "jarvis_animal", "jarvis_face_extras", "jarvis_sky"),
        "tests": ("backend/test_phone_authorized_update.py", "backend/test_hud_static.py",
                  "backend/test_animal.py", "backend/test_sky.py",
                  "backend/test_appearance.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/APPEARANCE-API.md"),
    },
    {
        "id": "self",
        "title": "Self-knowledge and awareness",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "What Atlas can say about itself from a measured value rather than "
                   "a guess: its version, stores, tools, hardware, and the map of its "
                   "own code this file's neighbour reads.",
        "modules": (
            "jarvis_self_portrait", "jarvis_self_improve", "jarvis_creator",
            "jarvis_identity", "jarvis_confidence", "jarvis_feedback", "jarvis_corrections", "jarvis_playbook", "jarvis_learn_mistakes", "jarvis_tutor", "jarvis_tutor_prefs", "jarvis_job_hunt", "jarvis_job_shortlist", "jarvis_job_read", "jarvis_job_files", "jarvis_phone_updates", "jarvis_deep_research", "jarvis_helpers", "jarvis_overnight", "jarvis_answer_buttons", "jarvis_outside_log", "jarvis_voice_fixes", "jarvis_model_compare", "jarvis_model_quiz", "jarvis_model_talk", "jarvis_model_test", "jarvis_messaging", "jarvis_office", "jarvis_transcripts", "jarvis_trash", "jarvis_sealed_db", "jarvis_lock_card", "jarvis_promise", "jarvis_loose_ends", "jarvis_catch_up", "selftest", "jarvis_self_code", "jarvis_photo_search", "jarvis_file_cleaner", "jarvis_screenshot_words", "jarvis_screenshot_lock", "jarvis_chat_notes", "jarvis_mail_notes", "jarvis_audio_episode", "jarvis_wake_pc", "jarvis_private_link", "jarvis_payments", "jarvis_prep_facts", "jarvis_screen_history", "jarvis_checkin_list", "jarvis_reading_log",
            "jarvis_job_prefill",
            "jarvis_recent_changes", "jarvis_changelog", "jarvis_atlas_facts", "jarvis_homework",
            "jarvis_self_catalogue", "jarvis_self_catalogue_data", "jarvis_ability_check",
            "jarvis_roadmap",
        ),
        "paths": ("VERSION",),
        "key_modules": ("jarvis_self_portrait", "jarvis_self_code",
                        "jarvis_identity", "jarvis_self_improve",
                        "jarvis_recent_changes"),
        "tests": ("backend/test_self_portrait.py", "backend/test_chat_find_by_day.py", "backend/test_token_report.py", "backend/test_self_facts.py",
                  "backend/test_self_knowledge.py", "backend/test_identity.py",
                  "backend/test_self_knowledge_honesty.py",
                  "backend/test_atlas_facts.py",
                  "backend/test_changelog.py",
                  "backend/test_creator_mode.py",
                  "backend/test_homework_loop.py"),
        "docs": ("docs/SELF-AWARENESS.md", "docs/ARCHITECTURE.md",
                 "docs/SELF-CODE-MAP.md"),
    },
    {
        "id": "features",
        "title": "The feature catalogue and the guide",
        "group": "runtime",
        "areas": ("backend", "docs"),
        "purpose": "The one list of what Atlas can do, what each feature asks before "
                   "it acts, where its switch is, and the tutorial that teaches it.",
        "modules": ("jarvis_feature_catalogue", "jarvis_feature_guide",
                    "jarvis_tutorials"),
        "paths": ("features/*",),
        "key_modules": ("jarvis_feature_catalogue", "jarvis_feature_guide",
                        "jarvis_tutorials"),
        "tests": ("backend/test_feature_guide.py", "backend/test_feature_list.py",
                  "backend/test_capability_answers.py", "backend/test_tutorials.py"),
        "docs": ("docs/FEATURES-LIST-DESIGN.md", "docs/TUTORIALS-DESIGN.md",
                 "docs/JARVIS-API.md"),
    },
    {
        "id": "voice",
        "title": "Voice: speech, the wake word and the voices",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "Hearing the owner, checking it is him, speaking back in a voice he "
                   "chose, the wake word, and the Live conversation - all on this PC.",
        "modules": (
            "jarvis_speech", "jarvis_voices", "jarvis_voice_enroll",
            "jarvis_voice_flow", "jarvis_polish", "jarvis_voice_training", "jarvis_voice_ui",
            "jarvis_voicebank", "jarvis_voiceprint", "jarvis_voicestudio",
            "jarvis_wakeword", "jarvis_wakebank",
            "jarvis_mouth", "jarvis_kokoro", "jarvis_f5_worker", "jarvis_barge_in",
            "jarvis_turn", "jarvis_live", "jarvis_live_turn", "jarvis_live_errands",
            "jarvis_live_cloud", "jarvis_live_gemini", "jarvis_live_speak_up", "jarvis_live_cloud_tools",
            "jarvis_live_stream", "jarvis_live_photo_test", "jarvis_handsfree",
            "jarvis_stopword",
            # The automatic read-aloud switch (Wave-9, 2026-11-07): the PC/phone
            # setting the HUD/quickbar obey, with one GET/POST route.
            "jarvis_read_aloud",
            # What the mic button does while Atlas is busy (2026-12-21).
            "jarvis_mic_press",
        ),
        "paths": ("backend/rebuilt/jarvis_voice.py",),
        "key_modules": ("jarvis_speech", "jarvis_wakeword", "jarvis_live",
                        "jarvis_voices"),
        "tests": ("backend/test_speech.py", "backend/test_wakeword.py",
                  "backend/test_live.py", "backend/test_live_untrained.py", "backend/test_voice_flow.py", "backend/test_voice_stats.py", "backend/test_polish.py",
                  "backend/test_tidy.py",
                  "backend/test_voices.py", "backend/test_read_aloud.py",
                  "backend/test_mic_press.py"),
        "docs": ("docs/DESIGN-VOICE-BARGE-IN.md", "docs/VOICESTUDIO.md", "docs/ARCHITECTURE.md"),
    },
    {
        "id": "security",
        "title": "Secrets, privacy and protection",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "The guards in front of the owner's private material: masking and "
                   "scrubbing secrets, spotting an injected instruction, the vault, the "
                   "protected folders, the private-chat gate, and the one egress gate "
                   "that decides whether a request may leave this PC at all.",
        "modules": (
            "jarvis_egress_gate", "jarvis_scrub", "jarvis_sensitive", "jarvis_injection",
            "jarvis_content_risk", "jarvis_secrets", "jarvis_secret_rules",
            "jarvis_secret_handoff", "jarvis_secret_handoff_wiring", "jarvis_vault",
            "jarvis_protection", "jarvis_private_chat", "jarvis_private_view",
            "jarvis_source_independence", "jarvis_mail_mask", "jarvis_paste_guard",
            "jarvis_picture",
            # The personal data removal tool (2026-11-26, PR 1 of 3): the mode
            # dial, the tracker, the masked profile reader, the official-portal
            # checklist and the self-explainer. It belongs here because its one
            # non-negotiable is the same one this subsystem keeps - the owner's
            # own details never leave this PC unless he says so, on a card.
            "jarvis_privacy_removal",
        ),
        "paths": ("backend/privacy_broker_registry.json",),
        "key_modules": ("jarvis_egress_gate", "jarvis_scrub", "jarvis_injection",
                        "jarvis_vault", "jarvis_private_chat"),
        "tests": ("backend/test_chatbot_api.py", "backend/test_scrub.py",
                  "backend/test_injection_table.py",
                  "backend/test_money_moved.py",
                  "backend/test_vault.py", "backend/test_private_chat.py",
                  "backend/test_secrets.py",
                  "backend/test_privacy_removal.py",
                  "backend/test_privacy_answer_honestly.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/AT-REST-2026-10-18.md",
                 "docs/SECURITY-PRIVACY-DEPS-AUDIT-2026-09-27.md"),
    },
    {
        "id": "media",
        "title": "Pictures and the owner's own media",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "Pictures the owner asks for and attaches, reading the words in "
                   "them, turning pictures into ONE PDF or into another format, and "
                   "searching the recordings and videos on this PC - all locally.",
        "modules": (
            "jarvis_pictures", "jarvis_picture_card", "jarvis_chat_picture", "jarvis_picture_look",
            "jarvis_photo_remind", "jarvis_ocr", "jarvis_media_index",
            "jarvis_media_read", "jarvis_obscura", "jarvis_image_convert",
        ),
        "paths": (),
        "key_modules": ("jarvis_pictures", "jarvis_ocr", "jarvis_media_index"),
        "tests": ("backend/test_pictures.py", "backend/test_ocr_words.py",
                  "backend/test_media_index.py", "backend/test_media_read.py",
                  "backend/test_image_convert.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/JARVIS-API.md"),
    },
    {
        "id": "research",
        "title": "The web: reading, searching and research",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "Going and looking something up - one page, one video, a web "
                   "search, a price, a product check - and saying where the answer "
                   "came from.",
        "modules": (
            "jarvis_browser_control", "jarvis_browser_engine", "jarvis_adblock", "jarvis_readpage", "jarvis_shared_chat",
            "jarvis_readpages", "jarvis_webarchive", "jarvis_youtube", "jarvis_watch_along", "jarvis_research", "jarvis_sources",
            "jarvis_pulse_sources", "jarvis_product_read", "jarvis_product_capture",
            "jarvis_product_research", "jarvis_product_check", "jarvis_news",
            "jarvis_forecast", "jarvis_parking", "jarvis_price_radar",
            "jarvis_price_sources", "jarvis_price_watch", "jarvis_search",
            "jarvis_app_finder",
        ),
        "paths": (),
        "key_modules": ("jarvis_readpage", "jarvis_search", "jarvis_research",
                        "jarvis_price_radar"),
        "tests": ("backend/test_readpage.py", "backend/test_readpages.py",
                  "backend/test_webarchive.py",
                  "backend/test_web_search.py",
                  "backend/test_research.py", "backend/test_price_radar.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/DESIGN-PRODUCT-RESEARCH.md",
                 "docs/JARVIS-API.md"),
    },
    {
        "id": "wellbeing",
        "title": "Wellbeing, money and the quiz",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "The owner's own life numbers and words: mood, the medical record, "
                   "spending and the retirement what-if, the crisis line, the activity "
                   "chart and the quiz he asked for.",
        "modules": (
            "jarvis_wellbeing", "jarvis_mood", "jarvis_medical_advocate",
            "jarvis_timeline", "jarvis_spending", "jarvis_money_parse", "jarvis_retirement",
            "jarvis_subscriptions", "jarvis_post_drafts",
            "jarvis_progress", "jarvis_quiz", "jarvis_quiz_cloud",
            "jarvis_study_notes", "jarvis_quiz_tool", "jarvis_workout",
        ),
        "paths": (),
        "key_modules": ("jarvis_wellbeing", "jarvis_mood", "jarvis_spending",
                        "jarvis_quiz"),
        "tests": ("backend/test_wellbeing.py", "backend/test_crisis_cases.py",
                  "backend/test_mood.py",
                  "backend/test_spending.py", "backend/test_quiz.py",
                  "backend/test_study_notes.py", "backend/test_quiz_tool.py",
                  "backend/test_study_notes_flow.py", "backend/test_workout.py",
                  "backend/test_subscriptions.py", "backend/test_post_drafts.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/JARVIS-API.md",
                 "docs/JARVIS-API.md"),
    },
    {
        "id": "core",
        "title": "The plumbing every module shares",
        "group": "runtime",
        "areas": ("backend",),
        "purpose": "The small shared pieces: a sqlite connection that closes, the "
                   "tables this program owns, a loopback-only HTTP opener and the "
                   "environment a child program inherits.",
        "modules": (
            "jarvis_sqlite", "jarvis_owned_tables", "jarvis_local_http",
            "jarvis_child_env", "jarvis_safe_file",
        ),
        "paths": ("backend/rebuilt/jarvis_events.py",
                  "backend/rebuilt/jarvis_framework.py",
                  "backend/rebuilt/jarvis-framework.toml"),
        "key_modules": ("jarvis_sqlite", "jarvis_owned_tables", "jarvis_local_http",
                        "jarvis_child_env"),
        "tests": ("backend/test_sqlite_close_guard.py", "backend/test_local_http.py",
                  "backend/test_local_calls_no_proxy.py", "backend/test_events_pump.py", "backend/test_rebuilt.py",
                  "backend/test_safe_file.py"),
        "docs": ("docs/ARCHITECTURE.md", "backend/README.md"),
    },
    {
        "id": "tests",
        "title": "The tests and their fixtures",
        "group": "repo",
        "areas": ("backend",),
        "purpose": "Every suite that proves a part above works, the fixtures and "
                   "recorded cases they compare against, and the runner that decides "
                   "what can run on a machine that is not the owner's.",
        "modules": (
            "_apply_toml_tiers", "_base", "_config_diff", "_fake_imap",
            "_fake_obscura", "_gitapply", "_ollama_wire", "_skeleton", "_stack",
            "_voice_test", "_where", "eval_learner", "eval_memory",
            "eval_quiz_grader", "eval_tidy", "eval_topics", "fake_mcp_server",
            "grade-peers", "run_phrase_tests", "run_suites",
        ),
        "paths": ("backend/test_*.py", "backend/test_*.json",
                  "backend/test_rows_manifest.txt",
                  "backend/offers-ordinary-sentences.txt",
                  "backend/fixtures/*", "backend/tests/*",
                  "backend/test_files/*", "backend/sensitive_cases/*",
                  "backend/topic_cases/*", "backend/eval/*",
                  "backend/*_cases.json", "backend/*golden*.json",
                  "backend/agentdojo_injections.json", "backend/peer-stats.json",
                  "backend/decks_fsrs_golden.json",
                  "backend/notes-edit-cases.json",
                  "backend/catalogue_phrasing_cases.json",
                  "backend/quiz_grader_cases.json", "backend/atlas_facts_record.json", "backend/patch-stamps.json",
                  "contract/*"),
        "key_modules": ("_where", "run_suites", "_stack", "_gitapply"),
        "tests": ("backend/test_suite_report.py", "backend/test_base_matches_repo.py",
                  "backend/test_claims.py", "backend/test_vacuous_checks.py"),
        "docs": ("docs/ARCHITECTURE.md", "docs/AUDIT-2026-10-11-CHECKS-THAT-PROVE-NOTHING.md"),
    },
    {
        "id": "docs",
        "title": "The documentation and the records",
        "group": "repo",
        "areas": ("docs",),
        "purpose": "Everything written down for a person: the architecture, the API, "
                   "the dozens of audits and handoffs, the dated decisions and the "
                   "per-pull-request changelog fragments.",
        "modules": (),
        "paths": ("docs/*", "field-test-archive/*", "changelog.d/*",
                  "decisions.d/*", "README.md",
                  "CLAUDE.md", "CHANGELOG.md",
                  "HANDOFF-SETTINGS-AND-INSTALLER.md",
                  "JARVIS-SELF-IMPROVEMENT-DESIGN-FOR-REVIEW.md", "LICENSE",
                  "THIRD-PARTY-NOTICES.txt"),
        "key_modules": (),
        "tests": ("backend/test_docs_map_generator.py",
                  "backend/test_records_encoding.py",
                  "backend/test_roll_changelog.py",
                  "backend/test_roll_decisions.py"),
        "docs": ("docs/README.md", "docs/ARCHITECTURE.md", "docs/DECISIONS.md"),
    },
    {
        "id": "deploy",
        "title": "CI, the deploy and the patch stack",
        "group": "repo",
        "areas": ("ci", "tools"),
        "purpose": "How a change reaches the owner's PC: the one-command patch stack, "
                   "the generators and checkers, the GitHub Actions workflows, the "
                   "containers, and the base those build from.",
        "modules": (),
        "paths": ("tools/*", "scripts/*", ".github/*", "docker/*", "keystore/*",
                  "backend/*.patch", "backend/rebuilt-patches/*",
                  "backend/new-install/*",
                  "backend/README.md", "backend/requirements.txt",
                  "backend/requirements.lock", "backend/pyrightconfig.json",
                  "backend/.gitignore", ".gitignore", ".gitattributes",
                  "sitecustomize.py", ".claude/*"),
        "key_modules": ("tools/gen_self_code_map.py",
                        "tools/gen_base_from_backend.py"),
        "tests": ("backend/test_base_regeneration.py",
                  "backend/test_patch_wellformed.py",
                  "backend/test_setup_script.py",
                  "backend/test_install_atlas.py"),
        "docs": ("docs/ARCHITECTURE.md", "backend/README.md",
                 "docs/DEPLOY.md"),
    },
    {
        "id": "videos",
        "title": "The launch videos",
        "group": "repo",
        "areas": ("docs",),
        "purpose": "Each numbered launch video with its poster, plan, brief and share "
                   "copy - never replaced, every version kept.",
        "modules": (),
        "paths": ("videos/*",),
        "key_modules": (),
        "tests": ("backend/test_no_videos_in_the_tree.py",),
        "docs": ("videos/README.md", "README.md"),
    },
    {
        "id": "base",
        "title": "The published base",
        "group": "repo",
        "areas": ("base",),
        "purpose": "The complete, runnable copy of the backend a stranger clones: every "
                   "module here is the twin of a file in backend/, kept byte-identical "
                   "by the base tests.",
        "modules": (),
        "paths": ("jarvis-backend/*",),
        "key_modules": ("jarvis-backend/jarvis_self_code.py",
                        "jarvis-backend/jarvis_quick.py",
                        "jarvis-backend/jarvis_agent.py"),
        "tests": ("backend/test_base_matches_repo.py",
                  "backend/test_base_regeneration.py"),
        "docs": ("jarvis-backend/README.md", "docs/ARCHITECTURE.md"),
    },
)

#: The order the pieces fit in, for "how are you built". Each part names the
#: paths it owns so the answer can point at real code rather than an arrow plot.
ARCHITECTURE = (
    {
        "id": "pc",
        "title": "The backend on this PC",
        "sentence": "A Python program on the owner's Windows PC serves the page and "
                    "the apps at 127.0.0.1, and every feature is one module loaded "
                    "by that program.",
        "paths": ("backend/*", "jarvis-backend/*"),
    },
    {
        "id": "models",
        "title": "The models in Ollama",
        "sentence": "The AI models run in Ollama on this PC's two graphics cards; the "
                    "backend reaches them over loopback and nothing private leaves the "
                    "machine.",
        "paths": ("backend/jarvis_model_lanes.py", "backend/jarvis_hardware.py",
                  "backend/jarvis_second_card.py", "backend/jarvis_bench.py"),
    },
    {
        "id": "desktop",
        "title": "The Tauri desktop shell",
        "sentence": "A Rust window around the HUD page shows the face, the cards and "
                    "the Brain, and holds the pairing token out of the page's reach.",
        "paths": ("jarvis-desktop/*", "backend/jarvis_hud.html",
                  "backend/static/*"),
    },
    {
        "id": "phone",
        "title": "The Android client",
        "sentence": "A Jetpack Compose app on the owner's phone talks to the same "
                    "backend over Tailscale or NordVPN Meshnet, two private "
                    "device-to-device networks, never a public tunnel.",
        "paths": ("jarvis-client/*", "jarvis-android/*", "server/*"),
    },
    {
        "id": "github",
        "title": "The public repository and its pipeline",
        "sentence": "The code is the public GitHub repository "
                    "darknight11ish/Epic-Jarvis; a change becomes a pull request, "
                    "GitHub Actions runs the checks, and the patch stack installs the "
                    "merged tree on the PC.",
        "paths": (".github/*", "tools/*", "scripts/*"),
    },
)

#: The major directories, one plain line each. Generated from the walk below so a
#: new top-level folder cannot quietly go unmentioned, with these lines used
#: where a directory earns more than its name.
TOP_LEVEL = {
    "backend": "the Python modules, patches and tests this repository installs on the PC",
    "jarvis-backend": "the published base: a complete runnable copy of the backend",
    "jarvis-desktop": "the Tauri 2 desktop shell (Rust) and the HUD page (JavaScript)",
    "jarvis-client": "the Android app that talks to the backend, in Kotlin",
    "jarvis-android": "the older Android app, kept for reference; it cannot reach the backend",
    "docs": "the documentation, the audits and the records",
    "field-test-archive": "the field-test records behind the matrix's verdicts, "
                           "copied verbatim from the gitignored scratch folders",
    "changelog.d": "one bullet per pull request, rolled into CHANGELOG.md",
    "decisions.d": "one dated decision per pull request, rolled into DECISIONS.md",
    "features": "the feature catalogue's own data file",
    "plugins": "drop-in features installed by putting a folder in place",
    "skills": "skill packs a person can add",
    "tools": "the generators and checkers that keep the records true",
    "scripts": "the installer, the patch applier and the Windows checks",
    "contract": "the cross-app fixtures both clients are compared against",
    "docker": "the one container Atlas may run (a private search engine)",
    "server": "the old Android app's WebSocket server, kept for reference",
    "videos": "every numbered launch video, kept rather than replaced",
    "obsidian-plugin": "the Obsidian plug-in for the note vault",
    "keystore": "how the Android build signs, and why no key is committed",
    "tokens": "the colour and spacing tokens the page shares",
    ".github": "the GitHub Actions workflows that gate a merge",
    ".claude": "the agent briefs used to review and test this repository",
}

#: Directory names that are a top-level entry in the map even without a line in
#: TOP_LEVEL above (they get a generated line naming the file count).
_MAJOR_DIRS = tuple(TOP_LEVEL)

#: Root files that are not documents, and so are not covered by `*.md`.
_ROOT_FILES = ("VERSION",)

_AREA_OF_DIR = {
    "backend": "backend",
    "jarvis-backend": "base",
    "jarvis-desktop": "desktop",
    "jarvis-client": "android",
    "jarvis-android": "android",
    "docs": "docs",
    "field-test-archive": "docs",
    "tools": "tools",
    "scripts": "tools",
    "changelog.d": "docs",
    "decisions.d": "docs",
    ".github": "ci",
    "docker": "ci",
    ".claude": "ci",
    "contract": "ci",
    "server": "android",
}


class CoverageError(RuntimeError):
    """The tree holds a file no subsystem owns, or one two of them claim."""


def _run(root: Path, *args: str) -> str:
    """git's stdout, decoded, with a plain error when git cannot answer."""
    try:
        done = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                              check=False)
    except OSError as exc:
        raise RuntimeError(f"git could not be run in {root.name}: {exc}") from exc
    if done.returncode != 0:
        why = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError("git " + " ".join(args) + " failed: "
                           + (why[0] if why else f"exit {done.returncode}"))
    return done.stdout.decode("utf-8", "replace")


def provenance(root: Path = REPO) -> dict:
    """The commit the map is built from, that commit's own date, and which rule named it.

    THE COMMIT IS THE MERGE BASE WITH `origin/main`, NOT `HEAD` (the owner's
    ruling Q1, 2026-11-28). Every pull request here is squash-merged, so a commit
    made on a branch is replaced by a new commit with no parent link to it and
    `main` can never reach it. A map taken at a branch's tip therefore named a
    commit that `main`'s strict ancestry check could never accept: measured at
    `0de4c6a25`, four checks failed on `main` and two unrelated open pull
    requests inherited the red. The merge base is the nearest commit already in
    `main`'s history, so it is an ancestor by construction and survives the
    squash. On `main` itself the merge base IS `HEAD`, so nothing changes there.

    IT DEGRADES HONESTLY. When the merge base cannot be computed - there is no
    `origin/main` remote-tracking ref, the clone is too shallow to hold the
    common history, HEAD shares no history with `origin/main`, or git is not
    available - the commit is `HEAD` exactly as it was before this ruling.
    `basis` says which rule answered (`"merge-base"` or `"HEAD"`), so a reader
    can tell the durable answer from the fallback instead of having to guess; a
    map written from the fallback on a branch is the one shape a squash merge
    can still orphan.

    `built_at` is the COMMIT date of the recorded commit, never "now": two runs
    on one commit must produce identical bytes, and a wall-clock timestamp makes
    that impossible.
    """
    try:
        base = _run(root, "merge-base", "HEAD", MAIN_REF).strip()
    except RuntimeError:
        # No origin/main, a shallow clone that cannot answer, no git at all: the
        # merge base is genuinely unavailable, and the map records HEAD as before.
        base = ""
    ref = base or _run(root, "rev-parse", "HEAD").strip()
    return {
        "ref": ref,
        "built_at": _run(root, "show", "-s", "--format=%cI", ref).strip(),
        "basis": "merge-base" if base else "HEAD",
    }


def recent_commits(ref: str, root: Path = REPO) -> list:
    """The newest subjects and dates at `ref`, so the map can say what changed."""
    raw = _run(root, "log", f"-{RECENT_MAX}", "--format=%H%x09%cI%x09%s", ref)
    out = []
    for line in raw.splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue
        sha, when, subject = parts
        out.append({"sha": sha, "date": when[:10], "subject": subject.strip()})
    return out


def tree_files(root: Path = REPO) -> list:
    """Every path a commit would carry, sorted: the index.

    `git ls-files --cached` is the index - the files git already knows, at the
    paths they will be committed under. A file that is brand new has to be
    staged (`git add`, or `git add -N` to record only the path) before it is
    part of the tree this map describes, which is the same rule a commit
    follows. Untracked scratch - a suite's temporary database, an agent's note -
    is deliberately NOT walked: it is not part of the repository, and a map that
    changed because a test left a file behind would fail for the wrong reason.
    """
    raw = _run(root, "ls-files", "-z", "--cached")
    return sorted({p.replace("\\", "/") for p in raw.split("\0") if p})


def excluded_reason(path: str) -> str:
    """Why `path` is outside the map, or "" when it belongs to a subsystem."""
    for pattern, why in EXCLUDED:
        if fnmatch.fnmatchcase(path, pattern):
            return why
    return ""


def _first_sentence(text: str, limit: int = SUMMARY_MAX) -> str:
    """A docstring's first sentence, flattened and bounded.

    A map line has to be readable in a chat answer, so it keeps ONE sentence and
    stops at `limit` characters - cut at a word boundary and marked with an
    ellipsis rather than in the middle of a word.
    """
    flat = " ".join(str(text or "").split())
    if not flat:
        return ""
    cut = len(flat)
    for i, ch in enumerate(flat):
        if ch in ".!?" and (i + 1 == len(flat) or flat[i + 1] == " "):
            cut = i + 1
            break
    sentence = flat[:cut].strip()
    if len(sentence) > limit:
        sentence = sentence[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-") + "..."
    return sentence


def module_summary(root: Path, rel: str) -> str:
    """The first sentence of a module's own docstring, or "" if it has none.

    Parsed from the source with `ast`, never imported: a map must not run the
    code it is describing. A file that will not parse gets no summary rather
    than stopping the map - the repository already has a suite for syntax.
    """
    try:
        source = (root / rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    try:
        doc = ast.get_docstring(ast.parse(source)) or ""
    except (SyntaxError, ValueError):
        return ""
    return _first_sentence(doc)


def _module_path(name: str) -> str:
    return "backend/" + name + ".py"


def _rows() -> list:
    """The subsystem table as (id, title, purpose, areas, patterns, keys, tests,
    docs) -- resolved once, so every helper agrees about the same table."""
    rows = []
    for row in SUBSYSTEMS:
        patterns = [_module_path(n) for n in row["modules"]]
        patterns.extend(row["paths"])
        keys = []
        for name in row["key_modules"]:
            if "/" in name:
                keys.append(name)
            elif name.endswith(".py"):
                keys.append(_module_path(name[:-3]))
            elif name.endswith((".json", ".md", ".toml")):
                keys.append(name)
            else:
                keys.append(_module_path(name))
        rows.append({
            "id": row["id"],
            "title": row["title"],
            "group": row["group"],
            "purpose": row["purpose"],
            "areas": list(row["areas"]),
            "patterns": patterns,
            "key_modules": keys,
            "tests": list(row["tests"]),
            "docs": list(row["docs"]),
        })
    return rows


def _claims(path: str, rows: list) -> list:
    """The subsystem ids whose patterns match `path`."""
    return [r["id"] for r in rows
            if any(fnmatch.fnmatchcase(path, p) for p in r["patterns"])]


def assign(files: list) -> tuple:
    """(subsystem id -> files, excluded pattern -> files), or CoverageError.

    Every non-excluded path must belong to exactly one subsystem. Both halves
    are errors and both are named in the message with the paths, because "some
    file is not covered" is useless without the file names.
    """
    rows = _rows()
    by_id = {r["id"]: [] for r in rows}
    dropped = {}
    unowned, shared = [], []
    for path in files:
        why = excluded_reason(path)
        if why:
            dropped.setdefault(why, []).append(path)
            continue
        owners = _claims(path, rows)
        if not owners:
            unowned.append(path)
        elif len(owners) > 1:
            shared.append((path, owners))
        else:
            by_id[owners[0]].append(path)
    problems = []
    if unowned:
        problems.append(
            f"{len(unowned)} file(s) belong to no subsystem, so the map would "
            f"silently forget them:\n  " + "\n  ".join(unowned[:60])
            + ("\n  ...and more" if len(unowned) > 60 else ""))
    if shared:
        listed = [f"{p}  ({', '.join(o)})" for p, o in shared[:60]]
        problems.append(
            f"{len(shared)} file(s) belong to more than one subsystem, so the map "
            f"would count them twice:\n  " + "\n  ".join(listed)
            + ("\n  ...and more" if len(shared) > 60 else ""))
    if problems:
        raise CoverageError("the tree does not divide into the subsystem table:\n\n"
                            + "\n\n".join(problems))
    return by_id, dropped


def _areas_for(files: list) -> list:
    """The areas a subsystem spans, from the files it owns."""
    areas = set()
    for path in files:
        head = path.split("/", 1)[0]
        if "/" not in path:
            # A root file: the documents at the top of the repository, or code
            # that sits at the top (sitecustomize.py is deploy's).
            areas.add("docs" if path.endswith((".md", ".txt")) or path == "LICENSE"
                      else "backend")
        elif head in _AREA_OF_DIR:
            areas.add(_AREA_OF_DIR[head])
        elif head == "features":
            areas.add("backend")
        elif head in ("videos",):
            areas.add("docs")
        else:
            areas.add("backend")
    return sorted(areas)


def _top_level(files: list) -> list:
    """The major directories and root files, with one plain line each."""
    counts = {}
    for path in files:
        head = path.split("/", 1)[0]
        if "/" in path:
            counts[head] = counts.get(head, 0) + 1
    out = []
    for name in sorted(counts, key=lambda n: (-counts[n], n)):
        if name not in _MAJOR_DIRS:
            continue
        line = TOP_LEVEL.get(name) or f"{counts[name]} tracked files"
        out.append({"path": name + "/", "line": line,
                    "files": counts[name]})
    for name in _ROOT_FILES:
        if name in files:
            out.append({"path": name,
                        "line": "the one version number this repository releases "
                                "under, read by the apps and the deploy",
                        "files": 1})
    return out


def build_map(root: Path, files: list, *, ref: str, built_at: str,
              commits: list) -> dict:
    """The whole map document, from a tree and four facts about its commit.

    Pure apart from reading files under `root` (VERSION and each key module's
    docstring). `files` is the tracked-file list, so a caller can hand it a
    synthetic tree - which is exactly how the coverage failure is tested.
    """
    by_id, dropped = assign(files)
    rows = _rows()
    version = ""
    try:
        version = (root / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        version = ""
    subsystems = []
    missing = []
    for row in rows:
        owned = sorted(by_id[row["id"]])
        keys = []
        for path in row["key_modules"]:
            if not (root / path).is_file():
                missing.append(f"{row['id']}: key module {path}")
            keys.append({"path": path,
                         "summary": module_summary(root, path)})
        tests = [t for t in row["tests"] if (root / t).is_file()]
        docs = [d for d in row["docs"] if (root / d).is_file()]
        for path in row["tests"] + row["docs"]:
            if not (root / path).is_file():
                missing.append(f"{row['id']}: reference {path}")
        subsystems.append({
            "id": row["id"],
            "title": row["title"],
            "group": row["group"],
            "purpose": row["purpose"],
            "files": owned,
            "file_count": len(owned),
            "key_modules": keys,
            "tests": tests,
            "docs": docs,
            "areas": _areas_for(owned) or row["areas"],
        })
    if missing:
        # A reference the tree no longer holds is a stale map, and dropping it
        # would hide the drift this generator exists to catch.
        raise CoverageError(
            "the map names files this tree does not have, so it would describe a "
            "tree that no longer exists:\n  " + "\n  ".join(missing))
    excluded = [{"why": why, "count": len(paths), "examples": sorted(paths)[:3]}
                for why, paths in sorted(dropped.items(),
                                         key=lambda kv: (-len(kv[1]), kv[0]))]
    covered = sum(s["file_count"] for s in subsystems)
    return {
        "schema": SCHEMA,
        "repo": OWNER_REPO,
        "public": True,
        "ref": ref,
        "built_at": built_at,
        "version": version,
        "generated_by": "tools/gen_self_code_map.py",
        "about": ("A map of Atlas's own code as it stood at this commit: the major "
                  "parts, the files each part owns, the module to start reading for "
                  "each, and the suites and documents that go with it. It names code; "
                  "it does not hold code and it runs nothing."),
        "architecture": [dict(a) for a in ARCHITECTURE],
        "subsystems": subsystems,
        "recent_commits": commits[:RECENT_MAX],
        "top_level": _top_level(files),
        "coverage": {
            "tracked_files": len(files),
            "covered": covered,
            "excluded": len(files) - covered,
            "subsystems": len(subsystems),
        },
        "excluded_patterns": excluded,
    }


def render(doc: dict) -> str:
    """The map as the bytes that are committed: sorted keys where order is not a
    decision, one value per line so the first differing line names the change."""
    return json.dumps(doc, indent=1, ensure_ascii=False) + "\n"


def generate(root: Path = REPO) -> str:
    """Build the map from this checkout, as text."""
    info = provenance(root)
    return render(build_map(root, tree_files(root),
                            ref=info["ref"], built_at=info["built_at"],
                            commits=recent_commits(info["ref"], root)))


def _load(path: Path):
    """The committed map as a dict, or (None, plain sentence)."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, (f"{path.name} is not there, so there is nothing to check: "
                      f"run this generator with no --check first.")
    except OSError as exc:
        return None, f"{path.name} could not be read ({type(exc).__name__})."
    try:
        return json.loads(text), ""
    except ValueError as exc:
        return None, f"{path.name} is not valid JSON ({exc})."


def _status_paths(root: Path, *, untracked: bool = True) -> list:
    """The paths `git status` reports as changed, repo-relative, or [] when clean.

    `untracked=False` drops `??` entries: the map walks the INDEX, so a file git
    does not know cannot change the tree the map describes.
    """
    args = ["status", "--porcelain"] + ([] if untracked else ["--untracked-files=no"])
    out = []
    for line in _run(root, *args).splitlines():
        changed = line[3:].strip().strip('"').replace("\\", "/")
        if changed:
            out.append(changed)
    return out


def _uncommitted_inputs(root: Path, *map_paths: Path) -> list:
    """Tracked changes that are NOT the map files, so a write would record a lie.

    The map records its provenance commit (`provenance`: `HEAD`'s merge base with
    `origin/main`) while its file lists come from the INDEX. On a clean tree the
    provenance commit's tree and the index agree. On a dirty one they do not:
    measured on `main` on 2026-11-15, a map generated during an in-progress merge
    recorded the pre-merge commit as its `ref` while listing files that commit
    never had. Writing on a dirty tree is what produced that, so `main()` refuses
    - the map files themselves are ignored because re-running the generator
    leaves them modified by design.
    """
    ignore = set()
    for path in map_paths:
        try:
            ignore.add(path.resolve().relative_to(root.resolve()).as_posix())
        except ValueError:
            continue
    return [p for p in _status_paths(root, untracked=False) if p not in ignore]


def _dirty_refusal(root: Path, map_path: Path) -> str:
    """Why `--check` should refuse this tree, or "".

    `--check` answers "does the committed map still describe this tree?". Run
    on a tree nobody committed, that answer is about code the repository does
    not have - so it refuses when the tree is dirty AND the map itself is clean
    (the map is committed, the code around it has moved). When the map is one of
    the changes, the person is building or updating it and a dirty tree is the
    point; comparing is exactly what they asked for.
    """
    changed = _status_paths(root)
    if not changed:
        return ""
    try:
        rel = map_path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return ""
    if any(path == rel or path.endswith("/" + rel) for path in changed):
        return ""
    return ("the working tree has uncommitted changes and the map itself is not "
            "one of them, so checking it would say the map matches a tree nobody "
            "committed. Commit or stash first, or run without --check to write the "
            "map this tree produces.")


def check(root: Path = REPO, map_path: Path = None) -> int:
    """0 when the committed map is what this tree produces, 1 when it is not."""
    map_path = Path(map_path or (root / MAP_REL))
    try:
        return _check(root, map_path)
    except RuntimeError as exc:
        # A git failure is a plain sentence, never a traceback from a tool.
        print(f"the map could not be checked: {exc}")
        return 1


def _check(root: Path, map_path: Path) -> int:
    planted = _load(map_path)
    if planted[0] is None:
        print(planted[1])
        return 1
    committed = planted[0]
    why = _dirty_refusal(root, map_path)
    if why:
        print(why)
        return 1
    info = provenance(root)
    try:
        fresh = render(build_map(
            root, tree_files(root),
            ref=str(committed.get("ref") or info["ref"]),
            built_at=str(committed.get("built_at") or info["built_at"]),
            commits=list(committed.get("recent_commits") or []),
        ))
    except CoverageError as exc:
        print(str(exc))
        return 1
    want = map_path.read_text(encoding="utf-8")
    if fresh == want:
        print(f"{map_path.name} matches this tree: "
              f"{len(json.loads(want)['subsystems'])} subsystems, "
              f"{json.loads(want)['coverage']['covered']} files covered.")
        return 0
    old_lines, new_lines = want.splitlines(), fresh.splitlines()
    for i in range(max(len(old_lines), len(new_lines))):
        old = old_lines[i] if i < len(old_lines) else "<the committed map ends here>"
        new = new_lines[i] if i < len(new_lines) else "<the tree produces more lines>"
        if old != new:
            print(f"{map_path.name} has drifted from this tree - first difference "
                  f"at line {i + 1}:")
            print(f"  committed: {old.strip()[:200]}")
            print(f"  this tree: {new.strip()[:200]}")
            break
    print("Run `py -3 tools/gen_self_code_map.py` and commit the result.")
    return 1


def coherence(root: Path = REPO) -> int:
    """0 when every tracked file belongs to exactly one subsystem, 1 when not.

    THE CHECK A FEATURE PULL REQUEST RUNS (owner's ruling Q1, 2026-11-15). The
    committed map is a snapshot of an earlier commit on `main`, so comparing it
    byte for byte with a feature branch's tree would fail every PR that adds a
    changelog fragment - which is every PR. What a PR must keep is the property
    that makes the map complete at all: every file the tree carries belongs to
    exactly one subsystem or is excluded by name, and every key module, suite
    and document the table references exists. That is this function.

    It reads no map file and writes nothing, so it cannot be satisfied by
    regenerating anything - and it cannot be weakened by a stale map either,
    because `main`'s snapshot is checked separately with `--check`.
    """
    try:
        files = tree_files(root)
        by_id, dropped = assign(files)
    except CoverageError as exc:
        # The exception already names every unowned or twice-claimed path.
        print(str(exc))
        print("Add the file to the SUBSYSTEMS table in tools/gen_self_code_map.py "
              "(or name it in EXCLUDED, with a reason). A feature pull request "
              "does NOT regenerate the map - main's snapshot is taken after the "
              "merge, so this table edit is the whole cost.")
        return 1
    except RuntimeError as exc:
        # A git failure is a plain sentence, never a traceback from a tool.
        print(f"tree coherence could not be checked: {exc}")
        return 1
    missing = []
    for row in _rows():
        for path in row["key_modules"] + row["tests"] + row["docs"]:
            if not (root / path).is_file():
                missing.append(f"{row['id']}: {path}")
    if missing:
        print("the generator's table names files this tree does not have, so the "
              "next snapshot on main would fail:\n  " + "\n  ".join(missing))
        print("Fix the path in the SUBSYSTEMS table, or restore the file.")
        return 1
    covered = sum(len(paths) for paths in by_id.values())
    excluded = len(files) - covered
    if covered + sum(len(paths) for paths in dropped.values()) != len(files):
        print("the coverage arithmetic does not add up: "
              f"{covered} covered + {excluded} excluded != {len(files)} tracked")
        return 1
    print(f"tree coherence holds: {covered} file(s) belong to exactly one "
          f"subsystem, {excluded} are excluded by name, {len(files)} tracked in "
          f"total. The map itself was not read and not regenerated - that is "
          f"main's snapshot.")
    return 0


def main(argv=None, root: Path = None) -> int:
    root = Path(root) if root else REPO
    parser = argparse.ArgumentParser(
        description="Build or check backend/jarvis-self-code.json.")
    parser.add_argument("--check", action="store_true",
                        help="compare the committed map with this tree; this is "
                             "the main-only snapshot gate (exit 1 on drift)")
    parser.add_argument("--coherence", action="store_true",
                        help="check only that every tracked file belongs to exactly "
                             "one subsystem and every table reference exists; this "
                             "is the per-pull-request gate, and it needs no map")
    parser.add_argument("--map-out", default=None,
                        help="write the map here instead of backend/jarvis-self-code.json")
    args = parser.parse_args(argv)
    if args.coherence:
        if args.check or args.map_out:
            print("--coherence checks the tree only; it takes no --check and no "
                  "--map-out. Run it on its own.")
            return 2
        return coherence(root)
    out = Path(args.map_out) if args.map_out else (root / MAP_REL)
    if not out.is_absolute():
        out = root / out
    if args.check:
        rc = check(root, out)
        if rc == 0 and not args.map_out:
            # Ruling Q4 (2026-11-08): a map that matches the tree but whose
            # published base twin differs is the same failure in a new shape, so
            # --check refuses it too instead of leaving it for the audit job.
            twin = root / TWIN_REL
            if not twin.exists() or twin.read_bytes() != out.read_bytes():
                print(f"the map and {TWIN_REL} differ - run "
                      "`py -3 tools/gen_self_code_map.py` to write both in one run.")
                return 1
        return rc
    # THE MAP RECORDS THE COMMIT IT WAS BUILT FROM, so it has to be built on a
    # clean tree: its file lists come from the INDEX while `ref` is HEAD's merge
    # base with origin/main, and on a dirty tree those describe two different
    # trees. Measured on `main` on 2026-11-15: a map generated during an
    # in-progress merge recorded the pre-merge commit as its ref while listing
    # files that commit never had.
    dirty = _uncommitted_inputs(root, out, root / TWIN_REL)
    if dirty:
        print("the tree has uncommitted changes, so a map written now would record "
              "a commit from HEAD's history while describing a different tree:\n  "
              + "\n  ".join(dirty[:20])
              + ("\n  ...and more" if len(dirty) > 20 else ""))
        print("Commit or stash first (a merge in progress counts as dirty), then "
              "run this again. Checking a dirty tree is what --check refuses; "
              "WRITING one is what makes the map false.")
        return 1
    try:
        text = generate(root)
    except CoverageError as exc:
        print(str(exc))
        return 1
    except RuntimeError as exc:
        print(f"the map could not be built: {exc}")
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(text.encode("utf-8"))
    twin = None
    if not args.map_out:
        # The base's copy, in the SAME run as the repository copy (ruling Q4,
        # 2026-11-08): one command, both files, always the same bytes.
        twin = root / TWIN_REL
        twin.parent.mkdir(parents=True, exist_ok=True)
        twin.write_bytes(text.encode("utf-8"))
    doc = json.loads(text)
    cov = doc["coverage"]
    print(f"wrote {out.name}: {cov['subsystems']} subsystems, "
          f"{cov['covered']} files covered, {cov['excluded']} excluded by name, "
          f"{cov['tracked_files']} tracked in total.")
    if twin is not None:
        print(f"also wrote {TWIN_REL} (the published base twin, the same bytes).")
    for row in doc["excluded_patterns"]:
        print(f"  excluded {row['count']:>4}  {row['why']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
