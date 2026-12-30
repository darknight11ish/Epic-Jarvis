package com.jarvis.client.offline

import java.time.LocalDateTime

/** What is added after "I'll remind you ...", so it says where the reminder lives. */
object PhoneDayReminderWords {
    const val SHORT = " The Clock app can't hold a day, so Atlas is keeping this one."
    const val TO_PC = " Your PC gets a copy when it's back."
    const val PHONE_ONLY = " It stays on this phone."
    const val WHERE = " See or delete it in My day."
    const val NO_RING =
        " Notifications are off for Atlas, so it can't ring until you allow them in your phone's settings."

    fun kept(toPc: Boolean, canRing: Boolean): String =
        SHORT + (if (toPc) TO_PC else PHONE_ONLY) + WHERE + (if (canRing) "" else NO_RING)
}

/**
 * The reminders the phone's Clock app cannot carry, while the PC cannot be
 * reached (2026-12-30, the owner: "have Atlas fill in the capability gaps
 * where it makes sense").
 *
 * WHY. The Clock app sets an alarm by time of day only. [PhoneTools] read
 * "remind me to call Sam on Friday at 3 pm" as an alarm at 3 pm TODAY, with
 * "on Friday" left in its label. So a reminder that names a day, a date or a
 * repeat the alarm would get wrong is kept by Atlas itself ([MyDay], which
 * rings it on the right day), and one Atlas cannot read is refused in words.
 *
 * The Clock app still does everything it gets right: lengths ("in 20
 * minutes"), a time with no day, "today", "tonight", and "tomorrow" when the
 * next such time is tomorrow.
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
        val found = MyDayWords.readWhen(body, now)
        // A day word the rules above left in the task was not understood.
        val unread = UNREAD.containsMatchIn(found.rest)
        val command = MyDayWords.parse(said, now)
        val add = command as? MyDayWords.Command.AddReminder

        // The Clock app had nothing: take it only when it is read for certain.
        // Otherwise it stays as before (kept for the PC, which reads more).
        if (clock == null) return add?.takeUnless { unread }

        val dated = unread || found.repeat != MyDay.Repeat.NONE ||
            (found.date != null && found.date != now.toLocalDate())
        if (!dated) return null
        if (unread) return MyDayWords.Command.Refuse(MyDayWords.UNSURE)
        if (add == null) return command as? MyDayWords.Command.Refuse ?: MyDayWords.Command.Refuse(MyDayWords.UNSURE)
        // "Tomorrow at 7", said in the evening: the Clock alarm is that moment.
        if (clock is PhoneTools.Action.Alarm && add.repeat == MyDay.Repeat.NONE) {
            val day = if (clock.tomorrow) now.toLocalDate().plusDays(1) else now.toLocalDate()
            if (add.at == day.atTime(clock.hour, clock.minute)) return null
        }
        return add
    }

    /**
     * Whether [text] names a day, date or repeat that an alarm "today or
     * tomorrow" would get wrong: nothing like that is offered as an alarm.
     */
    fun namesAnotherDay(text: String): Boolean = UNREAD.containsMatchIn(text) || OTHER_DAY.containsMatchIn(text)

    private val REMIND = Regex("^(?:remind me|set (?:a|me a) reminder)\\b(.*)$", RegexOption.IGNORE_CASE)

    private const val DAYS = "(?:mon|tues|wednes|thurs|fri|satur|sun)day"
    private const val MONTHS =
        "(?:january|february|march|april|may|june|july|august|september|october|november|december)"

    private val UNREAD = Regex(
        "\\b(?:(?:on|next|every|each|this|coming) (?:$DAYS|mon|tue|tues|wed|thu|thur|thurs|fri|sat)s?|" +
            "(?:mondays|tuesdays|wednesdays|thursdays|fridays|saturdays|sundays|tues|thurs|fri)|" +
            "(?:on|at|next|this|every|over) (?:the )?weekends?|" +
            "on (?:the )?\\d{1,2}(?:st|nd|rd|th)|on the \\d{1,2}|" +
            "(?:in|next) $MONTHS|next (?:week|month|year)|" +
            "in (?:a|one|two|three|four|a few|a couple of|\\d+) (?:days?|weeks?|months?|years?|fortnight)|" +
            "(?:days?|weeks?|months?) (?:from|after) (?:now|today|tomorrow|$DAYS)|day after|fortnight|" +
            "(?:every|each) (?:other|\\d+|two|three|second)|hourly|nightly|" +
            "on (?:christmas|new year|halloween|easter|my birthday)|" +
            "(?:or|and|to) (?:on |next )?$DAYS|" +
            "\\d{1,2}/\\d{1,2}(?:/\\d{2,4})?)\\b",
        RegexOption.IGNORE_CASE,
    )

    private val OTHER_DAY = Regex(
        "\\b(?:$DAYS|$MONTHS \\d{1,2}|\\d{1,2}(?:st|nd|rd|th)? (?:of )?$MONTHS|" +
            "every (?:day|week|month|year|morning|afternoon|evening|night|weekday)|daily|weekly|monthly|yearly)\\b",
        RegexOption.IGNORE_CASE,
    )
}
