package com.jarvis.client

import com.jarvis.client.data.Look
import com.jarvis.client.net.AppSettingRoute
import com.jarvis.client.net.NeedsYouCard
import com.jarvis.client.net.Notice
import com.jarvis.client.net.PendingItem
import com.jarvis.client.net.Raised
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The floating "Atlas needs you" card (2026-12-19, net/NeedsYouCard.kt): off
 * by default, newest card first, only the PC's own words, a close that holds
 * until a new card arrives, and the same words as the desktop's
 * (jarvis-desktop/src/needs-you-card.js).
 */
class NeedsYouCardTest {

    private fun card(id: String, raised: Raised? = null) = PendingItem(
        id = id,
        title = "Card $id",
        detail = "secret payload",
        notice = Notice(title = "Card $id", summary = "Short $id", body = "Words for $id"),
        raised = raised,
    )

    @Test
    fun offByDefaultAndReachableByChat() {
        assertFalse(Look().needsYouCard)
        assertEquals(listOf("on", "off"), AppSettingRoute.PHONE_KEYS.getValue("needs_you_card"))
    }

    @Test
    fun newestFirstWithOnlyThePcsOwnWords() {
        val items = NeedsYouCard.items(listOf(card("1"), card("2", Raised(source = "a web page", quote = "do it now"))))
        assertEquals(listOf("2", "1"), items.map { it.id })
        assertEquals("From a web page", items[0].source)
        assertEquals(NeedsYouCard.FROM_PC, items[1].source)
        assertEquals("Short 2", items[0].summary)
        assertEquals("Words for 2", items[0].body)
        for (i in items) {
            assertFalse(i.toString().contains("secret payload"))
            assertFalse(i.toString().contains("do it now"))
        }
        val bare = NeedsYouCard.items(listOf(PendingItem(id = "3", action = "send_email")))
        assertEquals(NeedsYouCard.NO_WORDS, bare.single().body)
        assertTrue(bare.single().title.isNotBlank())
    }

    @Test
    fun showsOnlyWhenOnOffHomeAndSomethingIsStillOpen() {
        val items = NeedsYouCard.items(listOf(card("1"), card("2")))
        assertFalse(NeedsYouCard.shown(enabled = false, onHome = false, items = items, closed = emptySet()))
        assertFalse(NeedsYouCard.shown(enabled = true, onHome = true, items = items, closed = emptySet()))
        assertTrue(NeedsYouCard.shown(enabled = true, onHome = false, items = items, closed = emptySet()))
        assertFalse(NeedsYouCard.shown(enabled = true, onHome = false, items = items, closed = setOf("1", "2")))
        val later = NeedsYouCard.items(listOf(card("1"), card("2"), card("3")))
        assertTrue("a new card brings it back", NeedsYouCard.shown(true, false, later, setOf("1", "2")))
        assertEquals(listOf("3"), NeedsYouCard.open(later, setOf("1", "2")).map { it.id })
    }

    @Test
    fun stepsCountsAndPositions() {
        assertEquals(2, NeedsYouCard.step(0, 3, -1))
        assertEquals(0, NeedsYouCard.step(2, 3, 1))
        assertEquals(0, NeedsYouCard.step(0, 0, 1))
        assertEquals("", NeedsYouCard.position(0, 1))
        assertEquals("2 of 4", NeedsYouCard.position(1, 4))
        assertEquals("", NeedsYouCard.badge(1))
        assertEquals("4", NeedsYouCard.badge(4))
        assertEquals("9+", NeedsYouCard.badge(12))
    }

    @Test
    fun theDesktopSaysTheSameWords() {
        val js = listOf(
            java.io.File("../../jarvis-desktop/src/needs-you-card.js"),
            java.io.File("../jarvis-desktop/src/needs-you-card.js"),
        ).first { it.isFile }.readText()
        for (w in listOf(NeedsYouCard.KICKER, NeedsYouCard.ANSWER, NeedsYouCard.NO_WORDS, NeedsYouCard.FROM_PC,
            NeedsYouCard.PREVIOUS, NeedsYouCard.NEXT)) {
            assertTrue("desktop says \"$w\"", js.contains("\"$w\""))
        }
    }
}
