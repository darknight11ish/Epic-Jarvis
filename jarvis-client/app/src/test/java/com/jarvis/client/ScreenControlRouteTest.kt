package com.jarvis.client

import com.jarvis.client.net.ScreenAction
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.assertEquals
import org.junit.Test

class ScreenControlRouteTest {

    @Test
    fun `only the known actions come out of the route`() {
        val header = """{"screen_control":[{"action":"approve"},{"action":"scroll","dir":"down"},""" +
            """{"action":"type","text":"Hello"},{"action":"back"}]}"""
        // Three at most are read, and the unknown one is dropped.
        assertEquals(
            listOf(ScreenAction("scroll", dir = "down"), ScreenAction("type", text = "Hello")),
            ScreenAction.fromRoute(header),
        )
        assertEquals(emptyList<ScreenAction>(), ScreenAction.fromRoute("""{"screen_control":"back"}"""))
        assertEquals(emptyList<ScreenAction>(), ScreenAction.fromRoute(null))
        val long = """{"screen_control":[{"action":"type","text":"${"x".repeat(301)}"}]}"""
        assertEquals(emptyList<ScreenAction>(), ScreenAction.fromRoute(long))
    }

    @Test
    fun `a button is matched by its words, without its count`() {
        val labels = listOf("Brain", "Jobs · 3", "Settings")
        assertEquals(listOf(1), ScreenAction.matching("jobs", labels))
        assertEquals(listOf(0), ScreenAction.matching("Brain", labels))
        assertEquals(emptyList<Int>(), ScreenAction.matching("approve", labels))
        assertEquals(listOf(0, 1), ScreenAction.matching("Open", listOf("Open chat", "Open notes")))
    }

    @Test
    fun `typed words go in at the cursor`() {
        assertEquals("buy oat milk", ScreenAction.inserted("buy", 3, 3, "oat milk"))
        assertEquals("Hello", ScreenAction.inserted("", 0, 0, "Hello"))
        assertEquals("a b", ScreenAction.inserted("a x", 2, 3, "b"))
    }

    @Test
    fun an_old_action_is_dropped() {
        assertTrue(ScreenAction.stillWanted(1_000, 1_500))
        assertFalse(ScreenAction.stillWanted(1_000, 1_000 + ScreenAction.MAX_AGE_MS + 1))
    }
}
