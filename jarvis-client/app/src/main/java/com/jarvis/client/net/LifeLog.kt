package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.put

/**
 * Habits and Mood on Brain (2026-12-10; docs/JARVIS-API.md section 180; the
 * PC's `jarvis_habits.py` and `jarvis_mood.py`). Both already answer in chat
 * with no model ("I did stretching", "log my mood as 4"); this is the same two
 * stores with buttons on them, so a tick made here and one made in chat are the
 * same row. The desktop draws the same two cards (jarvis-desktop/src/
 * life-log.js, brain/life_log.rs).
 *
 * What this will never do, on purpose:
 *  * show a score, streak, percentage or average. The PC keeps rows (one per
 *    habit per day, one mood number per day) and this reads rows back;
 *  * raise an approval card. A tick and a mood number are personal logging,
 *    like ticking a to-do, and neither store is ever learned from;
 *  * choose the day. The PC picks "today" when a tick or a number arrives; the
 *    phone's own clock only decides which row on screen is today's.
 *
 * Routes: `GET/POST /api/habits`, `POST /api/habits/<id>/tick|untick|stop`,
 * `GET/POST /api/mood`.
 */
object LifeLog {
    const val HABITS_PATH = "/api/habits"
    const val MOOD_PATH = "/api/mood"

    const val HABITS_TITLE = "Habits"
    const val HABITS_UNDER =
        "Things you want to do most days. Tick one when you have done it. There is no score or " +
            "streak - just the days you ticked. Stopping a habit keeps every tick."
    const val HABITS_EMPTY = "No habits yet. Type one below, like Stretch for ten minutes."
    const val HABIT_HINT = "A habit, like Stretch for ten minutes"
    const val HABITS_MISSING =
        "Your PC's Atlas does not have habit check-ins yet - update the backend on the PC."

    const val MOOD_TITLE = "Mood"
    const val MOOD_UNDER =
        "One tap a day, 1 to 5 (1 is low, 5 is high), with a few words if you want. A second tap " +
            "the same day replaces the first. Kept on your PC and never learned from."
    const val MOOD_EMPTY = "Nothing logged yet. Tap a number for today."
    const val MOOD_HINT = "A few words (optional)"
    const val MOOD_MISSING =
        "Your PC's Atlas does not have the mood log yet - update the backend on the PC."

    const val HIDDEN = "Words hidden. Tap Show and confirm it is you."

    /** The PC's own limits, until its answer says otherwise. */
    const val MAX_HABITS = 20
    const val MAX_TEXT = 300
    const val MAX_WORDS = 200
    const val MOOD_MIN = 1
    const val MOOD_MAX = 5

    /** How many recent days a habit's row of circles shows. */
    const val DOTS = 14

    private val DAY = Regex("""\d{4}-\d{2}-\d{2}""")

    /** A habit id as the PC makes them: "h" and ten lowercase hex digits. "week" never passes. */
    fun validHabitId(id: String): Boolean =
        id.length == 11 && id[0] == 'h' && id.drop(1).all { it in '0'..'9' || it in 'a'..'f' }

    fun validMood(value: Int): Boolean = value in MOOD_MIN..MOOD_MAX

    data class Habit(
        val id: String,
        val text: String,
        val active: Boolean,
        /** day -> done. A missed day is a blank here, never a mark. */
        val doneDays: Set<String>,
        /** Pause mode (2026-12-12): paused today? [pausedUntil] is the last paused day, "" for no end. */
        val paused: Boolean = false,
        val pausedUntil: String = "",
    )

    /** One pause: [from] to [to] (inclusive); [to] is "" for a pause with no end date. */
    data class PauseRange(val from: String, val to: String) {
        fun covers(day: String): Boolean = from <= day && (to.isEmpty() || day <= to)
    }

    data class HabitsView(val habits: List<Habit>, val maxHabits: Int, val maxText: Int)

    data class MoodRow(val day: String, val value: Int, val words: String)

