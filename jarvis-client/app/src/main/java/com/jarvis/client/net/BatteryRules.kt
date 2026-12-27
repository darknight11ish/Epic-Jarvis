package com.jarvis.client.net

/**
 * What Atlas does about Android saving battery (the owner's "All of the above
 * with flexibility on any of them", 2026-12-26). Pure Kotlin, so
 * `BatteryRulesTest` holds every decision on a plain JVM.
 *
 * Anything that changes how Atlas behaves starts as it was before and is the
 * owner's to turn on. Warnings, keeping a download going and letting go of the
 * phone's model when memory runs out are on, and each can be turned off.
 */
object BatteryRules {

    /** "off"; "saver" (while Android's Battery Saver is on); "low" (that, or under [LOW_PERCENT]%). */
    val MODES = listOf("off", "saver", "low")

    /** The longest wait between tries while the PC cannot be reached. "30s" is how it was. */
    val RETRIES = listOf("30s", "2m", "5m")

    const val LOW_PERCENT = 30

    /** How many tries are made at the usual pace before the longer wait is used. */
    const val QUICK_TRIES = 6

    fun mode(saved: String?): String = saved?.takeIf { it in MODES } ?: "off"

    fun retry(saved: String?): String = saved?.takeIf { it in RETRIES } ?: "30s"

    /** Is battery saving in force now? [percent] below 0 means it could not be read. */
    fun saving(mode: String, saverOn: Boolean, percent: Int, charging: Boolean): Boolean = when (mode) {
        "saver" -> saverOn
        "low" -> saverOn || (!charging && percent in 0 until LOW_PERCENT)
        else -> false
    }

    /** The longest wait to use right now. In use or charging, it is always the usual one. */
    fun retryCapMs(choice: String, inSight: Boolean, charging: Boolean): Long {
        if (inSight || charging) return 30_000L
        return when (choice) {
            "2m" -> 120_000L
            "5m" -> 300_000L
            else -> 30_000L
        }
    }

    /** How long to wait before try number [attempt]; [usualMs] is the normal backoff. */
    fun offlineWaitMs(usualMs: Long, attempt: Int, capMs: Long): Long =
        if (capMs > 30_000L && attempt > QUICK_TRIES) capMs else usualMs

    /**
     * The one line to say when Battery Saver comes on, or null when nothing the
     * owner has switched on is affected.
     */
    fun saverNotice(placeReminders: Boolean, listening: Boolean, listeningPaused: Boolean): String? {
        val parts = mutableListOf<String>()
        if (placeReminders) parts += "Reminders tied to a place may be late while the screen is off."
        if (listening) {
            parts += if (listeningPaused) {
                "\"Hey Atlas\" is paused to save battery."
            } else {
                "\"Hey Atlas\" is still listening, which uses battery."
            }
        }
        return parts.takeIf { it.isNotEmpty() }?.joinToString(" ")
    }

    /**
     * Whether to remind the owner to check the battery settings: Android was
     * updated since they were set up (an update can reset them), or Atlas had
     * been allowed to run in the background and no longer is.
     */
    fun shouldRemind(
        oldBuild: String?,
        newBuild: String,
        wasAllowed: Boolean,
        allowed: Boolean,
        setUpDone: Boolean,
    ): Boolean {
        if (wasAllowed && !allowed) return true
        val updated = oldBuild != null && oldBuild != newBuild
        return updated && (setUpDone || !allowed)
    }

    /** The settings only the owner can change, in his own phone's words as far as they are known. */
    fun steps(manufacturer: String): List<String> {
        val oneplus = manufacturer.lowercase() in listOf("oneplus", "oppo", "realme")
        return if (oneplus) {
            listOf(
                "Allow background restart (the line above on this screen).",
                "Open Atlas's app settings, then Battery usage: allow background activity, and auto-launch if it is there.",
                "In the recent apps view, lock Atlas so that clearing apps does not close it.",
                "In the phone's Battery settings, turn off sleep standby optimisation if it is there.",
            )
        } else {
            listOf(
                "Allow background restart (the line above on this screen).",
                "Open Atlas's app settings, then Battery: choose Unrestricted if it is there.",
            )
        }
    }
}
