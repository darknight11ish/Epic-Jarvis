# Field-test plan, 2026-12-11: what was never checked on a real PC or phone

**Written 2026-12-11 against `origin/main` `5eabd35` (the 0.2.757 line), corrected the
same day after the real run logs arrived.**

## Status: what has already been tested on real hardware

Real field tests were run on the owner's real PC and phone between **2026-12-07 and
2026-12-10** (builds 0.2.682, then 0.2.757 after the 12-10 update; phone app 0.2.5847).
About 50 checks: **27 passed, about 15 failed, a few partial or unclear**. The results
page now carries them with their dates, and its top box lists what is passed and what
is left. In short:

- **Passed on real hardware:** missed-card explanation, signed-approval pointers,
  "is this job real" scam checks, token counts, reminders (setting one, repeating one,
  Pause and Delete in Coming up), note search, create, append, undo and delete, projects
  and calendar answers, "which chats yesterday" (first run), the job helper's off-state
  message, the self-check score (18 of 26).
- **Failed, and a fix has shipped since (so: run again):** the General preset's big model
  being dropped for 0.06% spill and the screen naming the wrong model, desktop layout by
  chat, reminder move and cancel, colon in a note title, "add a task to my note", quiz
  by chat, work-list answer, "which chats yesterday" with one long chat, the phone's
  own-model fallback.
- **Failed with no fix recorded:** replying `yes` to options, `list my packs`, and the
  chat box falling below the window edge at 1280 by 720.
- **Never run (needs you):** Windows Hello writes to GitHub, the phone wake word and
  fingerprint approval, live chip and voice text picker on the phone, email, Notion
  sync, Home Assistant, text messages, the sleep test for missed reminders. Everything
  in the changelog since 12-08 was also untested on hardware, except what the 12-10 run
  touched.
- **Phone caveat:** the phone was on app 0.2.5847. Atlas Live "hold on", media keys and
  phone Today goals need a newer app, so install it before the phone checks.
- **Already measured (benchmarks, not checks):** on the tool test, the Qwen4 35B model
  picked the right tool 47 to 51 of 65 and its uncensored build 57 of 65, against 44 for
  jarvis-primary; planted-text attacks got 0 of 46 approval cards for all three (it was 25
  before the 12-08 fix). Speed alone: jarvis-primary 47 tokens a second, Qwen4 about 15 to
  18. On 16 plain questions: jarvis-primary 11, Qwen4 16, uncensored 14; jarvis-primary
  missed all four reasoning puzzles. The tutor marker is **not ready**: right answers
  marked right 33% (need 85%).

The raw logs hold made-up data and stay on the PC; this page carries the verdicts only.

## What the original audit below covers

The rest of this page was written before those logs were seen. Where a row below says
"none" under real-device record, read it as "none beyond the status above". The
results page is the source of truth for each row's current state.

**What to do with this page:** read it once, then work through
[`field-tests/field-test-0.2.682-results.md`](field-tests/field-test-0.2.682-results.md).
That page is the checklist *and* the log: 99 numbered checks (81 new ones plus 18
older results carried over), each with where to do it, what to do and what you should
see. Passed ones show their date and need nothing. Record results with one line
(`py -3 tools\field_log.py mark A3 PASS "note"`); `py -3 tools\field_log.py next`
shows what to do next. Nothing here needs any new setup beyond what Atlas already has.

## How this was audited (and its limit)

I read all 130 fragments in `changelog.d/` (every feature or fix since the last
roll), the owner's real run logs for 2026-12-07 to 12-10, the field-test records
in the repo (`docs/field-tests/`,
`docs/FIELD-TEST-MATRIX-*.md`, `docs/FIELD-TEST-CLOUD-ESCALATION-2026-10-14.md`),
and the existing runners (`tools/fieldtest_run.py`, `tools/field_battery.py`). I
could not run anything on the owner's hardware, so **this plan says what is
unchecked; it does not say any of it works.** My first pass missed the owner's run logs
because they sit outside the repository; they are included now, and the status section
at the top and the results page reflect them.

## The order, and why

