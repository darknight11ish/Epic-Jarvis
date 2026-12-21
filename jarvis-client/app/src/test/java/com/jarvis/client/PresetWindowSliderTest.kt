package com.jarvis.client

import com.jarvis.client.net.FocusPresets
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * The memory-size slider on the phone (2026-12-02), against the PC's own
 * contract fixture `backend/fixtures/work_presets.json`: General carries the
 * measured stops, 64K chosen by default, and a press sends ONE number that is
 * one of those stops - never a size typed or guessed on the phone.
 */
class PresetWindowSliderTest {
    private fun repoFile(rel: String): File {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val f = File(dir, rel)
            if (f.isFile) return f
            dir = dir.parentFile
        }
        error("$rel not found above ${System.getProperty("user.dir")}")
    }

    private val view: FocusPresets.View by lazy {
        val root = JarvisJson.parseToJsonElement(repoFile("backend/fixtures/work_presets.json").readText()) as JsonObject
        requireNotNull(FocusPresets.parse(root))
    }

    @Test
    fun `General carries the PC's measured stops with 64K chosen`() {
        val w = requireNotNull(view.preset("general")?.windows) { "General has no slider" }
        assertEquals(listOf("32K", "64K", "128K"), w.stops.map { it.label })
        assertEquals(65536, w.chosen)
        assertTrue(w.stops.all { it.words.length > 20 })
    }

    @Test
    fun `a preset with no slider has none`() {
        val withSlider = setOf("general", "pictures", "general_uncensored", "coding")
        for (p in view.presets.filter { it.id !in withSlider }) assertNull(p.id, p.windows)
        assertEquals(listOf("32K", "48K", "64K", "128K", "256K"), view.preset("pictures")?.windows?.stops?.map { it.label })
        assertEquals(listOf("32K", "48K", "64K", "96K"), view.preset("general_uncensored")?.windows?.stops?.map { it.label })
        assertEquals(listOf("32K", "48K", "64K", "96K", "128K"), view.preset("coding")?.windows?.stops?.map { it.label })
        assertEquals(49152, view.preset("coding")?.windows?.chosen)
        assertEquals(49152, view.preset("pictures")?.windows?.chosen)
        assertEquals(32768, view.preset("general_uncensored")?.windows?.chosen)
    }

    @Test
    fun `a press sends one measured number and nothing else`() {
        val general = view.preset("general")!!
        assertEquals("""{"preset":"general","context":65536}""", FocusPresets.applyBody(general, 65536).toString())
        // No size: byte-for-byte what every press sent before.
        assertEquals("""{"preset":"general"}""", FocusPresets.applyBody(general).toString())
        // A size that is not one of the PC's stops is dropped, never sent.
        assertEquals("""{"preset":"general"}""", FocusPresets.applyBody(general, 99999).toString())
    }

    @Test
    fun `a preset without stops never sends a size`() {
        val other = view.presets.first { it.windows == null }
        assertEquals("""{"preset":"${other.id}"}""", FocusPresets.applyBody(other, 65536).toString())
    }

    @Test
    fun `the plate says the same sentence as the desktop and presses through the runtime`() {
        val plate = repoFile("jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/FocusPresetsPlate.kt").readText()
        assertTrue(plate.contains("FocusPresets.WINDOW_WORDS"))
        assertTrue(plate.contains("onUse(p.id, stop.ctx)"))
        val desktop = repoFile("jarvis-desktop/src/hud-presets.js").readText()
        assertTrue(
            "the phone and the desktop must say the same words",
            desktop.contains(FocusPresets.WINDOW_WORDS),
        )
    }
}
