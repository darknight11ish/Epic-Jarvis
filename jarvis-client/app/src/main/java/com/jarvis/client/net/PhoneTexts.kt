package com.jarvis.client.net

import com.jarvis.client.data.NotificationRedactor
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray

/**
 * Reading this phone's text messages when the owner asks on either app, and on
 * the schedule he sets (the owner's decision of 2026-12-26, backend
 * jarvis_texts.py).
 *
 * The PC publishes `texts_request`; this phone answers it, and only while the
 * "Reading texts" switch here is on and Android's text permission is granted.
 * The people on his skip list are left out and one-time codes are hidden before
 * anything leaves the phone; the PC applies both again.
 *
 * Everything here is pure, so `PhoneTextsTest` holds it on the JVM.
 */
object PhoneTexts {

    const val EVENT = "texts_request"
    const val PATH = "/api/texts"
    const val ANSWER_PATH = "/api/phone/texts"

    const val SECTION = "Reading texts"
    const val SWITCH_TITLE = "Read your text messages"

    const val ABOUT = "Atlas reads your texts only when you ask (\"read my texts\" or " +
        "\"find texts about the dentist\"), " +
        "or on a schedule you set (\"check my texts every 3 hours\"), from either app. " +
        "They go to your PC, never to a cloud model."

    const val LIMITS = "Text messages only, not chat apps or picture messages. " +
        "One-time codes are hidden. Say \"don't read texts from\" and a name to leave someone out."

    const val OFF_LINE = "Off. Nothing on this phone reads your texts."
    const val ON_LINE = "On. Read only when you ask, or on your schedule."
    const val NO_PERMISSION = "Android's text permission is off, so nothing can be read."

    /** Android may block this for an app installed from a file. */
    const val RESTRICTED = "If Android won't let you allow it: open this app in Android's " +
        "settings, tap the three dots, choose \"Allow restricted settings\", then try again."

    /** How much of one text is sent. The PC cuts it again. */
    const val MAX_BODY = 400

    /** A request this old (seconds) is left alone: the chat stopped waiting long ago. */
    const val STALE_SEC = 120.0

    data class Request(
        val id: String,
        val since: Double,
        val limit: Int,
        val contact: String,
        val skip: List<String>,
        val expires: Double,
        /** A topic to search for, or "" to read the newest. */
        val about: String = "",
        /** True for the PC's search copy: the oldest texts after [since], not the newest. */
        val oldest: Boolean = false,
    )

    data class Row(
        val from: String,
        val number: String,
        val body: String,
        /** Seconds since 1970, as the PC counts. */
        val at: Double,
        val out: Boolean,
    )

    fun parse(data: Any?): Request? {
        val obj = data as? JsonObject ?: return null
        val id = text(obj, "id").takeIf { it.isNotBlank() } ?: return null
        return Request(
            id = id,
            since = (obj["since"] as? JsonPrimitive)?.doubleOrNull ?: 0.0,
            limit = ((obj["limit"] as? JsonPrimitive)?.intOrNull ?: 30).coerceIn(1, 30),
            contact = text(obj, "contact"),
            skip = (obj["skip"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }
                .orEmpty(),
            expires = (obj["expires"] as? JsonPrimitive)?.doubleOrNull ?: 0.0,
            about = text(obj, "about"),
            oldest = (obj["oldest"] as? JsonPrimitive)?.booleanOrNull ?: false,
        )
    }

    fun stale(request: Request, nowSec: Double): Boolean =
        request.expires > 0 && nowSec > request.expires + STALE_SEC

    private val WORD = Regex("""[\p{L}\p{N}_]+""")
    private val NUMBERISH = Regex("""[\d\s()+.-]+""")

    private fun words(s: String): List<String> = WORD.findAll(s.lowercase()).map { it.value }.toList()
    private fun digits(s: String): String = s.filter { it.isDigit() }
    private fun looksNumber(s: String) = digits(s).length >= 5 && NUMBERISH.matches(s)

    /** The PC's own rule (jarvis_texts.skipped): every word of the entry, or a number's last 7 digits. */
    fun skipped(name: String, number: String, skip: List<String>): Boolean {
        val have = words(name).toSet()
        return skip.any { entry ->
            if (looksNumber(entry)) {
                val tail = digits(entry).takeLast(7)
                digits(number).endsWith(tail) || (looksNumber(name) && digits(name).endsWith(tail))
            } else {
                val want = words(entry)
                want.isNotEmpty() && want.all { it in have }
            }
        }
    }

    private val FILLER = setOf(
        "a", "an", "the", "my", "our", "your", "his", "her", "their", "this", "that", "these", "those", "any",
        "some", "about", "of", "for", "to", "from", "and", "or", "with", "on", "in", "at", "is", "it",
    )

    /** The PC's own rule (jarvis_texts.mentions): every topic word, a long one also as a word's start. */
    fun mentions(body: String, about: String): Boolean {
        val have = words(body)
        val want = words(about).filter { it !in FILLER }
        return want.isNotEmpty() &&
            want.all { w -> have.any { it == w || (w.length >= 4 && it.startsWith(w)) } }
    }

    /**
     * Is this row part of the answer: new enough, not skipped, from the person asked about, and
     * about the topic searched for?
     */
    fun wanted(row: Row, request: Request): Boolean =
        row.at > request.since &&
            !skipped(row.from, row.number, request.skip) &&
            (request.contact.isBlank() || skipped(row.from, row.number, listOf(request.contact))) &&
            (request.about.isBlank() || mentions(row.body, request.about))

    /**
     * The newest [Request.limit] wanted rows (the oldest ones when [Request.oldest]), oldest
     * first, codes hidden.
     */
    fun pick(rows: List<Row>, request: Request): List<Row> =
        rows.filter { wanted(it, request) }
            .sortedBy { it.at }
            .let { if (request.oldest) it.take(request.limit) else it.takeLast(request.limit) }
            .map { it.copy(body = NotificationRedactor.redact(it.body).take(MAX_BODY)) }

    fun answerBody(
        id: String,
        ok: Boolean,
        why: String,
        rows: List<Row>,
        searched: Boolean = false,
        oldest: Boolean = false,
    ): String =
        buildJsonObject {
            put("id", id)
            if (searched) put("searched", true)
            if (oldest) put("oldest", true)
            put("ok", ok)
            put("why", why)
            putJsonArray("messages") {
                rows.forEach { r ->
                    addJsonObject {
                        put("from", r.from)
                        put("number", r.number)
                        put("body", r.body)
                        put("at", r.at)
                        put("out", r.out)
                    }
                }
            }
        }.toString()

    /** `GET /api/texts`: the skip list and the schedule, never a message. */
    data class State(val skip: List<String>, val paused: Boolean, val schedule: String)

    fun stateOf(obj: JsonObject): State = State(
        skip = (obj["skip"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }
            .orEmpty(),
        paused = (obj["paused"] as? JsonPrimitive)?.booleanOrNull == true,
        schedule = text(obj, "schedule"),
    )

    /** The lines under the switch about what the PC keeps. */
    fun pcLines(state: State): List<String> = buildList {
        if (state.paused) add("You told Atlas to stop reading texts. Say \"you can read my texts again\".")
        add(if (state.schedule.isBlank()) "No schedule." else "Checked ${state.schedule}.")
        if (state.skip.isNotEmpty()) add("Left out: ${state.skip.joinToString(", ")}.")
    }

    private fun text(obj: JsonObject, key: String): String =
        (obj[key] as? JsonPrimitive)?.contentOrNull.orEmpty()
}
