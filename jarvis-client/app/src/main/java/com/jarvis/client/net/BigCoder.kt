package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

/**
 * "The big coding model (30B coder)" on the phone (2026-12-12, the owner's ask
 * for full phone parity "where it makes sense"): the same ON/OFF switch the
 * desktop has under Settings -> Big model (slow). `GET`/`POST /api/big-coder` -
 * backend/jarvis_big_coder.py, docs/JARVIS-API.md section 126.
 *
 * THE SAME RULES AS THE DESKTOP. Turning it ON raises ONE approval card on the
 * PC (`change_own_config`, tier ask), answered on the PC or in this phone's own
 * approval list, and nothing changes before a yes - so ON waits for a live
 * link. OFF is immediate. The switch shows what the PC last REPORTED, never
 * what was just asked for. Starting the model is NOT here: it starts only when
 * the owner asks Atlas for a code job, which is the model's own separate call.
 *
 * The PC's backend never refused another device for this route; the phone
 * simply had no control (a named follow-up in tools/check_parity.py).
 *
 * Kept apart from the screen so it is tested on the JVM. The words are the
 * desktop's (jarvis-desktop/src/big-coder-settings.js) where they fit a phone.
 */
object BigCoder {
    const val PATH = "/api/big-coder"

    const val TITLE = "The big coding model (30B coder)"
    const val TURN_ON = "Turn the big coding model on"
    const val TURN_OFF = "Turn the big coding model off"
    const val OFF_LINE = "Off unless you turn it on here. It is never started on its own."
    const val ON_LINE = "On. It starts only when you ask Atlas for a code job."
    const val RUNNING = "Running right now. Atlas's other models are paused while it works."
    const val WAITING_CARD =
        "Waiting for your approval card - the switch stays off until it is approved."
    const val ASKING = "Asking your PC…"
    const val WAITING_LINK =
        "The connection is catching up. Turning it on asks for your approval, so it waits for a live connection; turning it off works at once."
    const val OLD_PC = "Your PC's Atlas doesn't have the big coding model. Updating the PC adds it."
    const val NOT_NOW = "Your PC couldn't answer just now. Try again in a moment."

    /** What the PC reported. */
    data class View(val on: Boolean, val running: Boolean, val line: String, val runningLine: String)

    private fun JsonObject.flag(key: String): Boolean =
        (this[key] as? JsonPrimitive)?.booleanOrNull == true

    private fun JsonObject.words(key: String): String =
        ((this[key] as? JsonPrimitive)?.contentOrNull ?: "").trim()

    /** A status answer, or null when the PC says it is not available. */
    fun view(obj: JsonObject): View? {
        if ((obj["available"] as? JsonPrimitive)?.booleanOrNull == false) return null
        val on = obj.flag("on")
        val running = obj.flag("running")
        return View(
            on = on,
            running = running,
            line = if (on) ON_LINE else OFF_LINE,
            runningLine = if (running) RUNNING else "",
        )
    }

    /** The PC's own sentence after a POST, or a plain fallback. */
    fun said(obj: JsonObject?, askedOn: Boolean): String {
        val message = obj?.words("message").orEmpty()
        if (message.isNotEmpty()) return message
        val error = obj?.words("error").orEmpty()
        if (error.isNotEmpty()) return error
        return if (askedOn) "Asked." else "Off."
    }

    fun body(on: Boolean): String = JsonObject(mapOf("on" to JsonPrimitive(on))).toString()

    /** Words for a failed read or write. An older PC has no route (404 or 503). */
    fun failed(error: ApiError): String = when (error) {
        is ApiError.NotFound, is ApiError.NotAvailable -> OLD_PC
        else -> NOT_NOW
    }
}
