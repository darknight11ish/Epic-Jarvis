package com.jarvis.client.offline

import java.time.LocalDateTime

/** What is added after "I'll remind you ...", so it says where the reminder lives. */
object PhoneDayReminderWords {
    const val SHORT = " The Clock app can't hold a day, so Atlas is keeping this one on this phone."
    const val WHERE = " See or delete it with the My day button in Settings."
    const val NO_RING =
        " Notifications are off for Atlas, so it can't ring until you allow them in your phone's settings."

    const val AM_OR_PM = "Morning or evening? Say it again with AM or PM. Nothing was set."

    fun todayOrNextWeek(day: String) =
        "Today is $day. Say it again with \"today\" or \"next $day\". Nothing was set."

    fun kept(canRing: Boolean): String = SHORT + WHERE + (if (canRing) "" else NO_RING)
}

/**
 * The reminders the phone's Clock app cannot carry, while the PC cannot be
 * reached (2026-12-30, the owner: "have Atlas fill in the capability gaps
 * where it makes sense").
 *
 * WHY. The Clock app sets an alarm by time of day only. [PhoneTools] read
 * "remind me to call Sam on Friday at 3 pm" as an alarm at 3 pm TODAY. So a
 * reminder for another day, or a repeating one, is kept by Atlas itself
 * ([MyDay]).
 *
 * THE RULE. A day, time or repeat counts only when it stands at the START or
 * the END of the sentence. The task in between is never cut or changed, so
 * "read the daily report at 3 pm" stays one report, today. A day mentioned
 * any other way that looks like it says WHEN is refused in words: never
 * guessed, never rung today.
 *
 * Pure Kotlin: `PhoneDayReminderTest` runs it on a plain JVM.
 */
object PhoneDayReminder {

    /**
     * What Atlas's own reminders should do with [text]: an
     * [MyDayWords.Command.AddReminder] to keep, or a
     * [MyDayWords.Command.Refuse] to say. Null leaves [text] to everything that
     * handled it before ([PhoneTools], or the PC once it is back).
     */
    fun read(text: String?, now: LocalDateTime): MyDayWords.Command? {
        val said = PhoneTools.clean(text)
        val body = REMIND.matchEntire(said)?.groupValues?.get(1)?.trim() ?: return null
        val clock = PhoneTools.parse(said, now.toLocalTime())
        // A length from now is right whatever day words the task holds.
        if (clock is PhoneTools.Action.Timer) return null
        if (MyDayWords.isPlaceReminder(said, now)) return null

        val parts = split(body)
        val dated = parts.pieces.filter { !TIME_ONLY.matches(it) }
        val unclear = MARKS.containsMatchIn(parts.task)
        if (dated.isEmpty()) return if (unclear) refuse(MyDayWords.UNSURE) else null

        val days = dated.count { !PART_OF_TODAY.matches(it) }
        // "3.30" is read as "3:30": the reader of days knows only the colon.
        val whenWords = DOTTED.replace(parts.pieces.joinToString(" "), "$1:$2")
        val dangling = DANGLING.containsMatchIn(parts.task) && !PHRASAL.containsMatchIn(parts.task)
        if (unclear || days > 1 || parts.pieces.size - dated.size > 1 || parts.forAtEnd || dangling ||
            TIME.containsMatchIn(parts.task) ||
            MIDNIGHT.containsMatchIn(whenWords)
        ) {
            return refuse(MyDayWords.UNSURE)
        }
        // "Tomorrow at 6": the Clock reads morning, My day reads evening.
        if (TOMORROW.containsMatchIn(whenWords) && EARLY_NO_AM_PM.containsMatchIn(whenWords)) {
            return refuse(PhoneDayReminderWords.AM_OR_PM)
        }

        val command = MyDayWords.parse("remind me to $PLACEHOLDER $whenWords", now)
        val read = command as? MyDayWords.Command.AddReminder
            ?: return command as? MyDayWords.Command.Refuse ?: refuse(MyDayWords.UNSURE)
        // Anything left over means part of the "when" was not understood.
        if (read.text != PLACEHOLDER) return refuse(MyDayWords.UNSURE)
        // "On Friday", said on a Friday before that time: today or next week?
        val today = now.dayOfWeek.name.lowercase().replaceFirstChar { it.uppercase() }
        if (read.repeat == MyDay.Repeat.NONE &&
            Regex("^(?:on |for |this |on this )?$today\\b", RegexOption.IGNORE_CASE).let { r ->
                dated.any { r.containsMatchIn(it) }
            } &&
            read.at.toLocalTime().isAfter(now.toLocalTime())
        ) {
            return refuse(PhoneDayReminderWords.todayOrNextWeek(today))
        }
        if (parts.task.isBlank()) return refuse(MyDayWords.UNSURE)
        // "Today", or "tomorrow at 7" said in the evening: the Clock alarm is
        // that very moment.
        if (clock is PhoneTools.Action.Alarm && read.repeat == MyDay.Repeat.NONE) {
            val day = if (clock.tomorrow) now.toLocalDate().plusDays(1) else now.toLocalDate()
            if (read.at == day.atTime(clock.hour, clock.minute)) return null
        }
        return read.copy(text = parts.task)
    }

