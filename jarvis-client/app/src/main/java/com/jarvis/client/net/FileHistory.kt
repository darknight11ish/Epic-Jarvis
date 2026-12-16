package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.longOrNull

/**
 * "File history" on the phone (2026-12-12; docs/JARVIS-API.md section 140,
 * `backend/jarvis_file_guardian.py` through `jarvis_brain_reads.py`): the
 * copies Atlas took of a file before changing it, the difference between a
 * copy and the file now, and "Put this version back".
 *
 * WHY IT IS ON THE PHONE NOW. Until 2026-12-12 the PC refused all three routes
 * from another device. The owner ruled that day that file history comes to
 * the phone, with the restore behind the usual approval card - so the PC now
 * answers the paired phone the same way it answers its own desktop app.
 *
 * WHAT DOES NOT CHANGE. A restore still raises the EXISTING `undo_action` card
 * on the PC side and writes nothing until a person says yes; this phone never
 * approves it by sending the request. The request is held on a stale link like
 * every change (rule 4), and the plate is never drawn while App lock or the
 * hidden lists are on - and the reads also send `app_locked`/
 * `hide_memory_lists`, which can only ADD withholding on the PC.
 *
 * Every sentence the owner reads about a copy is the PC's own (`words`,
 * `when`, `reason`) except the fixed labels in [WORDS].
 */
object FileHistory {
    const val SNAPSHOTS_PATH = "/api/guardian/snapshots"
    const val DIFF_PATH = "/api/guardian/diff"
    const val RESTORE_PATH = "/api/guardian/restore"

    /** How many copies one read asks for; the PC bounds it again. */
    const val PAGE = 30

    /** The phone's own second cap on a diff; the PC already bounds it. */
    const val MAX_DIFF_VIEW_CHARS = 20_000

    object WORDS {
        const val TITLE = "File history"
        const val UNDER =
            "Copies Atlas took of a file before changing it. They are kept on your PC; " +
                "putting one back asks you first, on an approval card."
        const val EMPTY = "No copies yet. Atlas hasn't changed a file it keeps a copy of."
        const val OLD_PC =
            "Your PC's Atlas doesn't have file history yet, or it's older than this app. " +
                "Run apply-patches.ps1 on the PC."
        const val NOT_NOW = "Your PC couldn't read the file history just now. Try Refresh in a moment."
        const val SHOW_DIFF = "Show the difference"
        const val CLOSE_DIFF = "Close the difference"
        const val RESTORE = "Put this version back"
        const val WAITING = "Waiting for your answer on the approval card…"
        const val SAME = "The file is already that version."
        const val BINARY = "One of the two versions is a binary file, so there is no line difference to show."
        const val DIFF_CUT = "The difference is long, so only the beginning is shown."
    }

    data class Row(
        val path: String,
        val label: String,
        val sha256: String,
        val size: Long,
        val timestamp: Double,
        val whenWords: String,
        val reason: String,
    )

    data class Page(
        val rows: List<Row>,
        /** The PC's own sentence when it withheld or refused, else null. */
        val words: String?,
        val withheld: Boolean,
        val more: Boolean,
    )

    data class Diff(val text: String, val truncated: Boolean, val words: String?)

    data class Restored(val ok: Boolean, val changed: Boolean, val words: String?)

    private fun JsonObject.str(key: String): String =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim().orEmpty()

    private fun JsonObject.flag(key: String): Boolean =
        (this[key] as? JsonPrimitive)?.booleanOrNull == true

    /** The query for a read: the page size plus the two privacy flags. */
    fun snapshotsQuery(hidden: Boolean): String =
        "?limit=$PAGE" + if (hidden) "&app_locked=1&hide_memory_lists=1" else ""

    fun diffQuery(row: Row, hidden: Boolean): String =
        "?path=" + java.net.URLEncoder.encode(row.path, "UTF-8") +
            "&sha_before=" + java.net.URLEncoder.encode(row.sha256, "UTF-8") +
            if (hidden) "&app_locked=1&hide_memory_lists=1" else ""

    /** The exact two strings a restore sends for one row - never a typed path. */
    fun restoreBody(row: Row): String {
        fun q(s: String) = JsonPrimitive(s).toString()
        return """{"path":${q(row.path)},"sha_before":${q(row.sha256)}}"""
    }

