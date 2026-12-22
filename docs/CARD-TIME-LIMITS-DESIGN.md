# Longer approval-card time limits: "save it and run it later"

**Status: a design for the owner to approve. Nothing is built, and no time limit
has changed.** Written 2026-12-22. To be built only after the Atlas Live pull
requests (2218 to 2226, and 2319) have landed, because they edit the same file
(`jarvis_gate.py`, the part that decides what needs your yes).

## What you would notice

- A card for a small change on the PC could wait **24 hours**.
- Atlas would not sit and wait for it. It would finish its answer: "I've put up a
  card. If you approve it by tomorrow at 3pm, I'll do it then."
- When you approve, Atlas checks the step again, runs it, and tells you the
  result in that chat and in a notification.
- If the time runs out, the card leaves and you see "Missed" with an
  **Ask again** button. Ask again raises a new card. It never runs the old one.

## The limits

| Kind of card | Today | Proposed |
|---|---|---|
| Sends something, controls a device, or uses a cloud service | 15 min | **10 min** |
| Small change on this PC that you can undo | 15 min | **24 hours**, checked again before it runs |
| Makes Atlas less careful (any switch that loosens a rule) | 15 min | 15 min, no change |
| Pair a device, approval key, bring back the old key, restore a backup | no limit | no change |
| Anything not listed | 15 min | 15 min, no change |

This replaces part of the ruling of 2026-10-23 (question 1). The reason for that
ruling still holds for switches that loosen a rule, so they stay short.

## Which actions get 24 hours

Only the ones on a fixed list. It cannot be worked out from the gate's own
"can be undone, stays on this PC" label: 53 carded actions carry that label, and
many of them are switches that loosen a rule.

Proposed first list:

- add a to-do (`todo_add`);
- add to your notes (`write_notes_after_outside_text`);
- edit a note (`edit_vault_note`);
- create a new office document (`office_create_file`);
- convert pictures into new files (`convert_images`).

## Why it is not just a bigger number

Today the request stays open while its card waits, and the same process then does
the work. The decision of 2026-10-28 refused long waits for that reason. Held
for a day it would tie the chat up, "Stop everything" could not interrupt it, and
a restart would lose it.

So for the 24-hour list only, the request ends at once and the step is saved.

## How a saved step works

1. **Save:** which tool, what it was asked to do, the card's id, a fingerprint of
   the card's exact words, a fingerprint of any file it would change, the chat,
   and the time it runs out. It is encrypted on the PC, like chat history, and
   removed once it ends.
2. **Wait:** nothing is running. The card shows how long is left.
3. **You approve:** the same Windows Hello or phone check as today.
4. **Check again,** all of these, or it does not run:
   - the time has not run out;
   - your rules still allow it;
   - the card, rebuilt now, says exactly the same words;
   - the file it would change has not changed since;
   - it has not already run.
5. **Run once.** It is marked as used before it runs, so it can never run twice.
6. **Report:** what happened, or in plain words why it did not run.

The check in step 4 reuses what Atlas already does for a step you approved a
moment ago (`jarvis_agent.py`, "owed" steps).

## What does not change

- Nothing is ever approved for you, and there is no "approve all".
- A late tap is refused, as today. Deny always works.
- "Stop everything" cancels every saved step.
- Atlas cannot use the result in the same answer. A request with later steps that
  depend on it ("make the file, then email it") stops at the card and says so.

## The work, in order

1. PC: the list, the two new limits, saving and running a step, and the tests.
2. Desktop and phone: "Missed" with **Ask again**, and hours on the countdown.
3. Check the parts that work out their own waiting time (voice setup, speech,
   updates, the key vault) still match their cards.
4. The usual follow-up audit of the new feature.

## Two choices for you

1. **Should a saved step survive a restart of the PC?**
   Yes (recommended: a 24-hour card that vanishes on restart is not really 24
   hours), or no.
2. **Is the first list right?** As above (recommended), or only to-dos and notes.
