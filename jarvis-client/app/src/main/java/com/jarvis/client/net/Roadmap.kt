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
    const val STATUS_PATH = "/api/roadmap/status"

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
        val topic: String,
    )

    data class Group(val label: String, val ideas: List<Idea>)

    data class Topic(val id: String, val label: String)

    data class View(val groups: List<Group>, val problem: String, val topics: List<Topic>) {
        private val all get() = groups.flatMap { it.ideas }

        /** The topic buttons: "All", then the PC's own topics with their counts. */
        fun choices(): List<Topic> = if (topics.isEmpty()) {
            emptyList()
        } else {
            listOf(Topic("", "All (${all.size})")) +
                topics.map { t -> Topic(t.id, "${t.label} (${all.count { it.topic == t.id }})") }
        }

        /** [groups] with only [topic]'s ideas ("" is all), empty ones left out. */
        fun inTopic(topic: String): List<Group> =
            if (topic.isEmpty()) {
                groups
            } else {
                groups.map { g -> g.copy(ideas = g.ideas.filter { it.topic == topic }) }
                    .filter { it.ideas.isNotEmpty() }
            }
    }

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
        topic = o["topic"].text(),
    )

    /** The ideas under each status, in the PC's order; null when the answer is not the list. */
    fun read(o: JsonObject): View? {
        if (o["ideas"] !is JsonArray) return null
        val ideas = o["ideas"].objects().map(::idea)
        val groups = o["statuses"].objects()
            .map { s -> Group(s["label"].text(), ideas.filter { it.status == s["id"].text() }) }
            .filter { it.ideas.isNotEmpty() }
        val topics = o["topics"].objects().map { Topic(it["id"].text(), it["label"].text()) }
        return View(groups, o["error"].text(), topics)
    }

    /** One device's record. A missing one is "not tried", never a pass. */
    data class Tried(val result: String, val date: String, val note: String)

    /** One feature or tool. [live] is same, tap, file, no or unchecked. */
    data class Row(
        val title: String,
        val group: String,
        val surface: String,
        val live: String,
        val liveWhy: String,
        val pc: Tried?,
        val phone: Tried?,
    )

    data class Status(val rows: List<Row>, val checked: String, val tried: Int, val passed: Int, val trouble: Int)

    enum class Filter(val label: String) {
        ALL("All"),
        UNTESTED("Not tried"),
        TROUBLE("Failed or blocked"),
        LIVE("Different in Atlas Live"),
    }

    private val RESULTS = mapOf(
        "passed" to "passed",
        "partly" to "partly worked",
        "failed" to "failed",
        "blocked" to "blocked",
    )

    private fun tried(e: JsonElement?): Tried? {
        val o = e as? JsonObject ?: return null
        val result = o["result"].text()
        return if (result in RESULTS) Tried(result, o["date"].text(), o["note"].text()) else null
    }

    /** `GET /api/roadmap/status`; null when the PC has no record to show. */
    fun readStatus(o: JsonObject): Status? {
        if (o["rows"] !is JsonArray) return null
        val rows = o["rows"].objects().map {
            Row(
                title = it["title"].text(),
                group = it["group"].text(),
                surface = it["surface"].text(),
                live = it["live"].text(),
                liveWhy = it["live_why"].text(),
                pc = tried(it["pc"]),
                phone = tried(it["phone"]),
            )
        }
        if (rows.isEmpty()) return null
        val totals = o["totals"] as? JsonObject
        fun total(name: String) = totals?.get(name).text().toIntOrNull() ?: 0
        return Status(rows, o["checked"].text(), total("tried"), total("passed"), total("trouble"))
    }

    fun summary(s: Status): String =
        "${s.tried} of ${s.rows.size} features and tools have been tried on a real device " +
            "(${s.passed} passed on every device tried, ${s.trouble} failed or blocked). Record checked ${s.checked}."

    /** "PC: passed 2026-12-21"; null when the feature is not on that device. */
    fun deviceWords(row: Row, pc: Boolean): String? {
        val name = if (pc) "PC" else "Phone"
        val seen = if (pc) row.pc else row.phone
        if (seen == null && row.surface == if (pc) "phone" else "desktop") return null
        return if (seen == null) "$name: not tried" else "$name: ${RESULTS[seen.result]} ${seen.date}"
    }

    fun liveWords(row: Row): String = when (row.live) {
        "same" -> "Chat and Live"
        "tap" -> "Chat; Live needs a tap"
        "file" -> "Chat; needs a file or screen"
        "no" -> "Not in Atlas Live"
        else -> "Live: not checked"
    }

    fun shows(row: Row, filter: Filter): Boolean = when (filter) {
        Filter.ALL -> true
        Filter.UNTESTED -> row.pc == null && row.phone == null
        Filter.TROUBLE -> listOfNotNull(row.pc, row.phone).any { it.result == "failed" || it.result == "blocked" }
        Filter.LIVE -> row.live == "tap" || row.live == "file" || row.live == "no"
    }

    fun readFile(o: JsonObject): File? {
        val mime = o["mime"].text()
        if (mime.isEmpty()) return null
        (o["text"] as? JsonPrimitive)?.contentOrNull?.let { return File(mime, it, null) }
        val bytes = runCatching { Base64.getDecoder().decode(o["data"].text()) }.getOrNull()
        return if (bytes == null || bytes.isEmpty()) null else File(mime, null, bytes)
    }
}
