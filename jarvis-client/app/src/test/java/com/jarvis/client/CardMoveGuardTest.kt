package com.jarvis.client

import com.jarvis.client.net.HudLayout
import com.jarvis.client.ui.approval.cardPositionKey
import com.jarvis.client.ui.screens.hudCardFocus
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Test

class CardMoveGuardTest {
    @Test
    fun `a card that moves up gets a new position key`() {
        assertNotEquals(cardPositionKey(listOf("a", "b"), "b"), cardPositionKey(listOf("b"), "b"))
        // The heading above the first card goes when only one is left.
        assertNotEquals(cardPositionKey(listOf("a", "b"), "a"), cardPositionKey(listOf("a"), "a"))
    }

    @Test
    fun `a card that stays put keeps its key`() {
        assertEquals(
            cardPositionKey(listOf("a", "b"), "a"),
            cardPositionKey(listOf("a", "c", "d"), "a"),
        )
    }

    @Test
    fun `the waiting button goes to the card, and to the history only when none waits`() {
        assertEquals("a", hudCardFocus(HudLayout.APPROVALS, listOf("a", "b")))
        assertNull(hudCardFocus(HudLayout.APPROVALS, emptyList()))
        assertNull(hudCardFocus(HudLayout.LIVE, listOf("a")))
    }
}
