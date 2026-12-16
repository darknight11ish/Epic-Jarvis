package com.jarvis.client.voice

/**
 * How long one "Hey Atlas" took, step by step, so the field test can read the
 * delay to Atlas Live opening off the phone itself (`adb logcat -s AtlasWake`).
 *
 * Times only, as milliseconds between steps. NO audio, NO words, NO time of
 * day, nothing stored and nothing sent: one log line per wake, from the
 * listener (`WakeWordService`) and the Live start (`JarvisRuntime`).
 *
 * The steps, in order:
 *  - heard: the phone's spotter fired.
 *  - sent: the clip was cut and posted (the owner's words after the phrase,
 *    plus the pause it waited to be sure they had finished - [Mark.waitedMs]).
 *  - answered: the PC's verdict came back (its wake check, voice check and
 *    speech-to-text, plus the network both ways).
 *  - listening: Atlas Live's microphone was open on this phone (only when
 *    the words were "let's talk").
 *  - line: "I'm listening." began to play.
 *
 * Pure Kotlin: `WakeTimingTest` holds it on a plain JVM. The clock is passed
 * in (`SystemClock.elapsedRealtime()` on the phone).
 */
class WakeTiming {

    /** One wake's marks; null until that step happened. */
    data class Mark(
        val heardAt: Long,
        val sentAt: Long? = null,
        val waitedMs: Long? = null,
        val answeredAt: Long? = null,
        val listeningAt: Long? = null,
        val lineAt: Long? = null,
    )

    @Volatile var last: Mark? = null
        private set

    /** The spotter fired: a new wake starts, the old one is forgotten. */
    fun heard(now: Long) {
        last = Mark(heardAt = now)
    }

    /** The clip went to the PC. Only the first clip after the phrase counts. */
    fun sent(now: Long, waitedMs: Long?) {
        val m = last ?: return
        if (m.sentAt != null) return
        last = m.copy(sentAt = now, waitedMs = waitedMs)
    }

    /** The PC's verdict came back. True only for the first answer to this wake. */
    fun answered(now: Long): Boolean {
        val m = last ?: return false
        if (m.sentAt == null || m.answeredAt != null) return false
        last = m.copy(answeredAt = now)
        return true
    }

    /**
     * Live's microphone is open. Counted only for a wake whose answer came
     * back within [FRESH_MS]: Live started from the button is not a wake.
     */
    fun listening(now: Long) {
        val m = last ?: return
        val answered = m.answeredAt ?: return
        if (m.listeningAt != null || now - answered > FRESH_MS) return
        last = m.copy(listeningAt = now)
    }

    fun line(now: Long) {
        val m = last ?: return
        if (m.listeningAt == null || m.lineAt != null) return
        last = m.copy(lineAt = now)
    }

    /** The log line for the last wake, or null before one has been answered. */
    fun summary(): String? = describe(last)

    companion object {
        const val TAG = "AtlasWake"

        /** The one this app's listener and Live start both mark. */
        val shared = WakeTiming()

        /** How long after the PC's answer Live may open and still count as this wake's. */
        const val FRESH_MS = 15_000L

        fun describe(m: Mark?): String? {
            m ?: return null
            val sent = m.sentAt ?: return null
            val answered = m.answeredAt ?: return null
            val parts = ArrayList<String>()
            parts += "heard->sent ${sent - m.heardAt} ms" +
                (m.waitedMs?.let { " (of which waiting for the pause $it ms)" } ?: "")
            parts += "PC answered ${answered - sent} ms"
            val listening = m.listeningAt
            if (listening != null) {
                parts += "Live listening +${listening - answered} ms"
                m.lineAt?.let { parts += "\"I'm listening\" playing +${it - listening} ms" }
                val fromEnd = (m.waitedMs ?: 0L) + (listening - sent)
                parts += "end of speech to Live listening about $fromEnd ms"
            }
            return parts.joinToString(", ")
        }
    }
}
