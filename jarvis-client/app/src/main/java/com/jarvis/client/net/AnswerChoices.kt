package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

/**
 * "Which note did you mean?" (docs/JARVIS-API.md, "A question with choices"):
 * `choices` in `X-Jarvis-Route`, drawn as buttons under the answer, which
 * already lists the same choices in words. A tap sends [Choice.id], exactly
 * as typing the number would; any change it picks still raises its own card.
 */
object AnswerChoices {

    /** How long the PC remembers its question (jarvis_quick.CHOICE_TTL). */
    const val TTL_MS = 5L * 60 * 1000

    data class Choice(val id: String, val label: String, val description: String)

    private val IDS = setOf("1", "2", "3")

    fun fromHeader(header: String?): List<Choice> {
        if (header.isNullOrBlank()) return emptyList()
        val obj = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return emptyList()
        val list = obj["choices"] as? JsonArray ?: return emptyList()
        return list.mapNotNull { item ->
            val row = item as? JsonObject ?: return@mapNotNull null
            val id = row.str("id")?.takeIf { it in IDS } ?: return@mapNotNull null
            val label = row.str("label")?.takeIf { it.isNotBlank() } ?: return@mapNotNull null
            Choice(id, label.take(200), row.str("description").orEmpty().take(200))
        }.take(3)
    }

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
}
