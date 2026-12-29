package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * The "permissions" part of GET /api/asks_first (the owner, 2026-12-28): what
 * Atlas did lately, and what it may do unasked but has not used. The same
 * words as the PC's card (jarvis-desktop permissions-card.js).
 */
object PermissionsView {
    data class Recent(val atSeconds: Double, val what: String, val how: String, val times: Int)
    data class Unused(val action: String, val title: String)
    data class View(val recent: List<Recent>, val unused: List<Unused>, val unusedDays: Int)

    private fun JsonElement?.text(): String = (this as? JsonPrimitive)?.content.orEmpty()

    private fun JsonObject.rows(key: String): List<JsonObject> =
        (this[key] as? JsonArray)?.filterIsInstance<JsonObject>().orEmpty()

    /** Null when this PC does not send it (an older Atlas). */
    fun parse(body: JsonObject): View? {
        val p = body["permissions"] as? JsonObject ?: return null
        return View(
            recent = p.rows("recent").map {
                Recent(
                    it["at"].text().toDoubleOrNull() ?: 0.0, it["what"].text(), it["how"].text(),
                    it["times"].text().toIntOrNull() ?: 1,
                )
            },
            unused = p.rows("unused").map { Unused(it["action"].text(), it["title"].text()) }
                .filter { it.action.isNotEmpty() },
            unusedDays = p["unused_days"].text().toIntOrNull() ?: 0,
        )
    }

    fun ago(atSeconds: Double, nowSeconds: Double): String {
        val s = (nowSeconds - atSeconds).coerceAtLeast(0.0).toLong()
        return when {
            s < 90 -> "just now"
            s < 3600 -> "${(s + 30) / 60} min ago"
            s < 172800 -> "${(s + 1800) / 3600} h ago"
            else -> "${(s + 43200) / 86400} days ago"
        }
    }
}
