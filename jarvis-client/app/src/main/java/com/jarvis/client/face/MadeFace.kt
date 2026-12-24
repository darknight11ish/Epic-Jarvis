package com.jarvis.client.face

import android.util.Log
import com.jarvis.client.FaceState

/**
 * "Your character" (the owner, 2026-12-24, "Build it into Atlas"): the one the
 * owner puts together from parts in the Face studio, by typing or in Atlas
 * Live. It is drawn, dressed and moved exactly as the fifteen characters are;
 * what differs is that its drawing changes when its parts do.
 *
 * A NEW SHAPE takes a moment to build, so it is built off the main thread and
 * the last one stays up until it is there. A new colour, size, pattern, stance
 * or move is only a number, and shows on the next frame. Nothing here looks
 * for a change except a frame being drawn: off screen it costs nothing.
 *
 * The parts file has every part, but only the chosen ones are joined, and the
 * PC picks the number of steps so that every mix stays inside what Android
 * will draw (backend/jarvis_face_made.py steps_for).
 */
object Made : CritterFace("made", "Your character", "") {

    /** The parts file, read once by whoever needs it first ([SceneStage.load] says where it is). */
    @Volatile internal var read: (() -> String)? = null
    private val parts by lazy { MadeParts(checkNotNull(read) { "the parts have not been found yet" }()) }

    /** One mix on screen: how it stands, and the drawing it stands in. */
    private class Shape(val mix: MadeMix, val drawing: Drawing) { val pose = MadePose(mix) }

    @Volatile private var shown: Shape? = null
    /** The last few drawings by [MadeMix.key]: going back a step is at once. A null one was refused by the graphics chip. */
    private val built = object : LinkedHashMap<String, Drawing?>(8, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, Drawing?>?) = size > 4
    }
    private val asked = HashSet<String>()
    /** The last mix looked at, and what to draw for it (the first of the ten when it names a part this version lacks). */
    private var heard: MadeMix? = null
    @Volatile private var want: MadeMix? = null

    private fun wanted(): MadeMix {
        val now = ExtrasNow.doc?.made
        want?.let { if (now === heard) return it }
        heard = now
        return (now?.takeIf(parts::knows) ?: want ?: parts.first).also { want = it }
    }

    /** The shape for this frame: the mix as it is now, or the one before it while its drawing is being built. */
    @Synchronized
    private fun current(): Shape {
        val mix = wanted()
        val old = shown
        if (old?.mix === mix) return old
        if (old != null && old.mix.key == mix.key) return Shape(mix, old.drawing).also { shown = it }
        synchronized(built) { if (built.containsKey(mix.key)) return (built[mix.key]?.let { Shape(mix, it) } ?: old ?: first()).also { shown = it } }
        // The very first one is built here, as every other face's is.
        if (old == null) return (build(mix)?.let { Shape(mix, it) } ?: first()).also { shown = it }
        if (synchronized(built) { asked.add(mix.key) }) FaceWork.post("Your character") {
            // (Several changes in a row: only the one still wanted is worth building.)
            if (want?.key == mix.key) build(mix) else synchronized(built) { asked.remove(mix.key) }
        }
        return old
    }

    private fun first(): Shape = Shape(parts.first, synchronized(built) { built[parts.first.key] } ?: Drawing(parts.source(parts.first)))

    private fun build(mix: MadeMix): Drawing? {
        val d = runCatching { Drawing(parts.source(mix)) }.onFailure { Log.w("JarvisFace", "Your character: this mix would not draw; the one before it stays", it) }.getOrNull()
        synchronized(built) { built[mix.key] = d; asked.remove(mix.key) }
        return d
    }

    override fun warm() { runCatching { current() } }

    // (Everything after pose() in one frame goes by the shape that pose() found.)
    private fun shape() = shown ?: current()

    override fun pose(f: FaceFrame) =
        current().pose.pose(f.state, f.prevState, f.hitchPhase, f.t, f.amp, hist = hist(f), opts = opts(f))
    override fun drawing(): Drawing = shape().drawing
    override fun uniformsOf(p: FloatArray, mouth: FloatArray?) = shape().pose.uniforms(p, mouth)
    // (The ends of a scarf or a braid that is part of it hang from the same spring as what is worn.)
    override fun ownUniforms(x: ExtraFrame, u: Map<String, FloatArray>) =
        shape().mix.u + ("uSway" to (x.sway?.at(System.nanoTime() / 1e9, u.getValue("uHeadR1"), u.getValue("uNeck")) ?: FloatArray(3)))
    override fun overlayOf(p: FloatArray, yaw: Float, pitch: Float) = shape().pose.overlay(p, yaw, pitch, 1f)
    override fun headAt(p: FloatArray, x: Float, y: Float, z: Float, yaw: Float, pitch: Float) = shape().pose.point(p, x, y, z, yaw, pitch)
    override fun framing(dp: Float) = shape().mix.framing(dp)
    override fun busyAt(state: FaceState, t: Float) = shape().pose.busy(state, t)
    override fun busyAt(state: FaceState, t: Float, since: Float, opts: CritterPose.Opts) = shape().pose.busy(state, t, since, opts)
    override fun talkingAt(t: Float) = shape().pose.gesturing(t)
    override val trickLens get() = shape().pose.lens
    override val trickTurns get() = shape().mix.moves.size

    override fun wearing(x: ExtraFrame): CritterWear? {
        val mix = shape().mix
        return CritterWear.ready("$id:${mix.key}", x) { w -> CritterWear.item(w, x.item)?.let { parts.wearing(mix, it, CritterWear.main(w)) } }
    }

    /** What it is called, and its small flat figure (the one that curls round Send). */
    val now: MadeMix? get() = ExtrasNow.doc?.made ?: want
}
