package com.jarvis.client.offline

import java.time.LocalDateTime
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Dates and "can you" questions, worked out by code rather than the phone's model. */
class PhoneDatesTest {

    private val now = LocalDateTime.of(2026, 12, 22, 15, 5)

    private fun ask(q: String) = PhoneDates.answer(q, now)

    @Test fun the_question_that_failed_on_the_phone() {
        assertEquals(
            "Christmas is on a Friday (Friday, 25 December 2026).",
            ask("what day of the week is christmas this year"),
        )
    }

    @Test fun today_and_the_time() {
        assertEquals("Today is Tuesday, 22 December 2026.", ask("What's the date today?"))
        assertEquals("Today is Tuesday, 22 December 2026.", ask("what day is it"))
        assertEquals("It is 3:05 PM on this phone.", ask("what time is it?"))
    }

    @Test fun other_dates() {
        assertEquals("3 days until Christmas (Friday, 25 December 2026).", ask("how many days until christmas?"))
        assertEquals("New Year's Day is Friday, 1 January 2027.", ask("when is new year's day"))
        assertEquals("US Thanksgiving is Thursday, 25 November 2027.", ask("when is thanksgiving"))
        assertEquals("3 March was on a Tuesday (Tuesday, 3 March 2026).", ask("what day is march 3 this year"))
        assertEquals("3 March is on a Wednesday (Wednesday, 3 March 2027).", ask("what day does 3rd of march 2027 fall on"))
        assertEquals("Christmas is on a Saturday (Saturday, 25 December 2027).", ask("what day is christmas next year"))
    }

    @Test fun the_other_question_that_failed_on_the_phone() {
        val said = ask("can you read my email or set a reminder")!!
        assertTrue(said, said.startsWith("Yes, on this phone: reminder."))
        assertTrue(said, said.endsWith("Not until your PC is back: email."))
    }

    @Test fun anything_else_is_left_alone() {
        for (q in listOf(
            "can you set a reminder to call mum at 5", "can you explain tides",
            "what day is the meeting", "when is my dentist appointment", "what is 30 february",
            "what day is february 30", "how many days until my holiday",
        )) {
            assertNull(q, ask(q))
        }
    }
}
