package com.jarvis.client.net

import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull

/**
 * Faces reacting to what you talk about (docs/CRITTERS.md, "Reacting to what you talk
 * about"; backend `jarvis_chat_react.py`; the desktop's src/face-moments.js). The PC works
 * it out from Atlas's own finished answer and sends ONE word: nothing of the chat is in the
 * event, and nothing of it is kept here.
 */
object ChatReact {
    const val EVENT = "chat_react"
    val KINDS = listOf("laugh", "cheer", "soft")

    /** Which reaction and how strong (0: keep it small), or null for anything else. */
    fun moment(data: JsonElement?): Pair<String, Int>? {
        val obj = data as? JsonObject ?: return null
        fun text(k: String) = (obj[k] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
        val kind = text("kind")?.takeIf { it in KINDS && text("state") == "moment" } ?: return null
        val level = (obj["level"] as? JsonPrimitive)?.takeIf { !it.isString }?.intOrNull
        return kind to if (level == 0 || level == 2) level else 1
    }
}
