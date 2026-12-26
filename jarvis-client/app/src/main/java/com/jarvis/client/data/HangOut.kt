package com.jarvis.client.data

import com.jarvis.client.face.FaceExtras
import kotlin.math.max

/**
 * "Hang out on my screen" on the phone (the owner, 2026-12-22: "I also would
 * like the ability to have the ... face model or the little cute helpers. Just
 * hang out on my screen even if no work is being done if I choose to have
 * that"). Off until the owner turns it on, in either app or by asking.
 *
 * Where it stands and where it walks: the desktop's src-tauri/src/hangout.rs,
 * line for line, so "along the edges" means the same on both. The window
 * itself is service/AvatarOverlayService.kt; Android has to allow it first
 * ("Display over other apps").
 *
 * No Android here: HangOutTest runs it on a plain JVM.
 */
object HangOut {
    /** How far a walk goes a second, in dp, and the gap kept from the screen's edges. */
    const val SPEED_DP = 70.0
    const val MARGIN_DP = 12

    /** After the owner moves it, it stays put this long. */
    const val LEFT_ALONE_MS = 300_000L

    /** Where the window's top left corner may be. */
    data class Room(val l: Double, val t: Double, val r: Double, val b: Double)

    /**
     * Whether it should be out: asked for, not turned off on this phone from
     * its own notification, and not sent away for a while ("go away for an hour").
     */
    fun wanted(x: FaceExtras?, closedHere: Boolean, nowMs: Long): Boolean =
        x?.on("hang") == true && !closedHere && x.awayUntil * 1000 <= nowMs

    /**
     * Whether the figure is what should show when Atlas goes to the background,
     * so Android's small picture-in-picture window must not open by itself and
     * cover for it (the owner, 2026-12-25).
     */
    fun replacesSmallWindow(wanted: Boolean, mayDrawOverApps: Boolean, hasFace: Boolean): Boolean =
        wanted && mayDrawOverApps && hasFace

    /** A whole animal needs more room than an icon's round picture. */
    fun faceDp(size: FloatingIconSize): Int = size.dp * 2

    fun cornerSpot(corner: String, room: Room): Pair<Double, Double> = when (corner) {
        "bl" -> room.l to room.b
        "tr" -> room.r to room.t
        "tl" -> room.l to room.t
        else -> room.r to room.b
    }

    /**
     * The next walk, as the points it goes through. Along the edges it keeps
     * to the sides and the bottom and turns the corners; wandering goes
     * straight there. [a] and [b] are dice, 0 to 1.
     */
    fun walk(place: String, here: Pair<Double, Double>, room: Room, a: Double, b: Double): List<Pair<Double, Double>> {
        val w = max(0.0, room.r - room.l)
        val h = max(0.0, room.b - room.t)
        if (place == "wander") return listOf(room.l + w * a to room.t + h * (0.25 + 0.75 * b))
        if (place != "edges") return emptyList()
        // How far along "down the left, across, up the right" it is.
        val (x, y) = here
        val dl = x - room.l
        val dr = room.r - x
        val db = room.b - y
        val along = if (dl <= dr && dl <= db) y - room.t else if (dr <= db) h + w + db else h + dl
        val whole = max(1.0, 2 * h + w)
        val from = along.coerceIn(0.0, whole)
        // Up to a third of the way, either way; the top third is left out.
        val to = (from + (a - 0.5) * whole * 0.66).coerceIn(h * 0.33, whole - h * 0.33)
        fun at(p: Double) = when {
            p < h -> room.l to room.t + p
            p < h + w -> room.l + p - h to room.b
            else -> room.r to room.b - (p - h - w)
        }
        val corners = listOf(h, h + w).filter { (from < it && it < to) || (to < it && it < from) }
        return listOf(at(from)) + (if (to < from) corners.reversed() else corners).map(::at) + at(to)
    }
}
