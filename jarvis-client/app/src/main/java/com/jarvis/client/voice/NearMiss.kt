package com.jarvis.client.voice

import kotlin.math.max

/**
 * "Did it nearly hear me?" - the phone's spotter scores every 80 ms, and only
 * a score at or over the bar wakes it. The field test of 2026-12-13 found the
 * phone heard "Hey Atlas" about 1 time in 5, and nothing on the phone could
 * say whether the other 4 scored JUST under the bar (then "More sensitive",
 * or more training clips, would help) or nowhere near it (then the sound
 * itself is the problem: distance, the microphone, a voice unlike the one the
 * wake word was trained on).
 *
 * This watches the scores that did NOT wake it. A run of scores at or above
 * [fraction] of the bar, that never reached the bar, followed by [quietSteps]
 * scores below that, is one near miss; [step] returns its highest score then.
 * Numbers only: no audio is kept, and nothing about it leaves the phone
 * except as a count in WakeStats and a line in the phone's own log.
 *
 * Pure Kotlin, so `NearMissTest` holds it on a plain JVM.
 */
class NearMiss(
    private val fraction: Float = NEAR_FRACTION,
    private val quietSteps: Int = QUIET_STEPS,
) {
    private var peak = 0f
    private var quiet = 0

    /**
     * One spotter score against [threshold] (the bar that wakes it). Returns
     * the near miss's highest score when one has just ended, else null.
     */
    fun step(score: Float, threshold: Float): Float? {
        if (score >= threshold) {
            // It woke: whatever was building up was not a miss.
            reset()
            return null
        }
        if (score >= fraction * threshold) {
            peak = max(peak, score)
            quiet = 0
            return null
        }
        if (peak <= 0f) return null
        quiet++
        if (quiet < quietSteps) return null
        val p = peak
        reset()
        return p
    }

    /** Forgets a run in progress (the listener reopened, or it woke). */
    fun reset() {
        peak = 0f
        quiet = 0
    }

    companion object {
        /** A score at least half the bar counts as "close". */
        const val NEAR_FRACTION = 0.5f

        /** Six 80 ms steps (about half a second) under that ends the run. */
        const val QUIET_STEPS = 6
    }
}
