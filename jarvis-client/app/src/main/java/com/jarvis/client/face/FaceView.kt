package com.jarvis.client.face

import com.jarvis.client.ui.parts.marksFace
import android.opengl.GLSurfaceView
import android.os.SystemClock
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.viewinterop.AndroidView
import com.jarvis.client.FaceState
import com.jarvis.client.face.gl.MeshFaces
import com.jarvis.client.face.gl.MeshRenderer
import androidx.compose.foundation.Canvas
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.hypot
import kotlin.math.max
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.withTimeoutOrNull
import kotlin.math.min
import kotlin.math.sin
import kotlin.random.Random

/**
 * The shell that hosts a face.
 *
 * **Everything here is shell-level and happens exactly once.** If a face's own
 * draw code ever needs to know about envelopes, crossfades, frame pacing or
 * overlays, it is in the wrong layer — that was the whole finding behind the
 * `state_transforms` block: twenty faces each implementing the same four
 * borrowed states twenty different ways.
 */
@Composable
fun FaceView(
    state: FaceState,
    notches: Int,
    modifier: Modifier = Modifier,
    face: Face = Faces.default,
    bindings: Bindings = Bindings.DEFAULTS,
    /** The owner's microphone, 0..1, per audio frame. Null when the mic is shut. */
    micLevel: () -> Float? = { null },
    /** Atlas's own voice, 0..1, per audio frame. Null when nothing is playing. */
    speechLevel: () -> Float? = { null },
    /**
     * Atlas's voice at the moment being HEARD, read once per frame: writes
     * level, open, wide, round (0..1) into the array (4 long) and returns
     * true while a real voice is playing - `Speaker.mouthNow`. While it is
     * true its level is used instead of [speechLevel] (same voice, but timed
     * to the sound rather than to the audio queue), and the animals' mouths
     * follow it ([FaceFrame.mouth]). False - a typed answer, Quiet, an
     * answer kept on screen - leaves the animals' mouths shut. Must be cheap
     * and must not block: it runs on the UI thread every frame.
     */
    speechMouth: (FloatArray) -> Boolean = { false },
    /**
     * The ground this face draws on — [Spec.BACKGROUND] unless a caller reads
     * [com.jarvis.client.ui.theme.Chrome.well] and passes it, which is the
     * theme's own answer to what the reactor should sit in. Both paths follow
     * it: the `Canvas` faces paint it, and [GLFaceSurface]'s two mesh faces
     * clear their GPU surface to it (handed over on the GL thread, alongside
     * each frame). They used to clear to [Spec.BACKGROUND] whatever the theme,
     * so Tokamak and Membrane sat in a different black from the well around
     * them.
     */
    background: Color = Spec.BACKGROUND,
    /**
     * How much of the glow to draw, as a share of the normal amount: 1 is the
     * glow as designed, 0.25 a quarter of it. The caller folds in the theme's
     * own `Chrome.postScale` and the owner's Glow setting and passes the
     * product.
     *
     * Clamped to 0..1 here, whatever arrives, so this can only ever take
     * light AWAY. The flash limits in [Spec] are written against the glow at
     * its designed strength; a setting that could raise it would be a way
     * round them, and nothing in this app is allowed one. Scales the additive
     * glow sprite on the canvas faces and Tokamak's radial wash; Membrane has
     * no glow of its own to scale.
     */
    glow: Float = 1f,
    /**
     * Calm motion: the face moves at [CALM_MOTION_RATE] of its normal speed,
     * and drops the three positional jolts (the error shake, the tap flinch
     * and the speech push). Never faster than normal, whatever else is set.
     *
     * What it deliberately does NOT touch: the colour patterns and the two
     * flash governors that police them, which still run on real time exactly
     * as before, and state changes, which still animate - a face that stops
     * moving when Atlas changes state has stopped reporting state. The caller
     * decides when this is on (the owner's Motion setting, or the phone's own
     * "remove animations" when that setting says to follow the phone).
     */
    calmMotion: Boolean = false,
    /**
     * Atlas cannot be reached: the link to the PC is down or stale
     * (`JarvisRuntime.faceOffline`, whose rules are [FaceLink]'s). The caller
     * passes [state] as STANDBY then; this adds the one thing that tells the
     * two apart - a thin hollow ring just outside the face, still and
     * unflashing, on every face - and TalkBack says "Atlas isn't connected".
     */
    offline: Boolean = false,
    /**
     * A serious moment (`JarvisRuntime.faceSerious`: a crisis answer is
     * being given or spoken, docs/JARVIS-API.md section 38.1). The animal
     * faces hold a calm, plain, neutral pose - no happenings, gestures,
     * playful poses or tilts - eased in and out over about a second; the
     * mouth still follows the voice. The other faces ignore it.
     */
    serious: Boolean = false,
    /**
     * The owner's "Still" option for the animals ("Keep the animal still",
     * Appearance - `Look.stillAnimal`): they only breathe and blink, eyes
     * resting on you (docs/CRITTERS.md). Eased in and out like [serious].
     * The other faces ignore it.
     */
    stillMotion: Boolean = false,
    /**
     * The face is IDLE because a focus session put Atlas on Quiet
     * (`JarvisRuntime.faceFocusQuiet`): the focus buddy shows, awake, not a
     * sleeping animal. Only TalkBack's words differ ([FaceWords.spoken]).
     */
    focusQuiet: Boolean = false,
    /**
     * A new [face] is shown at once, with its hello and no goodbye from the
     * old one: the Face studio's preview, which sits beside the new name.
     */
    switchAtOnce: Boolean = false,
) {
    val host = remember { FaceHost() }
    var frame by remember { mutableStateOf(host.snapshot()) }

    // The loop below is keyed on face and bindings, not on these. Called
    // directly they would be captured from whichever composition started the
    // loop and never updated — so the first non-remembered lambda a caller
    // passes would freeze the mic at its opening value for the life of the
    // face. rememberUpdatedState is the fix for exactly that shape.
    val mic by rememberUpdatedState(micLevel)
    val speech by rememberUpdatedState(speechLevel)
    val mouthOf by rememberUpdatedState(speechMouth)

    // And `state`, which is the same shape and was the one that mattered.
    //
    // The loop below is keyed on `face, bindings`, so a coroutine started while
    // the face was IDLE held IDLE for the life of the process. Two consequences,
    // and the second is not a performance problem:
    //
    //  - `Spec.fpsFor(IDLE)` is 30, so THINKING and SPEAKING — which ask for
    //    every frame the display gives — were capped at 30 on a panel that had
    //    just been asked for 120, and BANKED and STANDBY never got their 2 and
    //    15, so the battery saving described twenty lines down never happened.
    //  - `advance(dt, wanted = state, …)` begins `if (wanted != state)
    //    onStateChange(wanted)`. So one frame after LaunchedEffect(state) moved
    //    the host to THINKING, the loop handed it the stale IDLE and moved it
    //    straight back — resetting the flash governor and restarting the colour
    //    crossfade each time. The reactor could not leave idle. The single most
    //    visible thing this app does was inert, and no test could see it.
    val liveState by rememberUpdatedState(state)

    // Same shape again: the loop below outlives any one composition, so a
    // Motion setting changed while the face is on screen has to reach it
    // through here rather than being captured once when the loop started.
    val calm by rememberUpdatedState(calmMotion)
    val seriousNow by rememberUpdatedState(serious)
    val stillNow by rememberUpdatedState(stillMotion)
    val offlineNow by rememberUpdatedState(offline)
    val tapsTrick by rememberUpdatedState(face is CritterFace)

    // Clamped once, here, so no draw below can be handed more than 1. NaN is
    // treated as "the designed amount" rather than passed on, because
    // coerceIn lets NaN straight through and a NaN alpha is undefined.
    val glowK = if (glow.isNaN()) 1f else glow.coerceIn(0f, 1f)

    // One glow sprite, painted once and reused.
    //
    // It used to be a Brush.radialGradient built inside the draw: a new
    // ArrayList, two boxed Colors, a new ShaderBrush and — because a
    // ShaderBrush caches its native shader per instance — a fresh
    // RadialGradient and gradient ramp, every active frame. At radius 2.1x it
    // covers essentially the whole canvas, roughly thirty times the fill of the
    // entire particle field, so it was the single most expensive thing on
    // screen and it was being rebuilt sixty times a second.
    val glowSprite = rememberGlowSprite()

    // A tap wakes the sleeping branch of the loop below. In BANKED the loop
    // sleeps half a second between frames, so a tap could sit unanswered for
    // that long - the one moment the face is supposed to react instantly.
    // Conflated: a burst of touches is one wake, not a queue of them.
    val wake = remember { Channel<Unit>(Channel.CONFLATED) }

    // How long the last draw took, for the Auto adjust governor. Written by
    // the Canvas below (main thread) or by the mesh faces' GL thread, read by
    // the frame loop - hence the @Volatile fields inside.
    val drawCost = remember { DrawCost() }

    LaunchedEffect(state) { host.onStateChange(state) }

    // SWITCHING FACES (the owner's decision of 2026-09-28): the face drawn is
    // [shown], which follows [face] with a goodbye and a hello. The leaving
    // animal (or robot - any CritterFace) plays a short goodbye, then the
    // incoming one a short hello; a face that is not a character just fades
    // on its side; under Still, calm motion or a serious moment a character
    // cross-fades instead (CritterPose.switchAlpha, FaceFrame.alpha). Two
    // faces that are neither switch at once, as they always have. Timed on
    // the host's own clock, with a wall-clock cap so a stopped frame loop
    // (the screen off) never leaves it waiting.
    var shownFace by remember { mutableStateOf(face) }
    LaunchedEffect(face) {
        if (face == shownFace) {
            // Switched back while the old face was leaving: it comes back.
            if (host.leaving()) host.beginHello()
            return@LaunchedEffect
        }
        // A face that has hardly been seen yet (the app opening on the
        // default face, and the owner's arriving a moment later) is not a
        // switch the owner made: it is worn at once.
        if (switchesAtOnce(switchAtOnce, host.onScreenS())) {
            shownFace = face
            host.wear(face)
            frame = host.snapshot()
            return@LaunchedEffect
        }
        // A hello still playing finishes first, so a face never jumps back
        // into view half way through coming in.
        val helloBy = System.nanoTime() + SWITCH_CAP_NS
        while (!host.helloDone() && System.nanoTime() < helloBy) delay(SWITCH_POLL_MS)
        if (shownFace !is CritterFace && face !is CritterFace) {
            shownFace = face
            host.wear(face)
            frame = host.snapshot()
            return@LaunchedEffect
        }
        // A mesh face (Tokamak, Membrane) draws on its own GL surface, which
        // cannot fade here: it leaves at once rather than sit still for a
        // second.
        if (!MeshFaces.isMesh(shownFace.id)) {
            host.beginGoodbye()
            val byeBy = System.nanoTime() + SWITCH_CAP_NS
            while (!host.goodbyeDone() && System.nanoTime() < byeBy) delay(SWITCH_POLL_MS)
        }
        shownFace = face
        host.beginHello()
        // The new face's own first frame, in the same change as the face
        // itself: drawn with the leaving face's last frame, a face that is
        // not a character showed fully for a frame before its fade-in began.
        host.wear(face)
        frame = host.snapshot()
    }
    val shown = shownFace

    // A new face's first frames include one-off work (a shader compiling, a
    // point cloud being built), which is not what it costs to keep drawing.
    // An animal may be taken up to Maximum by Auto, and rests by its own rule.
    LaunchedEffect(shown.id) { FaceQuality.onFaceChanged(isAnimal = shown is CritterFace) }

    // The frame loop is suspended while the app is not at least STARTED.
    //
    // withFrameNanos stops on its own when the display stops producing frames,
    // but the 1..15 fps branch below sleeps on `delay` instead - and `delay`
    // keeps firing with the screen off. STANDBY (15 fps) and BANKED (2 fps) are
    // precisely the states the phone sits in while pocketed, so that branch
    // woke the CPU, advanced the host and wrote Compose state for as long as
    // the composition lived, on the two states meant to be the cheap ones.
    // repeatOnLifecycle cancels the whole loop at ON_STOP and starts it again
    // at ON_START; `last` is re-declared inside, so the first frame back is
    // treated as a fresh start rather than one enormous delta.
    val frameLoopOwner = LocalLifecycleOwner.current

    // The panel's refresh rate, as the platform reports it, for the frame
    // budget (see FaceQuality). Asked every couple of seconds rather than
    // listened for: the answer changes when DisplayRate asks for a faster
    // mode, or when the phone drops the rate for battery or heat, and one
    // cached read every two seconds is nothing next to a frame. Never per
    // frame, and stopped with the screen off like the loop below.
    val hostView = LocalView.current
    LaunchedEffect(hostView, frameLoopOwner) {
        frameLoopOwner.lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            while (true) {
                runCatching { hostView.display?.refreshRate }.getOrNull()
                    ?.let { FaceQuality.setPanelHz(it) }
                delay(PANEL_POLL_MS)
            }
        }
    }

    LaunchedEffect(shown, bindings, frameLoopOwner) {
        // False for the block's first run in this effect, which is a new face
        // or new colours on a screen being looked at; true for every later
        // run, each a return from ON_STOP - the screen was off or the app
        // was in the background.
        var returning = false
        frameLoopOwner.lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            // Nobody saw the face while it was stopped, so this is when its
            // clocks are brought back toward zero (FaceClock) - unseen.
            if (returning) host.onLoopStart()
            returning = true
            var last = 0L
            // Every vsync, drawn or skipped: for the divisor count and for the
            // fastest vsync gap seen lately (see FramePacing.vsyncPeriodMs).
            var vsyncs = 0L
            var lastVsync = 0L
            var windowMin = Float.MAX_VALUE
            var prevWindowMin = Float.MAX_VALUE
            var windowCount = 0
            // Which branch drew the last frame. A switch between them makes one
            // gap that belongs to neither, and it is not reported.
            var onVsync = false

            // The voice right now (level, open, wide, round), refilled each
            // frame - one array for the life of the loop, nothing per frame.
            val voiceNow = FloatArray(5)   // (the fifth: seconds until the clip's next phrase end - Speaker.mouthNow)

            // One frame's worth of the host, with the voice read at this
            // instant. The mouth's own level wins while a real voice plays.
            fun step(dt: Float, b: ResolvedBudget): Boolean {
                // The face was switched and this loop is about to be replaced:
                // a frame made now would be for the face that has gone (and
                // FaceView's Canvas would draw nothing with it).
                if (shownFace !== shown) return false
                val voiced = mouthOf(voiceNow)
                return host.advance(
                    dt, liveState, mic(), if (voiced) voiceNow[0] else speech(), bindings, shown,
                    calm || b.calm, b.speed, if (voiced) voiceNow else null,
                    serious = seriousNow, still = stillNow, offline = offlineNow,
                    pace = FaceQuality.pace,
                )
            }

            // Before the very first frame: is this a software renderer (an
            // emulator)? Normally answered long before now - GpuProbe starts
            // with the process - but if not, wait a moment rather than draw
            // one detailed frame too many on a device that may not survive
            // it. Returns at once after the first time.
            com.jarvis.client.platform.GpuProbe.await(GPU_PROBE_WAIT_MS)
                ?.let { FaceQuality.onGpuProbed(it) }

            // The Face editor's readout: frames drawn and their cost, published
            // twice a second (FaceQuality.stats).
            var statFrames = 0
            var statMs = 0f
            var statFrom = 0L
            fun countStat(nowNs: Long) {
                statFrames++
                statMs += drawCost.nanos / 1_000_000f
                if (statFrom == 0L) {
                    statFrom = nowNs
                    return
                }
                val span = nowNs - statFrom
                if (span < 500_000_000L) return
                FaceQuality.publishStats(statFrames * 1e9f / span, statMs / max(1, statFrames))
                statFrames = 0
                statMs = 0f
                statFrom = nowNs
            }

            // One drawn frame, for Auto adjust and for headroom - a few float
            // operations; it never measures anything itself. [effStride]
            // is the stride actually waited this frame - the resting rate's,
            // when it is slower than the active one - so its deliberate wait
            // is not taken for lateness.
            fun report(nowNs: Long, intervalNs: Long, expectedMs: Float, b: ResolvedBudget, effStride: Int = b.stride) {
                countStat(nowNs)
                val periodMs = FramePacing.vsyncPeriodMs(b.panelHz, min(windowMin, prevWindowMin))
                val budgetMs = periodMs * b.stride
                // A mesh face draws on its own GL thread, so its lateness shows
                // in that thread's gaps, not in this loop's.
                val intervalMs = max(intervalNs / 1_000_000f, drawCost.glGapNanos / 1_000_000f)
                val costMs = FramePacing.frameCostMs(
                    drawMs = drawCost.nanos / 1_000_000f,
                    intervalMs = intervalMs,
                    expectedIntervalMs = if (expectedMs > 0f) expectedMs else periodMs * max(b.stride, effStride),
                    budgetMs = budgetMs,
                )
                FaceQuality.onFrame(nowNs / 1_000_000L, costMs, budgetMs)
            }

            while (true) {
                // How far to ease off to save battery, before the pace is read.
                FaceQuality.easeNow(SystemClock.uptimeMillis(), liveState, talks = mouthOf(voiceNow))
                // The resting rate for what the face shows now (FaceHost.restFps):
                // 0 for every frame; an animal's by its own rule (AnimalPace),
                // every other face's by the spec's state_fps.
                val rest = host.restFps(shown, FaceQuality.pace)
                if (rest in 1..DELAY_MAX_FPS) {
                    // STANDBY (15), BANKED (2) and dozing (10) only. They sleep on `delay`
                    // rather than `withFrameNanos` because these are the states
                    // a phone sits in while pocketed, and `delay` asks nothing
                    // of the display between frames; `repeatOnLifecycle` stops
                    // the whole loop once the screen is off anyway.
                    //
                    // IDLE and APPROVAL used to be here too (at 30). They are
                    // on the vsync branch below now, with a stride: a frame
                    // timed by `delay` lands between vsyncs and is shown on
                    // whichever comes next, so on a 120 Hz panel "30 a second"
                    // arrived as uneven gaps of 25 and 33 ms - a visible
                    // judder on an animal's slow, eased movements. The cost is
                    // a cheap callback on each skipped vsync while resting.
                    val stepMs = 1000L / rest
                    // Sleep to the next due instant - or until a tap arrives,
                    // whichever is first. The tap's own frame then draws now
                    // rather than at the end of the step.
                    withTimeoutOrNull(stepMs) { wake.receive() }
                    val now = System.nanoTime()
                    // The first frame, or the first after the vsync branch: its
                    // gap is not this branch's, so it is not reported.
                    val fresh = last == 0L || onVsync
                    if (last == 0L) last = now
                    val interval = now - last
                    val dt = (interval / 1_000_000_000.0).toFloat().coerceIn(0f, 0.25f)
                    last = now
                    onVsync = false
                    val b = FaceQuality.current
                    if (step(dt, b)) {
                        frame = host.snapshot()
                        if (!fresh) report(now, interval, stepMs.toFloat(), b)
                    }
                } else {
                    withFrameNanos { now ->
                        // The fastest gap between vsyncs seen lately, over two
                        // windows of 120 so an old reading ages out. See
                        // FramePacing.vsyncPeriodMs for why it is needed.
                        if (lastVsync != 0L) {
                            val gapMs = (now - lastVsync) / 1_000_000f
                            if (gapMs > 0.5f && gapMs < windowMin) windowMin = gapMs
                            if (++windowCount >= 120) {
                                prevWindowMin = windowMin
                                windowMin = Float.MAX_VALUE
                                windowCount = 0
                            }
                        }
                        lastVsync = now
                        vsyncs++
                        val b = FaceQuality.current
                        // Pace to a whole divisor of the refresh rate (the
                        // kit's divisor rule): with a stride of 2 on a 120 Hz
                        // panel, every other vsync is skipped here and costs
                        // nothing. `last` is left alone, so the next drawn
                        // frame's dt covers the skipped time - frame skipping,
                        // not slow motion. A resting face strides further, to
                        // its resting rate on whole vsyncs (the pick rule,
                        // rounded up: 30 on 120 Hz is every 4th, 60 on
                        // 144 Hz every 2nd, 30 on 144 Hz every 4th = 36).
                        val eff = if (rest > 0) max(b.stride, FramePacing.strideNear(b.panelHz, rest.toFloat())) else b.stride
                        if (eff > 1 && last != 0L && vsyncs % eff != 0L) return@withFrameNanos
                        val fresh = last == 0L || !onVsync
                        if (last == 0L) last = now
                        // Measured on the surface that actually matters, rather
                        // than assumed: the panel drops rate on its own for battery
                        // saver, brightness and heat, and a face driven by an
                        // assumed delta runs at the wrong speed the moment it does.
                        com.jarvis.client.platform.DisplayRate.sample(now - last)
                        val interval = now - last
                        val dt = (interval / 1_000_000_000.0).toFloat().coerceIn(0f, 0.25f)
                        last = now
                        onVsync = true
                        // The accumulated dt is handed to the draw, so motion
                        // covers the same distance - frame skipping, not slow
                        // motion. (FaceHost.advance paces the resting states
                        // itself too, with a little slack, so the two agree.)
                        if (step(dt, b)) {
                            frame = host.snapshot()
                            if (!fresh) report(now, interval, 0f, b, eff)
                        }
                    }
                }
            }
        }
    }

    // The face is the largest thing on the screen and the app's primary status
    // indicator, and to a screen reader it was not there at all: a bare Canvas
    // carries no semantics, so TalkBack treats it as decoration and skips it.
    // Everything the precedence chain resolves - that Atlas has errored, that
    // something is waiting - was available only as colour and motion.
    //
    // A live region, because the point of this surface is that it CHANGES.
    // Polite rather than assertive: it should not interrupt what is being read,
    // and the approval card below it is the thing that actually needs reading.
    //
    // While Atlas cannot be reached it says so, whatever pose is showing:
    // the old link-down ladder ended in BANKED and read "Atlas has notes
    // saved for later" about a PC this phone could not hear (FaceWords).
    val spoken = FaceWords.spoken(state, offline, focusQuiet)
    // The offline ring's colour: the shown state's own bound colour, dimmed
    // toward the ground by that state's `dim` - fixed, not the pattern's
    // colour of the moment, so the ring never breathes or pulses.
    val ringColour = if (offline) offlineRingColour(bindings, state, background) else null
    // The error ring: a thin still arc with a gap at the bottom, on the four
    // animals and the robot only (owner, 2026-09-29; FaceRings). Never while
    // not connected - that face is standby, with its own ring.
    val errorRing = if (!offline && state == FaceState.ERROR && shown is CritterFace) {
        errorRingColour(bindings, background)
    } else {
        null
    }
    Box(
        modifier
            // No Sci-fi line on, over or round a face (the owner, 2026-12-30).
            .marksFace()
            .semantics {
                contentDescription = spoken
                liveRegion = LiveRegionMode.Polite
            }
            // The face's real size, for the error shake and the tap flinch.
            // It used to be learned only from a tap, so until the first tap
            // the shake was 1.5% of one pixel - no shake at all.
            .onSizeChanged { host.onSize(it.width.toFloat()) }
            .pointerInput(Unit) {
                detectTapGestures(
                    onPress = {
                        FaceQuality.used(SystemClock.uptimeMillis())
                        host.onTap(it, size.width.toFloat())
                        wake.trySend(Unit)
                    },
                    // A short tap on an animal: one of its own tricks, when
                    // "Tricks when tapped" is on. (Home's own tap still
                    // opens the Brain - see its tapThrough.)
                    onTap = {
                        if (ExtrasNow.tapIsTrick(tapsTrick, liveState)) {
                            ExtrasNow.trick()
                            wake.trySend(Unit)
                        }
                    },
                )
            }
            .pointerInput(Unit) {
                detectDragGestures(
                    onDragEnd = { host.onDragEnd() },
                ) { change, drag ->
                    change.consume()
                    host.onDrag(drag)
                }
            }
            // PETTING (the owner's decision of 2026-09-28): a long press on
            // an animal pets it, and moving the finger then strokes it; a
            // quick drag still turns the face round, as before. Watched on
            // the Final pass, so it sees the finger whatever the drag above
            // has consumed, and consumes nothing itself. Home's own tap
            // (open the Brain) is left alone on a long press
            // (HomeScreen's tapThrough). The pose ignores it on every face
            // but an animal, and while waiting on you, after something went
            // wrong, asleep or dozing.
            .pointerInput(Unit) {
                awaitEachGesture {
                    val down = awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Final)
                    val slop = viewConfiguration.touchSlop
                    host.onPetDown(down.position.x, size.width.toFloat())
                    wake.trySend(Unit)
                    try {
                        while (true) {
                            val ev = awaitPointerEvent(PointerEventPass.Final)
                            val c = ev.changes.firstOrNull { it.id == down.id } ?: break
                            if (!c.pressed) break
                            host.onPetMove(c.position.x, size.width.toFloat(), slop)
                        }
                    } finally {
                        host.onPetUp()
                    }
                }
            },
    ) {
        val mesh = remember(shown.id) { MeshFaces.rendererFor(shown.id) }
        if (mesh != null) {
            // key(), because the new renderer above is useless without a new
            // view to attach it to. GLFaceSurface is one call site, so
            // AndroidView's factory runs exactly once for it: switching from
            // tokamak to membrane built a fresh MembraneRenderer, kept feeding
            // it frames through `update`, and went on showing the SAME
            // GLSurfaceView still driving the old TokamakRenderer - whose
            // onSurfaceCreated had run, while the membrane's never did. What
            // the owner saw was a motionless torus. Re-calling setRenderer is
            // not an alternative: GLSurfaceView throws if it is called twice on
            // one view, so the view itself has to be new, and `key` is what
            // makes the composition treat it as new.
            //
            // `{ frame }`, a lambda, not `frame`: passing the value here read
            // it during COMPOSITION, so every frame the loop wrote re-ran this
            // whole function - the semantics block, the spoken-state string,
            // GLFaceSurface and AndroidView's update - up to the panel rate.
            // Exactly what FaceHost's own doc warns against. The canvas branch
            // below never had the problem, because it reads `frame` only inside
            // its draw lambda; the lambda gives the mesh branch the same shape,
            // read only where it is used (see GLFaceSurface).
            key(shown.id) {
                GLFaceSurface(mesh, { frame }, shown, notches, background, glowK, drawCost, ringColour)
            }
        } else {
            // The face switch's fade (FaceFrame.alpha), read in the layer only,
            // so a changing alpha redraws the layer and recomposes nothing.
            Canvas(Modifier.matchParentSize().graphicsLayer { alpha = frame.alpha }) {
                // A frame made for another face (the one just switched away
                // from) is never drawn on this one: its fade belongs to that
                // face. Null: the host has not drawn yet - the opening frame.
                val f = frame
                if (f.faceId != null && f.faceId != shown.id) return@Canvas
                // Timed for the Auto adjust governor: two clock reads a frame.
                val t0 = System.nanoTime()
                // The quality tier's `post`: no glow at Low or in battery saver.
                val postGlow = if (FaceQuality.current.post) glowK else 0f
                drawFace(f, shown, notches, glowSprite, background, postGlow)
                if (ringColour != null) drawOfflineRing(size.minDimension, ringColour)
                if (errorRing != null) drawErrorRing(size.minDimension, errorRing)
                drawCost.nanos = System.nanoTime() - t0
            }
        }
    }
}

