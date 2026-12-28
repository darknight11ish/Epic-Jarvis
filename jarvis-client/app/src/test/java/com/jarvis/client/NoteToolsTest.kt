package com.jarvis.client

import com.jarvis.client.net.NoteTools
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * The phone's note buttons and templates change a note exactly as the
 * desktop's do. The answers come from the desktop's own code
 * (`contract/note-tools-cases.json`, `tools/gen_note_tools_cases.mjs`).
 */
class NoteToolsTest {

    private val doc: JsonObject by lazy {
        val text = checkNotNull(
            javaClass.classLoader?.getResourceAsStream("contract/note-tools-cases.json"),
        ) { "contract/note-tools-cases.json is missing - run tools/gen_note_tools_cases.mjs" }
            .bufferedReader().readText()
        Json.parseToJsonElement(text).jsonObject
    }

    private fun rows(key: String) = doc.getValue(key).jsonArray.map { it.jsonArray }
    private fun JsonArray.s(i: Int) = this[i].jsonPrimitive.content
    private fun JsonArray.i(i: Int) = this[i].jsonPrimitive.int

    @Test
    fun theButtonsAndTemplatesAreTheDesktops() {
        assertEquals(rows("toolbar").map { Triple(it.s(0), it.s(1), it.s(2)) },
            NoteTools.TOOLBAR.map { Triple(it.action, it.label, it.name) })
        assertEquals(rows("templates").map { Triple(it.s(0), it.s(1), it.s(2)) },
            NoteTools.TEMPLATES.map { Triple(it.id, it.label, it.body) })
        val now = doc.getValue("now").jsonPrimitive.content
        assertEquals(
            doc.getValue("filled").jsonArray.map { it.jsonPrimitive.content },
            NoteTools.TEMPLATES.map { NoteTools.fill(it.body, now, "Plan") },
        )
    }

    @Test
    fun everyButtonChangesTheBoxAsOnThePc() {
        val now = doc.getValue("now").jsonPrimitive.content
        rows("edits").forEach { r ->
            val got = NoteTools.apply(r.s(0), r.i(1), r.i(2), r.s(3), now)
            assertEquals("${r.s(3)} on ${r.s(0)} ${r.i(1)}..${r.i(2)}",
                Triple(r.s(4), r.i(5), r.i(6)), Triple(got.text, got.start, got.end))
        }
    }

    @Test
    fun theCounterAndTheVaultTemplatesMatch() {
        rows("counts").forEach { r ->
            val text = r.s(0)
            assertEquals(r.i(3), NoteTools.wordCount(text))
            assertEquals(r.i(4), text.length)
            assertEquals(r.i(5), NoteTools.wordCount(text.substring(r.i(1), r.i(2))))
        }
        assertEquals(
            rows("vault").map { it.s(0) to it.s(1) },
            NoteTools.vaultTemplates(rows("listed").map { it.s(0) to it.s(1) }),
        )
    }
}
