# PC motion: audit, critique and eight signature moments

30 Dec 2026, PC specialist. Code read at `origin/main` f9457cd40 (line numbers from there; paths under `jarvis-desktop/src/`), plus open PRs 2688, 2699-2702. **Nothing was run, timed or seen on a PC. Nothing is built.** Videos were sampled as still frames, plus a frame-by-frame comparison. Labels: [code], [web], [calc], [memory], [my pick].

## Top findings
1. **The face ignores Lively, Liquid and Sci-fi.** It only asks "is it Calm, Still, or faces off?" (`faces.html:6762-6768`). So the biggest moving thing in Atlas is the same in four of the seven choices. This is why the styles feel alike. [code]
2. **A normal finished answer gets nothing on the face.** Only a "deep" long answer, a saved fact or a ticked to-do sends a ring or nod (`face-moments.js`, `momentOf`). The commonest happy moment is missing. The Atlas bar passes no such moments to its face at all; the main window, widget and floating face do. [code]
3. **Thinking always looks the same.** "Working" is folded into "thinking" (`faces.html:8175`). The bar receives real `step` events (`main.js:8241`) and shows them only as words. [code]
4. **While the 8B model works, the face draws at its fastest.** Resting limits cover idle, standby and banked (plus approval for animals), so thinking draws at the screen's full rate on Auto until frames run over budget (`face-pace.js` `restFps`; `faces.html:6943`). On a 144 Hz screen that is up to 144 a second, in every window showing a face. Cost not measured. [code]
5. **Two things move forever while a card waits.** A one-second ticking clock **and** a ring every 1.6 s (`faces.html:6059-6123`). No Calm or Still check is in that function. The draft spec says "three times, then hold". But **Mark was offered the clock on 14 Dec and "tick" is the default**: hold the ring after three, keep his clock unless he says otherwise. [code]
6. **Without real sound, abstract faces fake speech**: a made-up beat at 4.2 a second (`faces.html:5466`). Animals already refuse to ("read as a twitch"). It is the one dishonest movement in the app. [code]
7. **Main window approval cards still snap in and out**, while Mark's least important things (plane, padlock, sparks) are the most animated. [code]

## Critique of the draft spec and videos
**Timid.** "The signature moment" gets two sentences, yet it is the whole idea. The per-style face changes (a hop, a pour, a scan line) are named but have no timing, file or drawing. Nearly every other row says "fade". Safe, but nobody will remember it.

**Generic or machine-looking.**
- The six motion videos use a stand-in ring, not Atlas's face. Comparing Lively, Liquid and Sci-fi with Standard, about **4 in 5 frames score nearly identical** (SSIM 0.985 or more). He cannot judge styles from these.
- Every video demonstrates a list of parts, not a story. The honest walk-through is mostly held stills with cuts, so it shows almost no motion design.
- Its face column changes colour as a **whole slab** (teal, brown, amber). That is the largest colour change on screen, and he asked for colours that don't distract. Keep colour in the face; the panel should stay still.
- Rounded card, glow, fade up 6-8 px: every app does this. Atlas's own things are the light, the rim and running backwards on an error. The spec barely uses them.

**Distracting today.** The ring plus clock (5). A plane 56 px wide crossing the bar for 1.3 s on **every** send. A padlock in the centre for 1.4 s. The hourglass turning forever beside a thinking face. The plane, padlock and hourglass are his picks: offer shorter versions beside them, never swap them silently.

**Right, keep.** Colour fade over 300 ms; speed eased over 220 ms; the first 30 ms mic response; error stops, then runs backwards; flash limits; pausing when hidden; calm approvals; "one moving thing".

**Glass (advice only, for the glass team).** PR 2688's look reads as smoked glass with a coloured backdrop. Real liquid behaviour is mostly *motion*: the pane changes shape and the light slides when it moves. Do not animate blur or rebuild the bend map during movement; PR 2688 rightly waits 280 ms. Its pointer light repaints a gradient, so measure it.

**Open PR 2699** wakes the bar and widget as they are shown, and exempts the bar's own card from the sleep pause. Any new entrance on `.appr` (main window) or `#approval-card` (widget) needs the same exemption, or `@starting-style`: that uses a transition, which the pause rule (`animation-play-state`, `motion.css:73`) does not touch. The wake-then-replay step can now be built on that PR.

## Tools we can use (WebView2 = the Edge engine inside the app)
| Technique | Needs | Verdict |
|---|---|---|
| `linear()` springs | Edge 113 [web] | Use now. One token file |
| `@starting-style`, `allow-discrete` | Edge 117 [web] | Use for cards, menus, toasts in **and** out |
| WAAPI (`element.animate`) | long supported [memory] | Use for anything reversible; never `setTimeout(220)` |
| Whole-page View Transitions | Chrome 111 [web] | **Not in windows with approval cards.** It pauses the page, lays a picture on top, and allows one at a time |
| Element-scoped View Transitions | Chrome 147 [web] | Good, with a check: `if (el.startViewTransition)`. The rest of the page stays usable |
| Canvas 2D on the existing face | already there | The main tool. No new WebGL, no library |

