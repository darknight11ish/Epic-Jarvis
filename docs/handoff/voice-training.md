# Handoff: Atlas Live without voice training (paused 2026-12-30)

Branch `claude/handoff-voice-training`, cut from `main` at f9457cd4. **Unfinished. No pull
request, no auto-merge, nothing merged.**

## What the owner asked

"A user shouldn't have to train their voice to use atlas live but it should be heavily
recommended with occasional reminders and why once and a while." Keep every approval and
private or risky action behind a tap or the existing lock; voice alone approves nothing.

## Before this change

Live refused to start without a voice print for that microphone plus the voice-ID model, in
"only me" mode (`jarvis_live._default_voice_ready`). A phone Live started from an unlocked
phone already ran no per-clip check (`voice_check_needed`, 2026-11-03).

## What is built

- `jarvis_live.py`: an untrained session when there is no print at all (button, tray or
  hotkey only; phone only when unlocked). Status `untrained`, `untrained_words`, `reminder`,
  `voice_reminders`; command `{"do":"voice_reminder","action":"dismiss"|"off"|"on"}`.
- `jarvis_speech.py`: no voice check; reply `unverified_voice`; nothing private or
  remembered read aloud; no errand; words hashed, never noted as a checked voice.
- Chat turn marked `voice_unverified` (`jarvis_private_chat.py`, `jarvis_quick.py`): existing
  "not your own words" card rules apply, off the cloud, no trusted window, GitHub write grant
  or web-search grant (`jarvis_agent.py`). Phone audio stream and Gemini relay refuse.
- Phone: warning and reminder buttons on the Live screen; its "read remembered answers aloud"
  setting ignored for these clips; Live ends when the phone locks.
- Desktop: the same warning and buttons in the Live strip (`main.js`, `index.html`,
  `live.rs`).
- Docs, feature list, help text, `decisions.d/` and `changelog.d/` fragments, twins copied.
- New test `backend/test_live_untrained.py`.

## Checked and not checked

- Passed: `test_live_untrained.py` (33), `test_live.py` (476), `test_live_ready.py`,
  `test_schedule.py`, `test_chat_log.py`, `test_live_errands.py`, desktop Rust
  `cargo fmt --check` and Windows-target `clippy`.
- The full backend run (`backend/run_suites.py`) was stopped part way for the pause. It had
  shown `test_ai_news.py`, `test_attached_file.py` and `test_apply_outcomes.py` (a skip) as
  not passing. Not looked into; not compared with `main`.
- Not run: Android compile and unit tests (no SDK here), `cargo test`, the Playwright part
  of `jarvis-desktop/tests/jarvis-live.mjs` (no browser could be downloaded).
- Nothing tried on a real device.

## Left to do

1. Run the full backend suite and fix failures; check `test_self_code.py` accepts the new
   test file.
2. Check whether `backend/jarvis_rules.py` needs a line for this rule change (CLAUDE.md).
3. Audit per CLAUDE.md "Every new feature gets its own audit" (a first adversarial review
   was done on the design, not on the finished code).
4. Open a pull request with auto-merge off, after the owner's answers below.

## Choices Claude made that the owner has not decided

1. Reminder: at the first untrained session, then at most once a week.
2. Start: a button, tray or hotkey only; never "Hey Atlas".
3. Phone: only while unlocked, and Live ends when it locks.
4. Private answers (mail, calendar, remembered facts) show on screen, never read aloud.
5. No cloud for untrained Live: it stays on the PC.
6. Timers, reminders and to-dos by voice are refused until trained (type them instead).
7. Looking things up on the web or switching lights asks with a card first.
8. No separate switch to turn untrained Live off altogether.

## Known gaps to tell him

- Anyone near the microphone, a TV included, can talk to an untrained Live, have it show
  private things on screen, and repeat aloud what the chat already holds.
- Found by the reviewer, not verified here, and older than this change: with hands-free on
  and the voice check in "anyone" mode, any voice may answer an approval card
  (`jarvis_handsfree.answer`). Worth checking first.
