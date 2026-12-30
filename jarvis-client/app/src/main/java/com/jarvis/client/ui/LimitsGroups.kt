package com.jarvis.client.ui

/**
 * The Limits card's rows, sorted under small headings (2026-12-14).
 *
 * The owner's ask that day: "review and streamline the phone app UI and add
 * greater flexibility". The review found the card a flat list of twenty-one
 * rows in the PC's order, with Atlas Live's own seven settings somewhere in
 * the middle. This puts each row under a heading by its KEY, so the PC needs
 * no change and an older or newer PC keeps working:
 *
 *  - every `live_*` row is Atlas Live, including ones a newer PC adds
 *    (the start-words rows of 2026-12-13 are `live_*` too);
 *  - a key this app does not know goes under "Other", never dropped;
 *  - inside a heading the PC's own order is kept;
 *  - a heading with no rows is not drawn.
 *
 * Atlas Live comes FIRST because the Live screen's "Live settings" button
 * opens Settings at this card, and the rows it means must be the first ones
 * the owner sees there.
 *
 * Pure: no `android.*`, so `LimitsGroupsTest` holds every rule on the JVM.
 */
object LimitsGroups {

    const val LIVE = "Atlas Live"
    const val APPROVALS = "Approvals and undo"
    const val QUIET = "Quiet hours"
    const val VOICE = "Voice"
    const val BACKGROUND = "Background jobs and watching"
    const val MEMORY = "Memory, chats and study"
    const val OTHER = "Other"

    /** The headings, in the order they are drawn. */
    val ORDER: List<String> = listOf(LIVE, APPROVALS, QUIET, VOICE, BACKGROUND, MEMORY, OTHER)

    private val BY_KEY: Map<String, String> = mapOf(
        "approval_wait" to APPROVALS,
        "undo_window" to APPROVALS,
        "trusted_actions" to APPROVALS,
        "voice_on_graphics_card" to VOICE,
        "voice_bar" to VOICE,
        "jobs_per_tick" to BACKGROUND,
        "watch_star_jump" to BACKGROUND,
        "watch_star_floor" to BACKGROUND,
        "study_run_cards" to MEMORY,
        "tag_suggest_age" to MEMORY,
        "memory_people" to MEMORY,
        // How much of a chat and of memory one question carries (2026-12-15):
        // the PC's rows for the earlier questions Atlas re-reads, the one
        // total cap on remembered text, and the full-tool-list switch. A PC
        // without them simply never sends these keys.
        "chat_history_exchanges" to MEMORY,
        "memory_total_chars" to MEMORY,
        "tools_full_list_fallback" to MEMORY,
        // Steadier tool picking and the switched-off tool line (2026-12-27).
        "steady_tool_picking" to MEMORY,
        "say_missed_tool" to MEMORY,
    )

    /** The heading one row goes under. */
    fun headingFor(key: String): String = when {
        key.startsWith("live_") -> LIVE
        key.startsWith("standby_hours_") -> QUIET
        else -> BY_KEY[key] ?: OTHER
    }

    /**
     * Whether a row belongs to Atlas Live's own Settings section (2026-12-14,
     * the owner's "2b"), which draws these rows instead of the Limits card.
     */
    fun isLive(key: String): Boolean = headingFor(key) == LIVE

    /**
     * The Atlas Live rows shown first (2026-12-29, the owner's approved
     * drawing: a shorter list with the finer settings under Advanced), in the
     * order drawn. Every other `live_*` row, including a newer PC's, goes
     * under Advanced, so nothing is ever dropped.
     */
    val LIVE_MAIN: List<String> = listOf(
        "live_speed", "live_idle_seconds", "live_wake_alone_starts", "live_hold_words",
    )

    /** [items] (all Live rows) as the main ones, in [LIVE_MAIN] order, and the rest. */
    fun <T> splitLive(items: List<T>, key: (T) -> String): Pair<List<T>, List<T>> {
        val main = LIVE_MAIN.mapNotNull { k -> items.firstOrNull { key(it) == k } }
        return main to items.filterNot { key(it) in LIVE_MAIN }
    }

    /**
     * [items] under their headings, in [ORDER], each heading's items in the
     * order they came. Empty headings are left out.
     */
    fun <T> group(items: List<T>, key: (T) -> String): List<Pair<String, List<T>>> {
        val byHeading = items.groupBy { headingFor(key(it)) }
        return ORDER.mapNotNull { heading -> byHeading[heading]?.let { heading to it } }
    }
}
