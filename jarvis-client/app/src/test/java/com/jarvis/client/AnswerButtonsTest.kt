package com.jarvis.client

import com.jarvis.client.net.AnswerButtons
import com.jarvis.client.net.ChatChunkParser
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Buttons inside answers (backend/jarvis_answer_buttons.py, 2026-12-12). The
 * lines below are exactly what that module's `stream_line` writes, so the
 * phone reads the PC's own bytes; the desktop reads the same lines in
 * jarvis-desktop/tests/answer-buttons.mjs.
 */
class AnswerButtonsTest {

    @Test
    fun `choices are read as their own words`() {
        val b = AnswerButtons.fromLine(""": jarvis-buttons {"kind":"choices","options":["Tuesday","Thursday"]}""")
        assertEquals(AnswerButtons.Buttons.Choices(listOf("Tuesday", "Thursday")), b)
    }

    @Test
    fun `confirm sends plain words that approve nothing`() {
        val b = AnswerButtons.fromLine(
            """: jarvis-buttons {"kind":"confirm","yes":"Do it","no":"Not now","send_yes":"Yes, go ahead.","send_no":"No, not now."}""",
        ) as AnswerButtons.Buttons.Confirm
        assertEquals("Do it", b.yes)
        assertEquals("Yes, go ahead.", b.sendYes)
        assertEquals("No, not now.", b.sendNo)
    }

    @Test
    fun `a number range becomes a slider that snaps to its step`() {
        val b = AnswerButtons.fromLine(""": jarvis-buttons {"kind":"number","min":0,"max":100,"step":1,"value":50}""")
            as AnswerButtons.Buttons.Number
        assertEquals(50, b.value)
        assertEquals(99, b.stops)
        assertEquals(72, AnswerButtons.snap(b, 71.6f))
        assertEquals(100, AnswerButtons.snap(b, 140f))
        val wide = AnswerButtons.Buttons.Number(0, 600, 10, 300)
        assertEquals(310, AnswerButtons.snap(wide, 306f))
    }

    @Test
    fun `anything odd draws nothing`() {
        assertNull(AnswerButtons.fromLine(": jarvis-status working"))
        assertNull(AnswerButtons.fromLine(": jarvis-buttons {not json"))
        assertNull(AnswerButtons.fromLine(""": jarvis-buttons {"kind":"choices","options":["only"]}"""))
        assertNull(AnswerButtons.fromLine(""": jarvis-buttons {"kind":"number","min":5,"max":2}"""))
        assertNull(AnswerButtons.fromLine(""": jarvis-buttons {"kind":"launch"}"""))
        assertNull(AnswerButtons.fromLine("""data: {"kind":"confirm"}"""))
        val many = AnswerButtons.fromLine(""": jarvis-buttons {"kind":"choices","options":["a","b","c","d","e","f","g"]}""")
            as AnswerButtons.Buttons.Choices
        assertEquals(6, many.options.size)
    }

    @Test
    fun `the owner's pick, Something else and layout are read, and anything odd in them is dropped`() {
        val b = AnswerButtons.fromLine(
            """: jarvis-buttons {"kind":"choices","options":["Rome","Paris"],"pick":0,"other":"Something else","layout":"row"}""",
        )
        assertEquals(AnswerButtons.Buttons.Choices(listOf("Rome", "Paris"), 0, "Something else", "row"), b)
        val odd = AnswerButtons.fromLine(
            """: jarvis-buttons {"kind":"choices","options":["Rome","Paris"],"pick":7,"other":"","layout":"grid"}""",
        )
        assertEquals(AnswerButtons.Buttons.Choices(listOf("Rome", "Paris")), odd)
    }

    @Test
    fun `the parser hands the buttons over and they are not text`() {
        val r = ChatChunkParser.consume(""": jarvis-buttons {"kind":"confirm"}""")
        assertTrue(r is ChatChunkParser.Result.Buttons)
        assertTrue((r as ChatChunkParser.Result.Buttons).buttons is AnswerButtons.Buttons.Confirm)
        assertEquals(ChatChunkParser.Result.Ignored, ChatChunkParser.consume(": keepalive"))
    }
}
