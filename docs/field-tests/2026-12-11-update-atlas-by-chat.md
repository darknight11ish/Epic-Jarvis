# Field test: start the Atlas update from chat (2026-12-11)

Status: **NOT TESTED** on a real PC or phone. Unit tests only (`backend/test_update_chat.py`).

| # | Try this in chat | Expect | Result |
|---|---|---|---|
| 1 | "update atlas to the latest" when a newer version exists | ONE approval card naming the version and the restart; nothing downloads until you approve | NOT TESTED |
| 2 | Same sentence when already newest | Plain "you are up to date", no card | NOT TESTED |
| 3 | Same sentence with the internet off | Plain "could not reach the server", no card | NOT TESTED |
| 4 | "download the latest Atlas", "is there a newer version" | Same door / same answer | NOT TESTED |
| 5 | Same sentences from the phone's chat | Same answers; card can be approved on the phone | NOT TESTED |
| 6 | "update my phone" | Says the phone app is updated on the phone itself | NOT TESTED |
