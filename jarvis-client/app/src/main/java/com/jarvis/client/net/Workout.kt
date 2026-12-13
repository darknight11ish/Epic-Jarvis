package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.put

/**
 * The workout coach on Brain (2026-12-12; docs/JARVIS-API.md section 243; the
 * PC's `jarvis_workout.py`). Step 1 of the seven the owner asked for: the style
 * profile - the owner's own description of how they train, plus the settings
 * the coach's code reads. Chat answers the same sentences with no model ("my
 * workout style is ...", "rest 90 seconds between sets"), so a change made here
 * and one made in chat land on the SAME row. The desktop draws the same card
 * (jarvis-desktop/src/workout.js, brain/workout.rs).
 *
 * What this will never do, on purpose:
 *  * offer a built-in plan. The owner's own words are the plan, and nothing
 *    reads them to change a number;
 *  * push harder. A setting can only slow the coach down, and Off stops
 *    next-session ideas completely;
 *  * raise an approval card. Writing down your own training style is personal
 *    logging, like ticking a to-do, and the store is never learned from.
 *
 * Step 2 (section 244): the log. One entry is whatever the owner did - a
 * lift, bag rounds, a run, a note - with only the numbers they gave. Chat takes
 * the same entries by voice or text ("log 3 sets of 8 squats at 185"). Notes
 * are blanked while the private lists are hidden ([hideLog]).
 *
 * Routes: `GET/POST /api/workout/profile`, `GET /api/workout/log?days=N`,
 * `POST /api/workout/log`.
 */
object Workout {
    const val PROFILE_PATH = "/api/workout/profile"

    const val TITLE = "Workout coach"
    const val UNDER =
        "Your own way of training, in your words. Atlas keeps it on your PC, never learns from it, " +
            "and the coach's suggestions follow it. There is no built-in plan: whatever you do is the plan."
    const val MISSING =
        "Your PC's Atlas does not have the workout coach yet - update the backend on the PC."
    const val WORDS_HINT = "How you train, in your own words"
    const val AVOID_HINT = "Anything to stay away from (optional)"
    const val SAFETY =
        "Atlas is not a doctor or a trainer. If something hurts, stop, and check with a doctor or physio."
    const val CHAT_TIP =
        "You can also say \"my workout style is ...\" or \"rest 90 seconds between sets\" in chat."
    const val HIDDEN = "Words hidden. Tap Show and confirm it is you."

    /** The PC's own limits and starting values, until its answer says otherwise. */
    const val MAX_WORDS = 1500
    const val MAX_AVOID = 300
    const val REST_MIN = 15
    const val REST_MAX = 600
    const val DEFAULT_REST = 90
    val UNITS = listOf("lb", "kg")
    val PROGRESS = listOf("weight", "reps", "feel", "off")
    const val DEFAULT_UNITS = "lb"
    const val DEFAULT_PROGRESS = "feel"

    /** The rest choices the screen offers, inside the PC's limits. */
    val REST_CHOICES = listOf(30, 45, 60, 90, 120, 150, 180, 240, 300)

    /** How each way of moving forward reads on a button. */
    val PROGRESS_LABELS = mapOf("weight" to "Add weight", "reps" to "Add reps", "feel" to "By feel", "off" to "Off")

    /** What each way means - the PC's own words win when it sends them. */
    val PROGRESS_WORDS = mapOf(
        "weight" to "Add a little weight when the last session went well.",
        "reps" to "Add a rep when the last session went well.",
        "feel" to "Keep it the same unless you say it felt easy.",
        "off" to "No next-session ideas.",
    )

    data class Profile(
        val words: String,
        val units: String,
        /** 0 to 7, or null when not set. */
        val daysPerWeek: Int?,
        val restSeconds: Int,
        val progress: String,
        val avoid: String,
        /** False while nothing is saved yet: the values are the starting ones. */
        val set: Boolean,
    )

    data class Limits(
        val words: Int,
        val avoid: Int,
        val restMin: Int,
        val restMax: Int,
        val units: List<String>,
        val progress: List<String>,
    )

