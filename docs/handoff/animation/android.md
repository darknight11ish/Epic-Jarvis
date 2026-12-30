# Phone motion: audit and eight signature moments

30 Dec 2026, Android motion specialist. Code read at `origin/main` f9457cd4 plus open PRs 2688, 2699-2702. **Nothing was run, measured or seen on a phone.** Labels: [code] read in source, [seen] video frames, [web] official page, [mem] my memory, [pick] my judgement. Paths are under `jarvis-client/app/src/main/java/com/jarvis/client/`.

## Top findings

1. **On the phone, the styles are nearly the same thing.** In the six videos I cut the phone page change side by side: Standard, Lively and Liquid cannot be told apart, Calm is just slower, only Sci-fi and Still differ [seen]. Two of the spec's signatures have little to attach to: "Liquid: the selected tab flows" needs a tab that stays selected, but the phone's `NavRow` (`ui/screens/HomeScreen.kt:2832`) is buttons that open screens, with no highlight. The phone needs its own signatures (below).
2. **The "amazing" part is missing.** Every phone page does one thing: fade and rise 8 dp (`ui/Nav.kt:431-433`). The face, the best thing Atlas has, ends at Home's edge and a second, fresh one starts in Live (`HomeScreen.kt:3726`, `LiveScreen.kt:147, 890`).
3. **Springs will break a privacy guard unless it changes first.** Screenshot blocking is lifted after `enterMs + 20` ms (`MainActivity.kt:1989, 2021`), counted, not observed. A spring has no fixed length, so any new page motion can outlast it. **Clear the flag when the transition reports it is finished.** This must land before moments 1, 2 or 3.
4. **The approve guard is only partly fixed by PR 2699.** It restarts when cards above come or go [code]. It does not restart when the face/list divider glides (`HomeScreen.kt:1636-1644`), e.g. when the keyboard closes. In Liquid that glide is 390 ms, longer than the 350 ms guard. Give the divider a no-bounce 280 ms curve in every style, and restart the guard when it moves. Also: the guard blocks **Deny** too (`ApprovalCard.kt:339`); the spec wants Deny live.
5. **The approve buzz says "done" too early.** `APPROVED` plays on the tap (`ApprovalCard.kt:390`), the padlock only after the PC's yes (`JarvisRuntime.kt:9344`). If the PC refuses, his hand was told a lie.
6. **PR 2700's Reader (new):** the sentence highlight jumps in one frame and the list glides with `animateScrollToItem`, which ignores Still. Fix in that PR: 150 ms colour fade; `scrollToItem` when `motion.reduced`.
7. **PRs 2701 and 2702** add nothing that moves. **PR 2688 (glass)** on the phone is a still colour field and see-through cards, no bending. See "Advice on glass".
8. Older faults in `../motion/today-phone.md` still stand on this commit; I re-checked back-swipe snap (`Nav.kt:369`), loops read too early (`WorkingDots.kt:29`, `StatusArt.kt:105`) and card glide using the bouncy curve (`HomeScreen.kt:2226`).

## Critique of the spec and videos (phone only)

- **Right, keep:** cards and lock identical in every style; one moving thing at a time; Calm slower; locking covers at once; no nudge on a wrong PIN.
- **"8 dp slide and fade" as the default is competent, not loved.** It says "a new page", never "this came from what you pressed".
- **Durations where springs belong.** Back swipes and drags get interrupted. A spring keeps the finger's speed; a timed curve restarts. Use springs for position and size, timed fades for colour and opacity.
- **The Sci-fi line is a flat bar across the top, still lit after the page has settled** [seen]. The spec says it draws the panel's *edge*. As shown it reads as a web loading bar.
- **The videos show a ring, not Atlas's face,** in a phone about a third of real height with a PC bar above it. He cannot judge phone motion from them. Do not ask him to pick phone styles from these; film a real-size phone with a real face.
- **Lively's face hop is 14% growth plus 8 px on every state change** (`modes.py`). States change several times per question; limit it to "done".