/**
 * One still picture of [face], for a picker that shows every face at once.
 *
 * Not a small [FaceView]. The picker's own comment says why a grid of live
 * reactors is wrong - twenty frame loops, twenty flash governors, and a phone
 * that can afford one animated surface - so this has no frame loop, no clock
 * and no state: it advances a throwaway [FaceHost] a little over a second of
 * IDLE once, when the face or the colours change, and draws that one frame.
 * The Canvas then redraws only when Compose asks it to (size or colours), not
 * per frame.
 *
 * The two mesh faces (Tokamak, Membrane) get a simple drawn stand-in instead
 * of their real picture: their real picture needs a live `GLSurfaceView` - a
 * GL thread and a GPU context each - which is exactly the cost this exists to
 * avoid, twenty times over. The stand-in is their silhouette in the same
 * colours, not a render of them.
 *
 * Nucleus draws its real picture here, which compiles its shader the first
 * time a thumbnail of it is drawn - once, and only if the picker is opened.
 */
@Composable
fun FaceThumbnail(
    face: Face,
    bindings: Bindings,
    modifier: Modifier = Modifier,
    /** The same ground FaceView takes - pass `Chrome.well` to match Home. */
    background: Color = Spec.BACKGROUND,
) {
    val still = remember(face, bindings) { stillFrameOf(face, bindings) }
    val mesh = remember(face.id) { MeshFaces.isMesh(face.id) }
    Canvas(modifier) {
        if (mesh) {
            drawMeshStandIn(still, face, background)
        } else {
            // No glow sprite: IDLE is not an active state, so drawFace would
            // not draw one anyway, and a still picture is no reason to hold a
            // bitmap per thumbnail.
            drawFace(still, face, notches = 0, glow = null, background = background, glowScale = 1f)
        }
    }
}

