package com.jarvis.client.data

import com.jarvis.client.net.Briefing

/**
 * The phone's own triggers (the owner's pick of 2026-12-27): Atlas reads a
 * brief aloud when the car's Bluetooth connects, or what was missed when
 * the headphones connect or the phone is plugged in at night. All off until
 * the owner turns them on. They only READ: nothing is sent, approved or
 * changed.
 *
 * PRIVACY. Whoever is near hears it. The full words are read only while the
 * phone is unlocked, App lock would not ask, and memory lists are not hidden;
 * otherwise the car brief says only how many things there are, and a catch-up
 * only says to open Atlas ([MISSED_UNREAD]).
 *
 * Pure, so `PhoneTriggersTest` runs it on a plain JVM.
 */
object PhoneTriggers {

    enum class Kind(val switch: PhoneExtras.Switch) {
        CAR(PhoneExtras.Switch.CAR_BRIEF),
        HEADPHONES(PhoneExtras.Switch.HEADPHONES_MISSED),
        NIGHT(PhoneExtras.Switch.NIGHT_MISSED),
    }

    /** A chosen Bluetooth device, stored as "address|name". */
    data class Device(val address: String, val name: String) {
        fun stored(): String = "$address|$name"

        companion object {
            fun of(stored: String?): Device? {
                val address = stored?.substringBefore('|')?.takeIf { it.isNotBlank() } ?: return null
                val name = stored.substringAfter('|', "").ifBlank { address }
                return Device(address, name)
            }
        }
    }

    /** Which trigger a connecting device is, or null for any other device. */
    fun kindFor(address: String?, car: Device?, headphones: Device?): Kind? = when {
        address.isNullOrBlank() -> null
        address.equals(car?.address, ignoreCase = true) -> Kind.CAR
        address.equals(headphones?.address, ignoreCase = true) -> Kind.HEADPHONES
        else -> null
    }

    /** "At night": from 9 PM until 4 AM, by the phone's clock. */
    fun isNight(hour: Int): Boolean = hour >= 21 || hour < 4

    /**
     * Not again too soon: an hour for a device that drops and reconnects, ten
     * hours for the night one so it reads once a night.
     */
    fun due(kind: Kind, nowMs: Long, lastMs: Long?): Boolean {
        if (lastMs == null) return true
        val gap = if (kind == Kind.NIGHT) 10 * HOUR_MS else HOUR_MS
        return nowMs - lastMs >= gap
    }

    /** Said for a catch-up whose details may not be read out now. */
    const val MISSED_UNREAD = "Open Atlas to hear what you missed."

    /** What is read aloud. [full]: with the details, else only the count. */
    fun spoken(kind: Kind, brief: Briefing.Brief, full: Boolean): String {
        val what = if (kind == Kind.CAR) "Your brief" else "What you missed"
        val count = brief.sections.sumOf { it.items.size }
        if (!full || brief.hidden) {
            val things = when (count) {
                0 -> ""
                1 -> " There is 1 thing in it."
                else -> " There are $count things in it."
            }
            return "$what is ready.$things Open Atlas to hear the details."
        }
        val lines = mutableListOf("$what.")
        for (section in brief.sections) {
            if (section.summary.isNotBlank()) lines += section.summary
            for (item in section.items) lines += if (item.endsWith('.')) item else "$item."
        }
        if (lines.size == 1) lines += "Nothing to report."
        return lines.joinToString(" ")
    }

    private const val HOUR_MS = 60L * 60L * 1000L
}
