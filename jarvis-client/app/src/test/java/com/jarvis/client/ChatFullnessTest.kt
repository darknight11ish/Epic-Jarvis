package com.jarvis.client

import com.jarvis.client.net.ChatFullness
import com.jarvis.client.net.ChatHistory
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** "How full is this chat" (2026-12-13; backend jarvis_chat_fullness.py). */
class ChatFullnessTest {
    private fun pairs(n: Int) = List(n) { ChatHistory.Exchange("q", "a") }

    @Test
    fun theLineShowsFromHalfFull() {
        assertNull(ChatFullness.view(pairs(4)).line)
        assertEquals("This chat is about 50% full.", ChatFullness.view(pairs(5)).line)
        assertFalse(ChatFullness.view(pairs(5)).button)
        val near = ChatFullness.view(pairs(8))
        assertEquals(ChatFullness.LINE_NEAR.replace("{pct}", "80"), near.line)
        assertTrue(near.button)
        assertNull(ChatFullness.view(pairs(8), on = false).line)
        assertEquals(50, ChatFullness.percent(1, 9_000))
        assertEquals(100, ChatFullness.percent(40, 99_999))
    }

    @Test
    fun theSummaryIsSeededWithNoTag() {
        val seeded = ChatFullness.seeded("  We planned the trip.  ")
        assertEquals(1, seeded.size)
        assertEquals(ChatFullness.SEED_QUESTION, seeded[0].question)
        assertEquals("We planned the trip.", seeded[0].answer)
        assertEquals(ChatFullness.NO_TAG, seeded[0].asked.single().provenance)
        assertTrue(ChatFullness.seeded(" ").isEmpty())
    }

    @Test
    fun theSwitchIsOnUnlessThePcSaysOff() {
        assertTrue(ChatFullness.switchOn(null))
        assertTrue(ChatFullness.switchOn(JsonObject(mapOf("enabled" to JsonPrimitive(true)))))
        assertFalse(ChatFullness.switchOn(JsonObject(mapOf("enabled" to JsonPrimitive(false)))))
        assertTrue(ChatFullness.switchOn(JsonObject(mapOf("enabled" to JsonPrimitive("false")))))
        assertEquals("{\"enabled\":false}", ChatFullness.enabledBody(false))
    }
}
