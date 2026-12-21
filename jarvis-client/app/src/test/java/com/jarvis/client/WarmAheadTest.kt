package com.jarvis.client

import com.jarvis.client.net.ChatHistory
import com.jarvis.client.net.WarmAhead
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class WarmAheadTest {
    @Test fun oneWarmUpPerPause() {
        val t = WarmAhead.Trigger()
        var now = 1_000_000L
        assertFalse(t.typed("  ", now))
        assertTrue(t.typed("h", now))
        assertFalse(t.typed("he", now + 10))
        now += WarmAhead.PAUSE_MS + 100
        assertTrue(t.typed("hel", now))
        assertTrue("after an answer, the next typing warms", t.typed("n", now + 1, turns = 1))
    }

    @Test fun onlyARealSwitchIsRead() {
        fun read(s: String) = WarmAhead.parse(Json.parseToJsonElement(s).jsonObject)
        assertEquals(true, read("""{"on": true, "detail": "d"}""")?.on)
        assertNull(read("""{"on": "true"}"""))
    }

    @Test fun theWarmUpCarriesOnlyTheChatSoFar() {
        val messages = ChatHistory.messages(emptyList(), emptyList())
        assertEquals(0, messages.size)
    }
}
