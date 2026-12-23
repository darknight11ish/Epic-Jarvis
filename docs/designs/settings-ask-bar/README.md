# Settings: a "search or change" bar (draft, not built)

2026-12-22. A design for the owner to approve. Nothing here is built.

The owner chose: an ask-first direction; a typed or spoken change is **shown,
then pressed**; the first cards are a **fixed set the owner can swap**.

Pictures: `mockup.html` in this folder (open it in a browser).

## The desktop, top to bottom

1. **One bar:** "Search or change a setting…", ready to type in.
   - A word ("volume") lists the matching settings, as today.
   - A sentence ("turn off web search") shows one row, **"Change it: Web
     search, on → off"**, with a **Change** button. Nothing happens until it
     is pressed. Pressing it does exactly what saying it in chat does, so the
     same approval cards appear.
   - A mic button does the same by voice and shows the words it heard first.
2. **Five cards:** Voice, AI model, Web search, Notifications, Phone
   connection. Each shows what it is now in plain words and one or two buttons.
   "Swap cards" changes which ones show. They never move by themselves. A card
   that cannot reach the PC says "Can't check", never "Off".
3. **A warning card only when something needs you** (PC not connected, an
   approval waiting). It only opens the real card; it cannot approve.
4. **The areas**, with the phone's six names.
5. **All settings:** today's page, including "More settings". Nothing is
   removed.

After a change it says what changed and how to undo it.

## The phone

The same bar, three cards (Voice, AI model, Notifications), then the six closed
headings as today. Buttons are finger-sized.

## Rules that do not move

- No approve button on any card. No "approve all".
- The words "Ask first" are not shown (they already mean approvals).
- No cloud card yet: the cloud switches' wording is being checked.
- Motion follows the "reduce motion" setting. State is never shown by colour
  alone. Everything works from the keyboard.

## What has to be built (roughly in this order)

1. A new PC request that says **what a sentence would change without changing
   it**. None exists today (checked on 2026-12-22: chat matches and acts in one
   step).
2. The cards and the area row on the desktop.
3. The same on the phone.
4. The mic on the bar (the Settings window has no microphone today).

Only settings that can already be changed by saying so get a "Change it" row.
Anything else opens the setting, as search does now.
