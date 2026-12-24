package com.jarvis.client.ui

/**
 * Dots on Home's tabs row (2026-12-19, the owner chose all eight of the
 * Claude and Claude Duet ideas; this is "dots on the phone's tabs"): a small
 * dot on a tab while something there waits for you, like the dots on Claude
 * Duet's own bottom bar. On by default since 2026-12-24 (Appearance, "Dots on tabs", or "turn
 * on tab dots" by chat).
 *
 * Which tab gets one, and why:
 *  - Jobs: an approval card waits, or something in the digest wants you
 *    (the same count the tab's own "Jobs · 3" already shows).
 *  - Live: Live is on, on this phone or the PC, and this is not the Live
 *    screen - so a session left running somewhere is never invisible.
 * The other tabs have nothing that waits on you, so they never get one.
 *
 * Pure, no Android: `TabDotsTest`.
 */
object TabDots {
    const val TITLE = "Dots on tabs"
    const val CAPTION = "A small dot on Jobs while something waits for you, and on Live while " +
        "Live is on somewhere."

    /** The tabs that wear a dot now. */
    fun dotted(
        enabled: Boolean,
        pendingCards: Int,
        attention: Int,
        liveOn: Boolean,
    ): Set<String> {
        if (!enabled) return emptySet()
        val out = linkedSetOf<String>()
        if (pendingCards > 0 || attention > 0) out += NavTabs.JOBS
        if (liveOn) out += NavTabs.LIVE
        return out
    }

    /** What a screen reader hears after the tab's name. */
    fun spoken(tab: String): String = when (tab) {
        NavTabs.JOBS -> "something is waiting for you"
        NavTabs.LIVE -> "Live is on"
        else -> ""
    }
}
