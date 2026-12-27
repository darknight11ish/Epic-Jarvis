package com.jarvis.client.net

/**
 * How often the PC sends an empty "still here" line down the event stream, and
 * how long this phone waits before it calls the link dead (the owner's
 * "Build the adaptive ping", 2026-12-26).
 *
 * The usual beat is 20 seconds. With the setting on, an IDLE phone (on
 * battery, the app out of sight, Live not running) asks for fewer. The waits
 * only grow when the PC said it listened ([HEADER] on its answer), so an
 * older PC changes nothing.
 */
object LinkPace {
    const val HEADER = "X-Jarvis-Keepalive"
    const val USUAL = 20

    /** Longest silence before the link is stale at the usual beat. */
    private const val USUAL_GAP_MS = 70_000L
    private const val USUAL_READ_S = 90L

    val CHOICES = listOf("off", "45s", "60s", "2m")

    fun choice(saved: String?): String = saved?.takeIf { it in CHOICES } ?: "off"

    /**
     * The seconds to ask for right now. While battery saving is in force
     * ([BatteryRules]) an idle phone asks for 60 seconds even with the setting
     * off; the owner's own choice of beat still wins.
     */
    fun wanted(setting: String, inSight: Boolean, charging: Boolean, live: Boolean, saving: Boolean = false): Int {
        if (inSight || charging || live) return USUAL
        return when (if (saving && setting == "off") "60s" else setting) {
            "45s" -> 45
            "60s" -> 60
            "2m" -> 120
            else -> USUAL
        }
    }

    /** The silence that makes the link stale, for the beat the PC agreed to. */
    fun gapMs(pace: Int): Long = if (pace <= USUAL) USUAL_GAP_MS else pace * 2_000L + 30_000L

    /** The socket's read timeout for the beat asked for: longer than [gapMs]. */
    fun readSeconds(pace: Int): Long = if (pace <= USUAL) USUAL_READ_S else pace * 3L + 20L
}
