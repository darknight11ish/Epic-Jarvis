package com.jarvis.client.face

import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.round
import kotlin.math.sin
import kotlin.math.sqrt
import kotlin.math.floor as floorOf
import com.jarvis.client.face.CouncilPose.Companion as Body

/**
 * Moving to the music you play (the owner, 2026-12-24): a line-for-line copy of
 * the desktop's critter-music.js, which says how it works and why it runs after
 * the pose has eased. `MusicMovesTest` checks every number here against the
 * desktop's (tools/gen_music_golden.py).
 *
 * It hears nothing itself: the beat comes from MusicEar.kt, as a speed and the
 * time of one beat, never sound.
 */
object MusicMoves {
    private const val PI = kotlin.math.PI.toFloat()
    private const val TAU = CritterPose.TAU_F
    /** A beat count starts over here: every pattern below repeats within it, and a Float stays exact. */
    private const val WRAP = 4096.0

    private fun S(x: Float) = sin(x)
    private fun K(x: Float) = cos(x)
    private fun floor(x: Float): Int = floorOf(x).toInt()
    private fun mod(n: Int, k: Int) = ((n % k) + k) % k
    private fun hypot3(x: Float, y: Float, z: Float) = sqrt(x * x + y * y + z * z)
    private fun cl(x: Float, a: Float, b: Float) = min(b, max(a, x))
    private fun ease(x0: Float): Float { val x = cl(x0, 0f, 1f); return x * x * (3f - 2f * x) }

    // In the air between beats, down on the beat. p: how far through the beat.
    private fun lift(p: Float) = max(0f, S(PI * cl((p - 0.36f) / 0.64f, 0f, 1f))).pow(1.15f)
    // The give in the knees just after a beat.
    private fun down(p: Float) = ease(p / 0.14f) * (1f - ease((p - 0.14f) / 0.62f))
    private fun nod(p: Float) = 0.5f + 0.5f * K(TAU * p)
    private fun hit(p: Float) = exp(-p * 5f) * ease(p / 0.04f) + (1f - ease(p / 0.04f)) * exp(-5f)
    // Side to side: -1 on even beats, 1 on odd ones, staying a moment at each.
    private fun side(b: Float): Float { val n = floor(b); val q = ease((b - n - 0.30f) / 0.70f); return (if (mod(n, 2) == 1) 1f else -1f) * (1f - 2f * q) }

    /** Where in the song: [b] beats since it began (it is beat [n], and [p] of the way to the next), [e] how lively it is (0..1). */
    class Beat(val b: Float, val bpm: Float, val e: Float) {
        val n = floor(b)
        val p = b - n
        val hit = hit(p)
    }
    fun beat(b: Double, bpm: Float, e: Float) = Beat((b - WRAP * floorOf(b / WRAP)).toFloat(), bpm, e)
    /** Half as many beats, for the heavy and the slow. */
    private fun half(m: Beat) = Beat(m.b / 2f, m.bpm / 2f, m.e)

    /**
     * A pose under the names the poses use: the character's own numbers where
     * [CouncilPose] keeps them, then its head, eyes and look, where the body is
     * over its feet, and the feet.
     */
    internal class MusicPose(val a: FloatArray) {
        var yaw: Float get() = a[CouncilSlot.YAW]; set(v) { a[CouncilSlot.YAW] = v }
        var wide: Float get() = a[CouncilSlot.WIDE]; set(v) { a[CouncilSlot.WIDE] = v }
        var glow: Float get() = a[CouncilSlot.GLOW]; set(v) { a[CouncilSlot.GLOW] = v }
        var f0: Float get() = a[CouncilSlot.F0]; set(v) { a[CouncilSlot.F0] = v }
        var f1: Float get() = a[CouncilSlot.F0 + 1]; set(v) { a[CouncilSlot.F0 + 1] = v }
        var f2: Float get() = a[CouncilSlot.F0 + 2]; set(v) { a[CouncilSlot.F0 + 2] = v }
        var f3: Float get() = a[CouncilSlot.F0 + 3]; set(v) { a[CouncilSlot.F0 + 3] = v }
        val Rx: Float get() = a[CouncilSlot.HAND_R]
        val Ry: Float get() = a[CouncilSlot.HAND_R + 1]
        val Rz: Float get() = a[CouncilSlot.HAND_R + 2]
        var hy: Float get() = a[HY]; set(v) { a[HY] = v }
        var hp: Float get() = a[HY + 1]; set(v) { a[HY + 1] = v }
        var hr: Float get() = a[HY + 2]; set(v) { a[HY + 2] = v }
        var ln: Float get() = a[HY + 3]; set(v) { a[HY + 3] = v }
        var rl: Float get() = a[HY + 4]; set(v) { a[HY + 4] = v }
        var eL: Float get() = a[HY + 5]; set(v) { a[HY + 5] = v }
        var eR: Float get() = a[HY + 6]; set(v) { a[HY + 6] = v }
        var br: Float get() = a[HY + 7]; set(v) { a[HY + 7] = v }
        var lx: Float get() = a[HY + 8]; set(v) { a[HY + 8] = v }
        var ly: Float get() = a[HY + 9]; set(v) { a[HY + 9] = v }
        var Dx: Float get() = a[CouncilSlot.DX]; set(v) { a[CouncilSlot.DX] = v }
        var Dy: Float get() = a[CouncilSlot.DX + 1]; set(v) { a[CouncilSlot.DX + 1] = v }
        var Dz: Float get() = a[CouncilSlot.DX + 2]; set(v) { a[CouncilSlot.DX + 2] = v }
        var away: Float get() = a[CouncilSlot.AWAY]; set(v) { a[CouncilSlot.AWAY] = v }
        var fLy: Float get() = a[CouncilSlot.FOOT_L + 1]; set(v) { a[CouncilSlot.FOOT_L + 1] = v }
        var fRy: Float get() = a[CouncilSlot.FOOT_R + 1]; set(v) { a[CouncilSlot.FOOT_R + 1] = v }
    }
    private const val HY = CouncilSlot.MUSIC
    private const val ALL = HY + 10

