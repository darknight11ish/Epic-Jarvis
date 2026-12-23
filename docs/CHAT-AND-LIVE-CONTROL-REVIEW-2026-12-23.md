# Running Atlas by chat and Atlas Live: a review (2026-12-23)

**The ask.** "A full review of atlas ability to customize, run, or change otherwise any setting, creating tasks, and more through
both atlas live and regular chat. I will control Atlas almost entirely through chat or Atlas live normally. I also want these
settings effectively represented in the settings and other menus too."

**How this was checked.** About 100 sentences were put to the instant command matcher (`jarvis_quick`) on `main`; the project's
feature and parity checkers were run; open pull requests were looked at. No real model, phone, PC or voice. The sentences are a
sample, not every setting. "Goes to the AI model" is not a failure: the model may still do it, but less reliably.

## The answer

Nearly everything can be asked for, and Live uses the same route as typing. The two weak points are that **most switches need a
tap on a card**, and that **some ordinary sentences are left to the small local model**.

- Atlas itself counts 161 settings and 95 tool switches changeable by asking.
- Menus: `check_feature_controls.py` reports 84 of 84 switches, 47 of 47 rows and 71 of 71 sections; `check_parity.py` is clean.

## Works instantly (tried)

Timers, alarms, reminders (set, move, cancel, snooze), to-do (add, done, remove), calendar (add, move, delete), focus timer,
routines (save, list), study mode on/off, morning briefing time, presets, web search provider, spending limit, lockdown,
connecting Google Calendar, email and GitHub, pairing a phone, theme, text size, glass, stopping animations, face, moving and
hiding desktop cards, speaking speed, undo, opening settings pages.

## Left to the AI model

| Area | Sentences |
|---|---|
| Tasks | rename or repeat an existing reminder; edit a to-do item or move it to another list; "two days before..."; change the briefing time ("change my briefing to 9am"); delete a routine |
| Study | teach me, quiz me, make a study deck |
| Projects and goals | make a project, add a goal, delete a project |
| Modes | make a new mode (#2392 adds this as an instant command) |
| Settings | dark theme, calmer animations, easy-to-read font (#2358), smaller widget, stop joking, change your voice, quiet hours with times, wake sensitivity |

The project's own measurement of the model changing settings (2026-10-13, in `jarvis_agent.py`): 18 of 21 requests with
temperature 0, 13 of 21 at the model's normal setting. It was not re-run after later wording changes.

## Cards

**As reviewed (on `main`):** a switch changed by chat or Live shows a card first in either direction, including turning something off
(`chat_change_needs_card`). The action is `change_own_config`, which cannot be set to skip the card. Look and wording changes apply at
once. A spoken "yes" never approves a card, so in Live you still have to tap. Some settings can only be changed on the PC.

**Changed on this branch (the owner's choice, 2026-12-23):** for a fixed list of switches the safer direction now applies at once, with
undo. Chat history, alarms, reminders, notifications, named choices and number limits keep their cards.

## Misfires found

| Said | What happens | State |
|---|---|---|
| "open the notification settings" | Tries to open a PC program called "notification" ("open notifications settings", without "the", works) | Open |
| "use my phone's microphone" | Answers that controlling your phone from chat is off | Open |
| "rename study mode to focus mode" | Read as renaming a note | #2392 says it fixes this |

## Atlas Live

- Answer buttons are not drawn on the phone's Live screen (#2366 adds them).
- Live could end as "quiet" while an answer was still being made (#2360).
- Files and pictures can be attached in chat only.
- Phone stream mode (off by default) does not run follow-on actions (`LIVE-CHAT-PARITY-2026-12-22.md`, #2362).

## Menus

Settings cards are well covered. **Modes have no screen**, and scheduled modes are set up by chat only. Both belong on the
Modes page in `SCHOOL-MODE-AND-MODE-LOOKS-PLAN-2026-12-23.md`.

## Related pull requests

#2379 (chat no longer sits silent while a settings card waits), #2380 (Settings search offers the change), #2383 (connect
accounts from the phone), #2384 (edit reminders on the phone), #2387 and #2388 (phone may do more), #2392 (modes).

## Suggested order

1. Fix the two open misfires.
2. Make the sentences in the table above instant, tasks first.
3. Add the Modes page.
