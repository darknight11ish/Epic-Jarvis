# Motion checklist for every future screen change

30 December 2026. Draft for Mark; not yet a rule. Timings are from `overhaul/motion-spec.md` (draft 3) unless marked *new*.
Answer **Pass, Fail, or Not tested**. "Not tested" is never a pass. One Fail in **Stop** means it does not ship.

**How to test:** record the screen at 60 frames a second or more, step through frame by frame, and test **Standard, Calm and Still**, on PC and phone. Test Lively, Liquid and Sci-fi only where they change something.

## Stop: safety (any Fail blocks the change)

| # | Must be true | How to check |
|---|---|---|
| 1 | Nothing covers an approval card, Stop, or a recording/Live/watching sign | Every frame, with a card waiting |
| 2 | Approve cannot be pressed while the app is moving the card, or for 350 ms after it stops. Your own scrolling does not trigger this | Cause a move: answer the card above, open the keyboard, unfold the card above. Tap during it |
| 3 | Deny still works during that pause, unless a *different* card moved under the finger | Same test. *PR 2699 fails this today* |
| 4 | A card is readable within 200 ms of arriving, also in a window that was hidden or asleep | Hide the window, send a card, show it |
| 5 | Cards, lock and Stop look the same in every style: no bounce, glow or pulse | Compare clips from each style |
| 6 | "Approved", "On" or "Sent" shows only after the PC confirms. The padlock never plays for denied, cleared or expired cards | Delay the PC's reply; then use Stop |
| 7 | Locking hides everything at once (no fade); only unlocking fades | First frame after locking |
| 8 | Nothing flashes more than 3 times in a second | Count in the recording |

## Settings obeyed

| # | Must be true | How to check |
|---|---|---|
| 9 | In **Still**, nothing changes position or size, including scrolling *done by the app*. Colour and opacity may fade up to 120 ms. (The face waits on Mark's answer) | Pick Still in Atlas with the system's animations left ON |
| 10 | Windows "Animation effects" off and Android "Remove animations" give the same result as Still | Turn each off, test again |
| 11 | In **Calm**, things only fade: no sliding or growing | Step through frames |
| 12 | In **Custom**, turning off Cards or Pages stops this screen's cards or pages | Turn each off |
| 13 | With movement off, every state still shows in words or a picture | Take a still picture; can a stranger name the state? |

## Quality

| # | Must be true | How to check |
|---|---|---|
| 14 | You can say in one short sentence what each movement tells the person. If not, remove it | Write the sentence in the change |
| 15 | One moving thing at a time. Face visible: other signs hold still | Pause at the busiest moment and count |
| 16 | No fade on top of a fade (page + tab + row) | Step through one page change |
| 17 | Entering 280 ms or less and leaving no longer than entering, in Standard. Exceptions: theme change 500 ms, status pictures, face | Count frames |
| 18 | Typing, clicking and Stop work from the first frame; no animation delays them | Type while the screen opens |
| 19 | Text being read, and buttons under the pointer, do not shift | Watch a fixed line while things appear |
| 20 | Numbers and progress bars never pass their true value | Test in Lively |
| 21 | Anything interrupted half-way continues from where it is, no jump *(new)* | Reverse it at the midpoint: open then close quickly |
| 22 | Colour in movement follows the Quiet rule; amber only for "waiting for your yes" | Test with Quiet on |

## Speed

| # | Must be true | How to check |
|---|---|---|
| 23 | Only position, scale and opacity are animated: no width, height, blur or shadow | Read the code. An exception must be written down and measured |
| 24 | Every repeating movement stops when its window is hidden, covered by the lock, or its feature is switched off | Processor use drops to the resting level |
| 25 | Not worse than before while the AI model is answering | Same ten moments before and after: phone `adb shell dumpsys gfxinfo`, PC Edge performance trace. No baseline yet: mark "Not tested" |
| 26 | Same speed on a 60 Hz and a faster screen | Time one full turn on each |

## Consistency

| # | Must be true | How to check |
|---|---|---|
| 27 | Times and curves come from the shared list, not typed in by hand (the shared list still has to be made) | Search the change for "ms" and "cubic-bezier" |
| 28 | PC and phone move the same way, or the reason they differ is written down | Two clips side by side |
| 29 | Any changed animation appears in a short clip using the real face and real sizes, and Mark has said yes to it | Link the clip |

**Smallest useful run for a small change:** 1, 2, 4, 9, 15, 19, 23, 27, 29.

**Would today's open changes pass?** From reading the code only: Reader (PR 2700) **fails 9**; screen faults (PR 2699) **fails 3** and partly fails 2; "What can go out" (PR 2702) adds no animation; the current glass look (PR 2688) is **not tested** on 25.
