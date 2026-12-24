package com.jarvis.client.face

import com.jarvis.client.FaceState
import com.jarvis.client.face.CritterPose.ASLEEP
import com.jarvis.client.face.CritterPose.BOB
import com.jarvis.client.face.CritterPose.BODY_ROLL
import com.jarvis.client.face.CritterPose.BREATH
import com.jarvis.client.face.CritterPose.BROW
import com.jarvis.client.face.CritterPose.EYE_L
import com.jarvis.client.face.CritterPose.EYE_R
import com.jarvis.client.face.CritterPose.HEAD_PITCH
import com.jarvis.client.face.CritterPose.HEAD_ROLL
import com.jarvis.client.face.CritterPose.HEAD_YAW
import com.jarvis.client.face.CritterPose.LEAN
import com.jarvis.client.face.CritterPose.LOOK_X
import com.jarvis.client.face.CritterPose.LOOK_Y
import com.jarvis.client.face.CritterPose.ORB_GLOW
import com.jarvis.client.face.CritterPose.N_BREATH
import com.jarvis.client.face.CritterPose.N_LIFE
import com.jarvis.client.face.CritterPose.SPEAK
import com.jarvis.client.face.CritterPose.Look
import com.jarvis.client.face.CritterPose.Opts
import com.jarvis.client.face.CritterPose.apply
import com.jarvis.client.face.CritterPose.breathWave
import com.jarvis.client.face.CritterPose.bump
import com.jarvis.client.face.CritterPose.clamp
import com.jarvis.client.face.CritterPose.ease
import com.jarvis.client.face.CritterPose.fullTurn
import com.jarvis.client.face.CritterPose.headLook
import com.jarvis.client.face.CritterPose.invRow
import com.jarvis.client.face.CritterPose.lifeOf
import com.jarvis.client.face.CritterPose.mul
import com.jarvis.client.face.CritterPose.noise
import com.jarvis.client.face.CritterPose.phaseOf
import com.jarvis.client.face.CritterPose.rx
import com.jarvis.client.face.CritterPose.ry
import com.jarvis.client.face.CritterPose.rz
import com.jarvis.client.face.CritterPose.settleAt
import com.jarvis.client.face.CritterPose.smooth
import com.jarvis.client.face.CritterPose.wave
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin
import kotlin.math.sqrt

// What a character's pose has besides the panda's: its hands (where, how they are
// turned, how curled), the orb, its own
// moving part (F0..F3: each drawing says what), and how it is carried.
private const val HAND_LX = CritterPose.N
private const val HAND_LY = CritterPose.N + 1
private const val HAND_LZ = CritterPose.N + 2
private const val HAND_RX = CritterPose.N + 3
private const val HAND_RY = CritterPose.N + 4
private const val HAND_RZ = CritterPose.N + 5
private const val TURN_L0 = CritterPose.N + 6
private const val TURN_L1 = CritterPose.N + 7
private const val TURN_L2 = CritterPose.N + 8
private const val TURN_L3 = CritterPose.N + 9
private const val CURL_L = CritterPose.N + 10
private const val TURN_R0 = CritterPose.N + 11
private const val TURN_R1 = CritterPose.N + 12
private const val TURN_R2 = CritterPose.N + 13
private const val TURN_R3 = CritterPose.N + 14
private const val CURL_R = CritterPose.N + 15
private const val OX = CritterPose.N + 16
private const val OY = CritterPose.N + 17
private const val OZ = CritterPose.N + 18
private const val ORB_ON = CritterPose.N + 19
private const val F0 = CritterPose.N + 20
private const val F1 = CritterPose.N + 21
private const val F2 = CritterPose.N + 22
private const val F3 = CritterPose.N + 23
private const val GLOW = CritterPose.N + 24
private const val SLANT = CritterPose.N + 25
private const val WIDE = CritterPose.N + 26
private const val YAW = CritterPose.N + 27
private const val PX = CritterPose.N + 28
private const val PY = CritterPose.N + 29
private const val PZ = CritterPose.N + 30
private const val COUNT = CritterPose.N + 31
// (Worked with, but not part of the pose: each one's own head, eyes and look, before the panda's movements join them.)
private const val S_YAW = COUNT
private const val S_PITCH = COUNT + 1
private const val S_ROLL = COUNT + 2
private const val S_LEAN = COUNT + 3
private const val S_TIP = COUNT + 4
private const val S_EYE_L = COUNT + 5
private const val S_EYE_R = COUNT + 6
private const val S_BROW = COUNT + 7
private const val S_LOOK_X = COUNT + 8
private const val S_LOOK_Y = COUNT + 9
private const val WORK = COUNT + 10

private const val TAU = CritterPose.TAU_F
private const val SEAT_Y = -0.93f
private const val SLOT = 16f
private val CAM = floatArrayOf(0f, -0.06f, 0f, 3.25f, 0.08f)

/**
 * The fifteen characters (the owner, 2026-12-24: "All fifteen") - a
 * line-for-line copy of the desktop's critter-council.js, which says who they
 * are, how the panda's movements and their own are put together, and the rules
 * they keep. `CritterPoseTest` checks every number here against the desktop's
 * fixture.
 *
 * [stand] is how one stands, holds its things and moves in each state; [worn]
 * what changes when it wears something.
 */
