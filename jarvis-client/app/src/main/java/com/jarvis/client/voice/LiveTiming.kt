package com.jarvis.client.voice

/**
 * Where one Atlas Live answer's seconds went, measured on THIS phone
 * (2026-12-19, the owner's "All three" after the 2026-12-18 field test: Live
 * took 4.5 to 23 seconds to answer, and the PC's own steps added up to about
 * 3.5). The PC times what happens on the PC (`/api/voice/live` timings); these
 * are the parts only the phone can see - sending the clip over Wi-Fi and
 * hearing back, the answer's words arriving, and its first sound playing.
 *
 * NUMBERS ONLY: milliseconds on one clock (`SystemClock.elapsedRealtime`).
 * Never a word of the question or the answer. Kept on the phone: shown on the
 * Live screen and written to the log (`adb logcat -s AtlasLiveTiming`).
 *
 * Pure Kotlin, so `LiveTimingTest` holds the arithmetic on a plain JVM.
 */
data class LiveTiming(
    /** How long the phone waited after you stopped talking before it sent the clip (`waited_ms`). */
    val waitedMs: Long? = null,
    /** The clip was ready to send. */
    val clipAt: Long = 0L,
    /** The PC answered with your words (sending + speech to text + the voice check). */
    val heardAt: Long? = null,
    /** The answer's first words reached the phone (the model's thinking). */
    val wordsAt: Long? = null,
    /** The answer's first sound started playing (making and fetching the sound). */
    val soundAt: Long? = null,
) {
    /** Sending the clip and the PC turning it into words. */
    val hearingMs: Long? get() = heardAt?.let { it - clipAt }

    /** From the words to the answer's first words. */
    val thinkingMs: Long? get() = between(heardAt, wordsAt)

    /** From the first words to the first sound playing. */
    val speakingMs: Long? get() = between(wordsAt, soundAt)

    /** From you finishing to the first sound, as this phone saw it. */
    val totalMs: Long? get() = soundAt?.let { it - clipAt + (waitedMs ?: 0L) }

    /** One line, or null until the first sound has played. */
    fun line(): String? {
        val total = totalMs ?: return null
        val parts = listOfNotNull(
            waitedMs?.let { "waiting for you to finish ${secs(it)}" },
            hearingMs?.let { "sending and hearing ${secs(it)}" },
            thinkingMs?.let { "thinking ${secs(it)}" },
            speakingMs?.let { "making the sound ${secs(it)}" },
        )
        return "Last answer: ${secs(total)} to the first sound" +
            if (parts.isEmpty()) "." else " (" + parts.joinToString(", ") + ")."
    }

    /** The same numbers for the log, in milliseconds. */
    fun logLine(): String =
        "waited=${waitedMs ?: -1} hearing=${hearingMs ?: -1} thinking=${thinkingMs ?: -1} " +
            "speaking=${speakingMs ?: -1} total=${totalMs ?: -1}"

    companion object {
        private fun between(a: Long?, b: Long?): Long? =
            if (a != null && b != null) (b - a).coerceAtLeast(0L) else null

        /** "1.2 s". */
        fun secs(ms: Long): String =
            "%.1f s".format(java.util.Locale.ROOT, ms.coerceAtLeast(0L) / 1000.0)
    }
}
