package com.jarvis.client.voice

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The wake counters' arithmetic, off-device. */
class WakeStatsTest {

    @Test
    fun countsHeardAcceptedAndIgnored() {
        val s = WakeStats().onHeard().onVerdict(WakeRules.Verdict.ANSWER)
            .onHeard().onVerdict(WakeRules.Verdict.IGNORE).onHeard().onNotSent()
        assertEquals(3, s.heard)
        assertEquals(1, s.accepted)
        assertEquals(1, s.ignored)
        assertEquals(1, s.notSent)
    }

    @Test
    fun roundTripsAndSurvivesGarbage() {
        val s = WakeStats(1, 2, 3, 4, 5L, 6, 7L)
        assertEquals(s, WakeStats.decode(s.encode()))
        assertEquals(WakeStats(), WakeStats.decode("nope"))
        assertEquals(WakeStats(), WakeStats.decode(null))
    }

    @Test
    fun batteryOnlyCountsLongUnchargedSessions() {
        val h = WakeStats.HOUR_MS
        assertEquals(0, WakeStats().onSession(h, 80, 75, charged = true).dropPct)
        assertEquals(0, WakeStats().onSession(10 * 60_000L, 80, 79, charged = false).dropPct)
        assertEquals(0, WakeStats().onSession(h, null, 75, charged = false).dropPct)
        val ok = WakeStats().onSession(2 * h, 80, 76, charged = false)
        assertEquals(4, ok.dropPct)
        assertEquals(2 * h, ok.listenMs)
        assertTrue(ok.sentence()!!.contains("2.0% per hour"))
    }

    @Test
    fun saysNothingUntilThereIsSomething() {
        assertNull(WakeStats().sentence())
        assertTrue(WakeStats(heard = 1, accepted = 1, listenMs = 60_000).sentence()!!.contains("Hey Atlas"))
    }

    @Test
    fun ignoredPerHourNeedsAnHour() {
        assertTrue(!WakeStats(heard = 2, ignored = 2, listenMs = 20 * 60_000L).sentence()!!.contains("per hour"))
        assertTrue(WakeStats(heard = 2, ignored = 2, listenMs = 2 * WakeStats.HOUR_MS).sentence()!!.contains("1.0 ignored per hour"))
    }

    @Test
    fun anAnswerOnTheOtherDeviceIsNotAWrongWake() {
        val s = WakeStats().onHeard().onOtherDevice()
        assertEquals(1, s.otherDevice)
        assertEquals(0, s.ignored)
        assertTrue(s.copy(listenMs = WakeStats.HOUR_MS).sentence()!!.contains("1 answered on your PC instead"))
    }

    @Test
    fun nearMissesAreCountedKeptAndSaid() {
        val s = WakeStats().onHeard().onNearMiss().onNearMiss()
        assertEquals(2, s.nearMiss)
        assertEquals(s, WakeStats.decode(s.encode()))
        assertTrue(s.copy(listenMs = WakeStats.HOUR_MS).sentence()!!.contains("came close 2 more times"))
        assertTrue(!WakeStats(heard = 1, listenMs = WakeStats.HOUR_MS).sentence()!!.contains("came close"))
    }

    @Test
    fun eightNumberCountersStillRead() {
        assertEquals(WakeStats(1, 2, 3, 4, 5L, 6, 7L, 8, 0), WakeStats.decode("1,2,3,4,5,6,7,8"))
    }

    @Test
    fun oldSevenNumberCountersStillRead() {
        assertEquals(WakeStats(1, 2, 3, 4, 5L, 6, 7L), WakeStats.decode("1,2,3,4,5,6,7"))
        val s = WakeStats(1, 2, 3, 4, 5L, 6, 7L, 8)
        assertEquals(s, WakeStats.decode(s.encode()))
    }

    /** Field test 2026-12-18, finding 14: the running session counts while it runs. */
    @Test
    fun theRunningSessionCountsWhileOn() {
        val s = WakeStats(heard = 6, accepted = 2, ignored = 4)
        assertTrue(s.sentence()!!.startsWith("Switched on for 0 min"))
        assertTrue(s.sentence(liveMs = 39 * 60_000L)!!.startsWith("Switched on for 39 min"))
        // Nothing heard yet, but a quarter hour on: the line shows.
        assertTrue(WakeStats().sentence(liveMs = 20 * 60_000L) != null)
        // The saved counter is not changed by reading it.
        assertEquals(0L, s.listenMs)
    }
}
