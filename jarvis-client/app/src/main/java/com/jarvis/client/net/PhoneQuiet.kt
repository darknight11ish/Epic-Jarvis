package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * Phone quiet hours: this phone follows the PC's own quiet-hours window.
 *
 * THE OWNER'S ASK, 2026-12-13. The notification review found that the phone
 * had no quiet hours at all - a reminder or a finished job would buzz at 3 AM
 * even with quiet hours switched on at the PC. Asked, the owner said yes to
 * "phone quiet hours".
 *
 * ONE WINDOW, NOT TWO. The PC already keeps a quiet-hours switch and its two
 * times (`[notifications] quiet_enabled`, `quiet_start`, `quiet_end`), and both
 * apps and chat already change them through the one limits route
 * ([Limits.PATH]; [NotifyRows]). A second, phone-only window would be one more
 * setting that chat and Atlas Live could not reach, and two windows that could
 * disagree. So the phone reads those same three rows and follows them: one
 * switch, changed anywhere, quiets both.
 *
 * QUIET MEANS SILENT, NEVER HIDDEN. During the window a non-urgent notice is
 * still posted, so it is waiting in the shade in the morning - it just makes no
 * sound and no vibration ([quietNow] -> `setSilent(true)`). The PC's own row
 * promises that quiet hours never silence an alarm, an urgent alert or a
 * decision waiting for the owner, and the phone keeps the same promise: a
 * ringing alarm and an approval are never passed through this at all.
 *
 * WHEN THE PC CANNOT BE READ. The phone keeps its last copy ([encode] /
 * [decode]) so the window still holds while the link is down. A phone that has
 * never heard the PC's window is never quiet: a value nobody could read must
 * never mean "go quiet by accident" (the same rule `jarvis_notify_prefs.read`
 * keeps on the PC).
 *
 * Pure Kotlin, no Android types, so a plain JVM test holds every rule here.
 */
object PhoneQuiet {

    /** How often the phone reads the PC's window while connected. */
    const val POLL_MS: Long = 5 * 60_000L

    /** Where the last copy lives on this phone. */
    const val PREFS = "jarvis_phone_quiet"
    const val KEY = "window"

    /** The line under the PC's quiet-hours rows on the phone's card. */
    const val FOLLOWS_LINE =
        "Your phone follows these hours too. Reminders, finished jobs and other " +
            "everyday alerts still arrive, silently. Alarms and decisions waiting " +
            "for your yes still sound."

    /** The PC's window, as this phone last heard it. */
    data class Window(val on: Boolean, val start: String, val end: String)

    private val CLOCK = Regex("^([01]?\\d|2[0-3]):([0-5]\\d)$")

    /** Minutes after midnight for an "HH:MM" clock, or null for anything else. */
    fun minutes(clock: String): Int? {
        val m = CLOCK.matchEntire(clock.trim()) ?: return null
        return m.groupValues[1].toInt() * 60 + m.groupValues[2].toInt()
    }

    /**
     * The window from the PC's limits answer, or null when any of the three
     * rows is missing or unreadable - never a guessed window.
     */
    fun fromLimits(body: JsonObject): Window? {
        val rows = Limits.read(body).associateBy { it.key }
        val sw = rows["notif_quiet_enabled"]?.takeIf { it.kind == "bool" } ?: return null
        val start = rows["notif_quiet_start"]?.clock?.takeIf { minutes(it) != null } ?: return null
        val end = rows["notif_quiet_end"]?.clock?.takeIf { minutes(it) != null } ?: return null
        return Window(sw.on, start, end)
    }

    /**
     * "Be quiet for an hour" (2026-12-22): when it ends, in milliseconds, from
     * the PC's `quiet_until` (seconds), or 0 when none runs. An older PC sends
     * nothing, which is 0. Never kept on disk: it ends by itself, and a phone
     * that restarts asks the PC again.
     */
    fun quietUntilMs(body: JsonObject): Long =
        (body["quiet_until"] as? JsonPrimitive)?.takeIf { !it.isString }
            ?.content?.toLongOrNull()?.takeIf { it > 0 }?.times(1000L) ?: 0L

    /**
     * Is [minuteOfDay] (0..1439) inside the window? A window that crosses
     * midnight (22:00 to 07:00) is quiet late at night AND early in the
     * morning; the start minute is quiet and the end minute is not. A window
     * whose two ends are the same is empty, not all day - the PC reads it the
     * same way.
     */
    fun inside(window: Window?, minuteOfDay: Int): Boolean {
        if (window == null || !window.on) return false
        val s = minutes(window.start) ?: return false
        val e = minutes(window.end) ?: return false
        if (s == e) return false
        val m = ((minuteOfDay % 1440) + 1440) % 1440
        return if (s < e) m in s until e else m >= s || m < e
    }

    /** The stored form: "1|22:00|07:00", or "0|..." when the switch is off. */
    fun encode(window: Window): String =
        "${if (window.on) 1 else 0}|${window.start}|${window.end}"

    /** The stored form read back, or null for anything this app never wrote. */
    fun decode(raw: String?): Window? {
        val parts = raw?.split('|') ?: return null
        if (parts.size != 3) return null
        val on = when (parts[0]) {
            "1" -> true
            "0" -> false
            else -> return null
        }
        if (minutes(parts[1]) == null || minutes(parts[2]) == null) return null
        return Window(on, parts[1], parts[2])
    }
}
