package com.jarvis.client.net

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.longOrNull

/**
 * "Coming up" - the ONE read both apps show (2026-11-30, PR-S2; the owner's
 * 2026-11-29 21:45 PT ruling): `GET /api/schedule/upcoming`.
 *
 * The PC already decides which jobs are today, tomorrow, this week and
 * overdue (`backend/jarvis_schedule_upcoming.py`). This phone does NOT repeat
 * that arithmetic: it reads the PC's four groups and draws them, so the two
 * apps cannot disagree about what "today" means. The read is one small JSON
 * document, cached here by [com.jarvis.client.data.UpcomingCache] so the list
 * still opens when the PC is out of reach - and then it says, in the owner's
 * own words, when it last saw the PC.
 *
 * A local nudge ([com.jarvis.client.service.UpcomingNudge]) is a WorkManager
 * PERIODIC job: work that Android may run late by a minute or two, never an
 * exact alarm. (The ringing itself is separate and exact since 2026-12-24:
 * [com.jarvis.client.service.PhoneAlarms].) [NUDGE_LEEWAY] is the sentence the
 * screen shows about the nudge.
 *
 * Pure Kotlin, no Android types, so `UpcomingTest` runs it on a plain JVM -
 * the same rule [Schedule] follows.
 */
object Upcoming {
    const val PATH = "/api/schedule/upcoming"

    /** The section's own words: the same title the PC's list has. */
    const val TITLE = "Coming up"

    const val UNDER =
        "What is coming, grouped by the PC: today, tomorrow, the rest of the " +
            "week, and anything already overdue. The PC decides the groups."

    /** The sentence shown when the list comes from the phone's own cache. */
    fun cachedSentence(savedAtMillis: Long): String =
        "Showing what I last saw at " + clock(savedAtMillis) + "."

    /** Why the phone's own nudge may be a little late (plain words). */
    const val NUDGE_LEEWAY =
        "The phone can nudge you about what is coming, but Android may run that " +
            "nudge a minute or two late - it is a quiet reminder, never an exact " +
            "alarm. Your alarms and reminders themselves ring on time, separately."

    /** One row: the fields both apps draw, nothing else. */
    data class Row(
        val id: String,
        val kind: String,
        val text: String,
        val state: String,
        val dueIso: String,
        val repeats: Boolean,
        val source: String,
        val whenWords: String,
        val overdue: Boolean,
        val next: List<String> = emptyList(),
        /** When it is due, in seconds since 1970, as the PC sent it (0 when absent). */
        val dueTs: Double = 0.0,
    )

    /** The whole read: the four groups the PC decided. */
    data class Doc(
        val now: Double,
        val generatedAt: String,
        val tz: String,
        val today: List<Row>,
        val tomorrow: List<Row>,
        val thisWeek: List<Row>,
        val overdue: List<Row>,
        val truncated: Boolean,
    ) {
        val empty: Boolean
            get() = today.isEmpty() && tomorrow.isEmpty() &&
                thisWeek.isEmpty() && overdue.isEmpty()

        /** Every row, overdue first, the way the PC ordered them. */
        val all: List<Row>
            get() = overdue + today + tomorrow + thisWeek
    }

    /** The four groups, with the PC's own headings and the rows beneath. */
    fun groups(doc: Doc): List<Pair<String, List<Row>>> = listOf(
        "Overdue" to doc.overdue,
        "Today" to doc.today,
        "Tomorrow" to doc.tomorrow,
        "This week" to doc.thisWeek,
    ).filter { it.second.isNotEmpty() }

    /** One nudge per occurrence: a repeating job's next time is a new key. */
    fun nudgeKey(row: Row): String = "${row.id}@${row.dueIso}"

    /** When a row is due, in milliseconds: the PC's timestamp when it sent
     * one, else its local time read on this phone. Null when neither reads. */
    fun dueMillis(row: Row): Long? {
        if (row.dueTs > 0.0) return (row.dueTs * 1000).toLong()
        return try {
            val fmt = java.text.SimpleDateFormat("yyyy-MM-dd HH:mm:ss", java.util.Locale.US)
            fmt.parse(row.dueIso.replace('T', ' ').take(19))?.time
        } catch (e: Exception) {
            null
        }
    }

    /**
     * The rows worth a nudge right now: still ahead, due within [leadMillis],
     * and not nudged before. A time that has already passed is never nudged
     * from the cache - the cache can be a day old, and the job may have gone
     * off, been snoozed or been ticked since it was read.
     */
    fun nudgeRows(doc: Doc, nowMillis: Long, leadMillis: Long, already: Set<String>): List<Row> =
        doc.all.filter { row ->
            val due = dueMillis(row)
            !row.overdue && due != null && due > nowMillis && due <= nowMillis + leadMillis &&
                nudgeKey(row) !in already
        }

    private val JSON = Json { ignoreUnknownKeys = true }

