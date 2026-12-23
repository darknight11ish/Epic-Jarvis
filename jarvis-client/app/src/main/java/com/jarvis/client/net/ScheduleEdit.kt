package com.jarvis.client.net

import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import kotlin.math.roundToInt
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * "Edit" on one row of Coming up (2026-12-23): the desktop's editor, on the
 * phone. The same `do: "edit"` change the PC takes from both apps
 * (jarvis_schedule), only the fields the owner actually changed. A repeat
 * change raises the PC's one approval card and the old schedule keeps running
 * until it is answered. Pure Kotlin, so the JVM tests hold every rule.
 */
object ScheduleEdit {
    const val LABEL = "Edit"
    const val TITLE = "Edit"
    const val SAVE = "Save changes"
    const val CANCEL = "Cancel"
    const val REPEAT_CARD_WORDS =
        "A repeat change asks with one card; the old schedule stays active until you answer it."
    const val NOTHING_CHANGED = "Nothing changed."
    const val TIMER_MINUTES_HINT = "1 to 1440 minutes (24 hours)."
    const val BAD_DATE_TIME = "Write the date as YYYY-MM-DD and the time as HH:MM."
    const val BAD_TIME = "Write the time as HH:MM, like 07:30."
    const val PICK_DAY = "Pick at least one day."
    const val SEVERAL_TIMES = "This one has several times a day. Ask Atlas in chat to change it."

    val DAY_NAMES = listOf("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

    /** How a repeat is chosen; KEEP is a rule the three choices cannot say. */
    enum class Repeat(val words: String) {
        DAY("Every day"),
        WEEKDAY("Every weekday"),
        CUSTOM("Custom days"),
        KEEP("As it is now"),
    }

    data class Form(
        val text: String = "",
        val minutes: String = "",
        val date: String = "",
        val time: String = "",
        val repeat: Repeat = Repeat.DAY,
        val days: Set<Int> = emptySet(),
    )

    /** Which rows get "Edit": not a routine, not one waiting on its card or gone off. */
    fun canEdit(job: Schedule.Job): Boolean =
        job.kind in setOf("timer", "alarm", "reminder", "todo") && !job.hidden &&
            (job.state == "active" || job.state == "paused") &&
            job.steps.isEmpty() && !job.stepsUnreadable

    private val TIME = DateTimeFormatter.ofPattern("HH:mm")

    private fun due(job: Schedule.Job, zone: ZoneId) =
        job.due?.let { Instant.ofEpochSecond(it.toLong()).atZone(zone) }

    private fun oldMinutes(job: Schedule.Job): Int =
        maxOf(1, ((job.duration ?: job.left ?: 600.0) / 60.0).roundToInt())

    private fun repeatOf(job: Schedule.Job): Repeat = when {
        job.ruleEvery == "week" -> Repeat.CUSTOM
        job.ruleEvery == "day" -> Repeat.DAY
        job.ruleEvery == "weekday" -> Repeat.WEEKDAY
        else -> Repeat.KEEP
    }

    /** The boxes, filled in from the row. */
    fun formOf(job: Schedule.Job, zone: ZoneId = ZoneId.systemDefault()): Form {
        val at = due(job, zone)
        return Form(
            text = job.text,
            minutes = if (job.kind == "timer") oldMinutes(job).toString() else "",
            date = if (job.repeats) "" else at?.toLocalDate()?.toString().orEmpty(),
            time = if (job.repeats) job.ruleAt else at?.toLocalTime()?.format(TIME).orEmpty(),
            repeat = repeatOf(job),
            days = job.ruleDays.toSet(),
        )
    }

    sealed interface Outcome {
        /** The body to POST to `/api/schedule/act`. */
        data class Send(val body: String) : Outcome

        /** Nothing to send; say why. */
        data class Stop(val words: String) : Outcome
    }

    private fun time(text: String): String? =
        runCatching { LocalTime.parse(text.trim().padStart(5, '0'), TIME).format(TIME) }.getOrNull()

    /** What Save sends: only what changed. */
    fun change(job: Schedule.Job, form: Form, zone: ZoneId = ZoneId.systemDefault()): Outcome {
        val before = formOf(job, zone)
        val out = LinkedHashMap<String, kotlinx.serialization.json.JsonElement>()
        val text = form.text.trim()
        if (text.isNotEmpty() && text != job.text) out["text"] = JsonPrimitive(text)
        when {
            job.kind == "timer" -> {
                val minutes = form.minutes.trim().toIntOrNull()
                if (minutes == null || minutes !in 1..1440) return Outcome.Stop(TIMER_MINUTES_HINT)
                if (minutes != oldMinutes(job)) out["seconds"] = JsonPrimitive(minutes * 60)
            }
            job.kind == "todo" -> Unit
            !job.repeats -> {
                val date = runCatching { LocalDate.parse(form.date.trim()).toString() }.getOrNull()
                val at = time(form.time)
                if (date == null || at == null) return Outcome.Stop(BAD_DATE_TIME)
                if (date != before.date) out["date"] = JsonPrimitive(date)
                if (at != before.time) out["time"] = JsonPrimitive(at)
            }
            else -> {
                val at = time(form.time) ?: return Outcome.Stop(BAD_TIME)
                val sameTime = at == job.ruleAt
                val sameShape = form.repeat == before.repeat &&
                    (form.repeat != Repeat.CUSTOM || form.days == before.days)
                // An unchanged repeat would raise the card for nothing.
                if (!(sameTime && sameShape)) {
                    val rule = LinkedHashMap<String, kotlinx.serialization.json.JsonElement>()
                    when (form.repeat) {
                        Repeat.CUSTOM -> {
                            if (form.days.isEmpty()) return Outcome.Stop(PICK_DAY)
                            rule["every"] = JsonPrimitive("week")
                            rule["days"] = JsonArray(form.days.sorted().map { JsonPrimitive(it) })
                        }
                        Repeat.DAY -> rule["every"] = JsonPrimitive("day")
                        Repeat.WEEKDAY -> rule["every"] = JsonPrimitive("weekday")
                        // A rule this screen cannot say: only its time may change,
                        // and the phone does not hold the rest of it.
                        Repeat.KEEP -> return Outcome.Stop(SEVERAL_TIMES)
                    }
                    rule["at"] = JsonPrimitive(at)
                    out["repeat"] = JsonObject(rule)
                }
            }
        }
        if (out.isEmpty()) return Outcome.Stop(NOTHING_CHANGED)
        val body = LinkedHashMap<String, kotlinx.serialization.json.JsonElement>()
        body["id"] = JsonPrimitive(job.id)
        body["do"] = JsonPrimitive("edit")
        body.putAll(out)
        return Outcome.Send(JsonObject(body).toString())
    }
}
