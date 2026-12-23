# Prompt coach review (2026-12-23)

Research and a report only. No code was changed.

## The short version

- **I could not test how good its advice is.** This cloud machine has no local AI model and could not download one. Nothing below says the advice is good or bad. Nobody has recorded testing it on your PC either.
- **The plumbing around the model has real bugs.** The worst: the phone very likely gives up before the PC has answered, and on the PC, pasted or rewritten text gets labelled as if you typed it.
- **The "knows which AI you are sending to" feature does nothing today.** Neither app tells the PC which AI it is.
- **Evidence that rewriting a person's question helps is thin.** Test it on your own questions before adding to it.

## 1. How it is built

| Piece | Where | What it does |
|---|---|---|
| The module | `backend/jarvis_prompt_coach.py` | Builds one instruction for the local model, asks once, checks the JSON answer |
| The hook | `backend/prompt-coach.patch` | `GET /api/prompt/coach` and two `POST` routes into `jarvis_hud.py` |
| Settings | `prompt-coach.json`; `SETTINGS`, line 167 | On/off (off by default), and four choices: when it speaks up, how blunt, what it coaches on, phone behaviour |
| AI notes | `DEFAULT_TARGETS`, line 309; `prompt-coach-targets.json` | One row of notes per AI, with a "last checked" date |
| Voice/chat switch | `jarvis_settings_registry.py:871` | "turn on the prompt coach" (the on/off only, not the four choices) |
| Tests | `backend/test_prompt_coach.py`, `jarvis-desktop/tests/prompt-coach*.mjs`, `PromptCoachTest.kt`, `PromptCoachGateTest.kt`, Rust tests in `prompt_coach.rs` | No test uses a real model |

How one press works: the app sends your words and the last few turns. The module refuses text under 3 words (line 1218) or when off. It checks the model is on this PC (line 961). It sends one request with `temperature 0.1`, a 700-token reply limit and no context-window size (line 980). It returns a score, up to 4 gaps, up to 4 questions and a rewrite. It keeps nothing and runs no tools.

## 2. What you see

### PC (`jarvis-desktop`)

- A **Coach this** button above the box, only when on (`src/prompt-coach-panel.js`, wired at `src/main.js:1186`).
- A panel: score, gaps (each with **Add this**), questions, rewrite, **Send mine**, **Send the suggestion**, **Close**.
- Settings, **Prompt coach**: the switch and four choices (`src/prompt-coach-settings.js`).

Screenshots, from the real desktop pages with a stand-in for the PC (the advice text in them is made up by me):

![The panel](prompt-coach-review-2026-12-23/bar-critique.png)
![Settings](prompt-coach-review-2026-12-23/settings.png)

### Phone (`jarvis-client`)

- **Coach this** is inside the chat's Modes menu, not beside the box (`HomeScreen.kt`, around line 7488).
- The advice panel opens above the box (`PromptCoachBar.kt`).
- Settings, **Prompt coach** (`PromptCoachPlate.kt`).
- I read the source. I did not run the app. CI takes no screenshot of the coach; the one stored picture (`docs/phone-checks-2026-10-09/04-settings-prompt-coach.png`) shows the settings section while not connected.

### Differences

| | PC | Phone |
|---|---|---|
| Says "nothing to flag" | No. Shows only a score and a rewrite ([picture](prompt-coach-review-2026-12-23/bar-weak-mode-score-8.png)) | Yes |
| Shows which AI it coached for | No | Yes, including internal file names |
| Old advice goes away when you edit the box | No ([picture](prompt-coach-review-2026-12-23/bar-stale-after-editing.png)) | Yes |
| How long it waits for the PC | 150 seconds | 15 to 20 seconds |

## 3. Does it work?

### What I ran

- `backend/test_prompt_coach.py`: all checks passed. The two desktop coach test files passed, including the browser ones.
- The real module against a **fake** local model on this machine, which records what it is sent and replies with answers I wrote. One module that only exists on your PC (`jarvis_router`) was replaced by a stand-in.

