package com.jarvis.client.data

import com.jarvis.client.net.GateHistoryItem
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.UndoEntry
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlin.math.roundToLong

/**
 * "What Atlas did" (2026-12-12): one list, newest first, of the cards the
 * owner approved and the changes on the Undo shelf, from the last day.
 *
 * Undo is offered ONLY for a shelf entry that says it can be undone (by either
 * name, the way the Undo shelf reads it, [UndoEntry.canRevert]); an approval
 * alone has no Undo, because nothing says how to reverse it, and the PC still
 * refuses an Undo it cannot do. A message still inside its send window
 * (category "hold") has not happened yet, so it is not listed.
 *
 * Nothing new is read: the rows come from the same two lists the Inbox already
 * keeps ([com.jarvis.client.JarvisRuntime.pastApprovals] and
 * [com.jarvis.client.JarvisRuntime.undo]). The desktop's didRows
 * (jarvis_hud.html) follows the same rules, and both are held to
 * contract/did-timeline-cases.json.
 */
object DidTimeline {
    const val WINDOW_HOURS = 24
    const val MAX_ROWS = 30

    /** The panel's name, the one the chat sentence opens. */
    const val SHOW_DID = "did"
    const val TITLE = "What Atlas did in the last day"

    data class Row(
        val id: String,
        val atMs: Long,
        val text: String,
        /** "approved" (a card you approved) or "change" (on the Undo shelf). */
        val kind: String,
        val undo: Boolean,
        /** Why a change cannot be undone, when the PC said. */
        val why: String?,
    )

    private val SEPARATORS = Regex("[_.\\-]+")
    private val SPACES = Regex("\\s+")

    /** "note_write" -> "Note write": an action's own name, readable. */
    fun words(action: String?): String {
        val t = action.orEmpty().replace(SEPARATORS, " ").replace(SPACES, " ").trim()
        return t.replaceFirstChar { it.uppercase() }
    }

    private fun first(vararg xs: String?): String =
        xs.firstNotNullOfOrNull { x -> x?.trim()?.takeIf { it.isNotEmpty() } }.orEmpty()

    fun rows(history: List<GateHistoryItem>, shelf: List<UndoEntry>, nowMs: Long): List<Row> {
        val since = nowMs - WINDOW_HOURS * 3_600_000L
        val out = ArrayList<Row>()
        for (h in history) {
            if (h.id.isBlank()) continue
            if (h.state.lowercase() != "approved") continue
            val t = h.decidedAt ?: h.createdAt
            val at = (t * 1000).roundToLong()
            if (at < since) continue
            val text = first(h.notice?.title, h.summary).ifEmpty { words(h.action) }
            if (text.isEmpty()) continue
            out += Row(h.id, at, text, "approved", undo = false, why = null)
        }
        for (u in shelf) {
            if (u.id.isBlank()) continue
            if (u.category.orEmpty().lowercase() == "hold") continue
            if (u.atMs < since) continue
            val text = first(u.label, u.what).ifEmpty { words(u.action) }.ifEmpty { words(u.kind) }
            if (text.isEmpty()) continue
            val can = u.canRevert
            out += Row(u.id, u.atMs, text, "change", undo = can, why = if (can) null else first(u.reason).ifEmpty { null })
        }
        return out.sortedByDescending { it.atMs }.take(MAX_ROWS)
    }

    /** "What did you do today?" in the chat or Atlas Live: the PC's
     *  X-Jarvis-Route `ui_show`, when it names a panel this phone has. */
    fun showFromRoute(header: String?): String? {
        if (header.isNullOrBlank()) return null
        val root = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return null
        val show = (root["ui_show"] as? JsonPrimitive)?.takeIf { it.isString }?.content ?: return null
        return show.takeIf { it == SHOW_DID }
    }
}
