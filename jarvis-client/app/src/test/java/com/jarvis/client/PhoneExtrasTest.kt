package com.jarvis.client

import com.jarvis.client.assistant.AssistPanelRules
import com.jarvis.client.data.PhoneExtras
import com.jarvis.client.data.PhoneExtrasCommand
import com.jarvis.client.data.PhoneExtrasCommand.Asked
import com.jarvis.client.data.PhoneExtrasCommand.Change
import com.jarvis.client.localai.PhoneLocalCommands
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PhoneExtrasTest {

    @Test
    fun `the panel only opens when nothing has to be passed first`() {
        assertTrue(AssistPanelRules.usePanel(on = true, paired = true, appWouldLock = false, phoneLocked = false))
        assertFalse(AssistPanelRules.usePanel(on = false, paired = true, appWouldLock = false, phoneLocked = false))
        assertFalse(AssistPanelRules.usePanel(on = true, paired = false, appWouldLock = false, phoneLocked = false))
        assertFalse(AssistPanelRules.usePanel(on = true, paired = true, appWouldLock = true, phoneLocked = false))
        assertFalse(AssistPanelRules.usePanel(on = true, paired = true, appWouldLock = false, phoneLocked = true))
    }

    @Test
    fun `another app asking for the assistant never opens the microphone`() {
        assertTrue(AssistPanelRules.listenAtOnce(on = true, askedByApp = false))
        assertFalse(AssistPanelRules.listenAtOnce(on = true, askedByApp = true))
        assertFalse(AssistPanelRules.listenAtOnce(on = false, askedByApp = false))
    }

    @Test
    fun `whole sentences switch the panel`() {
        val panel = PhoneExtras.Switch.PANEL
        assertEquals(Asked(panel, Change.ON), PhoneExtrasCommand.command("Turn on the Atlas panel."))
        assertEquals(Asked(panel, Change.OFF), PhoneExtrasCommand.command("Hey Atlas, turn the pop-up off"))
        assertEquals(Asked(panel, Change.ASK), PhoneExtrasCommand.command("Is the small panel on?"))
        assertEquals(
            Asked(PhoneExtras.Switch.PANEL_LISTEN, Change.ON),
            PhoneExtrasCommand.command("turn on listening when the panel opens"),
        )
    }

    @Test
    fun `an ordinary question is left alone`() {
        assertNull(PhoneExtrasCommand.command("how do I turn on the pop-up toaster"))
        assertNull(PhoneExtrasCommand.command("turn on the lights"))
        assertNull(PhoneExtrasCommand.command(null))
    }

    @Test
    fun `the answer says how the switch stands`() {
        val panel = PhoneExtras.Switch.PANEL
        assertEquals(
            "The Atlas panel over other apps is off.",
            PhoneExtrasCommand.line(panel, Change.ASK, on = false),
        )
        assertTrue(PhoneExtrasCommand.line(panel, Change.ON, on = true).startsWith("The Atlas panel"))
    }

    @Test
    fun `send does not wait for the PC for these sentences`() {
        assertTrue(PhoneLocalCommands.matches("turn on the car brief"))
        assertTrue(PhoneLocalCommands.matches("is the pop-up on?"))
        assertFalse(PhoneLocalCommands.matches("how was the car brief written"))
    }
}
