# Handoff: voice and Atlas Live (paused 30 Dec 2026)

**Unfinished. No pull request, no auto-merge. Do not merge as is.**
Branch: `claude/project-thread-slwyuv`, based on main f9457cd40.

## What the owner picked (all five)
1. Fix waiting in noise. 2. Block TV voices on unlocked-phone Live (narrows the
2026-11-03 "no check when unlocked" rule). 3. A microphone test. 4. Rename
"Best answers" to "Patient". 5. A test with his own voice, after 1-4 are on his
devices. Voice training stays optional (other work: claude/project-thread-sw863q).

## State
- Noise fix: written (`WakeClip.SteadyNoise` in WakeSpotter.kt, TurnEnd, SpeechRun,
  LiveService; `SteadyNoise` in voice.rs). Kotlin and Rust not compiled or run.
  SmartTurnTest `speech()` helper changed to a varying level, since a flat level
  now counts as noise.
- TV blocking: written (`radio_guard` in jarvis_live.py, both copies). With no
  voice print nothing is dropped. Clips under 1.2 s still pass. Wording updated on
  the card and phone switch. Still owed: a new case in test_voice_check_rule.py.
  test_voice_check_rule, test_live, test_live_wake_alone and
  test_base_matches_repo passed after the change.
- test_voice_contract: 9 failures after the wording change (generated JSON
  fixtures look stale; re-run the gen_*.py generators).
- Mic test and rename: a helper was writing these when stopped. **Treat as half
  done**: review every file, then run Python, Node and Rust checks.
- Owed: VoiceCheckRuleTest fixture message, parity check, docs/README.md count
  (this file adds a document), self-check by a second reviewer.

## Voice test for the owner (only once the above is merged and installed)
About 10 minutes, Atlas Live on the phone, his own voice. For each step ask two
short questions and one long one, and note: did it hear you, and roughly how long
until it answered.
1. Run Settings, Voice, "Test my microphone" in a quiet room; write the verdict.
2. Quiet room, phone on the table.
3. Fan running nearby.
4. TV talking, you silent for one minute (nothing should be answered), then ask.
5. From across the room, in a normal voice.
