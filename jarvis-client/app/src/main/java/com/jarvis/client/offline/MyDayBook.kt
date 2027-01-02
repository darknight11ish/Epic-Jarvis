package com.jarvis.client.offline

import java.io.IOException
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime

/**
 * Where [MyDay]'s data is kept, and what each command does to it. [read] and
 * [write] are one private file; [changed] tells the app to set its alarms
 * again. [setAside] moves a damaged file out of the way, given its text, and
 * says whether that worked; until it has, nothing is written over it. Pure Kotlin.
 */
class MyDayBook(
    private val read: () -> String?,
    private val write: (String) -> Unit,
    private val changed: () -> Unit = {},
    private val setAside: (String) -> Boolean = { false },
) {

    @Synchronized
    fun data(): MyDay.Data = load() ?: MyDay.Data()

    /** What is kept, or null while a damaged file is still in its place. */
    private fun load(): MyDay.Data? {
        val text = read()
        return MyDay.decodeOrNull(text) ?: if (setAside(text.orEmpty())) MyDay.Data() else null
    }

    @Synchronized
    fun update(change: (MyDay.Data) -> MyDay.Data) {
        val kept = load() ?: throw IOException("My day could not be read")
        write(MyDay.encode(change(kept)))
        changed()
    }

    /** Carries out [command] and returns the words to show. */
    @Synchronized
    fun run(command: MyDayWords.Command, now: LocalDateTime, heardHere: Boolean = false): String {
        val d = data()
        val today = now.toLocalDate()
        return when (command) {
            is MyDayWords.Command.Refuse -> command.line
            is MyDayWords.Command.AddReminder -> {
                if (d.reminders.size >= MyDay.MAX_EACH) return FULL
                val r = MyDay.Reminder(
                    MyDay.newId(), command.text.take(MAX_TEXT),
                    command.at.toLocalDate().toString(), command.at.toLocalTime().withSecond(0).withNano(0).toString(),
                    command.repeat,
                    typed = !heardHere,
                )
                update { it.copy(reminders = it.reminders + r) }
                val repeat = MyDay.repeatWords(r.repeat, command.at.toLocalDate())
                "I'll remind you ${MyDay.dayWords(command.at.toLocalDate(), today)} at " +
                    "${MyDay.clock(command.at.toLocalTime())}" +
                    (if (repeat.isEmpty()) "" else ", then $repeat") + ": ${r.text}"
            }
            is MyDayWords.Command.AddEvent -> {
                if (d.events.size >= MyDay.MAX_EACH) return FULL
                // A timed entry rings half an hour before, which My day can change.
                val remind = command.time?.let { MyDay.remindFor(command.date, it, command.repeat, now) }
                val e = MyDay.Event(
                    MyDay.newId(), command.title.take(MAX_TEXT), command.date.toString(),
                    command.time?.toString().orEmpty(), command.repeat,
                    remind = remind,
                )
                update { it.copy(events = it.events + e) }
                val at = command.time?.let { " at ${MyDay.clock(it)}" } ?: " (all day)"
                val repeat = MyDay.repeatWords(e.repeat, command.date)
                "Added to your calendar: ${e.title}, ${MyDay.dayWords(command.date, today)}$at" +
                    (if (repeat.isEmpty()) "" else ", $repeat") +
                    "." + remindWords(command.date, command.time, command.repeat, remind, now)
            }
            is MyDayWords.Command.AddItems -> {
                if (d.items.size + command.items.size > MyDay.MAX_EACH) return FULL
                val added = command.items.map { MyDay.Item(MyDay.newId(), command.list, it.take(MAX_TEXT), typed = !heardHere) }
                update { it.copy(items = it.items + added) }
                "Added to your ${command.list} list: ${added.joinToString(", ") { it.text }}."
            }
            is MyDayWords.Command.RemoveItem -> {
                val hit = d.items.filter { it.list == command.list && it.text.equals(command.text, ignoreCase = true) }
                if (hit.isEmpty()) return "\"${command.text}\" isn't on your ${command.list} list."
                update { it.copy(items = it.items - hit.toSet()) }
                "Taken off your ${command.list} list: ${hit.first().text}."
            }
            is MyDayWords.Command.ShowList -> {
                val open = d.items.filter { it.list == command.list && !it.done }
                if (open.isEmpty()) "Your ${command.list} list is empty."
                else "Your ${command.list} list:\n" + open.joinToString("\n") { "- ${it.text}" }
            }
            is MyDayWords.Command.ShowDay -> showDays(d, command.from, command.days, today)
            MyDayWords.Command.ShowReminders -> {
                val coming = d.reminders.filter { MyDay.nextTimes(it, now, 1).isNotEmpty() }
                    .sortedBy { MyDay.nextTimes(it, now, 1).first() }
                if (coming.isEmpty()) "You have no reminders coming up."
                else "Your reminders:\n" + coming.take(SHOW).joinToString("\n") { "- " + MyDay.reminderLine(it, now) }
            }
            is MyDayWords.Command.Cancel -> cancel(d, command, now)
            MyDayWords.Command.Brief -> MyDay.briefing(d, today)
            is MyDayWords.Command.SetBriefing -> {
                val time = command.time ?: runCatching { LocalTime.parse(d.briefing.time) }.getOrNull()
                    ?: LocalTime.of(7, 30)
                update { it.copy(briefing = MyDay.Briefing(command.on, time.toString())) }
                if (command.on) "Your morning briefing is on, at ${MyDay.clock(time)} every day."
                else "Your morning briefing is off."
            }
        }
    }

    private fun remindWords(
        date: LocalDate,
        time: LocalTime?,
        repeat: MyDay.Repeat,
        remind: Int?,
        now: LocalDateTime,
    ): String {
        if (time == null) return ""
        val soon = LocalDateTime.of(date, time).minusMinutes(MyDay.REMIND_BEFORE.toLong()) <= now
        return when {
            remind == null -> " That time has already passed, so there's no reminder."
            remind == 0 -> " It starts in less than 30 minutes, so I'll remind you when it starts."
            repeat != MyDay.Repeat.NONE && soon -> " I'll remind you 30 minutes before, from the next one on."
            else -> " I'll remind you 30 minutes before."
        }
    }

    private fun showDays(d: MyDay.Data, from: LocalDate, days: Int, today: LocalDate): String {
        val lines = ArrayList<String>()
        for (i in 0 until days) {
            val day = from.plusDays(i.toLong())
            for (e in MyDay.eventsOn(d, day)) lines.add(MyDay.eventLine(e, day, today))
            for (r in MyDay.remindersOn(d, day)) {
                val at = runCatching { MyDay.clock(LocalTime.parse(r.time)) }.getOrDefault("")
                lines.add("${MyDay.dayWords(day, today)}, $at: ${r.text} (reminder)")
            }
        }
        if (lines.isEmpty()) {
            val span = if (days == 1) MyDay.dayWords(from, today) else "the next $days days"
            return "Nothing on your calendar or reminders for $span."
        }
        val more = lines.size - SHOW
        return lines.take(SHOW).joinToString("\n") { "- $it" } +
            (if (more > 0) "\nAnd $more more in My day." else "")
    }

    private fun cancel(d: MyDay.Data, command: MyDayWords.Command.Cancel, now: LocalDateTime): String {
        val words = command.words.lowercase()
        if (command.fromCalendar) {
            val hit = d.events.filter { it.title.lowercase().contains(words) }
            return when (hit.size) {
                0 -> "I found nothing like \"${command.words}\" on your calendar."
                1 -> {
                    update { it.copy(events = it.events - hit.toSet()) }
                    "Removed from your calendar: ${hit[0].title}" +
                        (if (hit[0].repeat != MyDay.Repeat.NONE) " (every time it repeats)." else ".")
                }
                else -> "More than one matches \"${command.words}\". Delete the right one in My day."
            }
        }
        val hit = d.reminders.filter { it.text.lowercase().contains(words) }
        return when (hit.size) {
            0 -> "I found no reminder like \"${command.words}\"."
            1 -> {
                update { it.copy(reminders = it.reminders - hit.toSet()) }
                "Cancelled the reminder: ${MyDay.reminderLine(hit[0], now)}"
            }
            else -> "More than one reminder matches \"${command.words}\". Delete the right one in My day."
        }
    }

    companion object {
        const val MAX_TEXT = 300
        private const val SHOW = 12
        const val FULL = "That list is full (500), so nothing was added. Delete some in My day first."
        const val INCOGNITO = "This is an Incognito chat, so I won't use or save your reminders, calendar or lists."
    }
}
