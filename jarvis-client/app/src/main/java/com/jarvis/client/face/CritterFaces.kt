package com.jarvis.client.face

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.nativeCanvas
import com.jarvis.client.FaceState

/**
 * An animal face - a CHARACTER, where the other twenty faces are
 * instruments (rings, orbits, a drum skin). Five of them: [RedPanda],
 * [PygmyOwl], [SeaOtter], [Monkey] and the [Robot], each only its shader and
 * its pose; everything about how an animal is drawn on the phone lives here,
 * once (the robot is drawn exactly as an animal is).
 *
 * A character needs its own pose for every state, so an animal reads the
 * real state ([FaceFrame.state]) rather than the borrowed movement
 * ([FaceFrame.motion]): it sleeps through standby, sits up and looks at you,
 * still, while waiting on an approval (no wave - the owner's call), wears a
 * still, concerned look at an error and dozes when banked. It also reads
 * the host's eased option weights (calm motion, a serious moment, "Still")
 * and its list of recent changes ([FaceFrame.past]). The shell's transforms
 * (dim, the approval clock, the error shake) still apply around it exactly
 * as for every face.
 *
 * Drawn like [Nucleus]: one AGSL fragment shader through
 * `android.graphics.RuntimeShader`, no mesh and no model file. Each shader
 * comes from the SAME source as the desktop's (`jarvis-desktop/critters/`,
 * generated into [CritterShaders]), and each pose from a Kotlin copy of the
 * desktop's pose code that `CritterPoseTest` checks against it - so the
 * phone's animals are the desktop's, not lookalikes.
 *
 * Colour: the fur and feathers keep their own colours. [draw]'s `hot` - the
 * owner's bound colour for this state - is the orb, which is also a real
 * light on the animal; `cool` is the rim light round it. Repainting the
 * whole animal per state would read as a different animal.
 */
