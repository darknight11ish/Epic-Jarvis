package com.jarvis.client.face

import com.jarvis.client.FaceState

/**
 * "Balanced" (the owner's pick of 2026-12-24, of three ways the faces could
 * share the battery): full movement while he uses it, gentle when it is left
 * alone, when the battery is low or the phone is warm, and dozing when it has
 * been left alone for long. "Keep it lively" ([com.jarvis.client.data.FaceTuning.lively])
 * turns all of it off.
 *
 * Two things cost battery here: how often a face is drawn, and the picture of
 * a place behind it, which the processor paints up to twelve times a second.
 * Gentle and dozing spare both. Nothing here changes what Atlas does, only how
 * often its face moves, and listening, thinking, talking, a new question for
 * the owner or a touch brings it straight back.
 *
 * Pure, so it is tested without a phone; [FaceQuality.ease] holds the live one.
 */
enum class Ease {
    /** As lively as the owner's own settings say. */
    FULL,

    /** Half the movement, drawn half as often, the place behind it held still. */
    GENTLE,

    /** Asleep, drawn [FaceEase.DOZE_FPS] times a second. */
    DOZE,
}

/** What the phone says about its own power. The defaults ease nothing. */
data class FacePower(
    val percent: Int = 100,
    val charging: Boolean = false,
    /** 0 cool, 1 warm, 2 hot (PowerWatch.heatLevel). */
    val heat: Int = 0,
    /** Android's Battery Saver, or the face's own. */
    val saver: Boolean = false,
) {
    /** Low enough to ease off: never while it is on the charger. */
    val low: Boolean get() = percent <= FaceEase.LOW_PERCENT && !charging
}

object FaceEase {
    /** Left alone this long, it moves gently. */
    const val GENTLE_AFTER_MS = 30_000L

    /** ...and this long, it dozes. */
    const val DOZE_AFTER_MS = 600_000L

    /** At or under this much battery it moves gently at once. */
    const val LOW_PERCENT = 20

    /** The most frames a second of the big face on Home and in Atlas Live while [Ease.GENTLE]. */
    const val GENTLE_FPS = 30

    /** ...of any face while [Ease.DOZE]. */
    const val DOZE_FPS = 10

    /** The face over other apps, which is a tenth the size: talking, resting, gentle. */
    const val FLOATING_TALK_FPS = 60
    const val FLOATING_REST_FPS = 30
    const val FLOATING_GENTLE_FPS = 15

    /** Atlas is doing something with the owner: the face is never eased then. */
    fun busy(state: FaceState): Boolean = talking(state) || state == FaceState.THINKING

    /** Said or heard aloud, which is when a small face is watched most closely. */
    fun talking(state: FaceState): Boolean = state == FaceState.LISTENING || state == FaceState.SPEAKING

    /**
     * Waiting for the owner: a yes, or something that went wrong. Lively when
     * it begins, as if it had been touched; then, since nobody may come for
     * hours, gentle like any face left alone - but never asleep.
     */
    fun waiting(state: FaceState): Boolean = state == FaceState.APPROVAL || state == FaceState.ERROR

    /**
     * How far to ease off.
     *
     * @param aloneMs since the owner last touched Atlas or its face, spoke with
     *   it, or unlocked the phone.
     * @param company it is keeping the owner company through something long - a
     *   video watched together, a focus session - or [waiting] for him, so it
     *   never falls asleep.
     */
    fun level(lively: Boolean, busy: Boolean, power: FacePower, aloneMs: Long, company: Boolean = false): Ease {
        val e = alone(lively, busy, power, aloneMs)
        return if (company && e == Ease.DOZE) Ease.GENTLE else e
    }

    private fun alone(lively: Boolean, busy: Boolean, power: FacePower, aloneMs: Long): Ease = when {
        lively || busy -> Ease.FULL
        // Under Battery Saver there is no long wait: it dozes as soon as it is left alone.
        power.saver -> if (aloneMs >= GENTLE_AFTER_MS) Ease.DOZE else Ease.GENTLE
        // A charger lifts everything but heat, which charging itself can cause.
        power.charging && power.heat == 0 -> Ease.FULL
        aloneMs >= DOZE_AFTER_MS -> Ease.DOZE
        power.low || power.heat >= 1 || aloneMs >= GENTLE_AFTER_MS -> Ease.GENTLE
        else -> Ease.FULL
    }

    /**
     * [fps] (0: every frame) after easing. [moment]: something short is
     * playing that would stutter - a trick, a reaction to a video, being
     * stroked - and plays as it always has.
     */
    fun cap(fps: Int, ease: Ease, moment: Boolean = false): Int {
        val most = when {
            moment || ease == Ease.FULL -> return fps
            ease == Ease.GENTLE -> GENTLE_FPS
            else -> DOZE_FPS
        }
        return if (fps == 0) most else minOf(fps, most)
    }

    /** Frames a second for the face over other apps. [quick]: [talking], or a [cap] moment. */
    fun floatingFps(ease: Ease, quick: Boolean, saver: Boolean): Int = when {
        quick -> if (saver) FLOATING_REST_FPS else FLOATING_TALK_FPS
        ease == Ease.FULL -> FLOATING_REST_FPS
        ease == Ease.GENTLE -> FLOATING_GENTLE_FPS
        else -> DOZE_FPS
    }
}