abstract class CouncilPose internal constructor(
    private val off: Float,
    private val sh: FloatArray,
    private val arm: FloatArray,
    private val neck: Float,
    private val hands: Float,
    private val orbR: Float,
    private val turn: FloatArray,
    private val chance: Float,
    private val wave: Int,
    /** How long each of its three moves lasts, in seconds; the first two are also its rare longer moments. */
    val lens: FloatArray,
    /** "Alive at rest": how much it sways, turns after its head, drifts (the ones that float), and each hand moves (0: it holds something fixed to the body). */
    private val live: FloatArray,
    /** What it holds, it holds in both hands: they move as one. */
    private val both: Boolean = false,
    /** The orb is over its left hand, not its right. */
    private val orbL: Boolean = false,
    /** Arms hung straight are let bend a little with it, or the elbow would snap at the end of its reach. */
    private val hang: Float = 0f,
) {
    private val cute = floatArrayOf(lens[0], lens[1])
    private val half = CritterPose.HalfLives(
        CritterPose.HALF.hl.copyOf(COUNT).also { a ->
            for (i in CritterPose.N until COUNT) a[i] = CritterPose.HL_BODY
            for (i in HAND_LX..OZ) a[i] = 0.15f
            a[SLANT] = 0.07f; a[WIDE] = 0.07f
        },
        CritterPose.HALF.bouncy.copyOf(COUNT),
        // (A turning part is kept as an angle, so it settles the short way round.)
        short = BooleanArray(COUNT) { it in F0..F3 && turn[it - F0] > 0f },
    ).also { it.lid = CritterPose.LID }

    internal abstract fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray)
    internal open fun worn(p: FloatArray, it: String) {}

    /** The pose for ONE state; [t] is the character's own clock (the desktop's inner targets). */
    private fun targets(state: FaceState, t: Float, amp: Float, look: Look, since: Float, o0: Opts): FloatArray {
        val o = o0.norm(t)
        val p = CritterPose.stateTargets(state, t, amp, look, since, o.copy(plain = true, cute = 0f)).copyOf(WORK)
        var q = NONE
        var mw = 0f
        fun play(mv: Int, x: Float, most: Float) {
            if (most <= 0f) return
            val w = env(x, lens[mv]) * most
            q += floatArrayOf(mv.toFloat(), x, w, most)
            mw = max(mw, w)
        }
        if (state == FaceState.IDLE) {
            // Its moves: one asked for by hand, one of its rare longer moments, or
            // now and then one of the three - thinned while Atlas is not being
            // used, and none in a focus session or while stroked.
            val x = t - o.trickAgo
            val asked = o.trick in lens.indices && x >= 0f && x < lens[o.trick]
            val own = if (asked) 1f - CritterPose.cuteQuiet(x, lens[o.trick]) else 1f
            val cu = CritterPose.cuteAt(t, since, CritterPose.S_CUTE, cute)
            val kind = cu[0].toInt()
            val cw = if (kind >= 0) CritterPose.cuteOf(o) else 0f
            val ev = CritterPose.happeningV(t, SLOT, 0.5f, 5.5f, CritterPose.S_EVENT, chance, KINDS, o.attention)
            val w = o.hap * (1f - CritterPose.focusOf(o)) * (1f - CritterPose.focusEndOf(t, o)) * (1f - CritterPose.petOf(o))
            if (asked) play(o.trick, x, w)
            if (kind >= 0) play(kind, cu[1], cw * own)
            val e = ev[0].toInt()
            // (Played at its full size or not at all: a hand has to arrive where it is going.)
            if (e >= 0 && ev[1] >= 0f && ev[1] < lens[e]) {
                play(e, ev[1], own * w * clamp(ev[3] / 0.75f, 0f, 1f) * (1f - cw * (if (kind >= 0) CritterPose.cuteQuiet(cu[1], cute[kind]) else 0f)))
            }
        }
        base(p, state)
        p[ORB_ON] = o.orb
        stand(p, state, t, o.orb, o.sway, o.still, q)
        worn(p, o.worn)

        // The panda's own movements, on top.
        val r = REST[state.ordinal]
        val keep = 1f - 0.8f * mw
        val eye = r[3] + r[4] * o.play
        val pw = if (state == FaceState.STANDBY) 0f else clamp(look.w, 0f, 1f)
        p[HEAD_YAW] = p[S_YAW] + p[HEAD_YAW] * keep
        p[HEAD_PITCH] = p[S_PITCH] + (p[HEAD_PITCH] - r[0]) * keep
        p[HEAD_ROLL] = -p[S_ROLL] + (p[HEAD_ROLL] - r[1] * o.play) * keep
        p[LEAN] = -p[S_LEAN] + 0.6f * (p[LEAN] - r[2])
        p[BODY_ROLL] = -p[S_TIP] + 0.6f * p[BODY_ROLL]
        p[EYE_L] *= p[S_EYE_L] / eye
        p[EYE_R] *= p[S_EYE_R] / eye
        p[BROW] = p[S_BROW] + 0.8f * (p[BROW] - r[7])
        p[LOOK_X] = p[LOOK_X] * (1f - 0.8f * mw * (1f - pw)) + p[S_LOOK_X] * (1f - pw)
        p[LOOK_Y] = p[LOOK_Y] * (1f - 0.8f * mw * (1f - pw)) + (p[S_LOOK_Y] - r[6]) * (1f - pw)
        p[GLOW] += 0.8f * (p[ORB_GLOW] - r[8])
        // Alive at rest (CritterPose): standing, not posed. The weight moves from foot
        // to foot with the head level over it, the body turns a little way after the
        // head, the chest lifts, and a free hand rides the breath.
        val a = lifeOf(state, o)
        if (a > 0f) {
            val at = live[0]
            val s = settleAt(t, N_LIFE)
            val sH = settleAt(t - 0.45f, N_LIFE)
            val f = settleAt(t, N_LIFE + 1)
            val fH = settleAt(t - 0.45f, N_LIFE + 1)
            val b = breathWave(t, 256f, N_BREATH)
            val late = breathWave(t - 0.35f, 256f, N_BREATH)
            val h = a * (1f - mw)
            p[BODY_ROLL] += a * at * 0.030f * s; p[HEAD_ROLL] += a * at * (0.045f * noise(t, N_LIFE + 11, 8f) - 0.034f * sH); p[HEAD_YAW] += a * 0.04f * noise(t, N_LIFE + 13, 4f)
            p[LEAN] += a * at * 0.020f * f; p[HEAD_PITCH] += a * (0.028f * fH + 0.020f * late)
            p[YAW] += a * live[1] * (0.18f * headLook(state, t - 0.5f, o) + 0.09f * noise(t, N_LIFE + 2, 8f))
            p[PY] += a * 0.005f * b
            if (live[2] > 0f) {
                p[PY] += a * live[2] * 0.016f * breathWave(t, 128f, N_LIFE + 3); p[PX] += a * live[2] * 0.024f * settleAt(t, N_LIFE + 4); p[BODY_ROLL] += a * live[2] * 0.020f * settleAt(t - 0.5f, N_LIFE + 4)
            }
            // (What it holds in both hands goes with both of them; the orb goes with the hand under it.)
            // (One seed for both hands when they hold one thing.)
            val l = N_LIFE + 5
            val r = if (both) l else N_LIFE + 8
            val dl = floatArrayOf(0.018f * noise(t - 0.2f, l, 4f), 0.016f * late + 0.030f * noise(t - 0.2f, l + 1, 4f), 0.022f * noise(t - 0.2f, l + 2, 4f))
            val dr = floatArrayOf(0.018f * noise(t - 0.2f, r, 4f), 0.016f * late + 0.030f * noise(t - 0.2f, r + 1, 4f), 0.022f * noise(t - 0.2f, r + 2, 4f))
            val kl = h * live[3]
            val kr = h * live[4]
            val w = if (both) 0f else 0.014f * late
            p[HAND_LX] += kl * (dl[0] - w); p[HAND_LY] += kl * (dl[1] + hang); p[HAND_LZ] += kl * dl[2]
            p[HAND_RX] += kr * (dr[0] + w); p[HAND_RY] += kr * (dr[1] + hang); p[HAND_RZ] += kr * dr[2]
            val n = if (orbL) dl else dr
            val ko = if (orbL) kl else kr
            p[OX] += ko * n[0]; p[OY] += ko * n[1]; p[OZ] += ko * n[2]
        }
        // Goodbye: a small wave with a free hand, or a nod when both are busy.
        if (o.goodbye > 0f) {
            val wv = CritterPose.switchE(o, state) * (if (CritterPose.awake(state)) 1f else 0f) * bump(clamp(o.goodbye / 0.6f, 0f, 1f))
            val s = 0.05f * sin(TAU * 1.6f * o.goodbye)
            if (wave > 0) {
                R3(p, 0.34f + s, 1.22f, -0.24f, wv); GR(p, s, 0.98f, -0.18f, 0f, -0.18f, -0.98f, 0.04f, wv)
            } else if (wave < 0) {
                L3(p, -0.34f + s, 1.22f, -0.24f, wv); GL(p, s, 0.98f, -0.18f, 0f, -0.18f, -0.98f, 0.04f, wv)
            } else {
                p[HEAD_PITCH] -= 0.14f * wv
            }
        }
        for (i in 0..3) if (turn[i] > 0f) p[F0 + i] *= TAU / turn[i]
        return p.copyOf(COUNT)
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
        ::targets, half, state, prevState, since, t + off, amp, look, hist, opts, CritterPose::wakeSleep, ASLEEP,
    )

    /** [CritterPose.stateTargets] for this character, at the host's clock. */
    fun stateTargets(state: FaceState, t: Float, amp: Float, look: Look, since: Float = 1e9f, o0: Opts = Opts()): FloatArray =
        targets(state, t + off, amp, look, since, o0.norm(t + off))

    /** The body's turn, the head's own, and where the body stands. */
    private fun turned(p: FloatArray) = mul(ry(-p[YAW]), mul(rx(-p[LEAN]), rz(-p[BODY_ROLL])))
    private fun headTurn(p: FloatArray) = mul(ry(-p[HEAD_YAW]), mul(rx(p[HEAD_PITCH]), rz(-p[HEAD_ROLL])))
    private fun seat(p: FloatArray) = floatArrayOf(p[PX], SEAT_Y + p[PY] + p[BOB], p[PZ])

    /** Uniform name to value, as the desktop's `uniforms()`; [mouth] as [CritterPose.uniforms]. */
    fun uniforms(p: FloatArray, mouth: FloatArray? = null): Map<String, FloatArray> {
        val m = turned(p)
        val h = mul(m, headTurn(p))
        val pos = seat(p)
        val br = clamp(0.5f + (p[BREATH] - 1f) / 0.036f, 0f, 1f)
        val mo = CritterPose.mouthOf(p[SPEAK], mouth)
        val on = clamp(p[ORB_ON], 0f, 1f)
        val out = LinkedHashMap<String, FloatArray>(48)
        out["uBodyPos"] = pos
        out["uBodyR0"] = invRow(m, 0); out["uBodyR1"] = invRow(m, 1); out["uBodyR2"] = invRow(m, 2)
        out["uNeck"] = plus(pos, apply(m, 0f, neck + 0.004f * br, 0f))
        out["uHeadR0"] = invRow(h, 0); out["uHeadR1"] = invRow(h, 1); out["uHeadR2"] = invRow(h, 2)
        out["uEyes"] = floatArrayOf(clamp(p[EYE_L], 0f, 1.3f), clamp(p[EYE_R], 0f, 1.3f), p[BROW], p[SLANT])
        out["uFace"] = floatArrayOf(mo[0], p[WIDE] + 0.8f * (mo[1] - mo[2]), max(p[GLOW], 0f), br)
        out["uLook"] = floatArrayOf(clamp(p[LOOK_X], -1f, 1f), clamp(p[LOOK_Y], -1f, 1f))
        out["uFx"] = FloatArray(4) { if (turn[it] > 0f) p[F0 + it] * turn[it] / TAU else p[F0 + it] }
        // Below the hands there is nothing between them: which hand a point is nearer to.
        val mx = p[HAND_RX] - p[HAND_LX]
        val my = p[HAND_RY] - p[HAND_LY]
        val mz = p[HAND_RZ] - p[HAND_LZ]
        out["uMid"] = floatArrayOf(
            mx, my, mz,
            0.5f * (mx * (p[HAND_LX] + p[HAND_RX]) + my * (p[HAND_LY] + p[HAND_RY]) + mz * (p[HAND_LZ] + p[HAND_RZ])),
        )
        val orb = plus(pos, apply(m, p[OX], p[OY], p[OZ]))
        out["uOrb"] = floatArrayOf(orb[0], orb[1], orb[2], if (on > 0.02f) orbR * on else -9f)
        out["uOrbGlow"] = floatArrayOf(on * (0.55f + 0.4f * p[GLOW]) * (0.4f + 0.6f * smooth(clamp((p[GLOW] - 0.3f) / 0.4f, 0f, 1f))))
        hand(out, LEFT, -1f, p, HAND_LX, TURN_L0, br)
        hand(out, RIGHT, 1f, p, HAND_RX, TURN_R0, br)
        return out
    }

    /** One arm and hand: the elbow, the two bones, the hand's own frame (over its size), its fingers and its thumb. */
    private fun hand(out: MutableMap<String, FloatArray>, n: Array<String>, side: Float, p: FloatArray, at: Int, way: Int, br: Float) {
        val h = floatArrayOf(p[at], p[at + 1], p[at + 2])
        val c = p[way + 4]
        val s = floatArrayOf(side * sh[0], sh[1] + 0.005f * br, sh[2])
        val e = elbow(s, h, arm[0], arm[1], side)
        val a9 = axes(p[way], p[way + 1], p[way + 2], p[way + 3])
        val g = side / hands
        out[n[0]] = e
        out[n[1]] = line(s[0] - e[0], s[1] - e[1], s[2] - e[2], 1f)
        out[n[2]] = line(h[0] - e[0], h[1] - e[1], h[2] - e[2], 0.76f)
        out[n[3]] = floatArrayOf(h[0], h[1], h[2], 2.24f * (1f - c))
        out[n[4]] = floatArrayOf(a9[0] * g, a9[1] * g, a9[2] * g)
        out[n[5]] = floatArrayOf(a9[3] / hands, a9[4] / hands, a9[5] / hands)
        out[n[6]] = floatArrayOf(a9[6] / hands, a9[7] / hands, a9[8] / hands)
        val a = 0.10f + 1.45f * c
        val b = 0.22f + 2.95f * c
        out[n[7]] = floatArrayOf(0.0325f * cos(a), 0.0325f * sin(a), 0.0299f * cos(b), 0.0299f * sin(b))
        out[n[8]] = line(0.0250f - 0.006f * c, 0.0350f, 0.0100f + 0.012f * c, 1f)
        out[n[9]] = line(0.0060f - 0.046f * c, 0.0290f, 0.0050f + 0.022f * c, 1f)
    }

    /** Where its sleeping Zs rise from - see [CritterPose.overlay]. */
    fun overlay(p: FloatArray, yaw: Float = 0f, pitch: Float = 0f, zoom: Float = 1f): FloatArray =
        point(p, 0.45f, 0.92f, 0f, yaw, pitch, zoom)

    /** Where a point of its head is on screen (head units), as [overlay]'s x and y. */
    fun point(p: FloatArray, x: Float, y: Float, z: Float, yaw: Float, pitch: Float, zoom: Float = 1f): FloatArray {
        val n = apply(headTurn(p), x * 0.40f, y * 0.40f, z * 0.40f)
        val w = plus(seat(p), apply(turned(p), n[0], neck + n[1], n[2]))
        return CritterPose.overlayAt(p[ASLEEP], w, CAM, yaw, pitch, zoom)
    }

    /** Whether something of its own is playing, for the frame pacer - the desktop's busy(). */
    fun busy(state: FaceState, t: Float, since: Float? = null, opts: Opts? = null): Boolean {
        if (state != FaceState.IDLE) return false
        val u = t + off
        if (opts != null && opts.trick in lens.indices && opts.trickAgo >= 0f && opts.trickAgo < lens[opts.trick]) return true
        val ev = CritterPose.happeningV(u, SLOT, 0.5f, 5.5f, CritterPose.S_EVENT, chance, KINDS, opts?.norm(u)?.attention ?: 1f)
        return (ev[0] >= 0f && ev[1] >= 0f && ev[1] < lens[ev[0].toInt()] && ev[3] > 0f) ||
            CritterPose.cuteBusy(u, since, opts, CritterPose.S_CUTE, cute)
    }

    fun gesturing(t: Float): Boolean = CritterPose.gesturing(t + off)

    companion object {
        /**
         * How a character is framed when its picture is [dp] wide: [zoom, how
         * far up the middle of the frame moves]. In a small round window a
         * whole figure would leave a face a few pixels wide, so under 200 the
         * frame closes in: from the waist up at 120 to the head and shoulders
         * at 44 (the desktop's `councilFrame`).
         */
        fun frame(dp: Float): FloatArray {
            val z = 1f + 1.6f * clamp(ln(200f / max(dp, 1f)) / ln(200f / 44f), 0f, 1f)
            return floatArrayOf(z, max(0f, 0.945f - 1f / z))
        }

        private val NONE = FloatArray(0)
        private val KINDS = floatArrayOf(1f, 1f, 1f)
        private val LEFT = names("L")
        private val RIGHT = names("R")
        private fun names(s: String) = arrayOf(
            "uEl$s", "uUp$s", "uFore$s", "uHand$s", "uHand${s}0", "uHand${s}1", "uHand${s}2", "uCurl$s", "uThumb$s", "uTip$s",
        )

        /* The panda's own plain pose in each state, which its movements are measured
           from: head up, head tilt (times play), lean, eyes, eyes with play, look x,
           look y, brows, the orb's glow (the desktop's REST). */
        private val REST: Array<FloatArray> = Array(FaceState.entries.size) {
            when (FaceState.entries[it]) {
                FaceState.LISTENING -> floatArrayOf(0.06f, 0.26f, 0.10f, 1f, 0.12f, 0f, 0.1f, 0.5f, 0.55f)
                FaceState.THINKING -> floatArrayOf(-0.34f, 0f, 0.06f, 1f, 0f, 0f, -0.7f, 0.25f, 0.95f)
                FaceState.SPEAKING -> floatArrayOf(0.03f, 0f, 0.05f, 1f, 0f, 0f, 0f, 0.3f, 0.6f)
                FaceState.APPROVAL -> floatArrayOf(0.04f, 0f, 0.10f, 1f, 0.12f, 0f, 0f, 0.45f, 0.9f)
                FaceState.STANDBY -> floatArrayOf(-0.40f, 0.22f, 0.06f, 1f, 0f, 0f, 0f, 0f, 0.15f)
                FaceState.ERROR -> floatArrayOf(-0.08f, -0.12f, 0f, 0.8f, 0f, 0f, -0.3f, -0.25f, 0.35f)
                FaceState.BANKED -> floatArrayOf(-0.15f, 0f, 0f, 0.35f, 0f, 0f, -0.2f, 0f, 0.25f)
                else -> floatArrayOf(0f, 0f, 0f, 1f, 0f, 0f, 0f, 0f, 0.55f)
            }
        }

        /** Up, held, and down again over a move [len] seconds long. */
        private fun env(x: Float, len: Float) =
            smooth(clamp(x / min(0.8f, len * 0.25f), 0f, 1f)) * smooth(clamp((len - x) / min(0.9f, len * 0.3f), 0f, 1f))

        /** Where a slow turn of [k] cycles a LOOP is, -pi..pi. */
        internal fun around(t: Float, k: Float): Float { val a = phaseOf(t, k); return if (a > PI.toFloat()) a - TAU else a }
        internal fun hat(it: String) = it == "beanie" || it == "party" || it == "crown" || it == "gradcap" || it == "propeller"

        private fun plus(a: FloatArray, b: FloatArray) = floatArrayOf(a[0] + b[0], a[1] + b[1], a[2] + b[2])
        private fun unit(x: Float, y: Float, z: Float): FloatArray {
            val n = sqrt(x * x + y * y + z * z).let { if (it == 0f) 1f else it }
            return floatArrayOf(x / n, y / n, z / n)
        }
        private fun line(x: Float, y: Float, z: Float, k: Float) =
            floatArrayOf(x * k, y * k, z * k, 1f / max((x * x + y * y + z * z) * k * k, 1e-6f))

        /** The elbow between shoulder [s] and hand [h], arm lengths [a] and [b]: out, down and back. */
        private fun elbow(s: FloatArray, h: FloatArray, a: Float, b: Float, side: Float): FloatArray {
            val dx = h[0] - s[0]
            val dy = h[1] - s[1]
            val dz = h[2] - s[2]
            val far = sqrt(dx * dx + dy * dy + dz * dz).let { if (it == 0f) 1f else it }
            // The last 6% of the reach is taken up gradually, and near the way the elbow hangs the
            // bend shrinks through straight: without both, it jumped in one frame (critter-council.js).
            val m = (a + b) * 0.998f
            val s0 = 0.94f * m
            val l = if (far < s0) far else m - (m - s0) * exp((s0 - far) / (m - s0))
            val u = floatArrayOf(dx / far, dy / far, dz / far)
            val k = (a * a - b * b + l * l) / (2f * l)
            val r = sqrt(max(a * a - k * k, 0f))
            val q = side * 0.55f * u[0] - 0.75f * u[1] + 0.45f * u[2]
            val vx = side * 0.55f - q * u[0]
            val vy = -0.75f - q * u[1]
            val vz = 0.45f - q * u[2]
            val n = max(sqrt(vx * vx + vy * vy + vz * vz), 0.6f)
            val p = floatArrayOf(vx / n, vy / n, vz / n)
            val f = k * far / l
            return floatArrayOf(s[0] + u[0] * f + p[0] * r, s[1] + u[1] * f + p[1] * r, s[2] + u[2] * f + p[2] * r)
        }

        // Moving a hand (or the orb) toward a place, by k.
        private fun to(p: FloatArray, i: Int, x: Float, y: Float, z: Float, k: Float) {
            p[i] += (x - p[i]) * k; p[i + 1] += (y - p[i + 1]) * k; p[i + 2] += (z - p[i + 2]) * k
        }
        internal fun L3(p: FloatArray, x: Float, y: Float, z: Float, k: Float = 1f) = to(p, HAND_LX, x, y, z, k)
        internal fun R3(p: FloatArray, x: Float, y: Float, z: Float, k: Float = 1f) = to(p, HAND_RX, x, y, z, k)
        internal fun O3(p: FloatArray, x: Float, y: Float, z: Float, k: Float = 1f) = to(p, OX, x, y, z, k)

        // How a hand is held: the way the fingers point (f), the way the palm faces
        // (n), and the curl (0 flat .. 1 a fist), kept as a turn - the desktop's
        // held() says why - on one side for each hand.
        private val LEFT_SIDE = floatArrayOf(0.85f, -0.51f, 0.09f, 0.04f)
        private val RIGHT_SIDE = floatArrayOf(0.06f, -0.50f, -0.80f, 0.32f)
        private fun hold(
            p: FloatArray, i: Int, side: FloatArray,
            fx0: Float, fy0: Float, fz0: Float, nx0: Float, ny0: Float, nz0: Float, c: Float, k: Float,
        ) {
            val f = unit(fx0, fy0, fz0)
            val fx = f[0]
            val fy = f[1]
            val fz = f[2]
            val d = fx * nx0 + fy * ny0 + fz * nz0
            val n = unit(nx0 - d * fx, ny0 - d * fy, nz0 - d * fz)
            val nx = n[0]
            val ny = n[1]
            val nz = n[2]
            val x = fy * nz - fz * ny
            val y = fz * nx - fx * nz
            val z = fx * ny - fy * nx
            val t = x + fy + nz
            val q = when {
                t > 0f -> (2f * sqrt(t + 1f)).let { s -> floatArrayOf(s / 4f, (fz - ny) / s, (nx - z) / s, (y - fx) / s) }
                x > fy && x > nz -> (2f * sqrt(1f + x - fy - nz)).let { s -> floatArrayOf((fz - ny) / s, s / 4f, (fx + y) / s, (nx + z) / s) }
                fy > nz -> (2f * sqrt(1f + fy - x - nz)).let { s -> floatArrayOf((nx - z) / s, (fx + y) / s, s / 4f, (ny + fz) / s) }
                else -> (2f * sqrt(1f + nz - x - fy)).let { s -> floatArrayOf((y - fx) / s, (nx + z) / s, (ny + fz) / s, s / 4f) }
            }
            val m = if (q[0] * side[0] + q[1] * side[1] + q[2] * side[2] + q[3] * side[3] < 0f) -1f else 1f
            for (j in 0..3) p[i + j] += (q[j] * m - p[i + j]) * k
            p[i + 4] += (c - p[i + 4]) * k
        }
        /** A turn (not quite of length one, part way between two) as its three axes: across, along the fingers, out of the palm. */
        private fun axes(w0: Float, x0: Float, y0: Float, z0: Float): FloatArray {
            val n = sqrt(w0 * w0 + x0 * x0 + y0 * y0 + z0 * z0).let { if (it == 0f) 1f else it }
            val w = w0 / n
            val x = x0 / n
            val y = y0 / n
            val z = z0 / n
            return floatArrayOf(
                1f - 2f * (y * y + z * z), 2f * (x * y + w * z), 2f * (x * z - w * y),
                2f * (x * y - w * z), 1f - 2f * (x * x + z * z), 2f * (y * z + w * x),
                2f * (x * z + w * y), 2f * (y * z - w * x), 1f - 2f * (x * x + y * y),
            )
        }
        internal fun GL(p: FloatArray, fx: Float, fy: Float, fz: Float, nx: Float, ny: Float, nz: Float, c: Float, k: Float = 1f) =
            hold(p, TURN_L0, LEFT_SIDE, fx, fy, fz, nx, ny, nz, c, k)
        internal fun GR(p: FloatArray, fx: Float, fy: Float, fz: Float, nx: Float, ny: Float, nz: Float, c: Float, k: Float = 1f) =
            hold(p, TURN_R0, RIGHT_SIDE, fx, fy, fz, nx, ny, nz, c, k)
        internal fun GG(p: FloatArray, fx: Float, fy: Float, fz: Float, nx: Float, ny: Float, nz: Float, c: Float, k: Float = 1f) {
            GR(p, fx, fy, fz, nx, ny, nz, c, k); GL(p, -fx, fy, fz, -nx, ny, nz, c, k)
        }

        /** The posture every one of them shares in each state, before its own (the desktop's base()). */
        private fun base(p: FloatArray, st: FaceState) {
            fun say(pitch: Float, yaw: Float, roll: Float, lean: Float, eyes: Float, brow: Float, glow: Float, lx: Float, ly: Float, slant: Float) {
                p[S_PITCH] = pitch; p[S_YAW] = yaw; p[S_ROLL] = roll; p[S_LEAN] = lean; p[S_TIP] = 0f; p[S_EYE_L] = eyes; p[S_EYE_R] = eyes
                p[S_BROW] = brow; p[GLOW] = glow; p[S_LOOK_X] = lx; p[S_LOOK_Y] = ly; p[SLANT] = slant
            }
            GR(p, -0.08f, -0.98f, -0.16f, -1f, 0f, 0f, 0.38f); GL(p, 0.08f, -0.98f, -0.16f, 1f, 0f, 0f, 0.38f)
            when (st) {
                FaceState.LISTENING -> say(-0.02f, 0f, 0.10f, -0.035f, 1.04f, 0.55f, 1.1f, 0f, 0f, 0f)
                FaceState.THINKING -> say(0.05f, 0.16f, -0.05f, 0f, 0.66f, -0.15f, 1.1f, 0.55f, 0.8f, -0.10f)
                FaceState.SPEAKING -> say(-0.01f, 0f, 0f, 0f, 0.92f, 0.2f, 1.15f, 0f, 0f, 0f)
                FaceState.APPROVAL -> say(-0.01f, 0f, 0f, -0.03f, 1f, 0.3f, 1.25f, 0f, 0f, 0f)
                FaceState.ERROR -> say(-0.10f, 0.05f, -0.05f, 0f, 0.72f, 0.1f, 0.9f, 0f, -0.5f, 0.30f)
                FaceState.BANKED -> say(-0.13f, 0f, 0f, 0f, 0.34f, -0.1f, 0.6f, 0f, -0.4f, 0f)
                FaceState.STANDBY -> say(-0.26f, 0.04f, 0.05f, 0f, 0f, -0.2f, 0.35f, 0f, -0.3f, 0f)
                else -> say(0f, 0f, 0f, 0f, 0.82f, 0f, 1f, 0f, 0f, 0f)
            }
        }
    }
}

