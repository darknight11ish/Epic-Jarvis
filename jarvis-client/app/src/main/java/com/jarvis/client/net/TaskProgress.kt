package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.util.Locale

/**
 * "What is Atlas working on, how far has it got, and what did it do lately?"
 * (the owner's ask of 2026-12-15: task progress, a finish-time estimate, recent
 * tasks with their own details behind "See more").
 *
 * Everything here is read from ONE answer the phone already asks for every
 * 4 seconds: `GET /api/task` (the same read [PresetLoading] uses, so there is
 * no second timer and no extra request - the owner's PC and phone are both
 * short of spare power). Two lists in that answer are used:
 *
 *  - `now`: what the PC is doing at this moment. Each item has a title, the
 *    step it is on ("step 2 of 4"), sometimes a percent, how long it has run,
 *    and - only when the PC can guess - how long is left ("seconds_left").
 *  - `history`: the last few things it finished (newest first), with how they
 *    ended and how long each step took.
 *
 * Every title and step phrase is a fixed, safe sentence the PC builds (like
 * "Step 2/4: typing in the browser"), never the owner's chat words, so showing
 * them is fine.
 *
 * **Older PCs.** A PC from before 2026-12-15 sends no `history` and no
 * `basis`. A missing list reads as an empty one, and a missing number as
 * "unknown" (null) - nothing here ever throws on a missing field.
 *
 * Kept apart from the screen so it can be tested on the computer without a
 * phone (TaskProgressTest.kt).
 */
object TaskProgress {

    /** One thing the PC is doing now (an item of `now`). */
    data class Now(
        val kind: String,
        val title: String,
        val step: Int?,
        val of: Int?,
        /** 0 to 100, or null when the PC gave no percent. */
        val percent: Double?,
        /** How long it has been running, in seconds. */
        val seconds: Double?,
        /** The PC's guess at the time left, or null when it has no guess. */
        val secondsLeft: Double?,
        val estimated: Boolean,
        /** Plan tasks only: their id, and what the guess was based on. */
        val id: String?,
        val basis: String?,
        /** A job the PC thinks is stuck, with its own short note. */
        val stuck: Boolean,
        val note: String?,
    )

    /** One step of a finished task: its fixed phrase (or null) and how long it took. */
    data class StepLine(val step: Int?, val words: String?, val seconds: Double?)

    /** One finished task (an entry of `history`). */
    data class Past(
        val id: String?,
        val kind: String,
        val tool: String?,
        val title: String,
        /** done, failed, stopped, paused or ended. */
        val outcome: String,
        /** Unix seconds. */
        val started: Double?,
        val finished: Double?,
        /** How long the whole thing took. */
        val seconds: Double?,
        val step: Int?,
        val of: Int?,
        val stepsDone: Int?,
        val lines: List<StepLine>,
        /** A scheduled run's job id ([KIND_SCHEDULED]); the words are read from the schedule. */
        val job: String? = null,
    )

    /** Both lists from one reading. */
    data class Reading(val now: List<Now>, val history: List<Past>, val agents: List<MiniAgents.Row> = emptyList()) {
        /** Nothing to show at all: the plate hides itself. */
        val isEmpty: Boolean get() = now.isEmpty() && history.isEmpty()

        /**
         * A plan task (`kind` "task") is running right now. This is what lets
         * a message typed meanwhile go as a side question instead of waiting
         * ([SideQuestions.shouldAskOnTheSide]).
         */
        val taskRunning: Boolean get() = now.any { it.kind == KIND_TASK }

        companion object {
            val EMPTY = Reading(emptyList(), emptyList())
        }
    }

    const val KIND_TASK = "task"
    const val KIND_SCHEDULED = "scheduled"
    const val TITLE_FALLBACK = "Working on something"
    const val PAST_TITLE_FALLBACK = "A task"

    /** How many recent tasks show before "Show all". */
    const val RECENT_FOLDED = 3

    /**
     * The kinds that are NOT drawn on Home's one-line "now" strip: a preset
     * load has its own line there already, the chat answer is the chat
     * itself, and an approval wait is its own card.
     */
    private val NOT_ON_HOME = setOf("preset", "answer", "approval")

    // ------------------------------------------------------------ parsing --

    /** Both lists out of a `GET /api/task` answer. Missing or odd fields read as empty or unknown. */
    fun parse(obj: JsonObject): Reading = Reading(
        now = (obj["now"] as? JsonArray).orEmpty().mapNotNull { (it as? JsonObject)?.let(::nowItem) },
        history = (obj["history"] as? JsonArray).orEmpty().mapNotNull { (it as? JsonObject)?.let(::pastItem) },
        agents = MiniAgents.rows(obj["agents"]),
    )

