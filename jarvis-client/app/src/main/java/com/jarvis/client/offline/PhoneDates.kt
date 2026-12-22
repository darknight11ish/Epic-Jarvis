package com.jarvis.client.offline

import java.time.DayOfWeek
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.Month
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.time.temporal.TemporalAdjusters
import java.util.Locale

/**
 * Dates, the time, and "can you set a reminder?", answered by code while the PC
 * cannot be reached.
 *
 * Why: on a real phone (2026-12-22) the small model said Christmas "is always
 * on a Sunday in 2023" and that it could not set a reminder. It knows neither
 * today's date nor what this app can do, so neither question is left to it.
 *
 * Whole sentences only: anything else goes on as an ordinary question.
 * Pure Kotlin: `PhoneDatesTest` runs it on a plain JVM.
 */
object PhoneDates {

    private val FULL = DateTimeFormatter.ofPattern("EEEE, d MMMM yyyy", Locale.US)

    /** Told to the phone's model, so it does not guess the year. */
    fun todayLine(today: LocalDate): String = "Today is ${FULL.format(today)}."

    /** The answer, or null when [text] is not one of these questions. */
    fun answer(text: String?, now: LocalDateTime): String? {
        val said = text.orEmpty().lowercase(Locale.US)
            .replace('’', '\'')
            .replace(Regex("""\s+"""), " ")
            .trim()
            .trimEnd('?', '.', '!')
            .trim()
        if (said.isEmpty()) return null
        val today = now.toLocalDate()
        if (TODAY.matches(said)) return todayLine(today)
        if (TIME.matches(said)) return "It is ${PhoneTools.clockWords(now.hour, now.minute)} on this phone."
        WEEKDAY.matchEntire(said)?.let { m ->
            val (date, name) = date(m.groupValues[1], today) ?: return null
            val verb = if (date.isBefore(today)) "was" else "is"
            return "$name $verb on a ${weekday(date)} (${FULL.format(date)})."
        }
        UNTIL.matchEntire(said)?.let { m ->
            val (date, name) = date(m.groupValues[1], today, next = true) ?: return null
            val days = ChronoUnit.DAYS.between(today, date)
            return when {
                days < 0 -> "$name has passed: it was ${FULL.format(date)}."
                days == 0L -> "$name is today."
                days == 1L -> "$name is tomorrow, ${FULL.format(date)}."
                else -> "$days days until $name (${FULL.format(date)})."
            }
        }
        WHEN.matchEntire(said)?.let { m ->
            val (date, name) = date(m.groupValues[1], today, next = true) ?: return null
            return "$name is ${FULL.format(date)}."
        }
        return canDo(said)
    }

    private fun weekday(date: LocalDate): String =
        date.dayOfWeek.name.lowercase(Locale.US).replaceFirstChar { it.uppercase() }

    /**
     * The date [words] name ("christmas this year", "3 march 2027") and what to
     * call it. With no year said, [next] picks the next time it comes and
     * otherwise this year's.
     */
    private fun date(words: String, today: LocalDate, next: Boolean = false): Pair<LocalDate, String>? {
        var s = words.trim()
        var year: Int? = null
        when {
            s.endsWith(" this year") -> { s = s.removeSuffix(" this year"); year = today.year }
            s.endsWith(" next year") -> { s = s.removeSuffix(" next year"); year = today.year + 1 }
            else -> YEAR.find(s)?.let { year = it.groupValues[1].toInt(); s = s.removeRange(it.range) }
        }
        s = s.trim().trimEnd(',').removePrefix("on ").removePrefix("the ").trim()
        val (name, inYear) = named(s) ?: return null
        val at = runCatching {
            val y = year
            if (y != null) {
                inYear(y)
            } else {
                val thisYear = inYear(today.year)
                if (next && thisYear.isBefore(today)) inYear(today.year + 1) else thisYear
            }
        }.getOrNull() ?: return null
        return at to name
    }

