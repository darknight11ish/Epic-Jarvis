package com.jarvis.client.voice

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class WakeTimingTest {

    @Test
    fun `nothing is logged before the PC has answered`() {
        val t = WakeTiming()
        assertNull(t.summary())
        t.heard(1_000)
        assertNull(t.summary())
        t.sent(2_500, 600)
        assertNull(t.summary())
    }

    @Test
    fun `an ordinary wake reports the clip and the PC's answer`() {
        val t = WakeTiming()
        t.heard(1_000)
        t.sent(2_500, 600)
        assertTrue(t.answered(3_300))
        assertEquals(
            "heard->sent 1500 ms (of which waiting for the pause 600 ms), PC answered 800 ms",
            t.summary(),
        )
    }

    @Test
    fun `a wake that opens Live reports the delay from the end of speech`() {
        val t = WakeTiming()
        t.heard(1_000)
        t.sent(2_500, 600)
        t.answered(3_300)
        t.listening(3_700)
        t.line(3_900)
        // End of speech was 600 ms before the clip went: 600 + (3700 - 2500).
        assertEquals(
            "heard->sent 1500 ms (of which waiting for the pause 600 ms), PC answered 800 ms, " +
                "Live listening +400 ms, \"I'm listening\" playing +200 ms, " +
                "end of speech to Live listening about 1800 ms",
            t.summary(),
        )
    }

    @Test
    fun `only the first clip and the first answer of a wake count`() {
        val t = WakeTiming()
        t.heard(0)
        t.sent(1_000, 500)
        assertTrue(t.answered(1_500))
        // The follow-up sentence after a bare "Hey Atlas." goes through the same path.
        t.sent(5_000, 400)
        assertFalse(t.answered(6_000))
        assertEquals(1_000L, t.last?.sentAt)
        assertEquals(1_500L, t.last?.answeredAt)
    }

    @Test
    fun `Live started long after the wake is not counted as that wake`() {
        val t = WakeTiming()
        t.heard(0)
        t.sent(1_000, 500)
        t.answered(1_500)
        t.listening(1_500 + WakeTiming.FRESH_MS + 1)
        t.line(1_500 + WakeTiming.FRESH_MS + 2)
        assertNull(t.last?.listeningAt)
        assertNull(t.last?.lineAt)
    }

    @Test
    fun `a new wake forgets the old one`() {
        val t = WakeTiming()
        t.heard(0)
        t.sent(1_000, 500)
        t.answered(1_500)
        t.heard(10_000)
        assertNull(t.summary())
        assertFalse(t.answered(11_000))
    }
}
