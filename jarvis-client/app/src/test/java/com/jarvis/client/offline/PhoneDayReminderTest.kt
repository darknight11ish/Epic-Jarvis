package com.jarvis.client.offline

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDateTime

/**
 * "Remind me to call Sam on Friday at 3 pm" with the PC off became an alarm
 * for TODAY (found 2026-12-30). A named day is kept by Atlas, or refused.
 */
class PhoneDayReminderTest {

    // A Wednesday, 8 in the morning.
    private val wednesday = LocalDateTime.of(2026, 12, 30, 8, 0)

    private fun read(text: String, now: LocalDateTime = wednesday) = PhoneDayReminder.read(text, now)

    private fun add(text: String, now: LocalDateTime = wednesday): MyDayWords.Command.AddReminder {
        val command = read(text, now)
        assertTrue("$text -> $command", command is MyDayWords.Command.AddReminder)
        return command as MyDayWords.Command.AddReminder
    }

    @Test
    fun aNamedDayIsThatDayNotToday() {
        for (said in listOf(
            "remind me to call Sam on Friday at 3 pm",
            "Hey Atlas, remind me to call Sam on Friday at 3 pm please",
            "remind me on Friday at 3 pm to call Sam",
            "remind me at 3 pm on Friday to call Sam",
            "remind me to call Sam Friday at 3",
            "remind me to call Sam on Friday, at 3pm.",
            "remind me to call Sam on January 1 at 3 pm",
        )) {
            val r = add(said)
            assertEquals(said, LocalDateTime.of(2027, 1, 1, 15, 0), r.at)
            assertEquals(said, "call Sam", r.text)
        }
    }

    @Test
    fun otherDaysAndRepeatsAreKeptToo() {
        assertEquals(LocalDateTime.of(2027, 1, 1, 9, 0), add("remind me to call Sam the day after tomorrow at 9").at)
        assertEquals(LocalDateTime.of(2027, 1, 2, 9, 0), add("remind me to water the plants in 3 days").at)
        assertEquals(LocalDateTime.of(2026, 12, 31, 9, 0), add("remind me tomorrow to call mum").at)
        // At 8 AM, "tomorrow at 9" cannot be a Clock alarm: Atlas keeps it.
        assertEquals(LocalDateTime.of(2026, 12, 31, 9, 0), add("remind me to call Sam tomorrow at 9 am").at)
        assertEquals(MyDay.Repeat.DAILY, add("remind me to take my pills every day at 8 pm").repeat)
        assertEquals(MyDay.Repeat.WEEKLY, add("remind me every Friday at 3 to call Sam").repeat)
    }

    @Test
    fun theClockAppStillDoesWhatItGetsRight() {
        for (said in listOf(
            "remind me to call Sam at 3 pm",
            "remind me to call Sam today at 3 pm",
            "remind me to call Sam at 3 pm tonight",
            "remind me in 20 minutes to call Sam",
            "remind me to plan the Friday party in 20 minutes",
            "set a timer for 10 minutes",
            "set an alarm for 7 am",
            "take a note: call Sam on Friday",
            "what day is Friday",
            "",
        )) {
            assertNull(said, read(said))
        }
        // In the evening, "tomorrow at 7 am" is the next 7 AM.
        assertNull(read("remind me to take the bins out tomorrow at 7 am", wednesday.withHour(20)))
        // Asked on Thursday evening, Friday 3 PM is the next 3 PM.
        assertNull(read("remind me to call Sam on Friday at 3 pm", LocalDateTime.of(2026, 12, 31, 20, 0)))
    }

    @Test
    fun onFridayAfterThatTimeIsNextWeek() {
        val friday = LocalDateTime.of(2027, 1, 1, 18, 0)
        assertEquals(LocalDateTime.of(2027, 1, 8, 15, 0), add("remind me to call Sam on Friday at 3 pm", friday).at)
    }

    @Test
    fun aDayItCannotReadIsRefusedNeverRungToday() {
        for (said in listOf(
            "remind me to call Sam on Fridays at 3 pm",
            "remind me to call Sam next weekend at 3 pm",
            "remind me to call Sam on Fri at 3 pm",
            "remind me to call Sam on Friday at three",
            "remind me to call Sam on the 5 at 3 pm",
            "remind me to call Sam every other day at 3 pm",
            "remind me to call Sam on 5/1 at 3 pm",
            "remind me to call Sam on Friday or Saturday at 3 pm",
        )) {
            val command = read(said)
            assertTrue("$said -> $command", command is MyDayWords.Command.Refuse)
        }
    }

    @Test
    fun aDayWordInsideTheTaskIsLeftAlone() {
        for (said in listOf(
            "remind me to read the daily report at 3 pm",
            "remind me to submit the monthly report at 2 pm",
            "remind me to take out the weekly recycling at 6 pm",
            "remind me to plan the Friday party at 5 pm",
            "remind me to book the Monday meeting at 3 pm",
            "remind me to go to Sunday lunch at 1 pm",
            "remind me to ask Bob about his May 5 flight at 4 pm",
            "remind me to buy tickets for the January 5th concert at 4 pm",
            "remind me to reply to Friday's email at 3 pm",
            "remind me to take 1/2 a tablet at 8 pm",
            "remind me to call the 24/7 helpline at 3 pm",
            "remind me to ask about next year at 5 pm",
            "remind me to call Sam on Friday's lunch at 1 pm",
        )) {
            assertNull(said, read(said))
        }
        val r = add("remind me to read the daily report on Friday at 3 pm")
        assertEquals("read the daily report", r.text)
        assertEquals(MyDay.Repeat.NONE, r.repeat)
    }