abstract class CritterFace(
    final override val id: String,
    final override val name: String,
    private val source: String,
) : Face {

    /** This animal's pose for the frame (its pose code's flat list). */
    protected abstract fun pose(f: FaceFrame): FloatArray

    /** A pose as uniform name to value, with the voice's mouth. */
    protected abstract fun uniformsOf(p: FloatArray, mouth: FloatArray?): Map<String, FloatArray>

    /** Where a pose's sleeping Zs rise from: [asleep, x, y] (see [CritterPose.overlay]). */
    protected abstract fun overlayOf(p: FloatArray, yaw: Float, pitch: Float): FloatArray

    /**
     * Whether one of its idle happenings (a stretch, a scratch, an ear
     * turning) is playing at clock [t] in [state] - its pose's `busy`, the
     * desktop's `busy(state, t)`, checked against it by CritterPoseTest. Only
     * the frame pacer asks ([FaceHost.restFps]): at rest an animal is drawn
     * 30 or 60 times a second, and at the full rate while one plays.
     */
    abstract fun busyAt(state: FaceState, t: Float): Boolean

    /**
     * [busyAt], told how long the face has shown [state] ([since], seconds)
     * and its [opts] - so one of its cute moments counts as well (the pose's
     * `busy(state, t, since, opts)`, the desktop's). A face whose pose has
     * no cute moments need not override it.
     */
    open fun busyAt(state: FaceState, t: Float, since: Float, opts: CritterPose.Opts): Boolean = busyAt(state, t)

    /**
     * Whether one of the face's own-timed talking gestures (a nod, a paw or
     * a mitten, a tilt - the timing used until the host hands the pose
     * Jarvis's phrase ends) is playing at clock [t]: its pose's `gesturing`,
     * the desktop's `gesturing(t)`, checked against it by CritterPoseTest.
     * The host asks before it switches the gestures over to the phrase ends
     * part way into an answer, so a gesture is never cut off half way. A
     * face with no talking gestures of its own need not override it.
     */
    open fun talkingAt(t: Float): Boolean = false

    /** How long each of its tricks lasts, in seconds (a tap, or "do a trick": the next one in turn). */
    open val trickLens: FloatArray = FloatArray(0)

    /** Where a point of its head is in this frame's picture, 0..1 across and down; null: it does not say. */
    protected open fun headAt(p: FloatArray, x: Float, y: Float, z: Float, yaw: Float, pitch: Float): FloatArray? = null

    /**
     * How close the picture is, drawn [dp] wide: [zoom, how far up its middle
     * moves]. Only the fifteen characters come closer, when they are small
     * ([CouncilPose.frame]).
     */
    open fun framing(dp: Float): FloatArray = PLAIN_FRAME

    /** [framing] for this frame: never closer for a face that is out of its box. */
    fun framingFor(f: FaceFrame, dp: Float): FloatArray = if (f.whole) PLAIN_FRAME else framing(dp)

    /** Uniforms of its own that are not the pose's (the seven people's skin). */
    protected open fun ownUniforms(x: ExtraFrame): Map<String, FloatArray> = emptyMap()

    /** What the host remembered at the last state changes (see [CritterPose.Hist]). */
    protected fun hist(f: FaceFrame) =
        CritterPose.Hist(prev2 = f.prevState2, gap = f.prevGap, prevAmp = f.prevAmp, prevAmp2 = f.prevAmp2, past = f.past)

    /**
     * Calm motion, a serious moment, "Still" - the host's eased weights - and
     * the new behaviours the host feeds ([FaceFrame.behave]: the owner's
     * switches, a focus session, the pauses, the moments, petting and a face
     * switch; see [CritterPose.Opts] and [AnimalFeed]).
     */
    protected fun opts(f: FaceFrame): CritterPose.Opts {
        val x = f.extra
        val o = f.behave.copy(calm = f.calmW, serious = f.seriousW, still = f.stillW, orb = x.orb, worn = x.item, life = x.life, music = x.music?.moves?.most ?: 0f)
        // A trick asked for by hand plays even with the cute moments switched off.
        return if (x.trick < 0) o else o.copy(trick = x.trick, trickAgo = x.trickAgo, cute = 1f)
    }

    // The shell's spin rate. This receives the BORROWED movement (approval,
    // standby and banked arrive as IDLE, error as THINKING), so the desktop's
    // `st[...].sp` for those four states is set to the borrowed movement's
    // rate - the orb then swirls at the same pace on both. Only the orb's
    // swirl turns with it: breathing and blinking run on the clock, so the
    // animal never freezes when a state's spin stops (banked).
    override fun speedFor(motion: FaceState) = when (motion) {
        FaceState.LISTENING -> 1.0f
        FaceState.THINKING -> 1.6f
        FaceState.SPEAKING -> 0.8f
        else -> 0.5f
    }

    // Compiled lazily on first draw, like Nucleus's: `Faces.all` touches
    // every face at startup, and an owner who never picks an animal should
    // never pay for compiling it. Or ahead of that, off the main thread, by
    // [warm] - the default lazy is synchronized, so a draw that arrives while
    // a background thread is still compiling simply waits for that one
    // compile rather than starting a second.
    private val shader by lazy { android.graphics.RuntimeShader(source) }
    private val paint by lazy { android.graphics.Paint().apply { shader = this@CritterFace.shader } }

    /**
     * Compiles this animal's shader now, on the calling thread, if it is not
     * compiled yet. Only builds the `RuntimeShader` (SkSL's own compile,
     * which needs no GPU and no main thread); nothing is drawn, and every
     * uniform is still set on the main thread at draw time. A shader that
     * fails to compile is left for the draw to fail on, as before.
     */
    fun warm() {
        runCatching { shader }
    }

    // The colour filter that dims the whole animal (DimRule), rebuilt only
    // when the dim or the ground changes - once per state change, not per
    // frame. Main thread only, like every draw.
    private var filterDim = 1f
    private var filterGround: Color? = null
    private var filter: android.graphics.ColorFilter? = null

    private fun filterFor(dim: Float, ground: Color?): android.graphics.ColorFilter? {
        if (ground == null) return null
        if (dim == filterDim && ground == filterGround) return filter
        filterDim = dim
        filterGround = ground
        filter = DimRule.matrix(dim, ground.red, ground.green, ground.blue)
            ?.let { android.graphics.ColorMatrixColorFilter(it) }
        return filter
    }

    /**
     * How much of the phone's full resolution an animal is traced at, before
     * it is enlarged to fill the face: the quality level's
     * [QualityTier.animalTrace] - Lower 0.4, Balanced 0.5, High 0.75, Maximum
     * 1.0 (the spec's `frame_rate.animals.levels`, 2026-09-28).
     *
     * (Before that: High 0.5, Medium 0.4, Low about 0.31, Max 0.75. The
     * reasoning below is why it is not simply always 1.0.)
     *
     * Why not full resolution, as Nucleus does: measured through Skia (the
     * engine Android draws with), the red panda costs about 4 times Nucleus
     * per pixel (the owl and otter are lighter), and at the Large face size
     * that is more than a phone should spend on a face at the display's
     * rate. Half the width and height is a quarter of the pixels, so about a
     * quarter of the work - and because the animals are soft and rounded, the
     * enlarged picture
     * differs from the sharp one by about 1/255 on average; the shader's own
     * feathered outline hides the steps enlarging would otherwise show.
     *
     * Tied to the quality level, so when Auto adjust steps down because
     * frames arrive late, the animal gets cheaper too; and Auto may take an
     * animal up to Maximum - the full resolution - on a phone whose frames
     * take under a quarter of their time (FrameGovernor), never in battery
     * saver and never while it is warm.
     */
    private fun traceScale(): Float = FaceQuality.current.tier.animalTrace

    /**
     * The small offscreen pictures this animal is traced into, one per size
     * STEP, kept apart for the still thumbnail and the live face.
     *
     * Kept apart because the live face and the picker's still thumbnail can
     * be on screen together, and a picture re-recorded for one would change
     * the other's too - a thumbnail that is only drawn once would start
     * showing the live animal. So [FaceFrame.still] is part of the key.
     *
     * One per size STEP ([LAYER_STEP] pixels), not per exact size: while
     * Jarvis speaks or listens the face's radius wobbles a few percent with
     * the voice, and keyed by the exact size that was a new node and a new
     * offscreen buffer almost every frame. Rounded up to a step, the wobble
     * lands on one size, or two neighbours that both stay here. The picture
     * is traced at the step's size, so it is at most a step sharper than
     * asked, never blurrier.
     *
     * Least recently used goes first when full, because a face whose size
     * animates passes through many steps; dropping one is safe - whatever
     * already drew it keeps its own reference until it redraws.
     */
    private val layers = LinkedHashMap<Int, android.graphics.RenderNode>(8, 0.75f, true)

    private fun layerFor(px: Int, still: Boolean): android.graphics.RenderNode {
        val key = if (still) -px else px
        layers[key]?.let { return it }
        if (layers.size >= 4) layers.remove(layers.keys.first())
        return newLayer().also { layers[key] = it }
    }

    private fun newLayer() = android.graphics.RenderNode(id).apply {
        // Forces an offscreen buffer the size of this node. That buffer is what
        // makes this cheaper: the shader runs once per pixel of IT, and the
        // enlarging happens when it is drawn scaled below.
        setUseCompositingLayer(true, null)
    }

    override fun draw(
        scope: DrawScope, cx: Float, cy: Float, r: Float,
        hot: Color, cool: Color, f: FaceFrame,
    ) = drawDimmed(scope, cx, cy, r, hot, cool, f, ground = null)

    /**
     * [draw], with the whole picture dimmed for the state (DimRule): every
     * pixel blended toward [ground] by the shell's own per-state factor, the
     * same one every other face's colours are dimmed by - standby's laid
     * over [FaceFrame.awakeDim] as far as the pose has nodded off
     * ([DimRule.sleep]). FaceView's `drawFace` calls this, handing [hot] and [cool]
     * UNdimmed, since the picture's dim covers the orb as well. A null
     * [ground] dims nothing (a caller that has already dimmed the colours).
     *
     * The filter goes on the paint that runs the shader, so it costs one
     * matrix per pixel of the small traced picture, and the software path
     * gets exactly the same picture.
     */
    /**
     * The dim this animal is drawn with in frame [f] - [drawDimmed]'s own,
     * standby's laid over [FaceFrame.awakeDim] as far as the pose has nodded
     * off ([DimRule.sleep]) - for what is drawn BEHIND it (the sun, moon and
     * weather, `drawSkyBehind`), which darkens and brightens with it.
     */
    fun dimFor(f: FaceFrame): Float = DimRule.sleep(f.awakeDim, posed(f).overlay[0])

    /**
     * One frame's pose and Zs anchor, worked out once (owner's pick of
     * 2026-12-12, "a smoothness fix for the animal faces on the phone").
     * With the sun and moon and a seasonal touch showing, the sky, the
     * season and the animal itself each asked for the same frame's pose -
     * three full poses and four overlays a frame, every one the same
     * numbers. A [FaceFrame] is immutable and the pose is a pure function of
     * it, so the same frame object always has the same answer; a new frame
     * is a new object, so nothing stale is ever reused. One holder swapped
     * whole, so a second thread drawing (a widget snapshot) never sees a
     * pose paired with another frame's overlay. Treat both arrays as read
     * only - copy before changing one (as [drawZs] does).
     */
    private class Posed(val frame: FaceFrame, val pose: FloatArray, val overlay: FloatArray)

    @Volatile private var lastPosed: Posed? = null

    /**
     * Where its orb is in this frame's picture, 0..1 across and down - the
     * robot, which has none, the light on its chest; a character holding none,
     * a place beside its head. For the watching lens. [frame]: [framing].
     */
    fun orbAt(f: FaceFrame, scene: SceneScript, frame: FloatArray = PLAIN_FRAME): List<Double>? {
        val orb = if (id == "robot") floatArrayOf(0f, -0.42f, -0.3f) else OrbAway.apply(id, uniformsOf(posed(f).pose, null), f.extra.animalOrb)["uOrb"] ?: return null
        if (orb.size > 3 && orb[3] < 0f) return listOf(0.84, 0.20)
        val at = scene.call("project", id, listOf(orb[0], orb[1], orb[2]), f.yaw, f.pitch, 1) as? List<*> ?: return null
        val (z, up) = frame
        return listOf(0.5 + (toNum(at[0]) - 0.5) * z, 0.5 + (toNum(at[1]) - 0.5) * z + up * z / 2)
    }

    /** [headAt] for this frame, as the scene asks for it (what flies off a trick). */
    fun headIn(f: FaceFrame, frame: FloatArray = PLAIN_FRAME): Any = SceneScript.function { a ->
        headAt(posed(f).pose, toNum(a[0]).toFloat(), toNum(a[1]).toFloat(), toNum(a[2]).toFloat(), f.yaw, f.pitch)
            ?.let { arrayListOf(0.5 + it[0] * frame[0] / 2.0, 0.5 - (it[1] - frame[1]) * frame[0] / 2.0) } ?: arrayListOf(0.5, 0.5)
    }

    /** Whether [headIn] knows (the four cubs and the fifteen characters do). */
    fun tellsHead(f: FaceFrame): Boolean = headAt(posed(f).pose, 0f, 0f, 0f, 0f, 0f) != null

    private fun posed(f: FaceFrame): Posed {
        lastPosed?.let { if (it.frame === f) return it }
        val p = pose(f)
        return Posed(f, p, overlayOf(p, f.yaw, f.pitch)).also { lastPosed = it }
    }

    fun drawDimmed(
        scope: DrawScope, cx: Float, cy: Float, r: Float,
        hot: Color, cool: Color, f: FaceFrame, ground: Color?,
    ) = with(scope) {
        val posed = posed(f)
        val p = posed.pose
        // Standby's dim follows the pose nodding off and waking (DimRule.sleep).
        paint.colorFilter = filterFor(DimRule.sleep(f.awakeDim, posed.overlay[0]), ground)
        val uniforms = OrbAway.apply(id, uniformsOf(p, f.mouth), f.extra.animalOrb) + ownUniforms(f.extra)
        val frame = framingFor(f, 4f * r / density)
        val (near, up) = frame
        // What it wears: a second picture over the first, posed, turned and
        // lit the same (CritterWear). Null while there is none.
        val worn = CritterWear.ready(id, f.extra)
        worn?.dress(id, f.extra, uniforms, paint.colorFilter)
        // What it plays, over all of it the same way; it takes its place from the hands.
        val band = f.extra.music?.shown?.takeIf { it > 0f }?.let { k -> CritterWear.band(id)?.also { it.play(k, paint.colorFilter) } }
        // No soft shadow on a small face or at Lower (AnimalPace.noShadow):
        // the animal's square, 4r, is the desktop's canvas, in device pixels.
        val noShadow = if (AnimalPace.noShadow(4f * r, FaceQuality.current.tier)) 1f else 0f
        /** Everything a picture of this frame needs, at centre ([x], [y]) and scale [u]. */
        fun aim(s: android.graphics.RuntimeShader, x: Float, y: Float, u: Float) {
            for ((name, v) in uniforms) {
                when (v.size) {
                    1 -> s.setFloatUniform(name, v[0])
                    2 -> s.setFloatUniform(name, v[0], v[1])
                    3 -> s.setFloatUniform(name, v[0], v[1], v[2])
                    else -> s.setFloatUniform(name, v[0], v[1], v[2], v[3])
                }
            }
            s.setFloatUniform("uHot", hot.red, hot.green, hot.blue)
            s.setFloatUniform("uCool", cool.red, cool.green, cool.blue)
            // Dragging turns the camera round the animal, as it turns every
            // other 3D face; there is no automatic spin - a character faces
            // you. While "Watch with me" is paused it turns its back.
            s.setFloatUniform("uYaw", f.yaw + f.extra.turn)
            s.setFloatUniform("uPit", f.pitch)
            s.setFloatUniform("uZoom", 1f)
            s.setFloatUniform("uTime", f.angle)
            s.setFloatUniform("uNoShadow", noShadow)
            // Closer in and further up when a character is small: [framing].
            s.setFloatUniform("uCenter", x, y + up * near * u)
            s.setFloatUniform("uR", near * u)
            // One pixel of the picture, for the shader's feathered outline.
            s.setFloatUniform("uPx", 1f / (near * u))
        }

        // Same framing as Nucleus: the desktop's p = 1 is half its canvas,
        // which is 2r here. The animal is drawn over the square 4r a side
        // round the centre; a ray that misses it (and the orb's glow)
        // returns transparent, so the corners cost one test and paint nothing.
        val side = 4f * r
        val canvas = drawContext.canvas.nativeCanvas
        if (!canvas.isHardwareAccelerated || side < 1f) {
            // A software canvas (a bitmap snapshot) cannot hold an offscreen
            // layer. Trace at full size, as Nucleus does.
            aim(shader, cx, cy, 2f * r)
            // The same paint as the layer below, so the same dim. (It was a
            // ShaderBrush of the same shader; a Paint carries the filter.)
            canvas.drawRect(cx - 2f * r, cy - 2f * r, cx + 2f * r, cy + 2f * r, paint)
            if (worn != null) {
                aim(worn.shader, cx, cy, 2f * r)
                canvas.drawRect(cx - 2f * r, cy - 2f * r, cx + 2f * r, cy + 2f * r, worn.paint)
            }
            if (band != null) {
                aim(band.shader, cx, cy, 2f * r)
                canvas.drawRect(cx - 2f * r, cy - 2f * r, cx + 2f * r, cy + 2f * r, band.paint)
            }
            drawZs(this, cx, cy, r, f, p, frame)
            return@with
        }

        // The size traced at: the tier's share of full size, rounded UP to a
        // whole step (see [layers]), and never under 64. Every number the
        // shader gets below is worked out from this px - the node's real
        // size - so the picture fills the face exactly whatever the rounding.
        val need = kotlin.math.ceil(side * traceScale()).toInt().coerceAtLeast(64)
        val px = (need + LAYER_STEP - 1) / LAYER_STEP * LAYER_STEP
        val k = px / side
        aim(shader, px / 2f, px / 2f, 2f * r * k)
        if (worn != null) aim(worn.shader, px / 2f, px / 2f, 2f * r * k)
        if (band != null) aim(band.shader, px / 2f, px / 2f, 2f * r * k)

        // For the Face editor's readout: traced / drawn, the live face only.
        if (!f.still) FaceQuality.noteTrace(px, kotlin.math.round(side).toInt())
        val own = f.ownLayer
        val node = if (own == null) layerFor(px, f.still) else own.node ?: newLayer().also { own.node = it }
        node.setPosition(0, 0, px, px)
        val rec = node.beginRecording(px, px)
        try {
            rec.drawRect(0f, 0f, px.toFloat(), px.toFloat(), paint)
            if (worn != null) rec.drawRect(0f, 0f, px.toFloat(), px.toFloat(), worn.paint)
            if (band != null) rec.drawRect(0f, 0f, px.toFloat(), px.toFloat(), band.paint)
        } finally {
            node.endRecording()
        }
        canvas.save()
        canvas.translate(cx - 2f * r, cy - 2f * r)
        // Enlarged back to full size when composited - filtered, so smooth.
        canvas.scale(1f / k, 1f / k)
        canvas.drawRenderNode(node)
        canvas.restore()
        drawZs(this, cx, cy, r, f, p, frame)
    }

    // One path, reused: the Zs' three strokes, rebuilt per letter (main thread).
    private val zPath = androidx.compose.ui.graphics.Path()

    /**
     * THE SLEEPING Zs (owner, 2026-09-28): small z's rising from beside the
     * head while the animal is on standby - never while Jarvis cannot be
     * reached ([FaceFrame.zsW] fades them out then: the hollow ring alone
     * says that). Where each is, how big and how see-through is
     * [CritterPose.zs] - the desktop's own numbers, checked against its
     * fixture - so both apps draw the same Zs; this only turns them into
     * pixels: the shader's units are 2r from the centre, y UP. Drawn flat
     * over the picture (the shader is at its size limit), in the state's
     * bound colour lightened toward white ([FaceFrame.zsTint]). The letter is
     * three strokes, not a font's "z", so it is the same shape as the
     * desktop's. Calm motion is one still z. TalkBack hears nothing more:
     * the face already says it is on standby.
     */
    private fun drawZs(scope: DrawScope, cx: Float, cy: Float, r: Float, f: FaceFrame, p: FloatArray, frame: FloatArray) {
        if (f.zsW <= 0f || f.still) return
        // The frame's own overlay when [p] is its pose, copied: it is changed below.
        val ov = lastPosed?.takeIf { it.pose === p }?.overlay?.copyOf() ?: overlayOf(p, f.yaw, f.pitch)
        ov[0] *= f.zsW
        if (ov[0] <= 0.002f) return
        val zs = CritterPose.zs(f.t, ov, f.calmW)
        val k = 2f * r * frame[0]
        for (i in 0 until CritterPose.Zs.COUNT) {
            val a = zs[i * 5 + 3]
            if (a <= 0.004f) continue
            val sz = zs[i * 5 + 2] * k
            val hw = sz * CritterPose.Zs.WIDTH / 2f
            val hh = sz / 2f
            val tilt = zs[i * 5 + 4]
            // Counter-clockwise on screen (zs() has y UP): a y-down rotation
            // by -tilt.
            val c = kotlin.math.cos(-tilt)
            val sn = kotlin.math.sin(-tilt)
            val px = cx + zs[i * 5] * k
            val py = cy - (zs[i * 5 + 1] - frame[1]) * k
            fun pt(x: Float, y: Float) = androidx.compose.ui.geometry.Offset(px + x * c - y * sn, py + x * sn + y * c)
            zPath.reset()
            pt(-hw, -hh).let { zPath.moveTo(it.x, it.y) }
            pt(hw, -hh).let { zPath.lineTo(it.x, it.y) }
            pt(-hw, hh).let { zPath.lineTo(it.x, it.y) }
            pt(hw, hh).let { zPath.lineTo(it.x, it.y) }
            scope.drawPath(
                zPath,
                color = f.zsTint,
                alpha = a,
                style = androidx.compose.ui.graphics.drawscope.Stroke(
                    width = kotlin.math.max(1f, sz * CritterPose.Zs.STROKE),
                    cap = androidx.compose.ui.graphics.StrokeCap.Round,
                    join = androidx.compose.ui.graphics.StrokeJoin.Round,
                ),
            )
        }
    }
}

