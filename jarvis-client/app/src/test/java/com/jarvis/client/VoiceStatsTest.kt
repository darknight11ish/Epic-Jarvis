package com.jarvis.client

import com.jarvis.client.net.VoiceStats
import com.jarvis.client.voice.LiveTiming
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class VoiceStatsTest {
    @Test
    fun theSwitchIsReadAndOnlyASentSwitchCounts() {
        fun read(json: String) = com.jarvis.client.net.VoiceStats.recording(
            kotlinx.serialization.json.Json.parseToJsonElement(json) as kotlinx.serialization.json.JsonObject,
        )
        org.junit.Assert.assertNull(read("""{"available": true}"""))
        val off = read("""{"recording": {"on": false, "explain": "numbers only"}}""")!!
        org.junit.Assert.assertFalse(off.on)
        org.junit.Assert.assertEquals("numbers only", off.explain)
        org.junit.Assert.assertEquals("""{"enabled":true}""", com.jarvis.client.net.VoiceStats.recordingBody(true))
    }

    private fun parse(s: String) = VoiceStats.parse(Json.parseToJsonElement(s).jsonObject)

    @Test
    fun theTotalsBecomeLines() {
        val view = parse(
            """{"available": true, "sentence": "Faster.", "records_start": "2026-12-20",
               "note": "Not counted: private chats.",
               "this": {"answers": 12, "spoken": 5, "total_first_sound_ms": 900.0, "missed": 2},
               "before": {"answers": 4},
               "by_day": [{"date": "2026-12-31", "answers": 3, "today": true}],
               "stages": [{"label": "Turning speech into words", "median_ms": 300, "turns": 5}],
               "phone": {"turns": 0},
               "missed": [{"label": "Too short to check", "count": 2}]}""",
        )!!
        assertEquals("12", view.figures[0].now)
        assertEquals("4", view.figures[0].before)
        assertEquals("0.9 s", view.figures.first { it.label == "Wait for the first sound" }.now)
        assertEquals("–", view.figures.first { it.label == "Wait for the first sound" }.before)
        assertTrue(view.cards.any { "Today so far: 3" in it.lines })
        assertTrue(view.cards.none { it.title.startsWith("As the phone") })
        assertEquals("Records start on 2026-12-20.", view.footer[0])
    }

    @Test
    fun anOldPcIsNotAPage() {
        assertNull(parse("""{"available": false}"""))
    }

    @Test
    fun onlyNumbersAreSent() {
        val body = VoiceStats.phoneBody(LiveTiming(waitedMs = 500, clipAt = 1000, heardAt = 1600, wordsAt = 2500, soundAt = 2700))
        assertEquals(
            """{"waited_ms":500,"hearing_ms":600,"thinking_ms":900,"speaking_ms":200,"total_ms":2200}""",
            body,
        )
    }
}