    private fun row(o: JsonObject): Row? {
        val id = o["id"]?.jsonPrimitive?.contentOrNull ?: return null
        return Row(
            id = id,
            kind = o["kind"]?.jsonPrimitive?.contentOrNull ?: "",
            text = o["text"]?.jsonPrimitive?.contentOrNull ?: "",
            state = o["state"]?.jsonPrimitive?.contentOrNull ?: "",
            dueIso = o["due_iso"]?.jsonPrimitive?.contentOrNull ?: "",
            repeats = o["repeats"]?.jsonPrimitive?.booleanOrNull ?: false,
            source = o["source"]?.jsonPrimitive?.contentOrNull ?: "",
            whenWords = o["when"]?.jsonPrimitive?.contentOrNull ?: "",
            overdue = o["overdue"]?.jsonPrimitive?.booleanOrNull ?: false,
            next = (o["next"] as? JsonArray)
                ?.mapNotNull { it.jsonPrimitive.contentOrNull } ?: emptyList(),
            dueTs = o["due_ts"]?.jsonPrimitive?.doubleOrNull ?: 0.0,
        )
    }

    private fun rows(o: JsonObject, key: String): List<Row> =
        (o[key] as? JsonArray)?.mapNotNull { (it as? JsonObject)?.let(::row) }
            ?: emptyList()

    /** Parse the PC's document. A shape the PC never sends is refused (`null`),
     * so a broken answer can never be drawn as an empty list. */
    fun parse(body: JsonObject): Doc? {
        if (body["available"]?.jsonPrimitive?.booleanOrNull != true) return null
        return Doc(
            now = body["now"]?.jsonPrimitive?.doubleOrNull ?: 0.0,
            generatedAt = body["generated_at"]?.jsonPrimitive?.contentOrNull ?: "",
            tz = body["tz"]?.jsonPrimitive?.contentOrNull ?: "",
            today = rows(body, "today"),
            tomorrow = rows(body, "tomorrow"),
            thisWeek = rows(body, "this_week"),
            overdue = rows(body, "overdue"),
            truncated = body["truncated"]?.jsonPrimitive?.booleanOrNull ?: false,
        )
    }

    /** The cache is the SAME document plus the moment it was read, so a
     * cached list cannot say "today" from the phone's own wrong clock: the
     * PC's groups are drawn exactly as it sent them. */
    fun toCache(doc: Doc, savedAtMillis: Long): String {
        val groups = StringBuilder()
        fun put(key: String, list: List<Row>) {
            groups.append("\"$key\":[")
            list.forEachIndexed { i, r ->
                if (i > 0) groups.append(',')
                groups.append("{\"id\":${json(r.id)},\"kind\":${json(r.kind)},")
                groups.append("\"text\":${json(r.text)},\"state\":${json(r.state)},")
                groups.append("\"due_iso\":${json(r.dueIso)},\"repeats\":${r.repeats},")
                groups.append("\"source\":${json(r.source)},\"when\":${json(r.whenWords)},")
                groups.append("\"due_ts\":${r.dueTs},")
                groups.append("\"overdue\":${r.overdue},\"next\":[")
                r.next.forEachIndexed { j, n -> if (j > 0) groups.append(','); groups.append(json(n)) }
                groups.append("]}")
            }
            groups.append("]")
        }
        put("today", doc.today)
        groups.append(',')
        put("tomorrow", doc.tomorrow)
        groups.append(',')
        put("this_week", doc.thisWeek)
        groups.append(',')
        put("overdue", doc.overdue)
        return "{\"saved_at\":$savedAtMillis,\"doc\":{\"available\":true," +
            "\"now\":${doc.now},\"generated_at\":${json(doc.generatedAt)}," +
            "\"tz\":${json(doc.tz)},\"truncated\":${doc.truncated}," +
            groups + "}}"
    }

    /** Read a cache written by [toCache]. `null` for a cache this build cannot
     * read - the caller then says the PC is out of reach rather than crashing. */
    fun fromCache(text: String): Pair<Long, Doc>? {
        return try {
            val root = JSON.parseToJsonElement(text) as? JsonObject ?: return null
            val saved = root["saved_at"]?.jsonPrimitive?.longOrNull ?: return null
            val doc = (root["doc"] as? JsonObject)?.let(::parse) ?: return null
            saved to doc
        } catch (e: Exception) {
            null
        }
    }

    private fun json(s: String): String = buildString {
        append('"')
        for (c in s) when {
            c == '"' -> append("\\\"")
            c == '\\' -> append("\\\\")
            c == '\n' -> append("\\n")
            c == '\r' -> append("\\r")
            c == '\t' -> append("\\t")
            c < ' ' -> append("\\u%04x".format(c.code))
            else -> append(c)
        }
        append('"')
    }

    private fun clock(millis: Long): String {
        val d = java.util.Date(millis)
        return String.format(java.util.Locale.US, "%02d:%02d",
            d.hours, d.minutes)
    }
}
