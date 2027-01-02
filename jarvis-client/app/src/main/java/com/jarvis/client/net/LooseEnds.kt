package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put

/**
 * Loose ends (2026-12-24; the PC's `jarvis_loose_ends.py`, `/api/loose-ends`;
 * docs/JARVIS-API.md section 267): the PC's one quiet list of things that
 * stopped half way. The phone shows the PC's list and stores none of its own.
 * Nothing on it runs or approves anything. Plain Kotlin, unit-tested; the
 * desktop's twin is `jarvis-desktop/src/loose-ends.js`.
 */
object LooseEnds {
    const val PATH = "/api/loose-ends"
    const val TITLE = "Loose ends"
    const val INTRO = "Things that stopped half way. Nothing here runs or approves anything."
    const val EMPTY = "No loose ends right now."
    const val CATCH_UP = "Catch me up on a chat when I ask"
    const val OLD_CARDS = "Delete old approval cards after that time too"
    const val COPIED = "Copied. Paste it in the chat box and send it if you want to."
    const val MISSING = "Your PC's Atlas has no Loose ends list yet - update Atlas on the PC."

    data class Item(
        val key: String,
        val title: String,
        val why: String,
        val where: String,
        val say: String,
        val remindSay: String,
        val at: Long,
        val guess: Boolean,
        val older: Boolean,
        val pinned: Boolean,
    )

    data class Choice(val value: JsonPrimitive, val label: String, val picked: Boolean)

    data class Type(val id: String, val label: String, val guess: Boolean, val on: Boolean)

    data class View(
        val on: Boolean,
        /** "Catch me up on this chat"; null on a PC without it. */
        val catchUp: Boolean? = null,
        /** Old approval cards are deleted after "Delete after" too; null on a PC without it. */
        val oldCards: Boolean? = null,
        val count: Int,
        val shown: Int,
        val why: String,
        val guesses: Boolean,
        val guessWarning: String,
        val items: List<Item>,
        val types: List<Type>,
        val show: List<Choice>,
        val fade: List<Choice>,
        val delete: List<Choice>,
    ) {
        val sure: List<Item> get() = items.filter { !it.guess && !it.older }
        val maybe: List<Item> get() = items.filter { it.guess && !it.older }
        val old: List<Item> get() = items.filter { it.older }
    }

    private fun JsonObject.text(key: String): String =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull.orEmpty()

    private fun JsonObject.flag(key: String): Boolean = (this[key] as? JsonPrimitive)?.booleanOrNull == true

    private fun JsonObject.number(key: String): Int = (this[key] as? JsonPrimitive)?.intOrNull ?: 0

    private fun JsonObject.rows(key: String): List<JsonObject> =
        (this[key] as? JsonArray)?.filterIsInstance<JsonObject>().orEmpty()

    private fun JsonObject.choices(key: String, current: String): List<Choice> =
        rows(key).mapNotNull { row ->
            val value = row["value"] as? JsonPrimitive ?: return@mapNotNull null
            Choice(value, row.text("label"), value.content == (this[current] as? JsonPrimitive)?.content)
        }

    /** The PC's answer, or null when it is not one this app can read. */
    fun parse(body: JsonObject): View? {
        if (body["items"] !is JsonArray || body["types"] !is JsonArray) return null
        return View(
            on = body.flag("on"),
            catchUp = (body["catch_up"] as? JsonPrimitive)?.booleanOrNull,
            oldCards = (body["cards"] as? JsonPrimitive)?.booleanOrNull,
            count = body.number("count"),
            shown = body.number("shown").takeIf { it > 0 } ?: 5,
            why = body.text("why"),
            guesses = body.text("show") == "guesses",
            guessWarning = body.text("guess_warning"),
            items = body.rows("items").filter { it.text("key").isNotEmpty() }.map {
                Item(
                    key = it.text("key"),
                    title = it.text("title"),
                    why = it.text("why"),
                    where = it.text("where"),
                    say = it.text("say"),
                    remindSay = it.text("remind_say"),
                    at = (it["at"] as? JsonPrimitive)?.longOrNull ?: 0L,
                    guess = it.flag("guess"),
                    older = it.flag("older"),
                    pinned = it.flag("pinned"),
                )
            },
            types = body.rows("types").map {
                Type(it.text("id"), it.text("label"), it.flag("guess"), it.flag("on"))
            },
            show = body.choices("show_choices", "show"),
            fade = body.choices("fade_choices", "fade_days"),
            delete = body.choices("delete_choices", "delete_days"),
        )
    }

    fun actBody(act: String, key: String): JsonObject = buildJsonObject {
        put("do", act)
        put("key", key)
    }

    fun clearBody(): JsonObject = buildJsonObject { put("do", "clear") }

    fun setBody(key: String, value: JsonPrimitive): JsonObject =
        buildJsonObject { put("set", buildJsonObject { put(key, value) }) }

    fun typeBody(id: String, on: Boolean): JsonObject =
        buildJsonObject { put("set", buildJsonObject { put("types", buildJsonObject { put(id, on) }) }) }

    /** The same body again, once the owner has said yes to "are you sure?". */
    fun confirmed(body: JsonObject): JsonObject = JsonObject(body + ("confirm" to JsonPrimitive(true)))

    fun needsConfirm(answer: JsonObject): Boolean = answer.flag("needs_confirm")

    fun message(answer: JsonObject): String = answer.text("message")

    /** Two drops in a row: the type to offer to switch off, and the question. */
    fun askOff(answer: JsonObject): Pair<String, String>? {
        val ask = answer["ask_off"] as? JsonObject ?: return null
        val type = ask.text("type")
        return if (type.isEmpty()) null else type to ask.text("question")
    }
}