WebView2 updates itself and follows Edge's stable releases; a running app keeps the old version **until Atlas restarts** [web]. Version 152 was due in August 2026 [web], so Chrome 147 features are likely on his PC, but **his version was not checked**. Every use needs a plain fallback.

**Springs to share** [calc] (put in `theme.css`; style files may only choose between them):
- `--spring-settle` 290 ms, no overshoot: `linear(0,.135,.366,.571,.724,.828,.896,.938,.963,.979,.988,.993,1)`
- `--spring-lively` 380 ms, 1.5% over: `linear(0,.068,.218,.391,.556,.695,.805,.885,.941,.977,.999,1.01,1.014,1.015,1.014,1.011,1.008,1.006,1)`
- `--spring-liquid` 446 ms, 3.8% over: `linear(0,.054,.181,.338,.498,.643,.766,.862,.933,.982,1.013,1.03,1.037,1.038,1.035,1.029,1.023,1.017,1.012,1.007,1)`

Springs are for position and size only. Fades use plain `ease-out`. Cards, lock, meters and answers always use `settle` or a fade. Today Lively bounces about 10% on *everything* sharing `--ease`, colours and cards included; 1.5% on fewer things looks more expensive.

## Eight signature moments
One idea joins them: **Atlas holds a light, and the light tells the truth.** Each step is caused by something real. No loops are added. Costs are estimates, not measurements.

**1. Atlas opens from its face.** The bar grows out of the face instead of dropping down.
- Timing: face at full strength on frame 1; bar 280 ms (his number) from the face's centre, 96% to 100% wide, opacity in the first 120 ms; words 60 ms later. Typing works from frame 1. Close: 160 ms back; hotkey 120 ms at most.
- Files: `style.css:157-190` (`transform-origin` at the face), `main.js` `fadeBarOut` (await `animation.finished`, not 220 ms), after PR 2699. Fix the replay bug first.
- Cost: low, one transform. Try it over Acrylic. Calm: fade 240 ms. Still: appears.

**2. It leans in.** You hold to talk, or say "Hey Atlas".
- Timing: first change within one frame. The rim tightens 4% over 180 ms (`settle`) and stays tight while listening, then follows your real voice (30 ms up, 220 ms down, as now). Let go: today's 350 ms inhale. Replaces the fading mic light, so one thing moves.
- Files: `faces.html` `drawSurface` (beside `push`, line 6446). Animals keep their own ear and head poses. The mic's red "on" mark stays, steady.
- Cost: almost none. Calm: colour and a brighter rim only. Still: listening pose, colour and words.

**3. Caught it.** You press send and see the face take the question.
- Timing: one soft point of light goes from the send button to the face in 260 ms on a slight curve; the face dips to 94% as it lands and returns over 290 ms (`settle`). Your words never leave the screen.
- Files: `status-art.js` (a new one-shot beside "send"), `main.js:5125`, main window's send. WAAPI on one 8 px element, transform and opacity only.
- **The paper plane stays the default until he chooses.** Offer: plane / light / nothing. Cost: low. Calm: face dip as a 200 ms brightening. Still: nothing; the status words change.

**4. Growth rings (the big one).** Thinking shows real work.
- Each real `step` event (a file read, a search) lays one short arc on the rim, drawn over 180 ms. Twelve fill a circle; more start a fainter outer ring. If no steps come, **no arcs come**: never invented progress. The arcs hold still; the face's usual slow turn is the only movement.
- Files: `face-moments.js` (`momentOf`: add `step`, passing only the word "step", never what it was); a small `drawSteps` beside `drawMomentRing` (`faces.html:5838`); `jarvis-visual-spec.json` so the phone matches. The bar needs the same relay added if its face is to join in (moment 5 too). Reset on each new question; ignore steps from background jobs.
- Must not look like the approval clock: outside the clock's radius, thin, thinking colour, removed when a card arrives. Not at 40 px, where words do the job.
- Cost: twelve arc strokes a frame. Calm: arcs fade in. Still: arcs appear; they are information, so they stay. This may be the hardest to read at a glance: test on three people first.

