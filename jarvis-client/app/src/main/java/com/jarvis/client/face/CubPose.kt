package com.jarvis.client.face

import com.jarvis.client.FaceState
import com.jarvis.client.face.CritterPose.ASLEEP
import com.jarvis.client.face.CritterPose.BOB
import com.jarvis.client.face.CritterPose.BODY_ROLL
import com.jarvis.client.face.CritterPose.BREATH
import com.jarvis.client.face.CritterPose.BROW
import com.jarvis.client.face.CritterPose.EAR_L
import com.jarvis.client.face.CritterPose.EAR_R
import com.jarvis.client.face.CritterPose.EYE_L
import com.jarvis.client.face.CritterPose.EYE_R
import com.jarvis.client.face.CritterPose.HEAD_PITCH
import com.jarvis.client.face.CritterPose.HEAD_ROLL
import com.jarvis.client.face.CritterPose.HEAD_YAW
import com.jarvis.client.face.CritterPose.LEAN
import com.jarvis.client.face.CritterPose.LOOK_X
import com.jarvis.client.face.CritterPose.LOOK_Y
import com.jarvis.client.face.CritterPose.N_LIFE
import com.jarvis.client.face.CritterPose.EAR_TW_L
import com.jarvis.client.face.CritterPose.EAR_TW_R
import com.jarvis.client.face.CritterPose.N_BREATH
import com.jarvis.client.face.CritterPose.ORB_GLOW
import com.jarvis.client.face.CritterPose.ORB_R
import com.jarvis.client.face.CritterPose.ORB_X
import com.jarvis.client.face.CritterPose.ORB_Y
import com.jarvis.client.face.CritterPose.ORB_Z
import com.jarvis.client.face.CritterPose.PAW_LX
import com.jarvis.client.face.CritterPose.PAW_LY
import com.jarvis.client.face.CritterPose.PAW_LZ
import com.jarvis.client.face.CritterPose.PAW_RX
import com.jarvis.client.face.CritterPose.PAW_RY
import com.jarvis.client.face.CritterPose.PAW_RZ
import com.jarvis.client.face.CritterPose.TAIL_2
import com.jarvis.client.face.CritterPose.TAIL_3
import com.jarvis.client.face.CritterPose.TAIL_4
import com.jarvis.client.face.CritterPose.TAIL_5
import com.jarvis.client.face.CritterPose.TAIL_CURL
import com.jarvis.client.face.CritterPose.TAIL_SWING
import com.jarvis.client.face.CritterPose.Look
import com.jarvis.client.face.CritterPose.Opts
import com.jarvis.client.face.CritterPose.above
import com.jarvis.client.face.CritterPose.apply
import com.jarvis.client.face.CritterPose.breathWave
import com.jarvis.client.face.CritterPose.bump
import com.jarvis.client.face.CritterPose.clamp
import com.jarvis.client.face.CritterPose.ease
import com.jarvis.client.face.CritterPose.envAHR
import com.jarvis.client.face.CritterPose.fullTurn
import com.jarvis.client.face.CritterPose.lifeOf
import com.jarvis.client.face.CritterPose.mul
import com.jarvis.client.face.CritterPose.noise
import com.jarvis.client.face.CritterPose.phaseOf
import com.jarvis.client.face.CritterPose.rx
import com.jarvis.client.face.CritterPose.ry
import com.jarvis.client.face.CritterPose.rz
import com.jarvis.client.face.CritterPose.settleAt
import com.jarvis.client.face.CritterPose.tailLife
import com.jarvis.client.face.CritterPose.wave
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.sin

// What a cub's pose has besides the panda's: the whole body turned, tipped and
// carried; its feet; its wings, flippers or gills; and the glow of a trick.
private const val TURN = CritterPose.N
private const val TIP = CritterPose.N + 1
private const val POS_X = CritterPose.N + 2
private const val POS_Y = CritterPose.N + 3
private const val POS_Z = CritterPose.N + 4
private const val FOOT_L = CritterPose.N + 5
private const val FOOT_R = CritterPose.N + 6
private const val FOOT_OUT = CritterPose.N + 7
private const val HANG = CritterPose.N + 8
private const val FAN_L = CritterPose.N + 9
private const val FAN_R = CritterPose.N + 10
private const val GLOW = CritterPose.N + 11
/** How much of "Alive at rest" there is: it also lifts the tail's wave up and down the picture, where it shows, as well as round behind (TAIL_UP). */
private const val LIVE = CritterPose.N + 12
private const val COUNT = CritterPose.N + 13

private const val TAU = CritterPose.TAU_F
private const val SEAT_Y = -0.90f
private const val SLOT = 16f
private const val TAIL_UP = 0.13f

/**
 * The four cubs - the cat, the penguin, the axolotl and the dragon (the
 * owner, 2026-12-22): a line-for-line copy of the desktop's critter-cubs.js,
 * which says what each of them does and the rules they keep.
 * `CritterPoseTest` checks every number here against the desktop's fixture.
 *
 * Each sits on the red panda's skeleton: how it listens, thinks, speaks,
 * waits, sleeps and is stroked is [CritterPose]'s own pose, read at a clock of
 * its own ([off], whole seconds, so no two animals blink together), with the
 * panda's idle happenings switched off ([Opts.plain]). [rest] is how it holds
 * itself in each state and [act] its own seven small things.
 */
