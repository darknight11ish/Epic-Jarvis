package com.jarvis.client.offline

import java.time.DayOfWeek
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import java.util.UUID
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

/**
 * The owner's own day, kept on this phone with no PC: reminders with a date
 * (and repeats), a calendar, lists and a morning briefing
 * (2026-12-27, after the phone-only plan).
 *
 * Nothing here uses a model. Words are read by fixed rules ([MyDayWords]) and
 * anything they cannot read for certain is refused with an example, never
 * guessed: a reminder set for the wrong day is worse than none. Every answer
 * says the exact day and time back.
 *
 * It only ever changes these private lists, and needs no permission beyond the
 * notification and alarm ones the app already has. Typed reminders and list
 * items are copied to a paired PC (offline/PhoneSync.kt); what was said with
 * the talk button, what was saved before copying existed, and the calendar,
 * never are.
 *
 * Pure Kotlin (no Android types), so `MyDayTest` holds it on a plain JVM.
 */
object MyDay {

    enum class Repeat { NONE, DAILY, WEEKDAYS, WEEKLY, MONTHLY, YEARLY }

    /** [date] is "yyyy-MM-dd", [time] "HH:mm": the FIRST time it is due. */
    @Serializable
    data class Reminder(
        val id: String,
        val text: String,
        val date: String,
        val time: String,
        val repeat: Repeat = Repeat.NONE,
        /**
         * Known to have been typed, so it may be copied to the PC. False for
         * anything said with the talk button and for everything saved before
         * this mark existed (the phone cannot tell which of those were spoken).
         */
        val typed: Boolean = false,
    )

    /** A calendar entry. An empty [time] is an all-day one. [remind]: ring this many minutes before. */
    @Serializable
    data class Event(
        val id: String,
        val title: String,
        val date: String,
        val time: String = "",
        val repeat: Repeat = Repeat.NONE,
        val remind: Int? = null,
    )

    @Serializable
    data class Item(val id: String, val list: String, val text: String, val done: Boolean = false, val typed: Boolean = false)

    @Serializable
    data class Briefing(val on: Boolean = false, val time: String = "07:30")

    @Serializable
    data class Data(
        val reminders: List<Reminder> = emptyList(),
        val events: List<Event> = emptyList(),
        val items: List<Item> = emptyList(),
        val briefing: Briefing = Briefing(),
    )

    /** At most this many of each kind; when full, a new one is refused, never an old one dropped. */
    const val MAX_EACH = 500

    /** The job id the morning briefing rings under. */
    const val BRIEFING_ID = "phone-briefing"

    /** Every job id made here starts with this, so it is never taken for one of the PC's. */
    const val ID_PREFIX = "phone-"

    fun newId(): String = ID_PREFIX + UUID.randomUUID().toString().take(12)

    private val JSON = Json { ignoreUnknownKeys = true; encodeDefaults = true }

    fun encode(data: Data): String = JSON.encodeToString(Data.serializer(), data)

    /** A damaged or missing file reads as empty. */
    fun decode(text: String?): Data = decodeOrNull(text) ?: Data()

    /** [decode], but null when there is something and it is damaged. */
    fun decodeOrNull(text: String?): Data? =
        if (text.isNullOrBlank()) Data()
        else runCatching { JSON.decodeFromString(Data.serializer(), text) }.getOrNull()

    // ------------------------------------------------------------- when ----

    private fun date(text: String): LocalDate? = runCatching { LocalDate.parse(text) }.getOrNull()

    private fun time(text: String): LocalTime? = runCatching { LocalTime.parse(text) }.getOrNull()

    /** The n-th time a repeating day comes, counting the first as 0. Months keep the first day of the month. */
    private fun nthDay(first: LocalDate, repeat: Repeat, n: Long): LocalDate = when (repeat) {
        Repeat.NONE -> first
        Repeat.DAILY, Repeat.WEEKDAYS -> first.plusDays(n)
        Repeat.WEEKLY -> first.plusWeeks(n)
        Repeat.MONTHLY -> first.plusMonths(n)
        Repeat.YEARLY -> first.plusYears(n)
    }

    private fun weekend(day: LocalDate) =
        day.dayOfWeek == DayOfWeek.SATURDAY || day.dayOfWeek == DayOfWeek.SUNDAY

