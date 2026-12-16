package com.jarvis.client

import com.jarvis.client.net.ChatLayout
import com.jarvis.client.net.HudLayout
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The phone's half of "rearrange the screens by chat" (2026-12-06): the pure
 * rules in `net/ChatLayout.kt`, on a plain JVM. The PC speaks the phone's OWN
 * card titles and groups to it; what is tested here is that every command goes
 * through [HudLayout]'s own reducer, that the three safety cards are never
 * hidden, and that undo is chat's own history and nothing more.
 */
class ChatLayoutTest {

    private val today = "brain.work.today"
    private val wiki = "brain.memory.wiki"

    private fun cmd(verb: String, card: String = "", region: String = "") =
        ChatLayout.Command("uc-1", verb, card, region)

    private fun root(json: String): JsonObject =
        JarvisJson.parseToJsonElement(json) as JsonObject

    @Test
    fun `a move puts the card at the end of the group it was asked for`() {
        val out = ChatLayout.apply(HudLayout.defaults(), cmd("move", today, HudLayout.COMPOSER))
        assertTrue(out.ok)
        assertEquals(HudLayout.COMPOSER, out.layout.sectionOf(today))
        assertEquals(today, out.layout.items(HudLayout.COMPOSER).last())
        assertEquals("Moved Today to the bottom.", out.said)
    }

    @Test
    fun `a move to where the card already is changes nothing and says so`() {
        val first = ChatLayout.apply(HudLayout.defaults(), cmd("move", today, HudLayout.COMPOSER)).layout
        val again = ChatLayout.apply(first, cmd("move", today, HudLayout.COMPOSER))
        assertTrue(again.ok)
        assertEquals(first, again.layout)
        assertTrue(again.said.contains("already"))
    }

    @Test
    fun `a move keeps every card exactly once`() {
        val out = ChatLayout.apply(HudLayout.defaults(), cmd("move", wiki, HudLayout.HERO)).layout
        val all = out.visibleCards()
        assertEquals(all.size, all.toSet().size)
        assertEquals(HudLayout.defaults().visibleCards().toSet(), all.toSet())
    }

    @Test
    fun `an unknown card, an indicator and an unknown place are refused with the same layout`() {
        val base = HudLayout.defaults()
        for (c in listOf(
            cmd("move", "nope", HudLayout.HERO),
            cmd("hide", "indicator.app-lock"),
            cmd("move", today, "left_rail"),
        )) {
            val out = ChatLayout.apply(base, c)
            assertFalse(c.toString(), out.ok)
            assertEquals(base, out.layout)
        }
    }

    @Test
    fun `hide takes an ordinary card off Home and show puts it back in its own group`() {
        val hidden = ChatLayout.apply(HudLayout.defaults(), cmd("hide", today))
        assertTrue(hidden.ok)
        assertFalse(hidden.layout.contains(today))
        assertEquals("Hid Today.", hidden.said)
        val shown = ChatLayout.apply(hidden.layout, cmd("show", today))
        assertTrue(shown.ok)
        assertEquals(HudLayout.card(today)!!.section, shown.layout.sectionOf(today))
    }

    @Test
    fun `hiding what is hidden and showing what shows are not errors`() {
        val hidden = ChatLayout.apply(HudLayout.defaults(), cmd("hide", today)).layout
        val twice = ChatLayout.apply(hidden, cmd("hide", today))
        assertTrue(twice.ok)
        assertEquals(hidden, twice.layout)
        val showing = ChatLayout.apply(HudLayout.defaults(), cmd("show", today))
        assertTrue(showing.ok)
        assertEquals(HudLayout.defaults(), showing.layout)
    }

    @Test
    fun `a move of a hidden card asks to show it first`() {
        val hidden = ChatLayout.apply(HudLayout.defaults(), cmd("hide", today)).layout
        val out = ChatLayout.apply(hidden, cmd("move", today, HudLayout.HERO))
        assertFalse(out.ok)
        assertFalse(out.layout.contains(today))
    }

    @Test
    fun `the three safety cards can be moved and are never hidden`() {
        for (id in listOf(HudLayout.APPROVALS, HudLayout.LIVE, HudLayout.EMERGENCY_STOP)) {
            val hide = ChatLayout.apply(HudLayout.defaults(), cmd("hide", id))
            assertFalse("$id was hidden", hide.ok)
            assertTrue(hide.layout.contains(id))
            val moved = ChatLayout.apply(HudLayout.defaults(), cmd("move", id, HudLayout.BODY))
            assertTrue("$id could not move", moved.ok)
            assertEquals(HudLayout.BODY, moved.layout.sectionOf(id))
            assertTrue(moved.layout.contains(id))
        }
    }

