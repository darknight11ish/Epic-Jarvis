# Plan: "Test this model" for Atlas (not built; written 2026-12-21)

## What exists today (checked on origin/main by a read-only agent)
- Atlas can already start ONE speed run at ONE window size from chat (jarvis_quick.py `bench_run` -> jarvis_bench.start), no approval card (owner is the actor, 2026-11-04 decision).
- Results store the split between cards and system memory (ram_share_percent, on_card_percent).
- A small 5-task tool-picking check exists (run_tool_calling_suite).
- NOT in Atlas: the sweep across many window sizes (only tools/measure_model_ctx.py, a developer script), the "nearly full chat" speed, a multiple-choice quiz, the 65-request tool test (tools/tool_eval, developer script).
- Not confirmed: whether the phone can start a run, and whether the chat reply states the card/memory split.

## Proposed feature (small steps, in order)
1. "Window sweep": ask Atlas "test <model> at 16k to 64k"; it runs the existing speed run at each size, stops when a size would spill badly, and answers in a short table (speed, % on cards). Reuses jarvis_bench and measure_model_ctx logic.
2. "Nearly full" speed at each size (the number that matters for long chats).
3. "Quiz": a built-in set of public multiple-choice questions (MedQA, cc-by-4.0, and the 16-question general quiz) scored by Atlas; plus the 65-request tool test.
4. Chat + both apps: same words on phone and desktop; phone can ask for it and read the result.
5. A card first for anything that loads a big model while other work runs (the test needs the cards free: it pauses the preset model, like applying a preset).
## Rules to respect
Local model only; no data leaves the PC; first-use row for any new tool; own audit; check_parity; Atlas not "Jarvis".
## Cost: medium. Step 1 small, step 3 medium (needs the question sets shipped and licensed).