/** The fifteen, by face id, in the order they are offered. */
internal object Council {
    val all: Map<String, CouncilPose> = linkedMapOf(
        "steward" to StewardPose, "archivist" to ArchivistPose, "navigator" to NavigatorPose, "oracle" to OraclePose,
        "prism" to PrismPose, "knight" to KnightPose, "breakwater" to BreakwaterPose, "keystone" to KeystonePose,
        "diver" to DiverPose, "whiz" to WhizPose, "moonherald" to MoonHeraldPose, "rainmaker" to RainmakerPose,
        "headliner" to HeadlinerPose, "olympian" to OlympianPose, "vanguard" to VanguardPose,
    )
}

/** The Steward - the desktop's "steward". */
object StewardPose : CouncilPose(
    off = 257f, sh = floatArrayOf(0.205f, 1.08f, 0f), arm = floatArrayOf(0.255f, 0.245f), neck = 1.165f, hands = 1.2f,
    orbR = 0.054f, turn = floatArrayOf(0f, TAU, 0f, 0f), chance = 0.45f, wave = 1, lens = floatArrayOf(4.6f, 3.2f, 3.4f),
    live = floatArrayOf(0.8f, 0.9f, 0f, 0.8f, 0.8f),
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        fun spin(k: Float) = around(t, k) * (1f - still)
        // With the orb: one hand behind the back, the other open under the watch.
        L3(p, -0.10f, 0.74f, 0.175f); R3(p, 0.07f, 0.735f, -0.225f)
        L3(p, -0.155f, 0.715f, 0.165f, o); R3(p, 0.255f, 0.845f, -0.260f, o); O3(p, 0.255f, 0.985f, -0.275f)
        p[F0] = 0f; p[F1] = spin(8f); p[F2] = 0.3f; p[F3] = 0f
        GL(p, 0.85f, -0.35f, 0.2f, 0f, 0f, -1f, 0.45f); GR(p, -1f, -0.10f, -0.04f, 0f, 0.1f, 1f, 0.16f)
        GR(p, -0.50f, 0.22f, -0.84f, 0.10f, 0.96f, 0.25f, 0.30f, o)
        if (st == FaceState.LISTENING) O3(p, 0.235f, 1.00f, -0.285f)
        if (st == FaceState.THINKING) {
            p[F0] = 0.45f; p[F1] = spin(57f); p[F2] = 1f; R3(p, 0.100f, 1.120f, -0.265f, 1f - o)
            GR(p, -0.45f, 0.85f, 0.30f, -0.15f, -0.35f, 1f, 0.72f, 1f - o); L3(p, 0.055f, 0.870f, -0.200f, 1f - o)
            GL(p, 1f, 0.12f, 0f, 0f, 0f, 1f, 0.25f, 1f - o)
        }
        if (st == FaceState.SPEAKING) {
            val g = 0.5f + 0.5f * S(212f); R3(p, 0.27f, 0.86f + 0.05f * g, -0.25f, 1f - o)
            GR(p, 0.10f, 0.42f, -0.90f, -0.35f, 0.85f, 0.30f, 0.14f, 1f - o); p[HAND_RY] += 0.02f * g * o; L3(p, -0.17f, 0.72f, 0.12f, 1f - o)
        }
        if (st == FaceState.APPROVAL) {
            O3(p, 0.16f, 0.985f, -0.335f, o); R3(p, 0.16f, 0.845f, -0.315f, o); p[F0] = 0.22f; p[F2] = 1f; R3(p, 0.17f, 0.84f, -0.30f, 1f - o)
            GR(p, -0.25f, 0.25f, -0.94f, -0.05f, 0.97f, 0.2f, 0.08f)
        }
        if (st == FaceState.ERROR) { O3(p, 0.23f, 0.93f, -0.25f, o); R3(p, 0.23f, 0.79f, -0.235f, o) }
        if (st == FaceState.STANDBY || st == FaceState.BANKED) {
            L3(p, -0.055f, 0.725f, -0.205f); R3(p, 0.055f, 0.725f, -0.215f); O3(p, 0f, 0.875f, -0.235f); p[F2] = 0f
            GL(p, 0.95f, -0.28f, -0.1f, 0f, 0.1f, 1f, 0.30f); GR(p, -0.95f, -0.28f, -0.1f, 0f, 0.1f, 1f, 0.30f); L3(p, -0.050f, 0.745f, -0.180f)
            R3(p, 0.045f, 0.735f, -0.222f); GG(p, -0.72f, 0.18f, -0.60f, 0f, 0.95f, 0.3f, 0.32f, o); L3(p, -0.060f, 0.745f, -0.215f, o)
            R3(p, 0.060f, 0.745f, -0.215f, o)
        }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 0) {
                val k = w; val q = k * o; val r = k * (1f - o); p[F0] += (1f - p[F0]) * q; p[F1] += 1.2f * q; p[F2] += (1.2f - p[F2]) * q
                O3(p, 0.24f, 1.04f, -0.31f, q); R3(p, 0.10f, 1.00f, -0.27f, r); GR(p, -0.88f, 0.35f, -0.1f, -0.1f, -0.35f, 1f, 0.85f, r)
                L3(p, -0.13f, 0.72f, 0.14f, r); p[S_PITCH] -= 0.10f * k; p[S_YAW] += 0.16f * k; p[S_ROLL] *= 1f - k
                p[S_LOOK_X] += (0.7f - p[S_LOOK_X]) * k; p[S_LOOK_Y] += (-0.8f - p[S_LOOK_Y]) * k
            }
            if (mv == 1) {
                val k = w; p[S_LEAN] -= 0.30f * k; p[S_PITCH] -= 0.16f * k; p[S_EYE_L] *= 1f - 0.5f * k; p[S_EYE_R] *= 1f - 0.5f * k
                R3(p, 0.03f, 0.93f, -0.215f, k * (1f - o)); GR(p, -1f, 0.15f, 0f, 0f, 0f, 1f, 0.08f, k * (1f - o))
            }
            if (mv == 2) {
                val k = w; R3(p, 0.10f, 0.90f, -0.265f, k * (1f - o)); L3(p, 0.02f, 0.87f, -0.285f, k * (1f - o)); L3(p, 0.12f, 0.84f, -0.20f, k * o)
                GR(p, -0.75f, -0.10f, -0.55f, 0f, -0.15f, 1f, 0.55f, k * (1f - o)); GL(p, 0.85f, 0.35f, 0.1f, -0.1f, 0.25f, 1f, 0.75f, k)
                p[S_PITCH] -= 0.13f * k; p[S_LOOK_Y] += (-0.8f - p[S_LOOK_Y]) * k
            }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
    }
}

/** The Archivist - the desktop's "archivist". */
object ArchivistPose : CouncilPose(
    off = 389f, sh = floatArrayOf(0.185f, 1.075f, 0f), arm = floatArrayOf(0.225f, 0.225f), neck = 1.195f, hands = 1.15f,
    orbR = 0.054f, turn = floatArrayOf(0f, 0f, 0f, 0f), chance = 0.45f, wave = 0, lens = floatArrayOf(5.2f, 3.6f, 3.4f),
    live = floatArrayOf(0.9f, 0.9f, 0f, 0f, 0f),
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        p[F3] = 1f; var open = 0.12f; var high = 0f
        p[F2] = 0.12f
        if (st == FaceState.LISTENING) { open = 0.30f }
        if (st == FaceState.THINKING) {
            open = 1f; high = 0.5f; p[F2] = 1f; p[S_PITCH] = -0.14f + 0.02f * S(98f); p[S_YAW] = 0.04f * S(114f); p[S_ROLL] = 0f
            p[S_LOOK_X] = 0.7f * S(179f); p[S_LOOK_Y] = -0.75f
        }
        if (st == FaceState.SPEAKING) { open = 0.62f; p[F2] = 0.5f }
        if (st == FaceState.APPROVAL) { open = 0.85f; high = 0.7f; p[F2] = 0.9f }
        if (st == FaceState.ERROR) { open = 0.4f; high = -0.6f }
        if (st == FaceState.STANDBY || st == FaceState.BANKED) { open = 0f; high = -0.7f; p[F2] = 0f }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 0) {
                val k = w; open += (1f - open) * k; high += (1f - high) * k; p[F2] += (1.5f - p[F2]) * k; p[S_PITCH] -= 0.12f * k
                p[S_LOOK_Y] += (-0.7f - p[S_LOOK_Y]) * k; p[S_LOOK_X] += (0.8f * S(261f) - p[S_LOOK_X]) * k; p[S_YAW] *= 1f - k
            }
            if (mv == 1) {
                val k = w; open += (0.8f - open) * k; p[F2] += (1.2f - p[F2]) * k; p[S_PITCH] -= 0.10f * k; p[S_YAW] += 0.12f * k
                p[S_BROW] += 0.6f * k; p[S_LOOK_Y] += (-0.7f - p[S_LOOK_Y]) * k
            }
            if (mv == 2) {
                val k = w; p[S_PITCH] -= 0.15f * k; p[S_LOOK_Y] += (1f - p[S_LOOK_Y]) * k; p[S_LOOK_X] *= 1f - k; p[S_BROW] += (1f - p[S_BROW]) * k
                p[S_YAW] *= 1f - k; p[S_LEAN] -= 0.03f * k
            }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
        p[F0] = open; p[F1] = high
        // The palms lie along the covers, fingers round toward the spine, thumbs up.
        val a = 0.08f + 1.16f * open; val sa = sin(a); val ca = cos(a); val cx = sa * 0.150f + ca * 0.056f
        val cz = -0.345f + ca * 0.150f - sa * 0.056f; val y = 0.800f + 0.10f * high
        L3(p, -cx, y, cz); R3(p, cx, y, cz); GG(p, -sa, 0.16f, -ca, -ca, 0f, sa, 0.14f)
        O3(p, 0f, 1.055f + 0.09f * high + 0.008f * S(196f), -0.315f)
        if (st == FaceState.STANDBY) O3(p, 0f, 0.99f, -0.30f)
    }

    override fun worn(p: FloatArray, it: String) { p[F3] = if (hat(it)) 0f else if (it == "glasses") 2f else 1f }
}