private val PLAIN_FRAME = floatArrayOf(1f, 0f)

/**
 * The size step the animals' offscreen pictures are rounded up to, in
 * pixels - see [CritterFace]'s `layers`. Small enough that the extra
 * sharpness costs little (at most 15 pixels a side), big enough that the
 * voice's wobble in the face's size stays inside one or two steps.
 */
private const val LAYER_STEP = 16

// Each animal's mouth is the voice's own mouth shape ([FaceFrame.mouth]: the
// mouth track sampled at what is being heard), or shut when there is none -
// a typed answer, Quiet mode, an answer kept on screen.

/** The red panda, holding its orb in its lap. */
object RedPanda : CritterFace("redpanda", "Red Panda", CritterShaders.RED_PANDA) {
    override fun pose(f: FaceFrame) =
        CritterPose.pose(f.state, f.prevState, f.hitchPhase, f.t, f.amp, hist = hist(f), opts = opts(f))
    override fun uniformsOf(p: FloatArray, mouth: FloatArray?) = CritterPose.uniforms(p, mouth)
    override fun overlayOf(p: FloatArray, yaw: Float, pitch: Float) = CritterPose.overlay(p, yaw, pitch, 1f)
    override fun busyAt(state: FaceState, t: Float) = CritterPose.busy(state, t)
    override fun busyAt(state: FaceState, t: Float, since: Float, opts: CritterPose.Opts) =
        CritterPose.busy(state, t, since, opts)
    override fun talkingAt(t: Float) = CritterPose.gesturing(t)
    override val trickLens get() = CritterPose.CUTE_LEN
}

