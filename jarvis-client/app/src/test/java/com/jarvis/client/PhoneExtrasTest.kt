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
        assertTrue(AssistPanelRules.usePanel(paired = true, appWouldLock = false, phoneLocked = false))
        assertFalse(AssistPanelRules.usePanel(paired = false, appWouldLock = false, phoneLocked = false))
        assertFalse(AssistPanelRules.usePanel(paired = true, appWouldLock = true, phoneLocked = false))
        assertFalse(AssistPanelRules.usePanel(paired = true, appWouldLock = false, phoneLocked = true))
    }

    @Test
    fun `whole sentences switch the car brief`() {
        val brief = PhoneExtras.Switch.CAR_BRIEF
        assertEquals(Asked(brief, Change.ON), PhoneExtrasCommand.command("Turn on the car brief."))
        assertEquals(Asked(brief, Change.ASK), PhoneExtrasCommand.command("Is the car brief on?"))
    }

    @Test
    fun `the panel's sentences are the PC's now`() {
        assertNull(PhoneExtrasCommand.command("Turn on the Atlas panel."))
        assertNull(PhoneExtrasCommand.command("is the pop-up on?"))
    }

    @Test
    fun `an ordinary question is left alone`() {
        assertNull(PhoneExtrasCommand.command("how do I turn on the pop-up toaster"))
        assertNull(PhoneExtrasCommand.command("turn on the lights"))
        assertNull(PhoneExtrasCommand.command(null))
    }

    @Test
    fun `the answer says how the switch stands`() {
        val brief = PhoneExtras.Switch.CAR_BRIEF
        assertTrue(PhoneExtrasCommand.line(brief, Change.ASK, on = false).endsWith("is off."))
        assertTrue(PhoneExtrasCommand.line(brief, Change.ON, on = true).contains("now on"))
    }

    @Test
    fun `send does not wait for the PC for these sentences`() {
        assertTrue(PhoneLocalCommands.matches("turn on the car brief"))
        assertTrue(PhoneLocalCommands.matches("is the car brief on?"))
        assertFalse(PhoneLocalCommands.matches("how was the car brief written"))
    }
}