/**
 * One tile's offscreen picture. Every tile of one animal is the same size, so
 * sharing the face's picture made them all show whichever was drawn last.
 */
class OwnLayer {
    var node: android.graphics.RenderNode? = null
}

/**
 * One still picture of an animal dressed as [look] says, for the Face studio's
 * tiles. Like [FaceThumbnail] it has no clock: [draw] shows the same moment
 * each time, with the clothes and garlands that are ready by then.
 */
class FaceStill(private val face: CritterFace, bindings: Bindings, look: Look) {
    private val frame = FaceHost(ExtrasFeed(fixed = look)).let { host ->
        repeat(STILL_FRAME_STEPS) { host.advance(1f / 30f, FaceState.IDLE, null, null, bindings, face) }
        host.snapshot().copy(still = true, ownLayer = OwnLayer())
    }

    fun DrawScope.draw(background: Color) = drawFace(frame, face, notches = 0, glow = null, background = background, glowScale = 1f)
}

/**
 * About a second and a quarter of IDLE, in the same 30 fps steps the live
 * loop takes for that state - enough for the angles to leave zero, so a
 * thumbnail is not every face at its starting pose, and for the colour to be
 * the resolved one rather than the host's initial placeholder.
 */
private fun stillFrameOf(face: Face, bindings: Bindings): FaceFrame {
    val host = FaceHost(extras = null)
    repeat(STILL_FRAME_STEPS) {
        host.advance(1f / 30f, FaceState.IDLE, null, null, bindings, face)
    }
    return host.snapshot().copy(still = true)
}

private const val STILL_FRAME_STEPS = 38

/** How often FaceView re-reads the panel's refresh rate. Never per frame. */
private const val PANEL_POLL_MS = 2_000L

/**
 * Resting rates at or under this sleep on `delay` (standby's 15, banked's 2);
 * faster ones stride on vsync. See the frame loop.
 */
private const val DELAY_MAX_FPS = 15

/**
 * How long a face's frame loop waits, once per process, for GpuProbe's answer
 * before its first frame. Normally the answer is already in; this only
 * matters if the probe is still running when Home first appears.
 */
private const val GPU_PROBE_WAIT_MS = 800L

/**
 * What the last frame cost, for the Auto adjust governor (see
 * [FaceQuality.onFrame]). Written by whichever thread draws - the main thread
 * for a canvas face, the GL thread for a mesh face - and read by the frame
 * loop on the main thread, hence @Volatile. Two longs: nothing allocated per
 * frame.
 */
internal class DrawCost {
    /** How long the last draw call itself took. */
    @Volatile var nanos: Long = 0L

    /**
     * For a mesh face: the gap between the starts of its last two GL frames,
     * or 0. A slow GPU shows here, on the GL thread, and never in the main
     * thread's own frame gaps. Always 0 for a canvas face.
     */
    @Volatile var glGapNanos: Long = 0L
}

/**
 * A mesh face's renderer, timed. Every call goes straight through to [inner];
 * this only reads the clock around `onDrawFrame`, on the GL thread, and
 * writes two longs into [cost].
 */
private class TimedRenderer(
    private val inner: MeshRenderer,
    private val cost: DrawCost,
) : GLSurfaceView.Renderer {
    private var lastStart = 0L

    override fun onSurfaceCreated(gl: javax.microedition.khronos.opengles.GL10?, config: javax.microedition.khronos.egl.EGLConfig?) {
        lastStart = 0L
        inner.onSurfaceCreated(gl, config)
    }

    override fun onSurfaceChanged(gl: javax.microedition.khronos.opengles.GL10?, width: Int, height: Int) {
        inner.onSurfaceChanged(gl, width, height)
    }

    override fun onDrawFrame(gl: javax.microedition.khronos.opengles.GL10?) {
        val start = System.nanoTime()
        val gap = if (lastStart == 0L) 0L else start - lastStart
        // A long pause (the face was off screen, nothing asked for a frame) is
        // not a slow frame, so it is not reported as one.
        cost.glGapNanos = if (gap in 1L..GL_GAP_MAX_NANOS) gap else 0L
        lastStart = start
        inner.onDrawFrame(gl)
        cost.nanos = System.nanoTime() - start
    }
}

private const val GL_GAP_MAX_NANOS = 1_500_000_000L

/**
 * The mesh faces' silhouettes, for [FaceThumbnail] only - see there for why
 * they are not the real render. Proportions follow the renderers' own
 * numbers (Tokamak's ring radius 0.72 and tube 0.29, viewed from its -0.55
 * pitch; Membrane's disc from its -0.72 pitch), so the stand-in is at least
 * the right shape and size.
 */
private fun DrawScope.drawMeshStandIn(f: FaceFrame, face: Face, background: Color) {
    drawRect(background, size = Size(size.width, size.height))
    val w = size.minDimension
    val cx = size.width / 2f
    val cy = size.height / 2f
    val r = w / 2f * 0.5f * face.fit
    val hot = dimmed(f.swatch.a, f.dim, background)
    val cool = dimmed(f.swatch.b, f.dim, background)
    if (face.id == "tokamak") {
        // A torus seen from above at an angle: one thick elliptical band.
        val ring = r * (0.72f / 1.01f)
        val squash = sin(0.55f)
        val tube = r * (0.29f * 2f / 1.01f)
        drawOval(
            color = cool,
            topLeft = Offset(cx - ring, cy - ring * squash),
            size = Size(ring * 2f, ring * 2f * squash),
            style = Stroke(width = tube),
        )
        drawOval(
            color = hot,
            topLeft = Offset(cx - ring, cy - ring * squash),
            size = Size(ring * 2f, ring * 2f * squash),
            style = Stroke(width = tube * 0.18f),
        )
    } else {
        // A drum skin seen at an angle: a disc with its rings.
        val squash = sin(0.72f)
        drawOval(
            color = cool,
            topLeft = Offset(cx - r, cy - r * squash),
            size = Size(r * 2f, r * 2f * squash),
        )
        for (i in 1..3) {
            val rr = r * i / 4f
            drawOval(
                color = hot.copy(alpha = 0.9f - i * 0.2f),
                topLeft = Offset(cx - rr, cy - rr * squash),
                size = Size(rr * 2f, rr * 2f * squash),
                style = Stroke(width = r * 0.04f),
            )
        }
    }
}

/**
 * The two-layer stand-in for [drawFace], for a face [MeshFaces] hands a real
 * `GLSurfaceView.Renderer` instead of a `DrawScope` body. A `GLSurfaceView`
 * is its own `Surface`, not a `DrawScope` call, so it cannot be interleaved
 * between [drawFace]'s background/glow/overlay draws the way a normal face's
 * body is - it is a whole layer underneath a second, much smaller Canvas
 * that draws only the shell-level pieces every face still needs: the
 * approval clock, the notch ring, the tap ring. The GL surface clears to
 * [background] itself (handed to the renderer with each frame, on the GL
 * thread - see `MeshRenderer.setFrame`), so there is no separate background
 * rect to paint here.
 *
 * [frame] is a function, not a value, so that reading it is never a
 * composition read: it is called only inside AndroidView's `update` block and
 * the overlay Canvas's draw lambda. Compose watches the reads inside `update`
 * and re-runs just that block when the frame changes, and a read inside a draw
 * lambda re-runs just the draw - so a new frame costs one GL upload and one
 * overlay redraw, and nothing recomposes.
 *
 * Two things every canvas face gets are deliberately skipped for a mesh
 * face: the additive glow sprite, and the shake/flinch/speech-push
 * positional wobble. Both are z-order tricks specific to one `DrawScope`
 * pass (the glow relies on the face's own opaque strokes being drawn
 * OVER it, which only makes sense as two draws on the SAME canvas) and
 * do not have an honest equivalent split across two separately composited
 * surfaces - guessing at one without a device to look at it on was a worse
 * risk than a mesh face sitting still while every other face flinches.
 */
@Composable
private fun GLFaceSurface(
    mesh: MeshRenderer,
    frame: () -> FaceFrame,
    face: Face,
    notches: Int,
    background: Color,
    glow: Float,
    drawCost: DrawCost,
    /** The offline ring's colour, or null for no ring (see FaceView's `offline`). */
    ringColour: Color?,
) {
    val lifecycleOwner = LocalLifecycleOwner.current
    // AndroidView's factory runs exactly once per call site and hands back
    // the same instance on every later recomposition - this just keeps that
    // instance reachable from the DisposableEffect below, which runs
    // independently of it.
    var glSurfaceView by remember { mutableStateOf<GLSurfaceView?>(null) }

    // fillMaxSize, not matchParentSize: this composable is called from
    // inside the caller's Box, not written inline as its content lambda, so
    // there is no BoxScope receiver here for matchParentSize to resolve
    // against. The two fill the same space in this case regardless, since
    // nothing else inside that Box competes with either child for it.
    AndroidView(
        modifier = Modifier.fillMaxSize(),
        factory = { ctx ->
            GLSurfaceView(ctx).apply {
                setEGLContextClientVersion(3)
                // The torus mesh needs real depth testing - the near wall
                // has to hide the far one - and GLSurfaceView's own default
                // config carries no depth buffer at all unless one is asked
                // for. RGBA8888 plus a 16-bit depth buffer, no stencil, and
                // now 4x multisampling where the device has it: the kit's
                // WebGL context antialiases its mesh edges, and without it
                // the torus and drum silhouettes were single-sample
                // staircases. Falls back to exactly the old config.
                setEGLConfigChooser(com.jarvis.client.face.gl.GL.MsaaConfigChooser())
                // Wrapped only to time it for the Auto adjust governor; every
                // call goes straight through to the face's own renderer.
                setRenderer(TimedRenderer(mesh, drawCost))
                renderMode = GLSurfaceView.RENDERMODE_WHEN_DIRTY
            }.also { glSurfaceView = it }
        },
        update = { glView ->
            // Read once, here on the UI thread, into a local the GL-thread
            // lambda captures - never read from inside queueEvent, which runs
            // later on another thread.
            val f = frame()
            // Dimmed toward the same ground the surface now clears to, as the
            // canvas faces do, so a dimmed state fades into the well it is
            // actually drawn on rather than into a different black.
            val hot = dimmed(f.swatch.a, f.dim, background)
            val cool = dimmed(f.swatch.b, f.dim, background)
            glView.queueEvent { mesh.setFrame(f, hot, cool, face.fit, background) }
            glView.requestRender()
        },
    )

    // GLSurfaceView owns a real GL thread and EGL context that has to be
    // told explicitly to pause and resume - Compose disposing the AndroidView
    // is not enough on its own, and neither is leaving it to the Activity,
    // since this can be torn down by navigation while the Activity itself
    // stays resumed.
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_PAUSE -> glSurfaceView?.onPause()
                Lifecycle.Event.ON_RESUME -> glSurfaceView?.onResume()
                else -> Unit
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
            glSurfaceView?.onPause()
        }
    }

    Canvas(Modifier.fillMaxSize()) {
        val f = frame()
        val w = size.minDimension
        val cx = size.width / 2f
        val cy = size.height / 2f
        val radius = w / 2f * 0.5f * face.fit
        val hot = dimmed(f.swatch.a, f.dim, background)
        val cool = dimmed(f.swatch.b, f.dim, background)
        // The quality tier's `post`: no glow at Low or in battery saver.
        val glowNow = if (FaceQuality.current.post) glow else 0f

        // Tokamak's own reference composites a soft, centre-bright radial
        // wash back over its GPU mesh output after drawing it (the `gr0`
        // gradient in its own draw() in the desktop's faces.html). Ported as
        // a post-layer here for the same reason: it already IS one on the
        // reference, not a new choice made to fit this split.
        //
        // It is this face's glow, so the Glow setting scales it the same way
        // it scales the canvas faces' sprite - down only, `glow` is 0..1.
        //
        // The kit's wash reaches half its canvas (`S * .5`), and its canvas
        // is S = 4 radii here (TokamakRenderer draws the torus at the kit's
        // `S * 1.05` on that same S) - so the wash is 2 radii. It was 2.5, a
        // wash a quarter wider than the kit's; narrowing it only ever takes
        // light away.
        if (face.id == "tokamak" && glowNow > 0f) {
            // The brush is built once per (colour, glow, radius) change, not
            // once per frame: a fresh colour list, a RadialGradient ramp and a
            // ShaderBrush every active frame is the cost this file already
            // removed for the canvas glow at :208-217 (the 2026-10-24 round-2
            // audit, L7).
            translate(cx, cy) {
                drawCircle(brush = tokamakWashBrush(hot, glowNow, radius), radius = radius * 2f, center = Offset.Zero)
            }
        }

        when (f.overlay) {
            Spec.Overlay.CLOCK -> drawApprovalClock(cx, cy, w, hot, f)
            Spec.Overlay.NOTCHES -> drawNotches(cx, cy, w, cool, notches)
            else -> Unit
        }

        drawMomentRing(cx, cy, w, hot, f.momentRing)

        val at = f.ringAt
        if (at != null && f.ringFrac in 0f..1f) {
            drawCircle(
                color = hot.copy(alpha = (1f - f.ringFrac) * 0.6f),
                radius = w * Spec.TAP_RING_FRAC * f.ringFrac,
                center = at,
                // The kit's `max(1, w * 0.006)`: a line that scales with the
                // face, not a fixed 2 px that is a hairline on a big screen.
                style = Stroke(width = max(1f, w * 0.006f)),
            )
        }

        if (ringColour != null) drawOfflineRing(w, ringColour)
    }
}

