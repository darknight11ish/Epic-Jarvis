# PC field test, 31 December 2026

The real Atlas app on the owner's PC (0.2.1140). Made-up words only. PARTIAL and
BLOCKED are not passes. Fixes merged after this run have not been retried.

## Worked

- updates: the PC updated to 0.2.1140.
- privacy: the Privacy and Help pages opened; "What left this PC" recorded a web search.
- web search: it asked first, showed the exact words and answered with a source.
- calculator: arithmetic answered.
- questions: "remind me later" asked when; a notes list, a new note, a line added to a note and undo worked.

## Faults

- updating: Settings was blank for over 30 seconds the first time; wrong "model isn't running" advice while it loaded.
- glass theme: on and off worked; the Settings search box hid the "settings match" line.
- story desk: pages and PDF worked; one person showed as finished while a step still said not.
- timers: after a settings command, a timer and list item were refused; "make that 15 minutes" was refused.
- settings by chat: "show steps under answers" said it was on, but none appeared.
- cloud help: the offer and text preview showed; after "Send it" nothing was sent.
- history: "Merge with..." and "Rename" under the chat did nothing; "New conversation" while answering did nothing. A fix for the menu merged later (PR 2754).
- notes: search read only part of a large vault; changing a word in a note did nothing.
- quiz: on pasted text, no questions and no message after a minute.
- progress: while working it showed "Reading an answer aloud" and no step names.
- approvals: a card offered to switch a tool on and Deny worked; its text was cut off in a small box.

## Not tried

Merging and branching chats by click; recording in the story desk.
