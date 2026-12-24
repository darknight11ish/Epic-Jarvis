package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * One short headline for a notice, and the rest as lines shown only when asked
 * (the owner's ask of 2026-12-23). The same limits as the PC
 * (`jarvis_initiative.py`) and the desktop (`jarvis_hud.html`, noticeShape):
 * the PC shapes first, and this covers an older PC and any other sender.
 */
object NoticeShape {
    const val HEADLINE = 100
    const val LINES = 20

    data class Shaped(val headline: String, val lines: List<String>)

    private fun split(text: String): List<String> =
        text.split("\n", "; ").map { it.trim().replace(Regex("\\s+"), " ") }.filter { it.isNotEmpty() }

    fun shape(message: String, detail: List<String> = emptyList(), limit: Int = HEADLINE): Shaped {
        val parts = split(message)
        val first = parts.firstOrNull().orEmpty()
        val headline = if (first.length <= limit) {
            first
        } else {
            val cut = first.take(limit - 1)
            val space = cut.lastIndexOf(' ')
            (if (space > limit / 2) cut.take(space) else cut) + "\u2026"
        }
        var lines = detail.flatMap { split(it) }
        if (lines.isEmpty() && (parts.size > 1 || headline != first)) lines = parts
        if (lines.size > LINES) {
            lines = lines.take(LINES - 1) + "and ${lines.size - (LINES - 1)} more"
        }
        return Shaped(headline, lines)
    }

    /** The rows of `GET /api/initiative` as notices; a row with no words is left out. */
    fun findings(body: JsonObject): List<Shaped> {
        val rows = (body["items"] as? JsonArray) ?: (body["findings"] as? JsonArray) ?: return emptyList()
        return rows.mapNotNull { row ->
            val o = row as? JsonObject ?: return@mapNotNull null
            fun text(key: String) = (o[key] as? JsonPrimitive)?.takeIf { it.isString }?.content
            val words = listOf("message", "summary", "title").firstNotNullOfOrNull { text(it)?.ifBlank { null } }
                ?: return@mapNotNull null
            val detail = (o["detail"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.content }.orEmpty()
            shape(words, detail)
        }
    }
}