    @Test
    fun `a layout missing a safety card gets it back whatever the command`() {
        val broken = HudLayout.Layout(
            HudLayout.VERSION,
            HudLayout.SECTIONS.associateWith { s ->
                HudLayout.defaults().items(s).filter { it != HudLayout.EMERGENCY_STOP }
            },
        )
        val out = ChatLayout.apply(broken, cmd("move", today, HudLayout.HERO))
        assertTrue(out.layout.contains(HudLayout.EMERGENCY_STOP))
    }

    @Test
    fun `undo puts chat's last change back and redo does it again`() {
        val history = ChatLayout.History()
        val start = HudLayout.defaults()
        val moved = ChatLayout.apply(start, cmd("move", today, HudLayout.COMPOSER)).layout
        history.record(start, moved)
        val undone = history.undo(moved)
        assertTrue(undone.ok)
        assertEquals(start, undone.layout)
        val redone = history.redo(undone.layout)
        assertTrue(redone.ok)
        assertEquals(moved, redone.layout)
    }

    @Test
    fun `undo with nothing to undo, or after another change, is refused`() {
        val history = ChatLayout.History()
        val start = HudLayout.defaults()
        assertFalse(history.undo(start).ok)
        val moved = ChatLayout.apply(start, cmd("move", today, HudLayout.COMPOSER)).layout
        history.record(start, moved)
        val elsewhere = ChatLayout.apply(moved, cmd("hide", wiki)).layout
        assertNotEquals(moved, elsewhere)
        val out = history.undo(elsewhere)
        assertFalse(out.ok)
        assertEquals(elsewhere, out.layout)
        assertTrue(out.said.contains("another way"))
    }

    @Test
    fun `a new change clears redo and the history keeps only the newest`() {
        val history = ChatLayout.History(limit = 2)
        var layout = HudLayout.defaults()
        val started = layout
        for (id in listOf(today, wiki, "brain.work.jobs")) {
            val next = ChatLayout.apply(layout, cmd("hide", id)).layout
            history.record(layout, next)
            layout = next
        }
        val first = history.undo(layout)
        assertTrue(first.ok)
        val second = history.undo(first.layout)
        assertTrue(second.ok)
        val third = history.undo(second.layout)
        assertFalse("only the newest two can be taken back", third.ok)
        assertNotEquals(started, second.layout)
        val another = ChatLayout.apply(second.layout, cmd("hide", "brain.work.focus")).layout
        history.record(second.layout, another)
        assertFalse("a new change clears redo", history.redo(another).ok)
    }

    @Test
    fun `commands are read only when they are well formed`() {
        val parsed = ChatLayout.parseCommands(
            root(
                """{"ok":true,"commands":[
                    {"id":"uc-7","verb":"move","card":"brain.work.today","region":"composer"},
                    {"id":"uc-8","verb":"explode","card":"x","region":"y"},
                    {"id":"../etc","verb":"hide","card":"x","region":""},
                    {"id":"uc-9","verb":"undo"},
                    "not an object"
                ]}""",
            ),
        )
        assertEquals(listOf("uc-7", "uc-9"), parsed.map { it.id })
        assertEquals("composer", parsed.first().region)
        assertEquals(emptyList<ChatLayout.Command>(), ChatLayout.parseCommands(null))
        assertEquals(emptyList<ChatLayout.Command>(), ChatLayout.parseCommands(root("{}")))
    }

    @Test
    fun `the answer names this phone and carries nothing the page could reshape`() {
        val body = root(ChatLayout.answerBody("uc-3", false, "x".repeat(500)))
        assertEquals(setOf("id", "device", "ok", "said"), body.keys)
        assertEquals("\"phone\"", body.getValue("device").toString())
        assertEquals(200, body.getValue("said").toString().trim('"').length)
    }

    @Test
    fun `the doorbell, the routes and the groups are the PC's`() {
        assertEquals("ui", ChatLayout.EVENT)
        assertEquals("/api/ui/commands?device=phone", ChatLayout.COMMANDS_PATH)
        assertEquals("/api/ui/commands/result", ChatLayout.RESULT_PATH)
        assertEquals(HudLayout.SECTIONS.toSet(), ChatLayout.GROUP_WORDS.keys)
    }
}
