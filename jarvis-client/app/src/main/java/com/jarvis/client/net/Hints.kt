package com.jarvis.client.net

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

/**
 * The "?" button on a screen (the owner's pick, 2026-12-27): two lines about it,
 * and "Try it". The words are `backend/jarvis_offers.py`'s `HINTS`, copied into
 * this app's assets as `hints.json` (`test_offers.py` holds the copy equal), so
 * it works with no PC. Pure, no Android: `HintsTest`.
 */
object Hints {
    const val ASSET = "hints.json"

    /** "Off" hides the button; "ask" shows it; "daily" also allows one tip a day. */
    const val OFF = "off"
    const val ASK = "ask"
    const val DAILY = "daily"
    val MODES = listOf(
        DAILY to "A \"?\" button, and at most one tip a day",
        ASK to "Only the \"?\" button",
        OFF to "Off",
    )

    data class Hint(val id: String, val screens: List<String>, val text: String, val tryIt: String)

    fun read(json: String): List<Hint> =
        (Json.parseToJsonElement(json) as? JsonArray).orEmpty().mapNotNull { row ->
            val o = row as? JsonObject ?: return@mapNotNull null
            fun text(key: String) = (o[key] as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() }
            Hint(
                text("id") ?: return@mapNotNull null,
                (o["screens"] as? JsonArray).orEmpty().mapNotNull { (it as? JsonPrimitive)?.contentOrNull },
                text("text") ?: return@mapNotNull null,
                text("try") ?: return@mapNotNull null,
            )
        }

    /** The hint for a screen, by its enum name. The face studio is the desktop's "faces". */
    fun forScreen(list: List<Hint>, screen: String): Hint? {
        val key = screen.lowercase().let { if (it == "face_studio") "faces" else it }
        return list.firstOrNull { key in it.screens }
    }
}
