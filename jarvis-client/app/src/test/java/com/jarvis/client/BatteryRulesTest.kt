package com.jarvis.client

import com.jarvis.client.localai.LocalClock
import com.jarvis.client.localai.LocalEnginePolicy
import com.jarvis.client.net.BatteryRules
import com.jarvis.client.net.LinkPace
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class BatteryRulesTest {

    @Test
    fun `nothing is saved until the owner turns it on`() {
        assertEquals("off", BatteryRules.mode(null))
        assertEquals("30s", BatteryRules.retry(null))
        assertFalse(BatteryRules.saving("off", saverOn = true, percent = 5, charging = false))
        assertEquals(30_000L, BatteryRules.retryCapMs("30s", inSight = false, charging = false))
    }

    @Test
    fun `saving follows the choice of when`() {
        assertTrue(BatteryRules.saving("saver", saverOn = true, percent = 90, charging = false))
        assertFalse(BatteryRules.saving("saver", saverOn = false, percent = 5, charging = false))
        assertTrue(BatteryRules.saving("low", saverOn = false, percent = 29, charging = false))
        assertFalse(BatteryRules.saving("low", saverOn = false, percent = 30, charging = false))
        assertFalse(BatteryRules.saving("low", saverOn = false, percent = 10, charging = true))
        assertFalse(BatteryRules.saving("low", saverOn = false, percent = -1, charging = false))
    }

    @Test
    fun `a long wait is used only after several quick tries, and never in use`() {
        val cap = BatteryRules.retryCapMs("5m", inSight = false, charging = false)
        assertEquals(300_000L, cap)
        assertEquals(3_000L, BatteryRules.offlineWaitMs(3_000L, 1, cap))
        assertEquals(300_000L, BatteryRules.offlineWaitMs(30_000L, BatteryRules.QUICK_TRIES + 1, cap))
        assertEquals(30_000L, BatteryRules.retryCapMs("5m", inSight = true, charging = false))
        assertEquals(30_000L, BatteryRules.retryCapMs("5m", inSight = false, charging = true))
    }

    @Test
    fun `an idle phone that is saving asks for fewer beats`() {
        assertEquals(60, LinkPace.wanted("off", inSight = false, charging = false, live = false, saving = true))
        assertEquals(120, LinkPace.wanted("2m", inSight = false, charging = false, live = false, saving = true))
        assertEquals(LinkPace.USUAL, LinkPace.wanted("off", inSight = true, charging = false, live = false, saving = true))
        assertEquals(LinkPace.USUAL, LinkPace.wanted("off", inSight = false, charging = false, live = false))
    }

    @Test
    fun `battery saver is mentioned only when something in use is affected`() {
        assertNull(BatteryRules.saverNotice(placeReminders = false, listening = false, listeningPaused = false))
        assertTrue(BatteryRules.saverNotice(true, false, false)!!.contains("place"))
        assertTrue(BatteryRules.saverNotice(false, true, true)!!.contains("paused"))
    }

    @Test
    fun `the settings reminder comes after an update or a lost permission`() {
        assertFalse(BatteryRules.shouldRemind(null, "a", wasAllowed = false, allowed = false, setUpDone = false))
        assertTrue(BatteryRules.shouldRemind("a", "b", wasAllowed = true, allowed = true, setUpDone = true))
        assertTrue(BatteryRules.shouldRemind("a", "a", wasAllowed = true, allowed = false, setUpDone = false))
        assertFalse(BatteryRules.shouldRemind("a", "a", wasAllowed = true, allowed = true, setUpDone = true))
        assertFalse(BatteryRules.shouldRemind("a", "b", wasAllowed = true, allowed = true, setUpDone = false))
    }

    @Test
    fun `low memory frees the model only when nothing was asked of it lately`() {
        var now = 0L
        val policy = LocalEnginePolicy(clock = LocalClock { now })
        assertFalse(policy.quietFor(30_000L))
        policy.touched()
        now = 10_000L
        assertFalse(policy.quietFor(30_000L))
        now = 40_000L
        assertTrue(policy.quietFor(30_000L))
        policy.generationStarted()
        assertFalse(policy.quietFor(0L))
    }

    @Test
    fun `OnePlus phones get their own steps`() {
        assertEquals(4, BatteryRules.steps("OnePlus").size)
        assertEquals(2, BatteryRules.steps("Google").size)
    }
}