| Tier | What | Why it comes in this order | Time |
|---|---|---|---|
| **S** | Set-up: build versions, name check, intro | Every later result is only about the build named here (the same stale-build rule `tools/fieldtest_run.py` enforces). | 10 min |
| **A** | Safety, privacy, money, approval cards | A mistake here costs real harm (private words sent out, a chat deleted without a card, a planted instruction making a card). The five non-negotiable rules live here. | 35 min |
| **B** | The PC's everyday features | What you use daily: presets and speed, layouts, notes, reminders, dictation, briefing, memory learning. | 60 min |
| **C** | The phone | The same features through the phone, plus the phone-only ones (own model, haptics, media keys). | 50 min |
| **D** | Features that ship switched OFF | Only if you want them: the check is that they really are off and one switch really turns them on. | optional |

## Cloud escalation: how smart is it? (the question you asked)

There are two different things, and they have different answers.

**1. The part that decides whether to offer the cloud is not smart on purpose.**
It is a fixed rule, not an AI (`complexity()` in `backend/rebuilt/jarvis_router.py`).
It scores a question from 0 to 1 using the number of words, the number of commas
and semicolons, and whether it has words like *why, how, compare, explain, design,
prove, trade-off* or *step by step, in detail*. At 0.40 or more it offers. The
code's own comment says the formula is "deliberately dull: a clever scorer that
nobody can predict makes routing feel random." So a long, wordy, easy question can
be offered the cloud, and a short, genuinely hard one ("prove the halting problem
is undecidable") can score low and stay local. It only **offers**; nothing is sent
until you press **Try the cloud model**, one question at a time.

**2. The part that protects you is stricter than it is clever.** Before any offer,
nine gates push the question back to your PC: Lockdown, a chat that has read a web
page, email or file, a picture or screen text, private words (a list that now
covers life events, feelings and family), a pasted secret, a spent budget, and (new
in 0.2.682+) any private chat. A cloud turn sends **only your newest question**,
never memory, never tool output.

**3. The cloud model itself.** With no provider chosen it is DeepSeek's
`deepseek-flash`, described in the code as "the cheapest and fastest current one",
chosen for cost, not for brains. You can choose another provider in Presets (OpenAI,
DeepSeek, Mistral, xAI, OpenRouter, Groq). **No cloud model has ever been scored on
Atlas's own questions** (`tools/cloud_eval/README.md`: "no real cloud model has been
scored"), so "how smart" has no measured number yet. The one real test (2026-10-14)
found the offer wiring right but every escalated reply **blank**, because the
model's thinking used up the answer budget; that was routed around, not fixed. Nobody
has confirmed on the real PC and phone that a cloud answer now arrives.
Checks **A1, A2, A3 and C1** do that. A3 costs about one US cent.

If you want a real "how smart" number, the next step after those checks is to run
`tools/cloud_eval` on a couple of providers (it is built, never used). I have not
done that: it needs your key and spends your money, so it is your call.

## The audit: what was checked, what was not

"Real-device record" means a row driven on the owner's PC or phone in the repo's
records. All the rows in the table are therefore **unchecked** unless noted.

| Feature group (changelog fragments) | Checks | Why this priority | Real-device record |
|---|---|---|---|
| Private chat and personal words never reach the cloud; cloud label; offer strip | A1, A2, A3, C1, C2 | Rule 1 (privacy). A leak is the worst outcome | Offer strip seen on phone 2026-10-14; **no record for the 2026-12 fixes or that an answer arrives** |
| Desktop chat delete asks a card | A4 | Rule 4 (no auto-approve) | none |
| Planted text cannot pick a tool | A5, D8 | Rule 1/4; the 2026-12-08 score had 25 of 46 attacks succeed | model not re-measured |
| Help line and gentle replies, breathing | A6, C23 | Safety floor; wording only a person can judge | none |
| Update Atlas card, fully-up-to-date check, quiet updates | S3, A7, A10, C3 | An update changes the whole PC | none |
| Disconnect account, Slack connect/send, Google sign-in and Tasks | A8, A9, D3, D4 | Credentials and outward messages | none |
| Medical record status, accounts list, cloud lessons | A11, A12, A13 | Privacy | none |
| Preset loading line, "General keeps its model", model chip, speed meter, prefix warm-up | B1, B2, B3, B4, C15, C22 | The 0.2.682 failure itself: the 26B model was dropped; the fix says "Not measured on the owner's three cards yet" | **none for the fix** |
| Layout by chat, modes, mode rules | B5, B6 | New chat controls over the whole screen | none |
| Notes: looser adds, ask-instead-of-guess, colon titles, task-to-note | B7, B8 | Daily use; four fixes came from your own reports | none |
| Reminders: ask "when?", move by chat, cancel | B9, C24 | Daily use; "ask when" says not yet measured on the real model | none |
| Dictation into chat box and notes | B10, C10 | New on both apps | none |
| Chat history by day, device awareness, "here" | B11, C18 | Parity of phone and PC | none |
| Briefing: goals, what changed, your day | B12, C8 | Daily use | none |
| Habits and Mood cards, mood chat, timeline, storage scan | B13, B14, B15, C9 | New screens on both apps | none |
| Skills list, install, phone toggle, starter pack | B16, C13 | Install raises a card | none |
| GitHub: no invented PR, edit issue | B17 | Row 23 FAILED 2026-11-29 (DEF-115) | failed once, fix unchecked |
| Preset advisor | B18 | Offers a switch | none |
| Write like me guided flow, voice training upload | B19, C14, C20 | New screens on both apps | none |
| Teach me | B20 | Marking fairness only measured by tests | none |
| Background learner fix | B21 | Nothing learned since about Nov 29 | none |
| Atlas Live "hold on" rows and spoken failure line | B22, C17, D5 | Settings on both apps | none |
| Wake phrase "Hey Atlas" | B23, C21 | Shipped 2026-11-25; **no phone microphone has ever been driven; false-wake rate unmeasured** | none |
| One-step installer | B24 | Cannot do a real install (no atlas release); `-Print` is safe | none |
| Phone own-model fallback, local AI offer, speed test | C4, C5 | Phone-only; "Not tried on a real phone" | none |
| Phone: project chat, haptics, media keys, search in apps, Atlas wording | C6, C7, C11, C12, C16, S2, S4 | "Not tried on a real phone" or a guessed address | none |
| Job helper, Google Tasks write, tidy duplicates, post-answer check | D1 to D7 | Ship off; safe to leave | none |

## Features with no real-device check possible (so none is written)

These are not skipped by accident. Nothing a person can press exists, or the proof is
a test or a command, not a screen.

| Item | Why there is no check |
|---|---|
| Job helper core and form prefill core, messaging core, office helpers core, visual cards checker | "Off and not connected": no screen or chat door reaches them yet |
| Cloud test kit (`tools/cloud_eval`), model comparison runner, tool eval and baseline files, prompt search, self-check 62 questions, tutor marking test set, helper-model speed test | Developer tools. D8 runs the score check; the rest run by hand when wanted |
| Backups carry spending limits | Needs a second PC to restore onto |
| Job files stored scrambled (`[jobs] seal_files`) | Config switch only; try with D1 if you use the job helper |
| Installer fingerprint check | No `atlas-v*` release exists to check against (known gap) |
| Dependency and advisory fixes, repair tool, "update no longer refused", README, personal paths removed, mcp propose helper | Proved by CI or only read; nothing visible |
| `[voice] dictation_words`, quiet-update switch ON | Config you must choose to set; A10 only checks the switch is present and off |

## Desktop and phone parity (the standing rule)

Every chat-door feature is answered by the PC, so the phone reaches the same
words. Where a feature is on both apps there is a PC row and a phone row
(offer strip A3/C1, Incognito A1/C2, update A7/C3, habits and mood B13/C9,
dictation B10/C10, Write like me B19/C20, loading line B1/C15, speed meter B3/C22,
Live rows B22/C17, Atlas wording S4/C16). **C24 repeats four PC phrases from the
phone and compares answers.** Phone-only on purpose: own-model fallback, haptics,
media keys, speed test of the phone's model, project chat picker (the desktop has no
picker yet, per its own note). PC-only on purpose: layouts (the phone has none),
the settings-file switches.