/** The pygmy owl on its branch, its orb floating beside it. */
object PygmyOwl : CritterFace("pygmyowl", "Pygmy Owl", CritterShaders.PYGMY_OWL) {
    override fun pose(f: FaceFrame) =
        OwlPose.pose(f.state, f.prevState, f.hitchPhase, f.t, f.amp, hist = hist(f), opts = opts(f))
    override fun uniformsOf(p: FloatArray, mouth: FloatArray?) = OwlPose.uniforms(p, mouth)
    override fun overlayOf(p: FloatArray, yaw: Float, pitch: Float) = OwlPose.overlay(p, yaw, pitch, 1f)
    override fun busyAt(state: FaceState, t: Float) = OwlPose.busy(state, t)
    override fun busyAt(state: FaceState, t: Float, since: Float, opts: CritterPose.Opts) =
        OwlPose.busy(state, t, since, opts)
    override fun talkingAt(t: Float) = OwlPose.gesturing(t)
    override val trickLens get() = OwlPose.CUTE_LEN
}

/** The sea otter afloat in its pool, a glowing pebble on its chest. */
object SeaOtter : CritterFace("seaotter", "Sea Otter", CritterShaders.SEA_OTTER) {
    override fun pose(f: FaceFrame) =
        OtterPose.pose(f.state, f.prevState, f.hitchPhase, f.t, f.amp, hist = hist(f), opts = opts(f))
    override fun uniformsOf(p: FloatArray, mouth: FloatArray?) = OtterPose.uniforms(p, mouth)
    override fun overlayOf(p: FloatArray, yaw: Float, pitch: Float) = OtterPose.overlay(p, yaw, pitch, 1f)
    override fun busyAt(state: FaceState, t: Float) = OtterPose.busy(state, t)
    override fun busyAt(state: FaceState, t: Float, since: Float, opts: CritterPose.Opts) =
        OtterPose.busy(state, t, since, opts)
    override fun talkingAt(t: Float) = OtterPose.gesturing(t)
    override val trickLens get() = OtterPose.CUTE_LEN
}