    private fun L3(P: MusicPose, x: Float, y: Float, z: Float) = Body.L3(P.a, x, y, z)
    private fun R3(P: MusicPose, x: Float, y: Float, z: Float) = Body.R3(P.a, x, y, z)
    private fun O3(P: MusicPose, x: Float, y: Float, z: Float) = Body.O3(P.a, x, y, z)
    private fun GL(P: MusicPose, fx: Float, fy: Float, fz: Float, nx: Float, ny: Float, nz: Float, c: Float) = Body.GL(P.a, fx, fy, fz, nx, ny, nz, c)
    private fun GR(P: MusicPose, fx: Float, fy: Float, fz: Float, nx: Float, ny: Float, nz: Float, c: Float) = Body.GR(P.a, fx, fy, fz, nx, ny, nz, c)
    private fun GG(P: MusicPose, fx: Float, fy: Float, fz: Float, nx: Float, ny: Float, nz: Float, c: Float) = Body.GG(P.a, fx, fy, fz, nx, ny, nz, c)
    private fun foot(P: MusicPose, at: Int, y: Float, toe: Float, x: Float) { P.a[at] = x; P.a[at + 1] = y; P.a[at + 2] = 0f; P.a[at + 3] = toe }
    private fun footL(P: MusicPose, y: Float, toe: Float = 0f, x: Float = 0f) = foot(P, CouncilSlot.FOOT_L, y, toe, x)
    private fun footR(P: MusicPose, y: Float, toe: Float = 0f, x: Float = 0f) = foot(P, CouncilSlot.FOOT_R, y, toe, x)

    /** Steps from foot to foot: [sx] how far over, [h] how high a foot goes, [dip] how deep the knees give. */
    private fun steps(P: MusicPose, m: Beat, sx: Float, h: Float, dip: Float, out: Float) {
        val a = side(m.b)
        val u = lift(m.p)
        val left = mod(m.n, 2) == 1
        P.Dx = sx * a; P.Dy = -dip * down(m.p); P.Dz = 0f
        footL(P, if (left) h * u else 0f, if (left) 0.12f * u else 0f, -out); footR(P, if (left) 0f else h * u, if (left) 0f else 0.12f * u, out)
        P.rl += -0.35f * sx * a; P.hr += 0.5f * sx * a
    }
    private fun tap(P: MusicPose, m: Beat, right: Boolean, k: Float, head: Float, every: Int) {
        val q = if (every > 1) m.b / every - floor(m.b / every) else m.p
        if (right) footR(P, 0f, k * lift(q)) else footL(P, 0f, k * lift(q))
        P.hp -= head * nod(q) * (0.5f + 0.5f * m.e); P.Dy = -0.006f * down(q)
    }
    /** One full turn in the last part of a phrase, starting and ending at rest. [q]: how far through the phrase. */
    private fun spin(q: Float, from: Float): Float { val a = TAU * ease((q - from) / (1f - from)); return if (a > PI) a - TAU else a }

    /* How the hands go on each instrument (critters/wear/band.sksl takes its place from the hands). */
    private fun fiddle(P: MusicPose, m: Beat, y: Float) {
        val s = side(m.b)
        val k = 0.5f + 0.5f * s
        R3(P, 0.325f, y - 0.005f, -0.355f)
        GR(P, -0.55f, 0.72f, 0.42f, -0.45f, 0.15f, -0.88f, 0.62f)
        val n = hypot3(0.80f, 0.42f, 0.30f)
        val u = (0.130f + 0.190f * k) / n
        L3(P, 0.130f - 0.80f * u, y + 0.040f - 0.42f * u + 0.012f, -0.315f - 0.30f * u)
        GL(P, 0.62f, 0.20f, -0.75f, 0.45f, -0.75f, 0.30f, 0.55f)
        P.hr += 0.13f
        P.hy += 0.20f
        P.hp -= 0.06f
        P.lx = 0.6f
        P.ly = -0.5f
        P.eL *= 0.7f
        P.eR *= 0.7f
        P.Dx = 0.020f * S(PI * m.b / 2f)
        P.rl -= 0.02f * S(PI * m.b / 2f)
        footL(P, 0f, 0.22f * lift(m.p))
        O3(P, -0.42f, 1.30f + 0.02f * m.hit, -0.05f)
    }

    private fun pipe(P: MusicPose, m: Beat, neck: Float) {
        val y = neck + 0.14f
        val i = mod(m.n, 4)
        val sw = S(PI * m.b / 2f)
        val up = 0.22f * lift(m.p)
        L3(P, -0.040f, y - 0.150f, -0.318f)
        R3(P, 0.040f, y - 0.245f, -0.352f)
        GL(P, 0.93f, 0.10f, -0.35f, 0.35f, 0f, 0.93f, 0.30f + (if (i % 2 == 1) up else 0f))
        GR(P, -0.93f, 0.10f, -0.35f, -0.35f, 0f, 0.93f, 0.30f + (if (i % 2 == 1) 0f else up))
        P.hp -= 0.05f
        P.eL *= 0.45f
        P.eR *= 0.45f
        P.wide = -0.6f
        P.rl += 0.025f * sw
        P.Dx = 0.022f * sw
        P.away = 1f
        O3(P, 0.36f, 1.40f + 0.02f * m.hit, -0.08f)
        footR(P, 0f, 0.22f * lift(m.p))
    }