**5. The answer lands.** The missing "done".
- Timing: at the first words, thinking's colour fades to answering (300 ms, as now) and paragraph one fades in over 150 ms. At the end, the arcs join into one ring that sinks to the centre over 420 ms, and the light rests slightly brighter for 600 ms, then eases down. No green flash, no sound. Skip it for a stopped or failed answer, a serious moment, and answers under about 2 seconds, or it will nag.
- Files: `main.js:1483` `setPhase("done")` and the main window's equivalent; `faceMoment` new kind `landed`; `main.js:1500-1550` must stop destroying the newest block every 100 ms, or the paragraph fade stays cut short.
- Cost: low. Calm: ring fades in place, no travel. Still: existing tick and words.

**6. Making room.** A card needs your yes; the face politely steps back.
- Timing: the **card appears first, in its final place, buttons never moving** (200 ms fade). Only then the face glides to its smaller size over 290 ms. Three knocks, then the ring holds; his clock keeps ticking. After the PC confirms, the card fades 120 ms and the face returns.
- Files: `jarvis_hud.html:1325-1331` (sizes snap today) and `.appr`; animate the wrapper's transform from old place to new (FLIP), resize the canvas once, at the end. `faces.html:6109` gets the three-knock limit.
- Safety: same in every style; the face glides behind, never over the card; a second card cancels the glide. Cost: medium; one canvas resize. Calm and Still: size changes at once, card fades.

**7. Its real voice, visible.** Speaking makes the rim ripple.
- The last second of Atlas's actual loudness travels outward as two or three gentle waves in the ring's *shape*, at most 3% of its radius. Brightness lift drops from 18% to about 8%, so it is calmer than today. **With no real sound: a steady face and "Speaking", no fake beat.**
- Files: `faces.html` (`voiceLevel` 5486, `synthVoice` 5466, draw step). The sound data already arrives through `face-voice.js`. Abstract ring faces first; animals keep their mouths.
- Cost: about 96 short lines a frame, larger faces only. Calm: today's gentle swell, halved. Still: words and colour. Flash limit still applies.

**8. One thread between places.** The chosen tab's highlight travels, and each style shows itself here.
- Standard slides 200 ms (`settle`). Lively adds the 1.5% spring. Liquid stretches toward the new tab, then gathers (446 ms, `liquid`). Sci-fi draws a line under it in 160 ms. Content below fades 160 ms; it does not slide.
- Files: `jarvis_hud.html:3380` and `paintHudNav` (one shared highlight, FLIP with WAAPI). Later, Settings and Brain. Menus use `@starting-style` and grow from their button in Lively. Content may use a scoped View Transition on `#inspector` only, never `#stage`: approval cards live there (`:4145-4148`).
- Cost: low. A second press mid-way turns round smoothly. Calm: cross-fade 240 ms. Still: instant.

**How the styles reach the face** (`faces.html:6762`, one new reader; flash limits unchanged). Standard: as above. Lively: moment 5 ends with a 1.5% settle. Liquid: colour spreads from the centre over 450 ms. Sci-fi: moment 5's ring closes as a quick clockwise sweep, once.

## What to leave out
Skeleton shimmer, particles, confetti, cursor trails, parallax, cards rising one by one, letter-by-letter text, animated gradients or blur, a permanent breathing glow around panels, and 3D page flips. These are the looks people now read as machine-made, and several cost steady graphics work.

## Order
1. **Foundations:** PR 2699, replay the bar's opening, tokens for the springs, take cards and meters off the bouncy curve, let `await finished` replace fixed waits, face limited to 60 a second while a model answers (Auto only; a rate he picked by hand is respected).
2. **Moments 5, 2 and 6:** biggest gain, little risk. 3. **Moments 1 and 8.** 4. **Moments 4 and 7** after a drawn trial. **Moment 3** only if he picks it.

Prove it: Edge performance trace of each moment with the model answering, before and after, on his PC; graphics use over five idle minutes; every moment watched 50 times. Drop any moment that slows the answer or that he stops enjoying by the tenth time.

## For Mark to decide, from a video made with the real face
Send: plane, light, or nothing? Waiting card: his clock with three knocks, or as now? Growth rings: yes or no? Everything else above follows choices he has already made.

## Not checked
Any running screen, frame cost, his Edge version, how often `step` events arrive, whether the main window receives them, animals in moments 4 and 5 in detail, `mesh` faces, the widget at small sizes.

Sources: [scoped transitions](https://developer.chrome.com/blog/element-scoped-view-transitions), [details](https://developer.chrome.com/docs/css-ui/view-transitions/element-scoped-view-transitions), [whole-page transitions](https://developer.chrome.com/blog/spa-view-transitions-land), [one at a time](https://developer.chrome.com/blog/view-transitions-misconceptions), [`@starting-style`](https://web.dev/blog/baseline-entry-animations), [`linear()`](https://developer.chrome.com/docs/css-ui/css-linear-easing-function), [WebView2 updates](https://learn.microsoft.com/microsoft-edge/webview2/concepts/distribution), [release dates](https://github.com/MicrosoftEdge/WebView2Announcements/issues/137).
