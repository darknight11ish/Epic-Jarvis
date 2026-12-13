# Field test: Atlas remembers your preferred calendar (2026-12-12)

**Status: NOT RUN.** Proved by automated tests only (`backend/test_calendar_preference.py`). Nothing below has been driven on the owner's PC or phone, and none of it counts as a PASS until it is.

| # | Where | Do this | You should see | Result |
|---|---|---|---|---|
| C1 | Desktop chat | Type "which calendar do I prefer". | "You have not told me which calendar you prefer..." | NOT RUN |
| C2 | Desktop chat | Type "I prefer my Google calendar". | "Got it - your Google calendar is the one you prefer." No approval card. | NOT RUN |
| C3 | Phone chat | Type "which calendar do I prefer". | "You prefer your Google calendar." (same PC, same answer) | NOT RUN |
| C4 | Phone chat | Type "use the Atlas calendar". Then on desktop type "add a meeting Tuesday 3pm". | Desktop says you prefer the Atlas calendar and that chat cannot add to it yet. | NOT RUN |
| C5 | Either | Type "forget my calendar preference". Restart Atlas, ask C1 again. | "...not told me..." again; and after C2 a restart still remembers. | NOT RUN |
| C6 | Either | Type "I prefer my Outlook calendar". | Says it cannot, "Nothing was changed". | NOT RUN |
