---
title: Ready for beta?
status: in-progress
area: project
aliases: beta, beta checklist, alpha, leaving alpha
updated: 2027-01-02
---

# Ready for beta?

## What Mark asked

A checklist for when Atlas can be called beta instead of alpha, showing what passes today. Starting point: a new person can install it and do the everyday things without help, each of those has passed on the real PC and phone, nothing gets lost, and updates just work.

## Where it stands

Not ready. Atlas stays alpha. On 2027-01-02, 4 of 33 lines pass.

The rule: a line passes only if it was tried on a real PC or phone and written down. Code tests, emulators and screenshots do not count. PARTLY is not a pass.
Before calling it beta, run the whole list again on one build within one week. Some results below are from older builds.

A. A new person can install it: 0 of 6 pass

- FAIL: the installer has a published release to install. There is none yet.
- NOT TRIED: install on a clean Windows PC by following the guide.
- NOT TRIED: install on a PC with one ordinary graphics card (testing is on a three-card PC).
- PARTLY: first-run set-up walks them through it. It opened, but nothing visibly changed (13 October).
- NOT TRIED: install the phone app and pair it, using only the guide.
- NOT TRIED: someone other than Mark does all of this with no help, and notes where they got stuck.

B. Everyday things, on both PC and phone: 2 of 13 pass

- PASS: type a question and get an answer (PC 13 October, phone 31 December).
- PASS: search the web after a card, with sources (31 December). On 1 January it also raised a search card nobody asked for.
- PARTLY: timers and reminders.
- PARTLY: notes and lists.
- PARTLY: calendar. Passed on the PC (31 October). On the phone, editing was only opened.
- PARTLY: answer an approval card. Deny works. Approving worked on the PC but not from the phone (1 January; fixed, not retried).
- PARTLY: find an old chat. Passed on the phone; not on the PC.
- NOT TRIED: forget something Atlas remembers. Only the memory screens have been opened, on the phone.
- PARTLY: change a setting by asking or on screen.
- PARTLY: the talk button. Only a computer voice, on the phone.
- NOT TRIED: "Hey Atlas" with a real voice.
- FAIL: with the PC out of reach, the phone says so plainly and gives advice that helps (2 January; some fixes since, not retried).
- FAIL: Atlas never says it did something it did not. It has promised a reminder and flashcards it never made (31 December, 2 January).

C. Nothing gets lost: 0 of 5 pass

- PARTLY: back up and restore. One restore into a spare folder worked, run by a script, and left temporary files. The Restore button has not been used.
- NOT TRIED: restore onto a different PC.
- NOT TRIED: chats, memory and settings checked before and after an update. (Pairing was kept on 31 October.)
- FAIL: no typed message disappears. The phone lost one (2 January, reconnect test in pull request 2813).
- NOT TRIED: lose or replace the phone, pair a new one, and find everything still on the PC.

D. Updates just work: 2 of 6 pass

- PASS: update the PC by asking (1 January, about 10 minutes).
- PASS: update the phone by asking (1 January; Android also asked for a tap and a safety scan).
- PARTLY: a failed update puts the old version back. It did once by accident (16 December); never tested on purpose.
- FAIL: an update started from the phone leaves the PC fully set up (31 December; not retried).
- NOT TRIED: an update delivers safety fixes too. One such fix (the fingerprint on a tool switch) has not been retried.
- NOT TRIED: three updates in a row with nothing to fix by hand.

E. Safe to hand to someone: 0 of 3 pass

- NOT TRIED: every safety fix retried on a real device. Two wait: approving from the phone, and that fingerprint.
- NOT TRIED: Stop everything, on the PC and the phone.
- PARTLY: words about self-harm get a kind answer with help numbers. Passed on the phone; not on the PC.

Not part of the bar: the many extra features (story mode, GitHub shortcuts, faces and so on). They can stay rough in a beta if they are labelled that way.

## Open decisions

- The README says all of Atlas's memory is wiped when it leaves alpha. That clashes with "nothing gets lost". Drop the wipe, offer a backup first, or keep it?
- Are lines B the right everyday things? Should voice and "Hey Atlas" be required for beta?
- Who is the new person who tries the install, and on which PC?

## Links

- [Install guide](https://github.com/darknight11ish/Epic-Jarvis/blob/main/docs/INSTALL.md)
- [Field test, 31 December, PC](https://github.com/darknight11ish/Epic-Jarvis/blob/main/docs/FIELD-TEST-2026-12-31-PC.md)
- [Field test, 31 December, phone](https://github.com/darknight11ish/Epic-Jarvis/blob/main/docs/FIELD-TEST-2026-12-31-PHONE.md)
- [Field test, 1 and 2 January](https://github.com/darknight11ish/Epic-Jarvis/blob/main/docs/FIELD-TEST-2027-01-02-PHONE.md)
- [Reconnect test (pull request 2813)](https://github.com/darknight11ish/Epic-Jarvis/pull/2813)
