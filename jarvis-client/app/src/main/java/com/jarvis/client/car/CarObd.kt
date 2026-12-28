package com.jarvis.client.car

/**
 * What Atlas may ask a car through an OBD plug, and how the answers are read.
 * Pure: no Android, no Bluetooth.
 *
 * READ ONLY. [ALLOWED] is the whole list of things ever sent. There is no
 * command here that clears codes, moves anything or writes to the car, and
 * [CarLink] refuses anything not on the list (CarObdTest checks it).
 *
 * The Bolt codes were worked out by owners, not published by Chevrolet. The
 * sources are community posts about the 2017-2018 car (found 2026-12-28); none
 * has been tried on the owner's car yet.
 */
object CarObd {

    enum class Reading(
        val command: String,
        val label: String,
        val unit: String,
        private val bytes: Int,
        private val formula: (IntArray) -> Double,
        val decimals: Int,
    ) {
        CHARGE("228334", "Battery charge", "%", 1, { b -> b[0] * 100.0 / 255 }, 0),
        CHARGE_RAW("2243AF", "Battery charge, unrounded", "%", 2, { b -> word(b) * 100.0 / 65535 }, 1),
        CAPACITY("2241A3", "Battery capacity", "Ah", 2, { b -> word(b) / 10.0 }, 1),
        COOLANT("2241A4", "Battery coolant temperature", "C", 1, { b -> b[0] - 40.0 }, 0),
        CHARGER_VOLTS("22436B", "Charger high voltage", "V", 2, { b -> word(b) / 2.0 }, 0),
        ;

        /** The value in this car's reply, or null when the car did not give one. */
        fun read(reply: String): Double? {
            val data = payload(reply, "62" + command.substring(2)) ?: return null
            return if (data.size < bytes) null else formula(data)
        }

        fun say(value: Double): String = "$label: " + "%.${decimals}f".format(java.util.Locale.US, value) +
            (if (unit == "%") "%" else " $unit")
    }

    private fun word(b: IntArray) = (b[0] * 256 + b[1]).toDouble()

    /** Sets the plug up: no echo, no spaces, CAN at 500k, talk to the battery computer. */
    val SETUP = listOf("ATZ", "ATE0", "ATL0", "ATS0", "ATH0", "ATSP6", "ATSH7E4")

    /** Back to "ask every computer", for warning codes. */
    const val ALL_MODULES = "ATSH7DF"

    /** The 12-volt battery, measured by the plug itself. */
    const val VOLTS_12 = "ATRV"

    /** Standard "what warning codes are stored" - reading only. */
    const val CODES = "03"

    val ALLOWED: Set<String> =
        (SETUP + ALL_MODULES + VOLTS_12 + CODES + Reading.entries.map { it.command }).toSet()

    /**
     * The data bytes after [header] in the plug's reply, or null. Replies with
     * more than one frame arrive as "008", "0:6283...", "1:...": the frame
     * numbers and the length line are dropped.
     */
    fun payload(reply: String, header: String): IntArray? {
        val hex = hexOf(reply)
        val at = hex.indexOf(header)
        if (at < 0) return null
        val rest = hex.substring(at + header.length)
        return IntArray(rest.length / 2) { rest.substring(it * 2, it * 2 + 2).toInt(16) }
    }

    private fun hexOf(reply: String): String {
        val lines = reply.uppercase(java.util.Locale.ROOT).split('\r', '\n', '>').map { it.trim() }
        val framed = lines.any { it.matches(FRAME) }
        return lines.mapNotNull { line ->
            val body = when {
                line.matches(FRAME) -> line.substringAfter(':')
                framed -> return@mapNotNull null   // the length line before the frames
                else -> line
            }.replace(" ", "")
            body.takeIf { it.isNotEmpty() && it.all { c -> c in "0123456789ABCDEF" } }
        }.joinToString("")
    }

    private val FRAME = Regex("[0-9A-F]:.*")

    /** "12.6V" from [VOLTS_12]. */
    fun volts(reply: String): Double? =
        Regex("""(\d{1,2}\.\d)\s*V""").find(reply.uppercase(java.util.Locale.ROOT))?.groupValues?.get(1)?.toDoubleOrNull()

    /**
     * Warning codes from a reply to [CODES] on a CAN car: "43", a count, then
     * two bytes a code. Null when the car did not answer; empty when it
     * answered that there are none. Each computer answers on its own line.
     */
    fun codes(reply: String): List<String>? {
        val upper = reply.uppercase(java.util.Locale.ROOT)
        val lines = upper.split('\r', '\n', '>').map { it.replace(" ", "").trim() }
        val answers = if (lines.any { it.matches(FRAME) }) {
            listOfNotNull(hexOf(upper).takeIf { it.startsWith("43") })
        } else {
            lines.filter { it.startsWith("43") && it.all { c -> c in "0123456789ABCDEF" } }
        }
        if (answers.isEmpty()) return null
        return answers.flatMap { hex ->
            val count = hex.drop(2).take(2).toIntOrNull(16) ?: 0
            hex.drop(4).chunked(4).take(count).filter { it.length == 4 && it != "0000" }.map(::codeName)
        }.distinct()
    }

    private fun codeName(hex: String): String {
        val first = hex.substring(0, 1).toInt(16)
        return "${"PCBU"[first shr 2]}${first and 3}${hex.substring(1)}"
    }
}
