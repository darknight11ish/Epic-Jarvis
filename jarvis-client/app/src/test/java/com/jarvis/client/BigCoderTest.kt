package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.BigCoder
import com.jarvis.client.net.JarvisJson
import java.io.File
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The big coding model's switch on the phone (2026-12-12): the reading of
 * `GET`/`POST /api/big-coder` (docs/JARVIS-API.md section 126). The shapes are
 * backend/jarvis_big_coder.py's `status()` and `set_enabled()` answers.
 */
class BigCoderTest {

    private fun json(text: String): JsonObject =
        JarvisJson.parseToJsonElement(text).jsonObject

    @Test
    fun the_switch_shows_what_the_pc_reports() {
        val off = BigCoder.view(json("""{"available": true, "on": false, "running": false}"""))!!
        assertFalse(off.on)
        assertEquals(BigCoder.OFF_LINE, off.line)
        assertEquals("", off.runningLine)
        val running = BigCoder.view(json("""{"available": true, "on": true, "running": true}"""))!!
        assertEquals(BigCoder.ON_LINE, running.line)
        assertEquals(BigCoder.RUNNING, running.runningLine)
        assertNull(BigCoder.view(json("""{"available": false, "error": "ImportError"}""")))
    }

    @Test
    fun the_pcs_own_sentence_is_what_a_press_says() {
        assertEquals(
            "Not turned on - the big coding model stays off.",
            BigCoder.said(json("""{"ok": false, "on": false, "message": "Not turned on - the big coding model stays off."}"""), true),
        )
        assertEquals("disk full", BigCoder.said(json("""{"ok": false, "error": "disk full"}"""), false))
        assertEquals("Asked.", BigCoder.said(null, true))
        assertEquals("""{"on":true}""", BigCoder.body(true))
    }

    @Test
    fun an_older_pc_says_update() {
        assertEquals(BigCoder.OLD_PC, BigCoder.failed(ApiError.NotFound))
        assertEquals(BigCoder.OLD_PC, BigCoder.failed(ApiError.NotAvailable))
        assertEquals(BigCoder.NOT_NOW, BigCoder.failed(ApiError.Unreachable("down")))
    }

    @Test
    fun on_is_held_on_a_stale_link_and_off_never_is() {
        val runtime = File("src/main/java/com/jarvis/client/JarvisRuntime.kt").readText()
        val body = runtime.substringAfter("suspend fun setBigCoder(on: Boolean)").substringBefore("\n    }\n")
        assertTrue(body.contains("if (on) actionBlocker()"))
        val brain = File("src/main/java/com/jarvis/client/ui/screens/BrainScreen.kt").readText()
        assertTrue(brain.contains("BigCoderSection(canAct = canAct)"))
        assertFalse(BigCoder.TITLE.contains("Jarvis"))
    }
}
