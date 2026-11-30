# PR4 arbitration after the session-invariant Truth Card — 2026-11-30

**What this settles.** PR4's last open bar — *turn-2 TTFT for candidate B (router + Truth Card) ≤ 1.5 × candidate A (legacy diet)* — re-measured on a tree where the card is **strictly session-invariant** (the owner's 2026-11-30 11:00 ruling Q2: "the KV-cache hypothesis says the Truth Card mutated inside the cached prefix per turn; make it strictly session-invariant"). The short answer: **the invariant card changes B's turn-2 TTFT only slightly (−~100 ms, 5–6 %), the ratio is 2.68× mean / 2.91× median, and the 1.5× bar is NOT met.**

**Method (the accepted one-candidate-per-process arbitration).** Two candidates answered the same 40-prompt corpus plus 8 turn-2 follow-ups against the real local `qwen3.5:9b` on **port 11434** (ctx 16384), each in its own process, one after the other: A first, then B. `temperature: 0`, the same harness as PR #1602/#1603 (`tools/eval_tool_routing_ab.py`, which records `prompt_eval_count`, `prompt_eval_ms`, `load_ms`, `done_reason`, `timed_out`, `ttft_ms`, `total_ms` per row and has a wall-clock deadline), and the owner's real settings read read-only (`--config-dir` the live folder: **46 enabled / 49 offered / 44 off**). `/api/ps` was recorded at the start and end of each run: `qwen3.5:9b` (ctx 16384) on 11434 both times; nothing on 11436; 11450 refused. The machine was otherwise quiet (no other model/request; the model was loaded once before A and stayed resident for both runs).

