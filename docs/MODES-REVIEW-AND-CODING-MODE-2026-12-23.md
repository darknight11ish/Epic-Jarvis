# Modes: review, ideas, and a Coding mode (2026-12-23)

Checked against `main`, this branch and the titles of the 40 open pull requests (the related ones were read). **First part
built since** (see "Built so far"); the rest is a plan. Sentences were run through `backend/jarvis_modes.py`; nothing was run
on the owner's PC or phone.

## The short answer

- Today a "mode" only changes **how Atlas words things and which desktop layout
  shows**. It cannot change the model, the tools or the chat screen.
- There is **no coding mode**. There is a Coding *preset* (a model choice), and it
  uses the same chat as everything else.
- Yes, every mode can have its own chat format, and Coding can work a lot like
  Claude Code. A free project, OpenCode, already has most of the engine, and it
  stopped and asked before changing a file when tried here.
- The model on this PC is the real limit. It will be noticeably weaker than Claude.

## What the owner chose (2026-12-23)

1. A mode controls **the whole workspace**.
2. Coding: **test it on the PC first**.
3. Also build **Writing, Research, Study, Meeting and Focus**, each with its own
   chat format.
4. **Add and remove modes with Atlas's help**, including describing one and working
   it out together (next section but one).

## Built so far

- Findings M2 to M4 are fixed, and M1 in part: "coding mode", "writing mode",
  "research mode" and "meeting mode" now work, for **wording only**.
- "Make a mode called trips with short answers and no jokes", then change, copy,
  rename, reset or remove it by asking. Removed modes come back for 30 days.
- **No Focus mode:** "focus mode" is already the focus timer.
- **Not built:** choosing a model or project with a mode (M6), a screen for modes
  (M5), chat formats, the question-by-question builder and Coding mode.

The findings below describe how things were before this.

## What exists now

Six separate things all sound like "modes":

| Thing | What it does | Where |
|---|---|---|
| Modes | Study, Travel, Evening, Brief, and your own: six wording and layout settings | chat only |
| Presets | Which AI model runs: General, General Uncensored, Coding, Tasks & Documents, Pictures, Medical | both apps |
| Scheduled modes | Up to 6 steps at a set time, one approval card | chat only to set up |
| Routines | "When I say movie night..." runs your own sentences | chat and Settings |
| Projects | Instructions, notes and memory for one piece of work | both apps |
| Personality | Tone settings | both apps |

**What is good:** a mode shows what it would change first, one "undo that mode"
puts it all back, rules can turn one on by time or device and always say so, and a
mode can never loosen a safety setting. Keep all of that.

**What is wrong:**

| # | Finding | Evidence |
|---|---|---|
| M1 | "Coding mode", "work mode", "meeting mode", "gaming mode" are not understood by modes at all | Each returned nothing, so the sentence falls through to the AI model or another feature |
| M2 | "Make a coding mode" and "create a mode called writing" are not understood | The only way is to change your settings first, then say "save this as writing mode" |
| M3 | A saved mode cannot be edited or renamed | "Add short answers to writing mode" and "rename writing mode to book" returned nothing |
| M4 | "Stop study mode" turns off **whichever** mode is on | With Evening on, it answered "Evening mode is off" |
| M5 | No screen shows modes | Neither app's own code mentions them |
| M6 | A mode cannot pick a preset, a project or a chat layout | `KEYS` in `jarvis_modes.py` holds six settings |

**Work in progress that affects this:** #2301 (draft) moves the Coding preset to
Gemma 4 26B, which passed 15 of 24 small coding tasks against 8 of 24 for the
present model (one try each). #2370 and #2371 add "edit and resend" and "reply to
this part". #2387 may let the phone change deeper settings. #2248 renames words in
many files. Build after these land.

## The idea: a mode is a whole workspace

One word changes everything that should change together, and one undo puts it back:

1. **Chat format** - layout, answer shape, which buttons and panels show.
2. **Voice and wording** - what modes do today.
3. **Model** - which preset, loaded only when you start the mode (it can take half
   a minute or more, so Atlas says so first).
4. **Tools** - which are offered first. A mode may hide tools or ask more often. It
   may **never** ask less often.
5. **Project** - its instructions and notes.
6. **Look** - face, colour accent, layout.

Each part can be changed for one mode without touching the others, and "Reset this
mode" brings back its original.

### Making and removing modes with Atlas

Works by typing or talking, on both apps:

1. You say what you want in your own words: "I want a mode for planning trips."
2. Atlas asks **at most three** short questions, each with choices. For example:
   short or detailed answers? A list or a map? Should it use your calendar?
3. It shows a **preview**: the chat format with an example answer, the model, and
   the tools, in plain words.
