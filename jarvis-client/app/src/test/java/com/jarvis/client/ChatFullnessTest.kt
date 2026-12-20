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
        assertNull(ChatFullness.view(pairs(4), limit = 10).line)
        assertEquals("This chat is about 50% full.", ChatFullness.view(pairs(5), limit = 10).line)
        assertFalse(ChatFullness.view(pairs(5), limit = 10).button)
        assertNull(ChatFullness.view(pairs(5)).line)
        val near = ChatFullness.view(pairs(8), limit = 10)
        assertEquals(ChatFullness.LINE_NEAR.replace("{pct}", "80"), near.line)
        assertTrue(near.button)
        assertNull(ChatFullness.view(pairs(8), on = false, limit = 10).line)
        assertEquals(50, ChatFullness.percent(15, 10))
        assertEquals(50, ChatFullness.percent(1, ChatHistory.MAX_CHARS / 2))
        assertEquals(100, ChatFullness.percent(99, 999_999))
    }

    @Test
    fun fullIsTheOwnersOwnNumber() {
        assertEquals(30, ChatFullness.DEFAULT_EXCHANGES)
        assertEquals(10, ChatFullness.limit(JsonObject(mapOf("max_exchanges" to JsonPrimitive(10)))))
        assertEquals(ChatHistory.MAX_EXCHANGES, ChatFullness.limit(JsonObject(mapOf("max_exchanges" to JsonPrimitive(999)))))
        assertEquals(30, ChatFullness.limit(JsonObject(mapOf("max_exchanges" to JsonPrimitive("10")))))
        assertEquals(30, ChatFullness.limit(JsonObject(mapOf("max_exchanges" to JsonPrimitive(0)))))
        assertEquals(30, ChatFullness.limit(null))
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