/** Everything the draw needs, computed once per advanced frame. */
data class FaceFrame(
    val state: FaceState,
    val swatch: Swatch,
    val angle: Float,
    val tableAngle: Float,
    val motion: FaceState,
    val amp: Float,
    val speechPush: Float,
    val dim: Float,
    val overlay: Spec.Overlay,
    val clockFrac: Float,
    /**
     * Whether approval's clock ticks (ApprovalLook.TICK) - drawn with the
     * twelve marks of a clock face and a bright tip - or sweeps once and holds.
     */
    val clockTicks: Boolean = false,
    val hitchPhase: Float,
    val shake: Offset,
    val flinch: Offset,
    val ringAt: Offset?,
    val ringFrac: Float,
    /**
     * How far the moment ring has got, 0..1, or -1 for none (2026-12-12): a
     * fact saved, a long answer ready or a to-do ticked off, on a face that
     * is not a character (AnimalNow.momentRingFrac).
     */
    val momentRing: Float = -1f,
    val yaw: Float,
    val pitch: Float,
    val t: Float,
    /**
     * Calm motion is on (see FaceView's `calmMotion`). [t], [angle] and
     * [tableAngle] are already slowed when it is, and [shake] and [flinch]
     * already zero - this is for the few readers that keep their own clock or
     * add their own jolt: the speech push in `drawFace`, and
     * `MembraneRenderer`'s physics, which runs on real elapsed time.
     */
    val calm: Boolean = false,
    /**
     * The movement ([motion]) of the state before the current one; [motion]
     * itself when nothing has changed yet. With [hitchPhase] (seconds since
     * that change) it lets a face ease a per-state target in from where the
     * last state left it - see `CoreKit.settle` - while staying a pure
     * function of this frame, rather than carrying last frame's value.
     */
    val prevMotion: FaceState = motion,
    /**
     * The STATE before the current one ([state] itself until the first
     * change). [prevMotion] is not enough for a face that reads the real
     * state rather than the borrowed movement: standby and idle share a
     * movement, so waking from standby would look like no change at all and
     * the red panda would snap awake instead of melting from its sleeping
     * pose. With [hitchPhase] it is what `CritterPose.pose` blends from.
     */
    val prevState: FaceState = state,
    /**
     * The state before [prevState], how long [prevState] had been showing
     * when it ended (seconds), and [amp] at the moment of the change. Without
     * them the red panda's melt starts from where the previous state WOULD
     * have settled, drawn at the NEW loudness - so leaving speaking shut its
     * mouth in one frame, and a second change inside half a second jumped.
     */
    val prevState2: FaceState = prevState,
    val prevGap: Float = 1e9f,
    val prevAmp: Float = amp,
    /**
     * [amp] at the change BEFORE the last one - what [prevState2] was drawn
     * with (see `CritterPose.Hist` and critter-pose.js's `prevAmp2`), so a
     * quick A -> B -> A does not draw the oldest state at the newest
     * loudness.
     */
    val prevAmp2: Float = prevAmp,
    /**
     * Every change of state the animals may still be settling from, newest
     * first (see `CritterPose.Hist.past`): with it, three or four changes
     * inside a second or two carry on smoothly instead of the oldest one
     * snapping. Null: a host that keeps only the fields above.
     */
    val past: List<CritterPose.Change>? = null,
    /**
     * How far each way of moving less is switched on, 0..1, eased by the host
     * so nothing snaps (`CritterPose.Opts`): calm motion, a serious moment,
     * the "Still" option. Only the animals read them.
     */
    val calmW: Float = 0f,
    val seriousW: Float = 0f,
    val stillW: Float = 0f,
    /**
     * How much of the animals' sleeping Zs to show, 0..1: 1 unless Atlas
     * cannot be reached (FaceView's `offline`), when the host eases it to 0
     * over [ZS_FADE_S] - not connected is the hollow ring alone, never Zs -
     * and eases it back in only on standby (`ZsRule.step`), so a link that
     * returns straight into an awake state never flashes the Zs while the
     * animal wakes. The Zs themselves only show asleep; see `CritterFace.drawZs`.
     */
    val zsW: Float = 1f,
    /**
     * The dim of the state shown, or on standby of the state before it: what
     * an animal is dimmed by while awake. Its standby dim is laid over this
     * as far as its pose has nodded off (`DimRule.sleep`), so it darkens and
     * brightens in step with falling asleep and waking. [dim] stays the
     * state's own, for every other face.
     */
    val awakeDim: Float = 1f,
    /**
     * The Zs' colour: the colour bound to the state shown (its fixed tint,
     * never the pattern's colour of the moment), lightened toward white by
     * `CritterPose.Zs.LIGHTEN` so it reads on the dark ground - the desktop's
     * `lift(boundTint(state), ZS.LIGHTEN)`.
     */
    val zsTint: Color = Color.White,
    /**
     * The mouth of the voice being heard right now: open, wide, round, each
     * 0..1 (docs/LIPSYNC.md). Null when no real voice is playing - a typed
     * answer, Quiet mode, an answer kept on screen - and then the animals
     * keep their mouths SHUT; they never mouth words nobody can hear.
     * Unsmoothed here: the track it comes from is already smooth.
     */
    val mouth: FloatArray? = null,
    /**
     * A still picture for a picker (stillFrameOf), not the live face. The
     * animals keep a separate offscreen picture for stills, so a thumbnail
     * never shows the live animal's pose (CritterFaces.layerFor).
     */
    val still: Boolean = false,
    /** A studio tile's own offscreen picture; null: the face's shared one (CritterFaces.layerFor). */
    val ownLayer: OwnLayer? = null,
    /** Let out of its box (LooseFace): the whole figure, however small. */
    val whole: Boolean = false,
    /**
     * What the animals are handed for the new behaviours (the owner's
     * decisions of 2026-09-28; [AnimalFeed.opts]): the owner's switches, a
     * focus session, the pauses, the moments, being stroked, and a face
     * switch's goodbye and hello. Its calm, serious and still are the
     * weights above ([calmW]...). Only the animals read it.
     */
    val behave: CritterPose.Opts = CritterPose.Opts(),
    /**
     * How opaque to draw the whole face, 0..1: 1 except while a face switch
     * fades it - a character under Still, calm or a serious moment
     * ([CritterPose.switchAlpha]), or a face that is not a character.
     */
    val alpha: Float = 1f,
    /**
     * The id of the face this frame was made for ([Face.id]); null before
     * the host has drawn any. FaceView draws nothing with a frame made for
     * another face - see its Canvas.
     */
    val faceId: String? = null,
    /** What it wears, where it is, its helpers and the watching lens (FaceExtras.kt). Characters only. */
    val extra: ExtraFrame = ExtraFrame.NONE,
    /** The host's own scenery, which draws [extra]; null for a still picture. */
    val scenery: Scenery? = null,
)

/**
 * The share of normal speed a face moves at under calm motion: two thirds, so
 * every period is half as long again. Slower only - a rate below 1 can only
 * stretch a movement out, never add to it.
 */
const val CALM_MOTION_RATE = 2f / 3f

/**
 * The state machine behind a face. Not a composable: it is mutable, per-frame
 * and deliberately outside the snapshot system, because running it as Compose
 * state would invalidate the tree sixty times a second to change a float.
 */
/** The states a playing voice shows as SPEAKING (the desktop's LIP_TALKS_OVER). */
private val TALKS_OVER = setOf(FaceState.IDLE, FaceState.THINKING, FaceState.STANDBY, FaceState.BANKED)

/**
 * How long after the voice stops that still counts (the desktop's
 * LIP_STATE_HOLD_S). Two seconds: long enough to cover the pause between
 * two spoken sentences, so an animal does not drop out of speaking and
 * back in again at every full stop (measured: 34 such flips in ten minutes
 * of talk at 0.6 s, none at 2).
 */
internal const val VOICE_STATE_HOLD_S = 2.0f

/** Seconds an option weight (calm, serious, still) takes to ease fully on or off. */
private const val OPTION_EASE_S = 1.0f
/**
 * For this long after a face first sees the stored animal options read
 * ([AnimalNow.reads]), Still is taken at once rather than eased: the phone's
 * Still reaches the face through the composition, a frame or so apart from
 * the options themselves, and a face opened before either must not move and
 * then settle. After it, turning Still on or off eases as always.
 */
private const val STILL_SETTLE_S = 0.5

/** Seconds the Zs take to fade out when the link drops (or back in) - the desktop's ZS_FADE_S. */
private const val ZS_FADE_S = 0.5f

/** A face switch never waits longer than this for the host's clock (a stopped frame loop). */
private const val SWITCH_CAP_NS = 1_500_000_000L
private const val SWITCH_POLL_MS = 16L

/** A face on screen for less than this has not really been seen: a change then is worn at once. */
private const val SWITCH_SETTLE_S = 1f

/** Whether a new face is worn with no goodbye: asked for, or the old one was hardly seen. */
internal fun switchesAtOnce(asked: Boolean, onScreenS: Float): Boolean = asked || onScreenS < SWITCH_SETTLE_S

/**
 * How early a resting frame may arrive and still be drawn - the desktop's
 * dueFrame's 0.002. Without it, a frame a hair short of its step (vsync or
 * timer jitter) waited a whole extra step, halving the rate now and then.
 */
internal const val PACE_SLACK_S = 0.002f

/**
 * @param extras what it wears, its place and its helpers; null for none (a
 *   picker's still picture). The face over other apps passes its own.
 */
class FaceHost(private val extras: ExtrasFeed? = ExtrasFeed()) {

    private val governor = FlashGovernor()

    /**
     * Per surface, like the governor and for the same reason: a strobe budget
     * shared between faces would stop one face because another had been
     * strobing.
     */
    private val strobeBudget = StrobeBudget()

    /**
     * Per-surface jitter for `flicker`, so a grid of faces does not flicker in
     * lockstep. The reference derives it per face for the same reason.
     */
    private val seed = (0..9_999).random()

    /**
     * The real clock, in seconds. Accumulated in a Double and handed on as
     * [t], a Float, kept small by [wrapClocks] - see [FaceClock] for why a
     * Float accumulator jittered after a day on screen and froze after a few.
     */
    private var clock = 0.0
    private val t: Float get() = clock.toFloat()

    /**
     * The clock handed to faces as [FaceFrame.t]. The same as [t] unless calm
     * motion is on, when it runs at [CALM_MOTION_RATE] of it.
     *
     * A separate clock rather than a slowed [t], because [t] also feeds the
     * flash governor and the strobe budget, whose limits are in real seconds:
     * slowing their clock would stretch "at most two seconds of strobe" into
     * three. They keep real time; only what the face draws slows down.
     * Accumulated, never computed as `t * rate`, for the reason the angle
     * comment in [advance] gives - so turning calm on or off mid-flight is a
     * change of speed, not a jump.
     */
    private var motionT = 0.0
    private var calm = false
    // Double for the same reason as [clock]; handed on as Floats.
    private var angle = 0.0
    private var tableAngle = 0.0
    private var rate = 1f
    private var rateTarget = 1f

