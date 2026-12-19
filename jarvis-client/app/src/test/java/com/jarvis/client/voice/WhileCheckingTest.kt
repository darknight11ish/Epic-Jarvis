package com.jarvis.client.voice

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Hey Atlas.", a pause, a question (field test, 2026-12-13): what is said
 * while the PC checks is kept, in order, up to a cap - and a question already
 * finished by then ends the clip at once instead of waiting out the window.
 */
class WhileCheckingTest {
    private val rate = 16_000
    private val chunk = 1_280 // WakeSpotter.CHUNK: 80 ms

    private fun tone(chunks: Int, level: Short = 3_000): ShortArray =
        ShortArray(chunks * chunk) { if (it % 2 == 0) level else (-level).toShort() }

    private fun quiet(chunks: Int): ShortArray = ShortArray(chunks * chunk)

    @Test
    fun keepsWhatIsSaidInOrder() {
        val h = WhileChecking(10 * chunk)
        val a = ShortArray(chunk) { 1 }
        val b = ShortArray(chunk) { 2 }
        assertTrue(h.push(a))
        assertTrue(h.push(b))
        val got = h.take()
        assertEquals(2 * chunk, got.size)
        assertEquals(1, got[0].toInt())
        assertEquals(2, got[chunk].toInt())
        assertEquals("taking empties it", 0, h.count)
    }

    @Test
    fun stopsAtTheCapAndKeepsTheStart() {
        val h = WhileChecking(chunk + 100)
        assertTrue(h.push(ShortArray(chunk) { 7 }))
        assertFalse("full after the cap", h.push(ShortArray(chunk) { 8 }))
        assertTrue(h.full)
        assertFalse("nothing more is kept", h.push(ShortArray(chunk) { 9 }))
        val got = h.take()
        assertEquals(chunk + 100, got.size)
        assertEquals(7, got[0].toInt())
        assertEquals(8, got[chunk + 99].toInt())
    }

    @Test
    fun droppedIsGone() {
        val h = WhileChecking(10 * chunk)
        h.push(ShortArray(chunk) { 5 })
        h.drop()
        assertEquals(0, h.count)
        assertArrayEquals(ShortArray(0), h.take())
    }

    @Test
    fun aQuestionFinishedDuringTheCheckEndsAtOnce() {
        // 1 s of question, then 1.2 s of quiet: all heard while the PC checked.
        val heard = tone(12) + quiet(15)
        val end = TurnEnd(graceSeconds = 8f, useModel = false, maxPauseSeconds = TurnEnd.PAUSE_WITHOUT_MODEL)
        val at = WhileChecking.replay(end, heard, chunk, rate, null)
        assertTrue("ended inside what was held, not after 8 s of waiting", at in 1..heard.size)
        assertTrue("the whole question is in the clip", at >= 12 * chunk)
    }

    @Test
    fun aQuestionStillGoingKeepsRecording() {
        val heard = quiet(5) + tone(10)
        val end = TurnEnd(graceSeconds = 8f, useModel = false, maxPauseSeconds = TurnEnd.PAUSE_WITHOUT_MODEL)
        assertEquals(-1, WhileChecking.replay(end, heard, chunk, rate, null))
        assertTrue(end.heardSpeech)
    }

    @Test
    fun nothingSaidYetKeepsWaitingForTheQuestion() {
        val end = TurnEnd(graceSeconds = 8f, useModel = false, maxPauseSeconds = TurnEnd.PAUSE_WITHOUT_MODEL)
        assertEquals("2 s of quiet is inside an 8 s window", -1, WhileChecking.replay(end, quiet(25), chunk, rate, null))
    }

    @Test
    fun smartTurnIsAskedAndCanEndIt() {
        val heard = tone(10) + quiet(5)
        val end = TurnEnd(graceSeconds = 8f, useModel = true)
        val asked = ArrayList<Int>()
        val at = WhileChecking.replay(end, heard, chunk, rate) { n -> asked += n; true }
        assertTrue("the model was asked at the pause", asked.isNotEmpty())
        assertEquals(asked.first(), at)
    }
}
