package com.jarvis.client.offline

import java.time.DayOfWeek
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.Month

/**
 * The sentences [MyDay] understands, by fixed rules. English only.
 *
 * The rule of this file: read it for certain or refuse. A day or time word
 * that is not understood ("next weekend", "every other week", "later") means
 * nothing is set, and the answer gives an example that works.
 */
object MyDayWords {

    sealed interface Command {
        data class AddReminder(val text: String, val at: LocalDateTime, val repeat: MyDay.Repeat) : Command
        data class AddEvent(val title: String, val date: LocalDate, val time: LocalTime?, val repeat: MyDay.Repeat) : Command
        data class AddItems(val list: String, val items: List<String>) : Command
        data class RemoveItem(val list: String, val text: String) : Command
        data class ShowList(val list: String) : Command
        data class ShowDay(val from: LocalDate, val days: Int) : Command
        data object ShowReminders : Command
        data class Cancel(val words: String, val fromCalendar: Boolean) : Command
        data object Brief : Command
        data class SetBriefing(val on: Boolean, val time: LocalTime?) : Command
        data class Refuse(val line: String) : Command
    }

    const val WHEN_EXAMPLE =
        "Say for example \"remind me on Friday at 3 pm to call Sam\", \"remind me in 20 minutes to stretch\" " +
            "or \"add dentist to my calendar on January 5 at 2 pm\"."
    const val NO_TIME = "I didn't catch a day or time, so nothing was set. $WHEN_EXAMPLE"
    const val UNSURE = "I'm not sure which day or time you mean, so nothing was set. $WHEN_EXAMPLE"
    const val PASSED = "That time has already passed, so nothing was set. $WHEN_EXAMPLE"
    const val NOTHING_TO_DO = "What should I remind you about? $WHEN_EXAMPLE"

    const val TWELVE =
        "12 at night can mean the start or the end of a day, and so can the small hours after \"tonight\", " +
            "so nothing was set. Say for example \"remind me on Friday at 11:59 pm to call Sam\"."

    const val NO_PLACE =
        "I couldn't read that place reminder, so nothing was set. Say it like " +
            "\"when I get to the shop, remind me to buy milk\"."

    /** "when I get to the shop": a place, not a time. */
    private val PLACE = Regex(
        "\\b(when|whenever|next time|once|as soon as) i(?:'m| am)? ?" +
            "(get|got|arrive|reach|leave|come back|come home|at|near)\\b",
        RegexOption.IGNORE_CASE,
    )

    /**
     * Whether [text] is a reminder for a place with no day or time. [parse]
     * leaves it alone, so that anything which can watch a place gets it; when
     * nothing does, the caller says [NO_PLACE].
     */
    fun isPlaceReminder(text: String?, now: LocalDateTime): Boolean {
        val said = text.orEmpty().trim().replace(Regex("\\s+"), " ")
            .replace(POLITE, "").trimEnd { it in END_MARKS }
        val body = REMIND.matchEntire(said)?.groupValues?.get(1)?.trim() ?: return false
        return PLACE.containsMatchIn(body) && readWhen(body, now).let {
            !it.unsure && it.date == null && it.time == null && it.inSeconds == null
        }
    }

    /** What may end a sentence. "Tomorrow at 3pm?" must still mean 3 pm. */
    private const val END_MARKS = " .!?;:,\u2026"

    private val POLITE = Regex("^(hey atlas[,!]? )?(please |can you |could you |would you )?", RegexOption.IGNORE_CASE)

    /** What [text] asks for, or null when it asks for nothing of this kind. */
    fun parse(text: String?, now: LocalDateTime): Command? {
        val said = text.orEmpty().trim().replace(Regex("\\s+"), " ")
            .replace(POLITE, "").trimEnd { it in END_MARKS }
        if (said.isEmpty()) return null
        return briefing(said) ?: queries(said, now) ?: lists(said) ?: cancel(said)
            ?: reminder(said, now) ?: event(said, now)
    }

    // ------------------------------------------------------ the briefing ----

    private val BRIEF_NOW = Regex(
        "^(give me |show me |what(?:'s| is) )?(my |the )?(morning )?(briefing|brief me)( for today)?\\??$|^brief me\\??$",
        RegexOption.IGNORE_CASE,
    )
    private val BRIEF_SET = Regex(
        "^(turn on |turn off |start |stop |switch on |switch off )(?:the |my )?(?:morning |daily )?briefing(?: at (.+))?$" +
            "|^(?:send me |give me )?(?:a |the |my )?(?:morning |daily )briefing (?:every day )?at (.+)$",
        RegexOption.IGNORE_CASE,
    )