    data class MoodView(val rows: List<MoodRow>, val min: Int, val max: Int, val maxWords: Int)

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    private fun JsonObject.num(key: String): Double? = (this[key] as? JsonPrimitive)?.doubleOrNull

    private fun JsonObject.flag(key: String): Boolean? = (this[key] as? JsonPrimitive)?.booleanOrNull

    /** A read that failed because this PC has no such feature: a 404 or a 501. */
    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || (error is ApiError.Server && error.code == 501)

    /** `GET /api/habits`, read - or null when it is not the list (no `habits` array). */
    fun parseHabits(body: JsonObject): HabitsView? {
        val raw = body["habits"] as? JsonArray ?: return null
        val habits = raw.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = o.text("id")?.takeIf { validHabitId(it) } ?: return@mapNotNull null
            val done = (o["history"] as? JsonArray).orEmpty().mapNotNull { t ->
                val row = t as? JsonObject ?: return@mapNotNull null
                val day = row.text("day")?.takeIf { DAY.matches(it) } ?: return@mapNotNull null
                if (row.text("status") == "missed") null else day
            }.toSet()
            Habit(
                id = id,
                text = o.text("text").orEmpty(),
                active = o["stopped"].let { it == null || it is kotlinx.serialization.json.JsonNull } &&
                    o.flag("active") != false,
                doneDays = done,
                paused = o.flag("paused") == true,
                pausedUntil = o.text("paused_until")?.takeIf { DAY.matches(it) }.orEmpty(),
            )
        }
        val limits = body["limits"] as? JsonObject
        return HabitsView(
            habits = habits,
            maxHabits = limits?.num("habits")?.toInt() ?: MAX_HABITS,
            maxText = limits?.num("text")?.toInt() ?: MAX_TEXT,
        )
    }

    /** `GET /api/mood`, read - or null when it is not the history (no `history` array). */
    fun parseMood(body: JsonObject): MoodView? {
        val raw = body["history"] as? JsonArray ?: return null
        val limits = body["limits"] as? JsonObject
        val min = limits?.num("min")?.toInt() ?: MOOD_MIN
        val max = limits?.num("max")?.toInt() ?: MOOD_MAX
        val rows = raw.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val day = o.text("day")?.takeIf { DAY.matches(it) } ?: return@mapNotNull null
            val value = o.num("value")?.takeIf { it == Math.floor(it) }?.toInt()
                ?.takeIf { it in min..max } ?: return@mapNotNull null
            MoodRow(day, value, o.text("words").orEmpty())
        }
        return MoodView(rows, min, max, limits?.num("words")?.toInt() ?: MAX_WORDS)
    }

    /** The last [n] days, oldest first, ending on [end] (an ISO day). */
    fun lastDays(end: java.time.LocalDate, n: Int = DOTS): List<String> =
        (n - 1 downTo 0).map { end.minusDays(it.toLong()).toString() }


    /** The ranges the mood grid can show (2026-12-11): the last 7, 30 or 365 days. Same as the desktop. */
    enum class MoodRange(val label: String, val days: Int) { WEEK("Week", 7), MONTH("Month", 30), YEAR("Year", 365) }

    /** What each number means, for the legend and spoken labels. Numbers always show too. */
    val MOOD_WORDS = mapOf(1 to "awful", 2 to "bad", 3 to "okay", 4 to "good", 5 to "great")
    const val MOOD_GRID_EMPTY = "Dotted square: nothing logged that day."

    /** One square of the grid: [value] is null when nothing was logged that day. */
    data class MoodCell(val day: String, val value: Int?)

    /**
     * The grid for one range: one cell per day, oldest first, ending on [end]. Rows only - the
     * owner's own number or blank, nothing worked out from them. [lead] is the number of blank
     * squares before the first day so each column is one week starting on Monday.
     */
    data class MoodGrid(val cells: List<MoodCell>, val lead: Int)

    fun moodGrid(rows: List<MoodRow>, range: MoodRange, end: java.time.LocalDate): MoodGrid {
        val byDay = rows.associate { it.day to it.value }
        val cells = lastDays(end, range.days).map { MoodCell(it, byDay[it]) }
        val lead = java.time.LocalDate.parse(cells.first().day).dayOfWeek.value - 1
        return MoodGrid(cells, lead)
    }

    /** "Today: 4 of 5." - the number the owner chose, never a verdict. */
    fun moodLine(entry: MoodRow?, max: Int = MOOD_MAX): String =
        if (entry == null) MOOD_EMPTY else "Today: ${entry.value} of $max."

    /** Words are the owner's own, so while the private lists are hidden they come back blank. */
    fun hideHabits(v: HabitsView): HabitsView = v.copy(habits = v.habits.map { it.copy(text = "") })

    fun hideMood(v: MoodView): MoodView = v.copy(rows = v.rows.map { it.copy(words = "") })

    fun createBody(text: String): String =
        buildJsonObject { put("text", text.trim()) }.toString()

    const val TICK_BODY = """{"source":"app"}"""
    const val EMPTY_BODY = "{}"
    const val CLEAR_MOOD_BODY = """{"clear":true}"""

    fun moodBody(value: Int, words: String): String = buildJsonObject {
        put("value", value)
        if (words.isNotBlank()) put("words", words.trim())
    }.toString()

    // One literal per route, so tools/check_parity.py can see the phone call each one.
    fun tickPath(id: String): String = "/api/habits/$id/tick"

    fun untickPath(id: String): String = "/api/habits/$id/untick"

    fun stopPath(id: String): String = "/api/habits/$id/stop"

    /** `GET /api/habits/<id>?days=365`: one habit with a year of ticks, for its grid and calendar. A read. */
    fun habitDaysPath(id: String): String = "/api/habits/$id?days=365"

    const val HABIT_GRID_DAYS = 365
    const val HABIT_GRID_EMPTY = "Dotted square: not ticked that day."
    const val HABIT_CALENDAR_MISSING = "Your PC's Atlas could not give this habit's days. Update the backend on the PC."
    val WEEKDAY_LETTERS = listOf("M", "T", "W", "T", "F", "S", "S")

    /**
     * `GET /api/habits/<id>?days=365`, read: day -> "done" | "missed". Null when the answer is not
     * one habit with a `history` list. Rows only - nothing is worked out from them.
     */
    fun parseHabitDays(body: JsonObject): Map<String, String>? {
        val habit = body["habit"] as? JsonObject ?: return null
        val rows = habit["history"] as? JsonArray ?: return null
        return rows.mapNotNull { t ->
            val row = t as? JsonObject ?: return@mapNotNull null
            val day = row.text("day")?.takeIf { DAY.matches(it) } ?: return@mapNotNull null
            day to (if (row.text("status") == "missed") "missed" else "done")
        }.toMap()
    }

    /** The pause ranges on a `GET /api/habits/<id>` answer; empty when there are none. */
    fun parsePauses(body: JsonObject): List<PauseRange> {
        val habit = body["habit"] as? JsonObject ?: return emptyList()
        val rows = habit["pauses"] as? JsonArray ?: return emptyList()
        return rows.mapNotNull { t ->
            val row = t as? JsonObject ?: return@mapNotNull null
            val from = row.text("from")?.takeIf { DAY.matches(it) } ?: return@mapNotNull null
            val to = row.text("to").orEmpty()
            if (to.isNotEmpty() && !DAY.matches(to)) null else PauseRange(from, to)
        }
    }

    private fun stateOf(days: Map<String, String>, day: String, pauses: List<PauseRange>): String =
        days[day] ?: if (pauses.any { it.covers(day) }) "paused" else "none"

    /** The words for a pause, plain. */
    fun pauseWords(h: Habit): String = when {
        !h.paused -> ""
        h.pausedUntil.isNotEmpty() -> "Paused until ${h.pausedUntil}."
        else -> "Paused until you resume it."
    }

    /** The lengths Pause offers; `days` null is "until I resume". */
    data class PauseChoice(val label: String, val days: Int?)

    val PAUSE_CHOICES = listOf(
        PauseChoice("1 week", 7), PauseChoice("2 weeks", 14), PauseChoice("1 month", 30),
        PauseChoice("Until I resume", null),
    )

    fun pausePath(id: String): String = "/api/habits/$id/pause"

    fun resumePath(id: String): String = "/api/habits/$id/resume"

    fun pauseBody(days: Int?): String =
        if (days == null) EMPTY_BODY else buildJsonObject { put("days", days) }.toString()

    /** One square of the year grid: [state] is "done", "missed", "paused" or "none". */
    data class HabitCell(val day: String, val state: String)

    /** One cell per day, oldest first, ending on `end`. [lead] blank squares first so a column is a Monday-first week. */
    data class HabitYear(val cells: List<HabitCell>, val lead: Int, val ticked: Int)

    fun habitYearGrid(
        days: Map<String, String>,
        end: java.time.LocalDate,
        n: Int = HABIT_GRID_DAYS,
        pauses: List<PauseRange> = emptyList(),
    ): HabitYear {
        val cells = lastDays(end, n).map { HabitCell(it, stateOf(days, it, pauses)) }
        val lead = java.time.LocalDate.parse(cells.first().day).dayOfWeek.value - 1
        return HabitYear(cells, lead, cells.count { it.state == "done" })
    }

    /** One day of a month: state is "done", "missed", "paused", "none" or "future" (after today). */
    data class MonthDay(val day: String, val date: Int, val state: String)

    /** [weeks] are Monday-first rows of seven; null is a blank before the 1st or after the last day. */
    data class MonthView(val title: String, val weeks: List<List<MonthDay?>>, val ticked: Int, val count: Int)

    fun monthCalendar(
        days: Map<String, String>,
        month: java.time.YearMonth,
        today: java.time.LocalDate,
        pauses: List<PauseRange> = emptyList(),
    ): MonthView {
        val flat = MutableList<MonthDay?>(month.atDay(1).dayOfWeek.value - 1) { null }
        var ticked = 0
        for (d in 1..month.lengthOfMonth()) {
            val date = month.atDay(d)
            val iso = date.toString()
            var state = stateOf(days, iso, pauses)
            if (date.isAfter(today)) state = "future"
            if (state == "done") ticked += 1
            flat.add(MonthDay(iso, d, state))
        }
        while (flat.size % 7 != 0) flat.add(null)
        val name = month.month.getDisplayName(java.time.format.TextStyle.FULL, java.util.Locale.ENGLISH)
        return MonthView("$name ${month.year}", flat.chunked(7), ticked, month.lengthOfMonth())
    }

    const val TOO_OLD = "Not changed. Your PC's Atlas does not have this yet."
    const val NOT_AVAILABLE = "Not changed. That part of your PC is not available right now."
    const val ALREADY_GONE = "That is not on the list any more."

    /**
     * A write's answer in a sentence: whether it worked and what to show. The
     * PC's own refusal sentence is passed on as sent, never reworded.
     */
    fun said(reply: Goals.Reply, ok: String): Pair<Boolean, String> {
        if (reply.code in 200..299 && reply.body?.flag("ok") != false) return true to ok
        val error = reply.body?.text("error")
        return false to when {
            reply.code == 404 && error == "no such habit" -> ALREADY_GONE
            reply.code == 404 || reply.code == 501 -> TOO_OLD
            reply.code == 503 -> NOT_AVAILABLE
            reply.code == 400 || reply.code == 409 -> error ?: "Not changed. Your PC said no, without a reason."
            else -> "Not changed. Your PC answered ${reply.code}." + (error?.let { " $it" } ?: "")
        }
    }
}
