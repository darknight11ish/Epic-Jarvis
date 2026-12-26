package com.jarvis.client

import com.jarvis.client.net.ChatChunkParser
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.VisualChat
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

/** Picture cards in chat on the phone (docs/JARVIS-API.md section 269). */
class VisualChatTest {

    private val id = "0123456789abcdef0123456789abcdef"

    private fun obj(text: String): JsonObject = JarvisJson.parseToJsonElement(text).jsonObject

    private val chart =
        """{"type":"chart","title":"Sleep","kind":"bar","points":[{"label":"Mon","value":7.5}]}"""

    @Test
    fun theStreamsMarkNamesTheCard() {
        assertEquals(ChatChunkParser.Result.Visual(id), ChatChunkParser.consume(": jarvis-visual $id"))
        assertNull(VisualChat.idFromLine(": jarvis-visual $id&x=1"))
        assertNull(VisualChat.idFromLine(": jarvis-table $id"))
        assertNull(VisualChat.cardPath("../secrets"))
        assertEquals("/api/chat/visual?id=$id", VisualChat.cardPath(id))
    }

    @Test
    fun aCardIsReadWithTheFormatsThisAppKnows() {
        val card = VisualChat.parseCard(obj("""{"ok":true,"visual":$chart,"formats":["text","exe","page"]}"""))
        assertNotNull(card)
        assertEquals(listOf("page", "text"), card!!.formats)
        assertNull(VisualChat.parseCard(obj("""{"visual":{"type":"nope"},"formats":["page"]}""")))
        assertNull(VisualChat.parseCard(obj("""{"ok":true}""")))
    }

    @Test
    fun theFileNameIsPlainAndTheTypeIsThisAppsOwn() {
        val got = VisualChat.parseExport(obj("""{"filename":"Sleep.csv","mime":"text/html","text":"a,b"}"""), "table")!!
        assertEquals("Sleep.csv", got.name)
        assertEquals("text/csv", got.mime)
        assertEquals("a,b", got.text)
        for (bad in listOf("../x.csv", "a/b.csv", "x.apk", ".csv", "")) {
            assertEquals("Atlas picture.csv", VisualChat.fileName(bad, ".csv"))
        }
        assertNull(VisualChat.parseExport(obj("""{"filename":"a.csv"}"""), "table"))
        assertNull(VisualChat.parseExport(obj("""{"text":"x"}"""), "exe"))
    }

    @Test
    fun theExportSendsTheCardAndTheFormat() {
        val sent = obj(VisualChat.exportBody(obj(chart), "page"))
        assertEquals(obj(chart), sent["visual"])
        assertEquals("\"page\"", sent["format"].toString())
    }
}