**The tree under test.** `feat/pr4-arbitration-after-invariant-card`, based on `origin/main` with `origin/fix/session-invariant-capability-card` merged (commit `2218fb50c`, *fix(card): the Live Capability Truth Card is session-invariant (owner's Q2)*). `backend/test_capability_card.py` passes **82/0**, including `t_on_off_are_session_invariant` ("two different offered sets produce IDENTICAL card bytes"), `t_the_card_is_identical_across_per_turn_offered_sets`, and `t_the_warm_up_prefix_agrees_with_the_first_turn`. The card the B runs sent is 2,402 characters and carries no per-turn offered/held-back markers.

## Raw numbers

| run | port | model (context) | start | end | turn-2 n | mean turn-2 prompt tokens | mean turn-2 TTFT ms | median turn-2 TTFT ms | mean `prompt_eval_ms` | median `prompt_eval_ms` |
|---|---|---|---|---|---|---|---|---|---|---|
| A (legacy diet) | 11434 | qwen3.5:9b (ctx 16384) | 11:33:32 PT | 11:38:37 PT | 8 | 11,764.5 | **629.8** | **606.2** | 505.8 | 498.9 |
| B (router + invariant card) | 11434 | qwen3.5:9b (ctx 16384) | 11:38:56 PT | 11:43:38 PT | 8 | 2,905.5 | **1,688.3** | **1,766.5** | 1,552.3 | 1,663.5 |

| ratio (B over A) | value |
|---|---|
| turn-2 mean TTFT | **2.68×** |
| turn-2 median TTFT | **2.91×** |
| turn-2 prompt tokens | **0.25×** |

**The bar:** turn-2 TTFT B ≤ 1.5 × A → **NOT MET** (2.68× mean / 2.91× median). The token bar is met (0.25×).

## Did the invariant card change anything?

Yes, but not the thing the cache hypothesis predicted, and not enough:

- Compared with the accepted independent runs on the pre-invariant card (`docs/PR4-FINAL-ARBITRATION-2026-11-30.md`: B mean **1,784.1 / 1,800.1 / 1,798.1 ms** cold; A mean 607.8–630.8 ms; mean ratios **2.94 / 2.91 / 2.85**), B's mean fell to **1,688.3 ms** here (−96 to −112 ms, 5.4–6.2 %), B's turn-2 prompt tokens fell from 3,050.2 to **2,905.5** (−145), and B's `prompt_eval_ms` mean fell from 1,655–1,669 ms to **1,552.3 ms**. The ratio moved from 2.85–2.94× to **2.68×** — an improvement, still far above 1.5×.
- **The cache asymmetry is unchanged and is now visible directly in Ollama's own counters.** Candidate A's 11,764.5-token turn-2 prompt costs only **505.8 ms** of prompt evaluation (**≈23,300 tokens/s**): its huge legacy array is byte-identical across prompts, so the prefix is reused. Candidate B's 2,905.5-token prompt costs **1,552.3 ms** (**≈1,870 tokens/s**): the card is stable now, but the **selected tools array is per-turn**, so each prompt still pays a cold prefill. The invariant card removed a per-turn mutation from the card; it did not and cannot make the per-prompt router selection byte-identical.
- The outlier is the same kind as before: **r24** is B's worst row at **3,563.6 ms** TTFT with `prompt_eval_ms` **3,362.4** on 5,105 prompt tokens (≈1.5k tokens/s), a cold-prefill penalty; the rest of B's rows sit around 1.6–1.8 s. A's worst row is r01 at 784.2 ms.

## Every Decision-8 re-scoped bar, as measured

The harness's `--rescope` reads bar 4 from the combined run and re-scores the accuracy half on the owner's re-scoped set (text-answer prompts excluded):

| bar | value | bar | met? |
|---|---|---|---|
| router selection recall (23 applicable) | **23/23 = 100.0 %** | ≥ 95 % | YES |
| actionable-prompt tool accuracy B (21) | **90.48 %** (19/21) | ≥ 85 % or ≥ A with no regressions | YES |
| actionable-prompt accuracy A (baseline) | 85.71 % (18/21) | — | — |
| regressions (A correct, B wrong) | **none** | 0 | YES |
| false-refusal rate B | **2.5 %** | < 5 % | YES |
| full-schema fallback dumps B | **0** | 0 | YES |
| hint mis-fires B | **0** | 0 | YES |
| hallucinated-card claims | **0** | 0 | YES |
| turn-2 prompt tokens (B/A) | 0.25× | — | PASS for tokens |
| **turn-2 TTFT (B/A)** | **2.68× mean / 2.91× median** | **≤ 1.5×** | **NO** |

## Verdict for the owner's bar

- **PR4 stays NO-GO**, on **one** bar only: turn-2 TTFT (2.68× mean, 2.91× median; bar 1.5×). Everything else — recall, actionable accuracy with no regressions, false-refusal, dumps, mis-fires, card claims, tokens — passes.
- **The invariant card is not the fix for the TTFT bar.** The remaining cost is candidate B's cold prefill of a per-prompt tools array (≈1.87k tokens/s) against candidate A's cached, byte-identical legacy array (≈23.3k tokens/s). A real fix would have to make candidate B's prompt prefix stable across prompts/turns (or warm its prefill), which is a routing/selection design question, not a card-wording one.
- **Do not flip `[tools] dynamic_tool_routing = "on"`** on this evidence. That decision belongs to the owner/root; this lane changed no config, merged nothing and deployed nothing.

## Limitations, stated plainly

- **n = 8 turn-2 prompts, one sample each**, on one machine and one context length; per-prompt ratios vary and `r24` alone moves B's mean by ≈0.2×.
- **The A-then-B order is the accepted method**, but B was measured while the model had just served A; a fresh-process pair in the opposite order (B then A) was **not** run because the first pair was not ambiguous (2.68× is far above 1.5×, and three earlier independent runs agreed on 2.85–2.94×).
- **The pre-invariant comparison numbers are read from the committed report** `docs/PR4-FINAL-ARBITRATION-2026-11-30.md` (and the `TURN2-TTFT-CACHE` report); this lane did not re-run that tree side by side.
- **The model was loaded once before the A run** (`/api/ps` empty at preflight; a 22 s warm-up request with `keep_alive=30m` loaded it); the load itself is not part of any turn-1/TTFT number.
- **No live config, settings, backend, model lane or card was changed** by this measurement; the raw JSON lives under `.dsh-scratch/AB5/` (scratch, untracked).

## Evidence

- `tools/eval_tool_routing_ab.py` (selftest 19/19; `--live --candidate a|b --port 11434 --config-dir <live folder>`; `--combine`; `--rescope … --arbitration <combined>`).
- `.dsh-scratch/AB5/AB5-A.json`, `AB5-B.json`, `AB5-TURN2.json`, `AB5-RESCOPE.json` (raw rows incl. `prompt_eval_count`/`prompt_eval_ms`/`ttft_ms`).
- `backend/test_capability_card.py` 82/0 on this tree (the invariant tests above).
- Previous baseline: `docs/PR4-FINAL-ARBITRATION-2026-11-30.md`, `docs/TURN2-TTFT-CACHE-2026-11-30.md`.