abstract class CubPose internal constructor(
    private val off: Float,
    private val kinds: FloatArray,
    /** How long each of its seven small things lasts, in seconds; the last two are its cute moments. */
    val lens: FloatArray,
    private val cam: FloatArray,
    private val flippers: Boolean,
    /** It hangs in water: its own way of being alive at rest, not the sitting one. */
    private val afloat: Boolean = false,
) {
    private val cute = floatArrayOf(lens[5], lens[6])

    internal abstract fun rest(p: FloatArray, state: FaceState, t: Float, m: FloatArray)
    /** Its own part of "Alive at rest": [a] how much, [late] and [b] the breath a moment ago and now, [orbY] where its orb was. */
    internal abstract fun live(p: FloatArray, state: FaceState, t: Float, a: Float, late: Float, b: Float, orbY: Float)
    internal abstract fun act(p: FloatArray, k: Int, x: Float, w: Float, t: Float)

    /** The pose for ONE state; [t] is the cub's own clock (the desktop's inner targets). */
    private fun targets(state: FaceState, t: Float, amp: Float, look: Look, since: Float, o0: Opts): FloatArray {
        val o = o0.norm(t)
        val p = CritterPose.stateTargets(state, t, amp, look, since, o.copy(plain = true, cute = 0f)).copyOf(COUNT)
        rest(p, state, t, floatArrayOf(o.hap, o.head, o.sway, o.play))
        // Alive at rest (CritterPose): what every one of them does, then its own.
        val a = lifeOf(state, o)
        p[LIVE] = a
        if (a > 0f) {
            val b = breathWave(t, 256f, N_BREATH)
            val late = breathWave(t - 0.35f, 256f, N_BREATH)
            val orbY = p[ORB_Y]
            if (!afloat) {
                CritterPose.sitting(p, state, t, o, a, b, late)
                val s = settleAt(t, N_LIFE)
                p[FOOT_L] += a * 0.012f * above(s); p[FOOT_R] += a * 0.012f * above(-s)
            } else {
                p[CritterPose.TWIST] += a * 0.10f * CritterPose.headLook(state, t - 0.45f, o)
            }
            live(p, state, t, a, late, b, orbY)
        }
        // Its own happenings, one a slot, thinned while Atlas is not being used;
        // none in a focus session, while stroked, or over a cute moment.
        if (state == FaceState.IDLE) {
            val w = o.hap * (1f - CritterPose.focusOf(o)) * (1f - CritterPose.focusEndOf(t, o)) * (1f - CritterPose.petOf(o))
            val x = t - o.trickAgo
            // One asked for by hand: whatever was playing gives way to it.
            val asked = o.trick in lens.indices && x >= 0f && x < lens[o.trick]
            val own = if (asked) 1f - CritterPose.cuteQuiet(x, lens[o.trick]) else 1f
            if (asked) act(p, o.trick, x, w, t)
            run {
                val cu = CritterPose.cuteAt(t, since, CritterPose.S_CUTE, cute)
                val kind = cu[0].toInt()
                val cw = if (kind >= 0) CritterPose.cuteOf(o) else 0f
                val ev = CritterPose.happeningV(t, SLOT, 0.5f, 5.5f, CritterPose.S_EVENT, 0.7f, kinds, o.attention)
                if (cw * own > 0f) act(p, 5 + kind, cu[1], cw * own, t)
                val q = own * w * ev[3] * (1f - cw * (if (kind >= 0) CritterPose.cuteQuiet(cu[1], cute[kind]) else 0f))
                val e = ev[0].toInt()
                if (e >= 0 && ev[1] >= 0f && q > 0f && ev[1] < lens[e]) act(p, e, ev[1], q, t)
            }
        }
        return p
    }

    fun pose(
        state: FaceState,
        prevState: FaceState,
        since: Float,
        t: Float,
        amp: Float,
        look: Look = Look(),
        hist: CritterPose.Hist = CritterPose.Hist(),
        opts: Opts = Opts(),
    ): FloatArray = CritterPose.blend(
        ::targets, HALF, state, prevState, since, t + off, amp, look, hist, opts, CritterPose::wakeSleep, ASLEEP,
    )

    /** [CritterPose.stateTargets] for this cub, at the host's clock. */
    fun stateTargets(state: FaceState, t: Float, amp: Float, look: Look, since: Float = 1e9f, o0: Opts = Opts()): FloatArray =
        targets(state, t + off, amp, look, since, o0.norm(t + off))

    /** A point's place once the whole body is turned, tipped and carried (the desktop's carry). */
    private fun turned(p: FloatArray): FloatArray = mul(ry(-p[TURN]), rx(-p[TIP]))
    private fun at(p: FloatArray, w: FloatArray, v: FloatArray): FloatArray {
        val py = SEAT_Y + 0.42f
        val q = apply(w, v[0], v[1] - py, v[2])
        return floatArrayOf(p[POS_X] + q[0], py + p[POS_Y] + q[1], p[POS_Z] + q[2])
    }

    /** Uniform name to value, as the desktop's `uniforms()`; [mouth] as [CritterPose.uniforms]. */
    fun uniforms(p: FloatArray, mouth: FloatArray? = null): Map<String, FloatArray> {
        var q = p
        if (flippers) {
            // A flipper swings from the shoulder, down by the side to straight out and up.
            q = p.copyOf()
            val h = clamp((p[ORB_Y] - 0.135f) / 0.445f, 0f, 1f)
            fun flipper(s: Float, f: Float, i: Int) {
                val a = -1.28f + 1.75f * f
                val x = s * (0.29f + 0.31f * cos(a))
                val y = 0.46f + 0.31f * sin(a)
                val z = -0.07f - 0.06f * max(0f, f)
                q[i] = x + (s * 0.16f - x) * h
                q[i + 1] = y + (p[ORB_Y] - 0.02f - y) * h
                q[i + 2] = z + (p[ORB_Z] + 0.04f - z) * h
            }
            flipper(-1f, p[FAN_L], PAW_LX)
            flipper(1f, p[FAN_R], PAW_RX)
        }
        val out = LinkedHashMap(CritterPose.uniforms(q, mouth))
        val w = turned(p)
        for (n in ROWS) out[n] = out.getValue(n).let { apply(w, it[0], it[1], it[2]) }
        for (n in POINTS) out[n] = at(p, w, out.getValue(n))
        for (n in BALLS) out[n] = out.getValue(n).let { v -> at(p, w, v).let { floatArrayOf(it[0], it[1], it[2], v[3]) } }
        for (i in 1 until 6) {
            val tl = out.getValue(BALLS[i + 1])
            val y = p[LIVE] * TAIL_UP * 0.2f * i * p[SWAYS[i - 1]]
            val up = out.getValue("uBodyR1")
            for (k in 0 until 3) tl[k] += y * up[k]
        }
        out["uFeet"] = floatArrayOf(p[FOOT_L], p[FOOT_R], p[FOOT_OUT], p[HANG])
        out["uFan"] = floatArrayOf(clamp(p[FAN_L], if (flippers) -0.6f else -1f, 1.4f), clamp(p[FAN_R], if (flippers) -0.6f else -1f, 1.4f), clamp(p[GLOW], 0f, 2f), 0f)
        return out
    }

    /** Where its sleeping Zs rise from - see [CritterPose.overlay]. */
    fun overlay(p: FloatArray, yaw: Float = 0f, pitch: Float = 0f, zoom: Float = 1f): FloatArray =
        point(p, 0.3f, 0.92f, 0f, yaw, pitch, zoom)

    /** Where a point of its head is on screen (head units), as [overlay]'s x and y. */
    fun point(p: FloatArray, x: Float, y: Float, z: Float, yaw: Float, pitch: Float, zoom: Float = 1f): FloatArray {
        val bm = mul(ry(-p[CritterPose.TWIST]), mul(rz(-p[BODY_ROLL]), rx(-p[LEAN])))
        val h = CritterPose.onHead(p, x, y, z)
        val v = apply(bm, h[0], h[1], h[2])
        val w = at(p, turned(p), floatArrayOf(v[0], SEAT_Y + p[BOB] + v[1], v[2]))
        return CritterPose.overlayAt(p[ASLEEP], w, cam, yaw, pitch, zoom)
    }

    /** Whether something of its own is playing, for the frame pacer - the desktop's busy(). */
    fun busy(state: FaceState, t: Float, since: Float? = null, opts: Opts? = null): Boolean {
        if (state != FaceState.IDLE) return false
        val u = t + off
        if (opts != null && opts.trick in lens.indices && opts.trickAgo >= 0f && opts.trickAgo < lens[opts.trick]) return true
        return CritterPose.playingV(
            CritterPose.happeningV(u, SLOT, 0.5f, 5.5f, CritterPose.S_EVENT, 0.7f, kinds, opts?.norm(u)?.attention ?: 1f),
        ) || CritterPose.cuteBusy(u, since, opts, CritterPose.S_CUTE, cute)
    }

    fun gesturing(t: Float): Boolean = CritterPose.gesturing(t + off)

    internal companion object {
        /** The panda's, and its own: the wings, the feet and the drift swing a little past. */
        internal val HALF: CritterPose.HalfLives = CritterPose.HalfLives(
            CritterPose.HALF.hl.copyOf(COUNT).also { a -> for (i in CritterPose.N until COUNT) a[i] = CritterPose.HL_BODY; for (i in SWINGS) a[i] = 0.2f },
            CritterPose.HALF.bouncy.copyOf(COUNT).also { a -> for (i in SWINGS) a[i] = true },
        ).also { it.lid = CritterPose.LID; it.chat = CritterPose.HALF.chat }
        private val SWINGS get() = intArrayOf(FAN_L, FAN_R, FOOT_L, FOOT_R, HANG)
        private val ROWS = arrayOf("uBodyR0", "uBodyR1", "uBodyR2", "uHeadR0", "uHeadR1", "uHeadR2")
        private val POINTS = arrayOf("uBodyPos", "uNeck", "uShL", "uShR", "uPawL", "uPawR")
        private val SWAYS = intArrayOf(TAIL_SWING, TAIL_2, TAIL_3, TAIL_4, TAIL_5)
        private val BALLS = arrayOf("uOrb", "uTail0", "uTail1", "uTail2", "uTail3", "uTail4", "uTail5")
    }
}

