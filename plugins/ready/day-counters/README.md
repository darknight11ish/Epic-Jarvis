# day-counters

Day counters: **count up from a day** ("No soda: 12 days") **or down to one**
("Trip to Japan: 30 days to go"), several at once.

**Drop-in, and this one replaces NO patch.** Nothing about `jarvis_hud.py`
changes to add this. Copy this folder into the backend's `jarvis_plugins\`
folder (or run `scripts\add-plugin.ps1 -Name day-counters`) and restart Atlas.

- Module the loader calls: `jarvis_day_counters.install()` (takes the core's Handler)
- The patch this replaces: none
- Routes: `GET /api/counters`, `POST /api/counters` (a new counter),
  `POST /api/counters/edit`, `POST /api/counters/reset`,
  `POST /api/counters/remove`

## The shape, exactly

- **Counters** live in `day_counters.json` in the settings folder, at most 50.
  A count-up counter starts today or on a day you name; Reset starts it again
  and keeps the run that ended as a plain number. A countdown counts to a day,
  and after the day says how long ago it was.
- **The PC's own date** decides today, and a counter on its start day is 0 days.
- **Milestone notes** are optional per counter (on by default): 7, 30, 100,
  200 and 365 days and every year after for a count-up counter; 30, 7 and 1 day
  to go and the day itself for a countdown. At most one a day per counter,
  after 10:00 and outside the PC's quiet hours, shown quietly on the phone.
- **Chat:** "start a day counter for no soda", "start a day counter for no soda
  from March 3", "count down to my trip on June 5", "how many days since no
  soda", "reset my no soda counter", "remove my no soda counter", "my day
  counters".
- **No score, no streak word and no judgement**: a counter says a number of
  days. No approval card, no model tool, never learned from, nothing leaves
  this PC.
