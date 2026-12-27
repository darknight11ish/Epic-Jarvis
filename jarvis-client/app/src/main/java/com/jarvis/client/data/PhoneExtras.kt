package com.jarvis.client.data

/**
 * The switches for Atlas's extra ways into Android (the owner's pick of
 * 2026-12-27): the small panel over other apps, briefs that play by
 * themselves, and Atlas in the car. All are off until the owner turns them
 * on, all are this phone's own, and none of them is sent to the PC.
 *
 * Pure, so `PhoneExtrasTest` runs it on a plain JVM.
 */
object PhoneExtras {

    enum class Switch(val key: String, val said: String) {
        /** Holding the assistant button opens a small panel, not the whole app. */
        PANEL("assist_panel", "the Atlas panel over other apps"),

        /** The panel starts listening as it opens. */
        PANEL_LISTEN("assist_panel_listen", "listening as the panel opens"),
    }
}