    private var mic = 0f
    private var voice = 0f
    private var lastVoiceAt = -999f

    private var colFrom: Swatch? = null
    private var colShown: Swatch = Swatch(Spec.ICE_3, Spec.ICE_3)
    private var colEase = 1f

    private var state: FaceState = FaceState.IDLE
    private var prevState: FaceState = FaceState.IDLE
    private var changedAt = -999f
    /** When Atlas's voice was last heard playing (see [advance]). */
    private var heardAt = -999f

    // What a character face needs to carry on from what was on screen when
    // the state changed (see FaceFrame.prevState2): the state before the
    // previous one, how long the previous one had been showing, and the
    // loudness at the change. `lastDrive` is the loudness of the latest frame.
    private var prevState2: FaceState = FaceState.IDLE
    private var prevGap = 1e9f
    private var prevAmp = 0f
    private var prevAmp2 = 0f
    private var lastDrive = 0f
    // Every change the animals may still be settling from, newest first (a
    // new list at each change, never per frame - see FaceFrame.past).
    private var past: List<CritterPose.Change> = emptyList()

    // The option weights before and after easing (FaceFrame.calmW...).
    private var calmRamp = 0f
    private var seriousRamp = 0f
    private var stillRamp = 0f
    // Seeded from the first advance's values ("start where they are", as the
    // desktop's faces.html does), not eased in from 0 every time a face opens.
    private var rampsSeeded = false
    // When this host first saw the stored animal options read (its own
    // clock), once [optionsRead]. See [STILL_SETTLE_S]. Moved back with the
    // clock by [wrapClocks], so a wrap never reopens the settling window.
    private var optionsRead = false
    private var optionsReadAt = 0.0
    // The Zs' weight (FaceFrame.zsW), eased; starts shown.
    private var zsRamp = 1f
    // The new behaviours' side of this face (FaceFrame.behave).
    private val feed = AnimalFeed()
    // The face on screen is a character (an animal or the robot), and which
    // face it is (FaceFrame.faceId); null until the first advance.
    private var character = false
    private var faceId: String? = null
    // Still, a serious moment and not connected, as last handed to [advance]:
    // the moment ring (AnimalNow.momentRingFrac) plays under none of them.
    private var stillOn = false
    private var seriousOn = false
    private var offlineOn = false
    // When the face on screen began to be drawn by this host (t): at its
    // first advance, or when it was switched to. See [restedS].
    private var bornAt = 0f
    // Seconds this host has been drawing, never wrapped (see [onScreenS]).
    private var onScreen = 0.0
    // The date, for the holidays: looked up every few seconds, not every frame.
    private var today = ""
    private var todayAt = -99.0
    private val scenery = if (extras == null) null else Scenery()
    // A face switch: 0 none, 1 the goodbye, 2 the hello; since when (t).
    private var switchPhase = 0
    private var switchAt = 0f

    /**
     * Whether the face's own-timed talking gesture is playing at its clock:
     * asked once per speaking stretch, as the voice is first heard (see
     * [AnimalFeed.onState]). [talkingGestureAt]; a test may replace it.
     */
    internal var talkingGesture: (Face, Float) -> Boolean = ::talkingGestureAt
    // FaceFrame.awakeDim: the dim standby's is laid over (DimRule.awakeAfter).
    private var awakeDim = 1f
    private var zsTint: Color = Color.White

    // The voice's mouth this frame (see FaceFrame.mouth); meaningful only
    // while `voiced`.
    private var voiced = false
    private var mouthOpen = 0f
    private var mouthWide = 0f
    private var mouthRound = 0f

    private var clockStartedAt = -999f

    private var yaw = 0f
    private var pitch = 0f
    private var yawVel = 0f
    private var dragging = false

    private var tapAt: Offset? = null
    private var tapStartedAt = -999f
    private var faceWidth = 1f

    private var accum = 0f

    // A state has been worn: the first one given is adopted, not changed to.
    private var begun = false

    fun onStateChange(next: FaceState) {
        if (next == state) return
        if (!begun) {
            adopt(next)
            return
        }
        prevState2 = prevState
        prevGap = t - changedAt
        prevAmp2 = prevAmp
        prevAmp = lastDrive
        past = (listOf(CritterPose.Change(state, t - changedAt, lastDrive)) + past).take(PAST_MAX)
        prevState = state
        state = next
        changedAt = t
        // The RATE is eased, not snapped: a face whose rate steps from 0.22 to
        // 1.35 in one frame reads as a cut even when the angle is continuous.
        rateTarget = Spec.transformFor(next).rate
        // Remember the colour actually on screen and fade from it, so a state
        // change reads as the same object changing its mind rather than a cut.
        colFrom = colShown
        colEase = 0f
        if (next == FaceState.APPROVAL) clockStartedAt = t
        governor.reset()
    }

    /**
     * The first state this host is given, worn as it is - the desktop's
     * fresh face memory (faces.html, st = prev = the state). The host starts
     * in IDLE only as a placeholder, so opening straight into waiting on you
     * or standby is not a change from idle: no settling from idle, no
     * arrival reaction, no falling asleep - asleep from the first frame.
     */
    private fun adopt(next: FaceState) {
        begun = true
        state = next
        prevState = next
        prevState2 = next
        rateTarget = Spec.transformFor(next).rate
        rate = rateTarget
        colFrom = null
        colEase = 1f
        if (next == FaceState.APPROVAL) clockStartedAt = t
    }

    fun onTap(at: Offset, width: Float) {
        tapAt = at
        tapStartedAt = t
        faceWidth = max(1f, width)
    }

    /** The face's box width in pixels, whenever it is laid out. */
    fun onSize(width: Float) {
        if (width.isFinite()) faceWidth = max(1f, width)
    }

    fun onDrag(delta: Offset) {
        // A finger stroking an animal (a long press, then moving) pets it;
        // it does not turn the face round.
        if (character && feed.petting()) return
        dragging = true
        yaw += delta.x * Spec.DRAG_YAW_PER_PX
        pitch = (pitch + delta.y * Spec.DRAG_PITCH_PER_PX)
            .coerceIn(-Spec.DRAG_PITCH_LIMIT, Spec.DRAG_PITCH_LIMIT)
        yawVel = (delta.x * Spec.DRAG_YAW_PER_PX * 60f)
            .coerceIn(-Spec.DRAG_MAX_RAD_S, Spec.DRAG_MAX_RAD_S)
    }

    fun onDragEnd() {
        dragging = false
    }

    /** A finger down on the face, [x] pixels across a face [width] wide (petting). */
    fun onPetDown(x: Float, width: Float) = feed.petDown(x, width)

    /** The finger moved. While it is stroking an animal, a drag does not turn the face. */
    fun onPetMove(x: Float, width: Float, slop: Float) {
        feed.petMove(x, width, slop)
    }

    fun onPetUp() = feed.petUp()

    // ---- The face switch (FaceView): a goodbye, then a hello ----------------

    /** The leaving face starts its goodbye (carrying on if it already is). */
    fun beginGoodbye() {
        if (switchPhase == 1) return
        switchPhase = 1
        switchAt = t
    }

    /** The new face starts its hello. */
    fun beginHello() {
        switchPhase = 2
        switchAt = t
    }

    /** The goodbye is playing. */
    fun leaving(): Boolean = switchPhase == 1

    /**
     * Seconds this host has been drawing. Its own count, not the real clock
     * [t]: a wrap takes whole periods off that, and a face that has been on
     * screen for an hour must not read as just opened (FaceView's
     * SWITCH_SETTLE_S) the moment after one.
     */
    fun onScreenS(): Float = onScreen.toFloat()

    /**
     * [face] is the face drawn from now on (every advance says so too).
     * When it is a different face from the last, it begins here ([bornAt]),
     * and what the host kept of the last face's changes of state is let go:
     * the new face was not there for them, so it neither settles from them
     * nor counts their time as rested (see [restedS]).
     */
    fun wear(face: Face) {
        if (face.id == faceId) return
        val first = faceId == null
        faceId = face.id
        character = face is CritterFace
        bornAt = t
        if (first) return
        prevState = state
        prevState2 = state
        prevGap = 1e9f
        prevAmp = lastDrive
        prevAmp2 = lastDrive
        past = emptyList()
    }

    /**
     * How long the face has been in its state, as the pose's "since": for a
     * character at rest, never longer than it has been on screen - so a face
     * just opened, or just switched to, waits its "rested a while" before a
     * cute moment or the robot's zip ([CritterPose.CUTE_AFTER]) rather than
     * reading the host's opening -999 (or the last face's rest) as hours of
     * rest. Only at rest: in every other state the time is the state's own,
     * so opening straight into an approval plays no arrival because of it.
     */
    private fun restedS(): Float {
        val since = t - changedAt
        return if (character && state == FaceState.IDLE) min(since, t - bornAt) else since
    }

    fun goodbyeDone(): Boolean = switchPhase != 1 || t - switchAt >= CritterPose.GOODBYE_S

    fun helloDone(): Boolean = switchPhase != 2 || t - switchAt >= CritterPose.HELLO_S

    private fun goodbyeNow(): Float =
        if (switchPhase == 1) ((t - switchAt) / CritterPose.GOODBYE_S).coerceIn(0f, 1f) else 0f

    private fun helloNow(): Float =
        if (switchPhase == 2) ((t - switchAt) / CritterPose.HELLO_S).coerceIn(0f, 1f) else 1f

    /**
     * The frame loop is starting again - the screen came back on, or the app
     * came back to the front - so the face was not on screen a moment ago.
     * That makes this the unseen moment to bring the clocks back toward zero
     * (see [FaceClock]), once they have run past [FaceClock.SOFT_S].
     */
    fun onLoopStart() = wrapClocks(FaceClock.SOFT_S, FaceClock.ANGLE_SOFT)

    /**
     * Takes whole multiples of [FaceClock.WRAP_S] off the time clocks and of
     * [FaceClock.ANGLE_WRAP] off the angles, once each passes its threshold.
     *
     * Every moment the host remembers on the real clock (when the state
     * changed, the tap, the voice, the approval clock) and the flash
     * governor's and strobe budget's memories move back with it, so every
     * "how long since" the face reads is unchanged by a wrap.
     */
    private fun wrapClocks(after: Double, angleAfter: Double) {
        val w = FaceClock.excess(clock, FaceClock.WRAP_S, after)
        if (w != 0.0) {
            clock -= w
            // A whole multiple of 4096 well under 2^24: exact as a Float, so
            // each difference below is exactly what it was.
            val by = w.toFloat()
            changedAt -= by
            heardAt -= by
            lastVoiceAt -= by
            clockStartedAt -= by
            tapStartedAt -= by
            // The face switch and the face's start: a hello cut off by the
            // screen going off must not be left 4096 s in the future (its
            // face out of view, or faded out, for good).
            switchAt -= by
            bornAt -= by
            if (optionsRead) optionsReadAt -= w
            governor.shift(by)
            strobeBudget.shift(by)
        }
        motionT -= FaceClock.excess(motionT, FaceClock.WRAP_S, after)
        angle -= FaceClock.excess(angle, FaceClock.ANGLE_WRAP, angleAfter)
        tableAngle -= FaceClock.excess(tableAngle, FaceClock.ANGLE_WRAP, angleAfter)
    }

    /** For the tests: the real clock, the face's clock and the two angles, unrounded. */
    internal fun clocksForTest(): DoubleArray = doubleArrayOf(clock, motionT, angle, tableAngle)

