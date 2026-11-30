# PR4 final arbitration — turn-2 TTFT, the accepted one-candidate-per-run method (2026-11-30)

**What this settles.** PR4's last open bar is *"turn-2 mean TTFT for candidate B ≤ 1.5 × candidate A"*.
An earlier interleaved run measured 2.44×; PR #1601 (later merged as a measurement-only change) measured 2.77×;
PR #1602 added the Ollama timing counters (`prompt_eval_ms`, `eval_ms`, `load_ms`, `done_reason`, wall-clock
timeout) and reported a clean paired run at **1.36× mean / 0.52× median**, concluding the cache hypothesis was
dead and only an `r24` outlier remained. This run repeats the accepted arbitration method on the instrumented
harness, with **five candidate-B runs and four candidate-A runs**, including a cold-reset pair (model unloaded
and reloaded between candidates) and a warm-repeat pair. The short answer: **the bar is NOT met on independent
runs; the 1.36× figure reproduces only when B runs immediately after another B run, and one prompt (`r24`) is a
persistent 4.4–4.5 s outlier in every B run, warm or cold.**

## Method

- Host: the owner's PC, quiet (checked via `GET http://127.0.0.1:11434/api/ps` before each run; the only
  model loaded was `qwen3.5:9b`, ctx 16384, and ports 11436/11450 had nothing loaded — recorded in each run's
  JSON `ps`/`ps_end`). No live config change, no backend restart, no tools executed, no other heavy work while
  measuring.
- Harness: `tools/eval_tool_routing_ab.py` on branch `feat/pr4-final-arbitration` (base `origin/main`
  `e99d324d6`, with `origin/feat/turn2-ttft-cache-cause` merged in — the instrumentation is that branch's).
  One candidate per process (`--candidate a|b`), same port/model, same 40-prompt corpus, the same 8 turn-2
  follow-ups, `temperature: 0`, owner's live settings read read-only (`--config-dir` the live folder; 46
  enabled / 49 offered).