    private fun row(raw: JsonElement): Row? {
        val o = raw as? JsonObject ?: return null
        val path = o.str("path")
        val sha = o.str("before_sha256").lowercase()
        if (path.isEmpty() || sha.isEmpty()) return null
        val size = (o["size"] as? JsonPrimitive)?.takeIf { !it.isString }?.longOrNull ?: 0L
        val ts = (o["timestamp"] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull ?: 0.0
        return Row(
            path = path,
            label = o.str("label").ifEmpty { path },
            sha256 = sha,
            size = size.coerceAtLeast(0L),
            timestamp = ts,
            whenWords = o.str("when"),
            reason = o.str("reason"),
        )
    }

    /** The snapshots answer, newest first whatever order it arrived in. */
    fun page(answer: JsonObject): Page {
        val withheld = answer.flag("withheld")
        val refused = (answer["ok"] as? JsonPrimitive)?.booleanOrNull == false || answer.flag("refused")
        if (withheld || refused) {
            val words = answer.str("words").ifEmpty { answer.str("why") }.ifEmpty { WORDS.NOT_NOW }
            return Page(emptyList(), words, withheld, more = false)
        }
        val rows = (answer["snapshots"] as? JsonArray).orEmpty().mapNotNull(::row)
            .sortedByDescending { it.timestamp }
        return Page(rows, answer.str("words").ifEmpty { null }, withheld = false, more = answer.flag("more"))
    }

    fun diff(answer: JsonObject): Diff {
        // Read raw, not through str(): a diff's leading space is meaningful.
        val whole = (answer["diff"] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull.orEmpty()
        var shown = whole
        var truncated = answer.flag("truncated")
        if (shown.length > MAX_DIFF_VIEW_CHARS) {
            shown = shown.take(MAX_DIFF_VIEW_CHARS)
            truncated = true
        }
        val base = answer.str("words").ifEmpty { null }
        if (shown.isEmpty()) {
            return Diff("", false, base ?: if (answer.flag("same")) WORDS.SAME else WORDS.BINARY)
        }
        return Diff(shown, truncated, base ?: if (truncated) WORDS.DIFF_CUT else null)
    }

    /**
     * What a restore answer means. `changed` is true ONLY when the PC says it
     * changed the file - a denied card changes nothing, so the list is not
     * re-read for it.
     */
    fun restored(answer: JsonObject): Restored {
        val ok = answer.flag("ok")
        return Restored(ok, ok && answer.flag("changed"), answer.str("words").ifEmpty { null })
    }

    /** Bytes, in the same words the desktop's drawer uses. */
    fun sizeWords(bytes: Long): String = when {
        bytes < 0 -> ""
        bytes < 1024 -> "$bytes bytes"
        bytes < 1024 * 1024 -> String.format(java.util.Locale.ROOT, "%.1f KB", bytes / 1024.0)
        else -> String.format(java.util.Locale.ROOT, "%.1f MB", bytes / (1024.0 * 1024.0))
    }

    /**
     * The PC's raw answer to one of the three routes: its status and its body.
     * Kept raw because a PC older than 2026-12-12 refuses the phone with a 403
     * whose `why` is `not_this_pc`, and that must read as "update the PC",
     * never as "the pairing token is wrong".
     */
    data class Reply(val code: Int, val body: JsonObject?)

    const val BAD_KEY = "Your PC did not accept this phone's key. Pair it again."

    const val PC_ONLY_STILL =
        "Your PC's Atlas still keeps file history to the PC itself. Update it " +
            "(run apply-patches.ps1 on the PC) to see it here."

    /**
     * The sentence for a reply that is not a usable answer, or null when [reply]
     * carries one ([page], [diff] or [restored] then reads it).
     */
    fun problem(reply: Reply): String? {
        val body = reply.body
        return when {
            reply.code == 403 && body?.str("why") == "not_this_pc" -> PC_ONLY_STILL
            reply.code == 404 || reply.code == 501 -> WORDS.OLD_PC
            reply.code == 401 || reply.code == 403 -> BAD_KEY
            body == null -> WORDS.NOT_NOW
            reply.code in 200..299 -> null
            // A 400 carries the PC's own sentence ("Say which file ..."), in
            // the same shape as an answer, so it is read like one.
            reply.code == 400 -> null
            else -> body.str("words").ifEmpty { WORDS.NOT_NOW }
        }
    }
}
