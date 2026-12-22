# Memory that fits what you are doing: the plan

Written 2026-12-22. **This is a plan. Step 1 is built** (corrections at once with Undo, and the everyday
sentences; `backend/jarvis_memory_fix.py`), and so are the answers about Atlas's own
rules. Steps 2 onwards are not built, and "Quieter recall" is not measured yet. It follows the
memory review of the same day and the owner's answers to short clickable questions.

## What the owner chose

| Question | Answer |
|---|---|
| What memory should be best at first | Different modes, one for each: projects, knowing the owner, past conversations |
| How freely Atlas may save and correct | **Act, then show me.** Everyday facts are saved and corrected at once, with a small note and an Undo. Health, money and private details about others still ask first |
| Where the modes live | The Modes feature Atlas already has (`jarvis_modes.py`) |
| Who switches | **Atlas picks for each question** and shows which it used. The owner can lock one |
| What it is for | All three offered: building things, everyday life, learning and ideas |
| The worst mistake | **Bringing up unrelated things.** Atlas stays quiet unless it is fairly sure, and accepts sometimes missing something |

## What does not change

- Memory stays on the PC. A question that may leave the PC gets none of it.
- Atlas never learns by itself from web pages, emails, documents or tool results.
- Passwords, account numbers and ID numbers always ask.
- Erasing always asks, because it cannot be undone.
- Temporary and private chats use no memory and save none.
- An Off topic stays off in every focus.

## The idea: one memory, three focuses

A **focus** decides what Atlas brings up first. It never decides what Atlas
knows, so nothing seems forgotten after a switch.

| Focus | Brings up first | Already built |
|---|---|---|
| **Projects** | The project's instructions, decisions, next steps and its own facts | Project chats, scoped facts, "what's next on this project" |
| **Personal** | Tastes, routines, people, how the owner likes things done | About you card, pinned facts, fact search |
| **Recall** | What was said before, with a link to the chat | Chat search, on screen only |

**Atlas picks** using fixed word rules, not a model, so it is quick and can be
tested. When the rules are unsure it uses today's ordinary search, and when nothing
fits well it brings up nothing. The line under
the answer names the focus, and "stay in projects" locks it until the owner
unlocks it.

**Two names to keep apart.** "Project Mode" already means the active project and
which AI services its work may use. The new setting is therefore called *memory
focus*, and choosing the Projects focus never changes where words are sent.

## Rules that have to change

1. **Modes may hold a seventh setting, `memory_focus`.** The rule of 2026-12-08
   lets a mode hold six wording and look settings and says a seventh is the owner's
   decision. Building on Modes is that decision. A mode still cannot hold a
   privacy setting, an approval, a tool switch or a limit.
