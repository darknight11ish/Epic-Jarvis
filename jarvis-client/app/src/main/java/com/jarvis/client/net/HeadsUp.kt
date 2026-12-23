package com.jarvis.client.net

import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

/**
 * "Heads up" (backend `jarvis_heads_up.py`): the PC says which approvals a job
 * will need, or that the job left that plan. This phone only shows it - nothing
 * here approves, and each card still asks on its own.
 *
 * The line is built on the PC from its own card titles, never from anything
 * Atlas read. `phone` in the event is the owner's switch for this phone
 * (Limits, "Heads-up about approvals").
 *
 * Pure - no Android - so [com.jarvis.client.HeadsUpTest] can hold it.
 */
object HeadsUp {
    const val EVENT = "heads_up"
    const val AHEAD_TITLE = "Atlas will need your yes"
    const val OFF_PLAN_TITLE = "Atlas left the plan"
    const val LOCK_SCREEN = "Unlock to see what it is asking for."

    data class Told(val offPlan: Boolean, val line: String) {
        val title: String get() = if (offPlan) OFF_PLAN_TITLE else AHEAD_TITLE
    }

    /** The event's words, or null when the owner switched this phone off or
     *  there is nothing to say. */
    fun from(data: JsonElement?): Told? {
        val obj = data as? JsonObject ?: return null
        if ((obj["phone"] as? JsonPrimitive)?.booleanOrNull != true) return null
        val line = (obj["line"] as? JsonPrimitive)?.contentOrNull?.trim()?.take(400)
        if (line.isNullOrEmpty()) return null
        val kind = (obj["kind"] as? JsonPrimitive)?.contentOrNull
        return Told(offPlan = kind == "off_plan", line = line)
    }
}