/** The cat - the desktop's CAT. */
object CatPose : CubPose(
    off = 640f, kinds = floatArrayOf(18f, 22f, 22f, 20f, 18f), lens = floatArrayOf(5.2f, 5.0f, 4.6f, 3.2f, 3.4f, 4.8f, 8.0f),
    cam = floatArrayOf(0f, -0.08f, 0f, 3.35f, 0f), flippers = false,
) {
    override fun rest(p: FloatArray, state: FaceState, t: Float, m: FloatArray) {
        val sw = m[2]
        if (state == FaceState.THINKING) {
        // The orb drifts in a small circle, out of reach, and it watches; the
        // tail keeps time like a clock.
        val a = phaseOf(t, 256f)
        p[ORB_X] += 0.10f * sw * cos(a); p[ORB_Y] += 0.05f * sw * sin(a)
        p[LOOK_X] = 0.7f * sw * cos(a); p[LOOK_Y] = -0.45f + 0.3f * sw * sin(a)
        p[PAW_LY] -= 0.10f; p[PAW_RY] -= 0.10f; p[PAW_LZ] += 0.04f; p[PAW_RZ] += 0.04f
        p[TAIL_CURL] = 0.25f
        val s = sw * 0.55f; fun w(d: Float) = s * wave(t - d, 512f, 0f)
        p[TAIL_SWING] = w(0f); p[TAIL_2] = w(0.12f); p[TAIL_3] = w(0.24f); p[TAIL_4] = w(0.36f); p[TAIL_5] = w(0.48f)
        } else if (state == FaceState.LISTENING) {
        p[TAIL_CURL] = 0.35f; p[TAIL_5] += 0.35f * m[3]
        }
    }

    override fun live(p: FloatArray, state: FaceState, t: Float, a: Float, late: Float, b: Float, orbY: Float) {
        // Alive at rest: the tail never quite settles, its tip curling and
        // uncurling, and an ear turns now and then to something you cannot hear.
        tailLife(p, t, 1.1f * a)
        p[TAIL_CURL] -= a * (0.14f + 0.12f * noise(t, N_LIFE + 7, 8f)); p[TAIL_5] += a * 0.55f * noise(t, N_LIFE + 8, 2f)
        p[EAR_TW_L] += a * 0.34f * above(noise(t, N_LIFE + 9, 2f)); p[EAR_TW_R] -= a * 0.34f * above(noise(t, N_LIFE + 10, 2f))
        p[HEAD_ROLL] += a * 0.030f * noise(t, N_LIFE + 11, 8f)
    }

    override fun act(p: FloatArray, k: Int, x: Float, w: Float, t: Float) {
        if (k == 0) {
        // Washes: three small licks at a lifted paw, then over the ear, twice.
        val e = w * envAHR(x, 0.6f, 3.6f, 0.8f); val rub = w * envAHR(x - 1.9f, 0.4f, 2.0f, 0.5f); val s = sin(TAU * 1.15f * (x - 1.9f))
        p[PAW_RX] += (0.10f - p[PAW_RX]) * e + rub * (0.30f + 0.05f * s); p[PAW_RY] += (0.72f - p[PAW_RY]) * e + rub * (0.32f + 0.14f * s)
        p[PAW_RZ] += (-0.62f - p[PAW_RZ]) * e + rub * 0.12f
        p[HEAD_PITCH] -= e * (0.12f + 0.05f * (1f - rub) * sin(TAU * 1.8f * x)); p[HEAD_ROLL] += rub * (0.20f + 0.05f * s)
        p[EAR_R] -= rub * (0.7f + 0.5f * s); p[EYE_L] *= 1f - 0.75f * e; p[EYE_R] *= 1f - 0.85f * e
        } else if (k == 1) {
        // Kneads: one paw and then the other, pressing down and forward.
        val e = w * envAHR(x, 0.6f, 3.4f, 0.9f); val s = sin(TAU * 0.95f * x)
        p[ORB_Y] += 0.16f * e; p[ORB_Z] -= 0.02f * e
        p[PAW_LY] += e * (-0.13f + 0.10f * s); p[PAW_RY] += e * (-0.13f - 0.10f * s); p[PAW_LZ] -= e * (0.10f + 0.06f * s)
        p[PAW_RZ] -= e * (0.10f - 0.06f * s)
        p[BODY_ROLL] += 0.035f * e * s; p[HEAD_ROLL] -= 0.05f * e * s; p[HEAD_PITCH] -= 0.05f * e
        p[EYE_L] *= 1f - 0.7f * e; p[EYE_R] *= 1f - 0.7f * e; p[EAR_L] -= 0.15f * e; p[EAR_R] -= 0.15f * e
        } else if (k == 2) {
        // Bats its orb: it swings like a toy on a string, tapped back each way.
        val e = w * envAHR(x, 0.4f, 3.2f, 0.9f); val s = sin(TAU * 0.75f * x); val hit = max(0f, s); val hitL = max(0f, -s)
        p[ORB_X] += 0.20f * e * s; p[ORB_Y] += e * (0.20f + 0.10f * s * s); p[ORB_Z] -= 0.10f * e
        p[PAW_RX] += 0.10f * e * hit; p[PAW_RY] += e * (0.05f + 0.26f * hit); p[PAW_RZ] -= 0.12f * e * hit
        p[PAW_LX] -= 0.10f * e * hitL; p[PAW_LY] += e * (0.05f + 0.26f * hitL); p[PAW_LZ] -= 0.12f * e * hitL
        p[LOOK_X] += (0.8f * s - p[LOOK_X]) * e; p[LOOK_Y] += (-0.3f - p[LOOK_Y]) * e; p[HEAD_YAW] += 0.16f * e * s; p[HEAD_ROLL] += 0.08f * e * s
        p[BROW] += 0.2f * e
        } else if (k == 3) {
        // The tail comes up and its tip curls over: a question mark.
        val e = w * envAHR(x, 0.8f, 1.3f, 0.9f)
        p[TAIL_CURL] -= 0.75f * e; p[TAIL_4] -= 0.5f * e; p[TAIL_5] -= 1.5f * e; p[HEAD_ROLL] += 0.16f * e; p[BROW] += 0.25f * e; p[EAR_L] += 0.4f * e
        } else if (k == 4) {
        // A slow blink, straight at you: how a cat says it is content.
        val e = w * envAHR(x, 0.5f, 1.9f, 0.8f); val b = envAHR(x - 0.5f, 0.7f, 0.5f, 0.8f)
        p[LOOK_X] -= p[LOOK_X] * e; p[LOOK_Y] -= p[LOOK_Y] * e; p[HEAD_YAW] -= p[HEAD_YAW] * e; p[HEAD_PITCH] += 0.04f * e
        p[EYE_L] *= 1f - 0.97f * w * b; p[EYE_R] *= 1f - 0.97f * w * b
        } else if (k == 5) {
        // Crouches, wiggles, and pounces on its orb, which hops away and back.
        val c = w * envAHR(x, 0.7f, 1.2f, 0.25f); val hop = w * bump((x - 2.0f) / 0.75f); val land = w * envAHR(x - 2.55f, 0.12f, 0.7f, 0.9f)
        p[LEAN] += 0.26f * c + 0.12f * land; p[POS_Y] -= 0.05f * c + 0.03f * land; p[HEAD_PITCH] += 0.18f * c; p[EAR_L] += 0.7f * c
        p[EAR_R] += 0.7f * c; p[EYE_L] += 0.14f * c; p[EYE_R] += 0.14f * c
        p[BODY_ROLL] += 0.075f * w * envAHR(x - 0.8f, 0.3f, 0.7f, 0.2f) * sin(TAU * 2.4f * x); p[TAIL_CURL] -= 0.5f * c
        p[ORB_Y] += 0.05f * c + 0.36f * w * bump((x - 2.1f) / 1.1f); p[ORB_Z] -= 0.10f * (c + land)
        p[POS_Y] += 0.20f * hop; p[POS_Z] -= 0.10f * hop; p[TIP] += 0.16f * hop; p[FOOT_L] += 0.05f * hop; p[FOOT_R] += 0.05f * hop
        p[PAW_LY] += 0.30f * hop; p[PAW_RY] += 0.30f * hop; p[PAW_LX] -= 0.12f * hop; p[PAW_RX] += 0.12f * hop; p[PAW_LZ] -= 0.14f * hop
        p[PAW_RZ] -= 0.14f * hop
        p[LOOK_X] -= p[LOOK_X] * c; p[LOOK_Y] += (-0.6f - p[LOOK_Y]) * c + 0.9f * w * bump((x - 2.1f) / 1.1f)
        } else {
        // The loaf: paws tucked, everything in, the orb warm underneath.
        val e = w * envAHR(x, 1.4f, 4.9f, 1.6f)
        p[POS_Y] -= 0.05f * e; p[PAW_LX] += 0.02f * e; p[PAW_RX] -= 0.02f * e; p[PAW_LY] -= 0.17f * e; p[PAW_RY] -= 0.17f * e; p[PAW_LZ] += 0.18f * e
        p[PAW_RZ] += 0.18f * e
        p[ORB_Y] += 0.14f * e; p[ORB_Z] -= 0.10f * e; p[FOOT_OUT] -= 0.05f * e; p[FOOT_L] -= 0.02f * e; p[FOOT_R] -= 0.02f * e
        p[TAIL_CURL] += (1f - p[TAIL_CURL]) * e; p[HEAD_PITCH] -= 0.10f * e; p[BREATH] += 0.015f * e; p[EYE_L] *= 1f - 0.72f * e
        p[EYE_R] *= 1f - 0.72f * e; p[EAR_L] -= 0.2f * e; p[EAR_R] -= 0.2f * e
        }
    }
}

