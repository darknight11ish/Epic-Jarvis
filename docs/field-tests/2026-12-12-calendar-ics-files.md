# Field test: calendar .ics files (2026-12-12)

**Status: NOT RUN.** Backend only so far, proved by `backend/test_calendar_ics.py`. The screens are not built yet, so nothing here can be driven by a person until the desktop and phone pull requests land.

| # | Where | Do this | You should see | Result |
|---|---|---|---|---|
| I1 | PC | Export the calendar from the Calendar panel (after the desktop update). | A `.ics` file you can open in another calendar app, with the same events. | NOT RUN |
| I2 | PC | Import that file straight back. | A preview that says "0 new, N already here". Nothing saved. | NOT RUN |
| I3 | PC | Import a file from Google or Outlook. | A preview of new events; tapping Add saves them once. | NOT RUN |
| I4 | PC | Import a file with "every 2 weeks". | It comes in once, with a note saying so. | NOT RUN |
| I5 | Phone | Same as I1 to I4 (after the phone update). | Same words and results. | NOT RUN |
