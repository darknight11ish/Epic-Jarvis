package com.jarvis.client.net

/**
 * "Rewrite with Atlas" in any app's text menu (2026-12-12, round 2 of the
 * owner's "add everything" list). The owner selects words in another app and
 * picks it; Atlas opens with the words held as a Shared text chip (outside
 * text, tagged "shared", never learned from - the same path as the Share sheet)
 * and a suggested question in the box. Nothing is sent until the owner taps
 * Send, and the words can be changed or dropped first. The PC's own model
 * rewrites them; they never go anywhere else.
 *
 * The answer comes back in the chat with its Copy button; the new words are
 * not written into the other app by themselves.
 *
 * Pure Kotlin, so `RewriteTextTest` holds the rules on a plain JVM.
 */
object RewriteText {
    /** Android's text-selection menu action (`Intent.ACTION_PROCESS_TEXT`). */
    const val ACTION = "android.intent.action.PROCESS_TEXT"

    /** The selected words (`Intent.EXTRA_PROCESS_TEXT`). */
    const val EXTRA = "android.intent.extra.PROCESS_TEXT"

    /** The suggested question, put in the box only when the box is empty. */
    const val ASK = "Rewrite the shared text so it reads clearly, in my own voice. Give me only the new text."

    /** More words than this are cut, so a whole page selected by mistake is not sent as one chip. */
    const val MAX_CHARS = 4000

    /** The words to hold, or null when there are none. */
    fun take(raw: CharSequence?): String? {
        val s = raw?.toString()?.trim().orEmpty()
        if (s.isEmpty()) return null
        return if (s.length > MAX_CHARS) s.take(MAX_CHARS).trimEnd() else s
    }

    /** What the box should hold: the owner's own words are never replaced. */
    fun draftFor(current: String): String = if (current.isBlank()) ASK else current
}
