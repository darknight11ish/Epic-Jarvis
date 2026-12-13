package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

/**
 * A question with choices, drawn as buttons under the answer, which already
 * lists the same choices in words. Two roads in:
 *
 * - "Which note did you mean?" (docs/JARVIS-API.md, "A question with
 *   choices"): `choices` in `X-Jarvis-Route` ([fromHeader]). A tap sends
 *   [Choice.id], exactly as typing the number would; any change it picks
 *   still raises its own card.
 * - Atlas's own question (2026-12-13, the owner's "give me multiple choice I
 *   can click on"): one `: jarvis-choices {...}` comment near the end of the
 *   stream ([fromStreamLine], jarvis_agent.answer_choices). Each carries
 *   [Choice.say], the words a tap sends as typed - what the owner could have
 *   typed - so nothing is done by the tap itself.
 */
object AnswerChoices {

    /** How long the PC remembers its question (jarvis_quick.CHOICE_TTL). */
    const val TTL_MS = 5L * 60 * 1000

    /** The most buttons drawn (jarvis_agent.ANSWER_CHOICES_MOST). */
    const val MOST = 4

    /** @param say what a tap sends; the number itself for the fast lane's question. */
    data class Choice(val id: String, val label: String, val description: String, val say: String = id)

    private val IDS = setOf("1", "2", "3", "4")

    private val LINE = Regex("""^:\s*jarvis-choices\s+(\{.*\})\s*$""")

    fun fromHeader(header: String?): List<Choice> {
        if (header.isNullOrBlank()) return emptyList()
        val obj = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return emptyList()
        return fromList(obj["choices"] as? JsonArray, withSay = false)
    }

    /** The choices in a `: jarvis-choices {...}` stream line, or null when the
     *  line is not one (or carries nothing to draw). */
    fun fromStreamLine(line: String): List<Choice>? {
        val json = LINE.find(line.trim())?.groupValues?.get(1) ?: return null
        val obj = runCatching { JarvisJson.parseToJsonElement(json) as? JsonObject }
            .getOrNull() ?: return null
        return fromList(obj["choices"] as? JsonArray, withSay = true).ifEmpty { null }
    }

    /** What a button reads: the number and label for the fast lane's
     *  question, the choice's own words for Atlas's own question. */
    fun buttonText(c: Choice): String = if (c.say != c.id) c.label else "${c.id}. ${c.label}"

    private fun fromList(list: JsonArray?, withSay: Boolean): List<Choice> {
        if (list == null) return emptyList()
        return list.mapNotNull { item ->
            val row = item as? JsonObject ?: return@mapNotNull null
            val id = row.str("id")?.takeIf { it in IDS } ?: return@mapNotNull null
            val label = row.str("label")?.takeIf { it.isNotBlank() } ?: return@mapNotNull null
            val say = if (withSay) row.str("say")?.takeIf { it.isNotBlank() }?.take(200) ?: id else id
            Choice(id, label.take(200), row.str("description").orEmpty().take(200), say)
        }.take(MOST)
    }

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
}
