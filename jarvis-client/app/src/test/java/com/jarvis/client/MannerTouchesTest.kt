package com.jarvis.client

import com.jarvis.client.net.Manner
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Personal touches (2026-12-12): the phone draws the PC's own list of
 * one-switch touches ("Match my style") under How Atlas talks, and sends
 * exactly one boolean per tap on the same /api/manner route.
 */
class MannerTouchesTest {
    private fun obj(text: String): JsonObject = Json.parseToJsonElement(text).jsonObject

    @Test
    fun `the PC's touch list is read in its order`() {
        val v = Manner.parse(obj("""{"choices": [], "touches": [
            {"id": "match_style", "title": "Match my style", "detail": "Short gets short.", "on": true},
            {"id": "other_one", "title": "Other", "on": false}
        ]}"""))!!
        assertEquals(listOf("match_style", "other_one"), v.touches.map { it.id })
        assertTrue(v.touches[0].on)
        assertEquals("Short gets short.", v.touches[0].detail)
        assertEquals("", v.touches[1].detail)
    }

    @Test
    fun `an older PC sends no touches and nothing is drawn`() {
        val v = Manner.parse(obj("""{"choices": []}"""))!!
        assertTrue(v.touches.isEmpty())
    }

    @Test
    fun `malformed rows are dropped, never guessed`() {
        val v = Manner.parse(obj("""{"choices": [], "touches": [
            {"id": "Bad Id", "title": "x"}, {"title": "no id"}, {"id": "no_title"}, 5
        ]}"""))!!
        assertTrue(v.touches.isEmpty())
    }

    @Test
    fun `one tap sends one boolean for one touch`() {
        assertEquals("""{"match_style":false}""", Manner.touchBody("match_style", false))
        assertNull(Manner.touchBody("not a touch", true))
        assertNull(Manner.touchBody("", true))
    }
}
