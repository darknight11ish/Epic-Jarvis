package com.jarvis.client

import com.jarvis.client.net.AnswerButtonsSettings
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Answer buttons" on the phone (net/AnswerButtonsSettings.kt,
 * ui/screens/AnswerButtonsPlate.kt; backend jarvis_answer_buttons.py). The payload
 * below is the SHAPE `jarvis_answer_buttons.state()` writes, with two of its eight
 * settings in the PC's own words. The phone draws what the PC sends, sends ONE key
 * per tap, and refuses a choice the PC did not offer.
 */
class AnswerButtonsSettingsTest {
    private fun obj(text: String): JsonObject = Json.parseToJsonElement(text) as JsonObject

    private val answer = obj(
        """{"ok": true, "title": "Answer buttons", "settings": [
          {"key": "count", "title": "How many options", "value": "auto",
           "choices": [{"id": "auto", "label": "Atlas decides, usually 2 to 4 (default)"},
                       {"id": "2", "label": "2 options"}, {"id": "3", "label": "3 options"},
                       {"id": "4", "label": "4 options"}, {"id": "5", "label": "5 options"}]},
          {"key": "pick", "title": "Atlas's own pick", "value": "auto",
           "choices": [{"id": "auto", "label": "Atlas decides (default)"},
                       {"id": "mark", "label": "Put its pick first, with a star"},
                       {"id": "none", "label": "No pick - just the options"}]},
          {"key": "colour", "title": "Not ours", "value": "red",
           "choices": [{"id": "red", "label": "Red"}]}
        ]}""",
    )

    @Test
    fun drawsThePcsSettingsAndSkipsWhatItCannotSend() {
        val v = AnswerButtonsSettings.view(answer)
        assertTrue(v.available)
        assertEquals(listOf("count", "pick"), v.settings.map { it.key })
        assertEquals("auto", v.settings[0].value)
        assertEquals(listOf("auto", "2", "3", "4", "5"), v.settings[0].choices.map { it.id })
    }

    @Test
    fun theKeysAreThePcsOwn() {
        assertEquals(
            listOf("show", "count", "detail", "pick", "often", "other", "kinds", "layout",
                "again", "follow", "reply", "side"),
            AnswerButtonsSettings.KEYS,
        )
        assertEquals("/api/answer-buttons", AnswerButtonsSettings.PATH)
    }

    @Test
    fun anAnswerOutsideThePcsShapeIsNotAGuess() {
        assertFalse(AnswerButtonsSettings.view(null).available)
        assertFalse(AnswerButtonsSettings.view(obj("""{"ok": false, "settings": []}""")).available)
        assertFalse(AnswerButtonsSettings.view(obj("""{"ok": true}""")).available)
    }

    @Test
    fun aTapSendsOneKeyAndOnlyAChoiceThePcOffered() {
        val v = AnswerButtonsSettings.view(answer)
        assertEquals("{\"count\":\"3\"}", AnswerButtonsSettings.body(v, "count", "3"))
        assertNull(AnswerButtonsSettings.body(v, "count", "9"))
        assertNull(AnswerButtonsSettings.body(v, "colour", "red"))
        assertNull(AnswerButtonsSettings.body(v, "layout", "row"))
    }
}
