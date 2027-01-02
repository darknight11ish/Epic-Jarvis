package com.jarvis.client

import com.jarvis.client.net.ChatHistory
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.TemporaryChat
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The phone's Incognito goes as the stricter PRIVATE chat when the PC has it
 * (2026-12-08, the parity review: the desktop's one Incognito chip has been
 * `private: true` since 2026-10-27, so the same word meant two different
 * promises). docs/JARVIS-API.md section 156. Pure JVM, no Android types.
 */
class PrivateChatTest {

    private fun body(temporary: Boolean, private: Boolean): JsonObject =
        JarvisJson.parseToJsonElement(
            ChatHistory.requestBody(
                emptyList(), ChatHistory.asking("hello"), conversationId = "conv-00000001",
                temporary = temporary, private = private,
            ),
        ).jsonObject

    @Test
    fun aPrivateRequestCarriesPrivateAndNotTemporary() {
        val b = body(temporary = false, private = true)
        assertTrue(b.containsKey("private"))
        assertFalse("the PC implies the temporary half itself", b.containsKey("temporary"))
    }

    @Test
    fun anOrdinaryOrTemporaryRequestIsWhatItAlwaysWas() {
        assertFalse(body(temporary = false, private = false).containsKey("private"))
        assertFalse(body(temporary = false, private = false).containsKey("temporary"))
        val t = body(temporary = true, private = false)
        assertTrue(t.containsKey("temporary"))
        assertFalse(t.containsKey("private"))
    }

    @Test
    fun aPrivateAnswerMustBeConfirmedByTheRouteHeader() {
        assertEquals(emptyList<String>(), TemporaryChat.notes(true, """{"private":true}""", sentPrivate = true))
        for (unconfirmed in listOf(null, "", "{}", """{"temporary":true}""", """{"private":"true"}""")) {
            assertEquals(
                listOf(TemporaryChat.PRIVATE_NOT_CONFIRMED),
                TemporaryChat.notes(true, unconfirmed, sentPrivate = true),
            )
        }
        // An ordinary temporary question is judged exactly as before.
        assertEquals(listOf(TemporaryChat.NOT_CONFIRMED), TemporaryChat.notes(true, "{}"))
    }

    @Test
    fun theWordsMatchTheDesktops() {
        assertEquals("private_chat", TemporaryChat.PRIVATE_CAPABILITY)
        assertEquals("private", TemporaryChat.PRIVATE_FIELD)
        assertTrue(TemporaryChat.PRIVATE_NOTE.contains("no tools"))
    }

    @Test
    fun startAPrivateChatIsAWholeSentence() {
        for (words in listOf("start a private chat", "Start a new private chat.", "open an incognito chat",
            "turn on incognito", "go incognito", "switch to incognito mode please",
            "can you start a temporary chat?", "hey Atlas, start a private chat",
            "can you please start a private chat", "start a private chat, please",
            "I want to start a private chat", "start a private chat now", "launch a private chat",
            "launch incognito", "start a private session", "let's start a private chat")) {
            assertTrue(words, TemporaryChat.asksToStart(words))
        }
        for (words in listOf("open the private folder", "start a chat about private schools",
            "what is a private chat?", "how do I start a private chat", "don't start a private chat",
            "start over", "go", "use private", "")) {
            assertFalse(words, TemporaryChat.asksToStart(words))
        }
    }
}
