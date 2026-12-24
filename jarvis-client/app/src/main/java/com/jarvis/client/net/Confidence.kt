package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * "How sure Atlas is" (jarvis_confidence.py, through `GET/POST
 * /api/answer-style`, 2026-12-23): whether a short line follows an answer. The
 * choices and their words are the PC's. Pure Kotlin.
 */
object Confidence {
    const val PATH = "/api/answer-style"

    data class Choice(val id: String, val label: String, val why: String)

    data class View(val title: String, val detail: String, val mode: String, val choices: List<Choice>)

    private fun JsonObject.text(key: String): String =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.content ?: ""

    /** `confidence` in the route's answer; null from a PC without it. */
    fun parse(body: JsonObject): View? {
        val c = body["confidence"] as? JsonObject ?: return null
        val choices = (c["choices"] as? JsonArray)?.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = o.text("id")
            if (id.isBlank()) null else Choice(id, o.text("label"), o.text("why"))
        }.orEmpty()
        return if (choices.isEmpty()) null
        else View(c.text("title"), c.text("detail"), c.text("mode"), choices)
    }

    /** The body of one change. */
    fun body(id: String): String = buildJsonObject { put("confidence", id) }.toString()
}
