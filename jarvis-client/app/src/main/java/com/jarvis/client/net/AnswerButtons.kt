package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull

/**
 * Buttons inside answers (backend/jarvis_answer_buttons.py, 2026-12-12; the
 * owner's "build all 7" of the UI ideas). When one of Atlas's answers ends by
 * asking something with an obvious set of answers, the PC adds one SSE comment
 * before the stream's last chunk:
 *
 *     : jarvis-buttons {"kind":"choices","options":["Tuesday","Thursday"]}
 *     : jarvis-buttons {"kind":"number","min":0,"max":100,"step":1,"value":50}
 *     : jarvis-buttons {"kind":"confirm","yes":"Do it","no":"Not now",...}
 *
 * The desktop reads the same line (jarvis-desktop/src/answer-buttons.js) and
 * draws the same buttons. A BUTTON IS TYPING, NEVER APPROVING: each one only
 * sends words the owner could have typed ([Buttons] carries them), so anything
 * a tap leads to still raises its own approval card.
 *
 * Pure: a function of one line, so a test drives it with a string.
 */
object AnswerButtons {

    const val STREAM_MARK = ": jarvis-buttons "

    /** What Skip sends: plain words, like every other tap. */
    const val SKIP_WORDS = "Skip that question."
    private const val MAX_DESC = 300
    private const val MAX_QUESTION = 200

    /** How long the buttons stay - the same five minutes as "Which one?". */
    const val TTL_MS = 5L * 60 * 1000

    private const val MAX_OPTIONS = 6

    /** The star in front of the option Atlas recommends (the owner's "pick" choice). */
    const val PICK_MARK = "\u2605 "
    private const val MAX_LABEL = 60

    sealed interface Buttons {
        /** The card's heading (the question Atlas asked), or null. */
        val question: String?

        /**
         * One button per option; a tap sends the option's own words. The
         * owner's choices (2026-12-15) can add [pick] (the index of the option
         * Atlas recommends, drawn with a star), [other] (a last button that
         * sends nothing and only hides the row, so the owner types their own
         * answer) and [layout] ("row" side by side, "list" stacked).
         */
        data class Choices(
            val options: List<String>,
            val pick: Int? = null,
            val other: String? = null,
            val layout: String? = null,
            /** The words under each option (same order; "" for none). Question cards, 2026-12-21. */
            val descriptions: List<String> = emptyList(),
            /** More than one option may be picked. */
            val multi: Boolean = false,
            override val question: String? = null,
        ) : Buttons

        /** "Do it" / "Not now"; a tap sends [sendYes] or [sendNo]. */
        data class Confirm(
            val yes: String = "Do it",
            val no: String = "Not now",
            val sendYes: String = "Yes, go ahead.",
            val sendNo: String = "No, not now.",
            override val question: String? = null,
        ) : Buttons

        /** A slider and Send; Send sends the number on it. */
        data class Number(
            val min: Int,
            val max: Int,
            val step: Int,
            val value: Int,
            override val question: String? = null,
        ) : Buttons {
            /** Material's `steps`: the stops BETWEEN the two ends. */
            val stops: Int get() = ((max - min) / step - 1).coerceIn(0, 999)
        }
    }

    /** The buttons a stream line announces, or null for any other line. */
    fun fromLine(line: String): Buttons? {
        val s = line.trim()
        if (!s.startsWith(STREAM_MARK.trim() + " ")) return null
        val obj = runCatching {
            JarvisJson.parseToJsonElement(s.substring(STREAM_MARK.length)) as? JsonObject
        }.getOrNull() ?: return null
        return fromObject(obj)
    }

    /** One checked [Buttons], or null. Anything this app does not know is
     *  dropped, so a newer PC cannot make an older phone draw something odd. */
    fun fromObject(obj: JsonObject): Buttons? {
        val question = obj.str("question")?.trim()?.takeIf { it.isNotEmpty() }?.take(MAX_QUESTION)
        return when (val b = fromKind(obj)) {
            is Buttons.Choices -> b.copy(question = question)
            is Buttons.Confirm -> b.copy(question = question)
            is Buttons.Number -> b.copy(question = question)
            null -> null
        }
    }

    private fun fromKind(obj: JsonObject): Buttons? = when (obj.str("kind")) {
        "choices" -> {
            val options = (obj["options"] as? JsonArray).orEmpty()
                .mapNotNull { (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.contentOrNull?.trim() }
                .filter { it.isNotEmpty() }
                .map { it.take(MAX_LABEL) }
                .take(MAX_OPTIONS)
            if (options.size >= 2) {
                Buttons.Choices(
                    options,
                    pick = obj.int("pick")?.takeIf { it in options.indices },
                    other = obj.label("other"),
                    layout = obj.str("layout")?.takeIf { it == "row" || it == "list" },
                    descriptions = (obj["descriptions"] as? JsonArray).orEmpty().let { arr ->
                        // Same length as the options kept: a missing or odd one reads as none.
                        val raw = arr.map { (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.contentOrNull?.trim().orEmpty().take(MAX_DESC) }
                        val padded = List(options.size) { raw.getOrElse(it) { "" } }
                        if (padded.any { it.isNotEmpty() }) padded else emptyList()
                    },
                    multi = (obj["multi"] as? JsonPrimitive)?.let { !it.isString && it.contentOrNull == "true" } == true,
                )
            } else {
                null
            }
        }
        "confirm" -> Buttons.Confirm(
            yes = obj.label("yes") ?: "Do it",
            no = obj.label("no") ?: "Not now",
            sendYes = obj.label("send_yes") ?: "Yes, go ahead.",
            sendNo = obj.label("send_no") ?: "No, not now.",
        )
        "number" -> {
            val min = obj.int("min")
            val max = obj.int("max")
            if (min == null || max == null || max <= min) {
                null
            } else {
                val step = obj.int("step")?.takeIf { it > 0 } ?: 1
                val value = (obj.int("value") ?: min).coerceIn(min, max)
                Buttons.Number(min, max, step, value)
            }
        }
        else -> null
    }

    /** The number a slider position stands for, snapped to the step. */
    fun snap(b: Buttons.Number, position: Float): Int {
        val raw = position.toDouble().coerceIn(b.min.toDouble(), b.max.toDouble())
        val steps = Math.round((raw - b.min) / b.step).toInt()
        return (b.min + steps * b.step).coerceIn(b.min, b.max)
    }

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    private fun JsonObject.label(key: String): String? =
        str(key)?.trim()?.takeIf { it.isNotEmpty() }?.take(MAX_LABEL)

    private fun JsonObject.int(key: String): Int? {
        val p = this[key] as? JsonPrimitive ?: return null
        if (p.isString) return null
        val d = p.doubleOrNull ?: return null
        return if (d.isFinite() && d == Math.floor(d) && kotlin.math.abs(d) < 1_000_000) d.toInt() else null
    }
}