    /**
     * @return true when this frame should be drawn. False means the state's
     *   frame rate says skip — the dt is kept and handed to the next draw.
     */
    fun advance(
        dtIn: Float,
        wanted: FaceState,
        micIn: Float?,
        voiceIn: Float?,
        bindings: Bindings,
        face: Face,
        /** Calm motion: see FaceView's `calmMotion`. Only ever slows. */
        calm: Boolean = false,
        /**
         * The face editor's "All speeds" multiplier. Under calm motion it is
         * capped at 1 first, so calm still only ever slows the face: speed
         * cannot override the phone's own request for less motion.
         */
        speed: Float = 1f,
        /**
         * The voice being heard, as `Speaker.mouthNow` writes it: level,
         * open, wide, round at [0..3], and (when it has room) the seconds until
         * the clip's next phrase end at [4]. Null when no real voice plays. Only
         * its mouth ([1..3]) and that end ([4]) are read here - the level
         * arrives as [voiceIn].
         * Copied out, never kept: the caller refills the same array.
         */
        voiceMouth: FloatArray? = null,
        /** A serious moment - see FaceView's `serious`. Eased here. */
        serious: Boolean = false,
        /** The "Still" option - see FaceView's `stillMotion`. Eased here. */
        still: Boolean = false,
        /** Atlas cannot be reached - see FaceView's `offline`. Fades the Zs out. */
        offline: Boolean = false,
        /**
         * How an ANIMAL rests (FaceQuality.pace): with it, an animal's
         * resting rate is [AnimalPace.restFps] rather than [Spec.fpsFor].
         * Null - every caller but the live frame loop - keeps the spec's.
         */
        pace: RestPace? = null,
    ): Boolean {
        // The face first: a new one starts afresh (see [wear]) and then sees
        // any change of state below as its own.
        wear(face)
        // While Atlas's voice is actually playing - and for a moment after -
        // a resting or busy face shows SPEAKING whatever the state says: the
        // answer's text finishes streaming (and the PC says `idle`) before its
        // last sentences have been spoken, and the animals only move their
        // mouths while speaking. An approval, an error and listening are left
        // alone. The desktop's faces.html does the same (lipState).
        if (voiceMouth != null) heardAt = t
        val heard = if (wanted in TALKS_OVER && t - heardAt < VOICE_STATE_HOLD_S) {
            FaceState.SPEAKING
        } else {
            wanted
        }
        // Hanging out over other apps it may nap (ExtrasFeed.resting).
        val shown = if (face is CritterFace) extras?.resting(heard, still) ?: heard else heard
        if (shown != state) onStateChange(shown)
        begun = true
        // Gestures on the phrase ends: decided as the voice is first heard in
        // a speaking stretch - however the state changed (here, or the
        // composable's onStateChange).
        feed.onState(state, voiceIn != null || voiceMouth != null) { talkingGesture(face, motionT.toFloat()) }
        this.calm = calm
        stillOn = still
        seriousOn = serious
        offlineOn = offline
        val speedK = if (speed.isFinite() && speed > 0f) speed else 1f
        // Exactly 1 when calm is off and speed is 1, so a default face
        // advances exactly as it always has.
        val motionK = if (calm) CALM_MOTION_RATE * min(speedK, 1f) else speedK
        clock += dtIn
        onScreen += dtIn
        motionT += (dtIn * motionK).toDouble()
        accum += dtIn
        // The animals' option weights ramp at one full switch per
        // OPTION_EASE_S of real time, every advance (drawn or not), so a
        // switch is never a snap whatever the frame rate.
        val step = dtIn / OPTION_EASE_S
        if (!rampsSeeded) {
            rampsSeeded = true
            calmRamp = if (calm) 1f else 0f
            seriousRamp = if (serious) 1f else 0f
            stillRamp = if (still) 1f else 0f
        }
        if (!optionsRead && AnimalNow.reads > 0) {
            optionsRead = true
            optionsReadAt = clock
        }
        val settling = optionsRead && clock - optionsReadAt < STILL_SETTLE_S
        calmRamp = ramp(calmRamp, calm, step)
        seriousRamp = ramp(seriousRamp, serious, step)
        // Still is taken at once while the stored options are settling: a face
        // drawn before they were read must not move, then settle.
        stillRamp = if (settling) (if (still) 1f else 0f) else ramp(stillRamp, still, step)
        zsRamp = ZsRule.step(zsRamp, offline, state == FaceState.STANDBY, dtIn / ZS_FADE_S)
        // The owner's behaviour switches, a focus session and being stroked,
        // eased the same way (AnimalFeed).
        feed.stepWeights(dtIn, OPTION_EASE_S)
        // A hello that has played out is over.
        if (switchPhase == 2 && t - switchAt >= CritterPose.HELLO_S) switchPhase = 0
        awakeDim = DimRule.awakeAfter(awakeDim, state)
        zsTint = lift(bindings.of(state).tint ?: Palette.NEUTRAL_3, CritterPose.Zs.LIGHTEN)
        // Seen only by a face left on screen for about nine hours without a
        // break - otherwise the loop's restart has already done it, unseen.
        wrapClocks(FaceClock.HARD_S, FaceClock.ANGLE_HARD)

        val tf = Spec.transformFor(state)

        // Frame pacing. The first 600 ms after any change and any live tap run
        // at full rate so no transition stutters. PACE_SLACK_S: a frame that
        // arrives a hair early (vsync or timer jitter) is not put off a whole
        // extra step - which halved the rate now and then.
        val fps = restFps(face, pace)
        if (fps > 0 && settled()) {
            if (accum < 1f / fps - PACE_SLACK_S) return false
        }
        val dt = accum
        accum = 0f
        if (extras != null && face is CritterFace) {
            if (onScreen - todayAt > 5) {
                todayAt = onScreen
                today = java.time.LocalDate.now().toString()
            }
            extras.step(dt, face.id, state, calm, still, serious, today, face.trickLens, petted = feed.petted(), focus = AnimalNow.focusOn)
        }

        // Envelopes, in seconds, so the feel does not change with refresh rate.
        mic = smooth(mic, (micIn ?: 0f).coerceIn(0f, 1f), dt, Spec.MIC_ATTACK_S, Spec.MIC_RELEASE_S)
        if (mic < Spec.MIC_GATE) mic = 0f

        if (voiceIn != null) {
            lastVoiceAt = t
            voice = smooth(voice, voiceIn.coerceIn(0f, 1f), dt, Spec.VOICE_ATTACK_S, Spec.VOICE_RELEASE_S)
        } else if (state == FaceState.SPEAKING && (t - lastVoiceAt) > Spec.SPEECH_FALLBACK_AFTER_S &&
            face !is CritterFace
        ) {
            // Speaking is never frozen, even before TTS is wired: a
            // speech-shaped stand-in keeps the face moving. It is not his
            // voice, but it is not a still picture either. Not for an
            // animal: a made-up 4 Hz pulse of its whole body and orb, with no
            // sound behind it, read as a twitch - with no real voice it
            // talks with its head and eyes (its pose), and the pulse stays 0.
            voice = smooth(voice, syntheticVoice(t), dt, Spec.VOICE_ATTACK_S, Spec.VOICE_RELEASE_S)
        } else {
            voice = smooth(voice, 0f, dt, Spec.VOICE_ATTACK_S, Spec.VOICE_RELEASE_S)
        }
        if (voice < Spec.VOICE_GATE) voice = 0f

        // The pauses in the owner's talking (listening) and in Atlas's real
        // voice (speaking), and the stretch as a focus session ends. Both the
        // levels as heard, not the enveloped ones above: the envelope's slow
        // fall-off would put every nod about half a second late and hide a
        // comma's short pause (the desktop's faces.html does the same). The
        // room's hum under the gate is quiet.
        val micHeard = (micIn ?: 0f).coerceIn(0f, 1f).let { if (it < Spec.MIC_GATE) 0f else it }
        feed.stepFrame(dt, state, micHeard, voiceIn?.coerceIn(0f, 1f), ahead = if (voiceMouth != null && voiceMouth.size >= 5) voiceMouth[4] else -1f)

        // The mouth, as heard: no envelope of its own - the track is
        // smoothed already, and another lag here would put it behind.
        voiced = voiceMouth != null && voiceMouth.size >= 4
        if (voiceMouth != null && voiced) {
            mouthOpen = unit(voiceMouth[1])
            mouthWide = unit(voiceMouth[2])
            mouthRound = unit(voiceMouth[3])
        }

        // What drives the pattern and the scale push.
        val drive = when (state) {
            // Silence is not absence of attention: a person pauses between
            // words, and a face that drops below idle during the pause reads as
            // "it stopped listening" at exactly the moment they check.
            FaceState.LISTENING, FaceState.APPROVAL -> max(Spec.LISTEN_FLOOR, mic)
            FaceState.SPEAKING -> max(Spec.SPEAK_FLOOR, voice)
            else -> 0f
        }

        // Rate easing, then angle ACCUMULATION. Never angle = clock * speed:
        // multiplying the absolute clock by a per-state speed makes the angle
        // jump by clock * (new - old) the instant the state changes — measured
        // at 434 to 773 radians on the reference build, forty to a hundred and
        // twenty revolutions on a single frame, at exactly the moment the owner
        // is looking at the face.
        rate = smooth(rate, rateTarget, dt, Spec.RATE_EASE_S, Spec.RATE_EASE_S)
        val motion = tf.borrow
        val faceSpeed = face.speedFor(motion)
        angle += (dt * rate * tf.dir * faceSpeed * motionK).toDouble()
        tableAngle += (dt * rate * faceSpeed * motionK).toDouble()

        // How approval's clock moves (ApprovalLook), kept for snapshot().
        approvalTicks = ApprovalLook.ticks(bindings.of(FaceState.APPROVAL))

        // Colour: resolve the target, then crossfade from what is on screen.
        // Painted in the palette this phone uses (PaletteScheme): the binding
        // keeps the classic colours as its identity, the face shows the scheme's.
        val target = resolve(painted(bindings.of(state)), t, drive, governor, strobeBudget, seed)
        colEase = min(1f, colEase + dt / Spec.COLOR_EASE_S)
        val delayed = if (state == FaceState.APPROVAL) {
            // The ring is seen to arrive before the colour follows: the knock
            // comes before the door opens.
            ((t - changedAt) - Spec.TINT_DELAY_APPROVAL_S) / Spec.COLOR_EASE_S
        } else {
            colEase
        }
        val k = smoothstep(delayed.coerceIn(0f, 1f))
        val from = colFrom
        colShown = if (from == null) target else Swatch(
            mix(from.a, target.a, k),
            mix(from.b, target.b, k),
        )

        // Drag inertia: a released face keeps turning and settles rather than
        // stopping dead under the finger.
        if (!dragging) {
            yaw += yawVel * dt
            yawVel *= exp(-dt / Spec.DRAG_INERTIA_TAU_S)
            if (abs(yawVel) < 0.001f) yawVel = 0f
        }

        return true
    }

    /** Past the full-rate window after the last change of state and the last tap. */
    private fun settled(): Boolean =
        (t - changedAt) > Spec.FULL_RATE_WINDOW_S && (t - tapStartedAt) > Spec.FULL_RATE_WINDOW_S &&
            switchPhase == 0 && !(character && feed.petting())

    /**
     * The resting rate for the state on screen now, in frames a second; 0 for
     * every frame. An animal with a [pace] follows [AnimalPace.restFps] -
     * busy while one of its idle happenings plays, unless "Still" or calm
     * motion has taken those away - and every other face [Spec.fpsFor]. Also
     * 0 during the full-rate window after a change or a tap, so the frame
     * loop draws those at the display's rate too. Left alone, on a low battery
     * or a warm phone it is lower ([FaceEase.cap]); a state that is being used
     * is never eased, so its 0 stays 0 ([FaceEase.busy]).
     */
    fun restFps(face: Face, pace: RestPace?): Int {
        if (!settled()) return 0
        val ease = pace?.ease ?: Ease.FULL
        if (pace == null || face !is CritterFace) return FaceEase.cap(Spec.fpsFor(state), ease)
        // Still, or a serious moment, fully on: nothing extra plays.
        val quiet = stillRamp >= 0.99f || seriousRamp >= 0.99f
        // A fact's nod, a long answer's glow, the focus stretch and being
        // stroked are drawn at the full rate while they play (calm makes them
        // smaller, not still).
        val moment = !quiet && playing()
        // An idle happening, or a cute moment: the pose finds it from how
        // long the face has been idle and its switches (only idle has any,
        // so the opts are made only then - this runs on every vsync). Not
        // under calm motion, and not in a focus session the buddy works
        // through - the pose plays none then.
        val happening = !calm && !quiet && !feed.focusQuiet() && if (state == FaceState.IDLE) {
            face.busyAt(
                state, motionT.toFloat(), restedS(),
                feed.opts(smoothstep(calmRamp), smoothstep(seriousRamp), smoothstep(stillRamp)),
            )
        } else {
            face.busyAt(state, motionT.toFloat())
        }
        return FaceEase.cap(AnimalPace.restFps(state, pace.target, pace.headroom, moment || happening), ease, moment)
    }

    /** Something short is on: a nod, a glow, being stroked, a trick or a change of clothes. Drawn smoothly even while it rests ([FaceEase.cap]). */
    fun playing(): Boolean = feed.momentPlaying() || extras?.lively() == true

    /** Whether approval's clock ticks, from the bindings advance() was last given. */
    private var approvalTicks = true

    /**
     * The binding as painted under [PaletteSchemes.active], kept from frame to
     * frame: the same binding and scheme give the same object, so a face that
     * holds one state does not rebuild it sixty times a second.
     */
    private var paintedIn: Binding? = null
    private var paintedScheme: PaletteScheme? = null
    private var paintedOut: Binding? = null

    private fun painted(bind: Binding): Binding {
        val scheme = PaletteSchemes.active
        val cached = paintedOut
        if (cached != null && bind == paintedIn && scheme == paintedScheme) return cached
        return scheme.paint(bind).also {
            paintedIn = bind
            paintedScheme = scheme
            paintedOut = it
        }
    }

