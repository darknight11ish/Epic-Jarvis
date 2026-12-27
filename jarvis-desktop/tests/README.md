# UI tests

Over eighty test files (83 on 2026-09-28) that run the real frontend rather
than a copy of it, plus a screenshot harness.

They exist because this app has surfaces where being wrong is silent: a
contrast ratio nobody computed, a button pushed below a window clamp, a key
bound to the wrong decision. All three shipped at least once.

## Running them

Playwright is **not** a dependency of this package — it downloads several
hundred megabytes of browsers, and the first thing anyone does here is build
the app on Windows. Install it only when you want these:

```
npm i -D playwright
npx playwright install chromium
```

Then:

| command | what it checks |
|---|---|
| `npm run test:all` | the groups below, in order - not every suite. CI runs every `tests/*.mjs`; to do the same on Windows, in `jarvis-desktop`: `Get-ChildItem tests\*.mjs \| Where-Object { $_.Name -notin 'uikit.mjs','shots.mjs' } \| ForEach-Object { node $_.FullName }` |
| `npm run test:tokens` | no colour is welded into a component where a theme cannot reach it, and the `rgb(var(--hue-rgb) / a)` form actually resolves. The Python half needs no Playwright. |
| `npm run test:ui` | (among them `face-watchdog.mjs`: the faces' GPU watchdog, the animals' dimming and fallback pose, and the "Jarvis isn't connected" ring; and `face-pace.mjs`: the animals' resolution and frame-rate choices - Lower, Balanced, High and Maximum in the spec's, Settings' and the phone's words, Maximum traced at 2x2, the pick rule (90 is 72 on a 144 Hz screen), an animal resting at 60 or 30 and at the full rate while an idle happening plays, Auto's ladder down and its climb to Maximum, and the widget's face resting at all; and `animal-options.mjs`: the animals' sleeping Zs - on standby, never while not connected, following the head, one still z under reduced motion - "Keep the animal still" from Settings' Animal options (shared with the phone) to every face page, an old per-computer "on" kept until it has reached the PC, and an older PC's local-only switch, and the serious moment reaching the floating face; and `face-music.mjs`: moving to music - who asks to hear and when it lets go, everything it rests for, on the beat at 30, 60 and 120 frames a second) the HUD window served exactly as the packaged app serves it (Tauri's header CSP with its script hashes) and actually sending a message; then the audited ship blockers, each one a bug that shipped, and the IA findings — things that were unreachable and things that were not true; and `continuity.mjs`, which holds the desktop to the phone: the same three themes and names, Ember mapped to Reactor, one set of words for the link, and the face settings slow-down only; and `learning.mjs`, the right/wrong mark on an answer and the review cards that say what their buttons do; and `task-controls.mjs` and `notes.mjs`, Pause/Resume/Stop and Logseq/Joplin/Obsidian notes believing only what the PC reports, including which note apps it is set up for; and `provenance.mjs` and `history.mjs`, chat history on the PC: every turn says where its words came from (typed, pasted, clipboard, voice) and keeps saying it, and the Brain's History tab lists, opens and deletes one conversation at a time, with the switch that waits for its approval card; and `auto-learn.mjs`, automatic learning on the Memory tab: its two switches that wait for their approval cards (one raised on the phone too), the "Saved automatically" list with Forget and Load older, and the quiet "Jarvis remembered 2 things" line; and `erase.mjs`, "Erase the words" beside every Forget (on a forgotten fact too): it asks first, sends one id, is held on a stale link, and an erased fact shows only the date it was erased; and `forget-date.mjs`, Forget's and Reword's "when did this stop being true?" box: a date with no year is the latest one already past (not 2001), a future date is refused, and a refused answer asks again instead of dropping the confirmed Forget; and `memory-profile.mjs`, "Always keep in mind": its section with "N of 1,200 characters used" and Unpin, Pin beside every Forget, one fact per tap with no question, the PC's refusal in its own words, held on a stale link and hidden under Windows Hello; and `memory-used.mjs`, temporary chat and "Used in this answer": the mode only on a PC that has it, its marker and its one line, every question sent temporary and a new conversation each way, a PC that did not confirm it said plainly, "Remember: is off", and "Used 2 memories" opening those facts with Forget and Erase - asked first, one fact per tap, held on a stale link, hidden under Windows Hello - and the Brain's "Jarvis remembered 2 things" opening the facts themselves; and `look-rules.mjs` and `look.mjs`, "Look at this" and "Watch with me": the sign's words and the "Looked at" line held to the table both apps share (`screen-cases.json`), the Jarvis bar's Watch button and strip, Stop never held on a stale link, and Settings' Never look at card (adding is instant, removing asks) |
| `node tests/lock-capture.mjs` | blocking screenshots while the app is locked (the owner's decision, 2026-10-11; `docs/ARCHITECTURE.md`'s "Undecided on the desktop" row, now decided): the rule is the phone's rule - App lock OR "Hide memory lists and chat history" - ON when the lock would ask for Windows Hello and OFF while the owner is there; it reaches every window Jarvis can put its words in, named one by one, the floating face and the widget (the approval card) included, since those are the ones that stay on screen once the lock has hidden the rest; the two "Jarvis is watching" badges are deliberately NOT excluded; the switch is one direct `SetWindowDisplayAffinity`/`WDA_EXCLUDEFROMCAPTURE` and never Tauri's `set_content_protected`, which rebuilds the window; and the pairing panel's own capture guard defers to the lock so its "off" cannot clear a block the lock still wants. Pure node, no browser; CI runs it. That Windows really hides the pixels is `lock.rs`'s `the_exclusion_is_real_and_reversible_on_this_pc` - a real window and a real screen capture, in `cargo test`, Windows only. |
| `node tests/tap-words.mjs` | tap-to-fix after Dictate (src/tap-words.js): the box is rebuilt from the PC's words, only the newest copy is changed, and what the PC is told for a pick, an undo and a second change. Pure node, no browser. |
| `node tests/browser-engine.mjs` | the headless browser (Obscura) setting (2026-09-29): the words and every settings case held to the table both apps share (`fixtures/browser-engine-cases.json`, written by `tools/gen_browser_cases.py`), the honest stealth line, and the wiring - the one command registered and permitted for Settings only, turning it on held on a stale link and off never, and no proxy field, address field, picture or page anywhere in it. Pure node, no browser; CI runs it. |
| `npm run test:a11y` | live regions, headings, the roving tablist, hue-only state, text scaling, whether a disabled control is still readable in all three themes, and `palette-ui.mjs` - the command palette from the keyboard alone (a real focus trap, the arrows and `Enter`, `Escape` closing the finder and not the bar, the count announced, a gate never covered) |
| `npm run test:palette` | the two halves that need no browser: `palette.mjs` walks every row of the command palette back to the generated menu catalogue (`menu-catalog.js`) and refuses a retyped name or a row whose place does not exist on the page it opens, and `onboarding.mjs` holds the first-run walkthrough to its shape (a handful of ordered screens, one on screen, skippable, shown once) and to what a new owner must be told - the approval card and what it does not grant, how to talk to it, where the settings are, and that it runs on this PC |
| `node tests/rail-tabs.mjs` | the Brain rail's tabs held to the views behind them, from the text, with no browser: every view named in `brain.js`'s `VIEWS` has its `tab-<key>` button in `brain.html` and a panel that names it back, the rail's drawn order and the order the arrows, `Home` and `End` walk are the same order, exactly one tab starts in the tab order, and only the four behind "Advanced" start hidden. Written because the tenth tab (Tutorials) was named in `VIEWS` and never drawn, which sent `End` to a tab that was not there and left the whole rail with no tab stop. Pure node, no browser; CI runs it. |
| `npm run test:themes` | every theme's contrast over a black **and** a white backdrop, every window's theme reach, and colour distinctness under three kinds of colour-blindness |
| `node tests/animal-settings.mjs` | "Animal options" (2026-09-28): the fallback switches and words are the PC's (`fixtures/animal-cases.json`, written by `jarvis_animal.py`), "make the animal sharper" steps the same way as the PC's rule from every start, and - with Playwright - Settings' one section: every switch the PC lists (the "coming in the next update" line on the ones not built yet), ONE change per tap, turning one on held on a stale link and off never, a phone change shown at once, the sky and the per-computer sharpness and frame rate inside it, the way to the face's voice, and the Jarvis bar applying `face_tuning` to this computer only. The first part needs no browser; CI runs it. |
| `node tests/sky.mjs` | the sun, the moon and the weather behind the animals (sky.js): the astronomy against published times (NASA's moon phases, London's solstice sunrise and sunset, an independent program for four more cities), the scene's promises (dark, behind the animal, above the monkey's vine at its top, still under reduced motion, a pure function of the clock), and - with Playwright - the face pages drawing it from this computer's store, dimming with the animal, and Settings' "Sun, moon and weather". The first part needs no browser; CI runs it. |
| `node tests/season.mjs` | the seasonal touches behind the character faces (season.js): the calendar (every season in both halves of the world, each holiday's first and last hour, time zones), what shows when (Still and serious moments hide it, an approval or an error holds it still, calm makes it fewer and still), no autumn leaves or winter snow in the tropics, no snowman for the owl (its branch covers that corner), the promises about how it looks (behind the face, slow, never flashing, never a state colour), and - with Playwright - the face pages drawing it from this computer's store, off by default, and Still hiding it. The first part needs no browser; CI runs it. |
| `node tests/animal-behaviours.mjs` | the new animal behaviours as the desktop feeds them (2026-09-28): a fact's nod, a long answer's glow and the focus buddy relayed into every face frame (face-moments.js) - never a nod while App lock or "Hide memory lists" is on, or before that is known, and never twice for a replayed event - and, with Playwright, the real face page handing the pose the switches, the owner's pauses, Jarvis's phrase ends (switched on when a real voice is first heard while speaking, never over one of the animal's own gestures, off when speaking ends), the moments, a focus session and its stretch once idle, a stroke across the Widget's face, the frame pacer's full rate for a cute moment, a stroke, a fact's nod and the focus stretch (and not for a happening a focus session took away), a face that has just opened not counted as rested, a face switched back to taking today's options at once, the seasonal touches never shown under Still while the options load, and switching faces: the goodbye, then the hello; a cross-fade under calm motion and while waiting on you; a fade for a face that is not a character; two instruments at once. The first part needs no browser; CI's backend job runs it too. |
| `node tests/face-bounds.mjs` | the animals' bounding volumes (2026-09-29, docs/CRITTERS.md "The bounding volumes"): about a hundred poses per animal drawn from four sides with the real shader and with the single outer sphere it replaced, pixel for pixel - no more than 8 pixels differ in one picture and under 0.7 a picture on average, so no hand, ear, tail or vine is cut off; CONTROL: with every sphere at half size the check does see the cut. Needs Playwright with WebGL (software is fine); part of `test:ui`. |
| `node tests/voice-speed.mjs` | the faces at every speed of Jarvis's voice (2026-09-28, docs/LIPSYNC.md "At every pace"): the phrase-end finder the talking gestures land on finds the end of sentences spoken back to back at the slowest and fastest pace, and never one inside a sentence; the robot's eyes pulse with the words at every pace, never busier than the syllables and never with a jump. Pure node, no browser; CI runs it. |
| `node tests/animal-lids.mjs` | the animals' painted eyelids (2026-09-29, docs/CRITTERS.md "Painted eyelids"): each state's lid (none awake, level 0.2 waiting on you, sloped 0.42 at an error, heavy 0.55 dozing and asleep), eased in and never a jump at 240 frames a second, no idle motion, lowering as an animal nods off and lifting after the eyes open as it wakes, none during a crisis-help moment, the same under calm and Still, a blink still shutting the eye, hello and goodbye unchanged, the robot with none. With Playwright and the real shader: idle pixel for pixel unchanged, a lid changes only the eyes and covers about the amount asked, the slope tilts it, a shut eye keeps its line. Pure-node half needs no browser; the picture half is part of `test:ui`. |
| `node tests/animal-motion.mjs` | the animals' motion after the skeptical review (2026-09-29): the slow wander that replaced the shared sines (smooth, within -1..1, never faster than 2 / scale a second, repeating only after 4096 s), five faces that no longer sway or breathe together, each idle happening a little different, about one in four left when Jarvis is not being used (the same ones, easing as attention changes), the owl's thinking head, and the talking gestures peaking on the sentence end at three voice speeds (and about 0.4 s late for the old finder). Pure node, no browser; CI runs it. |
| `npm run test:voice` | the speech envelope against `jarvis-visual-spec.json`. Needs no browser. |
| `node tests/screen-attach.mjs` | "Look at this" hands the owner the picture (2026-10-07, SCREEN-ATTACH-DESIGN.md): the PC's CLEANED picture becomes the attachment on the question box with a thumbnail of exactly what will be sent, the question carries that same data URI (and the `screen: "look"` mark, so the words ride on the same message), the picture is that ONE question's and leaves the box once it has gone, `capture-failed` says the PC's own reason in the watch strip and never as an error banner, and - read from the real Rust and JS - the key asks for the picture, only a PNG the PC called `image/png` with a real signature inside the size cap is taken, and nothing of it is logged. Needs Playwright; CI runs it. |
| `node tests/make-your-own.mjs` | "Make your own" (2026-12-27): the page plans every idea exactly as `backend/jarvis_make_your_own.py` does (`tests/fixtures/make-cases.json`), its one command only fills the chat box, and the walkthrough's three buttons carry the PC's short labels. No browser needed. |
| `node tests/hint-button.mjs` | The "?" button (2026-12-27): every page that asks for one has words in `hints.json`, "off" hides it, and it draws text only. No browser needed. |
| `node tests/features.mjs` | "Everything Jarvis can do" (2026-10-08, docs/FEATURES-LIST-DESIGN.md): the page draws `src/features.json` - every group in the file's own order with its own count, one row per entry and the page's count equal to the file's, this PC's own features first in a group with the phone's marked "on your phone", every row opening (a real click, then every row in turn) to the four fields word for word, and a feature with no real limit drawing NO limit line at all. Reads the real files for the settings row, the tray row, the `open_features` command (registered, and permitted to Settings only), the window's capability and the page's CSP rules - no inline script, no `style="..."`, no run-time stylesheet. Needs Playwright; CI runs it. The completeness of the file itself is `backend/test_feature_list.py` and `tools/check_feature_list.py`. |
| `npm run test:release` | the updater's `latest.json`, as `.github/workflows/desktop-release.yml` writes it: the three Windows keys, the URLs, the signatures, and that it names the same release the app reads. Needs no browser; CI runs it. |
| `npm run shots` | renders every surface in every state into `tests/shots/` |

`npm test` remains the Rust suite and needs none of this.

Two of these need no browser at all — `check-tokens.py` and `voicecheck.mjs`
parse and compute rather than render — so they run on a machine with nothing
installed.

## Why both backdrops

These windows are frameless and transparent. A translucent surface composites
against whatever the user's wallpaper happens to be, so a pair can measure
9.8:1 over black and 2.21:1 over white — that exact case was live in the CSS
and is why sunken surfaces are opaque now. A checker that assumes a dark
desktop would have passed it.

## Running one check, and what a skip means

A few suites (the ones that check a page against what the backend *really*
sends) run Python at test time. The interpreter is named differently by
platform — `python3` on Linux and in CI, plain `python` on Windows — so it is
resolved in one place, `tests/lib/python.mjs`, rather than by each suite.
`tests/lib/` is a subdirectory because CI runs every `tests/*.mjs` as a suite;
a helper sitting at the top level would be run as a test that never prints
anything.

A check this machine cannot run is **skipped**, in these words:

```
SKIP  the daily card shows when the server offers it
      (no Python here - python3 was not found on PATH)
```

and the count is printed before the verdict, naming each reason:

```
25 passed, 10 skipped (a skip is not a pass):
  - no Python here - python3 was not found on PATH
```

A skip does not fail the run, and it never prints as `ok` — a suite that
skipped work must not be readable as a green one. Do not add a bare
`execFileSync("python3", …)` to a new suite: import `pythonFor` from
`./lib/python.mjs` instead, and guard the check with `PY.skip(...)`.

## What the harness is not

`tests/uikit.mjs` stubs the Tauri bridge with payloads copied from what the
backend actually returns — `jarvis_arbiter.digest()`, `jarvis_gate.pending()`,
`jarvis_jobs`, `jarvis_undo`, `build_graph()` and the rest. That makes the
markup, the CSS and the JavaScript real, and the data plausible. It does not
test the Rust, the IPC or the backend, and a green run here is not evidence the
app launches on Windows.