/** The penguin - the desktop's PENGUIN. */
object PenguinPose : CubPose(
    off = 1411f, kinds = floatArrayOf(26f, 18f, 16f, 22f, 18f), lens = floatArrayOf(4.6f, 3.2f, 2.6f, 4.4f, 3.4f, 5.2f, 7.0f),
    cam = floatArrayOf(0f, -0.10f, 0f, 3.35f, 0f), flippers = true,
) {
    override fun rest(p: FloatArray, state: FaceState, t: Float, m: FloatArray) {
        // Its orb is its egg, on its feet - lifted between its flippers to think.
        val up = if (state == FaceState.THINKING) 1f else if (state == FaceState.APPROVAL) 0.45f else 0f; val sw = m[2]
        p[ORB_X] = 0f; p[ORB_Y] = 0.135f + (p[ORB_Y] - 0.135f) * up; p[ORB_Z] = -0.47f - 0.10f * up; p[ORB_R] = max(p[ORB_R], 0.105f)
        val f = when (state) { FaceState.IDLE -> 0.06f; FaceState.LISTENING -> 0.30f; FaceState.THINKING -> 0f; FaceState.SPEAKING -> 0.18f; FaceState.APPROVAL -> 0.10f; FaceState.STANDBY -> 0f; FaceState.ERROR -> 0.02f; FaceState.BANKED -> 0f }
        p[FAN_L] = f + sw * 0.03f * wave(t, 205f, 0f); p[FAN_R] = f + sw * 0.03f * wave(t, 205f, 1.2f)
        if (state == FaceState.THINKING) {
        val r = sw * wave(t, 256f, 0f) // heel to toe
        p[LEAN] += 0.05f * r; p[FOOT_L] += 0.012f * (1f - r); p[FOOT_R] += 0.012f * (1f - r); p[BODY_ROLL] += 0.02f * sw * wave(t, 128f, 0f)
        } else if (state == FaceState.SPEAKING) {
        p[FAN_R] += 2.0f * (p[PAW_RY] - 0.30f) // the panda's lifted paw, as a flipper
        }
    }

    override fun live(p: FloatArray, state: FaceState, t: Float, a: Float, late: Float, b: Float, orbY: Float) {
        // Alive at rest: it never stands quite still - it rocks from foot to foot,
        // a flipper easing out on the high side for balance.
        fun r(d: Float) = breathWave(t - d, 118f, N_LIFE + 7)
        p[ORB_Y] = orbY + a * 0.006f * late  // (its egg stays on its feet)
        p[BODY_ROLL] += a * 0.030f * r(0f); p[HEAD_ROLL] -= a * 0.030f * r(0.45f)
        p[FOOT_L] += a * 0.022f * above(r(0f)); p[FOOT_R] += a * 0.022f * above(-r(0f))
        p[FAN_L] += a * (0.07f * late + 0.16f * above(r(0.3f)) + 0.05f * noise(t, N_LIFE + 8, 4f)); p[FAN_R] += a * (0.07f * late + 0.16f * above(-r(0.3f)) + 0.05f * noise(t, N_LIFE + 9, 4f))
        tailLife(p, t, 0.7f * a)
    }

    override fun act(p: FloatArray, k: Int, x: Float, w: Float, t: Float) {
        fun S(f: Float) = sin(TAU * f * x)
        if (k == 0) {
        // Waddles a few steps out and back, rocking from foot to foot.
        val e = w * envAHR(x, 0.5f, 3.2f, 0.7f); val s = S(1.5f)
        p[BODY_ROLL] += 0.13f * e * s; p[HEAD_ROLL] -= 0.10f * e * s; p[FOOT_L] += 0.09f * e * max(0f, s); p[FOOT_R] += 0.09f * e * max(0f, -s)
        p[POS_X] += 0.17f * w * sin(TAU * clamp((x - 0.3f) / 4.0f, 0f, 1f))
        p[TURN] += 0.22f * w * cos(TAU * clamp((x - 0.3f) / 4.0f, 0f, 1f)) * envAHR(x, 0.6f, 3.0f, 0.8f)
        p[FAN_L] += 0.30f * e; p[FAN_R] += 0.30f * e; p[ORB_Y] += 0.02f * e * abs(s)
        } else if (k == 1) {
        // Flaps hard, and gets about as far off the ground as you would expect.
        val e = w * envAHR(x, 0.3f, 1.5f, 0.6f); val f = 0.5f + 0.5f * S(4.2f)
        val h = w * bump((x - 1.0f) / 0.55f) + 0.7f * w * bump((x - 1.65f) / 0.5f)
        p[FAN_L] += e * (0.30f + 0.65f * f); p[FAN_R] += e * (0.30f + 0.65f * f); p[POS_Y] += 0.14f * h; p[FOOT_L] += -0.03f * h
        p[FOOT_R] += -0.03f * h
        p[BREATH] -= 0.02f * h; p[HEAD_PITCH] += 0.14f * e; p[BROW] += 0.3f * e; p[ORB_Y] -= 0.10f * h
        } else if (k == 2) {
        // Shakes itself dry: a quick turn-and-turn that runs down from the head.
        val e = w * envAHR(x, 0.25f, 1.1f, 0.7f); val s = S(4.5f); val s2 = sin(TAU * 4.5f * (x - 0.07f))
        p[HEAD_ROLL] += 0.16f * e * s; p[HEAD_YAW] += 0.12f * e * s; p[TURN] += 0.10f * e * s2; p[FAN_L] += e * (0.34f + 0.12f * s2)
        p[FAN_R] += e * (0.34f - 0.12f * s2)
        p[EYE_L] *= 1f - 0.85f * e; p[EYE_R] *= 1f - 0.85f * e
        } else if (k == 3) {
        // Looks down and rocks its egg, side to side.
        val e = w * envAHR(x, 0.8f, 2.5f, 0.9f); val s = S(0.55f)
        p[HEAD_PITCH] -= 0.26f * e; p[LOOK_X] += (0.4f * s - p[LOOK_X]) * e; p[LOOK_Y] += (-0.9f - p[LOOK_Y]) * e; p[ORB_X] += 0.07f * e * s
        p[BODY_ROLL] += 0.05f * e * s
        p[FAN_L] += 0.16f * e; p[FAN_R] += 0.16f * e; p[LEAN] += 0.05f * e; p[EYE_L] *= 1f - 0.35f * e; p[EYE_R] *= 1f - 0.35f * e
        p[GLOW] += 0.4f * e
        } else if (k == 4) {
        // A small proud bow, chest out first.
        val u = w * bump(x / 1.0f); val d = w * envAHR(x - 0.9f, 0.5f, 0.6f, 0.9f)
        p[HEAD_PITCH] += 0.16f * u - 0.10f * d; p[BREATH] += 0.03f * u; p[LEAN] += 0.30f * d - 0.05f * u; p[FAN_L] += 0.5f * d; p[FAN_R] += 0.5f * d
        p[EYE_L] *= 1f - 0.8f * d; p[EYE_R] *= 1f - 0.8f * d
        } else if (k == 5) {
        // Flops onto its belly, slides round in a circle, and pops back up.
        val d = w * envAHR(x, 0.7f, 3.1f, 0.8f)
        p[TIP] += 1.18f * d; p[HEAD_PITCH] += 0.80f * d; p[POS_Y] += -0.10f * d + 0.16f * w * bump(x / 0.7f) + 0.12f * w * bump((x - 3.9f) / 0.8f)
        p[TURN] += fullTurn(x, 0.7f, 3.0f, 5.2f, w); p[POS_Z] += 0.30f * d
        p[FAN_L] += d * (0.55f + 0.10f * S(1.3f)); p[FAN_R] += d * (0.55f - 0.10f * S(1.3f)); p[FOOT_L] += 0.05f * d * S(1.6f)
        p[FOOT_R] -= 0.05f * d * S(1.6f)
        p[BROW] += 0.4f * d; p[LOOK_X] -= p[LOOK_X] * d; p[LOOK_Y] += (0.3f - p[LOOK_Y]) * d; p[ORB_Y] += (0.62f - p[ORB_Y]) * d
        p[ORB_Z] -= 0.17f * d
        } else {
        // A slow turn on the spot, flippers out, showing off.
        val e = w * envAHR(x, 0.8f, 4.8f, 1.2f); val s = S(1.6f)
        p[TURN] += fullTurn(x, 0.8f, 5.0f, 7.0f, w); p[BODY_ROLL] += 0.07f * e * s; p[FOOT_L] += 0.06f * e * max(0f, s)
        p[FOOT_R] += 0.06f * e * max(0f, -s); p[FAN_L] += 0.45f * e; p[FAN_R] += 0.45f * e; p[HEAD_PITCH] += 0.10f * e
        }
    }
}

