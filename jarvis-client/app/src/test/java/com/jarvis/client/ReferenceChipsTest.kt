package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.ReferenceChips
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.int
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Reference chips (2026-12-12) against the SAME cases file the desktop's
 * `refChips` is held to (`contract/reference-chips-cases.json`,
 * `jarvis-desktop/tests/reference-chips.mjs`), so both apps make the same
 * chips from the same chat.
 */
class ReferenceChipsTest {
    private val cases: JsonObject =
        JarvisJson.parseToJsonElement(repoFile("contract/reference-chips-cases.json").readText()) as JsonObject

    private fun strings(a: Any?): List<String> =
        (a as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.content } ?: emptyList()

    @Test
    fun `every shared case makes the same chips on the phone`() {
        val list = cases["cases"] as JsonArray
        assertTrue("the cases file has cases", list.size >= 10)
        for (c in list) {
            val o = c as JsonObject
            val want = (o["chips"] as JsonArray).map {
                val chip = it as JsonObject
                ReferenceChips.Chip(
                    (chip["kind"] as JsonPrimitive).content,
                    (chip["label"] as JsonPrimitive).content,
                    (chip["insert"] as JsonPrimitive).content,
                )
            }
            val got = ReferenceChips.chips(strings(o["texts"]), strings(o["names"]), strings(o["reminders"]))
            assertEquals((o["name"] as JsonPrimitive).content, want, got)
        }
    }

    @Test
    fun `the limits are the cases file's`() {
        assertEquals((cases["look_back"] as JsonPrimitive).int, ReferenceChips.LOOK_BACK)
        assertEquals((cases["max_chips"] as JsonPrimitive).int, ReferenceChips.MAX_CHIPS)
        assertEquals((cases["label_max"] as JsonPrimitive).int, ReferenceChips.LABEL_MAX)
    }

    @Test
    fun `a tap adds the words after a space and sends nothing`() {
        assertEquals("the file \"a.pdf\"", ReferenceChips.insertInto("", "the file \"a.pdf\""))
        assertEquals("Summarise Sam", ReferenceChips.insertInto("Summarise", "Sam"))
        assertEquals("Summarise Sam", ReferenceChips.insertInto("Summarise ", "Sam"))
    }

    @Test
    fun `Home draws the row above the box, and never while the lists are hidden`() {
        val home = repoFile("jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/HomeScreen.kt").readText()
        val row = home.indexOf("RefChipsRow(state")
        val composer = home.indexOf("Composer(state, draft")
        assertTrue("Home draws the chip row", row > 0)
        assertTrue("the chip row sits right above the message box", row < composer)
        val main = repoFile("jarvis-client/app/src/main/java/com/jarvis/client/MainActivity.kt").readText()
        val wire = main.substring(main.indexOf("// Reference chips"))
        assertTrue("names and reminders only while the lists are shown", wire.contains("JarvisRuntime.privateListsHidden"))
        assertTrue("only reminders still to come", wire.contains("\"active\""))
        assertTrue("the switch turns them off", wire.contains("UiPrefTable.REFERENCE_CHIPS"))
        assertFalse("a tap never sends", wire.substringBefore("// Reference chips end").contains("onSend("))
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
