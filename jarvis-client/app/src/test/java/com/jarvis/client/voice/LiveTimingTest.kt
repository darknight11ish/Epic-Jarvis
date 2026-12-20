package com.jarvis.client.voice

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** Where one Live answer's seconds went, on the phone (2026-12-19). */
class LiveTimingTest {

    private val full = LiveTiming(
        waitedMs = 500, clipAt = 10_000, heardAt = 11_200, wordsAt = 13_600, soundAt = 15_100,
    )

    @Test
    fun `each step is the gap between its marks`() {
        assertEquals(1_200L, full.hearingMs)
        assertEquals(2_400L, full.thinkingMs)
        assertEquals(1_500L, full.speakingMs)
        assertEquals(5_600L, full.totalMs)
    }

    @Test
    fun `the line says the total first, then each step, in seconds`() {
        assertEquals(
            "Last answer: 5.6 s to the first sound (waiting for you to finish 0.5 s, " +
                "sending and hearing 1.2 s, thinking 2.4 s, making the sound 1.5 s).",
            full.line(),
        )
        assertEquals("waited=500 hearing=1200 thinking=2400 speaking=1500 total=5600", full.logLine())
    }

    @Test
    fun `nothing is shown before the first sound`() {
        assertNull(full.copy(soundAt = null).line())
    }

    @Test
    fun `a missing mark leaves its step out, never a made-up number`() {
        val noWords = full.copy(wordsAt = null)
        assertNull(noWords.thinkingMs)
        assertNull(noWords.speakingMs)
        assertEquals(
            "Last answer: 5.6 s to the first sound (waiting for you to finish 0.5 s, sending and hearing 1.2 s).",
            noWords.line(),
        )
    }
}
