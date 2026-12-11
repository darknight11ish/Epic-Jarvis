package com.jarvis.client

import com.jarvis.client.net.JarvisApi
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.VoiceStatus
import com.jarvis.client.ui.parts.DictateWords
import com.jarvis.client.voice.Dictated
import com.jarvis.client.voice.Dictation
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Dictation into the app's own boxes (2026-12-10, "phone mic to PC"). The
 * phone only records; the PC writes the words (`client_stt_allowed` stays
 * false). These pin: the source name, that an older PC (no `dictate` key) is
 * never offered the button, how the PC's answer becomes words or a sentence,
 * and how words join what is already typed.
 */
class DictationTest {
    @Test
    fun `the source is the one the PC knows`() {
        assertEquals("dictate", JarvisApi.SOURCE_DICTATE)
    }

    @Test
    fun `an older PC with no dictate key is not offered the button`() {
        val s = JarvisJson.decodeFromString(
            VoiceStatus.serializer(),
            """{"available":true,"listening":{"push_to_talk":true}}""",
        )
        assertTrue(s.canPushToTalk)
        assertFalse(s.dictateUsable)
    }

    @Test
    fun `a PC that says it understands dictate is offered it`() {
        val s = JarvisJson.decodeFromString(
            VoiceStatus.serializer(),
            """{"available":true,"listening":{"push_to_talk":true},"dictate":{"available":true,"source":"dictate"}}""",
        )
        assertTrue(s.dictateUsable)
    }

    @Test
    fun `words come back as words and silence as a sentence`() {
        assertEquals(Dictated.Words("Hi Sam"), Dictation.read(true, true, " Hi Sam ", ""))
        assertEquals(Dictated.Nothing("Nothing was heard."), Dictation.read(true, true, "  ", ""))
        assertEquals(
            Dictated.Nothing("No speech in that recording"),
            Dictation.read(true, false, "", "No speech in that recording"),
        )
        assertEquals(
            Dictated.Nothing("not here"),
            Dictation.read(false, false, "", "not here"),
        )
    }

    @Test
    fun `words join what is already typed`() {
        assertEquals("Hello", DictateWords.join("", "Hello"))
        assertEquals("Hello world", DictateWords.join("Hello", "world"))
        assertEquals("Line one\nNext", DictateWords.join("Line one\n", "Next"))
        assertEquals("keep", DictateWords.join("keep", "   "))
    }
}
