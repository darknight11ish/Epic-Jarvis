# workout

The workout coach: **your own way of training, in your own words**, and the few
settings the coach's code reads to follow it - weight units, days a week, rest
between sets, how to move forward, and things to stay away from - and a log of
what you did, by voice or chat. Kept on this PC, never learned, never sent
anywhere.

**Drop-in, and this one replaces NO patch.** Nothing about `jarvis_hud.py`
changes to add this. Copy this folder into the backend's `jarvis_plugins\`
folder (or run `scripts\add-plugin.ps1 -Name workout`) and restart Atlas.

- Module the loader calls: `jarvis_workout.install()` (takes the core's Handler)
- The patch this replaces: none - this is not a feature that used to be a patch
- Routes: `GET /api/workout/profile`, `POST /api/workout/profile`,
  `GET /api/workout/log`, `POST /api/workout/log`, `GET /api/workout/progress`,
  `GET /api/workout/ideas`

## The shape, exactly

One row: your description (up to 1,500 characters), `units` (`lb` or `kg`),
`days_per_week` (0-7 or none), `rest_seconds` (15-600), `progress` (`weight`,
`reps`, `feel` or `off`) and `avoid` (up to 300 characters). A POST changes only
the fields it names. `{"clear": true}` puts everything back to the start.

Log entries (step 2): the exercise name, and any of sets, reps, weight,
minutes, rounds, how it felt (`easy`, `ok`, `hard`) and a note - only what you
gave. `{"delete": id}` removes one.

Progress (step 3) is read from the log only: history and bests per exercise.
A best is a number you logged - nothing is estimated.

Ideas for next time (step 4) come from your own last sessions and the
progress setting you chose. They hold steady or go easier; one small step
comes only after a session you marked easy, when you chose to add weight or
reps. They are only ideas - you decide.

## What it deliberately does not do

- **There is no built-in plan.** Whatever you describe is the plan; the code
  never reads your words to change a number.
- **It is not learned, at all.** No learner module names this one and it names
  none. `backend/test_workout.py` proves it from the source.
- **It never pushes harder.** A setting can only slow the coach down, and
  `off` stops next-session ideas completely.
- **It makes no medical claim.** It is not a doctor or a trainer.
