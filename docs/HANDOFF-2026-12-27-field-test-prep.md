# Field-test prep: results and short desktop checklist (2026-12-27)

Paused by the owner on 2026-12-27. Nothing here was run on his PC or phone.
The full field test (rows such as LIST:P2, RUN:B1) is in section 8 of the
2026-12-26 handoff, `ATLAS-HANDOFF-2026-12-26.md`.

## 1. Cloud results on batch 3 (#2558, commit 67b50b7f)

| Check | Result |
|---|---|
| Desktop screen tests (394 files, headless Chromium) | 385 passed, 5 failed (below), the rest are helper files not run |
| `cargo fmt --check` | passed |
| `cargo clippy` (Windows target, `--features bindings-export`) | **failed**; passes with fix 2 |
| `cargo test` | not run (cannot run in the cloud) |
| Phone unit tests | not run here (the Android SDK host is blocked). GitHub runs them |
| Backend suites | not re-run (the Dec 26 handoff says they already ran) |

### Failures to fix before the batches merge

1. **Batch 1 (#2531) only:** the GitHub "Jarvis client" build failed 2 of 5356
   phone tests (`FeatureDirectoryTest`). `FeatureDirectory.kt` is stale. Fix:
   `python3 -B jarvis-client/tools/gen_feature_directory.py`, commit that one
   file. Batches 2 and 3 already pass this generator check.
2. **Batches 2 and 3:** clippy says `constant PATH is never used` at
   `jarvis-desktop/src-tauri/src/welcome_setup.rs:39`. Fix: add `#[cfg(test)]`
   on the line above it (checked: clippy then passes).
3. **Desktop test `settings-words.mjs`:** "cards with no entry in
   settings-words.js: welcome-setup". Add that entry. Not yet fixed or retested.

### Four more desktop failures, not yet explained

Not compared against plain `main`, so they may be this cloud machine and not
the code: `bar-face.mjs` (a 404 while drawing the face), `bar-redesign.mjs`
(pressed mode button colour), `blockers.mjs` (Approve stays on screen with a
long quote), `hud-presets.mjs` (the PC's approval card flow). Run each on
`main` and on the batch to tell which.

Fixes 1 and 2 were sent to the merge-queue session. Fix 3 was found after
that. Nothing was pushed to any batch branch.

## 2. Short desktop field-test checklist, in priority order

**Before you start**

- The newest PC build is `desktop-latest` 0.2.1059, from `main` 934931fa. It
  does **not** contain the three batches, so rows about new Dec 26 features are
  SKIPPED-NOT-MERGED until they merge. The newest phone build (0.2.7870) is
  older still (`main` 8afd617).
- You approve every card yourself. Only something done on your real PC counts
  as a pass.

**Do these in order. Stop after any group if you run out of time.**

1. **Set up** (rows SET1-SET5): write down versions, update the app and the
   PC's Atlas code from the same commit, run
   `py -3 -B tools/check_installed_matches.py` (it should say they match), back
   up settings.
2. **Old failures** (RE5-RE8, RE11, RE13): one card per background check, no
   false "took too long", "Keep the animal still" saves, no crash, a web
   question works right after a restart, updating asks no admin box.
3. **"Hey Atlas" on the PC** (needs a microphone: RUN:K1, K3, WAKE:W12, LIST:HA1):
   the wake phrase reads "Hey Atlas"; say "Hey Atlas, what time is it" 5 times;
   leave a video on for 30 minutes and count false wake-ups.
4. **Atlas Live basics** (RUN:B1-B5, B10, B13, B14): a sum, a timer, a list,
   the calendar, talk over a long answer, "repeat that", "carry on".
5. **Cards and safety** (CTRL:C1-C8, OLD:A4-A6): computer control asks once,
   a spoken "yes" does nothing, it will not click its own Approve button or
   type a password, a planted instruction in a file is ignored.
6. **Everyday chat** (RUN:E1-E2, CALPREF:C1-C2, OLD:B9, OLD:E17): email,
   calendar choice, reminders, the chat box visible in a small window.
7. **New features already on `main`** (LIST:P21-P24, P15): no white bar after a
   restart, starts with Tailscale off, "New conversation" saves history, story
   desk, only new photos are read.
8. **After the batches merge** (rest of LIST:P rows): website logins, moving
   models, welcome setup, calendar changes, opening a program at a set time.

Record each row as PASS, FAIL, PARTIAL, BLOCKED, SKIPPED-NOT-MERGED or
NOT DRIVEN, with the PC version. For a FAIL, keep the log line from
`%USERPROFILE%\.openjarvis\logs\`. Fix nothing during the run.