    private fun squeeze(P: MusicPose, m: Beat, y: Float) {
        val u = 0.5f - 0.5f * K(PI * m.b / 2f)
        val x = 0.105f + 0.125f * u
        L3(P, -x, y + 0.015f * u, -0.300f)
        R3(P, x, y + 0.015f * u, -0.300f)
        GL(P, 0.25f, 0.10f, -0.96f, 0.96f, 0f, 0.25f, 0.45f + 0.15f * m.hit)
        GR(P, -0.25f, 0.10f, -0.96f, -0.96f, 0f, 0.25f, 0.45f + 0.15f * m.hit)
        P.hr += 0.05f * side(m.b)
        P.rl += 0.02f * side(m.b)
        P.hp -= 0.04f * nod(m.p)
        footL(P, 0f, 0.40f * lift(m.p))
        P.Dy = -0.008f * down(m.p)
    }

    private fun lyre(P: MusicPose, m: Beat) {
        val pl = max(ease((m.p - 0.45f) / 0.5f), 1f - ease(m.p / 0.2f))
        R3(P, 0.165f, 0.945f, -0.330f)
        GR(P, -0.55f, 0.55f, -0.62f, -0.80f, -0.20f, 0.55f, 0.62f)
        L3(P, -0.125f + 0.110f * pl, 1.080f + 0.03f * side(m.b), -0.395f)
        GL(P, 0.80f, 0.25f, -0.35f, 0.35f, -0.10f, 0.93f, 0.35f + 0.25f * pl)
        P.away = 1f
        P.hy = 0.10f
        P.hp -= 0.07f
        P.lx = 0.2f
        P.ly = -0.6f
        P.Dx = 0.018f * S(PI * m.b / 2f)
        P.rl -= 0.02f * S(PI * m.b / 2f)
        footL(P, 0f, 0.24f * lift(m.p))
        P.f1 = 0.5f + 0.7f * m.hit
        O3(P, 0.44f, 1.40f + 0.02f * m.hit, -0.05f)
    }

    private fun guitar(P: MusicPose, m: Beat, tilt: Float) {
        val str = 0.050f * K(PI * m.b * (if (m.bpm < 80f) 1f else 2f))
        val n = mod(floor(m.b / 4), 4)
        val was = FRET[(n + 3) % 4]
        val fr = was + (FRET[n] - was) * ease((m.b / 4f - floor(m.b / 4f)) * 10f)
        val a = 0.42f + tilt
        val ca = K(a)
        val sa = S(a)
        P.f1 = tilt
        P.f2 = 0.45f + 1.1f * m.hit * (0.5f + 0.5f * m.e)
        R3(P, -0.03f + ca * fr + sa * 0.036f, 0.76f + sa * fr - ca * 0.036f, -0.172f)
        GR(P, 0.25f * ca - 0.30f * sa, 0.25f * sa + 0.30f * ca, -0.92f, -sa, ca, -0.12f, 0.72f)
        val b = 0.012f + str
        L3(P, -0.03f - ca * 0.055f - sa * b, 0.76f - sa * 0.055f + ca * b, -0.268f)
        GL(P, 0.80f, -0.52f, 0.10f, 0.05f, 0.20f, 1f, 0.42f)
    }

    private val FRET = floatArrayOf(0.34f, 0.27f, 0.30f, 0.24f)
    private val MEL = floatArrayOf(0f, 0.5f, 0.8f, 0.35f, 1f, 0.6f, 0.2f, 0.7f)
    // The Vanguard's poses: left hand, right hand, turn, tilt. Each is held and the next snapped to.
    private val SNAP = arrayOf(
        floatArrayOf(-0.46f, 1.16f, -0.14f, 0.24f, 0.88f, -0.30f, 0.18f, 0.07f), floatArrayOf(-0.30f, 0.82f, -0.28f, 0.46f, 1.16f, -0.14f, -0.18f, -0.07f),
        floatArrayOf(-0.36f, 1.36f, -0.18f, 0.36f, 1.36f, -0.18f, 0f, 0f), floatArrayOf(-0.20f, 0.98f, -0.34f, 0.20f, 0.98f, -0.34f, 0f, 0.10f),
    )