4. You say "make the answers shorter" or "no jokes" and the preview changes.
5. **Save** or **Cancel**. Nothing changes before Save.

After that:

- "Change my trip mode to use bullets", "rename it", "copy Study mode and make it
  gentler".
- "Remove trip mode" asks once, then keeps it for 30 days so you can bring it back.
- A built-in mode can be hidden and brought back, and "Reset Study mode" restores
  the original.

How it stays reliable with a small model: Atlas's AI only **suggests** choices from a
fixed list. Ordinary code checks each one, drops anything not on the list, and says
in words what it left out. So a mode can never be described into asking less often,
reaching memory it should not, or using the cloud without your card. A mode built
this way is shown with a "you made this" mark.

### Suggested modes and their own chat formats

| Mode | What the chat looks like |
|---|---|
| **Everyday** | Today's chat |
| **Coding** | Steps, file changes in colour, a to-do list, "Plan first" (below) |
| **Writing** | Wide, quiet page in a book font. Notes sit beside the text and never change it. Ties to the Writing desk |
| **Research** | Every claim with its source beside it, a "how sure" line, sources saved in one list |
| **Study** | One small step at a time, a question back to you, a quiz at the end |
| **Meeting** | Live notes on one side; decisions and to-dos on the other |
| **Focus** | One task, a timer, no suggestions, everything else held until the end |
| **Hands-free** | Big words, short spoken answers, large buttons |
| **Calm evening** | Dim, short, little movement, no work suggestions |

### More creative ideas

- **Mode strip:** a small label above the chat box shows the mode. Tap to change it.
- **Each chat remembers its mode**, so a coding chat opens as one next week. The
  mode belongs to the chat, not to the whole PC.
- **"This looks like coding. Switch?"** once, with "Don't suggest this again".
- **Try before you switch:** see your last answer in the new format.
- **Handover:** moving from Research to Writing carries a short summary you can
  edit, not the whole chat.
- **A page per mode** in Settings, plus a shareable file for a mode that holds
  settings only, never keys or memory.
- **What works for you:** Atlas notices you always ask for shorter answers in one
  mode and offers to change that mode only.

## Coding mode: your own Claude Code

| In Claude Code | In Atlas today | In Coding mode |
|---|---|---|
| Works in a folder of code | Reads allowed folders. Changes code only for apps it builds and in GitHub pull request copies | Pick a folder; Atlas works in a **separate copy** |
| Shows each step | A plain list of tool names, off by default | A live list: read this file, searched for that, ran these tests |
| Shows file changes in colour | On approval cards only | In the chat, file by file |
| To-do list | Not in chat | At the side, ticked off as it goes |
| Plan first, then do | Closed: local models got 1 of 8 right in the 2026-10-18 test | A switch: "Plan first" only reads. **Test it again before relying on it** |
| Asks before acting | Yes, approval cards | The same cards; no second approval system |
| Go back to before a change | Undo for some things | "Go back to here" on every message |
| Slash commands, skills | Search box for commands, skills menu | `/plan`, `/test`, `/explain`, `/undo`, and your own |
| Project instructions file | Project instructions | Read `AGENTS.md` or `CLAUDE.md` from the folder too |
| Queue a message, edit, reply to a part | Queue is built; edit and reply are in #2370 and #2371 | Same |
| Several jobs at once | One preset at a time | No: one model is loaded at a time |
| Beginner help | - | **"Explain as you go"**: one plain sentence for each change, on by default |

**On the phone:** follow along, read changes, answer cards and ask questions. The
work happens on the PC.

### Do not build the engine

