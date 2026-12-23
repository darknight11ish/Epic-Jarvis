package com.jarvis.client.voice

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * Tap a wrong word after Dictate, pick the right one, and the PC learns it
 * (2026-12-22; docs/JARVIS-API.md "Tap-to-fix for dictation"). The pure half,
 * held to the same cases as the desktop's `tap-words.js`. The phone keeps no
 * list: the PC does.
 */
@Serializable
data class HeardWord(
    val w: String = "",
    val after: String = "",
    /** What was heard, where a learned fix (or the owner's tap) changed it. */
    val was: String = "",
    val suggest: List<String> = emptyList(),
)

object TapWords {
    const val HINT = "Heard this. Tap a wrong word."
    const val UNSAVED = "Changed here, but the PC did not learn it: "
    const val TITLE = "My words"
    const val DETAIL = "Names and words Atlas should spell your way, and fixes it learned when " +
        "you tapped a wrong word after Dictate. Kept on your PC only."
    const val EMPTY = "Nothing here yet."
    const val OLD_PC = "Atlas on the PC is older and has no word list yet. Update it first."
    const val PATH = "/api/voice/fixes"

    /** One change for the PC: `op`, `heard`, `meant`. */
    data class Change(val op: String, val heard: String, val meant: String) {
        fun body(): JsonObject = buildJsonObject {
            put("op", op)
            put("heard", heard)
            put("meant", meant)
        }
    }

    /** The dictated text exactly, from the PC's rows. */
    fun rebuild(lead: String, words: List<HeardWord>): String =
        lead + words.joinToString("") { it.w + it.after }

    /** The box with the last copy of [before] swapped for [after]; null when gone. */
    fun swap(box: String, before: String, after: String): String? {
        val at = if (before.isEmpty()) -1 else box.lastIndexOf(before)
        return if (at < 0) null else box.substring(0, at) + after + box.substring(at + before.length)
    }

    /**
     * What to tell the PC when a word goes from [row] to [choice]. [HeardWord.was]
     * is what the speech model heard, so a second change still teaches the first
     * mistake; choosing it again is the undo. Null: nothing to say.
     */
    fun change(row: HeardWord, choice: String, always: Boolean): Change? {
        val orig = row.was.ifEmpty { row.w }
        return when {
            choice.isEmpty() || choice == row.w ->
                if (always && row.w != orig) Change("always", orig, row.w) else null
            choice == orig -> Change("fix", row.w, orig)
            else -> Change(if (always) "always" else "fix", orig, choice)
        }
    }

    /** [row] after the owner picked [choice]. */
    fun picked(row: HeardWord, choice: String): HeardWord {
        val orig = row.was.ifEmpty { row.w }
        return row.copy(w = choice, was = if (choice == orig) "" else orig)
    }

    data class Fix(val id: String, val heard: String, val meant: String, val auto: Boolean) {
        val line: String
            get() = "$heard → $meant (${if (auto) "changes by itself" else "suggested only"})"
    }

    data class View(val enabled: Boolean, val words: List<String>, val fixes: List<Fix>)

    /** `GET /api/voice/fixes`, or null when the answer is not that shape. */
    fun read(obj: JsonObject): View? {
        val words = obj["words"] as? kotlinx.serialization.json.JsonArray ?: return null
        val fixes = obj["fixes"] as? kotlinx.serialization.json.JsonArray ?: return null
        fun JsonObject.text(key: String) = (this[key] as? JsonPrimitive)?.content.orEmpty()
        return View(
            enabled = (obj["enabled"] as? JsonPrimitive)?.booleanOrNull != false,
            words = words.mapNotNull { (it as? JsonPrimitive)?.content },
            fixes = fixes.mapNotNull { it as? JsonObject }.map {
                Fix(it.text("id"), it.text("heard"), it.text("meant"),
                    (it["auto"] as? JsonPrimitive)?.booleanOrNull == true)
            },
        )
    }
}