    private fun briefing(said: String): Command? {
        if (BRIEF_NOW.matches(said)) return Command.Brief
        val m = BRIEF_SET.matchEntire(said) ?: return null
        val verb = m.groupValues[1].trim().lowercase()
        val timeText = m.groupValues[2].ifEmpty { m.groupValues[3] }
        val time = if (timeText.isEmpty()) null
        else clockTime(timeText.trim(), morning = true) ?: return Command.Refuse(UNSURE)
        val off = verb == "turn off" || verb == "stop" || verb == "switch off"
        return Command.SetBriefing(!off, time)
    }

    // ----------------------------------------------------------- queries ----

    private val SHOW_REMINDERS = Regex(
        "^(what are|show me|show|list|read( me)?) (my|the|all my) reminders\\??$|^(do i have )?any reminders\\??$",
        RegexOption.IGNORE_CASE,
    )
    private val SHOW_DAY = Regex(
        "^(?:what(?:'s| is| do i have)|do i have anything|show me|show|read me)" +
            "(?: on)?(?: my calendar| my schedule| planned| coming up)?(?: for| on)? " +
            "(today|tonight|tomorrow|this week|the next week|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\\??$" +
            "|^(?:what(?:'s| is) )?(?:on )?my (?:calendar|schedule)\\??$",
        RegexOption.IGNORE_CASE,
    )

    private fun queries(said: String, now: LocalDateTime): Command? {
        if (SHOW_REMINDERS.matches(said)) return Command.ShowReminders
        val m = SHOW_DAY.matchEntire(said) ?: return null
        val today = now.toLocalDate()
        return when (val word = m.groupValues[1].lowercase()) {
            "" -> Command.ShowDay(today, 7)
            "today", "tonight" -> Command.ShowDay(today, 1)
            "tomorrow" -> Command.ShowDay(today.plusDays(1), 1)
            "this week", "the next week" -> Command.ShowDay(today, 7)
            else -> Command.ShowDay(nextWeekday(today, weekday(word) ?: return null, includeToday = true), 1)
        }
    }

    // ------------------------------------------------------------- lists ----

    private const val LIST_NAME = "([a-z][a-z' -]{0,30}?)"
    private val ADD_ITEMS = Regex(
        "^(?:add|put) (.+?) (?:to|on|onto) (?:my |the )?(?:$LIST_NAME )?list$", RegexOption.IGNORE_CASE,
    )
    private val REMOVE_ITEM = Regex(
        "^(?:remove|delete|cross off|tick off|check off|take) (.+?) (?:from|off|on) (?:my |the )?(?:$LIST_NAME )?list$" +
            "|^(?:cross|tick|check) (.+?) off (?:my |the )?(?:$LIST_NAME )?list$",
        RegexOption.IGNORE_CASE,
    )
    private val SHOW_LIST = Regex(
        "^(?:what(?:'s| is) on|show me|show|read( me)?) (?:my |the )(?:$LIST_NAME )?list\\??$",
        RegexOption.IGNORE_CASE,
    )

    /** "shopping" from "my shopping list"; "to-do" for a list with no name. */
    fun listName(raw: String): String {
        val name = raw.trim().lowercase()
        return if (name.isEmpty() || name == "to do" || name == "todo" || name == "to-do") "to-do" else name
    }

    private fun lists(said: String): Command? {
        ADD_ITEMS.matchEntire(said)?.let { m ->
            val items = m.groupValues[1].split(Regex(",\\s*(?:and )?| and ", RegexOption.IGNORE_CASE))
                .map { it.trim() }.filter { it.isNotEmpty() }
            if (items.isEmpty()) return null
            return Command.AddItems(listName(m.groupValues[2]), items)
        }
        REMOVE_ITEM.matchEntire(said)?.let { m ->
            val text = m.groupValues[1].ifEmpty { m.groupValues[3] }
            val list = m.groupValues[2].ifEmpty { m.groupValues[4] }
            return Command.RemoveItem(listName(list), text.trim())
        }
        SHOW_LIST.matchEntire(said)?.let { m -> return Command.ShowList(listName(m.groupValues[2])) }
        return null
    }

    // ------------------------------------------------------------ cancel ----

