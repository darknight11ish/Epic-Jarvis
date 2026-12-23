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
    ) = ChatLog.Summary(
        id = id, title = title, started = updated, updated = updated, turns = 4, device = null,
        hasVoice = false, tainted = false, kind = kind, archived = archived,
    )

    private fun turn(text: String, role: String = "assistant") =
        ChatLog.Turn(role = role, text = text, at = null, provenance = null, readOutside = false)

    private fun said(text: String, role: String = "assistant") =
        PickUp.question(listOf(turn("hi", "user"), turn(text, role)))

    @Test
    fun `picks the newest chat that is not the one open`() {
        val row = PickUp.pick(listOf(row("here"), row("last"), row("older")), current = "here", skipped = null, nowSeconds = now)
        assertEquals("last", row?.id)
        assertEquals("Atlas asked: “Which day?”", PickUp.Offer("last", "Which day?").words)
    }

    @Test
    fun `only the last chat, and only from the last half hour`() {
        assertNull(PickUp.pick(listOf(row("a", updated = now - 31 * 60), row("b")), null, null, now))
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
    fun `offered only when Atlas is waiting on an answer`() {
        assertEquals("Which one should I use?", said("I found two dates. Which one should I use?"))
        assertEquals("Which day suits you?", said("Here they are:\n- **Monday**\n\nWhich day suits you?"))
        assertNull(said("5 miles is 8.05 km, and 180 F is 82.2 C."))
        assertNull(said("Done. Anything else I can help with?"))
        assertNull(said("Shall I book it? I can also wait."))
        assertNull(said("Which one?", role = "user"))
        assertNull(PickUp.question(emptyList()))
        assertTrue(said("x ".repeat(200) + "?")!!.length <= PickUp.QUESTION_MAX)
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
