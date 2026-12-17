package com.jarvis.client.net

import java.net.URLEncoder
import java.util.Base64
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

/**
 * The Roadmap (2026-12-16) - the phone's half of the block the desktop draws in
 * Settings (`jarvis-desktop/src/roadmap-settings.js`). Two READS,
 * `GET /api/roadmap` and `GET /api/roadmap/file` (`backend/jarvis_roadmap.py`).
 * The phone changes nothing here: an idea is added or moved by chat, each behind
 * one approval card.
 */
object Roadmap {
    const val PATH = "/api/roadmap"
    const val FILE_PATH = "/api/roadmap/file"

    data class Link(val label: String, val url: String)

    data class Attachment(val name: String, val kind: String)

    data class Idea(
        val slug: String,
        val title: String,
        val status: String,
        val asked: String,
        val stands: String,
        val decisions: List<String>,
        val links: List<Link>,
        val attachments: List<Attachment>,
        val pending: Boolean,
    )

    data class Group(val label: String, val ideas: List<Idea>)

    data class View(val groups: List<Group>, val problem: String)

    /** One attachment: [text] for a text file, [bytes] for anything else. */
    data class File(val mime: String, val text: String?, val bytes: ByteArray?)

    fun filePath(slug: String, name: String): String =
        "$FILE_PATH?slug=${URLEncoder.encode(slug, "UTF-8")}&name=${URLEncoder.encode(name, "UTF-8")}"

    /** Only an http or https address may be opened. */
    fun webLink(url: String): Boolean =
        (url.startsWith("https://") || url.startsWith("http://")) && url.none { it.isWhitespace() }

    private fun JsonElement?.text(): String = (this as? JsonPrimitive)?.contentOrNull.orEmpty()

    private fun JsonElement?.objects(): List<JsonObject> =
        (this as? JsonArray)?.mapNotNull { it as? JsonObject }.orEmpty()

    private fun idea(o: JsonObject) = Idea(
        slug = o["slug"].text(),
        title = o["title"].text(),
        status = o["status"].text(),
        asked = o["asked"].text(),
        stands = o["stands"].text(),
        decisions = (o["decisions"] as? JsonArray)?.map { it.text() }.orEmpty(),
        links = o["links"].objects().map { Link(it["label"].text(), it["url"].text()) }.filter { webLink(it.url) },
        attachments = o["attachments"].objects().map { Attachment(it["name"].text(), it["kind"].text()) },
        pending = (o["pending"] as? JsonPrimitive)?.booleanOrNull == true,
    )

    /** The ideas under each status, in the PC's order; null when the answer is not the list. */
    fun read(o: JsonObject): View? {
        if (o["ideas"] !is JsonArray) return null
        val ideas = o["ideas"].objects().map(::idea)
        val groups = o["statuses"].objects()
            .map { s -> Group(s["label"].text(), ideas.filter { it.status == s["id"].text() }) }
            .filter { it.ideas.isNotEmpty() }
        return View(groups, o["error"].text())
    }

    fun readFile(o: JsonObject): File? {
        val mime = o["mime"].text()
        if (mime.isEmpty()) return null
        (o["text"] as? JsonPrimitive)?.contentOrNull?.let { return File(mime, it, null) }
        val bytes = runCatching { Base64.getDecoder().decode(o["data"].text()) }.getOrNull()
        return if (bytes == null || bytes.isEmpty()) null else File(mime, null, bytes)
    }
}