2. **An everyday correction no longer needs a card.** Today any fact that would
   replace another waits for a yes (`check_not_correction`,
   `find_contradiction`), except a thing that moved ("the passport is in the desk
   now"), which already updates without a card. The change will replace the old fact at once only when every other
   automatic-learning check passes, the old fact is certain, and neither fact is
   sensitive or pinned. Anything less is still a card.
3. **Recall: only when the owner asks about the past. DECIDED 2026-12-22.** On 2026-09-27 the owner allowed
   searching old chats "shown on screen only; nothing saved, nothing handed to
   the AI". The Recall focus hands passages to the AI on the PC, which reverses the
   last part. That answer was the recommended option in a list (question 4 of
   `docs/EASE-OF-USE-AUDIT-2026-09-27.md`), and on 2026-12-22 the owner said they did
   not remember it, and then chose "When I ask about the past": the AI on the PC may
   read old chats for questions like "what did we decide last week?", never by itself.

## Where today's rules came from

The owner does not remember setting these and is open to changing them, so each is
listed with its source. "Picked" means chosen from options a Claude session wrote.

| Rule | Source | This plan |
|---|---|---|
| Memory, email, files and passwords stay on the PC | One of the five fixed rules in `CLAUDE.md` | Keep |
| Learn automatically, from the owner's own words only | Owner's decision, 2026-09-24 | Keep |
| Sensitive topics wait for a yes, with a switch to loosen it | Owner's decision, 2026-09-24 | Keep |
| Passwords, account and ID numbers always wait | Decided after safety research, 2026-09-24 | Keep |
| Everyday facts about other people save by themselves | Decided 2026-09-25 | Keep |
| A correction waits for a yes | Written as a safety check with automatic learning, 2026-09-24. Kept on 2026-11-09, when the owner said they do not want to approve every memory card | Loosen, with Undo |
| Facts must use the owner's own words | Safety check, 2026-09-24. A switch to allow rewording was picked on 2026-11-02, off by default | Offer the switch once |
| Old chats are never handed to the AI | Postponed 2026-09-26; screen-only search picked 2026-09-27 | Change: only when asked about the past |
| Habit and mood entries are never learned | Picked 2026-11-02 | Keep |
| The overnight tidy only asks, five cards a night at most | Decided 2026-09-26 | Keep for now |
| Nothing approves cards in bulk | Standing rule in `CLAUDE.md` | Keep |
| Recall improvements stay off until measured on the PC | Decided 2026-09-26, after memory research | Keep, but do the measuring |
| Modes hold wording and look only | Owner asked for modes 2026-12-08; the limit was set while building | Add `memory_focus` |

`jarvis_rules.py` answers questions about these rules in chat. **A step that changes a
rule updates that rule's words there in the same pull request.**

## Build order

Each step is its own pull request, for both apps, and is useful alone.

### Step 1: the foundation

- **Correct, then show.** The old fact is kept as history, never deleted. The
  note reads like "Updated: you live in Leeds (was York)", with Undo.
- **Undo that is safe.** Undo puts the old fact back and retires the new one. It must
  refuse if either was erased or changed since. `unforget()` works this way for
  forgetting, but refuses a fact that was *replaced*, so this needs its own function.
- **Everyday sentences**, answered without the model:
  - "what do you know about me?" gives a grouped summary from saved facts. Today the
    ordinary search returned nothing for it in a words-only test with 12 facts.
  - "that's wrong, my sister is called Anna" goes through the same correction checks.
  - "delete that memory" asks which one when it is not certain.
  - "turn off learning" uses the switch that already exists.
  - "don't bring up my ex" uses the topic controls that already exist.

- **Quiet by default.** Measure "Quieter recall" (built, switched off) on the owner's PC.
  It is meant to drop weak matches. Turn it on only if the numbers improve.

### Step 2: Projects

- Add `memory_focus` to Modes, the word rules, the lock and the line under the answer.
- "Where did I leave off?" answers from the project's work list, goals and
  latest decisions, with dates.
- A fact learned in a project's chat is labelled with that project. This is the
  missing half of step 4 in `docs/PROJECTS-DESIGN.md`.

### Step 3: Recall

- Used only when the question is clearly about a past conversation.
- Passages go to the model on this PC only, and each has a link to its chat.
- Chat history stays encrypted with no search index, because an index would be a
  readable copy of the chats. Search opens them in memory, as it does now, so its
  speed on a large history must be measured first.
- Passages are quoted material. They are never learned from. A chat that read
  outside text keeps that warning when it is quoted.
- Crisis turns are never brought up. One switch turns Recall off at once.

### Step 4: Personal

- The About you card becomes the first thing this focus uses. It is off today, so
  Atlas offers it once and does not turn it on by itself.
- The number of facts fits the question, instead of five every time.

## How we will know it works

A step is finished only when these are true, not when its tests are green.

| Check | Where |
|---|---|
| Learning saves an ordinary fact without "remember". A review found nothing saved after about 2026-11-29, and no record confirms the fix | Owner's PC, **before step 1 is called done** |
| The memory test finds no fewer right facts than before | Owner's PC, real models |
| Fewer unrelated facts. In October about 95% of questions memory could not answer still got one | Owner's PC, real models |
| The focus rules pick correctly on a written list of everyday questions, including ones that should pick nothing | Repository tests |
| Undo restores both facts exactly, and refuses after an erase | Repository tests |

## Risks

- **A wrong automatic correction.** The old fact is kept, the change is shown, and
  Undo puts it back. Anything uncertain is still a card.
- **The wrong focus.** The line under the answer shows it, and unsure means today's
  search.
- **Clashing work.** #2248 (the Atlas rename) changes `jarvis_auto_learn.py`,
  `jarvis_past.py` and `jarvis_projects.py`. Land it before the parts of this plan
  that edit those files. #2299 changes when the overnight tidy runs; this plan
  does not change that.