    private fun nowItem(row: JsonObject) = Now(
        kind = row.str("kind").orEmpty(),
        title = row.str("title")?.trim().orEmpty().ifEmpty { TITLE_FALLBACK },
        step = row.int("step"),
        of = row.int("of"),
        percent = row.num("percent")?.coerceIn(0.0, 100.0),
        seconds = row.num("seconds"),
        secondsLeft = row.num("seconds_left"),
        estimated = row.bool("estimated"),
        id = row.str("id") ?: row.int("id")?.toString(),
        basis = row.str("basis"),
        stuck = row.bool("stuck"),
        note = row.str("note")?.trim()?.ifEmpty { null },
    )

    private fun pastItem(row: JsonObject) = Past(
        id = row.str("id") ?: row.int("id")?.toString(),
        kind = row.str("kind").orEmpty(),
        tool = row.str("tool"),
        title = row.str("title")?.trim().orEmpty().ifEmpty { PAST_TITLE_FALLBACK },
        outcome = row.str("outcome")?.trim()?.lowercase().orEmpty().ifEmpty { "ended" },
        started = row.num("started"),
        finished = row.num("finished"),
        seconds = row.num("seconds"),
        step = row.int("step"),
        of = row.int("of"),
        stepsDone = row.int("steps_done"),
        lines = (row["lines"] as? JsonArray).orEmpty().mapNotNull { el ->
            val l = el as? JsonObject ?: return@mapNotNull null
            StepLine(
                step = l.int("step"),
                words = l.str("words")?.trim()?.ifEmpty { null },
                seconds = l.num("seconds"),
            )
        },
        job = row.str("job")?.ifEmpty { null },
    )

    // ------------------------------------------------------------- words --

    /**
     * Seconds in plain words: "45 s", "3 min", "1 h 5 min".
     *
     * Rounded on purpose: these are estimates and durations to glance at, so
     * "3 min" reads better than "2 min 53 s". Under a minute stays exact.
     */
    fun words(seconds: Double): String {
        val s = Math.round(maxOf(0.0, seconds))
        if (s < 60) return "$s s"
        val minutes = Math.round(s / 60.0)
        if (minutes < 60) return "$minutes min"
        val h = minutes / 60
        val m = minutes % 60
        return if (m == 0L) "$h h" else "$h h $m min"
    }

    /** "step 2 of 4", "step 2", or null when the PC sent no step. */
    fun stepWords(step: Int?, of: Int?): String? = when {
        step == null -> null
        of != null && of > 0 -> "step $step of $of"
        else -> "step $step"
    }

    /** "about 30 s left (estimate)", or null when there is no guess worth saying. */
    fun leftWords(secondsLeft: Double?, estimated: Boolean): String? {
        // Under a second is not promised (the same rule as PresetLoading.line).
        val left = secondsLeft?.takeIf { it >= 1.0 } ?: return null
        return "about ${words(left)} left" + if (estimated) " (estimate)" else ""
    }

    /**
     * The one line for a "now" item:
     * "Computer control - step 2 of 4 - about 30 s left (estimate)".
     * Parts the PC did not send are left out rather than guessed.
     */
    fun line(item: Now): String =
        listOfNotNull(item.title, stepWords(item.step, item.of), leftWords(item.secondsLeft, item.estimated))
            .joinToString(SEP)

    /** A scheduled run's row: named from the schedule's words, or plainly. */
    fun scheduledTitle(words: String?): String =
        words?.trim()?.takeIf { it.isNotEmpty() }?.let { "Scheduled: $it" } ?: "A scheduled job"

    /** The newest answer under a scheduled run's report, or null when there is none. */
    fun answerLine(note: String?): String? =
        note?.trim()?.takeIf { it.isNotEmpty() }?.let { "Newest answer: $it" }

    /** The `open_brain` value of "open my tasks", which opens the Tasks screen. */
    const val PLACE = "tasks"