    fun snapshot(): FaceFrame {
        val tf = Spec.transformFor(state)
        val sinceTap = t - tapStartedAt
        val tapLive = sinceTap in 0f..Spec.TAP_FLINCH_S
        val tapK = if (tapLive) 1f - (sinceTap / Spec.TAP_FLINCH_S) else 0f

        // Read once into a local rather than null-checked and then forced. The
        // field is written from the pointer handler and read from the frame
        // loop; both are the main thread today, so the `!!` could not actually
        // fire — but the compiler cannot prove that, which is exactly why it
        // demanded the `!!`, and a local makes it true instead of merely
        // likely. Last one in the codebase.
        val at = tapAt
        // Calm motion drops the flinch; the tap ring below still answers the
        // touch, so a tap is still visibly received.
        val flinch = if (tapLive && at != null && !calm) {
            val d = Offset(0.5f * faceWidth - at.x, 0.5f * faceWidth - at.y)
            val len = max(1f, hypot(d.x, d.y))
            val push = faceWidth * Spec.TAP_FLINCH_FRAC * tapK
            Offset(d.x / len * push, d.y / len * push)
        } else {
            Offset.Zero
        }

        val ringFrac = if (sinceTap in 0f..Spec.TAP_RING_S) sinceTap / Spec.TAP_RING_S else -1f

        // The new behaviours, and a face switch's goodbye, hello and fade.
        val goodbye = goodbyeNow()
        val hello = helloNow()
        val behave = feed.opts(smoothstep(calmRamp), smoothstep(seriousRamp), smoothstep(stillRamp), goodbye, hello)
        val alpha = when {
            switchPhase == 0 -> 1f
            character -> CritterPose.switchAlpha(behave, state)
            switchPhase == 1 -> 1f - goodbye
            else -> hello
        }

        val drive = when (state) {
            FaceState.LISTENING, FaceState.APPROVAL -> max(Spec.LISTEN_FLOOR, mic)
            FaceState.SPEAKING -> max(Spec.SPEAK_FLOOR, voice)
            else -> 0f
        }
        lastDrive = drive

        // The clock overlay. Ticking (the approval look's default,
        // ApprovalLook.TICK): one twelfth a second, round and round, for as
        // long as the card waits. Sweeping (the two green looks): closes over
        // twenty seconds, with the first 220 ms sweeping to 12% so the ring is
        // on screen before the tint, and then holds.
        val clockTicks = approvalTicks
        val clockFrac = if (state == FaceState.APPROVAL) {
            val since = t - clockStartedAt
            if (clockTicks) ApprovalLook.tickFrac(since)
            else if (since < 0.22f) (since / 0.22f) * 0.12f
            else min(1f, 0.12f + (since - 0.22f) / Spec.APPROVAL_CLOCK_S)
        } else {
            0f
        }

        // The error hitch: stop dead in 60 ms, hold, shake, then crawl.
        val sinceChange = t - changedAt
        // What the pose is told (see [restedS]).
        val hitch = restedS()
        // Not under calm motion. The error still reads: its own colour, and
        // the transform's stop-then-crawl, which is a change of speed rather
        // than a jolt.
        val shake = if (state == FaceState.ERROR && sinceChange in 0.31f..0.61f && !calm) {
            val amp = faceWidth * 0.015f
            Offset(sin(sinceChange * 8f * PI2) * amp, 0f)
        } else {
            Offset.Zero
        }

        return FaceFrame(
            state = state,
            swatch = colShown,
            angle = angle.toFloat(),
            tableAngle = tableAngle.toFloat(),
            motion = tf.borrow,
            amp = drive,
            speechPush = if (state == FaceState.SPEAKING) voice else mic,
            dim = tf.dim,
            awakeDim = awakeDim,
            overlay = tf.overlay,
            clockFrac = clockFrac,
            clockTicks = clockTicks,
            hitchPhase = hitch,
            shake = shake,
            flinch = flinch,
            ringAt = tapAt,
            ringFrac = ringFrac,
            momentRing = AnimalNow.momentRingFrac(
                System.nanoTime(), state, character, calm, stillOn, seriousOn, offlineOn,
            ),
            yaw = yaw,
            pitch = pitch,
            t = motionT.toFloat(),
            calm = calm,
            prevMotion = Spec.transformFor(prevState).borrow,
            prevState = prevState,
            prevState2 = prevState2,
            prevGap = prevGap,
            prevAmp = prevAmp,
            prevAmp2 = prevAmp2,
            past = past,
            calmW = smoothstep(calmRamp),
            seriousW = smoothstep(seriousRamp),
            stillW = smoothstep(stillRamp),
            zsW = smoothstep(zsRamp),
            zsTint = zsTint,
            behave = behave,
            alpha = alpha,
            faceId = faceId,
            extra = if (character && extras != null) extras.snapshot() else ExtraFrame.NONE,
            scenery = scenery,
            // A new three-float array only while a voice plays: a frame is
            // an immutable snapshot, and the draw may still hold the last.
            mouth = if (voiced) floatArrayOf(mouthOpen, mouthWide, mouthRound) else null,
        )
    }

    private fun syntheticVoice(time: Float): Float {
        val inRest = (time % Spec.SPEECH_REST_EVERY_S) > (Spec.SPEECH_REST_EVERY_S - Spec.SPEECH_REST_S)
        if (inRest) return 0f
        val syl = sin(time * Spec.SPEECH_SYLLABLE_HZ * PI2) * 0.5f + 0.5f
        // A hash, not a new XorWowRandom every frame. Random(seed) allocated a
        // generator sixty times a second for one float.
        val weight = 0.55f + 0.45f * hashUnit((time * 2f).toInt())
        return (syl * weight).coerceIn(0f, 1f)
    }
}

private fun smoothstep(x: Float) = x * x * (3f - 2f * x)

/**
 * Whether [face]'s own-timed talking gesture is playing at [t] - asked as
 * the voice is first heard in a speaking stretch ([AnimalFeed.onState]):
 * switching the gestures to the phrase ends while one plays would cut it
 * off in a frame. The pose's `gesturing`, the desktop's same question.
 */
internal fun talkingGestureAt(face: Face, t: Float): Boolean = (face as? CritterFace)?.talkingAt(t) ?: false

/** [from] moved [step] toward 1 (on) or 0 (off). */
private fun ramp(from: Float, on: Boolean, step: Float): Float =
    if (on) min(1f, from + step) else max(0f, from - step)

/** The most past changes kept for the animals (CritterPose looks back through six). */
private const val PAST_MAX = 6

/** 0..1, and NaN (a bad sample) as 0. */
private fun unit(x: Float) = if (x.isNaN()) 0f else x.coerceIn(0f, 1f)

/**
 * Dims by blending toward the background, never by multiplying toward zero.
 *
 * A multiply lands banked's already-dark colour around 0.002 relative
 * luminance, which many OLED panels quantise to black — so the state that means
 * "something is waiting" would vanish on the device most likely to show it.
 *
 * `bg` should be the ground the face is actually drawn on - FaceView's
 * `background`, which both the canvas faces and (since they clear to it) the
 * mesh faces sit in. Dimming toward any other colour fades a dimmed state into
 * a ground that is not there. No default, so a new caller has to say which
 * ground it means rather than silently getting `Spec.BACKGROUND`.
 */
private fun dimmed(c: Color, dim: Float, bg: Color): Color = mix(bg, c, dim)

/**
 * @param glow the glow sprite, or null to draw no glow at all (a still
 *   thumbnail, which has no business holding its own 100 KB bitmap).
 * @param glowScale 0..1, already clamped by the caller - see FaceView's `glow`.
 */
/** The small things round a face must never cost the face: one that throws is left out from then on. */
private val failedExtras = java.util.Collections.synchronizedSet(java.util.HashSet<String>())

private inline fun DrawScope.guarded(what: String, draw: DrawScope.() -> Unit) {
    if (what in failedExtras) return
    val canvas = drawContext.canvas.nativeCanvas
    val depth = canvas.saveCount
    try {
        draw()
    } catch (e: RuntimeException) {
        failedExtras.add(what)
        android.util.Log.w("JarvisFace", "$what would not draw; left out", e)
    } finally {
        canvas.restoreToCount(depth)
    }
}

/** Faces whose draw threw on this device; the default face is drawn instead. */
private val failedFaces = java.util.Collections.synchronizedSet(java.util.HashSet<String>())

/**
 * Draws one face, catching the throw a rejected AGSL compile (or a driver
 * refusing a construct) makes inside the draw phase.
 *
 * Returns false when this face failed, and remembers it - the caller then draws
 * [Faces.default] in its place. `RuntimeShader` is built by a lazy on the draw
 * path, and a throw there leaves the frame and kills the process; because the
 * chosen face is persisted, that used to mean every launch died on the same face.
 * The rule is the one `gl/TokamakRenderer.kt:248-254` records for the mesh faces:
 * a face that will not compile should cost that face, not the app. (The
 * 2026-10-24 round-2 audit, M9.)
 */
private fun DrawScope.drawOneFace(
    face: Face,
    f: FaceFrame,
    cx: Float,
    cy: Float,
    r: Float,
    hot: Color,
    cool: Color,
    background: Color,
): Boolean {
    if (failedFaces.contains(face.id)) return false
    return try {
        if (face is CritterFace) {
            // An animal is dimmed as a whole picture (DimRule): its fur keeps
            // its own colours, so dimming only the two state colours left a
            // standby panda as bright as an idle one. It gets the UNdimmed orb
            // and rim colours for the same reason - the picture's dim covers
            // them, and dimming them first as well would be dim squared.
            face.drawDimmed(
                this, cx, cy, r,
                lift(f.swatch.a, Spec.SPEECH_BRIGHTNESS * f.speechPush), f.swatch.b, f,
                background,
            )
        } else {
            face.draw(this, cx, cy, r, hot, cool, f)
        }
        true
    } catch (t: RuntimeException) {
        failedFaces.add(face.id)
        android.util.Log.w("JarvisFace", "A face would not draw on this device; using the default face", t)
        false
    }
}

/** The last Tokamak wash brush, and the inputs it was built for (L7). */
private var washBrush: Brush? = null
private var washKey: String? = null

/** Tokamak's post-glow wash, rebuilt only when its colour, glow or radius changes. */
private fun tokamakWashBrush(hot: Color, glow: Float, radius: Float): Brush {
    val key = "${hot.value}|$glow|$radius"
    washBrush?.let { if (washKey == key) return it }
    val made = Brush.radialGradient(
        colors = listOf(hot.copy(alpha = 0.13f * glow), hot.copy(alpha = 0f)),
        center = Offset.Zero,
        radius = radius * 2f,
    )
    washBrush = made
    washKey = key
    return made
}

internal fun DrawScope.drawFace(
    f: FaceFrame,
    face: Face,
    notches: Int,
    glow: ImageBitmap?,
    background: Color,
    glowScale: Float,
    /** Over other apps: no ground, no sky, no place - what is behind it shows through. */
    floating: Boolean = false,
) {
    val w = size.minDimension
    val cx = size.width / 2f
    val cy = size.height / 2f
    // faces[].render.fit — a uniform scale so no face touches its edge.
    val radius = w / 2f * 0.5f * face.fit

    // One ground for all faces on this path - a caller's theme, or
    // Spec.BACKGROUND by default. Each face used to paint its own background,
    // which showed as a differently tinted rectangle behind every one; this
    // keeps that single-ground guarantee while letting the ground itself be
    // themed, since a theme applies to every face identically or not at all.
    if (!floating) drawRect(background, size = Size(size.width, size.height))
    val scenery = f.scenery.takeIf { face is CritterFace && !f.still }
    // The sun, moon and weather behind an animal, when the owner has switched
    // them on (the owner's decisions of 2026-09-28; SkyDraw.kt). Before the
    // animal, so it is in front; never on a picker's still thumbnail.
    if (face is CritterFace && !f.still) {
        // A place has a sky of its own, so the plain one gives way to it.
        if (!floating && scenery?.covers(f.extra) != true) {
            drawSkyBehind(face, f, background)
            // And the seasonal touches (SeasonDraw.kt), right
            // after the sky, before the animal.
            drawSeasonBehind(face, f, background)
        }
        // Its place, and a holiday's garland (SceneStage.kt).
        if (scenery != null && f.extra.any) guarded("The face's place") {
            with(scenery) { drawBehind(f.extra, if (floating) 1f else face.dimFor(f), background) }
        }
    }

    val hot = dimmed(f.swatch.a, f.dim, background)
    val cool = dimmed(f.swatch.b, f.dim, background)

    // The speech / microphone push: up to 3.5% growth on a loud syllable.
    // Positional, not luminance, so it is not a flash. Off under calm motion:
    // it is a jolt on every loud syllable. The brightness lift just below is
    // not motion and stays.
    // Not for an animal either: its mouth carries the speech now, and the
    // whole animal swelling two or three times a second read as bouncy, not
    // calm (the owner asked for calm).
    val critter = face is CritterFace
    val push = if (f.calm || critter) 1f else 1f + Spec.SPEECH_SCALE * f.speechPush
    val lifted = lift(hot, Spec.SPEECH_BRIGHTNESS * f.speechPush)
    // The error shake is not for an animal: an error shows a STILL, concerned
    // look (the owner's call, 2026-09-28).
    val shake = if (critter) Offset.Zero else f.shake

    translate(f.flinch.x + shake.x, f.flinch.y + shake.y) {
        // A cached-gradient halo rather than a blur. A real blur over a canvas
        // face was measured at 3-6 ms on a mid-range phone; this is one draw.
        if (glow != null && glowScale > 0f && Spec.isActive(f.state)) {
            // One textured quad, tinted, composited additively.
            //
            // Additive rather than SrcOver because the spec's own canvas
            // fallback for bloom says the sprite is drawn "lighter" — this is a
            // light source, and a light source adds.
            val r = radius * 2.1f
            val side = (r * 2f).toInt().coerceAtLeast(1)
            drawImage(
                image = glow,
                dstOffset = IntOffset((cx - r).toInt(), (cy - r).toInt()),
                dstSize = IntSize(side, side),
                // 0.30 is the designed strength; glowScale (0..1) can only
                // take it down from there. See FaceView's `glow`.
                colorFilter = ColorFilter.tint(lifted.copy(alpha = 0.30f * glowScale)),
                blendMode = BlendMode.Plus,
            )
        }

        // One face's draw, guarded. A face whose AGSL will not compile (or a
        // driver that rejects a construct) throws HERE, inside the draw phase,
        // because its `RuntimeShader` is built by a lazy on this path. The
        // chosen face is persisted, so a throw used to kill every launch on the
        // same face - the brick `gl/TokamakRenderer.kt:248-254` records and
        // fixes for the mesh faces. Catch it, remember the face, and draw the
        // default face instead for the rest of the process (the 2026-10-24
        // round-2 audit, M9).
        // Only its helper is out over other apps ("Who hangs out"): the animal fades away.
        val away = f.extra.hide
        val canvas = drawContext.canvas.nativeCanvas
        val faded = away > 0f && away < 1f
        if (faded) canvas.saveLayerAlpha(0f, 0f, size.width, size.height, ((1f - away) * 255).toInt())
        val drew = away >= 1f || drawOneFace(face, f, cx, cy, radius * push, lifted, cool, background)
        if (!drew && face.id != Faces.default.id) {
            drawOneFace(Faces.default, f, cx, cy, radius * push, lifted, cool, background)
        }
        if (faded) canvas.restore()
        // In front of it: a trick's sparks, a holiday's corners, the watching
        // lens and the helpers.
        if (drew && scenery != null && face is CritterFace && (f.extra.any || f.extra.trick >= 0 || face.id == "axolotl")) {
            guarded("What is in front of the face") {
                val c = lifted
                val hex = "#%02x%02x%02x".format((c.red * 255).toInt(), (c.green * 255).toInt(), (c.blue * 255).toInt())
                with(scenery) { drawFront(face, f, if (floating) 1f else face.dimFor(f), hex) }
            }
        }

        when (f.overlay) {
            Spec.Overlay.CLOCK -> drawApprovalClock(cx, cy, w, lifted, f)
            Spec.Overlay.NOTCHES -> drawNotches(cx, cy, w, cool, notches)
            else -> Unit
        }

        drawMomentRing(cx, cy, w, lifted, f.momentRing)

        val at = f.ringAt
        if (at != null && f.ringFrac in 0f..1f) {
            drawCircle(
                color = lifted.copy(alpha = (1f - f.ringFrac) * 0.6f),
                radius = w * Spec.TAP_RING_FRAC * f.ringFrac,
                center = at,
                // The kit's `max(1, w * 0.006)`: a line that scales with the
                // face, not a fixed 2 px that is a hairline on a big screen.
                style = Stroke(width = max(1f, w * 0.006f)),
            )
        }
    }
}

