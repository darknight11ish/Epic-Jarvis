package com.jarvis.client.offline

import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Reminders, calendar, lists and the briefing with no PC. */
class MyDayTest {

    /** A Sunday, 2 in the afternoon. */
    private val now: LocalDateTime = LocalDateTime.of(2026, 12, 27, 14, 0)

    private var file: String? = null
    private var changes = 0
    private val book = MyDayBook({ file }, { file = it }, { changes++ })

    private fun say(text: String): String = book.run(MyDayWords.parse(text, now)!!, now)

    private fun reminder(text: String): MyDayWords.Command.AddReminder =
        MyDayWords.parse(text, now) as MyDayWords.Command.AddReminder

    private fun at(month: Int, day: Int, hour: Int, minute: Int = 0, year: Int = 2026) =
        LocalDateTime.of(year, month, day, hour, minute)

    @Test
    fun `reads the day and time that were said`() {
        assertEquals(at(12, 28, 9), reminder("remind me tomorrow to call Sam").at)
        assertEquals(at(1, 1, 15, year = 2027), reminder("remind me on Friday at 3 to call Sam").at)
        assertEquals(at(12, 27, 14, 20), reminder("remind me in 20 minutes to stretch").at)
        assertEquals(at(1, 5, 14, year = 2027), reminder("Remind me on January 5 at 2 pm to see Ana").at)
        assertEquals(at(12, 27, 20), reminder("remind me tonight to lock up").at)
        // 9 has passed today, so the next 9 still to come is this evening.
        assertEquals(at(12, 27, 21), reminder("remind me at 9 to water the plants").at)
        assertEquals("call Sam", reminder("please remind me on Friday at 3 to call Sam.").text)
    }

    @Test
    fun `repeats`() {
        val daily = reminder("remind me every day at 8 am to take the bins out")
        assertEquals(MyDay.Repeat.DAILY, daily.repeat)
        assertEquals(at(12, 28, 8), daily.at)
        val weekdays = reminder("remind me every weekday at 7 to get up")
        assertEquals(MyDay.Repeat.WEEKDAYS, weekdays.repeat)
        assertEquals(at(12, 28, 7), weekdays.at)
        val monday = reminder("remind me every monday at 10 to send the form")
        assertEquals(MyDay.Repeat.WEEKLY, monday.repeat)
        assertEquals(at(12, 28, 10), monday.at)
    }

    @Test
    fun `refuses what it cannot read for certain`() {
        for (unclear in listOf(
            "remind me later to call Sam",
            "remind me next weekend to paint",
            "remind me every other Friday to pay rent",
            "remind me to call Sam",
            "remind me tomorrow at half past 3 to leave",
            "remind me tomorrow at three to leave",
            "remind me on Friday after work to shop",
            "remind me around 5 to cook",
            "remind me on 1/5 at 3 pm to call",
        )) {
            val command = MyDayWords.parse(unclear, now)
            assertTrue(unclear, command is MyDayWords.Command.Refuse)
        }
        assertTrue(MyDayWords.parse("remind me today at 1 pm to eat", now) is MyDayWords.Command.Refuse)
    }

    @Test
    fun `ordinary chat is left alone`() {
        for (chat in listOf("what is the tallest mountain", "I want to add more sleep", "tell me a story")) {
            assertNull(chat, MyDayWords.parse(chat, now))
        }
    }

    @Test
    fun `a reminder is kept, listed and cancelled`() {
        assertEquals("I'll remind you tomorrow at 9:00 AM: call Sam", say("remind me tomorrow to call Sam"))
        assertEquals(1, changes)
        assertTrue(say("what are my reminders").contains("call Sam"))
        assertNull(MyDayWords.parse("remove the reminder", now))
        assertTrue(say("cancel the reminder to call Sam").startsWith("Cancelled"))
        assertEquals("You have no reminders coming up.", say("show my reminders"))
    }

    @Test
    fun `calendar entries show on their day and ring half an hour before`() {
        assertTrue(say("add dentist to my calendar on January 5 at 2 pm").startsWith("Added to your calendar: dentist"))
        assertTrue(say("what's on my calendar this week").startsWith("Nothing"))
        val data = book.data()
        assertEquals(1, MyDay.eventsOn(data, LocalDate.of(2027, 1, 5)).size)
        val ring = MyDay.rings(data, now).single()
        assertEquals(at(1, 5, 13, 30, year = 2027), ring.times.first())
        assertTrue(ring.id.startsWith(MyDay.ID_PREFIX))
    }

    @Test
    fun `lists`() {
        say("add milk, eggs and bread to my shopping list")
        assertEquals("Your shopping list:\n- milk\n- eggs\n- bread", say("what's on my shopping list"))
        say("cross eggs off my shopping list")
        assertEquals("Your shopping list:\n- milk\n- bread", say("show my shopping list"))
    }

    @Test
    fun `the briefing rings daily only once it is on`() {
        assertTrue(MyDay.rings(book.data(), now).isEmpty())
        assertEquals("Your morning briefing is on, at 7:00 AM every day.", say("turn on my morning briefing at 7"))
        val ring = MyDay.rings(book.data(), now).single()
        assertEquals(MyDay.BRIEFING_ID, ring.id)
        assertEquals(at(12, 28, 7), ring.times.first())
        say("turn off the briefing")
        assertTrue(MyDay.rings(book.data(), now).isEmpty())
        assertEquals(LocalTime.of(7, 0).toString(), book.data().briefing.time)
    }

    @Test
    fun `monthly and yearly days`() {
        val first = LocalDate.of(2026, 1, 31)
        assertEquals(
            listOf(LocalDate.of(2027, 1, 31), LocalDate.of(2027, 2, 28)),
            MyDay.days(first, MyDay.Repeat.MONTHLY, LocalDate.of(2027, 1, 1), 2),
        )
        assertEquals(
            listOf(LocalDate.of(2027, 1, 31)),
            MyDay.days(first, MyDay.Repeat.YEARLY, LocalDate.of(2026, 12, 27), 1),
        )
    }

    @Test
    fun `setting the alarms again keeps what has not been shown`() {
        say("remind me tomorrow to call Sam")
        val known = MyDay.ids(book.data())
        val id = known.single()
        val t = 10_000_000_000L
        // Due a moment ago (the alarm that started the app) and a snooze to come.
        assertTrue(MyDay.stillPending(id, t - 1, false, known, t))
        assertTrue(MyDay.stillPending(id, t + 60_000, true, known, t))
        // A future time that is not a snooze is worked out again from the data.
        assertTrue(!MyDay.stillPending(id, t + 60_000, false, known, t))
        // Deleted, or more than a day old.
        assertTrue(!MyDay.stillPending("phone-gone", t - 1, false, known, t))
        assertTrue(!MyDay.stillPending(id, t - 90_000_000, false, known, t))
    }

    @Test
    fun `a damaged file reads as empty`() {
        file = "not json"
        assertEquals(MyDay.Data(), book.data())
    }
}
