package com.jarvis.client.voice

import java.util.Locale

/**
 * What listening for "Hey Atlas" costs, measured on the phone itself.
 *
 * The field test of 2026-12-13 read about 40% of one core and 330 MB while
 * the phone listened, but that reading was for the whole app, so it could
 * not say how much of it is the wake listener's three small models and how
 * much is everything else. This times the spotter's own work and, once a
 * minute, gives one line for the phone's log (`adb logcat -s AtlasWake`):
 * the average time per 80 ms step and what share of one core that is.
 * Numbers only.
 *
 * Pure Kotlin, so `ListenCostTest` holds the arithmetic on a plain JVM.
 */
class ListenCost(private val everyMs: Long = EVERY_MS) {
    private var nanos = 0L
    private var steps = 0
    private var since = -1L

    /**
     * [workNanos] spent on [stepCount] 80 ms steps, at [nowMs] (a monotonic
     * clock). Returns the line once [everyMs] has passed since the first
     * call or the last line, else null.
     */
    fun add(workNanos: Long, stepCount: Int, nowMs: Long): String? {
        if (since < 0) since = nowMs
        nanos += workNanos.coerceAtLeast(0)
        steps += stepCount.coerceAtLeast(0)
        if (nowMs - since < everyMs || steps == 0) return null
        val perStepMs = nanos / 1_000_000.0 / steps
        val share = perStepMs / STEP_MS * 100.0
        val line = String.format(
            Locale.ROOT,
            "listening: %.1f ms of work per 80 ms step (about %.0f%% of one core), %d steps",
            perStepMs,
            share,
            steps,
        )
        nanos = 0L
        steps = 0
        since = nowMs
        return line
    }

    companion object {
        const val EVERY_MS = 60_000L
        const val STEP_MS = 80.0
    }
}
