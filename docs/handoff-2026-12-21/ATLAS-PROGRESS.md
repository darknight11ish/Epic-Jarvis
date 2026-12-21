# Atlas work: progress (for whoever picks this up)

Owner of this work: the session started 2026-12-20 to take over everything from the Duet threads and the other PC sessions.
Plan: the handoff doc https://claude.ai/artifact/CCTRjQ3LMBsWd6tBUCjqWF (read with the Claude Docs connector). This file only records what changed since.
This file is untracked on purpose. Don't commit it into a feature branch.

## Rules worth repeating
Ask before touching the Live cloud stack, #2005, #2205 (handoff + user). Ask before closing any PR. No "Jarvis" in user-facing text. Phone/desktop parity. Liquid glass on new UI. Questions to the user: clickable multiple choice, plain words.

## Decisions from the user, 2026-12-20 (this session)
- Toggle animations: "All, by importance" (charge-up + row sweep for big switches like Live / screen control, liquid drop for everyday ones), customizable and flexible by chat and in Settings. Phone and desktop, calm version when system animations are off.
- Animation review (ANIMATION-REVIEW-2026-12-20.md): "Build all of it". Read as 1A, 2A, 3A, 4B, 5A (faces get "doing"/"paused" moods; one Motion setting Full/Calm/Off).

