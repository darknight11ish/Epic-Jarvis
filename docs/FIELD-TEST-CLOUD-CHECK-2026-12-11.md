# Field test log: the cloud answer check and the "what leaves" card, 2026-12-11

**Honest summary first.** Nothing here was driven on the owner's real phone or on the real PC with a real cloud key. Every row says which kind of run it was, and a row that was not run on real hardware is NOT-TESTABLE here or PARTIAL, never PASS (the project's rule, `docs/FIELD-TEST-MATRIX-2026-10-11.md`).

What changed (owner's choices on 2026-12-11): the cloud is offered when the local answer FAILED a quick word check, not merely because the question looked long; and the exact words are shown, and need a tap, before every cloud send, even with the standing switch on.

| # | What | Where | Kind of run | Result |
|---|---|---|---|---|
| 1 | The router holds a standing-switch, typed-phrase or GitHub-mode send as an offer with `show_words`; a click still sends | `backend/test_cloud_check.py` against the real `choose()` | Scratch-home test, no model | PASS |
| 2 | A privacy gate (private, secret, picture, file, screen, Lockdown) is not lifted by a failed answer or a yes | `backend/test_cloud_check.py`, `test_router_private_terms.py` | Scratch-home test | PASS |
| 3 | `[routing] show_words_first = false` restores the old automatic send | `backend/test_cloud_check.py` | Scratch-home test | PASS |
| 4 | The answer check gives the same verdict in Python, the desktop and the phone for 11 shared cases | `test_cloud_check.py`, `tests/cloud-check.mjs`, `CloudCheckTest.kt` | Python and node run here; the Kotlin test runs in CI only | Python, node PASS; phone unit test: see CI |
| 5 | Jarvis bar: a good local answer hides the offer; a failed one shows it; a held send shows it; "Try the cloud model" opens the card (words as typed, drawn as text, never-sent list); Cancel sends nothing; "Send it" sends once with `cloudYes` | `tests/cloud-offer.mjs` | Headless Chromium with the stubbed Tauri bridge | PASS |
| 6 | HUD page sends no automatic `cloud_yes` with the switch on or off | `tests/hud.mjs`, `tests/hud-presets.mjs` | Headless Chromium | PASS |
| 7 | HUD page card for a held send (strip, words, Send it, Cancel) | `jarvis_hud.html` `offerCloud` | Source and wiring checks only (`tests/cloud-check.mjs`); the card itself was not driven | PARTIAL |
| 8 | Phone card on a real phone | `HomeScreen.kt` | NOT RUN: no device, and no Android toolchain in this session | NOT-TESTABLE here |
| 9 | A real DeepSeek call after "Send it", on desktop and phone | live backend | NOT RUN: no key in this session | NOT-TESTABLE here |
| 10 | The old blank-answer problem (2026-10-14) after "Send it" | live backend | NOT RUN | NOT-TESTABLE here |

## What the owner should drive, in order

1. Desktop bar, standing switch OFF: ask a long question, let the local model answer. If the answer is fine, no cloud strip appears. Ask something the model cannot answer ("what did I eat for lunch yesterday"): the strip appears; tap "Try the cloud model", read the card, tap Cancel, confirm nothing left.
2. Same, tap "Send it". Expect one cloud answer and the "Answered by a cloud model" note.
3. Turn the standing switch ON, ask a hard question: it should answer locally and show the strip with the card, not send by itself. Do the same on the HUD page.
4. Phone: repeat 1 to 3 once the new APK is installed (the phone has no standing switch to turn on; the typed phrase "send this to the cloud" is the held case).
5. Type "send this to the cloud: why is the sky blue?" on any surface: expect a held offer, then the card.

## Known limits

- The check is a word check, not a second model pass: it can miss a confident wrong answer.
- A short question that the local model failed is not offered the cloud: the PC only marks a turn as an offer when the question looked hard.
- The live chat relay still decides before the answer exists; the apps do the post-answer check themselves.
