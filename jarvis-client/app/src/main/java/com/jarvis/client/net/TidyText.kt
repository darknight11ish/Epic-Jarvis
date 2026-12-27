package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/**
 * "Tidy up" (2026-12-27; docs/JARVIS-API.md section 72): the PC's own model
 * fixes the spelling, grammar and punctuation of one box's words, or (`how`)
 * changes them the way a spoken command asked. Pure reading of the answer;
 * unit-tested. The desktop's twin is src/tidy.js.
 */
object TidyText {
    const val OLD_PC = "Atlas on your PC is older and cannot tidy text yet. Update it first."
    const val MOVED = "You changed the words while Atlas was working, so nothing was replaced."
    const val EMPTY = "There is nothing written to tidy."

    data class Change(val before: String, val after: String)

    sealed interface Result {
        data class Done(val text: String, val changes: List<Change>, val said: String) : Result
        data class No(val why: String) : Result
    }

    fun body(text: String, how: String?): String = buildJsonObject {
        put("text", text)
        if (!how.isNullOrEmpty()) put("how", how)
    }.toString()

    private fun JsonElement?.string(): String? = (this as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    fun read(status: Int, body: JsonObject?): Result {
        val text = body?.get("text").string()
        if (status in 200..299 && (body?.get("ok") as? JsonPrimitive)?.contentOrNull == "true" && text != null) {
            val parts = (body?.get("parts") as? JsonArray).orEmpty().filterIsInstance<JsonObject>()
            return Result.Done(text, changes(parts), body?.get("said").string().orEmpty())
        }
        return Result.No(body?.get("error").string() ?: "Atlas could not do that ($status).")
    }

    private val LAST_WORD = Regex("\\S+\\s*$")
    private val LETTER = Regex("[\\p{L}\\p{N}]")

    /** The PC's parts as a short list of changes. */
    fun changes(parts: List<JsonObject>): List<Change> {
        val out = mutableListOf<Change>()
        var lead = ""
        for (part in parts) {
            val kept = part["t"].string()
            if (kept != null) {
                lead = LAST_WORD.find(kept)?.value.orEmpty()
                continue
            }
            val before = part["o"].string().orEmpty()
            val after = part["n"].string().orEmpty()
            // A comma or a full stop is shown with the word before it.
            val with = if (LETTER.containsMatchIn(before + after)) "" else lead
            out += Change((with + before).trim(), (with + after).trim())
        }
        return out
    }
}
