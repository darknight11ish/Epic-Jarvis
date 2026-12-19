package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.PresetAdvice
import java.io.File
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Preset suggestions" on the phone (2026-12-12): the reading of the model
 * advisor's three phone POSTs (docs/JARVIS-API.md section 160). The shapes are
 * the ones backend/jarvis_model_recommendations.py really answers, written out
 * by hand because the READING is what is checked.
 */
class PresetAdviceTest {

    private fun json(text: String): JsonObject =
        JarvisJson.parseToJsonElement(text).jsonObject

    @Test
    fun a_suggestion_shows_each_change_with_the_pcs_own_reason() {
        val a = PresetAdvice.adviceOf(
            PresetAdvice.Reply(
                200,
                json(
                    """{"ok": true, "recommendations": [{"preset": "focus",
                       "changes": [{"row": "model", "from": "a:8b", "to": "b:8b", "why": "it measured faster"},
                                   {"row": "context", "from": 32768, "to": 8192, "why": "the model reports less"}],
                       "evidence": "measured on this PC only"}]}""",
                ),
            ),
        )
        assertEquals(1, a.suggestions.size)
        assertEquals("focus", a.suggestions[0].preset)
        assertEquals("Model: a:8b → b:8b", PresetAdvice.changeLine(a.suggestions[0].changes[0]))
        assertEquals("Conversation length: 32,768 → 8,192", PresetAdvice.changeLine(a.suggestions[0].changes[1]))
        assertEquals("it measured faster", a.suggestions[0].changes[0].why)
        assertEquals("", a.words)
    }

    @Test
    fun no_suggestion_and_the_pcs_own_refusal_are_said_in_words() {
        val none = PresetAdvice.adviceOf(PresetAdvice.Reply(200, json("""{"ok": true, "recommendations": []}""")))
        assertTrue(none.suggestions.isEmpty())
        assertEquals(PresetAdvice.NONE, none.words)
        val noCard = PresetAdvice.adviceOf(
            PresetAdvice.Reply(503, json("""{"ok": false, "recommendations": [], "error": "this PC did not report a graphics card"}""")),
        )
        assertEquals("This PC did not report a graphics card", noCard.words)
    }

    @Test
    fun an_older_pc_says_update_not_a_bad_key() {
        val older = PresetAdvice.Reply(
            403,
            json("""{"ok": false, "error": "Model recommendations and benchmarks are a PC screen: the phone has no model catalogue, so nothing was read or changed."}"""),
        )
        assertEquals(PresetAdvice.OLD_PC, PresetAdvice.adviceOf(older).words)
        assertEquals(PresetAdvice.OLD_PC, PresetAdvice.problem(PresetAdvice.Reply(404, null)))
        assertEquals(PresetAdvice.BAD_KEY, PresetAdvice.problem(PresetAdvice.Reply(401, json("""{"error": "bad token"}"""))))
        assertEquals(PresetAdvice.NOT_NOW, PresetAdvice.problem(PresetAdvice.Reply(0, null)))
    }

    @Test
    fun a_benchmark_reads_the_measurement_and_never_shows_a_missing_number_as_zero() {
        val m = PresetAdvice.measuredOf(
            PresetAdvice.Reply(
                200,
                json("""{"ok": true, "ref": "qwen3:8b", "tokens_per_s": 41.27, "vram_gb": null, "context_tokens": 40960, "note": "Measured on this PC."}"""),
            ),
        )
        assertTrue(m.ok)
        assertEquals("Measured on your PC: qwen3:8b, 41.3 tokens a second, 40,960-token context.", m.line)
        assertFalse(m.line.contains("0 GB"))
        val notInstalled = PresetAdvice.measuredOf(
            PresetAdvice.Reply(409, json("""{"ok": false, "ref": "x:1b", "error": "x:1b is not installed on this PC, so there is nothing to measure."}""")),
        )
        assertFalse(notInstalled.ok)
        assertTrue(notInstalled.line.startsWith("x:1b is not installed"))
    }

    @Test
    fun the_bodies_carry_only_what_the_owner_typed() {
        assertEquals("""{"text":"keep these"}""", PresetAdvice.opinionBody("  keep these "))
        assertEquals("""{"ref":"qwen3:8b"}""", PresetAdvice.benchmarkBody(" qwen3:8b "))
        val long = "x".repeat(PresetAdvice.MAX_OPINION_CHARS + 50)
        assertTrue(PresetAdvice.opinionBody(long).length < long.length)
    }

    @Test
    fun the_plate_is_drawn_and_holds_the_benchmark_on_a_stale_link() {
        val brain = File("src/main/java/com/jarvis/client/ui/screens/BrainScreen.kt").readText()
        assertTrue(brain.contains("plate(\"preset-advice\""))
        val runtime = File("src/main/java/com/jarvis/client/JarvisRuntime.kt").readText()
        val bench = runtime.substringAfter("suspend fun benchmarkModel(").substringBefore("\n    }\n")
        assertTrue(bench.contains("actionBlocker()"))
    }
}
