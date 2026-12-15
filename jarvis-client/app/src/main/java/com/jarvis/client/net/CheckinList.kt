package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.put

/**
 * Check-ins you write yourself (2026-12-12) - the phone's half of the card the
 * desktop draws in Settings -> Notifications (`jarvis-desktop/src/checkin-list-settings.js`).
 * One route, `GET`/`POST /api/checkin-list` (`backend/jarvis_checkin_list.py`).
 *
 * The phone keeps no copy of the list. It reads what the PC says and asks the PC
 * for ONE change at a time. It starts OFF; turning it on only ASKS (the PC raises
 * one approval card), turning it off is at once. Every sentence about the list's
 * state is the PC's own.
 */
object CheckinList {
    const val PATH = "/api/checkin-list"

    /** One thing to check, as the PC classified it. */
    data class Item(val id: String, val text: String, val canCheck: Boolean, val what: String)

    data class View(
        val enabled: Boolean,
        /** A card to turn it on is waiting for a person's yes. */
        val waiting: Boolean,
        val everyHours: Int,
        val everyChoices: List<Int>,
        val items: List<Item>,
    ) {
        val buttonLabel: String get() = when {
            enabled -> "Turn off"
            waiting -> "Waiting for your yes…"
            else -> "Turn on…"
        }
        /** A second ask while one card already waits would only raise a second card. */
        val canToggle: Boolean get() = enabled || !waiting
        val stateLabel: String get() = when {
            enabled -> "On. Atlas looks every ${everyWords(everyHours)}, outside your quiet hours."
            waiting -> "Off. Waiting for your approval card."
            else -> "Off. Nothing is checked until you turn it on."
        }
    }

    /** "1 hour", "6 hours", "day" - the same words the desktop's select shows. */
    fun everyWords(hours: Int): String = when (hours) {
        1 -> "hour"
        24 -> "day"
        else -> "$hours hours"
    }

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.flag(key: String): Boolean =
        (this[key] as? JsonPrimitive)?.booleanOrNull == true

    /** The list, or null when the answer holds no `checkin_list` (never drawn as "empty and off"). */
    fun read(answer: JsonObject?): View? {
        val o = answer?.get("checkin_list") as? JsonObject ?: return null
        val items = (o["items"] as? JsonArray).orEmpty().mapNotNull { el ->
            val r = el as? JsonObject ?: return@mapNotNull null
            val id = r.text("id") ?: return@mapNotNull null
            val text = r.text("text") ?: return@mapNotNull null
            Item(id, text, canCheck = r.flag("can_check"), what = r.text("what").orEmpty())
        }
        val choices = (o["every_choices"] as? JsonArray).orEmpty()
            .mapNotNull { (it as? JsonPrimitive)?.intOrNull }
        return View(
            enabled = o.flag("enabled"),
            waiting = o.flag("waiting"),
            everyHours = (o["every_hours"] as? JsonPrimitive)?.intOrNull ?: 6,
            everyChoices = choices,
            items = items,
        )
    }

    // ONE key per request - the same five the desktop sends, nothing else.
    fun enabledBody(on: Boolean): String = buildJsonObject { put("enabled", on) }.toString()
    fun everyBody(hours: Int): String = buildJsonObject { put("every_hours", hours) }.toString()
    fun addBody(text: String): String = buildJsonObject { put("add", text.trim()) }.toString()
    fun removeBody(id: String): String = buildJsonObject { put("remove", id) }.toString()
    fun runBody(): String = buildJsonObject { put("run", true) }.toString()

    const val MAX_TEXT = 80

    const val ABOUT =
        "Write a few things for Atlas to keep an eye on, like \"email from Sam\", \"my habits\" or " +
            "\"approval cards waiting\". Every few hours Atlas looks, and leaves a note in its inbox if one " +
            "comes up. Nothing leaves your PC and nothing goes to the AI model."

    /** What to say after asking the PC for a change. */
    fun said(o: DesktopWrite.Outcome): String = when (o) {
        is DesktopWrite.Outcome.Done -> o.said ?: "Done."
        is DesktopWrite.Outcome.Waiting ->
            "Waiting for your approval. ${Approvals.WHERE} Nothing is checked unless you say yes."
        is DesktopWrite.Outcome.Refused -> "Nothing changed. ${o.why}"
    }

    fun failure(e: ApiError): String? = when (e) {
        ApiError.NotFound, ApiError.NotAvailable ->
            "Your PC's Atlas has no check-in list yet (no /api/checkin-list there)."
        else -> null
    }
}
