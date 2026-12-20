package com.jarvis.client

import com.jarvis.client.voice.BargeIn
import com.jarvis.client.voice.QuickStop
import com.jarvis.client.voice.QuickStop.Action
import com.jarvis.client.voice.QuickStop.Change
import com.jarvis.client.voice.QuickStopListener
import com.jarvis.client.voice.StopHead
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Quick phrase "Stop" for a ringing alarm (2026-12-15): when a heard "stop"
 * silences a ringing Atlas alarm, and when it must do nothing at all. On a
 * plain JVM; nothing here can tell how well the word is heard over a real
 * alarm in a real room - that needs the owner's phone.
 */
class QuickStopTest {

    private val stopT = StopHead.THRESHOLD
    private val wakeT = 0.5f

    private fun decide(
        enabled: Boolean = true,
        ringing: Boolean = true,
        speaking: Boolean = false,
        stop: Float = 0.9f,
        wake: Float = 0f,
    ) = QuickStop.decide(enabled, ringing, speaking, stop, wake, stopT, wakeT)

    // ---- the rule ----------------------------------------------------------

    @Test
    fun `stop while an alarm rings silences it`() {
        assertEquals(Action.STOP_RINGING, decide())
        assertEquals(Action.STOP_RINGING, decide(stop = stopT))
    }

    @Test
    fun `nothing ringing - a stop does nothing`() {
        assertEquals(Action.NONE, decide(ringing = false))
    }

    @Test
    fun `switch off - a stop does nothing, even while ringing`() {
        assertEquals(Action.NONE, decide(enabled = false))
    }

    @Test
    fun `a weak score does nothing`() {
        assertEquals(Action.NONE, decide(stop = stopT - 0.01f))
    }

    @Test
    fun `hey atlas in the same step wins`() {
        assertEquals(Action.NONE, decide(wake = wakeT))
    }

    @Test
    fun `while Atlas talks the old barge-in rules apply, unchanged`() {
        assertEquals(Action.NONE, decide(speaking = true))
        // ...and there "stop" still silences Atlas's voice, nothing more.
        assertEquals(
            BargeIn.Action.STOP_SPEAKING,
            BargeIn.decide(0.9f, 0f, stopT, wakeT, speakingText = "Your alarm is ringing."),
        )
    }

    // ---- the listener ------------------------------------------------------

    private val score: (Array<FloatArray>) -> Float = { w -> w[0][0] }
    private fun window(v: Float) = arrayOf(floatArrayOf(v))

    private class Fake(var on: Boolean = true, var ringing: Boolean = true) {
        var asked = 0
        fun listener() = QuickStopListener({ on }, { asked++; ringing })
    }

    /** One buffer: begin, the spotter calling back once with [stop], end. */
    private fun step(l: QuickStopListener, now: Long, stop: Float, wake: Float = 0f): Boolean {
        l.begin(now, score)?.invoke(window(stop))
        return l.end(now, floatArrayOf(wake), wakeT)
    }

    @Test
    fun `switched off - nothing is scored and Android is never asked`() {
        val f = Fake(on = false)
        val l = f.listener()
        assertNull(l.begin(0, score))
        assertFalse(step(l, 80, 0.99f))
        assertEquals(0, f.asked)
    }

    @Test
    fun `no stop model - nothing is scored`() {
        val f = Fake()
        val l = f.listener()
        assertNull(l.begin(0, null))
        assertEquals(0, f.asked)
    }

    @Test
    fun `not ringing - nothing is scored`() {
        val f = Fake(ringing = false)
        val l = f.listener()
        assertNull(l.begin(0, score))
        assertFalse(l.end(0, floatArrayOf(0f), wakeT))
    }

    @Test
    fun `ringing - a stop fires once`() {
        val f = Fake()
        val l = f.listener()
        assertNotNull(l.begin(0, score))
        assertFalse(l.end(0, floatArrayOf(0f), wakeT)) // nothing scored yet in that step
        assertTrue(step(l, 80, 0.9f))
        // The same word is still in the model's window for a while: not acted on twice.
        assertFalse(step(l, 160, 0.9f))
        assertFalse(step(l, 80 + QuickStopListener.QUIET_AFTER_MS - 1, 0.9f))
    }

    @Test
    fun `a new alarm after the quiet spell can be stopped again`() {
        val f = Fake()
        val l = f.listener()
        assertTrue(step(l, 0, 0.9f))
        assertTrue(step(l, QuickStopListener.QUIET_AFTER_MS, 0.9f))
    }

    @Test
    fun `hey atlas in the same buffer wins in the listener too`() {
        val l = Fake().listener()
        assertFalse(step(l, 0, 0.9f, wake = 0.9f))
    }

    @Test
    fun `Android is asked at most once a second`() {
        val f = Fake()
        val l = f.listener()
        for (t in 0L until 1_000L step 80L) step(l, t, 0.1f)
        assertEquals(1, f.asked)
        step(l, 1_000L, 0.1f)
        assertEquals(2, f.asked)
    }

    @Test
    fun `an alarm that starts ringing is noticed within a second`() {
        val f = Fake(ringing = false)
        val l = f.listener()
        assertFalse(step(l, 0, 0.9f))
        f.ringing = true
        assertFalse(step(l, 500, 0.9f)) // the last answer still stands
        assertTrue(step(l, 1_000, 0.9f))
    }

    @Test
    fun `turning the switch off stops it at once`() {
        val f = Fake()
        val l = f.listener()
        step(l, 0, 0.1f)
        f.on = false
        assertFalse(step(l, 80, 0.99f))
    }

    // ---- by chat and by voice ---------------------------------------------

    @Test
    fun `the on, off and question sentences`() {
        for (said in listOf("turn on quick stop", "Turn on quick phrases.", "Hey Atlas, enable quick stop",
            "quick stop on", "let me say stop to stop an alarm")) {
            assertEquals(said, Change.ON, QuickStop.command(said))
        }
        for (said in listOf("turn off quick stop", "Atlas: disable quick phrases!", "don’t use quick stop")) {
            assertEquals(said, Change.OFF, QuickStop.command(said))
        }
        assertEquals(Change.ASK, QuickStop.command("Is quick stop on?"))
    }

    @Test
    fun `ordinary sentences are never taken`() {
        for (said in listOf("", "stop", "Stop!", "hey atlas stop", "stop the alarm",
            "what is quick stop", "turn on the lights quick", "quick")) {
            assertNull(said, QuickStop.command(said))
        }
    }

    @Test
    fun `the words say off by default, what it does, and that it can go off by mistake`() {
        assertTrue(QuickStop.describe(false).startsWith("Off"))
        assertTrue(QuickStop.describe(true).startsWith("On"))
        assertTrue(QuickStop.describe(true).contains("Hey Atlas"))
        assertTrue(QuickStop.NOTE.contains("by mistake"))
        assertTrue(QuickStop.SAID_ON.contains("by mistake"))
        for (s in listOf(QuickStop.NAME, QuickStop.NOTE, QuickStop.describe(true), QuickStop.describe(false),
            QuickStop.SAID_ON, QuickStop.SAID_OFF, QuickStop.stateLine(true), QuickStop.stateLine(false))) {
            assertFalse(s, s.contains("Jarvis"))
        }
    }
}