    /** The days this falls on, from [from] onwards, in order, at most [count]. */
    fun days(first: LocalDate, repeat: Repeat, from: LocalDate, count: Int): List<LocalDate> {
        if (repeat == Repeat.NONE) return if (first >= from) listOf(first) else emptyList()
        // Jump close to [from] rather than walking year by year from [first].
        val gap = java.time.temporal.ChronoUnit.DAYS.between(first, from).coerceAtLeast(0L)
        var n = when (repeat) {
            Repeat.DAILY, Repeat.WEEKDAYS -> gap
            Repeat.WEEKLY -> gap / 7
            Repeat.MONTHLY -> gap / 31
            else -> gap / 366
        }
        val out = ArrayList<LocalDate>(count)
        var tries = 0
        while (out.size < count && tries < count * 3 + 800) {
            val day = nthDay(first, repeat, n)
            if (day >= from && !(repeat == Repeat.WEEKDAYS && weekend(day))) out.add(day)
            n++
            tries++
        }
        return out
    }

    /** The next [count] times [reminder] is due after [now]. */
    fun nextTimes(reminder: Reminder, now: LocalDateTime, count: Int): List<LocalDateTime> {
        val first = date(reminder.date) ?: return emptyList()
        val at = time(reminder.time) ?: return emptyList()
        return days(first, reminder.repeat, now.toLocalDate(), count + 1)
            .map { LocalDateTime.of(it, at) }
            .filter { it > now }
            .take(count)
    }

    fun toEpochMillis(at: LocalDateTime, zone: ZoneId): Long = at.atZone(zone).toInstant().toEpochMilli()

    /** How long before a timed calendar entry it rings, unless that is too late. */
    const val REMIND_BEFORE = 30

    /**
     * The "remind me before" for a calendar entry: [REMIND_BEFORE] minutes when
     * such a time is still to come, 0 (when it starts) when it starts sooner
     * than that, and null when it has already started and does not repeat.
     * Never a promise of a ring that cannot happen.
     */
    fun remindFor(date: LocalDate, time: LocalTime, repeat: Repeat, now: LocalDateTime): Int? {
        if (repeat != Repeat.NONE) return REMIND_BEFORE
        val start = LocalDateTime.of(date, time)
        return when {
            start.minusMinutes(REMIND_BEFORE.toLong()) > now -> REMIND_BEFORE
            start > now -> 0
            else -> null
        }
    }

    /** The same clock reading in another time zone, as a moment. */
    fun sameClock(atMs: Long, from: ZoneId, to: ZoneId): Long =
        toEpochMillis(localAt(atMs, from), to)

    /** What the clock in [zone] shows at [atMs]. */
    fun localAt(atMs: Long, zone: ZoneId): LocalDateTime =
        LocalDateTime.ofInstant(java.time.Instant.ofEpochMilli(atMs), zone)

    /** One thing to ring: a reminder, or an event's "remind me before". */
    data class Ring(val id: String, val text: String, val times: List<LocalDateTime>, val repeats: Boolean)

    /** Everything that should ring from now on, soonest first. The briefing rings too, when it is on. */
    fun rings(data: Data, now: LocalDateTime, perItem: Int = 8): List<Ring> {
        val out = ArrayList<Ring>()
        for (r in data.reminders) {
            val times = nextTimes(r, now, perItem)
            if (times.isNotEmpty()) out.add(Ring(r.id, r.text, times, r.repeat != Repeat.NONE))
        }
        for (e in data.events) {
            val before = e.remind ?: continue
            val first = date(e.date) ?: continue
            val at = time(e.time) ?: LocalTime.of(9, 0)
            val times = days(first, e.repeat, now.toLocalDate(), perItem + 1)
                .map { LocalDateTime.of(it, at).minusMinutes(before.toLong()) }
                .filter { it > now }
                .take(perItem)
            val words = e.title + (if (e.time.isNotEmpty()) " at " + clock(at) else "")
            if (times.isNotEmpty()) out.add(Ring(e.id, words, times, e.repeat != Repeat.NONE))
        }
        val briefingAt = time(data.briefing.time)
        if (data.briefing.on && briefingAt != null) {
            val times = days(now.toLocalDate(), Repeat.DAILY, now.toLocalDate(), perItem + 1)
                .map { LocalDateTime.of(it, briefingAt) }
                .filter { it > now }
                .take(perItem)
            out.add(Ring(BRIEFING_ID, "Your morning briefing", times, true))
        }
        return out.sortedBy { it.times.first() }
    }

