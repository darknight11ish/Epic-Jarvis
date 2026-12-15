package com.jarvis.client.data

/**
 * "Live activity panel" (Settings -> How it looks -> Floating Jarvis, under
 * the floating face it shares the circle with; the owner's request of
 * 2026-12-14): when the small panel that shows what Atlas is doing on the PC
 * and the phone opens by itself.
 *
 * In every mode but [OFF], a small status pill shows at the top of the screen
 * while Atlas is working, and a tap on it opens the panel. The mode only says
 * when the panel opens WITHOUT that tap. Closing the panel keeps it closed
 * until the next run.
 *
 * Saved on this phone only ([ClientSettings.activityPanel]), like every other
 * display setting - nothing about it reaches the PC, and there is no route.
 * Pure, no Android: `ActivityPanelTest`.
 */
enum class ActivityPanelMode(val wire: String, val label: String, val about: String) {
    OFF(
        "off",
        "Off",
        "No panel and no pill. Stop everything on Home still works.",
    ),
    DEVICES(
        "devices",
        "Driving devices",
        "The panel opens by itself while Atlas clicks, types or taps on your PC or phone. " +
            "The rest of the time a small pill shows while Atlas works, and a tap opens the panel.",
    ),
    ALWAYS(
        "always",
        "Any work",
        "The panel opens by itself as soon as Atlas starts on anything.",
    ),
    ;

    companion object {
        /** The default: open while Atlas drives a device, which is what the panel is for. */
        val DEFAULT = DEVICES

        /** A saved value, or [DEFAULT] for a phone that never chose (or an unknown value). */
        fun fromWire(saved: String?): ActivityPanelMode =
            entries.firstOrNull { it.wire == saved } ?: DEFAULT
    }
}
