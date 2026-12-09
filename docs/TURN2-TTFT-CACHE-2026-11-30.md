# The turn-2 TTFT regression: it is not a prompt-cache effect

**Date:** 2026-11-30. **Status:** the cache explanation is retired; the bar needs a
clean re-measurement. Nothing in the router or the Truth Card was changed by this
investigation.

## What was being decided

PR4 (flip `[tools] dynamic_tool_routing` to `"on"`) was held back on exactly one
bar: **turn-2 (KV-cached follow-up) TTFT ≤ 1.5× candidate A's**. Candidate A is the
legacy tool diet; candidate B is the in-place router plus the Live Capability Truth
Card. Three rounds had measured the ratio as **2.44×** (interleaved), **2.99×** and
**2.77×** (both sequential, one candidate per process). The puzzle: B's turn-2
prompt carries **4.2× fewer tokens** (≈3,050 vs ≈12,874) yet its first token was
reported ≈2.8× later (≈1,800 ms vs ≈650 ms). The working hypothesis was that
Ollama's prompt cache favours A (A shows the same large tools array each turn, so
its prefix is reused) and punishes B (B's per-prompt tool selection changes the
prefix, so B re-evaluates), making a small prompt slow and a large one fast.

## How it was measured

Everything below is in-process, read-only, on the owner's PC, against the live
Ollama lane (`qwen3.5:9b`, port 11434, `ctx=16384`), with the live config
(46 enabled / 49 offered / 41 off tools). No tool was executed, no live config was
written, nothing was approved. The harness was extended first, because the old one
could not answer the question:

- **Hard wall-clock deadline in `chat_stream`** (`tools/eval_tool_routing_ab.py`).
  A streaming response sends keepalive chunks that reset a per-socket read timeout,
  so a stalled generation can hold a request open indefinitely — measured once: a
  candidate run sat 15+ minutes with no progress. Elapsed time is now checked on
  every chunk and the response is abandoned with `timed_out: true`.
- **Ollama's own counters are now recorded**: `prompt_eval_count`,
  **`prompt_eval_duration`**, `eval_count`, `eval_duration`, `load_duration`,
  `done_reason`, in every first-turn and turn-2 row. `prompt_eval_duration` is what
  separates "re-evaluated the prompt" from "waited".

Three experiment scripts were written for this (all in `tools/`, all loopback-only):

- `ab_turn2_cache_probe.py` — turn 1 then turn 2 **adjacent** per prompt, plus a
  pinned-tools variant and an identical repeat (proves a cache hit exists at all).
- `ab_turn2_sequence_probe.py` — reproduces the harness **order** (all eight first
  turns, then all eight follow-ups), records the counters, and repeats each
  follow-up once.
- `ab_r24_probe.py` — repeats the one pathological follow-up five times, with a
  `--bust` mode that changes the system message so the first call is a genuine
  **cold** prefill.

Commands (from the repository root; the scripts resolve the repository themselves):

```
py -3 -B tools/ab_turn2_cache_probe.py --prompts 4
py -3 -B tools/ab_turn2_sequence_probe.py --candidates ab
py -3 -B tools/ab_r24_probe.py --bust
```

## Result 1 — what a prompt-cache hit looks like

`prompt_eval_count` always reports the **full** prompt length, hit or miss. The hit
shows up in **time**: the same prompt sent twice keeps its 12,857-token count and
its prompt-evaluation time collapses from ≈476 ms to ≈89 ms. Cache reuse is real and
worth ≈390 ms on the large prompt. Example (candidate A, prompt r24):

| call | ttft | prompt_eval_count | prompt_eval_ms | load_ms |
|---|---|---|---|---|
| first (cold, cache-busted) | 770.3 | 12,864 | 470.0 | 15.1 |
| immediate repeat | 204.9 | 12,864 | 88.9 | 13.8 |

## Result 2 — the paired clean sequential measurement (the decisive one)

Both candidates were measured back-to-back, each in its own process, live config,
same harness, same machine, at 05:17–05:25 PST, with no other model work running.
Turn-2 TTFT, milliseconds:

| follow-up | A (legacy diet) | B (router + card) | B ÷ A |
|---|---|---|---|
| r01 | 778.7 | 311.6 | 0.40 |
| r02 | 629.3 | 277.4 | 0.44 |
| r03 | 689.7 | 277.8 | 0.40 |
| r12 | 596.9 | 296.8 | 0.50 |
| r20 | 611.0 | 665.4 | 1.09 |
| r24 | 612.0 | **4,443.0** | **7.26** |
| r27 | 614.9 | 332.1 | 0.54 |
| r33 | 612.8 | 373.4 | 0.61 |
| **mean** | **643.2** | **872.2** | **1.36×** |
| **median** | **613.8** | **321.9** | **0.52×** |
| mean without r24 | 647.6 | 362.1 | 0.56× |

A's turn-2 prompt is ≈12,871 tokens and its prompt evaluation is ≈493 ms on
average. B's turn-2 prompt is ≈3,050 tokens (2,310–3,546 for seven of eight
prompts) and its prompt evaluation is **100–208 ms** — B is doing *less* prompt
work, and it starts streaming sooner on six of eight prompts. **The token counter
and the first-token clock point the same way; there is no cache penalty to
explain.** The earlier 2.77–2.99× does not reproduce under these conditions.

## Result 3 — harness order, same answer

`ab_turn2_sequence_probe.py` sends the eight first turns and then the eight
follow-ups, like the harness does, and records the counters on every call:

| candidate | turn-2 TTFT mean | median | prompt_eval_ms (mean) | identical repeat mean |
|---|---|---|---|---|
| A | 608.0 | 596.5 | ≈470 | 218 (cache hit) |
| B | 788.4 | 266.0 | ≈690 (r24 dominates) | 129 (cache hit) |

Excluding r24: B's turn-2 TTFT is ≈250–335 ms against A's ≈545–745 ms. The
"pinned tools" variant in `ab_turn2_cache_probe.py` is faster still (≈185–425 ms A,
≈290–355 ms B), which is the expected cache-friendly direction and is *not* a
production change — it is a probe to prove reuse exists.

## Result 4 — the one genuine outlier: r24's cold prefill

r24 is the only follow-up that is consistently slow for B, and the counters say the
time is in **prompt evaluation**, not queueing or a model reload. Reproduced in four
separate processes, with `--bust` and with candidates in both orders:

| call | ttft | prompt_eval_count | prompt_eval_ms | load_ms |
|---|---|---|---|---|
| B r24, first (cold) | 4,285.9 | 6,312 | **4,220.0** | 12.7 |
| B r24, repeat | 162.9 | 6,312 | 84.3 | 12.9 |
| A r24, first (cold, same minute) | 770.3 | 12,864 | 470.0 | 15.1 |
| A r24, repeat | 204.9 | 12,864 | 88.9 | 13.8 |

A 6,312-token prompt is prefilled in 4.2 s (≈1.5k tok/s) while a 12,864-token
prompt is prefilled in 0.47 s (≈27k tok/s) by the same model, on the same lane,
seconds apart. B's other prompts prefill 2.3–3.5k tokens in 90–210 ms. So this is
**not** candidate B being slow in general and **not** a cache miss — a repeat of the
same call is a normal cache hit (84 ms). It is a reproducible cold-prefill anomaly
on one prompt/tool-set combination, and its cause is **not identified here**.

## What this proves, and what it does not

**Proved by these measurements:**

1. Ollama's prompt cache exists and is measurable through `prompt_eval_ms`; a
   repeat of the same request costs ≈85–90 ms instead of hundreds.
2. B's turn-2 prompt costs **less** prompt work than A's, on every clean run:
   ≈3,050 tokens / ≈100–210 ms for B against ≈12,871 tokens / ≈490 ms for A.
3. The 2.77×/2.99× turn-2 TTFT ratios reported by the earlier arbitration **do not
   reproduce** in two independent clean methods (paired per-candidate runs and
   harness-order runs). A cache-penalty on B is therefore **not** the mechanism.
4. In the clean paired run the bar is met on the mean (**1.36×**) and easily on
   the median (**0.52×**); without the single r24 outlier the mean ratio is
   **0.56×**.

**Not proved, and not claimed:**

- Why r24's cold prefill is 4.2 s for B (and normal for A) — needs its own
  investigation; it is the only row that keeps the mean ratio above 1.0.
- That another hidden workload cannot inflate a measurement: this machine runs a
  live backend and parallel work. The earlier arbitration ran while other lanes were
  active; **a queued request would raise TTFT without raising prompt evaluation
  time**, and the older harness could not see the difference. That is the most
  likely explanation of the 1.78 s rows seen in one of the 2026-11-30 mid-morning
  runs (all eight B rows ≈1.77–1.86 s, not reproduced later) — but it is an
  inference from the counters, not a captured queue.
- Anything about sample size: n = 8 follow-ups, one machine, one model. This is a
  measurement audit, not a benchmark.

## What to do with PR4

The "PR4 NO-GO on TTFT" verdict rests on a ratio this investigation could not
reproduce, and the mechanism it was attributed to (prompt-cache instability from
B's changing tool selection) is contradicted by the counters. The recommendation:

1. Re-run the accepted sequential arbitration (one candidate per process, live
   config, `--candidate a` then `--candidate b`) **on a quiet machine** with the
   instrumented harness, and record turn-2 `prompt_eval_ms` beside TTFT.
2. Decide the bar on **median** turn-2 TTFT with the mean reported next to it; if
   the mean stays above 1.5×, report the outlier prompt by name rather than
   treating it as a candidate-wide regression.
3. Keep the r24 cold-prefill anomaly as its own open question
   (`DEF-120`-style record if it is filed) — it affects one follow-up and one
   candidate, and it is visible in the counters as prompt evaluation, not queueing.
4. **Do not change the router or the card for latency reasons on this evidence.**
   No stable-prefix rewrite is warranted: B already sends a smaller, cheaper prompt
   that starts sooner on six of eight follow-ups. A card or selection change made
   to chase the old 2.77× would be a fix for a measurement artefact.

The harness extension that produced all of this is in the same pull request and is
backwards compatible: the new counters and the hard deadline add keys, and every
existing report line still reads the old keys.

## Reproduction, exactly as run

```
# paired clean sequential run, live config (from the repository root)
$env:JARVIS_BACKEND=$null
py -3 -B tools/eval_tool_routing_ab.py --live --candidate a --config-dir "$env:USERPROFILE\Documents\Claude\Open jarvis files\Desktop program" --json .dsh-scratch/AB3/ab-live-a2.json
py -3 -B tools/eval_tool_routing_ab.py --live --candidate b --config-dir "$env:USERPROFILE\Documents\Claude\Open jarvis files\Desktop program" --json .dsh-scratch/AB3/ab-live-b2.json
# the counters and the outlier
py -3 -B tools/ab_turn2_sequence_probe.py --candidates ab
py -3 -B tools/ab_r24_probe.py --bust
```

Raw JSON for the runs cited here is under `.dsh-scratch/AB3/` (gitignored scratch,
not committed): `ab-live-a2.json`, `ab-live-b2.json`, and the three probe outputs.