/** The Navigator - the desktop's "navigator". */
object NavigatorPose : CouncilPose(
    off = 577f, sh = floatArrayOf(0.195f, 1.06f, 0f), arm = floatArrayOf(0.255f, 0.245f), neck = 1.165f, hands = 1.25f,
    orbR = 0.054f, turn = floatArrayOf(0f, TAU, TAU, 0f), chance = 0.45f, wave = 1, lens = floatArrayOf(6f, 4.2f, 3.4f),
    live = floatArrayOf(1f, 1f, 0f, 1.1f, 1f),
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        fun spin(k: Float) = around(t, k) * (1f - still)
        L3(p, -0.200f, 0.690f, -0.120f); R3(p, 0.265f, 0.885f, -0.265f); O3(p, 0.265f, 1.015f + 0.008f * S(179f), -0.280f)
        p[F0] = 0f; p[F1] = spin(57f); p[F2] = -spin(44f); p[F3] = 0.10f; GR(p, -0.50f, 0.22f, -0.84f, 0.10f, 0.96f, 0.25f, 0.30f)
        GL(p, 0.78f, -0.22f, -0.58f, 0.62f, 0f, 0.78f, 0.30f); L3(p, -0.205f, 0.715f, -0.095f)
        if (st == FaceState.LISTENING) { p[F3] = 0.3f; O3(p, 0.235f, 1.03f, -0.300f) }
        if (st == FaceState.THINKING) {
            p[F1] = spin(196f); p[F2] = -spin(155f); p[F3] = 1f; p[S_YAW] = 0.20f; p[S_PITCH] = -0.03f; p[S_LOOK_X] = 0.8f
            p[S_LOOK_Y] = -0.3f + 0.2f * S(98f); O3(p, 0.255f, 1.06f, -0.300f); R3(p, 0.255f, 0.925f, -0.285f)
        }
        if (st == FaceState.SPEAKING) {
            p[HAND_RY] += 0.03f * S(212f); p[OY] += 0.03f * S(212f); L3(p, -0.225f, 0.80f + 0.05f * S(179f, 1f), -0.235f)
            GL(p, -0.12f, 0.40f, -0.90f, 0.35f, 0.85f, 0.30f, 0.14f); p[F3] = 0.4f
        }
        if (st == FaceState.APPROVAL) { O3(p, 0.13f, 1.00f, -0.370f); R3(p, 0.14f, 0.865f, -0.340f); p[F3] = 0.6f }
        if (st == FaceState.ERROR) { O3(p, 0.245f, 0.95f, -0.255f); R3(p, 0.245f, 0.82f, -0.245f) }
        if (st == FaceState.STANDBY || st == FaceState.BANKED) {
            O3(p, 0f, 0.885f, -0.300f); R3(p, 0.060f, 0.745f, -0.265f); L3(p, -0.060f, 0.745f, -0.255f); p[F1] = spin(10f); p[F2] = 0.8f; p[F3] = 0f
            GG(p, -0.72f, 0.18f, -0.60f, 0f, 0.95f, 0.3f, 0.32f)
        }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 0) {
                val k = w; p[F0] = k; p[F1] += 2.6f * k; p[F2] -= 2.2f * k; p[F3] += (1.3f - p[F3]) * k; p[S_PITCH] += 0.13f * k
                p[S_LOOK_Y] += (0.9f - p[S_LOOK_Y]) * k; R3(p, 0.330f, 1.120f, -0.230f, k); GR(p, 0.05f, 0.62f, -0.75f, -0.2f, 0.72f, 0.62f, 0.08f, k)
                O3(p, 0.330f, 1.27f, -0.250f, k * 0.9f); p[S_BROW] += 0.4f * k
            }
            if (mv == 1) {
                val k = w; p[S_YAW] += (0.55f - p[S_YAW]) * k; p[S_LOOK_X] += (0.8f - p[S_LOOK_X]) * k; p[S_LOOK_Y] *= 1f - k; p[S_EYE_L] -= 0.28f * k
                p[S_EYE_R] -= 0.28f * k; L3(p, -0.105f, 1.500f, -0.265f, k); GL(p, 0.96f, 0.06f, -0.22f, 0.05f, -0.95f, 0.30f, 0.04f, k)
                p[YAW] += 0.12f * k
            }
            if (mv == 2) { val k = w; p[F1] += 5f * k; p[F2] -= 4f * k; p[S_YAW] += 0.16f * k; p[S_LOOK_Y] -= 0.4f * k; p[F3] += 0.6f * k }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
    }
}

/** The Oracle - the desktop's "oracle". */
object OraclePose : CouncilPose(
    off = 811f, sh = floatArrayOf(0.330f, 1.05f, 0f), arm = floatArrayOf(0.255f, 0.245f), neck = 1.150f, hands = 1.95f,
    orbR = 0.054f, turn = floatArrayOf(TAU, TAU, 0f, 0f), chance = 0.45f, wave = 1, lens = floatArrayOf(6f, 4.6f, 2.8f),
    live = floatArrayOf(0.7f, 0.6f, 0f, 0.8f, 0.8f), hang = 0.05f,
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        L3(p, -0.385f, 0.570f, -0.050f); R3(p, 0.385f, 0.570f, -0.050f); O3(p, 0f, 0.965f + 0.045f * p[F2], -0.180f)
        GG(p, -0.05f, -1f, -0.12f, -1f, 0f, 0f, 0.62f)
        p[F0] = 0.03f * S(34f); p[F1] = 0.03f * S(28f, 2f); p[F2] = 0.05f + 0.03f * S(130f); p[F3] = 0.16f + 0.08f * S(130f)
        if (st == FaceState.LISTENING) { p[F2] = 0.12f; p[F3] = 0.5f; p[S_ROLL] = 0.07f }
        if (st == FaceState.THINKING) {
            p[F0] = 0.34f * S(90f); p[F1] = -0.38f * S(90f, 0.5f); p[F2] = 0.42f; p[F3] = 1f; p[S_PITCH] = 0f; p[S_YAW] = 0f; p[S_ROLL] = 0f
        }
        if (st == FaceState.SPEAKING) {
            p[F3] = 0.6f; val g = S(179f); R3(p, 0.370f, 0.74f + 0.05f * g, -0.210f); GR(p, -0.1f, 0.35f, -0.93f, -0.25f, 0.9f, 0.2f, 0.25f)
        }
        if (st == FaceState.APPROVAL) {
            p[F3] = 0.9f; p[F2] = 0.06f; p[F0] = 0f; p[F1] = 0f; L3(p, -0.290f, 0.75f, -0.260f); R3(p, 0.290f, 0.75f, -0.260f)
            GG(p, -0.25f, 0.30f, -0.92f, 0f, 0.95f, 0.3f, 0.15f)
        }
        if (st == FaceState.ERROR) { p[F0] = 0.14f; p[F1] = -0.10f; p[F3] = 0.3f }
        if (st == FaceState.BANKED) { p[F3] = 0.08f }
        if (st == FaceState.STANDBY) { p[F2] = 0f; p[F3] = 0.02f; p[F0] = 0f; p[F1] = 0f; p[S_PITCH] = -0.16f }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 0) {
                val k = w; p[F2] += (1f - p[F2]) * k; p[F0] += -p[F0] * k + fullTurn(x, 0.7f, 4.0f, 6f, W)
                p[F1] += -p[F1] * k - fullTurn(x, 1.3f, 4.0f, 6f, W); p[F3] += (1.2f - p[F3]) * k; p[S_YAW] *= 1f - k; p[S_ROLL] *= 1f - k
            }
            if (mv == 1) {
                val k = w; val q = sin(x * 2.1f); L3(p, -0.370f, 0.80f + 0.07f * q, -0.265f, k); R3(p, 0.370f, 0.80f - 0.07f * q, -0.265f, k)
                GG(p, -0.15f, 0.25f, -0.95f, 0f, 0.97f, 0.2f, 0.12f, k); p[S_LOOK_X] += (-0.9f * q - p[S_LOOK_X]) * k; p[S_ROLL] += 0.05f * q * k
            }
            if (mv == 2) { val k = w; p[PY] -= 0.012f * k; p[F2] += (0.02f - p[F2]) * k; p[S_PITCH] -= 0.05f * k }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
        p[OY] = 0.965f + 0.045f * p[F2]
    }
}

/** The Prism - the desktop's "prism". */
object PrismPose : CouncilPose(
    off = 1033f, sh = floatArrayOf(0.235f, 1.09f, 0f), arm = floatArrayOf(0.250f, 0.270f), neck = 1.170f, hands = 1f,
    orbR = 0.054f, turn = floatArrayOf(0f, TAU / 11f, 0f, 0f), chance = 0.45f, wave = 1, lens = floatArrayOf(5.4f, 4f, 3.4f),
    live = floatArrayOf(0.8f, 1.4f, 1f, 1.5f, 1.5f),
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        fun spin(k: Float) = around(t, k) * (1f - still)
        p[PY] += 0.045f + 0.014f * S(147f); p[F0] = 0.04f; p[F1] = spin(11f); p[F2] = 0.25f; p[F3] = 0f
        L3(p, -0.300f, 0.660f, -0.120f); R3(p, 0.300f, 0.660f, -0.120f)
        L3(p, -0.165f, 0.800f, -0.290f, o); R3(p, 0.165f, 0.800f, -0.290f, o); O3(p, 0f, 0.865f + 0.010f * S(212f), -0.330f)
        GG(p, -0.15f, -0.95f, -0.25f, -1f, 0f, 0f, 0.25f); GG(p, -0.62f, 0.30f, -0.72f, -0.35f, 0.80f, 0.45f, 0.30f, o)
        if (st == FaceState.LISTENING) { p[F0] = 0.30f; p[F2] = 0.5f }
        if (st == FaceState.THINKING) {
            GG(p, -0.35f, 0.92f, -0.1f, -0.9f, -0.3f, 0.2f, 0.30f); p[F0] = 0.62f; p[F1] = spin(90f); p[F2] = 1.1f; p[S_PITCH] = 0.06f
            p[S_LOOK_Y] = 0.5f; L3(p, -0.125f, 0.92f, -0.290f); R3(p, 0.125f, 0.92f, -0.290f); O3(p, 0f, 1.00f, -0.345f)
        }
        if (st == FaceState.SPEAKING) { p[F0] = 0.22f; p[F2] = 0.6f; R3(p, 0.290f, 0.86f + 0.05f * S(196f), -0.260f, 1f - 0.6f * o) }
        if (st == FaceState.APPROVAL) {
            p[F0] = 0.35f; p[F1] = 0f; p[F2] = 0.8f; L3(p, -0.200f, 0.86f, -0.290f); R3(p, 0.200f, 0.86f, -0.290f)
            GG(p, -0.45f, 0.35f, -0.82f, -0.1f, 0.92f, 0.3f, 0.15f); O3(p, 0f, 0.93f, -0.365f)
        }
        if (st == FaceState.ERROR) { p[F0] = 0f; p[F2] = 0.3f; p[F1] = 0.12f }
        if (st == FaceState.BANKED || st == FaceState.STANDBY) {
            p[F0] = -0.25f; p[F1] = 0f; p[F2] = 0.05f; p[PY] -= 0.035f; L3(p, -0.120f, 0.72f, -0.200f); R3(p, 0.120f, 0.72f, -0.200f)
            O3(p, 0f, 0.80f, -0.270f)
        }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 0) {
                val k = w; p[F0] += (1.15f - p[F0]) * k; p[F1] += 6f / 11f * fullTurn(x, 0f, 5.2f, 5.4f, W); p[F2] += (1.5f - p[F2]) * k; p[F3] += k
                L3(p, -0.430f, 0.93f, -0.160f, k); R3(p, 0.430f, 0.93f, -0.160f, k); GG(p, 0.55f, 0.80f, -0.2f, 0f, 0.3f, -0.95f, 0.02f, k)
                p[S_PITCH] += 0.07f * k; p[PY] += 0.03f * k
            }
            if (mv == 1) { val k = w; p[F2] += (2.4f - p[F2]) * k; p[YAW] += 0.5f * sin(x * 1.6f) * k; p[F0] += 0.25f * k }
            if (mv == 2) { val k = w; p[S_ROLL] += 0.22f * W * (bump(x / 1.7f) - bump((x - 1.7f) / 1.7f)); p[F1] += 0.57f * k; p[F0] -= 0.1f * k }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
    }
}

/** The Knight - the desktop's "knight". */
object KnightPose : CouncilPose(
    off = 1633f, sh = floatArrayOf(0.265f, 1.06f, -0.01f), arm = floatArrayOf(0.260f, 0.250f), neck = 1.180f, hands = 1.3f,
    orbR = 0.054f, turn = floatArrayOf(0f, 0f, 0f, 0f), chance = 0.45f, wave = 0, lens = floatArrayOf(4.4f, 3.4f, 4.6f),
    live = floatArrayOf(0.6f, 0.6f, 0f, 0.5f, 0.5f), both = true,
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        var up = 0f; p[F3] = 1f
        p[SLANT] -= 0.02f; p[S_EYE_L] *= 0.9f; p[S_EYE_R] *= 0.9f
        if (st == FaceState.LISTENING) up = 0.05f
        if (st == FaceState.THINKING) up = 0.03f
        if (st == FaceState.SPEAKING) up = 0.04f + 0.02f * S(212f)
        if (st == FaceState.APPROVAL) up = 0.10f
        if (st == FaceState.STANDBY || st == FaceState.BANKED) p[S_LEAN] -= 0.02f
        for (i in q.indices step 4) if (q[i] == 0f) {
            val w = q[i + 2]; up += (0.92f - up) * w; p[S_EYE_L] += 0.3f * w; p[S_EYE_R] += 0.3f * w; p[GLOW] += 0.4f * w
        }
        p[F0] = up; p[F1] = 0f
        val y = 0.370f + 0.40f * up + 0.05f; val z = -0.330f - 0.05f * up
        L3(p, -0.080f, y + 0.418f, z + 0.022f); R3(p, 0.075f, y + 0.426f, z + 0.012f); GG(p, -0.92f, -0.16f, -0.36f, -0.12f, -0.96f, 0.22f, 0.30f)
        if (up > 0.2f) {
            val k = clamp((up - 0.2f) / 0.4f, 0f, 1f); GG(p, -0.35f, 0.90f, -0.2f, -0.2f, 0f, -0.98f, 0.85f, k)
            L3(p, -0.120f, y + 0.06f, z + 0.115f, k); R3(p, 0.120f, y + 0.12f, z + 0.115f, k)
        }
        if (st == FaceState.SPEAKING) {
            R3(p, 0.260f, 0.83f + 0.06f * S(196f), -0.330f, 0.9f); GR(p, 0.05f, 0.45f, -0.89f, -0.3f, 0.85f, 0.4f, 0.16f)
        }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 1) {
                val k = w; R3(p, 0.205f, 1.420f, -0.190f, k); GR(p, -0.80f, 0.58f, -0.05f, -0.40f, -0.55f, 0.72f, 0.04f, k); p[S_PITCH] += 0.05f * k
            }
            if (mv == 2) {
                val k = w; p[S_YAW] += (0.50f * sin(x * 1.7f) - p[S_YAW]) * k; p[S_LOOK_X] += (0.8f * sin(x * 1.7f + 0.35f) - p[S_LOOK_X]) * k
            }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
        O3(p, 0f, y + 0.100f, z - 0.045f)
    }

    override fun worn(p: FloatArray, it: String) { p[F3] = if (hat(it) && it != "crown") 0f else 1f }
}

