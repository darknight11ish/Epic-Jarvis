package com.jarvis.client.offline

import java.time.LocalTime

/**
 * Timers, alarms, reminders and notes that work on the phone ALONE, while the
 * owner's PC cannot be reached (the owner's choice of 2026-12-14: "phone does
 * as much as it can", built in steps; this is step 2).
 *
 * WHY THE PHONE DOES THESE ITSELF. The PC is Atlas's clock and notebook: a
 * timer or a note asked for while the PC is up is still the PC's (its own
 * tools, its own cards), and this parser is never asked then. With the PC off
 * those tools cannot run, and the phone's small model must not pretend they
 * did. So a plain sentence that asks for one of these four things is read
 * HERE, by fixed rules, with no model in the loop:
 *
 *  - a TIMER or a reminder "in 20 minutes" goes to the phone's own Clock app as
 *    a timer (`AlarmClock.ACTION_SET_TIMER`, at most 24 hours);
 *  - an ALARM or a reminder "at 5 pm" goes to the Clock app as an alarm, which
 *    the Clock app sets by time of day only - so a time more than a day away,
 *    or "tomorrow at 9" said at 8 in the morning, is refused in words instead
 *    of ringing on the wrong day;
 *  - a reminder that names a day, date or repeat the Clock app would get wrong
 *    is kept by Atlas itself instead ([PhoneDayReminder], asked before this);
 *  - a NOTE is kept in a private file on this phone ([PhoneNotes]) and is not
 *    in the PC's notes until it is sent there.
 *
 * Every reply says what really happened: the Clock app was ASKED (the app
 * cannot read back what the Clock app did), or the note was saved on this
 * phone. Nothing here sends anything anywhere.
 *
 * A miss is harmless: the words go on as an ordinary question (to the PC, or
 * to the phone's model with its "I can't do that" rule). A false hit is not,
 * so the patterns are whole sentences.
 *
 * Pure Kotlin, no Android types: `PhoneToolsTest` runs it on a plain JVM, and
 * [PhoneToolsAndroid] turns an [Action] into the Clock app's intent.
 */
object PhoneTools {

    /** What one sentence asks the phone to do. */
    sealed interface Action {
        /** A countdown in the Clock app. [label] is the owner's words, or null. */
        data class Timer(val seconds: Int, val label: String?) : Action

        /** An alarm in the Clock app at [hour]:[minute] (24-hour), [tomorrow] when that is the next time it comes. */
        data class Alarm(val hour: Int, val minute: Int, val label: String?, val tomorrow: Boolean) : Action

        /** Words to keep on this phone. */
        data class Note(val text: String) : Action

        /** "What notes are on this phone?" */
        object ListNotes : Action

        /** It asked for one of these, but the phone cannot do it as asked. [why] is said instead. */
        data class Refuse(val why: String) : Action
    }

    /** The Clock app's own limit for one timer. */
    const val MAX_TIMER_SECONDS = 24 * 60 * 60

    // ---- Words -------------------------------------------------------------

    const val NO_CLOCK =
        "This phone has no clock app that takes timers or alarms from other apps, so nothing was set."

    const val OFF =
        "Phone tools are off, so nothing was set on this phone. Say \"turn on phone tools\" to let " +
            "this phone set timers, alarms, reminders and notes while your PC is off."

    const val TOO_LONG =
        "A timer on this phone can run for 24 hours at most, so nothing was set. Ask again when " +
            "your PC is back, or ask for an alarm at a time of day."

    const val TOO_SHORT = "That timer would be under one second, so nothing was set."

    const val NOT_TOMORROW =
        "This phone's Clock app sets alarms by time of day only, so an alarm for that time " +
            "tomorrow would ring today instead. Nothing was set. Ask again closer to the time, or " +
            "when your PC is back."

    const val PASSED_TODAY =
        "That time has already passed today, so nothing was set. Say \"tomorrow\" if you meant " +
            "tomorrow."

    const val EMPTY_NOTE = "That note had no words in it, so nothing was saved."

