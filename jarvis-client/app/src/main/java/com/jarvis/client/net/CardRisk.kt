package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

/**
 * The risk rating on an approval card (the owner's request of 2026-12-27;
 * backend `jarvis_card_risk.py`). The PC decides the level and the words; this
 * only reads them. The desktop's copy is `card-risk.js`.
 *
 * The rating is always a word ("High risk") with a shape, never colour alone.
 * Reasons the PC marks `keep` cannot be folded away by any card setting. An
 * older PC sends no `rating`, and nothing is drawn.
 *
 * Pure Kotlin, so it runs on a plain JVM.
 */
object CardRisk {
    const val LOW = "low"
    const val MEDIUM = "medium"
    const val HIGH = "high"
    const val MAX_SHORT = 3

    private val SHAPES = mapOf(LOW to "\u25CF", MEDIUM to "\u25C6", HIGH to "\u25B2")

    data class Reason(
        val code: String,
        val words: String,
        val more: String,
        val level: String,
        val keep: Boolean,
    ) {
        val fromAi: Boolean get() = code.startsWith("ai_")
    }

    data class Rating(
        val level: String,
        val label: String,
        val reasons: List<Reason>,
        val noteState: String,
        val found: List<Reason>,
    ) {
        val shape: String get() = SHAPES.getValue(level)
    }

    private fun JsonObject.text(key: String): String =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim().orEmpty()

    /** An unknown level reads as High: an unknown rating must never look safe. */
    private fun level(value: String) = if (value in SHAPES) value else HIGH

    private fun reasons(value: JsonElement?): List<Reason> =
        (value as? JsonArray).orEmpty().mapNotNull { it as? JsonObject }.mapNotNull { r ->
            val words = r.text("words")
            if (words.isEmpty()) return@mapNotNull null
            Reason(
                code = r.text("code"),
                words = words,
                more = r.text("more"),
                level = level(r.text("level")),
                keep = (r["keep"] as? JsonPrimitive)?.contentOrNull == "true",
            )
        }

    /** A row's `rating`, or null. */
    fun read(raw: JsonElement?): Rating? {
        val o = raw as? JsonObject ?: return null
        val level = level(o.text("level"))
        val note = o["note"] as? JsonObject
        return Rating(
            level = level,
            label = o.text("label").ifEmpty {
                level.replaceFirstChar { it.uppercase() } + " risk"
            },
            reasons = reasons(o["reasons"]),
            noteState = note?.text("state")?.ifEmpty { "off" } ?: "off",
            found = reasons(note?.get("found")),
        )
    }

    /**
     * The reasons drawn on the card itself. `keep` ones always; with [onCard]
     * (reasons "show on the card"), others fill up to three, most serious first.
     */
    fun shortReasons(rating: Rating, onCard: Boolean): List<String> {
        val kept = rating.reasons.filter { it.keep }
        if (!onCard) return kept.map { it.words }
        val rest = rating.reasons.filter { !it.keep && (rating.level == LOW || it.level != LOW) }
        val chosen = (kept + rest.take((MAX_SHORT - kept.size).coerceAtLeast(0))).toSet()
        return rating.reasons.filter { it in chosen }.map { it.words }
    }

    /** The AI note's line on the card, or "". */
    fun noteLine(rating: Rating): String = when {
        rating.found.isNotEmpty() ->
            "AI note: " + rating.found.joinToString(", ") { it.words }.lowercase()
        rating.noteState == "checking" -> "AI note: checking the content\u2026"
        else -> ""
    }
}