    private fun refuse(line: String) = MyDayWords.Command.Refuse(line)

    /** [forAtEnd]: "buy tickets for Friday", where the day may be the task's. */
    private data class Parts(val pieces: List<String>, val task: String, val forAtEnd: Boolean)

    /** Takes day, time and repeat phrases off the two ends of [body]. */
    private fun split(body: String): Parts {
        val front = mutableListOf<String>()
        val back = mutableListOf<String>()
        var rest = PLEASE.replace(body.trim(' ', ',', '.', '!'), "")
        // "Thanks" or "ok" is dropped only after a day or time, never from a task.
        THANKS.find(rest)?.let { m ->
            val before = rest.substring(0, m.range.first).trimEnd(' ', ',', '.')
            if (TRAILING.containsMatchIn(before)) rest = before
        }
        while (true) {
            val m = LEADING.find(rest) ?: break
            front += m.groupValues[1]
            rest = rest.substring(m.range.last + 1).trimStart(' ', ',')
        }
        rest = rest.replace(Regex("^(?:to|that|about)\\s+", RegexOption.IGNORE_CASE), "")
        while (true) {
            val m = TRAILING.find(rest) ?: break
            back.add(0, m.groupValues[1])
            rest = rest.substring(0, m.range.first).trimEnd(' ', ',', '.')
        }
        // "set a reminder for Friday at 3 to call Sam": the "to" came after.
        rest = rest.replace(Regex("^(?:to|that)\\s+", RegexOption.IGNORE_CASE), "")
        return Parts(front + back, rest.trim(), back.any { it.startsWith("for ", ignoreCase = true) })
    }

    /**
     * Whether [text] names a day, date or repeat that an alarm "today or
     * tomorrow" would get wrong: nothing like that is offered as an alarm.
     */
    fun namesAnotherDay(text: String): Boolean = MARKS.containsMatchIn(text) || OTHER_DAY.containsMatchIn(text)

    private const val PLACEHOLDER = "zzz"

    private val REMIND = Regex("^(?:remind me|set (?:a|me a) reminder)\\b(.*)$", RegexOption.IGNORE_CASE)

    private const val DAYS = "(?:mon|tues|wednes|thurs|fri|satur|sun)day"
    private const val SHORT_DAYS = "(?:mon|tue|tues|wed|thu|thur|thurs|fri|sat)"
    private const val MONTHS =
        "(?:january|february|march|april|may|june|july|august|september|october|november|december)"
    private const val ORDINAL = "(?:\\d{1,2}(?:st|nd|rd|th)|first|second|third|fourth|fifth|sixth|seventh|" +
        "eighth|ninth|tenth|eleventh|twelfth|[a-z]+teenth|twentieth|thirtieth|twenty[- ][a-z]+|thirty[- ]first)"
    private const val PART = "(?: (?:morning|afternoon|evening|night))?"
    private const val COUNT = "(?:\\d+|a|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
    private const val SHORT_MONTHS = "(?:jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)"

    private const val CLOCK = "(?:(?:at )?\\d{1,2}(?:[:.]\\d{2})? ?(?:a\\.?m\\.?|p\\.?m\\.?)|" +
        "at \\d{1,2}(?:[:.]\\d{2})?(?: o'?clock)?(?: in the (?:morning|afternoon|evening)| at night)?|" +
        "at (?:noon|midday|midnight))"

    private const val DAY_PHRASE =
        "(?:(?:on |for )?(?:the )?day after tomorrow|(?:for )?(?:today|tomorrow|tonight)$PART|" +
            "this (?:morning|afternoon|evening)|(?:on |for )?(?:next |this )?$DAYS$PART|" +
            "(?:on |for )?$MONTHS (?:the )?\\d{1,2}(?:st|nd|rd|th)?(?:,? \\d{4})?|" +
            "(?:on |for )?(?:the )?\\d{1,2}(?:st|nd|rd|th)? (?:of )?$MONTHS(?: \\d{4})?|" +
            "in $COUNT (?:days?|weeks?)|" +
            "every (?:day|week|month|year|morning|afternoon|evening|night|weekday|$DAYS)|daily|weekly|monthly)"

    private const val PIECE = "(?:$CLOCK|$DAY_PHRASE)"