    private const val DAY_MS = 24L * 60L * 60L * 1000L

    /**
     * Whether an alarm set earlier must be kept when the alarms are set again:
     * its job is still in "My day", and it is either a snooze still to come or
     * a time in the last day that has not been shown yet.
     */
    fun stillPending(jobId: String, atMs: Long, snooze: Boolean, known: Set<String>, nowMs: Long): Boolean =
        jobId in known && if (atMs > nowMs) snooze else atMs > nowMs - DAY_MS

    /** Every id that can still ring. */
    fun ids(data: Data): Set<String> =
        (data.reminders.map { it.id } + data.events.filter { it.remind != null }.map { it.id } +
            (if (data.briefing.on) listOf(BRIEFING_ID) else emptyList())).toSet()

    // ----------------------------------------------------------- reading ----

    /** What is on [day]: calendar entries then reminders, in time order. */
    fun eventsOn(data: Data, day: LocalDate): List<Event> = data.events
        .filter { e -> date(e.date)?.let { days(it, e.repeat, day, 1).firstOrNull() == day } == true }
        .sortedBy { it.time }

    fun remindersOn(data: Data, day: LocalDate): List<Reminder> = data.reminders
        .filter { r -> date(r.date)?.let { days(it, r.repeat, day, 1).firstOrNull() == day } == true }
        .sortedBy { it.time }

    fun clock(at: LocalTime): String = at.format(DateTimeFormatter.ofPattern("h:mm a", Locale.US))

    private fun clock(text: String): String = time(text)?.let { clock(it) }.orEmpty()

    /** "today", "tomorrow", or "Friday, January 1" (with the year when it is another one). */
    fun dayWords(day: LocalDate, today: LocalDate): String = when (day) {
        today -> "today"
        today.plusDays(1) -> "tomorrow"
        else -> day.format(
            DateTimeFormatter.ofPattern(if (day.year == today.year) "EEEE, MMMM d" else "EEEE, MMMM d, yyyy", Locale.US),
        )
    }

    fun repeatWords(repeat: Repeat, first: LocalDate): String = when (repeat) {
        Repeat.NONE -> ""
        Repeat.DAILY -> "every day"
        Repeat.WEEKDAYS -> "every weekday"
        Repeat.WEEKLY -> "every " + first.format(DateTimeFormatter.ofPattern("EEEE", Locale.US))
        Repeat.MONTHLY -> "every month on day ${first.dayOfMonth}"
        Repeat.YEARLY -> "every " + first.format(DateTimeFormatter.ofPattern("MMMM d", Locale.US))
    }

    /** "tomorrow at 9:00 AM: call mom (every week)". */
    fun reminderLine(r: Reminder, now: LocalDateTime): String {
        val first = date(r.date) ?: return r.text
        val next = nextTimes(r, now, 1).firstOrNull()
        val day = next?.toLocalDate() ?: first
        val repeat = repeatWords(r.repeat, first)
        val tail = if (repeat.isEmpty()) "" else " ($repeat)"
        val passed = if (next == null) " (passed)" else ""
        return "${dayWords(day, now.toLocalDate())} at ${clock(r.time)}: ${r.text}$tail$passed"
    }

    fun eventLine(e: Event, day: LocalDate, today: LocalDate): String {
        val at = if (e.time.isEmpty()) "all day" else clock(e.time)
        return "${dayWords(day, today)}, $at: ${e.title}"
    }

    /** The morning briefing: today's calendar and reminders, and how much is on each list. */
    fun briefing(data: Data, today: LocalDate): String {
        val lines = ArrayList<String>()
        for (e in eventsOn(data, today)) {
            lines.add((if (e.time.isEmpty()) "All day" else clock(e.time)) + ": " + e.title)
        }
        for (r in remindersOn(data, today)) lines.add("${clock(r.time)}: ${r.text} (reminder)")
        val open = data.items.filter { !it.done }.groupBy { it.list }
        for ((list, items) in open.toSortedMap()) {
            lines.add("${title(list)} list: ${items.size} " + if (items.size == 1) "item" else "items")
        }
        val day = today.format(DateTimeFormatter.ofPattern("EEEE, MMMM d", Locale.US))
        return if (lines.isEmpty()) "$day. Nothing on your calendar, reminders or lists."
        else "$day.\n" + lines.joinToString("\n") { "- $it" }
    }

    fun title(list: String): String = list.replaceFirstChar { it.titlecase(Locale.US) }
}
