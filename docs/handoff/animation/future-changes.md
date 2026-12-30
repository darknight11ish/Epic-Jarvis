# Motion review of what is coming next (30 December 2026)

Motion lead's review of FUTURE changes. Pass/fail list: `motion-checklist.md`. Nothing here is built.
**Evidence.** [code] = I read it: `main` f9457cd4 or the pull request's branch today. [plan] = team documents. [view] = my judgement. No web sources. Nothing was run, timed or seen on a device.

## Top findings
1. **The approval-card fix (PR 2699) closes most of the slip, not all.** [code] It restarts the 350 ms pause when a card *above* comes or goes (`cardPositionKey`). It does not restart when the face/list divider glides (keyboard opening, `HomeScreen.kt:1640`) or when a card above unfolds. In Liquid that glide lasts 390 ms, longer than the pause. It also holds **Deny** (`ApprovalCard.kt:346`), though the motion spec wants Deny live. Still worth merging; list these as follow-ups.
2. **The PC half of 2699 covers only two windows.** [code] `wake()` is called for the bar and the widget. The main window, Brain and Settings still wait up to 0.4 s for the check. That is harmless today because main-window cards do not animate. **The spec adds a fade there, which would recreate the "unseen card" fault.** Wake those windows and exempt their cards *before* adding any card fade.
3. **The new Reader ignores Atlas's own "Still".** [code] The PC checks only Windows' switch (`reader.js:114`), and the phone always glides (`ReaderScreen.kt:198`). It scrolls on *every sentence*, the most repeated movement being added. Small fix, best made before 2700 merges.
4. **The Sci-fi signature clashes with Quiet color.** [plan] Its drawn edge line is "accent", but Quiet allows your color only on the face, focus, send, links and things that are on. Draw it in neutral light.
5. **"Liquid" now means two things.** [code] A Motion style, and the Liquid Glass theme (PR 2688). "Set it to liquid" is unclear by voice. The glass team is relabelling: avoid "Liquid" and plain "Glass" (also taken).
6. **Tabs are the biggest new source of movement.** [plan] Several pages and Settings sections gain them, and the tab highlight is the *only* signature proposed for Liquid. Build one tab part, not one per page.
7. **Safety fixes will remove several cards at once** (Stop clears waiting cards; restart clears old ones). [plan] No motion was planned for a group leaving, and the approved padlock must never play for it.
8. **Old drawings disagree with the newer rules.** [code of the video] The design-v3 video shows a PIN nudge and a padlock opening on unlock. Motion spec draft 3 forbids both. Builders must follow the spec, not the video.

## Every change, with its motion, risk and owner

| Change | State | Motion it needs | Clash or risk | Owner |
|---|---|---|---|---|
| **A. Approval and safety** | | | | |
| Five screen faults (2699) | Open | None new | Findings 1, 2 | Overhaul lead; safety for card timing |
| Whole long card, no cut text | Agreed | None. Text present at once; no unfolding while Approve is live | Tall card pushes buttons: they must not move after arming | Safety |
| Stop takes cards away; restart clears old ones | Agreed | All fade together, 120 ms, no stagger, then a line in words | Padlock or approve buzz playing; list jumping | Safety |
| Clearer labels and risk words | Agreed | None | A label that changes on an open card must not animate; pause again if meaning changed | Safety |
| App lock and PIN | Being built | Locking covers at once; unlock fades 200 ms; dots appear; wrong PIN = red edge and words | Finding 8. Fading *in* the lock would show private content. "Lock after" timer steps, never sweeps | App lock build |
| Tool switches: "Turn on notes search?" | Being built | Normal card arrival; "is on" note fades in where the card was; answer follows | Three changes in one second (card leaves, padlock, note). Order: card, padlock, then note; skip the padlock if another card waits | Tool switches build |
| "What can Atlas do?" list, Review button | Being built | "Waiting" to "On" cross-fades 160 ms after the PC confirms | Showing "On" before it is true | Tool switches build |
| **B. Layout** | | | | |
| Tidy Settings, one setup card, Advanced | Being built | Rows fade 150 ms; setup bar moves once per finished step | Page fade (260) plus row fade = double fade. Pick one | Tidy screens build |
| Tabs on busy pages, Settings and phone | Drawn | Panel fades about 160 ms; highlight moves in Liquid only | A sideways slide would suggest swiping. Remember the scroll place; a waiting badge changes without bounce | Overhaul lead |
| Privacy page | Drawn | Tab fade only | Numbers for "went out" must not count up | Overhaul; data-flow team |
| Help page, Built and tested | Drawn | Tab fade only | None | Overhaul |
| Side menu 13 to 7 | Drawn | Same as today | Banners must not re-enter on each page | Overhaul |
| Main window, full and simple | Planned | Face leads; content appears together, 200 ms, once | Pop-in one by one looks machine-made (skeptic finding 7). Useful line cross-fades, never scrolls | Overhaul |
| Changing full/simple, old/new look, face size | Planned | One 200 ms cross-fade | Animating real sizes re-lays out the window every frame | Overhaul |
| **C. Atlas bar** | | | | |
| Three bar styles | Planned | Row fades in; window resizes in steps as now | "When typing": row must be ready on the first key press, and Stop must never fade in late. A row changing height moves what is under the pointer | Overhaul |
| Tools drawer | Planned | Opens inside the bar, 200 ms; closes **at once** when a card arrives | Drawer closing and card arriving together: no animation on the drawer in that case | Overhaul |
| Signs (recording, Live, watching) | Planned | Appear at once; fade only on leaving | Two blinking signs at once. Nothing may move beside the mic while held, or the recording cancels | Overhaul; voice |
| Hover/focus icons (copy, read) | Planned | 90 ms opacity, space reserved | Text shifting when they appear | Overhaul |
| **D. Look** | | | | |
| Quiet color, second tint, preset themes | Pictures ready | 500 ms color fade, kept | Finding 4. Mic "open" is shown by color plus a pulse: with both reduced, it needs a dot. Neon must not add glow loops | Colors |
| Current glass look (2688) | Open | Press gives to 96% | See glass note below | Glass |
| Truer iOS-style glass | Being designed | Their design | Same | Glass |
| **E. New screens** | | | | |
| Reader (2700) | Open | Highlight may move 120 ms; scroll only when the line leaves the middle third, about 250 ms; none in Still | Finding 3. "Back to the voice" and "Note this" rows pop in and push the text (`hidden` toggles) | Reader thread |
| "What can go out" (2702) | Open | None needed; rows may fade 150 ms | A long list appearing instantly on the phone can lose your place: keep the heading still | Data-flow |
| Free up space, backup progress, updates | Merged or building | Bar shows real progress only | No bounce past the true number (happens today in Lively and Liquid) | PR manager; backups |
| Voice training: optional, with reminders | Building | One 160 ms fade; no repeat pulse | A reminder that moves is nagging, which breaks "never guilts" | Voice |
| Live screen, mic test | Building | Glow follows real voice; steady in Still | Meter, face and glow all moving: the face or the meter, not both | Voice |
| Skepticism switch | Waiting on tests | Normal switch | None | Skepticism |
| **F. Core and extended** | | | | |
| Switching a feature off | Agreed | Item fades 120 ms, neighbours close up without bounce, words say where to turn it back on | Its animation loops must stop too, not only its jobs. Never remove the item under the pointer or holding focus | Core/extended |
| Phone when the PC is off | Asked | Cross-fade to phone version; safety strip never animates | Flapping if the link comes and goes: wait about 2 s before swapping the layout, warn in words at once | Core/extended |
| Queued: undo for file changes, deliveries, goals | Not started | Follow the checklist | Celebrations: none by default | Each builder |

