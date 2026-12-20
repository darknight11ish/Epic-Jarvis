package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.longOrNull

/**
 * The Undo button under an answer that changed something (the owner's pick of
 * 2026-12-13; backend jarvis_receipts.py; docs/JARVIS-API.md section 132). It
 * replaces the Inbox's empty undo shelf: nothing ever put an entry on that
 * shelf (`jarvis_undo.record()` has no caller).
 *
 * An answer names the receipts it made in one of three ways, all read here:
 *  - a quick answer: `undo` (a list of receipt ids) in `X-Jarvis-Route`
 *    ([idsFromRoute]);
 *  - a model turn: `: jarvis-undo <id>` lines in the stream ([idFromLine],
 *    read by [ChatChunkParser]);
 *  - a note change approved after the answer went out: `receipt` on the note
 *    job's follow ([idFromJob]).
 *
 * The phone then reads those receipts (`GET /api/receipts?ids=`) and shows
 * Undo only for the ones the PC says can still be undone. Pressing Undo is
 * `POST /api/receipts/<id>/undo`: the PC raises ONE `undo_action` approval
 * card and puts the change back only on the owner's yes there - nothing here
 * approves it. The phone polls how the card ended and shows the PC's own
 * sentence; then the button is gone. One Undo per change.
 *
 * Held on a stale link and while the private lists are hidden
 * ([com.jarvis.client.JarvisRuntime.undoChangeUndo]). The desktop says the
 * same words (jarvis-desktop/src/undo-change.js).
 *
 * Pure Kotlin, no Android types, so `UndoChangeTest` runs it on a plain JVM.
 */
object UndoChange {
    const val LIST_PATH = "/api/receipts"
    const val ROUTE_KEY = "undo"

    /** At most this many changes are offered under one answer. */
    const val MAX_IDS = 5

    /** How often the card's outcome is read while it waits. */
    const val POLL_MS = 2_000L

    /** A card can wait fifteen minutes; after a little longer the button stops asking. */
    const val GIVE_UP_MS = 16 * 60 * 1000L

    /** The button's own words, the desktop's word for word. The PC's sentences are shown as they come. */
    val WORDS: Map<String, String> = mapOf(
        "title" to "Undo this change",
        "undo" to "Undo",
        "changed" to "This answer changed something.",
        "asking" to "Asking the PC for the approval card...",
        "waiting" to "Waiting for your yes on the approval card. Nothing has changed yet.",
        "undone" to "Approved. The change was put back.",
        "lost" to "Could not find out how the Undo card ended. Check the approval card.",
        "again" to "Another Undo card was waiting, so this change was not asked about. You can press Undo again.",
        "locked" to "Unlock Jarvis to undo this.",
        "stale" to "The connection to Jarvis is catching up, so nothing can be sent until it does.",
        "gone" to "This change can no longer be undone - Jarvis no longer has its record.",
        "already" to "This change was already undone.",
        "missing" to "Your PC's Jarvis cannot undo changes from here yet - update the backend on the PC.",
    )

    /** One of [WORDS]. */
    fun w(key: String): String = WORDS.getValue(key)

    private val ID = Regex("^[A-Za-z0-9_-]{4,64}$")
    private val MARK = Regex("^:\\s*jarvis-undo\\s+(\\S+)\\s*$")

    fun validId(id: String?): Boolean = id != null && ID.matches(id)

    /** The ids, checked, without repeats, at most [MAX_IDS]. */
    fun checkIds(list: List<String?>): List<String> {
        val out = ArrayList<String>()
        for (raw in list) {
            val id = raw?.trim().orEmpty()
            if (validId(id) && id !in out) out.add(id)
            if (out.size >= MAX_IDS) break
        }
        return out
    }

    /** `: jarvis-undo <id>` -> the id, or null. */
    fun idFromLine(line: String): String? =
        MARK.find(line.trim())?.groupValues?.get(1)?.takeIf { validId(it) }