/**
 * The monkey, hanging by one arm from its vine and swinging gently, its
 * banana - its orb - in the other hand; asleep, it sits on the vine.
 */
object Monkey : CritterFace("monkey", "Monkey", CritterShaders.MONKEY) {
    override fun pose(f: FaceFrame) =
        MonkeyPose.pose(f.state, f.prevState, f.hitchPhase, f.t, f.amp, hist = hist(f), opts = opts(f))
    override fun uniformsOf(p: FloatArray, mouth: FloatArray?) = MonkeyPose.uniforms(p, mouth)
    override fun overlayOf(p: FloatArray, yaw: Float, pitch: Float) = MonkeyPose.overlay(p, yaw, pitch, 1f)
    override fun busyAt(state: FaceState, t: Float) = MonkeyPose.busy(state, t)
    override fun busyAt(state: FaceState, t: Float, since: Float, opts: CritterPose.Opts) =
        MonkeyPose.busy(state, t, since, opts)
    override fun talkingAt(t: Float) = MonkeyPose.gesturing(t)
    override val trickLens get() = MonkeyPose.CUTE_LEN
}

/**
 * The robot (the owner's fifth face, 2026-09-28): a small cute robot that
 * floats, a soft shadow on the ground below it. No mouth and no orb - its
 * glowing eyes on its visor are its face, in the state's colour (`hot`, the
 * colour the animals' orbs glow in), and while Jarvis speaks they pulse with
 * the real voice ([FaceFrame.mouth]) instead of a mouth moving. Now and then
 * at rest it zips round inside its own space, and it waves or polishes its
 * visor. Everything else is an animal's: this class draws it the same way.
 */