## Glass: advice only (the glass team owns it)
- [code] Atlas's own note in `liquid.js` says the bar and widget cannot bend what is behind them, because a page cannot read the Windows desktop. Yet both are on the list that gets the bending filter. That looks like work with no visible gain, so test dropping them.
- [code] After a pane changes size, the edge map is rebuilt 280 ms later. While an answer grows, the edge may look wrong and then jump. Check it by eye.
- [code] The bar turns solid the instant a card appears. Correct for safety. Keep it instant, but look at it: it lands with the card's fade.
- [code] Choosing Still removes the bend. A motion setting should not change the material; only its movement and the pointer light should stop. (Windows "Animation effects" off does the same.)
- [view] What makes iOS glass feel alive is mostly how it *moves*: shapes merge, light follows the touch, controls grow out of the pane. Bending edges alone will not get there. Use it on bars, tabs and menus. Never on cards, text or the lock.
- [view] A moving face behind blurred glass makes the blur redraw every frame. The graphics cards are shared with the AI model, so measure with the model answering.

## Are seven motion choices too many?
**For choosing, no. For building and checking, yes, as they stand today.**

- **They mix three questions.** How much moves (Still, Calm, Standard); what flavor (Lively, Liquid, Sci-fi); which parts (Custom). One flat row hides that.
- **They are not distinct enough.** The skeptic compared the motion videos: Lively and Liquid were nearly the same as Standard in about two thirds of frames. The signatures were added to fix that; the videos have not been redone to prove it.
- **Two labels over-promise.** Liquid and Sci-fi promise special switches that Plain, the default, turns off (`motion.js:39-40`, `switchModeFor`).
- **The real sprawl is around the seven:** Custom's 10 parts, 4 switch styles, face movement, still animals, the phone's "Screen transitions", the floating icon's own switch, buzz level. The planned slider and "Reduce flashing" would add two more.
- **Checking cost** [arithmetic]: 7 styles x 2 apps x 4 looks (three themes plus glass) = 56 versions of *every* moment, before the new color themes.

**Recommendation: keep all seven, remove nothing** (you chose them on 21 December and they are on the keep-list). Change how they are shown and built:
1. Show two groups. *How much moves:* Standard, Calm, Still. *With more character:* Lively, Liquid, Sci-fi. *Choose the parts:* Custom.
2. Build by exception: every moment is defined once, for Standard. Calm and Still only subtract. Each character style changes **one signature** and nothing else. New screens then need three checks, not seven.
3. Do not add the "how much movement" slider: the first group already is that. This drops a 23 December idea, so it needs his yes.
4. "Reduce flashing" stays separate: it is about safety, not taste.
5. A style that he cannot name from an unlabelled clip gets redrawn. If it fails twice, *ask* him whether to keep it.

**The case against my own view:** fewer, better styles would likely look more cared-for than seven average ones. If only one gets real polish, it must be Standard, because that is what everyone sees first. Do Standard, Calm and Still fully before any character style.

## Suggested order
1. Reader follows Still, before 2700 merges. 2. Wake every window (finding 2). 3. Merge 2699; plan the divider follow-up. 4. One shared tab part and one shared timing file. 5. Standard, Calm and Still on the three trial screens. 6. The signatures, with new videos using the real face. 7. Glass movement.

## For Mark, later, each with a clip
- Group the seven styles as above?
- Drop the planned movement slider?
- Is Liquid's flowing tab enough to tell it apart?

## Not checked
No device, no speed measured, no phone build. Pull requests were read in their screen parts only. The app lock, tidy screens and tool switches build had no code I could find, so those rows come from the drawings. Bend cost and jumps are inferred from code. Ownership is from the notes; the coordinator should confirm it.