    /**
     * One character's own way. [tap] leaves the hands to what they were doing.
     * [inst]: an instrument drawn over it (the others play what they already
     * hold). [spin]: beats in a phrase, and where in it the turn starts.
     * [notch]: a turning part that moves on by one of its own repeats every
     * beat, and how quickly (play, dance).
     */
    internal class How(
        val tap: (MusicPose, Beat) -> Unit,
        val play: (MusicPose, Beat) -> Unit,
        val dance: (MusicPose, Beat) -> Unit,
        val inst: String? = null,
        val spin: FloatArray? = null,
        val notch: FloatArray? = null,
    )
    internal val HOW: Map<String, How> = mapOf(
        "steward" to How(
            tap = { P, m -> tap(P, m, true, 0.34f, 0.03f, 1) },
            play = { P, m ->
                fiddle(P, m, 1.135f)
            },
            dance = { P, m ->
                steps(P, m, 0.050f, 0.045f, 0.014f, 0.012f)
                val a = side(m.b)
                P.yaw += 0.10f * a
                L3(P, -0.100f, 0.760f, 0.170f)
                GL(P, 0.85f, -0.35f, 0.2f, 0f, 0f, -1f, 0.45f)
                R3(P, 0.290f + 0.02f * a, 0.930f + 0.02f * m.hit, -0.270f)
                GR(P, 0.20f, 0.35f, -0.91f, -0.2f, 0.92f, 0.33f, 0.12f)
                P.hp += 0.03f
            }, inst = "fiddle",
        ),
        "archivist" to How(
            tap = { P, m -> tap(P, m, false, 0.30f, 0.04f, 1) },
            play = { P, m ->
                pipe(P, m, 1.195f)
                P.f2 = 0f
            },
            dance = { P, m ->
                val h = half(m)
                steps(P, h, 0.055f, 0.030f, 0.014f, 0f)
                P.f0 = 0f
                P.f1 = 0.55f
                P.f2 = 0f
                L3(P, -0.070f, 0.905f, -0.318f)
                R3(P, 0.070f, 0.905f, -0.318f)
                GG(P, -0.62f, 0.55f, -0.35f, -0.35f, 0.1f, 0.93f, 0.20f)
                O3(P, 0.30f, 1.36f + 0.02f * m.hit, -0.10f)
                P.yaw += 0.30f * S(PI * h.b)
                P.eL *= 0.55f
                P.eR *= 0.55f
                P.hp -= 0.05f
            }, inst = "pipe",
        ),
        "navigator" to How(
            tap = { P, m -> tap(P, m, false, 0.42f, 0.05f, 1) },
            play = { P, m ->
                squeeze(P, m, 0.925f)
                O3(P, 0.40f, 1.30f + 0.015f * m.hit, -0.04f)
                P.f3 = 0.5f + 0.5f * m.hit
            },
            dance = { P, m ->
                steps(P, m, 0.055f, 0.075f, 0.030f, 0.010f)
                val a = side(m.b)
                L3(P, -0.480f, 1.150f - 0.05f * a, -0.130f)
                R3(P, 0.480f, 1.150f + 0.05f * a, -0.130f)
                GL(P, -0.80f, 0.55f, -0.2f, 0f, 0.3f, -0.95f, 0.10f + 0.55f * m.hit)
                GR(P, 0.80f, 0.55f, -0.2f, 0f, 0.3f, -0.95f, 0.10f + 0.55f * m.hit)
                O3(P, 0.37f, 1.52f, 0.02f)
                P.f3 = 0.4f + 0.8f * m.hit
                P.wide += 0.3f
            }, inst = "squeezebox", spin = floatArrayOf(8f, 0.70f),
        ),
        "oracle" to How(
            tap = { P, m -> tap(P, m, true, 0.22f, 0.03f, 2); P.f2 += 0.22f * lift(m.p) },
            play = { P, m ->
                val odd = mod(m.n, 2) == 1
                val q = if (odd) m.p else 1f
                val c = if (odd) 1f - ease(m.p / 0.55f) else ease((m.p - 0.25f) / 0.72f)
                val x = 0.235f - 0.125f * c
                val h = if (odd) m.hit else 0f
                L3(P, -x, 0.900f, -0.330f)
                R3(P, x, 0.900f, -0.330f)
                GG(P, -0.12f, 0.12f, -0.98f, -0.98f, 0f, 0.12f, 0.92f)
                P.f2 = 0.10f + 0.55f * lift(m.p)
                P.f3 = 0.35f + 0.9f * h
                footR(P, 0.030f * (if (odd) lift(m.p) else 0f))
                P.Dy = -0.012f * down(q)
                P.f0 = 0.10f * side(m.b)
                P.f1 = -0.10f * side(m.b)
                O3(P, 0f, 0.965f + 0.045f * P.f2, -0.180f)
            },
            dance = { P, m ->
                val h = half(m)
                steps(P, h, 0.040f, 0.080f, 0.022f, 0.012f)
                val a = side(h.b)
                val u = max(0f, a)
                val v = max(0f, -a)
                P.f2 = 0.12f + 0.75f * lift(h.p)
                P.f0 = 0.16f * a
                P.f1 = -0.16f * a
                P.f3 = 0.3f + 0.9f * h.hit
                L3(P, -0.385f, 0.640f + 0.13f * u, -0.150f - 0.10f * u)
                R3(P, 0.385f, 0.640f + 0.13f * v, -0.150f - 0.10f * v)
                O3(P, 0f, 0.965f + 0.045f * P.f2, -0.180f)
            },
        ),
        "prism" to How(
            tap = { P, m -> P.Dy = 0.016f * lift(m.p); P.f2 += 0.7f * m.hit; P.hr += 0.05f * side(m.b) },
            play = { P, m ->
                val r = mod(m.n, 2)
                val u = 0.07f * lift(m.p)
                P.f0 = 0.62f
                P.f2 = 0.5f + 1.5f * m.hit
                P.Dy = 0.012f * lift(m.p)
                L3(P, -0.300f, 0.985f + (if (r == 1) u else 0f), -0.265f)
                R3(P, 0.300f, 0.985f + (if (r == 1) 0f else u), -0.265f)
                GG(P, 0.25f, 0.15f, -0.95f, 0f, -0.98f, -0.15f, 0.10f)
                P.hy += 0.16f * side(m.b)
                P.hp -= 0.04f
            },
            dance = { P, m ->
                val w = S(PI * m.b)
                P.Dx = 0.045f * S(PI * m.b / 2f)
                P.Dy = 0.030f * lift(m.p)
                P.f0 = 0.75f + 0.20f * m.hit
                P.f2 = 0.7f + 1.2f * m.hit
                L3(P, -0.400f, 1.000f + 0.09f * w, -0.170f)
                R3(P, 0.400f, 1.000f - 0.09f * w, -0.170f)
                GG(P, 0.70f, 0.60f, -0.3f, 0f, 0.4f, -0.9f, 0.05f)
                P.rl += 0.05f * S(PI * m.b / 2f)
                O3(P, 0f, 1.76f, 0f)
            }, spin = floatArrayOf(8f, 0.50f), notch = floatArrayOf(0.35f, 0.5f),
        ),
        "knight" to How(
            tap = { P, m -> tap(P, m, false, 0.30f, 0.035f, 1) },
            play = { P, m ->
                val r = mod(m.n, 2)
                val u = lift(m.p)
                val y = 0.852f + 0.40f * P.f0
                val uL = if (r == 1) u else 0f
                val uR = if (r == 1) 0f else u
                L3(P, -0.115f, y + 0.150f * uL, -0.350f)
                R3(P, 0.115f, y + 0.150f * uR, -0.350f)
                GL(P, -0.12f, -0.10f + 0.5f * uL, -0.98f, 0f, -0.98f, 0.1f, 0.80f)
                GR(P, 0.12f, -0.10f + 0.5f * uR, -0.98f, 0f, -0.98f, 0.1f, 0.80f)
                P.hp -= 0.05f * nod(m.p)
                P.Dy = -0.006f * down(m.p)
            },
            dance = { P, m ->
                steps(P, m, 0.028f, 0.105f, 0.030f, 0f)
                P.hy *= 0.2f
                P.hp += 0.03f
                P.ln += 0.01f
                P.f0 = max(P.f0, 0.05f + 0.03f * lift(m.p))
                P.glow += 0.4f * m.hit
                val y = 0.42f + 0.40f * P.f0
                L3(P, -0.080f, y + 0.418f, -0.310f)
                R3(P, 0.075f, y + 0.426f, -0.320f)
            },
        ),
        "breakwater" to How(
            tap = { P, m -> tap(P, m, true, 0.36f, 0.045f, 1) },
            play = { P, m ->
                val now = MEL[mod(m.n, 8)]
                val was = MEL[mod(m.n + 7, 8)]
                val v = was + (now - was) * ease(m.p / 0.30f)
                val x = 0.120f + 0.170f * v
                val y = 1.030f + 0.055f * v
                P.f1 = 0.75f + 0.25f * m.hit
                P.f0 = 0.7f + m.hit
                P.f2 = 0.5f + 0.8f * m.hit
                L3(P, -x, y, -0.335f)
                R3(P, x, y, -0.335f)
                GG(P, -0.10f, 0.55f, -0.83f, -0.98f, 0f, 0.15f, 0.22f + 0.22f * m.hit)
                P.hp -= 0.06f
                P.ly = -0.4f
                P.hy = 0.06f * side(m.b)
                O3(P, 0.40f, 1.62f, -0.05f)
                P.Dy = -0.008f * down(m.p)
            },
            dance = { P, m ->
                steps(P, m, 0.055f, 0.060f, 0.030f, 0.020f)
                val r = mod(m.n, 2)
                val u = 1f - ease(m.p / 0.62f)
                val w = ease((m.p - 0.62f) / 0.38f)
                val a = if (r == 1) u else w
                val b = if (r == 1) w else u
                L3(P, -0.340f, 0.980f + 0.460f * b, -0.200f + 0.03f * b)
                R3(P, 0.340f, 0.980f + 0.460f * a, -0.200f + 0.03f * a)
                GG(P, -0.05f, 0.98f, -0.15f, -0.35f, 0f, -0.93f, 0.92f)
                P.f0 = 0.5f + 1.1f * m.hit
                P.f2 = 0.3f + m.hit
                O3(P, 0f, 1.92f, -0.05f)
                P.hy *= 0.4f
            },
        ),
        "keystone" to How(
            tap = { P, m -> tap(P, m, true, 0.34f, 0.045f, 1) },
            play = { P, m ->
                val r = mod(m.n, 2)
                val u = lift(m.p)
                val uL = if (r == 1) u else 0f
                val uR = if (r == 1) 0f else u
                P.f1 = 0.62f + 0.35f * m.hit
                P.f0 += 0.25f * S(PI * m.b / 2f)
                L3(P, -0.255f, 0.930f + 0.130f * uL, -0.330f)
                R3(P, 0.255f, 0.930f + 0.130f * uR, -0.330f)
                GL(P, 0.10f, -0.05f + 0.5f * uL, -0.98f, 0f, -0.98f, 0.1f, 0.10f)
                GR(P, -0.10f, -0.05f + 0.5f * uR, -0.98f, 0f, -0.98f, 0.1f, 0.10f)
                P.hp -= 0.06f * nod(m.p)
                P.Dy = -0.007f * down(m.p)
                P.f2 = 0.10f * lift(m.p)
                O3(P, 0.44f, 1.42f, -0.05f)
            },
            dance = { P, m ->
                val h = half(m)
                steps(P, h, 0.045f, 0.028f, 0.014f, 0.008f)
                val a = side(h.b)
                P.hp -= 0.07f * nod(m.p)
                P.f1 = 0.30f + 0.45f * m.hit
                P.f2 = 0.06f * S(PI * m.b)
                L3(P, -0.330f, 0.780f + 0.035f * a, -0.190f)
                R3(P, 0.300f, 1.020f - 0.02f * a, -0.260f)
                GL(P, -0.10f, -0.90f, -0.40f, -0.9f, 0.1f, -0.1f, 0.75f)
                GR(P, -0.25f, 0.90f, -0.3f, -0.4f, -0.2f, 0.9f, 0.25f + 0.60f * (if (mod(h.n, 2) == 1) h.hit else 0f))
                P.yaw += 0.10f * a
                O3(P, 0.300f, 1.260f, -0.270f)
            },
        ),
        "diver" to How(
            tap = { P, m -> tap(P, m, false, 0.28f, 0.03f, 2) },
            play = { P, m ->
                val h = half(m)
                val back = lift(h.p)
                val ring = exp(-h.p * 3.2f) * ease(h.p / 0.04f)
                R3(P, 0.150f, 1.170f, -0.370f)
                GR(P, -0.15f, -0.30f, -0.94f, 0f, -1f, 0.25f, 0.92f)
                P.f0 = -0.30f * ring * K(h.p * 14f)
                L3(P, 0.040f - 0.150f * back, 1.010f + 0.02f * back, -0.390f)
                GL(P, 0.80f, 0.10f, -0.58f, -0.2f, -0.97f, -0.1f, 0.95f)
                P.f2 = 0.5f + 1.3f * ring
                P.hp -= 0.05f
                P.Dx = 0.012f * side(h.b)
                O3(P, P.Rx + 0.12f * P.f0, P.Ry - 0.165f, P.Rz)
            },
            dance = { P, m ->
                val h = half(m)
                val a = S(PI * h.b)
                val b = K(PI * h.b)
                P.Dx = 0.060f * a
                P.Dy = 0.018f * (1f + S(TAU * h.b))
                footL(P, 0.07f * max(0f, a))
                footR(P, 0.07f * max(0f, -a))
                P.rl -= 0.09f * a
                P.yaw += 0.22f * b
                P.hr += 0.07f * a
                L3(P, -0.390f, 0.960f + 0.13f * b, -0.170f - 0.05f * a)
                GL(P, -0.75f, 0.30f, -0.55f, 0.1f, -0.95f, 0.1f, 0.15f)
                R3(P, 0.370f, 0.960f - 0.11f * b, -0.230f)
                P.f0 = 0.55f * a
                O3(P, P.Rx + 0.12f * P.f0, P.Ry - 0.165f, P.Rz)
            },
        ),
        "whiz" to How(
            tap = { P, m -> tap(P, m, true, 0.50f, 0.07f, 1) },
            play = { P, m ->
                val r = mod(m.n, 2)
                val u = 0.55f * lift(m.p)
                val y = 0.880f - 0.012f * m.hit
                L3(P, -0.150f, y, -0.290f)
                R3(P, 0.150f, y, -0.290f)
                GL(P, 0.10f, 0.42f, -0.90f, 1f, 0.05f, 0.05f, 0.25f + (if (r == 1) u else 0f))
                GR(P, -0.10f, 0.42f, -0.90f, -1f, 0.05f, 0.05f, 0.25f + (if (r == 1) 0f else u))
                P.f0 = 0.35f + 0.65f * lift(m.p)
                P.f2 = 0.5f + 1.3f * m.hit
                P.hp -= 0.10f * nod(m.p)
                P.ly = -0.6f
                P.Dx = 0.018f * side(m.b)
                P.Dy = -0.012f * down(m.p)
                val a = 0.155f + 0.110f * P.f0
                O3(P, 0.085f, y + 0.020f + 0.90f * a, -0.320f + 0.43f * a)
                footR(P, 0f, 0.30f * lift(m.p))
            },
            dance = { P, m ->
                val a = side(m.b)
                val u = lift(m.p)
                steps(P, m, 0.070f, 0.110f, 0.035f, 0.020f)
                P.Dy += 0.045f * u
                P.fLy += 0.030f * u
                P.fRy += 0.030f * u
                P.yaw += 0.30f * a
                val x = 0.055f * a
                val y = 0.930f + 0.070f * u
                L3(P, x - 0.150f, y, -0.300f)
                R3(P, x + 0.150f, y, -0.300f)
                GG(P, -0.10f, 0.42f, -0.90f, -1f, 0.05f, 0.05f, 0.30f)
                P.f0 = 0.4f + 0.8f * u
                P.f2 = 0.6f + 0.9f * m.hit
                P.wide += 0.7f
                P.br += 0.5f
                P.hp += 0.05f
                val e = 0.155f + 0.110f * P.f0
                O3(P, x + 0.085f, y + 0.020f + 0.90f * e, -0.330f + 0.43f * e)
            },
        ),
        "moonherald" to How(
            tap = { P, m -> P.Dx = 0.012f * side(m.b); P.Dy = 0.012f * lift(m.p); P.f1 += 0.16f * side(m.b); P.f2 += 0.5f * m.hit },
            play = { P, m ->
                val u = lift(m.p)
                L3(P, -0.185f, 0.985f, -0.300f)
                GL(P, 0.45f, 0.55f, -0.70f, 0.80f, -0.10f, 0.55f, 0.62f)
                R3(P, 0.050f + 0.045f * u, 1.060f + 0.045f * u, -0.385f - 0.055f * u)
                GR(P, -0.62f, 0.74f, 0.10f, -0.10f, 0.05f, 1f, 0.10f)
                P.hy -= 0.10f
                P.lx = -0.4f
                P.ly = -0.5f
                P.ln += 0.01f
                P.f1 += 0.12f * side(m.b)
                P.f2 = 0.6f + 0.9f * m.hit
                P.Dx = 0.015f * side(m.b)
                P.Dy = 0.010f * lift(m.p)
                O3(P, 0.42f, 1.40f, -0.05f)
            },
            dance = { P, m ->
                val w = S(TAU * m.b / 4f)
                val v = S(TAU * m.b / 8f)
                P.Dx = 0.050f * v
                P.Dy = 0.025f * (1f + w)
                P.rl += 0.06f * v
                L3(P, -0.400f, 1.060f + 0.05f * w, -0.120f)
                R3(P, 0.400f, 0.960f - 0.05f * w, -0.150f)
                GL(P, -0.85f, 0.35f, -0.3f, 0f, 0.4f, -0.9f, 0.06f)
                GR(P, 0.85f, 0.15f, -0.4f, 0f, 0.6f, -0.8f, 0.06f)
                P.f1 += 0.22f * w
                P.f2 = 1f + 0.8f * m.hit
                O3(P, 0.440f, 1.120f - 0.05f * w, -0.170f)
            }, inst = "drum", spin = floatArrayOf(16f, 0.85f),
        ),
        "rainmaker" to How(
            tap = { P, m -> tap(P, m, false, 0.46f, 0.05f, 1) },
            play = { P, m ->
                val r = lift(m.p)
                R3(P, 0.265f, 0.745f + 0.070f * r, -0.180f)
                P.f1 = 0.10f + 0.9f * m.hit
                P.f2 = 0.15f
                L3(P, -0.250f, 0.930f + 0.06f * side(m.b), -0.240f)
                GL(P, -0.15f, 0.55f, -0.82f, 0.35f, 0.75f, 0.5f, 0.15f)
                P.wide += 0.3f
                P.Dy = -0.012f * down(m.p)
                footL(P, 0f, 0.30f * r)
                P.hr += 0.05f * side(m.b)
                O3(P, -0.30f, 1.10f, -0.26f)
            },
            dance = { P, m ->
                val a = side(m.b)
                val u = lift(m.p)
                steps(P, m, 0.065f, 0.080f, 0.035f, 0.015f)
                P.Dy += 0.035f * u
                P.fLy += 0.025f * u
                P.fRy += 0.025f * u
                P.f0 = 1f
                R3(P, 0.215f + 0.03f * a, 0.960f, -0.270f)
                L3(P, -0.330f, 0.990f + 0.07f * a, -0.180f)
                GL(P, -0.70f, 0.60f, -0.35f, 0.2f, 0.5f, -0.8f, 0.10f)
                P.f1 = 0f
                P.f2 = 0f
                P.wide += 0.9f
                P.br += 0.5f
                P.yaw += 0.20f * a
                O3(P, -0.36f, 1.13f + 0.07f * a, -0.20f)
            },
        ),
        "headliner" to How(
            tap = { P, m -> tap(P, m, true, 0.50f, 0.08f, 1) },
            play = { P, m ->
                guitar(P, m, 0.10f + 0.10f * m.e)
                P.hp -= 0.10f * nod(m.p) - 0.03f
                footR(P, 0f, 0.45f * lift(m.p))
                P.Dy = -0.014f * down(m.p)
                P.wide += 0.3f
            },
            dance = { P, m ->
                guitar(P, m, 0.14f + 0.10f * S(PI * m.b / 4f))
                val a = side(m.b)
                val u = lift(m.p)
                val left = mod(m.n, 2) == 1
                P.hp += 0.06f - 0.24f * nod(m.p) * (0.55f + 0.45f * m.e)
                P.hr += 0.09f * a
                P.hy += 0.10f * S(PI * m.b / 2f)
                P.Dx = 0.045f * a
                P.Dy = -0.035f * down(m.p) + 0.020f * u
                footL(P,(if (left) 0.055f * u else 0f),(if (left) 0.1f * u else 0f), -0.045f)
                footR(P,(if (left) 0f else 0.055f * u),(if (left) 0f else 0.1f * u), 0.045f)
                P.ln += 0.06f * S(PI * m.b / 2f)
                P.yaw += 0.16f * a
                P.f2 = 1f + 0.8f * m.hit
            },
        ),
        "olympian" to How(
            tap = { P, m -> tap(P, m, false, 0.32f, 0.035f, 1) },
            play = { P, m ->
                lyre(P, m)
                P.f0 = 0f
            },
            dance = { P, m ->
                val a = side(m.b)
                steps(P, m, 0.055f, 0.070f, 0.026f, 0f)
                L3(P, -0.480f, 1.110f + 0.03f * a, -0.120f)
                GL(P, -0.90f, 0.20f, -0.3f, 0f, -0.95f, -0.2f, 0.15f)
                P.hy = 0.25f * side(m.b / 4f)
                P.f0 = 0.75f + 0.8f * m.hit
                P.f1 = 0.5f + 0.8f * m.hit
                P.hp += 0.03f
            }, inst = "lyre",
        ),
        "vanguard" to How(
            tap = { P, m -> tap(P, m, true, 0.34f, 0.03f, 1) },
            play = { P, m ->
                val r = mod(m.n, 2)
                val u = 0.075f * lift(m.p)
                P.f0 = 0.55f
                P.f2 = 0.5f + 1.1f * m.hit
                L3(P, -0.330f, 1.010f + (if (r == 1) u else 0f), -0.255f)
                R3(P, 0.330f, 1.010f + (if (r == 1) 0f else u), -0.255f)
                GG(P, 0.15f, 0.10f, -0.98f, 0f, -0.99f, -0.1f, 0.06f)
                P.hy += 0.14f * side(m.b)
                O3(P, 0f, 1.92f, 0f)
            },
            dance = { P, m ->
                val i = mod(m.n, 4)
                val a = SNAP[(i + 3) % 4]
                val b = SNAP[i]
                val k = ease(m.p / (0.0025f * m.bpm))
                fun v(j: Int) = a[j] + (b[j] - a[j]) * k
                val u = 0.055f * lift(m.p)
                L3(P, v(0), v(1), v(2))
                R3(P, v(3), v(4), v(5))
                GG(P, 0.10f, 0.75f, -0.65f, 0f, 0.65f, 0.75f, 0.06f)
                P.yaw += v(6)
                P.hy = -0.8f * v(6)
                P.hr = v(7)
                P.Dx = 0.22f * v(6)
                P.Dy = -0.020f * down(m.p)
                P.f0 = 0.30f + 0.30f * m.hit
                P.f2 = 0.6f + m.hit
                if (i % 2 == 1) footL(P, u) else footR(P, u)
                O3(P, 0f, 1.92f, 0f)
            }, notch = floatArrayOf(0.4f, 0.22f),
        ),
    )

