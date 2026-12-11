package com.jarvis.client

import com.jarvis.client.net.TutorSettings
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Teaching" on the phone (net/TutorSettings.kt, ui/screens/TeachingPlate.kt; backend
 * jarvis_tutor_prefs.py). The payload below is the SHAPE `jarvis_tutor_prefs.state()`
 * writes: `ok`, then `settings` of {key, title, value, choices[{id, label}]}. The
 * phone draws what the PC sends, sends ONE key per tap, and refuses a choice the PC
 * did not offer.
 */
class TutorSettingsTest {
    private fun obj(text: String): JsonObject = Json.parseToJsonElement(text) as JsonObject

    private val answer = obj(
        """{"ok": true, "title": "Teaching", "settings": [
          {"key": "chunk", "title": "Piece size", "value": "short",
           "choices": [{"id": "short", "label": "Short"}, {"id": "long", "label": "Long"}]},
          {"key": "length", "title": "How much to cover", "value": "normal",
           "choices": [{"id": "quick", "label": "Quick"}, {"id": "normal", "label": "Normal"},
                       {"id": "deep", "label": "Deep"}]},
          {"key": "colour", "title": "Not ours", "value": "red",
           "choices": [{"id": "red", "label": "Red"}]},
          {"key": "depth", "title": "Depth", "value": "normal", "choices": []}
        ]}""",
    )

    @Test
    fun drawsThePcsSettingsAndSkipsWhatItCannotSend() {
        val v = TutorSettings.view(answer)
        assertTrue(v.available)
        assertEquals(listOf("chunk", "length"), v.settings.map { it.key })
        assertEquals("normal", v.settings[1].value)
        assertEquals(listOf("quick", "normal", "deep"), v.settings[1].choices.map { it.id })
    }

    @Test
    fun anAnswerOutsideThePcsShapeIsNotAGuess() {
        assertFalse(TutorSettings.view(null).available)
        assertFalse(TutorSettings.view(obj("""{"ok": false, "settings": []}""")).available)
        assertFalse(TutorSettings.view(obj("""{"ok": true}""")).available)
        assertFalse(TutorSettings.view(obj("""{"ok": "true", "settings": []}""")).available)
    }

    @Test
    fun aTapSendsOneKeyAndOnlyAChoiceThePcOffered() {
        val v = TutorSettings.view(answer)
        assertEquals("{\"length\":\"deep\"}", TutorSettings.body(v, "length", "deep"))
        assertNull(TutorSettings.body(v, "length", "huge"))
        assertNull(TutorSettings.body(v, "colour", "red"))
        assertNull(TutorSettings.body(v, "hints", "1"))
    }
}
