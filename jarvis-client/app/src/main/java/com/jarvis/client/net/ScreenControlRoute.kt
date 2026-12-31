package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * "Close that", "go back", "scroll down", "type ...", "press ..." by voice or chat
 * (backend `jarvis_own_screen.py`): the actions the PC named in the answer's
 * `X-Jarvis-Route` as `screen_control`. This phone does them on its own screens
 * (`ui/ScreenControl.kt`), and checks them again here: anything else is dropped.
 */
data class ScreenAction(
    val action: String,
    val name: String = "",
    val dir: String = "",
    val text: String = "",
) {
    companion object {
        const val MAX_ACTIONS = 3

        /** An action not done this soon after it arrived is dropped, not done later. */
        const val MAX_AGE_MS = 10_000L

        fun stillWanted(arrivedAtMs: Long, nowMs: Long): Boolean =
            nowMs - arrivedAtMs in 0..MAX_AGE_MS
        private const val MAX_TEXT = 300
        private const val MAX_NAME = 40
        private val DIRS = setOf("up", "down", "top", "bottom")

        fun fromRoute(header: String?): List<ScreenAction> {
            if (header.isNullOrBlank()) return emptyList()
            val root = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
                .getOrNull() ?: return emptyList()
            val list = root["screen_control"] as? JsonArray ?: return emptyList()
            return list.take(MAX_ACTIONS).mapNotNull { item ->
                val o = item as? JsonObject ?: return@mapNotNull null
                val action = o.text("action")
                val name = o.text("name")
                val dir = o.text("dir")
                val text = o.text("text")
                when {
                    action == "close" || action == "back" -> ScreenAction(action, name = name)
                    action == "scroll" && dir in DIRS -> ScreenAction(action, dir = dir)
                    action == "type" && text.isNotEmpty() && text.length <= MAX_TEXT ->
                        ScreenAction(action, text = text)
                    action == "press" && name.isNotEmpty() && name.length <= MAX_NAME ->
                        ScreenAction(action, name = name)
                    else -> null
                }
            }
        }

        /** A control's words, for matching: no badge count, case or punctuation. */
        fun plainLabel(text: String): String = text.lowercase()
            .replace(Regex("[·(]?\\s*\\d+\\s*\\)?$"), "")
            .replace(Regex("[^\\p{L}\\p{N} ]+"), " ")
            .replace(Regex("\\s+"), " ")
            .trim()

        /**
         * Which of [labels] [name] means: the exact ones, or else those that
         * start with it. Exactly one is pressed; none or several is nothing.
         */
        fun matching(name: String, labels: List<String>): List<Int> {
            val want = plainLabel(name)
            if (want.isEmpty()) return emptyList()
            val plain = labels.map(::plainLabel)
            val exact = plain.indices.filter { plain[it] == want }
            return exact.ifEmpty { plain.indices.filter { plain[it].startsWith("$want ") } }
        }

        /** [current] with [words] put in at [start]..[end]. Nothing is sent. */
        fun inserted(current: String, start: Int, end: Int, words: String): String {
            val from = start.coerceIn(0, current.length)
            val to = end.coerceIn(from, current.length)
            val before = current.substring(0, from)
            val gap = if (before.isNotEmpty() && !before.last().isWhitespace()) " " else ""
            return before + gap + words + current.substring(to)
        }

        private fun JsonObject.text(key: String): String =
            (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.content ?: ""
    }
}