object Robot : CritterFace("robot", "Robot", CritterShaders.ROBOT) {
    override fun pose(f: FaceFrame) =
        RobotPose.pose(f.state, f.prevState, f.hitchPhase, f.t, f.amp, hist = hist(f), opts = opts(f))
    override fun uniformsOf(p: FloatArray, mouth: FloatArray?) = RobotPose.uniforms(p, mouth)
    override fun overlayOf(p: FloatArray, yaw: Float, pitch: Float) = RobotPose.overlay(p, yaw, pitch, 1f)
    override fun busyAt(state: FaceState, t: Float) = RobotPose.busy(state, t)
    override fun busyAt(state: FaceState, t: Float, since: Float, opts: CritterPose.Opts) =
        RobotPose.busy(state, t, since, opts)
    override fun talkingAt(t: Float) = RobotPose.gesturing(t)
    override val trickLens get() = RobotPose.CUTE_LEN
}

/** The cat (the owner, 2026-12-22): grey and striped, its orb in its lap, its tail never quite still. */
object Cat : CritterFace("cat", "Cat", CritterShaders.CAT) {
    override fun pose(f: FaceFrame) =
        CatPose.pose(f.state, f.prevState, f.hitchPhase, f.t, f.amp, hist = hist(f), opts = opts(f))
    override fun uniformsOf(p: FloatArray, mouth: FloatArray?) = CatPose.uniforms(p, mouth)
    override fun overlayOf(p: FloatArray, yaw: Float, pitch: Float) = CatPose.overlay(p, yaw, pitch, 1f)
    override fun busyAt(state: FaceState, t: Float) = CatPose.busy(state, t)
    override fun busyAt(state: FaceState, t: Float, since: Float, opts: CritterPose.Opts) =
        CatPose.busy(state, t, since, opts)
    override fun talkingAt(t: Float) = CatPose.gesturing(t)
    override val trickLens get() = CatPose.lens
    override fun headAt(p: FloatArray, x: Float, y: Float, z: Float, yaw: Float, pitch: Float) = CatPose.point(p, x, y, z, yaw, pitch)
}