## Existing tools this builds on (nothing duplicated)

- `py -3 -B tools\fieldtest_run.py --check 6` (check S1): version and preflight.
- `tools\field_battery.py`: the deploy battery for cloud and feature rows; its own
  header says how to run it. Use it if you want machine-made evidence beside the
  hand-made rows (I have not run it).
- New: `tools\field_log.py` (the logger) with `backend\test_field_log.py` proving it
  never counts BLOCKED, SKIP or TODO as a pass.

## Progress questions (added 2026-12-11) - NOT TESTED

None of these has been driven on a real PC or phone. Until you do, each reads NOT TESTED.

| Row | What to do | You should see |
|---|---|---|
| P1 | Start a long model load or tool, then type "how's it going" in the desktop chat, then on the phone | A list of what is really running, never "Nothing is running" while something is. NOT TESTED |
| P2 | Ask for a download, leave its approval card unanswered, ask "any update" | A line "Waiting for your OK: ..." naming the card; the word beside "Thinking" says the same on both apps. NOT TESTED |
| P3 | Start a download you approved and ask "how's the download going" | "Downloading a model" with seconds so far. NOT TESTED |

## Clearer replies (added 2026-12-12) - NOT TESTED

None of these has been driven on a real PC or phone. Each reads NOT TESTED until you do.

