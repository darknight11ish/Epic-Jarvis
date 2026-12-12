package com.jarvis.client

import com.jarvis.client.data.DidTimeline
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.UndoEntry
import com.jarvis.client.net.decodeGateHistoryRows
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.int
import kotlinx.serialization.json.long
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * "What Atlas did" (2026-12-12) against the SAME cases file the desktop's
 * didRows is held to (`contract/did-timeline-cases.json`,
 * `jarvis-desktop/tests/did-timeline.mjs`), so the two apps list the same
 * things and offer Undo on the same rows. The rows are decoded the way the
 * Inbox decodes them ([decodeGateHistoryRows], [UndoEntry]), so this is the
 * phone's real reading, not a copy of it.
 */
class DidTimelineTest {
    private val cases: JsonObject =
        JarvisJson.parseToJsonElement(repoFile("contract/did-timeline-cases.json").readText()) as JsonObject

    @Test
    fun `every shared case lists the same rows on the phone`() {
        val list = cases["cases"] as JsonArray
        assertTrue("the cases file has cases", list.size >= 5)
        for (c in list) {
            val o = c as JsonObject
            val name = (o["name"] as JsonPrimitive).content
            val history = decodeGateHistoryRows((o["history"] as JsonArray).toList()).items
            val shelf = (o["shelf"] as JsonArray).map {
                JarvisJson.decodeFromJsonElement(UndoEntry.serializer(), it)
            }
            val got = DidTimeline.rows(history, shelf, (o["now_ms"] as JsonPrimitive).long)
            val want = (o["rows"] as JsonArray).map { r ->
                val w = r as JsonObject
                DidTimeline.Row(
                    id = (w["id"] as JsonPrimitive).content,
                    atMs = (w["at_ms"] as JsonPrimitive).long,
                    text = (w["text"] as JsonPrimitive).content,
                    kind = (w["kind"] as JsonPrimitive).content,
                    undo = (w["undo"] as JsonPrimitive).boolean,
                    why = (w["why"] as? JsonPrimitive)?.takeIf { it !is JsonNull }?.content,
                )
            }
            assertEquals(name, want, got)
        }
    }

    @Test
    fun `the window and the limit are the cases file's`() {
        assertEquals((cases["window_hours"] as JsonPrimitive).int, DidTimeline.WINDOW_HOURS)
        assertEquals((cases["max_rows"] as JsonPrimitive).int, DidTimeline.MAX_ROWS)
        val many = (0 until 40).map { UndoEntry(id = "u$it", label = "Change $it", reversible = true, atMs = 1000L + it) }
        assertEquals(DidTimeline.MAX_ROWS, DidTimeline.rows(emptyList(), many, 2000L).size)
    }

    @Test
    fun `the chat sentence's route field opens only this panel`() {
        assertEquals("did", DidTimeline.showFromRoute("""{"ui_show":"did"}"""))
        assertNull(DidTimeline.showFromRoute("""{"ui_show":"launch"}"""))
        assertNull(DidTimeline.showFromRoute("""{"ui_show":true}"""))
        assertNull(DidTimeline.showFromRoute("{broken"))
        assertNull(DidTimeline.showFromRoute(null))
    }

    @Test
    fun `the phone and the backend name the same panel`() {
        val py = repoFile("backend/jarvis_ui_prefs.py").readText()
        assertTrue(Regex("\"did\": \\(\\s*\"What Atlas did\",").containsMatchIn(py))
        val activity = repoFile("jarvis-client/app/src/main/java/com/jarvis/client/MainActivity.kt").readText()
        assertTrue("Undo is the shelf's own revert", activity.contains("JarvisRuntime.revert(entry)"))
        assertTrue("Undo only on a row the shelf says can be undone", activity.contains("it.id == row.id && it.canRevert"))
    }

    private fun repoFile(rel: String): File {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val f = File(dir, rel)
            if (f.isFile) return f
            dir = dir.parentFile
        }
        error("$rel not found above ${System.getProperty("user.dir")}")
    }
}
