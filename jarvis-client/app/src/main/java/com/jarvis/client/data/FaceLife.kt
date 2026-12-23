package com.jarvis.client.data

import com.jarvis.client.FaceState
import kotlin.math.PI
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin

/**
 * The face outside its box, inside the app: the desktop's face-life.js, rule
 * for rule. Only the rules - ui/parts/FaceLifeLayer.kt draws it.
 *
 * It is only ever a picture on top: it cannot be pressed, presses nothing and
 * lets every touch through.
 */
object FaceLife {
    enum class Why { POINT, STROLL }

    /** May the face leave its spot: to show the owner something, or for a stroll. */
    fun mayRoam(why: Why, state: FaceState, serious: Boolean, offline: Boolean, still: Boolean, reduced: Boolean, roam: String, moveUi: Boolean): Boolean {
        if (serious || offline || still || reduced) return false
        if (state == FaceState.APPROVAL || state == FaceState.ERROR || state == FaceState.STANDBY) return false
        return when (why) {
            Why.POINT -> moveUi && (roam == "helps" || roam == "often")
            Why.STROLL -> roam == "often" && state == FaceState.IDLE
        }
    }

    /** A square: its left, its top, its side. */
    data class Spot(val x: Float, val y: Float, val s: Float)

    /** How long a walk takes, in ms. [far] in dp. */
    fun walkMs(far: Float): Float = (far * 1.7f).coerceIn(450f, 1500f)

    fun far(a: Spot, b: Spot): Float = hypot(b.x - a.x, b.y - a.y)

    /** Where it is, [k] of the way: eased, on a small arc. */
    fun between(a: Spot, b: Spot, k: Float): Spot {
        val q = k.coerceIn(0f, 1f)
        val e = q * q * (3 - 2 * q)
        fun mix(p: Float, r: Float) = p + (r - p) * e
        return Spot(mix(a.x, b.x), mix(a.y, b.y) - min(60f, far(a, b) * 0.15f) * sin(PI * q).toFloat(), mix(a.s, b.s))
    }

    /** Sitting on the top edge of something [left]..[right] wide whose top is [top], never off a [w] x [h] screen. */
    fun seat(left: Float, top: Float, right: Float, atRight: Boolean, w: Float, h: Float): Spot {
        val s = ((right - left) * 0.3f).coerceIn(84f, 112f)
        val x = if (atRight) right - s * 1.02f else left + s * 0.02f
        return Spot(x.coerceIn(4f, max(4f, w - s - 4)), (top - s * 0.86f).coerceIn(4f, max(4f, h - s - 4)), s)
    }

    /** How long it stays, in ms. */
    const val POINT_MS = 2_600L
    const val SIT_MS = 9_000L
    const val BETWEEN_STROLLS_MS = 50_000L

    /** The pet round Send: while there are words to send, and just after they go. */
    fun petWanted(on: Boolean, knows: Boolean, quiet: Boolean, words: Boolean, sentAgoMs: Long): Boolean =
        on && knows && !quiet && (words || sentAgoMs in 0 until 1_400)
}
