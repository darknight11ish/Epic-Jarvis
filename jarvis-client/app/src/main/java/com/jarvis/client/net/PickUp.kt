package com.jarvis.client.net

/**
 * "Offer to pick up where we left off" (a personal touch, 2026-12-12; narrowed
 * by the owner on 2026-12-23): on an empty Home, ONE line offering to go back
 * to the last chat - only when it was used in the last half hour and Atlas's
 * last answer ended by asking the owner something. The line quotes that
 * question. A finished chat is never offered; showing nothing is the normal
 * case. It only reopens a chat already kept, and only on a tap.
 *
 * The same rules as the desktop's `pickUpRow` and `pickUpQuestion`
 * (hud-history.js). Pure, so a JVM test pins it.
 */
object PickUp {
    /** The touch's id on the PC (`jarvis_manner.TOUCHES`). */
    const val TOUCH_ID = "pick_up"

    /** Older than this is not the conversation we are having. */
    const val MAX_AGE_SECONDS = 30L * 60

    /** How many rows the offer reads: the newest few are enough. */
    const val LIMIT = 3

    /** Longest question shown in the line. */
    const val QUESTION_MAX = 90

    /** The tap that reopens it, and the one that hides the line. */
    const val OPEN = "Pick up"
    const val NOT_NOW = "Not now"

    /** Polite sign-offs that end in "?" but leave nothing open. */
    private val SIGN_OFF = Regex(
        "\\b(anything else|something else|can i help|help (you )?with|like (me )?to (know|explain|hear) more|" +
            "want (me )?to (know|explain|hear) more|want to know more|does (that|this) (help|make sense|work)|" +
            "any (other |more )?questions)\\b",
        RegexOption.IGNORE_CASE,
    )

    /** The chat to offer, or null. */
    data class Offer(val id: String, val question: String) {
        val words: String get() = words(question)
    }

    /** Whether the touch is on, from `GET /api/manner`. Off when the PC does not send it. */
    fun on(view: Manner.View?): Boolean = view?.touches?.any { it.id == TOUCH_ID && it.on } == true

    /**
     * The newest row that may be offered. [current] is the chat Home is already
     * in (never offered back to itself); [skipped] is one the owner said "Not
     * now" to; [nowSeconds] is the clock, in the list's own unix seconds.
     * Whether it is offered at all is then [question]'s answer.
     */
    fun pick(
        rows: List<ChatLog.Summary>,
        current: String?,
        skipped: String?,
        nowSeconds: Long,
    ): ChatLog.Summary? {
        // The list comes newest first, the same order the desktop reads it in.
        val row = rows.firstOrNull { it.id != current } ?: return null
        if (row.id == skipped) return null
        if (row.archived) return null
        if (row.kind !in ChatLog.CONTINUABLE) return null
        val updated = row.updated ?: return null
        if (nowSeconds - updated > MAX_AGE_SECONDS) return null
        return row
    }

    /**
     * The question Atlas's last answer ended on, or null when the chat is not
     * waiting on the owner (finished, or the last word was the owner's).
     */
    fun question(turns: List<ChatLog.Turn>): String? {
        val last = turns.lastOrNull()?.takeIf { it.role == "assistant" } ?: return null
        val line = last.text.lines().lastOrNull { it.isNotBlank() }
            ?.replace(Regex("[*_`#>]+"), "")
            ?.replace(Regex("\\s+"), " ")
            ?.replace(Regex("^ ?(?:[-•]|\\d+\\.) "), "")
            ?.trim() ?: return null
        val q = line.split(Regex("[.!?][\"”')]* ")).last().trimEnd('"', '”', '\'', ')').trim()
        if (q.length < 2 || !q.endsWith("?") || SIGN_OFF.containsMatchIn(q)) return null
        return if (q.length <= QUESTION_MAX) q else q.take(QUESTION_MAX - 1).trimEnd() + "…"
    }

    /** The one line Home shows. */
    fun words(question: String): String = "Atlas asked: “$question”"
}
