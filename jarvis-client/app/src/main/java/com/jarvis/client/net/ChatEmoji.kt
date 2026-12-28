package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

/**
 * Emojis in chats (backend `jarvis_emoji.py`; the desktop's src/emoji-chat.js): Atlas's
 * mark on your message, and your reaction to its answer. The PC decides both - this only
 * draws them. A reaction types nothing, approves nothing and is never a yes. Only the
 * emoji below are ever drawn, whatever a line says.
 */
object ChatEmoji {
    const val PATH = "/api/emoji/reaction"
    private const val STREAM_MARK = ": jarvis-emoji "
    val MARKS = listOf("\uD83C\uDF89", "\uD83D\uDE02", "\uD83D\uDE0A", "\uD83D\uDCA1")

    /** Reaction to what a screen reader says for it, in the order drawn. */
    val REACTIONS = linkedMapOf(
        "\u2764\uFE0F" to "Love it",
        "\uD83D\uDE02" to "Funny",
        "\uD83C\uDF89" to "Great",
        "\uD83E\uDD14" to "Not sure",
        "\uD83D\uDE15" to "Did not help",
    )

    /** One answer's: the mark on its question, the reactions offered, and the one chosen. */
    data class Emoji(val mark: String = "", val react: List<String> = emptyList(), val picked: String = "")

    /** `: jarvis-emoji {json}`, or null when [line] is not that. */
    fun fromLine(line: String): Emoji? {
        if (!line.startsWith(STREAM_MARK)) return null
        val obj = runCatching { JarvisJson.parseToJsonElement(line.removePrefix(STREAM_MARK)) }
            .getOrNull() as? JsonObject ?: return null
        fun text(e: Any?) = (e as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
        val mark = text(obj["mark"])?.takeIf { it in MARKS }.orEmpty()
        val react = (obj["react"] as? JsonArray)?.mapNotNull { text(it) }
            ?.filter { it in REACTIONS }.orEmpty()
        return Emoji(mark, react)
    }

    /** The POST body; [emoji] "" takes a reaction back. */
    fun body(conversationId: String, emoji: String): String = JsonObject(
        mapOf(
            "conversation_id" to JsonPrimitive(conversationId),
            "emoji" to JsonPrimitive(emoji),
        ),
    ).toString()

    private val EMOJI = Regex(
        "(?:[\\x{1F000}-\\x{1FAFF}\\x{2600}-\\x{27BF}\\x{2B00}-\\x{2BFF}\\x{2300}-\\x{23FF}]" +
            "[\\x{FE0F}\\x{FE0E}\\x{1F3FB}-\\x{1F3FF}\\x{20E3}]*\\x{200D}?)+[\\x{FE0F}\\x{FE0E}]*",
    )

    /** [text] without its emoji, for any voice: they are shown, never said. */
    fun withoutEmoji(text: String): String =
        if (!EMOJI.containsMatchIn(text)) text
        else text.replace(EMOJI, "").replace(Regex(" +([.,!?;:])"), "$1").replace(Regex("[ \t]{2,}"), " ")
}
