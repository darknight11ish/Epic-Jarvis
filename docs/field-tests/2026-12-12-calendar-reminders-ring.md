# Field test: calendar reminders now ring (2026-12-12)

**Status: NOT RUN.** Proved by automated tests only (`backend/test_calendar_reminders.py`).
Nothing below has been driven on the owner's PC or phone, and none of it counts as a PASS until it is.

An event's "remind me N minutes before" now puts a normal reminder on Atlas's one scheduler.

| # | Where | Do this | You should see | Result |
|---|---|---|---|---|
| R1 | PC | Calendar panel: add an event 5 minutes from now, "remind me" 2 minutes before. | At the 2-minute mark a "Calendar: <title> at <time> - in 2 minutes" reminder pops up and sounds, like any reminder. | NOT RUN |
| R2 | Phone | Same event, phone connected. | The phone shows the same reminder notification. | NOT RUN |
| R3 | PC | Brain, Coming up list, before R1 fires. | The reminder is listed with the event's time. | NOT RUN |
| R4 | PC | Edit the event's time, then check Coming up. | Still one reminder, at the new time. | NOT RUN |
| R5 | PC | Delete the event, check Coming up. | The reminder is gone. | NOT RUN |
| R6 | PC | Add a daily event with a reminder; let one fire. | Tomorrow's reminder shows up within about 10 minutes. | NOT RUN |
| R7 | PC | Switch the calendar off in settings. | Its reminders disappear; switching on brings them back. | NOT RUN |
| R8 | Both | Snooze a calendar reminder. | It rings again after the snooze, same as any reminder. | NOT RUN |

A reminder whose moment has already passed when you save the event (30 minutes before an event that is 10 minutes away) is not rung. That is on purpose.
