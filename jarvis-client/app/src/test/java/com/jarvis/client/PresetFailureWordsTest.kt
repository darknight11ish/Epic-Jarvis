package com.jarvis.client

import com.jarvis.client.net.FocusPresets
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** A press that did not work is said in the box at the top, with the PC's reason (2026-12-04). */
class PresetFailureWordsTest {
    private val view: FocusPresets.View by lazy {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null && !File(dir, "backend/fixtures/work_presets.json").isFile) dir = dir.parentFile
        val text = File(requireNotNull(dir), "backend/fixtures/work_presets.json").readText()
        requireNotNull(FocusPresets.parse(JarvisJson.parseToJsonElement(text) as JsonObject))
    }

    @Test
    fun `a refused press names the preset and gives the PC's reason`() {
        val said = "Not changed. this PC has 1; nothing was loaded."
        val (words, ok) = requireNotNull(FocusPresets.statusBox(view, null, said, "general"))
        assertEquals("${view.preset("general")!!.title} did not load. $said", words)
        assertEquals(false, ok)
    }

    @Test
    fun `an unconfirmed press counts as failed and a success does not`() {
        assertTrue(FocusPresets.pressFailed(FocusPresets.COULD_NOT_CONFIRM))
        assertTrue(!FocusPresets.pressFailed(FocusPresets.APPLIED))
        val box = FocusPresets.statusBox(view, null, FocusPresets.APPLIED, "general")
        assertNotEquals(true, box?.first?.contains("did not load"))
    }

    @Test
    fun `while loading the box says loading, not the old failure`() {
        val box = FocusPresets.statusBox(view, "general", "Not changed. x", "general")
        assertTrue(requireNotNull(box).first.startsWith("Loading "))
    }
}
