# The default Android widget (a plan to approve, not built)

The owner's words (2026-12-27): "I want a lot of thought put into the default
Android widget for Atlas ... part of the core Atlas Android app".

## What it is

The quick-link widget the app already has (`widget/QuickLinkWidget.kt`,
"Connected / Talk") grows up. Copies already on a home screen improve by
themselves; nobody has to add it again or set anything up.

## Sizes

| Size | Shows | Buttons |
|---|---|---|
| 4 x 2 | connection dot, "Atlas", what needs your yes, the next thing coming up | Talk, Note, Timer |
| 4 x 1 | what needs your yes, the next item | Talk |
| 2 x 1 | connection dot | Talk |

## Rules it keeps

- Never an Approve button. Tapping "needs your yes" opens the card in the app.
- With App lock or "Hide memory lists and chat history" on: counts only, no words.
- PC unreachable: the last known items, marked with the time they were read.
- Follows the app's theme and glass setting.
- The widget picker shows a real preview, not the app icon.

## Open choice

**Talk:** today it opens the app and does not start listening. This plan keeps
that unless the owner says otherwise.

## Needs first

The widget button crash fix and the PC's "coming up" address (the two
pull requests from the same field test).
