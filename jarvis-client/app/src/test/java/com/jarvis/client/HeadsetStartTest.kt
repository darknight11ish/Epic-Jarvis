package com.jarvis.client

import com.jarvis.client.data.Security
import com.jarvis.client.data.SecurityRules
import com.jarvis.client.voice.HeadsetStart
import com.jarvis.client.voice.LiveAudioRoute
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** A headset press starts Live with no tap only when every condition holds. */
// Locked and unlocked phones have their own rule (the owner's choice of 2026-12-22).
class HeadsetStartTest {

    private val headset = listOf(LiveAudioRoute.TYPE_BLUETOOTH_SCO)

    private fun may(
        on: Boolean = true,
        locked: Boolean? = false,
        appLock: Boolean = false,
        devices: List<Int> = headset,
    ) = HeadsetStart.mayStart(on, locked, appLock, devices)

    @Test
    fun `starts with the switch on, unlocked and a headset connected`() {
        assertTrue(may())
        assertTrue(may(devices = listOf(LiveAudioRoute.TYPE_BLE_HEADSET)))
    }

    @Test
    fun `any missing condition means no start`() {
        assertFalse(may(on = false))
        assertFalse(may(locked = true))
        assertFalse(may(locked = null))
        assertFalse(may(appLock = true))
        assertFalse(may(devices = emptyList()))
        // The phone's own speaker (2) and a wired headset (3) are not Bluetooth headsets.
        assertFalse(may(devices = listOf(2, 3)))
    }

    @Test
    fun `on a locked phone it needs the switch, a headset and App lock off`() {
        assertTrue(HeadsetStart.mayStartLocked(true, false, headset))
        assertFalse(HeadsetStart.mayStartLocked(false, false, headset))
        assertFalse(HeadsetStart.mayStartLocked(true, true, headset))
        assertFalse(HeadsetStart.mayStartLocked(true, false, emptyList()))
        assertFalse(HeadsetStart.mayStartLocked(true, false, listOf(2, 3)))
    }

    @Test
    fun `the words say what is left to worry about`() {
        assertTrue("recording of your voice" in HeadsetStart.DETAIL)
        assertTrue("need you to unlock" in HeadsetStart.DETAIL)
    }

    @Test
    fun `off by default, and turning it on asks for the check`() {
        assertFalse(Security().headsetStartsLive)
        val on = Security(headsetStartsLive = true)
        assertTrue(SecurityRules.loosens(Security(), on))
        assertFalse(SecurityRules.loosens(on, Security()))
    }
}
