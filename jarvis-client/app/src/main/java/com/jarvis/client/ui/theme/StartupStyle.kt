package com.jarvis.client.ui.theme

/**
 * The start-up animation (2026-12-31, the owner: "Let me switch between
 * them"). The PC's copy is startup-anim.js: same ids, names and words.
 * Drawn by ui/StartupAnimation.kt.
 */
enum class StartupStyle(val id: String, val label: String) {
    SKY("sky", "Holding the sky"),
    MAP("map", "The map book"),
    PLEIADES("pleiades", "His daughters"),
    OFF("off", "Off"),
    ;

    companion object {
        const val TITLE = "Start-up animation"
        const val CAPTION = "Plays for under a second when Atlas opens. Click or tap to skip. " +
            "Stays off when this device asks for less motion. " +
            "Or ask Atlas: \"turn off the startup animation\"."

        /** The whole thing, fade included (the PC's STARTUP_MS). */
        const val MS = 900

        fun byId(id: String?): StartupStyle = entries.firstOrNull { it.id == id } ?: SKY
    }
}
