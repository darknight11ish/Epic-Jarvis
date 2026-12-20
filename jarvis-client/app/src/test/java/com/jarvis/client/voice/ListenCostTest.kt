package com.jarvis.client.voice

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** The wake listener's own cost, once a minute (field test, 2026-12-13). */
class ListenCostTest {
    @Test
    fun saysNothingUntilAMinuteHasPassed() {
        val c = ListenCost()
        assertNull(c.add(8_000_000L, 1, 0L))
        assertNull(c.add(8_000_000L, 1, 59_999L))
    }

    @Test
    fun averagesThePerStepWorkAndItsShareOfACore() {
        val c = ListenCost()
        c.add(4_000_000L, 1, 0L)
        val line = c.add(12_000_000L, 1, 60_000L)
        assertEquals("listening: 8.0 ms of work per 80 ms step (about 10% of one core), 2 steps", line)
    }

    @Test
    fun startsAgainAfterEachLine() {
        val c = ListenCost(everyMs = 1_000L)
        c.add(80_000_000L, 1, 0L)
        c.add(0L, 1, 1_000L)
        assertNull(c.add(16_000_000L, 1, 1_500L))
        assertEquals(
            "listening: 16.0 ms of work per 80 ms step (about 20% of one core), 1 steps",
            c.add(0L, 0, 2_000L),
        )
    }

    @Test
    fun noStepsNoLine() {
        val c = ListenCost(everyMs = 10L)
        c.add(0L, 0, 0L)
        assertNull(c.add(5L, 0, 100L))
    }
}
