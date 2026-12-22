# Field test: Live speed choices (2026-12-14)

**Status: NOT RUN.** Proved by automated tests only (`backend/test_live_speed_settings.py`,
`backend/test_live.py`, the phone's `LimitsTest`, `SmartTurnTest` and `LiveRulesTest`,
the desktop's `tests/limits.mjs`). Nothing below has been driven on the owner's PC or
phone, and none of it counts as a PASS until it is. BLOCKED and NOT-TESTABLE are never passes.

Before you start: the phone app and the PC must both have this change. Turn on the per-turn
timings (`/api/live/status?view=timings`, PR #2115) so each turn's steps can be read.

## A. The graphics-card voice (decides the Auto default)

This needs the `+cuda` build of sherpa-onnx. Installing it is the owner's choice. Use a
SEPARATE Python environment, never Atlas's own.

| # | Where | Do this | You should see | Result |
|---|---|---|---|---|
| A1 | PC | In the separate environment: `py tools/measure_tts_gpu.py --save` | Two sets of times (processor, graphics card) and "saved" with the path of `gpu-timing.json` beside the voice files. | NOT RUN |
| A2 | PC | Read the printed totals. | The card total is lower than the processor total, and the tool says the card was really used. Write both numbers here. | NOT RUN |
| A3 | PC | Settings: turn "voice on the graphics card: Auto" on. | One approval card. After you approve, Live's first reply speaks normally. | NOT RUN |
| A4 | PC | Run 5 Live turns, read the timings. | The voice step is shorter than the 1.36 s measured on the processor. | NOT RUN |

Only if A2 and A4 pass may Auto become ON by default. If the card is slower, Auto keeps the processor.

## B. Live speed and the pause

| # | Where | Do this | You should see | Result |
|---|---|---|---|---|
| B1 | Phone | Settings: Live speed reads "Balanced". | Chips named Fastest, Balanced, Best answers (names, not numbers). | NOT RUN |
| B2 | Phone | Pick Fastest. | "How long Live waits" reads Quick, the smaller Live model is on, early start is on. | NOT RUN |
| B3 | Phone | Change "How long Live waits" to Patient alone. | Live speed reads Custom. | NOT RUN |
| B4 | Phone, Live | Say "set the live speed to balanced". | Atlas says it is set; Settings shows Balanced. | NOT RUN |
| B5 | Phone, Live | On Quick, say a sentence with a short thinking pause in the middle. | Write down whether Atlas answered too early. Same on Patient. | NOT RUN |
| B6 | Desktop | The same Settings page on the desktop. | The same chip names. | NOT RUN |

## C. Start working early (phone)

| # | Where | Do this | You should see | Result |
|---|---|---|---|---|
| C1 | Phone, Live | Early start ON. Ask 5 questions that end with "um..." and a pause, then nothing. | Answers are right. Timings show speech-to-text near zero on those turns. | NOT RUN |
| C2 | Phone, Live | Same, but keep talking after the pause. | Atlas answers the WHOLE sentence, never just the first half. | NOT RUN |
| C3 | Phone, Live | Turn early start OFF, repeat C1. | Write the end-to-end times for C1 and C3 side by side. Expected saving: about 0.2-0.35 s. | NOT RUN |
| C4 | Phone, Live | Say "goodbye" after a pause. | Live ends once, and only after the real clip. | NOT RUN |

## D. The model stays loaded

| # | Where | Do this | You should see | Result |
|---|---|---|---|---|
| D1 | Phone, Live | Start Live, wait 10 minutes in silence, ask one question. | The model step is close to the warm 0.42 s, not tens of seconds. | NOT RUN |
| D2 | Phone, Live | Fastest (smaller model), ask one question right after picking it. | Write down how long the first answer took (the smaller model loads once). | NOT RUN |

## E. The long-story cut-off (echo, two runs)

| # | Where | Do this | You should see | Result |
|---|---|---|---|---|
| E1 | Phone, Live | Interrupting set to "tap". Ask for a long story. | It plays to the end. | NOT RUN |
| E2 | Phone, Live | Interrupting set to "voice", wired earphones. Ask for a long story. | It plays to the end. If E1 passes and the speaker run cuts off, the cause is Atlas hearing itself. | NOT RUN |
