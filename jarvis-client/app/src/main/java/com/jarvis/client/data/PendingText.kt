package com.jarvis.client.data

/**
 * The ONE text message waiting for the owner to pick who it goes to
 * (2026-12-06, "Contacts backup").
 *
 * When Atlas has no permission to read contacts, a voice text cannot be
 * resolved by name. Rather than fail, the phone holds the words here, in
 * MEMORY ONLY, for [HOLD_MS], and the owner picks the person with Android's own
 * contact picker and taps Send. It is never written to disk, never sent to the
 * PC, and gone after the first of: it is sent, it is cancelled, it expires, the
 * app process ends, or a newer text replaces it.
 *
 * The clock is passed in, so the expiry is proved on the JVM.
 */
object PendingText {
    /** Two minutes. */
    const val HOLD_MS: Long = 120_000L

    private var held: String? = null
    private var until: Long = 0L

    @Synchronized
    fun hold(text: String, nowMs: Long) {
        held = text.takeIf { it.isNotBlank() }
        until = nowMs + HOLD_MS
    }

    /** The waiting words, or null once they expired (and then they are cleared). */
    @Synchronized
    fun peek(nowMs: Long): String? {
        val text = held
        if (text == null || nowMs >= until) {
            held = null
            until = 0L
            return null
        }
        return text
    }

    @Synchronized
    fun clear() {
        held = null
        until = 0L
    }
}