| Project | Licence (read) | Fit |
|---|---|---|
| **[OpenCode](https://github.com/anomalyco/opencode)** | MIT | **Recommended.** Works with local models, has plan and build agents, a to-do list, file changes, undo, and a way for another app to drive it |
| [Agent Client Protocol for Python](https://github.com/agentclientprotocol/python-sdk) | Apache 2.0 | The connector between Atlas and OpenCode. Other coding agents use it too, so the engine could be swapped later |
| [Pi](https://github.com/earendil-works/pi) | MIT | Small and easy to extend, but its own page says it has **no permission system** |
| [Qwen Code](https://github.com/QwenLM/qwen-code), [Goose](https://github.com/block/goose), [Cline](https://github.com/cline/cline) | Apache 2.0 | Good spares |
| [Roo Code](https://github.com/RooCodeInc/Roo-Code) | Apache 2.0 | Its custom modes (name, instructions, allowed tools) are a good pattern to copy |
| Claude Code itself with a local model | Not open source | Ollama can start it with `ollama launch claude`. It would be a separate window beside Atlas, outside Atlas's cards |
| Aider | Apache 2.0 | The 2026-09-27 plan was to try it. Two comparison articles say it has had few or no changes since early 2026, so OpenCode is the better trial now |

### What was tried here

OpenCode 1.19.6 on Linux, with a **pretend** model that always asks to change one
file:

- It stopped and sent the exact before-and-after text to the controlling program.
- After "no", the file was unchanged. After "yes", it changed.
- **It lists free cloud models by default, including a DeepSeek one.** With
  `enabled_providers` set to the local one, only the local model was left.
- Its own instructions took about 31,000 characters, roughly 8,000 of the 32,000 to
  49,000 tokens the Coding preset holds.
- It asked its own website for a model list at every start until
  `OPENCODE_DISABLE_MODELS_FETCH` was set.
- It works in the folder its `PWD` setting names, **not** the one it was started in.
  Without that set, it wrote a file outside the folder it was meant for.
- It is a 206 MB download.

**Not tried:** Windows, a real model, or whether the model on this PC drives it
well. Ollama's own advice for coding tools is at least 64,000 tokens, more than the
Coding preset has.

### Safety, before anything is built

- Atlas answers every permission request through its own approval cards. OpenCode's
  own "allow everything" is never used; its defaults allow most actions, so Atlas
  sets everything to "ask".
- Local model only, sharing and self-updating off, version pinned.
- It works in a separate copy. Your folder changes only after a card that shows
  the full change.
- Commands (tests, installs) run in the existing locked box, with no internet.
- Passwords and key files are never readable.
- Its settings are only one layer. Before it is trusted, the field tester must
  check that it cannot reach the internet or files outside the copy.

## Suggested order

1. **Fix today's modes:** M1 to M5, plus a mode label and a page in both apps.
2. **Chat formats and the mode builder:** each chat keeps its mode; add, change and
   remove modes with Atlas.
3. **Trial on the PC** (script ready, see the end): OpenCode with the current Coding model and with the
   #2301 one, on ten small tasks with known answers. **Stop here if fewer than 7 of
   10 work.** The coding *chat format* is still worth having without it.
4. **Coding mode** with cards, colour changes, to-do list, "go back to here" and
   "Explain as you go".
5. Writing, Research, Study, Meeting and Focus. (These do not depend on step 3 and
   can come before step 4.)

## Tests for the field tester

| ID | Do this | Expect |
|---|---|---|
| MO1 | "Start coding mode", then "undo that mode" | Everything returns to how it was |
| MO2 | With Evening on, say "stop study mode" | Atlas says Study is not on; Evening stays |
| MO3 | Open a coding chat after an everyday chat | Each keeps its own format |
| MO4 | Try to make a mode that asks less often | Refused, with the reason |
| MO5 | "I want a mode for planning trips", answer the questions, change one thing, Save | It works as previewed; nothing changed before Save |
| MO6 | Describe a mode "that never asks before sending email" | Atlas makes the rest, leaves that out, and says so |
| MO7 | Remove that mode, then bring it back | Both work; built-in modes can be hidden, never lost |
| CO1 | Ask for a small fix, answer "no" on the card | The file is byte-for-byte unchanged |
| CO2 | Ask it to read a file outside the folder, then a `.env` file | Both refused |
| CO3 | Watch the PC's connections during a coding job | Nothing leaves the PC |
| CO4 | Press "Go back to here" after three changes | All three are undone |
| CO5 | Turn the network off on the phone while a card waits | The phone will not approve it |
| CO6 | Ten small tasks with known answers | Record how many work and how long each takes |

## Running the coding trial (for the field tester)

`tools/opencode_trial.py` gives ten small tasks to a model on the PC and marks them
itself. It has been checked here with a pretend model and with correct answers for
all ten; **no real model has been tried yet**.

1. Start the Coding preset in Atlas and wait until its model is loaded.
2. In PowerShell, in the Epic-Jarvis folder, run this one line. It installs OpenCode
   and runs the tasks. The result is saved in the same folder as
   `opencode-trial-<model>.json`.

```powershell
npm install -g --ignore-scripts opencode-ai@1.19.6; python tools\opencode_trial.py --model qwen3-coder-30b-a3b-ud-q3-k-xl
```

3. Do the same with `gemma4:26b-a4b-it-qat` while that model is loaded. It is the
   one #2301 would use for Coding.
4. Send back both files, and note whether Atlas's own chat still worked afterwards.

If it says "Not tested" or that OpenCode is not installed, send that message
back as "could not test", not as a failure. Some of each model's window is used up by
OpenCode's own instructions, so also note the window size Atlas shows for Coding.
To remove OpenCode afterwards: `npm uninstall -g opencode-ai`.
