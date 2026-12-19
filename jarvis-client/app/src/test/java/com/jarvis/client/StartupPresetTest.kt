package com.jarvis.client

import com.jarvis.client.net.FocusPresets
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.StartupPreset
import java.io.File
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The start-up preset on the phone (2026-12-12): the `startup_preset` block of
 * `GET /api/work` and the answers of `POST /api/work/startup-preset`
 * (docs/JARVIS-API.md section 232). The answer shapes are
 * backend/jarvis_presets.py's `set_startup_preset()`.
 */
class StartupPresetTest {

    private fun json(text: String): JsonObject =
        JarvisJson.parseToJsonElement(text).jsonObject

    @Test
    fun the_block_is_read_and_an_older_pc_sends_none() {
        assertEquals(StartupPreset.Saved("general", ""),
            StartupPreset.parse(json("""{"preset": "general", "why": ""}""")))
        assertEquals(StartupPreset.Saved("", "the file could not be read"),
            StartupPreset.parse(json("""{"preset": "", "why": "the file could not be read"}""")))
        assertNull(StartupPreset.parse(null))
    }

    @Test
    fun the_now_line_uses_the_pcs_own_name() {
        val titles = mapOf("general" to "General")
        assertEquals("Now: Atlas loads the General preset when it starts.",
            StartupPreset.nowLine(StartupPreset.Saved("general", "")) { titles[it] })
        assertEquals(StartupPreset.NOW_NONE,
            StartupPreset.nowLine(StartupPreset.Saved("", "")) { titles[it] })
        assertEquals(StartupPreset.NOW_UNKNOWN,
            StartupPreset.nowLine(StartupPreset.Saved("retired", "")) { titles[it] })
    }

    @Test
    fun the_bodies_are_the_two_the_pc_accepts() {
        assertEquals("""{"preset":"general"}""", StartupPreset.body("general").toString())
        assertEquals("""{"clear":true}""", StartupPreset.body(null).toString())
    }

    @Test
    fun a_press_says_the_pcs_own_sentence() {
        assertEquals("Atlas will load the General preset.",
            StartupPreset.said(200, json("""{"ok": true, "changed": true, "card": true, "message": "Atlas will load the General preset."}""")))
        assertEquals("Not changed - your start-up preset is as it was.",
            StartupPreset.said(200, json("""{"ok": false, "changed": false, "card": true, "outcome": "denied", "message": "Not changed - your start-up preset is as it was."}""")))
        assertEquals(StartupPreset.CARD_REFUSED,
            StartupPreset.said(200, json("""{"ok": false, "card": true}""")))
        assertEquals("Not changed: the General preset has no model on this PC yet.",
            StartupPreset.said(409, json("""{"ok": false, "card": false, "error": "the General preset has no model on this PC yet"}""")))
        assertEquals(StartupPreset.CHANGED, StartupPreset.said(200, json("""{"ok": true}""")))
        assertEquals(StartupPreset.REFUSED, StartupPreset.said(500, null))
        assertEquals(StartupPreset.OLD_PC, StartupPreset.said(404, null))
        assertEquals(StartupPreset.NOT_NOW, StartupPreset.said(0, null))
    }

    @Test
    fun the_focus_preset_answer_carries_the_block() {
        val root = json(
            """{"presets": [{"id": "general", "title": "General",
                "lane": {"card": "all three cards", "words": "pooled"},
                "apply": {"post_route": "/api/work/apply"}}],
                "startup_preset": {"preset": "general", "why": ""}}"""
        )
        val view = FocusPresets.parse(root)!!
        assertEquals("general", view.startup?.preset)
        assertNull(FocusPresets.parse(json("""{"presets": [{"id": "general", "lane": {}, "apply": {}}]}"""))!!.startup)
    }

    @Test
    fun setting_is_held_on_a_stale_link_and_clearing_never_is() {
        val runtime = File("src/main/java/com/jarvis/client/JarvisRuntime.kt").readText()
        val body = runtime.substringAfter("suspend fun setStartupPreset(id: String?)").substringBefore("\n    }\n")
        assertTrue(body.contains("if (id != null) actionBlocker()"))
        val plate = File("src/main/java/com/jarvis/client/ui/screens/FocusPresetsPlate.kt").readText()
        assertTrue(plate.contains("StartupPresetRows(view, saved, canAct)"))
        assertTrue(plate.contains("preset.pending || preset.id == saved.preset"))
        assertFalse(StartupPreset.TITLE.contains("Jarvis"))
        assertFalse(StartupPreset.OLD_PC.contains("Jarvis"))
    }
}
