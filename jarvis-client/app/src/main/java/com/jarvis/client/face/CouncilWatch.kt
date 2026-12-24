package com.jarvis.client.face

import com.jarvis.client.FaceState
import com.jarvis.client.face.CouncilPose.Companion.GG
import com.jarvis.client.face.CouncilPose.Companion.GL
import com.jarvis.client.face.CouncilPose.Companion.GR
import com.jarvis.client.face.CouncilPose.Companion.L3
import com.jarvis.client.face.CouncilPose.Companion.O3
import com.jarvis.client.face.CouncilPose.Companion.R3
import com.jarvis.client.face.CritterPose.Opts
import com.jarvis.client.face.CritterPose.bump
import com.jarvis.client.face.CritterPose.clamp
import com.jarvis.client.face.CritterPose.ease
import com.jarvis.client.face.CritterPose.smooth
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.sin

/**
 * The fifteen characters reacting to a video, each in its own way - a
 * line-for-line copy of the WATCH part of the desktop's critter-council.js,
 * which says what the table means and the rules it keeps. The table itself is
 * [WatchMoves], made from that file by tools/gen_critters.py; `CritterPoseTest`
 * checks what comes out against the desktop's fixture.
 */
internal object CouncilWatch {
    /** What each number of [WatchMoves] is, in the order of the desktop's WATCH_KEYS (the last is the Rainmaker's umbrella). */
    private val KEYS = intArrayOf(
        S_YAW, S_PITCH, S_ROLL, S_LEAN, S_TIP, S_EYE_L, S_EYE_R, S_BROW, S_LOOK_X, S_LOOK_Y, SHINE, SLANT, WIDE, YAW, PX, PY, F0, F1, F2, F3,
        S_Q1, S_Q1 + 1, S_Q1 + 2, HAND_LX, HAND_LY, HAND_LZ, HAND_RX, HAND_RY, HAND_RZ, F0,
    )
    private const val HAND = 23
    private const val RIGHT = 26

    /** How long one that is let go takes to go, how long the small moves at rest wait after one, and how long a moment is kept. */
    const val REST = 0.5f
    private const val AFTER = 2.5f
    const val KEEP = AFTER + 1.5f

    private class Who(val moves: Array<FloatArray>, val orb: Int, val holds: ((FloatArray, FloatArray) -> Unit)?)

    // For each: its moves, the hands the orb takes (1 the left, 2 the right), and
    // what it holds in fixed hands (the same sums as in its pose).
    private val WHO: Map<CouncilPose, Who> by lazy {
        mapOf(
            StewardPose to Who(WatchMoves.STEWARD, 2, null),
            ArchivistPose to Who(WatchMoves.ARCHIVIST, 0) { p, h ->
                val a = 0.08f + 1.16f * p[F0]; val sa = sin(a); val ca = cos(a); val cx = sa * 0.150f + ca * 0.056f
                val cz = -0.345f + ca * 0.150f - sa * 0.056f; val y = 0.800f + 0.10f * p[F1]
                L3(h, -cx, y, cz); R3(h, cx, y, cz); GG(h, -sa, 0.16f, -ca, -ca, 0f, sa, 0.14f); O3(h, 0f, 1.055f + 0.09f * p[F1], -0.315f)
            },
            NavigatorPose to Who(WatchMoves.NAVIGATOR, 2, null),
            OraclePose to Who(WatchMoves.ORACLE, 0, null),
            PrismPose to Who(WatchMoves.PRISM, 3, null),
            KnightPose to Who(WatchMoves.KNIGHT, 0) { p, h ->
                val up = p[F0]; val y = 0.370f + 0.40f * up + 0.05f; val z = -0.330f - 0.05f * up; val k = smooth(clamp((up - 0.2f) / 0.4f, 0f, 1f))
                L3(h, -0.080f, y + 0.418f, z + 0.022f); R3(h, 0.075f, y + 0.426f, z + 0.012f); GG(h, -0.92f, -0.16f, -0.36f, -0.12f, -0.96f, 0.22f, 0.30f)
                GG(h, -0.35f, 0.90f, -0.2f, -0.2f, 0f, -0.98f, 0.85f, k); L3(h, -0.120f, y + 0.06f, z + 0.115f, k); R3(h, 0.120f, y + 0.12f, z + 0.115f, k)
                O3(h, 0f, y + 0.100f, z - 0.045f)
            },
            BreakwaterPose to Who(WatchMoves.BREAKWATER, 3, null),
            KeystonePose to Who(WatchMoves.KEYSTONE, 2, null),
            DiverPose to Who(WatchMoves.DIVER, 0, null),
            WhizPose to Who(WatchMoves.WHIZ, 0) { p, h ->
                val a = 0.110f * p[F0]; val x = p[S_Q1]; val y = p[S_Q1 + 1]; val z = p[S_Q1 + 2]
                L3(h, x, y, z); R3(h, x, y, z); O3(h, x, y + 0.90f * a, z + 0.43f * a)
            },
            MoonHeraldPose to Who(WatchMoves.MOON_HERALD, 2, null),
            RainmakerPose to Who(WatchMoves.RAINMAKER, 1, null),
            HeadlinerPose to Who(WatchMoves.HEADLINER, 0) { p, h ->
                val a = 0.42f + p[F1]; val ca = cos(a); val sa = sin(a); val b = 0.012f + p[S_Q1]; val fret = 0.335f + p[S_Q1 + 1]
                R3(h, -0.03f + ca * fret + sa * 0.036f, 0.76f + sa * fret - ca * 0.036f, -0.172f)
                GR(h, 0.25f * ca - 0.30f * sa, 0.25f * sa + 0.30f * ca, -0.92f, -sa, ca, -0.12f, 0.72f)
                L3(h, -0.03f - ca * 0.055f - sa * b, 0.76f - sa * 0.055f + ca * b, -0.268f); GL(h, 0.80f, -0.52f, 0.10f, 0.05f, 0.20f, 1f, 0.42f)
            },
            OlympianPose to Who(WatchMoves.OLYMPIAN, 0) { p, h -> h[HAND_RY] = p[F2]; h[OY] = p[F2] },
            VanguardPose to Who(WatchMoves.VANGUARD, 2, null),
        )
    }