/**
 * The kit's radius basis for every state overlay, as a share of the face's
 * box: `R = Math.min(w, h) * 0.44`, "the rim of the FACE, not of the buffer"
 * (the spec's `overlay_spec.radius_basis`).
 *
 * The overlays used to be sized from the shell's own radius instead - a
 * quarter of the box times the face's `fit`, times 1.5 - which put the clock
 * and the notch ring at 0.375 of the box, or less for a face that fits
 * itself smaller. That was right for the old faces. The ported kit faces
 * draw out to the kit's own rim - the kit says "faces draw inside
 * `min(w,h)/2 - w*0.06`", which is 0.44 of the box - so a ring at 0.375 cut
 * across the face instead of sitting around it. Now both follow the kit: the clock
 * at 0.95 R (0.418 of the box), the notch ring at 0.93 R, notches from
 * 0.86 R to 0.99 R, and the knock from 0.12 R out to 0.94 R - independent of
 * `fit`, as the kit's are.
 */
private const val OVERLAY_R_FRAC = 0.44f

/**
 * The waiting clock: an arc from twelve o'clock closing clockwise, with the
 * knock ping on top.
 *
 * Approval and listening measure 4.5 ΔE apart for a deuteranope, so two states
 * may share a hue only if they never share a movement. This is approval's
 * identity, and it is legible with no colour at all.
 *
 * @param w the face's box, its shorter side. Radii and line widths are the
 *   kit's shares of it - see [OVERLAY_R_FRAC].
 */
private fun DrawScope.drawApprovalClock(
    cx: Float, cy: Float, w: Float, tint: Color, f: FaceFrame,
) {
    val big = w * OVERLAY_R_FRAC
    val ring = big * 0.95f
    drawArc(
        color = tint.copy(alpha = 0.22f),
        startAngle = -90f,
        sweepAngle = 360f,
        useCenter = false,
        topLeft = Offset(cx - ring, cy - ring),
        size = Size(ring * 2, ring * 2),
        style = Stroke(width = max(1f, w * 0.004f)),
    )
    drawArc(
        color = tint,
        startAngle = -90f,
        sweepAngle = 360f * f.clockFrac,
        useCenter = false,
        topLeft = Offset(cx - ring, cy - ring),
        size = Size(ring * 2, ring * 2),
        style = Stroke(width = max(1.5f, w * 0.010f), cap = StrokeCap.Round),
    )

    // The ticking clock (ApprovalLook.TICK): the twelve marks of a clock face
    // just outside the ring, and a bright tip where the arc ends, so it reads
    // as a second hand stepping round. Still and unflashing between steps.
    if (f.clockTicks) {
        val inner = big * 0.98f
        val outer = big * 1.03f
        for (i in 0 until TICK_STEPS) {
            val a = (i.toFloat() / TICK_STEPS) * 2f * PI.toFloat() - PI.toFloat() / 2f
            drawLine(
                color = tint.copy(alpha = 0.45f),
                start = Offset(cx + cos(a) * inner, cy + sin(a) * inner),
                end = Offset(cx + cos(a) * outer, cy + sin(a) * outer),
                strokeWidth = max(1f, w * 0.005f),
                cap = StrokeCap.Round,
            )
        }
        val tip = f.clockFrac * 2f * PI.toFloat() - PI.toFloat() / 2f
        drawCircle(
            color = tint,
            radius = max(2f, w * 0.014f),
            center = Offset(cx + cos(tip) * ring, cy + sin(tip) * ring),
        )
    }

    // The knock: a ring leaving the core every 1.6 s. It repeats, it is
    // directional, and it stops the moment you answer.
    val ph = (f.t % 1.6f) / 0.4f
    if (ph <= 1f) {
        val e = 1f - (1f - ph) * (1f - ph) * (1f - ph)
        drawCircle(
            color = tint.copy(alpha = (1f - e) * 0.55f),
            radius = big * (0.12f + e * 0.82f),
            center = Offset(cx, cy),
            style = Stroke(width = max(1f, w * 0.008f * (1f - e * 0.5f))),
        )
    }
}

/**
 * The offline ring: Atlas cannot be reached (FaceView's `offline`).
 *
 * One hollow, COMPLETE circle just outside the face - at [FaceRings.RING_R] of
 * the kit's overlay radius, so outside the face's own rim (0.44 of the box)
 * and outside the approval clock (0.95) and the notch ring (0.93) too. The
 * heavier of the two still rings ([FaceRings.OFFLINE_W]; the error ring is
 * thin and has a gap at the bottom). Drawn after, and outside, the shake and
 * flinch, and never animated: it is a standing fact, not an event, and
 * nothing about it flashes. The echo of the desktop tray's hollow icon for
 * the same news.
 *
 * @param w the face's box, its shorter side - see [OVERLAY_R_FRAC].
 */
/**
 * The moment ring (2026-12-12; the desktop's `drawMomentRing`): one thin ring
 * spreading out from the middle and fading, for a fact saved, a long answer
 * ready or a to-do ticked off, on a face that is not a character. [frac] is
 * 0..1 ([AnimalNow.momentRingFrac]); anything else draws nothing. A ring is
 * positional and soft - never a brightness flash.
 */
private fun DrawScope.drawMomentRing(cx: Float, cy: Float, w: Float, tint: Color, frac: Float) {
    if (frac !in 0f..1f) return
    val inv = 1f - frac
    val spread = 1f - inv * inv * inv
    drawCircle(
        color = tint.copy(alpha = inv * inv * AnimalNow.MOMENT_RING_ALPHA),
        radius = w * (0.18f + 0.28f * spread),
        center = Offset(cx, cy),
        style = Stroke(width = max(1f, w * 0.005f)),
    )
}

private fun DrawScope.drawOfflineRing(w: Float, colour: Color) {
    drawCircle(
        colour,
        w * OVERLAY_R_FRAC * FaceRings.RING_R,
        Offset(size.width / 2f, size.height / 2f),
        style = Stroke(width = max(FaceRings.OFFLINE_MIN_PX, w * FaceRings.OFFLINE_W)),
    )
}

/**
 * The error ring: something went wrong. On the four animals and the robot,
 * a thin arc with a gap of [FaceRings.ERROR_GAP_DEG] degrees centred at the
 * BOTTOM, at the same radius as the offline ring, in the error colour. Still:
 * never moves or pulses, so it is fine under Still, calm motion and a
 * serious moment. Flat ends, so the gap is exactly the gap.
 *
 * @param w the face's box, its shorter side - see [OVERLAY_R_FRAC].
 */
private fun DrawScope.drawErrorRing(w: Float, colour: Color) {
    val r = w * OVERLAY_R_FRAC * FaceRings.RING_R
    val cx = size.width / 2f
    val cy = size.height / 2f
    drawArc(
        color = colour,
        startAngle = FaceRings.errorArcStart(),
        sweepAngle = FaceRings.errorArcSweep(),
        useCenter = false,
        topLeft = Offset(cx - r, cy - r),
        size = Size(r * 2f, r * 2f),
        style = Stroke(width = max(FaceRings.ERROR_MIN_PX, w * FaceRings.ERROR_W), cap = StrokeCap.Butt),
    )
}

/**
 * A ring's colour: [tint] made readable against [background]
 * ([FaceRings.tone]) and fixed - not the pattern's colour of the moment,
 * because standby BREATHES and a ring that breathed would be a ring that
 * moved. The desktop's `ringCss`. It used to be dimmed by the state's `dim`
 * and measured about 1.6 : 1 against the ground.
 */
private fun ringColourOf(tint: Color, background: Color): Color {
    fun ch(v: Float): Int = (v * 255f + 0.5f).toInt().coerceIn(0, 255)
    val c = FaceRings.tone(
        intArrayOf(ch(tint.red), ch(tint.green), ch(tint.blue)),
        intArrayOf(ch(background.red), ch(background.green), ch(background.blue)),
    )
    return Color(c[0], c[1], c[2])
}

/** The offline ring's colour: [state]'s own bound colour (standby's neutral grey unless the owner bound another). */
private fun offlineRingColour(bindings: Bindings, state: FaceState, background: Color): Color =
    ringColourOf(bindings.of(state).tint ?: Palette.NEUTRAL_3, background)

/** The error ring's colour: the error state's own bound colour. */
private fun errorRingColour(bindings: Bindings, background: Color): Color =
    ringColourOf(bindings.of(FaceState.ERROR).tint ?: Palette.ROSE_4, background)

/**
 * The rim ring drawn full, with one notch per waiting item.
 *
 * @param w the face's box, its shorter side - see [OVERLAY_R_FRAC].
 */
private fun DrawScope.drawNotches(cx: Float, cy: Float, w: Float, tint: Color, notches: Int) {
    val big = w * OVERLAY_R_FRAC
    drawCircle(
        tint.copy(alpha = 0.35f),
        big * 0.93f,
        Offset(cx, cy),
        style = Stroke(width = max(1f, w * 0.004f)),
    )
    if (notches <= 0) return
    val n = min(notches, 24)
    val inner = big * 0.86f
    val outer = big * 0.99f
    val stroke = max(1.5f, w * 0.012f)
    for (i in 0 until n) {
        val a = (-PI / 2 + i * (PI2 / n)).toFloat()
        drawLine(
            color = tint,
            start = Offset(cx + cos(a) * inner, cy + sin(a) * inner),
            end = Offset(cx + cos(a) * outer, cy + sin(a) * outer),
            strokeWidth = stroke,
        )
    }
}


/**
 * The glow ramp: white in the middle, transparent at the edge, painted once.
 *
 * 160px is plenty — a smooth radial ramp upscales invisibly, and at ARGB that
 * is about 100 KB held for the life of the composition. The colour comes from a
 * ColorFilter at draw time rather than from the bitmap, so the sprite never
 * needs rebuilding when the state colour changes.
 *
 * Modifier.drawWithCache does not solve this on its own: its cache re-runs on a
 * size or key change, and the glow's colour changes continuously, so it would
 * invalidate every frame. Splitting the shape from the tint is what makes it
 * cacheable at all.
 */
@Composable
private fun rememberGlowSprite(): ImageBitmap = remember {
    val n = 160
    val bitmap = android.graphics.Bitmap.createBitmap(
        n, n, android.graphics.Bitmap.Config.ARGB_8888,
    )
    android.graphics.Canvas(bitmap).drawCircle(
        n / 2f, n / 2f, n / 2f,
        android.graphics.Paint().apply {
            isAntiAlias = true
            shader = android.graphics.RadialGradient(
                n / 2f, n / 2f, n / 2f,
                android.graphics.Color.WHITE,
                android.graphics.Color.TRANSPARENT,
                android.graphics.Shader.TileMode.CLAMP,
            )
        },
    )
    bitmap.asImageBitmap()
}

/** A cheap deterministic 0..1 from an int. Replaces a per-frame Random. */
private fun hashUnit(seed: Int): Float {
    var x = seed * -1640531527
    x = x xor (x ushr 15)
    x *= -2048144789
    x = x xor (x ushr 13)
    return ((x ushr 8) and 0xFFFF) / 65535f
}