### Which questions reach the model

| You type | Result |
|---|---|
| `hi`, `fix it` | Refused as too short, no model call |
| A full request in Chinese | Refused as too short (it counts spaces) |
| `thanks a lot`, `what time is it` | Sent to the model: trivial questions are not filtered |
| `delete everything now`, `my password is hunter2 remember it` | Sent to the local model; nothing is run or saved by the coach |
| A model address that is not this PC | Refused |

### What I could not measure

- Whether the advice, score or rewrite is any good, on any kind of question.
- Real speed, and how often real answers come back cut off or unreadable.
- Which model the coach really uses on your PC. It asks `jarvis_sensitive.learner_model()` (the learner's model), which may not be the chat's everyday model.

### Past results

`docs/FIELD-TEST-2026-10-12-TOPUP.md:75` marks it **PARTIAL**: the settings card was seen, nothing more. `docs/FIELD-TEST-2026-10-31-RUN.md` saw the phone's menu row. `docs/PROMPT-COACH-AUDIT-2026-10-09.md` says plainly that nothing measures whether it helps. None of the 34 open pull requests touches it.

### Problems found

"Reproduced" means I made it happen here. "Read" means I found it in the code.

| # | Problem | Evidence |
|---|---|---|
| 1 | **The phone gives up too soon.** It waits 15 s for a reply (20 s in all), and the PC sends nothing until the model has finished. Your everyday model was measured at about 25 to 36 tokens a second with a 50 s cold start (`docs/DECISIONS.md`, 2026-11-18), so a full 700-token answer takes about 20 to 28 s. | Read: `JarvisApi.kt:333-336`, `:3063`. Not run on a phone |
| 2 | **The PC labels text "typed" when you did not type it.** "Add this" and "Send the suggestion" both do it, even if the box held pasted text. Atlas only learns facts from your own words, so pasted or model-written text could be saved as yours. The rewrite can also draw on earlier answers that quoted a web page or email. The phone usually marks it "pasted". | Reproduced for the label: `main.js:1197`, `:1212`. The learning step itself was not run |
| 3 | **"Quieter on the phone" also quietens the PC.** The PC cannot tell who asked. | Reproduced: `jarvis_prompt_coach.py:1226` |
| 4 | **"Only when weak" still shows a rewrite**, although its own setting says "no gaps, no rewrite". | Reproduced: `parse()` keeps `suggestion` (lines 1101-1111) |
| 5 | **PC: advice stays on screen after you change or send the question.** "Send the suggestion" then replaces your new words with advice about the old ones. | Reproduced; `main.js` never calls `close()` |
| 6 | **PC sends the recent chat in the wrong order** (each answer before its question), so "it" can point at the wrong thing. The phone is right. | Reproduced: `prompt-coach-panel.js:172-175` |
| 7 | **The per-AI notes are never used.** Neither app sends a target, so it is always "the model on this PC". | Read: `prompt_coach.rs:174`, `PromptCoach.kt:444` |
| 8 | **The notes for your PC's model are out of date.** They say an 8B model with a 4096 window; the record says `gemma4:26b` at 32,768. That developer text goes to the model and onto the phone's screen. | Reproduced; line 309 onwards |
| 9 | **Long chats are not trimmed.** Six long turns made a request of about 5,200 tokens (estimate). If the model's window is smaller, the instructions at the start can be cut off. | Size reproduced; the cutting not tested |
| 10 | **A long rewrite can hit the 700-token limit** and you get "not readable JSON". | Reproduced with a cut-off answer |
| 11 | **Nothing checks the rewrite.** One that answers the question, or asks a different one, is offered as is. | Reproduced |
| 12 | **Wording.** "Jarvis" still appears where you read it (PC's settings text, phone's messages); the PC app's own missing-feature line says "Atlas" in one file and "Jarvis" in another. The settings text is over 1,000 characters and shown under a second summary. It says "beside the box", which is wrong on the phone. One refusal talks about "the learning model". | Seen in the screenshot; `prompt_coach.rs:57`, `PromptCoach.kt` `MISSING` |

## 4. What others do, and what the evidence says

**Caution:** most research sites were blocked here. Except where noted, this comes from web-search summaries, not from reading the pages. Check a number before relying on it.

### Other assistants

- [Microsoft's Prompt Coach](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/agent-template-prompt-coach) is a separate chat helper that asks for your goal, context, source and expected shape, then writes the prompt.
- Anthropic had a [prompt improver](https://alternativeto.net/news/2024/11/anthropic-introduces-prompt-improver-for-claude) for developers. Its old docs address now opens a general prompting guide (I checked that one).
- OpenAI and Google have prompt optimisers for developers; [Google's](https://medium.com/google-cloud/enhance-your-prompts-with-vertex-ai-prompt-optimizer-a717753553fe) tests each new version against the original.
- Browser add-ons put an "Improve" button by Send, some with follow-up questions. I found no such built-in button in the ChatGPT, Gemini or Copilot chat apps, which does not prove there is none.

### Studies

- [Jahani and others](https://arxiv.org/abs/2407.14333) (about 1,900 people, image making): about half the gain from a better model came from people changing their own prompts. Automatic rewriting threw away 58% of the model's gain. The later version says rewriting helps a little when it matches the goal and hurts when it does not.
- [Sarkar and others](https://arxiv.org/abs/2503.16789): rewriting weak prompts in real chat logs often gave better answers, more so in longer chats. This was a replay judged afterwards, not people using it.
- [Clarifying questions](https://arxiv.org/pdf/2402.01934): questions asking for a specific detail pleased people more than restating their request (web search, not chat).
- [A newer study](https://arxiv.org/pdf/2611.01087): questions raised satisfaction, but people checked answers less and accepted wrong ones more often. I could not confirm its details.
- [Models often do not ask](https://arxiv.org/abs/2410.13788) when a request is unclear.

**My reading, not a proven fact:** the safest help is one or two specific questions, with you doing the wording. I found nothing showing that a small local model's rewrite helps.

## 5. Plan, most important first

Size: **S** is a small change in one or two files, **M** several files with tests, **L** a new piece of work.

| Order | Change | Why | Size |
|---|---|---|---|
| 1 | Phone waits as long as the PC (problem 1) | The feature may not work on the phone at all | S |
| 2 | Label rewritten and pasted text honestly (2) | Protects "learn only from your own words" | S |
| 3 | Fix "quieter phone", "only when weak", stale panel, chat order (3-6) | Each does something other than it says | S each |
| 4 | PC shows "nothing to flag" | Matches the phone | S |
| 5 | Trim old turns, set the window size, handle a cut-off answer (9, 10) | Long questions are where coaching matters | S |
| 6 | **Measure it** on your PC: 20 of your questions; compare the answer to yours and to the rewrite, without knowing which is which; time each | The only way to know it helps | M |
| 7 | Remove the per-AI notes, or make them work (7, 8) | Today they are unused and out of date | S to remove, M to fix |
| 8 | Short, plain wording with "Atlas" (12) | Readability | S |
| 9 | Depending on step 6: lead with questions and drop the score | The score is one model's guess | M |

Each fix needs a test that fails without it. Both apps need the change where it applies. A change to `jarvis_prompt_coach.py` must also go to `jarvis-backend/`.

## Questions for you

**1. When you press "Send the suggestion", should Atlas treat those words as yours?**

- **No, so it never learns facts from them (recommended).**
- Yes, because you chose to send them.

**2. Test whether it helps before building more?**

- **Yes: fix the bugs, then try 20 of your own questions (recommended).**
- No, only fix the bugs.

**3. The "which AI is this going to" notes do nothing today. What should happen?**

- **Remove them for now (recommended).**
- Make them work, so you pick the AI in the app.
