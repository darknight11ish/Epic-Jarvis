package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull

/**
 * The cloud dial (2026-12-08; `GET`/`POST /api/cloud-dial`): when a question
 * may go to a cloud model. The names and sentences are the PC's own.
 *
 * THE PHONE ONLY TIGHTENS. It offers the positions below the current one; a
 * looser one is chosen on the PC ([LOOSER_ON_PC]), which the PC also enforces.
 */
object CloudDial {

    const val PATH = "/api/cloud-dial"
    const val TITLE = "Cloud dial"
    const val ABOUT = "When may a question go to a cloud model, on a company's servers?"
    const val LOOSER_ON_PC = "Make the cloud dial looser on your PC."
    const val MISSING = "Your PC's Jarvis has no cloud dial yet - run apply-patches.ps1 on the PC."
    const val SENDS_TITLE = "What was sent"
    const val SENDS_ABOUT = "When, where and how long. Never the words themselves."
    const val NOTHING_SENT = "Nothing has been sent."

    /** The four positions, tightest first. */
    val ORDER = listOf("off", "ask", "task", "github")

    data class Position(val mode: String, val name: String, val words: String)

    data class Send(
        val at: Double,
        val service: String,
        val model: String,
        val what: String,
        val how: String,
        val chars: Int,
        val words: Int,
    )

    data class View(
        val mode: String,
        val name: String,
        val why: String,
        val positions: List<Position>,
        val sends: List<Send>,
    ) {
        /** The positions strictly tighter than where the dial is now. */
        val tighter: List<Position>
            get() = positions.filter { isTighter(mode, it.mode) }
    }

    fun isTighter(current: String, want: String): Boolean {
        val now = ORDER.indexOf(current)
        val then = ORDER.indexOf(want)
        return then in 0 until now
    }

    /** Null when the answer is not a dial. */
    fun parse(root: JsonObject): View? {
        val mode = root.text("mode") ?: return null
        val modes = root["modes"] as? JsonArray ?: return null
        val positions = modes.mapNotNull { element ->
            val o = element as? JsonObject ?: return@mapNotNull null
            val id = o.text("mode") ?: return@mapNotNull null
            Position(id, o.text("name") ?: id, o.text("words").orEmpty())
        }
        val sends = (root["sends"] as? JsonArray).orEmpty().mapNotNull { element ->
            val o = element as? JsonObject ?: return@mapNotNull null
            Send(
                at = (o["at"] as? JsonPrimitive)?.doubleOrNull ?: return@mapNotNull null,
                service = o.text("service").orEmpty(),
                model = o.text("model").orEmpty(),
                what = o.text("what").orEmpty(),
                how = o.text("how").orEmpty(),
                chars = (o["chars"] as? JsonPrimitive)?.intOrNull ?: 0,
                words = (o["words"] as? JsonPrimitive)?.intOrNull ?: 0,
            )
        }
        return View(mode, root.text("name") ?: mode, root.text("why").orEmpty(), positions, sends)
    }

    /** The body of one change, or null for a position that does not exist. */
    fun body(mode: String): String? =
        if (mode in ORDER) JsonObject(mapOf("mode" to JsonPrimitive(mode))).toString() else null

    /** One send as one line; [clock] is the time already written out. */
    fun sendLine(send: Send, clock: String): String {
        val where = listOf(send.service, send.model).filter { it.isNotEmpty() }.joinToString(", ")
        val length = when {
            send.words > 0 -> "${send.words} words"
            send.chars > 0 -> "${send.chars} characters"
            else -> ""
        }
        return listOf(clock, where, send.what, send.how, length)
            .filter { it.isNotEmpty() }
            .joinToString(" - ")
    }

    /** What to tell the owner after a change: the PC's own sentence. */
    fun replyLine(result: ApiResult<JsonObject>): String = when (result) {
        is ApiResult.Ok -> result.value.text("error") ?: result.value.text("message") ?: "Done."
        is ApiResult.Failed -> when (val e = result.error) {
            ApiError.NotFound, ApiError.NotAvailable -> MISSING
            else -> "Nothing changed. " + PlainErrors.forApiError(e).text
        }
    }

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()
            ?.takeIf { it.isNotEmpty() }
}
