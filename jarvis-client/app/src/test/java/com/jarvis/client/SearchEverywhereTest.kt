package com.jarvis.client

import com.jarvis.client.net.DesktopWrite
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.SearchEverywhere
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class SearchEverywhereTest {
    private fun obj(s: String) = JarvisJson.parseToJsonElement(s) as JsonObject

    @Test
    fun theFourPlacesAreReadInThePcsOrder() {
        val v = SearchEverywhere.parse(
            obj(
                """{"ok": true, "sources": [
                {"id": "chats", "label": "Old chats", "on": true},
                {"id": "facts", "label": "Saved facts", "on": true},
                {"id": "files", "label": "Files", "on": false},
                {"id": "notes", "label": "Notes", "on": true}]}""",
            ),
        )!!
        assertEquals(listOf("chats", "facts", "files", "notes"), v.map { it.id })
        assertEquals(false, v[2].on)
        assertEquals("Old chats", v[0].label)
    }

    @Test
    fun halfARowIsDropped() {
        assertNull(SearchEverywhere.parse(obj("""{"sources": [{"id": "chats"}, {"on": true}, {"id": "x", "on": "yes"}]}""")))
        assertNull(SearchEverywhere.parse(obj("""{"ok": true}""")))
    }

    @Test
    fun aChangeIsOnePlaceOnOrOff() {
        assertEquals("""{"source":"files","on":false}""", SearchEverywhere.changeBody("files", false))
        assertEquals("Files is left out.", SearchEverywhere.said("Files", false, DesktopWrite.Outcome.Done("Files is left out.")))
        assertEquals("Files: left out of search everywhere.", SearchEverywhere.said("Files", false, DesktopWrite.Outcome.Done(null)))
    }

    @Test
    fun theMissingLineMatchesTheDesktop() {
        val js = listOf(File("../../jarvis-desktop/src/search-everywhere-settings.js"), File("../jarvis-desktop/src/search-everywhere-settings.js"))
            .firstOrNull { it.exists() } ?: return
        assertTrue(js.readText().contains(SearchEverywhere.MISSING))
    }
}
