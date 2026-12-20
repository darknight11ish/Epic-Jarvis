package com.jarvis.client.voice

/**
 * Plain counters for "Hey Atlas" on THIS phone, so the question "does it wake
 * by mistake, and what does it cost in battery?" can finally be answered with
 * numbers from the owner's own pocket (docs/field-tests/2026-12-11-hey-atlas-phone.md).
 *
 * WHAT IS KEPT: whole numbers only - how many times the phone's spotter fired,
 * what the PC did with each clip, how often it came close
 * without waking (NearMiss), how long the listener was switched on, and
 * how far the battery fell. NO audio, NO words, NO times of day. They stay on
 * this phone (never sent anywhere) and a Reset clears them.
 *
 * WHAT IT IS NOT: a measure of false accepts per hour. The PC re-checks every
 * clip, so "the PC ignored it" is the closest sign of a wrong wake, but it also
 * covers a real wake in someone else's voice. The sentence shown says so.
 *
 * Pure Kotlin, so `WakeStatsTest` holds the arithmetic on a plain JVM.
 */
data class WakeStats(
    /** The spotter fired and a clip was cut. */
    val heard: Int = 0,
    /** The PC took it as the owner saying "Hey Atlas" (answered, or waiting for the next sentence). */
    val accepted: Int = 0,
    /** The PC dropped it: not the phrase, or not the owner's voice. The nearest thing to a wrong wake. */
    val ignored: Int = 0,
    /** Heard, but nothing was sent because the link was down. */
    val notSent: Int = 0,
    /** Milliseconds the listener was switched on. */
    val listenMs: Long = 0,
    /** Battery percent points lost in counted sessions (never charging, long enough). */
    val dropPct: Int = 0,
    /** Milliseconds of those counted sessions. */
    val dropMs: Long = 0,
    /**
     * The owner's real "Hey Atlas", answered on the PC's own microphone
     * because it heard the same words too (the PC's `other_device`). Kept
     * apart from [ignored], which is read as the sign of a wrong wake.
     */
    val otherDevice: Int = 0,
    /**
     * The spotter came close (at least half the bar) but did not wake
     * ([NearMiss]). Many of these beside few [heard] says the phrase is
     * being said but scoring just under the bar (field test, 2026-12-13).
     */
    val nearMiss: Int = 0,
) {
    fun onHeard() = copy(heard = heard + 1)

    fun onVerdict(v: WakeRules.Verdict): WakeStats = when (v) {
        WakeRules.Verdict.ANSWER, WakeRules.Verdict.AWAKE, WakeRules.Verdict.TOO_SHORT -> copy(accepted = accepted + 1)
        WakeRules.Verdict.IGNORE -> copy(ignored = ignored + 1)
        WakeRules.Verdict.STOP -> this
    }

    fun onNotSent() = copy(notSent = notSent + 1)

    fun onOtherDevice() = copy(otherDevice = otherDevice + 1)

    fun onNearMiss() = copy(nearMiss = nearMiss + 1)

    /**
     * One finished listening session. [startPct] and [endPct] are battery
     * percents (null if unknown); [charged] is true if the phone was on a
     * charger at either end. A session counts for battery only if it was at
     * least [MIN_BATTERY_MS] long and never charged.
     */
    fun onSession(ms: Long, startPct: Int?, endPct: Int?, charged: Boolean): WakeStats {
        val t = copy(listenMs = listenMs + ms.coerceAtLeast(0))
        if (charged || startPct == null || endPct == null || ms < MIN_BATTERY_MS) return t
        return t.copy(dropPct = t.dropPct + (startPct - endPct).coerceAtLeast(0), dropMs = t.dropMs + ms)
    }

    fun encode(): String =
        listOf(heard, accepted, ignored, notSent, listenMs, dropPct, dropMs, otherDevice, nearMiss).joinToString(",")

    /** The owner-facing sentence, or null while there is nothing to say yet. */
    fun sentence(liveMs: Long = 0L): String? {
        // [liveMs]: the session still running, which [listenMs] only gains
        // when it ends (field test 2026-12-18, finding 14).
        val listenMs = listenMs + liveMs.coerceAtLeast(0L)
        if (heard == 0 && listenMs < HOUR_MS / 4) return null
        val hours = listenMs / HOUR_MS.toDouble()
        val parts = ArrayList<String>()
        parts += "Switched on for ${hoursText(listenMs)}: heard \"${OrtWakeModels.WAKE_PHRASE}\" $heard time${if (heard == 1) "" else "s"}, " +
            "your PC took $accepted and ignored $ignored" +
            (if (otherDevice > 0) ", $otherDevice answered on your PC instead" else "") +
            (if (notSent > 0) ", $notSent not sent (link down)" else "") + "." +
            (if (nearMiss > 0) " It came close $nearMiss more time${if (nearMiss == 1) "" else "s"} but stayed under the bar." else "")
        if (ignored > 0 && hours >= 1.0) {
            parts += "That is about ${"%.1f".format(java.util.Locale.ROOT, ignored / hours)} ignored per hour - the nearest sign of wrong wake-ups, " +
                "though it also counts someone else's voice."
        }
        if (dropMs >= MIN_BATTERY_MS) {
            parts += "Battery fell about ${"%.1f".format(java.util.Locale.ROOT, dropPct * HOUR_MS / dropMs.toDouble())}% per hour while listening (not charging)."
        }
        return parts.joinToString(" ")
    }

    companion object {
        const val HOUR_MS = 3_600_000L
        const val MIN_BATTERY_MS = 30 * 60_000L

        fun hoursText(ms: Long): String =
            if (ms < HOUR_MS) "${ms / 60_000L} min" else "%.1f h".format(java.util.Locale.ROOT, ms / HOUR_MS.toDouble())

        fun decode(s: String?): WakeStats {
            val p = s?.split(",")?.map { it.trim() } ?: return WakeStats()
            // 7 numbers before the other-device count was added (2026-12-12);
            // 8 until the near-miss count (2026-12-13); 9 since.
            if (p.size !in 7..9) return WakeStats()
            return runCatching {
                WakeStats(
                    p[0].toInt(), p[1].toInt(), p[2].toInt(), p[3].toInt(), p[4].toLong(), p[5].toInt(), p[6].toLong(),
                    if (p.size >= 8) p[7].toInt() else 0,
                    if (p.size >= 9) p[8].toInt() else 0,
                )
            }.getOrDefault(WakeStats())
        }
    }
}
