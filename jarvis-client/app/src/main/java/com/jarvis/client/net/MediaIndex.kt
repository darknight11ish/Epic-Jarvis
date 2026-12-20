package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.longOrNull

/**
 * "Searchable recordings and videos" on the phone (2026-12-12;
 * docs/JARVIS-API.md section 149, `backend/jarvis_media_index.py`): the PC's
 * own disclosure, whether the index is on, and how much it keeps.
 *
 * WHY READ-ONLY. `GET /api/media-index` has always been readable with the
 * token; `POST /api/media-index` (on, off, Delete) is refused from another
 * device by the PC itself (`from_this_pc`). So the phone shows the card's
 * facts and promise, and says where the switch and Delete are. The spoken
 * switch ("turn off searchable recordings") works from the phone's chat.
 *
 * Every sentence shown is the PC's own (`line`, `disclosure`) except the
 * counts line built here, and a count the PC did not send is never shown as
 * zero.
 */
object MediaIndex {
    const val PATH = "/api/media-index"

    const val WHERE_TO_CHANGE =
        "To turn it on or off, say \"turn off searchable recordings\" (or on) in chat. " +
            "Deleting the stored words is done in Settings on your PC."

    const val OLD_PC =
        "This PC doesn't have searchable recordings set up, or its Atlas is older than this app."

    const val NOT_NOW = "Your PC couldn't read this just now. Try Refresh in a moment."

    data class View(
        val enabled: Boolean,
        val waiting: Boolean,
        val line: String?,
        val disclosure: String?,
        val files: Long?,
        val lines: Long?,
        val screenLines: Long?,
    )

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.num(key: String): Long? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.longOrNull?.takeIf { it >= 0 }

    private fun JsonObject.flag(key: String): Boolean =
        (this[key] as? JsonPrimitive)?.booleanOrNull == true

    fun view(answer: JsonObject): View = View(
        enabled = answer.flag("enabled"),
        waiting = answer.flag("waiting"),
        line = answer.str("line"),
        disclosure = answer.str("disclosure"),
        files = answer.num("files"),
        lines = answer.num("lines"),
        screenLines = answer.num("screen_lines"),
    )

    /** "12 recordings, 340 stored lines (20 of them read from the screen)." or null. */
    fun countsLine(v: View): String? {
        val files = v.files ?: return null
        val lines = v.lines ?: return null
        val rec = if (files == 1L) "1 recording" else "$files recordings"
        val stored = if (lines == 1L) "1 stored line" else "$lines stored lines"
        val screen = v.screenLines?.takeIf { it > 0 }?.let { " ($it of them read from the screen)" }.orEmpty()
        return "$rec, $stored$screen."
    }

    fun failure(e: ApiError): String? = when (e) {
        ApiError.NotFound -> OLD_PC
        ApiError.NotAvailable -> NOT_NOW
        else -> null
    }
}
