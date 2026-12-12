package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ModelStatus
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The phone's "Loaded now" and "Measured results" plates (net/ModelStatus.kt). */
class ModelStatusTest {
    private fun json(text: String): JsonObject = Json.parseToJsonElement(text) as JsonObject

    @Test
    fun `the two routes are the PC's two phone-readable reads`() {
        assertEquals("/api/models/resources", ModelStatus.RESOURCES_PATH)
        assertEquals("/api/models/measured", ModelStatus.MEASURED_PATH)
    }

    @Test
    fun `loaded now shows the PC's own words and warnings, and when it read them`() {
        val v = ModelStatus.view(
            json(
                """{"available":true,"read_at_words":"14:02:11",
                    "words":["qwen3:8b is loaded on card 0 at 16,384 tokens.","Atlas uses 412 MB."],
                    "warnings":["The model spills 1.2 GB out of video memory."],
                    "lanes":[{"words":"ignored here"}]}""",
            ),
        )
        assertTrue(v.available)
        assertEquals(
            listOf("qwen3:8b is loaded on card 0 at 16,384 tokens.", "Atlas uses 412 MB."),
            v.lines,
        )
        assertEquals(listOf("The model spills 1.2 GB out of video memory."), v.warnings)
        assertEquals("Read on the PC at 14:02:11.", ModelStatus.readAtLine(v))
        assertTrue("resources has no stored runs", v.rows.isEmpty())
    }

    @Test
    fun `measured results list runs then scorecards, at most five`() {
        val runs = (1..4).joinToString(",") {
            """{"model":"m$it","words":"run $it","day":"Mon"}"""
        }
        val cards = (1..3).joinToString(",") {
            """{"model":"m$it","suite_label":"Coding","words":"card $it","day":"Tue"}"""
        }
        val v = ModelStatus.view(
            json("""{"available":true,"words":["Newest speed run: run 1."],"runs":[$runs],"scorecards":[$cards]}"""),
        )
        assertEquals(ModelStatus.ROWS_SHOWN, v.rows.size)
        assertEquals("m1", v.rows.first().title)
        assertEquals("Coding, m1", v.rows.last().title)
        assertEquals("card 1", v.rows.last().words)
    }

    @Test
    fun `an unavailable answer says the PC's reason and never claims a result`() {
        val v = ModelStatus.view(
            json("""{"available":false,"why":"This backend has no benchmark module.","words":[]}"""),
        )
        assertFalse(v.available)
        assertEquals(listOf("This backend has no benchmark module."), v.lines)
    }

    @Test
    fun `a row with no words is dropped, never shown empty`() {
        val v = ModelStatus.view(json("""{"runs":[{"model":"m","day":"Mon"},{"words":"ok"}]}"""))
        assertEquals(1, v.rows.size)
        assertEquals("Speed run", v.rows.single().title)
        assertNull(ModelStatus.readAtLine(v))
    }

    @Test
    fun `an older PC and a refusal are said plainly`() {
        assertEquals(ModelStatus.OLD_PC, ModelStatus.failure(ApiError.NotFound))
        assertEquals(ModelStatus.REFUSED, ModelStatus.failure(ApiError.BadToken))
        assertEquals(ModelStatus.NOT_NOW, ModelStatus.failure(ApiError.NotAvailable))
        assertNull(ModelStatus.failure(ApiError.Malformed("x")))
    }
}
