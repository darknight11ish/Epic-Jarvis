package com.jarvis.client.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** [PickUp]: the one-line offer to reopen the last chat. The same rules as the desktop's pickUpRow (hud-history.js). */
class PickUpTest {
    private val now = 1_800_000_000L

    private fun row(
        id: String,
        updated: Long? = now - 60,
        title: String = "Planning the trip",
        kind: String = "chat",
        archived: Boolean = false,
        turns: Int? = 6,
        pinned: Boolean = false,
        tagId: Int? = null,
    ) = ChatLog.Summary(
        id = id, title = title, started = updated, updated = updated, turns = turns, device = null,
        hasVoice = false, tainted = false, kind = kind, archived = archived, pinned = pinned, tagId = tagId,
    )

    @Test
    fun `offers the newest chat that is not the one open`() {
        val offer = PickUp.pick(listOf(row("here"), row("last"), row("older")), current = "here", skipped = null, nowSeconds = now)
        assertEquals("last", offer?.id)
        assertEquals("Pick up where we left off: “Planning the trip”?", offer?.words)
        assertEquals("Pick up where we left off: “What did I miss?”", PickUp.words("What did I miss?"))
    }

    @Test
    fun `only the last chat is ever offered`() {
        // The newest is too old: an older row is never offered in its place.
        assertNull(PickUp.pick(listOf(row("a", updated = now - 9 * 86_400), row("b")), null, null, now))
        assertNull(PickUp.pick(listOf(row("a", archived = true), row("b")), null, null, now))
        assertNull(PickUp.pick(listOf(row("a", kind = "support"), row("b")), null, null, now))
    }

    @Test
    fun `not now hides that chat`() {
        assertNull(PickUp.pick(listOf(row("a")), null, skipped = "a", nowSeconds = now))
    }

    @Test
    fun `live chats can be picked up, and nothing is offered from nothing`() {
        assertEquals("a", PickUp.pick(listOf(row("a", kind = "live")), null, null, now)?.id)
        assertNull(PickUp.pick(emptyList(), null, null, now))
        assertNull(PickUp.pick(listOf(row("a", updated = null)), null, null, now))
    }

    @Test
    fun `a quick question is never offered`() {
        for (turns in listOf(null, 1, 2, 4)) {
            val quick = row("sum", title = "what is five plus three", turns = turns)
            // Nor is an older chat offered in its place.
            assertNull(PickUp.pick(listOf(quick, row("older")), null, null, now))
        }
        assertEquals("a", PickUp.pick(listOf(row("a", turns = 5)), null, null, now)?.id)
        assertEquals("a", PickUp.pick(listOf(row("a", turns = 2, pinned = true)), null, null, now)?.id)
        assertEquals("a", PickUp.pick(listOf(row("a", turns = 2, tagId = 3)), null, null, now)?.id)
    }

    @Test
    fun `titles stay one short line`() {
        assertEquals("(no title)", PickUp.shortTitle("   "))
        assertEquals("(no title)", PickUp.shortTitle(ChatLog.UNTITLED))
        assertEquals("a b", PickUp.shortTitle("a\n  b"))
        assertTrue(PickUp.shortTitle("x".repeat(200)).length <= PickUp.TITLE_MAX)
    }

    @Test
    fun `the switch is read from the PC and off when it is missing`() {
        assertFalse(PickUp.on(null))
        val on = Manner.View("warm", "", "", "", emptyList(), touches = listOf(Manner.Touch("pick_up", "t", "", true)))
        val off = on.copy(touches = listOf(Manner.Touch("pick_up", "t", "", false)))
        assertTrue(PickUp.on(on))
        assertFalse(PickUp.on(off))
        assertFalse(PickUp.on(on.copy(touches = emptyList())))
    }
}