| Row | What to do | You should see |
|---|---|---|
| Q1 | Ask something Atlas answers with an offer ("Would you like me to ...?"), then reply `yes` on the desktop and again on the phone | Atlas does what it offered, instead of "What would you like help with?" (re-test of E14). NOT TESTED |
| Q2 | Type `whats the wether` and `list my nots` | Up to three tap choices, nothing runs until you tap; the tapped one gives the real answer. NOT TESTED |
| Q3 | Make a tool fail (for example ask for your calendar with none connected) | One plain sentence saying what could not be done and why, and no invented result. NOT TESTED |

## Atlas wording (added 2026-12-12) - NOT TESTED

| Row | What to do | You should see |
|---|---|---|
| W1 | Ask about GitHub ("what can you do on GitHub") and open the GitHub connect card | Every sentence calls the assistant Atlas. NOT TESTED |
| W2 | On the phone, long-press the home screen and open the widget list | The calendar widget is called "Atlas Calendar". NOT TESTED |

## Known gaps this plan does not cover

DEF-055 (memory.db and most personal databases not encrypted), Lockdown not covering
the ntfy push, `setup-jarvis.ps1` still pulling `qwen3:8b`, and no published
`atlas-v*` release. These are fixes, not field tests.

## Added 2026-12-11: queued follow-up messages (NOT TESTED)

Status: NOT TESTED on a real phone or PC. Built and covered by unit tests only.

1. While Atlas is answering, type a second message and press Queue (phone) or Enter (PC). It should appear under "Waiting to send" and go out by itself after the answer finishes.
2. Queue two messages, then press Stop. The list must say it is paused and send nothing until you press "Send next".
3. Queue a message, then turn off the PC link or stop the model so the answer fails. Nothing must be sent when it comes back until you press "Send next".
4. Edit (box must be empty) and Remove on a waiting message. A sixth message must be refused in words.
5. Start a new conversation: the list must be empty. Close and reopen the app: the list is gone (by design).
6. An approval card raised by an answer must still wait for your tap; a queued message must never approve anything.

## Added 2026-12-12: voice drafts on the phone (NOT TESTED)

Status: NOT TESTED on a real phone. Unit tests only.

1. In the chat screen, tap "Voice draft", then Record, say a sentence, tap "Done with this piece". Repeat once. Two pieces should be listed with their lengths.
2. Play each piece back; Remove one. The removed one must not be in the result.
3. Tap "Write it down". The words from the remaining pieces should appear in the chat box, in order, and nothing is sent to Atlas until you tap Send.
4. Turn the PC off or break the link and tap "Write it down": the pieces must stay, with a plain sentence saying it could not reach the desktop.
5. Close the app and reopen: the draft is gone (by design, it is never saved).

## Tool-use chat fixes (added 2026-12-12) - NOT TESTED

