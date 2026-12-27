package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * The quiet chat tools (2026-12-26): Try again, Shorter, Simpler and More
 * detail, the follow-up row, Edit and Reply, and "Side chat from here".
 *
 * Which of them show is the PC's, on the same read as the answer buttons
 * (`GET /api/answer-buttons`), so "turn off the follow up buttons" said to
 * Atlas reaches both apps. A tool only ever types words or copies a chat the
 * owner already has: none of them approves anything. The desktop draws the
 * same (jarvis_hud.html).
 *
 * Pure Kotlin, so ChatToolsTest runs it on a plain JVM.
 */
data class ChatTools(
    val again: Boolean = false,
    val follow: Boolean = false,
    /** Edit and Reply to part were here before these switches, so they start shown. */
    val reply: Boolean = true,
    val side: Boolean = false,
    val followUps: List<FollowUp> = emptyList(),
) {
    data class FollowUp(val label: String, val send: String)

    companion object {
        const val REPLY = "Reply"
        const val SIDE_CHAT = "Side chat from here"
        const val SIDE_NOT_KEPT = "This answer is not kept in History, so it cannot be branched."
        const val SIDE_MADE = "This is a side chat. The one you came from is unchanged, in History."
        const val WAIT = "Wait for the answer first."
        const val REPLY_MAX_CHARS = 400
        private const val MAX_FOLLOW_UPS = 6

        /** What an older PC, or no answer, leaves: nothing new on screen. */
        val NONE = ChatTools()

        fun from(answer: JsonObject?): ChatTools {
            val list = answer?.get("follow_ups") as? JsonArray ?: return NONE
            fun on(key: String) = (answer[key] as? JsonPrimitive)?.content == "on"
            val followUps = list.mapNotNull { el ->
                val o = el as? JsonObject ?: return@mapNotNull null
                val label = (o["label"] as? JsonPrimitive)?.takeIf { it.isString }?.content?.trim()
                val send = (o["send"] as? JsonPrimitive)?.takeIf { it.isString }?.content?.trim()
                if (label.isNullOrEmpty() || send.isNullOrEmpty()) null else FollowUp(label, send)
            }.take(MAX_FOLLOW_UPS)
            return ChatTools(on("again"), on("follow"), on("reply"), on("side"), followUps)
        }

        /** A whole answer, cut short, for Reply's quote. */
        fun replyPart(answer: String): String {
            val words = answer.trim()
            return if (words.length > REPLY_MAX_CHARS) words.take(REPLY_MAX_CHARS) + "\u2026" else words
        }

        /** The turn number of the newest kept answer that reads [answer], or null. */
        fun turnOf(turns: List<ChatLog.Turn>, answer: String): Int? {
            fun flat(s: String) = s.trim().replace(Regex("\\s+"), " ")
            val want = flat(answer)
            if (want.isEmpty()) return null
            return turns.lastOrNull { it.role == "assistant" && flat(it.text) == want }?.idx
        }
    }
}
