package com.jarvis.client

import com.jarvis.client.data.PhoneTriggers
import com.jarvis.client.data.PhoneTriggers.Kind
import com.jarvis.client.net.Briefing
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PhoneTriggersTest {

    private fun brief(vararg items: String, hidden: Boolean = false) = Briefing.Brief(
        id = "b1",
        heading = "Today",
        source = "now",
        made = null,
        missed = "",
        sections = listOf(
            Briefing.Section("calendar", "Calendar", "ok", "Dentist with Sam.", items.toList()),
        ),
        notIncluded = emptyList(),
        hidden = hidden,
        outsideLine = "",
    )

    @Test
    fun `only the chosen devices count`() {
        val car = PhoneTriggers.Device.of("AA:BB|My car")
        val buds = PhoneTriggers.Device.of("CC:DD|Buds")
        assertEquals(Kind.CAR, PhoneTriggers.kindFor("aa:bb", car, buds))
        assertEquals(Kind.HEADPHONES, PhoneTriggers.kindFor("CC:DD", car, buds))
        assertNull(PhoneTriggers.kindFor("EE:FF", car, buds))
        assertNull(PhoneTriggers.kindFor(null, car, buds))
        assertNull(PhoneTriggers.kindFor("AA:BB", null, null))
    }

    @Test
    fun `a stored device keeps its name`() {
        val device = PhoneTriggers.Device("AA:BB", "My car")
        assertEquals(device, PhoneTriggers.Device.of(device.stored()))
        assertNull(PhoneTriggers.Device.of(null))
        assertNull(PhoneTriggers.Device.of(""))
    }

    @Test
    fun `night is nine in the evening to four in the morning`() {
        assertTrue(PhoneTriggers.isNight(21))
        assertTrue(PhoneTriggers.isNight(3))
        assertFalse(PhoneTriggers.isNight(4))
        assertFalse(PhoneTriggers.isNight(20))
    }

    @Test
    fun `a dropped connection does not read twice`() {
        val hour = 3_600_000L
        assertTrue(PhoneTriggers.due(Kind.CAR, 5L, null))
        assertFalse(PhoneTriggers.due(Kind.CAR, hour - 1, 0L))
        assertTrue(PhoneTriggers.due(Kind.CAR, hour, 0L))
        assertFalse(PhoneTriggers.due(Kind.NIGHT, 9 * hour, 0L))
        assertTrue(PhoneTriggers.due(Kind.NIGHT, 10 * hour, 0L))
    }

    @Test
    fun `without the full say only a count is read`() {
        val words = PhoneTriggers.spoken(Kind.CAR, brief("9:00 Dentist with Sam", "Call Ana"), full = false)
        assertEquals("Your brief is ready. There are 2 things in it. Open Atlas to hear the details.", words)
        assertFalse(PhoneTriggers.spoken(Kind.CAR, brief("9:00 Dentist with Sam"), full = false).contains("Sam"))
        assertFalse(PhoneTriggers.spoken(Kind.CAR, brief(hidden = true), full = true).contains("Dentist"))
    }

    @Test
    fun `the full say reads the brief`() {
        val words = PhoneTriggers.spoken(Kind.HEADPHONES, brief("9:00 Dentist with Sam"), full = true)
        assertEquals("What you missed. Dentist with Sam. 9:00 Dentist with Sam.", words)
    }
}