    const val NOTES_NONE = "There are no notes kept on this phone."

    /** Said after a timer was handed to the Clock app. */
    fun timerSaid(seconds: Int, label: String?): String =
        "Asked this phone's Clock app for ${timerWords(seconds)}" +
            (label?.let { " (\"$it\")" } ?: "") +
            ". Check your Clock app, since Atlas can't confirm it was set; your PC doesn't know about it."

    /** Said after an alarm was handed to the Clock app. */
    fun alarmSaid(hour: Int, minute: Int, label: String?, tomorrow: Boolean): String =
        "Asked this phone's Clock app for an alarm at ${clockWords(hour, minute)} " +
            (if (tomorrow) "tomorrow" else "today") +
            (label?.let { " (\"$it\")" } ?: "") +
            ". Check your Clock app, since Atlas can't confirm it was set; your PC doesn't know about it."

    /** Said after a note was saved. [kept] is how many are now on the phone. */
    fun noteSaid(text: String, kept: Int): String =
        "Saved on this phone: \"$text\". It isn't in your PC's notes" +
            (if (kept > 1) " yet ($kept notes are kept on this phone)." else " yet.")

    /** The notes kept on this phone, newest last, in one message. */
    fun notesListed(notes: List<String>): String =
        if (notes.isEmpty()) {
            NOTES_NONE
        } else {
            "Notes kept on this phone (not yet in your PC's notes):\n" +
                notes.joinToString("\n") { "- $it" }
        }

    /** "10 minutes", "1 hour 30 minutes", "45 seconds". */
    fun durationWords(seconds: Int): String {
        val h = seconds / 3600
        val m = (seconds % 3600) / 60
        val s = seconds % 60
        val parts = buildList {
            if (h > 0) add("$h hour" + if (h == 1) "" else "s")
            if (m > 0) add("$m minute" + if (m == 1) "" else "s")
            if (s > 0) add("$s second" + if (s == 1) "" else "s")
        }
        return parts.joinToString(" ").ifEmpty { "0 seconds" }
    }

    /** "a 2-minute timer", "an 8-minute timer", "a 1-hour 30-minute timer". */
    fun timerWords(seconds: Int): String {
        val span = durationWords(seconds).replace(Regex("(\\d+) (hour|minute|second)s?"), "$1-$2")
        val number = span.substringBefore('-')
        val article = if (number.startsWith("8") || number == "11" || number == "18") "an" else "a"
        return "$article $span timer"
    }

    /** "7:05 AM", "12:00 PM", "12:30 AM". */
    fun clockWords(hour: Int, minute: Int): String {
        val h12 = when (val h = hour % 12) { 0 -> 12; else -> h }
        val half = if (hour < 12) "AM" else "PM"
        return "$h12:${minute.toString().padStart(2, '0')} $half"
    }

    // ---- Parsing -----------------------------------------------------------

    /**
     * What [text] asks for, or null when it is not one of these sentences.
     * [now] is the phone's own local time, used only to decide whether an
     * alarm time comes today or tomorrow.
     */
    fun parse(text: String?, now: LocalTime): Action? {
        val said = clean(text)
        if (said.isEmpty()) return null
        val low = said.lowercase()
        if (low in LIST_NOTES) return Action.ListNotes
        note(said)?.let { return it }
        reminder(said, now)?.let { return it }
        timer(said)?.let { return it }
        alarm(said, now)?.let { return it }
        return null
    }

    /** Spacing, curly quotes, a wake word, a polite lead, a closing "please" and the last mark taken off. Case is kept for the owner's own words. */
    internal fun clean(text: String?): String {
        var s = text.orEmpty()
            .replace('’', '\'')
            .replace(WHITESPACE, " ")
            .trim()
            .trimEnd { it in END_MARKS }
            .trim()
        s = s.replaceFirst(WAKE, "").trim()
        s = s.replaceFirst(POLITE, "").trim()
        s = s.replaceFirst(POLITE_END, "").trim().trimEnd { it in END_MARKS }.trim()
        return s
    }