    /**
     * The pose [P] of [id] with its share of moving to the music; the desktop's
     * groove(). [w]: its shares and the whole turns [movesStep] keeps; [size]:
     * how big the steps are (1, or less for Movement: Gentle).
     */
    fun groove(id: String, P: FloatArray, w: Moves, m: Beat, size: Float): FloatArray {
        val how = HOW[id] ?: return P
        if (!(w.tap > 0.001f || w.play > 0.001f || w.dance > 0.001f || w.turn != 0f || w.notch != 0f)) return P
        val T = Council.all.getValue(id).turns
        fun f(i: Int) = if (T[i] != 0f) T[i] / TAU else 1f
        var q = MusicPose(P.copyOf(ALL))
        q.hy = P[CritterPose.HEAD_YAW]; q.hp = P[CritterPose.HEAD_PITCH]; q.hr = -P[CritterPose.HEAD_ROLL]; q.ln = -P[CritterPose.LEAN]; q.rl = -P[CritterPose.BODY_ROLL]
        q.eL = P[CritterPose.EYE_L]; q.eR = P[CritterPose.EYE_R]; q.br = P[CritterPose.BROW]; q.lx = P[CritterPose.LOOK_X]; q.ly = P[CritterPose.LOOK_Y]
        for (i in 0..3) q.a[CouncilSlot.F0 + i] *= f(i)
        for ((s, go) in listOf(w.tap to how.tap, w.play to how.play, w.dance to how.dance)) {
            if (!(s > 0.001f)) continue
            val n = MusicPose(q.a.copyOf())
            go(n, m)
            if (s >= 0.999f) { q = n; continue }
            for (i in CritterPose.N until ALL) q.a[i] += (n.a[i] - q.a[i]) * s
        }
        // Outside the share: a whole turn is only ever a whole one (movesStep).
        q.yaw += w.turn
        if (how.notch != null) q.f1 += w.notch * T[1]
        q.Dx *= size; q.Dy *= size
        for (i in 1..3) { q.a[CouncilSlot.FOOT_L + i] *= size; q.a[CouncilSlot.FOOT_R + i] *= size }
        val out = q.a.copyOf(CouncilSlot.MUSIC)
        out[CritterPose.HEAD_YAW] = q.hy; out[CritterPose.HEAD_PITCH] = q.hp; out[CritterPose.HEAD_ROLL] = -q.hr; out[CritterPose.LEAN] = -q.ln; out[CritterPose.BODY_ROLL] = -q.rl
        out[CritterPose.EYE_L] = q.eL; out[CritterPose.EYE_R] = q.eR; out[CritterPose.BROW] = q.br; out[CritterPose.LOOK_X] = q.lx; out[CritterPose.LOOK_Y] = q.ly
        for (i in 0..3) out[CouncilSlot.F0 + i] /= f(i)
        return out
    }