    private val CANCEL_REMINDER = Regex(
        "^(?:cancel|delete|remove|stop) (?:my |the )?reminder (?:to |about |for )(.+)$" +
            "|^(?:cancel|delete|remove|stop) (?:my |the )?(.+?) reminder$",
        RegexOption.IGNORE_CASE,
    )
    private val CANCEL_EVENT = Regex(
        "^(?:cancel|delete|remove|take) (.+?) (?:from|off) (?:my |the )calendar$", RegexOption.IGNORE_CASE,
    )

    private fun cancel(said: String): Command? {
        CANCEL_REMINDER.matchEntire(said)?.let { m ->
            val words = m.groupValues[1].ifEmpty { m.groupValues[2] }.trim()
            // "Remove the reminder" names none, so none is guessed at.
            if (words.lowercase() in setOf("the", "my", "a", "that", "this")) return null
            return Command.Cancel(words, fromCalendar = false)
        }
        CANCEL_EVENT.matchEntire(said)?.let { m ->
            return Command.Cancel(m.groupValues[1].removePrefix("the ").trim(), fromCalendar = true)
        }
        return null
    }

    // --------------------------------------------- reminders and events ----

    private val REMIND = Regex(
        "^(?:remind me|set (?:a|me a) reminder)\\b(.*)$", RegexOption.IGNORE_CASE,
    )

    private fun reminder(said: String, now: LocalDateTime): Command? {
        val body = REMIND.matchEntire(said)?.groupValues?.get(1)?.trim() ?: return null
        if (isPlaceReminder(said, now)) return null
        val found = readWhen(body, now)
        if (found.unsure) return Command.Refuse(found.why)
        val text = tidy(found.rest)
        if (found.date == null && found.time == null && found.inSeconds == null) return Command.Refuse(NO_TIME)
        if (text.isEmpty()) return Command.Refuse(NOTHING_TO_DO)
        val at = found.moment(now) ?: return Command.Refuse(PASSED)
        return Command.AddReminder(text, at, found.repeat)
    }

    private val TO_CALENDAR = Regex(
        "^(?:add|put) (.+?) (?:to|on|in|into) (?:my |the )calendar(.*)$", RegexOption.IGNORE_CASE,
    )
    private val SCHEDULE = Regex("^(?:schedule|new (?:calendar )?event:?) (.+)$", RegexOption.IGNORE_CASE)

    private fun event(said: String, now: LocalDateTime): Command? {
        val body = TO_CALENDAR.matchEntire(said)?.let { m -> (m.groupValues[1] + " " + m.groupValues[2]).trim() }
            ?: SCHEDULE.matchEntire(said)?.groupValues?.get(1)?.trim()
            ?: return null
        val found = readWhen(body, now)
        if (found.unsure) return Command.Refuse(found.why)
        val title = tidy(found.rest)
        if (found.date == null && found.time == null) return Command.Refuse(NO_TIME)
        if (title.isEmpty()) return Command.Refuse(NOTHING_TO_DO)
        val today = now.toLocalDate()
        val date = found.date ?: run {
            val at = found.time!!.resolve(today, now)
            if (LocalDateTime.of(today, at) > now) today else today.plusDays(1)
        }
        if (date < today) return Command.Refuse(PASSED)
        return Command.AddEvent(title, date, found.time?.resolve(date, now), found.repeat)
    }

    private fun tidy(rest: String): String = rest.trim()
        .replace(Regex("^(?:to|that|about|for|of)\\b\\s*", RegexOption.IGNORE_CASE), "")
        .replace(Regex("\\s+(?:on|at|by|in)$", RegexOption.IGNORE_CASE), "")
        .replace(Regex("^(?:on|at|by)\\s+(?=$)", RegexOption.IGNORE_CASE), "")
        .trim(' ', ',', ':', '-')

    // ------------------------------------------------------ days and times ----

    /** A time of day as said. [half]: "am", "pm" or "" when neither was said. */
    data class SaidTime(val hour: Int, val minute: Int, val half: String) {
        /**
         * With no "am" or "pm": the daytime one (7 to noon as said, else the
         * afternoon). Today, the next one still to come, unless it repeats.
         */
        fun resolve(date: LocalDate, now: LocalDateTime, repeating: Boolean = false): LocalTime {
            if (half == "pm") return LocalTime.of(hour % 12 + 12, minute)
            if (half == "am") return LocalTime.of(hour % 12, minute)
            if (hour == 0 || hour > 12) return LocalTime.of(hour % 24, minute)
            val day = if (hour in 7..11) hour else if (hour == 12) 12 else hour + 12
            val usual = LocalTime.of(day, minute)
            if (repeating || date != now.toLocalDate() || usual > now.toLocalTime()) return usual
            val late = LocalTime.of(hour % 12 + 12, minute)
            return if (late > now.toLocalTime()) late else usual
        }
    }

