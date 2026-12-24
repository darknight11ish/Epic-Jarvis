package com.jarvis.client.voice

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** A bare "stop" heard by the phone also ends the PC's running work. */
class SpokenStopTest {
    @Test
    fun listensOnlyWhileTheAnswerIsOnItsWay() {
        assertTrue(SpokenStop.listensFor(VoiceSession.Phase.VERIFYING))
        assertTrue(SpokenStop.listensFor(VoiceSession.Phase.THINKING))
        // SPEAKING has its own listener; OFF and CAPTURING are the owner's turn.
        assertFalse(SpokenStop.listensFor(VoiceSession.Phase.SPEAKING))
        assertFalse(SpokenStop.listensFor(VoiceSession.Phase.OFF))
        assertFalse(SpokenStop.listensFor(VoiceSession.Phase.CAPTURING))
    }

    @Test
    fun asksForTheSmallStopNotStopEverything() {
        val body = Json.parseToJsonElement(SpokenStop.BODY).jsonObject
        assertEquals(JsonPrimitive("work"), body["scope"])
        assertEquals(JsonPrimitive(true), body["spoken"])
    }

    @Test
    fun showsThePcsWordsWhenSomethingStopped() {
        val reply = JsonObject(
            mapOf(
                "stopped" to JsonArray(listOf(JsonPrimitive("computer control"))),
                "message" to JsonPrimitive("Stopped. computer control"),
            ),
        )
        assertEquals("Stopped. computer control", SpokenStop.notice(reply))
    }

    @Test
    fun saysNothingWhenNothingWasRunning() {
        val reply = JsonObject(
            mapOf(
                "stopped" to JsonArray(emptyList()),
                "message" to JsonPrimitive("Nothing was running, so there was nothing to stop."),
            ),
        )
        assertNull(SpokenStop.notice(reply))
        assertNull(SpokenStop.notice(null))
        assertNull(SpokenStop.notice(JsonObject(emptyMap())))
    }
}