    /* ---- the clock ---- */
    /** A beat report older than this many seconds is no news of a song. */
    const val FRESH_S = 6.0

    /** What was heard: beats a minute, the time of any one beat and when it was heard (seconds, one clock), how lively. */
    data class Heard(val bpm: Float, val at: Double, val e: Float, val heard: Double)
    data class Clock(val b: Double = 0.0, val bpm: Float = 110f, val e: Float = 0.5f, val on: Boolean = false)

    /**
     * One step of the beat clock. It follows by going a little quicker or
     * slower, never by jumping - unless nobody is moving yet ([free]), when it
     * may start anywhere.
     */
    fun clockStep(c: Clock, r: Heard?, now: Double, dt: Float, free: Boolean): Clock {
        if (r == null || now - r.heard >= FRESH_S) return Clock(c.b + dt * c.bpm / 60.0, c.bpm, c.e, false)
        val want = (now - r.at) * r.bpm / 60.0
        val k = 1f - exp(-dt / 0.6f)
        val bpm = if (free) r.bpm else c.bpm + (r.bpm - c.bpm) * k
        val e = c.e + (r.e - c.e) * (if (free) 1f else 1f - exp(-dt / 4f))
        if (free) return Clock(want - floorOf(want), bpm, e, true)
        val step = dt * bpm / 60.0
        var d = want - c.b - step; d -= round(d)
        return Clock(c.b + step * (1.0 + (d * 1.6).coerceIn(-0.35, 0.35)), bpm, e, true)
    }