/** The Breakwater - the desktop's "breakwater". */
object BreakwaterPose : CouncilPose(
    off = 1501f, sh = floatArrayOf(0.300f, 1.150f, 0f), arm = floatArrayOf(0.275f, 0.265f), neck = 1.245f, hands = 1.34f,
    orbR = 0.054f, turn = floatArrayOf(0f, 0f, 0f, 0f), chance = 0.45f, wave = 1, lens = floatArrayOf(4.6f, 3.4f, 3.6f),
    live = floatArrayOf(1f, 0.9f, 0f, 1f, 1f),
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        // Feet planted, fists low and a little out.
        L3(p, -0.355f, 0.745f, -0.090f); R3(p, 0.355f, 0.745f, -0.090f); GG(p, -0.12f, -0.96f, -0.22f, -0.95f, 0f, -0.25f, 0.82f)
        p[F0] = 0.45f + 0.15f * S(277f); p[F1] = 0f; p[F2] = 0.25f + 0.1f * S(147f); p[SLANT] -= 0.05f; p[S_EYE_L] *= 0.95f; p[S_EYE_R] *= 0.95f
        p[S_PITCH] += 0.02f
        L3(p, -0.185f, 0.930f, -0.305f, o); R3(p, 0.185f, 0.930f, -0.305f, o); GG(p, -0.30f, 0.45f, -0.84f, -0.80f, 0.45f, 0.30f, 0.42f, o)
        O3(p, 0f, 0.985f + 0.010f * S(244f), -0.330f)
        if (st == FaceState.LISTENING) { p[F0] = 0.7f; p[F2] = 0.7f; p[S_LEAN] -= 0.01f }
        if (st == FaceState.THINKING) {
            p[F0] = 1f; p[F2] = 0.8f; R3(p, 0.085f, 1.200f, -0.280f, 1f - o); GR(p, -0.45f, 0.84f, -0.1f, -0.15f, -0.3f, 0.94f, 0.70f, 1f - o)
            L3(p, 0.050f, 0.985f, -0.265f, 1f - o); GL(p, 0.97f, 0.10f, 0f, 0f, 0f, 1f, 0.45f, 1f - o)
        }
        if (st == FaceState.SPEAKING) {
            val g = S(196f); p[F0] = 0.8f; R3(p, 0.330f, 0.950f + 0.05f * g, -0.290f, 1f - o)
            GR(p, 0.05f, 0.50f, -0.86f, -0.35f, 0.80f, 0.48f, 0.16f, 1f - o); p[OY] += 0.02f * g
        }
        if (st == FaceState.APPROVAL) {
            p[F0] = 1f; p[F2] = 1f; p[F1] = 0.8f * (1f - o); L3(p, -0.200f, 1.000f, -0.355f); R3(p, 0.200f, 1.000f, -0.355f)
            GG(p, -0.20f, 0.40f, -0.89f, -0.55f, 0.78f, 0.30f, 0.25f); O3(p, 0f, 1.060f, -0.400f)
        }
        if (st == FaceState.ERROR) { p[F0] = 0.15f; p[F2] = 0.05f }
        if (st == FaceState.STANDBY || st == FaceState.BANKED) {
            p[F0] = 0.06f; p[F2] = 0.03f; L3(p, -0.055f, 0.800f, -0.215f); R3(p, 0.060f, 0.785f, -0.245f)
            GL(p, 0.95f, -0.25f, -0.1f, 0f, 0.1f, 1f, 0.32f); GR(p, -0.95f, -0.25f, -0.1f, 0f, 0.1f, 1f, 0.32f); O3(p, 0f, 0.985f, -0.275f)
        }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 0) {
                val k = w; val q = 0.5f + 0.5f * sin(x * 1.9f - 1.2f); p[F1] += (1f - p[F1]) * k; p[F0] += (1.4f - p[F0]) * k
                p[F2] += (1.2f - p[F2]) * k; val hx = 0.135f + 0.165f * q; val y = 1.045f + 0.06f * q; L3(p, -hx, y, -0.330f, k)
                R3(p, hx, y, -0.330f, k); GG(p, -0.10f, 0.55f, -0.83f, -0.98f, 0f, 0.15f, 0.30f, k); p[S_LOOK_Y] += (-0.4f - p[S_LOOK_Y]) * k
                p[S_PITCH] -= 0.07f * k; p[S_YAW] *= 1f - k; O3(p, 0f, y + 0.02f, -0.350f, k)
            }
            if (mv == 1) {
                val up = W * ease(x / 0.8f) * (1f - ease((x - 1.0f) / 0.36f))
                val hit = W * ease((x - 1.04f) / 0.36f) * (1f - ease((x - 1.5f) / 1.5f)); R3(p, 0.330f, 1.640f, -0.130f, up)
                GR(p, 0f, 1f, 0f, -0.3f, 0f, -0.95f, 0.95f, up); R3(p, 0.240f, 0.640f, -0.260f, hit)
                GR(p, -0.05f, -1f, -0.1f, -1f, 0f, 0f, 0.95f, hit); p[F2] += 1.4f * up; p[F0] += 1.3f * hit
                p[PY] -= 0.012f * W * bump((x - 1.05f) / 0.4f); p[S_LEAN] += 0.07f * up - 0.08f * hit; p[S_PITCH] -= 0.12f * hit
                O3(p, 0.330f, 1.800f, -0.130f, up)
            }
            if (mv == 2) {
                val k = w; L3(p, -0.050f, 1.105f, -0.310f, k); R3(p, 0.070f, 1.030f, -0.330f, k); GG(p, -0.55f, 0.82f, 0f, 0f, 0f, 1f, 0.95f, k)
                p[S_LEAN] -= 0.07f * k; p[S_PITCH] -= 0.08f * k; p[F0] += (1.5f - p[F0]) * k * (0.6f + 0.4f * sin(x * 17f)); p[S_EYE_L] -= 0.2f * k
                p[S_EYE_R] -= 0.2f * k; O3(p, 0f, 1.290f, -0.370f, k)
            }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
    }
}

/** The Keystone - the desktop's "keystone". */
object KeystonePose : CouncilPose(
    off = 1753f, sh = floatArrayOf(0.270f, 1.140f, 0f), arm = floatArrayOf(0.270f, 0.265f), neck = 1.245f, hands = 1.3f,
    orbR = 0.054f, turn = floatArrayOf(TAU, 0f, 0f, 0f), chance = 0.45f, wave = 1, lens = floatArrayOf(4.8f, 4.2f, 3.4f),
    live = floatArrayOf(0.9f, 0.8f, 0f, 1f, 1f),
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        fun spin(k: Float) = around(t, k) * (1f - still)
        p[F3] = 1f; p[F0] = spin(57f); p[F1] = 0.10f + 0.05f * S(130f); p[F2] = 0.015f * S(212f); p[SLANT] -= 0.13f; p[S_BROW] -= 0.15f
        p[S_EYE_L] *= 0.86f; p[S_EYE_R] *= 0.86f
        L3(p, -0.350f, 0.720f, -0.100f); R3(p, 0.350f, 0.720f, -0.100f); GG(p, -0.10f, -0.97f, -0.20f, -1f, 0f, -0.10f, 0.86f)
        R3(p, 0.300f, 0.930f, -0.285f, o); GR(p, -0.50f, 0.22f, -0.84f, 0.10f, 0.96f, 0.25f, 0.30f, o)
        O3(p, 0.300f, 1.080f + 0.012f * S(196f), -0.305f)
        if (st == FaceState.LISTENING) { p[F1] = 0.25f; p[S_YAW] += 0.05f }
        if (st == FaceState.THINKING) {
            p[F0] = spin(130f); p[F1] = 0.55f; L3(p, -0.075f, 1.215f, -0.275f); GL(p, 0.48f, 0.82f, -0.1f, 0.12f, -0.3f, 0.94f, 0.66f)
        }
        if (st == FaceState.SPEAKING) {
            val g = S(171f); p[F1] = 0.3f; L3(p, -0.315f, 0.950f + 0.05f * g, -0.285f); GL(p, -0.05f, 0.45f, -0.89f, 0.32f, 0.84f, 0.44f, 0.16f)
        }
        if (st == FaceState.APPROVAL) {
            p[F1] = 0.5f; L3(p, -0.225f, 0.960f, -0.345f); R3(p, 0.225f, 0.960f, -0.345f); GG(p, -0.20f, 0.28f, -0.94f, 0f, 0.96f, 0.28f, 0.14f)
            O3(p, 0f, 1.040f, -0.400f); p[F2] = 0.30f
        }
        if (st == FaceState.ERROR) { p[F1] = 0f; p[F0] = spin(16f) }
        if (st == FaceState.STANDBY || st == FaceState.BANKED) {
            p[F0] = spin(13f); p[F1] = -0.05f; L3(p, -0.200f, 0.770f, -0.190f); R3(p, 0.200f, 0.770f, -0.190f)
            GG(p, -0.80f, -0.35f, -0.45f, -0.45f, 0f, 0.89f, 0.35f); O3(p, 0f, 0.985f, -0.290f)
        }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 0) {
                val k = w; L3(p, -0.400f, 1.180f, -0.220f, k); R3(p, 0.400f, 1.180f, -0.220f, k)
                GG(p, 0.10f, 0.55f, -0.83f, -0.10f, 0.83f, 0.55f, 0.22f, k); p[F1] += (1.3f - p[F1]) * k; p[F0] += fullTurn(x, 0f, 4.6f, 4.8f, W)
                p[F2] += 0.55f * k; p[S_PITCH] += 0.06f * k; p[S_LOOK_Y] += (0.5f - p[S_LOOK_Y]) * k; O3(p, 0.400f, 1.340f, -0.250f, k)
            }
            if (mv == 1) {
                val k = w; p[F2] += k; L3(p, -0.150f, 1.010f, -0.330f, k); GL(p, 0.55f, 0.25f, -0.80f, 0.1f, 0.95f, 0.3f, 0.15f, k)
                p[S_PITCH] -= 0.15f * k; p[S_LOOK_Y] += (-0.7f - p[S_LOOK_Y]) * k; p[S_YAW] *= 1f - k; p[S_BROW] += 0.5f * k
            }
            if (mv == 2) {
                val up = W * ease(x / 0.9f) * (1f - ease((x - 1.1f) / 0.24f)); val dn = W * ease((x - 1.1f) / 0.24f) * (1f - ease((x - 1.6f) / 1.5f))
                L3(p, -0.330f, 1.100f, -0.260f, up); R3(p, 0.330f, 1.100f, -0.260f, up); GG(p, -0.05f, 0.45f, -0.89f, 0f, 0.89f, 0.45f, 0.30f, up)
                L3(p, -0.340f, 0.640f, -0.200f, dn); R3(p, 0.340f, 0.640f, -0.200f, dn); GG(p, -0.05f, -0.30f, -0.95f, 0f, -0.95f, 0.30f, 0.04f, dn)
                p[F1] += 0.9f * up - 0.25f * dn; p[PY] -= 0.012f * W * bump((x - 1.1f) / 0.35f); p[S_PITCH] -= 0.08f * dn
                O3(p, 0.340f, 0.790f, -0.220f, dn)
            }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
    }

    override fun worn(p: FloatArray, it: String) { p[F3] = if (hat(it)) 0f else 1f }
}

/** The Diver - the desktop's "diver". */
object DiverPose : CouncilPose(
    off = 1999f, sh = floatArrayOf(0.235f, 1.04f, 0f), arm = floatArrayOf(0.265f, 0.255f), neck = 1.170f, hands = 1.45f,
    orbR = 0.042f, turn = floatArrayOf(0f, 1f, 0f, 0f), chance = 0.45f, wave = -1, lens = floatArrayOf(4.4f, 3.2f, 3.4f),
    live = floatArrayOf(1.2f, 1f, 1f, 1.4f, 1.1f),
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        fun spin(k: Float) = around(t, k) * (1f - still)
        val g0 = S(179f)
        L3(p, -0.265f, 0.755f, -0.120f); GL(p, 0.72f, -0.35f, -0.55f, 0.62f, 0f, 0.78f, 0.45f)
        R3(p, 0.315f, 0.840f, -0.215f); GR(p, -0.15f, -0.30f, -0.94f, 0f, -1f, 0.25f, 0.92f)
        p[F0] = 0.22f * g0; p[F1] = spin(225f) / TAU; p[F2] = 0.35f + 0.65f * o; p[S_TIP] += 0.012f * S(114f); p[PY] += 0.010f * S(114f)
        if (st == FaceState.LISTENING) { p[F2] = 0.8f; p[S_LEAN] -= 0.02f }
        if (st == FaceState.THINKING) {
            p[F1] = spin(427f) / TAU; L3(p, -0.085f, 1.135f, -0.330f); GL(p, 0.55f, 0.78f, -0.1f, 0.1f, -0.35f, 0.95f, 0.65f); p[F2] = 0.7f
        }
        if (st == FaceState.SPEAKING) {
            val g = S(212f); L3(p, -0.300f, 0.860f + 0.05f * g, -0.255f); GL(p, -0.05f, 0.40f, -0.91f, 0.35f, 0.85f, 0.30f, 0.20f); p[F0] = 0.35f * g0
        }
        if (st == FaceState.APPROVAL) {
            R3(p, 0.215f, 1.020f, -0.355f); p[F0] = 0.08f * g0; p[F2] = 1.2f; L3(p, -0.205f, 0.860f, -0.310f)
            GL(p, -0.15f, 0.30f, -0.94f, 0f, 0.96f, 0.3f, 0.15f)
        }
        if (st == FaceState.ERROR) { R3(p, 0.325f, 0.765f, -0.170f); p[F2] = 0.15f; p[F0] = 0.1f * g0 }
        if (st == FaceState.STANDBY || st == FaceState.BANKED) {
            R3(p, 0.300f, 0.740f, -0.200f); L3(p, -0.265f, 0.700f, -0.130f); p[F0] = 0.06f * S(98f); p[F2] = 0.10f; p[F1] = spin(100f) / TAU
        }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 0) {
                val k = w; R3(p, 0.330f, 1.310f, -0.300f, k); p[F0] += 0.5f * sin(x * 3.1f) * k; p[F2] += (1.7f - p[F2]) * k
                p[S_YAW] += (0.30f - p[S_YAW]) * k; p[S_PITCH] += 0.07f * k; p[S_LOOK_X] += (0.8f - p[S_LOOK_X]) * k
            }
            if (mv == 1) {
                val k = w; val q = bump((x - 0.8f) / 0.35f) + bump((x - 1.25f) / 0.35f) + bump((x - 1.7f) / 0.35f)
                L3(p, -0.110f, 1.430f - 0.01f * q, -0.375f + 0.045f * q, k); GL(p, 0.42f, 0.78f, 0.10f, 0.05f, -0.10f, 1f, 0.62f, k)
                p[S_PITCH] += 0.012f * q * k; p[S_LOOK_X] *= 1f - k; p[S_BROW] += 0.5f * k; p[S_EYE_L] += 0.15f * k; p[S_EYE_R] += 0.15f * k
            }
            if (mv == 2) {
                val k = w; p[F1] += 2f * fullTurn(x, 0f, 3.2f, 3.4f, W) / TAU; p[S_PITCH] += 0.12f * k; p[S_LOOK_Y] += (0.9f - p[S_LOOK_Y]) * k
                p[S_LOOK_X] += (0.6f - p[S_LOOK_X]) * k; p[PY] += 0.03f * k
            }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
        O3(p, p[HAND_RX] + 0.12f * p[F0], p[HAND_RY] - 0.165f, p[HAND_RZ])
    }
}

