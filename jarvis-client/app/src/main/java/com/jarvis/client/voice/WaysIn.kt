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
    LISTEN("listen", "Listen once");

    /** True when the press itself opens the microphone. */
    val opensMic: Boolean get() = this == BACKGROUND || this == LISTEN

    companion object {
        fun fromWire(wire: String?, fallback: WayAction): WayAction =
            entries.firstOrNull { it.wire == wire } ?: fallback
    }
}

object WaysIn {
    /**
     * The headphone button: with its switch off, a choice that would open the
     * microphone only shows the Live screen, as the button did before.
     */
    fun headset(switchOn: Boolean, chosen: WayAction): WayAction =
        if (!switchOn && chosen.opensMic) WayAction.LIVE_SCREEN else chosen

    const val HEADSET_TITLE = "Holding the headphone button"
    const val ASSISTANT_TITLE = "Holding the assistant button"
    const val NOTE =
        "Starting Live or listening needs this phone unlocked and App lock off; " +
            "otherwise Atlas opens. The headphone button also needs the switch above. " +
            "With \"Look at this\" on, the assistant button keeps reading the screen instead."
}
