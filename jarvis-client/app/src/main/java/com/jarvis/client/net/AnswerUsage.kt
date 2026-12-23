package com.jarvis.client.net

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.doubleOrNull

/**
 * Tokens and speed under an answer (the owner's ask, 2026-12-22), from the
 * PC's `: jarvis-usage {json}` line. Off by default (Look.answerUsage). A
 * count the PC did not send is left out, never shown as 0. The desktop's
 * `answer-usage.js` words the line the same way.
 */
object AnswerUsage {

    const val TITLE = "Tokens and speed under answers"
    const val CAPTION = "Tokens read, tokens written and tokens per second, under the latest answer. " +
        "Nothing when your PC does not know."

    data class Usage(val tokensIn: Double?, val tokensOut: Double?, val perSecond: Double?)

    private val LINE = Regex("^:\\s*jarvis-usage\\s+(\\{.*\\})\\s*$")

    fun fromLine(line: String): Usage? {
        val body = LINE.find(line)?.groupValues?.get(1) ?: return null
        val obj = runCatching { Json.parseToJsonElement(body) as? JsonObject }.getOrNull() ?: return null
        fun number(key: String): Double? =
            (obj[key] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull?.takeIf { it > 0 }
        val usage = Usage(number("in"), number("out"), number("per_second"))
        return if (usage.tokensIn == null && usage.tokensOut == null && usage.perSecond == null) null else usage
    }

    fun text(usage: Usage): String {
        val parts = mutableListOf<String>()
        usage.tokensIn?.let { parts += "${Math.round(it)} tokens in" }
        usage.tokensOut?.let {
            parts += "${Math.round(it)} " + if (usage.tokensIn != null) "out" else "tokens out"
        }
        usage.perSecond?.let { parts += "${Math.round(it)} tokens per second" }
        return parts.joinToString(" · ")
    }
}
