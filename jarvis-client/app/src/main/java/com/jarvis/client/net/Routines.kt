package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

/**
 * "Routines you say once" (2026-12-13; backend jarvis_routines.py,
 * `GET/POST /api/routines`): the routines the owner saved by saying "when I
 * say movie night, ..." in chat or Atlas Live, and the "Run routines by name"
 * switch.
 *
 * Nothing on the phone SAVES a routine: every step is a sentence the owner
 * said, checked by the PC's fast path. A change is the switch or ONE delete,
 * at once with no card - each step still raises its own card when it runs,
 * and off keeps every routine. It is still held on a stale link like every
 * change sent to the PC (rule 4).
 */
object Routines {
    const val PATH = "/api/routines"
    const val HEADING = "Routines"
    const val SWITCH = "Run routines by name"

    /** The section's note, one constant so ui/SettingsSearch.kt can hold it. */
    const val NOTE =
        "Say \"when I say movie night, turn on quiet hours, then set a timer for 2 " +
            "hours\" in chat or Atlas Live to save a routine. Saying \"movie night\" " +
            "later does each step in order, as if you typed it, and a step that " +
            "needs your approval still asks."

    const val EMPTY = "No routines yet."

    /** Byte for byte the desktop's MISSING (routines-settings.js). */
    const val MISSING =
        "Your PC's Atlas cannot show routines yet - run apply-patches.ps1 on the PC."

    data class Routine(val name: String, val steps: List<String>)

    data class View(val enabled: Boolean, val routines: List<Routine>)

    /**
     * The PC's answer, read. Null when it carries no switch this screen can
     * draw; a routine without a name or a steps list is dropped.
     */
    fun parse(obj: JsonObject): View? {
        val on = (obj["enabled"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull
            ?: return null
        val rows = obj["routines"] as? JsonArray ?: return null
        val list = rows.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val name = (o["name"] as? JsonPrimitive)?.contentOrNull?.trim().orEmpty()
            val steps = o["steps"] as? JsonArray ?: return@mapNotNull null
            if (name.isEmpty()) return@mapNotNull null
            Routine(name, steps.mapNotNull { (it as? JsonPrimitive)?.contentOrNull?.takeIf(String::isNotBlank) })
        }
        return View(on, list)
    }

    /** One routine's line: its steps, in order. */
    fun stepsLine(r: Routine): String = r.steps.joinToString(", then ")

    /** A PC whose Atlas has no such route yet. */
    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || error == ApiError.NotAvailable ||
            (error is ApiError.Server && error.code == 501)

    /** The switch: `{"enabled": true|false}`. */
    fun enabledBody(on: Boolean): String =
        JsonObject(mapOf("enabled" to JsonPrimitive(on))).toString()

    /** ONE delete: `{"delete": name}`. */
    fun deleteBody(name: String): String =
        JsonObject(mapOf("delete" to JsonPrimitive(name.trim()))).toString()

    /** What to tell the owner after the switch or a Delete was pressed. */
    fun said(fallback: String, outcome: DesktopWrite.Outcome): String = when (outcome) {
        is DesktopWrite.Outcome.Waiting -> outcome.said ?: "Your PC is waiting for a yes on its card."
        is DesktopWrite.Outcome.Refused -> "Not changed. ${outcome.why}"
        is DesktopWrite.Outcome.Done -> outcome.said ?: fallback
    }
}