    fun openFromRoute(header: String?): String? {
        if (header.isNullOrBlank()) return null
        val o = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }.getOrNull()
            ?: return null
        return (o["open_brain"] as? JsonPrimitive)?.contentOrNull?.takeIf { it == PLACE }
    }

    /** What the time-left guess is based on, in words, or null. */
    fun basisWords(basis: String?): String? = when (basis) {
        "steps" -> "Guessed from the steps done so far."
        "last_time" -> "Guessed from how long this took last time."
        else -> null
    }

    /** "Running 1 min so far", or null. */
    fun runningWords(seconds: Double?): String? = seconds?.let { "Running ${words(it)} so far" }

    /** The outcome as one word to show. */
    fun outcomeWord(outcome: String): String = when (outcome) {
        "done" -> "Done"
        "failed" -> "Failed"
        "stopped" -> "Stopped"
        "paused" -> "Paused"
        else -> "Ended"
    }

    /** "just now", "5 min ago" - from a finish time in unix seconds. */
    fun agoWords(finished: Double?, nowSeconds: Double): String? {
        val f = finished ?: return null
        val gap = nowSeconds - f
        return if (gap < 60) "just now" else "${words(gap)} ago"
    }

    /** The folded row under "Recent": "Done · took 2 min · 5 min ago". */
    fun pastSummary(item: Past, nowSeconds: Double): String =
        listOfNotNull(
            outcomeWord(item.outcome),
            item.seconds?.let { "took ${words(it)}" },
            agoWords(item.finished, nowSeconds),
        ).joinToString(" · ")

    /**
     * How far it got, in words: "all 5 steps done", "failed at step 2 of 5",
     * "stopped after step 3 of 5". Null when the PC sent no step numbers.
     *
     * "after step N" counts the steps it got through (`steps_done`); "at step N"
     * is the step it was ON when it failed (`step`). A PC that sends only one
     * of the two falls back to the other.
     *
     * With neither `step` nor `of` the PC knows no steps at all - a download or
     * a background job is sent with `steps_done: 0` - so nothing is said, rather
     * than a false "stopped before the first step".
     */
    fun reachedWords(item: Past): String? {
        if (item.step == null && item.of == null) return null
        val of = item.of?.takeIf { it > 0 }
        val done = item.stepsDone ?: item.step
        val on = item.step ?: item.stepsDone
        fun outOf(n: Int) = if (of != null) "step $n of $of" else "step $n"
        return when (item.outcome) {
            "done" -> when {
                of != null -> if (of == 1) "the 1 step done" else "all $of steps done"
                done != null -> "finished after ${outOf(done)}"
                else -> null
            }
            "failed" -> on?.let { "failed at ${outOf(it)}" }
            "stopped" -> done?.let { if (it == 0) "stopped before the first step" else "stopped after ${outOf(it)}" }
            "paused" -> done?.let { if (it == 0) "paused before the first step" else "paused after ${outOf(it)}" }
            else -> done?.let { if (it == 0) "ended before the first step" else "ended after ${outOf(it)}" }
        }
    }

    /** One step line under "See more": "Step 2/4: typing in the browser · 12 s". */
    fun stepLine(line: StepLine): String {
        val said = line.words ?: line.step?.let { "Step $it" } ?: "A step"
        return listOfNotNull(said, line.seconds?.let { words(it) }).joinToString(" · ")
    }

    /**
     * "Started 14:05 · finished 14:07" in the phone's own time and clock
     * style. [zone] and [locale] are parameters so a test can pin them.
     */
    fun timesWords(
        item: Past,
        zone: ZoneId = ZoneId.systemDefault(),
        locale: Locale = Locale.getDefault(),
    ): String? {
        val fmt = DateTimeFormatter.ofLocalizedTime(FormatStyle.SHORT).withLocale(locale).withZone(zone)
        fun clock(unix: Double) = fmt.format(Instant.ofEpochMilli(Math.round(unix * 1000)))
        return listOfNotNull(
            item.started?.let { "Started ${clock(it)}" },
            item.finished?.let { "finished ${clock(it)}" },
        ).joinToString(" · ").ifEmpty { null }?.replaceFirstChar { it.uppercaseChar() }
    }

    /**
     * The item for Home's one-line strip above the chat box: the first thing
     * the PC is doing that is not a preset load, the chat answer itself or an
     * approval wait (each of those already shows itself there). Null when
     * there is none.
     */
    fun homeItem(reading: Reading): Now? = reading.now.firstOrNull { it.kind !in NOT_ON_HOME }

    /** The separator between parts of [line]. */
    const val SEP = " - "

    // ----------------------------------------------------------- helpers --

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    private fun JsonObject.num(key: String): Double? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull

    private fun JsonObject.int(key: String): Int? = num(key)?.let { Math.round(it).toInt() }

    private fun JsonObject.bool(key: String): Boolean = (this[key] as? JsonPrimitive)?.booleanOrNull == true
}
