# Field test: small jobs on the processor, and faster model swaps (2026-12-14)

**Status: NOT RUN.** Proved by automated tests only (`backend/test_small_jobs_on_processor.py`,
`backend/test_swap_warm.py`). Nothing below has been driven on the owner's PC, and none of it
counts as a PASS until it is. PC only: the phone has no part in this. Run it with the combined
real-device run at the PC.

What changed: the small jobs (speech to text, Atlas's voice, the "Hey Atlas" listener on the PC,
the end-of-turn check, the memory search, the writing-style check, the face's mouth timing) were
already on the processor; a test now keeps them there. New: after a preset loads, Atlas reads
the file of the model you will most likely switch to next into Windows' file cache (Task Manager
calls it Cached), without loading it, so that switch reads memory instead of the disk. The Limits
row is "Keep the next model ready in memory", on by default.

**How many seconds this saves is not known yet. S1 to S4 measure it.** A swap also starts the
graphics cards and, for General, the pooled lane, and neither of those gets faster.

| # | Do this | You should see | Result |
|---|---|---|---|
| G1 | Atlas Live, say a few sentences, while `nvidia-smi -l 1` runs in a PowerShell window. | No new process on any card while you talk or Atlas speaks; only Ollama's. | NOT RUN |
| G2 | Ask "where do your small jobs run?" (or "which jobs use the graphics cards?"). | Atlas says only the chat model uses the cards. | NOT RUN |
| S1 | Limits: turn "Keep the next model ready in memory" OFF. Switch Everyday to General, then General to Everyday, then Everyday to General. Note how long the last switch takes (the preset's loading time on the Models screen). | A time. This is "before". | NOT RUN |
| S2 | Turn it back ON. Switch to Everyday, wait one minute, then switch to General. Note the time again. | A time. This is "after". Compare with S1. | NOT RUN |
| S3 | During S2's minute, watch Task Manager, Performance, Memory. | "Cached" grows by about the size of General's model (about 15.5 GB) if there is room; "In use" does not. | NOT RUN |
| S4 | During S2, in PowerShell: `Invoke-RestMethod http://127.0.0.1:11436/api/ps; Invoke-RestMethod http://127.0.0.1:11450/api/ps` | Only one model is listed across both lanes, never two. | NOT RUN |
| S5 | Open a big program (a game or a browser with many tabs) right after S3. | It opens normally; Windows gives the cached memory back. | NOT RUN |
| S6 | Ask "is keeping the next model ready on?" and then "turn off keeping the next model ready". | A plain answer, then it turns off at once with no card. | NOT RUN |

If free memory is below about 8 GB plus the model's size, Atlas skips the read and says why on
request; that is on purpose (`[swap_warm] reserve_gb`).