/** The axolotl - the desktop's AXOLOTL. */
object AxolotlPose : CubPose(
    off = 2203f, kinds = floatArrayOf(26f, 18f, 20f, 20f, 16f), lens = floatArrayOf(3.2f, 3.6f, 4.0f, 4.6f, 3.8f, 4.2f, 6.4f),
    cam = floatArrayOf(0f, -0.10f, 0f, 3.35f, 0f), flippers = false, afloat = true,
) {
    override fun rest(p: FloatArray, state: FaceState, t: Float, m: FloatArray) {
        // It hangs in water: a slow rise and fall, a slow drift, feet trailing.
        // Waiting on you, or something wrong: all but still.
        val sw = m[2] * (if (state == FaceState.APPROVAL || state == FaceState.ERROR) 0.35f else 1f)
        val a = if (state == FaceState.STANDBY) 0.5f else 1f
        p[POS_Y] += (if (state == FaceState.STANDBY) 0.02f else 0.10f) + 0.035f * a * sw * wave(t, 171f, 0f)
        p[POS_X] += 0.022f * a * sw * wave(t, 98f, 1.0f)
        p[BODY_ROLL] += 0.035f * a * sw * wave(t, 128f, 0.5f); p[TIP] += 0.05f + 0.03f * a * sw * wave(t, 171f, 1.3f)
        p[HANG] += 0.055f + 0.02f * sw * wave(t, 171f, 2.0f); p[FOOT_L] += 0.018f * sw * wave(t, 256f, 0f)
        p[FOOT_R] += 0.018f * sw * wave(t, 256f, 2.6f)
        p[PAW_LX] -= 0.05f; p[PAW_RX] += 0.05f
        // The gills sway always, and open with its attention.
        val g = when (state) { FaceState.IDLE -> 0.25f; FaceState.LISTENING -> 1.0f; FaceState.THINKING -> 0.35f; FaceState.SPEAKING -> 0.5f; FaceState.APPROVAL -> 0.85f; FaceState.STANDBY -> -0.35f; FaceState.ERROR -> -0.2f; FaceState.BANKED -> -0.15f }
        p[EAR_L] = g + 0.16f * sw * wave(t, 299f, 0f); p[EAR_R] = g + 0.16f * sw * wave(t, 299f, 0.9f)
        fun s(d: Float) = sw * (0.5f * wave(t - d, 230f, 0f)) // the finned tail never stops
        p[TAIL_SWING] += s(0f); p[TAIL_2] += s(0.2f); p[TAIL_3] += s(0.4f); p[TAIL_4] += s(0.6f); p[TAIL_5] += s(0.8f)
        p[TAIL_CURL] = 0.10f + 0.05f * sw * wave(t, 87f, 0f)
        if (state == FaceState.LISTENING) p[GLOW] += 0.5f; else if (state == FaceState.THINKING) p[GLOW] += 0.35f + 0.25f * sw * wave(t, 424f, 0f)
    }

    override fun live(p: FloatArray, state: FaceState, t: Float, a: Float, late: Float, b: Float, orbY: Float) {
        // Alive at rest: hung in water, nothing about it moves as one piece. The
        // swell lifts the body; the arms and feet are dragged after it; it drifts,
        // banks into the drift and turns a little with it; the gills ripple one
        // behind another (uFan, axolotl.sksl's gills()) and a wave runs all the
        // way down the tail.
        fun up(d: Float) = wave(t - d, 171f, 0f) * (1f + 0.25f * noise(t - d, N_LIFE, 16f))
        fun drag(d: Float) = 0.75f * (up(d + 0.9f) - up(d))
        fun x(d: Float) = settleAt(t - d, N_LIFE + 1)
        val z = settleAt(t, N_LIFE + 2)
        val bz = N_LIFE + 3
        p[POS_Y] += a * 0.024f * up(0f); p[POS_X] += a * 0.040f * x(0f); p[POS_Z] += a * 0.050f * z
        p[BODY_ROLL] += a * (0.055f * x(0.5f) + 0.020f * z); p[TURN] += a * (0.15f * x(0.8f) + 0.12f * noise(t, N_LIFE + 4, 8f)); p[TIP] += a * 0.045f * up(0.8f)
        p[HEAD_ROLL] -= a * 0.050f * x(1.0f); p[HEAD_YAW] -= a * 0.05f * x(0.4f); p[HEAD_PITCH] += a * (0.040f * up(0.5f) + 0.012f * late); p[BREATH] += a * 0.012f * b
        fun arm(d: Float, n: Int) = 0.062f * drag(d) + 0.036f * noise(t, n, 4f)
        p[PAW_LY] += a * (0.075f + arm(0.15f, bz + 2)); p[PAW_RY] += a * (0.075f + arm(0.40f, bz + 3))
        p[PAW_LX] -= a * (0.080f + 0.050f * drag(0.35f) + 0.030f * noise(t, bz + 4, 4f)); p[PAW_RX] += a * (0.080f + 0.050f * drag(0.60f) + 0.030f * noise(t, bz + 5, 4f))
        p[PAW_LZ] += a * 0.035f * noise(t, bz + 6, 4f); p[PAW_RZ] += a * 0.035f * noise(t, bz + 7, 4f)
        p[FOOT_L] += a * (0.034f * drag(0.3f) + 0.032f * breathWave(t, 190f, bz + 8)); p[FOOT_R] += a * (0.034f * drag(0.5f) - 0.032f * breathWave(t - 0.4f, 190f, bz + 8)); p[FOOT_OUT] += a * 0.014f * (1f + drag(0.4f))
        p[ORB_Y] += a * 0.016f * up(0.7f); p[ORB_X] -= a * 0.016f * x(0.6f)
        fun g(d: Float) = breathWave(t - d, 205f, bz + 10)
        p[EAR_L] += a * (0.26f * g(0f) + 0.30f * drag(0.3f)); p[EAR_R] += a * (0.26f * g(0.5f) + 0.30f * drag(0.45f))
        p[EAR_TW_L] += a * 0.16f * g(0.9f); p[EAR_TW_R] -= a * 0.16f * g(1.3f)
        p[FAN_L] += a * g(0.3f); p[FAN_R] += a * g(1.5f)
        fun w(d: Float) = a * (0.42f * breathWave(t - d, 180f, bz + 11) - 0.12f * x(0.6f + d))
        p[TAIL_SWING] += w(0f); p[TAIL_2] += w(0.45f); p[TAIL_3] += w(0.9f); p[TAIL_4] += w(1.35f); p[TAIL_5] += w(1.8f)
        p[TAIL_CURL] += a * 0.09f * (1f + noise(t, bz + 13, 4f))
    }

    override fun act(p: FloatArray, k: Int, x: Float, w: Float, t: Float) {
        fun S(f: Float, d: Float = 0f) = sin(TAU * f * (x - d))
        if (k == 0) {
        // The gills flare and ripple, lit from inside.
        val e = w * envAHR(x, 0.5f, 1.7f, 0.9f)
        p[EAR_L] += e * (0.6f + 0.35f * S(2.2f)); p[EAR_R] += e * (0.6f + 0.35f * S(2.2f, 0.12f)); p[GLOW] += 1.1f * e; p[HEAD_PITCH] += 0.08f * e
        p[BROW] += 0.3f * e
        } else if (k == 1) {
        val e = w * envAHR(x, 0.5f, 2.1f, 0.9f); val s = S(1.4f)
        p[PAW_RX] += e * (0.17f + 0.07f * s); p[PAW_RY] += 0.36f * e; p[PAW_RZ] += 0.08f * e; p[HEAD_ROLL] -= 0.16f * e; p[BODY_ROLL] -= 0.06f * e
        p[LOOK_X] -= p[LOOK_X] * e; p[LOOK_Y] -= p[LOOK_Y] * e; p[FOOT_R] += 0.05f * e
        } else if (k == 2) {
        // A wriggle that starts at the head and runs out through the tail.
        val e = w * envAHR(x, 0.5f, 2.5f, 0.9f)
        p[HEAD_ROLL] += 0.20f * e * S(1.3f); p[BODY_ROLL] -= 0.16f * e * S(1.3f, 0.1f); p[POS_X] += 0.05f * e * S(1.3f, 0.05f)
        p[TAIL_SWING] += 1.0f * e * S(1.3f, 0.2f); p[TAIL_2] += 1.1f * e * S(1.3f, 0.28f); p[TAIL_3] += 1.2f * e * S(1.3f, 0.36f)
        p[TAIL_4] += 1.3f * e * S(1.3f, 0.44f); p[TAIL_5] += 1.4f * e * S(1.3f, 0.52f)
        p[EAR_L] += 0.3f * e * S(1.3f, 0.1f); p[EAR_R] -= 0.3f * e * S(1.3f, 0.1f); p[FOOT_L] += 0.05f * e * S(1.3f); p[FOOT_R] -= 0.05f * e * S(1.3f)
        } else if (k == 3) {
        // Its orb swells between its hands like a bubble, wobbles, and settles.
        val e = w * envAHR(x, 1.7f, 1.2f, 0.9f); val j = e * 0.05f * S(2.4f)
        p[ORB_R] *= 1f + 1.15f * e + j; p[ORB_Y] += 0.12f * e; p[ORB_Z] -= 0.16f * e; p[ORB_GLOW] -= 0.15f * e
        p[PAW_LX] -= 0.13f * e; p[PAW_RX] += 0.13f * e; p[PAW_LY] += 0.12f * e; p[PAW_RY] += 0.12f * e; p[PAW_LZ] -= 0.12f * e; p[PAW_RZ] -= 0.12f * e
        p[LOOK_X] -= p[LOOK_X] * e; p[LOOK_Y] += (-0.7f - p[LOOK_Y]) * e; p[HEAD_PITCH] += 0.05f * e; p[EYE_L] += 0.18f * e; p[EYE_R] += 0.18f * e
        p[BROW] += 0.4f * e
        } else if (k == 4) {
        // Sinks almost out of sight, and floats back up to see if you noticed.
        val e = w * envAHR(x, 0.9f, 0.9f, 1.3f)
        p[POS_Y] -= 0.62f * e; p[EYE_L] += 0.1f * e; p[EYE_R] += 0.1f * e; p[LOOK_Y] += 0.6f * e; p[HEAD_PITCH] += 0.10f * e; p[PAW_LY] += 0.18f * e
        p[PAW_RY] += 0.18f * e
        } else if (k == 5) {
        // Loops the loop, tail last.
        val e = w * envAHR(x, 0.5f, 2.6f, 0.9f)
        p[TIP] += fullTurn(x, 0.6f, 2.5f, 4.2f, w); p[POS_Z] += 0.55f * e
        p[POS_Y] += 0.10f * w * bump((x - 0.6f) / 2.6f) - 0.05f * w * bump(x / 0.7f); p[PAW_LY] += 0.12f * e; p[PAW_RY] += 0.12f * e
        p[PAW_LX] -= 0.08f * e; p[PAW_RX] += 0.08f * e
        p[EAR_L] -= 0.7f * e; p[EAR_R] -= 0.7f * e; p[HANG] += 0.05f * e; p[BROW] += 0.3f * e
        } else {
        // A lap of its space: off to one side, round behind, and home.
        val u = ease((x - 0.3f) / 5.6f); val a = TAU * u; val e = w * envAHR(x, 0.6f, 4.8f, 0.9f)
        p[POS_X] += 0.40f * w * sin(a); p[POS_Z] += 0.75f * w * (1f - cos(a)) * 0.5f; p[POS_Y] += 0.10f * w * sin(2f * a) + 0.05f * e
        p[TURN] -= 0.85f * w * cos(a) * e; p[TIP] += 0.45f * e; p[HEAD_PITCH] += 0.35f * e; p[BODY_ROLL] -= 0.14f * e * sin(a + 0.6f)
        fun s(d: Float) = 0.9f * e * S(1.2f, d)
        p[TAIL_SWING] += s(0f); p[TAIL_2] += s(0.1f); p[TAIL_3] += s(0.2f); p[TAIL_4] += s(0.3f)
        p[TAIL_5] += s(0.4f); p[FOOT_L] += 0.06f * e * S(1.2f); p[FOOT_R] -= 0.06f * e * S(1.2f); p[EAR_L] -= 0.4f * e; p[EAR_R] -= 0.4f * e
        }
    }
}