    @Test
    fun anUnclearWhenIsRefused() {
        for (said in listOf(
            "remind me each morning at 7 to take my pills",
            "remind me to take my pills at 8 am weekdays",
            "remind me on Friday the 8th at 3 pm to call Sam",
            "remind me to stand up Monday through Friday at 9 am",
            "remind me to stand up Monday, Wednesday at 9 am",
            "remind me to call Sam a week on Friday at 3 pm",
            "remind me to call Sam Friday week at 3 pm",
            "remind me to submit it by Friday at 5 pm",
            "remind me to call Sam on the third at 3 pm",
            "remind me to call Sam on the first at 9 am",
            "remind me to call Sam January fifth at 3 pm",
            "remind me to pay rent the 1st at 9",
            "remind me to pay rent at the end of the month at 5 pm",
            "remind me to call Sam this coming weekend",
            "remind me to call Sam in a couple days at 3 pm",
            "remind me to call Sam at Christmas",
            "remind me to take pills each night at 9 pm",
            "remind me to stretch every hour at 3",
            "remind me to water them in the mornings at 8",
            "remind me to take them twice a day at 8",
            "remind me to call Sam on Friday at midnight",
        )) {
            val command = read(said)
            assertTrue("$said -> $command", command is MyDayWords.Command.Refuse)
        }
    }

    @Test
    fun itAsksRatherThanPick() {
        val friday = LocalDateTime.of(2027, 1, 1, 8, 0)
        for (said in listOf("remind me to call Sam this Friday at 3 pm", "remind me to call Sam on Friday at 3 pm")) {
            assertEquals(said, MyDayWords.Command.Refuse(PhoneDayReminderWords.todayOrNextWeek("Friday")), read(said, friday))
        }
        assertEquals(
            MyDayWords.Command.Refuse(PhoneDayReminderWords.AM_OR_PM),
            read("remind me to call Sam tomorrow at 6", wednesday.withHour(20)),
        )
    }

    @Test
    fun aDottedTimeIsThatTime() {
        for (said in listOf("3.30pm", "3.30 p.m.", "15.30", "3:30 pm")) {
            assertEquals(said, LocalDateTime.of(2027, 1, 1, 15, 30), add("remind me to call Sam on Friday at $said").at)
        }
        assertEquals(LocalDateTime.of(2026, 12, 31, 15, 30), add("remind me to call Sam tomorrow at 3.30 pm").at)
        assertEquals(MyDay.Repeat.DAILY, add("remind me to take my pills every day at 8.30 pm").repeat)
    }

    @Test
    fun theTaskKeepsItsOwnWords() {
        assertEquals("say thank you", add("remind me on Friday to say thank you").text)
        assertEquals("reply ok", add("remind me on Friday to reply ok").text)
        assertEquals("call Sam", add("remind me to call Sam on Friday at 3 pm thanks").text)
        assertEquals("turn the heating on", add("remind me on Friday to turn the heating on").text)
        assertEquals("log in", add("remind me on Friday to log in").text)
        for (said in listOf("log in today at 3 pm", "turn the oven on at 5 pm tonight")) {
            assertNull(said, read("remind me to $said"))
        }
    }

    @Test
    fun moreWaysOfSayingWhenAreRefused() {
        for (said in listOf(
            "check what's on Friday at 3 pm",
            "tell Sam I can't do Friday at 3 pm",
            "buy tickets for Friday at 3 pm",
            "call Sam on Jan 5 at 3 pm",
            "call Sam on 5 Jan at 3 pm",
            "call Sam two weeks today at 3 pm",
            "call Sam the week after next at 3 pm",
            "call Sam the Friday after next at 3 pm",
            "call Sam Monday 5th at 3 pm",
            "call Sam next week sometime at 3 pm",
            "call Sam Friday about the lease at 3 pm",
            "call Sam on January 5 about rent at 3 pm",
            "take my pills every single day at 8 pm",
        )) {
            val command = read("remind me to $said")
            assertTrue("$said -> $command", command is MyDayWords.Command.Refuse)
        }
        assertTrue(read("remind me at 2 pm to call Sam on Friday at 5 pm") is MyDayWords.Command.Refuse)
    }

    @Test
    fun noAlarmIsOfferedForAnotherDay() {
        assertTrue(PhoneDayReminder.namesAnotherDay("wake me Friday at 7"))
        assertTrue(PhoneDayReminder.namesAnotherDay("wake me the day after tomorrow at 7"))
        assertFalse(PhoneDayReminder.namesAnotherDay("wake me tomorrow at 7"))
    }
}
