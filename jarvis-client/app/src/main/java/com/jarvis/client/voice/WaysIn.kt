package com.jarvis.client.voice

/**
 * What a way into Atlas does (the owner, 2026-12-28: "customize how different
 * triggers for Atlas actually end up opening Atlas"). The headphone button and
 * the assistant button first. Pure, so it is tested on the JVM.
 */
enum class WayAction(val wire: String, val label: String) {
    BACKGROUND("live_background", "Start Live in the background"),
    LIVE_SCREEN("live_screen", "Open the Live screen"),
    CHAT("chat", "Open Atlas"),
    LISTEN("listen", "Listen in a small panel");

    /** True when the press itself opens the microphone. */
    val opensMic: Boolean get() = this == BACKGROUND || this == LISTEN

    companion object {
        fun fromWire(wire: String?, fallback: WayAction): WayAction =
            entries.firstOrNull { it.wire == wire } ?: fallback
    }
}

/** Where one call of the assistant (the power button) goes ([WaysIn.assistant]). */
enum class AssistantRoute {
    /** The small panel, listening. */
    PANEL_LISTEN,

    /** The small panel with the microphone left shut: an app asked, not the owner. */
    PANEL_QUIET,

    /** Atlas itself, on the Live screen. */
    LIVE_SCREEN,

    /** Atlas Live started with no screen of Atlas (HeadsetActivity). */
    LIVE_BACKGROUND,

    /** Atlas itself, as it was left. */
    APP,
}

object WaysIn {
    /**
     * What "When I call the assistant (power button)" does for one call.
     * [panelOk]: the small panel may show (AssistPanelRules). [liveOk]:
     * the phone is unlocked and App lock is off. An app asking ([askedByApp])
     * never opens the microphone or starts Live.
     */
    fun assistant(chosen: WayAction, askedByApp: Boolean, panelOk: Boolean, liveOk: Boolean): AssistantRoute =
        when {
            chosen == WayAction.LISTEN && panelOk ->
                if (askedByApp) AssistantRoute.PANEL_QUIET else AssistantRoute.PANEL_LISTEN
            askedByApp -> AssistantRoute.APP
            chosen == WayAction.LIVE_SCREEN -> AssistantRoute.LIVE_SCREEN
            chosen == WayAction.BACKGROUND && liveOk -> AssistantRoute.LIVE_BACKGROUND
            else -> AssistantRoute.APP
        }

    /**
     * Whether the screen in front is read first, when the owner has "Look at
     * this" on. The two Live choices do not: they show no chip saying what was
     * read, and Live has its own screen sharing.
     */
    fun readsScreen(chosen: WayAction, askedByApp: Boolean): Boolean =
        askedByApp || chosen == WayAction.LISTEN || chosen == WayAction.CHAT

    /**
     * The headphone button: with its switch off, a choice that would open the
     * microphone only shows the Live screen, as the button did before.
     */
    fun headset(switchOn: Boolean, chosen: WayAction): WayAction =
        if (!switchOn && chosen.opensMic) WayAction.LIVE_SCREEN else chosen

    const val HEADSET_TITLE = "Holding the headphone button"
    const val ASSISTANT_TITLE = "When I call the assistant (power button)"
    const val NOTE =
        "The small panel needs this phone unlocked, and Atlas not waiting on App lock; " +
            "Live in the background needs App lock off. Otherwise Atlas opens. The " +
            "headphone button also needs the switch above. With \"Look at this\" on, the " +
            "small panel and Open Atlas read the screen in front first; the two Live " +
            "choices do not."
}