    /** A list of changes, [x] seconds in - the desktop's doWatch(). */
    private fun run(p: FloatArray, ops: FloatArray, x: Float, hands: Boolean, k: Float, kL: Float, kR: Float, turn: FloatArray, go: Float) {
        var i = 0
        while (i < ops.size) {
            val op = ops[i].toInt()
            val n = ops[i + 1].toInt()
            val a = ops[i + 2]
            val b = ops[i + 3]
            val c = ops[i + 4]
            val d = ops[i + 5]
            if ((op >= 6 || n >= HAND) == hands) {
                if (op >= 6) {
                    val kh = if (op % 2 == 1) kR else kL
                    when (op) {
                        6 -> L3(p, ops[i + 1], a, b, kh)
                        7 -> R3(p, ops[i + 1], a, b, kh)
                        8 -> GL(p, ops[i + 1], a, b, c, d, ops[i + 6], ops[i + 7], kh)
                        else -> GR(p, ops[i + 1], a, b, c, d, ops[i + 6], ops[i + 7], kh)
                    }
                } else {
                    val key = KEYS[n]
                    val w = if (n >= RIGHT) kR else if (n >= HAND) kL else k
                    when (op) {
                        0 -> p[key] += (a - p[key]) * w
                        1 -> p[key] += a * w
                        2 -> p[key] *= 1f + (a - 1f) * w
                        3 -> p[key] += a * sin(b * x + d) * exp(-c * x) * w
                        4 -> p[key] += a * bump((x - b) / c) * w
                        else -> p[key] += a * go * turn[key - F0] * ease(x / b)
                    }
                }
            }
            i += 9
        }
    }

    /** Plays it on [p]; how much of the body it has, 0..1 - the desktop's watched(). [o] holds clocks ([Opts.norm] has run). */
    fun play(who: CouncilPose, p: FloatArray, state: FaceState, t: Float, o: Opts, by: Float, turn: FloatArray): Float {
        if (o.watch !in WatchMoves.KINDS.indices || !CritterPose.awake(state)) return 0f
        val x = t - o.watchAgo
        val time = WatchMoves.TIMES[o.watch]
        if (!(x > 0f && x < time[0])) return 0f
        val go = 1f - ease((t - o.watchGone) / REST)
        val out = go * ease((time[0] - x) / time[3])
        val idle = state == FaceState.IDLE
        val full = if (o.watchLevel > 0) clamp(2f * o.life - 1f, 0f, 1f) else 0f
        val lv = 0.70f + 0.10f * o.watchLevel
        val face = out * ease(x / time[1]) * o.acks * CritterPose.newOf(o) * (1f - by) * (if (idle) 1f else 0.55f) * (0.65f + 0.35f * full) * lv
        run(p, WatchMoves.ALL[o.watch], x, false, face, 0f, 0f, turn, 1f)
        val body = if (idle) {
            out * ease(x / time[2]) * o.acks * CritterPose.extras(o) * (1f - by) * (1f - CritterPose.focusOf(o)) * (1f - CritterPose.petOf(o))
        } else {
            0f
        }
        val w = WHO[who]
        if (body <= 0f || w == null) return 0f
        val ops = w.moves[o.watch]
        val hands = body * full
        val from = w.holds?.let { h -> FloatArray(WORK).also { h(p, it) } }
        val lx = p[HAND_RX] + 0.12f * p[F0]
        val ly = p[HAND_RY]
        val lz = p[HAND_RZ]
        run(p, ops, x, false, body * (0.60f + 0.40f * full) * lv, 0f, 0f, turn, go)
        if (from != null) {
            val to = FloatArray(WORK).also { w.holds.invoke(p, it) }
            for (i in HAND_LX..OZ) p[i] += to[i] - from[i]
        }
        val free = hands * (1f - o.orb)
        run(p, ops, x, true, 0f, if (w.orb and 1 != 0) free else hands, if (w.orb and 2 != 0) free else hands, turn, 1f)
        // (The Diver's lamp hangs from the hand that has moved.)
        if (who === DiverPose) { p[OX] += p[HAND_RX] + 0.12f * p[F0] - lx; p[OY] += p[HAND_RY] - ly; p[OZ] += p[HAND_RZ] - lz }
        return body
    }

