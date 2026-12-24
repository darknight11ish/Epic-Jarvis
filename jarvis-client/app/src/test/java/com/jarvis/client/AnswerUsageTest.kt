package com.jarvis.client

import com.jarvis.client.net.AnswerUsage
import com.jarvis.client.net.AppSettingRoute
import com.jarvis.client.net.ChatChunkParser
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Tokens and speed under answers (2026-12-22): the desktop's words, nothing when unknown. */
class AnswerUsageTest {
    @Test
    fun theStreamLineBecomesTheSentence() {
        val got = ChatChunkParser.consume(""": jarvis-usage {"in":812,"out":143,"per_second":42.0}""")
        val usage = (got as ChatChunkParser.Result.Usage).usage
        assertEquals("812 tokens in · 143 out · 42 tokens per second", AnswerUsage.text(usage))
    }

    @Test
    fun unknownCountsAreLeftOut() {
        val usage = AnswerUsage.fromLine(""": jarvis-usage {"out":7,"per_second":0}""")!!
        assertEquals("7 tokens out", AnswerUsage.text(usage))
        assertNull(AnswerUsage.fromLine(": jarvis-usage {}"))
        assertNull(AnswerUsage.fromLine(": keepalive"))
    }

    @Test
    fun thePhoneTakesTheSwitchByChat() {
        assertEquals(listOf("on", "off"), AppSettingRoute.PHONE_KEYS.getValue("answer_usage"))
        assertTrue(AnswerUsage.TITLE.isNotBlank())
    }
}