/** The dragon - the desktop's DRAGON. */
object DragonPose : CubPose(
    off = 3001f, kinds = floatArrayOf(20f, 24f, 20f, 14f, 22f), lens = floatArrayOf(3.8f, 3.6f, 5.0f, 3.0f, 2.2f, 5.4f, 4.6f),
    cam = floatArrayOf(0f, -0.06f, 0f, 3.35f, 0f), flippers = false,
) {
    override fun rest(p: FloatArray, state: FaceState, t: Float, m: FloatArray) {
        val sw = m[2]
        val f = when (state) { FaceState.IDLE -> 0.10f; FaceState.LISTENING -> 0.45f; FaceState.THINKING -> 0.18f; FaceState.SPEAKING -> 0.30f; FaceState.APPROVAL -> 0.38f; FaceState.STANDBY -> -0.05f; FaceState.ERROR -> 0.02f; FaceState.BANKED -> 0f }
        p[FAN_L] = f + 0.035f * sw * wave(t, 256f, 0f); p[FAN_R] = f + 0.035f * sw * wave(t, 256f, 0.4f); p[TAIL_CURL] -= 0.1f
        if (state == FaceState.THINKING) {
        // It warms the orb with its breath: a slow glow at its nose, and the
        // orb answers a moment later.
        val b = 0.5f + 0.5f * wave(t, 205f, 0f); val b2 = 0.5f + 0.5f * wave(t - 0.5f, 205f, 0f)
        p[GLOW] += 0.9f * sw * b * b; p[ORB_GLOW] += 0.25f * sw * b2 * b2; p[ORB_Y] -= 0.05f; p[ORB_Z] -= 0.03f
        }
    }

    override fun live(p: FloatArray, state: FaceState, t: Float, a: Float, late: Float, b: Float, orbY: Float) {
        // Alive at rest: its wings breathe - opening on the breath, one a little
        // after the other, and easing out on the high side - and its tail is slow
        // and heavy.
        val s = settleAt(t - 0.3f, N_LIFE)
        p[FAN_L] += a * (0.06f + 0.11f * late + 0.10f * above(s) + 0.05f * noise(t, N_LIFE + 7, 4f)); p[FAN_R] += a * (0.06f + 0.11f * breathWave(t - 0.5f, 256f, N_BREATH) + 0.10f * above(-s) + 0.05f * noise(t, N_LIFE + 8, 4f))
        tailLife(p, t, 1.2f * a); p[TAIL_CURL] -= a * (0.08f + 0.07f * noise(t, N_LIFE + 9, 8f))
    }

    override fun act(p: FloatArray, k: Int, x: Float, w: Float, t: Float) {
        fun S(f: Float) = sin(TAU * f * x)
        if (k == 0) {
        val e = w * envAHR(x, 0.9f, 1.2f, 1.1f)
        p[FAN_L] += 0.95f * e + 0.05f * e * S(3f); p[FAN_R] += 0.95f * e + 0.05f * e * S(3f); p[LEAN] -= 0.08f * e; p[HEAD_PITCH] += 0.14f * e
        p[EYE_L] *= 1f - 0.6f * e; p[EYE_R] *= 1f - 0.6f * e; p[BREATH] += 0.03f * e; p[EAR_L] -= 0.3f * e; p[EAR_R] -= 0.3f * e
        } else if (k == 1) {
        // A breath in, chin up, and out through the nose: a ring of light
        // (the host draws the ring - see fx()).
        val i = w * envAHR(x, 0.8f, 0.2f, 0.3f); val o = w * envAHR(x - 0.9f, 0.5f, 0.8f, 1.0f)
        p[BREATH] += 0.035f * i - 0.015f * o; p[HEAD_PITCH] += 0.16f * i + 0.10f * o; p[LEAN] -= 0.04f * i - 0.03f * o; p[GLOW] += 1.3f * o
        p[EYE_L] *= 1f - 0.4f * o; p[EYE_R] *= 1f - 0.4f * o; p[LOOK_Y] += 0.7f * o; p[FAN_L] += 0.15f * i; p[FAN_R] += 0.15f * i
        } else if (k == 2) {
        // Mine: hugs its orb, tail round it, and looks both ways.
        val e = w * envAHR(x, 0.7f, 3.3f, 0.9f); val s = sin(TAU * clamp((x - 0.7f) / 3.2f, 0f, 1f))
        p[ORB_Y] += 0.05f * e; p[ORB_Z] += 0.03f * e; p[PAW_LX] += 0.03f * e; p[PAW_RX] -= 0.03f * e; p[PAW_LY] += 0.03f * e; p[PAW_RY] += 0.03f * e
        p[PAW_LZ] -= 0.06f * e; p[PAW_RZ] -= 0.06f * e
        p[TAIL_CURL] += (1f - p[TAIL_CURL]) * e; p[LEAN] += 0.08f * e; p[HEAD_YAW] += (0.42f * s - p[HEAD_YAW]) * e
        p[LOOK_X] += (0.9f * s - p[LOOK_X]) * e; p[LOOK_Y] -= p[LOOK_Y] * e
        p[EYE_L] *= 1f - 0.42f * e; p[EYE_R] *= 1f - 0.42f * e; p[BROW] -= 0.2f * e; p[FAN_L] += 0.35f * e; p[FAN_R] += 0.35f * e
        } else if (k == 3) {
        // It is coming... it is coming... and out: one spark, and its wings pop open.
        val a = w * envAHR(x, 1.0f, 0.15f, 0.12f); val z = w * envAHR(x - 1.2f, 0.07f, 0.12f, 0.9f)
        p[HEAD_PITCH] += 0.20f * a - 0.30f * z; p[LEAN] += -0.06f * a + 0.12f * z; p[EYE_L] *= 1f - 0.8f * max(a, z)
        p[EYE_R] *= 1f - 0.8f * max(a, z); p[EAR_L] -= 0.5f * a - 0.5f * z; p[EAR_R] -= 0.5f * a - 0.5f * z
        p[FAN_L] += 0.1f * a + 0.9f * z; p[FAN_R] += 0.1f * a + 0.9f * z; p[POS_Y] += 0.05f * z; p[GLOW] += 1.6f * z; p[ORB_GLOW] += 0.5f * z
        } else if (k == 4) {
        val e = w * bump(x / 0.8f) + 0.7f * w * bump((x - 0.8f) / 0.8f); p[FAN_L] += 0.45f * e; p[FAN_R] += 0.45f * e; p[POS_Y] += 0.012f * e
        } else if (k == 5) {
        // Flies: a crouch, a jump, wings beating, a hover that sways, and down.
        val c = w * bump(x / 0.7f); val e = w * envAHR(x - 0.55f, 0.9f, 2.4f, 1.0f); val b = S(2.6f); val land = w * bump((x - 4.75f) / 0.6f)
        p[POS_Y] += -0.05f * c - 0.03f * land + e * (0.27f + 0.03f * -b); p[POS_Z] += 0.55f * e; p[POS_X] += 0.10f * e * S(0.36f)
        p[BODY_ROLL] += 0.09f * e * S(0.36f)
        p[FAN_L] += e * (0.25f + 0.80f * b); p[FAN_R] += e * (0.25f + 0.80f * b); p[HANG] += 0.05f * e; p[FOOT_L] -= 0.02f * e; p[FOOT_R] -= 0.02f * e
        p[TIP] += 0.12f * e; p[TAIL_CURL] -= 0.5f * e; p[HEAD_PITCH] += 0.06f * e; p[BROW] += 0.4f * e; p[LOOK_X] -= 0.6f * p[LOOK_X] * e
        } else {
        // Sees its own tail, and goes after it: once round, twice as surprised.
        val see = w * envAHR(x, 0.4f, 0.6f, 0.3f); val e = w * envAHR(x - 0.9f, 0.3f, 2.0f, 0.6f)
        p[LOOK_X] += (1f - p[LOOK_X]) * see; p[LOOK_Y] += (-0.6f - p[LOOK_Y]) * see; p[HEAD_YAW] += 0.35f * see + 0.35f * e
        p[TURN] += fullTurn(x, 1.0f, 2.5f, 4.6f, w)
        p[TAIL_CURL] -= 0.5f * e; p[FAN_L] += 0.35f * e; p[FAN_R] += 0.35f * e; p[FOOT_L] += 0.06f * e * max(0f, S(2.2f))
        p[FOOT_R] += 0.06f * e * max(0f, -S(2.2f)); p[POS_Y] += 0.03f * e * abs(S(2.2f)); p[BROW] += 0.35f * (see + e)
        }
    }
}
