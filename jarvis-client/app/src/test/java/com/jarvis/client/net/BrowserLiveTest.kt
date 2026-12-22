package com.jarvis.client.net

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class BrowserLiveTest {
    private fun obj(s: String) = Json.parseToJsonElement(s) as JsonObject

    @Test
    fun idleHasNoPictureAndNoLine() {
        val s = BrowserLive.parse(obj("""{"ok":true,"running":false,"words":"Atlas is not working on a website right now."}"""))
        assertFalse(s.running)
        assertNull(s.jpeg)
    }

    @Test
    fun runningCarriesTheLineAndThePicture() {
        val s = BrowserLive.parse(obj(
            """{"ok":true,"running":true,"site":"evergreenbeauty.example","step":2,"total":5,
               "words":"Atlas is working on evergreenbeauty.example, step 2 of 5.","jpeg":"AAEC/w=="}"""))
        assertTrue(s.running)
        assertEquals("evergreenbeauty.example", s.site)
        assertEquals(2, s.step)
        assertEquals(5, s.total)
        assertEquals("AAEC/w==", s.jpeg)
    }

    @Test
    fun aPictureThatIsNotBase64IsDropped() {
        val s = BrowserLive.parse(obj("""{"running":true,"jpeg":"<script>"}"""))
        assertNull(s.jpeg)
    }

    @Test
    fun switchedOffSaysWhy() {
        val s = BrowserLive.parse(obj("""{"running":true,"picture_words":"Watching a website job is switched off."}"""))
        assertNull(s.jpeg)
        assertTrue(s.pictureWords.startsWith("Watching"))
    }

    @Test
    fun aPictureIsAskedForOnlyWhileWatching() {
        assertEquals("/api/browser/live", BrowserLive.pathFor(false))
        assertEquals("/api/browser/live?picture=1", BrowserLive.pathFor(true))
        assertTrue(BrowserLive.pollMs(true) < BrowserLive.pollMs(false))
    }
}