/** The penguin: smooth and round, its orb on its feet, its flippers doing the talking. */
object Penguin : CritterFace("penguin", "Penguin", CritterShaders.PENGUIN) {
    override fun pose(f: FaceFrame) =
        PenguinPose.pose(f.state, f.prevState, f.hitchPhase, f.t, f.amp, hist = hist(f), opts = opts(f))
    override fun uniformsOf(p: FloatArray, mouth: FloatArray?) = PenguinPose.uniforms(p, mouth)
    override fun overlayOf(p: FloatArray, yaw: Float, pitch: Float) = PenguinPose.overlay(p, yaw, pitch, 1f)
    override fun busyAt(state: FaceState, t: Float) = PenguinPose.busy(state, t)
    override fun busyAt(state: FaceState, t: Float, since: Float, opts: CritterPose.Opts) =
        PenguinPose.busy(state, t, since, opts)
    override fun talkingAt(t: Float) = PenguinPose.gesturing(t)
    override val trickLens get() = PenguinPose.lens
    override fun headAt(p: FloatArray, x: Float, y: Float, z: Float, yaw: Float, pitch: Float) = PenguinPose.point(p, x, y, z, yaw, pitch)
}

/** The axolotl: a wide, soft head and six feathery gills, half afloat. */
object Axolotl : CritterFace("axolotl", "Axolotl", CritterShaders.AXOLOTL) {
    override fun pose(f: FaceFrame) =
        AxolotlPose.pose(f.state, f.prevState, f.hitchPhase, f.t, f.amp, hist = hist(f), opts = opts(f))
    override fun uniformsOf(p: FloatArray, mouth: FloatArray?) = AxolotlPose.uniforms(p, mouth)
    override fun overlayOf(p: FloatArray, yaw: Float, pitch: Float) = AxolotlPose.overlay(p, yaw, pitch, 1f)
    override fun busyAt(state: FaceState, t: Float) = AxolotlPose.busy(state, t)
    override fun busyAt(state: FaceState, t: Float, since: Float, opts: CritterPose.Opts) =
        AxolotlPose.busy(state, t, since, opts)
    override fun talkingAt(t: Float) = AxolotlPose.gesturing(t)
    override val trickLens get() = AxolotlPose.lens
    override fun headAt(p: FloatArray, x: Float, y: Float, z: Float, yaw: Float, pitch: Float) = AxolotlPose.point(p, x, y, z, yaw, pitch)
}

/** The little dragon: small wings, a ridge down its back, and smoke rings. */
object Dragon : CritterFace("dragon", "Dragon", CritterShaders.DRAGON) {
    override fun pose(f: FaceFrame) =
        DragonPose.pose(f.state, f.prevState, f.hitchPhase, f.t, f.amp, hist = hist(f), opts = opts(f))
    override fun uniformsOf(p: FloatArray, mouth: FloatArray?) = DragonPose.uniforms(p, mouth)
    override fun overlayOf(p: FloatArray, yaw: Float, pitch: Float) = DragonPose.overlay(p, yaw, pitch, 1f)
    override fun busyAt(state: FaceState, t: Float) = DragonPose.busy(state, t)
    override fun busyAt(state: FaceState, t: Float, since: Float, opts: CritterPose.Opts) =
        DragonPose.busy(state, t, since, opts)
    override fun talkingAt(t: Float) = DragonPose.gesturing(t)
    override val trickLens get() = DragonPose.lens
    override fun headAt(p: FloatArray, x: Float, y: Float, z: Float, yaw: Float, pitch: Float) = DragonPose.point(p, x, y, z, yaw, pitch)
}

/**
 * One of the fifteen characters (the owner, 2026-12-24: "All fifteen"): the
 * Steward to the Vanguard, drawn and dressed exactly as an animal is. Its
 * poses are [CouncilPose]'s, and it differs in three small ways: it holds an
 * orb only when the owner switches that on, the seven people take a skin tone
 * ([SkinTone]; [skin] and [lip] are their own), and the picture comes closer
 * when it is small.
 */
