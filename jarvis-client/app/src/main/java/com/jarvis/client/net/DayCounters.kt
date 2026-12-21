package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.put

/**
 * Day counters (2026-12-12, backend `jarvis_day_counters.py`; docs/JARVIS-API.md
 * "Day counters"). The owner: "can atlas keep track of days with a day counter?"
 *
 * Two kinds: "days since" counts up from a day ("No soda: 12 days") and "days
 * until" counts down to one ("Trip: 30 days to go"). The PC keeps them and its
 * own date decides today; this phone only:
 *  - draws the Day counters card on Brain, beside Habits;
 *  - shows a `counters` milestone event as one quiet notification.
 *
 * No score and no streak word: a counter says a number of days. No approval card.
 * Pure - no Android - so [com.jarvis.client.DayCountersTest] can hold the words.
 */
object DayCounters {
    const val PATH = "/api/counters"
    const val EDIT_PATH = "/api/counters/edit"
    const val RESET_PATH = "/api/counters/reset"
    const val REMOVE_PATH = "/api/counters/remove"
    const val EVENT = "counters"

    const val TITLE = "Day counters"
    const val UNDER =
        "Count the days since something, or the days until something. Say \"start a day " +
            "counter for no soda\" in chat, or add one here."
    const val MISSING = "Your PC's Atlas does not have day counters yet - update the backend on the PC."
    const val EMPTY = "No day counters yet."
    const val LOCK_SCREEN = "Atlas: a day counter reached a milestone."
    const val NOTIFICATION_TITLE = "Day counter"
    const val HIDDEN_NAME = "A counter"
    const val REMOVE_ASK = "Remove this day counter? Its count cannot be brought back."

    /** The two kinds, in the PC's own ids. */
    data class Mode(val id: String, val label: String)

    val MODES = listOf(Mode("since", "Days since"), Mode("until", "Days until"))

    data class Counter(
        val id: String,
        val name: String,
        val mode: String,
        val date: String,
        val days: Int,
        val said: String,
        val milestones: Boolean,
        val runs: List<Int>,
    )

    data class View(val counters: List<Counter>, val fileUnreadable: Boolean, val max: Int)

    /** One milestone event. */
    data class Milestone(val id: String, val text: String, val days: Int)

    private val ID = Regex("d[0-9]{1,9}")
    private val DAY = Regex("[0-9]{4}-[0-9]{2}-[0-9]{2}")

    fun validId(id: String?): Boolean = id != null && ID.matches(id)

    /** A YYYY-MM-DD day, or null. */
    fun cleanDay(s: String?): String? = s?.trim()?.takeIf { DAY.matches(it) }

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.int(key: String): Int? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.intOrNull

    private fun JsonObject.flag(key: String): Boolean? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull

    fun counterOf(obj: JsonObject?): Counter? {
        obj ?: return null
        val id = obj.text("id")?.takeIf { validId(it) } ?: return null
        val mode = obj.text("mode")?.takeIf { m -> MODES.any { it.id == m } } ?: return null
        return Counter(
            id = id,
            name = obj.text("name") ?: return null,
            mode = mode,
            date = obj.text("date") ?: "",
            days = obj.int("days") ?: 0,
            said = obj.text("said") ?: "",
            milestones = obj.flag("milestones") != false,
            runs = (obj["runs"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.intOrNull } ?: emptyList(),
        )
    }

    /** `GET /api/counters`, read; null when the answer is not this shape. */
    fun read(answer: JsonObject?): View? {
        answer ?: return null
        val list = answer["counters"] as? JsonArray ?: return null
        val limits = answer["limits"] as? JsonObject
        return View(
            counters = list.mapNotNull { counterOf(it as? JsonObject) },
            fileUnreadable = answer.flag("file_unreadable") == true,
            max = limits?.int("counters") ?: 50,
        )
    }

    /** The big number and the words under it, for one counter. */
    fun headline(c: Counter): Pair<String, String> {
        val n = c.days
        fun days(k: Int) = if (k == 1) "1 day" else "$k days"
        return when {
            c.mode == "since" && n >= 0 -> days(n) to "since ${c.date}"
            c.mode == "since" -> "starts in ${days(-n)}" to "on ${c.date}"
            n > 0 -> "${days(n)} to go" to "until ${c.date}"
            n == 0 -> "today" to c.date
            else -> "${days(-n)} ago" to c.date
        }
    }

    /** The name to draw: blanked while the phone hides private things. */
    fun nameOf(c: Counter, hidden: Boolean): String = if (hidden) HIDDEN_NAME else c.name

    /** The runs a count-up counter has had before, in plain words, or null. */
    fun runsWords(c: Counter): String? {
        if (c.mode != "since" || c.runs.isEmpty()) return null
        val last = c.runs.takeLast(3).reversed().joinToString(", ") { if (it == 1) "1 day" else "$it days" }
        return "Earlier runs: $last"
    }

    fun milestoneFrom(data: JsonElement?): Milestone? {
        val obj = data as? JsonObject ?: return null
        if (obj.text("state") != "milestone") return null
        val id = obj.text("id")?.takeIf { validId(it) } ?: return null
        val text = obj.text("text") ?: return null
        return Milestone(id, text.take(200), obj.int("days") ?: 0)
    }

    /** Title and body for a milestone; [locked] keeps the counter's own name off. */
    fun notification(m: Milestone, locked: Boolean): Pair<String, String> =
        NOTIFICATION_TITLE to (if (locked) LOCK_SCREEN else m.text)

    fun createBody(name: String, mode: String, date: String?, milestones: Boolean): String =
        buildJsonObject {
            put("name", name.trim())
            put("mode", mode)
            cleanDay(date)?.let { put("date", it) }
            put("milestones", milestones)
        }.toString()

    fun idBody(id: String, date: String? = null): String =
        buildJsonObject {
            put("id", id)
            cleanDay(date)?.let { put("date", it) }
        }.toString()

    fun milestonesBody(id: String, on: Boolean): String =
        buildJsonObject {
            put("id", id)
            put("milestones", on)
        }.toString()

    /** The PC's own sentence, else its error, else [fallback]. */
    fun said(body: JsonObject?, fallback: String): String =
        body?.text("said") ?: body?.text("error") ?: fallback
}