    private fun note(said: String): Action? {
        for (p in NOTE_PATTERNS) {
            val m = p.matchEntire(said) ?: continue
            val body = m.groupValues[1].trim().trim('"', '\'').trim()
            return if (body.isEmpty()) Action.Refuse(EMPTY_NOTE) else Action.Note(body)
        }
        return null
    }

    /**
     * "remind me to X in 20 minutes", "remind me in 20 minutes to X", "remind
     * me to X at 5 pm", "remind me at 5 to X", "remind me tomorrow at 9 to X",
     * "remind me to X tomorrow at 9". Every place the sentence could split is
     * tried, so "remind me to put the pie in the oven in 10 minutes" finds the
     * length at the end and keeps "put the pie in the oven" whole.
     */
    private fun reminder(said: String, now: LocalTime): Action? {
        val m = REMIND.matchEntire(said) ?: return null
        val body = m.groupValues[1].trim()
        val low = body.lowercase()
        // The time comes first: "in 20 minutes to X", "at 5 to X", "tomorrow at 9 to X".
        for (joint in TASK_JOINTS) {
            var from = 0
            while (true) {
                val i = low.indexOf(joint, from)
                if (i < 0) break
                val head = body.substring(0, i).trim()
                val task = body.substring(i + joint.length).trim()
                from = i + 1
                if (task.isEmpty()) continue
                val headLow = head.lowercase()
                if (headLow.startsWith("in ")) {
                    duration(head.substring(3))?.let { return timerOrRefuse(it, task) }
                } else {
                    timeOfDay(head.removePrefix("by ").removePrefix("By "))?.let { return alarmOrRefuse(it, task, now) }
                }
            }
        }
        // The task comes first: "to X in 20 minutes", "X at 5", "X tomorrow at 9".
        val rest = body.replaceFirst(TASK_LEAD, "")
        val restLow = rest.lowercase()
        // Left to right, so the longest time wins: "tomorrow at 7 am" before "at 7 am".
        for (i in restLow.indices) {
            if (rest[i] != ' ') continue
            val task = rest.substring(0, i).trim()
            val tail = rest.substring(i + 1).trim()
            val tailLow = tail.lowercase()
            if (task.isEmpty() || tail.isEmpty()) continue
            when {
                tailLow.startsWith("in ") -> duration(tail.substring(3))?.let { return timerOrRefuse(it, task) }
                tailLow.startsWith("at ") || tailLow.startsWith("by ") ->
                    timeOfDay(tail.substring(3))?.let { return alarmOrRefuse(it, task, now) }
                DAY_START.containsMatchIn(tailLow) -> timeOfDay(tail)?.let { return alarmOrRefuse(it, task, now) }
            }
        }
        return null
    }

    private fun timer(said: String): Action? {
        // "set a timer for 10 minutes [for pasta]"
        TIMER_FOR.matchEntire(said)?.let { m ->
            val rest = m.groupValues[1]
            splitLabel(rest)?.let { (dur, label) -> return timerOrRefuse(dur, label) }
        }
        // "set a 10 minute timer [for pasta]"
        TIMER_BEFORE.matchEntire(said)?.let { m ->
            val dur = duration(m.groupValues[1]) ?: return null
            val label = m.groupValues[2].trim().ifEmpty { null }
            return timerOrRefuse(dur, label)
        }
        return null
    }

    private fun alarm(said: String, now: LocalTime): Action? {
        for (p in ALARM_PATTERNS) {
            val m = p.matchEntire(said) ?: continue
            val spoken = m.groupValues[1]
            // A label may follow the time: "set an alarm for 7 am called gym".
            val (timeText, label) = splitAlarmLabel(spoken)
            val time = timeOfDay(timeText) ?: continue
            return alarmOrRefuse(time, label, now)
        }
        return null
    }

    private fun timerOrRefuse(seconds: Int, label: String?): Action = when {
        seconds < 1 -> Action.Refuse(TOO_SHORT)
        seconds > MAX_TIMER_SECONDS -> Action.Refuse(TOO_LONG)
        else -> Action.Timer(seconds, label?.trim()?.ifEmpty { null })
    }