## What the app can use (versions)

| Fact | Source |
|---|---|
| minSdk 33, target/compile 36 | `app/build.gradle.kts:199-206` [code] |
| Compose BOM 2026.06.00 = Compose 1.11.3; 1.12 needs compileSdk 37, so stay | build file comments [code] |
| Shared element APIs are stable since animation 1.10; 1.11 improved them | [release notes](https://developer.android.com/jetpack/androidx/releases/compose-animation) [web] |
| No sharing across `AndroidView`, dialogs or bottom sheets | [guide](https://developer.android.com/develop/ui/compose/animation/shared-elements) [web] |
| Material Expressive theming graduated in material3 1.5.0 (Nov 2026) | [release notes](https://developer.android.com/jetpack/androidx/releases/compose-material3) [web] |
| activity-compose 1.12.4, `PredictiveBackHandler` in use, manifest switch on | `Nav.kt:351`, `AndroidManifest.xml:293` [code] |
| AGSL shaders and blur effects work on every supported phone (API 33 / 31) | [mem] |

**Do not upgrade Material for this.** Atlas draws its own controls, so write the spring numbers into `Motion` (`ui/theme/JarvisTheme.kt:187`) with plain `spring()`. No new library, works today. Which material3 the BOM brings was not confirmed.

**Four shared springs [pick]** (damping / stiffness; settle times calculated in `research.md`):

| Token | Standard, Sci-fi | Lively | Liquid | Calm, Still |
|---|---|---|---|---|
| `moveSmall` (chip, knob) | 0.9 / 1400 | 0.7 / 800 | 0.8 / 800 | no movement |
| `move` (page, menu) | 0.9 / 700, ~194 ms | 0.8 / 380, ~326 ms | 0.85 / 380 | fade 240 ms / 0-120 ms |
| `moveBig` (face travel) | 0.9 / 300, ~296 ms | 0.8 / 300 | 0.85 / 260 | cross-fade 320 ms / cut |
| `safe` (cards, divider, lock) | 1.0 / 700, no overshoot, **every moving style** | same | same | fade / cut |

Colour, opacity and height never use a bouncy spring. "Remove animations" in Android means Still, as today.

## Eight signature moments, best first

### 1. One face, everywhere ("the face travels")
Tap Live: the face glides from Home, grows and settles in Live, **still blinking mid-move**. Back returns it. In Settings and Brain it docks as a 40 dp face in the top bar.
- **How:** not `sharedElement` on two `FaceView`s: each has its own clock (`FaceHost`), so the animal would restart. Extend what exists: `FaceLifeLayer` (`ui/parts/FaceLifeLayer.kt:80`) already draws the face over every screen, takes no touches, goes home for a card, and `faceHome()` (:194) records its spot and empties it. The work is handing one `FaceHost` between `LooseFace` and `FaceView`.
- **Values:** `moveBig`; shallow arc, peak 24 dp; labels fade 150 ms after 80 ms.
- **Trap:** animals are traced in 15 px size steps, at most 4 kept (`face/CritterFaces.kt:202-225`), so a growing face makes a new buffer every step. Trace once at the destination size and scale the picture.
- **Exceptions:** Tokamak and Membrane use their own surface and cannot travel (`LooseFace.can`): cross-fade panes. A card, error or serious moment: no trip, instant swap.
- **Battery:** about 0.3-0.5 s at full rate per trip. One face, not two, so possibly cheaper than today's overlap. The 40 dp dock is a new constant cost: 15 fps, still after 30 s.
- **Calm:** cross-fade 320 ms. **Still:** cut, same pose and words.

### 2. Back swipe that shows where you are going
The previous screen is really there behind the finger, and letting go early springs home.
- **How:** `ui/Nav.kt:350-467`. `SeekableTransitionState` driving `AnimatedContent`, `seekTo(progress)`, then animate to the end or back [mem; test against 1.11.3].
- **Values:** leaving page to 90%, 24 dp, corners 18 to 28 dp; page behind 96% to 100% with a 30% veil lifting to 0. Cancel: 1.0 / 700.
- **Trap:** the code's comment (:397-401) rejected this because it keeps two screens alive. Answer: compose the old page only once progress passes 3%, with its face held on one frame. If Home's first frame hitches, keep the plain panel for Home only. Never preview a page the app lock covers.
- **First, alone:** the spring on cancel (`:369`), about ten lines, no risk.
- **Needs API 34+** for swipe progress; API 33 gets the normal page change. **Battery:** only while swiping. **Calm:** veil fades, page does not shrink. **Still:** cut.

### 3. Rows open into their page
Tap "Talk and voice": that row's title becomes the page's title, and its plate grows into the page. Back puts it back in the row. Structure you can feel.
- **How:** `SharedTransitionLayout` around `NavScreens`; `sharedBounds` on the plate, `sharedElement` on the title only. Start with Settings, Appearance and Tasks. Keep fade + 8 dp where there is no row (voice commands, notifications).
- **Values:** `move`; old content out 90 ms, new in 150 ms after 60 ms; corner from the plate's radius to 0 (shape is not automatic [web]).
- **Trap:** I found no saved-state holder in the app [code], so check that Back returns to the same scroll position first; otherwise the row it should shrink into is off screen. Not for approval cards, ever.
- **Battery:** negligible. **Calm:** 240 ms cross-fade. **Still:** cut.

### 4. Speaking light: the voice reaches the edge
In Live, today's straight bottom glow (`LiveScreen.kt:934-945`) becomes a soft wave: your colour rises from the bottom, Atlas's falls from the face, and at a handover one drains as the other fills.
- **How:** one small AGSL shader (`RuntimeShader`, API 33) in the same 140 dp strip, level read while drawing as now. Attack 60 ms, release 220 ms so it never flickers; handover 300 ms; wave speed 0.15 screen widths a second.
- **Size limit:** `tools/shader_size.py` refuses faces over 60,000 against Android's 100,000, **but it only measures critter shaders and Nucleus**. Add this one to its list; aim for under 2,000: no loops, no noise stacks. I could not run it (`glslangValidator` is not installed here).
- **Safety:** keep brightness inside the 3-a-second flash limit (`face/Spec.kt:90`); that governor covers the face only, so smooth it here too.
- **Battery:** medium, only while Live speaks and the face already asks for full rate. Battery Saver: today's gradient. **Calm:** gradient, 400 ms. **Still:** steady 40%, as now.

### 5. Your words leave the box and become the question
Press send: the typed line lifts from the box and settles as your bubble; the face turns to "thinking" as it lands.
- **How:** `HomeScreen.kt` message box and thread. The box is not part of the list, so draw one overlay copy between two recorded positions (`onGloballyPositioned`), the FaceLife pattern.
- **Values:** `move`, no bounce, cap 320 ms; up to 3 lines, longer text just fades in. Box ready for typing at once.
- **Plane:** it plays for 1.3 s mid-screen on every send (`JarvisRuntime.kt:15468`, `StatusArt.kt:278`). It is his pick, so **ask**: shrink it to 24 dp from the Send button, 450 ms, or keep.
- **Battery:** negligible. **Calm:** bubble fades 240 ms. **Still:** appears.

### 6. Hands know: a small, honest vibration language
- Card swipe: one light tick on crossing 96 dp, a softer one on crossing back (`ApprovalCard.kt:506`). The line itself does not change.
- **Approve: tick on the press, `APPROVED` only when the PC says yes** (move beside `JarvisRuntime.kt:9344`). Refused: `ERROR`.
- Switch: tick when the knob arrives, only for his tap. Face divider: tick at its smallest size.
- **How:** add `TICK` and `TICK_SOFT` to `ui/Haptics.kt:28`, using `VibrationEffect` primitives (API 30, check `areAllPrimitivesSupported`; fall back to a 10 ms buzz). Keep his level setting and `HapticsTest`.
- **Limit:** no ticks while streaming or scrolling. Never two within 80 ms. **Battery:** negligible. **All styles including Still:** same, since vibration has its own setting (2026-12-08).

### 7. The face makes room for a card
A card arrives: the face looks toward it, moves up to its small size, its light turns amber and rings three times, then holds still. When the PC confirms, the light turns green once and the face returns.
- **How:** today a face too short to draw simply vanishes (`HomeScreen.kt:3698-3704`). Dock it at 40 dp beside "waiting on you" (moment 1's dock) instead.
- **Values:** divider `safe`; card fades 200 ms; rings 3 x 800 ms at 6% growth. The card's own buttons never move after they are live (finding 4 first).
- **Rule:** no light, face or padlock over the card. With the light turning green, the centre padlock could move into the dock: his pick too, so **ask**.
- **Battery:** falls: the face holds after 2.4 s. **Calm:** colour only, 500 ms. **Still:** amber pose and words.

### 8. Answers arrive like writing, then rest
Dots change into the first line in place; paragraphs fade once; the buttons appear in space already kept for them.
- **How:** `HomeScreen.kt:4862-4915`. `AnimatedContent` dots to text, reserved row for the buttons, follow-scroll smoothed only while following (:1807-1821).
- **Values:** 120 ms dots to text; 150 ms per paragraph, opacity only; follow `safe`; buttons 120 ms. Never animate letters or code.
- **Battery:** falls if the dots' value is read inside the draw step and asks for 60 Hz (`Modifier.preferredFrameRate`, Compose 1.9+). **Calm:** 240 ms. **Still:** appears.

**What gives each style its own character on the phone:** Standard, all eight as above. Lively, moments 3 and 5 plus menus use 0.8 / 380 from the pressed button; one face hop on "done". Liquid, moment 4 is fullest and moment 1's arc is deeper; in chips with a lasting choice (Tasks parts, Face studio tabs) the highlight flows, leading edge 240 ms, trailing edge 80 ms later. Sci-fi, moment 3's plate edge is traced once in 260 ms and gone by 400. Calm, fades. Still, poses.

## Advice on glass (their team builds it)
- An iOS-like effect needs the content behind to **bend at the rim**. The usual route: record what is behind into a graphics layer, draw it through an AGSL lens (API 33). Nothing in PR 2688 does this on the phone, and its comments say so.
- Use it on **one or two small floating pieces** (menu row, message box), never on list rows or cards. Hold it still while the list flings if frames slip; turn it off for heat and Battery Saver. High Contrast and approval cards stay solid.
- The nice iOS-like motion is a highlight that slides with a press (`moveSmall`), not a loop. The mesh faces cannot be recorded behind glass [mem].

## Build order [pick]
1. Safety and truth: findings 3 and 4, honest buzz (6), back-cancel spring (2), Reader fixes.
2. Spring tokens in `Motion`, with `MotionStyleTest`; draw-step reads for the loops.
3. Moment 8, then 3, then 5: cheap, seen all day.
4. Moment 1 with 7: the big one; try it with the red panda and Nucleus first.
5. Moment 2's real preview, then 4.

**Prove it:** on the Pixel 9 and OnePlus 10T, `adb shell dumpsys gfxinfo <app> framestats` for the same ten moments before and after, and battery over a 10-minute Live talk. I found no benchmark or baseline-profile setup in the build files; a baseline profile may smooth first-time animations [mem].

**Ask him (cards, one at a time):** padlock and plane: keep in the middle, or smaller and beside what they are about? Should a small face stay in the top bar of other screens? Neither is decided here.
**Not checked:** real frame times, power use, TalkBack during shared moves, foldables, the exact `SeekableTransitionState` behaviour in 1.11.3.