    data class View(val profile: Profile, val limits: Limits, val choices: Map<String, String>)

    val BLANK = Profile("", DEFAULT_UNITS, null, DEFAULT_REST, DEFAULT_PROGRESS, "", false)

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    private fun JsonObject.whole(key: String): Int? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull
            ?.takeIf { it == Math.floor(it) && !it.isInfinite() }?.toInt()

    private fun JsonObject.flag(key: String): Boolean? = (this[key] as? JsonPrimitive)?.booleanOrNull

    private fun JsonObject.strings(key: String): List<String>? =
        (this[key] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.contentOrNull }
            ?.takeIf { it.isNotEmpty() }

    /** A read that failed because this PC has no coach: a 404 or a 501. */
    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || (error is ApiError.Server && error.code == 501)

    /** `GET /api/workout/profile`, read - or null when it is not the profile (no `profile` object). */
    fun parse(body: JsonObject): View? {
        val p = body["profile"] as? JsonObject ?: return null
        val l = body["limits"] as? JsonObject
        val limits = Limits(
            words = l?.whole("words") ?: MAX_WORDS,
            avoid = l?.whole("avoid") ?: MAX_AVOID,
            restMin = l?.whole("rest_min") ?: REST_MIN,
            restMax = l?.whole("rest_max") ?: REST_MAX,
            units = l?.strings("units") ?: UNITS,
            progress = l?.strings("progress") ?: PROGRESS,
        )
        val choices = PROGRESS_WORDS.toMutableMap()
        (body["choices"] as? JsonObject)?.forEach { (k, v) ->
            (v as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.takeIf { it.isNotEmpty() }?.let { choices[k] = it }
        }
        val days = if (p["days_per_week"] == null || p["days_per_week"] is JsonNull) null
        else p.whole("days_per_week")?.takeIf { it in 0..7 }
        val profile = Profile(
            words = p.text("words").orEmpty(),
            units = p.text("units")?.takeIf { it in limits.units } ?: DEFAULT_UNITS,
            daysPerWeek = days,
            restSeconds = p.whole("rest_seconds") ?: DEFAULT_REST,
            progress = p.text("progress")?.takeIf { it in limits.progress } ?: DEFAULT_PROGRESS,
            avoid = p.text("avoid").orEmpty(),
            set = p.flag("set") == true,
        )
        return View(profile, limits, choices)
    }

    /** Words are the owner's own, so while the private lists are hidden they come back blank. */
    fun hide(v: View): View = v.copy(profile = v.profile.copy(words = "", avoid = ""))

    /** 90 -> "1 minute 30 seconds", the PC's own wording. */
    fun restWords(seconds: Int): String {
        val s = seconds.coerceAtLeast(0)
        val m = s / 60
        val r = s % 60
        val parts = mutableListOf<String>()
        if (m > 0) parts += "$m minute" + if (m == 1) "" else "s"
        if (r > 0) parts += "$r second" + if (r == 1) "" else "s"
        return if (parts.isEmpty()) "0 seconds" else parts.joinToString(" ")
    }

    /** One line under the title: whether a style is saved yet. */
    fun summary(p: Profile): String {
        if (!p.set) return "No style saved yet. Describe how you train below, then tap Save."
        val days = p.daysPerWeek?.let { "$it days a week, " }.orEmpty()
        val how = (PROGRESS_LABELS[p.progress] ?: p.progress).lowercase()
        return "Saved: $days${restWords(p.restSeconds)} rest, weights in ${p.units}, moving forward $how."
    }

    private fun tidy(s: String): String = s.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")

    /**
     * The body that saves only what changed between [now] and [edit], checked
     * against [limits]. Left: the JSON to send (null when nothing changed).
     * Right: a sentence to show when a value is out of range. While [hidden],
     * the word fields are never sent, so a blanked field cannot wipe the real
     * one.
     */
    fun changedBody(now: Profile, edit: Profile, limits: Limits, hidden: Boolean): Pair<String?, String?> {
        val words = tidy(edit.words)
        val avoid = tidy(edit.avoid)
        if (!hidden && words.length > limits.words) return null to "Your style is longer than ${limits.words} characters."
        if (!hidden && avoid.length > limits.avoid) return null to "The things to avoid are longer than ${limits.avoid} characters."
        if (edit.units !in limits.units) return null to "Units are lb or kg."
        if (edit.daysPerWeek != null && edit.daysPerWeek !in 0..7) return null to "Days a week is a whole number from 0 to 7."
        if (edit.restSeconds !in limits.restMin..limits.restMax) {
            return null to "Rest is a whole number of seconds from ${limits.restMin} to ${limits.restMax}."
        }
        if (edit.progress !in limits.progress) return null to "Pick how to move forward."
        var any = false
        val body = buildJsonObject {
            if (!hidden && words != now.words) { put("words", words); any = true }
            if (!hidden && avoid != now.avoid) { put("avoid", avoid); any = true }
            if (edit.units != now.units) { put("units", edit.units); any = true }
            if (edit.daysPerWeek != now.daysPerWeek) {
                if (edit.daysPerWeek == null) put("days_per_week", JsonNull) else put("days_per_week", edit.daysPerWeek)
                any = true
            }
            if (edit.restSeconds != now.restSeconds) { put("rest_seconds", edit.restSeconds); any = true }
            if (edit.progress != now.progress) { put("progress", edit.progress); any = true }
        }
        return (if (any) body.toString() else null) to null
    }

    const val CLEAR_BODY = """{"clear":true}"""
    const val TOO_OLD = "Not changed. Your PC's Atlas does not have the workout coach yet."
    const val NOT_AVAILABLE = "Not changed. That part of your PC is not available right now."

    /**
     * A write's answer in a sentence: whether it worked and what to show. The
     * PC's own refusal sentence is passed on as sent, never reworded.
     */
    fun said(reply: Goals.Reply, ok: String): Pair<Boolean, String> {
        if (reply.code in 200..299 && reply.body?.flag("ok") != false) return true to ok
        val error = reply.body?.text("error")
        return false to when {
            reply.code == 400 -> error ?: "Not changed. Your PC said no, without a reason."
            reply.code == 404 || reply.code == 501 -> TOO_OLD
            reply.code == 503 -> NOT_AVAILABLE
            else -> "Not changed. Your PC answered ${reply.code}." + (error?.let { " $it" } ?: "")
        }
    }

    // ------------------------------------------------------------ the log ----

    const val LOG_PATH = "/api/workout/log"
    const val LOG_DAYS_SHOWN = 7
    fun logPath(days: Int = LOG_DAYS_SHOWN): String = "$LOG_PATH?days=${days.coerceIn(1, 366)}"

    const val LOG_TITLE = "Log a workout"
    const val LOG_HINT = "What you did (bench press, bag rounds, a run...)"
    const val LOG_NOTE_HINT = "A note for yourself (optional)"
    const val LOG_EMPTY =
        "Nothing logged in the last week. Use the form above, or say \"log 5 rounds on the bag\" in chat."
    const val LOG_CHAT_TIP =
        "Mid-workout, just say it: \"log 3 sets of 8 squats at 185\", \"I did 20 push ups\"."

    val FEELS = listOf("easy", "ok", "hard")
    val FEEL_LABELS = mapOf("easy" to "Easy", "ok" to "OK", "hard" to "Hard")

    data class LogLimits(
        val exercise: Int = 80,
        val note: Int = 300,
        val sets: Int = 50,
        val reps: Int = 1000,
        val weight: Double = 2000.0,
        val minutes: Double = 600.0,
        val rounds: Int = 100,
        val feels: List<String> = FEELS,
    )

    data class Entry(
        val id: Long,
        val day: String,
        val exercise: String,
        val sets: Int?,
        val reps: Int?,
        val weight: Double?,
        val unit: String?,
        val minutes: Double?,
        val rounds: Int?,
        val feel: String?,
        val note: String,
        /** The PC's own one-line summary ("Bench press: 3 sets of 8 at 135 lb."). */
        val summary: String,
    )

    data class Log(val today: String, val units: String, val limits: LogLimits, val entries: List<Entry>)

    private fun JsonObject.number(key: String): Double? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull?.takeIf { !it.isNaN() && !it.isInfinite() }

    /** `GET /api/workout/log`, read - or null when it is not the log (no `entries` list). */
    fun parseLog(body: JsonObject): Log? {
        val rows = body["entries"] as? JsonArray ?: return null
        val l = body["limits"] as? JsonObject
        val d = LogLimits()
        val limits = LogLimits(
            exercise = l?.whole("exercise")?.takeIf { it > 0 } ?: d.exercise,
            note = l?.whole("note")?.takeIf { it > 0 } ?: d.note,
            sets = l?.whole("sets")?.takeIf { it > 0 } ?: d.sets,
            reps = l?.whole("reps")?.takeIf { it > 0 } ?: d.reps,
            weight = l?.number("weight")?.takeIf { it > 0 } ?: d.weight,
            minutes = l?.number("minutes")?.takeIf { it > 0 } ?: d.minutes,
            rounds = l?.whole("rounds")?.takeIf { it > 0 } ?: d.rounds,
            feels = l?.strings("feels") ?: d.feels,
        )
        val entries = rows.mapNotNull { row ->
            val o = row as? JsonObject ?: return@mapNotNull null
            val id = o.number("id")?.takeIf { it == Math.floor(it) && it >= 1 }?.toLong() ?: return@mapNotNull null
            val day = o.text("day") ?: return@mapNotNull null
            val exercise = o.text("exercise").orEmpty()
            Entry(
                id = id, day = day, exercise = exercise,
                sets = o.whole("sets"), reps = o.whole("reps"), weight = o.number("weight"),
                unit = o.text("unit"), minutes = o.number("minutes"), rounds = o.whole("rounds"),
                feel = o.text("feel"), note = o.text("note").orEmpty(),
                summary = o.text("summary")?.takeIf { it.isNotEmpty() } ?: exercise.ifEmpty { "Workout" },
            )
        }
        return Log(body.text("today").orEmpty(), body.text("units") ?: DEFAULT_UNITS, limits, entries)
    }

    /** Notes are the owner's own words, so while the private lists are hidden they come back blank. */
    fun hideLog(log: Log): Log = log.copy(entries = log.entries.map { it.copy(note = "") })

    /** The entries grouped by day, newest day first. */
    fun byDay(entries: List<Entry>): List<Pair<String, List<Entry>>> =
        entries.groupBy { it.day }.toList().sortedByDescending { it.first }

    /** "2026-12-12" -> "Today", "Yesterday", or the date as the PC wrote it. */
    fun dayLabel(day: String, today: String): String {
        if (day == today) return "Today"
        val d = runCatching { java.time.LocalDate.parse(day) }.getOrNull()
        val t = runCatching { java.time.LocalDate.parse(today) }.getOrNull()
        if (d != null && t != null) {
            if (d.plusDays(1) == t) return "Yesterday"
            return d.format(java.time.format.DateTimeFormatter.ofPattern("EEE MMM d", java.util.Locale.US))
        }
        return day
    }

    /** The log form as typed: every box is text, so an empty one is "". */
    data class EntryForm(
        val exercise: String = "",
        val sets: String = "",
        val reps: String = "",
        val weight: String = "",
        val minutes: String = "",
        val rounds: String = "",
        val feel: String = "",
        val note: String = "",
    )

    /**
     * The body that logs [form], checked against [limits]. Left: the JSON to
     * send. Right: a sentence when something is out of range. Empty boxes are
     * left out, and only a name or a note is needed - the PC's own rule. While
     * [hidden], the note is never sent.
     */
    fun entryBody(form: EntryForm, limits: LogLimits, hidden: Boolean): Pair<String?, String?> {
        val exercise = tidy(form.exercise)
        val note = if (hidden) "" else tidy(form.note)
        if (exercise.isEmpty() && note.isEmpty()) return null to "Say what you did first."
        if (exercise.length > limits.exercise) return null to "The name is longer than ${limits.exercise} characters."
        if (note.length > limits.note) return null to "The note is longer than ${limits.note} characters."
        val wholes = mutableMapOf<String, Int>()
        for ((key, what, high) in listOf(
            Triple("sets", "Sets", limits.sets), Triple("reps", "Reps", limits.reps),
            Triple("rounds", "Rounds", limits.rounds),
        )) {
            val raw = when (key) { "sets" -> form.sets; "reps" -> form.reps; else -> form.rounds }.trim()
            if (raw.isEmpty()) continue
            val n = raw.toIntOrNull()
            if (n == null || n !in 1..high) return null to "$what is a whole number from 1 to $high."
            wholes[key] = n
        }
        val amounts = mutableMapOf<String, Double>()
        for ((key, what, high) in listOf(
            Triple("weight", "Weight", limits.weight), Triple("minutes", "Minutes", limits.minutes),
        )) {
            val raw = (if (key == "weight") form.weight else form.minutes).trim()
            if (raw.isEmpty()) continue
            val n = raw.toDoubleOrNull()
            if (n == null || n.isNaN() || n <= 0.0 || n > high) {
                return null to "$what is a number above 0 and up to ${plain(high)}."
            }
            amounts[key] = n
        }
        if (form.feel.isNotEmpty() && form.feel !in limits.feels) return null to "Pick easy, OK or hard."
        val body = buildJsonObject {
            if (exercise.isNotEmpty()) put("exercise", exercise)
            wholes.forEach { (k, v) -> put(k, v) }
            amounts.forEach { (k, v) -> put(k, v) }
            if (form.feel.isNotEmpty()) put("feel", form.feel)
            if (note.isNotEmpty()) put("note", note)
        }
        return body.toString() to null
    }

    private fun plain(x: Double): String = if (x == Math.floor(x)) x.toLong().toString() else x.toString()

    fun deleteBody(id: Long): String = buildJsonObject { put("delete", id) }.toString()

    /** A log write's answer: the PC's own sentence when it sends one ("Logged. Bag: 5 rounds."). */
    fun logSaid(reply: Goals.Reply, ok: String): Pair<Boolean, String> {
        val (worked, line) = said(reply, ok)
        if (!worked) return false to line
        return true to (reply.body?.text("said")?.takeIf { it.isNotEmpty() } ?: ok)
    }

    // ------------------------------------------------------- progress ----
    // Step 3 (section 245): history and bests per exercise, read from the log
    // only. A best is a number the owner logged; nothing is estimated, scored
    // or compared with anyone, and a quiet week is never called a failure.

    const val PROGRESS_PATH = "/api/workout/progress"
    const val PROGRESS_DAYS = 90
    fun progressPath(days: Int = PROGRESS_DAYS): String = "$PROGRESS_PATH?days=${days.coerceIn(1, 366)}"

    const val PROGRESS_TITLE = "Progress"
    const val PROGRESS_EMPTY =
        "Nothing to show yet. Log a few workouts first, and your bests and history appear here."
    const val PROGRESS_REST = "Rest days count as progress too."

    data class HistoryLine(val day: String, val summary: String)

    data class Exercise(
        val key: String,
        val name: String,
        val times: Int,
        val firstDay: String,
        val lastDay: String,
        /** The PC's own words for the bests ("heaviest 155 lb for 8"), or "". */
        val bestLine: String,
        val history: List<HistoryLine>,
    )

    data class Progress(val days: Int, val today: String, val daysTrained: Int, val exercises: List<Exercise>)

    /** `GET /api/workout/progress`, read - or null when it is not progress (no `exercises` list). */
    fun parseProgress(body: JsonObject): Progress? {
        val rows = body["exercises"] as? JsonArray ?: return null
        val exercises = rows.mapNotNull { row ->
            val o = row as? JsonObject ?: return@mapNotNull null
            val key = o.text("key")?.takeIf { it.isNotEmpty() } ?: return@mapNotNull null
            val history = (o["history"] as? JsonArray)?.mapNotNull { h ->
                val ho = h as? JsonObject ?: return@mapNotNull null
                val day = ho.text("day") ?: return@mapNotNull null
                val summary = ho.text("summary") ?: return@mapNotNull null
                HistoryLine(day, summary)
            }.orEmpty()
            Exercise(
                key = key,
                name = o.text("name")?.takeIf { it.isNotEmpty() } ?: key,
                times = o.whole("times") ?: history.size,
                firstDay = o.text("first_day").orEmpty(),
                lastDay = o.text("last_day").orEmpty(),
                bestLine = o.text("best_line").orEmpty(),
                history = history,
            )
        }
        return Progress(
            days = body.whole("days") ?: PROGRESS_DAYS,
            today = body.text("today").orEmpty(),
            daysTrained = body.whole("days_trained") ?: 0,
            exercises = exercises,
        )
    }

    /** One line per exercise: "Bench press - heaviest 155 lb for 8. 3 times, last Today." */
    fun progressLine(g: Exercise, today: String): String {
        val best = if (g.bestLine.isNotEmpty()) " - ${g.bestLine}" else ""
        val times = "${g.times} time" + if (g.times == 1) "" else "s"
        val last = if (g.lastDay.isNotEmpty()) ", last ${dayLabel(g.lastDay, today)}" else ""
        return "${g.name}$best. $times$last."
    }

    /** The line over the list: days trained, in plain words, never a streak. */
    fun progressHeader(p: Progress): String {
        if (p.exercises.isEmpty()) return ""
        val d = p.daysTrained
        return "You trained on $d day" + (if (d == 1) "" else "s") + " in the last ${p.days}. $PROGRESS_REST"
    }

    // ---------------------------------------------------------- ideas ----
    // Step 4 (section 245.1): ideas for next time, from the owner's own last
    // sessions and the progress setting they picked. Ideas only - the owner
    // decides, and nothing here logs or changes anything.

    const val IDEAS_PATH = "/api/workout/ideas"
    const val IDEAS_TITLE = "Ideas for next time"
    const val IDEAS_DECIDE = "These are only ideas. You decide what you do."
    const val IDEAS_NONE = "No ideas yet. Log a workout first, then ask \"what should I do next workout\"."

    data class Idea(val exercise: String, val last: String, val idea: String, val why: String)

    data class Ideas(
        val off: Boolean,
        val easier: Boolean,
        val ideas: List<Idea>,
        val said: String,
        val decide: String,
        val rest: String,
    )

    /** `GET /api/workout/ideas`, read - or null when it is not ideas (no `ideas` list). */
    fun parseIdeas(body: JsonObject): Ideas? {
        val rows = body["ideas"] as? JsonArray ?: return null
        val ideas = rows.mapNotNull { row ->
            val o = row as? JsonObject ?: return@mapNotNull null
            val idea = o.text("idea")?.takeIf { it.isNotEmpty() } ?: return@mapNotNull null
            Idea(o.text("exercise").orEmpty(), o.text("last").orEmpty(), idea, o.text("why").orEmpty())
        }
        return Ideas(
            off = body.flag("off") == true,
            easier = body.flag("easier") == true,
            ideas = ideas,
            said = body.text("said")?.takeIf { it.isNotEmpty() } ?: if (ideas.isEmpty()) IDEAS_NONE else "",
            decide = body.text("decide")?.takeIf { it.isNotEmpty() } ?: IDEAS_DECIDE,
            rest = body.text("rest").orEmpty(),
        )
    }

    /** One idea's line: "Bench press 3x8 at 160 lb. It felt easy last time, ..." */
    fun ideaLine(i: Idea): String = if (i.why.isNotEmpty()) "${i.idea} ${i.why}" else i.idea
}
