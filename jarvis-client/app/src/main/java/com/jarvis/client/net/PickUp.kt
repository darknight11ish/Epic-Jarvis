package com.jarvis.client.net

/**
 * "Offer to pick up where we left off" (a personal touch, 2026-12-12): when
 * the owner starts a new chat, Home shows ONE line offering to reopen the
 * last chat. Nothing else changes: the offer only reopens a chat the owner
 * already kept, and only when they tap it.
 *
 * The same rules as the desktop's `pickUpRow` (hud-history.js), so both apps
 * offer the same chat: the newest row that is not the chat already open, not
 * archived, a kind "Continue this chat" may carry on, updated within the last
 * week, and worth going back to ([worthReturning]; 2026-12-30, the owner was
 * offered "what is five plus three"). Only the newest is ever considered: when
 * it was a quick question, nothing is offered. Pure, so a JVM test pins it.
 */
object PickUp {
    /** The touch's id on the PC (`jarvis_manner.TOUCHES`). */
    const val TOUCH_ID = "pick_up"

    /** Older than a week is not "where we left off". */
    const val MAX_AGE_SECONDS = 7L * 24 * 60 * 60

    /** How many rows the offer reads: the newest few are enough. */
    const val LIMIT = 3

    /** Longest title shown in the line, so it stays one line. */
    const val TITLE_MAX = 60

    /** The tap that reopens it, and the one that hides the line. */
    const val OPEN = "Pick up"
    const val NOT_NOW = "Not now"

    /**
     * Stored messages (the owner's and Atlas's both count) before a chat that
     * is neither pinned nor filed is more than a quick question: five is at
     * least three questions.
     */
    const val MIN_TURNS = 5

    /** Pinned or filed by the owner, or long enough to be a piece of work. */
    fun worthReturning(row: ChatLog.Summary): Boolean =
        row.pinned || row.tagId != null || (row.turns ?: 0) >= MIN_TURNS

    /** The chat to offer, or null. */
    data class Offer(val id: String, val title: String) {
        val words: String get() = words(title)
    }

    /** Whether the touch is on, from `GET /api/manner`. Off when the PC does not send it. */
    fun on(view: Manner.View?): Boolean = view?.touches?.any { it.id == TOUCH_ID && it.on } == true

    /**
     * The newest row worth offering. [current] is the chat Home is already in
     * (never offered back to itself); [skipped] is one the owner said "Not now"
     * to; [nowSeconds] is the clock, in the list's own unix seconds.
     */
    fun pick(
        rows: List<ChatLog.Summary>,
        current: String?,
        skipped: String?,
        nowSeconds: Long,
    ): Offer? {
        // The list comes newest first, the same order the desktop reads it in.
        val row = rows.firstOrNull { it.id != current } ?: return null
        if (row.id == skipped) return null
        if (row.archived) return null
        if (row.kind !in ChatLog.CONTINUABLE) return null
        if (!worthReturning(row)) return null
        val updated = row.updated ?: return null
        if (nowSeconds - updated > MAX_AGE_SECONDS) return null
        return Offer(row.id, shortTitle(row.title))
    }

    /** The title, cut to one line. */
    fun shortTitle(title: String): String {
        val flat = title.replace(Regex("\\s+"), " ").trim()
            .takeUnless { it.isEmpty() || it == ChatLog.UNTITLED } ?: "(no title)"
        return if (flat.length <= TITLE_MAX) flat else flat.take(TITLE_MAX - 1).trimEnd() + "…"
    }

    /** The one line Home shows. */
    // A title that already ends a sentence needs no second mark.
    fun words(title: String): String =
        "Pick up where we left off: “$title”" + if (title.lastOrNull()?.let { it in "?.!" } == true) "" else "?"
}
