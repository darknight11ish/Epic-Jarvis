package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.put

/**
 * One Tasks board (2026-12-12) - the phone's half of the card the desktop draws
 * at the top of Brain, Work (`jarvis-desktop/src/task-board.js`). One route,
 * `GET`/`POST /api/task-board` (`backend/jarvis_task_board.py`).
 *
 * Every job, background job and running task, in four columns: Working, Ready
 * for you, Stopped, Done. EVERY WORD IS THE PC'S: the board carries no job's own
 * text, only fixed words for what kind of work it is and where it can be steered.
 *
 * The phone keeps no copy. It only shows, and closes ONE finished or stopped
 * item per tap. Closing takes it off the board and nothing else: it cancels,
 * undoes and approves nothing, and the PC refuses an item that is still going.
 */
object TaskBoard {
    const val PATH = "/api/task-board"

    data class Item(
        val id: String,
        val what: String,
        val stateWords: String,
        val where: String,
        val canClose: Boolean,
        val step: Int?,
        val steps: Int?,
        val percent: Int?,
    )

    data class Column(val key: String, val title: String, val note: String, val count: Int, val items: List<Item>) {
        /** Items past the PC's limit per column are counted, never hidden silently. */
        val older: Int get() = (count - items.size).coerceAtLeast(0)
    }

    data class View(val columns: List<Column>, val total: Int, val unread: List<String>)

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.flag(key: String): Boolean =
        (this[key] as? JsonPrimitive)?.booleanOrNull == true

    private fun JsonObject.int(key: String): Int? = (this[key] as? JsonPrimitive)?.intOrNull

    /** The board, or null when the answer holds no `task_board` (never drawn as "empty"). */
    fun read(answer: JsonObject?): View? {
        val o = answer?.get("task_board") as? JsonObject ?: return null
        val columns = (o["columns"] as? JsonArray).orEmpty().mapNotNull { el ->
            val c = el as? JsonObject ?: return@mapNotNull null
            val key = c.text("key") ?: return@mapNotNull null
            val items = (c["items"] as? JsonArray).orEmpty().mapNotNull { ie ->
                val i = ie as? JsonObject ?: return@mapNotNull null
                val id = i.text("id") ?: return@mapNotNull null
                Item(
                    id = id,
                    what = i.text("what").orEmpty(),
                    stateWords = i.text("state_words").orEmpty(),
                    where = i.text("where").orEmpty(),
                    canClose = i.flag("can_close"),
                    step = i.int("step"),
                    steps = i.int("steps"),
                    percent = i.int("percent"),
                )
            }
            Column(key, c.text("title") ?: key, c.text("note").orEmpty(), c.int("count") ?: items.size, items)
        }
        val unread = (o["unread"] as? JsonArray).orEmpty()
            .mapNotNull { (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.contentOrNull }
        return View(columns, o.int("total") ?: columns.sumOf { it.count }, unread)
    }

    /** One item's second line - the same pieces, in the same order, as the desktop's `itemDetail`. */
    fun detail(item: Item): String = listOfNotNull(
        item.stateWords.takeIf { it.isNotEmpty() },
        if (item.step != null && item.steps != null) "step ${item.step} of ${item.steps}" else null,
        item.percent?.let { "$it%" },
        item.where.takeIf { it.isNotEmpty() }?.let { "in $it" },
    ).joinToString(" · ")

    /** The one body a tap sends: which item to take off the board. */
    fun closeBody(id: String): String = buildJsonObject { put("close", id) }.toString()

    fun unreadLine(v: View): String? =
        v.unread.takeIf { it.isNotEmpty() }?.let { "Could not read: ${it.joinToString(", ")}." }

    /** The desktop card's own sentence (brain.html, #task-board), so both apps say the same. */
    const val ABOUT =
        "Everything Atlas is working on, in four columns. Finished and stopped work stays here " +
            "until you close it - Atlas never closes anything itself, and closing cancels nothing. " +
            "To pause, cancel or answer one, use the list it names."

    fun said(o: DesktopWrite.Outcome): String = when (o) {
        is DesktopWrite.Outcome.Done -> o.said ?: "Closed."
        // The PC never asks before a close; a card that appeared meanwhile is someone else's.
        is DesktopWrite.Outcome.Waiting -> o.said ?: "Closed."
        is DesktopWrite.Outcome.Refused -> "Nothing changed. ${o.why}"
    }

    fun failure(e: ApiError): String? = when (e) {
        ApiError.NotFound, ApiError.NotAvailable ->
            "Your PC's Atlas has no Tasks board yet (no /api/task-board there)."
        else -> null
    }
}
