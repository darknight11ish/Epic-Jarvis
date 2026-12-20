package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonArray

/**
 * "Smart memory": five yes/no switches under Settings -> "Learning"
 * (2026-12-13; backend `jarvis_smart_memory.py`, GET/POST `/api/memory/smart`).
 *
 * The owner's ask: "atlas shouldnt remember things like I've asked what 2+2 is
 * in the past", then "build all of them with the ability to turn them off".
 * The five are: skip passing questions, ask about old trivia, quieter recall,
 * ask about facts Atlas never uses, and ask about facts said twice. The titles
 * and details on screen are the PC's own words, so the phone and the desktop's
 * Learning card read alike.
 *
 * No approval card either way, and no switch removes a fact by itself: the
 * tidy questions still ask before anything changes. A chat or Atlas Live
 * sentence changes the same five values.
 *
 * Pure Kotlin, no Android types, so it runs on a plain JVM (SmartMemoryTest).
 */
object SmartMemory {
    const val PATH = "/api/memory/smart"
    const val TITLE = "Smart memory"

    /** The PC's doorbell when a switch changed anywhere else
     *  (`jarvis_smart_memory._publish`). The plate re-reads [PATH]. */
    const val EVENT = "smart_memory"

    const val DETAIL =
        "Keeps memory about you, not about what you asked. A passing question like " +
            "\"what is 2+2?\" is not saved, and the nightly tidy can ask before old trivia " +
            "or unused facts stay. Nothing is removed without your tap."
    const val MISSING =
        "Your PC's Atlas has no smart memory switches yet - run apply-patches.ps1 on the PC."

    /** One switch as the PC names it. */
    data class Switch(val id: String, val title: String, val detail: String, val on: Boolean)

    /** What this screen shows: the five switches, and the PC's note when the
     *  nightly tidy itself is off (then the three tidy switches do nothing). */
    data class View(val switches: List<Switch>, val tidyNote: String? = null)

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.takeIf { it.isNotBlank() }

    /**
     * `GET /api/memory/smart`, read - or null when it is not one. A row whose
     * `on` is not a real JSON true/false makes the whole answer unreadable:
     * a state nobody could read is not drawn as "off".
     */
    fun parse(body: JsonObject): View? {
        if ((body["available"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == false) {
            return null
        }
        val rows = runCatching { body["switches"]?.jsonArray }.getOrNull() ?: return null
        val out = mutableListOf<Switch>()
        for (el in rows) {
            val o = el as? JsonObject ?: return null
            val id = o.text("id") ?: return null
            val on = (o["on"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull ?: return null
            out += Switch(id, o.text("title") ?: id, o.text("detail") ?: "", on)
        }
        if (out.isEmpty()) return null
        return View(out, body.text("tidy_note"))
    }

    /** A read that failed because this PC has no smart memory route. */
    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || error == ApiError.NotAvailable ||
            (error is ApiError.Server && error.code == 501)

    /** The ONE change a switch sends: its id and its new value, nothing else. */
    fun body(id: String, on: Boolean): String = buildJsonObject {
        put("switch", JsonPrimitive(id))
        put("on", JsonPrimitive(on))
    }.toString()

    /** What to say after a change: the PC's own sentence (`said`), its refusal,
     *  or the plain words of the failure. */
    fun replyLine(result: ApiResult<JsonObject>): String = when (result) {
        is ApiResult.Ok -> (result.value["said"] as? JsonPrimitive)?.contentOrNull
            ?: (result.value["message"] as? JsonPrimitive)?.contentOrNull
            ?: "Done."
        is ApiResult.Failed ->
            if (missing(result.error)) MISSING else PlainErrors.forApiError(result.error).text
    }
}
