package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.MemoryShared
import com.jarvis.client.net.TestDraft
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Save question as a test" on the phone (the owner's choice, 2026-12-08;
 * [TestDraft]). The answers are the ones `jarvis_feedback.handle_test_draft`
 * sends (backend/test_feedback_test_drafts.py runs them).
 */
class TestDraftTest {
    private val turn = "0123456789abcdef0123456789abcdef"

    private fun reply(code: Int, json: String? = null) =
        MemoryShared.Reply(code, json?.let { JarvisJson.parseToJsonElement(it) as JsonObject })

    @Test
    fun theBodyIsTheIdTheQuestionAndOnlyWordsThatExist() {
        val body = TestDraft.body(turn, "  what is 2+2? ", "")!!
        assertTrue(body.contains("\"turn_id\":\"$turn\""))
        assertTrue(body.contains("\"question\":\"what is 2+2?\""))
        assertFalse(body.contains("answer"))
        assertTrue(TestDraft.body(turn, "q", " 5 ")!!.contains("\"answer\":\"5\""))
    }

    @Test
    fun aBadIdNoQuestionOrTooManyWordsSendsNothing() {
        assertNull(TestDraft.body("nope", "q", null))
        assertNull(TestDraft.body(turn, "   ", null))
        assertNull(TestDraft.body(turn, null, null))
        assertNull(TestDraft.body(turn, "x".repeat(TestDraft.MAX_TEXT + 1), null))
        assertNull(TestDraft.body(turn, "q", "x".repeat(TestDraft.MAX_TEXT + 1)))
    }

    @Test
    fun aSaveIsOnlyClaimedWhenThePcTookIt() {
        assertEquals(true to TestDraft.DONE, TestDraft.said(reply(200, """{"ok": true, "saved": true}""")))
        assertEquals(false to TestDraft.TOO_OLD, TestDraft.said(reply(404)))
        assertEquals(false to TestDraft.TOO_OLD, TestDraft.said(reply(501)))
        val notWrong = TestDraft.said(
            reply(409, """{"error": "only an answer marked wrong can be kept as a test"}"""),
        )
        assertFalse(notWrong.first)
        assertTrue(notWrong.second.startsWith("Not saved. Only an answer marked wrong"))
        assertFalse(TestDraft.said(reply(500)).first)
    }

    @Test
    fun theRouteAndTheWordsMatchTheDesktop() {
        assertEquals("/api/feedback/test-draft", TestDraft.PATH)
        assertEquals("Save question as a test", TestDraft.SAVE_LABEL)
    }
}