    /* ---- which way, and how much ---- */
    private val LIVELY = setOf("whiz", "rainmaker", "headliner")

    /** What Atlas would do: quick songs are for dancing, slow ones for playing or a tapping foot; it thinks again every sixteen beats. */
    fun choose(id: String, b: Double, e: Float): String {
        val i = floorOf(b / 16.0)
        val x = sin((i * 3.1 + id.length) * 127.1 + 11.7) * 43758.5453
        val r = x - floorOf(x)
        val v = e + (if (id in LIVELY) 0.18f else 0f)
        return if (v > 0.62f) (if (r < 0.68) DANCE else PLAY) else if (v > 0.42f) (if (r < 0.4) DANCE else if (r < 0.75) PLAY else TAP) else if (r < 0.5) PLAY else TAP
    }
    const val TAP = "tap"
    const val PLAY = "play"
    const val DANCE = "dance"

    /** How much of each it is doing now (0..1), the whole turns under way, and whether one may begin. */
    data class Moves(
        val tap: Float = 0f, val play: Float = 0f, val dance: Float = 0f, val turn: Float = 0f, val notch: Float = 0f,
        val whirl: Boolean = false, val step: Boolean = false,
    ) {
        val most: Float get() = max(tap, max(play, dance))
        val still: Boolean get() = tap + play + dance < 0.001f
    }

