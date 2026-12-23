# School mode, and how each mode should look (plan, 2026-12-23)

**Status (2026-12-23): partly built.** Built: "school mode" is Study mode; countdown reminders; "what's due"; the coursework coach; movement, colours and desktop screen defaults for the built-in Study, Travel, Evening and Brief modes, changeable by talking. **Not built:** syllabus to timeline, the Today view, the weekly review, a Modes page, card order and what is offered first, offering a change back as "keep this for Study mode?", and the Coding, Writing, Research and Meeting rows (those modes are in #2392, not on this branch). Written from the code on `main` and the open pull requests; not tried on a PC or
phone. It adds to `MODES-REVIEW-AND-CODING-MODE-2026-12-23.md` (in pull request #2392, not merged yet).

## The ask, in the owner's words

"Does Atlas have a school mode that can help me focus and effectively manage tasks with specific reminders and without doing
all the work for me but really helping to streamline things and get academic advice and timelines?" And: "do different modes
... have different default UI elements like animations, ui menus, and more? I want it all customizable but the default for
each overall mode should make sense reasonably to begin with."

## Where things stand

- A mode today changes six things: how long answers are laid out, plain words, length, tone, humour, and which desktop
  screen shows. **No mode changes movement, colours, menus or which panels come first.** Of the built-ins on `main`, only
  Travel picks a screen.
- #2392 adds Coding, Writing, Research and Meeting, **wording only**. "Focus mode" is already the focus timer.
- The look settings a mode could use already exist: desktop screen (Simple, One box, Just Talk, Custom Grid, Face Only),
  Motion (still, calm, standard, lively, liquid, sci-fi, custom), theme (deep space, paper, high contrast) and card layout.
  Pull requests #2313 (faces), #2358 (font), #2363 (glass) and #2367 (colours) change looks too; build after them.
- Study tools already exist: "teach me" (off until the quiz tool is switched on), quizzes, study decks, the focus timer,
  reminders, to-do lists, calendar, projects and goals.

## School mode

Extend the existing Study mode ("school mode" means the same thing), rather than make a second one.

1. **Start:** "start school mode" shows what will change, then changes it. "Undo that mode" puts it all back.
2. **Today first:** what is due, what is next, and one button to start a focus session. Atlas never starts the timer itself.
3. **Syllabus to timeline:** give Atlas a syllabus (file, photo or pasted text). It lists the dates it found, each with the
   line it came from. You edit, untick wrong ones, then add. Nothing is added before that. The file's text never makes Atlas
   act and is never learned as a fact about you.
4. **Countdown reminders:** "7 days, 2 days and the morning before" on each date, editable per class.
5. **Coach, don't write:** for coursework Atlas asks, outlines and checks, and does not write the answer to hand in. You can
   switch this off. It is an instruction to a small local model, so it can slip; it is help, not a lock.
6. **Weekly review:** what slipped, what is coming, and an offer to quiz you on what you missed.
7. **Advice, honestly:** study methods and planning, yes. Your school's rules, deadlines and credits come from documents you
   give it, shown with their source. Otherwise Atlas says it does not know and to ask your advisor.

Build order: (a) countdown reminders, (b) syllabus to timeline, (c) coach rule and Today view, (d) weekly review. The coach
rule is a new kind of mode setting, so it needs its own recorded decision when built.

## Default look for each mode

Every row is a starting point you can change. Face, colours and font stay as you set them unless the row says otherwise.

| Mode | Desktop screen | Movement | Shown first | Held back |
|---|---|---|---|---|
| Everyday | Yours | Yours | Yours | Nothing |
| Study / School | Custom Grid | Calm | Due dates, to-do list, focus timer, decks | News, suggestions |
| Coding | Custom Grid | Calm | Steps, file changes, to-do list | Humour, suggestions |
| Writing | One box | Still | The text and your notes beside it | Panels, suggestions |
| Research | Custom Grid | Calm | Sources and saved findings | Humour |
| Meeting | Simple | Still | Notes, decisions, to-dos | Sounds, spoken replies |
| Travel | Simple | Calm | Calendar, reminders, directions | Long panels |
| Evening | Just Talk | Calm, dark theme | Chat and tomorrow's reminders | Work suggestions |
| Brief | One box | Standard | Chat only | Extra panels |

On the phone, the same idea applies to movement and to which Home cards come first; the desktop screen column does not apply.

### Rules for any mode

- Approval cards, the emergency stop, the voice controls and the Atlas bar launcher are never hidden.
- A mode can never make Atlas ask less often.
- Your own accessibility choices win: still movement, reduced motion, high contrast, text size and font.
- A change you make while in a mode is offered back as "keep this for Study mode?", never saved silently.
- Every mode has "Reset to the original".
- "Held back" means not offered first. Alarms and reminders still ring.

## What this needs

- New mode settings: movement, theme, card order, and what is offered first. Each is look or ordering only.
- A Modes page in both apps to see and edit each row. Today it is chat only.
- Tests that a mode cannot hide a protected card or override an accessibility choice.

## Not decided

- Whether Study should also pick the Coding or Tasks & Documents model. The proposal is no.
- Whether a school calendar feed can be added beside the one private calendar link Atlas reads today.
