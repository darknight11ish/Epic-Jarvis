package com.jarvis.client

import com.jarvis.client.data.Security
import com.jarvis.client.data.SecurityRules
import com.jarvis.client.voice.AssistantRoute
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
        val from = Security(assistantAction = WayAction.CHAT)
        assertTrue(SecurityRules.loosens(from, from.copy(assistantAction = WayAction.BACKGROUND)))
        assertTrue(SecurityRules.loosens(from, from.copy(assistantAction = WayAction.LISTEN)))
        assertFalse(SecurityRules.loosens(from, from.copy(assistantAction = WayAction.LIVE_SCREEN)))
        assertFalse(SecurityRules.loosens(from.copy(assistantAction = WayAction.LISTEN), from))
    }

    @Test
    fun `an unreadable choice falls back to what was passed`() {
        assertEquals(WayAction.CHAT, WayAction.fromWire("nonsense", WayAction.CHAT))
    }

    @Test
    fun `the assistant call opens the listening panel unless the owner chose otherwise`() {
        assertEquals(WayAction.LISTEN, Security().assistantAction)
        assertEquals(WayAction.LISTEN, load(emptyMap()))
        // "chat" saved under the old key was only the old default.
        assertEquals(WayAction.LISTEN, load(mapOf(SecurityRules.KEY_ASSISTANT_ACTION_OLD to "chat")))
        assertEquals(
            WayAction.BACKGROUND,
            load(mapOf(SecurityRules.KEY_ASSISTANT_ACTION_OLD to "live_background")),
        )
        assertEquals(WayAction.CHAT, load(mapOf(SecurityRules.KEY_ASSISTANT_ACTION to "chat")))
    }

    @Test
    fun `each choice goes where it says`() {
        fun go(chosen: WayAction, askedByApp: Boolean = false, panelOk: Boolean = true, liveOk: Boolean = true) =
            WaysIn.assistant(chosen, askedByApp, panelOk, liveOk)
        assertEquals(AssistantRoute.PANEL_LISTEN, go(WayAction.LISTEN))
        assertEquals(AssistantRoute.APP, go(WayAction.LISTEN, panelOk = false))
        assertEquals(AssistantRoute.APP, go(WayAction.CHAT))
        assertEquals(AssistantRoute.LIVE_SCREEN, go(WayAction.LIVE_SCREEN))
        assertEquals(AssistantRoute.LIVE_BACKGROUND, go(WayAction.BACKGROUND))
        assertEquals(AssistantRoute.APP, go(WayAction.BACKGROUND, liveOk = false))
    }

    @Test
    fun `another app asking never opens the microphone or starts Live`() {
        WayAction.entries.forEach {
            val route = WaysIn.assistant(it, askedByApp = true, panelOk = true, liveOk = true)
            assertTrue(route == AssistantRoute.PANEL_QUIET || route == AssistantRoute.APP)
        }
    }

    @Test
    fun `only the panel and Open Atlas read the screen`() {
        assertTrue(WaysIn.readsScreen(WayAction.LISTEN, false))
        assertTrue(WaysIn.readsScreen(WayAction.CHAT, false))
        assertFalse(WaysIn.readsScreen(WayAction.LIVE_SCREEN, false))
        assertFalse(WaysIn.readsScreen(WayAction.BACKGROUND, false))
    }

    private fun load(saved: Map<String, String>) =
        SecurityRules.fromStored { saved[it] }.assistantAction
}