/** The Whiz - the desktop's "whiz". */
object WhizPose : CouncilPose(
    off = 2569f, sh = floatArrayOf(0.175f, 1.05f, 0f), arm = floatArrayOf(0.235f, 0.230f), neck = 1.170f, hands = 1.2f,
    orbR = 0.044f, turn = floatArrayOf(0f, 0f, 0f, 0f), chance = 0.7f, wave = 0, lens = floatArrayOf(5f, 3.2f, 3f),
    live = floatArrayOf(1.2f, 1.3f, 0f, 0.8f, 0.8f), both = true,
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        p[F3] = 1f; var y = 0.830f; var z = -0.275f; var out = 0.3f; var dx = 0f; var tap = 0f
        p[F1] = 0f; p[F2] = 0.75f; p[S_PITCH] -= 0.03f; p[S_LOOK_Y] = -0.2f
        if (st == FaceState.LISTENING) { out = 1f; p[F2] = 1f; p[S_LOOK_Y] = 0f; p[S_PITCH] += 0.03f }
        if (st == FaceState.THINKING) {
            y = 0.900f; z = -0.300f; p[F2] = 1.2f; p[S_PITCH] = -0.12f; p[S_LOOK_X] = 0.7f * S(244f); p[S_LOOK_Y] = -0.7f; p[S_BROW] = -0.1f
        }
        if (st == FaceState.SPEAKING) {
            y += 0.035f * S(342f); dx = 0.035f * S(171f); p[S_LOOK_Y] = 0f; p[S_PITCH] += 0.02f; p[S_BROW] += 0.3f; out = 0.6f
        }
        if (st == FaceState.APPROVAL) { y = 0.930f; z = -0.330f; out = 0.7f; p[F2] = 1.1f; p[S_LOOK_Y] = 0f }
        if (st == FaceState.ERROR) { y = 0.770f; out = 0f; p[F2] = 0.12f }
        if (st == FaceState.STANDBY || st == FaceState.BANKED) { y = 0.730f; z = -0.225f; out = 0f; p[F2] = 0.06f }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 0) {
                val k = w; val q = sin(x * 1.75f); out += (1f - out) * k; y += 0.13f * k; z -= 0.03f * k; p[YAW] += 0.30f * q * k
                p[S_YAW] += 0.25f * q * k; p[F2] += (1.5f - p[F2]) * k; p[S_LOOK_X] += (0.8f * q - p[S_LOOK_X]) * k; p[S_EYE_L] += 0.15f * k
                p[S_EYE_R] += 0.15f * k
            }
            if (mv == 1) {
                val k = w; out += (1.3f - out) * k; y += 0.10f * k
                p[PY] += W * (0.055f * bump((x - 0.55f) / 0.5f) + 0.035f * bump((x - 1.1f) / 0.4f)); p[S_BROW] += (1.1f - p[S_BROW]) * k
                p[S_EYE_L] += 0.25f * k; p[S_EYE_R] += 0.25f * k; p[WIDE] += 0.6f * k; p[F2] += (1.6f - p[F2]) * k; p[S_PITCH] += 0.10f * k
                p[S_LOOK_Y] += (0.5f - p[S_LOOK_Y]) * k
            }
            if (mv == 2) {
                val k = w; tap = W * (bump((x - 0.8f) / 0.3f) + bump((x - 1.2f) / 0.3f) + bump((x - 1.6f) / 0.3f)); y += 0.02f * k - 0.012f * tap
                p[F2] *= 1f - 0.8f * k * (1f - ease((x - 1.65f) / 0.2f)) * (0.65f + 0.35f * sin(x * 13f)); p[S_PITCH] -= 0.08f * k
                p[S_LOOK_Y] += (-0.8f - p[S_LOOK_Y]) * k; p[S_BROW] -= 0.2f * k
            }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
        p[F0] = out
        // Both hands keep the sides of the box, so it goes where they go.
        L3(p, dx - 0.150f, y, z); R3(p, dx + 0.150f, y, z); GG(p, -0.10f, 0.42f, -0.90f, -1f, 0.05f, 0.05f, 0.30f)
        if (tap > 0f) GR(p, -0.10f, 0.42f, -0.90f, -1f, 0.05f, 0.05f, 0.30f + 0.5f * tap)
        val a = 0.120f + 0.110f * out; O3(p, dx + 0.085f, y + 0.020f + 0.90f * (a + 0.035f), z - 0.030f + 0.43f * (a + 0.035f))
    }

    override fun worn(p: FloatArray, it: String) { p[F3] = if (hat(it)) 0f else if (it == "phones") 0.45f else if (it == "leafcrown") 0.2f else 1f; p[F1] = if (it == "glasses") 1f else 0f }
}

/** The Moon Herald - the desktop's "moonherald". */
object MoonHeraldPose : CouncilPose(
    off = 2503f, sh = floatArrayOf(0.165f, 1.08f, 0f), arm = floatArrayOf(0.240f, 0.235f), neck = 1.180f, hands = 1.1f,
    orbR = 0.040f, turn = floatArrayOf(1f, TAU, 0f, 0f), chance = 0.45f, wave = 1, lens = floatArrayOf(6.4f, 4.4f, 3.6f),
    live = floatArrayOf(0.8f, 1.2f, 1f, 0.8f, 0.8f), both = true,
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        p[PY] += 0.055f + 0.016f * S(130f); p[F0] = 0f; p[F1] = 0.30f + 0.05f * S(81f); p[F2] = 0.45f + 0.12f * S(147f); p[F3] = 1f
        L3(p, -0.055f, 0.835f, -0.225f); R3(p, 0.060f, 0.820f, -0.250f); GL(p, 0.95f, -0.18f, -0.1f, 0f, 0.15f, 1f, 0.22f)
        GR(p, -0.95f, -0.18f, -0.1f, 0f, 0.15f, 1f, 0.22f)
        L3(p, -0.200f, 0.790f, -0.200f, o); GL(p, 0.35f, -0.80f, -0.45f, 0.9f, 0.1f, 0.3f, 0.25f, o); R3(p, 0.250f, 0.930f, -0.285f, o)
        GR(p, -0.50f, 0.22f, -0.84f, 0.10f, 0.96f, 0.25f, 0.30f, o); O3(p, 0.250f, 1.075f + 0.014f * S(212f), -0.305f)
        if (st == FaceState.LISTENING) { p[F1] = 0.05f; p[F2] = 0.8f }
        if (st == FaceState.THINKING) {
            p[F0] = 0.20f + 0.05f * S(98f); p[F1] = 0.30f + 0.5f * S(57f); p[F2] = 1f; R3(p, 0.095f, 1.140f, -0.290f, 1f - o)
            GR(p, -0.40f, 0.88f, -0.1f, -0.2f, -0.3f, 0.93f, 0.55f, 1f - o)
            O3(p, 0.250f + 0.05f * S(179f, 1.5708f), 1.12f, -0.305f + 0.05f * S(179f))
        }
        if (st == FaceState.SPEAKING) {
            val g = S(196f); L3(p, -0.265f, 0.900f + 0.05f * g, -0.255f); GL(p, -0.15f, 0.45f, -0.88f, 0.3f, 0.85f, 0.4f, 0.12f)
            R3(p, 0.265f, 0.900f - 0.05f * g, -0.255f, 1f - o); GR(p, 0.15f, 0.45f, -0.88f, -0.3f, 0.85f, 0.4f, 0.12f, 1f - o); p[F2] = 0.8f
        }
        if (st == FaceState.APPROVAL) {
            L3(p, -0.185f, 0.910f, -0.320f); R3(p, 0.185f, 0.910f, -0.320f); GG(p, -0.35f, 0.25f, -0.90f, 0f, 0.96f, 0.28f, 0.15f)
            O3(p, 0f, 1.010f, -0.395f); p[F1] = 0f; p[F2] = 1f
        }
        if (st == FaceState.ERROR) { p[F0] = 0.10f; p[F1] = 0.75f; p[F2] = 0.15f }
        if (st == FaceState.BANKED || st == FaceState.STANDBY) {
            p[F0] = 0.14f; p[F1] = 0.9f; p[F2] = 0.10f; p[PY] -= 0.030f; L3(p, -0.055f, 0.790f, -0.215f); R3(p, 0.060f, 0.775f, -0.240f)
            GL(p, 0.95f, -0.18f, -0.1f, 0f, 0.15f, 1f, 0.22f); GR(p, -0.95f, -0.18f, -0.1f, 0f, 0.15f, 1f, 0.22f); O3(p, 0f, 0.960f, -0.300f)
        }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 0) {
                val k = w; p[F0] += -p[F0] * k + fullTurn(x, 0.4f, 5.4f, 6.4f, W) / TAU; p[S_YAW] *= 1f - k; p[F2] += (1f - p[F2]) * k
                p[S_LOOK_X] *= 1f - k
            }
            if (mv == 1) {
                val k = w; L3(p, -0.440f, 0.960f, -0.110f, k); R3(p, 0.440f, 0.960f, -0.110f, k)
                GG(p, 0.80f, 0.45f, -0.35f, 0f, 0.5f, -0.86f, 0.05f, k); p[F2] += (2f - p[F2]) * k; p[S_PITCH] += 0.08f * k; p[PY] += 0.05f * k
                O3(p, 0.480f, 1.130f, -0.150f, k)
            }
            if (mv == 2) { p[F1] += fullTurn(x, 0f, 3.4f, 3.6f, W); p[S_LOOK_Y] += (0.8f - p[S_LOOK_Y]) * w }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
    }

    override fun worn(p: FloatArray, it: String) { if (hat(it)) p[F3] *= 1.06f }
}

/** The Rainmaker - the desktop's "rainmaker". */
object RainmakerPose : CouncilPose(
    off = 2741f, sh = floatArrayOf(0.150f, 1.04f, 0f), arm = floatArrayOf(0.230f, 0.225f), neck = 1.060f, hands = 1.15f,
    orbR = 0.054f, turn = floatArrayOf(0f, 0f, 0f, 0f), chance = 0.7f, wave = -1, lens = floatArrayOf(5f, 4f, 3.4f),
    live = floatArrayOf(1.2f, 1.2f, 0f, 1.3f, 0.8f), orbL = true,
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        var rain = 0.30f; var dark = 0.10f
        p[F3] = 1f; p[F0] = 0f
        R3(p, 0.265f, 0.745f, -0.165f); GR(p, -0.10f, 0f, -1f, -1f, 0f, 0.1f, 0.90f)
        L3(p, -0.185f, 0.745f, -0.150f); GL(p, 0.30f, -0.85f, -0.35f, 0.85f, 0.1f, 0.5f, 0.30f)
        L3(p, -0.225f, 0.870f, -0.265f, o); GL(p, 0.50f, 0.22f, -0.84f, -0.10f, 0.96f, 0.25f, 0.30f, o)
        O3(p, -0.225f, 1.010f + 0.010f * S(228f), -0.285f)
        if (st == FaceState.LISTENING) { rain = 0.05f; dark = 0f }
        if (st == FaceState.THINKING) {
            rain = 0.75f; dark = 0.55f; L3(p, -0.110f, 1.010f, -0.255f, 1f - o); GL(p, 0.55f, 0.75f, -0.2f, 0.1f, -0.3f, 0.95f, 0.6f, 1f - o)
        }
        if (st == FaceState.SPEAKING) {
            val g = S(244f); rain = 0.15f; L3(p, -0.240f, 0.880f + 0.06f * g, -0.235f, 1f - o)
            GL(p, -0.10f, 0.45f, -0.89f, 0.3f, 0.85f, 0.4f, 0.15f, 1f - o); L3(p, -0.225f, 0.870f + 0.03f * g, -0.265f, o); p[OY] += 0.03f * g
        }
        if (st == FaceState.APPROVAL) {
            rain = 0f; dark = 0f; L3(p, -0.130f, 0.890f, -0.310f); GL(p, 0.30f, 0.25f, -0.92f, 0f, 0.96f, 0.28f, 0.15f)
            O3(p, -0.120f, 1.020f, -0.345f)
        }
        if (st == FaceState.ERROR) { rain = 1f; dark = 1f }
        if (st == FaceState.STANDBY || st == FaceState.BANKED) {
            rain = 0f; dark = 0.25f; O3(p, -0.225f, 0.960f, -0.260f); L3(p, -0.225f, 0.820f, -0.245f, o)
        }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 0) {
                val k = w; p[F0] += ease(k * 1.25f - 0.25f); R3(p, 0.215f, 0.960f, -0.270f, k); p[S_PITCH] += 0.10f * k
                p[S_LOOK_Y] += (0.9f - p[S_LOOK_Y]) * k; p[S_LOOK_X] += (0.4f - p[S_LOOK_X]) * k; rain *= 1f - k; dark *= 1f - k; p[WIDE] += 0.6f * k
                p[S_BROW] += 0.4f * k
            }
            if (mv == 1) {
                val k = w; rain += (1f - rain) * k; dark += (1f - dark) * k; p[SLANT] += 0.45f * k; p[S_TIP] += 0.035f * sin(x * 15f) * k
                p[S_BROW] -= 0.4f * k; L3(p, -0.235f, 0.700f, -0.100f, k * (1f - o)); GL(p, 0.05f, -0.95f, -0.2f, 0.9f, 0f, 0.3f, 0.95f, k * (1f - o))
                p[GLOW] += 0.8f * W * (bump((x - 1.1f) / 0.35f) + bump((x - 2.3f) / 0.35f))
            }
            if (mv == 2) {
                val k = w; rain *= 1f - k; dark *= 1f - k; p[PY] += 0.03f * W * (bump(x / 0.7f) + bump((x - 0.8f) / 0.7f)); p[WIDE] += 0.9f * k
                p[S_BROW] += 0.5f * k; p[S_ROLL] += 0.10f * sin(x * 4f) * k
            }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
        p[F1] = rain; p[F2] = dark
    }

    override fun worn(p: FloatArray, it: String) { p[F3] = if (hat(it)) 0f else if (it == "leafcrown" || it == "phones") 0.4f else 1f }
}

