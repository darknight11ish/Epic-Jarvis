package com.jarvis.client

import com.jarvis.client.net.Roadmap
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class RoadmapTest {
    private fun obj(text: String) = Json.parseToJsonElement(text) as JsonObject

    private val view = """{"ok": true,
        "statuses": [{"id": "in-progress", "label": "In progress"}, {"id": "done", "label": "Done"}],
        "ideas": [{"slug": "a", "title": "A", "status": "in-progress", "decisions": ["x"],
            "links": [{"label": "ok", "url": "https://example.com"}, {"label": "no", "url": "file:///x"}],
            "attachments": [{"name": "s.png", "kind": "picture"}], "pending": true}]}"""

    @Test
    fun ideasAreGroupedByStatusAndEmptyGroupsAreLeftOut() {
        val got = Roadmap.read(obj(view))!!
        assertEquals(listOf("In progress"), got.groups.map { it.label })
        val idea = got.groups[0].ideas[0]
        assertTrue(idea.pending)
        assertEquals(listOf("ok"), idea.links.map { it.label })
        assertEquals("picture", idea.attachments[0].kind)
    }

    @Test
    fun topicButtonsNarrowTheIdeas() {
        val got = Roadmap.read(
            obj(
                """{"statuses": [{"id": "idea", "label": "Ideas"}],
                    "topics": [{"id": "chat", "label": "Chat and voice"}],
                    "ideas": [{"slug": "a", "status": "idea", "topic": "chat"},
                              {"slug": "b", "status": "idea", "topic": "phone"}]}""",
            ),
        )!!
        assertEquals(listOf("All (2)", "Chat and voice (1)"), got.choices().map { it.label })
        assertEquals(listOf("a"), got.inTopic("chat").flatMap { it.ideas }.map { it.slug })
        assertEquals(2, got.inTopic("").flatMap { it.ideas }.size)
        assertTrue(Roadmap.read(obj(view))!!.choices().isEmpty())
    }

    @Test
    fun anAnswerThatIsNotTheListIsNothing() {
        assertNull(Roadmap.read(obj("""{"ok": true}""")))
    }

    @Test
    fun onlyWebAddressesOpen() {
        assertTrue(Roadmap.webLink("https://x.example/a"))
        assertFalse(Roadmap.webLink("intent://x"))
        assertFalse(Roadmap.webLink("javascript:alert(1)"))
    }

    @Test
    fun aMissingRecordIsNotTriedNeverAPass() {
        val got = Roadmap.readStatus(
            obj(
                """{"rows": [{"title": "A", "group": "G", "surface": "both", "live": "no",
                    "pc": {"result": "failed", "date": "2026-11-14"}, "phone": null}],
                    "totals": {"tried": 1, "passed": 0, "trouble": 1}, "checked": "2026-12-30"}""",
            ),
        )!!
        val row = got.rows[0]
        assertEquals("PC: failed 2026-11-14", Roadmap.deviceWords(row, pc = true))
        assertEquals("Phone: not tried", Roadmap.deviceWords(row, pc = false))
        assertEquals("Not in Atlas Live", Roadmap.liveWords(row))
        assertTrue(Roadmap.shows(row, Roadmap.Filter.TROUBLE))
        assertFalse(Roadmap.shows(row, Roadmap.Filter.UNTESTED))
        assertEquals(1, got.trouble)
        assertNull(Roadmap.readStatus(obj("""{"ok": false, "rows": []}""")))
    }

    @Test
    fun aFileIsTextOrBytes() {
        assertEquals("hi", Roadmap.readFile(obj("""{"mime": "text/plain", "text": "hi"}"""))!!.text)
        assertNotNull(Roadmap.readFile(obj("""{"mime": "image/png", "data": "aGk="}"""))!!.bytes)
        assertNull(Roadmap.readFile(obj("""{"mime": "image/png", "data": "!!"}""")))
        assertEquals("/api/roadmap/file?slug=a&name=shot+1.png", Roadmap.filePath("a", "shot 1.png"))
    }
}
