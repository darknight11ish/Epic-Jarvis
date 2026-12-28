package com.jarvis.client

import com.jarvis.client.net.UnifiedSearch
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class UnifiedSearchTest {
    private fun obj(text: String) = Json.parseToJsonElement(text) as JsonObject

    @Test
    fun sendsTheWordsAndTheHiddenFlag() {
        val body = obj(UnifiedSearch.body("  boiler ", true, 0, true))
        assertEquals("\"boiler\"", body["q"].toString())
        assertEquals("\"deep\"", body["depth"].toString())
        assertEquals("true", body["hide_memory_lists"].toString())
        assertFalse(body.containsKey("since"))
    }

    @Test
    fun readsResultsKindsAndWhatWasLeftOut() {
        val got = UnifiedSearch.parse(
            obj(
                """{"ok":true,"results":[{"type":"notes","label":"Notes","title":"Boiler","snippet":"",
                "why":"meaning","when":0,"open":{"kind":"note","path":"a.md"}}],
                "types":[{"id":"notes","label":"Notes","why_not":""},
                {"id":"email","label":"Email","why_not":"Turn on the deeper search to include this."},
                {"id":"facts","label":"Saved facts","why_not":"Memory is switched off."}],
                "meaning":{"on":true,"ready":1,"total":4}}""",
            ),
        )
        assertEquals("a.md", got.results.single().detail)
        assertEquals("close in meaning", UnifiedSearch.whyLine(got.results.single()))
        assertEquals(listOf("notes" to "Notes"), got.kinds)
        assertTrue("1 of 4" in got.note && "Saved facts" in got.note)
        assertFalse("Email" in got.note)
    }

    @Test
    fun aRefusalShowsThePcsWords() {
        assertEquals("Type more.", UnifiedSearch.parse(obj("""{"ok":false,"why":"Type more."}""")).note)
    }
}
