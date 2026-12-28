package com.jarvis.client

import com.jarvis.client.data.Security
import com.jarvis.client.data.SecurityRules
import com.jarvis.client.voice.WayAction
import com.jarvis.client.voice.WaysIn
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class WaysInTest {
    @Test
    fun `switch off never opens the microphone from the headset`() {
        WayAction.entries.forEach { assertFalse(WaysIn.headset(false, it).opensMic) }
        assertEquals(WayAction.CHAT, WaysIn.headset(false, WayAction.CHAT))
        assertEquals(WayAction.BACKGROUND, WaysIn.headset(true, WayAction.BACKGROUND))
    }

    @Test
    fun `a microphone choice for the assistant button asks first`() {
        val from = Security()
        assertTrue(SecurityRules.loosens(from, from.copy(assistantAction = WayAction.BACKGROUND)))
        assertTrue(SecurityRules.loosens(from, from.copy(assistantAction = WayAction.LISTEN)))
        assertFalse(SecurityRules.loosens(from, from.copy(assistantAction = WayAction.LIVE_SCREEN)))
        assertFalse(SecurityRules.loosens(from.copy(assistantAction = WayAction.LISTEN), from))
    }

    @Test
    fun `an unreadable choice falls back to the old behaviour`() {
        assertEquals(WayAction.CHAT, WayAction.fromWire("nonsense", WayAction.CHAT))
        assertEquals(Security().assistantAction, WayAction.CHAT)
    }
}
