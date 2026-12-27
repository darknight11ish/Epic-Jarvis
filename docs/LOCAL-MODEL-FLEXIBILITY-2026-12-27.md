# Using the local model to make Atlas more flexible (review, 2026-12-27)

**Status: ideas and a plan. Nothing here is built.** The "local model" is the AI
that runs on the owner's PC. Read on `main` plus the pull requests open on 27
December, by searching the code. It was not tried on a PC or phone, and no
model was run.

## The short answer

Today much of Atlas understands commands by **fixed sentence patterns**
(`backend/jarvis_quick.py`). Say it another way and the command is often missed.
The biggest gain is to let the model work out what was meant, and let ordinary
code do the doing:

> **The model translates. Code checks. You see it first. Undo puts it back.**

The model never approves a card, changes a privacy switch or acts by itself.
Everything below stays on the PC.

## What already exists (build on it, don't repeat it)

| Already there | What it does |
|---|---|
| Standing rules ("from now on, ...") | Your own words, given to the model on every answer |
| Routines ("when I say movie night, ...") | One phrase runs several steps |
| Personalities and dials, "Simple words", long-answer style | Fixed settings for wording |
| "Too long" / "too formal" after an answer | Moves one dial one step, with undo |
| Right / Wrong on an answer, with a reason (too long, misunderstood) | If you type what you wanted, one card asks whether to keep it |
| Settings search preview | Shows what a typed sentence would change, before you press |
| "Make your own" (#2603), modes (#2613), typo forgiveness (#2599), tool-slip repair (#2606) | Open or queued pull requests |

## Ideas, best first

| # | Idea | Example | What's needed | Size |
|---|---|---|---|---|
| 1 | **Understand any phrasing.** When no pattern matches, the model picks from the list of known commands and settings, and Atlas asks "Did you mean ...?" Your yes is remembered for that wording. | "Your tone is too cold" offers the warmth settings | A strict, fixed answer format; a test list of real sentences | Medium |
| 2 | **Adapt slowly to feedback** (your pick, below) | "Too technical about code" | A signals record, a screen on both apps | Medium |
| 3 | **Ask the logs in plain words** (your pick, below) | "Show errors from yesterday's voice chats" | A combined log reader, a filter bar | Medium |
| 4 | **Change several settings from one wish** | "Make Atlas quieter in the evenings" shows a list of changes to tick | Reuses the preview and modes | Small to medium |
| 5 | **Build a routine by describing it** | "When I get home, read me what's left today" shows the steps to confirm | Reuses routines and the planned "When this happens" screen | Medium |
| 6 | **"Why did you do that?"** | A plain answer built only from the record of that turn | Needs idea 3's reader | Small after 3 |
| 7 | **Your own categories** | "Call anything about the car 'garage'" | Labels you name, the model suggests, you confirm | Medium |
| 8 | **Your own views** | "A page with sleep next to coffee" | The model picks from fixed chart types; it draws nothing itself | Large |

**Recommended order:** 2 and 3 (already chosen), with 1 underneath them.

## Adapting to feedback (your requirements, 27 December)

1. **Ask what you meant**, with choices: shorter, fewer technical words,
   warmer; everywhere or only this topic.
2. **One complaint is a small signal.** It can change the answer in front of
   you. It does not rewrite how Atlas behaves.
3. **A lasting change needs a pattern** (your pick: the same complaint on three
   different days), and Atlas tells you and offers Undo.
4. **Signals:** your complaints, the existing one-step corrections, Right/Wrong
   marks and their reasons, and flagging a reply.
5. **A screen in both apps**, "How Atlas has adapted": each change, the signals
   behind it, what they add up to, and Undo or Forget for each.

Two things differ today: one "too long" moves the dial **at once and for good**
(it should become "this answer now, lasting only after a pattern"), and a flag
reason only becomes lasting if you type what you wanted.

## Multiple choice, and "add this to memory" (asked 27 December)

**Multiple choice today.** Atlas has buttons: the fixed commands can ask "which
one?" with numbered options, and when a model answer ends by asking you to pick
from 2 to 6 short options, the apps draw a question card
(`backend/jarvis_answer_buttons.py`; "pick several" is supported). The model is
told to ask one short question with 2 to 4 choices when it cannot tell what you
mean. How reliably it does so is not measured. Nothing learns how you like to be
asked; "from now on give me multiple choice" is saved as a standing rule.

**"Add this to project memory / my preferences" today.** The command matcher did
not recognise "add this to project memory", "add this to my preferences", "add
that to my preferences", "remember this" or "save this preference". They go to
the model as ordinary messages, and no code makes it ask what "this" is or where
it belongs.

**To build:** Atlas **sends you a message** with a question card: what to save
(the choices quote the last few things said), where (your preferences, this
project, or just this chat), and "something else". Nothing is saved until you
pick. It learns how you like to be asked the same slow way as other feedback.

## Logs (your requirements, 27 December)

**What exists now**

| Record | Where you see it |
|---|---|
| Raw PC messages (`backend.log`) | PC Settings, "Show the newest backend messages". No filter. Not on the phone. |
| Event log (dated files under `logs`) | Files only. Most values are blanked. |
| Past approvals, receipts (with Undo), what left this PC | Their own screens |
| Tool history (#2606) | PC: Brain, Work. Phone: Past approvals. |
| Phone crash notes | A crash screen |
| "What Atlas did", a plain-words list | Design only, on `claude/analytics-activity-design` |

**Not there:** a filter bar, one list combining these, chat signals, or errors
you define yourself.

**Design**

- A filter bar. You type what you want; the model turns it into a filter
  (time, source, kind, worked or failed, words) and **code** applies it. The
  filter is shown as chips you can edit. The model never writes log lines, so it
  cannot invent one, and log text is never given to it as instructions.
- **Your own error types:** "call it an error when an answer takes over 30
  seconds", saved by name. Also "tag this as an error" on any reply or line.
- **Code view toggle:** off shows plain words; on shows the raw line, the module
  and the error text, with secrets still scrubbed.
- Start from the "What Atlas did" design. Its privacy warning about the event
  log still applies: read it on the PC, never export it raw.

## Limits and risks

- The model can misunderstand. Anything that changes something is shown first.
- Each model call takes time. Exact commands must stay instant; the model is
  only the fallback.
- How well the PC's model does ideas 1 and 3 is **not measured**. Write about
  100 real sentences first and score it.
- `CLAUDE.md` still says an 8B model; `docs/MODEL-TOPOLOGY.md` says a 26B model
  is in use. One of them should be updated.
