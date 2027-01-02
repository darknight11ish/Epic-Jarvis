package com.jarvis.client.offline

import com.jarvis.client.LinkState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PcDownTest {
    @Test
    fun aShortStaleSpellIsNotADisconnect() {
        assertFalse(PcDown.isDown(shown = false, link = LinkState.CONNECTED, stale = true))
        assertTrue(PcDown.isDown(shown = false, link = LinkState.RECONNECTING, stale = true))
        assertTrue(PcDown.isDown(shown = false, link = LinkState.OFFLINE, stale = true))
    }

    @Test
    fun onceUpItStaysUntilTheLinkIsTrustedAgain() {
        assertTrue(PcDown.isDown(shown = true, link = LinkState.RECONNECTING, stale = true))
        assertTrue(PcDown.isDown(shown = true, link = LinkState.CONNECTED, stale = true))
        assertFalse(PcDown.isDown(shown = true, link = LinkState.CONNECTED, stale = false))
    }

    @Test
    fun theWordingHoldsStillWhileThePcCannotBeReached() {
        listOf(null, "Your PC isn't answering.", "This device can't find your PC by its name.", "Stream ended after 9ms")
            .forEach { assertEquals(PcDownWords.NO_REACH, PcDownWords.steady(it, "x")) }
        assertEquals("key refused", PcDownWords.steady("Token refused", "key refused"))
        assertEquals("problem", PcDownWords.why("Server said 502", "problem"))
    }

    @Test
    fun theCardOpensEachDropAndClosingItKeepsTheBanner() {
        PcDown.back()
        PcDown.openCard()
        assertFalse(PcDown.now.value.card)
        PcDown.began(5L)
        PcDown.began(9L)
        PcDown.announce()
        assertEquals(PcDown.Now(since = 5L, shown = true, card = true), PcDown.now.value)
        PcDown.closeCard()
        assertTrue(PcDown.now.value.shown)
        PcDown.openCard()
        assertTrue(PcDown.now.value.card)
        PcDown.back()
        assertEquals(PcDown.Now(), PcDown.now.value)
    }
}