/** The Headliner - the desktop's "headliner". */
object HeadlinerPose : CouncilPose(
    off = 2917f, sh = floatArrayOf(0.195f, 1.065f, 0f), arm = floatArrayOf(0.255f, 0.250f), neck = 1.165f, hands = 1.2f,
    orbR = 0.054f, turn = floatArrayOf(0f, 0f, 0f, 0f), chance = 0.7f, wave = -1, lens = floatArrayOf(5.2f, 3.4f, 3f),
    live = floatArrayOf(1.3f, 1.2f, 0f, 0f, 0f),
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        var fret = 0.335f; var tilt = 0f; var str = 0.035f * S(359f); var loud = 0.20f; var up = 0f; var mute = 0f
        p[F3] = 1f; O3(p, 0f, 1.055f, -0.165f)
        if (st == FaceState.LISTENING) { str = 0f; loud = 0.1f }
        if (st == FaceState.THINKING) {
            fret = 0.30f + 0.06f * S(147f); str = 0.02f * S(717f); loud = 0.45f; p[S_PITCH] -= 0.04f; p[S_LOOK_Y] = -0.5f
        }
        if (st == FaceState.SPEAKING) { fret = 0.33f + 0.03f * S(212f); str = 0.055f * S(831f); loud = 0.7f; p[S_PITCH] += 0.02f * S(831f) }
        if (st == FaceState.APPROVAL) { str = 0f; loud = 0.5f; tilt = 0.08f }
        if (st == FaceState.ERROR) { str = 0f; loud = 0f; mute = 1f }
        if (st == FaceState.STANDBY || st == FaceState.BANKED) { str = 0f; loud = 0f; tilt = -0.10f; mute = 1f }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 0) {
                val k = w; tilt += 0.28f * k; fret += (0.30f + 0.075f * sin(x * 5.3f) + 0.02f * sin(x * 11f) - fret) * k
                str += (0.030f * sin(x * 26f) - str) * k; loud += (1.6f - loud) * k; p[S_LEAN] += 0.10f * k; p[S_PITCH] += 0.10f * k
                p[S_ROLL] += 0.08f * sin(x * 2.6f) * k; p[YAW] += 0.20f * sin(x * 1.3f) * k; p[S_BROW] += 0.5f * k; p[WIDE] += 0.4f * k
            }
            if (mv == 1) {
                val k = w; up = W * ease(x / 0.9f) * (1f - ease((x - 1.0f) / 0.22f)); str -= 0.06f * ease((x - 1.1f) / 0.15f) * k
                loud += (1.9f * ease((x - 1.08f) / 0.1f) - loud) * k; tilt += 0.10f * k
                p[S_PITCH] += 0.10f * up - 0.10f * W * bump((x - 1.0f) / 0.6f)
            }
            if (mv == 2) {
                val k = w; p[S_ROLL] += 0.22f * sin(x * 8f) * k; p[S_YAW] += 0.15f * sin(x * 8f + 1f) * k; p[S_PITCH] -= 0.08f * k; loud += 0.4f * k
            }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
        p[F0] = 0f; p[F1] = tilt; p[F2] = loud
        // On the guitar: a runs up the neck, b across the strings (gtrAt in its drawing).
        val a = 0.42f + tilt; val ca = cos(a); val sa = sin(a); val b = 0.012f + str - 0.02f * mute
        R3(p, -0.03f + ca * fret + sa * 0.036f, 0.76f + sa * fret - ca * 0.036f, -0.172f)
        GR(p, 0.25f * ca - 0.30f * sa, 0.25f * sa + 0.30f * ca, -0.92f, -sa, ca, -0.12f, 0.72f)
        L3(p, -0.03f - ca * 0.055f - sa * b, 0.76f - sa * 0.055f + ca * b, -0.268f)
        GL(p, 0.80f, -0.52f, 0.10f, 0.05f, 0.20f, 1f, 0.42f - 0.32f * mute)
        if (up > 0f) { L3(p, -0.400f, 1.480f, -0.120f, up); GL(p, -0.10f, 0.95f, -0.1f, 0.35f, 0f, -0.93f, 0.55f, up) }
    }

    override fun worn(p: FloatArray, it: String) { p[F3] = if (hat(it)) 0f else if (it == "phones" || it == "leafcrown") 0.5f else 1f; p[F0] = if (it == "glasses") 1f else 0f }
}

/** The Olympian - the desktop's "olympian". */
object OlympianPose : CouncilPose(
    off = 3203f, sh = floatArrayOf(0.240f, 1.080f, 0f), arm = floatArrayOf(0.270f, 0.260f), neck = 1.190f, hands = 1.28f,
    orbR = 0.046f, turn = floatArrayOf(0f, 0f, 0f, 0f), chance = 0.45f, wave = -1, lens = floatArrayOf(4.8f, 3.4f, 4f),
    live = floatArrayOf(0.8f, 0.8f, 0f, 1.1f, 0.3f),
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        var lift = 0f
        p[F0] = 0.75f + 0.08f * S(375f) + 0.05f * S(831f) + 0.15f * o; p[F1] = 0.35f + 0.1f * S(114f); p[F3] = 1f
        R3(p, 0.415f, 1.000f, -0.205f); GR(p, -0.05f, 0f, -1f, -1f, 0f, 0.05f, 0.96f)
        L3(p, -0.225f, 0.800f, -0.160f); GL(p, 0.78f, -0.20f, -0.55f, 0.62f, 0f, 0.78f, 0.30f)
        if (st == FaceState.LISTENING) { p[F1] = 0.5f; p[F0] += 0.1f }
        if (st == FaceState.THINKING) {
            p[F0] += 0.2f; p[F1] = 0.9f; p[S_LOOK_Y] = 0.25f; p[S_EYE_L] = 0.78f; p[S_EYE_R] = 0.78f; L3(p, -0.075f, 1.195f, -0.300f)
            GL(p, 0.50f, 0.80f, -0.1f, 0.1f, -0.35f, 0.93f, 0.60f)
        }
        if (st == FaceState.SPEAKING) {
            val g = S(179f); p[F1] = 0.7f; L3(p, -0.320f, 0.930f + 0.06f * g, -0.265f); GL(p, -0.10f, 0.45f, -0.89f, 0.35f, 0.82f, 0.40f, 0.12f)
        }
        if (st == FaceState.APPROVAL) {
            p[F0] += 0.3f; p[F1] = 1f; L3(p, -0.215f, 0.950f, -0.345f); GL(p, 0.05f, 0.30f, -0.95f, 0f, 0.95f, 0.3f, 0.10f)
        }
        if (st == FaceState.ERROR) { p[F0] = 0.25f; p[F1] = 0.1f }
        if (st == FaceState.BANKED || st == FaceState.STANDBY) {
            p[F0] = 0.14f; p[F1] = 0.05f; L3(p, -0.060f, 0.850f, -0.230f); GL(p, 0.95f, -0.20f, -0.1f, 0f, 0.1f, 1f, 0.30f)
        }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 0) {
                val k = w; lift = 0.15f * k; R3(p, 0.430f, 1.150f, -0.215f, k); p[F0] += (1.9f - p[F0]) * k; p[F1] += (1f - p[F1]) * k
                p[S_YAW] += (0.32f - p[S_YAW]) * k; p[S_PITCH] += 0.08f * k; p[S_LOOK_X] += (0.8f - p[S_LOOK_X]) * k
                p[S_LOOK_Y] += (0.5f - p[S_LOOK_Y]) * k
            }
            if (mv == 1) {
                val q = W * ease(x / 0.85f) * (1f - ease((x - 0.88f) / 0.17f)); val a = W * ease((x - 1.02f) / 0.1f) * (1f - ease((x - 1.3f) / 1.6f))
                lift = 0.10f * q; p[HAND_RY] += 0.10f * q; p[F1] += 2f * a; p[F0] += 0.9f * a; p[PY] -= 0.006f * W * bump((x - 1.02f) / 0.3f)
                p[S_PITCH] -= 0.05f * a; p[S_BROW] -= 0.2f * a
            }
            if (mv == 2) {
                val k = w; p[F1] += (2.2f - p[F1]) * k; L3(p, -0.100f, 1.010f, -0.265f, k); GL(p, 0.88f, 0.40f, -0.1f, 0.0f, -0.1f, 1f, 0.10f, k)
                p[S_PITCH] -= 0.09f * k; p[S_LOOK_Y] += (-0.7f - p[S_LOOK_Y]) * k
            }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
        p[F2] = lift
        O3(p, p[HAND_RX] - 0.038f, 1.462f + lift, p[HAND_RZ] - 0.030f)
    }

    override fun worn(p: FloatArray, it: String) { p[F3] = if (hat(it) || it == "leafcrown") 0f else 1f }
}

/** The Vanguard - the desktop's "vanguard". */
object VanguardPose : CouncilPose(
    off = 3649f, sh = floatArrayOf(0.215f, 1.080f, 0f), arm = floatArrayOf(0.255f, 0.250f), neck = 1.190f, hands = 1.15f,
    orbR = 0.054f, turn = floatArrayOf(0f, TAU / 3f, 0f, 0f), chance = 0.45f, wave = 1, lens = floatArrayOf(4.8f, 5f, 3.6f),
    live = floatArrayOf(0.9f, 0.5f, 0.4f, 0.6f, 0.6f),
) {
    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        fun S(k: Float, ph: Float = 0f) = sw * wave(t, k, ph)
        fun spin(k: Float) = around(t, k) * (1f - still)
        p[F0] = 0.10f; p[F1] = spin(36f); p[F2] = 0.45f + 0.1f * S(147f); p[F3] = -1f
        // Above the ring: one hand open at the side, the other flat behind.
        L3(p, -0.090f, 0.905f, 0.165f); GL(p, 0.95f, 0f, 0.1f, 0f, 0.1f, 1f, 0.20f); R3(p, 0.085f, 0.930f, 0.170f)
        GR(p, -0.95f, 0f, 0.1f, 0f, 0.1f, 1f, 0.20f)
        R3(p, 0.265f, 0.985f, -0.260f, o); GR(p, -0.50f, 0.22f, -0.84f, 0.10f, 0.96f, 0.25f, 0.30f, o)
        O3(p, 0.265f, 1.130f + 0.010f * S(196f), -0.280f)
        if (st == FaceState.LISTENING) { p[F0] = 0.3f; p[F2] = 0.8f }
        if (st == FaceState.THINKING) {
            p[F1] = spin(179f); p[F0] = 0.5f; p[F2] = 1f; p[F3] = 0.30f + 1.25f * (0.5f + 0.5f * S(147f)); R3(p, 0.115f, 1.215f, -0.290f, 1f - o)
            GR(p, -0.35f, 0.90f, -0.05f, -0.2f, -0.25f, 0.95f, 0.45f, 1f - o)
        }
        if (st == FaceState.SPEAKING) {
            val g = S(212f); R3(p, 0.275f, 0.990f + 0.045f * g, -0.265f, 1f - o); GR(p, 0.05f, 0.48f, -0.87f, -0.3f, 0.82f, 0.45f, 0.10f, 1f - o)
            L3(p, -0.275f, 0.990f - 0.045f * g, -0.265f, o); GL(p, -0.05f, 0.48f, -0.87f, 0.3f, 0.82f, 0.45f, 0.10f, o); p[F2] = 0.9f
        }
        if (st == FaceState.APPROVAL) {
            p[F0] = 0.45f; p[F2] = 1f; p[F1] = 0f; L3(p, -0.200f, 0.980f, -0.330f); R3(p, 0.200f, 0.980f, -0.330f)
            GG(p, -0.25f, 0.28f, -0.93f, 0f, 0.96f, 0.28f, 0.10f); O3(p, 0f, 1.060f, -0.400f)
        }
        if (st == FaceState.ERROR) { p[F0] = 0f; p[F2] = 0.2f; p[F1] = 0.3f }
        if (st == FaceState.STANDBY || st == FaceState.BANKED) {
            p[F0] = -0.10f; p[F1] = spin(7f); p[F2] = 0.06f; O3(p, 0.265f, 1.085f, -0.260f); R3(p, 0.265f, 0.950f, -0.240f, o)
        }
        fun go(mv: Int, x: Float, w: Float, W: Float) {
            if (mv == 0) {
                val k = w; p[F3] += (-0.3f + 1.98f * bump((x - 0.3f) / 4.1f) - p[F3]) * ease(W); p[F2] += (1f - p[F2]) * k; p[S_YAW] *= 1f - k
            }
            if (mv == 1) {
                val k = w; p[F0] += (1.3f - p[F0]) * k; p[F2] += (1.4f - p[F2]) * k; L3(p, -0.360f, 1.010f, -0.200f, k)
                R3(p, 0.360f, 1.010f, -0.200f, k); GG(p, 0.60f, 0.30f, -0.70f, 0f, -0.90f, -0.40f, 0.04f, k); p[PY] += 0.05f * k
                O3(p, 0.375f, 1.140f, -0.230f, k)
            }
            if (mv == 2) {
                p[F1] += 2f * fullTurn(x, 0f, 3.4f, 3.6f, W); p[F0] += 0.35f * w; p[F2] += 0.5f * w
                p[S_LOOK_X] += (0.7f * sin(x * 3.4f) - p[S_LOOK_X]) * w
            }
        }
        for (i in q.indices step 4) go(q[i].toInt(), q[i + 1], q[i + 2], q[i + 3])
    }
}

/**
 * The owner's own character ([Made]), standing and moving: a line-for-line
 * copy of the desktop's critter-made.js, on the same frame as the fifteen.
 * One of these is made for each mix ([MadeMix]); `CritterMadeTest` checks
 * every number against the desktop's.
 *
 * Its moves are its own three, which it does by itself, then every one there
 * is, so any can be asked for by name.
 */