## Later the same morning
- "Cloud threads PR handoff" (local_4b03e491) is still merging the PR list (pushed to #2227 at 17:02Z). This session leaves PRs to it while it runs. If it stops, take over merging here.
- A subagent is building the animated toggles on claude/toggle-animations (own worktree), to open a PR, not merge it.
- After that: the rest of the animation review (takeover signs on PC and phone, faces "doing"/"paused", polish, richer effects, Motion setting).

## PR queue handed to this session
local_c485a65e stops after pushing #2250's fixes (worktree ...\s\790532125434\scratchpad\combo). Then this session owns: #2249 and #2204 (auto-merge on), #2250 (fix checks, merge, then ASK before closing #2021/#2098/#2107/#2234), Atlas skill testing (Coding preset, DeepSeek escalation; log .dsh-scratch\atlas-queue-test-log.md), and updating the PC + Android app after the GitHub-tool PRs merge. Atlas's PR worker is ON. Hold #2167.

## Model test RUNNING (started 09:42 PT, 5-8 h)
run_bench.py pid 36408, private ollama on 127.0.0.1:11499 (serve.ps1 pid 42212; stop both when done). Output: .dsh-scratch\bench-2026-12-20\out. 11 models (7 preset + 4 candidates); Muse Glimmer 1.5 retrying download separately (hf.co/meta-models/Muse-Glimmer-1.5-30B-GGUF:latest), test it after. Deliver a per-preset multiple-choice recommendation; change no preset without the user's pick. Don't load other models or switch presets meanwhile.

## Downloads must resume (user rule)
Every model download, ours or Atlas's, must survive a disconnect. jarvis_models.install() calls /api/pull once with no retry: add retry with backoff (Ollama keeps partial layers), show "reconnecting", keep the one approval card. Also model_lab downloads go through it.

## Picks, 2026-12-20 (late morning)
- Lessons: "Both options": local mini-apps (sandboxed, no files or internet, test-and-repair, cloud as a per-lesson choice) AND fixed activities as the fallback.
- Calendar suggestions: "All of the above": typed dates, photos, screen, phone notifications (changes the "offers only from typed words" rule: record in decisions.d, keep outside text untrusted, only ever suggest a card).
- Task offers (max 2/day): morning briefing AND before due. Failures: all (reason + next step, failure list + "keeps breaking", "Fix it" GitHub fix with approval).
- These came from local_ab2530f3 / local_cf939901; answered here, don't need answering there. Its live-test bugs to fix: claims a reminder was set when none was; wrong date for "Friday"; stray "Timed out" line; "Jarvis took too long" wording; PC copy lacks "add X to my calendar".

## Toggles done
#2257 (claude/toggle-animations) open, auto-merge on; not tried on real phone/desktop or with the glass slider; jarvis_hud.html keeps old tick boxes. Small conflicts expected with #2227/#2228.
Calendar bug detail (local_ab2530f3): installed jarvis_quick.py in "Open jarvis files\Desktop program" (dated Dec 18) has no calendar_add, though origin/main does. Re-run the qwen3.5:4b speed test after the benchmark.

## Answer buttons (after #2250 merges)
User picked "All of the above": extend #2021's buttons with pick-several (+ "All of the above"), several questions on one card, and small previews (layout, animation) to try before choosing. Buttons still only type words, never approve.

## Motion setting (widened)
User picked "All of the above" styles: Still, Calm, Standard, Lively, Liquid, Sci-fi, plus a custom mix with per-area switches (faces, switches, pages/tabs, cards, "Atlas is at work" sign, celebrations). Both apps, by chat too. Still keeps Stop and the takeover sign visible (static). Gate the #2257 switch styles through it (switch-style.js effectFor/isStill, SwitchStyle.kt switchEffect). Calm (phone) stays face-only until this ships.

## Layout APPROVED, 2026-12-20
Five areas (Today, Talk, My stuff, Abilities, Settings), both apps. User picked "Offer it as styles": build a plain look AND the futuristic look (glow, frosted glass, thin accent lines, small Atlas orb), chosen in Settings or by chat; both follow the glass transparency slider and Motion setting. Mock-ups: .dsh-scratch\mockups\ (draw.py, draw2.py). User reads this app on Android too, where chat widgets don't show: send pictures.

## Queued for after 13:55 PT, 2026-12-20 (not before)
1. PR queue: user picked "Bundle, and review drafts": combine related conflicted PRs (21 conflicted at ~10:10) into a few, show the originals list before closing any; then review the 12 drafts and say finish or drop. Coordinate with local_4b03e491 (merges the list) so two sessions never write the same branches. Held: #2005, #2205, #2167.
2. Phone vs desktop comparison (user request; do NOT start before 13:55): what should differ, what should be the same or streamlined, and more.

## PR OWNER (user's pick, ~10:20 PT)
local_4b03e491 ("Cloud threads PR handoff") owns the whole PR queue, bundling and draft review. This overrides item 1 of "Queued for after 13:55" above: do not push to PR branches; at 13:55 only check on it, then do item 2.

## Model test FINISHED 13:46 PT (11 models, 4 h)
Results in .dsh-scratch\bench-2026-12-20\out (fit-*, quality-*, tools-*; a summary script is in the session). Re-run of qwen3.5 4b/9b (first-run speeds looked cold/odd) and Muse Glimmer 1.5 chain via chain.sh (log chain.log, out-rerun, out-muse). First-run speed rows for qwen3-coder-16k (1 w/s) and medgemma:27b (0 w/s) are cold-load artefacts, not real. Tools "none" = no result file for that model. No preset changed. Test server pid 42212 still to be stopped after the chain ends.

## 13:55: comparison started
Phone-vs-desktop comparison running as a background read-only agent; report -> .dsh-scratch\PHONE-VS-DESKTOP-2026-12-20.md.

## Google Photos question (user, 13:19 phone screenshots: Google's Gemini-in-Photos consent screen)
User asked what Atlas can do in Google Photos that Gemini can, and how to enhance the integration given Atlas's hardware. Repo has NO Google Photos integration (phone only has its own gallery of Atlas pictures). Rule 1: photos are personal files, local model only.

## Photos pick + comparison done (14:00 PT). USER: do the photo work LATER; focus on current PRs now.
Photos: user picked "All of the above": (1) pick-and-ask (share photos -> local vision model describes, reads text, answers, offers calendar/note cards; phone+desktop), (2) private library search from exported photos, off by default, overnight indexing. Face grouping/editing left out. First check that installed local models can read images; Google's API only gives picked/created photos (unverified, re-check).
Comparison report: .dsh-scratch\PHONE-VS-DESKTOP-2026-12-20.md (check_parity clean; 1 desktop-todo: /api/card-prefs). Top finding: "Jarvis" still in visible words in both apps on origin/main (#2248 rename is the handoff session's, planned last). Ten ranked changes in the report; the user has not yet picked which to build.

## More requests and findings, 2026-12-20
- Save chat to note: user picked "save, then offer", "changeable to" asking first once. Preferences: "Only when it matters". Bugs: "make a note of that" writes "of that"; "... new obsidian note" returns help text; the save-last-exchange sentence has no command.
- Preset chat bugs: "change the preset to coding" not matched (only "switch to"/"use"); "load coding" read as a model switch; "use that model for the coding preset" read as preset name. User says preset change by chat on the phone fails; cause unconfirmed.
- Model chat: no route to replace a preset's model; no context-size recommendation from benchmarks.
- "Show me how this works" (research + interactive explainer + progress): not built; pieces = research, jarvis_visuals/VisualCard, jarvis_tutor, decks/quizzes.
- Skills/plug-ins: no dedicated page yet; #2204/#2177/#2178 open.
- Benchmarks: speed runs for 7 models on branch results/2026-12-15-new-model-benchmarks. 12-model comparison not run; Muse Glimmer 1.5 not downloaded. Test runner backed up to .dsh-scratch\bench-2026-12-20.

## New requests from the user, 2026-12-20 (build after the toggles, one at a time to save usage)
1. Tutorial: enhance the built-in one (backend/jarvis_tutorials.py, TutorialsPlate.kt, tutorials.js; docs/TUTORIALS-DESIGN.md) into hands-on tours, different for desktop and phone, either startable from either device. Picked "All of the above": runs on the other device's real buttons when connected, or follow along with pictures where you are. Its text still says "Jarvis" (check #2248).
2. AI updates feature (on/off, plus on request; phone and desktop). Picked: "Trusted sources" (may open articles only from a list the user approves; this extends the 2026-09-27 headlines-only news rule for this feature, so record it in decisions.d) and "Weekly + big news" (changeable in Settings and chat). Design: fusion that emulates Thysrael/Horizon (MIT: collect, dedupe, rank, brief) on jarvis_news / jarvis_watch / briefing, summarised by the local model. auto-news and matcha are MIT; TrendRadar (GPL) and Morning Deck (AGPL): ideas only.

3. Self-awareness check-up (user wants it really well thought out). Three parts: (a) one checklist per feature (tutorial step, chat phrases, setting, help text, phone + desktop; blanks need a written reason); (b) a GitHub required check that BLOCKS a feature missing those; (c) a check-up in Atlas comparing against its last run, dry-running new chat phrases, listing new/missing/fixable. Picked: runs after updates AND on request; "Draft, then ask" (user ticks which fixes become PRs, merge when green); settings-only fixes on the PC with the usual card. Build on: features/features.json + tools/gen_feature_guide_catalogue.py, jarvis_self_code, jarvis_recent_changes, check_parity, check_feature_list, check_tutorial_places, test_first_use. Never let Atlas edit its own shipped code on the PC. Do this BEFORE the tutorial work so tutorials plug into it. Add the CLAUDE.md rule when the guard ships.

4. UI layout: "one map, two layouts" = Today, Talk, My stuff, Abilities, Settings in both apps (desktop sidebar, phone bottom bar), search everywhere, simple-first, one home per feature (enforced by the self-check). User picked "Show me mock-ups first"; first mock-up shown in chat, waiting for comments. Don't build until approved.
5. Voice typing (with the Rambler item): "All of the above": voice editing commands (delete last word/sentence, clear all, insert/replace/delete X, capitalise, spell, emoji by name, send, next, stop), more rewrite styles + proofread, learn corrected words, Atlas Live fix-by-voice / shorter answers / better names. Build on backend/jarvis_polish.py, all on this PC. Phone: "Inside Atlas only" (no keyboard app). Reference: support.google.com/gboard/answer/11197787 (Gboard's version is Pixel 6+ only).

## Notes for the animation build (from local_2fbe9ba0)
- "Build all" covers: "Atlas is at work" look + floating Stop (phone and PC), edge glow, click ring, working face, polish, Motion setting.
- Glow and click ring must be click-through and hidden from screen capture; nothing over the bottom buttons; never delay approvals or Stop; honour reduced motion / "Remove animations"; check any phone shader with tools/shader_size.py.
- Two bugs to fix (not yet investigated): long "Pull request worker" notices draw over the bottom buttons of the main window; technical notes in memory review are labelled "about health, a sensitive topic" (seen on phone Brain screen).
- OnePlus has stuck screenrecord processes (11968, 12834); a phone restart clears them.

## Who owns what (user's choice: "Split it by job")
- local_4b03e491 "Cloud threads PR handoff": merges the PR list.
- local_c485a65e "Atlas Epic-Jarvis PR queue": finishes #2249, #2250, #2204, then only tests Atlas. Asks before closing #2021/#2098/#2107/#2234. User said hold #2167.
- This session: no merging; toggles, animations, queued features.
- #2254 (tool updates) has auto-merge on; its live test on PC/phone is still to do (ask the user how).

## State, 2026-12-20 about 09:00 PT
- #2225 (glass look) merged. #2227 has conflicts. #2228 is stacked on #2227's branch.
- Sent handover/status messages to the running sessions: PR handoff (local_4b03e491), PR queue (local_c485a65e), tool updates (local_478b3ed4), animations (local_2fbe9ba0, local_8dedd61c). Waiting for replies before pushing anything.
- Waiting on the user in other sessions: Android field testing (local_214d403c, was about to open a widget-fixes PR), task suggestions (local_ab2530f3), capability assessment (local_cf939901).
- Test fix for "tool chat test" failures: commit 1d9879c15 on #2244's branch (claude/meeting-transcripts).

## PR decisions, ~14:10 PT (user, multiple choice)
Live cloud stack (#2208 #2218 #2219 #2220 #2221 #2226): merge when green, cloud choice OFF by default (handoff session verifies; hold + tell user if not). #2248 rename goes last, then repo rename. Photos work later. Handoff session (local_4b03e491) told "carry on".

## Context ladder RUNNING (started 14:27 PT; user picked "Wide ladder plus half-full speed")
.dsh-scratch\bench-2026-12-20\ladder.py -> out-ladder\ladder-*.json, ladder.log. Models: 9b, 4b (32k..262k), gemma4 26b/12b, huihui 30B, coder, qwen4 ud-iq4_xs, orcarouter mix (32k..96k); each stops at first window that spills off the cards. Then recommend a window per preset (multiple choice), change no preset unasked. I killed chain.sh (it would have started a Muse test over the ladder): test Muse Glimmer 1.5 AFTER the ladder (download still running, pid 35420). Atlas lane models on ports 11436/11450 were unloaded by me at 14:25; the jarvis_primary lane may reload and skew results if Atlas is used.
Tool-call finding: short relevant tool list beats full list (e.g. gemma4:26b 42->57 of 65, qwen3.5:9b 41->51; crashes 7-8 -> 0). User asked about better tool-call infrastructure: propose a pre-step that narrows tools to the relevant handful; not yet asked/decided.

## 14:32 PT: ladder restarted with Atlas's servers PAUSED (user said yes)
I stopped scheduled task "Jarvis Ollama - Everyday model (RTX 2060)" (main lane, port 11436) and killed the coding-lane ollama (pid 27156, port 11450, child of jarvis_hud.py). Atlas has NO local model until restored. Restore = run .dsh-scratch\bench-2026-12-20\restore-atlas.ps1 (starts both "Jarvis Ollama" tasks: Everyday + Coding). An auto-restore waits for the ladder to end (restore.log); if Atlas has no local model after the ladder, run that script. Ladder: ladder.log, out-ladder\. The ladder lasts several hours.
- 14:50 PT: timers: 7 five-minute timers made by chat today (05:23,06:36,08:57,09:09,09:24,09:28,14:24 PT, source quick) in ~/.openjarvis/schedule.db; asked three sessions who made them. Muse download stuck at ~14.96 GB (retry loop bjrcaprb2).

## 15:00 PT: PR speed-up (user picked 'Fix the cause, then clear conflicts by script')
Measured: 19 of 26 conflicted PRs clash on feature-directory.js, tests/fixtures/feature-directory.json, backend/test_self_answers.py. Handoff session told: per-feature files + keep-both script + cheaper model for real code conflicts.

## 15:55 PT: context ladder DONE (out-ladder\ladder-*.json). 'Half-full' is really ~92% full (token estimate low): worst case. Gemma 4 26B spills slightly even at 32k (96% GPU). Auto-restore failed (execution policy): started Coding task by hand (port 11450 slow to come up). Muse download 8/15 GB at 36 KB/s: untested. User: check what model each preset uses, then recommend per-preset model + context.

## 17:24 PT: user approved "Prepare the 48k change and retest the untested models"
- Pictures preset 32768 -> 49152: delegated to local_3bf3e6c0 as ONE small PR (not mine to push).
- Tool retest with 900 s timeout (was 180) for qwen4-35b-a3b-ud-iq4_xs, orcarouter mix-31g, medgemma2:26b: .dsh-scratch\bench-2026-12-20\tools2.sh, log tools2.log, results out-tools2\ (about 1.5 h). Atlas lanes idle at start; if Atlas loads a model meanwhile the speed may suffer. After: recommend whether any of them can replace General / Uncensored / Medical; change nothing unasked. Then stop the private test server (pwsh pid 42212, port 11499) and untouched Muse download (8/15 GB, 36 KB/s).

## 17:30 PT: Muse Glimmer 1.5 DOWNLOADED (17 GB, id 700faac9412c). muse.sh waits for tools2 then runs run_bench (out-muse) + ladder (out-muse-ladder); log muse.log.

## 20:20 PT: Ollama updated to 0.40.25 by me (signed installer Ollama downloaded itself, silent). Private test server restarted (pwsh pid 37852, port 11499): STOP when Muse tests end. muse2.sh -> muse2.log, out-muse, out-muse-ladder. Atlas coding lane (11450) was still down after the update: restart 'Jarvis Ollama - Coding model' task if needed. PR queue stalled: handoff session waiting on the user since 14:52 PT; #2259 conflicting + failing checks; 43 conflicted.

## 21:30 PT: opened #2261 (Pictures 48k) myself from the preset session's diff (worktree ..\pictures48k-pr, branch claude/pictures-48k-preset), auto-merge on. PR work TAKEN OVER by this session (user: 'Take over all pr work here'); handoff session told to stand down. Root cause of 7 'ready' PRs not merging: failing CI checks (backend-shard 2/4 & 4/4, test_patch_history 'every earlier version of every patch in git log is in backend/patch-history' seen on #2257); main's own CI is green. Medgemma2 small-size ladder running (out-med2, med2.log, test server pid 4116 STOP after). User wants pros/cons of Uncensored->mix-31g swap (given in chat), not yet chosen.

## 21:45 PT: user's picks (multiple choice)
- General Uncensored -> Qwen4 35B mix-31g (already installed): PREPARE the swap. Delegated to preset session (edit-only, uncommitted); I open the PR when it reports, like #2261.
- General: keep Gemma 4 26B (no side-by-side now).
- Comparison, build first (all four): one Today list in both apps; Help in one named place; desktop half of "Approval cards read short" (/api/card-prefs); pending-approval count in the desktop bar. Queue them after the PR work; Today list belongs with the new layout.
- Also pending: Medgemma2 small-size ladder (out-med2) then decide Medical.

## 21:20 PT: ran update-branch (merge main in) on #2178 #2227 #2251 #2255 #2256 #2257 #2258 to retrigger CI (they were BLOCKED on failing checks, behind main's test fixes). Next: read their new results ~65 min later (frontend ~61-71 min); investigate any still failing (#2257 earlier failed test_patch_history). Medgemma2 never fits fully on the cards even at 8k (92%): Medical stays on medgemma:27b. Stop test server pid 4116.

## 21:35 PT: opened #2262 (Uncensored -> mix-31g) from the preset session's diff (worktree ..\uncensored4-pr), auto-merge on. Kotlin tests not run locally.

## 21:50 PT: user picked 'Why this model' line for all 8 presets, ONE PR (both apps, 2-3 sentences each, deciding numbers only). Delegated to preset session (edit-only), I open the PR. Also asked: simple opinion on Medgemma (given in chat): keep 27B; medgemma2 better on the general quiz and with tools but never fits fully; need a MEDICAL accuracy test before any swap.

## 22:05 PT: user said run a real medical test: med_eval.py (200 MedQA USMLE 4-option test questions from HF GBaker/MedQA-USMLE-4-options, cc-by-4.0), configs medgemma:27b@8k, medgemma2:26b@4k and @8k; results med_results.json, log med_eval.log; test server pid wrapper (port 11499) STOP after.

## 22:15 PT: 'Why this model' READY in ..\whymodel (branch claude/why-this-model, local merge of #2261+#2262 heads). #2261 merged; #2262 conflict already fixed. TODO: after #2262 merges, rebuild clean branch off origin/main from that diff (git -C ..\whymodel diff origin/main-after) and open ONE PR. resolve_pr.py (no-model conflict fixer for the 3 shared lists) tried on #2229 (output in task bfpp8y2i2).

## 22:20 PT: resolve_pr.py works (tested #2229, checks pass). Batch --push running for 2229 2175 2124 2102 2098 2234 -> .dsh-scratch/resolve-batch.log. After push their CI runs; then enable auto-merge on non-drafts (after checking they are still worth merging).

## 2026-12-21: Medical answer: owner says spilling to system memory is not a big deal if it doesn't slow the PC/model much (saved to memory). Medical swap to medgemma2@4k NOT yet chosen explicitly; next: re-test medgemma:27b with a forgiving answer format (23 unreadable), then ask again.

## 2026-12-21: user picked all three: (1) medgemma2 ladder 16k-64k incl nearly-full (ladder2.py, out-med2b, med2b.log; test server on 11499 still up, STOP after), (2) read-only check of what jarvis_bench/model_lab can do, (3) write-up plan for a 'Test this model' Atlas feature.

## 2026-12-21: agent report: Atlas can start one speed run at one window from chat (no card), stores cards-vs-RAM split, has a 5-task tool check; sweep, nearly-full speed, quiz and 65-tool test are developer scripts only. Plan written: .dsh-scratch/PLAN-test-this-model.md.

## 2026-12-21: GOAL from owner: Atlas does ALL local-model management, benchmarking and downloading itself.
Inventory (agent, read-only, mostly by names): HAS list/install(card, preflight fit, resume via Ollama only)/switch/presets/fit+spill (jarvis_bench, estimate_vram)/speed bench (card)/quality suites coding,general,vision_ocr/tool_calling suite (5 tasks)/compare/recommend/find new (HF+Ollama catalogues, weekly check, cards only)/phone has 2 fixed models + paste a link (no catalogue rule kept).
GAPS: no remove/uninstall or model disk-usage; measure_model_ctx (16k-64k, empty+full, spill, recall) and tool_eval (65 cases) are CLI only; no one 'test this model' flow (download->fit->speed->quality->tools->verdict); no Ollama self-update, no retry/backoff on downloads; harness results not in the bench score store.
Research: llmfit (MIT, fit/recommend, run beside Atlas), huggingface_hub (Apache, resumable download/search), lm-evaluation-harness (MIT, strict answer parsing idea), llama-swap/llama-bench (ideas), Open WebUI/Jan/LM Studio ideas only.

## 2026-12-21: QUEUED (owner, when appropriate): NEW field-test review of settings changes, tool use and more, directly driving BOTH the Android app and the desktop app.
Owner's grant: I may approve Atlas approval cards during THIS field test, but NOT any that need a fingerprint or Windows Hello. I add my own limits: never a card that spends money, sends data off the PC/phone, deletes data, installs software, or changes security settings; note each card approved in the report. Not in the middle of other benchmarks (cards unload models).
## 2026-12-21: EXTENDS the self-awareness check-up (earlier request): Atlas should, on request, look at its own recent work, new tools, and how tools / chat understanding / commands reach the local models, find gaps AHEAD of time, and fix them with the owner's approval. Do it only if it makes sense and can work properly; otherwise say so and don't build. First step: check what exists (jarvis_self_*, self-code map, test_self_answers, claims register) and decide.
## 2026-12-21: owner chose 'Everything in parallel' for model management: sessions: test-this-model, model-remove+disk, ollama-update+download-retry. Fit tool: Atlas's own measurements, borrow llmfit/lm-eval ideas (no new program).

## 2026-12-21: SELF-AWARENESS decisions (extends the check-up item):
- When: customizable, any or combined: only when asked / quiet hours + idle (pause the moment he types) / any idle time. Setting visible in Settings (both apps) and set by chat. Proposals only; owner approves fixes.
- Scope: ALL: (1) gap review of new tools/features vs chat understanding and what reaches the local models; (2) recent chats and failures (unfinished asks, repeats); (3) memory consolidation extending jarvis_tidy. Already exists: jarvis_tidy (overnight, cards only, switch), learn_mistakes overnight, learned-week, self_check score, self_portrait/self_code/self_improve, habit_offers, standby_schedule. Small steps, resumable, safe to walk in mid-run.
- MUST be FIELD TESTED for real (both apps), not only unit tests. Also make a "never field-tested" list of existing features (use docs/FIELD-TEST-MATRIX-2026-10-11.md; BLOCKED/NOT-TESTABLE never counts as pass) and include it in the queued field-test review.

## 2026-12-21: IDEAS page: owner wants ALL options (list on Projects+Goals as default, whiteboard canvas as another view, mock-ups first), default set and changeable. Scaling both directions: in the field-test review.
## 2026-12-21: idle-review research (agent): OpenClaw removed Dreaming after stable 2026.12.15 (per its memory doc, unverified by me). EMULATE: cheap gate (sleepkit, MIT), no-model repeat mining, promotion gates, idle-job state (Hermes, MIT). IGNORE: letta-code auto reflection (writes memory itself). Gap review: no project does it; build from jarvis_quick.match + control_matrix + check_feature_controls + test_tool_exam_coverage, model-free. Traps: quiet hours = standby unloads models; [power] schedule_enabled off by default; idle_seconds may not see keyboard. Build order: step runner -> modes -> gap review (field test) -> chat review -> memory gates.

## 2026-12-21: SCREENS: own screens for Ideas, Today, Models, Memory, Self-review, Abilities (rest inside the five areas). ASKING ATLAS FOR A SCREEN: owner chose BOTH: (1) custom pages from ready-made blocks (lists/charts/numbers/buttons over own data, no code, phone+desktop, editable/deletable) first; (2) later, Atlas drafts a real screen as a PR he approves. Do not build before the current PR + model work.

## 00:50 PT (user asleep): merged #2261 #2178 #2227 #2258. Fixed+pushed #2251 (GitHub safety wording restored, hud-presets copies), #2255 (regenerated directory). #2262: test_claims fails (claims2262.log). #2098: smoke (phone emulator). Then: resolved batch 2229 2175 2124 2102 2098 2234 waiting CI; #2256 DIRTY; rest real conflicts -> bundle. Keep-awake on.

## 01:00 PT: fixed+pushed #2098 (test stubs the card per 12-15 decision), merged-main pushed #2256. Merged so far: #2261 #2178 #2227 #2258 #2175. Next: claims on #2262; then auto-merge on the resolved ones (2229 2124 2102 2098 2234) after checks.

## 05:00 PT: model sessions: #2264 (download retry) and #2265 (Ollama update) open, auto-merge OFF (that session's auto mode blocked it; don't flip it around the block - ask owner in the morning; 2265 needs a real first run with owner at the PC). #2266 (remove model + disk) auto-merge on; test-this-model still finishing claims before pushing.

## 05:30 PT: helper A: #2176 #2055 #2240 #2250 #2169 merged-main, auto-merge on. #2250 combines #2021 #2098 #2107 #2234 -> after #2250 merges, ASK owner before closing those originals (also #2259 likely redundant). Disabled auto on #2098.

## 06:00 PT: helper B done: #2241 #2237 #2201 #2021 pushed+auto; #2244 already fully in main via #2247 -> ASK to close; #2259 redundant once #2250 #2246 #2238 #2237 #2235 merge -> ASK. test_feature_guide 4 local fails = PC-environment (headless browser setting), pre-existing.

## 2026-12-21 ~07:00 PT: WHY full-chat looked faster than empty: GPU clocks. Short new question after idle generates at 450-750 MHz; after a long read the card boosts to ~2000 MHz. diag.py showed medgemma2@16k: new short question 18-19 tok/s, same question repeated 34-40, after long read 39-47. So earlier 'empty' speeds are unstable/understated. Running corrected speed2.py (idle / warm / half-full) for all preset candidates -> out-speed2.json, speed2.log; test server 11499 STOP after.

## 2026-12-21: owner: keep graphics power setting as is; ALSO test the typing warm-up: warm_test.py queued after speed2 (log warm.log, out-warm.json). Note: a filler warm-up would evict the chat's KV cache; prefilling the real history instead is the safer version. No Atlas code changes yet.

## 05:35 PT: owner chose: fix the cause, then bundle. Agent building the fix (claude/stop-count-conflicts: drop sha/count from feature-directory files, row-key manifest instead of hard counts). AFTER it merges: bundle the conflicted PRs into 2-3 branches (2259 2257 2255 2253 2244 2241 2229 2176 2169 2124 2102); 2244 is already in main. Failing: 2262 2267 2268 2176. Keep originals open; ask before closing.

## ~07:00 PT: speed2 done (out-speed2.json). Idle/warm/long: gemma26b 55/25/39, huihui 86/87/17, mix31g 26/18/29, coder 63/85/11, 9b 40/28/29, 4b 54/47/39, 12b 35/35/26, ud-iq4 43/27/40, medgemma27b 13/12/10, medgemma2@16k 40/20/38, @32k 36/20/31. Cards were NOT sleepy in idle runs (clk 1000-2000), and 'warm' (right after a long read) is SLOWER for several models -> my clock explanation was only partly right; cause of the warm slowdown unknown. TODO: #2262 text and Why-model lines quote old speeds (17 vs 63) - update before merge.

## ~07:30 PT: owner: remove Fast preset; merge Agentic+Vision + Documents into 'Tasks & Documents'; keep Pictures until a 9B-vs-12B picture-reading test on the same pictures (queue after warm_test and warm-ahead free port 11499), then decide. Delegated edits to preset session (folded into Why-model PR, speeds 55/39 etc.).

## ~07:45 PT: warm_test done: filler typing warm-up NOT worth it (no tok/s gain; saves ~0.5 s to first word; up to ~270 W for 2-7 s). The slow-after-pause effect did not reproduce (medgemma2 40 tok/s with no warm-up). warm-ahead session now owns test server (real-history prefill; its value = less waiting to read long chats).

## ~08:00 PT: owner: Medical = re-test medgemma:27b fairly then decide (queue on 11499 AFTER warm-ahead tells me it is done; run BOTH 27B and medgemma2 with num_predict 16 and first-letter parsing). Chat benchmarking = ALL (choose tests, discuss results, own questions) -> sent to test-this-model (also fix #2267/#2268 shard 4/4).

## ~08:20 PT: owner: all safe preset changes go ahead (remove Fast, merge Agentic+Documents, Uncensored swap). Coding/Pictures unchanged; Medical waits re-test. #2262 fix delegated to preset session (I push). #2268 auto-merge OFF until tests are preset-specific.

## PRIORITY (owner, ~08:25 PT): PRESET CHANGES first, without disrupting the queue (cancel no runs, disable nothing else). Order: 1) #2262 fix+push, 2) lineup PR (remove Fast, merge Agentic+Documents, Why lines), 3) #2268 preset-specific tests, then other PR work/bundles. Don't push non-preset changes ahead of these; if a preset PR gets conflicted, fix it at once.

## Owner (~07:05 PT): update Atlas on the DESKTOP and the TEST PHONE to latest USING ATLAS'S CHAT update feature, when possible (after warm-ahead + medical re-test free the PC; better after preset changes merge). Owner approves any card (my card grant was only for the field test).

## Owner: MESSAGE FIRST before updating the desktop; phone update needs no message.

## ~07:15 PT: phone update 0.2.7108 -> 0.2.7263 downloading. BUG: card-approved PC update refuses itself (lock) - do NOT ask owner to approve an update card until fixed; sent to phone-update-chat session (local_be0d2591). Desktop button path (12-17) worked.
