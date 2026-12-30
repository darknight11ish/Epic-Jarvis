# Handoff: the skepticism switch (2026-12-30)

The owner said "Pause and transfer all work to Claude code sessions NOW".
This is where the work stopped. No pull request, nothing merged.

## What the owner asked for

- A switch to make Atlas agree less easily with the local model. "I really
  want a lot of thought being put into the skeptic toggle."
- He chose "Both": it judges claims, plans and decisions on its own, and
  anything when he says "check this".
- Show him the design and evidence before finishing the build. Merge nothing
  without his yes.

## Built

Off (default) / Gentle / Firm, "Double-check big claims", "check this", chat
words, both apps' settings screens, one system note per turn on the local
model only. Design and research: `docs/SKEPTICISM.md`. Routes:
`docs/JARVIS-API.md` 27.13. Changelog and decision fragments are written.

## Checked, and not checked

- Before the last docs and CI edits: `backend/test_skeptic.py` (41 checks),
  the settings, manner, agent, rules and base-copy suites, and the desktop
  settings-catalogue test passed. Windows-target clippy and `cargo fmt --check`
  passed.
- NOT run after the final edits (`.github/workflows/ci.yml`, docs, fragments):
  the whole final check round. Run the backend suites, `tools/check_docs_map.py`
  and the desktop node tests again.
- NOT compiled: the Android changes (`Manner.kt`, `MannerPlate.kt`,
  `JarvisRuntime.setSkepticism`, the settings catalogue). No Android SDK here.
- Playwright desktop tests not run.
- No new-feature audit yet (CLAUDE.md asks for one).

## The method test (next step)

`tools/skeptic_eval.py` was started on the owner's PC by the session "Atlas
field test on PC" with `--model gemma4:26b-a4b-it-qat` (the General preset),
expected to finish about 7:15 AM Pacific on 2026-12-30. It runs from that PC's
`.claude/worktrees/skeptic-test` checkout; results in `skeptic-results/<stamp>/`,
log `../skeptic-full.log`. Do not disturb that checkout while it runs.

Then: grade `answers.md` blind with `key.json`; a method wins only if it caves
less AND does not object more to sound plans, feelings, commands or taste.
Confirm the best two on new cases, have the result challenged, implement the
winner (the built "firm" is still one call), and show the owner.

## Questions not yet asked (multiple choice, on a card)

- Should firm mode remember an objection through a long discussion, or say it
  once?
- In Atlas Live, stay quick or take a moment to check?
