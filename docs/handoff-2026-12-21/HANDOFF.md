# Atlas handoff, 2026-12-21 (~10:30 PT)

For a new Claude account or session taking over. Read this file, then `ATLAS-PROGRESS.md`
beside it (the full running record). Read the repo's `CLAUDE.md` before changing anything.
The person is the owner; use they/them. Plain words, short multiple choice, recommended option first.

Repo: `darknight11ish/Epic-Jarvis` (public). Product name: **Atlas** (never "Jarvis" in anything a person reads).
Older handoff: https://claude.ai/artifact/CCTRjQ3LMBsWd6tBUCjqWF (may not open from another account).

## 1. Do these first (priority order)

1. **Preset changes (owner: top priority, do not disrupt the queue).**
   - Approved: remove the **Fast** preset; merge **Agentic + Vision** and **Documents & Notes** into "Tasks & Documents"; **General Uncensored -> Qwen4 35B mix-31g** (#2262).
   - Unchanged: General (gemma4:26b), Coding (qwen3-coder), Pictures & Screens (keep until a 9B-vs-12B test on the same pictures).
   - Medical Expert: re-test medgemma:27b and medgemma2:26b with the same fairer answer reading, then ask.
   - Unfinished edits are in `wip/2026-12-21/preset-lineup`, `.../why-this-model`, `.../uncensored-qwen4`. Untested.
   - #2262 also needs: failing backend shards fixed; old speeds "17 vs 63" replaced with "after a pause 26 vs 86, long chat 29 vs 17".
   - "Why this model" 2-3 lines for every preset, both apps, one PR with the lineup.
2. **#2268 must test by preset** before merging (auto-merge is OFF): coding=coding+tools; general/uncensored=general+tools; medical=medical quiz; pictures=picture reading; tasks-documents=tools+long-document recall; speed+spill always; ask if no preset named; say which tests ran.
3. **Bug: a PC update approved from a card refuses itself.** `backend/jarvis_update.py` holds `update-in-progress.lock` and sets `JARVIS_INSIDE_PATCHER=1`, but `tools/update_backend.py` `acquire_lock` never reads it. Evidence: `_jarvis-logs/update-jarvis-2026-12-16-092811.txt` (refused by its own pid). Fix narrowly (only the lock holder's child passes). Until fixed, do not ask the owner to approve an update card.
4. PR queue (section 4).

## 2. Standing rules from the owner

- Merge PRs when all 7 required checks pass; `audit` is informational. Fix failures.
- Hold #2205 and #2167. Live cloud stack (#2208 #2218 #2219 #2220 #2221 #2226): merge only if the cloud choice is OFF by default and nothing leaves the PC or phone without a card; verify in code, else hold and tell the owner. #2248 (rename) goes LAST, then the repo rename.
- Ask before closing any PR.
- "You are responsible for all PRs, evaluate if they should still be merged, fix any failing tests, and merge when green."
- **Message the owner first before updating the desktop app.** Phone updates need no message.
- Do not disrupt local model benchmarks.
- A few percent of a model in system memory is acceptable if speed holds.
- Do not turn on NVIDIA "Prefer maximum performance".
- DeepSeek may receive this repo's code for GitHub coding escalation, secrets scanned out first.
- Field-test grant only: may approve Atlas cards that do not need fingerprint / Windows Hello during the field test (we also excluded money, sending data off the device, deleting, installing, security settings).
- No parallel work by auto-merging what another session's safety block left off: #2264/#2265 auto-merge is OFF for that reason; ask the owner.

## 3. Unsaved work, now on GitHub

Branches `wip/2026-12-21/<name>` hold snapshots of every uncommitted or unpushed piece on the PC
(32 branches). They are **untested** and have no PRs. To resume one:
`git fetch origin; git switch -c <new-branch> origin/wip/2026-12-21/<name>`.
The newest and most relevant:

| Branch | What it is | State |
|---|---|---|
| preset-lineup, why-this-model, uncensored-qwen4, pictures-48k-window | preset changes | in progress |
| test-model-choose | choose tests / discuss results / own questions by chat (PR 3 of benchmarking) | stopped by usage limit |
| warm-ahead-813a63 | read the real chat ahead while typing; must be measured before shipping, off by default | waiting on measurement + backend tests (email-send suite showed failures, cause unknown) |
| phone-update-chat-92c42a | "update my phone" from chat, plus the update-lock bug | stopped by usage limit |
| w2227 and older `feat-*`, `fix-*`, `chore-*`, `ci-*` | earlier sessions' leftovers, mostly likely already merged another way | check against main before using |

The phone-app size cut (publish arm64 only, saves about 19 of 60 MB; owner said yes) had
**not produced any files** when its session hit the limit: start it fresh.

## 4. PR queue

See `PR-LIST.md` beside this file (state at handoff; re-query with `gh pr list`).
- #2269 stops most repeat conflicts (row-name manifest instead of counts; feature directory drops sha/count). After it merges, resolve conflicted PRs by taking main's copies of those files and re-running `tools/gen_feature_directory.py`, then bundle related PRs into 2-3 branches (owner chose this).
- Ask to close: #2244 (already in main via #2247); #2021 #2098 #2107 #2234 once #2250 merges; #2259 once #2250 #2246 #2238 #2237 #2235 merge.
- #2228 was a stacked draft (retarget); review the other drafts and say finish or drop.
- #2265 (Ollama self-update) never tried for real; owner should be at the PC the first time.
- #2266 needs `apply-patches.ps1` then `tools/repair_live_backend_gaps.py` on the PC; the new tool test (#2267/#2268) also needs apply-patches.

## 5. Rename to Atlas (asked: status)

- #2248 (every visible word, the wake word, one wake detector) is open and **conflicting**; planned last so it does not collide with everything else.
- The GitHub repository rename to `The-Atlas-Project` has **not** been done. Do it after #2248 merges, then update links/remotes.

## 6. Benchmarks (2026-12-20/21)

Hardware: RTX 2060 12 GB + 2x RTX 2080 SUPER 8 GB, Ollama 0.40.25. Scripts and raw results are in `bench/`.
Speeds in tok/s: after 45 s rest / right after a long read / long chat.

| Model @ window | tok/s | on GPU | quiz (16) | tool picks of 65 (full/short) |
|---|---|---|---|---|
| gemma4:26b @32k | 55/25/39 | 96% | 16 | 42/57 |
| huihui qwen3-abliterated 30b @32k | 86/87/17 | 100% | 13 | 27/26 |
| Qwen4-35B mix-31g @32k | 26/18/29 | 100% | 16 | 57/58 |
| qwen3-coder-30b @48k | 63/85/11 | 100% | 15 | 45/50 |
| qwen3.5:9b @192k | 40/28/29 | 100% | 16 | 41/51 |
| qwen3.5:4b @192k | 54/47/39 | 100% | 14 | 39/51 |
| gemma4:12b @48k | 35/35/26 | 100% | 16 | 46/55 |
| qwen4 ud-iq4_xs @32k | 43/27/40 | 100% | 16 | 52/53 |
| medgemma:27b @32k | 13/12/10 | 100% | 15 | 0 |
| medgemma2:26b @16k / @32k | 40/20/38, 36/20/31 | 92/91% | 16 | 44/55 |

- MedQA 200 questions: medgemma27b@8k 130 (23 unreadable counted wrong), medgemma2@4k 148, @8k 146.
- The coding comparison used a general quiz, not real coding tasks: treat as untested on code.
- Muse Glimmer 1.5: quiz 10/16, ~10 tok/s, spills; no rerun needed.
- Earlier speed tables (before 2026-12-21) are unreliable. An early "sleepy card clock" explanation did not reproduce; the slowdown right after a long read is unexplained.
- A filler-text typing warm-up is not worth it (no tok/s gain, ~0.5 s sooner first word, up to 270 W).

## 7. Queued features (decided, not started unless said)

1. Field test of settings, tools, both apps and phone<->desktop scaling; list everything never field-tested. BLOCKED / NOT-TESTABLE never counts as a pass.
2. Self-review feature: modes chosen by owner (only when asked / quiet hours + idle, pausing while typing / any idle), in Settings and chat; reviews new tools vs chat understanding, recent chats and failures, memory consolidation; proposals only; must be field tested. Build order: step runner -> modes -> gap review (model-free, "Run now") -> chat review -> memory gates. Traps: standby unloads models; `[power] schedule_enabled` is off by default; idle_seconds may miss the keyboard.
3. Ideas page (all options; list on Projects + Goals by default, whiteboard view; show mock-ups first).
4. Own screens: Ideas, Today, Models, Memory, Self-review, Abilities (five-area layout Today / Talk / My stuff / Abilities / Settings). Asking Atlas for a screen: custom pages from ready-made blocks first, real-code screens via PR later.
5. Atlas runs all local model management, benchmarking and downloading (remove #2266, window sizes #2267, quiz/verdict #2268, flexible chat PR 3, Ollama updater #2265; downloads must resume #2264).
6. Phone vs desktop: one Today list, Help in one place, short approval cards on desktop, approval count in desktop bar.
7. Earlier: Motion setting + animations (styles "all of the above", start with option one, changeable by chat and Settings), tutorials (all options), AI-news updates (trusted sources, weekly + big news), voice typing, save chat to Obsidian + command matcher bugs, preset chat fixes and preset switching failing on Android, lesson feature (both options; sometimes cloud by choice), calendar suggestions, task offers, failures list, narrowing tool calls, photos (later).
8. "Make Atlas update the phone app from chat" (in progress, section 3).

## 8. Owner's open questions from this morning (answered in chat; verify)

Mic button queueing, today's Atlas chat review, safety against web/tool exploitation, and whether Atlas can
review a conversation, confirm what was wrong, fix it and open a PR. Findings are appended in section 9.

## 9. PC state

- Desktop backend 0.2.944 (commit f2556836). Phone app 0.2.7108 -> 0.2.7263 downloaded, **Install not yet confirmed**.
- A private test Ollama server may still be running on port 11499 (`bench/serve.ps1`); stop it when done. Coding lane 11450 starts on demand.
- Local checkout `Documents\Jarvis github\Epic-Jarvis-main` is on branch `claude/plain-help-text` (#2251).
- `test_feature_guide` (4) and `test_phone_authorized_update` (2) fail on this PC for environment reasons.

## 10. Findings from the owner's questions (2026-12-21, ~10:40 PT; code read, not run)

- **Today's Atlas chat (07:53, phone) failed** in ways worth fixing: "never mind, ignore this" repeated the old answer; it asked which repo although it is Atlas's own; it listed 20 open PRs (there were ~50) with no times or check status; a misheard "poll requests" lost the thread ("I don't see any active poll requests on your phone"). It never used `jarvis_pr_worker.py` (built for exactly this).
- **00:11:** "allow me to take screenshots in app" got an invented Android-settings answer. The app has its own "Allow screenshots" setting (`data/Security.kt`).
- **Mic:** no queueing by voice. While Atlas is thinking the mic is held; while speaking a press stops speech and listens (setting "Stop speaking when I press the mic"). Typed messages do wait their turn. Wanted: mic queues the next spoken message without disturbing the first.
- **Safety:** has `jarvis_injection` (sneaky-instruction patterns for web/file/email text), tainted-content tracking, approval cards, `jarvis_egress_gate`, `jarvis_file_guardian` (undo file changes), `jarvis_paste_guard`, a Python sandbox and skill scanning. **No virus scanner of its own** (relies on Windows Defender, not verified running). Pattern tables cannot catch every trick. Not red-team tested.
- **"Review this conversation and fix it"**: does not exist. Only right/wrong marks (`jarvis_feedback`). Pieces exist: saved encrypted history, `jarvis_pr_worker`, GitHub coding escalation. Proposed: pick a conversation or part -> Atlas states what it thinks went wrong and what should have happened -> owner confirms -> drafts a fix -> one card -> pull request (secrets and private chat text kept out of the public repo).
- Phone update: first download failed (connection lost); retry in progress, **not installed yet**.
