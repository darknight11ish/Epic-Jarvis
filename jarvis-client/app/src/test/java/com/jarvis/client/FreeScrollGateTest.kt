package com.jarvis.client

import com.jarvis.client.data.FreeScrollGate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The check before free scrolling goes on (2026-12-30). */
class FreeScrollGateTest {

    private fun asked(gate: FreeScrollGate, at: Long = 1_000L): FreeScrollGate.Ask {
        gate.request(at)
        return gate.asked.value!!
    }

    @Test
    fun aFreshRequestIsShownOnce() {
        val gate = FreeScrollGate()
        val ask = asked(gate)
        assertTrue(gate.take(ask, 1_500L, phoneLocked = false))
        assertNull(gate.asked.value)
        assertFalse(gate.take(ask, 1_600L, phoneLocked = false))
        assertTrue(gate.stillWanted(ask))
    }

    @Test
    fun aLockedPhoneShowsNothing() {
        val gate = FreeScrollGate()
        val ask = asked(gate)
        assertFalse(gate.take(ask, 1_500L, phoneLocked = true))
        assertNull(gate.asked.value)
    }

    @Test
    fun anOldRequestNeverPopsUpLater() {
        val gate = FreeScrollGate()
        val ask = asked(gate)
        assertFalse(gate.take(ask, 1_000L + FreeScrollGate.SHOW_WITHIN_MS + 1, phoneLocked = false))
        assertNull(gate.asked.value)
    }

    @Test
    fun sayingOffDropsTheRequestEvenWhileTheCheckShows() {
        val gate = FreeScrollGate()
        val ask = asked(gate)
        assertTrue(gate.take(ask, 1_100L, phoneLocked = false))
        gate.cancel()
        assertFalse(gate.stillWanted(ask))
    }

    @Test
    fun aNewerRequestReplacesAnOlderOne() {
        val gate = FreeScrollGate()
        val first = asked(gate)
        val second = asked(gate, 2_000L)
        assertFalse(gate.take(first, 2_100L, phoneLocked = false))
        assertEquals(second, gate.asked.value)
        assertTrue(gate.take(second, 2_100L, phoneLocked = false))
    }
}
