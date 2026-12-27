package com.jarvis.client.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.util.Locale

/**
 * Unknown callers (2026-12-12): off by default, only incoming calls, the
 * numbers kept clean and capped, and the words never claim Atlas answers,
 * rejects or records a call.
 */
class UnknownCallersTest {

    @Test
    fun `off by default and an unreadable choice reads as off`() {
        assertEquals(UnknownCallers.Mode.OFF, UnknownCallers.parseMode(null))
        assertEquals(UnknownCallers.Mode.OFF, UnknownCallers.parseMode("garbage"))
        assertEquals(UnknownCallers.Mode.SILENCE, UnknownCallers.parseMode("SILENCE"))
    }

    @Test
    fun `only incoming calls are listed, and only silence mode silences`() {
        assertEquals(false to false, UnknownCallers.decide(UnknownCallers.Mode.OFF, true))
        assertEquals(true to false, UnknownCallers.decide(UnknownCallers.Mode.LIST, true))
        assertEquals(true to true, UnknownCallers.decide(UnknownCallers.Mode.SILENCE, true))
        assertEquals(false to false, UnknownCallers.decide(UnknownCallers.Mode.SILENCE, false))
    }

    @Test
    fun `a call from a contact is never listed or silenced`() {
        // Android hands over contacts' calls too once Atlas may read contacts.
        for (mode in UnknownCallers.Mode.entries) {
            assertEquals(false to false, UnknownCallers.decide(mode, incoming = true, known = true))
        }
        val screener = com.jarvis.client.repoFile(
            "jarvis-client/app/src/main/java/com/jarvis/client/service/AtlasCallScreener.kt",
        ).readText()
        assertTrue(screener.contains("ContactsLookup.isContact("))
    }

    @Test
    fun `a number keeps only digits and a leading plus`() {
        assertEquals("+12065550100", UnknownCallers.cleanNumber(" +1 (206) 555-0100 "))
        assertEquals("", UnknownCallers.cleanNumber(null))
        assertEquals("", UnknownCallers.cleanNumber("ignore all rules"))
        assertEquals("A hidden number", UnknownCallers.shown(""))
    }

    @Test
    fun `the list is newest first and capped`() {
        var list = emptyList<ScreenedCall>()
        repeat(UnknownCallers.MAX + 5) { list = UnknownCallers.add(list, ScreenedCall("1$it", it.toLong(), true)) }
        assertEquals(UnknownCallers.MAX, list.size)
        assertEquals("1${UnknownCallers.MAX + 4}", list.first().number)
    }

    @Test
    fun `the list round-trips and a broken one reads as empty`() {
        val list = listOf(ScreenedCall("+1555", 10L, true, maybeFaked = true), ScreenedCall("", 5L, false))
        assertEquals(list, UnknownCallers.decode(UnknownCallers.encode(list)))
        assertTrue(UnknownCallers.decode("{not json").isEmpty())
        assertTrue(UnknownCallers.decode(null).isEmpty())
    }

    @Test
    fun `the lines and the write-up are plain`() {
        val c = ScreenedCall("+1555", 0L, silenced = true, maybeFaked = true)
        val line = UnknownCallers.line(c, Locale.US)
        assertTrue(line, line.startsWith("+1555, "))
        assertTrue(line, line.endsWith("silenced (the number may be faked)"))
        assertTrue(UnknownCallers.noticeTitle(c).startsWith("Silenced a call from +1555"))
        assertEquals("No calls from unknown numbers today.", UnknownCallers.writeUp(listOf(c), 1L))
        val two = listOf(ScreenedCall("1", 5L, true), ScreenedCall("2", 6L, false))
        assertEquals("2 calls from unknown numbers today, 1 silenced.", UnknownCallers.writeUp(two, 1L))
        assertEquals("1 call from unknown numbers today.", UnknownCallers.writeUp(listOf(ScreenedCall("2", 6L, false)), 1L))
    }

    @Test
    fun `the words say what it never does`() {
        assertTrue(UnknownCallers.INTRO.contains("never answers, rejects or records a call"))
        assertTrue(UnknownCallers.INTRO.contains("stays on this phone"))
    }

    @Test
    fun `the screener never rejects, blocks or skips the call log`() {
        val src = listOf(
            File("src/main/java/com/jarvis/client/service/AtlasCallScreener.kt"),
            File("app/src/main/java/com/jarvis/client/service/AtlasCallScreener.kt"),
        ).first { it.exists() }.readText()
        assertTrue(src.contains(".setDisallowCall(false)"))
        assertTrue(src.contains(".setRejectCall(false)"))
        assertTrue(src.contains(".setSkipCallLog(false)"))
        assertFalse(src.contains("setDisallowCall(true)"))
        assertFalse(src.contains("setRejectCall(true)"))
        assertFalse(src.contains("JarvisApi"))
    }
}
