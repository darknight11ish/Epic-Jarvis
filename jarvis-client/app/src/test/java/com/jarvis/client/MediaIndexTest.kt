package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.MediaIndex
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** "Searchable recordings and videos" on the phone, read-only (2026-12-12). */
class MediaIndexTest {
    private fun obj(s: String): JsonObject = Json.parseToJsonElement(s).jsonObject

    @Test
    fun `the path is the PC's read route`() {
        assertEquals("/api/media-index", MediaIndex.PATH)
    }

    @Test
    fun `the PC's own words and counts are read`() {
        val v = MediaIndex.view(obj(
            """{"enabled": true, "waiting": false, "files": 12, "lines": 340, "screen_lines": 20,
               "line": "On. 12 recordings indexed so far.", "disclosure": "Words are kept on this PC."}""",
        ))
        assertTrue(v.enabled)
        assertFalse(v.waiting)
        assertEquals("On. 12 recordings indexed so far.", v.line)
        assertEquals("Words are kept on this PC.", v.disclosure)
        assertEquals("12 recordings, 340 stored lines (20 of them read from the screen).", MediaIndex.countsLine(v))
    }

    @Test
    fun `one of each reads in the singular, and no screen lines says nothing about the screen`() {
        val v = MediaIndex.view(obj("""{"enabled": true, "files": 1, "lines": 1, "screen_lines": 0}"""))
        assertEquals("1 recording, 1 stored line.", MediaIndex.countsLine(v))
    }

    @Test
    fun `a missing count is never shown as zero`() {
        val v = MediaIndex.view(obj("""{"enabled": false, "line": "Off."}"""))
        assertFalse(v.enabled)
        assertNull(MediaIndex.countsLine(v))
        assertNull(v.disclosure)
    }

    @Test
    fun `a count sent as text is not trusted`() {
        val v = MediaIndex.view(obj("""{"files": "12", "lines": 3}"""))
        assertNull(v.files)
        assertNull(MediaIndex.countsLine(v))
    }

    @Test
    fun `failures say what happened`() {
        assertEquals(MediaIndex.OLD_PC, MediaIndex.failure(ApiError.NotFound))
        assertEquals(MediaIndex.NOT_NOW, MediaIndex.failure(ApiError.NotAvailable))
        assertNull(MediaIndex.failure(ApiError.BadToken))
    }
}