    /** How much its small moves at rest wait - the desktop's watchHush(). */
    fun hush(o: Opts, t: Float): Float {
        if (o.watch !in WatchMoves.KINDS.indices) return 0f
        val x = t - o.watchAgo
        return if (x > 0f) o.acks * CritterPose.extras(o) * ease(x / 0.3f) * (1f - ease(x - WatchMoves.TIMES[o.watch][0] - AFTER)) else 0f
    }

    /** Whether it is moving for a video now, for the frame pacer - the desktop's watchBusy(). */
    fun busy(o: Opts, t: Float): Boolean {
        if (o.watch !in WatchMoves.KINDS.indices || o.acks <= 0f) return false
        val x = t - o.watchAgo
        val time = WatchMoves.TIMES[o.watch]
        val g = t - o.watchGone
        if (g > 0f) return g < REST
        return x > 0f && x < time[0] && (WatchMoves.KINDS[o.watch].let { it != "tense" && it != "soft" } || x < 2f || x > time[0] - time[3])
    }

    /**
     * The host's side ([AnimalNow]): the moment playing, its strength, when it came and
     * was let go (seconds on the host's clock; [gone] below 0: not), and the one waiting for
     * it to go - the desktop's watchTell(), watchEnd(), watchStep() and watchNow().
     * [chat]: of a chat, not a video, so an animal answers it too.
     */
    class Rec(val kind: Int, val level: Int, val at: Double, val gone: Double = -1.0, val next: Rec? = null, val chat: Boolean = false)

    fun step(r: Rec?, now: Double): Rec? {
        val n = r?.next
        return if (n != null && now - r.gone >= REST) Rec(n.kind, n.level, max(n.at, r.gone + REST), chat = n.chat) else r
    }

    fun tell(r0: Rec?, now: Double, kind: String?, level: Int, chat: Boolean = false): Rec? {
        val i = WatchMoves.KINDS.indexOf(kind)
        if (i < 0) return r0
        val n = Rec(i, if (level in 0..3) level else 1, now, chat = chat)
        val r = step(r0, now)
        if (r == null || now - r.at >= WatchMoves.TIMES[r.kind][0] || (r.gone >= 0 && now - r.gone >= REST)) return n
        return Rec(r.kind, r.level, r.at, if (r.gone >= 0) r.gone else now, n, r.chat)
    }

    fun end(r0: Rec?, now: Double): Rec? = step(r0, now)?.let { Rec(it.kind, it.level, it.at, if (it.gone >= 0) it.gone else now, chat = it.chat) }

    /**
     * A chat's moment waiting to play (jarvis_chat_react.py) - the desktop's chatStep(), which
     * says why: a laugh waits until Atlas has stopped talking for [CHAT_REST], the soft look
     * comes at once, and one nobody saw arrive, or that you have moved on from, is dropped.
     */
    class Due(val kind: String, val level: Int, val at: Double) { var quiet = -1.0; var seen = false }
    enum class Todo { PLAY, WAIT, DROP }
    private const val CHAT_REST = 0.35
    private const val CHAT_LATE = 90.0
    private const val CHAT_SEEN = 3.0
    private const val CHAT_THINK = 1.5
    fun due(d: Due, state: FaceState, now: Double): Todo {
        if (now - d.at > CHAT_LATE || (!d.seen && now - d.at > CHAT_SEEN)) return Todo.DROP
        d.seen = true
        if (d.kind == "soft") return if (CritterPose.awake(state)) Todo.PLAY else Todo.DROP
        if (state == FaceState.SPEAKING) { d.quiet = -1.0; return Todo.WAIT }
        if (state == FaceState.THINKING) return if (now - d.at < CHAT_THINK) Todo.WAIT else Todo.DROP
        if (state != FaceState.IDLE && state != FaceState.LISTENING) return Todo.DROP
        if (d.quiet < 0) d.quiet = now
        return if (now - d.quiet >= CHAT_REST) Todo.PLAY else Todo.WAIT
    }

    /** Whether the pose is still handed [r]. */
    fun live(r: Rec?, now: Double): Boolean = r != null && now - r.at < WatchMoves.TIMES[r.kind][0] + KEEP
}
