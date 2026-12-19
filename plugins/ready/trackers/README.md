# trackers

The owner's own trackers: gas money, sleep, or anything else with a number.
Kept on this PC in schedule.db beside the named lists, never learned, never
sent anywhere.

**Drop-in, and this one replaces NO patch.** Copy this folder into the
backend's `jarvis_plugins\` folder (or run `scripts\add-plugin.ps1 -Name
trackers`) and restart Atlas. Chat already works without it; this folder adds
the two routes the apps use.

- Module the loader calls: `jarvis_trackers.install()` (takes the core's Handler)
- The patch this replaces: none
- Routes: `GET /api/trackers` (every tracker, its newest entries and this
  month's total), `POST /api/trackers` (`do`: create, log, remove, rename,
  delete)

## What it deliberately does not do

No score, streak, goal or advice: a total is a sum of the numbers the owner
gave. No card: it is the owner's own log. Deleting a whole tracker with its
entries is the apps' alone, after their own "are you sure?" - chat only
deletes an empty tracker.
