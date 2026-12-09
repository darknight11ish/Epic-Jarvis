# Helper (draft) model for faster replies - what is known, what is not, how to test

**Status: NOT switched on, and no switch exists yet.** The switch is written only after the
test below shows a win on the owner's own cards (CLAUDE.md: do not switch a feature on until
it is measured). Idea 1 of `research/new-ideas-2026-12-08.md`.

## What it is
A small "helper" model guesses the next few words and the big model only checks them.
Google claims up to 3x faster with the same answer (blog: *Accelerating Gemma 4: faster
inference with multi-token prediction drafters*).

## Checked
- This PC runs Ollama **0.40.16** (`docs/MODEL-TOPOLOGY.md`, the 2026-11-17 preset run).
- Google's page names Ollama only as "a place to start" and links an Ollama tag
  `gemma4:31b-coding-mtp-bf16`. It names the 26B model but gives **no Ollama steps**.
- The repo's older research (`docs/CUTTING-EDGE-2026-09-26-engine.md` item 7,
  `docs/studio-2026-09-27/model-scout.md`) says Ollama has a `DRAFT` Modelfile line and a
  `draft_num_predict` parameter, and records an open Ollama bug where guesses fail and
  decoding gets about 10x slower (issue #18541, on 0.34.2).

## NOT verified (do not assume)
- That Ollama 0.40.16 accepts a Gemma 4 helper at all, and the exact tag/Modelfile line.
- That the 26B model on this PC's cards (it is spread over three) gains anything. Google
  itself says the 26B gain is smaller on small batches (up to about 2.2x at batch 4-8, and
  the headline chart is a server card, not a 2060/2080 SUPER).
- That the answers stay identical. The test below checks this at temperature 0.

## The test (needs the owner's go-ahead; it downloads a few GB)
1. Pull the helper and make a second name: the exact commands depend on which tag Ollama
   lists for Gemma 4 helpers. Look it up on the Ollama model page first, then write a
   Modelfile with `FROM gemma4:26b-a4b-it-qat` plus the helper line, and
   `ollama create gemma4-26b-helper -f Modelfile`.
2. `py -3 tools/helper_model_ab.py --base gemma4:26b-a4b-it-qat --helper gemma4-26b-helper`
3. It prints both speeds, the speed-up, and whether the words were the same. Only
   "Faster and the same words" is a reason to build the switch. Keep each run to ONE
   model at a time (CLAUDE.md "One preset's model at a time").

If it is not clearly faster, the answer is written in `decisions.d/` as "not worth it".

## The speed meter (shipped with this note, no helper needed)
`jarvis_speed.last_answer_note()` makes one sentence per newest answer ("Last answer: 2.4 s,
31 tokens a second, no cloud cost recorded."). It rides `/api/models` `speed.last_answer_note`
and both apps show it under the model's speed line in Brain, Model. Paid cloud answers
carry `cost_cents` (an estimate, from the spend record). Numbers only; no conversation text.

## Result of the first run (2026-12-09, owner's PC, Ollama 0.40.21)
- The helper (0.43 GB `draft-mtp` file from tag `gemma4:26b-a4b-it-mtp-q4_K_M`) loads through a
  Modelfile `DRAFT <file>` line, and Ollama's log says it is used. Test ran on a temporary
  three-card Ollama (all cards, q8_0 cache, 32768 context), one model at a time.
- With thinking off: about 46.6 tok/s without, 55.3 with the helper (median, 6 samples each),
  about **1.2x**, identical words on the three fixed prompts. The script's first version
  showed 1.56x but compared EMPTY answers (Gemma spent its 64 tokens thinking); fixed the
  same day (`think: false`, and an empty answer is "not proven").
- Not enough to switch on: three short prompts, one run, and the slowest helper sample was
  no faster than the base. Next: longer, varied prompts before deciding on a switch.

## Result of the longer run (2026-12-09): NOT worth switching on in this build
13 varied prompts, temperature 0, thinking off, 5 counted rounds after a warm-up, one model
loaded at a time, temporary three-card Ollama 0.40.21 (32768 context, q8_0 cache).
- Overall median 28.2 tok/s without, 31.2 with the helper: about **1.1x**. The helper was
  slower than the base in 31 of 65 paired runs. Short formulaic answers gained (JSON,
  Fibonacci code up to 2.1x); long explanations, lists and chats were often slower (0.6-0.9x).
- **The words changed.** Identical in 30 of 65 pairs: every answer of 200+ tokens differed
  from the base (for example "inside the fridge" vs "inside the freezer"), the same way each
  time, while either model alone repeated exactly. So it was not noise, and "same answer,
  only faster" did not hold here. Cause not found.
- Memory: the helper adds 666 / 280 / 788 MiB on cards 0 / 1 / 2 (about 1.7 GB total) on top
  of the base (10321 / 3685 / 4437 MiB). The file itself is 461,766,752 bytes.
- Decision: leave off, build no switch. Revisit only after a newer Ollama or a fix for the
  differing long answers.
