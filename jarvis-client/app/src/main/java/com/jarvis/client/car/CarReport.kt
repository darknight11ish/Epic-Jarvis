package com.jarvis.client.car

/**
 * One visit to the car: set the plug up, ask only what was asked for, and word
 * the answer. [send] is the Bluetooth link's own "send one command, give me the
 * reply" (null when the plug did not answer). Pure apart from [send].
 */
object CarReport {

    const val NOT_ANSWERING = "The plug answered but the car gave no readings. Turn the car on " +
        "(its computers sleep when it is off) and ask again."

    suspend fun run(ask: CarWords.Ask.Read, send: suspend (String) -> String?): String {
        for (command in CarObd.SETUP) send(command) ?: return NOT_ANSWERING
        val lines = mutableListOf<String>()
        val missing = mutableListOf<String>()
        for (reading in ask.readings) {
            val value = send(reading.command)?.let(reading::read)
            if (value == null) missing += reading.label.lowercase() else lines += reading.say(value)
        }
        if (ask.volts12) {
            val volts = send(CarObd.VOLTS_12)?.let(CarObd::volts)
            if (volts == null) missing += "the 12-volt battery" else lines += "12-volt battery: $volts V"
        }
        if (ask.codes) {
            send(CarObd.ALL_MODULES)
            val codes = send(CarObd.CODES)?.let(CarObd::codes)
            when {
                codes == null -> missing += "warning codes"
                codes.isEmpty() -> lines += "Warning codes: none stored (standard ones only)."
                else -> lines += "Warning codes: " + codes.joinToString(", ") +
                    ". Atlas only reads them; it never clears them."
            }
        }
        if (lines.isEmpty()) return NOT_ANSWERING
        if (missing.isNotEmpty()) lines += "No answer for: " + missing.joinToString(", ") + "."
        return lines.joinToString("\n")
    }
}