    private fun alarmOrRefuse(time: SpokenTime, label: String?, now: LocalTime): Action {
        val hour = time.resolveHour(now)
        val at = LocalTime.of(hour, time.minute)
        val comesTomorrow = !at.isAfter(now)
        return when (time.day) {
            Day.TODAY -> if (comesTomorrow) Action.Refuse(PASSED_TODAY)
            else Action.Alarm(hour, time.minute, label?.trim()?.ifEmpty { null }, false)
            Day.TOMORROW -> if (!comesTomorrow) Action.Refuse(NOT_TOMORROW)
            else Action.Alarm(hour, time.minute, label?.trim()?.ifEmpty { null }, true)
            Day.NEXT -> Action.Alarm(hour, time.minute, label?.trim()?.ifEmpty { null }, comesTomorrow)
        }
    }

    /** "10 minutes for pasta" -> (600, "pasta"); "10 minutes" -> (600, null). */
    private fun splitLabel(rest: String): Pair<Int, String?>? {
        duration(rest)?.let { return it to null }
        for (sep in LABEL_SEPARATORS) {
            var from = 0
            while (true) {
                val i = rest.indexOf(sep, from, ignoreCase = true)
                if (i < 0) break
                val d = duration(rest.substring(0, i))
                val label = rest.substring(i + sep.length).trim()
                if (d != null && label.isNotEmpty()) return d to label
                from = i + 1
            }
        }
        return null
    }

    /** "7 am called gym" -> ("7 am", "gym"); "7 am" -> ("7 am", null). */
    private fun splitAlarmLabel(spoken: String): Pair<String, String?> {
        for (sep in ALARM_LABEL_SEPARATORS) {
            val i = spoken.indexOf(sep, ignoreCase = true)
            if (i > 0) {
                val label = spoken.substring(i + sep.length).trim()
                if (label.isNotEmpty() && timeOfDay(spoken.substring(0, i)) != null) {
                    return spoken.substring(0, i) to label
                }
            }
        }
        return spoken to null
    }

    // ---- Durations ---------------------------------------------------------

    /**
     * Seconds in a spoken length: "10 minutes", "1 hour 30 minutes", "an hour
     * and a half", "half an hour", "90 secs", "1.5 hours", "ten minute",
     * "twenty-five minutes". Null when it is not only a length.
     */
    fun duration(text: String): Int? {
        var s = text.lowercase().replace('-', ' ').replace(WHITESPACE, " ").trim()
        if (s.isEmpty()) return null
        when (s) {
            "half an hour", "a half hour", "half hour" -> return 1800
            "an hour and a half", "one hour and a half", "1 hour and a half" -> return 5400
            "a minute and a half", "one minute and a half" -> return 90
            "quarter of an hour", "a quarter of an hour", "a quarter hour" -> return 900
        }
        s = s.replace(" and ", " ").replace(",", " ").replace(WHITESPACE, " ").trim()
        val words = s.split(' ')
        var total = 0.0
        var i = 0
        var any = false
        while (i < words.size) {
            // A number, possibly two words ("twenty five").
            var n: Double? = number(words[i])
            var used = 1
            if (n != null && i + 1 < words.size) {
                val second = number(words[i + 1])
                if (second != null && n >= 20 && n % 10 == 0.0 && second in 1.0..9.0) {
                    n += second
                    used = 2
                }
            }
            if (n == null) return null
            i += used
            if (i >= words.size) return null
            val unit = UNITS[words[i]] ?: return null
            total += n * unit
            i += 1
            any = true
        }
        if (!any) return null
        val secs = Math.round(total)
        return if (secs > Int.MAX_VALUE) null else secs.toInt()
    }

    private fun number(word: String): Double? =
        word.toDoubleOrNull()?.takeIf { it >= 0 && it.isFinite() } ?: NUMBER_WORDS[word]?.toDouble()

    // ---- Times of day ------------------------------------------------------

    private enum class Day { TODAY, TOMORROW, NEXT }

