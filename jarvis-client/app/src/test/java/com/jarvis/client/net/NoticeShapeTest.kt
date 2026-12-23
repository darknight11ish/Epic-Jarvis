package com.jarvis.client.net

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class NoticeShapeTest {
    @Test
    fun aShortNoticeIsLeftAlone() {
        val s = NoticeShape.shape("Disk is nearly full.")
        assertEquals("Disk is nearly full.", s.headline)
        assertTrue(s.lines.isEmpty())
    }

    @Test
    fun aLongNoticeBecomesAHeadlineAndAList() {
        val s = NoticeShape.shape((1..60).joinToString("; ") { "pull request #$it is waiting" })
        assertEquals("pull request #1 is waiting", s.headline)
        assertEquals(NoticeShape.LINES, s.lines.size)
        assertEquals("and 41 more", s.lines.last())
    }

    @Test
    fun oneHugeSentenceIsCut() {
        val s = NoticeShape.shape("word ".repeat(80))
        assertTrue(s.headline.length <= NoticeShape.HEADLINE)
        assertTrue(s.headline.endsWith("\u2026"))
        assertEquals(1, s.lines.size)
    }

    @Test
    fun thePcsRowsAreReadWithTheirDetail() {
        val body = Json.parseToJsonElement(
            """{"items":[{"message":"Pull requests: 2 running","detail":["#1 waiting","#2 waiting"]},{"level":"note"}]}""",
        ).jsonObject
        val rows = NoticeShape.findings(body)
        assertEquals(1, rows.size)
        assertEquals("Pull requests: 2 running", rows[0].headline)
        assertEquals(listOf("#1 waiting", "#2 waiting"), rows[0].lines)
    }
}
