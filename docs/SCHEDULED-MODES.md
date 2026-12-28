# Scheduled modes (2026-12-22)

"Every day at 9am switch to the coding preset." "Turn off web search every day
at 11pm." Atlas does it at that time, without you.

## The owner's decision

Asked "Should scheduled modes be built (for example Coding preset at 9am,
offline mode at 11pm)?" with "Yes, ask when needed", "Yes, approve once" and
"Not now", the owner answered: "2, with the option to schedule preset, other
setting changes, tool runs and more. With an initial approval card and
additional cards if there's any interest connection that could compromise
privacy" ("interest" read as "internet").

**2026-12-27:** the owner asked that anything scheduled which needs his yes
gets it at set-up time, and pauses if something differs. So the set-up card now
covers the Internet steps too (below). This replaces "Internet steps still ask
each time".

## How it works

- A mode is a repeat (every day, weekdays, weekly...) and up to 6 steps. A step
  is one of your own sentences that Atlas answers without the AI model, the same
  rule routines use.
- Setting it up raises **one card** (`schedule_repeat`) that lists every step,
  what each really does, which run by themselves and which will ask, and the
  next three times. Nothing is set up if you say no.
- It is a kind of job (`mode`) on the one scheduler, so both apps already show,
  pause, resume and delete it under Coming up. By chat: "what scheduled modes do
  I have", "pause / resume / delete the coding scheduled mode".
- **A mode cannot be edited.** Delete it and set it up again: that is a new card.
- **A time missed** because the PC was off or asleep is skipped, not run later.
- What happened last time shows under the job, and arrives as one notification.

## What a step may be (a closed list; anything else is refused)

| Step | At run time |
|---|---|
| Switch to a preset on this PC | runs by itself |
| Turn a listed setting or a tool **off**; lockdown **on**; quiet time; PC notices and sounds | runs by itself |
| A timer, a to-do item | runs by itself |
| Turn web search, background learning, screen picture or the headless browser **on** | that setting's own card, every time |
| Weather, news, your briefing | covered by the set-up card for 30 days (JARVIS-API 21.19); asks again if your news feeds or weather source change, Lockdown is on, or the approval ran out |

If a step does not work, the later steps wait and a card asks, unless you turn
on "Carry on past a failed step" for that mode. A mode saved before 2026-12-27
keeps asking for Internet steps each time.

The list is in `backend/jarvis_scheduled_modes.py` (`classify`) and is checked
again at every run.

## Limits

- Nothing here can send, buy, publish or delete, approve a card, or do anything
  that needs a fingerprint or Windows Hello. No such step is on the list.
- Approval cards are approved in the apps, which already refuse to approve while
  their event stream is stale. The PC has no "stale stream" of its own: steps
  covered by the card run even if no app is open. A late firing runs nothing.
- A run-time card answered more than an hour later runs nothing.
- Tool runs that need the AI model to decide (the model's own tools) are not
  schedulable. "Offline mode", when it is built, is added with one line in
  `classify`.

## Known gaps

- The set-up card is the scheduler's existing `schedule_repeat` one, whose fixed
  risk line in `jarvis_gate` talks about briefings and "tell me when". The card's
  own text is right.
- No set-up screen in either app: set one up by chat (or
  `POST /api/schedule/add`).