    private val LEADING = Regex("^($PIECE)(?=[\\s,.]|$)", RegexOption.IGNORE_CASE)
    private val TRAILING = Regex("(?:^|(?<=[\\s,]))($PIECE)$", RegexOption.IGNORE_CASE)
    private val TIME_ONLY = Regex(CLOCK, RegexOption.IGNORE_CASE)
    private val PART_OF_TODAY = Regex("(?:for )?(?:today|tonight)$PART|this (?:morning|afternoon|evening)", RegexOption.IGNORE_CASE)
    private val TIME = Regex("\\b(?:at \\d{1,2}\\b|\\d{1,2}(?::\\d{2})? ?[ap]\\.?m\\b)", RegexOption.IGNORE_CASE)
    private val MIDNIGHT = Regex("\\bmidnight\\b", RegexOption.IGNORE_CASE)
    private val TOMORROW = Regex("\\btomorrow\\b(?! (?:morning|afternoon|evening|night))", RegexOption.IGNORE_CASE)
    private val EARLY_NO_AM_PM = Regex("\\bat [1-6](?::\\d{2})?(?: o'?clock)?(?! ?(?:\\d|:|a\\.?m|p\\.?m| in the| at night))\\b", RegexOption.IGNORE_CASE)
    private val PLEASE = Regex("[\\s,]+please$", RegexOption.IGNORE_CASE)
    private val THANKS = Regex("[\\s,]+(?:thanks|thank you|okay|ok)$", RegexOption.IGNORE_CASE)
    private val DOTTED = Regex("(\\d)\\.(\\d{2})")

    /** "Log in", "turn the oven on": the last word belongs to the verb. */
    private val PHRASAL = Regex(
        "\\b(?:log|sign|check|clock|turn|switch|plug)(?: [\\w']+){0,3} (?:in|on)$",
        RegexOption.IGNORE_CASE,
    )

    /** A word that shows the day taken off the end belonged to the task. */
    private val DANGLING = Regex(
        "\\b(?:a|an|the|his|her|their|my|our|your|about|by|of|for|from|before|after|until|till|through|" +
            "and|or|with|to|on|at|in|last|every|each|no|than|what'?s|do|does|is|are)$",
        RegexOption.IGNORE_CASE,
    )

    /** Words still in the task that say WHEN in a way not read above. */
    private val MARKS = Regex(
        "\\b(?:(?:on|next|every|each|this|coming) (?:$DAYS|$SHORT_DAYS)s?(?!['’\\w])|" +
            "(?:mondays|tuesdays|wednesdays|thursdays|fridays|saturdays|sundays|weekdays)|" +
            "(?:on|at|next|this|every|over|coming) (?:the )?weekends?|" +
            "on the (?:\\d{1,2}|$ORDINAL)(?=$|[\\s,]+(?:at|to)\\b)|^the \\d{1,2}(?:st|nd|rd|th)\\b|" +
            "the \\d{1,2}(?:st|nd|rd|th)$|$MONTHS $ORDINAL$|(?:in|next) $MONTHS$|" +
            "(?<!about )next (?:week|month|year)$|in (?:$COUNT|a couple(?: of)?|a few) (?:days?|weeks?|months?|years?|fortnight)|" +
            "(?:days?|weeks?|months?) (?:from|after) (?:now|today|tomorrow|$DAYS)|day after tomorrow|fortnight|" +
            "a week(?: today| tomorrow)?$|$COUNT weeks$|$DAYS week$|end of (?:the )?(?:week|month|year)$|" +
            "later (?:in the|this) week|this coming \\w+|" +
            "(?:every|each) (?:other|\\d+|two|three|second|hour|day|week|month|year|morning|afternoon|evening|night|weekday)|" +
            "in the (?:mornings|afternoons|evenings)|(?:once|twice|\\d+ times) a (?:day|week)|hourly|nightly|" +
            "(?:on|at) (?:christmas|new year'?s?(?: day| eve)?|halloween|easter|valentine'?s?(?: day)?|thanksgiving|my birthday)$|" +
            "$DAYS (?:through|thru|and|or) |(?:through|thru|or|and) (?:on |next )?$DAYS(?!['’])|on $DAYS(?!['’\\w])|" +
            "on \\d{1,2}/\\d{1,2}(?:/\\d{2,4})?|" +
            "on (?:$SHORT_MONTHS\\.? \\d{1,2}(?:st|nd|rd|th)?|\\d{1,2}(?:st|nd|rd|th)? $SHORT_MONTHS)|" +
            "weeks? today|the week after|$DAYS after next|$DAYS \\d{1,2}(?:st|nd|rd|th)|next week sometime|" +
            "every single|(?:$DAYS|$MONTHS \\d{1,2}(?:st|nd|rd|th)?) about)\\b",
        RegexOption.IGNORE_CASE,
    )

    private val OTHER_DAY = Regex(
        "\\b(?:$DAYS|$MONTHS \\d{1,2}|\\d{1,2}(?:st|nd|rd|th)? (?:of )?$MONTHS|" +
            "every (?:day|week|month|year|morning|afternoon|evening|night|weekday)|daily|weekly|monthly|yearly)\\b",
        RegexOption.IGNORE_CASE,
    )
}