    data class Found(
        val date: LocalDate?,
        val time: SaidTime?,
        val inSeconds: Long?,
        val repeat: MyDay.Repeat,
        val rest: String,
        val unsure: Boolean,
        /** What to say when [unsure]. */
        val why: String = UNSURE,
    ) {
        /** The moment a reminder is due, or null when it has passed. A day with no time is 9 in the morning. */
        fun moment(now: LocalDateTime): LocalDateTime? {
            if (inSeconds != null) return now.plusSeconds(inSeconds).withNano(0)
            val today = now.toLocalDate()
            val day = date ?: today
            val at = time?.resolve(day, now, repeat != MyDay.Repeat.NONE) ?: LocalTime.of(9, 0)
            var moment = LocalDateTime.of(day, at)
            if (repeat == MyDay.Repeat.WEEKDAYS) {
                while (moment <= now || moment.dayOfWeek.value > 5) moment = moment.plusDays(1)
                return moment
            }
            if (moment > now) return moment
            // No day was said, so it is the next time the clock shows that.
            if (date == null || repeat != MyDay.Repeat.NONE) {
                moment = when (repeat) {
                    MyDay.Repeat.WEEKLY -> moment.plusWeeks(1)
                    MyDay.Repeat.MONTHLY -> moment.plusMonths(1)
                    MyDay.Repeat.YEARLY -> moment.plusYears(1)
                    else -> moment.plusDays(1)
                }
                return moment
            }
            return null
        }
    }

    private const val DAY = "monday|tuesday|wednesday|thursday|friday|saturday|sunday"
    private const val MONTH =
        "january|february|march|april|may|june|july|august|september|october|november|december|" +
            "jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec"

    private fun weekday(word: String): DayOfWeek? =
        DayOfWeek.entries.firstOrNull { it.name.equals(word, ignoreCase = true) }

    private fun month(word: String): Month? =
        Month.entries.firstOrNull { it.name.startsWith(word.uppercase().take(3)) }

    private fun nextWeekday(today: LocalDate, day: DayOfWeek, includeToday: Boolean): LocalDate {
        var ahead = (day.value - today.dayOfWeek.value + 7) % 7
        if (ahead == 0 && !includeToday) ahead = 7
        return today.plusDays(ahead.toLong())
    }

    private val WORD_NUMBERS = mapOf(
        "a" to 1, "an" to 1, "one" to 1, "two" to 2, "three" to 3, "four" to 4, "five" to 5, "six" to 6,
        "seven" to 7, "eight" to 8, "nine" to 9, "ten" to 10, "fifteen" to 15, "twenty" to 20, "thirty" to 30,
        "forty five" to 45, "forty-five" to 45, "sixty" to 60,
    )
    private val NUMBER = "(\\d{1,3}|" + WORD_NUMBERS.keys.sortedByDescending { it.length }.joinToString("|") + ")"

    private fun number(word: String): Int? = word.toIntOrNull() ?: WORD_NUMBERS[word.lowercase()]

    /** A clock time on its own ("7", "7:30 pm", "noon"). [morning]: an unmarked hour is a morning one. */
    fun clockTime(text: String, morning: Boolean = false): LocalTime? {
        val t = text.lowercase().replace(".", "").trim()
        if (t == "noon" || t == "midday") return LocalTime.of(12, 0)
        if (t == "midnight") return LocalTime.of(0, 0)
        val m = Regex("^(\\d{1,2})(?::(\\d{2}))? ?(am|pm)?$").matchEntire(t) ?: return null
        val hour = m.groupValues[1].toInt()
        val minute = m.groupValues[2].ifEmpty { "0" }.toInt()
        val half = m.groupValues[3]
        if (minute > 59 || hour > 23 || (half.isNotEmpty() && hour !in 1..12)) return null
        return when {
            half == "pm" -> LocalTime.of(hour % 12 + 12, minute)
            half == "am" -> LocalTime.of(hour % 12, minute)
            morning || hour > 12 || hour == 0 -> LocalTime.of(hour, minute)
            hour in 7..12 -> LocalTime.of(hour, minute)
            else -> LocalTime.of(hour + 12, minute)
        }
    }

