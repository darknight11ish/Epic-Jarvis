# Hand-over: the glass themes (paused 2026-12-30, unfinished)

Moved to Claude Code sessions on the owner's words: "Pause and transfer all work to Claude code sessions NOW".

## What he asked
- "I want a true quality liquid glass with adjustable transparency as a UI theme in atlas. Make it look just like ios liquid glass"
- Of the first build: it "looks cool and should be kept and relabeled, but is not like the liquid glass of ios at all".
- Wanted with it: side-by-side critic comparison with iOS, a moving video, plain limits of Windows/Android. Off by default, nothing replaced. No progress pings.

## Where things are
- PR 2688 (branch `claude/project-thread-6nbw5r`, head 537e1032) holds the FIRST look only. CI was green. Unmerged, auto-merge off. Do not merge until he chooses.
- This branch = that head plus the unfinished second round. No PR.

## Done on this branch
- First look renamed "Aurora Glass" (mode `aurora`; the name still needs his pick: Aurora Glass recommended, or Glow Glass, or Soft Light).
- New "Liquid Glass" (mode `liquid`, desktop only): clear glass on bars/tabs/search only, stronger edge lensing with slight colour split, rim light following the pointer, and `jarvis-desktop/src/liquid-drop.js`: a draggable drop-shaped tab marker with spring motion.
- Settings row, chat settings (`liquid_glass`, new `aurora_glass`), phone key renamed to Aurora Glass, docs, changelog and decision fragments.
- Looked at screenshots in headless Chromium: the drop lenses its label and the settings search bends text under it.
- Passed after the last edits: test_app_setting_chat (111), test_settings_registry (2672), test_base_matches_repo (176).

## Not done
- Node tests NOT run after these edits (the run was stopped partway): liquid-glass, galaxy-panel (likely needs `liquid-drop.js` in its page-wide allowlist), css-vars, a11y, csp, motion, settings tests; `tools/check_parity.py`. Kotlin only compiles in CI.
- `tests/liquid-glass.mjs` contrast checks do not cover the new mode (`clearNav` range).
- Phone version of Liquid Glass (needs an AGSL bend).
- Critic comparison, video, final report, name card.
- Real Windows / Pixel check, frame rate and GPU memory: never measured.

## Limits to tell him
Windows: a web page cannot bend the desktop behind the Atlas bar or widget. No glass here adapts its light/dark to what is behind it, as Apple's does. Android: bending needs Android 13+ and is not built.

## Video method
Pause `document.getAnimations()` with id `lg-drop`, step `currentTime`, screenshot each frame, join with ffmpeg.
