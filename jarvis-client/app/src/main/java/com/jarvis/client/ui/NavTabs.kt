package com.jarvis.client.ui

/**
 * Which buttons sit on Home's tabs row, and in what order (2026-12-14).
 *
 * The owner's ask that day: "review and streamline the phone app UI and add
 * greater flexibility". Until then the row was always the same six buttons in
 * the same order. Now the owner picks, in Appearance → Home → "Buttons on
 * the tabs row"; [DEFAULT] is exactly the old row, so nothing changes until they do.
 *
 * Saved as one line of ids ("brain,jobs,live,..."), read back by [parse],
 * which is forgiving on purpose: an unknown id (a newer app's tab, a typo in a
 * restored backup) is skipped, a repeated one counts once, and a saved line
 * that leaves out Settings gets Settings back at the end.
 *
 * Settings can be MOVED but never taken off. Appearance - where this very
 * choice is made - is reached only from Settings, so a row without Settings
 * could lock the owner out of the way to put it back.
 *
 * Pure: no `android.*`, so `NavTabsTest` holds every rule on the JVM.
 */
object NavTabs {

    const val BRAIN = "brain"
    const val JOBS = "jobs"
    const val LIVE = "live"
    const val REMINDERS = "reminders"
    const val SETTINGS = "settings"
    const val HELP = "help"

    /** Today's row, in today's order. */
    val DEFAULT: List<String> = listOf(BRAIN, JOBS, LIVE, REMINDERS, SETTINGS, HELP)

    /** The one tab that may never be hidden. */
    const val ALWAYS = SETTINGS

    // The picker's words (Appearance -> Home), kept here so the test reads them.
    const val TITLE = "Buttons on the tabs row"
    const val CAPTION = "Pick which buttons are on Home's tabs row and their order. " +
        "Fewer buttons get more room each. Settings always stays, because Appearance is opened from it."
    const val LEFT = "Move left"
    const val RIGHT = "Move right"
    const val HIDE = "Hide"
    const val SHOW = "Show"
    const val RESET = "Use the usual six"
    const val ALWAYS_WORDS = "Always on"
    const val HIDDEN_WORDS = "hidden"

    fun leftWords(id: String) = "Move ${label(id)} left"
    fun rightWords(id: String) = "Move ${label(id)} right"
    fun hideWords(id: String) = "Hide ${label(id)} from the row"
    fun showWords(id: String) = "Show ${label(id)} on the row"

    /** The words for each tab in the picker: the same words the row draws. */
    fun label(id: String): String = when (id) {
        BRAIN -> "Brain"
        JOBS -> "Jobs"
        LIVE -> "Live"
        REMINDERS -> "Reminders"
        SETTINGS -> "Settings"
        HELP -> "Help"
        else -> id
    }

    /** Known ids only, each once, with Settings always in. */
    fun clean(tabs: List<String>): List<String> {
        val kept = tabs.filter { it in DEFAULT }.distinct()
        return if (ALWAYS in kept) kept else kept + ALWAYS
    }

    /** The saved line, or [DEFAULT] when nothing was ever saved. */
    fun parse(saved: String?): List<String> =
        if (saved == null) DEFAULT else clean(saved.split(',').map { it.trim() })

    fun encode(tabs: List<String>): String = clean(tabs).joinToString(",")

    /** Show or hide one tab. A shown tab goes back at the END of the row. */
    fun toggle(tabs: List<String>, id: String): List<String> = when {
        id !in DEFAULT || id == ALWAYS -> clean(tabs)
        id in tabs -> clean(tabs - id)
        else -> clean(tabs + id)
    }

    /** Move one shown tab a place earlier ([earlier]) or later. At an end it stays put. */
    fun move(tabs: List<String>, id: String, earlier: Boolean): List<String> {
        val list = clean(tabs).toMutableList()
        val at = list.indexOf(id)
        if (at < 0) return list
        val to = if (earlier) at - 1 else at + 1
        if (to !in list.indices) return list
        list[at] = list[to]
        list[to] = id
        return list
    }

    /** The tabs that are not on the row, in the default order. */
    fun hidden(tabs: List<String>): List<String> = DEFAULT.filter { it !in clean(tabs) }
}