    /** `X-Jarvis-Route`'s `undo` list, checked. */
    fun idsFromRoute(header: String?): List<String> {
        val list = MemoryUsed.route(header)?.get(ROUTE_KEY) as? JsonArray ?: return emptyList()
        return checkIds(list.map { (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.contentOrNull })
    }

    /** A note job's `receipt` once the PC filed it, or null. */
    fun idFromJob(job: JsonObject?): String? =
        (job?.get("receipt") as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()
            ?.takeIf { validId(it) }

    /** `GET /api/receipts?ids=` for these ids, or null when none is left. */
    fun readPath(ids: List<String>): String? {
        val ok = checkIds(ids)
        if (ok.isEmpty()) return null
        return "/api/receipts?limit=$MAX_IDS&ids=" + ok.joinToString(",")
    }

    /** `POST /api/receipts/<id>/undo`, or null for an id of the wrong shape. */
    fun undoPath(id: String): String? = if (validId(id)) "/api/receipts/$id/undo" else null

    /** What the PC answered: its status and body. */
    data class Reply(val code: Int, val body: JsonObject?)

    data class Row(val id: String, val undoable: Boolean, val undone: Boolean, val summary: String)
    data class Last(val id: String, val outcome: String, val message: String)
    data class Read(
        val available: Boolean,
        val hidden: Boolean = false,
        val rows: List<Row> = emptyList(),
        val waiting: Boolean = false,
        val last: Last? = null,
    )

    private fun text(o: JsonObject?, key: String): String =
        (o?.get(key) as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim().orEmpty()

    private fun bool(o: JsonObject?, key: String): Boolean {
        val p = o?.get(key) as? JsonPrimitive ?: return false
        return p.booleanOrNull ?: ((p.longOrNull ?: 0L) != 0L)
    }

    /** A 404 that jarvis_receipts itself sent carries `"ok": false`; a PC without the routes does not. */
    private fun own404(body: JsonObject?): Boolean =
        (body?.get("ok") as? JsonPrimitive)?.booleanOrNull == false

    /** The PC has no receipts routes (an older backend, or the receipts plugin off). */
    fun missing(reply: Reply): Boolean =
        (reply.code == 404 && !own404(reply.body)) || reply.code == 501

    /**
     * `GET /api/receipts?ids=`'s answer, read. Only the ids, whether each can
     * still be undone, its one-line summary, whether a card waits and the
     * last card's sentence are kept - never a path or a snapshot. A locked
     * answer from the PC (`withheld`) reads as [Read.hidden].
     */
    fun parseRead(reply: Reply): Read {
        if (reply.code !in 200..299 || reply.body == null) return Read(available = false)
        val body = reply.body
        if (bool(body, "withheld")) return Read(available = true, hidden = true)
        val rows = (body["receipts"] as? JsonArray).orEmpty().mapNotNull { el ->
            val r = el as? JsonObject ?: return@mapNotNull null
            val id = text(r, "receipt_id")
            if (!validId(id)) return@mapNotNull null
            Row(id, bool(r, "undoable"), bool(r, "undone"), text(r, "summary").take(200))
        }.take(MAX_IDS)
        val l = body["last"] as? JsonObject
        val last = l?.let { Last(text(it, "receipt_id"), text(it, "outcome"), text(it, "message").take(400)) }
        return Read(available = true, rows = rows, waiting = bool(body, "waiting"), last = last)
    }

    /**
     * How an Undo card for [id] ended, from a fresh read, or null while it is
     * still waiting (or the read cannot tell yet). [Outcome.again] is true when
     * this change was never asked about (another card was in the way), so its
     * button comes back.
     */
    data class Outcome(val text: String, val again: Boolean)

    fun outcomeFor(read: Read, id: String): Outcome? {
        if (!read.available || read.hidden || read.waiting) return null
        val last = read.last
        if (last != null && last.id == id) return Outcome(last.message.ifBlank { w("undone") }, false)
        if (read.rows.any { it.id == id && it.undone }) return Outcome(w("already"), false)
        return Outcome(w("again"), true)
    }

    /** What pressing Undo got back: the card is up ([waiting]), or a sentence and whether the button stays. */
    data class Press(val waiting: Boolean, val text: String, val keepsButton: Boolean)

    /** `POST /api/receipts/<id>/undo`'s answer, read. */
    fun pressFor(reply: Reply): Press = when {
        reply.code in 200..299 -> Press(true, text(reply.body, "message").ifBlank { w("waiting") }, false)
        missing(reply) -> Press(false, w("missing"), false)
        reply.code == 404 -> Press(false, w("gone"), false)
        reply.code == 409 -> Press(false, w("already"), false)
        // Any other refusal is the PC's own sentence; the change was not asked
        // about, so the button stays.
        else -> Press(false, text(reply.body, "error").ifBlank { "Jarvis could not ask for the Undo card." }, true)
    }
}
