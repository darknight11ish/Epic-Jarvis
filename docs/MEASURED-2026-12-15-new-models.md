# Measured 2026-12-15: the models downloaded in the last two weeks

Every model added to this PC between 2026-12-01 and 2026-12-15 was run through
Atlas's own benchmark (`jarvis_bench` five-part check) and the long-context check
in `jarvis_model_compare`. Before this run, none of them had a row in either
results file. All of them ran on the pooled lane (port 11450, all three cards:
RTX 2060 12 GB + two RTX 2080 SUPER 8 GB). The setup was Ollama 0.40.21, at 49,152
tokens of context for the five-part check.

The raw files are in `docs/measured-2026-12-15-new-models/`:
- the 35 `bench-scores.jsonl` rows;
- the comparison tool's dated `.json`/`.md` file for each run.

## The five-part check (speed, coding, general, tool calling, vision)

| Model | Fits on the cards? | Answer speed (tokens/s) | Reading speed (tokens/s) | Coding | General | Tools | Vision |
|---|---|---|---|---|---|---|---|
| qwen4-35b-a3b-ud-iq4_xs (unsloth, smaller file) | yes, 19.6 GB | 49.0 | 786 | 6/6 | 6/6 | 5/5 | not run (no vision) |
| qwen4-27b-a3b-heretic-reap | yes, 17.5 GB | 41.3 | 756 | 6/6 | 6/6 | 5/5 | not run (no vision) |
| orcarouter/Qwen4-35B-A3B-abliterated:mix-31g | yes, 19.1 GB | 36.3 | 657 | 6/6 | 6/6 | 5/5 | not run (no vision) |
| qwen3.6:35b-a3b-coding | no, 4.1 GB spilled | 71.7 | 262 | 6/6 | 6/6 | 5/5 | read correctly |
| medgemma2:26b | no, 2.3 GB spilled | 38.8 | 549 | 6/6 | 6/6 | 5/5 | read correctly |
| qwen4-35b-a3b-ud-q4_k_xl (unsloth, full-size file) | no, 13.2 GB spilled | 43.6 | 450 | 6/6 | 6/6 | 5/5 | not run (no vision) |
| qwen4:35b-a3b-q4_K_M | no, 17.8 GB spilled | 25.6 | 221 | 6/6 | 6/6 | 5/5 | read correctly |

"Spilled" means part of the model did not fit in the cards' memory and ran from
ordinary memory at that context size. The speed check marks a spilled run "not
promotion-grade", and that is the only reason four speed rows read FAIL. Every
model passed every quality question it was given. **So these small question
sets do not separate the models.** They show none is broken. They do not show
which one is best. The earlier tool test (`docs/FIELD-TEST-PLAN-2026-12-11.md`)
separates them better.

## The long-context check (does it still find things as the conversation grows)

Three made-up code words are hidden near the start, middle and end of filler text.
The text fills 70% of the context size, and the model is asked for all three words.

| Model | 4k | 8k | 16k | 32k | 64k | Answer speed at 4k → 64k |
|---|---|---|---|---|---|---|
| medgemma2:26b | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 39.8 → 33.0 |
| qwen3.6:35b-a3b-coding | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 58.4 → 47.1 |
| qwen4:35b-a3b-q4_K_M | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 25.5 → 16.2 |
| orcarouter Qwen4 abliterated | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 36.6 → 31.3 |
| qwen4-35b-a3b-ud-q4_k_xl | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 39.1 → 29.5 |
| qwen4-35b-a3b-ud-iq4_xs | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 46.6 → 36.9 |
| qwen4-27b-a3b-heretic-reap | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 42.2 → 33.3 |

**A bug in the long-context check: thinking models score 0 with the tool's defaults.**
The first run (files `20261215-1851` to `-1949`) used the tool as it ships. It
allows 60 tokens of reply and does not turn thinking off. Thinking models spend
all 60 tokens thinking and return an empty answer. MedGemma 2 and Qwen3.6
therefore scored 0 of 3 at every size, and the Qwen4 builds scored at random.

Checked directly at 4k for three of them:

| Setting | MedGemma 2 | Qwen3.6 | Qwen4 unsloth smaller file |
|---|---|---|---|
| Thinking on (the tool's default) | 0/3, empty answer | 0/3, empty answer | 0/3, empty answer |
| Thinking off | 3/3 | 3/3 | 3/3 |

The table above is the re-run with thinking turned off (`think: false` added to
each request; files `20261215-2011` to `-2052`). The first run's files are kept
as the record of the bug. **`jarvis_model_compare.part_context` needs fixing:**
it should turn thinking off, or allow more reply tokens. That fix is not made
here.

## What this does NOT measure

- **Above 64k tokens.** The check's ladder stops at 64k. These models are trained
  for 262k (MedGemma 2, Qwen3.6) or about 1M (the Qwen4 builds).
- **Reasoning over a long document.** Finding three planted words is recall only,
  not whether the model understands what it read.
- **Thinking switched on.** Every long-context number above is with thinking off.
- **Repeatability.** Each size was run once, at temperature 0.
- **Quality, beyond pass/fail.** The question sets are small (6 coding, 6 general,
  5 tool tasks), and every model passed all of them.
