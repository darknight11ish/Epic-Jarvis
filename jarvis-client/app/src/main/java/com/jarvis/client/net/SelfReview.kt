package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject

/**
 * "Atlas reviews itself" under Settings -> "Learning" (2026-12-21; backend
 * `jarvis_review_runner.py`, GET/POST `/api/self_review`).
 *
 * Atlas looks over its own tools and features and lists SUGGESTIONS. It never
 * applies one: the phone can start or stop a run, say "I want this" or "Not for
 * me" about a suggestion, and choose when it may start by itself. The titles
 * and details are the PC's own words, so the phone and the desktop read alike.
 * No approval card: nothing here changes Atlas.
 *
 * Pure Kotlin, no Android types, so it runs on a plain JVM (SelfReviewTest).
 */
object SelfReview {
    const val PATH = "/api/self_review"
    const val TITLE = "Atlas reviews itself"
    const val DETAIL =
        "Atlas looks over its own tools and features and lists suggestions. It never " +
            "changes anything by itself. \"Run now\" always works."
    const val MISSING = "Your PC's Atlas has no self-review yet - run apply-patches.ps1 on the PC."

    /** One way to start it by itself, in the PC's words. */
    data class Mode(val id: String, val title: String, val detail: String, val on: Boolean)

    data class Finding(
        val id: String,
        val title: String,
        val detail: String,
        val suggestion: String,
        val wanted: Boolean,
    )

    data class View(
        val running: Boolean,
        val line: String,
        val modes: List<Mode>,
        val findings: List<Finding>,
        val keyboardUnseen: String?,
    )

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    private fun JsonObject.flag(key: String): Boolean? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull

    /** `GET /api/self_review`, read - or null when it is not one. A flag that
     *  is not a real true/false makes the whole answer unreadable. */
    fun parse(body: JsonObject): View? {
        if (body.flag("available") == false) return null
        val running = body.flag("running") ?: return null
        val rows: JsonArray = runCatching { body["findings"]?.jsonArray }.getOrNull() ?: return null
        val findings = mutableListOf<Finding>()
        for (el in rows) {
            val o = el as? JsonObject ?: return null
            val id = o.text("id")?.takeIf { it.isNotBlank() } ?: return null
            findings += Finding(
                id, o.text("title") ?: id, o.text("detail") ?: "", o.text("suggestion") ?: "",
                o.text("mark") == "want",
            )
        }
        val auto = body["auto"] as? JsonObject
        val modes = mutableListOf<Mode>()
        for (el in runCatching { auto?.get("switches")?.jsonArray }.getOrNull() ?: JsonArray(emptyList())) {
            val o = el as? JsonObject ?: return null
            val id = o.text("id") ?: return null
            val on = o.flag("on") ?: return null
            modes += Mode(id, o.text("title") ?: id, o.text("detail") ?: "", on)
        }
        val unseen = if (auto?.flag("keyboard_seen") == false) {
            (auto["words"] as? JsonObject)?.text("keyboard_unseen")
        } else {
            null
        }
        return View(running, body.text("line") ?: "", modes, findings, unseen)
    }

    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || error == ApiError.NotAvailable ||
            (error is ApiError.Server && error.code == 501)

    fun runBody(): String = buildJsonObject { put("do", JsonPrimitive("run")) }.toString()

    fun stopBody(): String = buildJsonObject { put("do", JsonPrimitive("stop")) }.toString()

    /** "want" or "no" about ONE suggestion. */
    fun markBody(id: String, mark: String): String = buildJsonObject {
        put("do", JsonPrimitive("mark"))
        put("id", JsonPrimitive(id))
        put("mark", JsonPrimitive(mark))
    }.toString()

    fun modeBody(mode: String, on: Boolean): String = buildJsonObject {
        put("do", JsonPrimitive("mode"))
        put("mode", JsonPrimitive(mode))
        put("on", JsonPrimitive(on))
    }.toString()

    /** What to say after an action: the PC's refusal, or the plain failure. */
    fun replyLine(result: ApiResult<JsonObject>, done: String): String = when (result) {
        is ApiResult.Ok -> if (parse(result.value) == null) "Atlas answered, but not in a way " +
            "this app can read." else done
        is ApiResult.Failed ->
            if (missing(result.error)) MISSING else PlainErrors.forApiError(result.error).text
    }
}
