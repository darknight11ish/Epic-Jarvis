package com.jarvis.client.net

/**
 * When a "cannot reach the PC" notice is out of date.
 *
 * The notice is posted by whichever request failed, and used to stay until a
 * new handshake - so it sat beside a header saying "Connected" while requests
 * worked (seen on a real phone, 2026-12-22). It is out of date once the event
 * stream has delivered something a good while AFTER the notice went up, with
 * the link live: the PC is answering.
 *
 * Only notices about reaching the PC. Anything about a key, a model or a
 * refused request stays until it is dismissed.
 */
object ReachNotice {

    /** A frame this long after the notice proves the PC is answering again. */
    const val PROOF_AFTER_MS = 10_000L

    private val KINDS = listOf("pc_unreachable", "connection_dropped", "device_offline", "timeout")

    private val TEXTS: Set<String> = KINDS.map { PlainErrors.shown(it).text }.toSet()

    fun isReach(notice: String): Boolean = notice in TEXTS

    /** Remembers when the current reach notice was first seen. */
    class Watch {
        private var text: String? = null
        private var seenAt = 0L

        fun answeredSince(notice: String, now: Long, lastFrameAt: Long, live: Boolean): Boolean {
            if (!isReach(notice)) {
                text = null
                return false
            }
            if (notice != text) {
                text = notice
                seenAt = now
            }
            return live && lastFrameAt >= seenAt + PROOF_AFTER_MS
        }
    }
}
