# Field test: the overnight memory tidy ships on (2026-12-11)

**Status: NOT RUN.** Proved by automated tests only (`backend/test_tidy.py`,
`t_shipped_config_turns_the_tidy_on`). Nothing below has been driven on the owner's PC
or phone, and none of it counts as a PASS until it is.

This only changes a **fresh** install. The owner's PC already has its own settings file and is not changed.

| # | Where | Do this | You should see | Result |
|---|---|---|---|---|
| T1 | PC, new install | Install on a clean folder, open Brain, Memory tab. | "Overnight memory tidying" shows ON, "Said twice?" look on. No daily "turn it on" card. | NOT RUN |
| T2 | PC, owner's own | Memory tab. | Still OFF with the daily card offering "turn on". Tap it, approve the card. | NOT RUN |
| T3 | PC | After 2 a.m. (or run the tidy by hand) with two near-identical facts saved. | One "Said twice?" card about the older fact, at most five cards total. | NOT RUN |
| T4 | PC | Tap "Keep using it". | Nothing changes, and the same card never returns. | NOT RUN |
| T5 | PC | On another card, accept. | The older fact ends as history, replaced by the newer. Not deleted. | NOT RUN |
| T6 | Phone | Brain screen after T3. | The same card shows, same words; accept or keep acts the same as on the PC. | NOT RUN |
| T7 | Both | Count the cards over three nights. | Never more than five a night. Write the real number here: ___ | NOT RUN |

## Turn it on at an existing PC

1. Easiest: Brain window, Memory tab (or the phone's Brain screen), tap "turn on" on the daily card, then approve it.
2. Or edit `jarvis-framework.toml` on the PC: under `[memory]` add `tidy_duplicates = "on"`, and under `[memory.sleep_time]` set `enabled = true`. Restart Atlas.