    private enum class Half { AM, PM, NONE }

    private data class SpokenTime(val hour: Int, val minute: Int, val half: Half, val day: Day) {
        /** The 24-hour hour meant, choosing the next one to come when AM or PM was not said. */
        fun resolveHour(now: LocalTime): Int = when {
            half == Half.AM -> hour % 12
            half == Half.PM -> hour % 12 + 12
            hour == 0 || hour > 12 -> hour
            else -> {
                val morning = LocalTime.of(hour % 12, minute)
                val evening = LocalTime.of(hour % 12 + 12, minute)
                when {
                    // "Tomorrow at 7" with no AM/PM: the morning one.
                    day == Day.TOMORROW -> hour % 12
                    morning.isAfter(now) -> hour % 12
                    evening.isAfter(now) -> hour % 12 + 12
                    else -> hour % 12
                }
            }
        }
    }

    /** "7", "7:30 am", "19:30", "noon", "7 o'clock tomorrow", "tomorrow at 9", "6 tonight". Null when it is not a time. */
    private fun timeOfDay(text: String): SpokenTime? {
        var s = text.lowercase().replace(WHITESPACE, " ").trim()
        var day = Day.NEXT
        var half = Half.NONE
        fun take(words: List<String>, front: Boolean): String? {
            for (w in words) {
                if (front && s.startsWith("$w ")) return w.also { s = s.removePrefix("$w ").trim() }
                if (!front && s.endsWith(" $w")) return w.also { s = s.removeSuffix(" $w").trim() }
            }
            return null
        }
        val dayWords = listOf("tomorrow morning", "tomorrow evening", "tomorrow night", "tomorrow", "today", "tonight", "this evening", "this morning", "this afternoon")
        val said = take(dayWords, front = true) ?: take(dayWords, front = false)
        s = s.removePrefix("at ").removeSuffix(" at").trim()
        when (said) {
            null -> Unit
            "today", "this morning", "this afternoon" -> day = Day.TODAY
            "tonight", "this evening" -> { day = Day.TODAY; half = Half.PM }
            "tomorrow" -> day = Day.TOMORROW
            "tomorrow morning" -> { day = Day.TOMORROW; half = Half.AM }
            "tomorrow evening", "tomorrow night" -> { day = Day.TOMORROW; half = Half.PM }
        }
        if (said == "this morning") half = Half.AM
        if (said == "this afternoon") half = Half.PM
        when (s) {
            "noon", "midday", "12 noon" -> return SpokenTime(12, 0, Half.PM, day)
            "midnight", "12 midnight" -> return SpokenTime(0, 0, Half.AM, day)
        }
        val m = TIME.matchEntire(s) ?: return null
        val hour = m.groupValues[1].toIntOrNull() ?: NUMBER_WORDS[m.groupValues[1]] ?: return null
        val minute = when {
            m.groupValues[2].isNotEmpty() -> m.groupValues[2].toInt()
            else -> 0
        }
        val mark = m.groupValues[3].replace(".", "").replace(" ", "")
        when (mark) {
            "am", "inthemorning" -> half = Half.AM
            "pm", "intheevening", "intheafternoon", "atnight" -> half = Half.PM
        }
        if (minute > 59) return null
        if (half != Half.NONE && (hour < 1 || hour > 12)) return null
        if (hour > 23) return null
        return SpokenTime(hour, minute, half, day)
    }

    // ---- Tables ------------------------------------------------------------

    private val WHITESPACE = Regex("""\s+""")
    private const val END_MARKS = "?!."
    private val WAKE = Regex("""^(hey\s+(atlas)|atlas)\s*[,:;-]?\s*""", RegexOption.IGNORE_CASE)
    private val POLITE = Regex("""^(please|can you|could you|would you|will you)\s+""", RegexOption.IGNORE_CASE)
    private val POLITE_END = Regex("""[,\s]+please$""", RegexOption.IGNORE_CASE)

