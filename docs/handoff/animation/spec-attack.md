# Attack on motion-spec.md (draft 2)

30 Dec 2026. Source read at `origin/main` f9cfd1fc; nothing run. **Verdict: right safety instincts, not ready for Mark.**

## A. Must change

**1. Standard, Lively and Liquid become the same style.** With spring banned on cards, answers and text, little shows: a 4 px chip slide overshoots 0.4 px (Lively) or 0.1 px (Liquid). The phone's press spring and Plain switch are identical in every moving style (`Parts.kt:117`, `SwitchMotion.kt`). The face is the same. Calm (80/130/180) also has nearly Sci-fi's speed (80/140/200).
*Fix:* give each style one visible signature, away from cards:
- **Standard:** short slide and fade.
- **Calm:** fades only, *slower* than Standard (about 160/240/320).
- **Lively:** menus and sheets grow from the button pressed, one spring (0.8 / 380).
- **Liquid:** the selected-tab highlight flows and stretches to the next tab.
- **Sci-fi:** a thin line draws the panel's edge once.
- Each also gets its own face *transition*, inside the flash limit. Test: Mark can name each from an unlabelled clip.

**2. Fixing fault 5 before fault 2 makes the bar appear late.** Both are real in code. The opening starts invisible (`shell-in ... both`), and `jarvis-asleep` pauses all animation until a 400 ms poll (`draw_sleep.rs`). Replay the opening on every show and the bar can sit invisible for up to 0.4 s. Also, after Esc the opening restarts while hidden and can pause *part-way*, so the bar may next open half-faded.
*Fix:* wake the page in the same Rust call that shows the window, then replay. Exempt approval cards from the pause.

**3. "Still" freezes the one thing that reports state.** The code avoids this on purpose: a frozen face "would stop reporting state at all" (`JarvisTheme.kt`, `Motion.reduced`). It would also hit everyone with system animations off. Nor is the animals' Still option truly still: Mark's ruling says it "only breathes" (DECISIONS, 28 Sep).
*Fix:* one still pose per state, swapped with a short colour fade, words beside it. Ask Mark if breathing stays. Allow 120 ms colour and opacity fades in Still (`style.css:2270` argues this, so fault 7 is partly deliberate).

**4. The card guard, as worded, will annoy or fail.** Fault 1 is real: the 350 ms timer runs once per card id (`ApprovalCard.kt:305`). But "after the card moves" also matches scrolling: dead buttons. It blocks **Deny** too. A missed second cause: the face/list divider glides with the bouncy curve when a card arrives or the keyboard moves (`HomeScreen.kt:1636`).
*Fix:* re-arm only when the app moves a card, never on a finger scroll. Hold Approve and approve-swipe; keep Deny live unless a different card has moved under the finger. Use the no-bounce curve for the divider and the card glide.

**5. The lock contradicts itself.** "No shake by default", yet wrong PIN nudges in Standard, *the default*. "If Atlas gets its own PIN" ignores the phone's existing PIN lock. A 200 ms fade on *locking* could show private content. The padlock already means "approved".
*Fix:* locking covers instantly; only unlocking fades. No nudge anywhere; words, red edge, reject buzz. No padlock on unlock.

**6. His 28 Dec requests go unmentioned.** Comments credit Mark with the page's "soft fade" (260 ms, cut to 180 here) and the bar's 280 ms opening ("slow it down a touch").
*Fix:* keep both and cite him. Hotkey close: 120 ms or less. Matching the close to the style makes Liquid 319 ms; shorten the fade instead.

**7. "One moving thing" is not specified.** Working signs outrank the face, yet the face is "the signature moment".
*Fix:* face visible: it moves, and the hourglass or dots hold still with words (hourglass is his pick: ask). Face hidden: the sign moves. Card waiting: its entrance, then only the face's attention ring, three times, then hold (the 23 Dec plan's M3).

## B. Facts to correct

- "Approval card leaves: Snaps" is wrong for the phone; it already fades (`HomeScreen.kt:2224`).
- "Shared numbers (today's, kept)" are the **phone's**. The PC uses 90/160/260 tokens plus hand-written times times 0.7, 1.2 or 1.45. Keep two columns.
- The PC padlock overshoots even in Calm; "keep" breaks idea 3. Remove it.
- "Face shudder: keep" needs a check against "a still, concerned look at an error" (28 Sep).
- Confirmed in source: fault 6, the PC face in fault 3, and card overshoot in fault 4. Meters and spinner not re-checked.

## C. Missing moments

Decide each, even if "none":
- **Live screen:** glow, speaker handover, start and end; badges; recording dot.
- **Galaxy and Brain map:** assembly, plus a real fault: some looks spin 2.4x faster at 144 Hz.
- **Stories:** page turn; the tree keeps animating while hidden.
- **Face studio:** many moving previews.
- **Progress box, first-run setup, "Show me where"** (ignores Motion), send pet.
- **Offline and reconnect:** never animate the safety strip.
- **Empty and loading screens,** theme change, dialogs, drawers.
- **Vibration:** the approve buzz fires on the tap, before the PC confirms. Add a tick at the 96 dp swipe line.

## D. Unmeasurable or annoying

- "99% / 95% of frames" and "near today's" have no tool, scenario or baseline. *Fix:* phone `gfxinfo`, PC Edge trace, ten named moments.
- Never read "Working, 12 s" aloud every second.
- Sci-fi's sweep gets old: large panels only, once per visit.
- 500 ms Approve guard: no. Heavy cards already wait 2 s.
