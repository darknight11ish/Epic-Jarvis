# Can General run on fewer graphics cards? A measurement plan

**Short answer first.** Nobody knows yet, and this page cannot find out: it
needs your PC. Below is one line to paste that measures it and changes nothing.
The numbers already on record say the idea is *worth testing*, but with one
correction to how it was first described.

## What is already on record (read from `docs/MODEL-TOPOLOGY.md`)

- General is `gemma4:26b-a4b-it-qat` at a 32,768-token window, run on the pooled
  lane (port 11450) across **all three cards**. It is a "mixture of experts":
  26 billion numbers stored, about 4 billion used per word written. That is why
  speed should depend more on how the work is split than on raw card count.
- **The card that draws the monitor is a 2080 SUPER, not the 2060.** The
  topology page says "The 2060 has no monitor. One 2080 SUPER has the monitor
  and runs the desktop; the other 2080 SUPER is headless." The script below
  finds the monitor card itself (`nvidia-smi` reports `display_active`), so
  nothing here rests on anyone's memory of which card is which.
- On 2026-11-07 a different model measured **60.58 tok/s on two cards and
  84.93 tok/s on three**, with `OLLAMA_SCHED_SPREAD=1`. So fewer cards is not
  automatically as fast. This is the main reason to measure and not assume.
- The 26B model loads at about **15.5 GiB**. The two 2080 SUPERs hold 16 GiB
  together, and the monitor card also gives some memory to Windows. So
  **the two-2080s idea probably does not fit** at 32K. The better candidate is
  the **2060 plus the headless 2080 SUPER** (20 GiB, no monitor on either),
  which frees the monitor card completely.

## The three tries

| Name | Cards | Memory | What it answers |
|---|---|---|---|
| `all3` | all | 28 GiB | today's speed (the baseline) |
| `no-display` | 2060 + headless 2080 SUPER | 20 GiB | is it as fast with the monitor card left alone? |
| `pair-2080s` | the two 2080 SUPERs | 16 GiB | the original idea; expected not to fit, and that is a result |

## Run it (about 15 minutes)

1. In Atlas, switch to a small preset such as Fast, or quit Atlas. This
   empties the cards. The script checks and refuses to run if they are busy.
2. Open PowerShell in the repository folder and paste this one line. It only
   looks: it lists the cards and the plan.

   `powershell -ExecutionPolicy Bypass -File .\scripts\measure-general-gpu-pairs.ps1 -Print`

3. If the plan names the right cards (monitor card marked), paste this to
   measure. It starts its **own** Ollama on port 11451 and stops it again.
   Your normal lanes (11434, 11436, 11450) are never touched.

   `powershell -ExecutionPolicy Bypass -File .\scripts\measure-general-gpu-pairs.ps1`

4. Send back the results file it names on the last line, or paste the table.

## How to read the answer

A smaller card-set wins only if **all three** are true: no spill (nothing pushed
into slow system memory), at least 90% of the three-card speed, and the monitor
card holds nothing. If `no-display` wins, the follow-up is a small change to
which cards the General lane sees (a per-preset card list in
`jarvis_model_lanes.py`, behind its own switch, off until you turn it on).

## Faster answers by guessing ahead ("speculative decoding")

The research note said a Gemma 4 "drafter" could give up to 3x. That is Google's
own claim and nobody independent has confirmed it for this PC. What the web said
on 2026-12-11 (blogs and issue threads, **not checked on your hardware**):

- Google published small "drafter" add-ons for Gemma 4, including one for
  26B-A4B (`google/gemma-4-26B-A4B-it-assistant`). They guess a few words ahead
  and the big model only checks them.
- **llama.cpp** can use them (`--spec-type draft-mtp`, merged in 2026). One
  reporter saw **no** speed-up on the 26B mixture model. Atlas talks to Ollama,
  not llama.cpp directly, so this route is bigger work and is not tried first.
- **Ollama** shipped it on Macs first (0.32). Version 0.34 reportedly bundles it
  into the model's own default settings (`draft_num_predict 3`) for some models,
  CUDA included, and a blog measured `gemma4:26b` at 1.9x on an RTX 4090. The
  switch-off is the option `draft_num_predict = 0`. **I could not confirm that
  your tag, `gemma4:26b-a4b-it-qat`, carries a drafter.** A quantised ("QAT")
  model needs a matching quantised drafter, so it may not.
- `LLAMA_ARG_SPEC_TYPE=ngram-mod` (see `docs/MODEL-TOPOLOGY.md`) is a different,
  weaker trick: it guesses from words already in the chat and needs no second
  model.

**How to find out, on your PC:** `scripts\measure-gemma-drafter.ps1`. Start with
`.\scripts\measure-gemma-drafter.ps1 -Print`: it shows your Ollama version and
whether the model lists `draft_num_predict`. Then run it with no options. It
compares guessing-ahead off, the model's default, and 2, 3 and 4 guessed words,
plus `ngram-mod`, on three prompts (writing, tidying a note, fixing code) and
counts how many answers changed. A setting is worth keeping if it is at least
1.3x faster than `off` on both writing and code, nothing spills, and the answers
stay the same. If all columns read the same, the model has no drafter here and
the next step is the llama.cpp route. Same rules as above: one private Ollama on
port 11451, nothing changed, one results file.

The older `measure-general-gpu-pairs.ps1 -SpecType ngram-mod` still works for the
card-pair question.

## Phone parity

Which cards General uses is a PC setting, not a screen on the phone, so the
phone needs no change. The phone's General answers come from the same lane, so
after any change, ask one question from the phone and one from the desktop and
log both in the field-test record.
