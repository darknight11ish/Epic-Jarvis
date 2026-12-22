package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

/**
 * "Needs input" (2026-12-21; backend/jarvis_answer_buttons.py,
 * `GET /api/needs-input`): the kept chats whose last message is Atlas asking
 * something, each with the same question card the chat showed. The PC works the
 * list out from its chat history; nothing is stored on the phone.
 *
 * Answering one carries that chat on (the existing "Continue this chat") and
 * sends the words as if typed. A card only sends words: anything it leads to
 * still raises its own approval card. Pure, so a test drives it with JSON.
 */
object NeedsInput {
    const val PATH = "/api/needs-input"
    const val TITLE = "Needs input"
    const val NOTE = "Chats where Atlas asked you something and is waiting. Answer here and the chat carries on."
    const val NONE = "Nothing is waiting on you."

    data class Item(val id: String, val title: String, val buttons: AnswerButtons.Buttons)

    data class View(val items: List<Item>, val why: String)

    /** The list from one PC answer. Anything this app cannot draw is left out. */
    fun view(obj: JsonObject): View {
        val items = (obj["items"] as? JsonArray).orEmpty().mapNotNull { raw ->
            val o = raw as? JsonObject ?: return@mapNotNull null
            val id = (o["id"] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull ?: return@mapNotNull null
            val title = (o["title"] as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() } ?: "A chat"
            val buttons = (o["buttons"] as? JsonObject)?.let { AnswerButtons.fromObject(it) } ?: return@mapNotNull null
            Item(id, title, buttons)
        }
        val why = (obj["why"] as? JsonPrimitive)?.contentOrNull.orEmpty()
        return View(items, why)
    }
}