    private val UNITS: Map<String, Double> = mapOf(
        "second" to 1.0, "seconds" to 1.0, "sec" to 1.0, "secs" to 1.0, "s" to 1.0,
        "minute" to 60.0, "minutes" to 60.0, "min" to 60.0, "mins" to 60.0, "m" to 60.0,
        "hour" to 3600.0, "hours" to 3600.0, "hr" to 3600.0, "hrs" to 3600.0, "h" to 3600.0,
        "day" to 86400.0, "days" to 86400.0,
    )

    private val NUMBER_WORDS: Map<String, Int> = mapOf(
        "a" to 1, "an" to 1, "one" to 1, "two" to 2, "three" to 3, "four" to 4, "five" to 5,
        "six" to 6, "seven" to 7, "eight" to 8, "nine" to 9, "ten" to 10, "eleven" to 11,
        "twelve" to 12, "thirteen" to 13, "fourteen" to 14, "fifteen" to 15, "sixteen" to 16,
        "seventeen" to 17, "eighteen" to 18, "nineteen" to 19, "twenty" to 20, "thirty" to 30,
        "forty" to 40, "fifty" to 50, "sixty" to 60, "ninety" to 90,
    )

    /** "7", "7:30", "7.30", "730"? (no), "seven", with an optional "am"/"pm"/"o'clock". */
    private val TIME = Regex(
        """^(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)""" +
            """(?:[:.](\d{2}))?""" +
            """(?:\s*o'?clock)?""" +
            """\s*(a\.?m\.?|p\.?m\.?|in the morning|in the evening|in the afternoon|at night)?$""",
    )

    private const val I = "(?i)"

    private val TIMER_FOR = Regex("""$I^(?:(?:set|start|make|put on|give me)\s+)?(?:a\s+|an\s+|the\s+|my\s+)?timer\s+(?:for\s+|of\s+)?(.+)$""")
    private val TIMER_BEFORE = Regex(
        """$I^(?:(?:set|start|make|put on|give me)\s+)?(?:a\s+|an\s+)?(.+?)\s+timer(?:\s+(?:for|called|named|labelled|labeled)\s+(.+))?$""",
    )
    private val LABEL_SEPARATORS = listOf(" for ", " called ", " named ", " labelled ", " labeled ")
    private val ALARM_LABEL_SEPARATORS = listOf(" called ", " named ", " labelled ", " labeled ", " for ", " to ")

    private val ALARM_PATTERNS = listOf(
        Regex("""$I^(?:(?:set|make|create|add)\s+)?(?:an\s+|a\s+|the\s+|my\s+)?alarm\s+(?:for|at)\s+(.+)$"""),
        Regex("""$I^wake me(?:\s+up)?\s+(?:at|by)\s+(.+)$"""),
        Regex("""$I^wake me(?:\s+up)?\s+(tomorrow\s+(?:at\s+)?.+)$"""),
    )

    private val REMIND = Regex("""$I^remind me\s+(.+)$""")
    private val TASK_JOINTS = listOf(" to ", " about ", " that ")
    private val TASK_LEAD = Regex("""$I^(?:to|about|that)\s+""")
    private val DAY_START = Regex("""^(tomorrow|today|tonight|this evening|this morning|this afternoon)\b""")

    private val NOTE_PATTERNS = listOf(
        Regex("""$I^(?:take|make|add|write|save)\s+(?:a\s+)?note(?:\s+that|\s+saying|\s*:)?\s+(.*)$"""),
        Regex("""$I^note(?:\s+that|\s*:)\s*(.*)$"""),
        Regex("""$I^(?:write|jot)\s+(?:this\s+)?down(?:\s+that|\s*:)?\s+(.*)$"""),
        Regex("""$I^add\s+(.+?)\s+to\s+my\s+(?:phone\s+)?notes$"""),
    )

    private val LIST_NOTES = setOf(
        "show my phone notes", "read my phone notes", "list my phone notes",
        "show the notes on this phone", "read the notes on this phone", "list the notes on this phone",
        "what notes are on this phone", "what notes are on my phone", "what are my phone notes",
        "show phone notes", "phone notes",
    )
}
