# Atlas motion spec, draft 3 (30 December 2026)

For the overhaul plan. Sources: `../motion/today-pc.md`, `today-phone.md`, `research.md`; attacked in `../motion/spec-attack.md`.
Read from code on `origin/main` f9cfd1fc. **Nothing was run or measured on Mark's PC or phones. Nothing is built.**
Mark reviews every animation before it is built.

## Rules
1. Movement says **what changed**, then stops. The more often you see it, the less it moves.
2. **Approval cards, lock and safety controls move the same in every style** (styles may only reduce). No bounce, glow or pulse.
3. Each style has **one signature you can see**, away from the cards. You should be able to name the style from a clip.
4. One moving thing at a time. Face visible: the face moves and waiting signs hold still with words. Face hidden: the sign moves. Card waiting: it arrives, the face's attention ring shows 3 times, then holds.
5. Keep what works: seven choices, one setting for both apps, Plain switches by default, six status pictures, face flash limit, Mark's 28 Dec timings (bar opens 280 ms "slow it down a touch"; soft 260 ms page fade).

## Styles
Numbers are press / arrive / change in ms. PC today uses 90 / 160 / 260 tokens plus per-rule times scaled 0.7, 1.2 or 1.45; phone is below.

| Style | Phone today | Proposed | Signature | Face change |
|---|---|---|---|---|
| Standard (default) | 120/200/280 | keep | Short slide (6 px PC, 8 dp phone) and fade | colour 300 ms |
| Calm | 80/130/180 (faster than Standard) | **160/240/320, fades only** | Nothing slides or grows; slower, softer | 500 ms dissolve |
| Lively | 140/240/340, ~10% overshoot | keep | Menus and sheets **grow from the button you pressed**, one spring | a small hop |
| Liquid | 170/280/390, ~3% | keep | The selected tab's highlight **flows** to the next | colour pours across |
| Sci-fi | 80/140/200 | keep | A thin line **draws the panel's edge once** (large panels, once per visit) | a single scan line |
| Still | 0 | keep, clarified | One still picture per state, swapped with a short colour fade and words | still pose |
| Custom | Standard with parts off | keep | Turn off: faces, switches, pages, cards, status pictures | |

Windows "Animation effects" off and Android "Remove animations" mean Still. In Still, 120 ms colour and opacity fades are allowed (not movement). Ask Mark: may the animals still breathe in Still (his 28 Sep ruling says they "only breathe" there)?
PC leaving fades must finish inside the close wait (fix the wait, do not stretch Liquid's close); hotkey close 120 ms or less.
Liquid and Sci-fi labels promise special switches that only appear when Switch animation is not Plain: reword the label.

## Moment by moment
"Proposed" is Standard; Calm fades only; Still is instant. No style changes cards, lock or safety.

| Moment | Today | Proposed |
|---|---|---|
| Bar opens / closes | PC 280 / 220 ms; click-away and hotkey snap; opening probably plays once | Keep 280 open; every close fades (hotkey 120 max). Wake the window in the same call that shows it, then replay |
| Bar grows with an answer | window steps | keep; new text fades |
| Approval card arrives | PC bar 200 ms 6 px; widget and main window snap; phone fades | 200 ms fade (PC plus 6 px) everywhere |
| Other cards close up | phone glide can overshoot 12-39 dp | no bounce; same for the face/list divider |
| Guard on buttons | 350 ms, from first draw only | restart only when **the app** moves a card (not finger scroll). Hold Approve and approve-swipe; keep Deny live unless a different card moved under the finger |
| Approve / Deny press | 40 ms shrink; phone spring | keep |
| Approval card leaves | phone fades; PC snaps | 120 ms fade on PC too, after the PC confirms |
| Approved padlock | 1.4 s centre; bounces even in Calm; can cover next card | keep the picture; no bounce; hold back if another card waits |
| Needs-you card | snaps | 160 ms fade |
| Waiting, thinking | dots or hourglass from 0 s | after 0.3 s: face moves, sign holds still with words; after 10 s show seconds (not read aloud every second) |
| Answer streaming | phone: paragraphs fade; PC fade cut by repaint | each paragraph fades 150 ms once; no bounce |
| Answer done | ring and tick | keep |
| Errors | face shudder; buzz | red, words, buzz; check the shudder against "a still, concerned look" (28 Sep) |
| Switches | Plain 280 ms | keep |
| Page or tab change | PC 260 ms fade; phone fade + 8 dp | keep both |
| Folding lists | arrows turn, rows pop | rows fade 150 ms |
| Back swipe | snaps if cancelled | springs back 200 ms, no bounce |
| Toasts | snap out | fade 160 ms |
| Lock | phone cut; PC Windows Hello | **locking covers at once; only unlocking fades** (200 ms). No padlock. The phone's PIN pad stays |
| Wrong PIN | words | words, red edge, reject buzz. No nudge |
| Downloads | glide; water fill | keep; never bounce a number |
| Vibration | buzz on the tap, before the PC confirms | approval buzz on the PC's yes; tick at the swipe line (96 dp) |
| Voice level | face swells | keep |
| Floating face / icon | icon ignores Motion | follow Motion |
| Live screen | glow follows voice; badges, record dot | keep; steady in Still; one dot at a time |
| Galaxy, Brain map | assembles; some looks spin 2.4x faster at 144 Hz | fix speed by time, not frames; stop when hidden |
| Stories | page turn, growing tree | keep turn as fade; stop tree when hidden |
| Face studio previews | many move | only the chosen one moves |
| Progress box, first run, "Show me where", send pet | some ignore Motion | follow Motion; "Show me where" steady ring in Still |
| Offline / reconnect | words | never animate the safety strip |
| Empty, loading, theme change, dialogs, drawers | mixed | fade only; no skeleton shimmer; theme 500 ms (keep) |
| Widgets, notifications | phone widgets still; custom notification can loop | keep; notifications obey Motion |

## The signature moment
The face reacting to real state (listening, thinking, needs you, done). Spend the beauty there. Everything else is quiet.

## Fix first (found by reading code; test on a device before changing)
1. Phone: cards and the divider can slide under your thumb while Approve is live.
2. PC: window can stay frozen up to 0.4 s after waking; do this before replaying the bar's opening, and exempt cards from the pause.
3. Still does not still the face, spinner, spring-back or scroll glides.
4. Lively and Liquid: phone cards and PC card overshoot (meters and progress bars too).
5. The bar's opening probably does not replay.
6. Custom "Cards" and "Pages" miss the bar card and Settings.
(PC "Animations off" keeping 120 ms colour fades is deliberate, not a fault.)

## Speed and battery
Animate only position, scale and opacity; never blur; pause every loop when hidden; small phone loops ask 60 Hz.
To prove it: phone `adb shell dumpsys gfxinfo`, PC Edge performance trace, the same ten moments before and after, with the model answering (it shares the graphics cards). No targets are claimed until measured.

## Planned earlier (23 Dec), still on the list
"Reduce flashing" switch; one "how much movement" slider; buttons that grow into cards; smoother lists; glowing orb face.

## Open for Mark (after he watches)
Do the style signatures feel right? May animals breathe in Still? Keep the hourglass, or words only while the face moves?
