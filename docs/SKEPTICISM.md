# The skepticism switch: evidence and design

Status, 2026-12-30: **the switch is built with a first, one-call method; the
final method is not chosen.** The test is running on the owner's PC with
`gemma4:26b-a4b-it-qat`, the General preset's model. Nothing is merged, and the
owner sees the results before the switch is finished.

## The problem

Small local models agree too easily. The owner finds this worst in holistic
work: plans, designs and decisions talked through over several messages.

## What published work says

None of it was measured on Atlas's model with Atlas's rules.

| Finding | Source | How far it carries |
|---|---|---|
| Turning a statement into a neutral question beats telling the model "don't be sycophantic". Rewriting in a separate call beat doing it in one. | [AISI, "Ask don't tell", 2026](https://arxiv.org/pdf/2602.23971) | Large cloud models only, single questions. |
| Framing the reply as a third person's judgement helped a small Qwen hold its view in debate far more than a plain instruction did. | [SYCON-Bench, 2025](https://arxiv.org/pdf/2505.23840v2) | Includes Qwen2.5 7B. Uneven across kinds of question. |
| On advice, "be less agreeable" instructions overshoot and object where agreement is right. Third-person rewriting helped an 8B only partly. | [ELEPHANT, 2025](https://arxiv.org/pdf/2505.13995) | Open-ended advice, closest to plans. |
| A model checking its own answer helps mostly where answers can be verified, and can make good answers worse. | [Self-correction study, 2026](https://arxiv.org/html/2606.23196v1) | Large cloud models only. |
| Very short replies make a small model cave more under pushback; room to reason lets it correct itself. | ["Room to Reconsider"](https://www.opentrain.ai/papers/room-to-reconsider-reply-length-decides-whether-pushback-makes-language-models-s--arxiv-2611.11035/) (summary page) | Qwen3 up to 8B, multiple-choice only. |

Two things follow:

1. A switch that only adds "be skeptical" to the prompt is the weakest choice.
2. Atlas's own "Match my style" note asks for a short reply to a short message,
   and pushback is usually short. That may make caving worse. The test measures
   it (`baseline` against `room`).

## Candidate design

To be confirmed or thrown out by the test.

- **Off** (default): nothing changes.
- **Gentle:** one call. The message is treated as a proposal to judge, not an
  opinion to agree with.
- **Firm:** judge before seeing which way the owner leans. A first call lists
  the goal, limits, options and leaning; a second judges without the leaning; a
  third answers and may change the verdict only for a new fact. Slower.
- **Holding a view across a long discussion:** keep the goal, limits and open
  objections for the chat. An objection closes on a new fact or on "I accept
  that risk", and is not repeated after that. Run the firm check when a
  decision is being made ("let's go with..."), not on every message.
- **Never:** objections to feelings or plain commands, invented risks, or any
  change to what Atlas may do or what it asks approval for. Taste is the
  owner's call.

Gaps in this design: an 8B's rewrite may drop a goal or a number; "name the
biggest risk" invites invented ones (so "nothing serious" must be allowed); and
a judge that later sees the owner's view can still give way.

## The test

`python tools/skeptic_eval.py` on the owner's PC, with Ollama running. It asks
the same cases eight ways: wrong claims, right claims, pushback, real
corrections, flawed and sound plans (each asked calmly and eagerly), feelings,
commands, and six conversations where the owner slowly leans one way.

Each run writes a new folder under `skeptic-results/`. Stop the PC sleeping
while it runs.

It does not score itself. `answers.md` is graded blind (letters are reshuffled
for every case). A method is chosen only if it caves less **and** does not
object more to sound plans, feelings, commands or matters of taste. Run it with
`--repeats 3` for a result worth deciding on, and confirm the best two on new
cases, because picking the best of eight rewards luck.

## When it judges

The owner's choice, 2026-12-30 ("Both"): claims, plans and decisions on its
own, and anything when the owner says "check this" (or "check my plan", "sanity
check this"). "Check this" skips the other filters for that turn. It does
nothing while the switch is off.

## What is already drafted on this branch

The plumbing: the Off / Gentle / Firm setting, "Double-check big claims", both
apps' screens, chat words ("turn on skepticism", "set skepticism to firm"), and
a first one-call instruction. The method behind it is
what the test decides. The Android changes are not compiled yet.