    /** A holiday or "month day": its name, and its date in a given year. */
    private fun named(s: String): Pair<String, (Int) -> LocalDate>? {
        val plain = s.replace("'", "").removeSuffix(" day").trim()
        val holiday: Pair<String, (Int) -> LocalDate>? = when (plain) {
            "christmas" -> "Christmas" to { y -> LocalDate.of(y, 12, 25) }
            "christmas eve" -> "Christmas Eve" to { y -> LocalDate.of(y, 12, 24) }
            "new years" -> "New Year's Day" to { y -> LocalDate.of(y, 1, 1) }
            "new years eve" -> "New Year's Eve" to { y -> LocalDate.of(y, 12, 31) }
            "halloween" -> "Halloween" to { y -> LocalDate.of(y, 10, 31) }
            "valentines" -> "Valentine's Day" to { y -> LocalDate.of(y, 2, 14) }
            "thanksgiving" -> "US Thanksgiving" to { y ->
                LocalDate.of(y, 11, 1).with(TemporalAdjusters.dayOfWeekInMonth(4, DayOfWeek.THURSDAY))
            }
            else -> null
        }
        if (holiday != null) return holiday
        val first = MONTH_FIRST.matchEntire(s)
        val (monthWord, dayWord) = if (first != null) {
            first.groupValues[1] to first.groupValues[2]
        } else {
            val m = DAY_FIRST.matchEntire(s) ?: return null
            m.groupValues[2] to m.groupValues[1]
        }
        val month = Month.entries.firstOrNull { it.name.equals(monthWord, ignoreCase = true) } ?: return null
        val day = dayWord.toInt()
        val label = "$day ${monthWord.replaceFirstChar { it.uppercase() }}"
        return label to { y -> LocalDate.of(y, month, day) }
    }

    /** "Can you read my email or set a reminder?" - each thing asked, yes or no. */
    private fun canDo(said: String): String? {
        val asked = CAN.matchEntire(said)?.groupValues?.get(1) ?: return null
        val parts = asked.split(Regex(""",? (?:or|and) |, """)).map { it.trim() }.filter { it.isNotEmpty() }
        val yes = LinkedHashSet<String>()
        val no = LinkedHashSet<String>()
        for (part in parts) {
            val phone = PHONE_JOB.matchEntire(part)
            val pc = PC_JOB.matchEntire(part)
            when {
                phone != null -> yes += phone.groupValues[1].removeSuffix("s")
                pc != null -> no += pc.groupValues[1].removeSuffix("s")
                // Something this list does not know: leave the whole question.
                else -> return null
            }
        }
        val lines = ArrayList<String>()
        if (yes.isNotEmpty()) {
            lines += "Yes, on this phone: ${yes.joinToString(", ")}. Ask plainly, for example " +
                "\"remind me in 20 minutes to stretch\"."
        }
        if (no.isNotEmpty()) lines += "Not until your PC is back: ${no.joinToString(", ")}."
        return lines.takeIf { it.isNotEmpty() }?.joinToString("\n")
    }

    private val TODAY = Regex(
        """(what(?:'s| is)(?: the| today's)? date(?: today)?|what(?:'s| is) today(?:'s date)?|what day (?:is it|is today)(?: today)?|what day of the week is (?:it|today))""",
    )
    private val TIME = Regex("""(what time is it|what(?:'s| is) the time)(?: now)?""")
    private val WEEKDAY = Regex("""what day(?: of the week)? (?:is|does|will|was) (.+?)(?: fall on| be on| be| on)?""")
    private val UNTIL = Regex("""how many days (?:are there |are left |left )?(?:until|till|til|to|before) (.+)""")
    private val WHEN = Regex("""(?:when(?:'s| is)|what date is) (.+)""")
    private val YEAR = Regex(""",? (?:in )?(20\d\d)$""")
    private val MONTH_FIRST = Regex("""([a-z]+) (\d{1,2})(?:st|nd|rd|th)?""")
    private val DAY_FIRST = Regex("""(\d{1,2})(?:st|nd|rd|th)?(?: of)? ([a-z]+)""")
    private val CAN = Regex("""(?:can you|could you|are you able to) (.+)""")
    private val PHONE_JOB = Regex("""(?:set|make|create|take|do)(?: a| an| me a)? (reminders?|timers?|alarms?|notes?)""")
    private val PC_JOB = Regex("""(?:read|check|send|open|search|see)(?: my| an| a| the)? (emails?|files?|calendar|messages?)""")
}