    /**
     * Takes the day, time and repeat words out of [body]; what is left is the
     * thing itself. The words "to ..." after a time keep their own numbers:
     * only phrases that are clearly a day or time are taken.
     */
    fun readWhen(body: String, now: LocalDateTime): Found {
        var rest = " $body "
        var date: LocalDate? = null
        var time: SaidTime? = null
        var inSeconds: Long? = null
        var repeat = MyDay.Repeat.NONE
        var unsure = false
        var partOfDay: Int? = null
        var why = UNSURE
        val today = now.toLocalDate()

        fun take(pattern: String, use: (MatchResult) -> Boolean) {
            val m = Regex("(?<=\\s)(?:$pattern)(?:[.?!;:\u2026]+(?=\\s))?(?=[\\s,])", RegexOption.IGNORE_CASE).find(rest) ?: return
            if (use(m)) rest = rest.removeRange(m.range)
        }

        fun setDate(found: LocalDate?): Boolean {
            if (found == null || date != null) {
                unsure = true
                return false
            }
            date = found
            return true
        }

        fun dated(month: Month?, day: Int, year: Int?): LocalDate? {
            if (month == null) return null
            val first = runCatching { LocalDate.of(year ?: today.year, month, day) }.getOrNull() ?: return null
            return if (year == null && first < today) first.plusYears(1) else first
        }

        // Things this cannot read for certain.
        if (Regex(
                "\\b(every other|fortnight|weekends?|next week ?end|end of (the )?(day|week|month|year)|" +
                    "later|soon|in a bit|in a while|sometime|some day|someday|every \\d+|every (two|three|four|few)|" +
                    // Times said in ways these rules do not work out.
                    "around|roughly|approximately|\\d{1,2}ish|(half|quarter) (past|to)|\\d{1,2} (to|past) \\d{1,2}|" +
                    "at (one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)|lunch ?time|" +
                    "(before|after) (work|lunch|dinner|breakfast|school)|\\d{1,2}/\\d{1,2})\\b",
                RegexOption.IGNORE_CASE,
            ).containsMatchIn(rest)
        ) {
            unsure = true
        }

        // Repeats.
        take("every weekday|on weekdays|each weekday") { repeat = MyDay.Repeat.WEEKDAYS; true }
        take("(?:every|each) ($DAY)s?") {
            repeat = MyDay.Repeat.WEEKLY
            setDate(nextWeekday(today, weekday(it.groupValues[1])!!, includeToday = true))
        }
        take("every day|daily|each day") { repeat = MyDay.Repeat.DAILY; true }
        take("every (morning|afternoon|evening|night)") {
            repeat = MyDay.Repeat.DAILY
            partOfDay = partHour(it.groupValues[1])
            true
        }
        take("every week|weekly") { repeat = MyDay.Repeat.WEEKLY; true }
        take("every month|monthly") { repeat = MyDay.Repeat.MONTHLY; true }
        take("every year|yearly|annually") { repeat = MyDay.Repeat.YEARLY; true }

        // "in 20 minutes", "in 3 days".
        take("in $NUMBER (seconds?|secs?|minutes?|mins?|hours?|hrs?)") {
            val n = number(it.groupValues[1]) ?: return@take false
            val unit = it.groupValues[2].lowercase()
            val size = when {
                unit.startsWith("s") -> 1L
                unit.startsWith("m") -> 60L
                else -> 3600L
            }
            inSeconds = n * size
            true
        }
        take("in half an hour") { inSeconds = 1800L; true }
        take("in $NUMBER (days?|weeks?|months?)") {
            val n = number(it.groupValues[1])?.toLong() ?: return@take false
            val unit = it.groupValues[2].lowercase()
            setDate(
                when {
                    unit.startsWith("d") -> today.plusDays(n)
                    unit.startsWith("w") -> today.plusWeeks(n)
                    else -> today.plusMonths(n)
                },
            )
        }

        // Named days.
        take("(?:the )?day after tomorrow") { setDate(today.plusDays(2)) }
        take("tomorrow (morning|afternoon|evening|night)") {
            partOfDay = partHour(it.groupValues[1])
            setDate(today.plusDays(1))
        }
        take("tomorrow") { setDate(today.plusDays(1)) }
        take("this (morning|afternoon|evening)") {
            partOfDay = partHour(it.groupValues[1])
            setDate(today)
        }
        take("tonight") { partOfDay = 20; setDate(today) }
        take("today") { setDate(today) }
        take("next week") { setDate(today.plusWeeks(1)) }
        take("next month") { setDate(today.plusMonths(1)) }
        take("(?:on |this |next )?($DAY)(?: (morning|afternoon|evening|night))?") {
            if (it.groupValues[2].isNotEmpty()) partOfDay = partHour(it.groupValues[2])
            setDate(nextWeekday(today, weekday(it.groupValues[1])!!, includeToday = false))
        }
        take("(?:on )?($MONTH)\\.? (\\d{1,2})(?:st|nd|rd|th)?(?:,? (20\\d\\d))?") {
            setDate(dated(month(it.groupValues[1]), it.groupValues[2].toInt(), it.groupValues[3].toIntOrNull()))
        }
        take("(?:on )?(?:the )?(\\d{1,2})(?:st|nd|rd|th)? (?:of )?($MONTH)(?:,? (20\\d\\d))?") {
            setDate(dated(month(it.groupValues[2]), it.groupValues[1].toInt(), it.groupValues[3].toIntOrNull()))
        }
        take("on the (\\d{1,2})(?:st|nd|rd|th)") {
            val day = it.groupValues[1].toInt()
            var found: LocalDate? = null
            for (ahead in 0L..12L) {
                val m = today.plusMonths(ahead)
                val d = runCatching { m.withDayOfMonth(day) }.getOrNull() ?: continue
                if (d >= today) { found = d; break }
            }
            setDate(found)
        }

        // Times of day.
        take("(?:at |by )?(noon|midday|midnight)") {
            time = SaidTime(if (it.groupValues[1].lowercase() == "midnight") 0 else 12, 0, "")
            true
        }
        if (time == null) {
            take("(?:at |by )(\\d{1,2})(?::(\\d{2}))? ?(a\\.?m\\.?|p\\.?m\\.?|o'clock)?") {
                time = said(it.groupValues[1], it.groupValues[2], it.groupValues[3])
                if (time == null) unsure = true
                time != null
            }
        }
        if (time == null) {
            take("(\\d{1,2})(?::(\\d{2}))? ?(a\\.?m\\.?|p\\.?m\\.?)") {
                time = said(it.groupValues[1], it.groupValues[2], it.groupValues[3])
                if (time == null) unsure = true
                time != null
            }
        }
        take("(?:in the |at )?(morning|afternoon|evening|night)") {
            val word = it.groupValues[1].lowercase()
            if (!it.value.contains("the ", true) && !it.value.startsWith("at ", true)) return@take false
            partOfDay = partHour(word)
            true
        }
        val part = partOfDay
        if (part != null) {
            val t = time
            // "Tonight at 12" (or at 1) is not noon or 1 pm, and which day's
            // midnight is meant is not clear: refused, never guessed.
            val twelve = t != null && t.hour == 12 && part != 15
            val midnight = t != null && t.hour == 0 && part >= 18
            val smallHours = t != null && t.half.isEmpty() && t.hour in 1..4 && part >= 20
            if (twelve || midnight || smallHours) {
                unsure = true
                why = TWELVE
            }
            time = when {
                t == null -> SaidTime(part, 0, if (part >= 12) "pm" else "am")
                t.half.isNotEmpty() || t.hour !in 1..12 -> t
                else -> t.copy(half = if (part >= 12) "pm" else "am")
            }
        }
        // "in 20 minutes" and a day or clock time at once is not clear.
        if (inSeconds != null && (date != null || time != null || repeat != MyDay.Repeat.NONE)) unsure = true
        return Found(date, time, inSeconds, repeat, rest.replace(Regex("\\s+"), " ").trim(), unsure, why)
    }

    private fun partHour(word: String): Int = when (word.lowercase()) {
        "morning" -> 9
        "afternoon" -> 15
        "evening" -> 18
        else -> 21
    }

    private fun said(hour: String, minute: String, half: String): SaidTime? {
        val h = hour.toInt()
        val m = minute.ifEmpty { "0" }.toInt()
        val mark = half.lowercase().replace(".", "").let { if (it == "am" || it == "pm") it else "" }
        if (h > 23 || m > 59 || (mark.isNotEmpty() && h !in 1..12)) return null
        return SaidTime(h, m, mark)
    }
}