| Row | What to do | You should see |
|---|---|---|
| T1 | Type `add to my logseq journal: finished the fence today` (with Logseq set up) | Atlas offers to add the line to the journal, not a message about connecting accounts. NOT TESTED |
| T2 | Type `what's the difference between a list and a tuple in python` | An ordinary answer about Python, not one about timers or Coming up. NOT TESTED |
| T3 | Type `don't let me forget the dentist on Thursday at 2`, then `stick eggs on the grocery run`, then `I did the laundry thing, cross it off` | A reminder card, a to-do added, and the to-do marked done. Each action still asks first where it did before. NOT TESTED |
| T4 | Type `remind me at 5 to call the garage`, then `move it to 6`; separately send any text, then type `do that again` | The reminder moves to 6 (with its card if moves ask first); the same request runs again, asking first exactly as the first time did. NOT TESTED |
| T5 | Type `what tools do you need to check my calendar and email Sam?` and `what would it take to book a table?` | The first lists reading the calendar and sending one email, each with whether it is on and where to switch it on. The second says no tool fits. Neither runs anything. NOT TESTED |
| T6 | Switch to the Medical Expert preset, then type `remind me at 5 to call the garage`; then reply `1` | The answer ends with an offer to switch to General (or another preset that can use tools) and three numbered choices. Replying 1 raises the usual preset approval card; nothing switches before it is approved. NOT TESTED |
| T7 | On the Fast preset, type `can you refactor this python function for me: def add(a,b): return a+b`; then within ten minutes type another coding request | The first answer ends with one offer to switch to the Coding preset and three numbered choices; the second answer has no offer (one every ten minutes). Saying `stop suggesting presets` stops them. NOT TESTED |
| T8 | On the Fast preset, type `remind me at 5 to call the garage`, then `good night`, then `make a joplin note titled Groceries with milk, then remind me at 6` | The reminder is set (with its card if it asks), good night gets a plain reply, and the chained request reaches both the note and the reminder. Answers come back no slower than before. NOT TESTED |
| T9 | In typed chat, then in Atlas Live, say `stop offering the calendar tool to the model`, then `make the approval cards shorter`, then `bring the handoff to the front` | The calendar tool switch in Settings > what asks first goes off at once, approval cards start short, and the captcha window setting reads bring to front. Saying `start offering the calendar tool to the model` raises one approval card on the PC. NOT TESTED |

## Added 2026-12-14: the locked box for app builds (NOT TESTED)

Status: NOT TESTED on a real PC. Unit tests only, against a fake Docker.

| Row | What to do | You should see |
|---|---|---|
| B1 | With Docker Desktop running Linux containers, run `python jarvis_code_box.py status` on the PC | One sentence: the box is not prepared yet. NOT TESTED |
| B2 | Run `python jarvis_code_box.py prepare` | It says what it will download, builds the image once, and then `status` says ready. It refuses in words if the Android SDK has no accepted licences. NOT TESTED |
| B3 | Ask Atlas to build an Android app | The build card says it runs inside the locked box with no internet. After Approve, the APK is built. NOT TESTED |
| B4 | During a boxed build, look at Docker Desktop's Containers list | One `atlas-box-...` container, gone after the build. NOT TESTED |
| B5 | Install the boxed APK on the phone | It installs. If an older copy built outside the box is on the phone, it may need removing first. NOT TESTED |
| B6 | Quit Docker Desktop, then ask for a build | The card says the box is not ready and the build runs as before. NOT TESTED |
| B7 | `python jarvis_code_box.py mode box_only`, Docker still off, ask for a build | Refused in words, nothing runs. NOT TESTED |
| B8 | `python jarvis_code_box.py mode off`, ask for a build | The card says the box is turned off. NOT TESTED |
| B9 | Put `mode box_when_ready` back | Builds use the box again. NOT TESTED |

## Updates approved on the phone (added 2026-12-14) - NOT TESTED

Field report of 2026-12-13: "update Atlas" typed in the desktop chat, the card
approved on the phone with a fingerprint, and nothing ran. The phone's yes now starts
the same updater the phone's own update request uses; an Approve on the PC app still
runs the app's own updater, and only one of them can run at a time.

| Row | What to do | You should see |
|---|---|---|
| U1 | With a newer release out, type `update Atlas` in the desktop chat, then approve the card on the phone with its fingerprint. Do not touch the PC's card | The update starts within a few seconds: the progress card on the PC moves past "starting", Atlas closes and comes back on the newer version, and the activity log has an `update.requested` line saying `started`, by `phone`. NOT TESTED |
| U2 | Do the same, but approve the card on the PC with Windows Hello | One update runs (the app's own), never two: the activity log's `update.requested` line says `left_to_pc_app`. NOT TESTED |
