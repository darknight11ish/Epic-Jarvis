package com.jarvis.client.cloud

import com.jarvis.client.localai.LocalAiFlagStore
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The cloud on a phone with no PC: off until chosen, and only cloud words go back to it. */
class PhoneOnlyCloudTest {

    private val store = object : LocalAiFlagStore {
        val map = mutableMapOf<String, Boolean>()
        override fun readBoolean(key: String, fallback: Boolean) = map[key] ?: fallback
        override fun writeBoolean(key: String, value: Boolean) { map[key] = value }
    }
    private val settings = PhoneOnlyCloudSettings(store)

    @Test
    fun `starts off and keeps the chosen level`() {
        assertEquals(PhoneOnlyCloud.Level.OFF, settings.level)
        for (level in PhoneOnlyCloud.Level.entries) {
            settings.set(level)
            assertEquals(level, settings.level)
        }
    }

    @Test
    fun `it is a separate switch from the paired phone's`() {
        settings.set(PhoneOnlyCloud.Level.FIRST)
        assertFalse(PhoneCloudSettings(store).enabled)
    }

    @Test
    fun `earlier cloud messages go with the question, private ones never`() {
        val earlier = listOf(
            PhoneOnlyCloud.Turn("what is a comet", "A ball of ice and dust."),
            PhoneOnlyCloud.Turn("and an asteroid", "A rock. Keep a file of them if you like."),
        )
        val sent = PhoneOnlyCloud.compose("which is bigger", earlier) { false }
        assertTrue(sent.contains("what is a comet"))
        assertFalse(sent, sent.contains("asteroid"))
        assertTrue(sent.endsWith("which is bigger"))
        assertNull(CloudPrivacy.reason(sent))
        assertEquals("which is bigger", PhoneOnlyCloud.compose(" which is bigger ", emptyList()) { false })
    }

    @Test
    fun `never longer than one request, and the question is never cut`() {
        val long = List(20) { PhoneOnlyCloud.Turn("tell me more", "word ".repeat(200)) }
        val question = "why ".repeat(100).trim()
        val sent = PhoneOnlyCloud.compose(question, long) { false }
        assertTrue(sent.length <= CloudRequest.MAX_QUESTION_CHARS)
        assertTrue(sent.endsWith(question))
    }

    @Test
    fun `the two typed sentences`() {
        assertEquals(PhoneOnlyCloud.Command.ASK_CLOUD, PhoneOnlyCloud.command("Ask the cloud."))
        assertEquals(PhoneOnlyCloud.Command.OFF, PhoneOnlyCloud.command("please turn off the cloud"))
        assertNull(PhoneOnlyCloud.command("what is a cloud"))
    }

    @Test
    fun `a private question is refused by the one check even at cloud first`() {
        val state = CloudState(enabled = true, pcLockdown = false, incognito = false,
            named = setOf("groq"), fromScreenshot = false)
        val verdict = CloudPermit.check(CloudRoutes.GROQ, "what is in my email", state)
        assertTrue(verdict is CloudPermit.Verdict.Refused)
    }
}
