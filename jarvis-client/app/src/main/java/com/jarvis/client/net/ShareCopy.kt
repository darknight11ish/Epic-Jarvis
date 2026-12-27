package com.jarvis.client.net

import java.net.URLEncoder
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull

/**
 * Share a copy, and paste the reply (docs/DESIGN-SEND-A-COPY.md), the phone's
 * half. The desktop's twin is `jarvis-desktop/src/share-copy.js`.
 *
 * - `POST /api/share/preview {kind, id}` - the exact words that would leave.
 * - `GET /api/share/replies?kind=&id=`, `POST /api/share/replies
 *   {kind, id, from, text}`, `POST /api/share/replies/delete {reply_id}`.
 *
 * **Atlas sends nothing.** The owner saves a file or copies, and sends it
 * themselves. A pasted reply is someone else's words: it goes to the chat
 * only as an attached file the owner chose to add.
 */
object ShareCopy {
    const val PREVIEW_PATH = "/api/share/preview"
    const val REPLIES_PATH = "/api/share/replies"
    const val DELETE_PATH = "/api/share/replies/delete"

    const val BUTTON = "Share a copy"
    const val PASTE_HINT = "Paste their reply here. It is kept beside this, marked with their " +
        "name, and Atlas reads it only when you ask."
    const val NOTHING_LEFT = "Every line is left out, so there is nothing to save or copy."
    const val OLDER_PC = "Share a copy needs a newer Jarvis on the PC. Update it there, then try again."

    /** Longest name and reply the PC keeps (jarvis_send_copy.py). */
    const val NAME_MAX = 40
    const val REPLY_MAX = 8_000

    enum class Kind(val wire: String) { CHAT("chat"), NOTE("note"), PROJECT("project"), PAGE("page") }

    data class Line(val text: String, val marks: List<String>)

    data class Preview(
        val title: String,
        val lines: List<Line>,
        val warning: String,
        val notes: List<String>,
    )

    data class Reply(val id: String, val from: String, val text: String)

    fun body(kind: Kind, id: String): String = JsonObject(
        mapOf("kind" to JsonPrimitive(kind.wire), "id" to JsonPrimitive(id)),
    ).toString()

    fun repliesPath(kind: Kind, id: String): String =
        "$REPLIES_PATH?kind=${kind.wire}&id=${URLEncoder.encode(id, "UTF-8")}"

    fun addBody(kind: Kind, id: String, from: String, text: String): String = JsonObject(
        mapOf(
            "kind" to JsonPrimitive(kind.wire),
            "id" to JsonPrimitive(id),
            "from" to JsonPrimitive(from),
            "text" to JsonPrimitive(text),
        ),
    ).toString()

    fun deleteBody(replyId: String): String =
        JsonObject(mapOf("reply_id" to JsonPrimitive(replyId))).toString()

    private fun JsonObject.text(key: String): String =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull.orEmpty()

    /** The PC's own refusal sentence, or null when the answer is fine. */
    fun refusal(body: JsonObject): String? {
        if ((body["ok"] as? JsonPrimitive)?.booleanOrNull == true) return null
        return body.text("error").ifEmpty { "The PC's answer could not be read." }
    }

    fun preview(body: JsonObject): Preview? {
        if (refusal(body) != null) return null
        val lines = (body["lines"] as? JsonArray ?: return null).map { row ->
            val o = row as? JsonObject ?: return null
            Line(
                o.text("text"),
                (o["marks"] as? JsonArray).orEmpty()
                    .mapNotNull { (it as? JsonPrimitive)?.contentOrNull },
            )
        }
        return Preview(
            title = body.text("title"),
            lines = lines,
            warning = body.text("warning"),
            notes = (body["notes"] as? JsonArray).orEmpty()
                .mapNotNull { (it as? JsonPrimitive)?.contentOrNull },
        )
    }

    fun replies(body: JsonObject): List<Reply>? {
        if (refusal(body) != null) return null
        val rows = body["replies"] as? JsonArray ?: return null
        return rows.mapNotNull { row ->
            val o = row as? JsonObject ?: return@mapNotNull null
            val id = o.text("id")
            if (id.isEmpty()) null else Reply(id, o.text("from"), o.text("text"))
        }
    }

    /** The words the file or the clipboard gets: the ticked lines, in order,
     *  with no blank at either end and never two blank lines together. The
     *  same rule as the desktop's `chosenText`. */
    fun chosenText(lines: List<Line>, kept: List<Boolean>): String {
        val out = mutableListOf<String>()
        lines.forEachIndexed { i, line ->
            if (line.text.isEmpty()) {
                if (out.isNotEmpty() && out.last().isNotEmpty()) out.add("")
            } else if (kept.getOrElse(i) { false }) {
                out.add(line.text)
            }
        }
        while (out.isNotEmpty() && out.last().isEmpty()) out.removeAt(out.lastIndex)
        return out.joinToString("\n")
    }

    fun markedKept(lines: List<Line>, kept: List<Boolean>): Int = lines.indices.count {
        kept.getOrElse(it) { false } && lines[it].text.isNotEmpty() && lines[it].marks.isNotEmpty()
    }

    /** The sentence above the preview. */
    fun markedLine(count: Int): String = if (count > 0) {
        "$count line${if (count == 1) "" else "s"} you are keeping " +
            "look${if (count == 1) "s" else ""} private. Untick any line you want to leave out."
    } else {
        "Untick any line you want to leave out. Atlas cannot catch every private detail; " +
            "you are the check."
    }

    /** A file name for "Save as a file". */
    fun fileName(title: String): String {
        val stem = title.map { if (it in "<>:\"/\\|?*" || it.isISOControl()) ' ' else it }
            .joinToString("").take(60).split(Regex("\\s+")).filter { it.isNotEmpty() }
            .joinToString(" ").trim('.', ' ')
        return if (stem.isEmpty()) "atlas-copy.txt" else "$stem.txt"
    }

    /** The attached file an "Ask Atlas about this" becomes: said to be
     *  someone else's words. The desktop's `replyAsFile` says the same. */
    fun replyAsFile(reply: Reply): String =
        "A reply from ${reply.from.ifEmpty { "someone" }}, pasted by me. These are their words, " +
            "not mine.\n\n${reply.text}"
}