    /** One step of the shares. [want]: "tap", "play", "dance" or ""; [out]: seconds a full share takes to go. */
    fun movesStep(s: Moves, id: String, m: Beat, dt: Float, want: String, out: Float): Moves {
        val how = HOW.getValue(id)
        fun go(v: Float, k: String) = if (want == k) min(1f, v + dt / 0.9f) else max(0f, v - dt / out)
        val tap = go(s.tap, TAP)
        val play = go(s.play, PLAY)
        val dance = go(s.dance, DANCE)
        var turn = s.turn
        var whirl = s.whirl
        var step = s.step
        var notch = 0f
        how.spin?.let { sp ->
            val q = m.b / sp[0] - floor(m.b / sp[0])
            if (dance < 0.999f) whirl = false else if (q < sp[1]) whirl = true
            // Called off half way round: it carries on to face you the short way.
            turn = if (whirl) spin(q, sp[1]) else if (abs(s.turn) < 0.001f) 0f else s.turn * exp(-dt / 0.25f)
        }
        how.notch?.let { n ->
            // (On and off only when a step is complete: that is the same picture as none.)
            if (m.p > 0.55f) step = play >= 0.999f || dance >= 0.999f
            notch = if (step) ease(m.p / (if (dance > play) n[1] else n[0])) else 0f
        }
        return Moves(tap, play, dance, turn, notch, whirl, step)
    }
}
