package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ChatBranchTest {
    private fun obj(s: String) = JarvisJson.parseToJsonElement(s) as JsonObject

    @Test
    fun bodiesAreExactlyWhatThePcTakes() {
        assertEquals(
            """{"id":"conv-12345678","picks":[0,4],"mode":"normal"}""",
            ChatBranch.body("conv-12345678", setOf(4, 0), ChatBranch.NORMAL, "ignored"),
        )
        assertEquals(
            """{"id":"conv-12345678","picks":[1],"mode":"cloud","question":"why?"}""",
            ChatBranch.body("conv-12345678", listOf(1), ChatBranch.CLOUD, "why?"),
        )
        assertEquals("""{"id":"c","summary":true}""", ChatBranch.mergeBody("c", true))
    }

    @Test
    fun aRefusalKeepsThePcsSentence() {
        val r = ChatBranch.result(obj("""{"ok":false,"error":"private","message":"No."}"""))
        assertFalse(r.ok)
        assertEquals("No.", r.said)
        assertFalse(ChatBranch.result(null).ok)
    }

    @Test
    fun incognitoMessagesAreRead() {
        val r = ChatBranch.result(
            obj("""{"ok":true,"messages":[{"role":"user","content":"hi","provenance":"typed"},{"role":"assistant","content":"yo"}]}"""),
        )
        assertTrue(r.ok)
        assertEquals(listOf("user", "assistant"), r.messages.map { it.role })
        assertEquals("typed", r.messages[0].provenance)
    }
}
