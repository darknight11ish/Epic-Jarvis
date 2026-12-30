package com.jarvis.client.offline

import java.time.LocalTime

/**
 * The phone model's short tool list (the owner's pick of 2026-12-22, "Also a
 * tool list"): a timer, an alarm, a note, or keeping the message for the PC.
 *
 * The model only NAMES a tool, on one `TOOL:` line. It never supplies a time, a
 * length or any words: those are read from the owner's own message, and when
 * they are not there, or two different ones are, nothing is offered. Nothing is
 * done until the owner taps the button. The model has no other tool: it cannot
 * approve a card, or reach email or files.
 *
 * [PhoneTools]' fixed rules still come first and are unchanged; this is only
 * for a request they did not read.
 *
 * Pure Kotlin: `PhoneSuggestTest` runs it on a plain JVM.
 */
object PhoneSuggest {

    enum class Tool { TIMER, ALARM, NOTE, PC }

    /** What the card offers. [action] is null for "keep this for your PC". */
    data class Offer(
        val question: String,
        val provenance: String,
        val action: PhoneTools.Action?,
        val button: String,
    )

    const val NOTE_BUTTON = "Save as a note on this phone"
    const val PC_BUTTON = "Keep this for your PC"
    const val DECLINE = "No thanks"
    const val CARD_TITLE = "Do this from your message?"

    /** Said when the reply was only the tool line; true whether or not a button follows. */
    const val TOOL_ONLY = "I can't do that on my own here."

    private val TOOL_LINE = Regex("""\bTOOL:\s*(timer|alarm|note|pc)\b\.?""", RegexOption.IGNORE_CASE)
    private const val MAX_LABEL = 60
    private const val MAX_WINDOW = 6
    private val ALARM_LEADS = setOf("at", "by", "for")

    /** The model's reply without its tool line, and the tool it named (the last one), if any. */
    fun split(reply: String): Pair<String, Tool?> {
        val named = TOOL_LINE.findAll(reply).lastOrNull()?.groupValues?.get(1)?.uppercase()
        val words = TOOL_LINE.replace(reply, "").trim()
        return words.ifEmpty { if (named == null) "" else TOOL_ONLY } to named?.let { Tool.valueOf(it) }
    }

    /**
     * The offer for [tool], built only from [question], or null when the
     * message does not hold what the tool needs.
     *
     * @param incognito an Incognito chat: nothing is stored for later, so no
     *   note and nothing for the PC, and a timer carries no words.
     * @param toolsOn the "Phone tools" switch.
     * @param mayKeep the message could be kept for the PC and is not already.
     */
    fun offer(
        tool: Tool,
        question: String,
        provenance: String,
        now: LocalTime,
        incognito: Boolean,
        toolsOn: Boolean,
        mayKeep: Boolean,
    ): Offer? {
        val said = PhoneTools.clean(question)
        if (said.isEmpty()) return null
        if (tool == Tool.PC) {
            return if (mayKeep && !incognito) Offer(question, provenance, null, PC_BUTTON) else null
        }
        if (!toolsOn) return null
        val label = if (incognito) null else said.take(MAX_LABEL)
        return when (tool) {
            Tool.NOTE ->
                if (incognito) null else Offer(question, provenance, PhoneTools.Action.Note(said), NOTE_BUTTON)
            Tool.TIMER -> timerIn(said)?.let { seconds ->
                Offer(
                    question, provenance, PhoneTools.Action.Timer(seconds, label),
                    "Set a timer for ${PhoneTools.durationWords(seconds)}",
                )
            }
            Tool.ALARM -> alarmIn(said, now)?.let { a ->
                Offer(
                    question, provenance, a.copy(label = label),
                    "Set an alarm for ${PhoneTools.clockWords(a.hour, a.minute)} " +
                        if (a.tomorrow) "tomorrow" else "today",
                )
            }
            Tool.PC -> null
        }
    }

    private fun tokens(said: String): List<String> =
        said.split(' ').map { it.trim(',', '.', '!', '?', ';') }.filter { it.isNotEmpty() }

    /** The one length in [said], or null when there is none or more than one. */
    private fun timerIn(said: String): Int? {
        val words = tokens(said)
        val found = ArrayList<Int>()
        var i = 0
        while (i < words.size) {
            // The longest length starting here, so "1 hour 30 minutes" is one.
            var end = minOf(words.size, i + MAX_WINDOW)
            var seconds: Int? = null
            while (end > i) {
                seconds = PhoneTools.duration(words.subList(i, end).joinToString(" "))
                if (seconds != null) break
                end--
            }
            if (seconds == null) {
                i++
            } else {
                found += seconds
                i = end
            }
        }
        return found.singleOrNull()?.takeIf { it in 1..PhoneTools.MAX_TIMER_SECONDS }
    }

    /** The one time of day in [said] after "at", "by" or "for", or null. */
    private fun alarmIn(said: String, now: LocalTime): PhoneTools.Action.Alarm? {
        // "Wake me Friday at 7" must not be offered as an alarm for today.
        if (PhoneDayReminder.namesAnotherDay(said)) return null
        val words = tokens(said)
        val tomorrow = words.any { it.equals("tomorrow", ignoreCase = true) }
        val found = LinkedHashSet<PhoneTools.Action>()
        for (i in words.indices) {
            if (words[i].lowercase() !in ALARM_LEADS) continue
            var end = minOf(words.size, i + 1 + MAX_WINDOW)
            while (end > i + 1) {
                var time = words.subList(i + 1, end).joinToString(" ")
                if (tomorrow && !time.contains("tomorrow", ignoreCase = true)) time += " tomorrow"
                val action = PhoneTools.parse("set an alarm for $time", now)
                if (action != null) {
                    found += action
                    break
                }
                end--
            }
        }
        // A refusal (a time already past, say) means nothing is offered.
        return found.singleOrNull() as? PhoneTools.Action.Alarm
    }
}
