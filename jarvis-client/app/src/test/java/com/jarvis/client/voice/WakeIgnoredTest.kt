package com.jarvis.client.voice

import com.jarvis.client.net.Heard
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Test

/** The line shown when the PC drops a "Hey Atlas" (field test, 2026-12-13). */
class WakeIgnoredTest {
    @Test
    fun noPhraseOnThePc() {
        val h = Heard(ok = false, reason = "no \"hey atlas\" in that recording")
        assertEquals(WakeIgnored.NO_PHRASE, WakeIgnored.notice(h))
    }

    @Test
    fun notTheOwnersVoice() {
        val h = Heard(ok = false, owner = false, score = 0.31f, threshold = 0.6f)
        assertEquals(WakeIgnored.NOT_YOU, WakeIgnored.notice(h))
    }

    @Test
    fun tooShortToCheck() {
        assertEquals(WakeIgnored.TOO_SHORT, WakeIgnored.notice(Heard(tooShort = true)))
    }

    @Test
    fun nothingForTheStopWordTheOtherDeviceOrAnUnavailablePc() {
        assertNull(WakeIgnored.notice(Heard(stop = true)))
        assertNull(WakeIgnored.notice(Heard(otherDevice = true)))
        assertNull(WakeIgnored.notice(Heard(available = false)))
    }

    @Test
    fun nothingForAnAcceptedWake() {
        assertNull(WakeIgnored.notice(Heard(ok = true, owner = true, wakeHeard = true, score = 0.9f)))
    }

    @Test
    fun theLinesNameTheAppAndNotTheOldName() {
        for (line in listOf(WakeIgnored.NO_PHRASE, WakeIgnored.NOT_YOU, WakeIgnored.TOO_SHORT)) {
            assertFalse(line, line.contains("Jarvis"))
        }
    }
}