sealed class CouncilFace(
    id: String, name: String, source: String,
    private val pose: CouncilPose,
    private val skin: FloatArray? = null,
    private val lip: FloatArray? = null,
) : CritterFace(id, name, source) {
    override fun pose(f: FaceFrame): FloatArray {
        val p = pose.pose(f.state, f.prevState, f.hitchPhase, f.t, f.amp, hist = hist(f), opts = opts(f))
        return f.extra.music?.let { MusicMoves.groove(id, p, it.moves, it.beat, it.size) } ?: p
    }
    override fun uniformsOf(p: FloatArray, mouth: FloatArray?) = pose.uniforms(p, mouth)
    override fun overlayOf(p: FloatArray, yaw: Float, pitch: Float) = pose.overlay(p, yaw, pitch, 1f)
    override fun busyAt(state: FaceState, t: Float) = pose.busy(state, t)
    override fun busyAt(state: FaceState, t: Float, since: Float, opts: CritterPose.Opts) = pose.busy(state, t, since, opts)
    override fun talkingAt(t: Float) = pose.gesturing(t)
    override val trickLens get() = pose.lens
    override fun headAt(p: FloatArray, x: Float, y: Float, z: Float, yaw: Float, pitch: Float) = pose.point(p, x, y, z, yaw, pitch)
    override fun framing(dp: Float) = CouncilPose.frame(dp)
    override fun ownUniforms(x: ExtraFrame) = if (skin == null || lip == null) emptyMap() else SkinTone.uniforms(skin, lip, x.skin)
}

/** Steward: keeps the house and the hours. */
object Steward : CouncilFace("steward", "Steward", CritterShaders.STEWARD, StewardPose, skin = floatArrayOf(0.4f, 0.2f, 0.125f), lip = floatArrayOf(0.36f, 0.135f, 0.105f))

/** Archivist: knows which page you mean. */
object Archivist : CouncilFace("archivist", "Archivist", CritterShaders.ARCHIVIST, ArchivistPose, skin = floatArrayOf(0.15f, 0.06f, 0.032f), lip = floatArrayOf(0.19f, 0.05f, 0.042f))

/** Navigator: picks the heading. */
object Navigator : CouncilFace("navigator", "Navigator", CritterShaders.NAVIGATOR, NavigatorPose, skin = floatArrayOf(0.27f, 0.122f, 0.066f), lip = floatArrayOf(0.25f, 0.085f, 0.06f))

/** Oracle: older than the question. */
object Oracle : CouncilFace("oracle", "Oracle", CritterShaders.ORACLE, OraclePose)

/** Prism: turns a question to the light. */
object Prism : CouncilFace("prism", "Prism", CritterShaders.PRISM, PrismPose)

/** Knight: never leaves the door. */
object Knight : CouncilFace("knight", "Knight", CritterShaders.KNIGHT, KnightPose)

/** Breakwater: stands where the storm lands. */
object Breakwater : CouncilFace("breakwater", "Breakwater", CritterShaders.BREAKWATER, BreakwaterPose, skin = floatArrayOf(0.165f, 0.072f, 0.04f), lip = floatArrayOf(0.175f, 0.06f, 0.05f))

/** Keystone: lifts it anyway. */
object Keystone : CouncilFace("keystone", "Keystone", CritterShaders.KEYSTONE, KeystonePose, skin = floatArrayOf(0.33f, 0.165f, 0.095f), lip = floatArrayOf(0.23f, 0.092f, 0.07f))

/** Diver: goes down for the answer. */
object Diver : CouncilFace("diver", "Diver", CritterShaders.DIVER, DiverPose)

/** Whiz: it nearly works. */
object Whiz : CouncilFace("whiz", "Whiz", CritterShaders.WHIZ, WhizPose, skin = floatArrayOf(0.24f, 0.105f, 0.052f), lip = floatArrayOf(0.2f, 0.07f, 0.05f))

/** Moon Herald: comes at night, with the news. */
object MoonHerald : CouncilFace("moonherald", "Moon Herald", CritterShaders.MOON_HERALD, MoonHeraldPose)

/** Rainmaker: read its mood from the weather. */
object Rainmaker : CouncilFace("rainmaker", "Rainmaker", CritterShaders.RAINMAKER, RainmakerPose)

/** Headliner: every answer has a chorus. */
object Headliner : CouncilFace("headliner", "Headliner", CritterShaders.HEADLINER, HeadlinerPose, skin = floatArrayOf(0.42f, 0.205f, 0.12f), lip = floatArrayOf(0.26f, 0.04f, 0.07f))

/** Olympian: marble, mended with gold. */
object Olympian : CouncilFace("olympian", "Olympian", CritterShaders.OLYMPIAN, OlympianPose)

/** Vanguard: already knows how this turns out. */
object Vanguard : CouncilFace("vanguard", "Vanguard", CritterShaders.VANGUARD, VanguardPose)

/**
 * Compiles every character face's shader (the animals, the robot and the fifteen characters) on the calling thread - meant for a
 * background one ([kotlinx.coroutines.Dispatchers.Default]). Appearance
 * calls it when it opens: its picker draws a still of every face, and
 * compiling all those large shaders on the main thread the first time
 * those stills are drawn cost the frame. Drawing is unchanged; each
 * animal's first draw just finds its shader already built.
 */
fun warmCritterShaders() {
    RedPanda.warm()
    PygmyOwl.warm()
    SeaOtter.warm()
    Monkey.warm()
    Robot.warm()
    Cat.warm()
    Penguin.warm()
    Axolotl.warm()
    Dragon.warm()
    Faces.all.forEach { if (it is CouncilFace) it.warm() }
}
