package com.jarvis.client.net

import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull

/**
 * The one line about a model download in progress, read from a `model` event -
 * the desktop's `downloadLine` (model-advisor.js), the same rules. The sentences
 * about a lost connection are the PC's own `words`; only the percentage is built
 * here.
 */
object ModelDownload {
    data class Line(val ref: String, val text: String, val canContinue: Boolean = false)

    /** What to show after [data]: [prev] when it says nothing, null for nothing. */
    fun next(prev: Line?, data: JsonElement?): Line? {
        val o = data as? JsonObject ?: return prev
        fun str(o: JsonObject, name: String) =
            (o[name] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull.orEmpty()
        val ref = str(o, "ref").ifEmpty { return prev }
        val download = o["download"] as? JsonObject
        if (download != null) {
            val state = str(download, "state")
            if (state == "downloading") return Line(ref, "Downloading $ref…")
            val words = str(o, "words")
            return if (words.isEmpty()) prev else Line(ref, words, state == "stopped")
        }
        val error = str(o, "error")
        if (error.isNotEmpty()) return Line(ref, "The download of $ref stopped: $error")
        val pct = (o["pct"] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull ?: return prev
        val status = str(o, "status")
        if (status == "success") return null
        // The sentence that says why is already on screen; do not write over it.
        if (status == "stopped" || status == "cancelled" || status.startsWith("reconnecting")) return prev
        val total = (o["total"] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull ?: 0.0
        val done = if (total > 0) " ${pct.toInt()}%" else ""
        return Line(ref, "Downloading $ref…$done")
    }
}