- Runs: A1–A4 and B1–B5. Pairs: **A1→B1** and **A2→B2** (A first, no reset), **B3→A3** (B first),
  **A4→B4** with an explicit **cold reset** between the two runs (model unloaded with `keep_alive: 0`,
  confirmed gone from `/api/ps`, then a one-token warm-up load so the harness's model-at-start check passes),
  and **B5** run immediately after B4 (the warm-repeat condition). A5 was not needed: A's four runs are
  identical (see table).

## Results

### Per-run turn-2 numbers (8 follow-up prompts each)

| run | condition | mean TTFT ms | median TTFT ms | mean `prompt_eval_ms` | mean prompt tokens |
|---|---|---|---|---|---|
| A1 | cold/independent | 607.8 | 587.4 | 473.8 | 12,874.5 |
| A2 | after A1/B1 | 619.0 | 596.7 | 478.2 | 12,874.5 |
| A3 | after B3 | 608.8 | 584.7 | 476.8 | 12,874.5 |
| A4 | after cold reset | 630.8 | 595.5 | 503.1 | 12,874.5 |
| B1 | cold/independent | **1,784.1** | **1,757.5** | 1,655.4 | 3,050.2 |
| B2 | cold/independent | **1,800.1** | **1,786.8** | 1,665.1 | 3,050.2 |
| B3 | warm (immediately after B2) | 827.5 | 272.2 | 673.6 | 3,050.2 |
| B4 | cold reset (unload+reload) | **1,798.1** | **1,792.2** | 1,669.1 | 3,050.2 |
| B5 | warm (immediately after B4) | **830.9** | **271.2** | 678.1 | 3,050.2 |

### Paired ratios (B over A)

| pair | mean ratio | median ratio | condition |
|---|---|---|---|
| A1→B1 | **2.94** | **2.99** | independent |
| A2→B2 | **2.91** | **2.99** | independent |
| B3→A3 | 1.36 | 0.47 | B ran straight after another B run (warm) |
| A4→B4 | **2.85** | **3.01** | explicit cold reset between candidates |
| (B5 vs A4) | 1.32 | 0.46 | warm repeat of B4's condition |

**On the accepted method's independent runs the mean ratio is 2.85–2.94 and the median ratio is 2.99–3.01,
against a 1.5× bar: the bar is NOT met.** It is met only in the warm-repeat condition (1.36 mean / ≈0.47
median), which is also where PR #1602's 1.36× figure comes from.

### Why: two different effects, both visible per prompt

`r24` (the biggest, 6,305 prompt tokens) is slow in **every** B run, warm or cold: 4,382 ms (B1), 4,429 ms
(B2), 4,420 ms (B3), 4,460 ms (B4), 4,432 ms (B5), with `prompt_eval_ms` 4,206–4,250 — about **1.5k tokens/s**.
The same slow prefill regime appears on the other prompts only in cold runs: e.g. `r01` (2,316 tokens) takes
1,676–1,725 ms cold (≈1.4k tok/s) but **251–272 ms warm** (`prompt_eval_ms` 95–100 — a prompt-cache hit). In
contrast candidate A's ~12,850-token prompts are consistently 0.57–0.82 s (≈26k tokens/s prefill) in all four
runs, cold or warm.

So B's latency has a **bimodal prefill path**: most B prompts are fast when Ollama already holds their prefix
from the previous identical B run (~0.25 s, cache hit), but cold they run at ≈1.4–1.5k tokens/s, and `r24` runs
at that slow rate **always**. B's own earlier claim that "B does less prompt-eval work" (≈100–208 ms) is true
only for the warm-cache prompts; it is not true of the cold path or of `r24`.

## Verdict for the owner's bar

- **Bar:** turn-2 prompt tokens B ≤ A (met: 0.24×) **and** turn-2 mean TTFT B ≤ 1.5 × A.
- **Tokens:** PASS (3,050 vs 12,874.5 mean, ratio 0.24).
- **TTFT:** **FAIL on the accepted method's independent runs** (mean 2.85–2.94×, median 2.99–3.01× across the
  three independent pairs). The 1.36× mean / 0.47× median numbers are reproducible only in the warm-repeat
  condition, where the harness sends the same conversation ids twice in a row; that is not what a live turn
  looks like, because a live router turn never follows an identical router turn with the same prompts.
- **Therefore PR4 stays NO-GO; `[tools] dynamic_tool_routing = "on"` must not be flipped on this evidence.**
  Nothing in this run changes a live setting; the flag remains absent (missing = `shadow`).
- **The real blocker is not the Truth Card's size.** It is `r24`'s 4.4 s prefill and the cold-cache prefill
  rate (~1.4–1.5k tokens/s vs candidate A's ≈26k tokens/s on this GPU). That asymmetry is the next thing to
  investigate: is `r24`'s prompt sending a much larger tool/card block that Ollama evaluates on a slow path,
  and why do cold B prompts prefill 17× slower than cold A prompts of four times the length? Until that is
  answered, a TTFT bar cannot be met by the router, whatever the cache state.

## Limits (one sample, stated plainly)

Eight turn-2 prompts per run; one machine and one model context; the same conversation ids are reused across
runs (which is exactly what creates the warm-cache effect measured above — a live user would not have it);
candidate A's own stability at ≈0.6 s is unexplained beyond "its prompts prefill fast on this GPU"; no
repeat longer than two consecutive B runs was taken; the harness's built-in `--combine` verdict prints the
mean only, so this analysis names the warm/cold condition explicitly rather than relying on its one-line
"ARTEFACT"/"REGRESSION STANDS" label.

## Evidence

Raw single-candidate and combined JSONs, plus the markdown the harness printed, are in
`.dsh-scratch/AB4/` (scratch, untracked): `ARB-A1..A4.json`, `ARB-B1..B5.json`, `ARB-C1..C4.json`/`.md`.
The harness itself is `tools/eval_tool_routing_ab.py`; the instrumentation branch merged into this one is
`origin/feat/turn2-ttft-cache-cause`; the experiment branch is `feat/pr4-final-arbitration`.
Report date: 2026-11-30 06:4x PST.
