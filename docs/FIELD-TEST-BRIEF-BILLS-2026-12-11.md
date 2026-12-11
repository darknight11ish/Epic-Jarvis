# Field test: bills in the "What changed" brief, 2026-12-11

**Plain answer: not field-tested on real devices.** This session ran on a cloud container with no PC, no mailbox and no phone, so every row below is either PASS (proven by tests on real files) or NOT-TESTABLE (needs the owner's PC or phone). NOT-TESTABLE is not a pass.

| Row | Result | Evidence |
|---|---|---|
| Bill words turn into one of three labels, subject never returned | PASS | `backend/test_brief_changes.py` `t_bills_from_mail` |
| Only NEW bill mail is reported as a change | PASS | same test |
| A failed read is left out of the saved snapshot | PASS | same test |
| Turn-on card names the new read | PASS | same test |
| Briefing, email, base-twin and stale-twin suites | PASS | test_briefing 239, test_email 61, test_base_matches_repo 148, test_base_regeneration 39 |
| Real IMAP read of a real mailbox | NOT-TESTABLE | needs the owner's mail set up on the PC |
| Desktop shows a "Bills" section | NOT-TESTABLE | the app draws any briefing section generically (`briefing.js` maps `sections`); not driven |
| Phone shows a "Bills" section | NOT-TESTABLE | same, `Briefing.kt`; not driven on a device |

**Both apps:** no app code changed on purpose, since both draw every section the PC sends and both blank its lines under "Hide memory lists and chat history".

**To field-test it:** turn on "What changed", email yourself "Your electricity bill is ready", ask for a briefing today and again tomorrow, and look for the Bills section on the desktop and the phone.
