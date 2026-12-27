package com.jarvis.client

import com.jarvis.client.net.WelcomeSetup
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The welcome setup on the phone (JARVIS-API section 275): the reading, the
 * bodies, and that only a confirmed step carries `confirm: true`.
 */
class WelcomeSetupTest {
    private fun obj(text: String): JsonObject = Json.parseToJsonElement(text).jsonObject

    private val reading = obj(
        """
        {"step": "ask",
         "questions": [
           {"id": "uses", "title": "What will you use Atlas for?", "help": "Pick any.", "multi": true,
            "options": [{"id": "everyday", "label": "Everyday", "detail": "Your main model."},
                        {"id": "coding", "label": "Coding", "detail": "Real coding tasks."}]},
           {"id": "keep_loaded", "title": "Keep the model loaded?", "help": "", "multi": false,
            "options": [{"id": "keep", "label": "Keep it loaded (recommended)", "detail": "At once."},
                        {"id": "unload_idle", "label": "Unload it", "detail": "Frees memory."}]}],
         "scan": {"words": "This PC has 1 graphics card.",
                  "cards": [{"name": "AMD Radeon", "usable": true, "untested_words": "Not tested on AMD."},
                            {"name": "Intel UHD", "usable": false, "why_not": "shares memory"}]},
         "jobs": [{"job": "coding", "title": "Coding", "model": "qwen2.5-coder:7b", "label": "Qwen2.5 Coder 7B"}],
         "downloads": {"qwen2.5-coder:7b": {"status": "downloaded"}},
         "check": {"notes": ["30% spilled"], "question": "May Atlas search?",
                   "lookups": [{"model": "m", "words": "m card tokens per second ollama"}],
                   "lookups_found": [{"model": "m", "said": "slower", "verdict": "big_low"}]},
         "settings": {"download": "everyday_only", "testing": "quick", "keep_loaded": "keep"}}
        """.trimIndent(),
    )

    @Test
    fun the_reading_keeps_every_question_and_option_in_the_pcs_words() {
        val view = WelcomeSetup.parse(reading)
        assertNotNull(view)
        view!!
        assertEquals("ask", view.step)
        assertEquals(listOf("uses", "keep_loaded"), view.questions.map { it.id })
        assertTrue(view.questions[0].multi)
        assertEquals("Real coding tasks.", view.questions[0].options[1].detail)
        assertEquals(listOf("Not tested on AMD.", "Intel UHD: shares memory."), view.cardNotes)
        assertEquals("downloaded", view.statusOf["download:qwen2.5-coder:7b"])
        assertTrue(WelcomeSetup.bigDifference(view))
        assertEquals("keep", view.settings["keep_loaded"])
    }

    @Test
    fun the_recommended_option_is_picked_first() {
        val picks = WelcomeSetup.initialPicks(WelcomeSetup.parse(reading)!!)
        assertEquals(listOf("everyday"), picks["uses"])
        assertEquals(listOf("keep"), picks["keep_loaded"])
    }

    @Test
    fun only_a_confirmed_body_carries_confirm() {
        val plain = obj(WelcomeSetup.plainBody(mapOf("job" to "coding")))
        assertFalse("confirm" in plain)
        val answers = obj(WelcomeSetup.answersBody(mapOf("uses" to listOf("everyday", "coding"),
            "testing" to listOf("quick")), 40))
        assertFalse("confirm" in answers)
        assertEquals("40", answers["limit_gb"]!!.jsonPrimitive.content)
        val confirmed = obj(WelcomeSetup.confirmedBody())
        assertEquals("true", confirmed["confirm"]!!.jsonPrimitive.content)
        assertEquals("true", obj(WelcomeSetup.scanBody(true))["allow"]!!.jsonPrimitive.content)
    }

    @Test
    fun the_confirmed_routes_are_the_four_cards_and_the_fix() {
        assertEquals(
            setOf("/api/welcome/accept", "/api/welcome/download", "/api/welcome/test",
                "/api/welcome/lookup", "/api/welcome/fix"),
            WelcomeSetup.CONFIRMED,
        )
    }
}