internal class MadePose(private val d: MadeMix, private val names: List<String> = d.moves + MOVES.keys) : CouncilPose(
    off = 4099f, sh = floatArrayOf(0.198f * d.build[0], 1.072f, 0f), arm = floatArrayOf(0.255f, 0.245f), neck = 1.165f, hands = 1.2f,
    orbR = 0.054f, turn = floatArrayOf(0f, 0f, 0f, 0f), chance = 0.5f, wave = 1,
    lens = FloatArray(names.size) { MOVES.getValue(names[it]).sec }, live = floatArrayOf(1f, 1f, 0f, 1f, 1f), hang = 0.008f,
) {
    private val moves = names.map(MOVES::getValue)
    private val stance = STANCES.getValue(d.stance)
    private val free = if (d.stance == "easy" || d.stance == "proud") 1f else 0f

    override fun stand(p: FloatArray, st: FaceState, t: Float, o: Float, sw: Float, still: Float, q: FloatArray) {
        val out = d.out
        val z = -out * 0.6f
        val B = d.build
        fun W(k: Float) = sw * wave(t, k, 0f)
        p[PY] += 0.6f * (B[2] - 1f)
        stance(p, out)
        // With the orb: over one open hand.
        R3(p, 0.255f + out, 0.865f, -0.270f, o); GR(p, -0.50f, 0.22f, -0.84f, 0.10f, 0.96f, 0.25f, 0.30f, o)
        O3(p, 0.255f + out, 1.005f + 0.010f * W(196f), -0.285f)
        if (st == FaceState.LISTENING) p[S_ROLL] += 0.02f
        if (st == FaceState.THINKING) MOVES.getValue("think").play(p, 0f, 1f - o, 1f, B)
        if (st == FaceState.SPEAKING) {
            val g = W(212f)
            R3(p, 0.285f + out, 0.905f + 0.05f * g, -0.265f, 1f - o); GR(p, 0.05f, 0.45f, -0.89f, -0.35f, 0.85f, 0.35f, 0.14f, 1f - o)
            L3(p, -0.285f - out, 0.890f - 0.05f * g, -0.255f, o + (1f - o) * 0.85f * free)
            GL(p, -0.05f, 0.45f, -0.89f, 0.35f, 0.85f, 0.35f, 0.14f, if (free > 0f) 1f else o)
            p[HAND_RY] += 0.02f * g * o
        }
        if (st == FaceState.APPROVAL) {
            L3(p, -0.205f - out * 0.5f, 0.930f, -0.330f); R3(p, 0.205f + out * 0.5f, 0.930f, -0.330f)
            GG(p, -0.25f, 0.28f, -0.93f, 0f, 0.96f, 0.28f, 0.10f); O3(p, 0f, 1.030f, -0.385f)
        }
        if (st == FaceState.ERROR) { L3(p, -0.245f - out, 0.715f, -0.110f); R3(p, 0.245f + out, 0.715f, -0.110f, 1f - o) }
        if (st == FaceState.STANDBY || st == FaceState.BANKED) {
            L3(p, -0.050f, 0.765f, -0.215f + z * 1.6f); R3(p, 0.050f, 0.750f, -0.245f + z * 1.6f)
            GL(p, 0.95f, -0.25f, -0.1f, 0f, 0.1f, 1f, 0.30f); GR(p, -0.95f, -0.25f, -0.1f, 0f, 0.1f, 1f, 0.30f); O3(p, 0f, 0.915f, -0.280f + z)
        }
        for (i in q.indices step 4) {
            moves[q[i].toInt()].play(p, q[i + 1], q[i + 2], q[i + 3], B)
            O3(p, p[HAND_RX], p[HAND_RY] + 0.14f, p[HAND_RZ] - 0.015f, q[i + 2] * o)
        }
    }

    /** [sec] long. [play]: x seconds in, w how much of it, W how much it may be, B the build (chest, middle, legs, head). */
    class Move(val sec: Float, val play: (p: FloatArray, x: Float, w: Float, W: Float, B: FloatArray) -> Unit)

    companion object {
        /** Every move there is, in jarvis_face_made.MOVES' order. */
        val MOVES: Map<String, Move> = linkedMapOf(
            "wave" to Move(3.2f) { p, x, w, _, _ ->
                val s = 0.06f * sin(x * 8.5f); R3(p, 0.33f + s, 1.27f, -0.22f, w)
                GR(p, 1.6f * s, 0.98f, -0.16f, 0f, -0.16f, -0.98f, 0.05f, w); p[S_ROLL] += 0.09f * w; p[S_YAW] += 0.10f * w
                p[S_BROW] += 0.35f * w
            },
            "bow" to Move(3.2f) { p, _, w, _, _ ->
                p[S_LEAN] -= 0.32f * w; p[S_PITCH] -= 0.18f * w; p[S_EYE_L] *= 1f - 0.5f * w; p[S_EYE_R] *= 1f - 0.5f * w
                R3(p, 0.03f, 0.95f, -0.225f, w); GR(p, -1f, 0.15f, 0f, 0f, 0f, 1f, 0.08f, w); L3(p, -0.36f, 0.82f, 0.06f, w)
                GL(p, -0.45f, -0.80f, -0.2f, 0.5f, -0.2f, -0.9f, 0.10f, w)
            },
            "salute" to Move(3f) { p, _, w, _, B ->
                R3(p, 0.185f * (0.6f + 0.4f * B[3]), 1.21f + 0.235f * B[3], -0.205f, w)
                GR(p, -0.80f, 0.58f, -0.05f, -0.40f, -0.55f, 0.72f, 0.04f, w); p[S_PITCH] += 0.05f * w; p[S_YAW] *= 1f - w
                p[S_ROLL] *= 1f - w
            },
            "stretch" to Move(4.2f) { p, x, w, _, _ ->
                L3(p, -0.20f, 1.60f, -0.02f, w); R3(p, 0.20f, 1.62f, -0.02f, w); GG(p, -0.25f, 0.95f, 0f, 0.1f, 0.1f, -1f, 0.30f, w)
                p[S_PITCH] += 0.16f * w; p[S_LEAN] += 0.05f * w; p[S_ROLL] += 0.10f * sin(x * 1.5f) * w
                p[S_TIP] += 0.05f * sin(x * 1.5f) * w; p[S_EYE_L] *= 1f - 0.75f * w; p[S_EYE_R] *= 1f - 0.75f * w; p[PY] += 0.010f * w
            },
            "look" to Move(4.6f) { p, x, w, _, B ->
                val q = sin(x * 1.6f - 0.3f); p[S_YAW] += (0.52f * q - p[S_YAW]) * w
                p[S_LOOK_X] += (0.9f * sin(x * 1.6f) - p[S_LOOK_X]) * w; p[YAW] += 0.16f * q * w; p[S_BROW] += 0.3f * w
                R3(p, 0.178f, 1.225f + 0.235f * B[3], -0.215f - 0.02f * (B[3] - 1f), w)
                GR(p, -0.90f, 0.30f, -0.12f, -0.10f, -0.80f, 0.55f, 0.06f, w)
            },
            "shrug" to Move(2.8f) { p, _, w, _, _ ->
                L3(p, -0.36f, 0.98f, -0.20f, w); R3(p, 0.36f, 0.98f, -0.20f, w); GG(p, 0.55f, 0.30f, -0.75f, 0f, 0.95f, 0.25f, 0.10f, w)
                p[S_ROLL] += 0.16f * w; p[S_BROW] += 0.7f * w; p[PY] += 0.012f * w; p[S_PITCH] -= 0.02f * w
            },
            "dance" to Move(5.6f) { p, x, w, _, _ ->
                val a = sin(x * 5.6f); val b = abs(a); p[PX] += 0.035f * a * w; p[PY] += (0.018f * b - 0.008f) * w
                p[S_TIP] += 0.055f * a * w; p[S_ROLL] -= 0.10f * a * w; p[YAW] += 0.14f * sin(x * 2.8f) * w
                L3(p, -0.27f, 0.98f + 0.09f * a, -0.24f, w); R3(p, 0.27f, 0.98f - 0.09f * a, -0.24f, w)
                GG(p, -0.25f, 0.70f, -0.66f, -0.9f, 0f, 0.3f, 0.75f, w); p[WIDE] += 0.6f * w; p[S_BROW] += 0.3f * w
            },
            "hop" to Move(2.4f) { p, x, w, W, _ ->
                val k = W * (bump((x - 0.35f) / 0.62f) + 0.7f * bump((x - 1.02f) / 0.54f)); p[PY] += 0.10f * k; p[S_LEAN] -= 0.03f * k
                L3(p, -0.30f, 0.92f + 0.22f * k, -0.16f, w); R3(p, 0.30f, 0.92f + 0.22f * k, -0.16f, w)
                GG(p, 0.25f, 0.30f - k, -0.85f, -0.6f, 0.5f, 0.3f, 0.30f, w); p[S_EYE_L] += 0.15f * k; p[S_EYE_R] += 0.15f * k
                p[WIDE] += 0.6f * w; p[S_BROW] += 0.6f * w
            },
            "spin" to Move(3f) { p, x, w, W, _ ->
                p[YAW] += fullTurn(x, 0.35f, 2.3f, 3f, W); p[PY] += 0.012f * w; L3(p, -0.36f, 0.80f, -0.08f, w)
                R3(p, 0.36f, 0.80f, -0.08f, w); GG(p, 0.55f, -0.70f, -0.35f, 0.2f, -0.4f, -0.9f, 0.10f, w)
            },
            "heart" to Move(3.6f) { p, _, w, _, _ ->
                R3(p, -0.035f, 1.015f, -0.232f, w); GR(p, -0.96f, 0.22f, 0.05f, -0.05f, -0.05f, 1f, 0.08f, w); p[S_PITCH] -= 0.09f * w
                p[S_ROLL] += 0.10f * w; p[S_EYE_L] *= 1f - 0.35f * w; p[S_EYE_R] *= 1f - 0.35f * w; p[WIDE] += 0.3f * w
            },
            "think" to Move(4f) { p, _, w, _, B ->
                R3(p, 0.075f, 1.205f - 0.03f * (B[3] - 1f), -0.245f * (0.5f + 0.5f * B[3]), w)
                GR(p, -0.45f, 0.85f, 0.30f, -0.15f, -0.35f, 1f, 0.72f, w); L3(p, 0.045f, 0.925f, -0.235f, w)
                GL(p, 1f, 0.12f, 0f, 0f, 0f, 1f, 0.25f, w); p[S_YAW] += (0.18f - p[S_YAW]) * w; p[S_PITCH] += 0.06f * w
                p[S_LOOK_X] += (0.6f - p[S_LOOK_X]) * w; p[S_LOOK_Y] += (0.8f - p[S_LOOK_Y]) * w; p[S_BROW] += 0.2f * w
            },
            "clap" to Move(3f) { p, x, w, _, _ ->
                val k = 0.5f + 0.5f * cos(x * 13f); L3(p, -0.040f - 0.075f * k, 1.03f, -0.330f, w)
                R3(p, 0.040f + 0.075f * k, 1.03f, -0.330f, w); GG(p, -0.10f, 0.80f, -0.55f, -0.98f, 0f, 0.1f, 0.08f, w)
                p[WIDE] += 0.7f * w; p[S_BROW] += 0.4f * w; p[S_PITCH] += 0.02f * sin(x * 13f) * w
            },
            "flex" to Move(3.6f) { p, x, w, _, _ ->
                L3(p, -0.36f, 1.38f, -0.10f, w); R3(p, 0.36f, 1.38f, -0.10f, w); GG(p, -0.35f, 0.90f, 0f, -0.9f, -0.3f, 0.2f, 0.95f, w)
                p[S_YAW] += 0.30f * sin(x * 1.7f) * w; p[WIDE] += 0.5f * w; p[S_BROW] += 0.3f * w; p[S_LEAN] += 0.02f * w
            },
            "nod" to Move(2.4f) { p, x, w, _, _ ->
                p[S_PITCH] -= 0.13f * bump(((x - 0.2f) % 0.8f) / 0.8f) * w; p[S_BROW] += 0.3f * w; p[WIDE] += 0.4f * w
            },
        )

        /** How it stands when nothing else is going on. `out`: how far wide sleeves and middles push the arms. */
        val STANCES: Map<String, (FloatArray, Float) -> Unit> = linkedMapOf(
            "easy" to { p, out ->
                L3(p, -0.265f - out, 0.700f, -0.075f); R3(p, 0.265f + out, 0.700f, -0.075f)
                GL(p, 0.10f, -0.97f, -0.20f, 0.96f, 0f, -0.2f, 0.30f); GR(p, -0.10f, -0.97f, -0.20f, -0.96f, 0f, -0.2f, 0.30f)
            },
            "calm" to { p, out ->
                val z = -out * 0.6f; L3(p, -0.050f, 0.770f, -0.215f + z * 1.6f); R3(p, 0.050f, 0.755f, -0.245f + z * 1.6f)
                GL(p, 0.95f, -0.25f, -0.1f, 0f, 0.1f, 1f, 0.30f); GR(p, -0.95f, -0.25f, -0.1f, 0f, 0.1f, 1f, 0.30f)
            },
            "proud" to { p, out ->
                L3(p, -0.205f - out * 0.8f, 0.800f, -0.100f); R3(p, 0.205f + out * 0.8f, 0.800f, -0.100f)
                GL(p, 0.80f, -0.25f, -0.45f, 0.45f, 0f, 0.88f, 0.55f); GR(p, -0.80f, -0.25f, -0.45f, -0.45f, 0f, 0.88f, 0.55f)
                p[S_PITCH] += 0.03f
            },
            "formal" to { p, out ->
                L3(p, -0.070f - out * 0.3f, 0.760f, 0.190f + out); R3(p, 0.070f + out * 0.3f, 0.745f, 0.205f + out)
                GL(p, 0.90f, -0.35f, 0.1f, 0f, 0f, -1f, 0.40f); GR(p, -0.90f, -0.35f, 0.1f, 0f, 0f, -1f, 0.40f)
            },
            "crossed" to { p, out ->
                val z = -out * 0.6f; L3(p, 0.125f, 0.955f, -0.200f + z); R3(p, -0.130f, 0.985f, -0.232f + z)
                GL(p, 0.93f, 0.22f, 0.30f, -0.2f, -0.1f, 0.97f, 0.20f); GR(p, -0.93f, 0.22f, 0.30f, 0.2f, -0.1f, 0.97f, 0.20f)
            },
            "shy" to { p, out ->
                val z = -out * 0.6f; L3(p, -0.030f, 0.800f, -0.240f + z * 1.5f); R3(p, 0.035f, 0.835f, -0.262f + z * 1.5f)
                GL(p, 0.75f, 0.50f, -0.2f, 0.2f, -0.1f, 0.97f, 0.60f); GR(p, -0.75f, 0.30f, -0.2f, -0.2f, -0.1f, 0.97f, 0.55f)
                p[S_PITCH] -= 0.07f; p[S_ROLL] += 0.07f; p[S_LOOK_Y] -= 0.2f
            },
        )
    }
}
