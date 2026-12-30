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
    fun onFridaySaidOnFridayIsNextWeek() {
        val friday = LocalDateTime.of(2027, 1, 1, 8, 0)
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
    fun noAlarmIsOfferedForAnotherDay() {
        assertTrue(PhoneDayReminder.namesAnotherDay("wake me Friday at 7"))
        assertTrue(PhoneDayReminder.namesAnotherDay("wake me the day after tomorrow at 7"))
        assertFalse(PhoneDayReminder.namesAnotherDay("wake me tomorrow at 7"))
    }
}
