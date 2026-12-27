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
        /**
         * On a repeating row that went off: which of the PC's groups its NEXT
         * time falls in ("today", "tomorrow", "this_week"), "" when the PC did
         * not say (2026-12-27).
         */
        val nextGroup: String = "",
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

    /** The heading over jobs in none of the PC's groups: later than a week, paused, or with no time. */
    const val REST = "Everything else"

    /** Said when the PC's 40-row limit left jobs without a day. */
    const val TRUNCATED = "There are more than 40, so some are under $REST without their day."

    /** The copy kept on this phone was of an empty list. */
    const val CACHED_EMPTY = "Nothing was coming up in the next seven days then."

    /** One heading of the one list, and the jobs under it. "" draws no heading. */
    data class JobGroup(val heading: String, val jobs: List<Schedule.Job>)

    /**
     * The one "Coming up" list (2026-12-27): every job of `GET /api/schedule`
     * exactly once, under the day the PC put it on. Only the headings come from
     * [doc]; without one the jobs are listed with no heading. A job in
     * [wentOff] is in the PC's overdue group because it went off, which "Just
     * went off" already shows, so its row here goes by its next time.
     */
    fun grouped(jobs: List<Schedule.Job>, wentOff: List<Schedule.Job>, doc: Doc?): List<JobGroup> {
        if (jobs.isEmpty()) return emptyList()
        if (doc == null) return listOf(JobGroup("", jobs))
        val fired = wentOff.map { it.id }.toSet()
        val headings = mapOf("today" to "Today", "tomorrow" to "Tomorrow", "this_week" to "This week")
        val headingOf = mutableMapOf<String, String>()
        for ((heading, rows) in groups(doc)) {
            for (row in rows) {
                if (row.overdue && (row.id in fired || row.nextGroup.isNotEmpty())) {
                    headings[row.nextGroup]?.let { headingOf[row.id] = it }
                } else {
                    headingOf[row.id] = heading
                }
            }
        }
        val byHeading = jobs.groupBy { job ->
            // A paused job whose time has passed is waiting, not overdue.
            headingOf[job.id]?.takeUnless { it == "Overdue" && job.state == "paused" } ?: REST
        }
        if (byHeading.keys == setOf(REST)) return listOf(JobGroup("", jobs))
        return (listOf("Overdue") + headings.values + REST).mapNotNull { heading ->
            byHeading[heading]?.let { JobGroup(heading, it) }
        }
    }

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
            nextGroup = o["next_group"]?.jsonPrimitive?.contentOrNull ?: "",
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
                groups.append("\"next_group\":${json(r.nextGroup)},")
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
